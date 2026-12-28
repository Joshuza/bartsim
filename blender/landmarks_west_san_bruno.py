"""San Bruno and the airport's cargo sheds, built by landmarks_west.py: the Shops at Tanforan mall, the
Century theatre on its garage with BART's own garage beside it, and the cargo buildings along McDonnell Road at SFO.

Outlines and heights are from data/landmarks/sites_west.json and the lidar behind it. Each site has its own straight grid,
so the parts are given as metres along it (u to the east or so, v to the north or so). z = 0 is the site's lowest ground.

What stands at Tanforan: the city approved the rebuilding on 17 November 2026 (ceqanet.lci.ca.gov/2023120409/4) and
the mall has not been pulled down yet. The newest clear photos are the city's survey, taken in 2023, so the model shows
that year: JCPenney's sign is up (the store closed in 2025) and the old Sears is the Hyundai and Genesis dealer.

Imported by landmarks_west.py, which builds them (the command is in landmark_kit.py, step 3).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_kit import CONCRETE, DARK_GLASS, GRAVEL, GREEN_GLASS, STEEL, WHITE, Model, Style, inset, landmark, main, mix, simpler

SURVEY = "https://files.ceqanet.lci.ca.gov/293796-2/attachment/ed7nrD_2yDXoSvofkzif-GVfyGp2uWRb9WpewuN6vCQDfFeGpoJGL22zutmCjS5PcRNBucJlAL96i7fU0"
COMMONS = "https://commons.wikimedia.org/wiki/File:"
DEEP = -2.0  # plain walls start this far below the site's ground, which is not level
# Against the streets' asphalt round them in the aerial photo (USGS), as the roofs at El Cerrito Plaza are.
WHITE_ROOF, BART_DECK = (0.20, 0.197, 0.19), (0.125, 0.122, 0.118)


# ------------------------------------------------------------------ the site's grid and shapes on it

def grid(turn_deg: float, origin=(0.0, 0.0)):
    """A function from metres along a site's own grid to the model's x and y."""
    c, s = math.cos(math.radians(turn_deg)), math.sin(math.radians(turn_deg))
    return lambda u, v: np.array([origin[0] + u * c - v * s, origin[1] + u * s + v * c])


def span(g, u0: float, v0: float, u1: float, v1: float) -> np.ndarray:
    """A rectangle on the grid, from its low corner to its high one."""
    return np.array([g(u0, v0), g(u1, v0), g(u1, v1), g(u0, v1)])


def face(m: Model, g, corners, rgb, mat: str = "matte") -> None:
    """One flat face from (u, v, z) corners, anticlockwise as seen from outside."""
    m.quad(mat, [(*g(u, v), z) for u, v, z in corners], rgb)


def sides(m: Model, ring, z0: float, z1: float, rgb, skip=()) -> None:
    """Plain walls round an outline, but not where another building stands against it."""
    for i in range(len(ring)):
        if i not in skip:
            m.panel(ring[i], ring[(i + 1) % len(ring)], z0, z1, rgb)


def striped(m: Model, ring, z0: float, rows) -> None:
    """Walls built up of level stripes: rows is [(height, colour), ...] from the bottom."""
    for height, rgb in rows:
        m.skin(ring, z0, z0 + height, rgb)
        z0 += height


def lamps(m: Model, g, spots, z: float, height: float = 9.0) -> None:
    """Lamp posts on a car park's top deck."""
    for u, v in spots if m.near else ():
        m.beam((*g(u, v), z), (*g(u, v), z + height), 0.18, STEEL)
        m.box((*g(u, v), z + height), (2.2, 0.5, 0.25), (0.1, 0.1, 0.1))


def rooftops(m: Model, g, area, z: float, count: int, turn_deg: float = 25.0) -> None:
    """Air conditioners scattered over a wide flat roof, about the size of a van each."""
    u0, v0, u1, v1 = area
    for _ in range(count if m.near else 0):
        u, v, shade = m.rng.uniform(u0, u1), m.rng.uniform(v0, v1), m.rng.uniform(0.28, 0.48)
        m.box((*g(u, v), z), (m.rng.uniform(2, 5), m.rng.uniform(1.8, 3), m.rng.uniform(1.2, 2.2)), (shade, shade, shade), turn_deg=turn_deg, under=False)


# ------------------------------------------------------------------ Tanforan

TAN, PINK, TAUPE = (0.45, 0.38, 0.30), (0.50, 0.38, 0.31), (0.30, 0.27, 0.24)
TARGET_RED, PENNEY_RED = (0.48, 0.015, 0.025), (0.30, 0.02, 0.03)
# Target's lift tower is a sun-faded rose red, far paler than the store's red. Measured in the survey's 2023 photo of
# Target's south side (SURVEY, Figure 8, page 2-3 of the Historic Resource Evaluation, Appendix 3.3-1, January 2025;
# photo ICF 2023) against the white pier in the same sun, taken as target()'s white, 0.55: about (0.52, 0.20, 0.25).
# ASSUMED from one corner in one photo: that picture shows only the tower's top corner over the store's east end. In July 2018
# (Commons, San_Bruno_station_from_across_the_street,_July_2018.JPG) the tower was cream with the bullseye; the store was refaced
# by 2023, so a repaint fits. A newer street-level view of the tower's face can overturn this.
TOWER_RED = (0.50, 0.19, 0.23)
SEARS = ((1387.32, -11052.96), (1420.41, -11123.88), (1427.35, -11120.75), (1515.2, -11078.16), (1482.53, -11008.29))


def prow(m: Model, g, left, right, tip, back, ground: float, low: float, high: float) -> None:
    """One of the mall's two glass entrances: a pointed bow whose roof climbs to the tip. left and right are the glass
    lines from the mall's wall to the tip, as seen from inside; back is where the roof's ridge meets the flat roof."""
    start, tip = (np.add(left[0], right[0])) / 2, np.asarray(tip, float)
    axis = tip - start
    share = lambda p: float(np.clip((np.subtract(p, start)) @ axis / (axis @ axis), 0, 1))
    lead, frame = (0.36, 0.34, 0.35), (0.55, 0.57, 0.57)
    for line, turn in ((left, 1), (right, -1)):
        line = [np.asarray(p, float) for p in (*line, tip)]
        out = [p + 1.3 * (p - start - axis * share(p)) / max(np.linalg.norm(p - start - axis * share(p)), 1e-6) for p in line[:-1]]
        out.append(tip + axis / np.linalg.norm(axis) * 2.0)
        for p, q, a, b in zip(line, line[1:], out, out[1:]):
            zp, zq = (low + (high - low) * share(x) for x in (p, q))
            glaze(m, g, (p, q) if turn < 0 else (q, p), ground, (zp, zq) if turn < 0 else (zq, zp), frame)
            rp, rq = start + axis * share(p), start + axis * share(q) if q is not tip else out[-1]
            up = 1.1  # the roof's thick grey edge
            for corners in ([(*a, zp), (*b, zq), (*b, zq + up), (*a, zp + up)],
                            [(*a, zp + up), (*b, zq + up), (*rq, high + up), (*rp, high + up)],
                            [(*p, zp), (*q, zq), (*b, zq), (*a, zp)]):
                corners = [c for k, c in enumerate(corners) if not np.allclose(c, corners[k - 1])]
                face(m, g, corners if turn < 0 else corners[::-1], lead)
    a, b, peak = (*left[0], low + 1.1), (*right[0], low + 1.1), (*start, high + 1.1)
    end = (*back, low + 0.1)
    face(m, g, [a, peak, end], lead)
    face(m, g, [peak, b, end], lead)


def glaze(m: Model, g, ends, z0: float, tops, frame) -> None:
    """One flat length of an entrance's glass, with level bars, under a sloping top edge."""
    (p, q), (zp, zq) = ends, tops
    rows = math.ceil((max(zp, zq) - z0) / 1.9) if m.near else 1
    for k in range(rows):
        lo, hi = z0 + 1.9 * k, z0 + 1.9 * (k + 1) if m.near else max(zp, zq)
        if max(zp, zq) < lo + 0.05:
            continue
        a = p + (q - p) * max((lo - zp) / (zq - zp), 0) if zp < lo else p  # where the sloping top cuts this row short
        b = q + (p - q) * max((lo - zq) / (zp - zq), 0) if zq < lo else q
        corners = [(*a, lo), (*b, lo)] + ([(*b, min(hi, zq))] if zq > lo + 0.01 else []) + ([(*a, min(hi, zp))] if zp > lo + 0.01 else [])
        face(m, g, corners, mix(GREEN_GLASS, (0.05, 0.10, 0.10), m.rng.random()), "glass")
        if m.near:
            m.panel(g(*a), g(*b), lo - 0.07, lo + 0.07, frame, "metal", out=0.08)
    if m.near:
        m.panel(g(*p), g(*(p + (q - p) / np.linalg.norm(q - p) * 0.14)), z0, zp, frame, "metal", out=0.08)


def mall(m: Model, g) -> None:
    """The two storeys between the big stores, with the bookshop's brick tower and the red brewhouse at the west door."""
    ring = [g(*p) for p in ((24, 71.7), (55.3, 71.7), (55.3, 92.1), (52.5, 96.5), (39.4, 116.5), (32.6, 120.9), (-9.8, 121), (-9.8, 113.2), (-113.9, 111.6),
                            (-113.4, 75.8), (-144.6, 75.8), (-145, 32.1), (-158.5, 31.7), (-158.5, -8.9), (-158.8, -20), (-132.3, -20.5), (-111.8, -25), (24, -25))]
    sides(m, ring, DEEP, 15.2, TAN, skip=(0, 3, 7, 16, 17))
    m.flat(ring, 15.2, WHITE_ROOF)
    for a, b in ((9, 10), (10, 11)):  # the split level shops by the dealer: a pink lower wall
        m.panel(ring[a], ring[b], DEEP, 9.6, PINK, out=0.08)
    sides(m, span(g, -171.5, 23.5, -163.5, 31.7), DEEP, 18.2, (0.20, 0.09, 0.065))  # Barnes & Noble's tower
    m.block(inset(span(g, -171.5, 23.5, -163.5, 31.7), -0.9), 18.2, 19.4, (0.50, 0.46, 0.40), under=True)
    m.block(span(g, -163.4, 8.2, -158.6, 31.7), DEEP, 15.0, (0.25, 0.155, 0.085), top_rgb=WHITE_ROOF)
    brew = span(g, -164.2, -27.2, -132.4, -9.2)
    m.block(brew, DEEP, 16.6, (0.27, 0.06, 0.05), top_rgb=WHITE_ROOF)
    m.block(inset(brew, -0.5), 16.6, 17.5, (0.05, 0.045, 0.045), under=True)
    for v, rgb in ((95, GREEN_GLASS), (48, GREEN_GLASS), (11, GREEN_GLASS)):  # the skylights over the middle of the mall
        m.block(span(g, -52, v - 7, -43, v + 7), 15.2, 17.6, rgb, "glass")
    if not m.near:
        return
    for u, v in ((-164.2, -27.2), (-164.2, -9.2), (-132.4, -27.2)):
        m.box((*g(u, v), DEEP), (2.4, 2.4, 18.5), (0.33, 0.22, 0.18), turn_deg=25)
    shop = Style("curtain", glass=(0.08, 0.07, 0.05), frame=(0.08, 0.07, 0.06), bay=2.6, storey=3.6, fin=0.1, lamps=0.3)
    m.wall(g(-163.5, 23.2), g(-163.5, 8.4), 8.3, 12.0, shop)
    m.sign("BARNES & NOBLE", (*g(-163.7, 15.8), 13.2), 205, 1.3, WHITE)
    m.sign("PETCO", (*g(-145.4, 60), 8.6), 205, 1.2, (0.4, 0.03, 0.03))
    rooftops(m, g, (-105, -18, 18, 65), 15.2, 34)


def target(m: Model, g) -> None:
    """Target, 20 m up: grey ribbed panels under a white band, red at the level of the garage roof, and a red lift tower."""
    ring = span(g, 24.0, -24.1, 83.5, 71.6)
    rib, white = (0.20, 0.18, 0.18), (0.55, 0.54, 0.51)
    m.skin(ring, DEEP, 20.4, white)
    m.flat(ring, 20.4, WHITE_ROOF)
    for a, b, parts in ((0, 1, ((0.02, 0.62), (0.76, 0.99))), (1, 2, ((0.02, 0.28), (0.66, 0.98)))):
        p, q = ring[a], ring[b]
        for s, t in parts:
            m.panel(p + (q - p) * s, p + (q - p) * t, 11.8, 18.8, rib, out=0.12)
            for k in range(14 if m.near else 0):  # the ribs
                m.panel(p + (q - p) * s, p + (q - p) * t, 11.9 + 0.5 * k, 12.05 + 0.5 * k, mix(rib, (0, 0, 0), 0.45), out=0.16)
        m.panel(p + (q - p) * 0.3, p + (q - p) * 0.97, 9.1, 11.5, TARGET_RED, out=0.12)
    m.block(span(g, 78.5, 10, 84.5, 38), DEEP, 27.0, TOWER_RED, top_rgb=WHITE_ROOF)
    m.block(span(g, 25.5, 14, 38, 33), 20.4, 28.0, (0.47, 0.46, 0.44), top_rgb=GRAVEL)
    m.block(span(g, 83.6, -22, 88.5, -6), 12.2, 13.2, TARGET_RED, under=True)  # the awning over the upper door
    if not m.near:
        return
    for (u, v, z), facing in (((65, -24.4, 16.4), 295), ((83.8, -14, 15.0), 25)):
        n = np.array([math.cos(math.radians(facing)), math.sin(math.radians(facing))])
        m.sign("target", (*(g(u, v) + n * 0.1), z + 0.2), facing, 1.1, TARGET_RED)  # the name alone, without the store's ring logo
    rooftops(m, g, (42, -18, 74, 66), 20.4, 12)


def penney(m: Model, g) -> None:
    """JCPenney: cream ribbed concrete standing out over a recessed lower wall, with a tall white front to the west."""
    cream, shade = (0.50, 0.47, 0.41), (0.36, 0.33, 0.28)
    ring = span(g, -117.7, -95.6, 21.5, -25.2)
    m.skin(inset(ring, 1.4), DEEP, 10.4, shade)
    m.skin(inset(ring, 1.4), 10.4, 11.4, cream, top=ring)
    m.skin(ring, 11.4, 16.0, cream)
    m.flat(ring, 16.0, (0.42, 0.40, 0.36))
    tall = span(g, -118.6, -86, -98, -30.7)
    m.skin(inset(tall, 1.4), DEEP, 13.0, shade)
    m.skin(inset(tall, 1.4), 13.0, 14.0, cream, top=tall)
    m.skin(tall, 14.0, 20.2, cream)
    m.flat(tall, 20.2, (0.42, 0.40, 0.36))
    front = span(g, -120.4, -69, -113, -48)
    m.block(front, DEEP, 22.4, WHITE, top_rgb=(0.42, 0.40, 0.36))
    m.block(span(g, -122.8, -71, -118.7, -46), 11.4, 12.2, PENNEY_RED, under=True)
    if not m.near:
        return
    m.panel(g(-120.4, -51), g(-120.4, -66), 8.2, 11.3, (0.03, 0.03, 0.035), "glass", out=0.1)
    m.sign("JCPenney", (*g(-120.6, -58.5), 18.6), 205, 2.1, PENNEY_RED, thick=0.4)
    for p, q, z0, z1 in ((ring[0], ring[1], 11.4, 16.0), (ring[1], ring[2], 11.4, 16.0), (tall[3], tall[0], 14.0, 20.2)):
        n = round(np.linalg.norm(q - p) / 3.0)
        for k in range(1, n):  # the joints between the concrete panels
            c, d = p + (q - p) * k / n, (q - p) / np.linalg.norm(q - p) * 0.09
            m.panel(c - d, c + d, z0, z1, shade, out=0.06)
    rooftops(m, g, (-90, -90, 16, -32), 16.0, 14)


def dealer(m: Model, g) -> None:
    """The Sears of 1970, now a Hyundai and Genesis dealer: rough concrete over a set back ground floor, painted slate
    blue at the north end and charcoal along the west, with a bare pylon."""
    ring = np.array(SEARS) - m.site.at
    slate, charcoal, rough = (0.24, 0.28, 0.33), (0.055, 0.055, 0.06), (0.40, 0.35, 0.27)
    m.skin(inset(ring, 1.5), DEEP, 9.6, (0.30, 0.31, 0.32))
    m.flat(ring, 9.6, rough, down=True)
    sides(m, ring, 9.6, 16.6, rough, skip=(0, 2, 4))
    m.flat(ring, 15.6, WHITE_ROOF)
    a, b = ring[4], ring[0]  # the north side, slate blue at its west end
    for s, t, rgb in ((0, 0.55, (0.36, 0.36, 0.36)), (0.55, 1, slate)):
        m.panel(a + (b - a) * s, a + (b - a) * t, 9.6, 16.6, rgb)
    a, b = ring[0], ring[1]  # the west side
    for s, t, rgb in ((0, 0.3, slate), (0.3, 0.7, charcoal), (0.7, 1, rough)):
        m.panel(a + (b - a) * s, a + (b - a) * t, 9.6, 16.6, rgb)
    m.block(span(g, -124.0, 131, -121.2, 135), DEEP, 19.0, rough)
    if not m.near:
        return
    m.panel(*(ring[4] + (ring[0] - ring[4]) * s for s in (0.02, 0.98)), 9.0, 9.7, (0.03, 0.035, 0.05), out=0.3)
    m.sign("GENESIS OF SAN BRUNO", (*g(-105, 190.4), 13.4), 115, 1.1, WHITE)
    m.sign("HYUNDAI", (*g(-121.9, 162), 13.2), 205, 1.5, WHITE)
    m.sign("San Bruno", (*g(-121.9, 147), 13.2), 205, 1.5, WHITE)
    doors = Style("curtain", glass=DARK_GLASS, frame=charcoal, bay=3.0, storey=4.2, fin=0.1)
    m.wall(g(-120.2, 170), g(-120.2, 140), 5.0, 9.2, doors)
    rooftops(m, g, (-110, 120, -24, 180), 15.6, 14)


def parking(m: Model, g) -> None:
    """The mall's white garage beside Target: two open storeys and cars on the roof, 9 m up."""
    ring = simpler(next(p["outline"] for p in m.site.parts if p["osm"] == "w32289091"), 3.0)
    white = (0.50, 0.49, 0.46)
    m.walls(ring, 0, 9.0, Style("deck", wall=white, bay=9.0, storey=4.5))
    m.parapet(ring, 9.0, 1.0, white, 0.3)
    m.flat(inset(ring, 0.3) if m.near else ring, 9.05, (0.13, 0.13, 0.13))
    lamps(m, g, [(u, v) for u in (60, 110) for v in (-110, -75)] + [(112, v) for v in (-35, 5, 45, 75)], 9.0)


def footbridge(m: Model, g) -> None:
    """The glazed bridge that climbs from the mall to the cinema on top of the other garage."""
    (u0, u1), (v0, v1), (z0, z1) = (32.3, 38.0), (119.5, 139.6), (6.4, 12.6)
    pale = (0.48, 0.49, 0.49)
    for lo, hi, rgb, mat in ((0, 0.8, pale, "matte"), (0.8, 3.6, GREEN_GLASS, "glass"), (3.6, 4.4, pale, "matte")):
        face(m, g, [(u1, v0, z0 + lo), (u1, v1, z1 + lo), (u1, v1, z1 + hi), (u1, v0, z0 + hi)], rgb, mat)
        face(m, g, [(u0, v1, z1 + lo), (u0, v0, z0 + lo), (u0, v0, z0 + hi), (u0, v1, z1 + hi)], rgb, mat)
    face(m, g, [(u0, v0, z0 + 4.4), (u1, v0, z0 + 4.4), (u1, v1, z1 + 4.4), (u0, v1, z1 + 4.4)], pale)
    face(m, g, [(u0, v1, z1), (u1, v1, z1), (u1, v0, z0), (u0, v0, z0)], mix(pale, (0, 0, 0), 0.4))
    for k in range(1, 8 if m.near else 0):
        v, z = v0 + (v1 - v0) * k / 8, z0 + (z1 - z0) * k / 8
        for u in (u0 - 0.06, u1 + 0.06):
            m.beam((*g(u, v), z), (*g(u, v), z + 4.2), 0.14, STEEL)


@landmark("tanforan", refs=[SURVEY, COMMONS + "Shops_at_Tanforan_main_entrance.JPG", COMMONS + "JCPenney,_Shops_at_Tanforan_exterior.JPG",
                            "https://ceqanet.lci.ca.gov/2023120409/4"], near_m=700, show_m=3500, hide_more=[[list(p) for p in SEARS]])
def tanforan(m):
    """The Shops at Tanforan as the city's survey photographed it in 2023. The old Sears is way 76837250 on
    OpenStreetMap, north west of the mall; its outline is written above. Way 32289091 is the mall's garage.
    ASSUMED: the mall's side walls where no photo looks, and the height of the footbridge's floor."""
    g = grid(25.0)
    mall(m, g)
    target(m, g)
    penney(m, g)
    dealer(m, g)
    parking(m, g)
    footbridge(m, g)
    prow(m, g, [(39.4, 116.5), (47.1, 119.1), (53.4, 120.3), (60.6, 120.9)], [(52.5, 96.5), (57.6, 102.2), (61.5, 107.4), (65.1, 113.2)], (68.4, 120.3), (14, 80), 1.5, 14.2, 19.6)
    prow(m, g, [(-158.5, -8.9), (-163.3, -7.3), (-169.3, -4.8)], [(-158.5, 5.6), (-164.4, 3.7), (-169.7, 1.1)], (-174.3, -1.7), (-146, -1.7), 8.1, 13.8, 18.6)


# ------------------------------------------------------------------ the theatre and BART's garage

def cinema(m: Model, g) -> None:
    """The cinema box: tan brick with pale stripes and a slanted mesh rim, on the garage's roof."""
    brick, pale = (0.36, 0.25, 0.16), (0.52, 0.48, 0.42)
    box = np.array([g(*p) for p in ((-79, -62), (-70, -75.5), (-18, -75.5), (-18, -62), (-1.8, -62), (-1.8, 3.2), (-79, 3.2))])
    rows = [(2.0, brick)] + [(0.7, pale), (1.1, brick)] * 5
    if m.near:
        striped(m, box, 14.0, rows)
    else:
        striped(m, box, 14.0, [(3.8, mix(brick, pale, 0.25)), (3.6, mix(brick, pale, 0.5)), (3.6, mix(brick, pale, 0.4))])
    m.skin(box, 25.0, 26.0, (0.30, 0.30, 0.30), "metal", top=inset(box, -1.0))
    m.flat(box, 25.0, WHITE_ROOF)
    if not m.near:
        return
    rooftops(m, g, (-72, -58, -8, -4), 25.0, 20)
    red = (0.50, 0.04, 0.06)
    m.sign("CENTURY THEATRES", (*g(-45, 3.5), 20.0), 115, 2.4, red, thick=0.4)
    for u, v, facing in ((-79.3, -14, 205), (-1.5, -52, 25), (-40, -75.8, 295)):
        m.sign("CENTURY", (*g(u, v), 21.2), facing, 2.2, red, thick=0.4)
        m.sign("THEATRES", (*g(u, v), 18.6), facing, 1.3, red, thick=0.3)


def stairs(m: Model, g, u0: float, u1: float, v0: float, v1: float, z0: float, z1: float, flights: int) -> None:
    """An open steel stair that zigzags up between two ends, with its rails."""
    step, u = (z1 - z0) / flights, (u0, u1)
    for k in range(flights):
        a, b = (*g(u[k % 2], v0 if k % 2 else v1), z0 + step * k), (*g(u[(k + 1) % 2], v0 if k % 2 else v1), z0 + step * (k + 1))
        m.beam(a, b, abs(v1 - v0) / 2, (0.33, 0.33, 0.32), "matte", h=0.35)
        m.beam(np.add(a, (0, 0, 1.1)), np.add(b, (0, 0, 1.1)), 0.1, STEEL)
        m.box((*g(u[(k + 1) % 2], (v0 + v1) / 2), z0 + step * (k + 1) - 0.15), (1.6, abs(v1 - v0) + 1.2, 0.3), CONCRETE, turn_deg=25)


def cinema_garage(m: Model, g) -> None:
    """Three open concrete storeys under the cinema, a tall one at the ground, with stairs at two corners."""
    grey = (0.34, 0.33, 0.31)
    ring = np.array([g(*p) for p in ((-85.3, -76), (-72.6, -85.4), (2.7, -83.0), (2.7, 7.6), (-85.3, 7.6))])
    m.walls(ring, -1.2, 4.8, Style("deck", wall=grey, bay=9.0, storey=6.0))  # its low wall is under the ground, so the floor is open
    m.walls(ring, 4.8, 14.0, Style("deck", wall=grey, bay=9.0, storey=4.6))
    m.parapet(ring, 14.0, 1.1, grey, 0.3)
    m.flat(inset(ring, 0.3) if m.near else ring, 14.05 if m.near else 14.0, (0.30, 0.30, 0.29))
    m.block(span(g, -1.5, -87.2, 4.6, -81), DEEP, 18.0, grey)  # the lift tower at the corner nearest the station
    m.block(span(g, -88.5, -32, -85.5, -16), DEEP, 15.4, (0.45, 0.45, 0.44))  # the blank concrete panel to the west
    lobby = span(g, -59, -92, -47.5, -82)  # where the footbridge arrives
    if m.near:
        m.walls(lobby, 12.0, 22.6, Style("curtain", glass=GREEN_GLASS, frame=(0.5, 0.5, 0.48), bay=1.9, storey=2.1, fin=0.1))
        m.skin(lobby, DEEP, 12.0, grey)
        stairs(m, g, -44, -33, -88.5, -85.6, 1.0, 14.0, 6)
        stairs(m, g, -80, -70, 8.2, 11.2, 1.5, 14.0, 4)
    else:
        m.skin(lobby, DEEP, 22.6, (0.22, 0.27, 0.27))
    m.block(inset(lobby, -1.6), 22.6, 23.3, (0.40, 0.40, 0.39), under=True)


def bart_garage(m: Model, g) -> None:
    """BART's garage by San Bruno station: five concrete decks, round at both ends where the ramps turn, the lower
    tongue to the north, and the lift tower by the station."""
    ring = simpler(next(p["outline"] for p in m.site.parts if p["osm"] == "w76840138"), 0.5 if m.near else 2.5)
    pale, top = (0.43, 0.42, 0.39), 17.6
    m.walls(ring, 0, top, Style("deck", wall=pale, bay=8.4, storey=top / 5))
    m.parapet(ring, top, 1.0, pale, 0.3)
    m.flat(inset(ring, 0.3) if m.near else ring, top + 0.05, BART_DECK)
    m.block(span(g, 30.5, -49, 41.2, -37), DEEP, 26.0, pale, top_rgb=GRAVEL)
    m.block(span(g, 46, 70, 54, 79), top, 21.6, pale, top_rgb=GRAVEL)
    lamps(m, g, [(40, v) for v in (-12, 22, 56, 90)], top, 4.5)


@landmark("tanforan_theatre", refs=[SURVEY, "https://www.ckcps.com/projects/168423", "https://cinematreasures.org/theaters/46489/photos",
                                    COMMONS + "San_Bruno_station_from_garage,_June_2018.JPG"], near_m=700, show_m=3500)
def tanforan_theatre(m):
    """The Century at Tanforan (2008), a striped brick cinema on three storeys of parking, and BART's five deck garage
    east of it. ASSUMED: the cinema's south wall sign, and the garage's deck heights, which divide the lidar's top evenly."""
    g = grid(25.0)
    cinema_garage(m, g)
    cinema(m, g)
    bart_garage(m, g)


# ------------------------------------------------------------------ SFO's cargo sheds

CARGO_BLUE, DOCK_DARK, SHED_ROOF = (0.15, 0.23, 0.29), (0.10, 0.12, 0.15), (0.27, 0.262, 0.252)
DOCKS = Style("punched", wall=DOCK_DARK, glass=(0.12, 0.13, 0.14), bay=4.3, storey=5.4, win_w=0.68, win_h=0.58, sill=0.24, depth=0.3, blinds=0.8, lamps=0.0)


def gable(m: Model, g, u0, u1, v0, v1, eaves: float, ridge: float, wall, roof=SHED_ROOF, over: float = 0.0) -> None:
    """A low pitched roof with its ridge along v, and the two triangles of wall under its ends."""
    mid, drop = (u0 + u1) / 2, (ridge - eaves) / (u1 - u0) * 2 * over
    a, b, c, d, low = u0 - over, u1 + over, v0 - over, v1 + over, eaves - drop + 0.25 * (over > 0)
    ridge += 0.25 * (over > 0)
    face(m, g, [(a, d, low), (a, c, low), (mid, c, ridge), (mid, d, ridge)], roof)
    face(m, g, [(b, c, low), (b, d, low), (mid, d, ridge), (mid, c, ridge)], roof)
    face(m, g, [(u0, v0, eaves), (u1, v0, eaves), (mid, v0, ridge - 0.25 * (over > 0))], wall)
    face(m, g, [(u1, v1, eaves), (u0, v1, eaves), (mid, v1, ridge - 0.25 * (over > 0))], wall)


def trailers(m: Model, g, spots, rear: float, away: int, z: float = 0.0) -> None:
    """Lorry trailers backed up to a row of docks: spots are places along u, away is the way their noses point."""
    paints = ((0.50, 0.50, 0.50), (0.46, 0.46, 0.45), (0.48, 0.49, 0.50), (0.41, 0.42, 0.44), (0.48, 0.48, 0.46), (0.42, 0.24, 0.06))
    for u in spots if m.near else ():
        long = m.rng.choice((8.0, 13.7, 13.7, 16.0))
        v0, v1 = sorted((rear, rear + away * long))
        m.block(span(g, u - 1.25, v0, u + 1.25, v1), z + 1.15, z + 4.0, m.rng.choice(paints), under=True)
        m.block(span(g, u - 1.0, v0 + 1, u + 1.0, v1 - 1), z, z + 1.15, (0.03, 0.03, 0.03))


def docks(m: Model, p, q, top: float) -> None:
    """A row of truck docks, on a footing that reaches into the ground where the ground falls away."""
    m.panel(p, q, DEEP, 0, DOCK_DARK)
    m.wall(p, q, 0, top, DOCKS)


def united(m: Model, g) -> None:
    """United Cargo, 585 McDonnell Road: a low grey roof over a dark row of truck docks to the south, with blue
    walls at the ends and a higher blue strip behind it and to the west."""
    blue = CARGO_BLUE
    for v0, z0, v1, z1 in ((-3.2, 6.2, 38, 7.8), (38, 7.8, 80, 6.3)):
        face(m, g, [(23.7, v0, z0), (118, v0, z0), (118, v1, z1), (23.7, v1, z1)], SHED_ROOF)
        face(m, g, [(118, v0, DEEP), (118, v1, DEEP), (118, v1, z1), (118, v0, z0)], blue)
    docks(m, g(23.7, 0.8), g(117.9, 0.8), 5.4)
    face(m, g, [(23.7, -3.2, 5.4), (118, -3.2, 5.4), (118, -3.2, 6.2), (23.7, -3.2, 6.2)], (0.07, 0.08, 0.10))
    face(m, g, [(23.7, 0.8, 5.4), (118, 0.8, 5.4), (118, -3.2, 5.4), (23.7, -3.2, 5.4)], (0.05, 0.05, 0.06))
    hangar = Style("punched", wall=blue, glass=(0.2, 0.21, 0.22), bay=9.4, storey=8.6, win_w=0.74, win_h=0.62, sill=0.01, depth=0.3, blinds=0.8, lamps=0)
    m.wall(g(117.8, 112.7), g(23.7, 112.7), 0, 8.6, hangar)  # the airside
    face(m, g, [(23.7, 80, 6.0), (118, 80, 6.0), (118, 80, 9.8), (23.7, 80, 9.8)], blue)
    face(m, g, [(118, 80, DEEP), (118, 112.7, DEEP), (118, 112.7, 8.6), (118, 80, 9.8)], blue)
    face(m, g, [(23.7, 80, 9.8), (118, 80, 9.8), (118, 112.7, 8.6), (23.7, 112.7, 8.6)], SHED_ROOF)
    for v0, v1 in ((0, 70), (83, 136.4)):
        ring = span(g, 0, v0, 25.5, v1)
        m.skin(ring, DEEP, 11.0, blue)
        m.flat(ring, 10.6, SHED_ROOF)
        if m.near:  # offices upstairs on the road side
            m.wall(g(-0.15, v1 - 2), g(-0.15, v0 + 2), 5.4, 9.6, Style("bands", wall=blue, glass=DARK_GLASS, bay=3.4, storey=4.2, win_h=0.36, sill=0.34, depth=0.1, fin=0.1))
    m.block(span(g, 0.6, 70, 25.5, 83), DEEP, 4.6, (0.30, 0.31, 0.32), top_rgb=SHED_ROOF)
    if not m.near:
        return
    for k in range(13):
        m.block(span(g, 28 + 7 * k, 72.6, 31.6 + 7 * k, 74.4), 6.3, 7.1, (0.62, 0.63, 0.63))  # the row of roof lights
    for u in (36, 58, 79, 101):
        m.box((*g(u, 30), 7.3), (2.2, 2.2, 1.6), (0.36, 0.36, 0.35), turn_deg=17.26)
        m.beam((*g(u + 8, -3.0), 6.2), (*g(u + 8, -3.0), 8.6), 0.12, STEEL)
    trailers(m, g, [25.85 + 4.28 * k for k in (1, 2, 4, 5, 7, 8, 10, 13, 15, 16, 18, 19, 20)], -0.4, -1)  # the last three are in the lidar


def long_shed(m: Model, g) -> None:
    """The narrow shed between the other two, with docks along both sides and an office block on the road side."""
    blue, (u0, u1, v0, v1) = CARGO_BLUE, (4.5, 33.5, 3.0, 184.0)
    for p, q in (((u0, v1), (u0, v0)), ((u1, v0), (u1, v1))):
        docks(m, g(*p), g(*q), 5.2)
        m.panel(g(*p), g(*q), 5.2, 8.3, blue)
    for p, q in (((u0, v0), (u1, v0)), ((u1, v1), (u0, v1))):
        m.panel(g(*p), g(*q), DEEP, 8.3, blue)
    gable(m, g, u0, u1, v0, v1, 8.3, 9.1, blue, over=1.0)
    m.block(span(g, -15.2, 90, u0 + 3, 118.8), DEEP, 11.0, (0.46, 0.47, 0.47), top_rgb=SHED_ROOF)
    if m.near:
        offices = Style("bands", wall=(0.46, 0.47, 0.47), glass=DARK_GLASS, bay=3.0, storey=3.6, win_h=0.42, sill=0.34, depth=0.12, fin=0.1)
        m.wall(g(-15.35, 117.5), g(-15.35, 91.3), 0.4, 10.4, offices)
        for u0_, u1_ in ((1.6, 4.4), (33.6, 36.4)):
            m.block(span(g, u0_, 6, u1_, 86), 5.2, 5.5, (0.30, 0.31, 0.32), under=True)  # the awnings over the docks
        side = grid(15.04 + 90, g(0, 0))
        trailers(m, side, [12 + 4.3 * k for k in (0, 1, 4, 6, 7, 11, 14)], -3.6, 1)


def small_building(m: Model, ring) -> None:
    """The low building between the sheds (OSM way 732836591). The height is from the lidar and the roof units are in
    the aerial. Its doors and windows are ASSUMED, as no picture shows its walls."""
    pale = (0.40, 0.40, 0.38)
    m.walls(ring, 0, 5.6, Style("punched", wall=pale, glass=DARK_GLASS, bay=4.6, storey=5.6, win_w=0.5, win_h=0.3, sill=0.44, depth=0.15, lamps=0.0))
    m.skin(ring, 5.6, 6.0, (0.25, 0.26, 0.27))  # the metal edge of the roof
    m.skin(ring, DEEP, 0, pale)
    m.flat(ring, 5.8, (0.42, 0.41, 0.39))
    if not m.near:
        return
    for x, y in ((3285, -13166), (3288, -13175)):
        m.box((*np.subtract((x, y), m.site.at), 5.8), (1.8, 1.8, 1.2), (0.36, 0.36, 0.35), turn_deg=15.04)
    for i in (0, 2):  # roller doors on the long north side and by the notch in the south side
        p, q = np.asarray(ring[i], float), np.asarray(ring[i + 1], float)
        d, mid = (q - p) / np.hypot(*(q - p)), (p + q) / 2
        m.panel(mid - d * 1.9, mid + d * 1.9, 0, 4.2, (0.47, 0.48, 0.48), out=0.06)


def building_612(m: Model, g) -> None:
    """Cargo building 612 by the AirTrain's West Field Road station: a pale shed with a low gable, a strip of window
    over the docks' awning, and a glazed office wing at the corner."""
    pale, roof = (0.47, 0.48, 0.48), (0.40, 0.40, 0.39)
    v0, v1 = 4.5, 94.5
    m.panel(g(0, v1), g(0, v0), DEEP, 10.6, pale)
    m.panel(g(79.9, v0), g(79.9, v1), DEEP, 10.6, pale)
    m.panel(g(0, v0), g(79.9, v0), 5.2, 10.6, pale)
    docks(m, g(0, v0), g(79.9, v0), 5.2)
    docks(m, g(79.9, v1), g(18.6, v1), 5.2)
    m.wall(g(79.9, v1), g(18.6, v1), 5.2, 9.0, Style("bands", wall=pale, glass=(0.06, 0.09, 0.12), bay=2.4, storey=3.8, win_h=0.46, sill=0.3, depth=0.1, fin=0.1, blinds=0.2))
    m.panel(g(79.9, v1), g(18.6, v1), 9.0, 10.6, pale)
    gable(m, g, 0, 79.9, v0, v1, 10.6, 13.5, pale, roof)
    for a, b in ((v0 - 4.4, v0 - 0.1), (v1 + 0.1, v1 + 4.8)):
        m.block(span(g, 18.8, a, 79.8, b), 5.1, 5.5, (0.40, 0.41, 0.41), under=True)
    wing = span(g, 0, v1 - 6, 18.6, 117.6)
    m.skin(wing, DEEP, 11.0, pale)
    m.flat(wing, 10.7, roof)
    m.block(span(g, 31, -15.7, 52, 0), DEEP, 8.8, pale, top_rgb=roof)
    m.block(span(g, 74, v1 + 5, 83, 101.8), DEEP, 11.2, pale, top_rgb=roof)
    if not m.near:
        m.panel(g(18.6, 100), g(18.6, 116), 0.5, 9.4, (0.10, 0.14, 0.17), "glass", out=0.1)
        return
    m.wall(g(18.75, 99.5), g(18.75, 116.6), 0.4, 9.4, Style("curtain", glass=(0.08, 0.12, 0.15), frame=(0.4, 0.41, 0.42), bay=1.7, storey=4.5, fin=0.14, blinds=0.1))
    for k in range(1, 9):  # rain pipes down the road side
        m.box((*g(-0.15, v0 + 10 * k), 0), (0.3, 0.3, 10.4), (0.36, 0.37, 0.37), turn_deg=15.07)
    for k in range(8):  # vents high on the docks' end
        m.box((*g(62 + 1.9 * k, v1 + 0.2), 9.4), (1.0, 0.5, 1.3), (0.36, 0.37, 0.38), turn_deg=15.07)
    for u, v in ((20, 20), (20, 50), (20, 80), (60, 20), (60, 50), (60, 80)):
        m.box((*g(u, v), 11.6), (2.6, 2.6, 2.2), (0.42, 0.42, 0.41), turn_deg=15.07)
    trailers(m, g, [25 + 4.4 * k for k in (0, 1, 3, 6, 7, 9)], v1 + 0.7, 1)


# Lorry trailers beside United's shed that the lidar took for two houses.
PARKED_TRAILERS = [[[3425.5, -13483.6], [3440.0, -13483.6], [3440.0, -13473.0], [3425.5, -13473.0]], [[3427.9, -13399.5], [3431.8, -13398.3], [3428.8, -13388.4], [3424.8, -13389.6]]]


@landmark("sfo_cargo", refs=["https://media.api.sf.gov/documents/2025-0711-SFO_626_CDRC.pdf", "https://unitedcargo.com/en/us/learn/station-information/SFO",
                             "the cab film out of SFO, 1:55 to 2:03"], near_m=900, show_m=5000, hide_more=PARKED_TRAILERS)
def sfo_cargo(m):
    """Three cargo sheds along McDonnell Road west of the SFO line. United's is drawn from the cab film, 612 from the
    airport's own photo of it (2025). The small pale building south of the middle shed is way 732836591, with its roof 6 m up
    in the lidar. ASSUMED: its walls, the middle shed's walls (only its roof and a blue end show in the film), the
    airside doors, the office windows to the road, and how many trailers stand at the docks. The blue is read through
    the film's own colour grade. No name is on the walls because no photo shows one."""
    at = lambda x, y: np.subtract((x, y), m.site.at)
    united(m, grid(17.26, at(3349.83, -13405.49)))
    long_shed(m, grid(15.04, at(3278.52, -13152.35)))
    building_612(m, grid(15.07, at(3191.59, -12924.04)))
    small = next(p["outline"] for p in m.site.parts if p["osm"] == "w732836591")
    small_building(m, small)


if __name__ == "__main__":
    main("west")
