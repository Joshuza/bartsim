"""The seats, the poles beside them and the hanging straps of the Fleet of the Future saloon, placed after
BART's floor plan (fotf_saloon_plan.py).

Imported by fotf_saloon.py; nothing here runs on its own. Each kind of seat is built once and shared by many
children of "saloon", which the glTF export writes as one EXT_mesh_gpu_instancing node (one thing to draw).
"""
from __future__ import annotations

import math
from typing import Callable

import bmesh
import bpy
import numpy as np
from mathutils import Matrix

from fotf_layout import FLOOR_Z
from fotf_parts import Car, log
from fotf_saloon_parts import SEAT_H, SEAT_W, Painter, rounded_rect, seat, seat_pair, strap
from fotf_saloon_plan import CEILING_Z, LIT, RAIL_X, RAIL_Z, STEEL, Plan, wall

STRAP_GAP = 0.55
BAR_FROM_DOOR = 0.45  # the two bars with straps across the middle doorway [PLAN]
WALL_X = wall(FLOOR_Z + SEAT_H)
TURNED = Matrix.Rotation(math.pi / 2, 4, "Z")  # a seat that faced the rear now faces the aisle from the car's left


def named_uv(obj: bpy.types.Object) -> bpy.types.Object:
    """station_kit.lightmap_uv expects the colour UVs to be called UVMap."""
    if obj.data.uv_layers:
        obj.data.uv_layers[0].name = "UVMap"
    return obj


def instanced(car: Car, parent: bpy.types.Object, mesh: bpy.types.Mesh, name: str,
              places: list[tuple[float, float, float, float]]) -> None:
    """Children of `parent` sharing `mesh`, at (x, y, z, turn about z)."""
    for i, (x, y, z, turned) in enumerate(places):
        obj = bpy.data.objects.new(f"{name}_{i}", mesh)
        obj.parent = parent
        obj.location, obj.rotation_euler = (x, y, z), (0.0, 0.0, turned)
        car.col.objects.link(obj)


def mirrored_y(mesh: bpy.types.Mesh, name: str) -> bpy.types.Mesh:
    """A copy of mesh mirrored front to back (y -> -y), its faces turned to point out again."""
    new = mesh.copy()
    new.name = name
    new.transform(Matrix.Diagonal((1.0, -1.0, 1.0, 1.0)))
    new.flip_normals()
    return new


def turn(s: int) -> float:
    """A part built on the car's left goes to the right turned half round."""
    return 0.0 if s > 0 else math.pi


def follow_wall(pt: Painter) -> None:
    """The side folds in below the seats: what would stick through it is pushed back inside."""
    for v in pt.bm.verts:
        v.co.x = min(v.co.x, wall(FLOOR_Z + v.co.z) - 0.002)


def wall_pair(colour: str, seats: int, arm: int) -> tuple[Painter, float]:
    """Seats with their backs to the wall on the car's left, facing the aisle, the middle of them at y = 0, with an arm
    at the end beside the doorway (arm +1: the +y end) and arched brackets down the wall [PHOTO] commons_117345939,
    commons_90399746. Returns them and how far from the car's middle the foot of their backs is."""
    pt = Painter()
    middles = [(k - (seats - 1) / 2) * (SEAT_W + 0.02) for k in range(seats)]
    for x in middles:
        seat(pt, x, colour, LIT)
    end = middles[-1] + SEAT_W / 2
    pt.moulding([(0.02, SEAT_H - 0.12), (0.42, SEAT_H - 0.12), (0.42, SEAT_H - 0.075), (0.02, SEAT_H - 0.075)], "YZ", -end + 0.03, end - 0.03,
                LIT, "seat_shell", 0.01)
    for x in (-end * 0.55, end * 0.55):
        pt.moulding([(0.30, SEAT_H - 0.115), (0.30, SEAT_H - 0.14), (0.16, SEAT_H - 0.165), (0.04, SEAT_H - 0.22), (-0.03, SEAT_H - 0.31),
                     (-0.05, 0.16), (-0.12, 0.16), (-0.10, SEAT_H - 0.115)], "YZ", x - 0.025, x + 0.025, LIT, "handle", 0.0)
    if arm:
        x = arm * (end + 0.005)
        pt.tube([(x, 0.02, SEAT_H - 0.04), (x, -0.03, SEAT_H + 0.21), (x, 0.40, SEAT_H + 0.21), (x, 0.42, SEAT_H - 0.06)], 0.017, LIT, "seat_shell", bend=0.06)
    verts = list(pt.bm.verts)
    bmesh.ops.transform(pt.bm, verts=verts, matrix=Matrix.Translation((WALL_X - 0.03, 0.0, 0.0)) @ TURNED)
    # Turned to the aisle, the seat backs' 12 degree lean goes into the wall, and their tops came out through the
    # car side: move the seats off the wall until every part above the cushion is 1 cm inside the lining.
    into_wall = max(0.0, max(v.co.x - wall(FLOOR_Z + v.co.z) for v in verts if v.co.z > SEAT_H) + 0.01)
    bmesh.ops.translate(pt.bm, verts=verts, vec=(-into_wall, 0.0, 0.0))
    follow_wall(pt)
    return pt, WALL_X - 0.03 - into_wall


def rider_places(places: Plan, bench_x: float) -> list[float]:
    """Where a rider can sit, for sim/src/riders.js: x, height, z and turn of each seat's foot of the back, in the
    game's axes (z forward, so it is minus this file's y; turn 0 faces forward), all in one row of numbers."""
    out = []
    for row in places.rows:
        for k in (0.5, 1.5):  # as seat_pair places the two
            nudge = 0.05 if k < 1 else 0.0  # by the window, a little off the wall: elbows
            out += [row.side * (WALL_X - 0.05 - nudge - SEAT_W * k - 0.01 * int(k)), FLOOR_Z, -row.back, math.pi if row.facing > 0 else 0.0]
    for p in places.pairs:
        for k in range(p.seats):
            out += [p.side * bench_x, FLOOR_Z, -(p.middle + (k - (p.seats - 1) / 2) * (SEAT_W + 0.02)), -p.side * math.pi / 2]
    return [round(v, 3) for v in out]


def seat_templates(car: Car, parent: bpy.types.Object, places: Plan) -> tuple[dict, float]:
    """One of each kind of seat on the car's left: the row across the car, and (colour, how many) against the wall."""
    pt = Painter()
    seat_pair(pt, "seat_blue", WALL_X, LIT)
    follow_wall(pt)
    out = {"row": named_uv(car.add("seats_row", pt.bm, ["saloon_lit"], parent, smooth=40))}
    bench_x = 0.0
    for colour, seats in sorted({(p.colour, p.seats) for p in places.pairs}):
        # on the car's left the doorway is toward the rear of the lime seats and toward the front of the blue ones
        pt, bench_x = wall_pair(colour, seats, 1 if colour == "seat_lime" else -1)
        out[colour, seats] = named_uv(car.add(f"seats_wall_{colour}_{seats}", pt.bm, ["saloon_lit"], parent, smooth=40))
    return out, bench_x


def build_seats(car: Car, parent: bpy.types.Object, places: Plan, light: Callable | None) -> None:
    """All seats and the poles on the rows. With `light` (fotf_saloon.bake_light), each template is lit where a real one
    stands before it is copied."""
    templates, bench_x = seat_templates(car, parent, places)
    if light:
        where = {"row": next(r.back for r in places.rows if r.facing > 0 and r.side > 0)}
        where.update({(p.colour, p.seats): p.middle for p in places.pairs if p.side > 0})
        for key, obj in templates.items():
            obj.location = (0.0, where[key], FLOOR_Z)
        light(list(templates.values()))
    pt = Painter()  # the pole from a seat back's aisle corner up to the rail
    pt.tube([(0.60, 0.0, 1.00), (0.60, 0.0, 1.60), (RAIL_X, 0.0, RAIL_Z - FLOOR_Z)], 0.0165, 0, bend=0.12)
    pt.tube([(0.60, 0.0, 0.985), (0.60, 0.0, 1.15)], 0.024, 0)  # the sleeve on the seat's handle [PHOTO] commons_67038466
    pole = car.add("seat_pole", pt.bm, ["saloon_steel"], parent, smooth=50)

    row = templates["row"].data
    for facing, mesh in ((1, row), (-1, mirrored_y(row, "seats_row_back"))):
        instanced(car, parent, mesh, f"seats_row_{'fwd' if facing > 0 else 'back'}",
                  [(0.0, r.back, FLOOR_Z, turn(r.side)) for r in places.rows if r.facing * r.side == facing])
    for key, obj in templates.items():
        if key != "row":
            instanced(car, parent, obj.data, obj.name, [(0.0, p.middle, FLOOR_Z, turn(p.side)) for p in places.pairs if (p.colour, p.seats) == key])
    instanced(car, parent, pole.data, "seat_pole", [(0.0, y, FLOOR_Z, turn(s)) for y, s in places.poles])
    parent["riders"] = rider_places(places, bench_x)
    for obj in [*templates.values(), pole]:  # the templates themselves are not part of the car
        bpy.data.objects.remove(obj, do_unlink=True)


def check_seats(parent: bpy.types.Object, y0: float, y1: float) -> None:
    """Every seat and seat pole stays inside the lining (bench backs came out
    through the car side): no vertex past wall(z) to either side, or past the end walls."""
    bpy.context.view_layer.update()  # the copies were only just placed: refresh their matrix_world
    to_saloon = parent.matrix_world.inverted()
    worst = {}
    for obj in parent.children:
        if not obj.name.startswith(("seats_", "seat_pole")):
            continue
        m = to_saloon @ obj.matrix_world
        for v in obj.data.vertices:
            p = m @ v.co
            over = max(abs(p.x) - wall(p.z), y0 - p.y, p.y - y1)
            if over > worst.get(obj.name, (0.001, None))[0]:
                worst[obj.name] = (over, tuple(round(c, 3) for c in p))
    for name, (over, p) in sorted(worst.items()):
        log(f"seat check: {name} is {over * 1000:.0f} mm outside the lining at {p}")
    assert not worst, f"{len(worst)} seat objects poke out of the car (see the seat check lines above)"


def build_front_poles(pt: Painter, places: Plan) -> None:
    """The pole in front of the seats against the wall, at their end away from the doorway, from a bracket on their frame
    up to the rail [PHOTO] commons_90399746, commons_117345939."""
    for p in places.pairs:
        x, y, foot = p.side * 0.93, p.middle - p.to_door * (0.22 * p.seats - 0.02), FLOOR_Z + SEAT_H - 0.13
        pt.tube([(x, y, foot), (x, y, FLOOR_Z + 1.55), (p.side * RAIL_X, y, RAIL_Z)], 0.0165, STEEL, bend=0.12)
        pt.moulding(rounded_rect(*sorted((x - p.side * 0.028, x + p.side * 0.12)), foot - 0.01, foot + 0.05, 0.01, 1), "XZ",
                    y - 0.028, y + 0.028, LIT, "handle", 0.0)


def build_rails(pt: Painter, y0: float, y1: float, door: float) -> None:
    """The two overhead rails, turned up into the ceiling at their ends, on drop hangers with a flange; the two bars
    across the car at the middle door, held by cast sleeves; CCTV domes. [PHOTO] commons_63270219, commons_90399746"""
    def flange(x: float, y: float) -> None:
        start = pt.mark()
        bmesh.ops.create_cone(pt.bm, cap_ends=True, segments=10, radius1=0.034, radius2=0.034, depth=0.012,
                              matrix=Matrix.Translation((x, y, CEILING_Z - 0.006)))
        pt.paint(start, "handle", LIT)
    for s in (1, -1):
        x = s * RAIL_X
        pt.tube([(x, y0 + 0.3, CEILING_Z), (x, y0 + 0.3, RAIL_Z), (x, y1 - 0.3, RAIL_Z), (x, y1 - 0.3, CEILING_Z)], 0.0165, STEEL)
        for y in np.arange(y0 + 0.9, y1 - 0.4, 1.6):
            pt.tube([(x, y, RAIL_Z), (x, y, CEILING_Z)], 0.013, LIT, "handle", segments=6)
            flange(x, y)
    for y in (door - BAR_FROM_DOOR, door + BAR_FROM_DOOR):
        pt.tube([(-RAIL_X, y, RAIL_Z), (RAIL_X, y, RAIL_Z)], 0.0165, STEEL)
        for s in (1, -1):  # the sleeve where the bar meets the rail
            pt.tube([(s * (RAIL_X - 0.07), y, RAIL_Z), (s * (RAIL_X + 0.024), y, RAIL_Z)], 0.025, LIT, "handle")
    for y in (y0 + 1.2, door + 2.6, y1 - 1.2):  # a white housing with a dark lens [PHOTO] commons_117345939
        for z, depth, r, r2, colour in ((CEILING_Z - 0.02, 0.04, 0.045, 0.06, "wall"), (CEILING_Z - 0.047, 0.02, 0.016, 0.03, "screen")):
            start = pt.mark()
            bmesh.ops.create_cone(pt.bm, cap_ends=True, segments=12, radius1=r, radius2=r2, depth=depth, matrix=Matrix.Translation((0.0, y, z)))
            pt.paint(start, colour, LIT)


def build_straps(car: Car, parent: bpy.types.Object, y0: float, y1: float, door: float) -> None:
    """Straps along both rails, and five on each bar at the middle door: two pairs and one between [PLAN]."""
    pt = Painter()
    strap(pt, 0)
    obj = car.add("strap", pt.bm, ["saloon_strap"], parent, smooth=50)
    bars = (door - BAR_FROM_DOOR, door + BAR_FROM_DOOR)
    places = [(s * RAIL_X, float(y), RAIL_Z - 0.017, 0.0) for s in (1, -1) for y in np.arange(y0 + 0.5, y1 - 0.4, STRAP_GAP)
              if all(abs(y - bar) >= 0.06 for bar in bars)]
    places += [(x, bar, RAIL_Z - 0.017, math.pi / 2) for bar in bars for x in (-0.27, -0.21, 0.0, 0.21, 0.27)]
    instanced(car, parent, obj.data, "strap", places)
    bpy.data.objects.remove(obj, do_unlink=True)
