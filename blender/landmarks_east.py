"""East Bay landmarks beside the Red Line, modelled after the real buildings.

Build one, with pictures to judge it by (the small queue runs one Blender at a time):
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \\
      --python blender/landmarks_east.py -- union_apartments --shots data/landmarks/shots

Heights: a lidar height is metres above sea level and goes through m.site.up(). `street` below is the pavement
the lidar or the map plan measured there. The photos named in refs were looked at for shape and colour; none is
used as a picture on a model. Anything guessed says so.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landmarks_east_city  # noqa: E402,F401  (importing them registers their landmarks)
import landmarks_east_civic  # noqa: E402,F401
import landmarks_east_flats  # noqa: E402,F401
import landmarks_east_mlk  # noqa: E402,F401
import landmarks_east_north  # noqa: E402,F401
import landmarks_east_plaza  # noqa: E402,F401
import landmarks_east_portals  # noqa: E402,F401
import landmarks_east_richmond  # noqa: E402,F401
import landmarks_east_skyline  # noqa: E402,F401
import landmarks_east_streets  # noqa: E402,F401
import landmarks_east_towers  # noqa: E402,F401
import landmarks_east_west_oakland  # noqa: E402,F401
from landmark_faces import CORTEN, DARK_STEEL, Look, Wall, even, flag_pole, groups, rim, sides, storeys  # noqa: E402
from landmark_kit import (CONCRETE, DARK_GLASS, GRAVEL, ROOT, SINK_M, WHITE, Model,  # noqa: E402
                          inset, landmark, main, mix)

# ------------------------------------------------------------------ West Oakland

@landmark("union_apartments", refs=["https://www.dbarchitect.com/TheUnion"], near_m=500, show_m=3500)
def union_apartments(m: Model) -> None:
    """Two wings wrapped in rusted, pierced steel (it reads as red brick from the train), an open stair between
    them, and a white ribbed front with rust fins along the track. Storey heights read off the photos, ASSUMED."""
    ring, street = m.site.outline, m.site.up(4.39)
    first, storey = street + 4.6, 3.15
    roof = first + 5 * storey
    top = roof + 0.95
    white = Look((0.66, 0.65, 0.62), (0.05, 0.085, 0.095), DARK_STEEL, rib=0.6)
    rust = Look(CORTEN, (0.08, 0.11, 0.15), DARK_STEEL, depth=0.45, split=0.95)
    dark = Look((0.055, 0.058, 0.062), rib=0.5)
    shop = Look(CONCRETE, DARK_GLASS, DARK_STEEL, depth=0.5)
    m.skin(ring, -SINK_M, street, CONCRETE)
    for i, (p, q) in enumerate(sides(ring)):
        w = Wall(m, p, q)
        bays = max(1, round(w.length / 4.4))
        glazed = even(w.length, bays, 3.0) if w.length > 5 else []
        w.draw(street, first, [(street + 0.5, street + 3.5, glazed)], shop)
        if i == 5:
            _union_track_front(w, first, storey, top, white)
        elif i == 23:
            w.draw(first, top, storeys(first, storey, 5, 0.65, 2.75, even(w.length, 4, 1.9)), rust)
        elif i == 4:
            w.draw(first, top, storeys(first, storey, 5, 0.65, 2.75, [(1.3, 2.4), (4.2, 6.2), (7.5, 9.6)]), rust)
        elif i in (0, 1, 2, 3, 24):
            w.draw(first, top, [], dark)
        else:
            w.draw(first, top, storeys(first, storey, 5, 0.7, 2.7, even(w.length, bays, 1.8) if w.length > 5 else []), white)
    m.flat(ring, roof, (0.5, 0.5, 0.48))
    rim(m, ring, roof, top, (0.5, 0.5, 0.48))
    m.box((8, -8, roof), (7, 5, 3.0), (0.62, 0.62, 0.6), turn_deg=-18, under=False)
    if m.near:
        m.box((-28, 18, roof), (5, 4, 2.4), (0.3, 0.3, 0.3), turn_deg=-26, under=False)
        _union_stair(m, ring, street, first, storey, roof)


def _union_track_front(w: Wall, first: float, storey: float, top: float, look: Look) -> None:
    """Fourteen windows a floor, each with a rust-coloured box standing out on its left, over thin white ledges."""
    windows = even(w.length, 14, 2.0, 0.4)
    w.draw(first, top, storeys(first, storey, 5, 0.4, 2.85, windows), look)
    for k in range(5):
        low = first + k * storey
        for u, _ in windows:
            if w.m.near:
                w.proud(u - 0.65, u, low + 0.45, low + 2.75, 0.25, CORTEN)
            else:
                w.patch(u - 0.65, u, low + 0.45, low + 2.75, CORTEN, out=0.15)
        if w.m.near:
            w.proud(0, w.length, low - 0.1, low + 0.1, 0.25, (0.6, 0.6, 0.57))


def _union_stair(m: Model, ring, street, first, storey, roof) -> None:
    """The open stair in the corner between the wings: a landing on every floor and a flight down from each, all
    behind rusted pierced steel, on a dark frame."""
    left, right = Wall(m, ring[1], ring[2]), Wall(m, ring[4], ring[5])
    a, a2 = left.at(9.5), left.at(9.5, 4.2)
    b2, b = right.at(3.2, 1.1), right.at(0.0)
    deck = np.array([a, a2, b2, b, ring[2]])
    front = Wall(m, a2, b2)
    for k in range(6):
        z = first + k * storey
        if k < 5:
            m.flat(deck, z, (0.2, 0.2, 0.19))
            m.flat(deck, z - 0.25, DARK_STEEL, down=True)
            for p, q in ((a, a2), (a2, b2)):
                rail = Wall(m, p, q)
                rail.proud(0, rail.length, z - 0.25, z + 1.1, 0.06, CORTEN)
                rail.m.panel(q, p, z, z + 1.1, CORTEN)
        else:
            front.proud(0, front.length, z, z + 0.3, 0.2, DARK_STEEL)
        low = street if k == 0 else z - storey
        if k < 5:  # the flight: a slanted strip of the same steel, from the left landing down to the right
            u0, u1, over = 0.8, front.length - 0.4, 1.0
            for out, face in ((1.5, 1), (0.1, -1)):
                p, q = front.at(u0, out), front.at(u1, out)
                corners = [(*p, z - 0.2), (*q, low - 0.2), (*q, low + over), (*p, z + over)]
                m.quad("matte", corners if face > 0 else corners[::-1], CORTEN)
            p, q, p2, q2 = front.at(u0, 1.5), front.at(u1, 1.5), front.at(u0, 0.1), front.at(u1, 0.1)
            m.quad("matte", [(*p2, z - 0.2), (*q2, low - 0.2), (*q, low - 0.2), (*p, z - 0.2)], DARK_STEEL)
    for u in (0.1, front.length / 2, front.length - 0.1):
        x, y = front.at(u, 0.2)
        m.beam((x, y, street - 1), (x, y, roof + 0.2), 0.25, DARK_STEEL)


@landmark("usps_oakland", refs=["https://localwiki.org/oakland/Oakland_Main_Post_Office"], near_m=700, show_m=5000)
def usps_oakland(m: Model) -> None:
    """The main post office on 7th Street: beige concrete, columns that curve out to carry a deep plain cornice,
    and long strip windows on the front. The top is the lidar's; the bay of 9.6 m is counted off the film."""
    ring, street, roof = m.site.outline, m.site.up(3.46), m.site.up(28.1)
    brow = roof - 3.3       # underside of the cornice
    out = 2.9               # how far the cornice stands out, ASSUMED from the photos
    buff, pink = (0.56, 0.50, 0.44), (0.48, 0.39, 0.335)
    m.skin(ring, -SINK_M, street, buff)
    for i, (p, q) in enumerate(sides(ring)):
        w = Wall(m, p, q)
        _usps_wall(w, street, brow, i in (8, 9, 10), buff, pink)
    wide = inset(ring, -out)
    m.skin(wide, brow, roof, buff)
    m.flat(wide, brow, mix(buff, (0, 0, 0), 0.35), holes=[ring], down=True)
    m.flat(wide, roof, GRAVEL)
    if not m.near:
        return
    m.skin(inset(ring, -out - 0.06), roof - 1.15, roof - 1.05, mix(buff, (0, 0, 0), 0.3))  # the joint in the cornice
    m.roof_plant(inset(ring, 8), roof, 14, 2.8)
    flag_pole(m, 95, 100.3, street, 23)


def _usps_wall(w: Wall, street, brow, strips: bool, buff, pink) -> None:
    m, bays = w.m, max(1, round(w.length / 9.6))
    bay, first, storey = w.length / bays, street + 4.3, 4.35
    dark, fins = (0.025, 0.027, 0.03), brow - 2.3
    w.patch(0, w.length, street, first, dark if strips else buff)
    w.patch(0, w.length, fins, brow, dark, out=-0.02)  # the shaded row of fins under the cornice
    if strips:
        look = Look(pink, (0.03, 0.035, 0.045), DARK_STEEL, depth=0.5, split=1.5, blinds=0.04)
        # the post office's front: three storeys of strip window, each over a sloping concrete sill
        w.draw(first, fins, storeys(first, storey, 3, 2.15, 3.75, [(bay * k + 0.8, bay * (k + 1) - 0.8) for k in range(bays)]), look)
    else:
        w.patch(0, w.length, first, fins, mix(buff, pink, 0.35))
    if w.length < 4:
        return
    for k in range(bays + 1):
        _usps_column(w, min(max(bay * k, 0.8), w.length - 0.8), street, brow, buff)
    for k in range(bays if m.near else 0):
        a, b = bay * k + 0.8, bay * (k + 1) - 0.8
        for j in range(1, 7):
            u = a + (b - a) * j / 7
            w.proud(u - 0.12, u + 0.12, fins, brow, 0.32, buff)
        w.proud(a, b, fins - 0.35, fins, 0.5, buff)
        for j in range(3 if strips else 2):
            z = first + j * storey + (2.1 if strips else 3.6)
            _ledge(w, a, b, z, 0.75 if strips else 0.25, buff)


def _ledge(w: Wall, a, b, z, out, rgb) -> None:
    """A concrete sill that slopes back down into the wall."""
    p, q, r, s = w.at(a), w.at(b), w.at(b, out), w.at(a, out)
    w.m.quad("matte", [(*s, z), (*r, z), (*q, z + 0.12), (*p, z + 0.12)], rgb)
    w.m.quad("matte", [(*p, z - 0.9), (*q, z - 0.9), (*r, z - 0.3), (*s, z - 0.3)], mix(rgb, (0, 0, 0), 0.15))
    w.m.quad("matte", [(*s, z - 0.3), (*r, z - 0.3), (*r, z), (*s, z)], rgb)


def _usps_column(w: Wall, u: float, street: float, brow: float, rgb) -> None:
    """A column that curves outward to meet the edge of the cornice."""
    shape = [(0.8, street - 1), (0.8, brow - 5.6), (1.0, brow - 3.8), (1.45, brow - 2.2), (2.1, brow - 0.9), (2.85, brow)]
    if not w.m.near:
        shape = [shape[0], shape[1], shape[-1]]
    for (o0, z0), (o1, z1) in zip(shape, shape[1:]):
        a, b, a1, b1 = w.at(u - 0.75, o0), w.at(u + 0.75, o0), w.at(u - 0.75, o1), w.at(u + 0.75, o1)
        c, d = w.at(u - 0.75), w.at(u + 0.75)
        w.m.quad("matte", [(*a, z0), (*b, z0), (*b1, z1), (*a1, z1)], rgb)
        w.m.quad("matte", [(*c, z0), (*a, z0), (*a1, z1), (*c, z1)], rgb)
        w.m.quad("matte", [(*b, z0), (*d, z0), (*d, z1), (*b1, z1)], rgb)


@landmark("black_panther", refs=["https://www.mwaarchitects.com/work-project/the-black-panther/"], near_m=500, show_m=3500)
def black_panther(m: Model) -> None:
    """The Black Panther, 2024: a gently waving front of ribbed silver metal with one bright blue strip, right beside
    the track. The plan inside the outline is measured off the architect's photo from above."""
    street = m.site.up(4.48)
    first, storey = street + 4.4, 3.1
    roof = first + 4 * storey
    corner, along = np.array([-36.8, -12.5]), np.array([0.9645, -0.2640])
    deep = np.array([-along[1], along[0]])

    def spot(u, v):
        return corner + along * u + deep * v

    # the front, from the west: in, out again at the blue strip, in, and out to the corner of Peralta Street
    wave = [(0, 0), (6, 0.35), (12, 0.95), (18, 1.35), (24.5, 1.05), (31, 0.35), (35.6, 0.2), (41, 0.75), (46.5, 1.4), (52, 1.6), (58.5, 1.0), (66.9, 0)]
    rear = [(66.9, 11), (66.5, 31.5), (46.6, 31.5), (46.6, 15), (43, 15), (43, 19.5), (29.8, 19.5), (29.8, 14), (26, 14), (24.3, 34), (5.5, 34), (5.5, 12), (0, 12)]
    ring = np.array([spot(*p) for p in wave + rear])
    silver = Look((0.62, 0.64, 0.66), (0.05, 0.075, 0.085), WHITE, rib=0.45)
    blue = Look((0.01, 0.12, 0.24), (0.04, 0.06, 0.07), WHITE, rib=0.45)
    pale = Look((0.60, 0.68, 0.74), (0.05, 0.075, 0.085), WHITE)
    stone = Look((0.36, 0.35, 0.33), (0.02, 0.022, 0.025), (0.02, 0.02, 0.02), depth=0.35, split=1.6)
    podium = np.array([spot(0.7, 3), spot(66.2, 3), *(inset(m.site.outline, 0.7)[[5, 6, 7, 8, 0]])])  # car park, garden on top
    m.block(podium, -SINK_M, first - 0.6, stone.wall, top_rgb=(0.27, 0.13, 0.08))
    top = roof + 0.9
    for i, (p, q) in enumerate(sides(ring)):
        w = Wall(m, p, q)
        if i < 11:
            _panther_front(w, i, street, first, storey, top, blue if i == 5 else silver, stone)
        elif i == 11:
            _panther_shades(w, storeys(first, storey, 4, 0.7, 2.6, [(2.2, 3.4), (7.0, 8.0)]), silver, first, top)
            w.draw(-SINK_M, first, [(street + 0.1, street + 3.4, [(2.0, 6.0)])], stone)
        elif i == 12:
            rows = storeys(first, storey, 4, 0.7, 2.6, [(0.3, 2.9), (5.0, 6.2), (7.6, 8.4), (10.6, 11.8), (13.2, 14.4), (17.2, 18.4)])
            _panther_shades(w, rows, pale, first, top)
            w.draw(-SINK_M, first, [(street + 0.1, street + 3.3, [(2.0, 6.0), (7.0, 11.0), (13.0, 15.5)])], stone)
        else:
            n = max(1, round(w.length / 5.0))
            w.draw(first - 0.6, top, storeys(first, storey, 4, 0.7, 2.6, groups(w.length, n, (1.5, 0.8)) if w.length > 4 else []), pale)
    m.flat(ring, roof, (0.62, 0.62, 0.6))
    rim(m, ring, roof, top, (0.56, 0.6, 0.63))
    _panther_roof(m, spot, roof)


def _panther_front(w: Wall, i: int, street, first, storey, top, look: Look, stone: Look) -> None:
    """One bay of the waving front. Its wide and narrow windows swap sides from floor to floor."""
    if i == 5:
        rows = storeys(first, storey, 4, 0.7, 2.6, lambda k: even(w.length, 3, 0.7, 0.35 if k % 2 else -0.25))
    elif i == 10:
        rows = storeys(first, storey, 4, 0.7, 2.6, lambda k: [(1.2, 2.1), (4.4, 7.4)] if k % 2 else [(0.8, 1.7), (3.7, 6.7)])
    else:
        rows = storeys(first, storey, 4, 0.7, 2.6, lambda k: groups(w.length, 1, (1.5, 0.75), 0.9, mirror=k % 2 == 1))
    w.draw(first, top, rows, look)
    glazed = [(0.5, w.length - 0.5)] if i in (1, 4, 5, 8, 10) else []
    w.draw(-SINK_M, first, [(street + 0.05, street + 3.5, glazed)], stone if glazed else look)
    if glazed and w.m.near:
        w.proud(0.1, w.length - 0.1, street + 2.75, street + 2.9, 1.3, (0.03, 0.03, 0.03))


def _panther_shades(w: Wall, rows, look: Look, first, top) -> None:
    """The east side's windows wear pierced metal hoods."""
    w.draw(first, top, rows, look)
    for low, high, gaps in rows if w.m.near else []:
        for a, b in gaps:
            w.proud(a - 0.15, b + 0.15, high, high + 0.08, 0.75, (0.42, 0.44, 0.46))
            w.proud(b + 0.05, b + 0.12, low, high, 0.6, (0.42, 0.44, 0.46))


def _panther_roof(m: Model, spot, roof: float) -> None:
    """Solar panels and stair heads, read off the photo from above (metres along the front, metres back)."""
    turn = math.degrees(math.atan2(-0.2640, 0.9645))
    for u0, u1, v0, v1, h in ((32.8, 36.6, 2.8, 14.2, 3.2), (0.4, 7.4, 8.5, 12, 2.6), (60, 66.3, 8.7, 11.7, 2.6)):
        mid = spot((u0 + u1) / 2, (v0 + v1) / 2)
        m.box((*mid, roof), (u1 - u0, v1 - v0, h), (0.64, 0.66, 0.67), turn_deg=turn, under=False)
    if not m.near:
        return
    panels = ((8, 21.9, 26.8, 32.7), (8, 12.6, 22.5, 26), (17.8, 22.4, 22.5, 26), (7.1, 23.3, 15.7, 21.4), (9.1, 18.4, 10.1, 14.7),
              (3.5, 10.3, 2.9, 7.3), (12.4, 19.1, 4.1, 7.3), (21.3, 28.2, 3.5, 8), (48.6, 65, 26.8, 30.4), (48.8, 65, 18.9, 24.6),
              (49.7, 61.2, 13.3, 17.9), (37.3, 41.7, 12.2, 17.9), (39, 55.2, 7.4, 10.9), (38.8, 45.5, 3.3, 6.6), (47.9, 54.7, 3.3, 6.8), (56.9, 63.9, 2.9, 7.3))
    for u0, u1, v0, v1 in panels:
        mid = spot((u0 + u1) / 2, (v0 + v1) / 2)
        m.box((*mid, roof + 0.35), (u1 - u0, v1 - v0, 0.12), (0.015, 0.018, 0.035), "glass", turn)


@landmark("fifth_street_lofts", refs=["https://www.rentable.co/oakland-ca/5th-street-lofts"], near_m=500, show_m=3000)
def fifth_street_lofts(m: Model) -> None:
    """A 1906 warehouse painted pale blue-green, with windows in threes (their arched tops are drawn square). Colours and the window rhythm are
    from the two ride films (the film at 40:05, the southbound Cab Cam at 2:49); the two far sides are ASSUMED alike."""
    ring, street, roof = m.site.outline, m.site.up(3.26), m.site.up(19.7)
    storey = (roof - street) / 4
    pale = Look((0.28, 0.36, 0.365), (0.07, 0.09, 0.10), (0.55, 0.55, 0.5), depth=0.22, split=9, blinds=0.3)
    deep = (0.04, 0.085, 0.12)
    top = roof + 1.1
    m.skin(ring, -SINK_M, street, pale.wall)
    for i, (p, q) in enumerate(sides(ring)):
        w = Wall(m, p, q)
        if w.length < 6:
            w.draw(street, top, [], pale)
            continue
        bays = 4
        gaps = groups(w.length, bays, (1.15, 1.15, 1.15), 0.5)
        if i == 4:  # the west side makes room for one dark upright band
            gaps = [(u + k, u + k + 1.15) for u in (1.5, 10.6, 16.5, 22.3) for k in (0, 1.65, 3.3)]
        w.draw(street, top, storeys(street, storey, 4, 1.15, 3.35, gaps), pale)
        if i == 4:
            w.proud(7.3, 9.1, street, top, 0.18, deep)
        if not m.near:
            continue
        for z, out, tall in ((roof - 0.3, 0.12, 0.3), (top - 0.25, 0.2, 0.25), (street + storey - 0.2, 0.15, 0.3)):
            w.proud(0, w.length, z, z + tall, out, mix(pale.wall, WHITE, 0.25))
        for k in range(4):  # one sill under each three
            for b in range(bays):
                z = street + k * storey + 1.0
                w.proud(gaps[3 * b][0] - 0.1, gaps[3 * b + 2][1] + 0.1, z, z + 0.14, 0.14, mix(pale.wall, WHITE, 0.3))
    m.flat(ring, roof, GRAVEL)
    rim(m, ring, roof, top, pale.wall)
    if m.near:
        m.roof_plant(ring, roof, 6, 2.2)


# ------------------------------------------------------------------ El Cerrito

@landmark("mayfair_del_norte", refs=["https://bridgehousing.com/properties/mayfair", "https://modular.org/2021/05/03/mayfair-modular-case-study"],
          near_m=600, show_m=3500)
def mayfair_del_norte(m: Model) -> None:
    """Mayfair Station beside El Cerrito del Norte: a white block, then a navy wall behind wooden slats whose top edge
    climbs along the track. Seen at 7:08 to 7:12 of the northbound Cab Cam."""
    ring, street = m.site.outline, m.site.up(17.45)
    first, storey = street + 4.4, 3.2
    roof = first + 5 * storey
    top = roof + 1.0
    white = Look((0.68, 0.70, 0.71), (0.10, 0.19, 0.19), WHITE, rib=1.2)
    navy = Look((0.025, 0.04, 0.075), (0.06, 0.08, 0.09), WHITE, rib=0.8)
    base = Look((0.40, 0.40, 0.39), DARK_GLASS, DARK_STEEL, depth=0.4)
    red = (0.27, 0.06, 0.035)
    m.skin(ring, -SINK_M, street, base.wall)
    for i, (p, q) in enumerate(sides(ring)):
        w = Wall(m, p, q)
        n = max(1, round(w.length / 6.2))
        w.draw(street, first, [(street + 0.4, street + 3.4, even(w.length, n, 3.6) if w.length > 7 else [])], base)
        if i == 3:
            _mayfair_track_side(w, street, first, storey, top, white, navy)
            continue
        rows = storeys(first, storey, 5, 0.75, 2.6, (lambda k, w=w, n=n, i=i: groups(w.length, n, (2.3, 0.9) if i < 4 else (2.0,), 0.9, k % 2 == 1)) if w.length > 7 else [])
        w.draw(first, top, rows, white)
        if i == 2:
            w.proud(6, 15, street + 2.2, first + 0.6, 1.2, red)
        if i == 1:  # the street side has a red bay halfway along (bridgehousing.com picture)
            w.proud(34, 39, first, top - 0.4, 0.15, red)
    m.flat(ring, roof, (0.34, 0.35, 0.36))
    rim(m, ring, roof, top, (0.55, 0.57, 0.58))
    m.box((10, 28, roof), (7, 5, 3.2), (0.66, 0.67, 0.67), turn_deg=-60, under=False)
    if m.near:
        m.box((24, -14, roof), (6, 5, 2.4), (0.5, 0.5, 0.5), turn_deg=-60, under=False)


def _mayfair_track_side(w: Wall, street, first, storey, top, white: Look, navy: Look) -> None:
    """White for the first 22.5 m (measured off the Cab Cam by perspective), navy behind slats for the rest."""
    split = 22.5
    w.draw(first, top, storeys(first, storey, 5, 0.75, 2.6, lambda k: [(1.2, 2.1), (3.3, 5.6), (8.2, 9.1), (10.3, 12.6), (15.4, 17.7), (19.2, 20.1)]
                               if k % 2 else [(1.4, 3.7), (4.9, 5.8), (9.0, 11.3), (12.6, 13.5), (15.0, 17.3), (18.6, 19.5)]), white, 0, split)
    gaps = [(split + 3.2 + 8.6 * k, split + 5.6 + 8.6 * k) for k in range(6)]
    w.draw(first, top, storeys(first, storey, 5, 0.75, 2.6, gaps), navy, split, w.length)
    wood, pale = (0.36, 0.24, 0.13), (0.55, 0.54, 0.50)
    step = 0.42 if w.m.near else 1.6
    edge0, edge1 = first + 2.4 * storey, top - 0.6  # where the slats' top edge starts and ends
    z = first + 0.3
    while z < edge1:
        start = split + max(0.0, (z - edge0) / (edge1 - edge0)) * (w.length - split)
        rgb = pale if z > first + 3.4 * storey else wood
        if w.m.near:
            w.proud(start, w.length - 0.3, z, z + 0.17, 0.62, rgb, back=0.5)
        else:
            w.patch(start, w.length, z, z + step * 0.42, rgb, out=0.5)
        z += step
    w.proud(w.length - 0.35, w.length, street, top, 1.0, WHITE)
    if w.m.near:
        for u in np.arange(split + 0.1, w.length - 1, 4.3):  # the posts that hold the slats
            high = min(edge1, edge0 + (u - split) / (w.length - split) * (edge1 - edge0))
            w.proud(u, u + 0.12, first, high, 0.5, DARK_STEEL)


# ------------------------------------------------------------------ the port

CRANES = ROOT / "data" / "red_line" / "ground" / "far_west_oakland.json"  # every crane's spot, from the map
CRANE_REFS = ["https://commons.wikimedia.org/wiki/Category:Container_cranes_at_the_Port_of_Oakland",
              "https://www.portofoakland.com/done-four-cranes-raised-soar-393-feet-port-oakland"]
CRANE_WHITE = (0.74, 0.75, 0.75)


def crane(m: Model, place, lift: float, boom_deg: float, boom: float) -> None:
    """One ship-to-shore crane. place turns (toward the water, along the wharf, up) into the model's own metres.
    Shape and proportions are read off photos of Oakland's ZPMC cranes against their 30.5 m rail gauge (100 ft,
    the usual one). lift is the height of the girder, boom its length over the water."""
    g, h, apex = 15.25, 9.0, lift + 29
    c, s = math.cos(math.radians(boom_deg)), math.sin(math.radians(boom_deg))
    tip, near = (g + boom * c, lift + 2 + boom * s), m.near

    def bar(a, b, w, deep=None, rgb=CRANE_WHITE):
        m.beam(place(*a), place(*b), w, rgb, "matte", deep)

    for y in (-h, h):
        bar((g, y, 0), (g, y, lift + 3), 1.5)
        bar((-g, y, 0), (-g, y, lift + 3), 1.5)
        bar((-g, y, 13), (g, y, 13), 1.3, 2.8)
        bar((g, y, lift), (-g, y, 14), 0.9)                     # the long diagonal
        bar((g, y, lift + 3), (g - 2, y * 0.25, apex), 1.0)     # A-frame
        bar((-g, y, lift + 3), (g - 2, y * 0.25, apex), 0.8)
    for y in (-3.2, 3.2):
        bar((-g - 24, y, lift + 1.5), (g, y, lift + 1.5), 1.3, 2.6)
        bar((g, y, lift + 2), (tip[0], y, tip[1]), 1.2, 2.2)
    for x in (-g, g):
        bar((x, -h, lift), (x, h, lift), 1.3, 2.2)
        bar((x, -h, 13), (x, h, 13), 1.2, 2.4)
    bar((-g - 17, 0, lift + 6.6), (-g - 3, 0, lift + 6.6), 8.0, 6.6, (0.68, 0.69, 0.69))  # machinery house
    if not near:
        return
    for x0, x1 in ((-g - 17, -1), (-g - 3, 1)):
        a, b, p, q = (place(x0, -4, lift + 3.3), place(x0, 4, lift + 3.3), place(x0, 4, lift + 9.9), place(x0, -4, lift + 9.9))
        m.quad("matte", [a, b, p, q] if x1 > 0 else [b, a, q, p], (0.62, 0.63, 0.63))
    for y in (-3.2, 3.2):
        for part in ((0.45, 0.92) if boom_deg < 20 else (0.5,)):  # stays: taut to the boom when it is down, folded when up
            bar((g - 2, y * 0.6, apex), (g + boom * c * part, y, lift + 3 + boom * s * part), 0.5, None, (0.6, 0.61, 0.62))
        bar((-g, y, lift + 15), (-g - 23, y, lift + 3), 0.45)
        bar((-g, y, lift + 3), (-g, y, lift + 15), 0.6)
        bar((-g, y, lift + 15), (g - 2, y * 0.3, lift + 20), 0.45)
    for k in range(1, 8):  # cross ties between the two booms
        t = k / 8
        x, z = g + boom * c * t, lift + 2 + boom * s * t
        bar((x, -3.2, z), (x, 3.2, z), 0.5)
    for k in range(5):
        bar((-g - 23 + 9 * k, -3.2, lift + 2.6), (-g - 23 + 9 * k, 3.2, lift + 2.6), 0.5)
    bar((g - 9, 0, lift - 3.6), (g - 5, 0, lift - 3.6), 2.6, 2.8, (0.3, 0.33, 0.35))  # the driver's cab
    bar((g - 2, 2.2, lift + 4), (g - 2, 2.2, apex), 1.3, None, (0.55, 0.56, 0.56))      # ladder cage up the A-frame
    bar((g - 3.5, 0, apex), (g - 0.5, 0, apex), 5.0, 1.6)                               # the sheaves at the top
    for x in (-g, g):
        bar((x, -h - 4, 1.2), (x, h + 4, 1.2), 1.4, 1.6, (0.3, 0.3, 0.3))               # the trucks it rolls on


WATER = ROOT / "data" / "red_line" / "ground" / "water.npz"  # the Bay, as the ground model draws it (pipeline/shoreline.py)
WATER_LEVEL = 1.61  # its surface in water.npz
WHARF_LAP_M = 45.0  # how far a wharf runs past the cranes at either end of its berth
WHARF_FACE, FENDER, CURB = (0.13, 0.13, 0.12), (0.02, 0.02, 0.02), (0.55, 0.54, 0.5)
BERTH_GAP_M = 450.0  # cranes on one terminal stand up to about this far apart along an unbroken wharf (the aerial)
LOW_DECK_M = 2.0  # a crane spot lower than this is no wharf (one spot sits at 0.6 m, at the water)
FENDER_EVERY_M, BOLLARD_EVERY_M = 16.0, 25.0  # ASSUMED from the photos: a rubber fender on the face, a bollard on the deck


def water_reach(rows) -> list:
    """For each crane, how far from its middle toward its boom the water begins, or None within 60 m."""
    g = np.load(WATER)
    v, t = g["verts"][:, :2], g["tris"]
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    lo, hi = np.minimum(np.minimum(a, b), c), np.maximum(np.maximum(a, b), c)

    def wet(q) -> bool:
        near = (lo <= q).all(1) & (hi >= q).all(1)
        for p0, p1, p2 in zip(a[near], b[near], c[near]):
            e0, e1, e2 = p2 - p0, p1 - p0, q - p0
            d00, d01, d11, d20, d21 = e0 @ e0, e0 @ e1, e1 @ e1, e2 @ e0, e2 @ e1
            den = d00 * d11 - d01 * d01
            u, w = ((d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den) if abs(den) > 1e-9 else (-1, -1)
            if u >= 0 and w >= 0 and u + w <= 1:
                return True
        return False

    out = []
    for row in rows:
        a_ = math.radians(row["heading"])
        toward, at = np.array([math.cos(a_), math.sin(a_)]), np.array([row["x"], row["y"]])
        out.append(next((s for s in range(10, 60) if wet(at + toward * s)), None))
    return out


def berths(rows) -> list[list[int]]:
    """Cranes on one straight wharf: about the same heading, in one line, none more than BERTH_GAP_M from the next."""
    out = []
    for k, row in enumerate(rows):
        a = math.radians(row["heading"])
        toward, along = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        for berth in out:
            first = rows[berth[0]]
            off = np.array([row["x"] - first["x"], row["y"] - first["y"]])
            gap = min(abs(np.array([row["x"] - rows[j]["x"], row["y"] - rows[j]["y"]]) @ along) for j in berth)
            if abs((row["heading"] - first["heading"] + 180) % 360 - 180) < 8 and abs(off @ toward) < 25 and gap < BERTH_GAP_M:
                berth.append(k)
                break
        else:
            out.append([k])
    return out


def wharf(m: Model, rows, reach) -> None:
    """The edge of a berth's wharf: the dark face down to the water with its fenders, the curb along the top and the
    bollards behind it. The ground model ends in a slope there; the photos show a sheer concrete face."""
    for berth in berths(rows):
        found = [reach[k] for k in berth if reach[k] is not None]
        if not found or np.median([rows[k]["z"] for k in berth]) < LOW_DECK_M:
            continue
        a = math.radians(rows[berth[0]]["heading"])
        toward, along = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        at = np.array([[rows[k]["x"], rows[k]["y"]] for k in berth]) - m.site.at[:2]
        deck = m.site.up(float(np.median([rows[k]["z"] for k in berth])))
        edge = float(np.median(at @ toward)) + min(max(float(np.median(found)) - 1.5, 17.0), 32.0)
        t0, t1 = float((at @ along).min()) - WHARF_LAP_M, float((at @ along).max()) + WHARF_LAP_M
        p, q = toward * edge + along * t0, toward * edge + along * t1
        m.panel(p, q, m.site.up(WATER_LEVEL) - 1.0, deck, WHARF_FACE)
        m.box((*(toward * (edge - 0.25) + along * (t0 + t1) / 2), deck + 0.15), (t1 - t0, 0.5, 0.3), CURB, turn_deg=math.degrees(a) + 90)
        if not m.near:
            continue
        for t in np.arange(t0 + 4, t1 - 2, FENDER_EVERY_M):
            f = toward * (edge + 0.35) + along * t
            m.box((*f, (m.site.up(WATER_LEVEL) + deck) / 2), (1.2, 0.7, deck - m.site.up(WATER_LEVEL) - 0.4), FENDER, turn_deg=math.degrees(a) + 90)
        for t in np.arange(t0 + 8, t1 - 4, BOLLARD_EVERY_M):
            b = toward * (edge - 1.2) + along * t
            m.box((*b, deck + 0.35), (0.55, 0.55, 0.7), (0.06, 0.06, 0.06), "metal")


def crane_group(m: Model, box, tall: bool = False) -> None:
    """The cranes whose spot lies in a box of the map. The eight at Middle Harbor were raised or bought tall: the
    Port says 393 ft (120 m) with the boom up. The others follow a photo: boom parked at 45 degrees, about 80 m."""
    x0, x1, y0, y1 = box
    rows = [c for c in json.loads(CRANES.read_text())["cranes"] if x0 < c["x"] < x1 and y0 < c["y"] < y1]
    assert rows, "no crane in this box"
    for k, row in enumerate(rows):
        a = math.radians(row["heading"])
        base = np.array([*(np.array([row["x"], row["y"]]) - m.site.at[:2]), m.site.up(row["z"])])
        toward, along = np.array([math.cos(a), math.sin(a), 0]), np.array([-math.sin(a), math.cos(a), 0])

        def place(x, y, z, base=base, toward=toward, along=along):
            return base + toward * x + along * y + np.array([0, 0, z])

        working = k % 4 == 2  # ASSUMED: one in four has its boom down over a ship
        crane(m, place, 50.0 if tall else 36.0, 0.0 if working else (75.0 if tall else 45.0), 66.0 if tall else 62.0)
    wharf(m, rows, water_reach(rows))


for _key, _box, _tall in (("cranes_outer", (8000, 9000, 7000, 9000), False), ("cranes_seventh", (9000, 9990, 7500, 9500), False),
                          ("cranes_north", (10000, 10900, 7500, 9500), False), ("cranes_middle", (9000, 10900, 6000, 7500), False),
                          ("cranes_tall", (10900, 12000, 6000, 7500), True), ("cranes_howard", (12000, 14000, 6000, 7500), False)):
    landmark(_key, refs=CRANE_REFS, near_m=1500, show_m=9000, hide=False, hide_meshes=("port_cranes",))(
        lambda m, box=_box, tall=_tall: crane_group(m, box, tall))


if __name__ == "__main__":
    main("east")
