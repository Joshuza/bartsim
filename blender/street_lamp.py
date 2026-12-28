"""Headless Blender: the street lamp that stands at every street light at night and by day.

A tapered steel pole with a curved arm and a flat LED head, 8.5 m to the light, as the cities along the line have them. The
light is at the model's origin, so a copy stands where assets/sf/lamps.bin has the light, and +x points from the pole to the
street. Vertex colours: alpha 1 marks the glowing face, as in blender/street_signals.py.

  blender -b --python blender/street_lamp.py -- [OUT]
Writes assets/sf/street_lamp.glb: "street_lamp", the posts near the train (sim/src/streetLamps.js). Past them each lamp is
a point of light (sim/src/farLights.js), so no model is drawn far away.
"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

OUT = Path(__file__).resolve().parents[1] / "assets" / "sf" / "street_lamp.glb"
GREY, LIGHT = (0.32, 0.33, 0.34, 0.5), (1.0, 1.0, 1.0, 1.0)
SIDES = 8
BASE = [((-2.2, 0, -8.5), 0.16), ((-2.2, 0, -7.9), 0.16)]  # (middle of the tube, its radius), metres from the light
POLE_AND_ARM = [((-2.2, 0, -7.9), 0.1), ((-2.2, 0, -0.9), 0.065), ((-2.05, 0, -0.35), 0.05), ((-1.6, 0, 0.0), 0.04), ((-0.3, 0, 0.1), 0.035)]

Shape = tuple[list, list, list]  # corners, faces, the colour of each face


def tube(path: list[tuple[tuple, float]]) -> Shape:
    middles = [Vector(p) for p, _ in path]
    corners, faces = [], []
    for k, (middle, (_, radius)) in enumerate(zip(middles, path)):
        along = (middles[min(k + 1, len(path) - 1)] - middles[max(k - 1, 0)]).normalized()
        across = Vector((0, 1, 0))
        out = along.cross(across).normalized()
        turns = [2 * math.pi * i / SIDES for i in range(SIDES)]
        corners += [tuple(middle + radius * (math.cos(t) * out + math.sin(t) * across)) for t in turns]
    for ring in range(0, SIDES * (len(path) - 1), SIDES):
        faces += [(ring + i, ring + (i + 1) % SIDES, ring + SIDES + (i + 1) % SIDES, ring + SIDES + i) for i in range(SIDES)]
    return corners, faces, [GREY] * len(faces)


def head(half_length: float, half_width: float, height: float) -> Shape:
    """A box over the origin whose underside glows."""
    corners = [(x, y, z) for z in (0.0, height) for x, y in
               ((-half_length, -half_width), (half_length, -half_width), (half_length, half_width), (-half_length, half_width))]
    faces = [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (3, 2, 1, 0)]
    return corners, faces, [GREY] * 5 + [LIGHT]


def add(name: str, shapes: list[Shape], material: bpy.types.Material) -> None:
    corners, faces, colours = [], [], []
    for shape_corners, shape_faces, shape_colours in shapes:
        faces += [tuple(len(corners) + i for i in face) for face in shape_faces]
        corners += shape_corners
        colours += shape_colours
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(corners, [], faces)
    mesh.materials.append(material)
    painted = mesh.color_attributes.new("Color", "FLOAT_COLOR", "CORNER")
    for face, colour in zip(mesh.polygons, colours):
        for corner in face.loop_indices:
            painted.data[corner].color = colour
    bpy.context.collection.objects.link(bpy.data.objects.new(name, mesh))


def main() -> None:
    given = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = Path(given[0]) if given else OUT
    bpy.ops.wm.read_factory_settings(use_empty=True)
    material = bpy.data.materials.new("street_lamp")
    add("street_lamp", [tube(BASE), tube(POLE_AND_ARM), head(0.35, 0.15, 0.1)], material)
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", export_vertex_color="ACTIVE", export_all_vertex_colors=True)
    print(f"{out}: {[(o.name, len(o.data.polygons)) for o in bpy.data.objects]}")


main()
