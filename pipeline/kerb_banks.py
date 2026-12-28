"""Low planted banks beside paving become concrete. blender/build_open_air_freeway.py closes the sides of every road that
stands over the ground with a planted bank. Where the next lane or a sidewalk begins right at its foot, that bank is a
strip of dead grass a few decimetres high in the middle of the paving. Those faces take the freeway's concrete here; the
points stay where they are. A higher bank, or one farther than TRACK_M from the track, keeps its plants.

Run it after blender/build_open_air_freeway.py, then make the web copies (cd sim && npm run optimize):
  tools/lidar/.venv/bin/python pipeline/kerb_banks.py OUT_FOLDER     writes the changed files there and leaves the live ones alone
  tools/lidar/.venv/bin/python pipeline/kerb_banks.py --test         checks itself
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import numpy as np
import shapely
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "pipeline")]
from glb_file import accessor, node_matrix, read_glb  # noqa: E402

FREEWAYS = ROOT / "assets/sf/open_air"
STREETS = ROOT / "data/red_line/ground"
PARTS = ("road", "walk", "kerb", "traced_road", "traced_walk", "traced_kerb")
BANKS, CONCRETE = ("oa_bank", "oa_bank_bare"), "oa_freeway_concrete"
LOW_M = 1.2     # a bank that shows less than this over the paving beside it is a kerb (ASSUMED)
TRACK_M = 80.0  # farther from the track the strips are too thin to see
UNDER_M, EDGE_M = 0.3, 0.02  # the paving lies between this far under the bank's buried foot and this far under its top


def street_paving() -> np.ndarray:
    out = []
    for path in sorted(STREETS.glob("near_s*_streets.npz")):
        d = np.load(path)
        out += [d[f"{k}_v"][d[f"{k}_t"]] for k in PARTS if f"{k}_t" in d and len(d[f"{k}_t"])]
    return np.concatenate(out).astype(float)


def shows_over(faces: np.ndarray, paving: np.ndarray) -> np.ndarray:
    """How far each bank triangle rises over the paving its foot or its middle stands on; infinite where it stands on none."""
    tree, height = shapely.STRtree(shapely.polygons(paving[:, :, :2])), paving[..., 2].mean(1)
    out, top, low = np.full(len(faces), np.inf), faces[..., 2].max(1), faces[..., 2].min(1)
    foot = np.take_along_axis(faces, faces[..., 2].argmin(1)[:, None, None], 1)[:, 0]
    for spots in (foot, faces.mean(1)):
        a, b = tree.query(shapely.points(spots[:, :2]), predicate="intersects")
        there = (height[b] > low[a] - UNDER_M) & (height[b] < top[a] - EDGE_M)
        np.minimum.at(out, a[there], top[a[there]] - height[b[there]])
    return out


def kerbs(shows: np.ndarray, near: np.ndarray) -> np.ndarray:
    """Which triangles to turn: whole pieces of bank (two triangles each) near the track, never a single one on its own, and a gap of
    one piece closed. The builder lays a road's side piece by piece, so the next piece follows in the file."""
    piece = ((shows < LOW_M) & near).reshape(-1, 2).any(1)
    beside = lambda p: (np.r_[p[1:], False], np.r_[False, p[:-1]])  # noqa: E731
    after, before = beside(piece)
    closed = piece | after & before
    after, before = beside(closed)
    return np.repeat(closed & (after | before), 2)


def write(path: Path, gltf: dict, body: bytearray) -> None:
    body.extend(b"\0" * (-len(body) % 4))
    gltf["buffers"][0]["byteLength"] = len(body)
    head = json.dumps(gltf, separators=(",", ":"), ensure_ascii=False).encode()
    head += b" " * (-len(head) % 4)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(head) + len(body)) + struct.pack("<I4s", len(head), b"JSON") + head
                     + struct.pack("<I4s", len(body), b"BIN\0") + bytes(body))


def turned(path: Path, streets: np.ndarray, track: cKDTree) -> tuple[dict, bytearray, int]:
    """The file with its low banks in concrete, and how many triangles that is."""
    gltf, blob = read_glb(path)
    names, body, count = [m["name"] for m in gltf["materials"]], bytearray(blob), 0
    roads, banks = [], []
    for node in gltf["nodes"]:
        for part in gltf["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ():
            name = names[part["material"]]
            if name not in BANKS and not name.startswith("oa_freeway_road"):
                continue
            v = accessor(gltf, blob, part["attributes"]["POSITION"]).astype(float) @ node_matrix(node)[:3, :3].T + node_matrix(node)[:3, 3]
            corners = accessor(gltf, blob, part["indices"]).ravel().reshape(-1, 3).astype(int)
            tris = np.c_[v[:, 0], -v[:, 2], v[:, 1]][corners]
            banks.append((node["mesh"], part, corners, tris)) if name in BANKS else roads.append(tris)
    if not banks:
        return gltf, body, 0
    paving = np.concatenate([streets, *roads])

    def indices(corners: np.ndarray) -> int:
        body.extend(b"\0" * (-len(body) % 4))
        gltf["bufferViews"].append({"buffer": 0, "byteOffset": len(body), "byteLength": corners.size * 4, "target": 34963})
        body.extend(corners.astype("<u4").tobytes())
        gltf["accessors"].append({"bufferView": len(gltf["bufferViews"]) - 1, "componentType": 5125, "count": int(corners.size), "type": "SCALAR"})
        return len(gltf["accessors"]) - 1

    for mesh, part, corners, tris in banks:
        pick = kerbs(shows_over(tris, paving), track.query(tris.mean(1)[:, :2])[0] < TRACK_M)
        if not pick.any() or pick.all():
            continue
        gltf["meshes"][mesh]["primitives"].append({**part, "material": names.index(CONCRETE), "indices": indices(corners[pick])})
        part["indices"] = indices(corners[~pick])
        count += int(pick.sum())
    return gltf, body, count


def check() -> None:
    square = np.array([[[0, 0, 5.0], [10, 0, 5.0], [10, 10, 5.0]], [[0, 0, 5.0], [10, 10, 5.0], [0, 10, 5.0]]])
    bank = lambda x, top: np.array([[[x, 1, 4.5], [x, 3, 4.5], [x + 1, 3, top]], [[x, 1, 4.5], [x + 1, 3, top], [x + 1, 1, top]]])  # noqa: E731
    assert np.allclose(shows_over(bank(2, 5.6), square), 0.6), "a bank 60 cm over the lane at its foot"
    assert np.isinf(shows_over(bank(20, 5.6), square)).all(), "and one with grass at its foot"
    near = np.ones(10, bool)
    assert kerbs(np.repeat([0.5, 0.5, 3.0, 0.5, np.inf], 2), near).tolist() == [True] * 8 + [False] * 2, "a gap of one piece is closed"
    assert not kerbs(np.repeat([3.0, 0.5, 3.0, 3.0, 3.0], 2), near).any(), "one piece on its own stays"
    assert not kerbs(np.full(10, 0.5), ~near).any(), "far from the track nothing changes"
    print("kerb_banks: check passed")


def main() -> None:
    if sys.argv[1:] == ["--test"]:
        check()
        return
    if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    out = Path(sys.argv[1]).resolve()
    assert out != FREEWAYS.resolve(), "give a folder of your own: the live files are installed from it"
    out.mkdir(parents=True, exist_ok=True)
    streets = street_paving()
    track = cKDTree(np.concatenate([np.array(json.loads(p.read_text())["points"], float)[:, 1:3] for p in sorted((ROOT / "assets/sf").glob("centerline_red*.json"))]))
    for path in sorted(FREEWAYS.glob("freeway_*.glb")):
        if ".web." in path.name or path.name.startswith("freeway_signs"):
            continue
        gltf, body, count = turned(path, streets, track)
        print(f"{path.name}: {count} triangles of low bank in concrete")
        if count:
            write(out / path.name, gltf, body)


if __name__ == "__main__":
    main()
