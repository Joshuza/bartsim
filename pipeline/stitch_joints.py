"""Give the two sides of every joint in a tunnel the same corners.

The pieces of a tunnel overlap by 50 mm, and cut_overlaps.py takes the overlap away. That leaves corners on one side of the
joint only, halfway along a straight edge of the other side. A web copy rounds every corner by a few millimetres, so such a
corner left its edge and the sky showed through the crack. This puts corners that nearly meet in one place, splits each open
edge where a corner of its neighbour lies on it, and sets them all on the grid that the web copies of the tunnels share.

  python3 pipeline/stitch_joints.py MODEL.glb OUT.glb       after cut_overlaps.py; sim/scripts/optimize-models.mjs does both
  python3 pipeline/stitch_joints.py --test                  checks itself
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.sparse import coo_array
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from cut_overlaps import Model

LINING = re.compile(r"tunnel_(berkeley|box|concrete|peninsula|steel_v|portal|headwall|seam|tube)")  # lamps and signs stay as they are
GRID_WORLD_M = 1 / 256  # as in sim/scripts/optimize-models.mjs
MEET_M = 0.003  # open corners this near are one corner; the cut leaves slits of 2 mm
ON_EDGE_M = 0.003  # a corner this near an open edge lies on it


def numbered(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The different places among the corners, and the number of each corner's place."""
    places, number = np.unique(points.round(5), axis=0, return_inverse=True)
    return places, number.reshape(-1, 3)


def open_edges(tri: np.ndarray, wall: np.ndarray) -> np.ndarray:
    """(n, 2) triangle and side, of the wall's edges that no other triangle has."""
    ends = np.sort(np.stack([tri, np.roll(tri, -1, 1)], 2).reshape(-1, 2), 1)
    _, at, count = np.unique(ends, axis=0, return_inverse=True, return_counts=True)
    alone = np.flatnonzero((count[at.reshape(-1)] == 1) & (ends[:, 0] != ends[:, 1]) & np.repeat(wall, 3))
    return np.column_stack([alone // 3, alone % 3])


def meet(places: np.ndarray, tri: np.ndarray, wall: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The places, with open corners that nearly meet moved to one of them, and which places are open corners."""
    edges = open_edges(tri, wall)
    loose = np.unique(np.concatenate([tri[edges[:, 0], edges[:, 1]], tri[edges[:, 0], (edges[:, 1] + 1) % 3]]))
    pairs = cKDTree(places[loose]).query_pairs(MEET_M, output_type="ndarray")
    _, group = connected_components(coo_array((np.ones(len(pairs)), pairs.T), (len(loose), len(loose))), directed=False)
    first = np.full(group.max() + 1, -1)
    first[group[::-1]] = loose[::-1]
    moved = places.copy()
    near = np.linalg.norm(places[first[group]] - places[loose], axis=1) < 3 * MEET_M  # a long row of corners is no meeting
    moved[loose] = np.where(near[:, None], places[first[group]], places[loose])
    return moved, loose


def splits(was: np.ndarray, tri: np.ndarray, wall: np.ndarray) -> dict[int, dict[int, list]]:
    """{triangle: {side: [(how far along, place)]}} for corners of open edges that lie on another open edge."""
    edges = open_edges(tri, wall)
    a, b = tri[edges[:, 0], edges[:, 1]], tri[edges[:, 0], (edges[:, 1] + 1) % 3]
    loose = np.unique(np.concatenate([a, b]))
    tree = cKDTree(was[loose])
    along = was[b] - was[a]
    long = np.linalg.norm(along, axis=1)
    found = defaultdict(lambda: defaultdict(list))
    for k, near in enumerate(tree.query_ball_point((was[a] + was[b]) / 2, long / 2 + ON_EDGE_M)):
        q = loose[near]
        rel = was[q] - was[a[k]]
        t = rel @ along[k] / long[k] ** 2
        off = np.linalg.norm(rel - t[:, None] * along[k], axis=1)
        on = (off < ON_EDGE_M) & (t * long[k] > MEET_M) & ((1 - t) * long[k] > MEET_M)
        if on.any():
            found[edges[k, 0]][edges[k, 1]] = sorted(zip(t[on].tolist(), q[on].tolist()))
    return found


def fan(corners: list, sides: dict[int, list]) -> list:
    """The triangle in pieces, with the new corners on its sides."""
    if not sides:
        return [corners]
    side = min(sides)
    a, b, c = (corners[(side + k) % 3] for k in range(3))
    row = [a, *sides[side], b]
    out = []
    for k, (p, q) in enumerate(zip(row, row[1:])):
        rest = {}
        if k == len(row) - 2 and (side + 1) % 3 in sides:
            rest[1] = sides[(side + 1) % 3]
        if k == 0 and (side + 2) % 3 in sides:
            rest[2] = sides[(side + 2) % 3]
        out += fan([p, q, c], rest)
    return out


def stitch(model: Model) -> int:
    """Stitch a model's open edges (kept until save); how many triangles were split."""
    was, tri = numbered(model.corners.reshape(-1, 3))
    wall = np.array([bool(LINING.match(name)) for name in model.names])[model.kind]
    if not wall.any():
        return 0
    places, loose = meet(was, tri, wall)
    _, number = np.unique(places.round(5), axis=0, return_inverse=True)  # corners that met are one from here
    met = np.full(number.max() + 1, 0)
    met[number.reshape(-1)] = np.arange(len(places))
    tri = met[number.reshape(-1)][tri]
    split = splits(places, tri, wall)
    places[loose] = np.round(places[loose] / GRID_WORLD_M) * GRID_WORLD_M  # last, or a corner would seem to lie off its edge
    for part, (primitive, own, order) in enumerate(model.parts):
        rows = np.flatnonzero(model.owner[:, 0] == part)
        # where this part's node stands: from one corner, before and after
        node = model.corners[rows[0], 0] - own["POSITION"][order[0, 0]] if len(rows) else 0
        values = {key: v.astype(np.float64).copy() for key, v in own.items()}
        values["POSITION"][order.reshape(-1)] = places[tri[rows].reshape(-1)] - node
        added, triangles, base = defaultdict(list), [], len(own["POSITION"])
        for local, row in enumerate(rows):
            if row not in split:
                triangles.append(order[local])
                continue
            sides = {}
            for side, points in split[row].items():
                p, q = order[local, side], order[local, (side + 1) % 3]
                sides[side] = []
                for t, place in points:
                    for key, v in values.items():
                        added[key].append(places[place] - node if key == "POSITION" else v[p] * (1 - t) + v[q] * t)
                    sides[side].append(base + len(added["POSITION"]) - 1)
            triangles += fan(order[local].tolist(), sides)
        grown = {key: (np.concatenate([v, np.array(added[key])]) if added[key] else v).astype("<f4") for key, v in values.items()}
        model.changed[part] = (grown, np.array(triangles).reshape(-1, 3))
    return len(split)


def self_check() -> None:
    corners = [0, 1, 2]
    assert fan(corners, {}) == [[0, 1, 2]]
    assert fan(corners, {0: [3, 4]}) == [[0, 3, 2], [3, 4, 2], [4, 1, 2]]
    points = np.array([(0, 0, 0), (4, 0, 0), (0, 4, 0), (1, 0, 0), (2, 2, 0), (0, 2, 0)], float)
    area = lambda t: np.cross(points[t[1]] - points[t[0]], points[t[2]] - points[t[0]])[2]
    pieces = fan(corners, {0: [3], 1: [4], 2: [5]})
    assert len(pieces) == 4 and abs(sum(area(t) for t in pieces) - 16) < 1e-9 and all(area(t) > 0 for t in pieces), "all three sides split"
    # A wall whose edge is straight beside two whose corners meet halfway along it, 0.4 mm away.
    was = np.array([(0, 0, 0), (0, 4, 0), (-1, 0, 0), (0.0004, 0, 0), (0.0004, 2, 0), (0.0004, 4, 0), (1, 0, 0)])
    tri = np.array([(0, 1, 2), (4, 3, 6), (5, 4, 6)])
    wall = np.ones(3, bool)
    places, _ = meet(was, tri, wall)
    assert (places[0] == places[3]).all() and (places[1] == places[5]).all(), "corners that nearly meet are one"
    joined = np.array([(0, 1, 2), (4, 0, 6), (1, 4, 6)])
    assert {k: dict(v) for k, v in splits(places, joined, wall).items()} == {0: {0: [(0.5, 4)]}}, "the straight edge gets the corner"
    print("ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        self_check()
    elif len(sys.argv) == 3:
        glb = Model(Path(sys.argv[1]))
        print(stitch(glb), "triangles split")
        glb.save(Path(sys.argv[2]))
    else:
        sys.exit(__doc__)
