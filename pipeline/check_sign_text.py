"""Which signs have words that run up to the edge of their board, or over it, and which boards lie in one plane with their
own case?

For every sign: the words and symbols on it, the board right behind them, and the bare margin left and right. A margin under
MARGIN_M is listed. A board less than STEP_M in front of the case behind it is listed too: the two flicker through each other.

  tools/lidar/.venv/bin/python pipeline/check_sign_text.py assets/sf/stations/powell.glb [more.glb]   exit 1 if it lists any
  tools/lidar/.venv/bin/python pipeline/check_sign_text.py --test
"""
from __future__ import annotations

import json
import re
import struct
import sys
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from check_flicker import accessor, matrix

MARGIN_M = 0.02
WHOLE_M = 0.001  # words that end this near the edge are a printed sheet, or a line drawn from edge to edge
LETTERS = 20  # triangles: fewer are a plain sheet or a symbol's square
STEP_M = 0.0045  # check_flicker's reach in a station's web copy, as in blender/way_boards.py
BEHIND_M = 0.02  # words stand 3 to 12 mm in front of their board
NEAR_M = 0.45  # words closer than this to each other are one line on one sign
PLANE_M = 0.0015  # triangles this close in depth are one plane
WORDS = re.compile(r"white|ink|letter|text|words|name", re.I)
NOT_WORDS = re.compile(r"plate(?!_ink)|print|tile|paint|line|strip|wall|print", re.I)
GROUND = re.compile(r"way_(green|black|red)", re.I)


def triangles(path: Path) -> tuple[np.ndarray, list[str], np.ndarray]:
    """Every triangle in the file's own metres, the materials' names, and each triangle's material."""
    raw = path.read_bytes()
    size = struct.unpack_from("<I", raw, 12)[0]
    gltf, blob = json.loads(raw[20:20 + size]), raw[28 + size:]
    found, paint = [], []
    for node in gltf["nodes"]:
        for part in gltf["meshes"][node["mesh"]]["primitives"] if "mesh" in node else []:
            m = matrix(node)
            points = np.array(accessor(gltf, blob, part["attributes"]["POSITION"]), float) @ m[:3, :3].T + m[:3, 3]
            found.append(points[np.array(accessor(gltf, blob, part["indices"])).reshape(-1, 3).astype(int)])
            paint.append(np.full(len(found[-1]), part["material"]))
    return np.concatenate(found), [m["name"] for m in gltf["materials"]], np.concatenate(paint)


def normals(tris: np.ndarray) -> np.ndarray:
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    return n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]


def signs(tris: np.ndarray, normal: np.ndarray) -> list[np.ndarray]:
    """Upright triangles that lie near each other and look the same way, as one sign each."""
    middle = tris.mean(1)
    pairs = cKDTree(np.hstack([middle, normal * 3])).query_pairs(NEAR_M, output_type="ndarray")
    _, label = connected_components(coo_matrix((np.ones(len(pairs)), pairs.T), shape=(len(tris),) * 2), directed=False)
    order = np.argsort(label, kind="stable")
    return np.split(order, np.flatnonzero(np.diff(label[order])) + 1)


def margins(words: np.ndarray, way: np.ndarray, near: np.ndarray, near_normal: np.ndarray) -> tuple[float, float, int] | None:
    """The bare board left and right of the words, and a triangle of that board; None if no board lies right behind them."""
    along = np.cross([0, 1, 0], way)
    along /= np.linalg.norm(along)
    front, at = (words @ way).max(), (words.reshape(-1, 3) @ along)
    depth = front - near.mean(1) @ way
    facing = (near_normal @ way > 0.999) & (depth > 0.0005) & (depth < BEHIND_M) & (np.ptp(near @ way, axis=1) < PLANE_M)
    middle = words.reshape(-1, 3).mean(0)
    span, high = near @ along, near[..., 1]
    over = facing & (span.min(1) <= middle @ along) & (span.max(1) >= middle @ along) & (high.min(1) <= middle[1]) & (high.max(1) >= middle[1])
    if not over.any():
        return None
    first = np.flatnonzero(over)[np.argmin(depth[over])]
    same = facing & (np.abs(depth - depth[first]) < PLANE_M) & (high.min(1) <= middle[1]) & (high.max(1) >= middle[1])
    return float(at.min() - span[same].min()), float(span[same].max() - at.max()), int(first)


def check(path: Path) -> list[str]:
    tris, names, paint = triangles(path)
    normal = normals(tris)
    upright = np.abs(normal[:, 1]) < 0.05
    is_words = np.array([bool(WORDS.search(n)) and not NOT_WORDS.search(n) for n in names])[paint] & upright
    is_ground = np.array([bool(GROUND.search(n)) for n in names])[paint] & upright
    middle, half = tris.mean(1), np.linalg.norm(tris - tris.mean(1)[:, None], axis=2).max(1)
    order = np.flatnonzero(upright & (half < 6))
    tree, found = cKDTree(middle[order]), []
    for group in signs(tris[is_words], normal[is_words]) if is_words.any() else []:
        if len(group) < LETTERS:
            continue
        words, way = tris[is_words][group], normal[is_words][group].mean(0)
        way /= np.linalg.norm(way)
        near = order[tree.query_ball_point(words.reshape(-1, 3).mean(0), 3.0)]
        got = margins(words, way, tris[near], normal[near])
        if got and min(got[:2]) < MARGIN_M and abs(min(got[:2])) > WHOLE_M:
            x, y, z = words.reshape(-1, 3).mean(0)
            found.append(f"words {min(got[:2]) * 100:6.1f} cm from the edge  {names[paint[near[got[2]]]][:40]}  x {x:.2f} y {y:.2f} z {z:.2f}")
    flat = 0.0
    behind = np.flatnonzero(upright & ~is_ground & ~is_words & (half > 0.3))  # a case is one large box
    large = np.flatnonzero(is_ground & (half > 0.3))
    if len(large) and len(behind):
        for a, near in zip(large, cKDTree(middle[behind]).query_ball_point(middle[large], 2.0)):
            b = behind[near]
            depth = (middle[a] - middle[b]) @ normal[a]
            along = np.cross([0, 1, 0], normal[a])
            own, other = tris[a] @ along, tris[b] @ along
            beside = np.minimum(own.max(), other.max(1)) - np.maximum(own.min(), other.min(1))  # how much of their length they share
            same = (normal[b] @ normal[a] > 0.999) & (np.abs(depth) < STEP_M) & (beside > 0.05) & (np.abs(middle[b, 1] - middle[a, 1]) < np.ptp(tris[a][:, 1]))
            flat += np.linalg.norm(np.cross(tris[a, 1] - tris[a, 0], tris[a, 2] - tris[a, 0])) / 2 if same.any() else 0
    if flat > 0.05:
        found.append(f"boards in the plane of their case: {flat:.1f} m2")
    return found


def test() -> None:
    def sheet(x0: float, x1: float, z: float) -> np.ndarray:
        a, b, c, d = (x0, -.1, z), (x1, -.1, z), (x1, .1, z), (x0, .1, z)
        return np.array([(a, b, c), (a, c, d)], float)
    board, way = sheet(-1, 1, 0), np.array([0, 0, 1.0])
    for words, want in ((sheet(-.9, .9, .006), .1), (sheet(-1.07, .9, .006), -.07)):
        assert abs(min(margins(words, way, board, normals(board))[:2]) - want) < 1e-6
    assert margins(sheet(-.9, .9, .1), way, board, normals(board)) is None  # hangs free of what is behind it
    print("check_sign_text: tests passed")


if __name__ == "__main__":
    if "--test" in sys.argv:
        sys.exit(test())
    bad = 0
    for name in sys.argv[1:]:
        found = check(Path(name))
        bad += len(found)
        print(f"{Path(name).name}: {len(found)}", *found, sep="\n  ")
    sys.exit(bool(bad))
