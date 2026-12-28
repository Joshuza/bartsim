"""Put the Transbay Tube's cab renders beside the film and measure the colour, for tuning the tube
build (blender/build_transbay_tube.py), as pipeline/tunnel_film_colour.py does for the SF tunnels.

    uv run --with numpy --with scipy --with pillow pipeline/tube_compare.py

Reads  data/tube/shots/kit_shots.json and its renders (the sim's lighting and tone mapping, from
       tunnel_shots.render_shots), data/tube/sections_used.json (the tint each stretch was built
       with), assets/sf/film_alignment.json (film frame by arclength), assets/grade/film.cube (the
       sim's film grade, applied to the renders), and film frames: the clean 1080p excerpt
       footage/transbay_tube_zoom_background.mp4 (film frame = excerpt frame + 48138) where it
       covers the view, else data/footage_map/proxy_east_960_24fps.mp4 (film frame 47040 is its 0).
Writes data/tube/shots/compare.jpg (film left, render right, graded as the sim shows it) and
       compare.json: per view the film's and the render's mean colour and the per-channel gain
       that would bring the render onto the film; and data/tube/film_tint.json, the tint per
       stretch (keyed by its start) for the next build, relative to the steel bore's gain; a
       factor over 1 becomes extra emission strength in the build.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tunnel_film_colour import apply_cube, gain_to_match, image_stats, load_cube, tile, to_srgb  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "data" / "tube" / "shots"
USED = ROOT / "data" / "tube" / "sections_used.json"
TINTS = ROOT / "data" / "tube" / "film_tint.json"  # read by blender/build_transbay_tube.py
ALIGNMENT = ROOT / "assets" / "sf" / "film_alignment.json"
EXCERPT, EXCERPT_FIRST, EXCERPT_FRAMES = ROOT / "footage" / "transbay_tube_zoom_background.mp4", 48138, 5684
PROXY, PROXY_FIRST = ROOT / "data" / "footage_map" / "proxy_east_960_24fps.mp4", 47040
AROUND = 6  # film frames either side of the nearest one averaged for the colour (blur averages the walls)


def film_frames(frame: int) -> np.ndarray:
    """Frames frame - AROUND .. frame + AROUND at 640 x 360, from the excerpt if it has them."""
    use_excerpt = EXCERPT_FIRST <= frame - AROUND and frame + AROUND < EXCERPT_FIRST + EXCERPT_FRAMES
    src, first = (EXCERPT, EXCERPT_FIRST) if use_excerpt else (PROXY, PROXY_FIRST)
    n = 2 * AROUND + 1
    cmd = ["nice", "-n", "10", "ffmpeg", "-loglevel", "error", "-threads", "2", "-ss", f"{(frame - AROUND - first) / 24:.4f}",
           "-i", str(src), "-frames:v", str(n), "-vf", "scale=640:360", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, stdout=subprocess.PIPE, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, 360, 640, 3) / 255.0


def main() -> None:
    cube = load_cube()
    listing = json.loads((SHOTS / "kit_shots.json").read_text())["shots"]
    used = json.loads(USED.read_text())
    align = json.loads(ALIGNMENT.read_text())
    s_film = np.array(align["arclength_m"])
    moving = np.array(align["speed_m_s"]) > 0.5
    views, tiles = [], []
    for shot in listing:
        i = int(np.abs(np.where(moving, s_film, np.inf) - shot["s"]).argmin())
        frame = align["first_frame"] + i
        film = film_frames(frame)
        still = SHOTS / f"film_s{round(shot['s']):05d}_f{frame}.jpg"
        Image.fromarray((film[AROUND] * 255).astype(np.uint8)).save(still, quality=90)
        film_mean = np.mean([image_stats(f)[:3] for f in film], axis=0)
        render = np.asarray(Image.open(SHOTS / shot["file"]).convert("RGB").resize((640, 360))) / 255.0
        render_mean = image_stats(apply_cube(render, cube))[:3]
        row = next((r for r in used if r["s0"] <= shot["s"] <= r["s1"]), None)
        gain = gain_to_match(render, film_mean, cube)
        views.append({"label": shot["label"], "s": shot["s"], "film_frame": frame, "kit": row and row["kit"], "row_s0": row and row["s0"],
                      "boost": row.get("boost", 1.0) if row else 1.0,
                      "vent": row and row.get("vent"), "tint": row and row["tint"],
                      "film_mean_srgb": [round(float(v) * 255, 1) for v in to_srgb(film_mean)],
                      "render_mean_srgb": [round(float(v) * 255, 1) for v in to_srgb(render_mean)],
                      "gain": [round(float(g), 3) for g in gain]})
        tiles.append((f"{shot['label']} s {shot['s']:.0f}  film f{frame}", tile(still), tile(SHOTS / shot["file"], cube)))
    # The sim shows the tunnels darker than the film by some factor; the tube is matched to the film
    # relative to the steel bore it continues from (built with the SF kit's own steel and tint), so it
    # sits beside the SF tunnels as the film has them. The steel stretch itself is never retinted.
    reference = float(np.median([v["gain"] for v in views if v["kit"] == "steel"]))
    tints = json.loads(TINTS.read_text()) if TINTS.exists() else {}
    for key in sorted({str(round(v["row_s0"])) for v in views if v["tint"] and v["kit"] != "steel"}):
        mine = [v for v in views if str(round(v["row_s0"])) == key]
        built = np.array(mine[0]["tint"]) * mine[0].get("boost", 1.0)
        tints[key] = [round(float(c), 3) for c in built * np.median([v["gain"] for v in mine], axis=0) / reference]
    TINTS.write_text(json.dumps(tints, indent=1))
    h, w = tiles[0][1].shape[:2]
    sheet = Image.new("RGB", (2 * w, h * len(tiles)))
    for k, (label, film, render) in enumerate(tiles):
        sheet.paste(Image.fromarray((film * 255).astype(np.uint8)), (0, k * h))
        sheet.paste(Image.fromarray((np.clip(render, 0, 1) * 255).astype(np.uint8)), (w, k * h))
        ImageDraw.Draw(sheet).text((8, k * h + 6), label, fill=(255, 255, 0))
    sheet.save(SHOTS / "compare.jpg", quality=88)
    (SHOTS / "compare.json").write_text(json.dumps({"views": views, "reference_gain": reference, "next_tints": tints}, indent=1))
    for v in views:
        print(f"{v['label']:18s} s {v['s']:8.0f}  film {v['film_mean_srgb']}  render {v['render_mean_srgb']}  gain {v['gain']}")
    print(f"the steel bore's median gain {reference:.2f}; tints to build with next, by stretch start:", tints)
    assert all(np.isfinite(v["gain"]).all() for v in views), "a view has no usable colour"


if __name__ == "__main__":
    main()
