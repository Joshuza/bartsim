"""The trees on the Red Line's far ground and skirt (pipeline/far_trees.py placed them), as one low
poly tree drawn many times: one glb per far part, its crowns linked copies of one mesh, which the glTF
export writes as GPU instances (EXT_mesh_gpu_instancing) and three.js draws as one InstancedMesh, so
each part costs one draw call.

The tree is built 1 m tall with a crown 1 m in radius, scaled to each crown's height and radius: a
rounded crown (FAR_TREE, SKIRT_TREE) on a
three-sided trunk sunk TRUNK_SINK of its height under the ground, so it never floats where the far
ground's 50 m and 250 m triangles bend away from the bilinear height it was placed at.
Colours are vertex colours on one material: the crown is open_air_ground.CABCAM's "green" (the
shrubs beside the track in the Cab Cam, matched in scene light) made a little darker, and darker still toward its underside
(CROWN_SHADE, ASSUMED, as above_ground_trees' depth shading); the trunk is an ASSUMED bark brown.
After the export, each file's solid tree is swapped for two crossed picture cards and a flat one of the near trees' leaves, 6 triangles
(to_cards, pipeline/far_tree_cards.py): the solid tree still gives the export its instances, but its shape and
colours below no longer show. As solids, a row of them read as green gems on sticks beside the near trees.

Run headless after pipeline/far_trees.py, through the heavy slot:
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \
      --python blender/build_far_trees.py [-- --part north]
Reads  data/red_line/ground/far_<part>_trees.npz and tiles.json.
Writes assets/sf/ground_red/far_trees_<part>.glb and assets/sf/models.d/ground_red_far_trees_<part>.json
       (kind terrain: always shown once loaded, fetched near the part's s range like its far ground).
"""
import json
import math
import struct
import subprocess
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_red_ground import model_range, stub_alias  # noqa: E402
from fresh import require_fresh  # noqa: E402

DATA = ROOT / "data" / "red_line" / "ground"
OUT = ROOT / "assets" / "sf" / "ground_red"
MODELS_D = ROOT / "assets" / "sf" / "models.d"
PARTS = ("skirt",)  # of pipeline/far_trees.py PARTS: the far world draws the trees of the others (blender/build_far_world.py)
CROWN_SRGB = (54, 74, 40)       # CABCAM["green"] at 0.7 of its light, lifted a third: at (40, 58, 30) a row of them read as
                                # dark placeholders beside the street trees in front
FAR_CROWN_SRGB = (48, 64, 38)   # trees that are only ever seen from over 1 km: greyer, as sim/src/groundDetail.js greys the ground
                                # round them with distance, and as pale as the near ones' light side
BARK_SRGB = (62, 52, 44)        # ASSUMED
CROWN_SHADE = (0.7, 1.0)        # the crown's underside to its top, times its colour
# The crown: how many sides, and its profile as (height, radius) from its bottom up, in units of the tree's height
# and the crown's radius. The far ground's trees stand 150 m to 3 km off, the skirt's 3 to 5 km, where a 12 m tree is
# 3 pixels tall. All of them are drawn every frame, 1.6 M triangles at 42 a tree, so each part's tree has
# only the triangles that show: 26 with its trunk, or 8 without. The crown is broad and blunt at both ends and its faces
# shade smooth, so from far it reads as a round crown: pointed and flat shaded, it read as a row of cut gems.
FAR_TREE = (5, ((0.25, 0.0), (0.45, 0.95), (0.8, 0.9), (1.0, 0.0)))
SKIRT_TREE = (4, ((0.2, 0.0), (0.55, 1.0), (1.0, 0.0)))
TRUNK_SINK, TRUNK_R = 0.12, 0.07


def log(*a: object) -> None:
    print("[far_trees]", *a, flush=True)


def linear(srgb: tuple) -> tuple:
    c = np.asarray(srgb, float) / 255
    return tuple(float(x) for x in np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4))


def ring(bm: bmesh.types.BMesh, z: float, r: float, sides: int) -> list:
    if r == 0:
        return [bm.verts.new((0, 0, z))]
    return [bm.verts.new((r * math.cos(a), r * math.sin(a), z)) for a in np.arange(sides) * 2 * math.pi / sides]


def tree_mesh(sides: int, profile: tuple, trunk: bool) -> bpy.types.Mesh:
    bm = bmesh.new()
    col = bm.loops.layers.float_color.new("Col")  # holds linear colours as they are; layers.color would convert them from sRGB once more
    crown, bark = linear(CROWN_SRGB if trunk else FAR_CROWN_SRGB), linear(BARK_SRGB)  # only the far ones have no trunk
    rings = [ring(bm, z, r, sides) for z, r in profile]
    z0, z1 = profile[0][0], profile[-1][0]
    for lo, hi in zip(rings, rings[1:]):
        for k in range(sides):
            quad = [lo[k % len(lo)], lo[(k + 1) % len(lo)], hi[(k + 1) % len(hi)], hi[k % len(hi)]]
            face = bm.faces.new(list(dict.fromkeys(quad)))  # a cone's tip makes it a triangle
            face.smooth = True  # the export then shares each corner between its faces
            for loop in face.loops:
                shade = CROWN_SHADE[0] + (CROWN_SHADE[1] - CROWN_SHADE[0]) * (loop.vert.co.z - z0) / (z1 - z0)
                loop[col] = (*(shade * x for x in crown), 1.0)
    base = [] if not trunk else [bm.verts.new((TRUNK_R * math.cos(a), TRUNK_R * math.sin(a), -TRUNK_SINK)) for a in (0, 2 * math.pi / 3, 4 * math.pi / 3)]
    top = [bm.verts.new((v.co.x, v.co.y, z0 + 0.05)) for v in base]
    for k in range(len(base)):
        face = bm.faces.new([base[k], base[(k + 1) % 3], top[(k + 1) % 3], top[k]])
        for loop in face.loops:
            loop[col] = (*bark, 1.0)
    mesh = bpy.data.meshes.new("far_tree")
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    mat = bpy.data.materials.new("far_tree")
    if mat.node_tree is None or not mat.node_tree.nodes:
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Roughness"].default_value = 0.9
    vc = nt.nodes.new("ShaderNodeVertexColor")
    vc.layer_name = "Col"
    nt.links.new(vc.outputs["Color"], bsdf.inputs["Base Color"])
    mesh.materials.append(mat)
    return mesh


def grove(part: str, mesh: bpy.types.Mesh) -> bpy.types.Object:
    t = np.load(DATA / f"far_{part}_trees.npz")
    parent = bpy.data.objects.new(f"far_trees_{part}", None)
    bpy.context.scene.collection.objects.link(parent)
    for k, (x, y, z, r, h, yaw) in enumerate(zip(t["x"], t["y"], t["z"], t["radius"], t["height"], t["yaw"])):
        obj = bpy.data.objects.new(f"far_tree_{part}_{k}", mesh)
        obj.location, obj.rotation_euler, obj.scale = (float(x), float(y), float(z)), (0.0, 0.0, float(yaw)), (float(r), float(r), float(h))
        obj.parent = parent
        bpy.context.scene.collection.objects.link(obj)
    log(f"{part}: {len(t['x'])} trees")
    return parent


def to_cards(path: Path) -> None:
    """The exported solid tree becomes two crossed picture cards of the near trees' leaves (pipeline/far_tree_cards.py).
    The places, sizes and turns stay. It runs in the Mac's own Python: Blender's has no OpenCV or Pillow."""
    subprocess.run(["python3", str(ROOT / "pipeline" / "far_tree_cards.py"), str(path.parent), str(path)], check=True)


def export(part: str, parent: bpy.types.Object, entry: dict) -> None:
    path = OUT / f"far_trees_{part}.glb"
    bpy.ops.object.select_all(action="DESELECT")
    parent.select_set(True)
    for c in parent.children:
        c.select_set(True)
    wanted = dict(filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_texcoords=False,
                  export_normals=True, export_gpu_instances=True, export_materials="EXPORT", export_vertex_color="MATERIAL",
                  export_extras=True, export_apply=False, export_cameras=False, export_lights=False, export_animations=False)
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})
    raw = path.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    instanced = [n for n in gltf["nodes"] if "EXT_mesh_gpu_instancing" in n.get("extensions", {})]
    assert len(gltf["meshes"]) == 1 and len(instanced) == 1, f"{path.name}: not one instanced tree ({len(gltf['nodes'])} nodes)"
    assert "COLOR_0" in gltf["meshes"][0]["primitives"][0]["attributes"], f"{path.name}: no vertex colours"
    to_cards(path)
    (MODELS_D / f"ground_red_far_trees_{part}.json").write_text(json.dumps({"url": f"sf/ground_red/{path.name}", **entry}, indent=1) + "\n")
    log(f"wrote {path.name}: {len(raw) / 1e6:.2f} MB")
    for c in list(parent.children):
        bpy.data.objects.remove(c)
    bpy.data.objects.remove(parent)


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    only = sys.argv[sys.argv.index("--part") + 1] if "--part" in sys.argv else None
    if only and only not in PARTS:
        sys.exit(f"the far world draws the trees of {only} (blender/build_far_world.py); built again here they would stand there twice")
    parts = [only] if only else list(PARTS)
    require_fresh([DATA / f"far_{p}_trees.npz" for p in parts], ROOT / "pipeline" / "far_trees.py",
                  "pipeline/far_trees.py" + (f" --part {only}" if only else ""))
    tiles = {t["name"]: t for t in json.loads((DATA / "tiles.json").read_text())["tiles"]}
    alias = stub_alias()
    for part in parts:
        t = tiles[f"far_{part}"]
        s0, s1 = model_range(part, float(t["s0"]), float(t["s1"]), alias)
        route = {} if part == "west_oakland" else {"route": "red"}  # as build_red_ground: Yellow shares West Oakland
        mesh = tree_mesh(*SKIRT_TREE, trunk=False) if part == "skirt" else tree_mesh(*FAR_TREE, trunk=True)
        export(part, grove(part, mesh), {"kind": "terrain", **route, "name": f"Far trees ({part})", "s0": s0, "s1": s1})


if __name__ == "__main__":
    main()
