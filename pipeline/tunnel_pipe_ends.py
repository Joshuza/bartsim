"""Steel boxes over the ends of pipes and handrails that stop in the air, as rows of the seam list.

    python3 pipeline/tunnel_pipe_ends.py        # counts them, about a minute; pipeline/tunnel_seams.py puts them in the list

The tunnels' pipes stop where a tunnel's shape changes: at a hall without a middle wall, a station or a mouth. A real one ends in a
box on the wall. Every end the driver can see gets one, and ends that lie close together share it.
"""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

import place_mileposts as posts
from glb_file import accessor, node_matrix, read_glb

PIPES, NOT_WALL = "tunnel_services", ("services", "decal", "lamp")
LONG_M = 1.5  # shorter pieces are clips and brackets
NEAR_TRACK_M = 3.6  # what lies further off belongs to the other track
CLOSED_M = 0.2  # a plate, a wall or the next pipe this near closes the end
LOOK_BACK_M, EYE_UP_M = (6, 12), 2.2
TOGETHER_M = 0.25  # ends closer than this share a box
BACK_M, BACK_ONE_M, PAST_M, ROOM_M, INTO_WALL_M = 0.2, 0.05, 0.035, 0.02, 0.01
WALL_WITHIN_M = 0.6
WORKERS = 4
UP = np.array([0.0, 0.0, 1.0])


def triangles(path, wanted) -> list[np.ndarray]:
    """The corners of each mesh's triangles, (n, 3, 3) in metres east, north and up, for the materials wanted."""
    gltf, data = read_glb(path)
    out = []

    def walk(index: int, matrix: np.ndarray) -> None:
        node = gltf["nodes"][index]
        matrix = matrix @ node_matrix(node)
        for part in gltf["meshes"][node["mesh"]]["primitives"] if "mesh" in node else []:
            if wanted(gltf["materials"][part["material"]]["name"]):
                p = accessor(gltf, data, part["attributes"]["POSITION"]).astype(float) @ matrix[:3, :3].T + matrix[:3, 3]
                out.append(np.c_[p[:, 0], -p[:, 2], p[:, 1]][accessor(gltf, data, part["indices"]).ravel().astype(int)].reshape(-1, 3, 3))
        for child in node.get("children", []):
            walk(child, matrix)

    for root in gltf["scenes"][0]["nodes"]:
        walk(root, np.eye(4))
    return out


def gather(paths, wanted) -> np.ndarray:
    return np.concatenate([np.zeros((0, 3, 3))] + [t for p in paths for t in triangles(p, wanted)])


def pipes(path) -> list[np.ndarray]:
    """The points of each pipe and rail on its own."""
    out = []
    for tri in triangles(path, lambda name: name == PIPES):
        points = tri.reshape(-1, 3)
        _, which = np.unique(np.round(points / 0.002).astype(np.int64), axis=0, return_inverse=True)
        t = which.ravel().reshape(-1, 3)
        links = coo_matrix((np.ones(len(t) * 2), (np.r_[t[:, 0], t[:, 1]], np.r_[t[:, 1], t[:, 2]])), shape=(t.max() + 1,) * 2)
        label = connected_components(links, directed=False)[1][which.ravel()]
        order = np.argsort(label, kind="stable")
        out += [points[k] for k in np.split(order, np.flatnonzero(np.diff(label[order])) + 1)]
    return [p for p in out if np.ptp(p[:, :2], axis=0).max() > LONG_M]


def reach(tri: np.ndarray, start: np.ndarray, way: np.ndarray) -> float:
    """How far a line goes before it meets a triangle."""
    e1, e2, back = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0], start - tri[:, 0]
    p = np.cross(way, e2)
    det = (e1 * p).sum(1)
    with np.errstate(all="ignore"):
        u, q = (back * p).sum(1) / det, np.cross(back, e1)
        v, far = (q @ way) / det, (e2 * q).sum(1) / det
        far = far[(np.abs(det) > 1e-12) & (u >= 0) & (v >= 0) & (u + v <= 1) & (far > 1e-3)]
    return float(far.min()) if len(far) else np.inf


def about(tri: np.ndarray, middle: np.ndarray, metres: float) -> np.ndarray:
    return tri[(np.abs(tri.mean(1) - middle) < metres).all(1)]


def free_ends(job: tuple) -> list[dict]:
    """The ends in one tunnel that nothing closes and the driver can see."""
    path, s0, s1, near = job
    runs, out = pipes(path), []
    if not runs:
        return out
    solid, others = gather(near, lambda name: True), gather(near, lambda name: "services" in name)
    for track in posts.tracks():
        line = track.line
        here = (line.main > s0 - 60) & (line.main < s1 + 60)
        if here.sum() < 3:
            continue
        xyz, own = line.xyz[here], line.s[here]
        ahead = np.gradient(xyz[:, :2], axis=0)
        ahead /= np.linalg.norm(ahead, axis=1)[:, None]
        tree = cKDTree(xyz[:, :2])
        for run in runs:
            _, k = tree.query(run[:, :2])
            off = run[:, :2] - xyz[k, :2]
            s, left, up = own[k] + (off * ahead[k]).sum(1), off[:, 1] * ahead[k, 0] - off[:, 0] * ahead[k, 1], run[:, 2] - xyz[k, 2]
            if np.abs(left).min() > NEAR_TRACK_M or up.min() < -1.5:
                continue
            for sign, end in ((1, s.max()), (-1, s.min())):
                ring = run[np.abs(s - end) < 0.03]
                at, way = ring.mean(0), np.r_[ahead[k[np.abs(s - end) < 0.03][0]], 0] * sign
                radius = np.linalg.norm(ring - at, axis=1).max()
                if abs(left[np.abs(s - end) < 0.03].mean()) > NEAR_TRACK_M or not own[0] + 30 <= end <= own[-1] - 30:
                    continue
                if reach(about(solid, at, 16), at - way * 0.02, way) < CLOSED_M + 0.02:
                    continue
                if reach(about(others, at, 16), at + way * 0.1 + UP * 3 * radius, -UP) < 2.5 * radius:
                    continue  # the next pipe goes on here
                for back in LOOK_BACK_M:
                    eye = line.pos(end + sign * back) + UP * EYE_UP_M
                    sight = at + way * 0.03 - eye
                    if reach(about(solid, (eye + at) / 2, 20), eye, sight / np.linalg.norm(sight)) >= np.linalg.norm(sight) - 0.02:
                        out.append({"track": track.key, "own": float(end), "sign": sign, "at": at, "radius": radius})
                        break
    return out


def together(ends: list[dict]) -> list[list[dict]]:
    left, groups = list(ends), []
    while left:
        group, grown = [left.pop()], True
        while grown:
            grown = [e for e in left if any(np.linalg.norm(e["at"] - g["at"]) < TOGETHER_M + e["radius"] + g["radius"] for g in group)]
            group += grown
            left = [e for e in left if not any(e is g for g in grown)]
        groups.append(group)
    return groups


def box(group: list[dict], walls: np.ndarray, line) -> list | None:
    """One box as strips of point pairs: over the pipes, a little past their ends and into the nearest wall or roof."""
    way = np.r_[line.ahead(float(np.mean([e["own"] for e in group])))[:2], 0]
    way *= group[0]["sign"] / np.linalg.norm(way)
    level, start = np.array([-way[1], way[0], 0]), group[0]["at"]
    middle = np.mean([e["at"] for e in group], axis=0) - way * 0.1
    out = min((level * np.cos(a) + UP * np.sin(a) for a in np.radians(np.arange(0, 181, 7.5))), key=lambda v: reach(walls, middle, v))
    across = np.cross(way, out)
    x, l, u = np.array([[(e["at"] - start) @ v for v in (way, out, across)] for e in group]).T
    radius = np.array([e["radius"] for e in group])
    x0, x1, front = x.min() - (BACK_M if len(group) > 1 else BACK_ONE_M), x.max() + PAST_M, (l - radius).min() - ROOM_M * 0.75
    low, high = (u - radius).min() - ROOM_M, (u + radius).max() + ROOM_M
    deep = [np.median([reach(walls, start + way * k + out * front + across * v, out) for k in np.linspace(x0 + 0.02, x.min() - 0.005, 3)])
            for v in (low, (low + high) / 2, high)]
    if max(deep) > WALL_WITHIN_M:
        return None

    def at(k: float, m: float, v: float) -> list[float]:
        return [round(float(c), 4) for c in start + way * k + out * m + across * v]

    wall_low, wall_high = front + deep[0] + INTO_WALL_M, front + deep[2] + INTO_WALL_M
    cover = [[at(x0, *q), at(x1, *q)] for q in ((wall_low, low), (front, low), (front, high), (wall_high, high))]
    return [cover] + [[[at(k, front, low), at(k, wall_low, low)], [at(k, front, high), at(k, wall_high, high)]] for k in (x0, x1)]


def boxes(job: tuple) -> list[list | None]:
    track, ends, near = job
    line = next(t.line for t in posts.tracks() if t.key == track)
    walls = about(gather(near, lambda name: not any(word in name for word in NOT_WALL)), np.mean([e["at"] for e in ends], axis=0), 14)
    return [box(group, walls, line) for group in together(ends)]


def rows() -> list[dict]:
    """One row for each place, with s along the main track."""
    models = [m for m in posts.Walls(None, skip="mileposts|operator_signs|blue_lights|seams").models if m[2].is_file()]
    lines = {t.key: t.line for t in posts.tracks()}
    out, missing, seen = [], 0, []
    with ProcessPoolExecutor(WORKERS) as pool:
        tunnels = [(p, a, b, [q for c, d, q in models if c < b + 15 and d > a - 15]) for a, b, p in models if p.parent.name == "tunnels"]
        places: dict[tuple, list[dict]] = {}
        for end in (e for found in pool.map(free_ends, tunnels) for e in found):
            places.setdefault((end["track"], end["sign"], round(end["own"] / 3)), []).append(end)
        s_of = {key: float(np.interp(ends[0]["own"], lines[key[0]].s, lines[key[0]].main)) for key, ends in places.items()}
        jobs = [(key[0], ends, [p for a, b, p in models if a - 3 <= s_of[key] <= b + 3]) for key, ends in places.items()]
        for key, made in zip(places, pool.map(boxes, jobs)):
            strips = []
            for one in made:
                missing += one is None
                middle = np.mean([p for strip in one or [] for pair in strip for p in pair], axis=0)
                if one and all(np.linalg.norm(middle - other) > 0.15 for other in seen):  # an end seen from both tracks gets one box
                    seen.append(middle)
                    strips += one
            if strips:
                out.append({"track": key[0], "s": round(s_of[key], 2), "end": True, "strips": strips})
    print(sum(map(len, places.values())), "free ends,", len(seen), "boxes at", len(out), "places,", missing, "without a wall near")
    return out


if __name__ == "__main__":
    rows()
