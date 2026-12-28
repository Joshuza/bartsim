"""Which signs float? For every sign, poster, map and sticker of a model: how far its face stands off what lies behind it,
and whether that gap has sides.

A sticker lies flat, at most FLAT_M off its wall. A framed sign or a map case may stand further off, as far as its real
frame, but then something must close the gap all round. What stands off and is open at the edge is listed: it shows a
shadow or a slit of light round itself.

  tools/lidar/.venv/bin/python pipeline/check_signs.py assets/train/legacy_a_car.glb [more.glb] [--all]
  tools/lidar/.venv/bin/python pipeline/check_signs.py --saloon car.glb...   fails if a sign in a saloon stands off its wall (sim/test/saloonSigns.test.js)
  tools/lidar/.venv/bin/python pipeline/check_signs.py --test
Prints, for each material and distance, how many floating pieces there are and where the largest one is (x, y up, z as in
the file). --all lists the ones that are right too.
"""
from __future__ import annotations

import argparse
import re
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from check_flicker import read

FLAT_M = 0.002  # a sticker's most
REACH_M = 0.40  # what hangs further from any wall than this hangs free, as a platform's overhead signs do
LEAST_M2 = 0.0008  # smaller pieces are letters' parts
SALOON_M = 0.0035  # a saloon's signs: 2.2 to 2.4 mm, for under 2 mm a web copy's rounding makes them flicker, and a wall bends a little
DOOR_M, DOOR_X = 0.006, 1.52  # a sticker on a door leaf rests on the window's rubber
THICK_M = 0.003  # no sticker is thicker
SIDES = 3  # of the four sides of the gap, this many must be closed
IS_SIGN = re.compile(r"sign|poster|map|decal|stick|notice|advert|_ad_|board|letter|plate|symbols|number", re.I)
NOT_SIGN = re.compile(r"boarding|board_formed|edge_plate|plate_number", re.I)  # board_formed is concrete


def pieces(tris: np.ndarray, normal: np.ndarray) -> np.ndarray:
    """The number of the flat piece each triangle belongs to: joined at a corner and in one plane."""
    height = np.einsum("ij,ij->i", tris[:, 0], normal)
    keys = np.concatenate([np.round(tris * 2000).astype(np.int64), np.broadcast_to(np.round(normal * 50).astype(np.int64)[:, None], (len(tris), 3, 3)),
                           np.broadcast_to(np.round(height * 1000).astype(np.int64)[:, None, None], (len(tris), 3, 1))], 2).reshape(-1, 7)
    corner = np.unique(keys, axis=0, return_inverse=True)[1].ravel()
    owner = np.repeat(np.arange(len(tris)), 3)
    both = coo_matrix((np.ones(len(owner)), (owner, len(tris) + corner)), shape=(len(tris) + corner.max() + 1,) * 2)
    return connected_components(both, directed=False)[1][:len(tris)]


def first_hit(starts: np.ndarray, way: np.ndarray, tris: np.ndarray, most: float) -> np.ndarray:
    """How far each start goes along `way` (metres, one direction for all) before it meets a triangle from either side, at most `most`."""
    e1, e2 = tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    h = np.cross(way, e2)
    a = np.einsum("ij,ij->i", e1, h)
    ok = np.abs(a) > 1e-12
    e1, e2, h, f, corner = e1[ok], e2[ok], h[ok], 1 / a[ok], tris[ok, 0]
    if not len(f):
        return np.full(len(starts), most)
    s = starts[:, None] - corner[None]
    u = f * np.einsum("kij,ij->ki", s, h)
    q = np.cross(s, e1[None])
    v = f * (q @ way)
    far = f * np.einsum("kij,ij->ki", q, e2)
    far = np.where((u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (far > 0), far, most)
    return np.minimum(far.min(1), most)


def measure(tris: np.ndarray, sign: np.ndarray) -> list[tuple[int, float, float, int, np.ndarray]]:
    """(a triangle of the piece, its area, its gap, closed sides, middle) for every flat piece of the triangles marked as signs."""
    cross = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    size = np.linalg.norm(cross, axis=1)
    mine = np.flatnonzero(sign & (size > 1e-9))
    if not len(mine):
        return []
    normal = cross[mine] / size[mine, None]
    group = pieces(tris[mine], normal)
    low, high = tris.min(1), tris.max(1)
    out = []
    for members in np.split(np.argsort(group, kind="stable"), np.cumsum(np.bincount(group))[:-1]):
        of = mine[members]
        area = size[of].sum() / 2
        if area < LEAST_M2:
            continue
        n = normal[members[0]]
        points = tris[of].reshape(-1, 3)
        middles = tris[of].mean(1)[np.argsort(-size[of])[:6]]
        near = np.flatnonzero(((low <= points.max(0) + REACH_M) & (high >= points.min(0) - REACH_M)).all(1))
        near = tris[near[~np.isin(near, of)]]
        gaps = first_hit(middles - n * 1e-5, -n, near, REACH_M)
        gap = float(np.median(gaps))
        closed = 4
        if FLAT_M < gap < REACH_M:
            u = np.cross(n, [0.0, 1.0, 0.0] if abs(n[1]) < 0.9 else [1.0, 0.0, 0.0])
            u /= np.linalg.norm(u)
            start = middles[np.argmin(np.abs(gaps - gap))] - n * gap / 2
            closed = 0
            for way in (u, -u, np.cross(n, u), -np.cross(n, u)):
                edge = ((points - start) @ way).max()
                closed += first_hit(start[None], way, near, edge + 0.031)[0] < edge + 0.03
        out.append((int(of[0]), float(area), gap, closed, points.mean(0)))
    return out


def report(path: Path, everything: bool) -> tuple[int, int]:
    corners, which, names, _ = read(path)
    names = [name if isinstance(name, str) else name[0] for name in names]
    is_sign = np.array([bool(IS_SIGN.search(n)) and not NOT_SIGN.search(n) for n in names])
    found = measure(corners, is_sign[which])
    groups = defaultdict(list)
    for i, area, gap, closed, place in found:
        if everything or (FLAT_M < gap < REACH_M and closed < SIDES):
            groups[names[which[i]], round(gap * 1000)].append((area, closed, place))
    bad = sum(FLAT_M < gap < REACH_M and closed < SIDES for _, _, gap, closed, _ in found)
    print(f"{path.stem}: {bad} of {len(found)} sign pieces float")
    for (name, mm), rows in sorted(groups.items(), key=lambda kv: -sum(r[0] for r in kv[1])):
        area, closed, place = max(rows, key=lambda r: r[0])
        print(f"  {mm:4d} mm  {len(rows):4d} x {name}  largest {area:.3f} m2, {closed} of 4 sides closed, at ({place[0]:.2f} {place[1]:.2f} {place[2]:.2f})")
    return bad, len(found)


def thick_edges(tris: np.ndarray) -> list[tuple[float, np.ndarray]]:
    """(depth, place) of every edge drawn round a sign in the sign's own print, which makes a block of a sticker."""
    cross = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    size = np.linalg.norm(cross, axis=1)
    tris, cross = tris[size > 1e-9], cross[size > 1e-9] / size[size > 1e-9, None]
    corner = np.unique(np.round(tris.reshape(-1, 3) * 5000).astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1, 3)
    at_edge, found = defaultdict(list), {}
    for k, c in enumerate(corner):
        for a, b in ((0, 1), (1, 2), (2, 0)):
            at_edge[tuple(sorted((c[a], c[b])))].append(k)
    for pair in at_edge.values():
        for face in pair:
            for side in pair:
                if side != face and abs(cross[face] @ cross[side]) < 0.5:
                    depth = np.ptp(tris[side] @ cross[face])
                    if min(depth, np.ptp(tris[face] @ cross[side])) > THICK_M:
                        found[min(side, face)] = (float(depth), tris[side].reshape(-1, 3).mean(0))
    return list(found.values())


def saloon_floats(path: Path) -> list[str]:
    """The signs of a car's saloon that stand off what they are on and show an open edge, or are drawn as a block."""
    corners, which, names, _ = read(path)
    names = [name if isinstance(name, str) else name[0] for name in names]
    printed = np.array([n.endswith("_saloon_signs") for n in names])[which]
    found = measure(corners, printed)
    thick = [f"{path.stem}: a sign {depth * 1000:.0f} mm thick at ({p[0]:.2f} {p[1]:.2f} {p[2]:.2f})" for depth, p in thick_edges(corners[printed])]
    assert len(found) > 20, f"{path.stem} has only {len(found)} signs"
    return thick + [f"{path.stem}: {gap * 1000:.1f} mm at ({p[0]:.2f} {p[1]:.2f} {p[2]:.2f})" for _, _, gap, closed, p in found
            if (DOOR_M if abs(p[0]) > DOOR_X else SALOON_M) < gap < REACH_M and closed < SIDES]


def test() -> None:
    def quad(a, b, c, d):
        return [[a, b, c], [a, c, d]]

    def card(x, z):
        return quad((x, 0, z), (x + .3, 0, z), (x + .3, .2, z), (x, .2, z))

    wall = quad((-1, -1, 0), (3, -1, 0), (3, 1, 0), (-1, 1, 0))
    boxed = [quad((1.0, 0, 0), (1.3, 0, 0), (1.3, 0, .02), (1.0, 0, .02)), quad((1.0, .2, 0), (1.3, .2, 0), (1.3, .2, .02), (1.0, .2, .02)),
             quad((1.0, 0, 0), (1.0, .2, 0), (1.0, .2, .02), (1.0, 0, .02)), quad((1.3, 0, 0), (1.3, .2, 0), (1.3, .2, .02), (1.3, 0, .02))]
    tris = np.array(wall + sum(boxed, []) + card(0, .001) + card(.5, .006) + card(1.0, .02), float)
    sign = np.arange(len(tris)) >= len(tris) - 6
    flat, floats, framed = sorted(measure(tris, sign), key=lambda r: r[4][0])
    assert abs(flat[2] - .001) < 1e-4 and flat[3] == 4
    assert abs(floats[2] - .006) < 1e-4 and floats[3] == 0
    assert abs(framed[2] - .02) < 1e-4 and framed[3] == 4
    block = np.array(card(1.0, .02) + sum(boxed, []), float)
    assert len(thick_edges(block)) >= 4 and not thick_edges(np.array(card(0, .001) + card(.3, .001), float))
    print("check_signs: ok")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("models", nargs="*", type=Path)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--saloon", action="store_true")
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    if args.test:
        return test()
    if args.saloon:
        raise SystemExit("\n".join(line for path in args.models for line in saloon_floats(path)) or 0)
    for path in args.models:
        report(path, args.all)


if __name__ == "__main__":
    main()
