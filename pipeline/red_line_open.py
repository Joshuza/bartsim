# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy"]
# ///
"""The Red Line's other track and its aerial piers, for the models of the open-air track south
of Balboa Park and north of West Oakland.

1. The other track (the SFO-bound one, beside the Richmond-bound track the player drives) as a
   centerline, assets/sf/centerline_red_other.json, in the format of centerline_other.json:
     points  [s, east, north, up, s_main], s_main being the player's arclength beside the point.
             Its own s runs in its own direction of travel, Richmond first.
     rails_elsewhere  the stretches blender/build_track.py leaves out: Balboa Park to West
             Oakland (the San Francisco and West Oakland models already lay it), SFO's
             platforms and where the tracks cross. In the tunnels it runs in its own bore or
             box (blender/build_red_tunnels.py), where the Red Line toward Millbrae drives it.
   Where it lies: OpenStreetMap's other Red Line relation, "BART Red Line: Richmond => SFO
   Airport => Millbrae" (2851612), measured sideways from the player's track every 2 m and
   smoothed with the same 25 m Gaussian as the centerline, and held at least BOX_SPACING_M in
   the Peninsula's box tunnels, at least AERIAL_SPACING_M on aerial track, where the 2025 Cab Cam (video yYVpPqd66FA, frame f0805) shows a gap between the
   two tracks' girders, and at least other_track.MIN_BORE_TRACKS_M in the steel bores, where each
   track has its own bore (video s 282 to 396 show one round bore round the train). Top of rail is the player's track's
   height beside it (as centerline_other.json does: OSM has no heights). Near the old route it
   eases onto the old models' other track over EASE_M.

2. The aerial piers, data/red_line/aerial_piers.json: one single-column pier every SPAN_M along
   each new bridge stretch, standing between the two tracks, with the USGS 3DEP bare-earth
   height under it. blender/build_red_aerial.py builds the girders and piers from these.

Run:  uv run pipeline/red_line_open.py
Reads assets/sf/centerline_red.json and centerline_other.json, the cached OSM boxes of
build_red_line.py and the 3DEP sample cache (data/elevation; new points are fetched), and
data/red_line/southbound_heights.json, where the southbound rail leaves our height (SFO, Oakland).
San Bruno's stretch is put back on the map for the work and moved to the lidar's place at the end
(pipeline/red_line_san_bruno.py, data/red_line/san_bruno.json).
Run pipeline/piers_off_streets.py --write after it, or the columns stand in the roads again.
Ends with assert-based checks and only then writes.
"""
import json

import numpy as np
from scipy.spatial import cKDTree

import build_centerline as bc
import build_red_line as brl
import red_line_stations as rls
from alignment import bend, even_heights, even_track
from build_reverse_lines import DROP_S, FLY_LANDS_S, FLY_S, FLY_WAY, OAKLAND_PORTALS, PLATFORM_SIDE, STATION_TRACK_M, XO_S, fly_rise, level_drop, other_segments
from other_track import MIN_BORE_TRACKS_M
from red_line_decks import MAX_GRADE
from red_line_san_bruno import moved, put_back
from red_line_sfo import LOW_TO_S, RAISED

RED = bc.ROOT / "assets" / "sf" / "centerline_red.json"
OLD_OTHER = bc.ROOT / "assets" / "sf" / "centerline_other.json"
OUT = bc.ROOT / "assets" / "sf" / "centerline_red_other.json"
RICHMOND_END_S = 42034.45  # the other track is drawn up to here (blender/build_red_line_track.sh OTHER_PIECES)
PIERS = bc.DATA / "red_line" / "aerial_piers.json"
SFO_GROUND = bc.DATA / "red_line" / "sfo_column_ground.json"  # [arclength, ground height] under the SFO wye's columns, from USGS 3DEP
OTHER_RELATION = 2851612  # "BART Red Line: Richmond => SFO Airport => Millbrae"
OLD_START, OLD_END = 0.0, 20068.0  # the West Oakland route's stretch of the Red Line
WEST_OAKLAND_OTHER_M = 4.3  # blender/build_west_oakland.py OTHER: the other track there, from OSM
# In the Peninsula's boxes a wall stands between the tracks, 2.85 m from ours (blender/tunnel_layout.py
# twin_opening). The other side needs a car's half width over its doors with them open, 1.68 m, the
# 5 cm gap and 6 cm of swing on the curves there (blender/tunnel_clearance.py), and 6 cm to spare.
BOX_SPACING_M = 4.7
AERIAL_SPACING_M = 4.7  # two girders 4.44 m wide (blender/build_red_aerial.py) with a gap between [CABCAM]
STATION_MARGIN_M, STATION_RAMP_M = 20.0, 150.0  # as other_track.py: held past each platform end, then eased back
CROSS_PAD_M = 50.0  # left out either side of a crossing
SHORT_TUNNEL_M = 200.0  # shorter covered stretches are road underpasses in one box (blender/build_red_tunnels.py)
EASE_M = 300.0  # the other track eases onto the old models' over this much track
NEAR_M = (3.0, 17.0)  # a point of the other relation this far sideways is the other track (MacArthur and Daly City put it 15 m off, across a platform; nearer is the stacked subway in downtown Oakland or SFO's merging tracks)
# Except at MacArthur, where southbound Red runs on the outer track 28.8 m off: there up to FAR_M.
# Elsewhere a point that far is a leg of the SFO wye's flyover, not the other track.
FAR_M, FAR_SPANS = 30.0, [(24400.0, 25700.0)]
SPAN_M = 25.0  # ASSUMED pier spacing, as build_west_oakland.py (no published BART span found)
MIN_CLEAR_M = 3.0  # a pier only where the girder's underside stands this far above the ground
GIRDER_UNDER_M = 2.1  # girder underside below top of rail (blender/build_red_aerial.py)
FLY_PIER_CLEAR_M = 4.2  # the flyover's own column only this far from ours: its cap, 3.3 m under its rail, clears our train


def sideways(line: np.ndarray, s: np.ndarray, pts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(s, metres left) of each point beside the line, through the nearest line point's tangent."""
    tangent = np.gradient(line, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    _, i = cKDTree(line).query(pts)
    rel = pts - line[i]
    along = (rel * tangent[i]).sum(1)
    left = tangent[i, 0] * rel[:, 1] - tangent[i, 1] * rel[:, 0]
    return s[i] + along, left


def other_points(osm: dict, frame: bc.Frame) -> np.ndarray:
    """The other relation's track ways, densified to a point every metre (east, north)."""
    rel = osm["relation"][OTHER_RELATION]
    out = []
    for m in rel["members"]:
        way = osm["way"].get(m["ref"]) if m["type"] == "way" else None
        if not way or way["tags"].get("railway") != "subway":
            continue
        en = frame.en([(osm["node"][n]["lat"], osm["node"][n]["lon"]) for n in way["nodes"]])
        ws = bc.arclength(en)
        if ws[-1] > 0:
            out.append(bc.resample(en, np.arange(0, ws[-1], 1.0), ws))
    return np.vstack(out)


def offsets(red: dict, osm: dict, frame: bc.Frame) -> tuple[np.ndarray, list[tuple[float, float]]]:
    """Metres left of the player's track to the other track, at every centerline point, and the
    stretches where it crosses from one side to the other (found before the aerial widening)."""
    pts = np.array(red["points"])
    s, line = pts[:, 0], pts[:, 1:3]
    hit_s, hit_l = sideways(line, s, other_points(osm, frame))
    far_ok = np.any([(hit_s > a) & (hit_s < b) for a, b in FAR_SPANS], axis=0)
    keep = (np.abs(hit_l) > NEAR_M[0]) & (np.abs(hit_l) < np.where(far_ok, FAR_M, NEAR_M[1]))
    bins = np.round((hit_s[keep] - s[0]) / bc.SPACING_M).astype(int)
    known = np.full(len(s), np.nan)
    for b in np.unique(bins[(bins >= 0) & (bins < len(s))]):
        known[b] = np.median(hit_l[keep][bins == b])
    have = ~np.isnan(known)
    bc.log(f"other track: OSM relation {OTHER_RELATION} seen beside {have.mean():.0%} of the route")
    off = bc.gauss(np.interp(s, s[have], known[have]), bc.SMOOTH_SIGMA_M / bc.SPACING_M)
    # Ease onto what the old models use at each joint: centerline_other.json at s 0 and West Oakland's 4.3 m.
    old = np.array(json.loads(OLD_OTHER.read_text())["points"])
    at0 = sideways(line, s, old[old[:, 4].argmin(), 1:3][None])[1][0]
    for joint, value, side in ((OLD_START, at0, -1), (OLD_END, WEST_OAKLAND_OTHER_M, 1)):
        w = brl.smoothstep(np.clip(1 - side * (s - joint) / EASE_M, 0, 1)) * (side * (s - joint) >= 0)  # its own side only
        off = off * (1 - w) + value * w
    crossed = crossings(s, off)
    # In the Oakland and Berkeley subways' steel bores (blender/build_red_tunnels.py kit_at) each
    # track has its own bore, so the tracks are at least MIN_BORE_TRACKS_M apart there, as in San
    # Francisco; OSM draws them about 5 m apart. On aerial track each track has its own girder
    # [CABCAM], so the tracks are at least AERIAL_SPACING_M apart; OSM draws some closer. In the
    # Peninsula's boxes the wall between them needs BOX_SPACING_M (OSM: 4.44 m at s -5540). All are
    # widened smoothly past the stretch's ends, and not where the tracks cross (there the sign of
    # the offset flips, and widening it made the 9.6 m side steps at the SFO wye).
    away = away_from(s, crossed)
    away *= brl.smoothstep(np.maximum(OLD_START - s, s - OLD_END) / EASE_M)  # onto the old models' spacing at the joints
    # The bores' wider step is eased over twice the smoothing, without a kink, so the line through
    # the portal bends no tighter than OSM's (a car's swing stays clear of the bore).
    for kinds, need, sigma in (({"bored"}, MIN_BORE_TRACKS_M, 2 * bc.SMOOTH_SIGMA_M), ({"bridge"}, AERIAL_SPACING_M, None), ({"boxed"}, BOX_SPACING_M, None)):
        mask = np.zeros(len(s))
        for g in red["segments"]:
            two_level = g["s0"] < OAKLAND_PORTALS[1] and OAKLAND_PORTALS[0] < g["s1"]  # there it runs under ours, OSM's offset kept
            kind = "bored" if g["kind"] == "tunnel" and g["s1"] > OLD_END and g["s1"] - g["s0"] >= SHORT_TUNNEL_M and not two_level else g["kind"]
            if kind == "tunnel" and g["s1"] <= OLD_START and g["s1"] - g["s0"] >= SHORT_TUNNEL_M:
                kind = "boxed"
            if kind in kinds:
                mask[(s >= g["s0"]) & (s <= g["s1"])] = 1.0
        if sigma:
            w = brl.smoothstep(bc.gauss(mask, sigma / bc.SPACING_M) * 2) * away
        else:
            w = np.clip(bc.gauss(mask, bc.SMOOTH_SIGMA_M / bc.SPACING_M) * 2, 0, 1) * away
        off = off + w * np.sign(off) * np.maximum(need - np.abs(off), 0)
    off = onto_stations(red, s, off)  # after the widening, so each platform's track is blended in without a kink
    # Along the old models the track is theirs, so this line leaves and meets it in their direction (at s 0 it is
    # 4 degrees off ours); from the Transbay Tube to West Oakland it is never built, only drawn across.
    at, left = sideways(line, s, old[:, 1:3])
    order = np.argsort(at)
    inside = (s >= OLD_START) & (s < OLD_END)
    off[inside] = np.interp(s[inside], np.r_[at[order], OLD_END], np.r_[left[order], WEST_OAKLAND_OTHER_M])
    return evened(red, s, line, wye(s, line, off, osm, frame)), crossed


def wye(s: np.ndarray, line: np.ndarray, off: np.ndarray, osm: dict, frame: bc.Frame) -> np.ndarray:
    """At the SFO wye the other track is OSM's flyover way itself (FLY_S), then the crossover
    onto our track, the middle one (XO_S), and on ours from there into the stub. The
    map's corners and the joins are evened out with the rest of the line (offsets, below)."""
    way = osm["way"][FLY_WAY]
    en = frame.en([(osm["node"][n]["lat"], osm["node"][n]["lon"]) for n in way["nodes"]])
    ws = bc.arclength(en)
    fs, fl = sideways(line, s, bc.resample(en, np.arange(0, ws[-1], 1.0), ws))
    order = np.argsort(fs)
    fly = (s >= FLY_S[0]) & (s <= FLY_S[1])
    out = off.copy()
    out[fly] = np.interp(s[fly], fs[order], fl[order])
    end = float(np.interp(FLY_S[0], fs[order], fl[order]))
    xo = (s >= XO_S[0]) & (s < FLY_S[0])
    out[xo] = end * brl.smoothstep((s[xo] - XO_S[0]) / (FLY_S[0] - XO_S[0]))
    out[s < XO_S[0]] = 0.0
    return out


def evened(red: dict, s: np.ndarray, line: np.ndarray, off: np.ndarray) -> np.ndarray:
    """The offsets of the same track evened into railway curves (alignment.py). On the map's corners the cab
    jerked: the flyover bent there to a radius of 70 m, and is 350 m now. No point
    moves over 0.3 m, and 98 of 100 under 5 cm. It stays on our track in SFO's stub and on the old models'."""
    tangent = np.gradient(line, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    raw = line + off[:, None] * np.column_stack([-tangent[:, 1], tangent[:, 0]])
    en = even_track(s, raw, red["stations"], [(s[0], XO_S[0]), (OLD_START, OLD_END)])
    return off + np.einsum("ij,ij->i", en - raw, np.column_stack([-tangent[:, 1], tangent[:, 0]]))


def away_from(s: np.ndarray, crossed: list[tuple[float, float]]) -> np.ndarray:
    """1 outside the crossing stretches, easing to 0 over their padding (CROSS_PAD_M round the
    points where the tracks are nearer than NEAR_M[0]), so 0 wherever the tracks cross."""
    k = np.ones(len(s))
    for a, b in crossed:
        inside = (s > a) & (s < b)
        k[inside] = 1 - brl.smoothstep(np.minimum(s[inside] - a, b - s[inside]) / CROSS_PAD_M)
    return k


def onto_stations(red: dict, s: np.ndarray, off: np.ndarray) -> np.ndarray:
    """Along each platform (plus STATION_MARGIN_M) the other track runs where the station's layout
    puts it (red_line_stations.py other_m), easing back to OSM over STATION_RAMP_M, as
    other_track.py does for San Francisco's stations."""
    tunnels = [(g["s0"], g["s1"]) for g in red["segments"] if g["kind"] == "tunnel"]
    for st in red["stations"]:
        want = rls.STATIONS.get(st["name"], {}).get("other_m")
        mid = int(np.abs(s - st["s_center"]).argmin())
        if want is None and any(a <= st["s_center"] <= b for a, b in tunnels) and np.sign(off[mid]) == np.sign(STATION_TRACK_M.get(st["name"], 0)):
            # The station model's other track, which the Red Line toward Millbrae drives. Not at 12th
            # and 19th St, where OSM has the other track on our right, a level down.
            want = STATION_TRACK_M[st["name"]]
        if want is None:
            continue
        a, b = st["s_platform_start"] - STATION_MARGIN_M, st["s_platform_end"] + STATION_MARGIN_M
        k = np.clip(1 - np.maximum(np.maximum(a - s, s - b), 0) / STATION_RAMP_M, 0, 1)
        w = k * k * (3 - 2 * k)
        bc.log(f"  {st['name']}: OSM puts the other track {off[mid]:.1f} m left, the station {want:.1f} m")
        off = off * (1 - w) + want * w
    return off


def crossings(s: np.ndarray, off: np.ndarray) -> list[tuple[float, float]]:
    """Stretches where the smoothed other track comes nearer than NEAR_M[0]: there it crosses
    from one side of ours to the other (at the SFO wye and in downtown Oakland's stacked subway),
    padded by CROSS_PAD_M and merged."""
    near = (np.abs(off) < NEAR_M[0]) & ((s < OLD_START) | (s > OLD_END))
    out: list[tuple[float, float]] = []
    for i in np.flatnonzero(near):
        a, b = float(s[i]) - CROSS_PAD_M, float(s[i]) + CROSS_PAD_M
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return out


def other_centerline(red: dict, off: np.ndarray, crossed: list[tuple[float, float]]) -> dict:
    pts = np.array(red["points"])
    s, line = pts[:, 0], pts[:, 1:3]
    tangent = np.gradient(line, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    en = line + off[:, None] * np.column_stack([-tangent[:, 1], tangent[:, 0]])
    raw = pts[:, 3] - level_drop(s) + fly_rise(s, pts[:, 3])
    u = even_heights(s, raw, red["stations"], [(s[0], XO_S[0]), (OLD_START, OLD_END)])
    # The flyover's old heights and Oakland's slopes are smooth already and stay to the millimetre.
    for lo, hi in [DROP_S] + ([] if RAISED else [(XO_S[0], LOW_TO_S)]):
        u = np.where((s >= lo) & (s <= hi), raw, u)
    en, u, s_main = en[::-1], u[::-1], s[::-1]  # its own direction: Richmond to SFO; Oakland's lower level
    own = bc.arclength(en)
    to_own = lambda x: float(np.interp(-x, -s_main, own))  # noqa: E731  (s_main falls along own s)
    segments = [{"s0": to_own(g["s1"]), "s1": to_own(g["s0"]), "kind": g["kind"]} for g in other_segments(red)[::-1]]
    segments[0]["s0"], segments[-1]["s1"] = 0.0, float(own[-1])
    for a, b in zip(segments, segments[1:]):
        b["s0"] = a["s1"]
    # the other track's own platform side where it differs from ours (12th and 19th St: its side platform on the lower level)
    stations = [{"name": st["name"], "platform_side": PLATFORM_SIDE.get(st["name"], st["platform_side"]),
                 "s_platform_start": to_own(st["s_platform_end"]), "s_platform_end": to_own(st["s_platform_start"]),
                 "s_center": to_own(st["s_center"]), "s_main_center": st["s_center"]} for st in red["stations"][::-1]]
    elsewhere = [{"s_main0": OLD_START, "s_main1": OLD_END, "by": "the San Francisco and West Oakland models"}]
    for st in red["stations"]:
        if rls.STATIONS.get(st["name"], {}).get("other_left_out"):
            a = st["s_platform_start"] - STATION_MARGIN_M
            a = float(s[0]) if a - s[0] < 100 else a  # SFO: on to the bumper
            elsewhere.append({"s_main0": a, "s_main1": st["s_platform_end"] + STATION_MARGIN_M, "by": f"{st['name']} station model"})
    elsewhere += [{"s_main0": a, "s_main1": b, "by": "nothing: the tracks cross here (OSM), not modelled yet"}
                  for a, b in crossed if not OAKLAND_PORTALS[0] < a < OAKLAND_PORTALS[1] and a > FLY_S[1]]  # in Oakland it passes under ours; at SFO it flies over
    elsewhere.append({"s_main0": float(s[0]), "s_main1": XO_S[0], "by": "our track: past the crossover it is on SFO's middle track"})
    elsewhere.append({"s_main0": RICHMOND_END_S, "s_main1": 42282.0, "by": "corridor tracks 03 and 16: past Richmond the real track bends in to them"})
    return {
        "origin": red["origin"], "direction": "Richmond -> SFO Airport, the Red Line's SFO-bound track",
        "spacing_m": red["spacing_m"], "gauge_m": red["gauge_m"],
        "vertical_profile": "the player's track's height beside each point (centerline_red.json), less build_reverse_lines.level_drop on Oakland's lower level, and red_line_sfo.py's measured heights round the SFO wye",
        "points": [[round(a, 2), round(e, 3), round(n, 3), round(h, 3), round(m, 2)]
                   for a, (e, n), h, m in zip(own, en, u, s_main)],
        "stations": stations, "segments": segments, "rails_elsewhere": elsewhere,
        "sources": {"osm_route_relation": OTHER_RELATION, "made_by": "pipeline/red_line_open.py",
                    "attribution": "Map data (c) OpenStreetMap contributors, ODbL"},
    }


def piers(red: dict, off: np.ndarray, frame: bc.Frame, wye: bool = True) -> list[dict]:
    """A pier every SPAN_M on the new bridge stretches, halfway between the tracks. With wye False (the
    Millbrae leg, build_red_millbrae.py, one track and no flyover) every pier is a plain one."""
    pts = np.array(red["points"])
    s = pts[:, 0]
    rise = fly_rise(s, pts[:, 3]) if wye else np.zeros(len(s))
    out = []
    # one OSM bridge may run past the old route's end (s 17906 to 21131 does): the part beyond is new
    spans = [r for g in red["segments"] if g["kind"] == "bridge"
             for r in ((g["s0"], min(g["s1"], OLD_START)), (max(g["s0"], OLD_END), g["s1"])) if r[1] - r[0] > 0.5]
    # Past the end of our bridge the flyover comes down on its own (FLY_LANDS_S).
    ours_to = max((g["s1"] for g in red["segments"] if g["kind"] == "bridge" and g["s1"] < FLY_LANDS_S), default=FLY_LANDS_S)
    if wye:
        spans.append((ours_to, FLY_LANDS_S))
    for a, b in spans:
        n = max(1, round((b - a) / SPAN_M))
        for x in a + (np.arange(n) + 0.5) * (b - a) / n:  # spans fit the stretch evenly
            i = int(np.clip(np.searchsorted(s, x), 1, len(s) - 1))
            t = pts[i, 1:3] - pts[i - 1, 1:3]
            t /= np.linalg.norm(t)
            o = float(np.interp(x, s, off))
            rail = float(np.interp(x, s, pts[:, 3]))
            # On the wye the flyover has its own column where it is clear of our train, and ours one
            # under our girder; elsewhere one column halfway between the tracks carries both.
            cols = [(o / 2, rail, None)] if x > FLY_LANDS_S or not wye else \
                ([(0.0, rail, None)] if x < ours_to else []) + ([(o, rail + float(np.interp(x, s, rise)), "other")] if abs(o) >= FLY_PIER_CLEAR_M else [])
            for l_col, rail_u, on in cols:
                p = np.array([np.interp(x, s, pts[:, k]) for k in (1, 2)]) + l_col * np.array([-t[1], t[0]])
                out.append({"s": round(float(x), 2), "l": round(l_col, 3), "east": float(p[0]), "north": float(p[1]),
                            "rail_u": round(rail_u, 3), **({"on": on} if on else {})})
    # The 3DEP cache has no points under the wye's new columns (and fetching is not possible
    # everywhere this runs), so there the ground is SFO_GROUND's nearest (ASSUMED: within 5 m).
    on_wye = [p for p in out if wye and p["s"] <= FLY_LANDS_S]
    rest = [p for p in out if not wye or p["s"] > FLY_LANDS_S]
    if rest:  # the Millbrae leg (build_red_millbrae.py) lies wholly on the wye
        ground = bc.dem_elevations([tuple(q) for q in frame.lonlat(np.array([[p["east"], p["north"]] for p in rest]))])
        for p, z in zip(rest, ground):
            p["ground_u"] = round(float(z), 3)
    prev = json.loads(SFO_GROUND.read_text())["ground"]
    for p in on_wye:
        p["ground_u"] = round(float(np.interp(p["s"], [a for a, _ in prev], [g for _, g in prev])), 3)
    return sorted((p for p in on_wye + rest if p["rail_u"] - GIRDER_UNDER_M - p["ground_u"] > MIN_CLEAR_M), key=lambda p: p["s"])


def check(red: dict, other: dict, off: np.ndarray, crossed: list, pier_rows: list[dict]) -> None:
    s = np.array(red["points"])[:, 0]
    new = ((s < OLD_START) | (s > OLD_END)) & (s > FLY_S[1])  # the wye is OSM's flyover way itself
    for a, b in crossed:
        new &= (s < a) | (s > b)
    assert np.all((np.abs(off[new]) >= NEAR_M[0] - 0.01) & (np.abs(off[new]) <= FAR_M)), "other track implausibly near or far"
    # where the tracks cross, they do so in a few tens of metres; north of MacArthur the outer track
    # swings 12 m in to 16.5 m within 150 m (OSM 477509373, 154657756, 477509384), 0.23 m per 2 m
    step = np.abs(np.diff(off))[new[1:]].max()
    assert step < 0.25, f"the other track jumps {step:.2f} m sideways between two points 2 m apart"
    own = np.array(other["points"])
    assert np.all(np.diff(own[:, 0]) > 0) and np.all(np.diff(own[:, 4]) < 0), "own s must rise as s_main falls"
    assert len(pier_rows) > 100, "too few aerial piers"
    wye = own[:, 4] <= FLY_S[1] + 200
    fly_grade = np.abs(np.gradient(own[:, 3], own[:, 0]))[wye].max()
    assert fly_grade <= MAX_GRADE, f"the SFO wye's flyover climbs at {100 * fly_grade:.2f} percent, over BART's {100 * MAX_GRADE:.0f}"
    corner = np.abs(np.diff(bend(own[wye, 1:3], own[wye, 0]))).max()
    assert corner < 0.002, f"the flyover's bend jumps by {corner:.4f} per metre between two points"
    bc.log(f"other track {own[-1, 0] / 1000:.1f} km, {np.abs(off[new]).min():.1f} to {np.abs(off[new]).max():.1f} m "
           f"from ours (median {np.median(off[new]):.1f} m left); {len(pier_rows)} piers, "
           f"{min(p['rail_u'] - p['ground_u'] for p in pier_rows):.1f} to {max(p['rail_u'] - p['ground_u'] for p in pier_rows):.1f} m rail above ground")


def main() -> None:
    red = json.loads(RED.read_text())
    red["points"] = put_back(red["points"])  # beside the map's other track; San Bruno's move comes at the end
    frame = bc.Frame(red["origin"]["lat"], red["origin"]["lon"])
    osm = brl.load_osm()
    off, crossed = offsets(red, osm, frame)
    other = other_centerline(red, off, crossed)
    pier_rows = piers(red, off, frame)
    check(red, other, off, crossed, pier_rows)
    other["points"] = moved(other["points"])
    OUT.write_text(json.dumps(other, separators=(",", ":")) + "\n")
    PIERS.parent.mkdir(parents=True, exist_ok=True)
    PIERS.write_text(json.dumps({"span_m": SPAN_M, "source": "pipeline/red_line_open.py; ground: USGS 3DEP bare earth",
                                 "piers": pier_rows}, indent=0) + "\n")
    bc.log(f"wrote {OUT.name} and {PIERS.relative_to(bc.ROOT)}")


if __name__ == "__main__":
    main()
