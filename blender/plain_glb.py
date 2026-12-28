"""Write a small .glb model from lists of faces, without opening Blender.

For models made wholly of shapes worked out in numbers (blender/build_crossovers.py, blender/build_wayside_signals.py): they
build in seconds with plain Python, so they need no turn in the Blender queue.

Points come in as Blender's east, north, up and are written as glTF's east, up, south. Faces run anticlockwise seen from
outside. Copies of one mesh are written with EXT_mesh_gpu_instancing, which three.js draws in one call:
https://github.com/KhronosGroup/glTF/tree/main/extensions/2.0/Vendor/EXT_mesh_gpu_instancing

Self check:  python3 blender/plain_glb.py
"""
from __future__ import annotations

import json
import math
import struct
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

FLOAT, UINT = 5126, 5125  # glTF's component types
SHARP_COS = math.cos(math.radians(40))  # faces that meet at less than this angle shade as one curve, as build_track.py's


def to_gltf(points: np.ndarray) -> np.ndarray:
    """East, north, up to east, up, south."""
    p = np.asarray(points, float)
    return np.stack([p[..., 0], p[..., 2], -p[..., 1]], axis=-1)


def area_normal(face: np.ndarray) -> np.ndarray:
    """A flat face's normal, as long as twice its area."""
    return np.cross(face, np.roll(face, -1, axis=0)).sum(axis=0)


@dataclass
class Glb:
    gltf: dict = field(default_factory=lambda: {key: [] for key in ("nodes", "meshes", "materials", "accessors", "bufferViews")})
    data: bytearray = field(default_factory=bytearray)

    def view(self, raw: bytes) -> int:
        self.data += b"\0" * (-len(self.data) % 4)
        self.gltf["bufferViews"].append({"buffer": 0, "byteOffset": len(self.data), "byteLength": len(raw)})
        self.data += raw
        return len(self.gltf["bufferViews"]) - 1

    def accessor(self, values: np.ndarray, bounds: bool = False) -> int:
        whole = values.dtype.kind == "u"
        kept = values.astype("<u4" if whole else "<f4")
        kind = "SCALAR" if kept.ndim == 1 else f"VEC{kept.shape[1]}"
        entry = {"bufferView": self.view(kept.tobytes()), "componentType": UINT if whole else FLOAT, "count": len(kept), "type": kind}
        if bounds:
            entry |= {"min": kept.min(axis=0).tolist(), "max": kept.max(axis=0).tolist()}
        self.gltf["accessors"].append(entry)
        return len(self.gltf["accessors"]) - 1

    def picture(self, raw: bytes, mime: str) -> int:
        self.gltf.setdefault("images", []).append({"bufferView": self.view(raw), "mimeType": mime})
        self.gltf["samplers"] = [{"magFilter": 9729, "minFilter": 9987}]  # linear, with smaller copies for far off
        self.gltf.setdefault("textures", []).append({"sampler": 0, "source": len(self.gltf["images"]) - 1})
        return len(self.gltf["textures"]) - 1

    def material(self, name: str, colour: tuple, metallic: float, roughness: float, picture: int | None = None,
                 glow: tuple | None = None, strength: float = 1.0, two_sided: bool = False, glow_picture: int | None = None, see_through: bool = False) -> None:
        """colour and glow are linear. With a picture, it takes the colour's place, and the glow's where there is one (unless that has its own)."""
        surface: dict = {"metallicFactor": metallic, "roughnessFactor": roughness}
        entry: dict = {"name": name, "pbrMetallicRoughness": surface}
        if picture is None:
            surface["baseColorFactor"] = [*colour, 1.0]
        else:
            surface["baseColorTexture"] = {"index": picture}
        if glow:
            entry["emissiveFactor"] = list(glow)
            entry["extensions"] = {"KHR_materials_emissive_strength": {"emissiveStrength": strength}}
            self.uses("KHR_materials_emissive_strength")
            if picture is not None:
                entry["emissiveTexture"] = {"index": picture if glow_picture is None else glow_picture}
        if see_through:
            entry["alphaMode"] = "BLEND"
        if two_sided:
            entry["doubleSided"] = True
        self.gltf["materials"].append(entry)

    def uses(self, extension: str) -> None:
        used = self.gltf.setdefault("extensionsUsed", [])
        if extension not in used:
            used.append(extension)

    def primitive(self, material: str, faces: list[np.ndarray], uvs: list[np.ndarray] | None) -> dict:
        """The faces of one material; points that share place, normal and picture place are kept once."""
        sizes = [area_normal(f) for f in faces]
        units = [n / max(np.linalg.norm(n), 1e-12) for n in sizes]
        meeting: dict[tuple, list[int]] = {}
        for i, face in enumerate(faces):
            for p in face:
                meeting.setdefault(tuple(np.round(p, 4)), []).append(i)
        index: dict[tuple, int] = {}
        rows, triangles = [], []
        for i, face in enumerate(faces):
            if np.linalg.norm(sizes[i]) < 1e-9:
                continue  # a strip that tapers to nothing
            corners = []
            for k, p in enumerate(face):
                beside = [sizes[j] for j in meeting[tuple(np.round(p, 4))] if units[j] @ units[i] >= SHARP_COS]
                normal = np.sum(beside, axis=0)
                row = (*p, *(normal / np.linalg.norm(normal)), *(uvs[i][k] if uvs else ()))
                corners.append(index.setdefault(tuple(np.round(row, 5)), len(rows)))
                if corners[-1] == len(rows):
                    rows.append(row)
            triangles += [(corners[0], corners[k], corners[k + 1]) for k in range(1, len(corners) - 1)]
        table = np.array(rows)
        attributes = {"POSITION": self.accessor(table[:, :3], bounds=True), "NORMAL": self.accessor(table[:, 3:6])}
        if uvs:
            attributes["TEXCOORD_0"] = self.accessor(table[:, 6:8])
        names = [m["name"] for m in self.gltf["materials"]]
        return {"attributes": attributes, "indices": self.accessor(np.array(triangles, np.uint32).ravel()), "material": names.index(material)}

    def node(self, name: str, origin: np.ndarray, parts: dict[str, tuple[list, list | None]], extras: dict) -> dict:
        """One object. parts: material to (faces, their picture places or None), in metres east, north and up of origin."""
        made = [self.primitive(key, [to_gltf(f) for f in faces], [np.asarray(u, float) for u in uvs] if uvs else None)
                for key, (faces, uvs) in parts.items()]
        self.gltf["meshes"].append({"name": name, "primitives": made})
        node = {"name": name, "mesh": len(self.gltf["meshes"]) - 1, "translation": to_gltf(origin).tolist(), "extras": extras}
        self.gltf["nodes"].append(node)
        return node

    def again(self, name: str, origin: np.ndarray, like: dict, extras: dict) -> dict:
        """One more object with the mesh of a node made before, which is kept in the file once."""
        node = {"name": name, "mesh": like["mesh"], "translation": to_gltf(origin).tolist(), "extras": extras}
        self.gltf["nodes"].append(node)
        return node

    def copies(self, node: dict, places: np.ndarray, turns: np.ndarray, scales: np.ndarray) -> None:
        """Draw the node's mesh once per row: places (n, 3) from its origin, turns (n, 4) as x, y, z, w, scales (n, 3), all glTF's."""
        rows = {"TRANSLATION": places, "ROTATION": turns, "SCALE": scales}
        node["extensions"] = {"EXT_mesh_gpu_instancing": {"attributes": {key: self.accessor(v) for key, v in rows.items()}}}
        self.uses("EXT_mesh_gpu_instancing")

    def write(self, path: Path) -> str:
        """Writes the file and says what is in it."""
        self.data += b"\0" * (-len(self.data) % 4)
        head = {"asset": {"version": "2.0", "generator": "bartsim blender/plain_glb.py"}, "scene": 0,
                "scenes": [{"nodes": list(range(len(self.gltf["nodes"])))}], "buffers": [{"byteLength": len(self.data)}], **self.gltf}
        text = json.dumps(head, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(self.data)) + struct.pack("<II", len(text), 0x4E4F534A)
                         + text + struct.pack("<II", len(self.data), 0x004E4942) + self.data)
        count = self.gltf["accessors"]
        tris = sum(count[p["indices"]]["count"] // 3 for m in self.gltf["meshes"] for p in m["primitives"])
        boxes = [n["extensions"]["EXT_mesh_gpu_instancing"]["attributes"]["SCALE"] for n in self.gltf["nodes"] if "extensions" in n]
        return f"{path.name}: {path.stat().st_size / 1e3:.0f} kB, {tris:,} triangles, {sum(count[b]['count'] for b in boxes)} copies"


def turn_of(ahead: np.ndarray) -> list[float]:
    """The turn (x, y, z, w) that takes glTF's x to a direction given east, north, up, keeping the sides level."""
    x = to_gltf(ahead / np.linalg.norm(ahead))
    yaw, pitch = math.atan2(-x[2], x[0]) / 2, math.asin(float(np.clip(x[1], -1, 1))) / 2
    (sy, cy), (sp, cp) = (math.sin(yaw), math.cos(yaw)), (math.sin(pitch), math.cos(pitch))
    return [sy * sp, sy * cp, cy * sp, cy * cp]  # up's axis first, then the sideways one


def check() -> None:
    for ahead in ([1, 0, 0], [0, 1, 0.1], [-3, 2, -0.2]):
        x, y, z, w = turn_of(np.array(ahead, float))
        turned = [1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)]
        assert np.allclose(turned, to_gltf(np.array(ahead) / np.linalg.norm(ahead))), "a copy points the wrong way"
        assert abs(2 * (y * z - w * x)) < 1e-9, "a copy lies on its side"
    square = np.array([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], float)
    glb = Glb()
    glb.material("m", (1, 1, 1), 0, 1)
    part = glb.primitive("m", [to_gltf(square), to_gltf(square[::-1] - [0, 0, 1])], None)
    start = glb.gltf["bufferViews"][glb.gltf["accessors"][part["attributes"]["NORMAL"]]["bufferView"]]["byteOffset"]
    normals = np.frombuffer(bytes(glb.data[start:start + 96]), "<f4").reshape(8, 3)
    assert (normals[:4] == [0, 1, 0]).all() and (normals[4:] == [0, -1, 0]).all(), "a face looks the wrong way"
    print("plain_glb ok")


if __name__ == "__main__":
    check()
