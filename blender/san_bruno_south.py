"""The two small buildings on the street south of San Bruno's hall, with their yard and street wall.

Sources:
  [LIDAR]   data/stations/signs_1215/sb_south_roofs.py: where they stand, their roofs' height and shape, the walls round the yard, what stands in it.
  [PHOTO]   "San Bruno station from across the street July 2018", far left: a pale arched roof, white walls with slate stripes, glass blocks in
            slate frames before them.
  [AERIAL]  the public aerial (USDA NAIP): both roofs nearly white.
  [GUESS]   the small building's walls, the number of stripes. No photo shows doors or windows.

Self-check, no Blender needed: python3 blender/san_bruno_south.py
"""
from __future__ import annotations

import san_bruno_hall as W
import san_bruno_outside as E
import san_bruno_roof as R
import station_kit as K

ROOF = 14.75, 0.0235, (-1.7, 10.2)  # [LIDAR] like the hall's roofs (san_bruno_roof.LOW): crown, how fast it falls, its eaves
PARTS = ((-12075.8, -12064.0), -1.7), ((-12064.0, -12049.0), -0.3)  # [LIDAR] its southern part reaches farther toward Huntington Avenue
INSET, EAVE = 0.5, 13.2  # the walls stand this far inside the roof's edge, their stripes end at this height
STREET_WALL = [(-12088.6, 4.5), (-12088.6, -0.3), (-12075.4, -0.3)]  # [LIDAR] the street lies at the walker's right
YARD_WALL = [(-12049.3, 15.5), (-12075.6, 15.5), (-12075.6, 9.9)]
WALL_UP = 0.5  # [LIDAR] these walls end at 11.9 m, the parapets round the openings at 11.4 m
UNITS = ((-12061.8, -12051.0), (11.2, 13.3), 12.4), ((-12073.5, -12067.0), (11.2, 14.6), 11.9)  # [LIDAR] boxes in the yard
SMALL = (-12094.0, -12084.0), (4.3, 11.8), (12.2, 12.5)  # [LIDAR] the small building's roof


def large(st: K.Station, M) -> None:
    for k, (s, east) in enumerate(PARTS):
        which = (*ROOF[:2], (east, ROOF[2][1]))
        line = R.arch(which)
        K.sweep(st, f"south_roof_{k}_under", line, *s, M.hall_roof, (R.CROWN_L, W.FLOOR_U), crisp=True)
        K.sweep(st, f"south_roof_{k}_top", [(l, u + R.SHEET) for l, u in line], *s, M.hall_roof, (R.CROWN_L, 80.0), crisp=True)
        for way, x in ((-1, s[0]), (1, s[1])):
            R.edge_strip(st, M, f"south_edge_{k}_{way > 0}", x, way, which)
        walls = s[0] + (INSET if k == 0 else 0.0), s[1] - (INSET if k else 0.0)
        l0, l1 = east + INSET, ROOF[2][1] - INSET
        E.striped(st, M, f"south_wall_{k}", walls, (l0, l1), EAVE)
        under = [(l, u - 0.02) for l, u in R.arch(which, (l0, l1))]
        K.prism(st, f"south_gable_{k}", [(l0, EAVE), (l1, EAVE), *under[::-1]], walls, M.parapet_white)["crisp"] = 1


def build(st: K.Station, M) -> None:
    large(st, M)
    E.fence(st, M, "south_street_wall", STREET_WALL, WALL_UP)
    E.fence(st, M, "south_yard_wall", YARD_WALL, WALL_UP)
    for k, (s, l, top) in enumerate(UNITS):
        K.box(st, f"south_unit_{k}", s, l, (W.FLOOR_U - E.SUNK, top), M.parapet_white, crisp=True, drop="z-")
    s, l, u = SMALL
    K.box(st, "south_small_walls", (s[0] + 0.4, s[1] - 0.4), (l[0] + 0.4, l[1] - 0.3), (W.FLOOR_U - E.SUNK, u[0]), M.parapet_white, crisp=True, drop="z- z+")
    K.box(st, "south_small_roof", s, l, u, M.hall_roof, crisp=True)


def self_check() -> None:
    assert abs(R.height(ROOF, -1.0) - 13.65) < 0.1 and abs(R.height(ROOF, 2.0) - 14.45) < 0.1 and abs(R.height(ROOF, 9.5) - 14.5) < 0.1  # [LIDAR]
    assert PARTS[1][0][1] == R.OPENINGS[0][0], "the building ends where the opening begins"
    assert all(R.height(ROOF, east + INSET) > EAVE + 0.1 for _, east in PARTS), "the stripes reach through the roof"
    assert all(R.height(ROOF, l) < R.height(R.LOW, l) for l in (0.5, 5.8, 10.0))
    print("san_bruno_south: self-check passed")


if __name__ == "__main__":
    self_check()
