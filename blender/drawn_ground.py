"""The ground's height as the game draws it, for models that must reach down to it: the freeway builder's walls,
banks, columns and abutments, and pipeline/roads_osm_check.py, which leaves out roads buried under it.
The near tiles where they lie, else the far world's ground. numpy only, since Blender's Python has no scipy. Kept apart
from ground_under.py, whose hash stamps the ground (fresh.py).

  python3 blender/drawn_ground.py   runs the check
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

NEAR_CELL_M = 10.0  # the near tiles' grid (pipeline/red_line_ground.py's CELL_M)
FAR_CELL_M = 50.0  # the far ground's triangles are looked up by square of this size
FAR = Path(__file__).resolve().parent.parent / "data/far_world"  # picture_<s>.npz: the far ground blender/build_far_world.py draws


def drawn_height(near: np.ndarray):
    """f((n, 2) points) -> the near ground's drawn height there, nan off it. near: near_ground()'s vertices, on a
    NEAR_CELL_M grid. A cell is drawn as two triangles split either way, so this is the lower of the two splits:
    a wall or column that reaches it reaches the ground whichever way the cell is split."""
    k = np.round(near[:, :2] / NEAR_CELL_M).astype(np.int64)
    key = (k[:, 0] + 2**20) * 2**21 + k[:, 1] + 2**20
    order = np.lexsort((near[:, 2], key))  # where tiles share an edge, the lower vertex
    key, first = np.unique(key[order], return_index=True)
    z = near[order, 2][first]

    def at(cx: np.ndarray, cy: np.ndarray) -> np.ndarray:
        want = (cx + 2**20) * 2**21 + cy + 2**20
        i = np.clip(np.searchsorted(key, want), 0, len(key) - 1)
        return np.where(key[i] == want, z[i], np.nan)

    def height(xy: np.ndarray) -> np.ndarray:
        g = np.asarray(xy, float)[:, :2] / NEAR_CELL_M
        c, r = np.floor(g).astype(np.int64).T
        u, v = (g - np.floor(g)).T
        sw, se, nw, ne = at(c, r), at(c + 1, r), at(c, r + 1), at(c + 1, r + 1)
        split_a = np.where(u > v, sw + u * (se - sw) + v * (ne - se), sw + v * (nw - sw) + u * (ne - nw))
        split_b = np.where(u + v < 1, sw + u * (se - sw) + v * (nw - sw), ne + (1 - u) * (nw - ne) + (1 - v) * (se - ne))
        return np.minimum(split_a, split_b)

    return height


def far_ground() -> np.ndarray:
    """The far world's ground as triangles (n, 3, 3)."""
    tris = [d["verts"][d["faces"]] for d in (np.load(p) for p in sorted(FAR.glob("picture_*.npz")))]
    return np.concatenate(tris).astype(float) if tris else np.zeros((0, 3, 3))


def tri_height(tris: np.ndarray):
    """f((n, 2) points) -> the height of the highest triangle over each point, nan off them all."""
    lo = np.floor(tris[..., :2].min(1) / FAR_CELL_M).astype(np.int64)
    span = np.floor(tris[..., :2].max(1) / FAR_CELL_M).astype(np.int64) - lo + 1
    keys, owner = [], []
    for dx in range(int(span[:, 0].max(initial=0))):
        for dy in range(int(span[:, 1].max(initial=0))):
            k = np.flatnonzero((dx < span[:, 0]) & (dy < span[:, 1]))
            keys.append((lo[k, 0] + dx + 2**20) * 2**21 + lo[k, 1] + dy + 2**20)
            owner.append(k)
    keys, owner = np.concatenate(keys or [np.zeros(0, np.int64)]), np.concatenate(owner or [np.zeros(0, np.int64)])
    order = np.argsort(keys)
    keys, owner = keys[order], owner[order]

    def height(xy: np.ndarray) -> np.ndarray:
        xy = np.asarray(xy, float)[:, :2]
        c = np.floor(xy / FAR_CELL_M).astype(np.int64)
        want = (c[:, 0] + 2**20) * 2**21 + c[:, 1] + 2**20
        a, b = np.searchsorted(keys, want), np.searchsorted(keys, want, "right")
        n = b - a
        i = np.repeat(np.arange(len(xy)), n)
        j = owner[np.repeat(a, n) + np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)]
        t = tris[j]
        e1, e2, d = t[:, 1, :2] - t[:, 0, :2], t[:, 2, :2] - t[:, 0, :2], xy[i] - t[:, 0, :2]
        den = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
        den = np.where(np.abs(den) < 1e-12, 1e-12, den)
        u = (d[:, 0] * e2[:, 1] - d[:, 1] * e2[:, 0]) / den
        v = (e1[:, 0] * d[:, 1] - e1[:, 1] * d[:, 0]) / den
        inside = (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)
        z = np.full(len(xy), np.nan)
        np.fmax.at(z, i[inside], (t[:, 0, 2] + u * (t[:, 1, 2] - t[:, 0, 2]) + v * (t[:, 2, 2] - t[:, 0, 2]))[inside])
        return z

    return height


def drawn_everywhere(near_at, far_at):
    """f(points) -> near_at's height where the near tiles lie, else far_at's. The far ground runs on under the tiles,
    let down, so it counts only off them. Past the tiles a road the plan holds 2 to 5 m over the far ground had no
    sides (US 101 at Brisbane, I-580 ramps at s 22000)."""
    def height(xy: np.ndarray) -> np.ndarray:
        z = near_at(xy)
        off = np.isnan(z)
        if off.any():
            z[off] = far_at(np.asarray(xy, float)[off])
        return z

    return height


def lowest_beside(height, line: np.ndarray, steps: int = 4) -> np.ndarray:
    """The lowest of height() within half a step of each point of a line, both ways along it: a wall whose foot runs
    straight from point to point then stays under the drawn ground where it dips between them."""
    xy = np.asarray(line, float)[:, :2]
    on, back = np.vstack([xy[1:], xy[-1:]]), np.vstack([xy[:1], xy[:-1]])
    f = np.linspace(0.0, 0.5, steps + 1)
    return np.fmin.reduce([height(xy + t * (to - xy)) for to in (on, back) for t in f])


def check() -> None:
    dip = lambda xy: np.where(np.isclose(xy[:, 0], 5.0), -3.0, 0.0)  # noqa: E731
    assert np.allclose(lowest_beside(dip, np.array([[0.0, 0], [10, 0], [20, 0]])), [-3, -3, 0]), "a dip half way along reaches both ends"
    grid = np.array([[x, y, 0.1 * x + (5.0 if (x, y) == (10.0, 10.0) else 0.0)] for x in (0.0, 10.0, 20.0) for y in (0.0, 10.0)])
    h = drawn_height(np.vstack([grid, grid + [0, 0, 1]]))  # a second tile over the same corners: the lower one counts
    assert np.allclose(h(np.array([[5.0, 0.0], [15.0, 5.0]])), [0.5, 1.5]), "the lower split, between two corners"
    assert np.isnan(h(np.array([[25.0, 5.0], [-5.0, 5.0]]))).all(), "nan off the tiles"
    flat = np.array([[0.0, 0, 0], [200, 0, 0], [0, 200, 0]])  # one big triangle over many squares, and a higher one on part
    far = tri_height(np.stack([flat, flat + [0, 0, 2], flat * [0.5, 0.5, 1] + [0, 0, 7]])[[0, 2]])
    assert np.allclose(far(np.array([[150.0, 10], [20.0, 20]])), [0, 7]) and np.isnan(far(np.array([[150.0, 150]])))[0], "the highest triangle, nan off"
    both = drawn_everywhere(h, far)
    assert np.allclose(both(np.array([[5.0, 0.0], [150.0, 10]])), [0.5, 0.0]), "the near tile where it lies, else the far ground"


if __name__ == "__main__":
    check()
    print("drawn_ground checks pass")
