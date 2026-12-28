"""Close the thin seams between tunnel pieces and stations with concrete strips a little behind the walls, and the larger holes with plates.

    python3 pipeline/tunnel_seams.py                                  # measures them, about a minute
    blender --background --python blender/build_tunnel_seams.py       # [-- <list> <folder>] for a trial

Writes assets/sf/tunnels/tunnel_seams.glb and its entry in assets/sf/models.d/. Run both again after a tunnel or
an underground station has changed. Plain concrete grey, no picture: little of it can ever be seen.
"""
import json
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parent.parent
SEAMS, SF = ROOT / "data" / "tunnel_kit" / "seams.json", ROOT / "assets" / "sf"
GREY = (0.16, 0.15, 0.135, 1.0)  # linear; about the linings' own concrete
STATION_GLOW = (0.12, 0.115, 0.1, 1.0)  # a plate beside a station's wall, whose light is painted on, would look black without this
# the boxes over the ends of pipes and handrails, in the paint of the pipes themselves (blender/tunnel_materials.py, tunnel_services)
STEEL, STEEL_GLOW = (0.30, 0.30, 0.31, 1.0), (0.025, 0.024, 0.021, 1.0)
SHOWN_M = 5.0  # each strip is drawn only near the train, like the tunnel pieces round it


def material(name: str = "tunnel_seam", glow: tuple | None = None, base: tuple = GREY, rough: float = 1.0) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = False
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = base
    shader.inputs["Roughness"].default_value = rough
    if glow:
        shader.inputs["Emission Color"].default_value, shader.inputs["Emission Strength"].default_value = glow, 1.0
    return mat


def strip_object(seam: dict, mat: bpy.types.Material) -> bpy.types.Object:
    bm, origin = bmesh.new(), np.round(np.array(seam["strips"][0][0][0]))
    for strip in seam["strips"]:
        edges = [[bm.verts.new(Vector(np.array(p) - origin)) for p in pair] for pair in strip]
        for (a, b), (c, d) in zip(edges, edges[1:]):
            bm.faces.new((a, c, d, b))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.dissolve_limit(bm, angle_limit=np.radians(0.5), verts=bm.verts, edges=bm.edges)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    name = f"tunnel_{'plate' if seam.get('plate') else 'pipe_end' if seam.get('end') else 'seam'}_{seam['track']}_s{seam['s']:.0f}"
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    obj.matrix_world = Matrix.Translation(Vector(origin))
    obj["s0"], obj["s1"] = seam["s"] - SHOWN_M, seam["s"] + SHOWN_M
    bpy.context.scene.collection.objects.link(obj)
    return obj


def export(objs: list[bpy.types.Object], path: Path) -> None:
    for o in bpy.context.scene.objects:
        o.select_set(o in objs)
    bpy.context.view_layer.objects.active = objs[0]
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                              export_animations=False, export_cameras=False, export_lights=False)
    print(f"wrote {path.name}: {path.stat().st_size / 1e3:.0f} kB, {len(objs)} seams, {sum(len(o.data.polygons) for o in objs)} triangles")


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    given = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    seams, root = (Path(given[0]), Path(given[1])) if given else (SEAMS, SF)
    rows, plain, lit = json.loads(seams.read_text()), material(), material("tunnel_seam_lit", STATION_GLOW)
    steel = material("tunnel_pipe_end", STEEL_GLOW, STEEL, 0.6)
    export([strip_object(r, steel if r.get("end") else lit if r.get("lit") else plain) for r in rows], root / "tunnels" / "tunnel_seams.glb")
    ends = [r["s"] for r in rows]
    entry = {"url": "sf/tunnels/tunnel_seams.glb", "kind": "tunnel", "s0": min(ends) - SHOWN_M, "s1": max(ends) + SHOWN_M, "route": "red"}
    (root / "models.d").mkdir(exist_ok=True)
    (root / "models.d" / "tunnel_seams.json").write_text(json.dumps(entry) + "\n")


if __name__ == "__main__":
    main()
