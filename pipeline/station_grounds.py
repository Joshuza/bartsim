"""The ground round a station that OpenStreetMap draws as multipolygons: car parks, bus plazas and bus islands.

The near ground tiles read only closed ways (street_surfaces.ways_of, open_air_ground's query), so a car park or a plaza mapped
as a relation gets no asphalt, no bays and no cars. At El Cerrito del Norte that left the whole bus transfer area and the west
car park as bare drawn ground. This plans those surfaces for blender/build_station_grounds.py:

  lots       surface car parks (amenity=parking relations): asphalt, the bays of street_surfaces.bays() and cars in some
  plazas     highway=pedestrian areas and public_transport=platform ways: concrete over a kerb, red where buses stop [PHOTO]
  islands    area:highway=traffic_island and small landuse=grass ways inside the site: planted beds over a kerb
  stops      bus stops named for the station: [PHOTO] each has a glass shelter with a blue roof
  buses      a few buses standing at the stops, as yards in road_traffic.json (parked_yards.py)
  pads       the concrete strips where buses stand, in lanes that are asphalt elsewhere
  fences     the black chain-link fence along the back of a bus island, open at the crosswalks
  shelters   shelters on a bus island whose stops OpenStreetMap does not have
  lamps      along the edge of each plaza where buses stop, and one in each of a car park's islands [PHOTO]: x, y and the
             way its arm reaches (0, 0 for two arms)

  tools/lidar/.venv/bin/python pipeline/station_grounds.py [--check] [SITE ...]

[PHOTO] Wikimedia Commons, "New west busway at El Cerrito del Norte station, March 2021" and "WestCAT route JL bus at El Cerrito
del Norte station, July 2022"; BART's transit stops map of the station (revised March 2017).
Reads  data/open_air/cache/station_<site>.json (Overpass, fetched once), assets/sf/centerline_red.json, the open-air plans (trees)
Writes data/open_air/station_grounds/<site>.json
"""
from __future__ import annotations

import json
import math
import sys
import time
import urllib.parse
import urllib.request

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon

import build_centerline as bc
import open_air_data as oa
import red_line_ground as rg
from street_surfaces import BAY_DEPTH_M, BAY_M, bays, driveways

# Each site: the box to read (south, west, north, east in degrees) and the name its bus stops carry.
SITES = {"del_norte": ((37.9215, -122.3215, 37.9290, -122.3140), "El Cerrito del Norte"),
         "west_oakland": ((37.8025, -122.2990, 37.8068, -122.2910), "West Oakland")}
OUT = oa.OUT / "station_grounds"
OVERPASS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter")
LOT_FULL = 0.62        # [ASSUMED] a weekday after the morning rush; BART's lots fill early, fewer since 2020
BUSES = 4              # [ASSUMED] buses standing at the bays at once; the stops map lists 15 routes at its bays
FENCE_POST_M = 3.0     # [PHOTO] between the fence's posts, against a shelter 4.2 m long
LAMP_STEP_M = 24.0     # [PHOTO] the tall lamps along the busway's kerb
LAMP_IN_M = 1.2        # [PHOTO] back from the kerb
ISLAND_MOST_M2 = 400.0  # a grass way larger than this is a park, not an island
ISLAND_NEAR_M = 10.0   # an island farther than this from every planned car park and plaza stays the near tiles' own ground
BUSWAY_NEAR_M = 8.0    # a pedestrian way this near a bus lane is a bus island; the rest are sidewalks the near tiles draw
STOP_NEAR_M = 4.0      # an unnamed stop this near the station's plazas is one of its bays
STOP_KERB_M = 8.0      # a stop farther than this from every bus lane serves a street the plan has no lane for
# Strips beside a site's track, as [s from, s to, metres left from, to], and places as (s, metres left). Read off the NAIP aerial (public domain)
# straightened along our track, medians over 25 m of lane: concrete 128 to 137, asphalt 81 to 109, and eight dark shelter roofs on the island.
# [PHOTO] the Commons busway photo has the same concrete along the saw-tooth kerb, the asphalt beyond it, and the fence.
PADS = {"del_norte": [[38040, 38192, 27.0, 33.7], [38018, 38200, 14.0, 20.7]]}
FENCES = {"del_norte": [[38040, 38071, 25.55], [38081, 38158, 25.55], [38167, 38193, 25.55]]}
SHELTERS = {"del_norte": [(s, 27.6) for s in (38057, 38067.5, 38100, 38118, 38136, 38150, 38174, 38190)]}
BRICK = {16732050}  # OpenStreetMap areas paved in red brick, by the NAIP aerial; every other plaza is concrete
KINDS = ("lot", "plaza", "island")
# The ground under and beside the tracks is the station model's own (blender/build_station_el_cerrito.py builds del Norte's
# 2021 ground floor there): nothing is planned from this far right of our track to this far left of it.
STATION_RIGHT_M, STATION_LEFT_M = 12.0, 18.0


def fetch(site: str) -> dict:
    """The site's OpenStreetMap data, read once from Overpass and kept."""
    path = oa.CACHE / f"station_{site}.json"
    if path.exists():
        return json.loads(path.read_text())
    s, w, n, e = SITES[site][0]
    bb = f"{s},{w},{n},{e}"
    keys = ("amenity", "highway", "building", "public_transport", "landuse", '"area:highway"', "barrier", "leisure")
    query = f"[out:json][timeout:90];({''.join(f'nwr({bb})[{k}];' for k in keys)});out body geom;"
    for attempt in range(6):
        url = OVERPASS[attempt % len(OVERPASS)]
        try:
            req = urllib.request.Request(url, urllib.parse.urlencode({"data": query}).encode(), headers={"User-Agent": bc.UA})
            data = json.loads(urllib.request.urlopen(req, timeout=120).read())
            path.write_text(json.dumps(data))
            return data
        except (OSError, ValueError) as err:  # the servers are often full; try again later
            print(f"[station_grounds] {url}: {err}; waiting", flush=True)
            time.sleep(20 * (attempt + 1))
    raise SystemExit(f"Overpass gave no data for {site}")


def rings(line: rg.Line, rel: dict, role: str) -> list[Polygon]:
    pieces = [oa.way_xy(line, m["geometry"]) for m in rel.get("members", []) if m.get("role") == role and len(m.get("geometry", [])) >= 2]
    return list(shapely.ops.polygonize(shapely.ops.linemerge([LineString(p) for p in pieces]))) if pieces else []


def area_of(line: rg.Line, e: dict) -> shapely.Geometry | None:
    """A closed way or a multipolygon as one shape, holes cut out."""
    if e["type"] == "way":
        xy = oa.way_xy(line, e.get("geometry", []))
        return shapely.make_valid(Polygon(xy)) if len(xy) >= 4 and np.allclose(xy[0], xy[-1]) else None
    outer, inner = rings(line, e, "outer"), rings(line, e, "inner")
    return shapely.make_valid(shapely.union_all(outer).difference(shapely.union_all(inner))) if outer else None


def kind_of(e: dict) -> str | None:
    t = e.get("tags", {})
    if t.get("amenity") == "parking" and t.get("parking", "surface") == "surface" and "building" not in t:
        return "lot" if e["type"] == "relation" else None  # closed ways are the near tiles' own (street_surfaces.is_lot)
    if t.get("public_transport") == "platform" and e["type"] == "way":
        return "plaza"
    if t.get("highway") == "pedestrian" and (e["type"] == "relation" or t.get("area") == "yes"):
        return "plaza"
    if t.get("area:highway") == "traffic_island" or t.get("landuse") == "grass":
        return "island"
    return None


def parts(g: shapely.Geometry) -> list[Polygon]:
    return [p for p in getattr(g, "geoms", [g]) if isinstance(p, Polygon) and not p.is_empty]


def stops(line: rg.Line, data: dict, name: str, bus_ways: list[LineString], plazas: list[Polygon]) -> list[dict]:
    """The site's bus stops (named for the station, or unnamed on one of its plazas): where, the kerb of their lane, and the way a
    bus there faces (along its lane)."""
    out = []
    on_plaza = shapely.union_all(plazas).buffer(STOP_NEAR_M) if plazas else Polygon()
    for e in data["elements"]:
        t = e.get("tags", {})
        if e["type"] != "node" or t.get("highway") != "bus_stop" or not bus_ways:
            continue
        p = line.frame.en([(e["lat"], e["lon"])])[0]
        if name.lower() not in t.get("name", "").lower() and ("name" in t or not on_plaza.contains(Point(p))):
            continue
        lane = min(bus_ways, key=lambda w: w.distance(Point(p)))
        if lane.distance(Point(p)) > STOP_KERB_M:
            continue
        d = lane.project(Point(p))
        a, b = (np.array(lane.interpolate(d + k).coords[0]) for k in (-1.0, 1.0))
        out.append({"at": np.round(p, 2).tolist(), "kerb": np.round(np.array(lane.interpolate(d).coords[0]), 2).tolist(),
                    "heading": round(math.degrees(math.atan2(*(b - a)[::-1])), 1)})
    return out


def kerb_lamps(plaza: Polygon, bus_ways: list[LineString]) -> list[list[float]]:
    """Lamps every LAMP_STEP_M along the stretch of a plaza's edge that buses run beside, a little in from the kerb."""
    edge, out, last = plaza.exterior, [], -1e9
    for d in np.arange(0, edge.length, 2.0):
        if d - last < LAMP_STEP_M or min(w.distance(edge.interpolate(d)) for w in bus_ways) > 5.0:
            continue
        p, q = (np.array(edge.interpolate(d + k).coords[0]) for k in (0.0, 1.0))
        inward = np.array([-(q - p)[1], (q - p)[0]]) / max(np.hypot(*(q - p)), 1e-9)
        inward = inward if plaza.contains(Point(p + inward * LAMP_IN_M)) else -inward
        out.append([*np.round(p + inward * LAMP_IN_M, 2).tolist(), *np.round(-inward, 3).tolist()])  # the arm reaches over the lane
        last = d
    return out


def lot_plan(lot: Polygon, roads: shapely.STRtree, rng: np.random.Generator, buildings: shapely.Geometry) -> tuple[dict, list, list]:
    """A car park's outline, islands and bay lines, the cars in some bays, and a lamp in each of its islands. A hole that is mostly
    a building's footprint is no island: it stays asphalt under the near tile's own building."""
    islands = [r for r in lot.interiors if Polygon(r).intersection(buildings).area < Polygon(r).area / 2]
    holes = shapely.union_all([Polygon(r) for r in lot.interiors]) if lot.interiors else Polygon()
    stalls = [(p, u, v, head) for p, u, v, head in bays(np.array(lot.exterior.coords), roads)
              if not holes.intersects(Point(p).buffer(BAY_DEPTH_M / 2))]
    lines = {}
    for p, u, v, _ in stalls:
        for side in (-1, 1):
            a, b = (p + side * u * BAY_M / 2 + end * v * BAY_DEPTH_M / 2 for end in (-1, 1))
            lines[tuple(np.round((a + b) / 2, 1))] = np.round([a, b], 2).tolist()  # neighbours share a line
    cars = []
    for p, _, v, head in stalls:
        if rng.random() < LOT_FULL:
            facing = head * (1 if rng.random() < 0.8 else -1)  # one in five has backed in, as road_traffic.in_lots
            cars.append([*np.round(p + rng.normal(0, 0.12, 2), 2).tolist(), round(math.degrees(math.atan2(*(v * facing)[::-1])), 1)])
    lamps = [[*np.round(np.array(Polygon(r).representative_point().coords[0]), 2).tolist(), 0.0, 0.0]  # two arms along the rows
             for r in islands if Polygon(r).area > 6]
    return ({"outer": np.round(np.array(lot.exterior.coords), 2).tolist(), "holes": [np.round(np.array(r.coords), 2).tolist() for r in islands],
             "lines": list(lines.values())}, cars, lamps)


def corridor(xy: np.ndarray, t: np.ndarray, right: float, left: float) -> Polygon:
    """The band from right metres right of a track (points xy, unit tangents t) to left metres left of it."""
    normal = np.column_stack([-t[:, 1], t[:, 0]])
    return Polygon(np.vstack([xy - normal * right, (xy + normal * left)[::-1]])).buffer(0)


def beside(line: rg.Line, s, left) -> np.ndarray:
    """The points left metres left of the track at the places s."""
    s, left = np.broadcast_arrays(np.asarray(s, float), np.asarray(left, float))
    at = lambda v: np.column_stack([np.interp(v, line.s, line.xy[:, k]) for k in (0, 1)])
    t = at(s + 0.5) - at(s - 0.5)
    t /= np.hypot(*t.T)[:, None]
    return at(s) + np.column_stack([-t[:, 1], t[:, 0]]) * left[:, None]


def pads(line: rg.Line, site: str, plazas: list[Polygon]) -> list[Polygon]:
    """The concrete strips of the bus lanes, up to the kerbs of the plazas and islands beside them."""
    out = []
    for s0, s1, l0, l1 in PADS.get(site, []):
        s = np.arange(s0, s1 + 1, 4.0)
        strip = Polygon(np.vstack([beside(line, s, l0), beside(line, s[::-1], l1)])).buffer(0)
        out += [g for g in parts(strip.difference(shapely.union_all(plazas))) if g.area > 5.0]
    return out


def plan(site: str) -> dict:
    line, data = rg.Line(), fetch(site)
    lat0, lon0, lat1, lon1 = SITES[site][0]
    box = np.array([oa.way_xy(line, [{"lat": a, "lon": o}])[0] for a, o in ((lat0, lon0), (lat1, lon1))])
    near = (line.xy[:, 0] > box[:, 0].min() - 200) & (line.xy[:, 0] < box[:, 0].max() + 200) \
        & (line.xy[:, 1] > box[:, 1].min() - 200) & (line.xy[:, 1] < box[:, 1].max() + 200)
    station = corridor(line.xy[near], line.t[near], STATION_RIGHT_M, STATION_LEFT_M)
    ways = [(e["tags"], oa.way_xy(line, e["geometry"])) for e in data["elements"]
            if e["type"] == "way" and "tags" in e and len(e.get("geometry", [])) >= 2]
    brick = shapely.union_all([area_of(line, e) for e in data["elements"] if e["id"] in BRICK]).buffer(0.1)
    shapes, whole = {k: [] for k in KINDS}, []  # whole: the plazas before the station's band is cut out, for finding the stops
    bus_ways = [LineString(xy) for t, xy in ways if t.get("highway") == "service" and t.get("bus") == "designated"]
    busway = shapely.union_all(bus_ways).buffer(BUSWAY_NEAR_M) if bus_ways else Polygon()
    for e in data["elements"]:
        kind = kind_of(e)
        geom = area_of(line, e) if kind else None
        if geom is None or geom.is_empty or kind == "island" and geom.area > ISLAND_MOST_M2:
            continue
        if kind == "plaza" and e["type"] == "way" and not geom.intersects(busway):
            continue
        whole += parts(geom) if kind == "plaza" else []
        shapes[kind] += [g for g in parts(geom.difference(station)) if g.area > 1.0]
    paved = shapely.union_all(shapes["lot"] + shapes["plaza"])
    shapes["island"] = [g for g in shapes["island"] if g.distance(paved) < ISLAND_NEAR_M]
    rng = np.random.default_rng(1714)
    buildings = shapely.union_all([g for g in (area_of(line, e) for e in data["elements"] if "building" in e.get("tags", {})) if g is not None])
    lots, cars, lamps = [], [], []
    for lot in shapes["lot"]:
        one, c, l = lot_plan(lot, driveways(ways), rng, buildings)
        lots.append(one)
        cars += c
        lamps += l
    for g in shapes["plaza"]:
        lamps += kerb_lamps(g, bus_ways) if bus_ways else []
    bus_stops = stops(line, data, SITES[site][1], bus_ways, whole)
    pick = sorted(rng.choice(len(bus_stops), size=min(BUSES, len(bus_stops)), replace=False)) if bus_stops else []
    corners = np.array([p for g in shapes["lot"] + shapes["plaza"] for p in g.envelope.exterior.coords])
    s_at = line.measure(corners)[0] if len(corners) else np.zeros(1)
    ring = lambda p: {"outer": np.round(np.array(p.exterior.coords), 2).tolist(), "holes": [np.round(np.array(r.coords), 2).tolist() for r in p.interiors]}
    return {"site": site, "s0": round(float(np.min(s_at)) - 50, 1), "s1": round(float(np.max(s_at)) + 50, 1),
            "lots": lots, "plazas": [ring(p) | ({"brick": True} if p.within(brick) else {}) for p in shapes["plaza"]], "islands": [ring(p) for p in shapes["island"]],
            "busways": [np.round(np.array(w.coords), 2).tolist() for w in bus_ways],
            "pads": [ring(p) for p in pads(line, site, shapes["plaza"])],
            "fences": [np.round(beside(line, np.linspace(s0, s1, round((s1 - s0) / FENCE_POST_M) + 1), left), 2).tolist() for s0, s1, left in FENCES.get(site, [])],
            "shelters": [np.round(np.r_[beside(line, [s], left)[0], beside(line, [s], 0)[0]], 2).tolist() for s, left in SHELTERS.get(site, [])],
            "stops": bus_stops, "buses": [[*bus_stops[k]["kerb"], bus_stops[k]["heading"]] for k in pick], "cars": cars, "lamps": lamps}


def check() -> None:
    rel = {"type": "relation", "tags": {"amenity": "parking"}, "members": []}
    assert kind_of(rel) == "lot" and kind_of({**rel, "type": "way"}) is None, "only relation lots: the tiles draw closed ways"
    assert kind_of({"type": "way", "tags": {"public_transport": "platform"}}) == "plaza"
    assert kind_of({"type": "way", "tags": {"amenity": "parking", "parking": "multi-storey"}}) is None
    square = Polygon([(0, 0), (20, 0), (20, 20), (0, 20)])
    assert len(kerb_lamps(square, [LineString([(-2, 0), (-2, 20)])])) == 2, "a lamp at each end of a 20 m kerb that buses pass, none on the other sides"
    band = corridor(np.array([[0.0, 0.0], [0.0, 100.0]]), np.array([[0.0, 1.0], [0.0, 1.0]]), 12, 18)
    assert band.contains(Point(-17, 50)) and band.contains(Point(11, 50)) and not band.contains(Point(-19, 50)), "18 m left, 12 m right"


def main() -> None:
    check()
    if "--check" in sys.argv:
        print("station_grounds checks pass")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    for site in [a for a in sys.argv[1:] if a in SITES] or SITES:
        p = plan(site)
        (OUT / f"{site}.json").write_text(json.dumps(p) + "\n")
        print(f"[station_grounds] {site}: {len(p['lots'])} lots, {sum(len(l['lines']) for l in p['lots'])} bay lines, {len(p['cars'])} cars, "
              f"{len(p['plazas'])} plazas, {len(p['islands'])} islands, {len(p['stops'])} stops, {len(p['lamps'])} lamps; s {p['s0']} to {p['s1']}")


if __name__ == "__main__":
    main()
