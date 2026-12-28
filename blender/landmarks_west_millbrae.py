"""The buildings round Millbrae station: the station's garage, the two laboratories across Millbrae
Avenue, and the flats on Rollins Road. landmarks_west.py registers them; this file also builds them alone.

Outlines and heights are from data/landmarks/sites_west.json. The Avia and Hanover buildings are newer than the lidar, so their
heights come from the storey heights the owner and the architect published. What no photo showed is marked ASSUMED.

Each building is drawn in its own two directions: u runs along the wall that faces the railway, and v runs back from
that wall into the building. frame() turns (u, v) into the landmark's x and y.
"""
from __future__ import annotations

import math
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import garage_bays  # noqa: E402
from landmark_kit import DARK_GLASS, GRAVEL, STEEL, Style, inset, landmark, main, mix, simpler  # noqa: E402

PALE, CREAM, CANVAS = (0.47, 0.46, 0.43), (0.62, 0.53, 0.27), (0.66, 0.64, 0.56)
WHITE, CHARCOAL, PLANTS = (0.62, 0.62, 0.60), (0.05, 0.053, 0.058), (0.035, 0.05, 0.02)
COPPER = (0.27, 0.10, 0.05)
SFYIMBY = "https://sfyimby.com/"


def frame(m, start, end):
    """A function from metres along the line start to end (world x and y), and metres to its left, to the landmark's
    own x and y. The outside of the building is then on the line's right."""
    o, d = np.array(start) - m.site.at, np.subtract(end, start)
    d = d / np.hypot(*d)
    left = np.array([-d[1], d[0]])
    return lambda u, v=0.0: o + d * u + left * v


def ring_of(at, *points) -> np.ndarray:
    return np.array([at(u, v) for u, v in points])


def slab(m, at, u0, u1, v0, v1, z0, z1, rgb, mat="matte", top_rgb=None, under=True) -> None:
    """A box given by its reach in u, v and z."""
    m.block(ring_of(at, (u0, v0), (u1, v0), (u1, v1), (u0, v1)), z0, z1, rgb, mat, top_rgb=top_rgb, under=under)


def barrel(m, at, u0, u1, v0, v1, z, rise, rgb, gable=None, steps=8) -> None:
    """An arched roof over a rectangle, with its curve seen from the front and the back. gable fills in the ends."""
    steps = steps if m.near else 4
    t = np.linspace(0, math.pi, steps + 1)
    us, zs = (u0 + u1) / 2 - np.cos(t) * (u1 - u0) / 2, z + np.sin(t) * rise
    for a, b, za, zb in zip(us, us[1:], zs, zs[1:]):
        face = [(*at(a, v0), za), (*at(b, v0), zb), (*at(b, v1), zb), (*at(a, v1), za)]
        m.quad("matte", face, rgb)
        if gable is None:
            m.quad("matte", [(x, y, h - 0.12) for x, y, h in face[::-1]], mix(rgb, (0, 0, 0), 0.25))
        else:
            mid = (u0 + u1) / 2
            m.quad("matte", [(*at(mid, v0), z), (*at(b, v0), zb), (*at(a, v0), za)], gable)
            m.quad("matte", [(*at(mid, v1), z), (*at(a, v1), za), (*at(b, v1), zb)], gable)


def roof(m, ring, z, wall, rail=1.0, plant=6, tall=2.6, rgb=GRAVEL) -> None:
    m.parapet(ring, z, rail, wall, 0.35)
    m.flat(inset(ring, 0.35) if m.near else ring, z, rgb)
    if m.near and plant:
        m.roof_plant(inset(ring, 1.5), z, plant, tall)


# ------------------------------------------------------------------ the station garage

DECK, FLOOR = 15.1, 15.1 / 4  # the open top deck, from the lidar, and one storey below it


@landmark("millbrae_garage", refs=["https://www.watrydesign.com/project/bart-millbrae-parking-structure", "https://assets.cushmanwakefield.com/-/pmedia/181424/0/avialabs-brochure-08-2025.pdf"], near_m=700, show_m=4000)
def millbrae_garage(m):
    """BART's 2002 garage (VBN and Watry): five levels of pale concrete. Its long south-east front has a clock tower at
    the station end and two open stair towers under arched canvas roofs. The fronts with no photo (north-west and
    north-east) are ASSUMED to be as plain as the rest. The yellow pipe rail is shown on the south-east front only."""
    at = frame(m, (4291.36, -15125.67), (4417.62, -15034.35))
    ring = simpler(m.site.outline, 1.0)
    look = Style("deck", wall=PALE, bay=8.1, storey=FLOOR)
    origin, inward = at(0), at(0, 1) - at(0)
    for i, p in enumerate(ring):
        q = ring[(i + 1) % len(ring)]
        if max(abs((p - origin) @ inward), abs((q - origin) @ inward)) > 3:  # every side but the south-east front
            m.wall(p, q, 0, DECK, look)
            m.panel(p, q, DECK, DECK + 1.1, PALE)
            if m.near:
                piers(m, frame(m, p + m.site.at, q + m.site.at), float(np.hypot(*(q - p))))
    for a, b in ((10.0, 68.5), (75.5, 148.8)):
        m.wall(at(a), at(b), 0, DECK, look)
        m.panel(at(a), at(b), DECK, DECK + 1.1, PALE)
        if m.near:
            piers(m, lambda u, v=0.0, a=a: at(a + u, v), b - a, rail=True)
    m.flat(ring, DECK, (0.125, 0.122, 0.118))  # against the asphalt round it in the aerial photo
    if m.near:
        for i, p in enumerate(ring):  # the inner face of the top deck's wall
            m.panel(ring[(i + 1) % len(ring)], p, DECK, DECK + 1.1, PALE, out=0.3)
        for u in range(20, 150, 18):
            for v in (17, 34, 51):
                m.beam((*at(u, v), DECK), (*at(u, v), DECK + 6), 0.16, STEEL)
        towers = [ring_of(at, (a, -1.7), (b, -1.7), (b, 8.6), (a, 8.6)) for a, b in ((-0.7, 10.1), (68.5, 75.5), (148.8, 155.8))]
        for line in garage_bays.bays(ring, towers, DECK):  # as in the 2024 aerial photo; the lines' exact places are ASSUMED
            m.quad("street_paint", line, WHITE)
    for u in (68.5, 148.8):
        stair_tower(m, at, u, 7.0)
    clock_tower(m, at)


def piers(m, at, length: float, rail: bool = False) -> None:
    """The columns that stand out of a deck front, the panels between them, and the yellow pipes up the main front."""
    bays = max(1, round(length / 8.1))
    step = length / bays
    for k in range(bays + 1):
        u = min(max(k * step, 0.5), length - 0.5)
        slab(m, at, u - 0.5, u + 0.5, -0.4, 0.0, 0, DECK + 0.2, PALE, under=False)
        if rail:
            m.beam((*at(u, -0.6), 4.0), (*at(u, -0.6), DECK + 3.0), 0.16, CREAM)
            if k % 2:
                m.beam((*at(u, -0.6), DECK + 3.0), (*at(u, -0.6), DECK + 5.2), 0.1, STEEL)
        if k < bays and step > 4:
            for level in range(1, 5):
                z = level * FLOOR
                slab(m, at, u + 1.7, u + step - 1.7, -0.16, 0.0, z + 0.1, z + 1.35, mix(PALE, (1, 1, 1), 0.12))
    if rail:
        for z in (DECK + 2.5, DECK + 3.0):
            m.beam((*at(0.4, -0.6), z), (*at(length - 0.4, -0.6), z), 0.14, CREAM)


def stair_tower(m, at, u: float, wide: float) -> None:
    """An open concrete frame with the stairs inside, under a canvas arch on yellow trusses."""
    top = DECK + 3.4
    open_frame = Style("punched", wall=PALE, glass=(0.05, 0.05, 0.048), bay=2.33, storey=top / 5, win_w=0.68, win_h=0.68, sill=0.1, depth=0.9, blinds=0, lamps=0)
    foot = ring_of(at, (u, -0.5), (u + wide, -0.5), (u + wide, 7.0), (u, 7.0))
    m.walls(foot, 0, top, open_frame)
    m.flat(foot, top, PALE)
    barrel(m, at, u - 0.7, u + wide + 0.7, -1.4, 8.0, top + 0.7, 1.9, CANVAS)
    if m.near:
        for v in (-1.2, 7.8):
            m.beam((*at(u - 0.6, v), top + 0.7), (*at(u + wide + 0.6, v), top + 0.7), 0.16, CREAM)
            for a, b, z in ((0.3, 2.0, 2.2), (6.7, 5.0, 2.2), (2.3, 3.5, 2.5), (4.7, 3.5, 2.5)):
                m.beam((*at(u + a, v), top), (*at(u + b, v), top + z), 0.12, CREAM)


def clock_tower(m, at) -> None:
    """The lift tower: pale green porcelain panels in a concrete grid, and a clock under a small barrel roof."""
    panel, joint, roof_green = (0.30, 0.365, 0.335), (0.42, 0.41, 0.37), (0.07, 0.105, 0.105)
    low, high = 20.2, 20.9
    slab(m, at, -0.6, 10.0, -0.9, 8.5, 0, low, panel, top_rgb=GRAVEL, under=False)
    slab(m, at, 2.3, 7.1, -1.5, 8.2, 0, high, panel, under=False)
    barrel(m, at, 2.3, 7.1, -1.5, 8.2, high, 2.1, roof_green, gable=panel)
    if not m.near:
        return
    for u in (-0.45, 2.45, 6.95, 9.85):
        slab(m, at, u - 0.18, u + 0.18, -1.62 if 2 < u < 8 else -1.02, -0.5, 0, high if 2 < u < 8 else low, joint, under=False)
    for z in np.arange(FLOOR, low, FLOOR):
        slab(m, at, -0.7, 10.1, -1.0, 8.6, z - 0.1, z + 0.1, joint)
        slab(m, at, 2.2, 7.2, -1.6, -0.9, z - 0.1, z + 0.1, joint)
    turn = np.linspace(0, 2 * math.pi, 25)
    for size, rgb, out in ((1.25, (0.12, 0.13, 0.13), -1.58), (1.12, (0.74, 0.74, 0.70), -1.62)):
        for a, b in zip(turn, turn[1:]):
            m.quad("matte", [(*at(4.7, out), 19.1), (*at(4.7 + size * math.cos(a), out), 19.1 + size * math.sin(a)),
                             (*at(4.7 + size * math.cos(b), out), 19.1 + size * math.sin(b))], rgb)
    for du, dz in ((0.55, 0.35), (-0.25, 0.85)):
        m.beam((*at(4.7, -1.66), 19.1), (*at(4.7 + du, -1.66), 19.1 + dz), 0.09, CHARCOAL)


# ------------------------------------------------------------------ the laboratories

AVIA = [0.4, 5.05, 9.47, 13.89, 18.31, 22.73, 27.15]  # 15 ft 3 in, then five storeys of 14 ft 6 in (the owner's brochure)


# Caltrain's two platform shelters are open roofs (ways 1492076541 and 1492076540 on OpenStreetMap), but the plain buildings
# show them as closed houses 7 m tall beside the rails.
CALTRAIN_SHELTERS = [
    [[4417.4, -15375.9], [4386.5, -15336.5], [4384.9, -15337.7], [4415.8, -15377.2]],
    [[4480.4, -15454.2], [4449.5, -15414.8], [4447.3, -15416.5], [4478.1, -15455.9]],
]


@landmark("millbrae_labs", refs=["https://assets.cushmanwakefield.com/-/pmedia/181424/0/avialabs-brochure-08-2025.pdf",
                                 SFYIMBY + "?p=18878", "https://www.smdailyjournal.com/news/local/millbrae-biotech-campus-to-welcome-tenants-by-early-2025/article_bc227ed8-9d91-11ee-a615-7b1bcf8152f4.html"],
          near_m=800, show_m=5000, hide_more=CALTRAIN_SHELTERS)
def millbrae_labs(m):
    """Avia Labs (210 Harriet Tubman Way, finished 2025) beside the railway, and the Alexandria Center (230, finished
    about 2025) behind it. Avia is drawn from the visit's photos of the finished building."""
    avia(m)
    alexandria(m)


def avia(m) -> None:
    """Six storeys: a glass end towards Millbrae Avenue, a white grid of tall windows over the tracks, a base of
    blue grey strips, and a sixth floor that stops a third of the way along, with grey plant walls behind it."""
    at = frame(m, (4384.79, -15273.6), (4453.82, -15360.94))
    glass = Style("curtain", glass=(0.055, 0.10, 0.14), frame=(0.30, 0.33, 0.35), bay=3.0, storey=4.42, fin=0.1, blinds=0.12, lamps=0.01)
    grid = Style("punched", wall=WHITE, glass=(0.045, 0.065, 0.075), bay=3.0, storey=4.42, win_w=0.64, win_h=0.79, sill=0.09, depth=0.5, blinds=0.1, lamps=0.01)
    third, fourth, _, sixth, top = AVIA[2:]
    west, bend, south, east, north = (0, 6.7), (34.4, 0), (111.5, 0), (111.5, 56.9), (0, 56.9)
    glass_ends = (17.5, 3.3)  # on the slanting side, where the glass gives way to the white grid
    avia_base(m, at, third)
    # The third floor stands back under the north end, and comes forward with the white grid from the bend on.
    m.walls(ring_of(at, (6, 12), (34.4, 6), (34.4, 45), (6, 45)), third, fourth, replace(glass, glass=DARK_GLASS, bay=4))
    for a, b, look, z0, z1 in ((west, glass_ends, glass, fourth, top), (glass_ends, bend, grid, fourth, top), (bend, (54.5, 0), grid, third, top),
                               ((54.5, 0), south, grid, third, sixth), (south, east, grid, third, sixth),
                               (east, (78, 56.9), grid, third, sixth), ((78, 56.9), (36, 56.9), grid, third, top),
                               ((36, 56.9), north, glass, fourth, top), (north, west, glass, fourth, top)):
        m.wall(at(*a), at(*b), z0, z1, look)
        if m.near and look is grid:
            window_corners(m, at(*a), at(*b), z0, z1, grid)
    m.flat(ring_of(at, west, bend, (34.4, 56.9), north), fourth, WHITE, down=True)
    m.flat(ring_of(at, bend, south, east, (34.4, 56.9)), third, WHITE, down=True)
    for v in (0, 56.9):  # the sides of the grid that hang below the glass
        m.panel(at(34.4, 56.9 if v == 0 else 28), at(34.4, 28 if v == 0 else 0), third, fourth, WHITE)
    upper = ring_of(at, west, bend, (54.5, 0), (54.5, 6), (78, 6), (78, 56.9), north)
    lower = ring_of(at, (54.5, 0), south, east, (78, 56.9), (78, 6), (54.5, 6))
    roof(m, upper, top, WHITE, 0.7, 0, rgb=(0.31, 0.31, 0.30))
    roof(m, lower, sixth, WHITE, 0.9, 0, rgb=(0.27, 0.27, 0.26))
    m.panel(at(54.5, 0), at(54.5, 6), sixth, top, WHITE)
    m.panel(at(78, 6), at(78, 56.9), sixth, top, (0.17, 0.17, 0.17))
    avia_roof(m, at, sixth, top)


def window_corners(m, p, q, z0, z1, st) -> None:
    """The slanted corners of the white grid's windows, one at the top and one at the bottom of each."""
    length = float(np.hypot(*(q - p)))
    rows, bays = max(1, round((z1 - z0) / st.storey)), max(1, round(length / st.bay))
    h, step = (z1 - z0) / rows, (q - p) / bays
    d = step / np.hypot(*step)
    for r in range(rows):
        low, high = z0 + (r + st.sill) * h, z0 + (r + st.sill + st.win_h) * h
        for k in range(bays):
            e = p + step * (k + (1 + st.win_w) / 2)
            m.quad("matte", [(*(e - d * 0.45), high), (*e, high - 0.9), (*e, high)], st.wall)
            m.quad("matte", [(*(e - d * 0.45), low), (*e, low), (*e, low + 0.7)], st.wall)


def avia_base(m, at, top: float) -> None:
    """The two parking storeys: blue grey strips to the railway, concrete at the south end, a glass lobby to the north and
    a painted wall to Millbrae Avenue. The painting's real pattern is not copied: its colours are kept in plain arcs."""
    light, dark, grey = (0.095, 0.12, 0.145), (0.025, 0.03, 0.036), (0.16, 0.16, 0.158)
    front = [(2.9, -3.6), (25.3, 1.2), (34.4, 1.0), (103, 1.0)]
    for (u0, v0), (u1, v1) in zip(front, front[1:]):
        a, b = at(u0, v0), at(u1, v1)
        count = max(1, round(float(np.hypot(*(b - a))) / 1.15))
        if not m.near:
            m.panel(a, b, 0, top, mix(light, dark, 0.4))
            continue
        for k in range(count):
            for r in range(3):
                z = [0, 3.2, 6.3, top][r:r + 2]
                shade = m.rng.uniform(0.85, 1.15)
                m.panel(a + (b - a) * k / count, a + (b - a) * (k + 1) / count, *z, tuple(c * shade for c in (dark if (k + r) % 3 == 0 else light)))
    m.panel(at(103, 1), at(103, 9), 0, top, grey)          # the open corner over the garage way in
    m.panel(at(103, 9), at(110.5, 9), 0, top, grey)
    m.panel(at(110.5, 9), at(110.5, 56), 0, top, grey)
    slab(m, at, 109.6, 110.6, 0.8, 1.8, 0, top, WHITE, under=False)
    m.panel(at(110.5, 56), at(40, 56), 0, top, grey)
    lobby = Style("curtain", glass=(0.045, 0.065, 0.07), frame=CHARCOAL, bay=2.6, storey=4.6, fin=0.1, lamps=0.1)
    m.wall(at(40, 56), at(40, 46), 0, top, lobby)
    m.wall(at(40, 46), at(3, 46), 0, top, lobby)
    m.wall(at(3, 46), at(3, 34), 0, top, lobby)
    m.panel(at(3, 34), at(2.9, -3.6), 0, top, (0.60, 0.59, 0.55))
    m.flat(ring_of(at, (2.9, -3.6), (25.3, 1.2), (34.4, 1.0), (34.4, 46), (3, 46)), top, (0.36, 0.36, 0.34))
    # the white rim and the planting of the terrace at the pointed corner
    m.panel(at(2.9, 26), at(2.9, -3.6), top - 1.4, top + 1.0, WHITE, out=0.12)
    m.panel(at(2.9, -3.6), at(19, -0.15), top - 1.4, top + 1.0, WHITE, out=0.12)
    if m.near:
        slab(m, at, 3.4, 5.4, -1.8, 24, top, top + 1.2, PLANTS, under=False)
        m.block(ring_of(at, (5.4, -1.8), (18, 1.0), (18, 3.0), (5.4, 1.0)), top, top + 1.1, PLANTS)
        painted_wall(m, at, top)


def painted_wall(m, at, top: float) -> None:
    """Broad arcs of colour on the wall towards Millbrae Avenue."""
    colours = [(0.02, 0.38, 0.45), (0.62, 0.17, 0.01), (0.55, 0.02, 0.16), (0.60, 0.42, 0.05), (0.18, 0.46, 0.42)]
    for k in range(9):
        c, r, rgb = 31 - k * 3.6, 3.0 + (k % 3) * 0.7, colours[k % 5]
        base, flip = (0.3, 1) if k % 2 else (top - 0.3, -1)
        for share, colour in ((1.0, rgb), (0.55, colours[(k + 2) % 5])):
            t = np.linspace(0, math.pi, 13)
            x = 2.86 - 0.02 * k - (0.01 if share < 1 else 0)
            for a, b in zip(t, t[1:]):
                tri = [(*at(x, c), base), (*at(x, c - r * share * math.cos(a)), base + flip * 1.9 * r * share * math.sin(a)),
                       (*at(x, c - r * share * math.cos(b)), base + flip * 1.9 * r * share * math.sin(b))]
                m.quad("matte", tri if flip > 0 else tri[::-1], colour)


def avia_roof(m, at, sixth: float, top: float) -> None:
    """The grey walls round the plant behind the sixth floor, and the white machines on the roof."""
    grey, inner = (0.17, 0.17, 0.17), (0.11, 0.12, 0.13)
    walled = ring_of(at, (54.5, 6), (104, 6), (104, 51), (78, 51), (78, 6.2), (54.5, 6.2))
    yard = ring_of(at, (78, 6), (104, 6), (104, 51), (78, 51))
    m.panel(at(54.5, 6), at(104, 6), sixth, top, grey)
    m.panel(at(104, 6), at(104, 51), sixth, top, grey)
    m.panel(at(104, 51), at(78, 51), sixth, top, grey)
    if not m.near:
        m.flat(yard, top, inner)
        return
    for i in range(3):  # the inside of those walls
        p, q = walled[[0, 1, 2][i]], walled[[1, 2, 3][i]]
        m.panel(q, p, sixth, top, inner, out=0.25)
    for a, b, c, d, high in ((8, 22, 14, 24, 2.6), (24, 40, 12, 22, 2.8), (26, 46, 25, 33, 2.4), (44, 60, 13, 21, 2.6), (64, 76, 12, 24, 2.2), (12, 30, 36, 44, 2.4)):
        slab(m, at, a, b, c, d, top, top + high, (0.33, 0.33, 0.32), under=False)
    slab(m, at, 46, 76, 28, 44, top, top + 3.2, grey, top_rgb=(0.05, 0.06, 0.085), under=False)  # solar panels on the plant room
    slab(m, at, 82, 100, 14, 40, sixth, sixth + 2.4, (0.36, 0.36, 0.35), top_rgb=(0.05, 0.06, 0.085), under=False)
    for u in np.arange(57, 103, 2.4):  # planters along the terrace wall
        slab(m, at, u, u + 1.9, 4.8, 5.8, sixth, sixth + 1.5, PLANTS, under=False)


def alexandria(m) -> None:
    """Six storeys (lidar roof 28.9 m): dark green glass, a two storey box of deep white uprights along the street fronts,
    and orange brown fins towards the courtyard (WRNS Studio). The owner's photos of Avia show the roof, the glass, the white
    box and the copper edge as built. The courtyard front is from the architect's pictures."""
    at = frame(m, (4439.7, -15224.69), (4508.14, -15311.97))
    ring = simpler(next(p["outline"] for p in m.site.parts if p["osm"] == "w1249293522"), 0.6)
    glass = Style("curtain", glass=(0.04, 0.065, 0.066), frame=(0.13, 0.15, 0.155), bay=1.65, storey=4.8, fin=0.09, fin_every=2, blinds=0.12, lamps=0.02)
    copper = Style("curtain", glass=(0.05, 0.07, 0.075), frame=COPPER, bay=1.5, storey=4.8, fin=0.42, fin_every=2, blinds=0.1, lamps=0.03)
    foot = Style("bands", wall=(0.16, 0.16, 0.155), glass=DARK_GLASS, frame=(0.13, 0.13, 0.125), bay=2.2, storey=4.9, win_h=0.5, sill=0.22, depth=0.3, fin=0.5, lamps=0.08)
    low, box_top, top = 4.9, 14.5, 28.9
    courtyard = lambda p: p @ (at(0, 1) - at(0)) > at(0, 30) @ (at(0, 1) - at(0))  # noqa: E731
    m.walls(ring, 0, low, foot)
    for i, p in enumerate(ring):
        q = ring[(i + 1) % len(ring)]
        m.wall(p, q, low, top, copper if courtyard(p) and courtyard(q) else glass)
    white = Style("curtain", glass=(0.045, 0.06, 0.065), frame=(0.56, 0.55, 0.51), bay=2.1, storey=4.8, fin=0.5, blinds=0.12, lamps=0.03)
    street = ring_of(at, (7.1, 39.2), (-1.1, -0.9), (80, -0.9), (80, 0.1))
    rim = np.vstack([street, ring_of(at, (0.1, 0.1), (8.0, 39.0))])
    for p, q in zip(street, street[1:]):
        m.wall(p, q, low, box_top, white)
    m.flat(rim, box_top, white.frame)
    m.flat(rim, low, white.frame, down=True)
    slab(m, at, 111.6, 112.6, 30.5, 33.6, low, top + 0.8, COPPER)  # the copper blade at the east corner
    roof(m, ring, top, (0.12, 0.14, 0.14), 0.9, 0, rgb=(0.30, 0.30, 0.29))
    if m.near:
        for z in (low, box_top - 0.5):  # the white box's top and bottom rims
            for p, q in zip(street[:2], street[1:]):
                m.panel(p, q, z, z + 0.5, white.frame, out=0.53)
        m.roof_plant(inset(ring, 3.0), top, 16, 2.1, (0.33, 0.33, 0.32))


# ------------------------------------------------------------------ the flats

TAN, PLUM, LILAC = (0.41, 0.235, 0.125), (0.085, 0.045, 0.048), (0.56, 0.57, 0.60)
HANOVER_GARAGE = [(4556.14, -15411.73), (4613.53, -15368.86), (4646.21, -15411.55), (4632.13, -15421.81), (4627.27, -15423.58), (4619.19, -15412.97), (4601.52, -15427.3),
                  (4594.6, -15430.97), (4575.13, -15432.01), (4564.5, -15429.94), (4554.27, -15416.07)]  # OSM way 1280992001


@landmark("millbrae_rollins", refs=["https://www.blach.com/?p=6204", SFYIMBY + "2023/04/gateway-at-millbrae-officially-opens-in-san-mateo-county.html", SFYIMBY + "?p=21337",
                                    "https://www.hanoverco.com/property/hanover-burlingame/"], near_m=900, show_m=4000, hide_more=[HANOVER_GARAGE])
def millbrae_rollins(m):
    """The Rollins (181 Rollins Road, 2022) beside the station garage, and Hanover Burlingame (1881 Rollins Road, 420 flats)
    400 m to the south-east with its own garage towards the railway."""
    the_rollins(m)
    hanover(m)


def the_rollins(m) -> None:
    """Five storeys: a tan south corner under a black roof edge that dips like a wave, a black upright with the name on it,
    and a white and plum wing with balconies along the street. The north-east side is ASSUMED."""
    at = frame(m, (4397.36, -14964.4), (4431.99, -15013.34))
    low, storey, flat_roof = 4.3, 3.05, 16.5
    homes = Style("punched", wall=LILAC, glass=(0.04, 0.055, 0.05), bay=3.6, storey=storey, win_w=0.42, win_h=0.62, sill=0.2, depth=0.2, blinds=0.12, lamps=0.02)
    tan = replace(homes, wall=TAN, bay=5.2, win_w=0.58, win_h=0.56, sill=0.24)
    shop = Style("curtain", glass=DARK_GLASS, frame=CHARCOAL, bay=2.6, storey=low, fin=0.2, lamps=0.1)
    m.wall(at(51, 0.6), at(59.3, 0.6), 0, low, shop)
    m.wall(at(59.3, 0.6), at(59.3, 26), 0, low, shop)
    m.flat(ring_of(at, (51, 0), (59.9, 0), (59.9, 26), (59.3, 26), (59.3, 0.6), (51, 0.6)), low, TAN, down=True)
    m.panel(at(51), at(54), low, flat_roof, TAN)
    m.wall(at(54), at(59.9), low, flat_roof, replace(tan, bay=2.9, win_w=0.24))
    m.wall(at(59.9), at(59.9, 26), low, flat_roof, tan)
    rollins_wing(m, at, homes)
    for a, b, look in (((59.9, 26), (43, 26), tan), ((43, 26), (43, 19.4), tan), ((43, 19.4), (24.5, 19.4), homes), ((24.5, 19.4), (24.5, 23.3), homes),
                       ((24.5, 23.3), (0, 23.3), homes), ((0, 23.3), (0, 9.4), homes), ((0, 9.4), (11.6, 9.4), homes), ((11.6, 9.4), (11.6, 3), homes), ((11.6, 3), (18.9, 3), homes)):
        m.wall(at(*a), at(*b), 0.0, flat_roof, look)
    ring = ring_of(at, (0, 9.4), (11.6, 9.4), (11.6, 3), (18.9, 3), (18.9, 0), (59.9, 0), (59.9, 26), (43, 26), (43, 19.4), (24.5, 19.4), (24.5, 23.3), (0, 23.3))
    m.flat(ring, flat_roof, (0.29, 0.29, 0.28))
    north = ring_of(at, (48.8, 6), (48.8, 19.4), (24.5, 19.4), (24.5, 23.3), (0, 23.3), (0, 9.4), (11.6, 9.4), (11.6, 3), (18.9, 3), (18.9, 0), (48.8, 0))
    for p, q in zip(north[1:], north[2:]):
        m.panel(p, q, flat_roof, flat_roof + 0.9, LILAC)
        m.panel(q, p, flat_roof, flat_roof + 0.9, LILAC, out=0.3)
    wave(m, at, flat_roof)
    if m.near:
        rollins_trim(m, at, flat_roof, low, storey)


def wave(m, at, z: float) -> None:
    """The wall above the top windows and the black edge over it, high at the south corner and dipping along the front."""
    count = 14 if m.near else 5

    def height(v: float) -> float:
        t = min(max((v - 1.0) / 10.0, 0.0), 1.0)
        return 19.0 - 2.1 * t * t * (3 - 2 * t)
    vs = np.linspace(0, 26, count + 1)
    edge = [(51.0, 0.0, 19.0)] + [(59.9, v, height(v)) for v in vs] + [(43.0, 26.0, height(26))]
    for (u0, v0, h0), (u1, v1, h1) in zip(edge, edge[1:]):
        p, q = at(u0, v0), at(u1, v1)
        out = np.array([q[1] - p[1], p[0] - q[0]]) / np.hypot(*(q - p))
        m.quad("matte", [(*p, z), (*q, z), (*q, h1), (*p, h0)], TAN)
        a, b, c, d = p + out * 0.35, q + out * 0.35, q - out * 0.6, p - out * 0.6
        m.quad("metal", [(*a, h0), (*b, h1), (*b, h1 + 0.95), (*a, h0 + 0.95)], CHARCOAL)
        m.quad("metal", [(*a, h0 + 0.95), (*b, h1 + 0.95), (*c, h1 + 0.95), (*d, h0 + 0.95)], CHARCOAL)
        m.quad("matte", [(*b, h1), (*a, h0), (*p, h0), (*q, h1)], CHARCOAL)
        m.quad("matte", [(*c, z), (*d, z), (*d, h0 + 0.95), (*c, h1 + 0.95)], CHARCOAL)  # its back, seen over the roof
    slab(m, at, 48.6, 51.0, -0.8, 1.6, 0, 19.95, CHARCOAL, "metal")  # the black upright
    slab(m, at, 59.5, 60.25, -0.35, 0.4, 19.0, 19.95, CHARCOAL, "metal")  # and the corner of the roof edge
    slab(m, at, 59.4, 60.3, 25.2, 26.5, 0, height(26) + 0.95, CHARCOAL, "metal")


def rollins_wing(m, at, homes) -> None:
    """The wing along the street, white at the ends and on top, with plum balconies set back into it."""
    storey = 16.5 / 5
    deep = replace(homes, wall=PLUM, glass=(0.05, 0.035, 0.035), bay=3.35, storey=storey, win_w=0.86, win_h=0.82, sill=0.06, depth=1.3, blinds=0, lamps=0.03)
    plain = replace(homes, storey=storey)
    for a, b, z0, z1, look in ((18.9, 23.5, 0, 16.5, plain), (23.5, 27.0, 0, storey, plain), (23.5, 27.0, storey, 16.5, deep), (27.0, 30.5, 0, 16.5, plain),
                               (30.5, 48.8, 0, storey, plain), (30.5, 48.8, storey, storey * 4, deep), (30.5, 48.8, storey * 4, 16.5, replace(deep, wall=LILAC))):
        m.wall(at(a), at(b), z0, z1, look)
    if not m.near:
        return
    m.panel(at(23.5), at(27.0), 16.5, 17.42, PLUM, out=0.05)
    for a, b, rows in ((23.5, 27.0, range(1, 5)), (30.5, 48.8, range(1, 5))):
        bays = max(1, round((b - a) / 3.35))
        for k in range(bays):
            for r in rows:
                u, z = a + (b - a) * k / bays + 0.25, r * storey + 0.25
                for i in range(4):
                    m.panel(at(u), at(u + 2.85), z + i * 0.28, z + i * 0.28 + 0.1, CHARCOAL, out=0.04)


def rollins_trim(m, at, top: float, low: float, storey: float) -> None:
    """The name, the black window boxes, the white strip and the solar heaters on the roof."""
    facing = math.degrees(math.atan2(*(at(0, -1) - at(0))[::-1]))
    pale = (0.72, 0.72, 0.70)
    m.sign("THE", (*at(49.8, -0.95), 18.0), facing, 0.5, pale, thick=0.1)
    for k, letter in enumerate("ROLLINS"):
        m.sign(letter, (*at(49.8, -0.95), 16.6 - 1.35 * k), facing, 0.95, pale, thick=0.1)
    slab(m, at, 51.0, 51.9, -0.06, 0.3, 4.6, 16.0, LILAC)
    slab(m, at, 51.15, 51.5, -0.1, 0.28, 5.4, 15.2, DARK_GLASS, "glass")  # its back short of the upright's, not in one plane
    for v, r in ((2.6, 1), (7.8, 0), (13.0, 2), (23.4, 3)):  # the boxes round a few of the windows
        z = low + r * storey + 0.55
        for v0, v1, z0, z1 in ((v - 1.8, v + 1.8, z - 0.15, z), (v - 1.8, v + 1.8, z + 2.0, z + 2.15), (v - 1.8, v - 1.65, z, z + 2.0), (v + 1.65, v + 1.8, z, z + 2.0)):
            slab(m, at, 59.8, 60.6, v0, v1, z0, z1, CHARCOAL)
    for r in range(4):  # bars between the panes of each group of windows
        for k in range(5):
            for share in (-0.5, 0.5):
                v, z = 5.2 * (k + 0.5) + share, low + (r + 0.24) * storey
                m.panel(at(59.82, v - 0.06), at(59.82, v + 0.06), z, z + 0.56 * storey, CHARCOAL)
    slab(m, at, 59.8, 60.15, 17.6, 19.6, 0, 11.5, LILAC)
    for z in (5.5, 8.6):
        slab(m, at, 60.0, 60.2, 18.2, 19.0, z, z + 1.5, DARK_GLASS, "glass")
    for u in np.arange(30, 47, 2.6):
        m.quad("glass", [(*at(u, 4), top + 1.0), (*at(u + 2.1, 4), top + 1.0), (*at(u + 2.1, 7), top + 2.6), (*at(u, 7), top + 2.6)], (0.04, 0.05, 0.075))
        m.quad("matte", [(*at(u + 2.1, 4), top + 1.0), (*at(u, 4), top + 1.0), (*at(u, 7), top + 2.6), (*at(u + 2.1, 7), top + 2.6)], STEEL)
    slab(m, at, 20, 30, 8, 14, top, top + 3.0, CHARCOAL, under=False)  # the lift head, 19.8 m by the lidar


def hanover(m) -> None:
    """Five storeys of white and brown stucco, 16.7 m to the roof and 18.3 m to the parapet on BDE Architecture's drawing, with an
    open garage as high beside it. Nobody's photo of it was at hand: the colours are the architect's, and where white changes to
    brown on the sides he did not draw is ASSUMED. The courtyards are drawn as plain wells, placed by eye from his plan."""
    part = next(p for p in m.site.parts if p["osm"] == "w1280992002")
    ring = simpler(part["outline"], 1.6 if m.near else 3.0)
    white, brown, dark, wood = (0.56, 0.55, 0.52), (0.12, 0.103, 0.082), (0.07, 0.07, 0.072), (0.36, 0.19, 0.075)
    homes = Style("punched", wall=white, glass=(0.06, 0.085, 0.10), frame=dark, bay=4.2, storey=3.25, win_w=0.48, win_h=0.6, sill=0.22, depth=0.22, blinds=0.2, lamps=0.02)
    first, top = 3.66, 16.7
    for i, p in enumerate(ring):
        q = ring[(i + 1) % len(ring)]
        length = float(np.hypot(*(q - p)))
        parts = max(1, round(length / 17))
        m.wall(p, q, 0, first, replace(homes, wall=dark, storey=first, win_w=0.7, win_h=0.66, sill=0.1, lamps=0.06))
        for k in range(parts):
            a, b = p + (q - p) * k / parts, p + (q - p) * (k + 1) / parts
            wall = brown if (i + k) % 3 == 1 else white
            m.wall(a, b, first, top, replace(homes, wall=wall))
            m.panel(a, b, top, top + 1.6, wall)
            if m.near:
                m.panel(b, a, top, top + 1.6, wall, out=0.3)
                if length / parts > 10:
                    balconies(m, frame(m, a + m.site.at, b + m.site.at), length / parts, first, homes, wood if k % 2 else None)
    wells = [np.array(w) - m.site.at for w in (
        [(4655, -15362), (4668, -15352), (4676, -15366), (4664, -15378)], [(4690, -15352), (4716, -15369), (4703, -15389), (4680, -15372)],
        [(4716, -15394), (4747, -15412), (4737, -15427), (4707, -15409)])]
    m.flat(ring, top, (0.29, 0.29, 0.28), holes=wells)
    for well in wells:
        for p, q in zip(well, np.roll(well, -1, axis=0)):  # listed clockwise, so the walls look into the court
            m.panel(p, q, 3.7, top, white)
        m.flat(well, 3.7, PLANTS)
    if m.near:
        m.roof_plant(inset(ring, 3.0), top, 12, 2.4)
    hanover_garage(m, top + 1.6)


def balconies(m, at, length: float, first: float, homes, wood) -> None:
    """One stack of glass fronted balconies in the middle of a stretch of wall, and wood siding beside some of them."""
    mid = length / 2
    for r in range(4):
        z = first + r * 3.26
        slab(m, at, mid - 1.9, mid + 1.9, -1.3, 0, z - 0.1, z + 0.1, (0.5, 0.5, 0.48))
        for a, b in (((mid - 1.9, -1.3), (mid + 1.9, -1.3)), ((mid - 1.9, 0), (mid - 1.9, -1.3)), ((mid + 1.9, -1.3), (mid + 1.9, 0))):
            m.panel(at(*a), at(*b), z + 0.1, z + 1.1, (0.13, 0.22, 0.27), "glass")
            m.panel(at(*b), at(*a), z + 0.1, z + 1.1, (0.13, 0.22, 0.27), "glass")
        if wood and r < 2:
            m.panel(at(mid - 1.8), at(mid + 1.8), z + 2.75, z + 3.15, wood, out=0.05)


def hanover_garage(m, top: float) -> None:
    ring = np.array(HANOVER_GARAGE) - m.site.at
    brown = (0.25, 0.225, 0.205)
    deck = Style("deck", wall=brown, bay=8.5, storey=(top - 1.1) / 6)
    flush = replace(deck, kind="bands", glass=(0.02, 0.02, 0.022), win_h=0.55, sill=0.45, depth=0.5, fin=0, blinds=0, lamps=0)
    for p, q in zip(ring[::-1], np.roll(ring[::-1], -1, axis=0)):  # the outline is listed clockwise
        notch = any(np.allclose(c, ring[k]) for c in (p, q) for k in (3, 4, 5, 6))  # too tight a corner for deep decks
        m.wall(p, q, 0, top - 1.1, flush if notch else deck)
    roof(m, ring, top - 1.1, brown, 1.1, 0, rgb=(0.23, 0.225, 0.215))


if __name__ == "__main__":
    main("west")
