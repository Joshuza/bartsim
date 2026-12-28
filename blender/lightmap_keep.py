"""Gives the pieces of a station that were exported again without baking them the lightmap coordinates of the file they were baked as.

    python3 blender/lightmap_keep.py BAKED.glb EXPORTED.glb [s08825_s08855 ...]      rewrites EXPORTED.glb in place

The pieces named after the files were baked anew and are left as they are.

Blender packs a piece's faces into its lightmap anew on every export. When the faces come in another order they land in other
places, and the finished lightmap then puts light and shadow on the wrong walls.
Each baked triangle is found again by its three corners. It stops and leaves EXPORTED.glb alone if a triangle is not found or
ends up in another spot, or if the two files hold the lightmaps of different bakes. Every build with BAKE_CHUNKS set runs it
(export_glb in station_baking.py). Needs numpy, scipy and Pillow, not Blender.
"""
from __future__ import annotations

import io
import json
import struct
import sys
from pathlib import Path
from typing import Iterable, Iterator, NamedTuple

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

NEAR = 2e-3  # metres: the same corner
ALIKE = 0.9  # correlation of two lightmaps: the same bake gives 1.0, smoothed or not, another bake 0.64 at most
INDEX_TYPES = {5121: "u1", 5123: "<u2", 5125: "<u4"}


class Part(NamedTuple):
    piece: str
    place: np.ndarray  # one row per vertex
    light: np.ndarray  # its spot in the lightmap, a view into the file
    faces: np.ndarray  # vertex numbers, three a row


def opened(raw: bytearray) -> tuple[dict, int]:
    """A .glb file's description, and where its numbers begin (its JSON and BIN chunks in the glTF 2.0 specification)."""
    size = struct.unpack_from("<I", raw, 12)[0]
    return json.loads(raw[20:20 + size]), 20 + size + 8


def parts(raw: bytearray) -> Iterator[Part]:
    """Every part of the model that has a lightmap."""
    gltf, start = opened(raw)

    def column(i: int, width: int, kind: str | None = None) -> np.ndarray:
        a = gltf["accessors"][i]
        v, dtype = gltf["bufferViews"][a["bufferView"]], np.dtype(kind or INDEX_TYPES[a["componentType"]])
        step = v.get("byteStride", width * dtype.itemsize)
        return np.ndarray((a["count"], width), dtype, raw, start + v.get("byteOffset", 0) + a.get("byteOffset", 0), (step, dtype.itemsize))

    for node in gltf["nodes"]:
        for p in gltf["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ():
            at = p["attributes"]
            if "light_" in material_images(gltf, p["material"]) and "TEXCOORD_1" in at:
                yield Part(node["name"], column(at["POSITION"], 3, "<f4"), column(at["TEXCOORD_1"], 2, "<f4"),
                           column(p["indices"], 1)[:, 0].reshape(-1, 3).astype(np.int64))


def material_images(gltf: dict, i: int) -> str:
    """The names of a material's pictures."""
    def found(x) -> Iterator[int]:
        if isinstance(x, dict):
            if "index" in x:
                yield x["index"]
            for v in x.values():
                yield from found(v)
    return " ".join(gltf["images"][gltf["textures"][t]["source"]].get("name", "") for t in found(gltf["materials"][i]))


def lightmaps(raw: bytearray) -> dict[str, np.ndarray]:
    """Every lightmap in the model by name, small and grey."""
    gltf, start = opened(raw)
    out = {}
    for i in gltf["images"]:
        if "light_" in i.get("name", ""):
            v = gltf["bufferViews"][i["bufferView"]]
            at = start + v.get("byteOffset", 0)
            out[i["name"]] = np.asarray(Image.open(io.BytesIO(raw[at:at + v["byteLength"]])).convert("L").resize((128, 128), Image.Resampling.BOX), float)
    return out


def check_same_bake(baked: bytearray, new: bytearray, fresh: tuple[str, ...] = ()) -> None:
    """Light coordinates only fit the lightmaps they were baked with. fresh: the pieces that have a new one."""
    old = lightmaps(baked)
    for name, mine in lightmaps(new).items():
        if any(tag in name for tag in fresh):
            continue
        assert name in old, f"{name} is not in the baked file"
        alike = np.corrcoef(old[name].ravel(), mine.ravel())[0, 1]
        assert alike > ALIKE, f"{name} is from another bake than the baked file (correlation {alike:.2f})"


def corners(p: Part) -> tuple[np.ndarray, np.ndarray]:
    """Each triangle as nine numbers, starting at its lowest-numbered place so that the starting corner does not matter."""
    t = np.round(p.place[p.faces], 3)
    key = t[..., 0] * 1e6 + t[..., 1] * 1e3 + t[..., 2]
    turn = (np.argmin(key, 1)[:, None] + np.arange(3)) % 3
    return turn, np.take_along_axis(p.place[p.faces], turn[..., None], 1).reshape(-1, 9)


class Baked(NamedTuple):
    """The baked triangles of one piece, each place once. Faces that lie on each other keep all their spots, in file order."""
    place: np.ndarray  # one row per place, as corners() gives it
    begin: np.ndarray  # where its spots begin in `light`
    count: np.ndarray  # and how many there are
    light: np.ndarray


def baked_triangles(raw: bytearray) -> dict[str, Baked]:
    old: dict[str, list] = {}
    for p in parts(raw):
        turn, where = corners(p)
        old.setdefault(p.piece, []).append((where, np.take_along_axis(p.light[p.faces], turn[..., None], 1)))
    out = {}
    for piece, rows in old.items():
        where, light = (np.concatenate(c) for c in zip(*rows))
        _, first, group, count = np.unique(np.round(where, 3), axis=0, return_index=True, return_inverse=True, return_counts=True)
        out[piece] = Baked(where[first], np.cumsum(count) - count, count, light[np.argsort(group.ravel(), kind="stable")])
    return out


def matched(baked: bytearray, new: Iterable[Part]) -> Iterator[tuple[Part, np.ndarray, np.ndarray, np.ndarray]]:
    """Each part of `new` with the order of its corners, their baked spots and which triangles were found. The second of two
    faces that lie on each other gets the second one's spot, because one of them can be lit and the other dark."""
    old = baked_triangles(baked)
    trees = {piece: cKDTree(b.place) for piece, b in old.items()}
    seen = {piece: np.zeros(len(b.place), int) for piece, b in old.items()}
    for p in new:
        b, (turn, mine) = old[p.piece], corners(p)
        far, hit = trees[p.piece].query(mine)
        nth = np.empty(len(hit), int)
        for i, h in enumerate(hit):
            nth[i] = seen[p.piece][h]
            seen[p.piece][h] += 1
        yield p, turn, b.light[b.begin[hit] + np.minimum(nth, b.count[hit] - 1)], far < NEAR


def keep(baked: bytearray, new: list[Part]) -> dict[str, tuple[int, int]]:
    """Writes the baked spots into `new`. Returns, for each piece, its triangles and how many were not found."""
    out: dict[str, tuple[int, int]] = {}
    for p, turn, spots, ok in matched(baked, new):
        p.light[np.take_along_axis(p.faces, turn, 1)[ok]] = spots[ok]
        n, lost = out.get(p.piece, (0, 0))
        out[p.piece] = (n + len(ok), lost + int((~ok).sum()))
    return out


def off(baked: bytearray, new: list[Part]) -> float:
    """After keep(): the share of the triangles with a corner away from its baked spot (two triangles may share a corner that
    had two spots)."""
    wrong = count = 0
    for p, turn, spots, ok in matched(baked, new):
        mine = np.take_along_axis(p.light[p.faces], turn[..., None], 1)
        wrong += int((np.abs(mine - spots).max((1, 2))[ok] > 1e-3).sum())
        count += len(ok)
    return wrong / max(count, 1)


def main(baked: str, exported: str, *fresh: str) -> None:
    a, b = bytearray(Path(baked).read_bytes()), bytearray(Path(exported).read_bytes())
    check_same_bake(a, b, fresh)
    kept = [p for p in parts(b) if not p.piece.endswith(fresh)]
    assert kept or fresh, "the export has no baked faces"
    found = keep(a, kept)
    for piece, (n, lost) in found.items():
        print(f"{piece}: {n} triangles, {lost} not in the baked file")
    share = off(a, kept)
    print(f"triangles away from their baked spot after this: {share:.3%}")
    assert share == 0 and not any(lost for _, lost in found.values()), "the export does not fit this baked file"
    Path(exported).write_bytes(b)


if __name__ == "__main__":
    main(*sys.argv[1:])
