"""Lay a train car's printed signs and screens flat on what is behind them.

The car builders place a sign by one distance from a smooth wall, but the walls bend and the signs lie on frames, posts and
panels too, so they floated 3 to 23 mm off. This measures the gap behind every flat piece and closes it. Run it on a car after
building it and before `npm run optimize`; sim/test/saloonSigns.test.js fails until that is done.

  tools/lidar/.venv/bin/python pipeline/lay_signs.py built_car.glb laid_car.glb

A sign on a flat place moves back. One over a bend is cut in ROWS that follow it. A plate that stands well clear of
one smooth wall goes back to it in the same way: they are printed film, and sides on it made a white block of it. A framed picture, closed on three sides, stays. Nothing but the signs and screens is touched.
"""
from __future__ import annotations

import json
import re
import struct
import sys
from pathlib import Path
from typing import NamedTuple

import numpy as np

from check_signs import SIDES, first_hit, pieces

MOVES = re.compile(r"saloon_(signs|glow)$")
REST_M = {"fotf": 0.0024, "legacy": 0.0022}  # under 2 mm a web copy's rounding makes sign and wall flicker (check_flicker.py)
MOST_M = {"fotf": 0.015, "legacy": 0.026}  # what stands off further is meant to
REACH_M = 0.06
BEND_M, ROWS = 0.0008, 12
SMOOTH_M = 0.003  # the wall behind a plate is one smooth wall when its distance changes by less
TYPES = {5126: "f4", 5123: "u2", 5125: "u4", 5121: "u1"}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
GRID = np.array([(a, b, 6 - a - b) for a in range(7) for b in range(7 - a)], float) / 6  # places to measure from in a triangle


class Part(NamedTuple):
    """One primitive in its place in the car."""
    primitive: dict
    place: np.ndarray  # its 4 x 4 matrix
    triangles: np.ndarray
    material: str


class Card(NamedTuple):
    """One flat piece of a sign: which triangles of which part, the way it faces, and the model's triangles close by."""
    part: int
    triangles: np.ndarray
    normal: np.ndarray
    near: np.ndarray


class Glb:
    """A glTF file whose numbers can be read, changed in place and added to."""

    def __init__(self, path: Path):
        raw = path.read_bytes()
        size = struct.unpack("<I", raw[12:16])[0]
        self.json, self.body = json.loads(raw[20:20 + size]), bytearray(raw[28 + size:])
        self.body += b"\0" * (-len(self.body) % 4)  # what add() puts after it has to start at a multiple of 4

    def read(self, index: int) -> np.ndarray:
        a = self.json["accessors"][index]
        view, kind, width = self.json["bufferViews"][a["bufferView"]], np.dtype(TYPES[a["componentType"]]), WIDTH[a["type"]]
        start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.ndarray((a["count"], width), kind, self.body, start, (view.get("byteStride", 0) or kind.itemsize * width, kind.itemsize))

    def add(self, like: int, data: np.ndarray, target: int) -> int:
        """A new accessor with `data`, otherwise as accessor `like`."""
        a, bytes_ = dict(self.json["accessors"][like]), data.tobytes()
        self.json["bufferViews"].append({"buffer": 0, "byteOffset": len(self.body), "byteLength": len(bytes_), "target": target})
        self.body = self.body + bytes_ + b"\0" * (-len(bytes_) % 4)
        a.update(bufferView=len(self.json["bufferViews"]) - 1, count=len(data), componentType=next(k for k, v in TYPES.items() if v == data.dtype.str[1:]))
        a.pop("byteOffset", None)
        self.json["accessors"].append(a)
        self.note_range(len(self.json["accessors"]) - 1, data)
        return len(self.json["accessors"]) - 1

    def note_range(self, index: int, data: np.ndarray) -> None:
        a = self.json["accessors"][index]
        if "min" in a:
            a["min"], a["max"] = data.min(0).tolist(), data.max(0).tolist()

    def write(self, path: Path) -> None:
        self.json["buffers"][0]["byteLength"] = len(self.body)
        text = json.dumps(self.json, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        path.write_bytes(struct.pack("<IIIII", 0x46546C67, 2, 28 + len(text) + len(self.body), len(text), 0x4E4F534A) + text
                         + struct.pack("<II", len(self.body), 0x004E4942) + self.body)

    def parts(self) -> list[Part]:
        found = []

        def walk(index: int, above: np.ndarray) -> None:
            node = self.json["nodes"][index]
            place = above @ matrix(node)
            if "mesh" in node and "EXT_mesh_gpu_instancing" not in node.get("extensions", {}):
                for p in self.json["meshes"][node["mesh"]]["primitives"]:
                    found.append(Part(p, place, self.read(p["indices"]).reshape(-1, 3), self.json["materials"][p["material"]]["name"]))
            for child in node.get("children", []):
                walk(child, place)

        for root in self.json["scenes"][self.json.get("scene", 0)]["nodes"]:
            walk(root, np.eye(4))
        return found


def matrix(node: dict) -> np.ndarray:
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(4, 4).T
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    turn = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    out = np.eye(4)
    out[:3, :3], out[:3, 3] = turn * node.get("scale", (1, 1, 1)), node.get("translation", (0, 0, 0))
    return out


def to_car(points: np.ndarray, place: np.ndarray) -> np.ndarray:
    return points @ place[:3, :3].T + place[:3, 3]


def from_car(points: np.ndarray, place: np.ndarray) -> np.ndarray:
    return to_car(points, np.linalg.inv(place))


def find_cards(glb: Glb, parts: list[Part], moves: re.Pattern = MOVES) -> list[tuple[Card, np.ndarray]]:
    """Every flat piece of a sign or a screen, with its corners in the car."""
    corners = np.concatenate([to_car(glb.read(p.primitive["attributes"]["POSITION"]), p.place)[p.triangles] for p in parts]).astype(float)
    owner = np.concatenate([np.full(len(p.triangles), k) for k, p in enumerate(parts)])
    number = np.concatenate([np.arange(len(p.triangles)) for p in parts])
    cross = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    size = np.linalg.norm(cross, axis=1)
    mine = np.flatnonzero(np.array([bool(moves.search(p.material)) for p in parts])[owner] & (size > 1e-9))
    flat = pieces(corners[mine], cross[mine] / size[mine, None])
    group = np.unique(flat * len(parts) + owner[mine], return_inverse=True)[1]  # triangles are numbered per part: a card stays in one
    low, high, found = corners.min(1), corners.max(1), []
    for of in np.split(mine[np.argsort(group, kind="stable")], np.cumsum(np.bincount(group))[:-1]):
        points = corners[of].reshape(-1, 3)
        near = np.flatnonzero(((low <= points.max(0) + REACH_M) & (high >= points.min(0) - REACH_M)).all(1))
        found.append((Card(owner[of[0]], number[of], cross[of[0]] / size[of[0]], corners[near[~np.isin(near, of)]]), corners[of]))
    return found


def closed_sides(card: Card, corners: np.ndarray, gap: float) -> int:
    """How many of the four sides of the gap behind the card are closed."""
    n, points = card.normal, corners.reshape(-1, 3)
    u = np.cross(n, [0, 1, 0] if abs(n[1]) < 0.9 else [1, 0, 0])
    u /= np.linalg.norm(u)
    start = (points.mean(0) - n * gap / 2)[None]
    edges = [(way, ((points - start) @ way).max()) for way in (u, -u, np.cross(n, u), -np.cross(n, u))]
    return sum(first_hit(start, way, card.near, edge + 0.031)[0] < edge + 0.03 for way, edge in edges)


def lay(path: Path, out: Path) -> dict[str, int]:
    glb, fleet = Glb(path), "fotf" if "fotf" in path.name else "legacy"
    rest, most, parts = REST_M[fleet], MOST_M[fleet], glb.parts()
    moved, bent, seen = 0, [], set()
    for card, corners in find_cards(glb, parts):
        middle = corners.reshape(-1, 3).mean(0)
        places = middle + (np.einsum("kj,ijl->ikl", GRID, corners).reshape(-1, 3) - middle) * 0.98
        gaps = first_hit(places - card.normal * 1e-5, -card.normal, card.near, REACH_M)
        gaps = gaps[gaps < REACH_M - 1e-6]
        if len(gaps) < len(places) / 2:  # it hangs free
            continue
        least, usual, widest = gaps.min(), float(np.median(gaps)), gaps.max()
        if usual <= rest + 1e-4 or closed_sides(card, corners, usual) >= SIDES:
            continue
        whole = len(card.triangles) == 2
        if usual > most:
            bent += [card] if fleet == "fotf" and whole and widest - least < SMOOTH_M else []
        elif whole and widest - least > BEND_M and widest < MOST_M["legacy"] and least > 0.0005:
            bent.append(card)
        elif least - rest > 1e-4:
            index = parts[card.part].primitive["attributes"]["POSITION"]
            corner = np.unique(parts[card.part].triangles[card.triangles])
            if (index, corner[0]) in seen:  # the same mesh, drawn twice
                continue
            seen.update((index, c) for c in corner)
            position = glb.read(index)
            position[corner] -= (np.linalg.inv(parts[card.part].place[:3, :3]) @ card.normal * (least - rest)).astype("f4")
            glb.note_range(index, position)
            moved += 1
    for k in sorted({c.part for c in bent}):
        rebuild(glb, parts[k], [c for c in bent if c.part == k], rest)
    glb.write(out)
    return {"moved": moved, "cut in rows": len(bent)}


def rebuild(glb: Glb, part: Part, bent: list[Card], rest: float) -> None:
    """Write the part again with these cards cut in rows."""
    named = part.primitive["attributes"]
    columns = {name: glb.read(index).copy() for name, index in named.items()}
    gone = np.concatenate([c.triangles for c in bent])
    triangles = [part.triangles[~np.isin(np.arange(len(part.triangles)), gone)]]
    for card in bent:
        first = len(columns["POSITION"])
        new, faces = rows(card, part, columns, rest)
        columns = {name: np.concatenate([columns[name], new[name].astype(columns[name].dtype)]) for name in columns}
        triangles.append(faces + first)
    for name in columns:
        named[name] = glb.add(named[name], columns[name], 34962)
    part.primitive["indices"] = glb.add(part.primitive["indices"], np.concatenate(triangles).astype("u4").reshape(-1, 1), 34963)


def rows(card: Card, part: Part, columns: dict, rest: float) -> tuple[dict, np.ndarray]:
    """The card in ROWS from its foot to its head, each edge laid on what is behind it."""
    corner = np.unique(part.triangles[card.triangles])
    at, n = to_car(columns["POSITION"][corner], part.place), card.normal
    middle = at.mean(0)
    up = np.array([0, 1, 0.0]) - n * n[1]
    up /= np.linalg.norm(up)
    high, right = np.sign((at - middle) @ up), np.sign((at - middle) @ np.cross(up, n))
    left_foot, right_foot, right_head, left_head = (corner[np.argmax(right * r + high * h)] for r, h in ((-1, -1), (1, -1), (1, 1), (-1, 1)))
    t, across, new = np.repeat(np.linspace(0, 1, ROWS + 1), 2)[:, None], np.tile([0.0, 1.0], ROWS + 1)[:, None], {}
    for name, column in columns.items():
        a, b, c, d = (column[k].astype(float) for k in (left_foot, right_foot, right_head, left_head))
        new[name] = (a * (1 - across) + b * across) * (1 - t) + (d * (1 - across) + c * across) * t
    where = to_car(new["POSITION"], part.place)
    gap = first_hit(middle + (where - middle) * 0.985 - n * 1e-5, -n, card.near, REACH_M).reshape(-1, 2).min(1)
    met = gap < REACH_M - 1e-6
    gap = np.interp(np.arange(len(gap)), np.flatnonzero(met), gap[met])
    new["POSITION"] = from_car(where - n * (np.repeat(gap, 2) - rest)[:, None], part.place)
    k = 2 * np.arange(ROWS)
    return new, np.concatenate([np.stack([k, k + 1, k + 3], 1), np.stack([k, k + 3, k + 2], 1)])


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    print(Path(sys.argv[2]).name, lay(Path(sys.argv[1]), Path(sys.argv[2])))


if __name__ == "__main__":
    main()
