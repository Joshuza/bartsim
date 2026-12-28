"""Parts shared by the Fleet of the Future D car (cab car) and E car (no cab).

Imported by blender/build_fotf_car.py and build_fotf_e_car.py, which build the cars
headless. Everything here is the same on both cars: the materials, the Blender helpers, the
openings cut into the shell, glTF export and the preview scene for renders. The dimensions and
the cross-section are in fotf_layout.py, the drawn paint in fotf_paint.py, the side's windows
and roof fairing in fotf_side.py, trucks and underfloor boxes in fotf_underframe.py, couplers,
plain car ends and roof fittings in fotf_fittings.py.

Blender frame for both cars: x = the car's left, y = toward the rear, z = up, origin on the
track centreline at top of rail. Source tags ([PUB], [PHOTO], [RECALL], INVENTED) are
explained in the header of build_fotf_car.py.
"""
from __future__ import annotations

import csv
import json
import math
import struct
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from fotf_doors import clip_names
from fotf_layout import (END_CORNER_SEG, END_DOOR_WINDOW, END_DOOR_WINDOW_R, GAUGE, HW, LENGTH_OVER_COUPLERS, LIV_Z, WIDTH, WIDTH_AT_DOORS,
                         WINDOW_R, WINDOW_Z, door_opening, half_width, opening, section_loop)

ROOT = Path(__file__).resolve().parents[1]
PHOTOS = ROOT / "data" / "car_images"
WORK = ROOT / "data" / "train"
# Where the finished cars go; "--out data/train/trial" builds a trial without touching the shipped ones.
OUT = ROOT / (sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "assets/train")
TRI_BUDGET, SIZE_BUDGET = 80_000, 7.6e6  # per car with its saloon, so a train of ten runs in a browser.
# Players load the web copy, which is a fraction of it.
# The size is that of the model as built: the D car is about 5 MB.
# The simulator loads the packed copy (fotf_d_car.web.glb), about a quarter of that. The light bakes alone
# move it by a few KB from build to build, so the budget leaves some room.
# The cab interior has its own budget: the simulator draws it only in the cab view, where it
# hides the lead car's exterior, so the two are never drawn together.
CAB_TRI_BUDGET = 40_000

# Photos the model is compared with: name, file, azimuth and elevation of the camera seen
# from the D car's nose (degrees, positive azimuth = car's left; from spotter_fotf/measure.json),
# distance (m), nose scale (px/m) and the pixel where the middle of the end door sits.
SHOTS = [
    ("head_on", "fotf/commons_63270197_BART_D_car_on_display_at_Dublin_Pleasanton_Octob.jpg", -7.7, 2.1, 16.7, 293, (1122, 667)),
    ("three_quarter_left", "fotf/commons_109969477_Future_Fleet_Open_House_at_El_Cerrito_Del_Norte_.jpg", 43.2, 11.7, 5.3, 366, (565, 701)),
    ("three_quarter_right", "fotf/commons_185834212_BART_train_at_Millbrae_January_2026.jpg", -36.5, 7.1, 7.3, 339, (1070, 650)),
    ("side_on", "fotf/commons_80644044_New_train_at_MacArthur_station_July_2019.jpg", -77.6, 5.9, 8.8, 169, (1715, 640)),
    ("platform", "fotf/commons_124276981_Bart_coliseum_station.jpg", 21.8, 3.8, 9.1, 272, (558, 812)),
    ("from_above", "fotf/commons_184118505_BART_Red_Line_train_approaching_Daly_City_Januar.jpg", 9.9, 9.2, 31.1, 170, (645, 685)),
]
SHOT_TARGET = (0.0, 0.0, 1.935)  # the middle of the D car's end door, which each shot is aimed at

# name: (sRGB 0..255, metallic, roughness). Colours matched by eye to the photos. The cab's
# own materials are made in fotf_d_cab_parts.py; only its visor and screens are here.
MATERIALS = {
    "nose_paint": ((255, 255, 255), 0.0, 0.30),  # its picture is fotf_d_nose.nose_texture
    "livery": ((255, 255, 255), 0.0, 0.34),  # its pictures are fotf_paint.livery_atlas: brushed metal and paint in one
    "side_detail": ((255, 255, 255), 0.0, 0.34),  # its pictures are fotf_side_detail.side_detail_pictures: plates and stickers
    "paint_white": ((232, 234, 236), 0.0, 0.35),
    "roof_white": ((190, 194, 199), 0.0, 0.5),
    "black_trim": ((14, 16, 18), 0.0, 0.45),
    "underframe": ((38, 40, 43), 0.2, 0.7),
    # The inside of the shell is the saloon's wall lining, light grey (the interior photos in
    # fotf_saloon.py). It is self-lit (SELF_LIT), so the windows glow in a dark tunnel even
    # where the simulator hides the detailed saloon.
    "shell_inner": ((206, 209, 212), 0.0, 0.8),
    "saloon_floor": ((74, 77, 82), 0.0, 0.85),  # [PHOTO] commons_90399746: dark grey floor
    "end_blue": ((33, 91, 124), 0.0, 0.5),  # [PHOTO] commons_194890618: the car ends in the gap
    "recess": ((170, 173, 177), 0.0, 0.45),
    "paddle": ((196, 192, 184), 0.0, 0.7),  # [PHOTO] commons_194890618: the gap paddles, pale warm grey and matte
    "lamp_housing": ((200, 204, 208), 0.5, 0.25),
    "chrome": ((210, 212, 214), 1.0, 0.18),
    "lens_off": ((96, 99, 104), 0.2, 0.15),
    "lens_off_red": ((70, 10, 8), 0.0, 0.1),
    "rubber": ((20, 21, 23), 0.0, 0.85),
    "warning_yellow": ((245, 200, 20), 0.0, 0.5),
    "glass_clear": ((12, 16, 20), 0.0, 0.04),
    "glass_frit": ((10, 12, 14), 0.0, 0.08),
    "glass_tint": ((16, 20, 22), 0.0, 0.08),
    "glass_side": ((12, 15, 18), 0.0, 0.05),
    "glass_door": ((12, 15, 18), 0.0, 0.05),  # darker: an open leaf hangs in front of its own car's steel side
    "steel": ((120, 122, 126), 0.6, 0.4),
    "anticlimber": ((70, 76, 84), 0.2, 0.6),
    "anticlimber_rubber": ((22, 23, 25), 0.0, 0.8),  # [PHOTO] the D car's anticlimber is black rubber
    "gear_dark": ((16, 17, 18), 0.1, 0.85),  # the open space under the anticlimber
    "gear_grey": ((74, 77, 81), 0.3, 0.6),  # its cables and brackets, a little lighter so it is not one black block
    "chrome_dark": ((70, 74, 80), 1.0, 0.22),  # the headlights' reflectors read dark on the photos
    "led_off": ((178, 182, 186), 0.0, 0.15),  # an LED's clear cap, unlit
    "orange": ((228, 104, 30), 0.0, 0.6),
    # Blue-white LED, not warm. [PHOTO] commons_185211264 (Civic Center, January 2026, headlights on): the lamps'
    # glow, away from its blown-out middle, averages (178, 191, 225) where the white nose beside it reads
    # (150, 154, 158); taking out the photo's own white balance gives about (214, 222, 255). Toned halfway back
    # toward white, as a glow round a lamp reads bluer than the lamp.
    "emit_headlight": ((228, 234, 255), 0.0, 0.2),
    "emit_taillight": ((255, 30, 20), 0.0, 0.2),
    "emit_marker": ((255, 150, 30), 0.0, 0.2),  # its picture is fotf_d_nose.marker_texture
    "destination_sign": ((255, 255, 255), 0.0, 0.5),  # its picture is fotf_d_nose.sign_texture
    "cab_visor": ((54, 60, 70), 0.0, 0.4),
    # The screens are a dark blank here: the simulator draws the live picture on them
    # (sim/src/cabDisplays.js finds the meshes cab_display_main and cab_display_side).
    "screen_main": ((8, 20, 40), 0.0, 0.3),
    "screen_side": ((8, 20, 40), 0.0, 0.3),
}
EMISSION = {"emit_headlight": 6.0, "emit_taillight": 4.0, "emit_marker": 5.0, "destination_sign": 2.0,
            "screen_main": 1.0, "screen_side": 1.0}
# Lit by the saloon's LED strips: a share of the colour is added as emission, so these read as
# lit in the simulator's dark tunnels without a light per car (fotf_saloon.py does the same).
SELF_LIT = {"shell_inner": 0.45, "saloon_floor": 0.35}
# Glass is one-sided and faces out: from inside its back face is culled so the view stays
# clear (the simulator also hides the exterior in the cab view). Side glass lets the light
# saloon show through, tinted, as it does on the photos.
ALPHA = {"glass_clear": 0.3, "glass_side": 0.74, "glass_door": 0.86, "cab_visor": 0.8}  # side glass: the lit saloon shows through
DOUBLE_SIDED = {"glass_frit", "cab_visor"}


def log(*a: object) -> None:
    print("[fotf]", *a, flush=True)


# ---------------------------------------------------------------- shape functions

def rounded(points: list[tuple[float, float]], r: float, seg: int = 4) -> list[tuple[float, float]]:
    """A convex polygon with every corner replaced by a small quadratic curve."""
    out = []
    for i, b in enumerate(points):
        a, b, c = Vector(points[i - 1]), Vector(b), Vector(points[(i + 1) % len(points)])
        t = min(r, 0.45 * (a - b).length, 0.45 * (c - b).length)
        p0, p1 = b + (a - b).normalized() * t, b + (c - b).normalized() * t
        out += [tuple((1 - k) ** 2 * p0 + 2 * k * (1 - k) * b + k * k * p1) for k in np.linspace(0, 1, seg + 1)]
    return out


def inset(points: list[tuple[float, float]], d: float) -> list[tuple[float, float]]:
    """An anticlockwise convex polygon with every edge moved d inward."""
    lines = []
    for i, a in enumerate(points):
        a, b = Vector(a), Vector(points[(i + 1) % len(points)])
        t = (b - a).normalized()
        lines.append((a + Vector((-t.y, t.x)) * d, t))
    out = []
    for (p, t), (q, u) in zip([lines[-1]] + lines[:-1], lines):  # edge before each vertex, edge after
        k = ((q - p).x * u.y - (q - p).y * u.x) / (t.x * u.y - t.y * u.x)
        out.append(tuple(p + t * k))
    return out


def rect(x0: float, x1: float, z0: float, z1: float) -> list[tuple[float, float]]:
    return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]


def mirror_x(points: list[tuple[float, float]], side: int) -> list[tuple[float, float]]:
    """A (|lat|, z) outline placed on the left (+1) or right (-1), kept anticlockwise."""
    return points if side > 0 else [(-x, z) for x, z in reversed(points)]


# ---------------------------------------------------------------- Blender helpers

def principled(mat: bpy.types.Material) -> bpy.types.ShaderNode:
    """The material's Principled BSDF node, found by type because node names are localized."""
    if mat.node_tree is None or not mat.node_tree.nodes:
        mat.use_nodes = True
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def linear(rgb: tuple[int, int, int]) -> tuple[float, float, float, float]:
    c = np.array(rgb) / 255.0
    return (*np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4), 1.0)


def make_materials(textures: dict[str, bpy.types.Image]) -> dict[str, bpy.types.Material]:
    mats = {}
    for name, (rgb, metallic, roughness) in MATERIALS.items():
        mat = bpy.data.materials.new(f"fotf_{name}")
        bsdf = principled(mat)
        bsdf.inputs["Base Color"].default_value = linear(rgb)
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        mat.use_backface_culling = name not in DOUBLE_SIDED
        if name in EMISSION:
            bsdf.inputs["Base Color"].default_value = (0.02, 0.02, 0.02, 1)
            bsdf.inputs["Emission Color"].default_value = linear(rgb)
            bsdf.inputs["Emission Strength"].default_value = EMISSION[name]
        if name in SELF_LIT:
            bsdf.inputs["Emission Color"].default_value = linear(rgb)
            bsdf.inputs["Emission Strength"].default_value = SELF_LIT[name]
        if name in ALPHA:
            bsdf.inputs["Alpha"].default_value = ALPHA[name]
            methods = [i.identifier for i in mat.bl_rna.properties["surface_render_method"].enum_items]
            mat.surface_render_method = next(m for m in methods if m.startswith("BLEND"))
        if name in textures:
            tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
            tex.image = textures[name]
            socket = "Emission Color" if name in EMISSION else "Base Color"  # screens: an emissive picture
            mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs[socket])
        if f"{name}_surface" in textures:  # a picture of how rough (green) and how metallic (blue) each spot is
            tex, split = mat.node_tree.nodes.new("ShaderNodeTexImage"), mat.node_tree.nodes.new("ShaderNodeSeparateColor")
            tex.image = textures[f"{name}_surface"]
            tex.image.colorspace_settings.name = "Non-Color"
            mat.node_tree.links.new(tex.outputs["Color"], split.inputs[0])
            mat.node_tree.links.new(split.outputs[1], bsdf.inputs["Roughness"])
            mat.node_tree.links.new(split.outputs[2], bsdf.inputs["Metallic"])
        mats[name] = mat
    return mats


class Car:
    """The collection, the root empty, its "exterior" (and "cab_interior") empties and the materials."""

    def __init__(self, name: str, collection: str, origin: tuple[float, float, float],
                 textures: dict[str, bpy.types.Image], cab: bool) -> None:
        old = bpy.data.collections.get(collection)
        if old is not None:  # a rebuild in a live session: drop only what this script made
            for o in list(old.objects):
                bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.collections.remove(old)
        for m in [m for m in bpy.data.materials if m.name.startswith("fotf_")]:
            bpy.data.materials.remove(m)
        self.col = bpy.data.collections.new(collection)
        bpy.context.scene.collection.children.link(self.col)
        self.mats = make_materials(textures)
        self.root = self.empty(name, None)
        self.root.location = origin
        self.exterior = self.empty("exterior", self.root)
        self.cab = self.empty("cab_interior", self.root) if cab else None

    def empty(self, name: str, parent: bpy.types.Object | None) -> bpy.types.Object:
        e = bpy.data.objects.new(name, None)
        e.empty_display_size = 0.5
        e.parent = parent
        self.col.objects.link(e)
        return e

    def add(self, name: str, bm: bmesh.types.BMesh, slots: list[str], parent: bpy.types.Object | None = None,
            smooth: float | None = None) -> bpy.types.Object:
        """Turn a bmesh into a parented object whose material slots are `slots`, in order."""
        bm.normal_update()
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        for s in slots:
            mesh.materials.append(self.mats[s])
        obj = bpy.data.objects.new(name, mesh)
        obj.parent = parent or self.exterior
        self.col.objects.link(obj)
        if smooth is not None:
            shade_smooth(mesh, smooth)
        return obj

    def objects(self) -> list[bpy.types.Object]:
        return list(self.col.objects)


ROUND = "round"  # a face attribute: 1 on the sides of a tube (fotf_saloon_parts.Painter.tube)


def shade_smooth(mesh: bpy.types.Mesh, angle_deg: float) -> None:
    """Smooth shading, with edges sharper than angle_deg kept sharp, except between the sides of a tube: an 8-sided
    tube turns 45 degrees from face to face, and the saloon's 35 left its rails and grab bars faceted."""
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.set_sharp_from_angle(angle=math.radians(angle_deg))
    rnd, sharp = mesh.attributes.get(ROUND), mesh.attributes.get("sharp_edge")
    if rnd is None:
        return
    if sharp is not None:
        face_round = np.zeros(len(mesh.polygons), dtype=np.int32)
        rnd.data.foreach_get("value", face_round)
        totals = np.zeros(len(mesh.polygons), dtype=np.int32)
        mesh.polygons.foreach_get("loop_total", totals)
        loop_edge = np.zeros(len(mesh.loops), dtype=np.int32)
        mesh.loops.foreach_get("edge_index", loop_edge)
        sides = np.bincount(loop_edge, minlength=len(mesh.edges))  # faces on each edge
        round_sides = np.bincount(loop_edge, weights=np.repeat(face_round, totals), minlength=len(mesh.edges))
        flags = np.zeros(len(mesh.edges), dtype=bool)
        sharp.data.foreach_get("value", flags)
        flags[(sides > 0) & (round_sides == sides)] = False
        sharp.data.foreach_set("value", flags)
    mesh.attributes.remove(rnd)


def set_mat(geom: dict, mat: int) -> None:
    for f in {f for v in geom["verts"] for f in v.link_faces}:
        f.material_index = mat


def add_box(bm: bmesh.types.BMesh, lo: tuple[float, float, float], hi: tuple[float, float, float], mat: int = 0,
            rot: Matrix | None = None) -> None:
    size = [abs(b - a) for a, b in zip(lo, hi)]
    centre = [(a + b) / 2 for a, b in zip(lo, hi)]
    m = Matrix.Translation(centre) @ (rot or Matrix.Identity(4)) @ Matrix.Diagonal((*size, 1.0))
    set_mat(bmesh.ops.create_cube(bm, size=1.0, matrix=m), mat)


AXIS = {"X": Matrix.Rotation(math.pi / 2, 4, "Y"), "Y": Matrix.Rotation(math.pi / 2, 4, "X"), "Z": Matrix.Identity(4)}


def add_cyl(bm: bmesh.types.BMesh, centre: tuple[float, float, float], radius: float, depth: float, axis: str = "X",
            mat: int = 0, segments: int = 24, radius2: float | None = None, rot: Matrix | None = None) -> None:
    m = Matrix.Translation(centre) @ (rot or Matrix.Identity(4)) @ AXIS[axis]
    set_mat(bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius,
                                  radius2=radius if radius2 is None else radius2, depth=depth, matrix=m), mat)


def prism(bm: bmesh.types.BMesh, outline: list[tuple[float, float]], plane: str, lo: float, hi: float, mat: int = 0) -> None:
    """Extrude a 2D outline: plane 'XZ' runs along y from lo to hi, 'YZ' along x, 'XY' along z."""
    at = {"XZ": lambda a, b, t: (a, t, b), "YZ": lambda a, b, t: (t, a, b), "XY": lambda a, b, t: (a, b, t)}[plane]
    near = [bm.verts.new(at(a, b, lo)) for a, b in outline]
    far = [bm.verts.new(at(a, b, hi)) for a, b in outline]
    faces = [bm.faces.new(near), bm.faces.new(far)]
    faces += [bm.faces.new((near[i - 1], near[i], far[i], far[i - 1])) for i in range(len(outline))]
    for f in faces:
        f.material_index = mat
    bmesh.ops.recalc_face_normals(bm, faces=faces)


def frame(bm: bmesh.types.BMesh, outer: list[tuple[float, float]], inner: list[tuple[float, float]], plane: str, lo: float,
          hi: float, mat: int = 0) -> list[bmesh.types.BMFace]:
    """A prism of `outer` with the opening `inner` through it: a door leaf round its window, a rubber round its glass.
    Both outlines need as many points, in the same order (rounded() with the same seg). Returns the new faces."""
    assert len(outer) == len(inner)
    at = {"XZ": lambda a, b, t: (a, t, b), "YZ": lambda a, b, t: (t, a, b), "XY": lambda a, b, t: (a, b, t)}[plane]
    o_lo, o_hi, i_lo, i_hi = [[bm.verts.new(at(a, b, t)) for a, b in line] for line in (outer, inner) for t in (lo, hi)]
    faces = []
    for i in range(len(outer)):
        for a, b in ((o_lo, i_lo), (i_hi, o_hi), (o_hi, o_lo), (i_lo, i_hi)):  # the two faces, the outside, the opening
            faces.append(bm.faces.new((a[i - 1], a[i], b[i], b[i - 1])))
    for f in faces:
        f.material_index = mat
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    return faces


def end_door_window(side: int, grow: float = 0.0, seg: int = END_CORNER_SEG) -> list[tuple[float, float]]:
    """The window of a plain end's door leaf on the car's left (+1) or right (-1), as (x, z), grown by `grow`."""
    x0, x1, z0, z1 = END_DOOR_WINDOW
    return mirror_x(rounded(rect(x0 - grow, x1 + grow, z0 - grow, z1 + grow), END_DOOR_WINDOW_R + grow, seg), side)


def end_window_cutters(bm: bmesh.types.BMesh, y_wall: float, mat: int) -> None:
    """Solids through the end wall at y_wall for the two windows of its door; their faces become the reveals."""
    for side in (1, -1):
        prism(bm, end_door_window(side), "XZ", y_wall - 0.3, y_wall + 0.3, mat)


def text_into(bm: bmesh.types.BMesh, body: str, size: float, matrix: Matrix, mat: int = 0, resolution: int = 3) -> None:
    """Blender text, turned to mesh and added to bm. The text lies in its local XY plane, centred.
    `resolution` is the points per curve segment of each letter: 1 for small print."""
    font = bpy.data.curves.new("text", "FONT")
    font.body, font.size, font.resolution_u = body, size, resolution
    font.align_x, font.align_y = "CENTER", "CENTER"
    obj = bpy.data.objects.new("text", font)
    bpy.context.scene.collection.objects.link(obj)
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.curves.remove(font)
    mesh.transform(matrix)
    verts = [bm.verts.new(v.co) for v in mesh.vertices]  # copied by hand: from_mesh would replace bm
    for p in mesh.polygons:
        bm.faces.new([verts[i] for i in p.vertices]).material_index = mat
    bpy.data.meshes.remove(mesh)


def flank_sheet(bm: bmesh.types.BMesh, y0: float, y1: float, z0: float, z1: float, lift: float, side: int,
                mat: int = 0, r: float = 0.06, seg: int = 3) -> None:
    """A rounded rectangle lying on the body side (side = +1 left, -1 right), following its curve.
    It is cut and bent in a bmesh of its own, then copied into bm: picking its faces out of a
    shared bmesh by index missed the uncut original face after a triangle_fill (flank_ring),
    which left a pane of glass standing on the car's centreline."""
    sheet = bmesh.new()
    sheet.faces.new([sheet.verts.new((0.0, y, z)) for y, z in rounded(rect(y0, y1, z0, z1), r, seg)])
    for z in np.arange(z0 + 0.25, z1 - 0.1, 0.25):  # extra rows so the sheet bends with the side
        geom = list(sheet.faces) + list(sheet.edges) + list(sheet.verts)
        bmesh.ops.bisect_plane(sheet, geom=geom, dist=1e-5, plane_co=(0, 0, float(z)), plane_no=(0, 0, 1))
    copies = {}
    for v in sheet.verts:
        copies[v] = bm.verts.new((side * (half_width(v.co.z) + lift), v.co.y, v.co.z))
    for f in sheet.faces:
        new = bm.faces.new([copies[v] for v in f.verts])
        new.material_index = mat
        new.normal_update()
        if new.normal.x * side < 0:
            new.normal_flip()
    sheet.free()


def apply_modifiers(obj: bpy.types.Object) -> None:
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))
    old = obj.data
    obj.modifiers.clear()
    obj.data = mesh
    mesh.name = old.name
    bpy.data.meshes.remove(old)


def boolean_cut(obj: bpy.types.Object, cutter: bpy.types.Object) -> None:
    cut = obj.modifiers.new("cut", "BOOLEAN")
    cut.operation, cut.object, cut.solver = "DIFFERENCE", cutter, "EXACT"
    cut.use_self = True  # the thickened shell overlaps itself in tight corners; without this whole parts vanish
    apply_modifiers(obj)


def body_slot(slots: list[str], normal: Vector) -> int:
    """Material slot of a body-side face by its normal: roof, underside or livery."""
    if normal.z > 0.5:
        return slots.index("roof_white")
    if normal.z < -0.5:
        return slots.index("underframe")
    return slots.index("livery")


def livery_uvs(mesh: bpy.types.Mesh, slot: int, y0: float, body_len: float) -> None:
    """Side elevation UVs for the livery faces. The livery image has two halves: the top
    half is the left side, u running from the front (y0) to the rear; the bottom half is the
    right side with u running from the rear to the front, so the car numbers read the right
    way round on both sides. v runs up over LIV_Z inside each half."""
    uv = (mesh.uv_layers.get("UVMap") or mesh.uv_layers.new(name="UVMap")).data
    for poly in mesh.polygons:
        if poly.material_index != slot:
            continue
        left = poly.center.x > 0
        for li in poly.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            t, h = (co.y - y0) / body_len, (co.z - LIV_Z[0]) / (LIV_Z[1] - LIV_Z[0])
            uv[li].uv = (t, 0.5 + 0.5 * h) if left else (1.0 - t, 0.5 * h)


def roof_uvs(mesh: bpy.types.Mesh, slot: int, y0: float, body_len: float) -> None:
    """Plan UVs for the roof faces: u across the car, v along it (roof.jpg has the seams)."""
    uv = (mesh.uv_layers.get("UVMap") or mesh.uv_layers.new(name="UVMap")).data
    for poly in mesh.polygons:
        if poly.material_index != slot:
            continue
        for li in poly.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            uv[li].uv = ((co.x + HW) / WIDTH, (co.y - y0) / body_len)


# ---------------------------------------------------------------- textures (numpy on Blender images)

def read_image(path: Path) -> np.ndarray:
    """An image file as float RGB, top row first, values as stored in the file (sRGB)."""
    img = bpy.data.images.load(str(path), check_existing=False)
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(h, w, 4)[::-1, :, :3].copy()


def write_image(rgb: np.ndarray, path: Path, quality: int = 90, alpha: np.ndarray | None = None) -> bpy.types.Image:
    """Save float RGB (top row first) as JPEG or PNG and return it loaded from disk. With
    alpha (h x w, 0..1), a PNG keeps it."""
    h, w, _ = rgb.shape
    img = bpy.data.images.new(path.stem, w, h, alpha=alpha is not None)
    px = np.ones((h, w, 4), np.float32)
    px[:, :, :3] = np.clip(rgb[::-1], 0, 1)
    if alpha is not None:
        px[:, :, 3] = np.clip(alpha[::-1], 0, 1)
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = str(path)
    img.file_format = "JPEG" if path.suffix == ".jpg" else "PNG"
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(quality=quality)
    bpy.data.images.remove(img)
    return bpy.data.images.load(str(path), check_existing=False)


def sample(img: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Bilinear lookup of img at float pixel coordinates (clamped at the border)."""
    h, w, _ = img.shape
    x, y = np.clip(x, 0, w - 1.001), np.clip(y, 0, h - 1.001)
    x0, y0 = x.astype(int), y.astype(int)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    return ((img[y0, x0] * (1 - fx) + img[y0, x0 + 1] * fx) * (1 - fy)
            + (img[y0 + 1, x0] * (1 - fx) + img[y0 + 1, x0 + 1] * fx) * fy)


def resize(img: np.ndarray, w: int, h: int) -> np.ndarray:
    ys, xs = np.meshgrid(np.linspace(0, img.shape[0] - 1, h), np.linspace(0, img.shape[1] - 1, w), indexing="ij")
    return sample(img, xs, ys)


# ---------------------------------------------------------------- body: shell, windows and doors

def end_rounding(r: float, steps: int = 4) -> list[tuple[float, float]]:
    """(distance in from the end wall, side scale) for each ring of a rounded vertical body
    corner of radius r, from the full section to the end wall itself."""
    out = []
    for a in np.radians(np.linspace(0, 90, steps + 1)):
        out.append((r * (1 - math.sin(a)), 1 - r / HW * (1 - math.cos(a))))
    return out


def extrude_section(bm: bmesh.types.BMesh, face: bmesh.types.BMFace, y: float, sx: float = 1.0, sz: float = 1.0,
                    zc: float = 1.95, keep: bool = False) -> bmesh.types.BMFace:
    """Extrude the section face to y, scaling it by sx across and sz up and down about height
    zc. The op leaves the old cap behind as an inner wall; it is deleted unless keep."""
    geom = bmesh.ops.extrude_face_region(bm, geom=[face])["geom"]
    for v in (g for g in geom if isinstance(g, bmesh.types.BMVert)):
        v.co = (v.co.x * sx, y, zc + (v.co.z - zc) * sz)
    if not keep and face.is_valid:
        bmesh.ops.delete(bm, geom=[face], context="FACES_ONLY")
    return next(g for g in geom if isinstance(g, bmesh.types.BMFace))


def section_face(bm: bmesh.types.BMesh, y: float, sx: float = 1.0) -> bmesh.types.BMFace:
    return bm.faces.new([bm.verts.new((x * sx, y, z)) for x, z in section_loop()])


def flank_cutters(bm: bmesh.types.BMesh, doors: tuple[float, ...], frames: list[tuple[float, float]], mat: int) -> None:
    """Solids, right through the car from side to side, for every passenger window and doorway.
    Their faces become the reveals of the openings, so they carry the black trim material."""
    for frame in frames:
        prism(bm, rounded(rect(*opening(frame), *WINDOW_Z), WINDOW_R - 0.03), "YZ", -2.0, 2.0, mat)
    for c in doors:
        prism(bm, rounded(rect(*door_opening(c)), 0.06), "YZ", -2.0, 2.0, mat)


def flank_ring(bm: bmesh.types.BMesh, outer: list[tuple[float, float]], inner: list[tuple[float, float]],
               lift: float, side: int, mat: int, step: float = 0.15) -> None:
    """The band between two (y, z) outlines, laid on the body side `lift` out from the skin.
    Long edges get extra points at most `step` apart, so the band bends with the side instead of cutting a chord."""
    def ring(points):
        dense = []
        for i, p in enumerate(points):
            q = points[(i + 1) % len(points)]
            n = max(1, math.ceil(math.dist(p, q) / step))
            dense += [(p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n) for k in range(n)]
        return [bm.verts.new((side * (half_width(z) + lift), y, z)) for y, z in dense]

    a, b = ring(outer), ring(inner)
    edges = [bm.edges.new((r[i - 1], r[i])) for r in (a, b) for i in range(len(r))]
    faces = [f for f in bmesh.ops.triangle_fill(bm, use_beauty=True, edges=edges)["geom"] if isinstance(f, bmesh.types.BMFace)]
    for f in faces:
        f.material_index = mat
    bm.normal_update()
    bmesh.ops.reverse_faces(bm, faces=[f for f in faces if f.normal.x * side < 0])


def band_outline(frame: tuple[float, float, float, float], r: float, d: float, seg: int = 3) -> list[tuple[float, float]]:
    """The outline of a flank_bands ring `d` in from `frame`, with its corners rounded in `seg` straight pieces."""
    y0, y1, z0, z1 = frame
    return rounded(rect(y0 + d, y1 - d, z0 + d, z1 - d), max(0.02, r - d), seg)


def flank_bands(bm: bmesh.types.BMesh, frame: tuple[float, float, float, float], r: float,
                rings: list[tuple[float, float]], side: int, mat: int, step: float | None = None, seg: int = 3) -> None:
    """A moulding round the rectangle `frame` (y0, y1, z0, z1) on the body side: `rings` are
    (distance in from the frame, lift off the skin), outermost first, joined by bands. Rows of
    points up the long edges let it bend with the side: four, or with `step` as many as flank_ring
    puts on the innermost ring's outline (band_outline) at that step, so a face laid inside meets the
    bands point for point. A door leaf's bands with four rows sagged up to 2 cm inside its face
    between rows, and the lit saloon showed through the slits after dark."""
    inner = band_outline(frame, r, rings[-1][0], seg)
    rows = [max(1, math.ceil(math.dist(p, inner[(i + 1) % len(inner)]) / step)) for i, p in enumerate(inner)] if step else None
    loops = []
    for d, lift in rings:
        loop = band_outline(frame, r, d, seg)
        dense = []
        for i, p in enumerate(loop):
            q = loop[(i + 1) % len(loop)]
            n = rows[i] if rows else 4 if abs(q[1] - p[1]) > 0.5 else 1
            dense += [(p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n) for k in range(n)]
        loops.append([bm.verts.new((side * (half_width(z) + lift), y, z)) for y, z in dense])
    for a, b in zip(loops[:-1], loops[1:]):
        for i in range(len(a)):
            corners = (a[i - 1], a[i], b[i], b[i - 1])
            bm.faces.new(corners if side > 0 else corners[::-1]).material_index = mat


# ---------------------------------------------------------------- checks, export, credits

def world_bounds(objs: list[bpy.types.Object], origin: Vector) -> tuple[np.ndarray, np.ndarray]:
    pts = np.array([o.matrix_world @ v.co - origin for o in objs if o.type == "MESH" for v in o.data.vertices])
    return pts.min(0), pts.max(0)


def check_body(car: Car, trucks: list[bpy.types.Object], front_coupler_y: float) -> None:
    """Length over couplers, width, wheels on the rail at the right gauge."""
    bpy.context.view_layer.update()
    origin = car.root.matrix_world.translation
    lo, hi = world_bounds([o for o in car.objects() if o.parent is car.exterior], origin)
    length, width = hi[1] - lo[1], hi[0] - lo[0]
    log(f"{car.root.name}: {width:.3f} m wide, {length:.3f} m over coupler faces, {lo[2]:.3f} to {hi[2]:.3f} m above the rail")
    assert abs(length - LENGTH_OVER_COUPLERS) < 0.01 and abs(lo[1] - front_coupler_y) < 0.01, "length over couplers is off"
    assert abs(width - WIDTH_AT_DOORS) < 0.005, f"the closed doors are not 130 in apart ({width:.3f} m)"
    shell = world_bounds([o for o in car.objects() if o.name.startswith("body_shell")], origin)
    assert abs(shell[1][0] - HW) < 0.005, f"the body is not 126 in wide ({shell[1][0] * 2:.3f} m)"
    assert -0.03 < lo[2] < 0, "only the wheel flanges may dip below the top of rail"
    wheels = np.array([v.co for v in trucks[0].data.vertices])
    tread = wheels[np.abs(wheels[:, 2]) < 0.002]  # treads touch the rail at z = 0, flanges hang 27 mm lower
    assert len(tread), "wheels are not on the rail"
    inner = np.abs(tread[:, 0]).min() * 2
    assert abs(inner - GAUGE) < 0.002, f"wheels are not at the track gauge ({inner:.3f} m)"


def export_glb(car: Car, path: Path, kids: list[str], required: tuple[str, ...], front_coupler_z: float) -> dict:
    """Export the car's collection as GLB (+Y up, +Z forward) and check the node contract."""
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in car.objects():
        o.select_set(True)
    bpy.context.view_layer.objects.active = car.root
    bpy.context.scene.frame_set(0)  # before every door clip, so the leaves are written closed
    wanted = dict(
        filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_apply=True,
        export_texcoords=True, export_normals=True, export_materials="EXPORT", export_image_format="AUTO",
        export_extras=True, export_cameras=False, export_lights=False,  # the saloon node says where riders sit
        # The door clips (fotf_doors.py) are NLA tracks; tracks of one name become one animation.
        export_animations=True, export_animation_mode="NLA_TRACKS", export_force_sampling=True, export_anim_slide_to_zero=True,
        export_gpu_instances=True,  # the saloon's repeated seats, poles and straps (fotf_saloon.py)
    )
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})
    raw = path.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    tris = sum(gltf["accessors"][p["indices"]]["count"] // 3 for m in gltf["meshes"] for p in m["primitives"])
    nodes = {n["name"]: n for n in gltf["nodes"]}
    root = nodes[car.root.name]
    got = sorted(gltf["nodes"][i]["name"] for i in root["children"])
    assert got == sorted(kids), f"unexpected children of the root: {got}"
    assert np.allclose(root.get("translation", [0, 0, 0]), 0, atol=1e-4), "the root is not at the origin"
    for name in required:
        assert name in nodes, f"{name} is missing from the glb"
    clips = sorted(a["name"] for a in gltf.get("animations", []))
    assert clips == sorted(clip_names()), f"door animations are {clips}"
    leaves = [n for n in gltf["nodes"] if n["name"].startswith(("door_left_", "door_right_"))]
    assert leaves and all(np.allclose(n.get("translation", [0, 0, 0]), 0) for n in leaves), "door leaves are not shut at rest"
    front = nodes["coupler_front"]["mesh"]  # forward must be +Z: the front coupler face is the foremost point
    zmax = max(gltf["accessors"][p["attributes"]["POSITION"]]["max"][2] for p in gltf["meshes"][front]["primitives"])
    assert abs(zmax - front_coupler_z) < 0.01, f"glb forward is not +Z (coupler face at z = {zmax:.2f})"
    def mesh_tris(m: int) -> int:
        return sum(gltf["accessors"][p["indices"]]["count"] // 3 for p in gltf["meshes"][m]["primitives"])

    def subtree_tris(i: int) -> int:
        n = gltf["nodes"][i]
        return (mesh_tris(n["mesh"]) if "mesh" in n else 0) + sum(subtree_tris(c) for c in n.get("children", []))
    cab = subtree_tris(gltf["nodes"].index(nodes["cab_interior"])) if "cab_interior" in nodes else 0
    assert tris - cab < TRI_BUDGET and cab < CAB_TRI_BUDGET and len(raw) < SIZE_BUDGET, \
        f"over budget: {tris - cab:,} triangles outside the cab, {cab:,} in it, {len(raw) / 1e6:.2f} MB"

    def copies(n: dict) -> int:  # instances of an EXT_mesh_gpu_instancing node
        at = n.get("extensions", {}).get("EXT_mesh_gpu_instancing", {}).get("attributes", {})
        return gltf["accessors"][at["TRANSLATION"]]["count"] if "TRANSLATION" in at else 1
    parts = [gltf["nodes"][i] for i in nodes["saloon"].get("children", []) if "mesh" in gltf["nodes"][i]]
    saloon = sum(mesh_tris(m) for m in {n["mesh"] for n in parts})
    drawn = sum(mesh_tris(n["mesh"]) * copies(n) for n in parts)
    log(f"wrote {path}: {len(raw) / 1e6:.2f} MB, {tris:,} triangles ({cab:,} in the cab, {saloon:,} in the saloon, {drawn:,} drawn with its "
        f"instances, {len(parts)} saloon draw nodes), {len(nodes)} nodes, {len(gltf['materials'])} materials, animations {clips}")
    return {"triangles": tris, "cab_triangles": cab, "saloon_triangles": saloon, "saloon_triangles_drawn": drawn, "saloon_nodes": len(parts),
            "bytes": len(raw), "nodes": len(nodes), "animations": clips}


def credit(file: str, use: str) -> dict:
    """A photo credit row from docs/car-sources.csv."""
    rows = {r["file"]: r for r in csv.DictReader((ROOT / "docs" / "car-sources.csv").open(newline=""))}
    r = rows[file]
    return {"file": f"data/car_images/{file}", "author": r["author"], "license": r["license"],
            "page_url": r["page_url"], "used_for": use}


# ---------------------------------------------------------------- preview scene and renders

def setup_render() -> bpy.types.Object:
    """Sun, sky colour, a strip of track for context (not exported) and one camera."""
    scene = bpy.context.scene
    try:
        scene.render.engine = "BLENDER_EEVEE"
    except TypeError:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 1280, 720, 100
    scene.eevee.taa_render_samples = 16
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "Standard"
    world = bpy.data.worlds.new("sky")
    if world.node_tree is None or not world.node_tree.nodes:
        world.use_nodes = True
    background = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs[0].default_value = (0.55, 0.66, 0.85, 1)
    background.inputs[1].default_value = 0.6
    scene.world = world
    col = bpy.data.collections.new("Preview only (not exported)")
    scene.collection.children.link(col)
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 2.2
    sun.rotation_euler = (math.radians(55), 0, math.radians(-35))
    col.objects.link(sun)
    bm = bmesh.new()
    add_box(bm, (-30, -120, -0.30), (30, 80, -0.18), 0)
    add_box(bm, (-1.4, -120, -0.18), (1.4, 80, -0.15), 0)
    for s in (1, -1):
        add_box(bm, (s * GAUGE / 2, -120, -0.15), (s * (GAUGE / 2 + 0.07), 80, 0.0), 1)
    for y in np.arange(-119.0, 80.0, 0.75):  # sleepers, so the track reads at a distance
        add_box(bm, (-1.3, y, -0.17), (1.3, y + 0.25, -0.15), 2)
    mesh = bpy.data.meshes.new("preview_track")
    bm.to_mesh(mesh)
    bm.free()
    for rgb, metallic in (((120, 118, 112), 0.0), ((150, 150, 152), 0.8), ((70, 66, 60), 0.0)):
        mat = bpy.data.materials.new("preview")
        principled(mat).inputs["Base Color"].default_value = linear(rgb)
        principled(mat).inputs["Metallic"].default_value = metallic
        mesh.materials.append(mat)
    col.objects.link(bpy.data.objects.new("preview_track", mesh))
    cam = bpy.data.objects.new("shot_camera", bpy.data.cameras.new("shot_camera"))
    cam.data.clip_start, cam.data.clip_end = 0.05, 800
    col.objects.link(cam)
    scene.camera = cam
    return cam


def aim(cam: bpy.types.Object, eye: Vector, target: Vector, hfov_deg: float) -> None:
    """Put the camera at eye, looking at target, with this horizontal field of view."""
    cam.data.sensor_fit, cam.data.sensor_width = "HORIZONTAL", 36.0
    cam.data.lens = 18.0 / math.tan(math.radians(hfov_deg) / 2)
    cam.matrix_world = Matrix.Translation(eye) @ (target - eye).to_track_quat("-Z", "Y").to_matrix().to_4x4()


def render(path: Path) -> None:
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    log(f"rendered {path}")
