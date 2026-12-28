# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy"]
# ///
"""Player centerlines for driving the other way: the Yellow line from West Oakland back
to Balboa Park, and the Red Line from Richmond to SFO, where the train reverses and runs on to
Millbrae.

Each runs on the other track, the one beside the track the forward lines drive. Where that track
lies, by the player's (forward) arclength s_main:
  s_main 0 to 10642     centerline_other.json, the San Francisco subway's other track, which the
                        station models and the other bores (tunnel_other_*) are built on
  10642 to 16679        26 ft 4 in left of ours through the Transbay Tube: [NTSB] RAR-79-05,
                        Figure 3 (blender/build_transbay_tube.py TRACK_CENTRES), eased in over 100 m
  16679 to 17757        eased from the tube's spacing to West Oakland's between the Oakland
                        ventilation structure and the portal (ASSUMED: no source gives where), and
                        from 16750 out to the 5.4 m the lidar's rails show at the portal (MOUTH_M)
  17757 to 20068        4.3 m left, West Oakland's other track [OSM] (blender/build_west_oakland.py OTHER),
                        eased in from the portal's 5.4 m by s 18050 [LIDAR]
  elsewhere             centerline_red_other.json (pipeline/red_line_open.py, from OSM)
  SFO                   GTFS Red-S runs San Bruno, SFO, SFO, Millbrae: the train turns round in
                        SFO's stub. Millbrae trains use its middle track (Wikipedia, "San Francisco
                        International Airport station"), the one centerline_red.json leaves on, so
                        the line crosses over onto that track on the wye's north leg ("elevated wye
                        and crossovers to the west of the station allow trains arriving from the
                        north or south to use any track", same article). It does so before
                        CROSS_SM, where OSM's SFO-bound track starts to braid across ours (the wye's
                        flyovers, which centerline_red_other.json draws as two 9.6 m side steps), and
                        rides our track from there into the stub. Where and how long: ASSUMED
Top of rail is the forward track's beside each point, as the other tracks' own files have it, except
in downtown Oakland's two-level subway, where it runs on the lower level (level_drop).

The files are in the forward lines' format (sim/README.md) with the points' fifth column s_main,
the forward arclength beside each point, and "model_s": "s_main": the models are placed by the
forward arclength, and the sim streams them by it (track.js modelS). Their own s runs in their
direction of travel from 0.
  stations      the other track's platforms (centerline_other.json in San Francisco,
                centerline_red_other.json elsewhere), mapped through s_main; platform sides
                from PLATFORM_SIDE below
  segments      the forward line's beside each point (tunnel, bridge, at grade lie the same)
  speed_limits  the forward line's beside each point, except OWN_MPH's spans, where this
                direction has its own (OWN_MPH says why)
  run times     BART GTFS, Yellow-S (route 1) and Red-S (route 7), the most common run

San Bruno's stretch is put back on the map for the work and moved to the lidar's place at the end
(pipeline/red_line_san_bruno.py, data/red_line/san_bruno.json).

Writes assets/sf/centerline_yellow_toward_balboa_park.json,
       assets/sf/centerline_red_toward_millbrae.json (Richmond to SFO's bumper; its "continues"
       block chains it, as centerline_red_millbrae.json's does, onto)
       assets/sf/centerline_red_millbrae_toward_millbrae.json (SFO back down the leg to Millbrae).
Run:  uv run pipeline/build_reverse_lines.py
"""
import csv
import io
import json
import zipfile
from collections import Counter, defaultdict

import numpy as np

import build_centerline as bc
import red_line_stations as rls
from red_line_san_bruno import moved, put_back
from red_line_sfo import at_sfo

SF = bc.ROOT / "assets" / "sf"
IN = 0.0254
TUBE_CENTRES_M = (26 * 12 + 4) * IN  # [NTSB] RAR-79-05 Figure 3, 26 ft 4 in between the tube's tracks
WEST_OAKLAND_M = 4.3                 # [OSM] blender/build_west_oakland.py OTHER; the lidar's rails agree from s 18100 on
SF_END, TUBE_IN, VENT_OAKLAND, PORTAL, WO_END = 10642.0, 10742.0, 16679.0, 17757.0, 20068.0
# [LIDAR] At the Oakland portal the tracks stand wider apart: the raw lidar's rails (found with the map
# shift taken out) put them 5.38 m apart at s 17760 and 5.37 at 17800, 4.73 at 17900, 4.48 at 18000 and 4.29 at 18100. So
# the line eases out by the difference from MOUTH_FROM to the portal (after the box's last piece boundary, so the tube's
# pieces before it keep their shape) and back to West Oakland's spacing by MOUTH_TO.
MOUTH_M, MOUTH_FROM, MOUTH_TO = 5.4, 16750.0, 18050.0
# The SFO wye, as OSM maps it: the SFO-bound track (way 363194171, bridge, layer 4)
# flies over ours between s -14223 and -14949, crossing it near s -14675, comes down 4.85 m to our
# right, and crossover way 550775262 takes it onto the middle track between s -14949 and -15045.
# Eric Chase's 2008 fan track map (transbayblog.com, "BART Track Map") also draws the crossovers
# just west of the platforms, and the 2025 Cab Cam northbound (yYVpPqd66FA video 37.6 s) shows the
# flyover's deck overhead. centerline_red_other.json follows that path (pipeline/red_line_open.py),
# and the Red Line toward Millbrae with it.
FLY_WAY = 363194171
FLY_S = (-14949.0, -14223.0)         # the flyover way's ends (forward s)
# Where its girder comes down to the ground: the rail is there 2.3 m over it (red_line_sfo.py's heights, 3DEP
# ground). OSM ends the bridge at -14223; from there the real track comes down between walls on fill, which is
# not modelled, so the girder runs on.
FLY_LANDS_S = -14130.0
XO_S = (-15045.0, -14949.0)          # the crossover onto the middle track (forward s)
CROSS_SM = XO_S[0]                   # where it ends
YELLOW_S, RED_S = "1", "7"           # GTFS routes Yellow-S (Antioch to SFO/Millbrae), Red-S (Richmond to Millbrae)

# Door side for a train going this way, at each station's platform, checked on 2026-12-05 against
# each station's Wikipedia article (layout: island or side) with right-hand running: an island
# between the tracks is on the left, side platforms outside them on the right. The sources files'
# sides already agree: El Cerrito del Norte, El Cerrito Plaza and West Oakland right, the rest left.
# MacArthur [WIKI]: Red-S uses track 2, the westernmost, its island to the east, so left. Daly City
# [WIKI, BART 2026-07-09]: since 2026-08-10 SFO-bound trains use the middle track at the island, left.
# 12th St and 19th St [WIKI]: SFO-bound trains use the lowest level, track C2 at a side platform on
# the right (blender/build_station_red_oakland.py lower_level).
PLATFORM_SIDE: dict[str, str] = {"12th Street / Oakland City Center": "right", "19th Street Oakland": "right"}
# Where the line runs along a Red Line station's platform, metres left of the forward track: the
# track the station model lays for this direction (red_line_stations.py), where OSM's other track
# (centerline_red_other.json) disagrees with the model's platform. Eased in and out like
# red_line_open.onto_stations.
STATION_TRACK_M = {
    "North Berkeley": rls.far_track(rls.NORTH_BERKELEY_ISLAND_M), "Downtown Berkeley": rls.far_track(rls.ISLAND_M),
    "Ashby": rls.far_track(rls.ISLAND_M), "San Bruno": rls.far_track(rls.ISLAND_M),
    "MacArthur": 27.2 + rls.EDGE_M,  # [WIKI] track 2, west of the western island (red_line_stations "tracks")
    "Daly City": rls.far_track(8.94 - rls.EDGE_M),  # [WIKI] the middle track since 2026-08-10, where the station lays it (10.06 ran trains through the platform edge)
    "South San Francisco": rls.far_track(9.6 - rls.EDGE_M),
}  # 12th St and 19th St: OSM's other track, 3.1 m to the right, is C2 (build_station_red_oakland.py lower_level)
STATION_MARGIN_M, STATION_RAMP_M = 20.0, 150.0
# Downtown Oakland's two-level subway: between the crossings OSM draws (s_main about 21597 and
# 23075) the SFO-bound track runs on the lower level, C2, under ours [WIKI 12th Street Oakland City
# Center station]. Its top of rail is 5.5 m below ours there (build_station_red_oakland.py
# lower_level, ASSUMED from the 5.5 m per level the centerline uses). It goes down to that level and
# up again on slopes of about 4 percent of its own, with its bore at least 5.6 m from ours. DROP_FILE holds them: how far it lies below our rail at each forward s.
# So it is under our track where it crosses it, its bore's crown below our slab.
# Searched 2026-12-06, no published depth or grade found. BART's 2013 Sustainable Communities
# Operations Analysis (Arup, Figure 10, the track chart's 12th St cross-section looking north) draws
# C2 under the C1 side, as OSM has it. BART's 2014 19th St Station Modernization Plan (AECOM,
# Figure 14, a rendering, not to scale) puts the two track levels about 5 m apart.
OAKLAND_PORTALS = (21437.5, 23417.3)
# The southbound track goes into its own tunnel 38 m before ours: the 3DEP lidar sees its bed up to
# s 21398 and a roof from 21402.
OTHER_PORTAL_S = 21400.0
# At Colma the other track's box begins at its own face, s_main -3833.1 (blender/build_red_tunnels.py SIDE_WALL), 55 m
# before our track's tunnel at COLMA_MOUTH_S: its tunnel starts there, not where ours does.
COLMA_MOUTH_S, COLMA_OTHER_FACE_S = -3778.54, -3833.1
DROP_FILE = bc.ROOT / "data" / "red_line" / "southbound_heights.json"
DROP_S = (20980.0, 23660.0)  # where the file begins and ends


def load(name: str) -> dict:
    data = json.loads((SF / name).read_text())
    return {**data, "points": put_back(data["points"])} if name.startswith("centerline_red") else data  # San Bruno as on the map


def smoothstep(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def lateral(fwd: np.ndarray, other: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """For each point of another track ([s, e, n, u, s_main]): its s_main and its offset left of fwd."""
    sm = other[:, 4]
    i = np.clip(np.searchsorted(fwd[:, 0], sm), 1, len(fwd) - 1)
    a, b = fwd[i - 1], fwd[i]
    t = (b[:, 1:3] - a[:, 1:3]) / np.linalg.norm(b[:, 1:3] - a[:, 1:3], axis=1)[:, None]
    q = other[:, 1:3] - a[:, 1:3]
    return sm, t[:, 0] * q[:, 1] - t[:, 1] * q[:, 0]


def offsets(fwd: np.ndarray, red_other: np.ndarray) -> np.ndarray:
    """Metres left of the forward track to the other track, at each forward point (see the header)."""
    s = fwd[:, 0]
    sm_r, off_r = lateral(fwd, red_other)
    order = np.argsort(sm_r)
    off = np.interp(s, sm_r[order], off_r[order])  # in San Francisco too: red_line_open.py follows centerline_other.json there
    sf_end_off = float(np.interp(SF_END, s, off))
    tube = (s > SF_END) & (s < PORTAL)
    w_in = smoothstep((s - SF_END) / (TUBE_IN - SF_END))
    w_out = smoothstep((s - VENT_OAKLAND) / (PORTAL - VENT_OAKLAND))
    in_tube = sf_end_off + (TUBE_CENTRES_M - sf_end_off) * w_in
    wider = (MOUTH_M - WEST_OAKLAND_M) * np.where(s < PORTAL, smoothstep((s - MOUTH_FROM) / (PORTAL - MOUTH_FROM)),
                                                  1 - smoothstep((s - PORTAL) / (MOUTH_TO - PORTAL)))
    off[tube] = (in_tube + (WEST_OAKLAND_M - in_tube) * w_out + wider)[tube]
    after = (s >= PORTAL) & (s <= WO_END)
    off[after] = WEST_OAKLAND_M + wider[after]
    return off


def fly_rise(s_main: np.ndarray, u_main: np.ndarray) -> np.ndarray:
    """How far above our top of rail (u_main, along forward s s_main) the other track runs round the SFO
    wye, where it flies over ours: from its own measured heights (red_line_sfo.py), 0 elsewhere."""
    return at_sfo("other", s_main, u_main) - np.asarray(u_main, float)


def other_segments(red: dict) -> list[dict]:
    """Our segments as the other track has them: its bridge at the SFO wye runs on to FLY_LANDS_S,
    its tunnel under Oakland begins at OTHER_PORTAL_S, and its box at Colma at COLMA_OTHER_FACE_S."""
    rows = [dict(g) for g in red["segments"]]
    for bridge, ground in zip(rows, rows[1:]):
        if bridge["kind"] == "bridge" and bridge["s0"] < FLY_LANDS_S < ground["s1"]:
            bridge["s1"] = ground["s0"] = FLY_LANDS_S
    for cut, tunnel in zip(rows, rows[1:]):
        if tunnel["kind"] == "tunnel" and abs(tunnel["s0"] - OAKLAND_PORTALS[0]) < 1:
            cut["s1"] = tunnel["s0"] = OTHER_PORTAL_S
        if tunnel["kind"] == "tunnel" and abs(tunnel["s0"] - COLMA_MOUTH_S) < 1:
            assert cut["s0"] < COLMA_OTHER_FACE_S, "the Colma face lies before the cut it shortens"
            cut["s1"] = tunnel["s0"] = COLMA_OTHER_FACE_S
    return rows


def level_drop(s_main: np.ndarray) -> np.ndarray:
    """How far below our top of rail the other track's is, at each forward s (see DROP_FILE)."""
    at, drop = np.array(json.loads(DROP_FILE.read_text())["oakland_drop"]).T
    return np.interp(np.asarray(s_main, float), at, drop, left=0.0, right=0.0)


def onto_station_tracks(red: dict, off: np.ndarray) -> np.ndarray:
    """Along each platform in STATION_TRACK_M the line runs on the station model's track."""
    s = np.array(red["points"])[:, 0]
    for st in red["stations"]:
        want = STATION_TRACK_M.get(st["name"])
        if want is None:
            continue
        if abs(np.interp(st["s_center"], s, off) - want) < 0.05:
            continue  # centerline_red_other.json is on it already (red_line_open.py does the tunnel stations)
        a, b = st["s_platform_start"] - STATION_MARGIN_M, st["s_platform_end"] + STATION_MARGIN_M
        w = smoothstep(1 - np.maximum(np.maximum(a - s, s - b), 0) / STATION_RAMP_M)
        off = off * (1 - w) + want * w
    return off


def other_line(fwd: np.ndarray, off: np.ndarray, red_other: np.ndarray, sm_from: float, sm_to: float) -> np.ndarray:
    """[s, e, n, u, s_main] from forward s sm_from down to sm_to, resampled every SPACING_M of its own length."""
    keep = (fwd[:, 0] <= sm_from) & (fwd[:, 0] >= sm_to)
    f, o = fwd[keep], off[keep]
    t = np.gradient(f[:, 1:3], axis=0)
    t /= np.linalg.norm(t, axis=1)[:, None]
    left = np.column_stack([-t[:, 1], t[:, 0]])  # left of the forward direction, as the offsets are measured
    xy = (f[:, 1:3] + o[:, None] * left)[::-1]
    f = f[::-1]
    own = np.r_[0.0, np.cumsum(np.hypot(*np.diff(xy, axis=0).T))]
    s_new = np.arange(0.0, own[-1], bc.SPACING_M)
    order = np.argsort(red_other[:, 4])
    u = np.interp(f[:, 0], red_other[order, 4], red_other[order, 3])
    return np.column_stack([s_new, *(np.interp(s_new, own, c) for c in (xy[:, 0], xy[:, 1], u, f[:, 0]))])


def to_own(line: np.ndarray, sm: float) -> float:
    """The line's own s beside forward s sm (s_main falls along own s)."""
    return float(np.interp(-sm, -line[:, 4], line[:, 0]))


def runs(route: str) -> dict:
    """GTFS: the most common scheduled run between each pair of consecutive stops, by stop name, and
    the most common dwell where a stop repeats (SFO's reversal) under (name, name); under "ids", the
    platform stop id each station's trains use most."""
    z = zipfile.ZipFile(bc.DATA / "gtfs" / "google_transit.zip")
    rows = lambda name: csv.DictReader(io.TextIOWrapper(z.open(name), "utf-8-sig"))  # noqa: E731
    stops = {r["stop_id"]: r for r in rows("stops.txt")}
    name = {r["stop_id"]: stops[r["parent_station"]]["stop_name"] if r.get("parent_station") else r["stop_name"] for r in stops.values()}
    trips = {r["trip_id"] for r in rows("trips.txt") if r["route_id"] == route}
    by_trip = defaultdict(list)
    for r in rows("stop_times.txt"):
        if r["trip_id"] in trips:
            by_trip[r["trip_id"]].append(r)
    secs = lambda t: sum(int(x) * m for x, m in zip(t.split(":"), (3600, 60, 1)))  # noqa: E731
    found, ids = defaultdict(Counter), defaultdict(Counter)
    for st in by_trip.values():
        st.sort(key=lambda r: int(r["stop_sequence"]))
        for r in st:
            ids[name[r["stop_id"]]][r["stop_id"]] += 1
        for a, b in zip(st, st[1:]):
            found[name[a["stop_id"]], name[b["stop_id"]]][secs(b["arrival_time"]) - secs(a["departure_time"])] += 1
    return {**{k: c.most_common(1)[0][0] for k, c in found.items()}, "ids": {k: c.most_common(1)[0][0] for k, c in ids.items()}}


def mapped(ranges: list[dict], line: np.ndarray, fwd_s_to_own) -> list[dict]:
    """Forward [{s0, s1, ...}] ranges as the line's own, in its travel order, clipped to it."""
    out = []
    for r in ranges:
        a, b = sorted((fwd_s_to_own(r["s0"]), fwd_s_to_own(r["s1"])))
        a, b = max(a, 0.0), min(b, float(line[-1, 0]))
        if b - a > 0.01:
            out.append({**r, "s0": round(a, 2), "s1": round(b, 2)})
    out.sort(key=lambda r: r["s0"])
    for x, y in zip(out, out[1:]):
        y["s0"] = x["s1"]  # no gaps or overlaps from the mapping
    out[0]["s0"], out[-1]["s1"] = 0.0, round(float(line[-1, 0]), 2)
    return out


def platforms(line: np.ndarray, sources: list[tuple[dict, float, float]]) -> list[dict]:
    """The other track's platforms from each source (a centerline with s_main in its points), for the
    stations whose centre lies within that source's forward range, mapped onto the line's own s."""
    out = []
    for data, lo, hi in sources:
        pts = np.array(data["points"])
        sm_of = lambda s: float(np.interp(s, pts[:, 0], pts[:, 4]))  # noqa: E731
        for st in data["stations"]:
            sm = sm_of(st["s_center"])
            if not (lo <= sm <= hi and line[-1, 4] <= sm <= line[0, 4]):
                continue
            a, b = sorted((to_own(line, sm_of(st["s_platform_start"])), to_own(line, sm_of(st["s_platform_end"]))))
            out.append({"name": st["name"], "gtfs_stop_id": st.get("gtfs_stop_id"), "s_center": round((a + b) / 2, 2),
                        "s_platform_start": round(a, 2), "s_platform_end": round(b, 2),
                        "platform_side": PLATFORM_SIDE.get(st["name"], st["platform_side"]), "s_main_center": round(sm, 2)})
    return sorted(out, key=lambda st: st["s_center"])


def run_times(stations: list[dict], table: dict) -> list[dict]:
    for st in stations:
        st["gtfs_stop_id"] = table["ids"][st["name"]]  # this direction's platform (the route map and timetable key on it)
    pairs = [(a["name"], b["name"]) for a, b in zip(stations, stations[1:])]
    missing = [p for p in pairs if p not in table]
    assert not missing, f"GTFS has no run for {missing}"
    return [{"from": a, "to": b, "seconds": table[a, b]} for a, b in pairs]


# Spans, by the forward line's (s0, s1), where BART's Cab Cam rides measured this direction apart from
# the forward one: (mph, source). 19th St Oakland to MacArthur: the forward line holds 36 mph from the
# northbound Orange Line ride, while both southbound rides, Red (75uZBphGvhE) and Orange (a6C6z0BRYEM),
# took about 216 s from MacArthur to 19th St, a 27 mph run.
#
# That real 27 mph gives way for play, as the wye's 18 does (red_line_speeds.py WYE_GAMEPLAY): 50 mph along the
# freeway, and 36 on the last curves before the tunnel, whose radius of 356 to 400 m asks 0.7 m/s2 sideways there.
# To go back: [(23417.28, 25297.7, 27, "derived, Cab Cam southbound rides")].
OWN_MPH = [(23417.28, 23800.0, 36, bc.WYE_GAMEPLAY), (23800.0, 25297.7, 50, bc.WYE_GAMEPLAY)]


def own_limits(limits: list[dict]) -> list[dict]:
    """This direction's speed limits on forward s: the forward track's beside each point, except OWN_MPH's spans."""
    cuts = sorted({x for r in limits for x in (r["s0"], r["s1"])} | {x for own in OWN_MPH for x in own[:2]})
    out = []
    for a, b in zip(cuts, cuts[1:]):
        row = next((r for r in limits if r["s0"] <= a < r["s1"]), None)
        if row is None:
            continue
        own = next((o for o in OWN_MPH if o[0] <= a < o[1]), None)
        new = ({"kmh": round(own[2] * 1.609344, 1), "source": own[3]} if own
               else {"source": f"{row.get('source', 'default')}, the forward track's beside"})
        if out and own is None and out[-1]["s1"] == a and out[-1]["source"] == new["source"] and out[-1]["kmh"] == row["kmh"]:
            out[-1] = {**out[-1], "s1": b}
        else:
            out.append({**row, "s0": a, "s1": b, **new})
    return out


def assemble(line: np.ndarray, fwd: dict, stations: list[dict], times: list[dict], direction: str) -> dict:
    own = lambda s: to_own(line, s)  # noqa: E731
    return {
        "origin": fwd["origin"], "direction": direction, "spacing_m": bc.SPACING_M,
        "vertical_profile": "the forward track's top of rail beside each point (see s_main)",
        "gauge_m": fwd["gauge_m"], "points_columns": ["s", "east", "north", "up", "s_main"], "model_s": "s_main",
        "points": [[round(float(p[0]), 2), round(float(p[1]), 3), round(float(p[2]), 3), round(float(p[3]), 3), round(float(p[4]), 2)] for p in line],
        "stations": stations,
        "segments": [{k: v for k, v in r.items() if k != "osm_way_ids"} for r in mapped(other_segments(fwd), line, own)],
        "speed_limits": mapped(own_limits(fwd["speed_limits"]), line, own),
        "scheduled_run_times_s": times,
        "sources": {"made_by": "pipeline/build_reverse_lines.py", "gtfs": "BART GTFS feed 72",
                    "attribution": "Map data (c) OpenStreetMap contributors, ODbL"},
    }


def check(out: dict) -> None:
    p = np.array(out["points"])
    step = np.hypot(*np.diff(p[:, 1:3], axis=0).T)
    assert step.min() > 1.8 and step.max() < 2.2, f"the line jumps: steps {step.min():.2f} to {step.max():.2f}"
    assert np.all(np.diff(p[:, 4]) < 0), "s_main must fall along the line"
    r_min, i = bc.min_radius(p[:, 1:3])
    assert r_min > 100, f"radius {r_min:.0f} m at s {p[i, 0]:.0f}"
    for st in out["stations"]:
        assert 150 < st["s_platform_end"] - st["s_platform_start"] < 260, f"{st['name']} platform is odd"
        assert st["platform_side"] in ("left", "right", "both")
    seg = out["segments"]
    assert all(a["s1"] == b["s0"] for a, b in zip(seg, seg[1:]))
    lim = out["speed_limits"]
    assert all(r["s1"] - r["s0"] >= bc.MIN_SPAN_M for r in lim[1:-1]), "a speed span is shorter than MIN_SPAN_M"
    bc.log(f"  {len(p)} points, {p[-1, 0]:.0f} m, min radius {r_min:.0f} m; stations "
           + ", ".join(f"{st['name'].split(' /')[0]} {st['platform_side']}" for st in out["stations"]))


def write(name: str, out: dict) -> None:
    check(out)
    if name.startswith("centerline_red"):
        out = {**out, "points": moved(out["points"])}
    (SF / name).write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
    bc.log(f"wrote {SF / name}")


def yellow(red: dict, off: np.ndarray, sf_other: dict, red_other: dict) -> None:
    fwd = load("centerline_west_oakland.json")
    line = other_line(np.array(red["points"]), off, np.array(red_other["points"]), WO_END, 0.0)
    stations = platforms(line, [(sf_other, 0.0, SF_END), (red_other, SF_END, WO_END)])
    out = assemble(line, fwd, stations, run_times(stations, runs(YELLOW_S)),
                   "West Oakland -> Balboa Park through the Transbay Tube, the SFO-bound track (the other track beside centerline_west_oakland.json)")
    write("centerline_yellow_toward_balboa_park.json", out)


def red_south(red: dict, off: np.ndarray, sf_other: dict, red_other: dict, leg: dict) -> None:
    fwd = np.array(red["points"])
    sfo = next(st for st in red["stations"] if st["gtfs_stop_id"].startswith("Y10"))
    fold = float(fwd[0, 0])
    off = np.where(fwd[:, 0] < CROSS_SM, 0.0, off)  # centerline_red_other.json makes the S (XO_S); on our track from there to the bumper
    line = other_line(fwd, off, np.array(red_other["points"]), float(fwd[-1, 0]), fold)
    own_fold = float(line[-1, 0])
    stations = platforms(line, [(sf_other, 0.0, SF_END), (red_other, -1e9, 0.0), (red_other, SF_END, 1e9)])
    stations = [st for st in stations if st["name"] != sfo["name"]]
    a, b = sorted((to_own(line, sfo["s_platform_start"]), to_own(line, sfo["s_platform_end"])))
    stations.append({"name": sfo["name"], "gtfs_stop_id": sfo["gtfs_stop_id"], "s_center": round((a + b) / 2, 2), "s_platform_start": round(a, 2),
                     "s_platform_end": round(b, 2), "platform_side": "left", "s_main_center": sfo["s_center"]})
    # SFO: every train boards at the one island north of the middle track, on the left going into the stub
    # (BART https://bart.gov/node/38721). The leg back flips it.
    table = runs(RED_S)
    out = assemble(line, red, stations, run_times(stations, table),
                   "Richmond -> SFO Airport on the SFO-bound track, onto SFO's middle track for the turn to Millbrae")
    shared_m = leg["continues"]["fold_s"] - leg["continues"]["shared_from_s"]  # the stub the leg shares, as on the way in
    out["continues"] = {"route": "red_south", "centerline": "centerline_red_millbrae_toward_millbrae.json", "at_station": sfo["name"],
                        "reverse": True, "scheduled_dwell_s": table[sfo["name"], sfo["name"]], "fold_s": round(own_fold, 2),
                        "shared_from_s": round(own_fold - shared_m, 2)}
    write("centerline_red_toward_millbrae.json", out)
    write_leg(leg, own_fold, fold, float(line[-1, 4]), table)


def write_leg(leg: dict, own_fold: float, fold: float, line_end: float, table: dict) -> None:
    """Millbrae's leg run backwards from SFO's bumper (fold, in the forward s). Its own s carries on
    from the line in's, so a place on SFO's stub at own s on the line in lies at 2 own_fold - s here.
    The line in stops at its last whole 2 m, at line_end in the forward s, a little short of the bumper. Measured
    from the bumper instead, the same place on the platform lay 1.3 m apart on the two lines."""
    p = np.array(leg["points"])[::-1]
    to = lambda s: own_fold + (2 * fold - line_end - s)  # noqa: E731
    line = np.column_stack([to(p[:, 0]), p[:, 1], p[:, 2], p[:, 3], p[:, 0]])
    line = line[line[:, 0] >= own_fold]
    stations = []
    for st in leg["stations"]:
        a, b = sorted((to(st["s_platform_start"]), to(st["s_platform_end"])))
        side = {"left": "right", "right": "left"}.get(st["platform_side"], st["platform_side"])  # the same platform, met the other way
        stations.append({"name": st["name"], "gtfs_stop_id": st["gtfs_stop_id"], "s_center": round((a + b) / 2, 2),
                         "s_platform_start": round(a, 2), "s_platform_end": round(b, 2), "platform_side": side,
                         "s_main_center": st["s_center"]})
    stations.sort(key=lambda st: st["s_center"])
    out = assemble(line, leg, stations, run_times(stations, table),
                   "SFO Airport -> Millbrae, the last leg of every Red-S trip: out of SFO's stub on the wye's south leg, south to Millbrae")
    write("centerline_red_millbrae_toward_millbrae.json", out)


def verify(red: dict, sf_other: dict) -> None:
    """In San Francisco the lines lie on the other track the models are built on, and at each Red
    Line station they pass the station model's platform edge at BART's 1.66 m."""
    from scipy.spatial import cKDTree
    co = np.array(sf_other["points"])
    co = co[(co[:, 4] > 5) & (co[:, 4] < SF_END)]
    fwd = np.array(red["points"])
    for name in ("centerline_yellow_toward_balboa_park.json", "centerline_red_toward_millbrae.json"):
        line = np.array(load(name)["points"])
        fine = np.arange(line[0, 0], line[-1, 0], 0.25)  # to the line, not its points 2 m apart
        gap = cKDTree(np.column_stack([np.interp(fine, line[:, 0], line[:, k]) for k in (1, 2)])).query(co[:, 1:3])[0].max()
        assert gap < 0.4, f"{name} strays {gap:.2f} m from centerline_other.json"
    line = np.array(load("centerline_red_toward_millbrae.json")["points"])
    sm, off = lateral(fwd, line)
    order = np.argsort(sm)
    for st in red["stations"]:
        cfg = rls.STATIONS.get(st["name"])
        if st["name"] not in STATION_TRACK_M or not cfg:
            continue
        x = float(np.interp(st["s_center"], sm[order], off[order]))
        gap = min(abs(v - x) for pl in cfg["platforms"] for v in pl)
        assert abs(gap - rls.EDGE_M) < 0.1, f"{st['name']}: {gap:.2f} m to the platform edge"
    bc.log("  checked: on San Francisco's other track, and 1.66 m from each Red Line station's platform edge")


def main() -> None:
    red, sf_other, red_other, leg = (load(n) for n in ("centerline_red.json", "centerline_other.json",
                                                      "centerline_red_other.json", "centerline_red_millbrae.json"))
    off = onto_station_tracks(red, offsets(np.array(red["points"]), np.array(red_other["points"])))
    yellow(red, off, sf_other, red_other)
    red_south(red, off, sf_other, red_other, leg)
    verify(red, sf_other)


if __name__ == "__main__":
    main()
