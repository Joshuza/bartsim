"""Where the cars beside the open-air Red Line go: the lanes the moving ones follow and the places the
parked ones stand. The sim (sim/src/traffic.js) puts copies of the vehicles modelled in Blender
(blender/build_road_vehicles.py) there.

Lanes come from the freeway plans (open_air_freeway.py), the same centre lines and widths the decks are
built from. Carriageways that run into each other are joined, so a car keeps going over the joints.
OpenStreetMap draws a one-way road in its direction of travel
(https://wiki.openstreetmap.org/wiki/Key:oneway), so the points' order is the traffic's direction.

The main streets' lanes come from street_traffic.py.

Parked cars stand along the kerbs of the streets and in the rows of the surface car parks that
OpenStreetMap has within PARKED_M of the track, on the same ground the tiles draw. How full they are is
ASSUMED (KERB_FULL, LOT_FULL), as is which bay is empty. About 12,000 cars are wanted;
while tiles that overlap each drew their own, 0.21 and 0.25 gave as many.

No car may go through a tunnel, a column or a freeway's concrete as the models have them: lane_room.py fits the
lanes to the models and --check tries every car of the list against them (traffic_clear.py). So run this
again when a freeway, tunnel or aerial model changes.

Run after open_air_freeway.py, street_surfaces.py, fetch_road_signals.py and the models' builds:
  tools/lidar/.venv/bin/python pipeline/road_traffic.py [--check] [--keep-parked] [--out FILE]
--keep-parked makes only the lanes anew, in a minute and a half, and takes the parked cars FILE already has.
Reads  data/open_air/<stretch>/freeway.json and lidar_s*.npz, data/open_air/cache/ground_near_s*.json,
       data/red_line/ground/near_s*.npz and near_s*_streets.npz
Writes assets/sf/road_traffic.json:
  lanes   [{"trucks", "bus", "gapS", "points": [x, y, z, mph, ...]}], metres east, north and up and the speed there;
          bus is whose buses use it, gapS the seconds between its cars. Where they apply also, in metres along the
          lanes: "into" and "from", [lane, where on it] its cars go to and come from; "stops", the lines it may
          have to wait at; "beside", [lane, from, to, how much further along] where another lies on it
  crossings [{"lights", "turns", "offsetS", "at"}], for streetSignals.js and trafficFlow.js
  signals [[x (decimetres), y, z (centimetres), heading (degrees), model, crossing, turn]] (signal_places.py)
  parked  `stride` numbers for each: x, y (decimetres), z (centimetres), heading (degrees anticlockwise from
          east), rise along the nose and rise to the left (per mille), room for a vehicle this long (decimetres)
  yards   the vehicles that stand in yards (parked_yards.py)
"""
from __future__ import annotations

import argparse
import json
import math
import urllib.parse
from collections.abc import Callable, Iterable
from pathlib import Path

import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely import STRtree

import build_centerline as bc
import open_air_data as oa
import drawn_surfaces as ds
import red_line_ground as rg
from open_air_freeway import INSIDE_M, LANE_M
from open_air_ground import STREET_W, lifted
from open_air_plan import Tile, in_station
import parked_yards
import signal_places
import car_ground
import street_surfaces
import street_traffic
import traffic_clear
from lane_room import BENDS_M, Room, fitted, lifted_onto, short_m, with_room
from lane_network import Mouth, through_tunnels, CHANGE_LEAST, LEAST_S, TURN_OFF, evened, lane_changes, dropped_into, DECKS_M, STEP_M, beside, chained, continued, cut, gaps, headed, link, merged_before, stop_short, turned_back, turned_round, without_dead_ends, worth_driving
from street_crossings import crossings
from street_surfaces import LIFT_M, Ground, bays, driveways, is_lot, slanted_bays, on_asphalt

OUT = bc.ROOT / "assets" / "sf" / "road_traffic.json"
JOIN_M, JOIN_TURN = 1.5, math.cos(math.radians(35))
BARE_LEAST_M = 100.0      # a freeway without a drawn road for this long has no cars there; a shorter gap is a hole in the look
BARE_END_M = 20.0        # and this much at its end
MIN_LANE_M = 16.0        # a shorter piece of lane is left out; the others are joined up (lane_network.py)
STREET_LEAST_M = 60.0    # and on a street, where most join others at their ends
LANE_STEP_M = 12.0       # the lanes' points are this far apart; the sim drives a curve through them
EASE_S = 0.7             # a lane is smoothed over about the way a car goes in three times this (a guess)
ROAD_MPH, RAMP_MPH = 62, 38
MPS = 0.44704            # a mile an hour
LINK_M = 3.0             # a lane starting this near another's end carries it on
OTHER_SIDE_M = 1.0       # joining a street's left stream to a right one counts as this much further
TURN_RAD = math.radians(5)  # the lanes' points are nearer where they turn by more than this
GAP_S, STREET_GAP_S = 3.0, 6.5  # seconds between the cars of a lane on average, on a freeway and in a street (ASSUMED)
# The most cars an hour that come on from out of sight, all lanes together. With
# more, the places where street lanes still overlap show it more often.
MOST_COMING_AN_HOUR = 110_000
# A lane that starts off another and runs on beside it for GAIN_M, under GAIN_SIDE_M to the side (one lane over), is a lane
# added to the road: half the cars there take it, as drivers spread over the lanes they have, where a way off takes
# TURN_OFF (on the freeway by MacArthur the lane added beside the near one got a car in twenty).
GAIN_M, GAIN_SIDE_M, GAIN_SHARE, GAIN_MOST = 300.0, 5.0, 0.5, 0.9  # and with ramps joining the old lane after, up to GAIN_MOST
EASE_MPS2 = 1.2          # an easy change of speed (a guess)
BEND_MPS2 = 2.5          # how hard a driver lets a bend push them sideways (a guess)
TRAFFIC_HALF_M = 1.2     # the moving cars' half width and a hand's breadth; nothing is parked within it
PARKED_M = 150.0         # houses hide the streets further off from the train
PARKED_ON = {"residential", "unclassified", "tertiary", "secondary"}
KERB_CLEAR_M = 14.0      # [CABCAM] no cars at the kerbs right beside or under the track (s 20300 to 21000, -1400)
RAIL_CLEAR_M = 6.0       # nor on or under the freight railway, where a street passes below it (Richmond, s 41750)
KERB_PITCH_M, KERB_FULL = 6.4, 0.42   # a marked kerb space is 20 to 22 ft long
# Kerbside cars stand in runs, each car's room (CAR_L) and a gap apart: at least the first, and on average the second
# more, so 1 to 2.5 m between real bumpers. A run holds 1 + KERB_RUN * how full the street is cars on average, and empty
# kerb lies between the runs (all ASSUMED; on a 6.4 m grid they stood in even rows).
KERB_GAP_M, KERB_RUN = (0.5, 0.9), 4.0
DRIVEWAY_HALF_M = 1.5    # a driveway's mouth either side of its line is kept clear (California Vehicle Code 22500(e))
HYDRANT_CLEAR_M = 4.6    # and 15 ft either side of a fire hydrant (CVC 22514)
KERB_SIDE_M = 4.0        # a hydrant this near a car's middle, across the street's line, is on its kerb
LOT_FULL = 0.5
TRACED_FULL = 0.25  # Richmond's east lot, ASSUMED: nearly empty in the one aerial photo there is
CORNER_M = 7.0           # no parking this close to a crossing street's kerb
CAR_HALF_W = 0.95
CAR_L, CAR_W = 5.0, 1.95  # the room an ordinary car needs
LONG_L = 6.0             # and the longest of those that park, a pickup or a van (SHAPES in trafficPlacement.js)
# Cars in car parks that OpenStreetMap does not have: (tile, l of the row, s of each car), nose to the track. [AERIAL] which
# bays are taken at Daly City (build_lineside_west.py lays the pavement there).
BY_HAND = (("-2500", -6.8, (-2365.3, -2362.6, -2359.9, -2354.5, -2351.8, -2349.1, -2343.7, -2341.0, -2335.6, -2332.9)),
           ("-2500", -13.4, (-2359.9, -2357.2, -2351.8)))
WALL_M = 0.3             # no nearer to a building than this
WHEELS_M = (1.4, 0.78)   # the wheels, ahead of and beside the middle
WHEEL_OFF_M = 0.05       # nor may a wheel hang over the ground, or sink in it, by more than this
HUMP_M = 0.08            # nor may the ground between the wheels rise or dip by more than this
# Whose buses run where, by the distance along the line: SamTrans up to Daly City, Muni in San Francisco.
BUSES = ((-1000.0, "samtrans"), (13000.0, "muni"), (math.inf, "actransit"))


def with_a_road(ways: list[dict], in_sight: dict) -> list[dict]:
    """The freeways without the parts where no road is drawn under the cars: past the freeway model's strip on San Francisco's
    old ground, by Colma, I-280 stopped in a straight cut and the cars drove on over the bare hill. A bridge goes
    with them where the road at both its ends goes."""
    places = [np.array([q[:5] for q in c["points"]], float) for c in ways]
    asphalt = np.split(ds.look(np.vstack(places)[:, :2])["asphalt"], np.cumsum([len(p) for p in places])[:-1])
    kept = []
    for c, p, paved in zip(ways, places, asphalt):
        keep = c["bridge"] | (p[:, 4] > 0.5) | paved | np.array([f"{x:.2f},{y:.2f}" in in_sight for x, y in p[:, :2]])
        for r in np.split(np.arange(len(p)), np.flatnonzero(np.diff(keep)) + 1):
            most = BARE_END_M if r[0] == 0 or r[-1] == len(p) - 1 else BARE_LEAST_M
            if not keep[r[0]] and shapely.LineString(p[[max(r[0] - 1, 0), *r], :2]).length < most:
                keep[r] = True
        kept.append(keep)
    ground = [k for k, c in enumerate(ways) if not c["bridge"]]
    tree, bare = cKDTree(np.vstack([places[k][:, :2] for k in ground])), ~np.concatenate([kept[k] for k in ground])
    out = []
    for c, p, keep in zip(ways, places, kept):
        if c["bridge"] and bare[tree.query(p[[0, -1], :2])[1]].all():
            continue
        parts = [r for r in np.split(np.arange(len(p)), np.flatnonzero(np.diff(keep)) + 1) if keep[r[0]] and len(r) > 1]
        out += [c] if keep.all() else [{**c, "points": [c["points"][k] for k in r]} for r in parts]
    return out


def chains(roads: list[dict]) -> list[list[dict]]:
    """The carriageways in running order: each followed by the one that starts where it ends, the
    straightest if there are several, and of the same class (a ramp does not run on as the freeway)."""
    def heading(c: dict, at_end: bool) -> np.ndarray:
        p = np.array([q[:2] for q in (c["points"][-2:] if at_end else c["points"][:2])], float)
        d = p[1] - p[0]
        return d / max(np.hypot(*d), 1e-9)

    starts: dict[tuple[int, int], list[int]] = {}
    cell = lambda q: (math.floor(q[0] / JOIN_M), math.floor(q[1] / JOIN_M))  # noqa: E731
    for k, c in enumerate(roads):
        starts.setdefault(cell(c["points"][0]), []).append(k)
    after, taken = {}, set()
    for k, c in enumerate(roads):
        end = c["points"][-1]
        x, y = cell(end)
        near = [j for dx in (-1, 0, 1) for dy in (-1, 0, 1) for j in starts.get((x + dx, y + dy), [])
                if j != k and j not in taken and roads[j]["highway"] == c["highway"]
                and math.dist(roads[j]["points"][0][:2], end[:2]) < JOIN_M]
        turn = {j: float(heading(c, True) @ heading(roads[j], False)) for j in near}
        best = max(near, key=lambda j: (turn[j], -abs(roads[j]["lanes"] - c["lanes"])), default=None)
        if best is not None and turn[best] > JOIN_TURN:
            after[k] = best
            taken.add(best)
    return in_order(roads, after)


def in_order(pieces: list[dict], after: dict[int, int]) -> list[list[dict]]:
    """The pieces in rows, each followed by the one that `after` names for it (by their numbers)."""
    led_into = set(after.values())
    out, seen = [], set()
    for k in [*(k for k in range(len(pieces)) if k not in led_into), *range(len(pieces))]:  # a closed ring starts anywhere
        row = []
        while k is not None and k not in seen:
            seen.add(k)
            row.append(pieces[k])
            k = after.get(k)
        if row:
            out.append(row)
    return out


def lanes_of(chain: list[dict]) -> list[dict]:
    """The centre line of each lane of a chain, counted from the left edge, broken where the lane is missing."""
    pts = np.array([q[:3] for c in chain for q in c["points"]], float)
    lanes = np.array([c["lanes"] for c in chain for _ in c["points"]])
    width = np.array([c["width"] for c in chain for _ in c["points"]], float)
    keep = np.r_[True, np.hypot(*np.diff(pts[:, :2], axis=0).T) > 0.5]
    pts, lanes, width = pts[keep], lanes[keep], width[keep]
    if len(pts) < 2:
        return []
    t = np.gradient(pts[:, :2], axis=0)
    t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
    left = np.column_stack([-t[:, 1], t[:, 0]])
    ramp = chain[0]["highway"].endswith("_link")
    out = []
    for k in range(int(lanes.max())):
        side = width / 2 - INSIDE_M - (k + 0.5) * LANE_M
        run = np.r_[0.0, np.cumsum(np.hypot(*np.diff(pts[:, :2], axis=0).T))]
        side = np.array([side[(run > at - 30) & (run < at + 30)].mean() for at in run])  # widens over 60 m, no step
        there = np.r_[False, lanes > k, False]
        for a, b in zip(np.flatnonzero(~there[:-1] & there[1:]), np.flatnonzero(there[:-1] & ~there[1:])):
            line = np.column_stack([pts[a:b, :2] + left[a:b] * side[a:b, None], pts[a:b, 2]])
            if b - a < 2 or shapely.LineString(line).length < MIN_LANE_M:
                continue
            mph = RAMP_MPH if ramp else ROAD_MPH + 3 * (int(lanes[a:b].max()) - 1 - k)  # the left lanes run faster
            out.append({"mph": mph, "trucks": bool(k >= lanes[a:b].max() - 2), "points": line.ravel().tolist()})
    return out


def runs(lanes: list[dict]) -> list[list[dict]]:
    """The lanes joined end to end where one starts within LINK_M of another's end and goes the same way: a ramp
    runs on into the lane it adds to the freeway, and a car on it stays in view instead of vanishing there.
    Where a street gets another lane both of its streams lie as near to the one new lane: the left goes on as the left (OTHER_SIDE_M)."""
    lines = [np.array(lane["points"]).reshape(-1, 3) for lane in lanes]
    ways = [[q / max(np.linalg.norm(q), 1e-9) for q in (p[1] - p[0], p[-1] - p[-2])] for p in lines]
    starts = np.array([p[0] for p in lines])
    near = cKDTree(starts).query_ball_point([p[-1] for p in lines], LINK_M)
    side = [lane.get("inner", False) for lane in lanes]
    links = sorted((float(np.linalg.norm(starts[j] - lines[k][-1])) + OTHER_SIDE_M * (side[k] != side[j]), k, j) for k, found in enumerate(near) for j in found
                   if j != k and ways[k][1] @ ways[j][0] > JOIN_TURN)
    after, taken = {}, set()
    for _, k, j in links:
        if k not in after and j not in taken:
            after[k] = j
            taken.add(j)
    return in_order(lanes, after)


def smoothed(line: np.ndarray, reach: np.ndarray) -> np.ndarray:
    """A line (points LANE_STEP_M / 6 apart) without its kinks and steps: each point is the mean of those around
    it, the ones at `reach` metres counting 0.6 as much. What a plain mean takes off the outside of a bend is
    added back, so the lane stays where it was. Its ends stay put."""
    step = LANE_STEP_M / 6
    k = min(int(3 * reach.max() / step), len(line) - 1)
    apart = np.arange(len(line) + 2 * k)[None, :] - np.arange(k, k + len(line))[:, None]
    weight = np.exp(-.5 * (apart * step / reach[:, None]) ** 2)
    weight /= weight.sum(axis=1)[:, None]

    def mean(values: np.ndarray) -> np.ndarray:  # past the ends the line is turned about its end point
        return weight @ np.vstack([2 * values[0] - values[k:0:-1], values, 2 * values[-1] - values[-2:-k - 2:-1]])

    once = mean(line)
    return once + mean(line - once)


def run_length(run: list[dict]) -> float:
    return sum(shapely.LineString(np.array(lane["points"]).reshape(-1, 3)).length for lane in run)


def eased(run: list[dict], street: bool) -> dict:
    """One lane from the lanes of a run, smooth enough to drive (lane_network.py's form): its line and the most a car does there."""
    parts = [np.array(lane["points"]).reshape(-1, 3) for lane in run]
    line, mph = np.vstack(parts), np.concatenate([np.full(len(p), lane["mph"], float) for p, lane in zip(parts, run)])
    at = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    fine = np.linspace(0, at[-1], max(round(at[-1] / STEP_M), 8) + 1)
    line = np.column_stack([np.interp(fine, at, line[:, i]) for i in range(3)])
    v = mph[np.clip(np.searchsorted(at, fine, "right") - 1, 0, len(mph) - 1)] * MPS
    return {"line": smoothed(line, EASE_S * v), "v": v, "street": street, "trucks": all(lane["trucks"] for lane in run), "inner": all(lane.get("inner", False) for lane in run)}


def paced(lane: dict) -> np.ndarray:
    """The speed at each point of a lane: a car brakes before a bend or a slower part and speeds up after it, at EASE_MPS2."""
    line = lane["line"]
    gap = np.maximum(np.linalg.norm(np.diff(line, axis=0), axis=1), 1e-3)
    way = np.unwrap(np.arctan2(*np.gradient(line[:, :2], axis=0).T[::-1]))
    v = np.minimum(lane["v"] ** 2, BEND_MPS2 / np.maximum(np.abs(np.gradient(way)) / STEP_M, 1e-4))
    for i in range(1, len(v)):
        v[i] = min(v[i], v[i - 1] + 2 * EASE_MPS2 * gap[i - 1])
    for i in range(len(v) - 2, -1, -1):
        v[i] = min(v[i], v[i + 1] + 2 * EASE_MPS2 * gap[i])
    return np.sqrt(v)


def thinned(line: np.ndarray) -> np.ndarray:
    """Which points of a line the sim needs: one every LANE_STEP_M, and more round a corner."""
    way = np.unwrap(np.arctan2(*np.gradient(line[:, :2], axis=0).T[::-1]))
    keep = [0]
    for i in range(1, len(line) - 1):
        if (i - keep[-1]) * STEP_M >= LANE_STEP_M or abs(way[i] - way[keep[-1]]) > TURN_RAD:
            keep.append(i)
    return np.array([*keep, len(line) - 1])


def written(lanes: list[dict]) -> list[dict]:
    """The lanes as road_traffic.json has them, with every place along them in metres by the sim's own count."""
    usual = [STREET_GAP_S if lane["street"] else GAP_S for lane in lanes]
    shares = evened(lanes, usual, [share == GAIN_SHARE for share in taken(lanes)], GAIN_SHARE, GAIN_MOST)
    idle = [lane.get("change") and share < CHANGE_LEAST for lane, share in zip(lanes, shares)]
    if any(idle):  # lane changes come last and nothing leads onto them, so the rest keep their numbers
        return written([lane for lane, gone in zip(lanes, idle) if not gone])
    kept = [thinned(lane["line"]) for lane in lanes]
    alongs = [np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(lane["line"][k], axis=0), axis=1))] for lane, k in zip(lanes, kept)]

    def metres(lane: int, point: float) -> float:
        past = max(point - kept[lane][-1], 0) * STEP_M
        return round(float(np.interp(point, kept[lane], alongs[lane])) + past, 2)

    out = []
    shared = beside(lanes)
    apart_s = held_to(gaps(lanes, usual, shares), ["from" not in lane for lane in lanes], MOST_COMING_AN_HOUR)
    for i, (lane, k) in enumerate(zip(lanes, kept)):
        row = {"gapS": apart_s[i], "trucks": lane["trucks"], "points": np.column_stack([lane["line"][k].round(2), (paced(lane)[k] / MPS).round(1)]).ravel().tolist()}
        for end in ("into", "from"):
            if end in lane:
                row[end] = [lane[end][0], metres(lane[end][0], lane[end][1])]
        if shares[i] != TURN_OFF:
            row["from"].append(round(shares[i], 2))  # the sim's share of the cars that take this way (trafficFlow.js EXIT_SHARE otherwise)
        if lane.get("change"):
            row["change"] = True  # trafficFlow.js takes it only into a gap
        if lane["stops"]:
            row["stops"] = [{**s, "at": metres(i, s["at"]), "to": metres(i, s["to"])} for s in lane["stops"]]
        if shared[i]:
            # + 0.0: a sliver below zero rounds to -0.0, which the sim's packing gives back as 0 (sim/test-models/packedPoints.test.js)
            row["beside"] = [[j, metres(i, a), metres(i, b), round(on * STEP_M, 1) + 0.0] for j, a, b, on in shared[i]]
        out.append(row)
    return out


def held_to(apart_s: list[float], source: list[bool], most: float) -> list[float]:
    """The gaps, all longer by one factor if need be, so that the lanes `source` (whose cars come from out of sight)
    bring at most `most` cars an hour together, each a car every LEAST_S plus its gap (trafficFlow.js gapAfter)."""
    gaps_s = np.array(apart_s, float)
    coming = lambda k: (3600 / (LEAST_S + k * gaps_s[np.array(source, bool)])).sum()  # noqa: E731
    if coming(1.0) <= most:
        return [float(g) for g in gaps_s]
    low, high = 1.0, 2.0
    while coming(high) > most:
        high *= 2
    for _ in range(40):
        low, high = (low, (low + high) / 2) if coming((low + high) / 2) <= most else ((low + high) / 2, high)
    return [round(float(g * high), 1) for g in gaps_s]


def taken(lanes: list[dict]) -> list[float]:
    """Of the cars passing where each lane starts off another, the share that take it: GAIN_SHARE on a lane added
    beside the one it leaves, TURN_OFF on any other way off."""
    out = [TURN_OFF] * len(lanes)
    n = round(GAIN_M / STEP_M)
    for k, lane in enumerate(lanes):
        if "from" not in lane:
            continue
        trunk, at = lane["from"]
        own, on = lane["line"][: n + 1, :2], lanes[trunk]["line"][at:, :2]
        if len(own) <= n or len(on) * STEP_M < GAIN_M:
            continue
        if cKDTree(on).query(own[n // 4:])[0].max() < GAIN_SIDE_M:  # past the taper where it pulls away
            out[k] = GAIN_SHARE
    return out


def network(lanes: list[dict], corners: np.ndarray, signals: np.ndarray, signs: np.ndarray, side: list[dict] = (),
            off_track: Callable[[np.ndarray], np.ndarray] = lambda p: np.zeros(len(p)), solid: bool = False,
            tunnels: list[tuple[Mouth, Mouth]] = ()) -> tuple[list[dict], list[dict]]:
    """Every lane with what joins it and where it stops, and the crossings. side: the ordinary streets' lanes, for
    the ends of others; off_track: how far places are from the open track; solid: whether to keep out of the sim's models."""
    room = Room.near([lane["line"] for lane in [*lanes, *side]]) if solid else None
    if room:
        seen = traffic_clear.off_lines  # what check() counts as seen, not only the open Red track
        lanes, side = with_room(lanes, room, seen), with_room(list(side), room, seen)
    tried: dict[tuple, bool] = {}  # the joins are looked for again after each one that is made, so most lines come many times

    def blocked(line: np.ndarray, fit: Callable[[dict, Room], dict] = lifted_onto) -> bool:
        key = (line.tobytes(), fit)
        if room and key not in tried:
            tried[key] = bool(room.hit(fit({"line": line, "street": False}, room)["line"], BENDS_M).any())
        return tried.get(key, False)

    lanes = chained(stop_short(cut(lanes)), lambda line: blocked(line, fitted))
    lanes = turned_round(headed(turned_round(headed(lanes, blocked)), blocked))
    lanes = [lane for lane in lanes if not lane["street"] or off_track(lane["line"]).min() < street_traffic.NEAR_M]
    in_sight = lambda p: off_track(p[None])[0] < street_traffic.DRAWN_M  # noqa: E731
    side = stop_short(cut(list(side)))
    used: set[int] = set()
    lanes = continued(lanes, side, in_sight, used, blocked)
    lanes = turned_round(continued(turned_round(lanes), turned_round(side), in_sight, used, blocked))
    lanes = turned_back(lanes, in_sight, blocked)
    if room:
        lanes = without_dead_ends(lanes, in_sight, blocked, lambda lane: 1.5 * short_m(lane) + LANE_STEP_M)
    joined = lambda lanes: [fitted(lane, room) for lane in link(lanes, blocked)] if room else link(lanes)  # noqa: E731  the curves at the joins are new
    for _ in range(3):
        stopped, places = crossings(joined(lanes), corners, signals, signs)
        sooner = merged_before(lanes, stopped)
        if sum(len(lane["line"]) for lane in sooner) == sum(len(lane["line"]) for lane in lanes):
            break
        lanes = sooner
    lanes, places = crossings(worth_driving(joined(lanes)), corners, signals, signs)
    merged = dropped_into(lanes, blocked)  # a lane drop runs into the lane beside it; only its end's new curve needs fitting
    lanes = [fitted(new, room) if room and new is not old else new for new, old in zip(merged, lanes)]
    lanes = through_tunnels(lanes, tunnels)  # cars drive into a closed tunnel's dark and out of its other mouth
    changes = lane_changes(lanes, blocked)
    lanes = [*lanes, *([fitted(lane, room) for lane in changes] if room else changes)]
    rng = np.random.default_rng(1)
    rows = [{"lights": p["lights"], "turns": p["turns"], "offsetS": round(float(rng.uniform(0, 75)), 1), "at": p["middle"].round(1).tolist()} for p in places]
    return written(lanes), rows


def out_of_the_way(cars: np.ndarray, lanes: list[dict]) -> np.ndarray:
    """Which parked cars (x, y, z, ..., heading) stand clear of the moving ones."""
    lines = [np.array(lane["points"]).reshape(-1, 4) for lane in lanes]
    pieces = [(p[k:k + 2, :2], p[k, 2]) for p in lines for k in range(len(p) - 1)]
    tree, height = STRtree([shapely.LineString(xy) for xy, _ in pieces]), np.array([z for _, z in pieces])
    car, piece = tree.query(bodies(cars, CAR_L), predicate="dwithin", distance=TRAFFIC_HALF_M)
    ok = np.ones(len(cars), bool)
    ok[car[np.abs(cars[car, 2] - height[piece]) < DECKS_M]] = False
    return ok


def buses(line: rg.Line, lane: dict) -> str:
    """Whose buses use a lane, by where its middle is."""
    points = np.array(lane["points"]).reshape(-1, 4)
    s = line.measure(points[len(points) // 2:][:1, :2])[0][0]
    return next(name for end, name in BUSES if s < end)


def varied(mean: float, rng: np.random.Generator) -> float:
    """How full one street or lot is: `mean` over many, some nearly empty and a few busy."""
    return float(rng.gamma(2.0, mean / 2.0))


def kerb_spots(length: float, full: float, rng: np.random.Generator) -> list[float]:
    """How far along a kerb `length` long each car stands, the kerb about `full` taken: runs of cars, empty kerb between."""
    full = min(max(full, 0.01), 0.95)
    run = 1 + KERB_RUN * full
    step = CAR_L + sum(KERB_GAP_M)
    empty = run * step * (1 - full) / full  # each empty stretch, on average
    out, d = [], CAR_L / 2 + rng.exponential(empty)
    while d < length - CAR_L / 2:
        out.append(d)
        if rng.random() < 1 / run:
            d += rng.exponential(empty)
        d += CAR_L + KERB_GAP_M[0] + rng.exponential(KERB_GAP_M[1])
    return out


def drawn_half(tags: dict) -> float:
    """Half a street's width as street_surfaces draws it: drawn_m where it has one of its own, else its class's."""
    return (tags.get("drawn_m") or STREET_W[tags["highway"]]) / 2


def kerbside(ways: list[tuple[dict, np.ndarray]], rng: np.random.Generator, hydrants: np.ndarray = np.zeros((0, 2))) -> list[tuple[float, float, float]]:
    """(x, y, heading) of the cars along both kerbs of the streets, clear of the corners, driveways and hydrants."""
    streets = [(t, xy) for t, xy in ways if t.get("highway") in STREET_W and t.get("service") is None and not lifted(t)]
    lines = [shapely.LineString(xy) for _, xy in streets]
    tree = STRtree(lines)
    drives = [shapely.LineString(xy) for t, xy in ways if t.get("service") == "driveway"]
    drive_tree = STRtree(drives) if drives else None
    hydrant_tree = cKDTree(hydrants) if len(hydrants) else None
    out = []
    for k, (tags, xy) in enumerate(streets):
        if tags["highway"] not in PARKED_ON or tags.get("parking:both") == "no" or lines[k].length < 4 * CORNER_M:
            continue
        half = drawn_half(tags)
        full = varied(KERB_FULL, rng)
        for side in (-1, 1):  # right of the way's direction, then left
            if tags.get("parking:right" if side < 0 else "parking:left") == "no":
                continue
            if side > 0 and "drawn_m" in tags and tags.get("oneway") in ("yes", "-1"):
                continue  # a divided road's half drawn at its own width: its left is the median
            for d in kerb_spots(lines[k].length, full, rng):
                a, b = (np.array(lines[k].interpolate(d + e).coords[0]) for e in (-1, 1))
                t = (b - a) / max(np.hypot(*(b - a)), 1e-9)
                p = (a + b) / 2 + side * (half - CAR_HALF_W - 0.25 + rng.normal(0, 0.08)) * np.array([-t[1], t[0]])
                spot = shapely.Point(p)
                if any(j != k and lines[j].distance(spot) < drawn_half(streets[j][0]) + CORNER_M for j in tree.query(spot.buffer(20))):
                    continue
                if drive_tree is not None and len(drive_tree.query(spot, predicate="dwithin", distance=CAR_L / 2 + DRIVEWAY_HALF_M)):
                    continue
                near = hydrant_tree.query_ball_point(p, CAR_L / 2 + HYDRANT_CLEAR_M + KERB_SIDE_M) if hydrant_tree is not None else []
                if any(abs((hydrants[j] - p) @ t) < CAR_L / 2 + HYDRANT_CLEAR_M and abs(t[0] * (hydrants[j] - p)[1] - t[1] * (hydrants[j] - p)[0]) < KERB_SIDE_M for j in near):
                    continue
                back = tags.get("oneway") == "-1" or side > 0 and tags.get("oneway") != "yes"  # -1: one way, drawn backwards
                out.append((*p, math.atan2(t[1], t[0]) + (math.pi if back else 0) + rng.normal(0, 0.012)))
    return out


def in_lots(ways: list[tuple[dict, np.ndarray]], rng: np.random.Generator, traced: Iterable = ()) -> list[tuple[float, float, float]]:
    """(x, y, heading) of the cars in the bays of the surface car parks and in the traced bays."""
    roads, out = driveways(ways), []
    lots = [(bays(xy, roads), varied(LOT_FULL, rng)) for tags, xy in ways if is_lot(tags, xy)]
    for lot, full in [*lots, (traced, TRACED_FULL)]:
        for p, _, v, nose in lot:
            if rng.random() > full:
                continue
            facing = nose * (1 if rng.random() < 0.8 else -1)  # one in five has backed in
            out.append((*(p + rng.normal(0, 0.12, 2)), math.atan2(*(v * facing)[::-1]) + rng.normal(0, 0.02)))
    return out


def by_hand(line: rg.Line, tile: str, ground: dict) -> np.ndarray:
    """The cars of BY_HAND on one near tile, as rows of parked()."""
    rows = [(s, l) for name, l, along in BY_HAND if name == tile for s in along]
    if not rows:
        return np.zeros((0, 6))
    s, l = np.array(rows).T
    middle, ahead = (np.column_stack([np.interp(s + d, line.s, line.xy[:, k]) for k in (0, 1)]) for d in (0.0, 1.0))
    run = (ahead - middle) / np.linalg.norm(ahead - middle, axis=1, keepdims=True)
    left = np.column_stack([-run[:, 1], run[:, 0]])
    cars = np.column_stack([middle + l[:, None] * left, np.arctan2(left[:, 1], left[:, 0])])
    surface = Ground(ground["verts"], ground["faces"])
    return np.column_stack([cars[:, :2], on_ground(lambda p: surface.height(p) + LIFT_M, cars), cars[:, 2]])


def hydrants(line: rg.Line, st: oa.Stretch) -> np.ndarray:
    """(x, y) of the fire hydrants OpenStreetMap has within PARKED_M of a stretch's open track (cached)."""
    pts = np.vstack([line.xy[(line.s >= a) & (line.s <= b)][::50] for a, b in oa.open_ranges(line, st)])
    path_ll = ",".join(f"{la:.6f},{lo:.6f}" for lo, la in line.frame.lonlat(pts))
    query = f'[out:json][timeout:300];node["emergency"="fire_hydrant"](around:{PARKED_M + 30:.0f},{path_ll});out;'
    path = rg.retry(lambda: bc.fetch(bc.OVERPASS_URL, oa.CACHE / f"hydrants_{st.name}.json",
                                     post=urllib.parse.urlencode({"data": query}).encode(), timeout=600))
    return oa.way_xy(line, [e for e in json.loads(path.read_text())["elements"] if e["type"] == "node"])


def parked(line: rg.Line, st: oa.Stretch) -> np.ndarray:
    """(x, y, z, rise along the nose, rise to the left, heading) of every parked car beside a stretch's open track. The streets over a tunnel get
    none: nobody sees them from the train."""
    kind = line.measure(line.xy)[3]
    open_track = cKDTree(line.xy[kind != "tunnel"])
    plan = oa.stretch_dir(st) / "rail.json"
    railway = cKDTree(np.vstack([np.array(t["points"])[:, :2] for t in json.loads(plan.read_text())["tracks"]])) if plan.exists() else None
    out, plugs = [], hydrants(line, st)
    for path in sorted(oa.stretch_dir(st).glob("lidar_s*.npz")):
        a = path.stem.removeprefix("lidar_s")
        cached = oa.CACHE / f"ground_near_s{a}.json"
        if not cached.exists():
            continue
        tile = Tile(path)
        widths = street_surfaces.drawn_widths(line)  # each street as wide as it is drawn
        ways = [({**e["tags"], "drawn_m": widths[e["id"]]} if e["id"] in widths else e["tags"], oa.way_xy(line, e["geometry"]))
                for e in json.loads(cached.read_text())["elements"]
                if e["type"] == "way" and "tags" in e and len(e.get("geometry", [])) >= 2]
        rng = np.random.default_rng(int(float(a)) + 10**6)
        kerb = np.array(kerbside(ways, rng, plugs)).reshape(-1, 3)
        kerb = kerb[open_track.query(kerb[:, :2])[0] > KERB_CLEAR_M]
        found = np.vstack([kerb, np.array(in_lots(ways, rng, slanted_bays(driveways(ways)))).reshape(-1, 3)])
        if not len(found):
            continue
        xy = found[:, :2]
        _, _, outside, kind, _ = line.measure(xy)
        x0, y0, x1, y1 = tile.near_box
        ok = (open_track.query(xy)[0] < PARKED_M) & (xy[:, 0] > x0) & (xy[:, 0] < x1) & (xy[:, 1] > y0) & (xy[:, 1] < y1)
        ok &= (kind == "bridge") | (kind == "tunnel") | (outside > 4.0)
        ok &= ~in_station(line, xy)
        if railway is not None:
            ok &= railway.query(xy)[0] > RAIL_CLEAR_M
        drawn = rg.OUT / f"near_s{a}.npz"
        if not drawn.exists():  # the sim draws no road here
            continue
        g = np.load(drawn)  # the asphalt lies on its ground; NaN off it, where the next tile's cars stand
        streets = dict(np.load(rg.OUT / f"near_s{a}_streets.npz"))
        ground = street_traffic.under_asphalt(g, streets)
        stood = on_ground(lambda p, ground=ground: ground.height(p) + LIFT_M, found)
        ok &= on_asphalt(streets, found)
        ok &= np.isfinite(stood[:, 0]) & (np.abs(stood[:, 1:]) < car_ground.STEEP).all(1)  # False where there is no ground
        out += [np.column_stack([xy, stood, found[:, 2]])[ok], by_hand(line, a, g)]
    return np.vstack([np.zeros((0, 6)), *out])


def bodies(cars: np.ndarray, length: float) -> np.ndarray:
    """The ground each car (x, y, ..., its heading last) takes up, as rectangles."""
    nose = np.column_stack([np.cos(cars[:, -1]), np.sin(cars[:, -1])]) * length / 2
    side = np.column_stack([-nose[:, 1], nose[:, 0]]) * CAR_W / length
    return shapely.polygons(np.stack([cars[:, :2] + i * nose + j * side for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))], axis=1))


def clear_of(buildings: STRtree, cars: np.ndarray) -> np.ndarray:
    """Which cars (x, y, heading) stand wholly clear of the buildings, even if the longest vehicle is put there."""
    ok = np.ones(len(cars), bool)
    ok[buildings.query(bodies(cars, LONG_L), predicate="dwithin", distance=WALL_M)[0]] = False
    return ok


def on_ground(height: Callable[[np.ndarray], np.ndarray], cars: np.ndarray) -> np.ndarray:
    """For each car (x, y, heading): its height, its rise along its nose and its rise to its left (metres a
    metre), from the ground under its four wheels. NaN where a wheel has no ground or would not stand on it."""
    nose = np.column_stack([np.cos(cars[:, 2]), np.sin(cars[:, 2])]) * WHEELS_M[0]
    left = np.column_stack([-np.sin(cars[:, 2]), np.cos(cars[:, 2])]) * WHEELS_M[1]
    fl, fr, rl, rr = (height(cars[:, :2] + i * nose + j * left) for i, j in ((1, 1), (1, -1), (-1, 1), (-1, -1)))
    off = np.abs(fl + rr - fr - rl) / 4  # how far each wheel is from the plane through all four
    middle = (fl + fr + rl + rr) / 4
    hump = np.max([np.abs(height(cars[:, :2] + i * nose) - (middle + i * (fl + fr - rl - rr) / 4)) for i in (-.5, 0, .5)], axis=0)
    middle = np.where((off < WHEEL_OFF_M) & (hump < HUMP_M), middle, np.nan)
    return np.column_stack([middle, (fl + fr - rl - rr) / (4 * WHEELS_M[0]), (fl + rl - fr - rr) / (4 * WHEELS_M[1])])


def apart(cars: np.ndarray) -> np.ndarray:
    """The cars (heading last) without the later of any two that touch (tiles overlap, and a lot may lie along
    a street), and the length of vehicle each place has room for beside its neighbours."""
    near, other = STRtree(bodies(cars, CAR_L)).query(bodies(cars, CAR_L), predicate="intersects")
    dropped = np.zeros(len(cars), bool)
    for a, b in sorted(zip(near[near < other], other[near < other])):
        if not dropped[a]:
            dropped[b] = True
    cars = cars[~dropped]
    near, other = STRtree(bodies(cars, LONG_L)).query(bodies(cars, LONG_L), predicate="intersects")
    room = np.full(len(cars), LONG_L)
    room[near[near != other]] = CAR_L
    return np.column_stack([cars, room])


def check_streets() -> None:
    road = lambda a, b, lanes, hw="motorway": {"highway": hw, "lanes": lanes, "width": lanes * LANE_M + 4.572,  # noqa: E731
                                              "points": [[x, 0.0, 5.0, 0.0, True] for x in np.arange(a, b + 1, 5.0)]}
    found = chains([road(300, 600, 2), road(0, 300, 3), road(600, 700, 1, "motorway_link")])
    assert sorted(len(c) for c in found) == [1, 2], "the freeway joins, the ramp does not"
    lanes = lanes_of(next(c for c in found if len(c) == 2))
    assert len(lanes) == 3, "two lanes the whole way and one that ends"
    ys = np.array([l["points"][1] for l in lanes])
    assert np.all(np.diff(ys) < -3), "lanes counted from the left, eastbound: northmost first"
    assert lanes[0]["mph"] > lanes[-1]["mph"] and lanes[-1]["trucks"] and not lanes[0]["trucks"]
    street = ({"highway": "residential"}, np.array([[0.0, 0.0], [100.0, 0.0]]))
    cross = ({"highway": "residential"}, np.array([[50.0, -50.0], [50.0, 50.0]]))
    cars = np.array(kerbside([street, cross], np.random.default_rng(1)))
    along = cars[np.abs(cars[:, 1]) < 5]
    assert len(along) and not np.any(np.abs(along[:, 0] - 50) < 5.2 + CORNER_M), "no car in the crossing"
    assert np.all(np.cos(along[along[:, 1] < 0][:, 2]) > 0.99) and np.all(np.cos(along[along[:, 1] > 0][:, 2]) < -0.99), "cars face their side's way"
    backwards = np.array(kerbside([({"highway": "residential", "oneway": "-1"}, street[1])], np.random.default_rng(1)))
    assert np.all(np.cos(backwards[:, 2]) < -0.99), "a street drawn against its traffic"
    # kerbside cars stand in runs with uneven gaps and empty kerb between, clear of driveways and hydrants.
    long_street = ({"highway": "residential"}, np.array([[0.0, 0.0], [2000.0, 0.0]]))
    drive = ({"highway": "service", "service": "driveway"}, np.array([[300.0, 0.0], [300.0, 25.0]]))  # from the street's middle, as OpenStreetMap draws them
    hydrant = np.array([[700.0, -5.6]])
    cars = np.array(kerbside([long_street, drive], np.random.default_rng(3), hydrant))
    assert not np.any((cars[:, 1] > 0) & (np.abs(cars[:, 0] - 300) < CAR_L / 2 + DRIVEWAY_HALF_M)), "no car across a driveway"
    assert not np.any((cars[:, 1] < 0) & (np.abs(cars[:, 0] - 700) < CAR_L / 2 + HYDRANT_CLEAR_M)), "none by a hydrant"
    gaps = np.concatenate([np.diff(np.sort(cars[cars[:, 1] * side > 0][:, 0])) for side in (-1, 1)])
    assert gaps.min() >= CAR_L + KERB_GAP_M[0] - 0.2, "no two cars touch"
    spots = np.array(kerb_spots(20000.0, 0.4, np.random.default_rng(4)))
    gaps = np.diff(spots)
    assert abs(len(spots) * (CAR_L + sum(KERB_GAP_M)) / 20000 - 0.4) < 0.05, "the kerb about as full as asked"
    assert gaps[gaps < CAR_L + 4].std() > 0.6 and (gaps > 30).mean() > 0.05, "uneven gaps, and stretches of empty kerb"
    lot = ({"amenity": "parking"}, np.array([[0, 0], [60, 0], [60, 36], [0, 36], [0, 0]], float))
    cars = np.array(in_lots([lot], np.random.default_rng(1)))
    assert len(cars) < 80 and cars[:, :2].min() > 0.5, len(cars)
    many = np.array([varied(LOT_FULL, np.random.default_rng(k)) for k in range(4000)])
    assert abs(many.mean() - LOT_FULL) < 0.02 and many.min() < 0.05, "lots vary round the mean"


def check_lanes() -> None:
    east = lambda a, b, mph, trucks=True: {"mph": mph, "trucks": trucks, "points": [a, 0.0, 5.0, b, 0.0, 5.0]}  # noqa: E731
    ends = runs([east(0, 400, 38), east(402, 900, 62, False), east(402, 900, 65), east(950, 1200, 62)])
    assert sorted(len(run) for run in ends) == [1, 1, 2], "the ramp runs on into one lane, and no lane jumps 50 m"
    way = lambda x, offs: [{"mph": 30.0, "trucks": False, "inner": k == 0, "points": [x, -o, 0, x + 50, -o, 0]} for k, o in enumerate(offs)]  # noqa: E731
    joined = runs(way(0, (-1.75, 1.75)) + way(50, (0.0, 3.5)))
    assert sorted([lane["inner"] for lane in run] for run in joined) == [[False, False], [True, True]], "two lanes run on as two where a street gets a third"
    lane = eased(next(run for run in ends if len(run) == 2), False)
    v = paced(lane)
    assert not lane["trucks"] and abs(v[0] - 38 * MPS) < 0.01 and abs(v[-1] - 62 * MPS) < 0.01 and np.all(np.diff(v) >= 0), "it speeds up once on the freeway"
    assert np.all(np.diff(v ** 2) / 2 / np.diff(lane["line"][:, 0]) < EASE_MPS2 * 1.05), "and no harder than a car does"
    bend = np.array([[0, 0, 0], *[[300 * math.sin(a), 300 - 300 * math.cos(a), 0] for a in np.linspace(0, 1, 60)]])
    bend[30:, 2] += 1.0  # and the deck steps up by a metre half way
    x, y, z = eased([{"mph": 62, "trucks": True, "points": bend.ravel().tolist()}], False)["line"].T
    assert np.abs(np.hypot(x, y - 300) - 300)[36:-36].max() < 0.05, "a smoothed bend stays in its lane"
    assert np.abs(np.diff(z)).max() < 0.1 and z[-1] > 0.99, "and the step becomes a rise"
    far = np.array([[9e5, 9e5]])
    street = lambda a, b: eased([{"mph": 30, "trucks": False, "points": [*a, 5.0, *b, 5.0]}], True)  # noqa: E731
    rows, places = network([street((-200, 0), (200, 0)), street((0, -150), (0, 150))], far, np.array([[0.0, 0.0]]), np.zeros((0, 2)))
    p = np.array(rows[1]["points"]).reshape(-1, 4)
    assert places[0]["lights"] and abs(rows[1]["stops"][0]["at"] - 142) < 2.1 and abs(p[0, 1] + 150) < 0.01, rows[1]["stops"]


def check_ground() -> None:
    bank = lambda xy: 10 + 0.1 * xy[:, 0] + 0.05 * xy[:, 1]  # noqa: E731
    z, along, left = on_ground(bank, np.array([[0.0, 0.0, 0.0], [0.0, 0.0, math.pi / 2]])).T
    assert np.allclose(z, 10) and np.allclose(along, [0.1, 0.05]) and np.allclose(left, [0.05, -0.1]), "cars lie on the slope"
    assert np.isnan(on_ground(lambda xy: np.where(xy[:, 0] > 1, np.nan, 0.0), np.array([[0.0, 0.0, 0.0]]))).all(), "no ground under a wheel"
    kerb = lambda xy: np.where((xy[:, 0] > 0) & (xy[:, 1] > 0), 0.3, 0.0)  # noqa: E731
    assert np.isnan(on_ground(kerb, np.array([[0.0, 0.0, 0.0]]))[0, 0]), "one wheel up on a wall"
    ridge = lambda xy: 0.2 - 0.2 * np.abs(xy[:, 0])  # noqa: E731
    assert np.isnan(on_ground(ridge, np.array([[0.0, 0.0, 0.0]]))[0, 0]), "a ridge comes up through its floor"
    house = STRtree([shapely.box(2.2, -5, 12, 5)])
    assert clear_of(house, np.array([[0.0, 0.0, math.pi / 2], [0.0, 0.0, 0.0]])).tolist() == [True, False], "the nose is in the wall"
    row = np.array([[0.0, 0.0, 0, 0.0], [0.0, 2.7, 0, 0.0], [5.5, 0.0, 0, 0.0], [0.5, 0.3, 0, 0.0]])
    kept = apart(row)
    assert len(kept) == 3 and kept[:, -1].tolist() == [CAR_L, LONG_L, CAR_L], "nose to nose there is no room for a pickup"
    stream = [{"points": [-50.0, 0.0, 0.0, 30, 50.0, 0.0, 0.0, 30]}]
    assert out_of_the_way(np.array([[0, 3.2, 0, 0.0], [0, 1.9, 0, 0.0], [0, 0, 6.0, 0.0]]), stream).tolist() == [True, False, True], "at the kerb, in the lane, on a bridge over it"


def check_held_to() -> None:
    assert held_to([3.0, 3.0], [True, False], 1e9) == [3.0, 3.0], "a count under the most stays as it is"
    held = held_to([3.0, 3.0, 6.0], [True, True, False], 1000.0)
    assert abs(2 * 3600 / (LEAST_S + held[0]) - 1000) < 1 and held[2] == round(2 * held[0], 1), "every gap longer by one factor"


def check_taken() -> None:
    x = np.arange(0, 801, STEP_M)
    line = lambda dx, dy: np.column_stack([x[: len(x) - round(dx / STEP_M)] + dx, x[: len(x) - round(dx / STEP_M)] * 0 + dy, x[: len(x) - round(dx / STEP_M)] * 0])  # noqa: E731
    trunk, added = {"line": line(0, 0)}, {"line": line(100, -3.66), "from": (0, 50)}
    ramp = {"line": np.column_stack([x[:200] + 100, -0.06 * x[:200] ** 1.3, x[:200] * 0]), "from": (0, 50)}
    assert taken([trunk, added, ramp]) == [TURN_OFF, GAIN_SHARE, TURN_OFF], "a lane added beside another takes half its cars, a way off fewer"


def check() -> None:
    check_taken()
    check_held_to()
    street_traffic.check()
    check_streets()
    check_lanes()
    check_ground()
    print("road_traffic checks pass")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--keep-parked", action="store_true", help="only the lanes anew, with the parked cars --out has")
    args = parser.parse_args()
    if args.check:
        check()
        traffic_clear.check(json.loads(args.out.read_text()))
        print("no car drives or stands in a tunnel, a column or freeway concrete")
        return
    line = rg.Line()
    roads, spots = [], []
    for st in oa.STRETCHES.values():
        plan = oa.stretch_dir(st) / "freeway.json"
        if plan.exists():
            listed = plan.with_name("freeway_in_sight.json")
            in_sight = json.loads(listed.read_text())["under"] if listed.exists() else {}
            roads += with_a_road([c for c in json.loads(plan.read_text())["carriageways"] if c["highway"].startswith("motorway")], in_sight)
        if not args.keep_parked:
            here = parked(line, st)
            bc.log(f"  {st.name}: {len(here)} parked")
            spots.append(here)
    lanes = [eased(run, False) for run in runs([lane for chain in chains(roads) for lane in lanes_of(chain)])]
    lanes += [eased(run, True) for run in runs(street_traffic.street_lanes(line)) if run_length(run) > STREET_LEAST_M]
    side = [eased(run, True) for run in runs(street_traffic.street_lanes(line, street_traffic.SIDE_MPH)) if run_length(run) > STREET_LEAST_M]
    open_track = cKDTree(line.xy[line.measure(line.xy)[3] != "tunnel"])
    off_track = lambda p: open_track.query(p[:, :2])[0]  # noqa: E731
    lanes, places = network(lanes, *street_traffic.signs(line), side, off_track, solid=True, tunnels=car_ground.tunnels())
    signals = signal_places.on_the_ground(line, lanes, places, off_track)
    lanes = [{**lane, "bus": buses(line, lane)} for lane in lanes]
    if args.keep_parked:
        flat = np.array(json.loads(args.out.read_text())["parked"]).reshape(-1, 7)
        flat = flat[out_of_the_way(np.column_stack([flat[:, :2] / 10, flat[:, 2] / 100, np.radians(flat[:, 3])]), lanes)]
    else:
        cars = apart(np.vstack(spots))
        cars = cars[out_of_the_way(cars[:, :-1], lanes)]
        cars = cars[np.argsort(line.measure(cars[:, :2])[0], kind="stable")]
        x, y, z, along, left, heading, room = cars.T
        flat = np.column_stack([x * 10, y * 10, z * 100, np.degrees(heading) % 360, along * 1000, left * 1000, room * 10]).round().astype(int)
    ground = parked_yards.drawn()
    lots, station_cars, station_buses = parked_yards.station_vehicles(ground)
    flat = parked_yards.merged(flat, lots, station_cars)  # the station car parks' own cars, which a run without them lost
    flat = flat[clear_of(street_traffic.buildings(), np.column_stack([flat[:, :2] / 10, np.radians(flat[:, 3])]))]
    flat = flat[traffic_clear.stands_free(flat)]
    traffic = car_ground.grounded({"lanes": lanes, "crossings": places, "signals": signals, "stride": flat.shape[1], "parked": flat.ravel().tolist(),
                                   "yards": parked_yards.rows(ground) + station_buses})
    car_ground.write(traffic, args.out)
    km = sum(shapely.LineString(np.array(l["points"]).reshape(-1, 4)[:, :3]).length for l in lanes) / 1000
    bc.log(f"{len(places)} crossings, {sum(p['lights'] for p in places)} with lights, {len(signals)} poles; {len(lanes)} lanes, {km:.0f} km; {len(traffic['parked']) // traffic['stride']} parked cars; {args.out.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
