"""SFO's hangars and its Rental Car Center, seen from the BART viaduct between San Bruno and the airport.

Outlines are OpenStreetMap's (data/landmarks/sites_sfo.json, from pipeline/landmark_sites.py sfo).
[LIDAR]   the Rental Car Center's and the West Field hangar's roofs, level by level (USGS 3DEP).
[AERIAL]  USGS NAIP pictures of every roof: folds, vaults, the parked cars, and how long the shadows are.
[ASSUMED] United's hangars' heights, scaled from their shadows beside the Superbay's, which is 40 m tall; every wall
          colour; the doors' leaves. No airline's name or mark is drawn.

  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
      --python blender/landmarks_west_airfield.py -- [--to FOLDER] [--shots FOLDER] [sfo_superbay ...]
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landmark_kit as kit  # noqa: E402
from landmark_kit import DARK_GLASS, GRAVEL, STEEL, Model, Style, inset, landmark, mix, simpler  # noqa: E402

NAIP = "USGS The National Map, NAIP Plus aerial"
SUNK = -2.0  # walls start this far under the ground
CREAM, PALE_ROOF, DOOR, DOOR_LINE, DARK = (0.55, 0.53, 0.47), (0.58, 0.58, 0.56), (0.50, 0.50, 0.47), (0.24, 0.25, 0.25), (0.06, 0.065, 0.07)
SILVER, TEAL_ROOF, DECK = (0.46, 0.49, 0.52), (0.40, 0.49, 0.53), (0.33, 0.32, 0.30)
CARS = ((0.60, 0.60, 0.60), (0.60, 0.60, 0.60), (0.30, 0.31, 0.32), (0.03, 0.03, 0.035), (0.03, 0.03, 0.035), (0.10, 0.11, 0.13), (0.25, 0.02, 0.02), (0.03, 0.08, 0.22))


class Grid:
    """A building's own directions: u along it, v to the left of u, both from the model's middle."""

    def __init__(self, m: Model, turn_deg: float) -> None:
        self.m, self.turn = m, turn_deg
        self.c, self.s = math.cos(math.radians(turn_deg)), math.sin(math.radians(turn_deg))

    def at(self, u: float, v: float) -> np.ndarray:
        return np.array([u * self.c - v * self.s, u * self.s + v * self.c])

    def ring(self, u0: float, u1: float, v0: float, v1: float) -> np.ndarray:
        return np.array([self.at(u0, v0), self.at(u1, v0), self.at(u1, v1), self.at(u0, v1)])

    def face(self, corners, rgb, mat: str = "matte") -> None:
        """One face from (u, v, z) corners, anticlockwise as seen from outside."""
        self.m.quad(mat, [(*self.at(u, v), z) for u, v, z in corners], rgb)

    def flat_box(self, u, v, z, rgb, top=None) -> None:
        self.m.block(self.ring(*u, *v), *z, rgb, top_rgb=top or rgb)

    def doors(self, u, v: float, side: int, z1: float, leaf: float = 12.0) -> None:
        """Sliding doors along a wall at v that faces out to side (1 or -1): tall leaves with dark joints and a row of windows."""
        a, b = (self.at(u[0], v), self.at(u[1], v)) if side < 0 else (self.at(u[1], v), self.at(u[0], v))
        n = max(2, round(abs(u[1] - u[0]) / leaf))
        self.m.panel(a, b, SUNK, z1, DOOR)
        self.m.panel(a, b, z1 * 0.30, z1 * 0.36, DARK, "glass", out=0.08)
        for k in range(n + 1):
            c = a + (b - a) * k / n
            d = (b - a) / np.linalg.norm(b - a) * 0.3
            self.m.panel(c - d, c + d, 0, z1, DOOR_LINE, out=0.1)


# ------------------------------------------------------------------ the hangars

@landmark("sfo_superbay", refs=[NAIP, "https://www.cmta.com/results/briefs/superbay-hangar-fire-suppression", "https://www.weitz.com/projects/san-francisco-international-airport-superbay-hangar/",
                                "https://collection.sfomuseum.org/objects/1511948883"], near_m=900, show_m=9000)
def superbay(m: Model) -> None:
    """The Superbay of 1970 holds four 747s: a concrete core of offices and workshops, and on each side a folded steel roof
    that hangs out 73 m from it without a column, over a wall of sliding doors."""
    g, half, wide, core = Grid(m, 62.0), 69.0, 86.3, 13.0
    top, ridge, valley, rim, fold = 40.0, 37.5, 30.5, 31.0, 8
    g.flat_box((-half - 1.5, half + 1.5), (-core, core), (SUNK, top), (0.47, 0.46, 0.43), PALE_ROOF)
    offices = Style("bands", wall=(0.47, 0.46, 0.43), glass=DARK_GLASS, bay=4.4, storey=6.2, win_h=0.34, sill=0.4, depth=0.3, fin=0.0)
    ends = g.ring(-half - 1.7, half + 1.7, -core * 0.8, core * 0.8)
    for k in (1, 3):
        m.wall(ends[k], ends[(k + 1) % 4], 3, 34, offices)
    for k in range(5):  # plant on the core's roof
        g.flat_box((-52 + 24 * k, -44 + 24 * k), (-5, 5), (top, top + 2.6), (0.42, 0.42, 0.41))
    step = 2 * half / fold
    for side in (1, -1):
        v0, v1 = side * core, side * wide
        for k in range(fold):  # each fold is deep beside the core and nearly flat at the doors
            u0, um, u1 = -half + k * step, -half + (k + 0.5) * step, -half + (k + 1) * step
            near_half = [(u0, v0, valley), (um, v0, ridge), (um, v1, rim + 1.5), (u0, v1, rim)]
            far_half = [(um, v0, ridge), (u1, v0, valley), (u1, v1, rim), (um, v1, rim + 1.5)]
            for part, rgb in ((near_half, PALE_ROOF), (far_half, mix(PALE_ROOF, (0, 0, 0), 0.12))):
                g.face(part if side > 0 else part[::-1], rgb)
            if m.near:  # the dark skylight at the outer end of each fold
                a, b = (v1 - side * 12, v1 - side * 1.5)
                h = lambda v: rim + 1.5 + (ridge - rim - 1.5) * (v1 - v) / (v1 - v0)  # noqa: E731
                low = lambda v: rim + (valley - rim) * (v1 - v) / (v1 - v0)  # noqa: E731
                mid = lambda v, t: low(v) + (h(v) - low(v)) * t + 0.12  # noqa: E731
                pane = [(u0 + step * 0.06, a, mid(a, 0.12)), (um - step * 0.06, a, mid(a, 0.88)), (um - step * 0.06, b, mid(b, 0.88)), (u0 + step * 0.06, b, mid(b, 0.12))]
                g.face(pane if side > 0 else pane[::-1], DARK, "glass")
            front = [(u1, v1, rim - 6), (u0, v1, rim - 6), (u0, v1, rim), (um, v1, rim + 1.5), (u1, v1, rim)]
            g.face(front if side > 0 else front[::-1], SILVER)
        g.doors((-half, half), v1, side, rim - 6, 11.5)
        for end in (1, -1):  # the plain side walls, under the first and the last fold
            wall = [(end * half, v0, SUNK), (end * half, v1, SUNK), (end * half, v1, rim), (end * half, v0, valley)]
            g.face(wall if end * side > 0 else wall[::-1], CREAM)
            if m.near:
                for t in range(1, 9):
                    v = v0 + (v1 - v0) * t / 9
                    m.beam((*g.at(end * (half + 0.15), v), 0), (*g.at(end * (half + 0.15), v), valley), 0.4, SILVER, "matte")


@landmark("sfo_west_hangar", refs=[NAIP, "USGS 3DEP lidar"], near_m=1100, show_m=6000)
def west_hangar(m: Model) -> None:
    """The hangar on West Field Road: ten roof folds between two lower ends with cut corners, and light masts on its edge."""
    g, half, v0, v1, folds = Grid(m, -27.3), 51.3, -27.8, 34.6, 10
    low, high, shoulder = 10.9, 14.0, 12.4
    for end in (1, -1):
        corners = [(half, -44.9), (60.0, -45.0), (68.4, -36.6), (70.9, -34.8), (70.9, 18.4), (68.3, 20.6), (60.0, 29.0), (half, 29.0)]
        ring = np.array([g.at(end * u, v) for u, v in (corners if end > 0 else corners[::-1])])
        m.block(ring, SUNK, shoulder, CREAM, top_rgb=PALE_ROOF)
        m.skin(inset(ring, -0.1), shoulder - 2.2, shoulder - 0.6, SILVER)
    step = 2 * half / folds
    for k in range(folds):
        u0, um, u1 = -half + k * step, -half + (k + 0.5) * step, -half + (k + 1) * step
        g.face([(u0, v0, low), (um, v0, high), (um, v1, high), (u0, v1, low)], PALE_ROOF)
        g.face([(um, v0, high), (u1, v0, low), (u1, v1, low), (um, v1, high)], mix(PALE_ROOF, (0.45, 0.40, 0.28), 0.35))
        g.face([(u0, v0, low - 1), (u1, v0, low - 1), (u1, v0, low), (um, v0, high), (u0, v0, low)], SILVER)
        g.face([(u1, v1, low - 1), (u0, v1, low - 1), (u0, v1, low), (um, v1, high), (u1, v1, low)], SILVER)
    for v, side in ((v0, -1), (v1, 1)):
        g.doors((-half, half), v, side, low - 1, 10.3)
    for u in (-14, 14, 52) if m.near else ():  # [LIDAR] narrow tops at 19 m along the southwest edge
        m.beam((*g.at(u, v0 - 1.5), 0), (*g.at(u, v0 - 1.5), 17.3), 0.35, STEEL)
        m.box((*g.at(u, v0 - 1.5), 17.0), (2.6, 0.6, 0.8), STEEL, turn_deg=g.turn)


@landmark("sfo_united_hangar", refs=[NAIP, "https://www.sfomuseum.org/node/22307"], near_m=900, show_m=9000)
def united_hangar(m: Model) -> None:
    """United's widest hangar: one flat white roof 229 m long in two halves with a seam between them, and its doors on the
    apron side, which faces southwest."""
    g, top = Grid(m, 113.2), 22.0
    ring = simpler(m.site.outline, 3.0)
    m.skin(ring, SUNK, top, CREAM)
    m.flat(ring, top, PALE_ROOF)
    m.skin(inset(ring, -0.25), top - 3.5, top + 0.8, SILVER)
    across = m.site.outline @ np.array([-g.s, g.c])
    g.doors((-112, -6), float(across.max()) + 0.3, 1, top - 3.5, 13)
    g.doors((6, 112), float(across.max()) + 0.3, 1, top - 3.5, 13)
    g.flat_box((-6, 4), (-38, 38), (top, top + 1.8), (0.45, 0.45, 0.44))
    if m.near:
        m.roof_plant(inset(ring, 6), top, 8, 2.5)


@landmark("sfo_united_wings", refs=[NAIP, "https://collection.sfomuseum.org/objects/1762829353/"], near_m=800, show_m=6000)
def vaults(m: Model) -> None:
    """Two hangars under wide barrel roofs, side by side, with a low block between them. They are among the airport's oldest."""
    g, half, inner, outer, crown = Grid(m, 113.2), 31.5, 9.5, 74.0, 16.0
    g.flat_box((-inner, inner), (-half, half), (SUNK, 8.5), CREAM, GRAVEL)
    n = 14 if m.near else 8
    for side in (1, -1):
        t = np.linspace(0, math.pi, n + 1)
        mid, reach = side * (inner + outer) / 2, (outer - inner) / 2
        line = [(mid + reach * math.cos(a), 1.5 + (crown - 1.5) * math.sin(a) ** 0.75) for a in t]
        for (u0, z0), (u1, z1) in zip(line, line[1:]):
            shade = 0.12 * abs((z1 - z0) / (u1 - u0 + 1e-9))
            g.face([(u0, -half, z0), (u0, half, z0), (u1, half, z1), (u1, -half, z1)], mix((0.50, 0.48, 0.42), (0, 0, 0), min(shade, 0.25)))
        for v, out in ((half, 1), (-half, -1)):
            arch = [(u, v, z) for u, z in line]
            foot = [(line[-1][0], v, SUNK), (line[0][0], v, SUNK)]
            g.face((arch + foot) if out < 0 else (arch + foot)[::-1], CREAM)
            g.doors((mid - reach * 0.78, mid + reach * 0.78), v + out * 0.2, out, 10.0, 8)


@landmark("sfo_united_shops", refs=[NAIP, "https://pcad.lib.washington.edu/building/14245"], near_m=900, show_m=7000)
def shops(m: Model) -> None:
    """United's maintenance base: wide, low workshops under flat pale roofs, with a row of raised roof lights on the
    southern one and a taller bay beside them."""
    big = Style("bands", wall=(0.56, 0.56, 0.54), glass=DARK_GLASS, bay=9.0, storey=5.5, win_h=0.3, sill=0.45, depth=0.25, fin=0.0)
    for p in m.site.parts:
        ring = simpler(p["outline"], 1.5 if m.near else 6.0)
        m.skin(ring, SUNK, 0, big.wall)
        m.walls(ring, 0, 11.0, big)
        m.flat(ring, 11.0, (0.50, 0.50, 0.49))
        if m.near:
            m.roof_plant(inset(ring, 4), 11.0, 18, 3.0)
    g = Grid(m, 113.2)
    middle = next(p for p in m.site.parts if p["osm"] == "w43677953")["outline"].mean(0)
    u, v = float(middle @ (g.c, g.s)), float(middle @ (-g.s, g.c))
    for k in range(8):  # [AERIAL] the raised roof lights
        a = u + 2 + 11.5 * k
        g.flat_box((a, a + 4), (v - 5, v + 45), (11.0, 13.4), (0.52, 0.52, 0.5), (0.36, 0.38, 0.40))


# ------------------------------------------------------------------ the Rental Car Center

@landmark("sfo_rental_cars", refs=["https://forell.com/projects/san-francisco-international-airport-rental-car-parking-garage", "https://www.tutorperini.com/projects/aviation/sfo-rental-car-center/",
                                   "https://subwaynut.com/california/sfo_airtrain/rental_car_center/index.php", NAIP, "USGS 3DEP lidar"], near_m=1150, show_m=7000)
def rental_cars(m: Model) -> None:
    """Five decks of hire cars, open between pale concrete walls, stepping down in terraces to the north. The long west side
    along the AirTrain is the customers' hall, higher than the rest, under a pale blue metal roof."""
    g = Grid(m, -25.0)
    pale, roof = (0.56, 0.55, 0.50), 12.9
    main = [(-107.8, 50), (-107.6, 38), (-28.4, -86.8), (-13.1, -110.8), (63.9, -108.8), (76.5, -97.2), (81.5, -86.6), (87.6, 50)]
    ring = np.array([g.at(u, v) for u, v in main])
    deck = Style("deck", wall=pale, bay=9.0, storey=3.22)
    m.skin(ring, SUNK, 0, pale)
    m.walls(ring, 0, roof, deck)
    m.flat(ring, roof, DECK)
    m.parapet(ring, roof, 1.1, pale, 0.3)
    for v0, v1, top, u1 in ((50, 61, 9.6, 66), (61, 73, 8.0, 64), (73, 90, 6.6, 46)):  # [LIDAR] the terraces
        step = g.ring(-108, u1, v0, v1)
        m.walls(step, 0, top, deck, skip=(0,))
        m.flat(step, top, DECK)
        m.parapet(step, top, 1.0, pale, 0.3)
    a, b = np.array(main[1]), np.array(main[2])  # [LIDAR] the hall: 19 m over the sea, 14 m wide along the slanted side
    d = (b - a) / np.linalg.norm(b - a)
    n = np.array([-d[1], d[0]])
    hall = [a + n * 0.4, b + n * 0.4, b + n * 14, a + n * 14]
    box = np.array([g.at(*p) for p in hall])
    glass = Style("curtain", wall=pale, glass=(0.10, 0.15, 0.17), frame=SILVER, bay=3.0, storey=3.4, fin=0.12, lamps=0.10)
    out = np.array([g.at(*(p - n * 0.8)) for p in hall])
    m.walls(np.array([out[0], out[1], box[1], box[0]]), 9.8, 13.6, glass, skip=(1, 2, 3))
    m.skin(box, roof, 15.9, (0.50, 0.53, 0.54))
    m.flat(np.array([g.at(*p) for p in (hall[0] - n * 2.4, hall[1] - n * 2.4, hall[2], hall[3])]), 16.7, TEAL_ROOF, "metal")
    m.skin(np.array([g.at(*p) for p in (hall[0] - n * 2.4, hall[1] - n * 2.4, hall[2], hall[3])]), 15.7, 16.7, SILVER)
    m.flat(np.array([g.at(*p) for p in (hall[0] - n * 2.4, hall[1] - n * 2.4, hall[2], hall[3])]), 15.7, SILVER, down=True)
    parked(m, g, hall, roof)


def parked(m: Model, g: Grid, hall, roof: float) -> None:
    """Rows of cars on the top deck, and its lamp posts."""
    a, b = hall[3], hall[2]
    edge = lambda v: float(np.interp(v, (b[1], a[1]), (b[0], a[0]))) + 6  # noqa: E731
    for row, v in enumerate(range(-100, 46, 8)):
        u = max(edge(v), -60) if v < 30 else edge(v)
        while u < 74 if v > -92 else u < 60:
            if m.rng.random() < (0.8 if v < 0 else 0.35):
                rgb = m.rng.choice(CARS)
                if m.near:
                    g.flat_box((u, u + 1.9), (v, v + 4.6), (roof + 0.3, roof + 0.95), rgb)
                    g.flat_box((u + 0.15, u + 1.75), (v + 1.0, v + 3.5), (roof + 0.95, roof + 1.5), DARK, rgb)
                elif m.rng.random() < 0.45:
                    g.flat_box((u, u + 3.4), (v, v + 4.6), (roof + 0.2, roof + 1.4), rgb)
            u += 2.7 if m.near else 5.4
    for v in (-80, -40, 0, 36) if m.near else ():
        for u in (-20, 20, 60):
            m.beam((*g.at(u, v - 1.5), roof), (*g.at(u, v - 1.5), roof + 8), 0.2, STEEL)
            m.box((*g.at(u, v - 1.5), roof + 8), (2.2, 0.5, 0.25), STEEL, turn_deg=g.turn)


if __name__ == "__main__":
    kit.main("sfo")
