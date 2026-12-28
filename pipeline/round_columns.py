"""Make a finished station's columns round: smooth normals on their upright faces, nothing else.

The builders give a column 24 flat sides, and each side catches the light on its own, so polished steel shows
hard upright bands. Here every corner takes the mean of the side faces that meet there. Colour, shine, shape,
baked light and file size stay as they are, so no new bake is needed. A column is a round upright more than 2 m tall,
with its foot ring; it is found by shape, because the exporter merges some columns with other plain steel.

    python3 pipeline/round_columns.py in.glb [out.glb] [--materials REGEX]
"""
from __future__ import annotations

import argparse
import json
import re
import struct
from pathlib import Path

import numpy as np

COLUMNS = r"stn_(column|plain)_.*"
UPRIGHT = 0.5  # a face counts as a side when its normal leans less than this from level (the y part)
ROUND = 0.8  # corners are joined only where the sides turn by less than about 37 degrees, so flat panels keep their edges
SAME_PLACE, TALL, FOOT = 0.004, 2.0, 0.05  # m: one corner, a column's least height, and how far its foot ring stands out
SIZES = {"VEC2": 2, "VEC3": 3}


def view(g: dict, data: bytearray, i: int) -> np.ndarray:
    """Accessor i as a writable float array over the file's own bytes."""
    a = g["accessors"][i]
    v = g["bufferViews"][a["bufferView"]]
    n = SIZES[a["type"]]
    if a["componentType"] != 5126 or v.get("byteStride", 4 * n) != 4 * n:
        raise SystemExit("this file is packed already; patch the full model, then make its web copy")
    return np.frombuffer(data, "<f4", a["count"] * n, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, n)


def smooth(position: np.ndarray, normal: np.ndarray) -> np.ndarray:
    """The normals with the upright ones averaged over each place, where the sides turn only a little."""
    out = normal.copy()
    for i in np.flatnonzero(np.abs(normal[:, 1]) < UPRIGHT):
        here = np.abs(position - position[i]).max(1) < SAME_PLACE
        near = normal[here & (np.abs(normal[:, 1]) < UPRIGHT) & (normal @ normal[i] > ROUND)]
        mean = np.unique(near.round(3), axis=0).sum(0)  # each side once, however many corners it has here
        out[i] = mean / np.linalg.norm(mean)
    return out


def on_columns(position: np.ndarray, normal: np.ndarray, rounded: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Which corners belong to a column: on a tall side that turns, or on the ring close around one."""
    turns = np.abs(rounded - normal).max(1) > 1e-3
    tall = np.zeros(len(position), bool)
    tall[np.unique(faces[np.ptp(position[faces][:, :, 1], axis=1) > TALL])] = True
    ground = np.unique(position[tall & turns][:, [0, 2]].round(2), axis=0)
    out = tall & turns
    for i in np.flatnonzero(turns & ~tall) if len(ground) else ():
        out[i] = np.hypot(*(ground - position[i, [0, 2]]).T).min() < FOOT
    return out


def patch(source: Path, target: Path, pattern: str = COLUMNS) -> int:
    raw = source.read_bytes()
    size = struct.unpack("<I", raw[12:16])[0]
    g = json.loads(raw[20:20 + size])
    data = bytearray(raw[28 + size:])
    done = 0
    for p in (p for mesh in g["meshes"] for p in mesh["primitives"]):
        m = g["materials"][p["material"]]
        steel = m.get("pbrMetallicRoughness", {}).get("metallicFactor", 1.0) > 0.5
        if not re.fullmatch(pattern, m["name"]) or not (steel or "column" in m["name"]):
            continue
        position, normal = (view(g, data, p["attributes"][k]) for k in ("POSITION", "NORMAL"))
        a = g["accessors"][p["indices"]]
        start = g["bufferViews"][a["bufferView"]].get("byteOffset", 0) + a.get("byteOffset", 0)
        faces = np.frombuffer(data, {5123: "<u2", 5125: "<u4"}[a["componentType"]], a["count"], start).reshape(-1, 3)
        new = smooth(position, normal)
        column = on_columns(position, normal, new, faces)
        normal[column] = new[column]
        done += int(column.sum())
    target.write_bytes(raw[:28 + size] + bytes(data))
    return done


def check() -> None:
    """A 24-sided tube comes out radial, and a box keeps its corners."""
    step = 2 * np.pi / 24
    mid = (np.arange(24) + 0.5) * step

    def ring(a: np.ndarray) -> np.ndarray:
        return np.stack([np.cos(a), 0 * a, np.sin(a)], 1)

    where = np.concatenate([ring(mid - step / 2), ring(mid + step / 2)])
    assert np.abs(smooth(where, np.concatenate([ring(mid), ring(mid)])) - where).max() < 2e-3, "a tube's normals point away from its axis"
    faces = np.array([[1.0, 0, 0], [0, 0, 1.0]])
    assert np.array_equal(smooth(np.zeros((2, 3)), faces), faces), "a square corner stays sharp"


if __name__ == "__main__":
    check()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", type=Path)
    ap.add_argument("target", type=Path, nargs="?")
    ap.add_argument("--materials", default=COLUMNS)
    a = ap.parse_args()
    print(f"{patch(a.source, a.target or a.source, a.materials)} corners made round in {a.target or a.source}")
