"""From a modelled station to the file the simulator loads: plain meshes laid on the track, cut into pieces
along the line, their light worked out by Blender and stored in pictures (lightmaps), written as one .glb.

station_kit.py passes everything here on to the station scripts. Needs Blender.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import struct
import subprocess
from pathlib import Path

import numpy as np

try:
    import bmesh
    import bpy
    from mathutils import Vector
except ImportError:  # pragma: no cover  (the film tools import without Blender)
    bpy = None

import lightmap_smooth
from station_film import box_blur, log, write_image
from station_modelling import PREFIX, STREET, Station, image, material, principled

# A light-only lightmap (light_only=True below) stores light / LIGHT_RANGE, so light up to four
# times the level that shows a surface at its own colour fits in the JPEG before it clips.
# Measured at Powell: the median of light x gain is 1.25 and 99 % of texels are under 15 (the
# lamp hot spots), so 4 keeps the platform and walls unclipped at 8-bit sRGB precision.
LIGHT_RANGE = 4.0
END_SLACK_M = 2.0  # split_chunks: how far past the first and last bounds faces still go to the end chunk


def station_objects(st: Station) -> list:
    return [o for o in st.coll.objects if o.type in ("MESH", "CURVE", "FONT")]


def realize(st: Station) -> list:
    """Turn every modifier stack, curve and text into plain mesh data in root space.

    Objects marked "helper" (Boolean cutters) are used and then removed.
    """
    dg = bpy.context.evaluated_depsgraph_get()
    made = []
    for o in station_objects(st):
        if o.get("helper"):
            continue
        mesh = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
        mesh.transform(o.matrix_basis)
        if not mesh.uv_layers:
            mesh.uv_layers.new(name="UVMap")
        mesh.uv_layers[0].name = "UVMap"
        made.append((o, mesh))
    out = []
    for o, mesh in made:
        new = bpy.data.objects.new(o.name + ".mesh", mesh)
        for k in o.keys():
            new[k] = o[k]
        name = o.name
        bpy.data.objects.remove(o, do_unlink=True)
        new.name = name
        out.append(st.child(new))
    for o in [o for o in st.coll.objects if o.get("helper")]:
        bpy.data.objects.remove(o, do_unlink=True)
    return out


def follow_track(st: Station) -> None:
    """Shear the finished station onto the track's vertical profile (meshes must be realized)."""
    for o in station_objects(st):
        co = np.empty(len(o.data.vertices) * 3)
        o.data.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        co[:, 2] += st.rail_drop(co[:, 0])
        o.data.vertices.foreach_set("co", co.ravel())
        o.data.update()


def plan_offset(st: Station, x: np.ndarray, l: np.ndarray) -> np.ndarray:
    """Where a point modelled at (x along the chord, l to its left) lies on the real track in plan,
    in the root's frame: the track point at arclength s0 + x plus l along the track's own left
    normal there. The stations are modelled on the straight chord from s0 to s1; Balboa Park's and
    Glen Park's tracks bow up to 0.4 m off it, enough to put a platform edge into the train
    (sim/scripts/clearance.mjs checks that). Returns (n, 2) local x, y."""
    s = st.s0 + np.asarray(x, float)
    east = np.interp(s, st.pts[:, 0], st.pts[:, 1])
    north = np.interp(s, st.pts[:, 0], st.pts[:, 2])
    ds = 0.5
    te = np.interp(s + ds, st.pts[:, 0], st.pts[:, 1]) - np.interp(s - ds, st.pts[:, 0], st.pts[:, 1])
    tn = np.interp(s + ds, st.pts[:, 0], st.pts[:, 2]) - np.interp(s - ds, st.pts[:, 0], st.pts[:, 2])
    norm = np.hypot(te, tn)
    te, tn = te / norm, tn / norm
    we, wn = east - tn * l, north + te * l  # the left normal of (te, tn) is (-tn, te)
    p0, yaw = st.at(st.s0), st.root.rotation_euler.z
    de, dn = we - p0[0], wn - p0[1]
    c, si = math.cos(yaw), math.sin(yaw)
    return np.stack([c * de + si * dn, -si * de + c * dn], axis=1)


def follow_plan(st: Station) -> None:
    """Bend the finished station onto the track's real curve in plan (meshes must be realized),
    and its bake lamps with it; follow_track() then does the same for height. Afterwards cab_at()
    places the film camera on the curve too (st.bent)."""
    for o in station_objects(st):
        co = np.empty(len(o.data.vertices) * 3)
        o.data.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        co[:, :2] = plan_offset(st, co[:, 0], co[:, 1])
        o.data.vertices.foreach_set("co", co.ravel())
        o.data.update()
    lamps = bpy.data.collections.get(st.title + " / bake lights")
    for o in (lamps.objects if lamps else []):
        o.location.x, o.location.y = plan_offset(st, np.array([o.location.x]), np.array([o.location.y]))[0]
    st.bent = True


def join(objs: list, name: str) -> "bpy.types.Object":
    with bpy.context.temp_override(active_object=objs[0], selected_editable_objects=objs, selected_objects=objs):
        bpy.ops.object.join()
    objs[0].name = name
    return objs[0]


def split_chunks(st: Station, bounds: list[float]) -> list[tuple]:
    """Join the station into (lit, crisp) mesh pairs per arclength range [bounds[i], bounds[i+1])."""
    out = []
    for crisp in (False, True):
        objs = [o for o in station_objects(st) if bool(o.get("crisp")) == crisp]
        whole = join(objs, f"{st.key}_{'crisp' if crisp else 'lit'}")
        last = len(bounds) - 2
        for i, (a, b) in enumerate(zip(bounds, bounds[1:])):
            bm = bmesh.new()
            bm.from_mesh(whole.data)
            # the first and last chunks also take faces up to END_SLACK_M past the bounds: an end wall
            # modelled just outside them, as SFO's behind the bumpers, would be left out of the model
            xa, xb = st.x(a) - (END_SLACK_M if i == 0 else 0.0), st.x(b) + (END_SLACK_M if i == last else 0.0)
            gone = [f for f in bm.faces if not xa <= f.calc_center_median().x < xb]
            bmesh.ops.delete(bm, geom=gone, context="FACES")
            mesh = bpy.data.meshes.new(f"{st.key}_{i}_{'crisp' if crisp else 'lit'}")
            bm.to_mesh(mesh)
            bm.free()
            for m in whole.data.materials:
                mesh.materials.append(m)
            obj = st.child(bpy.data.objects.new(mesh.name, mesh), crisp)
            obj["s0"], obj["s1"] = float(a), float(b)
            if crisp:
                out[i] = (out[i][0], obj)
            else:
                out.append((obj, None))
        bpy.data.objects.remove(whole, do_unlink=True)
    return out


def drop_unused_slots(obj: "bpy.types.Object") -> None:
    idx = np.empty(len(obj.data.polygons), np.int32)
    obj.data.polygons.foreach_get("material_index", idx)
    used = sorted(set(idx.tolist()))
    mats = [obj.data.materials[i] for i in used]
    lut = np.zeros(max(used, default=0) + 1, np.int32)
    lut[used] = np.arange(len(used), dtype=np.int32)
    obj.data.materials.clear()  # this also zeroes every face's material index
    for m in mats:
        obj.data.materials.append(m)
    obj.data.polygons.foreach_set("material_index", lut[idx])


def lightmap_uv(obj: "bpy.types.Object", margin: float = 0.002, weight=None, min_used: float = 0.3, gaps: str = "SCALED", rotate: bool = True) -> None:
    """Second UV channel 'lightmap': every face gets its own space, packed by Smart UV Project.
    weight(face centre) -> share of texels per square metre (1 = full); islands are scaled by it
    and packed again, so surfaces the cab hardly sees give their texels to those it does.
    min_used: the share of the square the packed islands must cover; a chunk of many small
    fittings (Glen Park's pilasters and beams) packs less tightly and may pass a lower one.
    gaps: Blender's margin method. SCALED widens the gap with the number of islands, so thousands of railing pickets
    leave most of the square empty (Balboa Park, 15 %); FRACTION keeps it at margin times the square.
    rotate: whether the packing after weighting may turn islands. In the Oakland and Mission stations it squashed the
    weighted islands 16 times along one side, and the blur then darkened their ends; False keeps the texels square."""
    mesh = obj.data
    lm = mesh.uv_layers.get("lightmap") or mesh.uv_layers.new(name="lightmap")
    mesh.uv_layers.active = lm
    mesh.uv_layers["UVMap"].active_render = True
    for o in bpy.context.view_layer.objects:
        o.select_set(o == obj)
    bpy.context.view_layer.objects.active = obj
    ctx = dict(active_object=obj, object=obj, selected_objects=[obj], selected_editable_objects=[obj])
    win = bpy.context.window_manager.windows[0] if bpy.context.window_manager.windows else None
    area = next((a for a in win.screen.areas if a.type == "VIEW_3D"), None) if win else None
    if area is not None:  # in an open Blender the UV operators need a 3D view to run in
        ctx.update(window=win, area=area, region=next(r for r in area.regions if r.type == "WINDOW"))
    with bpy.context.temp_override(**ctx):
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        # correct_aspect off: the lightmap has nothing to do with the colour texture's shape (a
        # 4 x 1.5 m wall texture at 1024 x 384 squashed every island and failed the 30 % check)
        bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=margin, margin_method=gaps if weight is None else "SCALED", correct_aspect=False)
        if weight is not None:
            from bpy_extras import bmesh_utils
            bm = bmesh.from_edit_mesh(mesh)
            uvl = bm.loops.layers.uv["lightmap"]
            for island in bmesh_utils.bmesh_linked_uv_islands(bm, uvl):
                k = math.sqrt(sum(weight(f.calc_center_median()) for f in island) / len(island))
                if k < 0.999:
                    loops = [lp for f in island for lp in f.loops]
                    c = sum((lp[uvl].uv for lp in loops), Vector((0.0, 0.0))) / len(loops)
                    for lp in loops:
                        lp[uvl].uv = c + (lp[uvl].uv - c) * k
            bmesh.update_edit_mesh(mesh)
            bpy.ops.uv.pack_islands(rotate=rotate, margin=margin, margin_method=gaps)
        bpy.ops.object.mode_set(mode="OBJECT")
    mesh.uv_layers.active = mesh.uv_layers["UVMap"]
    uv = np.empty(len(mesh.loops) * 2)
    mesh.uv_layers["lightmap"].data.foreach_get("uv", uv)  # layers are rebuilt on leaving edit mode
    if len(uv) and 1 + 1e-3 < uv.max() <= 1.1 and uv.min() >= -1e-3:
        # pack_islands now and then leaves one island a little outside (16th St Mission, 2 to 4 %): scale all of them back in
        log(f"{obj.name}: lightmap reached {uv.max():.3f} after packing; scaled back into the square")
        uv /= uv.max()
        mesh.uv_layers["lightmap"].data.foreach_set("uv", uv)
    assert len(uv) == 0 or (uv.min() >= -1e-3 and uv.max() <= 1 + 1e-3), f"lightmap UVs of {obj.name} were not packed"
    used = uv_coverage(mesh)
    if used < min_used and weight is not None:  # pack_islands sometimes leaves the shrunk islands unscaled
        log(f"{obj.name}: lightmap uses {used:.0%} of the square after weighting; packing again without weights")
        lightmap_uv(obj, margin, min_used=min_used, gaps=gaps)
    elif used < min_used:
        raise RuntimeError(f"lightmap of {obj.name} uses only {used:.0%} of the square")


def uv_coverage(mesh: "bpy.types.Mesh", layer: str = "lightmap") -> float:
    """Share of the unit UV square the faces cover. A fan of signed triangles, so that a face with a bay in its outline,
    like the wall round a tunnel's mouth, counts once (16th St's end read 128 %)."""
    uv = np.empty(len(mesh.loops) * 2)
    mesh.uv_layers[layer].data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    start = np.empty(len(mesh.polygons), np.int32)
    total = np.empty(len(mesh.polygons), np.int32)
    mesh.polygons.foreach_get("loop_start", start)
    mesh.polygons.foreach_get("loop_total", total)
    area = np.zeros(len(total))
    for k in range(1, total.max(initial=2) - 1):
        ok = total > k + 1
        a, b, c = uv[start[ok]], uv[start[ok] + k], uv[start[ok] + k + 1]
        area[ok] += ((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]) / 2
    return float(np.abs(area).sum())


def bake_lighting(obj: "bpy.types.Object", path: Path, size: int = 2048, samples: int = 32, gain: float = 1.0,
                  light_only: bool = False, blur: int = 4) -> "bpy.types.Image":
    """Bake the light falling on one mesh and its base colour on its 'lightmap' UVs with Cycles,
    and write their product as a JPEG lightmap. With light_only the colour is not baked and the
    JPEG holds the light alone (see compose_lightmap).

    Light and colour are baked apart (Cycles does not denoise bakes): the light is smooth, so its
    sample noise is blurred out, and the colour needs one sample. Both are kept as half-float EXR
    beside the JPEG, so the lightmap can be re-exposed with compose_lightmap() without a re-bake.
    The scene's render engine and samples are put back afterwards (it may be the user's open file)."""
    scene = bpy.context.scene
    before = (scene.render.engine, scene.cycles.samples)
    try:
        scene.render.engine = "CYCLES"
        bake_pass(obj, path.with_name(path.stem + "_light.exr"), size, samples, colour=False)
        if not light_only:
            bake_pass(obj, path.with_name(path.stem + "_colour.exr"), size, 1, colour=True)
    finally:
        scene.render.engine, scene.cycles.samples = before
    return compose_lightmap(path, gain, blur=blur, light_only=light_only)


def bake_pass(obj: "bpy.types.Object", out: Path, size: int, samples: int, colour: bool) -> None:
    """One DIFFUSE bake of obj into a half-float EXR: either light (direct + indirect) or colour."""
    scene = bpy.context.scene
    scene.cycles.samples = samples
    bake = scene.render.bake
    bake.use_pass_direct = bake.use_pass_indirect = not colour
    bake.use_pass_color = colour
    bake.margin, bake.use_clear = 6, True
    img = bpy.data.images.new(PREFIX + out.stem, size, size, alpha=False, float_buffer=True)
    for mat in obj.data.materials:
        node = mat.node_tree.nodes.new("ShaderNodeTexImage")
        node.name, node.image = "BAKE", img
        mat.node_tree.nodes.active = node
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    try:
        bpy.ops.object.bake(type="DIFFUSE", uv_layer="lightmap")
        out.parent.mkdir(parents=True, exist_ok=True)
        img.filepath_raw, img.file_format = str(out), "OPEN_EXR"
        settings = scene.render.image_settings
        keep = (settings.file_format, settings.color_depth, settings.exr_codec)
        settings.file_format, settings.color_depth, settings.exr_codec = "OPEN_EXR", "16", "ZIP"
        img.save_render(str(out), scene=scene)
        settings.file_format, settings.color_depth, settings.exr_codec = keep
    finally:
        bpy.data.images.remove(img)
        for mat in obj.data.materials:
            mat.node_tree.nodes.remove(mat.node_tree.nodes["BAKE"])


def read_exr(path: Path) -> np.ndarray:
    img = bpy.data.images.load(str(path), check_existing=False)
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(h, w, 4)[::-1, :, :3]


def compose_lightmap(path: Path, gain: float, blur: int = 4, light_only: bool = False, quality: int = 90) -> "bpy.types.Image":
    """Lightmap JPEG = blurred light x colour x gain, from the two EXRs bake_lighting kept.

    light_only: blurred light x gain / LIGHT_RANGE instead. The colour then comes from the
    material's own base colour texture at its full resolution, multiplied in by the simulator
    (models.js draws it as a three.js light map). Light is smooth, so a small lightmap holds it;
    light x colour at the same size smears tiles and grout into a blur.
    quality: the JPEG's; a train car passes less to stay inside its size budget."""
    light = box_blur(read_exr(path.with_name(path.stem + "_light.exr")), blur)
    if light_only:
        rgb = light * (gain / LIGHT_RANGE)
    else:
        rgb = light * read_exr(path.with_name(path.stem + "_colour.exr")) * gain
    srgb = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * np.clip(rgb, 0, None) ** (1 / 2.4) - 0.055)
    if light_only:  # what blurring leaves of the noise shows as streaks on plain ceilings
        srgb = lightmap_smooth.smooth(np.clip(srgb, 0, 1))
    write_image(srgb, path, quality=quality)
    old = bpy.data.images.get(PREFIX + path.name)
    if old is not None:
        old.reload()
        return old
    return image(path)


def lit_materials(obj: "bpy.types.Object", baked: "bpy.types.Image", tag: str, strength: float = 1.0,
                  light_only: bool = False) -> None:
    """Give a baked mesh its own copies of its materials with the bake wired in as emission.

    The simulator adds glTF as it is, with only a faint ambient light and the headlight, so
    the station's lighting has to travel in the file: base colour stays on UV 0 for the
    headlight, and the baked light times colour goes out as the emissive texture on UV 1.
    With light_only the emissive texture holds light alone; the material's custom property
    baked_light (exported as glTF extras) says so and gives LIGHT_RANGE, and the simulator
    turns it into a light map that multiplies the base colour. Blender renders need
    show_colour_under_light() after export to look the same.
    """
    for i, mat in enumerate(obj.data.materials):
        new = mat.copy()
        new.name = f"{mat.name}.{tag}"
        nt = new.node_tree
        node, uv = nt.nodes.new("ShaderNodeTexImage"), nt.nodes.new("ShaderNodeUVMap")
        node.image, node.label, uv.uv_map = baked, "baked light", "lightmap"
        nt.links.new(uv.outputs["UV"], node.inputs["Vector"])
        b = principled(new)
        nt.links.new(node.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = strength
        if light_only:
            new["baked_light"] = LIGHT_RANGE
        obj.data.materials[i] = new


MERGE_COLOUR = "merge_colour"  # the face-corner colour attribute merge_plain_materials writes (glTF COLOR_0)
NEAR = 0.0005  # metres a corner may move between two builds of a mesh and keep its place in the lightmap
MERGE_STEP = 0.05  # roughness and metallic are matched to this step when plain materials merge


def plain_key(mat: "bpy.types.Material") -> tuple | None:
    """What a plain material shares with others it may merge with, or None if it must stay apart:
    a textured base colour, transparency, or an emission of its own (a lamp lens) keep it apart, and so does
    "keep_name", for paint the game finds by its name.
    Lit materials (lit_materials) keep their baked light, so only those of one chunk merge. Paint in the
    street's daylight (station_modelling.street_copy) stays apart from paint in the station's own light."""
    b = principled(mat)
    if mat.get("keep_name") or b.inputs["Base Color"].links or b.inputs["Alpha"].default_value < 1.0:
        return None
    light = b.inputs["Emission Color"].links
    strength = b.inputs["Emission Strength"].default_value
    if light:
        emission = (light[0].from_node.image.name, round(strength, 4), mat.get("baked_light"))
    elif strength > 0:
        return None
    else:
        emission = None
    step = lambda v: round(v / MERGE_STEP) * MERGE_STEP  # noqa: E731
    return (emission, step(b.inputs["Roughness"].default_value), step(b.inputs["Metallic"].default_value),
            mat.use_backface_culling, STREET if mat.name.split(".")[0].endswith(STREET) else "")


def merge_plain_materials(obj: "bpy.types.Object") -> int:
    """Fewer draw calls: the glTF has one primitive per material per chunk, and most of a station's
    materials are plain colours. Materials that differ only in base colour become one, whose base
    colour comes from a face-corner colour attribute (exported as COLOR_0; three.js multiplies by
    it). Roughness and metallic snap to MERGE_STEP. UVs, lightmap and textured materials are left
    as they are. Returns how many slots were folded away."""
    mesh = obj.data
    n = len(mesh.polygons)
    if n == 0:
        return 0
    index = np.empty(n, np.int32)
    mesh.polygons.foreach_get("material_index", index)
    groups: dict[tuple, list[int]] = {}
    for slot in np.unique(index):
        mat = mesh.materials[slot]
        key = plain_key(mat) if mat is not None else None
        if key is not None:
            groups.setdefault(key, []).append(int(slot))
    groups = {k: v for k, v in groups.items() if len(v) > 1}
    if not groups:
        return 0
    attr = mesh.color_attributes.get(MERGE_COLOUR) or mesh.color_attributes.new(MERGE_COLOUR, "FLOAT_COLOR", "CORNER")
    colours = np.ones((len(mesh.loops), 4), np.float32)
    starts, totals = np.empty(n, np.int32), np.empty(n, np.int32)
    mesh.polygons.foreach_get("loop_start", starts)
    mesh.polygons.foreach_get("loop_total", totals)
    corner_face = np.repeat(np.arange(n), totals)
    folded = 0
    for k, (key, slots) in enumerate(groups.items()):
        first = mesh.materials[slots[0]]
        merged = first.copy()
        merged.name = f"{PREFIX}plain_{k}.{obj.name}{key[-1]}"
        nt, b = merged.node_tree, principled(merged)
        node = nt.nodes.new("ShaderNodeVertexColor")
        node.layer_name = MERGE_COLOUR
        nt.links.new(node.outputs["Color"], b.inputs["Base Color"])
        b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = key[1], key[2]
        mesh.materials.append(merged)
        target = len(mesh.materials) - 1
        for slot in slots:
            colours[np.isin(corner_face, np.flatnonzero(index == slot))] = principled(mesh.materials[slot]).inputs["Base Color"].default_value
            index[index == slot] = target
        folded += len(slots) - 1
    attr.data.foreach_set("color", colours.ravel())
    mesh.polygons.foreach_set("material_index", index)
    mesh.update()
    return folded


def merge_self_check() -> None:
    """blender --background --python-expr "import sys; sys.path.insert(0, 'blender'); import station_kit as K;
    K.merge_self_check()": three plain lit
    materials and a textured one on four quads must come out as two materials, each quad keeping
    its colour, the lightmap UVs untouched."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    light = bpy.data.images.new("check_light", 4, 4)
    mats = [material(f"check_{i}", c, 0.8) for i, c in enumerate(((1, 0, 0), (0, 1, 0), (0, 0, 1)))]
    tex = material("check_tex", (1, 1, 1), 0.8)
    tex_node = tex.node_tree.nodes.new("ShaderNodeTexImage")
    tex_node.image = light
    tex.node_tree.links.new(tex_node.outputs["Color"], principled(tex).inputs["Base Color"])
    bm = bmesh.new()
    for i in range(4):
        v = [bm.verts.new((i + x, y, 0)) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
        bm.faces.new(v).material_index = i
    mesh = bpy.data.meshes.new("check")
    bm.to_mesh(mesh)
    for m in (*mats, tex):
        mesh.materials.append(m)
    obj = bpy.data.objects.new("check", mesh)
    bpy.context.scene.collection.objects.link(obj)
    mesh.uv_layers.new(name="UVMap")
    lm = mesh.uv_layers.new(name="lightmap")
    for i, d in enumerate(lm.data):
        d.uv = (i * 0.01, 0.5)
    lit_materials(obj, light, "check", light_only=True)
    assert merge_plain_materials(obj) == 2
    used = {p.material_index for p in mesh.polygons}
    assert len(used) == 2, used
    colours = mesh.color_attributes[MERGE_COLOUR].data
    for i, want in enumerate(((1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 1))):
        got = tuple(round(c, 3) for c in colours[mesh.polygons[i].loop_start].color[:3])
        assert got == want, (i, got, want)
    assert all(abs(d.uv[0] - i * 0.01) < 1e-6 for i, d in enumerate(mesh.uv_layers["lightmap"].data))
    merged = mesh.materials[mesh.polygons[0].material_index]
    assert principled(merged).inputs["Emission Color"].links, "the merged material lost its baked light"
    import struct
    import tempfile
    glb = Path(tempfile.mkdtemp()) / "check.glb"
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB")
    raw = glb.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    prims = gltf["meshes"][0]["primitives"]
    assert len(prims) == 2, len(prims)  # one draw call for the three plain quads, one for the textured
    assert all("COLOR_0" in p["attributes"] and "TEXCOORD_1" in p["attributes"] for p in prims), prims
    plain = [gltf["materials"][p["material"]] for p in prims if gltf["materials"][p["material"]]["name"].startswith(PREFIX + "plain")]
    assert len(plain) == 1 and "baseColorTexture" not in plain[0].get("pbrMetallicRoughness", {}), plain
    print("merge_plain_materials self-check passed")


def show_colour_under_light(objs: list) -> None:
    """Make light-only baked materials render in Blender as the simulator draws them:
    emission = lightmap x base colour x LIGHT_RANGE. Only after export: the glTF exporter
    needs the lightmap wired straight to emission. Running it twice changes nothing."""
    mats = {m for o in objs if o.type == "MESH" for m in o.data.materials if m is not None and m.get("baked_light")}
    for mat in mats:
        nt, b = mat.node_tree, principled(mat)
        if "LIGHT_X_COLOUR" in nt.nodes:
            continue
        mul = nt.nodes.new("ShaderNodeMix")
        mul.name, mul.data_type, mul.blend_type = "LIGHT_X_COLOUR", "RGBA", "MULTIPLY"
        mul.inputs["Factor"].default_value = 1.0
        light, colour = mul.inputs[6], mul.inputs[7]  # A and B of the colour mix
        nt.links.new(b.inputs["Emission Color"].links[0].from_socket, light)
        base = b.inputs["Base Color"]
        if base.links:
            nt.links.new(base.links[0].from_socket, colour)
        else:
            colour.default_value = base.default_value
        nt.links.new(mul.outputs[2], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value *= mat["baked_light"]


def export_glb(objs: list, path: Path, image_quality: int = 85) -> dict:
    """Selected objects to one .glb in the simulator's frame (+Y up, x east, z = -north), with extras.
    image_quality: the JPEG quality every image is written at.
    With BAKE_CHUNKS and BAKED_GLB the pieces that were not baked anew get their light coordinates from the model
    BAKED_GLB names (lightmap_keep.py), and `path` is only written if every one of their baked faces fits: Blender packs
    the faces into the lightmap differently from run to run. Without BAKED_GLB, kept_or_stop has made sure
    that this run laid them out as their bake did."""
    path.parent.mkdir(parents=True, exist_ok=True)
    only, baked = os.environ.get("BAKE_CHUNKS"), os.environ.get("BAKED_GLB")
    fresh = [tag for tag in (only or "").split(",") if tag not in ("", "none")]
    keeps_light = only is not None and baked and any(m and m.get("baked_light") for o in objs for m in o.data.materials)
    target = path.with_name(f".{path.stem}.next.glb") if keeps_light else path
    for o in bpy.context.view_layer.objects:
        o.select_set(o in objs)
    bpy.context.view_layer.objects.active = objs[0]
    wanted = dict(filepath=str(target), export_format="GLB", use_selection=True, export_yup=True, export_texcoords=True,
                  export_normals=True, export_materials="EXPORT", export_image_format="JPEG", export_image_quality=image_quality,
                  export_jpeg_quality=image_quality, export_extras=True, export_apply=False, export_cameras=False, export_lights=False,
                  export_animations=False, export_draco_mesh_compression_enable=False)
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})
    if keeps_light:
        try:
            subprocess.run(["python3", str(Path(__file__).with_name("lightmap_keep.py")), baked, str(target), *fresh], check=True)
            target.replace(path)
        finally:
            target.unlink(missing_ok=True)
    root = Path(__file__).resolve().parent.parent
    # plain red screens get BART's case with its platform number; rods go up to the ceiling that is really over them
    for script in ("red_boards.py", "hang_boards.py"):
        subprocess.run([str(root / "tools/lidar/.venv/bin/python"), str(root / "pipeline" / script), str(path), "--write"], check=True)
    raw = path.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    tris = sum(gltf["accessors"][p["indices"]]["count"] // 3 for m in gltf["meshes"] for p in m["primitives"])
    return {"mb": round(len(raw) / 1e6, 2), "triangles": tris, "meshes": len(gltf["meshes"]),
            "materials": len(gltf.get("materials", [])), "images": len(gltf.get("images", []))}


def bake_lamp(st: Station, name: str, kind: str, loc: tuple[float, float, float], power: float,
              colour: tuple[float, float, float], **settings: object) -> "bpy.types.Object":
    """A real light for the Cycles bake only (never exported), at local (x, l, u) above the rail,
    in the station's "bake lights" collection. settings go on the light data (spot_size, ...)."""
    title = st.title + " / bake lights"
    coll = bpy.data.collections.get(title)
    if coll is None:
        coll = bpy.data.collections.new(title)
        st.coll.children.link(coll)
    data = bpy.data.lights.new(f"{st.key}_{name}", kind)
    data.energy, data.color = power, colour
    for k, v in settings.items():
        setattr(data, k, v)
    obj = bpy.data.objects.new(f"{st.key}_{name}", data)
    obj.location = (loc[0], loc[1], loc[2] + float(st.rail_drop(loc[0])))
    obj.parent = st.root
    coll.objects.link(obj)
    return obj


def mesh_digest(mesh: "bpy.types.Mesh") -> str:
    """A fingerprint of a mesh's corners, to a tenth of a millimetre."""
    co = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", co)
    return hashlib.sha1(np.round(co, 4).tobytes()).hexdigest()


def whole_digest(mesh: "bpy.types.Mesh") -> str:
    """A fingerprint of a mesh with the order of its faces and their places in the lightmap."""
    loops = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", loops)
    uv = np.empty(len(mesh.loops) * 2, np.float32)
    mesh.uv_layers["lightmap"].data.foreach_get("uv", uv)
    return hashlib.sha1(mesh_digest(mesh).encode() + loops.tobytes() + np.round(uv, 4).tobytes()).hexdigest()


def shape_note(mesh: "bpy.types.Mesh") -> str:
    """What light_<piece>.shape says about the mesh its lightmap was baked for: its corners, then its whole layout."""
    return f"{mesh_digest(mesh)} {whole_digest(mesh)}"


def kept_or_stop(mesh: "bpy.types.Mesh", shape: Path, tag: str) -> None:
    """Stops the build if a piece cannot keep its last lightmap: its shape has changed, or Blender has laid its faces out
    differently this time, which would put light and shadow on the wrong walls. BAKED_GLB makes up for the second."""
    if os.environ.get("BAKED_GLB"):  # lightmap_keep.py compares the shapes face by face; the fingerprint also changes with the order of the points
        return
    corners, _, layout = (shape.read_text() if shape.exists() else "").partition(" ")
    assert not corners or corners == mesh_digest(mesh), f"{tag} has changed since its last bake: bake it too"
    ask = "Name the model made with that bake in BAKED_GLB (for a station in the game its file in assets/sf/stations/), or bake this piece too."
    assert layout, f"{tag}: {shape.name} is missing or from before layouts were kept, so nothing says how the last bake laid out the lightmap. {ask}"
    assert layout == whole_digest(mesh), f"{tag}: the lightmap is laid out differently than at its last bake, so its light would land on the wrong walls. {ask}"


GRID = 0.001  # metres: faces are put in order by where their corners lie, to the millimetre


def placed_order(points: np.ndarray, starts: np.ndarray, totals: np.ndarray, co: np.ndarray) -> tuple[np.ndarray, bytes]:
    """corner_order() on plain arrays: the face corners ordered by where they lie (to GRID), each face read round from its
    lowest corner, and the places in that order as bytes. Vertex numbers are not used: joining the same objects in another
    order renumbers them, which would throw a kept layout away though no corner had moved.
    Faces over the very same places keep the order of their vertex numbers between them."""
    cell = [tuple(p) for p in np.round(co.reshape(-1, 3) / GRID).astype(np.int64).tolist()]
    faces = []
    for start, total in zip(starts.tolist(), totals.tolist()):
        ring = points[start:start + total].tolist()
        where = [cell[v] for v in ring]
        first = where.index(min(where))
        turn = [(first + k) % total for k in range(total)]
        faces.append((tuple(where[k] for k in turn), tuple(ring[k] for k in turn), [start + k for k in turn]))
    faces.sort(key=lambda face: face[:2])
    order = np.array([corner for _, _, corners in faces for corner in corners], np.int64)
    return order, repr([where for where, _, _ in faces]).encode()


def corner_order(mesh: "bpy.types.Mesh") -> tuple[np.ndarray, str]:
    """The mesh's face corners in an order that does not depend on how its faces are listed or its points numbered, which
    both change from build to build (placed_order). Also a fingerprint of the mesh and its faces in that order."""
    points, starts, totals = (np.empty(n, np.int32) for n in (len(mesh.loops), len(mesh.polygons), len(mesh.polygons)))
    co = np.empty(len(mesh.vertices) * 3, np.float64)
    mesh.loops.foreach_get("vertex_index", points)
    mesh.polygons.foreach_get("loop_start", starts)
    mesh.polygons.foreach_get("loop_total", totals)
    mesh.vertices.foreach_get("co", co)
    order, named = placed_order(points, starts, totals, co)
    return order, hashlib.sha1(mesh_digest(mesh).encode() + named).hexdigest()


def layout_digest(mesh: "bpy.types.Mesh", kept: Path | None = None) -> str:
    """A fingerprint of a mesh and the places of its faces in the lightmap, whatever order they are listed in. With the
    file of save_layout() the mesh's own part is the one kept there, so a hair's difference between builds changes nothing."""
    order, key = corner_order(mesh)
    if kept is not None and kept.exists():
        with np.load(kept) as file:
            key = str(file["key"])
    uv = np.empty(len(mesh.loops) * 2, np.float32)
    mesh.uv_layers["lightmap"].data.foreach_get("uv", uv)
    return hashlib.sha1(key.encode() + np.round(uv.reshape(-1, 2)[order], 4).tobytes()).hexdigest()


def save_layout(mesh: "bpy.types.Mesh", file: Path) -> None:
    """Keeps where each face lies in the lightmap. Blender packs the same mesh differently every time, so a bake of
    one piece a run (Steps) would start again at its first piece at every run."""
    order, key = corner_order(mesh)
    uv = np.empty(len(mesh.loops) * 2, np.float32)
    mesh.uv_layers["lightmap"].data.foreach_get("uv", uv)
    file.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(file, key=key, uv=uv.reshape(-1, 2)[order], at=corner_places(mesh, order), order="places")


def corner_places(mesh: "bpy.types.Mesh", order: np.ndarray) -> np.ndarray:
    """Where each face corner lies, in the order of corner_order()."""
    points, co = np.empty(len(mesh.loops), np.int32), np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.loops.foreach_get("vertex_index", points)
    mesh.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)[points[order]]


def same_mesh(at: np.ndarray, kept: np.ndarray, name: str) -> bool:
    """Whether every corner lies within NEAR of where it lay when the layout was kept. A cut can fall a hair to either
    side from one build to the next; that gave the piece a new fingerprint, and its finished light was thrown away."""
    if at.shape != kept.shape:
        log(f"{name}: {len(at)} face corners, {len(kept)} when its layout was kept")
        return False
    apart = np.linalg.norm(at - kept, axis=1)
    if apart.max(initial=0) >= NEAR:
        log(f"{name}: {int((apart >= NEAR).sum())} of {len(at)} face corners lie elsewhere than when its layout was kept, up to {apart.max():.4f} m")
        return False
    return True


def numbered_order(mesh: "bpy.types.Mesh") -> tuple[np.ndarray, str]:
    """The corner order and key of layouts kept before placed_order: faces by their vertex numbers. Only to read
    those layouts; a mesh with the same face twice gets no key."""
    points, starts, totals = (np.empty(n, np.int32) for n in (len(mesh.loops), len(mesh.polygons), len(mesh.polygons)))
    mesh.loops.foreach_get("vertex_index", points)
    mesh.polygons.foreach_get("loop_start", starts)
    mesh.polygons.foreach_get("loop_total", totals)
    faces = []
    for start, total in zip(starts.tolist(), totals.tolist()):
        ring = points[start:start + total].tolist()
        first = ring.index(min(ring))
        faces.append((tuple(ring[first:] + ring[:first]), [start + (first + k) % total for k in range(total)]))
    faces.sort(key=lambda face: face[0])
    order = np.array([corner for _, corners in faces for corner in corners], np.int64)
    if any(a[0] == b[0] for a, b in zip(faces, faces[1:])):
        return order, ""
    return order, hashlib.sha1(mesh_digest(mesh).encode() + repr([ring for ring, _ in faces]).encode()).hexdigest()


def renew(file: Path, key: str, kept_key: str, kept_uv: np.ndarray, uv: np.ndarray, at: np.ndarray) -> None:
    """Writes a layout kept in another order again in today's order (uv and at in corner_order()). A step note made on the
    old one moves with it, since layout_digest() reads the layout in its order: the finished light stays finished."""
    step = file.with_name(file.name.replace(".layout.npz", ".step"))
    old = hashlib.sha1(kept_key.encode() + np.round(kept_uv, 4).tobytes()).hexdigest()
    np.savez_compressed(file, key=key, uv=uv, at=at, order="places")
    if step.exists():
        name, _, digest = step.read_text().rpartition(" ")
        if digest == old:
            step.write_text(f"{name} {hashlib.sha1(key.encode() + np.round(uv, 4).tobytes()).hexdigest()}")
            log(f"{step.name}: its finished light moves to the layout in today's order")


def take_layout(mesh: "bpy.types.Mesh", file: Path) -> bool:
    """Gives the mesh the lightmap layout save_layout() kept. False when there is none for this very mesh. A layout kept in
    the order of vertex numbers (before placed_order) is still taken when its old key matches or its corners lie
    within NEAR in that order; it is then written
    again in today's order, and its piece's step note with it, so a finished piece stays finished."""
    if not file.exists():
        return False
    order, key = corner_order(mesh)
    with np.load(file) as kept:
        places, today = "at" in kept.files, "order" in kept.files  # the oldest have no places; "order" since placed_order
        kept_key, kept_uv = str(kept["key"]), kept["uv"]
        kept_at = kept["at"] if places else None
    at = corner_places(mesh, order)
    p, older = np.arange(len(order)), False
    if kept_key != key:
        old_order, old_key = numbered_order(mesh)
        hair = (places and not today and kept_at.shape == at.shape  # kept in that order a hair apart
                and np.linalg.norm(corner_places(mesh, old_order) - kept_at, axis=1).max(initial=0) < NEAR)
        if kept_key == old_key or hair:  # the same mesh, kept in the order of vertex numbers
            where = np.empty(len(old_order), np.int64)
            where[old_order] = np.arange(len(old_order))
            p, older = where[order], True
        elif not places:
            log(f"{mesh.name}: another mesh than when {file.name} was kept, and that holds no corner places to compare; its light is baked again")
            return False
        elif not (at.shape == kept_at.shape and np.linalg.norm(at - kept_at, axis=1).max(initial=0) < NEAR):
            if today or at.shape != kept_at.shape:
                same_mesh(at, kept_at, mesh.name)  # says how it differs
            else:  # kept in the order of vertex numbers: its places cannot be compared in today's order
                log(f"{mesh.name}: not the mesh it was when its layout was kept in the order of vertex numbers ({file.name}), which a renumbering breaks; its light is baked again")
            return False
    uv = np.empty((len(mesh.loops), 2), np.float32)
    uv[order] = kept_uv[p]
    if older:
        renew(file, key, kept_key, kept_uv, uv[order], at)
    elif not places:  # kept in today's order before places were kept: add them, as the file of 05:05 did
        np.savez_compressed(file, key=kept_key, uv=kept_uv, at=at, order="places")
    layer = mesh.uv_layers.get("lightmap") or mesh.uv_layers.new(name="lightmap")
    layer.data.foreach_set("uv", uv.ravel())
    mesh.uv_layers.active = mesh.uv_layers["UVMap"]
    mesh.uv_layers["UVMap"].active_render = True
    return True


class Steps:
    """BAKE_STEP=name in the environment: one lightmap a run, so that a long bake gives the machine back in between.
    Each finished lightmap leaves a note with that name and the mesh it belongs to. A run bakes the first piece without
    such a note and leaves with code MORE while others still lack one; the last run goes on and exports."""
    MORE = 10

    def __init__(self, bake_dir: Path, pairs: list, tags: list[str]) -> None:
        self.name, self.folder = os.environ.get("BAKE_STEP"), bake_dir
        self.notes = {tag: (bake_dir / f"light_{tag}.step", f"{self.name} {layout_digest(lit.data, bake_dir / f"light_{tag}.layout.npz")}") for (lit, _), tag in zip(pairs, tags)} if self.name else {}
        self.left = [tag for tag, (note, text) in self.notes.items() if not (note.exists() and note.read_text() == text)]

    def skips(self, tag: str) -> bool:
        return bool(self.name) and tag not in self.left[:1]

    def baked(self, tag: str) -> None:
        if not self.name:
            return
        (self.folder / f"light_{tag}_light.exr").unlink(missing_ok=True)  # the raw light, 15 MB, is in the lightmap now
        note, text = self.notes[tag]
        note.write_text(text)
        if len(self.left) > 1:
            log(f"{len(self.left) - 1} more lightmaps to bake: {', '.join(self.left[1:])}")
            os._exit(self.MORE)


def bake_chunks(st: Station, bounds: list[float], bake_dir: Path, bake: bool = True, weight=None,
                size: int = 2048, samples: int = 32, gain: float = 1.25, emit: float = 1.0, min_used: float = 0.3,
                bend: bool = False, light_only: bool = False, blur: int = 4, merge: bool = False, rotate: bool = True) -> list:
    """Everything after modelling: realize, shear onto the track, split
    by arclength, bake each chunk's lightmap (all chunks before any is wired in, so none lights
    another), join each chunk's self-lit parts and name it station_<key>_sNNNNN_sNNNNN with s0 and
    s1 as custom properties (exported as glTF extras). Bake lamps must already be placed
    (bake_lamp); they are switched off afterwards. Without bake the lamps stay on for previews.
    light_only: lightmaps of light alone (compose_lightmap), so they can be small.
    blur: box blur radius in lightmap pixels that hides the bake's sample noise (compose_lightmap).
    merge: fold each chunk's plain-colour materials together (merge_plain_materials), for fewer draw calls.
    rotate: lightmap_uv's, for the packing of weighted islands.
    BAKE_CHUNKS in the environment ("s08825_s08855,..." or "none") bakes just those chunks and keeps the others'
    lightmaps of the last bake: for a change that touches one chunk, or only parts that light themselves.
    BAKED_GLB names the model made with that bake, which says where each face lies in the lightmap (kept_or_stop).
    BAKE_QUICK=1 takes half the samples and one more pixel of blur, which averages twice as many pixels: half the
    time and no more noise, with slightly softer shadow edges.
    BAKE_STEP=name bakes one piece a run (Steps)."""
    only = os.environ.get("BAKE_CHUNKS")
    if os.environ.get("BAKE_QUICK"):
        samples, blur = samples // 2, blur + 1
    for o in [o for o in st.coll.objects if o.get("helper")]:
        o.hide_render = True
    realize(st)
    if bend:  # onto the real curve in plan (follow_plan); off by default so older builds stay as they were
        follow_plan(st)
    follow_track(st)
    pairs = split_chunks(st, bounds)
    tags = [f"s{int(a):05d}_s{int(b):05d}" for a, b in zip(bounds, bounds[1:])]
    for _, crisp in pairs:
        if crisp is not None:  # fixtures, signs and adverts do not light the bake; the lamps do
            crisp.visible_diffuse = crisp.visible_glossy = False
    if bake:
        for (lit, _), tag in zip(pairs, tags):  # pack them all first, so one that packs too loosely stops the run before any baking
            drop_unused_slots(lit)
            saved = bake_dir / f"light_{tag}.layout.npz" if os.environ.get("BAKE_STEP") else None
            if saved is None or not take_layout(lit.data, saved):
                lightmap_uv(lit, weight=weight, min_used=min_used, rotate=rotate)
                if saved is not None:
                    save_layout(lit.data, saved)
            area = sum(f.area for f in lit.data.polygons)
            log(f"{tag}: {area:.0f} m2 in {uv_coverage(lit.data):.0%} of {size} px, "
                f"{100 * math.sqrt(area / (uv_coverage(lit.data) * size * size)):.1f} cm a texel on average")
        asked = [k for k, tag in enumerate(tags) if only is None or tag in only.split(",")]
        steps = Steps(bake_dir, [pairs[k] for k in asked], [tags[k] for k in asked])
        for k, ((lit, _), tag) in enumerate(zip(pairs, tags)):  # before any baking, so that a refusal costs no time
            if k not in asked:
                kept_or_stop(lit.data, bake_dir / f"light_{tag}.shape", tag)
                log("kept the last bake of", st.key, tag)
        for k in asked:
            (lit, _), tag = pairs[k], tags[k]
            if steps.skips(tag):
                continue
            bake_lighting(lit, bake_dir / f"light_{tag}.jpg", size, samples, gain=gain / emit, light_only=light_only, blur=blur)
            (bake_dir / f"light_{tag}.shape").write_text(shape_note(lit.data))
            log("baked", st.key, tag)
            steps.baked(tag)
    out = []
    for i, ((lit, crisp), tag) in enumerate(zip(pairs, tags)):
        if bake:
            lit_materials(lit, image(bake_dir / f"light_{tag}.jpg"), tag, emit, light_only=light_only)
        if crisp is not None and len(crisp.data.polygons):
            drop_unused_slots(crisp)
            crisp.data.uv_layers.new(name="lightmap")
            crisp.visible_diffuse = crisp.visible_glossy = True
            lit = join([lit, crisp], lit.name)
        lit.name = f"station_{st.key}_{tag}"
        if merge:
            log(f"{tag}: {merge_plain_materials(lit)} plain materials folded")
        lit["s0"], lit["s1"] = float(bounds[i]), float(bounds[i + 1])
        out.append(lit)
    lamps = bpy.data.collections.get(st.title + " / bake lights")
    if bake and lamps is not None:
        lamps.hide_render = lamps.hide_viewport = True
    return out
