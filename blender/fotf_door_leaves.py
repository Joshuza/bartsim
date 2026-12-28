"""The passenger door leaves of the Fleet of the Future cars, and the door lamps that light
while they are open.

Imported by build_fotf_car.py and build_fotf_e_car.py; nothing here runs on its own. Each leaf
is its own object (door_<side>_<n><a|b>) with its glass as a child, and fotf_doors.py keys its
opening and closing clips. Also made here, one object per side:
  door_lamps_<side>       the lamp under the roof fairing beside each doorway, and the round lamp on
                          the rear end wall
  door_indicators_<side>  the small black box with red LEDs at the top of the door post, inside
  door_halo_<side>        the red light the lamps throw on the steel and the fairing round them,
                          a see-through picture (fotf_door_halo) the simulator shows with them
The lamps use the material fotf_door_lamp_<side>, exported unlit (no emission): the simulator
lights it while that side's doors are open (sim/src/doors.js).

What the leaves look like (photos in data/car_images/, credits in docs/car-sources.csv)
  [PHOTO] commons_187944673 (Lake Merritt, January 2026) and commons_194890618 (Civic Center,
          June 2026): the leaf hangs outside the body, 5 cm proud, with a black rubber edge all
          round. It is the same brushed metal, curved like the side, and the belt line runs
          across it. Its window is one flat sheet of glossy dark glass with no frame. Open
          leaves stand in front of the side, beside a doorway about 1.35 m wide.
  [PHOTO] The same two at full size (5539 and 5712 px wide): one lamp to a doorway, under the edge of the
          fairing over the middle of the first window to the right for someone facing the car. Its lens is
          about 8 cm long and hangs 3 cm. The smaller red spots by it are its reflections in the steel and
          the window's rubber. Unlit it is clear, with metal at both ends (commons_83071333
          with the doors shut). commons_67038539 shows the same on a D car. commons_194890618 also shows a
          lamp of that shape before the first door, unlit while the others are lit; seen on the left
          side of an E car's front end only, so ASSUMPTION: also at the opposite corner of both cars. The
          steel and the white fairing are red for about 40 cm round them (also commons_83071333).
  [PHOTO] Cars 4008 and 4002: a round red lamp lit on the end wall
          while the doors are open. In commons_194890618 the same two round fittings are dark
          with the doors open, so ASSUMPTION: only the rear end's upper one lights.
  [PHOTO] commons_90399746, commons_184221171 and the video frames in fotf_detail_reference/
          (reference only: "BART Fleet of the Future, Full Door Opening and Closing Sequence",
          BART Rider Sights, 2023): inside, the leaf is brushed grey metal; shut leaves meet in one
          black line of rubber with no gap, and each has a small white plate under its window.
  [PHOTO] commons_63270219 (October 2016), commons_90399746: the black indicator box with red LEDs at
          the top of both door posts.
"""
from __future__ import annotations

import bmesh
import bpy
import numpy as np

from fotf_doors import animate_leaf
from fotf_layout import (CORNER_SEG, INNER_CORNER_SEG, DOOR_HALF, DOOR_LEAF, DOOR_PROUD, DOOR_TRAVEL, DOOR_WINDOW, DOOR_Z, FAIRING, FAIRING_Z, LIV_Z, POST_Y,
                         half_width, post_face)
from fotf_paint import SPARE_RUBBER
from fotf_parts import (WORK, Car, add_box, add_cyl, band_outline, flank_bands, flank_ring, flank_sheet, linear, livery_uvs,
                        principled, rect, rounded, write_image)
from fotf_saloon_parts import SIGN_BOXES, SIGN_SHEET
from fotf_side_detail import add_sticker, leaf_sticker, sticker_uvs

INNER_LIFT = 0.005  # the closed leaf's inner face clears the skin by this
EDGE_W = 0.016  # the black rubber edge seen on the leaf's face
FRIT_W = 0.022  # the opaque black border of the leaf's glass
LEAF_R, GLASS_R = 0.02, 0.09  # corner radii of the leaf and of its glass seen from outside
LEAF_STEP = 0.10  # points up the leaf's face and rubber edge, fine enough to keep the published width over the doors

# The window and its rubber, seen from inside. No drawing is published, so these are
# measured on photos, as fractions of the part of a shut leaf seen from inside: from the meeting line to
# the doorway's edge, 0.68 m (fotf_layout.DOOR_HALF; the leaf's other 0.12 m is behind the door post).
#   [REF] YouTube -4fLT-KC5Ag (BART Rider Sights, 2023), frame at 1 s, the right leaf at the window's
#         middle (reference only, data/car_images/fotf_detail_reference/): visible leaf 142 px; the
#         seal of both leaves 11 px (0.08, so 2.6 cm a leaf); grey between seal and rubber 8 px (0.06);
#         window to the rubber's outer edge 119 px (0.84, 0.57 m); grey past it to the doorway's edge 8 px
#         (0.06, 4 cm). So the window runs from 0.07 m to 0.64 m from the meeting line.
#         The rubber is 8 px on the sides and about 10 px at the foot (0.035 m); the outer corners of
#         the rubber turn through about 30 px each way (about 0.12 m), the glass's inner corners about
#         20 px. Its top is 6 px under the door header (2.80 m) on a 309 px tall window.
#   [PHOTO] commons_194890618 (Evan0512, CC BY 4.0, outside, an open leaf, whole 0.80 m leaf seen):
#         margin 0.085 of the leaf on the meeting side (0.07 m) and 0.19 on the outer side (0.15 m),
#         glass 0.72 of the leaf (0.58 m). This photo foreshortens the meeting side and the inside ones
#         the outer side, and the two agree within 1 cm.
#   [PHOTO] commons_90399746 (Sharon Hahn Darlin, CC BY 2.0, inside, both near doors, oblique): the
#         same narrow grey on the outer side and wider grey beside the seal, the thick rubber with
#         round corners, and grey between the header and the rubber, about 0.05 of the window's height.
# The window sits in DOOR_WINDOW (fotf_layout.py); the bottom, 1.91 m, is where the last measurement put
# the inside black, and the top is 3 cm under the header so the rubber
# shows below it as in the photos.
GASKET_W = 0.035  # the black rubber round the glass, inside
GASKET_R = 0.12  # its outer corners
SEAL_W = 0.026  # the rubber along each leaf's meeting edge, inside: shut, the two make one black line about 5 cm wide
SEAL_LAP = 0.004  # how far it stands past the leaf's edge, so the two seals overlap and no grey shows between them
SEAL_LIFT = INNER_LIFT - 0.001  # just inside the grey face, so the grey can run under the seal's edge without flicker
# The rubber round the window stands 2 mm in front of the grey face. With the window's top 3 cm under the header
# the two rings fold over each other at the top corners, and at one depth they flickered there.
GASKET_LIFT = INNER_LIFT - 0.002
LAMP_HALF, LAMP_CAP = 0.042, 0.008  # half the lens's length, and the metal at each end of it
LAMP_X = (1.413, 1.456)  # from outside the window's frame to inside the fairing's edge
LAMP_FOOT = FAIRING_Z - 0.030
INDICATOR_Z = 2.74
# The indicator's red LEDs: a block of 3 by 3 dots at the end of the black box nearest the doorway, about a
# fifth of its length [PHOTO] commons_63270219 (lit, the post on the doorway's right) and the 12 s frame of
# the door video in fotf_detail_reference/ (lit, the post on its left). It was one red bar in the middle.
DOT, DOT_PITCH = 0.007, 0.011
DOTS_FROM_MIDDLE = 0.045  # the block's middle from the box's middle, toward the doorway
HALO_HALF, HALO_DOWN = 0.55, 0.34  # how far the lamps' red light reaches along the side and down it
SIDES = ((1, "left"), (-1, "right"))


def add_materials(car: Car) -> None:
    def plain(name: str, rgb, roughness: float) -> bpy.types.Material:
        mat = bpy.data.materials.new(f"fotf_{name}")
        bsdf = principled(mat)
        bsdf.inputs["Base Color"].default_value = linear(rgb)
        bsdf.inputs["Roughness"].default_value = roughness
        mat.use_backface_culling = True
        return mat

    for _, name in SIDES:  # unlit; the simulator sets the emission while the doors are open
        car.mats[f"door_lamp_{name}"] = plain(f"door_lamp_{name}", (150, 146, 142), 0.2)  # clear lenses
    car.mats["door_halo"] = halo_material()
    inside = car.mats["door_inside"] = plain("door_inside", (150, 150, 148), 0.45)  # lit by the saloon's lamps: part of it is emission
    principled(inside).inputs["Emission Color"].default_value = linear((160, 161, 160))
    principled(inside).inputs["Emission Strength"].default_value = 0.42


def halo_material() -> bpy.types.Material:
    """A red that fades out from the middle of its picture's top edge: light, so it is emission."""
    h, w = 32, 64
    x, z = np.meshgrid((np.arange(w) + 0.5) / w * 2 - 1, (np.arange(h) + 0.5) / h)
    alpha = np.clip(1 - np.hypot(x, z), 0, 1) ** 2.2 * 0.8
    red = np.broadcast_to(np.array((255, 30, 18)) / 255, (h, w, 3))
    image = write_image(red, WORK / "tex" / "door_halo.png", alpha=alpha)
    mat = bpy.data.materials.new("fotf_door_halo")
    bsdf, tex = principled(mat), mat.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tex.extension = "EXTEND"  # or the bright top edge comes round as a red line at the foot
    links = mat.node_tree.links
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = 1.0
    bsdf.inputs["Emission Color"].default_value, bsdf.inputs["Emission Strength"].default_value = linear((255, 30, 18)), 1.0
    mat.surface_render_method = "BLENDED"
    mat.use_backface_culling = True
    return mat


def lamp_places(doors: tuple[float, ...], frames: list[tuple[float, float]], side: int) -> tuple[list[float], list[float]]:
    """Along the car: the lamp of each doorway, over the first window to its right for someone facing this side, and
    the unlit one over the last window before the first of these doorways, where that end has a pair of windows."""
    middles = [(a + b) / 2 for a, b in frames]
    beside = lambda door, way: sorted((m for m in middles if (m - door) * way > 0), key=lambda m: abs(m - door))  # noqa: E731
    first = beside(doors[0] if side > 0 else doors[-1], -side)
    return [beside(c, side)[0] for c in doors], first[:1] if len(first) > 1 else []


def build_halos(car: Car, lamps: list[float], side: int, name: str) -> None:
    """The red light round each lamp: a sheet just off the side below them and a strip on
    the fairing's face above them, in one picture that is brightest at the lamp."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()
    under = [(half_width(z) + 0.0185, z, (FAIRING_Z - z) / HALO_DOWN) for z in (FAIRING_Z - 0.002, 2.72, 2.58, FAIRING_Z - HALO_DOWN)]
    above = [(x + 0.002, z, 0.12 + (z - FAIRING_Z) / 0.16) for x, z in FAIRING[2:6]]
    for middle in lamps:
        for rows in (under, above):
            for (xa, za, va), (xb, zb, vb) in zip(rows[:-1], rows[1:]):
                corners = [(xa, -1, za, va), (xa, 1, za, va), (xb, 1, zb, vb), (xb, -1, zb, vb)]
                face = bm.faces.new([bm.verts.new((side * x, middle + k * HALO_HALF, z)) for x, k, z, _ in corners])
                for loop, (_, k, _, v) in zip(face.loops, corners):
                    loop[uv].uv = (0.5 + 0.5 * k, 1 - min(v, 1.0))
                face.normal_update()
                if face.normal.x * side < 0:
                    face.normal_flip()
    halo = car.empty(f"door_halo_{name}", car.exterior)
    car.add(f"door_halo_sheet_{name}", bm, ["door_halo"], parent=halo, smooth=60)


def flip_new(bm: bmesh.types.BMesh, before: set) -> None:
    """Turn the faces added since `before` to look into the car."""
    bmesh.ops.reverse_faces(bm, faces=[f for f in bm.faces if f not in before])


def plain_colour(mesh: bpy.types.Mesh, slot: int, strip_z: float) -> None:
    """Colour the faces of a slot from a plain strip of the livery picture, then fold the slot into
    the first one, so the leaf is one material (fotf_paint.SPARE_RUBBER)."""
    uv = mesh.uv_layers["UVMap"].data
    for poly in mesh.polygons:
        if poly.material_index == slot:
            poly.material_index = 0
            for li in poly.loop_indices:
                uv[li].uv = (0.5, 0.5 * (strip_z - LIV_Z[0]) / (LIV_Z[1] - LIV_Z[0]))


def add_plate(bm: bmesh.types.BMesh, middle: float, side: int, slot: int) -> None:
    """The small plate under a leaf's window, inside [PHOTO] commons_90399746."""
    corners = [(middle + k * 0.07, z) for k, z in ((-1, 1.805), (1, 1.805), (1, 1.887), (-1, 1.887))]
    face = bm.faces.new([bm.verts.new((side * (half_width(z) + INNER_LIFT - 0.007), y, z)) for y, z in corners])
    face.material_index = slot
    face.normal_update()
    if face.normal.x * side < 0:
        face.normal_flip()


def plate_picture(mesh: bpy.types.Mesh, slot: int, side: int, box: str) -> None:
    """Lay one of the printed signs over the faces of a slot, the right way round for someone inside."""
    x0, y0, x1, y1 = SIGN_BOXES[box]
    uv = mesh.uv_layers["UVMap"].data
    for poly in (f for f in mesh.polygons if f.material_index == slot):
        points = [mesh.vertices[i].co for i in poly.vertices]
        ys, zs = [p.y for p in points], [p.z for p in points]
        for li, p in zip(poly.loop_indices, points):
            u, v = (p.y - min(ys)) / (max(ys) - min(ys)), (p.z - min(zs)) / (max(zs) - min(zs))
            u = 1 - u if side > 0 else u
            uv[li].uv = ((x0 + 1 + u * (x1 - x0 - 2)) / SIGN_SHEET[0], 1 - (y1 - 1 - v * (y1 - y0 - 2)) / SIGN_SHEET[1])


def build_leaf(car: Car, name: str, y0: float, y1: float, side: int, meeting: float, livery_span: tuple[float, float],
               sticker: tuple[str, float] | None = None) -> bpy.types.Object:
    """One leaf between y0 and y1: the painted metal face round its window and the rubber, both in the livery
    material, and the grey inner face with its plate; its glass is a child that moves with it. sticker: the kind and
    front edge of the sticker on its face, if it has one (fotf_side_detail.py)."""
    paint, inner, plate = range(3)
    stuck = 3 if sticker else None
    rubber = 4 if sticker else 3
    last = meeting == y1  # whether the leaf meets its neighbour at its rear edge
    from_meeting, from_outer, wz0, wz1 = DOOR_WINDOW
    glass = (y0 + from_outer, y1 - from_meeting, wz0, wz1) if last else (y0 + from_meeting, y1 - from_outer, wz0, wz1)
    clear = (glass[0] + FRIT_W, glass[1] - FRIT_W, glass[2] + FRIT_W, glass[3] - FRIT_W)
    hole = rounded(rect(*glass), GLASS_R, CORNER_SEG)
    bm = bmesh.new()
    face = band_outline((y0, y1, *DOOR_Z), LEAF_R, EDGE_W)  # the rubber edge's inner ring: the two meet point for point
    flank_ring(bm, face, hole, DOOR_PROUD, side, paint, LEAF_STEP)
    flank_bands(bm, (y0, y1, *DOOR_Z), LEAF_R, [(0.0, INNER_LIFT), (0.0, DOOR_PROUD - 0.006), (EDGE_W, DOOR_PROUD)], side, rubber, LEAF_STEP)
    flank_ring(bm, hole, rounded(rect(*clear), GLASS_R - FRIT_W, CORNER_SEG), DOOR_PROUD, side, rubber)
    before = set(bm.faces)
    # Inside: the grey face round the rubber, the rubber round the glass (inside the glass's outline, so it
    # hides the frit's edge), and the seal, which stands past the meeting edge with the grey running under it.
    gasket = rounded(rect(*glass), GASKET_R, INNER_CORNER_SEG)
    sight = rounded(rect(glass[0] + GASKET_W, glass[1] - GASKET_W, wz0 + GASKET_W, wz1 - GASKET_W), GASKET_R - GASKET_W, INNER_CORNER_SEG)
    under_seal = SEAL_W - 0.003
    grey = (y0, y1 - under_seal) if last else (y0 + under_seal, y1)
    flank_ring(bm, rounded(rect(*grey, *DOOR_Z), 0.004), gasket, INNER_LIFT, side, inner)
    flank_ring(bm, gasket, sight, GASKET_LIFT, side, rubber)
    seal = (y1 - SEAL_W, y1 + SEAL_LAP) if last else (y0 - SEAL_LAP, y0 + SEAL_W)
    flank_sheet(bm, *seal, *DOOR_Z, SEAL_LIFT, side, rubber, 0.002)
    add_plate(bm, meeting + (-0.17 if last else 0.17), side, plate)
    flip_new(bm, before)
    if sticker:
        add_sticker(bm, sticker[1], side, stuck)
    leaf = car.add(name, bm, ["livery", "door_inside", "saloon_signs", *(["side_detail"] if sticker else []), "livery"], smooth=40)
    livery_uvs(leaf.data, paint, *livery_span)
    plain_colour(leaf.data, rubber, SPARE_RUBBER[0])
    leaf.data.materials.pop()  # the rubber's slot, now empty
    plate_picture(leaf.data, plate, side, "door_hold" if last == (side < 0) else "door_lean")  # "hold" on the reader's left
    if sticker:
        sticker_uvs(leaf.data, stuck, side, sticker[0])

    bm = bmesh.new()
    flank_sheet(bm, *clear, DOOR_PROUD, side, 0, GLASS_R - FRIT_W, CORNER_SEG)
    car.add(name.replace("door_", "door_glass_", 1), bm, ["glass_door"], parent=leaf, smooth=40)
    return leaf


def build_lamps(car: Car, doors: tuple[float, ...], lamps: list[float], unlit: list[float], side: int, name: str,
                end_wall_y: float) -> None:
    """Under the fairing over the window beside each doorway: one clear lens between two metal caps. On the rear end
    wall: the round red lamp."""
    bm = bmesh.new()
    lo, hi = sorted(side * x for x in LAMP_X)
    for y in (*lamps, *unlit):
        for end in (-1, 1):  # the caps stand 2 mm past the lens all round
            a, b = sorted((y + end * LAMP_HALF, y + end * (LAMP_HALF + LAMP_CAP)))
            add_box(bm, (lo - 0.002, a, LAMP_FOOT - 0.002), (hi + 0.002, b, FAIRING_Z + 0.002), 0)
        add_box(bm, (lo, y - LAMP_HALF - 0.004, LAMP_FOOT), (hi, y + LAMP_HALF + 0.004, FAIRING_Z + 0.002), 1 if y in lamps else 2)
    add_cyl(bm, (side * (half_width(1.62) - 0.33), end_wall_y + 0.030, 1.62), 0.055, 0.02, "Y", 1, 20)
    car.add(f"door_lamps_{name}", bm, ["steel", f"door_lamp_{name}", "recess"])

    bm = bmesh.new()  # inside: at the top of both door posts, on their faces toward the aisle
    wall = side * (post_face(INDICATOR_Z) + 0.012)
    lens = wall - side * 0.035
    for c in doors:
        for e in (-1, 1):
            y = c + e * sum(POST_Y) / 2
            add_box(bm, (lens, y - 0.07, INDICATOR_Z - 0.032), (wall, y + 0.07, INDICATOR_Z + 0.032), 0)
            indicator_dots(bm, lens - side * 0.0015, y - e * DOTS_FROM_MIDDLE, side)
    car.add(f"door_indicators_{name}", bm, ["rubber", f"door_lamp_{name}"])


def indicator_dots(bm: bmesh.types.BMesh, x: float, y_middle: float, side: int) -> None:
    """The red LEDs of one indicator: a small square block of dots, flat quads facing the aisle."""
    offsets = [(k - 1) * DOT_PITCH for k in range(3)]
    h = DOT / 2
    for dy in offsets:
        for dz in offsets:
            y, z = y_middle + dy, INDICATOR_Z + dz
            face = bm.faces.new([bm.verts.new((x, y + a, z + b)) for a, b in ((-h, -h), (h, -h), (h, h), (-h, h))])
            face.material_index = 1
            face.normal_update()
            if face.normal.x * side > 0:  # toward the aisle, away from the post
                face.normal_flip()


def build_door_leaves(car: Car, doors: tuple[float, ...], frames: list[tuple[float, float]], livery_span: tuple[float, float], end_wall_y: float) -> None:
    """All leaves with their open and close animations (fotf_doors.py), then the door lamps and
    the indicators. frames: the windows, front to rear. livery_span: the body's front end and length, for the paint."""
    add_materials(car)
    along = tuple(c - livery_span[0] for c in doors)  # from the body's front end, as fotf_paint has them
    for side, name in SIDES:
        for i, c in enumerate(doors, 1):
            for leaf, (y0, y1) in (("a", (c - DOOR_LEAF, c)), ("b", (c, c + DOOR_LEAF))):
                sticker = leaf_sticker(along, side, y0, y1, livery_span[0])
                obj = build_leaf(car, f"door_{name}_{i}{leaf}", y0, y1, side, y1 if leaf == "a" else y0, livery_span, sticker)
                animate_leaf(obj, side, -1 if leaf == "a" else 1, DOOR_TRAVEL)
        lamps, unlit = lamp_places(doors, frames, side)
        build_lamps(car, doors, lamps, unlit, side, name, end_wall_y)
        build_halos(car, lamps, side, name)
    bpy.context.scene.frame_set(0)  # before every door clip: the leaves shut (fotf_doors.py)
