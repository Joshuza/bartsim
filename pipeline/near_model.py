"""Reads the triangles back out of a finished model (.glb), in the track's frame: x east, y north, z up.

The far world (pipeline/far_world_*.py) must meet what the near models draw, and the plain strip beside
the track is made from them.
"""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from glb_file import accessor, read_glb


def normals(tris: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(unit normals, areas) of triangles (n, 3, 3)."""
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    length = np.linalg.norm(n, axis=1)
    return n / np.maximum(length, 1e-9)[:, None], length / 2


class Glb:
    """One .glb as Blender writes it. Not the packed .web.glb copies."""

    def __init__(self, path: Path) -> None:
        self.doc, self.body = read_glb(path)

    def read(self, index: int) -> np.ndarray:
        return accessor(self.doc, self.body, index)

    def parts(self, node: dict) -> Iterator[tuple[int, np.ndarray]]:
        """(material number, triangles (n, 3, 3)) of each part of a node."""
        assert "matrix" not in node, node["name"]
        turn = Rotation.from_quat(node.get("rotation", (0, 0, 0, 1)))
        for p in self.doc["meshes"][node["mesh"]]["primitives"]:
            v = turn.apply(self.read(p["attributes"]["POSITION"]).astype(float) * node.get("scale", (1, 1, 1))) + node.get("translation", (0, 0, 0))
            yield p["material"], np.column_stack([v[:, 0], -v[:, 2], v[:, 1]])[self.read(p["indices"]).reshape(-1, 3)]

    def pieces(self) -> list[dict]:
        """The nodes that stand for a stretch of track."""
        return [n for n in self.doc["nodes"] if "mesh" in n and "s0" in n.get("extras", {})]

    def named(self, *words: str) -> np.ndarray:
        """All triangles (n, 3, 3) whose material has one of the words in its name."""
        names = [m["name"] for m in self.doc["materials"]]
        got = [t for node in self.pieces() for m, t in self.parts(node) if any(w in names[m] for w in words)]
        return np.concatenate(got) if got else np.zeros((0, 3, 3))
