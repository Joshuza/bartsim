"""Where the main streets' lanes cross, where their cars wait there, and who goes when, for road_traffic.py.

Each crossing gets `turns`: the lanes of one turn can go together, those of two turns cannot. OpenStreetMap says
which crossings have traffic lights (highway=traffic_signals) and where there are stop signs (highway=stop).
Where it has neither, the smaller street stops, as California's stop signs usually have it (ASSUMED).

  tools/lidar/.venv/bin/python pipeline/street_crossings.py   checks this file
"""
from __future__ import annotations

import math

import numpy as np
import shapely
from scipy.spatial import cKDTree

from lane_network import DECKS_M, LINE_M, STEP_M, headings, length

ONE_CROSSING_M = 24.0    # places where lanes cross this near each other belong to one crossing
SIGNED_M = 30.0          # a signal or a stop sign belongs to a crossing this near
PAST_M = 3.0             # a car is off the crossing when its tail is this far past the last lane across
ON_LANE_M = 9.0          # a signal this near a lane's middle is on its street
SIDE_STREET_M = (9.0, 8.0)  # from the middle of a side street to the stop line before it, and to clear of it
TURNS = 4
APART_M = 20.0           # a lane that meets others this far apart has a stop line for each place
WIDEST_M = 40.0          # the longest way over one crossing


def grouped(points: np.ndarray, reach: float) -> np.ndarray:
    """Which group each point is in: points within `reach` of each other are together."""
    group = np.arange(len(points))
    for a, b in sorted(cKDTree(points).query_pairs(reach)) if len(points) else ():
        group[group == group[b]] = group[a]
    return group


def meetings(lanes: list[dict]) -> tuple[list[tuple[int, int, int, int]], list[tuple[int, int, int, int]]]:
    """(lane, point, other lane, its point) wherever a street's lane and another cross at one height or one
    turns into the other, and where two lanes turn into a third together. Two ramps' lanes that cross each
    other come in a list of their own: they make no crossing, but at a street's they must take turns too."""
    lines = [shapely.LineString(lane["line"][:, :2]) for lane in lanes]
    out: list[tuple[int, int, int, int]] = []
    ramps: list[tuple[int, int, int, int]] = []
    for i, j in zip(*shapely.STRtree(lines).query(lines, predicate="intersects")):
        if i >= j:
            continue
        found = out if lanes[i]["street"] or lanes[j]["street"] else ramps
        joins = [(lanes[x][end][1], y) for x, y in ((i, j), (j, i)) for end in ("into", "from") if lanes[x].get(end, (None,))[0] == y]
        for p in shapely.get_coordinates(lines[i].intersection(lines[j])):
            di, dj = (int(np.argmin(np.hypot(*(lanes[k]["line"][:, :2] - p).T))) for k in (i, j))
            if abs(lanes[i]["line"][di, 2] - lanes[j]["line"][dj, 2]) > DECKS_M:
                continue
            if any(abs((di if y == i else dj) - at) < 12 for at, y in joins):
                continue
            if headings(lanes[i]["line"])[di] @ headings(lanes[j]["line"])[dj] < 0.95:  # head-on too: a left turn whose
                found.append((i, di, j, dj))  # curve runs along the oncoming lane must take turns with it
    crossed = [m for i, di, j, dj in out for m in ((i, di, j, dj), (j, dj, i, di))]
    corners: dict[int, list[tuple[int, int]]] = {}
    for i, lane in enumerate(lanes):
        if "into" in lane:
            j, at = lane["into"]
            curve = lane["line"][-14:]
            if headings(curve)[0] @ headings(curve)[-1] < 0.7:  # a corner, not a change of lane
                start = len(lane["line"]) - 8
                # on j the corner begins where the curve's start comes alongside, not where it joins: a car waiting on
                # j at the line must be clear of the curve (crossing 89 at 10100, 20900)
                alongside = int(np.argmin(np.hypot(*(lanes[j]["line"][: at + 1, :2] - lane["line"][start, :2]).T)))
                out.append((i, start, j, alongside))
                # and goes on over what j crosses next: turning left across the oncoming cars
                out += [(i, start, k, dk) for a, dj, k, dk in crossed if a == j and k != i and 0 <= dj - at < ONE_CROSSING_M / STEP_M]
                out += [(i, start, k, len(lanes[k]["line"]) - 8) for k, there in corners.get(j, []) if abs(there - at) < 15]
                corners.setdefault(j, []).append((i, at))
    return out, ramps


def spans(points: list[int]) -> list[tuple[int, int]]:
    """The stretches of a lane, first and last point, where it meets others. One that runs along a street and meets it
    again further on has a line at each place, and none is longer than a wide street."""
    at = np.array(sorted(points))
    parts = np.split(at, np.flatnonzero(np.diff(at) > APART_M / STEP_M) + 1)
    return [(int(part[0]), int(min(part[-1], part[0] + WIDEST_M / STEP_M))) for part in parts]


def turns_of(members: dict[int, list[tuple[int, int]]], meets: list[tuple[int, int, int, int]], lanes: list[dict]) -> dict[int, int]:
    """Which turn each lane of a crossing goes in: the busiest street's first, and lanes that meet never together. The busiest is
    the one fastest where it meets the crossing: an off-ramp fast up on the freeway is still a side street at the junction it runs
    into (7th St and Union, where I-880's off-ramp took the green from 7th St)."""
    way = {k: headings(lanes[k]["line"])[max(own[0][0] - 2, 0)] for k, own in members.items()}
    against = {k: {j for i, _, j, _ in meets if i == k} | {i for i, _, j, _ in meets if j == k} for k in members}
    turn: dict[int, int] = {}
    for k in sorted(members, key=lambda k: (-lanes[k]["v"][members[k][0][0]], -length(lanes[k]), k)):
        for t in range(TURNS):
            there = [j for j in turn if turn[j] == t]
            if not any(j in against[k] for j in there) and all(abs(way[j] @ way[k]) > 0.6 for j in there):
                turn[k] = t
                break
        else:
            turn[k] = TURNS - 1  # more than four ways at odds: the last two share
    return turn


def line_for(line: np.ndarray, first: int, last: int, turn: int, signs: np.ndarray) -> dict | None:
    """A lane's stop line before the points `first` to `last` of a crossing, and whether a stop sign stands at it."""
    at = first - LINE_M / STEP_M
    if at < 2:
        return None  # it begins on the crossing: its cars come off another lane there
    before = line[max(int(at) - 12, 0):int(at) + 6]
    signed = len(signs) and np.hypot(*(signs[:, None] - before[None, :, :2]).transpose(2, 0, 1)).min() < ON_LANE_M
    return {"at": at, "to": last + PAST_M / STEP_M, "turn": turn, "halt": bool(signed)}


def crossing(members: dict[int, list[tuple[int, int]]], meets: list[tuple[int, int, int, int]], lanes: list[dict], signals: cKDTree, signs: np.ndarray) -> tuple[dict, dict[int, list[dict]]]:
    """One crossing and the stops of each lane there. members: the stretches of each lane where it meets others."""
    turn = turns_of(members, meets, lanes)
    spots = np.array([lanes[k]["line"][i] for k, own in members.items() for ends in own for i in ends])
    lights = bool(signals.n) and bool(signals.query(spots[:, :2])[0].min() < SIGNED_M)
    stops = {k: [s for ends in own if (s := line_for(lanes[k]["line"], *ends, turn[k], signs))] for k, own in members.items()}
    every = [s for own in stops.values() for s in own]
    signed = {s["turn"] for s in every if s["halt"]}
    all_stop = not lights and (len({s["turn"] for s in every}) > 2 or not (signed or any(s["turn"] for s in every)))
    for s in every:
        s["halt"] = all_stop or (not lights and (s["turn"] in signed if signed else s["turn"] > 0))
    return {"lights": lights, "turns": max(turn.values()) + 1, "middle": spots.mean(axis=0)}, stops


def side_streets(lanes: list[dict], corners: np.ndarray, signals: np.ndarray, signs: np.ndarray, taken: np.ndarray) -> list[tuple[dict, dict[int, list[dict]]]]:
    """The lights and stop signs on a main street where only a side street, without moving cars, comes in."""
    nodes = np.vstack([np.column_stack([signals, np.ones(len(signals))]), np.column_stack([signs, np.zeros(len(signs))])])
    if len(taken):
        nodes = nodes[cKDTree(taken).query(nodes[:, :2])[0] > SIGNED_M + 5]
    if not len(nodes) or not len(corners):
        return []
    off, corner = cKDTree(corners).query(nodes[:, :2])
    middle = np.where((off < SIGNED_M)[:, None], corners[corner], nodes[:, :2])
    group = grouped(middle, ONE_CROSSING_M)
    out = []
    for g in np.unique(group):
        here, stops = middle[group == g].mean(axis=0), {}
        own = nodes[group == g]
        lights = bool(own[:, 2].any())
        for k, lane in enumerate(lanes):
            if not lane["street"]:
                continue
            d = np.hypot(*(lane["line"][:, :2] - here).T)
            i = int(np.argmin(d))
            if d[i] > ON_LANE_M or i < 12 or i > len(d) - 12:
                continue
            if not lights:  # a stop sign is for the cars that pass it before the corner
                before = lane["line"][max(i - 15, 0):i - 1, :2]
                if np.hypot(*(own[:, None, :2] - before[None]).transpose(2, 0, 1)).min() > 6.0:
                    continue
            stops[k] = [{"at": i - SIDE_STREET_M[0] / STEP_M, "to": i + SIDE_STREET_M[1] / STEP_M, "turn": 0, "halt": not lights}]
        if stops:
            z = np.mean([lanes[k]["line"][int(own[0]["at"]), 2] for k, own in stops.items()])
            out.append(({"lights": lights, "turns": 2 if lights else 1, "middle": np.array([*here, z])}, stops))
    return out


def crossings(lanes: list[dict], corners: np.ndarray, signals: np.ndarray, signs: np.ndarray) -> tuple[list[dict], list[dict]]:
    """The lanes with their `stops` (at and to as points along the lane), and the crossings those belong to."""
    meets, ramps = meetings(lanes)
    spots = np.array([lanes[i]["line"][di, :2] for i, di, _, _ in meets]).reshape(-1, 2)
    group = grouped(spots, ONE_CROSSING_M)
    lit, found = cKDTree(signals), []
    for g in np.unique(group):
        own = [meets[m] for m in np.flatnonzero(group == g)]
        here, inside = spots[group == g], {k for i, _, j, _ in own for k in (i, j)}
        own += [(i, di, j, dj) for i, di, j, dj in ramps
                if i in inside and j in inside and np.hypot(*(here - lanes[i]["line"][di, :2]).T).min() < ONE_CROSSING_M]
        at: dict[int, list[int]] = {}
        for i, di, j, dj in own:
            at.setdefault(i, []).append(di)
            at.setdefault(j, []).append(dj)
        found.append(crossing({k: spans(v) for k, v in at.items()}, own, lanes, lit, signs))
    found += side_streets(lanes, corners, signals, signs, spots)
    out = [{**lane, "stops": []} for lane in lanes]
    for c, (_, stops) in enumerate(found):
        for k, own in stops.items():
            out[k]["stops"] += [{**stop, "crossing": c} for stop in own]
    for lane in out:
        lane["stops"].sort(key=lambda s: s["at"])
        for a, b in zip(lane["stops"], lane["stops"][1:]):
            a["to"] = min(a["to"], b["at"] - 1)  # two crossings close together: clear of the first before the second's line
    return out, [place for place, _ in found]


def check() -> None:
    def lane(a: tuple[float, float], b: tuple[float, float], v: float = 13.0) -> dict:
        n = round(math.dist(a, b) / STEP_M) + 1
        return {"line": np.column_stack([np.linspace(a[0], b[0], n), np.linspace(a[1], b[1], n), np.zeros(n)]), "v": np.full(n, v), "street": True, "trucks": False}

    none, far = np.zeros((0, 2)), np.array([[9e5, 9e5]])
    main = [lane((-200, -2.3), (200, -2.3)), lane((200, 2.3), (-200, 2.3))]
    side = [lane((2.3, -200), (2.3, 200), 11.0), lane((-2.3, 200), (-2.3, -200), 11.0)]
    out, places = crossings(main + side, far, np.array([[1.0, 1.0]]), none)
    assert len(places) == 1 and places[0]["lights"] and places[0]["turns"] == 2
    assert [s["turn"] for l in out for s in l["stops"]] == [0, 0, 1, 1], "each street's two ways go together"
    s = out[0]["stops"][0]
    assert abs(s["at"] * STEP_M - (200 - 2.3 - LINE_M)) < 2.1 and abs(s["to"] * STEP_M - (200 + 2.3 + PAST_M)) < 2.1
    left = {**lane((6.0, -200), (6.0, -6)), "into": (1, 98)}  # turns left into main[1] 6 m before that crosses the oncoming side[1]
    left["line"] = np.vstack([left["line"], [[6 - 2 * k * k / 25, -6 + 8.3 * k / 5, 0] for k in range(1, 6)], main[1]["line"][98]])
    left["v"] = np.full(len(left["line"]), 13.0)
    turns = [l["stops"][0]["turn"] for l in crossings([*main, side[1], left], far, np.array([[1.0, 1.0]]), none)[0]]
    assert turns[3] not in turns[:3], "a car that turns left does not get its green with the oncoming cars it goes on across"
    swerve = lane((-200, 2.0), (200, 2.0))
    swerve["line"][140:170, 1] = np.r_[np.linspace(2.0, -2.6, 15), np.linspace(-2.6, 2.0, 15)]  # a curve cut across the oncoming lane, 100 m from any street
    head_on = crossings([main[0], {**swerve, "line": swerve["line"][::-1]}], far, far, none)[0]
    assert head_on[0]["stops"] and head_on[1]["stops"], "lanes that meet head-on take turns, like 454 against 460 near s -1090"
    beside_ = [lane((-200, -1.8), (200, -1.8)), lane((-200, 1.8), (200, 1.8))]
    assert not meetings(beside_)[0], "two lanes side by side the same way do not meet"
    assert not meetings([beside_[0], {**beside_[1], "line": beside_[1]["line"][::-1]}])[0], "nor two opposite lanes a lane apart"
    shift = lane((-200, -1.8), (200, -1.8))
    shift["line"][90:, 1] = np.r_[np.linspace(-1.8, 1.8, 20), np.full(len(shift["line"]) - 110, 1.8)]
    assert not meetings([shift, lane((-200, 0.0), (200, 0.0))])[0], "nor one that eases across another going the same way"
    signs = [[l["halt"] for l in lane["stops"]] for lane in crossings(main + side, far, far, none)[0]]
    assert signs == [[False], [False], [True], [True]], "without lights or data the smaller street stops"
    assert all(s["halt"] for l in crossings(main + side, far, far, np.array([[-12.0, 0.0], [12.0, 0.0], [0.0, 12.0], [0.0, -12.0]]))[0] for s in l["stops"]), "signs on every side"
    out, places = crossings(main, np.array([[50.0, 0.0]]), np.array([[52.0, 1.0]]), none)
    assert len(places) == 1 and [len(l["stops"]) for l in out] == [1, 1], "lights where only a side street comes in"
    assert spans([100, 103, 260, 262]) == [(100, 103), (260, 262)] and spans(list(range(0, 400, 5))) == [(0, WIDEST_M // STEP_M)], "no crossing is as long as a street"
    lit = crossings(main + side, far, np.array([[1.0, 1.0]]), np.array([[-12.0, -2.0]]))[0]
    assert not any(s["halt"] for l in lit for s in l["stops"]), "lights come before a stop sign"
    ramp = [{**lane((-110, 200), (110, -200)), "street": False}, {**lane((0, 200), (0, -200)), "street": False}]
    turns = [l["stops"][0]["turn"] for l in crossings([*main, *ramp], far, np.array([[1.0, 1.0]]), none)[0]]
    assert len(set(turns[2:])) == 2 and turns[0] == turns[1], "two ramps' lanes that cross each other on a crossing go one after the other"
    assert not crossings(ramp, far, far, none)[1], "and make none of their own"
    ramp_in = [lane((2.3, -400), (2.3, 200), 9.0), lane((-2.3, 200), (-2.3, -400), 9.0)]  # an off-ramp at 9 m/s by the crossing,
    for r in ramp_in:  # 28 m/s up on the freeway, 150 m and more before it
        r["v"][np.hypot(*r["line"][:, :2].T) > 150] = 28.0
    halts = [[s["halt"] for s in l["stops"]] for l in crossings(main + ramp_in, far, far, none)[0]]
    assert halts == [[False], [False], [True], [True]], "a ramp fast far back still stops at the street it runs into"
    over = [{**l, "line": l["line"] + [0, 0, 6.0]} for l in side]
    assert not crossings(main + over, far, far, none)[1], "a bridge is no crossing"
    road = lane((-200, 0.0), (200, 0.0))
    bend = [(-16 + 16 * (1 - math.cos(a)), -16 + 16 * math.sin(a)) for a in np.linspace(0, math.pi / 2, 14)[1:]]
    turn_in = {**lane((-16, -200), (-16, -16)), "into": (0, 100)}  # a quarter turn of 16 m onto the road at x = 0
    turn_in["line"] = np.vstack([turn_in["line"], [[x, y, 0.0] for x, y in bend]])
    turn_in["v"] = np.full(len(turn_in["line"]), 13.0)
    on_road = crossings([road, turn_in], far, far, none)[0][0]["stops"]
    alongside = int(np.argmin(np.hypot(*(road["line"][:, :2] - turn_in["line"][-8, :2]).T)))
    assert on_road and on_road[0]["at"] <= alongside - LINE_M / STEP_M + 0.01, "a car waiting on the road stops before the corner's curve comes alongside"
    print("street_crossings checks pass")


if __name__ == "__main__":
    check()
