"""East Bay landmarks round El Cerrito Plaza, from Albany to El Cerrito City Hall, left of a northbound train. Build them with:
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \\
      --python blender/landmarks_east_plaza.py -- plaza_apartments --shots data/landmarks/shots

Heights come from the lidar, in metres above each landmark's own ground. Shapes and colours were read off the two
Cab Cam films and the photos on the pages named in refs; none is used as a picture on a model. The sim's light
brightens strong colours, so reds, blues and golds are painted at about 0.6 of what the photos show.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_faces import DARK_STEEL, Look, Wall, even, rim, sides, storeys  # noqa: E402
from landmark_kit import DARK_GLASS, GRAVEL, GREEN_GLASS, SINK_M, WHITE, Model, inset, landmark, main, mix  # noqa: E402

FLAT_ROOF, TAN = (0.42, 0.42, 0.40), (0.42, 0.28, 0.13)


def turned(points, deg: float) -> np.ndarray:
    """Points measured along a building's own walls (u along, v across), turned to lie on the map."""
    c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg))
    return np.asarray(points, float) @ np.array([[c, s], [-s, c]])


def box_at(u0, u1, v0, v1, deg: float) -> np.ndarray:
    return turned([(u0, v0), (u1, v0), (u1, v1), (u0, v1)], deg)


def part(m: Model, osm: str) -> np.ndarray:
    """The outline of one of the landmark's buildings, by its OpenStreetMap id."""
    return next(p for p in m.site.parts if p["osm"] == osm)["outline"]


def crown(w: Wall, u0, u1, low, left, right, depth, rgb, eave=0.0, soffit=TAN) -> None:
    """What stands on the roof's edge between u0 and u1, from `low` up to `left` at one end and `right` at the other: a
    parapet, or with an eave a sloping roof that reaches `eave` metres over the wall and shows its underside."""
    m, f0, f1, b0, b1 = w.m, w.at(u0), w.at(u1), w.at(u0, -depth), w.at(u1, -depth)
    faces = [(f0, f1, left, right), (f1, b1, right, right), (b0, f0, left, left), (b1, b0, right, left)]
    for p, q, zp, zq in faces if m.near else faces[:3]:  # from far off nobody sees the back of it
        m.quad("matte", [(*p, low), (*q, low), (*q, zq), (*p, zp)], rgb)
    if not eave:
        m.quad("matte", [(*b0, left), (*f0, left), (*f1, right), (*b1, right)], rgb)
        return
    a, b, c, d = w.at(u0 - eave, -depth), w.at(u0 - eave, eave), w.at(u1 + eave, eave), w.at(u1 + eave, -depth)
    ring, t = ((a, left), (b, left), (c, right), (d, right)), 0.3
    m.quad("matte", [(*p, z + t) for p, z in ring], FLAT_ROOF)
    if m.near:
        m.quad("matte", [(*p, z) for p, z in ring[::-1]], soffit)
    for (p, zp), (q, zq) in zip(ring, ring[1:] + (ring[:1] if m.near else ())):
        m.quad("matte", [(*p, zp), (*q, zq), (*q, zq + t), (*p, zp + t)], WHITE)


def openings(m: Model, u0, u1, wide=1.6, every=3.3) -> list[tuple[float, float]]:
    """Windows spread evenly from u0 to u1. The far model draws a third as many, three times as wide."""
    n = max(1, round((u1 - u0) / every))
    if not m.near and n > 1:
        n, wide = -(-n // 3), wide * 3
    return [(u0 + a, u0 + b) for a, b in even(u1 - u0, n, min(wide, (u1 - u0) / n - 0.5))]


# ------------------------------------------------------------------ Metro 510
PALE, GOLD, RED = (0.60, 0.58, 0.52), (0.36, 0.23, 0.06), (0.21, 0.045, 0.035)
CREAM, OLIVE, BLUE = (0.56, 0.50, 0.33), (0.15, 0.18, 0.095), (0.115, 0.13, 0.22)  # the blue off the listing's picture of the courtyard
STONE, FRIEZE = (0.36, 0.27, 0.20), (0.46, 0.48, 0.49)
BASE, STOREY, LEDGE, ROOF = 3.1, 3.3, 9.9, 13.0  # three floors of flats over a stone floor; the lidar's roof is at 13.3


@dataclass(frozen=True)
class Bay:
    """One stretch of a front, up to `to` metres from its left end. high: another colour for the top floor."""
    to: float
    low: tuple
    high: tuple | None = None
    top: tuple | None = (14.1, 14.1)  # height of the roof's edge at the left and right end
    eave: float = 0.0
    balcony: bool = False


# The track side, south to north. Widths come from the northbound Cab Cam at 6:46.3 to 6:46.6 by perspective, good to about 1 m.
SOUTH_TRACK = [Bay(12, GOLD), Bay(17.5, PALE, top=None), Bay(22, GOLD, PALE, None), Bay(29.5, GOLD, PALE, (13.7, 13.7)),
               Bay(34, GOLD, PALE, None), Bay(37.5, PALE, top=None), Bay(40.5, GOLD), Bay(46.5, PALE, top=(14.6, 14.6)), Bay(99, GOLD)]
SOUTH_ROOFS = [(12, 22, 16.0, 14.1), (29.5, 37.5, 14.1, 16.0)]  # two roofs that tilt towards each other: from, to, height there
NORTH_TRACK = [Bay(19.5, OLIVE, PALE, (15.2, 15.2), 0.9), Bay(25.5, CREAM, balcony=True), Bay(99, OLIVE, PALE, (15.2, 15.2), 0.9)]
NORTH_END = [Bay(8, CREAM), Bay(12, BLUE, balcony=True), Bay(26, OLIVE, PALE, (15.2, 15.2), 0.9), Bay(30, BLUE, balcony=True), Bay(99, CREAM)]
NORTH_CORNER = [Bay(9.7, BLUE), Bay(99, CREAM)]
PLAZA_FRONT = [Bay(4, PALE), Bay(8.5, RED, balcony=True), Bay(14, PALE, top=(13.8, 15.0), eave=0.7), Bay(23.5, RED, PALE, (13.6, 13.6)),
               Bay(99, PALE, top=(14.0, 16.4), eave=0.8, balcony=True)]


def ordinary(length: float, strong: tuple, pale: tuple) -> list[Bay]:
    """A front no photo shows whole: the same three kinds of bay in turn, and short walls left plain. ASSUMED."""
    if length < 6:
        return [Bay(99, pale, top=(13.8, 13.8))]
    n = max(1, round(length / 8))
    kinds = [dict(low=pale, top=(13.8, 15.2), eave=0.7), dict(low=strong, high=pale, top=(13.6, 13.6)), dict(low=strong, balcony=True)]
    return [Bay(to=length * (k + 1) / n, **kinds[k % 3]) for k in range(n)]


@landmark("plaza_apartments", refs=["https://www.rentable.co/el-cerrito-ca/512-el-cerrito-plz"], near_m=450, show_m=3000)
def plaza_apartments(m: Model) -> None:
    """Metro 510, two blocks of flats right beside the track: gold and red one with roofs that tilt up and down,
    then a cream and olive one with blue corners and wide flat eaves."""
    south, north = part(m, "w677381418"), part(m, "w677381415")
    # the lidar shows a yard open to the south that the map's outline leaves out
    yard = turned([(-30.5, -39.5), (-30.5, -19.5), (-24.5, -19.5), (-24.5, -39.5)], 21.3)
    south = np.vstack([south[:16], yard, south[16:]])
    well = turned([(4, -33), (9.5, -33), (9.5, -13), (4, -13)], 21.3)
    for ring, strong, pale, holes in ((south, GOLD, PALE, [well]), (north, OLIVE, CREAM, [])):
        for p, q in sides(ring):
            w = Wall(m, p, q)
            to_track = w.n @ (0.91, 0.42) > 0.9
            if ring is south:
                known = SOUTH_TRACK if to_track and w.length > 40 else PLAZA_FRONT if 30 < w.length < 32 else None
                strong = RED if (p + q)[0] < -40 else GOLD  # the wing by the shops is red, the rest gold
            else:
                known = NORTH_END if w.length > 36 and not to_track else (NORTH_TRACK if w.length > 40 else NORTH_CORNER) if to_track and w.length > 10 else None
            _metro_wall(w, known or ordinary(w.length, strong, pale))
            for u0, u1, left, right in SOUTH_ROOFS if known is SOUTH_TRACK else ():
                crown(w, u0, u1, ROOF, left, right, 6.0, PALE, 0.8)
        m.flat(ring, ROOF, FLAT_ROOF, holes=holes)
        m.roof_bits(ring, ROOF, 30, holes=holes)
    for p, q in sides(well):
        m.panel(q, p, 4.3, ROOF, PALE)
    m.flat(well, 4.3, GRAVEL)
    for court in (yard, box_at(-6.2, 19.7, 31.4, 43.8, 27.6)):  # open on one side, so the car park below needs a wall
        m.block(court, -SINK_M, 4.3, STONE, top_rgb=GRAVEL)
    _metro_tower(m, box_at(-23.6, -16.5, -45.6, -36.0, 21.3), 13.9, 2.7, True)
    _metro_tower(m, box_at(15.2, 22.0, 9.0, 16.0, 27.6), 16.4, 1.6, False)


def _metro_wall(w: Wall, bays: list[Bay]) -> None:
    for left, bay in zip([0.0, *(b.to for b in bays)], bays):
        if min(bay.to, w.length) - left > 0.3:
            _metro_bay(w, bay, left, min(bay.to, w.length))


def _metro_bay(w: Wall, bay: Bay, u0: float, u1: float) -> None:
    m, wide = w.m, u1 - u0
    glass = dict(glass=(0.07, 0.10, 0.12), frame=(0.07, 0.065, 0.06), depth=0.9 if bay.balcony else 0.12, split=1.0)
    low = Look(bay.low, **glass)
    foot = Look(STONE if bay.low in (PALE, CREAM) else bay.low, (0.03, 0.03, 0.03), DARK_STEEL, depth=0.2, blinds=0, lamps=0, bars=0)
    gaps = [] if wide < (1.6 if m.near else 5.0) else [((u0 + u1) / 2 - min(1.7, wide * 0.36), (u0 + u1) / 2 + min(1.7, wide * 0.36))] if bay.balcony else openings(m, u0, u1)
    w.draw(-SINK_M, BASE, [(0.7, 2.4, gaps)] if wide > 4 and m.near else [], foot, u0, u1)
    rows = storeys(BASE, STOREY, 3, 0.5 if bay.balcony else 0.85, 2.6, gaps)
    if bay.high:
        w.draw(BASE, LEDGE, rows[:2], low, u0, u1)
        w.draw(LEDGE, ROOF, rows[2:], Look(bay.high, **glass), u0, u1)
        if m.near:
            w.proud(u0, u1, LEDGE - 0.15, LEDGE + 0.15, 0.22, WHITE)
    else:
        w.draw(BASE, ROOF, rows, low, u0, u1)
    if bay.top is None:
        return
    flat_eave = bay.eave > 0.85 and bay.top[0] == bay.top[1]
    crown(w, u0, u1, ROOF, *bay.top, min(6.0, max(0.4, wide)) if bay.eave else 0.4, FRIEZE if flat_eave else bay.high or bay.low, bay.eave if wide > 3 else 0.0)
    if not m.near:
        return
    if flat_eave:  # the dark line of sunshade over the top windows
        w.proud(u0, u1, ROOF - 0.4, ROOF - 0.15, 0.35, DARK_STEEL)
    for a, b in gaps if bay.balcony else ():
        for k in range(3):
            z = BASE + k * STOREY
            w.proud(a - 0.3, b + 0.3, z - 0.1, z + 0.15, 1.1, DARK_STEEL)
            w.proud(a - 0.3, b + 0.3, z + 0.25, z + 1.15, 1.1, (0.10, 0.10, 0.10))
    if bay.high and bay.low in (GOLD, RED):  # steel canopies over two of the windows
        for u in (u0 + wide * 0.18, u1 - wide * 0.18):
            w.proud(u - 1.1, u + 1.1, LEDGE - 0.95, LEDGE - 0.8, 1.1, DARK_STEEL)


def _metro_tower(m: Model, ring, top: float, wide: float, entrance: bool) -> None:
    """The entrance tower on the south side with its crown of ribbed grey metal, or the other block's stair tower with a flat lid."""
    look = Look(PALE if entrance else CREAM, (0.10, 0.17, 0.22), WHITE, depth=0.12, split=0.9)
    for i, (p, q) in enumerate(sides(ring)):
        w = Wall(m, p, q)
        gaps = [(w.length / 2 - wide / 2, w.length / 2 + wide / 2)] if i < 2 else []
        w.draw(-SINK_M, top, [] if not m.near else [(0.3, 2.7, gaps), (3.6, 6.6, gaps), (7.4, 10.0, gaps), (10.6, top - 0.9, gaps)], look)
        if entrance and i == 0 and m.near:
            w.proud(0.3, w.length, 3.0, 3.25, 2.6, DARK_STEEL)
    m.flat(ring, top, FLAT_ROOF)
    m.block(inset(ring, 0.8 if entrance else -0.9), top, top + (2.7 if entrance else 0.3), FRIEZE, under=True)


# ------------------------------------------------------------------ Evelyn Avenue
NAVY, SLATE, CHALK = (0.032, 0.075, 0.15), (0.17, 0.21, 0.28), (0.62, 0.63, 0.63)


@landmark("evelyn_apartments", refs=["https://www.openstreetmap.org/way/227093723", "https://www.openstreetmap.org/relation/3017730"], near_m=450, show_m=2500)
def evelyn_apartments(m: Model) -> None:
    """Two 1960s blocks of flats in Albany: one white to the south and slate blue to the track with a pale roof edge, the
    next navy blue. Long window strips, off the Cab Cam at 6:45.7 north and 0:45.5 south. Street sides ASSUMED."""
    ring, first, storey = part(m, "w227093723"), 2.5, 3.0
    for i, (p, q) in enumerate(sides(ring)):
        w = Wall(m, p, q)
        south, track = w.n[1] < -0.8, w.n[0] > 0.8
        look = Look(CHALK if south or w.n[0] < -0.8 else SLATE, frame=WHITE, depth=0.1)
        if i in (14, 17, 19):  # columns of balconies in deep shade
            _shaded_balconies(w, first, storey, look, [(12.6, 16.6)] if i == 14 else [(0.3, w.length - 0.3)])
            continue
        blank = w.length < 3 or (south and i != 2 and w.length < 15)
        w.draw(-SINK_M, 11.5, storeys(first, storey, 3, 1.1, 2.4, [] if blank else openings(m, 0.4, w.length - 0.4, 3.2 if track else 2.2, 4.6)), look)
    m.block(inset(ring, -0.45), 11.5, 11.85, (0.66, 0.67, 0.67), top_rgb=(0.50, 0.50, 0.49), under=True)
    m.box((4, -18, 11.85), (6, 4, 1.3), (0.4, 0.4, 0.4), turn_deg=14, under=False)
    turn = 13.85  # the navy block: a tall wing along the track, a lower one round a yard
    tall = turned([(10, -1.2), (25.3, -1.2), (25.3, 34.1), (10, 34.1), (10, 19.9), (15.1, 19.9), (15.1, 8.6), (10, 8.6)], turn)
    low = turned([(-28.6, -1.2), (10, -1.2), (10, 8.6), (-16.2, 8.6), (-16.2, 16.5), (-4, 16.5), (-4, 19.9), (10, 19.9), (10, 34.1), (-6.6, 34.1), (-6.6, 29.9), (-28.6, 29.9)], turn)
    for ring, roof, floors in ((tall, 11.3, 3), (low, 8.1, 2)):
        for p, q in sides(ring):
            w = Wall(m, p, q)
            rows = storeys(first, (roof - first) / floors, floors, 1.05, 2.35, openings(m, 0.8, w.length - 0.8, 3.6, 5.6) if w.length > 6 else [])
            w.draw(-SINK_M, roof, rows, Look(NAVY, frame=WHITE, depth=0.1))
            for low_z, _, gaps in rows if m.near else ():
                for a, b in gaps:  # the pale sills draw thin white lines along the wall
                    w.proud(a - 0.1, b + 0.1, low_z - 0.1, low_z, 0.12, CHALK)
        m.block(inset(ring, -0.35), roof, roof + 0.4, (0.10, 0.11, 0.12), top_rgb=FLAT_ROOF, under=True)


def _shaded_balconies(w: Wall, first, storey, look: Look, gaps) -> None:
    deep = Look(look.wall, (0.03, 0.035, 0.045), DARK_STEEL, depth=1.3, blinds=0.05, lamps=0)
    w.draw(-SINK_M, 11.5, storeys(first, storey, 3, 0.1, 2.6, gaps), deep)
    for a, b in gaps if w.m.near else ():
        for k in range(3):
            w.proud(a, b, first + k * storey + 0.1, first + k * storey + 1.1, 0.06, mix(look.wall, (0, 0, 0), 0.35))


# ------------------------------------------------------------------ El Cerrito Plaza
BUFF, BRICK, STUCCO = (0.50, 0.43, 0.37), (0.20, 0.06, 0.04), (0.58, 0.56, 0.50)
PEACH, AWNING = (0.38, 0.19, 0.10), (0.02, 0.06, 0.20)
# Each roof against the car park's asphalt beside it in the aerial photo (USGS), brought to the asphalt's tone in the game.
ROSS_ROOF, LUCKY_ROOF = (0.21, 0.207, 0.20), (0.14, 0.138, 0.133)
ROSS_BLUE, LUCKY_RED = (0.0, 0.10, 0.32), (0.36, 0.01, 0.02)


@landmark("el_cerrito_plaza", refs=["https://www.regencycenters.com/property/detail/176/El-Cerrito-Plaza",
                                    "https://en.wikipedia.org/wiki/El_Cerrito_Plaza_(shopping_center)"], near_m=500, show_m=3000)
def el_cerrito_plaza(m: Model) -> None:
    """The shopping centre's long flat roofs. The train passes its back: buff walls, two brick corner blocks with pointed metal
    roofs, and Ross's raised corner with a blue sign towards the station. Lucky's arch and the awnings face the car park."""
    lucky, ross = part(m, "w24206464"), part(m, "w24206465")
    _lucky(m, lucky)
    _ross(m, ross)
    for osm, front in (("w30878051", 6), ("w30878050", 0)):
        ring, roof = part(m, osm), 5.8 if osm == "w30878051" else 6.7
        for i, (p, q) in enumerate(sides(ring)):
            w = Wall(m, p, q)
            if i == front:
                _shop_row(w, roof)
            else:
                w.draw(-SINK_M, roof + 0.6, [(0, 2.6, even(w.length, max(1, round(w.length / 14)), 1.4))] if w.length > 20 else [],
                       Look(BUFF, (0.16, 0.15, 0.14), BUFF, bars=0, blinds=0, lamps=0))
        _shop_roof(m, ring, roof, roof + 0.6, 7)


def _shop_roof(m: Model, ring, roof, top, count, rgb=ROSS_ROOF) -> None:
    m.flat(ring, roof, rgb)
    rim(m, ring, roof, top, WHITE, 0.4)
    if m.near:
        m.roof_bits(ring, roof, 4 * count)


def _lucky(m: Model, ring) -> None:
    turn, roof, top = 21.64, 8.4, 9.2
    ring = ring[[*range(17), 20, 21]]  # without the two corner blocks, which _brick_corner draws
    for i, (p, q) in enumerate(sides(ring)):
        w = Wall(m, p, q)
        west = w.n[0] < -0.8
        rows = {7: [(0.5, 3.3, openings(m, 0, w.length, 3.6, 4.9))], 14: [(0.1, 3.4, even(w.length, 5, 3.2))],
                15: [(5.0, 6.1, [(u, u + 1.5) for u in np.arange(2.5, 13, 1.9)])]}  # the last is a strip of louvres high in the back wall
        w.draw(-SINK_M, top, rows.get(i, []), Look(PEACH if west else BUFF, DARK_GLASS if west else (0.10, 0.09, 0.085), (0.03, 0.07, 0.16) if west else BUFF, blinds=0, lamps=0))
    _shop_roof(m, ring, roof, top, 12, LUCKY_ROOF)
    _brick_corner(m, box_at(62.3, 72.6, 27.4, 38.4, turn))
    _brick_corner(m, box_at(62.3, 72.6, 76.8, 88.9, turn))
    for v0, v1 in ((63.0, 75.4), (4.6, 18.8)):  # the taller ends of the arcade
        m.block(box_at(-5.2, 1.0, v0, v1, turn), 4.4, 10.8, PEACH, top_rgb=STUCCO, under=True)
        m.block(box_at(-5.6, 1.4, v0 - 0.4, v1 + 0.4, turn), 10.8, 11.3, STUCCO, under=True)
    _lucky_arch(m, Wall(m, *sides(ring)[7]))


def _brick_corner(m: Model, ring) -> None:
    """Brick over a buff foot, a pale band, a green-glazed window and a pointed metal roof."""
    for p, q in sides(ring):
        w = Wall(m, p, q)
        mid = w.length / 2
        w.draw(-SINK_M, 3.0, [], Look(mix(BUFF, BRICK, 0.35)))
        w.draw(3.0, 5.3, [(3.2, 4.9, [(mid - 1.8, mid + 1.8)])], Look(BRICK, GREEN_GLASS, WHITE, blinds=0, lamps=0))
        w.patch(0, w.length, 5.3, 5.9, STUCCO)
        w.patch(0, w.length, 5.9, 8.9, BRICK)
    m.block(inset(ring, -0.5), 8.9, 9.5, STUCCO, under=True)
    m.skin(inset(ring, 0.4), 9.5, 12.0, (0.50, 0.52, 0.53), top=ring.mean(0) + (ring - ring.mean(0)) * 0.03)


def _lucky_arch(m: Model, w: Wall) -> None:
    mid, half, spring, peak, out = 24.7, 7.5, 9.6, 12.2, 1.3
    arc = [(mid + half * np.cos(t), spring + (peak - spring) * np.sin(t)) for t in np.linspace(0, np.pi, 13)]
    m.quad("matte", [(*w.at(mid - half, out), 0), (*w.at(mid + half, out), 0), *[(*w.at(u, out), z) for u, z in arc]], PEACH)
    for (u0, z0), (u1, z1) in zip([(mid + half, -1.0), *arc], [*arc, (mid - half, -1.0)]):  # the thickness of the arch
        m.quad("matte", [(*w.at(u, far), z) for u, far, z in ((u0, out + 0.25, z0), (u0, -1.2, z0), (u1, -1.2, z1), (u1, out + 0.25, z1))], STUCCO)
    m.quad("matte", [(*w.at(u, -1.2), z) for u, z in [(mid + half, 8), (mid - half, 8), *arc[::-1]]], STUCCO)
    m.sign("LUCKY", (*w.at(mid, out + 0.15), 9.3), np.degrees(np.arctan2(w.n[1], w.n[0])), 1.7, LUCKY_RED)
    for u0, u1 in openings(m, 0, w.length, 3.8, 4.9) if m.near else ():
        if u1 < mid - half or u0 > mid + half:
            _awning(w, u0, u1, 4.4, 3.3, AWNING)


def _awning(w: Wall, u0, u1, high, low, rgb) -> None:
    """A sloping cloth or metal awning, seen from above and from below."""
    corners = [(*w.at(u0), high), (*w.at(u0, 1.5), low), (*w.at(u1, 1.5), low), (*w.at(u1), high)]
    w.m.quad("matte", corners, rgb)
    w.m.quad("matte", corners[::-1], mix(rgb, (0, 0, 0), 0.4))


def _ross(m: Model, ring) -> None:
    turn, roof, top = 21.1, 7.8, 8.5
    small = [(u, u + 1.3) for u in (4.0, 9.5, 24.5, 29.0)]  # square windows high in the back wall, off the Cab Cam at 6:47.4
    for i, (p, q) in enumerate(sides(ring)):
        w = Wall(m, p, q)
        rows = {4: [(2.2, 3.2, small[:2]), (4.9, 5.9, small)], 10: [(0.5, 3.4, openings(m, 0, w.length, 4.2, 5.5))]}
        w.draw(-SINK_M, top, rows.get(i, []), Look(STUCCO, (0.07, 0.10, 0.07), WHITE, blinds=0, lamps=0))
    _shop_roof(m, ring, roof, top, 6)
    corner = turned([(42, 131.2), (56.0, 131.2), (56.9, 132.2), (50.2, 139.7), (42, 139.4)], turn)
    front = box_at(-4.4, 3.0, 95.4, 124.5, turn)
    for block, high in ((inset(corner, -0.12), 11.2), (inset(front, -0.12), 12.6)):
        m.block(block, 5.0, high, STUCCO, under=True)
        m.block(inset(block, -0.35), high, high + 0.5, mix(STUCCO, (0, 0, 0), 0.3), top_rgb=STUCCO, under=True)
    m.sign("ROSS", (*turned([(45.4, 139.85)], turn)[0], 9.6), turn + 90, 1.5, ROSS_BLUE, width=5.6)
    for text, z, tall in (("ROSS", 10.4, 2.2), ("DRESS FOR LESS", 7.9, 1.2)):
        m.sign(text, (*turned([(-4.65, 110)], turn)[0], z), turn + 180, tall, ROSS_BLUE)


def _shop_row(w: Wall, roof: float) -> None:
    """Small shops side by side: piers with coloured caps, awnings and parapets of different heights. Their order is ASSUMED."""
    m, n = w.m, max(2, round(w.length / 9.5))
    walls, cloths = (STUCCO, BRICK, PEACH, STUCCO), ((0.02, 0.10, 0.18), (0.22, 0.02, 0.02), (0.02, 0.16, 0.07), (0.50, 0.44, 0.30))
    for k in range(n):
        u0, u1, rgb = w.length * k / n, w.length * (k + 1) / n, walls[k % 4]
        w.draw(-SINK_M, roof, [(0.4, 3.2, openings(m, u0 + 0.8, u1 - 0.8, 3.4, 4.0))], Look(rgb, frame=DARK_STEEL, blinds=0), u0, u1)
        high = roof + (0.9, 2.2, 1.5, 1.0)[k % 4]
        crown(w, u0, u1, roof, high, high, 0.8, rgb)
        w.proud(u0 - 0.5, u0 + 0.5, 0, roof + 1.9, 0.5, STUCCO)
        w.proud(u0 - 0.6, u0 + 0.6, roof + 1.9, roof + 2.8, 0.6, (0.04, 0.10, 0.14))
        if m.near:
            _awning(w, u0 + 0.9, u1 - 0.9, 4.4, 3.3, cloths[k % 4])


# ------------------------------------------------------------------ El Cerrito City Hall
TERRACOTTA, SANDSTONE, SAGE = (0.33, 0.085, 0.035), (0.50, 0.42, 0.33), (0.16, 0.20, 0.16)


@landmark("el_cerrito_city_hall", refs=["https://willisconstruction.com/el-cerrito-city-hall/"], near_m=450, show_m=3000)
def el_cerrito_city_hall(m: Model) -> None:
    """City Hall, 2009: terracotta gables over sandstone, and a glazed green lantern with a wide flat lid, which shows over the
    trees from the train. Where each window comes is ASSUMED; the builder's pictures show two of the fronts."""
    turn = 28.74
    west, middle, east = box_at(-22.8, -4.3, -15.7, 8.3, turn), box_at(-4.3, 5.6, -7.4, 8.3, turn), box_at(5.6, 23.6, -7.5, 15.2, turn)
    grey = (0.30, 0.31, 0.31)
    # each wing: outline, gable ends (two wall numbers) and their tops as (share along the wall, height)
    steps = [(0, 8.7), (0.34, 10.9), (0.34, 12.9), (0.62, 12.9), (0.62, 11.1), (1, 8.7)]
    _gabled(m, west, (0, 2), steps, 8.7, 0.5, 12.0, grey)
    _gabled(m, east, (1, 3), [(0, 3.8), (0.68, 9.4), (1, 5.2)], 3.8, 0.68, 9.2, grey)
    for i, (p, q) in enumerate(sides(middle)):  # tall glass to the north and south, plain where the wings join it
        w = Wall(m, p, q)
        w.draw(-SINK_M, 10.6, [(0.3, 9.4, [] if i % 2 else even(w.length, 3, 2.8))], Look(TERRACOTTA, (0.06, 0.12, 0.13), SAGE, split=1.4, blinds=0, lamps=0))
    m.flat(middle, 10.6, grey)
    tower = box_at(1.0, 9.6, -2.2, 7.4, turn)
    m.skin(tower, 4, 12.3, TERRACOTTA)
    for p, q in sides(tower):
        w = Wall(m, p, q)
        w.draw(12.3, 14.7, [(12.6, 14.5, even(w.length, 3, w.length / 3 - 0.3))], Look(SAGE, (0.05, 0.16, 0.15), SAGE, depth=0.12, split=1.0, blinds=0, lamps=0))
    m.block(inset(tower, -1.2), 14.7, 15.2, SAGE, top_rgb=(0.28, 0.32, 0.30), under=True)


def _gabled(m: Model, ring, ends, profile, eave, share, peak, roof_rgb) -> None:
    """A wing with two gable ends: sandstone to the first floor, terracotta above, and two roof slopes between the ends."""
    walls = sides(ring)
    for i, (p, q) in enumerate(walls):
        w = Wall(m, p, q)
        tops = profile if i == ends[0] else [(1 - s, z) for s, z in profile[::-1]]
        floor = 4.2 if i not in ends or eave > 5 else 3.0
        high = eave if i in ends or eave > 5 else (5.2 if i == 2 else 3.8)
        stone = floor if i in ends or high > floor + 1 else high
        w.draw(-SINK_M, stone, [(0.8, stone - 0.6, openings(m, 1, w.length - 1, 1.9, 4.2))], Look(SANDSTONE, GREEN_GLASS, SAGE, blinds=0))
        if high > floor + 1:
            w.draw(floor, high, [(floor + 1.0, floor + 3.2, openings(m, 1, w.length - 1, 1.6, 4.2))], Look(TERRACOTTA, (0.05, 0.09, 0.12), SAGE, blinds=0))
        if i in ends:
            low = high if eave > 5 else stone
            for (s0, z0), (s1, z1) in zip(tops, tops[1:]):  # in upright slices, both faces, for it stands above the roof
                slab = [(*w.at(s * w.length), z) for s, z in ((s0, low), (s1, low), (s1, z1 + 0.01), (s0, z0 + 0.01))]
                for face in (slab, slab[::-1]) if s1 > s0 else ():
                    m.quad("matte", face, TERRACOTTA)
    a, b = walls[ends[0]], walls[ends[1]]
    r0, r1, z0, z1 = a[0] + (a[1] - a[0]) * share, b[1] + (b[0] - b[1]) * share, profile[0][1], profile[-1][1]
    m.quad("matte", [(*a[1], z1), (*b[0], z1), (*r1, peak), (*r0, peak)], roof_rgb)
    m.quad("matte", [(*r0, peak), (*r1, peak), (*b[1], z0), (*a[0], z0)], roof_rgb)


if __name__ == "__main__":
    main("east")
