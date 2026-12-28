"""Part surfaces that lie in one another in a finished model, so that they no longer flicker.

Where check_flicker.py finds two surfaces in one plane, the smaller one (a sign on a wall, a trim on a floor)
is lifted LIFT_M off the larger, along its own face, and more where the web copy rounds its points coarsely. Corners of the same material in the same place move along,
so no crack opens. Nothing else in the file changes: the light baked into the model, its pictures and its
triangles stay, so a station needs no new bake. Triangles a builder made twice are lifted as well; to have them gone,
repair the builder.

  python3 pipeline/part_surfaces.py IN.glb OUT.glb
  python3 pipeline/part_surfaces.py --test
Needs numpy, scipy and shapely. Prints the area in one another before and after.
"""
from __future__ import annotations

import json
import struct
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_flicker as cf  # noqa: E402

LIFT_M = 0.003
ROUNDS = 4  # a sign on a panel on a wall needs one round for each layer
SAME_PLACE_M = 1e-4


def triangles(doc: dict, blob: bytearray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[tuple[int, np.ndarray, int]]]:
    """Corners in the world, material, the corners' vertex numbers, the number of the primitive each is from, and
    for each primitive its points' accessor, its node's matrix and its mesh. Primitives are numbered in the order they are met."""
    corners, which, vertex, source, places = [], [], [], [], []

    def visit(i: int, above: np.ndarray) -> None:
        node = doc["nodes"][i]
        at = above @ cf.matrix(node)
        for part in doc["meshes"][node["mesh"]]["primitives"] if "mesh" in node else []:
            if part.get("mode", 4) != 4:
                continue
            points = cf.accessor(doc, blob, part["attributes"]["POSITION"]).astype(float) @ at[:3, :3].T + at[:3, 3]
            order = (cf.accessor(doc, blob, part["indices"])[:, 0].astype(int) if "indices" in part else np.arange(len(points))).reshape(-1, 3)
            corners.append(points[order])
            which.append(np.full(len(order), part.get("material", len(doc.get("materials", [])))))
            vertex.append(order)
            source.append(np.full(len(order), len(places)))
            places.append((part["attributes"]["POSITION"], at, node["mesh"]))
        for child in node.get("children", []):
            visit(child, at)

    for root in doc["scenes"][doc.get("scene", 0)]["nodes"]:
        visit(root, np.eye(4))
    return np.concatenate(corners), np.concatenate(which), np.concatenate(vertex), np.concatenate(source), places


def patches(corners: np.ndarray, which: np.ndarray, normal: np.ndarray, size: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The flat piece each triangle belongs to, joined over shared corners of one material, and each piece's area."""
    n = len(corners)
    key = np.column_stack([np.repeat(which, 3), np.round(corners.reshape(-1, 3) / SAME_PLACE_M), np.round(np.repeat(normal, 3, axis=0) * 50)]).astype(np.int64)
    _, place = np.unique(key, axis=0, return_inverse=True)
    place = place.ravel()
    link = coo_matrix((np.ones(3 * n), (np.repeat(np.arange(n), 3), n + place)), shape=(n + place.max() + 1,) * 2)
    label = connected_components(link, directed=False)[1][:n]
    return label, np.bincount(label, size)


def part(doc: dict, blob: bytearray, most: float) -> tuple[float, float]:
    """Lift what lies in something else. Changes blob; returns the area in one another before and after."""
    both = np.array([m.get("doubleSided", False) for m in doc.get("materials", [])] + [False])
    first = last = 0.0
    for turn in range(ROUNDS + 1):
        corners, which, vertex, source, places = triangles(doc, blob)
        grid = np.array(cf.grids(doc, most))[[mesh for *_, mesh in places]][source]
        found = cf.overlaps(corners, which, both, grid=grid)
        last = sum(area for *_, area, _ in found)
        if turn == 0:
            first = last
        if not found or turn == ROUNDS:
            break
        cross = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        size = np.linalg.norm(cross, axis=1)
        normal = cross / np.maximum(size, 1e-12)[:, None]
        label, area = patches(corners, which, normal, size / 2)
        lift = {}
        for i, j, *_ in found:
            a, b = label[i], label[j]
            small = min((area[a], which[i], a), (area[b], which[j], b))[2]
            far = LIFT_M + grid[i] + grid[j]
            if small not in lift or np.linalg.norm(lift[small]) < far:
                lift[small] = normal[i if small == a else j] * far
        # The corners to move, by place and material: one move each, the sum of the faces it belongs to.
        moves = defaultdict(list)
        place = np.round(corners / SAME_PLACE_M).astype(np.int64)
        for t in np.flatnonzero(np.isin(label, list(lift))):
            way = lift[label[t]]
            for c in range(3):
                known = moves[(which[t], *place[t, c])]
                if not any(way @ k > 0.99 * (way @ way) for k in known):
                    known.append(way)
        back = [np.linalg.inv(at[:3, :3]) for _, at, _ in places]
        touched = defaultdict(dict)  # points -> vertex -> its move there. A mesh that stands in many places moves once, by the longest
        for t in range(len(corners)):
            for c in range(3):
                ways = moves.get((which[t], *place[t, c]))
                if ways:
                    way = back[source[t]] @ np.sum(ways, axis=0)
                    mine = touched[places[source[t]][0]]
                    if np.linalg.norm(way) > np.linalg.norm(mine.get(vertex[t, c], 0)):
                        mine[vertex[t, c]] = way
        for number, mine in touched.items():
            points = cf.accessor(doc, blob, number)
            for v, way in mine.items():
                points[v] += way.astype(points.dtype)
            doc["accessors"][number] |= {"min": points.min(0).astype(float).tolist(), "max": points.max(0).astype(float).tolist()}
    return first, last


def run(source: Path, out: Path) -> tuple[float, float]:
    raw = source.read_bytes()
    n = struct.unpack_from("<I", raw, 12)[0]
    doc, blob = json.loads(raw[20:20 + n]), bytearray(raw[28 + n:])
    for mesh in doc.get("meshes", []):
        for p in mesh["primitives"]:
            assert doc["accessors"][p["attributes"]["POSITION"]]["componentType"] == 5126 and not p.get("extensions"), f"{source}: compressed, give the source model"
    result = part(doc, blob, cf.grid_most(source))
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    out.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(blob)) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(blob), 0x004E4942) + blob)
    return result


def test() -> None:
    def square(size: float, at: float, z: float) -> np.ndarray:
        p = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], "<f4") * size + at
        return np.column_stack([p, np.full(4, z, "<f4")]).astype("<f4")

    parts = [square(4, 0, 0), square(2, 1, 0), square(0.5, 1.5, 0)]  # a wall, a panel on it, a sign on the panel
    order = np.array([0, 1, 2, 0, 2, 3], "<u2")
    blob = b"".join(p.tobytes() for p in parts) + order.tobytes()
    views = [{"buffer": 0, "byteOffset": 48 * i, "byteLength": 48} for i in range(3)] + [{"buffer": 0, "byteOffset": 144, "byteLength": 12}]
    doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(9))}],
           "nodes": [{"mesh": 0, "translation": [100, 5 + 10 * i, -7], "rotation": [0, 0.6, 0, 0.8]} for i in range(9)],  # in nine places
           "materials": [{"name": n} for n in ("wall", "panel", "sign")], "buffers": [{"byteLength": len(blob)}], "bufferViews": views,
           "accessors": [{"bufferView": i, "componentType": 5126, "count": 4, "type": "VEC3", "min": p.min(0).tolist(), "max": p.max(0).tolist()} for i, p in enumerate(parts)] + [{"bufferView": 3, "componentType": 5123, "count": 6, "type": "SCALAR"}],
           "meshes": [{"primitives": [{"attributes": {"POSITION": i}, "indices": 3, "material": i} for i in range(3)]}]}
    text = json.dumps(doc).encode()
    text += b" " * (-len(text) % 4)
    with tempfile.TemporaryDirectory() as folder:
        a, b = Path(folder) / "a.glb", Path(folder) / "b.glb"
        a.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(blob)) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(blob), 0x004E4942) + blob)
        before, after = run(a, b)
        assert abs(before - 9 * (4 + 0.25 + 0.25)) < 1e-3 and after == 0, (before, after)
        corners = cf.read(b)[0]
        flat = (corners - [100, 5, -7]) @ np.array([[0.28, 0, 0.96], [0, 1, 0], [-0.96, 0, 0.28]])  # back out of the node's turn
        heights = sorted({round(float(h), 4) for h in flat[..., 2].ravel()})  # the same in all nine
        assert len(heights) == 3 and np.allclose(heights, [0, 0.003, 0.006], atol=3e-4), heights  # the grid of a 4 m mesh adds a tenth of a millimetre
    print("ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        test()
    elif len(sys.argv) == 3:
        before, after = run(Path(sys.argv[1]), Path(sys.argv[2]))
        print(f"{Path(sys.argv[1]).stem}: {before:.2f} m2 in one another before, {after:.2f} m2 after")
    else:
        sys.exit(__doc__)
