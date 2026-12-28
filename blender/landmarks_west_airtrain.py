"""SFO's AirTrain stations: the platforms beside the guideway at Terminals 1 to 3, Garage A, the Grand Hyatt,
West Field Road and the Rental Car Center. pipeline/sfo_airtrain_stations.py says where each one hangs on the guideway.

[PHOTO] West Field Road: a gently arched grey roof of ribbed metal on blue-grey steel posts and beams, glass walls with a
rail in front, platform doors along the track, beams that carry the platform out from the guideway, a silver lift tower
and a steel stair. The Grand Hyatt's is a newer, flat white roof. [ASSUMED] Terminals 1 to 3 and Garage A are drawn in
the same two ways; where the stairs stand, and the Rental Car Center's columns.

  tools/lidar/.venv/bin/python pipeline/sfo_airtrain_stations.py
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
      --python blender/landmarks_west_airtrain.py -- [--to FOLDER] [--shots FOLDER] [--sites FOLDER]
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landmark_kit as kit  # noqa: E402
from landmark_kit import CONCRETE, Model, landmark, mix  # noqa: E402

COMMONS = "https://commons.wikimedia.org/wiki/File:"
SUBWAYNUT = "https://subwaynut.com/california/sfo_airtrain/"
PAINT, ROOF, UNDER, SILVER, PALE = (0.20, 0.25, 0.30), (0.27, 0.29, 0.31), (0.20, 0.21, 0.22), (0.52, 0.54, 0.56), (0.66, 0.67, 0.67)
GLASS, FLOOR = (0.16, 0.22, 0.25), (0.22, 0.21, 0.20)
FLOOR_UP_M = 1.05  # [ASSUMED] the platform over the lane's running surface: level with a car's floor
SLAB_M, DOORS_M = 0.55, 2.5  # the floor's thickness; the doors' and the glass walls' height
POST_EVERY_M = 7.5
LIFT_WAY = "w735435838"  # the Grand Hyatt station's lift tower
RISE_M = 1.0  # [LIDAR] the arched roof's middle over its edges, West Field Road


class Frame:
    """One station's own directions: a along the platform from its middle, b to the left of it, z over the model's ground."""

    def __init__(self, m: Model, row: dict) -> None:
        self.m, self.row = m, row
        self.o = np.array(row["middle"]) - m.site.at
        self.u = np.array(row["along"])
        self.v = np.array([-self.u[1], self.u[0]])
        self.turn = math.degrees(math.atan2(self.u[1], self.u[0]))
        self.half, self.left, self.right = row["long"] / 2, row["left"], row["right"]
        self.lane = m.site.up(row["lane_z"])
        self.floor, self.roof = self.lane + FLOOR_UP_M, self.lane + row["roof"]

    def at(self, a: float, b: float) -> np.ndarray:
        return self.o + self.u * a + self.v * b

    def slab(self, a, b, z, rgb, mat: str = "matte") -> None:
        """A box from its ranges along, across and up."""
        ring = [self.at(a[0], b[0]), self.at(a[1], b[0]), self.at(a[1], b[1]), self.at(a[0], b[1])]
        self.m.block(ring, z[0], z[1], rgb, mat, under=True)

    def sheet(self, a, b: float, z, rgb, mat: str = "glass") -> None:
        """An upright sheet along the platform, seen from both sides."""
        p, q = self.at(a[0], b), self.at(a[1], b)
        self.m.panel(p, q, *z, rgb, mat)
        self.m.panel(q, p, *z, rgb, mat)


def arch(f: Frame) -> list[tuple[float, float]]:
    """The roof's outline across the platform, from right to left."""
    lo, hi = f.right - (0.2 if f.row["lanes"][1] else 1.2), f.left + (0.2 if f.row["lanes"][0] else 1.2)
    if f.row["kind"] == "flat":
        return [(lo, f.roof), (hi, f.roof)]
    n = 8 if f.m.near else 4
    return [(lo + (hi - lo) * k / n, f.roof - RISE_M * (2 * k / n - 1) ** 2) for k in range(n + 1)]


def roof(f: Frame) -> None:
    """The roof with its rim, its ribs underneath and the posts that carry it."""
    m, line, flat = f.m, arch(f), f.row["kind"] == "flat"
    top, rim, thick = (PALE, PALE, 0.5) if flat else (ROOF, PAINT, 0.3)
    a0, a1 = -f.half + 1.5, f.half - 1.5
    point = lambda a, b, z: (*f.at(a, b), z)  # noqa: E731
    for (b0, z0), (b1, z1) in zip(line, line[1:]):
        m.quad("metal" if not flat else "matte", [point(a0, b0, z0), point(a1, b0, z0), point(a1, b1, z1), point(a0, b1, z1)], top)
        m.quad("matte", [point(a0, b1, z1 - thick), point(a1, b1, z1 - thick), point(a1, b0, z0 - thick), point(a0, b0, z0 - thick)], UNDER if not flat else PALE)
        m.quad("matte", [point(a0, b0, z0 - thick), point(a0, b0, z0), point(a0, b1, z1), point(a0, b1, z1 - thick)], rim)
        m.quad("matte", [point(a1, b1, z1 - thick), point(a1, b1, z1), point(a1, b0, z0), point(a1, b0, z0 - thick)], rim)
    (b0, z0), (b1, z1) = line[0], line[-1]
    m.quad("matte", [point(a0, b0, z0 - thick), point(a1, b0, z0 - thick), point(a1, b0, z0), point(a0, b0, z0)], rim)
    m.quad("matte", [point(a1, b1, z1 - thick), point(a0, b1, z1 - thick), point(a0, b1, z1), point(a1, b1, z1)], rim)
    bays = max(2, round((a1 - a0 - 2) / POST_EVERY_M))
    for k in range(bays + 1):
        a = a0 + 1 + (a1 - a0 - 2) * k / bays
        for b in (f.right + 0.45, f.left - 0.45):
            high = float(np.interp(b, [p[0] for p in line], [p[1] for p in line])) - thick
            if m.near or k % 2 == 0:
                m.beam(point(a, b, f.floor), point(a, b, high), 0.28, PALE if flat else PAINT, "matte")
        if m.near:
            for (p0, q0), (p1, q1) in zip(line, line[1:]):
                m.beam(point(a, p0, q0 - thick - 0.15), point(a, p1, q1 - thick - 0.15), 0.22, PALE if flat else PAINT, "matte", h=0.3)


def walls(f: Frame) -> None:
    """Platform doors along each track, a glass wall with a rail along the other side, and both ends."""
    m = f.m
    for b, track in ((f.left - 0.15, f.row["lanes"][0]), (f.right + 0.15, f.row["lanes"][1])):
        f.sheet((-f.half + 1, f.half - 1), b, (f.floor + (0.0 if track else 0.2), f.floor + DOORS_M), GLASS)
        f.slab((-f.half + 1, f.half - 1), (b - 0.12, b + 0.12), (f.floor + DOORS_M, f.floor + DOORS_M + (0.55 if track else 0.12)), SILVER, "metal")
        if not m.near:
            continue
        step = 2.4 if track else 3.0
        for k in range(int((2 * f.half - 2) / step) + 1):
            a = -f.half + 1 + k * step
            m.beam((*f.at(a, b), f.floor), (*f.at(a, b), f.floor + DOORS_M), 0.14, SILVER)
        if not track:
            for z in (0.5, 1.1):
                m.beam((*f.at(-f.half, b), f.floor + z), (*f.at(f.half, b), f.floor + z), 0.07, SILVER)


def under(f: Frame) -> None:
    """The floor, its edge beam, and the beams that carry it out from the guideway (or the columns where there is none)."""
    m = f.m
    f.slab((-f.half, f.half), (f.right, f.left), (f.floor - SLAB_M, f.floor), CONCRETE)
    m.flat([f.at(-f.half + 0.3, f.right + 0.3), f.at(f.half - 0.3, f.right + 0.3), f.at(f.half - 0.3, f.left - 0.3), f.at(-f.half + 0.3, f.left - 0.3)], f.floor + 0.02, FLOOR)
    reach = (f.right + 0.5, f.left - 0.5)  # the floor already lies over the edge of the guideway's deck
    count = max(2, round(2 * f.half / 13))
    for k in range(count + 1) if m.near else ():
        a = -f.half + 2 + (2 * f.half - 4) * k / count
        f.slab((a - 0.45, a + 0.45), reach, (f.floor - SLAB_M - 1.3, f.floor - SLAB_M), mix(CONCRETE, (0, 0, 0), 0.1))


def way_up(f: Frame, end: int, back: int) -> None:
    """A silver lift tower and a steel stair that folds down to the street, past one end of the platform.
    end: 1 at the far end, -1 at the near one. back: the side of the platform away from the track."""
    m = f.m
    side = (f.left - 1.9) if back > 0 else (f.right + 1.9)
    a0 = end * (f.half + 2.2)
    m.box((*f.at(a0, side), 0), (3.2, 3.4, f.floor + 4.2), SILVER, "metal", turn_deg=f.turn)
    f.slab(tuple(sorted((end * f.half, end * (f.half + 12)))), (side - 3.4 if back > 0 else side + 1.7, side - 1.7 if back > 0 else side + 3.4), (f.floor - 0.25, f.floor), CONCRETE)
    flights, b = 4, (side - 2.6 if back > 0 else side + 2.6)
    for k in range(flights):
        z0, z1 = f.floor - f.floor * k / flights, f.floor - f.floor * (k + 1) / flights
        a, c = (end * (f.half + 12), end * (f.half + 5)) if k % 2 == 0 else (end * (f.half + 5), end * (f.half + 12))
        out = b + (0.0 if k % 2 == 0 else -back * 1.7)
        m.beam((*f.at(a, out), z0 - 0.15), (*f.at(c, out), z1 - 0.15), 1.5, PAINT, "matte", h=0.3)
        m.beam((*f.at(c, out), z1 - 0.15), (*f.at(a, out), z0 - 0.15), 1.5, PAINT, "matte", h=0.28)
        if m.near:
            for edge in (-0.7, 0.7):
                m.beam((*f.at(a, out + edge), z0 + 1.0), (*f.at(c, out + edge), z1 + 1.0), 0.08, SILVER)
                m.beam((*f.at(a, out + edge), z0 + 0.5), (*f.at(c, out + edge), z1 + 0.5), 0.05, SILVER)
    for a in (f.half + 5, f.half + 12):
        for edge in (b + back * 0.9, b - back * 2.6):
            m.beam((*f.at(end * a, edge), 0), (*f.at(end * a, edge), f.floor + 1.0), 0.22, PAINT, "matte")


def station(m: Model, row: dict) -> Frame:
    f = Frame(m, row)
    under(f)
    walls(f)
    roof(f)
    return f


@landmark("sfo_airtrain_terminals", refs=[COMMONS + "AirTrain_at_Garage_G_BART_station,_February_2020.jpg", "OpenStreetMap platforms, USGS 3DEP lidar roofs"], near_m=600, show_m=3000)
def terminals(m: Model) -> None:
    for row in m.site.raw["stations"]:
        station(m, row)


@landmark("sfo_airtrain_hyatt", refs=[SUBWAYNUT + "grand_hyatt_at_sfo/index.php", SUBWAYNUT + "garage_a/index.php"], near_m=600, show_m=3500)
def hyatt(m: Model) -> None:
    for row in m.site.raw["stations"]:
        f = station(m, row)
    for part in m.site.parts:  # its lift tower, on OpenStreetMap's outline; [ASSUMED] it ends just under the guideway
        if part["osm"] == LIFT_WAY:
            m.block(part["outline"], 0, f.lane - 2.1, SILVER, "metal")


@landmark("sfo_airtrain_west_field", refs=[COMMONS + "Airtrain_SFO_West_Field_Road_Station.jpg", COMMONS + "AirTrain_nearing_West_Field_Road_station,_July_2018.JPG",
                                           SUBWAYNUT + "west_field_road/index.php"], near_m=750, show_m=3500)
def west_field(m: Model) -> None:
    for row in m.site.raw["stations"]:
        way_up(station(m, row), -1 if "terminals" in row["name"] else 1, -1 if row["lanes"][0] else 1)


@landmark("sfo_airtrain_rental", refs=[SUBWAYNUT + "rental_car_center/index.php"], near_m=1000, show_m=3500)
def rental(m: Model) -> None:
    """Our guideway ends here, so the station brings its own piece of deck, on columns."""
    f = station(m, m.site.raw["stations"][0])
    f.slab((-f.half, f.half + 2), (f.right - 5.5, f.left + 4.2), (f.lane - 1.9, f.lane), CONCRETE)
    for a in (-0.75, -0.25, 0.25, 0.75):
        m.tube([(*f.at(a * f.half, 0), -2), (*f.at(a * f.half, 0), f.lane - 1.9)], 1.0, CONCRETE, "matte", sides=12 if m.near else 6)
    way_up(f, 1, 1)


if __name__ == "__main__":
    if "--sites" in sys.argv:  # the folder of another sites_airtrain.json, for a guideway that is not in the game yet
        k = sys.argv.index("--sites")
        kit.DATA = Path(sys.argv[k + 1]).resolve()
        del sys.argv[k:k + 2]
    kit.main("airtrain")
