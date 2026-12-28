"""The passenger saloon of BART's legacy A, B and C cars as they were from about 2018 to 2023, vinyl seats and hard floors.

Imported by build_legacy_car.py; nothing here runs on its own. Its parts:
  legacy_saloon_plan.py    where everything stands, with the sources and dates
  legacy_saloon_parts.py   the double seat, and where each colour and picture is
  legacy_lay_signs.py      lays the printed signs flat on the walls
  legacy_saloon_signs.py   the pictures: vinyl, floor, printed signs, posters
  legacy_saloon_walls.py   windows, door posts, boards, lamps, rails and the two ends
It is put together as the current train's saloon is (fotf_saloon.py): a "saloon" node with one body whose light is baked in
Cycles from the ceiling lamps, and seats, poles and straps that are each one mesh used many times.
"""
from __future__ import annotations

import math
from contextlib import contextmanager
from typing import Iterator

import bmesh
import bpy
import numpy as np
from mathutils import Vector

import legacy_parts  # noqa: F401  (first: it points the fotf_ files at the legacy layout)
import fotf_saloon
from fotf_parts import Car, add_box, apply_modifiers, boolean_cut, credit, linear, log, principled
from fotf_saloon_seats import instanced, mirrored_y, named_uv, turn
from legacy_lay_signs import lay_signs
from legacy_layout import FLOOR_Z, SHELL, WALL, half_width
from legacy_saloon_parts import ATLAS, SWATCHES, LegacyPainter, double_seat, follow_wall, loop_strap, strap_wrap, turned_to_aisle
from legacy_saloon_plan import CARS, CEILING, LIT, PAIR_BACK_X, RAIL_X, RAIL_Z, SEAT_AISLE, SIGNS, SLEEVE_HALF, SLOTS, Plan, passenger_places, plan, rider_places, wall
from legacy_saloon_signs import atlas_image, signs_image
from legacy_saloon_walls import build_walls, cutters, door_flash, end_wall
from legacy_slivers import even_strips, light_slivers

UNBAKED_LIGHT = 0.45  # a car built with --no-bake glows evenly instead, so that it can be seen in a tunnel
AISLE = 0.40  # half width of the strip of floor people walk on
COLOUR_SAMPLES = 32  # so that the floor's flecks blend within a pixel of the baked light
SEAT_PX = 512  # at the current train's 256 the vinyl's fine flecks ran together into blotches
STRAP_GAP, STRAP_GAP_DOOR = 0.62, 0.34
PHOTOS = [
    ("legacy_a/commons_49273470_BART_A_car_interior_with_composite_floor.jpg", "saloon: plan, seats, lamps, rails, door posts, floor"),
    ("legacy_a/flickr_51443900896_Interior_of_BART_train.jpg", "saloon: yellow priority seats, boards, bicycle space"),
    ("legacy_a/commons_55080505_BART_train_1_2017_01_16.jpg", "saloon: end wall, seat backs"),
    ("legacy_a/commons_110847682_Interior_of_a_BART_train_2017_05_19.jpg", "saloon: vinyl, wall panel, small plates"),
]


def add_saloon_materials(car: Car) -> None:
    """The current saloon's materials with this saloon's two pictures in them."""
    fotf_saloon.atlas_image, fotf_saloon.signs_image = atlas_image, signs_image
    fotf_saloon.add_saloon_materials(car)
    steel = principled(car.mats["saloon_steel"])  # bright worn stainless [PHOTO] flickr_51443900896; the current car's value mirrors too darkly on these round bars
    steel.inputs["Base Color"].default_value = linear((238, 238, 236))
    lens = car.mats["door_flash"] = bpy.data.materials.new("fotf_door_flash")
    principled(lens).inputs["Base Color"].default_value = linear((150, 18, 14))
    principled(lens).inputs["Roughness"].default_value = 0.25


def build_lining(car: Car, y0: float, y1: float, doors: tuple[float, ...], windows: tuple) -> bpy.types.Object:
    """Ceiling, cove and walls swept along the car, given a thickness that reaches the shell, cut for windows and doorways."""
    pt, mid = LegacyPainter(), Vector((0.0, (y0 + y1) / 2, 2.0))
    up = [(wall(z), z) for z in (2.55, 2.20, 1.90, 1.55, 1.30, FLOOR_Z + 0.115, FLOOR_Z)]
    looks = ["ceiling"] * 4 + ["cove"] * 3 + ["wall"] * 2 + ["panel"] * 3 + ["kick"]
    line = [*CEILING, *up]
    foot, head = FLOOR_Z + 0.115, 1.90
    for s in (1, -1):
        for (xa, za), (xb, zb), look in zip(line, line[1:], looks):
            if look != "panel":
                pt.quad([(s * xa, y0, za), (s * xb, y0, zb), (s * xb, y1, zb), (s * xa, y1, za)], mid, LIT, look)
                continue
            for ya in np.arange(y0, y1 - 1e-6, 1.6):  # the wall under the windows, a picture every 1.6 m
                yb = min(ya + 1.6, y1)
                start = pt.mark()
                pt.quad([(s * xa, ya, za), (s * xb, ya, zb), (s * xb, yb, zb), (s * xa, yb, za)], mid, LIT, "wall")
                for f in pt.new_faces(start):
                    pt.picture(f, "panel", [((lp.vert.co.y - ya) / 1.6, (lp.vert.co.z - foot) / (head - foot)) for lp in f.loops])
    bmesh.ops.remove_doubles(pt.bm, verts=pt.bm.verts, dist=1e-4)
    lining = named_uv(car.add("saloon_lining", pt.bm, SLOTS))
    solid = lining.modifiers.new("thickness", "SOLIDIFY")
    solid.thickness, solid.offset = WALL - SHELL - 0.004, -1.0  # outward: the faces point into the car
    apply_modifiers(lining)
    bm = bmesh.new()
    cutters(bm, doors, windows)
    tools = car.add("saloon_cutters", bm, ["saloon_lit"])
    boolean_cut(lining, tools)
    bpy.data.objects.remove(tools, do_unlink=True)
    bm = bmesh.new()
    bm.from_mesh(lining.data)
    uv = bm.loops.layers.uv.verify()
    outer = [f for f in bm.faces if abs(f.normal.y) < 0.9 and f.normal.dot(f.calc_center_median() - Vector((0.0, f.calc_center_median().y, 2.0))) > 0.05]
    bmesh.ops.delete(bm, geom=outer, context="FACES")
    r, c = divmod(list(SWATCHES).index("aluminium"), ATLAS // 32)
    for f in bm.faces:  # the cut faces came without colour
        if all(lp[uv].uv.length < 1e-6 for lp in f.loops):
            f.material_index = LIT
            for lp in f.loops:
                lp[uv].uv = ((c + 0.5) * 32 / ATLAS, 1 - (r + 0.5) * 32 / ATLAS)
    bm.to_mesh(lining.data)
    bm.free()
    return lining


def build_floor(pt: LegacyPainter, y0: float, y1: float, middle: float) -> None:
    """Speckled sheet, and the pale marker across the aisle at mid-car."""
    edge, z = wall(FLOOR_Z) + 0.01, FLOOR_Z + 0.002
    strips = ((-edge, -AISLE, "floor"), (-AISLE, AISLE, "floor_aisle"), (AISLE, edge, "floor"))
    for ya in np.arange(y0, y1 - 1e-6, 1.0):
        yb = min(ya + 1.0, y1)
        for xa, xb, box in strips:
            face = pt.quad([(xa, ya, z), (xb, ya, z), (xb, yb, z), (xa, yb, z)], Vector((0, ya, 3.0)), LIT, box=box)
            if yb - ya < 0.999:  # the last piece keeps the scale
                pt.picture(face, box, [((lp.vert.co.x - xa) / (xb - xa), lp.vert.co.y - ya) for lp in face.loops])
    half, deep = 0.60, 0.28  # it runs on under the seats, whose side panels end above the floor
    band = pt.quad([(-half, middle - deep, z + 0.002), (half, middle - deep, z + 0.002), (half, middle + deep, z + 0.002), (-half, middle + deep, z + 0.002)],
                   Vector((0, middle, 3.0)), LIT, box="marker")
    pt.picture(band, "marker", [((lp.vert.co.y - middle + deep) / (2 * deep), (lp.vert.co.x + half) / (2 * half)) for lp in band.loops])


def build_seats(car: Car, parent: bpy.types.Object, places: Plan, light) -> None:
    """Rows, sideways pairs and the poles on the rows; the list of seats goes on the saloon node for the game."""
    pt = LegacyPainter()
    double_seat(pt, "sage", LIT)
    follow_wall(pt)
    row = named_uv(car.add("seats_row", pt.bm, ["saloon_lit"], parent, smooth=40))
    pt = LegacyPainter()
    double_seat(pt, "yellow", LIT)
    turned_to_aisle(pt, PAIR_BACK_X)
    follow_wall(pt)
    pair = named_uv(car.add("seats_wall_yellow", pt.bm, ["saloon_lit"], parent, smooth=40))
    if light:
        row.location = (0.0, next(r.back for r in places.rows if r.facing > 0 and r.side > 0), FLOOR_Z)
        pair.location = (0.0, next(y for y, s in places.pairs if s > 0), FLOOR_Z)
        light([row, pair])
    pt = LegacyPainter()  # the pole beside a row's aisle corner: a small kink over the seat, an elbow at the rail [PHOTO] flickr_51443900896
    x, top = SEAT_AISLE - 0.052, RAIL_Z - FLOOR_Z
    out = x + 0.022
    pt.tube([(x, 0.0, 0.62), (x, 0.0, 1.08), (out, 0.0, 1.15), (out, 0.0, top), (RAIL_X, 0.0, top)], 0.0165, 0, segments=12, bend=0.06, steps=4)
    pt.tube([(out, 0.0, top - 0.13), (out, 0.0, top), (RAIL_X, 0.0, top)], 0.025, 0, segments=12, bend=0.05, steps=3)
    for z in (0.66, 0.90):  # what holds it to the seat's shell
        pt.tube([(x, 0.0, z), (x + 0.03, 0.0, z)], 0.012, 0)
    pole = car.add("seat_pole", pt.bm, ["saloon_steel"], parent, smooth=50)

    for facing, mesh in ((1, row.data), (-1, mirrored_y(row.data, "seats_row_back"))):
        instanced(car, parent, mesh, f"seats_row_{'fwd' if facing > 0 else 'back'}",
                  [(0.0, r.back, FLOOR_Z, turn(r.side)) for r in places.rows if r.facing * r.side == facing])
    instanced(car, parent, pair.data, "seats_wall_yellow", [(0.0, y, FLOOR_Z, turn(s)) for y, s in places.pairs])
    instanced(car, parent, pole.data, "seat_pole", [(0.0, y, FLOOR_Z, turn(s)) for y, s in places.poles])
    parent["riders"], parent["car"] = rider_places(places), car.root.name  # the game finds the standing places by the name
    for obj in (row, pair, pole):
        bpy.data.objects.remove(obj, do_unlink=True)


def build_straps(car: Car, parent: bpy.types.Object, doors: tuple[float, ...], y0: float, y1: float) -> None:
    """Black loops on both rails in two lengths, closer together beside the doorways, none on the sleeves."""
    def near(y: float) -> float:
        return min(abs(y - c) for c in doors)
    ys, y = [], y0 + 0.6
    while y < y1 - 0.5:
        if near(y) > SLEEVE_HALF + 0.18:
            ys.append(y)
        y += STRAP_GAP_DOOR if near(y) < 2.0 else STRAP_GAP
    build_strap_wraps(car, parent, ys)
    for name, length, turns in (("strap", 0.28, 0), ("strap_long", 0.39, 1)):
        pt = LegacyPainter()
        loop_strap(pt, length, 0)
        obj = car.add(name, pt.bm, ["saloon_strap"], parent, smooth=50)
        instanced(car, parent, obj.data, name, [(s * RAIL_X, y, RAIL_Z - 0.017, (0.15, 1.2, -0.3, 0.9, 1.5)[(3 * i + (s > 0)) % 5]) for s in (1, -1) for i, y in enumerate(ys) if (i + (s > 0)) % 2 == turns])
        bpy.data.objects.remove(obj, do_unlink=True)


def build_strap_wraps(car: Car, parent: bpy.types.Object, ys: list[float]) -> None:
    pt = LegacyPainter()
    strap_wrap(pt, 0)
    obj = car.add("strap_wrap", pt.bm, ["saloon_strap"], parent, smooth=50)
    instanced(car, parent, obj.data, "strap_wrap", [(s * RAIL_X, y, RAIL_Z, 0.0) for s in (1, -1) for y in ys])
    bpy.data.objects.remove(obj, do_unlink=True)


def build_saloon(car: Car, y0: float, y1: float, doors: tuple[float, ...], windows: tuple, plain_ends: tuple[bool, bool], bake: bool = True) -> bpy.types.Object:
    """The saloon between y0 and y1, its doorways centred at `doors`. plain_ends: whether the (front, rear) ends lead to the
    next car; the other kind is the cab's wall."""
    saloon = car.empty("saloon", car.exterior)
    front, rear = y0 + 0.02, y1 - 0.02
    places, middle = plan(doors, front, rear, CARS[car.root.name][3]), sum(doors) / 2
    windows = tuple(w for w in windows if w[0] > y0)  # the C car's first is the cab's
    pt = LegacyPainter()
    end_wall(pt, front, y0 - 0.02, 1, not plain_ends[0])
    end_wall(pt, rear, y1 + 0.02, -1, False)
    build_floor(pt, y0, y1, middle)
    build_walls(pt, places, doors, windows, front, rear)
    body = named_uv(car.add("saloon_body", pt.bm, SLOTS, saloon, smooth=35))
    lining = build_lining(car, y0, y1, doors, windows)
    with bpy.context.temp_override(active_object=body, object=body, selected_objects=[body, lining], selected_editable_objects=[body, lining]):
        bpy.ops.object.join()
    log(f"{lay_signs(body, SIGNS)} signs laid flat on what is behind them")
    bm = bmesh.new()  # the plain floor under it, seen through the windows of a far car
    half = float(half_width(FLOOR_Z)) - SHELL
    add_box(bm, (-half, y0, FLOOR_Z - 0.028), (half, y1, FLOOR_Z - 0.012), 0)  # clear of the doorways' steel thresholds
    car.add("saloon_floor", bm, ["saloon_floor"], saloon)
    build_seats(car, saloon, places, (lambda objs: fotf_saloon.bake_light(objs, car.root.name, SEAT_PX, COLOUR_SAMPLES)) if bake else None)
    build_straps(car, saloon, doors, front, rear)
    for s, side in ((1, "left"), (-1, "right")):
        pt = LegacyPainter()
        door_flash(pt, s, doors)
        car.add(f"door_flash_{side}", pt.bm, ["door_flash"], saloon, smooth=60)
    check_seats(saloon, front, rear)
    if bake:
        with dark_backs(car):
            fotf_saloon.bake_light([body], car.root.name, fotf_saloon.LIGHTMAP_PX, COLOUR_SAMPLES)
        atlas = principled(car.mats["saloon_lit"]).inputs["Base Color"].links[0].from_node.image
        log(f"{light_slivers(body, atlas, fotf_saloon.LIGHTMAP_PX)} faces thinner than the light picture's pixels take their neighbour's light")
        lit = next(m for m in body.data.materials if m.name.startswith("fotf_saloon_lit"))
        light = principled(lit).inputs["Emission Color"].links[0].from_node.image
        log(f"{even_strips(body, atlas, light)} faces of blotchy thin strips take one plain light")
    else:
        glow_evenly(car.mats["saloon_lit"])
    log(f"legacy saloon: {places.seats()} seats, {len(places.spaces)} open spaces, {count(saloon)} triangles")
    return saloon


@contextmanager
def dark_backs(car: Car) -> Iterator[None]:
    """While the light is baked, lamps and posters shine only from their fronts. Cycles lights both sides of a face, and their
    backs, a few millimetres off the wall, burned a bright halo into it all round them."""
    added = []
    for name in ("saloon_glow", "saloon_glow_led", "saloon_signs"):
        nt, strength = car.mats[name].node_tree, principled(car.mats[name]).inputs["Emission Strength"]
        side, front = nt.nodes.new("ShaderNodeNewGeometry"), nt.nodes.new("ShaderNodeMath")
        front.operation = "MULTIPLY_ADD"  # strength on the front, nothing on the back
        front.inputs[1].default_value, front.inputs[2].default_value = -strength.default_value, strength.default_value
        nt.links.new(side.outputs["Backfacing"], front.inputs[0])
        nt.links.new(front.outputs[0], strength)
        added += [(nt, side), (nt, front)]
    try:
        yield
    finally:
        for nt, node in added:
            nt.nodes.remove(node)


def glow_evenly(mat: bpy.types.Material) -> None:
    bsdf = principled(mat)
    mat.node_tree.links.new(bsdf.inputs["Base Color"].links[0].from_socket, bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = UNBAKED_LIGHT


def count(saloon: bpy.types.Object) -> int:
    return sum(len(p.vertices) - 2 for o in saloon.children if o.type == "MESH" for p in o.data.polygons)


def check_seats(saloon: bpy.types.Object, y0: float, y1: float) -> None:
    """No seat or pole passes the lining or an end wall."""
    bpy.context.view_layer.update()
    back = saloon.matrix_world.inverted()
    for obj in saloon.children:
        if obj.name.startswith(("seats_", "seat_pole")):
            for v in obj.data.vertices:
                p = back @ obj.matrix_world @ v.co
                assert abs(p.x) < wall(p.z) + 0.001 and y0 - 0.001 < p.y < y1 + 0.001, f"{obj.name} is outside the lining at {tuple(round(c, 3) for c in p)}"


def sources(kind: str) -> dict:
    """What this file adds to legacy_<a|b>_car.sources.json."""
    return {"passenger_places": passenger_places(f"legacy_{kind}_car"), "saloon_photos": [credit(f, f"shape reference: {u}") for f, u in PHOTOS]}
