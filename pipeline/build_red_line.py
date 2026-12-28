# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""Build the centerline of the whole Red Line, northbound: SFO Airport to Richmond on the
Richmond-bound track, from BART GTFS, OpenStreetMap and USGS 3DEP.

The middle of the line, Balboa Park to West Oakland, is already built and every model there is
placed by its arclength. So this script keeps that route's points and stations exactly
(assets/sf/centerline_west_oakland.json, from pipeline/build_centerline.py --route west-oakland)
and adds track at both ends:
  south  SFO to Balboa Park, at negative arclength (s = 0 stays 300 m before Balboa Park)
  north  West Oakland to Richmond, past the end of the West Oakland route
Both come from OpenStreetMap's Red Line route relation, smoothed exactly as build_centerline.py
smooths the San Francisco track. Where the new track meets the old, the small difference
between the two smoothings is eased out over 400 m so the line has no step.

Heights: on open and cut track the USGS 3DEP ground, on aerial track the ground plus the height
of BART's aerial structure, in the subway the street minus a platform depth at each station with
straight grades between, kept under the surface. Every station's elevation_source says which.

Output: assets/sf/centerline_red.json, in the same format and frame as the other routes.

Run:  uv run pipeline/build_red_line.py          (uses the cached downloads in data/)
      uv run pipeline/build_red_line.py --check  (builds and checks, writes nothing)
The OpenStreetMap boxes it reads are fetched by build_centerline.py's fetch() on first run.
The script ends with assert-based checks and only then writes the JSON.
"""
import csv
import io
import json
import sys
import urllib.parse
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

import build_centerline as bc
import transbay_profile as tube

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "assets" / "sf" / "centerline_west_oakland.json"
OUT = ROOT / "assets" / "sf" / "centerline_red.json"

GTFS_ROUTE = "8"  # Red-N, "Millbrae/SF Int'l Airport SFO to Richmond" (routes.txt, feed 72)
OSM_RELATION = 2851613  # "BART Red Line: Millbrae => SFO Airport => Richmond"
# SFO's platform ways in OpenStreetMap stop short of the edges it also draws (ways 302924216, 370279647, 1071451843 and 1071451847),
# which run on to s -15425: a 10-car train standing 10 m off the buffers needs them that long.
SFO_PLATFORM_M = 222.71
# Northbound Red trains start at Millbrae, run up the spur into SFO, reverse there and run
# north (GTFS feed 72: MLBR, SFIA, SFIA, SBRN, ...). The drivable route starts at SFO, after the
# reversal; Millbrae to SFO is a separate short move (docs/red-line.md).
SOUTH = ["SFIA", "SBRN", "SSAN", "COLM", "DALY"]
NORTH = ["12TH", "19TH", "MCAR", "ASHB", "DBRK", "NBRK", "PLZA", "DELN", "RICH"]
# OpenStreetMap boxes (south, west, north, east). sf_bart and east_bart are build_centerline.py's.
BOXES = {
    "sf_bart": bc.BBOX,
    "east_bart": bc.BBOX_EAST,
    "peninsula_bart": "37.585,-122.475,37.730,-122.375",  # Daly City to Millbrae and SFO
    "north_east_bart": "37.790,-122.370,37.950,-122.250",  # Oakland to Richmond and its yard
}
# Platforms on the Peninsula and in the East Bay are not all tagged subway=yes, so fetch every
# platform way in the boxes; ones away from this track are dropped in find_platforms.
PLATFORM_QUERY = 'way["railway"="platform"];\n  way["public_transport"="platform"]["train"="yes"];'

BLEND_M = 400.0  # length over which the new track eases onto the old at each joint
FT = 0.3048
# Aerial structure: top of rail above the ground. BART's aerial transition structure is 22 ft
# (BART Seismic Retrofit EA 2005, via transbay_profile.py). ASSUMED for every aerial stretch
# until each one is measured (docs/red-line.md); lidar can replace it later.
AERIAL_M = tube.AERIAL_RAIL_ABOVE_GROUND_M
# Subway stations without an OSM level tag: two levels down (mezzanine, then platform), at
# build_centerline's 5.5 m per level. ESTIMATE.
DEFAULT_LEVELS = 2
# SFO's BART platforms are not in the fetched boxes: the only platform way there, way 700618560
# (monorail=yes, layer 5), is the AirTrain's platform over the BART hall, 70 m north of BART's.
# BART's islands are mapped as platform_edge ways 302924216, 370279647, 1071451843 and 1071451847,
# which run from the bumpers at the stub's end (track way 370279824's end, where the chain
# starts) for 227 m (OSM, fetched 2026-12-06 into data/osm/stations/sfo.json); the 2025 Cab Cam
# (video yYVpPqd66FA, 24 s) shows the bumper right at the platform's end. So the platform runs
# from just past the bumper for BART's standard 700 ft (10 cars of 70 ft, BART System Facts).
STANDARD_PLATFORM_M = 700 * FT
PLATFORM_FROM_BUMPER_M = {"SFIA": 2.0}  # ASSUMED: the train's nose stops this short of the bumper at the far end
NOT_BART_PLATFORM = ("monorail",)  # tags marking another system's platform inside a BART box
# BART's 2025 Cab Cam ride "Red Line from Millbrae to Richmond" (video yYVpPqd66FA, video seconds
# 27 to 33) shows the Red train at SFO on the middle of three tracks, with a platform edge on
# each side, where OSM maps one platform only.
PLATFORM_SIDE_FROM_CAB_CAM = {"SFIA": "both"}
MAX_GRADE = 0.04  # BART's design maximum grade, 4 percent (see docs/red-line.md)


def load_osm() -> dict:
    """All four boxes merged; an element read from an earlier box is kept as it is."""
    query = bc.OVERPASS_QUERY.replace('way["railway"="platform"]["subway"="yes"];', PLATFORM_QUERY)
    osm = {"node": {}, "way": {}, "relation": {}, "fetched_by_box": {}}
    for name, bbox in BOXES.items():
        q = (bc.OVERPASS_QUERY if name in ("sf_bart", "east_bart") else query).replace(bc.BBOX, bbox)
        path = bc.fetch(bc.OVERPASS_URL, bc.DATA / "osm" / f"{name}.json", post=urllib.parse.urlencode({"data": q}).encode())
        raw = json.loads(path.read_text())
        assert "remark" not in raw, f"{path.name} is a partial Overpass result; delete it and rerun"
        osm["fetched_by_box"][name] = raw["osm3s"]["timestamp_osm_base"]
        for e in raw["elements"]:
            if e["id"] not in osm[e["type"]] or ("tags" in e and "tags" not in osm[e["type"]][e["id"]]):
                osm[e["type"]][e["id"]] = e
    return osm


def load_gtfs() -> dict:
    """Stops, the Red-N platform stop ids and the most common scheduled run times, from SFO on."""
    z = zipfile.ZipFile(bc.fetch(bc.GTFS_URL, bc.DATA / "gtfs" / "google_transit.zip"))
    rows = lambda name: csv.DictReader(io.TextIOWrapper(z.open(name), "utf-8-sig"))
    stops = {r["stop_id"]: r for r in rows("stops.txt")}
    trips = {r["trip_id"]: r for r in rows("trips.txt") if r["route_id"] == GTFS_ROUTE}
    times = defaultdict(list)
    for r in rows("stop_times.txt"):
        if r["trip_id"] in trips:
            times[r["trip_id"]].append(r)
    secs = lambda t: sum(int(x) * m for x, m in zip(t.split(":"), (3600, 60, 1)))
    runs, patterns, shapes = defaultdict(list), Counter(), Counter()
    for tid, st in times.items():
        st.sort(key=lambda r: int(r["stop_sequence"]))
        parents = [stops[r["stop_id"]]["parent_station"] for r in st]
        if "SFIA" not in parents or parents[-1] != "RICH":
            continue  # short trips that start in San Francisco
        st = st[len(parents) - 1 - parents[::-1].index("SFIA"):]  # from the departure out of SFO
        patterns[tuple(r["stop_id"] for r in st)] += 1
        shapes[trips[tid]["shape_id"]] += 1
        for a, b in zip(st, st[1:]):
            runs[stops[a["stop_id"]]["parent_station"]].append(secs(b["arrival_time"]) - secs(a["departure_time"]))
    ids = patterns.most_common(1)[0][0]
    shape_id = shapes.most_common(1)[0][0]
    shape = sorted((r for r in rows("shapes.txt") if r["shape_id"] == shape_id), key=lambda r: int(r["shape_pt_sequence"]))
    return {"shape_id": shape_id, "shape_ll": np.array([[float(r["shape_pt_lat"]), float(r["shape_pt_lon"])] for r in shape]),"stops": stops, "stop_ids": {stops[i]["parent_station"]: i for i in ids},
            "order": [stops[i]["parent_station"] for i in ids],
            "run_s": {k: Counter(v).most_common(1)[0][0] for k, v in runs.items()}}


def ordered_chain(osm: dict) -> list[int]:
    """The relation's track ways in member order from the SFO reversal on, as one node list.
    Route relations list ways in travel order; the way at SFO's platform appears twice
    (in and back out), so the chain starts at its second appearance."""
    refs = [m["ref"] for m in osm["relation"][OSM_RELATION]["members"] if m["type"] == "way" and m["role"] == ""]
    turn = next(i for i in range(1, len(refs)) if refs[i] == refs[i - 1])
    nodes = []
    for ref in refs[turn:]:
        w = osm["way"].get(ref)
        assert w, f"OSM way {ref} of the Red Line is not in the fetched boxes"
        seq = w["nodes"]
        if not nodes and seq[-1] not in osm["way"][refs[turn + 1]]["nodes"]:
            seq = seq[::-1]  # the first way runs out of the stub, toward the next way
        if nodes and seq[-1] == nodes[-1]:
            seq = seq[::-1]
        assert not nodes or seq[0] == nodes[-1], f"OSM way {ref} does not join the chain"
        nodes += seq[1:] if nodes else seq
    return nodes


def extend_end(osm: dict, nodes: list[int], frame: bc.Frame, need_m: float) -> list[int]:
    """Follow the straightest connected BART track past the relation's end (Richmond's tail
    tracks toward the yard) until need_m metres are added."""
    by_end = defaultdict(list)
    for w in osm["way"].values():
        if w.get("tags", {}).get("railway") == "subway":
            by_end[w["nodes"][0]].append(w["nodes"])
            by_end[w["nodes"][-1]].append(w["nodes"][::-1])
    en = lambda n: bc.node_en(frame, osm, n)
    added = 0.0
    while added < need_m:
        heading = en(nodes[-1]) - en(nodes[-2])
        options = [seq for seq in by_end[nodes[-1]] if seq[1] != nodes[-2]]
        if not options:
            break
        cos = lambda seq: float(np.dot(heading, en(seq[1]) - en(seq[0])) / np.linalg.norm(heading) / np.linalg.norm(en(seq[1]) - en(seq[0])))
        best = max(options, key=cos)
        assert cos(best) > 0.95, "the only track past the end turns sharply"
        added += float(bc.arclength(np.array([en(n) for n in best]))[-1])
        nodes += best[1:]
    return nodes


def find_platforms(osm: dict, frame: bc.Frame, line: np.ndarray, line_s: np.ndarray, near_s: dict) -> dict:
    """Per station: arclengths and sides of the platform ways beside this track within 200 m of the
    GTFS stop. Relation members are preferred; Richmond's platform is not a member."""
    members = {m["ref"] for m in osm["relation"][OSM_RELATION]["members"] if m["role"] == "platform"}
    found = defaultdict(lambda: {"s": [], "off": [], "ways": [], "member": []})
    for w in osm["way"].values():
        t = w.get("tags", {})
        if t.get("railway") != "platform" and t.get("public_transport") != "platform":
            continue
        if any(t.get(k) == "yes" for k in NOT_BART_PLATFORM):
            continue
        pr = [bc.project(line, line_s, bc.node_en(frame, osm, n)) for n in w["nodes"] if n in osm["node"]]
        if not pr:
            continue
        mid_s, mid_off = float(np.mean([p[0] for p in pr])), float(np.mean([p[1] for p in pr]))
        sid = min(near_s, key=lambda k: abs(near_s[k] - mid_s))
        if abs(near_s[sid] - mid_s) > 200 or abs(mid_off) > 12:
            continue
        f = found[sid]
        f["ways"].append(w["id"])
        f["member"].append(w["id"] in members)
        f["s"].append([p[0] for p in pr])
        f["off"].append(mid_off)
    out = {}
    for sid, f in found.items():
        keep = [i for i, m in enumerate(f["member"]) if m] or list(range(len(f["ways"])))
        s_all = [x for i in keep for x in f["s"][i]]
        sides = {"left" if f["off"][i] > 0 else "right" for i in keep}
        side = PLATFORM_SIDE_FROM_CAB_CAM.get(sid, sides.pop() if len(sides) == 1 else "both")
        out[sid] = {"lo": min(s_all), "hi": max(s_all), "side": side,
                    "ways": [f["ways"][i] for i in keep]}
    for sid, gap in PLATFORM_FROM_BUMPER_M.items():  # the chain starts (Red Line) or ends (Millbrae leg) at this stub's bumper
        if sid not in near_s:
            continue
        first, last = float(line_s[0]), float(line_s[-1])
        assert min(abs(near_s[sid] - first), abs(near_s[sid] - last)) < 300, f"{sid} is not at either end of the chain"
        lo = first + gap if abs(near_s[sid] - first) < abs(near_s[sid] - last) else last - gap - STANDARD_PLATFORM_M
        out[sid] = {"lo": lo, "hi": lo + STANDARD_PLATFORM_M, "side": PLATFORM_SIDE_FROM_CAB_CAM.get(sid, "both"),
                    "ways": [302924216, 370279647, 1071451843, 1071451847]}
    missing = set(near_s) - set(out)
    assert not missing, f"no OSM platform beside the track for {missing}"
    return out


def smoothstep(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def build() -> dict:
    base = json.loads(BASE.read_text())
    gtfs, osm = load_gtfs(), load_osm()
    assert gtfs["order"] == SOUTH + bc.ROUTES["west-oakland"]["stations"] + NORTH, gtfs["order"]
    frame = bc.Frame(base["origin"]["lat"], base["origin"]["lon"])

    # 1. The Red Line from SFO to Richmond and on toward the yard, smoothed as build_centerline does.
    nodes = ordered_chain(osm)
    nodes = extend_end(osm, nodes, frame, bc.LEAD_M + 100)
    raw = np.array([bc.node_en(frame, osm, n) for n in nodes])
    raw_s = bc.arclength(raw)
    assert np.diff(raw_s).min() > 0, "duplicate node in the chain"
    line = bc.gauss(bc.resample(raw, np.arange(0, raw_s[-1], bc.SPACING_M), raw_s), bc.SMOOTH_SIGMA_M / bc.SPACING_M)
    line_s = bc.arclength(line)

    # 2. Where the old route lies on it: s on the Red Line of the old route's first and last points.
    pts = np.array(base["points"])
    s_join0, off0 = bc.project(line, line_s, pts[0, 1:3])
    s_join1, off1 = bc.project(line, line_s, pts[-1, 1:3])
    overlap = [abs(bc.project(line, line_s, p)[1]) for p in pts[::50, 1:3]]
    bc.log(f"old route on the Red Line: s {s_join0:.0f} to {s_join1:.0f}, off by {off0:.2f} and {off1:.2f} m at the ends, "
           f"at most {max(overlap):.2f} m anywhere")
    assert max(overlap) < 3.0, "the old route is not on the Red Line's track"

    # 3. Stations on the new parts, then where to cut: 300 m before SFO (or the bumper), 300 m past Richmond.
    new_ids = SOUTH + NORTH
    near = {sid: bc.project(line, line_s, frame.en([float(gtfs["stops"][sid]["stop_lat"]), float(gtfs["stops"][sid]["stop_lon"])])[0])[0]
            for sid in new_ids}
    plat = find_platforms(osm, frame, line, line_s, near)
    start = max(plat["SFIA"]["lo"] - bc.LEAD_M, 0.0)  # SFO is a stub terminal: the chain starts at its bumper
    end = plat["RICH"]["hi"] + bc.LEAD_M
    assert end < line_s[-1] - 2 * bc.SMOOTH_SIGMA_M, "not enough track past Richmond"
    L0 = float(pts[-1, 0])
    n_south = int((s_join0 - start) // bc.SPACING_M)
    n_north = int((end - s_join1) // bc.SPACING_M)
    s_south = -bc.SPACING_M * np.arange(n_south, 0, -1)  # route arclength, negative before Balboa Park
    s_north = L0 + bc.SPACING_M * np.arange(1, n_north + 1)
    to_line = lambda s: np.where(s < 0, s_join0 + s, s_join1 + (s - L0))  # route s -> s on the smoothed Red Line
    from_line = lambda x: x - s_join0 if x <= s_join0 else L0 + x - s_join1  # for points outside the old route only

    # Ease the small mismatch between the two smoothings out over BLEND_M at each joint.
    en_s = bc.resample(line, to_line(s_south), line_s)
    en_n = bc.resample(line, to_line(s_north), line_s)
    en_s += (pts[0, 1:3] - bc.resample(line, np.array([s_join0]), line_s)[0]) * smoothstep(1 + s_south / BLEND_M)[:, None]
    en_n += (pts[-1, 1:3] - bc.resample(line, np.array([s_join1]), line_s)[0]) * smoothstep(1 - (s_north - L0) / BLEND_M)[:, None]

    # 4. Segment kinds and speed limits from each chain way's tags, mapped to route arclength.
    kinds, limits = [], []
    for w in {i: osm["way"][i] for i in dict.fromkeys(way_ids(osm, nodes))}.values():
        on = [bc.project(line, line_s, bc.node_en(frame, osm, n))[0] for n in (w["nodes"][0], w["nodes"][-1])]
        kinds.append((min(on), max(on), bc.way_kind(w.get("tags", {})), w["id"]))
        limits.append((min(on), max(on), bc.way_kmh(w.get("tags", {})), w["id"]))
    stations = []
    for sid in new_ids:
        p = plat[sid]
        lo, hi = from_line(p["lo"]), from_line(p["hi"])
        hi = lo + SFO_PLATFORM_M if sid == "SFIA" else hi
        stations.append({"id": sid, "name": gtfs["stops"][sid]["stop_name"], "gtfs_stop_id": gtfs["stop_ids"][sid],
                         "s_platform_start": lo, "s_platform_end": hi, "s_center": (lo + hi) / 2,
                         # SFO boards at the one island north of the middle track only, on the right going out
                         "platform_side": "right" if sid == "SFIA" else p["side"],
                         "osm_platform_ways": p["ways"]})
    return {"base": base, "gtfs": gtfs, "osm": osm, "frame": frame, "line": line, "line_s": line_s,
            "s_south": s_south, "s_north": s_north, "en_s": en_s, "en_n": en_n, "s_join0": s_join0, "s_join1": s_join1,
            "kinds": kinds, "limits": limits, "stations": stations, "overlap_m": max(overlap)}


def way_ids(osm: dict, nodes: list[int]) -> list[int]:
    """The ways the chain runs along, in order (each consecutive node pair belongs to one way)."""
    pair_way = {}
    for w in osm["way"].values():
        if w.get("tags", {}).get("railway") == "subway":
            for a, b in zip(w["nodes"], w["nodes"][1:]):
                pair_way[(a, b)] = pair_way[(b, a)] = w["id"]
    return [pair_way[(a, b)] for a, b in zip(nodes, nodes[1:])]


if __name__ == "__main__":
    import red_line_finish  # the profile, spans, checks and writing, split out to keep files short

    red_line_finish.main(build(), write="--check" not in sys.argv)
