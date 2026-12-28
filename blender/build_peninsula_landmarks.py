"""Build three things on the Peninsula that the real cab view has and the tunnel and station builders do not make: the
wide concrete mouth north of Millbrae, and the tower, footbridge and phone mast at Daly City's north end, and the bus shelter and railing on the bank over Colma's wall.

    /Applications/Blender.app/Contents/MacOS/Blender --background \
        --python blender/build_peninsula_landmarks.py -- [--out FOLDER] [--only NAME]

Sizes marked [LIDAR] were read from USGS 3DEP lidar (data/open_air/<stretch>/lidar_s*.npz), [PHOTO] from photos and
BART's Cab Cam (yYVpPqd66FA north, 75uZBphGvhE south), and [ASSUMED] is a guess.

Places are (s, l, u): metres along the line, left of our track and over its rail. Frames: x east, y north, z up
(NAVD88 metres), as every model of the line. Writes assets/sf/open_air/millbrae_mouth.glb, daly_city_tower.glb and
colma_shelter.glb, and their models.d entries.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_above_ground import Builder, material  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
TEX_M = 4.0
TRAIN_HALF_W, TRAIN_TOP = 1.75, 3.6  # nothing of ours may stand in this box over any track

# Millbrae: the face of the box, seen from the platforms
FACE_S, BACK_S = -18335.6, -18334.25  # [LIDAR] the face at about -18334; it stands just in front of the tunnel's own headwall
WALL_L, WALL_U = (-19.7, 4.2), (-1.0, 6.65)  # [LIDAR] ends and crest
BAND_U = 4.55  # [PHOTO] the fluted band is the top 3 parts in 10 of the wall; the openings reach up to it
OPENINGS = ((-6.9, 3.2), (-18.7, -14.0))  # [PHOTO] one for our track and the next, one for the far track
# Our tunnel's own opening behind the wide one. The kit's box holds the station's second track (l -4.4) too, widened on its
# right to 2.25 m past it (build_red_tunnels.station_switch), clear of that track.
BORE_L, BORE_U = (-6.65, 2.75), (-0.8, 4.45)
OTHER_TRACKS = (-4.4, -16.4)  # [OSM] ways 651840807 and 651840806, as blender/build_station_millbrae.py lays them
THIRD_SIDE = {-4.4: 1, -16.4: -1}  # the side of each one's third rail, as the station's
# The far opening is a recess this deep, its walls and roof this thick [ASSUMED: no picture of its inside found; the hill mouth_ground holds over it stays over its roof this far in]; the far
# track runs on into it to a buffer stop BUFFER_M short of its end wall
RECESS_M, RECESS_T, BUFFER_M = 4.5, 0.4, 1.5
TRACKS_FROM = -18349.53  # build_station_millbrae.gap(): the station's own tracks end here. Ours began 5.5 m inside them, as a block
FLUTE_M, FLUTE_IN = 0.3, 0.09  # [PHOTO] about 80 ribs over the 24 m face
WING = ((4.2, FACE_S, 6.65), (8.5, FACE_S - 8.0, 1.2))  # [PHOTO] the left wing wall slopes down and away: (l, s, top)
WING_T = 0.4  # [ASSUMED]
# The land between the station's slab and the portal is drawn up to 3.4 m under the rails. One bed of ballast lies over it, just
# above the foot of the tracks' own beds, out to where the ground comes up to it: past Caltrain's tracks on the left
APRON_U, APRON_L, APRON_LEFT_S = -0.72, (-26.0, 25.0), -18336.5

# Daly City
TOWER_S, TOWER_L, TOWER_U = (-2368.1, -2365.2), (2.6, 7.7), (-0.85, 4.5)  # [LIDAR] the roof's outline less its eaves
ROOF_S, ROOF_L, ROOF_U = (-2368.8, -2364.4), (2.0, 8.4), (4.5, 4.78)  # [LIDAR]
WINDOW_U, WINDOW_IN = (3.75, 4.42), 0.25  # [PHOTO] meshed windows all round under the roof
BRIDGE_S, BRIDGE_L, BRIDGE_U = (-2375.6, -2373.2), (5.2, 19.3), (4.45, 4.9)  # [LIDAR] deck; its depth [ASSUMED]
RAIL_H = 1.1  # [LIDAR] the railings' top is 6.0 over the rail
TOWER_STAIR = ((-2373.2, 4.9), (-2368.1, 2.3), (5.3, 6.7))  # [LIDAR] from the bridge down to the tower: (s, u), (s, u), l
# [LIDAR] the stair to the side platform, moved 1 m towards the track to pass our roof's beam at l 19.5
SIDE_STAIR = ((-2375.6, 4.9), (-2382.2, 1.0), (18.2, 19.25))
BRIDGE_POSTS = ((6.0, 1.0), (12.95, -0.8), (18.6, 1.0))  # [PHOTO] l and foot: on the island, between the two tracks and on the side platform
MAST = (-2373.6, 22.6, -5.6, 17.0)  # [LIDAR] s, l, foot and top of the pole
ANTENNA_R, ANTENNA_U = 1.5, (16.2, 18.6)  # [LIDAR]
DALY_TRACKS = (0.0, 10.6, 15.28)  # our track, the middle one and the west one

# Colma, on the bank over the wall right of our track
SHELTER_L, SHELTER_T, SHELTER_H = (-7.9, -3.95), 0.32, 3.45  # [LIDAR] the roof's edges and its height over the ground; [PHOTO] its thickness
SHELTER_BAYS = ((-5143.6, 4.73), (-5133.0, 5.29), (-5122.5, 5.82), (-5111.9, 6.34), (-5101.1, 6.89), (-5090.6, 7.42), (-5079.9, 7.95),
                (-5069.2, 8.49), (-5058.6, 8.96), (-5046.4, None), (-5021.2, 9.22), (-5012.5, 9.73), (-5001.9, 10.21), (-4991.2, 10.65),
                (-4980.6, 11.13), (-4969.8, 11.57), (-4959.0, 12.02), (-4948.5, 12.4), (-4937.8, None))  # [LIDAR] where each bay starts, and its top
SHELTER_POSTS, SHELTER_POST_R = (0.25, 0.75), 0.2  # [PHOTO] one a quarter along a bay; the other end's [ASSUMED]
BANK_RAIL_L, BANK_POST_M = -2.95, 1.6  # [PHOTO] on the coping, with a post about every 1.6 m
BANK_RAILS = ((-5121.0, -5046.4), (-5021.2, -4933.0))  # either side of the hall's roof, which reaches over the wall
# the coping's top there: blender/build_station_colma.py EAST_TOP, and the 0.15 it adds
BANK_TOP = ((-5140.0, 3.15), (-5098.0, 4.55), (-5050.0, 6.75), (-5002.0, 7.85), (-4978.0, 8.85), (-4930.0, 10.15))


class Line:
    """One track's line, as assets/sf/<name> has it."""

    def __init__(self, name: str) -> None:
        self.p = np.array(json.loads((SF / name).read_text())["points"], float)

    def at(self, places: list) -> np.ndarray:
        """x, y, z of rows of (s, l, u)."""
        s, l, u = np.asarray(places, float).reshape(-1, 3).T
        x, y, z = (np.interp(s, self.p[:, 0], self.p[:, k]) for k in (1, 2, 3))
        dx, dy = (np.interp(s + 1, self.p[:, 0], self.p[:, k]) - np.interp(s - 1, self.p[:, 0], self.p[:, k]) for k in (1, 2))
        n = np.hypot(dx, dy)
        return np.column_stack([x - l * dy / n, y + l * dx / n, z + u])


class Maker:
    """Flat faces and boxes given in (s, l, u), gathered into one mesh."""

    def __init__(self, line: Line) -> None:
        self.line, self.b, self.boxes = line, Builder(), []

    def face(self, corners: list, mat, tex: float = TEX_M) -> None:
        """One flat face, its corners anticlockwise as seen from outside."""
        p = self.line.at(corners)
        along = (p[1] - p[0]) / np.linalg.norm(p[1] - p[0])
        normal = np.cross(p[1] - p[0], p[2] - p[0])
        up = np.cross(normal / np.linalg.norm(normal), along)
        first = self.b.add_verts(p)
        self.b.face(list(range(first, first + len(p))), mat, [(float(np.dot(q - p[0], along)) / tex, float(np.dot(q - p[0], up)) / tex) for q in p])

    def prism(self, low: list, high: list, mat, tex: float = TEX_M) -> None:
        """A solid between two outlines of (s, l, u) with equal numbers of corners, anticlockwise from above."""
        n = len(low)
        for k in range(n):
            j = (k + 1) % n
            self.face([low[k], low[j], high[j], high[k]], mat, tex)
        self.face(high, mat, tex)
        self.face(low[::-1], mat, tex)
        s, l, u = np.array([*low, *high]).T
        self.boxes.append((s.min(), s.max(), l.min(), l.max(), u.min(), u.max()))

    def box(self, s: tuple, l: tuple, u: tuple, mat, tex: float = TEX_M) -> None:
        self.slope((s[0], u[0], u[1]), (s[1], u[0], u[1]), l, mat, tex)

    def slope(self, a: tuple, c: tuple, l: tuple, mat, tex: float = TEX_M) -> None:
        """A bar of even width from a to c, each (s, foot, top)."""
        if a[0] > c[0]:
            a, c = c, a
        ring = [(a[0], l[1]), (a[0], l[0]), (c[0], l[0]), (c[0], l[1])]
        ends = (a, a, c, c)
        self.prism([(*q, e[1]) for q, e in zip(ring, ends)], [(*q, e[2]) for q, e in zip(ring, ends)], mat, tex)

    def pole(self, s: float, l: float, r: float, u: tuple, mat, sides: int = 12) -> None:
        turn = np.arange(sides) * 2 * np.pi / sides
        ring = [(s + r * np.cos(a), l + r * np.sin(a)) for a in turn]
        self.prism([(*q, u[0]) for q in ring], [(*q, u[1]) for q in ring], mat)


def flutes(m: Maker, s: float, l: tuple, u: tuple, mat) -> None:
    """Upright ribs across a face that looks toward -s: each 0.3 m holds a flat and a groove with sloped sides."""
    n = int(round((l[1] - l[0]) / FLUTE_M))
    edge = [l[0]]
    for k in range(n):
        a, w = l[0] + (l[1] - l[0]) * k / n, (l[1] - l[0]) / n
        edge += [a + w * f for f in (0.4, 0.55, 0.85, 1.0)]
    deep = [0.0, *([0.0, FLUTE_IN, FLUTE_IN, 0.0] * n)]
    for a, c, d, e in zip(edge, edge[1:], deep, deep[1:]):
        m.face([(s + e, c, u[0]), (s + d, a, u[0]), (s + d, a, u[1]), (s + e, c, u[1])], mat)


def track(m: Maker, l: float, s: tuple, stone, wood, steel, cover, third: int) -> None:
    """An open track on ballast that carries on the station's (station_open.laid_track's measures). The bed starts as
    narrow as the station's and its shoulders widen on the way, so no square end shows."""
    top, foot, half, tie = -0.213, -0.75, 1.75, -0.183
    m.prism([(s[0], l + half, foot), (s[0], l - half, foot), (s[1], l - 2.6, foot), (s[1], l + 2.6, foot)],
            [(s[0], l + half, top), (s[0], l - half, top), (s[1], l - half, top), (s[1], l + half, top)], stone, 1.0)
    for x in np.arange(s[0] + 0.4, s[1], 0.762):
        m.box((x - 0.14, x + 0.14), (l - 1.41, l + 1.41), (top - 0.05, tie), wood)
    for side in (-0.872, 0.872):  # BART's gauge, 1.676 m
        m.box(s, (l + side - 0.034, l + side + 0.034), (tie, 0.0), steel)
    c = l + third * 1.4986
    m.box(s, (c - 0.045, c + 0.045), (0.04, 0.1524), steel)
    m.box(s, tuple(sorted((c - third * 0.11, c + third * 0.19))), (0.2, 0.2424), cover)
    del m.boxes[-2:]  # self_check looks for what stands in a track's way, and its own third rail does not


def recess(m: Maker, s: tuple, l: tuple, concrete, dark, steel) -> None:
    """The recess behind the far opening: walls either side, a roof at the band's foot, a dark end wall and the bed's floor
    under it, with a buffer stop where the far track ends."""
    t = RECESS_T
    shade = material("oa_mouth_recess", colour=(0.22, 0.22, 0.22), image=ROOT / "data/open_air/tex/wall_concrete.jpg", rough=0.95)  # out of the sun
    m.box(s, (l[0] - t, l[0]), (WALL_U[0], BAND_U + t), shade)
    m.box(s, (l[1], l[1] + t), (WALL_U[0], BAND_U + t), shade)
    m.box(s, (l[0] - t, l[1] + t), (BAND_U, BAND_U + t), shade)
    m.box((s[1], s[1] + t), (l[0] - t, l[1] + t), (WALL_U[0], BAND_U + t), concrete)
    del m.boxes[-1]  # the end wall: the track stops BUFFER_M short of it
    m.face([(s[1] - 0.02, l[1], WALL_U[0]), (s[1] - 0.02, l[0], WALL_U[0]), (s[1] - 0.02, l[0], BAND_U), (s[1] - 0.02, l[1], BAND_U)], dark)
    m.face([(s[0], l[1], APRON_U), (s[0], l[0], APRON_U), (s[1], l[0], APRON_U), (s[1], l[1], APRON_U)], shade, 1.0)
    c, at = (l[0] + l[1]) / 2, s[1] - BUFFER_M
    for side in (-0.872, 0.872):  # a buffer stop: a post at each rail's end and a beam across at coupler height
        m.box((at, at + 0.3), (c + side - 0.1, c + side + 0.1), (0.0, 1.1), steel)
    m.box((at - 0.05, at + 0.1), (c - 1.1, c + 1.1), (0.75, 1.05), steel)
    del m.boxes[-3:]  # where its own track ends, not in its way


def millbrae() -> tuple[Maker, tuple[float, float], tuple]:
    m = Maker(Line("centerline_red_millbrae.json"))
    concrete = material("oa_mouth_concrete", colour=(0.8, 0.8, 0.8), image=ROOT / "data/open_air/tex/wall_concrete.jpg", rough=0.9)
    dark = material("oa_mouth_dark", colour=(0.004, 0.004, 0.004), rough=1.0)
    stone = material("oa_mouth_ballast", image=ROOT / "data/above_ground/tex/ballast.jpg", rough=1.0)
    wood = material("oa_mouth_ties", image=ROOT / "data/above_ground/tex/ties.jpg", rough=0.92)
    cover = material("oa_mouth_cover", colour=(0.57, 0.54, 0.44), rough=0.65)
    steel = material("oa_mouth_rail", colour=(0.20, 0.13, 0.09), rough=0.6, metal=0.4)
    s = (FACE_S + FLUTE_IN, BACK_S)
    ends = (WALL_L[0], *(x for o in sorted(OPENINGS) for x in o), WALL_L[1])
    for l0, l1 in zip(ends[::2], ends[1::2]):  # the piers
        m.box(s, (l0, l1), (WALL_U[0], BAND_U), concrete)
    m.box(s, WALL_L, (BAND_U, WALL_U[1]), concrete)
    flutes(m, FACE_S, WALL_L, (BAND_U, WALL_U[1]), concrete)
    m.face([(FACE_S, WALL_L[1], BAND_U), (s[0], WALL_L[1], BAND_U), (s[0], WALL_L[0], BAND_U), (FACE_S, WALL_L[0], BAND_U)], concrete)
    m.face([(FACE_S, WALL_L[0], WALL_U[1]), (s[0], WALL_L[0], WALL_U[1]), (s[0], WALL_L[1], WALL_U[1]), (FACE_S, WALL_L[1], WALL_U[1])], concrete)
    # the dark inside: behind the far opening, and behind the wide one round our own tunnel's opening
    back = BACK_S - 0.05
    (a, c), (f, g) = OPENINGS
    deep = BACK_S + RECESS_M  # the recess's end wall (not end: the apron's loop below takes that name)
    recess(m, (BACK_S, deep), (f, g), concrete, dark, steel)
    for l0, l1, u0, u1 in ((a, BORE_L[0], WALL_U[0], BAND_U), (BORE_L[1], c, WALL_U[0], BAND_U), (*BORE_L, BORE_U[1], BAND_U)):
        m.face([(back, l1, u0), (back, l0, u0), (back, l0, u1), (back, l1, u1)], dark)
    (l0, s0, u0), (l1, s1, u1) = WING
    plan = ((s0, l0), (s1, l1), (s1, l1 - WING_T), (s0, l0 - WING_T))
    m.prism([(*p, WALL_U[0]) for p in plan], [(*p, u) for p, u in zip(plan, (u0, u1, u1, u0))], concrete)
    # behind the wing wall on the left the bed ends at APRON_LEFT_S; between the walls it runs in under the openings
    for (l0, l1), end in (((APRON_L[0], WALL_L[0]), APRON_LEFT_S), (WALL_L, BACK_S - 0.1), ((WALL_L[1], APRON_L[1]), APRON_LEFT_S)):
        ring = [(TRACKS_FROM, l1), (TRACKS_FROM, l0), (end, l0), (end, l1)]
        m.face([(*q, APRON_U) for q in ring], stone, 1.0)
    for l in OTHER_TRACKS:
        into = l > f and l < g  # the far track runs on into the recess
        track(m, l, (TRACKS_FROM, deep - BUFFER_M if into else BACK_S - 0.1), stone, wood, steel, cover, THIRD_SIDE[l])
    return m, (TRACKS_FROM, deep + RECESS_T), (0.0, *OTHER_TRACKS)


def railing(m: Maker, a: tuple, c: tuple, l: float, steel) -> None:
    """A railing from a to c, each (s, floor), along one l."""
    for h in (0.15, RAIL_H - 0.05):
        m.slope((a[0], a[1] + h, a[1] + h + 0.05), (c[0], c[1] + h, c[1] + h + 0.05), (l - 0.025, l + 0.025), steel)
    for f in np.linspace(0, 1, max(2, int(abs(c[0] - a[0]) / 0.16))):
        s, u = a[0] + (c[0] - a[0]) * f, a[1] + (c[1] - a[1]) * f
        m.box((s - 0.012, s + 0.012), (l - 0.012, l + 0.012), (u, u + RAIL_H), steel)


def stair(m: Maker, a: tuple, c: tuple, l: tuple, concrete, steel) -> None:
    """A straight stair from a down to c, each (s, floor): a sloped slab with steps on it."""
    m.slope((a[0], a[1] - 0.4, a[1] - 0.17), (c[0], c[1] - 0.4, c[1] - 0.17), l, concrete)
    n = int(round((a[1] - c[1]) / 0.17))
    for k in range(n):
        s = sorted((a[0] + (c[0] - a[0]) * k / n, a[0] + (c[0] - a[0]) * (k + 1) / n))
        top = a[1] - (a[1] - c[1]) * (k + 1) / n
        m.box(tuple(s), l, (top - 0.2, top), concrete)
    for x in (l[0] + 0.04, l[1] - 0.04):
        railing(m, a, c, x, steel)


def tower(m: Maker, concrete, steel, glass, trim, dark) -> None:
    (s0, s1), (l0, l1), (u0, u1) = TOWER_S, TOWER_L, TOWER_U
    m.box(TOWER_S, TOWER_L, (u0, WINDOW_U[0]), concrete)
    m.box((s0 + WINDOW_IN, s1 - WINDOW_IN), (l0 + WINDOW_IN, l1 - WINDOW_IN), WINDOW_U, glass)
    m.box(TOWER_S, TOWER_L, (WINDOW_U[1], u1), trim)
    for l in np.linspace(l0 + 0.06, l1 - 0.06, 5):  # the window posts on the two long sides, then on the short ones
        for s in (s0 + 0.12, s1 - 0.12):
            m.box((s - 0.05, s + 0.05), (l - 0.05, l + 0.05), WINDOW_U, trim)
    for l in (l0 + 0.12, l1 - 0.12):
        m.box(((s0 + s1) / 2 - 0.05, (s0 + s1) / 2 + 0.05), (l - 0.05, l + 0.05), WINDOW_U, trim)
    m.box(ROOF_S, ROOF_L, ROOF_U, trim)
    for l in np.arange(ROOF_L[0] + 0.15, ROOF_L[1], 0.3):  # [PHOTO] the ribbed steel under the eaves
        m.box(ROOF_S, (l - 0.05, l + 0.05), (ROOF_U[0] - 0.06, ROOF_U[0]), trim)
    # [PHOTO] the vent in the track side, and the camera on an arm at the far corner
    m.box((-2366.4, -2365.6), (l0 - 0.03, l0), (2.7, 3.3), dark)
    for u in np.arange(2.76, 3.28, 0.09):
        m.box((-2366.4, -2365.6), (l0 - 0.07, l0 - 0.03), (u, u + 0.03), steel)
    m.box((s1 - 0.1, s1 - 0.05), (l0 - 0.55, l0), (3.95, 4.0), steel)
    m.box((s1 - 0.25, s1 + 0.1), (l0 - 0.62, l0 - 0.46), (3.76, 3.94), trim)


def footbridge(m: Maker, concrete, steel) -> None:
    s0, s1 = BRIDGE_S
    m.box(BRIDGE_S, BRIDGE_L, BRIDGE_U, concrete)
    for l, foot in BRIDGE_POSTS:
        m.box((s0 + 0.85, s1 - 0.85), (l - 0.3, l + 0.3), (foot, BRIDGE_U[0]), concrete)
    floor = BRIDGE_U[1]
    gaps = {s0: SIDE_STAIR[2], s1: TOWER_STAIR[2]}  # the railing opens where each stair starts
    for s, (g0, g1) in gaps.items():
        at = s + 0.06 if s == s0 else s - 0.06
        for l0, l1 in ((BRIDGE_L[0], g0), (g1, BRIDGE_L[1])):
            if l1 - l0 < 0.2:
                continue
            for h in (0.15, RAIL_H - 0.05):
                m.box((at - 0.025, at + 0.025), (l0, l1), (floor + h, floor + h + 0.05), steel)
            for l in np.linspace(l0, l1, int((l1 - l0) / 0.16) + 2):
                m.box((at - 0.012, at + 0.012), (l - 0.012, l + 0.012), (floor, floor + RAIL_H), steel)
    for l in (BRIDGE_L[0] + 0.05, BRIDGE_L[1] - 0.05):
        railing(m, (s0, floor), (s1, floor), l, steel)
    for a, c, l in (TOWER_STAIR, SIDE_STAIR):
        stair(m, a, c, l, concrete, steel)


def mast(m: Maker, steel, white) -> None:
    s, l, foot, top = MAST
    m.pole(s, l, 0.42, (foot, 5.0), steel, 16)
    m.pole(s, l, 0.34, (5.0, top), steel, 16)
    for k in range(3):  # [PHOTO] three arms of panel antennas
        a = 2 * np.pi * k / 3
        for side in (-0.35, 0.0, 0.35):
            x, y = s + ANTENNA_R * np.cos(a + side), l + ANTENNA_R * np.sin(a + side)
            m.box((x - 0.13, x + 0.13), (y - 0.13, y + 0.13), ANTENNA_U, white)
        x, y = s + ANTENNA_R * np.cos(a), l + ANTENNA_R * np.sin(a)
        m.box(tuple(sorted((s, x)) if abs(x - s) > 0.1 else (s - 0.05, s + 0.05)), tuple(sorted((l, y)) if abs(y - l) > 0.1 else (l - 0.05, l + 0.05)),
              (ANTENNA_U[0] + 0.3, ANTENNA_U[0] + 0.4), steel)


def daly_city() -> tuple[Maker, tuple[float, float], tuple]:
    m = Maker(Line("centerline_red.json"))
    concrete = material("oa_tower_concrete", image=ROOT / "data/open_air/tex/wall_concrete.jpg", rough=0.9)
    steel = material("oa_tower_steel", colour=(0.50, 0.50, 0.48), rough=0.6)
    trim = material("oa_tower_trim", colour=(0.42, 0.41, 0.39), rough=0.7)
    glass = material("oa_tower_window", colour=(0.045, 0.045, 0.045), rough=0.5)
    dark = material("oa_tower_vent", colour=(0.02, 0.018, 0.016), rough=0.9)
    tower(m, concrete, steel, glass, trim, dark)
    footbridge(m, concrete, steel)
    mast(m, steel, trim)
    return m, (-2382.2, -2364.4), DALY_TRACKS


def bank_railing(m: Maker, bronze) -> None:
    """The railing on the wall's coping: posts and two rails, the coping's own slope under them."""
    top = lambda s: float(np.interp(s, *zip(*BANK_TOP)))  # noqa: E731
    for a, c in BANK_RAILS:
        for s in np.linspace(a, c, round((c - a) / BANK_POST_M) + 1):
            m.box((s - 0.03, s + 0.03), (BANK_RAIL_L - 0.03, BANK_RAIL_L + 0.03), (top(s) - 0.02, top(s) + RAIL_H - 0.06), bronze)
        knots = [a, *(s for s, _ in BANK_TOP if a < s < c), c]
        for s0, s1 in zip(knots, knots[1:]):
            for h, half in ((0.12, 0.02), (RAIL_H - 0.06, 0.035)):
                m.slope((s0, top(s0) + h, top(s0) + h + 0.06), (s1, top(s1) + h, top(s1) + h + 0.06), (BANK_RAIL_L - half, BANK_RAIL_L + half), bronze)


def colma() -> tuple[Maker, tuple[float, float], tuple]:
    """The bus shelter's stepped roof on its salmon posts, and the railing before it."""
    m = Maker(Line("centerline_red.json"))
    roof = material("oa_shelter_roof", colour=(0.60, 0.60, 0.57), rough=0.85)
    salmon = material("oa_shelter_post", colour=(0.31, 0.15, 0.115), rough=0.7)  # [PHOTO] the station's own column colour
    bronze = material("oa_bank_rail", colour=(0.12, 0.095, 0.075), rough=0.6)
    for (s0, top), (s1, _) in zip(SHELTER_BAYS, SHELTER_BAYS[1:]):
        if top is None:
            continue
        m.box((s0 + 0.01, s1 - 0.01), SHELTER_L, (top - SHELTER_T, top), roof)
        for f in SHELTER_POSTS:
            m.pole(s0 + (s1 - s0) * f, sum(SHELTER_L) / 2, SHELTER_POST_R, (top - SHELTER_H - 0.6, top - SHELTER_T), salmon)
    bank_railing(m, bronze)
    return m, (SHELTER_BAYS[0][0], SHELTER_BAYS[-1][0]), (0.0,)


def self_check(m: Maker, tracks: tuple, name: str) -> None:
    """Nothing but a track itself stands where a train runs."""
    for s0, s1, l0, l1, u0, u1 in m.boxes:
        for t in tracks:
            hit = l1 > t - TRAIN_HALF_W and l0 < t + TRAIN_HALF_W and u1 > 0.05 and u0 < TRAIN_TOP
            assert not hit, f"{name}: s {s0:.1f} to {s1:.1f}, l {l0:.2f} to {l1:.2f}, u {u0:.2f} to {u1:.2f} stands in the track at l {t}"


def main() -> None:
    out = Path(ARGS[ARGS.index("--out") + 1]).resolve() if "--out" in ARGS else SF
    for folder in ("open_air", "models.d"):
        (out / folder).mkdir(parents=True, exist_ok=True)
    for name, title, make in (("millbrae_mouth", "Mouth of the box north of Millbrae", millbrae),
                              ("daly_city_tower", "Tower, footbridge and phone mast at Daly City's north end", daly_city),
                              ("colma_shelter", "Bus shelter and railing over Colma's wall", colma)):
        if "--only" in ARGS and name != ARGS[ARGS.index("--only") + 1]:
            continue
        bpy.ops.wm.read_factory_settings(use_empty=True)
        m, (s0, s1), tracks = make()
        self_check(m, tracks, name)
        obj = m.b.to_object(name)
        obj["s0"], obj["s1"] = s0, s1
        obj.select_set(True)
        glb = out / "open_air" / f"{name}.glb"
        bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                                  export_image_format="AUTO", export_jpeg_quality=85, export_animations=False)
        entry = {"url": f"sf/open_air/{glb.name}", "kind": "above_ground", "route": "red", "name": title, "s0": s0, "s1": s1}
        (out / "models.d" / f"open_air_{name}.json").write_text(json.dumps(entry, indent=1) + "\n")
        print(f"[landmarks] {name}: {len(obj.data.polygons)} faces, {glb} ({glb.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
