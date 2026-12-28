"""The Bay Bridge for the skyline. Built by landmarks_west.py.

Where the towers, piers and decks stand comes from OpenStreetMap (ODbL), turned into the sim's metres. The west
span's towers are 160 m (526 ft) tall, its main spans 704 m (2,310 ft) and its side spans 354 m: Wikipedia and
structurae.net. The east span's tower is 160 m (525 ft), its main span 385 m: Structure magazine, October 2007.
Heights of the decks above the water are ASSUMED from photos, with ships' clearance of about 60 m.
"""
from __future__ import annotations

import math

import numpy as np

from landmark_kit import CONCRETE, landmark, mix, rect

SEEN_M = 15000
SILVER, WHITE_STEEL, PALE = (0.40, 0.42, 0.43), (0.66, 0.67, 0.66), (0.52, 0.51, 0.48)

# The west span, in the sim's metres: San Francisco end, two towers, the anchorage, two towers, the island.
WEST = np.array([(3951, 5503), (4120.7, 5705.3), (4352.3, 5977.2), (4808.5, 6513.9), (5054.2, 6802.7), (5299.3, 7091.0), (5755.9, 7627.6), (5988, 7898)])
WEST_DECK = [52, 57, 62, 66, 67, 66, 62, 58]   # the lower deck's height at each
# The east span: both decks' middle lines, from the island to the Oakland shore.
WESTBOUND = [(6512, 8537), (6589, 8600), (7049, 8932), (7147, 8996), (7250, 9050), (7359, 9092), (7471, 9123), (7528, 9134), (9001, 9405), (9116, 9423), (9347, 9454), (9471, 9466)]
EASTBOUND = [(6545, 8515), (6602, 8558), (7123, 8932), (7186, 8970), (7250, 9004), (7317, 9032), (7386, 9057), (7456, 9076), (8259, 9226), (9072, 9374), (9217, 9397), (9474, 9427)]


def cable(p, q, low: float | None, steps: int) -> list:
    """Points of a hanging cable from p to q. low: the height at its middle; None for nearly straight."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    dip = 0.0 if low is None else (p[2] + q[2]) / 2 - low
    return [p + (q - p) * t - np.array([0, 0, 4 * dip * t * (1 - t)]) for t in np.linspace(0, 1, steps + 1)]


@landmark("bay_bridge_west", refs=["https://commons.wikimedia.org/wiki/File:San_Francisco_skyline_viewed_from_the_port_of_Oakland.JPG",
                                   "https://en.wikipedia.org/wiki/San_Francisco%E2%80%93Oakland_Bay_Bridge", "https://structurae.net/structures/san-francisco-oakland-bay-bridge-west"],
          near_m=1200, show_m=SEEN_M, hide=False)
def bay_bridge_west(m):
    at = WEST - m.site.at
    way = (at[-1] - at[0]) / np.linalg.norm(at[-1] - at[0])
    side = np.array([way[1], -way[0]])
    half, deep, top = 10.6, 10.0, 158.0  # half the 66 ft roadway and its trusses; the trusses' depth; the towers' tops
    piece = 18.0 if m.near else 120.0
    for a, b, za, zb in zip(at, at[1:], WEST_DECK, WEST_DECK[1:]):
        n = max(1, round(np.linalg.norm(b - a) / piece))
        for k in range(n):
            p, q = (np.array([*(a + (b - a) * t), za + (zb - za) * t]) for t in (k / n, (k + 1) / n))
            deck(m, p, q, side, half, deep)
    for i in (2, 3, 5, 6):
        west_tower(m, at[i], side, way, half, top)
    for start, end, low in ((1, 2, None), (2, 3, 78), (3, 4, None), (4, 5, None), (5, 6, 78), (6, 7, None)):
        for s in (-1, 1):
            ends = [np.array([*(at[i] + side * half * s), top if i in (2, 3, 5, 6) else WEST_DECK[i] + 10]) for i in (start, end)]
            pts = cable(*ends, low or (ends[0][2] + ends[1][2]) / 2 - 14, 24 if m.near else 10)
            m.tube(pts, 0.45 if m.near else 0.9, SILVER, sides=6 if m.near else 3)
            hang = np.linspace(0, 1, round(np.linalg.norm(at[end] - at[start]) / (18 if m.near else 60)) + 1)[1:-1]
            for t in hang:
                z = np.interp(t, np.linspace(0, 1, len(pts)), [p[2] for p in pts])
                floor = WEST_DECK[start] + (WEST_DECK[end] - WEST_DECK[start]) * t + deep
                x, y = ends[0][:2] + (ends[1][:2] - ends[0][:2]) * t
                if z > floor + 1:
                    m.beam((x, y, floor), (x, y, z), 0.16 if m.near else 0.4, SILVER)
    c, turn = at[4], math.degrees(math.atan2(way[1], way[0]))
    m.block(rect(56, 28, c, turn), -4, 30, PALE)     # the centre anchorage, one huge block of concrete
    m.block(rect(44, 25, c, turn), 30, 64, PALE)
    for i in (0, 1, 7):
        m.block(rect(12, 24, at[i], turn), -4, WEST_DECK[i], PALE)


def deck(m, p, q, side, half: float, deep: float) -> None:
    """One piece of the double-deck roadway: two floors and the trusses at its sides."""
    up, s = np.array([0, 0, 1.0]), np.array([*side, 0.0])
    for z, thick in ((0.0, 1.6), (deep - 1.6, 1.6)):
        corners = [(p - s * half, q - s * half), (p + s * half, q + s * half)]
        (a, b), (c, d) = [(u + up * z, v + up * z) for u, v in corners]
        t = up * thick
        m.quad("matte", [c + t, d + t, b + t, a + t], (0.16, 0.16, 0.16))
        m.quad("matte", [a, b, d, c], mix(SILVER, (0, 0, 0), 0.4))
        m.quad("matte", [c, d, d + t, c + t], SILVER)
        m.quad("matte", [b, a, a + t, b + t], SILVER)
    if m.near:
        for e in (-half, half):
            a, b = p + s * e, q + s * e
            mid = (a + b) / 2
            m.beam(a + up * 1.6, mid + up * (deep - 1.6), 0.7, SILVER)
            m.beam(mid + up * (deep - 1.6), b + up * 1.6, 0.7, SILVER)
            m.beam(a, a + up * deep, 0.5, SILVER)


def west_tower(m, c, side, way, half: float, top: float) -> None:
    """Two steel legs joined by crosses: one pair below the road, two and a half above it."""
    turn = math.degrees(math.atan2(way[1], way[0]))
    m.block(rect(24, 40, c, turn), -4, 9, PALE)
    foot = lambda s, z: np.array([*(c + side * s * (half + 2.2) * (1 - 0.08 * z / top)), z])  # noqa: E731
    for s in (-1, 1):
        m.beam(foot(s, 9), foot(s, top + 2), 3.4, SILVER, "matte", h=6.0)
        m.block(rect(6.5, 4.5, foot(s, top)[:2], turn), top, top + 5, SILVER)
    bays = [12, 34, 58, 80, 106, 132, top - 4]
    for a, b in zip(bays, bays[1:]):
        m.beam(foot(-1, b), foot(1, b), 2.2, SILVER, "matte", h=3.0)
        if a == 58:
            continue  # the roadway passes here
        m.beam(foot(-1, a), foot(1, b), 1.5, SILVER, "matte")
        m.beam(foot(1, a), foot(-1, b), 1.5, SILVER, "matte")


def east_height(x: float) -> float:
    """The east span's roadway above the water: level past the tower, then a long fall to the Oakland shore."""
    return float(np.interp(x, [6500, 7072, 9471], [57, 53, 11]))


@landmark("bay_bridge_east", refs=["https://www.structuremag.org/wp-content/uploads/2014/09/F-SFOB-NaderMaroney-Oct071.pdf", "https://mtc.ca.gov/operations/programs-projects/bridges/san-francisco-oakland-bay-bridge"],
          near_m=1200, show_m=SEEN_M, hide=False,
          hide_more=[[[6756.32, 8686.65], [6772.11, 8698.03], [6764.15, 8709.09], [6748.35, 8697.72]]])  # the far city's plain block for it
def bay_bridge_east(m):
    o = m.site.at
    half, deep = 12.8, 5.5
    for line in (WESTBOUND, EASTBOUND):
        pts = np.array(line, float)
        if not m.near:
            pts = pts[[0, 1, 2, 4, 7, 8, 11]]
        n = np.gradient(pts, axis=0)
        n = np.column_stack([n[:, 1], -n[:, 0]]) / np.linalg.norm(n, axis=1)[:, None]
        rows = []
        for p, s in zip(pts, n):
            z = east_height(p[0])
            c = p - o
            rows.append([(*(c - s * half), z), (*(c + s * half), z), (*(c + s * half), z - 1.6), (*(c + s * half * 0.45), z - deep), (*(c - s * half * 0.45), z - deep), (*(c - s * half), z - 1.6)])
        for a, b in zip(rows, rows[1:]):  # a hull: wide on top, narrow below
            for i in range(6):
                j = (i + 1) % 6
                m.quad("matte", [a[j], b[j], b[i], a[i]], (0.2, 0.2, 0.2) if i == 0 else WHITE_STEEL if a[0][0] + o[0] < 7050 else PALE)
        length = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        for d in np.arange(600, length[-1], 160):  # the long viaduct's piers, 160 m (525 ft) apart
            c = np.array([np.interp(d, length, pts[:, 0]), np.interp(d, length, pts[:, 1])])
            m.block(rect(5.5, 8.0, c - o, 8), -4, east_height(c[0]) - deep + 0.3, PALE)
            m.block(rect(17, 17, c - o, 8), -4, 2.5, PALE)
    suspension(m)


def suspension(m) -> None:
    """The part with the tower: four steel shafts standing together, and one cable that loops round both decks."""
    way = np.array([0.81, 0.586]) / math.hypot(0.81, 0.586)
    side, turn, top = np.array([way[1], -way[0]]), math.degrees(math.atan2(0.586, 0.81)), 160.0
    for a in (-1, 1):
        for b in (-1, 1):
            rings = [(rect(w, w, way * a * g + side * b * g, turn), z) for z, w, g in ((0, 7.0, 4.6), (55, 6.2, 4.1), (top, 4.2, 3.0))]
            m.loft(rings, WHITE_STEEL, smooth=False)
            m.flat(rings[-1][0], top, WHITE_STEEL)
    for z in np.linspace(14, top - 6, 18 if m.near else 5):  # the links between the shafts
        w = np.interp(z, [0, top], [8.5, 5.0])
        m.block(rect(w, w, (0, 0), turn), z, z + 2.5, mix(WHITE_STEEL, (0, 0, 0), 0.2), under=True)
    m.block(rect(28, 28, (0, 0), turn), -4, 3, CONCRETE)
    for run, steps in ((385.0, 20), (-180.0, 10)):  # the main span towards Oakland, the back span towards the island
        for s in (-1, 1):
            end = way * run + side * 38 * s
            floor = east_height(m.site.at[0] + end[0])
            pts = cable((*(side * 2.0 * s), top - 1), (*end, floor + 1), (top + floor) / 2 - abs(run) * 0.085, steps if m.near else steps // 2)
            m.tube(pts, 0.45 if m.near else 0.9, WHITE_STEEL, sides=6 if m.near else 3)
            for p in pts[1:-1]:  # hangers splay out to the decks' outer edges
                t = (p[:2] @ way) / run
                foot = way * run * t + side * s * 38
                z = east_height(m.site.at[0] + foot[0])
                if p[2] > z + 2:
                    m.beam((*foot, z), p, 0.16 if m.near else 0.35, WHITE_STEEL)
    for run in (385.0, -180.0):
        for s in (-1, 1):
            c = way * run + side * 26 * s
            m.block(rect(8, 12, c, turn), -4, east_height(m.site.at[0] + c[0]) - 4, PALE)
