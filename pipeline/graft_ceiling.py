"""Puts a ceiling baked on its own (blender/north_berkeley_ceiling_bake.py) into the finished North Berkeley model.

    graft_ceiling.py LIVE.glb OUT.glb CEILING.glb ...

Takes the old ceiling's surfaces out of LIVE, adds each CEILING piece to the part of the station with the same name, and leaves what
nothing uses any more out of the file. Everything else keeps its place, its paint and its light."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lay_signs import Glb, matrix  # noqa: E402

CEILING = ("stn_nb_louvre", "stn_nb_ceiling", "stn_nb_beam_foot")
OLD_FOOT, WELL_M = "stn_nb_flange", 1.5  # the same paint also covers the coping of the well, this far over the ceiling
VOID_OLD, VOID_NEW = (0.015, 0.015, 0.015), (0.060, 0.055, 0.048)  # the dark space over the tracks (build_station_north_berkeley.VOID)


def first_name(glb: Glb, p: dict) -> str:
    return glb.json["materials"][p["material"]]["name"].split(".")[0]


def keep_triangles(glb: Glb, p: dict, keep: np.ndarray) -> None:
    tri = glb.read(p["indices"]).reshape(-1, 3)[keep]
    p["indices"] = glb.add(p["indices"], np.ascontiguousarray(tri.reshape(-1, 1)), 34963)


def take_out(glb: Glb, node: dict) -> int:
    """The old ceiling's triangles leave this part of the station. Returns how many."""
    mesh, gone = glb.json["meshes"][node["mesh"]], 0
    heights = [glb.read(p["attributes"]["POSITION"])[:, 1] for p in mesh["primitives"] if first_name(glb, p) in CEILING[:2]]
    top = max((h.max() for h in heights if len(h)), default=None)
    kept = []
    for p in mesh["primitives"]:
        name, tri = first_name(glb, p), glb.read(p["indices"]).reshape(-1, 3)
        if name in CEILING:
            gone += len(tri)
            continue
        if name == OLD_FOOT and top is not None:
            high = glb.read(p["attributes"]["POSITION"])[:, 1][tri].min(1) > top + WELL_M
            gone += int((~high).sum())
            if not high.any():
                continue
            keep_triangles(glb, p, high)
        kept.append(p)
    mesh["primitives"] = kept
    return gone


def lighten_void(glb: Glb, node: dict) -> int:
    """The dark space's paint, held in the corners' colours of the merged plain paints."""
    n = 0
    for p in glb.json["meshes"][node["mesh"]]["primitives"]:
        if "COLOR_0" not in p["attributes"]:
            continue
        index = p["attributes"]["COLOR_0"]
        colour = glb.read(index)
        top = {"u1": 255.0, "u2": 65535.0}.get(colour.dtype.str[1:], 1.0)
        hit = np.all(np.abs(colour[:, :3] / top - VOID_OLD) < 0.0015, axis=1)
        if hit.any():
            new = np.ascontiguousarray(colour.copy())
            new[hit, :3] = np.array(VOID_NEW) * top
            p["attributes"]["COLOR_0"] = glb.add(index, new, 34962)
            n += int(hit.sum())
    return n


def view_bytes(glb: Glb, index: int) -> bytes:
    v = glb.json["bufferViews"][index]
    return bytes(glb.body[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]])


def bring_material(live: Glb, new: Glb, index: int, seen: dict) -> int:
    """A copy of new's material in live, with its pictures. seen: pictures by their bytes, to store each once."""
    m = json.loads(json.dumps(new.json["materials"][index]))
    for slot in (m.get("pbrMetallicRoughness", {}).get("baseColorTexture"), m.get("emissiveTexture")):
        if slot is None:
            continue
        texture = dict(new.json["textures"][slot["index"]])
        picture = dict(new.json["images"][texture["source"]])
        data = view_bytes(new, picture["bufferView"])
        if data not in seen:
            live.json["bufferViews"].append({"buffer": 0, "byteOffset": len(live.body), "byteLength": len(data)})
            live.body = live.body + data + b"\0" * (-len(data) % 4)
            live.json["images"].append({**picture, "bufferView": len(live.json["bufferViews"]) - 1})
            texture["source"] = len(live.json["images"]) - 1
            if "sampler" in texture:
                live.json["samplers"].append(new.json["samplers"][texture["sampler"]])
                texture["sampler"] = len(live.json["samplers"]) - 1
            live.json["textures"].append(texture)
            seen[data] = len(live.json["textures"]) - 1
        slot["index"] = seen[data]
    live.json["materials"].append(m)
    return len(live.json["materials"]) - 1


def add_piece(live: Glb, new: Glb, seen: dict) -> int:
    count = 0
    for piece in [n for n in new.json["nodes"] if "mesh" in n]:
        node = next(n for n in live.json["nodes"] if n.get("name") == piece["name"])
        move = np.linalg.inv(matrix(node)) @ matrix(piece)
        for p in new.json["meshes"][piece["mesh"]]["primitives"]:
            made = {"material": bring_material(live, new, p["material"], seen), "attributes": {}}
            for name in ("POSITION", "NORMAL", "TEXCOORD_0", "TEXCOORD_1"):
                old = p["attributes"][name]
                data = np.ascontiguousarray(new.read(old)).copy()
                if name == "POSITION":
                    data = (data.astype(float) @ move[:3, :3].T + move[:3, 3]).astype(np.float32)
                elif name == "NORMAL":
                    data = (data.astype(float) @ move[:3, :3].T).astype(np.float32)
                made["attributes"][name] = bring_accessor(live, new, old, data, 34962)
            tri = np.ascontiguousarray(new.read(p["indices"]))
            made["indices"] = bring_accessor(live, new, p["indices"], tri, 34963)
            live.json["meshes"][node["mesh"]]["primitives"].append(made)
            count += len(tri) // 3
    return count


def bring_accessor(live: Glb, new: Glb, index: int, data: np.ndarray, target: int) -> int:
    live.json["accessors"].append(dict(new.json["accessors"][index]))
    return live.add(len(live.json["accessors"]) - 1, data, target)


def drop_loose_corners(glb: Glb, p: dict) -> None:
    """Leaves out the corners no triangle of this part uses any more."""
    tri = glb.read(p["indices"]).reshape(-1)
    used, new = np.unique(tri, return_inverse=True)
    if len(used) == glb.json["accessors"][p["attributes"]["POSITION"]]["count"]:
        return
    p["attributes"] = {k: glb.add(i, np.ascontiguousarray(glb.read(i)[used]), 34962) for k, i in p["attributes"].items()}
    kind = np.uint16 if len(used) < 65535 else np.uint32
    p["indices"] = glb.add(p["indices"], np.ascontiguousarray(new.reshape(-1, 1).astype(kind)), 34963)


def compact(glb: Glb) -> None:
    """Leaves out the corners, accessors, pictures and materials nothing uses, and their bytes."""
    j = glb.json
    for m in j["meshes"]:
        m["primitives"] = [p for p in m["primitives"] if j["accessors"][p["indices"]]["count"]]
        for p in m["primitives"]:
            drop_loose_corners(glb, p)

    def keep(name: str, used: list[int]) -> dict[int, int]:
        order = sorted(set(used))
        j[name] = [j[name][i] for i in order]
        return {old: k for k, old in enumerate(order)}

    prims = [p for m in j["meshes"] for p in m["primitives"]]
    known = {"POSITION", "NORMAL", "TEXCOORD_0", "TEXCOORD_1", "COLOR_0", "TANGENT"}
    assert all(set(p["attributes"]) <= known and "targets" not in p for p in prims) and not j.get("skins") and not j.get("animations")
    assert not any("extensions" in n for n in j["nodes"]), "an instanced part keeps accessors of its own"
    to = keep("materials", [p["material"] for p in prims])
    for p in prims:
        p["material"] = to[p["material"]]
    to = keep("accessors", [i for p in prims for i in (*p["attributes"].values(), p["indices"])])
    for p in prims:
        p["attributes"], p["indices"] = {k: to[i] for k, i in p["attributes"].items()}, to[p["indices"]]

    def slots(value) -> list[dict]:
        if isinstance(value, list):
            return [s for v in value for s in slots(v)]
        if not isinstance(value, dict):
            return []
        return [s for k, v in value.items() for s in ([v] if k.endswith("Texture") else slots(v))]

    used = [s for m in j["materials"] for s in slots(m)]
    to = keep("textures", [s["index"] for s in used])
    for s in used:
        s["index"] = to[s["index"]]
    to = keep("images", [t["source"] for t in j["textures"]])
    for t in j["textures"]:
        t["source"] = to[t["source"]]
    holders = [*j["accessors"], *j["images"]]
    body, moved = bytearray(), {}
    views = []
    for h in holders:
        old = h["bufferView"]
        if old not in moved:
            data = view_bytes(glb, old)
            views.append({**j["bufferViews"][old], "byteOffset": len(body)})
            body += data + b"\0" * (-len(data) % 4)
            moved[old] = len(views) - 1
        h["bufferView"] = moved[old]
    j["bufferViews"], glb.body = views, body


def main() -> None:
    live_path, out, *pieces = (Path(a) for a in sys.argv[1:])
    assert out.resolve() != live_path.resolve(), "OUT must be a new file"
    live, seen = Glb(live_path), {}
    news = [Glb(p) for p in pieces]
    named = {n["name"] for g in news for n in g.json["nodes"] if "mesh" in n}
    for node in [n for n in live.json["nodes"] if n.get("name") in named]:
        print(node["name"], "took out", take_out(live, node), "triangles; void corners", lighten_void(live, node))
    print("added", sum(add_piece(live, g, seen) for g in news), "triangles")
    compact(live)
    live.write(out)
    print(f"wrote {out}: {out.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
