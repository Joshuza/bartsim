"""Reads a .glb model file: its description, and the lists of numbers in it. For the checks and tools in this folder.

Not for the packed .web.glb copies. https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

import numpy as np

TYPES = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def read_glb(path: Path) -> tuple[dict, bytes]:
    """(the description, the numbers) of a model file."""
    raw = path.read_bytes()
    length = struct.unpack_from("<I", raw, 12)[0]
    return json.loads(raw[20:20 + length]), raw[28 + length:]


def accessor(gltf: dict, blob: bytes, index: int) -> np.ndarray:
    """An accessor's values, a row each. Some writers lay a corner's position, normal and picture place side by side."""
    a = gltf["accessors"][index]
    view, width, kind = gltf["bufferViews"][a["bufferView"]], WIDTH[a["type"]], np.dtype(TYPES[a["componentType"]])
    start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
    step = view.get("byteStride") or width * kind.itemsize
    return np.ndarray((a["count"], width), kind, blob, start, (step, kind.itemsize))


def node_matrix(node: dict) -> np.ndarray:
    """Where a node stands in its parent, as a 4 by 4 matrix."""
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(4, 4).T
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    turn = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    out = np.eye(4)
    out[:3, :3], out[:3, 3] = turn * np.array(node.get("scale", (1, 1, 1))), node.get("translation", (0, 0, 0))
    return out
