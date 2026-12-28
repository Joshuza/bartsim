"""Couplers, the fittings on a plain car end, and the roof fittings of the Fleet of the
Future cars.

Imported by blender/build_fotf_car.py and build_fotf_e_car.py; nothing here runs on its own.
Blender frame: x = the car's left, y = toward the rear, z = up, origin on the track
centreline at top of rail. Source tags as in the header of build_fotf_car.py.

What the photos show (docs/car-coverage.md lists them)
  - Coupler: a grey cast head with two round mouths side by side (one with a guide cone in
    it, so a car turned round still mates), on a shank, with the orange electric coupler
    box under it carrying a grey plate and two yellow warning triangles. Front views:
    commons_109969477, commons_185834212, commons_63270197.
  - X and Y: every end of a BART car has a name, painted as the small raised letter after the car
    number on that end's flanks ("Y end = cab end for A and C cars; X end is the opposite end",
    bartchives.com/car-plates.html, read 2026-12-16). The new cars keep it: a D car is Y at its cab
    (3021, commons_80644044) and X at its plain end (3246, commons_170902329); an E car has one of each.
    On an E car the Y end has the large roof number and two grey boxes under the roof's corners; the
    X end has the roof fin (4658 Y beside 4262 X, commons_186689883). Cars stand in a train either way
    round: of nine joints on our photos four are X to Y, three Y to Y and two X to X.
  - Plain end: no photo shows an end face square-on. The photos that look into the gap
    (commons_194890618, commons_195819378, commons_67038550, commons_186689883) show a flat blue end
    wall meeting the side at an almost sharp corner; four pale paddles on each edge reaching into
    the 0.38 m gap, those of one car between those of the next (they keep people from stepping into
    the gap); two round lamps one above the other, 0.33 m in from the edge; and the black rubber
    passage between the cars, with a rubber tube along its top. The end door is INVENTED.
  - Roof: commons_186689883, commons_184118505 and commons_150154461 show a smooth roof of
    long sheets (the joints are in fotf_paint.roof_texture) between the two white fairings
    (fotf_side.py), the car number painted large near the Y end, small fins on the centreline
    and two low aerials on a D car. No other equipment stands above it: the air conditioning is inside the roof line.
  - Car numbers: cream digits on each flank near each end (behind the nose on a D car) and
    large black digits across the roof near the Y end, upright and bold, with the end's small
    raised X or Y after them on the flanks. They are panels the simulator redraws per car
    (sim/src/carNumbers.js). Real ranges: D cars 3001 to 3310, E cars 4001 to 4819 (Wikipedia,
    "Bay Area Rapid Transit rolling stock", infobox, read 2026-12-05).
"""
from __future__ import annotations

import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix

from fotf_layout import END_CORNER_SEG, END_GLASS_IN, FLOOR_Z, ROOF_Z, SHELL, half_width, roof_z
from fotf_paint import CAB_NUMBER_AT, CREAM, END_NUMBER_AT, NUMBER_H, NUMBER_W, number_picture, rgb
from fotf_parts import (WORK, Car, add_box, add_cyl, boolean_cut, end_door_window, frame, mirror_x, principled, prism, rect, rounded,
                        write_image)

COUPLER_Z = 0.475  # [PHOTO] height of the coupler's centre
# The gap paddles [PHOTO] commons_194890618: heights at a wall's left and right edge, seen facing it.
PADDLE_SEG = 8  # points round a gap paddle's section
PADDLE_Z, PADDLE_REACH = {"right": (0.95, 1.36, 1.76, 2.15), "left": (1.13, 1.54, 1.95, 2.34)}, 0.15
GANGWAY_X, GANGWAY_REACH = 0.98, 0.188  # [PHOTO] commons_186689883: the rubber passage's half width; just short of the next car's
END_LAMP_IN, END_LAMP_Z = 0.33, (1.45, 1.62)  # the two round fittings: in from the edge, heights
ROOF_NUMBER_SCALE, ROOF_NUMBER_SHARE = 4.5, 0.784  # the roof's number against a flank's; how much of the picture's width it shows
DEFAULT_NUMBER = {"d": "3021", "e": "4760"}  # real cars, on the photos


# ---------------------------------------------------------------- couplers

def build_couplers(car: Car, front_face_y: float, rear_face_y: float) -> None:
    """Front and rear couplers, each with its face at the given y. Sizes are read off the
    front photos against the 3.20 m nose; the guide cone sits on opposite sides at the two
    ends, so two cars mate whichever way round they are."""
    slots = ["steel", "underframe", "orange", "warning_yellow", "black_trim"]
    for name, y_face, back in (("coupler_front", front_face_y, 1), ("coupler_rear", rear_face_y, -1)):
        def y(d: float) -> float:
            return y_face + back * d

        bm = bmesh.new()
        head = rounded(rect(-0.24, 0.24, 0.29, 0.61), 0.05)  # [PHOTO] head-on, solved
        prism(bm, head, "XZ", *sorted((y(0.0), y(0.26))), 0)
        add_cyl(bm, (0.0, y(0.58), COUPLER_Z), 0.08, 0.64, "Y", 0, 12)  # shank into the draft gear
        add_box(bm, (-0.08, min(y(0.08), y(0.25)), 0.25), (0.08, max(y(0.08), y(0.25)), 0.30), 1)  # bracket
        add_box(bm, (-0.20, min(y(0.02), y(0.30)), 0.126), (0.20, max(y(0.02), y(0.30)), 0.27), 2)  # electric head
        for d in np.linspace(0.03, 0.23, 6):  # the ribs across the head's top
            add_box(bm, (-0.20, min(y(d), y(d + 0.016)), 0.605), (0.20, max(y(d), y(d + 0.016)), 0.625), 0)
        add_box(bm, (0.235, min(y(0.05), y(0.20)), 0.42), (0.285, max(y(0.05), y(0.20)), 0.52), 0)  # the side latch
        add_box(bm, (-0.19, min(y(0.012), y(0.02)), 0.250), (0.19, max(y(0.012), y(0.02)), 0.262), 4)  # the electric head's lip
        for x in (-0.09, 0.09):  # its two contact covers
            add_cyl(bm, (x, y(0.012), 0.16), 0.024, 0.016, "Y", 4, 12)
        add_box(bm, (-0.05, min(y(0.015), y(0.02)), 0.19), (0.05, max(y(0.015), y(0.02)), 0.25), 1)  # its plate
        for x in (-0.13, 0.13):  # warning triangles
            prism(bm, [(x - 0.03, 0.19), (x + 0.03, 0.19), (x, 0.245)], "XZ", *sorted((y(0.017), y(0.02))), 3)
        coupler = car.add(name, bm, slots, smooth=35)

        cut = bmesh.new()  # the two mouths in the face
        for x, r in ((-0.10, 0.085), (0.10, 0.085)):
            add_cyl(cut, (x, y(0.0), COUPLER_Z - 0.01), r, 0.16, "Y", 4, 20)
        cutter = car.add(f"{name}_mouths", cut, slots)
        boolean_cut(coupler, cutter)
        bpy.data.objects.remove(cutter, do_unlink=True)

        bm = bmesh.new()  # the guide cone inside one mouth, its tip just behind the face
        tip, base = y(0.006), y(0.08)
        flip = Matrix.Rotation(math.pi, 4, "X") if back < 0 else None  # axis "Y" puts the tip toward -y
        add_cyl(bm, (-0.10 * back, (tip + base) / 2, COUPLER_Z - 0.01), 0.055, abs(base - tip), "Y", 0, 16, 0.012, flip)
        car.add(f"{name}_cone", bm, ["steel"], coupler)


# ---------------------------------------------------------------- a plain car end

def add_paddles(bm: bmesh.types.BMesh, y_wall: float, facing: int) -> None:
    """The pale bars that keep people out of the gap: thick at the root, thin at the tip. For someone
    who faces the wall, the left edge has the upper set and the right edge the lower one, so that any
    end fits any other end [PHOTO] commons_195819378, commons_194890618, commons_196167231."""
    # (out from the wall, half height) along a bar, its section an ellipse 26 mm wide: a square section showed its
    # edges at 1 m. The tip closes in a short dome.
    stations = ((0.0, 0.020), (0.045, 0.018), (0.08, 0.012), (PADDLE_REACH - 0.008, 0.011), (PADDLE_REACH - 0.002, 0.008))
    turns = [2 * math.pi * k / PADDLE_SEG for k in range(PADDLE_SEG)]
    for side in (1, -1):
        for z in PADDLE_Z["left" if side == facing else "right"]:
            x = side * (half_width(z) - 0.035)
            rings = [[bm.verts.new((x + 0.013 * (hz / 0.011 if d > PADDLE_REACH - 0.005 else 1) * math.cos(a), y_wall + facing * d,
                                    z + hz * math.sin(a))) for a in turns] for d, hz in stations]
            tip = bm.verts.new((x, y_wall + facing * PADDLE_REACH, z))
            faces = [bm.faces.new(rings[0])]
            for a, b in zip(rings[:-1], rings[1:]):
                faces += [bm.faces.new((a[i - 1], a[i], b[i], b[i - 1])) for i in range(PADDLE_SEG)]
            faces += [bm.faces.new((rings[-1][i - 1], rings[-1][i], tip)) for i in range(PADDLE_SEG)]
            for f in faces:
                f.material_index = 3  # paddle
            bmesh.ops.recalc_face_normals(bm, faces=faces)


def add_end_lamps(bm: bmesh.types.BMesh, y_wall: float, facing: int) -> None:
    """Two round lamps one above the other at each edge: a black rim, a black face inside it and rings
    of small LEDs. Between two cars they are dark [PHOTO] commons_195819378; on commons_67038550
    the upper one burns red, as at the end of a train."""
    for side in (1, -1):
        for z in END_LAMP_Z:
            x = side * (half_width(z) - END_LAMP_IN)
            add_cyl(bm, (x, y_wall + facing * 0.014, z), 0.068, 0.028, "Y", 1, 32)  # 20 sides showed at 1 m
            for ring, (count, r) in enumerate(((1, 0.0), (6, 0.018), (12, 0.037))):
                for i in range(count):
                    a = 2 * math.pi * (i + ring / 2) / count
                    at = (x + r * math.cos(a), y_wall + facing * 0.029, z + r * math.sin(a))
                    add_cyl(bm, at, 0.0038, 0.004, "Y", 0, 6)


def add_roof_corners(bm: bmesh.types.BMesh, y_wall: float, facing: int, letter: str) -> None:
    """Both ends: a pale angle plate under the roof's edge [PHOTO] commons_195819378. The Y end only: a
    grey box on a plate beside it [PHOTO] commons_194890618 (4760 Y), commons_186689883 (4658 Y); the X
    ends on commons_195819378 (4447) and commons_154179477 (4502) have none. What it is was not found."""
    def span(d0: float, d1: float) -> tuple[float, float]:
        return tuple(sorted((y_wall + facing * d0, y_wall + facing * d1)))

    for side in (1, -1):
        y0, y1 = span(0.0, 0.05)
        add_box(bm, (side * 1.24 - 0.045, y0, 3.035), (side * 1.24 + 0.045, y1, 3.06), 0)
        if letter == "Y":
            prism(bm, rounded(rect(side * 1.12 - 0.065, side * 1.12 + 0.065, 2.86, 3.04), 0.012, 2), "XZ", *span(0.0, 0.012), 1)
            prism(bm, rounded(rect(side * 1.12 - 0.05, side * 1.12 + 0.05, 2.875, 3.025), 0.03, 3), "XZ", *span(0.012, 0.075), 2)


def add_gangway(bm: bmesh.types.BMesh, y_wall: float, facing: int) -> None:
    """The black rubber walls of the passage between two cars, folded to half the gap, and the rubber
    tube that closes it at roof height with its open ends showing [PHOTO] commons_186689883 from above,
    commons_154179477 from the side on a car that stands alone."""
    folds = [(GANGWAY_X - 0.10, 0.0), (GANGWAY_X, 0.0), (GANGWAY_X + 0.04, 0.045), (GANGWAY_X, 0.09),
             (GANGWAY_X + 0.04, 0.135), (GANGWAY_X, GANGWAY_REACH), (GANGWAY_X - 0.10, GANGWAY_REACH)]
    for _ in range(2):  # every corner rounded by Chaikin's corner cutting, all the way round: square edges read as boxy posts
        folds = [p for a, b in zip(folds, folds[1:] + folds[:1]) for p in
                 ((0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]), (0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]))]
    for side in (1, -1):
        outline = [(side * x, y_wall + facing * d) for x, d in folds]
        prism(bm, outline if side * facing > 0 else outline[::-1], "XY", 0.92, 2.97, 1)
    centre, radius, half = (y_wall + facing * 0.095, 3.035), 0.086, GANGWAY_X + 0.10
    segments = 14
    rings = [[bm.verts.new((x, centre[0] + r * math.cos(a), centre[1] + r * math.sin(a)))
              for a in (2 * math.pi * i / segments for i in range(segments))]
             for x, r in ((half - 0.25, radius - 0.012), (half, radius - 0.012), (half, radius),
                          (-half, radius), (-half, radius - 0.012), (-half + 0.25, radius - 0.012))]
    faces = [bm.faces.new(rings[0]), bm.faces.new(rings[-1])]
    for a, b in zip(rings[:-1], rings[1:]):
        faces += [bm.faces.new((a[i - 1], a[i], b[i], b[i - 1])) for i in range(segments)]
    for f in faces:
        f.material_index = 1
    bmesh.ops.recalc_face_normals(bm, faces=faces)


def build_plain_end(car: Car, y_wall: float, facing: int, letter: str) -> None:
    """Fittings on an end wall at y_wall; facing +1 = the wall faces the rear; letter = "X" or "Y", the
    end's name in the car number."""
    def span(d0: float, d1: float) -> tuple[float, float]:
        return tuple(sorted((y_wall + facing * d0, y_wall + facing * d1)))

    tag = "rear" if facing > 0 else "front"
    # The door's outer face, its two leaves round the windows that go through the end wall. What it looks like
    # outside is INVENTED: it stands inside the rubber walls, which hide it. The glass is in the leaves, where the saloon's
    # end stands (the builds put it SHELL + 0.02 inside the wall; fotf_end_doors.sliding_leaves, END_GLASS_IN), one face
    # each, toward the outside; the sim draws it from the saloon too (sim/src/saloonGlass.js).
    bm = bmesh.new()
    glass_y = y_wall - facing * (SHELL + 0.02 + END_GLASS_IN)
    for side in (1, -1):
        frame(bm, mirror_x(rounded(rect(0.008, 0.46, FLOOR_Z, 2.77), 0.01, END_CORNER_SEG), side), end_door_window(side, 0.0), "XZ",
              *span(0.0, 0.02), 0)
        pane = bm.faces.new([bm.verts.new((x, glass_y, z)) for x, z in end_door_window(side, 0.004)])
        pane.material_index = 1
        pane.normal_update()
        if pane.normal.y * facing < 0:
            pane.normal_flip()
    car.add(f"end_door_{tag}", bm, ["steel", "glass_side"])

    bm = bmesh.new()
    add_paddles(bm, y_wall, facing)
    add_end_lamps(bm, y_wall, facing)
    add_roof_corners(bm, y_wall, facing, letter)
    add_gangway(bm, y_wall, facing)
    for side in (1, -1):  # cables sagging from the wall to the middle of the gap [PHOTO] commons_194890618, at its foot
        sag = [(y_wall, 0.90), (y_wall + facing * 0.07, 0.72), (y_wall + facing * 0.17, 0.66)]
        for (ya, za), (yb, zb) in zip(sag[:-1], sag[1:]):
            turn = Matrix.Rotation(math.atan2(zb - za, yb - ya), 4, "X")
            add_cyl(bm, (side * 0.78, (ya + yb) / 2, (za + zb) / 2), 0.028, math.dist((ya, za), (yb, zb)), "Y", 1, 12, None, turn)  # 6 sides read as square bars
    car.add(f"end_fittings_{tag}", bm, ["recess", "rubber", "anticlimber", "paddle"], smooth=40)


# ---------------------------------------------------------------- roof

def build_roof_fittings(car: Car, fins: tuple[float, ...], antennas_y: float | None = None) -> None:
    """Small fins on the centreline with their front points at the given y: one close to the X end of
    every car [PHOTO] commons_186689883 (4262), commons_133850500 (3184, 4001), and one behind the cab
    of a D car [PHOTO] commons_184118505. A D car also has a pair of low aerials near its X end
    [PHOTO] commons_133850500, commons_170902329 (3246); their exact shape cannot be seen, a GUESS."""
    bm = bmesh.new()
    for y in fins:
        prism(bm, [(y, ROOF_Z - 0.01), (y + 0.32, ROOF_Z - 0.01), (y + 0.16, ROOF_Z + 0.12),
                   (y + 0.09, ROOF_Z + 0.12)], "YZ", -0.028, 0.028, 0)
    if antennas_y is not None:
        for x in (-0.32, 0.32):
            z = roof_z(x)
            add_box(bm, (x - 0.11, antennas_y - 0.15, z - 0.01), (x + 0.11, antennas_y + 0.15, z + 0.02), 1)
            prism(bm, rounded([(x - 0.08, z + 0.02), (x + 0.08, z + 0.02), (x + 0.08, z + 0.09), (x - 0.08, z + 0.09)], 0.025, 2),
                  "XZ", antennas_y - 0.12, antennas_y + 0.12, 0)
    car.add("roof_fittings", bm, ["paint_white", "steel"])


# ---------------------------------------------------------------- car numbers

def number_material(name: str, image: bpy.types.Image) -> bpy.types.Material:
    """The digits' picture with its alpha cut at one half (glTF alphaMode MASK), so the paint
    shows round them and no sorting is needed."""
    mat = bpy.data.materials.new(f"fotf_{name}")
    bsdf = principled(mat)
    bsdf.inputs["Roughness"].default_value = 0.45
    nt = mat.node_tree
    tex, cut = nt.nodes.new("ShaderNodeTexImage"), nt.nodes.new("ShaderNodeMath")
    tex.image = image
    cut.operation = "GREATER_THAN"
    cut.inputs[1].default_value = 0.5
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], cut.inputs[0])
    nt.links.new(cut.outputs["Value"], bsdf.inputs["Alpha"])
    mat.use_backface_culling = True
    return mat


def build_number_panels(car: Car, cab: bool, body_y0: float, body_len: float, roof_places: tuple[tuple[float, int], ...]) -> None:
    """The car number as panels the simulator can redraw for each car: "car_number_panels",
    one quad on each flank at each end, where the photos show the digits (behind the nose on
    a D car, fotf_paint.CAB_NUMBER_AT; near the corner at a plain end, END_NUMBER_AT), and
    "roof_number_panel", quads across the roof, one at each (y, toward) in roof_places, its tops toward the front end
    (toward 1) or the rear (toward -1) [PHOTO] commons_133850500: a number at each end, its tops to that end. The front end is the Y end, the rear one the X end. Every quad has u 0..1 to the right
    of a viewer facing it and v up (on the roof, up is toward the front end). The flanks' picture has
    the number twice, with X in its lower half and with Y in its upper half. The default pictures are
    drawn (fotf_paint)."""
    tag = "d" if cab else "e"
    (cream, alpha), (cream_x, alpha_x) = (number_picture(DEFAULT_NUMBER[tag], letter, CREAM) for letter in "YX")
    cream, alpha = np.vstack((cream, cream_x)), np.vstack((alpha, alpha_x))  # the top row first
    black, roof_alpha = number_picture(DEFAULT_NUMBER[tag], "", rgb(20, 20, 20))
    side_img = write_image(cream, WORK / "tex" / f"car_number_{tag}.png", alpha=alpha)
    roof_img = write_image(black, WORK / "tex" / f"roof_number_{tag}.png", alpha=roof_alpha)
    car.mats["car_number"], car.mats["roof_number"] = number_material("car_number", side_img), number_material("roof_number", roof_img)
    front = CAB_NUMBER_AT if cab else END_NUMBER_AT
    places = [(body_y0 + front[0], front[1]), (body_y0 + body_len - END_NUMBER_AT[0] - NUMBER_W, END_NUMBER_AT[1])]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()
    for (y_lo, z0), v0 in zip(places, (0.5, 0.0)):  # Y, then X
        y_hi = y_lo + NUMBER_W
        zs = np.linspace(z0, z0 + NUMBER_H, 4)  # the side is curved here
        for side in (1, -1):
            rows = [[bm.verts.new((side * (half_width(z) + 0.004), y, z)) for y in (y_lo, y_hi)] for z in zs]
            for (a, b), (c, d) in zip(rows[:-1], rows[1:]):
                face = bm.faces.new((a, b, d, c))
                face.normal_update()
                if face.normal.x * side < 0:
                    face.normal_flip()
                for loop in face.loops:
                    y, z = loop.vert.co.y, loop.vert.co.z
                    loop[uv].uv = ((y - y_lo) / NUMBER_W if side > 0 else (y_hi - y) / NUMBER_W, v0 + (z - z0) / NUMBER_H / 2)
    car.add("car_number_panels", bm, ["car_number"])

    # [PHOTO] commons_186689883, commons_150154433: digits about 0.6 m tall that span two thirds of the
    # car's width, in its middle. The picture has room for a letter after the digits; the panel leaves
    # that empty part out (it shows u = 0 to ROOF_NUMBER_SHARE), so that the digits sit in the middle.
    rw, rh = NUMBER_W * ROOF_NUMBER_SCALE * ROOF_NUMBER_SHARE, NUMBER_H * ROOF_NUMBER_SCALE
    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()
    xs = np.linspace(rw / 2, -rw / 2, 9)
    for roof_y, toward in roof_places:  # u runs toward -x read from above with the front at the top, toward +x the other way
        rows = [[bm.verts.new((float(x), roof_y + dy, roof_z(float(x)) + 0.006)) for x in xs] for dy in (rh / 2, -rh / 2)]
        for i in range(len(xs) - 1):
            face = bm.faces.new((rows[0][i], rows[0][i + 1], rows[1][i + 1], rows[1][i]))
            face.normal_update()
            if face.normal.z < 0:
                face.normal_flip()
            for loop in face.loops:
                x, y = loop.vert.co.x, loop.vert.co.y
                loop[uv].uv = ((0.5 - toward * x / rw) * ROOF_NUMBER_SHARE, 0.5 + toward * (roof_y - y) / rh)
    car.add("roof_number_panel", bm, ["roof_number"])
