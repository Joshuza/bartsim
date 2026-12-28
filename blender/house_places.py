"""What stands round a building: how high its neighbours cover each wall, which way the track lies and how low the
ground falls along it. Used by house_fronts.py to leave out walls nobody can see, to put windows on every wall
that shows, and to carry walls down to the ground on a slope. Plain numpy, so it runs inside Blender.

  tools/lidar/.venv/bin/python blender/house_places.py      runs the check
"""
from __future__ import annotations

import functools
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
CELL_M = 0.5         # the height picture's grid
PART_M = 2.4  # the shortest part a wall is cut into: wide enough for a window
TOUCH_M, YARD_M = 0.45, 1.7  # a neighbour this near hides the wall; one within YARD_M leaves no use for a window


def inside(points: np.ndarray, ring: np.ndarray) -> np.ndarray:
    """Which points lie inside an outline (crossings of a ray toward +x)."""
    x, y = points[:, 0], points[:, 1]
    hit = np.zeros(len(points), bool)
    for (x0, y0), (x1, y1) in zip(ring, np.roll(ring, -1, axis=0)):
        if y0 != y1:
            hit ^= ((y0 > y) != (y1 > y)) & (x < (x1 - x0) * (y - y0) / (y1 - y0) + x0)
    return hit


class Around:
    """The tile seen from above: the highest eave on every CELL_M square and the building it belongs to."""

    def __init__(self, rings: list[list[np.ndarray]], tops: list[float]) -> None:
        every = np.concatenate([r[0] for r in rings if len(r)] or [np.zeros((1, 2))])
        self.at = every.min(0) - 5
        nx, ny = np.ceil((every.max(0) + 5 - self.at) / CELL_M).astype(int)
        self.top = np.full((nx, ny), -np.inf, np.float32)
        self.owner = np.full((nx, ny), -1, np.int32)
        for i, (outline, top) in enumerate(zip(rings, tops)):
            if not outline:
                continue
            lo = np.floor((outline[0].min(0) - self.at) / CELL_M).astype(int)
            hi = np.ceil((outline[0].max(0) - self.at) / CELL_M).astype(int)
            gx, gy = np.meshgrid(np.arange(lo[0], hi[0]), np.arange(lo[1], hi[1]), indexing="ij")
            points = np.column_stack([gx.ravel(), gy.ravel()]) * CELL_M + self.at + CELL_M / 2
            mine = inside(points, outline[0])
            for hole in outline[1:]:
                mine &= ~inside(points, hole)
            x, y = gx.ravel()[mine], gy.ravel()[mine]
            higher = top > self.top[x, y]
            self.top[x[higher], y[higher]], self.owner[x[higher], y[higher]] = top, i

    def beside(self, i: int, a: np.ndarray, c: np.ndarray, off: float) -> np.ndarray:
        """The eaves of other buildings at points `off` outside the wall a to c of building i; -inf where none stands."""
        d = c - a
        n = float(np.hypot(*d))
        share = (np.arange(max(2, int(n / 0.8))) + 0.5) / max(2, int(n / 0.8))
        points = a + d * share[:, None] + np.array([d[1], -d[0]]) / max(n, 1e-6) * off
        x, y = np.clip(((points - self.at) / CELL_M).astype(int), 0, np.array(self.top.shape) - 1).T
        return np.where(self.owner[x, y] == i, -np.inf, self.top[x, y])

    def hidden(self, i: int, a: np.ndarray, c: np.ndarray) -> float:
        """The height up to which a neighbour stands right against the whole wall."""
        return float(self.beside(i, a, c, TOUCH_M).min())

    def yard(self, i: int, a: np.ndarray, c: np.ndarray) -> float:
        """How high neighbours stand across a narrow yard from most of the wall."""
        high = np.sort(self.beside(i, a, c, YARD_M))
        return float(high[int(0.4 * len(high))])

    def ends_of(self, i: int, a: np.ndarray, c: np.ndarray, base: float) -> list[np.ndarray]:
        """Where along a wall the neighbours across a narrow yard begin and end, so that only the part they hide goes
        without windows. No part is cut shorter than PART_M."""
        near = self.beside(i, a, c, YARD_M) > base + 1.0
        n, m = float(np.hypot(*(c - a))), len(near)
        out = [0.0]
        for k in np.flatnonzero(near[1:] != near[:-1]) + 1:
            if k / m * n >= out[-1] + PART_M and n - k / m * n >= PART_M:
                out.append(k / m * n)
        return [a + (c - a) * x / n for x in out[1:]]

    def free(self, i: int, a: np.ndarray, c: np.ndarray, out: float) -> bool:
        """Whether nothing stands within `out` in front of the wall: room for a porch or an awning."""
        return all((self.beside(i, a, c, f * out) == -np.inf).all() for f in (0.5, 1.0))


@functools.cache
def track_points() -> np.ndarray:
    """(x, y) every few metres of the Red Line and its Millbrae leg where they run in the open: from a tunnel no
    house is seen."""
    out = []
    for name in ("centerline_red", "centerline_red_millbrae"):
        doc = json.loads((ROOT / "assets" / "sf" / f"{name}.json").read_text())
        pts = np.array(doc["points"], float)
        covered = np.any([(pts[:, 0] >= g["s0"]) & (pts[:, 0] <= g["s1"]) for g in doc["segments"] if g["kind"] == "tunnel"], axis=0)
        out.append(pts[~covered][::3, 1:3])
    return np.vstack(out)


def toward_track(x: float, y: float) -> np.ndarray:
    """The vector from a point to the nearest open track."""
    d = track_points() - (x, y)
    return d[np.hypot(*d.T).argmin()]


@functools.cache
def ground_corners() -> dict[tuple[int, int], float]:
    """The near ground's corners by 10 m square. Glen Park's older ground is not among them."""
    out: dict[tuple[int, int], float] = {}
    tiles = sorted((ROOT / "data" / "red_line" / "ground").glob("near_s*.npz"))
    if not tiles:
        raise SystemExit("house_places: no ground in data/red_line/ground: run pipeline/red_line_ground.py first")
    for path in tiles:
        if path.stem.count("_") > 1:  # paint and trees of a tile
            continue
        v = np.load(path)["verts"]
        for (i, j), z in zip(np.floor(v[:, :2] / 10.0).astype(int).tolist(), v[:, 2].tolist()):
            out[(i, j)] = min(z, out.get((i, j), np.inf))
    return out


def lowest_ground(ring: np.ndarray) -> float | None:
    """The lowest the near ground can be along an outline; None off it."""
    corners, found = ground_corners(), []
    for x, y in ring:
        i, j = int(np.floor(x / 10.0)), int(np.floor(y / 10.0))
        around = [corners.get((i + a, j + b)) for a in (0, 1) for b in (0, 1)]
        if None in around:
            return None
        found += around
    return min(found)


def ground_under(ring: np.ndarray) -> float | None:
    """The lowest drawn ground right at an outline's corners and the middles of its walls; None off the near ground."""
    corners, low = ground_corners(), np.inf
    for x, y in np.vstack([ring, (ring + np.roll(ring, -1, axis=0)) / 2]) / 10.0:
        i, j = int(np.floor(x)), int(np.floor(y))
        around = [corners.get((i + a, j + b)) for a in (0, 1) for b in (0, 1)]
        if None in around:
            return None
        u, v = x - i, y - j
        low = min(low, float(np.dot(around, ((1 - u) * (1 - v), (1 - u) * v, u * (1 - v), u * v))))
    return low


def check() -> None:
    box = lambda x, w, d: np.array([[x, 0], [x + w, 0], [x + w, d], [x, d]], float)  # noqa: E731
    a = Around([[box(0, 8, 12)], [box(8.2, 8, 12)], [box(19, 8, 12)]], [6.0, 5.0, 9.0])
    right, left, street = (np.array([8.0, 0.0]), np.array([8.0, 12.0])), (np.array([0.0, 12.0]), np.array([0.0, 0.0])), (np.array([0.0, 0.0]), np.array([8.0, 0.0]))
    assert a.hidden(0, *right) == 5.0, "the party wall is hidden to the neighbour's eave"
    assert a.hidden(0, *left) == -np.inf and a.yard(0, *left) == -np.inf and a.yard(0, *right) == 5.0 and a.free(0, *street, 3.0)
    assert a.hidden(1, np.array([16.2, 0.0]), np.array([16.2, 12.0])) == -np.inf, "2.8 m away hides nothing"
    assert inside(np.array([[1.0, 1.0], [9.0, 1.0]]), box(0, 8, 12)).tolist() == [True, False]
    (i, j), z = next(((k, z) for k, z in ground_corners().items() if {(k[0] + 1, k[1]), (k[0], k[1] + 1), (k[0] + 1, k[1] + 1)} <= ground_corners().keys()))
    assert abs(ground_under(np.array([[10.0 * i, 10.0 * j]])) - z) < 1e-6 and ground_under(np.array([[-1e6, 0.0]])) is None
    print("house_places: ok")


if __name__ == "__main__":
    check()
