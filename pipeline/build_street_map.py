# /// script
# requires-python = ">=3.11"
# dependencies = ["shapely>=2", "certifi"]
# ///
"""The streets, parks, lakes, airports and place names under the BART lines on the full-screen map
(sim/src/ui/networkMap.js, drawn by sim/src/ui/streetMap.js), from OpenStreetMap.

Run with the lidar venv, which has shapely, after build_geo_map.py:
  tools/lidar/.venv/bin/python pipeline/build_street_map.py --fetch   the downloads only
  tools/lidar/.venv/bin/python pipeline/build_street_map.py           fetch what is missing, then build
Reads:
  assets/map/bart_map.json   the stations, the lines and the shore (build_geo_map.py)
  data/osm/street_map/       OpenStreetMap extracts from the Overpass API: one small query at a time,
                             PAUSE_S apart, each cached with its query in .meta.json
Writes two files in assets/map/, in the sim's map frame (metres east and north of ORIGIN):
  streets.json        the whole map: freeways, main streets, large parks, lakes, airports, towns
  streets_near.json   within NEAR_RED_M of the Red Line: every street, small parks, neighbourhoods.
                      The sim loads it only once the map is zoomed in.
Both have the same shape:
  tileM    the size of a tile. Streets are cut into square tiles so the sim draws only those in view
  names    the street names, each once; a street gives its name's index (0 is no name)
  tiles    { "column,row": { kind: [[name, x, y, dx, dy, dx, dy, ...], ...] } }, kind one of ROAD_KINDS;
           after the first point each is the step from the one before it, in whole metres
  areas    { park | lake | airport: [[ring, holes...], ...] }, each ring [x, y, dx, dy, ...]
  runways  [[width, x, y, dx, dy, ...], ...]
  places   [{ name, kind, x, y, r }], most important first: kind is water, city, town, suburb, neighbourhood,
           park, lake or airport; r, for an area, is how far its edge is from the name, in metres
Ends with an assert-based self-check before writing.
"""
import argparse
import json
import math
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

from shapely import LineString, MultiPoint, Point, Polygon, box, prepare, unary_union
from shapely.ops import linemerge, polygonize, polylabel

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_geo_map import BBOX, ORIGIN, Frame, overpass  # noqa: E402  (one frame and one fetcher for the whole map)

ROOT = Path(__file__).resolve().parents[1]
BART_MAP = ROOT / "assets" / "map" / "bart_map.json"
OSM = ROOT / "data" / "osm" / "street_map"
OUT_WIDE = ROOT / "assets" / "map" / "streets.json"
OUT_NEAR = ROOT / "assets" / "map" / "streets_near.json"
PAUSE_S = 8  # between queries, to be light on a shared public server

NEAR_RED_M = 6_000  # every street within this of the Red Line: San Francisco to the ocean, and the Oakland and Berkeley hills
# South, west, north, east: round every BART station, for everything but the freeways, which run
# to the edge of the map (BBOX).
BART_BOX = (37.25, -122.65, 38.10, -121.65)
CELL_DEG = 0.16  # the fine streets are fetched in cells of this size along the Red Line

# The map's kinds of road, and the OpenStreetMap highway values in each.
ROAD_KINDS = {
    "freeway": ("motorway", "trunk"),
    "primary": ("primary",),
    "secondary": ("secondary",),
    "tertiary": ("tertiary",),
    "street": ("unclassified", "residential", "living_street"),
    "ramp": ("motorway_link", "trunk_link", "primary_link"),
}
WIDE_KINDS = ("freeway", "primary", "secondary")  # in streets.json; the rest in streets_near.json
WIDE_TILE_M, NEAR_TILE_M = 12_000, 3_000
STATION_REACH_M = 6_000  # freeways this near a station keep their fine shape, secondary streets are kept at all
# How far a simplified line may stray. The map's closest zoom is 1.6 pixels a metre, where a main
# street is drawn 20 pixels or more wide.
FAR_TOLERANCE_M, WIDE_TOLERANCE_M, NEAR_TOLERANCE_M = 25.0, 4.0, 2.5
MIN_ROAD_M = 30.0  # unnamed pieces shorter than this are left out
# The smallest areas drawn, square metres: on the whole map, and near the Red Line.
MIN_AREA = {"park": (500_000, 6_000), "lake": (80_000, 4_000)}
AREA_TOLERANCE_M = (20.0, 4.0)
# OpenStreetMap has these waters as areas whose middles are no place for a name, so the names are
# put by hand where there is open water on the map.
WATER_NAMES = (("Pacific Ocean", 37.62, -122.78), ("San Francisco Bay", 37.60, -122.25), ("San Pablo Bay", 38.065, -122.40),
               ("Suisun Bay", 38.085, -122.02), ("Golden Gate", 37.815, -122.515))
AIRPORTS = {"SFO", "OAK", "SJC"}  # the airports with airline flights
SHORT_WORDS = {"Street": "St", "Avenue": "Ave", "Boulevard": "Blvd", "Road": "Rd", "Drive": "Dr", "Parkway": "Pkwy", "Lane": "Ln",
               "Court": "Ct", "Place": "Pl", "Terrace": "Ter", "Highway": "Hwy", "Expressway": "Expy", "Circle": "Cir", "Junior": "Jr",
               "North": "N", "South": "S", "East": "E", "West": "W"}


def cells(area, size: tuple[float, float], bounds: tuple) -> list[tuple]:
    """(south, west, north, east) boxes of size (lat, lon) degrees over bounds; only those meeting area, if given."""
    s0, w0, n0, e0 = bounds
    rows, cols = round((n0 - s0) / size[0] + 0.499), round((e0 - w0) / size[1] + 0.499)
    out = []
    for r in range(rows):
        for c in range(cols):
            s, w = round(s0 + r * size[0], 4), round(w0 + c * size[1], 4)
            n, e = round(min(n0, s + size[0]), 4), round(min(e0, w + size[1]), 4)
            if area is None or area.intersects(box(w, s, e, n)):
                out.append((s, w, n, e))
    return out


def near_red(bart: dict):
    """The area within NEAR_RED_M of the Red Line, in metres."""
    return unary_union([LineString(leg["points"]) for leg in bart["legs"] if "red" in leg["lines"]]).buffer(NEAR_RED_M)


def queries(bart: dict, frame: Frame) -> list[tuple[str, str]]:
    """(file name, Overpass query) for everything the map shows."""
    def ask(selector: str, where: tuple, out: str = "geom") -> str:
        return f"[out:json][timeout:120];{selector.replace('BOX', ','.join(map(str, where)))}out tags {out};"

    half = lambda b: ((b[2] - b[0]) / 2, (b[3] - b[1]) / 2)  # noqa: E731
    area = near_red(bart)
    red_deg = type(area)([(x / frame.m_per_deg_e + ORIGIN[1], y / frame.m_per_deg_n + ORIGIN[0]) for x, y in area.exterior.coords])
    asked = []
    for k, cell in enumerate(cells(None, half(BBOX), BBOX)):
        asked.append((f"freeways_{k}", ask('way["highway"~"^(motorway|trunk)$"](BOX);', cell)))
    for k, cell in enumerate(cells(None, half(BART_BOX), BART_BOX)):
        asked.append((f"main_streets_{k}", ask('way["highway"~"^(primary|secondary)$"](BOX);', cell)))
        asked.append((f"green_blue_{k}", ask('(wr["leisure"~"^(park|nature_reserve)$"](BOX);wr["natural"="water"]["name"](BOX););', cell)))
    asked.append(("places", ask('(wr["aeroway"="aerodrome"]["iata"](BOX);way["aeroway"="runway"](BOX);'
                                'node["place"~"^(city|town|suburb|neighbourhood)$"]["name"](BOX););', BART_BOX)))
    for s, w, n, e in cells(red_deg, (CELL_DEG, CELL_DEG), BART_BOX):
        kinds = "tertiary|unclassified|residential|living_street|motorway_link|trunk_link|primary_link"
        asked.append((f"streets_{s:.2f}_{-w:.2f}", ask(f'way["highway"~"^({kinds})$"](BOX);', (s, w, n, e))))
    return asked


def fetch(bart: dict, frame: Frame) -> dict[str, list]:
    """Every extract's elements by file name, from the cache or the Overpass API."""
    got = {}
    for name, query in queries(bart, frame):
        started = time.monotonic()
        got[name] = overpass(query, OSM / f"{name}.json")["elements"]
        if time.monotonic() - started > 1:  # it was downloaded
            time.sleep(PAUSE_S)
    return got


def short_street(name: str) -> str:
    """A street's name as maps print it: "Martin Luther King Jr Way", "San Pablo Ave", "E 14th St"."""
    words = name.split()
    last = len(words) - 1
    # The kind of street is the last word, or the one before a direction ("Avenue South"). A compass
    # word is shortened at either end, never when it is the name itself ("South Street", "Avenue E").
    ends = {last, last - 1} if words[last] in ("North", "South", "East", "West") else {last}
    ends |= {i for i, word in enumerate(words) if word == "Junior"}
    ends = {i for i in ends if i > 0}
    if last > 1 and words[0] in ("North", "South", "East", "West"):
        ends.add(0)
    return " ".join(SHORT_WORDS.get(word, word) if i in ends else word for i, word in enumerate(words))


def road_name(tags: dict, kind: str) -> str:
    """What the map writes on a road: a freeway's route number ("80", "101"), or a street's name."""
    if kind == "freeway":
        number = re.match(r"(?:I|US|CA|SR) ?(\d+)", tags.get("ref", ""))  # not a county route ("CR G6")
        return number.group(1) if number else ""
    return short_street(tags["name"]) if tags.get("name") and kind != "ramp" else ""


def points_of(geometry: list, frame: Frame) -> list[tuple[float, float]]:
    return [frame.en(p["lat"], p["lon"]) for p in geometry if p]


def roads(elements: dict[str, list], frame: Frame) -> dict[str, dict[str, list]]:
    """{ kind: { name: [line, ...] } } of every road fetched, each way once, joined end to end."""
    kind_of = {value: kind for kind, values in ROAD_KINDS.items() for value in values}
    ways = {el["id"]: el for group in elements.values() for el in group if el["type"] == "way" and el.get("tags", {}).get("highway") in kind_of}
    sorted_out = defaultdict(lambda: defaultdict(list))
    for el in ways.values():
        kind = kind_of[el["tags"]["highway"]]
        points = points_of(el["geometry"], frame)
        if len(points) > 1 and el["tags"].get("area") != "yes":
            sorted_out[kind][road_name(el["tags"], kind)].append(LineString(points))
    return {kind: {name: parts(linemerge(lines) if len(lines) > 1 else lines[0]) for name, lines in named.items()} for kind, named in sorted_out.items()}


def parts(shape, wanted: str = "LineString") -> list:
    """The shapes of one type in a shape: itself, or the pieces of a collection."""
    if shape.geom_type == wanted:
        return [] if shape.is_empty else [shape]
    return [piece for g in getattr(shape, "geoms", []) for piece in parts(g, wanted)]


def steps(coords) -> list[int]:
    """[x, y, dx, dy, ...]: the first point, then each step to the next, in whole metres, without standing still."""
    out, at = [], None
    for x, y in ((round(x), round(y)) for x, y in coords):
        if at is None:
            out += [x, y]
        elif (x, y) != at:
            out += [x - at[0], y - at[1]]
        at = (x, y)
    return out


class Streets:
    """The tiles of one output file, filled a line at a time."""

    def __init__(self, tile_m: int) -> None:
        self.tile_m = tile_m
        self.names = {"": 0}
        self.tiles = defaultdict(lambda: defaultdict(list))

    def add(self, kind: str, name: str, line: LineString) -> None:
        """Cut a line at the tiles' edges and put each piece in its tile."""
        size = self.tile_m
        x0, y0, x1, y1 = line.bounds
        for col in range(math.floor(x0 / size), math.floor(x1 / size) + 1):
            for row in range(math.floor(y0 / size), math.floor(y1 / size) + 1):
                for piece in parts(line.intersection(box(col * size, row * size, (col + 1) * size, (row + 1) * size))):
                    moves = steps(piece.coords)
                    if len(moves) < 4 or (not name and piece.length < MIN_ROAD_M):
                        continue
                    self.tiles[f"{col},{row}"][kind].append([self.names.setdefault(name, len(self.names)), *moves])


def fill_streets(network: dict, stations: MultiPoint, near) -> tuple[Streets, Streets]:
    """The roads of both files, simplified."""
    wide, fine = Streets(WIDE_TILE_M), Streets(NEAR_TILE_M)
    reach = stations.buffer(STATION_REACH_M)
    prepare(reach)
    for kind in ROAD_KINDS:
        for name, lines in sorted(network.get(kind, {}).items()):
            for line in lines:
                if kind not in WIDE_KINDS:
                    for piece in parts(line.intersection(near)):
                        fine.add(kind, name, piece.simplify(NEAR_TOLERANCE_M))
                elif reach.intersects(line):
                    wide.add(kind, name, line.simplify(WIDE_TOLERANCE_M))
                elif kind != "secondary":
                    wide.add(kind, name, line.simplify(FAR_TOLERANCE_M))
    return wide, fine


def polygon_of(el: dict, frame: Frame):
    """The area an OpenStreetMap way or multipolygon relation covers, or None."""
    if el["type"] == "way":
        points = points_of(el.get("geometry", []), frame)
        return Polygon(points).buffer(0) if len(points) > 3 and points[0] == points[-1] else None
    rings = {"outer": [], "inner": []}
    for member in el.get("members", []):
        if member["type"] == "way" and member.get("geometry"):
            points = points_of(member["geometry"], frame)
            if len(points) > 1:
                rings["inner" if member.get("role") == "inner" else "outer"].append(LineString(points))
    outer, inner = (unary_union(list(polygonize(unary_union(lines)))) if lines else Polygon() for lines in rings.values())
    return outer.difference(inner) if not outer.is_empty else None


def named_areas(elements: dict[str, list], frame: Frame, wanted) -> list[tuple[str, object]]:
    """(name, polygon) of every way or relation whose tags `wanted` accepts."""
    found = {(el["type"], el["id"]): el for group in elements.values() for el in group if el["type"] != "node" and wanted(el.get("tags", {}))}
    shapes = ((el["tags"].get("name", ""), polygon_of(el, frame)) for el in found.values())
    return [(name, shape) for name, shape in shapes if shape is not None and not shape.is_empty]


def rings_of(shape, smallest: float) -> list:
    """A shape's polygons of at least `smallest` square metres as [ring, holes...] of steps."""
    out = []
    for poly in parts(shape, "Polygon"):
        if poly.area >= smallest:
            holes = [hole for hole in poly.interiors if Polygon(hole).area >= smallest / 4]
            out.append([steps(poly.exterior.coords), *(steps(hole.coords) for hole in holes)])
    return out


def area_labels(areas: list, kind: str, smallest: float) -> list[dict]:
    """A name in the middle of each area's widest part, largest area first."""
    out = []
    for name, shape in sorted(areas, key=lambda a: -a[1].area):
        if not name or shape.area < smallest or any(label["name"] == name for label in out):
            continue
        widest = max(parts(shape, "Polygon"), key=lambda p: p.area)
        at = polylabel(widest, tolerance=20.0)
        out.append({"name": name, "kind": kind, "x": round(at.x), "y": round(at.y), "r": round(widest.exterior.distance(at))})
    return out


def fill_areas(elements: dict, water, near, frame: Frame) -> tuple[dict, dict, list, list]:
    """The parks and lakes of both files, and their names."""
    tests = {
        "park": lambda tags: tags.get("leisure") in ("park", "nature_reserve"),
        "lake": lambda tags: tags.get("natural") == "water",
    }
    wide, fine, wide_labels, fine_labels = {}, {}, [], []
    for kind, wanted in tests.items():
        areas = [(name, shape.difference(water)) for name, shape in named_areas(elements, frame, wanted)]
        areas = [(name, shape) for name, shape in areas if not shape.is_empty]
        big, small = MIN_AREA[kind]
        wide[kind] = rings_of(unary_union([shape for _, shape in areas if shape.area >= big]).simplify(AREA_TOLERANCE_M[0]), big / 4)
        close = [(name, shape) for name, shape in areas if small <= shape.area and shape.intersects(near)]
        # A large park is drawn again here with a finer edge, but only the part of it near the line.
        fine[kind] = rings_of(unary_union([shape for _, shape in close]).intersection(near).simplify(AREA_TOLERANCE_M[1]), small)
        wide_labels += area_labels(areas, kind, big)
        fine_labels += area_labels([a for a in close if a[1].area < big], kind, small)
    return wide, fine, wide_labels, fine_labels


def airports(elements: dict, frame: Frame) -> tuple[list, list, list]:
    """(areas, runways, names) of the airports with airline flights."""
    fields = [(tags_name, shape) for tags_name, shape in (
        (el["tags"]["iata"], polygon_of(el, frame)) for el in elements["places"] if el["tags"].get("iata") in AIRPORTS) if shape is not None]
    ground = unary_union([shape for _, shape in fields])
    runways = []
    for el in elements["places"]:
        if el["tags"].get("aeroway") != "runway" or el["type"] != "way":
            continue
        line = LineString(points_of(el["geometry"], frame))
        closed = line.coords[0] == line.coords[-1]  # some runways are mapped as outlines, beside their centre line
        if not closed and ground.intersects(line):
            width = re.match(r"\d+", el["tags"].get("width", ""))
            runways.append([int(width.group()) if width else 45, *steps(line.simplify(5.0).coords)])
    labels = [{**label, "name": name} for name, shape in fields for label in area_labels([(name, shape)], "airport", 0)]
    return rings_of(ground.simplify(10.0), 10_000), runways, labels


def towns(elements: dict, near, frame: Frame) -> tuple[list, list]:
    """The place names of both files, the most people first: towns on the whole map, the rest near the Red Line."""
    found = []
    for el in (el for el in elements["places"] if el["type"] == "node"):
        x, y = frame.en(el["lat"], el["lon"])
        people = int(re.sub(r"\D", "", el["tags"].get("population", "")) or 0)
        found.append((people, {"name": el["tags"]["name"], "kind": el["tags"]["place"], "x": round(x), "y": round(y), "r": 0}))
    order = ("city", "town", "suburb", "neighbourhood")
    found.sort(key=lambda f: (order.index(f[1]["kind"]), -f[0], f[1]["name"]))
    places = [place for _, place in found]
    return ([p for p in places if p["kind"] in order[:2]], [p for p in places if p["kind"] in order[2:] and near.contains(Point(p["x"], p["y"]))])


def build(bart: dict, elements: dict, frame: Frame) -> tuple[dict, dict]:
    """The contents of streets.json and streets_near.json."""
    near = near_red(bart)
    prepare(near)
    stations = MultiPoint([(st["x"], st["y"]) for st in bart["stations"].values()])
    water = unary_union([Polygon(p[0], p[1:]) for p in bart["water"]]).buffer(0)
    wide, fine = fill_streets(roads(elements, frame), stations, near)
    wide_areas, fine_areas, wide_parks, fine_parks = fill_areas(elements, water, near, frame)
    wide_areas["airport"], runways, airport_names = airports(elements, frame)
    wide_towns, fine_towns = towns(elements, near, frame)

    seas = [{"name": name, "kind": "water", "x": round(x), "y": round(y), "r": 0} for name, lat, lon in WATER_NAMES for x, y in (frame.en(lat, lon),)]

    def packed(streets: Streets, areas: dict, places: list, strips: list) -> dict:
        return {"tileM": streets.tile_m, "names": list(streets.names), "tiles": streets.tiles, "areas": areas, "runways": strips, "places": places}

    return packed(wide, wide_areas, seas + wide_towns + airport_names + wide_parks, runways), packed(fine, fine_areas, fine_towns + fine_parks, [])


def check(wide: dict, fine: dict, frame: Frame) -> None:
    assert [short_street(n) for n in ("Mission Street", "East 14th Street", "South Street", "Shattuck Avenue", "Avenue E", "South Van Ness Avenue", "Martin Luther King Junior Way")] == [
        "Mission St", "E 14th St", "South St", "Shattuck Ave", "Avenue E", "S Van Ness Ave", "Martin Luther King Jr Way"]
    assert steps([(0.2, 0), (3, 4), (3.1, 4.2), (1, 1)]) == [0, 0, 3, 4, -2, -3]

    def nearest(data: dict, kind: str, name: str, lat: float, lon: float) -> float:
        """How far the nearest piece of a named road is from a place."""
        index, at = data["names"].index(name), Point(frame.en(lat, lon))
        best = math.inf
        for tile in data["tiles"].values():
            for moves in (line[1:] for line in tile.get(kind, []) if line[0] == index):
                xs = [sum(moves[0:k + 1:2]) for k in range(0, len(moves), 2)]
                ys = [sum(moves[1:k + 1:2]) for k in range(1, len(moves), 2)]
                best = min(best, LineString(zip(xs, ys)).distance(at))
        return best

    # The Bay Bridge at Yerba Buena Island, and Market Street at Powell Street station.
    assert nearest(wide, "freeway", "80", 37.8107, -122.3640) < 400
    market = min(nearest(data, kind, "Market St", 37.7844, -122.4080) for data in (wide, fine) for kind in ROAD_KINDS if "Market St" in data["names"])
    assert market < 60, market
    towns_named = {p["name"] for p in wide["places"]}
    assert {"San Francisco", "Oakland", "Berkeley", "SFO", "OAK"} <= towns_named
    assert any(p["name"] == "Golden Gate Park" for p in wide["places"] + fine["places"])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch", action="store_true", help="only download")
    parser.add_argument("--out", type=Path, default=OUT_WIDE.parent, help="the folder to write to")
    options = parser.parse_args()
    frame = Frame(*ORIGIN)
    bart = json.loads(BART_MAP.read_text())
    elements = fetch(bart, frame)
    print(f"{len(elements)} extracts, {sum(map(len, elements.values()))} elements")
    if options.fetch:
        return
    wide, fine = build(bart, elements, frame)
    check(wide, fine, frame)
    for path, data in ((OUT_WIDE, wide), (OUT_NEAR, fine)):
        out = options.out / path.name
        out.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False))
        lines = defaultdict(int)
        for tile in data["tiles"].values():
            for kind, found in tile.items():
                lines[kind] += len(found)
        print(f"wrote {out}: {out.stat().st_size // 1024} KB, {len(data['tiles'])} tiles, {dict(lines)}, {len(data['places'])} places")


if __name__ == "__main__":
    main()
