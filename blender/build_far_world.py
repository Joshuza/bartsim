"""Build the far world from the near tiles' edge out to 5 km from the track, a stretch of 3 km at a time.

Each stretch is made of files the sim loads one by one, nearest first (sim/src/config.js):
  ground_<s>         its ground with the drawn picture, all of it
  roads_<part>_<s>   streets, sidewalks, paint and bridges     part: inner, to 2 km from the track, and outer, beyond it
  houses_<part>_<s>  every building as a box with windows and a roof (blender/build_far_city.py)
  trees_<part>_<s>   one tree drawn many times (blender/build_far_trees.py); trees_far_<...> the plainer one past 1 km

Afterwards pipeline/far_sheds.py gives the big sheds their doors; its header says how.

Reads  data/far_world/streets_*.npz, town_*.npz, picture_*.npz and picture_*.png, from the scripts pipeline/far_world_*.py
Writes assets/sf/far_world/*.glb and their assets/sf/models.d entries
Run through the slot, for some stretches or for all:
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
      --python blender/build_far_world.py -- [--to FOLDER] [--stretch 39000 ...]
"""
import argparse
import json
import struct
import subprocess
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "blender")]
import build_far_city as city  # noqa: E402
import build_far_trees as woods  # noqa: E402
import build_red_ground as red  # noqa: E402
import clear_of_tracks as side  # noqa: E402
from fresh import require_fresh  # noqa: E402

DATA = ROOT / "data" / "far_world"
MADE_BY = {"streets_{}.npz": "far_world_streets.py", "town_{}.npz": "far_world_town.py", "picture_{}.npz": "far_world_picture.py"}
PARTS = ("inner", "outer")
FIRST, LAST, STRETCH_M = -18000.0, 39000.0, 3000.0  # pipeline/far_world_ground.py; the first and the last run on to the line's ends
YELLOW_S = (12000.0, 18000.0)  # stretches beginning in here are seen from the Yellow Line too
SKY_M = 3000.0  # above every hill
HOUSES_M = 2500.0  # houses go in squares this wide, so those behind the camera are not drawn
OPENING_HALF_M, OVER_RAIL_M = 8.0, 2.0  # an open cut's half width, walls and all; ground higher than this over its rails is a roof
TRAIN_HALF_M, OVER_SIDE_RAIL_M = 1.6, 0.3  # a train's half width on a side track, and what is lower than this over the rail is in nobody's way
# sRGB, or the near streets' own paint. The names decide what the sim does with them: sim/src/models.js lays
# red_ground_near_street over the ground without flicker, and config.js paintGain lifts its paint as the ground's.
SURFACES = {
    "asphalt": ("red_ground_near_street_far", (52, 54, 55)),
    "walk": ("red_ground_near_street_far_walk", (76, 78, 77)),
    "deck": ("far_deck", (173, 171, 166)),
    "yellow": ("street_paint_yellow_far", red.PAINT_YELLOW),
    "white": ("street_paint_white_far", red.PAINT_WHITE),
}


def flat(name: str, verts: np.ndarray, faces: np.ndarray, mat: bpy.types.Material) -> bpy.types.Object:
    """A mesh of one plain colour."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts.tolist(), [], faces.tolist())
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def open_trackway() -> np.ndarray:
    """(x, y, rail height) every 2 m over the width of the Red Line's trackway, where it is not in a tunnel."""
    line = json.loads((ROOT / "assets" / "sf" / "centerline_red.json").read_text())
    p = np.array(line["points"], float)
    in_tunnel = np.any([(p[:, 0] > g["s0"]) & (p[:, 0] < g["s1"]) for g in line["segments"] if g["kind"] == "tunnel"], axis=0)
    along = np.gradient(p[:, 1:3], axis=0)
    left = np.column_stack([-along[:, 1], along[:, 0]]) / np.hypot(*along.T)[:, None]
    return np.vstack([np.column_stack([p[:, 1:3] + k * left, p[:, 3]])[~in_tunnel] for k in np.arange(-OPENING_HALF_M, OPENING_HALF_M + 1, 2.0)])


def roofs_over(triangles: np.ndarray, way: np.ndarray) -> np.ndarray:
    """Which triangles (n, 3, 3) lie over a point of the trackway. A 50 m cell can reach across an opening that is only 11 m
    long, as between the two tunnels north of San Bruno (s -11883 to -11872), with no corner near it."""
    way = way[np.argsort(way[:, 0])]
    low, high = triangles[..., :2].min(1), triangles[..., :2].max(1)
    first, last = np.searchsorted(way[:, 0], low[:, 0]), np.searchsorted(way[:, 0], high[:, 0])
    out = np.zeros(len(triangles), bool)
    for k in np.flatnonzero(last > first):
        here = way[first[k]:last[k]]
        here = here[(here[:, 1] >= low[k, 1]) & (here[:, 1] <= high[k, 1])]
        a, b, c = triangles[k]
        sides = np.column_stack([b[:2] - a[:2], c[:2] - a[:2]])
        if not len(here) or abs(np.linalg.det(sides)) < 1e-9:
            continue
        u, v = np.linalg.solve(sides, (here[:, :2] - a[:2]).T)  # how far along each side a point lies
        height = a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2])
        out[k] = np.any((u >= 0) & (v >= 0) & (u + v <= 1) & (height > here[:, 2] + OVER_RAIL_M))
    return out


def on_side_tracks(t: dict[str, np.ndarray]) -> np.ndarray:
    """Which trees (a town file's tree_* rows) stand in the way of a train on a side track."""
    rails = side.side_rails()
    out = np.zeros(len(t["x"]), bool)
    for k, (x, y, z, radius, height) in enumerate(zip(t["x"], t["y"], t["z"], t["radius"], t["height"])):
        beside = rails[(z + height > rails[:, 2] + OVER_SIDE_RAIL_M) & (z < rails[:, 2] + side.OVER_TRAIN_M)]
        out[k] = side.distance(beside, x, y) < radius + TRAIN_HALF_M
    return out


def export(objects: list, path: Path, **wanted: object) -> None:
    """Writes the objects as one glb and takes them out of the scene again."""
    for o in bpy.context.scene.objects:
        o.select_set(o in objects)
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_materials="EXPORT",
                              export_image_format="JPEG", export_image_quality=85, export_extras=True, export_apply=False, export_cameras=False,
                              export_lights=False, export_animations=False, **wanted)
    raw = path.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    for o in objects:
        bpy.data.objects.remove(o)
    triangles = sum(gltf["accessors"][p["indices"]]["count"] for m in gltf["meshes"] for p in m["primitives"]) // 3
    red.log(f"{path.name}: {len(raw) / 1e6:.2f} MB, {len(gltf['meshes'])} meshes, {triangles:,} triangles")


class Stretch:
    """One stretch's files. name: where it begins; s0, s1: the track it lies beside."""

    def __init__(self, name: str, out: Path, entries: Path) -> None:
        self.name, self.start, self.out, self.entries = name, float(name), out, entries
        line = json.loads((ROOT / "assets" / "sf" / "centerline_red.json").read_text())["points"]
        s0 = line[0][0] if self.start <= FIRST else self.start
        s1 = line[-1][0] if self.start >= LAST else self.start + STRETCH_M
        self.s0, self.s1 = red.model_range("south", float(s0), float(s1), red.stub_alias())
        self.streets = np.load(DATA / f"streets_{name}.npz")
        self.town = np.load(DATA / f"town_{name}.npz")
        picture = np.load(DATA / f"picture_{name}.npz")
        self.sheet = BVHTree.FromPolygons(picture["verts"].tolist(), picture["faces"].tolist())
        trees = {k[5:]: v for k, v in self.town.items() if k.startswith("tree_")}
        clear = ~on_side_tracks(trees)
        self.planted = {k: v[clear] for k, v in trees.items()}

    def write(self, objects: list, what: str, part: str, **wanted: object) -> None:
        name = f"{what}_{self.name}"
        export(objects, self.out / f"{name}.glb", **wanted)
        route = {} if YELLOW_S[0] <= self.start < YELLOW_S[1] else {"route": "red"}
        entry = {"url": f"sf/far_world/{name}.glb", "kind": "terrain", **route, "part": part, "name": f"Far world, {what.replace('_', ' ')} (s {self.name})",
                 "s0": round(self.s0, 2), "s1": round(self.s1, 2)}
        (self.entries / f"far_world_{name}.json").write_text(json.dumps(entry, indent=1) + "\n")

    def ground(self) -> None:
        d, name = np.load(DATA / f"picture_{self.name}.npz"), f"red_ground_far_{self.name}"
        mat = red.material(name, (1, 1, 1), DATA / f"picture_{self.name}.png")
        verts = d["verts"].astype(float)
        faces = d["faces"][~roofs_over(verts[d["faces"]], open_trackway())]
        sheet = red.ground_object(name, verts, faces, d["box"], mat)
        # Its 50 m cells rose over the floors of the halls under the tracks, as red_line_ground's coarse sheet did.
        red.open_over_wells([sheet], self.s0, self.s1, red.FAR_WELL_WIDER_M)
        self.write([sheet], "ground", "ground", export_texcoords=True, export_normals=True)

    def roads(self, part: str, mats: dict) -> None:
        d = self.streets
        objects = [flat(f"far_{k}", d[f"{part}_{k}_v"].astype(float), d[f"{part}_{k}_f"], mats[k]) for k in SURFACES if len(d[f"{part}_{k}_f"])]
        if objects:
            self.write(objects, f"roads_{part}", part, export_texcoords=False, export_normals=False)
            # Where a sidewalk and a road lie in one plane, one of the two goes, or they flicker.
            path = self.out / f"roads_{part}_{self.name}.glb"
            subprocess.run([ROOT / "tools/lidar/.venv/bin/python", ROOT / "pipeline/cut_overlaps.py", "--any", "--write", path, path], check=True)

    def land(self, x: float, y: float) -> float:
        """The height of the drawn ground there; infinite past its edge, where nothing is known of its fall."""
        hit = self.sheet.ray_cast((x, y, SKY_M), (0, 0, -1))[0]
        return hit.z if hit else np.inf

    def houses(self, part: str, mat: bpy.types.Material) -> None:
        b = {k[6:]: v for k, v in self.town.items() if k.startswith("house_")}
        mine = b["inner"] == (part == "inner")
        square = np.floor(np.column_stack([b["x"], b["y"]]) / HOUSES_M).astype(int) @ (1000, 1)
        objects = [city.mesh_of(b, np.flatnonzero(mine & (square == q)), f"far_city_{part}_{self.name}_{q}", mat, self.land) for q in np.unique(square[mine])]
        if objects:
            self.write(objects, f"houses_{part}", part, export_texcoords=True, export_normals=False, export_vertex_color="MATERIAL")

    def trees(self, part: str, kind: str, mesh: bpy.types.Mesh) -> None:
        t = self.planted
        mine = np.flatnonzero((t["inner"] == (part == "inner")) & (t["close"] == (kind == "trees")))
        if not len(mine):
            return
        parent = bpy.data.objects.new(f"far_{kind}_{part}_{self.name}", None)
        bpy.context.scene.collection.objects.link(parent)
        objects = [parent]
        for k in mine:
            obj = bpy.data.objects.new(f"far_tree_{self.name}_{k}", mesh)
            obj.location = (float(t["x"][k]), float(t["y"][k]), float(t["z"][k]))
            obj.rotation_euler[2] = float(t["yaw"][k])
            obj.scale = (float(t["radius"][k]), float(t["radius"][k]), float(t["height"][k]))
            obj.parent = parent
            bpy.context.scene.collection.objects.link(obj)
            objects.append(obj)
        self.write(objects, f"{kind}_{part}", part, export_texcoords=False, export_normals=True, export_gpu_instances=True, export_vertex_color="MATERIAL")
        woods.to_cards(self.out / f"{kind}_{part}_{self.name}.glb")


def arguments() -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", type=Path, help="a trial: models and entries go into this folder")
    ap.add_argument("--stretch", nargs="*", help="where the stretches begin; all of them without it")
    return ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])


def main() -> None:
    args = arguments()
    names = args.stretch or sorted((p.stem[5:] for p in DATA.glob("town_*.npz")), key=float)
    names = [n for n in names if len(np.load(DATA / f"picture_{n}.npz")["faces"])]  # s -3000 is all ocean: nothing to build
    for what, script in MADE_BY.items():
        require_fresh([DATA / what.format(n) for n in names], ROOT / "pipeline" / script, f"pipeline/{script}")
    out, entries = args.to or ROOT / "assets" / "sf" / "far_world", args.to or ROOT / "assets" / "sf" / "models.d"
    out.mkdir(parents=True, exist_ok=True)
    for name in names:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        plain = {k: red.material(m, c if max(c) <= 1 else tuple(map(float, city.linear(np.array(c))))) for k, (m, c) in SURFACES.items()}
        wall = city.material()
        near_tree, far_tree = woods.tree_mesh(*woods.FAR_TREE, trunk=True), woods.tree_mesh(*woods.SKIRT_TREE, trunk=False)
        stretch = Stretch(name, out, entries)
        stretch.ground()
        for part in PARTS:
            stretch.roads(part, plain)
            stretch.houses(part, wall)
            stretch.trees(part, "trees", near_tree)
            stretch.trees(part, "trees_far", far_tree)


if __name__ == "__main__":
    main()
