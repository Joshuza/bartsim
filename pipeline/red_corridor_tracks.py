# A rerun matches the shipped side-track files except in two ways (checked by pairing
# files by OSM way id). (1) The shipped set has no track_32 (a Colma yard
# track, s -4968 to -4839, that this script no longer makes) and kept its later names, so a rerun calls the shipped
# track_33..38 track_32..37 and xo39/xo40 xo38/xo39: rename them back, or rename their models with them. (2)
# the crossovers and tracks 05 and 14 were built before the present centerlines and follow them by up to 2 m when rebuilt.
# Run it into a copy and compare before installing.
"""The other lines' tracks beside the Red Line in the open, which no model laid.

Where the Red route shares a corridor with another line, OSM maps more tracks than the two the sim
drives: the K line's third track and sidings from the Oakland portal to MacArthur, MacArthur's
two Yellow line tracks, the Oakland Wye's M line beside the Red track, the M line and Daly City's
tail tracks, and the Colma (Daly City) yard. Without them the cab looks across bare ground where
the film and the Cab Cam show rails. This script turns those OSM ways into centerlines that
blender/build_track.py lays like any other track.

How:
  1. Every railway=subway way in the cached OSM extracts (crossovers left out: a diagonal stub
     between two tracks reads worse than none) is joined at shared nodes into polylines, taking
     the straightest way on at each switch, so a main track runs on through its turnouts.
  2. Each polyline is resampled every STEP_M and measured against the Red Line (s along it, l to
     its left). A point is kept where the Red track beside it is in the open, the way is not in a
     tunnel or a flyover (layer 2 and up), and it is at least CLEAR_M from both Red tracks and
     LEG_CLEAR_M from the Millbrae leg, and within REACH_M of ours. Points beside a station model that lays its own extra tracks are
     left to that model.
  3. Kept runs of at least MIN_RUN_M become centerlines: [s, east, north, up, s_main] with s_main
     the Red Line's s beside each point, segments "bridge" where OSM tags the way bridge=yes and
     "at_grade" otherwise, and the third rail on the side away from our track.

ASSUMED (no public figure): the extra tracks' top of rail is at our track's height beside them.
Except the four that climb away north of MacArthur, whose heights red_line_incline.py measured.
The OSM tags give layer only, and the K line, MacArthur and the yard all lie level with the Red
track in the Cab Cam ride and the 2025 aerial photos. The third rail side is not mapped.

Sources:
  [OSM]   OpenStreetMap railway=subway ways (ODbL), cached in data/osm/*.json by
          pipeline/build_red_line.py and red_line_open.py
  [SCOA]  Arup for BART, "Sustainable Capacity and Operations Assessment" (2013), Fig. 10: the K
          line's three tracks (C1, C2, CX) from the Oakland Wye to MacArthur

Run:   python3 pipeline/red_corridor_tracks.py
Reads  assets/sf/centerline_red.json, centerline_red_other.json, assets/sf/models.d/station_*.json,
       data/osm/{east,north_east,peninsula,sf}_bart.json, data/red_line/climbing_tracks.json (red_line_incline.py)
Writes data/red_line/corridor/track_<n>.json and data/red_line/corridor/tracks.json (the list
       blender/build_corridor_tracks.sh builds, and build_red_aerial.py reads for the girders)
"""
from __future__ import annotations

import json
from collections.abc import Callable

import numpy as np
from scipy.spatial import cKDTree

import build_centerline as bc
import shared_beds
from red_line_incline import CLIMBING_TRACKS
import red_line_stations as rls

SF = bc.ROOT / "assets" / "sf"
OUT = bc.DATA / "red_line" / "corridor"
CLIMBING = bc.DATA / "red_line" / "climbing_tracks.json"
OSM_FILES = ["east_bart", "north_east_bart", "peninsula_bart", "sf_bart"]
STEP_M = 2.0
XO_OFF_M = 0.3    # the reverse line counts as off a Red track when further than this from both
XO_PAD_M = 20.0   # its crossover track runs this much onto the tracks it joins
XO_SKIP = (0.0, 20068.0)  # Balboa Park to West Oakland: there it runs on San Francisco's other track, already built
CLEAR_M = 2.2      # nearer than this to a Red track it is that track (or a switch into it)
LEG_CLEAR_M = 4.5  # and this to the Millbrae leg, whose own girder (build_red_aerial.py, 4.44 m over its edges) carries it there
REACH_M = 40.0     # beyond this the cab hardly sees it, and the ground model ends
BOX_GAP_M, BOX_TURN_M = 200.0, 1.0  # a track ending at a short box and one going on beyond it, this near in line, are one track
BOX_REACH_M = 8.0  # only the pocket track beside ours has a mouth in the headwalls (blender/build_red_tunnels.py yard_boxes)
MIN_RUN_M = 45.0  # build_track.py's self check wants 20 m clear of each end
SMOOTH_M = 12.0    # OSM node positions wander by a metre or so: a moving average over this
STATION_TRACK_M = 3.0  # a station model's own extra track (red_line_stations.py "tracks") within this: it lays that track across its whole length
# South of WYE_S (the SFO wye) only the aerial tracks beside ours (OSM layer 3 and up), at
# our height; the flyover is the other track (pipeline/red_line_open.py) and the Millbrae leg its own line.
SKIP_BELOW_S = -15700.0
# Past the Red Line's end, 300 m beyond Richmond's platform, BART's tracks carry on into Richmond
# Yard (OSM R-Line yard ways 155224894 and 169405501, which go on from both our tracks). The Cab
# Cam at Richmond's stop (yYVpPqd66FA, video 451 s) shows them running on ahead. This much of them is built.
TAIL_M = 400.0
WYE_S = -14000.0
# The Millbrae leg's second track is a line of its own (millbrae_second_track.py). Only 62 m of it lie within
# REACH_M of ours, and that piece stood in the air with both ends cut.
LEG_SECOND_WAYS = {217716342}
# A side track that OSM joins to a Red track by a switch was cut short by CLEAR_M and stopped square beside it (
# s 24326 south of MacArthur). From its last point kept it is drawn on into the Red track, tangent to it at OSM's points, as
# pipeline/oakland_wye.py lays its legs: the rails end where they lie BLADE_M from the Red track's, and the track lies SINK_M
# lower wherever its ballast top overlaps the other's, so no two surfaces share a plane.
SWITCH_MERGE_M = 0.5   # OSM's way comes this near a Red track's centre: there it joins it
SWITCH_REACH_M = 80.0  # within this far of the last point kept
SWITCH_MIN_M, SWITCH_LEN_M = 20.0, 30.0  # OSM's points nearer than this to it (15 m on track_23 at Daly City, a 32 m curve) move out to this far: 125 m there
BLADE_M, SINK_M = 0.03, 0.020  # as pipeline/oakland_wye.py
SINK_FROM_M, SINK_FULL_M = 3.9, 3.5  # centre to centre: two ballast tops (build_track.py BALLAST_HALF_W 1.75) meet at 3.5 m
MACHINE_M = 3.5  # the switch machine stands this far from the points, as blender/oakland_wye.py switch_machine
# Only switches that have been looked at from the cab are drawn: the OSM way at the switch end of the run. Add a way here once its switch has passed that review.
SWITCH_WAYS = {154847411, 1089056027,  # track_02; track_09 at the SFO wye, s -14998
               155225403, 155225399, 207101327, 210856119, 550678184, 550678187, 104451928,  # the others: Richmond, the Oakland
               477509385, 477509375, 154657614, 101546169, 689615078}  # portal, Colma (three), MacArthur (three), Daly City (two)
# The four Yellow Line tracks that climb away north of MacArthur (red_line_incline.CLIMBING_TRACKS) go on past the box our
# line enters at s 25639, over it on their own flyover (OSM layer 2), until REACH_M ends them by about s 25880.
CLIMB_ON_S = (25600.0, 25900.0)
GAUGE_M = 1.676  # from the points to the frog only the outer rail is drawn: the inner one meets the Red track's near rail
#                  at the frog, where the two centres lie one gauge apart (build_track.py GAUGE)


def red_frame() -> tuple[np.ndarray, list[dict], cKDTree]:
    data = json.loads((SF / "centerline_red.json").read_text())
    pts = np.array(data["points"], float)
    return pts, data["segments"], cKDTree(pts[:, 1:3])


def to_sl(pts: np.ndarray, tree: cKDTree, en: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(s, metres left) of points en (n, 2) against the track pts [s, e, n, u]."""
    _, i = tree.query(en)
    i = np.clip(i, 1, len(pts) - 2)
    t = pts[i + 1, 1:3] - pts[i - 1, 1:3]
    t /= np.linalg.norm(t, axis=1)[:, None]
    r = en - pts[i, 1:3]
    return pts[i, 0] + np.einsum("ij,ij->i", r, t), t[:, 0] * r[:, 1] - t[:, 1] * r[:, 0]


def millbrae_leg() -> tuple[np.ndarray, cKDTree]:
    """The Millbrae leg's points [s, e, n, u], and a tree over them. Near SFO's wye OSM maps
    the leg's own track as ways beside the Red Line, which were laid a second time over it."""
    data = json.loads((SF / "centerline_red_millbrae.json").read_text())
    leg = np.array(data["points"], float)
    leg = leg[leg[:, 0] < data["continues"]["shared_from_s"]]  # past it the leg is our own track's stub
    return leg, cKDTree(leg[:, 1:3])


def other_offset(red: np.ndarray, tree: cKDTree) -> tuple[np.ndarray, np.ndarray]:
    """The other Red track's offset left of ours, by our s."""
    o = np.array(json.loads((SF / "centerline_red_other.json").read_text())["points"], float)
    s, l = to_sl(red, tree, o[:, 1:3])
    k = np.argsort(s)
    return s[k], l[k]


def load_ways(frame: bc.Frame) -> tuple[dict, dict]:
    """OSM subway ways (no crossovers) by id, and node positions (e, n) by id."""
    ways, nodes = {}, {}
    for name in OSM_FILES:
        for el in json.loads((bc.DATA / "osm" / f"{name}.json").read_text())["elements"]:
            if el["type"] == "node":
                nodes[el["id"]] = (el["lat"], el["lon"])
            elif el["type"] == "way":
                t = el.get("tags", {})
                if t.get("railway") == "subway" and t.get("service") != "crossover":
                    ways[el["id"]] = el
    ids = list(nodes)
    en = frame.en([nodes[i] for i in ids])
    return ways, dict(zip(ids, map(tuple, en)))


def polylines(ways: dict, pos: dict) -> list[list[tuple[int, int]]]:
    """Ways joined at shared nodes: each polyline a list of (node, way id of the edge into the next node)."""
    edges: dict[int, list[tuple[int, int]]] = {}  # node -> [(neighbour, way)]
    for w in ways.values():
        ns = [n for n in w["nodes"] if n in pos]
        for a, b in zip(ns, ns[1:]):
            edges.setdefault(a, []).append((b, w["id"]))
            edges.setdefault(b, []).append((a, w["id"]))

    def heading(a: int, b: int) -> np.ndarray:
        d = np.subtract(pos[b], pos[a])
        return d / max(np.linalg.norm(d), 1e-9)

    # At each node, pair the two edges that run on most nearly straight; the rest end there.
    through: dict[tuple[int, int], int] = {}  # (node, neighbour) -> the neighbour it continues to
    for n, nb in edges.items():
        pairs = sorted(((float(heading(n, a[0]) @ heading(n, b[0])), a[0], b[0])
                        for i, a in enumerate(nb) for b in nb[i + 1:]))
        used = set()
        for cos, a, b in pairs:
            if cos > -0.7 or a in used or b in used:  # not a through route (sharper than about 45 degrees)
                continue
            through[(n, a)], through[(n, b)] = b, a
            used |= {a, b}
    # through[(n, b)] = c: arriving at n from c the track runs on to b (and the other way round),
    # so a directed edge (n, b) with no through entry starts a run.
    way_of = {(a, b): w for a, nb in edges.items() for b, w in nb}
    starts = [(a, b) for a, nb in edges.items() for b, _ in nb if (a, b) not in through]
    rest = [(a, b) for a, nb in edges.items() for b, _ in nb]
    seen, out = set(), []
    for a, b in starts + rest:  # the rest only matter for closed loops
        if (a, b) in seen:
            continue
        line = [(a, way_of[(a, b)])]
        prev, cur = a, b
        seen |= {(a, b), (b, a)}
        while (cur, prev) in through and (cur, through[(cur, prev)]) not in seen:
            nxt = through[(cur, prev)]
            line.append((cur, way_of[(cur, nxt)]))
            seen |= {(cur, nxt), (nxt, cur)}
            prev, cur = cur, nxt
        out.append(line + [(cur, 0)])
    return out


def resample(line: list[tuple[int, int]], pos: dict) -> tuple[np.ndarray, np.ndarray]:
    """Points every STEP_M along a polyline (n, 2), and the way id each lies on."""
    xy = np.array([pos[n] for n, _ in line])
    seg = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    d = np.linspace(0.0, cum[-1], max(int(cum[-1] / STEP_M), 1) + 1)
    k = np.clip(np.searchsorted(cum, d, side="right") - 1, 0, len(seg) - 1)
    return np.column_stack([np.interp(d, cum, xy[:, 0]), np.interp(d, cum, xy[:, 1])]), np.array([line[i][1] for i in k])


def smooth(xy: np.ndarray) -> np.ndarray:
    """Moving average over SMOOTH_M, ends held where they are."""
    n = max(int(SMOOTH_M / STEP_M) | 1, 1)
    if len(xy) <= n:
        return xy
    pad = np.vstack([np.repeat(xy[:1], n // 2, 0), xy, np.repeat(xy[-1:], n // 2, 0)])
    kernel = np.ones(n) / n
    out = np.column_stack([np.convolve(pad[:, k], kernel, "valid") for k in range(2)])
    out[0], out[-1] = xy[0], xy[-1]
    return out


def station_blocks() -> list[tuple[float, float, list[float] | None]]:
    """(s0, s1, the extra tracks' offsets that station model lays, or None for all of them)."""
    out = []
    for f in sorted((SF / "models.d").glob("station_*.json")):
        e = json.loads(f.read_text())
        prof = rls.STATIONS.get(e["name"]) if e.get("route") == "red" else None
        out.append((e["s0"], e["s1"], None if prof is None else list(prof["tracks"])))
    return out


def past_the_end(red: np.ndarray, en: np.ndarray, s: np.ndarray, l: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(s, l) with the points beyond the Red Line's last point measured straight on from it, so the
    tracks that carry on past Richmond (its tail tracks into the yard) keep their own s and offset."""
    t = red[-1, 1:3] - red[-11, 1:3]
    t /= np.linalg.norm(t)
    rel = en - red[-1, 1:3]
    along = rel @ t
    past = along > 0
    s, l = s.copy(), l.copy()
    s[past] = red[-1, 0] + along[past]
    l[past] = (rel @ np.array([-t[1], t[0]]))[past]
    return s, l


def kind_at(segments: list[dict], s: np.ndarray) -> np.ndarray:
    edges = np.array([g["s0"] for g in segments] + [segments[-1]["s1"]])
    i = np.clip(np.searchsorted(edges, s, side="right") - 1, 0, len(segments) - 1)
    return np.array([segments[k]["kind"] for k in i])


def runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """[(i, j)] index ranges where mask is True, j exclusive."""
    d = np.diff(np.concatenate([[0], mask.astype(int), [0]]))
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def sl_to_xy(red: np.ndarray, s: np.ndarray, l: np.ndarray) -> np.ndarray:
    """(east, north) at our s and metres left: the inverse of to_sl."""
    at = lambda v: np.column_stack([np.interp(v, red[:, 0], red[:, k]) for k in (1, 2)])  # noqa: E731
    t = at(s + 1.0) - at(s - 1.0)
    t /= np.linalg.norm(t, axis=1)[:, None]
    return at(s) + l[:, None] * np.column_stack([-t[:, 1], t[:, 0]])


def switch_curve(off_c: float, slope: float, length: float) -> Callable[[np.ndarray], np.ndarray]:
    """Offset from the Red track against distance e from the points: nought and tangent there, off_c with the kept
    track's slope (per metre away from the points) at e = length. If that would not close in steadily, the wye's square law."""
    b = (slope - 2 * off_c / length) / length ** 2
    a = (off_c - b * length ** 3) / length ** 2
    cubic = lambda e: a * e ** 2 + b * e ** 3  # noqa: E731
    e = np.linspace(0.0, length, 200)
    steady = np.all(np.diff(np.abs(cubic(e))) >= 0) and np.all(cubic(e[1:]) * off_c > 0)
    return cubic if steady else (lambda e: off_c * (e / length) ** 2)


def switch_tail(s: np.ndarray, l: np.ndarray, c: int, step: int, other: tuple[np.ndarray, np.ndarray],
                segments: list[dict]) -> tuple[np.ndarray, np.ndarray, float, float, int] | None:
    """Our s and l of the points past c (step +1 after a run's end, -1 before its start) into the Red track OSM joins
    this way to, ending at BLADE_M from it, our s of the switch machine and of the frog (GAUGE_M), and the side
    (+1 left of our s) of the outer rail, which runs on from the frog to the points;
    None if the way joins none near on."""
    ahead = np.arange(c + step, len(s) if step > 0 else -1, step)[:int(SWITCH_REACH_M / STEP_M)]
    if len(ahead) == 0 or c - 3 * step < 0 or c - 3 * step >= len(s):
        return None
    for base in (lambda v: np.zeros_like(v), lambda v: np.interp(v, *other)):  # ours, then the other Red track
        hit = np.flatnonzero(np.abs(l[ahead] - base(s[ahead])) < SWITCH_MERGE_M)
        if len(hit) == 0:
            continue
        s_p, prev = float(s[ahead[hit[0]]]), c - 3 * step
        off = lambda k: float(l[k] - base(np.array([s[k]]))[0])  # noqa: E731
        length, way = abs(s_p - s[c]), np.sign(s[c] - s_p)  # way: from the points toward the kept track
        if length < 4 * STEP_M:
            return None
        length = SWITCH_LEN_M if length < SWITCH_MIN_M else length
        s_p = float(s[c]) - way * length
        if np.any(kind_at(segments, np.array([s_p, s[c]])) == "tunnel"):
            return None
        curve = switch_curve(off(c), (off(c) - off(prev)) / (s[c] - s[prev]) * way, length)
        fine = np.linspace(0.0, length, 4001)
        e_end = float(fine[np.abs(curve(fine)) < BLADE_M][-1])
        e_frog = float(fine[np.abs(curve(fine)) <= GAUGE_M][-1])
        e = np.r_[np.arange(length - STEP_M, e_end, -STEP_M), e_end]
        ts = s_p + way * e
        return ts, base(ts) + curve(e), s_p + way * MACHINE_M, s_p + way * e_frog, int(np.sign(off(c)))
    return None


def with_switches(red: np.ndarray, xy: np.ndarray, way: np.ndarray, s: np.ndarray, l: np.ndarray, i: int, j: int,
                  other: tuple[np.ndarray, np.ndarray], segments: list[dict]) -> tuple:
    """The run i..j of a polyline with its switches drawn on (switch_tail), how far each point lies lower
    (SINK_M where its ballast top overlaps a Red track's), and each switch's (machine, frog, points, outer side) as
    switch_tail gives them."""
    xs, ws, ss, ls, machines = xy[i:j], way[i:j], s[i:j], l[i:j], []
    for c, step in ((j - 1, 1), (i, -1)):
        tail = switch_tail(s, l, c, step, other, segments) if int(way[c]) in SWITCH_WAYS else None
        if tail is None:
            continue
        ts, tl, machine, frog, outer = tail
        txy, tw = sl_to_xy(red, ts, tl), np.full(len(ts), way[c])
        if step > 0:
            xs, ws, ss, ls = np.vstack([xs, txy]), np.r_[ws, tw], np.r_[ss, ts], np.r_[ls, tl]
        else:
            xs, ws, ss, ls = np.vstack([txy[::-1], xs]), np.r_[tw[::-1], ws], np.r_[ts[::-1], ss], np.r_[tl[::-1], ls]
        machines.append((machine, frog, float(ts[-1]), outer))
    gap = np.minimum(np.abs(ls), np.abs(ls - np.interp(ss, *other)))
    # sunk only with a switch drawn: a track kept CLEAR_M off whose bed touches a Red track's is not sunk either
    drop = SINK_M * np.clip((SINK_FROM_M - gap) / (SINK_FROM_M - SINK_FULL_M), 0.0, 1.0) * bool(machines)
    return xs, ws, ss, ls, drop, machines


def climbing(xy: np.ndarray, u: np.ndarray) -> np.ndarray:
    """The heights u at xy, with the lidar's on the tracks that climb away north of MacArthur (red_line_incline.py)."""
    for track in json.loads(CLIMBING.read_text())["tracks"]:
        known = np.array(track)
        far, i = cKDTree(known[:, :2]).query(xy)
        if np.median(far) < 0.5:
            u = np.where(far < 2.5, known[i, 2], u)
    return u


def centerline(xy: np.ndarray, way: np.ndarray, s_main: np.ndarray, l: np.ndarray, red: np.ndarray,
               ways: dict, origin: dict, leg: tuple[np.ndarray, cKDTree], drop: np.ndarray | None = None) -> dict:
    """drop: metres each point lies under the height it would have (where its bed overlaps a Red track's)."""
    drop = np.zeros(len(xy)) if drop is None else drop
    if s_main[-1] < s_main[0]:  # run the way the Red Line runs
        xy, way, s_main, l, drop = xy[::-1], way[::-1], s_main[::-1], l[::-1], drop[::-1]
    own = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))])
    u = np.interp(s_main, red[:, 0], red[:, 3])
    # level with the nearer of the Red Line and the Millbrae leg (at the wye their heights part)
    d_leg, i_leg = leg[1].query(xy)
    u = climbing(xy, np.where(d_leg < np.abs(l), leg[0][i_leg, 3], u)) - drop
    bridge = np.array([ways[w].get("tags", {}).get("bridge") == "yes" for w in way])
    segments = []
    for k, (i, j) in enumerate(runs(bridge) + runs(~bridge)):
        segments.append({"s0": float(own[i]), "s1": float(own[min(j, len(own) - 1)]), "kind": "bridge" if bridge[i] else "at_grade"})
    segments.sort(key=lambda g: g["s0"])
    for a, b in zip(segments, segments[1:]):
        b["s0"] = a["s1"]
    segments[0]["s0"], segments[-1]["s1"] = 0.0, float(own[-1])
    for g in segments:  # on the points' own rounding, so the last point is inside the last segment
        g["s0"], g["s1"] = round(g["s0"], 3), round(g["s1"], 3)
    return {
        "origin": origin,
        "points": [[round(float(a), 3), round(float(e), 3), round(float(n), 3), round(float(z), 3), round(float(m), 2)]
                   for a, (e, n), z, m in zip(own, xy, u, s_main)],
        "segments": segments,
        "stations": [],
        "third_rail_side": 1 if float(np.median(l)) > 0 else -1,  # ASSUMED: away from our track
        "osm_way_ids": sorted({int(w) for w in way}),
        "left_of_red_m": [round(float(np.min(l)), 1), round(float(np.max(l)), 1)],
        "sources": "OpenStreetMap railway=subway (ODbL); heights ASSUMED level with the Red Line beside (pipeline/red_corridor_tracks.py)",
    }


def crossovers(red: np.ndarray, segments: list[dict], tree: cKDTree, other_s: np.ndarray, other_l: np.ndarray,
               origin: dict, blocks: list) -> list[dict]:
    """Where the Red Line toward Millbrae (pipeline/build_reverse_lines.py) leaves both Red tracks,
    as on SFO's wye where it crosses onto our track, the track it runs on: its own
    points, XO_PAD_M longer each end so the rails meet the tracks it joins. The way OSM draws the
    crossover itself is not used; the reverse line's path is what the train drives."""
    pts = np.array(json.loads((SF / "centerline_red_toward_millbrae.json").read_text())["points"], float)
    s, l = to_sl(red, tree, pts[:, 1:3])
    off = (np.abs(l) > XO_OFF_M) & (np.abs(l - np.interp(s, other_s, other_l)) > XO_OFF_M)
    off &= (s < XO_SKIP[0]) | (s > XO_SKIP[1])
    for s0, s1, tracks in blocks:  # a station model lays its own tracks
        off &= ~((s >= s0) & (s <= s1) & (True if tracks is None else np.any([np.abs(l - t) < STATION_TRACK_M for t in tracks] or [False], axis=0)))
    pad = int(XO_PAD_M / STEP_M)
    out = []
    for i, j in runs(off):
        i, j = max(i - pad, 0), min(j + pad, len(pts))
        q = pts[i:j][::-1] if s[j - 1] < s[i] else pts[i:j]  # run the way the Red Line runs
        sq = q[:, 4]
        own = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(q[:, 1:3], axis=0), axis=1))])
        bridge = kind_at(segments, sq) == "bridge"
        segs = []
        for a, b in sorted(runs(bridge) + runs(~bridge)):
            segs.append({"s0": round(float(own[a]), 3), "s1": round(float(own[min(b, len(own) - 1)]), 3), "kind": "bridge" if bridge[a] else "at_grade"})
        for a, b in zip(segs, segs[1:]):
            b["s0"] = a["s1"]
        segs[0]["s0"], segs[-1]["s1"] = 0.0, round(float(own[-1]), 3)
        lq = np.interp(sq, s[np.argsort(s)], l[np.argsort(s)])
        out.append({"origin": origin,
                    "points": [[round(float(a), 3), round(float(e), 3), round(float(n), 3), round(float(z), 3), round(float(m), 2)]
                               for a, e, n, z, m in zip(own, q[:, 1], q[:, 2], q[:, 3], sq)],
                    "segments": segs, "stations": [], "third_rail_side": 1,  # ASSUMED
                    "left_of_red_m": [round(float(lq.min()), 1), round(float(lq.max()), 1)],
                    "sources": "the Red Line toward Millbrae's own path off both Red tracks (pipeline/build_reverse_lines.py)"})
    return out


def through_boxes(red: np.ndarray, segments: list[dict], origin: dict, leg: tuple[np.ndarray, cKDTree], listing: list[dict]) -> list[dict]:
    """The pocket track through the short boxes between Colma and Daly City: OSM's way is in a tunnel there, so the runs
    stop at the mouths and the middle mouth was empty. The piece between lies straight from one end to the other.
    These stay out of tracks.json, which the girders, the walls and the headwalls read for the tracks in the open."""
    ends = [(e, np.array(json.loads((OUT / f"{e['name']}.json").read_text())["points"])) for e in listing]
    out = []
    for a, p in ends:
        for b, q in ends:
            gap = b["s_main0"] - a["s_main1"]
            if not STEP_M < gap < BOX_GAP_M or not (kind_at(segments, np.arange(a["s_main1"] + 1, b["s_main0"], 1.0)) == "tunnel").any():
                continue
            s = np.linspace(a["s_main1"], b["s_main0"], int(gap / STEP_M) + 1)
            t = np.gradient(red[:, 1:3], red[:, 0], axis=0)
            n = np.column_stack([-np.interp(s, red[:, 0], t[:, 1]), np.interp(s, red[:, 0], t[:, 0])])
            ours = np.column_stack([np.interp(s, red[:, 0], red[:, k]) for k in (1, 2)])
            l0, l1 = float((p[-1, 1:3] - ours[0]) @ n[0]), float((q[0, 1:3] - ours[-1]) @ n[-1])
            if abs(l1 - l0) > BOX_TURN_M or max(l0, l1) > BOX_REACH_M:
                continue
            l = np.linspace(l0, l1, len(s))
            data = centerline(ours + n * l[:, None], np.zeros(len(s), int), s, l, red, {0: {}}, origin, leg)
            own, boxed = np.array(data["points"])[:, 0], kind_at(segments, s) == "tunnel"
            boxed[-1] = boxed[-2]  # no piece of no length at the end
            cuts = sorted([(i, "tunnel") for i, _ in runs(boxed)] + [(i, "at_grade") for i, _ in runs(~boxed)])
            stops = [float(own[i]) for i, _ in cuts] + [float(own[-1])]
            out.append({**data, "osm_way_ids": [], "segments": [{"s0": stops[k], "s1": stops[k + 1], "kind": kind} for k, (_, kind) in enumerate(cuts)]})
    return out


def main() -> None:
    red, segments, tree = red_frame()
    origin = json.loads((SF / "centerline_red.json").read_text())["origin"]
    frame = bc.Frame(origin["lat"], origin["lon"])
    other_s, other_l = other_offset(red, tree)
    ways, pos = load_ways(frame)
    blocks = station_blocks()
    leg = millbrae_leg()
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("track_*.json"):
        if not old.stem.startswith(("track_leg2", "track_wye_")):  # millbrae_second_track.py's and oakland_wye.py's
            old.unlink()
    listing = []
    for line in polylines(ways, pos):
        xy, way = resample(line, pos)
        xy = smooth(xy)
        s, l = past_the_end(red, xy, *to_sl(red, tree, xy))
        tags = [ways[w].get("tags", {}) for w in way]
        beyond = s > red[-1, 0]  # past the end our two tracks are not built, so their own continuations count
        ok = (s >= SKIP_BELOW_S) & (s >= red[0, 0]) & (s <= red[-1, 0] + TAIL_M) & (np.abs(l) <= REACH_M) & ((np.abs(l) >= CLEAR_M) | beyond)
        ok &= (np.abs(l - np.interp(s, other_s, other_l)) >= CLEAR_M) | beyond
        ok &= leg[1].query(xy)[0] >= LEG_CLEAR_M
        ok &= kind_at(segments, s) != "tunnel"
        ok &= ~np.isin(way, list(LEG_SECOND_WAYS))
        layer = np.array([int(t.get("layer", "0") or 0) for t in tags])
        ok &= np.array([t.get("tunnel") != "yes" for t in tags]) & np.where(s < WYE_S, layer >= 3, layer <= 1)
        if set(CLIMBING_TRACKS.values()) & set(way.tolist()):  # over our line here, so its box and nearness do not count
            ok |= (s >= CLIMB_ON_S[0]) & (s <= CLIMB_ON_S[1]) & (np.abs(l) <= REACH_M)
        for s0, s1, tracks in blocks:
            inside = (s >= s0) & (s <= s1)
            ok &= ~(inside & (True if tracks is None else np.any([np.abs(l - t) < STATION_TRACK_M for t in tracks] or [False], axis=0)))
        for i, j in runs(ok):
            if (j - i - 1) * STEP_M < MIN_RUN_M:
                continue
            k = len(listing)
            xs, ws, ss, ls, drop, machines = with_switches(red, xy, way, s, l, i, j, (other_s, other_l), segments)
            data = centerline(xs, ws, ss, ls, red, ways, origin, leg, drop)
            if machines:  # blender/build_track.py sets a switch machine there (track_switch.py)
                pts = np.array(data["points"])
                order = np.argsort(pts[:, 4])
                own = lambda v: round(float(np.interp(v, pts[order, 4], pts[order, 0])), 3)  # noqa: E731
                turn = int(np.sign(pts[-1, 4] - pts[0, 4]))  # -1 where the track's own s runs against ours: its left is our right
                # one_rail_own_s: from the frog to the points only the outer rail is drawn, on this side (+1 left of its own s)
                data["switches"] = [{"machine_own_s": own(m), "one_rail_own_s": sorted((own(frog), own(tip))), "outer": outer * turn}
                                    for m, frog, tip, outer in machines]
                # where it lies sunk in a Red track's bed: build_track.py draws no rail shadow there (it would lie on the other's ties)
                data["sunk"] = sorted(sorted((own(ss[a]), own(ss[b - 1]))) for a, b in runs(drop > 0))
            name = f"track_{k:02d}"
            (OUT / f"{name}.json").write_text(json.dumps(data, separators=(",", ":")) + "\n")
            pts = np.array(data["points"])
            listing.append({"name": name, "s_main0": float(pts[0, 4]), "s_main1": float(pts[-1, 4]),
                            "length_m": float(pts[-1, 0]), "left_of_red_m": data["left_of_red_m"],
                            "bridges": [g for g in data["segments"] if g["kind"] == "bridge"]})
    for data in crossovers(red, segments, tree, other_s, other_l, origin, blocks):
        name = f"track_xo{len(listing):02d}"
        (OUT / f"{name}.json").write_text(json.dumps(data, separators=(",", ":")) + "\n")
        pts = np.array(data["points"])
        listing.append({"name": name, "s_main0": float(pts[0, 4]), "s_main1": float(pts[-1, 4]),
                        "length_m": float(pts[-1, 0]), "left_of_red_m": data["left_of_red_m"],
                        "bridges": [g for g in data["segments"] if g["kind"] == "bridge"]})
    for k, data in enumerate(through_boxes(red, segments, origin, leg, listing)):
        (OUT / f"track_box{k}.json").write_text(json.dumps(data, separators=(",", ":")) + "\n")
        print(f"track_box{k}: s {data['points'][0][4]:.0f} to {data['points'][-1][4]:.0f}, {data['segments']}")
    shared_beds.lower(OUT)  # where one side track runs into another, the later one lies lower
    listing.sort(key=lambda e: e["s_main0"])
    (OUT / "tracks.json").write_text(json.dumps({"tracks": listing}, indent=1) + "\n")
    for e in listing:
        print(f"{e['name']}: s {e['s_main0']:.0f} to {e['s_main1']:.0f}, {e['length_m']:.0f} m, "
              f"left {e['left_of_red_m'][0]} to {e['left_of_red_m'][1]}, {len(e['bridges'])} bridges")
    print(f"{len(listing)} tracks, {sum(e['length_m'] for e in listing):.0f} m")


if __name__ == "__main__":
    main()
