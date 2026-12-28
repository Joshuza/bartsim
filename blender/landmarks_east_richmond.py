"""Landmarks beside the Red Line from El Cerrito del Norte to Richmond, after the real buildings.

Build one, with pictures to judge it by (the small queue runs one Blender at a time):
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \\
      --python blender/landmarks_east_richmond.py -- del_norte_place --shots data/landmarks/shots

These buildings stand at an angle to the map, so each is laid out on its own square grid, turned into place by
spun(): u runs away from the building's middle toward its east side, v toward its north side, both in metres.
Heights come from the lidar. Shapes and colours come from the two Cab Cam ride films and the pages in refs.
Strong colours are painted at about 0.6 of their real strength, because the sim's daylight deepens them.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_faces import DARK_STEEL, Look, Wall, even, rim, sides, storeys  # noqa: E402
from landmark_kit import CONCRETE, DARK_GLASS, GRAVEL, SINK_M, WHITE, Model, inset, landmark, main, mix  # noqa: E402

COMMONS = "https://commons.wikimedia.org/wiki/File:"
DARK = (0.022, 0.022, 0.024)           # the inside of a car park, seen from the sunlight
RED_ROOF, BLUE = (0.30, 0.11, 0.095), (0.018, 0.072, 0.135)  # a dull brick red in the Cab Cam at 7:12
SHELTER_RED = (0.33, 0.085, 0.055)
PALE_WALL, GREY = (0.62, 0.63, 0.64), (0.27, 0.28, 0.285)
PALE_BLUE = (0.34, 0.41, 0.46)


def spun(turn_deg: float):
    """A way to write spots on a building's own grid, which is turned this far anticlockwise from the map."""
    c, s = math.cos(math.radians(turn_deg)), math.sin(math.radians(turn_deg))
    return lambda u, v: np.array([u * c - v * s, u * s + v * c])


def ring_of(at, u0, u1, v0, v1) -> np.ndarray:
    """A rectangle on that grid. Its walls come in the order south, east, north, west."""
    return np.array([at(u0, v0), at(u1, v0), at(u1, v1), at(u0, v1)])


def hip_roof(m: Model, ring, eave: float, rise: float, run: float, rgb, over: float = 0.5) -> np.ndarray:
    """Four slopes that climb `rise` over `run` metres in from the eaves, with a white gutter. Close up they get the
    raised seams of a metal roof. Returns the outline of their top edge, which is left open."""
    outer = inset(ring, -over)
    top = inset(outer, run)
    m.skin(outer, eave - 0.3, eave, WHITE)
    m.flat(outer, eave - 0.3, WHITE, down=True)
    m.skin(outer, eave, eave + rise, rgb, top=top)
    for i in range(4 if m.near else 0):
        a, b, c, d = outer[i], outer[(i + 1) % 4], top[(i + 1) % 4], top[i]
        along = (b - a) / np.hypot(*(b - a))
        for t in np.arange(1.2, np.hypot(*(b - a)), 1.2) / np.hypot(*(b - a)):
            low, high = a + (b - a) * t, d + (c - d) * t
            w = along * 0.05
            m.quad("matte", [(*(low - w), eave + 0.05), (*(low + w), eave + 0.05), (*(high + w), eave + rise + 0.05),
                             (*(high - w), eave + rise + 0.05)], mix(rgb, (0, 0, 0), 0.28))
    return top


def gablet(m: Model, w: Wall, u: float, wide: float, eave: float, high: float, back: float, rgb, roof=RED_ROOF) -> None:
    """A little gable standing on the eaves over one bay. Its ridge runs `back` metres into the roof behind."""
    left, right, top, rear = w.at(u - wide / 2, 0.62), w.at(u + wide / 2, 0.62), w.at(u, 0.62), w.at(u, -back)
    z0, z1 = eave - 0.35, eave + high
    m.quad("matte", [(*left, z0), (*right, z0), (*top, z1)], rgb)
    m.quad("matte", [(*left, z0), (*top, z1), (*rear, z1)], roof)
    m.quad("matte", [(*right, z0), (*rear, z1), (*top, z1)], roof)
    if m.near:
        for end in (left, right):
            m.beam((*end, z0), (*top, z1), 0.22, WHITE, "matte")


def trimmed(w: Wall, z0: float, z1: float, rows, look: Look, trim=PALE_WALL, u0: float = 0.0, u1: float | None = None) -> None:
    """Wall.draw, with a flat pale frame painted round every window and one upright bar in it."""
    w.draw(z0, z1, rows, look, u0, u1)
    for low, high, gaps in rows if w.m.near else ():
        for a, b in gaps:
            for box in ((a - 0.15, b + 0.15, low - 0.15, low), (a - 0.15, b + 0.15, high, high + 0.15), (a - 0.15, a, low, high), (b, b + 0.15, low, high)):
                w.patch(*box, trim, out=0.03)
            if b - a > 1.0:
                w.patch((a + b) / 2 - 0.04, (a + b) / 2 + 0.04, low, high, trim, out=0.04 - look.depth)


# ------------------------------------------------------------------ El Cerrito del Norte

# What fills a bay four storeys high: (share of the bay it takes, sill, head), both above the floor in metres.
OPENINGS = {"window": (0.40, 0.85, 2.35), "small": (0.18, 1.1, 2.0), "balcony": (0.74, 0.15, 2.5)}
STREET = [(BLUE, 5, "window"), (GREY, 4, "window"), (GREY, 5, "balcony", 1), (GREY, 4, "window"), (GREY, 5, "balcony", 1),
          (PALE_WALL, 4, "small"), (BLUE, 5, "window")]
GARDEN = [(PALE_WALL, 4, "small"), (PALE_WALL, 4.5, "window"), (PALE_WALL, 5, "balcony"), (PALE_WALL, 4, "window"), (PALE_WALL, 5, "balcony"),
          (PALE_WALL, 4, "window"), (PALE_WALL, 4, "small"), (GREY, 5, "balcony", 1), (BLUE, 5, "window")]
TRACK_LONG = [(PALE_WALL, 3.4, ""), (PALE_WALL, 3.6, "window"), (PALE_WALL, 5, "balcony"), (PALE_BLUE, 1.5, ""), (BLUE, 5, "balcony"),
              (PALE_BLUE, 4, "window"), (PALE_WALL, 5, "balcony"), (PALE_WALL, 5.5, "")]
TRACK_SHORT = [(PALE_WALL, 4, "balcony"), (PALE_WALL, 4, "window", 1), (PALE_WALL, 4, "balcony"), (PALE_WALL, 4, "window", 1), (PALE_WALL, 4, "window"),
               (PALE_WALL, 6, "")]
SOUTH_END = [(PALE_WALL, 5.5, "balcony"), (GREY, 5, "window"), (GREY, 5, "balcony", 1), (GREY, 3, ""), (BLUE, 5.5, "balcony", 1), (PALE_BLUE, 5, "window"),
             (PALE_WALL, 5, ""), (PALE_WALL, 4.5, "window"), (PALE_WALL, 5, "")]
MANSARD = (2.9, 2.9)  # the red slopes climb this much over this much (lidar)


@landmark("del_norte_place", refs=["https://www.rentable.co/el-cerrito-ca/del-norte-place-apartment-homes"], near_m=450, show_m=3000)
def del_norte_place(m: Model) -> None:
    """Four blocks of flats in white, grey and blue round small courtyards, with red metal slopes round flat roofs. Their
    track sides and the south end are drawn bay by bay from the Cab Cam (7:11 to 7:13 north); the two northern blocks
    stand behind trees there, so their track sides are ASSUMED like the others."""
    at, up = spun(28), m.site.up
    blocks = [  # the block's rectangle, its courtyard, the ground (lidar), then its south, east, north and west walls
        ((-31.5, 12, -77.5, -49.5), (-16, 1, -67, -61), 18.2, SOUTH_END, TRACK_SHORT, GARDEN, STREET),
        ((-11.5, 33.5, -42, -9), (3, 21.5, -29, -21.5), 18.8, GARDEN[::-1], TRACK_LONG, GARDEN, STREET),
        ((-12.5, 33, 1.5, 34.5), (2, 20.5, 14, 21.5), 19.5, GARDEN[::-1], TRACK_LONG, GARDEN, STREET),
        ((-32.5, 11.5, 41, 74.5), (-18.5, 0, 55, 62.5), 20.0, GARDEN[::-1], TRACK_LONG, GARDEN, STREET)]
    for k, (box, yard, ground, *walls) in enumerate(blocks):
        base = up(ground)
        _flats(m, ring_of(at, *box), ring_of(at, *yard), base, walls)
        u0, u1, v0, v1 = box
        _corner_tower(m, ring_of(at, u1 - 6.0, u1 + 0.6, v1 - 6.2, v1 + 0.6), base, BLUE if k == 0 else PALE_WALL)
        for u, v, wide in ((u1 - 1.8, v0 + 0.6 * (v1 - v0), 2.3), (u0 + 11, v0 + 2.6, 1.7), (u0 + 17, v0 + 2.6, 1.7), (u0 + 3, v1 - 9, 1.7)):
            _chimney(m, ring_of(at, u - wide / 2, u + wide / 2, v - wide / 2, v + wide / 2), base + 12.4, base + (16.4 if wide > 2 else 15.5))
        if k:  # a blue box with a red cap hangs on the garden wall, at the corner nearest the track
            _oriel(m, Wall(m, at(u0, v0), at(u1, v0)), u1 - u0 - 4.4, base)
    hut = ring_of(at, 1, 11, -7.6, -0.4)  # the residents' room between the two middle blocks
    m.skin(hut, -SINK_M, up(18.8) + 3.1, PALE_WALL)
    hip_roof(m, hut, up(18.8) + 3.1, 2.3, 4.0, RED_ROOF)


def _flats(m: Model, ring, yard, base: float, walls) -> None:
    """One block: four painted walls, the courtyard, and the red slopes with the flat roof hidden behind them."""
    eave = base + 4 * 2.95
    m.skin(ring, base - SINK_M, base, GREY)
    for (p, q), bays in zip(sides(ring), walls):
        _painted_wall(m, Wall(m, p, q), bays, base, eave)
    top = hip_roof(m, ring, eave, *MANSARD, RED_ROOF)
    _inner_drop(m, top, eave + 0.3, eave + MANSARD[0])
    m.flat(top, eave + 0.3, GRAVEL, holes=[yard])
    m.roof_bits(top, eave + 0.3, 24, holes=[yard])
    _inner_drop(m, yard, base, eave + 0.3)
    for k in range(4 if m.near else 0):  # the open walkways round the courtyard
        for p, q in sides(yard):
            m.panel(q, p, base + 2.95 * k + 1.1, base + 2.95 * k + 2.6, (0.10, 0.105, 0.11), out=0.02)


def _inner_drop(m: Model, ring, z0: float, z1: float) -> None:
    """Walls that face into an outline: a courtyard, or the back of a roof's edge."""
    for p, q in sides(ring):
        m.panel(q, p, z0, z1, PALE_WALL)


def _painted_wall(m: Model, w: Wall, bays, base: float, eave: float) -> None:
    """A wall of upright bays, left to right: (colour, width, what is in it, 1 for a small gable on top)."""
    grow, u, free = w.length / sum(b[1] for b in bays), 0.0, []
    merged = 1 if m.near else 2  # from far away one window stands for two storeys
    storey = (eave - base) / 4 * merged
    for colour, wide, kind, *gable in bays:
        u1 = u + wide * grow
        rows = []
        if kind:
            share, sill, head = OPENINGS[kind]
            half = (u1 - u) * share / 2
            rows = storeys(base, storey, 4 // merged, sill * merged, head * merged, [((u + u1) / 2 - half, (u + u1) / 2 + half)])
        if kind == "balcony":
            w.draw(base, eave, rows, Look(colour, (0.03, 0.034, 0.038), depth=1.3, bars=0, blinds=0.08, lamps=0.02), u, u1)
            for low, _, gaps in rows if m.near else ():
                _railing(w, *gaps[0], low)
        else:
            trimmed(w, base, eave, rows, Look(colour, DARK_GLASS, bars=0, depth=0.15), PALE_WALL if colour != PALE_WALL else PALE_BLUE, u, u1)
        if gable:
            gablet(m, w, (u + u1) / 2, u1 - u, eave, 1.9, 1.35, colour)
        clear = (u1 - u) * (1 - (OPENINGS[kind][0] if kind else 0.0)) / 2
        free += [(u + 0.2, u + clear - 0.25), (u1 - clear + 0.25, u1 - 0.2)] if kind else [(u + 0.2, u1 - 0.2)]
        u = u1
    w.fittings(base, eave, storey, PALE_WALL, free)


def _railing(w: Wall, a: float, b: float, floor: float) -> None:
    """A dark balcony rail: two level bars and an upright every 0.6 m."""
    for z in (floor + 0.12, floor + 1.0):
        w.patch(a, b, z, z + 0.06, DARK_STEEL, out=-0.06)
    for u in np.arange(a + 0.3, b - 0.1, 0.6):
        w.patch(u, u + 0.04, floor + 0.15, floor + 1.0, DARK_STEEL, out=-0.06)


def _corner_tower(m: Model, ring, base: float, rgb) -> None:
    """The stair tower at a block's corner nearest the track, a storey taller, under its own red hipped roof."""
    eave = base + 14.0
    m.skin(ring, base - SINK_M, base, rgb)
    for i, (p, q) in enumerate(sides(ring)):
        w = Wall(m, p, q)
        rows = storeys(base, 2.95, 4, 0.9, 2.3, even(w.length, 1, 1.3)) if m.near and i in (1, 2) else []
        trimmed(w, base, eave, rows, Look(rgb, DARK_GLASS, bars=0, depth=0.15), PALE_BLUE if rgb == PALE_WALL else PALE_WALL)
    top = hip_roof(m, ring, eave, 3.1, 3.4, RED_ROOF)
    m.flat(top, eave + 3.1, RED_ROOF)


def _chimney(m: Model, ring, z0: float, z1: float) -> None:
    """A square blue-grey flue with a red hat held clear of it."""
    m.block(ring, z0, z1, PALE_BLUE, top_rgb=RED_ROOF)
    if not m.near:
        return
    hat = inset(ring, -0.3)
    m.flat(hat, z1 + 0.3, RED_ROOF, down=True)
    m.skin(hat, z1 + 0.3, z1 + 0.9, RED_ROOF, top=inset(hat, 0.9))
    m.flat(inset(hat, 0.9), z1 + 0.9, RED_ROOF)


def _oriel(m: Model, w: Wall, u: float, base: float) -> None:
    """The blue box on the third floor, with its own sloping red cap."""
    z0, z1, a, b = base + 4.6, base + 8.0, u, u + 3.2
    w.proud(a, b, z0, z1, 1.2, BLUE)
    low = [w.at(a - 0.2, 0), w.at(a - 0.2, 1.4), w.at(b + 0.2, 1.4), w.at(b + 0.2, 0)]
    high = [w.at(a + 0.5, 0), w.at(a + 0.5, 0.1), w.at(b - 0.5, 0.1), w.at(b - 0.5, 0)]
    for i in range(3):
        m.quad("matte", [(*low[i], z1), (*low[i + 1], z1), (*high[i + 1], z1 + 1.5), (*high[i], z1 + 1.5)], RED_ROOF)


# ------------------------------------------------------------------ the two station car parks

class Deck(Wall):
    """A car park's wall: its openings are dark and deep, with floor and ceiling showing at their edges."""

    def _window(self, u0, u1, z0, z1, look: Look) -> None:
        if not self.m.near:
            self.patch(u0, u1, z0, z1, mix(DARK, look.wall, 0.08))
            return
        a, b, c, d = self.at(u0), self.at(u1), self.at(u1, -look.depth), self.at(u0, -look.depth)
        shade, lip = mix(look.wall, DARK, 0.85), 0.6  # the columns are this deep; behind them all is dim
        self.patch(u0, u1, z0, z1, DARK, out=-look.depth)
        self.m.quad("matte", [(*a, z0), (*b, z0), (*c, z0), (*d, z0)], shade)
        self.m.quad("matte", [(*d, z1), (*c, z1), (*b, z1), (*a, z1)], shade)
        for near, far, rgb in ((0, lip, mix(look.wall, DARK, 0.25)), (lip, look.depth, shade)):
            self.m.panel(self.at(u0, -near), self.at(u0, -far), z0, z1, rgb)
            self.m.panel(self.at(u1, -far), self.at(u1, -near), z0, z1, rgb)


BRICK, EDGE = (0.26, 0.12, 0.085), (0.47, 0.45, 0.41)


@landmark("del_norte_garage", refs=[COMMONS + "Parking_garage_at_El_Cerrito_del_Norte_station,_March_2018.JPG",
                                    COMMONS + "Parking_garage_at_El_Cerrito_del_Norte_station,_October_2012.jpg"], near_m=450, show_m=3000)
def del_norte_garage(m: Model) -> None:
    """The station's own car park: long brick bands between white columns, with a brick stair tower at the corner nearest
    the platforms. Band heights are measured off the March 2018 photo against the lidar's 11.7 m to the top."""
    at = spun(32)
    ring = ring_of(at, -42.5, 42.5, -53, 52.5)
    white = Look(WHITE, depth=3.5)
    m.skin(ring, -SINK_M, 0, CONCRETE)
    for p, q in sides(ring):
        w = Deck(m, p, q)
        n = round(w.length / (6.2 if m.near else 12.4))
        gaps = even(w.length, n, w.length / n - 0.95)
        w.draw(0, 11.7, [(0.1, 3.5, gaps), (5.0, 7.0, gaps), (8.4, 10.2, gaps)], white)
        for low, high in ((3.5, 5.0), (7.0, 8.4), (10.2, 11.7)):  # a concrete lip carries each band of brick
            out = 0.25 if m.near else 0.5
            w.proud(0, w.length, low, low + 0.35, out + 0.05, EDGE)
            w.proud(0, w.length, low + 0.35, high, out, BRICK)
            for z in np.arange(low + 0.55, high - 0.1, 0.2) if m.near else ():
                w.patch(0, w.length, z, z + 0.02, mix(BRICK, WHITE, 0.18), out=out + 0.005)
    m.flat(ring, 10.4, (0.33, 0.32, 0.30))
    _inner_drop(m, inset(ring, 0.1), 10.4, 11.7)
    for box in ((-31, 8, -35, 0), (-8, 21, 0, 34)):  # the middle ramps end in two higher decks (lidar)
        deck = ring_of(at, *box)
        m.skin(deck, 10.4, 12.0, DARK)
        m.skin(deck, 12.0, 13.5, BRICK)
        m.flat(deck, 12.5, (0.33, 0.32, 0.30))
        _inner_drop(m, inset(deck, 0.1), 12.5, 13.5)
    for u in np.arange(-39, 40, 12.4) if m.near else ():  # column heads that stand above the top deck
        for v in (-52, 51.5):
            m.box((*at(u, v), 10.4), (1.0, 1.0, 2.2), WHITE, turn_deg=32, under=False)
    _brick_stairs(m, at)


def _brick_stairs(m: Model, at) -> None:
    """The stair tower: 18.8 m of brick with two tall strips of dark glass toward the track, and a sloping screen
    beside it over the last flight of stairs."""
    tower = ring_of(at, -43.4, -36, 51.5, 58.4)
    for i, (p, q) in enumerate(sides(tower)):
        w = Wall(m, p, q)
        glass = [(1.1, 2.8), (4.1, 5.8)] if i == 3 else []
        w.draw(-SINK_M, 18.8, [(z, z + 3.1, glass) for z in (1.0, 4.4, 7.8, 11.2)], Look(BRICK, (0.05, 0.065, 0.09), DARK_STEEL, bars=0.06, split=9, blinds=0, lamps=0))
        if m.near:
            w.proud(0, w.length, 18.6, 18.85, 0.12, (0.10, 0.07, 0.055))
    m.flat(tower, 18.6, GRAVEL)
    a, b = at(-42.6, 51.5), at(-42.6, 44.5)
    for p, q in ((b, a), (a, b)):  # seen from both sides
        low, high = (11.8, 16.0) if p is b else (16.0, 11.8)
        m.quad("matte", [(*p, 11.7), (*q, 11.7), (*q, high), (*p, low)], (0.17, 0.10, 0.075))


SAND, ROSE, TEAL = (0.47, 0.41, 0.34), (0.43, 0.32, 0.25), (0.035, 0.075, 0.085)
PIERS = [0.4, 8.7, 13.5, 18.3, 23.3, 28.2, 44.2, 49.9, 55.7, 67.0, 73.9]  # metres from the south end, off the 2017 photo


@landmark("richmond_garage", refs=[COMMONS + "Richmond_station_parking_garage_and_bus_bays,_November_2017.jpg"], near_m=600, show_m=3500)
def richmond_garage(m: Model) -> None:
    """The station car park of 2013: sand-coloured walls between rosy piers, three rows of dark openings over a glazed
    ground floor, a blank panel in the middle and a tall lift tower at the north end. Its east side is measured off
    the photo; the other three sides are ASSUMED to repeat the same bays."""
    ring, roof, top = m.site.outline, 18.7, 19.7
    look = Look(SAND, depth=3.0)
    m.skin(ring, -SINK_M, 0, CONCRETE)
    for p, q in sides(ring):
        w = Deck(m, p, q)
        main_side = w.n[0] > 0.9 and w.length > 60
        if main_side:  # the map splits this wall in two near its north end; draw it as one
            w = Deck(m, p, (31.9, 39.6))
        elif w.n[0] > 0.9 and w.length > 8:
            continue
        n = max(1, round(w.length / 8))
        piers = [u * w.length / 74.3 for u in PIERS] if main_side else [min(max(w.length * k / n, 0.4), w.length - 0.4) for k in range(n + 1)]
        bays = [(a + 0.5, b - 0.5) for a, b in zip(piers, piers[1:])] if w.length > 6 else []
        upper = bays
        if main_side:
            upper = [(1.2, 3.0), (5.8, 8.2), *bays[1:5], *bays[6:8], (56.4, 59.6), (62.9, 66.3), (67.6, 73.3)]
            bays = [*bays[1:5], *bays[6:]]
        w.draw(0, top, [(0.2, 3.1, bays), (3.95, 7.6, bays), (9.2, 11.1, upper), (12.7, 14.6, upper), (16.2, 18.2, upper)], look)
        _garage_dress(m, w, piers, bays, main_side)
    m.flat(ring, roof, (0.36, 0.35, 0.33))
    rim(m, ring, roof, top, SAND)
    _lift_tower(m)
    for x in (-20, -4, 12) if m.near else ():
        for y in (-28, -8, 14):
            m.tube([(x, y, roof), (x, y, roof + 6.0)], 0.09, DARK_STEEL, sides=5)
            m.box((x, y, roof + 6.0), (0.9, 0.4, 0.2), DARK_STEEL)


def _garage_dress(m: Model, w: Wall, piers, bays, main_side: bool) -> None:
    """The piers, the ledges, the window bars low down, the two teal strips and the rust-red panel."""
    if main_side:
        for a in (3.8, 60.5):
            for z0, z1 in ((8.0, 14.9), (15.2, 18.2)):
                w.patch(a, a + 1.25, z0, z1, TEAL, "glass", out=0.04 if m.near else 0.5)
        w.patch(30.3, 41.5, 4.3, 7.7, (0.13, 0.035, 0.025), out=0.1 if m.near else 0.5)
    if not m.near:
        return
    for u in piers:
        w.proud(u - 0.42, u + 0.42, -1, 20.2, 0.3, ROSE)
    for z in (8.2, 15.1, 19.45):
        w.proud(0, w.length, z, z + 0.16, 0.12, mix(SAND, WHITE, 0.2))
    for a, b in bays:  # the floor above the street is glazed
        w.patch(a, b, 3.95, 7.6, DARK_GLASS, "glass", out=-0.2)
        for u in np.linspace(a, b, 5)[1:-1]:
            w.patch(u - 0.05, u + 0.05, 3.95, 7.6, DARK_STEEL, out=-0.15)
        w.patch(a, b, 5.7, 5.8, DARK_STEEL, out=-0.15)


def _lift_tower(m: Model) -> None:
    """The tower on the roof's north-east corner: 27.9 m to its top, with an open storey at the roof deck (lidar)."""
    x0, x1, y0, y1 = 13.4, 32.0, 32.6, 39.8
    ring = np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    for p, q in sides(ring):
        w = Deck(m, p, q)
        n = max(1, round(w.length / 6.5))
        w.draw(18.7, 27.6, [(19.9, 21.6, even(w.length, n, w.length / n - 1.6))], Look(SAND, depth=2.0))
        for z in (23.0, 25.4) if m.near else ():
            w.patch(0, w.length, z, z + 0.06, mix(SAND, DARK, 0.3), out=0.02)
    m.flat(ring, 27.2, GRAVEL)
    rim(m, ring, 27.2, 27.6, SAND)
    for x, y in ring:
        m.box((x * 0.98 + 22.7 * 0.02, y, 18.7), (1.0, 1.0, 9.6), ROSE, under=False)


# ------------------------------------------------------------------ Richmond's townhouses and El Cerrito's big store

SLATE, MIST, CREAM, LILAC = (0.05, 0.05, 0.058), (0.44, 0.50, 0.55), (0.62, 0.62, 0.57), (0.24, 0.30, 0.46)


@landmark("richmond_metrowalk", refs=["https://www.openstreetmap.org/way/481593881", COMMONS + "Richmond_Station_2858_13.JPG"], near_m=450, show_m=2500)
def richmond_metrowalk(m: Model) -> None:
    """Two rows of Metro Walk townhouses beside Richmond's platforms: pale grey-blue walls, a dark shingle roof and a strip
    of the same roof between the upper floors. Drawn from the Cab Cam standing at the north stop (7:32). A hedge hides
    the ground floor there and the far side is never seen, so both are ASSUMED."""
    at = spun(34)
    _house_row(m, at, -53.0, 1.2, -6.2, 7.0, 8, MIST)
    _house_row(m, at, 11.5, 59.0, -6.2, 5.4, 7, CREAM)
    u0, u1, v0 = 2.6, 6.2, 10.4  # the lilac corner bay of the second row, with its own gable toward the station
    ring = ring_of(at, u0, u1, v0, 14.4)
    for p, q in sides(ring):
        w = Wall(m, p, q)
        gaps = [(0.75, 1.5), (w.length - 1.5, w.length - 0.75)]
        trimmed(w, -SINK_M, 8.6, storeys(0, 2.95, 3, 0.9, 2.4, gaps), Look(LILAC, DARK_GLASS, bars=0, depth=0.12), WHITE)
    _gable_roof(m, at, u0 - 0.4, u1 + 0.4, (u0 + u1) / 2, v0 - 0.4, 14.8, 8.6, 8.6, 10.6, LILAC, LILAC)


def _house_row(m: Model, at, v0: float, v1: float, back: float, front: float, houses: int, end_rgb) -> None:
    """One row of three-storey houses from v0 to v1. The top floor stands 1.8 m behind the lower two."""
    wide, upper = (v1 - v0) / houses, front - 1.8
    look = Look(MIST, DARK_GLASS, bars=0, depth=0.12)
    tall, small = (lambda k: (1.1, 2.5) if k % 2 else (3.9, 5.3)), (lambda k: (4.5, 5.2) if k % 2 else (1.5, 2.2))

    def gaps(shift: int) -> list:
        return [(wide * k + a * wide / 6.75, wide * k + b * wide / 6.75) for k in range(houses) for a, b in sorted((tall(k + shift), small(k + shift)))]

    trimmed(Wall(m, at(front, v0), at(front, v1)), -SINK_M, 6.0, [(0.9, 2.3, gaps(0)), (3.8, 5.2, gaps(1))], look, WHITE)
    trimmed(Wall(m, at(upper, v0), at(upper, v1)), 6.0, 9.5, [(7.0, 8.6, gaps(0))], look, WHITE)
    trimmed(Wall(m, at(back, v1), at(back, v0)), -SINK_M, 9.2, storeys(0, 2.95, 3, 0.9, 2.4, gaps(1)), look, WHITE)
    a, b, c, d = at(front + 0.5, v0 - 0.3), at(front + 0.5, v1 + 0.3), at(upper, v1 + 0.3), at(upper, v0 - 0.3)
    m.quad("matte", [(*a, 5.6), (*b, 5.6), (*c, 6.8), (*d, 6.8)], SLATE)  # the strip of roof between the floors
    m.panel(a, b, 5.4, 5.6, WHITE)
    for k, (p, q) in enumerate(((at(back, v0), at(upper, v0)), (at(upper, v1), at(back, v1)))):
        rgb = end_rgb if k == 0 else MIST
        w = Wall(m, p, q)
        trimmed(w, -SINK_M, 9.2, storeys(0, 2.95, 3, 0.9, 2.4, even(w.length, 3, 1.2)), Look(rgb, DARK_GLASS, bars=0, depth=0.12), WHITE)
        side = (at(upper, v0), at(front, v0)) if k == 0 else (at(front, v1), at(upper, v1))
        m.panel(*side, -SINK_M, 5.9, rgb)
        inner = side[0] if k == 0 else side[1]
        m.quad("matte", [(*side[0], 5.9), (*side[1], 5.9), (*inner, 6.7)], rgb)
    _gable_roof(m, at, back - 0.6, upper + 0.7, (back + upper) / 2 + 0.3, v0 - 0.4, v1 + 0.4, 9.0, 9.4, 12.5, end_rgb, MIST)


def _gable_roof(m: Model, at, back, front, ridge, v0, v1, z_back, z_front, z_ridge, rgb0, rgb1) -> None:
    """Two slopes along v with their triangles filled in at both ends and white boards along the edges."""
    f0, f1, b0, b1, r0, r1 = at(front, v0), at(front, v1), at(back, v0), at(back, v1), at(ridge, v0), at(ridge, v1)
    for lower, upper in ((((*f0, z_front), (*f1, z_front)), ((*r1, z_ridge), (*r0, z_ridge))), (((*b1, z_back), (*b0, z_back)), ((*r0, z_ridge), (*r1, z_ridge)))):
        m.quad("matte", [*lower, *upper], SLATE)
        m.quad("matte", [upper[1], upper[0], lower[1], lower[0]], mix(SLATE, WHITE, 0.2))  # the underside
    m.panel(f0, f1, z_front - 0.22, z_front, WHITE)
    m.panel(b1, b0, z_back - 0.22, z_back, WHITE)
    inner0, inner1 = v0 + 0.4, v1 - 0.4
    m.quad("matte", [(*at(back, inner0), z_back), (*at(front, inner0), z_front), (*at(ridge, inner0), z_ridge)], rgb0)
    m.quad("matte", [(*at(front, inner1), z_front), (*at(back, inner1), z_back), (*at(ridge, inner1), z_ridge)], rgb1)
    for end in ((f0, r0, b0), (f1, r1, b1)) if m.near else ():
        m.beam((*end[0], z_front), (*end[1], z_ridge), 0.2, WHITE, "matte")
        m.beam((*end[1], z_ridge), (*end[2], z_back), 0.2, WHITE, "matte")


STONE, SALMON, ORANGE = (0.50, 0.43, 0.39), (0.30, 0.13, 0.115), (0.36, 0.07, 0.02)


@landmark("home_depot_el_cerrito", refs=["https://www.openstreetmap.org/way/24206447"], near_m=450, show_m=2500)
def home_depot_el_cerrito(m: Model) -> None:
    """The big hardware store beside the curve north of del Norte: long pale walls with a salmon band, an entrance pavilion
    under a red hipped roof, and an orange stripe at the corner the train passes. Drawn from the Cab Cam (7:14 to
    7:15 north). The street side and the back are ASSUMED plain."""
    at, look = spun(27), Look(STONE)
    ring = ring_of(at, -38.7, 37.5, -62, 64)
    for i, (p, q) in enumerate(sides(ring)):
        w = Wall(m, p, q)
        w.draw(-SINK_M, 10.2, [], look)
        out = 0.06 if m.near else 0.5
        if i == 1:
            w.patch(17, 78, 6.3, 9.3, SALMON, out=out)
            w.patch(w.length - 17, w.length, 6.6, 7.2, ORANGE, out=out)
        elif i == 2:
            w.patch(0, 12, 6.6, 7.2, ORANGE, out=out)
        for u in np.arange(7.5, w.length - 3, 7.5) if m.near else ():  # joints between the cast wall panels
            w.patch(u, u + 0.05, 0, 6.2, mix(STONE, DARK, 0.25), out=0.02)
    m.flat(ring, 9.3, (0.66, 0.66, 0.65))
    rim(m, ring, 9.3, 10.2, STONE)
    for k in range(8 if m.near else 0):  # roof vents, where the lidar shows four pairs
        m.box((*at(21 + 2.6 * (k % 2), -41 + 31 * (k // 2)), 9.3), (2.2, 2.2, 1.9), (0.55, 0.55, 0.54), turn_deg=27, under=False)
    _store_front(m, at)


def _store_front(m: Model, at) -> None:
    """The entrance pavilion on the south-east corner, and the red lean-to roof along the shop front."""
    pavilion = ring_of(at, 15.5, 42, -64, -46.5)
    eave = 12.4
    for i, (p, q) in enumerate(sides(pavilion)):
        w = Deck(m, p, q)
        doors = even(w.length, 3 if i == 0 else 2, 4.6) if i < 2 else []
        w.draw(-SINK_M, eave, [(0.0, 5.2, doors)], Look(mix(STONE, WHITE, 0.25), depth=3.0))
        w.patch(0.8, w.length - 0.8, 8.3, 10.3, ORANGE, out=0.08 if m.near else 0.5)
    ridge = hip_roof(m, pavilion, eave, 3.9, 8.9, SHELTER_RED, over=0.9)
    m.flat(ridge, eave + 3.9, SHELTER_RED)
    m.sign("THE HOME DEPOT", (*at(28.7, -64.15), 9.3), 27 - 90, 1.2, WHITE)
    a, b, c, d = at(-38.7, -65.5), at(15.5, -65.5), at(15.5, -62), at(-38.7, -62)
    m.quad("matte", [(*a, 7.0), (*b, 7.0), (*c, 9.8), (*d, 9.8)], SHELTER_RED)
    m.quad("matte", [(*d, 6.9), (*c, 6.9), (*b, 6.9), (*a, 6.9)], STONE)
    m.quad("matte", [(*a, 7.0), (*d, 9.8), (*d, 7.0)], STONE)
    m.panel(a, b, 6.4, 7.0, STONE)
    for u in np.arange(-37, 15, 6.4) if m.near else ():
        m.box((*at(u, -65.1), 0), (0.8, 0.8, 6.9), STONE, turn_deg=27, under=False)


if __name__ == "__main__":
    main("east")
