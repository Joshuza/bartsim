# /// script
# requires-python = ">=3.11"
# ///
"""Which BART lines run between each pair of neighbouring stations, and where each station
is, from BART's GTFS feed, for the HUD's route map (sim/src/ui/lineDiagram.js).

Run:  python3 pipeline/build_route_map.py
Reads data/gtfs/google_transit.zip (build_centerline.py fetches and caches it). Writes
sim/src/ui/bartNetwork.js, a small module the route map imports:
  STATIONS  keyed by BART's station code, the part of a platform's GTFS stop_id before the
            dash (Balboa Park's platform M80-2 is M80, the gtfs_stop_id in each centerline):
            name, latitude and longitude of the station (its GTFS parent station)
  LEGS      [code, code, lines]: two stations some train runs between without stopping, and
            the lines whose trains do, in either direction, on any day in the feed
  LINES     each line's stations in order, as its northbound ("-N") trains call at them most
            often (the Red line: Millbrae, SFO, San Bruno, ... Richmond)

Lines are named by colour as BART's route_short_name does (Red-N and Red-S are both 'red').
Bus bridges (route_type 3) are left out. Ends with an assert-based self-check before writing.
"""
import csv
import io
import json
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GTFS = ROOT / "data" / "gtfs" / "google_transit.zip"
OUT = ROOT / "sim" / "src" / "ui" / "bartNetwork.js"
RAIL = "1"  # GTFS route_type of BART's trains; buses (3) are the bus bridges


def read(feed: zipfile.ZipFile, name: str) -> list[dict]:
    return list(csv.DictReader(io.TextIOWrapper(feed.open(name), "utf-8-sig")))


def build(feed: zipfile.ZipFile) -> tuple[dict, list, dict]:
    """(STATIONS, LEGS, LINES), as the header describes them."""
    stops = {stop["stop_id"]: stop for stop in read(feed, "stops.txt")}
    parent = {sid: stop["parent_station"] or sid for sid, stop in stops.items()}
    # A station's code: its platforms' ids share it before the dash (M80-1, M80-2; the Oakland
    # Airport's one platform is just H40). The ids with an underscore are entrances.
    code_of = {parent[sid]: sid.split("-")[0] for sid, stop in stops.items() if stop["parent_station"] and "_" not in sid}
    routes = read(feed, "routes.txt")
    line_of = {route["route_id"]: route["route_short_name"].split("-")[0].lower() for route in routes if route["route_type"] == RAIL}
    northbound = {route["route_id"] for route in routes if route["route_short_name"].endswith("-N")}
    trip_route = {trip["trip_id"]: trip["route_id"] for trip in read(feed, "trips.txt")}
    trip_line = {trip_id: line_of.get(route_id) for trip_id, route_id in trip_route.items()}

    calls = defaultdict(list)
    for call in read(feed, "stop_times.txt"):
        if trip_line.get(call["trip_id"]):
            calls[call["trip_id"]].append((int(call["stop_sequence"]), code_of[parent[call["stop_id"]]]))
    legs = defaultdict(set)
    patterns = defaultdict(Counter)  # line -> how many northbound trips call at each sequence of stations
    for trip_id, trip_calls in calls.items():
        codes = [code for _, code in sorted(trip_calls)]
        if trip_route[trip_id] in northbound:  # once per station: a train that reverses at SFO calls there twice
            patterns[trip_line[trip_id]][tuple(code for k, code in enumerate(codes) if code not in codes[:k])] += 1
        for a, b in zip(codes, codes[1:]):
            if a == b:
                continue  # a train that reverses at SFO calls there twice
            legs[tuple(sorted((a, b)))].add(trip_line[trip_id])

    stations = {}
    for pid, code in sorted(code_of.items(), key=lambda item: item[1]):
        stop = stops[pid]
        stations[code] = {"name": stop["stop_name"], "lat": round(float(stop["stop_lat"]), 6), "lon": round(float(stop["stop_lon"]), 6)}
    lines = {line: list(counts.most_common(1)[0][0]) for line, counts in sorted(patterns.items())}
    return stations, [[a, b, sorted(lines)] for (a, b), lines in sorted(legs.items())], lines


def check(stations: dict, legs: list, line_stops: dict) -> None:
    lines = {tuple(sorted((a, b))): set(ls) for a, b, ls in legs}
    between = lambda a, b: lines.get(tuple(sorted((a, b))), set())
    assert stations["M80"]["name"] == "Balboa Park"
    assert between("M90", "M80") == {"red", "yellow", "green", "blue"}  # Daly City to Balboa Park
    assert between("W10", "M90") == {"red", "yellow"}  # Colma to Daly City: Green and Blue end at Daly City
    assert between("M10", "K10") == {"red", "yellow"}  # West Oakland to 12th Street: Green and Blue go to Lake Merritt
    assert between("K10", "K20") == {"red", "yellow", "orange"}  # Orange joins at 12th Street
    assert between("K30", "R10") == {"red", "orange"}  # MacArthur to Ashby: Yellow turns off to Rockridge
    assert all(code in stations for a, b, _ in legs for code in (a, b))
    assert line_stops["red"][:3] == ["W40", "Y10", "W30"] and line_stops["red"][-1] == "R60"  # Millbrae, SFO, San Bruno ... Richmond
    assert line_stops["yellow"][0] == "Y10" and line_stops["yellow"][-1] == "E30"  # SFO to Antioch
    assert all(between(a, b) for stops in line_stops.values() for a, b in zip(stops, stops[1:]))


def main() -> None:
    with zipfile.ZipFile(GTFS) as feed:
        stations, legs, lines = build(feed)
        info = read(feed, "feed_info.txt")[0]
    check(stations, legs, lines)
    station_rows = ",\n".join(f"  {code}: {json.dumps(station)}" for code, station in stations.items())
    leg_rows = ",\n".join(f"  {json.dumps(leg)}" for leg in legs)
    line_rows = ",\n".join(f"  {line}: {json.dumps(stops)}" for line, stops in lines.items())
    OUT.write_text(
        "// BART's stations and which lines run between neighbouring stations, for the route map\n"
        "// (ui/lineDiagram.js). Built by pipeline/build_route_map.py from BART's GTFS feed\n"
        f"// (version {info['feed_version']}, {info['feed_start_date']} to {info['feed_end_date']}). Do not edit by hand.\n\n"
        f"export const STATIONS = {{\n{station_rows},\n}};\n\n"
        f"export const LEGS = [\n{leg_rows},\n];\n\n"
        f"export const LINES = {{\n{line_rows},\n}};\n"
    )
    print(f"wrote {OUT.relative_to(ROOT)}: {len(stations)} stations, {len(legs)} legs, {len(lines)} lines")


if __name__ == "__main__":
    main()
