"""The building blocks of a station model: the station's own frame, its materials, and shapes such as a
cross-section swept along the track, boxes, columns, signs, pipes and the first metres of tunnel.

station_kit.py passes everything here on to the station scripts and explains the s, l, u frame. Needs Blender.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

try:
    import bmesh
    import bpy
    from mathutils import Matrix, Vector
except ImportError:  # pragma: no cover  (the film tools import without Blender)
    bpy = None

ROOT = Path(__file__).resolve().parent.parent
IN = 0.0254
FT = 0.3048
PIECE_M = 4.0  # long_box's longest piece: follow_plan moves only vertices, and split_chunks files a face by its centre


def tunnel_kit() -> dict:
    """Constants of the tunnel kit (bore radius and centre, ring width, walkway, station box
    length, all the upper-case names of blender/tunnel_common.py, where build_tunnels.py keeps
    them), so a station's bore stub meets the kit's bore."""
    import sys
    sys.path.insert(0, str(ROOT / "blender"))
    import tunnel_common
    return {k: v for k, v in vars(tunnel_common).items() if k.isupper()}


def station_gap(name: str, box_m: float) -> tuple[float, float]:
    """Arclength the tunnel kit leaves empty for a station: platform ends from centerline.json +- box_m."""
    data = json.loads((ROOT / "assets" / "sf" / "centerline.json").read_text())
    st = next(s for s in data["stations"] if s["name"].startswith(name))
    return st["s_platform_start"] - box_m, st["s_platform_end"] + box_m


# ====================================================================== modelling tools (bpy)

LU = tuple[float, float]  # (left of track centre, up from top of rail)
PREFIX = "stn_"  # every material and image this kit makes
STREET = "_street"  # the end of a material's name on a part that stands in the open air


def extend_line(pts: np.ndarray, metres: float = 400.0) -> np.ndarray:
    """The centerline's (s, east, north, up) points carried on straight and level past both ends, so a
    station that reaches past the end of the track (SFO's concourse and terminal beyond the bumpers)
    keeps its shape: np.interp holds the end value, which folded everything past the end onto one point."""
    def past(i: int, j: int, sign: int) -> np.ndarray:
        a, b = pts[i], pts[j]
        step = (a - b) / np.hypot(*(a - b)[1:3]) if np.hypot(*(a - b)[1:3]) > 0 else np.array([1.0, 0, 0, 0])
        out = a + step * metres
        out[3], out[0] = a[3], a[0] + sign * metres
        return out
    return np.vstack([past(0, 1, -1), pts, past(-1, -2, 1)])


class Station:
    """One station being built: its collection, root empty and the track under it.

    Objects are children of the root and are modelled as if the track were straight and
    level (local x = s - s0, y = l, z = u). The track here is straight in plan but its
    estimated vertical profile is not, so follow_track() shears the finished meshes onto it.
    """

    def __init__(self, key: str, title: str, s0: float, s1: float, centerline: Path | None = None, attach: bool = False) -> None:
        """attach: pick up a station already built in this file (by an earlier call) instead of starting one."""
        self.key, self.title, self.s0, self.s1 = key, title, s0, s1
        data = json.loads((centerline or ROOT / "assets" / "sf" / "centerline.json").read_text())
        self.pts = extend_line(np.array(data["points"], float))  # s, east, north, up
        if attach:
            self.coll, self.root = bpy.data.collections[title], bpy.data.objects[f"{key}_root"]
            self.mirror = bpy.data.objects[f"{key}_platform_centre"]
            return
        self.coll = bpy.data.collections.get(title) or bpy.data.collections.new(title)
        if self.coll.name not in bpy.context.scene.collection.children:
            bpy.context.scene.collection.children.link(self.coll)
        p0, p1 = self.at(s0), self.at(s1)
        self.root = bpy.data.objects.new(f"{key}_root", None)
        self.root.empty_display_size = 2.0
        self.root.location = p0
        self.root.rotation_euler = (0.0, 0.0, math.atan2(p1[1] - p0[1], p1[0] - p0[0]))
        self.coll.objects.link(self.root)
        self.mirror = self.child(bpy.data.objects.new(f"{key}_platform_centre", None))

    def at(self, s: float) -> np.ndarray:
        return np.array([np.interp(s, self.pts[:, 0], self.pts[:, i]) for i in (1, 2, 3)])

    def x(self, s: float) -> float:
        return s - self.s0

    def rail_drop(self, x: np.ndarray) -> np.ndarray:
        """Top of rail at local x relative to the root, which sits at the rail at s0."""
        return np.interp(np.asarray(x) + self.s0, self.pts[:, 0], self.pts[:, 3]) - self.at(self.s0)[2]

    def child(self, obj: "bpy.types.Object", crisp: bool = False) -> "bpy.types.Object":
        """Link an object into the station. crisp: it lights itself (lamp, sign, advert) and is not baked."""
        if obj.name not in self.coll.objects:
            self.coll.objects.link(obj)
        obj.parent = self.root
        if crisp:
            obj["crisp"] = 1
        return obj


def reset_datablocks(key: str, title: str) -> None:
    """Delete a station's collection, objects, meshes, materials and images before a rebuild."""
    for o in [o for o in bpy.data.objects if o.name.startswith((key + "_", "station_" + key))]:
        bpy.data.objects.remove(o, do_unlink=True)
    for c in [c for c in bpy.data.collections if c.name.startswith(title)]:
        bpy.data.collections.remove(c)
    for block in (bpy.data.meshes, bpy.data.curves, bpy.data.lights, bpy.data.cameras):
        for d in [d for d in block if d.users == 0]:
            block.remove(d)
    for m in [m for m in bpy.data.materials if m.name.startswith(PREFIX)]:
        bpy.data.materials.remove(m)
    for i in [i for i in bpy.data.images if i.name.startswith(PREFIX)]:
        bpy.data.images.remove(i)


def principled(mat: "bpy.types.Material") -> "bpy.types.ShaderNode":
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def image(path: Path) -> "bpy.types.Image":
    name = PREFIX + Path(path).name
    img = bpy.data.images.get(name) or bpy.data.images.load(str(path))
    img.name = name
    return img


def material(name: str, colour: tuple[float, float, float], rough: float = 0.8, metal: float = 0.0,
             tex: Path | None = None, emit: float = 0.0, alpha: float = 1.0, double: bool = False,
             ior: float | None = None, tint: bool = False, tex_alpha: bool = False) -> "bpy.types.Material":
    """Principled material. tex goes to base colour (and to emission when emit > 0). ior, when given, sets how much the
    surface mirrors head on (a sealed or wet coat); the glTF exporter writes it as KHR_materials_ior. tint: colour times
    tex (the exporter writes it as the base colour factor), so one pale texture serves walls of every colour.
    tex_alpha: the picture's own alpha makes the surface partly see-through, blended (a thin printed film)."""
    mat = bpy.data.materials.new(PREFIX + name)
    mat.use_nodes = True
    nt, b = mat.node_tree, principled(mat)
    b.inputs["Base Color"].default_value = (*colour, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if ior is not None:
        b.inputs["IOR"].default_value = ior
    b.inputs["Emission Color"].default_value = (*colour, 1.0)
    b.inputs["Emission Strength"].default_value = emit
    if tex is not None:
        node, uv = nt.nodes.new("ShaderNodeTexImage"), nt.nodes.new("ShaderNodeUVMap")
        node.image, node.label, uv.uv_map = image(tex), "base", "UVMap"
        nt.links.new(uv.outputs["UV"], node.inputs["Vector"])
        out = node.outputs["Color"]
        if tint:
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
            mix.inputs[0].default_value, mix.inputs[7].default_value = 1.0, (*colour, 1.0)
            nt.links.new(out, mix.inputs[6])
            out = mix.outputs[2]
        nt.links.new(out, b.inputs["Base Color"])
        if emit > 0:
            nt.links.new(out, b.inputs["Emission Color"])
        if tex_alpha:
            nt.links.new(node.outputs["Alpha"], b.inputs["Alpha"])
    if alpha < 1.0 or (tex is not None and tex_alpha):
        b.inputs["Alpha"].default_value = alpha
        methods = [i.identifier for i in bpy.types.Material.bl_rna.properties["surface_render_method"].enum_items]
        mat.surface_render_method = next(m for m in methods if "BLEND" in m)
    mat.use_backface_culling = not double
    return mat


def street_copy(mat: "bpy.types.Material") -> "bpy.types.Material":
    """The same paint for a part of an underground station that stands in the open air: sim/src/models.js gives materials named ..._street full daylight."""
    copy = mat.copy()
    copy.name, copy["street"] = f"{mat.name}{STREET}", 1
    return copy


def mesh_object(st: Station, name: str, bm: "bmesh.types.BMesh", mats: list, crisp: bool = False) -> "bpy.types.Object":
    mesh = bpy.data.meshes.new(f"{st.key}_{name}")
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    for m in mats:
        mesh.materials.append(m)
    return st.child(bpy.data.objects.new(f"{st.key}_{name}", mesh), crisp)


def face_toward(bm: "bmesh.types.BMesh", toward: LU) -> None:
    """Flip faces so each one faces the (l, u) line it is meant to be seen from."""
    bm.normal_update()
    wrong = [f for f in bm.faces if f.normal.dot(Vector((0.0, toward[0] - f.calc_center_median().y, toward[1] - f.calc_center_median().z))) < 0]
    if wrong:
        bmesh.ops.reverse_faces(bm, faces=wrong)


def uv_box(bm: "bmesh.types.BMesh", tile: tuple[float, float] = (1.0, 1.0), origin: tuple[float, float, float] = (0, 0, 0)) -> None:
    """Box-projected UVs in metres divided by the tile size, so tiling textures keep their scale."""
    uvl = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    bm.normal_update()
    for f in bm.faces:
        n = f.normal
        axis = max(range(3), key=lambda i: abs(n[i]))
        a, b = [(1, 2), (0, 2), (0, 1)][axis]
        for loop in f.loops:
            co = loop.vert.co
            loop[uvl].uv = ((co[a] - origin[a]) / tile[0], (co[b] - origin[b]) / tile[1])


def sweep(st: Station, name: str, profile: list[LU], s0: float, s1: float, mat, toward: LU,
          tile: tuple[float, float] = (1.0, 1.0), s_origin: float = 0.0, v_origin: float = 0.0, step: float = 10.0,
          crisp: bool = False) -> "bpy.types.Object":
    """Extrude an (l, u) polyline along the track from s0 to s1.

    The profile is drawn as edges and extruded with bmesh in steps that end on multiples of
    `step` metres of local x, so the sheet can later be sheared onto the track and cut into
    arclength chunks without new cuts. UVs: along the track (s - s_origin) / tile[0], across
    it the distance along the profile (minus v_origin) / tile[1].
    """
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    x0, x1 = st.x(s0), st.x(s1)
    cuts = [x0] + [float(c) for c in np.arange(math.ceil(x0 / step) * step, x1, step) if x0 + 1e-6 < c < x1 - 1e-6] + [x1]
    verts = [bm.verts.new((x0, l, u)) for l, u in profile]
    edges = [bm.edges.new(pair) for pair in zip(verts, verts[1:])]
    for xa, xb in zip(cuts, cuts[1:]):
        geom = bmesh.ops.extrude_edge_only(bm, edges=edges)["geom"]
        bmesh.ops.translate(bm, verts=[g for g in geom if isinstance(g, bmesh.types.BMVert)], vec=(xb - xa, 0, 0))
        edges = [g for g in geom if isinstance(g, bmesh.types.BMEdge)]
    along = np.r_[0.0, np.cumsum([math.dist(a, b) for a, b in zip(profile, profile[1:])])]
    key = {(round(l, 4), round(u, 4)): d for (l, u), d in zip(profile, along)}
    for f in bm.faces:
        for loop in f.loops:
            co = loop.vert.co
            loop[uvl].uv = ((co.x + st.s0 - s_origin) / tile[0], (key[(round(co.y, 4), round(co.z, 4))] - v_origin) / tile[1])
    face_toward(bm, toward)
    return mesh_object(st, name, bm, [mat], crisp)


def box(st: Station, name: str, s: tuple[float, float], l: tuple[float, float], u: tuple[float, float], mat,
        tile: tuple[float, float] = (1.0, 1.0), crisp: bool = False, drop: str = "") -> "bpy.types.Object":
    """Axis-aligned box from bmesh's cube. drop: faces to delete, any of 'x-', 'x+', 'y-', 'y+', 'z-', 'z+'.
    For a box that runs far along the track (beam, fascia, rail, lamp line) use long_box, which bends and chunks."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    size = (s[1] - s[0], l[1] - l[0], u[1] - u[0])
    bmesh.ops.scale(bm, verts=bm.verts, vec=size)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(st.x(s[0]) + size[0] / 2, l[0] + size[1] / 2, u[0] + size[2] / 2))
    if drop:
        bm.normal_update()
        axes = {"x": 0, "y": 1, "z": 2}
        gone = [f for f in bm.faces if any(f.normal[axes[d[0]]] * (1 if d[1] == "+" else -1) > 0.9 for d in drop.split())]
        bmesh.ops.delete(bm, geom=gone, context="FACES")
    uv_box(bm, tile)
    return mesh_object(st, name, bm, [mat], crisp)


def long_box(st: Station, name: str, s: tuple[float, float], l: tuple[float, float], u: tuple[float, float], mat,
             tile: tuple[float, float] = (1.0, 1.0), crisp: bool = False, drop: str = "") -> None:
    """box() for a box running far along the track (a beam, a fascia, a rail): in pieces of at most
    PIECE_M, so it follows the curve once bent and each chunk keeps its own part. In one
    piece, a beam as long as the platform would belong to a single chunk and waste most of that
    chunk's lightmap.
    A chunk is a stretch of the station with a light picture (lightmap) of its own."""
    a, b = s
    n = max(1, math.ceil((b - a) / PIECE_M))
    for k in range(n):
        inner = " ".join(([] if k == 0 else ["x-"]) + ([] if k == n - 1 else ["x+"]))  # no faces between pieces
        box(st, f"{name}_{k}", (a + (b - a) * k / n, a + (b - a) * (k + 1) / n), l, u, mat, tile, crisp=crisp,
            drop=" ".join(filter(None, (drop, inner))))


def cylinder(st: Station, name: str, s: float, l: float, u: tuple[float, float], radius: float, mat,
             segments: int = 24, caps: bool = False, crisp: bool = False) -> "bpy.types.Object":
    """Upright cylinder (column, post, lamp stem) with UVs wrapped once around."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=caps, segments=segments, radius1=radius, radius2=radius, depth=u[1] - u[0])
    bmesh.ops.translate(bm, verts=bm.verts, vec=(st.x(s), l, (u[0] + u[1]) / 2))
    uvl = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        ang = [math.atan2(lp.vert.co.y - l, lp.vert.co.x - st.x(s)) / (2 * math.pi) % 1.0 for lp in f.loops]
        if max(ang) - min(ang) > 0.5:
            ang = [a + 1 if a < 0.5 else a for a in ang]
        for lp, a in zip(f.loops, ang):
            lp[uvl].uv = (a, (lp.vert.co.z - u[0]) / (u[1] - u[0]))
    return mesh_object(st, name, bm, [mat], crisp)


def prism(st: Station, name: str, outline: list[LU], s: tuple[float, float], mat, drop_top: bool = True,
          tile: tuple[float, float] = (1.0, 1.0)) -> "bpy.types.Object":
    """A solid with an (l, u) outline, extruded along the track: ribs, steps, beams."""
    bm = bmesh.new()
    face = bm.faces.new([bm.verts.new((st.x(s[0]), l, u)) for l, u in outline])
    geom = bmesh.ops.extrude_face_region(bm, geom=[face])["geom"]
    bmesh.ops.translate(bm, verts=[g for g in geom if isinstance(g, bmesh.types.BMVert)], vec=(s[1] - s[0], 0, 0))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if drop_top:
        bm.normal_update()
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.z > 0.9], context="FACES")
    uv_box(bm, tile)
    return mesh_object(st, name, bm, [mat])


def array(obj: "bpy.types.Object", count: int, pitch: float, axis: int = 0) -> "bpy.types.Object":
    """Repeat an object along the track with an Array modifier."""
    mod = obj.modifiers.new("along the platform", "ARRAY")
    mod.use_relative_offset, mod.use_constant_offset, mod.count = False, True, count
    mod.constant_offset_displace = tuple(pitch if i == axis else 0.0 for i in range(3))
    return obj


def mirrored(st: Station, obj: "bpy.types.Object") -> "bpy.types.Object":
    """Mirror to the other face of an island platform, about the platform centre empty. Words get a twin there that reads the
    right way instead: a mirror image of lettering reads backwards (the "Middle Door" decals). The twin is the mirror
    image turned over along the line of its words, which for flat lettering on the floor keeps its turn and only moves it."""
    if obj.type == "FONT":
        import bpy
        from mathutils import Matrix
        bpy.context.view_layer.update()
        twin = obj.copy()
        twin.name = f"{obj.name}_other_face"
        for c in obj.users_collection:
            c.objects.link(twin)
        plane = st.mirror.matrix_world
        twin.matrix_world = plane @ Matrix.Diagonal((1, -1, 1, 1)) @ plane.inverted() @ obj.matrix_world @ Matrix.Diagonal((-1, 1, 1, 1))
        print(f"[mirrored] words twinned, not mirrored: {obj.name}")
        return obj
    mod = obj.modifiers.new("other platform face", "MIRROR")
    mod.use_axis, mod.mirror_object = (False, True, False), st.mirror
    return obj


def bevelled(obj: "bpy.types.Object", width: float = 0.01, segments: int = 1) -> "bpy.types.Object":
    mod = obj.modifiers.new("soft edges", "BEVEL")
    mod.width, mod.segments, mod.limit_method = width, segments, "ANGLE"
    return obj


def lathe(st: Station, name: str, outline: list[tuple[float, float]], s: float, l: float, u: float, mat,
          steps: int = 16, crisp: bool = False) -> "bpy.types.Object":
    """Spin a (radius, height) outline around a vertical axis with a Screw modifier: lamp shades, domes."""
    bm = bmesh.new()
    verts = [bm.verts.new((r, 0.0, h)) for r, h in outline]
    for pair in zip(verts, verts[1:]):
        bm.edges.new(pair)
    obj = mesh_object(st, name, bm, [mat], crisp)
    obj.location = (st.x(s), l, u)
    mod = obj.modifiers.new("spin", "SCREW")
    mod.axis, mod.steps, mod.render_steps, mod.use_merge_vertices, mod.use_normal_calculate = "Z", steps, steps, True, True
    return obj


def text(st: Station, name: str, body: str, height: float, mat, depth: float = 0.0, align: str = "CENTER",
         font: Path | None = None, crisp: bool = False) -> "bpy.types.Object":
    """Real lettering: a Blender text object. Its origin is the baseline, at the alignment point.

    It faces -y (towards the track from the platform side) until rotated. realize() turns it into mesh.
    height is not the height of a letter: Blender's text size is set to height / 0.72, and the capitals come out at 0.70 to
    0.95 of height, depending on the font. For signs use sign_lettering.line(), which takes the capitals' height itself.
    """
    curve = bpy.data.curves.new(f"{st.key}_{name}", "FONT")
    curve.body, curve.size, curve.extrude, curve.align_x = body, height / 0.72, depth / 2, align
    curve.resolution_u = 2
    if font:
        curve.font = bpy.data.fonts.load(str(font), check_existing=True)
    curve.materials.append(mat)
    obj = st.child(bpy.data.objects.new(f"{st.key}_{name}", curve), crisp)
    obj.rotation_euler = (math.pi / 2, 0.0, 0.0)
    return obj


def picture(st: Station, name: str, corner: tuple[float, float, float], across: tuple[float, float, float],
            down: tuple[float, float, float], mat, crisp: bool = True,
            uv: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)) -> "bpy.types.Object":
    """A flat rectangle carrying an image: corner is its top left in local (x, l, u).
    uv: the part of the image to show as (u0, v0, u1, v1), bottom left to top right (atlases)."""
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    c, a, d = Vector(corner), Vector(across), Vector(down)
    quad = [c + d, c + d + a, c + a, c]
    face = bm.faces.new([bm.verts.new(p) for p in quad])
    u0, v0, u1, v1 = uv
    for lp, co in zip(face.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
        lp[uvl].uv = co
    return mesh_object(st, name, bm, [mat], crisp)


def pipe(st: Station, name: str, points: list[tuple[float, float, float]], radius: float, mat) -> "bpy.types.Object":
    """A conduit or handrail: a poly curve through local (x, l, u) points with a round bevel.
    Long runs get a point every 10 m so they can be cut into arclength chunks like the sweeps."""
    dense = [points[0]]
    for p0, p1 in zip(points, points[1:]):
        n = max(1, math.ceil(math.dist(p0, p1) / 10.0))
        dense += [tuple(a + (b - a) * k / n for a, b in zip(p0, p1)) for k in range(1, n + 1)]
    points = dense
    curve = bpy.data.curves.new(f"{st.key}_{name}", "CURVE")
    curve.dimensions, curve.bevel_depth, curve.bevel_resolution, curve.use_fill_caps = "3D", radius, 1, True
    spline = curve.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for p, co in zip(spline.points, points):
        p.co = (*co, 1.0)
    curve.materials.append(mat)
    return st.child(bpy.data.objects.new(f"{st.key}_{name}", curve))


# ---------------------------------------------------------------------- arches, and the tunnel where it meets a station

def bore_profile(tk: dict, r: float, floor: float, steps: int = 36) -> list[LU]:
    """The tunnel kit's bore as an (l, u) polyline: walkway face and top, round the lining over the
    crown and back along the floor (blender/build_tunnels.py skin_profile, without the rib teeth).
    tk is tunnel_kit()."""
    bl, bu = tk["BORE_LEFT"], tk["BORE_UP"]
    a0 = math.asin((tk["WALK_TOP"] - bu) / r)
    a1 = math.pi - math.asin((floor - bu) / r)
    arc = [(bl + r * math.cos(a0 + (a1 - a0) * i / steps), bu + r * math.sin(a0 + (a1 - a0) * i / steps)) for i in range(steps + 1)]
    return [(tk["WALK_EDGE"], floor), (tk["WALK_EDGE"], tk["WALK_TOP"]), *arc, (tk["WALK_EDGE"] - 0.001, floor)]


def bore_stub(st: Station, tk: dict, s0: float, s1: float, liner, flange, rail, lamp, floor: float, name: str = "bore",
              light_at: float | None = 5.0) -> None:
    """Steel-lined bore between a station headwall and where the tunnel kit's bore takes over:
    the lining, a flange at every ring joint facing the cab, the walkway handrail and (light_at
    metres in from s0, or none) one fluorescent, all to the kit's section [Rogers: 17 ft bore,
    30 in rings; the kit's centre, walkway and light angle]."""
    r, bl, bu = tk["BORE_R"], tk["BORE_LEFT"], tk["BORE_UP"]
    sweep(st, f"{name}_lining", bore_profile(tk, r + tk["FLANGE"], floor), s0, s1, liner, (bl, bu), tile=(tk["RING"], 0.8))
    bm = bmesh.new()  # one ring joint: a flat annulus from the lining in to the flange tips
    bmesh.ops.create_cone(bm, cap_ends=False, segments=48, radius1=r + tk["FLANGE"] + 0.02, radius2=r, depth=0.0)
    for v in bm.verts:
        v.co = (0.0, bl + v.co.x, bu + v.co.y)
    buried = [f for f in bm.faces if f.calc_center_median().z < floor
              or (f.calc_center_median().y > tk["WALK_EDGE"] and f.calc_center_median().z < tk["WALK_TOP"])]
    bmesh.ops.delete(bm, geom=buried, context="FACES")
    bmesh.ops.translate(bm, verts=bm.verts, vec=(st.x(s0) + tk["RING"] / 2, 0, 0))
    uv_box(bm, (0.5, 0.5))
    bm.normal_update()
    if next(iter(bm.faces)).normal.x > 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    array(mesh_object(st, f"{name}_flanges", bm, [flange]), max(1, int((s1 - s0) / tk["RING"])), tk["RING"])
    rail_u = tk["WALK_TOP"] + 1.0
    rail_l = bl + math.sqrt(r ** 2 - (rail_u - bu) ** 2) - 0.10
    pipe(st, f"{name}_handrail", [(st.x(s0), rail_l, rail_u), (st.x(s1), rail_l, rail_u)], 0.022, rail)
    if light_at is not None and s1 - s0 > light_at + 1.2:
        a = tk["LIGHT_ANGLE"]
        ll, lu = bl + (r - 0.12) * math.cos(a), bu + (r - 0.12) * math.sin(a)
        obj = box(st, f"{name}_light", (s0 + light_at, s0 + light_at + 1.2), (ll - 0.05, ll + 0.05), (lu - 0.05, lu + 0.05), lamp, crisp=True)
        obj.data.transform(Matrix.Translation((0, ll, lu)) @ Matrix.Rotation(a - math.pi / 2, 4, "X") @ Matrix.Translation((0, -ll, -lu)))


def headwall(st: Station, tk: dict, name: str, s: float, l: tuple[float, float], u: tuple[float, float], mat,
             thick: float = 0.4, radius: float | None = None, centre: LU | None = None,
             tile: tuple[float, float] = (3.0, 3.0), square: tuple[float, float, float] | None = None) -> "bpy.types.Object":
    """A wall across the track at s with the kit's bore cut through it (Boolean, applied by realize).
    square: cut a box tunnel's opening instead, (l from, l to, top), open down to the floor.
    radius: of the opening; by default the steel bore's, to its flange tips' outside.
    centre: (l, u) of the opening; by default the kit's bore centre. tile: the face's UV scale."""
    head = box(st, name, (s - thick / 2, s + thick / 2), l, u, mat, tile)
    r = radius or tk["BORE_R"] + tk["FLANGE"]
    bl, bu = centre or (tk["BORE_LEFT"], tk["BORE_UP"])
    if square:
        cutter = box(st, f"{name}_cutter", (s - 1.0, s + 1.0), square[:2], (u[0] - 1.0, square[2]), mat)
    else:
        cutter = cylinder(st, f"{name}_cutter", s, bl, (-1.0, 1.0), r, mat, 48, caps=True)
        cutter.data.transform(Matrix.Translation((st.x(s), bl, bu)) @ Matrix.Rotation(math.pi / 2, 4, "Y") @ Matrix.Translation((-st.x(s), -bl, 0.0)))
    cutter["helper"] = 1
    cutter.display_type = "WIRE"
    cut = head.modifiers.new("bore opening", "BOOLEAN")
    cut.operation, cut.object = "DIFFERENCE", cutter
    return head


def smooth_bore_stub(st: Station, tk: dict, s0: float, s1: float, floor: float, lining, rail, tile: float = 15.24,
                     name: str = "smooth_bore") -> None:
    """Cast-concrete bore (sections.json bored_smooth) from s0 to s1 to the tunnel kit's section,
    with the walkway handrail, for where the film shows the bore starting before the kit's gap
    ends. tile: texture length along the bore (the kit's lining tile is 20 rings, 15.24 m)."""
    r, bl, bu = tk["BORE_R"], tk["BORE_LEFT"], tk["BORE_UP"]
    profile = bore_profile(tk, r, floor)
    around = sum(math.dist(a, b) for a, b in zip(profile, profile[1:]))
    sweep(st, f"{name}_lining", profile, s0, s1, lining, (bl, bu), tile=(tile, around))
    rail_u = tk["WALK_TOP"] + 1.0
    rail_l = bl + math.sqrt(r ** 2 - (rail_u - bu) ** 2) - 0.10
    pipe(st, f"{name}_handrail", [(st.x(s0), rail_l, rail_u), (st.x(s1), rail_l, rail_u)], 0.022, rail)


def segmental_arch(st: Station, name: str, s: float, l: tuple[float, float], spring: float, crown: float,
                   depth: float, thick: float, mat, steps: int = 32, tile: tuple[float, float] = (2.0, 2.0)) -> "bpy.types.Object":
    """A transverse arch rib across the station at s: a circular segment from l[0] to l[1] that
    springs at u = spring and rises to crown at mid-span. depth: the rib's radial depth; thick:
    its thickness along the track."""
    centre_l, centre_u, radius, half_angle = arch_circle(l, spring, crown)
    pts = lambda r: [(centre_l + r * math.sin(-half_angle + 2 * half_angle * i / steps),
                      centre_u + r * math.cos(-half_angle + 2 * half_angle * i / steps)) for i in range(steps + 1)]
    return prism(st, name, pts(radius) + pts(radius + depth)[::-1], (s - thick / 2, s + thick / 2), mat, drop_top=False, tile=tile)


def cross_prism(st: Station, name: str, outline_su: list[tuple[float, float]], l: tuple[float, float], mat,
                tile: tuple[float, float] = (1.5, 1.5)) -> "bpy.types.Object":
    """A solid with an (s, u) outline extruded across the track from l[0] to l[1]: stairs,
    escalator trusses, cheek walls (prism does the same with an (l, u) outline along the track)."""
    bm = bmesh.new()
    face = bm.faces.new([bm.verts.new((st.x(s), l[0], u)) for s, u in outline_su])
    geom = bmesh.ops.extrude_face_region(bm, geom=[face])["geom"]
    bmesh.ops.translate(bm, verts=[g for g in geom if isinstance(g, bmesh.types.BMVert)], vec=(0, l[1] - l[0], 0))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv_box(bm, tile)
    return mesh_object(st, name, bm, [mat])


def arch_circle(l: tuple[float, float], spring: float, crown: float) -> tuple[float, float, float, float]:
    """(centre l, centre u, radius, half angle) of the circular segment segmental_arch draws."""
    half, rise = (l[1] - l[0]) / 2, crown - spring
    radius = (half * half + rise * rise) / (2 * rise)
    return (l[0] + l[1]) / 2, crown - radius, radius, math.asin(half / radius)


def arch_height(l: float, span: tuple[float, float], spring: float, crown: float) -> float:
    """Height of a segmental_arch's underside at l."""
    centre_l, centre_u, radius, _ = arch_circle(span, spring, crown)
    return centre_u + math.sqrt(max(0.0, radius * radius - (l - centre_l) ** 2))
