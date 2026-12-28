"""Give the tunnels' white wall lamps their real shape: a glowing lens as wide as the fitting, round at both ends.

  tools/lidar/.venv/bin/python blender/round_wall_lamps.py [--from FOLDER] [--out FOLDER] [FILE ...]     seconds, without Blender

The tunnel builders draw each lamp as two plain boxes, which is all that the bake of its light needs. In the film the fitting is a
long white strip with round ends, lit over its whole width, with a thin dark edge against the wall (frames at 34:50 and 36:40).
Run this last on a tunnel that is built anew, after blender/clear_passage_doors.py, then make its web copy. The new shape stays
inside the old boxes, so no lamp comes nearer to a train. A lamp that was put out over a cross passage door stays out. On a file
it has been through already it changes nothing.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from clear_passage_doors import SF, Tunnel

BOX_POINTS = 24
END_SIDES = 5  # flat pieces round each end
EDGE_M = 0.012  # the dark edge seen round the lens; nearer than about 9 mm the two would flicker (check_flicker.py)
PLATE_M = 0.055  # how far the dark plate stands out from the wall, of the 0.10 m of the whole fitting: clear of the dirt drawn 2 cm before the wall
SHOULDER_M, SHOULDER_IN_M = 0.022, 0.030  # the lens rounds off this far before its front, and by this much
CORNER_M = 0.06  # from the round end of a plate to the corner of its old box
PAIR_M = 0.12  # between the middles of a lamp's two boxes


def outline(half_long: float, half_wide: float) -> np.ndarray:
    """The points round a strip with round ends, in order."""
    turn = np.linspace(-np.pi / 2, np.pi / 2, END_SIDES + 1)
    end = np.stack([half_long - half_wide + half_wide * np.cos(turn), half_wide * np.sin(turn)], 1)
    return np.concatenate([end, -end])


def solid(rings: list[tuple[np.ndarray, float]]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Points (along, across, out), normals and triangles of a body through these outlines, closed at the last one."""
    n, points, normals, tri = len(rings[0][0]), [], [], []
    for (low, low_out), (high, high_out) in zip(rings, rings[1:]):
        around = np.roll(low, -1, 0) - np.roll(low, 1, 0)
        side = np.stack([around[:, 1], -around[:, 0]], 1) / np.linalg.norm(around, axis=1)[:, None]
        lean = np.linalg.norm(high - low, axis=1).mean() / max(high_out - low_out, 1e-6)
        first = sum(map(len, points))
        for ring, out in ((low, low_out), (high, high_out)):
            points.append(np.c_[ring, np.full(n, out)])
            normals.append(np.c_[side, np.full(n, lean)] / np.hypot(1, lean))
        for k in range(n):
            a, b = first + k, first + (k + 1) % n
            tri += [(a, b, b + n), (a, b + n, a + n)]
    first = sum(map(len, points))
    points.append(np.c_[rings[-1][0], np.full(n, rings[-1][1])])
    normals.append(np.tile((0.0, 0.0, 1.0), (n, 1)))
    tri += [(first, first + k, first + k + 1) for k in range(1, n - 1)]
    return np.concatenate(points), np.concatenate(normals), np.array(tri)


def lens(half_long: float, half_wide: float, back: float, front: float) -> tuple:
    """`back` and `front`: how far out from the fitting's back these are."""
    wide = outline(half_long - EDGE_M, half_wide - EDGE_M)
    narrow = outline(half_long - EDGE_M - SHOULDER_IN_M, half_wide - EDGE_M - SHOULDER_IN_M)
    return solid([(wide, back + PLATE_M - 0.012), (wide, front - SHOULDER_M), (narrow, front)])


def plate(half_long: float, half_wide: float, back: float) -> tuple:
    return solid([(outline(half_long, half_wide), 0.0), (outline(half_long, half_wide), back + PLATE_M)])


def box_frame(points: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The middle of a box, its half sizes and its axes, longest first."""
    corners = np.unique(points.round(5), axis=0)
    away = corners - corners[0]
    edges = away[np.argsort(np.linalg.norm(away, axis=1))][1:]
    axes = [edges[0]]
    for e in edges[1:]:
        if len(axes) < 3 and all(abs(e @ a) < 0.05 * np.linalg.norm(e) * np.linalg.norm(a) for a in axes):
            axes.append(e)
    axes = np.array(sorted(axes, key=np.linalg.norm, reverse=True))
    size = np.linalg.norm(axes, axis=1)
    return (points.min(0) + points.max(0)) / 2, size / 2, axes / size[:, None]


def add(tunnel: Tunnel, values: np.ndarray, kind: int, wide: str) -> int:
    tunnel.blob += bytes(-len(tunnel.blob) % 4)
    tunnel.gltf["bufferViews"].append({"buffer": 0, "byteOffset": len(tunnel.blob), "byteLength": values.nbytes})
    tunnel.blob += values.tobytes()
    made = {"bufferView": len(tunnel.gltf["bufferViews"]) - 1, "componentType": kind, "count": len(values), "type": wide}
    if wide == "VEC3":
        made |= {"min": values.min(0).tolist(), "max": values.max(0).tolist()}
    tunnel.gltf["accessors"].append(made)
    return len(tunnel.gltf["accessors"]) - 1


def replace(tunnel: Tunnel, part: dict, kept: list, made: list[tuple]) -> None:
    """The part's triangles: those of `kept` (points, normals, places on the picture, triangles), then the new lamps', all alike."""
    pieces, first = [], 0
    for points, normals, places, tri, lit in kept + made:
        pieces.append((points, normals, places, (tri + first) if lit else np.zeros_like(tri)))
        first += len(points)
    points, normals, places, tri = (np.concatenate(x) for x in zip(*pieces))
    small = first < 65536
    part["attributes"] = {"POSITION": add(tunnel, points.astype("<f4"), 5126, "VEC3"), "NORMAL": add(tunnel, normals.astype("<f4"), 5126, "VEC3"),
                          "TEXCOORD_0": add(tunnel, places.astype("<f4"), 5126, "VEC2")}
    part["indices"] = add(tunnel, tri.ravel().astype("<u2" if small else "<u4"), 5123 if small else 5125, "SCALAR")
    part["extras"] = {"lampIndices": made[0][3].size}  # how many belong to one lamp: clear_passage_doors.py and the tests count with it


def boxes(tunnel: Tunnel, part: dict) -> list[tuple]:
    points, normals, places = (tunnel.numbers(part["attributes"][k], w).astype(float) for k, w in (("POSITION", 3), ("NORMAL", 3), ("TEXCOORD_0", 2)))
    tri = tunnel.numbers(part["indices"], 3).astype(int).reshape(-1, 12, 3)
    assert len(points) == BOX_POINTS * len(tri), "not plain boxes"
    out = []
    for k, t in enumerate(tri):
        mine, lit = slice(k * BOX_POINTS, (k + 1) * BOX_POINTS), bool(t.any())
        assert not lit or set(t.ravel() // BOX_POINTS) == {k}, "a box uses another's points"
        out.append((points[mine], normals[mine], places[mine], t - k * BOX_POINTS if lit else t, lit))
    return out


def keep_size(old: np.ndarray, new: list[tuple], others: np.ndarray) -> None:
    """The web copy rounds every point to a grid that spans the whole piece of tunnel. Where the end of a box was a piece's farthest
    point, the rounder lamp made the piece a little smaller, and the new grid opened hairlines between walls elsewhere in it. So
    there the nearest point of a dark plate goes to the box's old corner, and the piece keeps its exact size."""
    for axis in range(3):
        for best, far in ((np.min, np.argmin), (np.max, np.argmax)):
            corner, now = old[far(old[:, axis])], best(np.concatenate([others[:, axis], *(q[0][:, axis] for q in new if q[4])]))
            if best([corner[axis], now]) == now:
                continue
            plate_points = min((q[0] for q in new if q[4]), key=lambda points: np.linalg.norm(points - corner, axis=1).min())
            away = np.linalg.norm(plate_points - corner, axis=1)
            assert away.min() < CORNER_M, f"no lamp's corner here, the nearest is {away.min():.2f} m away"
            plate_points[away.argmin()] = corner


def reshape(tunnel: Tunnel) -> int:
    """Every lamp of the file gets the new shape. How many there were."""
    count, names = 0, [m["name"] for m in tunnel.gltf["materials"]]
    for mesh in tunnel.gltf["meshes"]:
        parts = {names[p["material"]]: p for p in mesh["primitives"] if names[p["material"]] in ("tunnel_lamp", "tunnel_housing")}
        if "tunnel_lamp" not in parts or "extras" in parts["tunnel_lamp"]:
            continue
        lamps, fittings = boxes(tunnel, parts["tunnel_lamp"]), boxes(tunnel, parts["tunnel_housing"])
        middles, used, new_lens, new_plate = np.array([(f[0].min(0) + f[0].max(0)) / 2 for f in fittings]), set(), [], []
        for lamp in lamps:
            middle, half, axes = box_frame(lamp[0])
            away = np.linalg.norm(middles - middle, axis=1)
            k = int(away.argmin())
            assert away[k] < PAIR_M and k not in used, f"a lamp without its fitting, {away[k]:.2f} m"
            used.add(k)
            at, size, turn = box_frame(fittings[k][0])
            out = turn[2] * np.sign((middle - at) @ turn[2])
            frame = np.array([turn[0], np.cross(out, turn[0]), out])
            back = at - out * size[2]
            front = (middle - back) @ out + half[2]
            for shape, into, lit in ((lens(size[0], size[1], front - 0.10, front), new_lens, lamp[4]), (plate(size[0], size[1], front - 0.10), new_plate, fittings[k][4])):
                points, normals, tri = shape
                into.append((points @ frame + back, normals @ frame, np.full((len(points), 2), 0.5), tri, lit))
            count += 1
        kept = [f for k, f in enumerate(fittings) if k not in used]  # signal boxes and the like, which stay as they are
        others = np.concatenate([tunnel.numbers(p["attributes"]["POSITION"], 3) for p in mesh["primitives"] if p not in parts.values()] + [q[0].astype("<f4") for q in new_lens + kept if q[4]])
        keep_size(np.concatenate([q[0] for q in lamps + fittings if q[4]]), new_plate, others)
        replace(tunnel, parts["tunnel_lamp"], [], new_lens)
        replace(tunnel, parts["tunnel_housing"], kept, new_plate)
    return count


def pack(tunnel: Tunnel) -> None:
    """Leaves out of the file the numbers that nothing uses any more."""
    g = tunnel.gltf
    parts = [p for m in g["meshes"] for p in m["primitives"]]
    used = sorted({i for p in parts for i in (p["indices"], *p["attributes"].values())})
    views = sorted({g["accessors"][i]["bufferView"] for i in used} | {i["bufferView"] for i in g.get("images", [])})
    new_accessor, new_view, blob = {old: k for k, old in enumerate(used)}, {old: k for k, old in enumerate(views)}, bytearray()
    kept = []
    for old in views:
        v = g["bufferViews"][old]
        blob += bytes(-len(blob) % 4)
        kept.append(v | {"byteOffset": len(blob)})
        blob += tunnel.blob[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]]
    blob += bytes(-len(blob) % 4)
    g["accessors"] = [g["accessors"][i] | {"bufferView": new_view[g["accessors"][i]["bufferView"]]} for i in used]
    g["bufferViews"], tunnel.blob = kept, blob
    for p in parts:
        p["indices"], p["attributes"] = new_accessor[p["indices"]], {k: new_accessor[i] for k, i in p["attributes"].items()}
    for image in g.get("images", []):
        image["bufferView"] = new_view[image["bufferView"]]


def check() -> None:
    for points, normals, tri in (lens(0.63, 0.09, 0.0, 0.10), plate(0.63, 0.09, 0.0)):
        assert (np.abs(points) <= np.array((0.63, 0.09, 0.10)) + 1e-9).all(), "the lamp grew"
        flat = np.cross(points[tri[:, 1]] - points[tri[:, 0]], points[tri[:, 2]] - points[tri[:, 0]])
        assert (np.linalg.norm(flat, axis=1) > 1e-7).all() and ((flat * normals[tri[:, 0]]).sum(1) > 0).all(), "a face looks into the lamp"


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("files", nargs="*", help="names of tunnels, or all that have lamps")
    ask.add_argument("--from", dest="source", type=Path, default=SF / "tunnels")
    ask.add_argument("--out", type=Path, default=None)
    args = ask.parse_args()
    check()
    out = args.out or args.source
    out.mkdir(parents=True, exist_ok=True)
    for path in [args.source / f for f in args.files] or sorted(p for p in args.source.glob("*.glb") if not p.name.endswith(".web.glb")):
        tunnel = Tunnel(path)
        if not (count := reshape(tunnel)):
            continue
        pack(tunnel)
        tunnel.write(out / path.name)
        print(f"{path.name}: {count} lamps, {path.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
