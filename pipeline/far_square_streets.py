"""Streets painted into the photo of San Francisco's far square, from Daly City to Balboa Park, with that photo's ground
brought to the tone of the near tiles beside it. It adds no triangles: blender/build_far_terrain.py drapes
the painted photo instead of the plain one.

The far terrain shows the aerial photo at 4 m a pixel over its middle chunk and 8 m over the other eight. Daly City's
streets, 10 to 15 m wide, were a pixel of grey between roofs of the same grey, so from above the far town's houses stood
on bare pale ground beside the near tiles' yellow ground and grey streets.

  tone     each colour channel of the photo is scaled so that, on screen, the ground shows the near ground's colour.
           The far material does not show a picture's colour as the near tiles' does, so its response was measured
           (SCREEN_A * picture + SCREEN_B, from the far ground at Daly City seen from above with two
           different pictures)
  streets  Overture's drivable roads (data/far_world/map/roads.parquet), each its usual width with a sidewalk of
           SIDEWALK_M on either side, in STREET_PICTURE: the colour that shows on screen as the near tiles' streets do
           in the same frame (measured from above: the plain colour came out bluer and darker)
Both fade out from REACH_M to REACH_M + FADE_M from the Red Line, so the rest of the square stays as it was.

  uv run --no-project --with pyarrow --with shapely==2.2.0 --with numpy==2.5.5 --with scipy --with pillow --with certifi \\
      python pipeline/far_square_streets.py [--check]
Reads  data/above_ground/far/ortho_shore.jpg and far.json, data/far_world/map/roads.parquet, the Red Line's centre line
Writes data/above_ground/far/ortho_streets.jpg (same size and extent as ortho_shore.jpg)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]

FAR = ROOT / "data/above_ground/far"
SOURCE, OUT = FAR / "ortho_shore.jpg", FAR / "ortho_streets.jpg"
RED_S = (-6968.0, 0.0)  # the Red Line inside the square, from its south edge to Balboa Park
REACH_M, FADE_M = 1800.0, 500.0
SCREEN_A, SCREEN_B = np.array([1.71, 1.95, 1.72]), np.array([5.9, -21.9, -25.0])  # far ground on screen per picture value
NEAR_GROUND_SCREEN = np.array([150.0, 145.0, 106.0])  # the near tiles' ground beside it on screen (top_live.jpg, median)
STREET_PICTURE = np.array([102.0, 102.0, 108.0])  # shows as the near streets' (198, 197, 178) from above
SIDEWALK_M = 2.5
SUPER = 4  # streets are drawn this many times finer, then averaged, so their edges are soft
DRIVE = {"motorway": 18.0, "motorway_link": 8.0, "trunk": 15.0, "trunk_link": 8.0, "primary": 15.0, "primary_link": 8.0,
         "secondary": 13.0, "secondary_link": 8.0, "tertiary": 12.0, "tertiary_link": 7.0, "residential": 10.0,
         "unclassified": 9.0, "living_street": 7.0, "service": 5.0}
QUALITY = 95  # build_far_terrain.py crops and saves it again, so it loses little here


def centres(box: tuple[float, float, float, float], w: int, h: int) -> np.ndarray:
    """(h, w, 2) the ground x, y at each pixel's middle for a picture over box (x0, y0, x1, y1); row 0 is the north edge."""
    xs = box[0] + (np.arange(w) + 0.5) * (box[2] - box[0]) / w
    ys = box[3] - (np.arange(h) + 0.5) * (box[3] - box[1]) / h
    return np.stack(np.meshgrid(xs, ys), axis=-1)


def weight(xy: np.ndarray, red: cKDTree) -> np.ndarray:
    """1 out to REACH_M from the track, falling to 0 at REACH_M + FADE_M."""
    d, _ = red.query(xy.reshape(-1, 2))
    return np.clip((REACH_M + FADE_M - d) / FADE_M, 0, 1).reshape(xy.shape[:-1])


def coverage(box: tuple[float, float, float, float], w: int, h: int, ways: list[tuple[shapely.Geometry, float]]) -> np.ndarray:
    """(h, w) 0 to 1: how much of each pixel the streets and their sidewalks cover."""
    big = Image.new("L", (w * SUPER, h * SUPER), 0)
    draw = ImageDraw.Draw(big)
    sx, sy = w * SUPER / (box[2] - box[0]), h * SUPER / (box[3] - box[1])
    to_px = lambda ring: [((x - box[0]) * sx, (box[3] - y) * sy) for x, y in np.asarray(ring.coords)[:, :2]]  # noqa: E731
    for geom, width in ways:
        for p in shapely.get_parts(geom.buffer(width / 2 + SIDEWALK_M, cap_style="flat")):
            if p.geom_type != "Polygon" or p.is_empty:
                continue
            draw.polygon(to_px(p.exterior), fill=255)
            for hole in p.interiors:
                draw.polygon(to_px(hole), fill=0)
    return np.asarray(big.resize((w, h), Image.BOX), float) / 255.0


def paint(photo: np.ndarray, wt: np.ndarray, cover: np.ndarray, gain: np.ndarray) -> np.ndarray:
    """The photo toned and with its streets, by how much each pixel is in reach (wt) and covered by street (cover)."""
    wt, cover = wt[..., None], cover[..., None]
    toned = np.clip(photo * gain, 0, 255)
    return photo * (1 - wt) + (toned * (1 - cover) + STREET_PICTURE * cover) * wt


def roads(line, region: shapely.Geometry) -> list[tuple[shapely.Geometry, float]]:
    """The drivable roads that reach into region, in the line's metres, with their widths."""
    import pyarrow.parquet as pq
    rows = pq.read_table(ROOT / "data/far_world/map/roads.parquet", columns=["class", "wkb"]).to_pylist()
    rows = [r for r in rows if r["class"] in DRIVE]
    g = shapely.transform(shapely.from_wkb([r["wkb"] for r in rows]), lambda p: line.frame.en(p[:, ::-1]))
    keep = shapely.intersects(g, region)
    return [(geom, DRIVE[r["class"]]) for geom, r, k in zip(g, rows, keep) if k]


def main() -> None:
    import red_line_ground as rg
    ext = json.loads((FAR / "far.json").read_text())["extent"]
    box = (ext["x0"], ext["y0"], ext["x1"], ext["y1"])
    line = rg.Line()
    on = (line.s >= RED_S[0]) & (line.s <= RED_S[1])
    red = cKDTree(line.xy[on])
    ways = roads(line, shapely.LineString(line.xy[on]).buffer(REACH_M + FADE_M))
    photo = np.asarray(Image.open(SOURCE).convert("RGB"), float)
    h, w = photo.shape[:2]
    wt = weight(centres(box, w, h), red)
    far = np.median(photo.reshape(-1, 3)[wt.ravel() >= 1], axis=0)
    gain = (NEAR_GROUND_SCREEN - SCREEN_B) / SCREEN_A / far
    cover = coverage(box, w, h, ways)
    Image.fromarray(paint(photo, wt, cover, gain).round().astype(np.uint8)).save(OUT, quality=QUALITY)
    print(f"{OUT.name}: {w} x {h}, {len(ways)} roads, far ground median {far.round(1)}, gain {gain.round(3)}, "
          f"street pixels {(cover * wt).sum():.0f}, {OUT.stat().st_size} bytes")


def check() -> None:
    box = (0.0, 0.0, 100.0, 100.0)
    road = [(shapely.LineString([(0, 50), (100, 50)]), 10.0)]
    cover = coverage(box, 25, 25, road)  # 4 m a pixel: the road and its sidewalks are 15 m wide across the middle
    assert cover[12, 12] > 0.99 and cover[0, 12] == 0, "a road covers its own band and nothing far from it"
    assert abs(cover.sum(0).mean() * 4 - 15) < 2, "the band is as wide as the road and its sidewalks (the fill takes its edge)"
    red = cKDTree(np.array([[0.0, 0.0], [0.0, 1.0]]))
    wt = weight(np.array([[[0.0, REACH_M + 1]], [[0.0, REACH_M + 1 + FADE_M / 2]], [[0.0, REACH_M + 1 + 2 * FADE_M]]]), red)
    assert wt[0, 0] == 1 and abs(wt[1, 0] - 0.5) < 0.01 and wt[2, 0] == 0, "full in reach, fading, none past the fade"
    photo = np.full((1, 3, 3), 100.0)
    out = paint(photo, np.array([[0.0, 1.0, 1.0]]), np.array([[1.0, 0.0, 1.0]]), np.array([0.5, 0.5, 0.5]))
    assert (out[0, 0] == 100).all() and (out[0, 1] == 50).all() and (out[0, 2] == STREET_PICTURE).all(), "out of reach, toned, street"
    print("far_square_streets check passed")


if __name__ == "__main__":
    check() if "--check" in sys.argv else main()
