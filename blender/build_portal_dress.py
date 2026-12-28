"""Build the details of the tunnel mouths' faces from pipeline/portal_dress.py's plan: the cast surround round
each opening with its upper corners cut off, the coping along the top, the pipe railing on it and a downpipe.

Run headless, through the build slot:
  /Applications/Blender.app/Contents/MacOS/Blender --background \
      --python blender/build_portal_dress.py -- (--install | --out FOLDER) [--plan data/red_line/portal_dress.json]
  Blender --background --python blender/build_portal_dress.py -- --check

Reads  data/red_line/portal_dress.json and assets/sf/centerline_red.json.
Writes assets/sf/portals/portals_s<first mouth>.glb, one for each group of mouths near each other, and their
assets/sf/models.d/portals_s<first mouth>.json entries (only with --install).
Frames: x east, y north, z up, as every model of the line. A face's own frame is (left, up, out) about our track at the mouth,
out pointing to the open air; pipeline/portal_dress.py plans in it.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from out_folder import out_folder  # noqa: E402
from tunnel_materials import HEADWALL_TILE_M, headwall_material, principled  # noqa: E402
from build_above_ground import material  # noqa: E402
import wall_ivy  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LIVE = ROOT / "assets" / "sf" / "portals"
MODELS_D = ROOT / "assets" / "sf" / "models.d"
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
PLAN = Path(ARGS[ARGS.index("--plan") + 1]) if "--plan" in ARGS else ROOT / "data" / "red_line" / "portal_dress.json"
GROUP_M = 600.0  # mouths nearer than this go into one file
REACH_M = 150.0  # a file is loaded this far either side of its mouths
PALE_S = (-4780.0, 0.0)  # the faces here are pale (build_red_tunnels.py PALE_HEADWALLS)
TUBE_SIDES = 8
IVY_TAPER_M = 1.5  # a clump thins out over this length at each end
IVY_PNG = ROOT / "data" / "above_ground" / "tex" / "ivy.png"  # pipeline/drawn_nature.py, as the open-air walls' ivy


def log(*a: object) -> None:
    print("[portals]", *a, flush=True)


def mouth_frame(points: np.ndarray, s: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Our track's point at s, its heading in plan and its left, as plates.py reads the faces."""
    i = int(np.clip(np.searchsorted(points[:, 0], s), 3, len(points) - 4))
    at = points[i - 1, 1:4] + (s - points[i - 1, 0]) / (points[i, 0] - points[i - 1, 0]) * (points[i, 1:4] - points[i - 1, 1:4])
    d = (points[i + 3, 1:4] - points[i - 3, 1:4])[:2]
    t = np.array([*(d / np.linalg.norm(d)), 0.0])
    return at, t, np.array([-t[1], t[0], 0.0])


def materials(pale: bool) -> dict[str, bpy.types.Material]:
    """Concrete as the faces have it, galvanized pipe for the railing, dark iron for the downpipe."""
    name, picture = ("tunnel_headwall_pale_dress", "headwall_pale.jpg") if pale else ("tunnel_headwall_dress", "wall_concrete.jpg")
    concrete = bpy.data.materials.get(name) or headwall_material(name, picture)
    out = {"concrete": concrete, "coping": concrete,
           "ivy": bpy.data.materials.get("portal_ivy") or material("portal_ivy", image=IVY_PNG, rough=0.8, alpha_clip=True, double=True)}
    for key, colour, metal, rough in (("rail", (0.42, 0.43, 0.42), 0.6, 0.45), ("drain", (0.07, 0.07, 0.07), 0.3, 0.6)):
        mat = bpy.data.materials.get(f"portal_{key}") or bpy.data.materials.new(f"portal_{key}")
        bsdf = principled(mat)
        bsdf.inputs["Base Color"].default_value = (*colour, 1.0)
        bsdf.inputs["Metallic"].default_value = metal
        bsdf.inputs["Roughness"].default_value = rough
        out[key] = mat
    return out


def tube(a: np.ndarray, b: np.ndarray, r: float) -> tuple[np.ndarray, list[tuple[int, ...]]]:
    """An open prism of TUBE_SIDES sides from a to b (face frame)."""
    axis = (b - a) / np.linalg.norm(b - a)
    side = np.cross(axis, [0.0, 0.0, 1.0] if abs(axis[2]) < 0.9 else [1.0, 0.0, 0.0])
    side /= np.linalg.norm(side)
    other = np.cross(axis, side)
    ang = np.linspace(0, 2 * np.pi, TUBE_SIDES, endpoint=False)
    ring = r * (np.outer(np.cos(ang), side) + np.outer(np.sin(ang), other))
    n = TUBE_SIDES
    return np.vstack([a + ring, b + ring]), [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)]


def face_object(name: str, face: dict, origin: np.ndarray, axes: np.ndarray, mats: dict) -> bpy.types.Object:
    """One face's pieces as one mesh, set where the face stands. axes: rows left, up, out in the world."""
    verts, faces, slots, uvs = [], [], [], []
    keys = list(mats)
    for key, tris in face["parts"].items():
        for t in tris:
            p = np.asarray(t, float)
            base = len(verts)
            verts += list(p)
            faces.append((base, base + 1, base + 2))
            slots.append(keys.index(key))
            n = np.cross(p[1] - p[0], p[2] - p[0])
            across = p[:, 2] if abs(n[0]) > max(abs(n[1]), abs(n[2])) else p[:, 0]  # a side wall's picture runs along out
            uvs += [(u / HEADWALL_TILE_M, v / HEADWALL_TILE_M) for u, v in zip(across, p[:, 1])]
    for key, pipes in face["tubes"].items():
        for pipe in pipes:
            v, q = tube(np.asarray(pipe["a"], float), np.asarray(pipe["b"], float), pipe["r"])
            base = len(verts)
            verts += list(v)
            for f in q:
                faces.append(tuple(base + k for k in f))
                slots.append(keys.index(key))
                uvs += [(0.0, 0.0)] * len(f)
    for corners, uv in hanging(face.get("ivy")):
        base = len(verts)
        verts += list(corners)
        faces.append(tuple(range(base, base + len(corners))))
        slots.append(keys.index("ivy"))
        uvs += uv
    world = np.asarray(verts) @ axes  # (left, up, out) to east, north, up, about the face
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(world.tolist(), [], faces)
    for mat in mats.values():
        mesh.materials.append(mat)
    mesh.polygons.foreach_set("material_index", slots)
    mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", np.asarray(uvs, float).ravel())
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = origin.tolist()
    bpy.context.scene.collection.objects.link(obj)
    return obj


class Sheets:
    """What blender/wall_ivy.py draws, kept as quads in the face's frame: it works in (x, y) plan with z up, here (left, out, up)."""

    def __init__(self) -> None:
        self.points: list[np.ndarray] = []
        self.quads: list[tuple[list[int], list]] = []
        self.count = 0

    def add_verts(self, v: np.ndarray) -> int:
        self.points.append(np.asarray(v, float))
        self.count += len(v)
        return self.count - len(v)

    def face(self, corners, mat, uv) -> None:  # noqa: ANN001
        self.quads.append((list(corners), [tuple(map(float, q)) for q in uv]))


def hanging(ivy: dict | None) -> list[tuple[np.ndarray, list]]:
    """The ivy over a face's coping as (corners in (left, up, out), their uv), from the plan's runs."""
    if not ivy or not ivy["runs"]:
        return []
    lo, hi = min(r[1] for r in ivy["runs"]), max(r[2] for r in ivy["runs"])
    s = np.linspace(lo, hi, max(2, int((hi - lo) / 0.25) + 1))
    n = len(s)
    sink, taper = Sheets(), wall_ivy.TAPER_M
    wall_ivy.TAPER_M = IVY_TAPER_M  # a wall's clumps run tens of metres; these few, and would thin out all along
    try:
        wall_ivy.ivy(sink, "left", s, np.column_stack([s, np.full(n, ivy["front"])]), np.full(n, ivy["top"]),
                     np.tile([0.0, -1.0], (n, 1)), None, runs=[tuple(r) for r in ivy["runs"]])  # away from the open air: into the hill
    finally:
        wall_ivy.TAPER_M = taper
    pts = np.vstack(sink.points)[:, [0, 2, 1]] if sink.points else np.zeros((0, 3))
    return [(pts[c], uv) for c, uv in sink.quads]


def groups(keys: list[float]) -> list[list[float]]:
    out: list[list[float]] = []
    for s in sorted(keys):
        if out and s - out[-1][-1] < GROUP_M:
            out[-1].append(s)
        else:
            out.append([s])
    return out


def build(plan: dict, points: np.ndarray) -> list[tuple[list[bpy.types.Object], float, float]]:
    by_s = {float(k): v for k, v in plan.items()}
    built = []
    for group in groups(list(by_s)):
        objs = []
        for s in group:
            at, t, left = mouth_frame(points, s)
            mats = materials(PALE_S[0] <= s <= PALE_S[1])
            for k, face in enumerate(by_s[s]):
                # the face stands at along + tilt * left + lean * up (plates.py fits it); up keeps its height in metres
                tilt, lean = face.get("tilt", 0.0), face.get("lean", 0.0)
                across = (left + tilt * t) / np.hypot(1.0, tilt)
                axes = np.vstack([across, np.array([0.0, 0.0, 1.0]) + lean * t, face["out"] * (t - tilt * left) / np.hypot(1.0, tilt)])
                objs.append(face_object(f"portal_{s:.0f}_{k}", face, at + t * face["along"], axes, mats))
        built.append((objs, group[0] - REACH_M, group[-1] + REACH_M))
    return built


def export(objs: list[bpy.types.Object], s0: float, s1: float) -> None:
    path = out_folder(ARGS, LIVE) / f"portals_s{round(s0 + REACH_M):05d}.glb"
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    wanted = dict(filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_texcoords=True,
                  export_normals=True, export_materials="EXPORT", export_image_format="AUTO", export_jpeg_quality=85,
                  export_extras=True, export_apply=False, export_cameras=False, export_lights=False, export_animations=False)
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})
    if "--install" in ARGS:
        entry = {"url": f"sf/portals/{path.name}", "kind": "above_ground", "route": "red",
                 "name": f"Tunnel mouths' coping, surrounds and railings, s {s0:.0f} to {s1:.0f}", "s0": round(s0, 1), "s1": round(s1, 1)}
        (MODELS_D / f"{path.stem}.json").write_text(json.dumps(entry, indent=1) + "\n")
    log(f"wrote {path} ({path.stat().st_size / 1e3:.0f} KB)")


def check() -> None:
    """A face whose out runs along +x: its surround's front stands at +x, and a tube has TUBE_SIDES quads."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    face = {"along": 0.0, "out": 1, "parts": {"concrete": [[[0, 0, 0.3], [1, 0, 0.3], [0, 1, 0.3]]], "coping": []},
            "tubes": {"rail": [{"a": [0, 0, 0], "b": [0, 1, 0], "r": 0.02}], "drain": []}}
    axes = np.vstack([[0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 0.0, 0.0]])
    obj = face_object("check", face, np.zeros(3), axes, materials(False))
    co = np.array([v.co[:] for v in obj.data.vertices])
    assert np.allclose(co[:3, 0], 0.3) and len(obj.data.polygons) == 1 + TUBE_SIDES, co
    assert groups([1.0, 300.0, 1200.0]) == [[1.0, 300.0], [1200.0]]
    sheets = hanging({"runs": [["left", 0.0, 4.0, 1.0, 0.3, 0.4]], "front": 0.25, "top": 6.75})
    pts = np.vstack([c for c, _ in sheets])
    assert sheets and pts[:, 1].min() >= 6.75 - 1.0 - 1e-6 and pts[:, 2].max() <= 0.25 + wall_ivy.FACE_M + 0.3 + 1e-6, "it hangs down the front"
    assert pts[:, 2].min() >= 0.25 - wall_ivy.BACK_M - 1e-6 and 0.0 <= pts[:, 0].min() and pts[:, 0].max() <= 4.0, "from the coping's top, inside its run"
    log("checks pass")


def main() -> None:
    if "--check" in ARGS:
        check()
        return
    out_folder(ARGS, LIVE)  # refuse before building when neither --install nor --out is given
    bpy.ops.wm.read_factory_settings(use_empty=True)
    plan = json.loads(PLAN.read_text())
    points = np.array([q[:4] for q in json.loads((ROOT / "assets/sf/centerline_red.json").read_text())["points"]], float)
    for objs, s0, s1 in build(plan, points):
        export(objs, s0, s1)


if __name__ == "__main__":
    main()
