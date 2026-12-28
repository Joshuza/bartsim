"""No bush set under a tree stands on hard ground: measured on the models themselves, not on the map
blender/build_open_air.py kept them off. A bush counts when it is a low tree at the distance from a tall trunk where the
builder sets one, and it is no surveyed tree of its own: small street trees do stand in sidewalks. Hard ground: the streets, sidewalks and freeways as drawn, and Glen Park's, which are part of the
ground's picture, from data/open_air/hard_ground.npz (pipeline/hard_ground.py). The low growth between Balboa Park and Glen Park
(assets/sf/above_ground.glb, blender/build_above_ground.py) is held to that map too, by its drawn leaves.

  tools/lidar/.venv/bin/python pipeline/bushes_off_paving.py [--test] [FOLDER of tiles] [hard_ground.npz] [above_ground.glb]
Prints how many bushes it looked at and a line for each one on hard ground.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import shapely
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pipeline")]
from glb_file import accessor, node_matrix, read_glb  # noqa: E402

SF = ROOT / "assets/sf"
MODEL_H = 10.0  # the tree models' height (blender/above_ground_trees.py)
BUSH_H, TALL_M = (1.5, 3.3), 5.4
OUT_M, OUT_RADII, SLACK_M = 0.4, (0.6, 1.125), 0.05  # the builder's UNDER_TRUNK_M, and UNDER_OUT times its 0.75
OVER = 0.45  # a bush's leaves reach about half its height to each side
SAME_M, SHIFT_M, FAR_SHIFT_M, SAME_H = 0.1, 2.0, 12.0, 0.005  # a surveyed tree stands at its place in the plan, or this near when moved clear of a wall; moved off a road it is farther, but as tall
LEVEL_M = (-1.5, 3.0)  # a road this far under or over the foot is the ground there; a higher one is a bridge over the bush
HARD = re.compile(r"near_street_.*(asphalt|concrete)|freeway_road")


def trees(path: Path) -> np.ndarray:
    """(x, y, foot, height, whether an oak) of every tree on a tile."""
    gltf, blob = read_glb(path)
    rows = []
    for node in gltf["nodes"]:
        name = gltf["meshes"][node["mesh"]]["name"] if "mesh" in node else ""
        if not name.startswith("tree_") or "speck" in name or "weeds" in name:
            continue
        copies = node.get("extensions", {}).get("EXT_mesh_gpu_instancing", {}).get("attributes")
        at = accessor(gltf, blob, copies["TRANSLATION"]) if copies else np.array([node.get("translation", (0, 0, 0))])
        size = accessor(gltf, blob, copies["SCALE"]) if copies else np.array([node.get("scale", (1, 1, 1))])
        rows.append(np.c_[at[:, 0], -at[:, 2], at[:, 1], size[:, 1] * MODEL_H, np.full(len(at), name.startswith("tree_oak"))])
    return np.concatenate(rows).astype(float) if rows else np.zeros((0, 5))


def set_under(t: np.ndarray) -> np.ndarray:
    """The low trees that stand where the builder sets a bush: beside a tall trunk, by the bush's own size."""
    low, tall = t[(t[:, 4] > 0) & (t[:, 3] > BUSH_H[0]) & (t[:, 3] < BUSH_H[1])], t[t[:, 3] >= TALL_M]
    if not len(low) or not len(tall):
        return low[:0]
    out, _ = cKDTree(tall[:, :2]).query(low[:, :2], k=min(12, len(tall)))
    out = out.reshape(len(low), -1)
    near, far = (OUT_M + r * low[:, 3:4] for r in OUT_RADII)
    return low[((out > near - SLACK_M) & (out < far + SLACK_M)).any(1)]


def surveyed() -> np.ndarray:
    """(x, y, height) of every tree and shrub measured by the lidar or read off the aerial (pipeline/open_air_plan.py, verge_growth.py; the yards' in yard_things.json)."""
    out, look = [], [json.loads(p.read_text()) for p in sorted([*(ROOT / "data/open_air").glob("*/plan_s*.json"), *(ROOT / "data/open_air").glob("*/aerial_trees.json"),
                                                              *(ROOT / "data/open_air").glob("*/yard_things.json"), *(ROOT / "data/open_air/ground").glob("*_growth.json")])]
    while look:
        part = look.pop()
        if isinstance(part, dict) and "x" in part and "height" in part:
            if part.get("k", "bush") == "bush":  # not a yard's shed or bins
                out.append((part["x"], part["y"], part["height"]))
        elif isinstance(part, (dict, list)):
            look += part.values() if isinstance(part, dict) else part
    return np.array(out, float)


def planted(low: np.ndarray, t: np.ndarray, plan: np.ndarray) -> np.ndarray:
    """The low trees that are none of the plan's: at no planned place, nor beside one where no taller tree stands."""
    tall = t[t[:, 3] >= TALL_M]
    if not len(low) or not len(tall):
        return low
    empty = plan[cKDTree(tall[:, :2]).query(plan[:, :2])[0] > 0.6, :2]
    tree = cKDTree(plan[:, :2])
    own = tree.query(low[:, :2])[0] < SAME_M
    own |= [bool((np.abs(plan[near, 2] - h) < SAME_H).any()) for near, h in zip(tree.query_ball_point(low[:, :2], FAR_SHIFT_M), low[:, 3])]
    return low[~own & ((cKDTree(empty).query(low[:, :2])[0] if len(empty) else np.full(len(low), np.inf)) > SHIFT_M)]


def drawn_paving() -> np.ndarray:
    """(n, 3, 3): the triangles of every street, sidewalk and freeway surface that faces up."""
    files = [*(SF / "ground_red").glob("near_*.glb"), SF / "above_ground.glb", *(SF / "open_air").glob("freeway_red*.glb"),
             SF / "open_air/freeway_west_oakland.glb", *(SF / "open_air").glob("station_*.glb")]
    out = []
    for path in sorted(p for p in files if ".web" not in p.name):
        gltf, blob = read_glb(path)
        for node in gltf["nodes"]:
            for part in gltf["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ():
                if "material" not in part or not HARD.search(gltf["materials"][part["material"]]["name"]):
                    continue
                turn = node_matrix(node)
                points = accessor(gltf, blob, part["attributes"]["POSITION"]) @ turn[:3, :3].T + turn[:3, 3]
                tris = points[accessor(gltf, blob, part["indices"]).reshape(-1, 3)][:, :, [0, 2, 1]] * (1, -1, 1)
                across = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
                out.append(tris[np.abs(across[:, 2]) > 0.3 * np.linalg.norm(across, axis=1)])
    return np.concatenate(out)


def on_paving(bushes: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """Which bushes reach over the triangles (n, 3, 2 or 3); with heights, only those at the bush's foot."""
    tree = shapely.STRtree(shapely.points(bushes[:, :2]))
    lo, hi = bushes[:, :2].min(0) - 5, bushes[:, :2].max(0) + 5
    tris = tris[((tris[..., :2].max(1) > lo) & (tris[..., :2].min(1) < hi)).all(1)]
    flat = shapely.polygons(tris[..., :2])
    tri, bush = tree.query(flat, predicate="dwithin", distance=OVER * BUSH_H[1])
    hit = shapely.distance(flat[tri], shapely.points(bushes[bush, :2])) < OVER * bushes[bush, 3]
    if tris.shape[2] == 3:
        up = tris[tri, :, 2].mean(1) - bushes[bush, 2]
        hit &= (up > LEVEL_M[0]) & (up < LEVEL_M[1])
    out = np.zeros(len(bushes), bool)
    out[bush[hit]] = True
    return out


def turned(points: np.ndarray, q: np.ndarray) -> np.ndarray:
    """Points turned by a quaternion (x, y, z, w)."""
    return points + 2 * np.cross(q[:3], np.cross(q[:3], points) + q[3] * points)


def cover_on_paving(path: Path, tris: np.ndarray) -> list[tuple[float, float]]:
    """(x, y) of every patch of low growth with a leaf over the triangles (n, 3, 2)."""
    gltf, blob = read_glb(path)
    tree, out = shapely.STRtree(shapely.polygons(tris)), []
    for node in gltf["nodes"]:
        mesh = gltf["meshes"][node["mesh"]] if "mesh" in node else {"name": ""}
        if not mesh["name"].startswith("tree_groundcover"):
            continue
        leaves = np.unique(np.concatenate([accessor(gltf, blob, p["attributes"]["POSITION"]) for p in mesh["primitives"]]), axis=0).astype(float)
        copies = node["extensions"]["EXT_mesh_gpu_instancing"]["attributes"]
        for at, turn, size in zip(*(accessor(gltf, blob, copies[k]).astype(float) for k in ("TRANSLATION", "ROTATION", "SCALE"))):
            leaf = turned(leaves * size, turn) + at
            if len(tree.query(shapely.points(leaf[:, 0], -leaf[:, 2]), predicate="intersects")[0]):
                out.append((at[0], -at[2]))
    return out


def main(folder: Path, hard: Path, growth: Path) -> None:
    plan, found, mapped = surveyed(), [], np.load(hard)["tris"].astype(float)
    for path in sorted(p for p in folder.glob("*_s*.glb") if ".web" not in p.name and not p.name.startswith(("fence_", "rail_"))):
        t = trees(path)
        found.append((path.name, planted(set_under(t), t, plan)))
    bushes, name = np.concatenate([b for _, b in found]), np.concatenate([[n] * len(b) for n, b in found])
    bad = on_paving(bushes, drawn_paving()) | on_paving(bushes, mapped)
    print(f"{len(bushes)} bushes looked at")
    for n, b in zip(name[bad], bushes[bad]):
        print(f"{n} ({b[0]:.1f}, {b[1]:.1f}) {b[3]:.1f} m high, FAULT")
    for x, y in cover_on_paving(growth, mapped):
        print(f"{growth.name} ({x:.1f}, {y:.1f}) low growth, FAULT")


def check() -> None:
    oak = lambda x, h: (x, 0.0, 5.0, h, 1.0)  # noqa: E731
    stand = np.array([oak(0, 9.0), oak(0.4 + 0.8 * 2, 2.0), oak(6, 2.0)])
    assert set_under(stand)[:, 0].tolist() == [2.0], "the one beside the trunk, not the one on its own"
    assert planted(stand[1:], stand, np.array([[0.0, 0.0, 9.0], [6.0, 0.0, 4.0]]))[:, 0].tolist() == [2.0], "the surveyed one is let be"
    road = np.array([[[2.5, -9.0, 5.0], [9.0, -9.0, 5.0], [2.5, 9.0, 5.0]]])
    assert on_paving(stand, road).tolist() == [False, True, True], "one whose leaves reach over the kerb counts too"
    assert not on_paving(stand, road + (0, 0, 8)).any(), "a bridge overhead does not"
    assert np.allclose(turned(np.array([[1.0, 0.0, 0.0]]), np.array([0.0, 0.5 ** 0.5, 0.0, 0.5 ** 0.5])), [[0.0, 0.0, -1.0]]), "a quarter turn about the upright"
    print("bushes_off_paving: check passed")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--test"]
    if "--test" in sys.argv:
        check()
    else:
        main(Path(args[0]) if args else SF / "open_air", Path(args[1]) if len(args) > 1 else ROOT / "data/open_air/hard_ground.npz", Path(args[2]) if len(args) > 2 else SF / "above_ground.glb")
