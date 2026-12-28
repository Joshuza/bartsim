"""Build the wooden power poles and overhead wires along the streets that cross under the line: south of El
Cerrito Plaza, where they pass over our aerial track, and before Richmond.

    /Applications/Blender.app/Contents/MacOS/Blender --background \
        --python blender/build_street_wires.py -- [--plan FILE] [--out FOLDER]

pipeline/street_wires.py measures the poles and the levels of their wires (data/open_air/street_wires.json). Each place is one
model of its own with one pole, one crossarm and one span of wire; every other one is a copy, which the game draws as
instances.

[LIDAR] places, heights and wire levels. [CABCAM] north 404 to 408 s and 436 to 441 s: brown poles with two or three
crossarms. [ASSUMED] the arms' length, the insulators, three wires to an arm and the sag, as usual for street lines.
Frames: x east, y north, z up (NAVD88 metres), as every model of the line.
Writes assets/sf/open_air/street_wires_<place>.glb and assets/sf/models.d/open_air_street_wires_<place>.json.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_power_lines as lines  # noqa: E402

PLAN = lines.ROOT / "data" / "open_air" / "street_wires.json"
NAMES = {"el_cerrito": "Street power lines south of El Cerrito Plaza", "richmond": "Street power lines before Richmond",
         "el_cerrito_north": "Street power lines from El Cerrito Plaza to Del Norte", "del_norte": "Street power lines north of Del Norte"}
POLE_M, FOOT_R, HEAD_R, SIDES, SINK_M = 14.0, 0.19, 0.11, 8, 0.5
ARM_M, ARM_WIDE_M, PIN_M = 2.4, 0.13, 0.25
WIRES_ACROSS = (-1.1, 0.35, 1.1)  # on a crossarm, m from the pole
CABLE_BELOW_M = 9.0  # a lower level is a telephone cable against the pole, with no arm
CABLE_WIDE = 1.6  # times a wire
SAG, SAG_DRAWN_M = 0.018, 0.8  # of the span; the sag the wire is drawn at
OVER_RAIL_M = 6.0  # every wire passes at least this far over a rail; a train is under 4 m tall


def pole() -> lines.Shape:
    b = lines.Shape("street_pole", (0.17, 0.125, 0.09), 0.92)
    turn = np.linspace(0, 2 * math.pi, SIDES, endpoint=False)
    ring = lambda r, z: np.column_stack([r * np.cos(turn), r * np.sin(turn), np.full(SIDES, z)])  # noqa: E731
    b.add([*ring(FOOT_R, 0.0), *ring(HEAD_R, POLE_M)],
          [(k, (k + 1) % SIDES, SIDES + (k + 1) % SIDES, SIDES + k) for k in range(SIDES)] + [tuple(range(SIDES, 2 * SIDES))])
    return b


def crossarm() -> lines.Shape:
    """An arm along x with a pin under each wire, its wires at z 0."""
    b = lines.Shape("street_crossarm", (0.2, 0.155, 0.12), 0.9)
    x, y, low, high = ARM_M / 2, ARM_WIDE_M / 2, -PIN_M - ARM_WIDE_M, -PIN_M
    b.add([(i * x, j * y + 0.14, z) for z in (low, high) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))],
          [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
    for out in WIRES_ACROSS:
        lines.bar(b, (out, 0.14, -PIN_M), (out, 0.0, 0.02), 0.09)
    return b


def facing(plan: dict) -> list[np.ndarray]:
    """Which way each pole's arms point: square to its wires, halfway at a corner."""
    xy = np.array([(p["x"], p["y"]) for p in plan["poles"]])
    out = []
    for k in range(len(xy)):
        runs = [xy[b] - xy[a] for a, b in plan["spans"] if k in (a, b)] or [np.array([1.0, 0.0])]
        runs = [r / np.linalg.norm(r) for r in runs]
        run = sum(r if r @ runs[0] >= 0 else -r for r in runs)
        out.append(np.array([run[1], -run[0]]) / np.linalg.norm(run))
    return out


def wires(plan: dict) -> list[tuple[np.ndarray, np.ndarray, float]]:
    """Both ends and the thickness of every wire. Levels are matched from the top; a level only one pole has ends there. So
    does a lower level that would reach the trains: the lidar shows only the upper wires going over the track."""
    arms, rail, out, low = facing(plan), rails(plan), [], math.inf
    for a, b in plan["spans"]:
        pa, pb = plan["poles"][a], plan["poles"][b]
        same = 1 if arms[a] @ arms[b] >= 0 else -1
        for level, (za, zb) in enumerate(zip(pa["levels"], pb["levels"])):
            cable = min(za, zb) < CABLE_BELOW_M
            middle = [np.array([p["x"], p["y"], p["ground"] + z]) for p, z in ((pa, za), (pb, zb))]
            clear = over_rail(*middle, rail)
            if level and clear < OVER_RAIL_M:
                continue
            low = min(low, clear)
            for side in (0.2,) if cable else WIRES_ACROSS:
                ends = [np.array([p["x"] + arm[0] * o, p["y"] + arm[1] * o, p["ground"] + z])
                        for p, arm, o, z in ((pa, arms[a], side, za), (pb, arms[b], same * side, zb))]
                out.append((*ends, CABLE_WIDE if cable else 1.0))
    lines.log(f"the lowest wire over a track passes {low:.1f} m over the rail")
    assert low > OVER_RAIL_M, "a wire hangs too low over the track"
    return out


def rails(plan: dict) -> np.ndarray:
    """Points of both tracks' rail tops near the place: x, y, z."""
    tracks = [np.array(json.loads((lines.SF / f).read_text())["points"], float)[:, 1:4] for f in ("centerline_red.json", "centerline_red_other.json")]
    points = np.vstack(tracks)
    return points[np.hypot(points[:, 0] - plan["poles"][0]["x"], points[:, 1] - plan["poles"][0]["y"]) < 4000]


def over_rail(a: np.ndarray, c: np.ndarray, rail: np.ndarray) -> float:
    """How far a wire passes over the rails it crosses; infinite when it crosses none."""
    t = np.linspace(0, 1, 60)[:, None]
    p = a + (c - a) * t + np.array([0, 0, 1.0]) * SAG * np.linalg.norm(c - a) * 4 * t * (t - 1)
    apart = np.hypot(p[:, None, 0] - rail[None, :, 0], p[:, None, 1] - rail[None, :, 1])
    near = apart.min(1) < 4.0
    return float((p[near, 2] - rail[apart[near].argmin(1), 2]).min()) if near.any() else math.inf


def standing(p: dict) -> Matrix:
    return Matrix.Translation((p["x"], p["y"], p["ground"] - SINK_M)) @ Matrix.Diagonal((1.0, 1.0, (p["height"] + SINK_M) / POLE_M, 1.0))


def armed(p: dict, arm: np.ndarray, z: float) -> Matrix:
    return Matrix.Translation((p["x"], p["y"], p["ground"] + z)) @ Matrix.Rotation(math.atan2(arm[1], arm[0]), 4, "Z")


def hanging(a: np.ndarray, c: np.ndarray, wide: float) -> Matrix:
    run, long = c - a, float(np.linalg.norm(c - a))
    return (Matrix.Translation(a.tolist()) @ Vector(run).to_track_quat("X", "Z").to_matrix().to_4x4()
            @ Matrix.Diagonal((long, wide, SAG * long, 1.0)))


def build(name: str, plan: dict, out: Path | None) -> None:
    hung = wires(plan)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    poles, arms = plan["poles"], facing(plan)
    origin = Vector(np.mean([(p["x"], p["y"], p["ground"]) for p in poles], axis=0).tolist())
    lines.WIRE_SAG_M = SAG_DRAWN_M
    lines.copies(f"wires_{name}_poles", pole().mesh(), [standing(p) for p in poles], origin)
    lines.copies(f"wires_{name}_arms", crossarm().mesh(),
                 [armed(p, arm, z) for p, arm in zip(poles, arms) for z in p["levels"] if z >= CABLE_BELOW_M], origin)
    lines.copies(f"wires_{name}_spans", lines.wire().mesh(), [hanging(*w) for w in hung], origin)
    glb = (out or lines.SF / "open_air") / f"street_wires_{name}.glb"
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", export_yup=True, export_texcoords=False, export_gpu_instances=True,
                              export_animations=False)
    s = [p["s"] for p in poles]
    entry = {"url": f"sf/open_air/{glb.name}", "kind": "above_ground", "route": "red", "name": NAMES[name], "s0": min(s), "s1": max(s)}
    ((out or lines.SF / "models.d") / f"open_air_street_wires_{name}.json").write_text(json.dumps(entry, indent=1) + "\n")
    lines.log(f"{name}: {len(poles)} poles, {len(plan['spans'])} spans, {len(hung)} wires, {glb.stat().st_size / 1e3:.0f} kB")


def main() -> None:
    args = lines.ARGS
    out = Path(args[args.index("--out") + 1]).resolve() if "--out" in args else None
    source = Path(args[args.index("--plan") + 1]) if "--plan" in args else PLAN
    for name, plan in json.loads(source.read_text()).items():
        build(name, plan, out)


if __name__ == "__main__":
    main()
