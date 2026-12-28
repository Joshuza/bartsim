"""Works on the outlines of buildings: how large one is, the same one a little smaller, the triangles that fill it,
and one without the steps of the lidar's grid. Plain numpy; used by house_fronts.py and pipeline/check_buildings.py.

  tools/lidar/.venv/bin/python blender/house_outlines.py      runs the check
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from house_places import inside  # noqa: E402

# ASSUMED limits, chosen on the 680 patches near the track that only the lidar knows. Their outlines follow its 2 m
# squares, so a wall at an angle to the grid comes out as a flight of steps (123 of them, the largest at s 25960).
STEPPED, BOXY, BOX_MOST_M2, STEP_M, CHANGE = 10, 0.66, 450.0, (3.0, 2.2, 1.6), 0.12
CLEAR_M = 12.0  # nearer the track an outline stays as it is: a straightened wall must not come closer to a train


def area(ring: np.ndarray) -> float:
    x, y = ring.T
    return 0.5 * float(np.sum(x * np.roll(y, -1) - y * np.roll(x, -1)))


def ears(ring: np.ndarray) -> list[tuple[int, int, int]] | None:
    """The corner numbers of the triangles that fill a counter-clockwise outline, inner corners and all (ear by ear);
    None where it crosses itself."""
    left, out = list(range(len(ring))), []
    while len(left) > 2:
        for k in range(len(left)):
            i, j, m = left[k - 1], left[k], left[(k + 1) % len(left)]
            tri = ring[[i, j, m]]
            others = [n for n in left if n not in (i, j, m)]
            if area(tri) > 1e-6 and not (others and inside(ring[others], tri).any()):
                out.append((i, j, m))
                del left[k]
                break
        else:
            return None
    return out


def moved(ring: np.ndarray, d: float) -> np.ndarray | None:
    """The counter-clockwise outline with every wall moved d inward (outward if negative); None where a
    wall would vanish or turn round."""
    n = len(ring)
    e = np.roll(ring, -1, axis=0) - ring
    e = e / np.maximum(np.hypot(*e.T), 1e-9)[:, None]
    inward = np.column_stack([-e[:, 1], e[:, 0]])
    new = np.empty_like(ring)
    for k in range(n):
        n0, n1 = inward[k - 1], inward[k]
        det = n0[0] * n1[1] - n0[1] * n1[0]
        if abs(det) < 0.05:
            return None
        a, b = n0 @ ring[k] + d, n1 @ ring[k] + d
        new[k] = ((a * n1[1] - b * n0[1]) / det, (b * n0[0] - a * n1[0]) / det)
    e2 = np.roll(new, -1, axis=0) - new
    return new if np.all(np.einsum("ij,ij->i", e2, e) > 0.02) else None


def simple(ring: np.ndarray) -> np.ndarray:
    """The outline without corners that lie on a straight wall."""
    keep = []
    for k in range(len(ring)):
        d0, d1 = ring[k] - ring[k - 1], ring[(k + 1) % len(ring)] - ring[k]
        turn = d0[0] * d1[1] - d0[1] * d1[0]
        if abs(turn) > 0.12 * np.hypot(*d0) * np.hypot(*d1):
            keep.append(k)
    return ring[keep]


def box_round(ring: np.ndarray) -> np.ndarray:
    """The smallest rectangle round an outline, counter-clockwise."""
    best = None
    for turn in np.radians(np.arange(0.0, 90.0, 1.0)):
        axes = np.array([[np.cos(turn), np.sin(turn)], [-np.sin(turn), np.cos(turn)]])
        low, high = (ring @ axes.T).min(0), (ring @ axes.T).max(0)
        if best is None or np.prod(high - low) < best[0]:
            best = np.prod(high - low), np.array([low, (high[0], low[1]), high, (low[0], high[1])]) @ axes
    return best[1]


def thinned(line: np.ndarray, off: float) -> np.ndarray:
    """A run of points without those less than `off` from a straight line between the rest (Douglas and Peucker)."""
    d = line[-1] - line[0]
    away = np.abs((line[:, 0] - line[0, 0]) * d[1] - (line[:, 1] - line[0, 1]) * d[0]) / max(np.hypot(*d), 1e-9)
    k = int(away.argmax())
    if away[k] < off:
        return line[[0, -1]]
    return np.vstack([thinned(line[:k + 1], off)[:-1], thinned(line[k:], off)])


def straight(ring: np.ndarray) -> np.ndarray:
    """A stepped outline made straight: a small one as the rectangle it nearly fills, of the same size; a large one
    without its steps, where that changes its size little. Else as it was."""
    size, box = area(ring), box_round(ring)
    if size < BOX_MOST_M2 and size > BOXY * area(box):
        middle = box.mean(0)
        return middle + (box - middle) * (size / area(box)) ** 0.5
    far = int(np.hypot(*(ring - ring[0]).T).argmax())
    for off in STEP_M:
        out = np.vstack([thinned(ring[:far + 1], off)[:-1], thinned(np.vstack([ring[far:], ring[:1]]), off)[:-1]])
        if 4 <= len(out) < len(ring) and abs(area(out) - size) < CHANGE * size and ears(out):
            return out
    return ring


def outline(row: dict) -> np.ndarray:
    """The outline a near building is drawn with."""
    ring = np.array(row["outline"], float)
    plain = row["roof"] == "flat" and not row["holes"] and not row["upper"]
    return straight(ring) if row["id"].startswith("l") and plain and len(ring) >= STEPPED and row["d_track"] >= CLEAR_M else ring


def check() -> None:
    yoke = np.array([[0, 0], [18, 0], [18, 14], [12, 14], [12, 6], [6, 6], [6, 14], [0, 14]], float)
    filled = [area(yoke[list(t)]) for t in ears(yoke)]
    assert min(filled) > 0 and abs(sum(filled) - area(yoke)) < 1e-6 and ears(yoke[[0, 2, 1, 3]]) is None, "a notched top is filled, and only that"
    turn = np.array([[0.8, 0.6], [-0.6, 0.8]])
    box = np.array([[0, 0], [30, 0], [30, 12], [0, 12]], float) @ turn
    assert abs(area(box_round(box)) - 360) < 4
    stairs = np.array([c for k in range(9) for c in ((k * 4.0, k * -4.0), (k * 4.0 + 4, k * -4.0))] + [(36, 30), (0, 30)], float)[::1]
    stairs = stairs if area(stairs) > 0 else stairs[::-1]
    assert len(straight(stairs)) <= 6 and abs(area(straight(stairs)) - area(stairs)) < CHANGE * area(stairs), "a flight of steps becomes a wall"
    nibbled = np.array([(0, 0), (10, 0), (10, 2), (12, 2), (12, 10), (2, 10), (2, 8), (0, 8)], float)
    assert len(straight(nibbled)) == 4 and abs(area(straight(nibbled)) - area(nibbled)) < 1e-6
    row = {"id": "w1", "outline": stairs, "roof": "flat", "holes": [], "upper": [], "d_track": 40.0}
    assert len(outline(row)) == len(stairs) and len(outline({**row, "id": "l1_2_3"})) < len(stairs) == len(outline({**row, "id": "l1_2_3", "d_track": 5.0}))
    print("house_outlines: ok")


if __name__ == "__main__":
    check()
