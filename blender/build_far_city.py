"""The far city (pipeline/far_city.py chose and placed it): one glb per BIN_M of track, each two meshes,
left and right of the line, so half of it is out of view most of the time.

A building is a box with a flat roof; a small East Bay house gets a low gable, as most of them have
(ASSUMED by size). Walls are painted by place: San Francisco and the Peninsula in the whites, greys and
pastels of their row houses, the East Bay in stucco and wood colours, towers in glass, stone and
concrete (PAINTS, linear albedo, ASSUMED, checked by eye against the Cab Cam at s -1000 and 20500).
Roofs take the colour read from the aerial photo. All of it is vertex colour on one material whose
small drawn texture (window_tile) puts a window in each bay of each storey; far off it blurs into the
wall's shade, so nothing shimmers. No normals are written: flat faces, and a third less to download.

Run headless after pipeline/far_city.py, through the heavy slot:
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
      --python blender/build_far_city.py
Houses on ground the far world draws are left out: it draws them itself (blender/build_far_world.py).

Afterwards pipeline/far_sheds.py gives the big sheds their doors; its header says how.

Reads  data/far_city/city.npz, data/far_world/ground.npz and picture_<s>.npz
Writes assets/sf/far_city/city_s<a>.glb and assets/sf/models.d/far_city_s<a>.json
"""
import json
import struct
from collections.abc import Callable
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "sf" / "far_city"
MODELS_D = ROOT / "assets" / "sf" / "models.d"
BIN_M, SEEN_M = 3000.0, 3500.0   # a bin's buildings are in view from this far along the line either side
FEW = 50                         # a bin with fewer houses than this left is not worth a file
FAR_WORLD = ROOT / "data" / "far_world"
FAR_WORLD_CELL_M = 50.0          # pipeline/far_world_ground.py CELL_M
SINK_M = 2.5                     # foundations, so none floats on a slope
FOOTING_FROM_M = 0.6             # where the ground falls further than this along a wall, a plain footing shows under the ground floor
FOOTING_IN_M = 0.3               # and goes this far into the ground
FOOTING_SHADE = 0.4              # of the wall's paint
SHED_M2, SHED_H = 2500.0, 20.0   # big low buildings stay whole walls: pipeline/far_sheds.py gives them doors afterwards (its LEAST_M2, MOST_H)
BAY_M, STOREY_M, TILE_PX = 3.6, 3.2, 64
GABLE_MAX_AREA, GABLE_MAX_H, GABLE_RISE = 260.0, 8.5, 0.28  # rise over the short side
TOWER_H = 28.0
PAINTS = {
    "west": [(0.62, 0.61, 0.58), (0.55, 0.55, 0.54), (0.66, 0.65, 0.63), (0.45, 0.50, 0.54), (0.58, 0.53, 0.40),
             (0.56, 0.43, 0.38), (0.42, 0.49, 0.42), (0.50, 0.47, 0.42), (0.38, 0.40, 0.42), (0.68, 0.67, 0.64)],
    "east": [(0.60, 0.57, 0.51), (0.54, 0.50, 0.43), (0.64, 0.63, 0.60), (0.43, 0.40, 0.35), (0.48, 0.50, 0.49),
             (0.36, 0.30, 0.25), (0.52, 0.45, 0.35), (0.40, 0.44, 0.41), (0.57, 0.56, 0.55)],
    "tower": [(0.20, 0.25, 0.30), (0.47, 0.44, 0.39), (0.40, 0.41, 0.42), (0.58, 0.57, 0.54), (0.27, 0.31, 0.34), (0.36, 0.28, 0.23)],
}


def window_tile() -> bpy.types.Image:
    """One bay of one storey: white wall, a dark window with a pale frame, a shadow line under the sill."""
    px = np.ones((TILE_PX, TILE_PX, 4), np.float32)
    n = TILE_PX
    px[int(0.28 * n):int(0.76 * n), int(0.24 * n):int(0.76 * n), :3] = 0.92
    px[int(0.32 * n):int(0.72 * n), int(0.28 * n):int(0.72 * n), :3] = (0.22, 0.27, 0.32)
    px[int(0.24 * n):int(0.28 * n), int(0.22 * n):int(0.78 * n), :3] = 0.70
    img = bpy.data.images.new("far_city_window", TILE_PX, TILE_PX)
    img.pixels.foreach_set(px.ravel())
    img.pack()
    return img


def material() -> bpy.types.Material:
    mat = bpy.data.materials.new("far_city")
    if mat.node_tree is None or not mat.node_tree.nodes:
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Roughness"].default_value = 0.85
    tex, col, mix = nt.nodes.new("ShaderNodeTexImage"), nt.nodes.new("ShaderNodeVertexColor"), nt.nodes.new("ShaderNodeMix")
    tex.image, col.layer_name = window_tile(), "Col"
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    mix.inputs[0].default_value = 1.0
    nt.links.new(tex.outputs["Color"], mix.inputs[6])
    nt.links.new(col.outputs["Color"], mix.inputs[7])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    return mat


def linear(srgb: np.ndarray) -> np.ndarray:
    c = np.asarray(srgb, float) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def building(b: dict, k: int, verts: list, faces: list, uvs: list, cols: list, ground: Callable | None = None) -> None:
    """One box with its roof. ground(x, y) is the height of the drawn ground: with it a wall's windows stop at the ground floor
    where the land falls away. They ran down to the soil, so the hill houses read as blocks of flats."""
    w, d, h = b["w"][k], b["d"][k], b["h"][k]
    if d > w:                                    # w runs along the ridge
        w, d, yaw = d, w, b["yaw"][k] + np.pi / 2
    else:
        yaw = b["yaw"][k]
    c, s = np.cos(yaw), np.sin(yaw)
    at = np.array([b["x"][k], b["y"][k], b["z"][k]])
    put = lambda x, y, z: tuple(at + (c * x - s * y, s * x + c * y, z))  # noqa: E731
    seed = int(abs(b["x"][k] * 7.3 + b["y"][k] * 13.7))
    paints = PAINTS["tower" if h > TOWER_H else "east" if b["east"][k] else "west"]
    wall = (*paints[seed % len(paints)], 1.0)
    roof = (*np.clip(linear(b["roof"][k]) * 1.15, 0.05, 0.6), 1.0)
    gable = bool(b["east"][k]) and w * d < GABLE_MAX_AREA and h < GABLE_MAX_H and seed % 5 < 4
    rise = GABLE_RISE * d if gable else 0.0
    eave = h - rise if gable else h
    ring = [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]
    first, u = len(verts), 0.0
    storeys = max(1, round(eave / STOREY_M))
    v0 = -SINK_M / STOREY_M
    for i in range(5):                           # the fifth corner closes the ring with its own u
        x, y = ring[i % 4]
        verts += [put(x, y, -SINK_M), put(x, y, eave)]
        uvs += [(u, v0), (u, storeys)]
        cols += [wall, wall]
        u += max(1, round((w if i % 2 == 0 else d) / BAY_M))
    plain = (0.02, 0.02)                         # a wall spot of the tile: no window on a roof
    corners = [put(x, y, 0) for x, y in ring]
    under = [at[2] - ground(x, y) for x, y, _ in corners] if ground and not (w * d >= SHED_M2 and h <= SHED_H) else [0.0] * 4
    footing = (*(FOOTING_SHADE * c for c in wall[:3]), 1.0)
    for i in range(4):
        fall = max(under[i], under[(i + 1) % 4])
        if fall <= FOOTING_FROM_M:
            faces.append((first + 2 * i, first + 2 * i + 2, first + 2 * i + 3, first + 2 * i + 1))
            continue
        a, z, low = ring[i], ring[(i + 1) % 4], -max(SINK_M, fall + FOOTING_IN_M)
        n, u0, u1 = len(verts), uvs[first + 2 * i][0], uvs[first + 2 * i + 2][0]
        verts += [put(*a, 0), put(*z, 0), put(*z, eave), put(*a, eave), put(*a, low), put(*z, low), put(*z, 0), put(*a, 0)]
        uvs += [(u0, 0), (u1, 0), (u1, storeys), (u0, storeys)] + [plain] * 4
        cols += [wall] * 4 + [footing] * 4
        faces += [(n, n + 1, n + 2, n + 3), (n + 4, n + 5, n + 6, n + 7)]
    top = len(verts)
    verts += [put(x, y, eave) for x, y in ring]
    cols += [roof] * 4
    uvs += [plain] * 4
    if not gable:
        faces.append((top, top + 1, top + 2, top + 3))
        return
    verts += [put(-w / 2, 0, h), put(w / 2, 0, h)]
    cols += [roof] * 2
    uvs += [plain] * 2
    faces += [(top, top + 1, top + 5, top + 4), (top + 2, top + 3, top + 4, top + 5)]
    g = len(verts)                               # the gable ends are wall
    for x, y0, y1 in ((-w / 2, d / 2, -d / 2), (w / 2, -d / 2, d / 2)):
        verts += [put(x, y0, eave), put(x, y1, eave), put(x, 0, h)]
        cols += [wall] * 3
        uvs += [plain] * 3
    faces += [(g, g + 1, g + 2), (g + 3, g + 4, g + 5)]


def mesh_of(b: dict, which: np.ndarray, name: str, mat: bpy.types.Material, ground: Callable | None = None) -> bpy.types.Object:
    verts, faces, uvs, cols = [], [], [], []
    for k in which:
        building(b, k, verts, faces, uvs, cols, ground)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    loops = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", loops)
    mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", np.array(uvs, np.float32)[loops].ravel())
    mesh.color_attributes.new("Col", "FLOAT_COLOR", "POINT").data.foreach_set("color", np.array(cols, np.float32).ravel())
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def export(objs: list, a: float, s0: float, s1: float) -> None:
    path = OUT / f"city_s{a:.0f}.glb"
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    wanted = dict(filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_texcoords=True,
                  export_normals=False, export_materials="EXPORT", export_vertex_color="MATERIAL", export_extras=True,
                  export_apply=False, export_cameras=False, export_lights=False, export_animations=False)
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})
    raw = path.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    for m in gltf["meshes"]:
        assert {"COLOR_0", "TEXCOORD_0", "POSITION"} == set(m["primitives"][0]["attributes"]), m["primitives"][0]["attributes"]
    entry = {"url": f"sf/far_city/{path.name}", "kind": "terrain", "route": "red", "name": f"The city beyond s {a:.0f}", "s0": s0, "s1": s1}
    (MODELS_D / f"far_city_s{a:.0f}.json").write_text(json.dumps(entry, indent=1) + "\n")
    tris = sum(gltf["accessors"][m["primitives"][0]["indices"]]["count"] for m in gltf["meshes"]) // 3
    print(f"[far_city] {path.name}: {tris:,} triangles, {len(raw) / 1e6:.1f} MB", flush=True)
    for o in objs:
        mesh = o.data
        bpy.data.objects.remove(o)
        bpy.data.meshes.remove(mesh)


def on_far_world(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Which points stand on ground the far world draws. Without that ground made, this stops: both would draw the houses."""
    ground = np.load(FAR_WORLD / "ground.npz")
    drawn = [float(p.stem.split("_")[1]) for p in sorted(FAR_WORLD.glob("picture_*.npz")) if len(np.load(p)["faces"])]
    assert drawn, f"no picture_<s>.npz in {FAR_WORLD}: run pipeline/far_world_picture.py first"
    cells = set(map(tuple, ground["cells"][np.isin(ground["stretch"], drawn)].tolist()))
    at = np.floor(np.column_stack([x, y]) / FAR_WORLD_CELL_M).astype(int)
    return np.array([tuple(c) in cells for c in at.tolist()], bool)


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    b = dict(np.load(ROOT / "data" / "far_city" / "city.npz"))
    ours = ~on_far_world(b["x"], b["y"])
    b = {k: v[ours] for k, v in b.items()}
    for folder, pattern in ((OUT, "city_s*.glb"), (MODELS_D, "far_city_s*.json")):
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob(pattern):  # a stretch with no buildings left would keep its last model
            old.unlink()
    mat = material()
    bins = np.floor(b["s"] / BIN_M) * BIN_M
    for a in np.unique(bins):
        here = bins == a
        if here.sum() < FEW:
            continue
        objs = [mesh_of(b, np.nonzero(here & on)[0], f"far_city_{side}_s{a:.0f}", mat)
                for side, on in (("left", b["side"] > 0), ("right", b["side"] <= 0)) if (here & on).any()]
        export(objs, a, float(b["s"][here].min() - SEEN_M), float(b["s"][here].max() + SEEN_M))


if __name__ == "__main__":
    main()
