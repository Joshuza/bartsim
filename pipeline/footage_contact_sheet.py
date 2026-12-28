#!/usr/bin/env python3
"""Look through footage without decoding all of it at full resolution.

Used to build docs/footage-map.md. Four commands, all reading frames from ffmpeg over a pipe:

    # brightness and frame-to-frame change per frame, as CSV (t_s, luma, diff)
    uv run --with pillow --with numpy pipeline/footage_contact_sheet.py series VIDEO OUT.csv [--fps 4] [--start S --end S]

    # numbered contact sheets, one thumbnail every STEP seconds, timestamp burned in
    uv run --with pillow --with numpy pipeline/footage_contact_sheet.py sheet VIDEO OUT_PREFIX --start S --end S --step 5

    # stop and departure time around each moment the train is known to be standing
    uv run --with pillow --with numpy pipeline/footage_contact_sheet.py still VIDEO 1572 1698 [--offset S --fps 24]

    # one sheet from hand-picked timestamps, each with an optional label: 1234.5="Powell St"
    uv run --with pillow --with numpy pipeline/footage_contact_sheet.py frames VIDEO OUT.jpg 1234.5="Powell St" 1300

Outputs belong under data/footage_map/ (gitignored). The footage is only ever read.
"""
import argparse
import subprocess
import sys
from pathlib import Path
from typing import Iterator

import numpy as np
from PIL import Image, ImageDraw, ImageFont

SERIES_SIZE = (160, 90)  # small grey frames are enough for brightness and motion
LABEL_H = 22


def hms(t: float) -> str:
    return f"{int(t // 3600):d}:{int(t % 3600 // 60):02d}:{t % 60:06.3f}"


def probe_size(video: str) -> tuple[int, int]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", video],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    w, h = out.split(",")[:2]
    return int(w), int(h)


def piped_frames(video: str, start: float, end: float | None, vf: str, size: tuple[int, int], pix_fmt: str, count: int | None = None) -> Iterator[np.ndarray]:
    """Yield frames as arrays. -ss before -i so seeking is fast."""
    channels = 1 if pix_fmt == "gray" else 3
    # Low priority and three threads: 4K VP9 decode otherwise starves the desktop.
    cmd = ["nice", "-n", "10", "ffmpeg", "-v", "error", "-threads", "3", "-ss", str(start)]
    if end is not None:
        cmd += ["-t", str(end - start)]
    cmd += ["-i", video, "-an", "-vf", vf]
    if count is not None:
        cmd += ["-frames:v", str(count)]  # stop decoding once we have what we need
    cmd += ["-f", "rawvideo", "-pix_fmt", pix_fmt, "-"]
    n = size[0] * size[1] * channels
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        assert proc.stdout is not None
        while len(buf := proc.stdout.read(n)) == n:
            yield np.frombuffer(buf, np.uint8).reshape(size[1], size[0], channels)
    if proc.returncode:
        sys.exit(f"ffmpeg failed with code {proc.returncode} on {video}")


def cmd_series(a: argparse.Namespace) -> None:
    w, h = SERIES_SIZE
    vf = (f"fps={a.fps}," if a.fps else "") + f"scale={w}:{h}"
    step = 1 / a.fps if a.fps else 1 / a.native_fps
    prev = None
    with open(a.out, "w") as f:
        f.write("t_s,luma,diff\n")
        for i, frame in enumerate(piped_frames(a.video, a.start, a.end, vf, SERIES_SIZE, "gray")):
            cur = frame.astype(np.int16)
            diff = 0.0 if prev is None else float(np.abs(cur - prev).mean())
            f.write(f"{a.start + i * step:.4f},{cur.mean():.2f},{diff:.3f}\n")
            prev = cur


def edge_map(frame: np.ndarray) -> np.ndarray:
    """Normalised gradient magnitude. Edges survive exposure changes and moving shadows."""
    g = frame[:, :, 0].astype(np.float32)
    e = np.abs(g[1:-1, 2:] - g[1:-1, :-2]) + np.abs(g[2:, 1:-1] - g[:-2, 1:-1])
    e -= e.mean()
    return e / (e.std() + 1e-6)


def cmd_still(a: argparse.Namespace) -> None:
    """Find when the train stops and starts again around each given mid-dwell time.

    Each frame's edge map is correlated with the one half a second earlier. Standing still gives
    about 0.97 to 1.0 even with people, traffic or car shadows moving in view; any train movement
    drops it well below 0.9. The train counts as moving once the correlation stays under the
    threshold for --hold seconds, so a short dip while the doors cycle is ignored.
    """
    src_w, src_h = probe_size(a.video)
    height = round(a.width * src_h / src_w / 2) * 2
    x0, y0, x1, y1 = (float(v) for v in a.roi.split(","))
    size = (int((x1 - x0) * a.width), int((y1 - y0) * height))
    vf = f"scale={a.width}:{height},crop={size[0]}:{size[1]}:{int(x0 * a.width)}:{int(y0 * height)}"
    lag, hold = max(1, round(0.5 * a.fps)), max(1, round(a.hold * a.fps))
    print("mid_s,stop_s,depart_s,stop_frame,depart_frame,dwell_s,lowest_corr_in_dwell")
    for mid in a.at:
        start = max(0.0, mid - a.window)
        maps = [edge_map(f) for f in piped_frames(a.video, start, mid + a.window, vf, size, "gray")]
        corr = np.array([1.0] * lag + [float((maps[i] * maps[i - lag]).mean()) for i in range(lag, len(maps))])
        moving = corr < a.threshold
        # run[i]: frames i..i+hold-1 all moving
        run = np.array([moving[i:i + hold].all() for i in range(len(corr) - hold + 1)])
        ref_i = min(round((mid - start) * a.fps), len(run) - 1)
        before, after = np.flatnonzero(run[:ref_i]), np.flatnonzero(run[ref_i:])
        # the pair compared at the first still sample straddles the stop, so step back by the lag
        lo = max(int(before[-1]) + hold - lag, 0) if len(before) else 0
        hi = ref_i + int(after[0]) if len(after) else len(corr) - 1
        stop, depart = a.offset + start + lo / a.fps, a.offset + start + hi / a.fps
        low = float(corr[lo + lag:hi].min()) if hi > lo + lag else float("nan")
        print(f"{a.offset + mid:.3f},{stop:.3f},{depart:.3f},{round(stop * a.film_fps)},{round(depart * a.film_fps)},{depart - stop:.2f},{low:.2f}")


def labelled(img: Image.Image, text: str, font: ImageFont.FreeTypeFont) -> Image.Image:
    out = Image.new("RGB", (img.width, img.height + LABEL_H), "black")
    out.paste(img, (0, LABEL_H))
    ImageDraw.Draw(out).text((4, 2), text, fill="white", font=font)
    return out


def write_sheet(tiles: list[Image.Image], cols: int, path: Path) -> None:
    w, h = tiles[0].size
    rows = -(-len(tiles) // cols)
    sheet = Image.new("RGB", (cols * w, rows * h), "black")
    for i, tile in enumerate(tiles):
        sheet.paste(tile, (i % cols * w, i // cols * h))
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path, quality=88)
    print(path)


def cmd_sheet(a: argparse.Namespace) -> None:
    src_w, src_h = probe_size(a.video)
    size = (a.thumb_w, round(a.thumb_w * src_h / src_w / 2) * 2)
    vf = f"fps=1/{a.step}:start_time=0:round=down,scale={size[0]}:{size[1]}"
    font = ImageFont.load_default(size=15)
    per_sheet = a.cols * a.rows
    tiles: list[Image.Image] = []
    sheet_no = 0
    for i, frame in enumerate(piped_frames(a.video, a.start, a.end, vf, size, "rgb24")):
        tiles.append(labelled(Image.fromarray(frame), hms(a.offset + a.start + i * a.step), font))
        if len(tiles) == per_sheet:
            write_sheet(tiles, a.cols, Path(f"{a.out_prefix}_{sheet_no:03d}.jpg"))
            tiles, sheet_no = [], sheet_no + 1
    if tiles:
        write_sheet(tiles, a.cols, Path(f"{a.out_prefix}_{sheet_no:03d}.jpg"))


def cmd_frames(a: argparse.Namespace) -> None:
    src_w, src_h = probe_size(a.video)
    size = (a.thumb_w, round(a.thumb_w * src_h / src_w / 2) * 2)
    font = ImageFont.load_default(size=max(15, a.thumb_w // 40))
    tiles = []
    for spec in a.at:
        t_text, _, label = spec.partition("=")
        t = float(t_text)
        frame = next(piped_frames(a.video, t, None, f"scale={size[0]}:{size[1]}", size, "rgb24", count=1), None)
        if frame is None:
            sys.exit(f"no frame at {t} s in {a.video}")
        tiles.append(labelled(Image.fromarray(frame), f"{label}  {hms(t)}".strip(), font))
    write_sheet(tiles, a.cols, Path(a.out))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("series")
    s.add_argument("video")
    s.add_argument("out")
    s.add_argument("--fps", type=float, default=0, help="resample rate; 0 keeps every frame")
    s.add_argument("--native-fps", type=float, default=24, help="frame rate assumed when --fps is 0")
    s.add_argument("--start", type=float, default=0)
    s.add_argument("--end", type=float)
    s.set_defaults(func=cmd_series)

    s = sub.add_parser("still")
    s.add_argument("video")
    s.add_argument("at", nargs="+", type=float, help="a time in VIDEO, in seconds, when the train is standing")
    s.add_argument("--fps", type=float, default=24, help="frame rate of VIDEO")
    s.add_argument("--film-fps", type=float, default=24, help="frame rate used for the printed frame numbers")
    s.add_argument("--offset", type=float, default=0, help="seconds to add so printed times are film times (for a proxy cut from the film)")
    s.add_argument("--window", type=float, default=75, help="seconds searched either side of each time")
    s.add_argument("--width", type=int, default=640, help="width frames are scaled to before measuring")
    s.add_argument("--roi", default="0,0,0.72,1.0", help="x0,y0,x1,y1 as fractions; the default leaves out the route-map graphic on the right")
    s.add_argument("--threshold", type=float, default=0.9, help="edge correlation below this means the train is moving")
    s.add_argument("--hold", type=float, default=2.0, help="seconds the correlation must stay low to count as moving")
    s.set_defaults(func=cmd_still)

    s = sub.add_parser("sheet")
    s.add_argument("video")
    s.add_argument("out_prefix")
    s.add_argument("--start", type=float, default=0)
    s.add_argument("--end", type=float)
    s.add_argument("--step", type=float, default=5)
    s.add_argument("--cols", type=int, default=6)
    s.add_argument("--rows", type=int, default=6)
    s.add_argument("--thumb-w", type=int, default=320)
    s.add_argument("--offset", type=float, default=0, help="seconds added to the burned-in time (for a proxy cut from the film)")
    s.set_defaults(func=cmd_sheet)

    s = sub.add_parser("frames")
    s.add_argument("video")
    s.add_argument("out")
    s.add_argument("at", nargs="+", help='seconds, optionally with a label: 1234.5="Powell St"')
    s.add_argument("--cols", type=int, default=4)
    s.add_argument("--thumb-w", type=int, default=960)
    s.set_defaults(func=cmd_frames)

    a = p.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
