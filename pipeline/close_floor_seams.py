"""Close the hairline seams between the level floor pieces of a station model.

Where a long floor edge meets a neighbour with more points along the curve of the track, the two edges are up to a millimetre
apart and single bright pixels of what lies behind show through (El Cerrito del Norte). The long edge gets the
neighbour's points, so both run through the same places. Colours, light and pictures stay as they are.

Usage: close_floor_seams.py IN.glb OUT.glb      (no arguments: the self-check)
"""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data/stations/signs_1215"))
from gltf_patch import Patch  # noqa: E402

LEVEL = 0.97  # the upward part of a floor face's direction, at least
APART_M = 0.0015  # a point this close to an edge lies on it
END_M = 0.01  # nearer to an edge's end than this, the end itself is the shared point


def turn(node: dict) -> np.ndarray:
    """A node's rotation as a matrix."""
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def level(points: np.ndarray, faces: np.ndarray) -> np.ndarray:
    a, b, c = (points[faces[:, k]] for k in range(3))
    n = np.cross(b - a, c - a)
    size = np.linalg.norm(n, axis=1)
    return (size > 1e-7) & (n[:, 1] > LEVEL * size)


def open_edges(points: np.ndarray, faces: np.ndarray) -> dict[tuple[int, int], np.ndarray]:
    """The edges (face, side) that no other face of the piece shares."""
    key = np.unique(np.round(points / 0.0005).astype(np.int64), axis=0, return_inverse=True)[1].ravel()
    seen = defaultdict(list)
    for f, face in enumerate(faces):
        for side in range(3):
            seen[tuple(sorted((key[face[side]], key[face[(side + 1) % 3]])))].append((f, side))
    return {at[0]: points[[faces[at[0][0]][at[0][1]], faces[at[0][0]][(at[0][1] + 1) % 3]]] for pair, at in seen.items() if len(at) == 1 and pair[0] != pair[1]}


def on_edge(ends: np.ndarray, points: np.ndarray, tree: cKDTree) -> list[tuple[float, np.ndarray]]:
    """The points that lie on an edge, as (part of the way along it, place), each place once."""
    along = ends[1] - ends[0]
    long = np.linalg.norm(along)
    near = points[tree.query_ball_point(ends.mean(0), long / 2 + APART_M)]
    part = (near - ends[0]) @ along / long ** 2
    off = np.linalg.norm(near - ends[0] - part[:, None] * along, axis=1)
    keep = (off < APART_M) & (part * long > END_M) & ((1 - part) * long > END_M)
    found = []
    for t, p in sorted(zip(part[keep], near[keep]), key=lambda x: x[0]):
        if not found or (t - found[-1][0]) * long > END_M:
            found.append((float(t), p))
    return found


def split(face: list[int], sides: dict[int, list[int]]) -> list[list[int]]:
    """A triangle as smaller ones through the new points on its sides (side k runs from corner k to the next)."""
    ring = [p for k in range(3) for p in (face[k], *sides.get(k, []))]
    if len(sides) == 1:  # a fan from the corner across from the side
        k = next(iter(sides))
        chain = [face[k], *sides[k], face[(k + 1) % 3]]
        return [[a, b, face[(k + 2) % 3]] for a, b in zip(chain, chain[1:])]
    k = min(sides)  # one side first, the pieces at its ends then carry the others
    chain, far = [face[k], *sides[k], face[(k + 1) % 3]], face[(k + 2) % 3]
    out = []
    for n, (a, b) in enumerate(zip(chain, chain[1:])):
        rest = {}
        if n == 0 and (k + 2) % 3 in sides:
            rest[2] = sides[(k + 2) % 3]
        if n == len(chain) - 2 and (k + 1) % 3 in sides:
            rest[1] = sides[(k + 1) % 3]
        out += split([a, b, far], rest) if rest else [[a, b, far]]
    assert len(out) == len(ring) - 2
    return out


def close(patch: Patch) -> dict[str, int]:
    pieces, places = [], []
    for node in patch.g["nodes"]:
        if "mesh" not in node:
            continue
        spin, scale, move = turn(node), np.array(node.get("scale", (1, 1, 1)), float), np.array(node.get("translation", (0, 0, 0)), float)
        for prim in patch.g["meshes"][node["mesh"]]["primitives"]:
            faces = patch.array(prim["indices"]).reshape(-1, 3).astype(int)
            points = (patch.array(prim["attributes"]["POSITION"]).astype(float) * scale) @ spin.T + move
            floor = level(points, faces)
            if not floor.any():
                continue
            edges = open_edges(points, faces[floor])
            if edges:
                pieces.append((prim, faces, np.flatnonzero(floor), edges, lambda p, r=spin, s=scale, m=move: ((p - m) @ r) / s))
                places.append(np.concatenate(list(edges.values())))
    places = np.concatenate(places)
    tree, told = cKDTree(places), {}
    for prim, faces, floor, edges, home in pieces:
        data = {k: patch.array(v) for k, v in prim["attributes"].items()}
        count, new, todo = len(data["POSITION"]), defaultdict(list), defaultdict(dict)
        for (f, side), ends in edges.items():
            a, b = faces[floor[f]][side], faces[floor[f]][(side + 1) % 3]
            for t, place in on_edge(ends, places, tree):
                for name, values in data.items():
                    new[name].append(values[a] * (1 - t) + values[b] * t)
                new["POSITION"][-1] = home(place)
                todo[int(floor[f])].setdefault(side, []).append(count + len(new["POSITION"]) - 1)
        if not todo:
            continue
        kept = [face.tolist() for f, face in enumerate(faces) if f not in todo]
        kept += [piece for f, sides in todo.items() for piece in split(faces[f].tolist(), sides)]
        grown = {k: np.concatenate([v, np.array(new[k], v.dtype)]) for k, v in data.items()}
        prim.update({k: v for k, v in patch.primitive(prim["material"], grown, np.array(kept)).items() if k != "material"})
        name = patch.g["materials"][prim["material"]]["name"]
        told[name] = told.get(name, 0) + len(new["POSITION"])
    return told


def check() -> None:
    """A long edge beside two short ones gets their middle point; its area and its picture stay."""
    face, sides = [0, 1, 2], {0: [3, 4], 1: [5], 2: [6]}
    at = np.array([[0, 0], [3, 0], [0, 3], [1, 0], [2, 0], [1.5, 1.5], [0, 1.5]], float)
    for some in ({0: [3, 4]}, {0: [3, 4], 1: [5]}, {1: [5], 2: [6]}, sides):
        area = [np.linalg.det([at[b] - at[a], at[c] - at[a]]) / 2 for a, b, c in split(face, some)]
        assert min(area) > 0 and abs(sum(area) - 4.5) < 1e-9 and len(area) == 1 + sum(map(len, some.values()))
    places = np.array([[5, 0, 0.0004], [5, 0, 0.0004], [9.999, 0, 0], [5, 0, 0.01]])
    got = on_edge(np.array([[0, 0, 0], [10, 0, 0]], float), places, cKDTree(places))
    assert len(got) == 1 and got[0][0] == 0.5
    print("close_floor_seams.py: OK")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        check()
    else:
        patch = Patch(Path(sys.argv[1]))
        points = close(patch)
        patch.write(Path(sys.argv[2]))
        print(Path(sys.argv[1]).name, sum(points.values()), "points added:", points)
