"""Muni's Green yard beside Balboa Park station: its concrete, the rails let into it, and the trams parked there, Siemens
S200 SF cars (Muni calls them LRV4). pipeline/muni_yard.py says where the lidar saw each one stand and how far the concrete goes.

[MAKER] 22.86 m long, 2.65 m wide, 3.505 m to the top of the roof.
[PHOTO] White, a red band along the side under the windows, grey below it, black windows and noses with a red edge, two
halves with black bellows between them. [ASSUMED] how far the noses lean, where the doors stand, the gear on the roof.

  tools/lidar/.venv/bin/python pipeline/muni_yard.py
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
      --python blender/landmarks_west_trams.py -- [--to FOLDER] [--shots FOLDER]
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landmark_kit as kit  # noqa: E402
from landmark_kit import landmark  # noqa: E402

COMMONS = "https://commons.wikimedia.org/wiki/File:"
WHITE, RED, SKIRT, BLACK = (0.62, 0.63, 0.64), (0.55, 0.03, 0.03), (0.23, 0.24, 0.25), (0.02, 0.022, 0.025)
ROOF, GEAR, DOOR = (0.42, 0.43, 0.44), (0.30, 0.31, 0.32), (0.50, 0.51, 0.52)
HALF_M, WIDE_M, TALL_M = 11.0, 2.65, 3.2  # half the body without its couplers; the roof gear makes up the other 0.3 m
BELLOWS_M = 0.6  # half their length
# The side, from the rail up: grey skirt, red band, white, windows, white again
BANDS = ((0.35, 0.95, SKIRT, "matte"), (0.95, 1.25, RED, "matte"), (1.25, 1.65, WHITE, "matte"), (1.65, 2.65, BLACK, "glass"), (2.65, TALL_M, WHITE, "matte"))
LEAN_M = 0.9  # how far the top of the nose sits behind its foot
DOORS = (9.2, 4.2)  # metres from the middle of the car, the same on both halves
WINDOW_POSTS = (7.9, 6.0, 2.4)
CONCRETE, RAIL = (0.215, 0.207, 0.198), (0.075, 0.07, 0.066)  # the aerial's grey (sRGB 123, 121, 122), a little warmer, and worn steel
GAUGE_M, RAIL_M, PROUD_M = 1.435, 0.09, 0.03  # standard gauge; [ASSUMED] a rail let into concrete shows this wide and this far over it


def end_at(z: float) -> float:
    """How far from the middle the nose is at a height."""
    return HALF_M - LEAN_M * max(0.0, (z - 1.25) / (TALL_M - 1.25))


class Tram:
    """One car: a along it from its middle, b to its left, z over the rail."""

    def __init__(self, m, middle, heading: float, foot: float, rise: float) -> None:
        self.m, self.o, self.foot, self.rise = m, np.asarray(middle, float), foot, rise
        self.u = np.array([math.cos(heading), math.sin(heading)])
        self.v = np.array([-self.u[1], self.u[0]])

    def at(self, a: float, b: float, z: float) -> tuple:
        return (*(self.o + self.u * a + self.v * b), self.foot + self.rise * a + z)

    def face(self, rgb, mat: str, *corners) -> None:
        self.m.quad(mat, [self.at(*c) for c in corners], rgb)

    def side(self, a0: float, a1: float, z0: float, z1: float, rgb, mat: str, out: float = 0.0, lean: int = 0) -> None:
        """The same piece on both long sides, between a0 and a1; lean = the end (1 or -1) that follows the nose."""
        b = WIDE_M / 2 + out
        low, high = [a0, a1], [a0, a1]
        if lean:
            k = int(lean > 0)
            low[k], high[k] = lean * end_at(z0), lean * end_at(z1)
        self.face(rgb, mat, (low[0], -b, z0), (low[1], -b, z0), (high[1], -b, z1), (high[0], -b, z1))
        self.face(rgb, mat, (low[1], b, z0), (low[0], b, z0), (high[0], b, z1), (high[1], b, z1))

    def nose(self, way: int, z0: float, z1: float, half: float, rgb, mat: str, out: float = 0.0) -> None:
        a0, a1 = way * (end_at(z0) + out), way * (end_at(z1) + out)
        self.face(rgb, mat, (a0, -way * half, z0), (a0, way * half, z0), (a1, way * half, z1), (a1, -way * half, z1))

    def top(self, a0: float, a1: float, half: float, z: float, rgb) -> None:
        self.face(rgb, "matte", (a0, -half, z), (a1, -half, z), (a1, half, z), (a0, half, z))

    def case(self, a0: float, a1: float, half: float, z0: float, z1: float, rgb) -> None:
        """A box on the roof."""
        for b in (-half, half):
            p, q = ((a0, a1) if b < 0 else (a1, a0))
            self.face(rgb, "matte", (p, b, z0), (q, b, z0), (q, b, z1), (p, b, z1))
        for a in (a0, a1):
            w = half if a == a1 else -half  # each end looks away from the box
            self.face(rgb, "matte", (a, -w, z0), (a, w, z0), (a, w, z1), (a, -w, z1))
        self.top(a0, a1, half, z1, rgb)

    def far(self) -> None:
        for z0, z1, rgb, mat in ((0.35, 1.65, WHITE, "matte"), (1.65, 2.65, BLACK, "matte"), (2.65, TALL_M, WHITE, "matte")):
            self.side(-HALF_M, HALF_M, z0, z1, rgb, mat)
        for way in (-1, 1):
            self.nose(way, 0.35, TALL_M, WIDE_M / 2, BLACK, "matte")
        self.top(-HALF_M, HALF_M, WIDE_M / 2, TALL_M, ROOF)

    def near(self) -> None:
        half = WIDE_M / 2
        for way in (-1, 1):
            for z0, z1, rgb, mat in BANDS:
                a, b = sorted((way * BELLOWS_M, way * HALF_M))
                self.side(a, b, z0, z1, rgb, mat, lean=way)
            for z0, z1 in ((0.35, 1.25), (1.25, TALL_M)):
                self.nose(way, z0, z1, half, RED, "matte")
            self.nose(way, 0.55, 1.25, half - 0.25, BLACK, "matte", 0.02)
            self.nose(way, 1.25, 2.95, half - 0.2, BLACK, "glass", 0.02)
            for d in DOORS:
                self.side(way * d - 0.65, way * d + 0.65, 0.4, 2.75, DOOR, "matte", 0.01)
                for k in (-1, 1):
                    self.side(way * d + k * 0.31 - 0.2, way * d + k * 0.31 + 0.2, 1.0, 2.6, BLACK, "glass", 0.02)
            for d in WINDOW_POSTS:
                self.side(way * d - 0.05, way * d + 0.05, 1.65, 2.65, WHITE, "matte", 0.01)
            a, b = sorted((way * BELLOWS_M, way * end_at(TALL_M)))
            self.top(a, b, half, TALL_M, ROOF)
            for a, b in ((1.4, 4.6), (5.4, 8.6)):
                self.case(*sorted((way * a, way * b)), 0.9, TALL_M, TALL_M + 0.3, GEAR)
            for d in (2.2, 8.0):  # wheels, as dark blocks in the shade under the skirt
                self.case(way * d - 1.1, way * d + 1.1, half - 0.2, 0.0, 0.5, BLACK)
        self.side(-BELLOWS_M, BELLOWS_M, 0.4, TALL_M - 0.1, BLACK, "matte", -0.12)
        self.top(-BELLOWS_M, BELLOWS_M, half - 0.12, TALL_M - 0.1, BLACK)


def paving(m, z: float) -> None:
    """The yard's concrete, each slab a slightly different grey, and up close the rails in it."""
    for ring in m.site.raw["slabs"]:
        shade = m.rng.uniform(0.92, 1.07)
        m.flat(np.array(ring) - m.site.at, z, tuple(c * shade for c in CONCRETE))
    for line in m.site.raw["tracks"] if m.near else ():
        a, b = np.array(line) - m.site.at
        left = np.array([a[1] - b[1], b[0] - a[0]]) / np.hypot(*(b - a))
        for side in (-1, 1):
            p, q = (e + left * side * (GAUGE_M + RAIL_M) / 2 for e in (a, b))
            m.quad("matte", [(*(p - left * RAIL_M / 2), z + PROUD_M), (*(q - left * RAIL_M / 2), z + PROUD_M),
                             (*(q + left * RAIL_M / 2), z + PROUD_M), (*(p + left * RAIL_M / 2), z + PROUD_M)], RAIL)


@landmark("muni_trams", refs=[COMMONS + "Siemens_LRV4_at_Muni_Metro_East,_San_Francisco_(42754084164).jpg",
                              COMMONS + "Muni_1080_and_LRV4_from_above_at_Muni_Metro_East,_July_2019.jpg",
                              COMMONS + "Balboa_Park_station_and_Muni_yard,_January_2018.JPG"], near_m=350, show_m=1800, hide=False)
def muni_trams(m) -> None:
    """The yard west of the sheds, with the trams where the lidar saw them, all standing level on its rails."""
    heading, floor = math.radians(m.site.raw["heading"]), m.site.up(m.site.raw["paved_z"])
    paving(m, floor)
    for x, y, *_ in m.site.raw["trams"]:
        tram = Tram(m, np.array([x, y]) - m.site.at, heading, floor + PROUD_M, 0.0)
        tram.near() if m.near else tram.far()


if __name__ == "__main__":
    kit.main("trams")
