"""Lays a flat shape (a street, an apron, a painted line) on the ground, as triangles.

The shape is cut along the edges of the ground's own triangles, so it never sinks into a slope or hangs over one. Used
for the airfield (pipeline/airfield.py) and the streets of the far world.
Its check: tools/lidar/.venv/bin/python pipeline/on_ground.py
"""
from __future__ import annotations

from collections.abc import Callable, Iterator

import numpy as np
import shapely

from shoreline import polygons, triangles

BLOCK_M = 200.0
SLIVER_M2 = 0.02


def blocks(area: shapely.Geometry, size: float = BLOCK_M) -> Iterator[tuple[shapely.Polygon, shapely.Geometry]]:
    """(square, the part of the shape in it), so that no single cut is a big one."""
    parts = np.array(polygons(area))
    if not len(parts):
        return
    tree = shapely.STRtree(parts)
    x0, y0, x1, y1 = np.floor(np.array(area.bounds) / size).astype(int)
    for i in range(x0, x1 + 1):
        for j in range(y0, y1 + 1):
            square = shapely.box(i * size, j * size, (i + 1) * size, (j + 1) * size)
            near = tree.query(square, predicate="intersects")
            if len(near):
                yield square, shapely.union_all(shapely.intersection(parts[near], square))


def halves(square: shapely.Polygon, cell: float) -> np.ndarray:
    """(n, 3, 2): the ground's triangles in a square. Each cell is split from its south-west corner to its north-east."""
    x0, y0, x1, y1 = square.bounds
    x, y = (g.ravel() for g in np.meshgrid(np.arange(x0, x1 - cell / 2, cell), np.arange(y0, y1 - cell / 2, cell)))
    sw, se, ne, nw = (np.column_stack([x + a * cell, y + b * cell]) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1)))
    return np.concatenate([np.stack([sw, se, ne], 1), np.stack([sw, ne, nw], 1)])


def laid(area: shapely.Geometry, height: Callable[[np.ndarray], np.ndarray], cell_at: Callable[[shapely.Polygon], float], over: float) -> tuple[np.ndarray, np.ndarray]:
    """(vertices, triangles) of a shape over metres above the ground. cell_at: the size of the ground's cells in a square."""
    out = [np.zeros((0, 3, 3))]
    for square, part in blocks(area):
        for piece in shapely.intersection(shapely.polygons(halves(square, cell_at(square))), part):
            for p in polygons(piece, SLIVER_M2):
                tri = triangles(p)
                inside = tri + (tri.mean(1, keepdims=True) - tri) * 1e-4  # on this side of the ground's edges
                z = height(inside.reshape(-1, 2)).reshape(-1, 3) + over
                out.append(np.dstack([tri, z])[~np.isnan(z).any(1)])
    tris = np.concatenate(out)
    verts, index = np.unique(np.round(tris.reshape(-1, 3), 2), axis=0, return_inverse=True)
    faces = index.reshape(-1, 3)
    return verts, faces[(faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])]


def check() -> None:
    verts, faces = laid(shapely.box(5, 5, 95, 45), lambda p: p[:, 0] * 0.1, lambda _: 50.0, 0.1)
    (ax, ay), (bx, by) = ((verts[faces[:, k], :2] - verts[faces[:, 0], :2]).T for k in (1, 2))
    flat = ax * by - ay * bx
    assert abs(flat.sum() / 2 - 90 * 40) < 0.5 and (flat > 0).all(), "covers the shape once, facing up"
    assert np.allclose(verts[:, 2], verts[:, 0] * 0.1 + 0.1, atol=0.02), "on the ground"


if __name__ == "__main__":
    check()
