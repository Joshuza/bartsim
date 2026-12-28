"""The colour of each block house's roof beside the Red Line, read from the public aerial photo (NAIP).

The ground tiles draw the houses that have no lidar roof as blocks (blender/build_red_ground.py blocks()). Their
roofs wore the tile's own picture, which is drawn grass now, so each gets the one colour its roof has in the photo.

  tools/lidar/.venv/bin/python pipeline/roof_tones.py [--check]
Reads  data/red_line/ground/near_s*.json, .npz and .naip.jpg (pipeline/red_line_ground.py)
Writes data/red_line/ground/roof_tones.json: {OSM way: [red, green, blue]}, sRGB
"""
import json
import sys
from pathlib import Path

import numpy as np
import shapely
from PIL import Image

GROUND = Path(__file__).resolve().parent.parent / "data" / "red_line" / "ground"
EAVES_M, LEAST_M2 = 1.5, 6.0  # read this far in from the walls, where that leaves this much roof
LEAST_PIXELS = 3
LEAFY = 8  # this much greener than grey, the photo shows a tree over the roof: only its brightness counts


def tone(photo: np.ndarray, box: np.ndarray, outline: list) -> list[int] | None:
    """The middle of the photo's colours inside one footprint; the photo spans the box (x0, y0, x1, y1), north up."""
    (h, w), (x0, y0, x1, y1) = photo.shape[:2], box
    whole = shapely.Polygon(outline).buffer(0)
    inner = whole.buffer(-EAVES_M)
    roof = inner if inner.area > LEAST_M2 else whole
    a, b, c, d = roof.bounds
    col = np.arange(max(0, int((a - x0) / (x1 - x0) * w)), min(w, int((c - x0) / (x1 - x0) * w) + 1))
    row = np.arange(max(0, int((y1 - d) / (y1 - y0) * h)), min(h, int((y1 - b) / (y1 - y0) * h) + 1))
    x, y = np.meshgrid(x0 + (col + 0.5) / w * (x1 - x0), y1 - (row + 0.5) / h * (y1 - y0))
    inside = shapely.contains_xy(roof, x, y)
    if inside.sum() < LEAST_PIXELS:
        return None
    rgb = np.median(photo[np.ix_(row, col)][inside], axis=0)
    if rgb[1] - (rgb[0] + rgb[2]) / 2 > LEAFY:
        rgb = np.full(3, rgb.mean())
    return [int(v) for v in rgb]


def check() -> None:
    photo = np.zeros((100, 100, 3), np.uint8)
    photo[10:30, 60:90] = (150, 140, 120)  # 20 m by 30 m, its north edge 10 m from the top
    photo[60:80, 10:40] = (60, 110, 50)
    box = np.array([1000, 2000, 1100, 2100])
    ring = lambda x, y, w, d: [[x, y], [x + w, y], [x + w, y + d], [x, y + d]]  # noqa: E731
    assert tone(photo, box, ring(1060, 2070, 30, 20)) == [150, 140, 120]
    assert len(set(tone(photo, box, ring(1010, 2020, 30, 20)))) == 1, "a tree over the roof leaves no green"
    assert tone(photo, box, ring(1500, 2500, 10, 10)) is None, "off the photo"


def main() -> None:
    tones = {}
    for info in sorted(GROUND.glob("near_s*.json")):
        rows = json.loads(info.read_text()).get("buildings", [])
        photo = GROUND / f"{info.stem}.naip.jpg"
        if not rows:
            continue
        if not photo.exists():
            raise SystemExit(f"{photo.name} is missing: run pipeline/open_air_ground.py first")
        picture, box = np.asarray(Image.open(photo).convert("RGB")), np.load(GROUND / f"{info.stem}.npz")["box"]
        found = {str(b["osm_way"]): tone(picture, box, b["outline"]) for b in rows}
        tones |= {way: rgb for way, rgb in found.items() if rgb}
    (GROUND / "roof_tones.json").write_text(json.dumps(tones))
    print(f"{len(tones)} roofs")


if __name__ == "__main__":
    check()
    if "--check" not in sys.argv:
        main()
