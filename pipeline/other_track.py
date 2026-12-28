"""The other track: the Daly City and SFO-bound track beside the one the player drives, from
Embarcadero to Balboa Park, for the trains that run the other way (sim/src/otherTrains.js) and
its rails (blender/build_track.py).

Run through build_centerline.py, which builds the player's track first, since this one is
measured against it:
  uv run pipeline/build_centerline.py --track other
Reads the same cached GTFS and OSM as build_centerline.py (data/gtfs, data/osm) and
assets/sf/centerline.json is not touched. Writes assets/sf/centerline_other.json in the
centerline format (see sim/README.md), with two additions:
  points   [s, east, north, up, s_main]: s_main is the arclength on centerline.json beside the
           point (the sim and the track model cull by the player's arclength)
  stations s_main_center: the same for each platform centre
Its own arclength s runs in this track's direction of travel, so it starts at Embarcadero.

Sources: the OSM route relation of the Yellow line from Antioch to SFO (the one running
Embarcadero to Balboa Park, relation 2827683 at the time of writing), smoothed exactly as
build_centerline.py smooths the player's track; platforms from the OSM platforms that relation
lists; BART GTFS route 1 (Yellow-S) for platform stop ids, run times and the length check.
Top of rail is NOT measured for this track: it is the player's track's height beside it. The
two tracks share island platforms and box sections, so that holds where they can be seen
together; in the separate bores it is a guess.

The script ends with an assert-based self-check and only then writes the JSON.
"""
import json
from types import SimpleNamespace

import numpy as np

import build_centerline as bc

OUT = bc.ROOT / "assets" / "sf" / "centerline_other.json"
GTFS_ROUTE = "1"  # Yellow-S, Antioch to SFO/Millbrae
STATIONS = bc.SF_STATIONS[::-1]  # in this track's travel order, Embarcadero first

# Where the other track can be seen from the player's train, the models already put it somewhere:
# each station model mirrors its trackway about the platform's middle, and the open-air model
# lays its rails on the OSM way, less smoothed. OSM maps the subway as a sketch (Glen Park comes
# out 3.7 m narrower than the station's published platform width), so along each platform the
# other track is moved onto the station model's trackway, and through the open cut onto the
# open-air model's rails, easing back to OSM over RAMP_M either side. Metres left of the
# player's track, by station id, from the station scripts in blender/:
STATION_MODEL_OFFSET_M = {
    "BALB": 9.2,  # build_station_balboa_park.py OTHER, from OSM and the lidar
    "GLEN": 2 * (1.52 + 27 / 3.28084 / 2 + 2 / 39.37),  # build_station_glen_park.py: edge 1.52 m + half the 27 ft 4 in platform (NRHP), mirrored
    "24TH": 9.9, "16TH": 9.9,  # station_kit_mission.py CENTRE 4.95 (film), mirrored
    "CIVC": 14.0,  # build_station_civic_center.py CENTRE 7.0 (film), mirrored
    "POWL": 15.3, "MONT": 15.3,  # build_station_powell.py and build_station_montgomery.py CENTRE 7.65 (film), mirrored
    "EMBR": 11.3,  # build_station_embarcadero.py CENTRE 5.65 (film), mirrored
}
PLATFORM_MARGIN_M = 20.0  # held past each platform end, so a whole train standing there is on it
RAMP_M = 150.0  # then eased back to OSM over this much track (a 4 m shift gives a radius over 1 km)
# Between stations the two tracks run in twin bores, and OSM's sketch puts them as close as 4.3 m
# apart in places (south of Glen Park, near the San Francisco ventilation structure), where two
# 18 ft bores would cut into each other. So where both tracks are in bores, the other track is held
# at least this far over, easing over RAMP_M like the moves above. The bores' outside, from the
# tunnel kit (blender/tunnel_common.py): BORE_R + FLANGE plus the 5 cm ring = 2.79 m radius, each
# bore centre 0.31 m (BORE_LEFT) toward the other track. Between them a pillar of 0.2 bore
# diameters, as the closely spaced twin tunnels at HS2 Old Oak Common (3.2 m of ground between two
# 14.9 m wide tunnels, Malhan et al., WTC 2025, https://www.taylorfrancis.com/chapters/oa-edit/10.1201/9781042001064-174);
# no figure is published for these BART bores (Rogers and Peck give 55 ft centres only at the
# Berkeley Hills portals, in rock). The Transbay Tube holds its tracks 26 ft 4 in (8.03 m) apart.
BORE_OUTER_R, BORE_TOWARD = 2.79, 0.31
MIN_BORE_TRACKS_M = 2 * (BORE_OUTER_R + BORE_TOWARD) + 0.2 * 2 * BORE_OUTER_R  # 7.32 m
BORED = ("bored_ring", "bored_smooth")  # assets/sf/sections.json types where each track has its own bore
# Stretches (s_main) where another model already lays this track's rails, so blender/build_track.py leaves them out.
BALBOA_RAILS = (299.0 - 15.0, 515.5 + 15.0)  # build_station_balboa_park.py other_track(): PORTAL_S - 15 to PORTAL_N + 15
OPEN_AIR_PLAN = bc.DATA / "above_ground" / "plan.npz"  # pipeline/plan_above_ground.py: per row s, the other track's offset l_other


def offset_targets(main: SimpleNamespace) -> list[tuple[float, float, object]]:
    """[(s_main from, s_main to, offset at s_main)] where a model already places the other track."""
    out = []
    for st in main.stations:
        off = STATION_MODEL_OFFSET_M[st["id"]]
        out.append((st["s_platform_start"] - PLATFORM_MARGIN_M, st["s_platform_end"] + PLATFORM_MARGIN_M, lambda x, off=off: off))
    plan = np.load(OPEN_AIR_PLAN)  # required: without it the trains would run beside the open-air model's rails
    s_cut = plan["s"][plan["in_cut"]]
    l_cut = plan["l_other"][plan["in_cut"]]
    out.append((float(s_cut[0]), float(s_cut[-1]), lambda x: np.interp(x, s_cut, l_cut)))
    return out


def rails_elsewhere() -> list[dict]:
    s_cut = np.load(OPEN_AIR_PLAN)["s"][np.load(OPEN_AIR_PLAN)["in_cut"]]
    return [{"s_main0": BALBOA_RAILS[0], "s_main1": BALBOA_RAILS[1], "by": "sf/stations/balboa_park.glb"},
            {"s_main0": round(float(s_cut[0]), 2), "s_main1": round(float(s_cut[-1]), 2), "by": "sf/above_ground.glb (the open cut)"}]


def move_onto_models(line: np.ndarray, main: SimpleNamespace) -> tuple[np.ndarray, list[tuple[str, float, float]]]:
    """line shifted sideways (along the player's track's normal) onto the models' trackway. Returns the
    line and, per target, (name, OSM offset, used offset) at its middle, for the log."""
    beside = np.array([bc.project(main.en, main.s, p) for p in line])
    sm, off = beside[:, 0], beside[:, 1]
    tangent = np.gradient(main.en, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    left = np.column_stack([-np.interp(sm, main.s, tangent[:, 1]), np.interp(sm, main.s, tangent[:, 0])])
    shift, report = np.zeros(len(line)), []
    names = [st["name"] for st in main.stations] + ["open cut south of Glen Park"]
    for name, (a, b, target) in zip(names, offset_targets(main)):
        dist = np.maximum(np.maximum(a - sm, sm - b), 0)
        k = np.clip(1 - dist / RAMP_M, 0, 1)
        w = k * k * (3 - 2 * k)  # smoothstep: 1 on the target stretch, 0 past the ramp
        near = w > 0
        shift[near] += w[near] * (target(np.clip(sm[near], a, b)) - off[near])
        mid = int(np.abs(sm - (a + b) / 2).argmin())
        report.append((name, float(off[mid]), float(target((a + b) / 2))))
    inside = (sm > 0) & (sm < main.length)  # past the player's track's ends the projection means nothing
    apart = bore_spacing(sm, off + shift, inside)
    i = np.arange(len(line))
    apart = np.interp(i, i[inside], apart[inside])  # held past the ends, where the line is cut off anyway
    report.append(("twin bores held apart", 0.0, float(apart.max())))
    return line + (shift * inside + apart)[:, None] * left, report


def bored_at(sm: np.ndarray) -> np.ndarray:
    """True where the player's track (s_main) is in a bore, so the other track is in its own."""
    rows = json.loads((bc.ROOT / "assets" / "sf" / "sections.json").read_text())["sections"]
    return np.any([(sm >= r["s0"]) & (sm <= r["s1"]) for r in rows if r["type"] in BORED], axis=0)


def bore_spacing(sm: np.ndarray, off: np.ndarray, inside: np.ndarray) -> np.ndarray:
    """The extra move left that keeps the other track MIN_BORE_TRACKS_M over wherever both tracks
    are in bores (sections.json), eased in and out over RAMP_M: at each point the largest of the
    shortfalls nearby, each scaled by the same smoothstep as the moves onto the models."""
    short = np.where(bored_at(sm) & inside, np.maximum(MIN_BORE_TRACKS_M - off, 0), 0)
    need = np.flatnonzero(short > 0)
    if not len(need):
        return np.zeros(len(sm))
    k = np.clip(1 - np.abs(sm[:, None] - sm[None, need]) / RAMP_M, 0, 1)
    return (k * k * (3 - 2 * k) * short[need]).max(1)


def build(main: SimpleNamespace) -> SimpleNamespace:
    """The other track over the same stretch as main (the player's track from bc.build())."""
    gtfs, osm, frame = bc.load_gtfs(GTFS_ROUTE, STATIONS), main.osm, main.frame
    stops = gtfs["stops"]
    rid, rel, chain, node_ll = main.chains[False]  # the Yellow relation running Embarcadero -> Balboa Park
    bc.log(f"other track: OSM relation {rid} '{rel['tags']['name']}', {len(chain)} ways in bbox")
    raw = frame.en(node_ll)
    raw_s = bc.arclength(raw)
    assert np.diff(raw_s).min() > 0, "duplicate node in chain"
    smooth = bc.gauss(bc.resample(raw, np.arange(0, raw_s[-1], bc.SPACING_M), raw_s), bc.SMOOTH_SIGMA_M / bc.SPACING_M)
    smooth, moved = move_onto_models(smooth, main)
    smooth = bc.resample(smooth, np.arange(0, bc.arclength(smooth)[-1], bc.SPACING_M))
    smooth_s = bc.arclength(smooth)
    for name, osm_off, used in moved:
        bc.log(f"  {name:28s} OSM puts it {osm_off:5.1f} m left, the model {used:5.1f} m: moved {used - osm_off:+.1f} m")

    # The same stretch as the player's track: from beside its last point to beside its first.
    cut0 = bc.project(smooth, smooth_s, main.en[-1])[0]
    cut1 = bc.project(smooth, smooth_s, main.en[0])[0]
    n_pts = int(round((cut1 - cut0) / bc.SPACING_M)) + 1
    s = np.arange(n_pts) * bc.SPACING_M
    en = bc.resample(smooth, cut0 + s, smooth_s)
    length = float(s[-1])
    beside = np.array([bc.project(main.en, main.s, p) for p in en])  # (s on the player's track, offset left of it)
    s_main, offset = beside[:, 0], beside[:, 1]
    u = np.interp(s_main, main.s, main.u)

    st_proj = {sid: bc.project(smooth, smooth_s, frame.en(main.st_ll[sid])[0]) for sid in STATIONS}
    plat = bc.find_platforms(osm, rel, frame, smooth, smooth_s, st_proj)
    stations = []
    for sid, stop_id in zip(STATIONS, gtfs["platform_stop_ids"]):
        lo, hi = min(plat[sid]["s"]) - cut0, max(plat[sid]["s"]) - cut0
        sides = {"left" if o > 0 else "right" for o in plat[sid]["off"]}
        stations.append({
            "id": sid, "name": stops[sid]["stop_name"], "gtfs_stop_id": stop_id,
            "s_center": (lo + hi) / 2, "s_platform_start": lo, "s_platform_end": hi,
            "platform_side": sides.pop() if len(sides) == 1 else "both",
            "gtfs_s": st_proj[sid][0] - cut0, "gtfs_offset": st_proj[sid][1],
            "s_main_center": float(np.interp((lo + hi) / 2, s, s_main)),
        })

    # Segment kinds and speed limits from the tags of each chain way, as for the player's track.
    bounds = [bc.project(smooth, smooth_s, bc.node_en(frame, osm, w["nodes"][-1 if rev else 0]))[0] - cut0 for w, rev in chain]
    bounds.append(smooth_s[-1] - cut0)
    tags = [w.get("tags", {}) for w, _ in chain]
    ids = [w["id"] for w, _ in chain]
    return SimpleNamespace(
        main=main, gtfs=gtfs, osm=osm, frame=frame, rid=rid, chain=chain, s=s, en=en, u=u, length=length,
        s_main=s_main, offset=offset, stations=stations, moved=moved, raw=raw[(raw_s > cut0) & (raw_s < cut0 + length)],
        segments=bc.spans(bounds, [bc.way_kind(t) for t in tags], length, ids),
        speeds=bc.spans(bounds, [bc.way_kmh(t) for t in tags], length, ids),
    )


def self_check(b: SimpleNamespace) -> None:
    """Assert the other track is continuous, the right track, beside the player's, and plausible."""
    bc.log("\nself-check, other track")
    osm, frame, s, en = b.osm, b.frame, b.s, b.en
    ends = [(bc.node_en(frame, osm, w["nodes"][-1 if rev else 0]), bc.node_en(frame, osm, w["nodes"][0 if rev else -1])) for w, rev in b.chain]
    joints = max(float(np.hypot(*(a[1] - nxt[0]))) for a, nxt in zip(ends, ends[1:]))
    drift = max(abs(bc.project(en, s, p)[1]) for p in b.raw)
    moved = max(abs(used - osm) for _, osm, used in b.moved)
    bc.log(f"  continuity: largest gap between chained ways {joints:.2f} m, within {drift:.2f} m of the {len(b.raw)} raw OSM nodes "
           f"(of which up to {moved:.1f} m is the deliberate move onto the models)")
    assert joints <= 3.0 and drift < 5.0 + moved, "chain has a gap or smoothing moved the line off the OSM nodes"
    forward = [not rev for w, rev in b.chain if w.get("tags", {}).get("railway:preferred_direction") == "forward"]
    assert forward and all(forward), "a chained way runs against its railway:preferred_direction"
    assert not any("service" in w.get("tags", {}) for w, _ in b.chain), "a crossover, siding or spur got into the chain"

    inside = (b.s_main > bc.SPACING_M) & (b.s_main < b.main.length - bc.SPACING_M)  # the ends project onto the ends
    off = b.offset[inside]
    bc.log(f"  beside the player's track: {off.min():.1f}..{off.max():.1f} m to its left; s_main runs "
           f"{b.s_main[0]:.0f} -> {b.s_main[-1]:.0f} m against this track's 0 -> {b.length:.0f} m")
    assert off.min() > 2.0 and off.max() < 20.0, "the other track is not consistently 2 to 20 m left of the player's"
    tight = float(b.offset[bored_at(b.s_main) & inside].min())
    bc.log(f"  twin bores: the tracks are at least {tight:.2f} m apart where both are bored (need {MIN_BORE_TRACKS_M:.2f})")
    assert tight > MIN_BORE_TRACKS_M - 0.05, "two bores would cut into each other"
    assert np.all(np.diff(b.s_main) < 0), "s_main does not run backward along this track"

    shape = frame.en(b.gtfs["shape_ll"])
    shape_s = bc.arclength(shape)
    on_shape = [bc.project(shape, shape_s, frame.en(b.main.st_ll[k])[0])[0] for k in (STATIONS[0], STATIONS[-1])]
    gtfs_len = abs(on_shape[1] - on_shape[0])
    ours = b.stations[-1]["gtfs_s"] - b.stations[0]["gtfs_s"]
    bc.log(f"  length between GTFS station points {ours:.0f} m, GTFS shape {b.gtfs['shape_id']} {gtfs_len:.0f} m ({100 * (ours / gtfs_len - 1):+.2f}%)")
    assert abs(ours / gtfs_len - 1) < 0.03, "length disagrees with the GTFS shape by over 3 percent"

    main_centres = {st["name"]: st["s_center"] for st in b.main.stations}
    for st in b.stations:
        assert abs(st["gtfs_offset"]) < 30, f"{st['name']} is {st['gtfs_offset']:.1f} m off the centerline"
        assert 150 < st["s_platform_end"] - st["s_platform_start"] < 260, f"{st['name']} platform length is odd"
        # Island platforms between the tracks: facing the other way, the platform is on the left too.
        assert st["platform_side"] == "left", f"{st['name']}: the platform should be on the left, between the tracks"
        beside = float(np.interp(st["s_center"], b.s, b.offset))
        model = next(used for name, _, used in b.moved if name == st["name"])
        assert abs(beside - model) < 0.1, f"{st['name']}: the track is {beside:.2f} m over, the station model's trackway {model:.2f} m"
        shift = st["s_main_center"] - main_centres[st["name"]]
        assert abs(shift) < 40, f"{st['name']} platform centre is {shift:.0f} m from the player's"
    order = [st["s_center"] for st in b.stations]
    assert order == sorted(order) and order[0] > 0 and order[-1] < b.length, "stations out of order"
    bc.log(f"  stations: all {len(order)} in order, platforms on the left, centres within "
           f"{max(abs(st['s_main_center'] - main_centres[st['name']]) for st in b.stations):.1f} m of the player's")
    r_min, i_min = bc.min_radius(en)
    grade = np.abs(np.gradient(b.u, s))
    bc.log(f"  minimum curve radius {r_min:.0f} m at s = {s[i_min]:.0f} m, steepest grade {100 * grade.max():.2f}%")
    assert r_min > 120 and grade.max() < 0.045, "curve or grade not plausible for BART"
    seg = b.segments
    assert seg[0][0] == 0 and seg[-1][1] == b.length and all(a[1] == c[0] for a, c in zip(seg, seg[1:])), "segments do not tile the track"
    bc.log("  all checks passed\n")


def write_output(b: SimpleNamespace) -> None:
    stops, gtfs = b.gtfs["stops"], b.gtfs
    r2 = lambda v: round(float(v), 2)  # noqa: E731
    out = {
        "origin": {"lat": b.frame.lat0, "lon": b.frame.lon0, "note": "local east-north-up metres, tangent plane at origin"},
        "direction": "Embarcadero -> Balboa Park, Daly City and SFO-bound track (the other track beside centerline.json)",
        "spacing_m": bc.SPACING_M,
        "vertical_profile": "not measured: top of rail is centerline.json's beside each point (see s_main)",
        "gauge_m": bc.GAUGE_M,
        "points_columns": ["s", "east", "north", "up", "s_main"],
        "points": [[r2(a), round(float(e), 3), round(float(n), 3), round(float(z), 3), r2(m)]
                   for a, (e, n), z, m in zip(b.s, b.en, b.u, b.s_main)],
        "stations": [{"name": st["name"], "gtfs_stop_id": st["gtfs_stop_id"], "s_center": r2(st["s_center"]),
                      "s_platform_start": r2(st["s_platform_start"]), "s_platform_end": r2(st["s_platform_end"]),
                      "platform_side": st["platform_side"], "s_main_center": r2(st["s_main_center"])} for st in b.stations],
        "segments": [{"s0": r2(a), "s1": r2(c), "kind": k, "osm_way_ids": w} for a, c, k, w in b.segments],
        "speed_limits": [{"s0": r2(a), "s1": r2(c), "kmh": k if k else bc.DEFAULT_KMH, "source": "osm" if k else "default"}
                         for a, c, k, _ in b.speeds],
        "rails_elsewhere": rails_elsewhere(),
        "scheduled_run_times_s": [{"from": stops[a]["stop_name"], "to": stops[c]["stop_name"], "seconds": gtfs["run_s"][a]}
                                  for a, c in zip(STATIONS, STATIONS[1:])],
        "sources": {
            "gtfs_url": bc.GTFS_URL, "gtfs_resolved_url": gtfs["meta"]["resolved_url"], "gtfs_feed_version": gtfs["feed_version"],
            "gtfs_fetched": gtfs["meta"]["fetched"], "gtfs_shape_id": gtfs["shape_id"],
            "osm_fetched": b.osm["fetched"], "osm_route_relation": b.rid,
            "attribution": "© OpenStreetMap contributors, ODbL; BART GTFS",
        },
    }
    OUT.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
    bc.log(f"wrote {OUT} ({OUT.stat().st_size / 1e3:.0f} kB, {len(b.s)} points, {b.length:.0f} m)")
    for st in out["stations"]:
        bc.log(f"  {st['name']:26s} s {st['s_platform_start']:8.1f} {st['s_center']:8.1f} {st['s_platform_end']:8.1f}  "
               f"{st['platform_side']:5s} beside s_main {st['s_main_center']:8.1f}, "
               f"{np.interp(st['s_center'], b.s, b.offset):.1f} m left of the player's track")
    for seg in out["segments"]:
        bc.log(f"  segment {seg['s0']:8.1f} {seg['s1']:8.1f} {seg['kind']:8s} ways {seg['osm_way_ids']}")


def main(player_track: SimpleNamespace) -> None:
    other = build(player_track)
    self_check(other)
    write_output(other)
