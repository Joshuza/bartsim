"""Looks every built open-air tile over for broken buildings and lists the worst places.

It reads the models the game loads, not the plans, so it sees what a driver would see. Each triangle is
given to the building whose outline it belongs to, then every building is tested:

  spike      a triangle reaching more than SPIKE_M outside every outline, or well above the planned roof
  no_wall    an outside wall of WALL_M or longer with under WALL_SHARE of it drawn
  no_roof    under ROOF_SHARE of the outline covered by roof
  hanging    a flat roof of HANGING_M2 or more above the eave that no wall or slope reaches up to
  floating   daylight between the walls' foot and the drawn ground, FLOAT_M or more
  sunk       the ground stands over half of the ground storey at every corner
  windowless a house, shop, block of flats or office that turns a blank wall of BLANK_M2 or more to the track
             and has no window on that side (warehouses, sheds and container stacks are left out)
  on_track   part of it stands in the room a train needs
  on_road    it covers ROAD_M2 or more of a public street's carriageway
  street_thing  a patch only the lidar knows with a third of it on a carriageway: a truck, a tree or a bridge and no
             building. blender/open_air_drawn.py leaves out those listed in data/open_air/street_things.json
  twin       the nearest neighbour wears the same windows in the same paint

  tools/lidar/.venv/bin/python pipeline/check_buildings.py [--models DIR] [--out FILE] [tile ...]
  tools/lidar/.venv/bin/python pipeline/check_buildings.py --planned     what the code as it stands would build,
                                            without Blender (garages and terminals are left out)
  tools/lidar/.venv/bin/python pipeline/check_buildings.py --check

Reads  assets/sf/open_air/<tile>.glb (or DIR), data/open_air/*/plan_s*.json, data/red_line/ground/near_*.npz
       and the atlas's cells (data/above_ground/tex/house_atlas.json).
Writes data/open_air/building_faults.json: every fault with its building, its s and its distance from the track;
       and adds the street things to data/open_air/street_things.json.
"""
from __future__ import annotations

import argparse
import functools
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "blender"))
from house_fronts import with_use  # noqa: E402
from house_heights import on_ground, shed_eave  # noqa: E402
from house_outlines import outline as drawn_outline  # noqa: E402
from house_places import ground_under  # noqa: E402
from open_air_drawn import STREET_THINGS, middle, without_landmarks  # noqa: E402
from glb_file import accessor, read_glb
SF = ROOT / "assets" / "sf"
SPIKE_M, WALL_M, WALL_SHARE, ROOF_SHARE = 2.5, 2.0, 0.6, 0.85
FLOAT_M, BLANK_M2, ROAD_M2, IN_STREET = 0.3, 25.0, 10.0, 0.3
HANGING_M2 = 4.0
TRAIN_HALF_M, TRAIN_LOW_M, TRAIN_HIGH_M = 1.9, 0.2, 4.2  # half a car and some sway; from over the rail to over the roof
SEEN_M = 150.0      # blank walls count this near the track
TOUCH_M, YARD_M = 0.45, 1.7  # blender/house_places.py: a neighbour this near hides a wall, or leaves a window no use
TWIN_M, SAME_PAINT = 25.0, 8.0  # neighbours this near; paints this close (of 255) read as one
BLANK_CELLS = {"tower": (2, 3), "works_ribs": (1,), "works_block": (1,), "extra": (0, 1, 2, 3)}
STREETS = Path(__file__).resolve().parent.parent / "data" / "red_line" / "ground"
FAULTS = ("spike", "no_wall", "no_roof", "hanging", "floating", "sunk", "windowless", "on_track", "on_road", "street_thing", "twin")


# ------------------------------------------------------------------ reading

def read_tile(path: Path) -> dict[str, np.ndarray]:
    """The buildings' triangles of one model: xyz (n, 3, 3) with x east, y north, z up; uv and colour of the
    corners (NaN where a mesh has none); which: houses, roofs or walls."""
    doc, blob = read_glb(path)

    def column(i: int) -> np.ndarray:
        rows = accessor(doc, blob, i)
        return rows / np.iinfo(rows.dtype).max if doc["accessors"][i].get("normalized") else rows.astype(np.float64)

    out = {"xyz": [], "uv": [], "rgb": [], "which": []}
    for node in doc["nodes"]:
        kind = next((k for k in ("houses", "roofs", "walls") if node["name"].split(".")[0].endswith("_" + k)), None)
        if kind is None or "mesh" not in node:
            continue
        for part in doc["meshes"][node["mesh"]]["primitives"]:
            at, idx = part["attributes"], column(part["indices"]).astype(int).reshape(-1, 3)
            x, up, south = column(at["POSITION"]).T
            out["xyz"].append(np.column_stack([x, -south, up])[idx])
            out["uv"].append(column(at["TEXCOORD_0"])[idx] if "TEXCOORD_0" in at else np.full((len(idx), 3, 2), np.nan))
            out["rgb"].append(column(at["COLOR_0"])[idx][:, 0, :3] if "COLOR_0" in at else np.full((len(idx), 3), np.nan))
            out["which"].append(np.full(len(idx), kind))
    return {k: np.concatenate(v) for k, v in out.items()} if out["xyz"] else {}


def planned_tile(stretch: str, a: float, plan: dict, geo) -> dict[str, np.ndarray]:  # noqa: ANN001
    """As read_tile, but made here by blender/house_fronts.py from the plan."""
    import house_fronts as houses
    from house_districts import district
    quads, roofs, roof_rgb = houses.tile(plan["buildings"], geo["tris"], geo["part"], geo["owner"], geo["rgb"], houses.row_city(stretch, a), 330.0, district(stretch, a))
    xyz, uv, rgb = [roofs], [np.full((len(roofs), 3, 2), np.nan)], [(roof_rgb / 255) ** 2.2]
    for co, at, c in zip(quads.co, quads.uv, quads.rgb):
        fan = [(0, k, k + 1) for k in range(1, len(co) - 1)]
        xyz.append(co[fan])
        uv.append(np.column_stack([at[:, 0], 1 - at[:, 1]])[fan])
        rgb.append(np.tile((np.array(c) / 255) ** 2.2, (len(fan), 1)))
    count = sum(map(len, xyz))
    return {"xyz": np.concatenate(xyz), "uv": np.concatenate(uv), "rgb": np.concatenate(rgb), "which": np.array(["roofs"] * len(roofs) + ["houses"] * (count - len(roofs)))}


@functools.cache
def atlas() -> tuple[np.ndarray, list[str], np.ndarray]:
    """The cells' boxes (u0, v0, u1, v1) as glTF counts them (v down), their names, and which are blank."""
    doc = json.loads((ROOT / "data" / "above_ground" / "tex" / "house_atlas.json").read_text())
    rows = [(name, k, c) for name, cells in doc["cells"].items() for k, c in enumerate(cells)]
    boxes = np.array([(u, 1 - v - h, u + w, 1 - v) for _, _, (u, v, w, h) in rows])
    return boxes, [f"{name}{k}" for name, k, _ in rows], np.array([k in BLANK_CELLS.get(name, ()) for name, k, _ in rows])


def cells_of(uv: np.ndarray) -> np.ndarray:
    """Which atlas cell each triangle shows, -1 for none. The middle of a wall an even number of houses wide lies right
    on the border of two cells; either will do, for both have windows."""
    boxes, _, _ = atlas()
    mid = uv.mean(1)
    u, v = np.mod(mid[:, 0], 1.0), mid[:, 1]
    inside = (u[:, None] >= boxes[:, 0] - 1e-5) & (u[:, None] < boxes[:, 2]) & (v[:, None] > boxes[:, 1]) & (v[:, None] < boxes[:, 3])
    return np.where(inside.any(1), inside.argmax(1), -1)


# ------------------------------------------------------------------ what stands round the buildings

@functools.cache
def tracks() -> tuple[np.ndarray, np.ndarray]:
    """Points (x, y, rail height) of every open Red track, and the Red Line's own s at each."""
    out, ss = [], []
    for name, col in (("centerline_red.json", 0), ("centerline_red_other.json", 4), ("centerline_red_millbrae.json", 0)):
        doc = json.loads((SF / name).read_text())
        pts = np.array(doc["points"], float)
        if col == 0:
            covers = [(g["s0"], g["s1"]) for g in doc["segments"] if g["kind"] == "tunnel"]
        keep = ~np.any([(pts[:, col] >= a) & (pts[:, col] <= b) for a, b in covers], axis=0)
        out.append(pts[keep, 1:4])
        ss.append(pts[keep, col])
    return np.vstack(out), np.concatenate(ss)


@functools.cache
def ground_heights() -> tuple[cKDTree, np.ndarray]:
    """The near ground the game draws: its corners, for the height under a wall."""
    folder = ROOT / "data" / "red_line" / "ground"
    v = np.vstack([np.load(folder / f"{t['name']}.npz")["verts"] for t in json.loads((folder / "tiles.json").read_text())["tiles"]
                   if t["name"].startswith("near_")])
    return cKDTree(v[:, :2]), v[:, 2]


def ground_at(xy: np.ndarray) -> np.ndarray:
    """Ground height by distance from the four nearest corners; NaN off the near ground."""
    tree, z = ground_heights()
    d, i = tree.query(xy, k=4)
    w = 1 / np.maximum(d, 0.05) ** 2
    return np.where(d[:, 0] < 8.0, (z[i] * w).sum(1) / w.sum(1), np.nan)


@functools.cache
@functools.cache
def drawn_asphalt() -> shapely.Geometry:
    """The road surface of the built ground, seen from above; empty before the first build."""
    flat = [g["road_v"][g["road_t"]][:, :, :2].astype(float) for f in sorted(STREETS.glob("near_s*_streets.npz")) for g in [np.load(f)]]
    tris = shapely.polygons(np.concatenate(flat)) if flat else np.zeros(0, object)
    whole = shapely.union_all(tris[shapely.area(tris) > 1e-3], grid_size=0.01)
    shapely.prepare(whole)
    return whole


def carriageways(public: bool = False):  # noqa: ANN201
    """Every street's drawn asphalt near the line (data/red_line/ground, whose streets narrow beside a house); public: without the
    driveways, alleys and parking aisles. Those are drawn one width for all, ASSUMED: the map gives none, and where a
    house stands in one it is the driveway that is narrower."""
    import red_line_ground as rg
    import street_surfaces as streets
    ways, _ = streets.all_ways(rg.Line())
    shapes = [streets.roadway([w]) for w in ways if streets.is_street(w[0]) and not (public and w[0]["highway"] == "service")]
    drawn = drawn_asphalt()
    shapes = [g.intersection(drawn) for g in shapes] if not drawn.is_empty else shapes
    return shapely.STRtree([g for g in shapes if not g.is_empty])


# ------------------------------------------------------------------ one tile

def outline_of(b: dict, xyz: np.ndarray | None = None) -> Polygon | None:
    if "outline" in b:
        p = Polygon(drawn_outline(b), b["holes"])
        return p if p.is_valid else p.buffer(0)
    return None


def mid_outlines(plan: dict, geo) -> list[Polygon]:  # noqa: ANN001
    """The outlines of a tile's buildings; a mid one's from its planned roof (its plan keeps no outline)."""
    order = np.argsort(geo["owner"], kind="stable")
    first = np.searchsorted(geo["owner"][order], np.arange(len(plan["buildings"]) + 1))
    out = []
    for i, b in enumerate(plan["buildings"]):
        p = outline_of(b)
        if p is None:
            mine = order[first[i]:first[i + 1]]
            lids = geo["tris"][mine[geo["part"][mine] == 1]][:, :, :2]
            p = shapely.union_all(shapely.polygons(lids), grid_size=0.01) if len(lids) else Polygon()
        out.append(p)
    return out


def owners(tri: dict, shapes: list[Polygon]) -> np.ndarray:
    """The building each triangle belongs to: the outline its middle lies in, taken a little inside for a wall
    (two houses of a row share a line), else the nearest within SPIKE_M, else -1."""
    xyz = tri["xyz"]
    normal = np.cross(xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0])
    size = np.maximum(np.linalg.norm(normal, axis=1), 1e-9)
    at = xyz.mean(1)[:, :2] - normal[:, :2] / size[:, None] * 0.2
    tree = shapely.STRtree(shapes)
    points = shapely.points(at)
    hit = tree.query_nearest(points, max_distance=SPIKE_M, all_matches=False)
    out = np.full(len(xyz), -1)
    out[hit[0]] = hit[1]
    return out


def wall_cover(p: np.ndarray, q: np.ndarray, z0: float, z1: float, walls: np.ndarray) -> float:
    """The share of the upright face from p to q, z0 to z1, that the triangles on it cover."""
    d = q - p
    n = float(np.hypot(*d))
    off = np.abs((walls[:, :, 0] - p[0]) * d[1] - (walls[:, :, 1] - p[1]) * d[0]).max(1) / n
    on = walls[off < 0.2]
    if not len(on):
        return 0.0
    x = ((on[:, :, 0] - p[0]) * d[0] + (on[:, :, 1] - p[1]) * d[1]) / n
    flat = shapely.polygons(np.stack([x, on[:, :, 2]], 2))
    flat = flat[shapely.is_valid(flat) & (shapely.area(flat) > 1e-4)]
    face = shapely.box(0.0, z0, n, z1)
    return shapely.union_all(flat, grid_size=1e-3).intersection(face).area / face.area


def look_over(b: dict, shape: Polygon, xyz: np.ndarray, cell: np.ndarray, which: np.ndarray, beside) -> dict[str, float]:  # noqa: ANN001
    """The faults of one building, each with how bad it is. beside: how high another building stands at each
    point (-inf for none): a wall behind it cannot be seen and a window has no use."""
    out: dict[str, float] = {}
    b, near = with_use(b), b["band"] == "near"
    if near:
        b = on_ground(b, ground_under(drawn_outline(b)))
    top = max([b["top"], *(u["eave"] for u in b.get("upper", []))])
    if not len(xyz):
        return {"no_wall": 1.0, "no_roof": 1.0}
    reach = stray(xyz, shape, beside)
    high = xyz[xyz[:, :, 2] > top + 2.5]  # a tower and its podium can share ground: the taller one's parts are no fault
    over = (high[:, 2] - np.maximum(top, beside(high[:, :2], within=SPIKE_M))).max() if len(high) else 0.0
    if max(reach, over - 6.0) > SPIKE_M:  # a made-up pitched roof, plant and chimneys stand over the planned top
        out["spike"] = round(float(max(reach, over)), 1)
    n = np.cross(xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0])
    size = np.linalg.norm(n, axis=1)
    up = n[:, 2] / np.maximum(size, 1e-9)
    roof = xyz[(up > 0.2) & (xyz[:, :, 2].mean(1) > b["base"] + 1.0)]
    cover = shapely.union_all(shapely.polygons(roof[:, :, :2]), grid_size=0.01).intersection(shape).area / max(shape.area, 1e-6) if len(roof) else 0.0
    if cover < ROOF_SHARE:
        out["no_roof"] = round(1 - cover, 2)
    walls = np.abs(up) < 0.1
    ring = np.asarray(shapely.geometry.polygon.orient(shape, 1.0).exterior.coords) if shape.geom_type == "Polygon" else np.zeros((0, 2))
    eave = shed_eave(b, drawn_outline(b)) if near else b["top"]
    z1 = max(b["base"] + 1.5, eave - 1.6)  # under a made-up pitched roof the wall ends lower
    bad = []
    for p, q in zip(ring, ring[1:]):
        z0 = max(b["base"] + 0.1, beside(outside(p, q, TOUCH_M)).min()) if np.hypot(*(q - p)) >= WALL_M else np.inf
        if z0 < z1 - 1.0 and (c := wall_cover(p, q, z0, z1, xyz[walls])) < WALL_SHARE:
            bad.append(1 - c)
    if (held_by_nothing := hanging(xyz, up, size, eave)) >= HANGING_M2:
        out["hanging"] = round(held_by_nothing)
    if bad and b.get("face") not in ("deck", "glass", "canopy"):
        out["no_wall"] = round(max(bad), 2)
    if walls.any():  # --planned has no walls for garages and terminals
        out |= footing(ring, xyz, b)
    if near and b["d_track"] < SEEN_M and b.get("face") is None and (blank := blank_side(b, shape, xyz[walls], cell[walls], which[walls], beside)) >= BLANK_M2:
        out["windowless"] = round(blank)
    return out


def hanging(xyz: np.ndarray, up: np.ndarray, size: np.ndarray, eave: float) -> float:
    """The area of the flat roofs above the eave with next to nothing under their edges. A vent or a
    stair beside one does not hold it up: the walls and slopes that reach it must be as large as it is wide."""
    level, flat = xyz[:, :, 2].max(1), up > 0.999  # a neighbour's eaves slope a little more
    out = 0.0
    for z in np.unique(level[flat & (level > eave + 1.0)].round(1)):
        here = np.abs(level - z) < 0.3
        roof = size[flat & here].sum() / 2
        if roof >= HANGING_M2 and size[~flat & here].sum() / 2 < roof ** 0.5:
            out = max(out, float(roof))
    return out


def footing(ring: np.ndarray, xyz: np.ndarray, b: dict) -> dict[str, float]:
    if len(ring) < 4:
        return {}
    ground = ground_at(np.vstack([ring[:-1], (ring[:-1] + ring[1:]) / 2]))
    if np.isnan(ground).any():
        return {}
    gap = xyz[:, :, 2].min() - ground.min()
    if gap > FLOAT_M:
        return {"floating": round(float(gap), 2)}
    deep = ground.min() - b["base"]
    return {"sunk": round(float(deep), 2)} if deep > 1.5 else {}


def stray(xyz: np.ndarray, shape: Polygon, beside) -> float:  # noqa: ANN001
    """How far the triangles reach from this outline where no other building stands."""
    on = np.concatenate([xyz, (xyz + np.roll(xyz, 1, axis=1)) / 2], axis=1)[:, :, :2].reshape(-1, 2)
    far = shapely.distance(shapely.points(on), shape)
    far = np.where(far > SPIKE_M, far, 0.0)
    if far.any():
        out = far > 0
        far[out] = np.where(beside(on[out], within=SPIKE_M) > -np.inf, 0.0, far[out])
    return float(far.max())


def outside(p: np.ndarray, q: np.ndarray, off: float) -> np.ndarray:
    """Points along the wall p to q, `off` in front of it."""
    d = q - p
    return p + d * np.array([[0.15], [0.5], [0.85]]) + np.array([d[1], -d[0]]) / np.hypot(*d) * off


def blank_side(b: dict, shape: Polygon, walls: np.ndarray, cell: np.ndarray, which: np.ndarray, beside) -> float:  # noqa: ANN001
    """Square metres of blank wall turned to the track on a building that has no window on that side."""
    if b.get("works") or b.get("source") == "lidar_only" or shape.area < 60 or b["eave"] - b["base"] < 2.6:
        return 0.0
    line, _ = tracks()
    c = np.asarray(shape.centroid.coords[0])
    toward = line[np.hypot(line[:, 0] - c[0], line[:, 1] - c[1]).argmin(), :2] - c
    toward = toward / max(np.hypot(*toward), 1e-6)
    n = np.cross(walls[:, 1] - walls[:, 0], walls[:, 2] - walls[:, 0])
    facing = (n[:, :2] @ toward) / np.maximum(np.linalg.norm(n, axis=1), 1e-9) > 0.5
    here = facing & (which == "houses") & (cell >= 0)
    blank = atlas()[2][cell]
    areas = np.linalg.norm(n, axis=1) / 2
    ahead = walls.mean(1)[:, :2] + n[:, :2] / np.maximum(2 * areas, 1e-9)[:, None] * YARD_M
    here &= beside(ahead) < b["base"] + 2.0
    return float(areas[here & blank].sum()) if not (here & ~blank & (areas > 0.5)).any() else 0.0


def looks(cell: np.ndarray, rgb: np.ndarray, area: np.ndarray, rows: np.ndarray) -> tuple[frozenset, np.ndarray] | None:
    """What a building wears: the window cells it shows, and its main paint (0 to 255)."""
    blank = atlas()[2]
    windows = frozenset(int(c) for c in np.unique(cell[rows]) if c >= 0 and not blank[c])
    if not windows:
        return None
    main = Counter()
    for c, a in zip(map(tuple, np.round(rgb[rows], 3)), area[rows]):
        main[c] += a
    return windows, 255 * np.clip(np.array(main.most_common(1)[0][0]), 0, 1) ** (1 / 2.2)


def twins(buildings: list[dict], shapes: list[Polygon], worn: list) -> set[int]:
    """Buildings whose nearest neighbour is dressed alike."""
    near = [i for i, b in enumerate(buildings) if b["band"] == "near" and worn[i] is not None]
    if len(near) < 2:
        return set()
    at = np.array([shapes[i].centroid.coords[0] for i in near])
    d, j = cKDTree(at).query(at, k=2)
    return {a for a, dist, k in zip(near, d[:, 1], j[:, 1]) if dist < TWIN_M and worn[a][0] == worn[near[k]][0]
            and np.abs(worn[a][1] - worn[near[k]][1]).max() < SAME_PAINT}


def in_the_way(b: dict, shape: Polygon, top: float) -> dict[str, float]:
    out = {}
    if b["d_track"] < 25:
        line, _ = tracks()
        c = shape.bounds
        pts = line[(line[:, 0] > c[0] - 5) & (line[:, 0] < c[2] + 5) & (line[:, 1] > c[1] - 5) & (line[:, 1] < c[3] + 5)]
        if len(pts):
            deep = TRAIN_HALF_M - shapely.distance(shapely.points(pts[:, :2]), shape)
            hit = (deep > 0) & (top > pts[:, 2] + TRAIN_LOW_M) & (b["base"] < pts[:, 2] + TRAIN_HIGH_M)
            if hit.any():
                out["on_track"] = round(float(deep[hit].max()), 2)
    roads = carriageways()
    hits = roads.geometries[roads.query(shape, predicate="intersects")]
    if len(hits) and (on := shapely.union_all(hits).intersection(shape).area) >= ROAD_M2:
        if b.get("source") == "lidar_only" and on > IN_STREET * shape.area:
            out["street_thing"] = round(on / shape.area, 2)
        streets = carriageways(public=True)
        wide = streets.geometries[streets.query(shape, predicate="intersects")]
        if len(wide) and (on := shapely.union_all(wide).intersection(shape).area) >= ROAD_M2:
            out["on_road"] = round(on)
    return out


def check_tile(name: str, tri: dict[str, np.ndarray], plan: dict, geo) -> list[dict]:  # noqa: ANN001
    shapes = mid_outlines(plan, geo)
    if not tri:
        return []
    owner, cell = owners(tri, shapes), cells_of(tri["uv"])
    area = np.linalg.norm(np.cross(tri["xyz"][:, 1] - tri["xyz"][:, 0], tri["xyz"][:, 2] - tri["xyz"][:, 0]), axis=1) / 2
    order = np.argsort(owner, kind="stable")
    first = np.searchsorted(owner[order], np.arange(len(shapes) + 1))
    line, ss = tracks()
    rows, worn = [], []
    tree, tops = shapely.STRtree(shapes), np.array([b["eave"] if b["band"] == "near" else b["top"] for b in plan["buildings"]])

    def beside(points: np.ndarray, i: int, within: float = 0.0) -> np.ndarray:
        at, hit = tree.query(shapely.points(points), predicate="dwithin", distance=within) if within else tree.query(shapely.points(points), predicate="intersects")
        high = np.full(len(points), -np.inf)
        np.maximum.at(high, at[hit != i], tops[hit[hit != i]])
        return high

    for i, (b, shape) in enumerate(zip(plan["buildings"], shapes)):
        mine = order[first[i]:first[i + 1]]
        worn.append(looks(cell, tri["rgb"], area, mine[tri["which"][mine] == "houses"]) if b["band"] == "near" else None)
        if shape.is_empty:
            continue
        faults = look_over(b, shape, tri["xyz"][mine], cell[mine], tri["which"][mine], functools.partial(beside, i=i)) | in_the_way(b, shape, max([b["top"], *(u["eave"] for u in b.get("upper", []))]))
        c = shape.centroid.coords[0]
        rows.append({"tile": name, "id": b["id"], "band": b["band"], "s": round(float(ss[np.hypot(line[:, 0] - c[0], line[:, 1] - c[1]).argmin()])),
                     "d_track": b["d_track"], "faults": faults, "i": i})
    same = twins(plan["buildings"], shapes, worn)
    for r in rows:
        if r.pop("i") in same:
            r["faults"]["twin"] = 1
    stray = int((owner < 0).sum())
    if stray:
        print(f"  {name}: {stray} triangles belong to no building")
    return rows


def check() -> None:
    wall = np.array([[(0, 0, 0), (4, 0, 0), (4, 0, 3)], [(0, 0, 0), (4, 0, 3), (0, 0, 3)]], float)
    p, q = np.array([0.0, 0.0]), np.array([4.0, 0.0])
    assert abs(wall_cover(p, q, 0, 3, wall) - 1) < 1e-6 and abs(wall_cover(p, q, 0, 3, wall[:1]) - 0.5) < 1e-6
    lid = np.array([[(0, 0, 6), (4, 0, 6), (4, 4, 6)]], float)
    stands = lambda *parts: hanging(np.concatenate(parts), np.array([1.0] + [0.0] * (sum(map(len, parts)) - 1)), np.array([16.0] + [12.0] * (sum(map(len, parts)) - 1)), 3.0)  # noqa: E731
    assert stands(lid) == 8 and stands(lid, wall + [0, 0, 3]) == 0, "a roof stands on walls"
    assert wall_cover(p, q, 0, 3, wall + [0, 1, 0]) == 0, "a wall a metre off is another wall"
    boxes, names, blank = atlas()
    mid = (boxes[:, :2] + boxes[:, 2:]) / 2
    assert (cells_of(np.repeat(boxes[:1, [0, 1]][:, None] + [0, 0.001], 3, 1)) >= 0).all(), "the border between two cells is a cell"
    assert (cells_of(np.repeat(mid[:, None], 3, 1)) == np.arange(len(names))).all() and 0 < blank.sum() < len(blank) / 2
    two = [Polygon([(0, 0), (4, 0), (4, 4), (0, 4)]), Polygon([(4, 0), (8, 0), (8, 4), (4, 4)])]
    shared = np.array([[(4, 0, 0), (4, 4, 0), (4, 4, 3)], [(4, 4, 0), (4, 0, 0), (4, 0, 3)], [(90, 0, 0), (91, 0, 0), (91, 0, 1)]], float)
    assert owners({"xyz": shared}, two).tolist() == [0, 1, -1], "two houses share a line, each keeps its own wall"
    print("check_buildings checks pass")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("tiles", nargs="*")
    ap.add_argument("--models", type=Path, default=SF / "open_air")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "open_air" / "building_faults.json")
    ap.add_argument("--planned", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    check()
    if args.check:
        return
    everything, things, seen, triangles = [], set(), 0, 0
    for f in sorted((ROOT / "data" / "open_air").glob("*/plan_s*.json")):
        name = f"{f.parent.name}_{f.stem[5:]}"
        path = args.models / f"{name}.glb"
        plan = json.loads(f.read_text())
        if not plan["buildings"] or (args.tiles and name not in args.tiles) or not (args.planned or path.exists()):
            continue
        geo = without_landmarks(plan, dict(np.load(f.with_suffix(".npz"))))
        tri = planned_tile(f.parent.name, plan["s0"], plan, geo) if args.planned else read_tile(path)
        triangles += len(tri["xyz"])
        rows = check_tile(name, tri, plan, geo)
        seen += len(rows)
        everything += [r for r in rows if r["faults"]]
        trucks = {r["id"] for r in rows if "street_thing" in r["faults"]}
        things |= {middle(b) for b in plan["buildings"] if b["id"] in trucks} - {None}
        counts = Counter(k for r in rows for k in r["faults"])
        print(f"{name}: {len(rows)} buildings, " + (", ".join(f"{k} {counts[k]}" for k in FAULTS if counts[k]) or "no fault"), flush=True)
    if not seen:
        raise SystemExit(f"no building looked over: no such tile, or no models in {args.models}")
    args.out.write_text(json.dumps(everything, indent=0))
    if things:
        known = {tuple(at) for at in json.loads(STREET_THINGS.read_text())} if STREET_THINGS.exists() else set()
        STREET_THINGS.write_text(json.dumps(sorted(known | things)) + "\n")
    for k in FAULTS:
        bad = sorted((r for r in everything if k in r["faults"]), key=lambda r: (r["band"] != "near", -r["faults"][k] / max(r["d_track"], 15)))
        print(f"\n{k}: {sum(r['band'] == 'near' for r in bad)} near, {sum(r['band'] == 'mid' for r in bad)} mid")
        for r in bad[:8]:
            print(f"   s {r['s']:>6} {r['d_track']:>5.0f} m off  {r['id']:<14} {r['faults'][k]}  ({r['tile']})")
    print(f"\n{seen} buildings looked over in {triangles / 1e6:.2f} M triangles, {len({(r['tile'], r['id']) for r in everything if set(r['faults']) - {'twin'}})} with a fault other than twin")


if __name__ == "__main__":
    main()
