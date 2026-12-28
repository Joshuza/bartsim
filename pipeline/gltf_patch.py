"""gltf_patch.py: change single primitives of a .glb and leave every other byte of its data as it was."""
from __future__ import annotations

import json
import struct
from pathlib import Path

import numpy as np

TYPES = {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4"}
CODES = {np.dtype("<f4"): 5126, np.dtype("<u2"): 5123, np.dtype("<u4"): 5125}


class Patch:
    def __init__(self, path: Path) -> None:
        raw = path.read_bytes()
        size = struct.unpack_from("<I", raw, 12)[0]
        self.g, self.blob = json.loads(raw[20:20 + size]), raw[28 + size:]
        self.views = [self.blob[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]] for v in self.g["bufferViews"]]

    def array(self, index: int) -> np.ndarray:
        a = self.g["accessors"][index]
        wide = {v: k for k, v in TYPES.items()}[a["type"]]
        kind = {v: k for k, v in CODES.items()}[a["componentType"]]
        assert "byteStride" not in self.g["bufferViews"][a["bufferView"]] and not a.get("sparse")
        return np.frombuffer(self.views[a["bufferView"]], kind, a["count"] * wide, a.get("byteOffset", 0)).reshape(-1, wide)

    def view(self, data: bytes, target: int | None = None) -> int:
        self.g["bufferViews"].append({"buffer": 0, "byteLength": len(data), **({"target": target} if target else {})})
        self.views.append(data)
        return len(self.views) - 1

    def accessor(self, values: np.ndarray, target: int = 34962) -> int:
        values = np.ascontiguousarray(values)
        box = {"min": values.min(0).tolist(), "max": values.max(0).tolist()} if target == 34962 and values.shape[1] == 3 else {}
        self.g["accessors"].append({"bufferView": self.view(values.tobytes(), target), "componentType": CODES[values.dtype],
                                    "count": len(values), "type": TYPES[values.shape[1]], **box})
        return len(self.g["accessors"]) - 1

    def primitive(self, material: int, data: dict[str, np.ndarray], faces: np.ndarray) -> dict:
        assert faces.max() < 65536
        return {"attributes": {k: self.accessor(v.astype("<f4")) for k, v in data.items()},
                "indices": self.accessor(faces.reshape(-1, 1).astype("<u2"), 34963), "material": material}

    def write(self, path: Path) -> None:
        """Repacked without the data nothing uses any more."""
        used = sorted({i for m in self.g["meshes"] for p in m["primitives"] for i in (*p["attributes"].values(), p["indices"])})
        new = {old: k for k, old in enumerate(used)}
        for m in self.g["meshes"]:
            for p in m["primitives"]:
                p["attributes"] = {k: new[v] for k, v in p["attributes"].items()}
                p["indices"] = new[p["indices"]]
        self.g["accessors"] = [self.g["accessors"][i] for i in used]
        holders = self.g["accessors"] + [i for i in self.g["images"] if "bufferView" in i]
        keep = sorted({h["bufferView"] for h in holders})
        place = {old: k for k, old in enumerate(keep)}
        for h in holders:
            h["bufferView"] = place[h["bufferView"]]
        out, views = bytearray(), []
        for old in keep:
            out += b"\0" * (-len(out) % 4)
            views.append({**self.g["bufferViews"][old], "byteOffset": len(out)})
            out += self.views[old]
        out += b"\0" * (-len(out) % 4)
        self.g["bufferViews"], self.g["buffers"] = views, [{"byteLength": len(out)}]
        text = json.dumps(self.g, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        head = struct.pack("<4sIIII", b"glTF", 2, 28 + len(text) + len(out), len(text), 0x4E4F534A)
        path.write_bytes(head + text + struct.pack("<II", len(out), 0x004E4942) + out)
