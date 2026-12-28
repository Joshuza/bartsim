"""The operator's cab of a legacy C car: a narrow room at the right of the front, walled off from the passage beside it.

build_legacy_car.py is to call build_cab(car, bake) for the C car. To look at the cab alone:
  /Applications/Blender.app/Contents/MacOS/Blender -b --python blender/legacy_c_cab.py -- --out data/legacy/trial_c_cab [--no-bake]

The console, handset, radio, seat and light are the A car's (legacy_cab*.py), with this car's own places and faces from
legacy_c_cab_layout.py. It adds the same named parts under "cab_interior" except two that a C car does not have:
cab_number_plate, and sun_visor, whose place an opaque black shade takes in cab_body.

What each part follows, and what no picture shows, is in data/legacy/CAB.md. In short: everything from the seat forward, the
right wall and the cabinets behind the operator follow a photo and two films. The ceiling, the passage beyond the cab
door and its rear wall are GUESSES kept plain.
"""
from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import legacy_cab as A  # noqa: E402  first: it puts the legacy car's shape where the shared helpers read it
import bmesh  # noqa: E402
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

import legacy_c_cab_layout as C  # noqa: E402
import legacy_c_nose as nose  # noqa: E402
import legacy_cab_console as console  # noqa: E402
import legacy_layout as L  # noqa: E402
from fotf_parts import WORK, Car, boolean_cut, inset, log, prism, rect, rounded, set_mat  # noqa: E402
from fotf_saloon_parts import rounded_rect  # noqa: E402
from legacy_cab_layout import swatch_uv  # noqa: E402
from legacy_cab_parts import (ARC, CEILING, GLOSS, LIT, METAL, SLOTS, THICK, CabPainter, add_materials, box, cyl, decal, flat, frame_at, grain, lathe, pillow, placed,  # noqa: E402
                              textured_box)

EYE, BACK = C.EYE, C.BACK
SHIFT = Matrix.Translation(C.SHIFT)
FRONT_IN, SIDE_IN = 0.050, 0.060  # the lining's face stands this far behind the outer surface
PANE = [(x, max(z, C.SILL_Z - 0.03)) for x, z in nose.CAB_PANE]
WIPER = ((-0.97, 3.06), (-1.30, 2.45))  # pivot and arm's end of the exterior's wiper (legacy_c_nose.build_windshield)
SWEEP_DEG = 48  # [350] 4:09: the clean fan runs from the right edge of the pane to its lower left corner


def sources(kind: str) -> dict:
    """What the game needs to know about this cab, for legacy_c_car.sources.json."""
    if kind != "c":
        return {}
    return {
        "wiper": {"pivot": list(WIPER[0]), "parked": list(WIPER[1]), "sweep_deg": SWEEP_DEG, "reach_m": [0.30, 1.00]},
        "cab_box": {"half_m": 1.52, "roof_m": 3.0, "front_m": 0.0, "depth_m": BACK},
        "cab_lamp_gltf": [C.LAMP_AT[0], C.LAMP_AT[2], -C.LAMP_AT[1]],
    }


# ---------------------------------------------------------------- the inside of the shell

def front_y(x: float, z: float, off: float = FRONT_IN) -> float:
    return nose.front(x, z) + off


def side_x(z: float, off: float = SIDE_IN) -> float:
    """|x| of the wall's face at height z; above the side's edge it follows the roof line."""
    wide = float(L.half_width(z)) if z <= L.SIDE_Z[-1] else nose.corner(z) + nose.TAPER
    return wide - off


def outline(z: float, extra: float = 0.0) -> list[tuple[float, float]]:
    """Half of the lining at height z, from the middle of the front to the rear wall. The wall right of the windshield is one
    flat sheet as far as the strip [350]."""
    side = side_x(z, SIDE_IN - extra)
    edge = side - 0.060
    front = [(float(x), front_y(float(x), z, FRONT_IN - extra)) for x in np.linspace(0, edge, 7)]
    ys = (C.STRIP_Y, 0.97, 1.32, 1.68, BACK)
    return front + [(side - 0.012, C.STRIP_Y)] + [(side, y) for y in ys[1:]]


def build_lining(car: Car) -> bpy.types.Object:
    pt = CabPainter()
    grids = []
    for extra in (0.0, THICK):
        rows = []
        for z in A.HEIGHTS:
            half = outline(z, extra)
            rows.append([pt.bm.verts.new((x, y, z)) for x, y in [(-x, y) for x, y in reversed(half[1:])] + half])
        grids.append(rows)
    inner, outer = grids
    m, n = len(inner), len(inner[0])
    for j in range(m - 1):
        for i in range(n - 1):
            pt.bm.faces.new((inner[j][i], inner[j][i + 1], inner[j + 1][i + 1], inner[j + 1][i]))
            pt.bm.faces.new((outer[j][i], outer[j + 1][i], outer[j + 1][i + 1], outer[j][i + 1]))
        for i in (0, n - 1):
            pt.bm.faces.new((inner[j][i], inner[j + 1][i], outer[j + 1][i], outer[j][i]))
    for j in (0, m - 1):
        for i in range(n - 1):
            pt.bm.faces.new((inner[j][i], inner[j][i + 1], outer[j][i + 1], outer[j][i]))
    bmesh.ops.recalc_face_normals(pt.bm, faces=list(pt.bm.faces))
    lining = car.add("cab_lining", pt.bm, SLOTS, car.cab)
    bm = bmesh.new()
    prism(bm, rounded(PANE, 0.03), "XZ", -0.3, 0.70)
    for side in (1, -1):
        prism(bm, window_line(0.0), "YZ", *sorted((side * 1.25, side * 1.75)))
    cutter = car.add("cab_cutter", bm, ["cab_lit"], car.cab)
    boolean_cut(lining, cutter)
    bpy.data.objects.remove(cutter, do_unlink=True)
    lining.data.uv_layers[0].data.foreach_set("uv", list(swatch_uv("wall")) * len(lining.data.loops))
    lining.data.polygons.foreach_set("material_index", [LIT] * len(lining.data.polygons))
    return lining


def window_line(d: float) -> list[tuple[float, float]]:
    """The side window's glass, grown by d: the exterior's frame less its rubber."""
    (y0, y1), (z0, z1), r = L.C_CAB_WINDOW, L.WINDOW_Z, L.WINDOW_FRAME_W
    return rounded(rect(y0 + r - d, y1 - r + d, z0 + r - d, z1 - r + d), 0.075 + d, ARC)


def build_windows(pt: CabPainter) -> None:
    def front(x, z):
        return Vector((x, front_y(x, z) - 0.002, z))
    def grown(d):  # the pane's outline, d wider; its foot stays under the sill either way
        return [(x + d * math.copysign(1, x + 1.05), z + d if z > 2.35 else z - abs(d)) for x, z in PANE]

    def lip(x, z):  # as far as the wall at the right, which would cut it to a ragged edge
        return front(max(x, 0.060 - side_x(z) - 0.004), z) + Vector((0, 0.014, 0))
    # an even black band round the glass [350] 0:45, 4:09, as deep as the opening
    A.ring(pt, rounded(grown(0.045), 0.05, ARC), rounded(grown(-0.008), 0.03, ARC), lip, Vector((0, -0.044, 0)), GLOSS, "rubber")
    for side in (1, -1):
        def flank(y, z, s=side):
            return Vector((s * (side_x(z) + 0.002), y, z))
        A.ring(pt, window_line(0.050), window_line(0.012), flank, Vector((-side * 0.016, 0, 0)), METAL, "steel")  # the hinged frame [ABC7] 1:34
        A.ring(pt, window_line(0.016), window_line(-0.012), flank, Vector((-side * 0.011, 0, 0)), GLOSS, "rubber")
        for z in (2.08, 2.68):  # its latches, on the front stile
            box(pt, (side * side_x(z) - 0.020, 0.975, z - 0.045), (side * side_x(z) + 0.020, 1.000, z + 0.045), METAL, "steel_dark", 0.003)
    for z0, z1 in zip(A.HEIGHTS[:-1], A.HEIGHTS[1:]):
        a, b = -side_x(z0) + 0.010, -side_x(z1) + 0.010
        pt.moulding([(a, z0), (b, z1), (b + 0.008, z1), (a + 0.008, z0)], "XZ", C.STRIP_Y - 0.018, C.STRIP_Y + 0.018, LIT, "frame", 0.0)
    for k in range(8):
        z = 1.10 + 0.235 * k
        for dy in (-0.010, 0.010):
            cyl(pt, (-side_x(z) + 0.019, C.STRIP_Y + dy, z + 2 * dy), 0.0038, 0.003, "X", METAL, "screw")


def build_floor_and_ceiling(pt: CabPainter) -> None:
    for z, name in ((L.FLOOR_Z, "vinyl"), (CEILING, "ceiling")):
        start = pt.mark()
        half = outline(z)
        pt.bm.faces.new([pt.bm.verts.new((x, y, z)) for x, y in half + [(-x, y) for x, y in reversed(half)]])
        pt.paint(start, name, LIT)
        face = pt.new_faces(start)[0]
        face.normal_update()
        if (face.normal.z < 0) == (z < 2):
            face.normal_flip()
    x, y, _ = C.LAMP_AT  # GUESS: a round lamp in a pale rim, as in the A car's cab, which is a guess too
    cyl(pt, (x, y, CEILING - 0.010), 0.095, 0.020, "Z", LIT, "frame")
    cyl(pt, (x, y, CEILING - 0.021), 0.075, 0.004, "Z", LIT, "white")


# ---------------------------------------------------------------- what stands in the room

def build_front(pt: CabPainter) -> None:
    """The black top under the windshield, the radio's shelf left of it, and the panel behind the operator's feet."""
    zs, right, left = C.SILL_Z, -side_x(C.SILL_Z) + 0.03, -0.655
    top = [(float(x), front_y(float(x), zs) - 0.03) for x in np.linspace(left, right + 0.03, 16)]
    pt.moulding(top + [(right + 0.02, 0.66), (left, 0.50)], "XY", 1.50, zs - 0.004, LIT, "wall", 0.004, 1)
    pt.moulding([(x, y + 0.006) for x, y in top] + [(right + 0.035, 0.640), (left, 0.49)], "XY", zs - 0.004, zs, GLOSS, "soft_black", 0.0)
    y, z = C.SHELF
    shelf = [(C.WALL_X, 0.25), (left - 0.03, 0.25), (left - 0.03, y + 0.06), (C.WALL_X, y)]
    pt.moulding(shelf, "XY", z - 0.03, z, LIT, "ledge", 0.004, 1)
    box(pt, (left - 0.04, 0.30, L.FLOOR_Z), (C.WALL_X, y - 0.012, z - 0.028), LIT, "wall", 0.004)
    box(pt, (right - 0.02, 0.45, L.FLOOR_Z), (left - 0.03, 0.600, 1.54), LIT, "wall", 0.004)  # [COMMONS] behind the operator's feet
    box(pt, (left - 0.034, 0.404, L.FLOOR_Z), (left - 0.030, 0.452, 1.536), LIT, "wall", 0.0)  # its side goes on to the nose
    for x in (-0.80, -1.05, -1.30):
        for zz in (1.13, 1.48):
            cyl(pt, (x, 0.602, zz), 0.0045, 0.003, "Y", METAL, "steel_dark")
    box(pt, (right - 0.02, 0.58, L.FLOOR_Z), (C.WALL_X, 0.618, L.FLOOR_Z + 0.085), METAL, "steel", 0.003)  # the steel kick strip
    y, z = C.GRILLE  # the heater's slats in a steel frame, low on the wall at the right
    lean = (side_x(z - 0.16) - side_x(z + 0.16), 0, 0.32)  # it lies along the wall, a shallow box over the screwed strip
    with placed(pt, frame_at((-side_x(z) + 0.028, y, z), (0, 1, 0), lean)):
        pt.frame(rounded_rect(-0.105, 0.105, -0.165, 0.165, 0.010, ARC), rounded_rect(-0.080, 0.080, -0.140, 0.140, 0.005, ARC), "XY", -0.030, 0.008, METAL, "steel")
        box(pt, (-0.082, -0.142, 0.0), (0.082, 0.142, 0.001), LIT, "gap", 0.0)
        for k in range(9):
            a = -0.136 + 0.0305 * k
            pt.moulding([(a, 0.006), (a + 0.020, 0.002), (a + 0.022, 0.003), (a + 0.004, 0.008)], "YZ", -0.080, 0.080, LIT, "white", 0.0)


def build_wall_to_passage(pt: CabPainter) -> None:
    """The wall at the operator's left: a short solid part with a post, then the cab door, shut. The door is a pale frame round
    a large pane [ABC7] 1:02; its glass is left out, as is the PLEASE DO NOT BLOCK DOOR band that faces the saloon."""
    a, b = C.WALL_X, C.WALL_X + 0.04
    front = [(front_y(a, float(z)) - 0.004, float(z)) for z in np.linspace(CEILING, L.FLOOR_Z, 9)]
    pt.moulding([(C.POST_Y - 0.02, L.FLOOR_Z), (C.POST_Y - 0.02, CEILING)] + front, "YZ", a, b, LIT, "wall", 0.0)
    box(pt, (a - 0.012, C.POST_Y - 0.075, L.FLOOR_Z), (b + 0.006, C.POST_Y, CEILING), LIT, "frame", 0.006, 2)
    for z in (1.10, 1.72, 2.33, 2.80):
        cyl(pt, (a - 0.0125, C.POST_Y - 0.037, z), 0.006, 0.003, "X", METAL, "screw")
    y0, y1, z0, z1 = C.DOOR
    box(pt, (a, C.POST_Y, z1), (b, BACK, CEILING), LIT, "wall", 0.0)
    c, d, low, high = C.DOOR_GLASS
    outer, hole = rounded_rect(y0 + 0.004, y1, z0 + 0.008, z1 - 0.004, 0.006, ARC), rounded_rect(c, d, low, high, 0.05, ARC)
    pt.frame(outer, hole, "YZ", a + 0.004, a + 0.034, LIT, "wall")
    pt.frame(rounded_rect(c - 0.016, d + 0.016, low - 0.016, high + 0.016, 0.06, ARC), rounded_rect(c + 0.010, d - 0.010, low + 0.010, high - 0.010, 0.045, ARC), "YZ",
             a - 0.003, a + 0.041, GLOSS, "rubber")
    box(pt, (a - 0.004, y0 - 0.004, z0), (a + 0.004, y0 + 0.010, z1), GLOSS, "rubber", 0.0)  # the seal along its edge
    box(pt, (a - 0.010, y0 + 0.022, 1.98), (a + 0.005, y0 + 0.072, 2.15), GLOSS, "soft_black", 0.006, 2)  # the recessed latch [350]
    box(pt, (a - 0.0112, y0 + 0.036, 2.00), (a - 0.009, y0 + 0.058, 2.13), GLOSS, "black", 0.0)
    box(pt, (a, y1, z0), (b, BACK, z1), LIT, "frame", 0.0)  # the jamb behind the hinge, so that no light shows between its leaves
    for k in range(9):  # the long hinge at its rear edge
        box(pt, (a - 0.008, y1 - 0.006, 1.02 + 0.205 * k), (a + 0.004, y1 + 0.010, 1.21 + 0.205 * k), METAL, "steel", 0.002)


def across(pt: CabPainter, x0: float, x1: float, z0: float, z1: float, y0: float, y1: float, mat: int, swatch: str, bevel: float = 0.0) -> None:
    """A sheet across the car from x0 to x1, cut off where the side of the car is nearer."""
    near_edge = x1 if x1 <= 0 else -x0
    while side_x(z1) < abs(near_edge) + 0.01:  # it ends where the roof comes in past its inner edge
        z1 -= 0.02
    if x1 <= 0:
        near = [(max(x0, -side_x(float(z)) - 0.004), float(z)) for z in np.linspace(z1, z0, 9)]
        pt.moulding([(x1, z0), (x1, z1)] + near, "XZ", y0, y1, mat, swatch, bevel, 2)
    else:
        near = [(min(x1, side_x(float(z)) + 0.004), float(z)) for z in np.linspace(z1, z0, 9)]
        pt.moulding([(x0, z0), (x0, z1)] + near, "XZ", y0, y1, mat, swatch, bevel, 2)


def build_back(pt: CabPainter) -> None:
    """Behind the operator: brushed steel cabinets up to the ceiling [350] 2:50, the one beside the door with switches [ABC7].
    Beyond the cab's wall, the passage's rear wall with its door, where the saloon has them (legacy_saloon_walls.py)."""
    y, x0, x1 = BACK - 0.012, -side_x(2.0) + 0.02, C.WALL_X
    across(pt, x0 - 0.10, x1, L.FLOOR_Z, CEILING, y, BACK + 0.02, METAL, "steel_dark")
    split = -0.93
    for a, b, z0, z1 in ((x0 + 0.095, split - 0.003, 1.905, CEILING - 0.01), (x0 + 0.095, split - 0.003, 1.02, 1.895), (split + 0.003, x1 - 0.012, 1.655, CEILING - 0.01),
                         (split + 0.003, x1 - 0.012, 1.02, 1.645)):
        across(pt, a, b, z0, z1, y - 0.014, y, METAL, "steel", 0.003)
    across(pt, x0 - 0.10, x0 + 0.088, L.FLOOR_Z, CEILING, y - 0.010, y, LIT, "wall")  # the pale strip beside the window
    for a, z in ((split - 0.05, 1.78), (split + 0.05, 1.50)):  # the doors' round pulls
        cyl(pt, (a, y - 0.022, z), 0.011, 0.018, "Y", METAL, "steel_bright")
    with placed(pt, frame_at((x0 + 0.045, y - 0.010, 2.02), (1, 0, 0), (0, 0, 1))):  # a red and a black button [350]
        box(pt, (-0.034, -0.085, 0.0), (0.034, 0.085, 0.004), METAL, "steel", 0.001)
        lathe(pt, (-0.004, 0.030, 0.004), [(0.013, 0), (0.013, 0.012), (0.0165, 0.016), (0.0165, 0.024), (0.012, 0.027)], GLOSS, "red")
        lathe(pt, (-0.004, -0.030, 0.004), [(0.0150, 0), (0.0150, 0.009), (0.0125, 0.010), (0.0120, 0.006)], METAL, "steel_bright")
        cyl(pt, (-0.004, -0.030, 0.012), 0.0115, 0.006, "Z", GLOSS, "black")
    middle = (split + x1 - 0.012) / 2
    with placed(pt, frame_at((middle, y - 0.0145, 2.33), (1, 0, 0), (0, 0, 1))):
        build_switches(pt)
    b, z0 = BACK, L.FLOOR_Z
    d0, d1, _, top = L.CAB_DOOR
    side = side_x(2.0) + 0.05
    for lo, hi, foot, head in ((C.WALL_X + 0.03, d0, z0, CEILING), (d1, side, z0, CEILING), (d0, d1, top, CEILING)):
        across(pt, lo, hi, foot, head, b - 0.004, b + 0.02, LIT, "wall") if lo > 0 else box(pt, (lo, b - 0.004, foot), (hi, b + 0.02, head), LIT, "wall", 0.0)
    a, c, low, high = L.CAB_DOOR_WINDOW
    pt.frame(rounded_rect(d0 + 0.004, d1 - 0.004, z0, top - 0.004, 0.004, ARC), rounded_rect(a, c, low, high, 0.06, ARC), "XZ", b, b + 0.03, LIT, "wall")
    pt.frame(rounded_rect(a - 0.018, c + 0.018, low - 0.018, high + 0.018, 0.07, ARC), rounded_rect(a + 0.006, c - 0.006, low + 0.006, high - 0.006, 0.055, ARC),
             "XZ", b - 0.006, b + 0.034, GLOSS, "rubber")


def build_switches(pt: CabPainter) -> None:
    """The cabinet's switches [ABC7] 0:34 and 1:34: black knobs in rows above, and below a block of four large breakers over
    three small keys. What they are for cannot be read."""
    with placed(pt, Matrix.Translation((0.0, 0.215, 0.0))):
        box(pt, (-0.135, -0.195, 0.0), (0.135, 0.195, 0.003), METAL, "steel", 0.001)
        flat(pt, -0.130, 0.090, 0.130, 0.190, 0.0036, METAL, C.BREAKER_BOX, (0, 0, 0.62, 1))
        for x, y in ((-0.045, 0.060), (0.030, 0.060), (-0.045, -0.040), (0.030, -0.040), (-0.045, -0.130)):
            box(pt, (x - 0.022, y - 0.022, 0.003), (x + 0.022, y + 0.022, 0.006), METAL, "steel_bright", 0.001)
            lathe(pt, (x, y, 0.006), [(0.016, 0), (0.0145, 0.018), (0.012, 0.020)], GLOSS, "black")
            box(pt, (x - 0.0045, y - 0.018, 0.022), (x + 0.0045, y + 0.018, 0.034), GLOSS, "soft_black", 0.002)
        for y in (0.060, -0.040):
            box(pt, (-0.110, y - 0.012, 0.003), (-0.085, y + 0.012, 0.007), GLOSS, "cap_red", 0.001)  # unlit lamps
    with placed(pt, Matrix.Translation((0.0, -0.165, 0.0))):
        box(pt, (-0.120, -0.150, 0.0), (0.120, 0.120, 0.003), METAL, "steel", 0.001)
        for k in range(4):
            x = -0.066 + 0.044 * k
            box(pt, (x - 0.019, -0.040, 0.003), (x + 0.019, 0.075, 0.030), GLOSS, "black" if k == 0 else "cap_red", 0.012, 3)
        for k in range(3):
            x = -0.045 + 0.040 * k
            box(pt, (x - 0.013, -0.112, 0.003), (x + 0.013, -0.070, 0.014), GLOSS, "black", 0.002)


def build_seat(pt: CabPainter) -> None:
    """A dark blue seat with a high back [350] 2:50, [ABC7] 1:34, on a post. The post and the pan are GUESSES."""
    cx, cy, top = C.SEAT

    pillow(pt, 0.245, 0.225, 0.095, 0.016, Matrix.Translation((cx, cy, top - 0.108)) @ Matrix.Rotation(math.radians(3), 4, "X"))
    pillow(pt, 0.225, 0.300, 0.075, 0.014, Matrix.Translation((cx, cy + 0.268, top + 0.02)) @ Matrix.Rotation(math.radians(90 - 10), 4, "X") @ Matrix.Translation((0, 0.28, 0)), 0.010)
    box(pt, (cx - 0.225, cy - 0.20, top - 0.140), (cx + 0.225, cy + 0.215, top - 0.092), GLOSS, "seat_shell", 0.010, 2)
    box(pt, (cx - 0.045, cy + 0.213, top - 0.13), (cx + 0.045, cy + 0.32, top + 0.10), GLOSS, "seat_shell", 0.010)
    cyl(pt, (cx, cy, (L.FLOOR_Z + top - 0.14) / 2), 0.045, top - 0.14 - L.FLOOR_Z, "Z", GLOSS, "seat_shell")
    cyl(pt, (cx, cy, L.FLOOR_Z + 0.012), 0.150, 0.024, "Z", GLOSS, "seat_shell", r2=0.120)


def build_fittings(pt: CabPainter) -> None:
    """The mirror on its arm, the radio and the round pad behind it, the black shade and its rod, two signs."""
    (hx, hy), (h0, h1) = C.MIRROR_HINGE
    middle, across, (w, h) = C.MIRROR
    grey = "key_grey"
    cyl(pt, (hx, hy, (h0 + h1) / 2), 0.021, h1 - h0, "Z", LIT, grey)
    for z in (h0 - 0.014, h1 + 0.014):
        cyl(pt, (hx, hy, z), 0.024, 0.018, "Z", LIT, "white")
    for z in (h0 + 0.022, h1 - 0.022):  # its two lugs on the post
        box(pt, (hx, hy - 0.012, z - 0.012), (C.WALL_X, hy + 0.006, z + 0.012), LIT, grey, 0.003)
    m = Vector(middle)
    end = m + Vector((-0.083, 0.071, 0.020))
    pt.tube([(hx, hy, h1 + 0.010), end], 0.0125, LIT, grey, 20, bend=None)
    bend = Vector((hx, hy, h1)).lerp(end, 0.62)
    pt.tube([(hx, hy, h0), Vector((hx, hy, h0)).lerp(Vector((end.x, end.y, h0)), 0.42), bend], 0.0115, LIT, grey, 20, bend=0.03, steps=8)
    way = (end - Vector((hx, hy, h1))).normalized()
    pt.tube([end - way * 0.045, end + way * 0.012], 0.0185, GLOSS, "black", 32, bend=None)
    with placed(pt, frame_at(m, across, (0, 0, 1)) @ Matrix.Rotation(math.pi, 4, "Y")):  # the glass faces away from the seat, as in both films
        pt.moulding(rounded_rect(-w / 2, w / 2, -h / 2, h / 2, 0.030, ARC), "XY", -0.045, 0.0, GLOSS, "soft_black", 0.012, 2)
        start = pt.mark()
        pt.bm.faces.new([pt.bm.verts.new((a, b, 0.0008)) for a, b in rounded_rect(-w / 2 + 0.010, w / 2 - 0.010, -h / 2 + 0.010, h / 2 - 0.010, 0.022, ARC)])
        pt.paint(start, "mirror", METAL)
        cyl(pt, (0.03, 0.02, -0.055), 0.016, 0.025, "Z", METAL, "steel")
    console.build_radio(pt, radio_frame())
    box(pt, (C.RADIO_AT[0] - 0.02, C.RADIO_AT[1] - 0.075, C.SHELF[1]), (C.RADIO_AT[0] + 0.055, C.RADIO_AT[1] - 0.02, C.RADIO_AT[2] - 0.05), GLOSS, "soft_black", 0.004)
    x, y, z = C.DISC_AT
    cyl(pt, (x, y, z), 0.062, 0.012, "Y", GLOSS, "soft_black")
    pt.tube([(x, y + 0.004, z), (x + 0.002, y + 0.040, z - 0.020), (x - 0.010, y + 0.055, C.RADIO_AT[2] - 0.03)], 0.006, GLOSS, "black", 12, bend=0.02, steps=8)
    build_shade(pt)
    x, z = -0.575, 2.38
    with placed(pt, frame_at((x, front_y(x, z) + 0.0015, z), (-1, 0, 0), (0, 0, 1))):  # [ABC7] 1:26
        decal(pt, 0.080, 0.067, [(0.03, 0.02), (0.97, 0.02), (0.97, 0.15), (0.51, 0.975), (0.49, 0.975), (0.03, 0.15)], LIT, "phones")


def radio_frame() -> Matrix:
    """[350] 0:41: its face looks at the operator, its right end higher and nearer the windshield."""
    out = Vector((-0.50, 0.74, 0.42)).normalized()
    right = Vector((-0.74, -0.58, 0.32))
    right = (right - out * right.dot(out)).normalized()
    return frame_at(C.RADIO_AT, right, out.cross(right))


def build_shade(pt: CabPainter) -> None:
    """The black shade at the head of the windshield, a bar with round ends at its foot, and the rod it slides on at the right."""
    (xa, za), (xb, zb) = C.SHADE
    def at(x, z, off):  # noqa: E306
        return (x, front_y(x, z) + off, z)
    for k in range(6):
        t0, t1 = k / 6, (k + 1) / 6
        x0, x1, z0, z1 = xa + (xb - xa) * t0, xa + (xb - xa) * t1, za + (zb - za) * t0, za + (zb - za) * t1
        start = pt.mark()
        four = [at(x0, z0, 0.030), at(x1, z1, 0.030), at(x1, 2.95, 0.030), at(x0, 2.95, 0.030)]
        pt.bm.faces.new([pt.bm.verts.new(p) for p in four])
        pt.paint(start, "shade", LIT)
        face = pt.new_faces(start)[0]
        face.normal_update()
        if face.normal.y < 0:
            face.normal_flip()
    pt.tube([at(xa + (xb - xa) * t, za + (zb - za) * t, 0.032) for t in np.linspace(0, 1, 7)], 0.007, GLOSS, "black", 14, bend=None)
    for x, z in C.SHADE:
        p = at(x, z, 0.032)
        cyl(pt, p, 0.014, 0.045, "X", GLOSS, "black")
    x, z = C.ROD_STOP
    top = (x + 0.05, 2.94)
    pt.tube([at(x, z, 0.022), at(*top, 0.022)], 0.0055, METAL, "steel_bright", 14, bend=None)
    box(pt, (x - 0.028, front_y(x, z) - 0.002, z - 0.022), (x + 0.010, front_y(x, z) + 0.026, z + 0.016), METAL, "steel", 0.004)
    lathe(pt, at(x, z - 0.012, 0.022), [(0.011, -0.010), (0.013, 0.0), (0.011, 0.010)], LIT, "white")


def build_right_block(pt: CabPainter) -> None:
    """[COMMONS], [350] 0:45: the A car's block, but its second button is dark, in a steel collar of its own."""
    w, h = console.RIGHT_SIZE
    with placed(pt, console.RIGHT):
        flat(pt, 0, 0, w, h, 0.0012, LIT, "right")
        (x0, y1), (x1, y0) = console.on_right(C.READY[0], C.READY[2]), console.on_right(C.READY[1], C.READY[3])
        console.raised(pt, (x0, y0, x1, y1), (w, h), 0.0055, "right", GLOSS, "steel")
        x, y = console.on_right(*C.STOP)
        lathe(pt, (x, y, 0), [(0.0185, 0), (0.0185, 0.007), (0.0160, 0.009), (0.0150, 0.013), (0.011, 0.013)], METAL, "steel_bright")
        console.build_stop(pt, x, y)
        x, y = console.on_right(*C.DOA)
        lathe(pt, (x, y, 0), [(0.0145, 0), (0.0145, 0.007), (0.0128, 0.010), (0.0115, 0.010), (0.0115, 0.007)], METAL, "steel_bright")
        cyl(pt, (x, y, 0.0065), 0.0112, 0.006, "Z", GLOSS, "cap_black")
        x, y = console.on_right(*C.MODE)
        box(pt, (x - 0.021, y + 0.024, 0.0), (x - 0.010, y + 0.034, 0.003), GLOSS, "white", 0.0005)
        with console.mode_knob(pt, x, y):
            with placed(pt, Matrix.Translation((x, y, 0.0542))):  # the words on the knob
                decal(pt, 0.086, 0.0703, [(0.5 + 0.39 * math.cos(a), 0.5 + 0.477 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 28, endpoint=False)], GLOSS, C.KNOB_BOX)
            cyl(pt, (x, y, 0.0550), 0.0045, 0.002, "Z", METAL, "steel")


def build_console(car: Car, pt: CabPainter) -> None:
    """The A car's console with this car's faces, moved to its place, and the parts of it that the game moves or lights."""
    pt.movers.base = SHIFT
    with placed(pt, SHIFT):
        console.build_housing(pt)
        console.build_face(pt, C)
        console.build_lamp_panel(pt, C)
        build_right_block(pt)
        console.build_handset(pt)
        with placed(pt, console.FACE):  # the plate round the screen, and the two covers
            u0, u1, v0, v1 = C.LCD_PLATE
            (x0, y1), (x1, y0) = console.on_face(u0, v0), console.on_face(u1, v1)
            console.raised(pt, (x0, y0, x1, y1), console.FACE_SIZE, C.LCD_PLATE_H, "face", LIT, "console_edge", 0.0008)
            for u0, u1, v0, v1 in C.BLANKS:
                (x0, y1), (x1, y0) = console.on_face(u0, v0), console.on_face(u1, v1)
                console.raised(pt, (x0, y0, x1, y1), console.FACE_SIZE, 0.006, "face", GLOSS, "black", 0.001)
    handle = console.build_handle(car)
    handle.location += Vector(C.SHIFT)  # not through matrix_local, which Blender still gives as it was before build_handle set it
    slot_y = console.C.on(console.C.SLOT[0], console.C.NEUTRAL_V)[1] + C.SHIFT[1]
    assert abs(handle.location.y - slot_y) < 0.02, "the handle is not in its slot"
    skin = console.build_lamp_skin(car, C, SHIFT.inverted() @ radio_frame(), cluster=False)
    skin.data.transform(SHIFT)
    skin["console"] = "c"  # sim/src/legacyCab.js: which lamps this skin has


def build_wiper(car: Car) -> None:
    """The exterior's wiper again (legacy_c_nose.build_windshield), for the cab view, which hides the exterior's."""
    bm = bmesh.new()
    for a, b, w in ((*WIPER, 0.013), ((-0.93, 3.05), (-1.27, 2.43), 0.010), ((-1.22, 2.78), (-1.38, 2.12), 0.016)):
        pa, pb = (Vector((x, nose.front(x, z) - 0.035, z)) for x, z in (a, b))
        turn = (pb - pa).to_track_quat("Z", "Y").to_matrix().to_4x4()
        set_mat(bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((pa + pb) / 2) @ turn @ Matrix.Diagonal((w, w, (pb - pa).length, 1))), 0)
    car.add("cab_wiper", bm, ["black_trim"], car.cab)


# ---------------------------------------------------------------- putting it together

VIEWS = [Vector(EYE) + Vector(d) for d in ((0, 0, 0), (0.25, 0, 0), (-0.2, 0, 0), (0, 0.25, 0.1), (0, -0.2, 0.1), (0, 0, 0.35), (0, 0, -0.3), (0.1, -0.35, -0.1))]
VIEWS += [Vector(v) for v in ((-0.65, 1.6, 2.4), (-0.68, 1.09, 2.1), (-0.75, 1.4, 1.7), (-1.3, 1.5, 2.3), (-0.60, 0.9, 2.6))]
VIEWS += [Vector(v) for v in ((-0.30, 0.62, 1.35), (-0.55, 1.00, 1.33), (-0.55, 1.20, 1.33))]  # the free camera low beside the desk and the seat


def texel_share(c: Vector) -> float:
    return max(0.08, min(1.0, (0.8 / max(0.3, (c - Vector(EYE)).length)) ** 2)) * (0.3 if c.x > C.WALL_X + 0.03 else 1.0)


def check_cab(body: bpy.types.Object) -> None:
    """Everything stays inside the shell, and the operator sees the track over the console."""
    pts = np.array([v.co for v in body.data.vertices])
    ahead = np.array([y - nose.front(x, z) if y < L.C_SEAM_Y else 1.0 for x, y, z in pts])
    side = np.array([side_x(z, 0.0) - abs(x) for x, _, z in pts])
    room = np.minimum(ahead - 0.010, side - 0.015)
    for k in np.argsort(room)[:8]:
        if room[k] < 0:
            log(f"a cab part reaches into the shell at {np.round(pts[k], 2).tolist()}: {room[k]:.3f} m")
    assert A.LOOSE or room.min() >= 0, "cab parts reach into the shell"
    hood_y, hood_z = console.C.HOOD_EDGE[0] + C.SHIFT[1], console.C.HOOD_EDGE[1] + C.SHIFT[2]
    log(f"the operator sees the track from {EYE[2] * (EYE[1] - hood_y) / (EYE[2] - hood_z) - EYE[1]:.1f} m ahead of the nose over the console")
    count = sum(len(p.vertices) - 2 for p in body.data.polygons)
    log(f"cab_body: {count:,} triangles")
    assert count < A.TRIANGLES


def build_cab(car: Car, bake: bool = True) -> None:
    if not (WORK / "tex" / "cab_c.jpg").exists():
        subprocess.run(["python3", str(Path(__file__).with_name("legacy_c_cab_atlas.py"))], check=True)
    add_materials(car, ("cab_c.jpg", "cab_c_cloth.png"))
    lining = build_lining(car)
    pt = CabPainter()
    for part in (build_windows, build_floor_and_ceiling, build_front, build_wall_to_passage, build_back, build_seat, build_fittings):
        part(pt)
    build_console(car, pt)
    body = car.add("cab_body", pt.bm, SLOTS, car.cab, smooth=45)
    for o in (body, lining):
        o.data.uv_layers[0].name = "UVMap"
    lining.data.polygons.foreach_set("use_smooth", [True] * len(lining.data.polygons))
    lining.data.set_sharp_from_angle(angle=math.radians(25))
    with bpy.context.temp_override(active_object=body, object=body, selected_objects=[body, lining], selected_editable_objects=[body, lining]):
        bpy.ops.object.join()
    log(f"cab_body: dropped {A.drop_hidden_faces(body, VIEWS)} faces no one sees")
    grain(body.data)
    build_wiper(car)
    check_cab(body)
    if bake:
        A.bake_cab(car, body, C.LAMP_AT, texel_share)
    pt.movers.split(car, body)


def film_views() -> dict:
    """Where the film stood at 0:41, 0:45 and 4:09: each its place, its turn and its focal length (fit_c_console.py)."""
    path = console.C.ROOT / "data/legacy/refs/cab/c_cameras.npz"
    return dict(np.load(path)) if path.exists() else {}


def main() -> None:
    from fotf_parts import aim, render, setup_render
    from station_baking import show_colour_under_light
    args = sys.argv[sys.argv.index("--") + 1:]
    out = console.C.ROOT / args[args.index("--out") + 1]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    car = Car("legacy_c_car", "Cab", (0, 0, 0), {}, True)
    build_cab(car, "--no-bake" not in args)
    A.legacy_parts.finish_materials()
    cam = setup_render()
    scene = bpy.context.scene
    lamp = bpy.data.objects.new("lamp", bpy.data.lights.new("lamp", "POINT"))
    lamp.data.energy, lamp.location = 12, C.LAMP_AT[:2] + (2.85,)
    scene.collection.objects.link(lamp)
    if "--no-bake" not in args:
        show_colour_under_light(car.objects())
    for o in car.objects():
        o.hide_render = o.name.startswith("cab_lamps")  # the game's picture; without it the unlit caps show
    eye = Vector(EYE)
    views = {"eye": (eye, eye + Vector((0, -10, 0)), 86), "console": (eye, Vector((-0.98, 0.72, 1.82)), 70), "left": (eye, Vector((-0.5, 0.75, 2.0)), 80),
             "right": (eye, Vector((-1.6, 0.9, 1.95)), 80), "back": (Vector((-0.75, 0.75, 2.3)), Vector((-1.1, 1.9, 2.0)), 90)}
    for name, (at, to, view) in views.items():
        aim(cam, at, to, view)
        render(out / f"{name}.png")
    for name, v in film_views().items():
        cam.matrix_world = Matrix.Translation(v[0]) @ Matrix(v[1:4].tolist()).to_4x4()
        cam.data.sensor_width, cam.data.lens = 36.0, 36.0 * float(v[4, 0])
        render(out / f"film_{name}.png")
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "cab.blend"))


if __name__ == "__main__":
    main()
