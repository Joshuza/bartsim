# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""Build the centerline of a route: the East Bay-bound BART track from Balboa Park, from
BART GTFS, OpenStreetMap and USGS 3DEP. Under the bay, where no open data has rail heights,
the vertical profile is the Transbay Tube's published one (pipeline/transbay_profile.py: the
NTSB mileposts and Rogers and Peck's profile drawing, cited there), in extended_profile below.

Routes (--route, see ROUTES below):
  sf            Balboa Park to Embarcadero  -> assets/sf/centerline.json (the default)
  west-oakland  Balboa Park through the Transbay Tube to West Oakland
                -> assets/sf/centerline_west_oakland.json
A longer route extends a shorter one: its points and stations up to the shorter route's end
are exactly the shorter route's, and the new track and stations are appended. check_extends
asserts this against the shorter route's written file (so build that one first) before the
longer one is written. All routes share one local frame.

--track other builds the opposite track of the sf route instead (Embarcadero to Balboa Park,
the Daly City and SFO-bound track) -> assets/sf/centerline_other.json. The code for it is in
pipeline/other_track.py; centerline.json is built alongside but not written.

Run:  uv run pipeline/build_centerline.py [--route west-oakland | --track other]  (uses cached fetches in data/)
      uv run pipeline/build_centerline.py --refresh  (refetch GTFS, OSM and elevation)
      add --allow-flat to accept a flat vertical profile when the USGS service is down

The script ends with an assert-based self-check and only then writes the JSON.
"""
import csv
import hashlib
import io
import json
import math
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

import numpy as np

import transbay_profile as tube
from red_line_speeds import DEFAULT_KMH, DERIVED_MPH, MIN_SPAN_M, WYE_GAMEPLAY, merge_short, way_kmh, with_derived  # noqa: F401  other scripts read these as bc.X

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
UA = "rail-map-research/0.1 (personal non-commercial use)"
REFRESH = "--refresh" in sys.argv
ALLOW_FLAT = "--allow-flat" in sys.argv  # write a flat, clearly marked profile if 3DEP is unreachable

GTFS_URL = "https://www.bart.gov/dev/schedules/google_transit.zip"  # linked from bart.gov/schedules/developers/gtfs
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
DEM_URL = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/getSamples"
BBOX = "37.700,-122.470,37.812,-122.380"  # south, west, north, east: San Francisco
BBOX_EAST = "37.785,-122.400,37.830,-122.265"  # the Transbay Tube and West Oakland
OVERPASS_QUERY = f"""[out:json][timeout:120][bbox:{BBOX}];
(
  way["railway"="subway"];
  way["railway"="platform"]["subway"="yes"];
  node["network"="BART"];
)->.a;
.a out body;
way.a; >; out skel qt;
relation["route"="subway"]["network"="BART"]; out body;
"""

# Each route: GTFS parent station ids in travel order (platform 2 is the East Bay-bound
# side), the OSM boxes to fetch, the output, and the shorter route it extends.
SF_STATIONS = ["BALB", "GLEN", "24TH", "16TH", "CIVC", "POWL", "MONT", "EMBR"]
ROUTES = {
    "sf": {"stations": SF_STATIONS, "bboxes": {"sf_bart": BBOX}, "out": "centerline.json", "extends": None,
           "direction": "Balboa Park -> Embarcadero, East Bay-bound track"},
    "west-oakland": {"stations": SF_STATIONS + ["WOAK"], "bboxes": {"sf_bart": BBOX, "east_bart": BBOX_EAST},
                     "out": "centerline_west_oakland.json", "extends": "sf",
                     "direction": "Balboa Park -> West Oakland through the Transbay Tube, East Bay-bound track"},
}
ROUTE_NAME = sys.argv[sys.argv.index("--route") + 1] if "--route" in sys.argv[:-1] else "sf"
if ROUTE_NAME not in ROUTES:
    sys.exit(f"unknown route {ROUTE_NAME!r}; routes: {', '.join(ROUTES)}")
ROUTE = ROUTES[ROUTE_NAME]
# --track other: the opposite (Daly City and SFO-bound) track beside the sf route, see pipeline/other_track.py.
OTHER_TRACK = "--track" in sys.argv and sys.argv[sys.argv.index("--track") + 1] == "other"
assert not OTHER_TRACK or ROUTE_NAME == "sf", "--track other is built for the sf route only"
STATIONS = ROUTE["stations"]
OUT = ROOT / "assets" / "sf" / ROUTE["out"]
# The local frame's origin: the mean of the San Francisco chain's OSM nodes, rounded, as the
# first build computed it. Fixed, so every route and every asset shares one frame.
ORIGIN = (37.7369, -122.4352)
GTFS_ROUTE = "2"  # Yellow-N, Millbrae/SFO to Antioch
SPACING_M = 2.0
LEAD_M = 300.0  # track kept before the first platform and after the last
GAUGE_M = 1.676  # 5 ft 6 in, BART System Facts (bart.gov/about/history/facts)

# Known limit: Gaussian smoothing of the OSM polyline, which pulls a curve of radius R
# inward by about sigma^2 / 2R (2 m at R = 150 m) and rounds a lone corner of
# angle a to a radius of 2.5 sigma / a. Upgrade path: fit a real tangent, spiral
# and arc alignment once the film gives better positions.
# 25 m because the subway is mapped as a sketch (26 nodes over 5.6 km, with one
# 12.8 degree kink between 10 m segments south of 24th St), and nothing shorter
# than about two car lengths in that polyline can be real track geometry.
SMOOTH_SIGMA_M = 25.0
PROFILE_SIGMA_M = 60.0  # vertical curve smoothing
DEM_STEP_M = 20.0

# Platform depth below the street. Open data has no rail elevations in the subway
# and only Embarcadero has a published depth, so the rest is an estimate.
FT = 0.3048
EMBR_DEPTH_M = 54 * FT  # CBS San Francisco (KPIX), 2021-05-21: "must descend 54 feet underground". KTVU the same day says 60 feet.
LEVEL_DEPTH_M = EMBR_DEPTH_M / 3  # Embarcadero is three levels down, so about 5.5 m per level
PUBLISHED_DEPTH = {
    "EMBR": (EMBR_DEPTH_M, "published depth 54 ft (CBS San Francisco 2021-05-21; KTVU says 60 ft)"),
    # The level rule would put Glen Park above the I-280 roadway the line passes under, so use the one published number.
    "GLEN": (60 * FT, "Wikipedia 'Glen Park station' gives 60 ft as the full height of the station structure, "
                      "taken here as platform depth, so an upper bound"),
}
# Known limit: one minimum depth for every tunnel. Rail to surface is at least a 3.2 m car
# plus clearance, roof and fill. Eases in from each portal so short covered sections
# between measured open track are left alone. Replace with the film-derived profile.
MIN_SUBWAY_DEPTH_M = 7.0
PORTAL_RAMP = 0.03

# Balboa Park south. This route starts in the tunnel 69 m north of the portal, so nothing
# above s 0 is known here and the rail used to run level past the platform. The Red Line part
# south of the joint then climbed at its 4 percent cap and still came out 8 m under the cut.
# The 2018 USGS lidar ground returns along the cut (data/open_air/red_south/lidar_s-500.npz,
# median within 2.5 m of the track) put the track bed at 71.9 m at the portal, so the rail
# climbs from the platform's south end to meet it: level on the platform, a parabolic vertical
# curve, then a constant grade, which comes out near 3.5 percent, under BART's 4 percent maximum.
BALBOA_PORTAL_S = -69.0
BALBOA_PORTAL_BED_M = 71.9
BALBOA_CURVE_M = 120.0
MAX_GRADE = 0.04  # BART's design maximum (docs/red-line.md)
# Rail heights that stand in for the profile: through West Oakland, where the 3DEP lidar shows the deck and the track bed,
# and an arc of 80 m where the slope into the tube begins.
RAIL_HEIGHTS = DATA / "red_line" / "rail_heights.json"


def log(*a: object) -> None:
    print(*a, flush=True)


# ---------------------------------------------------------------- fetching

def read_url(req: urllib.request.Request, timeout: int) -> tuple[bytes, str]:
    """Body and final URL. Overpass and 3DEP answer 502, 504 or 429 now and then, so try four times."""
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read(), r.geturl()
        except OSError as err:
            if attempt == 3:
                raise
            log(f"  retrying after: {err}")
            time.sleep(15 * (attempt + 1))
    raise AssertionError("unreachable")


def fetch(url: str, path: Path, post: bytes | None = None, timeout: int = 180) -> Path:
    """Download url to path unless it is cached. Returns the path."""
    meta_path = path.with_suffix(path.suffix + ".meta.json")
    request_key = hashlib.sha256(url.encode() + (post or b"")).hexdigest()
    if path.exists() and meta_path.exists() and not REFRESH and json.loads(meta_path.read_text()).get("request") == request_key:
        return path  # same URL and query as the cached copy
    if path.exists() and __import__("os").environ.get("BARTSIM_KEEP_CACHE"):
        return path  # the line moved by centimetres, so the question reads differently but the map reply still covers it
    path.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, data=post, headers={"User-Agent": UA})
    log(f"fetching {url}")
    body, final_url = read_url(req, timeout)
    if url == OVERPASS_URL and b'"remark"' in body and "remark" in json.loads(body):
        # Overpass answers 200 with a remark when it ran out of time or memory, and keeps what it had: never cached.
        raise OSError(f"Overpass gave a partial answer, try again: {json.loads(body)['remark']}")
    path.write_bytes(body)
    meta = {"url": url, "resolved_url": final_url, "request": request_key,
            "fetched": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    meta_path.write_text(json.dumps(meta))
    return path


def fetch_meta(path: Path) -> dict:
    return json.loads(path.with_suffix(path.suffix + ".meta.json").read_text())


def load_gtfs(route_id: str = GTFS_ROUTE, stations: list[str] | None = None) -> dict:
    """Stops, platform stop ids, run times and shape of the route's trips through stations (travel order)."""
    stations = stations or STATIONS
    path = fetch(GTFS_URL, DATA / "gtfs" / "google_transit.zip")
    z = zipfile.ZipFile(path)
    rows = lambda name: csv.DictReader(io.TextIOWrapper(z.open(name), "utf-8-sig"))
    stops = {r["stop_id"]: r for r in rows("stops.txt")}
    trips = {r["trip_id"]: r for r in rows("trips.txt") if r["route_id"] == route_id}
    times = defaultdict(list)
    for r in rows("stop_times.txt"):
        if r["trip_id"] in trips:
            times[r["trip_id"]].append(r)
    secs = lambda t: sum(int(x) * m for x, m in zip(t.split(":"), (3600, 60, 1)))
    runs, shape_ids, stop_ids = defaultdict(list), Counter(), Counter()
    for tid, st in times.items():
        st.sort(key=lambda r: int(r["stop_sequence"]))
        sel = [r for r in st if stops[r["stop_id"]]["parent_station"] in stations]
        if [stops[r["stop_id"]]["parent_station"] for r in sel] != stations:
            continue
        shape_ids[trips[tid]["shape_id"]] += 1
        stop_ids[tuple(r["stop_id"] for r in sel)] += 1
        for a, b in zip(sel, sel[1:]):
            runs[stops[a["stop_id"]]["parent_station"]].append(secs(b["arrival_time"]) - secs(a["departure_time"]))
    assert shape_ids, f"no trip of GTFS route {route_id} serves all {len(stations)} stations"
    shape_id = shape_ids.most_common(1)[0][0]
    shape = sorted((r for r in rows("shapes.txt") if r["shape_id"] == shape_id), key=lambda r: int(r["shape_pt_sequence"]))
    feed = next(rows("feed_info.txt"))
    return {
        "stops": stops,
        "platform_stop_ids": stop_ids.most_common(1)[0][0],
        # BART publishes whole minutes, so these are the most common scheduled value.
        "run_s": {k: Counter(v).most_common(1)[0][0] for k, v in runs.items()},
        "shape_id": shape_id,
        "shape_ll": np.array([[float(r["shape_pt_lat"]), float(r["shape_pt_lon"])] for r in shape]),
        "feed_version": feed["feed_version"],
        "meta": fetch_meta(path),
    }


def load_osm() -> dict:
    """The route's OSM boxes, merged. An element already read from an earlier box is kept as
    it is, so a longer route sees exactly the San Francisco data the shorter route saw."""
    osm = {"node": {}, "way": {}, "relation": {}}
    for name, bbox in ROUTE["bboxes"].items():
        query = OVERPASS_QUERY.replace(BBOX, bbox)
        path = fetch(OVERPASS_URL, DATA / "osm" / f"{name}.json", post=urllib.parse.urlencode({"data": query}).encode())
        raw = json.loads(path.read_text())
        if "remark" in raw:  # Overpass reports a timeout or runtime error inside a 200 response
            path.unlink()
            raise RuntimeError(f"Overpass returned a partial result, rerun: {raw['remark']}")
        osm.setdefault("fetched", raw["osm3s"]["timestamp_osm_base"])
        osm.setdefault("fetched_by_box", {})[name] = raw["osm3s"]["timestamp_osm_base"]
        box ={"node": {}, "way": {}, "relation": {}}
        for e in raw["elements"]:
            # "out skel" repeats elements without tags, so keep the tagged copy.
            if e["id"] not in box[e["type"]] or "tags" in e:
                box[e["type"]][e["id"]] = e
        for kind, elements in box.items():
            osm[kind] = {**elements, **osm[kind]}
    return osm


def dem_elevations(lonlat: list[tuple[float, float]]) -> np.ndarray:
    """Ground elevation in metres (NAVD88) from the USGS 3DEP ImageServer. Cached per point."""
    path = DATA / "elevation" / "3dep_samples.json"
    cache = json.loads(path.read_text()) if path.exists() and not REFRESH else {}
    key = lambda p: f"{p[0]:.6f},{p[1]:.6f}"
    missing = [p for p in lonlat if key(p) not in cache]
    for i in range(0, len(missing), 100):
        chunk = [[round(p[0], 6), round(p[1], 6)] for p in missing[i:i + 100]]
        form = {
            "geometry": json.dumps({"points": chunk, "spatialReference": {"wkid": 4326}}),
            "geometryType": "esriGeometryMultipoint", "returnFirstValueOnly": "true", "f": "json",
        }
        log(f"fetching 3DEP elevations {i}..{i + len(chunk)} of {len(missing)}")
        req = urllib.request.Request(DEM_URL, data=urllib.parse.urlencode(form).encode(), headers={"User-Agent": UA})
        for smp in json.loads(read_url(req, 300)[0])["samples"]:
            cache[key(chunk[smp["locationId"]])] = float(smp["value"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cache))
    return np.array([cache[key(p)] for p in lonlat])


# ---------------------------------------------------------------- geometry

class Frame:
    """Local east-north-up tangent plane at an origin, WGS84 radii of curvature."""

    def __init__(self, lat0: float, lon0: float) -> None:
        a, f = 6378137.0, 1 / 298.257223563
        e2, s = f * (2 - f), math.sin(math.radians(lat0))
        self.lat0, self.lon0 = lat0, lon0
        self.m_per_deg_n = math.radians(a * (1 - e2) / (1 - e2 * s * s) ** 1.5)
        self.m_per_deg_e = math.radians(a / math.sqrt(1 - e2 * s * s) * math.cos(math.radians(lat0)))

    def en(self, latlon: object) -> np.ndarray:
        ll = np.asarray(latlon, float).reshape(-1, 2)
        return np.column_stack([(ll[:, 1] - self.lon0) * self.m_per_deg_e, (ll[:, 0] - self.lat0) * self.m_per_deg_n])

    def lonlat(self, en: np.ndarray) -> np.ndarray:
        return np.column_stack([en[:, 0] / self.m_per_deg_e + self.lon0, en[:, 1] / self.m_per_deg_n + self.lat0])


def arclength(xy: np.ndarray) -> np.ndarray:
    return np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(xy, axis=0).T))])


def resample(xy: np.ndarray, s_new: np.ndarray, s: np.ndarray | None = None) -> np.ndarray:
    s = arclength(xy) if s is None else s
    return np.column_stack([np.interp(s_new, s, xy[:, k]) for k in range(xy.shape[1])])


def gauss(values: np.ndarray, sigma_samples: float) -> np.ndarray:
    """Gaussian smoothing along axis 0. Ends are padded by reflection about the end value."""
    r = int(4 * sigma_samples)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma_samples) ** 2)
    k /= k.sum()
    v = np.asarray(values, float)
    v2 = v.reshape(len(v), -1)
    pad = np.vstack([2 * v2[0] - v2[r:0:-1], v2, 2 * v2[-1] - v2[-2:-r - 2:-1]])
    out = np.column_stack([np.convolve(pad[:, c], k, mode="valid") for c in range(v2.shape[1])])
    return out.reshape(v.shape)


def project(xy: np.ndarray, s: np.ndarray, q: np.ndarray) -> tuple[float, float]:
    """Nearest point on polyline xy to q: (arclength, signed offset), left of travel positive."""
    a, d = xy[:-1], np.diff(xy, axis=0)
    l2 = np.maximum((d * d).sum(1), 1e-12)  # GTFS shapes repeat points
    t = np.clip(((q - a) * d).sum(1) / l2, 0, 1)
    dist = np.hypot(*(q - (a + t[:, None] * d)).T)
    i = int(dist.argmin())
    cross = d[i, 0] * (q[1] - a[i, 1]) - d[i, 1] * (q[0] - a[i, 0])
    return float(s[i] + t[i] * math.sqrt(l2[i])), math.copysign(float(dist[i]), cross)


def min_radius(xy: np.ndarray, arm: int = 5) -> tuple[float, int]:
    """Smallest circumscribed-circle radius over point triples spaced arm samples apart."""
    a, b, c = xy[:-2 * arm], xy[arm:-arm], xy[2 * arm:]
    ab, bc, ca = (np.hypot(*(p - q).T) for p, q in ((a, b), (b, c), (c, a)))
    area2 = np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))
    radius = ab * bc * ca / np.maximum(2 * area2, 1e-9)
    i = int(radius.argmin())
    return float(radius[i]), i + arm


# ---------------------------------------------------------------- OSM chain

def chain_ways(osm: dict, rel: dict, seed_ll: tuple[float, float]) -> list[tuple[dict, bool]]:
    """Order and orient a route relation's track ways into one chain through the bbox.

    Route relations list only the through track, so crossovers, the pocket track and
    spurs (which are tagged service=*) never enter the chain. Returns [(way, reversed)].
    """
    ways = [osm["way"][m["ref"]] for m in rel["members"]
            if m["type"] == "way" and m["role"] != "platform" and m["ref"] in osm["way"]
            and osm["way"][m["ref"]].get("tags", {}).get("railway") == "subway"]
    if not ways:
        return []
    ll = lambda n: (osm["node"][n]["lat"], osm["node"][n]["lon"])
    near = lambda w: min((ll(n)[0] - seed_ll[0]) ** 2 + (ll(n)[1] - seed_ll[1]) ** 2 for n in w["nodes"])
    seed = min(ways, key=near)
    chain, unused = [(seed, False)], {w["id"]: w for w in ways if w is not seed}

    def end_node(item: tuple[dict, bool], tail: bool) -> int:
        w, rev = item
        return w["nodes"][-1 if tail != rev else 0]

    def extend(tail: bool) -> None:
        while True:
            node = end_node(chain[-1] if tail else chain[0], tail)
            hit = next((w for w in unused.values() if node in (w["nodes"][0], w["nodes"][-1])), None)
            if hit is None:
                # A gap: accept the closest loose end within 30 m, otherwise the chain ends here.
                here = np.array(ll(node))
                gap = lambda w: min(np.hypot(*((np.array(ll(w["nodes"][k])) - here) * [111000, 88000])) for k in (0, -1))
                hit = min(unused.values(), key=gap, default=None)
                if hit is None or gap(hit) > 30:
                    return
                log(f"  gap of {gap(hit):.1f} m bridged before way {hit['id']}")
                starts_here = gap(hit) == np.hypot(*((np.array(ll(hit["nodes"][0])) - here) * [111000, 88000]))
            else:
                starts_here = hit["nodes"][0] == node
            del unused[hit["id"]]
            rev = starts_here != tail
            chain.append((hit, rev)) if tail else chain.insert(0, (hit, rev))

    extend(True)
    extend(False)
    return chain


def chain_nodes(chain: list[tuple[dict, bool]]) -> list[int]:
    out = []
    for w, rev in chain:
        nodes = w["nodes"][::-1] if rev else w["nodes"]
        out += nodes[1:] if out and out[-1] == nodes[0] else nodes
    return out


def way_kind(tags: dict) -> str:
    if tags.get("tunnel") == "yes":
        return "tunnel"
    if tags.get("bridge") == "yes":
        return "bridge"
    if tags.get("cutting") == "yes":
        return "cut"
    return "at_grade"


def spans(bounds: list[float], values: list, length: float, merge_ids: list[int]) -> list[list]:
    """Merge consecutive equal values into [s0, s1, value, ids] spans clipped to 0..length."""
    out = []
    for i, val in enumerate(values):
        s0, s1 = max(bounds[i], 0.0), min(bounds[i + 1], length)
        if s1 <= s0:
            continue
        if out and out[-1][2] == val:
            out[-1][1] = s1
            out[-1][3].append(merge_ids[i])
        else:
            out.append([s0, s1, val, [merge_ids[i]]])
    out[0][0], out[-1][1] = 0.0, length
    return out


# ---------------------------------------------------------------- build

def node_en(frame: Frame, osm: dict, node_id: int) -> np.ndarray:
    return frame.en([osm["node"][node_id]["lat"], osm["node"][node_id]["lon"]])[0]


def pick_chains(osm: dict, st_ll: dict) -> dict:
    """Chain every Yellow line relation. Key True runs Balboa Park -> Embarcadero, False the other way."""
    chains = {}
    for rid, rel in sorted(osm["relation"].items()):
        if rel["tags"].get("ref") != "Yellow":
            continue
        chain = chain_ways(osm, rel, st_ll["BALB"])
        node_ll = np.array([[osm["node"][n]["lat"], osm["node"][n]["lon"]] for n in chain_nodes(chain)])
        i_first = ((node_ll - st_ll["BALB"]) ** 2).sum(1).argmin()
        i_last = ((node_ll - st_ll["EMBR"]) ** 2).sum(1).argmin()
        chains.setdefault(bool(i_first < i_last), (rid, rel, chain, node_ll))
    assert set(chains) == {True, False}, "need a Yellow relation in each direction"
    return chains


# OpenStreetMap draws these two platforms 8 m short at the south, less than a 10-car train is long. BART's cab videos and the film
# show trains standing over the full 700 ft, so their south ends are counted back from the north ends.
SHORT_IN_OSM = {"Civic Center / UN Plaza", "Montgomery Street"}
FULL_PLATFORM_M = 213.4


def find_platforms(osm: dict, rel: dict, frame: Frame, line: np.ndarray, line_s: np.ndarray, st_proj: dict) -> dict:
    """Per station: arclengths and sides of the route relation's platform (the one this train uses), and the
    ids of every platform beside the track."""
    plat = defaultdict(lambda: {"s": [], "off": [], "ways": []})
    member_ids = {m["ref"] for m in rel["members"] if m["role"] == "platform"}
    for w in osm["way"].values():
        if w.get("tags", {}).get("railway") != "platform":
            continue
        pr = [project(line, line_s, node_en(frame, osm, n)) for n in w["nodes"]]
        mid_s, mid_off = float(np.mean([p[0] for p in pr])), float(np.mean([p[1] for p in pr]))
        sid = min(STATIONS, key=lambda k: abs(st_proj[k][0] - mid_s))
        if abs(st_proj[sid][0] - mid_s) > 200 or abs(mid_off) > 12:
            continue  # another station, or the far side of the other track
        plat[sid]["ways"].append(w["id"])
        if w["id"] in member_ids:  # side platforms (West Oakland) put the other track's platform within 12 m too
            plat[sid]["off"].append(mid_off)
            plat[sid]["s"] += [p[0] for p in pr]
    for sid in STATIONS:
        assert plat[sid]["s"], f"no OSM platform for {sid}"
    return plat


def build() -> SimpleNamespace:
    gtfs, osm = load_gtfs(), load_osm()
    stops = gtfs["stops"]
    st_ll = {sid: (float(stops[sid]["stop_lat"]), float(stops[sid]["stop_lon"])) for sid in STATIONS}

    # 1. The through track: the Yellow line relation that runs Balboa Park -> Embarcadero.
    chains = pick_chains(osm, st_ll)
    rid, rel, chain, node_ll = chains[True]
    log(f"track: OSM relation {rid} '{rel['tags']['name']}', {len(chain)} ways in bbox")
    frame = Frame(*ORIGIN)
    raw = frame.en(node_ll)
    raw_s = arclength(raw)
    assert np.diff(raw_s).min() > 0, "duplicate node in chain"

    # 2. Densify to 2 m and smooth, so way joints and sparse OSM corners carry no kink.
    smooth = gauss(resample(raw, np.arange(0, raw_s[-1], SPACING_M), raw_s), SMOOTH_SIGMA_M / SPACING_M)
    smooth_s = arclength(smooth)

    # 3. Platforms, then cut 300 m before the first to 300 m past the last, on a whole number of steps.
    st_proj = {sid: project(smooth, smooth_s, frame.en(st_ll[sid])[0]) for sid in STATIONS}
    plat = find_platforms(osm, rel, frame, smooth, smooth_s, st_proj)
    cut0 = min(plat["BALB"]["s"]) - LEAD_M
    n_pts = int(round((max(plat[STATIONS[-1]]["s"]) + LEAD_M - cut0) / SPACING_M)) + 1
    s = np.arange(n_pts) * SPACING_M
    en = resample(smooth, cut0 + s, smooth_s)
    length = float(s[-1])
    assert cut0 > 4 * SMOOTH_SIGMA_M and cut0 + length < smooth_s[-1] - 4 * SMOOTH_SIGMA_M, "chain too short for the lead"
    stations = []
    for sid, stop_id in zip(STATIONS, gtfs["platform_stop_ids"]):
        lo, hi = min(plat[sid]["s"]) - cut0, max(plat[sid]["s"]) - cut0
        if stops[sid]["stop_name"] in SHORT_IN_OSM:
            lo = hi - FULL_PLATFORM_M
        sides = {"left" if o > 0 else "right" for o in plat[sid]["off"]}
        stations.append({
            "id": sid, "name": stops[sid]["stop_name"], "gtfs_stop_id": stop_id,
            "s_center": (lo + hi) / 2, "s_platform_start": lo, "s_platform_end": hi,
            "platform_side": sides.pop() if len(sides) == 1 else "both",
            "gtfs_s": st_proj[sid][0] - cut0, "gtfs_offset": st_proj[sid][1], "osm_platform_ways": plat[sid]["ways"],
        })

    # 4. Segment kinds and speed limits from the tags of each chain way.
    bounds = [project(smooth, smooth_s, node_en(frame, osm, w["nodes"][-1 if rev else 0]))[0] - cut0 for w, rev in chain]
    bounds.append(smooth_s[-1] - cut0)
    tags = [w.get("tags", {}) for w, _ in chain]
    ids = [w["id"] for w, _ in chain]
    segments = spans(bounds, [way_kind(t) for t in tags], length, ids)
    speeds = spans(bounds, [way_kmh(t) for t in tags], length, ids)

    # 5. Vertical profile. A longer route keeps the shorter route's profile exactly, up to its end.
    if ROUTE["extends"]:
        base = ROUTES[ROUTE["extends"]]["stations"]
        n_base = int(round((max(plat[base[-1]]["s"]) + LEAD_M - cut0) / SPACING_M)) + 1
        base_segments = spans(bounds, [way_kind(t) for t in tags], float(s[n_base - 1]), ids)
        u, profile_note, station_sources = vertical_profile(frame, en[:n_base], s[:n_base], base_segments, stations[:len(base)], osm)
        u, profile_note, station_sources = extended_profile(frame, en, s, segments, stations, u, profile_note, station_sources)
    else:
        u, profile_note, station_sources = vertical_profile(frame, en, s, segments, stations, osm)
    u = rail_heights(s, u)
    return SimpleNamespace(
        gtfs=gtfs, osm=osm, st_ll=st_ll, chains=chains, frame=frame, raw=raw[(raw_s > cut0) & (raw_s < cut0 + length)],
        s=s, en=en, u=u, length=length, stations=stations, segments=segments, speeds=speeds,
        profile_note=profile_note, station_sources=station_sources,
    )


def self_check(b: SimpleNamespace) -> None:
    """Assert the centerline is continuous, on the right track, the right length and plausible."""
    log("\nself-check")
    osm, frame, s, en = b.osm, b.frame, b.s, b.en
    rid, _, chain, _ = b.chains[True]
    ends = [(node_en(frame, osm, w["nodes"][-1 if rev else 0]), node_en(frame, osm, w["nodes"][0 if rev else -1])) for w, rev in chain]
    joints = max(float(np.hypot(*(a[1] - nxt[0]))) for a, nxt in zip(ends, ends[1:]))
    step = np.hypot(*np.diff(en, axis=0).T)
    drift = max(abs(project(en, s, p)[1]) for p in b.raw)
    log(f"  continuity: largest gap between chained ways {joints:.2f} m, output step {step.min():.3f}..{step.max():.3f} m, "
        f"smoothed line stays within {drift:.2f} m of the {len(b.raw)} raw OSM nodes")
    assert joints <= 3.0, "chained ways are over 3 m apart at a joint"
    assert drift < 5.0, "smoothing moved the line more than 5 m off the OSM nodes"

    forward = [not rev for (w, rev) in chain if w.get("tags", {}).get("railway:preferred_direction") == "forward"]
    assert forward and all(forward), "a chained way runs against its railway:preferred_direction"
    assert not any("service" in w.get("tags", {}) for w, _ in chain), "a crossover, siding or spur got into the chain"
    assert all(w["tags"].get("gauge", "1676") == "1676" and w["tags"].get("electrified", "rail") == "rail" for w, _ in chain), \
        "a chained way is not 1676 mm third rail track"
    other = [project(en, s, node_en(frame, osm, n)) for n in chain_nodes(b.chains[False][2])]
    other_side = [off for at, off in other if SPACING_M < at < b.length - SPACING_M]  # nodes past either end project onto the end
    assert min(other_side) > 0 and max(other_side) < 60, "the other track is not consistently on the left"
    log(f"  direction: all {len(forward)} tagged ways run with railway:preferred_direction; the opposite track "
        f"(relation {b.chains[False][0]}) is {min(other_side):.1f}..{max(other_side):.1f} m to the left, so this is the right-hand track")

    shape = frame.en(b.gtfs["shape_ll"])
    shape_s = arclength(shape)
    on_shape = [project(shape, shape_s, frame.en(b.st_ll[k])[0])[0] for k in (STATIONS[0], STATIONS[-1])]
    gtfs_len = abs(on_shape[1] - on_shape[0])
    chord_len = float(arclength(frame.en([b.st_ll[k] for k in STATIONS]))[-1])
    our_len = b.stations[-1]["s_center"] - b.stations[0]["s_center"]
    our_gtfs = b.stations[-1]["gtfs_s"] - b.stations[0]["gtfs_s"]
    log(f"  length {b.stations[0]['name']} -> {b.stations[-1]['name']}: {our_len:.0f} m between platform centres, {our_gtfs:.0f} m between GTFS station points; "
        f"GTFS shape {b.gtfs['shape_id']} {gtfs_len:.0f} m ({100 * (our_gtfs / gtfs_len - 1):+.2f}%), straight chain through GTFS stops {chord_len:.0f} m")
    assert abs(our_gtfs / gtfs_len - 1) < 0.03, "length disagrees with the GTFS shape by over 3 percent"
    assert chord_len <= our_gtfs < 1.1 * chord_len, "length is implausible against the chain through GTFS stops"

    for st in b.stations:
        assert abs(st["gtfs_offset"]) < 30, f"{st['name']} is {st['gtfs_offset']:.1f} m off the centerline"
        assert st["s_platform_start"] - 30 < st["gtfs_s"] < st["s_platform_end"] + 30, f"{st['name']} GTFS point is off its platform"
        assert 150 < st["s_platform_end"] - st["s_platform_start"] < 260, f"{st['name']} platform length is odd"
    order = [st["s_center"] for st in b.stations]
    assert order == sorted(order) and order[0] > 0 and order[-1] < b.length, "stations out of order"
    log(f"  stations: all {len(order)} in order, GTFS points within {max(abs(st['gtfs_offset']) for st in b.stations):.1f} m of the centerline")

    r_min, i_min = min_radius(en)
    log(f"  minimum curve radius {r_min:.0f} m at s = {s[i_min]:.0f} m")
    assert r_min > 120, "curve radius under 120 m is not plausible for BART main line"
    grade = np.abs(np.gradient(b.u, s))
    log(f"  elevation {b.u.min():.1f}..{b.u.max():.1f} m, steepest grade {100 * grade.max():.2f}% at s = {s[grade.argmax()]:.0f} m")
    assert grade.max() < 0.045, "grade over 4.5 percent is not plausible for BART"
    seg = b.segments
    assert seg[0][0] == 0 and seg[-1][1] == b.length and all(a[1] == c[0] for a, c in zip(seg, seg[1:])), "segments do not tile the track"
    log("  all checks passed\n")


def points_out(b: SimpleNamespace) -> list[list[float]]:
    r2 = lambda v: round(float(v), 2)
    return [[r2(a), round(float(e), 3), round(float(n), 3), round(float(up), 3)] for a, (e, n), up in zip(b.s, b.en, b.u)]


def stations_out(b: SimpleNamespace) -> list[dict]:
    r2 = lambda v: round(float(v), 2)
    return [{"name": st["name"], "gtfs_stop_id": st["gtfs_stop_id"], "s_center": r2(st["s_center"]),
             "s_platform_start": r2(st["s_platform_start"]), "s_platform_end": r2(st["s_platform_end"]),
             "platform_side": st["platform_side"], "elevation_source": b.station_sources[st["id"]]} for st in b.stations]


def check_extends(b: SimpleNamespace) -> None:
    """A longer route must repeat the shorter route's points and stations exactly (compared with its file)."""
    path = OUT.parent / ROUTES[ROUTE["extends"]]["out"]
    base = json.loads(path.read_text())
    n, k = len(base["points"]), len(base["stations"])
    ours = points_out(b)
    same = sum(a == c for a, c in zip(ours, base["points"]))
    assert same == n, f"{n - same} of the {n} points of {path.name} differ"
    assert stations_out(b)[:k] == base["stations"], f"the stations of {path.name} differ"
    log(f"  extends {path.name}: its {n} points (s 0 to {base['points'][-1][0]:.0f}) and {k} stations are repeated exactly; "
        f"{len(ours) - n} points and {len(b.stations) - k} station appended")


def write_output(b: SimpleNamespace) -> None:
    stops, gtfs = b.gtfs["stops"], b.gtfs
    r2 = lambda v: round(float(v), 2)
    out = {
        "origin": {"lat": b.frame.lat0, "lon": b.frame.lon0, "note": "local east-north-up metres, tangent plane at origin"},
        "direction": ROUTE["direction"],
        "spacing_m": SPACING_M,
        "vertical_profile": b.profile_note,
        "gauge_m": GAUGE_M,
        "points": points_out(b),
        "stations": stations_out(b),
        "segments": [{"s0": r2(a), "s1": r2(c), "kind": k, "osm_way_ids": w} for a, c, k, w in b.segments],
        "speed_limits": [{"s0": r2(a), "s1": r2(c), "kmh": k if k else DEFAULT_KMH, "source": "osm" if k else "default"}
                         for a, c, k, _ in b.speeds],
        "scheduled_run_times_s": [{"from": stops[a]["stop_name"], "to": stops[c]["stop_name"], "seconds": gtfs["run_s"][a]}
                                  for a, c in zip(STATIONS, STATIONS[1:])],
        "sources": {
            "gtfs_url": GTFS_URL, "gtfs_resolved_url": gtfs["meta"]["resolved_url"], "gtfs_feed_version": gtfs["feed_version"],
            "gtfs_fetched": gtfs["meta"]["fetched"], "gtfs_shape_id": gtfs["shape_id"],
            "osm_fetched": b.osm["fetched"], "osm_route_relation": b.chains[True][0],
            **({"osm_fetched_by_box": b.osm["fetched_by_box"]} if len(b.osm["fetched_by_box"]) > 1 else {}),
            "elevation": "USGS 3DEP ImageServer getSamples, " + DEM_URL,
            "attribution": "© OpenStreetMap contributors, ODbL; BART GTFS",
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
    log(f"wrote {OUT} ({OUT.stat().st_size / 1e3:.0f} kB, {len(b.s)} points, {b.length:.0f} m)")
    for st in out["stations"]:
        log(f"  {st['name']:26s} s {st['s_platform_start']:8.1f} {st['s_center']:8.1f} {st['s_platform_end']:8.1f}  {st['platform_side']:5s}  "
            f"u {np.interp(st['s_center'], b.s, b.u):6.1f}  {st['elevation_source']}")
    for seg in out["segments"]:
        log(f"  segment {seg['s0']:8.1f} {seg['s1']:8.1f} {seg['kind']:8s} ways {seg['osm_way_ids']}")
    for sp in out["speed_limits"]:
        log(f"  speed   {sp['s0']:8.1f} {sp['s1']:8.1f} {sp['kmh']:6.1f} km/h {sp['source']}")
    for run in out["scheduled_run_times_s"]:
        log(f"  run     {run['from']} -> {run['to']}: {run['seconds']} s")


def main() -> None:
    track = build()
    self_check(track)  # the JSON is written only if every assert holds
    if OTHER_TRACK:  # the opposite track is built beside this one, so this one is built (not written) first
        import other_track
        other_track.main(track)
        return
    if ROUTE["extends"]:
        check_extends(track)
    write_output(track)


def rail_heights(s: np.ndarray, u: np.ndarray) -> np.ndarray:
    """The rail heights u at arclengths s, with those of RAIL_HEIGHTS where it has any."""
    for rows in json.loads(RAIL_HEIGHTS.read_text())["stretches"]:
        at, height = np.array(rows).T
        u = np.where((s >= at[0]) & (s <= at[-1]), np.interp(s, at, height), u)
    return u


def vertical_profile(frame: Frame, en: np.ndarray, s: np.ndarray, segments: list, stations: list[dict], osm: dict) -> tuple[np.ndarray, str, dict]:
    """Top of rail elevation along s. Returns (u, top-level note, per-station source)."""
    idx = np.arange(0, len(s), int(DEM_STEP_M / SPACING_M))
    try:
        ground = dem_elevations([tuple(p) for p in frame.lonlat(en[idx])])
    except OSError as err:  # network trouble only; a malformed answer still raises
        if not ALLOW_FLAT:
            raise RuntimeError("3DEP elevation fetch failed. Rerun later, or pass --allow-flat to write a flat profile") from err
        log(f"3DEP elevation fetch failed ({err}); writing a flat profile")
        return (np.zeros(len(s)), "flat: the USGS 3DEP fetch failed, so top of rail is 0 everywhere and no grade is modelled",
                {st["id"]: "none (flat profile)" for st in stations})

    kind = np.array([next(k for a, b, k, _ in segments if a <= x <= b) for x in s[idx]])
    in_open = np.isin(kind, ["cut", "at_grade"])  # the lidar ground here is the trackbed itself
    known = np.full(len(idx), np.nan)
    # Median over about 100 m rejects cut walls, overpasses and the freeway beside the track.
    med = np.array([np.median(ground[max(0, i - 2):i + 3][in_open[max(0, i - 2):i + 3]]) if in_open[i] else np.nan
                    for i in range(len(idx))])
    known[in_open] = med[in_open]

    sources = {}
    for st in stations:
        on = (s[idx] >= st["s_platform_start"]) & (s[idx] <= st["s_platform_end"])
        street = float(np.interp(st["s_center"], s[idx], ground))
        if (on & in_open).any():
            known[on] = np.median(ground[on & in_open])
            sources[st["id"]] = "USGS 3DEP ground in the open cut part of the platform (measured, no depth assumed)"
            continue
        if st["id"] in PUBLISHED_DEPTH:
            depth, why = PUBLISHED_DEPTH[st["id"]]
        else:
            levels = {abs(int(lv)) for w in st["osm_platform_ways"] if (lv := osm["way"][w]["tags"].get("level", "")).lstrip("-").isdigit()}
            assert len(levels) == 1, f"no usable OSM level tag for {st['name']}"
            depth = levels.pop() * LEVEL_DEPTH_M
            why = (f"ESTIMATE, no published depth: OSM level=-{round(depth / LEVEL_DEPTH_M)} times {LEVEL_DEPTH_M:.1f} m per level "
                   "(Embarcadero's published 54 ft over its 3 levels)")
        known[on] = street - depth
        sources[st["id"]] = f"USGS 3DEP street level {street:.1f} m minus {depth:.1f} m platform depth; {why}"

    # A tunnel cannot sit above the surface. Straight grades between stations would, for
    # example where the line passes under I-280 north of the Glen Park portal, so pin the
    # rail down wherever it comes within the minimum depth, worst place first.
    open_s = s[idx][in_open]
    to_portal = np.array([np.abs(open_s - x).min() for x in s[idx]])
    ground3 = np.array([np.median(ground[max(0, i - 1):i + 2]) for i in range(len(idx))])
    ceiling = np.where(in_open, np.inf, ground3 - np.minimum(MIN_SUBWAY_DEPTH_M, PORTAL_RAMP * to_portal))
    pinned = 0
    while True:
        have = ~np.isnan(known)
        coarse = np.interp(s[idx], s[idx][have], known[have])  # straight grades through tunnels, level past the ends
        worst = int((coarse - ceiling).argmax())
        if coarse[worst] - ceiling[worst] < 0.1:
            break
        known[worst] = ceiling[worst]
        pinned += 1
    log(f"vertical profile: {pinned} points pinned to the {MIN_SUBWAY_DEPTH_M:.0f} m minimum subway depth")
    u = balboa_approach(s, gauss(np.interp(s, s[idx], coarse), PROFILE_SIGMA_M / SPACING_M), stations)
    note = ("estimated, not surveyed: where OSM tags the track as open (cut or at grade) top of rail is the USGS 3DEP lidar "
            "ground, median filtered; at subway platforms it is 3DEP street level minus a platform depth (see each station's "
            "elevation_source: only Embarcadero and Glen Park have a published figure, the rest are estimated from OSM level "
            f"tags); between those points the grade is linear, pinned to stay at least {MIN_SUBWAY_DEPTH_M:.0f} m under the 3DEP "
            f"surface, then everything is smoothed with a {PROFILE_SIGMA_M:.0f} m Gaussian. "
            "South of Balboa Park the rail climbs to the lidar track bed at the portal (s -69). Level beyond the last known point at the north end. Heights are NAVD88 metres. Expect errors of several metres in the subway.")
    return u, note, sources


def balboa_approach(s: np.ndarray, u: np.ndarray, stations: list[dict]) -> np.ndarray:
    """Replace the level run south of Balboa Park's platform with a climb to the portal bed."""
    st = stations[0]
    if st["id"] != "BALB":
        return u
    s0 = st["s_platform_start"]
    u0 = float(np.interp(s0, s, u))
    reach = s0 - BALBOA_PORTAL_S  # platform end to portal
    grade = (BALBOA_PORTAL_BED_M - u0) / (reach - BALBOA_CURVE_M / 2)
    assert 0 < grade <= MAX_GRADE, f"Balboa Park approach grade {grade:.4f} is outside BART's limit"
    d = np.clip(s0 - s, 0, None)
    climb = np.where(d < BALBOA_CURVE_M, grade * d ** 2 / (2 * BALBOA_CURVE_M), grade * (d - BALBOA_CURVE_M / 2))
    log(f"Balboa Park approach: {100 * grade:.2f} percent from s {s0:.0f} ({u0:.2f} m) to the portal bed "
        f"{BALBOA_PORTAL_BED_M:.1f} m at s {BALBOA_PORTAL_S:.0f}")
    return np.where(s < s0, u0 + climb, u)


def extended_profile(frame: Frame, en: np.ndarray, s: np.ndarray, segments: list, stations: list[dict],
                     u_base: np.ndarray, note: str, sources: dict) -> tuple[np.ndarray, str, dict]:
    """Continue a shorter route's profile (u_base, kept exactly) through the Transbay Tube to
    West Oakland: the published tube profile (pipeline/transbay_profile.py), the 3DEP ground on
    the open ramp past the Oakland portal, and the ground plus the aerial structure's height on
    the aerial track. Where the published points ask for more than MAX_GRADE (the frozen
    San Francisco stretch runs level 300 m past Embarcadero, which the tube's -85 ft at the
    SF ventilation structure contradicts) the grade is held at MAX_GRADE until the line meets them."""
    n0 = len(u_base)
    idx = np.arange(n0 - 1, len(s), int(DEM_STEP_M / SPACING_M))
    ground = dem_elevations([tuple(p) for p in frame.lonlat(en[idx])])
    ground3 = np.array([np.median(ground[max(0, i - 2):i + 3]) for i in range(len(idx))])
    kind = np.array([next(k for a, b, k, _ in segments if a <= x <= b) for x in s[idx]])
    s_portal = next(b for a, b, k, _ in segments if k == "tunnel" and b > s[n0 - 1])
    known = np.full(len(idx), np.nan)
    known[0] = u_base[-1]
    for x, z, _ in tube.tube_points(s_portal):
        known[int(np.abs(s[idx] - x).argmin())] = z
    open_air = np.isin(kind, ["cut", "at_grade"]) & (s[idx] >= s_portal)
    known[open_air] = ground3[open_air]
    aerial = kind == "bridge"
    known[aerial] = ground3[aerial] + tube.AERIAL_RAIL_ABOVE_GROUND_M
    have = ~np.isnan(known)
    coarse = np.interp(s[idx], s[idx][have], known[have])
    step = tube.MAX_GRADE * DEM_STEP_M
    for i in range(1, len(coarse)):  # hold the grade: from the frozen end down to the tube, up onto the aerial
        coarse[i] = np.clip(coarse[i], coarse[i - 1] - step, coarse[i - 1] + step)
    full = np.concatenate([u_base, np.interp(s[n0:], s[idx], coarse)])
    smooth = gauss(full, PROFILE_SIGMA_M / SPACING_M)
    ramp = np.clip((s - s[n0 - 1]) / (4 * PROFILE_SIGMA_M), 0, 1)
    w = ramp * ramp * (3 - 2 * ramp)  # smoothstep: 0 at the joint, so the shorter route's profile is untouched
    u = np.where(np.arange(len(s)) < n0, full, (1 - w) * full + w * smooth)
    for st in stations:
        if st["id"] not in sources:
            ground_here = float(np.interp(st["s_center"], s[idx], ground3))
            sources[st["id"]] = (f"USGS 3DEP ground {ground_here:.1f} m plus {tube.AERIAL_RAIL_ABOVE_GROUND_M:.1f} m: the aerial transition "
                                 "structure's 22 ft (BART Seismic Retrofit EA 2005), ASSUMED for the station too")
    places = ", ".join(f"{k.replace('_', ' ')} s {v:.0f}" for k, v in tube.places(s_portal).items())
    note += (f" Past s {s[n0 - 1]:.0f} (the end of the shorter route): the Transbay Tube as designed (Rogers and Peck, 'Engineering "
             f"Geology of the BART System', fig. 3), placed by NTSB RAR-79-05 mileposts ({places}; the portal is where "
             f"OpenStreetMap's tunnel ends), its datum taken as NGVD 29 = NAVD 88 - {tube.NGVD29_TO_NAVD88_M} m; the open ramp past the portal "
             f"on the 3DEP ground; the aerial track at the ground plus {tube.AERIAL_RAIL_ABOVE_GROUND_M:.1f} m (22 ft, the aerial transition "
             f"structure, BART Seismic Retrofit EA 2005). Grades held to {100 * tube.MAX_GRADE:.0f} percent where the published points and "
             "the frozen shorter route disagree: past Embarcadero that keeps the track up to several metres above the published -85 ft "
             "at the SF ventilation structure for a few hundred metres.")
    log(f"extended profile: tube {coarse.min():.1f} m at its lowest, portal at s {s_portal:.0f}")
    return u, note, sources


if __name__ == "__main__":
    main()
