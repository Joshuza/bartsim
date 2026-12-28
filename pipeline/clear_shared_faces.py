"""Cut out of one track model the surfaces that lie in another's.

Where a side track or a crossover meets another track, both models draw the same gravel, slab and ties in the same place,
and the graphics card flickers between them. pipeline/shared_beds.py parts most of them by height. Where that is not
possible, one of the two gives way here: the part of each triangle that lies in the other model's surface is cut away, so
the other one's shows there alone, and nothing else changes.

  tools/lidar/.venv/bin/python pipeline/clear_shared_faces.py [FOLDER]    all of PAIRS, in FOLDER (default assets/sf)
  tools/lidar/.venv/bin/python pipeline/clear_shared_faces.py --test      checks itself

Run it again after any model in PAIRS is rebuilt: pipeline/flicker_tracks.py (part of npm test) fails until then. A second
run finds next to nothing to cut. Needs numpy and shapely.
"""
from __future__ import annotations

import json
import struct
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapely

sys.path.insert(0, str(Path(__file__).parent))
import flicker_tracks as tracks  # noqa: E402

FOLDER = Path(__file__).resolve().parent.parent / "assets/sf"
# the model that gives way, and those that stay whole
PAIRS = {
    "track_red_other_s-15000": ["track_red_s-15000"],
    "track_red_other_s-15648": ["track_red_s-15648"],
    "track_red_corridor_xo2088b": ["track_red_corridor_xo2088a", "track_red_s-1000", "track_red_other_s-1000"],
    "track_red_corridor_xo2088a": ["track_red_s-1000", "track_red_other_s-1000"],
    "track_red_corridor_20": ["track_red_other_s-4000"],
    "track_red_corridor_34": ["track_red_corridor_33"],
    "track_red_millbrae": ["track_red_s-15648"],
    "track_red_corridor_13": ["track_red_corridor_00", "track_crossover_macarthur"],
    "track_red_corridor_14": ["track_red_corridor_05"],
    "track_red_corridor_05": ["track_red_other_s21000"],
    "track_red_corridor_37": ["track_red_corridor_30"],
    "track_red_corridor_xo2087b": ["track_red_corridor_xo2087a", "track_red_corridor_xo39", "track_red_corridor_19", "track_red_s-3000", "track_red_other_s-3000"],
    "track_red_corridor_xo2087a": ["track_red_corridor_xo39", "track_red_corridor_19", "track_red_s-3000", "track_red_other_s-3000"],
    "track_red_corridor_xo39": ["track_red_corridor_19", "track_red_other_s-3000"],
    "track_red_corridor_35": ["track_red_corridor_06"],
    "track_red_corridor_26": ["track_red_corridor_06"],
    "track_red_corridor_21": ["track_red_s-4000"],
    "track_red_corridor_xo1572b": ["track_red_corridor_xo1572a", "track_red_corridor_20", "track_red_other_s-4000"],
    "track_red_corridor_xo1572a": ["track_red_corridor_20", "track_red_s-4000"],
    "track_red_corridor_03": ["track_red_corridor_16"],
    "track_red_corridor_09": ["track_red_other_s-15000", "track_red_other_s-15648"],
    "track_red_corridor_10": ["track_red_other_s25000"],
    "track_red_corridor_11": ["track_red_s25000"],
    "track_red_corridor_xo1583a": ["track_red_s30000", "track_red_other_s30000"],
    "track_red_corridor_xo1583b": ["track_red_s30000", "track_red_other_s30000"],
}
LEFT_M = 0.001  # the cut stops this far inside the other surface, so that no gap can show along it
PASSES = 2  # what the first leaves along slanting edges, the second takes
SCRAP_M2 = 1e-6  # smaller pieces of a cut triangle are dropped
FLOATS = 5126
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def cut_triangle(corners: np.ndarray, others: np.ndarray) -> np.ndarray | None:
    """What is left of a triangle (3, 3) outside the others (n, 3, 3) lying in its plane: triangles (m, 3, 3) of weights on
    its three corners. None when nothing is taken away."""
    normal = np.cross(corners[1] - corners[0], corners[2] - corners[0])
    flat = [i for i in range(3) if i != np.abs(normal).argmax()]
    own = corners[:, flat]
    away = shapely.union_all(shapely.polygons(others[:, :, flat])).buffer(-LEFT_M, join_style="mitre")
    whole = shapely.Polygon(own)
    if whole.intersection(away).area < SCRAP_M2:
        return None
    rest = whole.difference(away)
    parts = [t for t in shapely.get_parts(shapely.constrained_delaunay_triangles(rest)) if t.area > SCRAP_M2] if not rest.is_empty else []
    if not parts:
        return np.zeros((0, 3, 3))
    points = np.array([shapely.get_coordinates(t)[:3] for t in parts])
    into = np.linalg.inv(np.column_stack([own[1] - own[0], own[2] - own[0]]))
    b, c = np.moveaxis((points - own[0]) @ into.T, -1, 0)
    weights = np.stack([1 - b - c, b, c], axis=-1)
    turned = np.linalg.det(np.stack([points[:, 1] - points[:, 0], points[:, 2] - points[:, 0]], axis=1)) * np.linalg.det(into) < 0
    weights[turned] = weights[turned][:, ::-1]
    return weights


class Model:
    """A track model as Blender writes it: float attributes, one buffer view for each accessor."""

    def __init__(self, path: Path) -> None:
        self.path, raw = path, path.read_bytes()
        size = struct.unpack_from("<I", raw, 12)[0]
        self.doc, blob = json.loads(raw[20:20 + size]), raw[28 + size:]
        self.views = [blob[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]] for v in self.doc["bufferViews"]]
        users = [a["bufferView"] for a in self.doc["accessors"]]
        if len(set(users)) != len(users) or any(a.get("byteOffset") for a in self.doc["accessors"]):
            for a in self.doc["accessors"]:  # a model edited in place: a view of its own for each accessor
                view = self.doc["bufferViews"][a["bufferView"]]
                width = WIDTH[a["type"]] * {FLOATS: 4, 5125: 4, 5123: 2}[a["componentType"]]
                step, start = view.get("byteStride", width), a.pop("byteOffset", 0)
                rows = np.frombuffer(self.views[a["bufferView"]], np.uint8, (a["count"] - 1) * step + width, start)
                self.views.append(np.lib.stride_tricks.as_strided(rows, (a["count"], width), (step, 1)).tobytes())
                a["bufferView"] = len(self.doc["bufferViews"])
                self.doc["bufferViews"].append({k: v for k, v in view.items() if k != "byteStride"})

    def values(self, i: int) -> np.ndarray:
        a = self.doc["accessors"][i]
        kind = {FLOATS: "<f4", 5125: "<u4", 5123: "<u2"}[a["componentType"]]
        return np.frombuffer(self.views[a["bufferView"]], kind).reshape(a["count"], WIDTH[a["type"]])

    def replace(self, i: int, values: np.ndarray) -> int:
        """A new accessor with these values, like accessor i but its own: other parts may use that one too."""
        a = {**self.doc["accessors"][i], "count": len(values), "bufferView": len(self.views)}
        if a["componentType"] == FLOATS:
            values = values.astype("<f4")
        else:
            a["componentType"], values = (5123, values.astype("<u2")) if values.max(initial=0) < 65535 else (5125, values.astype("<u4"))
        if "min" in a:
            a |= {"min": values.min(0).tolist(), "max": values.max(0).tolist()}
        self.doc["bufferViews"].append({**self.doc["bufferViews"][self.doc["accessors"][i]["bufferView"]]})
        self.views.append(values.tobytes())
        self.doc["accessors"].append(a)
        return len(self.doc["accessors"]) - 1

    def parts(self) -> list[dict]:
        """The primitives, in the order check_flicker.read() goes through them."""
        out = []

        def visit(i: int) -> None:
            node = self.doc["nodes"][i]
            out.extend(self.doc["meshes"][node["mesh"]]["primitives"] if "mesh" in node else [])
            for child in node.get("children", []):
                visit(child)

        for root in self.doc["scenes"][self.doc.get("scene", 0)]["nodes"]:
            visit(root)
        assert len({id(p) for p in out}) == len(out), "a mesh is drawn twice"
        return out

    def cut(self, left: dict[int, np.ndarray]) -> None:
        """Put the pieces cut_triangle() left in place of the triangles, numbered through the whole model."""
        first = 0
        for part in self.parts():
            order = self.values(part["indices"]).reshape(-1, 3).astype(int)
            mine = {t - first: w for t, w in left.items() if first <= t < first + len(order)}
            first += len(order)
            if not mine:
                continue
            pieces = [(order[t], w) for t, w in mine.items() if len(w)]
            count = self.doc["accessors"][part["attributes"]["POSITION"]]["count"]
            made = 3 * sum(len(w) for _, w in pieces)
            kept = np.concatenate([np.delete(order, list(mine), axis=0), np.arange(count, count + made).reshape(-1, 3)])
            assert len(kept), "nothing of a part is left"
            used, order = np.unique(kept, return_inverse=True)
            for name, i in part["attributes"].items():
                old = self.values(i).astype(float)
                new = np.concatenate([old, *[(w @ old[t]).reshape(-1, old.shape[1]) for t, w in pieces]])[used]
                part["attributes"][name] = self.replace(i, new)
            part["indices"] = self.replace(part["indices"], order.reshape(-1, 1))

    def add(self, mesh: int, material: int, points: np.ndarray, normals: np.ndarray, uv: np.ndarray, order: np.ndarray) -> None:
        """One more part in a mesh: points and normals as the file has them (y up), three numbers a triangle in order."""
        first = len(self.doc["accessors"])
        for values, kind, name in ((points, "<f4", "VEC3"), (normals, "<f4", "VEC3"), (uv, "<f4", "VEC2"), (order.reshape(-1, 1), "<u4", "SCALAR")):
            whole = name == "SCALAR"
            values = np.asarray(values).astype(kind)
            self.doc["accessors"].append({"bufferView": len(self.views), "componentType": 5125 if whole else FLOATS, "count": len(values), "type": name}
                                         | ({"min": values.min(0).tolist(), "max": values.max(0).tolist()} if len(self.doc["accessors"]) == first else {}))
            self.doc["bufferViews"].append({"buffer": 0, "target": 34963 if whole else 34962})
            self.views.append(values.tobytes())
        self.doc["meshes"][mesh]["primitives"].append(
            {"attributes": {"POSITION": first, "NORMAL": first + 1, "TEXCOORD_0": first + 2}, "indices": first + 3, "material": material})

    def write(self) -> None:
        """Only what is still used, each view on four bytes."""
        doc, blob = self.doc, bytearray()
        used = sorted({i for m in doc["meshes"] for p in m["primitives"] for i in (*p["attributes"].values(), p["indices"])})
        views = [doc["accessors"][i]["bufferView"] for i in used] + [im["bufferView"] for im in doc.get("images", []) if "bufferView" in im]
        new_view, new_accessor = {v: k for k, v in enumerate(views)}, {a: k for k, a in enumerate(used)}
        doc["accessors"] = [{**doc["accessors"][i], "bufferView": new_view[doc["accessors"][i]["bufferView"]]} for i in used]
        for image in doc.get("images", []):
            if "bufferView" in image:
                image["bufferView"] = new_view[image["bufferView"]]
        for mesh in doc["meshes"]:
            for p in mesh["primitives"]:
                p["attributes"], p["indices"] = {k: new_accessor[i] for k, i in p["attributes"].items()}, new_accessor[p["indices"]]
        made = []
        for v in views:
            made.append({**doc["bufferViews"][v], "byteOffset": len(blob), "byteLength": len(self.views[v])})
            blob += self.views[v] + b"\0" * (-len(self.views[v]) % 4)
        doc["bufferViews"], doc["buffers"] = made, [{"byteLength": len(blob)}]
        text = json.dumps(doc, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        chunks = struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob)
        self.path.write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks)


def clear(path: Path, others: list[Path]) -> str:
    """Cut from the model at path what lies in the others' surfaces, and say how much that was."""
    parts = [tracks.load(p)[0] for p in (path, *others)]
    mine, corners = len(parts[0][0]), np.concatenate([p[0] for p in parts])
    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    shared, area = defaultdict(set), 0.0
    for a, b, m2, _ in tracks.between(parts):
        a, b = min(a, b), max(a, b)
        if a < mine <= b and normal[a] @ normal[b] > 0:  # both seen from the same side
            shared[a].add(b)
            area += m2
    left = {t: w for t, b in shared.items() if (w := cut_triangle(corners[t], corners[sorted(b)])) is not None}
    if left:
        model = Model(path)
        model.cut(left)
        model.write()
    return f"{path.stem}: {area:.2f} m2 lay in {', '.join(p.stem for p in others)}; {len(left)} of {mine} triangles cut into {sum(map(len, left.values()))}"


def test() -> None:
    corner = np.array([[0, 5, 0], [0, 5, 4], [4, 5, 0]], float)
    other = np.array([[[1, 5, -90], [1, 5, 90], [300, 5, 0]]], float)
    weights = cut_triangle(corner, other)
    points = weights @ corner
    sides = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
    assert abs(sides[:, 1].sum() / 2 - 3.5) < 0.02 and (sides[:, 1] > 0).all(), "the metre outside is left, facing the same way"
    assert np.allclose(weights.sum(-1), 1) and (weights > -1e-9).all(), "every new corner lies on the old triangle"
    assert cut_triangle(corner, other + [50, 0, 0]) is None, "one that is elsewhere takes nothing"
    assert len(cut_triangle(corner, np.array([[[-20, 5, -20], [-20, 5, 60], [60, 5, -20]]], float))) == 0, "one that covers it takes all"
    print("ok")


if __name__ == "__main__":
    if "--test" in sys.argv:
        test()
    else:
        folder = Path(sys.argv[1]) if len(sys.argv) > 1 else FOLDER
        for name, others in PAIRS.items():
            for _ in range(PASSES):
                print(clear(folder / f"{name}.glb", [folder / f"{o}.glb" for o in others]), flush=True)
