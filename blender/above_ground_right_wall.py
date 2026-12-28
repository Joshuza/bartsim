"""The right-hand wall of the open cut north of Balboa Park, read from the cab film.

Four cable pipes run along it, two thin ones over two thick ones, held to it by grey clamps. Going north they follow the
wall at about 2 m over the rail, drop into the ground where the wall stops, come back at 1 m, and climb to 3 m under
the bridge at s 1250. The heights are measured on stills of the 2160p cab film (Tunnel Vision, Millbrae to Richmond)
at s 800, 1000, 1200, 1300, 1350 and 1450, with the camera's height and side found from the rails' known gauge: good
to about 0.3 m. The lidar has the wall's line wavering by up to a metre and its top too low, because its ground grid
rounds off a thin wall; the film shows one straight wall, so straighten() lays it on a few long lines.
"""
from __future__ import annotations

import math

import numpy as np

# s along the track, how far right of our track's centre the face stands, its top over the rail
FACE = (
    ((984.0, -3.1, 3.9), (1064.0, -3.2, 4.2)),
    ((1190.0, -3.4, 5.9), (1262.0, -3.3, 6.0), (1320.0, -3.55, 5.0), (1400.0, -3.8, 4.2), (1440.0, -3.8, 4.4), (1460.0, -3.5, 4.5)),
)
BLEND_M = 8.0  # the lidar's wall goes over into the straight one along this length at each end
# s along the track, the lowest pipe's middle over the rail
PIPES = (
    ((790.0, 2.1), (822.0, 1.9)),
    ((986.0, 1.0), (1078.0, 1.0)),
    ((1183.0, 1.1), (1205.0, 1.5), (1255.0, 2.9), (1350.0, 3.0), (1450.0, 3.3), (1466.0, 3.3)),
)
BUNDLE = ((0.0, 0.08), (0.38, 0.08), (0.62, 0.029), (0.8, 0.029))  # each pipe's height over the lowest, and its radius, measured at s 1300 and 1350
SIDES, SPAN_M = 8, 4.0  # a pipe's cross-section, and the length of one straight piece
LENGTH_M = 3.05  # a 10 ft length of conduit: the pipes have a clamp this often
OUT_M = 0.12  # from the wall's face to the pipes' middle
BURIED_M, BEND_M = -0.7, 1.5  # where the wall stops the pipes go down to this height over the rail, within this length
CLAMP_M, CLAMP_PROUD_M = 0.05, 0.02  # a clamp's width, and how far it stands out from its pipe: a pipe is straight for SPAN_M, a bend is not


def straighten(plan: dict) -> dict:
    """The plan with the right wall's face and top on FACE's lines. The land beside it moves with the face."""
    s, l, z = plan["s"], plan["l"].copy(), plan["z"].copy()
    face, top = plan["wall_lR"].copy(), plan["wall_topR"].copy()
    kinds = plan["kind"][0]
    cap = int(np.flatnonzero(kinds == 1)[0])
    floor = np.flatnonzero(kinds == 3)
    for line in FACE:
        at, to_l, to_top = np.array(line).T
        for i in np.flatnonzero((s >= at[0]) & (s <= at[-1]) & np.isfinite(top)):
            share = min(1.0, (s[i] - at[0]) / BLEND_M, (at[-1] - s[i]) / BLEND_M)
            moved = share * (np.interp(s[i], at, to_l) - face[i])
            face[i] += moved
            top[i] += share * (np.interp(s[i], at, to_top) - top[i])
            l[i, :cap + 2] += moved
            l[i, floor] = np.linspace(face[i], l[i, floor[-1]], len(floor))
            z[i, cap] = plan["rail"][i] + top[i]
            z[i, cap - 1] = max(z[i, cap - 1], z[i, cap])
    return {**plan, "l": l, "z": z, "wall_lR": face, "wall_topR": top}


def ring(radius: float, up: float) -> list[tuple[float, float]]:
    turn = -2 * math.pi * np.arange(SIDES) / SIDES  # over the top from right to left, so sweep()'s faces look outward
    return [(OUT_M + radius * math.cos(a), up + radius * math.sin(a)) for a in turn]


def stations(run: tuple, bends: tuple[bool, bool]) -> tuple[np.ndarray, np.ndarray]:
    """Where a run's pipes are drawn, and the lowest pipe's height there."""
    at, up = np.array(run).T
    s = np.union1d(np.arange(at[0], at[-1], SPAN_M), at)
    u = np.interp(s, at, up)
    if bends[0]:
        s, u = np.r_[s[0] - BEND_M, s], np.r_[BURIED_M, u]
    if bends[1]:
        s, u = np.r_[s, s[-1] + BEND_M], np.r_[u, BURIED_M]
    return s, u


def pipes(b, plan: dict, track, sweep, s_from: float, s_to: float, dark, steel) -> None:
    """The pipes and their clamps between two places. sweep is build_above_ground.py's."""
    def lay(at: np.ndarray, s: np.ndarray, low: np.ndarray, outline: list, mat) -> None:
        """An outline along `at`, on the straight pieces between the pipes' stations s."""
        line = [np.interp(at, s, v) for v in (np.interp(s, plan["s"], plan["wall_lR"]), np.interp(s, plan["s"], plan["rail"]) + low)]
        sweep(b, track, at, *line, outline, mat, closed=True)

    for k, run in enumerate(PIPES):
        s, low = stations(run, (k > 0, k < len(PIPES) - 1))  # the first comes out of a tunnel and the last goes into one
        here = np.flatnonzero((s[:-1] >= s_from) & (s[:-1] < s_to))
        if not len(here):
            continue
        part = slice(here[0], here[-1] + 2)
        for up, radius in BUNDLE:
            lay(s[part], s, low, ring(radius, up), dark)
        for joint in np.arange(run[0][0] + 1, run[-1][0] - 1, LENGTH_M):
            if not s_from <= joint < s_to:
                continue
            ends = joint + np.array([0, CLAMP_M])
            for up, radius in BUNDLE:
                lay(ends, s, low, ring(radius + CLAMP_PROUD_M, up), steel)


def check() -> None:
    s, u = stations(PIPES[1], (True, True))
    assert np.all(np.diff(s) > 0) and u[0] == u[-1] == BURIED_M and abs(u[5] - 1.0) < 1e-9
    top = BUNDLE[-1][0] + BUNDLE[-1][1]
    for run, line in ((PIPES[1], FACE[0]), (PIPES[2], FACE[1])):  # the bundle stays on the wall
        at = np.arange(max(run[0][0], line[0][0]), min(run[-1][0], line[-1][0]))
        assert np.all(np.interp(at, *np.array(run).T) + top < np.interp(at, *np.array(line).T[[0, 2]]))
    print("above_ground_right_wall: ok")


if __name__ == "__main__":
    check()
