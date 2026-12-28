"""The rail of a side track between a switch's frog and its points.

Until now only the outer rail was drawn there, so the inner one stopped short in the middle of the track. In a real switch it runs
on from the frog to the point of the blade, inside the main track's rails [AREMA Portfolio of Trackwork Plans: closure rails].
Where it crosses or touches a rail of the other track it leaves out the width of the flangeway. Plain numpy.
"""
from __future__ import annotations

import numpy as np

from track_sections import RAIL_X

CLEAR_M = 0.12  # between the middles of two rails: a head and a flangeway of 5 cm
LOWER_M = 0.006  # it lies this much lower, so that no foot of it shares a plane with the other rail's
SHORTEST_M = 1.5
STEP_M = 0.25


def spans(line: np.ndarray, reach: tuple[float, float], inner: int, others: list[np.ndarray]) -> list[tuple[float, float]]:
    """Where the inner rail (+1 left, -1 right) of this track lies free of the other tracks' rails, in its own s. Rows: s, east, north, up."""
    lo, hi = max(reach[0], line[0, 0]), min(reach[1], line[-1, 0])
    s = np.arange(lo, hi + 1e-9, STEP_M)
    at = np.column_stack([np.interp(s, line[:, 0], line[:, k]) for k in (1, 2, 3)])
    way = np.gradient(at[:, :2], axis=0)
    way /= np.linalg.norm(way, axis=1)[:, None]
    rail = at[:, :2] + inner * RAIL_X * np.column_stack([-way[:, 1], way[:, 0]])
    free = np.ones(len(s), bool)
    for other in others:
        near = (np.abs(other[:, 1:3] - rail.mean(0)) < (hi - lo) / 2 + 10).all(1)
        for a, b in zip(other[:-1][near[:-1] | near[1:]], other[1:][near[:-1] | near[1:]]):
            step = b[1:3] - a[1:3]
            long = np.hypot(*step)
            if not 0 < long < 30:
                continue
            rel = rail - a[1:3]
            t = rel @ step / long**2
            left = (step[0] * rel[:, 1] - step[1] * rel[:, 0]) / long
            free &= ~((t >= 0) & (t <= 1) & (np.abs(a[3] - at[:, 2]) < 1) & (np.abs(np.abs(left) - RAIL_X) < CLEAR_M))
    k = np.flatnonzero(free)
    runs = [r for r in np.split(k, np.flatnonzero(np.diff(k) > 1) + 1) if len(r)]
    return [(float(s[r[0]]), float(s[r[-1]])) for r in runs if s[r[-1]] - s[r[0]] >= SHORTEST_M]


def check() -> None:
    s = np.arange(0.0, 61.0, 2.0)
    main = np.column_stack([s, s, 0 * s, 0 * s])
    side = np.column_stack([s, s, 0.0012 * s**2, 0 * s])  # parts to the left: its right rail crosses the main's left one
    (run,) = spans(side, (0.0, 34.0), -1, [main])
    apart = 0.0012 * run[0] ** 2
    assert abs(apart - CLEAR_M) < 0.02 and 33 < run[1] <= 34, run
    assert not spans(side, (0.0, 8.0), -1, [main]), "a blade inside the main's rail"
    print("closure_rails: ok")


if __name__ == "__main__":
    check()
