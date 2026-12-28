"""Ivy hanging over the tops of the open-air walls, where the cab film shows it.

build_open_air_walls.py calls ivy() for each wall. Each clump is one draped sheet: it starts on the wall's cap, humps
over the edge and hangs down the face, thickest near the top, with a ragged fringe standing along its crest. The
picture is data/above_ground/tex/ivy.png, drawn by pipeline/drawn_nature.py and shared with the Glen Park cut.

RUNS were read by eye from the 2160p cab film (Tunnel Vision, Millbrae to Richmond) at 779 to 785 s and 1080 to
1093 s, with the places from its track log: good to about 5 m along the line and 0.5 m in depth. The lumps are drawn.
"""
from __future__ import annotations

import numpy as np

# wall side, s from, s to, how far the longest runners hang below the wall's top, how far the clump stands out
RUNS = (
    ("left", -3921.0, -3892.0, 0.9, 0.2),   # thin and patchy, with bare wall between
    ("left", -3886.0, -3874.0, 1.3, 0.25),
    ("left", -3866.0, -3852.0, 1.2, 0.25),
    ("right", -3815.0, -3780.0, 2.0, 0.45),  # over the stained wall toward our mouth (13:06.4)
    ("left", -289.0, -268.0, 1.6, 0.45),
    ("left", -232.0, -206.0, 2.6, 0.6),     # the two big clumps on the curve
    ("left", -202.0, -180.0, 3.2, 0.6),
    ("left", -147.0, -134.0, 2.6, 0.5),
    ("left", -97.0, -72.5, 3.6, 0.7),       # down to the corner of the tunnel mouth
)
TILE_M = (6.0, 3.0)  # what ivy.png covers, as data/above_ground/tex's tiles_m
STEP_M, TAPER_M = 0.75, 4.0  # one lump of the outline; a clump thins out over this length at each end
CREST_M, FRINGE_M, BACK_M = 0.35, 0.45, 0.35  # the hump over the wall's top, the fringe over that, how far back on the cap it starts
FACE_M = 0.05  # the nearest it comes to the wall's face
# Down the sheet: how far out (share of the clump's), and how far down (share of its hang)
SHEET = ((0.75, 0.0), (1.0, 0.25), (0.8, 0.6), (0.3, 1.0))


def lumps(n: int, seed: int, least: float) -> np.ndarray:
    """n values between least and 1 that wander from one to the next."""
    noise = np.random.default_rng(seed).uniform(0, 1, n + 6)
    smooth = np.convolve(noise, np.array([1, 3, 5, 6, 5, 3, 1]) / 24, "valid")
    return least + (1 - least) * (smooth - smooth.min()) / max(np.ptp(smooth), 1e-9)


def ivy(b, side: str, s: np.ndarray, xy: np.ndarray, top: np.ndarray, away: np.ndarray, mat, runs=RUNS) -> None:
    """The clumps on one wall, whose points stand at s with their tops at `top`; away is the side away from the track.
    A run may say how high it piles up on the wall, after how far it stands out; CREST_M if it does not."""
    for seed, (on, s0, s1, hang, out, *pile) in enumerate(runs):
        s0, s1 = max(s0, s[0]), min(s1, s[-1])
        if on != side or s1 - s0 < 2 * STEP_M:
            continue
        at = np.linspace(s0, s1, int((s1 - s0) / STEP_M) + 1)
        n = len(at)
        x, y, z = (np.interp(at, s, v) for v in (xy[:, 0], xy[:, 1], top))
        back = np.column_stack([np.interp(at, s, away[:, k]) for k in (0, 1)])
        thin = np.clip(np.minimum(at - at[0], at[-1] - at) / TAPER_M, 0.2, 1.0) ** 0.7
        down = hang * thin * lumps(n, 10 * seed, 0.45)
        crest = (pile[0] if pile else CREST_M) * thin * lumps(n, 10 * seed + 1, 0.4)
        rows = [(-BACK_M, z, 0.0 * z)]  # metres toward the track, height, metres down the sheet
        for k, (share, low) in enumerate(SHEET):
            toward = FACE_M + out * share * thin * lumps(n, 10 * seed + 2 + k, 0.5)
            rows.append((toward, z + crest - low * (down + crest), low * (down + crest) + BACK_M))
        length = rows[-1][2]
        first = b.add_verts(np.vstack([np.column_stack([x - t * back[:, 0], y - t * back[:, 1], h]) for t, h, _ in rows]))
        u = at / TILE_M[0]
        for r in range(len(rows) - 1):
            v = [(length - rows[q][2]) / np.maximum(TILE_M[1], length) for q in (r + 1, r)]  # the ragged foot of the picture at the sheet's foot
            for i in range(n - 1):
                low, high = first + (r + 1) * n + i, first + r * n + i
                b.face([low, low + 1, high + 1, high], mat, [(u[i], v[0][i]), (u[i + 1], v[0][i + 1]), (u[i + 1], v[1][i + 1]), (u[i], v[1][i])])
        # the fringe: the picture's ragged foot turned up, so the crest has leaves against the sky
        t, h, _ = rows[1]
        foot = np.column_stack([x - t * back[:, 0], y - t * back[:, 1], h - 0.1])
        tip = foot + np.column_stack([0 * h, 0 * h, 0.1 + FRINGE_M * thin])
        first = b.add_verts(np.vstack([foot, tip]))
        for i in range(n - 1):
            b.face([first + i, first + i + 1, first + n + i + 1, first + n + i], mat,
                   [(u[i] + 0.37, 0.33), (u[i + 1] + 0.37, 0.33), (u[i + 1] + 0.37, 0.08), (u[i] + 0.37, 0.08)])


def check() -> None:
    """On a straight wall 6 m tall beside a track on its left, every clump hangs on the track's side and over the rail."""
    class Sink:
        def __init__(self) -> None:
            self.verts, self.faces, self.count = [], [], 0

        def add_verts(self, v: np.ndarray) -> int:
            self.verts.append(v)
            self.count += len(v)
            return self.count - len(v)

        def face(self, corners, mat, uv) -> None:
            assert all(0.0 <= v <= 1.0 for _, v in uv), uv
            self.faces.append(corners)

    b, s = Sink(), np.arange(-300.0, -60.0, 2.0)
    m = len(s)
    ivy(b, "left", s, np.column_stack([s, np.zeros(m)]), np.full(m, 6.0), np.tile([0.0, 1.0], (m, 1)), None)
    v = np.vstack(b.verts)
    assert b.faces and max(map(max, b.faces)) < b.count
    assert v[:, 1].min() >= -(FACE_M + max(r[4] for r in RUNS)) - 1e-9 and v[:, 1].max() <= BACK_M + 1e-9, "toward the track at most the clump's depth"
    assert v[:, 2].min() > 6.0 - max(r[3] for r in RUNS) - 1e-9 and v[:, 2].max() < 6.0 + CREST_M + FRINGE_M + 1e-9
    empty = Sink()
    ivy(empty, "right", s, np.column_stack([s, np.zeros(m)]), np.full(m, 6.0), np.tile([0.0, -1.0], (m, 1)), None)
    assert not empty.faces, "nothing on the other wall"


if __name__ == "__main__":
    check()
    print("checks pass")
