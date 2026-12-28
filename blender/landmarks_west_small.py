"""Two small buildings beside the west of the line: Millbrae's old depot, now its train museum, and San Bruno's
Police Plaza beside the BART station. landmarks_west.py registers them.

Outlines are OpenStreetMap's (data/landmarks/sites_west.json). The depot's heights are the lidar's, and so is the police
building's roof, 9.5 m up.
"""
from __future__ import annotations

import math

import numpy as np
from landmark_kit import DARK_GLASS, Model, Style, landmark, mix

COMMONS = "https://commons.wikimedia.org/wiki/File:"
SUNK = -1.0  # walls start this far under the ground

# ------------------------------------------------------------------ Millbrae's depot

YELLOW, TRIM, SHINGLE, BRICK, CREAM = (0.50, 0.31, 0.075), (0.16, 0.095, 0.06), (0.085, 0.078, 0.07), (0.22, 0.055, 0.035), (0.66, 0.66, 0.62)
SOFFIT = (0.36, 0.22, 0.06)


def hip(m: Model, at, reach, eaves: float, pitch: float, rgb, under) -> None:
    """A roof that slopes to all four sides, with its ridge along the longer way, its eaves' edge and its underside."""
    u0, u1, v0, v1 = reach
    run = min(u1 - u0, v1 - v0) / 2
    top, mid = eaves + run * pitch, (v0 + v1) / 2
    a, b = (*at(u0 + run, mid), top), (*at(u1 - run, mid), top)
    p, q, r, s = ((*at(u, v), eaves) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1)))
    for corners in ((p, q, b, a), (r, s, a, b), (q, r, b), (s, p, a)):
        m.quad("matte", corners, rgb)
    ring = np.array([c[:2] for c in (p, q, r, s)])
    m.skin(ring, eaves - 0.22, eaves, TRIM)
    m.flat(ring, eaves - 0.22, under, down=True)


@landmark("millbrae_depot", refs=[COMMONS + "Southwest_corner_of_Millbrae_station,_June_2018.JPG", COMMONS + "Northwest_corner_of_Millbrae_station,_June_2018.JPG",
                                  COMMONS + "Southern_Pacific_Depot,_21_E._Millbrae_Ave.,_Millbrae,_CA_7-31-2011_6-25-16_PM.JPG",
                                  "https://www.caltrain.com/about-caltrain/caltrain-history/historic-stations/millbrae-1978"], near_m=350, show_m=1800)
def millbrae_depot(m: Model) -> None:
    """The Southern Pacific's depot of 1907: yellow boards with brown trim, a low hipped roof that runs out over the platform
    on round columns, and a smaller upper floor under a hipped roof of its own. u runs northwest along the track side, v back
    from it. ASSUMED: the depth of the open platform, and where the windows on the track side are."""
    start, end = np.array([4389.55, -15373.23]) - m.site.at, np.array([4375.5, -15355.1]) - m.site.at
    d = (end - start) / np.linalg.norm(end - start)
    n = np.array([-d[1], d[0]])  # away from the track
    at = lambda u, v: start + d * u + n * v  # noqa: E731
    long, deep = 22.9, 13.9
    ring = lambda u0, u1, v0, v1: np.array([at(u0, v0), at(u1, v0), at(u1, v1), at(u0, v1)])  # noqa: E731
    low, up = ring(1.3, long - 1.3, 4.6, deep - 1.2), ring(5.2, long - 4.6, 4.4, deep - 2.4)
    windows = Style("punched", wall=YELLOW, glass=(0.22, 0.24, 0.25), frame=TRIM, bay=3.3, storey=3.2, win_w=0.4, win_h=0.56, sill=0.27, depth=0.08, blinds=0.5)
    for body, z0, z1 in ((low, 0, 3.2), (up, 4.2, 6.1)):
        m.walls(body, z0, z1, windows if z0 == 0 else Style("punched", wall=YELLOW, glass=DARK_GLASS, frame=TRIM, bay=2.4, storey=1.9, win_w=0.45, win_h=0.6, sill=0.2, depth=0.08))
        for k in range(4):  # the corner boards
            m.box((*body[k], z0), (0.28, 0.28, z1 - z0), TRIM, turn_deg=math.degrees(math.atan2(d[1], d[0])))
    m.skin(low, SUNK, 0.0, TRIM)
    hip(m, at, (0, long, 0, deep), 3.4, 0.36, SHINGLE, SOFFIT)
    hip(m, at, (4.2, long - 3.6, 3.4, deep - 1.4), 6.1, 0.36, SHINGLE, SOFFIT)
    if not m.near:
        return
    for k in range(6):  # the columns along the platform
        m.tube([(*at(1.2 + k * (long - 2.4) / 5, 1.1), 0), (*at(1.2 + k * (long - 2.4) / 5, 1.1), 3.2)], 0.17, (0.44, 0.27, 0.07), "matte")
    for u, v, z in ((long - 5.0, deep - 3.4, 4.6), (9.0, 8.0, 7.0)):
        m.box((*at(u, v), z), (0.45, 0.45, 1.7), BRICK)
    for u, v, turn in ((0.95, 7.0, d * -1), (long - 0.95, 7.0, d)):  # the name on both ends of the roof
        m.sign("MILLBRAE", (*at(u + turn @ d * 0.3, v), 3.95), math.degrees(math.atan2(turn[1], turn[0])), 0.4, CREAM, thick=0.08)


# ------------------------------------------------------------------ San Bruno's Police Plaza

PALE, BAND, POST = (0.56, 0.52, 0.40), (0.20, 0.205, 0.20), (0.05, 0.055, 0.06)
TEAL_GLASS = (0.04, 0.10, 0.13)
ROOF_Z = 9.4


@landmark("san_bruno_police", refs=[COMMONS + "Policeplazasanbruno.jpg"], near_m=400, show_m=2000)
def san_bruno_police(m: Model) -> None:
    """Cream walls with two grey bands, and at the north end a round glass front under a cream drum with the name on it.
    The one photo shows the north end only. ASSUMED: the windows along the long curve to the east and the plain back."""
    ring = np.array(m.site.raw["parts"][0]["outline"]) - m.site.at
    k0 = int(np.linalg.norm(ring - (np.array([1626.02, -10976.63]) - m.site.at), axis=1).argmin())  # where the round front starts
    k1 = int(np.linalg.norm(ring - (np.array([1616.80, -10967.78]) - m.site.at), axis=1).argmin())  # and ends
    n = len(ring)
    front = [(k0 + k) % n for k in range((k1 - k0) % n + 1)]
    m.flat(ring, ROOF_Z - 0.5, (0.46, 0.45, 0.43))
    for k in range(n):
        p, q = ring[k], ring[(k + 1) % n]
        if k in front[:-1]:
            glass_front(m, p, q)
            continue
        for z0, z1, rgb in ((SUNK, 1.1, BAND), (1.1, 4.2, PALE), (4.2, 5.3, BAND), (5.3, ROOF_Z, PALE)):
            m.panel(p, q, z0, z1, rgb)
        if (p + q)[0] / 2 + m.site.at[0] > 1622 and np.linalg.norm(q - p) > 3:  # the long curve towards the track
            for z in (2.0, 6.2):
                m.panel(p + (q - p) * 0.12, p + (q - p) * 0.88, z, z + 1.5, TEAL_GLASS, "glass", out=0.05)
    drum = np.array([ring[k] for k in front])
    middle = drum.mean(0)
    wide = middle + (drum - middle) * 1.09
    m.flat(np.vstack([wide, middle + (ring.mean(0) - middle) * 0.25]), ROOF_Z + 0.3, PALE)
    for p, q in zip(wide, wide[1:]):
        m.panel(p, q, 7.0, ROOF_Z + 0.3, PALE)
    round_front(m, wide, "POLICE PLAZA", 8.2, 0.95)


# How much room each letter takes, as a share of the letters' size (Open Sans, rounded)
ROOM = {"P": 0.60, "O": 0.78, "L": 0.52, "I": 0.28, "C": 0.63, "E": 0.56, "A": 0.63, "Z": 0.57, " ": 0.26}


def round_front(m: Model, line: np.ndarray, text: str, z: float, height: float) -> None:
    """Letters one by one along a bent wall (outside on the right), in its middle."""
    rooms = [ROOM[c] * height / 0.714 for c in text]
    steps = np.linalg.norm(np.diff(line, axis=0), axis=1)
    reach = np.concatenate([[0], np.cumsum(steps)])
    start = (reach[-1] - sum(rooms)) / 2
    assert start > 0, f"{text} is {sum(rooms):.1f} m long and its wall {reach[-1]:.1f}"
    for k, letter in enumerate(text):
        along = start + sum(rooms[:k]) + rooms[k] / 2
        n = min(int(np.searchsorted(reach, along, side="right")) - 1, len(steps) - 1)
        d = (line[n + 1] - line[n]) / steps[n]
        spot = line[n] + d * (along - reach[n]) + np.array([d[1], -d[0]]) * 0.2
        if letter != " ":
            m.sign(letter, (*spot, z), math.degrees(math.atan2(-d[0], d[1])), height, POST)


def glass_front(m: Model, p, q) -> None:
    """One flat piece of the round front: teal glass from the ground to the drum, with dark bars."""
    m.panel(p, q, SUNK, 7.0, TEAL_GLASS, "glass")
    if not m.near:
        return
    bars = max(1, round(np.linalg.norm(q - p) / 1.4))
    for k in range(bars):
        c = p + (q - p) * k / bars
        m.beam((*c, 0), (*c, 7.0), 0.1, POST)
    for z in (1.4, 2.8, 4.2, 5.6):
        m.beam((*p, z), (*q, z), 0.1, mix(POST, PALE, 0.1))
