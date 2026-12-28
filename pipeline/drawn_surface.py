"""The surfaces the shipped models draw, read back from their glTF files, for things that must stand on them.

A fence laid on the lidar's bare earth hangs over the drawn ground or sinks into it, because the ground is drawn
coarser, shaped round the track and let down (pipeline/red_line_ground.py), and stations, beds and decks stand on it.
DrawnSurface loads every model of assets/sf/models.d that reaches into a box and answers, for points in plan:
  top(xy, near, below, above)  the highest flat surface within [near - below, near + above] and what it is made of
  crossing(a, b, bottom, top)  whether an upright face (a wall, column, stair or platform edge) crosses the segment a-b
Leaves, weeds, wires, glass and the fences themselves are not surfaces (NOT_SURFACE, FENCE).
Coordinates are x east, y north, z up, as every model of the line. Needs numpy and scipy.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_track import accessor, read_glb, world_matrices  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
FENCE = re.compile(r"chain|fence|oa_rail_post")
# far_city_strip is a flat picture of the track for far views: it lies under everything and carries nothing
NOT_SURFACE = re.compile(r"leaf|(?<!s)tree|ivy|weed|shrub|bush|crown|grass_tuft|wire|cable|glass|sky|railing|^far_city_strip", re.I)
# What a fence must not stand on: a station's floors and beds, track, tunnels, buildings and decks
GROUND = re.compile(r"^red_ground_(near|far)(?!_skirt)|^far_ground|^ground_", re.I)  # the ground meshes, draped on the lidar, streets included
STREET = re.compile(r"near_street_.*(asphalt|concrete)")  # the paving among them
PAVED_LOW_M = 0.35  # paving this far under a foot still is what it stands on
STRUCTURE = re.compile(r"^stn_|^tunnel_|ballast|tie|sleeper|fastener|(?<!street_san_bruno)_bed\b|^ag_floor|facade|roof|wall|^far_city|deck|platform|canopy|stair|steel_running|rail_head", re.I)
REPLANNED = re.compile(r"^sf/open_air/(fence|rail)_")  # the fences open_air_rail.py and osm_fences.py lay, which are being laid anew
BIG_M = 400.0  # triangles wider than this (the far skirt) are not looked under: a nearer ground lies over them


def parts(path: Path) -> list[tuple[str, np.ndarray]]:
    """(material, triangles n x 3 x 3) of every primitive a node draws once. Instanced meshes (trees, lamps,
    people) are left out: none is a fence or a ground."""
    doc, blob = read_glb(path)
    instanced = {n["mesh"] for n in doc["nodes"] if "mesh" in n and "EXT_mesh_gpu_instancing" in n.get("extensions", {})}
    out = []
    for mesh, m in world_matrices(doc):
        if mesh in instanced:
            continue
        for p in doc["meshes"][mesh]["primitives"]:
            if p.get("mode", 4) != 4 or "POSITION" not in p["attributes"]:
                continue
            v = accessor(doc, blob, p["attributes"]["POSITION"]).astype(float)
            idx = accessor(doc, blob, p["indices"]).reshape(-1).astype(np.int64) if "indices" in p else np.arange(len(v))
            w = v @ m[:3, :3].T + m[:3, 3]
            w = np.column_stack([w[:, 0], -w[:, 2], w[:, 1]])  # glTF's y up and -z north
            name = doc["materials"][p["material"]]["name"] if "material" in p else ""
            out.append((name, w[idx.reshape(-1, 3)]))
    return out


def plan_box(path: Path) -> np.ndarray | None:
    """(west, south, east, north) of a model, from its accessors' bounds, without reading its triangles."""
    doc, _ = read_glb(path)
    lo, hi = np.full(2, np.inf), np.full(2, -np.inf)
    for mesh, m in world_matrices(doc):
        for p in doc["meshes"][mesh]["primitives"]:
            a = doc["accessors"][p["attributes"]["POSITION"]] if "POSITION" in p["attributes"] else None
            if not a or "min" not in a:
                continue
            c = np.array([[x, y, z] for x in (a["min"][0], a["max"][0]) for y in (a["min"][1], a["max"][1]) for z in (a["min"][2], a["max"][2])])
            w = c @ m[:3, :3].T + m[:3, 3]
            xy = np.column_stack([w[:, 0], -w[:, 2]])
            lo, hi = np.minimum(lo, xy.min(0)), np.maximum(hi, xy.max(0))
    return None if np.isinf(lo).any() else np.r_[lo, hi]


def segment(t: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """The two corners of a triangle farthest apart in plan, and that distance."""
    d = np.linalg.norm(t[:, None, :2] - t[None, :, :2], axis=2)
    i, j = np.unravel_index(np.argmax(d), d.shape)
    return t[i], t[j], float(d[i, j])


def along_edges(t: np.ndarray, step: float = 0.5) -> np.ndarray:
    """Points every step or less along the edges of triangles (n, 3, 2): a fence's panels are wide, its corners far apart."""
    a, b = t.reshape(-1, 2), np.roll(t, -1, axis=1).reshape(-1, 2)
    k = int(min(40, max(1, np.ceil(np.linalg.norm(b - a, axis=1).max() / step)))) if len(a) else 1
    f = np.linspace(0, 1, k + 1)[None, :, None]
    return (a[:, None] + f * (b - a)[:, None]).reshape(-1, 2)


def heights_at(tris: np.ndarray, xy: np.ndarray, tree: cKDTree) -> list[tuple[int, float, int]]:
    """(point, height, triangle) wherever a triangle's plan covers one of the points."""
    out = []
    if not len(tris):
        return out
    centre = tris[:, :, :2].mean(1)
    radius = np.linalg.norm(tris[:, :, :2] - centre[:, None], axis=2).max(1)
    reach = tree.query(centre)[0] <= radius + 1e-6  # most triangles cover no point: one query for them all
    for k in np.nonzero((radius < BIG_M) & reach)[0]:
        near = tree.query_ball_point(centre[k], radius[k] + 1e-6)
        if not near:
            continue
        a, b, c = tris[k]
        m = np.array([[b[0] - a[0], c[0] - a[0]], [b[1] - a[1], c[1] - a[1]]])
        if abs(np.linalg.det(m)) < 1e-9:
            continue
        uv = np.linalg.solve(m, (xy[near] - a[:2]).T).T
        inside = (uv[:, 0] >= -1e-6) & (uv[:, 1] >= -1e-6) & (uv.sum(1) <= 1 + 1e-6)
        z = a[2] + uv[:, 0] * (b[2] - a[2]) + uv[:, 1] * (c[2] - a[2])
        out += [(near[i], float(z[i]), int(k)) for i in np.nonzero(inside)[0]]
    return out


def cross_at(a: np.ndarray, b: np.ndarray, lo: float, hi: float, walls: np.ndarray, tree: cKDTree, reach: float,
             end_m: float, least_m: float) -> bool:
    """Whether an upright face (x0, y0, x1, y1, bottom, top) crosses the segment a-b at its height, away from its ends."""
    d = b - a
    n = float(np.linalg.norm(d))
    if n < 1e-6:
        return False
    for k in tree.query_ball_point(a + d / 2, n / 2 + reach):
        w = walls[k]
        if min(hi, w[5]) - max(lo, w[4]) < least_m:
            continue
        e = w[2:4] - w[:2]
        den = d[0] * e[1] - d[1] * e[0]
        if abs(den) < 1e-9:
            continue
        q = w[:2] - a
        t, u = (q[0] * e[1] - q[1] * e[0]) / den, (q[0] * d[1] - q[1] * d[0]) / den
        if end_m / n < t < 1 - end_m / n and 0 <= u <= 1:
            return True
    return False


class DrawnSurface:
    """Every flat surface and upright face the shipped models draw near some points in plan."""

    def __init__(self, points: np.ndarray, pad: float = 20.0, assets: Path = SF, skip: re.Pattern | None = None) -> None:
        """points: where things will stand, in plan; only triangles within pad of one are kept, so a long stretch
        holds a few thousand triangles, not every model's whole mesh (a 2 km box held 4.8 GB). The fences of every
        model but those REPLANNED are kept too, as corners in plan (other_fence)."""
        flat, names, walls, fences = [], [], [], [np.zeros((0, 2))]
        points = np.asarray(points, float)[:, :2]
        near = cKDTree(points)
        lo, hi = points.min(0) - pad, points.max(0) + pad
        for f in sorted((assets / "models.d").glob("*.json")):
            url = json.loads(f.read_text())["url"]
            path = assets / url.removeprefix("sf/")
            if path.suffix != ".glb" or not path.exists() or (skip and skip.search(url)):
                continue
            b = plan_box(path)
            if b is None or b[2] < lo[0] or b[3] < lo[1] or b[0] > hi[0] or b[1] > hi[1]:
                continue
            for name, t in parts(path):
                if FENCE.search(name) and len(t) and not REPLANNED.search(url):
                    c = along_edges(t[:, :, :2])
                    fences.append(c[near.query(c)[0] <= pad])
                if FENCE.search(name) or NOT_SURFACE.search(name) or not len(t):
                    continue
                centre = t[:, :, :2].mean(1)
                reach = np.linalg.norm(t[:, :, :2] - centre[:, None], axis=2).max(1)
                t = t[near.query(centre)[0] <= reach + pad]
                if not len(t):
                    continue
                n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
                nz = np.abs(n[:, 2]) / np.maximum(np.linalg.norm(n, axis=1), 1e-12)
                flat.append(t[nz > 0.3])
                names += [name] * int((nz > 0.3).sum())
                for w in t[nz < 0.2]:
                    a, c, d = segment(w)
                    if d > 0.05:
                        walls.append([a[0], a[1], c[0], c[1], w[:, 2].min(), w[:, 2].max()])
        self.flat = np.concatenate(flat) if flat else np.zeros((0, 3, 3))
        corners = np.concatenate(fences)
        self.fence_tree = cKDTree(corners) if len(corners) else None
        self.names = np.array(names, object)
        self.walls = np.array(walls, float).reshape(-1, 6)
        self.wall_tree = cKDTree((self.walls[:, :2] + self.walls[:, 2:4]) / 2) if len(self.walls) else None
        self.wall_reach = float(np.linalg.norm(self.walls[:, 2:4] - self.walls[:, :2], axis=1).max() / 2) if len(self.walls) else 0.0

    def top(self, xy: np.ndarray, near: np.ndarray, below: float, above: float) -> tuple[np.ndarray, np.ndarray]:
        """The highest flat surface at each point between near - below and near + above (nan where none), and its material."""
        z, name = np.full(len(xy), np.nan), np.full(len(xy), "", object)
        if not len(xy):
            return z, name
        for i, h, k in heights_at(self.flat, xy, cKDTree(xy)):
            if near[i] - below <= h <= near[i] + above and not h <= z[i]:
                z[i], name[i] = h, self.names[k]
        return z, name

    def other_fence(self, xy: np.ndarray, within: float) -> np.ndarray:
        """Whether another model's fence (a station's own, a wall's) has a corner within `within` of each point in plan."""
        if self.fence_tree is None or not len(xy):
            return np.zeros(len(xy), bool)
        return self.fence_tree.query(np.asarray(xy, float)[:, :2], distance_upper_bound=within)[0] < np.inf

    def crossing(self, a: np.ndarray, b: np.ndarray, bottom: float, top: float, end_m: float = 0.3, least_m: float = 0.3) -> bool:
        """Whether an upright face crosses the segment a-b between bottom and top, away from its ends."""
        if self.wall_tree is None:
            return False
        return cross_at(np.asarray(a, float)[:2], np.asarray(b, float)[:2], bottom, top, self.walls, self.wall_tree, self.wall_reach, end_m, least_m)


def drawn_over(feet: np.ndarray, low: float, high: float) -> np.ndarray:
    """For feet (n, 3), whether some surface other than the ground lies between low and high over each, as a road
    on the ground, a bank, a platform or a trackbed over a weed planted on the ground under it, or
    whether a drawn street or sidewalk is what it stands on."""
    if not len(feet):
        return np.zeros(0, bool)
    drawn = DrawnSurface(feet[:, :2], pad=2.0)
    z, made_of = drawn.top(feet[:, :2], feet[:, 2] + (low + high) / 2, (high - low) / 2, (high - low) / 2)
    under = drawn.top(feet[:, :2], feet[:, 2], PAVED_LOW_M, high)[1]
    return np.isfinite(z) & np.array([not GROUND.search(m) for m in made_of], bool) | np.array([bool(STREET.search(m)) for m in under], bool)


def check() -> None:
    """A floor, a step on it and a wall across a line, made up."""
    s = DrawnSurface.__new__(DrawnSurface)
    floor = np.array([[[0, 0, 0], [10, 0, 0], [10, 10, 0]], [[0, 0, 0], [10, 10, 0], [0, 10, 0]]], float)
    step = floor * [0.2, 0.2, 0] + [0, 0, 1.0]
    s.flat, s.names = np.r_[floor, step], np.array(["red_ground_near", "red_ground_near", "stn_floor", "stn_floor"], object)
    s.walls = np.array([[5, -1, 5, 11, 0, 3]], float)
    s.wall_tree, s.wall_reach = cKDTree([[5, 5]]), 6.0
    s.fence_tree = cKDTree([[0.0, 3.0], [0.0, 3.2]])
    z, name = s.top(np.array([[1.0, 1.0], [8.0, 8.0], [20.0, 1.0]]), np.zeros(3), 2.0, 2.0)
    assert z[0] == 1.0 and name[0] == "stn_floor" and z[1] == 0.0 and np.isnan(z[2]), (z, name)
    assert s.top(np.array([[1.0, 1.0]]), np.zeros(1), 2.0, 0.5)[0][0] == 0.0, "a surface over the reach is not the top"
    assert s.crossing([2, 5], [8, 5], 0, 1.8) and not s.crossing([2, 5], [4, 5], 0, 1.8), "the wall at x 5 is crossed only by the first"
    assert s.other_fence(np.array([[0.0, 2.0], [0.0, 6.0]]), 1.5).tolist() == [True, False]
    assert len(along_edges(np.array([[[0, 0], [4, 0], [0, 1]]], float))) == 3 * 10, "its longest edge, 4.1 m, in 9 steps"
    assert STRUCTURE.search("stn_floor") and not STRUCTURE.search("red_ground_near_s-18500")
    assert not NOT_SURFACE.search("red_ground_near_street_asphalt") and NOT_SURFACE.search("ag_leaf_street") and NOT_SURFACE.search("oa_tree_bark"), "a street is no tree"
    assert STRUCTURE.search("stn_mb_bed") and not STRUCTURE.search("red_ground_near_street_san_bruno_bed.001"), "a planting bed is no track bed"
    assert GROUND.search("red_ground_near_street_asphalt") and not GROUND.search("red_ground_far_skirt")


if __name__ == "__main__":
    check()
    print("drawn_surface checks pass")
