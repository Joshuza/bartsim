"""How the lanes of moving traffic join up, for road_traffic.py: no car may appear or vanish beside the track.

A lane that runs into another hands its cars over there, and one that leaves another gets its cars from it
(`into` and `from` in road_traffic.json; the sim's trafficFlow.js drives them). The way across is a smooth curve.
Cars change lane over CHANGE_S on a freeway, and turn the corner at a crossing of streets.

A lane here is a dict: `line` (n x 3, points STEP_M apart), `v` (the most a car does there, m/s), `street`, `trucks`,
and `inner` for the left one of a one-way street's two, which gives way to others first.

  tools/lidar/.venv/bin/python pipeline/lane_network.py   checks this file
"""
from __future__ import annotations

import math
from collections.abc import Callable
from typing import NamedTuple

import numpy as np
import shapely
from scipy.spatial import cKDTree

STEP_M = 2.0
MERGED_M, DECKS_M = 2.6, 2.5  # lanes this close side by side and in height have cars touching
SHARED_M = 2.5           # and this close the two are one road, for the cars to fall in line on
MEET_M = 6.0             # a ramp stops this far short of a freeway lane it is drawn through: half a car and half a lane
LINE_M = 8.0             # from a stop line to the middle of the first lane across: the kerb, a 3 m crosswalk and a metre
SAME_WAY = math.cos(math.radians(35))
PIECE_M = 45.0           # a piece of lane shorter than this between two others is left out
CHANGE_S = 4.0           # a lane change takes 4 to 6 s (Toledo and Zohar 2007, https://doi.org/10.3141/1999-08)
TURNING_MPS = 18.0       # lanes slower than this, streets and ramps, may end at a corner
REACH_M = 9.0            # a lane ends at most this far to the side of the one it joins: a ramp's gore, two lanes
CORNER_M = (7.0, 26.0)   # how far on the street turned into is from where the turn starts
WRONG_SIDE_M = 2.0       # round a corner, the next street starts on the side the car turns to, give or take this
ALONE_M = 200.0          # a lane that joins nothing has to be this long
SETTLED_M = 110.0        # a lane change over this near a crossing's line happens before the crossing: CHANGE_S and a queue of cars
HEAD_M = 60.0            # a lane that starts from nowhere this short a way before another runs into it starts there instead
LEAST_S, TURN_OFF = 1.1, 0.3  # LEAST_S and EXIT_SHARE in the sim's trafficFlow.js
TURN_OFF_FULL = 0.7     # cars that turn off onto a lane leave at least the rest of it to those that join further on
MOST_AN_HOUR = {"free": 1500, "lights": 700, "halt": 350}  # cars a lane may get (Highway Capacity Manual: 1,900 at most, for
                         # the share of the time its light is green; a stop sign lets fewer by; the rest is ASSUMED)
LOOP_R_M, LOOP_M = 5.5, 14.0  # a car turns round on a circle this big (a usual turning circle is 11 m across), over this much road,
TIGHT_M = 3.4            # or on one only as wide as its two lanes are apart, where there are more lanes beside them
BREAK_M, FAST_BREAK_M = 70.0, 135.0  # a street, and a freeway, goes on past a break this long
# Lane changes: links CHANGE_M long from a lane to the one beside it, NEXT_M to the side, every CHANGE_EVERY_M
# where the two run side by side and CHANGE_AFTER_M past each lane that joins the first. A link takes at most
# CHANGE_MOST of the cars passing; one that would take under CHANGE_LEAST is left out. 80 m at freeway speed is about 3 s, a usual lane change (ASSUMED).
NEXT_M = (2.9, 4.6)
CHANGE_M, CHANGE_EVERY_M, CHANGE_AFTER_M, CHANGE_CLEAR_M, CHANGE_MOST, CHANGE_LEAST = 80.0, 400.0, 60.0, 30.0, 0.4, 0.05
CHANGE_BEFORE_JOIN_M = 400.0  # nobody moves into a lane this close before a ramp joins it: they move out of it
# A lane drop (dropped_into): the lane beside is looked for this share of a lane change's length ahead, longest first, at
# least 24 m; at least DROP_SIDE_M to the side (nearer, the two are one lane); it must go on at least DROP_ON_M past
# where the curve meets it, or run into another; a lane that stops at a line within DROP_STOP_M of its end ends at a crossing.
DROP_AHEAD, DROP_SIDE_M, DROP_ON_M, DROP_STOP_M = (0.6, 0.35, 0.0), 2.0, 30.0, 30.0
TUNNEL_NEAR_M = 120.0   # a lane that ends this near before a freeway tunnel's mouth, or starts this near after one, goes through it
TUNNEL_EDGE_M = 1.2     # and at each dark panel its middle stays this much more than a car's half width inside the panel's edge

Blocked = Callable[[np.ndarray], bool]  # whether a car on this line would run into a column, a wall or a tunnel (lane_room.py)


def nowhere(line: np.ndarray) -> bool:
    return False


def headings(line: np.ndarray) -> np.ndarray:
    way = np.gradient(line[:, :2], axis=0)
    return way / np.maximum(np.hypot(*way.T), 1e-9)[:, None]


def length(lane: dict) -> float:
    return (len(lane["line"]) - 1) * STEP_M


class Places:
    """Every point of a set of lanes, to look up which lanes are near a place."""

    def __init__(self, lanes: list[dict]) -> None:
        self.point = np.vstack([np.zeros((0, 3)), *(lane["line"] for lane in lanes)])
        self.way = np.vstack([np.zeros((0, 2)), *(headings(lane["line"]) for lane in lanes)])
        self.lane = np.repeat(np.arange(len(lanes)), np.array([len(lane["line"]) for lane in lanes], int))
        self.at = np.concatenate([np.zeros(0, int), *(np.arange(len(lane["line"])) for lane in lanes)])
        self.tree = cKDTree(self.point[:, :2])

    def near(self, p: np.ndarray, reach: float) -> np.ndarray:
        found = np.array(self.tree.query_ball_point(p[:2], reach), int)
        return found[np.abs(self.point[found, 2] - p[2]) < DECKS_M]


def cut(lanes: list[dict]) -> list[dict]:
    """The lanes without the parts that lie on a longer one, whichever way that goes, and without those where a ramp is
    drawn through a freeway, so no two cars share a place. Streets and ramps may cross: street_crossings.py has them
    take turns."""
    if not lanes:
        return []
    every = Places(lanes)
    rank = np.argsort(np.argsort([length(lane) - 1e6 * lane.get("inner", False) for lane in lanes], kind="stable"))
    out = []
    street = np.array([lane["street"] for lane in lanes])[every.lane]
    pairs = every.tree.query_ball_point(every.point[:, :2], MEET_M)
    for k, lane in enumerate(lanes):
        free = np.ones(len(lane["line"]) + 2, bool)
        free[[0, -1]] = False
        for i in np.flatnonzero(every.lane == k):
            j = np.array(pairs[i])
            j = j[rank[every.lane[j]] > rank[k]]
            off, same = every.point[j] - every.point[i], every.way[j] @ every.way[i]
            side = np.abs(every.way[i, 0] * off[:, 1] - every.way[i, 1] * off[:, 0])
            free[every.at[i] + 1] = not np.any(np.where(np.abs(same) > SAME_WAY, (side < MERGED_M) & (np.hypot(off[:, 0], off[:, 1]) < 2 * MERGED_M),
                                                             ~(street[i] | street[j])) & (np.abs(off[:, 2]) < DECKS_M))
        for a, b in zip(np.flatnonzero(~free[:-1] & free[1:]), np.flatnonzero(free[:-1] & ~free[1:])):
            if (b - a) * STEP_M >= PIECE_M:
                out.append({**lane, "line": lane["line"][a:b], "v": lane["v"][a:b]})
    return out


def stop_short(lanes: list[dict]) -> list[dict]:
    """The lanes of a street that ends at another one, cut off at its stop line: they were drawn to the other's middle."""
    if not lanes:
        return []
    every = Places(lanes)
    street = np.array([lane["street"] for lane in lanes])[every.lane]
    out = []
    for k, lane in enumerate(lanes):
        n, keep = len(lane["line"]), [0, len(lane["line"])]
        way = headings(lane["line"])
        for end in (0, 1) if length(lane) > 3 * PIECE_M else ():
            if lane["v"][-end] > TURNING_MPS:
                continue
            last = range(0, 12) if end == 0 else range(n - 1, n - 13, -1)
            for i in last:
                j = every.near(lane["line"][i], 2.0)
                j = j[(every.lane[j] != k) & street[j]]
                if np.any(np.abs(every.way[j] @ way[i]) < 0.8):
                    keep[end] = i + round(LINE_M / STEP_M) if end == 0 else i - round(LINE_M / STEP_M)
        out.append({**lane, "line": lane["line"][keep[0]:keep[1]], "v": lane["v"][keep[0]:keep[1]]})
    return out


def bridge(p: np.ndarray, a: np.ndarray, q: np.ndarray, b: np.ndarray) -> np.ndarray:
    """The points of a curve from p, heading a, to q, heading b (a cubic Hermite), STEP_M apart, without p."""
    far = np.linalg.norm(q - p)
    turn = math.acos(float(np.clip(a[:2] @ b[:2], -1, 1)))
    pull = far * (1 + 0.1 * turn)
    t = np.linspace(0, 1, 101)[:, None]
    curve = (2 * t**3 - 3 * t**2 + 1) * p + (t**3 - 2 * t**2 + t) * pull * a + (3 * t**2 - 2 * t**3) * q + (t**3 - t**2) * pull * b
    at = np.r_[0, np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))]
    steps = np.linspace(0, at[-1], max(round(at[-1] / STEP_M), 1) + 1)[1:]
    return np.column_stack([np.interp(steps, at, curve[:, i]) for i in range(3)])


def chained(lanes: list[dict], blocked: Blocked = nowhere) -> list[dict]:
    """The lanes with each one that starts a little way on from another's end made one with it: a street goes on past
    a short break, or round a corner where its name changes. Not where a third lane runs between the two, or where
    the way across is `blocked`."""
    every, starts = Places(lanes), np.array([lane["line"][0] for lane in lanes])
    ways = [headings(lane["line"])[[0, -1]] for lane in lanes]
    links = []
    for k, lane in enumerate(lanes):
        off = starts - lane["line"][-1]
        on, left = off[:, :2] @ ways[k][1], ways[k][1][0] * off[:, 1] - ways[k][1][1] * off[:, 0]
        reach = BREAK_M if lane["street"] else FAST_BREAK_M
        for j in np.flatnonzero((np.hypot(on, left) < reach) & (np.abs(off[:, 2]) < DECKS_M) & (on > 0)):
            turn = float(ways[k][1] @ ways[j][0])
            straight = turn > 0.9 and abs(left[j]) < 2 + 0.15 * on[j]
            to_left = ways[k][1][0] * ways[j][0][1] - ways[k][1][1] * ways[j][0][0] > 0
            corner = -0.4 < turn <= 0.9 and (left[j] if to_left else -left[j]) > -WRONG_SIDE_M and np.hypot(on[j], left[j]) < CORNER_M[1] and lane["v"][-1] < TURNING_MPS
            if j != k and (straight or corner):
                links.append((not straight, abs(float(left[j])) + 0.1 * float(on[j]), k, j))  # the least to the side first
    after, before, made = {}, {}, []
    for _, _, k, j in sorted(links):
        if k in after or j in before:
            continue
        a, b = (np.r_[w, 0.0] for w in (ways[k][1], ways[j][0]))
        curve = bridge(lanes[k]["line"][-1], a, lanes[j]["line"][0], b)
        along = headings(np.vstack([lanes[k]["line"][-1], curve]))[1:]
        shared = any(np.any(every.way[n] @ w > SAME_WAY) for p, w in zip(curve, along) if len(n := every.near(p, 2.0)) and len(n := n[(every.lane[n] != k) & (every.lane[n] != j)]))
        path = shapely.LineString(np.vstack([lanes[k]["line"][-1], curve])[:, :2])
        # Two joins side by side may not cross. One across the other's way is another street's, and cars take turns there.
        if not shared and not any(path.intersects(other) and abs(a[:2] @ way) > 0.6 for other, way in made) and not blocked(np.vstack([lanes[k]["line"][-1], curve])):
            after[k], before[j] = (j, curve), k
            made.append((path, a[:2]))
    out, seen = [], set()
    for k in [*(k for k in range(len(lanes)) if k not in before), *range(len(lanes))]:
        if k in seen:
            continue
        seen.add(k)
        lane = lanes[k]
        while k in after and after[k][0] not in seen:
            k, curve = after[k]
            lane = made_one(lane, curve, lanes[k])
            seen.add(k)
        out.append(lane)
    return out


def across(lane: dict, every: Places, to: int) -> np.ndarray:
    """The curve from the end of a lane to a place on another one."""
    a, b = np.r_[headings(lane["line"])[-1], 0.0], np.r_[every.way[to], 0.0]
    return bridge(lane["line"][-1], a, every.point[to], b)


def clear(curve: np.ndarray, every: Places, own: tuple[int, int]) -> bool:
    """Whether a change of lane crosses no third lane."""
    return all(np.isin(every.lane[every.near(p, 1.8)], own).all() for p in curve)


def onward(lane: dict, every: Places, k: int, turns: tuple[str, ...], blocked: Blocked = nowhere) -> int | None:
    """The place in `every` where the cars at the end of a lane go on: along the nearest lane beside it that goes
    the same way, or round the corner into a street, whichever of `turns` ('right', 'left') is there first. Not where the
    way there is `blocked`."""
    p, way = lane["line"][-1], headings(lane["line"])[-1]
    change_m = max(CHANGE_S * lane["v"][-1], 24.0)
    j = every.near(p, change_m * 1.3)
    j = j[every.lane[j] != k]
    off = every.point[j, :2] - p[:2]
    on, left, same = off @ way, way[0] * off[:, 1] - way[1] * off[:, 0], every.way[j] @ way
    for ahead_m in (change_m, 0.6 * change_m, 0.35 * change_m):
        beside = np.flatnonzero((same > SAME_WAY) & (np.abs(on - ahead_m) < STEP_M) & (np.abs(left) < REACH_M + 0.1 * ahead_m))
        for i in beside[np.argsort(np.abs(left[beside]))]:
            curve = across(lane, every, int(j[i]))
            if clear(curve, every, (k, every.lane[j[i]])) and not blocked(np.vstack([p, curve])):
                return int(j[i])
    if lane["v"][-1] > TURNING_MPS:
        return None
    turned = way[0] * every.way[j, 1] - way[1] * every.way[j, 0]  # above 0: that street goes to the left
    for side in turns:
        sign = 1 if side == "left" else -1
        ok = (np.abs(same) < 0.8) & (turned * sign > 0.5) & (on > 3) & (np.hypot(*off.T) > CORNER_M[0]) & (np.hypot(*off.T) < CORNER_M[1])
        # A quarter circle: as far past the corner as the corner is ahead.
        round_m = np.abs(np.abs(left) - np.clip(on, 5.0, 11.0))
        ok &= (left * sign > 4) & (round_m < STEP_M)
        if ok.any():
            to = int(j[ok][np.argmin(round_m[ok] + 0.2 * on[ok])])
            if not blocked(np.vstack([p, across(lane, every, to)])):
                return to
    return None


def made_one(a: dict, curve: np.ndarray, b: dict) -> dict:
    """Lane a, the curve to lane b, and b from there on, as one lane."""
    v = np.linspace(a["v"][-1], b["v"][0], len(curve))
    return {"line": np.vstack([a["line"], curve[:-1], b["line"]]), "v": np.concatenate([a["v"], v[:-1], b["v"]]), "street": a["street"] and b["street"],
            "trucks": a["trucks"] and b["trucks"], "inner": a.get("inner", False) and b.get("inner", False)}


def headed(lanes: list[dict], blocked: Blocked = nowhere) -> list[dict]:
    """The lanes with the loose start of each one cut off where another lane runs into it soon after, and the two
    made one: there is nowhere for cars to come from on those few metres."""
    for _ in range(len(lanes)):
        every, backward = Places(lanes), Places(turned_round(lanes))
        for k, lane in enumerate(lanes):
            to = onward(lane, every, k, ("right", "left"), blocked)
            if to is None or every.at[to] * STEP_M > HEAD_M or onward(turned_round([lanes[every.lane[to]]])[0], backward, int(every.lane[to]), ("left",), blocked) is not None:
                continue
            j, at = int(every.lane[to]), int(every.at[to])
            rest = {**lanes[j], "line": lanes[j]["line"][at:], "v": lanes[j]["v"][at:]}
            if len(rest["line"]) * STEP_M < PIECE_M:
                continue
            lanes = [l for i, l in enumerate(lanes) if i not in (j, k)] + [made_one(lane, across(lane, every, to), rest)]
            break
        else:
            return lanes
    return lanes


def until_met(rest: dict, own: np.ndarray, every: Places) -> dict:
    """A side street's lane up to where it runs along a lane that has cars, or comes back to where it started from."""
    back, way = cKDTree(own[:, :2]), headings(rest["line"])
    for i in range(4, len(rest["line"])):
        j = every.near(rest["line"][i], MERGED_M)
        if np.any(np.abs(every.way[j] @ way[i]) > SAME_WAY) or (i > 15 and back.query(rest["line"][i, :2])[0] < 6):
            return {**rest, "line": rest["line"][:i], "v": rest["v"][:i]}
    return rest


def continued(lanes: list[dict], side: list[dict], in_sight: Callable[[np.ndarray], bool], used: set[int], blocked: Blocked = nowhere) -> list[dict]:
    """The lanes with each one that ends for no reason in sight of the track led on along the ordinary streets (`side`)
    until it is out of sight: straight on if it can, else round a corner. Each street is `used` once."""
    if not side:
        return lanes
    every, all_main = Places(side), Places(lanes)
    out = []
    for k, lane in enumerate(lanes):
        led = False
        while lane["v"][-1] < TURNING_MPS and in_sight(lane["line"][-1]) and (led or onward(lane, all_main, k, ("right", "left"), blocked) is None):
            p, way = lane["line"][-1], headings(lane["line"])[-1]
            j = every.near(p, CORNER_M[1])
            j = j[~np.isin(every.lane[j], list(used))]
            off = every.point[j, :2] - p[:2]
            on, left, same = off @ way, way[0] * off[:, 1] - way[1] * off[:, 0], every.way[j] @ way
            straight = (same > 0.9) & (np.abs(left) < 3.5) & (on > 8)
            corner = (np.abs(same) < 0.8) & (on > 3) & (np.abs(np.abs(left) - np.clip(on, 5.0, 11.0)) < STEP_M) & (np.sign(left) == np.sign(way[0] * every.way[j, 1] - way[1] * every.way[j, 0]))
            left_m = np.array([len(side[n]["line"]) for n in every.lane[j]]) - every.at[j]
            fit = np.where(left_m * STEP_M > PIECE_M, np.where(straight, 2.0, np.where(corner, 1.0, 0.0)) + 0.001 * np.minimum(left_m, 200), 0.0)
            if not len(fit) or fit.max() < 1:
                break
            to = int(j[np.argmax(fit)])
            if blocked(np.vstack([p, across(lane, every, to)])):
                break
            n, at = int(every.lane[to]), int(every.at[to])
            used.add(n)
            led = True
            rest = until_met({**side[n], "line": side[n]["line"][at:], "v": side[n]["v"][at:]}, lane["line"], all_main)
            if len(rest["line"]) * STEP_M < PIECE_M:
                break
            lane = {**made_one(lane, across(lane, every, to), rest), "trucks": False}
        out.append(lane)
    return out


def loop(p: np.ndarray, way: np.ndarray, q: np.ndarray, back: np.ndarray, radius: float) -> np.ndarray:
    """The points of a turn in the road, on a circle of this radius, from p, heading `way`, to q on its left, heading `back` the other way."""
    left = np.array([-way[1], way[0]])
    middle, t = (p[:2] + q[:2]) / 2 + way * LOOP_M, np.linspace(0, math.pi, 12)
    half = middle + radius * (np.sin(t)[:, None] * way - np.cos(t)[:, None] * left)
    half = np.column_stack([half, np.linspace(p[2], q[2], len(t))])
    out = np.vstack([p, bridge(p, np.r_[way, 0.0], half[0], np.r_[way, 0.0]), half[1:], bridge(half[-1], np.r_[-way, 0.0], q, np.r_[back, 0.0])])
    at = np.r_[0, np.cumsum(np.linalg.norm(np.diff(out, axis=0), axis=1))]
    steps = np.linspace(0, at[-1], round(at[-1] / STEP_M) + 1)[1:]
    return np.column_stack([np.interp(steps, at, out[:, i]) for i in range(3)])


def turned_back(lanes: list[dict], in_sight: Callable[[np.ndarray], bool], blocked: Blocked = nowhere) -> list[dict]:
    """The lanes with the two sides of a street that breaks off in sight of the track made one: the cars turn round
    there. The ground has no more street, so they cannot drive on, and they may not vanish."""
    spare = round((LOOP_M + LOOP_R_M) / STEP_M) + 1  # the turn is made before the end
    for _ in range(len(lanes)):
        every, backward = Places(lanes), Places(turned_round(lanes))
        loose_end = [k for k, l in enumerate(lanes) if l["v"][-1] < TURNING_MPS and in_sight(l["line"][-1]) and onward(l, every, k, ("right", "left"), blocked) is None]
        loose_start = [j for j, l in enumerate(lanes) if in_sight(l["line"][0]) and onward(turned_round([l])[0], backward, j, ("left",), blocked) is None]
        for k, j in ((k, j) for k in loose_end for j in loose_start if k != j):
            a, b = lanes[k], lanes[j]
            p, q, way, back = a["line"][-1], b["line"][0], headings(a["line"])[-1], headings(b["line"])[0]
            off = q[:2] - p[:2]
            if way @ back > -0.9 or abs(off @ way) > 25 or not 2 < way[0] * off[1] - way[1] * off[0] < 14 or abs(q[2] - p[2]) > DECKS_M or min(len(a["line"]), len(b["line"])) < 2 * spare:
                continue
            a = {**a, "line": a["line"][:-spare], "v": a["v"][:-spare]}
            first = int(np.argmin(np.abs((b["line"][:2 * spare, :2] - a["line"][-1, :2]) @ way)))
            b = {**b, "line": b["line"][first:], "v": b["v"][first:]}
            others = [shapely.LineString(l["line"][:, :2]) for i, l in enumerate(lanes) if i not in (j, k) and np.abs(l["line"][:, 2] - p[2]).min() < DECKS_M]
            half = float(np.hypot(*(b["line"][0] - a["line"][-1])[:2])) / 2
            turns = [loop(a["line"][-1], headings(a["line"])[-1], b["line"][0], headings(b["line"])[0], r) for r in (max(half, LOOP_R_M), max(half, TIGHT_M))]
            turn = next((t for t in turns if not blocked(t) and not any(shapely.LineString(t[2:-2, :2]).intersects(other) for other in others)), None)
            if turn is None:
                continue
            lanes = [l for i, l in enumerate(lanes) if i not in (j, k)] + [{**made_one(a, turn, b), "trucks": False}]
            break
        else:
            return lanes
    return lanes


def without_dead_ends(lanes: list[dict], in_sight: Callable[[np.ndarray], bool], blocked: Blocked, ahead_m: Callable[[dict], float]) -> list[dict]:
    """The lanes without those that end in sight of the track because something solid is `ahead_m` on, where the cars can
    neither change lane nor turn: they would pile up there, or vanish."""
    every, out = Places(lanes), []
    for k, lane in enumerate(lanes):
        p, way = lane["line"][-1], np.r_[headings(lane["line"])[-1], 0.0]
        ahead = p + np.arange(0, ahead_m(lane) + STEP_M, STEP_M)[:, None] * way
        if not (in_sight(p) and blocked(ahead) and onward(lane, every, k, ("right", "left"), blocked) is None):
            out.append(lane)
    return lanes if len(out) == len(lanes) else without_dead_ends(out, in_sight, blocked, ahead_m)  # others may have led into those


def turned_round(lanes: list[dict]) -> list[dict]:
    """The same lanes driven backwards, so that the way onto a lane is found like the way off it."""
    return [{**lane, "line": lane["line"][::-1], "v": lane["v"][::-1]} for lane in lanes]


def link(lanes: list[dict], blocked: Blocked = nowhere) -> list[dict]:
    """The lanes with `into` and `from`, (lane, which of its points), where their cars go and come from, and the
    curve there added to their line. A corner is only turned to the right off a street with traffic both ways,
    because a left turn would cross the cars coming the other way on the same light."""
    out, lead = [dict(lane) for lane in lanes], [0] * len(lanes)  # lead: points put before a lane's old start
    for back, end in ((False, "into"), (True, "from")):
        ways = turned_round(lanes) if back else lanes
        every = Places(ways)
        for k, lane in enumerate(ways):
            # Driven backwards, what was a right turn off the other street is a left turn onto it.
            to = onward(lane, every, k, ("left",) if back else ("right", "left"), blocked)
            if to is None:
                continue
            other, at = int(every.lane[to]), int(every.at[to])
            here = len(lanes[other]["line"]) - 1 - at if back else at
            if (here if back else len(lanes[other]["line"]) - 1 - here) * STEP_M < 30:
                continue  # nothing of the other lane is left to drive on, or to come from
            curve = across(lane, every, to)
            v = np.linspace(lane["v"][-1], ways[other]["v"][at], len(curve))
            line, speed = (out[k]["line"][::-1], out[k]["v"][::-1]) if back else (out[k]["line"], out[k]["v"])
            line, speed = np.vstack([line, curve]), np.r_[speed, v]
            out[k] = {**out[k], "line": line[::-1] if back else line, "v": speed[::-1] if back else speed, end: (other, here)}
            if back:
                lead[k] = len(curve)
    for lane in out:
        for end in ("into", "from"):
            if end in lane:
                other, at = lane[end]
                lane[end] = (other, at + lead[other])
    return out


def merged_before(lanes: list[dict], stopped: list[dict]) -> list[dict]:
    """The lanes before they were linked (`lanes`), with each one that would change lane just past a crossing ended
    before it instead: cars let go side by side at a green light have no room to fall in line. stopped: the same
    lanes linked and with their stops."""
    out = []
    for k, (lane, linked) in enumerate(zip(lanes, stopped)):
        n = len(linked["line"])
        late = [s for s in linked["stops"] if (n - s["at"]) * STEP_M < SETTLED_M]
        bent = headings(linked["line"])[[-14, -1]]
        if "into" not in linked or not late or bent[0] @ bent[1] < 0.7:
            out.append(lane)
            continue
        lead = next((i for i in range(n) if np.array_equal(linked["line"][i], lane["line"][0])), 0)
        end = int(late[0]["at"]) - lead - round(SETTLED_M / STEP_M)
        if end * STEP_M > PIECE_M:
            out.append({**lane, "line": lane["line"][:end], "v": lane["v"][:end]})
        elif "from" in linked:
            out.append(lane)  # its cars come off another lane, so it cannot be left out
    return out


def worth_driving(lanes: list[dict]) -> list[dict]:
    """The lanes without the short scraps that nothing joins: a car there would come from nowhere and go nowhere."""
    while True:
        linked = {lane[end][0] for lane in lanes for end in ("into", "from") if end in lane}
        keep = [k for k, lane in enumerate(lanes) if k in linked or ("into" in lane) + ("from" in lane) + (length(lane) > ALONE_M) > 0]
        if len(keep) == len(lanes):
            return lanes
        new = {k: i for i, k in enumerate(keep)}
        lanes = [{**lanes[k], **{end: (new[lanes[k][end][0]], lanes[k][end][1]) for end in ("into", "from") if end in lanes[k]}} for k in keep]


def dropped_into(lanes: list[dict], blocked: Blocked = nowhere) -> list[dict]:
    """The lanes with each one that ends in the open beside a lane going the same way that carries on (a lane drop) run
    into that one, over a curve like a lane change's, the longest of DROP_AHEAD that is clear. Its cars merge into gaps
    there. Without it they stood at the end while it was seen: 41 cars beside MacArthur in the lane nearest the track, the
    lane beside it free (lane 156, which link() left without a way on). Not a lane that ends at a stop line,
    nor beside one that ends there too, where the road itself ends."""
    every = Places(lanes)
    out = list(lanes)
    for k, lane in enumerate(lanes):
        n = len(lane["line"])
        if "into" in lane or lane.get("change") or any((n - 1 - s["at"]) * STEP_M < DROP_STOP_M for s in lane.get("stops", [])):
            continue
        p, way = lane["line"][-1], headings(lane["line"])[-1]
        change_m = max(CHANGE_S * lane["v"][-1], 24.0)
        j = every.near(p, change_m * 1.3)
        j = j[every.lane[j] != k]
        off = every.point[j, :2] - p[:2]
        on, left, same = off @ way, way[0] * off[:, 1] - way[1] * off[:, 0], every.way[j] @ way
        done = False
        for share in DROP_AHEAD:
            ahead_m = max(share * change_m, 24.0)
            near = np.flatnonzero((same > SAME_WAY) & (np.abs(on - ahead_m) < STEP_M) & (np.abs(left) > DROP_SIDE_M) & (np.abs(left) < REACH_M))
            for i in near[np.argsort(np.abs(left[near]))]:
                other, at = int(every.lane[j[i]]), int(every.at[j[i]])
                if (len(lanes[other]["line"]) - 1 - at) * STEP_M < DROP_ON_M and "into" not in lanes[other]:
                    continue  # that lane ends here too: the road ends
                curve = across(lane, every, int(j[i]))
                if not clear(curve, every, (k, other)) or blocked(np.vstack([p, curve])):
                    continue
                v = np.linspace(lane["v"][-1], lanes[other]["v"][at], len(curve))
                out[k] = {**lane, "line": np.vstack([lane["line"], curve]), "v": np.r_[lane["v"], v], "into": (other, at)}
                done = True
                break
            if done:
                break
    return out


class Mouth(NamedTuple):
    """Where a freeway runs into a tunnel that the models close (build_open_air_freeway.tunnel_mouth): the middle of the dark
    panel, the way into the tunnel, the road's height there and half the panel's width."""
    panel: np.ndarray
    into: np.ndarray
    z: float
    half: float

    def place(self, p: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """How far places are past the panel into the tunnel, and to its left looking in."""
        off = np.atleast_2d(p)[:, :2] - self.panel
        return off @ self.into, self.into[0] * off[:, 1] - self.into[1] * off[:, 0]


def through_tunnels(lanes: list[dict], tunnels: list[tuple[Mouth, Mouth]], half_car: float = 0.9) -> list[dict]:
    """The lanes with each that ends before the mouth where a freeway goes into a tunnel made one with the lane that starts
    at its other mouth, the first from the left with the first, over a curve through the hill: their cars drive into the
    dark panel and come out of the other one. Before, they stood at their lanes' end in front of it while it was seen, up
    to 85 in a queue beside Daly City, where I-280 goes under CA 1. The way through is under the hill, so the
    models are not asked."""
    fed = {lane["into"][0] for lane in lanes if "into" in lane and lane["into"][1] * STEP_M < TUNNEL_NEAR_M}  # their starts have cars already
    joins: dict[int, int] = {}
    curves: dict[int, np.ndarray] = {}
    for a, b in tunnels:
        def lined(mouth: Mouth, tip: int, sign: int) -> list[int]:
            found = []
            for k, lane in enumerate(lanes):
                if lane.get("change") or (tip and "into" in lane) or (not tip and (k in fed or "from" in lane)):
                    continue
                past, left = mouth.place(lane["line"][-1 if tip else 0])
                way = headings(lane["line"])[-1 if tip else 0]
                if -TUNNEL_NEAR_M < past[0] <= 0 and abs(left[0]) < mouth.half and sign * (way @ mouth.into) > SAME_WAY:
                    found.append(k)
            return sorted(found, key=lambda k: -sign * mouth.place(lanes[k]["line"][-1 if tip else 0])[1][0])
        ins, outs = lined(a, -1, 1), lined(b, 0, -1)
        if len(ins) != len(outs):
            print(f"  a tunnel's {len(ins)} lanes in and {len(outs)} out do not pair; they stop at its mouths")
            continue
        for k, other in zip(ins, outs):
            p, q = lanes[k]["line"][-1], lanes[other]["line"][0]
            curve = bridge(p, np.r_[headings(lanes[k]["line"])[-1], 0.0], q, np.r_[headings(lanes[other]["line"])[0], 0.0])[:-1]
            along = np.cumsum(np.linalg.norm(np.diff(np.vstack([p, curve, q])[:, :2], axis=0), axis=1))[:-1]
            at = [along[np.abs(m.place(curve)[0]).argmin()] for m in (a, b)]
            curve[:, 2] = np.interp(along, [0.0, *at, along[-1]], [p[2], a.z, b.z, q[2]])
            edge = [abs(m.place(curve)[1][np.abs(m.place(curve)[0]).argmin()]) for m in (a, b)]
            if max(edge) > min(a.half, b.half) - half_car - TUNNEL_EDGE_M:
                print(f"  lane {k} would pass {max(edge):.1f} m from a tunnel's middle, over its panel's edge; it stops at the mouth")
                continue
            joins[k], curves[k] = other, curve
    return joined_through(lanes, joins, curves)


def joined_through(lanes: list[dict], joins: dict[int, int], curves: dict[int, np.ndarray]) -> list[dict]:
    """The lanes with each k in joins followed by its curve and the lane joins[k], that lane left out and the ends of every
    other lane that pointed into it pointed into the joined one instead, as far along."""
    if not joins:
        return lanes
    gone = set(joins.values())
    new = np.cumsum([0] + [k not in gone for k in range(len(lanes))])[:-1]  # each kept lane's new number
    moved = {other: (k, len(lanes[k]["line"]) + len(curves[k])) for k, other in joins.items()}  # where a gone lane's points went
    def to(end: tuple) -> tuple:
        k, shift = moved.get(end[0], (end[0], 0))
        return (int(new[k]), end[1] + shift, *end[2:])
    out = []
    for k, lane in enumerate(lanes):
        if k in gone:
            continue
        if k in joins:
            tail, shift = lanes[joins[k]], moved[joins[k]][1]
            lane = {key: v for key, v in lane.items() if key != "into"}
            lane.update({"line": np.vstack([lanes[k]["line"], curves[k], tail["line"]]),
                         "v": np.r_[lanes[k]["v"], np.linspace(lanes[k]["v"][-1], tail["v"][0], len(curves[k])), tail["v"]],
                         "stops": [*lane.get("stops", []), *({**st, "at": st["at"] + shift, "to": st["to"] + shift} for st in tail.get("stops", []))]})
            lane.update({end: tail[end] for end in ("into",) if end in tail})
        out.append({**lane, **{end: to(lane[end]) for end in ("into", "from") if end in lane}})
    return out


def joined_at(lanes: list[dict], i: int, j: int, part: np.ndarray) -> bool:
    """Whether lanes i and j are together on this stretch because one joins or leaves the other there, or both a third."""
    for end, tip in (("into", -1), ("from", 0)):
        for (x, y), on in (((i, j), part[:, 1]), ((j, i), part[:, 0])):
            if end in lanes[x] and lanes[x][end][0] == y and on.min() - 20 < lanes[x][end][1] < on.max() + 20:
                return True
        if end in lanes[i] and end in lanes[j] and lanes[i][end][0] == lanes[j][end][0] and abs(lanes[i][end][1] - lanes[j][end][1]) < 20:
            tips = [abs((part[-1, k] if tip else part[0, k]) - (len(lanes[x]["line"]) - 1 if tip else 0)) for k, x in enumerate((i, j))]
            if min(tips) < 20:
                return True
    return False


def beside(lanes: list[dict]) -> list[list[tuple[int, int, int, float]]]:
    """For each lane the stretches where another one that it does not join lies on it: (that lane, first and last point
    here, how much further along this one is). The cars of both fall in line there (the sim's trafficFlow.js)."""
    every = Places(lanes)
    pairs = np.array(sorted(every.tree.query_pairs(SHARED_M)), int).reshape(-1, 2)
    a, b = pairs.T
    same = (every.lane[a] != every.lane[b]) & (np.abs(every.point[a, 2] - every.point[b, 2]) < DECKS_M) & (np.einsum("ij,ij->i", every.way[a], every.way[b]) > SAME_WAY)
    found: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for i, j in zip(a[same], b[same]):
        i, j = (i, j) if every.lane[i] < every.lane[j] else (j, i)
        found.setdefault((int(every.lane[i]), int(every.lane[j])), []).append((int(every.at[i]), int(every.at[j])))
    out: list[list[tuple[int, int, int, float]]] = [[] for _ in lanes]
    for (i, j), places in found.items():
        at = np.array(sorted(places))
        for part in np.split(at, np.flatnonzero(np.diff(at[:, 0]) > 10) + 1):
            if len(set(part[:, 0])) < 4 or joined_at(lanes, i, j, part):
                continue
            on = float(np.median(part[:, 0] - part[:, 1]))
            out[i].append((j, int(part[:, 0].min()), int(part[:, 0].max()), on))
            out[j].append((i, int(part[:, 1].min()), int(part[:, 1].max()), -on))
    return out


def followed(events: list[list[tuple[float, int, int]]], start: np.ndarray, shares: list[float], cap: np.ndarray) -> tuple[np.ndarray, ...]:
    """Each lane's cars an hour followed along it (events: where lanes join and leave it, in order): those that start on
    it or turn onto it, the most that pass any point of it, and for each lane that leaves another, the cars passing
    where it starts and those that join the other after it. A lane's cars come on at its start, and the share of
    those passing that takes a way off goes, at most `cap` of the lane it turns onto. Also, for each lane that joins
    another, the cars on the other just before it."""
    n = len(events)
    own, out = start.copy(), np.zeros(n)
    for _ in range(30):  # far enough for the cars to come through every lane of a chain
        turned, left, busiest, passing, later, met = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n)
        for a in range(n):
            cars = busiest[a] = own[a]
            leaving = []
            for _, joins, k in events[a]:
                if joins:
                    met[k] = cars
                    cars += out[k]
                    for j in leaving:
                        later[j] += out[k]
                    continue
                passing[k] = cars
                took = min(shares[k] * cars, cap[k])
                turned[k] += took
                cars -= took
                leaving.append(k)
                busiest[a] = max(busiest[a], cars)
            busiest[a] = max(busiest[a], cars)
            left[a] = cars
        own, out = start + turned, left
    return own, busiest, passing, later, met


def lane_events(lanes: list[dict]) -> list[list[tuple[float, int, int]]]:
    """Along each lane, in order: (where, 1 if a lane joins it there or 0 if one leaves, which lane)."""
    events: list[list[tuple[float, int, int]]] = [[] for _ in lanes]
    for k, lane in enumerate(lanes):
        if "into" in lane:
            events[lane["into"][0]].append((lane["into"][1], 1, k))
        if "from" in lane:
            events[lane["from"][0]].append((lane["from"][1], 0, k))
    for row in events:
        row.sort()
    return events


def evened(lanes: list[dict], usual: list[float], added: list[bool], least: float, most: float) -> list[float]:
    """The share of the cars passing that take each lane `added` beside the one it leaves: enough that the two carry
    alike once the lanes that join the old one after the split have come on, between `least` and `most`; and of each
    lane change (lane_changes(), "change" in it), half the difference between its two lanes there, at most CHANGE_MOST.
    The sim changes no lanes but by these links, so a lane added beside one that ramps then join kept a car in twenty,
    the ramps' cars all in the old lane. TURN_OFF for every other way off."""
    change = [bool(lane.get("change")) for lane in lanes]
    shares = [least if a else 0.0 if c else TURN_OFF for a, c in zip(added, change)]
    start = np.array([0.0 if "from" in lane else 3600 / (LEAST_S + gap) for lane, gap in zip(lanes, usual)])
    events, cap = lane_events(lanes), np.full(len(lanes), np.inf)
    for _ in range(12):
        _, _, passing, later, met = followed(events, start, shares, cap)
        new = []
        for k, (a, c, old) in enumerate(zip(added, change, shares)):
            if a and passing[k] > 0:
                new.append(min(most, max(least, (passing[k] + later[k]) / (2 * passing[k]))))
            elif c and passing[k] > 0:  # half the difference between this lane's cars and the other's where it joins
                new.append(min(CHANGE_MOST, max(0.0, (passing[k] - met[k]) / (2 * passing[k]))))
            else:
                new.append(old)
        shares = [0.5 * (o + n) if c else n for o, n, c in zip(shares, new, change)]  # changes halfway, as they feed each other
    return shares


def next_to(lanes: list[dict]) -> list[tuple[int, int, int, int, np.ndarray]]:
    """The stretches where lane j runs one lane to the side of lane i, the same way at the same height: (i, j, first and
    last point of i, and for each point of i between them the nearest of j)."""
    every = Places(lanes)
    pairs = np.array(sorted(every.tree.query_pairs(NEXT_M[1])), int).reshape(-1, 2)
    a, b = pairs.T if len(pairs) else (np.zeros(0, int), np.zeros(0, int))
    apart = np.hypot(*(every.point[a, :2] - every.point[b, :2]).T)
    same = ((every.lane[a] != every.lane[b]) & (apart > NEXT_M[0]) & (np.abs(every.point[a, 2] - every.point[b, 2]) < DECKS_M)
            & (np.einsum("ij,ij->i", every.way[a], every.way[b]) > math.cos(math.radians(10))))
    found: dict[tuple[int, int], dict[int, tuple[float, int]]] = {}
    for x, y, d in zip(a[same], b[same], apart[same]):
        for p, q in ((x, y), (y, x)):
            near = found.setdefault((int(every.lane[p]), int(every.lane[q])), {})
            at, on = int(every.at[p]), int(every.at[q])
            if at not in near or d < near[at][0]:
                near[at] = (d, on)
    out = []
    for (i, j), near in found.items():
        at = np.array(sorted(near))
        for part in np.split(at, np.flatnonzero(np.diff(at) > 3) + 1):
            if (part[-1] - part[0]) * STEP_M < CHANGE_M + 2 * CHANGE_CLEAR_M:
                continue
            on = np.array([near[p][1] for p in range(part[0], part[-1] + 1) if p in near])
            if len(on) == part[-1] - part[0] + 1:  # where one tapers off the other its nearest point may step back
                out.append((i, j, int(part[0]), int(part[-1]), np.maximum.accumulate(on)))
    return out


def lane_changes(lanes: list[dict], blocked: Blocked = nowhere) -> list[dict]:
    """Links for the cars to change lanes by (NEXT_M, CHANGE_M): each leaves its lane and joins the one beside it, its
    line easing across between the two, so the sim's cars turn their noses gently and fall in line where it joins."""
    n = round(CHANGE_M / STEP_M)
    joins: dict[int, list[int]] = {}
    for lane in lanes:
        if "into" in lane:
            joins.setdefault(lane["into"][0], []).append(lane["into"][1])
    out = []
    for i, j, first, last, on in next_to(lanes):
        if lanes[i]["street"] or lanes[j]["street"]:
            continue  # on a street a car changing lanes in a queue at the lights held both lanes up (trial)
        clear = round(CHANGE_CLEAR_M / STEP_M)
        starts = set(range(first + clear, last - n - clear + 1, round(CHANGE_EVERY_M / STEP_M)))
        starts |= {at + round(CHANGE_AFTER_M / STEP_M) for at in joins.get(i, []) if first + clear <= at + round(CHANGE_AFTER_M / STEP_M) <= last - n - clear}
        stops = [(s["at"] - clear, s["to"] + clear) for s in lanes[i]["stops"]]
        stops += [(first + int(np.searchsorted(on, s["at"])) - clear, first + int(np.searchsorted(on, s["to"])) + clear) for s in lanes[j]["stops"]]
        ramps = joins.get(j, [])
        before = round(CHANGE_BEFORE_JOIN_M / STEP_M)
        last_p = -n
        for p in sorted(starts):
            if p - last_p < n or any(a < p + n and p < b for a, b in stops):
                continue  # one change at a time, and none across a stop line or a crossing
            if any(0 <= at - on[p - first + n] <= before for at in ramps):
                continue
            last_p = p
            ease = np.linspace(0, 1, n + 1)
            ease = ease * ease * (3 - 2 * ease)
            here, there = lanes[i]["line"][p : p + n + 1], lanes[j]["line"][on[p - first : p - first + n + 1]]
            line = here * (1 - ease)[:, None] + there * ease[:, None]
            if blocked(line):
                continue
            v = np.minimum(lanes[i]["v"][p : p + n + 1], lanes[j]["v"][on[p - first : p - first + n + 1]])
            out.append({"line": line, "v": v, "street": lanes[i]["street"], "trucks": lanes[i]["trucks"] and lanes[j]["trucks"],
                        "stops": [], "change": True, "from": (i, p), "into": (j, int(on[p - first + n]))})
    return out


def gaps(lanes: list[dict], usual: list[float], shares: list[float] | None = None) -> list[float]:
    """The seconds between the cars each lane starts with: the `usual`, or longer where several lanes run together
    into one that could not take all their cars, so no queue grows without end. A lane's own cars pass all its stops;
    those that join it pass only the stops from the first join on, so a stop sign where a side street starts does not
    hold back the main street's cars that join further on. `shares`: of the cars passing where a lane
    starts off another, how many take it (TURN_OFF unless given, the sim's EXIT_SHARE).

    Each lane's cars are followed along it: they come on at its start, leave by each way off it and grow by each lane
    that joins it, and what a lane can take is weighed against the most that pass any point of it. Counted as a sum
    over the whole lane, a lane that leaves another and runs back into it further on (a passing lane) counted the
    same cars twice, and its road was cut to a car every 47 s."""
    def most(stops: list[dict]) -> float:
        return min([MOST_AN_HOUR["free"], *(MOST_AN_HOUR["halt" if s["halt"] else "lights"] for s in stops)])

    n = len(lanes)
    shares = shares or [TURN_OFF] * n
    first_join = {}
    for lane in lanes:
        if "into" in lane:
            b, at = lane["into"]
            first_join[b] = min(first_join.get(b, at), at)
    own_most = np.array([most(lane["stops"]) for lane in lanes])
    all_most = np.array([most([s for s in lane["stops"] if s.get("at", 0) >= first_join.get(k, 0)]) for k, lane in enumerate(lanes)])
    start = np.array([0.0 if "from" in lane else 3600 / (LEAST_S + gap) for lane, gap in zip(lanes, usual)])
    into = [(k, lane["into"][0]) for k, lane in enumerate(lanes) if "into" in lane]
    events = lane_events(lanes)

    def flow(share: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """The cars an hour that start on each lane or turn onto it, and the most that pass any point of it."""
        own, busiest, *_ = followed(events, start * share, shares, TURN_OFF_FULL * own_most)
        return own, busiest

    share = np.ones(len(lanes))
    for _ in range(6):
        own, _ = flow(share)
        share *= np.minimum(1.0, own_most / np.maximum(own, 1e-9))
        _, cars = flow(share)
        room = np.minimum(1.0, all_most / np.maximum(cars, 1e-9))
        for _ in range(30):
            for a, b in into:
                room[a] = min(room[a], room[b])
        share *= room
    return [gap if s > 0.999 else round(float(3600 / (3600 / (LEAST_S + gap) * s) - LEAST_S), 1) for gap, s in zip(usual, share)]


def check_dead_ends() -> None:
    x = np.arange(0, 401, STEP_M)
    lane = {"line": np.column_stack([x, 0 * x, 0 * x]), "v": np.full(len(x), 28.0), "street": False, "trucks": True}
    feeder = {**lane, "line": lane["line"][:100] + [0, 3.66, 0], "v": lane["v"][:100]}
    wall = lambda line: bool(((line[:, 0] > 490) & (np.abs(line[:, 1]) < 2)).any())  # noqa: E731
    kept = lambda lanes, seen: len(without_dead_ends(lanes, lambda p: seen, wall, lambda lane: 100.0))  # noqa: E731
    assert kept([lane], True) == 0 and kept([lane], False) == 1, "no cars on a lane that ends at a wall, unless it is out of sight"
    alongside = {**lane, "line": np.column_stack([x + 100, 0 * x - 3.66, 0 * x])}
    assert kept([lane, alongside], True) == 2, "one with a lane beside it stays"
    assert kept([feeder], True) == 1, "and so does one that ends where there is no wall"


def check() -> None:
    check_dead_ends()

    def lane(*corners: tuple[float, float], v: float = 13.0, street: bool = True) -> dict:
        c = np.array(corners, float)
        at = np.r_[0, np.cumsum(np.hypot(*np.diff(c, axis=0).T))]
        steps = np.linspace(0, at[-1], round(at[-1] / STEP_M) + 1)
        line = np.column_stack([np.interp(steps, at, c[:, 0]), np.interp(steps, at, c[:, 1]), np.zeros(len(steps))])
        return {"line": line, "v": np.full(len(line), v), "street": street, "trucks": False}

    road, ramp = lane((0, 0), (2000, 0), v=28, street=False), lane((200, -80), (600, 0), (900, 0), v=20, street=False)
    pieces = cut([road, ramp])
    assert len(pieces) == 2 and -3.8 < pieces[1]["line"][-1, 1] < -MERGED_M, "the ramp stops where it would share the lane"
    joined = link(pieces)[1]
    assert joined["into"][0] == 0 and np.allclose(joined["line"][-1], [joined["into"][1] * STEP_M, 0, 0]), "and then runs on into it"
    assert np.abs(np.diff(np.unwrap(np.arctan2(*headings(joined["line"]).T[::-1]))))[-40:].max() < 0.02, "without a kink"
    hooked = chained([lane((0, 0), (100, 0)), lane((112, 14), (112, -300))])
    assert len(hooked) == 2, "a car that turns right does not first swing out to a street that starts on its left"
    whole = chained([lane((0, 0), (100, 0)), lane((130, 1), (300, 1)), lane((300, 60), (100, 60))])
    assert sorted(len(l["line"]) for l in whole) == [101, 151], "a street goes on past a short break, and no lane turns back on itself"
    east, west = lane((-300, -2.3), (300, -2.3)), lane((300, 2.3), (-300, 2.3))
    up, down = lane((2.3, -300), (2.3, 0)), lane((-2.3, 0), (-2.3, -300))  # a side street that ends at the main one
    net = link(stop_short([east, west, up, down]))
    assert "into" not in net[0] and net[2]["into"][0] == 0 and net[2]["line"][-1, 0] > 8, "the side street's cars turn right, with the near lane"
    assert net[3]["from"][0] == 0 and net[3]["line"][0, 0] < -8, "and it gets its cars from the near lane, by a right turn"
    other, at = net[3]["from"]
    assert np.allclose(net[other]["line"][at], net[3]["line"][0]), "the two lanes meet where they say"
    main, quiet = lane((0, 0), (100, 0)), [lane((104, 0), (400, 0), v=11.0), lane((104, 5), (104, 300))]
    led = continued([main], quiet, lambda p: p[0] < 300, set())[0]
    assert led["line"][-1, 0] == 400 and abs(led["line"][-1, 1]) < 0.01, "a main street's cars drive on down the ordinary street it becomes"
    ends = turned_back([lane((0, -2.3), (200, -2.3)), lane((204, 2.3), (0, 2.3))], lambda p: p[0] > 100)
    assert len(ends) == 1 and ends[0]["line"][:, 0].max() < 201 and np.linalg.norm(np.diff(ends[0]["line"][:, :2], axis=0), axis=1).max() < 2.6, "cars turn round where a street breaks off"
    shared = beside([lane((0, 0), (400, 0)), lane((100, 1), (300, 1)), lane((300, 2), (100, 2))])
    assert shared[0] == [(1, 49, 151, 50.0)] and shared[1][0][3] == -50 and not shared[2], "two lanes on one road, and one that goes the other way"
    ways = [{"stops": []}, {"stops": [], "into": (0, 50)}, {"stops": [], "into": (0, 80)}, {"stops": []}]
    thin = gaps(ways, [3.0] * 4)
    assert thin[3] == 3.0 and all(1490 / 3 < 3600 / (LEAST_S + g) < 1510 / 3 for g in thin[:3]), "three lanes that become one share what it can take"
    fed = gaps([{"stops": []}, {"stops": [{"halt": True}], "from": (0, 5)}, {"stops": [], "into": (1, 20)}], [0.5, 3.0, 3.0])
    assert fed[2] < 60, "a lane that others turn off onto still leaves room for the cars that join it"
    side = gaps([{"stops": [{"halt": True, "at": 5}]}, {"stops": [], "into": (0, 60)}], [3.0, 3.0])
    assert side[1] == 3.0 and 9 < side[0] < 9.5, "a stop sign near a side street's start holds back its own cars, not the main street's that join after it"
    straight = lambda side: {"line": np.column_stack([np.arange(0, 600.1, STEP_M), np.full(301, side), np.zeros(301)]), "v": np.full(301, 29.0),  # noqa: E731
                             "street": False, "trucks": True, "stops": []}
    changes = lane_changes([straight(0.0), straight(3.66)])
    assert {c["from"][0] for c in changes} == {0, 1} and all(c["into"][0] == 1 - c["from"][0] for c in changes), "cars change lanes both ways"
    for c in changes:
        side = np.diff(c["line"][:, 1]) / np.diff(c["line"][:, 0])
        assert abs(c["line"][-1, 1] - (3.66 if c["into"][0] else 0)) < 0.01 and np.abs(side).max() < 0.08, "easing across, the nose turned 5 degrees at most"
    assert not lane_changes([straight(0.0), {**straight(3.66), "stops": [{"at": 0, "to": 300}]}]), "none where the other lane stops"
    ramp = {**straight(10.0), "line": straight(10.0)["line"][:50], "into": (1, 290)}
    into_ramped = [c["into"][1] for c in lane_changes([straight(0.0), straight(3.66), ramp]) if c["into"][0] == 1]
    assert into_ramped and all(290 - at > CHANGE_BEFORE_JOIN_M / STEP_M for at in into_ramped), "nobody moves into a lane just before a ramp joins it"
    busy = [{"stops": []}, {"stops": [], "from": (0, 20)}, {"stops": [], "from": (0, 30), "into": (1, 50), "change": True}]
    assert abs(evened(busy, [3.0, 1e9, 1e9], [False, True, False], 0.0, 0.0)[2] - CHANGE_MOST) < 0.01, "a lane alone feeds its empty neighbour the most a change takes"
    passing = gaps([{"stops": []}, {"stops": [], "from": (0, 100)}, {"stops": [], "into": (0, 400)}], [3.0] * 3)
    assert passing[0] == 3.0, "a lane that leaves another and runs back into it counts its cars once"
    added = [{"stops": []}, {"stops": [], "from": (0, 50)}, {"stops": [], "into": (0, 100)}]
    assert evened(added, [3.0] * 3, [False, True, False], 0.5, 0.9)[1] == 0.9, "a lane added before a ramp joins takes most of the old lane's cars"
    assert evened(added[:2], [3.0] * 2, [False, True], 0.5, 0.9)[1] == 0.5, "and half of them where none joins"
    assert not chained([]) and not beside([])
    # a lane that ends beside one going on runs into it, as a merge; where both end, the road ends.
    on, drop = lane((0, 0), (1500, 0), v=30, street=False), lane((0, -3.7), (800, -3.7), v=30, street=False)
    merged = dropped_into([on, drop])[1]
    assert merged["into"][0] == 0 and np.allclose(merged["line"][-1], [merged["into"][1] * STEP_M, 0, 0]), "the dropped lane runs into the one beside it"
    assert 800 + 24 <= merged["into"][1] * STEP_M <= 800 + 0.6 * CHANGE_S * 30 + 2 and np.abs(np.diff(merged["line"][:, 1])).max() < 0.3, "over a lane change's curve"
    both = dropped_into([lane((0, 0), (800, 0), v=30, street=False), lane((0, -3.7), (800, -3.7), v=30, street=False)])
    assert not any("into" in l for l in both), "where both lanes end, neither runs into the other"
    stopped = dropped_into([on, {**drop, "stops": [{"at": len(drop["line"]) - 5}]}])
    assert "into" not in stopped[1], "a lane that ends at a stop line is left as it is"
    # the lanes that end before a closed tunnel's mouth go through it into the ones that start at the other.
    east = np.array([1.0, 0.0])
    tunnel = [(Mouth(np.array([1000.0, 0.0]), east, 5.0, 8.2), Mouth(np.array([1230.0, 0.0]), -east, 4.0, 8.2))]
    ins = [lane((0, y), (950, y), v=30, street=False) for y in (3.7, 0.0)]
    outs = [lane((1270, y), (2000, y), v=30, street=False) for y in (0.0, 3.7)]
    ramp = {**lane((1500, 9.0), (1600, 3.7), v=30, street=False), "into": (3, 200)}  # a ramp that joins one of them further on
    through = through_tunnels([*ins, *outs, ramp], tunnel)
    assert len(through) == 3 and np.allclose(through[0]["line"][-1], outs[1]["line"][-1]) and np.allclose(through[1]["line"][-1], outs[0]["line"][-1]), "the left lane in goes on as the left lane out, as one lane"
    assert through[2]["into"] == (0, 200 + len(ins[0]["line"]) + round(320 / STEP_M) - 1), "a ramp into a lane out joins the one lane as far along"
    hidden = through[0]["line"][len(ins[0]["line"]):-len(outs[1]["line"])]
    assert np.abs(hidden[:, 1] - 3.7).max() < 0.01 and abs(hidden[np.abs(hidden[:, 0] - 1000).argmin(), 2] - 5.0) < 0.1, "straight through, at the road's height at the mouth"
    assert np.allclose(np.diff(through[0]["line"][:, 0]), STEP_M, atol=0.05), "its points stay STEP_M apart over both seams"
    wide = through_tunnels([lane((0, 7.5), (950, 7.5), v=30, street=False), lane((1270, 7.5), (2000, 7.5), v=30, street=False)], tunnel)
    assert "into" not in wide[0], "a lane that would cross the dark panel's edge stops at the mouth"
    print("lane_network checks pass")


if __name__ == "__main__":
    check()
