"""Close the slits between the pieces of a tunnel's lining, where daylight showed as a bright line on the wall.

  tools/lidar/.venv/bin/python blender/close_wall_joints.py PLACES [--from FOLDER] [--out FOLDER]     seconds, without Blender

Where two pieces meet, the wall steps by a few centimetres, or the web copies' rounding leaves a crack of a few millimetres.
Each open edge there gets a narrow lip in the wall's own material and picture. It carries on past the edge and leans back
behind the wall at 45 degrees, then comes forward again to just behind the next piece. The two are hidden everywhere but in the
slit, and nothing comes nearer to a train. Where the lining ends at an upright plate, a strip
stands behind both. The ribbed bores of steel get none. (The web copy cuts off wall that lies in wall, so only one piece's lips stay at the slit.)
PLACES lists the joints: [{"files": [tunnel, ...], "at": [x, y, z], "ahead": [x, y, z]}, ...] as the glb has them,
data/tunnel_kit/wall_joints.json. The whole ring of the lining gets lips there, on both pieces.
Run this after a tunnel is built anew, then make its web copy. It can be run again: a joint that has its
lips stays as it is, and one that is new in the list gets them.
"""
import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from clear_passage_doors import SF, Tunnel

LINING = re.compile(r"tunnel_(berkeley|box|concrete|peninsula|steel_v|portal|headwall|seam)")
LIP_M = 0.06  # how far a lip goes on past the edge, and as far back behind the wall
NEAR_M, ROUND_M = 0.35, 7.0  # open edges this near the joint along the track, and this near the track, belong to it
BEHIND_M = 0.004  # how far behind the next piece a lip ends, for the web copies' rounding
MARK = "lips"  # a part's extras tell how many triangles of lips it has


def append(tunnel: Tunnel, part: dict, name: str | None, values: np.ndarray) -> None:
    """Give a part a longer list of its own: name is an attribute, or None for its triangles."""
    owner = part["attributes"] if name else part
    key = name or "indices"
    accessor = {k: v for k, v in tunnel.gltf["accessors"][owner[key]].items() if k != "byteOffset"}
    view = tunnel.gltf["bufferViews"][accessor["bufferView"]]
    tunnel.blob += bytes(-len(tunnel.blob) % 4)
    raw = values.tobytes()
    tunnel.gltf["bufferViews"].append({k: v for k, v in view.items() if k != "byteStride"} | {"byteOffset": len(tunnel.blob), "byteLength": len(raw)})
    tunnel.blob += raw
    accessor |= {"bufferView": len(tunnel.gltf["bufferViews"]) - 1, "count": len(values) if name else values.size}
    if name == "POSITION":
        accessor |= {"min": values.min(0).tolist(), "max": values.max(0).tolist()}
    owner[key] = len(tunnel.gltf["accessors"])
    tunnel.gltf["accessors"].append(accessor)


def open_edges(parts: list[tuple]) -> dict:
    """{part number: [(corner a, corner b, the third corner)]} of the edges with a triangle on one side only."""
    count, where = Counter(), []
    for number, (part, points, tri) in enumerate(parts):
        wall = len(tri) - part.get("extras", {}).get(MARK, 0)  # the lips stand last, and get none of their own
        keys = [tuple(q) for q in np.round(points * 2000).astype(int)]
        for place, t in enumerate(tri.tolist()):
            for k in range(3):
                a, b, c = t[k], t[(k + 1) % 3], t[(k + 2) % 3]
                if keys[a] != keys[b]:
                    edge = frozenset((keys[a], keys[b]))
                    count[edge] += 1
                    if place < wall:
                        where.append((edge, number, a, b, c))
    out = defaultdict(list)
    for edge, number, a, b, c in where:
        if count[edge] == 1:
            out[number].append((a, b, c))
    return out


def lean(points: np.ndarray, a: int, b: int, c: int) -> tuple[np.ndarray, np.ndarray]:
    """On past the edge in the wall's plane, and the way the wall faces."""
    along = points[b] - points[a]
    facing = np.cross(along, points[c] - points[a])
    facing /= np.linalg.norm(facing)
    return np.cross(along, facing) / np.linalg.norm(along), facing


def next_wall(walls: np.ndarray, at: np.ndarray, facing: np.ndarray) -> float | None:
    """How far behind this point the next piece's wall stands (0 when it is in front), or None with no wall within LIP_M."""
    e1, e2 = walls[:, 1] - walls[:, 0], walls[:, 2] - walls[:, 0]
    p, rel = np.cross(-facing, e2), at + LIP_M * facing - walls[:, 0]
    with np.errstate(all="ignore"):
        det = (e1 * p).sum(1)
        u, q = (rel * p).sum(1) / det, np.cross(rel, e1)
        v, far = q @ -facing / det, (e2 * q).sum(1) / det - LIP_M
    hit = (np.abs(det) > 1e-12) & (u >= -1e-3) & (v >= -1e-3) & (u + v <= 1.001) & (np.abs(far) < LIP_M)
    return max(0.0, float(far[hit].min())) if hit.any() else None


def lips(points: np.ndarray, edges: list[tuple], corners: dict, walls: np.ndarray) -> tuple[list, list]:
    """Where the new points go, as (old point, place), and the new triangles, counted from 0."""
    new, tri = [], []
    for a, b, c in edges:
        first, middle = len(new), (points[a] + points[b]) / 2
        past, facing = lean(points, a, b, c)
        near = [points[q] * 0.9 + middle * 0.1 for q in (a, b)]
        behind = [next_wall(walls, p + 2 * LIP_M * past, facing) for p in near]
        plate = [next_wall(walls, p - 1.1 * LIP_M * facing, past) for p in near]
        folds = None not in behind and max(behind) < LIP_M - BEHIND_M
        if behind == [None, None] and None in plate:
            continue  # the end of the tunnel: a lip would stand out into the open
        for q, deep, stands in zip((a, b), behind, plate):
            same = [(p, f) for p, f in corners[tuple(np.round(points[q] * 2000).astype(int))] if p @ past > 0.5]  # not a plate's edge
            on, facings = np.mean([p for p, _ in same], 0), []
            for _, f in same:
                if not any(f @ g > 0.98 for g in facings):
                    facings.append(f)
            back = np.sum(facings, 0)
            back = back / (back @ facings[0]) if back @ facings[0] > 0.2 else facings[0]
            if behind == [None, None]:  # an upright plate: from its back to the back of our own wall
                ring = [0 * on, -(stands + BEHIND_M) * on - LIP_M * back, -2 * LIP_M * on - BEHIND_M * back]
            else:
                ring = [0 * on, LIP_M * (on - back)] + ([2 * LIP_M * on - (deep + BEHIND_M) * back] if folds else [])
            new += [(q, points[q] + move) for move in ring]
        wide = len(ring)
        for k in range(wide - 1):
            tri += [(first + k, first + k + 1, first + wide + k + 1), (first + k, first + wide + k + 1, first + wide + k)]
        if behind == [None, None]:
            tri[-4:] = [t[::-1] for t in tri[-4:]]  # it faces the slit
    return new, tri


def walls_near(tunnels: list[Tunnel], places: list[dict]) -> np.ndarray:
    """The lining's triangles round these joints, in the world."""
    out = []
    for tunnel in tunnels:
        for node in tunnel.gltf["nodes"]:
            for p in tunnel.gltf["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ():
                if LINING.match(tunnel.gltf["materials"][p["material"]]["name"]):
                    at = tunnel.numbers(p["attributes"]["POSITION"], 3).astype(float) + node.get("translation", (0, 0, 0))
                    tri = at[tunnel.numbers(p["indices"], 3)]
                    near = [((tri.min(1) < np.array(q["at"]) + ROUND_M) & (tri.max(1) > np.array(q["at"]) - ROUND_M)).all(1) for q in places]
                    out.append(tri[np.any(near, 0)])
    return np.concatenate(out)


def close(tunnel: Tunnel, places: list[dict], walls: np.ndarray) -> int:
    """Adds the lips to one tunnel; how many edges got one."""
    done = 0
    middles, aheads = (np.array([p[key] for p in places]) for key in ("at", "ahead"))
    for node in tunnel.gltf["nodes"]:
        if "mesh" not in node:
            continue
        parts = []
        for p in tunnel.gltf["meshes"][node["mesh"]]["primitives"]:
            if LINING.match(tunnel.gltf["materials"][p["material"]]["name"]):
                parts.append((p, tunnel.numbers(p["attributes"]["POSITION"], 3).astype(float), tunnel.numbers(p["indices"], 3)))
        chosen, corners = defaultdict(list), defaultdict(list)
        for number, edges in open_edges(parts).items():
            if "steel" in tunnel.gltf["materials"][parts[number][0]["material"]]["name"]:
                continue  # on the ribs of a steel bore the lips would stand out as splinters
            points = parts[number][1]
            for a, b, c in edges:
                ends = points[[a, b]] + node.get("translation", (0, 0, 0))
                off = ends - middles[:, None]
                if ((np.abs((off * aheads[:, None]).sum(2)) < NEAR_M).all(1) & (np.linalg.norm(off.mean(1), axis=1) < ROUND_M)).any():
                    past, facing = lean(points, a, b, c)
                    chosen[number].append((a, b, c))
                    for corner in (a, b):
                        corners[tuple(np.round(points[corner] * 2000).astype(int))].append((past, facing))
        for number, edges in chosen.items():
            part, points, old = parts[number]
            new, tri = lips(points, edges, corners, walls - node.get("translation", (0, 0, 0)))
            if not tri:
                continue
            for name in list(part["attributes"]):
                values = tunnel.numbers(part["attributes"][name], {"VEC2": 2, "VEC3": 3, "VEC4": 4}[tunnel.gltf["accessors"][part["attributes"][name]]["type"]])
                more = np.array([at for _, at in new]) if name == "POSITION" else values[[q for q, _ in new]]
                append(tunnel, part, name, np.concatenate([values, more.astype(values.dtype)]))
            append(tunnel, part, None, np.concatenate([old, (np.array(tri) + len(points)).astype(old.dtype)]))
            assert len(points) + len(new) < 65536 or old.dtype.itemsize == 4
            extras = part.get("extras", {})
            part["extras"] = extras | {MARK: extras.get(MARK, 0) + len(tri)}
            done += len({q for triangle in tri for q in triangle}) // 4
    return done


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("places", type=Path, nargs="?", default=SF.parent.parent / "data" / "tunnel_kit" / "wall_joints.json")
    ask.add_argument("--from", dest="source", type=Path, default=SF / "tunnels")
    ask.add_argument("--out", type=Path)
    args = ask.parse_args()
    places = json.loads(args.places.read_text())
    tunnels = {name: Tunnel(args.source / name) for name in sorted({f for p in places for f in p["files"]})}
    near = {name: [p for p in places if name in p["files"]] for name in tunnels}
    plates = Tunnel(SF / "tunnels" / "tunnel_seams.glb")  # stands at some joints, and is not changed
    walls = {name: walls_near([plates, *(tunnels[n] for n in {f for p in near[name] for f in p["files"]})], near[name]) for name in tunnels}
    for name, tunnel in tunnels.items():
        count = close(tunnel, near[name], walls[name])
        if count:
            tunnel.write((args.out or args.source) / name)
        print(f"{name}: {count} open edges closed")


if __name__ == "__main__":
    main()
