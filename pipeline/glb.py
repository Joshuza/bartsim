"""glb.py : a finished station model as points in the world that can be read, moved and written back, with every other byte as it was."""
from __future__ import annotations

import json
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
from people_benches import line_points, to_track, turned  # noqa: E402,F401

TYPES, WIDTH = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}, {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


@dataclass(frozen=True)
class Part:
    node: str
    material: str
    place: tuple  # the node's shift and turn
    position: int  # accessors
    fields: dict  # every accessor that has one row per point, by name
    corners: int
    faces: np.ndarray


class Model:
    """Reads a .glb once; `put` changes numbers in its copy of the file, `bytes()` gives the file back."""

    def __init__(self, path: Path) -> None:
        data = path.read_bytes()
        self.name = path.stem
        self.size = struct.unpack("<I", data[12:16])[0]
        self.json = json.loads(data[20:20 + self.size])
        rest = data[28 + self.size:]
        views = self.json["bufferViews"]
        assert [a.get("bufferView") for a in self.json["accessors"]] == sorted({a["bufferView"] for a in self.json["accessors"]}), path
        self.blocks = [rest[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]] for v in views]
        self.head = data[:20]
        self.shared = self.unshare()
        self.parts = [self.part(n, p) for n in self.json["nodes"] if "mesh" in n for p in self.json["meshes"][n["mesh"]]["primitives"]]

    def part(self, node: dict, p: dict) -> Part:
        assert not {"matrix", "scale", "children"} & set(node), node.get("name")
        place = (tuple(node.get("translation", (0, 0, 0))), tuple(node.get("rotation", (0, 0, 0, 1))))
        return Part(node["name"], self.json["materials"][p["material"]]["name"], place, p["attributes"]["POSITION"], p["attributes"],
                    p["indices"], self.read(p["indices"])[:, 0].astype(int).reshape(-1, 3))

    def unshare(self) -> int:
        """Gives every part numbers of its own (the exporter stores equal lists once), and says how many lists were copied."""
        used, copied = set(), 0

        def own(i: int) -> int:
            nonlocal copied
            if i not in used:
                used.add(i)
                return i
            a, views = self.json["accessors"][i], self.json["bufferViews"]
            self.json["accessors"].append({**a, "bufferView": len(views)})
            views.append(dict(views[a["bufferView"]]))
            self.blocks.append(self.blocks[a["bufferView"]])
            copied += 1
            return len(self.json["accessors"]) - 1

        assert len({n["mesh"] for n in self.json["nodes"] if "mesh" in n}) == sum("mesh" in n for n in self.json["nodes"])
        for mesh in self.json["meshes"]:
            for p in mesh["primitives"]:
                p["attributes"] = {k: own(i) for k, i in p["attributes"].items()}
                p["indices"] = own(p["indices"])
        return copied

    def read(self, i: int) -> np.ndarray:
        a = self.json["accessors"][i]
        width = WIDTH[a["type"]]
        assert "byteStride" not in self.json["bufferViews"][a["bufferView"]] and not a.get("byteOffset")
        return np.frombuffer(self.blocks[a["bufferView"]], TYPES[a["componentType"]], a["count"] * width).reshape(-1, width).copy()

    def put(self, i: int, values: np.ndarray) -> None:
        """New numbers for an accessor; there may be more of them than before."""
        a = self.json["accessors"][i]
        if a["componentType"] == 5123 and a["type"] == "SCALAR" and values.max() > 65534:
            a["componentType"] = 5125
        if a["componentType"] in (5121, 5123):
            values = np.round(values)
        assert values.shape[1] == WIDTH[a["type"]]
        self.blocks[a["bufferView"]] = values.astype(TYPES[a["componentType"]]).tobytes()
        a["count"] = len(values)

    def longer(self, part: Part, faces: np.ndarray, pairs: np.ndarray, shares: np.ndarray) -> None:
        """The part with other triangles, and with new points at the end: each one lies between two old ones (pairs), that far along (shares)."""
        for i in part.fields.values():
            v = self.read(i).astype(float)
            between = v[pairs[:, 0]] * (1 - shares[:, None]) + v[pairs[:, 1]] * shares[:, None]
            if i == part.fields["NORMAL"]:
                between /= np.maximum(np.linalg.norm(between, axis=1), 1e-9)[:, None]
            self.put(i, np.r_[v, between])
        self.put(part.corners, faces.reshape(-1, 1))

    def file(self) -> bytes:
        """The file again. The box round each part's points is part of the header, so it is written fresh."""
        for p in self.parts:
            v = self.read(p.position)
            self.json["accessors"][p.position].update(min=v.min(0).tolist(), max=v.max(0).tolist())
        rest, at = [], 0
        for view, block in zip(self.json["bufferViews"], self.blocks):
            rest += [block, b"\0" * (-len(block) % 4)]
            view.update(byteOffset=at, byteLength=len(block))
            at += len(block) + (-len(block) % 4)
        self.json["buffers"][0]["byteLength"] = at
        text = json.dumps(self.json, separators=(",", ":"), ensure_ascii=False).encode()
        text += b" " * (-len(text) % 4)
        return self.head[:8] + struct.pack("<II", 28 + len(text) + at, len(text)) + self.head[16:20] + text + struct.pack("<I4s", at, b"BIN\0") + b"".join(rest)

    def world(self, part: Part) -> np.ndarray:
        return turned(self.read(part.position).astype(float), part.place[1]) + part.place[0]

    def normals(self, part: Part) -> np.ndarray:
        return turned(self.read(part.fields["NORMAL"]).astype(float), part.place[1])

    def back(self, part: Part, points: np.ndarray, shift: bool = True) -> np.ndarray:
        x, y, z, w = part.place[1]
        return turned(points - (part.place[0] if shift else 0), [-x, -y, -z, w])


def lines_of(name: str) -> list:
    """Each track at a station: (line's name, its points near the platform, +1 when the platform is on its left, platform start, end)."""
    found = []
    for f in ("centerline_red", "centerline_red_toward_millbrae", "centerline_red_millbrae", "centerline_red_millbrae_toward_millbrae"):
        for st in json.loads((ROOT / f"assets/sf/{f}.json").read_text())["stations"]:
            if st["name"] == name:
                p, a, b = line_points(f), st["s_platform_start"], st["s_platform_end"]
                near = p[(p[:, 0] > a - 120) & (p[:, 0] < b + 120)]
                found += [(f, near, way, a, b) for way in {"left": (1,), "right": (-1,)}.get(st["platform_side"], (1, -1))]
    return found
