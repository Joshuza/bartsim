#!/usr/bin/env python3
"""Measure the tunnel's colour and brightness in the film and compare the tunnel kit against it.

The sim draws the tunnel from baked light, tone maps it (Neutral, LOOK.exposure) and then
applies the film's colour grade to the whole frame (assets/grade/film.cube, measured by
pipeline/film_grade.py). So the fair comparison is the film frame against a kit render that
went through the same steps: blender/tunnel_shots.py renders with the sim's lighting and tone
mapping, and this script applies the same grade table to those renders.

What it measures, always on the frame minus the film's route-map graphic (bottom right):
  mean colour   the average of the pixels in linear light, written back as display sRGB 0-255
  luma p10/p50/p90  how dark the dark parts are, the middle, and how bright the bright parts
Film numbers are averages over the moving frames around each place (blurred frames average the
walls nicely), from the 960 px proxy of the SF stretch (data/footage_map/proxy_sf_960_24fps.mp4,
time 0 = film frame 25920, see docs/footage-map.md).

    python3 pipeline/tunnel_film_colour.py           # compare the latest renders with the film
    python3 pipeline/tunnel_film_colour.py --check   # the self-check only
reads   data/tunnel_kit/shots/kit_shots.json, the renders and built stretches it lists,
        assets/sf/film_alignment.json, assets/grade/film.cube, the proxy, and the 4K film for one
        still per view
writes  data/tunnel_kit/shots/kit_compare.jpg (film left, kit right, two pairs a row; calibration
        views left out), kit_compare.json (every number), film_s<s>_f<frame>.jpg stills,
        data/tunnel_kit/film_frame_stats.npz (per-frame film numbers, a cache)
prints  per view and per kit: film against kit, and the gain per colour channel that would
        bring the kit's mean onto the film's (multiply the baked light by it), and the next
        FILM_TINT for blender/tunnel_common.py (each section's tint times its median gain).
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from film_grade import route_map_mask  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
KIT_DIR = ROOT / "data" / "tunnel_kit"
SHOTS_DIR = KIT_DIR / "shots"
FILM = ROOT / "footage" / "tunnel_vision_full_2160p.mkv"
PROXY = ROOT / "data" / "footage_map" / "proxy_sf_960_24fps.mp4"
PROXY_FIRST_FRAME = 25920  # proxy time 0 is film time 1080 s
ALIGNMENT = ROOT / "assets" / "sf" / "film_alignment.json"
CUBE = ROOT / "assets" / "grade" / "film.cube"
STATS_CACHE = KIT_DIR / "film_frame_stats.npz"
WORK_W, WORK_H = 240, 136  # statistics need no more than this
TILE_W, TILE_H = 640, 360
WINDOW_M = 8.0  # film frames within this distance of a view's arclength are averaged for it
MOVING_M_S = 0.5  # slower than this is a station dwell
LUMA = np.array([0.2126, 0.7152, 0.0722])


def to_linear(srgb: np.ndarray) -> np.ndarray:
    return np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)


def to_srgb(lin: np.ndarray) -> np.ndarray:
    lin = np.clip(lin, 0, 1)
    return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)


def load_cube(path: Path = CUBE) -> np.ndarray:
    """The .cube table as [blue][green][red] -> rgb (red runs fastest in the file)."""
    rows, size = [], 0
    for line in path.read_text().splitlines():
        parts = line.split()
        if parts and parts[0] == "LUT_3D_SIZE":
            size = int(parts[1])
        elif len(parts) == 3 and parts[0][0] in "0123456789.-":
            rows.append([float(v) for v in parts])
    return np.array(rows).reshape(size, size, size, 3)


def apply_cube(rgb: np.ndarray, cube: np.ndarray) -> np.ndarray:
    """Trilinear lookup of display-sRGB colours (0..1, any shape [..., 3]), as LUTPass does."""
    n = cube.shape[0]
    p = np.clip(rgb, 0, 1) * (n - 1)
    i0 = np.minimum(p.astype(int), n - 2)
    f = p - i0
    out = np.zeros_like(p)
    for db in (0, 1):
        for dg in (0, 1):
            for dr in (0, 1):
                w = (f[..., 2] if db else 1 - f[..., 2]) * (f[..., 1] if dg else 1 - f[..., 1]) * (f[..., 0] if dr else 1 - f[..., 0])
                out += w[..., None] * cube[i0[..., 2] + db, i0[..., 1] + dg, i0[..., 0] + dr]
    return out


def image_stats(srgb: np.ndarray) -> np.ndarray:
    """[mean linear r, g, b, luma p10, p50, p90] of an sRGB image (0..1) without the route map."""
    keep = route_map_mask(*srgb.shape[:2])
    px = srgb[keep]
    luma = (px * LUMA).sum(-1)  # not px @ LUMA: numpy's matmul on macOS warns falsely here
    return np.concatenate([to_linear(px).mean(0), np.percentile(luma, [10, 50, 90])])


def film_frame_stats() -> np.ndarray:
    """image_stats of every proxy frame, as rows indexed by proxy frame; cached."""
    if STATS_CACHE.exists() and STATS_CACHE.stat().st_mtime > PROXY.stat().st_mtime:
        return np.load(STATS_CACHE)["stats"]
    cmd = ["nice", "-n", "10", "ffmpeg", "-loglevel", "error", "-threads", "2", "-i", str(PROXY),
           "-vf", f"scale={WORK_W}:{WORK_H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    size, rows = WORK_W * WORK_H * 3, []
    while chunk := proc.stdout.read(size):
        if len(chunk) < size:
            break
        rows.append(image_stats(np.frombuffer(chunk, np.uint8).reshape(WORK_H, WORK_W, 3) / 255.0))
    expected = int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                                   "stream=nb_read_packets", "-of", "csv=p=0", str(PROXY)], capture_output=True, text=True, check=True).stdout)
    if proc.wait() != 0 or len(rows) != expected:
        raise RuntimeError(f"decoding {PROXY} stopped after {len(rows)} of {expected} frames; nothing cached")
    stats = np.array(rows)
    np.savez_compressed(STATS_CACHE, stats=stats)
    return stats


def summary(rows: np.ndarray) -> dict:
    """Average of several frames' stats: mean colour as sRGB 0-255, median of the luma percentiles."""
    if len(rows) == 0:
        return {}
    return {"mean_srgb": [round(float(v) * 255, 1) for v in to_srgb(rows[:, :3].mean(0))],
            "luma_p10_p50_p90": [round(float(v) * 255, 1) for v in np.median(rows[:, 3:], axis=0)],
            "frames": int(len(rows))}


class Film:
    """Film frames by arclength: per-frame stats and stills from the 4K film."""

    def __init__(self) -> None:
        data = json.loads(ALIGNMENT.read_text())  # arclength_m[i] belongs to film frame first_frame + i
        self.s = np.array(data["arclength_m"], float)
        self.frames = data["first_frame"] + np.arange(len(self.s))
        self.moving = np.array(data["speed_m_s"], float) > MOVING_M_S
        self.stats = film_frame_stats()

    def rows(self, s0: float, s1: float) -> np.ndarray:
        pick = self.moving & (self.s >= s0) & (self.s <= s1)
        idx = self.frames[pick] - PROXY_FIRST_FRAME
        return self.stats[idx[(idx >= 0) & (idx < len(self.stats))]]

    def still(self, s: float) -> Path | None:
        """The moving film frame nearest s, from the 4K film, 1280 x 720."""
        ss = np.where(self.moving, self.s, np.inf)
        i = int(np.abs(ss - s).argmin())
        if abs(ss[i] - s) > 5:
            return None
        out = SHOTS_DIR / f"film_s{round(s):05d}_f{int(self.frames[i]):06d}.jpg"
        if not out.exists():
            subprocess.run(["nice", "-n", "10", "ffmpeg", "-loglevel", "error", "-y", "-threads", "2",
                            "-ss", f"{self.frames[i] / 24:.3f}", "-i", str(FILM), "-frames:v", "1",
                            "-vf", "scale=1280:720", "-q:v", "3", str(out)], check=True)
        return out


def neutral_tone_map(lin: np.ndarray) -> np.ndarray:
    """Khronos PBR Neutral, as three.js NeutralToneMapping and Blender's view transform."""
    start, desat = 0.8 - 0.04, 0.15
    x = lin.min(-1, keepdims=True)
    c = lin - np.where(x < 0.08, x - 6.25 * x * x, 0.04)
    peak = c.max(-1, keepdims=True)
    d = 1 - start
    new_peak = 1 - d * d / (peak + d - start)
    g = 1 - 1 / (desat * (peak - new_peak) + 1)
    squeezed = c * new_peak / np.maximum(peak, 1e-6) * (1 - g) + new_peak * g
    return np.where(peak < start, c, squeezed)


def untone(srgb: np.ndarray) -> np.ndarray:
    """Linear light back from a Neutral-tone-mapped sRGB render: exact below the shoulder, and
    above it the peak is solved back while the small desaturation is ignored."""
    c = to_linear(srgb)
    start, d = 0.8 - 0.04, 0.2 + 0.04
    peak = c.max(-1, keepdims=True)
    old = d * d / np.maximum(1 - peak, 1e-3) - d + start
    c = np.where(peak < start, c, c * old / np.maximum(peak, 1e-6))
    x = c.min(-1, keepdims=True)  # undo the toe offset: x' = x - offset(x) for x < 0.08 is x' = 6.25 x^2
    lifted = np.where(x < 0.04, np.sqrt(np.maximum(x, 0) / 6.25), x + 0.04)
    return c + (lifted - x)


def gain_to_match(render_srgb: np.ndarray, film_mean_lin: np.ndarray, cube: np.ndarray) -> np.ndarray:
    """Per-channel factor on the render's light that brings its graded mean onto the film's.
    The render is turned back into light, scaled, tone mapped and graded again, a few times. The
    steps are damped (square root of the ratio): the grade's cross-channel term and the tone
    map's shoulder make a full step overshoot and swing back and forth."""
    keep = route_map_mask(*render_srgb.shape[:2])
    light = untone(render_srgb[keep])
    gain = np.ones(3)
    for _ in range(24):
        graded = apply_cube(to_srgb(neutral_tone_map(light * gain)), cube)
        gain *= np.clip(film_mean_lin / np.maximum(to_linear(graded).mean(0), 1e-5), 0.5, 2.0) ** 0.5
    return gain


def next_film_tint(views: list[dict], stretches: list[dict]) -> dict[int, tuple]:
    """Per sections.json section (keyed by its s0, as tunnel_common.FILM_TINT): the tint the build
    used there times the median gain of the views inside it, capped at 1 (a glTF colour factor)."""
    sections = json.loads((ROOT / "assets" / "sf" / "sections.json").read_text())["sections"]
    gains: dict[int, list] = {}
    tints: dict[int, list] = {}
    for v in views:
        stretch = next((r for r in stretches if r["s0"] <= v["s"] <= r["s1"]), None)
        section = next((r for r in sections if r["s0"] <= v["s"] <= r["s1"]), None)
        if "gain" in v and stretch and section and "tint" in stretch:
            gains.setdefault(round(section["s0"]), []).append(v["gain"])
            tints[round(section["s0"])] = stretch["tint"]
    return {k: tuple(float(min(1.0, round(t * g, 3))) for t, g in zip(tints[k], np.median(gains[k], axis=0))) for k in sorted(gains)}


def tile(path: Path | None, cube: np.ndarray | None = None) -> np.ndarray:
    if path is None:
        return np.full((TILE_H, TILE_W, 3), 0.08)
    img = np.asarray(Image.open(path).convert("RGB").resize((TILE_W, TILE_H), Image.BILINEAR)) / 255.0
    return apply_cube(img, cube) if cube is not None else img


def main() -> None:
    cube = load_cube()
    film = Film()
    listing = json.loads((SHOTS_DIR / "kit_shots.json").read_text())
    stretches = listing.get("stretches") or json.loads((KIT_DIR / "sections_used.json").read_text())
    kit_at = lambda s: next((r["kit"] for r in stretches if r["s0"] <= s <= r["s1"]), "none")  # noqa: E731
    report, pairs, gains = {"views": [], "kits": {}, "stretches": []}, [], {}
    print(f"{'view':28s} {'s':>7s} {'kit':8s} {'film mean':>17s} {'kit mean':>17s} {'film p10/50/90':>17s} {'kit p10/50/90':>17s}")
    for shot in listing["shots"]:
        s = shot["s"]
        film_rows = film.rows(s - WINDOW_M, s + WINDOW_M)
        render = np.asarray(Image.open(SHOTS_DIR / shot["file"]).convert("RGB").resize((WORK_W, WORK_H), Image.BILINEAR)) / 255.0
        kit_stats = image_stats(apply_cube(render, cube))
        f, k = summary(film_rows), summary(kit_stats[None])
        row = {**shot, "kit": kit_at(s), "film": f, "render": k}
        if f:
            gain = gain_to_match(render, film_rows[:, :3].mean(0), cube)
            row["gain"] = [round(float(v), 3) for v in gain]
            gains.setdefault(row["kit"], []).append(gain)
        report["views"].append(row)
        print(f"{shot['label']:28s} {s:7.0f} {row['kit']:8s} {str(f.get('mean_srgb')):>17s} {str(k['mean_srgb']):>17s} "
              f"{str(f.get('luma_p10_p50_p90')):>17s} {str(k['luma_p10_p50_p90']):>17s} gain {row.get('gain')}")
        if not shot["label"].startswith("calib"):
            pairs.append((shot["label"], s, film.still(s), SHOTS_DIR / shot["file"]))
    for kit, g in gains.items():
        report["kits"][kit] = {"gain_median": [round(float(v), 3) for v in np.median(g, axis=0)], "views": len(g)}
        print(f"kit {kit:8s} gain on the baked light to match the film: {report['kits'][kit]['gain_median']} over {len(g)} views")
    report["film_tint"] = next_film_tint(report["views"], stretches)
    print("FILM_TINT for blender/tunnel_common.py (the tint each section had, times its median gain):")
    print("{" + ", ".join(f"{k}: ({r:.2f}, {g:.2f}, {b:.2f})" for k, (r, g, b) in report["film_tint"].items()) + "}")
    for r in stretches:
        report["stretches"].append({"s0": round(r["s0"]), "s1": round(r["s1"]), "kit": r["kit"], "film": summary(film.rows(r["s0"] + 10, r["s1"] - 10))})
    tiles = []
    for label, s, still, render in pairs:
        pair = np.concatenate([tile(still), tile(render, cube)], axis=1)
        pair[:, :TILE_W][~route_map_mask(TILE_H, TILE_W)] = 0.08  # the film's route map
        tiles.append(pair)
    while len(tiles) % 2:
        tiles.append(np.zeros_like(tiles[0]))
    sheet = Image.fromarray((np.concatenate([np.concatenate(tiles[i:i + 2], axis=1) for i in range(0, len(tiles), 2)], axis=0) * 255).astype(np.uint8))
    draw = ImageDraw.Draw(sheet)
    for i, (label, s, _, _) in enumerate(pairs):
        draw.text(((i % 2) * 2 * TILE_W + 8, (i // 2) * TILE_H + 6), f"{label} s {s:.0f}: film | kit", fill=(255, 255, 0))
    sheet.save(SHOTS_DIR / "kit_compare.jpg", quality=90)
    report["layout"] = "rows of two pairs, film left and kit (graded as the sim grades it) right in each pair"
    (SHOTS_DIR / "kit_compare.json").write_text(json.dumps(report, indent=1))
    print(f"wrote {SHOTS_DIR / 'kit_compare.jpg'}")


def self_check() -> None:
    """The tone map and its inverse agree, and the grade table is read in the right order."""
    lin = np.array([[0.01, 0.02, 0.03], [0.2, 0.3, 0.25], [0.9, 0.7, 0.5], [3.0, 2.5, 2.0]])
    back = untone(to_srgb(neutral_tone_map(lin)))
    assert np.allclose(back[:2], lin[:2], rtol=0.02), back
    assert np.allclose(back[2:].max(-1), lin[2:].max(-1), rtol=0.15), back
    cube = load_cube()
    n = cube.shape[0]
    red = np.array([1.0, 0.0, 0.0])
    assert np.allclose(apply_cube(red, cube), cube[0, 0, n - 1]), "the table's red axis is not the fastest"


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--check"]):
        sys.exit(__doc__)
    self_check()
    if "--check" not in sys.argv:
        main()
