"""Bake the building facades from procedural materials: lap siding, stucco, brick, corrugated metal
and cast concrete, with window and door patterns drawn by shader nodes, baked to atlases. No photo
or scan pixel ships: photos are for reference only. Many looks, so the houses of a street do not repeat.

Run headless, one Blender at a time:
  /Applications/Blender.app/Contents/MacOS/Blender --background --python blender/bake_facades.py

Writes data/above_ground/tex/facade_bakes.npz: each LOOKS entry's neutral atlas (linear RGB), which
pipeline/open_air_textures.py tints to every wall colour as facade_<look>_<colour>.jpg, in the houses'
atlas layout (blender/above_ground_facades.py): a FACADE_PX square, the top half one bay of an
upper storey and the bottom half the same bay at street level, BAY_M wide and STOREY_M tall. The
older names stay: siding, stucco (houses), metal, concrete (warehouses) and shop.

Measurements and sources:
  Lap siding: 6 in boards with a 4 to 5 in exposure (Western Red Cedar Lumber Association, siding
    patterns); 0.115 m here. The shadow line under each lap is the only strong mark.
  Brick: US modular brick, 7 5/8 by 2 1/4 in with 3/8 in joints, 8 by 2 2/3 in on centre (Brick
    Industry Association, Technical Note 10); running bond. Red brick colour ASSUMED (a common red,
    sRGB 140, 72, 52); its mortar a light grey.
  Corrugated sheet: 2.67 in pitch, 1/2 in deep (the common US profile).
  Windows: houses 3 by 5 ft openings, sills 30 to 36 in over the floor (typical residential
    framing; ASSUMED from the Red Line Cab Cam's house frames, yYVpPqd66FA, El Cerrito to Richmond);
    garage doors 9 by 7 ft (common single door). Frames white or dark bronze.
  Wall colours: the film's (open_air_textures.WALL_COLOURS), applied as a tint after the neutral bake.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
TEX = ROOT / "data" / "above_ground" / "tex"
BAKES = TEX / "facade_bakes.npz"
FACADE_PX, FACADE_ALBEDO = 512, 0.33  # as pipeline/open_air_textures.py (Blender's Python has no Pillow to import it)

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
BAY_M, STOREY_M = 6.5, 3.0  # the atlas's bay and storey (open_air_textures: "facade_<look>_<colour>.jpg": [6.5, 3.0])
GLASS, WHITE_FRAME, BRONZE_FRAME = (0.035, 0.040, 0.045), (0.75, 0.75, 0.72), (0.10, 0.085, 0.07)
BRICK, MORTAR = (0.26, 0.067, 0.034), (0.42, 0.41, 0.38)  # sRGB (140, 72, 52) and (173, 171, 165), linear

# Openings by pattern, in metres on the bay (x from its left edge, z from the storey's floor):
# (x0, z0, width, height, kind) with kind "window", "door" or "garage".
PATTERNS = {
    "house_a": {"upper": [(1.0, 0.85, 0.9, 1.5, "window"), (4.6, 0.85, 0.9, 1.5, "window")],
                "lower": [(0.8, 0.0, 0.95, 2.1, "door"), (3.4, 0.8, 1.8, 1.4, "window")]},
    "house_b": {"upper": [(2.05, 0.9, 2.4, 1.4, "window")],
                "lower": [(0.5, 0.0, 2.75, 2.15, "garage"), (4.6, 0.0, 0.95, 2.1, "door")]},
    "house_c": {"upper": [(0.9, 0.8, 0.75, 1.6, "window"), (2.87, 0.8, 0.75, 1.6, "window"), (4.85, 0.8, 0.75, 1.6, "window")],
                "lower": [(0.9, 0.8, 0.75, 1.6, "window"), (2.87, 0.0, 0.9, 2.1, "door"), (4.85, 0.8, 0.75, 1.6, "window")]},
    "apt_a": {"upper": [(0.8, 0.8, 1.2, 1.4, "window"), (4.5, 0.8, 1.2, 1.4, "window"), (2.6, 0.0, 1.3, 2.2, "window")],
              "lower": [(0.8, 0.8, 1.2, 1.4, "window"), (4.5, 0.8, 1.2, 1.4, "window"), (2.6, 0.0, 1.3, 2.2, "door")]},
    "apt_b": {"upper": [(0.75, 0.9, 5.0, 1.3, "window")], "lower": [(0.75, 0.9, 3.4, 1.3, "window"), (4.6, 0.0, 1.0, 2.2, "door")]},
    "shop": {"upper": [], "lower": [(0.5, 0.35, 3.5, 2.3, "window"), (4.2, 0.0, 0.95, 2.65, "door"), (5.3, 0.35, 0.95, 2.3, "window")]},
    "blank": {"upper": [], "lower": []},
}
# (wall, pattern, frame) by look; the first five keep the names the builders already use.
LOOKS = {"siding": ("siding", "house_a", WHITE_FRAME), "stucco": ("stucco", "house_b", WHITE_FRAME),
         "metal": ("metal", "blank", None), "concrete": ("concrete", "blank", None), "shop": ("stucco", "shop", BRONZE_FRAME),
         "siding_c": ("siding", "house_c", WHITE_FRAME), "stucco_a": ("stucco", "house_a", BRONZE_FRAME),
         "stucco_c": ("stucco", "house_c", WHITE_FRAME), "brick_a": ("brick", "house_a", WHITE_FRAME),
         "apt_stucco_a": ("stucco", "apt_a", BRONZE_FRAME), "apt_stucco_b": ("stucco", "apt_b", BRONZE_FRAME),
         "apt_siding_a": ("siding", "apt_a", WHITE_FRAME), "apt_brick_b": ("brick", "apt_b", BRONZE_FRAME)}


def log(*a: object) -> None:
    print("[facades]", *a, flush=True)


class Graph:
    """A material's node tree, with small helpers for maths on the bay's coordinates (metres)."""

    def __init__(self, mat: bpy.types.Material) -> None:
        self.nt = mat.node_tree
        self.nt.nodes.clear()
        coord = self.add("ShaderNodeTexCoord")
        sep = self.add("ShaderNodeSeparateXYZ")
        self.link(coord.outputs["Object"], sep.inputs[0])
        self.x, self.z = sep.outputs["X"], sep.outputs["Y"]  # the plane lies in its own XY; Y is up the wall

    def add(self, kind: str, **props):
        n = self.nt.nodes.new(kind)
        for k, v in props.items():
            setattr(n, k, v)
        return n

    def link(self, a, b) -> None:
        self.nt.links.new(a, b)

    def math(self, op: str, a, b=None):
        n = self.add("ShaderNodeMath", operation=op)
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                self.link(v, n.inputs[i])
        return n.outputs[0]

    def box(self, x0: float, x1: float, z0: float, z1: float):
        """1 inside the rectangle, 0 outside."""
        inside = [self.math("GREATER_THAN", self.x, x0), self.math("LESS_THAN", self.x, x1),
                  self.math("GREATER_THAN", self.z, z0), self.math("LESS_THAN", self.z, z1)]
        m = inside[0]
        for k in inside[1:]:
            m = self.math("MULTIPLY", m, k)
        return m

    def mix(self, fac, a, b):
        """a where fac is 0, b where 1 (colours: sockets or RGB tuples)."""
        n = self.add("ShaderNodeMix", data_type="RGBA")
        self.link(fac, n.inputs["Factor"])
        for sock, v in ((n.inputs[6], a), (n.inputs[7], b)):
            if isinstance(v, tuple):
                sock.default_value = (*v, 1.0)
            else:
                self.link(v, sock)
        return n.outputs[2]

    def scale(self, colour, f):
        n = self.add("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
        n.inputs["Factor"].default_value = 1.0
        self.link(colour, n.inputs[6]) if not isinstance(colour, tuple) else setattr(n.inputs[6], "default_value", (*colour, 1.0))
        rgb = self.add("ShaderNodeCombineColor")
        for k in range(3):
            self.link(f, rgb.inputs[k])
        self.link(rgb.outputs[0], n.inputs[7])
        return n.outputs[2]


def wall(g: Graph, kind: str):
    """The bare wall's colour (neutral grey for the tinted walls)."""
    grey = (FACADE_ALBEDO,) * 3
    noise = g.add("ShaderNodeTexNoise", noise_dimensions="2D")
    noise.inputs["Scale"].default_value = 3.0
    noise.inputs["Detail"].default_value = 8.0
    g.link(g.add("ShaderNodeTexCoord").outputs["Object"], noise.inputs["Vector"])
    grain = g.math("ADD", g.math("MULTIPLY", g.math("SUBTRACT", noise.outputs["Fac"], 0.5), 0.12), 1.0)  # +-6 %
    if kind == "siding":  # a shadow line under each lap, lighter just above it
        lap = g.math("FRACT", g.math("DIVIDE", g.z, 0.115))
        shade = g.math("ADD", 0.82, g.math("MULTIPLY", g.math("MINIMUM", g.math("DIVIDE", lap, 0.18), 1.0), 0.22))
        return g.scale(grey, g.math("MULTIPLY", shade, grain))
    if kind == "stucco":
        fine = g.add("ShaderNodeTexNoise", noise_dimensions="2D")
        fine.inputs["Scale"].default_value = 60.0
        g.link(g.add("ShaderNodeTexCoord").outputs["Object"], fine.inputs["Vector"])
        sand = g.math("ADD", g.math("MULTIPLY", g.math("SUBTRACT", fine.outputs["Fac"], 0.5), 0.10), 1.0)
        return g.scale(grey, g.math("MULTIPLY", sand, grain))
    if kind == "brick":
        b = g.add("ShaderNodeTexBrick", offset=0.5, offset_frequency=2)
        b.inputs["Scale"].default_value = 1.0
        b.inputs["Brick Width"].default_value = 0.203
        b.inputs["Row Height"].default_value = 0.0678
        b.inputs["Mortar Size"].default_value = 0.0095
        b.inputs["Color1"].default_value = (*BRICK, 1.0)
        b.inputs["Color2"].default_value = tuple(0.85 * v for v in BRICK) + (1.0,)
        b.inputs["Mortar"].default_value = (*MORTAR, 1.0)
        g.link(g.add("ShaderNodeTexCoord").outputs["Object"], b.inputs["Vector"])
        return g.scale(b.outputs["Color"], grain)
    if kind == "metal":  # corrugation: light on one flank, dark on the other
        rib = g.math("SINE", g.math("MULTIPLY", g.x, 2 * math.pi / 0.0678))
        return g.scale(grey, g.math("MULTIPLY", g.math("ADD", 1.0, g.math("MULTIPLY", rib, 0.16)), grain))
    if kind == "concrete":  # form panel joints every 1.22 m across and 2.44 m up (4 by 8 ft plywood forms)
        jx = g.math("LESS_THAN", g.math("FRACT", g.math("DIVIDE", g.x, 1.22)), 0.006)
        jz = g.math("LESS_THAN", g.math("FRACT", g.math("DIVIDE", g.z, 2.44)), 0.004)
        joint = g.math("MAXIMUM", jx, jz)
        return g.scale(grey, g.math("MULTIPLY", g.math("SUBTRACT", 1.0, g.math("MULTIPLY", joint, 0.3)), grain))
    raise ValueError(kind)


def openings(g: Graph, colour, pattern: str, frame) -> object:
    """Windows, doors and garage doors over the wall, for both halves of the atlas."""
    for half, base in (("upper", STOREY_M), ("lower", 0.0)):
        for x0, z0, w, h, kind in PATTERNS[pattern][half]:
            z0 += base
            outer = g.box(x0, x0 + w, z0, z0 + h)
            colour = g.mix(outer, colour, frame)
            t = 0.06
            if kind == "window":
                colour = g.mix(g.box(x0 + t, x0 + w - t, z0 + t, z0 + h - t), colour, GLASS)
            elif kind == "door":
                colour = g.mix(g.box(x0 + t, x0 + w - t, z0, z0 + h - t), colour, tuple(0.5 * v for v in frame))
                colour = g.mix(g.box(x0 + 0.2, x0 + w - 0.2, z0 + 1.2, z0 + 1.9), colour, GLASS)
            else:  # garage door: panel joints every 0.53 m
                joints = g.math("LESS_THAN", g.math("FRACT", g.math("DIVIDE", g.math("SUBTRACT", g.z, z0), 0.53)), 0.04)
                inner = g.box(x0 + t, x0 + w - t, z0, z0 + h - t)
                colour = g.mix(inner, colour, (0.55, 0.55, 0.53))
                colour = g.mix(g.math("MULTIPLY", inner, joints), colour, (0.3, 0.3, 0.29))
    return colour


def bake(look: str) -> np.ndarray:
    """One look's neutral atlas, linear RGB [FACADE_PX, FACADE_PX, 3], north row first."""
    wall_kind, pattern, frame = LOOKS[look]
    bpy.ops.mesh.primitive_plane_add(size=1.0)
    plane = bpy.context.active_object
    plane.scale = (BAY_M, 2 * STOREY_M, 1.0)
    plane.location = (BAY_M / 2, STOREY_M, 0.0)  # object coordinates then run 0..BAY_M and 0..2 STOREY_M
    bpy.ops.object.transform_apply(location=True, scale=True)
    mat = bpy.data.materials.new(f"facade_{look}")
    mat.use_nodes = True
    plane.data.materials.append(mat)
    g = Graph(mat)
    colour = wall(g, wall_kind)
    if frame is not None:
        colour = openings(g, colour, pattern, frame)
    emit = g.add("ShaderNodeEmission")
    g.link(colour, emit.inputs["Color"])
    out = g.add("ShaderNodeOutputMaterial")
    g.link(emit.outputs[0], out.inputs["Surface"])
    img = bpy.data.images.new(f"bake_{look}", FACADE_PX, FACADE_PX, float_buffer=True)
    slot = g.add("ShaderNodeTexImage")
    slot.image = img
    g.nt.nodes.active = slot
    bpy.ops.object.select_all(action="DESELECT")
    plane.select_set(True)
    bpy.context.view_layer.objects.active = plane
    bpy.ops.object.bake(type="EMIT", margin=0)
    px = np.empty(FACADE_PX * FACADE_PX * 4, np.float32)
    img.pixels.foreach_get(px)
    bpy.data.objects.remove(plane)
    return px.reshape(FACADE_PX, FACADE_PX, 4)[::-1, :, :3].copy()  # Blender's rows run bottom up


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 1
    atlases = {look: bake(look).astype(np.float16) for look in LOOKS}
    np.savez_compressed(BAKES, **atlases, brick=np.array([look for look in LOOKS if LOOKS[look][0] == "brick"]))
    for look, a in atlases.items():
        log(f"{look}: mean linear {float(a.mean()):.3f}")
    log(f"wrote {BAKES}")


if __name__ == "__main__":
    main()
