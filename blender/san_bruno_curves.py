"""The curved lines of San Bruno's street level, and the few shapes that follow them: upright faces, flat strips and rails along a path.

The lines were measured in the photo "Concourse ... August 2026" with its solved camera (data/stations/signs_1215/sb_hall_place.py,
1.3 px rms) and, for the roof over the entrance, in the lidar (sb_canopy_lidar.py).

[PHOTO]  the long wall's foot up to -11971.5, the railing round the second opening, the dark border on the floor.
[LIDAR]  the entrance roof's outer edge.
[GUESS]  the wall's line between its end and the middle of the entrance, and that the north half mirrors the south one. The gates
         photo's ticket machines and the lamp rail over them stand on that mirrored line to about half a metre.

A path is a list of (s, l) points. "Right" is the side at the walker's right hand, so along +s it is the side of the platform.

Self-check, no Blender needed: python3 blender/san_bruno_curves.py
"""
from __future__ import annotations

import math

Path2 = list[tuple[float, float]]
MIRROR = -11950.0  # [LIDAR] the middle of the entrance roof, where the curved wall's line lies farthest out
WALL_SOUTH: Path2 = [(-12000.5, 11.78), (-11990.2, 11.78), (-11986.8, 11.86), (-11983.7, 12.02), (-11981.5, 12.22), (-11978.5, 12.54), (-11975.5, 12.93), (-11971.5, 13.54),
                     (-11966.0, 14.45), (-11960.0, 15.23), (-11955.0, 15.67), (MIRROR, 15.8)]
WELL_EDGE: Path2 = [(-11990.05, 6.84), (-11989.4, 6.99), (-11988.2, 7.28), (-11986.3, 7.68), (-11985.0, 7.96), (-11983.2, 8.31), (-11981.5, 8.62), (-11980.2, 8.83)]
BORDER: Path2 = [(-12000.5, 10.93), (-11989.0, 10.93), (-11986.0, 11.05), (-11981.6, 11.39), (-11978.8, 11.75), (-11971.5, 12.75)]
ROOF_OUT: Path2 = [(-11968.5, 25.1), (-11965.0, 25.45), (-11962.0, 25.6), (-11959.0, 25.75), (-11956.0, 25.9), (-11953.0, 26.0), (-11950.0, 25.95), (-11947.0, 25.85), (-11944.0, 25.7),
                   (-11941.0, 25.5), (-11938.0, 25.2), (-11935.0, 24.85), (-11932.0, 24.4), (-11929.0, 23.9), (-11926.0, 23.4)]
LONGEST = 3.5  # no face longer than this along the track, so it follows the curve of the line


def at(path: Path2, s: float) -> float:
    """l of a path that runs along +s, at s."""
    for (a, la), (b, lb) in zip(path, path[1:]):
        if s <= b:
            return la + (lb - la) * max(0.0, s - a) / (b - a)
    return path[-1][1]


def wall(s: float) -> float:
    """The long curved wall's foot, the lamp rail's line over the entrance, and the wall again north of it."""
    return at(WALL_SOUTH, s if s <= MIRROR else 2 * MIRROR - s)


def stretch(line, s0: float, s1: float, every: float = 1.5) -> Path2:
    """Points of a line, a function of s, from s0 to s1."""
    n = max(1, math.ceil((s1 - s0) / every))
    return [(s0 + (s1 - s0) * k / n, line(s0 + (s1 - s0) * k / n)) for k in range(n + 1)]


def dense(path: Path2) -> Path2:
    out = [path[0]]
    for a, b in zip(path, path[1:]):
        n = max(1, math.ceil(math.dist(a, b) / LONGEST))
        out += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(1, n + 1)]
    return out


def part(path: Path2, d0: float, d1: float) -> Path2:
    """The piece of a path from d0 to d1 metres along it."""
    out, done = [], 0.0
    for a, b in zip(path, path[1:]):
        long = math.dist(a, b)
        lo, hi = max(d0, done), min(d1, done + long)
        if hi - lo > 1e-6:
            for d in (lo, hi):
                p = tuple(x + (y - x) * (d - done) / long for x, y in zip(a, b))
                if not out or math.dist(out[-1], p) > 1e-6:
                    out.append(p)
        done += long
    return out


def length(path: Path2) -> float:
    return sum(math.dist(a, b) for a, b in zip(path, path[1:]))


def beside(path: Path2, d: float) -> Path2:
    """The same path d metres to its right, its corners mitred."""
    turn = [((b[1] - a[1]) / math.dist(a, b), -(b[0] - a[0]) / math.dist(a, b)) for a, b in zip(path, path[1:])]
    out = []
    for k, (s, l) in enumerate(path):
        a, b = turn[max(0, k - 1)], turn[min(k, len(turn) - 1)]
        mid = (a[0] + b[0], a[1] + b[1])
        grow = d * 2 / max(0.5, mid[0] ** 2 + mid[1] ** 2)
        out.append((s + mid[0] * grow, l + mid[1] * grow))
    return out


# ================================================================ in Blender

def _faces(st, name: str, faces: list, mat, crisp: bool):
    """faces: four (s, l, u) corners, their (u, v) and the way the face looks."""
    import bmesh

    import station_kit as K
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    for corners, uv, look in faces:
        face = bm.faces.new([bm.verts.new((st.x(s), l, u)) for s, l, u in corners])
        for loop, at_uv in zip(face.loops, uv):
            loop[uvl].uv = at_uv
        face.normal_update()
        if sum(a * b for a, b in zip(face.normal, look)) < 0:
            face.normal_flip()
    return K.mesh_object(st, name, bm, [mat], crisp)


def _upright(path: Path2, u: tuple[float, float], side: int, tile: tuple[float, float], floor: float) -> list:
    out, along = [], 0.0
    for a, b in zip(path, path[1:]):
        long = math.dist(a, b)
        look = (side * (b[1] - a[1]), -side * (b[0] - a[0]), 0.0)
        x0, x1 = along / tile[0], (along + long) / tile[0]
        v0, v1 = (u[0] - floor) / tile[1], (u[1] - floor) / tile[1]
        out.append(([(*a, u[0]), (*b, u[0]), (*b, u[1]), (*a, u[1])], [(x0, v0), (x1, v0), (x1, v1), (x0, v1)], look))
        along += long
    return out


def upright(st, name: str, path: Path2, u: tuple[float, float], mat, *, side: int = 1, tile: tuple[float, float] = (2.0, 2.0), floor: float = 0.0, crisp: bool = False):
    """A wall's face along a path, seen from its right (side 1) or its left (-1). The picture starts at height floor."""
    return _faces(st, name, _upright(dense(path), u, side, tile, floor), mat, crisp)


def flat(st, name: str, rows: list[tuple[float, float, float]], u: float, mat, *, up: bool = True, tile: tuple[float, float] = (3.0, 3.0), origin: tuple[float, float] = (0.0, 0.0), crisp: bool = False):
    """A level strip: rows of (s, from l, to l)."""
    faces = []
    for (a, a0, a1), (b, b0, b1) in zip(rows, rows[1:]):
        n = max(1, math.ceil((b - a) / LONGEST))
        for k in range(n):
            t0, t1 = k / n, (k + 1) / n
            mix = lambda p, q, t: p + (q - p) * t  # noqa: E731
            ring = [(mix(a, b, t0), mix(a0, b0, t0)), (mix(a, b, t1), mix(a0, b0, t1)), (mix(a, b, t1), mix(a1, b1, t1)), (mix(a, b, t0), mix(a1, b1, t0))]
            if min(ring[3][1] - ring[0][1], ring[2][1] - ring[1][1]) < -1e-6 or ring[1][0] - ring[0][0] < 1e-6:
                continue
            faces.append(([(*p, u) for p in ring], [((s - origin[0]) / tile[0], (l - origin[1]) / tile[1]) for s, l in ring], (0.0, 0.0, 1.0 if up else -1.0)))
    return _faces(st, name, faces, mat, crisp)


def rail(st, name: str, path: Path2, out: tuple[float, float], u: tuple[float, float], mat, *, tile: tuple[float, float] = (2.0, 2.0), crisp: bool = False, foot: bool = True):
    """A solid with a rectangular section along a path: from out[0] to out[1] metres to its right. foot: with its underside."""
    path = dense(path)
    near, far = beside(path, out[0]), beside(path, out[1])
    faces = _upright(far, u, 1, tile, 0.0) + _upright(near, u, -1, tile, 0.0)
    along = 0.0
    for (p, q), (r, t) in zip(zip(near, near[1:]), zip(far, far[1:])):
        long, wide = math.dist(p, q), out[1] - out[0]
        uv = [(along / tile[0], 0.0), ((along + long) / tile[0], 0.0), ((along + long) / tile[0], wide / tile[1]), (along / tile[0], wide / tile[1])]
        faces += [([(*c, h) for c in (p, q, t, r)], uv, (0.0, 0.0, way)) for h, way in ((u[1], 1.0), (u[0], -1.0)) if way > 0 or foot]
        along += long
    if math.dist(path[0], path[-1]) > 0.01:
        for (p, r), (a, b) in (((near[0], far[0]), (path[1], path[0])), ((near[-1], far[-1]), (path[-2], path[-1]))):
            faces.append(([(*p, u[0]), (*r, u[0]), (*r, u[1]), (*p, u[1])], [(0, 0), (0.1, 0), (0.1, 0.1), (0, 0.1)], (b[0] - a[0], b[1] - a[1], 0.0)))
    return _faces(st, name, faces, mat, crisp)


def skin(st, name: str, rows: list[list[tuple[float, float, float]]], mat, *, up: bool, tile: tuple[float, float] = (1.0, 1.0), crisp: bool = False):
    """A curved sheet through rows of (s, l, u) points, seen from above or from below."""
    faces = []
    for near, far in zip(rows, rows[1:]):
        for k in range(len(near) - 1):
            ring = [near[k], far[k], far[k + 1], near[k + 1]]
            faces.append((ring, [((s - MIRROR) / tile[0], l / tile[1]) for s, l, _ in ring], (0.0, 0.0, 1.0 if up else -1.0)))
    return _faces(st, name, faces, mat, crisp)


def self_check() -> None:
    assert abs(wall(-11971.5) - 13.54) < 1e-9 and abs(wall(-11928.5) - 13.54) < 1e-9 and wall(MIRROR) == 15.8
    assert all(b[0] > a[0] for line in (WALL_SOUTH, WELL_EDGE, BORDER, ROOF_OUT) for a, b in zip(line, line[1:]))
    square = [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0)]
    assert [tuple(round(x, 6) for x in p) for p in beside(square, 1.0)] == [(0.0, -1.0), (5.0, -1.0), (5.0, 4.0)]
    assert length(part(square, 3.0, 5.0)) == 2.0 and part(square, 3.0, 5.0)[1] == (4.0, 0.0)
    assert all(at(BORDER, s) < wall(s) for s in range(-12000, -11971))
    print("san_bruno_curves: self-check passed")


if __name__ == "__main__":
    self_check()
