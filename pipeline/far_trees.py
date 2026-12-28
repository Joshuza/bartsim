"""Trees on the Red Line's far ground, so the hills beyond the corridor are not bare:
cheap trees, as far scenery need not be high quality.

The far ground (pipeline/red_line_ground.py far_<part>) reaches 3 km from the track with the aerial
photo blurred over it, and the skirt (far_skirt, 250 m cells, 20 m photo) carries on to 8 km. Seen
from the cab, the wooded canyons of the Berkeley Hills, Sweeney Ridge and San Bruno Mountain flatten
into dark smears, and the ridges on the skyline (Grizzly Peak, 4 km out) are on the skirt. This puts
a crown wherever the aerial shows canopy:
  canopy      a pixel of far_<part>.naip.jpg (12 m a pixel; the skirt's 20 m) that is green over both red and blue,
              darker than lawn and less saturated than watered turf (CANOPY_*). Measured: the Wildcat
              Canyon woods (74, 84, 73), a San Bruno Mountain grove (69, 81, 73), Sweeney Ridge woods
              (68, 77, 68); bay water (87, 105, 109), dry grass (105, 98, 88), the flats (98, 98, 98),
              a Lake Merced golf fairway (100, 115, 94) and a Colma cemetery lawn (94, 98, 83). Golf
              courses keep only their tree lines. A few dark ponds may pass (ASSUMED harmless out there).
  how many    CROWN_R_M crowns fill a canopy pixel, thinned with distance from the track: all of them
              out to FULL_M, then in proportion to FULL_M / d, each kept crown widened by 1 / sqrt(kept
              share) (up to MAX_WIDEN) so the hill keeps its cover with fewer crowns.
  where not   within NEAR_FROM_M of any Red track (the open-air plans' lidar trees stand there),
              inside the near tiles' building footprints, on San Francisco's own far ground, on
              the skirt where a far part lies over it or past SKIRT_TO_M (the haze's far end), and on
              the far world's asphalt and bridges (pipeline/far_world_streets.py): 135 of the skirt's
              crowns stood in its roads; and on airfields (pipeline/no_tree_areas.py).
  height      the surface drawn there: the near tile's ground where one lies (out to NEAR_M), else
              the part's own mesh, sunk as it is (the far ground's 3 m eases out by 500 m).
Sizes are ASSUMED: coast live oak and blue gum crowns on these slopes, 4 to 6 m across the radius
and 10 to 16 m tall, set by eye, not measured.

  tools/lidar/.venv/bin/python pipeline/far_trees.py [--part north]     (light: seconds per part)
Reads  data/red_line/ground/tiles.json, far_<part>.npz and .naip.jpg, the near tiles' .npz and .json,
       assets/sf/centerline_red*.json.
Writes data/red_line/ground/far_<part>_trees.npz (x, y, z, radius, height, yaw per crown;
       stamped), which blender/build_far_trees.py instances.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree
import shapely
from shapely import contains_xy
from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "blender"))
from fresh import loaded_hash, stamp  # noqa: E402
import no_tree_areas  # noqa: E402
loaded_hash(Path(__file__))

GROUND = ROOT / "data" / "red_line" / "ground"
SF = ROOT / "assets" / "sf"
SF_FAR = ROOT / "data" / "above_ground" / "far" / "far.json"  # San Francisco's own far ground: none there
PARTS = ("south", "millbrae", "west_oakland", "north", "skirt")
CELL_M = {"near": 10.0, "far": 50.0, "skirt": 250.0}  # red_line_ground CELL_M, FAR_CELL_M, SKIRT_CELL_M
NEAR_M = 300.0                           # red_line_ground NEAR_M: the near tiles reach this far
CANOPY_G_OVER_B, CANOPY_G_OVER_R, CANOPY_MAX_LUM, CANOPY_MAX_EXG = 6.0, 3.0, 85.0, 30.0
CROWN_R_M, CROWN_H_M = 4.5, 12.0         # ASSUMED, see the header
NEAR_FROM_M, FULL_M, MAX_WIDEN = 150.0, 500.0, 2.0
SKIRT_TO_M = 5000.0                      # sim/src/config.js DAYLIGHT.hazeFarM: past it the haze hides all
MAX_CROWNS = 25000                       # per part, so its instanced draw stays small


def track_tree() -> cKDTree:
    pts = [np.array(json.loads((SF / f).read_text())["points"], float)[:, 1:3]
           for f in ("centerline_red.json", "centerline_red_other.json", "centerline_red_millbrae.json")]
    return cKDTree(np.concatenate(pts))


def lattice(verts: np.ndarray, cell: float) -> dict:
    return {(int(i), int(j)): float(z) for i, j, z in zip(np.round(verts[:, 0] / cell), np.round(verts[:, 1] / cell), verts[:, 2])}


def bilinear(grid: dict, cell: float, xy: np.ndarray) -> np.ndarray:
    """Height at each point from the lattice corners round it; NaN where a corner is missing."""
    out = np.full(len(xy), np.nan)
    f = xy / cell
    ij = np.floor(f).astype(int)
    t = f - ij
    for k, ((i, j), (u, v)) in enumerate(zip(ij, t)):
        c = [grid.get((i + a, j + b)) for a, b in ((0, 0), (1, 0), (0, 1), (1, 1))]
        if None not in c:
            out[k] = (c[0] * (1 - u) + c[1] * u) * (1 - v) + (c[2] * (1 - u) + c[3] * u) * v
    return out


def canopy(naip: np.ndarray) -> np.ndarray:
    r, g, b = (naip[..., k].astype(np.float32) for k in range(3))
    return ((g - b > CANOPY_G_OVER_B) & (g - r > CANOPY_G_OVER_R) & ((r + g + b) / 3 < CANOPY_MAX_LUM)
            & (2 * g - r - b < CANOPY_MAX_EXG))


def near_ground(part: str, tiles: list[dict]) -> tuple[dict, list]:
    """The part's near tiles: their ground lattice and their building footprints (1 m wider)."""
    z, footprints = {}, []
    for t in tiles:
        if t["name"].startswith("near") and t.get("part") == part:
            z.update(lattice(np.load(GROUND / f"{t['name']}.npz")["verts"], CELL_M["near"]))
            info = GROUND / f"{t['name']}.json"
            if info.exists():
                footprints += [Polygon(b["outline"]).buffer(1.0) for b in json.loads(info.read_text())["buildings"]]
    return z, footprints


class Ground:
    """Where a crown may stand on one part, and the height of the surface drawn there: a near tile
    where one lies, else the part's own mesh. The skirt only where no far part lies over it."""

    def __init__(self, part: str, tiles: list[dict], tracks: cKDTree) -> None:
        self.part, self.tracks = part, tracks
        self.cell = CELL_M["skirt" if part == "skirt" else "far"]
        self.own = lattice(np.load(GROUND / f"far_{part}.npz")["verts"], self.cell)
        self.near, self.footprints = near_ground(part, tiles)
        self.over = [lattice(np.load(GROUND / f"far_{p}.npz")["verts"], CELL_M["far"]) for p in PARTS[:-1]] if part == "skirt" else []
        self.sf = json.loads(SF_FAR.read_text())["extent"]

    def allowed(self, xy: np.ndarray, d: np.ndarray) -> np.ndarray:
        e = self.sf
        ok = (d >= NEAR_FROM_M) & ~((xy[:, 0] > e["x0"]) & (xy[:, 0] < e["x1"]) & (xy[:, 1] > e["y0"]) & (xy[:, 1] < e["y1"]))
        if self.part == "skirt":
            ok &= d <= SKIRT_TO_M
            for g in self.over:
                ok &= np.isnan(bilinear(g, CELL_M["far"], xy))
        ok &= ~no_tree_areas.inside(xy)  # airfields: no tree inside the fence
        return ok & ~np.isnan(bilinear(self.own, self.cell, xy))

    def height(self, xy: np.ndarray, d: np.ndarray) -> np.ndarray:
        z = np.where(d < NEAR_M + 20, bilinear(self.near, CELL_M["near"], xy), np.nan)
        z = np.where(np.isnan(z), bilinear(self.own, self.cell, xy), z)
        for poly in self.footprints:
            z[contains_xy(poly, xy[:, 0], xy[:, 1])] = np.nan
        return z


def on_far_roads(xy: np.ndarray) -> np.ndarray:
    """Which places the far world's streets cover, its asphalt and its decks (data/far_world/streets_*.npz)."""
    tris = [d[f"{p}_{s}_v"][d[f"{p}_{s}_f"]][..., :2].astype(float) for f in sorted((ROOT / "data" / "far_world").glob("streets_*.npz"))
            for d in [np.load(f)] for p in ("inner", "outer") for s in ("asphalt", "deck")]
    hit = np.zeros(len(xy), bool)
    if tris:
        hit[np.unique(shapely.STRtree(shapely.polygons(np.concatenate(tris))).query(shapely.points(xy), predicate="intersects")[0])] = True
    return hit


def photo(part: str) -> np.ndarray:
    """The part's aerial as fetched (open_air_ground.darken_far keeps it as .naip.jpg once it scales the .jpg)."""
    naip = GROUND / f"far_{part}.naip.jpg"
    return np.asarray(Image.open(naip if naip.exists() else GROUND / f"far_{part}.jpg").convert("RGB"))


def part_trees(part: str, tiles: list[dict], tracks: cKDTree, seed: int) -> dict:
    box = np.load(GROUND / f"far_{part}.npz")["box"]
    ground = Ground(part, tiles, tracks)
    naip = photo(part)
    h, w = naip.shape[:2]
    px = np.array([(box[2] - box[0]) / w, (box[3] - box[1]) / h])
    rows, cols = np.nonzero(canopy(naip))
    centre = np.column_stack([box[0] + (cols + 0.5) * px[0], box[3] - (rows + 0.5) * px[1]])
    d = tracks.query(centre)[0]
    on = ground.allowed(centre, d)
    centre, d = centre[on], d[on]
    share = np.minimum(1.0, FULL_M / d)  # crowns kept, of those that would fill the pixel
    want = px[0] * px[1] / (math.pi * CROWN_R_M ** 2) * share
    scale = min(1.0, MAX_CROWNS / max(want.sum(), 1.0))
    rng = np.random.default_rng(seed)
    n = rng.poisson(want * scale)
    at = np.repeat(centre, n, axis=0) + rng.uniform(-0.5, 0.5, (n.sum(), 2)) * px
    widen = np.minimum(MAX_WIDEN, 1 / np.sqrt(np.repeat(share * scale, n)))
    dd = tracks.query(at)[0]
    z = np.where(ground.allowed(at, dd), ground.height(at, dd), np.nan)  # a jittered crown can step off an edge
    ok = ~np.isnan(z)
    ok[ok] = ~on_far_roads(at[ok])
    m = int(ok.sum())
    radius = CROWN_R_M * widen[ok] * rng.uniform(0.75, 1.3, m)
    height = CROWN_H_M * np.sqrt(widen[ok]) * rng.uniform(0.8, 1.35, m)
    print(f"[far_trees] {part}: {len(centre)} canopy pixels, {m} crowns (kept share x{scale:.2f}), "
          f"radius {radius.mean() if m else 0:.1f} m mean", flush=True)
    return dict(x=at[ok, 0], y=at[ok, 1], z=z[ok], radius=radius, height=height,
                yaw=rng.uniform(0, 2 * math.pi, m))


def check() -> None:
    naip = np.array([[[74, 84, 73], [69, 81, 73], [87, 105, 109], [105, 98, 88], [98, 98, 98], [100, 115, 94], [94, 98, 83]]], np.uint8)
    assert canopy(naip).tolist() == [[True, True] + [False] * 5], "woods in; water, grass, flats, fairway and lawn out"
    grid = {(0, 0): 0.0, (1, 0): 10.0, (0, 1): 0.0, (1, 1): 10.0}
    got = bilinear(grid, 10.0, np.array([[5.0, 5.0], [15.0, 5.0]]))
    assert got[0] == 5.0 and np.isnan(got[1]), got
    far = ROOT / "data" / "far_world"
    road = next(far.glob("streets_*.npz"), None)
    if road is not None:  # a point in the middle of a far road's first triangle stands in the road
        d = np.load(road)
        first = d["inner_asphalt_v"][d["inner_asphalt_f"][0]][:, :2].astype(float).mean(0)
        assert on_far_roads(np.array([first, first + 1e5])).tolist() == [True, False], "no crown on a far road"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=PARTS)
    args = ap.parse_args()
    check()
    tiles = json.loads((GROUND / "tiles.json").read_text())["tiles"]
    tracks = track_tree()
    for i, part in enumerate(PARTS):
        if args.part and part != args.part:
            continue
        t = next(t for t in tiles if t["name"] == f"far_{part}")
        out = GROUND / f"far_{part}_trees.npz"
        np.savez_compressed(out, **part_trees(part, tiles, tracks, 7100 + i))
        stamp(out, Path(__file__), t["s0"], t["s1"])


if __name__ == "__main__":
    main()
