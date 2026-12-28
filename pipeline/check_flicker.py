"""Find surfaces that lie in one another. Where two surfaces share a plane, or nearly, the graphics card
cannot say which is in front, and the picture flickers between them as the camera moves.

A pair counts when both face the same way (or one is drawn from both sides), their planes are less than
GAP_M apart where they overlap, and they overlap by at least AREA_M2. Two pieces of the same material are left
out, since a swap between them shows nothing; --same lists them too. The web copy of a model rounds its points
to a grid as fine as its largest mesh allows (sim/scripts/optimize-models.mjs), 4 mm on a long piece of track, which can press
two surfaces together, so the gap grows by the grid of both. Files given together are checked
together, so a station can be held against the ground and the track beside it.

  python3 pipeline/check_flicker.py assets/train/fotf_d_car.glb            one model
  python3 pipeline/check_flicker.py --together A.glb B.glb                 several as they stand in the world
  python3 pipeline/check_flicker.py --test                                 checks itself
A model is checked a 64 m tile at a time, and a run stops cleanly (exit 3) past --limit-gb of memory (4 GB).
Needs numpy and shapely. Prints, for each pair of materials, the area and the places of the largest overlaps
(x, y up, z as in the file).
"""
from __future__ import annotations

import argparse
import itertools
import json
import resource
import struct
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapely

GAP_M = 0.0015  # nearer than this is one plane to the eye and to the model's own rounding
AREA_M2 = 0.0004  # 2 x 2 cm
GRID_STEPS = 65535  # optimize-models.mjs QUANTIZE.quantizePosition
FULL_M = 0.00025  # and its grid where a mesh is too long for those steps
CELL_M = 4.0  # planes are compared inside cells this big, so that rounding far from the origin does no harm
TILT = 0.004  # normals this much apart count as one direction
TILE_CELLS = 16  # the model is checked a tile of this many cells a side at a time (64 m), to bound its memory
PAIRS_AT_ONCE = 200_000
LIMIT_GB, OVER_LIMIT_EXIT = 4.0, 3  # a run stops cleanly, with this exit code, past this much memory (--limit-gb)
GRIDS = 5  # a pair is split by a border of each of the four measures (direction in x, y, z, and distance) in one grid at most, so a fifth has it whole
KIND = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def accessor(doc: dict, blob: bytes, i: int) -> np.ndarray:
    a = doc["accessors"][i]
    view, width, kind = doc["bufferViews"][a["bufferView"]], WIDTH[a["type"]], np.dtype(KIND[a["componentType"]])
    start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
    return np.ndarray((a["count"], width), kind, blob, start, (view.get("byteStride", width * kind.itemsize), kind.itemsize))


def matrix(node: dict) -> np.ndarray:
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(4, 4).T
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    turn = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m = np.eye(4)
    m[:3, :3] = turn * np.array(node.get("scale", (1, 1, 1)), float)
    m[:3, 3] = node.get("translation", (0, 0, 0))
    return m


def instances(doc: dict, blob: bytes, node: dict) -> list[np.ndarray]:
    """The places of a mesh drawn many times by EXT_mesh_gpu_instancing, each applied before the node's own transform
    (one identity when the node draws its mesh once). Without them every copy lay at its template's origin."""
    ext = node.get("extensions", {}).get("EXT_mesh_gpu_instancing")
    if not ext:
        return [np.eye(4)]
    values = {}
    for key, i in ext["attributes"].items():
        v = accessor(doc, blob, i).astype(float)
        if doc["accessors"][i].get("normalized"):
            v = np.maximum(v / np.iinfo(KIND[doc["accessors"][i]["componentType"]]).max, -1.0)
        values[key] = v
    count = len(next(iter(values.values())))
    return [matrix({k: values[n][j].tolist() for k, n in (("translation", "TRANSLATION"), ("rotation", "ROTATION"), ("scale", "SCALE"))
                    if n in values}) for j in range(count)]


def station_trial(path: Path) -> bool:
    """A station's model in some other folder: a trial must be measured as the game's own file will be."""
    if not path.is_file():
        return False
    with path.open("rb") as file:
        size = struct.unpack("<I", file.read(16)[12:])[0]
        file.seek(20)
        return b'"stn_' in file.read(size)


def grid_most(path: Path) -> float:
    """The largest steps the web copy's points may have: optimize-models.mjs gridMost."""
    if "/stations/" in str(path) or "assets/" not in str(path) and station_trial(Path(path)):
        return 0.0015
    return 0.004 if Path(path).name.startswith(("near_s", "freeway_")) else 0.02  # by name: a trial lies in another folder


def grids(doc: dict, most: float) -> list[float]:
    """How far apart the steps are that the web copy rounds each mesh's points to."""
    steps = []
    for mesh in doc.get("meshes", []):
        ends = [doc["accessors"][p["attributes"]["POSITION"]] for p in mesh["primitives"]]
        side = np.max([e["max"] for e in ends], 0) - np.min([e["min"] for e in ends], 0)
        steps.append(side.max() / GRID_STEPS)
    return steps if not steps or max(steps) <= most else [FULL_M] * len(steps)


def read(path: Path) -> tuple[np.ndarray, np.ndarray, list[tuple[str, bool]], np.ndarray]:
    """Every triangle (n, 3, 3) of a model where it stands, the number of its material, the materials' names, and the
    steps its web copy is rounded to."""
    raw = path.read_bytes()
    n = struct.unpack_from("<I", raw, 12)[0]
    doc, blob = json.loads(raw[20:20 + n]), raw[28 + n:]
    materials = [(m.get("name", f"material {i}"), m.get("doubleSided", False)) for i, m in enumerate(doc.get("materials", []))] + [("none", False)]
    corners, which, steps = [], [], []
    grid = grids(doc, grid_most(path))

    def visit(i: int, above: np.ndarray) -> None:
        node = doc["nodes"][i]
        at = above @ matrix(node)
        for part in doc["meshes"][node["mesh"]]["primitives"] if "mesh" in node else []:
            if part.get("mode", 4) != 4:
                continue
            own = accessor(doc, blob, part["attributes"]["POSITION"]).astype(float)
            order = accessor(doc, blob, part["indices"])[:, 0].astype(int) if "indices" in part else np.arange(len(own))
            for place in [at @ m for m in instances(doc, blob, node)]:  # each copy where it stands
                corners.append((own @ place[:3, :3].T + place[:3, 3])[order.reshape(-1, 3)])
                which.append(np.full(len(order) // 3, part.get("material", len(materials) - 1)))
                steps.append(np.full(len(order) // 3, grid[node["mesh"]]))
        for child in node.get("children", []):
            visit(child, at)

    for root in doc["scenes"][doc.get("scene", 0)]["nodes"]:
        visit(root, np.eye(4))
    if not corners:
        return np.zeros((0, 3, 3)), np.zeros(0, int), materials, np.zeros(0)
    return np.concatenate(corners), np.concatenate(which), materials, np.concatenate(steps)


def cells_of(corners: np.ndarray, normal: np.ndarray, gap: float, lo: np.ndarray, hi: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Which cells from lo to hi (cell numbers, both included) each triangle reaches: (triangle, cell) pairs, a big one in
    every cell its plane passes."""
    low = np.maximum(np.floor(corners.min(1) / CELL_M).astype(int), lo)
    high = np.minimum(np.floor(corners.max(1) / CELL_M).astype(int), hi)
    reach = (low <= high).all(1)
    one = reach & (low == high).all(1)
    owner, cell = [np.flatnonzero(one)], [low[one]]
    for i in np.flatnonzero(reach & ~one):
        axes = [np.arange(a, b + 1) for a, b in zip(low[i], high[i])]
        grid = np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)
        off = np.abs(((grid + 0.5) * CELL_M - corners[i, 0]) @ normal[i])
        grid = grid[off <= CELL_M * 0.5 * np.abs(normal[i]).sum() + gap]
        owner.append(np.full(len(grid), i))
        cell.append(grid)
    return np.concatenate(owner), np.concatenate(cell)


def candidates(corners: np.ndarray, normal: np.ndarray, flip: np.ndarray, gap: float, lo: np.ndarray, hi: np.ndarray) -> np.ndarray:
    """Pairs of triangles that share a cell from lo to hi and, roughly, a plane there."""
    owner, cell = cells_of(corners, normal, gap, lo, hi)
    facing = normal * flip[:, None]
    off = np.einsum("ij,ij->i", corners[owner, 0] - (cell + 0.5) * CELL_M, facing[owner])
    inside = np.abs(off) < CELL_M * 0.9
    owner, cell, off = owner[inside], cell[inside], off[inside]
    found = []
    plane_step = CELL_M * TILT + gap
    # Each triangle's plane axes, worked out once: a group shares one direction within TILT and is laid flat in the axes of its
    # first triangle, as before. Per group they cost a million small numpy calls on a big model.
    u = np.cross(facing, np.where(np.abs(facing[:, :1]) < 0.7, [[1.0, 0, 0]], [[0, 1.0, 0]]))
    v = np.cross(facing, u)
    for shift in range(GRIDS):
        key = np.column_stack([cell, np.floor(facing[owner] / (TILT * 4) + shift / GRIDS), np.floor(off / (plane_step * 2) + shift / GRIDS)]).astype(np.int64)
        order = np.lexsort(key.T)
        key, sorted_owner = key[order], owner[order]
        starts = np.flatnonzero(np.r_[True, (key[1:] != key[:-1]).any(1), True])
        size = np.diff(starts)
        for k in np.unique(size[size > 1]):  # all groups of one size at once
            groups = sorted_owner[starts[:-1][size == k][:, None] + np.arange(k)]
            if k >= 64:
                for group in groups:
                    low, high = boxes(corners[group], u[group[0]], v[group[0]])
                    i, j = tree_pairs(low, high)
                    keep = ((low[i] <= high[j]) & (low[j] <= high[i])).all(1)
                    found.append(np.sort(np.column_stack([group[i[keep]], group[j[keep]]]), axis=1))
                continue
            i, j = np.triu_indices(k, 1)
            for part in np.array_split(groups, max(1, len(groups) * k // 200_000)):
                low, high = boxes(corners[part], u[part[:, :1]], v[part[:, :1]])
                keep = ((low[:, i] <= high[:, j]) & (low[:, j] <= high[:, i])).all(-1)
                found.append(np.sort(np.column_stack([part[:, i][keep], part[:, j][keep]]), axis=1))
    return np.unique(np.concatenate(found), axis=0) if found else np.zeros((0, 2), int)


def boxes(tris: np.ndarray, u: np.ndarray, v: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Each triangle's (low, high) corners in the plane axes u and v (broadcast against the triangles)."""
    flat = np.stack([(tris * u[..., None, :]).sum(-1), (tris * v[..., None, :]).sum(-1)], -1)
    return flat.min(-2), flat.max(-2)


def tree_pairs(low: np.ndarray, high: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pairs (i < j) of boxes that may touch, for a group too big to pair everything with everything."""
    tree = shapely.STRtree(shapely.box(*low.T, *high.T))
    i, j = tree.query(tree.geometries)
    keep = i < j
    return i[keep], j[keep]


def overlaps(corners: np.ndarray, which: np.ndarray, both_sides: np.ndarray, same: bool = False, grid: np.ndarray | None = None) -> list[tuple[int, int, float, np.ndarray]]:
    """(triangle, triangle, area, place) of every pair that lies in one another."""
    cross = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    size = np.linalg.norm(cross, axis=1)
    solid = size > 2 * AREA_M2 * 0.25
    number = np.flatnonzero(solid)
    if not len(number):
        return []
    grid = np.zeros(len(number)) if grid is None else grid[solid]
    corners, which, cross, size = corners[solid], which[solid], cross[solid], size[solid]
    normal = cross / size[:, None]
    strongest = np.abs(normal).argmax(1)
    flip = np.sign(normal[np.arange(len(normal)), strongest])  # both faces of a plane get one direction; who sees them is settled below
    out, gap, seen_across = [], GAP_M + 2 * grid.max(), set()
    for lo, members, across in tiles(corners):
        if not same and (which[members] == which[members[0]]).all():
            continue  # one material alone shows no swap: the bay's water, triangles of 4 km in every tile, took hours
        found = members[candidates(corners[members], normal[members], flip[members], gap, lo, lo + TILE_CELLS - 1)]
        within_limit()
        found = found[may_lie(found, corners, normal, which, both_sides, same, grid)]
        twice = across[found].all(1)  # two triangles that both reach past this tile may share cells in another too
        for i, j in found[~twice]:
            out += overlap(i, j, corners, normal, which, both_sides, same, grid, number)
        for i, j in found[twice]:
            if (i, j) not in seen_across:
                seen_across.add((i, j))
                out += overlap(i, j, corners, normal, which, both_sides, same, grid, number)
    return out


def tiles(corners: np.ndarray):
    """(first cell, triangles, which of them reach past it) for each tile of TILE_CELLS cells a side that any triangle
    reaches. A cell lies in one tile, so the tiles together find each pair the whole model would; each holds only its
    own triangles and cells, so a big model needs no more memory than its busiest tile."""
    low = np.floor(corners.min(1) / CELL_M).astype(int) // TILE_CELLS
    high = np.floor(corners.max(1) / CELL_M).astype(int) // TILE_CELLS
    big = np.flatnonzero((low != high).any(1))
    reach = defaultdict(list)
    for t in big:
        for key in itertools.product(*(range(a, b + 1) for a, b in zip(low[t], high[t]))):
            reach[key].append(t)
    small = np.flatnonzero((low == high).all(1))
    order = small[np.lexsort(low[small].T)]
    cut = np.flatnonzero(np.r_[True, (low[order][1:] != low[order][:-1]).any(1), True]) if len(order) else [0]
    for a, b in zip(cut[:-1], cut[1:]):
        reach[tuple(low[order[a]])].extend(order[a:b].tolist())
    across = np.zeros(len(corners), bool)
    across[big] = True
    for key in sorted(reach):
        members = np.sort(np.array(reach.pop(key)))
        if len(members) > 1:
            yield np.array(key) * TILE_CELLS, members, across


def within_limit() -> None:
    """Stop cleanly when this process has used more memory than --limit-gb allows (the scan must share the Mac)."""
    used = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1 if sys.platform == "darwin" else 1 / 1024)
    if LIMIT_GB and used > LIMIT_GB * 1e9:
        print(f"STOPPED: {used / 1e9:.1f} GB of memory, over the limit of {LIMIT_GB} GB", flush=True)
        sys.exit(OVER_LIMIT_EXIT)


def may_lie(pairs: np.ndarray, corners: np.ndarray, normal: np.ndarray, which: np.ndarray, both_sides: np.ndarray, same: bool, grid: np.ndarray) -> np.ndarray:
    """The pairs that can pass the tests of overlap(), sorted out many at once: most candidates share a material, face apart or lie
    apart, and asking one by one took most of the time. The limits are a hair wider here, so overlap() has the last word."""
    keep = np.zeros(len(pairs), bool)
    for start in range(0, len(pairs), PAIRS_AT_ONCE):
        i, j = pairs[start:start + PAIRS_AT_ONCE].T
        facing = np.einsum("ij,ij->i", normal[i], normal[j])
        seen = (facing >= -1e-6) | both_sides[which[i]] | both_sides[which[j]]
        ok = np.flatnonzero((same | (which[i] != which[j])) & (np.abs(facing) >= 1 - TILT ** 2 * 8 - 1e-9) & seen)
        i, j = i[ok], j[ok]
        off = np.einsum("nkd,nd->nk", corners[i] - corners[j, :1], normal[j])  # overlap() measures at a place inside triangle i, so between its corners' distances
        limit = GAP_M + grid[i] + grid[j] + 1e-6
        keep[start + ok[(off.min(1) <= limit) & (off.max(1) >= -limit)]] = True
    return keep


def overlap(i: int, j: int, corners: np.ndarray, normal: np.ndarray, which: np.ndarray, both_sides: np.ndarray, same: bool,
            grid: np.ndarray, number: np.ndarray) -> list[tuple[int, int, float, np.ndarray]]:
    """The pair as (triangle, triangle, area, place) if the two lie in one another, else nothing."""
    if which[i] == which[j] and not same:
        return []
    facing = normal[i] @ normal[j]
    if abs(facing) < 1 - TILT ** 2 * 8 or (facing < 0 and not (both_sides[which[i]] or both_sides[which[j]])):
        return []
    n = normal[i]
    u = np.cross(n, (1, 0, 0) if abs(n[0]) < 0.7 else (0, 1, 0))
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    origin = corners[i, 0]
    a, b = (shapely.Polygon(np.column_stack([(t - origin) @ u, (t - origin) @ v])) for t in (corners[i], corners[j]))
    shared = a.intersection(b)
    if shared.area < AREA_M2:
        return []
    middle = shared.centroid
    x = origin + u * middle.x + v * middle.y
    if abs((x - corners[j, 0]) @ normal[j]) > GAP_M + grid[i] + grid[j]:
        return []
    return [(number[i], number[j], shared.area, x)]


def report(files: list[Path], same: bool, most: int) -> float:
    corners, which, names, both, grid = [], [], [], [], []
    for f in files:
        c, w, materials, steps = read(f)
        corners.append(c)
        grid.append(steps)
        which.append(w + len(names))
        names += [f"{f.stem}: {name}" if len(files) > 1 else name for name, _ in materials]
        both += [sides for _, sides in materials]
    which = np.concatenate(which)
    found = overlaps(np.concatenate(corners), which, np.array(both), same, np.concatenate(grid))
    pairs = defaultdict(list)
    for a, b, area, at in found:
        pairs[tuple(sorted((names[which[a]], names[which[b]])))].append((area, at))
    total = sum(area for *_, area, _ in found)
    print(f"{' + '.join(f.stem for f in files)}: {total:.2f} m2 in {len(pairs)} pairs of materials")
    for (a, b), places in sorted(pairs.items(), key=lambda p: -sum(x for x, _ in p[1]))[:most]:
        largest = "  ".join("(" + " ".join(f"{v:.2f}" for v in at) + ")" for _, at in sorted(places, key=lambda p: -p[0])[:3])
        print(f"  {sum(x for x, _ in places):9.3f} m2  {a}  with  {b}   {largest}")
    return total


def test() -> None:
    def square(z: float, size: float = 1.0, at: float = 0.0, up: bool = True) -> np.ndarray:
        p = np.array([[0, 0, z], [size, 0, z], [size, size, z], [0, size, z]], float) + [at, 0, 0]
        t = np.array([p[[0, 1, 2]], p[[0, 2, 3]]])
        return t if up else t[:, ::-1]

    def area(*parts: np.ndarray, both: bool = False) -> float:
        which = np.repeat(np.arange(len(parts)), [len(p) for p in parts])
        return sum(x[2] for x in overlaps(np.concatenate(parts), which, np.full(len(parts), both)))

    assert grid_most(Path("trial/near_s-14000.glb")) == grid_most(Path("assets/sf/ground_red/near_s-14000.glb")) == 0.004, "a trial tile as the live one"
    far = np.array([9000.0, -4000.0, 30.0])
    assert abs(area(square(0), square(0.001, at=0.5)) - 0.5) < 1e-6, "half of each lies in the other"
    assert area(square(0), square(0.01)) == 0, "a centimetre apart is clear"
    assert area(square(0), square(0, at=1.0)) == 0, "side by side is clear"
    assert area(square(0), square(0, up=False)) == 0, "back to back, each drawn from its own side"
    assert area(square(0), square(0, up=False), both=True) > 0.99, "back to back and drawn from both sides"
    assert abs(area(square(0, 40) + far, square(0, 1, at=17) + far) - 1) < 1e-3, "a small one in a big one, far from the origin"
    tilt = np.array([[1, 0, 0], [0, 0.8, -0.6], [0, 0.6, 0.8]])
    assert abs(area(square(0, 3) @ tilt.T, square(0, 1) @ tilt.T) - 1) < 1e-6, "on a slope"
    wall = np.array([[0.28, 0, 0.96], [0, 1, 0], [-0.96, 0, 0.28]])  # its direction falls on the borders of two grids
    for height in (0.0, 0.003122, 0.7, 1.3):
        assert abs(area(square(height, 2) @ wall.T, square(height + 1e-6, 1) @ wall.T) - 1) < 1e-6, f"a direction on a border, {height} m up"
    blob = np.array([[0, 0, 0], [5, 0, 0], [0, 0, 0]], np.float32).tobytes()
    doc = {"accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}], "bufferViews": [{"byteOffset": 0}]}
    node = {"extensions": {"EXT_mesh_gpu_instancing": {"attributes": {"TRANSLATION": 0}}}}
    assert [m[0, 3] for m in instances(doc, blob, node)] == [0, 5, 0], "each instance is placed by its own translation"
    big = TILE_CELLS * CELL_M * 3
    assert abs(area(square(0, big), square(0.001, big, at=10)) - (big - 10) * big) < 1e-3, "a pair across many tiles counts once"
    global LIMIT_GB
    kept, LIMIT_GB = LIMIT_GB, 1e-6
    try:
        within_limit()
        raise AssertionError("no stop past the memory limit")
    except SystemExit as stop:
        assert stop.code == OVER_LIMIT_EXIT, "stops with its own exit code"
    finally:
        LIMIT_GB = kept
    print("ok")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("files", nargs="*", type=Path)
    p.add_argument("--together", action="store_true")
    p.add_argument("--same", action="store_true", help="also pairs of one material")
    p.add_argument("--most", type=int, default=12, help="pairs of materials to print for each model")
    p.add_argument("--test", action="store_true")
    p.add_argument("--limit-gb", type=float, default=LIMIT_GB, help="stop cleanly past this much memory (0: no limit)")
    o = p.parse_args()
    LIMIT_GB = o.limit_gb
    if o.test:
        sys.exit(test())
    for group in [o.files] if o.together else [[f] for f in o.files]:
        report(group, o.same, o.most)
