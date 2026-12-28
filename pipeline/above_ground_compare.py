"""Put cab views of the above-ground stretch beside the film frames of the same places.

Run after blender/build_above_ground.py has rendered (it calls this itself) or after
sim/scripts/above-ground-screens.mjs has taken its screenshots, with the lidar environment:
  tools/lidar/.venv/bin/python pipeline/above_ground_compare.py [--from blender|sim]

Reads  data/above_ground/shots/render_s<s>.jpg (Blender, the film's camera) or
       data/above_ground/sim/compare_s<s>.png (the simulator's cab view), the film, and
       assets/sf/film_alignment.json.
Writes data/above_ground/shots/film_<frame>.jpg and above_ground_compare.jpg (Blender) or
       above_ground_compare_sim.jpg: film on the left, model on the right, one row per place.

The film's alignment is good to a few metres in the open stretch. FILM_TO_TRUE pins the places
where the lidar and OpenStreetMap disagree with it, read from frames where the camera passes
under each structure: the north portal (film 782, lidar 788), the footbridge (948, 955), the
Paulding Street bridge (1255, 1250) and the portal toward Glen Park (1461, 1466).
The bottom right of every film frame carries the film's route-map graphic; ignore it.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "data" / "above_ground" / "shots"
SIM = ROOT / "data" / "above_ground" / "sim"
FILM = ROOT / "footage" / "tunnel_vision_full_2160p.mkv"
# (film alignment arclength, true arclength) at landmarks; the two ends are the film's own pins.
FILM_TO_TRUE = [(0.0, 0.0), (513.17, 513.17), (782.0, 788.0), (948.0, 955.0), (1255.0, 1250.0), (1461.1, 1466.0), (2147.4, 2147.4)]
W, H = 640, 360


def film_frame(true_s: float) -> int:
    """The first film frame at this place (the train stands at the Balboa Park platform end)."""
    film_s = float(np.interp(true_s, [b for _, b in FILM_TO_TRUE], [a for a, _ in FILM_TO_TRUE]))
    al = json.loads((ROOT / "assets" / "sf" / "film_alignment.json").read_text())
    return al["first_frame"] + int(np.argmax(np.array(al["arclength_m"]) >= film_s - 0.3))


def extract(frame: int) -> Path:
    out = SHOTS / f"film_{frame}.jpg"
    if not out.exists():
        subprocess.run(["nice", "-n", "10", "ffmpeg", "-v", "error", "-y", "-ss", f"{frame / 24:.4f}", "-i", str(FILM),
                        "-frames:v", "1", "-vf", "scale=960:540", "-q:v", "3", str(out)], check=True)
    return out


def main() -> None:
    source = sys.argv[sys.argv.index("--from") + 1] if "--from" in sys.argv else "blender"
    views = sorted(SHOTS.glob("render_s*.jpg")) if source == "blender" else sorted(SIM.glob("compare_s*.png"))
    if not views:
        raise SystemExit(f"no {source} views to compare")
    SHOTS.mkdir(parents=True, exist_ok=True)
    sheet = Image.new("RGB", (W * 2, H * len(views)), (20, 20, 20))
    for i, view in enumerate(views):
        s = float(re.search(r"_s(\d+)", view.stem).group(1))
        frame = film_frame(s)
        for j, img in enumerate((extract(frame), view)):
            sheet.paste(Image.open(img).convert("RGB").resize((W, H)), (j * W, i * H))
        ImageDraw.Draw(sheet).text((8, i * H + 6), f"s {s:.0f}: film frame {frame} | {source}", fill=(255, 255, 0))
    out = SHOTS / ("above_ground_compare.jpg" if source == "blender" else "above_ground_compare_sim.jpg")
    sheet.save(out, quality=86)
    print(f"wrote {out} ({len(views)} rows)")


if __name__ == "__main__":
    main()
