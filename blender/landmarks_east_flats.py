"""Blocks of flats the Red Line passes closely in Oakland, El Cerrito and Albany, and a warehouse in Richmond.

None of them is famous, but a rider sees each from its own roof height, a few metres away. Outlines are the map's,
heights the lidar's. Shapes and colours were read off the two Cab Cam ride films, at the times named with each one;
there was no other picture to check them by, so every side that the films do not show is ASSUMED like the others.

  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \\
      --python blender/landmarks_east_flats.py -- mlk_flats --shots data/landmarks/shots

Each block is laid out on its own square grid, turned into place by spun(): u runs to its east side, v to its north.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_faces import DARK_STEEL, Look, Wall, even, rim, sides, storeys  # noqa: E402
from landmark_kit import CONCRETE, DARK_GLASS, GRAVEL, SINK_M, WHITE, Model, inset, landmark, main, mix  # noqa: E402
from landmarks_east_mlk import tiled  # noqa: E402
from landmarks_east_richmond import ring_of, spun  # noqa: E402

CAB_CAM = ["https://www.youtube.com/watch?v=yYVpPqd66FA", "https://www.youtube.com/watch?v=75uZBphGvhE"]
SOUTH = 0  # a wing's walls come in the order south, east, north, west


@dataclass(frozen=True)
class Flats:
    """What the wings of one block share. Sizes in metres."""
    look: Look
    roof: tuple
    foot: float = 0.6       # from the pavement to the first floor
    floors: int = 3
    storey: float = 2.9
    bay: float = 4.0        # one window every so many metres
    wide: float = 1.7
    pitch: float = 0.22     # how far the roof climbs for every metre in from its edge
    balcony: int = 0        # a balcony at every so-manieth window; 0 for none

    @property
    def eave(self) -> float:
        return self.foot + self.floors * self.storey


def near_rows(w: Wall, f: Flats, base: float) -> list:
    """The windows of a plain wall. From far away one window stands for two or three, to save triangles."""
    n = max(1, round(w.length / f.bay / (1 if w.m.near else 2.5)))
    wide = f.wide * (1 if w.m.near else 2.5)
    return storeys(base + f.foot, f.storey, f.floors, 0.9, 2.2, even(w.length, n, wide) if w.length > 5 else [])


def wing(m: Model, at, box, base: float, f: Flats, hips=(True, True), blank=()) -> None:
    """One straight piece of a building under its own roof. blank names the walls without windows."""
    eave = base + f.eave
    for i, (p, q) in enumerate(sides(ring_of(at, *box))):
        w = Wall(m, p, q)
        rows = [] if i in blank else near_rows(w, f, base)
        w.draw(base - SINK_M, eave, rows, f.look)
        if m.near and f.balcony and i not in blank:
            for a, b in rows[0][2][1::f.balcony] if rows else ():
                for k in range(f.floors):
                    z = base + f.foot + k * f.storey
                    w.proud(a - 0.6, b + 0.6, z - 0.15, z + 1.0, 1.2, mix(WHITE, f.look.wall, 0.35))
    half = min(box[1] - box[0], box[3] - box[2]) / 2
    tiled(m, at, box, eave, eave + (half + 0.6) * f.pitch, hips, rgb=f.roof)


# ------------------------------------------------------------------ Oakland, Martin Luther King Jr Way

TAN, SALMON, MAROON = (0.48, 0.40, 0.28), (0.33, 0.11, 0.095), (0.17, 0.028, 0.03)
BROWN_ROOF = (0.145, 0.062, 0.052)
MLK = [  # middle, east half (v from, to), west half (v from, to), ground, eaves, the flue box (v, top)
    ((10.2, -78.7), (-20.3, 20.2), (-17.0, 16.7), 28.0, 39.3, (4, 43.4)),
    ((-2.7, -1.4), (-17.4, 16.3), (-14.4, 12.5), 28.7, 39.8, (-11, 45.4)),
    ((-17.7, 91.0), (-19.4, 18.5), (-19.4, 18.5), 28.8, 39.9, (-8, 43.6))]


@landmark("mlk_flats", refs=CAB_CAM, near_m=400, show_m=2500)
def mlk_flats(m: Model) -> None:
    """Three tan blocks west of the line before the Ashby tunnel: four storeys, a salmon panel beside each window, a dark
    red band over the ground floor, low brown gable roofs with a flue box on the ridge. Cab Cam north 5:54, south 1:34."""
    for middle, east, west, ground, eave, flue in MLK:
        turned = spun(9.0)
        at = lambda u, v, turned=turned, middle=middle: turned(u, v) + middle  # noqa: E731
        base, eave = m.site.up(ground), m.site.up(eave)
        _mlk_block(m, at, east, west, base, eave)
        v, top = flue
        tall = top > 45
        m.block(ring_of(at, 1.0, 4.0 if tall else 2.8, v, v + (3.0 if tall else 1.8)), eave + 1.5, m.site.up(top), TAN, top_rgb=DARK_STEEL)


def _mlk_block(m: Model, at, east, west, base: float, eave: float) -> None:
    """Two halves side by side under one roof; the half by the street is the longer one."""
    u0, ridge_u, u1 = -4.8, 2.3, 9.4
    ridge = eave + 2.9
    look = Look(TAN, DARK_GLASS, (0.5, 0.5, 0.48), depth=0.15)
    street = Wall(m, at(u1, east[0]), at(u1, east[1]))
    yard = Wall(m, at(u0, west[1]), at(u0, west[0]))
    for w in (street, yard):
        _mlk_long_wall(w, base, eave, look)
    for (v, left, right, slope) in ((east[0], ridge_u, u1, -1), (west[0], u0, ridge_u, 1), (east[1], u1, ridge_u, 1), (west[1], ridge_u, u0, -1)):
        p, q = at(left, v), at(right, v)  # the blank ends, drawn up to the slope of the roof
        z = (ridge, eave) if slope < 0 else (eave, ridge)
        m.quad("matte", [(*p, base - SINK_M), (*q, base - SINK_M), (*q, z[1]), (*p, z[0])], TAN)
    for a, b in ((west[0], east[0]), (east[1], west[1])):  # where one half stands out past the other
        if abs(a - b) > 0.1:
            m.panel(at(ridge_u, a), at(ridge_u, b), base - SINK_M, ridge, TAN)
    for (v0, v1), edge, out in ((east, u1, 0.6), (west, u0, -0.6)):  # each half has its own slope, as long as the half
        low = eave - 0.6 * (ridge - eave) / abs(edge - ridge_u)
        a, b = at(edge + out, v0 - 0.4), at(edge + out, v1 + 0.4)
        c, d = at(ridge_u, v1 + 0.4), at(ridge_u, v0 - 0.4)
        corners = [(*a, low), (*b, low), (*c, ridge), (*d, ridge)]
        m.quad("matte", corners if out > 0 else corners[::-1], BROWN_ROOF)
        under = [(x, y, z - 0.12) for x, y, z in corners]
        m.quad("matte", under[::-1] if out > 0 else under, mix(BROWN_ROOF, (0, 0, 0), 0.5))


def _mlk_long_wall(w: Wall, base: float, eave: float, look: Look) -> None:
    """Three storeys of windows with a salmon panel on their left, over a ground floor of wide dark openings."""
    first = base + 2.9
    storey = (eave - first) / 3
    n = max(1, round(w.length / 5.0))
    bay = w.length / n
    gaps = [(bay * k + 2.2, bay * k + 4.2) for k in range(n)]
    w.draw(base - SINK_M, eave, [(base + 0.5, base + 2.4, [(a - 1.2, b) for a, b in gaps]), *storeys(first, storey, 3, 0.85, 2.15, gaps)], look)
    w.patch(0, w.length, first - 0.05, first + 0.2, MAROON, out=0.05)
    for a, _b in gaps:
        for k in range(3):
            z = first + k * storey
            w.patch(a - 1.45, a - 0.02, z + 0.5, z + 2.4, SALMON, out=0.05)


# ------------------------------------------------------------------ El Cerrito

@landmark("schmidt_flats", refs=CAB_CAM, near_m=400, show_m=2500)
def schmidt_flats(m: Model) -> None:
    """White three-storey flats with maroon hipped roofs at Schmidt Lane, west of the line, and two in cream across it, half
    hidden by trees. Cab Cam north 6:59 to 7:00. Which walls have balconies is ASSUMED."""
    up = m.site.up
    white = Flats(Look((0.62, 0.61, 0.60), DARK_GLASS, WHITE, depth=0.15), (0.15, 0.055, 0.045), foot=1.0, balcony=2, pitch=0.2)
    cream = Flats(Look((0.52, 0.46, 0.36), DARK_GLASS, WHITE, depth=0.15), (0.24, 0.09, 0.05), foot=0.6, storey=2.8, balcony=2, pitch=0.22)
    blocks = [
        (28.7, (-52.6, 20.6), 22.2, white, [(-25.1, -5.0, -16.3, 22.0), (5.0, 24.5, -16.5, 21.9), (-5.6, 6.3, -14.4, -4.1)], ()),
        (28.5, (-18.6, -15.9), 22.3, white, [(-18.4, 18.5, -9.8, 11.3)], ()),
        (28.4, (-0.1, -50.7), 22.7, white, [(-16.6, -5.3, -14.3, 19.5), (5.0, 17.0, -12.0, 19.4), (-6.0, 6.0, 6.6, 19.3)], ()),
        (28.0, (76.4, -5.2), 23.7, cream, [(-17.6, -5.5, -13.8, 15.2), (4.1, 16.1, -15.7, 16.3), (-6.8, 5.7, 4.5, 15.0)], ()),
        (28.1, (54.3, 29.7), 24.3, cream, [(-16.6, 16.7, -13.4, 7.2)], ())]
    for turn, middle, ground, kind, boxes, blank in blocks:
        _wings(m, turn, middle, up(ground), kind, boxes, blank)


def _wings(m: Model, turn: float, middle, base: float, kind: Flats, boxes, blank=()) -> None:
    turned = spun(turn)
    for box in boxes:
        wing(m, lambda u, v: turned(u, v) + middle, box, base, kind, blank=blank)


@landmark("blue_grey_flats", refs=CAB_CAM, near_m=400, show_m=2500)
def blue_grey_flats(m: Model) -> None:
    """Five pale flats of three storeys under slate grey hipped roofs in a row west of the line, with long pale grey carports
    between them and the viaduct. In the sun of the film the walls are a warm pale grey, and only their shaded sides look blue.
    Bays under small gables of their own jut out, and between them are deep balconies behind solid walls. How many of each a
    side has is ASSUMED. Cab Cam north 7:00.6 to 7:01.1, south 0:31."""
    up = m.site.up
    kind = Flats(Look((0.47, 0.46, 0.43), DARK_GLASS, WHITE, depth=0.15), (0.064, 0.066, 0.069), foot=0.4, storey=2.8, pitch=0.28)
    # the map's outline number, the turn of its grid, and its wings about the middle of its corners
    wings = {"w483736175": (37.0, [(-19.7, -8.4, -11.1, 12.0), (8.4, 19.2, -11.2, 11.9), (-9.5, 9.1, -8.6, 8.8)]),
             "w483736197": (31.3, [(-10.8, 11.3, -20.3, -9.8), (-10.8, 11.3, 6.3, 20.8), (-7.5, 7.5, -12.0, 8.0)]),
             "w483736198": (31.0, [(-25.5, -15.7, -7.9, 15.0), (13.5, 22.2, -7.9, 15.0), (-17.0, 14.5, -4.9, 12.8)]),
             "w483736182": (28.4, [(-10.5, 14.1, -34.7, -25.0), (-10.8, 12.8, 13.4, 25.6), (-8.2, 11.7, -27.0, 15.0)]),
             "w484701421": (29.0, [(-17.5, 23.6, 4.0, 19.1), (10.6, 23.1, -10.4, 6.0), (-13.0, 11.0, -4.4, 5.0)])}
    for part in m.site.parts:
        if part["osm"] in wings:
            turn, boxes = wings[part["osm"]]
            for box in boxes:
                _bayed_wing(m, lambda u, v, turn=spun(turn), mid=_middle(m, part["osm"]): turn(u, v) + mid, box, up(part["lidar"]["ground"]), kind)
        else:
            _carport(m, part["outline"], up(part["lidar"]["ground"]) if part["lidar"] else 0.8)


def _bayed_wing(m: Model, at, box, base: float, f: Flats) -> None:
    """A wing whose walls take turns between windows and deep balconies, with a gabled bay jutting from each long side."""
    eave, deep = base + f.eave, replace(f.look, depth=1.3, bars=0.0, glass=(0.03, 0.035, 0.04), blinds=0.0, lamps=0.0)
    out, half = 1.1, 2.4  # how far a bay stands out, and half its width
    u0, u1, v0, v1 = box
    for i, (p, q) in enumerate(sides(ring_of(at, *box))):
        w = Wall(m, p, q)
        if not m.near:
            w.draw(base - SINK_M, eave, near_rows(w, f, base), f.look)
            continue
        n = max(1, round(w.length / f.bay))
        for k in range(n):
            a, b = w.length * k / n, w.length * (k + 1) / n
            open_ = k % 2 == 1
            gap = [(a + 0.45, b - 0.45)] if open_ else [((a + b - f.wide) / 2, (a + b + f.wide) / 2)]
            w.draw(base - SINK_M, eave, storeys(base + f.foot, f.storey, f.floors, 1.0 if open_ else 0.9, 2.4 if open_ else 2.2, gap), deep if open_ else f.look, a, b)
        if w.length < 14:
            continue
        mid = w.length / 2
        front = Wall(m, w.at(mid - half, out), w.at(mid + half, out))
        front.draw(base - SINK_M, eave, storeys(base + f.foot, f.storey, f.floors, 0.9, 2.2, even(2 * half, 1, f.wide)), f.look)
        m.panel(w.at(mid - half), w.at(mid - half, out), base - SINK_M, eave, f.look.wall)
        m.panel(w.at(mid + half, out), w.at(mid + half), base - SINK_M, eave, f.look.wall)
        uc, vc = (u0 + u1) / 2, (v0 + v1) / 2
        bay = [(uc - half, uc + half, v0 - out, vc), (uc, u1 + out, vc - half, vc + half), (uc - half, uc + half, vc, v1 + out), (u0 - out, uc, vc - half, vc + half)][i]
        long = max(bay[1] - bay[0], bay[3] - bay[2])
        if long > 2 * half:  # or its ridge would run the other way
            tiled(m, at, bay, eave + 0.02, eave + (half + 0.6) * 0.5, (False, False), rgb=f.roof, gable=f.look.wall)
    across = min(u1 - u0, v1 - v0) / 2
    tiled(m, at, box, eave, eave + (across + 0.6) * f.pitch, rgb=f.roof)


def _middle(m: Model, osm: str) -> np.ndarray:
    """The mean of an outline's corners, the point its wings above are measured from."""
    return np.mean(next(np.asarray(p["outline"]) for p in m.site.raw["parts"] if p["osm"] == osm), axis=0) - m.site.at


CARPORT = (0.22, 0.225, 0.225)  # dull sheet metal: in the film the carports are half as bright as white paint


def _carport(m: Model, ring, ground: float) -> None:
    """A flat white roof on thin posts."""
    top = ground + 2.7
    m.skin(ring, top - 0.3, top, CARPORT)
    m.flat(ring, top, (0.60, 0.60, 0.59))
    m.flat(ring, top - 0.3, (0.3, 0.3, 0.3), down=True)
    for x, y in inset(ring, 0.5) if m.near else ():
        m.box((x, y, ground - 1), (0.15, 0.15, 3.5), CARPORT, under=False)


@landmark("white_gables", refs=CAB_CAM, near_m=400, show_m=2500)
def white_gables(m: Model) -> None:
    """White flats east of the line with a slanted stair tower by their south corner and shaded balconies on the south end,
    behind a long white two-storey house with grouped windows. Cab Cam north 7:02."""
    up = m.site.up
    turned, middle = spun(31.8), np.array((-5.5, 10.3))
    at = lambda u, v: turned(u, v) + middle  # noqa: E731
    plain = Flats(Look((0.66, 0.66, 0.65), DARK_GLASS, WHITE, depth=0.15), (0.21, 0.205, 0.20), foot=0.3, bay=5.2, wide=1.4, pitch=0.2)
    base = up(21.3)
    wing(m, at, (-16.0, 13.0, -48.7, -15.5), base, plain, blank=(SOUTH,))
    for box in ((-14.6, 14.5, -14.5, 47.5), (-10.9, 17.0, 45.0, 58.7), (-23.6, -13.0, 27.0, 35.3)):
        wing(m, at, box, base, plain)
    _shaded_balconies(Wall(m, at(-16.0, -48.7), at(13.0, -48.7)), base + plain.foot, plain)
    tower = ring_of(at, -16.3, -12.8, -40.0, -35.5)
    low, high = up(33.0), up(35.4)  # the top slants up toward the north
    m.skin(tower, base, low, plain.look.wall)
    (a, b, c, d) = tower
    for corners in ([(*b, low), (*c, low), (*c, high)], [(*c, low), (*d, low), (*d, high), (*c, high)], [(*d, low), (*a, low), (*d, high)]):
        m.quad("matte", corners, plain.look.wall)
    m.quad("matte", [(*a, low), (*b, low), (*c, high), (*d, high)], plain.roof)
    _stair_lights(m, tower, base + plain.foot, plain)
    _roof_door(m, tower, base + plain.eave)
    _long_house(m, up)


def _stair_lights(m: Model, tower: np.ndarray, floor: float, kind: Flats) -> None:
    """A window at every half landing on each face of the stair tower, so it is no blank box. The films
    show the tower but not its windows: one 0.8 by 1.1 m light per landing is ASSUMED, as stair towers of the time have."""
    if not m.near:
        return
    for p, q in sides(tower):
        w = Wall(m, p, q)
        for k in range(kind.floors):
            z = floor + (k + 0.5) * kind.storey
            w.patch(w.length / 2 - 0.4, w.length / 2 + 0.4, z, z + 1.1, DARK_GLASS, "glass", out=0.05)


ROOF_CLEAR_M = 0.8  # the hipped roof has climbed about this far where the tower comes through it


def _roof_door(m: Model, tower: np.ndarray, eave: float) -> None:
    """What shows of the tower is the part over the roof: a door out onto the roof in its tall north face
    and a small light in the other three. Door and lights ASSUMED, as on stair housings of the time."""
    if not m.near:
        return
    floor = eave + ROOF_CLEAR_M
    for i, (p, q) in enumerate(sides(tower)):   # south, east, north, west
        w = Wall(m, p, q)
        if i == 2:
            w.patch(w.length / 2 - 0.5, w.length / 2 + 0.5, floor, floor + 2.0, (0.42, 0.44, 0.46), out=0.04)
        else:
            w.patch(w.length / 2 - 0.35, w.length / 2 + 0.35, floor + 0.5, floor + 1.1, DARK_GLASS, "glass", out=0.05)


def _shaded_balconies(w: Wall, floor: float, kind: Flats) -> None:
    """The south end: three stacks of deep balconies behind white rails. Each is a dark opening, with the rail in front."""
    deep = (0.11, 0.14, 0.18)
    for u0, u1 in ((1.2, 6.4), (7.6, 12.4), (17.2, 22.0)):
        for k in range(kind.floors):
            z = floor + k * kind.storey
            w.patch(u0, u1, z + 0.1, z + 2.5, deep, out=0.05)
            if w.m.near:
                w.patch(u0 + 0.9, u1 - 1.6, z + 0.1, z + 2.2, DARK_GLASS, "glass", out=0.08)
                w.proud(u0, u1, z + 0.1, z + 1.0, 0.35, WHITE, back=0.25)
    for k in range(kind.floors):
        for u in (14.2, 24.5):
            w.patch(u, u + 1.6, floor + k * kind.storey + 0.9, floor + k * kind.storey + 2.2, DARK_GLASS, "glass", out=0.05)


def _long_house(m: Model, up) -> None:
    """The two-storey house in front, with a flat grey roof. Its windows come in threes."""
    turned, middle = spun(31.4), np.array((29.1, -51.3))
    ring = np.array([turned(u, v) + middle for u, v in ((-11.9, -37.6), (-2.2, -37.6), (-2.2, 10.1), (15.4, 10.1), (15.4, 18.2), (-11.9, 18.2))])
    base, top = up(20.7), up(28.1)
    look = Look((0.68, 0.68, 0.67), (0.16, 0.17, 0.18), WHITE, depth=0.12, split=1.5)
    for p, q in sides(ring):
        w = Wall(m, p, q)
        n = max(1, round(w.length / 9.0))
        w.draw(base - SINK_M, top, storeys(base + 0.3, 3.4, 2, 1.2, 2.5, even(w.length, n, 4.8) if w.length > 7 else []), look)
    m.flat(ring, top - 0.3, GRAVEL)
    rim(m, ring, top - 0.3, top, WHITE)


# ------------------------------------------------------------------ Albany

@landmark("brighton_flats", refs=CAB_CAM, near_m=400, show_m=2500)
def brighton_flats(m: Model) -> None:
    """Long cream flats with flat roofs east of the line at Brighton Avenue, in the shape of an H, with a box on the roof of
    the south wing. Cab Cam north 6:44."""
    up = m.site.up
    turned = spun(-2.1)
    at = lambda u, v: turned(u, v) + (2.3, 3.1)  # noqa: E731
    base = up(18.8)
    look = Look((0.62, 0.57, 0.47), (0.10, 0.11, 0.12), WHITE, depth=0.15, split=1.2)
    for box, top in (((-28.9, 28.9, -26.4, -15.2), 30.4), ((-13.9, 11.6, -15.2, 7.0), 30.3), ((-16.6, 28.9, 6.3, 18.1), 30.2), ((-40.2, -16.6, 6.3, 18.1), 29.1)):
        ring, roof = ring_of(at, *box), up(top)
        first = roof - 0.9 - 3 * 2.8  # under it, a half-sunk floor of parking
        for p, q in sides(ring):
            w = Wall(m, p, q)
            n = max(1, round(w.length / 4.8 / (1 if m.near else 2)))
            w.draw(base - SINK_M, roof, storeys(first, 2.8, 3, 0.95, 2.2, even(w.length, n, 3.0 if m.near else 6.0)), look)
            w.patch(0, w.length, first - 0.1, first + 0.1, mix(look.wall, CONCRETE, 0.6), out=0.04)
        m.flat(ring, roof - 0.4, GRAVEL)
        rim(m, ring, roof - 0.4, roof, look.wall)
    m.block(ring_of(at, -9, 3, -24, -17.5), up(30), up(32.7), look.wall, top_rgb=GRAVEL)


# ------------------------------------------------------------------ Richmond

# (from, to, pipes) in metres from the wall's north end, each pipe with its height over the roof. Cab Cam north 7:25.
DUCTS = ((24.0, 28.0, ((24.0, 1.8),)), (58.0, 62.0, ((58.0, 2.4),)), (84.0, 88.0, ((84.0, 2.6),)), (103.0, 110.0, ((103.0, 3.0), (104.6, 3.4))))
# The ramp: the pale trackside concrete of open_air_wall_panel.py, 3 % lighter as wallWear.js darkens it by that. It comes to 1.09
# times the warehouse wall, and Cab Cam north 7:25.5 has 0.86 near by to 1.15 farther on.
RAMP = (0.186, 0.190, 0.173)  # the concrete beside the track; in the film the ramp is 0.74 to 1.15 as bright as the wall
# Slatted vents: metres from the north end, down from the roof, wide and tall. Cab Cam north 7:26, to within a few metres.
LOUVRES = ((26.0, 3.6, 3.0, 0.8), (72.0, 3.8, 3.0, 0.8), (90.0, 1.1, 6.0, 1.2))
# Old graffiti, faded and half painted over: metres from the north end, up from the ground, wide and tall, colour.
PAINTED = ((50.0, 0.8, 6.5, 1.5, (0.16, 0.30, 0.42)), (57.5, 0.9, 3.5, 1.7, (0.42, 0.20, 0.30)), (63.0, 1.0, 1.6, 2.2, (0.45, 0.10, 0.07)))
assert all(u0 <= u <= u1 and top > 0.6 for u0, u1, pipes in DUCTS for u, top in pipes), "a pipe stands on its duct and clears the roof's band"


@landmark("richmond_warehouse", refs=CAB_CAM, near_m=400, show_m=2500)
def richmond_warehouse(m: Model) -> None:
    """A long windowless warehouse of pale blocks whose wall fills the right-hand window before Richmond: a jutting band along
    the top, grey ducts up the wall, and a ramp at its south end to cars parked on the roof. Cab Cam north 7:26."""
    up = m.site.up
    turned = spun(43.6)
    at = lambda u, v: turned(u, v) + (3.2, -0.2)  # noqa: E731
    base, roof = up(11.7), up(20.7)
    block, band = (0.215, 0.196, 0.178), (0.227, 0.207, 0.188)  # shows as the film's wall by day: 202, 198, 189
    for box in ((-16.6, 13.3, -49.5, 60.8), (-16.6, -7.3, 60.8, 65.6)):
        ring = ring_of(at, *box)
        m.skin(ring, base - SINK_M, roof, block)
        m.flat(ring, roof, GRAVEL)
        wide = inset(ring, -0.6)
        m.skin(wide, roof - 0.7, roof + 0.6, band)
        m.flat(wide, roof - 0.7, mix(band, (0, 0, 0), 0.4), holes=[ring], down=True)
        rim(m, wide, roof, roof + 0.6, band)
    track = Wall(m, at(-16.6, 65.6), at(-16.6, -49.5))  # from its north end, on the left as seen from the train
    _warehouse_wall(track, base, roof, block)
    _ramp(m, at, base, roof, RAMP)
    if m.near:
        for k, v in enumerate((-40, -37, -31, -22, -12, 3, 9, 24)):
            _parked(m, at(-11.0 if k % 3 else 4.0, v), roof, [(0.55, 0.55, 0.55), (0.35, 0.02, 0.02), (0.05, 0.06, 0.08)][k % 3])


def _warehouse_wall(w: Wall, base: float, roof: float, block) -> None:
    """What is fixed to the wall by the track. Places along it are read off the film to within a few metres."""
    grey = (0.33, 0.36, 0.39)
    if w.m.near:
        for z in np.arange(base + 0.4, roof - 0.8, 0.4):  # the joints between the courses, every second one
            w.patch(0, w.length, z, z + 0.035, mix(block, (0, 0, 0), 0.2), out=0.015)
        for u, z, wide, tall in LOUVRES:
            w.patch(u, u + wide, roof - z - tall, roof - z, mix(block, (0, 0, 0), 0.55), out=0.03)
            for k in range(round(tall / 0.2)):
                w.patch(u, u + wide, roof - z - 0.2 * k - 0.09, roof - z - 0.2 * k, mix(block, (1, 1, 1), 0.1), out=0.06)
        for u, z, wide, tall, rgb in PAINTED:
            w.patch(u, u + wide, z + base, z + base + tall, mix(block, rgb, 0.35), out=0.03)
    w.patch(20, 95, roof - 3.1, roof - 2.6, mix(block, WHITE, 0.25), out=0.03)
    for u in (30, 44, 62):  # old windows, boarded up
        w.patch(u, u + 5.5, roof - 2.4, roof - 1.0, (0.27, 0.235, 0.15), out=0.03)
    duct = roof - 2.8
    for u0, u1, pipes in DUCTS:  # round pipes stand on a duct that runs along the wall into the box of a fan
        w.proud(u0 - 0.5, u1, duct - 0.45, duct + 0.45, 1.6, mix(grey, (0, 0, 0), 0.15))
        w.proud(u1, u1 + 1.9, duct - 0.9, duct + 1.0, 1.9, mix(grey, (0, 0, 0), 0.3))
        for u, top in pipes:
            x, y = w.at(u, 1.15)  # clear of the band, which juts 0.6 m
            w.m.tube([(x, y, duct), (x, y, roof + top)], 0.4, grey)


def _ramp(m: Model, at, base: float, roof: float, rgb) -> None:
    """The car ramp: it rises northward beside the track from the street to the roof, between low walls."""
    u0, u1, v0, v1 = -16.0, -8.2, -84.0, -49.5
    for u, flip in ((u0, False), (u1, True)):
        p, q = at(u, v1), at(u, v0)
        face = [(*p, base - SINK_M), (*q, base - SINK_M), (*q, base + 1.0), (*p, roof + 1.0)]
        for side in (flip, not flip):  # each low wall is seen from both sides
            m.quad("matte", face[::-1] if side else face, rgb)
    if m.near:
        _ramp_marks(Wall(m, at(u0, v1), at(u0, v0)), base, roof, rgb)
    m.quad("matte", [(*at(u0, v0), base), (*at(u1, v0), base), (*at(u1, v1), roof), (*at(u0, v1), roof)], CONCRETE)


def _ramp_marks(w: Wall, base: float, roof: float, rgb) -> None:
    """The ramp's side by the track, tan concrete in the film: its pours and the lines of its form joints; wallWear.js adds the rain marks."""
    top = lambda u: roof + 1.0 + (base - roof) * u / w.length  # noqa: E731
    line = mix(rgb, (0, 0, 0), 0.3)
    for u in np.arange(4.9, w.length - 1, 4.9):
        w.patch(u - 0.02, u + 0.02, base - 0.5, top(u) - 0.05, line, out=0.02)
    for z in (base + 2.4, base + 4.8, base + 7.2):
        w.patch(0, w.length * (roof + 1.0 - z) / (roof - base), z - 0.015, z + 0.015, line, out=0.02)


def _parked(m: Model, spot, z: float, rgb) -> None:
    """A parked car, as little of it as shows over the edge of the roof."""
    x, y = spot
    m.box((x, y, z + 0.3), (1.8, 4.4, 0.65), rgb, turn_deg=43.6)
    m.box((x, y, z + 0.95), (1.6, 2.3, 0.5), DARK_GLASS, "glass", turn_deg=43.6, under=False)


if __name__ == "__main__":
    main("east")
