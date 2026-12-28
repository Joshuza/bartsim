"""Landmarks round Balboa Park, s about 300 to 1100: Muni's Green yard, City College's Wellness Center,
its Creative Arts and Harry Britt buildings, and Balboa Pool.

Walls stand where the lidar (data/open_air/glen_park/lidar_s0.npz) puts them, which is up to 3 m off the map's outline
for the pool and the Wellness Center. Heights are the lidar's. Fronts are drawn after the photos named with each.
Walls no photo shows are named ASSUMED in each function.

Imported by landmarks_west.py, which builds them (the command is in landmark_kit.py, step 3).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_faces import Look, Wall, even, sides, storeys  # noqa: E402
from landmark_kit import CONCRETE, DARK_GLASS, GRAVEL, STEEL, Model, inset, landmark, main, mix, rect  # noqa: E402

COMMONS = "https://commons.wikimedia.org/wiki/File:"
PLAN = "https://www.ccsf.edu/sites/default/files/2023/document/fmp-03182019-1.pdf"  # the college's 2019 facilities plan
UNDER = -2.5  # walls start this far below the ground measured at the landmark's own spot
RIM = 0.5     # how high a plain flat roof's edge stands


class Plan:
    """A building's own axes: u metres along it and v metres across it, from one corner."""

    def __init__(self, x: float, y: float, turn_deg: float) -> None:
        c, s = math.cos(math.radians(turn_deg)), math.sin(math.radians(turn_deg))
        self.at, self.axes = np.array([x, y]), np.array([[c, s], [-s, c]])

    def __call__(self, *uv) -> np.ndarray:
        return np.array(uv, float) @ self.axes + self.at

    def box(self, u0, u1, v0, v1) -> np.ndarray:
        return self(*corners(u0, u1, v0, v1))


def corners(x0, x1, y0, y1) -> np.ndarray:
    """The four corners of an upright rectangle, anticlockwise from the south-west. Its sides are 0 south, 1 east, 2 north, 3 west."""
    return np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], float)


def joints(wall: Wall, z0: float, z1: float, every: float, rgb, u0: float = 0.0, u1: float | None = None) -> None:
    """The level lines between cladding panels, close up only."""
    if wall.m.near:
        for z in np.arange(z0 + every, z1 - 0.3, every):
            wall.patch(u0, wall.length if u1 is None else u1, z, z + 0.05, mix(rgb, (0, 0, 0), 0.3), out=0.05)


# ------------------------------------------------------------------ Muni's Green yard

SHOP, SHOP_ROOF = (0.41, 0.34, 0.265), (0.40, 0.395, 0.375)
OFFICE_BROWN, SMOKED = (0.23, 0.16, 0.105), (0.045, 0.045, 0.05)


def shed(m: Model, ring, foot: float, sill: float, roof: float, lip: float, glazed) -> None:
    """One flat-roofed shed of the shop. Its walls lean in above `sill`, and the sides in `glazed` are glass there."""
    top = inset(ring, 1.3)
    for i, (p, q) in enumerate(sides(ring)):
        a, b = top[i], top[(i + 1) % len(ring)]
        m.panel(p, q, foot, sill, SHOP)
        if i not in glazed:
            m.quad("matte", [(*p, sill), (*q, sill), (*b, lip), (*a, lip)], SHOP)
            continue
        panes = max(1, round(np.hypot(*(q - p)) / 1.9)) if m.near else 1
        for k in range(panes):
            s, t = k / panes, (k + 1) / panes
            shade = m.rng.uniform(0.7, 1.5) if m.near else 1.0
            m.quad("glass", [(*(p + (q - p) * s), sill), (*(p + (q - p) * t), sill), (*(a + (b - a) * t), lip), (*(a + (b - a) * s), lip)],
                   tuple(c * shade for c in DARK_GLASS))
            if m.near:
                m.beam((*(p + (q - p) * s), sill), (*(a + (b - a) * s), lip), 0.12, SHOP, "matte")
    if m.near:  # the raised edge of the roof, seen from above
        inner = inset(ring, 1.75)
        for i in range(len(ring)):
            j = (i + 1) % len(ring)
            m.quad("matte", [(*top[i], lip), (*top[j], lip), (*inner[j], lip), (*inner[i], lip)], SHOP_ROOF)
            m.quad("matte", [(*inner[j], roof), (*inner[i], roof), (*inner[i], lip), (*inner[j], lip)], SHOP_ROOF)
    m.flat(inset(ring, 1.75) if m.near else top, roof, SHOP_ROOF)


def barrel(m: Model, plan: Plan, u0: float, u1: float, v: float, half: float, z: float, rgb, ends=None, rise: float = 2.0) -> None:
    """A half-round glass roof along u, with metal hoops over it. ends colours the round wall at each end."""
    t = np.linspace(0, math.pi, 9 if m.near else 5)
    arc = [(v - half * math.cos(a), z + rise * math.sin(a)) for a in t]
    for (v0, z0), (v1, z1) in zip(arc, arc[1:]):
        m.quad("glass", [(*plan((u0, v0))[0], z0), (*plan((u1, v0))[0], z0), (*plan((u1, v1))[0], z1), (*plan((u0, v1))[0], z1)], rgb)
        if m.near:
            for u in np.linspace(u0, u1, round((u1 - u0) / 1.6) + 1):
                m.beam((*plan((u, v0))[0], z0 + 0.03), (*plan((u, v1))[0], z1 + 0.03), 0.1, mix(rgb, STEEL, 0.4))
    for u, turn in ((u0, 1), (u1, -1)):
        m.quad("matte", [(*plan((u, w))[0], h) for w, h in arc[::turn]], ends or rgb)


def green_office(m: Model) -> None:
    """The brown two-storey office on Geneva Avenue: dark windows between piers, a leaning metal band over them, two
    long half-round skylights, and the round-roofed footbridge to the station."""
    plan, foot, floor, head, lip, roof = Plan(-40.68, -111.94, 145.95), 3.2, 9.3, 12.3, 15.0, 13.75
    ring = plan((0, -22.2), (62.4, -22.2), (62.4, -8.9), (56.2, -8.9), (56.2, -4.9), (49.7, -4.9), (49.7, 0), (0, 0))
    look = Look(OFFICE_BROWN, SMOKED, OFFICE_BROWN, depth=0.45, bars=0.0, blinds=0.04, lamps=0.02)
    for i, (p, q) in enumerate(sides(ring)):
        wall = Wall(m, p, q)
        bays = {0: 10, 6: 8}.get(i, 0)  # the long fronts; the yard side (0) is ASSUMED to match the street side (6)
        gaps = even(wall.length, bays, wall.length / bays - 0.8) if bays else []
        gaps = [g for k, g in enumerate(gaps) if i == 0 or k not in (2, 3)]  # the footbridge's bay and the sign's
        wall.draw(foot - 3, head, [(foot + 1.0, floor - 0.7, gaps), (floor + 0.3, head - 0.1, gaps)] if bays else [], look)
        if i == 6:
            wall.patch(20.2, 23.2, 9.7, 11.5, (0.40, 0.03, 0.03), out=0.06)
            wall.patch(20.5, 22.9, 9.95, 11.25, (0.66, 0.65, 0.62), out=0.12)
            for a, b in gaps if m.near else ():
                for z in (5.6, 7.1, 10.7):
                    wall.patch(a, b, z, z + 0.1, mix(OFFICE_BROWN, SMOKED, 0.4), out=-0.38)
    top = inset(ring, 1.4)
    m.skin(ring, head, lip, mix(OFFICE_BROWN, (0.3, 0.3, 0.3), 0.15), top=top)
    m.flat(top, roof if m.near else lip, (0.30, 0.27, 0.23))
    if m.near:
        for p, q in sides(top):
            m.panel(q, p, roof, lip, OFFICE_BROWN)
        m.roof_plant(plan.box(3, 48, -8, -3), roof, 5, 1.5)
    for u0, u1 in ((1.0, 24.5), (36.0, 61.0)):
        m.block(plan.box(u0, u1, -14.2, -10.2), roof, 14.7, (0.60, 0.59, 0.56))
        barrel(m, plan, u0, u1, -12.2, 2.0, 14.7, SMOKED, OFFICE_BROWN, rise=1.9)
    m.block(plan.box(27.5, 33.0, -15.5, -4.5), roof, 15.9, OFFICE_BROWN, top_rgb=GRAVEL)
    m.block(plan.box(33.6, 37.2, 0, 17), 8.6, 9.9, OFFICE_BROWN, under=True)
    tube = Plan(*plan((35.4, 0))[0], 145.95 + 90)
    barrel(m, tube, 0.0, 17.0, 0.0, 1.8, 9.9, (0.10, 0.075, 0.055), rise=3.0)
    for v in (4, 10, 16):
        m.block(plan.box(34.7, 36.1, v - 0.4, v + 0.4), 1.0, 8.6, OFFICE_BROWN)


# The lidar saw the trams parked in the yard as low plain buildings. These are the yard west of the sheds and two spots by the office.
PARKED_TRAMS = [
    [[-973.3, -1622.4], [-1049.4, -1736.3], [-1078.4, -1716.9], [-1057.7, -1600.5], [-1044.8, -1574.6]],
    [[-1057.3, -1740.0], [-1065.7, -1721.1], [-1069.6, -1722.9], [-1061.2, -1741.8]],
    [[-1059.2, -1729.0], [-1055.4, -1737.9], [-1051.3, -1736.2], [-1055.1, -1727.3]],
]


@landmark("muni_green", refs=[COMMONS + "Balboa_Park_station_and_Muni_yard,_January_2018.JPG", "https://mithun.com/project/balboa-park-upper-yard/",
                              "https://www.sfmta.com/blog/elkton-shops-part-2-green-division-and-start-muni-metro"], near_m=700, show_m=3000, hide_more=PARKED_TRAMS)
def muni_green(m):
    """Muni's Curtis E. Green light rail yard (1977): four long cream sheds stepping up to the middle, with leaning strips
    of window at every step, a saw-edged front towards the tracks, and the brown office on Geneva Avenue.
    The yard and the Geneva Avenue fronts are from photos. The doors in the shed ends and the San Jose Avenue wall are ASSUMED."""
    plan = Plan(-12.22, -77.67, 56.25)  # u runs along San Jose Avenue, v in from it
    saw = plan((49.6, 49), (148, 49), (143.5, 63.4), (139.6, 63.4), (139.6, 75.1), (134.8, 75.1), (134.8, 82.7), (103.6, 82.7), (103.6, 74.8),
               (87.9, 74.8), (87.9, 69.2), (76.9, 69.2), (76.9, 63.1), (65.8, 63.1), (65.8, 56.9), (49.6, 56.9))
    shed(m, plan.box(0, 157, 0, 19.5), UNDER, 8.3, 10.2, 11.3, {0})
    shed(m, plan((3.5, 17), (163.5, 17), (163.5, 38.5), (40, 38.5), (40, 51.3), (3.5, 51.3)), UNDER, 10.9, 12.4, 13.5, {0, 4})
    shed(m, plan.box(37.5, 149.5, 36, 51.3), UNDER, 12.6, 14.5, 15.6, {0, 2})
    long = {i for i, (p, q) in enumerate(sides(saw)) if np.hypot(*(q - p)) > 9 and abs((q - p) @ plan.axes[0]) > 8}
    shed(m, saw, UNDER, 9.2, 11.1, 12.4, long - {0})
    for u, v, face in ((0, 5, -1), (0, 12, -1), (3.5, 24, -1), (3.5, 31, -1), (3.5, 43, -1), (163.5, 24, 1), (163.5, 31, 1), (149.5, 43, 1)):
        p, q = plan((u, v - 2.2 * face), (u, v + 2.2 * face))  # a track runs in through each of these
        m.panel(p, q, 1.5, 7.9, (0.10, 0.11, 0.12), out=0.06)
    if m.near:
        for u in (30, 80, 137):
            m.block(plan.box(u, u + 8, 27, 33), 12.4, 14.8, (0.42, 0.42, 0.41))
        for u, v, z in ((20, 25, 12.4), (24, 25, 12.4), (70, 43, 14.5), (112, 43, 14.5), (95, 8, 10.2)):
            c = plan((u, v))[0]
            m.tube([(*c, z), (*c, z + 2.4)], 0.8, (0.40, 0.39, 0.36), sides=8)
        m.roof_plant(plan.box(105, 134, 54, 80), 11.1, 3, 1.5)
    green_office(m)


# ------------------------------------------------------------------ City College: the Wellness Center

TAN, PALE, TEAL = (0.40, 0.32, 0.23), (0.50, 0.49, 0.455), (0.12, 0.215, 0.21)
CLEAR = Look(TAN, (0.06, 0.10, 0.105), (0.60, 0.61, 0.60), depth=0.15, bars=0.12, split=2.2, blinds=0.04, lamps=0.0)


def ribbon(m: Model, u0: float, u1: float, pane: float = 2.6) -> list[tuple[float, float]]:
    """A long strip of window in separate panes, so that each can have its own shade. One piece from far away."""
    count = round((u1 - u0) / pane) if m.near else 1
    step = (u1 - u0) / count
    return [(u0 + step * k, u0 + step * (k + 1) - 0.1) for k in range(count)]


def pool_hall(m: Model) -> None:
    """The swimming hall: clear glass below, ribbed blue-green glass above, and two thin white sunshades between."""
    ring = corners(-54.5, -21.5, -62, -17)
    ribbed = Look(TEAL, rib=0.6)
    for i, (p, q) in enumerate(sides(ring)):
        wall = Wall(m, p, q)
        glass = {0: (9.0, wall.length), 1: (0.0, 37.0)}.get(i)  # it wraps the south-east corner
        if not glass:
            wall.draw(UNDER, 14.7, [], Look(TAN))
            joints(wall, 4, 14.7, 1.5, TAN)
            continue
        a, b = glass
        for u0, u1 in ((0, a), (b, wall.length)):
            if u1 - u0 > 0.1:
                wall.draw(UNDER, 14.7, [], Look(TAN), u0, u1)
                joints(wall, 4, 14.7, 1.5, TAN, u0, u1)
        panes = [(a + 0.2, b - 0.2)]
        wall.draw(UNDER, 9.3, [(4.9, 6.3, panes), (6.4, 8.0, panes), (8.1, 9.2, panes)], CLEAR, a, b)
        wall.draw(9.3, 13.2, [], ribbed, a, b)
        wall.patch(a, b, 13.2, 13.45, (0.64, 0.65, 0.65))
        wall.draw(13.45, 14.7, [], ribbed, a, b)
        if m.near:
            for z in (8.0, 9.3):  # the sunshades
                wall.proud(a if i else a - 0.4, b if i else b + 1.3, z, z + 0.14, 1.3, (0.66, 0.67, 0.67))
    m.flat(ring, 14.3, (0.33, 0.33, 0.32))
    if m.near:
        for p, q in sides(ring):
            m.panel(q, p, 14.3, 14.7, TAN)
    m.block(corners(-62, -54.5, -49, -30), UNDER, 10.8, TAN, top_rgb=GRAVEL)  # known from the lidar only


def gymnasium(m: Model) -> None:
    """The big pale gymnasium to the north: two tall bars with a lower roof between them, on a grey block base."""
    base, dark_band = (0.24, 0.235, 0.22), Look(PALE, DARK_GLASS, depth=0.2, bars=0.0, lamps=0.03)
    lightbox = Look(PALE, (0.30, 0.45, 0.44), depth=0.1, bars=0.08, split=1.2, blinds=0.0, lamps=0.0)
    for y0, y1, top, skip in ((-1, 14, 20.4, None), (14, 39, 16.7, (0, 2)), (39, 53, 20.4, None)):
        ring = corners(-10, 50, y0, y1)
        for i, (p, q) in enumerate(sides(ring)):
            if skip and i in skip:
                continue
            wall = Wall(m, p, q)
            inner = (y0 == -1 and i == 2) or (y0 == 39 and i == 0)  # these look over the lower roof
            if inner:
                wall.draw(16.7, top + RIM, [(17.6, 19.6, [(3, wall.length - 3)])] if i == 2 else [], lightbox)
                continue
            low = 9.2 if i == 3 or (i == 2) else 2.0  # the hill climbs on the north and west sides
            rows = [(low + 2.6, low + 4.4, ribbon(m, 1.5, wall.length - 1.5))] if i in (1, 3) and skip else []
            wall.draw(UNDER, low + 2.2, [], Look(base))
            wall.draw(low + 2.2, top + RIM, rows, dark_band)
            joints(wall, low + 4.4, top, 1.6, PALE)
        m.flat(ring, top, (0.38, 0.38, 0.37))
        if m.near:
            m.roof_plant(inset(ring, 2), top, 3, 1.6)


def turned_block(m: Model) -> None:
    """The tan stone block beside the entrance, turned a little out of line. Its south front has a long strip of window from
    the corner, a shorter strip at the pavement, and a big blue-green window high on the left."""
    ring = rect(23.5, 22, (5.2, -13.0), 15.5)
    ribbed = Look(TAN, TEAL, (0.6, 0.61, 0.6), depth=0.12, split=1.0, blinds=0.0, lamps=0.0)
    for i, (p, q) in enumerate(sides(ring)):
        wall, south = Wall(m, p, q), i == 0
        wall.draw(UNDER, 8.0, [(1.0, 2.7, ribbon(m, 11.6, 20.0)), (4.6, 7.2, ribbon(m, 0.2, 20.1))] if south else [], CLEAR)
        wall.draw(8.0, 17.4 + RIM, [(12.5, 13.1, [(3.1, 11.8)]), (13.4, 17.3, [(3.1, 11.8)])] if south else [], ribbed)
        if south and m.near:
            wall.patch(3.1, 11.8, 16.5, 16.7, (0.60, 0.61, 0.60), out=0.0)
        joints(wall, 7.5, 12.4 if south else 17.4, 1.5, TAN)
    m.flat(ring, 17.4, GRAVEL)


def classrooms(m: Model) -> None:
    """The wing east of the block: blank pale panels with one strip of window, on a brown stone base."""
    stone, strip = Look((0.25, 0.20, 0.165), DARK_GLASS, blinds=0.0, lamps=0.0), Look(PALE, DARK_GLASS, depth=0.2, bars=0.0)
    for x0, x1, y0, top in ((14, 30.5, -17.5, 15.5), (30.5, 50.5, -17.9, 16.4), (50.5, 63.5, -17.5, 15.5)):
        ring = corners(x0, x1, y0, -0.5)
        for i, (p, q) in enumerate(sides(ring)):
            wall = Wall(m, p, q)
            wall.draw(UNDER, 4.4, [(1.0, 3.2, ribbon(m, 6.5, wall.length - 1.5))] if i == 0 else [], stone)
            wall.draw(4.4, top + RIM, [(4.6, 7.2, ribbon(m, 4.5, wall.length - 1.0))], strip)
            joints(wall, 7.2, top, 1.7, PALE)
        m.flat(ring, top, GRAVEL)


@landmark("city_college_wellness", refs=["https://www.kmdarchitects.com/city-college-of-sf", PLAN, "https://mithun.com/project/balboa-park-upper-yard/"], near_m=800, show_m=3500)
def city_college_wellness(m):
    """City College's Wellness Center (2008, KMD and K2A): a glass swimming hall at the south-west, the entrance with the
    college's name beside it, a tan stone block turned a little out of line, and the pale gymnasium behind.
    The south and north fronts are from photos. The gymnasium's east wall, towards the freeway, shows only as plain pale
    panels in the photo from Kapuso, so its one strip of window is ASSUMED. So are the windows of the classroom wing from
    about 7 m east of the tan block, where the photos stop."""
    pool_hall(m)
    gymnasium(m)
    link = corners(-52, -9.5, -17, 5)
    m.skin(link, UNDER, 14.3, TAN)
    m.flat(link, 14.3, GRAVEL)
    # the entrance: a tall glass wall set back under a white beam on two round columns
    front = Wall(m, (-21.5, -17.4), (-8.5, -17.4))
    front.draw(4.0, 12.3, storeys(4.0, 2.05, 4, 0.1, 1.95, [(0.2, front.length - 0.2)]), CLEAR)
    m.block(corners(-21.4, -7.2, -20.5, -16.8), 12.3, 14.7, PALE, under=True)
    for x in (-17.2, -11.8) if m.near else ():
        m.tube([(x, -19.6, 2.0), (x, -19.6, 12.3)], 0.45, PALE, "matte", sides=10)
    m.sign("CITY COLLEGE OF SAN FRANCISCO", (-14.4, -20.6, 13.5), -90, 0.75, (0.05, 0.055, 0.06), width=10.5, thick=0.06)
    turned_block(m)
    classrooms(m)
    m.block(corners(50, 57.5, 1.5, 9.5), UNDER, 19.5, PALE, top_rgb=GRAVEL)
    m.block(corners(50, 56, 9.5, 37), UNDER, 8.5, PALE, top_rgb=GRAVEL)
    hall = rect(15, 9, (-35.5, 7.5), 16)  # the north door's tan box, with a blue-green window in it
    m.block(hall, 5.0, 15.3, TAN, top_rgb=GRAVEL)
    door = Wall(m, hall[2], hall[3])
    door.patch(3.0, 10.0, 11.6, 14.4, TEAL, out=0.06)
    door.patch(4.0, 9.0, 8.8, 11.2, DARK_GLASS, "glass", out=0.06)


# ------------------------------------------------------------------ City College: Creative Arts and Harry Britt

RUST, PANEL, SLATE = (0.36, 0.135, 0.045), (0.53, 0.505, 0.455), (0.23, 0.265, 0.30)


def creative_arts(m: Model) -> None:
    """Creative Arts (1960s, by the Pflueger firm): two floors of deep, dark windows between concrete piers under a heavy
    concrete edge. Behind are a one-floor wing and the old theatre, with its tall stage tower and fan-shaped hall."""
    grey = (0.40, 0.38, 0.335)
    deep = Look(grey, (0.04, 0.045, 0.05), (0.12, 0.11, 0.10), depth=1.1, bars=0.1, split=1.6, blinds=0.06, lamps=0.04)
    main_block, wing = corners(43.5, 116, 98, 118.5), corners(56.5, 80.5, 118.5, 171)
    for ring, top, rows, only in ((main_block, 12.8, ((2.9, 6.2), (8.0, 10.9)), (0, 2)), (wing, 7.1, ((2.2, 5.6),), (3,))):
        for i, (p, q) in enumerate(sides(ring)):
            wall = Wall(m, p, q)
            bays = round(wall.length / 5.6)
            gaps = even(wall.length, bays, 4.75) if i in only else []
            wall.draw(UNDER, top + RIM, [(a, b, gaps) for a, b in rows] if gaps else [], deep)
            if m.near and gaps:  # each pier stands out, widest at the floor between the storeys
                for k in range(bays + 1):
                    u = min(max(k * wall.length / bays, 0.35), wall.length - 0.35)
                    for z0, z1, o0, o1 in ((UNDER, 6.2, 0.15, 0.75), (6.2, 8.0, 0.75, 0.75), (8.0, 10.9, 0.75, 0.2)):
                        a, b, c, d = wall.at(u - 0.3, o0), wall.at(u + 0.3, o0), wall.at(u + 0.3, o1), wall.at(u - 0.3, o1)
                        if len(rows) == 2:
                            m.quad("matte", [(*a, z0), (*b, z0), (*c, z1), (*d, z1)], grey)
                            m.quad("matte", [(*wall.at(u - 0.3), z0), (*a, z0), (*d, z1), (*wall.at(u - 0.3), z1)], grey)
                            m.quad("matte", [(*b, z0), (*wall.at(u + 0.3), z0), (*wall.at(u + 0.3), z1), (*c, z1)], grey)
        m.flat(ring, top, GRAVEL)
    if m.near:
        m.roof_plant(corners(50, 110, 102, 115), 12.8, 4, 1.8)
    m.block(corners(70, 79.8, 146, 167.5), 7.1, 19.4, grey, top_rgb=GRAVEL)
    fan = np.array([(79.8, 148.2), (99.9, 142.2), (104.5, 157.1), (99.9, 171.5), (79.8, 165.1)])
    high = [(*p, 8.6 + 0.1 * (p[0] - 80)) for p in fan]
    for i in range(len(fan)):
        j = (i + 1) % len(fan)
        m.quad("matte", [(*fan[i], UNDER), (*fan[j], UNDER), high[j], high[i]], grey)
    m.quad("matte", high, GRAVEL)


def britt_front(m: Model) -> None:
    """The long front on Frida Kahlo Way, read off the architect's photo from left (south) to right."""
    wall = Wall(m, (-63.5, -185), (-63.5, -84))
    pale = Look(PANEL, (0.07, 0.11, 0.12), (0.45, 0.47, 0.48), depth=0.25, bars=0.08, split=1.3, lamps=0.10)
    rust, slate = Look(**{**vars(pale), "wall": RUST}), Look(**{**vars(pale), "wall": SLATE})
    mesh = (0.21, 0.10, 0.05)
    wall.patch(0, 9.5, UNDER, 5.6, PANEL)
    wall.patch(0.3, 9.2, 1.6, 5.4, DARK_GLASS, "glass", out=0.06)
    wall.patch(0, 9.5, 5.6, 18.5, mesh)
    if m.near:
        for z in np.arange(6.0, 18.4, 0.6):  # the stair shows through a fine metal screen
            wall.patch(0, 9.5, z, z + 0.14, mix(mesh, RUST, 0.8), out=0.05)
    # one strip for each floor: (from u, to u, look, windows as (first u, how many, width))
    floors = (
        (UNDER, 2.0, 5.6, 7.0, ((9.5, 34.5, pale, (3, 4.2)), (34.5, 52, slate, (2, 7.0)), (52, 74, rust, (4, 3.2)), (74, 101, pale, (5, 2.6)))),
        (7.0, 8.2, 10.6, 12.4, ((9.5, 34.5, pale, (5, 3.0)), (34.5, 50.5, rust, (4, 2.8)), (50.5, 74, rust, (5, 2.6)), (74, 101, pale, (6, 2.2)))),
        (12.4, 13.6, 16.2, 18.5, ((9.5, 50.5, pale, (8, 2.4)), (50.5, 74, pale, (4, 2.4)), (74, 86, rust, (3, 2.6)), (86, 101, pale, (3, 2.8)))))
    for z0, low, high, z1, runs in floors:
        for u0, u1, look, (count, width) in runs:
            wall.draw(z0, z1, [(low, high, [(u0 + a, u0 + b) for a, b in even(u1 - u0, count, width)])], look, u0, u1)
            if m.near and look is rust:
                for z in np.arange(z0 + 0.5, z1, 0.5):  # the rust-coloured metal is ribbed level
                    for a, b in ([(u0, u1)] if not low - 0.1 < z < high + 0.1 else []):
                        wall.patch(a, b, z, z + 0.12, mix(RUST, (0, 0, 0), 0.4), out=0.05)
    for u0, u1, panes in ((10.5, 29.5, 4), (50.5, 68, 4)):  # two grey boxes hang out from the top floor
        out = Wall(m, wall.at(u0, 1.3), wall.at(u1, 1.3))
        out.draw(12.2, 18.3, [(13.5, 16.3, even(out.length, panes, 3.3))], slate)
        m.panel(wall.at(u0), wall.at(u0, 1.3), 12.2, 18.3, SLATE)
        m.panel(wall.at(u1, 1.3), wall.at(u1), 12.2, 18.3, SLATE)
        for z, order in ((18.3, (0, 1, 2, 3)), (12.2, (3, 2, 1, 0))):
            c = [wall.at(u0, 1.3), wall.at(u1, 1.3), wall.at(u1), wall.at(u0)]
            m.quad("matte", [(*c[k], z) for k in order], SLATE)


def harry_britt(m: Model) -> None:
    """The Harry Britt Building (2010, Pfau Long and VBN), the old Multi-Use Building: three floors of pale, rust and
    grey metal, a tall porch at the south end, and a row of slanted roof lights. The west and north walls are ASSUMED."""
    ring = np.array([(-93.5, -189), (-79.5, -189), (-79.5, -186.5), (-70, -186.5), (-70, -185), (-63.5, -185), (-63.5, -84), (-93.5, -84)])
    plain = Look(PANEL, (0.07, 0.11, 0.12), (0.45, 0.47, 0.48), depth=0.25, bars=0.08, split=1.3, lamps=0.06)
    glass = Look(SLATE, (0.09, 0.15, 0.15), (0.5, 0.52, 0.53), depth=0.15, bars=0.1, split=1.6, lamps=0.1)
    for i, (p, q) in enumerate(sides(ring)):
        wall = Wall(m, p, q)
        if i == 5:
            britt_front(m)
        elif i == 2:  # the glass stair hall behind the porch
            wall.draw(UNDER, 18.5, [(1.4, 4.4, [(0.3, 9.2)]), (4.6, 8.6, [(0.3, 9.2)]), (8.8, 12.4, [(0.3, 9.2)])], glass)
        elif i in (6, 7):
            count = round(wall.length / 5.2)
            wall.draw(UNDER, 18.5, storeys(1.5, 5.6, 3, 1.4, 3.8, even(wall.length, count, 2.8)), plain)
        else:
            wall.draw(UNDER, 18.5, [], Look(RUST))
            joints(wall, 1, 18.5, 0.6, RUST)
    m.flat(ring, 18.0, (0.36, 0.36, 0.35))
    m.block(corners(-80, -69, -195.5, -186.7), 12.4, 13.1, SLATE, under=True)
    m.block(corners(-80.5, -78.5, -195.5, -189.2), UNDER, 10.6, RUST)
    if m.near:
        for x in (-76.5, -70.2):
            m.tube([(x, -194.5, 0.5), (x, -194.5, 12.4)], 0.3, STEEL)
    roof_light(m, -78.5, -70, -186.4, -183.6, 18.0, 19.4, 22.0)
    for k in range(14):
        roof_light(m, -79.5, -74.5, -177.2 + 6.0 * k, -174.0 + 6.0 * k, 18.0, 19.6, 21.9)
    m.skin(corners(-92, -80, -94, -84.5), 18.0, 21.2, SLATE)
    m.flat(corners(-92, -80, -94, -84.5), 21.2, GRAVEL)


def roof_light(m: Model, x0, x1, y0, y1, foot, low, high) -> None:
    """A box on the roof with a sloping glass top, low on its west side."""
    a, b, c, d = corners(x0, x1, y0, y1)
    for p, q, zp, zq in ((a, b, low, high), (b, c, high, high), (c, d, high, low), (d, a, low, low)):
        m.quad("matte", [(*p, foot), (*q, foot), (*q, zq), (*p, zp)], SLATE)
    m.quad("glass", [(*a, low), (*b, high), (*c, high), (*d, low)], (0.16, 0.30, 0.34))


@landmark("city_college_arts", refs=[PLAN, "https://mtdavidson.org/san-francisco-city-college/", "https://theguardsman.com/3_news_harrybritt_adkins/",
                                     "https://www.enr.com/articles/10475-city-college-of-san-francisco-multi-use-building"], near_m=800, show_m=3500)
def city_college_arts(m):
    """City College's Creative Arts Building with the old Diego Rivera Theatre, and the Harry Britt Building."""
    creative_arts(m)
    harry_britt(m)


# ------------------------------------------------------------------ Balboa Pool

POOL_WALL, POOL_BLUE, POOL_GLASS = (0.37, 0.34, 0.295), (0.035, 0.11, 0.17), (0.05, 0.085, 0.09)
RIBS = (5.8, 14.0, 22.0, 30.0, 38.0)  # where the concrete frames cross the hall, from its south-west end


def swimming_hall(m: Model, plan: Plan) -> None:
    """The hall: five concrete frames stand out of the walls and roof, with blue-framed glass between them."""
    ends, long = (2.0, 23.3), 43.0
    look = Look(POOL_WALL, POOL_GLASS, POOL_BLUE, depth=0.3, bars=0.12, split=1.35, blinds=0.0, lamps=0.0)
    edges = [0.4, *[x for r in RIBS for x in (r - 0.45, r + 0.45)], long - 0.3]
    gaps = list(zip(edges[::2], edges[1::2]))
    for u, low in ((ends[1], 2.5), (ends[0], 4.3)):  # the lawn side, then the side under the bank
        p, q = plan((u, 0), (u, long)) if u == ends[1] else plan((u, long), (u, 0))
        wall, here = Wall(m, p, q), gaps if u == ends[1] else [(long - b, long - a) for a, b in reversed(gaps)]
        wall.draw(UNDER, low, [], Look((0.27, 0.24, 0.205)))
        wall.draw(low, 10.0, [(low + 0.15, 9.3, here)], look)
        for r in RIBS:
            c = r if u == ends[1] else long - r
            wall.proud(c - 0.3, c + 0.3, UNDER, 10.7, 0.75, POOL_WALL)
        if m.near:
            for a, b in here:
                for z in (4.6, 6.9):
                    wall.patch(a, b, z, z + 0.1, POOL_BLUE, out=-0.2)
            for k in (1, 4):  # steel crosses stand behind the glass in the second and the fifth bay
                a, b = here[k] if u == ends[1] else here[5 - k]
                for s, t in ((a, b), (b, a)):
                    m.beam((*wall.at(s, -0.12), low + 0.2), (*wall.at(t, -0.12), 9.2), 0.1, (0.08, 0.10, 0.115), h=0.3)
    for v, flip in ((0.0, False), (long, True)):
        p, q = plan((ends[0], v), (ends[1], v))
        m.panel(*((q, p) if flip else (p, q)), UNDER, 10.0, POOL_WALL)
    m.flat(plan.box(*ends, 0, long), 10.0, (0.40, 0.40, 0.39))
    for r in RIBS:
        m.block(plan.box(*ends, r - 0.3, r + 0.3), 10.0, 10.7, POOL_WALL)


@landmark("balboa_pool", refs=["https://archive.aiasf.org/architecture/design-awards/2021-honorees/balboa-park-pool-renovation/", "https://kuthranieri.com/balboa-pool/",
                               "https://www.kqed.org/arts/13851184/san-franciscos-balboa-pool-reopens-with-a-splashy-new-mural"], near_m=700, show_m=2500)
def balboa_pool(m):
    """Balboa Pool as rebuilt in 2019 (ELS and Kuth Ranieri): the concrete swimming hall with its five frames, and the
    entrance across its north-east end, all glass, with the name on it and a folded steel porch at one side.
    Its mural by Jason Jagel is on a wall inside, over the water, so it is not drawn. The bank side is ASSUMED to have
    the same glass as the lawn side (the photos from inside show windows on it)."""
    plan = Plan(-24.65, -18.53, -33.3)  # u across the hall towards the lawn, v along it to the north-east
    swimming_hall(m, plan)
    ring, top = plan.box(-5, 28.5, 40, 55), 7.1
    for i, (p, q) in enumerate(sides(ring)):
        if i == 2:
            continue
        m.panel(p, q, UNDER, top + RIM, POOL_WALL)
    front = Wall(m, ring[2], ring[3])
    look = Look(POOL_WALL, POOL_GLASS, POOL_BLUE, depth=0.2, bars=0.12, split=1.45, blinds=0.0, lamps=0.04)
    across = [(0.5, front.length - 0.4)]
    front.draw(UNDER, top + RIM, [(1.7, 3.35, across), (3.45, 5.2, across), (5.3, 6.95, across)], look)
    m.flat(ring, top, (0.40, 0.40, 0.39))
    middle = front.at(front.length * 0.745, 0.03)
    m.sign("BALBOA POOL", (*middle, 6.1), 90 - 33.3, 1.5, (0.34, 0.60, 0.54), width=15.0, thick=0.0)
    steel = (0.085, 0.105, 0.125)
    m.block(plan.box(13, 29.5, 55.3, 61), UNDER, 1.4, mix(POOL_WALL, CONCRETE, 0.5))  # the terrace at the top of the steps
    m.block(plan.box(13, 30.2, 55.3, 61), 5.1, 5.55, steel, under=True)
    foot, head = plan((27.6, 55.6), (28.0, 55.6), (28.0, 60.8), (27.6, 60.8)), plan((29.4, 55.6), (29.8, 55.6), (29.8, 60.8), (29.4, 60.8))
    m.skin(foot, 1.4, 5.1, steel, top=head)  # its end wall leans outwards
    if m.near:
        for u in (14.0, 20.5):
            c = plan((u, 60.5))[0]
            m.beam((*c, 1.4), (*c, 5.1), 0.2, steel)
        for k in range(1, 5):  # the steps down to the path
            m.block(plan.box(21, 29.5, 61 + 0.45 * (k - 1), 61 + 0.45 * k), UNDER, 1.4 - 0.27 * k, CONCRETE)
    m.block(plan.box(2.6, 18, -5.5, -0.4), UNDER, 3.7, (0.43, 0.38, 0.31), top_rgb=(0.2, 0.2, 0.2))  # the slatted machine yard


if __name__ == "__main__":
    main("west")
