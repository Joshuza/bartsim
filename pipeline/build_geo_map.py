# /// script
# requires-python = ">=3.11"
# dependencies = ["shapely>=2", "certifi"]
# ///
"""The geographic map of BART behind the sim's full-screen map (sim/src/ui/networkMap.js): the
bay and the ocean, each line along its real track, and every station at its real place.

Run with the lidar venv, which has shapely:
  tools/lidar/.venv/bin/python pipeline/build_geo_map.py
Reads:
  data/gtfs/google_transit.zip   BART's GTFS feed (build_centerline.py fetches it): the stations,
                                 the lines between them (build_route_map.py) and shapes.txt, the
                                 path each train pattern takes
  data/osm/bay_coastline.json    OpenStreetMap's coastline ways (natural=coastline) around the bay,
                                 fetched from the Overpass API on the first run and cached
Writes assets/map/bart_map.json, about 225 KB (build_street_map.py adds the streets):
  origin     the sim's map frame (build_centerline.py ORIGIN): x metres east and y metres north of
             it, so the train's own position (track.js at) lands on the map as it is
  stations   { code: { name, x, y } }
  legs       [{ a, b, lines, points }]: the track between two neighbouring stations, from a to b,
             and the lines that run along it. Each leg runs on from the one before it on the same
             line, so a line's bands keep their side from leg to leg (orient_legs)
  water      polygons [outer ring, holes...] of the bay and the ocean, simplified to WATER_TOLERANCE_M
  extent     { x0, y0, x1, y1 }: BBOX in metres, the edge of the water data
  credit     the attribution the map shows

OpenStreetMap's coastline is drawn with the land on its left (wiki.openstreetmap.org/wiki/Coastline),
so every piece of the box the coastline cuts up is water when it lies on the coastline's right.
Ends with an assert-based self-check before writing.
"""
import json
import math
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import defaultdict, deque
from pathlib import Path

from shapely import LineString, Point, box, unary_union
from shapely.ops import linemerge, polygonize
from shapely.geometry import MultiPolygon, Polygon
from shapely.ops import substring

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_route_map  # noqa: E402  (the stations and legs, and its GTFS reader)

ROOT = Path(__file__).resolve().parents[1]
GTFS = ROOT / "data" / "gtfs" / "google_transit.zip"
COAST = ROOT / "data" / "osm" / "bay_coastline.json"
OUT = ROOT / "assets" / "map" / "bart_map.json"
OVERPASS = "https://overpass-api.de/api/interpreter"
UA = "rail-map-research/0.1 (personal non-commercial use)"  # as build_centerline.py
BUSY = (429, 502, 503, 504)  # HTTP answers that mean "try again later"
RETRY_WAITS_S = (30, 60, 120, 240)
ORIGIN = (37.7369, -122.4352)  # build_centerline.py ORIGIN: every asset shares this frame
# South, west, north, east: every BART station (Berryessa 37.37 N to Antioch 38.00 N, Daly City
# 122.47 W to Antioch 121.78 W) with enough around them that the whole system, zoomed out on a
# wide laptop screen or a tall phone, never shows the edge of the data. The map keeps its view
# inside this box (the "extent" in the output).
BBOX = (36.75, -123.25, 38.65, -120.95)
WATER_TOLERANCE_M = 12.0  # the shore is simplified this far: piers and wharves keep their shape
MIN_WATER_M2 = 60_000.0  # ponds, sloughs and islets smaller than this are left out
TRACK_TOLERANCE_M = 1.5  # so curves stay round at the closest zoom, 1.6 pixels a metre
RAIL = "1"


class Frame:
    """build_centerline.py's frame: metres east and north of an origin, WGS84 radii there."""

    def __init__(self, lat0: float, lon0: float) -> None:
        a, f = 6378137.0, 1 / 298.257223563
        e2, s = f * (2 - f), math.sin(math.radians(lat0))
        self.lat0, self.lon0 = lat0, lon0
        self.m_per_deg_n = math.radians(a * (1 - e2) / (1 - e2 * s * s) ** 1.5)
        self.m_per_deg_e = math.radians(a / math.sqrt(1 - e2 * s * s) * math.cos(math.radians(lat0)))

    def en(self, lat: float, lon: float) -> tuple[float, float]:
        return ((lon - self.lon0) * self.m_per_deg_e, (lat - self.lat0) * self.m_per_deg_n)


def overpass(query: str, path: Path) -> dict:
    """The Overpass API's answer to a query, cached at path with the query beside it in .meta.json.

    A busy server (BUSY) is tried again after a wait that doubles."""
    meta_path = path.with_suffix(".json.meta.json")
    if path.exists() and meta_path.exists() and json.loads(meta_path.read_text()).get("query") == query:
        return json.loads(path.read_text())
    try:
        import certifi  # the lidar venv's Python has no certificates of its own
        import ssl
        context = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        context = None
    request = urllib.request.Request(OVERPASS, data=urllib.parse.urlencode({"data": query}).encode(), headers={"User-Agent": UA})
    print(f"fetching {path.name} from {OVERPASS}", flush=True)
    for wait_s in (*RETRY_WAITS_S, None):
        try:
            with urllib.request.urlopen(request, timeout=240, context=context) as response:
                body = response.read()
            break
        except urllib.error.HTTPError as error:
            if error.code not in BUSY or wait_s is None:
                raise
            print(f"  answered {error.code}, trying again in {wait_s} s", flush=True)
            time.sleep(wait_s)
    answer = json.loads(body)
    # A query that ran out of time or memory still answers 200, with what it had and a remark.
    assert "remark" not in answer, f"{path.name}: {answer.get('remark')}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    meta_path.write_text(json.dumps({"url": OVERPASS, "query": query, "fetched": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}))
    return answer


def fetch_coastline() -> dict:
    """The coastline ways in BBOX with their points, from Overpass, cached in data/osm/."""
    return overpass(f'[out:json][timeout:180];way["natural"="coastline"]({",".join(map(str, BBOX))});out geom;', COAST)


def water_polygons(coast: dict, frame: Frame) -> MultiPolygon:
    """The water inside BBOX: the pieces the coastline cuts the box into that lie on its right."""
    s, w, n, e = BBOX
    (x0, y0), (x1, y1) = frame.en(s, w), frame.en(n, e)
    area = box(x0, y0, x1, y1)
    ways = [LineString([frame.en(p["lat"], p["lon"]) for p in el["geometry"]]) for el in coast["elements"] if len(el.get("geometry", [])) > 1]
    merged = linemerge(ways, directed=True)  # keeps each way's direction
    lines = [g for g in getattr(merged, "geoms", [merged])]
    clipped = [part for line in lines for part in getattr(line.intersection(area), "geoms", [line.intersection(area)]) if part.length > 0]
    pieces = list(polygonize(unary_union([*clipped, area.exterior]).geoms))
    coastline = [line for line in clipped if isinstance(line, LineString)]

    def is_water(piece: Polygon) -> bool:
        p = piece.representative_point()
        nearest = min(coastline, key=lambda line: line.distance(p))
        along = nearest.project(p)
        a = nearest.interpolate(max(0.0, along - 1.0))
        b = nearest.interpolate(min(nearest.length, along + 1.0))
        on = nearest.interpolate(along)
        cross = (b.x - a.x) * (p.y - on.y) - (b.y - a.y) * (p.x - on.x)
        return cross < 0  # on the right of the coastline's direction

    water = unary_union([piece for piece in pieces if is_water(piece)]).simplify(WATER_TOLERANCE_M)
    kept = []
    for poly in getattr(water, "geoms", [water]):
        if poly.area < MIN_WATER_M2:
            continue
        holes = [ring for ring in poly.interiors if Polygon(ring).area >= MIN_WATER_M2]
        kept.append(Polygon(poly.exterior, holes))
    return MultiPolygon(kept)


def leg_shapes(feed: zipfile.ZipFile, frame: Frame, stations: dict, legs: list) -> dict:
    """The track between each pair of neighbouring stations, cut from the GTFS shape of a train that runs it."""
    read = build_route_map.read
    stops = {stop["stop_id"]: stop for stop in read(feed, "stops.txt")}
    # Station codes as build_route_map.py gives them: one per parent station (Coliseum's BART and
    # airport-connector platforms, A30 and H10, are one station).
    platforms = {sid: stop["parent_station"] for sid, stop in stops.items() if stop["parent_station"] and "_" not in sid}
    station_code = {parent: sid.split("-")[0] for sid, parent in platforms.items()}
    platform_code = {sid: station_code[parent] for sid, parent in platforms.items()}
    rail_routes = {r["route_id"] for r in read(feed, "routes.txt") if r["route_type"] == RAIL}
    trip_shape = {t["trip_id"]: t["shape_id"] for t in read(feed, "trips.txt") if t["route_id"] in rail_routes and t["shape_id"]}
    points = defaultdict(list)
    for row in read(feed, "shapes.txt"):
        points[row["shape_id"]].append((int(row["shape_pt_sequence"]), frame.en(float(row["shape_pt_lat"]), float(row["shape_pt_lon"]))))
    shapes = {sid: LineString([p for _, p in sorted(pts)]) for sid, pts in points.items()}
    calls = defaultdict(list)
    for call in read(feed, "stop_times.txt"):
        if call["trip_id"] in trip_shape and call["stop_id"] in platform_code:
            calls[call["trip_id"]].append((int(call["stop_sequence"]), platform_code[call["stop_id"]]))
    patterns = {}  # (shape, stations in order) -> one example each
    for trip_id, trip_calls in calls.items():
        patterns[(trip_shape[trip_id], tuple(code for _, code in sorted(trip_calls)))] = True

    wanted = {tuple(sorted((a, b))) for a, b, _ in legs}
    found = {}
    for shape_id, codes in patterns:
        shape = shapes[shape_id]
        at = 0.0
        for a, b in zip(codes, codes[1:]):
            key = tuple(sorted((a, b)))
            # Each station's place on the shape, searching on from the last, so a shape that
            # doubles back (in and out of SFO) cuts in the right place.
            rest = substring(shape, at, shape.length)
            start = at + rest.project(Point(stations[a]["x"], stations[a]["y"]))
            rest = substring(shape, start, shape.length)
            end = start + rest.project(Point(stations[b]["x"], stations[b]["y"]))
            at = start
            if key in wanted and key not in found and a != b and end - start > 1.0:
                piece = substring(shape, start, end).simplify(TRACK_TOLERANCE_M)
                coords = [(round(x), round(y)) for x, y in piece.coords]
                found[key] = coords if key == (a, b) else coords[::-1]
    return found


def orient_legs(legs: list) -> list:
    """Each leg turned so it runs on from a neighbouring leg on the same line (a breadth-first walk)."""
    by_station = defaultdict(list)
    for k, (a, b, _, _) in enumerate(legs):
        by_station[a].append(k)
        by_station[b].append(k)
    oriented = {}
    for seed in range(len(legs)):
        if seed in oriented:
            continue
        oriented[seed] = legs[seed]
        queue = deque([seed])
        while queue:
            a, b, lines, _ = oriented[queue.popleft()]
            for end, leaving in ((b, True), (a, False)):  # legs going on from b, or coming into a
                for k in by_station[end]:
                    if k in oriented or not set(legs[k][2]) & set(lines):
                        continue
                    la, lb, ll, pts = legs[k]
                    starts_here = la == end
                    flip = starts_here != leaving
                    oriented[k] = (lb, la, ll, pts[::-1]) if flip else legs[k]
                    queue.append(k)
    return [oriented[k] for k in range(len(legs))]


def check(out: dict) -> None:
    stations, legs = out["stations"], out["legs"]
    frame = Frame(*ORIGIN)
    assert len(stations) == 50 and stations["M80"]["name"] == "Balboa Park"
    assert math.dist((stations["M80"]["x"], stations["M80"]["y"]), frame.en(37.7215, -122.4475)) < 100  # Balboa Park
    tube = next(leg for leg in legs if {leg["a"], leg["b"]} == {"M16", "M10"})
    assert len(tube["points"]) > 5 and set(tube["lines"]) == {"red", "yellow", "blue", "green"}
    for leg in legs:  # each leg's track starts and ends near its stations
        for code, end in ((leg["a"], leg["points"][0]), (leg["b"], leg["points"][-1])):
            assert math.dist((stations[code]["x"], stations[code]["y"]), end) < 400, (leg["a"], leg["b"], code)
    # Water under the middle of the bay, the ocean off Ocean Beach; land at Balboa Park and Walnut Creek.
    water = MultiPolygon([Polygon(p[0], p[1:]) for p in out["water"]])
    for lat, lon, wet in ((37.80, -122.36, True), (37.76, -122.53, True), (37.7215, -122.4475, False), (37.906, -122.067, False)):
        assert water.contains(Point(frame.en(lat, lon))) == wet, (lat, lon, wet)


def main() -> None:
    frame = Frame(*ORIGIN)
    with zipfile.ZipFile(GTFS) as feed:
        stations, legs, _ = build_route_map.build(feed)
        info = build_route_map.read(feed, "feed_info.txt")[0]
        stations = {code: {"name": st["name"], **dict(zip("xy", map(round, frame.en(st["lat"], st["lon"]))))} for code, st in stations.items()}
        tracks = leg_shapes(feed, frame, stations, legs)
    missing = [(a, b) for a, b, _ in legs if (a, b) not in tracks]
    assert not missing, f"no GTFS shape runs between {missing}"
    oriented = orient_legs([(a, b, lines, tracks[(a, b)]) for a, b, lines in legs])
    water = water_polygons(fetch_coastline(), frame)
    ring = lambda r: [[round(x), round(y)] for x, y in r.coords]  # noqa: E731
    out = {
        "origin": {"lat": ORIGIN[0], "lon": ORIGIN[1], "note": "x metres east, y metres north, as the sim's centerlines"},
        "stations": stations,
        "legs": [{"a": a, "b": b, "lines": lines, "points": pts} for a, b, lines, pts in oriented],
        "water": [[ring(p.exterior), *map(ring, p.interiors)] for p in water.geoms],
        "extent": dict(zip(("x0", "y0", "x1", "y1"), map(round, (*frame.en(BBOX[0], BBOX[1]), *frame.en(BBOX[2], BBOX[3]))))),
        "credit": "Map data © OpenStreetMap contributors (ODbL). Lines and stations: BART GTFS.",
        "sources": {"gtfs_feed_version": info["feed_version"], "coastline": "OpenStreetMap natural=coastline via the Overpass API"},
    }
    check(out)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, separators=(",", ":")))
    points = sum(len(r) for p in out["water"] for r in p)
    print(f"wrote {OUT.relative_to(ROOT)}: {OUT.stat().st_size // 1024} KB, {len(out['legs'])} legs, {len(out['water'])} water polygons, {points} shore points")


if __name__ == "__main__":
    main()
