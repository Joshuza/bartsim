"""The canopies round SFO's BART station, low poly, from pipeline/sfo_airport.py's plan (see there for every
height and where it comes from): each roof outline as a CANOPY_T slab under its lidar top, flat light grey
metal (ASSUMED). They have no posts under them. The AirTrain that used
to be here is blender/build_sfo_airtrain.py's.

Run headless through the heavy slot after pipeline/sfo_airport.py:
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \
      --python blender/build_sfo_airport.py
Writes assets/sf/open_air/sfo_airport.glb and assets/sf/models.d/open_air_sfo.json.
"""
import json
import struct
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_red_ground import model_range, stub_alias  # noqa: E402
from build_west_oakland import material  # noqa: E402
from fresh import require_fresh  # noqa: E402

PLAN = ROOT / "data" / "open_air" / "sfo" / "airport.json"
GLB = ROOT / "assets" / "sf" / "open_air" / "sfo_airport.glb"
MODELS_D = ROOT / "assets" / "sf" / "models.d" / "open_air_sfo.json"
CANOPY_T = 0.5
CANOPY_GREY = (0.62, 0.63, 0.64)


def log(*a: object) -> None:
    print("[sfo_airport]", *a, flush=True)


def slab(bm: bmesh.types.BMesh, outline: list, top: float) -> None:
    xy = np.array(outline)
    if 0.5 * np.sum(xy[:, 0] * np.roll(xy[:, 1], -1) - np.roll(xy[:, 0], -1) * xy[:, 1]) < 0:
        xy = xy[::-1]  # anticlockwise, so the faces point out
    up = [bm.verts.new((x, y, top)) for x, y in xy]
    down = [bm.verts.new((x, y, top - CANOPY_T)) for x, y in xy]
    bm.faces.new(up)
    bm.faces.new(down[::-1])
    for k in range(len(xy)):
        j = (k + 1) % len(xy)
        bm.faces.new([down[k], down[j], up[j], up[k]])


def mesh_object(name: str, bm: bmesh.types.BMesh, mat) -> bpy.types.Object:
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])  # the caps and canopies' n-gons, concave ones too
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def export(objs: list) -> int:
    GLB.parent.mkdir(parents=True, exist_ok=True)
    for o in bpy.context.scene.objects:
        o.select_set(o in objs)
    wanted = dict(filepath=str(GLB), export_format="GLB", use_selection=True, export_yup=True, export_texcoords=True,
                  export_normals=True, export_materials="EXPORT", export_image_format="AUTO", export_jpeg_quality=85,
                  export_extras=True, export_apply=False, export_cameras=False, export_lights=False, export_animations=False)
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})
    raw = GLB.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    log(f"wrote {GLB.name}: {len(raw) / 1e6:.2f} MB")
    return sum(gltf["accessors"][p["indices"]]["count"] // 3 for m in gltf["meshes"] for p in m["primitives"])


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    require_fresh([PLAN], ROOT / "pipeline" / "sfo_airport.py", "pipeline/sfo_airport.py")
    plan = json.loads(PLAN.read_text())
    roofs = bmesh.new()
    for c in plan["canopies"]:
        slab(roofs, c["outline"], c["top"])
    objs = [mesh_object("sfo_canopies", roofs, material("canopy_metal", CANOPY_GREY, rough=0.6))]
    tris = export(objs)
    s0, s1 = model_range("south", plan["s0"], plan["s1"], stub_alias())  # southbound reuses the stub's mirrored s
    MODELS_D.write_text(json.dumps({"url": "sf/open_air/sfo_airport.glb", "kind": "above_ground", "route": "red",
                                    "name": "SFO canopies", "s0": s0, "s1": s1}, indent=1) + "\n")
    log(f"{tris:,} triangles: {len(plan['canopies'])} canopies")


if __name__ == "__main__":
    main()
