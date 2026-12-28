"""The legacy car's body behind the nose: the aluminium shell, windows, roof fittings, car numbers and plain ends.

Imported by build_legacy_car.py. Shapes and places are in legacy_layout.py. What the photos show:
  commons_197009881 (line scan)  thin dark rubbers round the glass, nearly flush; the pair's corners are round only outside;
                                 the amber lamp by the plain end; the grab rail ahead of the doorway next to the cab
  commons_148160585 (a B car's end on a trailer)  the end wall set back inside a frame, brown with brake dust; black rubber
                                 tubes up both sides of the doorway and across its top; five pale paddles on each edge
  commons_85416008, commons_68330892  the riveted gutter, two low aerials behind the cab, hatches
"""
from __future__ import annotations

import math
from collections.abc import Callable

import bmesh
import bpy
import numpy as np

import legacy_layout as L
import legacy_paint as paint
from fotf_fittings import number_material
from legacy_parts import dark_below_floor
from legacy_shapes import Smooth
from fotf_parts import (Car, add_box, add_cyl, apply_modifiers, body_slot, boolean_cut, end_rounding, extrude_section, flank_sheet, frame,
                        livery_uvs, mirror_x, prism, rect, roof_uvs, rounded, section_face, shade_smooth)

SLOTS = ["livery", "roof_white", "underframe", "black_trim", "end_metal", "doorway_rim", "shell_inner"]  # shell_inner last for Solidify
END_R = 0.04
# The rods that close the gap between two cars. [SCAN] of the C1 train, both of its ends: the
# two edges of one end stand half a step apart, so that they mesh with the next car's whichever way it is turned
RODS_HIGH, RODS_LOW = (1.18, 1.455, 1.73, 2.005, 2.27), (1.045, 1.32, 1.60, 1.88, 2.142)
RODS_Z = {("front", 1): RODS_HIGH, ("front", -1): RODS_LOW, ("rear", 1): RODS_LOW, ("rear", -1): RODS_HIGH}
ROD_REACH = 0.21
SIDES = ((1, "left"), (-1, "right"))


def add_rod(bm: bmesh.types.BMesh, x: float, y: float, z: float, facing: int, reach: float, blade_mat: int, holder_mat: int, near: bool = False) -> None:
    """One rod: a flat paddle on edge, broad behind and narrower at its round tip, waisted where a bolted cast holder grips it [SCAN].
    near: one the camera comes close to, with bolts and more corners."""
    neck = 0.072
    half = [(0.026, 0.013), (neck - 0.022, 0.012), (neck, 0.0235), (reach - 0.016, 0.0165), *([(reach - 0.005, 0.012)] if near else []), (reach, 0.005)]
    line = [(y + facing * d, z + dz) for d, dz in half + [(d, -dz) for d, dz in reversed(half)]]
    prism(bm, line, "YZ", x - 0.0085, x + 0.0085, blade_mat)
    a, c = sorted((y - facing * 0.004, y + facing * 0.034))  # 4 mm past the end's raised edge
    add_box(bm, (x - 0.017, a, z - 0.028), (x + 0.017, c, z + 0.028), holder_mat)
    for dz in (-0.017, 0.017) if near else ():
        add_cyl(bm, (x + math.copysign(0.018, x), y + facing * 0.013, z + dz), 0.0055, 0.006, "X", holder_mat, 6)


def corner_outline(y0: float, y1: float, z0: float, z1: float, radii: tuple[float, float, float, float], seg: int = 5) -> list[tuple[float, float]]:
    """An anticlockwise (y, z) rectangle with its own radius at each corner: lower front, lower rear, upper rear, upper front.
    Points up the long edges let it bend with the side."""
    out = []
    corners = ((y0, z0, 1, 1), (y1, z0, -1, 1), (y1, z1, -1, -1), (y0, z1, 1, -1))
    for (y, z, sy, sz), r in zip(corners, radii):
        arc = [(y + sy * r * (1 - math.cos(a)), z + sz * r * (1 - math.sin(a))) for a in np.linspace(0, math.pi / 2, seg + 1)]
        out += arc if sy * sz > 0 else arc[::-1]
    dense = []
    for i, p in enumerate(out):
        q = out[(i + 1) % len(out)]
        n = 6 if abs(q[1] - p[1]) > 0.4 else 1
        dense += [(p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n) for k in range(n)]
    return dense


def side_bands(bm: bmesh.types.BMesh, rings: list[tuple[list[tuple[float, float]], float]], side: int, mats: list[int]) -> None:
    """Bands between (y, z) outlines of equal length laid on the side, each `lift` off the skin."""
    loops = [[bm.verts.new((side * (float(L.half_width(z)) + lift), y, z)) for y, z in line] for line, lift in rings]
    for a, b, mat in zip(loops[:-1], loops[1:], mats):
        for i in range(len(a)):
            quad = (a[i - 1], a[i], b[i], b[i - 1])
            bm.faces.new(quad if side > 0 else quad[::-1]).material_index = mat


def build_shell(car: Car, y0: float, y1: float, front_wall: bool, doors: tuple[float, ...], frames: tuple) -> None:
    bm = bmesh.new()
    rings = end_rounding(END_R)
    if front_wall:
        inward = rings[::-1]
        face = section_face(bm, y0, inward[0][1])
        for i, ((d, s), (_, p)) in enumerate(zip(inward[1:], inward[:-1])):
            face = extrude_section(bm, face, y0 + d, s / p, keep=i == 0)
    else:
        face = section_face(bm, y0)
        first = face
    face = extrude_section(bm, face, y1 - END_R, keep=not front_wall)
    for (d, s), (_, p) in zip(rings[1:], rings[:-1]):
        face = extrude_section(bm, face, y1 - d, s / p)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if not front_wall:  # open toward the nose
        bmesh.ops.delete(bm, geom=[first], context="FACES_ONLY")
    for f in bm.faces:
        at = f.calc_center_median().y
        wall = abs(f.normal.y) > 0.9 and (at > y1 - 0.01 or (front_wall and at < y0 + 0.01))
        rim = abs(f.normal.y) > 0.15 and abs(f.normal.x) < 0.5 and f.normal.z < 0.5  # the rounded foot of an end
        f.material_index = SLOTS.index("underframe") if wall else SLOTS.index("end_metal") if rim else body_slot(SLOTS, f.normal)  # [PHOTO] cars 1502, 1700 and 1878: nearly black in service
    uncut = Smooth(bm)
    shell = car.add("body_shell", bm, SLOTS)
    solid = shell.modifiers.new("shell thickness", "SOLIDIFY")
    solid.thickness, solid.offset, solid.material_offset = L.SHELL, -1.0, len(SLOTS)
    apply_modifiers(shell)
    outside = {i for f in shell.data.polygons if f.material_index != SLOTS.index("shell_inner") for i in f.vertices}
    for v in shell.data.vertices:  # at the ends' rounded foot the thickness would push the inner face out through the wall
        if v.index not in outside:
            v.co.y = min(v.co.y, y1 - 0.008) if not front_wall else min(max(v.co.y, y0 + 0.008), y1 - 0.008)

    bm = bmesh.new()
    trim = SLOTS.index("black_trim")
    for a, b in frames:
        lap = L.FRAME_LAP
        prism(bm, rounded(rect(a + lap, b - lap, L.WINDOW_Z[0] + lap, L.WINDOW_Z[1] - lap), 0.02, 2), "YZ", -2.0, 2.0, trim)
    for c in doors:
        prism(bm, doorway_outline(c), "YZ", -2.0, 2.0, trim)  # [PHOTO] 372 at Richmond, Millbrae, commons_10612237: the opening's own side is all black
    for wall, there in ((y0, front_wall), (y1, True)):
        if there:  # the passage to the next car
            prism(bm, rect(-L.END_DOOR_HALF, L.END_DOOR_HALF, *L.END_DOOR_Z), "XZ", wall - 0.3, wall + 0.3, trim)
    cutters = car.add("flank_cutters", bm, SLOTS)
    boolean_cut(shell, cutters)
    bpy.data.objects.remove(cutters, do_unlink=True)
    shell.data.validate()  # the cut can leave a doubled face
    dark_below_floor(shell.data, SLOTS, "underframe")
    shade_smooth(shell.data, 40)
    uncut.lay_on(shell.data, {SLOTS.index("livery"), SLOTS.index("roof_white")})


def doorway_outline(c: float, grow: float = 0.0) -> list[tuple[float, float]]:
    """The hole for a doorway's two leaves: square at the threshold, round at the top."""
    h, r = L.DOORWAY_HALF + grow, L.DOORWAY_R + grow
    z0, z1 = L.DOOR_Z[0], L.DOOR_Z[1] + grow
    top = [(c + h - r + r * math.cos(a), z1 - r + r * math.sin(a)) for a in np.linspace(0, math.pi / 2, 6)]
    return [(c - h, z0), (c + h, z0), *top, *[(2 * c - y, z) for y, z in reversed(top)]]


def stand_dense(line: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The same line with points up its two long edges, so that it bends with the side."""
    out = [line[0]]
    for p, q in zip(line, line[1:]):
        n = 10 if abs(q[1] - p[1]) > 0.4 else 1
        out += [(p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n) for k in range(1, n + 1)]
    return out


def paint_shell(car: Car, start: float, length: float) -> None:
    mesh = car.col.objects["body_shell"].data
    livery_uvs(mesh, SLOTS.index("livery"), start, length)
    roof_uvs(mesh, SLOTS.index("roof_white"), start, length)


def build_windows(car: Car, frames: tuple, alone: int = 0) -> None:
    """The windows of a side; the first `alone` of them stand by themselves and are round at every corner."""
    w, r, q = L.WINDOW_FRAME_W, L.WINDOW_R, 0.008
    for side, name in SIDES:
        bm = bmesh.new()
        for i, (a, b) in enumerate(frames):
            def line(d: float) -> list[tuple[float, float]]:
                big, small = max(r - d, 0.02), max(q - d, 0.004)
                front, rear = (big, big) if i < alone else (big, small) if (i - alone) % 2 == 0 else (small, big)  # round only at the pair's outer corners
                return corner_outline(a + d, b - d, L.WINDOW_Z[0] + d, L.WINDOW_Z[1] - d, (front, rear, rear, front))
            side_bands(bm, [(line(0.0), 0.0), (line(0.004), 0.006), (line(w - 0.006), 0.007), (line(w), -0.004)], side, [0, 0, 0])
            if alone and i == 0:  # the C car's cab window opens: its pane lies deep in a pale reveal [PHOTO] car 372, the Millbrae C train
                side_bands(bm, [(line(w), -0.004), (line(w + 0.004), -0.030), (line(w + 0.024), -0.032), (line(w + 0.030), -0.036)], side, [2, 2, 0])
                side_bands(bm, [(line(w + 0.030), -0.036), (line(-0.010), -0.036)], side, [0])  # its back, dark: from the cab the frame showed as a thin arc past the cab's own
                v = w + 0.027
                flank_sheet(bm, a + v, b - v, L.WINDOW_Z[0] + v, L.WINDOW_Z[1] - v, -0.0345, side, 1, 0.02)
                continue
            flank_sheet(bm, a + w - 0.003, b - w + 0.003, L.WINDOW_Z[0] + w - 0.003, L.WINDOW_Z[1] - w + 0.003, -0.005, side, 1, 0.02)
        car.add(f"windows_{name}", bm, ["rubber", "glass_side", *(["doorway_rim"] if alone else [])], smooth=50)


def lean_in(verts: list) -> None:
    """Lean parts of a doorway in with the skin over the side: straight on, open leaves came out through it."""
    for v in verts:
        v.co.x -= np.sign(v.co.x) * float(L.roof_lean(v.co.z))


def build_side_fittings(car: Car, doors: tuple[float, ...], y0: float, y1: float, cab: bool) -> None:
    """The gutter, the grab rail, the T-handle recesses, small covers in the skirt, and rubbers round the doorways."""
    bm = bmesh.new()
    leaning = set()
    for side, _ in SIDES:
        x, z = L.ROOF_LINE[0]
        lo, hi = sorted((side * (x - 0.03), side * (x + 0.012)))
        add_box(bm, (lo, y0 + 0.01, z + 0.016), (hi, y1 - 0.01, z + 0.036), 2)  # the riveted gutter
        for c in doors:
            # [PHOTO] commons_10612237: a pale frame stands proud round the opening in a dark joint, and a black seal lines the gap to the leaves
            rings = ((0.025, 0.001, 1), (0.021, 0.004, 2), (0.018, 0.007, 2), (0.003, 0.007, 2), (-0.001, 0.002, 2), (None, 0, 0), (0.002, -0.036, 1), (-0.013, -0.040, 1), (-0.013, -0.043, 1))
            for (ga, la, _), (gb, lb, mat) in zip(rings, rings[1:]):
                if ga is None or gb is None:  # the frame ends here and the seal begins
                    continue
                rows = []
                for g, lift in ((ga, la), (gb, lb)):
                    line = [p for p in stand_dense(doorway_outline(c, g)[1:])]
                    rows.append([bm.verts.new((side * (float(L.half_width(z)) + lift + (0.003 if L.roof_lean(z) > 0 and lift > 0 else 0) + (float(L.leaf_forward(z)) if lift < 0 else 0)), y, z)) for y, z in line])
                for i in range(1, len(rows[0])):  # not along the threshold
                    quad = (rows[0][i - 1], rows[0][i], rows[1][i], rows[1][i - 1])
                    f = bm.faces.new(quad if side > 0 else quad[::-1])
                    f.material_index = mat
                    leaning.update(quad)
            # the dark track space over the inner head: without it one looks over the head into the saloon
            flank_sheet(bm, c - L.DOORWAY_HALF, c + L.DOORWAY_HALF, L.DOOR_HEAD_Z + 0.002, L.DOOR_Z[1] + 0.012, -L.DOOR_RECESS - 0.038, side, 1, 0.002)
            hx = side * (float(L.half_width(0.97)) + 0.004)
            add_box(bm, (min(hx, hx - side * 0.08), c - 0.72, 0.955), (max(hx, hx - side * 0.08), c + 0.72, L.FLOOR_Z - 0.006), 0)  # threshold, clear of the hole's edge above it and the floor sheet below
            sx = side * float(L.half_width(0.6))
            add_box(bm, (min(sx, sx + side * 0.006), c - 0.36, 0.572), (max(sx, sx + side * 0.006), c - 0.105, 0.641), 2)
            for k in range(8):  # the bolts of the threshold's strip [SCAN]
                add_cyl(bm, (side * (float(L.half_width(0.97)) + 0.005), c - 0.63 + k * 0.18, 0.970), 0.007, 0.006, "X", 0, 5)
        # the outside door release and its rail stand between the doorways: on the car's right behind the front one, on its left ahead
        # of the rear one [PHOTO] commons 49273470 and the Richmond yard C car
        c, way = (doors[-1], -1) if side > 0 else (doors[0], 1)
        sx = side * float(L.half_width(0.6))
        add_box(bm, (min(sx, sx + side * 0.004), c + way * 0.78 - 0.15, 0.542), (max(sx, sx + side * 0.004), c + way * 0.78 + 0.15, 0.658), 1)
        y, za, zb = c + way * 0.775, 1.114, 2.091
        # [SCAN] one bar that follows the skin, on two brackets; the other doorway has none (kD9Wks3bZSM 3:30, commons_61372032)
        rings = [[bm.verts.new((side * (float(L.half_width(z)) + 0.036) + 0.011 * np.cos(t), y + 0.011 * np.sin(t), z))
                  for t in np.arange(8) * np.pi / 4] for z in np.linspace(za, zb, 11)]
        bar = [bm.faces.new(rings[0][::-1]), bm.faces.new(rings[-1])]
        bar += [bm.faces.new((p[k - 1], p[k], q[k], q[k - 1])) for p, q in zip(rings, rings[1:]) for k in range(8)]
        for f in bar:
            f.material_index = 2
        for z in (za + 0.05, zb - 0.05):
            xa = float(L.half_width(z))
            add_box(bm, (min(side * xa, side * (xa + 0.036)), y - 0.012, z - 0.012), (max(side * xa, side * (xa + 0.036)), y + 0.012, z + 0.012), 2)
    lean_in(leaning | {v for f in bm.faces if f.material_index == 1 for v in f.verts})
    uv = bm.loops.layers.uv.verify()
    for loop in (loop for f in bm.faces if f.material_index == 2 for loop in f.loops):  # in the same metal and light as the side
        loop[uv].uv = paint.swatch_uv("metal")
    car.add("side_fittings", bm, ["steel", "rubber", "livery_detail"], smooth=35)


def build_door_lamps(car: Car, wall: float) -> None:
    """The amber lamps at the car's X end, one a side: lit while a door is open. "Two amber lights mounted on either side of the
    car's X-end" (Book 86); the line scan of a C1 train in 2017 shows none at a B car's Y end. wall: that end wall's y."""
    for side, name in SIDES:
        bm = bmesh.new()
        y, z = wall - 0.186, 2.86
        x = side * float(L.half_width(z))
        add_cyl(bm, (x + side * 0.004, y, z), 0.050, 0.010, "X", 0, 20)
        bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=6, radius=0.036)
        new = [v for v in bm.verts if v.co.length < 0.0365]
        for f in {f for v in new for f in v.link_faces}:
            f.material_index = 1
        for v in new:
            v.co = (x + side * 0.006 + v.co.x * 0.7, y + v.co.y, z + v.co.z)
        car.add(f"door_lamps_{name}", bm, ["chrome", f"door_lamp_{name}"], smooth=45)


def build_roof(car: Car, y0: float, y1: float, cab: bool) -> None:
    bm = bmesh.new()
    if cab:  # [SCAN] two aerials behind the cab: a round one and a low box
        add_box(bm, (-0.13, 2.40, L.ROOF_Z - 0.02), (0.13, 2.72, L.ROOF_Z + 0.012), 1)
        add_cyl(bm, (0.0, 2.56, L.ROOF_Z + 0.045), 0.055, 0.22, "X", 0, 14)
        add_box(bm, (-0.065, 4.98, L.ROOF_Z - 0.02), (0.065, 5.36, L.ROOF_Z + 0.008), 1)  # [PHOTO] 68330892: the box stands on a plate
        prism(bm, rounded([(5.09, L.ROOF_Z), (5.24, L.ROOF_Z), (5.22, L.ROOF_Z + 0.055), (5.11, L.ROOF_Z + 0.055)], 0.015, 2), "YZ", -0.05, 0.05, 2)
    for y in (y0 + 2.2, y1 - 2.2):  # riveted hatches [PHOTO] commons_85416008
        xs = np.linspace(0.35, 0.75, 7).tolist()
        top = [(x, float(L.roof_z(x)) + 0.010) for x in xs]  # it bends with the roof
        prism(bm, top + [(x, z - 0.020) for x, z in reversed(top)], "XZ", y - 0.12, y + 0.12, 1)
    car.add("roof_fittings", bm, ["paddle", "roof_white", "doorway_rim"], smooth=40)


# ---------------------------------------------------------------- numbers

def number_quads(bm: bmesh.types.BMesh, uv: bmesh.types.BMLayerItem, side: int, y0: float, y1: float, z0: float, z1: float, v0: float, u1: float,
                 half: Callable[[float, float], float]) -> None:
    """One flank's number between y0 and y1: u 0..u1 to the reader's right, v0 its row of the picture; half(y, z) = |x|."""
    ys, zs = np.linspace(y0, y1, 13), sorted({z0, z1, 1.55, (1.55 + z1) / 2})
    grid = [[bm.verts.new((side * (float(half(y, z)) + 0.0062), y, z)) for y in ys] for z in zs]
    for i in range(len(zs) - 1):
        for j in range(len(ys) - 1):
            quad = (grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j])
            f = bm.faces.new(quad if side > 0 else quad[::-1])
            for loop in f.loops:
                along = (loop.vert.co.y - y0) / (y1 - y0)
                loop[uv].uv = ((along if side > 0 else 1 - along) * u1, v0 + 0.5 * (loop.vert.co.z - z0) / (z1 - z0))


def build_numbers(car: Car, number: str, kind: str, y0: float, y1: float) -> None:
    side_img, roof_img = paint.numbers(number, kind)
    car.mats["car_number"], car.mats["roof_number"] = number_material("car_number", side_img), number_material("roof_number", roof_img)
    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()
    skin = lambda y, z: L.half_width(z)  # noqa: E731
    small = (1.505, 1.64)  # digits 0.107 m tall on the plate at a plain end
    for side, _ in SIDES:
        if kind == "a":  # large digits on the nose's side, no letter
            number_quads(bm, uv, side, 0.80, 1.72, 1.47, 1.678, 0.5, 0.775, lambda y, z: L.nose_side(y, z))
        else:
            at = L.C_PLATE[0] if kind == "c" else y0 + 0.03
            number_quads(bm, uv, side, at, at + 0.48, *small, 0.5, 1.0, skin)
        number_quads(bm, uv, side, y1 - 0.51, y1 - 0.03, *small, 0.0, 1.0, skin)
    car.add("car_number_panels", bm, ["car_number"], smooth=60)

    if kind == "c":  # [PHOTO] car 372: no number on its roof
        return
    w, h, y = 2.05, 0.62, (y0 + 1.35 if kind == "a" else y0 + 0.55)  # [PHOTO] across most of the roof, by the cab or the Y end
    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()
    xs = sorted({*np.linspace(-w / 2, w / 2, 5).tolist(), *[s * x for x, _ in L.ROOF_LINE if x < w / 2 for s in (1, -1)]}, reverse=True)
    rows = [[bm.verts.new((float(x), y + dy, float(L.roof_z(x)) + 0.006)) for x in xs] for dy in (h / 2, -h / 2)]
    for i in range(len(xs) - 1):
        f = bm.faces.new((rows[0][i], rows[0][i + 1], rows[1][i + 1], rows[1][i]))
        f.normal_update()
        if f.normal.z < 0:
            f.normal_flip()
        for loop in f.loops:
            loop[uv].uv = ((w / 2 - loop.vert.co.x) / w * 0.784, (y + h / 2 - loop.vert.co.y) / h)
    car.add("roof_number_panel", bm, ["roof_number"])


# ---------------------------------------------------------------- a plain end

def build_plain_end(car: Car, wall: float, facing: int) -> None:
    def span(a: float, b: float) -> tuple[float, float]:
        return tuple(sorted((wall + facing * a, wall + facing * b)))

    tag = "rear" if facing > 0 else "front"
    bm = bmesh.new()  # the sliding door in the passage, two leaves, set back in the wall
    inside = -(L.SHELL + 0.02)
    z0, z1 = L.END_DOOR_Z
    x0, x1, w0, w1 = L.END_DOOR_WINDOW
    for side, _ in SIDES:
        leaf = mirror_x(rounded(rect(0.004, L.END_DOOR_HALF + 0.02, z0, z1 + 0.02), 0.01, 3), side)
        hole = mirror_x(rounded(rect(x0, x1, w0, w1), 0.05, 3), side)
        frame(bm, leaf, hole, "XZ", *span(inside, inside + 0.03), 0)
        pane = bm.faces.new([bm.verts.new((x, wall + facing * (inside + 0.015), z)) for x, z in mirror_x(rounded(rect(x0 - 0.004, x1 + 0.004, w0 - 0.004, w1 + 0.004), 0.05, 3), side)])
        pane.material_index = 1
        pane.normal_update()
        if pane.normal.y * facing < 0:
            pane.normal_flip()
    car.add(f"end_door_{tag}", bm, ["door_inside", "glass_side"])

    bm = bmesh.new()
    for side, _ in SIDES:
        for z in RODS_Z[tag, side]:
            add_rod(bm, side * (float(L.half_width(z)) - 0.05), wall, z, facing, ROD_REACH, 0, 5)
        zs = np.linspace(L.SILL_Z + 0.037, 2.93, 12)  # the brown bolted strip up the edge, wider at its foot [PHOTO] 67894527
        wide = lambda z: 0.17 - 0.08 * (z - zs[0]) / (zs[-1] - zs[0])  # noqa: E731
        edge = [(side * (float(L.half_width(z)) - d), float(z)) for z, d in [(z, 0.045) for z in zs] + [(z, 0.045 + wide(z)) for z in zs[::-1]]]
        prism(bm, edge, "XZ", *span(-0.01, 0.03), 2)
        for z in np.linspace(zs[0] + 0.08, zs[-1] - 0.06, 7):
            add_cyl(bm, (side * (float(L.half_width(z)) - 0.030 - wide(z)), wall + facing * 0.032, float(z)), 0.010, 0.010, "Y", 5, 4)
        add_cyl(bm, (side * 0.735, wall + facing * 0.115, 1.93), 0.105, 1.96, "Z", 1, 18)
        add_box(bm, (min(side * 0.64, side * 0.83), span(0, 0.09)[0], 0.96), (max(side * 0.64, side * 0.83), span(0, 0.09)[1], 2.94), 1)
        add_box(bm, (min(side * 0.845, side * 0.872), span(0, 0.055)[0], 0.96), (max(side * 0.845, side * 0.872), span(0, 0.055)[1], 2.94), 2)  # the post the tube hangs from, as dark as the wall
        near, far = float(L.half_width(0.87)) - 0.20, float(L.half_width(0.87)) - 0.57
        add_box(bm, (min(side * near, side * far), span(-0.005, 0.014)[0], 0.80), (max(side * near, side * far), span(-0.005, 0.014)[1], 0.94), 0)  # a bolted plate at the foot
        for k in range(4):
            add_cyl(bm, (side * (far + 0.04 + (near - far - 0.08) * (k // 2)), wall + facing * 0.017, 0.83 + 0.08 * (k % 2)), 0.011, 0.010, "Y", 5, 4)
    # [PHOTO] 67894527: lamps on one side only, on the left as one faces the end: a red lens in a pale ring, a small caged one over it
    x = facing * (float(L.half_width(1.6)) - 0.22)
    add_cyl(bm, (x, wall + facing * 0.022, 1.56), 0.100, 0.030, "Y", 3, 20)
    add_cyl(bm, (x, wall + facing * 0.043, 1.56), 0.058, 0.018, "Y", 4, 14)
    add_cyl(bm, (x, wall + facing * 0.025, 1.775), 0.060, 0.026, "Y", 5, 14)
    add_cyl(bm, (x, wall + facing * 0.040, 1.775), 0.040, 0.030, "Y", 4, 10)
    for t in (0.0, math.pi / 2):  # its cage
        dx, dz = 0.050 * math.cos(t) + 0.004, 0.050 * math.sin(t) + 0.004
        add_box(bm, (x - dx, span(0.030, 0.062)[0], 1.775 - dz), (x + dx, span(0.030, 0.062)[1], 1.775 + dz), 5)
    line = [(float(x), float(L.roof_z(x)) - 0.045) for x in np.linspace(-1.18, 1.18, 13)]
    prism(bm, [(line[0][0], 3.05), *line, (line[-1][0], 3.05)], "XZ", *span(-0.01, 0.012), 2)  # the brown cap under the roof
    add_box(bm, (-0.012, span(inside + 0.005, inside + 0.025)[0], z0), (0.012, span(inside + 0.005, inside + 0.025)[1], z1 + 0.02), 1)  # the seal between the leaves
    add_cyl(bm, (0.0, wall + facing * 0.120, 3.02), 0.105, 1.74, "X", 1, 18)  # the tube over the passage
    add_box(bm, (-1.36, span(-0.09, 0.006)[0], 0.47), (1.36, span(-0.09, 0.006)[1], 0.60), 2)  # the end sill
    add_box(bm, (-0.72, span(0, 0.20)[0], 0.90), (0.72, span(0, 0.20)[1], 0.965), 2)  # its step
    for x in (-0.95, -0.78, 0.80, 0.97):  # jumper cables
        for (ya, za), (yb, zb) in (((0.0, 0.86), (0.13, 0.62)), ((0.13, 0.62), (0.25, 0.56))):
            from mathutils import Matrix
            turn = Matrix.Rotation(math.atan2(zb - za, facing * (yb - ya)), 4, "X")
            add_cyl(bm, (x, wall + facing * (ya + yb) / 2, (za + zb) / 2), 0.024, math.dist((ya, za), (yb, zb)), "Y", 1, 6, None, turn)
    car.add(f"end_fittings_{tag}", bm, ["paddle", "bellows", "end_metal", "paddle", "lens_off_red", "cast_iron"], smooth=40)
