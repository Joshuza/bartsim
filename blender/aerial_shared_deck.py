"""The one concrete deck that carries both tracks over the SFO wye's south curve, for build_red_aerial.py.

[LIDAR] USGS 3DEP surface: a single deck about 10 m wide from the junction to the ground, flat between the tracks.
[CABCAM] BART's 2025 ride "Red Line from Millbrae to Richmond" (yYVpPqd66FA, video 11 to 17 s): a solid wall about 1 m
over the rails on both sides of the curve. Nearer the station the wall on the right is low, with a four-bar railing on it.
The deck's depth and its sloping sides are the other SFO troughs' (build_red_aerial.py).
"""
import math

import numpy as np

from build_west_oakland import Builder

INNER, WALL_T, WALL_UP, LOW_UP = 2.2, 0.25, 1.0, 0.45  # from a track's centre to the wall, its thickness, its top over the rail
RAILING_FROM = -16330.0  # [CABCAM] from here to the station the right wall is low and carries the railing
JOINS_FROM = -16302.0  # from here to the junction the deck runs on sideways into the main line's: the gap is under 1 m
STEP_M = 2.0
BARS_UP, BAR, POST_EVERY = (0.70, 0.95, 1.20, 1.45), 0.05, 2.5  # the railing of build_red_aerial.py
HAIR = 0.004  # where the main line's deck lies beside or under this one, ours is this much lower, so the two do not flicker


def off_at(track, beside, s: float, reach: float = 30.0) -> float | None:
    """Metres left of track at s to the track beside it, None where that is not there."""
    t, left, _ = track.frame(s)
    rel = beside.pos(beside.s) - track.pos(s)
    near = np.flatnonzero((np.abs(rel @ t) < 1.6) & (np.abs(rel @ left) < reach))
    return float(rel[near[np.abs(rel[near] @ t).argmin()]] @ left) if len(near) else None


def outline(s: float, second: float, main: float | None, floor: float, knee: float, soffit: float, half: float) -> list[tuple[float, float]]:
    """The deck across the track at s as (left, up), from the right wall's foot round underneath and back over the top."""
    out, top = INNER + WALL_T, floor - (HAIR if s > JOINS_FROM else 0.0)
    right_up = LOW_UP if s > RAILING_FROM else WALL_UP
    left = second + out
    if s > JOINS_FROM:  # flat on the left, up to the main line's deck
        left = max(left, (main if main is not None else 0.0) - INNER)
        far = [(left, knee), (left, top)]
    else:
        far = [(left, knee), (left, WALL_UP), (left - WALL_T, WALL_UP), (left - WALL_T, top)]
    return [(-INNER, top), (-INNER, right_up), (-out, right_up), (-out, knee), (-half, soffit), (max(second, 0.0) + half, soffit), *far, (-INNER, top)]


def shared_deck(b: Builder, second, main, a: float, c: float, shape: dict) -> None:
    """The deck from a to c along b.track. shape: floor, knee, soffit and half of the troughs it meets."""
    cuts = [a, *[x for x in (RAILING_FROM, JOINS_FROM) if a < x < c], c]
    for u, v in zip(cuts, cuts[1:]):
        inside = (u + v) / 2  # which side of a cut this piece is on
        at = np.unique(np.r_[np.arange(u, v, STEP_M), v])
        rings, uvs = [], []
        for s in at:
            s_kind = min(max(s, u + 1e-6), v - 1e-6) if len(at) > 1 else inside
            ring = np.array(outline(s_kind, off_at(b.track, second, s) or 0.0, off_at(b.track, main, s), **shape))
            _, left, _ = b.track.frame(s)
            rings.append(b.track.pos(s) + ring[:, :1] * np.array([left[0], left[1], 0.0]) + ring[:, 1:] * np.array([0, 0, 1.0]))
            along = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(ring, axis=0), axis=1))]
            uvs.append(np.column_stack([np.full(len(ring), s / 3.0), along]))
        k = len(rings[0])
        faces = [(i * k + j, i * k + j + 1, (i + 1) * k + j + 1, (i + 1) * k + j) for i in range(len(at) - 1) for j in range(k - 1)]
        b.add("board", np.vstack(rings), faces, np.vstack(uvs))
        for ring, way in ((rings[0], 1), (rings[-1], -1)):  # the two ends
            b.add("board", ring[:-1][::way], [tuple(range(k - 1))], np.column_stack([np.arange(k - 1), ring[:-1, 2]])[::way] / 3.0)


def right_railing(b: Builder, a: float, c: float) -> None:
    """[CABCAM] Four bars on posts along the low wall on the right."""
    a, l, h = max(a, RAILING_FROM), -INNER - WALL_T / 2, BAR / 2
    if c - a < POST_EVERY:
        return
    for u in BARS_UP:
        b.sweep("bar", a, c, [(l - h, u - h), (l - h, u + h), (l + h, u + h), (l + h, u - h)], (2.0, 0.1))
    for s in np.arange(math.ceil(a / POST_EVERY) * POST_EVERY, c, POST_EVERY):
        b.block("bar", s, (l - h, l + h), (LOW_UP, BARS_UP[-1] + h), 0.06)
