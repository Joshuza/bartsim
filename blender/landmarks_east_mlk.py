"""East Bay landmarks beside the Red Line from MacArthur station to the tunnel at Ashby: the children's
hospital, its car park, the old University High School, Phillips Temple and the MacArthur garage.

  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \\
      --python blender/landmarks_east_mlk.py -- childrens_main --shots data/landmarks/shots

Heights come from the lidar (height above sea level less the ground there). Shapes and colours were read off the
photos on the pages in refs and off the two Cab Cam ride films (north 5:26 to 5:56, south 1:33 to 1:43); none is used
as a picture on a model. Strong colours are painted at about 0.6 of the real ones, because the sim's light lifts them.
"""
from __future__ import annotations

import math
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_faces import DARK_STEEL, Look, Wall, disc, even, groups, rim, sides, storeys  # noqa: E402
from landmark_kit import (ASPHALT, CONCRETE, DARK_GLASS, GRAVEL, SINK_M, STEEL, WHITE, Model, Style, anticlockwise,  # noqa: E402
                          inset, landmark, longest_turn, main, mix, rect, simpler)

ROOF = (0.31, 0.31, 0.295)
BLACK = (0.02, 0.02, 0.022)
TILE = (0.30, 0.115, 0.065)  # red clay roof tiles
LEDGE, LEDGES = (0.14, 0.12, 0.105), (6.5, 9.7, 12.8)  # on the hospital's car park: their colour, and their heights over the ground


# ------------------------------------------------------------------ shapes these buildings share

def shell(m: Model, ring, top: float, look: Look, rows=None, low: float = -SINK_M, roof=ROOF, lip: float = 0.7) -> None:
    """A plain block with a flat roof behind a low parapet. rows(wall, number) gives the windows of each side."""
    ring = anticlockwise(ring)
    for i, (p, q) in enumerate(sides(ring)):
        w = Wall(m, p, q)
        w.draw(low, top, rows(w, i) if rows else [], look)
    m.flat(ring, top - lip, roof)
    rim(m, ring, top - lip, top, look.wall)


def plain_rows(first: float, storey: float, count: int, bay: float = 4.2, wide: float = 1.9):
    """Even rows of windows for shell(). From far away one window stands for three, to save triangles."""
    def rows(w: Wall, _i: int) -> list:
        n = max(1, round(w.length / bay / (1 if w.m.near else 3)))
        gaps = even(w.length, n, wide if w.m.near else wide * 2.4) if w.length > 6 else []
        return storeys(first, storey, count, 0.9, 2.6, gaps)
    return rows


def arch(w: Wall, u: float, z: float, half: float, rise: float, rgb, out: float, mat: str = "matte") -> None:
    """The rounded top of an opening: half an oval standing on the line at height z."""
    t = np.linspace(0, math.pi, 9 if w.m.near else 5)
    w.m.quad(mat, [(*w.at(u + half * math.cos(a), out), z + rise * math.sin(a)) for a in t], rgb)


def hood(w: Wall, u: float, z: float, half: float, wide: float, out: float, rgb) -> None:
    """A raised band round an arch, such as the plaster rings on old Spanish fronts."""
    t = np.linspace(0, math.pi, 9)
    for a, b in zip(t, t[1:]):
        (a0, a1), (b0, b1) = [[(u + r * math.cos(k), z + r * math.sin(k)) for r in (half, half + wide)] for k in (a, b)]
        w.m.quad("matte", [(*w.at(p[0], out), p[1]) for p in (a0, a1, b1, b0)], rgb)
        w.m.quad("matte", [(*w.at(a1[0]), a1[1]), (*w.at(b1[0]), b1[1]), (*w.at(b1[0], out), b1[1]), (*w.at(a1[0], out), a1[1])], rgb)


def tiled(m: Model, spot, box, eave: float, ridge: float, hips=(True, True), over: float = 0.6, rgb=TILE, gable=CONCRETE) -> None:
    """A sloping tile roof on a box (u0, u1, v0, v1) of spot()'s own metres, its ridge along the longer way. hips says
    which ends slope too; an end that does not is closed by an upright gable."""
    u0, u1, v0, v1 = box[0] - over, box[1] + over, box[2] - over, box[3] + over
    along_u = u1 - u0 > v1 - v0
    half = min(u1 - u0, v1 - v0) / 2
    if along_u:
        mid, ends = (v0 + v1) / 2, (u0 + half * hips[0], u1 - half * hips[1])
        corners, tops = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], [(ends[0], mid), (ends[1], mid)]
    else:
        mid, ends = (u0 + u1) / 2, (v0 + half * hips[0], v1 - half * hips[1])
        corners, tops = [(u1, v0), (u1, v1), (u0, v1), (u0, v0)], [(mid, ends[0]), (mid, ends[1])]
    a, b, c, d = [(*spot(*p), eave) for p in corners]
    e, f = [(*spot(*p), ridge) for p in tops]
    for face in ([a, b, f, e], [c, d, e, f], *([[d, a, e]] if hips[0] else []), *([[b, c, f]] if hips[1] else [])):
        up = np.cross(np.subtract(face[1], face[0]), np.subtract(face[2], face[0]))[2] > 0
        m.quad("matte", face if up else face[::-1], rgb)
    for end, (p, q, top) in enumerate(((corners[3], corners[0], tops[0]), (corners[1], corners[2], tops[1]))):
        if hips[end]:
            continue
        step = np.array([over, 0] if along_u else [0, over]) * (1 if end == 0 else -1)  # back under the eaves, to the wall
        face = [(*spot(*(np.array(c) + step)), z) for c, z in ((p, eave), (q, eave), (top, ridge))]
        out = np.subtract(spot(*(np.array(p) - step)), spot(*p))
        faces_out = np.dot(np.cross(np.subtract(face[1], face[0]), np.subtract(face[2], face[0]))[:2], out) > 0
        m.quad("matte", face if faces_out else face[::-1], gable)
    foot = [spot(*p) for p in corners]
    m.flat(foot, eave - 0.02, mix(rgb, BLACK, 0.5), down=True)


# ------------------------------------------------------------------ the children's hospital, 52nd Street

CREAM = (0.60, 0.47, 0.29)
SALMON = (0.36, 0.13, 0.075)
NAVY = (0.02, 0.03, 0.10)
PEOPLE = [(0.50, 0.15, 0.015), (0.42, 0.025, 0.02), (0.12, 0.03, 0.22), (0.01, 0.16, 0.42), (0.24, 0.34, 0.01)]
HOSPITAL = ["https://localwiki.org/oakland/Children%27s_Hospital_Oakland",
            "https://www.ucsf.edu/news/2023/11/426521/ucsf-benioff-oakland-convenes-historic-design-advisory-group",
            "https://commons.wikimedia.org/wiki/File:UCSF_Benioff_Children%27s_Hospital_Oakland.jpg"]


@landmark("childrens_main", refs=HOSPITAL, near_m=500, show_m=3500)
def childrens_main(m: Model) -> None:
    """The main hospital: a sand-coloured 1982 block with dark strips of window and a cut-off corner over a glass lobby,
    the taller-looking emergency block beside it, and the older wings behind. Every height is the lidar's."""
    up = m.site.up
    look = Look(CREAM, (0.045, 0.06, 0.075), DARK_STEEL, depth=0.25, split=0.95, blinds=0.1)
    tower = [(-49.5, -12), (9, -3), (2.5, 37.7), (-30.7, 32.6), (-49.8, 10.5)]
    shell(m, tower, up(51.0), look, _tower_rows)
    m.block(inset(np.array(tower, float), 5), up(50), up(52), mix(CREAM, WHITE, 0.1), top_rgb=ROOF)
    m.block(rect(25, 28, (-11, 13), 9), up(52), up(54.3), CREAM, top_rgb=ROOF)
    m.block(rect(11, 26, (-6, 13), 9), up(54.3), up(58.4), mix(CREAM, WHITE, 0.15), top_rgb=ROOF)
    _hospital_wings(m, up, replace(look, bars=0))
    _hospital_corner(m, up, look)
    east = Wall(m, tower[1], tower[2])
    if m.near:
        turn = math.degrees(math.atan2(east.n[1], east.n[0]))
        m.sign("UCSF Benioff Children's Hospital Oakland", (*east.at(24, 0.12), up(49.6)), turn, 0.95, NAVY, width=22)
        _people(east, 37.5, up(49.6), 0.8)
        m.roof_plant(inset(np.array(tower, float), 6), up(52), 12, 2.0)


def _tower_rows(w: Wall, i: int) -> list:
    """Window strips of the big block, floors read off the street photo: 17 and 13 m up all round, 9 m on 52nd Street."""
    if i == 0:  # toward the freeway: one short strip near the corner, then long ones, as at 5:47.8 of the northbound film
        gaps = [(7, 11.5), *[(a + 13, b + 13) for a, b in groups(w.length - 13, 4, (1.9, 3.8, 3.0), 0.45)]]
        return [(12.9, 14.8, gaps), (17.0, 18.9, gaps)]
    n = max(1, round(w.length / 11.5))
    gaps = groups(w.length, n, (1.9, 3.8, 3.0), 0.45) if i != 2 else groups(w.length, 3, (1.9, 3.8), 1.5)
    rows = [(12.9, 14.8, gaps), (17.0, 18.9, gaps)]
    return [(8.7, 10.6, gaps), *rows] if i == 2 else rows


def _hospital_wings(m: Model, up, look: Look) -> None:
    """The wings behind and beside the big block. Their own windows hardly show from the train and are ASSUMED."""
    brick = Look((0.40, 0.29, 0.19), DARK_GLASS, WHITE, bars=0, blinds=0.3)  # the 1920s baby hospital is tan brick
    shell(m, [(-12, -15.5), (55, -5), (53.6, 4.6), (-13.5, -6)], up(47), look, plain_rows(1.5, 4.0, 4))
    m.block(rect(30, 7, (10, -6), 9), up(46.3), up(48.6), CREAM, top_rgb=ROOF)
    shell(m, [(-9.5, -56.7), (4.5, -54.6), (-0.8, -13), (-15, -14)], up(41.8), look, plain_rows(0.6, 4.0, 3))
    shell(m, [(45.1, -9.8), (49.7, -39.2), (51.3, -43.2), (57.1, -44.3), (60.3, -37.7), (55, -5)], up(40.4), brick, plain_rows(0.6, 3.6, 3))
    old = [(9, 5), (45, 10.5), (40, 43.7), (4, 38)]
    shell(m, old, up(41.4), brick, plain_rows(0.6, 3.9, 3))
    shell(m, [(44, 10.4), (54.8, 11.9), (48.5, 45.1), (39, 43.6)], up(38), brick, plain_rows(0.6, 4.0, 2))
    foot, along, deep = np.array([9.0, 5.0]), np.array([0.988, 0.153]), np.array([-0.153, 0.988])
    tiled(m, lambda u, v: foot + along * u + deep * v, (3, 30, 3, 30), up(41.5), up(45.5), rgb=mix(TILE, BLACK, 0.35))
    bridge = np.array([(2.2, 37.5), (8.4, 38.5), (5.0, 59.0), (-1.2, 58.0)])  # over 52nd Street to the outpatient building
    for p, q in (sides(bridge)[1], sides(bridge)[3]):
        Wall(m, p, q).draw(up(36.9), up(41.3), [(up(38.2), up(40.3), even(20.8, 5, 3.4))], look)
    m.flat(bridge, up(41.3), ROOF)
    m.flat(bridge, up(36.9), mix(CREAM, BLACK, 0.4), down=True)


def _hospital_corner(m: Model, up, look: Look) -> None:
    """What the train passes: the emergency block with the hospital's sign, the glass lobby, and the low service wing."""
    sign_wall, west = Wall(m, (-58.9, 8.7), (-64.1, 1.4)), Wall(m, (-61.7, 0.6), (-58.6, -14.2))

    def rows(w: Wall, i: int) -> list:
        if np.allclose(w.p, west.p):
            return [(4.2, 6.6, [(3.5, 5.6)]), (9.3, 10.4, [(2.2, 12.6)])]
        return [(0.0, 3.4, [(2.6, 6.8)]), (7.4, 9.4, [(2.8, 5.4)])] if np.allclose(w.p, sign_wall.p) else []

    shell(m, [(-58.9, 8.7), (-64.1, 1.4), (-61.7, 0.6), (-58.6, -14.2), (-49, -13.2), (-49.3, 10.6), (-53.4, 10)], up(45.4), look, rows)
    lobby, bay = [(-44.2, 22.5), (-53.4, 10), (-49.3, 10.6), (-38.5, 23.4)], [(-30.7, 32.6), (-36, 29.9), (-35.6, 26.8)]
    glass = Style("curtain", glass=(0.05, 0.075, 0.08), frame=(0.04, 0.10, 0.10), bay=1.5, storey=3.1, fin=0.08, blinds=0.0, lamps=0.12)
    for p, q in (*sides(lobby)[:2], *sides(bay)[:2]):
        w = Wall(m, p, q)
        w.patch(0, w.length, -SINK_M, 0.5, SALMON)
        m.wall(p, q, 0.5, 6.4, glass)
        w.draw(6.4, up(38), [], look)
    m.flat(lobby, up(38), ROOF)
    m.flat(bay, up(38), ROOF)
    _hospital_service(m, up, look)
    if not m.near:
        return
    door = Wall(m, lobby[0], lobby[1])
    door.proud(1.0, 1.5, 0, 14.8, 0.7, SALMON)
    door.proud(1.6, 7.0, 3.6, 4.6, 3.2, (0.04, 0.13, 0.11))
    door.proud(7.0, 8.3, -1, 5.8, 3.4, SALMON)
    _people(sign_wall, 4.5, up(43.0), 1.25)
    turn = math.degrees(math.atan2(sign_wall.n[1], sign_wall.n[0]))
    for text, z, wide in (("UCSF Benioff Children's", 41.2, 7.4), ("Hospital", 40.3, 2.7), ("Oakland", 39.4, 2.4)):
        m.sign(text, (*sign_wall.at(4.5, 0.12), up(z)), turn, 0.6, NAVY, width=wide)
    m.sign("EMERGENCY", (*sign_wall.at(4.7, 0.1), 3.9), turn, 0.3, SALMON, width=2.6)


def _people(w: Wall, middle: float, z: float, tall: float) -> None:
    """The hospital's badge: five children in five colours holding hands."""
    for k, rgb in enumerate(PEOPLE):
        u, s = middle + (k - 2) * tall * 0.95, tall * (1.2 if k == 2 else 1.0)
        disc(w.m, w, u, z + s * 0.42, s * 0.17, rgb, 0.1, 10)
        w.patch(u - s * 0.46, u + s * 0.46, z + 0.04 * s, z + 0.2 * s, rgb, out=0.1)
        w.patch(u - s * 0.16, u + s * 0.16, z - 0.2 * s, z + 0.3 * s, rgb, out=0.12)
        for side in (-1, 1):
            foot, hip = [(u + side * s * x, z - 0.6 * s) for x in (0.12, 0.34)], [(u + side * s * x, z - 0.15 * s) for x in (0.16, 0.0)]
            corners = [(*w.at(a, 0.1), b) for a, b in (*foot, *hip)]
            w.m.quad("matte", corners if side > 0 else corners[::-1], rgb)


def _hospital_service(m: Model, up, look: Look) -> None:
    """The low west side by the freeway: a delivery bay, metal louvres, a wide barred window, and the white oxygen tank before its screen.
    Seen at 5:47.8 north and 1:42 south; the two windows on the west walls are ASSUMED to stand where they do."""
    grey, rust = (0.32, 0.31, 0.30), (0.22, 0.09, 0.055)
    shell(m, [(-58.6, -14.2), (-44.6, -23.9), (-35.8, -22.6), (-13, -19), (-14, -7), (-49, -12)], up(40.4), look,
          lambda w, i: [(0.0, 4.2, [(1.5, 6.0)])] if i == 0 else [])
    shell(m, [(-31.2, -44.8), (-9, -41.5), (-14, -14), (-37, -17)], up(38.8), look, lambda w, i: [(3.0, 6.4, [(11.5, 18.5)])] if i == 3 else
          ([(0.4, 6.4, [(0.6, 5.2)])] if i == 0 else []))
    south = Wall(m, (-31.2, -44.8), (-9, -41.5))
    for u0, u1, rgb in ((10.0, 14.6, grey), (19.0, 21.8, rust)):
        south.patch(u0, u1, 0.5, 6.6, rgb, out=0.1 if m.near else 0.5)
        for k in range(int((u1 - u0) / 0.5) if m.near else 0):
            south.patch(u0 + k * 0.5, u0 + k * 0.5 + 0.12, 0.5, 6.6, mix(rgb, BLACK, 0.5), out=0.15)
    for p, q in sides([(-48, -28), (-45.5, -44), (-37, -43), (-39, -27)]):
        if p[0] == -37:  # the screen round the machinery is three walls, open toward the hospital
            continue
        w = Wall(m, p, q)
        w.proud(0, w.length, -SINK_M, 5.2, 0.35, CREAM, back=0.01)
        w.proud(0, w.length, 5.2, up(41), 0.35, (0.48, 0.49, 0.51), back=0.01)
    m.tube([(-50.8, -32.8, 0.3), (-50.8, -32.8, up(38.4)), (-50.8, -32.8, up(39))], [1.45, 1.45, 0.5], WHITE, "matte", 12 if m.near else 6)


@landmark("childrens_garage", refs=["https://oaklandca.s3.us-west-1.amazonaws.com/oakca1/groups/ceda/documents/report/oak042321.pdf",
                                    "https://commons.wikimedia.org/wiki/File:UCSF_Benioff_Children%27s_Hospital_Oakland_outpatient_center_1.jpg",
                                    "https://www.openstreetmap.org/way/71673551"], near_m=450, show_m=3000)
def childrens_garage(m: Model) -> None:
    """The hospital's car park on MLK Jr Way, by The Ratcliff Architects, 1993: a pink stair block with no windows but a
    tall slot and a round one, a blank yellow wall, three long dark ledges across both, white metal shapes on top and open
    decks behind. Off figures 51 and 52 (page 64) of the city's historic report in refs, and the Cab Cam at 5:49 north
    and 1:41 south for the blue PARKING sign, which is newer. The east end is ASSUMED."""
    up, yellow, pink = m.site.up, (0.46, 0.42, 0.25), (0.45, 0.31, 0.31)
    tan = Style("deck", wall=(0.46, 0.37, 0.26), bay=8.5, storey=3.2, fin_every=1)
    body = np.array([(-45.5, -27.2), (57, -10.4), (50.3, 23.5), (-52.6, 5.1), (-58.2, -3.9)])
    roof = up(41.2)
    for i, (p, q) in enumerate(sides(body)):
        if i in (1, 2):
            m.wall(p, q, -0.4, roof, tan)
            Wall(m, p, q).patch(0, float(np.hypot(*(q - p))), -SINK_M, -0.4, tan.wall)
            m.panel(p, q, roof, up(42.3), tan.wall)
        elif i == 0:
            m.panel(p, q, -SINK_M, up(42.3), tan.wall)
    m.flat(body, roof, (0.33, 0.33, 0.32))
    rim(m, body, roof, up(42.3), tan.wall)
    strip = [(50.3, 23.5), (49.3, 28.4), (-53.4, 10.2), (-52.6, 5.1)]  # the lower decks along the north side
    for p, q in sides(strip)[:3]:
        m.wall(p, q, -0.4, up(38.2), tan)
        m.panel(p, q, -SINK_M, -0.4, tan.wall)
    m.flat(anticlockwise(strip), up(38.2), (0.33, 0.33, 0.32))
    front = Wall(m, (-62.1, 3.2), (-45.5, -27.2))
    slot, top = 8.6, up(45.2)
    stair = [front.at(0), front.at(slot), front.at(slot, -6.5), (-52.6, 5.1)]
    m.block(stair, -SINK_M, top, pink, top_rgb=ROOF)
    front.patch(slot, 10.6, -SINK_M, up(42.5), BLACK, out=-1.5)
    m.block([front.at(10.6), front.at(front.length), front.at(front.length, -2.5), front.at(10.6, -2.5)], -SINK_M, up(43.2), yellow)
    m.block([front.at(slot, -0.4), front.at(10.6, -0.4), front.at(10.6, -4), front.at(slot, -4)], up(42.0), up(44.0), (0.03, 0.10, 0.025))  # plants in the gap
    _garage_front(m, front, top)
    _garage_crown(m, front, top)
    north = Wall(m, stair[3], stair[0])  # the ledges run on round the corner
    for z in LEDGES if m.near else ():
        north.proud(north.length - 2.2, north.length + 1.1, z, z + 0.22, 1.1, LEDGE, back=0.01)
    if m.near:
        for k in range(8):  # lamps down the middle of the roof
            x, y = (-40 + 12.5 * k, -6 + 2.0 * k)
            m.tube([(x, y, roof), (x, y, roof + 5.5)], 0.09, STEEL, sides=4)
            m.box((x, y, roof + 5.4), (1.6, 0.4, 0.15), STEEL)


def _garage_front(m: Model, w: Wall, top: float) -> None:
    """The slot and the round window of the stair block, the ledges, the shop under its awning, and the sign."""
    blue, louvre = (0.02, 0.035, 0.13), (0.07, 0.07, 0.075)
    w.patch(0.9, 1.7, 0.4, top - 0.9, louvre, out=0.05)
    for z in LEDGES:
        if m.near:
            w.proud(-1.1, 15.5, z, z + 0.22, 1.1, LEDGE, back=0.01)
        else:
            w.patch(0, 15.5, z - 0.1, z + 0.3, LEDGE, out=0.4)
    w.patch(13.5, 23.5, 0, 3.0, BLACK, "glass", out=0.3)
    disc(m, w, 6.4, top - 1.9, 0.62, louvre, 0.06, 16 if m.near else 6)
    if not m.near:
        w.patch(30.2, 32.0, 4.8, 13.6, blue, out=0.6)
        return
    w.proud(12.5, 24.5, 3.0, 3.7, 1.8, (0.34, 0.37, 0.03))
    w.proud(11.5, 30, 4.5, 4.75, 2.2, (0.55, 0.57, 0.58))
    for k in range(20):  # the small bolts left standing on the yellow wall
        u, z = 16.8 + 3.1 * (k % 5) + 0.9 * (k // 5 % 2), 6.6 + 2.2 * (k // 5)
        w.patch(u, u + 0.16, z, z + 0.16, LEDGE, out=0.04)
    w.proud(31.0, 31.35, 4.8, 13.6, 2.0, blue, back=0.4)  # the sign is a blade, read from up and down the street
    side = math.degrees(math.atan2(w.n[1], w.n[0]))
    for facing, u in ((side + 90, 31.37), (side - 90, 30.98)):
        for k, letter in enumerate("PARKING"):
            m.sign(letter, (*w.at(u, 1.2), 11.3 - k * 0.95), facing, 0.65, WHITE, thick=0.04)


def _garage_crown(m: Model, w: Wall, top: float) -> None:
    """The white metal shapes on the stair block: a horn that swells up and leans out over the street, 2.5 m high in the
    Cab Cam, and a curling ribbon beside it. A big lamp stands at the far end of the yellow wall."""
    white, drum = (0.55, 0.57, 0.58), (0.22, 0.23, 0.24)
    horn = [(*w.at(3.6, out), top + z) for out, z in ((-2.9, -0.2), (-2.7, 0.7), (-2.5, 1.5), (-2.1, 2.1), (-1.4, 2.4))]  # tube() cannot start dead upright and bend
    m.tube(horn, [0.95, 0.5, 0.36, 0.45, 0.7], white, "matte", 10 if m.near else 5)
    disc(m, w, 3.6, horn[-1][2], 0.69, drum, -1.39, 10 if m.near else 5)
    end = w.at(31.8, -1.2)
    m.box((*end, top - 2.2), (0.3, 0.3, 1.8), drum)
    m.box((*end, top - 0.4), (1.5, 1.1, 1.0), drum, turn_deg=math.degrees(math.atan2(w.d[1], w.d[0])))
    if m.near:
        curl = [(*w.at(4.6 + 0.4 * k, -1.8), top + 0.45 + 0.4 * math.sin(1.3 * k)) for k in range(9)]
        m.tube(curl, 0.13, white, "matte", 6)


# ------------------------------------------------------------------ University High School, now the senior centre

PINK, PLASTER = (0.68, 0.49, 0.41), (0.74, 0.70, 0.64)
SCHOOL = ["https://npgallery.nps.gov/GetAsset/e415c4bf-8ca2-42fa-9bee-a6696c2de09f", "https://en.wikipedia.org/wiki/University_High_School_(Oakland,_California)",
          "https://localwiki.org/oakland/University_High_School"]


@landmark("north_oakland_senior_center", refs=SCHOOL, near_m=500, show_m=3500)
def north_oakland_senior_center(m: Model) -> None:
    """University High School, 1923, later Merritt College, where the Black Panther Party began: pink walls and red tiles like a
    mission, a gabled hall and a white bell tower at the north end of a long arcade. Plan and parts as in its National Register
    form. u is metres south along the street front, v metres back from it."""
    start, along = np.array([-46.5, 82.4]), np.array([0.1717, -0.9851])
    back = np.array([-along[1], along[0]])

    def spot(u, v):
        return start + along * u + back * v

    def box(u0, u1, v0, v1):
        return [spot(u0, v0), spot(u1, v0), spot(u1, v1), spot(u0, v1)]

    look = Look(PINK, (0.05, 0.06, 0.065), (0.40, 0.36, 0.31), depth=0.3, split=0.9, blinds=0.25)
    quiet = replace(look, bars=0)  # the back of the school is out of the train's sight: plain panes save triangles
    two, one = plain_rows(0.6, 4.4, 2, 5.0, 2.8), plain_rows(0.6, 4.4, 1, 5.0, 2.8)
    front = Wall(m, spot(28.5, 0), spot(132.9, 0))
    for p, q in sides(box(28.5, 132.9, 0, 14))[1:]:
        w = Wall(m, p, q)
        w.draw(-SINK_M, 9.4, two(w, 0), quiet)
    _school_arcade(front, look)
    tiled(m, spot, (28.5, 134, 0, 14), 9.4, 12.3, (False, False), gable=PINK)
    shell(m, box(27, 133, 35, 50), 10.6, quiet, two, roof=GRAVEL)                       # the rear classrooms
    shell(m, box(0, 38, 44.4, 56.4), 10.4, quiet, two, roof=GRAVEL)
    for part, top, rows in (((48, 108, 50, 59), 5.5, one), ((55.5, 61.4, 14, 35), 4.2, None), ((99.7, 105.4, 14, 35), 4.2, None),
                            ((75.2, 87.3, 14, 35), 9.4, one), ((-11, 0, 44.6, 57), 6.4, one)):
        shell(m, box(*part), top, quiet, rows, roof=GRAVEL)
    for part, eave, ridge in (((132.9, 146, -5.8, 50), 10.0, 12.9), ((146, 178, 44, 56.7), 9.6, 12.2), ((178, 195.3, 9, 63), 5.6, 7.0), ((0, 27, 32, 44.4), 12.2, 15.2)):
        shell(m, box(*part), eave, quiet, two if eave > 6 else one, lip=0.05)
        tiled(m, spot, part, eave, ridge, rgb=TILE if eave > 6 else GRAVEL)
    _school_hall(m, spot, look)
    _school_tower(m, spot, look)


def _school_arcade(w: Wall, look: Look) -> None:
    """Two long rows of nine bays, each a wide arched window under a smaller one, either side of the main door."""
    m, door, bay = w.m, 4.0, (w.length - 8.0) / 18
    mids = [bay * (k + 0.5) for k in range(9)] + [w.length - bay * (k + 0.5) for k in range(8, -1, -1)]
    w.draw(-SINK_M, 9.4, [(1.3, 4.5, [(u - 1.8, u + 1.8) for u in mids]), (6.7, 8.5, [(u - 1.2, u + 1.2) for u in mids])], look)
    middle = w.length / 2
    for u in mids:
        arch(w, u, 4.5, 1.8, 0.75, look.glass, 0.05 if m.near else 0.2, "glass")
    arch(w, middle, 9.6, door, 2.2, PINK, 0.75)  # the curved parapet over the door
    if not m.near:
        w.patch(middle - 1.5, middle + 1.5, 0.5, 4.6, BLACK, out=0.7)
        return
    for u in [bay * k for k in range(10)] + [w.length - bay * k for k in range(10)]:
        a, b = max(u - 0.4, 0), min(u + 0.4, w.length)
        w.proud(a, b, -0.5, 5.9, 0.28, PINK)
        w.proud(a - 0.1 if a else 0, b, 5.9, 6.4, 0.4, PLASTER)
    for u0, u1, z0, z1 in ((middle - door, middle - 1.5, 0, 9.7), (middle + 1.5, middle + door, 0, 9.7), (middle - 1.5, middle + 1.5, 4.9, 9.7)):
        w.proud(u0, u1, z0, z1, 0.7, PINK)
    w.proud(middle - 4.2, middle + 4.2, 5.5, 6.0, 1.0, PLASTER)
    arch(w, middle, 8.0, 0.8, 0.9, mix(PINK, BLACK, 0.45), 0.74)
    w.patch(middle - 0.8, middle + 0.8, 6.7, 8.0, mix(PINK, BLACK, 0.45), out=0.74)
    w.patch(middle - 1.5, middle + 1.5, 0, 4.9, BLACK, out=0.05)
    for k in range(5):
        w.proud(middle - 3, middle + 3, -1, 0.8 - k * 0.18, 1.2 + k * 0.4, CONCRETE)


def _school_hall(m: Model, spot, look: Look) -> None:
    """The auditorium: a gable to the street with a tall shallow arch round its door, five high windows on 58th Street."""
    wide, eave, peak = 20.6, 10.2, 14.8
    front, north, south = Wall(m, spot(0, 0), spot(wide, 0)), Wall(m, spot(0, 33), spot(0, 0)), Wall(m, spot(wide, 0), spot(wide, 33))
    slim = [(2.4, 3.2), (17.4, 18.2)]
    front.draw(-SINK_M, eave, [(1.6, 3.2, [(u - 0.1, v + 0.1) for u, v in slim]), (5.4, 7.0, slim)], look)
    north.draw(-SINK_M, eave, [(2.6, 8.4, even(33, 5, 2.4))], look)
    south.draw(-SINK_M, eave, [], look)
    tiled(m, spot, (0, wide, 0, 33), eave, peak, (False, False), over=0.35, gable=PINK)
    mid, shade = wide / 2, mix(PINK, BLACK, 0.16)
    step = 0.05 if m.near else 0.3
    front.patch(mid - 3.3, mid + 3.3, 0.8, 8.2, shade, out=step)
    arch(front, mid, 8.2, 3.3, 3.3, shade, step)
    front.patch(mid - 1.2, mid + 1.2, 0.9, 4.4, BLACK, out=step * 2)
    if not m.near:
        return
    hood(front, mid, 8.2, 3.3, 0.35, 0.2, PINK)
    for u in (mid - 2.2, mid + 1.6):
        front.proud(u, u + 0.6, 0.8, 5.0, 0.35, PINK)
    for z, half in ((5.0, 2.6), (9.6, 1.5)):  # ledges over the door and over the niche
        front.proud(mid - half, mid + half, z, z + 0.45, 0.5, PLASTER)
    front.patch(mid - 0.6, mid + 0.6, 6.2, 8.1, BLACK, out=0.12)
    arch(front, mid, 8.1, 0.6, 0.6, BLACK, 0.12)
    for k in range(6):
        front.proud(mid - 3.6, mid + 3.6, -1, 0.9 - k * 0.17, 1.0 + k * 0.4, CONCRETE)
    for k in range(6):
        u = min(max(33 * k / 5, 0.4), 32.6)
        north.proud(u - 0.4, u + 0.4, -0.5, 8.6, 0.28, PINK)


def _school_tower(m: Model, spot, look: Look) -> None:
    """The bell tower: a square pink foot and an eight-sided white belfry, open in arches under a low tiled cap."""
    foot = [spot(20.6, -0.6), spot(28.6, -0.6), spot(28.6, 7.4), spot(20.6, 7.4)]
    shell(m, foot, 13.0, look, lambda w, i: [(0.8, 3.6, [(2.8, 5.2)]), (6.4, 8.2, [(3.5, 4.5)])] if i == 0 else [])
    middle, low, high = spot(24.6, 3.4), 13.4, 17.9

    def ring(radius):
        t = np.radians(np.arange(8) * 45 + 22.5 - 9.9)
        return middle + radius * np.column_stack([np.cos(t), np.sin(t)])

    m.block(ring(3.5), 12.2, low, PLASTER)
    white = Look(PLASTER, (0.10, 0.095, 0.09), depth=0.6, bars=0, blinds=0, lamps=0)
    for p, q in sides(ring(2.95)):
        w = Wall(m, p, q)
        mid = w.length / 2
        w.draw(low, high, [(low + 0.3, low + 3.1, [(mid - 0.75, mid + 0.75)])], white)
        arch(w, mid, low + 3.1, 0.75, 0.75, white.glass, 0.04 if m.near else 0.15)
        if m.near:
            w.proud(0, 0.22, low, high, 0.16, PLASTER)
            w.proud(w.length - 0.22, w.length, low, high, 0.16, PLASTER)
    m.block(ring(3.45), high, high + 0.45, PLASTER, under=True)
    m.loft([(ring(3.5), high + 0.45), (ring(0.1), high + 1.9)], TILE, smooth=False)


# ------------------------------------------------------------------ Phillips Temple, and the garage at MacArthur

@landmark("phillips_temple", refs=["https://theclio.com/entry/42133", "https://berkeleyplaques.org/?p=5403"], near_m=400, show_m=2500)
def phillips_temple(m: Model) -> None:
    """The Lorin Theater, a 1920 picture house that became a church in 1954: an apricot front with a row of arches under a white
    cornice, and a pale ribbed side that the train sees over the Ashby car park (5:55 of the northbound film)."""
    up, apricot = m.site.up, (0.44, 0.215, 0.115)
    ring = np.array([(-18.3, -8.4), (14.8, -3.1), (20.3, 14.5), (-20.8, 7.8)])
    top, pale = up(41.4), (0.58, 0.49, 0.38)
    front, south = Wall(m, ring[1], ring[2]), Wall(m, ring[0], ring[1])
    look = Look(apricot, DARK_GLASS, WHITE, depth=0.25, split=0.6, blinds=0.2)
    front.draw(-SINK_M, top, [(0.0, 3.9, [(5.0, 13.6)]), (6.0, 7.5, [(1.95, 2.85), (8.3, 9.0), (9.9, 10.6), (15.9, 16.8)])], look)
    for p, q in (sides(ring)[2], sides(ring)[3]):
        m.panel(p, q, -SINK_M, top, pale)
    south.patch(0, south.length, -SINK_M, top, mix(pale, BLACK, 0.35))
    for k in range(11):  # the pale uprights of the side wall; ten of them are counted off the film, spaced evenly
        u = (south.length - 1.7) * k / 10
        (south.proud(u, u + 1.7, -0.5, top - 0.4, 0.45, pale) if m.near else south.patch(u, u + 1.7, -0.5, top - 0.4, pale, out=0.4))
    m.flat(ring, top - 0.6, ASPHALT)
    rim(m, ring, top - 0.6, top, pale)
    annex = [(-7.0, -16.5), (11.5, -13.6), (14.5, -3.6), (-8.4, -7.2)]
    shell(m, annex, up(33.2), Look((0.40, 0.23, 0.15), DARK_GLASS, DARK_STEEL), lambda w, i: [(0.9, 2.9, even(w.length, 3, 1.8))] if i == 1 else [])
    _temple_front(m, front, top, apricot)


def _temple_front(m: Model, w: Wall, top: float, apricot) -> None:
    """Arches with round windows, the white cornice and cross, and the name over the door."""
    if not m.near:
        w.patch(0, w.length, top - 1.4, top, WHITE, out=0.4)
        for u in (6.4, 8.5, 10.6, 12.7):
            arch(w, u, 9.0, 0.5, 0.6, WHITE, 0.4)
        return
    for z0, z1, out in ((top - 0.45, top + 0.05, 1.0), (top - 1.0, top - 0.45, 0.65), (top - 1.35, top - 1.0, 0.3), (top - 2.3, top - 2.1, 0.15)):
        w.proud(-0.3 if out > 0.5 else 0, w.length + (0.3 if out > 0.5 else 0), z0, z1, out, WHITE)
    trim = mix(apricot, WHITE, 0.08)
    for u in (2.4, 6.4, 8.5, 10.6, 12.7, 16.4):
        hood(w, u, 8.9, 0.85, 0.2, 0.14, trim)
        for edge in (u - 1.05, u + 0.85):
            w.proud(edge, edge + 0.2, 5.4, 8.9, 0.14, trim)
        if 5 < u < 14:
            disc(m, w, u, 9.1, 0.46, WHITE, 0.05)
            disc(m, w, u, 9.1, 0.36, (0.07, 0.09, 0.10), 0.09)
    for u in (2.4, 16.4):  # little iron balconies
        w.proud(u - 0.75, u + 0.75, 5.7, 5.8, 0.6, WHITE)
        w.proud(u - 0.75, u + 0.75, 6.5, 6.58, 0.6, WHITE, back=0.54)
        for k in range(7):
            w.proud(u - 0.75 + k * 0.24, u - 0.71 + k * 0.24, 5.8, 6.5, 0.6, WHITE, back=0.55)
    w.proud(9.37, 9.53, 5.7, 8.5, 0.35, WHITE, back=0.2)
    w.proud(8.75, 10.15, 7.5, 7.66, 0.35, WHITE, back=0.2)
    turn = math.degrees(math.atan2(w.n[1], w.n[0]))
    m.sign("Phillips Temple C.M.E. Church", (*w.at(9.3, 0.12), 4.75), turn, 0.62, WHITE, width=9.2)


@landmark("macarthur_garage", refs=["https://sf.streetsblog.org/2014/09/12/costly-new-parking-garages-still-gobbling-up-land-at-bart-stations",
                                    "https://www.openstreetmap.org/way/307392733"], near_m=450, show_m=2500)
def macarthur_garage(m: Model) -> None:
    """BART's 2014 garage, seen under the freeway ramp just before MacArthur station: pale concrete decks whose columns stand
    up past the roof, and broad upright panels on the south end. Panel spacing is read off the film; the east side is ASSUMED."""
    up, pale, sand = m.site.up, (0.52, 0.50, 0.46), (0.45, 0.39, 0.33)
    ring = simpler(m.site.outline, 2.0)
    roof, storey = up(38.4), 3.3
    deck = Style("deck", wall=pale, bay=8.2, storey=storey)
    for p, q in sides(ring):
        w = Wall(m, p, q)
        w.patch(0, w.length, -SINK_M, 0, pale)
        m.wall(p, q, 0, roof, deck)
        w.patch(0, w.length, roof, roof + 1.2, pale)
        south = w.n[1] < -0.8
        bays = max(1, round(w.length / (10.0 if south else 8.2)))
        for k in range(bays + 1 if w.length > 12 else 0):
            half = 1.9 if south else 0.35
            u = min(max(w.length * k / bays, half), w.length - half)
            high = roof + (2.6 if south else 2.2)
            (w.proud(u - half, u + half, -0.5, high, 0.35, sand if south else pale) if m.near
             else w.patch(u - half, u + half, 0, high, sand if south else pale, out=0.45))
    m.flat(ring, roof, (0.36, 0.36, 0.35))
    rim(m, ring, roof, roof + 1.2, pale)
    turn = longest_turn(ring)
    m.block(rect(7, 9.5, (-4.5, 33.5), turn), roof, up(47), sand, top_rgb=ROOF)  # the lift and stair tower
    if m.near:
        for k in range(4):
            x, y = -8 + 4.6 * k, -26 + 15 * k
            m.tube([(x, y, roof), (x, y, roof + 5)], 0.09, STEEL, sides=4)
            m.box((x, y, roof + 4.9), (1.8, 0.4, 0.15), STEEL, turn_deg=turn)


if __name__ == "__main__":
    main("east")
