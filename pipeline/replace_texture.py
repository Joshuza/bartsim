"""Put a redrawn texture into the models that already carry it, in place of rebuilding each in Blender.

A model built later picks the new file up by itself; this is for the ones already on disk. An image is
matched by the name Blender gave it, the file's stem. Run `npm run optimize` in sim/ afterwards.

  python3 pipeline/replace_texture.py data/above_ground/tex/ballast.jpg [more.jpg ...]
  python3 pipeline/replace_texture.py --only above_ground.glb,open_air data/above_ground/tex/wall.jpg

Stations draw their own "wall" and "soffit", so give --only (files or folders in assets/sf) for plain names.
"""
from __future__ import annotations

import argparse
import json
import os
import struct
from pathlib import Path

SF = Path(__file__).resolve().parent.parent / "assets" / "sf"


def replaced(raw: bytes, new: dict[str, bytes]) -> bytes | None:
    """The GLB with each image named in new holding those bytes, or None when it has none of them."""
    n_json = struct.unpack_from("<I", raw, 12)[0]
    gltf = json.loads(raw[20:20 + n_json])
    images = [im for im in gltf.get("images", []) if im.get("name") in new and "bufferView" in im]
    if not images:
        return None
    swaps = {im["bufferView"]: new[im["name"]] for im in images}
    for im in images:  # Blender may have stored the old picture as the other type
        im["mimeType"] = "image/png" if new[im["name"]].startswith(b"\x89PNG") else "image/jpeg"
    start = 20 + n_json + 8
    body = bytearray()
    for k, view in enumerate(gltf["bufferViews"]):
        a = start + view.get("byteOffset", 0)
        data = swaps.get(k, raw[a:a + view["byteLength"]])
        body += b"\0" * (-len(body) % 4)
        view["byteOffset"], view["byteLength"] = len(body), len(data)
        body += data
    body += b"\0" * (-len(body) % 4)
    gltf["buffers"][0]["byteLength"] = len(body)
    text = json.dumps(gltf, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    return (struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(body)) + struct.pack("<I4s", len(text), b"JSON") + text
            + struct.pack("<I4s", len(body), b"BIN\0") + bytes(body))


def names_in(raw: bytes) -> set[str]:
    """The names of the images a GLB carries."""
    n_json = struct.unpack_from("<I", raw, 12)[0]
    return {im.get("name") for im in json.loads(raw[20:20 + n_json]).get("images", []) if "bufferView" in im}


def check() -> None:
    gltf = {"buffers": [{"byteLength": 8}], "bufferViews": [{"buffer": 0, "byteLength": 3}, {"buffer": 0, "byteOffset": 4, "byteLength": 4}],
            "images": [{"name": "a", "bufferView": 0, "mimeType": "image/png"}]}
    text = json.dumps(gltf).encode()
    text += b" " * (-len(text) % 4)
    raw = struct.pack("<4sII", b"glTF", 2, 36 + len(text)) + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", 8, b"BIN\0") + b"old\0KEEP"
    out = replaced(raw, {"a": b"longer"})
    n = struct.unpack_from("<I", out, 12)[0]
    made = json.loads(out[20:20 + n])
    views = made["bufferViews"]
    assert made["images"][0]["mimeType"] == "image/jpeg" and names_in(out) == {"a"}
    parts = [out[28 + n + v["byteOffset"]:][:v["byteLength"]] for v in views]
    assert parts == [b"longer", b"KEEP"] and struct.unpack_from("<I", out, 8)[0] == len(out)
    assert replaced(raw, {"b": b""}) is None


def main() -> None:
    check()
    args = argparse.ArgumentParser()
    args.add_argument("--only", type=lambda v: set(v.split(",")), default=set())
    args.add_argument("images", nargs="+", type=Path)
    args = args.parse_args()
    new = {p.stem: p.read_bytes() for p in args.images}
    if len(new) < len(args.images):
        raise SystemExit("two of these files have the same name, so it is not clear which one goes in")
    models = {}
    for path in sorted(SF.rglob("*.glb")):
        if path.name.endswith(".web.glb") or (args.only and not args.only & set(path.relative_to(SF).parts)):
            continue
        if found := names_in(path.read_bytes()) & set(new):
            models[path] = found
    if missing := set(new) - set().union(*models.values()):
        raise SystemExit(f"nothing changed: no model carries {', '.join(sorted(missing))}")
    done = 0
    for path in models:
        out = replaced(path.read_bytes(), new)
        part = path.with_suffix(".glb.part")
        part.write_bytes(out)
        os.replace(part, path)
        done += 1
        print(f"  {path.relative_to(SF)}")
    print(f"{done} models now carry {', '.join(new)}")


if __name__ == "__main__":
    main()
