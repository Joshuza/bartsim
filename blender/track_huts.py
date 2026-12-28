"""BART's closed equipment huts beside the track that the map calls roofs (building=roof), so pipeline/open_roofs.py would
put them on posts.

way 389832895, north of SFO at s -14156: cream walls, a very low gable roof along its length, two white vents on the ridge
and two lamps high on the wall toward the track, seen in the Tunnel Vision cab film from 182 to 183 s (looked at only).
Its outline is the map's (OpenStreetMap, ODbL) and its height is the lidar's: 3.6 to 3.8 m over the ground, flat inside
the outline. The sizes of the vents and lamps are read from the film by eye."""
from __future__ import annotations

import numpy as np

HUTS = {389832895: 3.7}  # way: the ridge over the ground, metres
RISE, SUNK = 0.2, 0.3
CREAM, WHITE, LAMP, SHADE = (255, 246, 226), (255, 255, 255), (255, 190, 20), (90, 80, 70)
VENT_R, VENT_H, VENT_SIDES = 0.38, 0.75, 8
PLAIN = [(0.0, 0.0)] * 4


def draw(out, ring: np.ndarray, base: float, high: float, track: np.ndarray) -> None:  # noqa: ANN001
    """One hut on a four-cornered outline, given counterclockwise. out.add(points, uv, rgb) takes its faces; track: a point on the track side."""
    assert len(ring) == 4, "a hut has four corners"
    if np.hypot(*(ring[1] - ring[0])) < np.hypot(*(ring[2] - ring[1])):
        ring = np.roll(ring, -1, axis=0)  # the first side is a long one
    a, b, c, d = ring
    low, eave, top = base - SUNK, base + high - RISE, base + high
    ends = (a + d) / 2, (b + c) / 2
    for p, q in ((a, b), (b, c), (c, d), (d, a)):
        out.add([(*p, low), (*q, low), (*q, eave), (*p, eave)], PLAIN, CREAM)
    out.add([(*b, eave), (*c, eave), (*ends[1], top)], PLAIN[:3], CREAM)
    out.add([(*d, eave), (*a, eave), (*ends[0], top)], PLAIN[:3], CREAM)
    out.add([(*a, eave), (*b, eave), (*ends[1], top), (*ends[0], top)], PLAIN, WHITE)
    out.add([(*c, eave), (*d, eave), (*ends[0], top), (*ends[1], top)], PLAIN, WHITE)
    for share in (0.3, 0.62):
        vent(out, ends[0] + (ends[1] - ends[0]) * share, top - 0.05)
    p, q = (a, b) if np.hypot(*((a + b) / 2 - track)) < np.hypot(*((c + d) / 2 - track)) else (c, d)
    along = (q - p) / np.hypot(*(q - p))
    for share in (0.12, 0.8):
        lamp(out, p + (q - p) * share, along, eave - 0.45)


def vent(out, at: np.ndarray, foot: float) -> None:  # noqa: ANN001
    turn = 2 * np.pi * np.arange(VENT_SIDES) / VENT_SIDES
    way = np.column_stack([np.cos(turn), np.sin(turn)])
    under, over = at + way * VENT_R, at + way * VENT_R * 0.8
    for k in range(VENT_SIDES):
        n = (k + 1) % VENT_SIDES
        out.add([(*under[k], foot), (*under[n], foot), (*over[n], foot + VENT_H), (*over[k], foot + VENT_H)], PLAIN, WHITE)
    out.add([(*p, foot + VENT_H) for p in over], [(0.0, 0.0)] * VENT_SIDES, WHITE)


def lamp(out, at: np.ndarray, along: np.ndarray, foot: float) -> None:  # noqa: ANN001
    """A yellow lamp under a dark hood, standing 0.2 m out from the wall."""
    away = np.array([along[1], -along[0]]) * 0.2
    for z0, z1, rgb in ((foot, foot + 0.2, LAMP), (foot + 0.2, foot + 0.32, SHADE)):
        ring = [at - along * 0.18, at - along * 0.18 + away, at + along * 0.18 + away, at + along * 0.18]
        for p, q in zip(ring[:3], ring[1:]):
            out.add([(*p, z0), (*q, z0), (*q, z1), (*p, z1)], PLAIN, rgb)
        out.add([(*p, z1) for p in ring], PLAIN, rgb)
        out.add([(*p, z0) for p in ring[::-1]], PLAIN, rgb)


def check() -> None:
    faces = []
    taker = type("Out", (), {"add": lambda self, points, uv, rgb: faces.append(np.array(points, float))})()
    draw(taker, np.array([[0, 0], [5, 0], [5, 11], [0, 11]], float), 0.0, 3.7, np.array([20.0, 5.0]))
    volume = sum(np.dot(f[0], np.cross(f[k], f[k + 1])) / 6 for f in faces for k in range(1, len(f) - 1))
    assert volume > 0.9 * 5 * 11 * 3.7, "every face looks out"
    lamps = [f for f in faces if f[:, 0].max() > 5.15]
    assert lamps and not any(f[:, 0].min() < -0.05 for f in faces), "the lamps are on the side toward the track"


if __name__ == "__main__":
    check()
    print("track_huts: ok")
