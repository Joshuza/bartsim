"""Landmarks beside the open track from Colma to Daly City, built by landmarks_west.py: the two Daly City
garages, the flats at Colma station, the flats on Poncetta Drive and at Oceanview Village, and Duggan's Serra Mortuary.

Outlines and heights are from data/landmarks/sites_west.json. Colours were judged by eye from the photos named in each
`refs`. What could not be checked on a photo is marked ASSUMED in that landmark's own description.

Imported by landmarks_west.py, which builds them (the command is in landmark_kit.py, step 3).
"""
from __future__ import annotations

import math
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_kit import DARK_GLASS, STEEL, Model, Style, anticlockwise, inset, inside, landmark, longest_turn, main, mix, rect, simpler  # noqa: E402
from landmarks_west_more import part  # noqa: E402

FILM = "the cab film between Colma and Daly City stations"
TRIM = (0.62, 0.61, 0.57)  # white paint round windows
# Flat roofs. On the 0.6 m NAIP aerial (data/red_line/ground/near_s-2500.naip.jpg) Oceanview Village's roofs are about
# as light as the street beside them; at 0.26 the sim drew them 1.7 times as light as that street.
ROOFING = (0.12, 0.118, 0.112)
COPING = (0.42, 0.42, 0.40)  # the metal cap along the top of a parapet
SHADE = (0.025, 0.025, 0.028)  # the dark inside of a garage, a balcony or a carport


# ------------------------------------------------------------------ shared parts

def sections(ring, length: float):
    """Cuts an outline's long walls into pieces of about `length`. Gives each piece as (start, end, its number, whether
    it stands out from the walls beside it). Short returns keep the number of the piece before them."""
    ring = np.asarray(ring, float)
    edges = np.roll(ring, -1, axis=0) - ring
    before = np.roll(edges, 1, axis=0)
    outward = before[:, 0] * edges[:, 1] - before[:, 1] * edges[:, 0] > 0
    number = 0
    for i, (p, d) in enumerate(zip(ring, edges)):
        long = float(np.hypot(*d))
        pieces = max(1, round(long / length))
        stands_out = bool(outward[i] and outward[(i + 1) % len(ring)]) and long < 9
        for k in range(pieces):
            number += long > 2
            yield p + d * k / pieces, p + d * (k + 1) / pieces, number, stands_out


def loops(ring, holes=()):
    """An outline and its courtyards, each in the order that makes their walls face the open air."""
    return [anticlockwise(ring), *[anticlockwise(h)[::-1] for h in holes]]


def framed(m: Model, p, q, z0: float, z1: float, st: Style, trim=TRIM) -> None:
    """A wall whose windows have a pale frame and a bar down the middle. From far away it is a plain kit wall."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    length = float(np.hypot(*(q - p)))
    if not m.near or length < st.bay * 0.6:
        m.wall(p, q, z0, z1, st)
        return
    m.wall(p, q, z0, z1, replace(st, glass=trim, blinds=1.0, lamps=0.0))
    rows, bays = max(1, round((z1 - z0) / st.storey)), max(1, round(length / st.bay))
    h, step = (z1 - z0) / rows, (q - p) / bays
    for r in range(rows):
        low = z0 + (r + st.sill) * h + 0.09
        for k in range(bays):
            colour, mat = m.pane(st)
            for side in (-1, 1):  # the two sashes
                middle = p + step * (k + 0.5 + side * st.win_w * 0.235)
                half = step * st.win_w * 0.205
                m.panel(middle - half, middle + half, low, low + st.win_h * h - 0.18, colour, mat, out=0.06 - st.depth)


def hip(m: Model, ring, z: float, over: float, rise: float, rgb, ends=None) -> None:
    """A pitched roof over four corners, with the ridge along the first side. The ends slope too, unless `ends` gives
    a colour for upright gables."""
    foot = inset(np.asarray(ring, float), -over)
    along = foot[1] - foot[0]
    long, deep = np.linalg.norm(along), np.linalg.norm(foot[2] - foot[1])
    along = along / long * (0.0 if ends else min(deep, long) / 2)
    a, b = foot[[0, 3]].mean(0) + along, foot[[1, 2]].mean(0) - along
    top = z + rise
    if m.near:
        m.flat(foot, z, mix(rgb, SHADE, 0.6), down=True)
    sides = [[(*foot[0], z), (*foot[1], z), (*b, top), (*a, top)], [(*foot[2], z), (*foot[3], z), (*a, top), (*b, top)]]
    if long - deep < 0.05 and not ends:  # square: the ridge is a point
        sides = [side[:3] for side in sides]
    for side in sides:
        m.quad("matte", side, rgb)
    m.quad("matte", [(*foot[1], z), (*foot[2], z), (*b, top)], ends or rgb)
    m.quad("matte", [(*foot[3], z), (*foot[0], z), (*a, top)], ends or rgb)


def band_roof(m: Model, ring, z: float, rgb, holes=(), over=0.8, band=2.6, rise=1.1) -> np.ndarray:
    """A tiled band that slopes up from deep eaves all round a flat roof. Gives back the outline it was drawn on."""
    ring = anticlockwise(ring)
    for within in (0.8, 1.5, 2.2, 3.0, 4.5):  # drop small corners until the band no longer crosses itself
        base = simpler(ring, within if m.near else max(within, 3.0))
        inner = inset(base, band)
        turned = ((np.roll(inner, -1, axis=0) - inner) * (np.roll(base, -1, axis=0) - base)).sum(1)
        if (turned > 0).all():
            break
    eaves = inset(base, -over)
    if m.near:
        m.flat(eaves, z, mix(rgb, SHADE, 0.6), down=True)
        if len(base) < len(ring):  # tiles over the bays that stand out past the simpler outline
            bays = inset(simpler(ring, 0.5), -0.4)
            m.flat(bays, z + 0.08, rgb, holes=holes)
            m.flat(bays, z - 0.06, mix(rgb, SHADE, 0.6), holes=holes, down=True)
    for i in range(len(base)):
        j = (i + 1) % len(base)
        m.quad("matte", [(*eaves[i], z), (*eaves[j], z), (*inner[j], z + rise), (*inner[i], z + rise)], rgb)
    m.flat(inner, z + rise, ROOFING, holes=holes)
    for loop in loops(ring, holes)[1:]:
        for i in range(len(loop)):
            m.panel(loop[i], loop[(i + 1) % len(loop)], z, z + rise, TRIM)
    return base


def roof_boxes(m: Model, ring, holes, z: float, count: int, rgb=(0.36, 0.36, 0.35)) -> None:
    """Lift heads and fans like the kit's roof_plant, but never over a courtyard."""
    ring, turn = np.asarray(ring, float), longest_turn(ring)
    lo, hi = ring.min(0), ring.max(0)
    for _ in range(count * 12):
        c = np.array([m.rng.uniform(lo[0], hi[0]), m.rng.uniform(lo[1], hi[1])])
        w, d, h = m.rng.uniform(2.5, 6), m.rng.uniform(2.5, 5), m.rng.uniform(1.2, 2.3)
        foot = rect(w + 1.5, d + 1.5, c, turn)
        spots = [foot[0] + (foot[1] - foot[0]) * u + (foot[3] - foot[0]) * v for u in np.linspace(0, 1, 5) for v in np.linspace(0, 1, 5)]
        if count and all(inside(ring, p) and not any(inside(np.asarray(hole), p) for hole in holes) for p in spots):
            m.block(rect(w, d, c, turn), z, z + h, rgb)
            count -= 1


def arch(m: Model, middle, towards_deg: float, width: float, z0: float, z1: float, rgb, mat="matte", out=0.06) -> None:
    """A flat opening with a round head, on a wall that faces towards_deg (0 is east, 90 north)."""
    f = math.radians(towards_deg)
    side, front = np.array([-math.sin(f), math.cos(f)]), np.array([math.cos(f), math.sin(f)])
    c, r = np.asarray(middle, float) + front * out, width / 2
    turns = np.linspace(0, math.pi, 9 if m.near else 4)
    rim = [(r * math.cos(t), z1 - r + r * math.sin(t)) for t in turns]
    m.quad(mat, [(*(c + side * x), z) for x, z in [(-r, z0), (r, z0), *rim]], rgb)


def unglazed(m: Model) -> None:
    """Openings without glass: what the kit drew as panes becomes plain dark paint."""
    m.faces.setdefault("matte", []).extend(m.faces.pop("glass", []))


# ------------------------------------------------------------------ the garages at Daly City

AGED = (0.36, 0.34, 0.30)
BLOCKWORK = (0.25, 0.205, 0.17)


@landmark("daly_city_bart_garage", refs=["https://subwaynut.com/california/bart/daly_city", FILM], near_m=700, show_m=4000)
def daly_city_bart_garage(m):
    """BART's own garage of 1977 beside the station (four levels, stained concrete, stair and lift towers of grey-brown
    block with blue stairs), and the white one at 1851 Junipero Serra Boulevard next to the Century theatre.
    The west side of the first, the east and south sides of the second and the place of the PARKING sign are ASSUMED."""
    bart_garage(m)
    serra_garage(m)
    unglazed(m)


def bart_garage(m: Model) -> None:
    """Drawn level first. Then everything is raised towards the north, as the street and the decks are (lidar)."""
    g = Model(m.key, m.site, m.near)
    g.rng = m.rng
    ring = np.array([(-34.5, -42.0), (107.5, 181.0), (75.0, 204.5), (-66.0, -21.0)])  # the part the lidar sees as deck
    along = (ring[1] - ring[0]) / np.linalg.norm(ring[1] - ring[0])
    out, top, level = np.array([along[1], -along[0]]), 17.0, 3.05
    g.skin(ring, 0.0, top - 4 * level, AGED)
    g.walls(ring, top - 4 * level, top, Style("deck", wall=AGED, bay=9.0, storey=level))
    g.skin(inset(ring, -0.06) if g.near else ring, top - 0.45 if g.near else top, top + 1.1, AGED)
    g.flat(ring if not g.near else inset(ring, 0.3), top, (0.27, 0.26, 0.245))
    if g.near:
        g.skin(inset(ring, 0.3)[::-1], top, top + 1.1, AGED)
        garage_brackets(g, ring, along, top, level)
    for p, size, height in (((-18.5, -21.5), 6.5, 21.5), ((13.8, 28.5), 6.5, 21.3), ((23.6, 43.5), 3.4, 22.0), ((40.0, 68.5), 6.5, 21.3),
                            ((47.5, 78.5), 3.4, 22.0), ((68.0, 113.0), 6.5, 22.0), ((75.5, 123.5), 3.4, 22.5), ((94.5, 152.5), 6.5, 22.2), ((101.0, 163.5), 3.4, 22.5)):
        garage_tower(g, ring[0] + along * float((np.array(p) - ring[0]) @ along), along, out, size, height - 1.0 * (p[1] - 70) / 110)
    if g.near:
        spot = ring[0] + along * 166 + out * 0.1
        facing = math.degrees(math.atan2(out[1], out[0]))
        g.sign("PARKING", (*(spot + along * 1.6), top - level + 0.72), facing, 0.75, (0.03, 0.05, 0.12), thick=0.04)
        # the real wall has BART's logo left of the word; the game leaves it out
        for x, y in ((-42, -18), (-24, 5), (-10, 32), (6, 58), (22, 84), (37, 105), (55, 133), (71, 158), (84, 187)):  # the lidar's lamp posts
            g.beam((x, y, top), (x, y, top + 10.5), 0.2, STEEL)
            g.box((x, y, top + 10.4), (1.6, 0.5, 0.25), STEEL, turn_deg=-33)
    lean = 3.2 / 264
    for mat, rows in g.faces.items():
        for corners, rgb, normals in rows:
            raised = corners.copy()
            raised[:, 2] += lean * ((corners[:, :2] - ring[0]) @ along - 125)
            m.quad(mat, raised, rgb, normals)


def garage_brackets(g: Model, ring, along, top: float, level: float) -> None:
    """The blocks at the head of every column that carry the edge beams."""
    turn = math.degrees(math.atan2(along[1], along[0]))
    for a, b in ((ring[0], ring[1]), (ring[3], ring[2])):
        bays = round(float(np.linalg.norm(b - a)) / 9.0)
        for k in range(1, bays):
            c = a + (b - a) * k / bays
            for deck in (top - 0.45, top - level):
                g.box((*c, deck - 0.75), (0.8, 0.9, 0.8), mix(AGED, SHADE, 0.12), turn_deg=turn)


def garage_tower(g: Model, foot, along, out, size: float, height: float) -> None:
    """A lift shaft (small) is one plain block. A stair tower (large) is two block walls and a cap, open between them,
    with the blue stairs showing."""
    turn = math.degrees(math.atan2(along[1], along[0]))
    if size < 5 or not g.near:
        g.block(rect(size, 4.6, foot + out * 1.6, turn), 2.0, height, BLOCKWORK, top_rgb=AGED)
        return
    g.block(rect(3.0, 4.6, foot + out * 1.6 - along * 1.75, turn), 2.0, height, BLOCKWORK, top_rgb=AGED)
    g.block(rect(0.5, 4.6, foot + out * 1.6 + along * 3.0, turn), 2.0, height, BLOCKWORK, top_rgb=AGED)
    g.block(rect(3.0, 4.6, foot + out * 1.6 + along * 1.25, turn), height - 0.9, height - 0.05, AGED, under=True)
    inside = foot + out * 0.2
    g.panel(inside - along * 0.25, inside + along * 2.75, 2.0, height - 0.9, mix(AGED, SHADE, 0.6))
    for k in range(6):  # one flight up, the next one back
        low = 4.8 + 2.0 * k
        a, b = ((-0.2, 2.7) if k % 2 else (2.7, -0.2))
        at = foot + out * (2.9 if k % 2 else 1.6)
        if low + 2.6 < height:
            g.beam((*(at + along * a), low), (*(at + along * b), low + 2.0), 1.1, (0.10, 0.22, 0.42), "matte", h=0.5)


def serra_garage(m: Model) -> None:
    """1851 Junipero Serra Boulevard, as the film shows it from the track: pale walls with square openings, the top
    level behind columns, grey screens under a thin rail, and on the north side an open steel stair at the corner."""
    ring, pale, lilac = part(m, "w97625061")["outline"], (0.50, 0.475, 0.46), (0.36, 0.36, 0.41)
    x0, y0 = ring.min(0)
    x1, y1 = ring.max(0)
    sw, se, ne, nw = np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    base, deck = 4.2, 18.6
    hole = Style("punched", wall=pale, glass=SHADE, bay=4.4, storey=3.6, win_w=0.74, win_h=0.6, sill=0.2, depth=0.9, blinds=0, lamps=0)
    m.wall(nw, sw, 0, base, replace(hole, storey=base, win_h=0.78, sill=0.02, bay=5.8))
    for k in range(12):  # below the top level: wide, narrow, narrow along the front
        a, b = nw + (sw - nw) * k / 12, nw + (sw - nw) * (k + 1) / 12
        m.wall(a, b, base, 15.0, hole if k % 3 else replace(hole, bay=2.9, win_w=0.5))
    m.wall(nw, sw, 15.0, deck, replace(hole, win_w=0.86, win_h=0.74, sill=0.06))
    corner, open_end = nw + (6.0, 0), nw + (27.0, 0)
    m.panel(ne, open_end, 0, 20.4, lilac)
    m.panel(open_end, corner, 0, base, pale)
    m.wall(open_end, corner, base, deck, replace(hole, bay=10.5, win_w=0.9, win_h=0.58, depth=1.6))
    m.panel(open_end, corner, deck, 20.4, pale)
    m.panel(corner, nw, 0, deck, (0.07, 0.075, 0.085))
    m.walls([sw, se, ne, nw], 0, deck, Style("deck", wall=pale, bay=9.0, storey=deck / 5), skip=(2, 3))  # ASSUMED
    m.flat([sw, se, ne, nw], deck, (0.33, 0.32, 0.31))
    m.panel(nw, sw, deck, 20.7, (0.20, 0.215, 0.225))
    for centre, size, z in (((-73, -323), (5, 5), 24.8), ((-53.5, -323), (5, 5), 24.8)):  # the lidar's high spots: lift and stair heads
        m.block(rect(*size, centre), deck, z, pale, top_rgb=ROOFING)
    if m.near:
        m.skin(inset(np.array([sw, se, ne, nw]), 0.3)[::-1], deck, 20.4, mix(pale, SHADE, 0.3))
        m.panel(sw, se, deck, 19.7, pale)
        m.panel(se, ne, deck, 19.7, pale)
        serra_details(m, nw, sw, ne, corner, open_end, lilac)


def serra_details(m: Model, nw, sw, ne, corner, open_end, lilac) -> None:
    """The rail and posts over the front, the joints in the plain north wall, and the stair at the corner."""
    front = np.array([-0.25, 0.0])
    m.beam((*(nw + front), 20.9), (*(sw + front), 20.9), 0.3, TRIM, "matte")
    for k in range(17):
        c = nw + (sw - nw) * k / 16 + front * 0.4
        m.box((*c, 14.9), (0.35, 0.45, 5.9), (0.52, 0.50, 0.49))
    for z in np.arange(1.8, 20.0, 1.8):
        m.panel(ne, open_end, z, z + 0.14, mix(lilac, SHADE, 0.55), out=0.03)
    for k in range(5):
        low = 1.0 + 3.6 * k
        m.box((nw[0] + 3.0, nw[1] + 0.4, low), (6.0, 1.4, 0.2), STEEL)
        a, b = ((0.5, 5.5) if k % 2 else (5.5, 0.5))
        if k < 4:
            m.beam((nw[0] + a, nw[1] + 0.8, low), (nw[0] + b, nw[1] + 0.8, low + 3.6), 0.9, (0.12, 0.13, 0.14), h=0.3)


# ------------------------------------------------------------------ Colma station

TAN, TEAL, UMBER, CLAY = (0.46, 0.36, 0.25), (0.07, 0.165, 0.19), (0.135, 0.06, 0.03), (0.30, 0.17, 0.10)
HOMES = Style("punched", glass=(0.07, 0.09, 0.11), bay=4.6, storey=2.9, win_w=0.42, win_h=0.5, sill=0.28, depth=0.2, blinds=0.35, lamps=0.04)
BALCONY = replace(HOMES, win_w=0.82, win_h=0.54, sill=0.38, depth=1.3, glass=(0.05, 0.045, 0.04), blinds=0.0, lamps=0.06)


@landmark("colma_terraza", refs=["https://www.rentable.co/colma-ca/la-terrazza", "https://www.apartmentlist.com/ca/colma/la-terrazza",
                                 "https://bridgehousing.com/properties/trestle-glen/", "https://www.globest.com/2010/05/12/bridge-housing-debuts-45m-119-unit-tod/", FILM],
          near_m=600, show_m=3000)
def colma_terraza(m):
    """La Terrazza at Colma Station, 7800 El Camino Real (2005, five storeys in tan and teal with red tiles and a corner
    tower) and Trestle Glen, 370 F Street (BRIDGE Housing and KTGY, 2010, five storeys in cream and grey-brown with dark
    tiles). Which bays are teal, and all walls that face a courtyard, are ASSUMED. Trestle Glen's courtyards and its
    edge towards the track were read off the lidar, because the map's outline takes in open ground there."""
    la_terrazza(m)
    trestle_glen(m)


def la_terrazza(m: Model) -> None:
    p = part(m, "r5734625")
    raw = np.array(next(q for q in m.site.raw["parts"] if q["osm"] == "r5734625")["outline"]) - m.site.at
    north = np.vstack([raw[80:], raw[:22]])  # the wing along the north side
    south = raw[21:81]                        # the wings round the two courtyards
    foot, eaves = 3.9, 18.2
    for ring, holes in ((north, []), (south, p["holes"])):
        holes = holes if m.near else [simpler(np.asarray(h, float), 2.0) for h in holes]  # far off too
        base = band_roof(m, ring, eaves, CLAY, holes)
        for n, loop in enumerate(loops(simpler(ring, 0.5) if m.near else base, holes)):
            for a, b, k, bay in sections(loop, 7.5 if m.near else 40.0):
                terrazza_wall(m, a, b, k, bay, foot, eaves, Model.wall if n else framed)
    for h in p["holes"]:
        m.flat(h if m.near else simpler(np.asarray(h, float), 2.0), 7.3, (0.33, 0.32, 0.30))
    terrazza_tower(m, np.array((35.9, 61.5)), foot)


def terrazza_wall(m: Model, a, b, k: int, bay: bool, foot: float, eaves: float, draw) -> None:
    """One piece of La Terrazza: brown at the ground, tan above, with teal bays and balconies between them. draw is
    framed, or the kit's plain wall for the courtyards, which no train sees."""
    low, mid = foot + 2.9, foot + 5.8
    porch = k % 3 == 0
    m.panel(a, b, 0.5, foot, UMBER)
    draw(m, a, b, foot, low, replace(HOMES, wall=TEAL if porch else UMBER, win_w=0.55, win_h=0.62, sill=0.12))
    if bay or (m.near and k % 4 == 1):
        draw(m, a, b, low, mid, replace(HOMES, wall=TAN))
        draw(m, a, b, mid, eaves, replace(HOMES, wall=TEAL))
    elif m.near and k % 4 == 3:
        m.wall(a, b, low, eaves, replace(BALCONY, wall=TAN))
    else:
        draw(m, a, b, low, eaves, replace(HOMES, wall=TAN))


def terrazza_tower(m: Model, c, foot: float) -> None:
    """The corner tower: teal for two storeys with the name on it, tan above, an arched window on each side on top."""
    ring, z2, top = rect(7.6, 7.6, c), foot + 6.2, 20.9
    for i in range(4):
        a, b = ring[i], ring[(i + 1) % 4]
        framed(m, a, b, 0.5, z2, replace(HOMES, wall=TEAL, bay=3.8, storey=3.1, win_w=0.6, win_h=0.6, sill=0.2))
        framed(m, a, b, z2, foot + 14.3, replace(HOMES, wall=TAN, bay=3.8))
        m.panel(a, b, foot + 14.3, top, TAN)
    hip(m, ring, top, 1.1, 1.7, CLAY)
    if not m.near:
        return
    for turn, side in ((-90, (0, -3.8)), (0, (3.8, 0)), (90, (0, 3.8)), (180, (-3.8, 0))):
        for across in (-1.9, 1.9):
            d = np.array([-math.sin(math.radians(turn)), math.cos(math.radians(turn))]) * across
            arch(m, c + side + d, turn, 1.9, 18.0, 20.5, TRIM, out=0.06)
            arch(m, c + side + d, turn, 1.5, 18.2, 20.3, (0.07, 0.09, 0.11), "glass", out=0.12)
        if turn in (-90, 0):
            m.sign("LA TERRAZZA", (*(c + np.array(side) * 1.02), z2 - 0.35), turn, 0.5, (0.30, 0.52, 0.56), width=5.6)
            m.sign("COLMA STATION", (*(c + np.array(side) * 1.02), z2 - 1.0), turn, 0.28, (0.30, 0.52, 0.56), width=4.4)


CREAM_WALL, TAUPE, DARK_TILE = (0.54, 0.45, 0.33), (0.25, 0.225, 0.19), (0.12, 0.085, 0.065)
GLEN = [(-29.5, -130.3), (-16.4, -130.2), (-16.4, -127.2), (-9.6, -127.0), (-9.6, -130.0), (46.5, -129.4), (46.5, -104.0), (36.5, -102.5), (34.5, -79.8),
        (22.0, -80.7), (21.4, -78.3), (17.3, -78.8), (16.5, -73.5), (11.0, -71.5), (10.8, -69.1), (1.0, -70.4), (-5.8, -59.0), (-8.9, -59.2), (-9.2, -48.6),
        (-18.2, -47.3), (-18.4, -40.6), (-26.8, -39.0), (-30.7, -42.4)]
GLEN_COURTS = [[(-14.0, -106.0), (-9.5, -106.0), (-9.5, -64.0), (-14.0, -64.0)], [(17.5, -109.5), (33.0, -109.5), (33.0, -104.5), (17.5, -104.5)]]


def trestle_glen(m: Model) -> None:
    """Five storeys on arches along F Street, some parts cream with tiled eaves and some grey-brown with flat tops, a
    square tower by the door, and a lower part with a cut corner at the end by the track."""
    ring, eaves, arcade = np.array(GLEN), 17.6, 5.2
    courts = [np.array(h) for h in GLEN_COURTS]
    base = band_roof(m, ring, eaves, DARK_TILE, courts if m.near else (), rise=0.9)
    for n, loop in enumerate(loops(ring if m.near else base, courts if m.near else ())):
        for a, b, k, _ in sections(loop, 6.5 if m.near else 40.0):
            wall = TAUPE if (k // 3) % 3 == 2 else CREAM_WALL
            m.panel(a, b, 0, arcade, CREAM_WALL)
            if m.near and k % 3 == 1:
                m.wall(a, b, arcade, eaves, replace(BALCONY, wall=wall, bay=3.3, storey=3.1))
            else:
                (Model.wall if n else framed)(m, a, b, arcade, eaves, replace(HOMES, wall=wall, storey=3.1, win_w=0.36))
            d = b - a
            if m.near and n == 0 and np.hypot(*d) > 4:
                arch(m, (a + b) / 2, math.degrees(math.atan2(-d[0], d[1])), 2.2, 1.9, 4.6, SHADE)
    for h in courts if m.near else ():
        m.flat(h, 6.2, (0.33, 0.32, 0.30))
    end = np.array([(46.5, -126.2), (62.0, -125.8), (66.0, -121.5), (66.0, -110.5), (62.0, -106.5), (46.5, -106.5)])
    for i in range(5):
        m.panel(end[i], end[(i + 1) % 6], 0, arcade, (0.50, 0.40, 0.24))
        framed(m, end[i], end[(i + 1) % 6], arcade, 14.6, replace(HOMES, wall=CREAM_WALL, storey=3.1))
    band_roof(m, end, 14.6, DARK_TILE, rise=1.2)
    tower = rect(5.4, 5.4, (44.0, -128.6))
    m.block(tower, 0, 22.2, mix(CREAM_WALL, TAUPE, 0.35))
    hip(m, tower, 22.2, 0.9, 1.3, DARK_TILE)
    if m.near:
        for i in range(4):  # the slots under the tower's roof
            a, b = tower[i], tower[(i + 1) % 4]
            for k in range(4):
                c = a + (b - a) * (0.2 + 0.2 * k)
                m.panel(c - (b - a) * 0.06, c + (b - a) * 0.06, 19.6, 21.4, (0.10, 0.10, 0.10), "glass", out=0.06)


# ------------------------------------------------------------------ the flats round Daly City station

# number on Poncetta Drive: walls, rails and posts, roofs over the balconies
PONCETTA = {"r5828706": ((0.24, 0.32, 0.38), TRIM, (0.10, 0.11, 0.12)), "r5828707": ((0.33, 0.43, 0.28), TRIM, (0.28, 0.14, 0.09)),
            "r5828704": ((0.56, 0.50, 0.40), (0.36, 0.30, 0.22), TRIM), "r5828710": ((0.22, 0.33, 0.31), TRIM, (0.10, 0.11, 0.12)),
            "r5828705": ((0.58, 0.54, 0.46), (0.40, 0.33, 0.24), TRIM)}


@landmark("daly_city_poncetta", refs=["https://www.greystar.com/juniper-daly-city-ca/p_20111", "https://www.apartmentlist.com/ca/daly-city/juniper-at-westlake",
                                      "https://www.zillow.com/apartments/daly-city-ca/westlake-village/5Xk3R3"], near_m=520, show_m=3000)
def daly_city_poncetta(m):
    """20, 30, 35, 40 and 45 Poncetta Drive in Westlake: three storeys of flats round courtyards, over carports on the
    downhill sides, each block painted its own colour, with stacks of little balconies and flat roofs. The balconies,
    the colours and the carports are from the owners' photos. 45, the one nearest the track, is cream with white
    pilasters on an older photo. Which of the other four has which colour is ASSUMED."""
    for p in m.site.parts:
        info = part(m, p["osm"])
        wall, rail, cap = PONCETTA[p["osm"]]
        top, foot = info["roof"], info["foot"]
        low = top - 8.9
        look = replace(HOMES, wall=wall, bay=4.6, storey=2.97, win_w=0.5, win_h=0.48, sill=0.3)
        shape = simpler(p["outline"], 0.5 if m.near else 3.5)
        holes = [h if m.near else simpler(np.asarray(h, float), 2.0) for h in p["holes"] if len(h) > 4]  # far off too
        for n, loop in enumerate(loops(shape, holes)):
            for a, b, k, bay in sections(loop, 9.0 if m.near else 80.0):
                poncetta_base(m, a, b, foot, low, wall, n == 0)
                if m.near and bay and np.hypot(*(b - a)) > 2.4:
                    balcony_bay(m, a, b, low, top, wall, rail, cap)
                else:
                    (Model.wall if n else framed)(m, a, b, low, top, look)
                    if m.near and n == 0 and len(p["outline"]) == 4:  # its outline on the map leaves the balconies out
                        hung_balcony(m, a, b, low, top, rail, cap)
                    if m.near and n == 0 and k % 2 and not bay:
                        d = (b - a) / np.hypot(*(b - a))
                        m.panel(a, a + d * 0.45, foot, top, TRIM, out=0.08)
        m.flat(shape, top, (0.25, 0.225, 0.19), holes=holes)
        for loop in loops(shape, holes):
            for i in range(len(loop)):
                m.panel(loop[i], loop[(i + 1) % len(loop)], top - 0.25, top + 0.3, TRIM, out=0.1)
        roof_boxes(m, shape, holes, top, 5, wall)


def poncetta_base(m: Model, a, b, foot: float, low: float, wall, outer: bool) -> None:
    """The ground level: carports on the sides that face south or west, a plain darker wall on the others."""
    d = b - a
    dark = mix(wall, SHADE, 0.35)
    if m.near and outer and (d[0] > 4 or d[1] < -4) and low - foot > 2.2:
        m.panel(a, b, foot - 5, foot, dark)
        m.wall(a, b, foot, low, Style("punched", wall=dark, glass=SHADE, bay=3.0, storey=low - foot, win_w=0.86, win_h=0.8, sill=0.02, depth=2.0, blinds=0, lamps=0))
    else:
        m.panel(a, b, foot - 5, low, dark)


def balcony_bay(m: Model, a, b, low: float, top: float, wall, rail, cap) -> None:
    """A part that stands out from the front: a balcony on every storey, posts at the corners, its own small roof."""
    m.wall(a, b, low, top, replace(BALCONY, wall=wall, bay=float(np.hypot(*(b - a))), storey=2.97, win_w=0.9, win_h=0.82, sill=0.08, depth=1.2))
    d = (b - a) / np.hypot(*(b - a))
    for r in range(3):
        z = low + 2.97 * r
        m.panel(a + d * 0.15, b - d * 0.15, z + 0.25, z + 1.15, rail, out=0.06)
    for c in (a, b - d * 0.18):
        m.panel(c, c + d * 0.18, low, top, TRIM, out=0.1)
    n = np.array([d[1], -d[0]])
    m.block([a - d * 0.35 - n * 0.8, a - d * 0.35 + n * 0.5, b + d * 0.35 + n * 0.5, b + d * 0.35 - n * 0.8], top + 0.05, top + 0.45, cap, under=True)


def hung_balcony(m: Model, a, b, low: float, top: float, rail, cap) -> None:
    """The same for a flat front: a stack of balconies hung on the middle of this piece of wall."""
    d = (b - a) / np.hypot(*(b - a))
    n, c = np.array([d[1], -d[0]]), (a + b) / 2
    corners = [c - d * 1.7, c + d * 1.7, c + d * 1.7 + n * 1.25, c - d * 1.7 + n * 1.25]
    for r in range(3):
        z = low + 2.97 * r
        m.block(corners, z + 0.1, z + 1.1, rail, top_rgb=mix(rail, SHADE, 0.7), under=True)
    for post in (corners[2], corners[3]):
        m.beam((*post, low), (*post, top), 0.16, TRIM, "matte")
    m.block(inset(anticlockwise(corners), -0.3), top + 0.05, top + 0.45, cap, under=True)


SEA_VIEW = [(0.55, 0.43, 0.23), (0.60, 0.60, 0.58), (0.095, 0.10, 0.105), (0.60, 0.60, 0.58), (0.24, 0.255, 0.22), (0.24, 0.08, 0.05), (0.30, 0.32, 0.34)]
SHOP_SIDE = np.array([-0.54, 0.84])  # the way to the shops' car park


@landmark("daly_city_flats", refs=["https://www.zillow.com/b/oceanview-village-san-francisco-ca-5hDzLD", "https://www.sereno.com/424009022/3981-alemany-boulevard-san-francisco-california-94132-sfarmls",
                                   "https://www.walkscore.com/score/3911-alemany-blvd-san-francisco-ca-94132"], near_m=600, show_m=3000)
def daly_city_flats(m):
    """Oceanview Village, 3911 to 3995 Alemany Boulevard, San Francisco (2002): four storeys of flats round courtyards,
    painted in short lengths of yellow, white, black, red and grey, some under wide raised eaves on brackets. The side
    to the car park stands on a storey of shops with arches and teal awnings. The order of the colours is ASSUMED."""
    for p in m.site.parts:
        info = part(m, p["osm"])
        top, floor = info["roof"] - 0.4, 5.6
        shape = simpler(p["outline"], 0.6 if m.near else 4.0)
        # The far model keeps the courtyards too: without them a block read as one flat grey slab from above.
        holes = p["holes"] if m.near else [simpler(np.asarray(h, float), 2.0) for h in p["holes"]]
        for n, loop in enumerate(loops(shape, holes)):
            for a, b, k, bay in sections(loop, 11.0 if m.near else 30.0):
                village_piece(m, a, b, k + 2 * int(p["osm"][-1]), bay, floor, top, n == 0)
        m.flat(shape, top, ROOFING, holes=holes)
        for h in holes:
            m.flat(h, floor + 0.6, (0.33, 0.32, 0.30))
        roof_boxes(m, shape, holes, top, 8)


def village_piece(m: Model, a, b, k: int, bay: bool, floor: float, top: float, outer: bool) -> None:
    """One length of Oceanview Village in one colour, with what stands under it and on top of it."""
    d = b - a
    long = float(np.hypot(*d))
    d = d / long
    n = np.array([d[1], -d[0]])
    wall = SEA_VIEW[k % len(SEA_VIEW)]
    look = replace(HOMES, wall=wall, bay=4.4, storey=3.2, win_w=0.46, win_h=0.54, sill=0.25)
    draw = framed if outer else Model.wall
    shops = outer and float(n @ SHOP_SIDE) > 0.8
    if shops:
        m.wall(a, b, 0, floor, Style("punched", wall=(0.46, 0.38, 0.25), glass=DARK_GLASS, bay=5.5, storey=floor, win_w=0.7, win_h=0.6, sill=0.04, depth=0.7, lamps=0.15))
    else:
        m.panel(a, b, -1.0, floor, (0.34, 0.33, 0.31))
    if m.near and not bay and k % 3 == 1 and long > 5:  # a stack of balconies between two rows of windows
        c, e = a + d * (long / 2 - 1.8), a + d * (long / 2 + 1.8)
        draw(m, a, c, floor, top, look)
        m.wall(c, e, floor, top, replace(BALCONY, wall=mix(wall, SHADE, 0.2), bay=3.6, storey=3.2))
        draw(m, e, b, floor, top, look)
    else:
        draw(m, a, b, floor, top, look)
    parapet(m, a, b, n, top, wall)
    if not m.near:
        return
    if shops and long > 5:
        c = (a + b) / 2
        m.quad("matte", [(*(a + d + n * 1.5), 3.2), (*(b - d + n * 1.5), 3.2), (*(b - d + n * 0.05), 4.5), (*(a + d + n * 0.05), 4.5)], (0.03, 0.13, 0.12))
        if k % 4 == 0:
            m.block([c - d * 3.5 + n * 0.1, c + d * 3.5 + n * 0.1, c + d * 3.5 + n * 1.2, c - d * 3.5 + n * 1.2], 0, 7.0, (0.56, 0.43, 0.23))
    if outer and long > 6 and k % 7 in (0, 1, 5):
        village_eaves(m, a, b, d, n, long, top, wall)


def parapet(m: Model, a, b, n, top: float, wall, up: float = 0.7, thick: float = 0.3) -> None:
    """The wall carried up past a flat roof: its outside, its inside and the coping on top, which from above draws
    the roof's edge. n points out of the building."""
    m.panel(a, b, top, top + up, wall)
    m.panel(b, a, top, top + up, mix(wall, SHADE, 0.3), out=thick)
    m.quad("matte", [(*a, top + up), (*b, top + up), (*(b - n * thick), top + up), (*(a - n * thick), top + up)], COPING)


def village_eaves(m: Model, a, b, d, n, long: float, top: float, wall) -> None:
    """A raised piece of roof that leans out over the front on brackets."""
    back = [(*(p - n * 4.0), top + 0.7) for p in (a, b)]
    front = [(*(p + n * 1.3), top + 1.9) for p in (a - d * 0.4, b + d * 0.4)]
    under = mix(wall, SHADE, 0.15)
    m.panel(a, b, top + 0.7, top + 1.55, wall)
    m.quad("matte", [front[0], front[1], back[1], back[0]], ROOFING)
    m.quad("matte", [back[0], back[1], front[1], front[0]], under)
    lip = [(*front[0][:2], front[0][2] - 0.25), (*front[1][:2], front[1][2] - 0.25), front[1], front[0]]
    m.quad("matte", lip, mix(wall, SHADE, 0.5))
    for k in range(max(2, round(long / 3.0)) + 1):
        c = a + d * (0.2 + (long - 0.4) * k / max(2, round(long / 3.0)))
        m.beam((*(c + n * 0.05), top + 0.2), (*(c + n * 1.1), top + 1.6), 0.22, under, "matte")


# ------------------------------------------------------------------ the mortuary on Westlake Avenue

@landmark("colma_mortuary", refs=["https://www.duggans-serra.com/who-we-are/facilities", "https://vmwp.com/?p=4830"], near_m=450, show_m=2000)
def colma_mortuary(m):
    """Duggan's Serra Mortuary, 500 Westlake Avenue (opened in 1963): two low storeys in cream stucco under brown tiles,
    a chapel with a tall arched window, and a long raised roof with skylights behind. Where each part stands was read
    off the lidar, about two metres east of the map's outline. The back, towards the hill, is ASSUMED."""
    cream, tile, green, bronze = (0.60, 0.555, 0.48), (0.21, 0.125, 0.08), (0.14, 0.19, 0.165), (0.075, 0.06, 0.05)
    look = replace(HOMES, wall=cream, bay=3.6, storey=3.1, win_w=0.4, win_h=0.42, sill=0.34, lamps=0)
    front, wing = rect(7.4, 31.0, (-2.3, -20.2)), rect(17.6, 25.5, (2.2, 19.5))
    back, chapel = rect(8.6, 44.0, (5.6, -14.0)), rect(9.0, 10.0, (-3.2, 1.6))
    for ring, eaves in ((front, 6.0), (wing, 6.2), (back, 8.7), (chapel, 8.1)):
        for i in range(4):
            a, b = ring[i], ring[(i + 1) % 4]
            if ring is front or ring is wing:
                framed(m, a, b, -1.5, eaves, replace(look, storey=3.7))
            else:
                m.panel(a, b, -1.5, eaves, cream)
    hip(m, front[[1, 2, 3, 0]], 6.0, 0.7, 1.5, tile)
    hip(m, wing[[1, 2, 3, 0]], 6.2, 0.8, 2.9, tile)
    hip(m, back[[1, 2, 3, 0]], 8.7, 0.7, 1.4, tile, ends=cream)
    hip(m, chapel, 8.1, 0.6, 2.1, tile, ends=cream)
    west = np.array([chapel[0][0], 1.6])
    arch(m, west, 180, 4.4, 1.6, 8.3, green)
    arch(m, west, 180, 3.7, 1.6, 7.9, bronze, "glass", out=0.12)
    if not m.near:
        return
    for across in (-1.1, 0.0, 1.1):  # the bars of the big window
        m.box((west[0] - 0.16, 1.6 + across, 1.6), (0.12, 0.14, 4.4 if across else 6.1), (0.20, 0.13, 0.08))
    for z in (2.9, 4.2, 5.5):
        m.box((west[0] - 0.16, 1.6, z), (0.12, 3.7, 0.12), (0.20, 0.13, 0.08))
    for k in range(8):  # small windows high up, and the skylights over them
        y = -33.5 + 4.4 * k
        m.panel((1.3, y + 0.5), (1.3, y - 0.5), 7.6, 8.3, bronze, "glass", out=0.05)
        if k % 2:
            m.box((3.6, y, 9.4), (1.6, 1.6, 0.55), (0.45, 0.46, 0.46))
    m.box((-7.3, 10.2, 2.6), (1.6, 3.6, 0.9), (0.0, 0.13, 0.09))  # the green awning beside the chapel
    m.box((-2.0, -37.0, 2.7), (4.2, 2.6, 0.3), tile)  # the porch at the Westlake Avenue end
    for x in (-3.8, -0.2):
        m.box((x, -38.1, -1.0), (0.3, 0.3, 3.7), cream)
    for k in range(5):  # tall round-headed windows along the north wing
        arch(m, (wing[0][0], 12.5 + 4.2 * k), 180, 1.3, 1.0, 5.2, bronze, "glass", out=0.08)


if __name__ == "__main__":
    main("west")
