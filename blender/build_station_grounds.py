"""Build the ground round a station that the near tiles leave bare: car parks, bus plazas and islands, bay lines, bus shelters
and lamps, from the plans of pipeline/station_grounds.py. The approach is build_lineside_west.py's Daly City loop:
each surface is laid on the near ground as the game draws it, a few centimetres over it, and leaves out the tile's own streets.

    /Applications/Blender.app/Contents/MacOS/Blender --background \
        --python blender/build_station_grounds.py -- [--out FOLDER] [SITE ...]

[PHOTO] Wikimedia Commons, "New west busway at El Cerrito del Norte station, March 2021": a concrete island with a red kerb, glass
shelters with a blue roof on two grey posts at the back and a bench, and tall round lamp posts with one arm over the lane.
[ASSUMED] sizes read from that photo by eye, against a bus 3.2 m tall and a kerb 0.15 m.

Reads  data/open_air/station_grounds/<site>.json, data/red_line/ground/tiles.json, the near tiles (assets/sf/ground_red/near_s*.glb)
       and the station models listed in assets/sf/models.json over the site.
Writes assets/sf/open_air/station_<site>.glb and assets/sf/models.d/open_air_station_<site>.json (or both into --out).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_above_ground import Builder, material  # noqa: E402
from build_balboa_footbridge import bar  # noqa: E402
from build_lineside_west import box, quad  # noqa: E402
from build_open_air_walls import tinted  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
PLANS = ROOT / "data" / "open_air" / "station_grounds"
GROUND = ROOT / "data" / "red_line" / "ground"
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

LAY_M = 0.06       # a car park over the drawn ground, under the tile's own asphalt (0.07, street_surfaces.LIFT_M)
KERB_M = 0.15      # a plaza's or an island's top over its car park or lane (6 in)
SLIVER_M2 = 1e-3   # triangles smaller than this in plan are dropped: along a straight edge they stand upright inside the kerb's face
RIM_M = 0.15       # the kerb's top round a planted bed (6 in), and it lies RIM_UP_M over the bed
RIM_UP_M = 0.02
PAINT_M = 0.085    # bay lines over the ground, above both asphalts
LINE_HALF = 0.05   # a bay line 4 in wide
PAD_M = 0.095      # a bus lane's concrete strip: over the asphalt (0.07), under the tile's own paint (0.12)
FENCE_M = 1.2      # [PHOTO] the black chain-link fence, half as high as the shelters
MESH_M = 0.1016    # what one repeat of chainlink.png covers, as build_open_air_walls.py
APART_M = 100.0    # groups of surfaces farther apart than this become meshes of their own
STEP_M = 2.0       # the surfaces follow the ground at this spacing
BARE_MOST = 0.005  # the part of a car park that may show the earth; 6% did in teeth along the aisles
BRICK_TINT = (0.62, 0.36, 0.30)  # the concrete picture as red paving brick, by the NAIP aerial beside West Oakland's long plaza
BLACK_TINT = (0.03, 0.03, 0.03)  # the galvanized mesh picture, coated black
RED_M = 6.0        # a kerb this near a bus lane's middle is painted red, on both sides of the lane [PHOTO]
SHELTER = {"long": 4.2, "deep": 1.6, "front": 2.55, "back": 2.8, "in": 1.9}  # [PHOTO] length, depth, roof heights, back from the kerb
LAMP = {"high": 9.0, "arm": 1.8, "r": 0.1}  # [PHOTO] the pole's height, its arm's reach and its radius


def log(*a: object) -> None:
    print("[station_grounds]", *a, flush=True)


def inside(p: np.ndarray, ring: np.ndarray) -> np.ndarray:
    """Which points (n, 2) lie inside a closed ring (m, 2), by counting crossings."""
    x, y = p[:, :1], p[:, 1:]
    a, c = ring[None, :-1], ring[None, 1:]
    cross = ((a[..., 1] > y) != (c[..., 1] > y)) & (x < (c[..., 0] - a[..., 0]) * (y - a[..., 1]) / (c[..., 1] - a[..., 1] + 1e-12) + a[..., 0])
    return cross.sum(1) % 2 == 1


def within(ring, wide) -> bool:
    """Whether one closed ring lies inside another, by a grid of points in it: their edges may run together."""
    ring, wide = np.asarray(ring, float), np.asarray(wide, float)
    lo, hi = ring.min(0), ring.max(0)
    grid = np.stack(np.meshgrid(np.arange(lo[0], hi[0], 0.25), np.arange(lo[1], hi[1], 0.25)), -1).reshape(-1, 2)
    grid = grid[inside(grid, ring)]
    return len(grid) > 0 and inside(grid, wide).mean() > 0.9


def fine(ring: np.ndarray, step: float) -> np.ndarray:
    """A closed ring with a point at least every step, the last point not repeated."""
    out = []
    for a, c in zip(ring[:-1], ring[1:]):
        n = max(1, math.ceil(np.hypot(*(c - a)) / step))
        out.append(a + (c - a) * np.arange(n)[:, None] / n)
    return np.vstack(out)


def to_lane(at: np.ndarray, lane: np.ndarray) -> float:
    """From a place to the nearest part of a lane's middle: along its stretches too, not only its mapped corners."""
    a, d = lane[:-1], np.diff(lane, axis=0)
    t = np.clip(((at - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-9), 0, 1)
    return float(np.hypot(*(a + t[:, None] * d - at).T).min())


def imported(path: Path) -> list[bpy.types.Object]:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    bpy.context.view_layer.update()
    return [o for o in bpy.data.objects if o not in before and o.type == "MESH"]


def tree_of(objects: list[bpy.types.Object]) -> tuple[BVHTree, BVHTree]:
    """Two trees over the objects: the faces of the tile's streets (asphalt, kerb concrete or paint), and all the others."""
    verts, faces, street = [], [], []
    for o in objects:
        first = len(verts)
        verts += [o.matrix_world @ v.co for v in o.data.vertices]
        faces += [[first + k for k in p.vertices] for p in o.data.polygons]
        street += ["street" in (o.data.materials[p.material_index].name if o.data.materials else "") for p in o.data.polygons]
    return tuple(BVHTree.FromPolygons(verts, [f for f, s in zip(faces, street) if s == kind]) for kind in (True, False))


class Ground:
    """The near ground as the game draws it (without its buildings) and the station models standing on it."""

    def __init__(self, s0: float, s1: float) -> None:
        tiles = [t["name"] for t in json.loads((GROUND / "tiles.json").read_text())["tiles"]
                 if t["name"].startswith("near") and t["s0"] < s1 and t["s1"] > s0]
        ground = [o for t in tiles for o in imported(SF / "ground_red" / f"{t}.glb") if not o.name.endswith("_buildings")]
        self.street, self.tree = tree_of(ground)
        stations = [m["url"] for m in json.loads((SF / "models.json").read_text())["models"]
                    if "/stations/" in m["url"] and m.get("s0", 1e9) < s1 and m.get("s1", -1e9) > s0]
        self.station = tree_of([o for u in stations for o in imported(SF.parent / u)])[1] if stations else None
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o)
        log(f"ground of {', '.join(tiles)}; stations {', '.join(stations) or 'none'}")

    def z(self, x: float, y: float) -> float:
        """The bare ground, under the tile's own streets where it has them."""
        hit = self.tree.ray_cast(Vector((x, y, 400.0)), Vector((0, 0, -1)))[0]
        assert hit is not None, f"no ground drawn at {x:.0f}, {y:.0f}"
        return hit.z

    def on_street(self, x: float, y: float) -> bool:
        return self.street.ray_cast(Vector((x, y, 400.0)), Vector((0, 0, -1)))[0] is not None

    def under_station(self, x: float, y: float, z: float) -> bool:
        """Whether a station model has a floor or a wall here, at the ground."""
        if self.station is None:
            return False
        return self.station.ray_cast(Vector((x, y, z + 1.2)), Vector((0, 0, -1)), 1.6)[0] is not None


def lay(b: Builder, ground: Ground, outer, holes, up: float, top, side=None, street_ok: bool = False) -> None:
    """A surface over an outline with holes, up over the ground, following it; without the tile's streets unless street_ok, and
    never where a station stands. A car park (no side) runs on under the edge of a street: left out by its middle alone, a
    triangle there showed the earth, in a row of brown teeth along every aisle. With side (a material, or a function of the place that gives one), an upright face down every
    free edge: a kerb."""
    outer = np.asarray(outer, float)
    holes = [np.asarray(h, float) for h in holes]
    rings = [fine(outer, STEP_M)] + [fine(h, STEP_M) for h in holes]
    lo, hi = outer.min(0), outer.max(0)
    gx, gy = np.meshgrid(np.arange(lo[0] + STEP_M / 2, hi[0], STEP_M), np.arange(lo[1] + STEP_M / 2, hi[1], STEP_M))
    grid = np.column_stack([gx.ravel(), gy.ravel()])
    keep = inside(grid, outer)
    for h in holes:
        keep &= ~inside(grid, h)
    pts, edges = [], []
    for r in rings:
        n0 = len(pts)
        pts += r.tolist()
        edges += [(n0 + k, n0 + (k + 1) % len(r)) for k in range(len(r))]
    pts += grid[keep].tolist()
    co, _, faces, *_ = delaunay_2d_cdt([Vector(p) for p in pts], edges, [], 0, 1e-3)
    xy = np.array([tuple(p) for p in co])
    mid = np.array([xy[list(f)].mean(0) for f in faces])
    ok = inside(mid, outer)
    for h in holes:
        ok &= ~inside(mid, h)
    z = np.array([ground.z(*p) for p in xy])
    covered = [ground.on_street(*p) for p in xy]
    count = {}
    first = b.add_verts(np.column_stack([xy, z + up]))
    for f, m, good in zip(faces, mid, ok):
        if not good:
            continue
        street = not street_ok and ground.on_street(*m) and (side is not None or all(covered[k] for k in f))
        if street or ground.under_station(*m, ground.z(*m)):
            continue
        (ax, ay), (cx, cy), (dx, dy) = (xy[k] for k in f[:3])
        twice = (cx - ax) * (dy - ay) - (cy - ay) * (dx - ax)
        if abs(twice) / 2 < SLIVER_M2:
            continue
        f = list(f) if twice > 0 else list(f)[::-1]
        b.face([first + k for k in f], top, [tuple(xy[k] / 4.0) for k in f])
        for e in zip(f, f[1:] + f[:1]):
            count[e] = count.get(e, 0) + 1
    if side is None:
        return
    for i, j in (e for e in count if (e[1], e[0]) not in count):
        mat = side(xy[[i, j]].mean(0)) if callable(side) else side
        low = b.add_verts(np.array([[*xy[i], z[i] + LAY_M - 0.05], [*xy[j], z[j] + LAY_M - 0.05], [*xy[j], z[j] + up], [*xy[i], z[i] + up]]))
        run = np.hypot(*(xy[j] - xy[i])) / 2
        b.face([low, low + 1, low + 2, low + 3], mat, [(0, 0), (run, 0), (run, 0.1), (0, 0.1)])


def bare_part(b: Builder, ground: Ground, lot: dict) -> float:
    """How much of a car park shows the earth: neither what is built so far, nor a street of the tile, nor the station covers it."""
    ring = np.asarray(lot["outer"], float)
    built = BVHTree.FromPolygons([Vector(v) for v in np.vstack(b.verts)], b.faces)
    lo, hi = ring.min(0), ring.max(0)
    p = np.stack(np.meshgrid(np.arange(lo[0], hi[0], 0.5), np.arange(lo[1], hi[1], 0.5)), -1).reshape(-1, 2)
    p = p[inside(p, ring)]
    down = Vector((0, 0, -1))
    seen = [built.ray_cast(Vector((*q, 400.0)), down)[0] is None and not ground.on_street(*q) and not ground.under_station(*q, ground.z(*q)) for q in p]
    return float(np.mean(seen))


def band(b: Builder, ground: Ground, a, c, half: float, up: float, mat) -> None:
    """A flat strip from a to c, half wide each side, up over the ground."""
    a, c = np.asarray(a, float), np.asarray(c, float)
    t = (c - a) / max(np.hypot(*(c - a)), 1e-9)
    n = np.array([-t[1], t[0]]) * half
    quad(b, [[*q, ground.z(*q) + up] for q in (a - n, c - n, c + n, a + n)], mat)


def bed(b: Builder, ground: Ground, outer, holes, m: dict, side, street_ok: bool = False) -> None:
    """A planted bed with the concrete top of its kerb round it."""
    lay(b, ground, outer, holes, LAY_M + KERB_M, m["bed"], side, street_ok)
    ring = np.asarray(outer, float)
    x, y = ring.T
    if np.dot(x, np.roll(y, -1)) < np.dot(y, np.roll(x, -1)):
        ring = ring[::-1]
    ring = fine(ring, STEP_M)  # counterclockwise: the bed lies on the left of every edge
    for a, c in zip(ring, np.roll(ring, -1, 0)):
        long = np.hypot(*(c - a))
        mid = (a + c) / 2
        if long < 1e-6 or not street_ok and ground.on_street(*mid) or ground.under_station(*mid, ground.z(*mid)):
            continue
        into = np.array([a[1] - c[1], c[0] - a[0]]) / long * RIM_M
        quad(b, [[*q, ground.z(*q) + LAY_M + KERB_M + RIM_UP_M] for q in (a, c, c + into, a + into)], side(mid) if callable(side) else side, [tuple(q / 4.0) for q in (a, c, c + into, a + into)])


def shelter(b: Builder, foot: np.ndarray, along: np.ndarray, back: np.ndarray, m: dict) -> None:
    """[PHOTO] Two posts at the back, a glass back panel between them, a bench, and a flat blue roof falling toward the kerb."""
    half, deep = SHELTER["long"] / 2, SHELTER["deep"]

    def at(x: float, y: float, z: float) -> np.ndarray:
        return foot + np.r_[along * x + back * y, z]

    for x in (-half + 0.2, half - 0.2):
        bar(b, at(x, deep - 0.2, -0.1), at(x, deep - 0.2, SHELTER["back"]), 0.06, m["post"], 6)
    quad(b, [at(-half + 0.25, deep - 0.22, 0.15), at(half - 0.25, deep - 0.22, 0.15), at(half - 0.25, deep - 0.22, 2.3),
             at(-half + 0.25, deep - 0.22, 2.3)], m["glass"])
    roof = [at(-half, -0.1, SHELTER["front"]), at(half, -0.1, SHELTER["front"]), at(half, deep, SHELTER["back"]), at(-half, deep, SHELTER["back"])]
    box(b, roof, -0.09, 0.0, m["roof"])
    quad(b, [p - [0, 0, 0.09] for p in roof][::-1], m["roof"])
    box(b, [at(-0.9, deep - 0.65, 0), at(0.9, deep - 0.65, 0), at(0.9, deep - 0.25, 0), at(-0.9, deep - 0.25, 0)], 0.4, 0.46, m["post"])


def lamp(b: Builder, foot: np.ndarray, arm: np.ndarray, m: dict) -> None:
    """A round pole with one arm over the lane, or two along the rows where arm is (0, 0), each with a flat head."""
    top = foot + [0, 0, LAMP["high"]]
    bar(b, foot - [0, 0, 0.3], top, LAMP["r"], m["post"], 8)
    for d in ([arm] if np.hypot(*arm) > 0.5 else [np.array([1.0, 0.0]), np.array([-1.0, 0.0])]):
        d = d / np.hypot(*d)
        end = top + np.r_[d * LAMP["arm"], 0.25]
        bar(b, top - [0, 0, 0.4], end, 0.05, m["post"], 6)
        s = np.array([-d[1], d[0]])
        ring = [np.r_[end[:2] + a * d * 0.35 + c * s * 0.18, end[2] - 0.05] for a, c in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        box(b, ring, 0.0, 0.12, m["head"])
        quad(b, np.array(ring)[::-1], m["lens"])


def fence(b: Builder, ground: Ground, points: list, m: dict) -> None:
    """[PHOTO] Black chain link on round posts with a top rail, standing on a bus island's concrete."""
    p = np.array([[x, y, ground.z(x, y) + LAY_M + KERB_M] for x, y in points])
    run, top = 0.0, np.array([0, 0, FENCE_M])
    for a, c in zip(p[:-1], p[1:]):
        n = float(np.hypot(*(c - a)[:2]))
        k = b.add_verts(np.array([a, c, c + top, a + top]))
        u0, u1, v = run / MESH_M, (run + n) / MESH_M, FENCE_M / MESH_M
        b.face([k, k + 1, k + 2, k + 3], m["mesh"], [(u0, 0), (u1, 0), (u1, v), (u0, v)])
        bar(b, a + top, c + top, 0.02, m["black"], 6)
        run += n
    for a in p:
        bar(b, a - [0, 0, 0.1], a + top + [0, 0, 0.05], 0.03, m["black"], 6)


def materials() -> dict:
    # Named like the near tiles' own streets and paint (build_red_ground.py), so the sim lifts and lays them the same way
    # (config.js paintGain, groundDetail.js, models.js gainPaint): under their own names the lots came out far darker.
    concrete = material("red_ground_near_street_stg_concrete", image=GROUND / "street_concrete.png", rough=0.9, double=True)
    return {"asphalt": material("red_ground_near_street_stg_asphalt", image=GROUND / "street_asphalt.png", rough=0.95),
            "concrete": concrete,
            "kerb": concrete,
            "brick": material("red_ground_near_street_stg_brick_concrete", image=GROUND / "street_concrete.png", rough=0.95),
            "red": material("street_paint_red_stg", colour=(0.30, 0.030, 0.026), rough=0.7, double=True),
            # named as ground, so groundDetail.js draws its grass; the colour is before config.js paintGain
            "bed": material("red_ground_near_stg_bed", colour=(0.020, 0.0266, 0.0127), rough=1.0),
            "paint": material("street_paint_white_stg", colour=(0.55, 0.55, 0.52), rough=0.8),
            "post": material("stg_post", colour=(0.32, 0.33, 0.34), rough=0.5, metal=0.5),
            "mesh": material("oa_wall_fence_black", image=ROOT / "data" / "above_ground" / "tex" / "chainlink.png", rough=0.6, alpha_clip=True, double=True),
            "black": material("stg_fence_black", colour=(0.012, 0.012, 0.012), rough=0.5),
            "roof": material("stg_shelter_roof", colour=(0.05, 0.16, 0.36), rough=0.45, metal=0.3, double=True),
            "glass": material("stg_glass", colour=(0.55, 0.62, 0.66), rough=0.1, alpha=0.3, double=True),
            "head": material("stg_lamp_head", colour=(0.07, 0.065, 0.06), rough=0.6),
            "lens": material("stg_lamp_lens", colour=(0.8, 0.78, 0.7), rough=0.3)}


def build(site: str) -> tuple[Builder, dict]:
    p = json.loads((PLANS / f"{site}.json").read_text())
    ground, b, m = Ground(p["s0"], p["s1"]), Builder(), materials()
    tinted(m["mesh"], BLACK_TINT)
    tinted(m["brick"], BRICK_TINT)
    lanes = [np.asarray(w, float) for w in p["busways"]]

    def kerb_colour(at: np.ndarray):
        near = min((to_lane(at, w) for w in lanes), default=99.0)
        return m["red"] if near < RED_M else m["kerb"]

    for lot in p["lots"]:
        lay(b, ground, lot["outer"], [], LAY_M, m["asphalt"])  # its islands are laid over it as beds
        for a, c in lot["lines"]:
            band(b, ground, a, c, LINE_HALF, PAINT_M, m["paint"])
        for h in lot["holes"]:
            beds = [g["outer"] for g in p["islands"] if within(g["outer"], h)]
            if beds:  # the paving between planted beds; it was one plain green sheet over them
                lay(b, ground, h, beds, LAY_M + KERB_M, m["concrete"], m["kerb"], street_ok=True)
                for ring in beds:
                    bed(b, ground, ring, [], m, m["kerb"], street_ok=True)
            else:
                bed(b, ground, h, [], m, m["kerb"], street_ok=True)
        bare = bare_part(b, ground, lot)
        log(f"car park: {bare:.2%} bare earth")
        assert bare < BARE_MOST, "earth shows between a car park and the tile's own aisles"
    for g in p["plazas"]:
        lay(b, ground, g["outer"], g["holes"], LAY_M + KERB_M, m["brick" if g.get("brick") else "concrete"], kerb_colour)
    for g in p["islands"]:
        if any(within(g["outer"], h) for lot in p["lots"] for h in lot["holes"]):
            continue  # laid with its car park
        bed(b, ground, g["outer"], g["holes"], m, kerb_colour)
    for g in p["pads"]:
        lay(b, ground, g["outer"], g["holes"], PAD_M, m["concrete"], street_ok=True)
    for points in p["fences"]:
        fence(b, ground, points, m)
    for x, y, tx, ty in p["shelters"]:
        back = np.array([tx - x, ty - y]) / np.hypot(tx - x, ty - y)
        shelter(b, np.array([x, y, ground.z(x, y) + LAY_M + KERB_M]), np.array([-back[1], back[0]]), back, m)
    for s in p["stops"]:
        kerb, at = np.asarray(s["kerb"]), np.asarray(s["at"])
        h = math.radians(s["heading"])
        along = np.array([math.cos(h), math.sin(h)])
        back = (at - kerb) - along * np.dot(at - kerb, along)
        back /= max(np.hypot(*back), 1e-9)
        foot = kerb + back * (SHELTER["in"] + 1.6)  # the lane's middle is about 1.6 m from its kerb
        shelter(b, np.r_[foot, ground.z(*foot) + LAY_M + KERB_M], along, back, m)
    for x, y, ax, ay in p["lamps"]:
        lamp(b, np.array([x, y, ground.z(x, y)]), np.array([ax, ay]), m)
    return b, p


def split_far(obj: bpy.types.Object) -> list[bpy.types.Object]:
    """The model as one mesh for each group of surfaces that stands apart: the web copy rounds points to a mesh's length over
    65,535, and West Oakland's 840 m in one mesh pressed the bay lines into the asphalt."""
    mesh = obj.data
    mid = np.empty(len(mesh.polygons) * 3)
    mesh.polygons.foreach_get("center", mid)
    mid = mid.reshape(-1, 3)
    along = mid[:, int(np.argmax(np.ptp(mid[:, :2], axis=0)))]
    order = np.sort(along)
    wide = np.nonzero(np.diff(order) > APART_M)[0]
    if not len(wide):
        return [obj]
    before = set(bpy.data.objects)
    mesh.polygons.foreach_set("select", along > order[wide[0]] + APART_M / 2)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.context.tool_settings.mesh_select_mode = (False, False, True)
    bpy.ops.mesh.separate(type="SELECTED")
    bpy.ops.object.mode_set(mode="OBJECT")
    far = next(o for o in bpy.data.objects if o not in before)
    far.name = f"{obj.name}_{len(before) + 1}"
    return [obj, *split_far(far)]


def export(site: str, out: Path | None) -> None:
    b, p = build(site)
    obj = b.to_object(f"station_{site}")
    obj["s0"], obj["s1"] = p["s0"], p["s1"]
    bpy.ops.object.select_all(action="DESELECT")
    for part in split_far(obj):
        part.select_set(True)
    glb = (out or SF / "open_air") / f"station_{site}.glb"
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                              export_image_format="AUTO", export_jpeg_quality=85, export_animations=False)
    entry = {"url": f"sf/open_air/{glb.name}", "kind": "above_ground", "route": "red", "name": f"Station ground, {site}", "s0": p["s0"], "s1": p["s1"]}
    ((out or SF / "models.d") / f"open_air_station_{site}.json").write_text(json.dumps(entry, indent=1) + "\n")
    log(f"{site}: {sum(len(f) - 2 for f in b.faces):,} triangles, {glb.stat().st_size / 1e6:.2f} MB")


def check() -> None:
    square = np.array([[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]], float)
    assert inside(np.array([[5, 5], [15, 5], [-1, 5]]), square).tolist() == [True, False, False]
    assert len(fine(square, 2.0)) == 20
    assert within(square / 2, square) and not within(square, square / 2) and not within(square + 20, square)
    assert to_lane(np.array([50.0, 3.0]), np.array([[0, 0], [100, 0]], float)) == 3.0, "beside the middle of a long stretch"


def main() -> None:
    check()
    out = Path(ARGS[ARGS.index("--out") + 1]).resolve() if "--out" in ARGS else None
    sites = [a for a in ARGS if (PLANS / f"{a}.json").exists()] or [p.stem for p in sorted(PLANS.glob("*.json"))]
    for site in sites:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        export(site, out)


if __name__ == "__main__":
    main()
