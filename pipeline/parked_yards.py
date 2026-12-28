"""Vehicles that stand in rows in yards beside the open-air line, each of a shape of its own. The cars along the
streets and in car parks are road_traffic.py's, which writes these into the same file.

  tools/lidar/.venv/bin/python pipeline/parked_yards.py           puts the rows into assets/sf/road_traffic.json and settles its cars
  tools/lidar/.venv/bin/python pipeline/parked_yards.py --check

[LIDAR] places and headings are read from the half-metre grid of USGS 3DEP lidar (data/open_air/red_north/lidar_s41500.npz).
[CABCAM] the kind and which way they face: BART's Cab Cam northbound, video yYVpPqd66FA, just before Richmond.

Every car and vehicle then goes on the ground of today, all wheels down (car_ground.py).

Station grounds: the cars and buses that pipeline/station_grounds.py plans for the car parks and bus plazas OpenStreetMap draws as
multipolygons (road_traffic.py reads closed ways only). Their cars take the place of any parked car inside those lots.

Reads data/red_line/ground/near_s*.npz and near_s*_streets.npz, data/open_air/station_grounds/*.json. `yards` in road_traffic.json: [shape, x, y (decimetres), z (centimetres),
heading (degrees anticlockwise from east), rise along the nose and to the left (per mille)] for each vehicle.
"""
from __future__ import annotations

import json
import sys

import numpy as np
import shapely

import build_centerline as bc
import car_ground
import red_line_ground as rg

OUT = bc.ROOT / "assets" / "sf" / "road_traffic.json"
# shape in sim/src/trafficPlacement.js, the middles of the first and the last vehicle, how many, the way they face
ROWS = (("bus_actransit", (7411.6, 22011.7), (7450.0, 22013.8), 11, 290),)  # the yard at s 41600, 27 to 60 m right of the line
STATIONS = bc.DATA / "open_air" / "station_grounds"
LOT_UP_M, LANE_UP_M = 0.06, 0.07  # a station's car park over the ground (build_station_grounds.LAY_M), a lane (street_surfaces.LIFT_M)
BAY_ROOM_DM = 55  # the longest vehicle a bay takes, its depth (street_surfaces.BAY_DEPTH_M)


class Drawn:
    """The streets and the ground of the near tiles, as triangles."""

    def __init__(self, tiles: list[np.ndarray]) -> None:
        self.tris = np.concatenate(tiles).astype(float)
        self.tree = shapely.STRtree(shapely.polygons(self.tris[:, :, :2]))

    def heights(self, xy: np.ndarray) -> np.ndarray:
        """The highest surface at each place, not a number where there is none."""
        out = np.full(len(xy), -np.inf)
        at, k = self.tree.query(shapely.points(xy), predicate="intersects")
        a, b, c = (self.tris[k, i] for i in range(3))
        across = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
        ok = np.abs(across) > 1e-9
        p, a, b, c, across = xy[at][ok], a[ok], b[ok], c[ok], across[ok]
        u = ((p[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (p[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])) / across
        v = ((b[:, 0] - a[:, 0]) * (p[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (p[:, 0] - a[:, 0])) / across
        np.maximum.at(out, at[ok], a[:, 2] + u * (b[:, 2] - a[:, 2]) + v * (c[:, 2] - a[:, 2]))
        return np.where(np.isfinite(out), out, np.nan)


def drawn() -> Drawn:
    tiles = []
    for path in sorted(rg.OUT.glob("near_s*_streets.npz")):
        streets, ground = np.load(path), np.load(path.with_name(path.name.replace("_streets", "")))
        faces = ground["faces"]
        mouth = path.with_name(path.name.replace("_streets", "_mouth"))
        if mouth.exists():  # the ground round a tunnel mouth takes the place of some squares (mouth_ground.py)
            own = np.load(mouth)
            faces = np.delete(faces, own["gone"].astype(int), axis=0)
            tiles.append(own["ground_v"][own["ground_t"]])
        tiles += [streets["road_v"][streets["road_t"]], ground["verts"][faces[:, [0, 1, 2]]], ground["verts"][faces[:, [0, 2, 3]]]]
    return Drawn(tiles)


def rows(ground: Drawn) -> list[list]:
    """Every vehicle of ROWS on the ground."""
    out = []
    for shape, first, last, count, heading in ROWS:
        at = np.linspace(first, last, count)
        out += [[shape, round(x * 10), round(y * 10), round(z * 100), heading] for (x, y), z in zip(at, ground.heights(at))]
    return out


def station_vehicles(ground: Drawn) -> tuple[shapely.Geometry, np.ndarray, list[list]]:
    """The station grounds' lots, their cars as parked rows and their buses as yard rows."""
    lots, cars, buses = [], [], []
    for path in sorted(STATIONS.glob("*.json")):
        plan = json.loads(path.read_text())
        lots += [shapely.Polygon(lot["outer"]) for lot in plan["lots"]]
        cars += plan["cars"]
        buses += plan["buses"]
    c = np.array(cars, float).reshape(-1, 3)
    xy, turn = c[:, :2], np.radians(c[:, 2])
    up = ground.heights(xy)
    c, xy, turn, up = c[np.isfinite(up)], xy[np.isfinite(up)], turn[np.isfinite(up)], up[np.isfinite(up)]
    rise = [np.nan_to_num(ground.heights(xy + way) - ground.heights(xy - way)) / 2 for way in
            (np.column_stack([np.cos(turn), np.sin(turn)]), np.column_stack([-np.sin(turn), np.cos(turn)]))]
    rows = np.column_stack([np.round(xy * 10), np.round((up + LOT_UP_M) * 100), np.round(c[:, 2]), np.round(rise[0] * 1000),
                            np.round(rise[1] * 1000), np.full(len(c), BAY_ROOM_DM)]).astype(int)
    b = np.array(buses, float).reshape(-1, 3)
    z = ground.heights(b[:, :2])
    yards = [["bus_actransit", round(x * 10), round(y * 10), round((h + LANE_UP_M) * 100), round(a)] for (x, y, a), h in zip(b, z) if np.isfinite(h)]
    return (shapely.union_all(lots) if lots else shapely.Polygon()), rows, yards


def merged(cars: np.ndarray, lots: shapely.Geometry, extra: np.ndarray) -> np.ndarray:
    """The parked cars without those inside the station grounds' lots, then the lots' own."""
    inside = shapely.contains_xy(lots, cars[:, 0] / 10, cars[:, 1] / 10) if not lots.is_empty else np.zeros(len(cars), bool)
    return np.vstack([cars[~inside], extra.reshape(-1, cars.shape[1])])


def check() -> None:
    slope = Drawn([np.array([[[0, 0, 0], [40, 0, 4], [40, 40, 4]], [[0, 0, 0], [40, 40, 4], [0, 40, 0]]])])  # rises 1 in 10 to the east
    assert np.allclose(slope.heights(np.array([[10, 5], [20, 30]])), [1, 2]) and np.isnan(slope.heights(np.array([[50, 5]]))[0])
    cars = np.array([[100, 50, 100, 0, 100, 0, 50], [500, 50, 300, 0, 0, 0, 50]])
    lot = shapely.Polygon([(0, 0), (20, 0), (20, 20), (0, 20)])
    out = merged(cars, lot, np.array([[150, 150, 5, 90, 0, 0, 55]]))
    assert out[:, 0].tolist() == [500, 150], "the cars inside a station's lot give way to the lot's own"


def main() -> None:
    check()
    if "--check" in sys.argv:
        print("parked_yards checks pass")
        return
    data, ground = json.loads(OUT.read_text()), drawn()
    lots, extra, buses = station_vehicles(ground)
    cars = merged(np.array(data["parked"]).reshape(-1, data["stride"]), lots, extra)
    car_ground.write(car_ground.grounded({**data, "parked": cars.ravel().tolist(), "yards": rows(ground) + buses}), OUT)
    print(f"{sum(row[3] for row in ROWS)} vehicles in yards, "
          f"{len(extra)} cars and {len(buses)} buses at station grounds")


if __name__ == "__main__":
    main()
