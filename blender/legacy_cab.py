"""The operator's cab of a legacy A car, seen from the operator's seat.

build_legacy_car.py calls build_cab(car, bake). To look at the cab alone:
  /Applications/Blender.app/Contents/MacOS/Blender -b --python blender/legacy_cab.py -- --out data/legacy/trial_cab [--no-bake]

It adds, under the car's "cab_interior":
  cab_body          the room, cabinets, console and seat as one mesh. Its colours come from the atlas legacy_cab_atlas.py
                    draws; its light is baked in Cycles (CPU) into a lightmap on UV 2 that the materials carry in their emission slot
  cab_lamps         a skin over the lamps, digits, screen and radio display that the game draws on (sim/src/legacyCab.js)
  cab_handle        the MANUAL CONTROL handle, which the game slides; cab_number_plate, the car's number over the radio
  sun_visor         the smoked film shade; cab_wiper, the wiper outside the pane (the exterior's own is hidden in the cab)

What each part follows, and what no photo shows, is in data/legacy/CAB.md. In short: everything ahead of the seat follows
two photos of A cars (commons 64380630 and 67734237). The ceiling, the back wall and the wall behind the side window are
GUESSES kept plain, since no picture of them was found.
"""
from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import legacy_parts  # noqa: E402
import bmesh  # noqa: E402
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402

import legacy_cab_layout as C  # noqa: E402
import legacy_layout as L  # noqa: E402
from fotf_parts import WORK, Car, boolean_cut, inset, log, prism, rect, rounded  # noqa: E402
from fotf_saloon_parts import rounded_rect  # noqa: E402
from legacy_saloon_parts import curved  # noqa: E402
from legacy_cab_back import build_back_details  # noqa: E402
from legacy_cab_console import build_console  # noqa: E402
from legacy_cab_parts import (ARC, BACK, CEILING, GLOSS, LIT, METAL, SLOTS, THICK, CabPainter, add_materials, box, corner, cyl, decal, flat, frame_at,  # noqa: E402
                              grain, lathe, lining_y, louvres, pillow, placed, plan, side_x, textured_box)
from station_baking import LIGHT_RANGE, show_colour_under_light  # noqa: E402
from station_kit import bake_pass, compose_lightmap, lightmap_uv, read_exr  # noqa: E402

EYE = C.EYE
LIGHTMAP_PX, BAKE_SAMPLES, LIGHT_TARGET = 768, 64, 0.5  # as the current car's cab (fotf_d_cab.py)
SWEEP_DEG = 74  # [PHOTO] 64380630: the clean fan on the pane reaches from the parked blade to the middle of the car
LOOSE = "--loose" in sys.argv  # look at a half-finished cab: report what reaches into the shell, and go on
TRIANGLES = 30_000  # the current cab's budget


def sources(kind: str) -> dict:
    """What the game needs to know about this cab, for legacy_a_car.sources.json."""
    if kind != "a":
        return {}
    return {
        "wiper": {"pivot": list(L.WIPER_PIVOT), "parked": list(L.WIPER_ARM_END), "sweep_deg": SWEEP_DEG, "reach_m": [0.30, 0.86]},
        "cab_box": {"half_m": 1.52, "roof_m": 3.0, "front_m": 0.0, "depth_m": BACK},
        "cab_lamp_gltf": [C.LAMP_AT[0], C.LAMP_AT[2], -C.LAMP_AT[1]],
    }


# ---------------------------------------------------------------- shell and windows

HEIGHTS = (L.FLOOR_Z, 1.174, 1.40, 1.62, 1.86, 2.10, 2.35, 2.60, 2.824, CEILING)


def build_lining(car: Car) -> bpy.types.Object:
    """The moulded lining: it follows the nose and the sides, THICK deep, with the window openings cut through by prisms of
    the glass outlines."""
    pt = CabPainter()
    grids = []
    for off in (0.060, 0.060 - THICK):
        rows = []
        for z in HEIGHTS:
            half = plan(z, off)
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
    prism(bm, rounded(list(L.WINDSHIELD), L.WINDSHIELD_R), "XZ", -0.3, 1.25)
    for side in (1, -1):
        lo, hi = sorted((side * 1.02, side * 1.75))
        prism(bm, rounded(list(L.CAB_WINDOW), L.CAB_WINDOW_R), "YZ", lo, hi)
    cutter = car.add("cab_cutter", bm, ["cab_lit"], car.cab)
    boolean_cut(lining, cutter)
    bpy.data.objects.remove(cutter, do_unlink=True)
    lining.data.uv_layers[0].data.foreach_set("uv", list(C.swatch_uv("wall")) * len(lining.data.loops))
    lining.data.polygons.foreach_set("material_index", [LIT] * len(lining.data.polygons))
    return lining


def ring(pt: CabPainter, outer: list, inner: list, at, push: Vector, mat: int, swatch: str) -> None:
    """The band between two outlines laid on a surface by at(a, b), and standing off it by `push`."""
    start = pt.mark()

    def dense(points):
        out = []
        for i, p in enumerate(points):
            q = points[(i + 1) % len(points)]
            k = max(1, math.ceil(math.dist(p, q) / 0.18))
            out += [(p[0] + (q[0] - p[0]) * t / k, p[1] + (q[1] - p[1]) * t / k) for t in range(k)]
        return [pt.bm.verts.new(at(*p)) for p in out]
    loops = [dense(outer), dense(inner)]
    edges = [pt.bm.edges.new((r[i - 1], r[i])) for r in loops for i in range(len(r))]
    faces = [f for f in bmesh.ops.triangle_fill(pt.bm, use_beauty=True, edges=edges)["geom"] if isinstance(f, bmesh.types.BMFace)]
    geom = bmesh.ops.extrude_face_region(pt.bm, geom=faces)["geom"]
    bmesh.ops.translate(pt.bm, verts=[g for g in geom if isinstance(g, bmesh.types.BMVert)], vec=push)
    bmesh.ops.recalc_face_normals(pt.bm, faces=pt.new_faces(start))
    pt.paint(start, swatch, mat)


def build_window_frames(pt: CabPainter) -> None:
    """Windshield: a pale screwed-on frame and a dark rubber. Side windows: a broad raised frame with round corners, the
    rubber, and the steel latch on the front stile [PHOTO] 64380630."""
    def front(x, z):
        return Vector((x, lining_y(x, z) - 0.002, z))
    pane, r = list(L.WINDSHIELD), L.WINDSHIELD_R
    ring(pt, rounded(inset(pane, -0.042), r + 0.03, ARC), rounded(inset(pane, -0.004), r, ARC), front, Vector((0, 0.010, 0)), LIT, "frame")
    ring(pt, rounded(inset(pane, -0.006), r, ARC), rounded(inset(pane, 0.005), r - 0.01, ARC), front, Vector((0, 0.014, 0)), GLOSS, "rubber")
    for x, z in [(-0.074, z) for z in (1.80, 2.05, 2.30, 2.55, 2.80)] + [(x, 1.717) for x in (-0.2, -0.5, -0.8, -1.1)]:
        cyl(pt, (x, lining_y(x, z) + 0.009, z), 0.0045, 0.003, "Y", METAL, "screw")
    glass, r = list(L.CAB_WINDOW), L.CAB_WINDOW_R
    for side in (1, -1):
        def flank(y, z, s=side):
            return Vector((s * (side_x(y, z) + 0.002), y, z))
        ring(pt, rounded(inset(glass, -0.050), r + 0.04, ARC), rounded(inset(glass, -0.002), r, ARC), flank, Vector((-side * 0.016, 0, 0)), LIT, "frame")
        ring(pt, rounded(inset(glass, -0.004), r, ARC), rounded(inset(glass, 0.018), r - 0.02, ARC), flank, Vector((-side * 0.011, 0, 0)), GLOSS, "rubber")
        rim = inset(glass, -0.034)
        for (a, b), (c, d) in zip(rim, rim[1:] + rim[:1]):
            for k in (0.2, 0.5, 0.8):
                y, z = a + (c - a) * k, b + (d - b) * k
                cyl(pt, (side * (side_x(y, z) - 0.0145), y, z), 0.0045, 0.002, "X", METAL, "screw")
        y, z = 1.075, 2.27
        x = side * (side_x(y, z) - 0.020)
        with placed(pt, frame_at((x, y - 0.018, z), (0, -side * 0.42, -side * 0.9), (0, 0.9, -0.42))):
            box(pt, (-0.030, -0.011, 0.0), (0.030, 0.011, 0.010), METAL, "steel", 0.003)
            box(pt, (-0.011, -0.006, 0.010), (0.011, 0.030, 0.017), METAL, "steel_bright", 0.003)
            cyl(pt, (0, 0, 0.018), 0.008, 0.008, "Z", METAL, "steel")


def build_floor_and_ceiling(pt: CabPainter) -> None:
    for z, name, mat in ((L.FLOOR_Z, "floor", LIT), (CEILING, "ceiling", LIT)):
        start = pt.mark()
        half = plan(z)
        pt.bm.faces.new([pt.bm.verts.new((x, y, z)) for x, y in half + [(-x, y) for x, y in reversed(half)]])
        pt.paint(start, name, mat)
        face = pt.new_faces(start)[0]
        face.normal_update()
        if (face.normal.z < 0) == (z < 2):
            face.normal_flip()
    x0, x1, y0, y1 = -1.25, 0.10, 0.62, 2.05  # ribbed rubber mat, where the operator's feet and the door are
    rib = 1 / 16  # one of the picture's 16 ribs stays unused at each edge, or its pale neighbour shows as a joint
    for k in range(7):
        for j in range(6):
            a, b = x0 + (x1 - x0) * k / 7, y0 + (y1 - y0) * j / 6
            flat(pt, a, b, a + (x1 - x0) / 7, b + (y1 - y0) / 6, L.FLOOR_Z + 0.004, LIT, "mat", (rib, rib, 1 - rib, 1 - rib))
    x, y, _ = C.LAMP_AT  # GUESS: a round lamp in a pale rim
    cyl(pt, (x, y, CEILING - 0.010), 0.095, 0.020, "Z", LIT, "frame")
    cyl(pt, (x, y, CEILING - 0.021), 0.075, 0.004, "Z", LIT, "white")
    cyl(pt, (-0.9, 1.75, CEILING - 0.004), 0.075, 0.008, "Z", LIT, "console_dark")  # GUESS: a loudspeaker


# ---------------------------------------------------------------- cabinets

def slab(pt: CabPainter, outline: list, z0: float, z1: float, swatch: str, bevel: float = 0.006) -> None:
    pt.moulding(outline, "XY", z0, z1, LIT, swatch, bevel, 3)


def along_lining(xs, z: float) -> list:
    return [(float(x), lining_y(float(x), z) - 0.004) for x in xs]


def build_ledge(pt: CabPainter) -> None:
    """The sill under the windshield and the cabinet below it: a louvred door at each side, and between them the space for
    the operator's knees with a slotted steel plate and a foot rail."""
    zt, yf = C.LEDGE_Z, C.LEDGE_FRONT
    right = -float(corner(zt)[0]) + 0.005
    slab(pt, along_lining(np.linspace(right, 0.10, 9), zt)[::-1] + [(right, yf), (0.10, yf)][::1], zt - 0.030, zt, "ledge")
    x0, x1, back, top = C.KNEE[0], C.KNEE[1], C.KNEE[2], C.KNEE[3]
    front = yf - 0.018
    for a, b in ((x0, 0.10), (-1.30, x1)):  # the two cabinet fronts, each a box back to the nose
        box(pt, (a, 0.58, L.FLOOR_Z + 0.02), (b, front, zt - 0.028), LIT, "wall", 0.004, 2)
    box(pt, (x1, 0.45, top), (x0, front, zt - 0.028), LIT, "wall", 0.004)
    box(pt, (x1, 0.45, L.FLOOR_Z), (x0, back, top), LIT, "wall", 0.0)
    box(pt, (x1, back - 0.01, L.FLOOR_Z), (x0, front - 0.045, 1.085), LIT, "wall", 0.004)
    for cx, w, count, z0, z1 in ((-0.137, 0.360, 12, 1.035, 1.548), (-1.166, 0.236, 12, 1.075, 1.552)):
        with placed(pt, frame_at((cx, front, 0.0), (-1, 0, 0), (0, 0, 1))):
            box(pt, (-w / 2 - 0.006, z0 - 0.006, 0.0), (w / 2 + 0.006, z1 + 0.006, 0.0012), LIT, "gap", 0.0)
            box(pt, (-w / 2, z0, 0.0), (w / 2, z1, 0.009), LIT, "wall", 0.003, 2)
    with placed(pt, frame_at((-0.102, front + 0.009, 0.0), (-1, 0, 0), (0, 0, 1))):
        louvres(pt, 0.228, 1.078, 1.505, 11)
        box(pt, (0.150, 1.27, 0.0), (0.166, 1.33, 0.004), METAL, "steel_dark", 0.001)
    with placed(pt, frame_at((-1.187, front + 0.009, 0.0), (-1, 0, 0), (0, 0, 1))):
        louvres(pt, 0.105, 1.13, 1.512, 11)
        box(pt, (-0.112, 1.30, 0.0), (-0.090, 1.40, 0.004), METAL, "steel", 0.001)
    with placed(pt, frame_at((-0.675, back, 1.242), (-1, 0, 0), (0, 0, 1))):  # the steel plate and its slots
        start = pt.mark()
        box(pt, (-0.280, -0.140, 0.0), (0.280, 0.140, 0.002), METAL, "steel", 0.0006)
        brush(pt, start)
        flat(pt, -0.155, -0.102, 0.155, 0.102, 0.004, METAL, "grille")
        box(pt, (-0.159, -0.106, 0.0), (0.159, 0.106, 0.0036), METAL, "steel", 0.0006)
        for sx in (-1, 0, 1):
            for sy in (-1, 1):
                cyl(pt, (sx * 0.266, sy * 0.128, 0.003), 0.0045, 0.003, "Z", METAL, "steel_bright")
    rail = 0.735  # the foot rail hangs from the cabinets at both sides, ahead of the knee space
    pt.tube([(x0 + 0.010, front - 0.01, 1.255), (x0 + 0.004, rail, 1.240), (x0 - 0.022, rail, 1.120), (x1 + 0.022, rail, 1.120), (x1 - 0.004, rail, 1.240), (x1 - 0.010, front - 0.01, 1.255)],
            0.0115, METAL, "steel_bright", 16, bend=0.02, steps=8)
    pt.moulding([(back, 1.23), (back + 0.085, 1.19), (back + 0.085, 1.16), (back, 1.15)], "YZ", x1 + 0.015, x1 + 0.045, GLOSS, "black", 0.004)


def brush(pt: CabPainter, start: set) -> None:
    """Brushed steel: the grain runs along local x."""
    x0, y0, x1, y1 = C.BOXES["brushed"]
    for f in pt.new_faces(start):
        for loop in f.loops:
            p = loop.vert.co
            loop[pt.uv].uv = C.uv(x0 + 2 + (x1 - x0 - 4) * min(max(p.x + 0.25, 0.0) * 2, 1.0), y0 + 2 + (y1 - y0 - 4) * min(max(p.y + 0.14, 0.0) * 3.5, 1.0))


def build_left_cabinet(pt: CabPainter) -> None:
    """The cabinet that fills the car's left side of the cab, with a smooth sloping top. A black recess of breakers is let into
    the face beside the operator [PHOTO] 64380630."""
    zt = C.LEFT_CABINET_Z
    far = float(corner(zt)[0]) - 0.02
    side = [(side_x(y, zt) - 0.004, y) for y in (1.02, 0.86, 0.72)]
    front = along_lining(np.linspace(far, 0.085, 6), zt)
    plan_right = [(x, y) for x, y in C.LEFT_CABINET[1:3]]
    slab(pt, front + plan_right + side, zt - 0.05, zt, "ledge", 0.012)
    body = [(x + 0.006, y) for x, y in front[-1:]] + [(x + 0.008, y - 0.006) for x, y in plan_right] + [(side_x(1.0, 1.4) - 0.004, 1.014), (0.9, 0.5)]
    slab(pt, body, L.FLOOR_Z, zt - 0.045, "wall", 0.006)
    a, b = (Vector((*p, 0.0)) for p in plan_right)
    along = (b - a).normalized()
    mid = a.lerp(b, 0.62)
    with placed(pt, frame_at((mid.x - 0.002, mid.y, 1.455), along * -1.0, (0, 0, 1))):
        pt.moulding([(-0.075, 0.120), (0.075, 0.150), (0.075, -0.105), (-0.075, -0.165)], "XY", 0.0, 0.004, GLOSS, "black", 0.001, 1)
        for k in range(4):
            x, y = -0.040 + 0.027 * k, -0.075 + 0.036 * k
            cyl(pt, (x, y, 0.010), 0.008, 0.012, "Z", METAL, "steel")
            box(pt, (x - 0.005, y - 0.022, 0.012), (x + 0.005, y + 0.004, 0.024), GLOSS, "toggle", 0.002)
        for x, y in ((-0.066, 0.110), (0.066, 0.138), (-0.066, -0.150), (0.066, -0.095)):
            cyl(pt, (x, y, 0.005), 0.0045, 0.003, "Z", METAL, "steel_bright")
    with placed(pt, frame_at((0.42, 1.0145, 0.0), (-1, 0, 0), (0, 0, 1))):  # a louvred door in its rear face
        box(pt, (-0.234, 1.03, 0.0), (0.234, 1.60, 0.0012), LIT, "gap", 0.0)
        box(pt, (-0.230, 1.034, 0.0), (0.230, 1.596, 0.008), LIT, "wall", 0.003, 2)
        with placed(pt, Matrix.Translation((0, 0, 0.008))):
            louvres(pt, 0.34, 1.08, 1.55, 12)
    with placed(pt, frame_at((0.235, 0.800, zt + 0.0016), (-0.97, -0.2, 0), (0.2, -0.97, 0))):  # the round yellow warning label
        decal(pt, 0.110, 0.090, [(0.5 + 0.485 * math.cos(a), 0.5 + 0.48 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 28, endpoint=False)], LIT, "caution")
    cyl(pt, (0.20, 0.52, zt + 0.003), 0.012, 0.006, "Z", METAL, "steel")


def build_right_shelf(pt: CabPainter) -> None:
    """The moulded side at the operator's right: a shelf with a flush door under it, and behind the door, where the shelf runs
    out, a face that leans outward and carries a slotted heater plate [PHOTO] 64380630."""
    zt, face, turn = C.LEDGE_Z, -1.315, 1.02
    wall = [(-side_x(float(y), zt) + 0.004, float(y)) for y in np.linspace(0.70, turn, 4)]
    slab(pt, [(-1.285, 0.66), (face, turn)] + wall[::-1], zt - 0.030, zt, "ledge", 0.010)
    slab(pt, [(-1.293, 0.66), (face - 0.008, turn), (-1.46, turn), (-1.46, 0.72)], L.FLOOR_Z, zt - 0.026, "wall", 0.004)
    low, high = (face - 0.008, 1.42), (-1.425, 1.655)
    out = -side_x(1.5, 1.72) + 0.004
    pt.moulding(curved([(low[0], L.FLOOR_Z, 0), (*low, 0.06), (*high, 0.05), (high[0] - 0.03, 1.69), (out, 1.71, 0), (out, L.FLOOR_Z, 0)], 0.03, 9), "XZ", turn, BACK, LIT, "wall", 0.006, 3)
    across = Vector((-1.285 - face, 0.66 - turn, 0)).normalized()  # toward the front: the operator's left as they face this side
    with placed(pt, frame_at((-1.3065, 0.835, 1.350), across * -1, (0, 0, 1))):
        box(pt, (-0.166, -0.216, 0.0), (0.166, 0.216, 0.0012), LIT, "gap", 0.0)
        box(pt, (-0.160, -0.210, 0.0), (0.160, 0.210, 0.004), LIT, "wall", 0.003, 2)
        box(pt, (0.085, 0.020, 0.003), (0.150, 0.075, 0.0055), LIT, "inside", 0.001)
        box(pt, (0.128, 0.024, 0.004), (0.146, 0.071, 0.0075), METAL, "steel", 0.001)
    lean = Vector((high[0] - low[0], 0, high[1] - low[1])).normalized()
    middle = Vector((low[0], 1.195, low[1])).lerp(Vector((high[0], 1.195, high[1])), 0.52)
    with placed(pt, frame_at(middle, (0, 1, 0), lean)):
        box(pt, (-0.118, -0.088, -0.002), (0.118, 0.088, 0.003), METAL, "steel", 0.001)
        flat(pt, -0.112, -0.082, 0.112, 0.082, 0.0036, METAL, "grille", (19 / 320, 0, 192 / 320, 1))  # seven whole slots, centred
        for x in (-0.106, 0.106):
            for y in (-0.078, 0.078):
                cyl(pt, (x, y, 0.004), 0.004, 0.003, "Z", METAL, "steel_bright")


def build_seat(pt: CabPainter) -> None:
    """The operator's seat: a thick cushion and a low back in teal cloth on a dark pan and post [PHOTO] 64380630."""
    cx, cy, top = C.SEAT

    pillow(pt, 0.255, 0.225, 0.095, 0.016, Matrix.Translation((cx, cy, top - 0.108)) @ Matrix.Rotation(math.radians(3), 4, "X"))
    lean = Matrix.Translation((cx, cy + 0.268, top + 0.02)) @ Matrix.Rotation(math.radians(90 - 12), 4, "X") @ Matrix.Translation((0, 0.19, 0))
    pillow(pt, 0.245, 0.200, 0.075, 0.014, lean, 0.010)
    box(pt, (cx - 0.235, cy - 0.20, top - 0.140), (cx + 0.235, cy + 0.215, top - 0.092), GLOSS, "seat_shell", 0.010, 2)
    box(pt, (cx - 0.045, cy + 0.20, top - 0.13), (cx + 0.045, cy + 0.33, top + 0.10), GLOSS, "seat_shell", 0.010)
    cyl(pt, (cx, cy, (L.FLOOR_Z + top - 0.14) / 2), 0.045, top - 0.14 - L.FLOOR_Z, "Z", GLOSS, "seat_shell")
    cyl(pt, (cx, cy, L.FLOOR_Z + 0.012), 0.150, 0.024, "Z", GLOSS, "seat_shell", r2=0.120)


def build_back_wall(pt: CabPainter) -> None:
    """The wall to the saloon: the cab door, a plain leaf with a window, and a large window beside it on the car's left. Both
    windows are where the saloon's photos show them (commons_4415888, 4415884) and are open; the glass belongs to the
    exterior. What hangs on the cab's side of the wall is in legacy_cab_back.py."""
    b, z0 = BACK, L.FLOOR_Z
    x0, x1, _, top = L.CAB_DOOR
    tops = [z for z in np.linspace(CEILING, z0, 9)]
    flank = [(side_x(b, z) + 0.004, float(z)) for z in tops]  # the wall's edge follows the car's side
    pt.moulding([(x0, z0), (x0, CEILING)] + [(-x, z) for x, z in flank], "XZ", b - 0.004, b + 0.02, LIT, "wall", 0.0)
    p0, p1, q0, q1 = C.WALL_WINDOW
    for lo, hi, bottom, head in ((x1, p0, z0, CEILING), (p0, p1, z0, q0), (p0, p1, q1, CEILING)):
        box(pt, (lo, b - 0.004, bottom), (hi, b + 0.02, head), LIT, "wall", 0.0)
    pt.moulding([(p1, z0), (p1, CEILING)] + flank, "XZ", b - 0.004, b + 0.02, LIT, "wall", 0.0)
    pt.frame(rounded_rect(p0 - 0.02, p1 + 0.02, q0 - 0.02, q1 + 0.02, 0.07, ARC), rounded_rect(p0 + 0.006, p1 - 0.006, q0 + 0.006, q1 - 0.006, 0.055, ARC), "XZ",
             b - 0.010, b + 0.034, GLOSS, "rubber")
    if top < CEILING:
        box(pt, (x0, b - 0.004, top), (x1, b + 0.02, CEILING), LIT, "wall", 0.0)
    for lo, hi, bottom, head in ((x0 - 0.035, x0, z0, top), (x1, x1 + 0.035, z0, top), (x0 - 0.035, x1 + 0.035, top, top + 0.035)):
        box(pt, (lo, b - 0.016, bottom), (hi, b + 0.004, head), LIT, "frame", 0.003)
    a, c, low, high = L.CAB_DOOR_WINDOW
    outer, hole = rounded_rect(x0 + 0.004, x1 - 0.004, z0, top - 0.004, 0.004, ARC), rounded_rect(a, c, low, high, 0.06, ARC)
    pt.frame(outer, hole, "XZ", b, b + 0.03, LIT, "wall")
    pt.frame(rounded_rect(a - 0.018, c + 0.018, low - 0.018, high + 0.018, 0.07, ARC), rounded_rect(a + 0.006, c - 0.006, low + 0.006, high - 0.006, 0.055, ARC),
             "XZ", b - 0.006, b + 0.034, GLOSS, "rubber")
    box(pt, (x1 - 0.075, b - 0.006, 1.90), (x1 - 0.035, b, 2.06), METAL, "steel", 0.002)
    lathe_at = frame_at((x1 - 0.055, b - 0.006, 2.01), (-1, 0, 0), (0, 0, 1))
    with placed(pt, lathe_at):
        lathe(pt, (0, 0, 0), [(0.012, 0), (0.010, 0.022), (0.022, 0.030), (0.024, 0.042), (0.014, 0.050)], METAL, "steel_bright")


def build_wall_fittings(pt: CabPainter) -> None:
    """On the wall left of the windshield: the mirror that looks back into the car, the yellow no-telephones triangle, and the
    black clamps of the sun shade's rods."""
    x, z = 0.020, 2.225
    y = lining_y(x, z)
    with placed(pt, frame_at((x, y + 0.045, z), (-0.985, 0.17, 0), (0.05, 0.24, 0.97))):
        pt.moulding(rounded_rect(-0.088, 0.088, -0.076, 0.076, 0.022, ARC), "XY", -0.018, 0.0, GLOSS, "soft_black", 0.006, 2)
        start = pt.mark()
        pt.bm.faces.new([pt.bm.verts.new((a, b, 0.0025)) for a, b in rounded_rect(-0.076, 0.076, -0.064, 0.064, 0.014, ARC)])
        pt.paint(start, "mirror", METAL)
        cyl(pt, (0.03, 0, -0.035), 0.012, 0.05, "Z", GLOSS, "black")
    x, z = 0.098, 2.355
    with placed(pt, frame_at((x, lining_y(x, z) + 0.0015, z), (-0.99, 0.02, 0), (0, 0.45, 0.89))):
        decal(pt, 0.080, 0.067, [(0.03, 0.02), (0.97, 0.02), (0.97, 0.15), (0.51, 0.975), (0.49, 0.975), (0.03, 0.15)], LIT, "phones")
    for z in (2.40, 2.475):
        x = -0.004
        y = lining_y(x, z)
        cyl(pt, (x, y + 0.030, z), 0.022, 0.050, "X", GLOSS, "black")
        cyl(pt, (x, y + 0.012, z), 0.016, 0.030, "Y", GLOSS, "soft_black")


VISOR = ((-0.075, 2.66), (-1.165, 2.63), 0.27)  # the film's two lower corners (x, z), raised, and its height. [VIDEO] VJwRmwJ-pRo,
# 412 s: the glass is clear up to z 2.65, measured by the mirror and the foot of the rod


def build_visor(car: Car, pt: CabPainter) -> None:
    """The sun shade: a wide sheet of amber film on two steel rods, that slides up and down in front of the pane.
    [PHOTO] 64380630 shows it pulled down over a parked train's glass; here it is pushed up, as on the 2016 ride in car
    1267, where it does not show in front of the track."""
    (xa, za), (xb, zb), high = VISOR
    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()
    cols = 7
    grid = []
    for j in range(3):
        row = []
        for i in range(cols):
            t = i / (cols - 1)
            x, z = xa + (xb - xa) * t, za + (zb - za) * t + high * j / 2
            row.append((bm.verts.new((x, lining_y(x, z) + 0.055, z)), (t, j / 2)))
        grid.append(row)
    for j in range(2):
        for i in range(cols - 1):
            four = (grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i])
            face = bm.faces.new([v for v, _ in four])
            for loop, (_, at) in zip(face.loops, four):
                loop[uv].uv = at
    car.add("sun_visor", bm, ["cab_visor"], car.cab, smooth=40)
    for x in (xa + 0.012, xb - 0.012):
        lo, hi = 2.36, 2.93
        a, b = (Vector((x, lining_y(x, z) + 0.060, z)) for z in (lo, hi))
        pt.tube([a, b], 0.006, METAL, "steel_bright", 14, bend=None)  # [VIDEO] HNHk4_G7FZ4, 72 s
        for p in (a, b):
            y = lining_y(x, p.z)
            box(pt, (x - 0.008, y, p.z - 0.008), (x + 0.008, y + 0.068, p.z + 0.008), GLOSS, "soft_black", 0.003)


# ---------------------------------------------------------------- light and checks

VIEWS = [Vector(EYE) + Vector(d) for d in ((0, 0, 0), (0.25, 0, 0), (-0.2, 0, 0), (0, 0.3, 0.1), (0, -0.2, 0.1), (0, 0, 0.35), (0, 0, -0.3), (0.1, -0.35, -0.1))]
VIEWS += [Vector(v) for v in ((0.0, 2.0, 2.4), (0.5, 1.5, 2.3), (-0.4, 1.7, 1.9), (-0.05, 1.99, 2.45), (-1.1, 1.9, 2.3), (0.9, 1.8, 2.5), (0.3, 1.3, 1.4))]
VIEWS += [Vector(v) for v in ((-1.2, 0.54, 1.62), (-0.5, 0.54, 1.70))]  # the free camera over the door buttons: the wall under the right window


def spread_over(face, rng: np.random.Generator) -> list:
    """Points all over a face, one for about every 1.5 cm square: a large face may show only as a strip between two parts."""
    corners, spots = [v.co for v in face.verts], []
    for b, c in zip(corners[1:], corners[2:]):
        a = corners[0]
        count = min(600, 6 + int((b - a).cross(c - a).length / 2 / 0.015 ** 2))
        for u, v in rng.random((count, 2)):
            if u + v > 1:
                u, v = 1 - u, 1 - v
            spots.append(a + (b - a) * u + (c - a) * v)
    return spots


def drop_hidden_faces(body: bpy.types.Object, views: list = VIEWS) -> int:
    """Delete the faces nobody in the cab can see, from any of VIEWS: backs, undersides, what stands against a wall. They would
    only take bytes and texels."""
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bm.normal_update()
    tree, rng = BVHTree.FromBMesh(bm), np.random.default_rng(3)

    def seen(face) -> bool:
        middle, n = face.calc_center_median(), face.normal
        spots = [middle] + [middle.lerp(v.co, 0.92) for v in face.verts] + [middle.lerp(e.verts[0].co.lerp(e.verts[1].co, 0.5), 0.6) for e in face.edges]
        spots += spread_over(face, rng)
        for view in views:
            for spot in spots:
                way = view - spot
                if way.dot(n) <= 1e-5:
                    continue
                far = way.length
                if tree.ray_cast(spot + n * 2e-4, way / far, far)[0] is None:
                    return True
        return False
    gone = [f for f in bm.faces if not seen(f)]
    bmesh.ops.delete(bm, geom=gone, context="FACES")
    bm.to_mesh(body.data)
    bm.free()
    return len(gone)


def texel_share(c: Vector) -> float:
    """How finely the lightmap covers a face: less with its distance from the eye. The console's own print is not in the
    lightmap alone, so it needs no more than its light."""
    return max(0.08, min(1.0, (0.9 / max(0.3, (c - Vector(EYE)).length)) ** 2))


def bake_cab(car: Car, body: bpy.types.Object, lamp_at: tuple = C.LAMP_AT, texels=texel_share) -> None:
    """Bake the lamp's and a faint sky's light into a lightmap on UV 2. It holds the light alone, so that
    the words on the console stay sharp: sim/src/legacyCab.js multiplies the colours by it."""
    scene = bpy.context.scene
    engine, world = scene.render.engine, scene.world
    scene.render.engine, scene.cycles.device = "CYCLES", "CPU"
    hidden = [o for o in car.objects() if o.type == "MESH" and o is not body and not o.hide_render]
    for o in hidden:
        o.hide_render = True
    sky = bpy.data.worlds.new("cab_bake_sky")
    sky.use_nodes = True
    background = next(n for n in sky.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs[0].default_value, background.inputs[1].default_value = (0.75, 0.78, 0.82, 1), 0.30
    scene.world = sky
    lamp = bpy.data.objects.new("cab_bake_lamp", bpy.data.lights.new("cab_bake_lamp", "AREA"))
    lamp.data.energy, lamp.data.size, lamp.data.color = 12.0, 0.15, (1.0, 0.90, 0.77)
    lamp.location = (lamp_at[0], lamp_at[1], lamp_at[2] - 0.01)
    scene.collection.objects.link(lamp)
    try:
        lightmap_uv(body, margin=0.0025, weight=texels, min_used=0.2)
        path = WORK / "tex" / f"{car.root.name}_cab_body.jpg"
        bake_pass(body, path.with_name(path.stem + "_light.exr"), LIGHTMAP_PX, BAKE_SAMPLES, colour=False)
        light = read_exr(path.with_name(path.stem + "_light.exr")).mean(axis=2)
        level = float(np.percentile(light[light > 1e-4], 90))
        image = compose_lightmap(path, LIGHT_TARGET / level, blur=2, light_only=True)
        for i, mat in enumerate(body.data.materials):
            new = mat.copy()
            new.name = f"{mat.name}_baked"
            nodes = new.node_tree
            node, uv = nodes.nodes.new("ShaderNodeTexImage"), nodes.nodes.new("ShaderNodeUVMap")
            node.image, uv.uv_map = image, "lightmap"
            nodes.links.new(uv.outputs["UV"], node.inputs["Vector"])
            bsdf = next(n for n in nodes.nodes if n.type == "BSDF_PRINCIPLED")
            nodes.links.new(node.outputs["Color"], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = 1.0
            new["baked_light"] = LIGHT_RANGE
            body.data.materials[i] = new
        log(f"baked cab_body: {LIGHTMAP_PX} px, light level {level:.3f}")
    finally:
        bpy.data.objects.remove(lamp, do_unlink=True)
        scene.world = world
        bpy.data.worlds.remove(sky)
        for o in hidden:
            o.hide_render = False
        scene.render.engine = engine


def check_cab(car: Car, body: bpy.types.Object) -> None:
    """Everything stays inside the shell, and the operator sees the track over the console."""
    pts = np.array([v.co for v in body.data.vertices])
    nose = np.where(pts[:, 1] < 1.0, pts[:, 1] - L.nose_depth(pts[:, 0], pts[:, 2]), 1.0)
    side = L.half_width(pts[:, 2]) - np.abs(pts[:, 0])
    out = {(round(x, 1), round(y, 1), round(z, 1)): round(float(min(a, b)), 3) for (x, y, z), a, b in zip(pts.tolist(), nose - 0.012, side - 0.02) if min(a, b) < 0}
    for at, depth in sorted(out.items(), key=lambda q: q[1])[:12]:
        log(f"a cab part reaches into the shell near {at}: {depth} m")
    assert LOOSE or not out, "cab parts reach into the shell"
    eye, (hood_y, hood_z) = EYE, C.HOOD_EDGE
    down = math.degrees(math.atan2(eye[2] - hood_z, eye[1] - hood_y))
    log(f"the operator sees the track from {eye[2] / math.tan(math.radians(down)) - eye[1]:.1f} m ahead of the nose over the console")
    count = sum(len(p.vertices) - 2 for p in body.data.polygons)
    log(f"cab_body: {count:,} triangles")
    assert count < TRIANGLES


def build_cab(car: Car, bake: bool = True) -> None:
    if not (WORK / "tex" / "cab.jpg").exists():
        subprocess.run(["python3", str(Path(__file__).with_name("legacy_cab_atlas.py"))], check=True)
    add_materials(car)
    lining = build_lining(car)
    pt = CabPainter()
    for part in (build_window_frames, build_floor_and_ceiling, build_ledge, build_left_cabinet, build_right_shelf, build_seat, build_back_wall, build_back_details,
                 build_wall_fittings):
        part(pt)
    build_visor(car, pt)
    build_console(car, pt)
    body = car.add("cab_body", pt.bm, SLOTS, car.cab, smooth=45)
    for o in (body, lining):
        o.data.uv_layers[0].name = "UVMap"
    lining.data.polygons.foreach_set("use_smooth", [True] * len(lining.data.polygons))
    lining.data.set_sharp_from_angle(angle=math.radians(40))
    with bpy.context.temp_override(active_object=body, object=body, selected_objects=[body, lining], selected_editable_objects=[body, lining]):
        bpy.ops.object.join()
    log(f"cab_body: dropped {drop_hidden_faces(body)} faces no one sees")
    grain(body.data)
    try:
        from legacy_nose import add_wiper
    except ImportError:
        log("no wiper: legacy_nose.py is not there yet")
    else:
        bm = bmesh.new()
        add_wiper(bm, 0)
        car.add("cab_wiper", bm, ["black_trim"], car.cab)
    check_cab(car, body)
    if bake:
        bake_cab(car, body)
    pt.movers.split(car, body)


# ---------------------------------------------------------------- the cab alone, to look at

PHOTO_CAMERA = ((-0.05, 1.99, 2.45), 63.6)  # where 64380630 was taken from, and its horizontal view


def main() -> None:
    from fotf_parts import aim, render, setup_render
    args = sys.argv[sys.argv.index("--") + 1:]
    out = C.ROOT / args[args.index("--out") + 1]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    car = Car("legacy_a_car", "Cab", (0, 0, 0), {}, True)
    build_cab(car, "--no-bake" not in args)
    legacy_parts.finish_materials()
    cam = setup_render()
    scene = bpy.context.scene
    lamp = bpy.data.objects.new("lamp", bpy.data.lights.new("lamp", "POINT"))
    lamp.data.energy, lamp.location = 12, C.LAMP_AT[:2] + (2.85,)
    scene.collection.objects.link(lamp)
    eye = Vector(EYE)
    views = {"eye": (eye, eye + Vector((0, -10, 0)), 86), "console": (eye, Vector((-0.70, 0.80, 1.90)), 70), "left": (eye, Vector((0.4, 0.6, 1.9)), 80),
             "right": (eye, Vector((-1.6, 1.0, 1.9)), 80), "back": (eye + Vector((0, -0.3, 0)), Vector((0.1, 2.2, 2.0)), 90)}
    if "--no-bake" not in args:
        show_colour_under_light(car.objects())
    for o in car.objects():
        o.hide_render = o.name.startswith("cab_lamps")  # the game's picture; without it the unlit caps show
    for name, (at, to, view) in views.items():
        aim(cam, at, to, view)
        render(out / f"{name}.png")
    at, view = PHOTO_CAMERA
    pose = np.load(C.ROOT / "data/legacy/refs/cab/pose.npz") if (C.ROOT / "data/legacy/refs/cab/pose.npz").exists() else None
    if pose is not None:
        scene.render.resolution_x, scene.render.resolution_y = 1280, 960
        cam.data.sensor_width, cam.data.lens = 36.0, 36.0 * float(pose["f"]) / 1920
        cam.matrix_world = Matrix([list(row) for row in pose["camera"]])
        render(out / "photo.png")
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "cab.blend"))


if __name__ == "__main__":
    main()
