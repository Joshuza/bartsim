"""SFO's AirTrain: the concrete guideway over BART's tracks and round the airport, the frames and columns it
stands on, and a few standing trains. pipeline/sfo_airtrain.py says where everything goes and
cites the map, the lidar, the film and the photos; this script gives it its shape.

  decks    one box girder under each deck, whatever its outline: an upright edge with a parapet, sides that
           slope in to a flat underside, and the running surface on top.
  lanes    two concrete pads the rubber tyres run on, the steel beam between them that steers the train, the
           raised walkway, and a railing where the walkway is at the deck's edge.
  frames   over BART: a deep cap beam with round ends on two round columns.
  trains   Bombardier CX-100 cars, light blue, 12.8 x 2.8 x 3.4 m (en.wikipedia.org/wiki/Innovia_APM_100),
           windows and doors placed by eye from "AirTrain nearing West Field Road station, July 2018.jpg".

Sizes marked [PHOTO] are judged by eye from the photos named in the planner; [ASSUMED] ones are guesses.
Concrete is the procedural texture BART's own aerials use (data/stations/west_oakland/tex_proc).

Run headless after pipeline/sfo_airtrain.py:
  /Applications/Blender.app/Contents/MacOS/Blender --background --python blender/build_sfo_airtrain.py
(add "-- --out FOLDER" to try it without touching assets/)
Writes assets/sf/open_air/sfo_airtrain.glb and assets/sf/models.d/open_air_sfo_airtrain.json.
"""
import json
import math
import struct
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_red_ground import model_range, stub_alias  # noqa: E402
from build_west_oakland import material  # noqa: E402
from fresh import require_fresh  # noqa: E402

PLAN = ROOT / "data" / "open_air" / "sfo" / "airtrain.json"
GLB = ROOT / "assets" / "sf" / "open_air" / "sfo_airtrain.glb"
MODELS_D = ROOT / "assets" / "sf" / "models.d" / "open_air_sfo_airtrain.json"

# Heights from the running surface.
PARAPET_UP = 0.8  # [LIDAR]
EDGE_DOWN = 0.35  # [PHOTO] how far the upright edge runs down before the side slopes in
PAD = (0.95, 0.28, 0.28)  # [PHOTO] a pad's distance from the lane's centre, half its width, its height
BEAM = (0.14, 0.12, 0.46)  # [PHOTO] the guide beam's half width, bottom and top
WALK_UP = 1.15  # [LIDAR]
RAIL_UP, RAIL_BARS, RAIL_T = 1.1, (0.35, 0.72, 1.1), 0.05  # [PHOTO] a waist-high steel railing with three bars
RAIL_IN = 0.15  # from the walkway's outer edge
LANE_STEP = 2  # every second lane point, 4 m apart
CAP_DEEP, LEG_R = 2.3, 1.2  # [FILM] scaled from the cap's length in the lidar
COLUMN_R = 1.0  # [PHOTO] a little thinner than the frames' legs
SIDES, FOOTING_DOWN, INTO = 20, 0.5, 0.05  # a column's faces; how far it runs into the ground and the concrete over it
TOWER_SLOPE = 1.2  # [PHOTO] the tower's top slopes
TEX_M = 3.0  # the concrete repeats every 3 m, as on BART's aerials
BOARD_TALL_M = 1.0  # and the girders' picture every 1 m up or across
SMOOTH_DEG = 35.0
PART_TRIS, PART_M = 12000, 200.0  # a mesh is cut until a part is this small either way, so the sim draws only what is in view

CAR_L, CAR_W, CAR_H = 12.8, 2.8, 3.4
CAR_FLOOR = 0.75  # [PHOTO] the blue body starts here, over a dark underframe
CAR_BLUE, CAR_GLASS, CAR_DARK, CAR_YELLOW = (0.16, 0.31, 0.41), (0.02, 0.03, 0.035), (0.05, 0.055, 0.06), (0.75, 0.48, 0.05)
STEEL = (0.36, 0.43, 0.49)  # [FILM] blue-grey galvanised railings


class Mesh:
    """Faces with texture coordinates, gathered into one object of one material. tall: how many metres its picture is high."""

    def __init__(self, name: str, mat: bpy.types.Material, tall: float = TEX_M) -> None:
        self.name, self.mat, self.tall, self.bm = name, mat, tall, bmesh.new()
        self.uv = self.bm.loops.layers.uv.new("UVMap")

    def face(self, pts: list, uvs: list) -> None:
        f = self.bm.faces.new([self.bm.verts.new(p) for p in pts])
        for loop, uv in zip(f.loops, uvs):
            loop[self.uv].uv = (uv[0] / TEX_M, uv[1] / self.tall)

    def strip(self, low: np.ndarray, high: np.ndarray, closed: bool = False) -> None:
        """Quads between two lines of points. Seen from its front, low runs left to right under high."""
        along = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(np.vstack([low, low[:1]]), axis=0), axis=1))]
        tall = float(np.linalg.norm(high[0] - low[0]))
        for i in range(len(low) if closed else len(low) - 1):
            j = (i + 1) % len(low)
            self.face([low[i], low[j], high[j], high[i]], [(along[i], 0), (along[i + 1], 0), (along[i + 1], tall), (along[i], tall)])

    def box(self, frame: tuple, x: tuple, y: tuple, z: tuple) -> None:
        """A box in a frame (origin, forward, left), open underneath where nothing sees it."""
        o, f, n = frame
        p = [[np.array([*(o[:2] + a * f + b * n), o[2] + c]) for c in z] for a, b in ((x[0], y[0]), (x[1], y[0]), (x[1], y[1]), (x[0], y[1]))]
        self.strip(np.array([q[0] for q in p]), np.array([q[1] for q in p]), closed=True)
        self.face([q[1] for q in p], [(x[0], y[0]), (x[1], y[0]), (x[1], y[1]), (x[0], y[1])])

    def prism(self, ring: np.ndarray, z0: float, z1: float, bottom: bool) -> None:
        """An upright solid on an anticlockwise outline."""
        low, high = (np.column_stack([ring, np.full(len(ring), z)]) for z in (z0, z1))
        self.strip(low, high, closed=True)
        self.face(list(high), ring.tolist())
        if bottom:
            self.face(list(low[::-1]), ring[::-1].tolist())

    def build(self) -> bpy.types.Object:
        bmesh.ops.remove_doubles(self.bm, verts=self.bm.verts, dist=0.001)
        bmesh.ops.triangulate(self.bm, faces=[f for f in self.bm.faces if len(f.verts) > 4])
        mesh = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(mesh)
        self.bm.free()
        mesh.materials.append(self.mat)
        mesh.shade_smooth()
        mesh.set_sharp_from_angle(angle=math.radians(SMOOTH_DEG))
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        return obj


def inside(points: np.ndarray, rings: list[np.ndarray]) -> np.ndarray:
    """Which points lie within the outlines, holes left out: a line east from them crosses an odd number of edges."""
    odd = np.zeros(len(points), bool)
    for ring in rings:
        for a, b in zip(ring[:, :2], np.roll(ring[:, :2], -1, axis=0)):
            if a[1] == b[1]:
                continue
            crosses = (points[:, 1] >= min(a[1], b[1])) & (points[:, 1] < max(a[1], b[1]))
            x = a[0] + (points[:, 1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
            odd ^= crosses & (x > points[:, 0])
    return odd


class Lanes:
    """The lanes' middle lines, to lay the concrete's picture along a curved deck instead of along the compass."""

    def __init__(self, lanes: list[dict]) -> None:
        self.a, self.b, self.start, self.lane = [], [], [], []
        for k, plan in enumerate(lanes):
            p = np.array(plan["xyz"])[:, :2]
            step = np.linalg.norm(np.diff(p, axis=0), axis=1)
            p, step = p[np.r_[True, step > 1e-6]], step[step > 1e-6]
            self.a.append(p[:-1]), self.b.append(p[1:])
            self.start.append(np.r_[0.0, np.cumsum(step)[:-1]]), self.lane.append(np.full(len(step), k))
        self.a, self.b, self.start, self.lane = (np.concatenate(v) for v in (self.a, self.b, self.start, self.lane))
        self.long = np.linalg.norm(self.b - self.a, axis=1)
        self.along = (self.b - self.a) / self.long[:, None]

    def nearest(self, xy: np.ndarray, only: np.ndarray) -> tuple[int, np.ndarray]:
        """(the piece of lane nearest to a point, how far along it that is), among the pieces in only."""
        t = np.clip(((xy - self.a[only]) * self.along[only]).sum(1), 0, self.long[only])
        k = np.linalg.norm(self.a[only] + t[:, None] * self.along[only] - xy, axis=1).argmin()
        return int(only[k]), xy - self.a[only[k]]

    def uv(self, corners: np.ndarray) -> list[tuple[float, float]]:
        """(metres along, metres left) of a face's corners on the lane nearest to its middle."""
        lane = self.lane[self.nearest(corners.mean(0), np.arange(len(self.a)))[0]]
        out, mine = [], np.flatnonzero(self.lane == lane)
        for xy in corners:
            k, off = self.nearest(xy, mine)
            (fx, fy) = self.along[k]
            out.append((float(self.start[k] + off @ (fx, fy)), float(off @ (-fy, fx))))
        return out


def fill(mesh: Mesh, levels: list[tuple[list[np.ndarray], float]], lanes: Lanes, down: bool = False) -> None:
    """Triangles over the area between the outlines, each set of outlines at its own height from the running
    surface. One set makes a flat floor; a second set inside it makes a slope between the two."""
    rings = [r for group, _ in levels for r in group]
    pts = np.vstack([np.column_stack([r[:, :2], r[:, 2] + up]) for group, up in levels for r in group])
    origin = pts[:, :2].mean(axis=0)  # Blender's 2D points are single precision, and the airport is 13 km out
    edges, start = [], 0
    for r in rings:
        edges += [(start + i, start + (i + 1) % len(r)) for i in range(len(r))]
        start += len(r)
    verts, _, faces, source, _, _ = delaunay_2d_cdt([Vector(p) for p in (pts[:, :2] - origin).tolist()], edges, [], 0, 1e-4)
    height = [pts[s[0], 2] if s else None for s in source]
    flat = np.array([tuple(v) for v in verts]) + origin
    for f, keep in zip(faces, inside(np.array([flat[list(f)].mean(axis=0) for f in faces]), rings)):
        (ax, ay), (bx, by), (cx, cy) = flat[list(f)]
        turn = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)  # twice the area, below zero where the corners run clockwise
        if keep and abs(turn) > 1e-3 and all(height[v] is not None for v in f):
            order = f[::-1] if (turn > 0) == down else f
            mesh.face([(*flat[v], height[v]) for v in order], lanes.uv(flat[list(order)]))


def deck(concrete: Mesh, under: Mesh, plan: dict, depth: float, lanes: Lanes) -> None:
    """One box girder. The planner gives outlines with the solid on their left or right; wall() sorts that out."""
    outline, inner, soffit = ([np.array(r) for r in plan[k]] for k in ("outline", "inner", "soffit"))

    def wall(rings: list, low: float, high: float, outward: bool) -> None:
        for k, r in enumerate(rings):
            area = np.sum(r[:, 0] * np.roll(r[:, 1], -1) - np.roll(r[:, 0], -1) * r[:, 1])
            hole = inside(r[:1, :2] + 1e-4, [o for j, o in enumerate(rings) if j != k])[0]
            r = r if (area > 0) != (hole == outward) else r[::-1]
            concrete.strip(r + [0, 0, low], r + [0, 0, high], closed=True)

    wall(outline, -EDGE_DOWN, PARAPET_UP, True)
    wall(inner, 0.0, PARAPET_UP, False)
    fill(concrete, [(outline, PARAPET_UP), (inner, PARAPET_UP)], lanes)
    fill(concrete, [(inner, 0.0)], lanes)
    fill(under, [(outline, -EDGE_DOWN), (soffit, -depth)], lanes, down=True)
    fill(under, [(soffit, -depth)], lanes, down=True)


def bar(mesh: Mesh, p: np.ndarray, n: np.ndarray, side: tuple, z: tuple, bottom: bool = False) -> None:
    """A beam along a line of points: side is its (right, left) edge from the line, z its (bottom, top)."""
    right, left = (np.broadcast_to(np.asarray(s, float), len(p))[:, None] for s in side)
    r, l = np.column_stack([p[:, :2] + n * right, p[:, 2]]), np.column_stack([p[:, :2] + n * left, p[:, 2]])
    lo, hi = np.array([0, 0, z[0]]), np.array([0, 0, z[1]])
    mesh.strip(r + lo, r + hi)
    mesh.strip((l + lo)[::-1], (l + hi)[::-1])
    mesh.strip(r + hi, l + hi)
    if bottom:
        mesh.strip(l + lo, r + lo)
    for k, a, b in ((0, l, r), (-1, r, l)):
        mesh.strip(np.array([a[k] + lo, b[k] + lo]), np.array([a[k] + hi, b[k] + hi]))


def runs(keep: np.ndarray) -> list[tuple[int, int]]:
    """The (first, last) places of each unbroken run of at least two kept points."""
    ends = np.flatnonzero(np.diff(np.r_[0, keep.astype(int), 0]))
    return [(int(a), int(b) - 1) for a, b in zip(ends[::2], ends[1::2]) if b - a >= 2]


def lane(concrete: Mesh, steel: Mesh, plan: dict) -> None:
    """What lies on the deck along one lane."""
    take = np.unique(np.r_[np.arange(0, len(plan["xyz"]), LANE_STEP), len(plan["xyz"]) - 1])
    p = np.array(plan["xyz"])[take]
    t = np.gradient(p[:, :2], axis=0)
    t /= np.linalg.norm(t, axis=1)[:, None]
    n = np.column_stack([-t[:, 1], t[:, 0]])
    at, half, up = PAD
    for side in (-at, at):
        bar(concrete, p, n, (side - half, side + half), (0.0, up))
    bar(steel, p, n, (-BEAM[0], BEAM[0]), BEAM[1:])
    walk = [plan["walk"][i] for i in take]
    for a, b in runs(np.array([w is not None for w in walk])):
        edges = np.array(walk[a:b + 1])
        bar(concrete, p[a:b + 1], n[a:b + 1], (edges[:, 0], edges[:, 1]), (0.0, WALK_UP))
    rail = np.array(plan["rail"])[take]
    for a, b in runs(rail):
        q, m = p[a:b + 1], n[a:b + 1]
        out = np.array([w[1] for w in walk[a:b + 1]]) - RAIL_IN
        for z in RAIL_BARS:
            bar(steel, q, m, (out - RAIL_T / 2, out + RAIL_T / 2), (WALK_UP + z - RAIL_T, WALK_UP + z))
        for k in range(len(q)):
            steel.box((np.array([*(q[k, :2] + m[k] * out[k]), q[k, 2]]), t[a + k], m[k]), (-0.04, 0.04), (-0.04, 0.04), (WALK_UP, WALK_UP + RAIL_UP))


def circle(x: float, y: float, r: float) -> np.ndarray:
    a = np.arange(SIDES) * 2 * math.pi / SIDES
    return np.column_stack([x + r * np.cos(a), y + r * np.sin(a)])


def frame(mesh: Mesh, plan: dict, half: float) -> None:
    """A cap beam with round ends across BART's tracks, and its legs."""
    x, y0, y1, top = (plan[k] for k in ("x", "y0", "y1", "top"))
    a = np.linspace(0, math.pi, 13)
    ring = np.vstack([np.column_stack([x + half * np.cos(a), y1 - half + half * np.sin(a)]),
                      np.column_stack([x - half * np.cos(a), y0 + half - half * np.sin(a)])])
    mesh.prism(ring, top - CAP_DEEP, top, bottom=True)
    for y, ground in plan["legs"]:
        mesh.prism(circle(x, y, LEG_R), ground - FOOTING_DOWN, top - CAP_DEEP + INTO, bottom=False)


def tower(mesh: Mesh, plan: list) -> None:
    """The concrete shaft beside the last frame, its top sloping to the west."""
    x0, y0, x1, y1, ground, top = plan
    plan_ring = np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    high = np.column_stack([plan_ring, [top - TOWER_SLOPE, top, top, top - TOWER_SLOPE]])
    mesh.strip(np.column_stack([plan_ring, np.full(4, ground - FOOTING_DOWN)]), high, closed=True)
    mesh.face(list(high), plan_ring.tolist())


def car(body: Mesh, glass: Mesh, dark: Mesh, stripe: Mesh, pose: list) -> None:
    """One CX-100 car: a blue shell that leans in at both ends, black glass, a dark underframe."""
    x, y, z, heading, climb = pose
    f = np.array([math.cos(heading), math.sin(heading)])
    n = np.array([-f[1], f[0]])
    place = lambda a, b, c: np.array([*(np.array([x, y]) + a * f + b * n), z + PAD[2] + c + a * climb])  # noqa: E731
    w, h, e = CAR_W / 2, CAR_H, CAR_L / 2
    section = [(-w, CAR_FLOOR), (-w, h - 0.45), (-w + 0.12, h - 0.15), (-w + 0.45, h), (w - 0.45, h), (w - 0.12, h - 0.15), (w, h - 0.45), (w, CAR_FLOOR)]
    lean = lambda c: 0.55 * max(0.0, (c - 1.2) / (h - 1.2))  # noqa: E731  how far the end leans in at height c
    ring = lambda end, inset, k: np.array([place(end * (e - inset - lean(c)), b * k, c) for b, c in section])  # noqa: E731
    stations = [ring(-1, 0.0, 0.9), ring(-1, 0.3, 1.0), ring(1, 0.3, 1.0), ring(1, 0.0, 0.9)]
    for a, b in zip(stations, stations[1:]):
        body.strip(b[::-1], a[::-1])
    body.face(list(stations[0][::-1]), [(0, 0)] * 8)
    body.face(list(stations[-1]), [(0, 0)] * 8)
    for end in (-1, 1):  # the wide front window, and the yellow line under it
        quad = lambda b, lo, hi, out: [place(end * (e - lean(c) + out), s * b * end, c) for s, c in ((-1, lo), (1, lo), (1, hi), (-1, hi))]  # noqa: E731
        glass.face(quad(1.08, 1.45, 2.95, 0.02), [(0, 0)] * 4)
        stripe.face(quad(0.8, 1.12, 1.18, 0.02), [(0, 0)] * 4)
    for side in (-1, 1):
        panes = [(-5.3, -4.1, 1.5), (-3.75, -2.95, 1.1), (-2.85, -2.05, 1.1), (-1.7, -0.1, 1.5), (0.1, 1.7, 1.5), (2.05, 2.85, 1.1), (2.95, 3.75, 1.1), (4.1, 5.3, 1.5)]
        for a, b, low in panes:
            lo, hi = sorted((a * -side, b * -side))
            pts = [(lo, low), (hi, low), (hi, 2.75), (lo, 2.75)] if side < 0 else [(hi, low), (lo, low), (lo, 2.75), (hi, 2.75)]
            glass.face([place(s, side * (w + 0.015), c) for s, c in pts], [(0, 0)] * 4)
    for side in (-1, 1):
        low, high = (np.array([place(a, side * (w - 0.2), c) for a in (-e + 0.5, e - 0.5)][::-side]) for c in (0.12, CAR_FLOOR + 0.02))
        dark.strip(low, high)


def parts(obj: bpy.types.Object) -> list:
    """The object cut in halves across its longer side until each part is small (PART_TRIS, PART_M). The
    parts keep the whole's corner normals, so no crease shows where two meet."""
    mesh = obj.data
    middle, corners = np.empty(len(mesh.polygons) * 3, np.float32), np.empty(len(mesh.loops) * 3, np.float32)
    mesh.polygons.foreach_get("center", middle)
    mesh.corner_normals.foreach_get("vector", corners)
    middle, corners = middle.reshape(-1, 3), corners.reshape(-1, 3)
    sizes = np.array([p.loop_total for p in mesh.polygons])
    starts = np.array([p.loop_start for p in mesh.polygons])

    def halve(faces: np.ndarray) -> list:
        at = middle[faces, :2]
        span = np.ptp(at, axis=0)
        if (sizes[faces] - 2).sum() <= PART_TRIS or span.max() <= PART_M:
            return [faces]
        across = at[:, int(span.argmax())]
        low = across < (across.min() + across.max()) / 2
        return halve(faces[low]) + halve(faces[~low])

    groups = halve(np.arange(len(sizes)))
    if len(groups) == 1:
        return [obj]
    out = []
    for faces in groups:
        part = obj.copy()
        part.data = mesh.copy()
        bm = bmesh.new()
        bm.from_mesh(part.data)
        bm.faces.ensure_lookup_table()
        keep = set(faces.tolist())
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in keep], context="FACES")
        bm.to_mesh(part.data)
        bm.free()
        order = np.sort(faces)
        part.data.normals_split_custom_set(np.concatenate([corners[starts[f]:starts[f] + sizes[f]] for f in order]))
        bpy.context.scene.collection.objects.link(part)
        out.append(part)
    bpy.data.objects.remove(obj, do_unlink=True)
    return out


def export(objs: list, glb: Path) -> int:
    for o in bpy.context.scene.objects:
        o.select_set(o in objs)
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", use_selection=True, export_yup=True, export_texcoords=True,
                              export_normals=True, export_materials="EXPORT", export_image_format="AUTO", export_jpeg_quality=85,
                              export_apply=False, export_cameras=False, export_lights=False, export_animations=False)
    raw = glb.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    print(f"[sfo_airtrain] wrote {glb}: {len(raw) / 1e6:.2f} MB", flush=True)
    return sum(gltf["accessors"][p["indices"]]["count"] // 3 for m in gltf["meshes"] for p in m["primitives"])


def check(objs: dict) -> None:
    """Every deck's underside looks down, and its top up."""
    low = objs["sfo_airtrain_underside"].data
    assert max(p.normal.z for p in low.polygons) < 0.01, "a piece of the underside faces up"


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    require_fresh([PLAN], ROOT / "pipeline" / "sfo_airtrain.py", "pipeline/sfo_airtrain.py")
    plan = json.loads(PLAN.read_text())
    white = (1, 1, 1)
    board, column = material("board_formed_concrete", white, image="girder.jpg"), material("column_concrete", white, image="pier.jpg")
    m = {k: Mesh(f"sfo_airtrain_{k}", mat, BOARD_TALL_M if mat is board else TEX_M) for k, mat in {
        "deck": board, "underside": board, "columns": column, "railings": material("airtrain_steel", STEEL, 0.5),
        "cars": material("airtrain_blue", CAR_BLUE, 0.4), "car_glass": material("airtrain_glass", CAR_GLASS, 0.15),
        "car_frames": material("airtrain_dark", CAR_DARK, 0.8), "car_stripes": material("airtrain_yellow", CAR_YELLOW, 0.5)}.items()}
    lanes = Lanes(plan["lanes"])
    for d in plan["decks"]:
        deck(m["deck"], m["underside"], d, plan["girder_depth"], lanes)
    for way in plan["lanes"]:
        lane(m["deck"], m["railings"], way)
    for x, y, ground, surface in plan["columns"]:
        m["columns"].prism(circle(x, y, COLUMN_R), ground - FOOTING_DOWN, surface - plan["girder_depth"] + INTO, bottom=False)
    for f in plan["frames"]:
        frame(m["columns"], f, plan["cap_half"])
    tower(m["columns"], plan["tower"])
    for pose in plan["trains"]:
        car(m["cars"], m["car_glass"], m["car_frames"], m["car_stripes"], pose)
    objs = {k.name: k.build() for k in m.values()}
    check(objs)
    counts = ", ".join(f"{name[13:]} {len(o.data.polygons):,}" for name, o in objs.items())
    pieces = {name: parts(o) for name, o in objs.items()}
    trial = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else None  # a folder to try it in
    if trial:
        Path(trial).mkdir(parents=True, exist_ok=True)
    tris = export([o for group in pieces.values() for o in group], Path(trial) / GLB.name if trial else GLB)
    print(f"[sfo_airtrain] {tris:,} triangles, {counts}; in parts: "
          + ", ".join(f"{name[13:]} {len(group)}" for name, group in pieces.items() if len(group) > 1), flush=True)
    if trial:
        return
    s0, s1 = model_range("south", plan["s0"], plan["s1"], stub_alias())  # southbound reuses the stub's mirrored s
    MODELS_D.write_text(json.dumps({"url": "sf/open_air/sfo_airtrain.glb", "kind": "above_ground", "route": "red",
                                    "name": "SFO AirTrain", "s0": s0, "s1": s1}, indent=1) + "\n")


if __name__ == "__main__":
    main()
