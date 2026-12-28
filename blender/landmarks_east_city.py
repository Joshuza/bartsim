"""Downtown Oakland's towers as they stand over the freeway from the elevated track. Registered with
the rest of the East Bay: build them with landmarks_east.py.

Plans come from the lidar: each tower's own shape was read off a plan picture of the laser heights, since the
map's outline is that of the whole block. up() turns a lidar height into the model's. Which face is which was
settled with the 4K ride film at 40:32 to 40:41, by working out each tower's bearing from the track.
The towers are 500 m or more from the open track, so the far model is the one a rider sees.
"""
from __future__ import annotations

import numpy as np

from landmark_faces import DARK_STEEL, Look, Wall, disc, even, flag_pole, grid, grids, shrunk, sides
from landmark_kit import (BLUE_GLASS, CONCRETE, DARK_GLASS, GRAVEL, SINK_M, WHITE, Model, Style, ellipse, inset,
                          landmark, rect)

# The sim fetches a close-up 400 m before it is due, so with 70 m no train on the line ever asks for these.
CITY = dict(near_m=70, show_m=9000)
COMMONS = "https://commons.wikimedia.org/wiki/File:"
ROOF = (0.36, 0.36, 0.35)


def base(m: Model, ring, top: float, style: Style, roof=GRAVEL) -> None:
    """The low building round a tower's foot."""
    m.skin(ring, -SINK_M, 0, style.wall)
    m.walls(ring, 0, top, style)
    m.flat(ring, top, roof)


@landmark("city_center_601", refs=[COMMONS + "601_City_Center,_Oakland.jpg"], **CITY)
def city_center_601(m: Model) -> None:
    """Blue glass with a notch down the middle of each long side, white bands at their ends and a pale raised centre."""
    up = m.site.up
    top, crown = up(114), up(124)
    ring = np.array([(-14, 8), (-2, -33), (20, -44), (36, -22), (20, 20), (2, 32), (-8, 27)], float)
    blue = Style("curtain", glass=(0.12, 0.27, 0.37), frame=(0.34, 0.47, 0.54), bay=1.9, storey=4.1, fin=0.06, fin_every=2, blinds=0.06, lamps=0.02, far_storeys=2)
    white = Style("bands", wall=WHITE, glass=(0.07, 0.15, 0.21), bay=3, storey=4.1, sill=0.0, win_h=0.5, fin=0)
    base(m, m.site.outline, up(21), Style("bands", wall=(0.5, 0.49, 0.46), glass=DARK_GLASS, storey=4.6, far_storeys=2))
    for i, (p, q) in enumerate(sides(ring)):
        if i in (0, 3):
            _face_601(m, Wall(m, p, q), up(21), top, crown, blue, white)
        else:
            m.wall(p, q, up(21), top, blue)
    m.flat(ring, top, ROOF)
    centre = np.array([(-9, 1), (-4, -22), (25, -27), (27, -13), (19, 11), (4, 13)], float)
    m.walls(centre, top, crown - 1, Style("bands", wall=(0.62, 0.66, 0.70), glass=(0.42, 0.50, 0.56), storey=3.0, win_h=0.75, sill=0.1, fin=0))
    m.skin(centre, crown - 1, crown, WHITE)
    m.flat(centre, crown, ROOF)


def _face_601(m: Model, w: Wall, low, top, crown, blue: Style, white: Style) -> None:
    """A long side, from its left end: white bands, blue, the notch, blue, white bands. Shares read off the film."""
    a, b, c, d = (w.length * share for share in (0.19, 0.45, 0.57, 0.81))
    for u0, u1 in ((0, a), (d, w.length)):
        m.wall(w.at(u0), w.at(u1), low, top - 8, white)
        w.patch(u0, u1, top - 8, top + 1, WHITE)
    for u0, u1 in ((a, b), (c, d)):
        m.wall(w.at(u0), w.at(u1), low, top - 4.5, blue)
        w.patch(u0, u1, top - 4.5, top - 3.5, WHITE)
        w.patch(u0, u1, top - 3.5, top, (0.40, 0.50, 0.56))
    back = -2.5
    for p, q in ((w.at(b), w.at(b, back)), (w.at(c, back), w.at(c))):
        m.wall(p, q, low, crown - 4, white if m.near else blue)
    m.wall(w.at(b, back), w.at(c, back), low, crown - 4, blue)
    if m.near:
        for u in (a, b, c, d):
            w.proud(u - 0.35, u + 0.35, low, top - 3.5, 0.3, WHITE)


@landmark("city_center_555", refs=[COMMONS + "Askcomheadquarters.jpg"], **CITY)
def city_center_555(m: Model) -> None:
    """Both long sides curve, in white bands and blue-green glass under a glass crown; the two ends are pale stone
    with square windows."""
    up = m.site.up
    low, top = up(21), up(107)
    crown = up(101.5)
    ring = np.array([(-38, 3), (-27, -8), (-18, -14), (-8, -20), (0, -24), (10, -27), (24, -29), (34, -5), (28, 3), (14, 13), (2, 19), (-12, 23), (-27, 25)], float)
    stone = Style("punched", wall=(0.56, 0.56, 0.53), glass=(0.07, 0.15, 0.19), bay=3.4, storey=4.1, win_w=0.62, win_h=0.55)
    bands = Style("bands", wall=WHITE, glass=(0.06, 0.20, 0.24), bay=3.4, storey=4.1, sill=0.0, win_h=0.58, fin=0, depth=0.15, far_storeys=1)
    strip = Style("curtain", glass=(0.04, 0.24, 0.32), frame=(0.10, 0.30, 0.36), bay=2.2, storey=4.1, fin=0)
    base(m, m.site.outline, low, Style("punched", wall=(0.54, 0.52, 0.48), bay=6, storey=4.6, win_w=0.7, far_storeys=2))
    curved = (0, 1, 2, 3, 4, 5, 7, 8, 9, 10, 11)
    for i, (p, q) in enumerate(sides(ring)):
        if i not in curved:
            grid(m, p, q, low, top, stone)
        elif i == 3:
            w = Wall(m, p, q)
            m.wall(p, w.at(w.length / 2), low, crown, strip)
            m.wall(w.at(w.length / 2), q, low, crown, bands)
        else:
            m.wall(p, q, low, crown, bands)
    m.flat(ring, crown, ROOF)
    glass = inset(ring, 2.2)  # the crown stands a little behind the curve, between the taller ends
    for i, (p, q) in enumerate(sides(glass)):
        if i in curved:
            m.wall(p, q, crown, top - 0.8, Style("curtain", glass=(0.12, 0.25, 0.25), frame=(0.45, 0.52, 0.52), bay=1.6, storey=4.7, fin=0.1))
            m.panel(p, q, top - 0.8, top, WHITE)
    for i in (0, 7):  # where the end walls turn back to meet it
        m.panel(ring[i], glass[i], crown, top, stone.wall)
        m.panel(glass[i - 1], ring[i - 1], crown, top, stone.wall)
    m.flat(np.array([ring[12], ring[0], *glass[0:7], ring[6], ring[7], *glass[7:13]]), top, ROOF)


@landmark("clorox", refs=[COMMONS + "1111_Broadway_and_Clorox_Building,_Oakland.jpg"], **CITY)
def clorox(m: Model) -> None:
    """Twenty-four floors of pale bands and dark glass, with cut corners and a smaller block on top."""
    up = m.site.up
    ring = np.array([(10, 24), (-24, 12), (-26, 6), (-14, -28), (-9, -31), (26, -19), (28, -13), (17, 20)], float)
    bands = Style("bands", wall=(0.66, 0.64, 0.60), glass=(0.06, 0.055, 0.05), bay=1.6, storey=3.85, sill=0.0, win_h=0.5, fin=0.0, depth=0.3, blinds=0.1)
    m.skin(ring, -SINK_M, 0, CONCRETE)
    m.walls(ring, 0, 6, Style("curtain", glass=DARK_GLASS, bay=3, storey=6))
    m.walls(ring, 6, up(105), bands)
    m.skin(ring, up(105), up(107.6), bands.wall)
    m.flat(ring, up(107.6), ROOF)
    m.block(shrunk(ring, 0.5), up(107.6), up(113.5), bands.wall, top_rgb=ROOF)
    if m.near:
        m.roof_plant(shrunk(ring, 0.42), up(113.5), 5, 2.0)


@landmark("broadway_1111", refs=[COMMONS + "1111_Broadway_and_Clorox_Building,_Oakland.jpg"], **CITY)
def broadway_1111(m: Model) -> None:
    """Cream stone with small square windows towards the freeway; on Broadway a curve of dark blue glass under a crown of fins."""
    ring, up = m.site.outline, m.site.up
    top, storey = up(119.0), 4.0
    stone = Style("punched", wall=(0.64, 0.58, 0.50), glass=(0.06, 0.06, 0.06), bay=2.9, storey=storey, win_w=0.46, win_h=0.5, depth=0.3)
    arcade = Style("punched", wall=stone.wall, glass=(0.10, 0.09, 0.08), bay=2.9, storey=8.0, win_w=0.45, win_h=0.75, sill=0.1, depth=0.5)
    blue = Style("curtain", glass=(0.035, 0.09, 0.22), frame=(0.12, 0.2, 0.34), bay=1.8, storey=storey, fin=0.0, blinds=0.03, lamps=0.01, far_storeys=2)
    curve = range(10, 22)
    m.skin(ring, -SINK_M, 0, stone.wall)
    for i, (p, q) in enumerate(sides(ring)):
        if i in curve:
            m.wall(p, q, 0, 12, Style("curtain", glass=DARK_GLASS, frame=stone.wall, bay=3.4, storey=6, far_storeys=2))
            m.wall(p, q, 12, top - 4, blue)
            _fin_crown(m, p, q, top - 4, up(122.5), stone.wall)
        else:
            if m.near or np.hypot(*(q - p)) > 5:
                grid(m, p, q, 0, top - 8, stone)
                grid(m, p, q, top - 8, top, arcade, 1)
            else:  # the stepped corners are too small to tell from far away
                m.panel(p, q, 0, top, stone.wall)
            m.panel(q, p, top - 4, top, stone.wall)  # the back of the wall, above the roof
    m.flat(ring, top - 4, ROOF)
    m.block(shrunk(ring, 0.68), top - 4, up(122), (0.5, 0.48, 0.44), top_rgb=ROOF)


def _fin_crown(m: Model, p, q, low: float, top: float, rgb) -> None:
    """Posts holding a thin ring above the glass."""
    m.beam((*p, low), (*p, top), 0.5, rgb, "matte", 1.2)
    m.beam((*p, top), (*q, top), 1.0, rgb, "matte", 0.8)


@landmark("marriott_oakland", refs=["https://www.openstreetmap.org/way/22971147"], **CITY)
def marriott_oakland(m: Model) -> None:
    """A thin, pale yellow hotel of 21 floors beside the portal, with a groove down the middle. Colour and the rows of small
    windows come from the ride film at 40:32 to 40:41; the side towards Broadway is ASSUMED alike."""
    up = m.site.up
    ring = np.array([(-21, 40), (6.5, -45), (17, -23), (-1, 30)], float)
    yellow = Style("punched", wall=(0.62, 0.55, 0.32), glass=(0.07, 0.08, 0.05), bay=3.9, storey=3.0, win_w=0.42, win_h=0.42, depth=0.2)
    top = up(81.5)
    m.skin(ring, -SINK_M, 0, CONCRETE)
    for i, (p, q) in enumerate(sides(ring)):
        w = Wall(m, p, q)
        shops = even(w.length, int(w.length // 4.2), 3.4)
        w.draw(0, 11, [(0.6, 4.0, shops), (5.6, 9.4, shops)], Look(yellow.wall, DARK_GLASS))
        if i % 2:
            w.patch(0, w.length, 11, top, yellow.wall)
            continue
        half = w.length / 2
        for u0, u1 in ((0, half - 1.2), (half + 1.2, w.length)):
            grid(m, w.at(u0), w.at(u1), 11, top, yellow)
        groove = -1.6
        shade = (0.40, 0.35, 0.20)
        w.patch(half - 1.2, half + 1.2, 11, top, shade, out=groove)
        for a, b in ((w.at(half - 1.2), w.at(half - 1.2, groove)), (w.at(half + 1.2, groove), w.at(half + 1.2))):
            m.panel(a, b, 11, top, shade)
    m.flat(ring, top, ROOF)
    m.block(np.array([(-14, 33), (-6, 9), (1, 12), (-6, 31)], float), top, up(87.4), (0.05, 0.08, 0.13), "matte", ROOF)  # dark blue roof box
    m.block(np.array([(-5, 3), (-2.5, -5), (6, -2), (4, 5)], float), top, up(85), (0.5, 0.48, 0.42), top_rgb=ROOF)


@landmark("dellums_federal", refs=["https://en.wikipedia.org/wiki/Ronald_V._Dellums_Federal_Building"], **CITY)
def dellums_federal(m: Model) -> None:
    """Twin towers of yellow stone that step in to a low pyramid, joined by a bridge high up."""
    up = m.site.up
    tower = np.array([(-20, 36), (-12, 21), (9, 11), (20, 17), (29, 38), (26, 56), (6, 66), (-7, 63)], float)
    stone = Style("punched", wall=(0.56, 0.46, 0.29), glass=(0.05, 0.07, 0.10), bay=4.2, storey=4.0, win_w=0.62, win_h=0.55)
    pale = (0.62, 0.59, 0.52)
    base(m, m.site.outline, up(30), Style("bands", wall=stone.wall, glass=DARK_GLASS, storey=5.8, win_h=0.5, bay=5, fin=0.2, far_storeys=3))
    for shift, masted in (((0, 0), True), ((-28.5, -66.5), False)):
        ring = tower + shift
        centre = ring.mean(0)
        grids(m, ring, up(30), up(84), stone)
        low = 84
        for by, high in ((0, 86), (3.5, 93), (7.5, 99.5)):
            step = inset(ring, by)
            if by:
                grids(m, step, up(low), up(high), stone)
            else:
                m.skin(step, up(low), up(high), pale)
            m.flat(step, up(high), pale)
            low = high
        eave = inset(ring, 9.5)
        m.skin(eave, up(low), up(low + 1.5), pale)
        m.loft([(eave, up(low + 1.5)), (centre + (eave - centre) * 0.08, up(109))], (0.24, 0.13, 0.10), smooth=False)
        if masted:
            m.tube([(*centre, up(108)), (*centre, up(124))], [0.35, 0.12], WHITE, sides=6)
    a, b = np.array([-1.0, 16.0]), np.array([-14.0, -6.0])
    side = np.array([-(b - a)[1], (b - a)[0]]) / np.hypot(*(b - a)) * 3
    bridge = np.array([a - side, b - side, b + side, a + side])
    m.walls(bridge, up(58), up(66), Style("curtain", glass=BLUE_GLASS, bay=3, storey=4))
    m.flat(bridge, up(66), pale)
    m.flat(bridge, up(58), CONCRETE, down=True)


@landmark("harris_state", refs=[COMMONS + "Elihu_M._Harris_State_Office_Building.jpg"], **CITY)
def harris_state(m: Model) -> None:
    """The state office tower: an off-white square grid with a glass cylinder at its west end."""
    up = m.site.up
    ring = np.array([(-14, -16), (30, -38), (46, -8), (0, 15), (-24, 20), (-24, 0)], float)
    white = Style("punched", wall=(0.66, 0.65, 0.61), glass=(0.06, 0.12, 0.13), bay=3.0, storey=4.0, win_w=0.7, win_h=0.62, sill=0.2)
    top = up(111)
    base(m, m.site.outline, up(29), Style("punched", wall=white.wall, bay=4.5, storey=5.8, win_w=0.7, far_storeys=2))
    grids(m, ring, up(29), top - 8, white)
    m.walls(ring, top - 8, top, Style("bands", wall=white.wall, glass=(0.16, 0.16, 0.16), storey=4, win_h=0.7, sill=0.15, fin=0.15, bay=1.5, blinds=0, lamps=0))
    m.flat(ring, top, ROOF)
    m.block(inset(ring, 8), top, up(115), (0.4, 0.4, 0.39), top_rgb=ROOF)
    drum = ellipse(21, 21, 18, (-14, -4))
    m.walls(drum, up(29), up(101), Style("curtain", glass=(0.07, 0.16, 0.17), frame=(0.5, 0.52, 0.52), bay=3.6, storey=4, fin=0.1, far_storeys=2))
    m.block(ellipse(22, 22, 18, (-14, -4)), up(101), up(104), DARK_STEEL, top_rgb=ROOF)


@landmark("ordway", refs=["https://en.wikipedia.org/wiki/Ordway_Building"], **CITY)
def ordway(m: Model) -> None:
    """One Kaiser Plaza, Oakland's tallest office tower: a white grid of deep square windows, 28 floors."""
    ring, up = m.site.outline, m.site.up
    white = Style("punched", wall=(0.68, 0.67, 0.63), glass=(0.035, 0.04, 0.045), bay=3.1, storey=4.25, win_w=0.66, win_h=0.6, sill=0.25, depth=0.6, blinds=0.08, lamps=0.02)
    top = up(128.9)
    m.skin(ring, -SINK_M, 0, white.wall)
    grids(m, ring, 0, top - 8.5, white)
    grids(m, ring, top - 8.5, top, Style("punched", wall=white.wall, glass=white.glass, bay=3.1, storey=8.5, win_w=0.66, win_h=0.62, sill=0.2, depth=0.8, blinds=0, lamps=0))
    m.flat(ring, top, ROOF)
    m.block(shrunk(ring, 0.6), top, up(132.3), (0.45, 0.45, 0.43), top_rgb=ROOF)
    blue = (0.0, 0.09, 0.30)
    m.sign("KAISER PERMANENTE", (19.6, -3.5, top - 1.2), -11.3, 1.7, blue)
    m.sign("KAISER PERMANENTE", (-19.6, 4.5, top - 1.2), 168.7, 1.7, blue)


@landmark("kaiser_center", refs=["https://en.wikipedia.org/wiki/Kaiser_Center"], **CITY)
def kaiser_center(m: Model) -> None:
    """The long curved office slab of 1960 by Lake Merritt: pale grey-green bands, thin upright bars, blank white ends."""
    up = m.site.up
    front = [(-43, -45), (-20, -33), (0, -17), (18, 2), (34, 24), (49, 42)]
    back = [(-51, -28), (-28, -18), (-8, -2), (3, 11), (18, 27), (28, 42), (34, 51)]
    ring = np.array(front + back[::-1], float)
    bands = Style("bands", wall=(0.50, 0.54, 0.49), glass=(0.06, 0.09, 0.09), frame=(0.62, 0.64, 0.60), bay=2.4, storey=3.75, win_h=0.5, sill=0.25, fin=0.18, depth=0.1)
    low, top = up(19.5), up(115)
    base(m, m.site.outline, low, Style("bands", wall=(0.55, 0.54, 0.50), storey=5.2, win_h=0.5, bay=6, fin=0, far_storeys=3), (0.16, 0.22, 0.10))  # a garden on the low roof
    m.walls(ring, low, top, bands, skip=(5, 12))
    for i in (5, 12):
        p, q = sides(ring)[i]
        m.panel(p, q, low, top, WHITE)
    m.skin(ring, top, up(117), WHITE)
    m.flat(ring, up(117), ROOF)
    m.block(np.array([(-28, 18), (-31, 10), (-8, -3), (4, 11), (-14, 30)], float), low, up(122), WHITE, top_rgb=ROOF)  # lifts and stairs


@landmark("lake_merritt_plaza", refs=["https://en.wikipedia.org/wiki/Lake_Merritt_Plaza"], **CITY)
def lake_merritt_plaza(m: Model) -> None:
    """Pink granite and dark glass in bands, round towards the lake. The low wing's height is ASSUMED."""
    up = m.site.up
    ring = np.array([(-13, -20), (5, -36), (18, -37), (25, -25), (37, 3), (36, 13), (30, 20), (20, 23), (8, 21), (0, 13)], float)
    pink = Style("bands", wall=(0.47, 0.33, 0.29), glass=(0.045, 0.045, 0.05), bay=2.0, storey=3.9, sill=0.1, win_h=0.5, fin=0.0)
    base(m, m.site.outline, 12, Style("punched", wall=pink.wall, bay=5, storey=4, win_w=0.7))
    m.walls(ring, 12, up(107), pink)
    m.flat(ring, up(107), ROOF)
    for by, low, high in ((4.5, 107, 113), (9, 113, 117.2)):
        m.block(inset(ring, by), up(low), up(high), pink.wall, top_rgb=ROOF)


BRICK, CREAM, COPPER = (0.30, 0.13, 0.07), (0.60, 0.51, 0.36), (0.17, 0.40, 0.29)


@landmark("tribune_tower", refs=["https://en.wikipedia.org/wiki/Tribune_Tower_(Oakland)"], near_m=70, show_m=7000)
def tribune_tower(m: Model) -> None:
    """The newspaper's brick tower of 1923, with its name on all four sides, its clock and its green copper roof."""
    up, centre, turn = m.site.up, (-5, 9), -28
    brick = Style("punched", wall=BRICK, glass=(0.05, 0.05, 0.05), bay=2.8, storey=3.7, win_w=0.45, win_h=0.5, depth=0.2)
    base(m, m.site.outline, up(40), Style("punched", wall=BRICK, bay=4, storey=3.9, win_w=0.6, win_h=0.55))
    shaft = rect(16.5, 16.5, centre, turn)
    grids(m, shaft, up(40), up(73), brick, 1)
    m.walls(shaft, up(73), up(78.5), Style("punched", wall=CREAM, glass=BRICK, bay=2.8, storey=5.5, win_w=0.5, win_h=0.6, depth=0.5, blinds=0, lamps=0))
    out = rect(18, 18, centre, turn)
    m.block(out, up(78), up(78.6), CREAM, under=True)
    m.skin(shaft, up(78.6), up(82), BRICK)
    for i, (p, q) in enumerate(sides(out)):
        w = Wall(m, p, q)
        facing = np.degrees(np.arctan2(w.n[1], w.n[0]))
        m.sign("TRIBUNE", (*w.at(w.length / 2, -0.2), up(80.2)), facing, 2.9, (0.70, 0.62, 0.45), thick=0.35, width=16.5)
    stage = rect(15, 15, centre, turn)
    m.flat(shaft, up(82), CREAM)
    for p, q in sides(stage):  # three tall arched openings, then the clock
        w = Wall(m, p, q)
        w.draw(up(82), up(89.5), [(up(83), up(87.6), even(w.length, 3, 2.6))], Look(CREAM, (0.09, 0.05, 0.03), BRICK, depth=0.6, bars=0.0))
        if m.near:
            for u0, u1 in even(w.length, 3, 2.6):
                disc(m, w, (u0 + u1) / 2, up(87.6), 1.3, (0.09, 0.05, 0.03), 0.02, 12)
    m.block(rect(17, 17, centre, turn), up(89.5), up(90.6), CREAM, under=True)
    clock = rect(13.5, 13.5, centre, turn)
    m.block(clock, up(90.6), up(94.6), CREAM)
    for p, q in sides(clock):
        w = Wall(m, p, q)
        disc(m, w, w.length / 2, up(93), 2.3, CREAM, 0.5)
        disc(m, w, w.length / 2, up(93), 1.9, (0.03, 0.03, 0.03), 1.0)
    m.loft([(rect(13.5, 13.5, centre, turn), up(94.6)), (rect(5.5, 5.5, centre, turn), up(105))], COPPER, smooth=False)
    m.block(rect(5.8, 5.8, centre, turn), up(105), up(107.4), COPPER)
    m.tube([(*centre, up(107)), (*centre, up(121))], [0.22, 0.08], WHITE, sides=6)


@landmark("oakland_city_hall", refs=["https://en.wikipedia.org/wiki/Oakland_City_Hall"], near_m=70, show_m=7000)
def oakland_city_hall(m: Model) -> None:
    """White granite and terra cotta, 1914: a broad base, ten office floors and a clock tower on top."""
    up, centre, turn = m.site.up, (2.5, -1), -28
    stone = (0.62, 0.60, 0.54)
    wall = Style("punched", wall=stone, glass=(0.06, 0.06, 0.06), bay=2.9, storey=3.7, win_w=0.45, win_h=0.55, depth=0.3)
    columns = Style("punched", wall=stone, bay=4.6, storey=15.5, win_w=0.5, win_h=0.78, sill=0.1, depth=1.0, blinds=0, lamps=0)
    base(m, m.site.outline, up(28), columns, stone)
    office = rect(24, 34, centre, turn)
    grids(m, office, up(28), up(73), wall)
    m.block(inset(office, -1.2), up(73), up(74.2), stone, under=True)
    grids(m, inset(office, 0.8), up(74.2), up(78), wall, 1)
    m.flat(inset(office, 0.8), up(78), stone)
    for size, low, high in ((14, 78, 88), (10.5, 88, 97)):
        ring = rect(size, size, centre, turn)
        for p, q in sides(ring):
            w = Wall(m, p, q)
            w.draw(up(low), up(high), [(up(low + 1.5), up(high - 4.2), even(w.length, 3, size * 0.16))], Look(stone, (0.07, 0.07, 0.07), depth=0.5, bars=0))
            if low == 88:
                disc(m, w, w.length / 2, up(94.6), 1.6, (0.04, 0.05, 0.05), 0.6)
        m.block(rect(size + 1.4, size + 1.4, centre, turn), up(high), up(high + 0.8), stone, under=True)
    lantern = ellipse(6.5, 6.5, 8, centre)
    m.walls(lantern, up(97.8), up(102), Style("punched", wall=stone, bay=2.4, storey=4.2, win_w=0.5, win_h=0.7, blinds=0, lamps=0))
    dome = [(ellipse(7 * r, 7 * r, 8, centre), up(z)) for r, z in ((1.0, 102), (0.85, 103.8), (0.5, 105.2), (0.2, 105.9), (0.06, 110))]
    m.loft(dome, (0.50, 0.49, 0.43))
    flag_pole(m, 20, 26, 0, 14)
