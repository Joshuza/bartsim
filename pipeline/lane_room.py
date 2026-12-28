"""Keeps the lanes of moving traffic out of tunnels, columns and freeway concrete, for road_traffic.py.

A lane follows the middle of a road in the plans. The models can differ from them: a road that joins another lies up to
a metre over it, a column stands a hand's breadth inside a street, and where two carriageways overlap the barrier of one
stands in the other. So each lane is tried against the models themselves (traffic_clear.py). It is lifted onto the
road that is drawn, moved aside by the least of ASIDE_M where that is enough, and broken off before whatever is left.
lane_network.py then lets its cars change lane or turn round there, as at any other end.

  tools/lidar/.venv/bin/python pipeline/lane_room.py   checks this file
"""
from __future__ import annotations

from collections.abc import Callable

import numpy as np
import shapely
from scipy.spatial import cKDTree

import traffic_clear as tc
from lane_network import PIECE_M, STEP_M, TURNING_MPS, headings

OffTrack = Callable[[np.ndarray], np.ndarray]  # how far places are from the open track
LIFT_M = (0.1, 1.6)      # a drawn road this much over a lane is the one its cars drive on; a higher one is a bridge over it
WHEELS_M = (-0.9, 0.0, 0.9)
EASE_M = (4.0, 12.0)     # a lane rises over this way before and after a step in the road: 12 m for each metre of the step,
                         # within these, and the longest wherever a car would still strike the step's edge
ASIDE_M = ((0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75), (0.25, 0.5, 0.75, 1.0))  # in a street, 4.6 m from the cars the other
                         # way, and on a freeway, 3.66 m from the next lane: as far as two cars can still pass
BENDS_M = 0.15           # the sim has a lane's points up to 12 m apart, so in a bend its cars are this far off the line here
SPARE_M = 0.2            # a lane that is moved has this much more room on each side
CLUSTER_M = 30.0         # obstacles nearer to each other than this are passed on the same side
RAMP_M = (20.0, 60.0)    # a car moves aside over this way, in a street and on a freeway
SHORT_M = (8.0, 115.0)   # a lane ends this far before an obstacle; on a freeway there is room to change lane first
NEAR_M = 6.0             # only what is this near a lane, give or take its own size, is kept
END_M = 0.5              # a lane's ends are tried this far past them


class Room:
    """What is solid near the lanes, and the road surfaces there."""

    def __init__(self, solid: np.ndarray, roads: np.ndarray) -> None:
        self.solid, self.roads = solid, roads
        self.solid_tree = shapely.STRtree(tc.spans(solid))
        self.road_tree = shapely.STRtree(shapely.polygons(roads[..., :2]))

    @classmethod
    def near(cls, lines: list[np.ndarray]) -> Room:
        """The triangles of the sim's models that are near these lines."""
        tree = cKDTree(np.vstack(lines)[:, :2])
        solid, roads = [np.zeros((0, 3, 3))], [np.zeros((0, 3, 3))]
        for kind, path in tc.models():
            for material, tri in tc.triangles(path):
                if not tc.is_solid(kind, material):
                    continue
                middle = tri.mean(axis=1)
                size = np.linalg.norm(tri - middle[:, None], axis=2).max(axis=1)
                tri = tri[tree.query(middle[:, :2])[0] < size + NEAR_M]
                solid.append(tri)
                if material.startswith(tc.ROAD):
                    roads.append(tri)
        return cls(np.vstack(solid), np.vstack(roads))

    def hit(self, line: np.ndarray, spare: float = 0.0) -> np.ndarray:
        """At which points of a line a car on it would be in something solid."""
        out = np.zeros(len(line), bool)
        if len(line) < 2:
            return out
        # Each end is also tried END_M past itself. A street often stops where a freeway's concrete stands across it, and a
        # face right on the end point was met or missed by centimetres as the box turned.
        way = line[[0, -1], :2] - line[[1, -2], :2]
        way /= np.maximum(np.hypot(way[:, 0], way[:, 1]), 1e-9)[:, None]
        ends = line[[0, -1]].copy()
        ends[:, :2] += END_M * way
        line = np.vstack([ends[:1], line, ends[1:]])
        cars = tc.lane_boxes([{"points": np.column_stack([line, np.zeros(len(line))])}])
        half_w = tc.HALF_W_M + spare
        _, c = tc.struck(self.solid, cars, self.solid_tree.query(tc.plans(cars, half_w))[::-1], half_w)
        real = np.flatnonzero(np.hypot(*np.diff(line[:, :2], axis=0).T) > 1e-3)  # lane_boxes leaves out the others
        hit = np.zeros(len(line), bool)
        hit[real[c]] = hit[real[c] + 1] = True
        out[:] = hit[1:-1]
        out[[0, -1]] |= hit[[0, -1]]
        return out

    def top(self, at: np.ndarray) -> np.ndarray:
        """The height of the highest road drawn near the height of each point, -inf where there is none."""
        out = np.full(len(at), -np.inf)
        i, k = self.road_tree.query(shapely.points(at[:, :2]), predicate="intersects")
        a, b, c = self.roads[k].transpose(1, 0, 2)
        n = np.cross(b - a, c - a)
        ok = np.abs(n[:, 2]) > 1e-6
        i, a, n = i[ok], a[ok], n[ok]
        z = a[:, 2] - ((at[i, :2] - a[:, :2]) * n[:, :2]).sum(axis=1) / n[:, 2]
        low = z < at[i, 2] + LIFT_M[1]
        np.maximum.at(out, i[low], z[low])
        return out


def left_of(line: np.ndarray) -> np.ndarray:
    way = headings(line)
    return np.column_stack([-way[:, 1], way[:, 0], np.zeros(len(way))])


def eased(rise: np.ndarray, k: int) -> np.ndarray:
    """A change of height along a lane, smoothed over k points each way, as something to add to the lane's points."""
    shape = np.hanning(2 * k + 3)[1:-1]
    return np.outer(np.convolve(np.pad(rise, k, "edge"), shape / shape.sum(), "valid"), [0, 0, 1])


def raised(up: np.ndarray, steps: list[tuple[int, int]], ease: list[int]) -> np.ndarray:
    """The lift onto each step (first, last), up before it and down after it over its own number of points."""
    out = np.zeros((len(up), 3))
    for (a, b), k in zip(steps, ease):
        only = np.where((np.arange(len(up)) >= a) & (np.arange(len(up)) <= b), up, 0.0)
        out = np.maximum(out, eased(np.max(np.lib.stride_tricks.sliding_window_view(np.pad(only, k), 2 * k + 1), axis=1), k))
    return out


def lifted_onto(lane: dict, room: Room) -> dict:
    """The lane at the height of the road that is drawn there, where that lies over it; on a freeway also where it lies under it:
    where two freeways become one, the lower one's height is drawn, and cars rode up to 1.1 m over it."""
    line, left = lane["line"], left_of(lane["line"])
    over = lambda at: np.max([room.top(at + side * left) for side in WHEELS_M], axis=0) - at[:, 2]  # noqa: E731
    if not lane["street"]:
        down = over(line)
        line = line + eased(np.where((down < -LIFT_M[0]) & (down > -LIFT_M[1]), down, 0.0), round(EASE_M[1] / STEP_M))
    up = over(line)
    up = np.where(up > LIFT_M[0], up, 0.0)
    steps, longest = groups(up, 1), round(EASE_M[1] / STEP_M)
    if not steps:
        return {**lane, "line": line}
    ease = [round(np.clip(up[a:b + 1].max() * EASE_M[1], *EASE_M) / STEP_M) for a, b in steps]
    hit = np.flatnonzero(room.hit(line + raised(up, steps, ease), BENDS_M))
    ease = [longest if ((hit >= a - 2 * longest) & (hit <= b + 2 * longest)).any() else k for (a, b), k in zip(steps, ease)]
    return {**lane, "line": line + raised(up, steps, ease)}


def groups(hit: np.ndarray, apart: int) -> list[tuple[int, int]]:
    """(first, last) of the runs of hits, with those less than `apart` points from each other together."""
    at = np.flatnonzero(hit)
    if not len(at):
        return []
    return [(int(g[0]), int(g[-1])) for g in np.split(at, np.flatnonzero(np.diff(at) > apart) + 1)]


def moved_aside(lane: dict, room: Room) -> dict:
    """The lane led past what stands in it on one side, where there is room. Its ends stay put. The way round one thing
    can lead into the next, so it is tried a few times."""
    for _ in range(3):
        moved = moved_once(lane, room)
        if moved is lane:
            break
        lane = moved
    return lane


def moved_once(lane: dict, room: Room) -> dict:
    line, left, n = lane["line"], left_of(lane["line"]), len(lane["line"])
    found = groups(room.hit(line, BENDS_M), round(CLUSTER_M / STEP_M))
    if not found:
        return lane
    ramp = round(RAMP_M[0 if lane["street"] else 1] / STEP_M)
    tried = [(side, room.hit(line + side * left, SPARE_M)) for aside in ASIDE_M[0 if lane["street"] else 1] for side in (aside, -aside)]
    move = np.zeros(n)
    for a, b in found:
        side = next((side for side, hit in tried if not hit[max(a - 2, 0):b + 3].any()), None)
        if side is None:
            continue
        far = np.maximum(np.maximum(a - 2 - np.arange(n), np.arange(n) - b - 2), 0) / ramp
        eased = side * (0.5 + 0.5 * np.cos(np.pi * np.minimum(far, 1)))
        move = np.where(np.abs(eased) > np.abs(move), eased, move)
    if not move.any():
        return lane
    ends = np.minimum(np.minimum(np.arange(n), np.arange(n)[::-1]) / min(ramp, max((n - 1) // 2, 1)), 1)
    return {**lane, "line": line + (move * (0.5 - 0.5 * np.cos(np.pi * ends)))[:, None] * left}


def short_m(lane: dict) -> float:
    return SHORT_M[0 if lane["street"] or lane["v"].max() < TURNING_MPS else 1]


def broken_off(lane: dict, room: Room, off_track: OffTrack) -> list[dict]:
    """The parts of the lane before and after what it would still run into, where that can be seen from the track. Each break
    makes its cars change lane, which thins the traffic for a long way back."""
    hit = room.hit(lane["line"], BENDS_M)
    hit &= off_track(lane["line"]) < tc.SEEN_M
    if not hit.any():
        return [lane]
    short = round(short_m(lane) / STEP_M)
    free = np.r_[False, np.abs(np.arange(len(hit))[:, None] - np.flatnonzero(hit)).min(axis=1) > short, False]
    spans = zip(np.flatnonzero(~free[:-1] & free[1:]), np.flatnonzero(free[:-1] & ~free[1:]))
    return [{**lane, "line": lane["line"][a:b], "v": lane["v"][a:b]} for a, b in spans if (b - a) * STEP_M >= PIECE_M]


def fitted(lane: dict, room: Room) -> dict:
    return moved_aside(lifted_onto(lane, room), room)


def with_room(lanes: list[dict], room: Room, off_track: OffTrack = lambda p: np.zeros(len(p))) -> list[dict]:
    """The lanes lifted, moved aside and broken off as the models need."""
    return [part for lane in lanes for part in broken_off(fitted(lane, room), room, off_track)]


def check() -> None:
    wall = lambda x, y0, y1, z0=0.0, z1=3.0: np.array([[[x, y0, z0], [x, y1, z0], [x, y0, z1]], [[x, y1, z0], [x, y1, z1], [x, y0, z1]]], float)  # noqa: E731
    flat = lambda x0, x1, z: np.array([[[x0, -5, z], [x1, -5, z], [x1, 5, z]], [[x0, -5, z], [x1, 5, z], [x0, 5, z]]], float)  # noqa: E731
    x = np.arange(0, 401, STEP_M)
    lane = {"line": np.column_stack([x, 0 * x, 0 * x]), "v": np.full(len(x), 13.0), "street": True}
    column = Room(wall(200, 0.6, 1.6), flat(0, 1, -9))
    past = moved_aside(lane, column)["line"]
    assert -0.9 < past[:, 1].min() < -0.3 and not column.hit(past).any() and np.allclose(past[[0, -1], 1], 0), "past a column on its free side"
    across = Room(wall(200, -5, 5), flat(0, 1, -9))
    parts = with_room([lane], across)
    assert [len(p["line"]) for p in parts] == [95, 95] and not any(across.hit(p["line"]).any() for p in parts), "a tunnel ends a street, and it starts again behind it"
    for at, end in ((-0.2, 0), (400.2, -1)):
        assert Room(wall(at, -5, 5), flat(0, 1, -9)).hit(lane["line"])[end], "a face just past a lane's end is found"
    assert not Room(wall(-1.0, -5, 5), flat(0, 1, -9)).hit(lane["line"]).any(), "a face a metre past the end is not in the way"
    fast = with_room([{**lane, "v": np.full(len(x), 28.0), "street": False}], across)
    assert all(abs(p["line"][end, 0] - 200) > SHORT_M[1] - 3 for p, end in zip(fast, (-1, 0))), "on a freeway there is room to change lane"
    deck = Room(flat(150, 250, 0.8), flat(150, 250, 0.8))
    z = lifted_onto(lane, deck)["line"][:, 2]
    assert np.allclose(z[78:122], 0.8) and z[0] == z[-1] == 0 and np.abs(np.diff(z)).max() < 0.15 and not deck.hit(lifted_onto(lane, deck)["line"]).any(), "up onto the road that is drawn"
    curb = Room(flat(150, 250, 0.3), flat(150, 250, 0.3))
    z = lifted_onto(lane, curb)["line"]
    assert z[70, 2] == z[130, 2] == 0 and np.allclose(z[75:126, 2], 0.3) and not curb.hit(z, BENDS_M).any(), "a low step lifts a car only right before it"
    post = wall(141, -1, 1, -1, 0.5)  # low enough to pass under a car that has begun to rise early
    z = lifted_onto(lane, Room(np.vstack([curb.solid, post]), curb.roads))["line"]
    assert z[70, 2] > 0.1, "and from further back where a car would strike something on the way up"
    assert lifted_onto(lane, Room(flat(150, 250, 5.0), flat(150, 250, 5.0)))["line"][:, 2].max() == 0, "and under a bridge"
    low = Room(flat(150, 250, -0.8), flat(150, 250, -0.8))
    z = lifted_onto({**lane, "street": False}, low)["line"][:, 2]
    assert np.allclose(z[85:115], -0.8) and z[0] == z[-1] == 0 and not low.hit(lifted_onto({**lane, "street": False}, low)["line"]).any(), "down onto a lower one"
    assert lifted_onto(lane, low)["line"][:, 2].min() == 0, "but not in a street"
    print("lane_room checks pass")


if __name__ == "__main__":
    check()
