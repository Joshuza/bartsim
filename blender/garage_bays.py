"""The painted parking bays on a garage's top deck: a bare deck read as a plain white roof from outside.

Bays stand in double rows along the deck's long side, with an aisle through each row pair, and a way across at both ends, as in
the 2024 aerial of Millbrae's garage. The rows are fitted to the deck's own width; the lines' exact places are ASSUMED.
Used by blender/landmarks_west_millbrae.py. numpy only: Blender has no shapely.
Checks itself: tools/lidar/.venv/bin/python blender/garage_bays.py
"""
import numpy as np

ROW_M = 18.3  # bays, aisle, bays: 60 ft, the usual width of a garage's bay
BAY_M, DEEP_M, LINE_M = 2.6, 5.5, 0.12
END_M, EDGE_M, CLEAR_M = 8.0, 0.9, 1.5  # the way across at each end; off the parapet; off a stair tower
LIFT_M = 0.05  # over the deck


def inside(at: np.ndarray, ring: np.ndarray) -> np.ndarray:
    """Which points (n, 2) lie in a ring."""
    a, b = ring, np.roll(ring, -1, 0)
    x, y = at[:, None, 0], at[:, None, 1]
    over = (a[:, 1] > y) != (b[:, 1] > y)
    cross = a[:, 0] + (y - a[:, 1]) * (b - a)[:, 0] / np.where(a[:, 1] == b[:, 1], 1, (b - a)[:, 1])
    return (over & (x < cross)).sum(1) % 2 == 1


def off(at: np.ndarray, ring: np.ndarray) -> np.ndarray:
    """How far points lie from a ring's line."""
    a, d = ring, np.roll(ring, -1, 0) - ring
    t = np.clip(((at[:, None] - a) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-9), 0, 1)
    return np.linalg.norm(at[:, None] - a - t[..., None] * d, axis=-1).min(1)


def bays(outline: list, upper: list, z: float) -> np.ndarray:
    """(n, 3, 3) triangles of the lines on a deck at height z."""
    ring, towers = np.array([p[:2] for p in outline], float), [np.array([p[:2] for p in u], float) for u in upper]
    edges = np.roll(ring, -1, 0) - ring
    u = edges[np.linalg.norm(edges, axis=1).argmax()]
    u = u / np.linalg.norm(u)
    v = np.array([-u[1], u[0]])
    low, high = (ring @ np.column_stack([u, v])).min(0), (ring @ np.column_stack([u, v])).max(0)
    long_m, wide_m = high - low
    rows, n = max(1, round(wide_m / ROW_M)), int((long_m - 2 * END_M) // BAY_M)
    if n < 2:
        return np.zeros((0, 3, 3))
    start, row = (long_m - n * BAY_M) / 2, wide_m / rows
    ends = []
    for k in range(rows):
        near, far = max(k * row, EDGE_M + 0.1 if k == 0 else 0), min((k + 1) * row, wide_m - EDGE_M - 0.1 if k == rows - 1 else np.inf)
        for a, b in ((near, k * row + DEEP_M), ((k + 1) * row - DEEP_M, far)):
            ends += [((start + i * BAY_M, a), (start + i * BAY_M, b)) for i in range(n + 1)]
        if k:  # the line two rows share, nose to nose, a bay at a time
            ends += [((start + i * BAY_M, k * row), (start + (i + 1) * BAY_M, k * row)) for i in range(n)]
    p, q = (low + np.array(ends)[:, i] for i in (0, 1))
    p, q = (e[:, :1] * u + e[:, 1:] * v for e in (p, q))
    keep = np.ones(len(p), bool)
    for t in np.linspace(0, 1, 6):
        at = p + (q - p) * t
        keep &= inside(at, ring) & (off(at, ring) > EDGE_M)
        for tower in towers:
            keep &= ~inside(at, tower) & (off(at, tower) > CLEAR_M)
    p, q = p[keep], q[keep]
    side = (q - p) / np.linalg.norm(q - p, axis=1)[:, None] @ np.array([[0, 1], [-1, 0]]) * LINE_M / 2
    quad = np.stack([p - side, q - side, q + side, p + side], 1)
    quad = np.concatenate([quad, np.full((*quad.shape[:2], 1), z + LIFT_M)], 2)
    return np.concatenate([quad[:, [0, 1, 2]], quad[:, [0, 2, 3]]])


def check() -> None:
    turn = np.array([[0.8, 0.6], [-0.6, 0.8]])  # a deck that lies askew
    deck, tower = np.array([(0, 0), (100, 0), (100, 36), (0, 36)]) @ turn, np.array([(40, 0), (46, 0), (46, 8), (40, 8)]) @ turn
    tris = bays(deck, [tower], 10.0)
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    assert len(tris) > 200 and (n[:, 2] > 0).all() and np.allclose(tris[..., 2], 10.0 + LIFT_M), "lines face up, just over the deck"
    at = tris[..., :2].reshape(-1, 2)
    assert not inside(at, tower).any(), "none under the tower"
    assert inside(at, deck).all() and off(at, deck).min() > 0.7, "none over the edge"
    assert len(bays(deck, [], 10.0)) > len(tris), "the tower takes some away"
    print("garage_bays checks pass", len(tris))


if __name__ == "__main__":
    check()
