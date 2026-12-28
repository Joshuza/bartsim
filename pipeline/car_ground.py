"""Puts every road car on the ground the game draws, all four wheels down and leaning as the street does.

road_traffic.py says where the cars go. This reads the surfaces of today (drawn_surfaces.py and the freeway decks) under them and
writes into the same file:
  parked, yards   each vehicle's height, its rise along its nose and its rise to its left; one whose place no car could stand
                  on (STEEP, WHEEL_OFF_M) is left out
  lanes[].ground  [metres along the lane, centimetres to add to the lane's own height, rise to the left per mille, ...], read
                  evenly in between by trafficPlacement.js. The lane's points stay as they are, since the stops and the
                  junctions are counted in metres along them.

Run it whenever the ground under the streets has changed, after ground_chain.sh or a new deck; road_traffic.py calls it itself:
  tools/lidar/.venv/bin/python pipeline/car_ground.py [--out FILE]
  tools/lidar/.venv/bin/python pipeline/car_ground.py --check [--out FILE]    fails where the cars do not stand on today's ground
"""
from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from pathlib import Path

import numpy as np
import shapely
from scipy.ndimage import convolve1d, maximum_filter1d, median_filter, uniform_filter1d
from scipy.spatial import cKDTree

import drawn_surfaces
import traffic_clear
from lane_network import Mouth

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "sf" / "road_traffic.json"
STATIONS = ROOT / "data" / "open_air" / "station_grounds"
WHEELS_M = (1.4, 0.78)     # the wheels, ahead of and beside the middle
OVER_M = 0.6               # a surface this far over a car is a bridge or a wall, not its road
LOT_UP_M = 0.06            # a station's car park lies this far over the ground (build_station_grounds.LAY_M)
WHEEL_OFF_M = 0.03         # a parked car's wheel is never farther than this from the ground
STEEP = (0.16, 0.07)       # the most a parked car's place rises along it and across it (ASSUMED: 9 and 4 degrees)
MPS = 0.44704              # a mile an hour
EASE_M = 24.0
BUS_WHEELS_M = (3.0, 1.0)
STEP_M = 2.0               # a lane's ground is read this often,
SPREAD_M = 6.0             # evened out over this much,
SLIP_M = (0.012, 0.004)    # and written with points this close to it, in height and in rise to the left,
SLIP_AT_M = 80.0           # as many times that as a place is times this far from the track
JUMP = (0.12, 0.05)        # a reading this far off the ones round it, in height or in lean, is a kerb, a wall or a gap
DOWN_M, UP_M = 1.2, 3.5    # ground farther under a lane than this is what its bridge crosses. The far world draws streets up to UP_M over one
DIP_M, DIP_RATE = (0.3, 9.0), (0.35, 0.08)  # unless the street goes down to it: this deep, and by no more than this in a metre, in height and in lean (in_dips)
TUNNEL_M = 600.0           # a freeway tunnel the models close is no longer than this (I-280's under CA 1 by Daly City: 230 m)
JOLT = 6.0                 # m/s2 up or down that a car may be pushed; a street drawn in steps is rounded off to that
ROUND_S, ROUND_M = 2.0, (16.0, 70.0)  # over this much of its drive, and no less or more than this
BANK_M = 1.0               # ground this far over the asphalt it is drawn with, and over the car, is a bank the street goes under
LEAN_FAR = 0.2             # and one that leans more than this is a bank or a wall
LEAN_MOST = 0.09           # no car leans more to one side than this (5 degrees), even where the street as drawn does
FLOOR_RUN = 5              # places in a row (8 m; not_sunk, floored): a 3-place floor at a street corner jolted lane 240
FLOAT_M = 0.3              # nor may a floor's eased edges stand a car more than this higher over its street than without it (628 floated 2.4 m)
FLOOR_M, SUNK_M = 0.25, 2.0  # a street drawn more than FLOOR_M and up to SUNK_M over a car's middle is the road it sank into
                           # where its readings were dropped and bridged (0.5 to 1.5 m at West Oakland, Colma, Richmond): it rides
                           # on it. Higher is a road crossing over it
NEAR_M = 150.0             # --check: of the places along the lanes this near the track,
CHECK_SHARE = 0.04         # this share may have a wheel over CHECK_M off: streets the ground tiles tip over by more than LEAN_MOST
CHECK_M = 0.06

Heights = Callable[..., np.ndarray]  # drawn_under, or a made-up ground in check_rules()


def under(tris: np.ndarray, xy: np.ndarray, cap: np.ndarray, out: np.ndarray, over: float = OVER_M) -> None:
    """Raise `out` to the highest of the triangles over each place that is not more than `over` above `cap`."""
    if not len(tris) or not len(xy):
        return
    at, k = shapely.STRtree(shapely.polygons(tris[:, :, :2])).query(shapely.points(xy), predicate="intersects")
    a, b, c = (tris[k, j] for j in range(3))
    u, v, w = b[:, :2] - a[:, :2], c[:, :2] - a[:, :2], xy[at] - a[:, :2]
    area = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    ok = np.abs(area) > 1e-9
    area = np.where(ok, area, 1)
    p, q = (w[:, 0] * v[:, 1] - w[:, 1] * v[:, 0]) / area, (u[:, 0] * w[:, 1] - u[:, 1] * w[:, 0]) / area
    z = a[:, 2] + p * (b[:, 2] - a[:, 2]) + q * (c[:, 2] - a[:, 2])
    ok &= z < cap[at] + over
    np.maximum.at(out, at[ok], z[ok])


def under_bank(ground: np.ndarray, asphalt: np.ndarray, cap: np.ndarray) -> np.ndarray:
    """Where the ground is a bank over the car's street, as the freight tracks' over 7th St in West Oakland: no road for the car."""
    return np.isfinite(asphalt) & (ground > asphalt + BANK_M) & (ground > cap + OVER_M)


def drawn_under(xy: np.ndarray, cap: np.ndarray, over: float = OVER_M, kinds: tuple[str, ...] = ("ground", "asphalt", "walk")) -> np.ndarray:
    """The height of the surface of these kinds the game draws under each place, for a car at height `cap`. NaN where there is none.
    Ground and streets count up to `over` above the car, a freeway's deck only up to OVER_M: another may cross higher. A layer
    that draws any surface at a place hides the layers after it there, whatever its kind."""
    out, drawn = np.full(len(xy), -np.inf), np.zeros(len(xy), bool)

    def tops(layer_kinds: dict, here: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        every, top, found = np.full(len(here), -np.inf), np.full(len(here), -np.inf), {}
        for kind, tris in layer_kinds.items():
            found[kind] = np.full(len(here), -np.inf)
            under(tris, xy[here], cap[here], found[kind], over)
        if "ground" in found and "asphalt" in found:
            found["ground"][under_bank(found["ground"], found["asphalt"], cap[here])] = -np.inf
        for kind, one in found.items():
            every, top = np.maximum(every, one), np.maximum(top, one) if kind in kinds else top
        return np.isfinite(every), top
    for box, layer_kinds in drawn_surfaces.near_tiles():
        here = np.flatnonzero((xy > box[:2] - 60).all(1) & (xy < box[2:] + 60).all(1))
        some, top = tops(layer_kinds, here)
        out[here], drawn[here] = np.maximum(out[here], top), drawn[here] | some
    for layer in (drawn_surfaces.far_stretches, drawn_surfaces.sf_pieces):
        for box, layer_kinds in layer():
            here = np.flatnonzero((xy > box[:2]).all(1) & (xy < box[2:]).all(1) & ~drawn)
            some, out[here] = tops(layer_kinds, here)
            drawn[here] = some
    places = cKDTree(xy)
    for _, path in traffic_clear.models():
        for material, tris in traffic_clear.triangles(path):
            if not material.startswith(traffic_clear.ROAD):
                continue
            middle = tris.mean(1)
            reach = np.linalg.norm(tris - middle[:, None], axis=2).max(1) + 1
            under(tris[places.query(middle[:, :2])[0] < reach], xy, cap, out)
    return np.where(np.isfinite(out), out, np.nan)


def station_lots() -> shapely.Geometry:
    plans = [json.loads(p.read_text()) for p in sorted(STATIONS.glob("*.json"))]
    return shapely.union_all([shapely.Polygon(lot["outer"]) for plan in plans for lot in plan["lots"]])


def on_wheels(heights: Heights, xy: np.ndarray, z: np.ndarray, heading: np.ndarray, wheels: tuple[float, float]) -> np.ndarray:
    """For each vehicle: its height, its rise along its nose, its rise to its left, and how far its worst wheel is off the ground."""
    nose = np.column_stack([np.cos(heading), np.sin(heading)]) * wheels[0]
    left = np.column_stack([-np.sin(heading), np.cos(heading)]) * wheels[1]
    at = np.concatenate([xy + i * nose + j * left for i, j in ((1, 1), (1, -1), (-1, 1), (-1, -1))])
    fl, fr, rl, rr = heights(at, np.tile(z, 4)).reshape(4, -1)
    return np.column_stack([(fl + fr + rl + rr) / 4, (fl + fr - rl - rr) / (4 * wheels[0]), (fl + rl - fr - rr) / (4 * wheels[1]),
                            np.abs(fl + rr - fr - rl) / 4])


def settled(cars: np.ndarray, heights: Heights) -> tuple[np.ndarray, int]:
    """The parked cars (road_traffic.json's rows) on their ground, and how many had to go. One with no ground drawn stays as it was."""
    stood = on_wheels(heights, cars[:, :2] / 10, cars[:, 2] / 100, np.radians(cars[:, 3]), WHEELS_M)
    known = np.isfinite(stood).all(1)
    out = cars.copy()
    out[known, 2] = np.round(stood[known, 0] * 100)
    out[known, 4:6] = np.round(stood[known, 1:3] * 1000)
    fits = ~known | ((np.abs(stood[:, 1:3]) < STEEP).all(1) & (stood[:, 3] < WHEEL_OFF_M))
    return out[fits], int((~fits).sum())


def settled_yards(yards: list[list], heights: Heights) -> list[list]:
    rows = np.array([y[1:5] for y in yards], float).reshape(-1, 4)
    stood = on_wheels(heights, rows[:, :2] / 10, rows[:, 2] / 100, np.radians(rows[:, 3]), BUS_WHEELS_M)
    return [[y[0], y[1], y[2], round(z * 100), y[4], round(along * 1000), round(left * 1000)] if np.isfinite(z) else y
            for y, (z, along, left, _) in zip(yards, stood)]


class Lane:
    """A lane's own curve, as trafficPlacement.js draws it (pointOn)."""

    def __init__(self, flat: list[float]) -> None:
        self.p, self.mps = np.hsplit(np.array(flat, float).reshape(-1, 4), [3])
        self.mps = self.mps[:, 0] * MPS
        step = np.linalg.norm(np.diff(self.p, axis=0), axis=1)
        self.along = np.concatenate([[0.0], np.cumsum(step)])
        way = np.diff(self.p, axis=0) / np.maximum(step, 1e-6)[:, None]
        inner = (way[:-1] * step[1:, None] + way[1:] * step[:-1, None]) / (step[1:] + step[:-1])[:, None]
        self.ways = np.vstack([way[:1], inner, way[-1:]])

    def at(self, d: np.ndarray) -> np.ndarray:
        k = np.clip(np.searchsorted(self.along, d, "right") - 1, 0, len(self.p) - 2)
        step = np.maximum(self.along[k + 1] - self.along[k], 1e-6)[:, None]
        t = (d - self.along[k])[:, None] / step
        r = 1 - t
        return self.p[k] * (1 + 2 * t) * r * r + self.ways[k] * step * t * r * r + self.p[k + 1] * t * t * (3 - 2 * t) - self.ways[k + 1] * step * t * t * r

    def speed(self, d: np.ndarray) -> np.ndarray:
        return np.interp(d, self.along, self.mps)

    def rows(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """The places its ground is read at: metres along, the lane there, and the way to its left."""
        d = np.linspace(0, self.along[-1], max(int(np.ceil(self.along[-1] / STEP_M)), 1) + 1)
        way = (self.at(np.minimum(d + 0.5, d[-1])) - self.at(np.maximum(d - 0.5, 0)))[:, :2]
        way /= np.maximum(np.linalg.norm(way, axis=1), 1e-9)[:, None]
        return d, self.at(d), np.column_stack([-way[:, 1], way[:, 0]])


def evened(d: np.ndarray, right: np.ndarray, left: np.ndarray) -> np.ndarray:
    """(height to add, rise to the left) at each place along a lane from how far its right and left wheels' ground is over the lane.
    A reading that jumps is a kerb or a gap: the ground there is taken from both sides of it."""
    rows = np.column_stack([(left + right) / 2, (left - right) / (2 * WHEELS_M[1])])
    good = (rows[:, 0] > -DOWN_M) & (rows[:, 0] < UP_M) & (np.abs(rows[:, 1]) < LEAN_FAR)  # False where nothing is drawn
    for _ in range(2):
        if not good.any():
            return np.zeros((len(d), 2))
        round_it = np.column_stack([median_filter(np.interp(d, d[good], v[good]), 11, mode="nearest") for v in rows.T])
        good &= (np.abs(rows - round_it) < JUMP).all(1)
    good = in_dips(d, rows, good)
    if not good.any():
        return np.zeros((len(d), 2))
    height, lean = (uniform_filter1d(np.interp(d, d[good], v[good]), int(SPREAD_M / STEP_M) | 1, mode="nearest") for v in rows.T)
    return np.column_stack([height, np.clip(lean, -LEAN_MOST, LEAN_MOST)])


def in_dips(d: np.ndarray, rows: np.ndarray, good: np.ndarray) -> np.ndarray:
    """`good`, and the places a dip in the street is made of. Under a bridge the street goes down faster than the lane's own height, by
    more than DOWN_M and JUMP allow, so its cars floated over it. A dip has a good place at each end and
    no step in between; a kerb is not that deep, and what a bridge crosses starts with a drop."""
    out = good.copy()
    step = np.abs(np.diff(rows, axis=0))
    even = (step <= np.outer(np.diff(d), DIP_RATE)).all(1)  # False beside a place with no ground
    i = 0
    while i < len(d):
        if good[i]:
            i += 1
            continue
        end = i
        while end < len(d) and not good[end]:
            end += 1
        if i > 0 and end < len(d) and even[i - 1:end].all():
            deep = np.interp(d[i:end], d[[i - 1, end]], rows[[i - 1, end], 0]) - rows[i:end, 0]
            out[i:end] = DIP_M[0] < deep.max() < DIP_M[1]
        i = end
    return out


def rounded(height: np.ndarray, lane_z: np.ndarray, mps: np.ndarray) -> np.ndarray:
    """The heights to add to a lane's own STEP_M apart, with the places that would throw a car up at this speed eased over a longer way."""
    if len(height) < 5:
        return height
    widest = int(np.clip(ROUND_S * np.median(mps), *ROUND_M) / STEP_M) | 1
    for reach in [*range(3, widest, 2), widest, widest]:  # no wider than it takes: a wide bell lifts cars out of a short dip
        push = np.abs(np.gradient(np.gradient(lane_z + height, STEP_M), STEP_M)) * mps ** 2
        if push.max() <= JOLT:
            break
        bell = np.hanning(reach + 2)[1:-1]
        rough = maximum_filter1d((push > JOLT).astype(float), 2 * reach + 1, mode="nearest")
        share = uniform_filter1d(rough, reach, mode="nearest")
        height = height + (convolve1d(height, bell / bell.sum(), mode="nearest") - height) * share
    return height


def few(d: np.ndarray, rows: np.ndarray, slack: np.ndarray) -> list[int]:
    """The fewest places whose straight joins stay within SLIP_M, times `slack`, of every row (Douglas and Peucker's way), as numbers for the file."""
    keep, todo = {0, len(d) - 1}, [(0, len(d) - 1)]
    while todo:
        i, j = todo.pop()
        if j - i < 2:
            continue
        share = ((d[i:j + 1] - d[i]) / (d[j] - d[i]))[:, None]
        off = (np.abs(rows[i:j + 1] - rows[i] - share * (rows[j] - rows[i])) / SLIP_M).max(1) / slack[i:j + 1]
        if off.max() > 1:
            k = i + int(off.argmax())
            keep.add(k)
            todo += [(i, k), (k, j)]
    at = sorted(keep)
    return np.column_stack([d[at], rows[at, 0] * 100, rows[at, 1] * 1000]).round().astype(int).ravel().tolist()


def level_lanes(lanes: list[dict], heights: Heights, streets: Heights | None = None) -> list[dict]:
    """The lanes with the ground under them."""
    curves = [Lane(lane["points"]) for lane in lanes]
    read = [curve.rows() for curve in curves]
    places = np.concatenate([np.concatenate([p[:, :2] + side * WHEELS_M[1] * left for side in (-1, 1)]) for _, p, left in read])
    lane_z = np.concatenate([np.tile(p[:, 2], 2) for _, p, _ in read])
    ends = np.cumsum([0] + [2 * len(d) for d, _, _ in read])
    even = lambda over: [evened(d, *over[a:b].reshape(2, -1)) for (d, _, _), a, b in zip(read, ends, ends[1:])]  # noqa: E731
    over = heights(places, lane_z) - lane_z
    lost = np.flatnonzero(~(over > -DOWN_M))
    if len(lost):
        over[lost] = heights(places[lost], lane_z[lost], UP_M) - lane_z[lost]
    car_z = lane_z + np.concatenate([np.tile(row[:, 0], 2) for row in even(over)])
    rows = even(heights(places, car_z) - lane_z)
    floors = not_sunk(read, rows, streets or heights, heights)
    over = lambda p: lambda h, reach=FLOOR_M: p[:, 2] + h - (streets or heights)(p[:, :2], p[:, 2] + h, reach)  # noqa: E731  the car over its street
    return [{**lane, "ground": few(d, np.column_stack([floored(row[:, 0], p[:, 2], curve.speed(d), floor, over(p)), row[:, 1]]),
                                     np.maximum(traffic_clear.off_lines(p) / SLIP_AT_M, 1))}
            for lane, curve, (d, p, _), row, floor in zip(lanes, curves, read, rows, floors)]


def floored(height: np.ndarray, lane_z: np.ndarray, mps: np.ndarray, floor: np.ndarray, over: Callable[..., np.ndarray]) -> np.ndarray:
    """rounded() of the heights raised to `floor`, so the car rides on the street it sank into; rounded() still eases it in and out.
    Each stretch of FLOOR_RUN or more places in a row is taken or left on its own: left where it pushes the car at any place harder
    than JOLT and harder than it is pushed without it, or where its eased edges stand the car (over(heights, reach) gives how far
    over the street drawn up to reach over it) more than FLOAT_M higher over its street than without it, or than on it where the
    car sank into the street without it. A floor of fewer places is a street corner and is left too."""
    plain = rounded(height, lane_z, mps)
    on = np.isfinite(floor)
    edges = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
    runs = [(a, b) for a, b in zip(edges[::2], edges[1::2]) if b - a >= FLOOR_RUN]
    if not runs:
        return plain
    push = lambda h: np.abs(np.gradient(np.gradient(lane_z + h, STEP_M), STEP_M)) * mps ** 2 if len(h) > 2 else np.zeros(len(h))  # noqa: E731
    calm = np.maximum(JOLT, push(plain)) + 1e-6
    sank = over(plain, SUNK_M) < -FLOOR_M  # inside a street: what lies under the car then is not its street
    allowed = np.maximum(np.where(sank, 0.0, np.nan_to_num(over(plain), nan=0.0)), 0) + FLOAT_M
    kept = np.full(len(floor), -np.inf)
    for a, b in runs:
        one = np.full(len(floor), -np.inf)
        one[a:b] = floor[a:b]
        up = rounded(np.maximum(height, one), lane_z, mps)
        lifted = up - plain > 0.005
        if not (push(up) > calm).any() and not (over(up)[lifted] > allowed[lifted]).any():  # NaN, no street drawn there, stops nothing
            kept[a:b] = floor[a:b]
    if not np.isfinite(kept).any():
        return plain
    up = rounded(np.maximum(height, kept), lane_z, mps)
    return plain if (push(up) > calm).any() else up


def not_sunk(read: list, rows: list[np.ndarray], streets: Heights, heights: Heights) -> list[np.ndarray]:
    """For each lane, the least height to add at each place so that its car is not inside the street drawn over its middle.
    evened() bridges the places whose readings it drops, a kerb or a street drawn higher over a sagging plan than UP_M, at the
    height of their ends; where the street there lies more than FLOOR_M over that, the car takes the street. Ground alone is not
    taken: it lies over a road where the ground does not cut an underpass (lane 467 under the West Oakland freight tracks). Nor is
    a street over a car that stands on one of its own, within FLOOR_M: that is a bridge over the street (Colma)."""
    middle = np.concatenate([p[:, :2] for _, p, _ in read])
    lane_z = np.concatenate([p[:, 2] for _, p, _ in read])
    height = np.concatenate([row[:, 0] for row in rows])
    sunk = streets(middle, lane_z + height, SUNK_M) - lane_z - height  # a freeway's deck counts only up to OVER_M: never another's
    on_own = heights(middle, lane_z + height, FLOOR_M) - lane_z - height > -FLOOR_M
    seen = traffic_clear.off_lines(middle) < traffic_clear.SEEN_M  # farther off a car is a few pixels long (the far world's streets lifted 88 lanes)
    floor = np.where((sunk > FLOOR_M) & ~on_own & seen, height + sunk, -np.inf)
    return np.split(floor, np.cumsum([len(row) for row in rows])[:-1])


def own_height(ground: list[int], start: float, end: float) -> list[int]:
    """A lane's ground with no height added from `start` to `end`, coming and going over EASE_M."""
    g = np.array(ground, float).reshape(-1, 3)
    edges = np.array([start - EASE_M, start, end, end + EASE_M])
    d = np.union1d(g[:, 0], edges[(edges > 0) & (edges < g[-1, 0])].round())
    lift = np.interp(d, g[:, 0], g[:, 1]) * np.interp(d, edges, [1, 0, 0, 1])
    return np.column_stack([d, lift, np.interp(d, g[:, 0], g[:, 2])]).round().astype(int).ravel().tolist()


def clear_of_decks(lanes: list[dict]) -> list[dict]:
    """The lanes with their own height back where the street's would take a car into something solid: two decks that overlap
    were kept apart by lane_room.py, and the ground under a lane there is the lower one."""
    out = list(lanes)
    for h in traffic_clear.hits(traffic_clear.lane_boxes(lanes)):
        if h["solid"] and traffic_clear.off_lines(h["xyz"]) < traffic_clear.SEEN_M:
            out[h["who"]] = {**out[h["who"]], "ground": own_height(out[h["who"]]["ground"], h["at"], h["at"] + h["long"])}
    return out


def lane_misses(lanes: list[dict], heights: Heights) -> tuple[np.ndarray, np.ndarray]:
    """How far each place read is from the track, and how far the worse of the two wheels of an axle is off the ground at each place read, NaN with no ground there."""
    places, z, track = [], [], []
    for lane in lanes:
        d, p, left = Lane(lane["points"]).rows()
        track.append(traffic_clear.off_lines(p))
        g = np.array(lane["ground"], float).reshape(-1, 3)
        lift, lean = np.interp(d, g[:, 0], g[:, 1] / 100), np.interp(d, g[:, 0], g[:, 2] / 1000)
        for side in (-1, 1):
            places.append(p[:, :2] + side * WHEELS_M[1] * left)
            z.append(np.column_stack([p[:, 2] + lift + side * WHEELS_M[1] * lean, np.arange(len(d))]))
    height = np.concatenate(z)[:, 0]
    off = np.abs(heights(np.concatenate(places), height) - height)
    out, start = [], 0
    for right in z[::2]:
        n = len(right)
        out.append(np.maximum(off[start:start + n], off[start + n:start + 2 * n]))
        start += 2 * n
    return np.concatenate(track), np.concatenate(out)


def game_streets() -> Heights:
    """drawn_under with the streets alone: their asphalt and the freeways' roads (not_sunk)."""
    return lambda xy, cap, over=OVER_M: drawn_under(xy, cap, over, ("asphalt",))


def game_heights() -> Heights:
    lots = station_lots()
    shapely.prepare(lots)
    return lambda xy, cap, over=OVER_M: drawn_under(xy, cap, over) + LOT_UP_M * shapely.contains_xy(lots, xy[:, 0], xy[:, 1])


def paired(mouths: list[tuple[Mouth, int]]) -> list[tuple[Mouth, Mouth]]:
    """Each mouth where a freeway goes into a tunnel (-1: its carriageway's last point) with the one where it comes out (0):
    the nearest within TUNNEL_M that lies ahead and faces back, so never the other carriageway's mouth beside it."""
    out = []
    for m, e in mouths:
        ahead = [o for o, f in mouths if f == 0 and (o.panel - m.panel) @ m.into > 0 and o.into @ m.into < 0
                 and np.hypot(*(o.panel - m.panel)) < TUNNEL_M]
        if e == -1 and ahead:
            out.append((m, min(ahead, key=lambda o: np.hypot(*(o.panel - m.panel)))))
    return out


def tunnels() -> list[tuple[Mouth, Mouth]]:
    """The freeway tunnels the models close, each as its two mouths (traffic_clear.freeway_mouths)."""
    return paired(traffic_clear.freeway_mouths())


def level_in_tunnels(lanes: list[dict], tunnels: list[tuple[Mouth, Mouth]]) -> list[dict]:
    """The lanes with no height added between a tunnel's two dark panels: level_lanes found the hill over the tunnel within
    its reach and lifted the cars up to 3 m onto it there (traffic.test.js: lane 12 jolted 24 m inside). The lean it
    added stays; it lies out of sight behind the panels."""
    out = []
    for lane in lanes:
        d, p, _ = Lane(lane["points"]).rows()
        ground = lane["ground"]
        for a, b in tunnels:
            (past_a, left_a), (past_b, left_b) = a.place(p), b.place(p)
            behind = (past_a >= 0) & (past_b >= 0)
            for r in np.split(np.arange(len(d)), np.flatnonzero(np.diff(behind)) + 1):
                # only a lane that goes in through one panel and out through the other: roads over the hill pass behind both too
                if behind[r[0]] and 0 < r[0] and r[-1] < len(d) - 1 and abs(left_a[r[0]]) < a.half and abs(left_b[r[-1]]) < b.half:
                    ground = own_height(ground, float(d[r[0]]), float(d[r[-1]]))
        out.append({**lane, "ground": ground} if ground is not lane["ground"] else lane)
    return out


def check_tunnels() -> None:
    """A lane straight through a tunnel 100 m long keeps its own height between the panels, and its lift outside them."""
    a = Mouth(np.array([100.0, 0.0]), np.array([1.0, 0.0]), 0.0, 8.0)
    b = Mouth(np.array([200.0, 0.0]), np.array([-1.0, 0.0]), 0.0, 8.0)
    lane = {"points": [0, 0, 0, 60, 300, 0, 0, 60], "ground": [0, 50, 0, 300, 50, 0]}
    g = np.array(level_in_tunnels([lane], [(a, b)])[0]["ground"], float).reshape(-1, 3)
    lift = lambda m: np.interp(m, g[:, 0], g[:, 1])  # noqa: E731
    assert lift(150) == 0 and lift(10) == 50 and lift(290) == 50, g.tolist()
    beside = {**lane, "points": [0, 30, 0, 60, 300, 30, 0, 60]}
    assert level_in_tunnels([beside], [(a, b)])[0] is beside, "a road beside the tunnel keeps its lift"
    over = {**lane, "points": [150, -60, 0, 30, 140, 0, 0, 30, 150, 60, 0, 30]}
    assert level_in_tunnels([over], [(a, b)])[0] is over, "and so does a street over the hill that crosses its line"
    other = Mouth(np.array([100.0, 20.0]), np.array([1.0, 0.0]), 0.0, 8.0)  # the other carriageway's exit, beside a and looking in as a does
    assert paired([(a, -1), (other, 0), (b, 0)]) == [(a, b)], "a tunnel's exit lies ahead of its entry and faces back"


def grounded(traffic: dict, heights: Heights | None = None) -> dict:
    """road_traffic.json's data with every car on the ground."""
    streets = None if heights else game_streets()  # made-up heights stand for the streets too
    heights = heights or game_heights()
    cars, gone = settled(np.array(traffic["parked"]).reshape(-1, traffic["stride"]), heights)
    print(f"{len(cars)} parked cars on their wheels, {gone} left out where the ground is too steep or uneven to park on")
    return {**traffic, "lanes": level_in_tunnels(clear_of_decks(level_lanes(traffic["lanes"], heights, streets)), tunnels()), "parked": cars.ravel().tolist(),
            "yards": settled_yards(traffic["yards"], heights)}


def write(traffic: dict, out: Path) -> None:
    new = out.with_suffix(".new.json")  # written beside it first, so the sim never reads half a file
    new.write_text(json.dumps(traffic, separators=(",", ":")) + "\n")
    new.replace(out)


def check_rules() -> None:
    bank: Heights = lambda xy, *_: 10 + 0.1 * xy[:, 0] + 0.05 * xy[:, 1]  # noqa: E731
    cars = np.array([[0, 0, 900, 0, 0, 0, 50], [0, 0, 900, 90, 0, 0, 50]])
    out, gone = settled(cars, bank)
    assert gone == 1 and out.tolist() == [[0, 0, 1000, 0, 100, 50, 50]], "one along the slope lies on it, one across a steep slope goes"
    assert settled(cars, lambda xy, *_: np.full(len(xy), np.nan))[0].tolist() == cars.tolist(), "no ground drawn: as it was"
    lane = {"points": [0, 0, 10.2, 30, 40, 0, 14.2, 30]}
    ground = np.array(level_lanes([lane], bank)[0]["ground"]).reshape(-1, 3)
    assert (ground[:, 1] == -20).all() and (ground[:, 2] == 50).all() and len(ground) == 2, "a lane 20 cm over a leaning street"
    assert own_height([0, -20, 5, 100, -20, 5], 40, 60) == [0, -20, 5, 16, -20, 5, 40, 0, 5, 60, 0, 5, 84, -20, 5, 100, -20, 5]
    kerb: Heights = lambda xy, *_: np.where((np.abs(xy[:, 0] - 20) < 3) & (xy[:, 1] > 0), 0.15, 0.0)  # noqa: E731
    flat = np.array(level_lanes([{"points": [0, 0, 0, 30, 60, 0, 0, 30]}], kerb)[0]["ground"]).reshape(-1, 3)
    assert np.abs(flat[:, 1:]).max() == 0, "a few metres of kerb under one wheel do not tip a car"
    dip: Heights = lambda xy, *_: -3.0 * np.clip(1 - np.abs(xy[:, 0] - 60) / 25, 0, 1)  # noqa: E731
    level = {"points": [0, 0, 0, 15, 120, 0, 0, 15]}
    sag = np.array(level_lanes([level], dip)[0]["ground"]).reshape(-1, 3)
    assert np.interp(60, sag[:, 0], sag[:, 1]) < -230, "a street that dips under a bridge takes its cars down"
    river: Heights = lambda xy, *_: np.where(np.abs(xy[:, 0] - 60) < 20, -4.0, 0.0)  # noqa: E731
    span = np.array(level_lanes([level], river)[0]["ground"]).reshape(-1, 3)
    assert np.abs(span[:, 1]).max() == 0, "and what a bridge crosses does not"
    raised: Heights = lambda xy, cap, over=OVER_M: np.where(cap + over >= 3.4, 3.4, np.nan)  # noqa: E731 a street drawn 3.4 m over the plan
    sag = lambda x, y: {"points": [x, y, 0, 15, x + 60, y, -1.2, 15, x + 120, y, 0, 15]}  # noqa: E731
    near, far = sag(10460, 7990), sag(0, 0)  # by West Oakland's 7th St, 10 m from the track; and far from it
    d, p, _ = Lane(near["points"]).rows()
    g, g_far = (np.array(lane["ground"], float).reshape(-1, 3) for lane in level_lanes([near, far], raised))
    assert (p[:, 2] + np.interp(d, g[:, 0], g[:, 1] / 100) > 3.4 - FLOOR_M).all(), \
        "where the plan sags farther under its street than UP_M, the car still rides on the street, not inside it"
    assert (g_far[:, 1] < g[:, 1].max()).all(), "but not farther than SEEN_M from the track, where a car is a few pixels long"
    assert under_bank(np.array([4.6, 1.1, 4.6, 4.6]), np.array([-0.9, 1.0, -np.inf, 0.0]), np.array([1.1, 1.0, 1.1, 4.5])).tolist() == [True, False, False, False], \
        "a bank over a street is no road; a street's own ground, ground alone and the road on top of the bank are"
    step = rounded(np.where(np.arange(200) < 100, 0.0, 3.0), np.zeros(200), np.full(200, 28.0))
    assert np.abs(np.gradient(np.gradient(step, STEP_M), STEP_M)).max() * 28 ** 2 < 9 and step[0] == 0 and step[-1] == 3, "a step in a freeway is eased"
    check_tunnels()


def check(traffic: dict) -> None:
    heights = game_heights()
    cars = np.array(traffic["parked"], float).reshape(-1, traffic["stride"])
    stood = on_wheels(heights, cars[:, :2] / 10, cars[:, 2] / 100, np.radians(cars[:, 3]), WHEELS_M)
    known = np.isfinite(stood).all(1)
    off = np.abs(stood[known, 0] - cars[known, 2] / 100) + stood[known, 3]
    lean = np.degrees(np.abs(stood[known, 1:3] - cars[known, 4:6] / 1000)).max(1)
    bad = np.flatnonzero((off > CHECK_M) | (lean > 1) | (np.abs(stood[known, 1:3]) > np.array(STEEP) + 0.005).any(1))
    track, miss = lane_misses(traffic["lanes"], heights)
    seen = miss < DOWN_M  # farther down is the ground under a bridge
    near, far = ((miss[seen & side] > CHECK_M).mean() for side in (track < NEAR_M, track >= NEAR_M))
    print(f"parked: {known.sum()} of {len(cars)} with ground drawn, {len(bad)} not level on it; "
          f"lanes: {seen.sum()} places, with a wheel over {CHECK_M * 100:.0f} cm off {near:.1%} within {NEAR_M:.0f} m of the track and {far:.1%} beyond, median {np.median(miss[seen]) * 100:.1f} cm")
    assert not len(bad) and near < CHECK_SHARE, "the cars do not stand on today's ground: run pipeline/car_ground.py"


def main() -> None:
    parser = argparse.ArgumentParser(description="Put every road car on the ground the game draws.")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    check_rules()
    traffic = json.loads(args.out.read_text())
    if args.check:
        check(traffic)
        return
    write(grounded(traffic), args.out)


if __name__ == "__main__":
    main()
