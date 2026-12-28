"""The Century cinema at 1901 Junipero Serra Boulevard, Daly City, beside the track from s -3100 to -2920.

It opened in 2002 in beige and was painted grey and white later. This is how it looked in 2025: BART's Cab Cam of
that year (yYVpPqd66FA, 1:46 to 1:47) and a photo from a train window (Cinema Treasures 497503) agree. The 2023 film
(Tunnel Vision, 13:46 to 13:55) still shows the beige, and was used for sizes only.

Where walls stand and how high they are: USGS lidar. Sizes on the track side were read off the photo and the film's
frame at 13:53, with the cameras matched to the lidar's corners. x runs east, y north, both in metres from the site's middle.
"""
from __future__ import annotations

import numpy as np

from landmark_kit import DARK_GLASS, GRAVEL, Model, Style, landmark, mix, rect

WHITE_WALL, GREY_WALL, SHOP_BAND, TOWER_WALL = (0.46, 0.465, 0.46), (0.148, 0.148, 0.152), (0.10, 0.102, 0.104), (0.12, 0.121, 0.12)
TEAL, OCHRE, RED = (0.03, 0.34, 0.31), (0.42, 0.27, 0.10), (0.42, 0.035, 0.03)
PALE_BAND, FIN = (0.27, 0.36, 0.33), (0.36, 0.37, 0.37)
FRAME, PANE, LIT_PANE, STACK_GLASS = (0.05, 0.07, 0.065), (0.13, 0.19, 0.175), (0.24, 0.27, 0.15), (0.035, 0.05, 0.05)
SHOPS = Style("bands", wall=SHOP_BAND, glass=DARK_GLASS, bay=4.0, storey=4.6, win_h=0.78, sill=0.06, depth=0.3, fin=0.12, lamps=0.12)

WEST, SHOP_FRONT = -27.0, -28.4   # the front's wall towards the track, and the shops below it
NORTH_END, MIDDLE, SOUTH_WALL, STACK_END = 43.0, 3.7, -31.0, -38.0
WHITE_TOP, FRONT_TOP, STACK_TOP = 28.9, 26.2, 17.7


@landmark("daly_city_century", refs=["https://cinematreasures.org/theaters/13381/photos/497503", "https://cinematreasures.org/theaters/13381/photos/257553",
                                     "BART Cab Cam yYVpPqd66FA (2025) at 1:47", "Tunnel Vision (2023) at 13:53, for sizes"], near_m=900, show_m=5000)
def daly_city_century(m: Model) -> None:
    """A white box with three tall windows, a grey front with the name on it, sun fins stacked round its corner, a dark
    tower beside them, and the teal CENTURY blade. The east side is ASSUMED plain."""
    shops(m)
    white_box(m)
    front(m)
    stack(m)
    blade(m)


def west_window(m: Model, x: float, north: float, south: float, z0: float, z1: float, columns: int, rows: int, pane, proud: float) -> None:
    """A tall window in a wall that faces the track: panes, bars, and a frame that stands proud of the wall or, below 0, sits in it."""
    face = x - max(proud, 0.02)
    lit = lambda k: mix(pane, STACK_GLASS, 0.35) if k % 2 else pane  # noqa: E731
    if not m.near:
        m.panel((face, north), (face, south), z0, z1, mix(pane, FRAME, 0.25), "glass")
        return
    for k in range(rows):
        a, b = z0 + (z1 - z0) * k / rows, z0 + (z1 - z0) * (k + 1) / rows
        m.panel((face, north), (face, south), a, b, lit(k), "glass")
    if proud > 0:  # the box's sides, top and foot
        m.box(((face + x) / 2 + 0.01, (north + south) / 2, z0 - 0.12), (x - face, north - south + 0.24, 0.12), FRAME)
        m.box(((face + x) / 2 + 0.01, (north + south) / 2, z1), (x - face, north - south + 0.24, 0.12), FRAME)
        for y in (north + 0.06, south - 0.06):
            m.box(((face + x) / 2 + 0.01, y, z0), (x - face, 0.12, z1 - z0), FRAME, under=False)
    bar = 0.07
    for k in range(columns + 1):
        y = north + (south - north) * k / columns
        m.box((face - 0.03, y, z0), (bar, 0.2 if k in (0, columns) else 0.11, z1 - z0), FRAME, under=False)
    for k in range(rows + 1):
        z = z0 + (z1 - z0) * k / rows
        m.box((face - 0.035, (north + south) / 2, z - 0.09), (bar, north - south, 0.18), FRAME)
        if k < rows:  # the thin bar in the upper part of every pane
            m.panel((face, north), (face, south), z + 0.72 * (z1 - z0) / rows, z + 0.72 * (z1 - z0) / rows + 0.07, FRAME, out=0.02)


def joints(m: Model, x: float, north: float, south: float, levels, rgb) -> None:
    """The grooves between the wall's concrete panels, level ones and upright ones."""
    if not m.near:
        return
    dark = mix(rgb, (0, 0, 0), 0.3)
    for z in levels:
        m.panel((x, north), (x, south), z, z + 0.07, dark, out=0.015)
    for y in np.arange(south + 6.4, north - 1.0, 6.4):
        m.panel((x, y + 0.035), (x, y - 0.035), levels[0], levels[-1], dark, out=0.015)


def shops(m: Model) -> None:
    """Glass shop fronts under a grey band, which at the south end runs on as the curved canopy over the box office."""
    m.walls(rect(29.7 - SHOP_FRONT, NORTH_END - STACK_END, ((29.7 + SHOP_FRONT) / 2, (NORTH_END + STACK_END) / 2)), 0.0, 4.6, SHOPS)
    ring = m.site.outline
    m.skin(ring, 4.6, 6.1, SHOP_BAND)
    m.flat(ring, 6.1, GRAVEL)
    m.flat(ring, 4.6, (0.30, 0.30, 0.29), down=True)
    m.block(rect(WEST - SHOP_FRONT + 2, NORTH_END - 2.5 - MIDDLE, ((WEST + 2 + SHOP_FRONT) / 2, (NORTH_END - 2.5 + MIDDLE) / 2)), 6.1, 9.6, SHOP_BAND)
    for x, y in ((-28.0, -38.8), (-23.0, -42.4), (-16.5, -43.3), (-10.0, -42.0)):  # red mosaic columns under the canopy
        m.tube([(x, y, 0.0), (x, y, 4.6)], 0.42, (0.22, 0.025, 0.02), "matte", 8 if m.near else 4)


def white_box(m: Model) -> None:
    box = rect(55.0, 46.0, (2.5, 20.0))
    m.block(box, 0.0, WHITE_TOP - 1.4, WHITE_WALL, top_rgb=GRAVEL)
    m.parapet(box, WHITE_TOP - 1.4, 1.4, WHITE_WALL, 0.35)
    m.block(rect(6.0, 3.4, (-23.0, 44.7)), 0.0, 25.0, WHITE_WALL)   # the stair head between the cinema and the garage
    east = rect(26.0, 35.0, (17.0, -20.5))
    m.block(east, 0.0, STACK_TOP, WHITE_WALL, top_rgb=GRAVEL)
    m.parapet(east, STACK_TOP, 0.9, WHITE_WALL, 0.35)
    if m.near:
        m.roof_plant(rect(40.0, 20.0, (5.0, 13.0)), WHITE_TOP - 1.4, 6, 2.2)
        m.roof_plant(rect(18.0, 22.0, (18.0, -20.0)), STACK_TOP, 4, 2.0)
    joints(m, -25.0, NORTH_END, MIDDLE, (9.7, 13.4, 17.1, 20.8, 24.5, 27.6), WHITE_WALL)
    for north in (40.0, 26.6, 14.0):
        west_window(m, -25.0, north, north - 6.0, 14.4, 25.6, 4, 3, PANE, 0.45)


def front(m: Model) -> None:
    ring = np.array([(WEST, SOUTH_WALL), (4.0, SOUTH_WALL), (4.0, MIDDLE), (WEST, MIDDLE)])
    m.block(ring, 4.6, FRONT_TOP - 1.2, GREY_WALL, top_rgb=GRAVEL)
    m.parapet(ring, FRONT_TOP - 1.2, 1.2, GREY_WALL, 0.35)
    joints(m, WEST, MIDDLE, SOUTH_WALL, (6.2, 9.8, 13.9, 18.4, 22.9, 25.2), GREY_WALL)
    for z0, z1 in ((6.4, 13.0), (14.9, 22.2)):
        west_window(m, WEST, -4.4, -9.7, z0, z1, 2, 2, LIT_PANE, 0.0)
    m.panel((-8.6, SOUTH_WALL), (-3.6, SOUTH_WALL), 18.6, 22.8, mix(LIT_PANE, STACK_GLASS, 0.6), "glass", out=0.03)
    tower = rect(7.0, 8.0, (0.5, -34.4))
    m.block(tower, 0.0, FRONT_TOP + 0.4, TOWER_WALL)
    for text, z, tall, wide in (("CENTURY", 22.55, 2.1, 13.4), ("THEATRES", 20.2, 0.95, 11.6)):
        if m.near:
            m.sign(text, (WEST - 0.10, -23.1, z), 180, tall * 1.07, (0.62, 0.60, 0.58), thick=0.0, width=wide + 0.35)
        m.sign(text, (WEST - 0.25, -23.1, z), 180, tall, RED, thick=0.16, width=wide)


def stack(m: Model) -> None:
    """The glass corner: two pale bands over dark glass, with a sun fin at every floor of it, round to the tower."""
    ring = np.array([(-28.0, STACK_END), (-3.0, STACK_END), (-3.0, SOUTH_WALL), (WEST, SOUTH_WALL), (WEST, -16.4), (-28.0, -16.4)])
    seen = [(ring[5], ring[0]), (ring[0], ring[1])]  # towards the track, and south
    m.flat(ring, STACK_TOP - 0.6, GRAVEL)
    m.panel(ring[4], ring[5], 6.1, STACK_TOP, GREY_WALL)
    for p, q in seen:
        m.panel(p, q, 6.1, 8.9, GREY_WALL)
        m.panel(p, q, 8.9, 14.7, STACK_GLASS, "glass")
        m.panel(p, q, 10.5, 11.1, mix(LIT_PANE, STACK_GLASS, 0.3), "glass", out=0.02)
        m.panel(p, q, 14.7, STACK_TOP, PALE_BAND, "metal")
    for z in (8.9, 10.1, 11.3, 12.5, 13.6, 14.7, 16.2, STACK_TOP - 0.12):
        if m.near:
            m.box((-28.3, (-16.2 + STACK_END - 0.6) / 2, z), (0.7, -16.2 - STACK_END + 0.6, 0.12), FIN, "metal")
            m.box((-15.35, STACK_END - 0.3, z), (24.7, 0.7, 0.12), FIN, "metal")
        else:
            for p, q in seen:
                m.panel(p, q, z, z + 0.2, FIN, out=0.05)


def blade(m: Model) -> None:
    """The sign that stands out from the wall, read from both ways along the track. Lidar: 3 m out, top at 31.8 m."""
    y, outer, inner, foot, top = 1.9, -30.0, -28.0, 14.2, 31.8
    half = 0.25
    for side, way in ((y - half, 1), (y + half, -1)):  # its two faces, then its edges
        corners = [(outer, side, foot), (inner, side, foot), (inner, side, top - 1.0), (outer, side, top)]
        m.quad("matte", corners[::way], TEAL)
    m.panel((outer, y + half), (outer, y - half), foot, top, TEAL)
    m.panel((inner, y - half), (inner, y + half), foot, top - 1.0, OCHRE)
    m.quad("matte", [(outer, y - half, top), (inner, y - half, top - 1.0), (inner, y + half, top - 1.0), (outer, y + half, top)], OCHRE)
    m.box(((outer + inner) / 2, y, foot - 0.15), (inner - outer, 2 * half + 0.1, 0.15), OCHRE)
    levels = [30.2 - 1.78 * k for k in range(9)]
    for z in levels:
        m.box(((outer + inner) / 2, y, z), (inner - outer + 1.3, 2 * half + 0.5, 0.14), FIN, "metal")
    for z in (27.1, 25.4, 16.4):  # the arms back to the wall
        m.beam((inner, y, z), (WEST, y, z), 0.25, (0.35, 0.12, 0.05), "matte")
    if not m.near:
        return
    for k, letter in enumerate("CENTURY"):
        z = (levels[k] + levels[k + 1]) / 2 + 0.07
        for facing, side in ((270, -1), (90, 1)):
            m.sign(letter, ((outer + inner) / 2, y + side * (half + 0.03), z), facing, 1.30, (0.60, 0.58, 0.56), thick=0.0)
            m.sign(letter, ((outer + inner) / 2, y + side * (half + 0.07), z), facing, 1.15, RED, thick=0.0)
