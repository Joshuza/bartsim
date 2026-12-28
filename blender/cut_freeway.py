"""Cut a freeway model in two where no road runs beside the line, so a visitor only fetches the part near the train.

    tools/lidar/.venv/bin/python blender/cut_freeway.py IN.glb FOLDER [--install]

blender/build_open_air_freeway.py calls cut() after its export. The first part keeps the file's name, since other scripts
read it by that name, and the second gets a word more. A road never crosses a cut: cut() stops if one comes near it.
"""
import json
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
# stretch: (place of the cut along the Red Line in metres, the far part's word, whether the far part is the one north of it).
# red_north has no freeway from s 27000 to 37000. red_south has none along the tunnel from San Bruno to Colma, but for one
# road at South San Francisco (s -8000).
CUTS = {"red_north": (32000.0, "richmond", True), "red_south": (-6500.0, "airport", False)}
CLEAR_M = 500.0  # no road may come this near a cut
KINDS = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
WIDE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}


def read(raw: bytes) -> tuple[dict, bytes]:
    n = struct.unpack_from("<I", raw, 12)[0]
    return json.loads(raw[20:20 + n]), raw[28 + n:]


def column(doc: dict, blob: bytes, k: int) -> np.ndarray:
    a = doc["accessors"][k]
    view, kind = doc["bufferViews"][a["bufferView"]], np.dtype(KINDS[a["componentType"]])
    assert "byteStride" not in view, "one column to a view, as Blender writes them"
    start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
    return np.frombuffer(blob, kind, a["count"] * WIDE[a["type"]], start).reshape(-1, WIDE[a["type"]])


def part(doc: dict, blob: bytes, keep, name: str, s0: float, s1: float) -> bytes:
    """A model of the triangles keep() chooses by their corners (n, 3, 3), with only the materials and pictures they use."""
    out = bytearray()
    new = {"asset": doc["asset"], "scene": 0, "scenes": [{"name": "Scene", "nodes": [0]}], "accessors": [], "bufferViews": [], "materials": [],
           "textures": [], "images": [], "samplers": doc.get("samplers", []), "nodes": [{"extras": {"s0": s0, "s1": s1}, "mesh": 0, "name": name}]}
    pictures: dict[int, int] = {}

    def view(raw: bytes, **more) -> int:
        out.extend(b"\0" * (-len(out) % 4))
        new["bufferViews"].append({"buffer": 0, "byteOffset": len(out), "byteLength": len(raw), **more})
        out.extend(raw)
        return len(new["bufferViews"]) - 1

    def picture(k: int) -> int:
        if k not in pictures:
            texture, image = dict(doc["textures"][k]), dict(doc["images"][doc["textures"][k]["source"]])
            v = doc["bufferViews"][image["bufferView"]]
            image["bufferView"] = view(blob[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]])
            new["images"].append(image)
            new["textures"].append({**texture, "source": len(new["images"]) - 1})
            pictures[k] = len(new["textures"]) - 1
        return pictures[k]

    def moved(value):
        """A material with its pictures' new numbers: {"index": k} is a picture wherever it stands in one."""
        if isinstance(value, dict):
            return {key: picture(v) if key == "index" else moved(v) for key, v in value.items()}
        return [moved(v) for v in value] if isinstance(value, list) else value

    prims = []
    for prim in doc["meshes"][0]["primitives"]:
        corners = column(doc, blob, prim["indices"]).reshape(-1, 3)
        kept = corners[keep(column(doc, blob, prim["attributes"]["POSITION"])[corners])]
        if not len(kept):
            continue
        used, numbers = np.unique(kept, return_inverse=True)
        made = {"attributes": {}, "material": len(new["materials"])}
        for key, k in prim["attributes"].items():
            values, a = column(doc, blob, k)[used], doc["accessors"][k]
            entry = {"bufferView": view(values.tobytes(), target=34962), "componentType": a["componentType"], "count": len(values), "type": a["type"]}
            if key == "POSITION":
                entry |= {"min": values.min(0).tolist(), "max": values.max(0).tolist()}
            new["accessors"].append(entry)
            made["attributes"][key] = len(new["accessors"]) - 1
        small = len(used) < 65535
        raw = numbers.reshape(-1).astype("<u2" if small else "<u4").tobytes()
        new["accessors"].append({"bufferView": view(raw, target=34963), "componentType": 5123 if small else 5125, "count": kept.size, "type": "SCALAR"})
        made["indices"] = len(new["accessors"]) - 1
        new["materials"].append(moved(doc["materials"][prim["material"]]))
        prims.append(made)
    new["meshes"] = [{"name": name, "primitives": prims}]
    out.extend(b"\0" * (-len(out) % 4))
    new["buffers"] = [{"byteLength": len(out)}]
    head = json.dumps({k: v for k, v in new.items() if v != []}, separators=(",", ":")).encode()
    head += b" " * (-len(head) % 4)
    size = 12 + 8 + len(head) + 8 + len(out)
    return struct.pack("<4sII", b"glTF", 2, size) + struct.pack("<I4s", len(head), b"JSON") + head + struct.pack("<I4s", len(out), b"BIN\0") + bytes(out)


def cut(path: Path, folder: Path, stretch: str) -> list[tuple[Path, float, float]]:
    """Write both parts of the model at path into folder: [(file, s from, s to)]."""
    at, word, north = CUTS[stretch]
    doc, blob = read(path.read_bytes())
    assert len(doc["nodes"]) == 1 and set(doc["nodes"][0]) <= {"mesh", "name", "extras"}, "one mesh, standing where its points say"
    line = np.array(json.loads((SF / "centerline_red.json").read_text())["points"])[:, :4]
    k = int(np.abs(line[:, 0] - at).argmin())
    here, ahead = line[k, 1:3], line[min(k + 20, len(line) - 1), 1:3] - line[k - 20, 1:3]
    ahead = ahead / np.hypot(*ahead)

    def past(corners: np.ndarray) -> np.ndarray:
        """How far past the cut each triangle's corners lie, counted straight along the line's way there."""
        return (corners[..., 0] - here[0]) * ahead[0] + (-corners[..., 2] - here[1]) * ahead[1]

    whole = np.vstack([column(doc, blob, p["attributes"]["POSITION"])[column(doc, blob, p["indices"]).reshape(-1, 3)] for p in doc["meshes"][0]["primitives"]])
    away = past(whole)
    near = np.abs(away).min()
    assert near > CLEAR_M and not (np.sign(away.max(1)) != np.sign(away.min(1))).any(), f"a road comes within {near:.0f} m of the cut at s {at:.0f}"
    total, made = 0, []
    old = doc["nodes"][0]["extras"]
    for far in (False, True):
        beyond = far == north  # this part lies north of the cut
        keep = (lambda c: past(c)[:, 0] > 0) if beyond else (lambda c: past(c)[:, 0] < 0)
        mine = whole[keep(whole)].reshape(-1, 3)[:: 7]
        places = [float(line[np.hypot(*(line[:, 1:3] - (x, -z)).T).argmin(), 0]) for x, _, z in mine[:: max(1, len(mine) // 4000)]]
        # the outer end as the builder gave it, the end at the cut from the triangles, rounded out to 100 m
        s0, s1 = (float(np.floor(min(places) / 100) * 100), old["s1"]) if beyond else (old["s0"], float(np.ceil(max(places) / 100) * 100))
        name = f"freeway_{stretch}_{word}" if far else f"freeway_{stretch}"
        raw = part(doc, blob, keep, f"open_air_{name}", s0, s1)
        total += sum(raw_doc["count"] // 3 for raw_doc in (read(raw)[0]["accessors"][p["indices"]] for p in read(raw)[0]["meshes"][0]["primitives"]))
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{name}.glb").write_bytes(raw)
        made.append((folder / f"{name}.glb", s0, s1))
    assert total == len(whole), "every triangle is in one part"
    return made


def register(parts: list[tuple[Path, float, float]], route: str | None, folder: Path = SF / "models.d") -> None:
    """The entries the game finds the parts by; then run pipeline/build_models_index.py."""
    for path, s0, s1 in parts:
        entry = {"url": f"sf/open_air/{path.name}", "kind": "above_ground", **({"route": route} if route else {}),
                 "name": f"Freeway beside the track, s {s0:.0f} to {s1:.0f}", "s0": s0, "s1": s1}
        (folder / f"open_air_{path.stem}.json").write_text(json.dumps(entry, indent=1) + "\n")


if __name__ == "__main__":
    source = Path(sys.argv[1])
    parts = cut(source, Path(sys.argv[2]), source.stem.removeprefix("freeway_"))
    if "--install" in sys.argv:
        register(parts, "red")
    for path, s0, s1 in parts:
        print(f"{path.name}: s {s0:.0f} to {s1:.0f}, {path.stat().st_size / 1e6:.1f} MB")
