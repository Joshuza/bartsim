# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy"]
# ///
"""Build the Red Line's first leg, Millbrae to SFO, as its own centerline.

Every Red-N trip in BART's GTFS (feed 72) starts at Millbrae, runs north to the wye at SFO, takes
its south leg west into SFO's stub terminal, stops, reverses and leaves north on the wye's other
leg (stop_times.txt: MLBR, SFIA, SFIA, SBRN, ...). A centerline cannot run backwards, so the leg
in is this file and the run out is centerline_red.json, which starts at SFO's bumper. Both lie on
the same middle track in SFO's stub (the 2025 Cab Cam, video yYVpPqd66FA s 19 to 34), so this
leg's last stretch is centerline_red.json's first stretch reversed, with its heights.

Sources:
  OpenStreetMap relation 2851613 ("BART Red Line: Millbrae => SFO Airport => Richmond"): its
    ways before the way at SFO's platform repeats are this leg, in travel order
  BART GTFS (feed 72, via build_red_line.load_gtfs's download): the stops and the run time
  USGS 3DEP ground, through red_line_finish.part_profile, as the rest of the Red Line's new track
  Wikipedia, "Millbrae station": BART has three tracks there, "only the western track is used in
    regular service; the other two tracks are used for train storage"; the western track serves
    the east side of the northbound Caltrain platform
  Wikipedia, "San Francisco International Airport station": a stub end terminal, "three tracks
    served by two island platforms"; "an elevated wye and crossovers to the west of the station
    allow trains arriving from the north or south to use any track"

Output: assets/sf/centerline_red_millbrae.json, in the format of centerline_red.json, with
"continues" naming the route the run carries on with after the reversal at SFO. Its arclength is
centerline_red.json's, carried on south of SFO's bumper (fold_s): the leg ends where that one
starts, so the leg's models sit in the same arclength as the rest of the Red Line's.

Run:  uv run pipeline/build_red_millbrae.py   (uses the cached downloads in data/)
Run pipeline/millbrae_second_track.py after it, or the columns stand under one track instead of both.
"""
import csv
import io
import json
import sys
import zipfile
from collections import Counter

import numpy as np

import build_centerline as bc
import build_red_line as br
from alignment import even_heights, even_track
import red_line_finish as rf
import red_line_open as rlo
from red_line_sfo import at_sfo

RED = br.OUT
OUT = bc.ROOT / "assets" / "sf" / "centerline_red_millbrae.json"
PIERS = bc.DATA / "red_line" / "aerial_piers_millbrae.json"
SHARED_M = 1.0  # within this of centerline_red.json the leg is on the same track (SFO's stub)
EASE_M = 200.0  # heights ease from this leg's own profile onto the Red Line's over this length
# SFO as build_red_line.py: the middle track, an island each side. Millbrae: the 2025 Cab Cam (video
# yYVpPqd66FA s 1 to 6) starts on the western track with the side platform on the left, as Wikipedia
# says (the western track serves the northbound Caltrain platform's east side); OSM's relation member
# is the island across the storage tracks on the right.
PLATFORM_SIDE_FROM_CAB_CAM = {"SFIA": "both", "MLBR": "left"}


def leg_nodes(osm: dict) -> list[int]:
    """The relation's ways from Millbrae up to the first appearance of SFO's platform way, as one node list."""
    refs = [m["ref"] for m in osm["relation"][br.OSM_RELATION]["members"] if m["type"] == "way" and m["role"] == ""]
    turn = next(i for i in range(1, len(refs)) if refs[i] == refs[i - 1])
    nodes = []
    for k, ref in enumerate(refs[:turn]):
        seq = osm["way"][ref]["nodes"]
        if not nodes and seq[-1] not in osm["way"][refs[k + 1]]["nodes"]:
            seq = seq[::-1]
        if nodes and seq[-1] == nodes[-1]:
            seq = seq[::-1]
        assert not nodes or seq[0] == nodes[-1], f"OSM way {ref} does not join the leg"
        nodes += seq[1:] if nodes else seq
    return nodes


def run_time(gtfs_zip: str) -> tuple[int, int, int]:
    """Most common scheduled Millbrae departure to SFO arrival, the dwell at SFO (arrival to the
    departure north, the reversal), and how many trips do it."""
    z = zipfile.ZipFile(gtfs_zip)
    rows = lambda name: csv.DictReader(io.TextIOWrapper(z.open(name), "utf-8-sig"))
    stops = {r["stop_id"]: r for r in rows("stops.txt")}
    trips = {r["trip_id"] for r in rows("trips.txt") if r["route_id"] == br.GTFS_ROUTE}
    by_trip = {}
    for r in rows("stop_times.txt"):
        if r["trip_id"] in trips:
            by_trip.setdefault(r["trip_id"], []).append(r)
    secs = lambda t: sum(int(x) * m for x, m in zip(t.split(":"), (3600, 60, 1)))
    run, dwell = Counter(), Counter()
    for st in by_trip.values():
        st.sort(key=lambda r: int(r["stop_sequence"]))
        p = [stops[r["stop_id"]]["parent_station"] for r in st]
        if p[:3] == ["MLBR", "SFIA", "SFIA"]:
            run[secs(st[1]["arrival_time"]) - secs(st[0]["departure_time"])] += 1
            dwell[secs(st[2]["departure_time"]) - secs(st[1]["arrival_time"])] += 1
    return run.most_common(1)[0][0], dwell.most_common(1)[0][0], sum(run.values())


def spans(rows: list[tuple], s_from, s0: float, s1: float) -> list[dict]:
    """(a, b, value, way) rows on the smoothed line as spans tiling s0..s1 of the leg."""
    out = []
    for a, b, value, way in sorted((s_from(a), s_from(b), v, w) for a, b, v, w in rows):
        a, b = max(a, s0), min(b, s1)
        if b <= a:
            continue
        if out and out[-1]["value"] == value:
            out[-1]["s1"], out[-1]["ways"] = b, out[-1]["ways"] + [way]
        else:
            if out:
                out[-1]["s1"] = a
            out.append({"s0": a, "s1": b, "value": value, "ways": [way]})
    out[0]["s0"], out[-1]["s1"] = s0, s1
    return out


def build() -> dict:
    red = json.loads(RED.read_text())
    osm, gtfs = br.load_osm(), br.load_gtfs()
    frame = bc.Frame(red["origin"]["lat"], red["origin"]["lon"])
    nodes = leg_nodes(osm)
    raw = np.array([bc.node_en(frame, osm, n) for n in nodes])
    raw_s = bc.arclength(raw)
    line = bc.gauss(bc.resample(raw, np.arange(0, raw_s[-1], bc.SPACING_M), raw_s), bc.SMOOTH_SIGMA_M / bc.SPACING_M)
    line_s = bc.arclength(line)

    stop = lambda sid: frame.en([float(gtfs["stops"][sid]["stop_lat"]), float(gtfs["stops"][sid]["stop_lon"])])[0]
    mlbr = next(k for k, v in gtfs["stops"].items() if v.get("parent_station") == "MLBR")
    gtfs["stops"]["MLBR"] = gtfs["stops"].get("MLBR") or gtfs["stops"][mlbr]
    near = {sid: bc.project(line, line_s, stop(sid))[0] for sid in ("MLBR", "SFIA")}
    plat = br.find_platforms(osm, frame, line, line_s, near)
    for sid, side in PLATFORM_SIDE_FROM_CAB_CAM.items():
        plat[sid]["side"] = side
    start = max(plat["MLBR"]["lo"] - bc.LEAD_M, 0.0)  # Millbrae is a stub terminal too: the leg may start at its bumper
    end = line_s[-1]  # SFO's bumper, where centerline_red.json starts
    s = np.arange(0.0, end - start, bc.SPACING_M)
    en = bc.resample(line, s + start, line_s)

    # SFO's stub: the same track as centerline_red.json, run the other way. Take its points and heights there.
    rp = np.array(red["points"])
    proj = np.array([bc.project(rp[:400, 1:3], rp[:400, 0], q) for q in en])
    shared = np.abs(proj[:, 1]) < SHARED_M
    k0 = int(np.argmax(shared & (np.cumsum(~shared[::-1])[::-1] == 0)))  # first point of the shared run to the end
    n = int(np.nonzero(proj[:, 0] > rp[0, 0] + 1.0)[0][-1]) + 1  # stop where centerline_red.json starts, at the bumper
    s, en, proj = s[:n], en[:n], proj[:n]
    on_red = np.column_stack([np.interp(proj[:, 0], rp[:, 0], rp[:, 1]), np.interp(proj[:, 0], rp[:, 0], rp[:, 2])])
    w = rf.smoothstep((s - (s[k0] - EASE_M)) / EASE_M)[:, None]  # ease onto the Red Line's own points (well under a metre)
    en = en * (1 - w) + on_red * w
    s_red = proj[k0:, 0]

    # Kinds and speed limits from the leg's ways.
    kinds, limits = [], []
    for wid in dict.fromkeys(br.way_ids(osm, nodes)):
        w = osm["way"][wid]
        on = [bc.project(line, line_s, bc.node_en(frame, osm, n))[0] for n in (w["nodes"][0], w["nodes"][-1])]
        kinds.append((min(on), max(on), bc.way_kind(w.get("tags", {})), wid))
        limits.append((min(on), max(on), bc.way_kmh(w.get("tags", {})), wid))
    to_leg = lambda x: x - start
    kinds = spans(kinds, to_leg, 0.0, float(s[-1]))
    limits = spans(limits, to_leg, 0.0, float(s[-1]))
    stations = [{"id": sid, "name": gtfs["stops"][sid]["stop_name"], "gtfs_stop_id": gtfs["stops"][sid]["stop_id"] if sid == "SFIA" else mlbr,
                 "s_platform_start": to_leg(plat[sid]["lo"]), "s_platform_end": to_leg(plat[sid]["hi"]),
                 "s_center": to_leg((plat[sid]["lo"] + plat[sid]["hi"]) / 2), "platform_side": "left" if sid == "SFIA" else plat[sid]["side"],  # SFO boards at one island only
                 "osm_platform_ways": plat[sid]["ways"]} for sid in ("MLBR", "SFIA")]
    en = even_track(s, en, stations, [(float(s[k0]), float(s[-1]))])  # the map's corners, as on the rest of the line
    sfo = next(st for st in red["stations"] if st["gtfs_stop_id"].startswith("Y10"))
    stations[1]["gtfs_stop_id"] = sfo["gtfs_stop_id"]

    # Heights: the Red Line's own profile tools up to SFO's stub, then the Red Line's heights, eased in.
    b = {"frame": frame, "osm": osm}
    sources = {}
    u_red = np.interp(s_red, rp[:, 0], rp[:, 3])
    u = rf.part_profile(b, s, en, kinds, stations[:1], float(u_red[0]), True, sources)
    u_tail = np.r_[np.full(k0, u_red[0]), u_red]
    w = rf.smoothstep((s - (s[k0] - EASE_M)) / EASE_M)
    u = u * (1 - w) + u_tail * w
    # The lidar's heights round SFO, read in the arclength in_red_s gives the leg, and no breaks in the slope.
    in_red = s + 2 * rp[0, 0] - s_red[0] - s[k0]
    u = even_heights(s, np.r_[at_sfo("leg", in_red, u)[:k0], u_red], stations, [(float(s[k0]), float(s[-1]))])
    sources["SFIA"] = f"centerline_red.json's own height at SFO, the same track ({sfo['elevation_source']})"
    run_s, dwell_s, n_trips = run_time(str(bc.DATA / "gtfs" / "google_transit.zip"))
    return {"red": red, "frame": frame, "s": s, "en": en, "u": u, "k0": k0, "kinds": kinds, "limits": limits,
            "stations": stations, "sources": sources, "s_red": s_red, "run_s": run_s, "dwell_s": dwell_s, "n_trips": n_trips, "sfo": sfo}


def check(b: dict, out: dict) -> None:
    pts = np.array(out["points"])
    s, en, u = pts[:, 0], pts[:, 1:3], pts[:, 3]
    step = np.hypot(*np.diff(en, axis=0).T)
    assert np.allclose(np.diff(s), bc.SPACING_M) and step.min() > 1.9 and step.max() < 2.1, "the leg jumps or stalls"
    c = out["continues"]
    linear = c["red_s_at_shared_from"] - (b["s"][b["k0"]:] - c["shared_from_s"])
    assert np.abs(linear - b["s_red"]).max() < 1.0, "the shared stub's red s is not the simple mapping"
    r_min, i_min = bc.min_radius(en)
    grade = np.abs(np.gradient(u, s))
    bc.log(f"  {len(s)} points, {s[-1]:.0f} m; min radius {r_min:.0f} m at s {s[i_min]:.0f}; steepest grade "
           f"{100 * grade.max():.2f} % at s {s[grade.argmax()]:.0f}; shared with centerline_red.json from s {s[b['k0']]:.0f}")
    assert r_min > 100 and grade.max() < 0.045
    for st in out["stations"]:
        assert 150 < st["s_platform_end"] - st["s_platform_start"] < 260, f"{st['name']} platform is odd"
    # The SFO stop of this leg is the same place as centerline_red.json's SFO platform (reversed).
    red_sfo = b["sfo"]
    rp = np.array(b["red"]["points"][:400])
    far_end = np.array([np.interp(red_sfo["s_platform_start"], rp[:, 0], rp[:, c]) for c in (1, 2)])
    leg_stop = np.array([np.interp(out["stations"][1]["s_platform_end"], s, en[:, c]) for c in (0, 1)])
    gap = float(np.linalg.norm(leg_stop - far_end))
    bc.log(f"  this leg's SFO stop mark lies {gap:.2f} m from centerline_red.json's SFO platform start (its bumper end)")
    assert gap < 15.0, "the two SFO platforms do not line up"
    seg = out["segments"]
    assert seg[0]["s0"] == 0 and abs(seg[-1]["s1"] - s[-1]) < 1e-6 and all(a["s1"] == c["s0"] for a, c in zip(seg, seg[1:]))


def in_red_s(out: dict, fold: float, red_sfo: dict) -> None:
    """Shift the leg's arclength so it runs on into centerline_red.json's: the leg ends where that
    one starts (fold, SFO's bumper), and on the shared stub a point at leg s lies at red s 2 fold - s.
    The sim chains the two at the fold (the train reverses there) and the leg's models share the
    Red Line's arclength, as the Red Line's own negative s south of Balboa Park does."""
    c = out["continues"]
    shift = 2 * fold - c.pop("red_s_at_shared_from") - c["shared_from_s"]
    move = lambda x: round(x + shift, 2)  # noqa: E731
    out["points"] = [[move(p[0]), *p[1:]] for p in out["points"] if p[0] + shift <= fold]
    for st in out["stations"]:
        for k in ("s_center", "s_platform_start", "s_platform_end"):
            st[k] = move(st[k])
    for key in ("segments", "speed_limits"):
        out[key] = [r | {"s0": move(r["s0"]), "s1": move(r["s1"])} for r in out[key] if r["s0"] + shift < fold]
        out[key][-1]["s1"] = out["points"][-1][0]
    c["shared_from_s"] = move(c["shared_from_s"])
    # SFO is the same platform as centerline_red.json's, run the other way: take its marks, mirrored at
    # the fold, so the train turned round there stands on the Red Line's own SFO stop (each line's
    # smoothing ends its stub a little differently, about 1.5 m apart).
    sfo = next(st for st in out["stations"] if st["gtfs_stop_id"] == red_sfo["gtfs_stop_id"])
    for k, red_k in (("s_platform_start", "s_platform_end"), ("s_center", "s_center"), ("s_platform_end", "s_platform_start")):
        sfo[k] = round(2 * fold - red_sfo[red_k], 2)
    c |= {"fold_s": fold, "note": f"the train reverses at SFO: a point at s here (past shared_from_s) is at s 2 fold_s - s on "
                                  f"centerline_red.json, so after the stop the train's new front is its old back, mirrored at fold_s"}
    assert abs(out["points"][-1][0] - fold) < 2 * bc.SPACING_M


def write_piers(out: dict, frame: bc.Frame) -> None:
    """Piers under the leg's own aerial (the wye's south leg, one track, so one column under it), as
    red_line_open.py places the Red Line's. Past shared_from_s the Red Line's own aerial carries it."""
    end = out["continues"]["shared_from_s"]
    own = {"points": out["points"], "segments": [g | {"s1": min(g["s1"], end)} for g in out["segments"] if g["s0"] < end]}
    rows = rlo.piers(own, np.zeros(len(out["points"])), frame, wye=False)
    PIERS.write_text(json.dumps({"span_m": rlo.SPAN_M, "source": "pipeline/build_red_millbrae.py via red_line_open.piers; "
                                 "ground: USGS 3DEP bare earth", "piers": rows}, indent=1))
    bc.log(f"wrote {PIERS} ({len(rows)} piers)")


def main() -> None:
    b = build()
    red = b["red"]
    row = lambda *a: [round(float(a[0]), 2), round(float(a[1]), 3), round(float(a[2]), 3), round(float(a[3]), 3)]
    out = {
        "origin": red["origin"],
        "direction": "Millbrae -> SFO Airport, the first leg of every Red-N trip: north from Millbrae, west into SFO's stub on the wye's south leg",
        "spacing_m": bc.SPACING_M,
        "vertical_profile": ("As centerline_red.json's new track (USGS 3DEP ground on open track, ground plus the ASSUMED 6.7 m aerial "
                             "structure on aerial track, held to 4 percent, smoothed), eased over 200 m onto centerline_red.json's own "
                             "heights where this leg runs on the same track in SFO's stub."),
        "gauge_m": red["gauge_m"],
        "points": [row(*a) for a in zip(b["s"], *b["en"].T, b["u"])],
        "stations": [{"name": st["name"], "gtfs_stop_id": st["gtfs_stop_id"], "s_center": round(st["s_center"], 2),
                      "s_platform_start": round(st["s_platform_start"], 2), "s_platform_end": round(st["s_platform_end"], 2),
                      "platform_side": st["platform_side"], "elevation_source": b["sources"][st["id"]]} for st in b["stations"]],
        "segments": [{"s0": round(r["s0"], 2), "s1": round(r["s1"], 2), "kind": r["value"], "osm_way_ids": r["ways"]} for r in b["kinds"]],
        "speed_limits": [{"s0": round(r["s0"], 2), "s1": round(r["s1"], 2), "kmh": r["value"] or bc.DEFAULT_KMH,
                          "source": "osm" if r["value"] else "default"} for r in b["limits"]],
        "scheduled_run_times_s": [{"from": "Millbrae", "to": "San Francisco International Airport", "seconds": b["run_s"]}],
        "continues": {"route": "red", "centerline": "centerline_red.json", "at_station": "San Francisco International Airport",
                      "reverse": True, "scheduled_dwell_s": b["dwell_s"],
                      "shared_from_s": round(float(b["s"][b["k0"]]), 2), "red_s_at_shared_from": round(float(b["s_red"][0]), 2)},
        "sources": {"osm_route_relation": br.OSM_RELATION, "gtfs_route": f"{br.GTFS_ROUTE} (Red-N), {b['n_trips']} trips Millbrae to SFO",
                    "base_route": "centerline_red.json's first points, reversed, on SFO's stub"},
    }
    out["segments"][-1]["s1"] = out["points"][-1][0]
    out["speed_limits"][-1]["s1"] = out["points"][-1][0]
    check(b, out)
    in_red_s(out, float(red["points"][0][0]), b["sfo"])
    out["speed_limits"] = bc.with_derived(out["speed_limits"], bc.DERIVED_MPH["red_millbrae"])
    if "--check" in sys.argv:
        return
    OUT.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
    write_piers(out, b["frame"])
    bc.log(f"wrote {OUT} ({len(out['points'])} points); Millbrae to SFO {b['run_s']} s, reversal dwell {b['dwell_s']} s")
    for st in out["stations"]:
        bc.log(f"  {st['name']:36s} s {st['s_platform_start']:7.1f} {st['s_platform_end']:7.1f} {st['platform_side']:5s} {st['elevation_source'][:60]}")
    for seg in out["segments"]:
        bc.log(f"  segment {seg['s0']:7.1f} {seg['s1']:7.1f} {seg['kind']}")


if __name__ == "__main__":
    main()
