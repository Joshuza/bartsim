"""Build the 115 kV power lines beside the Millbrae leg and the SFO junction: lattice towers, the tall steel
poles among the flyovers, and their wires.

    /Applications/Blender.app/Contents/MacOS/Blender --background \
        --python blender/build_power_lines.py -- [--out FOLDER]

pipeline/power_lines.py gives the towers' places and heights (data/open_air/power_lines.json). The file holds one tower,
one pole and one span of wire; every other one is a copy, which the game draws as instances.

[CABCAM] north 11.8 s and 14.8 s: lattice towers with wires on the horizon, and pale tall poles close on the right.
[LIDAR] the heights. [OSM] two circuits of three wires to a line. [ASSUMED] the arms' sizes and the wires' sag, as usual
for lines of this voltage.
Frames: x east, y north, z up (NAVD88 metres), as every model of the line.
Writes assets/sf/open_air/power_lines.glb and assets/sf/models.d/open_air_power_lines.json.
"""
from __future__ import annotations

import json
import math
import struct
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_above_ground import material  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
PLAN = ROOT / "data" / "open_air" / "power_lines.json"
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

TOWER_M, POLE_M = 27.0, 41.0  # the heights the two models are drawn at; a copy is scaled to its own
POLE_FROM_M = 38.0  # taller ones are the poles
WAIST = 0.62  # where the lattice stops narrowing, as a part of the height
FOOT_HALF, WAIST_HALF, HEAD_HALF = 2.7, 0.75, 0.45
PANELS = (0.0, 0.2, 0.36, 0.5, 0.62, 0.72, 0.82, 0.93)  # the levels its crossed bars run between
LEG_M, BAR_M = 0.2, 0.1
ARMS = ((0.66, 3.1), (0.79, 3.6), (0.92, 3.0))  # (part of the height, m out from the middle) of the three pairs of arms
HANG_M = 1.3  # the insulators
POLE_FOOT_R, POLE_HEAD_R, POLE_SIDES = 0.75, 0.3, 10
WIRE_M = 0.06  # twice the real one, so a screen still shows it
SAG = 0.028  # of the span
WIRE_SAG_M = 6.0  # the sag of a usual span, for how thick a copy is drawn
WIRE_PARTS = 10
CLEAR_M = 8.0  # the wires pass at least this far over the rail


def log(*a: object) -> None:
    print("[power_lines]", *a, flush=True)


class Shape:
    """Points and faces of one material."""

    def __init__(self, name: str, colour: tuple, rough: float, metal: float = 0.0) -> None:
        self.name, self.points, self.faces = name, [], []
        self.material = material(f"{name}_look", colour=colour, rough=rough, metal=metal, double=True)

    def add(self, points, faces) -> None:
        first = len(self.points)
        self.points += [tuple(map(float, p)) for p in points]
        self.faces += [[first + k for k in face] for face in faces]

    def mesh(self) -> bpy.types.Mesh:
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.points, [], self.faces)
        mesh.materials.append(self.material)
        mesh.shade_smooth()
        mesh.set_sharp_from_angle(angle=math.radians(50))
        return mesh


def bar(b: Shape, a, c, wide: float) -> None:
    """A three-sided bar from a to c."""
    a, c = np.array(a, float), np.array(c, float)
    along = (c - a) / np.linalg.norm(c - a)
    side = np.cross(along, (0.0, 0.0, 1.0) if abs(along[2]) < 0.9 else (1.0, 0.0, 0.0))
    side /= np.linalg.norm(side)
    up = np.cross(along, side)
    ring = [wide / 2 * (math.cos(t) * side + math.sin(t) * up) for t in (0.0, 2 * math.pi / 3, 4 * math.pi / 3)]
    b.add([end + r for end in (a, c) for r in ring], [(k, (k + 1) % 3, 3 + (k + 1) % 3, 3 + k) for k in range(3)])


def half_at(part: float) -> float:
    """Half the lattice's width at a part of its height."""
    if part < WAIST:
        return FOOT_HALF + (WAIST_HALF - FOOT_HALF) * part / WAIST
    return WAIST_HALF + (HEAD_HALF - WAIST_HALF) * (part - WAIST) / (PANELS[-1] - WAIST)


def lattice() -> Shape:
    """The tower at its foot, its arms along x."""
    b = Shape("power_tower", (0.27, 0.29, 0.3), 0.6, 0.3)
    corner = lambda part, k: (half_at(part) * (1, 1, -1, -1)[k % 4], half_at(part) * (1, -1, -1, 1)[k % 4], part * TOWER_M)  # noqa: E731
    for k in range(4):
        for low, high in ((0.0, WAIST), (WAIST, PANELS[-1])):
            bar(b, corner(low, k), corner(high, k), LEG_M)
        bar(b, corner(PANELS[-1], k), (0, 0, TOWER_M), BAR_M)
        for low, high in zip(PANELS, PANELS[1:]):
            bar(b, corner(low, k), corner(high, k + 1), BAR_M)
            bar(b, corner(low, k + 1), corner(high, k), BAR_M)
            bar(b, corner(high, k), corner(high, k + 1), BAR_M)
    for part, out in ARMS:
        for side in (-1, 1):
            tip, wide = (side * out, 0.0, part * TOWER_M), half_at(part)
            for y in (-wide, wide):
                bar(b, (side * wide, y, part * TOWER_M), tip, BAR_M)
            bar(b, (side * half_at(part), 0.0, part * TOWER_M + 1.3), tip, BAR_M)
            bar(b, tip, (tip[0], 0.0, tip[2] - HANG_M), 0.2)
    return b


def pole() -> Shape:
    """The steel pole at its foot, its arms along x."""
    b = Shape("power_pole", (0.5, 0.51, 0.5), 0.55, 0.2)
    turn = np.linspace(0, 2 * math.pi, POLE_SIDES, endpoint=False)
    ring = lambda r, z: np.column_stack([r * np.cos(turn), r * np.sin(turn), np.full(POLE_SIDES, z)])  # noqa: E731
    n = POLE_SIDES
    b.add([*ring(POLE_FOOT_R, 0.0), *ring(POLE_HEAD_R, POLE_M)], [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)])
    for part, out in ARMS:
        for side in (-1, 1):
            tip = (side * out, 0.0, part * POLE_M)
            bar(b, (0.0, 0.0, part * POLE_M - 0.5), tip, 0.28)
            bar(b, tip, (tip[0], 0.0, tip[2] - HANG_M), 0.2)
    return b


def wire() -> Shape:
    """A metre of span that hangs a metre, a flat strip and an upright one: a copy is
    stretched along x by the span and along z by its sag."""
    b = Shape("power_wire", (0.1, 0.1, 0.105), 0.7)
    x = np.linspace(0, 1, WIRE_PARTS + 1)
    h = WIRE_M / 2
    for across, drop in ((h, 0.0), (0.0, WIRE_M / WIRE_SAG_M)):
        ends = [(a, side * across, 4 * a * (a - 1) + side * drop / 2) for a in x for side in (-1, 1)]
        b.add(ends, [(2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2) for k in range(WIRE_PARTS)])
    return b


def across(plan: dict) -> list[np.ndarray]:
    """Which way each tower's arms point: square to the mean of its wires, the same side all along a line."""
    xy = np.array([(t["x"], t["y"]) for t in plan["towers"]])
    out = []
    for k in range(len(xy)):
        runs = [(xy[b] - xy[a]) * (1 if plan["towers"][a]["s"] < plan["towers"][b]["s"] else -1) for a, b in plan["spans"] if k in (a, b)]
        run = sum((r / np.linalg.norm(r) for r in runs), np.zeros(2)) if runs else np.array([0.0, 1.0])
        out.append(np.array([run[1], -run[0]]) / np.linalg.norm(run))
    return out


def hooks(tower: dict, arm: np.ndarray) -> list[np.ndarray]:
    """Where the six wires and the one over them hang."""
    drawn = POLE_M if tower["height"] > POLE_FROM_M else TOWER_M
    scale = tower["height"] / drawn
    foot = np.array([tower["x"], tower["y"], tower["ground"]])
    at = lambda out, up: foot + scale * np.array([*(out * arm), up])  # noqa: E731
    return [at(side * out, part * drawn - HANG_M) for part, out in ARMS for side in (-1, 1)] + [at(0.0, drawn)]


def wires(plan: dict) -> list[tuple[np.ndarray, np.ndarray]]:
    """Both ends of every wire. Going from tower to tower the arms keep their sides, so no two wires cross."""
    hung = [hooks(t, arm) for t, arm in zip(plan["towers"], across(plan))]
    out = []
    for a, b in plan["spans"]:
        swap = (across(plan)[a] @ across(plan)[b]) < 0  # the arms of b are numbered the other way round
        far = [hung[b][k ^ 1] if swap and k < 6 else hung[b][k] for k in range(7)]
        out += list(zip(hung[a], far))
    return out


def check(plan: dict) -> None:
    """Every wire passes well over the rails of our track where it crosses them."""
    track = np.array(json.loads((SF / "centerline_red.json").read_text())["points"], float)[:, 1:4]
    low = math.inf
    for a, c in wires(plan):
        t = np.linspace(0, 1, 60)[:, None]
        p = a + (c - a) * t + np.array([0, 0, 1.0]) * SAG * np.linalg.norm(c - a) * 4 * t * (t - 1)
        apart = np.hypot(p[:, None, 0] - track[None, :, 0], p[:, None, 1] - track[None, :, 1])
        near = apart.min(1) < 6.0
        if near.any():
            low = min(low, float((p[near, 2] - track[apart[near].argmin(1), 2]).min()))
    log(f"the lowest wire over our track passes {low:.1f} m over the rail")
    assert low > CLEAR_M, "a wire hangs too low over the track"


def copies(name: str, mesh: bpy.types.Mesh, places: list[Matrix], origin: Vector) -> int:
    """One mesh at many places, under an Empty, which the exporter writes as instances."""
    holder = bpy.data.objects.new(name, None)
    holder.location = origin
    bpy.context.scene.collection.objects.link(holder)
    for place in places:
        copy = bpy.data.objects.new(f"{name}_copy", mesh)
        copy.parent = holder
        copy.matrix_local = Matrix.Translation(-origin) @ place
        bpy.context.scene.collection.objects.link(copy)
    return len(places)


def standing(tower: dict, arm: np.ndarray, drawn: float) -> Matrix:
    return (Matrix.Translation((tower["x"], tower["y"], tower["ground"])) @ Matrix.Rotation(math.atan2(arm[1], arm[0]), 4, "Z")
            @ Matrix.Scale(tower["height"] / drawn, 4))


def hanging(a: np.ndarray, c: np.ndarray) -> Matrix:
    run, long = c - a, float(np.linalg.norm(c - a))
    return Matrix.Translation(a.tolist()) @ Vector(run).to_track_quat("X", "Z").to_matrix().to_4x4() @ Matrix.Diagonal((long, 1.0, SAG * long, 1.0))


def export(out: Path | None, plan: dict, count: int) -> None:
    glb = (out or SF / "open_air") / "power_lines.glb"
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", export_yup=True, export_texcoords=False, export_gpu_instances=True,
                              export_animations=False)
    raw = glb.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    drawn = sum(gltf["accessors"][n["extensions"]["EXT_mesh_gpu_instancing"]["attributes"]["TRANSLATION"]]["count"]
                for n in gltf["nodes"] if "EXT_mesh_gpu_instancing" in n.get("extensions", {}))
    assert drawn == count, f"{drawn} of the {count} copies are instances"
    s = [t["s"] for t in plan["towers"]]
    entry = {"url": f"sf/open_air/{glb.name}", "kind": "above_ground", "route": "red", "name": "Power lines by the Millbrae leg and SFO",
             "s0": min(s), "s1": max(s)}
    ((out or SF / "models.d") / "open_air_power_lines.json").write_text(json.dumps(entry, indent=1) + "\n")
    log(f"{count} copies, {len(raw) / 1e3:.0f} kB")


def main() -> None:
    out = Path(ARGS[ARGS.index("--out") + 1]).resolve() if "--out" in ARGS else None
    plan = json.loads(PLAN.read_text())
    check(plan)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    stood = list(zip(plan["towers"], across(plan)))
    origin = Vector(np.mean([(t["x"], t["y"], t["ground"]) for t in plan["towers"]], axis=0).tolist())
    count = copies("power_towers", lattice().mesh(), [standing(t, a, TOWER_M) for t, a in stood if t["height"] <= POLE_FROM_M], origin)
    count += copies("power_poles", pole().mesh(), [standing(t, a, POLE_M) for t, a in stood if t["height"] > POLE_FROM_M], origin)
    count += copies("power_wires", wire().mesh(), [hanging(a, c) for a, c in wires(plan)], origin)
    export(out, plan, count)


if __name__ == "__main__":
    main()
