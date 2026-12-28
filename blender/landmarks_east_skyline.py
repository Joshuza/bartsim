"""Five more towers that stand over the roofs of uptown Oakland as the train comes down from MacArthur, and as it
climbs out of the tunnel by West Oakland. Registered with the rest of the East Bay: build them with
landmarks_east.py.

Plans and roof heights come from the lidar, read off in boxes of 4 or 5 m on each building's own grid. Forma is
newer than the lidar, so its plan is read off two photos inside the map's outline. Windows and colours come from
the photos linked at each building; what no photo shows is marked ASSUMED.
"""
from __future__ import annotations

import numpy as np

from landmark_faces import Wall, grid, grids, sides
from landmark_kit import CONCRETE, DARK_GLASS, SINK_M, STEEL, WHITE, Model, Style, ellipse, inset, landmark

CITY = dict(near_m=70, show_m=9000)  # 400 m or more from the open track, so the far model is the one riders see
COMMONS = "https://commons.wikimedia.org/wiki/File:"
FORMA = "https://sfyimby.com/2022/02/construction-wrapping-up-leasing-starts-for-2016-telegraph-avenue-downtown-oakland.html"
TELEPHONE = "https://99percentinvisible.org/article/vintage-skynet-atts-abandoned-long-lines-microwave-tower-network/"
ROOF = (0.36, 0.36, 0.35)


def placed(turn_deg: float, middle, points) -> np.ndarray:
    """Points on a building's own grid (along and across its street), moved and turned onto the map."""
    c, s = np.cos(np.radians(turn_deg)), np.sin(np.radians(turn_deg))
    return np.asarray(points, float) @ np.array([[c, s], [-s, c]]) + middle


def box(u0: float, v0: float, u1: float, v1: float) -> list[tuple[float, float]]:
    return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]


def lattice(m: Model, foot, side: float, low: float, high: float, rgb, steps: int) -> None:
    """A square tower of steel bars. From far away only its four posts are drawn."""
    ring = [np.array([foot[0] + x * side / 2, foot[1] + y * side / 2]) for x, y in box(-1, -1, 1, 1)]
    for i, p in enumerate(ring):
        q = ring[(i + 1) % 4]
        m.beam((*p, low), (*p, high), 0.3, rgb)
        if not m.near:
            continue
        rise = (high - low) / steps
        for k in range(steps):
            a, b = low + k * rise, low + (k + 1) * rise
            m.beam((*p, b), (*q, b), 0.16, rgb)
            m.beam((*p, a), (*q, b), 0.12, rgb)


@landmark("franklin_1950", refs=[COMMONS + "1950_Franklin_Street.jpg"], **CITY)
def franklin_1950(m: Model) -> None:
    """Cream concrete: an egg-crate of deep square windows on two sides, nearly blank on the others, with a tall
    plain band on top that carries its owner's name. The back is ASSUMED to match the front."""
    up, on = m.site.up, lambda pts: placed(-26.2, (-3.8, -1.1), pts)
    cream = (0.60, 0.57, 0.50)
    crate = Style("punched", wall=cream, glass=(0.035, 0.04, 0.045), bay=2.75, storey=4.0, win_w=0.66, win_h=0.6, sill=0.2, depth=0.8, blinds=0.08, lamps=0.02)
    ring, top = on(box(-17.2, -16.4, 23, 21.7)), up(98)
    m.skin(ring, -SINK_M, 0, CONCRETE)
    for i, (p, q) in enumerate(sides(ring)):  # 0 south, 1 east, 2 north, 3 west (the front)
        w = Wall(m, p, q)
        if i % 2:
            w.patch(0, 1.6, 0, top - 7, cream)
            w.patch(w.length - 1.6, w.length, 0, top - 7, cream)
            grid(m, w.at(1.6), w.at(w.length - 1.6), 0, top - 7, crate)
            w.patch(0, w.length, top - 7, top, cream)
        else:
            w.patch(0, w.length, 0, top, cream)
            if m.near:  # the joints between the cast panels
                for z in np.arange(8, top - 6, 4.0):
                    w.proud(0, w.length, z, z + 0.12, 0.03, (0.45, 0.43, 0.38))
    m.flat(ring, top, ROOF)
    m.block(on(box(-6, -6, 6, 10)), top, up(100.2), cream, top_rgb=ROOF)
    mast = on([(14, 3)])[0]
    lattice(m, mast, 3.2, top, up(109), STEEL, 4)
    m.tube([(*mast, up(109)), (*mast, up(112))], [0.12, 0.06], WHITE, sides=5)
    w = Wall(m, *sides(ring)[3])
    facing = np.degrees(np.arctan2(w.n[1], w.n[0]))
    m.sign("KAISER PERMANENTE", (*w.at(w.length / 2, 0.05), top - 4.4), facing, 2.5, (0.0, 0.13, 0.34), width=27)


@landmark("harrison_1800", refs=["https://en.wikipedia.org/wiki/Kaiser_Engineering_Building", COMMONS + "Kaiser_Engineering_Building.jpg"], **CITY)
def harrison_1800(m: Model) -> None:
    """White, 25 floors, with its corners cut off: rows of dark windows in fours, running unbroken round the corners."""
    up, on = m.site.up, lambda pts: placed(-25.3, (-6.4, -14.3), pts)
    white = (0.70, 0.70, 0.68)
    u0, v0, u1, v1, cut = -35.5, 9.5, 9.6, 57.0, 5.5
    ring = on([(u0 + cut, v0), (u1 - cut, v0), (u1, v0 + cut), (u1, v1 - cut), (u1 - cut, v1), (u0 + cut, v1), (u0, v1 - cut), (u0, v0 + cut)])
    top, storey = up(106), 3.85
    bands = Style("bands", wall=white, glass=(0.06, 0.075, 0.09), bay=1.4, storey=storey, sill=0.28, win_h=0.46, fin=0.0, depth=0.25, blinds=0.1)
    fours = Style("bands", wall=white, glass=bands.glass, bay=1.4, storey=storey, sill=0.28, win_h=0.46, fin=0.04, depth=0.25, blinds=0.1)
    m.skin(ring, -SINK_M, 0, CONCRETE)
    m.walls(ring, 0, 7, Style("curtain", glass=DARK_GLASS, frame=white, bay=5, storey=7))
    for i, (p, q) in enumerate(sides(ring)):
        m.wall(p, q, 7, top - 4.5, bands if i % 2 else fours)
        m.panel(p, q, top - 4.5, top, white)
        if m.near and i % 2 == 0:  # a white post between every four windows
            w = Wall(m, p, q)
            for u in np.linspace(0, w.length, 8):
                w.proud(max(u - 0.45, 0), min(u + 0.45, w.length), 7, top - 4.5, 0.12, white)
    m.flat(ring, top, ROOF)
    m.block(on(box(-28, 20, 2, 44)), top, up(111.3), (0.52, 0.52, 0.50), top_rgb=ROOF)
    low = Style("bands", wall=(0.55, 0.54, 0.51), storey=4.5, win_h=0.45, bay=4, far_storeys=2)  # ASSUMED but for its height
    for part, high in ((box(9.8, 11.6, 55, 57), 46), (box(-36, -59, -6, 9.3), 22)):
        _low_block(m, on(part), up(high), low)


def _low_block(m: Model, ring, top: float, style: Style) -> None:
    m.skin(ring, -SINK_M, 0, style.wall)
    m.walls(ring, 0, top, style)
    m.flat(ring, top, ROOF)


@landmark("webster_2101", refs=["https://property.jll.com/listings/center-21-2101-webster-st-east-bay", "https://www.openstreetmap.org/way/36978930"], **CITY)
def webster_2101(m: Model) -> None:
    """A long slab of pinkish concrete, 20 floors, with cut corners, rows of small dark windows and one taller row
    of openings under the roof. Read off the letting agent's pictures of 2025."""
    up, on = m.site.up, lambda pts: placed(-12.2, (0.1, -0.2), pts)
    stone = (0.53, 0.45, 0.38)
    ring = on([(-10.2, -40.8), (10.3, -40.8), (14.3, -36.8), (14.3, 36.5), (10.2, 40.7), (-10.4, 40.7), (-15, 36.4), (-14.4, -36)])
    top = up(89)
    rows = Style("punched", wall=stone, glass=(0.05, 0.055, 0.06), bay=2.6, storey=3.85, win_w=0.72, win_h=0.42, sill=0.3, depth=0.3, blinds=0.1)
    attic = Style("punched", wall=stone, glass=(0.04, 0.04, 0.04), bay=5.2, storey=4.2, win_w=0.82, win_h=0.62, sill=0.2, depth=0.8, blinds=0, lamps=0)
    m.skin(ring, -SINK_M, 0, stone)
    m.walls(ring, 0, 7, Style("curtain", glass=DARK_GLASS, frame=stone, bay=5.2, storey=7))
    grids(m, ring, 7, top - 8, rows)
    grids(m, ring, top - 8, top - 3.6, attic, 1)
    m.skin(ring, top - 3.6, top, stone)
    back = inset(ring, 0.5)
    m.flat(ring, top, stone, holes=[back])
    if m.near:
        for p, q in sides(back):
            m.panel(q, p, up(86), top, stone)
    m.flat(back, up(86) if m.near else top, (0.55, 0.55, 0.53))
    m.block(on(box(-8, -21, 7, 15)), up(86), up(91), (0.60, 0.59, 0.56), top_rgb=(0.5, 0.5, 0.48))


@landmark("forma_apartments", refs=[FORMA], **CITY)
def forma_apartments(m: Model) -> None:
    """Two white slabs side by side, the taller of 23 floors: blue glass on the corners, a blank panelled wall
    between them, small windows on the lower one. 73 m tall from the map."""
    on = lambda pts: placed(-26.4, (0.5, 2.7), pts)
    white, blue, storey = (0.68, 0.69, 0.69), (0.07, 0.17, 0.27), 3.05
    small = Style("punched", wall=white, glass=(0.07, 0.11, 0.16), bay=4.2, storey=storey, win_w=0.5, win_h=0.62, sill=0.2, depth=0.15)
    long_side = Style("punched", wall=white, glass=blue, bay=3.3, storey=storey, win_w=0.62, win_h=0.82, sill=0.1, depth=0.25)
    glass = Style("curtain", glass=blue, frame=(0.13, 0.2, 0.27), bay=2.2, storey=storey, fin=0.08, blinds=0.08)
    podium = on([(-29.8, 4.3), (-24.5, -17.1), (28.5, -17.1), (28.1, 11.8), (-5.5, 12.4), (-30.2, 6.6)])
    foot = 21.0  # seven floors, counted on the photo from Broadway
    m.skin(podium, -SINK_M, 0, CONCRETE)
    m.walls(podium, 0, 6, Style("curtain", glass=DARK_GLASS, frame=(0.12, 0.12, 0.12), bay=4, storey=6))
    m.walls(podium, 6, foot, Style("punched", wall=(0.30, 0.31, 0.32), glass=blue, bay=4.2, storey=3.0, win_w=0.6, win_h=0.7, far_storeys=1))
    m.flat(podium, foot, ROOF)

    tall, low = on(box(-23, -16.8, 13, -3)), on(box(2, -3, 11.5, 7))
    top, low_top = 73.0, 66.5
    south, east, north, west = (Wall(m, p, q) for p, q in sides(tall))
    _split(m, south, foot, top - 3, [(0.0, 0.92, long_side), (0.92, 1.0, glass)])
    _split(m, west, foot, top - 3, [(0.0, 1.0, small)])
    _split(m, east, foot, top - 3, [(0.0, 0.3, glass), (0.3, 1.0, white)])
    east.patch(east.length * 0.46, east.length * 0.62, top - 19, top - 4, (0.05, 0.10, 0.15), out=0.04)
    # the north side, from its left end: behind the low slab, a glass strip, the blank wall, glass bays
    _split(m, north, foot, top - 3, [(0.0, 0.37, white), (0.37, 0.42, glass), (0.42, 0.74, white), (0.74, 1.0, glass)])
    m.skin(tall, top - 3, top, white)
    m.flat(tall, top, ROOF)
    for i, (p, q) in enumerate(sides(low)):
        if i == 0:
            continue  # it leans on the tall one
        m.panel(p, q, low_top - 2, low_top, white)
        grid(m, p, q, foot, low_top - 2, small, 1 if i == 1 else 2)
    m.flat(low, low_top, ROOF)


def _split(m: Model, w: Wall, low: float, top: float, parts) -> None:
    """One wall cut from left to right into (from, to, what): a Style for windows, or a colour for a blank piece."""
    for a, b, what in parts:
        p, q = w.at(w.length * a), w.at(w.length * b)
        if not isinstance(what, Style):
            m.panel(p, q, low, top, what)
        elif what.kind == "punched":
            grid(m, p, q, low, top, what)
        else:
            m.wall(p, q, low, top, what)


@landmark("telephone_building", refs=[TELEPHONE, "https://www.openstreetmap.org/relation/6232219"], **CITY)
def telephone_building(m: Model) -> None:
    """The telephone exchange: dark blue glass over concrete panels, a pale stair shaft on the corner, and on its roof
    the steel stand with the horns that once passed long distance calls from hill to hill. The sides towards the
    lake are ASSUMED like the one towards City Hall."""
    up, on = m.site.up, lambda pts: placed(-26.2, (-8.6, 0.1), pts)
    pale, panel = (0.60, 0.59, 0.54), (0.46, 0.47, 0.46)
    blue = Style("curtain", glass=(0.05, 0.11, 0.20), frame=(0.30, 0.35, 0.40), bay=1.7, storey=3.1, fin=0.05, blinds=0.04, lamps=0.0, far_storeys=2)
    blank = Style("punched", wall=panel, glass=(0.14, 0.15, 0.16), bay=5.2, storey=4.6, win_w=0.3, win_h=0.8, sill=0.1, depth=0.1, blinds=0, lamps=0)
    ring, top = on(box(-15.2, -39, 30.5, 46.8)), up(94.5)
    split = up(62)  # where the concrete ends and the glass begins, off the photo from City Hall plaza
    m.skin(ring, -SINK_M, 0, CONCRETE)
    grids(m, ring, 0, split, blank)
    m.walls(ring, split, top, blue)
    m.flat(ring, top, ROOF)
    shaft = on(box(-17, -41, -5, -31))
    grids(m, shaft, 0, up(98), Style("punched", wall=pale, glass=DARK_GLASS, bay=6, storey=4.2, win_w=0.28, win_h=0.36, depth=0.2))
    m.flat(shaft, up(98), ROOF)
    m.block(on(box(-2, -20, 26, 40)), top, up(99), (0.40, 0.40, 0.39), top_rgb=ROOF)  # the plant rooms
    _horns(m, on, up(99), up(108))


def _horns(m: Model, on, low: float, deck: float) -> None:
    """Two lattice towers joined by a walkway, with big sugar-scoop horns standing on it, facing the hills."""
    feet = on([(-2, -26), (16, -26), (-2, -38), (16, -38)])
    for foot in feet:
        lattice(m, foot, 3.0, low - 4.5, deck, STEEL, 3)
    for a, b in ((0, 1), (2, 3), (0, 2), (1, 3)):
        m.beam((*feet[a], deck), (*feet[b], deck), 0.8, STEEL)
    for k, (foot, turn) in enumerate(zip(feet, (40, 130, 220, -50))):
        c, s = np.cos(np.radians(turn)), np.sin(np.radians(turn))
        mouth = np.asarray(foot) + np.array([c, s]) * 1.2
        sides_n = 8 if m.near else 4
        m.loft([(ellipse(0.8, 0.8, sides_n, foot), deck), (ellipse(3.0, 3.0, sides_n, mouth), deck + 3.4), (ellipse(2.6, 2.6, sides_n, mouth), deck + 4.6)], WHITE if k % 2 else (0.5, 0.5, 0.48))
        m.flat(ellipse(2.6, 2.6, sides_n, mouth), deck + 4.6, (0.4, 0.4, 0.38))
