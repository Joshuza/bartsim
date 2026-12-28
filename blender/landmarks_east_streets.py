"""Plain buildings the Red Line passes very closely in Oakland: the workshops and houses on both
sides of the last three blocks before the tunnel under downtown, and a yard with a great shed and a radio mast where the
line comes out of the tube.

Outlines are the map's, heights the lidar's. Shapes and colours were read off two films of the ride: TUNNEL_FILM at
37:50 to 37:58 and 41:03 to 41:28, and the Cab Cam, southbound at 2:40 to 2:43 and northbound at 4:37 to 4:40. Walls that neither shows are ASSUMED plain.

  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \\
      --python blender/landmarks_east_streets.py -- jefferson_street --shots data/landmarks/shots

Each building is laid out on its own square grid, turned into place by lot(): u runs to its east side, v to its north.
The track passes south of the Jefferson Street ones and north of the 4th Street ones.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_faces import Look, Wall, disc, even  # noqa: E402
from billboard_faces import face as billboard_face
from landmark_kit import CONCRETE, DARK_GLASS, GRAVEL, SINK_M, WHITE, Model, landmark, main, mix  # noqa: E402
from landmarks_east_mlk import shell, tiled  # noqa: E402
from landmarks_east_richmond import ring_of, spun  # noqa: E402

CAB_CAM = "https://www.youtube.com/watch?v=75uZBphGvhE"
MAP = "https://www.openstreetmap.org/way/"
SOUTH, EAST, NORTH, WEST = range(4)  # the order of shell()'s walls

TURQUOISE, CHALK = (0.05, 0.29, 0.33), (0.60, 0.585, 0.55)  # the sim's sun lifts colour a lot: 0.36 green drew a neon cyan
PLANK, SHINGLE, TRIM = (0.15, 0.165, 0.20), (0.075, 0.055, 0.06), (0.68, 0.67, 0.65)
BRICK = (0.24, 0.075, 0.045)
UPPER = (0.075, 0.072, 0.085)  # the workshop's upper storey, a dark grey with a little violet in Tunnel Vision 41:18 (0.20 drew near white in the sun)


def lot(turn_deg: float, mid):
    """The grid of one building: its turn and its middle, both from the map's outline."""
    turned = spun(turn_deg)
    return lambda u, v: turned(u, v) + mid


# ------------------------------------------------------------------ left of the northbound train

@landmark("jefferson_street", refs=[CAB_CAM, MAP + "377378606", MAP + "309028465"], near_m=400, show_m=1800)
def jefferson_street(m: Model) -> None:
    """Between Martin Luther King Jr Way and Clay Street: a brick shop with a billboard on its roof, a white shed, the
    turquoise car workshop whose wall runs along the track, the grey gabled house and the houses behind it."""
    up = m.site.up
    _billboard_shop(m, lot(-25.8, (-114.3, 63.8)), up)
    white = ring_of(lot(-25.8, (-61.7, 24.9)), -7.8, 7.7, -7.3, 7.3)
    shell(m, white, up(10.6), Look(CHALK, rib=0.6), roof=(0.30, 0.25, 0.22), lip=0.3)
    _turquoise_workshop(m, lot(-25.5, (-23.4, 10.4)), up)
    _gabled_house(m, lot(-26.7, (22.0, -25.7)), up)
    tan, lilac = Look((0.46, 0.40, 0.31), DARK_GLASS, TRIM), Look((0.36, 0.27, 0.34), DARK_GLASS, TRIM)
    house(m, lot(-26.3, (25.3, -16.5)), (-6.9, 11.6, -4.4, 2.7), up(6.1), up(12.2), up(15.2), tan, (0.36, 0.35, 0.34))
    house(m, lot(-27.1, (46.6, -16.1)), (-3.8, 3.8, -7.1, 7.1), up(6.3), up(12.3), up(14.6), tan, SHINGLE)
    house(m, lot(-25.8, (67.3, -34.7)), (-2.2, 6.2, -4.2, 11.9), up(6.4), up(11.6), up(13.2), lilac, SHINGLE, hips=(False, False))
    _pale_works(m, lot(-25.5, (92.5, -44.2)), up)


def house(m: Model, at, box, street: float, eave: float, ridge: float, look: Look, roof, hips=(True, True)) -> None:
    """A wooden house with two rows of upright windows under a pitched roof."""
    ring, floors = ring_of(at, *box), 2 if eave - street > 4.6 else 1
    high = (eave - street) / floors
    for k in range(4):
        w = Wall(m, ring[k], ring[(k + 1) % 4])
        gaps = even(w.length, max(1, round(w.length / 3.4)), 0.95)
        rows = [(street + high * f + high * 0.3, street + high * f + high * 0.82, gaps) for f in range(floors)]
        w.draw(-SINK_M, eave, rows, look)
        for low, top, spots in rows if m.near else ():
            for a, b in spots:  # the pale boards round each window
                for u0, u1, z0, z1 in ((a - 0.12, a, low - 0.12, top + 0.15), (b, b + 0.12, low - 0.12, top + 0.15), (a, b, top, top + 0.15), (a, b, low - 0.12, low)):
                    w.patch(u0, u1, z0, z1, look.frame, out=0.03)
    tiled(m, at, box, eave, ridge, hips, over=0.45, rgb=roof, gable=look.wall)


def _billboard_shop(m: Model, at, up) -> None:
    """The brick shop on Martin Luther King Jr Way: a painted wall to the track, its door to the east, and a billboard
    that faces the trains from West Oakland, dark to the left and yellow to the right (blender/billboard_faces.py)."""
    box = (-12, 12, -7.2, 7.1)
    look = Look(BRICK, DARK_GLASS, (0.05, 0.05, 0.05), split=1.2)

    def rows(w: Wall, i: int) -> list:
        return [(up(5.9), up(8.6), [(2.0, 3.6), (5.4, 8.6), (10.2, 11.8)])] if i == EAST else []

    shell(m, ring_of(at, *box), up(10.6), look, rows, roof=(0.16, 0.16, 0.165), lip=0.5)
    wall = Wall(m, at(-12, -7.2), at(12, -7.2))
    for k, rgb in enumerate(((0.10, 0.25, 0.42), (0.55, 0.53, 0.50), (0.42, 0.16, 0.20), (0.12, 0.30, 0.45), (0.55, 0.53, 0.50))):
        u = 13.2 + 2.1 * k  # the mural is at the east end
        m.quad("matte", [(*wall.at(u, 0.03), up(6.6)), (*wall.at(u + 2.4, 0.03), up(6.2 + 0.3 * (k % 2))), (*wall.at(min(u + 1.9, 23.9), 0.03), up(10.0)), (*wall.at(u - 0.3, 0.03), up(9.6))], rgb)
    board = Wall(m, at(-8, 6.9), at(-8, -7.0))  # seen from the west
    for k, (x0, x1, z0, z1, rgb) in enumerate(billboard_face("jefferson", board.length, 3.6)):  # an invented advert in the real one's colours
        board.patch(x0, x1, up(11.4 + z0), up(11.4 + z1), tuple(((c / 255 + 0.055) / 1.055) ** 2.4 for c in rgb), out=0.0 if k == 0 else 0.03)
    board.patch(0, board.length, up(11.1), up(11.4), WHITE, out=0.5)
    m.panel(board.at(board.length, -0.3), board.at(0, -0.3), up(11.1), up(15.0), (0.20, 0.20, 0.20))
    for u in (1.0, 5.0, 9.0, 13.0) if m.near else (1.0, 13.0):
        m.beam((*board.at(u, -0.15), up(10.0)), (*board.at(u, -0.15), up(15.0)), 0.25, (0.22, 0.22, 0.22))
        m.beam((*board.at(u, -3.0), up(10.1)), (*board.at(u, -0.3), up(13.6)), 0.15, (0.22, 0.22, 0.22))


def _turquoise_workshop(m: Model, at, up) -> None:
    """The car repair shop at 433 Jefferson Street. Its track wall is white to the west, then turquoise, and steps up near
    Jefferson Street; a grey upper storey stands back from it (Tunnel Vision 41:18 to 41:20). The film shows writers'
    names sprayed on that storey. They are left out here, because made-up letters read as a sign. The white
    lower wall and the west wall are plain in both films."""
    u0, u1, v0, v1, low, high = -22.7, 22.7, -15.7, 15.7, up(11.4), up(12.2)
    plain, blue = Look(CHALK), Look(TURQUOISE)
    ring = ring_of(at, u0, u1, v0, v1)
    track = Wall(m, at(u0, v0), at(u1, v0))
    for a, b, top, look in ((0, 13.5, low, plain), (13.5, 30.5, low, blue), (30.5, track.length, high, blue)):
        track.draw(-SINK_M, top, [], look, a, b)
    Wall(m, at(u1, v0), at(u1, v1)).draw(-SINK_M, high, [(up(6.2), up(9.8), [(9, 13), (18, 22)])], Look(CHALK, (0.10, 0.12, 0.13), split=9, blinds=0, lamps=0))
    Wall(m, at(u1, v1), at(u0, v1)).draw(-SINK_M, low, [(up(7.2), up(9.0), even(u1 - u0, 8, 2.2))], plain)
    west = Wall(m, at(u0, v1), at(u0, v0))
    west.draw(-SINK_M, low, [], plain)
    m.flat(ring, up(10.8), (0.50, 0.48, 0.44))
    for a, b, top in ((u0, 7.8, low), (7.8, u1, high)):  # the back of the track wall, seen across the roof
        m.panel(at(b, v0 + 0.25), at(a, v0 + 0.25), up(10.8), top, CHALK)
        m.quad("matte", [(*at(a, v0), top), (*at(b, v0), top), (*at(b, v0 + 0.25), top), (*at(a, v0 + 0.25), top)], CHALK)
    m.panel(at(7.8, v0 + 0.25), at(7.8, v0), low, high, CHALK)
    upper = ring_of(at, -8, 20, -7, 14.5)
    for k in range(4):
        w = Wall(m, upper[k], upper[(k + 1) % 4])
        w.draw(up(10.8), up(13.8), [(up(11.9), up(13.0), even(w.length, int(w.length // 4), 1.6))] if k in (EAST, NORTH) else [], Look(UPPER))
    m.flat(upper, up(13.8), GRAVEL)
    if m.near:  # graffiti painted over in other turquoises, the patches the films show along the track wall
        for a, b, z0, z1, share in ((14.6, 19.8, 7.6, 10.1, 0.07), (21.0, 24.2, 6.9, 9.3, -0.07), (31.8, 38.5, 9.0, 11.0, 0.05), (39.6, 43.0, 7.4, 9.8, -0.05)):
            track.patch(a, b, up(z0), up(z1), mix(TURQUOISE, WHITE if share > 0 else (0, 0, 0), abs(share)), out=0.02)
    for u, v in ((-16, -8), (-12, 3), (-17, 9), (-3, 2), (8, 8), (14, -1)) if m.near else ():
        roof = up(13.8 if -8 < u < 20 and v > -7 else 10.8)
        m.box((*at(u, v), roof + 0.45), (1.7, 1.4, 0.9), (0.42, 0.42, 0.40), turn_deg=-25.5)
        m.tube([(*at(u + 2.2, v), roof), (*at(u + 2.2, v), roof + 1.1)], 0.22, (0.36, 0.34, 0.30), sides=6)
    if m.near:  # louvres and a rusty cross-shaped bracket on the turquoise wall
        for k in range(4):
            track.proud(35.0, 37.0, up(8.4 + 0.3 * k), up(8.5 + 0.3 * k), 0.08, mix(TURQUOISE, (0, 0, 0), 0.4))
        track.patch(29.0, 29.2, up(8.0), up(9.9), (0.16, 0.06, 0.03), out=0.03)
        track.patch(28.2, 30.0, up(8.5), up(8.68), (0.16, 0.06, 0.03), out=0.04)


def _gabled_house(m: Model, at, up) -> None:
    """The grey wooden house at 418 Jefferson Street: a steep gable with a bay window to the street, and a long roof that
    runs down toward the track."""
    look, street, eave, ridge = Look(PLANK, DARK_GLASS, TRIM, blinds=0.5), up(6.0), up(12.0), up(15.7)
    house(m, at, (-6.9, 4.6, -3.3, 2.2), street, eave, ridge, look, SHINGLE, hips=(False, False))
    house(m, at, (-4.5, 4.6, 2.2, 5.6), street, eave, up(14.0), look, SHINGLE)
    front = Wall(m, at(-6.9, 2.2), at(-6.9, -3.3))
    front.patch(2.2, 3.3, up(12.4), up(13.9), TRIM, out=0.04)
    front.patch(2.35, 3.15, up(12.55), up(13.75), DARK_GLASS, "glass", 0.06)
    bay = Wall(m, at(-7.7, 0.9), at(-7.7, -2.0))
    bay.draw(street, up(11.6), [(up(6.9), up(8.6), [(0.35, 1.3), (1.6, 2.55)]), (up(9.6), up(11.2), [(0.35, 1.3), (1.6, 2.55)])], look)
    for a, b in (((-6.9, 0.9), (-7.7, 0.9)), ((-7.7, -2.0), (-6.9, -2.0))):
        Wall(m, at(*a), at(*b)).draw(street, up(11.6), [], look)
    m.flat(ring_of(at, -7.9, -6.9, -2.2, 1.1), up(11.75), SHINGLE)
    if not m.near:
        return
    for side in (2.65, -3.75):  # white boards along the slopes of the gable
        m.beam((*at(-7.36, side), eave), (*at(-7.36, -0.55), ridge), 0.12, TRIM, "matte", 0.35)
    for x, y in ((-6.9, -3.3), (4.6, -3.3)):  # and at the corners of the long wall
        m.beam((*at(x, y), street), (*at(x, y), eave), 0.2, TRIM, "matte")


def _pale_works(m: Model, at, up) -> None:
    """559 5th Street, a white two-storey block by Clay Street. Its blank back wall faces the track: a raised band half way
    up, a dark edge on top, and at the tunnel end the top steps down and slopes to a short pier, with a pale blue shed in
    front (northbound Cab Cam 4:38 to 4:40). Roof heights and the shed's size are the lidar's. The front on 5th Street,
    the end on Clay Street and the low annex do not show in either film: their windows and doors are ASSUMED."""
    white, floor = (0.56, 0.57, 0.575), up(10.1)
    look = Look(white, DARK_GLASS, (0.25, 0.26, 0.27), split=1.2)

    def rows(w: Wall, i: int) -> list:
        if i == NORTH:
            return [(up(6.9), up(9.3), even(w.length, 7, 3.2)), (up(10.9), up(12.6), even(w.length, 7, 2.6))]
        return [(up(10.9), up(12.6), even(w.length, 3, 1.8))] if i == EAST else []

    shell(m, ring_of(at, -20.6, 12, 1, 12.5), up(14.7), look, rows, roof=GRAVEL)  # the half along 5th Street
    m.panel(at(-20.6, 1), at(-20.6, -9.8), -SINK_M, up(14.8), white)
    m.panel(at(3.4, -9.8), at(3.4, 1), floor, up(14.8), white)
    m.flat(ring_of(at, -20.6, 3.4, -9.8, 1), up(14.2), GRAVEL)
    m.block(ring_of(at, -14, 2.4, -8.8, 0.6), up(14.2), up(15.6), white, top_rgb=GRAVEL)
    m.flat(ring_of(at, 3.4, 10.5, -9.8, 1), floor, (0.24, 0.27, 0.29))  # the low corner by Clay Street
    m.block(ring_of(at, 3.4, 5, -9.2, 1), floor, up(12.9), white)
    m.panel(at(10.5, -9.8), at(10.5, 1), -SINK_M, up(10.9), white)
    _sloping_wall(m, Wall(m, at(-20.6, -9.8), at(10.5, -9.8)), up, white, floor)
    shed = ring_of(at, -8, 5, -14.2, -11)
    m.block(shed, -SINK_M, up(8.8), (0.20, 0.36, 0.53), top_rgb=(0.36, 0.42, 0.46))
    front = Wall(m, shed[0], shed[1])
    front.patch(0.2, 2.2, up(6.4), up(8.6), (0.09, 0.19, 0.36), out=0.03)
    front.patch(6.6, 8.2, up(7.2), up(8.4), DARK_GLASS, "glass", out=0.03)
    for u, v, size in ((-15, 5, (2.4, 2.0, 1.3)), (-6, 7, (3.4, 2.4, 1.6)), (4, 8, (1.6, 1.6, 1.0))):
        m.box((*at(u, v), up(14.0)), size, CHALK, turn_deg=-25.5)
    _works_annex(m, ring_of(at, -20.6, -14.3, -17.3, -9.8), up)


def _sloping_wall(m: Model, w: Wall, up, rgb, floor: float) -> None:
    """The back wall of 559 5th Street. Its top edge as (metres along, height above the sea), left to right."""
    edge, thick = [(0, 14.8), (23.8, 14.8), (24.0, 13.9), (30.0, 10.9), (w.length, 10.9)], 0.35
    for (u0, z0), (u1, z1) in zip(edge, edge[1:]):
        z0, z1, (a, b), (c, d) = up(z0), up(z1), (w.at(u0), w.at(u1)), (w.at(u0, -thick), w.at(u1, -thick))
        m.quad("matte", [(*a, -SINK_M), (*b, -SINK_M), (*b, z1), (*a, z0)], rgb)
        m.quad("matte", [(*c, z0), (*a, z0), (*b, z1), (*d, z1)], (0.10, 0.10, 0.11))
        m.quad("matte", [(*d, floor), (*c, floor), (*c, z0), (*d, z1)], rgb)
    w.patch(0, w.length, 0, up(9.4), mix(rgb, (0.2, 0.2, 0.18), 0.22), out=0.02)  # the greyer plaster at the foot
    w.patch(0, 23.8, up(14.62), up(14.8), (0.10, 0.10, 0.11), out=0.03)
    if m.near:
        w.proud(0, 18.5, up(11.8), up(12.0), 0.15, rgb)
        w.proud(0, w.length, up(9.35), up(9.5), 0.12, rgb)
        w.proud(29.9, w.length, up(9.5), up(11.0), 0.2, rgb)


def _works_annex(m: Model, ring, up) -> None:
    """The low ribbed shed between 559 5th Street and the track, 10 m above the sea by the lidar."""
    look = Look((0.34, 0.355, 0.36), DARK_GLASS, (0.2, 0.2, 0.2), rib=0.6)
    shell(m, ring, up(10.4), look, lambda _w, i: [(up(7.6), up(8.9), [(1.2, 2.6), (4.4, 5.8)])] if i == EAST else [], roof=(0.42, 0.42, 0.41), lip=0.2)
    Wall(m, ring[0], ring[1]).patch(1.4, 4.6, up(6.4), up(9.4), (0.13, 0.15, 0.17), out=0.06)


# ------------------------------------------------------------------ right of the northbound train

@landmark("fourth_street", refs=[CAB_CAM, MAP + "368009894", MAP + "338402053"], near_m=400, show_m=1800)
def fourth_street(m: Model) -> None:
    """Along 4th Street: a white shop with a yellow door and the house beside it, three brown houses close together, two
    low sheds against the track, the brick brewery at Jefferson Street and the concrete works next to it."""
    up = m.site.up
    _white_shop(m, lot(-26.5, (-68.1, 66.1)), up)
    pale, brown = Look((0.56, 0.51, 0.53), DARK_GLASS, TRIM, blinds=0.5), Look((0.17, 0.085, 0.06), DARK_GLASS, (0.30, 0.22, 0.17))
    house(m, lot(-24.7, (-48.1, 53.5)), (-3.5, 3.4, -6.5, 6.5), up(5.0), up(11.4), up(13.4), pale, (0.40, 0.40, 0.42))
    rust = (0.14, 0.06, 0.045)
    house(m, lot(-26.5, (-32.6, 46.6)), (-8.6, 6.0, -3.3, 4.0), up(5.2), up(10.6), up(12.4), brown, rust)
    house(m, lot(-26.5, (-26.6, 52.2)), (-11.5, 3.1, -3.5, 3.8), up(5.3), up(10.6), up(12.4), brown, rust)
    house(m, lot(-26.5, (-34.3, 38.4)), (-14.5, 4.0, -3.5, 4.4), up(5.1), up(11.0), up(13.3), brown, rust)
    shed = Look((0.24, 0.26, 0.26), (0.10, 0.11, 0.12), split=9, blinds=0, lamps=0)
    shell(m, ring_of(lot(-26.6, (30.3, 6.9)), -9.6, 9.6, -3.8, 3.8), up(8.4), shed, _doors(up(5.4), up(7.6)), roof=(0.40, 0.40, 0.39), lip=0.05)
    shell(m, ring_of(lot(-24.9, (46.5, -1.7)), -6.7, 6.5, -3.3, 3.4), up(8.9), Look((0.56, 0.49, 0.36)), roof=(0.58, 0.53, 0.42), lip=0.1)
    brewery = Look((0.20, 0.06, 0.045), DARK_GLASS, (0.05, 0.05, 0.055))
    shell(m, ring_of(lot(-27.3, (20.8, -39.1)), -10.5, 8.2, -12.6, 17.6), up(11.8), brewery, _doors(up(4.9), up(8.6), 4.6, 3.2), roof=GRAVEL)
    _concrete_works(m, lot(-26.3, (40.2, -45.8)), up)


def _doors(low: float, high: float, bay: float = 3.2, wide: float = 2.3):
    """For shell(): the same opening over and over along each wall."""
    return lambda w, _i: [(low, high, even(w.length, max(1, int(w.length // bay)), wide))]


def _white_shop(m: Model, at, up) -> None:
    """680 4th Street: a flat white box whose west wall, seen from the train, has small square windows and a yellow door."""
    ring = ring_of(at, -11.8, 11.7, -13.6, 13.2)
    white = Look((0.66, 0.645, 0.63), DARK_GLASS, (0.2, 0.2, 0.2))

    def rows(w: Wall, i: int) -> list:
        return [(up(7.7), up(8.5), [(u, u + 0.9) for u in (3, 6.2, 9.4, 12.6, 15.8, 22.5)])] if i == WEST else []

    shell(m, ring, up(10.1), white, rows, roof=(0.60, 0.59, 0.58), lip=0.4)
    west = Wall(m, ring[3], ring[0])
    west.patch(18.6, 20.0, up(4.8), up(8.2), (0.50, 0.40, 0.01), out=0.04)
    for u, v in ((-6, 4), (2, -5), (6, 7), (-4, -9)) if m.near else ():
        m.box((*at(u, v), up(10.2)), (2.0, 1.6, 1.0), (0.46, 0.46, 0.45), turn_deg=-26.5)


def _concrete_works(m: Model, at, up) -> None:
    """The two-storey concrete works east of the brewery, taller at the back."""
    look = Look((0.47, 0.45, 0.39), (0.03, 0.035, 0.04), (0.12, 0.13, 0.13), split=0.9)

    def rows(w: Wall, _i: int) -> list:
        gaps = even(w.length, max(1, round(w.length / 4.6)), 2.6)
        return [(up(6.2), up(8.2), gaps), (up(10.2), up(12.4), gaps)]

    shell(m, ring_of(at, -11.9, 18.0, -15.2, 0.0), up(15.6), look, rows, roof=GRAVEL)
    shell(m, ring_of(at, -8.0, 18.0, 0.0, 15.3), up(14.0), look, rows, roof=CONCRETE)


# ------------------------------------------------------------------ the yard by the mouth of the tube

@landmark("port_shed", refs=[MAP + "250958276"], near_m=500, show_m=3500)
def port_shed(m: Model) -> None:
    """The first big thing on the right after the tube: a long shed of corrugated metal, its gable toward San Francisco,
    and behind it a 58 m lattice mast hung with dishes and antennas."""
    up, at = m.site.up, lot(-15.6, (0.0, 0.0))
    beige, slate, brown = (0.40, 0.335, 0.25), (0.115, 0.14, 0.19), (0.125, 0.08, 0.06)
    street, eave, ridge = up(3.9), up(14.3), up(18.9)
    ring = ring_of(at, -30.3, 30.2, -10.2, 10.1)
    walls = [Wall(m, ring[k], ring[(k + 1) % 4]) for k in range(4)]
    for k, rgb in ((SOUTH, beige), (EAST, beige), (NORTH, slate), (WEST, beige)):
        walls[k].draw(-SINK_M, eave, [], Look(rgb, rib=0.0 if k == SOUTH else 1.2))
    tiled(m, at, (-30.3, 30.2, -10.2, 10.1), eave, ridge, (False, False), over=0.5, rgb=brown, gable=beige)
    west, north, pale = walls[WEST], walls[NORTH], (0.46, 0.45, 0.43)
    west.patch(8.3, 14.2, street, street + 5.6, (0.50, 0.50, 0.50), out=0.06)       # the roller door
    west.patch(8.0, 12.9, eave - 1.2, eave + 2.2, pale, out=0.06)                   # a pale sheet high in the gable
    for u in (5.6, 15.6):
        west.patch(u, u + 0.8, street + 6.4, street + 7.1, DARK_GLASS, "glass", 0.07)
    for u, wide, rgb in ((4, 5, (0.07, 0.085, 0.12)), (13, 6, (0.09, 0.105, 0.14)), (24, 5, (0.07, 0.085, 0.12)), (41, 6, (0.10, 0.10, 0.12)), (50, 4, (0.16, 0.15, 0.18))):
        north.patch(u, u + wide, street, street + 5.2, rgb, out=0.06)               # its old doors toward the track
    if m.near:
        for k in range(1, 16):  # the seams of the roof sheets
            for side in (-1, 1):
                v = -0.05 + side * 10.5
                m.beam((*at(-30.6 + 3.8 * k, v), eave + 0.05), (*at(-30.6 + 3.8 * k, -0.05), ridge + 0.05), 0.08, mix(brown, (0, 0, 0), 0.3), "matte")
    _radio_mast(m, np.array([11370.1, 7769.8]) - m.site.at[:2], street, up(62.2))


def _radio_mast(m: Model, spot, foot: float, top: float) -> None:
    """A mast of three legs that draw together toward the top, tied by crossed bars. Its place and height are the
    lidar's. The film shows two dishes facing west high up and three rings of antennas below them."""
    steel, legs = (0.42, 0.43, 0.44), [np.array([np.cos(a), np.sin(a)]) for a in np.radians((90, 210, 330))]
    reach = lambda z: 2.6 - 1.9 * (z - foot) / (top - foot)  # noqa: E731
    leg = lambda k, z: (*(spot + legs[k % 3] * reach(z)), z)  # noqa: E731
    for k in range(3):
        m.beam(leg(k, foot - SINK_M), leg(k, top), 0.22, steel)
    levels = np.linspace(foot, top, 23 if m.near else 9)
    for i, (a, b) in enumerate(zip(levels, levels[1:])):
        for k in range(3):
            m.beam(leg(k + i % 2, a), leg(k + (i + 1) % 2, b), 0.1 if m.near else 0.16, steel)
            if m.near:
                m.beam(leg(k, b), leg(k + 1, b), 0.08, steel)
    for high in (20.5, 25.5, 30.5):
        for k in range(6 if m.near else 3):
            turn = np.radians(60 * k if m.near else 120 * k)
            x, y = spot + np.array([np.cos(turn), np.sin(turn)]) * (reach(foot + high) + 0.9)
            m.box((x, y, foot + high), (0.3, 0.45, 2.2), (0.58, 0.58, 0.57), turn_deg=np.degrees(turn))
    for high in (41.0, 50.5):
        x, y = spot + np.array([-1.0, 0.25]) * (reach(foot + high) + 0.6)
        m.tube([(x - 0.75, y + 0.2, foot + high), (x, y, foot + high)], 1.15, (0.60, 0.60, 0.59), "matte", 12 if m.near else 6)
        dish = Wall(m, (x - 0.76, y + 1.3), (x - 0.76, y - 0.9))  # its pale face looks west
        disc(m, dish, 1.1, foot + high, 1.15, (0.64, 0.64, 0.62), 0.01, 12 if m.near else 6)


if __name__ == "__main__":
    main("east")
