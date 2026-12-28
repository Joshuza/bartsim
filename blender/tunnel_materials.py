"""Tunnel materials and the baked kit textures.

source_material is the procedural surface (paint or concrete, grime, blotches, water streaks,
dirt splashed up from the trackbed and soot under the crown) a straight tile of each kit is
baked from in Cycles. bake_kit bakes the tile's normal, occlusion, roughness and the light its
fixtures throw once, and its base colour once per variant: VARIANTS versions of the same lining
with the dirt in different places, which build_piece picks between light by light so long
stretches do not repeat. A SKIN_VARIANTS lining reads its kit's bake (bake_key), unless VARIANT_SERVICES gives it
services of its own: then its kit's tile is baked again with those ("box@litbox" for the Peninsula boxes,
written as box_litbox_*). The fixtures' light is kept as a float array (<kit>_<part>_light.npy), so
the emissive map, base colour x that light (the sim needs no real-time lights in the tunnel),
can be re-toned without baking again: kit_textures scales it so the typical lining texel sits at
EMIT_MEDIAN and stretches it by LIGHT_CONTRAST (--retone after changing either).
kit_textures caches the bakes in data/tunnel_kit/tex/ (kit.json) and writes the toned copies.
sim_material is the exported glTF material, tinted is a copy with a colour multiplied into its
base colour and baked light (the per-section film colour, glTF baseColorFactor and emissiveFactor).

Imported by build_tunnels.py. Writes data/tunnel_kit/tex/.
"""
import json
import math
from pathlib import Path

import bpy
import numpy as np

from tunnel_common import (
    AO_FLOOR, AO_FLOOR_EMIT, ARGS, BRACKET_EVERY, EMIT_MEDIAN, FIN_H, FIN_W, FLOOR, LIGHT_PHASE, RING,
    BORE_LEFT, BORE_R, BORE_UP, LAMP_GAIN, LAMPS_PER_TILE, SURFACE_DEG, SURFACE_EYE, SKIN_VARIANTS, VARIANT_SERVICES, SURFACE_GAIN, TEX_DIR, TEX_H, TEX_W, TILE, TILE_RINGS, OCCLUSION_GAMMA,
    ROOT, VARIANTS, Track, WALK_TOP, log,
)
from even_joints import HAS_JOINTS, even_joints
import tunnel_geometry as tg  # skin_profile is looked up when used: the tube build swaps in its own
from tunnel_geometry import Kit, arrayed, discard, grid_positions, sweep
from tunnel_parts import bolts_part


def principled(mat: bpy.types.Material) -> bpy.types.ShaderNode:
    if mat.node_tree is None or not mat.node_tree.nodes:
        mat.use_nodes = True
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


# ------------------------------------------------------------ materials

def flat_material(name: str, colour: tuple, rough: float, emit: tuple | None = None, strength: float = 0.0) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    b = principled(mat)
    b.inputs["Base Color"].default_value = (*colour, 1)
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    return mat


# BART's SF tunnel lights were fluorescent T-12 tubes until an LED upgrade (BART work plan 6M8122B13,
# "Tunnel Lighting Upgrade", 2018, https://www.bart.gov/sites/default/files/docs/6M8122B13%20-%20Tunnel%20Lighting%20Upgrade%20%28180614%29.pdf).
# Cool-white fluorescent; the film reads it warmer, but that is its grade, which the sim applies on top.
LAMP = (1.0, 0.95, 0.86)
# What the fixtures light on the things that are not baked (conduits, hangers, cabinets): the
# lining's typical baked light, so they sit in the tunnel's light instead of glowing or going black.
AMBIENT_EMIT = tuple(EMIT_MEDIAN * c for c in (1.25, 1.2, 1.05))
LIT = EMIT_MEDIAN / 0.40  # the lit surfaces' strengths below were set when EMIT_MEDIAN was 0.40
# The light sources themselves stay near white in the sim at MODELS.emissiveScale.tunnel (sim/src/config.js).
SOURCE = 12.0
# [CABCAM] The blue-light cabinets' tubes: a pale steel blue, far from clipping, with no light to be
# seen on the wall round them (2025 ride yYVpPqd66FA, data/cabcam/red f0484 and f0500: sRGB (114, 143,
# 157) to (138, 172, 210) where the wall beside reads (72, 72, 57) to (62, 62, 43), so about 5 to 8 times
# the wall's light). At SOURCE x 0.6 they washed to white with a halo.
BLUE = ((0.30, 0.56, 1.0), 1.0)


def base_materials(kit: Kit) -> None:
    kit.materials["housing"] = flat_material("tunnel_housing", (0.12, 0.12, 0.13), 0.6, AMBIENT_EMIT, 0.05)
    kit.materials["lamp"] = flat_material("tunnel_lamp", (1, 1, 1), 0.4, LAMP, SOURCE)
    kit.materials["blue"] = flat_material("tunnel_blue_light", (0.5, 0.7, 1.0), 0.4, *BLUE)
    # The blue light station's globe: BFS 26 50 00, 2.06 B asks 750 lumens seen from 250 ft, and the film
    # (8:50) shows it deep blue, sRGB about (28, 43, 161); a pale base or a strong glow read lavender. The cabinets' "blue" stays.
    kit.materials["red"] = flat_material("tunnel_red_signal", (0.8, 0.1, 0.05), 0.4, (1.0, 0.08, 0.03), SOURCE * 0.8)
    kit.materials["bracket"] = flat_material("tunnel_bracket", (0.75, 0.75, 0.72), 0.5, (0.9, 0.88, 0.8), 0.25 * LIT)
    kit.materials["services"] = flat_material("tunnel_services", (0.30, 0.30, 0.31), 0.6, AMBIENT_EMIT, 0.2)
    # [FILM] The conduits and railing where a row of fittings lights the whole wall (tunnel_common.LAMPS_PER_TILE): the
    # film shows them grey against the pale walls (3:30 to 3:40), where tunnel_services read as black stripes.
    # Strength ASSUMED, set by eye on cab views to about half the wall's light.
    kit.materials["services_lit"] = flat_material("tunnel_services_lit", (0.10, 0.10, 0.10), 0.6, (0.9, 0.88, 0.85), 0.022)  # [FILM] the pipe on the left wall is near black
    # [FILM] the amber globe over a cross passage door (BART Facilities Standards 26 50 00, 2.06 D)
    kit.materials["steel_dark"] = flat_material("tunnel_dark_steel", (0.10, 0.10, 0.10), 0.5, AMBIENT_EMIT, 0.08)
    kit.materials["sign_yellow"] = flat_material("tunnel_sign_yellow", (0.85, 0.65, 0.05), 0.5, (0.9, 0.7, 0.1), 0.12 * LIT)
    # red and white clearance stripes at 45 degrees, 12.5 cm each, two pairs to the half-metre texture
    y, x = np.mgrid[0:128, 0:128] / 128
    red = ((x + y) * 2 % 1.0) < 0.5
    stripes = np.where(red[..., None], (0.62, 0.05, 0.04), (0.85, 0.85, 0.82))
    kit.materials["stripes"] = image_material("tunnel_clearance_stripes", stripes, 0.12 * LIT)
    kit.materials["pier_lining"] = flat_material("placeholder_pier", (0.6, 0.6, 0.6), 0.8)  # build_piece swaps in the tinted box lining


def image_material(name: str, rgb: np.ndarray, emit: float) -> bpy.types.Material:
    """A material from a small generated picture (rows top down), lit faintly like the services."""
    path = TEX_DIR / f"{name}.png"
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    h, w, _ = rgb.shape
    img = bpy.data.images.new(name, w, h, alpha=False)
    img.pixels.foreach_set(np.concatenate([rgb[::-1], np.ones((h, w, 1))], axis=2).astype(np.float32).ravel())
    img.filepath_raw, img.file_format = str(path), "PNG"
    img.save()
    mat = bpy.data.materials.new(name)
    b = principled(mat)
    tex = node(mat.node_tree, "ShaderNodeTexImage")
    tex.image = img
    mat.node_tree.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    mat.node_tree.links.new(tex.outputs["Color"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = emit
    b.inputs["Roughness"].default_value = 0.6
    return mat


def node(tree: bpy.types.NodeTree, kind: str, **props: object) -> bpy.types.Node:
    n = tree.nodes.new(kind)
    for k, v in props.items():
        setattr(n, k, v)
    return n


def math_node(tree: bpy.types.NodeTree, op: str, a: object, b: object = None) -> bpy.types.NodeSocket:
    n = node(tree, "ShaderNodeMath", operation=op)
    for sock, val in zip(n.inputs, (a, b)):
        if isinstance(val, bpy.types.NodeSocket):
            tree.links.new(val, sock)
        elif val is not None:
            sock.default_value = val
    return n.outputs[0]


def mix_colour(tree: bpy.types.NodeTree, fac: object, a: object, b: object, blend: str = "MIX") -> bpy.types.NodeSocket:
    n = node(tree, "ShaderNodeMix", data_type="RGBA", blend_type=blend)
    for sock, val in ((n.inputs[0], fac), (n.inputs[6], a), (n.inputs[7], b)):
        if isinstance(val, bpy.types.NodeSocket):
            tree.links.new(val, sock)
        else:
            sock.default_value = (*val, 1) if isinstance(val, tuple) else val
    return n.outputs[2]


# Per variant: how much grime, blotches and streaks (fractions of the full mix). Variant 0 is
# the average lining; 1 is dirtier and blotchier, 2 cleaner with more water streaks.
VARIANT_DIRT = ((0.40, 0.35, 0.75), (0.55, 0.55, 0.60), (0.30, 0.25, 0.95))


def source_material(name: str, kind: str, variant: int = 0) -> bpy.types.Material:
    """The procedural surface a kit tile is baked from: paint or concrete with grime, blotches,
    water streaks, dirt splashed up from the trackbed and soot under the crown. Every pattern
    repeats exactly once per tile along the tunnel (4D noise on a circle of circumference TILE),
    so the baked texture tiles; `variant` moves the dirt (VARIANT_DIRT). Colours [LOOK] are kept
    near neutral grey: each section's hue comes from the film (tunnel_common.FILM_TINT)."""
    mat = bpy.data.materials.new(name)
    bsdf = principled(mat)
    t = mat.node_tree
    pos = node(t, "ShaderNodeSeparateXYZ")
    t.links.new(node(t, "ShaderNodeNewGeometry").outputs["Position"], pos.inputs[0])
    x, y, z = pos.outputs
    angle = math_node(t, "MULTIPLY", y, 2 * math.pi / TILE)
    radius = TILE / (2 * math.pi)
    shift = 13.7 * variant  # a variant is the same noise read elsewhere

    def noise(scale: float, along: float = 1.0, seed: float = 0.0, detail: float = 4.0) -> bpy.types.NodeSocket:
        """Noise over (across, up, along-as-a-circle); `along` > 1 squeezes it into streaks
        that run around the lining, the way water does."""
        vec = node(t, "ShaderNodeCombineXYZ")
        t.links.new(math_node(t, "ADD", x, seed + shift), vec.inputs[0])
        t.links.new(z, vec.inputs[1])
        t.links.new(math_node(t, "MULTIPLY", math_node(t, "COSINE", angle), radius * along), vec.inputs[2])
        n = node(t, "ShaderNodeTexNoise", noise_dimensions="4D")
        t.links.new(vec.outputs[0], n.inputs["Vector"])
        t.links.new(math_node(t, "MULTIPLY", math_node(t, "SINE", angle), radius * along), n.inputs["W"])
        n.inputs["Scale"].default_value, n.inputs["Detail"].default_value = scale, detail
        return n.outputs[0]

    def ramp(value: bpy.types.NodeSocket, lo: float, hi: float) -> bpy.types.NodeSocket:
        n = node(t, "ShaderNodeMapRange")
        t.links.new(value, n.inputs[0])
        n.inputs[1].default_value, n.inputs[2].default_value = lo, hi
        return n.outputs[0]

    grime, blotches, streaks = VARIANT_DIRT[variant]
    steel = kind in ("steel", "fins")
    paint = mix_colour(t, noise(0.5), (0.40, 0.40, 0.40), (0.56, 0.56, 0.55)) if steel else None
    concrete = mix_colour(t, noise(0.7, seed=3.0), (0.42, 0.41, 0.39), (0.60, 0.59, 0.56))
    if kind == "steel":  # the walkway and the invert are concrete; the lining above is steel
        colour = mix_colour(t, math_node(t, "LESS_THAN", z, WALK_TOP + 0.02), paint, concrete)
    else:
        colour = paint if steel else concrete
    fine = noise(9.0, seed=7.0, detail=6.0)
    colour = mix_colour(t, math_node(t, "MULTIPLY", ramp(fine, 0.40, 0.95), grime), colour, (0.16, 0.15, 0.14))
    blotch = ramp(noise(2.2, seed=5.0, detail=3.0), 0.48, 0.78)
    colour = mix_colour(t, math_node(t, "MULTIPLY", blotch, blotches), colour, (0.20, 0.19, 0.18))
    streak = ramp(noise(0.35, along=9.0, seed=11.0, detail=2.0), 0.58, 0.72)
    colour = mix_colour(t, math_node(t, "MULTIPLY", streak, streaks), colour, (0.22, 0.14, 0.09) if steel else (0.15, 0.14, 0.12))
    # [LOOK] the bottom metre is dark with brake dust and splash, and the crown is sooty
    splash = math_node(t, "MULTIPLY", ramp(z, FLOOR + 1.1, FLOOR + 0.1), ramp(noise(1.5, seed=17.0), 0.2, 0.7))
    colour = mix_colour(t, math_node(t, "MULTIPLY", splash, 0.7), colour, (0.12, 0.11, 0.10))
    soot = math_node(t, "MULTIPLY", ramp(z, 3.4, 4.4), ramp(noise(0.9, along=3.0, seed=23.0), 0.3, 0.8))
    colour = mix_colour(t, math_node(t, "MULTIPLY", soot, 0.5), colour, (0.13, 0.13, 0.13))
    if not steel:  # a construction joint every half tile, and the form-board lines between
        joint = math_node(t, "LESS_THAN", math_node(t, "ABSOLUTE", math_node(t, "SUBTRACT", math_node(t, "FRACT", math_node(t, "MULTIPLY", y, 2 / TILE)), 0.5)), 0.006 * 2 / TILE)
        colour = mix_colour(t, joint, colour, (0.10, 0.10, 0.10))
    t.links.new(colour, bsdf.inputs["Base Color"])
    t.links.new(math_node(t, "ADD", math_node(t, "MULTIPLY", fine, 0.35), 0.5), bsdf.inputs["Roughness"])
    bump = node(t, "ShaderNodeBump")
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = 0.6, 0.012
    height = math_node(t, "ADD", fine, math_node(t, "MULTIPLY", noise(2.5, seed=5.0), 0.6))
    if not steel:
        height = math_node(t, "SUBTRACT", height, math_node(t, "MULTIPLY", joint, 2.0))
    t.links.new(height, bump.inputs["Height"])
    t.links.new(bump.outputs[0], bsdf.inputs["Normal"])
    return mat


def gltf_occlusion_group() -> bpy.types.NodeTree:
    """The node group Blender's glTF exporter reads the occlusion texture from."""
    name = "glTF Material Output"
    group = bpy.data.node_groups.get(name)
    if group is None:
        group = bpy.data.node_groups.new(name, "ShaderNodeTree")
        group.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
        group.nodes.new("NodeGroupInput")
    return group


def sim_material(name: str, base: Path, normal: Path, orm: Path, emit: Path, double_sided: bool = False) -> bpy.types.Material:
    """The exported material: baked base colour (with the occlusion multiplied in, so pockets and
    joints read dark under the headlight too), normal, occlusion/roughness and baked light."""
    mat = bpy.data.materials.new(name)
    bsdf = principled(mat)
    t = mat.node_tree

    def image(path: Path, colour: bool) -> bpy.types.Node:
        n = node(t, "ShaderNodeTexImage")
        n.image = bpy.data.images.load(str(path), check_existing=True)
        n.image.colorspace_settings.name = "sRGB" if colour else "Non-Color"
        return n

    t.links.new(image(base, True).outputs["Color"], bsdf.inputs["Base Color"])
    normal_map = node(t, "ShaderNodeNormalMap")
    t.links.new(image(normal, False).outputs["Color"], normal_map.inputs["Color"])
    t.links.new(normal_map.outputs[0], bsdf.inputs["Normal"])
    split = node(t, "ShaderNodeSeparateColor")
    t.links.new(image(orm, False).outputs["Color"], split.inputs[0])
    t.links.new(split.outputs[1], bsdf.inputs["Roughness"])
    occ = node(t, "ShaderNodeGroup")
    occ.node_tree = gltf_occlusion_group()
    t.links.new(split.outputs[0], occ.inputs["Occlusion"])
    t.links.new(image(emit, True).outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 1.0
    bsdf.inputs["Metallic"].default_value = 0.0
    mat.use_backface_culling = not double_sided
    return mat


HEADWALL_TILE_M = 8.0  # ASSUMED: the size of one copy of the concrete picture on a headwall


def headwall_material(name: str = "tunnel_headwall", picture: str = "wall_concrete.jpg") -> bpy.types.Material:
    """The face of a tunnel mouth, which stands in daylight: the cut walls' cast concrete, with no baked
    light. It used to share the lining's material, and every mouth showed as a black slab in full
    sun. The sim gives a material of this name the whole sun and sky (sim/src/models.js DAYLIT), so any
    other name must start with tunnel_headwall too."""
    assert name.startswith("tunnel_headwall"), name
    mat = bpy.data.materials.new(name)
    bsdf = principled(mat)
    image = node(mat.node_tree, "ShaderNodeTexImage")
    image.image = bpy.data.images.load(str(ROOT / "data" / "open_air" / "tex" / picture), check_existing=True)
    mat.node_tree.links.new(image.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.9
    mat.use_backface_culling = False
    return mat


def base_tint(tint: tuple[float, float, float]) -> tuple[float, float, float]:
    """The tint for base colour: the section tint warmed by the lamp's colour, at the same luma.
    The baked light already carries LAMP, so the emission (the cab view) is film coloured, but
    under a white light, such as the outside view's fill or the headlight, the bare tint read
    slate blue (in scene light the fill-lit part of the lining had b/g 1.2 to 1.44
    where the emission alone has 0.86 to 0.99). Warming the albedo by LAMP lets those lights
    show the colour the cab view shows."""
    warm = [c * w for c, w in zip(tint, LAMP)]
    scale = (0.2126 * tint[0] + 0.7152 * tint[1] + 0.0722 * tint[2]) / (0.2126 * warm[0] + 0.7152 * warm[1] + 0.0722 * warm[2])
    return tuple(min(1.0, c * scale) for c in warm)


def tinted(kit: Kit, mat: bpy.types.Material, tint: tuple[float, float, float]) -> bpy.types.Material:
    """A copy of a baked material with `tint` multiplied into its base colour and baked light
    (exported as baseColorFactor and emissiveFactor), cached per material and tint."""
    key = f"{mat.name}*{tint[0]:.3f},{tint[1]:.3f},{tint[2]:.3f}"
    if key in kit.materials:
        return kit.materials[key]
    copy = mat.copy()
    copy.name = f"{mat.name}_tint{len([k for k in kit.materials if k.startswith(mat.name + '*')])}"
    t = copy.node_tree
    bsdf = principled(copy)
    for socket, factor in (("Base Color", base_tint(tint)), ("Emission Color", tint)):
        source = bsdf.inputs[socket].links[0].from_socket
        t.links.new(mix_colour(t, 1.0, source, factor, blend="MULTIPLY"), bsdf.inputs[socket])
    kit.materials[key] = copy
    return copy


# ------------------------------------------------------------ baking the tiles

def srgb(lin: np.ndarray) -> np.ndarray:
    lin = np.clip(lin, 0, 1)
    return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)


def linear(enc: np.ndarray) -> np.ndarray:
    return np.where(enc <= 0.04045, enc / 12.92, ((enc + 0.055) / 1.055) ** 2.4)


def save_image(rgb: np.ndarray, path: Path) -> None:
    if HAS_JOINTS.match(path.stem):  # a joint is narrower than a pixel and came out as a row of dots
        rgb = even_joints(rgb)
    h, w, _ = rgb.shape
    img = bpy.data.images.new("save", w, h, alpha=False)
    img.pixels.foreach_set(np.concatenate([np.clip(rgb, 0, 1), np.ones((h, w, 1))], axis=2).astype(np.float32).ravel())
    img.filepath_raw, img.file_format = str(path), "JPEG"
    bpy.context.scene.render.image_settings.quality = 92
    img.save()
    bpy.data.images.remove(img)


def pixels(path: Path) -> np.ndarray:
    img = bpy.data.images.load(str(path))
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(h, w, 4)[..., :3]


GEOMETRY_PASSES = (("normal", "NORMAL", None, 2, False), ("rough", "ROUGHNESS", None, 2, False),
                   ("occlusion", "AO", None, 48, False), ("light", "DIFFUSE", {"DIRECT", "INDIRECT"}, 0, True))
BASE_PASS = ("base", "DIFFUSE", {"COLOR"}, 2, False)
# [CABCAM] The real tunnel is pools of light at the fixtures and near black between them: in the
# 2025 BART Cab Cam ride toward Antioch (2KqdAlQvj1A) the San Francisco tunnel legs have a display
# luma median of 0.07 and a brightest tenth at 0.21, with 60 % of the view under 0.1 (measured
# on the centre of the frame). The bake fills in between the fixtures more than that
# (three diffuse bounces off a uniformly pale lining), so the baked light is stretched about its
# median by this power. BART calls the old fluorescent tunnel lights inadequate and plans "ten
# times the light" with LED fixtures, most of which were not yet in the San Francisco tunnel in
# 2024 (NBC Bay Area, 2024-05-10, https://www.nbcbayarea.com/news/local/bart-tunnel-lights/3534894/).
LIGHT_CONTRAST = 2.2
# [FILM] The most a kit's lining gives off right at its lamps (the soft shoulder's top, linear). The box's
# wall lamp stands 1.3 m under the ceiling, and its pool there came out near 1: a flat pale sheet over the
# cab (s 9990), and a pulse at each lamp in the Peninsula boxes. The film has the
# ceiling darker than the walls there, with a small pool at each fitting (frames 45906 to 45980).
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)
POOL_TOP = {"box": 0.30, "wide": 0.30}
# [FILM] A plain box's ceiling is stretched less than LIGHT_CONTRAST and keeps this share of its light: stretched like the walls, the
# pool over each lamp was a white sheet in the box before 24th St, where the Cab Cam has the ceiling darker than the wall
# beside it. By eye. The SKIN_VARIANTS boxes (the Peninsula, Berkeley) keep theirs: the film has those brightly lit.
CEILING_CONTRAST, CEILING_LIGHT = 1.0, 0.6


def bake_target(target: bpy.types.Object, w: int, h: int, passes: tuple, light_samples: int) -> dict[str, np.ndarray]:
    """Cycles bakes of one object into arrays [h, w, 3]: base (sRGB-encoded), normal,
    occlusion, rough, and light (linear diffuse irradiance from the fixtures)."""
    scene = bpy.context.scene
    for o in scene.objects:
        o.select_set(o is target)
    bpy.context.view_layer.objects.active = target
    tree = target.data.materials[0].node_tree
    slot = node(tree, "ShaderNodeTexImage")
    tree.nodes.active = slot
    out = {}
    for key, kind, filt, samples, is_float in passes:
        img = bpy.data.images.new(f"bake_{key}", w, h, alpha=False, float_buffer=is_float)
        img.colorspace_settings.name = "sRGB" if key == "base" else "Non-Color"
        slot.image = img
        scene.cycles.samples = samples or light_samples
        kw = {"pass_filter": filt} if filt else {}
        bpy.ops.object.bake(type=kind, margin=2, use_clear=True, **kw)
        px = np.empty(w * h * 4, np.float32)
        img.pixels.foreach_get(px)
        out[key] = px.reshape(h, w, 4)[..., :3].copy()
        bpy.data.images.remove(img)
        log(f"  baked {target.name} {key}")
    tree.nodes.remove(slot)
    return out


def soften(a: np.ndarray, r: int) -> np.ndarray:
    """Box blur that wraps along the tunnel (axis 1) and clamps around the section."""
    a = np.pad(a, ((r, r), (0, 0), (0, 0)), mode="edge")
    a = np.concatenate([a[:, -r:], a, a[:, :r]], axis=1)
    c = np.cumsum(np.pad(a, ((1, 0), (0, 0), (0, 0))), axis=0)
    a = (c[2 * r + 1:] - c[:-2 * r - 1]) / (2 * r + 1)
    c = np.cumsum(np.pad(a, ((0, 0), (1, 0), (0, 0))), axis=1)
    return (c[:, 2 * r + 1:] - c[:, :-2 * r - 1]) / (2 * r + 1)


def emission(base: np.ndarray, light: np.ndarray, exposure: float, top: float = 1.0) -> np.ndarray:
    """What the fixtures light: irradiance x base colour, with a soft shoulder toward `top` so the
    lining right at a fixture does not clip while the walls stay readable (sRGB-encoded). Under a
    low top the shoulder works on the brightness and keeps the colour: taken channel by channel it
    brought all three to the same top, and the box's warm pools came out lavender."""
    lit = linear(base) * light * exposure
    if top >= 1.0:
        return srgb(top * (1 - np.exp(-lit / top)))
    bright = np.maximum(lit @ LUMA, 1e-9)[..., None]
    return srgb(lit * top * (1 - np.exp(-bright / top)) / bright)


def write_maps(prefix: str, geo: dict[str, np.ndarray], bases: list[np.ndarray], blur: int) -> dict:
    """The files of one baked target: shared normal, occlusion/roughness and the fixtures' light
    (float, softened), and a base colour per variant. kit_textures tones the emissive maps."""
    files = {"normal": TEX_DIR / f"{prefix}_normal.jpg", "orm": TEX_DIR / f"{prefix}_orm.jpg",
             "light": TEX_DIR / f"{prefix}_light.npy", "base": [],
             "emit": [TEX_DIR / f"{prefix}_v{v}_emit.jpg" for v in range(len(bases))]}
    save_image(geo["normal"], files["normal"])
    save_image(np.stack([geo["occlusion"][..., 0], geo["rough"][..., 0], np.zeros_like(geo["rough"][..., 0])], axis=2), files["orm"])
    np.save(files["light"], (soften(geo["light"], blur) if blur else geo["light"]).astype(np.float16))
    for v, base in enumerate(bases):
        files["base"].append(TEX_DIR / f"{prefix}_v{v}_base.jpg")
        save_image(base, files["base"][-1])
    return files


def surface_gain(points: np.ndarray) -> np.ndarray:
    """SURFACE_GAIN at section points (left, up), by the angle the cab sees each at: log gains
    eased linearly between the sector centres, around the full circle."""
    deg = np.degrees(np.arctan2(points[:, 1] - SURFACE_EYE[1], SURFACE_EYE[0] - points[:, 0])) % 360
    order = sorted(SURFACE_DEG, key=SURFACE_DEG.get)
    at = np.array([SURFACE_DEG[k] for k in order])
    g = np.log([SURFACE_GAIN[k] for k in order])
    return np.exp(np.interp(deg, np.r_[at[-1] - 360, at, at[0] + 360], np.r_[g[-1], g, g[0]]))


def lamp_gain(kind: str, part: str, shape: tuple) -> np.ndarray:
    """LAMP_GAIN times surface_gain for every texel of a baked map, as an array that broadcasts
    against it: the skin's rows run along skin_profile, the fin atlas's columns around the ring
    from the bottom seam (tunnel_parts.fin_part)."""
    if part == "fins":
        phi = (np.arange(shape[1]) + 0.5) / shape[1] * 2 * math.pi - math.pi  # 0 at the crown, + to the left
        pts = np.column_stack([BORE_LEFT + BORE_R * np.sin(phi), BORE_UP + BORE_R * np.cos(phi)])
        return LAMP_GAIN.get(kind, 1.0) * surface_gain(pts)[None, :, None]
    prof = tg.skin_profile(kind)
    cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(prof, axis=0), axis=1))])
    v = (np.arange(shape[0]) + 0.5) / shape[0] * cum[-1]
    pts = np.column_stack([np.interp(v, cum, prof[:, 0]), np.interp(v, cum, prof[:, 1])])
    return LAMP_GAIN.get(kind, 1.0) * surface_gain(pts)[:, None, None]


def on_ceiling(kind: str, part: str, rows: int) -> np.ndarray:
    """Which rows of a baked map are a boxed lining's ceiling, as an array that broadcasts against it."""
    if part != "skin" or kind not in POOL_TOP:
        return np.zeros((rows, 1, 1), bool)
    prof = tg.skin_profile(kind)
    along = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(prof, axis=0), axis=1))])
    up = np.interp((np.arange(rows) + 0.5) / rows * along[-1], along, prof[:, 1])
    return (up > prof[:, 1].max() - 0.02)[:, None, None]


def tone_emission(files: dict, exposure: float, kind: str, part: str, scale: object = 1.0, lamps: int = 1,
                  soft_ceiling: bool = False) -> None:
    """The emissive map per variant from the stored light: stretched about its median by
    LIGHT_CONTRAST, scaled by the fitted lamp_gain (and `scale`, a factor or one per channel, for a
    SKIN_VARIANTS lining), times the base colour, at the kit's exposure. With `lamps` above one the
    light is that of so many fittings spread evenly over the tile (LAMPS_PER_TILE): the tile's own
    light shifted along the tunnel (axis 1) and summed."""
    light = np.load(files["light"]).astype(np.float32)
    light = sum(np.roll(light, round(k * light.shape[1] / lamps), axis=1) for k in range(lamps))
    middle = max(float(np.median(light)), 1e-6)
    if soft_ceiling:  # one factor for the three colours, so the ceiling keeps the lamps' hue
        bright = light.mean(2, keepdims=True) / middle
        scale = scale * np.where(on_ceiling(kind, part, light.shape[0]), CEILING_LIGHT * bright ** (CEILING_CONTRAST - LIGHT_CONTRAST), 1.0)
    light = middle * (light / middle) ** LIGHT_CONTRAST * lamp_gain(kind, part, light.shape) * np.asarray(scale, np.float32)
    for base, emit in zip(files["base"], files["emit"]):
        save_image(emission(pixels(base), light, exposure, POOL_TOP.get(kind, 1.0)), emit)


def kit_exposure(files: dict) -> float:
    """One exposure per kit, set on the lining: its typical texel comes out at EMIT_MEDIAN."""
    light = np.load(files["light"]).astype(np.float32).mean(2)
    return EMIT_MEDIAN / max(float(np.median(light * linear(pixels(files["base"][0])).mean(2))), 1e-6)


# Bump by hand when anything that shapes a baked tile changes (profiles, services, parts in the
# bake, source materials, bake settings, VARIANTS); --rebake forces a bake regardless.
BAKE_VERSION = "light-1"


def bake_key(kind: str) -> str:
    """The bake a lining reads: its own, its kit's for a SKIN_VARIANTS name, or "kit@services" for a variant listed
    in VARIANT_SERVICES (its kit's tile with those services)."""
    if kind not in SKIN_VARIANTS:
        return kind
    own = SKIN_VARIANTS[kind][0]
    return f"{own}@{VARIANT_SERVICES[kind]}" if kind in VARIANT_SERVICES else own


def kit_signature(kind: str) -> str:
    return f"{BAKE_VERSION}-{kind}-{VARIANTS}"


def bake_kit(kit: Kit, kind: str) -> dict[str, dict]:
    """Bake one kit's tile: five tiles of straight tunnel, the middle one is the target, the
    others give it neighbours to be shaded and lit by. Returns {"skin": files, "fins": files}
    as write_maps lists them; the steel fins have one variant."""
    key, (kind, _, services) = kind, kind.partition("@")  # "box@litbox": the box tile with litbox services
    log(f"baking the {key} tile")
    track = Track.straight(5 * TILE)
    a, b = 2 * TILE, 3 * TILE
    src = source_material(f"source_{kind}", kind)
    made = [sweep(kit, track, "ctx0", f"skin_{kind}", np.array([0.0, a]), src, True),
            sweep(kit, track, "ctx1", f"skin_{kind}", np.array([b, 5 * TILE]), src, True),
            sweep(kit, track, "services", f"services_{services or kind}", np.array([0.0, 5 * TILE]), kit.materials["services"], False)]
    skin = sweep(kit, track, "target_skin", f"skin_{kind}", np.array([a, b]), src, True, u0=a / TILE)
    pre = kind if kind in ("box", "wide") else "bore"
    first, count = grid_positions(0.0, 5 * TILE, TILE, LIGHT_PHASE)
    made.append(arrayed(kit, track, "lights", kit.parts[f"{pre}_light"], first, TILE, count, 0.0, 5 * TILE))
    if pre == "bore":
        first, count = grid_positions(0.0, 5 * TILE, BRACKET_EVERY, RING / 2)
        made.append(arrayed(kit, track, "brackets", kit.parts["bore_bracket"], first, BRACKET_EVERY, count, 0.0, 5 * TILE))
    targets = {"skin": (skin, TEX_W, TEX_H)}
    if kind == "steel":
        fin = kit.parts["fin"].copy()
        fin.materials.clear()
        fin.materials.append(source_material("source_fins", "fins"))
        bolts = bolts_part(kit)
        bolts.materials.append(kit.materials["housing"])
        for part in (fin, bolts):
            made.append(arrayed(kit, track, "ctx_rings0", part, 0.0, RING, 2 * TILE_RINGS, 0.0, a - 0.01))
            made.append(arrayed(kit, track, "ctx_rings1", part, b, RING, 2 * TILE_RINGS, b - 0.01, 5 * TILE))
        made.append(arrayed(kit, track, "bolts", bolts, a, RING, TILE_RINGS, a - 0.1, b - 0.01))
        targets["fins"] = (arrayed(kit, track, "target_fins", fin, a, RING, TILE_RINGS, a - 0.01, b - 0.01, v_step=1 / TILE_RINGS), FIN_W, FIN_H)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"  # a GPU bake of this scene peaked near 8 GB on this 24 GB Mac; on the CPU a two-kit bake peaked at 1.0 GB (measured with /usr/bin/time -l)
    scene.cycles.max_bounces, scene.cycles.diffuse_bounces = 3, 3
    scene.render.bake.use_selected_to_active = False
    if scene.world is None:  # occlusion looks 0.6 m around, or a closed tunnel would be all shadow
        scene.world = bpy.data.worlds.new("bake")
    scene.world.light_settings.distance = 0.6
    scene.world.color = (0, 0, 0)
    files = {}
    for name, (obj, w, h) in targets.items():
        geo = bake_target(obj, w, h, GEOMETRY_PASSES + (BASE_PASS,), 64 if name == "skin" else 40)
        bases = [geo.pop("base")]
        for v in range(1, VARIANTS if name == "skin" else 1):  # only the colour differs between variants
            obj.data.materials[0] = source_material(f"source_{kind}_v{v}", kind, v)
            bases.append(bake_target(obj, w, h, (BASE_PASS,), 2)["base"])
        files[name] = write_maps(f"{key.replace('@', '_')}_{name}", geo, bases, 4 if name == "skin" else 2)  # 2: the fin light bake is noisy
    discard(*made, *[o for o, _, _ in targets.values()])
    return files


def every_path(files: dict) -> list:
    """The file names in one cache entry, whether a key holds one or one per variant."""
    return [p for v in files.values() for p in (v if isinstance(v, list) else [v])]


def as_paths(files: dict) -> dict:
    return {k: [Path(p) for p in v] if isinstance(v, list) else Path(v) for k, v in files.items()}


def kit_textures(kit: Kit, kinds: list[str]) -> dict[str, dict[str, dict]]:
    """Baked texture files per kit, from the cache when the kit has not changed, plus the toned
    maps the sim uses: "emit" (the fixtures' light, tone_emission), "baseao" and "emitao" (darkened
    by the baked occlusion) and "emitflat" (the dark middle between two fixtures, for stretches
    with none), per variant. A SKIN_VARIANTS name gets its kit's bake with emit maps of its own,
    re-toned on every build (a few seconds) so a changed gain or hue always lands."""
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    stamp = TEX_DIR / "kit.json"
    cache = json.loads(stamp.read_text()) if stamp.exists() and "--rebake" not in ARGS else {}
    baked = {}
    for kind in sorted({bake_key(k) for k in kinds}):
        hit, sig = cache.get(kind), kit_signature(kind)
        if hit and hit["signature"] == sig and all(Path(p).exists() for f in hit["files"].values()
                                                      for p in every_path({k: v for k, v in f.items() if k != "emit"})):  # emit: re-toned below
            baked[kind] = {part: as_paths(f) for part, f in hit["files"].items()}
            continue
        baked[kind] = bake_kit(kit, kind)
        cache[kind] = {"signature": sig, "files": {part: {k: [str(p) for p in v] if isinstance(v, list) else str(v) for k, v in f.items()}
                                                   for part, f in baked[kind].items()}}
        stamp.write_text(json.dumps(cache, indent=1))
    out = {}
    for kind in kinds:
        if kind not in SKIN_VARIANTS:
            out[kind] = baked[kind]
            continue
        out[kind] = {part: {**f, "emit": [TEX_DIR / f"{kind}_{part}_v{v}_emit.jpg" for v in range(len(f["base"]))]}
                     for part, f in baked[bake_key(kind)].items()}

    def stale(made: Path, *src: Path) -> bool:
        return "--retone" in ARGS or not made.exists() or any(made.stat().st_mtime < p.stat().st_mtime for p in src)

    for kind in kinds:
        own, gain, hue = SKIN_VARIANTS.get(kind, (kind, 1.0, (1.0, 1.0, 1.0)))
        exposure = kit_exposure(out[kind]["skin"])
        for part, files in out[kind].items():
            if own != kind or any(stale(e, files["light"], b) for e, b in zip(files["emit"], files["base"])):
                tone_emission(files, exposure, own, part, gain * np.array(hue), LAMPS_PER_TILE.get(kind, 1), own == kind)
        # Base colour and emission darkened by the baked occlusion, so the pockets and joints read
        # dark in the sim as they do in the film; not the flange faces, whose occlusion is just the
        # neighbouring rings and which the film shows as the bright part.
        for part, files in out[kind].items():
            gamma = OCCLUSION_GAMMA.get(f"{kind}_{part}", 1.0)
            occ = pixels(files["orm"])[..., :1] ** gamma if part != "fins" else 1.0
            for key, floor in (("base", AO_FLOOR), ("emit", AO_FLOOR_EMIT)):
                files[key + "ao"] = []
                for src in files[key]:
                    files[key + "ao"].append(made := src.with_name(src.stem + "ao.jpg"))
                    if stale(made, src, files["orm"]):
                        save_image(srgb(linear(pixels(src)) * (floor + (1 - floor) * occ)), made)
            if part == "skin":
                files["emitflat"] = []
                for src in files["emitao"]:
                    files["emitflat"].append(made := src.with_name(src.stem + "flat.jpg"))
                    if stale(made, src):
                        dark = np.percentile(linear(pixels(src)), 10, axis=1, keepdims=True)  # along the tunnel
                        save_image(srgb(np.repeat(dark, 8, axis=1)), made)
    return out


def skin_materials(kit: Kit, kind: str, tex: dict) -> list[bpy.types.Material]:
    """The lining materials of one kit: lit (pool on the fixture) for each variant, then
    between-lights for each variant; build_piece's material indices count in this order."""
    files = tex[kind]["skin"]
    lit = [sim_material(f"tunnel_{kind}_v{v}", files["baseao"][v], files["normal"], files["orm"], files["emitao"][v])
           for v in range(VARIANTS)]
    flat = [sim_material(f"tunnel_{kind}_v{v}_between_lights", files["baseao"][v], files["normal"], files["orm"], files["emitflat"][v])
            for v in range(VARIANTS)]
    return lit + flat
