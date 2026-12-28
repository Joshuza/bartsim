"""Cut away the part of a model's surface that lies in another piece of the same material.

A box set against a wall of the same brick puts two faces in one plane. The graphics card cannot say which is in front,
and as each has its own brick pattern and its own baked light, the corner flickers. This keeps one of the two wherever they
overlap, with its pictures and its light where they were. A face clearly in front of another stays whatever its size: a
sign on a wall of the same baked picture, a door's window 2 mm before its frame. Of two in one plane the
piece with the larger surface stays.

  python3 pipeline/cut_overlaps.py assets/sf/stations/powell.glb           says what it would cut
  python3 pipeline/cut_overlaps.py --write MODEL.glb [OUT.glb]             cuts it, in place unless OUT is given (written only if there is something to cut)
  python3 pipeline/cut_overlaps.py --test                                  checks itself

sim/scripts/optimize-models.mjs runs this on every model it makes a web copy of, so the builders need not think of it.

With --any it then does the same for two different materials, and there the smaller piece of two in one plane stays: a sign,
a lamp or a strip of trim shows, and the wall loses what lay behind it. Streets and open-air models go without --any.

Only opaque materials, and only meshes drawn once: a mesh with several copies is one shape in several places. One
plain colour in itself is left: a swap there shows nothing.
"""
from __future__ import annotations

import argparse
import json
import os
import struct
import tempfile
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapely

import check_flicker as F

MARGIN_M = 0.004  # faces that share less than this across lie side by side
SMALLEST_M2 = 2e-5  # what is left of a cut triangle and is smaller than this is dropped with it
FRONT_M = 0.0005  # a face this far before another is the one in front; nearer than this they are in one plane
WELD_M = 0.0005  # corners this near are one corner, when the pieces of a mesh are told apart


def family(name: str) -> str:
    """A station's materials come once for each stretch of platform ("stn_db_brick.s29838_s29880"): one material to the eye."""
    return name.split(".s")[0]


class Model:
    """A glb with its triangles laid out where they stand."""

    def __init__(self, path: Path) -> None:
        raw = path.read_bytes()
        n = struct.unpack_from("<I", raw, 12)[0]
        self.doc, self.blob = json.loads(raw[20:20 + n]), raw[28 + n:]
        self.parts = []  # (primitive, its vertex attributes, its triangles)
        self.changed = {}  # part -> (attributes, triangles)
        corners, owner, step = [], [], []
        grid = F.grids(self.doc, F.grid_most(path))
        for mesh, at in self._drawn_once():
            for part in self.doc["meshes"][mesh]["primitives"]:
                if not self._takes(part):
                    continue
                own = {key: F.accessor(self.doc, self.blob, i) for key, i in part["attributes"].items()}
                count = len(own["POSITION"])
                order = F.accessor(self.doc, self.blob, part["indices"])[:, 0].astype(int) if "indices" in part else np.arange(count)
                order = order.reshape(-1, 3)
                corners.append((own["POSITION"].astype(float) @ at[:3, :3].T + at[:3, 3])[order])
                owner.append(np.column_stack([np.full(len(order), len(self.parts)), np.arange(len(order))]))
                step.append(np.full(len(order), grid[mesh]))
                self.parts.append((part, own, order))
        self.corners = np.concatenate(corners) if corners else np.zeros((0, 3, 3))
        self.owner = np.concatenate(owner) if owner else np.zeros((0, 2), int)
        self.step = np.concatenate(step) if step else np.zeros(0)
        names = [family(m.get("name", f"material {i}")) for i, m in enumerate(self.doc.get("materials", []))]
        kinds = {name: k for k, name in enumerate(dict.fromkeys(names))}
        self.names = list(kinds)
        self.kind = np.array([kinds[names[self.parts[p][0]["material"]]] for p in self.owner[:, 0]], int)
        self.plain = np.array([self._is_plain(self.parts[p][0]) for p in self.owner[:, 0]], bool)
        self.both = np.array([self.doc["materials"][self.parts[p][0]["material"]].get("doubleSided", False) for p in self.owner[:, 0]], bool)

    def _drawn_once(self):
        places = defaultdict(list)

        def visit(i: int, above: np.ndarray, moves: bool) -> None:
            node = self.doc["nodes"][i]
            at = above @ F.matrix(node)
            if "mesh" in node:
                single = not moves and "skin" not in node and "EXT_mesh_gpu_instancing" not in node.get("extensions", {})
                places[node["mesh"]].append(at if single else None)
            for child in node.get("children", []):
                visit(child, at, moves or child in moving)

        moving = {c["target"].get("node") for a in self.doc.get("animations", []) for c in a["channels"]}
        for root in self.doc["scenes"][self.doc.get("scene", 0)]["nodes"]:
            visit(root, np.eye(4), root in moving)
        return [(mesh, at[0]) for mesh, at in places.items() if len(at) == 1 and at[0] is not None]

    def _takes(self, part: dict) -> bool:
        if part.get("mode", 4) != 4 or "material" not in part or "targets" in part:
            return False
        if self.doc["materials"][part["material"]].get("alphaMode", "OPAQUE") != "OPAQUE":
            return False
        return all(self.doc["accessors"][i]["componentType"] == 5126 for i in part["attributes"].values())

    def _is_plain(self, part: dict) -> bool:
        """One colour all over: no picture, no baked light, no colours of its own. A strip of a kit's sheet is a picture too."""
        material = self.doc["materials"][part["material"]]
        return not any("exture" in key for key in [*material, *material.get("pbrMetallicRoughness", {})]) and "COLOR_0" not in part["attributes"]

    def save(self, path: Path) -> None:
        """Write the model with its changed parts, and without the numbers nothing uses any more."""
        doc, chunks, at = json.loads(json.dumps(self.doc)), [], 0
        fresh = {}  # accessor -> its new values
        flat = [part for mesh in doc["meshes"] for part in mesh["primitives"]]
        was = [part for mesh in self.doc["meshes"] for part in mesh["primitives"]]
        place = {id(part): k for k, part in enumerate(was)}
        for p, (own, order) in self.changed.items():
            part = flat[place[id(self.parts[p][0])]]
            for key, values in own.items():
                part["attributes"][key] = self._new_accessor(doc, fresh, values, {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4"}[values.shape[1]], 5126, key == "POSITION")
            wide = len(own["POSITION"]) > 65535
            part["indices"] = self._new_accessor(doc, fresh, order.reshape(-1, 1).astype("<u4" if wide else "<u2"), "SCALAR", 5125 if wide else 5123, False)
        used = self._used_accessors(doc)
        slot = {i: k for k, i in enumerate(used)}
        views, moved = [], {}

        def view(old: int) -> int:
            nonlocal at
            if old not in moved:
                was = self.doc["bufferViews"][old]
                start = was.get("byteOffset", 0)
                moved[old] = put(self.blob[start:start + was["byteLength"]], {k: v for k, v in was.items() if k not in ("byteOffset", "byteLength", "buffer")})
            return moved[old]

        def put(data: bytes, extra: dict) -> int:
            nonlocal at
            views.append({"buffer": 0, "byteOffset": at, "byteLength": len(data), **extra})
            padded = data + b"\0" * (-len(data) % 4)
            chunks.append(padded)
            at += len(padded)
            return len(views) - 1

        accessors = []
        for i in used:
            a = dict(doc["accessors"][i])
            if i in fresh:
                a["bufferView"] = put(fresh[i].tobytes(), {"target": 34963 if a["type"] == "SCALAR" and a["componentType"] != 5126 else 34962})
            elif "bufferView" in a:
                a["bufferView"] = view(a["bufferView"])
            accessors.append(a)
        for image in doc.get("images", []):
            if "bufferView" in image:
                image["bufferView"] = view(image["bufferView"])
        self._renumber(doc, slot)
        doc["accessors"], doc["bufferViews"], doc["buffers"] = accessors, views, [{"byteLength": at}]
        text = json.dumps(doc, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        body = b"".join(chunks)
        whole = struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(body)) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(body), 0x004E4942) + body
        handle, name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        with os.fdopen(handle, "wb") as out:
            out.write(whole)
        os.chmod(name, 0o644)
        os.replace(name, path)  # the game never reads half a file

    @staticmethod
    def _new_accessor(doc: dict, fresh: dict, values: np.ndarray, kind: str, number: int, ends: bool) -> int:
        a = {"componentType": number, "count": len(values), "type": kind}
        if ends:
            a |= {"min": values.min(0).tolist(), "max": values.max(0).tolist()}
        doc["accessors"].append(a)
        fresh[len(doc["accessors"]) - 1] = values
        return len(doc["accessors"]) - 1

    @staticmethod
    def _holders(doc: dict):
        """Every (dict, key) that names an accessor."""
        for mesh in doc["meshes"]:
            for part in mesh["primitives"]:
                for group in [part["attributes"], *part.get("targets", [])]:
                    yield from ((group, key) for key in group)
                if "indices" in part:
                    yield part, "indices"
        for skin in doc.get("skins", []):
            if "inverseBindMatrices" in skin:
                yield skin, "inverseBindMatrices"
        for animation in doc.get("animations", []):
            for sampler in animation["samplers"]:
                yield from ((sampler, key) for key in ("input", "output"))
        for node in doc["nodes"]:
            group = node.get("extensions", {}).get("EXT_mesh_gpu_instancing", {}).get("attributes", {})
            yield from ((group, key) for key in group)

    def _used_accessors(self, doc: dict) -> list[int]:
        return sorted({holder[key] for holder, key in self._holders(doc)})

    def _renumber(self, doc: dict, slot: dict[int, int]) -> None:
        for holder, key in list(self._holders(doc)):
            holder[key] = slot[holder[key]]


def overlap_pairs(model: Model, mixed: bool = False) -> np.ndarray:
    """(n, 2) triangles whose faces lie in one another by more than an edge: of one material, or if mixed of two."""
    corners, kind = model.corners, np.zeros(len(model.kind), int) if mixed else model.kind
    cross = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    size = np.linalg.norm(cross, axis=1)
    real = np.flatnonzero((size > 2 * F.AREA_M2 * 0.25) & (mixed | ~model.plain))
    found = [np.zeros((0, 2), int)]
    gap = F.GAP_M + 2 * (model.step.max() if len(model.step) else 0)
    for k in np.unique(kind[real]):  # one material at a time: the rest of the model cannot cover it
        own = real[kind[real] == k]
        tris, normal = corners[own], cross[own] / size[own][:, None]
        strongest = np.abs(normal).argmax(1)
        flip = np.sign(normal[np.arange(len(own)), strongest])
        for lo, members, _ in F.tiles(tris):
            pairs = members[F.candidates(tris[members], normal[members], flip[members], gap, lo, lo + F.TILE_CELLS - 1)]
            if mixed:
                pairs = pairs[model.kind[own[pairs[:, 0]]] != model.kind[own[pairs[:, 1]]]]
            if len(pairs):
                pairs = pairs[lie_in_one_another(tris, normal, pairs, F.GAP_M + model.step[own][pairs].sum(1), model.both[own])]
                found.append(own[pairs])
    return np.unique(np.concatenate(found), axis=0)


def lie_in_one_another(tris: np.ndarray, normal: np.ndarray, pairs: np.ndarray, gap: np.ndarray, both: np.ndarray) -> np.ndarray:
    """Which pairs share a plane and more than MARGIN_M in every direction of it (separating axes along each edge)."""
    i, j = pairs.T
    facing = np.einsum("ij,ij->i", normal[i], normal[j])
    keep = (np.abs(facing) > 1 - F.TILT ** 2 * 8) & ((facing > 0) | (both[i] & both[j]))
    offs = np.einsum("nkj,nj->nk", tris[j] - tris[i][:, :1], normal[i])
    keep &= (offs.min(1) < gap) & (offs.max(1) > -gap)
    at = np.flatnonzero(keep)
    a, b, n = tris[i[at]], tris[j[at]], normal[i[at]]
    apart = np.zeros(len(at), bool)
    for tri in (a, b):
        for e in range(3):
            side = np.cross(n, tri[:, (e + 1) % 3] - tri[:, e])
            side /= np.maximum(np.linalg.norm(side, axis=1), 1e-12)[:, None]
            pa, pb = np.einsum("nkj,nj->nk", a - a[:, :1], side), np.einsum("nkj,nj->nk", b - a[:, :1], side)
            apart |= np.minimum(pa.max(1), pb.max(1)) - np.maximum(pa.min(1), pb.min(1)) < MARGIN_M
    keep[at[apart]] = False
    return keep


def pieces(model: Model) -> np.ndarray:
    """For each triangle, how much surface its piece has: the triangles joined to it by shared corners."""
    flat = np.column_stack([np.round(model.corners.reshape(-1, 3) / WELD_M).astype(np.int64), np.repeat(model.owner[:, 0], 3)])
    _, corner = np.unique(flat, axis=0, return_inverse=True)
    corner = corner.reshape(-1, 3)
    from scipy.sparse import coo_array
    from scipy.sparse.csgraph import connected_components
    count = corner.max() + 1
    links = np.concatenate([corner[:, :2], corner[:, 1:]])
    _, label = connected_components(coo_array((np.ones(len(links)), links.T), (count, count)), directed=False)
    own = label[corner[:, 0]]
    area = np.linalg.norm(np.cross(model.corners[:, 1] - model.corners[:, 0], model.corners[:, 2] - model.corners[:, 0]), axis=1) / 2
    return np.round(np.bincount(own, area)[own], 4)


def losers(model: Model, pairs: np.ndarray, size: np.ndarray) -> np.ndarray:
    """(n, 2) the triangle of each pair that gives way, and the one that stays: the one in front, or in one plane the larger."""
    from scipy.sparse import coo_array
    from scipy.sparse.csgraph import connected_components
    cross = np.cross(model.corners[:, 1] - model.corners[:, 0], model.corners[:, 2] - model.corners[:, 0])
    across = np.linalg.norm(cross, axis=1)
    small, large = np.where((across[pairs[:, 0]] < across[pairs[:, 1]])[:, None], pairs, pairs[:, ::-1]).T
    normal = cross[large] / across[large][:, None]
    ahead = np.einsum("ij,ij->i", model.corners[small].mean(1) - model.corners[large, 0], normal)
    ahead[np.einsum("ij,ij->i", cross[small], normal) < 0] = 0  # back to back: each is in front from its own side
    by_size = (size[small] < size[large]) | ((size[small] == size[large]) & (small < large))
    small_loses = np.where(np.abs(ahead) > FRONT_M, ahead < 0, by_size)
    lost, kept = np.where(small_loses, small, large), np.where(small_loses, large, small)
    # Where the two rules run in a ring every face of a heap would go. There the size alone decides.
    count = len(size)
    _, ring = connected_components(coo_array((np.ones(len(lost)), (lost, kept)), (count, count)), connection="strong")
    small_loses = np.where(ring[lost] == ring[kept], by_size, small_loses)
    return np.column_stack([np.where(small_loses, small, large), np.where(small_loses, large, small)])


def cut(model: Model, mixed: bool = False) -> dict[str, float]:
    """Take the covered part out of the model's triangles (kept until save). The m2 cut from each material."""
    pairs = overlap_pairs(model, mixed)
    gone = defaultdict(float)
    if not len(pairs):
        return gone
    size = pieces(model) * (-1 if mixed else 1)
    covers = defaultdict(list)  # triangle -> those that stay in its place
    for loser, keeper in losers(model, pairs, size):
        covers[loser].append(keeper)
    new = defaultdict(list)  # part -> (triangle, barycentric corners of what is left of it)
    for tri, keepers in covers.items():
        a, b, c = model.corners[tri]
        n = np.cross(b - a, c - a)
        u = (b - a) / np.linalg.norm(b - a)
        v = np.cross(n / np.linalg.norm(n), u)
        flat = lambda points: np.column_stack([(points - a) @ u, (points - a) @ v])
        own = flat(model.corners[tri])
        shape = shapely.Polygon(own)
        rest = shape.difference(shapely.union_all([shapely.Polygon(flat(model.corners[k])) for k in keepers]))
        lost = shape.area - rest.area
        if lost < F.AREA_M2 / 4:
            continue
        gone[model.names[model.kind[tri]]] += lost
        left = [np.asarray(t.exterior.coords)[:3] for g in shapely.get_parts(rest) if g.geom_type == "Polygon" and g.area > SMALLEST_M2
                for t in shapely.constrained_delaunay_triangles(g).geoms if t.area > SMALLEST_M2 / 10]
        inverse = np.linalg.inv(np.column_stack([own, np.ones(3)]))
        weights = []
        for points in left:
            (x0, y0), (x1, y1), (x2, y2) = points
            if (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0) < 0:
                points = points[::-1]
            weights.append(np.clip(np.column_stack([points, np.ones(3)]) @ inverse, 0, 1))
        part, number = model.owner[tri]
        new[part].append((number, weights))
    for part, cuts in new.items():
        _, own, order = model.parts[part]
        keep = np.ones(len(order), bool)
        added, base = defaultdict(list), len(own["POSITION"])
        tris = 0
        for number, weights in cuts:
            keep[number] = False
            for w in weights:
                tris += 1
                for key, values in own.items():
                    added[key].append(w.astype(np.float64) @ values[order[number]].astype(np.float64))
        grown = {key: np.concatenate([values, *added[key]]).astype("<f4") for key, values in own.items()}
        order = np.concatenate([order[keep], base + np.arange(3 * tris).reshape(-1, 3)])
        if not len(order):
            continue  # a part with nothing left would not load; its faces are few and stay
        used, index = np.unique(order, return_inverse=True)
        model.changed[part] = ({key: values[used] for key, values in grown.items()}, index.reshape(-1, 3))
    return gone


def cut_file(path: Path, out: Path, mixed: bool) -> dict[str, float]:
    """Cut a model, one material at a time and then, if mixed, between materials, and write it if anything went."""
    model = Model(path)
    gone = dict(cut(model))
    if gone:
        model.save(out)
    if mixed:
        model = Model(out if gone else path)
        more = cut(model, True)  # after the first: with one order each, no place can lose every face it had
        if more:
            model.save(out)
        for name, m2 in more.items():
            gone[name] = gone.get(name, 0) + m2
    return {name: round(m2, 6) for name, m2 in gone.items()}


def self_check() -> None:
    def quad(x0: float, x1: float, y0: float, y1: float, z: float = 0.0) -> list:
        return [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]

    def write(path: Path, quads: list, of: list | None = None) -> None:
        points = np.array(quads, "<f4").reshape(-1, 3)
        of = np.array(of or [0] * len(quads))
        order = (np.argsort(of, kind="stable")[:, None] * 4 + np.array([0, 1, 2, 0, 2, 3])).reshape(-1).astype("<u2")
        sixes = np.cumsum([0, *np.bincount(of)]) * 6  # each material's own run of the indices
        uv = (points[:, :2] * 2).astype("<f4")
        body = points.tobytes() + uv.tobytes() + order.tobytes()
        body += b"\0" * (-len(body) % 4)
        ends = np.cumsum([0, points.nbytes, uv.nbytes, order.nbytes])
        doc = {"asset": {"version": "2.0"}, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}], "buffers": [{"byteLength": len(body)}],
               "materials": [{"name": f"{name}.s0_s1", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}} for name in ("brick", "sign")],
               "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "indices": 2 + m, "material": m} for m in range(of.max() + 1)]}],
               "bufferViews": [{"buffer": 0, "byteOffset": int(a), "byteLength": int(b - a)} for a, b in zip(ends, ends[1:])],
               "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(points), "type": "VEC3", "min": points.min(0).tolist(), "max": points.max(0).tolist()},
                             {"bufferView": 1, "componentType": 5126, "count": len(points), "type": "VEC2"},
                             *({"bufferView": 2, "byteOffset": int(a * 2), "componentType": 5123, "count": int(b - a), "type": "SCALAR"} for a, b in zip(sixes, sixes[1:]))]}
        text = json.dumps(doc).encode()
        text += b" " * (-len(text) % 4)
        path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(body)) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(body), 0x004E4942) + body)

    def area(model: Model) -> float:
        return float(np.linalg.norm(np.cross(model.corners[:, 1] - model.corners[:, 0], model.corners[:, 2] - model.corners[:, 0]), axis=1).sum() / 2)

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "wall.glb"
        write(path, [quad(0, 4, 0, 3), quad(1, 2, 1, 2)], [0, 1])
        assert cut_file(path, path, True) == {"brick": 1.0}, "a sign on a wall stays, and the wall loses what is behind it"
        assert abs(area(Model(path)) - 12) < 1e-4
        # A 4 x 3 m wall, a 1 m strip half in it, and one beside it that only touches.
        write(path, [quad(0, 4, 0, 3), quad(3.5, 4.5, 0, 2), quad(-1, 0, 0, 3)])
        model = Model(path)
        gone = cut(model)
        assert abs(gone["brick"] - 1.0) < 1e-4, gone
        model.save(path)
        after = Model(path)
        assert abs(area(after) - (12 + 1 + 3)) < 1e-4, "the wall is whole, and the strip has its half outside it"
        assert not cut(after), "nothing is left to cut"
        (_, own, _), = after.parts
        assert np.allclose(own["TEXCOORD_0"], own["POSITION"][:, :2] * 2, atol=1e-5), "each corner has the picture it had there"
        cross = np.cross(after.corners[:, 1] - after.corners[:, 0], after.corners[:, 2] - after.corners[:, 0])
        assert (cross[:, 2] > 0).all(), "every face still faces the same way"
        # A small pane 1 mm in front of a larger one of the same material is what one sees, and so is a larger board in front of a small sign.
        write(path, [quad(0, 4, 0, 3), quad(1, 2, 1, 2, 0.001)])
        model = Model(path)
        cut(model)
        model.save(path)
        heights = Model(path)
        front = heights.corners[:, 0, 2] > 0.0005
        across = np.linalg.norm(np.cross(heights.corners[:, 1] - heights.corners[:, 0], heights.corners[:, 2] - heights.corners[:, 0]), axis=1) / 2
        assert abs(across[front].sum() - 1) < 1e-4 and abs(across[~front].sum() - 11) < 1e-4, "the pane in front stays"
        # And one 20 mm in front, as a window stands out from its wall, is not touched and takes nothing from the wall.
        write(path, [quad(0, 4, 0, 3), quad(1, 2, 1, 2, 0.02)])
        assert not cut(Model(path)) and not cut(Model(path), True), "a window well in front of a wall is left alone"
        write(path, [quad(0, 4, 0, 3, 0.001), quad(1, 2, 1, 2)], [0, 1])
        assert cut_file(path, path, True) == {"sign": 1.0}, "a board in front of a sign hides it"
        # Three in a ring: the first clearly before the second, and the rest too close to call. One must stay everywhere.
        write(path, [quad(0, 1, 0, 1, 0.0008), quad(0, 3, 0, 3), quad(0, 2, 0, 2, 0.0004)])
        model = Model(path)
        cut(model)
        model.save(path)
        assert abs(area(Model(path)) - 9) < 1e-4, "no spot loses every face it had"
    print("ok")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("files", nargs="*", type=Path)
    p.add_argument("--write", action="store_true")
    p.add_argument("--any", action="store_true", help="also between two materials")
    p.add_argument("--test", action="store_true")
    o = p.parse_args()
    if o.test:
        self_check()
    elif o.write:
        gone = cut_file(o.files[0], o.files[-1], o.any)
        print(f"{o.files[0].stem}: {sum(gone.values()):.2f} m2 cut")
    else:
        for path in o.files:
            gone = cut(Model(path), o.any)
            worst = ", ".join(f"{name} {m2:.2f}" for name, m2 in sorted(gone.items(), key=lambda g: -g[1])[:5])
            print(f"{sum(gone.values()):8.2f} m2  {path.stem}  {worst}", flush=True)
