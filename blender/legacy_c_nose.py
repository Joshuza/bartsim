"""The C car's nearly flat front: white moulding, one windshield, the shut doors to the next car, three lamps a side.

Imported by build_legacy_car.py. The B car's body carries on behind it. Shapes were measured, never copied, from
  Line_scan_photo_of_nine_car_BART_C1_train_in_2017 (Daniel Lu, CC BY-SA 4.0), car 315 from the side [SCAN]: 335.2 px/m from
      the 50 ft truck spacing (the wheelbase then reads 2.133 m, published 7 ft), 314 px/m up from the roof and the threshold
  Exterior_of_BART_C_train (Christopher Down, CC BY 4.0), a C car at Millbrae from ahead [PHOTO], good to about 5 cm
  Single_BART_C_car_being_moved_in_Richmond_Yard (Pi.1415926535, CC BY-SA 3.0), car 372 with those doors open
All three are listed with their addresses in data/legacy/refs/c_car/SOURCES.tsv. Measured again with solved cameras
(pipeline/photo_match.py) and from both ends of that scan at full size: the two agree
within 2 cm; the table is data/legacy/PHOTO_MATCH_2705.md.
"""
from __future__ import annotations

import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

import legacy_layout as L
import legacy_paint as paint
from legacy_parts import dark_below_floor
from fotf_parts import Car, add_box, add_cyl, apply_modifiers, boolean_cut, frame, prism, rect, rounded, set_mat, shade_smooth
from legacy_body import RODS_Z, add_rod
from legacy_nose import dense, headlight_lens, lathe, join, quad_uv, sheet
from legacy_shapes import Smooth
from legacy_underframe import LEGACY_COUPLER_Z, PIN_U

SLOTS = ["nose_paint", "black_trim", "shell_inner"]
SIDES = ((1, "left"), (-1, "right"))
EDGE = 0.29  # [SCAN] the corner edge stands this far behind the middle of the front
TAPER, EDGE_R = 0.05, 0.05  # [PHOTO] how much the moulding's side leans in from the joint to that edge; the edge's radius
_BOW_X, _BOW_Y = (0.0, 0.25, 0.50, 0.75, 1.00, 1.25, 1.50), (0.0, 0.018, 0.055, 0.105, 0.160, 0.215, EDGE)  # [SCAN][PHOTO]
_TOP_Z, _TOP_Y = (2.60, 2.95, 3.045, 3.11, 3.145, 3.163, 3.175, 3.19, 3.20), (0.0, 0.015, 0.040, 0.062, 0.085, 0.120, 0.160, 0.300, 0.73)  # [SCAN][PHOTO] full to the top
_UNDER_Z, _UNDER_Y = (0.51, 0.53, 0.593), (0.50, 0.22, 0.0)  # [SCAN] the foot runs back
WINDSHIELD = ((-1.46, 1.735), (-0.605, 1.735), (-0.615, 2.895), (-1.27, 2.87))  # the glass's edge, (x, z) [PHOTO] across, [SCAN] up
CAB_PANE = ((-1.46, 1.69), (-0.63, 1.69), (-0.67, 2.87), (-1.27, 2.87))  # the hole in the cab's own lining, a little smaller (legacy_c_cab.py)
DOOR_HALF, DOOR_Z = 0.45, (1.02, 2.965)  # the two leaves over the passage [PHOTO][SCAN]
MOUTH_HALF, MOUTH_TOP = 0.95, 0.99  # the gap in the foot for the step and the coupler
CUP_SIDES = 36
LAMP_X = 1.17  # [PHOTO] three photos within 1 cm
# z, then the radii of the cup in the moulding, the metal ring and the glass [PHOTO], heights [SCAN][PHOTO]
CLEAR_LAMP, HEADLIGHT, TAILLIGHT = (1.475, 0.140, 0.115, 0.066), (1.145, 0.140, 0.122, 0.0925), (0.845, 0.108, 0.090, 0.065)
MARKER = (-0.155, 0.155, 3.028, 3.170)  # the amber box, 3 cm ahead of the face [SCAN][PHOTO]
SIGN_PANEL = (-1.36, -0.72, 1.755, 1.865)  # the sign at the windshield's foot [PHOTO]
ROD_TIP_Y, ROD_FOOT_Y = 0.10, 0.425  # [SCAN]
BEAM_BOLTS = (-0.96, -0.81, -0.47, -0.39, 0.41, 0.53, 0.77, 0.93)  # across the beam [PHOTO]
LEAF_STEP = 0.075  # points this close follow the bend at the doors' head: further apart, the dark lines sank into the leaves
BEAM = (1.015, 0.825, 0.965, 0.030)  # the step's channel: half width, bottom, top, and its face [SCAN][PHOTO]
PIN_TIP_Y = -0.17  # the foremost point of the car [SCAN]

def corner(z: float) -> float:
    wide = float(L.half_width(z)) if z <= L.SIDE_Z[-1] else float(np.interp(z, *zip(*[(q, p) for p, q in L.ROOF_LINE])))
    return max(wide - TAPER, 0.0)


def front(x: float, z: float) -> float:
    """Depth of the front at (x, z), out to the corner edge."""
    share = min(abs(x) / max(corner(z), 1e-6), 1.0) * _BOW_X[-1]
    return L.C_FACE_Y + float(np.interp(share, _BOW_X, _BOW_Y) + np.interp(z, _TOP_Z, _TOP_Y) + np.interp(z, _UNDER_Z, _UNDER_Y))


def outline(z: float) -> list[tuple[float, float]]:
    """(x, y) round the moulding at height z on the car's left: from the joint, round the edge, to the middle."""
    c = corner(z)
    edge = min(front(c, z), L.C_SEAM_Y - 0.002)
    wide = c + TAPER
    r = min(EDGE_R, 0.4 * (L.C_SEAM_Y - edge) + 1e-4, 0.3 * c + 1e-4)
    a = Vector((c + TAPER * r / max(L.C_SEAM_Y - edge, 1e-3), edge + r))
    b, d = Vector((c, edge)), Vector((c - r, min(front(c - r, z), L.C_SEAM_Y - 0.002)))
    side = [(wide + (a.x - wide) * t, L.C_SEAM_Y + (a.y - L.C_SEAM_Y) * t) for t in (0.0, 0.33, 0.67)]
    arc = [tuple((1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * d) for t in np.linspace(0, 1, 9)]
    inner = c - r
    k, bow = min(1.0, inner / 1.40), c / _BOW_X[-1]
    # a column on each bend of the bow, so that what lies on the front by front() follows it
    xs = [1.35 * k, 1.25 * bow, 1.15 * k, 1.00 * bow, MOUTH_HALF * k, 0.75 * bow, 0.50 * bow, 0.25 * bow, 0.0]
    return side + arc + [(x, min(front(x, z), L.C_SEAM_Y - 0.002)) for x in xs]


def heights() -> np.ndarray:
    return np.array([0.512, 0.53, 0.56, 0.593, 0.66, 0.74, 0.85, MOUTH_TOP, *np.arange(1.10, 2.61, 0.15), 2.72, 2.84, 2.95, 3.0, 3.045, 3.08, 3.11, 3.13,
                     3.145, 3.155, 3.163, 3.175, 3.19, 3.197])


def build_shell(car: Car) -> None:
    bm = bmesh.new()
    zs = heights()
    rows = []
    for z in zs:
        half = outline(float(z))
        rows.append([bm.verts.new((x, y, z)) for x, y in half + [(-x, y) for x, y in reversed(half[:-1])]])
    n = len(rows[0])
    mouth = n // 2 - 4  # the column on MOUTH_HALF
    for i in range(len(rows) - 1):
        for j in range(n - 1):
            if zs[i + 1] <= MOUTH_TOP + 1e-6 and mouth <= j < n - 1 - mouth:
                continue
            f = bm.faces.new((rows[i][j], rows[i][j + 1], rows[i + 1][j + 1], rows[i + 1][j]))
            f.material_index = SLOTS.index("nose_paint")
    crown = bm.verts.new((0.0, L.C_SEAM_Y, L.ROOF_Z))
    for j in range(n - 1):
        bm.faces.new((rows[-1][j], rows[-1][j + 1], crown))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-4)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=2e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if sum(f.normal.y for f in bm.faces if abs(f.calc_center_median().x) < 0.5 and 1.4 < f.calc_center_median().z < 2.6) > 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    uncut = Smooth(bm)
    shell = car.add("nose_shell", bm, SLOTS)
    solid = shell.modifiers.new("shell thickness", "SOLIDIFY")
    solid.thickness, solid.offset, solid.material_offset = L.SHELL, -1.0, len(SLOTS)
    apply_modifiers(shell)
    bm = bmesh.new()
    prism(bm, rounded(grown(0.016), 0.13), "XZ", -0.5, 0.85, SLOTS.index("black_trim"))
    for side, _ in SIDES:
        for z, cup, _, _ in (CLEAR_LAMP, HEADLIGHT, TAILLIGHT):
            add_cyl(bm, (side * LAMP_X, 0.35, z), cup - 0.001, 0.80, "Y", SLOTS.index("nose_paint"), CUP_SIDES)
    cutter = car.add("nose_cutters", bm, SLOTS)
    boolean_cut(shell, cutter)
    bpy.data.objects.remove(cutter, do_unlink=True)
    for v in shell.data.vertices:  # the inner edge of the windows' outer posts goes behind the cab's lining, which lay in the same plane
        if 0.44 < v.co.y < 0.46 and 1.30 < abs(v.co.x) < 1.46 and 1.84 < v.co.z < 2.62:
            v.co.x += math.copysign(0.005, v.co.x)
    shell.data.validate()
    dark_below_floor(shell.data, SLOTS, "black_trim")
    nose_uvs(shell.data, SLOTS.index("nose_paint"))
    shade_smooth(shell.data, 28)
    uncut.lay_on(shell.data, {SLOTS.index("nose_paint")})


def nose_uvs(mesh: bpy.types.Mesh, slot: int) -> None:
    uv = (mesh.uv_layers.get("UVMap") or mesh.uv_layers.new(name="UVMap")).data
    (x0, x1), (z0, z1) = paint.NOSE_LAT, paint.NOSE_UP
    for poly in mesh.polygons:
        if poly.material_index == slot:
            for li in poly.loop_indices:
                co = mesh.vertices[mesh.loops[li].vertex_index].co
                uv[li].uv = ((co.x - x0) / (x1 - x0), (co.z - z0) / (z1 - z0))


def grown(d: float) -> list[tuple[float, float]]:
    """The windshield's outline, its corners moved outward by d."""
    cx, cz = np.mean(WINDSHIELD, axis=0)
    return [(x + d * math.copysign(1, x - cx), z + d * math.copysign(1, z - cz)) for x, z in WINDSHIELD]  # d may be negative: inward


def on_front(bm: bmesh.types.BMesh, line: list[tuple[float, float]], lift: float) -> list[bmesh.types.BMVert]:
    return [bm.verts.new((x, front(x, z) - lift, z)) for x, z in line]


def build_windshield(car: Car) -> None:
    ahead = Vector((0, -1, 0))

    def ring(d: float) -> list[tuple[float, float]]:  # as many points on every ring
        line = rounded(grown(d), 0.135 + d, 7)
        out = []
        for i, (p, q) in enumerate(zip(line, line[1:] + line[:1])):
            k = 12 if i % 8 == 7 else 1
            out += [(p[0] + (q[0] - p[0]) * t / k, p[1] + (q[1] - p[1]) * t / k) for t in range(k)]
        return out
    bm = bmesh.new()  # one wide black rubber
    # Its inner lip hides the shell's edge (build_shell cuts it 16 mm outside the pane) and stops short of the parked wiper blade
    # [PHOTO] Millbrae: a fat outer bead, a groove, and a flat inner lip on the glass, 6 to 7 cm in all
    join(bm, [on_front(bm, ring(d), lift) for d, lift in ((0.046, 0.0), (0.041, 0.013), (0.024, 0.016), (0.012, 0.009), (-0.002, 0.003), (-0.004, -0.010))], 0, ahead)
    car.add("windshield_frame", bm, ["rubber"], smooth=45)
    bm = bmesh.new()
    sheet(bm, ring(-0.001), lambda x, z: (x, front(x, z) + 0.006, z), 0, ahead)
    car.add("windshield_glass_right", bm, ["glass_clear"], smooth=60)

    bm = bmesh.new()  # the wiper, parked across the pane's outer upper corner [PHOTO]
    for a, b, w in (((-0.97, 3.06), (-1.30, 2.45), 0.013), ((-0.93, 3.05), (-1.27, 2.43), 0.010), ((-1.22, 2.78), (-1.38, 2.12), 0.016)):
        pa, pb = (Vector((x, front(x, z) - 0.035, z)) for x, z in (a, b))
        turn = (pb - pa).to_track_quat("Z", "Y").to_matrix().to_4x4()
        set_mat(bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((pa + pb) / 2) @ turn @ Matrix.Diagonal((w, w, (pb - pa).length, 1))), 0)
    add_box(bm, (-1.04, front(-0.97, 3.06) - 0.05, 3.03), (-0.90, front(-0.97, 3.06) + 0.02, 3.09), 0)
    car.add("wiper", bm, ["black_trim"], smooth=40)


def patch_uvs(mesh: bpy.types.Mesh, slot: int, patch: str, area: tuple[float, float, float, float], up: int = 2) -> None:
    """Lay a small picture over an area (x0, x1, and two of z, or of y with up=1). The pictures stand in the nose's own picture
    where the gap in its foot is, so they cost no material (legacy_paint.c_front)."""
    uv = (mesh.uv_layers.get("UVMap") or mesh.uv_layers.new(name="UVMap")).data
    px0, px1, pz0, pz1 = paint.C_PATCHES[patch]
    (x0, x1), (z0, z1) = paint.NOSE_LAT, paint.NOSE_UP
    for poly in mesh.polygons:
        if poly.material_index == slot:
            for li in poly.loop_indices:
                co = mesh.vertices[mesh.loops[li].vertex_index].co
                a = min(max((co.x - area[0]) / (area[1] - area[0]), 0.01), 0.99)
                b = min(max((co[up] - area[2]) / (area[3] - area[2]), 0.02), 0.98)
                uv[li].uv = ((px0 + (px1 - px0) * a - x0) / (x1 - x0), (pz0 + (pz1 - pz0) * b - z0) / (z1 - z0))


def build_doors(car: Car) -> None:
    """The two leaves that shut the passage while this car leads: 1 cm proud, dark gaps round them, a cover strip over their seam,
    hinges, bolts and one framed latch [PHOTO]."""
    ahead = Vector((0, -1, 0))
    z0, z1 = DOOR_Z
    bm = bmesh.new()
    sheet(bm, rect(-DOOR_HALF - 0.009, DOOR_HALF + 0.009, z0 - 0.009, z1 + 0.009), lambda x, z: (x, front(x, z) - 0.006, z), 1, ahead)

    def plate(line: list[tuple[float, float]], lift: float, mat: int, foot: float = 0.003) -> None:
        sheet(bm, line, lambda x, z: (x, front(x, z) - lift, z), mat, ahead)
        join(bm, [on_front(bm, line, foot), on_front(bm, line, lift)], mat, ahead)
    for s, _ in SIDES:
        a, b = sorted((s * 0.002, s * DOOR_HALF))
        plate(dense(rounded(rect(a, b, z0, z1), 0.012, 3), LEAF_STEP), 0.012, 0)
        for z in (z1 - 0.040, z0 + 0.050):  # a bolt at the head and the foot of each leaf: a dark plate with a slot and a turned key
            y = front(s * 0.168, z) - 0.012
            add_box(bm, (s * 0.168 - 0.027, y - 0.012, z - 0.052), (s * 0.168 + 0.027, y + 0.004, z + 0.052), 2)
            add_box(bm, (s * 0.168 - 0.009, y - 0.014, z - 0.034), (s * 0.168 + 0.009, y - 0.010, z + 0.030), 1)
            add_cyl(bm, (s * 0.168, y - 0.018, z - 0.012), 0.011, 0.016, "Y", 2, 10)
        for z in (2.830, 2.285, 1.725, 1.160):  # [SCAN]
            y = front(s * DOOR_HALF, z) - 0.010
            for k, dz in enumerate((-0.029, 0.0, 0.029)):  # a hinge of three knuckles
                add_cyl(bm, (s * (DOOR_HALF + 0.003), y - 0.001, z + dz), 0.0065, 0.027, "Z", 0, 8)
    line = dense(rect(-0.030, 0.021, z0, z1), LEAF_STEP)  # as high as the leaves: it covers the notch between their round corners
    plate(line, 0.0165, 0, 0.011)
    sheet(bm, dense(rect(-0.0345, -0.030, z0, z1), LEAF_STEP), lambda x, z: (x, front(x, z) - 0.0142, z), 1, ahead)
    sheet(bm, dense(rect(0.021, 0.0235, z0, z1), LEAF_STEP), lambda x, z: (x, front(x, z) - 0.0142, z), 1, ahead)
    x0, x1, h0, h1 = -0.166, -0.036, 1.812, 2.016  # the latch: a raised rim round a shallow pan, a lever and its lock
    y = min(front(x, z) for x in (x0, x1) for z in (h0, h1)) - 0.012
    frame(bm, rounded(rect(x0, x1, h0, h1), 0.012, 2), rounded(rect(x0 + 0.014, x1 - 0.014, h0 + 0.014, h1 - 0.014), 0.008, 2), "XZ", y - 0.007, y + 0.030, 0)
    add_box(bm, (x0 + 0.010, y - 0.002, h0 + 0.010), (x1 - 0.010, y + 0.004, h1 - 0.010), 2)
    add_box(bm, (x1 - 0.026, y - 0.005, h0 + 0.013), (x1 - 0.013, y, h1 - 0.013), 1)  # the pan's dark side and head
    add_box(bm, (x0 + 0.013, y - 0.005, h1 - 0.024), (x1 - 0.026, y, h1 - 0.013), 1)
    add_cyl(bm, (-0.078, y - 0.008, 1.850), 0.015, 0.016, "Y", 1, 12)
    add_cyl(bm, (-0.078, y - 0.012, 1.850), 0.009, 0.016, "Y", 2, 10)
    turn = Matrix.Rotation(math.radians(35), 4, "Y")
    add_box(bm, (-0.136, y - 0.0075, 1.908), (-0.058, y - 0.003, 1.926), 1, turn)  # what shows behind the lever
    add_box(bm, (-0.142, y - 0.034, 1.920), (-0.062, y - 0.018, 1.937), 3, turn)
    add_cyl(bm, (-0.120, y - 0.012, 1.945), 0.013, 0.026, "Y", 3, 12)
    x, z = 0.645, 2.890  # a round stud beside the doors
    add_cyl(bm, (x, front(x, z) - 0.006, z), 0.021, 0.016, "Y", 2, 16, 0.016, Matrix.Rotation(math.pi, 4, "X"))
    leaves = car.add("nose_doors", bm, ["nose_paint", "black_trim", "cast_iron", "paint_white"], smooth=30)
    nose_uvs(leaves.data, 0)


def lamp_y(lamp: tuple[float, float, float, float]) -> float:
    """The lamps face straight ahead: level with the moulding at their outer edge, sunk in it at their inner one [PHOTO]."""
    return front(LAMP_X + lamp[2], lamp[0]) + 0.004


def build_lamps(car: Car) -> None:
    """Three lamps a side, each in a soft cup of the moulding, behind a screwed metal ring: a clear one, the headlight, the red one."""
    for side, name in SIDES:
        x = side * LAMP_X
        for (z, cup, ring, glass), picture in ((CLEAR_LAMP, "reflector"), (HEADLIGHT, "reflector"), (TAILLIGHT, "red")):
            y = lamp_y((z, cup, ring, glass))
            bm = bmesh.new()
            turns = [math.tau * k / CUP_SIDES for k in range(CUP_SIDES)]
            loops = []
            for r, sink in ((cup + 0.003, 0.004), (cup - 0.001, 0.0005), (cup - 0.010, 0.007)):
                loops.append([bm.verts.new((x + r * math.cos(t), front(x + r * math.cos(t), z + r * math.sin(t)) + sink, z + r * math.sin(t))) for t in turns])
            for r, d in ((ring + 0.010, -0.002), (ring - 0.004, 0.010)):
                loops.append([bm.verts.new((x + r * math.cos(t), max(y + d, front(x + (cup - 0.010) * math.cos(t), z + (cup - 0.010) * math.sin(t)) + 0.008), z + r * math.sin(t))) for t in turns])
            for p, q in zip(loops, loops[1:]):
                for i in range(CUP_SIDES):
                    f = bm.faces.new((p[i - 1], p[i], q[i], q[i - 1]))
                    f.normal_update()
                    away = f.calc_center_median() - Vector((x, y - 0.30, z))
                    if f.normal.dot(away) > 0:
                        f.normal_flip()
            lathe(bm, (x, y, z), [(ring, 0.030), (ring, -0.006), (ring - 0.005, -0.012), (glass + 0.012, -0.010), (glass + 0.005, -0.012), (glass, -0.006), (glass, 0.004)], 1)
            for k in range(4):
                t = math.radians(45 + 90 * k)
                r = (ring + glass) / 2 + 0.004
                add_cyl(bm, (x + r * math.cos(t), y - 0.012, z + r * math.sin(t)), 0.0048, 0.004, "Y", 3, 6)
            bowl = [(glass, 0.002), (0.86 * glass, 0.016), (0.55 * glass, 0.034), (0.0, 0.042)] if picture == "reflector" else [(glass, -0.004), (0.7 * glass, -0.010), (0.0, -0.013)]
            lathe(bm, (x, y, z), bowl, 2)
            part = car.add(f"lamp_housings_{name}_{('clear', 'head', 'tail')[(CLEAR_LAMP, HEADLIGHT, TAILLIGHT).index((z, cup, ring, glass))]}", bm,
                           ["nose_paint", "lamp_ring", "nose_paint", "underframe"], smooth=50)
            nose_uvs(part.data, 0)
            patch_uvs(part.data, 2, picture, (x - glass, x + glass, z - glass, z + glass))
        z, _, _, r = HEADLIGHT
        headlight_lens(car, f"headlight_{name}", side * LAMP_X, lamp_y(HEADLIGHT) - 0.003, z, r - 0.0005)
        z, _, _, r = TAILLIGHT
        bm = bmesh.new()
        lathe(bm, (side * LAMP_X, lamp_y(TAILLIGHT) - 0.006, z), [(r * 0.94, 0.0), (0.7 * r, -0.010), (0.0, -0.013)], 0, 28)
        car.add(f"taillight_{name}", bm, ["emit_taillight"], smooth=60)


def build_signs(car: Car) -> None:
    x0, x1, z0, z1 = MARKER
    y = L.C_FACE_Y - 0.03
    bm = bmesh.new()
    outer, inner = rounded(rect(x0, x1, z0, z1), 0.006, 1), rounded(rect(x0 + 0.014, x1 - 0.014, z0 + 0.014, z1 - 0.014), 0.004, 1)
    frame(bm, outer, inner, "XZ", y, y + 0.024, 0)  # a thin rim round the sunk lens
    add_box(bm, (x0 + 0.004, y + 0.014, z0 + 0.004), (x1 - 0.004, y + 0.30, z1 - 0.004), 1)
    for x in (-0.052, 0.052):  # two wire guards ahead of it [SCAN], the two darker lines on the lit lens in the photo
        for a, b in (((x, y + 0.004, z0 + 0.010), (x, y - 0.026, z0 + 0.010)), ((x, y - 0.026, z0 + 0.010), (x, y - 0.026, z1 - 0.010)), ((x, y - 0.026, z1 - 0.010), (x, y + 0.004, z1 - 0.010))):
            pa, pb = Vector(a), Vector(b)
            axis = "Y" if abs(pa.y - pb.y) > 0.01 else "Z"
            add_cyl(bm, tuple((pa + pb) / 2), 0.0032, (pa - pb).length, axis, 2, 6)
    car.add("marker_bar_housing", bm, ["lamp_box", "cast_iron", "steel"], smooth=30)
    bm = bmesh.new()
    quad_uv(bm, [(a, y + 0.009, c) for a, c in rect(x0 + 0.012, x1 - 0.012, z0 + 0.012, z1 - 0.012)])
    car.add("marker_bar", bm, ["emit_marker"])
    x0, x1, z0, z1 = SIGN_PANEL
    corners = [(x, front(x, 1.75) + 0.034, z) for x, z in rect(x0, x1, z0, z1)]  # it follows the slanted pane
    bm = bmesh.new()
    quad_uv(bm, corners)
    car.add("destination_sign_panel", bm, ["destination_sign"])
    bm = bmesh.new()
    back = [bm.verts.new((x + (0.015 if x == x1 else -0.015), y + 0.010, z + (0.015 if z == z1 else -0.015))) for x, y, z in corners]  # 1 cm behind: closer, the web copy's rounding put it over the first letters
    f = bm.faces.new(back)
    f.normal_update()
    if f.normal.y > 0:
        f.normal_flip()
    car.add("destination_sign_box", bm, ["black_trim"])


def build_step(car: Car) -> None:
    """The step over the coupler: a thin aluminium channel held ahead of the front on two arms, open behind, and the tread plates that
    slope down to it from the doors [PHOTO][SCAN]."""
    half, z0, z1, y0 = BEAM
    bm = bmesh.new()
    prism(bm, rect(-half, half, z0, z1), "XZ", y0, y0 + 0.010, 0)
    beam = car.add("anticlimber", bm, ["nose_paint", "underframe"])
    bm = bmesh.new()
    middle = (z0 + z1) / 2 - 0.002
    for x in (-0.222, 0.252):
        add_cyl(bm, (x, y0, middle), 0.045, 0.10, "Y", 0, 24)
    add_box(bm, (-0.150, y0 - 0.05, middle - 0.050), (0.163, y0 + 0.05, middle + 0.058), 0)
    holes = car.add("step_cutters", bm, ["nose_paint", "underframe"])
    boolean_cut(beam, holes)
    bpy.data.objects.remove(holes, do_unlink=True)
    patch_uvs(beam.data, 0, "beam", (-half, half, z0, z1))

    bm = bmesh.new()
    for z in (z0, z1 - 0.008):  # the channel's two lips
        add_box(bm, (-half, y0 + 0.010, z + 0.0005), (half, y0 + 0.055, z + 0.0075), 0)
    add_box(bm, (-0.16, y0 + 0.024, middle - 0.052), (0.17, y0 + 0.032, middle + 0.006), 0)  # what one sees through the slot
    face = L.C_FACE_Y
    rows = ((face - 0.010, 1.008, 0.500), (0.112, 0.990, 0.512), (0.108, 0.986, 0.590), (y0 - 0.004, z1 + 0.0035, 0.625))
    for (ya, za, xa), (yb, zb, xb) in (rows[:2], rows[2:]):
        top = [(-xa, ya, za), (xa, ya, za), (xb, yb, zb), (-xb, yb, zb)]
        up = [bm.verts.new(c) for c in top]
        low = [bm.verts.new((x, y, z - 0.006)) for x, y, z in top]
        faces = [bm.faces.new(up), bm.faces.new(low)] + [bm.faces.new((up[i - 1], up[i], low[i], low[i - 1])) for i in range(4)]
        for f in faces:
            f.material_index = 1
        bmesh.ops.recalc_face_normals(bm, faces=faces)
    for side, _ in SIDES:
        a, b = sorted((side * 0.905, side * 0.935))
        add_box(bm, (a, 0.185, 0.895), (b, front(MOUTH_HALF, 0.95) + 0.03, 0.985), 2)  # a white ear on the moulding, and the arm to the step
        add_box(bm, (a + 0.004, y0 + 0.012, 0.850), (b - 0.004, 0.30, 0.900), 3)
        for y in (0.205, 0.255):
            add_cyl(bm, (side * 0.92, y, 0.912), 0.007, 0.034, "X", 3, 8)
    for x in BEAM_BOLTS:
        for z in (z0 + 0.30 * (z1 - z0), z0 + 0.68 * (z1 - z0)):  # a hexagon head on a dark washer
            add_cyl(bm, (x, y0 - 0.0005, z), 0.0125, 0.003, "Y", 3, 14)
            add_cyl(bm, (x, y0 - 0.0045, z), 0.0085, 0.009, "Y", 0, 6)
    for lo, hi in (((-1.02, 0.60, 0.50), (1.02, 0.63, 1.03)), ((-1.02, 0.34, 0.56), (-0.965, 0.62, 1.02)), ((0.965, 0.34, 0.56), (1.02, 0.62, 1.02)),
                   ((-0.17, 0.42, 0.44), (0.17, 1.40, 0.74))):  # the dark room behind the gap, and the draft gear
        add_box(bm, lo, hi, 3)
    lid = [(x, front(x, 1.02) + 0.012) for x in (-0.99, -0.8, -0.6, -0.4, -0.2, 0.0, 0.2, 0.4, 0.6, 0.8, 0.99)]
    prism(bm, [*lid, (0.99, 0.62), (-0.99, 0.62)], "XY", 1.012, 1.03, 3)  # its ceiling, inside the moulding all along
    gear = car.add("step_plates", bm, ["nose_paint", "nose_paint", "paint_white", "underframe"], smooth=30)
    patch_uvs(gear.data, 0, "beam", (-half, half, z0, z1))
    patch_uvs(gear.data, 1, "tread", (-0.625, 0.625, y0, face), 1)


def build_front_gear(car: Car) -> None:
    """The horn, the coupler's pin and its bracket, the rods at the corners that keep people out of the gap between two cars, the aerial."""
    build_step(car)
    bm = bmesh.new()
    x, y, z = -0.80, 0.115, 0.655  # the horn: an open grey bell with a bolt in its throat [PHOTO][SCAN]
    lathe(bm, (x, y, z), [(0.030, 0.17), (0.036, 0.10), (0.064, 0.042), (0.105, 0.002), (0.103, -0.004), (0.070, 0.035), (0.045, 0.075), (0.034, 0.120)], 0, 22)
    lathe(bm, (x, y, z), [(0.034, 0.119), (0.0, 0.119)], 2, 12)
    lathe(bm, (x, y + 0.055, z), [(0.017, 0.07), (0.017, 0.004), (0.012, 0.0), (0.0, -0.002)], 1, 12)
    add_box(bm, (x - 0.030, y + 0.16, z - 0.03), (x + 0.030, 0.62, z + 0.03), 2)
    x, z = PIN_U, LEGACY_COUPLER_Z  # the pin's part ahead of the coupler's face: the game takes that face from the coupler's own bounds
    lathe(bm, (x, 0.0, z), [(0.036, 0.02), (0.036, PIN_TIP_Y + 0.105), (0.027, PIN_TIP_Y + 0.098), (0.027, PIN_TIP_Y + 0.082), (0.036, PIN_TIP_Y + 0.075), (0.036, PIN_TIP_Y + 0.040)], 3, 18)  # its sleeve, rusty [PHOTO] BART_coupler_March_2018
    lathe(bm, (x, 0.0, z), [(0.036, PIN_TIP_Y + 0.040), (0.013, PIN_TIP_Y + 0.004), (0.0, PIN_TIP_Y)], 1, 18)
    bracket = [(0.33, 0.445), (0.60, 0.425), (0.93, 0.435), (0.93, 0.690), (0.775, 0.690), (0.765, 0.610), (0.65, 0.535), (0.33, 0.495)]
    prism(bm, bracket, "XZ", 0.400, 0.412, 0)  # a cast bracket on the car's left [PHOTO], [SCAN] car 349
    add_box(bm, (0.918, 0.33, 0.435), (0.930, 0.40, 0.690), 0)
    for a, b in ((0.82, 0.652), (0.88, 0.648), (0.48, 0.462), (0.57, 0.464), (0.66, 0.468)):
        add_cyl(bm, (a, 0.399, b), 0.012, 0.004, "Y", 2, 10)
    car.add("horn", bm, ["cast_iron", "chrome", "underframe", "coupler_hood"], smooth=40)
    bm = bmesh.new()
    for side, _ in SIDES:
        for z in RODS_Z["front", side]:
            add_rod(bm, side * (corner(z) - 0.012), ROD_FOOT_Y, z, -1, ROD_FOOT_Y - ROD_TIP_Y, 0, 1, True)
    car.add("end_fittings_front", bm, ["paddle", "cast_iron"], smooth=40)
    bm = bmesh.new()  # the aerial over the cab: one fat capsule with a joint round it, on a low base [PHOTO] cars at Millbrae and 372
    x, z = 0.10, L.ROOF_Z + 0.125
    turn = Matrix.Translation((x, 1.05, z)) @ Matrix.Rotation(math.pi / 2, 4, "Z")
    cap = bmesh.new()
    for s in (0.0, math.pi):
        lathe(cap, (0, 0, 0), [(0.054, 0.0), (0.055, -0.040), (0.049, -0.066), (0.032, -0.086), (0.0, -0.095)], 0, 16)
        bmesh.ops.rotate(cap, verts=cap.verts, matrix=Matrix.Rotation(math.pi, 3, "Z"))
    cap.transform(turn)
    mesh = bpy.data.meshes.new("caps")
    cap.to_mesh(mesh)
    cap.free()
    bm.from_mesh(mesh)
    bpy.data.meshes.remove(mesh)
    add_cyl(bm, (x, 1.05, z), 0.0575, 0.008, "X", 1, 16)
    add_box(bm, (x - 0.075, 0.99, L.ROOF_Z - 0.02), (x + 0.075, 1.11, z - 0.036), 1)
    car.add("nose_aerial", bm, ["paddle", "lamp_box"], smooth=40)


def build_cab_from_outside(car: Car) -> None:
    """A plain console, seat and wall, seen through the glass."""
    bm = bmesh.new()
    add_box(bm, (-1.42, 0.62, 1.15), (-0.52, 0.95, 1.705), 0)
    add_box(bm, (-1.30, 0.75, 1.705), (-0.70, 0.98, 1.92), 0)
    add_box(bm, (-1.20, 1.25, 1.38), (-0.72, 1.62, 1.48), 1)
    add_box(bm, (-1.18, 1.56, 1.48), (-0.74, 1.66, 2.02), 1)
    add_box(bm, (-1.30, L.C_CAB_BACK - 0.022, L.FLOOR_Z), (1.30, L.C_CAB_BACK - 0.016, 3.02), 2)
    car.add("cab_from_outside", bm, ["recess", "black_trim", "steel"])


def build_nose(car: Car) -> None:
    for part in (build_shell, build_windshield, build_doors, build_lamps, build_signs, build_front_gear, build_cab_from_outside):
        part(car)
