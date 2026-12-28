"""Keeps plants and poles clear of every track beside the Red Line: sidings, yard leads, crossovers and the Millbrae
leg's second track. No train runs on most of them, so nothing showed that trees and poles stood
between their rails. The line's own two tracks are kept clear in build_open_air.py, which uses this.

A tree or pole too near a track moves straight out to the least distance, and is left out where another track lies
there. One that stands between the rails of a railroad beside BART is left out too. What stands below a bridge, or on top of a wall or a tunnel well over the trains, stays.

  python3 blender/clear_of_tracks.py   runs the check
Reads data/red_line/corridor/track_*.json (pipeline/red_corridor_tracks.py, pipeline/millbrae_second_track.py),
data/open_air/*/rail.json and the near ground, for the height at the new place. numpy only, since Blender's Python has no scipy.
"""
from __future__ import annotations

import functools
import json
from pathlib import Path

import numpy as np

from ground_under import NEAR_TILES, near_ground

CORRIDOR = Path(__file__).resolve().parent.parent / "data" / "red_line" / "corridor"
OPEN_AIR = CORRIDOR.parent.parent / "open_air"
GIRDER_M = 2.6    # what ends this far under the rail stands below the bridge, in nobody's way
OVER_TRAIN_M = 4.4  # and what begins this far over it is clear of the trains' roofs (sim/scripts/intrusions.mjs)
WALK_M = 0.6      # a walkway beside the trains, which crowns leave free too
TRUNK_M = 5.0     # a trunk's least distance from the middle of a track, so its crown has room
POLE_M = 2.7      # a pole's: half a train's width, half a pole's, and 1 m
FREIGHT_M = 1.7   # closer than this to the middle of a railroad's track beside BART, it stands between the rails and is left out
MOVES = 4         # a tree between two tracks is pushed from one to the other: after this many it is left out
CELL_M = 10.0     # the near ground's cells


@functools.cache
def side_rails(folder: Path = CORRIDOR) -> np.ndarray:
    """(x, y, rail height) along every side track where it lies in the open."""
    out = [np.zeros((0, 3))]
    for path in sorted(folder.glob("track_*.json")):
        track = json.loads(path.read_text())
        points = np.array(track["points"], float)
        covered = [(g["s0"], g["s1"]) for g in track["segments"] if g["kind"] == "tunnel"]
        out.append(points[~np.any([(points[:, 0] > a) & (points[:, 0] < b) for a, b in covered] or [np.zeros(len(points), bool)], axis=0), 1:4])
    return np.vstack(out)


@functools.cache
def freight_rails(folder: Path = OPEN_AIR) -> np.ndarray:
    """(x, y, rail height) every half metre along the railroads' own tracks beside BART (pipeline/open_air_rail.py)."""
    out = [np.zeros((0, 3))]
    for path in sorted(folder.glob("*/rail.json")):
        for track in json.loads(path.read_text())["tracks"]:
            points = np.array(track["points"], float)[:, :3]
            far = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(points[:, :2], axis=0).T))])
            at = np.arange(0.0, far[-1], 0.5)
            out.append(np.column_stack([np.interp(at, far, points[:, k]) for k in range(3)]))
    return np.vstack(out)


def in_the_way(rails: np.ndarray, foot: float, top: float) -> np.ndarray:
    """The rail points something from foot to top stands beside, neither below the bridge nor over the trains."""
    return rails[(top > rails[:, 2] - GIRDER_M) & (foot < rails[:, 2] + OVER_TRAIN_M)]


def distance(rails: np.ndarray, x: float, y: float) -> float:
    return float(np.hypot(*(rails[:, :2] - (x, y)).T).min()) if len(rails) else np.inf


@functools.cache
def ground_heights() -> dict[tuple[int, int], float]:
    points = near_ground()
    return dict(zip(map(tuple, np.round(points[:, :2] / CELL_M).astype(int).tolist()), points[:, 2].tolist()))


@functools.cache
def mouth_ground() -> dict[tuple[int, int], np.ndarray]:
    """By ground cell, the triangles the game draws there in the grid's place, round a tunnel mouth (pipeline/mouth_ground.py)."""
    found: dict[tuple[int, int], list] = {}
    for path in sorted(NEAR_TILES.glob("near_s*_mouth.npz")):
        with np.load(path) as made:
            tris = made["ground_v"][made["ground_t"]].astype(float)
        for cell, tri in zip(map(tuple, np.floor(tris[:, :, :2].mean(1) / CELL_M).astype(int).tolist()), tris):
            found.setdefault(cell, []).append(tri)
    return {cell: np.array(tris) for cell, tris in found.items()}


def on_mouth(x: float, y: float, cell: tuple[int, int]) -> float | None:
    """The height of a mouth's ground at a place, or None where the plain grid is drawn."""
    tris = mouth_ground().get(cell)
    if tris is None:
        return None
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    det = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    det = np.where(np.abs(det) < 1e-9, np.inf, det)
    u = ((b[:, 1] - c[:, 1]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (y - c[:, 1])) / det
    v = ((c[:, 1] - a[:, 1]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (y - c[:, 1])) / det
    inside = np.isfinite(det) & (np.minimum(np.minimum(u, v), 1 - u - v) > -1e-6)
    return float((u * a[:, 2] + v * b[:, 2] + (1 - u - v) * c[:, 2])[inside].max()) if inside.any() else None


def ground_at(x: float, y: float) -> float | None:
    """The near ground's height as it is drawn: a tunnel mouth's own ground, or between the grid's four corners; None beyond it."""
    i, j = int(np.floor(x / CELL_M)), int(np.floor(y / CELL_M))
    if (mouth := on_mouth(x, y, (i, j))) is not None:
        return mouth
    u, v = x / CELL_M - i, y / CELL_M - j
    corners = [ground_heights().get((i + a, j + b)) for a, b in ((0, 0), (1, 0), (0, 1), (1, 1))]
    if None in corners:
        return None
    return float(np.dot(corners, ((1 - u) * (1 - v), u * (1 - v), (1 - u) * v, u * v)))


def cleared(thing: dict, least_m: float, rails: np.ndarray | None = None) -> dict | None:
    """A tree or pole (x, y, ground, height) at least least_m from every side track it stands beside, or None there or on a railroad's track."""
    foot, top = thing["ground"], thing["ground"] + thing["height"]
    near = in_the_way(side_rails() if rails is None else rails, foot, top)
    here = np.array([thing["x"], thing["y"]], float)
    if rails is None and distance(in_the_way(freight_rails(), foot, top), *here) < FREIGHT_M:
        return None
    if distance(near, *here) >= least_m:
        return thing
    for _ in range(MOVES):
        rail = near[np.hypot(*(near[:, :2] - here).T).argmin(), :2]
        out = here - rail
        here = here + out * (least_m * 1.001 / max(float(np.hypot(*out)), 1e-6) - 1)
        if distance(near, *here) >= least_m:
            before, after = ground_at(thing["x"], thing["y"]), ground_at(*here)
            rise = after - before if before is not None and after is not None else 0.0
            return {**thing, "x": float(here[0]), "y": float(here[1]), "ground": thing["ground"] + rise}
    return None


def check() -> None:
    along = np.arange(0.0, 100.0, 2.0)
    track = lambda y, z=0.0: np.column_stack([along, np.full(len(along), y), np.full(len(along), z)])  # noqa: E731
    tree = {"x": 50.0, "y": 2.0, "ground": 0.0, "height": 9.0}
    far_away = 1e7  # beyond the near ground, so the height stays
    one = track(far_away)
    moved = cleared({**tree, "y": far_away + 2.0}, TRUNK_M, one)
    assert moved and abs(moved["y"] - far_away - TRUNK_M) < 0.1 and moved["ground"] == 0.0, "moved straight out"
    between = np.vstack([track(0.0), track(6.0)])
    assert cleared(tree, TRUNK_M, between) is None, "no room between two tracks 6 m apart"
    assert cleared({**tree, "y": 20.0}, TRUNK_M, between)["y"] == 20.0, "far enough away: not touched"
    assert cleared(tree, TRUNK_M, track(0.0, 15.0)) is tree and cleared(tree, TRUNK_M, track(0.0, -6.0)) is tree, "below a bridge, and over a cut"
    assert cleared(tree, TRUNK_M, np.zeros((0, 3))) is tree
    x, y, z = freight_rails()[1000]
    assert cleared({"x": x, "y": y, "ground": z, "height": 9.0}, TRUNK_M) is None, "between a railroad's rails"
    cells = mouth_ground()
    middles = [(cell, tri.mean(0)) for cell, tris in cells.items() for tri in tris[:1]]
    assert all(ground_at(*m[:2]) >= m[2] - 0.01 for cell, m in middles), "beside a tunnel mouth the ground is the mouth's own"


if __name__ == "__main__":
    check()
    print(f"clear_of_tracks: check passed, {len(side_rails())} points of side tracks in the open")
