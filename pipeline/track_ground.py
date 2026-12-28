"""Lets the ground down beside two side tracks it still buried.

drawn_bed_ground.py lowers the near ground's 10 m cells under every track, but just outside a tunnel's mouth the later steps
lay the ground anew from the hillside, and it came through the ties: up to 1.4 m over the outermost track north of the Colma
box, whose rails and contact rail seemed to stop in the grass. Here the triangles beside those stretches are cut small and
lowered to UNDER_M under the rails, and back up to the hillside at a slope of SLOPE.

Run:  tools/lidar/.venv/bin/python pipeline/track_ground.py          the last step of pipeline/ground_chain.sh: the tiles' _mouth.npz
      ... pipeline/track_ground.py --models OUTDIR                   the built models too, as changed copies in OUTDIR
      ... pipeline/track_ground.py --test
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

import check_rails
from lay_contact_rail import Line

ROOT = Path(__file__).resolve().parent.parent
GROUND, MODELS = ROOT / "data" / "red_line" / "ground", ROOT / "assets" / "sf" / "ground_red"
PLACES = {"35": (0.6, 90.0), "11": (268.0, 300.0)}  # track: from, to, in its own s
TILES = ("near_s-5000", "near_s-4500", "near_s25500")
UNDER_M, HALF_M, SLOPE = 0.55, 2.3, 1.0  # the ballast's shoulder is 0.42 under the rails and 1.75 m out
EDGE_M = 1.35  # the cut triangles' longest edge
MOST_CUTS = 6
CUT_FROM_M = 0.01


def height(lines: dict[str, Line], points: np.ndarray) -> np.ndarray:
    """The most the ground may stand at each point."""
    most = np.full(len(points), np.inf)
    for name, (a, b) in PLACES.items():
        s, left, up = lines[name].measure(points).T
        there = (s >= a) & (s <= b) & (np.abs(left) < 30) & (np.abs(up) < 12)
        out = np.maximum(np.abs(left) - HALF_M, 0)
        most[there] = np.minimum(most, points[:, 2] - up - UNDER_M + SLOPE * out)[there]
    return most


def cut(points: np.ndarray, order: np.ndarray, lines: dict[str, Line]) -> tuple[dict[int, np.ndarray], bool]:
    """{triangle: (n, 3, 3) shares of its corners} for each triangle that has to come down somewhere, cut small."""
    out = {}
    corners = points[order]
    size = np.linalg.norm(corners.max(1) - corners.min(1), axis=1)
    near = np.zeros(len(order), bool)
    for name, (a, b) in PLACES.items():
        way = lines[name].at[(lines[name].s > a - 5) & (lines[name].s < b + 5), :2]
        for c in range(0, len(order), 5000):
            d = np.linalg.norm(corners[c:c + 5000].mean(1)[:, None, :2] - way[None], axis=2).min(1)
            near[c:c + 5000] |= d < size[c:c + 5000] + 8
    for t in np.flatnonzero(near):
        shares = np.eye(3)[None]
        for _ in range(MOST_CUTS):
            at = shares @ corners[t]
            if np.linalg.norm(at - np.roll(at, 1, axis=1), axis=2).max() < EDGE_M:
                break
            a, b, c = shares[:, 0], shares[:, 1], shares[:, 2]
            ab, bc, ca = (a + b) / 2, (b + c) / 2, (c + a) / 2
            shares = np.concatenate([np.stack(f, axis=1) for f in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))])
        at = (shares @ corners[t]).reshape(-1, 3)
        if (at[:, 2] > height(lines, at) + CUT_FROM_M).any():
            out[int(t)] = shares
    return out


def tile_data(path: Path, lines: dict[str, Line]) -> str:
    """The welded-in pieces round the mouths, and the tile's own squares (NAME.npz) that go into them where one is cut."""
    data, own = dict(np.load(path)), np.load(path.with_name(path.name.replace("_mouth", "")))
    points, order = data["ground_v"].astype(float), data["ground_t"].astype(int)
    left = np.setdiff1d(np.arange(len(own["faces"])), data["gone"])
    squares = own["faces"][left].astype(int)
    halves = np.stack([squares[:, [0, 1, 2]], squares[:, [0, 2, 3]]], axis=1).reshape(-1, 3)
    taken = np.unique([t // 2 for t in cut(own["verts"].astype(float), halves, lines)]).astype(int)
    if len(taken):
        order = np.concatenate([order, halves.reshape(-1, 2, 3)[taken].reshape(-1, 3) + len(points)])
        points = np.concatenate([points, own["verts"]])
        data["gone"] = np.concatenate([data["gone"], left[taken]]).astype(data["gone"].dtype)
    pieces = cut(points, order, lines)
    if not pieces:
        return f"{path.name}: nothing to lower"
    made = np.concatenate([(w @ points[order[t]]).reshape(-1, 3) for t, w in pieces.items()])
    low = np.minimum(made[:, 2], height(lines, made))
    fall, made[:, 2] = made[:, 2] - low, low
    order = np.concatenate([np.delete(order, list(pieces), axis=0), np.arange(len(made)).reshape(-1, 3) + len(points)])
    points = np.concatenate([points, made])
    used, order = np.unique(order, return_inverse=True)
    data["ground_t"], data["ground_v"] = order.reshape(-1, 3).astype(data["ground_t"].dtype), points[used].astype(data["ground_v"].dtype)
    np.savez_compressed(path, **data)
    return f"{path.name}: {len(pieces)} triangles cut, lowered by up to {fall.max():.2f} m"


def tile_model(path: Path, out: Path, lines: dict[str, Line]) -> str:
    from clear_shared_faces import Model
    model = Model(path)
    names = [m["name"] for m in model.doc["materials"]]
    first, left, parts = 0, {}, []
    for part in model.parts():
        order = model.values(part["indices"]).reshape(-1, 3).astype(int)
        if names[part["material"]].startswith("red_ground_near"):
            points = model.values(part["attributes"]["POSITION"])[:, [0, 2, 1]].astype(float) * (1, -1, 1)
            left |= {first + t: w for t, w in cut(points, order, lines).items()}
            parts.append(part)
        first += len(order)
    if not left:
        return f"{path.name}: nothing to lower"
    model.cut(left)
    most = 0.0
    for part in parts:
        old = model.values(part["attributes"]["POSITION"])
        points = old[:, [0, 2, 1]].astype(float) * (1, -1, 1)
        low = np.minimum(points[:, 2], height(lines, points))
        moved = points[:, 2] - low > 1e-4
        if not moved.any():
            continue
        most = max(most, float((points[:, 2] - low).max()))
        new = old.copy()
        new[moved, 1] = low[moved]
        part["attributes"]["POSITION"] = model.replace(part["attributes"]["POSITION"], new)
        order = model.values(part["indices"]).reshape(-1, 3).astype(int)
        steep = np.cross(new[order[:, 1]] - new[order[:, 0]], new[order[:, 2]] - new[order[:, 0]]).astype(float)
        place, same = np.unique(np.round(new, 3), axis=0, return_inverse=True)  # shaded smoothly over the cut pieces
        total = np.zeros((len(place), 3))
        for k in range(3):
            np.add.at(total, same.ravel()[order[:, k]], steep)
        total /= np.maximum(np.linalg.norm(total, axis=1), 1e-12)[:, None]
        normals = model.values(part["attributes"]["NORMAL"]).copy()
        normals[moved] = total[same.ravel()][moved]
        part["attributes"]["NORMAL"] = model.replace(part["attributes"]["NORMAL"], normals)
    model.path = out / path.name
    model.write()
    return f"{path.name}: {len(left)} triangles cut to {sum(map(len, left.values()))}, lowered by up to {most:.2f} m"


def test() -> None:
    s = np.arange(0.0, 101.0, 2.0)
    lines = {name: Line(np.column_stack([s * 4, s * 4, 0 * s + 1000 * k, 0 * s, s])) for k, name in enumerate(PLACES)}
    points = np.array([[10, -10, 1.0], [30, -10, 1.0], [10, 10, 1.0], [500, 0, 1.0], [520, 0, 1.0], [500, 20, 1.0]])
    order = np.array([[0, 1, 2], [3, 4, 5]])
    pieces = cut(points, order, lines)
    assert set(pieces) == {0}, pieces.keys()
    at = (pieces[0] @ points[order[0]]).reshape(-1, 3)
    low = np.minimum(at[:, 2], height(lines, at))
    assert np.allclose(low[np.abs(at[:, 1]) < HALF_M], -UNDER_M) and low.max() == 1.0
    print("track_ground: ok")


if __name__ == "__main__":
    if "--test" in sys.argv:
        test()
    else:
        tracks = {name: Line(path) for name, path in check_rails.paths().items() if name in PLACES}
        if "--models" in sys.argv:
            folder = Path(sys.argv[sys.argv.index("--models") + 1])
            folder.mkdir(parents=True, exist_ok=True)
            for tile in TILES:
                print(tile_model(MODELS / f"{tile}.glb", folder, tracks))
        else:
            for tile in TILES:
                for _ in range(MOST_CUTS):  # a big triangle beside a cut one may only show at the next round
                    print(said := tile_data(GROUND / f"{tile}_mouth.npz", tracks))
                    if said.endswith("nothing to lower"):
                        break
