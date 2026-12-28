"""Roads as engineers lay them: one smooth line in plan and one smooth climb, fitted to the lidar.

A road's height used to come from the lidar cell under each point of its centre line, one way at a time.
A point in a gap of the lidar took the bare ground 17 m below the deck, and the ways that
meet at a junction each had their own idea of its height, so decks by MacArthur sank, kinked and broke off
in the air. Here all the ways of a stretch are fitted together:

  readings()  what the lidar saw across the lanes at every point, from every tile that has returns there
  Network     the ways cut into points every few metres. Where ways meet they share one point, so their
              ends cannot come apart
  fit()       the smoothest line through the readings: a reading far off the line (a truck, a tree, another
              deck on top) is left out, and the grade changes slowly, as on a road's vertical curve
  plan()      the same for the line in plan, which rounds off the corners between OpenStreetMap's points

How fast the grade may change. Caltrans asks for vertical curves at least 10 times the design speed long
where the grade changes by 2 percent or more at 40 mph or more (Highway Design Manual, index 204.4, as its
checklist DIB 78-04 gives it: 10 V, in feet), so 500 ft for a 5 percent change at 50 mph: 1 percent in 30 m.
BEND is that rate, as what is usual and not as a limit, since the lidar shows some ramps that turn faster.

numpy and scipy only, with no knowledge of BART: the callers say where a road must keep clear of something.
  tools/lidar/.venv/bin/python pipeline/road_profile.py   runs the check
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable
from itertools import pairwise

import numpy as np
from scipy import sparse
from scipy.ndimage import median_filter
from scipy.sparse import csgraph
from scipy.sparse.linalg import spsolve

LIFT_SPREAD = 8  # samples either side of a bump in the drawn ground over which a road rises to it and comes down again
STEP_M = 5.0
READING_M = 0.06        # how far a good reading usually lies from the true road
BEND = 1 / 3000         # usual change of grade per metre (1 percent in 30 m, see above)
OFF_LINE_M = 0.35       # a reading this far off the fitted line counts for little
OSM_M, TURN = 0.4, 4e-4  # how far OpenStreetMap's line usually lies off the road, and the usual change of curvature per metre
GUESS_M = 2.0           # how far a guessed height may lie off
HELD_M = 0.005          # a height that has to be kept is kept this closely
CLEAR_M = 0.0002        # and a clearance this closely, also where it is asked for at one point only: the road's stiffness
                        # pulled it 0.8 m under. The points beside it come up with it, so there is no kink
CORNER_COS = np.cos(np.radians(35))   # a sharper turn is a street corner and stays one
THROUGH_COS = np.cos(np.radians(30))  # ways that meet straighter than this run on into each other
ARM = 4                 # points each side of a junction that are fitted as one line through it
ACROSS, ALONG_M = 7, (-2.0, -1.0, 0.0, 1.0, 2.0)  # where readings are taken round each point
# OpenStreetMap runs two ramps that merge to one point on the wider road's centre line, so their decks met it
# in the middle and left a notch at each of its corners (s 25038). Over GORE_M each moves over to its own edge.
GORE_M = 60.0
SMOOTH_SAMPLES = 7      # road_height()'s running median of the surface model, 35 m
LEAST_SEEN = 0.2        # with fewer of them than this share, the point has no reading


class Network:
    """Ways cut into points: ways[k] is (keys, xy), a key and a place for each of its nodes."""

    def __init__(self, ways: list[tuple[list, np.ndarray]], step: float = STEP_M) -> None:
        uses = Counter(key for keys, _ in ways for key in set(keys))
        self.runs: list[np.ndarray] = []     # the points of each way, as places in self.xy
        self.corners: list[set[int]] = []    # which of them are sharp corners
        self.at: dict = {}                   # the point of each shared node
        points: list[np.ndarray] = []

        def node(key, xy) -> int:
            if key not in self.at:
                self.at[key] = len(points)
                points.append(xy)
            return self.at[key]

        for keys, xy in ways:
            sharp = {k for k in range(1, len(xy) - 1) if cosine(xy[k] - xy[k - 1], xy[k + 1] - xy[k]) < CORNER_COS}
            stops = [0, *(k for k in range(1, len(xy) - 1) if uses[keys[k]] > 1 or k in sharp), len(xy) - 1]
            run, corner = [node(keys[0], xy[0])], set()
            for a, b in pairwise(stops):
                for p in evenly(xy[a:b + 1], step)[1:-1]:
                    run.append(len(points))
                    points.append(p)
                run.append(node(keys[b], xy[b]))
                if b in sharp:
                    corner.add(run[-1])
            self.runs.append(np.array(run))
            self.corners.append(corner)
        self.xy = np.array(points, float)
        self.strings = [s for run, corner in zip(self.runs, self.corners) for s in cut(run, corner)] + self.through()

    def arms(self) -> dict[int, list[tuple[int, int, np.ndarray]]]:
        """At each way's end: (way, which end, the points from there along it)."""
        out: dict[int, list] = {}
        for k, run in enumerate(self.runs):
            for end, arm in ((0, run[:ARM]), (-1, run[::-1][:ARM])):
                out.setdefault(int(run[end]), []).append((k, end, arm))
        return out

    def along(self) -> sparse.csr_matrix:
        """The net as distances from each point to the next along its roads."""
        a, b = (np.concatenate([run[i:len(run) - 1 + i] for run in self.runs]) for i in (0, 1))
        return sparse.csr_matrix((np.maximum(np.hypot(*(self.xy[a] - self.xy[b]).T), 0.1), (a, b)), (len(self.xy),) * 2)

    def next_to(self) -> dict[tuple[int, int], np.ndarray]:
        """For each way's end, the points of the way that runs straight on from it, the straightest one."""
        inside: dict[int, list[np.ndarray]] = {}  # a way that passes through the node runs on both ways
        ends = self.arms()
        for run in self.runs:
            for i in range(1, len(run) - 1):
                if int(run[i]) in ends:
                    inside.setdefault(int(run[i]), []).extend([run[i:i + ARM], run[:i + 1][::-1][:ARM]])
        out = {}
        for at, here in ends.items():
            for k, end, arm in here:
                others = [a for j, e, a in here if (j, e) != (k, end)] + inside.get(at, [])
                straight = [cosine(self.xy[at] - self.xy[arm[1]], self.xy[a[1]] - self.xy[at]) for a in others]
                if straight and max(straight) > THROUGH_COS:
                    out[k, end] = others[int(np.argmax(straight))]
        return out

    def through(self) -> list[np.ndarray]:
        """The short lines over each junction, so a road does not change its grade or direction there at once."""
        return [np.r_[(self.runs[k][:ARM] if end == 0 else self.runs[k][::-1][:ARM])[::-1], on[1:]] for (k, end), on in self.next_to().items()]


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(a @ b) / max(float(np.hypot(*a) * np.hypot(*b)), 1e-9)


def evenly(xy: np.ndarray, step: float) -> np.ndarray:
    """Points about step apart along a line, equally spaced, with both its ends."""
    run = np.r_[0.0, np.cumsum(np.hypot(*np.diff(xy, axis=0).T))]
    at = np.linspace(0.0, run[-1], max(1, round(run[-1] / step)) + 1)
    return np.column_stack([np.interp(at, run, xy[:, 0]), np.interp(at, run, xy[:, 1])])


def cut(run: np.ndarray, corners: set[int]) -> list[np.ndarray]:
    stops = [0, *(i for i in range(1, len(run) - 1) if int(run[i]) in corners), len(run) - 1]
    return [run[a:b + 1] for a, b in pairwise(stops)]


def changes(xy: np.ndarray, strings: Iterable[np.ndarray], order: int) -> sparse.csr_matrix:
    """One row for each place along the strings: the order-th change per metre along the way of any value
    given at the points (1: the grade, 2: how fast the grade changes, 3: how fast that changes)."""
    rows = []
    for s in strings:
        if len(s) <= order:
            continue
        pick = sparse.csr_matrix((np.ones(len(s)), (np.arange(len(s)), s)), (len(s), len(xy)))
        at = np.r_[0.0, np.cumsum(np.maximum(np.hypot(*np.diff(xy[s], axis=0).T), 0.3 * STEP_M))]
        for _ in range(order):
            gap = 1 / np.diff(at)
            pick = sparse.diags(gap) @ (pick[1:] - pick[:-1])
            at = (at[1:] + at[:-1]) / 2
        rows.append(pick)
    return sparse.vstack(rows).tocsr() if rows else sparse.csr_matrix((0, len(xy)))


def solve(stiff: sparse.csr_matrix, data: np.ndarray, weight: np.ndarray) -> np.ndarray:
    """The values that balance the stiffness against the data; weight 0 where there is none."""
    weight = np.maximum(weight, 1e-6)
    return spsolve((stiff + sparse.diags(weight)).tocsc(), weight[:, None] * data if data.ndim > 1 else weight * data)


def plan(net: Network, loose: float = OSM_M) -> np.ndarray:
    """The points moved onto a line whose curvature changes slowly, with the sharp corners where they were.
    loose: how far a point usually lies off that line."""
    d = changes(net.xy, net.strings, 3) / TURN
    weight = np.full(len(net.xy), loose ** -2)
    weight[[c for corners in net.corners for c in corners]] = HELD_M ** -2
    return solve(d.T @ d, net.xy, weight)


def fit(net: Network, seen: np.ndarray, floor: np.ndarray | None = None, ceiling: np.ndarray | None = None,
        held: dict[int, float] | None = None, guess: np.ndarray | None = None, all_good: bool = False) -> np.ndarray:
    """The height at each point. seen: the readings, NaN where there is none. floor and ceiling: heights the
    road has to keep over or under, -inf and inf where it is free. held: points whose height is given. guess: rough
    heights for points with no reading, NaN for none. all_good: no reading is left out. NaN comes back for a group of
    roads with neither a reading nor a guess."""
    d = changes(net.xy, net.strings, 2) / BEND
    stiff = (d.T @ d).tocsr()
    have = np.isfinite(seen)
    data, weight = np.where(have, seen, 0.0), np.where(have, READING_M ** -2, 0.0)
    if guess is not None:
        rough = ~have & np.isfinite(guess)
        data, weight = np.where(rough, guess, data), np.where(rough, GUESS_M ** -2, weight)
    for k, z in (held or {}).items():
        data[k], weight[k], have[k] = z, HELD_M ** -2, False
    z = solve(stiff, data, weight)
    trust = 1.0
    for off in () if all_good else (*np.geomspace(8.0, OFF_LINE_M, 9), *[OFF_LINE_M] * 4):  # first lenient, then strict
        trust = 1 / (1 + ((data - z) / off) ** 2) ** 2
        z = solve(stiff, data, np.where(have, weight * trust, weight))
    weight = np.where(have, weight * trust, weight)
    floor, ceiling = (np.full(len(z), v) if b is None else b for b, v in ((floor, -np.inf), (ceiling, np.inf)))
    for _ in range(12):
        low, high = z < floor - 2 * HELD_M, z > ceiling + 2 * HELD_M
        if not (low | high).any():
            break
        data = np.where(low, floor + HELD_M, np.where(high, ceiling - HELD_M, data))
        weight = np.where(low | high, CLEAR_M ** -2, weight)
        z = solve(stiff, data, weight)
    return np.where(reached(net, (weight > 0)), z, np.nan)


def eased(lift: np.ndarray, joined: sparse.csr_matrix) -> np.ndarray:
    """A lift that covers the highest one within LIFT_SPREAD points along the roads and comes and goes gently, on into
    the roads that go on from this one. joined: which points are next to each other."""
    joined = (joined + joined.T).astype(float).sign()
    beside = np.maximum(np.asarray(joined.sum(axis=1)).ravel(), 1)
    for _ in range(LIFT_SPREAD):
        lift = np.maximum(lift, joined.multiply(lift).max(axis=1).toarray().ravel())
    for _ in range(LIFT_SPREAD ** 2 // 2):  # each round evens out one point's reach: together a bell half as wide as the spread
        lift = (lift + joined @ lift / beside) / 2
    return lift


def reached(net: Network, known: np.ndarray) -> np.ndarray:
    """The points joined by road to one whose height is known. The others have none, and came out at 0 m without a word."""
    a, b = (np.concatenate([run[i:len(run) - 1 + i] for run in net.runs]) for i in (0, 1))
    group = csgraph.connected_components(sparse.csr_matrix((np.ones(len(a)), (a, b)), (len(net.xy),) * 2), directed=False)[1]
    return np.isin(group, group[known])


def around(xy: np.ndarray, tangent: np.ndarray, width: np.ndarray) -> np.ndarray:
    """(n, m, 2) the places round each point where the road is read: across its lanes and a little along it."""
    left = np.column_stack([-tangent[:, 1], tangent[:, 0]])
    half = np.maximum(width / 2 - 1.5, 0.5 * width / 2)  # off the barriers
    across = np.linspace(-1, 1, ACROSS)
    return np.stack([xy + a * tangent + (c * half)[:, None] * left for a in ALONG_M for c in across], axis=1)


def tangents(net: Network) -> np.ndarray:
    """The direction of the road at each point; at a junction that of the last way through it."""
    out = np.zeros((len(net.xy), 2))
    for run in net.runs:
        t = np.gradient(net.xy[run], axis=0) if len(run) > 1 else np.ones((1, 2))
        out[run] = t / np.maximum(np.hypot(*t.T), 1e-9)[:, None]
    return out


def readings(look: Callable[[np.ndarray], np.ndarray], places: np.ndarray) -> np.ndarray:
    """The middle one of the heights seen round each point, NaN where too few were. look: heights at (n, 2), NaN for none."""
    z = look(places.reshape(-1, 2)).reshape(places.shape[:2])
    enough = np.isfinite(z).mean(1) >= LEAST_SEEN
    out = np.full(len(z), np.nan)
    out[enough] = np.nanmedian(z[enough], axis=1)
    return out


def side_by_side(found: list[dict]) -> list[dict]:
    """Freeway carriageways that merge into a wider one, or split off it, moved to its two edges (GORE_M)."""
    ends: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for k, c in enumerate(found):
        for e in (0, -1):
            if c["road"].isdigit():
                ends.setdefault(tuple(round(v / 1.5) for v in c["points"][e][:2]), []).append((k, e))
    out = [{**c, "points": [list(q) for q in c["points"]]} for c in found]
    ahead = lambda k, e: np.array(found[k]["points"][::1 if e == 0 else -1][min(10, len(found[k]["points"]) - 1)][:2])  # noqa: E731
    for meet in ends.values():
        wide, *rest = sorted(meet, key=lambda ke: -found[ke[0]]["width"])
        if len(rest) != 2 or found[rest[0][0]]["width"] >= found[wide[0]]["width"]:
            continue
        at = np.array(found[wide[0]]["points"][wide[1]][:2])
        way = ahead(*wide) - at
        left = np.array([-way[1], way[0]]) / max(float(np.hypot(*way)), 1e-9)
        for side, (k, e) in zip((1, -1), sorted(rest, key=lambda ke: -float((ahead(*ke) - at) @ left))):
            pts = out[k]["points"]
            xy = np.array([q[:2] for q in found[k]["points"]])
            run = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
            near = np.clip(1 - (run if e == 0 else run[-1] - run) / min(GORE_M, max(run[-1], 1.0)), 0, 1)
            for i, w in enumerate(near * near * (3 - 2 * near)):
                over = side * (found[wide[0]]["width"] - found[k]["width"]) / 2 * float(w) * left
                pts[i][:2] = [round(pts[i][0] + float(over[0]), 2), round(pts[i][1] + float(over[1]), 2)]
    return out


def resample(xy: np.ndarray, step: float) -> np.ndarray:
    """Points every step metres along a polyline, both ends kept."""
    run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    at = np.r_[np.arange(0, run[-1], step), run[-1]]
    return np.column_stack([np.interp(at, run, xy[:, 0]), np.interp(at, run, xy[:, 1])])


def road_height(dsm: np.ndarray, dtm: np.ndarray, bridge: bool) -> np.ndarray:
    """The road surface along a way (see the header); gaps are filled along the way."""
    z = dtm.copy()
    if bridge:
        z = median_filter(np.where(np.isfinite(dsm), dsm, dtm), size=SMOOTH_SAMPLES, mode="nearest")
    ok = np.isfinite(z)
    return np.interp(np.arange(len(z)), np.flatnonzero(ok), z[ok]) if ok.any() else z


def check() -> None:
    """A ramp over a street: a gap in the lidar, a truck and a deck above do not move it, and two ways meet smoothly."""
    bump = eased(np.where(np.arange(60) == 30, 0.5, 0.0), sparse.diags([np.ones(59)], [1], format="csr"))
    assert bump[30] > 0.45 and np.abs(np.diff(bump, 2)).max() < 0.02, "a road goes gently over a bump in the drawn ground"
    xy = lambda a, b, n: np.column_stack([np.linspace(a, b, n), np.zeros(n)])  # noqa: E731
    net = Network([(["a", "b", "c"], xy(0, 100, 3)), (["c", "d"], xy(100, 300, 2)), (["c", "e"], np.array([[100.0, 0], [220, 60]]))])
    assert net.runs[0][-1] == net.runs[1][0] == net.runs[2][0], "the ways share the point they meet at"
    x = net.xy[:, 0]
    true = 10 + 0.04 * x - 0.04 * np.maximum(x - 150, 0) ** 2 / 300
    seen = true + np.random.default_rng(1).normal(0, 0.03, len(x))
    seen[(x > 60) & (x < 90)] = np.nan
    seen[(x > 30) & (x < 40)] += 3.5  # a truck
    seen[(x > 180) & (x < 200)] += 7  # another deck on top
    seen[(x > 240) & (x < 262)] = 0   # the bare ground below
    z = fit(net, seen)
    assert np.abs(z - true).max() < 0.15, f"{np.abs(z - true).max():.2f} m off"
    run = net.runs[1]
    bend = np.abs(np.diff(z[run], 2)) / 25
    assert bend.max() < 4 * BEND, "no kink"
    up = fit(net, seen, floor=np.where(np.abs(x - 200) < 6, true + 1.0, -np.inf))
    assert (up[np.abs(x - 200) < 6] > true[np.abs(x - 200) < 6] + 0.97).all() and abs(up[0] - true[0]) < 0.15, "held over a floor"
    one = fit(net, np.full(len(x), 50.0), floor=np.where(np.arange(len(x)) == 30, 51.0, -np.inf), all_good=True)
    assert one[30] > 50.99 and np.abs(np.diff(one[net.runs[1]], 2)).max() / 25 < 0.01, "a floor at one point is kept too, with the road beside it coming up"
    apart = Network([(["a", "b"], xy(0, 50, 2)), (["m", "n"], xy(500, 550, 2))])
    some = fit(apart, np.where(apart.xy[:, 0] < 100, 7.0, np.nan))
    assert np.allclose(some[apart.runs[0]], 7.0) and np.isnan(some[apart.runs[1]]).all(), "a road nobody saw has no height"
    lone = fit(net, np.where(x > 60, np.nan, seen), guess=np.full(len(x), 13.0))
    assert abs(lone[-1] - 13) < 1.5, "with no reading a road goes to the guess"
    far_off = fit(net, true, held={0: 12.0, 1: 14.0}, all_good=True)
    assert abs(far_off[20] - true[20]) < 0.5, "a steep start does not carry the road away from its readings"
    fixed = fit(net, seen, held={0: 12.0})
    assert abs(fixed[0] - 12) < 0.02
    bent = Network([(list("abcde"), np.array([[0.0, 0], [40, 0], [78, 12], [112, 34], [140, 62]])), (["e", "f", "g"], np.array([[140.0, 62], [140, 100], [180, 100]]))])
    turn = lambda p: np.degrees(np.abs(np.diff(np.unwrap(np.arctan2(*np.diff(p, axis=0).T[::-1])))))  # noqa: E731
    after = plan(bent)
    assert turn(after[bent.runs[0]]).max() < 0.5 * turn(bent.xy[bent.runs[0]]).max(), "the kinks in plan are spread out"
    assert np.abs(after - bent.xy).max() < 1.5 and np.abs(after[bent.at["f"]] - [140, 100]).max() < 0.05, "the street corner stays"
    look = lambda p: np.where(p[:, 0] % 2 < 1, 5.0, np.nan)  # noqa: E731
    assert np.allclose(readings(look, around(net.xy, tangents(net), np.full(len(x), 12.0))), 5.0)
    road = lambda a, b, w: {"road": "2", "width": w, "points": [[*(np.array(a) + (np.array(b) - a) * k / 50), 5.0, 0.0, True] for k in range(51)]}  # noqa: E731
    merged = side_by_side([road((0, 0), (100, 0), 20.0), road((-100, 20), (0, 0), 12.0), road((-100, -20), (0, 0), 12.0)])
    assert merged[1]["points"][-1][1] == 4.0 and merged[2]["points"][-1][1] == -4.0 and merged[1]["points"][0][1] == 20, "two ramps meet a road at its edges"
    assert np.allclose(resample(np.array([[0.0, 0.0], [12.0, 0.0]]), 5.0)[:, 0], [0, 5, 10, 12])
    dsm, dtm = np.full(11, 12.0), np.zeros(11)
    dsm[5] = 16.0  # a truck on the deck
    assert np.allclose(road_height(dsm, dtm, True), 12.0) and np.allclose(road_height(dsm, dtm, False), 0.0)


if __name__ == "__main__":
    check()
    print("road_profile checks pass")
