"""The A car's slanted nose seen from outside: the white moulding, the one windshield, lamps, anticlimber, wiper, sign.

Imported by build_legacy_car.py. The surface is legacy_layout.nose_depth and nose_side; every part here is laid on it.
What the photos show:
  commons_28132746 (car 1212, close up)  one soft-edged white shell; the headlight is an upright round lamp sunk in the leaning
      face, so its pocket is deepest at the foot; the tail lamp stands in a white tube under the chin; the anticlimber is a
      bowed beam with three grooves, in an opening with a raised white lip; the lamp box stands out of the roof's edge
  commons_67073193 (car 1275)  the pane, its pale frame, the wiper parked across the pane's upper outer corner
  commons_197009881 (line scan)  the side view, the side window with its pale rubber and the rain strip arched over it
"""
from __future__ import annotations

import math
from collections.abc import Callable

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

import legacy_layout as L
import legacy_paint as paint
from legacy_cab_layout import WALL_WINDOW
from legacy_parts import dark_below_floor
from legacy_shapes import Smooth, bead, bend, ring, steps, sweep
from fotf_parts import (Car, add_box, add_cyl, apply_modifiers, boolean_cut, inset, prism, rect, rounded, set_mat, shade_smooth)

SLOTS = ["nose_paint", "lamp_housing", "black_trim", "shell_inner"]
EDGE_R = 0.070  # [PHOTO] how round the edge between the front and the side is
EDGE_STEPS, SIDE_STEPS = 7, 7  # the columns round that edge, and along the side behind it
# How far up and down the folds across the face are rounded, by height [PHOTO] 28132746: the foot, the chin, the turn into the roof
SOFT_Z, SOFT = (0.512, 0.55, 1.08, 1.145, 1.20, 1.24, 3.06, 3.09, 3.15, 3.19), (0.0, 0.034, 0.034, 0.013, 0.013, 0.0, 0.0, 0.011, 0.011, 0.0)
WINDOW_SEG = 8  # steps round a window's corner
LAMP_POCKET_R, POCKET_FLARE = 0.123, 0.32  # the dish round a headlight: its radius at the lamp, and how much wider per metre forward
POCKET_LINING_R = LAMP_POCKET_R - 0.003  # its white lining stands just inside the hole
TUBE_FRONT, TUBE_R, NOTCH_R, NOTCH_BACK = 0.318, 0.090, 0.100, 0.40
NOTCH_SEG = 56  # [SCAN][PHOTO] the tail lamp's tube, and the notch over it in the moulding
BACK_KEPT_TO = 1.10  # under this height one can look up behind the moulding
SIDES = ((1, "left"), (-1, "right"))


def row_points(z: float) -> list[tuple[float, float]]:
    """sharp_row with the folds across the face rounded: the mean of the rows a little above and below."""
    w = float(np.interp(z, SOFT_Z, SOFT))
    if w < 1e-4:
        return sharp_row(z)
    return [tuple(p) for p in np.mean([sharp_row(z + w * k) for k in np.linspace(-1, 1, 7)], axis=0).tolist()]


def mouth_edge(z: float) -> float:
    """How far from the middle the opening for the anticlimber ends at height z: it narrows a little toward its foot."""
    return row_points(z)[-7][0]


def face_depth(x: float, z: float) -> float:
    """Depth of the moulding as built, its rounded edge included."""
    line = row_points(z)[::-1]
    return float(np.interp(abs(x), [p[0] for p in line], [p[1] for p in line]))


def side_place(side: int, y: float, z: float) -> tuple[Vector, Vector]:
    """A point on the moulding's side as built, also where it bends into the roof, and the way out of the surface there."""
    def x(a: float, b: float) -> float:
        line = sorted((q, p) for p, q in row_points(b))
        return float(np.interp(a, [q for q, _ in line], [p for _, p in line]))
    d = 0.01
    out = Vector((side, -(x(y + d, z) - x(y - d, z)) / (2 * d), -(x(y, z + d) - x(y, z - d)) / (2 * d))).normalized()
    return Vector((side * x(y, z), y, z)), out


def sharp_row(z: float) -> list[tuple[float, float]]:
    """(x, y) round the moulding at height z on the car's left: from the joint along the side, round the edge, to the middle."""
    wide = float(L.half_width(z)) if z <= L.SIDE_Z[-1] else float(np.interp(
        z, (L.SIDE_Z[-1], *[q for _, q in L.ROOF_LINE]), (float(L.half_width(L.SIDE_Z[-1])), *[p for p, _ in L.ROOF_LINE])))
    corner = min(float(L.nose_corner(z)), 0.90 * wide)
    bow, base = float(np.interp(z, L._BOW_Z, L._BOW)), float(np.interp(z, L._CENTRE_Z, L._CENTRE_Y) + np.interp(z, L._UNDER_Z, L._UNDER))
    front = lambda x: min(base + bow * (x / max(corner, 1e-6)) ** 2, L.SEAM_Y)  # noqa: E731
    if z < L.CHIN_Z:  # there the face turns away between the mouth and the corner
        front = lambda x: min(float(L.nose_front(x, z)), L.SEAM_Y)  # noqa: E731
    dc = front(corner)
    reach = L.SEAM_Y - dc
    r = min(EDGE_R, 0.3 * reach + 1e-4, 0.4 * corner + 1e-4)
    side = [(corner + (wide - corner) * (1 - (1 - t) ** L._FLARE), dc + reach * t) for t in np.linspace(1, min(1.0, r / max(reach, 1e-6)), SIDE_STEPS + 1)[:-1]]
    a = Vector((corner + (wide - corner) * (1 - (1 - min(1.0, r / max(reach, 1e-6))) ** L._FLARE), dc + min(r, reach)))
    b, c = Vector((corner, dc)), Vector((corner - r, front(corner - r)))
    arc = [tuple((1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * c) for t in np.linspace(0, 1, EDGE_STEPS)]
    inner = corner - r
    # one column runs along the mouth's edge; higher up it keeps its share of the width
    cut = L.MOUTH_HALF / (L._CORNER_X[0] - EDGE_R)
    shares = [0.97, 0.92, 0.87, 0.80, cut] + [cut * k / 6 for k in range(5, -1, -1)]
    return side + arc + [(inner * s, front(inner * s)) for s in shares]


def heights() -> np.ndarray:
    top = [2.98, 3.02, 3.063, 3.095, 3.12, 3.14, 3.155, 3.168, 3.18, 3.19, 3.197]
    return np.array([0.512, 0.520, 0.530, 0.545, 0.56, 0.58, 0.60, 0.635, 0.67, 0.705, 0.74, 0.79, 0.845, 0.875, 0.90, 0.92, 0.94, 0.957, L.MOUTH_TOP, 0.992, 1.01, 1.03, 1.05, 1.085, 1.12, 1.145, 1.160, 1.168, 1.174, 1.180, 1.188, 1.202, 1.24,
                     *np.arange(1.30, 2.96, 0.092), *top])


def build_shell(car: Car) -> None:
    bm = bmesh.new()
    zs = heights()
    rows = []
    for z in zs:
        half = row_points(float(z))
        line = [(x, y) for x, y in half] + [(-x, y) for x, y in reversed(half[:-1])]
        rows.append([bm.verts.new((x, y, z)) for x, y in line])
    n = len(rows[0])
    middle = n // 2
    mouth = middle - 6  # the column on the mouth's edge
    for i in range(len(rows) - 1):
        for j in range(n - 1):
            if zs[i + 1] <= L.MOUTH_TOP + 1e-6 and mouth <= j < n - 1 - mouth:
                continue
            f = bm.faces.new((rows[i][j], rows[i][j + 1], rows[i + 1][j + 1], rows[i + 1][j]))
            f.material_index = SLOTS.index("nose_paint")
    crown = bm.verts.new((0.0, L.SEAM_Y, L.ROOF_Z))
    for j in range(n - 1):
        bm.faces.new((rows[-1][j], rows[-1][j + 1], crown))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-4)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=2e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    front = [f for f in bm.faces if abs(f.calc_center_median().x) < 0.5 and 1.4 < f.calc_center_median().z < 2.6]
    if sum(f.normal.y for f in front) > 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    uncut = Smooth(bm)
    shell = car.add("nose_shell", bm, SLOTS)
    solid = shell.modifiers.new("shell thickness", "SOLIDIFY")
    solid.thickness, solid.offset, solid.material_offset = L.SHELL, -1.0, len(SLOTS)
    apply_modifiers(shell)

    bm = bmesh.new()
    cx, cz = np.mean(L.WINDSHIELD, axis=0)
    hole = [(x + math.copysign(0.016, x - cx), z + math.copysign(0.016, z - cz)) for x, z in L.WINDSHIELD]  # hidden under the rubber
    prism(bm, rounded(hole, L.WINDSHIELD_R + 0.016), "XZ", -0.3, 1.6, SLOTS.index("black_trim"))
    prism(bm, side_window(0.0), "YZ", -2.0, 2.0, SLOTS.index("black_trim"))
    x, z, _ = L.HEADLIGHT
    for s, _ in SIDES:
        tx, tz, _ = L.TAILLIGHT
        add_cyl(bm, (s * tx, (NOTCH_BACK - 0.2) / 2, tz), NOTCH_R, NOTCH_BACK + 0.2, "Y", SLOTS.index("nose_paint"), NOTCH_SEG)
        add_cyl(bm, (s * x, lamp_y() - 0.1, z), LAMP_POCKET_R - 0.1 * POCKET_FLARE, 0.4, "Y", SLOTS.index("nose_paint"), 32, LAMP_POCKET_R + 0.3 * POCKET_FLARE)
    cutter = car.add("nose_cutters", bm, SLOTS)
    boolean_cut(shell, cutter)
    bpy.data.objects.remove(cutter, do_unlink=True)

    drop_hidden_back(shell.data)
    shell.data.validate()  # the cut can leave a doubled face
    dark_below_floor(shell.data, SLOTS, "black_trim")
    uv = (shell.data.uv_layers.get("UVMap") or shell.data.uv_layers.new(name="UVMap")).data
    (x0, x1), (z0, z1) = paint.NOSE_LAT, paint.NOSE_UP
    for poly in shell.data.polygons:
        if poly.material_index == SLOTS.index("nose_paint"):
            for li in poly.loop_indices:
                co = shell.data.vertices[shell.data.loops[li].vertex_index].co
                uv[li].uv = ((co.x - x0) / (x1 - x0), (co.z - z0) / (z1 - z0))
    shade_smooth(shell.data, 28)
    uncut.lay_on(shell.data, {SLOTS.index("nose_paint")})


def drop_hidden_back(mesh: bpy.types.Mesh) -> None:
    """Take out the back of the moulding where the cab's lining covers it: all but the foot and a border round every hole."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    back = {f for f in bm.faces if f.material_index == SLOTS.index("shell_inner")}
    border = {f for f in back if min(v.co.z for v in f.verts) < BACK_KEPT_TO or any(g not in back for v in f.verts for g in v.link_faces)}
    border |= {g for f in border for v in f.verts for g in v.link_faces}
    bmesh.ops.delete(bm, geom=[f for f in back if f not in border], context="FACES")
    bm.to_mesh(mesh)
    bm.free()


def lamp_y() -> float:
    """Depth of the headlight's upright face: just inside the moulding at the pocket's top."""
    x, z, r = L.HEADLIGHT
    return float(L.nose_front(x, z + r)) + 0.002


def pocket_rim(side: int, angle: float) -> tuple[float, float, float]:
    """Where the flared dish round a headlight meets the leaning face."""
    x, z, _ = L.HEADLIGHT
    r = POCKET_LINING_R
    for _ in range(12):  # the face's depth sets the radius, and the radius the place on the face
        a, b = side * x + r * math.cos(angle), z + r * math.sin(angle)
        y = face_depth(a, b)
        r = POCKET_LINING_R + max(0.0, lamp_y() - y) * POCKET_FLARE
    return a, y + 0.004, b


def pane_y(x: float, z: float) -> float:
    """Depth of the windshield's flat pane: straight between its two upright edges, so it lies deeper than the bowed moulding
    in its middle [PHOTO] six photos of the A cars' fronts."""
    (x0, z0), (x1, _), _, (x3, z3) = L.WINDSHIELD
    outer = x0 + (x3 - x0) * (z - z0) / (z3 - z0)
    a, b = float(L.nose_front(outer, z)), float(L.nose_front(x1, z))
    return max(a + (b - a) * (x - outer) / (x1 - outer), float(L.nose_front(x, z))) + 0.006


def side_window(grow: float) -> list[tuple[float, float]]:
    """The cab's side window as (y, z), rounded; grow moves its edge outward from the middle."""
    pts = inset(list(L.CAB_WINDOW), -grow) if grow else list(L.CAB_WINDOW)
    return rounded(pts, max(L.CAB_WINDOW_R + grow, 0.01), WINDOW_SEG)


def on_nose(bm: bmesh.types.BMesh, line: list[tuple[float, float]], lift: float) -> list[bmesh.types.BMVert]:
    return [bm.verts.new((x, float(L.nose_front(x, z)) - lift, z)) for x, z in line]


def on_side(bm: bmesh.types.BMesh, line: list[tuple[float, float]], lift: float, side: int) -> list[bmesh.types.BMVert]:
    return [bm.verts.new((side * (float(L.nose_side(y, z)) + lift), y, z)) for y, z in line]


def join(bm: bmesh.types.BMesh, loops: list, mat: int, out: Vector) -> None:
    faces = []
    for a, b in zip(loops[:-1], loops[1:]):
        faces += [bm.faces.new((a[i - 1], a[i], b[i], b[i - 1])) for i in range(len(a))]
    for f in faces:
        f.material_index = mat
        f.normal_update()
    if sum((f.normal.dot(out) * f.calc_area() for f in faces)) < 0:
        bmesh.ops.reverse_faces(bm, faces=faces)


def dense(line: list[tuple[float, float]], step: float = 0.1) -> list[tuple[float, float]]:
    out = []
    for i, p in enumerate(line):
        q = line[(i + 1) % len(line)]
        n = max(1, math.ceil(math.dist(p, q) / step))
        out += [(p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n) for k in range(n)]
    return out


def sheet(bm: bmesh.types.BMesh, line: list[tuple[float, float]], place: Callable[[float, float], tuple[float, float, float]], mat: int, out: Vector) -> None:
    """A curved face inside an outline: the outline's points and a few rows between, triangulated flat, then laid by place."""
    flat = bmesh.new()
    flat.faces.new([flat.verts.new((a, 0, b)) for a, b in line])
    lo, hi = np.min(line, axis=0), np.max(line, axis=0)
    for axis in (0, 1):
        for v in np.arange(lo[axis] + 0.15, hi[axis] - 0.05, 0.15):
            co, no = [0, 0, 0], [0, 0, 0]
            co[axis * 2], no[axis * 2] = float(v), 1
            bmesh.ops.bisect_plane(flat, geom=list(flat.faces) + list(flat.edges) + list(flat.verts), dist=1e-5, plane_co=co, plane_no=no)
    copy = {v: bm.verts.new(place(v.co.x, v.co.z)) for v in flat.verts}
    for f in flat.faces:
        new = bm.faces.new([copy[v] for v in f.verts])
        new.material_index = mat
        new.normal_update()
        if new.normal.dot(out) < 0:
            new.normal_flip()
    flat.free()


def build_glazing(car: Car) -> None:
    ahead = Vector((0, -1, 0))
    pane = list(L.WINDSHIELD)
    cx, cz = np.mean(pane, axis=0)

    def grown(d: float) -> list[tuple[float, float]]:
        moved = [(x + d * math.copysign(1, x - cx), z + d * math.copysign(1, z - cz)) for x, z in pane]  # d may be negative: inward
        return rounded(moved, L.WINDSHIELD_R + d, WINDOW_SEG)

    def around(d: float) -> list[tuple[float, float]]:
        return ring(grown(d), WINDOW_SEG, 10)
    bm = bmesh.new()  # the pale frame and the dark rubber inside it
    w = L.WINDSHIELD_FRAME_W
    join(bm, [on_nose(bm, around(w + 0.005), -0.001), on_nose(bm, around(w + 0.004), 0.004), on_nose(bm, around(w - 0.004), 0.005)], 1, ahead)  # a dark joint
    join(bm, [on_nose(bm, around(w - 0.004), 0.005), on_nose(bm, around(w - 0.006), 0.009), on_nose(bm, around(w - 0.010), 0.012), on_nose(bm, around(0.008), 0.012), on_nose(bm, around(0.004), 0.011)], 0, ahead)
    foot = [bm.verts.new((x, pane_y(x, z) + 0.003, z)) for x, z in around(-0.014)]
    join(bm, [on_nose(bm, around(0.004), 0.0111), on_nose(bm, around(-0.010), 0.007), foot], 1, ahead)
    for x, z in ((-0.64, 2.95), (-0.70, 1.70)):  # the clips in the middle of its top and foot
        y = float(L.nose_front(x, z)) - 0.012
        add_box(bm, (x - 0.018, y - 0.006, z - 0.028), (x + 0.018, y + 0.01, z + 0.028), 0)
    car.add("windshield_frame", bm, ["windshield_frame", "rubber"], smooth=45)
    bm = bmesh.new()
    sheet(bm, around(-0.010), lambda x, z: (x, pane_y(x, z), z), 0, ahead)
    car.add("windshield_glass_right", bm, ["glass_clear"], smooth=60)

    for side, name in SIDES:
        out = Vector((side, 0, 0))
        bm = bmesh.new()

        def scaled(d: float) -> list[tuple[float, float]]:
            return ring(side_window(d), WINDOW_SEG, 4)

        def bands(mat: int, *rings: tuple[float, float]) -> None:
            join(bm, [on_side(bm, scaled(d), lift, side) for d, lift in rings], mat, out)
        # [SCAN] a dark line, a pale metal lip with round shoulders, and the pane's own dark rubber
        bands(1, (0.0500, 0.0), (0.0490, 0.004), (0.0455, 0.004))
        bands(3, (0.0455, 0.004), (0.0440, 0.0085), (0.0405, 0.0105), (0.0265, 0.0105), (0.0230, 0.0085), (0.0220, 0.005))
        bands(1, (0.0220, 0.005), (0.0170, 0.0075), (0.0, 0.0075), (-0.012, 0.004), (-0.014, -0.02))
        join(bm, [on_side(bm, scaled(-0.014), -0.02, side), on_side(bm, scaled(0.045), -0.02, side)], 1, -out)  # its dark back, seen from the cab
        rain = [(1.70, 1.92), (1.70, 2.88), (1.655, 2.985), (1.56, 3.03), (1.38, 3.03), (1.285, 2.98), (1.215, 2.86), (0.835, 2.09)]  # [SCAN]
        path, ups = zip(*(side_place(side, y, z) for y, z in steps(bend(rain, 0.09, 5), 0.2)))
        for section, mat in ((bead(0.030, 0.0030, -0.003), 1), (bead(0.019, 0.0150), 2)):  # a white bar on a dark line of sealant
            sweep(bm, path, ups, section, mat)
        # the hinge of the opening pane, along the rear edge: a pale strip with screws, and the hinge itself [PHOTO] 28132746
        heights = np.linspace(1.940, 2.870, 7)
        for ya, yb, lift, mat in ((1.462, 1.503, 0.001, 3), (1.513, 1.532, 0.004, 4)):
            rows = [[bm.verts.new((side * (float(L.nose_side(y, z)) + lift), y, z)) for y in (ya, yb)] for z in heights]
            for p, q in zip(rows, rows[1:]):
                f = bm.faces.new((p[0], p[1], q[1], q[0]))
                f.material_index = mat
                f.normal_update()
                if f.normal.x * side < 0:
                    f.normal_flip()
        for z in np.linspace(1.99, 2.82, 7):
            turn = np.linspace(0, 2 * math.pi, 7)[:-1] * side  # flat heads that face out only: from the cab they hung in the air
            bm.faces.new([bm.verts.new((side * (float(L.nose_side(1.478, z)) + 0.004), 1.478 + 0.0065 * math.cos(t), z + 0.0065 * math.sin(t))) for t in turn]).material_index = 1
        car.add(f"cab_side_frame_{name}", bm, ["windshield_frame", "rubber", "rain_rail", "doorway_rim", "cast_iron"], smooth=45)
        bm = bmesh.new()
        sheet(bm, scaled(-0.010), lambda y, z: (side * (float(L.nose_side(y, z)) - 0.008), y, z), 0, out)
        car.add(f"cab_side_glass_{name}", bm, ["glass_side"], smooth=60)


def build_cab_wall_glass(car: Car) -> None:
    """The two panes in the wall between cab and saloon, the cab door's and the large one beside it. They face the cab; the
    game draws them clear from inside (cabGlass.js, saloonGlass.js)."""
    x0, x1, z0, z1 = L.CAB_DOOR_WINDOW
    bm = bmesh.new()
    for box in ((x0, x1, z0, z1), WALL_WINDOW):
        bm.faces.new([bm.verts.new((x, L.CAB_BACK + 0.012, z)) for x, z in rounded(rect(*box), 0.02, 2)])
    car.add("cab_door_glass", bm, ["glass_side"])


def build_cab_from_outside(car: Car) -> None:
    """What people on the platform see through the windshield. The game hides the full cab in outside views, so this is a
    plain console with its raised box, the operator's seat and the wall behind [PHOTO] commons_65691481."""
    bm = bmesh.new()
    add_box(bm, (-1.12, 0.62, 1.20), (-0.12, 0.95, 1.77), 0)
    add_box(bm, (-0.98, 0.72, 1.77), (-0.34, 1.02, 2.03), 0)
    add_box(bm, (-1.05, 1.22, 1.38), (-0.55, 1.62, 1.48), 1)
    add_box(bm, (-1.03, 1.56, 1.48), (-0.57, 1.66, 2.02), 1)
    add_box(bm, (-1.28, L.CAB_BACK - 0.03, L.FLOOR_Z), (1.28, L.CAB_BACK - 0.01, 3.02), 2)
    car.add("cab_from_outside", bm, ["recess", "black_trim", "steel"])


def build_lamps(car: Car) -> None:
    from legacy_c_nose import nose_uvs  # it imports this module
    x, z, r = L.HEADLIGHT
    tx, tz, tr = L.TAILLIGHT
    y = lamp_y()
    for side, name in SIDES:
        bm = bmesh.new()
        add_cyl(bm, (side * x, y + 0.03, z), LAMP_POCKET_R + 0.004, 0.06, "Y", 5, 32)  # the pocket's floor
        turns = [math.tau * k / 32 for k in range(32)]  # the pocket's wall, from the lamp out to the leaning face
        near = [bm.verts.new(pocket_rim(side, a)) for a in turns]
        far = [bm.verts.new((side * x + POCKET_LINING_R * math.cos(a), y + 0.002, z + POCKET_LINING_R * math.sin(a))) for a in turns]
        for i in range(32):
            wall = bm.faces.new((near[i - 1], near[i], far[i], far[i - 1]))
            wall.material_index = 5  # the nose's picture, shaded toward the lamp (legacy_paint.py nose_front)
            wall.normal_update()
            if wall.normal.dot(Vector((side * x, 0, z)) - Vector((wall.calc_center_median().x, 0, wall.calc_center_median().z))) < 0:
                wall.normal_flip()
        lathe(bm, (side * x, y, z), [(r + 0.030, 0.012), (r + 0.030, -0.006), (r + 0.026, -0.011), (r + 0.006, -0.010), (r, -0.004), (r, 0.004)], 1, 32)  # the bolted ring
        lathe(bm, (side * x, y, z), [(r, 0.002), (0.6 * r, -0.006), (0.0, -0.010)], 2, 24)
        for k in range(6):
            a = math.tau * k / 6 + math.pi / 6
            add_cyl(bm, (side * x + (r + 0.017) * math.cos(a), y - 0.012, z + (r + 0.017) * math.sin(a)), 0.0055, 0.005, "Y", 3, 6)
        tail_tube(bm, side)
        housing = car.add(f"lamp_housings_{name}", bm, ["paint_white", "lamp_ring_a", "lens_off", "underframe", "lens_off_red", "nose_paint"], smooth=40)
        nose_uvs(housing.data, 5)
        uv = housing.data.uv_layers["UVMap"].data
        for poly in housing.data.polygons:
            if poly.material_index == 2:  # the unlit lens wears paint.headlight_off
                for li in poly.loop_indices:
                    co = housing.data.vertices[housing.data.loops[li].vertex_index].co
                    uv[li].uv = (0.5 + (co.x - side * x) / (2 * r), 0.5 + (co.z - z) / (2 * r))
        headlight_lens(car, f"headlight_{name}", side * x, y - 0.012, z, r * 0.985)
        bm = bmesh.new()
        lathe(bm, (side * tx, TUBE_FRONT + 0.006, tz), [(tr * 0.96, 0.0), (0.6 * tr, -0.007), (0.0, -0.010)], 0, 24)
        car.add(f"taillight_{name}", bm, ["emit_taillight"], smooth=60)


def tail_tube(bm: bmesh.types.BMesh, side: int) -> None:
    """The tail lamp: a round lipped tube of the moulding, half sunk in a notch under the chin, with a screwed ring and a dark
    red glass a little inside its mouth [PHOTO] 28132746, car 1208 [SCAN]."""
    x, z, r = side * L.TAILLIGHT[0], *L.TAILLIGHT[1:]
    at = (x, TUBE_FRONT, z)
    lathe(bm, at, [(TUBE_R + 0.004, 0.50), (TUBE_R, 0.030)], 5, 32)
    lathe(bm, at, [(TUBE_R, 0.030), (TUBE_R, 0.010), (TUBE_R - 0.004, 0.002), (TUBE_R - 0.010, 0.0), (TUBE_R - 0.015, 0.004), (TUBE_R - 0.016, 0.020)], 0, 32)
    lathe(bm, at, [(TUBE_R - 0.016, 0.014), (r + 0.004, 0.012), (r, 0.018)], 1, 28)
    lathe(bm, at, [(r, 0.016), (0.6 * r, 0.009), (0.0, 0.006)], 4, 24)
    for k in range(6):
        a = math.tau * k / 6
        add_cyl(bm, (x + (r + 0.011) * math.cos(a), TUBE_FRONT + 0.011, z + (r + 0.011) * math.sin(a)), 0.004, 0.004, "Y", 3, 6)
    turns = [math.tau * k / NOTCH_SEG for k in range(NOTCH_SEG)]  # the notch's wall and floor, just inside the cut
    wall = [(x + (NOTCH_R - 0.002) * math.cos(a), z + (NOTCH_R - 0.002) * math.sin(a)) for a in turns]
    rows = [[bm.verts.new((a, min(face_depth(a, b) + 0.003, NOTCH_BACK), b)) for a, b in wall], [bm.verts.new((a, NOTCH_BACK, b)) for a, b in wall]]
    rows.append([bm.verts.new((x + (TUBE_R - 0.004) * math.cos(a), NOTCH_BACK, z + (TUBE_R - 0.004) * math.sin(a))) for a in turns])
    for p, q in zip(rows, rows[1:]):
        for i in range(NOTCH_SEG):
            if max(v.co.y for v in p) - 1e-4 > NOTCH_BACK:
                continue
            if (p[i - 1].co - q[i - 1].co).length + (p[i].co - q[i].co).length < 1e-4:
                continue
            f = bm.faces.new((p[i - 1], p[i], q[i], q[i - 1]))
            f.material_index = 5
            f.normal_update()
            if f.normal.dot(f.calc_center_median() - Vector((x, TUBE_FRONT - 0.3, z))) > 0:
                f.normal_flip()


def lathe(bm: bmesh.types.BMesh, at: tuple[float, float, float], profile: list[tuple[float, float]], mat: int, segments: int = 26) -> None:
    """A turned shape round an axis along the car: (radius, depth) from its outside to its middle, seen from ahead."""
    turns = [math.tau * k / segments for k in range(segments)]
    rows = [[bm.verts.new((at[0] + r * math.cos(t), at[1] + d, at[2] + r * math.sin(t))) for t in turns] if r > 1e-6 else [bm.verts.new((at[0], at[1] + d, at[2]))]
            for r, d in profile]
    for (ra, da), (rb, db), p, q in zip(profile, profile[1:], rows, rows[1:]):
        out_r, out_y = da - db, rb - ra  # the side one sees
        for i, t in enumerate(turns):
            f = bm.faces.new((p[i - 1], p[i], q[i], q[i - 1]) if len(q) > 1 else (p[i - 1], p[i], q[0]))
            f.material_index = mat
            f.normal_update()
            half = t - math.pi / segments
            if f.normal.dot(Vector((out_r * math.cos(half), out_y, out_r * math.sin(half)))) < 0:
                f.normal_flip()


def headlight_lens(car: Car, name: str, x: float, y: float, z: float, r: float) -> None:
    """The lit front of a sealed beam lamp: a slightly domed disc that wears paint.headlight."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()
    turns = [math.tau * k / 28 for k in range(28)]
    rings = [[bm.verts.new((x + r * s * math.cos(a), y - d, z + r * s * math.sin(a))) for a in turns] for s, d in ((1.0, 0.0), (0.6, 0.008))]
    faces = [bm.faces.new(rings[1])]
    faces += [bm.faces.new((rings[0][i - 1], rings[0][i], rings[1][i], rings[1][i - 1])) for i in range(28)]
    for f in faces:
        f.normal_update()
        if f.normal.y > 0:
            f.normal_flip()
        for loop in f.loops:
            loop[uv].uv = (0.5 + (loop.vert.co.x - x) / (2 * r), 0.5 + (loop.vert.co.z - z) / (2 * r))
    car.add(name, bm, ["emit_headlight"], smooth=60)


def quad_uv(bm: bmesh.types.BMesh, corners: list[tuple[float, float, float]]) -> None:
    """A flat picture facing forward: corners from the lower left as its reader sees it (the car's right), anticlockwise."""
    uv = bm.loops.layers.uv.verify()
    f = bm.faces.new([bm.verts.new(c) for c in corners])
    f.normal_update()
    uvs = dict(zip([tuple(round(q, 5) for q in c) for c in corners], ((0, 0), (1, 0), (1, 1), (0, 1))))
    if f.normal.y > 0:
        f.normal_flip()
    for loop in f.loops:
        loop[uv].uv = uvs[tuple(round(q, 5) for q in loop.vert.co)]


def on_face(line: list[tuple[float, float]]) -> tuple[list[Vector], list[Vector]]:
    """A line (x, z) on the front as built, and the way straight ahead at each point, for sweep()."""
    return [Vector((x, face_depth(x, z), z)) for x, z in line], [Vector((0, -1, 0))] * len(line)


def build_signs(car: Car) -> None:
    x0, x1, z0, z1, y = L.SIGN_BOX
    bm = bmesh.new()  # a hood of the moulding, square in front, that runs back into the roof
    back = 1.12
    front = [bm.verts.new((a, y, b)) for a, b in rounded(rect(x0, x1, z0, z1), 0.018, 5)]
    rear = [bm.verts.new((a, back, b + (0.03 if b > (z0 + z1) / 2 else 0.20))) for a, b in rounded(rect(x0, x1, z0, z1), 0.018, 5)]
    faces = [bm.faces.new(front)] + [bm.faces.new((front[i - 1], front[i], rear[i], rear[i - 1])) for i in range(len(front))]
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    if faces[0].normal.y > 0:
        bmesh.ops.reverse_faces(bm, faces=faces)
    m = 0.007
    prism(bm, rounded(rect(x0 + m, x1 - m, z0 + m, z1 - m), 0.015, 5), "XZ", y - 0.007, y + 0.002, 1)  # the lens's black rubber frame
    head = min(z1, 3.05)  # higher up the moulding turns into the roof and the joint would stand clear of it
    seat = steps(bend([(x0, head), (x0, z0 + 0.012), (x1, z0 + 0.012), (x1, head)], 0.02, 4), 0.05)
    sweep(bm, *on_face(seat), bead(0.008, 0.003), 1)  # the dark joint where the hood meets the moulding [PHOTO] 28132746, car 1208
    prism(bm, rect(x0 + 0.030, x1 - 0.030, z0 + 0.030, z1 - 0.030), "XZ", y - 0.0095, y, 2)  # the pale lens, seen when the lamp is out [PHOTO] car 1208
    car.add("marker_bar_housing", bm, ["paint_white", "rubber", "lens_off"], smooth=30)
    bm = bmesh.new()
    a, b, c, d, f = x0 + 0.030, x1 - 0.030, z0 + 0.030, z1 - 0.030, y - 0.0125
    quad_uv(bm, [(a, f, c), (b, f, c), (b, f, d), (a, f, d)])
    car.add("marker_bar", bm, ["emit_marker"])

    x0, x1, z0, z1 = L.SIGN_PANEL
    y = max(pane_y(x, z) for x in (x0 - 0.015, x1) for z in (z0, z1 + 0.015)) + 0.012  # just behind the flat pane
    bm = bmesh.new()
    quad_uv(bm, [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)])
    car.add("destination_sign_panel", bm, ["destination_sign"])
    bm = bmesh.new()
    add_box(bm, (x0 - 0.015, y + 0.003, z0 - 0.015), (x1 + 0.015, y + 0.018, z1 + 0.015), 0)  # thin: the cab's keypad stands right behind it
    car.add("destination_sign_box", bm, ["black_trim"])


def add_wiper(bm: bmesh.types.BMesh, mat: int) -> None:
    """The wiper as parked, 3 cm off the glass: a twin arm and the blade. The cab uses it too."""
    def bar(a: tuple[float, float], b: tuple[float, float], w: float) -> None:
        pts = [Vector((x, float(L.nose_front(x, z)) - 0.035, z)) for x, z in (a, b)]
        mid, along = (pts[0] + pts[1]) / 2, pts[1] - pts[0]
        turn = along.to_track_quat("Z", "Y").to_matrix().to_4x4()
        set_mat(bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(mid) @ turn @ Matrix.Diagonal((w, w, along.length, 1))), mat)
    (px, pz), (ex, ez) = L.WIPER_PIVOT, L.WIPER_ARM_END
    bar((px, pz), (ex, ez), 0.013)
    bar((px + 0.045, pz - 0.035), (ex + 0.012, ez - 0.03), 0.010)
    bar(*L.WIPER_BLADE, 0.016)
    add_cyl(bm, (px + 0.02, float(L.nose_front(px, pz)) - 0.02, pz - 0.01), 0.026, 0.05, "Y", mat, 12)


def build_front(car: Car) -> None:
    """Anticlimber, the mouth's lip, what shows below it, and the wiper."""
    half, z0, z1 = L.ANTICLIMBER
    bow = 0.130  # [SCAN] its ends stand 13 cm behind its middle; six photos give the ends' depth within 1 cm of that
    face = lambda x, d: L.BUMPER_FRONT_Y + d + bow * (x / half) ** 2  # noqa: E731
    xs = np.linspace(-half, half, 17).tolist()
    bm = bmesh.new()
    band, cut, deep = (z1 - z0) / 3, 0.007, 0.012
    line = [(0.022, z0), (0.003, z0), (0.0, z0 + 0.003)]  # (depth, z) of the rubber: three flat bands, two bevelled grooves between
    for k in (1, 2):
        z = z0 + k * band
        line += [(0.0, z - cut), (deep, z - 0.3 * cut), (deep, z + 0.3 * cut), (0.0, z + cut)]
    line += [(0.0, z1 - 0.003), (0.003, z1), (0.022, z1)]
    rows = [[bm.verts.new((x, face(x, d), z)) for d, z in line] for x in xs]
    faces = [bm.faces.new((p[k], q[k], q[k + 1], p[k + 1])) for p, q in zip(rows, rows[1:]) for k in range(len(line) - 1)]
    faces += [bm.faces.new(rows[0]), bm.faces.new(rows[-1])]
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    if faces[1].normal.dot(Vector((0, -1, 0))) < 0 and faces[2].normal.y > 0:
        bmesh.ops.reverse_faces(bm, faces=faces)
    back = half - 0.004  # the steel beam behind the rubber: a grey top plate and end plates with their bolts
    prism(bm, [(x * back / half, face(x, 0.020)) for x in xs] + [(back, 0.46), (-back, 0.46)], "XY", z0 + 0.006, z1 - 0.004, 1)
    for x in np.linspace(-0.93 * back, 0.93 * back, 12).tolist():
        add_cyl(bm, (x, face(x, 0.050), z1 - 0.002), 0.007, 0.007, "Z", 3, 6)
    for side, _ in SIDES:
        for z in (z0 + 0.055, z1 - 0.055):
            add_cyl(bm, (side * back, face(half, 0.045), z), 0.008, 0.008, "X", 3, 8)
    add_box(bm, (-0.60, 0.45, 0.46), (0.60, 1.60, 0.70), 2)  # the draft gear's dark block; the line scan sees through under it
    for x, w in ((-0.20, 0.07), (0.05, 0.06)):  # the two hangers under the beam [PHOTO] 28132746
        add_box(bm, (x - w, 0.18, 0.53), (x + w, 0.20, z0 + 0.008), 2)
    car.add("anticlimber", bm, ["anticlimber", "lamp_box", "underframe", "underframe"], smooth=30)

    bm = bmesh.new()  # the raised white lip round the mouth: upright at the sides, bowed over the top
    m, t, foot = L.MOUTH_HALF, L.MOUTH_TOP, 0.785
    low, high = mouth_edge(foot), mouth_edge(t)
    path = bend([(-low, foot), (-high, t), (high, t), (low, foot)], 0.035, 6)
    line = steps(path[:2], 0.02)[:-1] + steps(path[1:-1], 0.08) + steps(path[-2:], 0.02)[1:]  # close steps down the sides, where the chin bends
    sweep(bm, *on_face(line), bead(0.026, 0.022, -0.014), 0)
    car.add("mouth_lip", bm, ["paint_white"], smooth=40)
    bm = bmesh.new()  # a dark plate behind the mouth: over and beside the anticlimber one saw into the lit car
    grid = [[bm.verts.new((x, float(L.nose_front(x, 0.99)) + 0.06, z)) for x in np.linspace(-m - 0.012, m + 0.012, 9).tolist()] for z in (0.745, t + 0.005)]
    for low, high in zip(grid[:-1], grid[1:]):
        for k in range(len(low) - 1):
            bm.faces.new((low[k], low[k + 1], high[k + 1], high[k]))
    car.add("mouth_backing", bm, ["underframe"], smooth=30)

    x0, x1, z0, z1 = 1.045, 1.185, 1.575, 1.613  # [PHOTO] 65691481: a small black plate with the number, over the lamp on the logo's side
    bm = bmesh.new()
    lift = 0.008  # the face curves: a flat plate has to stand clear of it
    y0, y1, up = (float(L.nose_front(x, z)) - lift for x, z in ((x0, z0), (x1, z0), (x0, z1)))
    corners = [(x0, y0, z0), (x1, y1, z0), (x1, y1 + up - y0, z1), (x0, up, z1)]
    quad_uv(bm, corners)
    car.add("nose_number_plate", bm, ["black_trim"])
    bm = bmesh.new()
    inset = [(x + (0.012 if x == x0 else -0.012), z + (0.003 if z == z0 else -0.003)) for x, _, z in corners]
    quad_uv(bm, [(x, y0 + (y1 - y0) * (x - x0) / (x1 - x0) + (up - y0) * (z - z0) / (z1 - z0) - 0.003, z) for x, z in inset])  # in the plate's own plane
    uv = bm.loops.layers.uv.verify()
    for loop in next(iter(bm.faces)).loops:  # the four digits of the number picture's upper row
        loop[uv].uv = (loop[uv].uv.x * 0.775, 0.5 + 0.5 * loop[uv].uv.y)
    car.add("nose_number_panel", bm, ["car_number"])

    bm = bmesh.new()
    add_wiper(bm, 0)
    car.add("wiper", bm, ["black_trim"], smooth=40)


def build_nose(car: Car) -> None:
    build_shell(car)
    build_glazing(car)
    build_cab_wall_glass(car)
    build_cab_from_outside(car)
    build_lamps(car)
    build_signs(car)
    build_front(car)
