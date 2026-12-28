"""Checks the "Middle Door" mats of the underground platforms: each is whole and nothing stands on it. A mat lies where a
middle door of a stopped train opens, so a wall, column or escalator box on one is itself in the wrong place, or the platform is.

    tools/lidar/.venv/bin/python pipeline/check_floor_mats.py MODEL.glb...     one line a station, one more for each mat with a fault

A station has 20: one for each car of a 10-car train on both faces of the platform. sim/test-models/floorWords.test.js runs this.
"""
import re
import sys
from pathlib import Path

import numpy as np
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

sys.path.insert(0, str(Path(__file__).parent))
from light_floor_words import WORD_M, load, view

PAINTS = {"dark": (0.10, 0.10, 0.11), "blue": (0.04, 0.22, 0.62), "white": (0.90, 0.90, 0.88)}   # station_details.boarding_marks
WHOLE_M = (0.85, 1.15)        # station_details.middle_door_decal draws 0.9 by 1.2 m
REACH_M = 0.8                 # a mat's faces lie within this of the middle of its words
LOW_M, HIGH_M = 0.04, 2.0     # what counts as standing on a mat, over its top
EDGE_M = 0.02                 # as far as this over a mat's edge is only touching


def in_world(gltf: dict) -> dict[int, tuple[np.ndarray, np.ndarray]]:
    """Turn and shift of every node with a mesh."""
    above = {c: i for i, n in enumerate(gltf["nodes"]) for c in n.get("children", [])}
    out = {}
    for i, node in enumerate(gltf["nodes"]):
        if "mesh" not in node:
            continue
        turn, shift, j = np.eye(3), np.zeros(3), i
        while j is not None:
            n = gltf["nodes"][j]
            here = Rotation.from_quat(n.get("rotation", [0, 0, 0, 1])).as_matrix() * np.array(n.get("scale", [1, 1, 1]))
            turn, shift, j = here @ turn, here @ shift + n.get("translation", [0, 0, 0]), above.get(j)
        out[i] = turn, shift
    return out


def triangles(path: str) -> list[tuple[str, np.ndarray, np.ndarray]]:
    """(material, corners n x 3 x 3 in the world, the paint of the mats on each or "")."""
    raw, gltf, start = load(path)
    out = []
    for i, (turn, shift) in in_world(gltf).items():
        for prim in gltf["meshes"][gltf["nodes"][i]["mesh"]]["primitives"]:
            name, at = gltf["materials"][prim["material"]]["name"], prim["attributes"]
            tris = view(raw, gltf, start, prim["indices"]).reshape(-1, 3).astype(int)
            points = view(raw, gltf, start, at["POSITION"]).astype(float) @ turn.T + shift
            paint = np.full(len(tris), next((k for k in PAINTS if f"decal_{k}" in name), ""), dtype="<U5")
            if "COLOR_0" in at:
                colour = view(raw, gltf, start, at["COLOR_0"])[:, :3]
                colour = colour if colour.dtype == np.dtype("<f4") else colour / np.iinfo(colour.dtype).max
                for k, value in PAINTS.items():
                    paint[np.abs(colour - value).max(1)[tris].max(1) < 0.004] = k
            out.append((re.sub(r"\.(station|s\d).*", "", name), points[tris], paint))
    return out


def mats(parts: list) -> list[tuple[shapely.Polygon, float]]:
    """Footprint and height of every mat, found by the words on it."""
    tris, paint = np.vstack([t for _, t, _ in parts]), np.concatenate([p for _, _, p in parts])
    flat = np.ptp(tris[:, :, 1], axis=1) < 0.004
    words = tris[(paint == "white") & flat & (np.ptp(tris, axis=1).max(1) < 0.3)].mean(1)
    base, out = tris[flat & np.isin(paint, ("dark", "blue"))], []
    if not len(words) or not len(base):
        return []
    words = words[cKDTree(base.mean(1)).query(words)[0] < REACH_M]   # not the other white paint of a station
    near = cKDTree(words).query_pairs(WORD_M, output_type="ndarray")
    word = connected_components(coo_matrix((np.ones(len(near)), near.T), (len(words),) * 2), False)[1]
    for k in range(word.max() + 1):
        middle = (words[word == k].min(0) + words[word == k].max(0)) / 2
        mine = base[np.linalg.norm(base.mean(1) - middle, axis=1) < REACH_M]
        if len(mine):
            out.append((shapely.oriented_envelope(shapely.MultiPoint(mine.reshape(-1, 3)[:, [0, 2]])), float(middle[1])))
    return out


def sides(shape: shapely.Polygon) -> list[float]:
    ring = np.array(shape.exterior.coords)
    return sorted(np.linalg.norm(np.diff(ring[:3], axis=0), axis=1))


def slab(tri: np.ndarray, low: float, high: float) -> np.ndarray:
    """The part of a triangle between two heights, seen from above."""
    for side, sign in ((low, 1), (high, -1)):
        kept = []
        for a, b in zip(tri, np.roll(tri, -1, axis=0)):
            da, db = sign * (a[1] - side), sign * (b[1] - side)
            if da >= 0:
                kept.append(a)
            if da * db < 0:
                kept.append(a + (b - a) * da / (da - db))
        tri = np.array(kept)
        if len(tri) < 2:
            return np.zeros((0, 2))
    return tri[:, [0, 2]]


def on_mat(shape: shapely.Polygon, top: float, parts: list) -> dict[str, float]:
    """Material: how far in over the mat's edge it stands, in metres."""
    inner, found = shape.buffer(-EDGE_M, join_style="mitre"), {}
    (x0, z0, x1, z1), centre = inner.bounds, shape.exterior
    for name, tris, _ in parts:
        lo, hi = tris.min(1), tris.max(1)
        for tri in tris[(lo[:, 0] < x1) & (hi[:, 0] > x0) & (lo[:, 2] < z1) & (hi[:, 2] > z0) & (lo[:, 1] < top + HIGH_M) & (hi[:, 1] > top + LOW_M)]:
            cut = slab(tri, top + LOW_M, top + HIGH_M)
            if len(cut) < 2:
                continue
            over = shapely.MultiPoint(cut).convex_hull.intersection(inner)
            if not over.is_empty:
                deep = max(centre.distance(shapely.Point(p)) for p in shapely.get_coordinates(over))
                found[name] = max(found.get(name, 0), deep)
    return found


def main() -> None:
    for path in sys.argv[1:]:
        parts = triangles(path)
        found, faults = mats(parts), []
        for shape, top in found:
            size, on_it = sides(shape), on_mat(shape, top, parts)
            said = [f"{n} {d * 100:.0f} cm in" for n, d in sorted(on_it.items(), key=lambda x: -x[1])]
            if size[0] < WHOLE_M[0] or size[1] < WHOLE_M[1]:
                said.append(f"cut to {size[0]:.2f} by {size[1]:.2f} m")
            if said:
                faults.append(f"  at x {shape.centroid.x:.1f} y {top:.2f} z {shape.centroid.y:.1f}: {', '.join(said)}")
        print(f"{Path(path).name}: {len(found)} mats, {len(faults)} with a fault", *faults, sep="\n")


if __name__ == "__main__":
    main()
