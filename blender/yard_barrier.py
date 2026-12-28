"""The row of plastic traffic barriers, red and white in turn, between the southbound track and the Colma yard's leads,
just south of the short tunnel.

[FILM] Tunnel Vision, 732.9 to 735.0 s, watched and measured only: the first one stands at s -4690, each is 1.8 m long, the row
goes on into the tunnel, and the tops are 0.65 m over the rail. [ASSUMED] the section, that of any such barrier.
"""
import json
from pathlib import Path

import numpy as np

LINE = Path(__file__).resolve().parent.parent / "assets" / "sf" / "centerline_red_toward_millbrae.json"
# The row stops at the tunnel's south mouth, whose opening for the yard is not drawn, and goes on from its north one (film, 740 to 748 s).
ROWS = ((-4690.0, -4668.4), (-4558.0, -4378.0))
LONG_M, GAP_M, LEFT_M = 1.8, 0.03, 2.35  # LEFT_M: from the middle of the southbound track
SECTION = ((-0.30, -0.40), (-0.28, -0.18), (-0.11, 0.05), (-0.08, 0.65), (0.08, 0.65), (0.11, 0.05), (0.28, -0.18), (0.30, -0.40))  # across, over the rail


def row(b, mat, first: float, last: float, points=None) -> int:
    """Each unit its section swept along the track, with both ends, white and red in turn."""
    p = np.array(json.loads(LINE.read_text())["points"] if points is None else points, float)[:, :4]
    main = np.array(json.loads(LINE.with_name("centerline_red.json").read_text())["points"], float)[:, :4] if points is None else p
    ends = [main[np.abs(main[:, 0] - s).argmin(), 1:3] for s in (first, last)]
    i, j = sorted(int(np.hypot(*(p[:, 1:3] - e).T).argmin()) for e in ends)
    own = p[i:j + 1]
    if np.hypot(*(own[0, 1:3] - ends[0])) > np.hypot(*(own[-1, 1:3] - ends[0])):
        own = own[::-1]  # the southbound line may count the other way: the row starts at its south end
    run = np.r_[0, np.cumsum(np.hypot(*np.diff(own[:, 1:3], axis=0).T))]
    count, n = int(run[-1] // LONG_M), len(SECTION)
    up = [(z - SECTION[0][1]) / (SECTION[3][1] - SECTION[0][1]) for _, z in SECTION]
    for k in range(count):
        a, c = (np.array([np.interp(at, run, own[:, q]) for q in (1, 2, 3)]) for at in (k * LONG_M, (k + 1) * LONG_M - GAP_M))
        along = (c - a)[:2] / np.hypot(*(c - a)[:2])
        left = np.array([-along[1], along[0]])
        ring = [np.r_[e[:2] + (LEFT_M + x) * left, e[2] + z] for e in (a, c) for x, z in SECTION]
        at = b.add_verts(np.array(ring))
        u = [(0.05 + 0.4 * e + (0.0 if k % 2 else 0.5)) for e in (0, 1)]  # the picture's red half or its white one (pipeline/yard_barrier_paint.py)
        for m in range(n - 1):
            b.face([at + m, at + m + 1, at + n + m + 1, at + n + m], mat, [(u[0], up[m]), (u[0], up[m + 1]), (u[1], up[m + 1]), (u[1], up[m])])
        for e in (0, n):
            b.face([at + e + m for m in range(n)], mat, [(u[0] + 0.3 * (x + 0.3), v) for (x, _), v in zip(SECTION, up)])
    return count


def barriers(b, mat) -> int:
    return sum(row(b, mat, first, last) for first, last in ROWS)


if __name__ == "__main__":
    class Fake:
        def __init__(self): self.v, self.f = [], []
        def add_verts(self, v): self.v.append(v); return sum(map(len, self.v[:-1]))
        def face(self, q, mat, uv): self.f.append(q)
    fake = Fake()
    assert row(fake, None, 0, 20, [[s, s, 0.0, 10.0] for s in range(0, 21, 2)]) == 11
    every = np.vstack(fake.v)
    assert np.isclose(every[:, 1].min(), LEFT_M - 0.3) and np.isclose(every[:, 2].max(), 10.65) and len(fake.f) == 11 * 9
    print("ok", barriers(Fake(), None), "barriers on the line")
