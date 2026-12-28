"""Second half of pipeline/build_red_line.py: section kinds and speed limits, the vertical
profile of the new track, the checks, and writing assets/sf/centerline_red.json.

Not run on its own; build_red_line.py calls main() with what it built. Split out only to keep
both files short enough to read. San Bruno's stretch is moved to where the lidar sees it as it is
written (pipeline/red_line_san_bruno.py, data/red_line/san_bruno.json).
"""
import json
import sys

import numpy as np

import build_centerline as bc
from alignment import even_heights, even_track
from build_red_line import AERIAL_M, BASE, DEFAULT_LEVELS, MAX_GRADE, OUT, BLEND_M, smoothstep
from red_line_decks import on_decks
from red_line_san_bruno import PLATFORM_SOURCE, PROFILE_NOTE, moved
from red_line_sfo import at_sfo

OSM_RELATION_NAME = "BART Red Line: Millbrae => SFO Airport => Richmond"
UNDERPASS_M = 200.0  # covered stretches shorter than this are road underpasses (blender/build_red_tunnels.py SHORT_TUNNEL_M)
# Rail to the deck over an underpass: the kit's box roof (4.45 m, blender/tunnel_common.py BOX_TOP)
# plus about a metre of slab and deck. ASSUMED: no clearance drawing of these underpasses was found.
UNDERPASS_COVER_M = 5.5
# Where that hold applies: the underpasses whose deck was found inside the box (a Blender ray up from
# the rail): the SR-24 ramps near MacArthur (deck 3.9 m over the rail at s 25850) and
# I-80 near Richmond (2.5 m at s 39140). The other short covered stretches clear their decks.
UNDERPASS_SPANS = [(25600.0, 25950.0), (38900.0, 39400.0)]


def route_spans(b: dict, rows: list[tuple], base_rows: list[dict], value_key: str) -> list[dict]:
    """Spans of the new parts (rows are (s0, s1, value, way) on the smoothed Red Line) clipped
    to the south and north parts and mapped to route arclength, around the old route's own spans."""
    L0, j0, j1 = b["base"]["points"][-1][0], b["s_join0"], b["s_join1"]
    s_first, s_last = float(b["s_south"][0]), float(b["s_north"][-1])
    pieces = []
    for a, c, value, way in rows:
        if a < j0:
            pieces.append((max(a - j0, s_first), min(c, j0) - j0, value, way))
        if c > j1:
            pieces.append((L0 + max(a, j1) - j1, min(L0 + c - j1, s_last), value, way))
    pieces = sorted(p for p in pieces if p[1] > p[0])
    old = [(r["s0"], r["s1"], r[value_key], r.get("osm_way_ids", [])) for r in base_rows]
    out = []
    for s0, s1, value, ways in [*[p for p in pieces if p[1] <= 0], *old, *[p for p in pieces if p[0] >= L0]]:
        ways = ways if isinstance(ways, list) else [ways]
        if out and out[-1]["value"] == value and abs(out[-1]["s1"] - s0) < 1.0:
            out[-1]["s1"] = s1
            out[-1]["ways"] += ways
        else:
            if out:  # close small gaps between ways' end nodes so the spans tile the track
                out[-1]["s1"] = s0
            out.append({"s0": s0, "s1": s1, "value": value, "ways": list(ways)})
    out[0]["s0"], out[-1]["s1"] = s_first, s_last
    return out


def station_depth(b: dict, st: dict) -> tuple[float, str]:
    """Platform depth below the street from the OSM level tag, else DEFAULT_LEVELS (an estimate)."""
    levels = {abs(int(lv)) for w in st["osm_platform_ways"]
              if (lv := b["osm"]["way"][w].get("tags", {}).get("level", "")).lstrip("-").isdigit() and int(lv) < 0}
    n = max(levels) if levels else DEFAULT_LEVELS
    why = f"OSM level=-{n}" if levels else f"no OSM level tag, {DEFAULT_LEVELS} levels assumed"
    return n * bc.LEVEL_DEPTH_M, f"ESTIMATE: {why} times {bc.LEVEL_DEPTH_M:.1f} m per level (Embarcadero's published 54 ft over its 3 levels)"


def part_profile(b: dict, s: np.ndarray, en: np.ndarray, kinds: list[dict], stations: list[dict], u_joint: float,
                 joint_at_end: bool, sources: dict) -> np.ndarray:
    """Top of rail along one new part. The end touching the old route is held at u_joint."""
    step = int(bc.DEM_STEP_M / bc.SPACING_M)
    idx = np.unique(np.r_[np.arange(0, len(s), step), len(s) - 1])
    ground = bc.dem_elevations([tuple(p) for p in b["frame"].lonlat(en[idx])])
    ground5 = np.array([np.median(ground[max(0, i - 2):i + 3]) for i in range(len(idx))])
    kind = np.array([next((k["value"] for k in kinds if k["s0"] <= x <= k["s1"]), "at_grade") for x in s[idx]])
    known = np.full(len(idx), np.nan)
    in_open = np.isin(kind, ["cut", "at_grade"])
    known[in_open] = ground5[in_open]
    aerial = kind == "bridge"
    known[aerial] = ground5[aerial] + AERIAL_M
    for st in stations:
        on = (s[idx] >= st["s_platform_start"]) & (s[idx] <= st["s_platform_end"])
        street = float(np.median(ground5[on]))
        k = set(kind[on])
        if k & {"cut", "at_grade"}:
            known[on] = street
            sources[st["id"]] = f"USGS 3DEP ground {street:.1f} m at the platform (OSM: track at grade or in a cut)"
        elif "bridge" in k:
            known[on] = street + AERIAL_M
            sources[st["id"]] = (f"USGS 3DEP ground {street:.1f} m plus {AERIAL_M:.1f} m: BART's 22 ft aerial transition "
                                 "structure (BART Seismic Retrofit EA 2005), ASSUMED for this aerial station")
        else:
            depth, why = station_depth(b, st)
            known[on] = street - depth
            sources[st["id"]] = f"USGS 3DEP street level {street:.1f} m minus {depth:.1f} m platform depth; {why}"
    known[-1 if joint_at_end else 0] = u_joint

    # Keep tunnels under the surface, worst place first (as build_centerline.vertical_profile does).
    open_s = s[idx][in_open | aerial]
    to_portal = np.array([np.abs(open_s - x).min() if len(open_s) else 1e9 for x in s[idx]])
    ceiling = np.where(kind == "tunnel", ground5 - np.minimum(bc.MIN_SUBWAY_DEPTH_M, bc.PORTAL_RAMP * to_portal), np.inf)
    while True:
        have = ~np.isnan(known)
        coarse = np.interp(s[idx], s[idx][have], known[have])
        worst = int((coarse - ceiling).argmax())
        if coarse[worst] - ceiling[worst] < 0.1:
            break
        known[worst] = ceiling[worst]
    # Short covered stretches are road underpasses (freeway decks over the track). The surface
    # over them is the deck, and the box must pass under it. So the rail is held UNDERPASS_COVER_M
    # under it, and the approaches descend at no more than MAX_GRADE to reach it. Smoothing fills
    # in part of the dip, so the hold is lowered until the smoothed rail clears it.
    under = np.zeros(len(idx), bool)
    for k in kinds:
        if k["value"] == "tunnel" and k["s1"] - k["s0"] < UNDERPASS_M and any(a <= k["s0"] and k["s1"] <= b for a, b in UNDERPASS_SPANS):
            under |= (s[idx] >= k["s0"]) & (s[idx] <= k["s1"])
    target = np.where(under, ground5 - UNDERPASS_COVER_M, np.inf)
    hold = target.copy()
    for _ in range(8):
        u = finish(s, s[idx], np.minimum(coarse, envelope(s[idx], hold)), joint_at_end)
        over = (np.interp(s[idx], s, u) - target)[under]
        if not len(over) or over.max() < 0.1:
            break
        hold[under] -= over.max()
    # Smoothing moves the joint a little; ease it back so the old route's profile meets this one exactly.
    dist = (s[-1] - s) if joint_at_end else (s - s[0])
    return u + (u_joint - u[-1 if joint_at_end else 0]) * smoothstep(1 - dist / BLEND_M)


def envelope(x: np.ndarray, roof: np.ndarray) -> np.ndarray:
    """The highest profile under every roof value that rises from each at no more than MAX_GRADE."""
    held = np.isfinite(roof)
    if not held.any():
        return np.full(len(x), np.inf)
    return np.min(roof[held][None, :] + MAX_GRADE * np.abs(x[:, None] - x[held][None, :]), axis=1)


def finish(s: np.ndarray, x: np.ndarray, coarse: np.ndarray, joint_at_end: bool) -> np.ndarray:
    """Hold the coarse profile (at x) to BART's maximum grade, walking away from the joint so the
    joint value is kept, then resample onto s and smooth."""
    coarse = coarse.copy()
    order = range(len(coarse) - 2, -1, -1) if joint_at_end else range(1, len(coarse))
    prev = (lambda i: i + 1) if joint_at_end else (lambda i: i - 1)
    for i in order:
        limit = MAX_GRADE * abs(x[i] - x[prev(i)])
        coarse[i] = np.clip(coarse[i], coarse[prev(i)] - limit, coarse[prev(i)] + limit)
    return bc.gauss(np.interp(s, x, coarse), bc.PROFILE_SIGMA_M / bc.SPACING_M)


def check(b: dict, out: dict) -> None:
    bc.log("\nself-check")
    lim = out["speed_limits"]
    assert all(r["s1"] - r["s0"] >= bc.MIN_SPAN_M for r in lim), "a speed span is shorter than MIN_SPAN_M"
    assert all(a["s1"] == c["s0"] for a, c in zip(lim, lim[1:])), "speed spans do not tile"
    pts = np.array(out["points"])
    s, en, u = pts[:, 0], pts[:, 1:3], pts[:, 3]
    step = np.hypot(*np.diff(en, axis=0).T)
    bc.log(f"  {len(s)} points, s {s[0]:.0f} to {s[-1]:.0f}; step {step.min():.3f} to {step.max():.3f} m; "
           f"the old route lies within {b['overlap_m']:.2f} m of the Red Line's OSM track")
    assert np.allclose(np.diff(s), bc.SPACING_M), "arclength is not on a 2 m step"
    assert step.min() > 1.9 and step.max() < 2.1, "the line jumps or stalls (a bad joint)"
    base = json.loads(BASE.read_text())
    k = int(np.where(s == 0)[0][0])
    assert out["points"][k:k + len(base["points"])] == base["points"], "the old route's points are not kept exactly"
    names = [st["name"] for st in out["stations"]]
    n_south = sum(st["s_center"] < 0 for st in out["stations"])
    assert out["stations"][n_south:n_south + len(base["stations"])] == base["stations"], "the old route's stations changed"
    centres = [st["s_center"] for st in out["stations"]]
    assert centres == sorted(centres) and s[0] < centres[0] and centres[-1] < s[-1], "stations out of order"
    for st in out["stations"]:
        length = st["s_platform_end"] - st["s_platform_start"]
        assert 150 < length < 260, f"{st['name']} platform is {length:.0f} m long"
    bc.log(f"  {len(names)} stations in order: {', '.join(names)}")
    r_min, i_min = bc.min_radius(en)
    bc.log(f"  minimum curve radius {r_min:.0f} m at s = {s[i_min]:.0f} m")
    assert r_min > 100, "a curve under 100 m radius is not plausible for BART main line"
    grade = np.abs(np.gradient(u, s))
    bc.log(f"  elevation {u.min():.1f} to {u.max():.1f} m, steepest grade {100 * grade.max():.2f} % at s = {s[grade.argmax()]:.0f} m")
    assert grade.max() < 0.045, "grade over 4.5 percent"
    seg = out["segments"]
    assert seg[0]["s0"] == s[0] and seg[-1]["s1"] == s[-1] and all(a["s1"] == c["s0"] for a, c in zip(seg, seg[1:])), "segments do not tile"
    # Length against BART's own route shape, station to station.
    shape = b["frame"].en(b["gtfs"]["shape_ll"])
    shape_s = bc.arclength(shape)
    ends = [b["gtfs"]["stops"][k] for k in ("SFIA", "RICH")]
    on = [bc.project(shape, shape_s, b["frame"].en([float(st["stop_lat"]), float(st["stop_lon"])])[0])[0] for st in ends]
    ours = out["stations"][-1]["s_center"] - out["stations"][0]["s_center"]
    bc.log(f"  SFO to Richmond: {ours:.0f} m between platform centres, GTFS shape {abs(on[1] - on[0]):.0f} m")
    assert abs(ours / abs(on[1] - on[0]) - 1) < 0.03, "length disagrees with BART's route shape by over 3 percent"
    bc.log("  all checks passed\n")


def main(b: dict, write: bool = True) -> dict:
    base = b["base"]
    L0 = base["points"][-1][0]
    kinds = route_spans(b, b["kinds"], base["segments"], "kind")
    limits = route_spans(b, b["limits"], [{**r, "kmh": r["kmh"] if r["source"] == "osm" else None} for r in base["speed_limits"]], "kmh")
    south = [st for st in b["stations"] if st["s_center"] < 0]
    north = [st for st in b["stations"] if st["s_center"] > L0]
    sources = {}
    from_lidar = {"San Bruno": PLATFORM_SOURCE}
    # The map's points show as wobbles in the curves; even them out. The old route in between stays.
    old = np.array(base["points"])
    whole = even_track(np.r_[b["s_south"], old[:, 0], b["s_north"]], np.vstack([b["en_s"], old[:, 1:3], b["en_n"]]), b["stations"], [(0.0, L0)])
    en_s, en_n = whole[:len(b["en_s"])], whole[-len(b["en_n"]):]
    # Each part ends one point short of the old route, so its slope carries on over that step.
    u_first, u_last = 2 * old[0, 3] - old[1, 3], 2 * old[-1, 3] - old[-2, 3]
    u_s = on_decks(b["s_south"], part_profile(b, b["s_south"], en_s, kinds, south, u_first, True, sources))
    u_s = at_sfo("red", b["s_south"], u_s)
    u_n = on_decks(b["s_north"], part_profile(b, b["s_north"], en_n, kinds, north, u_last, False, sources))
    heights = even_heights(np.r_[b["s_south"], old[:, 0], b["s_north"]], np.r_[u_s, old[:, 3], u_n], b["stations"], [(0.0, L0)])
    u_s, u_n = heights[:len(u_s)], bc.rail_heights(b["s_north"], heights[-len(u_n):])
    row = lambda s, e, n, u: [round(float(s), 2), round(float(e), 3), round(float(n), 3), round(float(u), 3)]
    new_st = lambda st: {"name": st["name"], "gtfs_stop_id": st["gtfs_stop_id"], "s_center": round(st["s_center"], 2),
                         "s_platform_start": round(st["s_platform_start"], 2), "s_platform_end": round(st["s_platform_end"], 2),
                         "platform_side": st["platform_side"], "elevation_source": from_lidar.get(st["name"], sources[st["id"]])}
    stops, run_s = b["gtfs"]["stops"], b["gtfs"]["run_s"]
    order = b["gtfs"]["order"]
    out = {
        "origin": base["origin"],
        "direction": "SFO Airport -> Richmond, the Red Line's Richmond-bound track (Balboa Park to West Oakland is the west-oakland route, unchanged)",
        "spacing_m": bc.SPACING_M,
        "vertical_profile": base["vertical_profile"] + (
            " South of s 0 and past the West Oakland route's end (the Red Line's new track): USGS 3DEP ground on open track, "
            f"ground plus {AERIAL_M:.1f} m on aerial track (ASSUMED, BART's 22 ft aerial transition structure), street level minus an "
            "estimated platform depth at subway stations with straight grades between, kept under the surface, held to "
            f"{100 * MAX_GRADE:.0f} percent, smoothed with a {bc.PROFILE_SIGMA_M:.0f} m Gaussian and eased onto the old route at each end." + PROFILE_NOTE
            + " s 22950 to 23840, past 19th Street to MacArthur (pipeline/red_line_incline.py): from the tunnel mouth at s 23417 on measured in the USGS 3DEP lidar, in the tunnel before it ASSUMED; its vertical curves are not checked against a BART figure."),
        "gauge_m": base["gauge_m"],
        "points": moved([row(*a) for a in zip(b["s_south"], *en_s.T, u_s)]) + base["points"]
                  + [row(*a) for a in zip(b["s_north"], *en_n.T, u_n)],
        "stations": [new_st(st) for st in south] + base["stations"] + [new_st(st) for st in north],
        "segments": [{"s0": round(r["s0"], 2), "s1": round(r["s1"], 2), "kind": r["value"], "osm_way_ids": r["ways"]} for r in kinds],
        "speed_limits": bc.merge_short(bc.with_derived([{"s0": round(r["s0"], 2), "s1": round(r["s1"], 2), "kmh": r["value"] or bc.DEFAULT_KMH,
                                                         "source": "osm" if r["value"] else "default"} for r in limits], bc.DERIVED_MPH["red"])),
        "scheduled_run_times_s": [{"from": stops[a]["stop_name"], "to": stops[c]["stop_name"], "seconds": run_s[a]}
                                  for a, c in zip(order, order[1:])],
        "sources": {**base["sources"], "gtfs_route": "8 (Red-N)", "osm_route_relation": 2851613,
                    "osm_route_relation_name": OSM_RELATION_NAME, "osm_fetched_by_box": b["osm"]["fetched_by_box"],
                    "base_route": "centerline_west_oakland.json, kept exactly from s 0"},
    }
    check(b, out)
    if OUT.exists() and "--move-stations" not in sys.argv:  # a profile change must not move any station or stop mark
        old = [(st["name"], st["s_platform_start"], st["s_platform_end"]) for st in json.loads(OUT.read_text())["stations"]]
        new = [(st["name"], st["s_platform_start"], st["s_platform_end"]) for st in out["stations"]]
        assert old == new, f"stations moved: {[(a, c) for a, c in zip(old, new) if a != c]} (pass --move-stations if meant)"
    if not write:
        return out
    OUT.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
    bc.log(f"wrote {OUT} ({OUT.stat().st_size / 1e3:.0f} kB, {len(out['points'])} points)")
    for st in out["stations"]:
        bc.log(f"  {st['name']:34s} s {st['s_platform_start']:9.1f} {st['s_platform_end']:9.1f}  {st['platform_side']:5s}  {st['elevation_source'][:70]}")
    for seg in out["segments"]:
        bc.log(f"  segment {seg['s0']:9.1f} {seg['s1']:9.1f} {seg['kind']}")
    return out
