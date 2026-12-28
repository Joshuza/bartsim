"""What the tall wall on the right from Colma to Daly City carries: a handrail over its ledge, a fluted upper band
standing a little proud above a joint, and along that joint a conduit with lamps under it.

Read off the film (Tunnel Vision, 749 to 818 s) every 40 to 50 m, against the 1.676 m gauge: the camera stands 1.9 m
over the rail, and beside it at s -4080 the handrail runs 1.1 m over the ledge.
The flutes are 0.12 to 0.15 m apart and the lamps 13 to 14 m. How far things stand off the wall and how thick they are
is ASSUMED by eye. Everything here is drawn with the wall's and the fence rail's own materials, so it adds no draw calls.
"""
import numpy as np

FLUTED = ((-4511.0, -4450.0), (-4082.0, -3984.0), (-3953.0, -3779.0), (-3593.0, -3425.0))  # [FILM] s of the fluted band
CONDUIT = ((-4523.0, -4300.0), (-3915.0, -3779.0), (-3593.0, -3585.0))
JOINT_M = 3.95       # the joint, over the rail: in the film camera's place it then falls on the film's (s -4490, -4080, -3510)
BAND_MIN_M = 0.6     # no band where less than this is left above the joint
PROUD_M = 0.05
GROOVE_M = 0.06      # the dark line under the band
# Added to u, whole repeats of the picture: sim/src/builtWear.js draws flutes where u is below 0 and shade where it is below -100.
FLUTED_U, GROOVE_U = -64.0, -128.0
HANDRAIL_M, HANDRAIL_OFF_M, HANDRAIL_T = 1.07, 0.09, 0.05
BRACKET_EVERY = 2    # wall points, 2 m apart
CONDUIT_T, LAMP_EVERY_M, LAMP = 0.07, 13.7, (1.2, 0.16, 0.11)  # the lamp's length, depth and height
LAMP_UNDER_M = 0.35  # under the conduit
# [FILM] The thin conduit and the thick pipe on the wall from Colma station to the short tunnel: from s, to s,
# height over the rail, thickness, and how far apart its couplings are. The film at s -4850, -4700 and -4680.
PIPES = ((-4875.0, -4668.4, 1.62, 0.05, None), (-4717.0, -4668.4, 3.3, 0.24, 3.05))
PIPE_GREY = (0.30, 0.31, 0.32)  # linear, by eye from the film
PIPE_OFF_M, COUPLING_M, COUPLING_T = 0.09, 0.16, 1.15  # off the wall; a coupling's length, and its thickness in pipes
BRACKET_M = (0.09, 0.07)  # the steel under the thick pipe at each coupling, along the track and up
# The building front in the wall by the Colma tunnel: the picture's sides along the track, its height, and how
# far its foot is over the rail, on the ledge. pipeline/colma_wall_front.py draws it from these numbers.
FRONT_S, FRONT_TALL_M, FRONT_FOOT_M = (-3604.6, -3593.4), 4.8, 0.15
FRONT_OFF_M = 0.03
FRONT_OPENINGS = {  # [FILM] from s, to s, and from what height to what height over the ledge
    "door": (-3595.4, -3593.7, 0.0, 2.1), "recess": (-3597.5, -3595.5, 0.0, 4.6), "small_vent": (-3598.5, -3598.0, 3.2, 3.6),
    "shutter": (-3602.4, -3600.1, 0.0, 3.2), "vent": (-3604.25, -3603.15, 0.8, 1.9)}
LINTEL = (0.07, 0.06)  # how tall the lintel's edge over an opening is, and how far it stands out
RECESS_BARS = (0.35, 0.7, 1.05)  # the railing across the tall recess


def inside(s: np.ndarray, spans) -> np.ndarray:
    return np.any([(s >= a) & (s <= b) for a, b in spans], axis=0)


def pieces(on: np.ndarray) -> list[slice]:
    """The runs of two or more points where `on` holds."""
    edge = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
    return [slice(a, b) for a, b in zip(edge[::2], edge[1::2]) if b - a > 1]


def bar(b, at: np.ndarray, away: np.ndarray, thick: float, mat) -> None:
    """A square bar along the points `at`, open at its ends."""
    h, m = thick / 2, len(at)
    side = np.column_stack([away, np.zeros(m)])
    up = np.array([0.0, 0.0, 1.0])
    first = b.add_verts(np.vstack([at + x * h * side + z * h * up for x, z in ((-1, -1), (-1, 1), (1, 1), (1, -1))]))
    for i in range(m - 1):
        for k in range(4):
            lo, hi = first + k * m + i, first + (k + 1) % 4 * m + i
            b.face([lo, lo + 1, hi + 1, hi], mat, [(0, 0), (1, 0), (1, 1), (0, 1)])


def outward(b, first: int, points: np.ndarray, middle: np.ndarray, q: tuple, mat) -> None:
    """The face q of `points`, turned so that it is seen from outside, away from `middle`."""
    p = points[list(q)]
    if np.cross(p[1] - p[0], p[2] - p[1]) @ (p.mean(0) - middle) < 0:
        q = q[::-1]
    b.face([first + k for k in q], mat, [(0, 0), (1, 0), (1, 1), (0, 1)])


def box(b, middle: np.ndarray, along: np.ndarray, away: np.ndarray, size, mat) -> None:
    """A box on the wall, its length along the track; the side against the wall is left out."""
    a, d, up = np.r_[along, 0] * size[0] / 2, np.r_[away, 0] * size[1] / 2, np.array([0, 0, size[2] / 2])
    p = np.array([middle + x * a + y * d + z * up for y in (-1, 1) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    first = b.add_verts(p)
    for q in ((0, 1, 2, 3), (0, 1, 5, 4), (3, 2, 6, 7), (0, 3, 7, 4), (1, 2, 6, 5)):
        outward(b, first, p, middle, q, mat)


def handrail(b, ledge: dict, up: float, mat, gaps=()) -> None:
    """The rail held off the wall over a ledge (a walk without a railing of its own), on a bracket every few metres, but not across
    the building front's doors or the `gaps` (from s, to s)."""
    p = np.array(ledge["points"], float)
    if "s0" in ledge:
        s = np.linspace(ledge["s0"], ledge["s1"], len(p))
        for r in pieces(~inside(s, (FRONT_S, *gaps))):
            handrail(b, {"points": p[r]}, up, mat)
        return
    away = p[:, 2:4] - p[:, :2]
    away /= np.maximum(np.linalg.norm(away, axis=1, keepdims=True), 1e-9)
    at = np.column_stack([p[:, 2:4] - HANDRAIL_OFF_M * away, p[:, 4] + up + HANDRAIL_M])
    bar(b, at, away, HANDRAIL_T, mat)
    for i in range(0, len(p), BRACKET_EVERY):
        along = np.array([-away[i, 1], away[i, 0]])
        box(b, at[i] + np.r_[away[i] * HANDRAIL_OFF_M / 2, -0.05], along, away[i], (0.04, HANDRAIL_OFF_M, 0.08), mat)


def tube(b, at: np.ndarray, away: np.ndarray, thick: float, mat, sides: int = 6) -> None:
    """A round pipe along the points `at`, open at its ends."""
    m, turn = len(at), 2 * np.pi * np.arange(sides) / sides
    side, up = np.column_stack([away, np.zeros(m)]), np.array([0.0, 0.0, 1.0])
    p = np.vstack([at + thick / 2 * (np.cos(a) * side + np.sin(a) * up) for a in turn])
    first = b.add_verts(p)
    for i in range(m - 1):
        for k in range(sides):
            lo, hi = k * m + i, (k + 1) % sides * m + i
            outward(b, first, p, (at[i] + at[i + 1]) / 2, (lo, lo + 1, hi + 1, hi), mat)


def pipes(b, s: np.ndarray, xy: np.ndarray, rail: np.ndarray, top: np.ndarray, away: np.ndarray, mat) -> None:
    """The pipes that run along the wall at one height, each only where the wall is taller than that."""
    for a, c, up, thick, every in PIPES:
        for r in pieces(inside(s, ((a, c),)) & (top > rail + up + thick)):
            at = np.column_stack([xy - (PIPE_OFF_M + thick / 2) * away, rail + up])[r]
            tube(b, at, away[r], thick, mat, 12 if every else 6)
            for mark in np.arange(s[r][0] + 1, s[r][-1] - 1, every) if every else ():
                i, deep = int(np.abs(s[r] - mark).argmin()), PIPE_OFF_M + thick
                foot = np.array([np.interp(mark + COUPLING_M / 2, s[r], at[:, k]) for k in range(3)]) + np.r_[away[r][i] * PIPE_OFF_M / 2, -(thick * COUPLING_T + BRACKET_M[1]) / 2]
                box(b, foot, np.array([-away[r][i, 1], away[r][i, 0]]), away[r][i], (BRACKET_M[0], deep, BRACKET_M[1]), mat)
                on = np.array([[np.interp(m, s[r], at[:, k]) for k in range(3)] for m in (mark, mark + COUPLING_M)])
                tube(b, on, away[r][[int(np.abs(s[r] - mark).argmin())] * 2], thick * COUPLING_T, mat, 12)


def front(b, s: np.ndarray, xy: np.ndarray, rail: np.ndarray, away: np.ndarray, mat, steel) -> None:
    """The doors, shutter and vents of the building front, as one picture just off the wall, with real lintels and a railing."""
    if not s[0] < FRONT_S[0] < FRONT_S[1] < s[-1]:
        return
    at = np.r_[FRONT_S[0], s[(s > FRONT_S[0]) & (s < FRONT_S[1])], FRONT_S[1]]
    face = xy - FRONT_OFF_M * away
    line = np.column_stack([np.interp(at, s, face[:, 0]), np.interp(at, s, face[:, 1]), np.interp(at, s, rail) + FRONT_FOOT_M])
    n = len(at)
    first = b.add_verts(np.vstack([line, line + [0, 0, FRONT_TALL_M]]))
    u = (FRONT_S[1] - at) / (FRONT_S[1] - FRONT_S[0])  # from the track the picture's left side is the one toward Daly City
    for i in range(n - 1):
        b.face([first + i, first + i + 1, first + n + i + 1, first + n + i], mat, [(u[i], 0), (u[i + 1], 0), (u[i + 1], 1), (u[i], 1)])

    def on_wall(mark: float, up: float, out: float) -> np.ndarray:
        """The point at s `mark`, `up` over the ledge and `out` in front of the picture."""
        i = int(np.abs(s - mark).argmin())
        return np.r_[[np.interp(mark, at, line[:, k]) for k in (0, 1)] - out * away[i], np.interp(mark, at, line[:, 2]) + up]

    near = int(np.abs(s - np.mean(FRONT_S)).argmin())
    off, along = away[near], np.array([-away[near, 1], away[near, 0]])
    for name in ("door", "recess", "shutter"):
        a, c, _, high = FRONT_OPENINGS[name]
        box(b, on_wall((a + c) / 2, high + LINTEL[0] / 2, LINTEL[1] / 2), along, off, (c - a + 0.12, LINTEL[1], LINTEL[0]), steel)
    a, c = FRONT_OPENINGS["recess"][:2]
    for up in RECESS_BARS:
        tube(b, np.array([on_wall(a, up, 0.06), on_wall(c, up, 0.06)]), np.array([off, off]), 0.045, steel)
    for mark in (a + 0.05, (a + c) / 2, c - 0.05):
        box(b, on_wall(mark, RECESS_BARS[-1] / 2, 0.06), along, off, (0.045, 0.045, RECESS_BARS[-1]), steel)


def band_and_lamps(b, s: np.ndarray, xy: np.ndarray, joint: np.ndarray, top: np.ndarray, away: np.ndarray, u: np.ndarray,
                   down_m: float, concrete, metal) -> None:
    """The fluted band from the joint to the wall's top, and the conduit and lamps along the joint."""
    m = len(s)
    front, back, foot = xy - PROUD_M * away, xy - 0.01 * away, joint + GROOVE_M
    for r in pieces(inside(s, FLUTED) & (top - joint > BAND_MIN_M)):
        n = r.stop - r.start
        rows = [np.column_stack([q[r], z[r]]) for q, z in ((back, joint), (back, foot), (front, foot), (front, top), (xy, top))]
        first = b.add_verts(np.vstack(rows))
        v = 1 - (top - joint)[r] / down_m
        at = [(u[r], v)] * 3 + [(u[r], np.ones(n))] * 2
        for i in range(n - 1):
            for k, shift in enumerate((GROOVE_U, GROOVE_U, FLUTED_U, 0.0)):  # the groove, the lip over it, the band's face, and its top back to the wall's
                lo, hi = first + k * n + i, first + (k + 1) * n + i
                b.face([lo, lo + 1, hi + 1, hi], concrete,
                       [(at[q][0][j] + shift, at[q][1][j]) for q, j in ((k, i), (k, i + 1), (k + 1, i + 1), (k + 1, i))])
    for r in pieces(inside(s, CONDUIT) & (top > joint)):
        at = np.column_stack([xy - (PROUD_M + CONDUIT_T / 2) * away, joint - CONDUIT_T])[r]
        bar(b, at, away[r], CONDUIT_T, metal)
    for mark in np.arange(np.ceil(s[0] / LAMP_EVERY_M) * LAMP_EVERY_M, s[-1], LAMP_EVERY_M):
        i = int(np.abs(s - mark).argmin())
        if inside(s[i:i + 1], CONDUIT)[0] and top[i] > joint[i] and 0 < i < m - 1:
            box(b, np.r_[xy[i] - LAMP[1] / 2 * away[i], joint[i] - LAMP_UNDER_M], np.array([-away[i, 1], away[i, 0]]), away[i], LAMP, metal)
