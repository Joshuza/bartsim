"""The houses and trees of the far world, one file for each stretch of track.

  houses   every footprint of the map that no nearer model draws, as its smallest rectangle (pipeline/far_city.py). The
           towers the near tiles draw stand here as well, a little smaller, so that the skyline is there before the tile
  roofs    the aerial's colour, brought to the warmth and the range of the roofs drawn near the track
  trees    where the aerial's infrared shows leaves, off the streets, roofs, water and airfields. Past DETAIL_M fewer
           and wider ones. They begin where the open-air plans' trees end, on the near tiles too
Each belongs to the stretch and the part of the 50 m cell it stands in.

Buildings: Overture Maps (pipeline/far_city.py, ODbL). Aerial: USGS NAIP Plus (pipeline/far_world_picture.py).
Reads  data/far_world/ground.npz, aerial.png and streets_<stretch>.npz, data/far_city/buildings.parquet, data/red_line/ground/near_s*.npz
       data/far_world/leaves/, squares of the infrared aerial as leaves or none, fetched once
Writes data/far_world/town_<where the stretch begins>.npz:  house_* and tree_*, a row each
Run    far_world_town.py [stretch ...]      all of them when none is named
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import shapely
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]
import build_centerline as bc  # noqa: E402
import far_city as fc  # noqa: E402
import far_trees as ft  # noqa: E402
import far_world_ground as fg  # noqa: E402
import far_world_picture as fp  # noqa: E402
import fetch_ortho  # noqa: E402
import no_tree_areas  # noqa: E402
import red_line_ground as rg  # noqa: E402
from far_world_roads import Modelled  # noqa: E402
from fresh import loaded_hash, stamp, why_stale  # noqa: E402
from glb_file import accessor, read_glb  # noqa: E402

loaded_hash(Path(__file__))

DETAIL_M = 1000.0
# So that half the roof area comes out darker than sRGB (102, 98, 86), lit, as on the roofs drawn near the track; the
# spread is theirs too, as the aerial's is blurred away. FAR_CITY_GAIN is sim/src/config.js paintGain for far_city.
ROOF_LIT, ROOF_SPREAD, FAR_CITY_GAIN = (85, 83, 74), 2.0, (0.74, 0.76, 0.76)
STRETCH_REACH_M = 3000.0   # the stretches begin this far apart (blender/build_far_world.py)
# Leaves are alive in the infrared and dark; a watered lawn shines in it (184 to 186 against 150 to 161 in the woods round El
# Cerrito del Norte). Dry lawns look like leaves to it, so where the map has a lawn only what is as dark as a crown counts.
# Set by eye over El Cerrito del Norte, Berkeley and Colma.
LEAF_PX_M, LEAF_SQUARE_PX, LEAF_LEAST, LEAF_LIGHT, LAWN_SHINE, SHINE_PX, CROWN_LIGHT = 3.0, 2000, 0.04, 150.0, 176.0, 5, 112.0
LAWNS = ("cemetery", "golf_course", "fairway", "grass", "pitch", "green", "tee", "recreation_ground", "village_green")
MOST_TREES = ROOT / "data" / "far_world" / "most_trees.json"  # how many trees a model draws at most: all of them, twice as many, cost High
                           # 1 to 1.4 ms a frame at El Cerrito Plaza and Balanced up to 3 (measured)
OFF_WALL_M = 1.0           # a trunk nearer than this to a drawn building may stand in it
CURVE_BITS = 16            # of each coordinate along evenly()'s curve
PLAN_TREES_M = 155.0       # on the near tiles the open-air plans plant to 150 m (open_air_data.NEAR_M); half a crown past it
OFF_HOUSE_M, OFF_SHORE_M = 1.0, 3.0
SEED = 1184


class Aerial:
    """The balanced aerial of the whole line: a guide, no pixel of it is shown."""

    def __init__(self, box: tuple[float, ...]) -> None:
        if not fp.AERIAL.exists():
            raise SystemExit("data/far_world/aerial.png is missing. Run pipeline/far_world_picture.py first")
        self.box, self.image = box, Image.open(fp.AERIAL).convert("RGB")

    def cut(self, cells: np.ndarray, margin: int) -> tuple[np.ndarray, tuple[int, int]]:
        """(pixels round these places with a margin, the first column and row)."""
        low, high = cells.min(0), cells.max(0)
        x = np.array([low[0], high[0]]) - self.box[0]
        y = self.box[3] - np.array([high[1], low[1]])
        first = np.maximum(np.floor([x[0] / fp.PX_M, y[0] / fp.PX_M]).astype(int) - margin, 0)
        last = np.minimum(np.ceil([x[1] / fp.PX_M, y[1] / fp.PX_M]).astype(int) + margin, self.image.size)
        return np.asarray(self.image.crop((*first, *last))), tuple(first)

    def colours(self, xy: np.ndarray) -> np.ndarray:
        """sRGB at each point, the middle value of the nine pixels there."""
        img = np.asarray(self.image)
        c, r = ((xy[:, 0] - self.box[0]) / fp.PX_M).astype(int), ((self.box[3] - xy[:, 1]) / fp.PX_M).astype(int)
        nine = [img[np.clip(r + i, 0, img.shape[0] - 1), np.clip(c + j, 0, img.shape[1] - 1)] for i in (-1, 0, 1) for j in (-1, 0, 1)]
        return np.median(nine, 0)


def like_the_near_roofs(srgb: np.ndarray) -> np.ndarray:
    linear = lambda c: ((np.asarray(c, float) / 255 + 0.055) / 1.055) ** 2.4  # noqa: E731
    c = linear(srgb)
    c = linear(ROOF_LIT) * np.clip((c / np.median(c, 0)) ** ROOF_SPREAD, 0.3, 4) / FAR_CITY_GAIN
    return np.clip((1.055 * c ** (1 / 2.4) - 0.055) * 255, 0, 255).astype(np.uint8)


def houses(ground: fg.Ground, photo: Aerial) -> dict[str, np.ndarray]:
    """Every building of ours along the whole line."""
    b = fc.rectangles()
    xy = np.column_stack([b["x"], b["y"]])
    whose, inner = ground.owner(xy)
    track = fc.tracks()[0][:, 1:3]
    away = cKDTree(track).query(xy)[0]
    gap = cKDTree(fc.drawn()).query(xy)[0]
    thin = np.minimum(b["w"], b["d"])
    theirs = np.isin(b["osm"], list(fc.drawn_by_open_air()))
    # Over a tunnel there are no near tiles, so there the houses right over the track are ours too.
    ours = ~theirs & ((away > fc.FROM_M) | ~ground.near(xy)) & (gap > np.maximum(5.0, 0.45 * thin))
    tower = ~ours & (b["h"] >= fc.SKYLINE_H) & (thin > 4 * fc.INSIDE_M)
    less = 2 * fc.INSIDE_M * tower
    b.update(w=b["w"] - less, d=b["d"] - less, h=b["h"] - (fc.INSIDE_M + 0.06 * b["h"]) * tower)
    z = ground.surface(xy)
    keep = (ours | tower) & ~np.isnan(whose) & ~np.isnan(z) & ~fc.over_track(b, track) & ~fc.slivers(b)
    bc.log(f"  far world: {keep.sum()} buildings, {int((keep & tower).sum())} of them towers the near tiles draw too")
    out = {k: v[keep] for k, v in b.items() if k != "osm"}
    return {**out, "z": z[keep], "stretch": whose[keep], "inner": inner[keep], "east": xy[keep, 0] > fc.BAY_X,
            "roof": like_the_near_roofs(photo.colours(xy[keep]))}


def leaf_kind(nir: np.ndarray, red: np.ndarray, green: np.ndarray) -> np.ndarray:
    """0 for no leaf, 1 for a leaf, 2 for one as dark as a crown."""
    light = (red + green) / 2
    leaf = ((nir - red) / np.maximum(nir + red, 1) > LEAF_LEAST) & (light < LEAF_LIGHT) & (ndimage.uniform_filter(nir, SHINE_PX) < LAWN_SHINE)
    return (leaf * (1 + (light < CROWN_LIGHT))).astype(np.uint8)


def leaves(line: rg.Line, column: int, row: int) -> np.ndarray:
    """One square of leaf_kind()s, LEAF_PX_M to the pixel, north up. Fetched the first time (USGS NAIP Plus, public domain)."""
    path, size = fg.OUT / "leaves" / f"{column}_{row}.png", LEAF_SQUARE_PX * LEAF_PX_M
    if not path.exists():
        west, south = column * size, row * size
        lon0, lat0, lon1, lat1 = rg.lonlat_box(line, west, south, west + size, south + size)
        tall = round(LEAF_SQUARE_PX * (lat1 - lat0) / (lon1 - lon0))
        img = rg.retry(fetch_ortho.export, lon0, lat0, lon1, lat1, LEAF_SQUARE_PX, tall, "3,0,1").resize((LEAF_SQUARE_PX,) * 2, Image.BILINEAR)
        path.parent.mkdir(exist_ok=True)
        Image.fromarray(leaf_kind(*np.moveaxis(np.asarray(img, np.float32), -1, 0))).save(path)
    return np.asarray(Image.open(path))


def leafy_places(ground: fg.Ground, start: float) -> np.ndarray:
    """The middle of every leaf pixel in the squares this stretch reaches."""
    line, size = rg.Line(), LEAF_SQUARE_PX * LEAF_PX_M
    areas = fp.mapped(line)
    lawns = shapely.STRtree(np.concatenate([areas[k] for k in LAWNS if k in areas]))
    cells = ground.cells[ground.stretch == start] * fg.CELL_M
    out = []
    for column, row in np.unique(np.floor(cells / size).astype(int), axis=0):
        kind = leaves(line, column, row)
        j, i = np.nonzero(kind)
        at = np.column_stack([column * size + (i + 0.5) * LEAF_PX_M, (row + 1) * size - (j + 0.5) * LEAF_PX_M])
        light = np.flatnonzero(kind[j, i] == 1)
        on_lawn = light[np.unique(lawns.query(shapely.points(at[light]), predicate="intersects")[0])]
        out.append(np.delete(at, on_lawn, 0))
    return np.concatenate(out)


class NearTiles:
    """The near tiles of one stretch: how high their ground lies, and their streets."""

    def __init__(self, start: float) -> None:
        self.grid, tris = {}, []
        for path in rg.OUT.glob("near_s*_streets.npz"):
            tile = path.with_name(path.name.replace("_streets", ""))
            if abs(float(path.stem.split("_")[1][1:]) - start - fg.STRETCH_M / 2) <= STRETCH_REACH_M:
                self.grid.update(ft.lattice(np.load(tile)["verts"], ft.CELL_M["near"]))
                d = np.load(path)
                tris += [d[f"{k}_v"][d[f"{k}_t"]][..., :2] for k in ("road", "walk") if len(d[f"{k}_t"])]
        self.streets = shapely.STRtree(shapely.polygons(np.concatenate(tris).astype(float)) if tris else [])

    def on_streets(self, at: np.ndarray) -> np.ndarray:
        hit = np.zeros(len(at), bool)
        hit[np.unique(self.streets.query(shapely.points(at), predicate="intersects")[0])] = True
        return hit


def in_house(at: np.ndarray, h: dict[str, np.ndarray]) -> np.ndarray:
    """Which places lie in one of the four nearest houses or right beside it."""
    if len(h["x"]) < 4:
        return np.zeros(len(at), bool)
    k = cKDTree(np.column_stack([h["x"], h["y"]])).query(at, k=4)[1]
    dx, dy = at[:, None, 0] - h["x"][k], at[:, None, 1] - h["y"][k]
    c, s = np.cos(h["yaw"][k]), np.sin(h["yaw"][k])
    return ((np.abs(dx * c + dy * s) < h["w"][k] / 2 + OFF_HOUSE_M) & (np.abs(dy * c - dx * s) < h["d"][k] / 2 + OFF_HOUSE_M)).any(1)


def on_streets(at: np.ndarray, start: float) -> np.ndarray:
    """Which places the asphalt covers, and its bridges with it: this stretch's and its neighbours', as a crown jittered
    over the seam stood in the next one's road."""
    files = [f for f in sorted(fg.OUT.glob("streets_*.npz")) if abs(float(f.stem.split("_")[1]) - start) <= STRETCH_REACH_M]
    tris = np.concatenate([d[f"{p}_{s}_v"][d[f"{p}_{s}_f"]][..., :2] for f in files for d in [np.load(f)] for p in ("inner", "outer") for s in ("asphalt", "deck")])
    hit = np.zeros(len(at), bool)
    hit[np.unique(shapely.STRtree(shapely.points(at)).query(shapely.polygons(tris.astype(float)), predicate="intersects")[1])] = True
    return hit


def drawn_buildings(h: dict[str, np.ndarray]) -> shapely.STRtree:
    """The buildings as they are drawn, from above: the near tiles' (red_ground), the open-air plans' and the far houses h of
    every stretch. They differ a little from the map's footprints, and 48 trees stood in the near tiles'."""
    c, s = np.cos(h["yaw"]), np.sin(h["yaw"])
    along, across = np.stack([c, s], -1) * h["w"][:, None] / 2, np.stack([-s, c], -1) * h["d"][:, None] / 2
    middle = np.column_stack([h["x"], h["y"]])
    corner = [middle - along - across, middle + along - across, middle + along + across, middle - along + across]
    seen = [np.stack([corner[0], corner[a], corner[a + 1]], 1) for a in (1, 2)]
    seen += [d["tris"][d["part"] == 1][..., :2] for f in sorted((ROOT / "data" / "open_air").glob("*/plan_s*.npz")) for d in [np.load(f)] if "part" in d]
    for path in sorted((ROOT / "assets" / "sf" / "ground_red").glob("near_s*.glb")):
        if ".web" in path.name:
            continue
        gltf, blob = read_glb(path)
        for node in gltf["nodes"]:
            if "mesh" not in node or not node.get("name", "").endswith("_buildings"):
                continue
            assert not {"rotation", "scale", "matrix"} & set(node), f"{path.name}: {node['name']} is turned or scaled"
            for part in gltf["meshes"][node["mesh"]]["primitives"]:
                corners = accessor(gltf, blob, part["attributes"]["POSITION"]) + node.get("translation", (0, 0, 0))
                seen.append(corners[accessor(gltf, blob, part["indices"]).ravel()].reshape(-1, 3, 3)[..., [0, 2]] * (1, -1))
    flat = shapely.polygons(np.concatenate(seen).astype(float))
    return shapely.STRtree(flat[shapely.area(flat) > 0.01])  # a wall seen from above is a line


def evenly(xy: np.ndarray) -> np.ndarray:
    """The rows in an order whose every first part is spread evenly over the ground: along a curve that keeps neighbours together
    (Morton's), then by the reversed bits of their number on it, so the first half is every second tree."""
    q = ((xy - xy.min(0)) / max(np.ptp(xy, axis=0).max(), 1) * (2**CURVE_BITS - 1)).astype(np.int64)
    curve = sum((q[:, axis] >> bit & 1) << (2 * bit + axis) for bit in range(CURVE_BITS) for axis in (0, 1))
    number = np.arange(len(xy))
    turned = sum((number >> bit & 1) / 2.0 ** (bit + 1) for bit in range(24))
    return np.argsort(curve, kind="stable")[np.argsort(turned, kind="stable")]


def fewer(t: dict[str, np.ndarray], start: float, buildings: shapely.STRtree, most: dict[str, int]) -> dict[str, np.ndarray]:
    """The trees without those in a drawn building, and of each model's no more than it may have, thinned evenly."""
    xy = np.column_stack([t["x"], t["y"]]).astype(float)
    clear = np.ones(len(xy), bool)
    clear[np.unique(buildings.query(shapely.points(xy), predicate="dwithin", distance=OFF_WALL_M)[0])] = False
    keep = np.zeros(len(xy), bool)
    for kind, close in (("trees", True), ("trees_far", False)):
        for part, inner in (("inner", True), ("outer", False)):
            mine = np.flatnonzero(clear & (t["close"] == close) & (t["inner"] == inner))
            if len(mine):
                keep[mine[evenly(xy[mine])[: most.get(f"{kind}_{part}_{start:.0f}.glb", 0)]]] = True
    return {k: v[keep] for k, v in t.items()}


def owner(ground: fg.Ground, at: np.ndarray, away: np.ndarray, beside: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(the stretch, whether it is the inner part) of each place; a near tile's belongs to the track beside it."""
    whose, inner = ground.owner(at)
    near = ground.near(at) & (away > PLAN_TREES_M)
    return np.where(near, fg.stretch_of(beside), whose), inner | near


def trees(ground: fg.Ground, start: float, h: dict[str, np.ndarray], keep_off: shapely.Geometry, track: cKDTree, track_s: np.ndarray) -> dict[str, np.ndarray]:
    """The crowns of one stretch. h: every building there, ours or not."""
    rng = np.random.default_rng(SEED + int(start) % 100_003)
    at = leafy_places(ground, start)
    away, i = track.query(at)
    mine = owner(ground, at, away, track_s[i])[0] == start
    at, share = at[mine], np.minimum(1, DETAIL_M / np.maximum(away[mine], 1.0)) ** 1.5
    tiles = NearTiles(start)
    free = ~in_house(at, h) & ~on_streets(at, start) & ~tiles.on_streets(at)
    at, share = at[free], share[free]
    count = rng.poisson(LEAF_PX_M ** 2 / (math.pi * ft.CROWN_R_M ** 2) * share)
    at, share = np.repeat(at, count, 0), np.repeat(share, count)
    at = at + rng.uniform(-LEAF_PX_M / 2, LEAF_PX_M / 2, at.shape)
    away, i = track.query(at)
    whose, inner = owner(ground, at, away, track_s[i])
    near = ground.near(at)
    z = np.where(near, ft.bilinear(tiles.grid, ft.CELL_M["near"], at), ground.surface(at))
    ok = (whose == start) & ~np.isnan(z) & (~near | (away > PLAN_TREES_M)) & ~in_house(at, h) & ~on_streets(at, start) & ~tiles.on_streets(at) & ~shapely.contains_xy(keep_off, *at.T)
    ok &= ~no_tree_areas.inside(at)  # airfields: no tree inside the fence
    ok &= ~no_tree_areas.inside(at, where=no_tree_areas.not_leaves())  # the port's containers
    at, share, n = at[ok], share[ok], int(ok.sum())
    wide = np.minimum(ft.MAX_WIDEN, 1 / np.sqrt(share))
    return {"x": at[:, 0], "y": at[:, 1], "z": z[ok], "inner": inner[ok], "close": track.query(at)[0] < DETAIL_M,
            "radius": ft.CROWN_R_M * wide * rng.uniform(0.75, 1.3, n), "height": ft.CROWN_H_M * np.sqrt(wide) * rng.uniform(0.8, 1.35, n),
            "yaw": rng.uniform(0, 2 * math.pi, n)}


def make(wanted: list[float]) -> None:
    ground = fg.load()
    photo = Aerial(ground.box)
    town = houses(ground, photo)
    along = fc.tracks()[0]
    track = cKDTree(along[:, 1:3])
    every = fc.rectangles()
    freeways = Modelled()
    roads = shapely.buffer(freeways.lines, freeways.wide / 2 + 2)
    keep_off = shapely.union_all([*roads, *shapely.buffer(np.array(ground.shore.pieces), OFF_SHORE_M)])
    shapely.prepare(keep_off)
    buildings, most = drawn_buildings(town), json.loads(MOST_TREES.read_text())
    for start in wanted or np.unique(ground.stretch):
        reason = why_stale(fg.OUT / f"streets_{start:.0f}.npz", ROOT / "pipeline" / "far_world_streets.py")
        if reason:
            raise SystemExit(f"streets_{start:.0f}.npz: {reason}. Run pipeline/far_world_streets.py")
        mine = town["stretch"] == start
        h = {k: v[mine] for k, v in town.items() if k != "stretch"}
        span = ground.cells[ground.stretch == start] * fg.CELL_M
        here = np.all([(every[k] > span[:, a].min() - 100) & (every[k] < span[:, a].max() + 150) for a, k in enumerate("xy")], axis=0)
        t = trees(ground, start, {k: v[here] for k, v in every.items()}, keep_off, track, along[:, 0])
        t = fewer(t, start, buildings, most)
        path = fg.OUT / f"town_{start:.0f}.npz"
        np.savez_compressed(path, **{f"house_{k}": v for k, v in h.items()}, **{f"tree_{k}": v for k, v in t.items()})
        stamp(path, Path(__file__), float(start), float(start + fg.STRETCH_M))
        bc.log(f"  {path.name}: {len(h['x'])} houses, {len(t['x'])} trees, {int(t['close'].sum())} of them near")


def check() -> None:
    h = {k: np.array(v, float) for k, v in dict(x=[0, 100, 200, 300], y=[0, 0, 0, 0], w=[20] * 4, d=[10] * 4, yaw=[math.pi / 2, 0, 0, 0]).items()}
    assert in_house(np.array([[0.0, 9.0], [9.0, 0.0], [109.0, 0.0]]), h).tolist() == [True, False, True], "a turned house is turned"
    patch = lambda *c: leaf_kind(*(np.full((9, 9), float(v)) for v in c))[4, 4]  # noqa: E731
    assert [patch(161, 87, 106), patch(150, 135, 135), patch(186, 116, 134), patch(90, 110, 100)] == [2, 1, 0, 0], "a dark wood, a pale one, a watered lawn, a roof"
    xy = np.random.default_rng(1).uniform(0, 1000, (8000, 2))
    squares = lambda p: np.histogram2d(*p.T, bins=10, range=[[0, 1000]] * 2)[0]  # noqa: E731
    assert abs(squares(xy[evenly(xy)[:4000]]) / squares(xy) - 0.5).max() < 0.12, "half the trees are half of every square"
    some = {"x": xy[:, 0], "y": xy[:, 1], "close": np.ones(8000, bool), "inner": np.ones(8000, bool)}
    few = fewer(some, 0.0, shapely.STRtree([shapely.box(100, 100, 300, 300)]), {"trees_inner_0.glb": 3000})
    assert len(few["x"]) == 3000 and not ((abs(few["x"] - 200) < 101) & (abs(few["y"] - 200) < 101)).any(), "none in the building, no more than may be"
    grey = like_the_near_roofs(np.array([[90, 90, 90], [120, 120, 120], [150, 150, 150]]))
    assert grey[0, 0] < grey[1, 0] < grey[2, 0] and abs(int(grey[1, 0]) - 98) < 4, "the middle roof has the near roofs' tone"


if __name__ == "__main__":
    check()
    if "--check" not in sys.argv:
        make([float(a) for a in sys.argv[1:]])
