"""Put a side track's bed at its own height where it lies in the bed of another track.

Where two tracks run into each other their beds have the same height, so the graphics card cannot tell which one is in
front and the gravel flickers. This gives the later track a depth of its own there, between 0 and 2 cm under its usual
height, rails and all. Never more than 2 cm: the ties stand 3 cm over the gravel, and one track's ties would lie level
with the other's gravel. The depth is flat past both ends of the overlap and then eases out, because a bed only has a
corner every 12 to 26 m on straight track.

  tools/lidar/.venv/bin/python pipeline/shared_beds.py [FOLDER]    changes the plans in FOLDER (default data/red_line/corridor)
  tools/lidar/.venv/bin/python pipeline/shared_beds.py --test      checks itself

Plans that have been through here are marked "beds_apart" and are not changed again. pipeline/flicker_tracks.py checks the
finished models. Needs numpy and scipy.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
CORRIDOR = ROOT / "data" / "red_line" / "corridor"
MAINS = [ROOT / "assets" / "sf" / f"centerline_{name}.json" for name in ("red", "red_other")]
DEPTHS_M = (0.010, 0.020, 0.0, 0.015, 0.005)  # tried in this order
MOST_M = 0.021  # a track lies at most this far under its usual height, at a switch into a Red track (red_corridor_tracks.py)
CROSSOVER_M = 0.020  # the finished crossover models lie this far under their plans
APART_M = 0.0045  # beds nearer than this in height flicker; the packed web copies are good to 3.5 mm
TIES_M = (0.026, 0.055)  # as far apart as this, one track's ties or fasteners meet the other's bed
BED_M, SLAB_M = 3.6, 4.3  # centre to centre, two gravel beds and two concrete slabs meet
FLAT_M, EASE_M, STEP_M = 26.0, 10.0, 0.5
# Measured on the finished models these lie clear of their neighbours already; any other depth made it worse
KEEP = ("track_09", "track_20", "track_xo39", "track_xo40", "track_xo1572a", "track_xo1572b", "track_xo1583b", "track_xo2087b")
MARK = "beds_apart"


def dense(points: np.ndarray, *more: np.ndarray) -> np.ndarray:
    """east, north, height and more values per point, every STEP_M along the track."""
    along = np.r_[0.0, np.cumsum(np.hypot(*np.diff(points[:, 1:3], axis=0).T))]
    s = np.arange(0.0, along[-1] + STEP_M / 2, STEP_M)
    return np.column_stack([np.interp(s, along, v) for v in (points[:, 1], points[:, 2], points[:, 3], *more)])


def meetings(line: np.ndarray, reach: np.ndarray, laid: list) -> list[tuple[np.ndarray, np.ndarray]]:
    """For each track already laid that this one meets: where, and its height there."""
    out = []
    for tree, known in laid:
        gap, i = tree.query(line[:, :2])
        near = (gap < reach) & (np.abs(line[:, 2] - known[i, 2]) < 0.1)
        if near.any():
            out.append((near, known[i, 2]))
    return out


def clash(height: np.ndarray, met: list[tuple[np.ndarray, np.ndarray]]) -> np.ndarray:
    """At each place, how many of the other tracks have something level with this one at these heights."""
    count = np.zeros(len(height))
    for near, other in met:
        apart = np.abs(height - other)
        count += near & ((apart < APART_M) | ((apart > TIES_M[0]) & (apart < TIES_M[1])))
    return count


def runs(marked: np.ndarray, join: int) -> list[tuple[int, int]]:
    """First and last index of each stretch that is marked, those nearer than `join` taken as one."""
    at = np.flatnonzero(marked)
    if not len(at):
        return []
    cut = np.flatnonzero(np.diff(at) > join)
    return list(zip(at[np.r_[0, cut + 1]].tolist(), at[np.r_[cut, len(at) - 1]].tolist()))


def lay(line: np.ndarray, reach: np.ndarray, laid: list) -> np.ndarray:
    """The heights of a track (east, north, height, depth it already has) that keep it apart from those already laid."""
    met, height, usual = meetings(line, reach, laid), line[:, 2], line[:, 2] + line[:, 3]
    index = np.arange(len(line)) * STEP_M
    for a, b in runs(clash(height, met) > 0, int(2 * (FLAT_M + EASE_M) / STEP_M)):
        share = np.clip(1.0 + (FLAT_M - np.maximum(index[a] - index, index - index[b])) / EASE_M, 0.0, 1.0)
        tries = [height] + [height + share * (usual - depth - height) for depth in DEPTHS_M]
        height = min(tries, key=lambda t: clash(t, met)[share > 0].sum())  # noqa: B023  the first of the best
    return height


def lower(folder: Path) -> list[str]:
    """Change the plans of the folder in place; the names of those that moved."""
    order = lambda f: (f.stem.startswith("track_xo"), f.stem)  # a crossover gives way to the track it leaves  # noqa: E731
    files = [f for f in sorted(folder.glob("track_*.json"), key=order) if f.stem[6].isdigit() or f.stem.startswith("track_xo")]
    plans = {f.stem: json.loads(f.read_text()) for f in files}
    marked = [MARK in p for p in plans.values()]
    if all(marked):
        return []
    if any(marked):
        raise SystemExit("some of these plans have been changed and some have not: write them all anew first")
    red = np.array(json.loads(MAINS[0].read_text())["points"])
    laid, moved = [], []
    for main in MAINS:
        line = dense(np.array(json.loads(main.read_text())["points"]))
        laid.append((cKDTree(line[:, :2]), line))
    for name, plan in plans.items():
        points, under = np.array(plan["points"]), CROSSOVER_M * name.startswith("track_xo")
        points[:, 3] -= under
        depth = np.interp(points[:, 4], red[:, 0], red[:, 3]) - points[:, 3]
        depth = np.where((depth > 0) & (depth < MOST_M), depth, 0.0)
        bridge = np.any([(points[:, 0] >= g["s0"]) & (points[:, 0] <= g["s1"]) for g in plan["segments"] if g["kind"] == "bridge"] or [points[:, 0] < 0], axis=0)
        line = dense(points, depth, np.where(bridge, SLAB_M, BED_M))
        height = line[:, 2] if name in KEEP else lay(line, line[:, 4], laid)
        shift = height - line[:, 2]
        line[:, 2] = height
        laid.append((cKDTree(line[:, :2]), line))
        at = cKDTree(line[:, :2]).query(points[:, 1:3])[1]
        new = {**plan, MARK: True, "points": [[*p[:3], round(p[3] + float(d), 3), *p[4:]] for p, d in zip(plan["points"], shift[at])]}
        (folder / f"{name}.json").write_text(json.dumps(new, separators=(",", ":")) + "\n")
        if np.abs(shift).max() > 1e-6:
            moved.append(name)
    return moved


def test() -> None:
    s = np.arange(0.0, 301.0, 2.0)
    track = lambda l, up: dense(np.column_stack([s, s, np.broadcast_to(l, s.shape), np.full(len(s), up), s]), np.zeros(len(s)))  # noqa: E731
    reach, laid = None, []
    lines = {"a": track(0.0, 5.0), "b": track(np.maximum(s - 60, 0) * 0.1, 5.0), "c": track(np.maximum(s - 60, 0) * 0.1 + 0.1, 5.0), "d": track(0.0, 6.0)}
    out = {}
    for name, line in lines.items():
        reach = np.full(len(line), BED_M)
        height = lay(line, reach, laid)
        assert not clash(height, meetings(np.column_stack([line[:, :2], height]), reach, laid)).any(), name
        out[name], line[:, 2] = line[:, 2] - height, height
        laid.append((cKDTree(line[:, :2]), line))
    assert not out["a"].any() and not out["d"].any(), "the first track and one a metre higher stay"
    assert np.allclose(out["b"][:200], 0.010) and not out["b"][-60:].any(), "flat past the overlap, then back up"
    assert np.allclose(out["c"], 0.020) or (out["c"].max() <= 0.020 and out["c"].any()), "a third one takes another depth"
    print("shared_beds self-check passed")


if __name__ == "__main__":
    if "--test" in sys.argv:
        test()
    else:
        print("moved:", " ".join(lower(Path(sys.argv[1]) if len(sys.argv) > 1 else CORRIDOR)))
