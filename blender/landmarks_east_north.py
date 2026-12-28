"""East Bay landmarks from West Oakland's 7th Street to Richmond that landmarks_east.py does not hold.
Registered with the rest: build them with landmarks_east.py.

Heights come from the lidar and go through up(). Shapes and colours were read off the photos named in refs and off
the two ride films (the 4K film north to MacArthur, the Cab Cam south); none is used as a picture on a model.
"""
from __future__ import annotations

import random

import numpy as np

from landmark_faces import DARK_STEEL, Look, Wall, disc, even, grids, groups, rim, shrunk, sides, storeys
from landmark_kit import (ASPHALT, CONCRETE, DARK_GLASS, GRAVEL, SINK_M, STEEL, WHITE, Model, Style, anticlockwise, inset,
                          landmark, mix, rect)

ROOF = (0.40, 0.40, 0.38)


def part(m: Model, osm: str) -> dict:
    """One of the landmark's buildings by its OpenStreetMap id."""
    return next(p for p in m.site.parts if p["osm"] == osm)


# ------------------------------------------------------------------ Oakland

@landmark("esthers_orbit_room", refs=["https://localwiki.org/oakland/Esther%27s_Orbit_Room"], near_m=350, show_m=2000)
def esthers_orbit_room(m: Model) -> None:
    """The last of 7th Street's blues clubs and the bright green shop beside it, as the film passes them at 38:14. The green,
    and the purple ground floor of the shop's east wall, are the Cab Cam's (northbound 4:16, southbound 3:01), which has no
    colour grade. The murals are left plain: they change, and a copied picture would be a photo texture."""
    up = m.site.up
    green = Look((0.095, 0.28, 0.010), (0.05, 0.10, 0.11), (0.06, 0.18, 0.008), depth=0.3)
    purple, sign = (0.075, 0.018, 0.075), (0.16, 0.022, 0.018)
    grey, white = Look((0.30, 0.33, 0.40), DARK_GLASS), Look((0.60, 0.60, 0.62), DARK_GLASS)
    for osm, look, top in (("w121551549", white, 9.3), ("w310613055", Look((0.42, 0.42, 0.50)), 9.4), ("w473066798", grey, 12.2)):
        ring = part(m, osm)["outline"]
        for i, (p, q) in enumerate(sides(ring)):
            w = Wall(m, p, q)
            street = w.n[1] < -0.8  # the side on 7th Street
            w.draw(-SINK_M, up(top), [(0.4, 3.0, [(1.0, 2.2), (w.length - 3.0, w.length - 1.0)])] if street and w.length > 5 else [], look)
        m.flat(ring, up(top - 0.5), ASPHALT)
        rim(m, ring, up(top - 0.5), up(top), look.wall)
    ring, top = part(m, "w310613054")["outline"], up(14.7)
    m.flat(ring, top - 0.9, ASPHALT)
    rim(m, ring, top - 0.9, top, green.wall)
    for p, q in sides(ring):
        w = Wall(m, p, q)
        if w.n[1] < -0.8 and w.length > 2:  # the shop front: tall windows between pilasters under a deep cornice
            w.draw(-SINK_M, top, [(0.5, 4.3, even(w.length, 2, 1.9)), (5.4, 7.6, even(w.length, 2, 1.9))], green)
            for z, out, tall in ((top - 0.9, 0.9, 0.35), (top - 1.4, 0.5, 0.5), (4.5, 0.25, 0.4)):
                w.proud(0, w.length, z, z + tall, out, green.wall)
        else:
            w.draw(-SINK_M, top, [(6.2, 7.3, [(6.0, 6.9), (12.0, 12.9)])] if w.length > 15 else [], green)
        if w.n[0] > 0.8 and w.length > 15:  # the wall over the car park: purple below and a red sign
            w.patch(1.2, w.length, 0.0, 3.0, purple, out=0.04)
            w.proud(2.0, 12.0, 3.3, 4.1, 0.15, sign)
    if m.near:
        m.tube([(11, -4, top - 0.9), (11, -4, top + 1.6)], 0.35, STEEL)


@landmark("glenn_dyer", refs=["https://www.openstreetmap.org/way/582034702"], near_m=450, show_m=5000)
def glenn_dyer(m: Model) -> None:
    """The old county jail by the tunnel mouth: blank tan walls with thin upright slits. Plan off the lidar, colour and slits
    off the film at 40:45; the sides the film does not show are ASSUMED alike."""
    up = m.site.up
    ring = np.array([(-10, -6), (-5, -12), (-9, -22), (-1, -29), (7, -32), (12, -31), (19, -22), (28, -2), (25, 4), (33, 13), (31, 16), (13, 21), (8, 14), (0, 11), (-6, 8)], float)
    tan = Look((0.485, 0.405, 0.35), (0.04, 0.04, 0.04), depth=0.25, bars=0, blinds=0, lamps=0.0)
    m.block(m.site.outline, -SINK_M, up(19), tan.wall, top_rgb=GRAVEL)
    low, top = up(19), up(60)
    for p, q in sides(ring):
        w = Wall(m, p, q)
        n = max(1, round(w.length / 4.6))
        slits = even(w.length, n, 0.55) if w.length > 4 else []
        w.draw(low, top, storeys(low + 1.5, 9.4, 4, 1.2, 7.6, slits), tan)
    m.flat(ring, top - 1, ROOF)
    rim(m, ring, top - 1, top, tan.wall)
    m.block(shrunk(ring, 0.6), top - 1, up(63.2), mix(tan.wall, (0, 0, 0), 0.15), top_rgb=ROOF)


@landmark("city_towers", refs=["https://en.wikipedia.org/wiki/Acorn,_Oakland,_California"], near_m=450, show_m=5000)
def city_towers(m: Model) -> None:
    """Three twelve-storey blocks of 1970s flats over the freeway in Acorn. Pale walls, rows of small windows; the exact colour
    is ASSUMED from a distant view in the film."""
    cream = Style("punched", wall=(0.58, 0.53, 0.42), glass=DARK_GLASS, bay=3.4, storey=2.75, win_w=0.55, win_h=0.48, depth=0.15)
    for p in m.site.parts:
        ring, low, top = p["outline"], p["lidar"]["ground"], p["lidar"]["roof"]
        m.skin(ring, m.site.up(low) - SINK_M, m.site.up(low), CONCRETE)
        grids(m, ring, m.site.up(low), m.site.up(top), cream, 3)
        m.flat(ring, m.site.up(top), GRAVEL)
        m.skin(ring, m.site.up(top), m.site.up(top) + 0.8, cream.wall)
        middle = ring.mean(0)
        m.block(middle + (ring - middle) * 0.38, m.site.up(top), m.site.up(p["lidar"]["top"]), cream.wall, top_rgb=ROOF)


@landmark("northgate_grandview", refs=["https://www.openstreetmap.org/way/406235593"], near_m=350, show_m=2500)
def northgate_grandview(m: Model) -> None:
    """The red block over the north mouth of the Oakland tunnel, as the southbound Cab Cam sees it at 2:05."""
    ring, up = m.site.outline, m.site.up
    red = Look((0.21, 0.115, 0.098), (0.10, 0.14, 0.17), (0.40, 0.38, 0.35))  # dull: the film's colours turn a strong red orange
    top = up(24.6)
    for p, q in sides(ring):
        w = Wall(m, p, q)
        n = max(1, round(w.length / 7.5))
        w.draw(-SINK_M, top, storeys(0.4, 3.25, 5, 0.9, 2.3, groups(w.length, n, (1.8, 1.0), 2.0) if w.length > 6 else []), red)
        if m.near and w.length > 6:
            w.proud(0, w.length, 3.5, 3.75, 0.12, mix(red.wall, (0, 0, 0), 0.3))
    m.flat(ring, top - 0.8, GRAVEL)
    rim(m, ring, top - 0.8, top, red.wall)
    if m.near:
        m.roof_plant(ring, top - 0.8, 5, 2.0)


SKY_X, SKY_Y, SKY_AT = np.array([0.977, -0.211]), np.array([0.213, 0.977]), np.array([-29.0, -44.0])


@landmark("skylyne", refs=["https://www.bxp.com/properties/the-skylyne-at-temescal"], near_m=550, show_m=7000)
def skylyne(m: Model) -> None:
    """The tower by MacArthur station, 2020: pale strips on grey, 24 floors, at the north end, a dark wing to the south, and a car park
    behind red-brown fins along the freeway. (The lidar's 136 m was the crane that built it.)"""
    up = m.site.up

    def spot(u, v):  # u metres away from the freeway, v metres north along it
        return SKY_AT + SKY_X * u + SKY_Y * v

    def outline(corners):
        return np.array([spot(*c) for c in corners])

    grey = Style("punched", wall=(0.25, 0.255, 0.255), glass=(0.07, 0.15, 0.21), bay=2.65, storey=3.15, win_w=0.5, win_h=0.7, sill=0.15, depth=0.15, blinds=0.2)
    dark = Style("punched", wall=(0.12, 0.135, 0.15), glass=(0.09, 0.17, 0.22), bay=2.65, storey=3.1, win_w=0.5, win_h=0.68, sill=0.15, depth=0.15, blinds=0.2)
    glass = Style("curtain", glass=(0.06, 0.20, 0.28), frame=(0.10, 0.14, 0.17), bay=1.6, storey=3.15, fin=0.05)
    ring, podium = m.site.outline, up(34)
    m.block(ring, -SINK_M, podium, (0.20, 0.20, 0.20), top_rgb=(0.14, 0.18, 0.09))  # a roof garden on the car park
    tower = outline([(3, 47), (28, 47), (28, 96), (9, 96), (9, 93), (3, 93)])
    walls = sides(tower)
    grids(m, tower, 0, up(98), grey, skip=(3, 4))
    for i in (0, 1, 2, 5):
        _skylyne_strips(Wall(m, *walls[i]), up(98), grey.bay)
    for p, q in (walls[3], walls[4]):
        m.wall(p, q, 0, up(94), glass)  # the glass corner
        m.panel(p, q, up(94), up(98), (0.05, 0.06, 0.07))
    m.flat(tower, up(97), ROOF)
    m.block(outline([(8, 58), (23, 58), (23, 84), (8, 84)]), up(97), up(103.5), (0.27, 0.255, 0.235), top_rgb=ROOF)  # the photos' beige-grey screen
    wing = outline([(1, 0), (38, 0), (38, 20), (20, 20), (20, 47), (1, 47)])
    grids(m, wing, podium, up(63), dark, skip=(4,))  # the tower covers that side, but for its last two metres
    m.panel(spot(3, 47), spot(1, 47), podium, up(63), dark.wall)
    m.flat(wing, up(62.4), (0.16, 0.22, 0.10))
    _skylyne_fins(m, spot, up)


def _skylyne_strips(w: Wall, top: float, bay: float) -> None:
    """Pale strips up the grey wall between its windows, and dark glass down both ends, as on the freeway front in
    photos (the south and east sides are ASSUMED alike). A wall all in one pale tone vanished into a pale sky."""
    pale, glass, corner = (0.52, 0.53, 0.535), (0.03, 0.075, 0.095), 1.5
    merged = 1 if w.m.near else 2  # the far model draws two windows as one (landmark_faces.py grid)
    bays = max(1, round(w.length / bay / merged))
    for k in range(1, bays):
        u, half = w.length * k / bays, 0.36 * merged
        if corner < u - half and u + half < w.length - corner:
            w.proud(u - half, u + half, 0, top, 0.18, pale) if w.m.near else w.patch(u - half, u + half, 0, top, pale, out=0.3)
    for u in (0.0, w.length - corner):
        w.patch(u, u + corner, 0, top, glass, out=0.1 if w.m.near else 0.3)


def _skylyne_fins(m: Model, spot, up) -> None:
    """Red-brown fins, three floors high, along the freeway."""
    w = Wall(m, spot(-0.2, 46.5), spot(-0.2, 0))
    rust, gap = (0.30, 0.085, 0.055), (0.11, 0.04, 0.03)
    low, top = 4.0, up(35.5)
    w.patch(0, w.length, low, top, gap, out=0.25)
    step = 0.75 if m.near else 2.2
    for k in range(int(w.length / step)):
        u = k * step
        if m.near:
            w.proud(u, u + 0.4, low, top, 0.7, mix(rust, WHITE, 0.12 * (k % 3)), back=0.3)
        else:
            w.patch(u, u + 1.2, low, top, rust, out=0.9)


@landmark("macarthur_commons", refs=["https://www.bart.gov/about/business/tod/completed", "https://www.bxp.com/properties/the-skylyne-at-temescal"], near_m=500, show_m=3500)
def macarthur_commons(m: Model) -> None:
    """Three six-storey blocks beside the station: the one on the freeway dark blue-grey with bright green uprights, the other
    two red-brown and white in turn. Seen in the photos of the tower next door; their courtyards are ASSUMED."""
    up = m.site.up
    glass = (0.08, 0.13, 0.16)
    navy = Look((0.06, 0.075, 0.095), glass, WHITE, bars=0.0)
    red, white = Look((0.27, 0.085, 0.05), glass, bars=0.0), Look((0.62, 0.61, 0.58), glass, bars=0.0)
    for p in m.site.parts:
        ring, low, roof = p["outline"], up(p["lidar"]["ground"]), up(p["lidar"]["roof"])
        by_freeway = p["osm"] == "w1040679372"
        first = low + 4.2
        merged = 1 if m.near else 2  # from far away one window stands for two by two
        floors = 6 // merged
        storey = (roof - first) / floors
        for a, b in sides(ring):
            w = Wall(m, a, b)
            w.draw(low - SINK_M, first, [(low + 0.4, low + 3.5, even(w.length, max(1, round(w.length / 5)), 3.4) if m.near and w.length > 5 else [])], Look(CONCRETE, DARK_GLASS, DARK_STEEL, depth=0.4))
            panels = max(1, round(w.length / 9.0))
            for k in range(panels):
                u0, u1 = w.length * k / panels, w.length * (k + 1) / panels
                look = navy if by_freeway else (red if k % 2 == 0 else white)
                gaps = [(u0 + g0, u0 + g1) for g0, g1 in even(u1 - u0, max(1, round((u1 - u0) / 3.2 / merged)), 1.7 * merged)] if u1 - u0 > 3 * merged else []
                w.draw(first, roof + 0.8, storeys(first, storey, floors, 0.18 * storey, 0.75 * storey, gaps), look, u0, u1)
                if by_freeway and w.length > 20:
                    (w.proud(u0 + 0.1, u0 + 0.6, first, roof + 0.4, 0.5, (0.22, 0.50, 0.03)) if m.near
                     else w.patch(u0, u0 + 0.9, first, roof + 0.4, (0.22, 0.50, 0.03), out=0.6))
        m.flat(ring, roof, (0.55, 0.55, 0.53))
        rim(m, ring, roof, roof + 0.8, (0.45, 0.45, 0.44))
        if m.near:
            m.roof_plant(ring, roof, 5, 2.2)


HOSPITAL = ["https://hdrinc.com/node/4378"]
PANES = [(0.01, 0.34, 0.50)] * 5 + [(0.10, 0.20, 0.27)] * 4 + [(0.70, 0.40, 0.01)] * 3 + [(0.65, 0.16, 0.01), (0.25, 0.42, 0.02), (0.32, 0.01, 0.09)]


@landmark("benioff_oakland", refs=HOSPITAL, near_m=500, show_m=3500)
def benioff_oakland(m: Model) -> None:
    """The children's hospital's outpatient building at 52nd Street, under the track: a patchwork of coloured panes over an open
    columned floor, next to the older yellow block with red columns. Which pane has which colour is drawn at random."""
    up = m.site.up
    ring, first, storey = part(m, "w582010500")["outline"], 8.0, 4.7
    roof = first + 4 * storey
    cream = Look((0.66, 0.53, 0.35), (0.07, 0.12, 0.15), WHITE, depth=0.25)
    frame = (0.60, 0.62, 0.63)
    sunk = inset(ring, 3.0)
    chance = random.Random(m.key + " panes")  # its own dice, so both models get the same patchwork
    for p, q in sides(sunk):
        w = Wall(m, p, q)
        if w.length > 1:
            m.wall(p, q, -SINK_M, first, Style("curtain", glass=DARK_GLASS, frame=(0.35, 0.36, 0.37), bay=3, storey=4, fin=0))
    m.flat(ring, first, CONCRETE, down=True)
    for p, q in sides(ring):
        w = Wall(m, p, q)
        _benioff_wall(m, w, first, storey, roof, cream, frame, chance)
        for u in np.arange(0.8, w.length - 0.5, 5.6) if w.length > 12 else ():
            m.tube([(*w.at(u, -0.8), -1), (*w.at(u, -0.8), first)], 0.5, (0.33, 0.34, 0.36), "matte", 8 if m.near else 4)
    m.flat(ring, roof - 0.6, (0.6, 0.6, 0.58))
    rim(m, ring, roof - 0.6, roof, frame)
    m.block(rect(30, 18, (-35, -6), 7), roof - 0.6, up(61.6), (0.50, 0.60, 0.66), top_rgb=ROOF)
    _benioff_old(m, up)


def _benioff_wall(m: Model, w: Wall, first, storey, roof, cream: Look, frame, chance: random.Random) -> None:
    """South and west: cream at one end with a few windows in coloured boxes, coloured panes for the rest."""
    south, west = w.n[1] < -0.9 and w.length > 20, w.n[0] < -0.8 and w.length > 20
    if not (south or west):
        n = max(1, round(w.length / 4.5))
        w.draw(first, roof, storeys(first, storey, 4, 1.2, 3.3, even(w.length, n, 2.2) if w.length > 5 else []), cream)
        return
    start = 1.0 if south else 16.5  # the patchwork's left end, off the architect's pictures
    if west:
        w.draw(first, roof, storeys(first, storey, 4, 1.2, 3.3, [(2.0, 4.2), (6.6, 8.8), (14.0, 15.4)]), cream, 0, start)
        w.patch(11.0, 13.0, first, roof, (0.03, 0.05, 0.06), "glass", out=0.1)  # the dark stair
    else:
        w.draw(first, roof, [], cream, 0, start)
    n = round((w.length - start) / 1.45)
    wide = (w.length - start) / n
    for k in range(4):
        z = first + k * storey
        w.patch(start, w.length, z, z + 0.35, frame)
        for low, high in ((0.35, 1.45), (1.45, 3.55), (3.55, storey)):
            for j in range(n):
                share = 0.45 if low == 1.45 else 1.0  # the middle row is mostly clear window
                rgb = chance.choice(PANES) if chance.random() < share else (0.06, 0.13, 0.17)
                w.patch(start + j * wide, start + (j + 1) * wide, z + low, z + high, rgb, "glass" if rgb[0] < 0.2 else "matte")
        if not m.near:
            continue
        w.proud(start, w.length, z + storey - 0.12, z + storey, 0.9, WHITE)  # sunshade
        for level in (1.45, 3.55):
            w.patch(start, w.length, z + level - 0.05, z + level + 0.05, frame, out=0.05)
    for j in range(n + 1 if m.near else 0):
        u = start + j * wide
        w.patch(u - 0.05, u + 0.05, first, roof, frame, out=0.06)


def _benioff_old(m: Model, up) -> None:
    """The yellow-beige block to the east, with its wide flat eaves."""
    ring, roof = part(m, "w582010499")["outline"], up(50.4)
    yellow = Look((0.58, 0.40, 0.17), (0.07, 0.10, 0.11), (0.35, 0.40, 0.36), depth=0.3)
    salmon = (0.50, 0.17, 0.10)
    for p, q in sides(ring):
        w = Wall(m, p, q)
        n = max(1, round(w.length / 5.2))
        gaps = even(w.length, n, 3.3) if w.length > 5 else []
        w.draw(-SINK_M, roof, storeys(0.6, 4.1, 5, 1.1, 3.0, gaps), yellow)
        for k in range(n + 1 if m.near and w.length > 12 else 0):
            u = min(max(w.length * k / n, 0.4), w.length - 0.4)
            w.proud(u - 0.4, u + 0.4, -1, 8.5, 0.5, salmon)
    wide = inset(ring, -1.6)
    m.skin(wide, roof, roof + 0.6, (0.30, 0.22, 0.14))
    m.flat(wide, roof, (0.24, 0.18, 0.12), holes=[ring], down=True)
    m.flat(wide, roof + 0.6, GRAVEL)
    m.block(rect(26, 14, (24, 2), 10), roof + 0.6, up(60.2), (0.45, 0.47, 0.48), top_rgb=ROOF)


# ------------------------------------------------------------------ Berkeley, El Cerrito, Richmond

@landmark("sather_tower", refs=["https://en.wikipedia.org/wiki/Sather_Tower", "https://commons.wikimedia.org/wiki/File:Sather_Tower_Campanile_April2015_eastface.jpg"], near_m=400, show_m=6000, hide=False,
          hide_more=[[[15630.42, 14995.28], [15640.64, 14998.08], [15637.93, 15007.96], [15627.72, 15005.16]]])  # the far city's plain block for it
def sather_tower(m: Model) -> None:
    """The Campanile at UC Berkeley, 93.6 m to the tip, against the hills. Stage heights are read off a photo by proportion."""
    granite, pale = (0.50, 0.50, 0.47), (0.62, 0.62, 0.59)
    wide, turn = 10.6, 16  # the campus grid leans this way, ASSUMED from the map
    shaft = rect(wide, wide, turn_deg=turn)
    m.skin(shaft, -SINK_M, 58, granite)
    for p, q in sides(shaft):
        w = Wall(m, p, q)
        disc(m, w, w.length / 2, 52, 2.6, pale, 0.3 if not m.near else 0.06)
        disc(m, w, w.length / 2, 52, 2.2, granite, 0.7 if not m.near else 0.1)
        if not m.near:
            continue
        for z in range(6, 46, 8):
            w.patch(w.length / 2 - 0.25, w.length / 2 + 0.25, z, z + 2, (0.03, 0.03, 0.03), out=0.02)
        for angle, long in ((55, 1.9), (170, 1.3)):  # the hands
            c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
            tip = w.at(w.length / 2 + c * long, 0.16)
            m.beam((*w.at(w.length / 2, 0.16), 52), (*tip, 52 + s * long), 0.2, (0.02, 0.02, 0.02), "matte")
    m.block(rect(11.4, 11.4, turn_deg=turn), 58, 59, pale, under=True)
    belfry = rect(10.0, 10.0, turn_deg=turn)
    for p, q in sides(belfry):
        w = Wall(m, p, q)
        w.draw(59, 68.5, [(60, 66.5, even(w.length, 3, 2.0, 0))], Look(granite, (0.04, 0.045, 0.05), depth=0.9, bars=0, blinds=0, lamps=0))
    m.block(rect(12.0, 12.0, turn_deg=turn), 68.5, 69.8, pale, under=True)
    m.block(rect(10.6, 10.6, turn_deg=turn), 69.8, 71.5, pale)
    for x, y in rect(9.4, 9.4, turn_deg=turn):  # the corner spikes
        m.loft([(rect(1.4, 1.4, (x, y), turn), 71.5), (rect(1.1, 1.1, (x, y), turn), 74.5), (rect(0.1, 0.1, (x, y), turn), 78)], pale, smooth=False)
    m.block(rect(7.6, 7.6, turn_deg=turn), 71.5, 74, pale)
    m.loft([(rect(7.0, 7.0, turn_deg=turn), 74), (rect(1.5, 1.5, turn_deg=turn), 88)], (0.56, 0.58, 0.56), smooth=False)
    m.loft([(rect(1.9, 1.9, turn_deg=turn), 88), (rect(1.5, 1.5, turn_deg=turn), 90.5), (rect(0.08, 0.08, turn_deg=turn), 93.6)], (0.20, 0.19, 0.16), smooth=False)


@landmark("ohlone_gardens", refs=["https://vmwp.com/?p=1844", "https://www.vmwp.com/wpress/wp-content/uploads/OhloneGardens_012-reduced.jpg",
                                  "https://www.vmwp.com/wpress/wp-content/uploads/2018_Ohlone-Exterior.jpg"], near_m=450, show_m=2500)
def ohlone_gardens(m: Model) -> None:
    """Flats beside the track in El Cerrito, 2015: clean off-white stucco, blocks of brown boards and white windows. The side by
    the track follows the architect's picture from the air; where the brown bays come on the other sides is ASSUMED."""
    main = m.site.parts[0]
    ring, yard, roof = main["outline"], main["holes"], m.site.up(35.2)
    first = 4.0
    storey = (roof - first) / 3
    top = roof + 0.7
    for loop in (ring, *[anticlockwise(h)[::-1] for h in yard]):
        for p, q in sides(loop):
            w = Wall(m, p, q)
            if loop is ring and w.length > 65:
                _ohlone_track(w, first, storey, roof, top)
                continue
            bays = max(1, round(w.length / 5.5))
            for k in range(bays):
                u0, u1 = w.length * k / bays, w.length * (k + 1) / bays
                brown = k % 3 == 1 and w.length > 12
                mid, wide = (u0 + u1) / 2, 1.5 if brown else 0.8
                gaps = [(mid - wide, mid + wide)] if u1 - u0 > 3 else []
                w.draw(-SINK_M, top, [(0.8, 3.0, gaps), *storeys(first, storey, 3, 0.8, 2.6, gaps)], OHLONE_BOARDS if brown else OHLONE_STUCCO, u0, u1)
                if brown and m.near and loop is ring:
                    _ohlone_balcony(w, u0, u1, first, storey)
    m.flat(ring, roof, OHLONE_ROOF, holes=yard)
    m.roof_bits(ring, roof, 26, holes=yard)
    rim(m, ring, roof, top, OHLONE_COPING)
    for hole in yard:
        around = inset(hole, -0.3)  # the low wall round the courtyard, as seen from the roof
        m.skin(around, roof, top, OHLONE_COPING)
        m.flat(around, top, OHLONE_COPING, holes=[hole])
        m.flat(hole, 0.3, (0.07, 0.16, 0.04))


OHLONE_STUCCO = Look((0.63, 0.61, 0.565), (0.07, 0.10, 0.11), WHITE, depth=0.12)
OHLONE_BOARDS = Look((0.18, 0.108, 0.074), (0.07, 0.10, 0.11), WHITE, depth=0.12, board=0.3)
OHLONE_TAN = Look((0.235, 0.205, 0.165), (0.07, 0.10, 0.11), WHITE, depth=0.12, board=0.6)
OHLONE_COPING, OHLONE_ROOF = (0.24, 0.185, 0.125), (0.55, 0.55, 0.53)


def _ohlone_track(w: Wall, first: float, storey: float, roof: float, top: float) -> None:
    """The 70 m by the track, south to north (u): a block of brown boards near each end and, between them, three pairs of tan bays
    with slanted fronts, the first of each pair a floor lower than the second. Places read off the picture, good to about 1 m."""
    m, white = w.m, OHLONE_STUCCO.wall
    pairs, drive = (12.6, 28.4, 42.6), (27.6, 41.0)  # where each pair starts; the way in to the car park under the flats
    high = [(s + 3.2, s + 4.3) for s in pairs]
    low = [(s + 7.6, s + 8.7) for s in pairs]
    ends = [(66.5, 67.6)]
    rows = [(first + k * storey + 0.9, first + k * storey + 2.4, gaps) for k, gaps in enumerate((low + ends, ends, high + ends))]
    w.draw(first - 0.6, top, rows, OHLONE_STUCCO, 0.0, 70.0)
    w.draw(first - 0.6, top, [], OHLONE_STUCCO, 70.0, w.length)
    for u0, u1 in ((0.0, drive[0]), (drive[1], w.length)):
        w.patch(u0, u1, -SINK_M, first - 0.6, white)
    _ohlone_car_park(w, *drive, first - 0.6)
    for u0, u1, out, sills in ((0.4, 9.7, 1.0, (1.6, 6.0)), (55.3, 64.2, 1.5, (4.6,))):
        _ohlone_box(w, (u0, out), (u1, out), first, top + 0.1, [(first + k * storey + 0.8, first + k * storey + 2.6, [(u, u + 2.0) for u in sills]) for k in range(3)], OHLONE_BOARDS)
    for s in pairs:
        for (u0, out0), (u1, out1), z, gaps in (((s, 1.7), (s + 5.6, 0.05), first, [(1.6, 3.2)]), ((s + 6.0, 0.05), (s + 12.6, 1.5), first + storey, [(3.6, 5.6)])):
            _ohlone_box(w, (u0, out0), (u1, out1), z, z + 2 * storey + (0.35 if z > first else 0.1), [(z + k * storey + 0.8, z + k * storey + 2.5, gaps) for k in range(2)], OHLONE_TAN)
    if not m.near:
        return
    for z in (first + storey, first + 2 * storey):
        w.patch(9.7, 55.3, z - 0.02, z + 0.02, mix(white, (0, 0, 0), 0.3), out=0.01)
    for u in (11.6, 27.2, 41.6):
        w.proud(u, u + 0.12, 0.3, top - 0.2, 0.16, white, back=0.04)
        w.proud(u - 0.1, u + 0.22, top - 0.55, top - 0.2, 0.26, white)
    for u in (1.2, 4.8, 8.6):  # the south block stands on concrete piers
        w.proud(u, u + 0.6, -SINK_M, first, 0.95, CONCRETE, back=0.35)
    for u in (13.6, 16.4, 44.5, 52.5):  # plant room doors
        w.patch(u, u + 1.9, 0.1, 2.3, mix(white, (0, 0, 0), 0.12), out=0.02)
    _ohlone_roof(w, roof)


def _ohlone_box(w: Wall, a, b, z0: float, z1: float, rows, look: Look) -> None:
    """A bay on the wall from a to b, each (metres along, metres out), with its two ends, its lid and its underside. rows are the front's
    windows; an end deeper than 1.2 m has a narrow one on every floor too."""
    m = w.m
    spots = [w.at(a[0]), w.at(*a), w.at(*b), w.at(b[0])]
    Wall(m, spots[1], spots[2]).draw(z0, z1, rows, look)
    for p, q, deep in ((spots[0], spots[1], a[1]), (spots[2], spots[3], b[1])):
        if deep > 0.1:
            side = Wall(m, p, q)
            side.draw(z0, z1, [(low, high, [(deep / 2 - 0.3, deep / 2 + 0.3)]) for low, high, _ in rows] if deep > 1.2 else [], look)
    m.quad("matte", [(*p, z1) for p in spots], OHLONE_COPING)
    m.quad("matte", [(*p, z0) for p in spots[::-1]], mix(look.wall, (0, 0, 0), 0.4))


def _ohlone_car_park(w: Wall, u0: float, u1: float, head: float) -> None:
    """The open side of the car park: a dark room 7 m deep with one round column in the opening."""
    m, dark = w.m, (0.10, 0.10, 0.095)
    a, b, c, d = w.at(u0), w.at(u1), w.at(u1, -7.0), w.at(u0, -7.0)
    for p, q in ((a, d), (d, c), (c, b)):
        m.panel(p, q, -SINK_M, head, dark)
    m.quad("matte", [(*p, head) for p in (d, c, b, a)], dark)
    m.quad("matte", [(*p, 0.12) for p in (a, b, c, d)], ASPHALT)
    if m.near:
        x, y = w.at((u0 + u1) / 2, -0.5)
        m.tube([(x, y, 0.0), (x, y, head)], [0.3, 0.3], CONCRETE, sides=10)


def _ohlone_roof(w: Wall, roof: float) -> None:
    """Five racks of solar panels across the roof, tilted to the south, and the box over the stairs."""
    m, panel, back = w.m, (0.012, 0.016, 0.03), (0.35, 0.35, 0.35)
    for u in (17.0, 22.5, 31.0, 35.5, 40.0):
        low, high = [(*w.at(u, out), roof + 0.5) for out in (-3.6, -10.0)], [(*w.at(u + 2.7, out), roof + 1.9) for out in (-10.0, -3.6)]
        face = [low[1], low[0], high[1], high[0]]
        m.quad("glass", face, panel)
        m.quad("matte", face[::-1], back)
    m.block([w.at(9.5, -9.5), w.at(9.5, -4.5), w.at(14.0, -4.5), w.at(14.0, -9.5)], roof, roof + 2.6, OHLONE_STUCCO.wall, top_rgb=OHLONE_ROOF)


def _ohlone_balcony(w: Wall, u0, u1, first, storey) -> None:
    """A stack of balconies with grey metal rails, as on the street side."""
    for k in range(3):
        z = first + k * storey
        w.proud(u0 + 0.3, u1 - 0.3, z - 0.15, z, 1.5, DARK_STEEL)
        w.proud(u0 + 0.3, u1 - 0.3, z + 0.1, z + 1.0, 1.5, (0.36, 0.36, 0.35), back=1.42)
    w.proud(u0, u1, first + 3 * storey - 0.4, first + 3 * storey - 0.25, 1.8, DARK_STEEL)


@landmark("ssa_richmond", refs=["https://commons.wikimedia.org/wiki/File:Frank_Hagel_Federal_Building_in_Richmond,_California.jpg"], near_m=500, show_m=4500)
def ssa_richmond(m: Model) -> None:
    """The Social Security building by Richmond station, 1975: a hill of brick-red towers in steps, mostly blank, with open
    floors showing in the gaps. Tower positions follow the lidar; the windows between them are ASSUMED."""
    up = m.site.up
    ring = m.site.outline
    red = (0.23, 0.075, 0.05)
    gaps = Look(red, (0.03, 0.028, 0.028), DARK_STEEL, depth=0.8, bars=0, blinds=0.05, lamps=0.02)
    m.block(ring, -SINK_M, up(17.5), red, top_rgb=GRAVEL)
    high = np.array([(-31, -53), (-30, -70), (9, -70), (9, -61), (17, -61), (26, -51), (26, -43), (36, -43), (36, -34), (47, -34), (47, -25), (54, -25), (54, -11), (48, -7), (56, -7),
                     (56, 22), (47, 22), (54, 27), (54, 43), (17, 43), (5, 33), (-3, 24), (-10, 14), (-18, 5), (-28, -1), (-31, -24)], float)
    low, roof = up(17.5), up(37.2)
    for p, q in sides(high):
        w = Wall(m, p, q)
        n = max(1, int(w.length // 7))
        w.draw(low - 13 if w.n[0] > 0.5 or w.n[1] < -0.5 else low, roof, storeys(low, 4.6, 4, 1.3, 3.2, even(w.length, n, w.length / n * 0.6)) if w.length > 9 else [], gaps)
    m.flat(high, roof, GRAVEL)
    towers = [(-26, -66, 8, 44.7), (5, -66, 8, 44.7), (22, -48, 8, 43.5), (32, -39, 7, 41), (43, -30, 7, 44.7), (51, -18, 8, 42), (52, -3, 8, 44.7), (52, 18, 8, 44.7), (50, 39, 8, 43.5), (20, 39, 8, 44.7),
              (3, 30, 6, 41), (-8, 14, 6, 40), (-18, 3, 6, 39.5), (-28, -22, 7, 41), (-28, -48, 7, 43)]
    for x, y, size, top in towers:
        foot = rect(size + 0.8, size + 0.8, (x, y))  # stands proud of the walls between, so the two never share a plane
        m.block(foot, 0, up(top), mix(red, (0, 0, 0), 0.06), top_rgb=GRAVEL)
        if m.near:  # the ribs cast into the concrete
            for p, q in sides(foot):
                w = Wall(m, p, q)
                for u0, u1 in even(w.length, 4, 0.18):
                    w.proud(u0, u1, 0.5, up(top), 0.08, mix(red, (0, 0, 0), 0.18))
    if m.near:
        m.roof_plant(high, roof, 8, 2.5)
