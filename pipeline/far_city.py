"""WARNING: a full rerun moves about 16,000 far buildings against the shipped ones. Its inputs changed
since the shipped data/far_city/city.npz was made, and any added or dropped building shifts the seeded draws that thin
the small far houses. Compare a rerun's city.npz and tiles with the shipped ones before using anything from it.

The city beyond the corridor: every building from the edge of the open-air tiles out to about 4 km,
so Oakland's towers stand on the skyline and the hills carry their houses, as they do through the
real windscreen (BART's Cab Cam at s -1000, 20500 and 34500). Past about 600 m the world was bare.

Footprints and heights: Overture Maps buildings (ODbL; it joins OpenStreetMap, Microsoft's and
Esri's footprints), fetched once by fetch(). A footprint
with no height takes its floors, else DEFAULT_H_M by its area (ASSUMED).

Each footprint becomes its smallest rectangle. Kept, in this order:
  open sky    within TO_M of track that is open to the sky; from a tunnel nothing is seen;
  not drawn   no nearer than FROM_M to any track, and not one the open-air tiles, the near tiles or
              San Francisco's far ground already draw (the same centre within half its width);
  in sight    a line from an eye EYE_UP_M over the track (the cab, with room for the outside camera)
              reaches its roof over the ground and the buildings between (a 12 m height map, one sweep of
              SWEEP_AZ directions from every EYE_STEP_M of open track). A flat city hides its own back
              rows, so this takes out most of them and nothing that shows.
The roof's colour is a number read from the aerial photo at its centre; no photo ships in the model.

  uv run --no-project --with duckdb --with numpy --with scipy --with shapely --with pillow python pipeline/far_city.py [--fetch] [--to DIR] [--check]
Reads  data/far_city/buildings.parquet, data/red_line/ground (far_<part>.npz and .jpg, near tiles),
       data/open_air/*/plan_s*.json, data/above_ground/far/far.json and dem.npz, assets/sf/centerline*.json,
       assets/sf/far_terrain.glb (the ground the houses in San Francisco's square stand on)
Writes data/far_city/city.npz, or --to DIR/city.npz (x, y, z, w, d, yaw, h, roof rgb, s, side, east bay flag), read by
       blender/build_far_city.py.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "blender"), str(ROOT / "pipeline")]
from open_air_drawn import drawn_by_open_air  # noqa: E402
import far_trees as ft  # noqa: E402  (the drawn ground's height lookup)

OUT = ROOT / "data" / "far_city"
SF = ROOT / "assets" / "sf"
ORIGIN = (37.7369, -122.4352)  # pipeline/build_centerline.py
RELEASE, BOX = "2026-11-18.0", (-122.53, 37.555, -122.19, 37.985)
FROM_M, TO_M = 200.0, 4200.0
EYE_UP_M, EYE_STEP_M, SWEEP_AZ, SWEEP_STEP_M, RASTER_M = 14.0, 200.0, 900, 12.0, 12.0
FLOOR_M = 3.3
SLIVER_M, SLIVER_TALL, SLIVER_H = 6.0, 3.0, 12.0  # a box narrower than this, taller than so many widths and than this is a sliver
DEFAULT_H_M = ((250.0, 6.0), (900.0, 8.0), (math.inf, 9.0))  # footprint area up to this: height
LEAST_AREA, LEAST_H = 45.0, 3.0   # sheds and carports are left out
BAY_X = 8000.0   # metres east of the origin: the middle of the Bay, past Hunters Point and the airport
SKYLINE_H, INSIDE_M = 24.0, 1.5     # towers the near tiles draw are drawn here as well, this far inside them
CLEAR_M = 12.0  # no box comes nearer the track than this, above ground or over a subway: both tracks, their fences and the train
FULL_M, SMALL_AREA, SMALL_H = 1300.0, 350.0, 10.0  # past FULL_M only FULL_M / d of the small ones are kept
OPEN_KINDS = {"at_grade", "bridge", "cut", "embankment"}
# Masts the map lists as buildings. Sutro Tower stood as a solid block 298 m tall over Glen Park; its landmark model
# (blender/landmarks_west_skyline.py) draws it as it is. main() drops them last, by place (mast_places),
# so the draw that thins the far houses goes as it did before and the rest stand where the live files have them.
MASTS = ("r3829019",)


def fetch() -> None:
    import duckdb  # noqa: PLC0415
    w, s, e, n = BOX
    db = duckdb.connect()
    db.execute("install spatial; load spatial; install httpfs; load httpfs; set s3_region='us-west-2'; set memory_limit='2GB'")
    db.execute(f"""copy (select list_transform(sources, lambda s: s.record_id) as records, height, num_floors, subtype, class, st_aswkb(geometry) as wkb
        from read_parquet('s3://overturemaps-us-west-2/release/{RELEASE}/theme=buildings/type=building/*', hive_partitioning=1)
        where bbox.xmin > {w} and bbox.xmax < {e} and bbox.ymin > {s} and bbox.ymax < {n})
        to '{OUT / 'buildings.parquet'}' (format parquet)""")


def rectangles() -> dict[str, np.ndarray]:
    """Every footprint's smallest rectangle in the local frame, with its height."""
    import duckdb  # noqa: PLC0415
    import shapely  # noqa: PLC0415
    rows = duckdb.sql(f"select height, num_floors, wkb, list_filter(records, lambda r: r like 'w%@%')[1] as osm from '{OUT / 'buildings.parquet'}'").fetchnumpy()
    a, f = 6378137.0, 1 / 298.257223563
    e2, sn = f * (2 - f), math.sin(math.radians(ORIGIN[0]))
    per_n = math.radians(a * (1 - e2) / (1 - e2 * sn * sn) ** 1.5)
    per_e = math.radians(a / math.sqrt(1 - e2 * sn * sn) * math.cos(math.radians(ORIGIN[0])))
    geo = shapely.from_wkb([bytes(b) for b in rows["wkb"]])
    geo = shapely.transform(geo, lambda p: (p - (ORIGIN[1], ORIGIN[0])) * (per_e, per_n))
    area = shapely.area(geo)
    rect = shapely.minimum_rotated_rectangle(geo)
    ok = (area >= LEAST_AREA) & (shapely.get_type_id(rect) == 3)
    corners = shapely.get_coordinates(rect[ok]).reshape(-1, 5, 2)
    u, v = corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 1]
    h = np.ma.filled(rows["height"], np.nan).astype(float)[ok]
    floors = np.ma.filled(rows["num_floors"].astype(float), np.nan)[ok]
    by_area = np.select([area[ok] < lim for lim, _ in DEFAULT_H_M], [m for _, m in DEFAULT_H_M])
    h = np.where(h > 0, h, np.where(floors > 0, floors * FLOOR_M, by_area))
    # A rectangle round an L or a ring would stand as a block twice the real one: it shrinks to the real area.
    wide, deep = np.hypot(*u.T), np.hypot(*v.T)
    shrink = np.sqrt(np.clip(area[ok] / np.maximum(wide * deep, 1.0), 0.35, 1.0))
    c = corners[:, :4].mean(1)
    keep = h >= LEAST_H
    return dict(x=c[keep, 0], y=c[keep, 1], w=(wide * shrink)[keep], d=(deep * shrink)[keep],
                yaw=np.arctan2(u[:, 1], u[:, 0])[keep], h=h[keep],
                osm=np.array([int(str(r)[1:].split("@")[0]) if str(r).startswith("w") else 0 for r in np.ma.filled(rows["osm"], "")])[ok][keep])


def mast_places() -> np.ndarray:
    """The middles of the MASTS' footprints, as rectangles() places them."""
    import duckdb  # noqa: PLC0415
    import shapely  # noqa: PLC0415
    ids = " or ".join(f"array_to_string(records, ',') like '%{m}@%'" for m in MASTS)
    wkb = duckdb.sql(f"select wkb from '{OUT / 'buildings.parquet'}' where {ids}").fetchnumpy()["wkb"]
    a, f = 6378137.0, 1 / 298.257223563
    e2, sn = f * (2 - f), math.sin(math.radians(ORIGIN[0]))
    per_n = math.radians(a * (1 - e2) / (1 - e2 * sn * sn) ** 1.5)
    per_e = math.radians(a / math.sqrt(1 - e2 * sn * sn) * math.cos(math.radians(ORIGIN[0])))
    geo = shapely.transform(shapely.from_wkb([bytes(w) for w in wkb]), lambda p: (p - (ORIGIN[1], ORIGIN[0])) * (per_e, per_n))
    return shapely.get_coordinates(shapely.minimum_rotated_rectangle(geo)).reshape(-1, 5, 2)[:, :4].mean(1)


def tracks() -> tuple[np.ndarray, np.ndarray]:
    """(s, x, y, z) along the Red Line and the Millbrae leg, every track point, and which are open to the sky."""
    pts, is_open = [], []
    for name in ("centerline_red", "centerline_red_millbrae"):
        d = json.loads((SF / f"{name}.json").read_text())
        p = np.array([q[:4] for q in d["points"]], float)
        o = np.zeros(len(p), bool)
        for g in d["segments"]:
            if g["kind"] in OPEN_KINDS:
                o |= (p[:, 0] >= g["s0"]) & (p[:, 0] <= g["s1"])
        pts.append(p)
        is_open.append(o)
    return np.concatenate(pts), np.concatenate(is_open)


def drawn() -> np.ndarray:
    """Centres of every building the older ground models draw (the open-air tiles' go by their OSM ids)."""
    at = []
    for path in (ROOT / "data" / "red_line" / "ground").glob("near_s*.json"):
        at += [np.mean(b["outline"], 0)[:2] for b in json.loads(path.read_text())["buildings"]]
    c = json.loads((SF / "centerline.json").read_text())["points"]
    corridor = cKDTree(np.array([p[1:3] for p in c if -60 <= p[0] <= 1620], float))
    sf = np.array([np.mean(b["outline"], 0)[:2] for b in json.loads((ROOT / "data/above_ground/far/far.json").read_text())["buildings"]])
    return np.concatenate([np.array(at), sf[corridor.query(sf)[0] < 1200.0]])  # build_far_terrain.py BUILDINGS_TO


class Surface:
    """Height of the ground drawn at a point, from the finest mesh lying there."""

    def __init__(self) -> None:
        self.parts = [(50.0, ft.lattice(np.load(ft.GROUND / f"far_{p}.npz")["verts"], 50.0)) for p in ft.PARTS[:-1]]
        self.parts.append((250.0, ft.lattice(np.load(ft.GROUND / "far_skirt.npz")["verts"], 250.0)))

    def __call__(self, xy: np.ndarray) -> np.ndarray:
        z = np.full(len(xy), np.nan)
        for cell, grid in self.parts:
            gap = np.isnan(z)
            if gap.any():
                z[gap] = ft.bilinear(grid, cell, xy[gap])
        return z


FAR_TERRAIN = SF / "far_terrain.glb"  # San Francisco's square of far ground as drawn (blender/build_far_terrain.py)


def far_terrain_points() -> tuple[np.ndarray, np.ndarray]:
    """(x, y) and height of every point of the drawn far ground in San Francisco's square: its tiles far_r*_c*, not its
    buildings. A tile's skirt hangs 15 m under its edge points, so where points share a place only the top one counts."""
    import struct  # noqa: PLC0415
    raw = FAR_TERRAIN.read_bytes()
    n = struct.unpack_from("<I", raw, 12)[0]
    g, data = json.loads(raw[20:20 + n]), 20 + n + 8
    pts = []
    for node in g["nodes"]:
        if not node.get("name", "").startswith("far_r"):
            continue
        assert not {"translation", "rotation", "scale"} & set(node), node
        for p in g["meshes"][node["mesh"]]["primitives"]:
            a = g["accessors"][p["attributes"]["POSITION"]]
            view = g["bufferViews"][a["bufferView"]]
            off = data + view.get("byteOffset", 0) + a.get("byteOffset", 0)
            pts.append(np.frombuffer(raw, np.float32, a["count"] * 3, off).reshape(-1, 3))
    v = np.concatenate(pts).astype(float)
    xy, z = np.column_stack([v[:, 0], -v[:, 2]]), v[:, 1]  # glTF is y up, north is -z
    key = np.round(xy, 2)
    order = np.lexsort((-z, key[:, 1], key[:, 0]))
    top = order[np.r_[True, np.any(np.diff(key[order], axis=0) != 0, axis=1)]]
    return xy[top], z[top]


class DrawnGround:
    """The ground the far houses are drawn on. Inside San Francisco's square that is sf/far_terrain.glb; Surface's grids
    lie up to 30 m under it east of Daly City and buried the houses there. Elsewhere, Surface."""

    def __init__(self, surface: Surface) -> None:
        from scipy.interpolate import LinearNDInterpolator  # noqa: PLC0415
        self.surface = surface
        self.square = LinearNDInterpolator(*far_terrain_points())

    def __call__(self, xy: np.ndarray) -> np.ndarray:
        z = self.square(xy)
        out = np.isnan(z)
        z[out] = self.surface(xy[out])
        return z

    def foot(self, b: dict, z: np.ndarray) -> np.ndarray:
        """A house in the square stands on the lowest of its four corners (build_far_city.py sinks it SINK_M under
        that), so no corner floats on a slope; one with a corner off the square keeps z."""
        c, s = np.cos(b["yaw"]), np.sin(b["yaw"])
        corners = [np.column_stack([b["x"] + c * u - s * v, b["y"] + s * u + c * v])
                   for u, v in ((-b["w"] / 2, -b["d"] / 2), (b["w"] / 2, -b["d"] / 2), (b["w"] / 2, b["d"] / 2), (-b["w"] / 2, b["d"] / 2))]
        low = np.min([self.square(k) for k in corners], axis=0)  # NaN if any corner is off the square
        return np.where(np.isnan(low), z, low)


def in_sight(b: dict, z: np.ndarray, eyes: np.ndarray, surface: Surface) -> np.ndarray:
    """Which buildings show their roof to at least one eye, over the ground and each other."""
    lo = np.array([b["x"].min(), b["y"].min()]) - 100
    n = np.ceil((np.array([b["x"].max(), b["y"].max()]) + 100 - lo) / RASTER_M).astype(int)
    coarse = 48.0  # the ground is smooth: looked up every 48 m and spread
    gx, gy = np.meshgrid(np.arange(lo[0], lo[0] + n[0] * RASTER_M + coarse, coarse), np.arange(lo[1], lo[1] + n[1] * RASTER_M + coarse, coarse), indexing="ij")
    cells = surface(np.column_stack([gx.ravel(), gy.ravel()])).reshape(gx.shape)
    top = np.kron(np.nan_to_num(cells, nan=-5.0), np.ones((4, 4)))[:n[0], :n[1]]
    i, j = ((b["x"] - lo[0]) // RASTER_M).astype(int), ((b["y"] - lo[1]) // RASTER_M).astype(int)
    roof = z + b["h"]
    np.maximum.at(top, (i, j), roof - 0.15 * b["h"])  # a little short of the roof, so a roof isn't hidden by its own cell
    best = np.full(len(roof), -np.inf)   # how far each building stands over the sight line, at its best
    r = np.arange(SWEEP_STEP_M, TO_M + 1, SWEEP_STEP_M)
    az = np.arange(SWEEP_AZ) * 2 * math.pi / SWEEP_AZ
    for x, y, ez in eyes:
        px = ((x + np.outer(np.cos(az), r) - lo[0]) // RASTER_M).astype(int)
        py = ((y + np.outer(np.sin(az), r) - lo[1]) // RASTER_M).astype(int)
        inside = (px >= 0) & (px < n[0]) & (py >= 0) & (py < n[1])
        zz = np.where(inside, top[np.clip(px, 0, n[0] - 1), np.clip(py, 0, n[1] - 1)], -50.0)
        horizon = np.maximum.accumulate((zz - ez) / r, axis=1)
        dx, dy = b["x"] - x, b["y"] - y
        dist = np.hypot(dx, dy)
        k = np.nonzero((dist < TO_M) & (dist > 60))[0]
        a = np.round(np.arctan2(dy[k], dx[k]) / (2 * math.pi) * SWEEP_AZ).astype(int) % SWEEP_AZ
        before = np.clip((dist[k] / SWEEP_STEP_M).astype(int) - 3, 0, len(r) - 1)  # the sight line up to just short of it
        over = (roof[k] - ez) - horizon[a, before] * dist[k]
        best[k] = np.maximum(best[k], over)
    return best > 0.4


def wye_legs() -> np.ndarray:
    """East and north along the Oakland wye's four side tunnels, where a deep foot stood across two of them."""
    files = sorted((ROOT / "data" / "red_line" / "corridor").glob("track_wye_*.json"))
    return np.concatenate([np.empty((0, 2)), *(np.array(json.loads(f.read_text())["points"], float)[:, 1:3] for f in files)])


def over_track(b: dict, line: np.ndarray) -> np.ndarray:
    """Which boxes stand over the track or within CLEAR_M of it: a building's smallest rectangle, or one
    widened for the distance, can reach over the line, and a tower's foot went down into the subway."""
    line = np.concatenate([line, wye_legs()])
    tree = cKDTree(line)
    reach = np.hypot(b["w"], b["d"]) / 2 + CLEAR_M
    hit = np.zeros(len(reach), bool)
    for i in np.nonzero(tree.query(np.column_stack([b["x"], b["y"]]))[0] < reach)[0]:
        near = line[tree.query_ball_point((b["x"][i], b["y"][i]), reach[i])] - (b["x"][i], b["y"][i])
        c, s = math.cos(b["yaw"][i]), math.sin(b["yaw"][i])
        along, across = np.abs(near @ (c, s)), np.abs(near @ (-s, c))
        hit[i] = ((along < b["w"][i] / 2 + CLEAR_M) & (across < b["d"][i] / 2 + CLEAR_M)).any()
    return hit


def roof_colours(xy: np.ndarray) -> np.ndarray:
    """sRGB of the aerial photo at each point, grey where there is none, brought to the near roofs' warmth and range
    by the far world's own rule. The photo is seen through the air: taken as it is, the roofs came out bluer than
    every other roof and the ground at the same distance."""
    from far_world_town import like_the_near_roofs  # noqa: PLC0415  far_world_town imports this module
    rgb = np.full((len(xy), 3), 120, np.uint8)
    left = np.ones(len(xy), bool)
    for part in ft.PARTS:
        box = np.load(ft.GROUND / f"far_{part}.npz")["box"]
        img = ft.photo(part)
        h, w = img.shape[:2]
        c = ((xy[:, 0] - box[0]) / (box[2] - box[0]) * w).astype(int)
        r = ((box[3] - xy[:, 1]) / (box[3] - box[1]) * h).astype(int)
        on = left & (c >= 0) & (c < w) & (r >= 0) & (r < h)
        rgb[on] = img[r[on], c[on]]
        left &= ~on
    return like_the_near_roofs(rgb)


def slivers(b: dict) -> np.ndarray:
    """Boxes too thin for their height to be a building: a strip of a larger one on the map, which stood alone."""
    thin = np.minimum(b["w"], b["d"])
    return (thin < SLIVER_M) & (b["h"] > SLIVER_TALL * thin) & (b["h"] > SLIVER_H)


def check() -> None:
    """A house on a slope inside the square stands on its lowest corner; one with a corner off the square keeps its z."""
    g = DrawnGround.__new__(DrawnGround)
    g.square = lambda xy: np.where(xy[:, 0] < 100, 10.0 + 0.1 * xy[:, 0], np.nan)  # noqa: E731  rising east, ends at x 100
    b = dict(x=np.array([50.0, 98.0]), y=np.zeros(2), w=np.array([10.0, 10.0]), d=np.array([6.0, 6.0]), yaw=np.zeros(2))
    z = g.foot(b, np.array([0.0, -7.0]))
    assert np.allclose(z, [10.0 + 0.1 * 45, -7.0]), z
    thin = dict(w=np.array([5.5, 5.5, 12.0]), d=np.array([21.9, 21.9, 12.0]), h=np.array([38.0, 9.0, 60.0]))
    assert slivers(thin).tolist() == [True, False, False], "a six-storey strip, not a low shed or a slim tower"
    print("far_city: ok")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--check", action="store_true", help="run the self-check only")
    ap.add_argument("--to", type=Path, default=OUT, help="the folder city.npz goes to (a trial run's own, not the live one)")
    args = ap.parse_args()
    if args.check:
        return check()
    if args.fetch or not (OUT / "buildings.parquet").exists():
        fetch()
    b = rectangles()
    print(f"[far_city] {len(b['x']):,} footprints", flush=True)
    line, is_open = tracks()
    xy = np.column_stack([b["x"], b["y"]])
    any_d = cKDTree(line[:, 1:3]).query(xy)[0]
    open_line = line[is_open]
    open_d, at = cKDTree(open_line[:, 1:3]).query(xy)
    gap = cKDTree(drawn()).query(xy)[0]
    theirs = np.isin(b["osm"], list(drawn_by_open_air()))
    ours = ~theirs & (any_d > FROM_M) & (gap > np.maximum(5.0, 0.45 * np.minimum(b["w"], b["d"])))
    # A tile's own towers come into view only with the tile, so downtown Oakland was missing from the skyline.
    # They are drawn here too, a little smaller all round, and vanish inside the tile's when it shows.
    inner = ~ours & (b["h"] >= SKYLINE_H) & (np.minimum(b["w"], b["d"]) > 4 * INSIDE_M)
    b.update(w=b["w"] - 2 * INSIDE_M * inner, d=b["d"] - 2 * INSIDE_M * inner, h=b["h"] - (INSIDE_M + 0.06 * b["h"]) * inner)
    keep = (ours | inner) & (open_d < TO_M)
    b, xy, at = {k: v[keep] for k, v in b.items()}, xy[keep], at[keep]
    print(f"[far_city] {len(xy):,} near open track and not drawn yet", flush=True)
    surface = DrawnGround(Surface())
    z = surface(xy)
    ok = ~np.isnan(z)
    b, xy, at, z = {k: v[ok] for k, v in b.items()}, xy[ok], at[ok], z[ok]
    last, eyes = -math.inf, []
    for s, x, y, u in open_line:
        if abs(s - last) >= EYE_STEP_M:
            eyes.append((x, y, u + EYE_UP_M))
            last = s
    seen = in_sight(b, z, np.array(eyes), surface)
    b, xy, at, z = {k: v[seen] for k, v in b.items()}, xy[seen], at[seen], z[seen]
    # Far off, houses stand closer together than the eye can part: some are dropped and the rest widened.
    d = np.hypot(*(open_line[at, 1:3] - xy).T)
    small = (b["w"] * b["d"] < SMALL_AREA) & (b["h"] < SMALL_H)
    share = np.where(small, np.minimum(1.0, FULL_M / d), 1.0)
    stay = np.random.default_rng(1214).random(len(xy)) < share
    b["w"] = b["w"] * np.minimum(1 / share, 1.6)
    b, xy, at, z, d = {k: v[stay] for k, v in b.items()}, xy[stay], at[stay], z[stay], d[stay]
    clear = ~over_track(b, line[:, 1:3])
    print(f"[far_city] {int((~clear).sum())} left out for standing on the track")
    b, xy, at, z, d = {k: v[clear] for k, v in b.items()}, xy[clear], at[clear], z[clear], d[clear]
    z = surface.foot(b, z)  # after the widening, so every drawn corner stands on the ground
    mast = cKDTree(mast_places()).query(xy)[0] < 1.0
    print(f"[far_city] {int(mast.sum())} masts left out")
    b, xy, at, z, d = {k: v[~mast] for k, v in b.items()}, xy[~mast], at[~mast], z[~mast], d[~mast]
    sliver = slivers(b)
    print(f"[far_city] {int(sliver.sum())} slivers left out")
    b, xy, at, z, d = {k: v[~sliver] for k, v in b.items()}, xy[~sliver], at[~sliver], z[~sliver], d[~sliver]
    s = open_line[at, 0]
    ahead = open_line[np.minimum(at + 1, len(open_line) - 1), 1:3] - open_line[np.maximum(at - 1, 0), 1:3]
    side = np.sign(ahead[:, 0] * (xy[:, 1] - open_line[at, 2]) - ahead[:, 1] * (xy[:, 0] - open_line[at, 1]))
    print(f"[far_city] {len(xy):,} kept in sight of {len(eyes)} eyes; {int((b['h'] > 30).sum())} over 30 m, tallest {b['h'].max():.0f} m")
    print("[far_city] by distance", {int(a): int(((d >= a) & (d < a + 700)).sum()) for a in range(0, 4200, 700)})
    args.to.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(args.to / "city.npz", z=z, s=s, side=side, roof=roof_colours(xy), east=xy[:, 0] > BAY_X, **{k: v for k, v in b.items() if k != "osm"})


if __name__ == "__main__":
    main()
