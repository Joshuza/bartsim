"""Find stair and escalator undersides that are modelled inside out in station models.

The panel under a flight is a closed sloped slab. When its faces point inwards the graphics card hides the near
side and shows the far one, so the underside is drawn too high and in the wrong light. Such a slab has a negative volume.
Only closed pieces of 8 to 200 triangles with a slope are looked at, so a slab joined to something else is missed.

  python3 pipeline/check_inside_out.py assets/sf/stations/red_richmond.glb ...    lists them, exit 1 if there are any
  python3 pipeline/check_inside_out.py --test                                     checks itself
Needs numpy and scipy.
"""
from __future__ import annotations

import json
import struct
import sys
from collections.abc import Iterator
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

sys.path.insert(0, str(Path(__file__).parent))
from check_flicker import accessor, matrix  # noqa: E402

SMALLEST, LARGEST = 8, 200  # triangles in one slab
SLOPE = (0.8, 0.95)  # how far the normal of a stair's underside points up or down
AREA_M2 = 0.3


def slope_of(triangles: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """For each triangle +1 if it is sloped and faces up, -1 if it faces down, else 0; and its area vector, doubled."""
    normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    size = np.linalg.norm(normal, axis=1)
    up = normal[:, 1] / (size + 1e-12)
    sloped = (np.abs(up) > SLOPE[0]) & (np.abs(up) < SLOPE[1]) & (size / 2 > AREA_M2)
    return np.where(sloped, np.sign(up), 0), normal


def inside_out(points: np.ndarray, faces: np.ndarray) -> Iterator[np.ndarray]:
    """The triangles of each closed sloped slab whose faces point inwards."""
    _, weld = np.unique(np.round(points, 3), axis=0, return_inverse=True)
    f = weld.reshape(-1)[faces]
    keep = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])
    faces, f = faces[keep], f[keep]
    if not len(f):
        return
    pairs = np.r_[f[:, :2], f[:, 1:]]
    size = int(f.max()) + 1
    label = connected_components(coo_matrix((np.ones(len(pairs)), pairs.T), (size, size)), directed=False)[1][f[:, 0]]
    order = np.argsort(label, kind="stable")
    for rows in np.split(order, np.flatnonzero(np.diff(label[order])) + 1):
        if not SMALLEST <= len(rows) <= LARGEST:
            continue
        triangles = points[faces[rows]]
        slope, normal = slope_of(triangles)
        edges = {(a, b) for x, y, z in f[rows].tolist() for a, b in ((x, y), (y, z), (z, x))}
        closed = all((b, a) in edges for a, b in edges)
        if slope.any() and closed and np.einsum("ij,ij->", triangles[:, 0] - triangles[0, 0], normal) < 0:
            yield faces[rows]


def slabs(path: str | Path) -> Iterator[tuple[dict, dict, np.ndarray, np.ndarray]]:
    """The model's JSON, the mesh part, its points in the world and the triangles, for each slab that is inside out."""
    raw = Path(path).read_bytes()
    size = struct.unpack_from("<I", raw, 12)[0]
    doc, data = json.loads(raw[20:20 + size]), raw[28 + size:]
    for node in doc["nodes"]:
        for part in doc["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ():
            if "indices" not in part:
                continue
            turn = matrix(node)
            points = np.array(accessor(doc, data, part["attributes"]["POSITION"]), float) @ turn[:3, :3].T + turn[:3, 3]
            faces = np.array(accessor(doc, data, part["indices"])).reshape(-1, 3).astype(int)
            for slab in inside_out(points, faces):
                yield doc, part, points, slab


def self_test() -> None:
    """A sloped slab is found when it is inside out and left alone when it is right."""
    points = np.array([(x, y + 0.6 * z, z) for x in (0, 2) for y in (0, 0.2) for z in (0, 3)], float)
    sides = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    right = np.array([t for a, b, c, d in sides for t in ((a, b, c), (a, c, d))])
    assert not list(inside_out(points, right))
    assert len(list(inside_out(points, right[:, ::-1]))) == 1
    assert not list(inside_out(points, right[:-1, ::-1])), "an open piece has no inside"


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        self_test()
        sys.exit(print("ok"))
    total = 0
    for name in sys.argv[1:]:
        for model, piece, places, slab in slabs(name):
            total += 1
            print(f"{Path(name).name}: {model['materials'][piece['material']]['name']} at {places[slab].mean((0, 1)).round(1).tolist()}")
    sys.exit(f"{total} inside out" if total else None)
