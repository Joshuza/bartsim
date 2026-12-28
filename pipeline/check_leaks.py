"""Find holes in an underground station: places where a line of sight from the track or the platform passes between the
walls and meets nothing. The game shows black there. sim/scripts/leak-check.mjs asks the same of the running
game; this one needs no browser and reads the models as they are listed in assets/sf/models.json.

  Blender --background --python pipeline/check_leaks.py -- "San Bruno" [TRIAL.glb] [--step 10] [--rays 4000]

A trial model takes the place of the live one. Surfaces drawn from one side only are looked through from behind, as in the
game. Prints, for each stretch of track and side, how many of the lines got out and where the surface next to the hole is
(s along the line, l to the left of the track, u over the rail).
"""
from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from types import ModuleType

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
sys.modules.setdefault("shapely", ModuleType("shapely"))  # check_flicker wants it for overlaps; Blender has none, and only read() is used here
EYES = ((0.0, 2.5), (0.0, 4.2))  # l and u over the rail: the cab, and the outside camera over the track
NEAR_M = 60.0  # models this far past the station's ends are loaded too
GOLDEN = math.pi * (3 - math.sqrt(5))


def directions(n: int) -> np.ndarray:
    """n directions spread evenly over the sphere."""
    y = 1 - 2 * (np.arange(n) + 0.5) / n
    r, a = np.sqrt(1 - y * y), GOLDEN * np.arange(n)
    return np.stack([r * np.cos(a), y, r * np.sin(a)], 1)


def listed(name: str, trial: Path | None) -> tuple[list[Path], float, float]:
    models = json.loads((ROOT / "assets/sf/models.json").read_text())
    models = [m for m in (models["models"] if isinstance(models, dict) else models) if m.get("route", "red") == "red"]
    here = next(m for m in models if m["kind"] == "station" and m.get("name") == name)
    s0, s1 = here["s0"], here["s1"]
    files = [ROOT / "assets" / m["url"] for m in models if m["kind"] in ("station", "tunnel", "track") and m is not here
             and m.get("s0", 1e9) < s1 + NEAR_M and m.get("s1", -1e9) > s0 - NEAR_M]
    return [trial or ROOT / "assets" / here["url"], *files], s0, s1


def solid(files: list[Path]):
    """One search tree of every triangle, and whether each is drawn from both sides."""
    from check_flicker import read
    from mathutils.bvhtree import BVHTree
    corners, both = [], []
    for f in files:
        tris, which, materials, _ = read(f)
        corners.append(tris)
        both.append(np.array([two for _, two in materials])[which])
    corners = np.concatenate(corners)
    centre = corners[0, 0].copy()
    points = (corners - centre).reshape(-1, 3)
    return BVHTree.FromPolygons(points.tolist(), np.arange(len(points)).reshape(-1, 3).tolist()), np.concatenate(both), centre


def look(tree, both, eye, way, far: float = 4000.0):
    """Distance to the first surface the game would draw, or None."""
    gone = 0.0
    for _ in range(40):
        place, normal, face, d = tree.ray_cast(eye + way * gone, way, far)
        if place is None:
            return None
        gone += d
        if both[face] or normal.dot(way) < 0:
            return gone
        gone += 1e-3
    return gone


def main() -> None:
    from mathutils import Vector
    args = sys.argv[sys.argv.index("--") + 1:]
    value = lambda flag, default: float(args[args.index(flag) + 1]) if flag in args else default  # noqa: E731
    trial = Path(args[1]).resolve() if len(args) > 1 and args[1].endswith(".glb") else None
    files, s0, s1 = listed(args[0], trial)
    tree, both, centre = solid(files)
    line = np.array([p[:4] for p in json.loads((ROOT / "assets/sf/centerline_red.json").read_text())["points"]], float)
    line[:, 2] *= -1  # the file counts north, the models count z the other way
    at = lambda s: np.array([np.interp(s, line[:, 0], line[:, k]) for k in (1, 2, 3)])  # noqa: E731
    ways = directions(int(value("--rays", 4000)))
    total, out = 0, defaultdict(list)
    for s in np.arange(s0 + 5.0, s1 - 4.0, value("--step", 10.0)):
        x, z, h = at(s)
        ahead = at(s + 1.0)[:2] - at(s - 1.0)[:2]
        ahead /= np.linalg.norm(ahead)
        left = np.array([ahead[1], -ahead[0]])  # as in the look scripts: x + hz l, z - hx l
        for l, u in EYES:
            eye = np.array([x + left[0] * l, h + u, z + left[1] * l])
            e = Vector(eye - centre)
            for w in ways:
                total += 1
                if look(tree, both, e, Vector(w)) is not None:
                    continue
                beside = [d for d in (look(tree, both, e, Vector(w + np.random.normal(0, 0.03, 3)).normalized()) for _ in range(8)) if d]
                p = eye + w * (min(beside) if beside else 5.0)
                rel = np.array([p[0] - x, p[2] - z])
                out[(round((s + rel @ ahead) / 5) * 5, round(float(rel @ left)), round(float(p[1] - h)))].append(s)
    lost = sum(map(len, out.values()))
    print(f"[leaks] {args[0]}: {lost} of {total} lines of sight meet nothing ({lost / total:.2%})")
    for (s, l, u), eyes in sorted(out.items(), key=lambda kv: -len(kv[1]))[:14]:
        print(f"[leaks]   {len(eyes):4d} past s {s:.0f} l {l:+d} u {u:+d}, seen from s {min(eyes):.0f} to {max(eyes):.0f}")


main()
