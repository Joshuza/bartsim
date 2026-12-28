"""Cuts across the finished tunnel and station models: what stands beside the track, and how far from it.

Distances are metres left of the middle of the track (right is negative) and metres above the top of the rail, for
somebody looking the way the line runs. place_mileposts.py uses it to hang signs on walls as they were really built.
"""
import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from glb_file import accessor, node_matrix, read_glb

SF = Path(__file__).resolve().parent.parent / "assets" / "sf"
NEAR_M = 60.0  # triangles further from the cut than this cannot reach it


@lru_cache(maxsize=12)
def triangles(path: Path) -> np.ndarray:
    """Every triangle of a .glb in the sim's world: x east, y north, z up."""
    gltf, blob = read_glb(path)
    if gltf.get("extensionsRequired"):
        raise ValueError(f"{path.name} is packed ({gltf['extensionsRequired']}); give the plain .glb")
    out = []

    def walk(index: int, parent: np.ndarray) -> None:
        node = gltf["nodes"][index]
        here = parent @ node_matrix(node)
        for p in gltf["meshes"][node["mesh"]]["primitives"] if "mesh" in node else []:
            with np.errstate(all="ignore"):  # numpy on this Mac warns about matrix products that are fine
                at = accessor(gltf, blob, p["attributes"]["POSITION"]).astype(float) @ here[:3, :3].T + here[:3, 3]
            tri = at[accessor(gltf, blob, p["indices"]).ravel().astype(int)].reshape(-1, 3, 3)
            out.append(np.stack([tri[..., 0], -tri[..., 2], tri[..., 1]], -1))
        for child in node.get("children", []):
            walk(child, here)

    for root in gltf["scenes"][gltf.get("scene", 0)]["nodes"]:
        walk(root, np.eye(4))
    return np.concatenate(out)


class Line:
    """One track: places along it by its own distance, and by the main line's (see pipeline centerline files)."""

    def __init__(self, name: str) -> None:
        rows = np.array(json.loads((SF / f"{name}.json").read_text())["points"])
        self.s, self.xyz = rows[:, 0], rows[:, 1:4]
        self.main = rows[:, 4] if rows.shape[1] > 4 else rows[:, 0]

    def own(self, main_s: float) -> float:
        order = np.argsort(self.main)
        return float(np.interp(main_s, self.main[order], self.s[order]))

    def pos(self, s: float) -> np.ndarray:
        return np.array([np.interp(s, self.s, self.xyz[:, k]) for k in range(3)])

    def ahead(self, s: float) -> np.ndarray:
        """The level direction of travel."""
        step = (self.pos(s + 1) - self.pos(s - 1))[:2]
        return np.array([*step / np.linalg.norm(step), 0.0])


def section(paths: list[Path], line: Line, s: float) -> np.ndarray:
    """The cut across the track at s, as segments [(left, up), (left, up)]."""
    middle, ahead = line.pos(s), line.ahead(s)
    left = np.array([-ahead[1], ahead[0], 0])
    found = []
    for path in paths:
        tri = triangles(path)
        tri = tri[(np.abs(tri[:, 0] - middle) < NEAR_M).all(1)] - middle
        depth = tri @ ahead
        cut = (depth.min(1) < 0) & (depth.max(1) >= 0)
        for corners, d in zip(tri[cut], depth[cut]):
            ends = [corners[i] + (corners[j] - corners[i]) * d[i] / (d[i] - d[j])
                    for i, j in ((0, 1), (1, 2), (2, 0)) if (d[i] < 0) != (d[j] < 0)]
            found.append([(e @ left, e[2]) for e in ends])
    return np.array(found).reshape(-1, 2, 2)


def nearest(cut: np.ndarray, side: int, low: float, high: float, start: float = 1.0) -> float:
    """How near the track anything comes between two heights, on the left (side 1) or the right (-1); inf for nothing.
    What is nearer than `start` belongs to the track itself."""
    if not len(cut):
        return np.inf
    a, b = cut[:, 0] * (side, 1), cut[:, 1] * (side, 1)
    swap = a[:, 1] > b[:, 1]
    a[swap], b[swap] = b[swap].copy(), a[swap].copy()
    ok = (a[:, 1] <= high) & (b[:, 1] >= low)
    a, b = a[ok], b[ok]
    rise = np.maximum(b[:, 1] - a[:, 1], 1e-9)
    ends = [a[:, 0] + (b[:, 0] - a[:, 0]) * np.clip((h - a[:, 1]) / rise, 0, 1) for h in (low, high)]
    level = b[:, 1] - a[:, 1] < 1e-6  # a level segment is met along its whole length
    reach = np.where(level, np.minimum(a[:, 0], b[:, 0]), np.minimum(*ends))
    reach = reach[reach > start]
    return float(reach.min()) if len(reach) else np.inf
