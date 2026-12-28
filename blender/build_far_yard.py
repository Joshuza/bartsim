"""Make the Colma yard's far tracks from pipeline/far_yard.py's mesh: a gravel bed, plain rails and flat ties.

The bed takes the track's own gravel picture and the name "ballast", so the sim gives it the same browns and greys as
every other bed (sim/src/builtWear.js); the rails take the open-air rail colours of blender/build_track.py.

Run through the slot:
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
      --python blender/build_far_yard.py -- [--mesh FILE] [--out FOLDER]
Reads  data/red_line/corridor/yard_colma.npz (pipeline/far_yard.py), data/above_ground/tex/ballast.jpg
Writes FOLDER/yard_colma.glb and FOLDER/models.d/yard_colma.json (default FOLDER: assets/sf)
"""
import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
BALLAST_TEX = ROOT / "data" / "above_ground" / "tex" / "ballast.jpg"  # build_track.py OPEN_TEX / "ballast.jpg"
# name: (base colour, metallic, roughness), as build_track.py MATERIALS has them for the open air
MATERIALS = {
    "ballast": ((1.0, 1.0, 1.0), 0.0, 1.0),
    "steel_running_open": ((0.36, 0.27, 0.21), 0.5, 0.55),
    "steel_rust_open": ((0.12, 0.088, 0.062), 0.0, 0.85),
    "yard_tie": ((0.203, 0.175, 0.151), 0.0, 0.92),  # the mean of the near tracks' tie picture
}
BY_INDEX = ["ballast", "steel_running_open", "steel_rust_open", "yard_tie"]  # pipeline/far_yard.py BALLAST, RAIL_TOP, RAIL_SIDE, TIE


def material(name: str) -> bpy.types.Material:
    colour, metallic, roughness = MATERIALS[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*colour, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if name == "ballast":
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(BALLAST_TEX))
        mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--mesh", type=Path, default=ROOT / "data" / "red_line" / "corridor" / "yard_colma.npz")
    ap.add_argument("--out", type=Path, default=ROOT / "assets" / "sf")
    args = ap.parse_args(argv)
    data = np.load(args.mesh)
    verts, faces, mats, uv = data["verts"], data["faces"], data["material"], data["uv"]

    bpy.ops.wm.read_factory_settings(use_empty=True)
    mesh = bpy.data.meshes.new("yard_colma")
    mesh.from_pydata(verts.tolist(), [], faces.tolist())
    for name in BY_INDEX:
        mesh.materials.append(material(name))
    mesh.polygons.foreach_set("material_index", mats.astype(np.int32))
    layer = mesh.uv_layers.new(name="UVMap")
    corner_vert = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", corner_vert)
    layer.data.foreach_set("uv", uv[corner_vert].ravel())  # metres: builtWear.js lays the gravel one picture a metre
    mesh.validate()
    obj = bpy.data.objects.new("yard_colma", mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.select_set(True)

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "models.d").mkdir(exist_ok=True)
    glb = args.out / "yard_colma.glb"
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", use_selection=True, export_yup=True,
                              export_apply=True)
    s0, s1 = (round(float(x), 1) for x in data["s_range"])
    entry = {"url": "sf/yard_colma.glb", "kind": "track", "name": "Colma yard", "s0": s0, "s1": s1, "route": "red"}
    (args.out / "models.d" / "yard_colma.json").write_text(json.dumps(entry, indent=1) + "\n")
    print(f"[far_yard] {len(faces)} faces, {glb} ({glb.stat().st_size // 1024} KB), s {s0} to {s1}")


main()
