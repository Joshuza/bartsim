"""The west side's landmarks: SFO, Millbrae, Daly City, Balboa Park and, in landmarks_west_skyline.py,
the San Francisco skyline. How to add or build one: see landmark_kit.py.

Outlines and heights come from data/landmarks/sites_west.json (OpenStreetMap through Overture Maps, and USGS lidar).
Colours and window patterns were judged by eye from the photos named in each `refs` and from the cab film. A size
marked ASSUMED was read off a photo, not a drawing.

Build one or more landmarks by name with the command in landmark_kit.py, step 3.
"""
from __future__ import annotations

import math
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_faces import Wall, sides  # noqa: E402
from landmark_kit import DARK_GLASS, GRAVEL, SINK_M, STEEL, WHITE, Style, ellipse, inset, landmark, main, mix, rect  # noqa: E402

COMMONS = "https://commons.wikimedia.org/wiki/File:"
CREAM, CHARCOAL = (0.58, 0.54, 0.46), (0.07, 0.07, 0.075)


# ------------------------------------------------------------------ SFO

@landmark("sfo_hyatt", refs=[COMMONS + "Grand_Hyatt_at_SFO.jpg", "https://newsroom.hyatt.com/"], near_m=900, show_m=7000)
def sfo_hyatt(m):
    """Twelve storeys, two curved glass wings either side of a grey lift core. Lidar: wings 43 m, core 49 m."""
    wing, core = 43.0, 49.5
    ring = m.site.outline
    teal = Style("curtain", glass=(0.05, 0.17, 0.165), frame=(0.20, 0.27, 0.27), bay=1.75, storey=wing / 12, fin=0.10, fin_every=2, blinds=0.2, lamps=0.01)
    grey = Style("punched", wall=(0.17, 0.175, 0.18), glass=DARK_GLASS, bay=5.0, storey=wing / 12, win_w=0.3, win_h=0.55, blinds=0.1)
    core_sides = range(21, 30)  # the straight walls between the wings, on the road side
    m.walls(ring, 0, wing, teal, skip=core_sides)
    for i in core_sides:
        m.wall(ring[i], ring[i + 1], 0, wing, grey)
    m.skin(ring, -SINK_M, 0, (0.24, 0.24, 0.24))  # the ground drops away under one side
    m.parapet(ring, wing, 1.1, (0.24, 0.27, 0.27))
    m.flat(inset(ring, 0.4) if m.near else ring, wing, GRAVEL)
    lift = np.array([ring[23], ring[25], (-3.0, 8.0), (7.5, 0.5), (17.0, 12.0), (12.0, 29.5)])
    m.block(lift, wing, core, (0.19, 0.195, 0.2))
    if not m.near:
        return
    m.roof_plant(inset(ring[[30, 32, 34, 37, 1, 4, 7]], 2.5), wing, 5, 2.2)
    for z in (4.6, 5.4):  # the canopy over the hotel's front door, on the curve (ASSUMED)
        m.block(inset(ring[[4, 5, 6, 7, 8, 9]], -0.2) + (2.5, -2.0), z - 0.2, z, CHARCOAL, under=True)
    m.sign("GRAND HYATT", (-3.95, 16.6, core - 2.4), 184, 1.5, WHITE)


@landmark("sfo_tower", refs=[COMMONS + "SFO_-_New_Control_Tower_%26_A380.jpg", "https://www.aviationpros.com/article/12146472",
                             "https://www.architectmagazine.com/project-gallery/san-francisco-international-airport-air-traffic-control-tower"],
          near_m=900, show_m=9000)
def sfo_tower(m):
    """The 2016 control tower, 67.4 m (221 ft) tall: a flared shaft in silver shingles on a low base building."""
    ring = m.site.outline
    base = Style("bands", wall=(0.60, 0.61, 0.60), glass=DARK_GLASS, bay=3.0, storey=7.0, win_h=0.36, sill=0.4, depth=0.3, fin=0.0)
    m.walls(ring, 0, 28, base)
    m.parapet(ring, 28, 1.0, (0.6, 0.6, 0.6))
    m.flat(inset(ring, 0.4) if m.near else ring, 28, GRAVEL)
    m.block(rect(26, 18, (2, 2), 62), 28, 33.5, (0.42, 0.43, 0.43))
    sides, silver = (40, (0.50, 0.50, 0.49)) if m.near else (16, (0.46, 0.46, 0.45))
    c = np.array((-2.0, 8.0))  # where it stands on the base (ASSUMED, from the lidar's highest patch)
    # widths read off the photo against the tower's known height
    widths = [(26, 8.8), (34, 8.5), (40, 9.2), (46, 10.9), (52, 13.4), (57, 16.3), (62, 19.0)]
    z = np.linspace(26, 62, 25 if m.near else 7)
    wide = np.interp(z, *zip(*widths))
    shingle = [tuple(v * (1 + 0.07 * (-1) ** k) for v in silver) for k in range(len(z))]
    m.loft([(ellipse(w, w, sides, c), h) for w, h in zip(wide, z)], silver, "metal", colours=shingle if m.near else None)
    m.flat(ellipse(19, 19, sides, c), 62, (0.3, 0.3, 0.3))
    m.loft([(ellipse(9.0, 9.0, sides, c), 62), (ellipse(9.0, 9.0, sides, c), 63)], silver, "metal")
    m.loft([(ellipse(9.0, 9.0, sides, c), 63), (ellipse(11.2, 11.2, sides, c), 65.2)], (0.04, 0.09, 0.10), "glass")  # the cab's windows lean out
    m.loft([(ellipse(11.4, 11.4, sides, c), 65.2), (ellipse(12.4, 12.4, sides, c), 67.4)], silver, "metal")
    m.flat(ellipse(12.4, 12.4, sides, c), 67.4, (0.35, 0.35, 0.35))
    m.flat(ellipse(11.4, 11.4, sides, c), 65.2, (0.2, 0.2, 0.2), down=True)

    def slit(z0: float, z1: float, at: float, lean: float, width: float) -> None:
        """A dark strip of windows that leans as it climbs. at and lean are degrees round the shaft."""
        steps = np.linspace(0, 1, 7)
        for s, t in zip(steps, steps[1:]):
            row = []
            for q in (s, t):
                h = z0 + (z1 - z0) * q
                r = np.interp(h, *zip(*widths)) / 2 + 0.06
                for side in (-1, 1):
                    a = math.radians(at + lean * q) + side * width / 2 / r
                    row.append((c[0] + r * math.cos(a), c[1] + r * math.sin(a), h))
            m.quad("glass", [row[0], row[1], row[3], row[2]], (0.03, 0.035, 0.04))
    if m.near:
        for k in range(18):
            slit(54, 59.5, k * 20, 12, 0.55)
        for at in (250, 70):
            slit(34, 48, at, 22, 0.8)
        for k in range(7):  # aerials on the crown
            a = math.radians(k * 51 + 10)
            foot = (c[0] + 5 * math.cos(a), c[1] + 5 * math.sin(a))
            m.beam((*foot, 67.4), (*foot, 70.5), 0.12, (0.2, 0.2, 0.2))


# ------------------------------------------------------------------ Daly City, by the station

@landmark("daly_city_office", refs=["the cab film just south of Daly City station"], near_m=900, show_m=5000)
def daly_city_office(m):
    """The nine-storey pale office tower beside the track: wide blue-green windows in a panel grid, and a dark
    glass slot where its two halves meet. Lidar: 38 m to the roof, 43 m to the top of the plant storey."""
    ring, top = m.site.outline, 38.2
    grid = Style("punched", wall=(0.62, 0.61, 0.57), glass=(0.07, 0.19, 0.20), bay=6.1, storey=top / 9, win_w=0.80, win_h=0.56, sill=0.26, depth=0.45, blinds=0.18, lamps=0.05)
    slot = Style("curtain", glass=(0.035, 0.06, 0.065), frame=(0.12, 0.13, 0.13), bay=1.5, storey=top / 9, fin=0.08, blinds=0.05)
    slots = {2, 3, 4, 11, 12, 13}
    for i in range(len(ring)):
        m.wall(ring[i], ring[(i + 1) % len(ring)], 0, top, slot if i in slots else grid)
        if m.near and i not in slots:
            window_bars(m, ring[i], ring[(i + 1) % len(ring)], grid, 9)
    m.parapet(ring, top, 1.2, grid.wall)
    m.flat(inset(ring, 0.4) if m.near else ring, top, GRAVEL)
    plant = rect(34, 40, (12, 4))
    m.walls(plant, top, 42.8, Style("bands", wall=(0.50, 0.50, 0.47), glass=(0.2, 0.2, 0.2), storey=4.6, bay=6, win_h=0.5, sill=0.2, depth=0.2, fin=0.0, blinds=0, lamps=0))
    m.flat(plant, 42.8, GRAVEL)
    if m.near:
        m.roof_plant(plant, 42.8, 4, 1.8)


def window_bars(m, p, q, st: Style, rows: int) -> None:
    """Two thin uprights in every wide window, as on the real one."""
    length = float(np.hypot(*(q - p)))
    bays = max(1, round(length / st.bay))
    if length < st.bay:
        return
    step = (q - p) / bays
    d = step / np.hypot(*step)
    back = np.array([-d[1], d[0]]) * (st.depth - 0.06)
    for r in range(rows):
        a, b = (r + st.sill) * st.storey, (r + st.sill + st.win_h) * st.storey
        for k in range(bays):
            for share in (0.5 - st.win_w / 6, 0.5 + st.win_w / 6):
                c = p + step * (k + share) + back
                m.panel(c - d * 0.07, c + d * 0.07, a, b, (0.45, 0.46, 0.45), "metal")


PINK_BUFF = (0.47, 0.37, 0.325)      # the cab film under a grey sky: 175, 150, 145
GARAGE_ROW, GARAGE_ROWS = 3.45, 5    # storeys under the open frame of the top deck; the frame's rail is at 22.4 m


@landmark("daly_city_garage", refs=["the cab film just south of Daly City station, 13:54 to 14:00"], near_m=700, show_m=4000)
def daly_city_garage(m):
    """The pinkish car park next to it, five storeys and an open frame round the top deck (lidar 21 m), stair towers 26 m.
    The film shows the side by the track bay by bay. The other sides are ASSUMED to follow its middle part."""
    ring, top = m.site.outline, 20.6
    for p, q in sides(ring):
        if m.near:
            w = Wall(m, p, q)
            _garage_wall(w, top, w.length > 60 and w.n[0] < -0.9)
        else:
            m.wall(p, q, 0, top, Style("deck", wall=PINK_BUFF, storey=GARAGE_ROW))
            m.panel(p, q, top, 22.4, mix(PINK_BUFF, (0.4, 0.45, 0.5), 0.6))
    m.flat(ring, top, (0.33, 0.32, 0.30))
    for centre, size in (((-13.5, 36.2), (9.0, 6.5)), ((-12.0, -21.0), (12.0, 5.0)), ((14.0, 22.0), (10.0, 5.0))):  # lidar's high patches
        stair = rect(*size, centre)
        m.walls(stair, 0, 26.5, Style("punched", wall=mix(PINK_BUFF, (0.30, 0.16, 0.10), 0.35), bay=4.5, storey=3.8, win_w=0.35, win_h=0.5))
        m.flat(stair, 26.5, GRAVEL)
    if m.near:
        for k in range(12):  # lamp posts on the top deck
            x, y = -20 + 16 * (k % 3), -28 + 16 * (k // 3)
            m.beam((x, y, top), (x, y, top + 5), 0.14, STEEL)


def _garage_wall(w: Wall, top: float, by_track: bool) -> None:
    """Columns every 5.8 m. Between them the upper decks are open and the two lowest have pairs of square openings. By the
    track the first bay and the last but one have pairs all the way up, and the last is closed but for one opening."""
    bays, rail = max(1, round(w.length / 5.8)), 22.1
    wide, post, dark = w.length / bays, 0.38, mix(PINK_BUFF, (0, 0, 0), 0.4)
    sill = GARAGE_ROWS * GARAGE_ROW + 0.95
    for b in range(bays):
        u0, u1 = b * wide, (b + 1) * wide
        a, c, mid = u0 + post, u1 - post, (u0 + u1) / 2
        pair, whole, one = [(a + 0.35, mid - 0.55), (mid + 0.55, c - 0.35)], [(a, c)], [(c - 1.75, c - 0.1)]
        below = -1.0
        for r in range(GARAGE_ROWS):
            low, high = r * GARAGE_ROW + 0.95, r * GARAGE_ROW + 2.85
            gaps = pair if r < 2 else whole
            if by_track and b == bays - 1:
                gaps = whole if r == 0 else one
            elif by_track and b in (0, bays - 2):
                gaps = pair
            if by_track and b == bays - 1 and r == 0:
                low, high = 0.1, 4.3  # the tall way in at the south end
            elif by_track and b == bays - 1 and r == 1:
                low = 4.9
            w.patch(u0, u1, below, low, PINK_BUFF)
            left = u0
            for g0, g1 in gaps:
                w.patch(left, g0, low, high, PINK_BUFF)
                _deck_gap(w, g0, g1, low, high)
                left = g1
            w.patch(left, u1, low, high, PINK_BUFF)
            w.patch(a, c, low - 0.32, low - 0.26, dark, out=0.02)  # the joints the film shows under and over each row
            w.patch(a, c, high + 0.26, high + 0.31, dark, out=0.02)
            below = high
        w.patch(u0, u1, below, sill, PINK_BUFF)
        _deck_gap(w, a, c, sill, top)
        w.patch(a, c, sill - 0.32, sill - 0.26, dark, out=0.02)
    for b in range(bays + 1):
        u = min(max(b * wide, post), w.length - post)
        w.proud(u - post, u + post, -1.0, rail, 0.12, mix(PINK_BUFF, (0, 0, 0), 0.06))
        w.patch(u + post, u - post, sill, rail, PINK_BUFF, out=-0.5)  # its back, seen through the frame
    w.proud(0, w.length, rail, rail + 0.3, 0.2, (0.30, 0.32, 0.34))
    w.patch(w.length, 0, rail, rail + 0.3, (0.30, 0.32, 0.34), out=-0.2)


def _deck_gap(w: Wall, u0: float, u1: float, z0: float, z1: float, deep: float = 2.2) -> None:
    """An opening into a parking deck: its sill, sides and ceiling, and the dark inside. Now and then a car's roof shows."""
    m, night = w.m, (0.02, 0.02, 0.022)
    a, b, c, d = w.at(u0), w.at(u1), w.at(u1, -deep), w.at(u0, -deep)
    m.quad("matte", [(*a, z0), (*b, z0), (*c, z0), (*d, z0)], mix(PINK_BUFF, night, 0.55))
    m.quad("matte", [(*d, z1), (*c, z1), (*b, z1), (*a, z1)], mix(PINK_BUFF, night, 0.75))
    m.panel(d, c, z0, z1, night)
    m.panel(a, d, z0, z1, mix(PINK_BUFF, night, 0.6))
    m.panel(c, b, z0, z1, mix(PINK_BUFF, night, 0.6))
    w._streaks(u0, u1, z0, PINK_BUFF)
    if u1 - u0 > 4 and m.rng.random() < 0.55:
        car = [(0.55, 0.55, 0.55), (0.05, 0.05, 0.055), (0.30, 0.03, 0.03), (0.06, 0.10, 0.20), (0.62, 0.62, 0.60)][m.rng.randrange(5)]
        u = m.rng.uniform(u0 + 0.4, u1 - 2.3)
        for lift, inset_m in ((0.32, 0.0), (0.62, 0.22)):  # bonnet, then cabin, nose to the wall
            p, q, r, s = w.at(u + inset_m, -0.5 - 3 * inset_m), w.at(u + 1.8 - inset_m, -0.5 - 3 * inset_m), w.at(u + 1.8 - inset_m, -deep + 0.05), w.at(u + inset_m, -deep + 0.05)
            m.panel(p, q, z0 + (0.0 if lift < 0.5 else 0.32), z0 + lift, car if lift < 0.5 else (0.03, 0.035, 0.04))
            m.quad("matte", [(*p, z0 + lift), (*q, z0 + lift), (*r, z0 + lift), (*s, z0 + lift)], car)


import landmarks_west_airport  # noqa: E402,F401  (registers the International Terminal and the garages)
import landmarks_west_bridge  # noqa: E402,F401  (registers the Bay Bridge)
import landmarks_west_century  # noqa: E402,F401  (registers the cinema at Daly City)
import landmarks_west_more  # noqa: E402,F401  (registers the rest)
import landmarks_west_skyline  # noqa: E402,F401  (registers the skyline)
import landmarks_west_millbrae  # noqa: E402,F401,I001  (registers the buildings beside the track, from south to north)
import landmarks_west_san_bruno  # noqa: E402,F401
import landmarks_west_daly_city  # noqa: E402,F401
import landmarks_west_balboa  # noqa: E402,F401
import landmarks_west_small  # noqa: E402,F401

if __name__ == "__main__":
    main("west")
