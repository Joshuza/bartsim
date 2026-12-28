"""Where a track's third rail has to stop because another track crosses or parts from it (blender/build_track.py).

At turnouts and crossovers its rail would stand in the other track's car outline (Red's other track into
the Millbrae leg at s -16255). Plain numpy, so test_third_rail.py runs without Blender.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

# The third rail is gapped where another track runs this close, centre to centre. A point of another file closer than
# SAME_TRACK_M is our own track drawn again (a toward line, a shared stub) and does not count. The gap runs on past where
# the tracks part and meet, so it covers the points of the switch where the tracks are still together.
THIRD_GAP_M = 3.5
SAME_TRACK_M = 0.6
THIRD_GAP_PAD_M = 12.0
# A track this much higher or lower crosses over or under ours and shares no switch with it. Under 12th and 19th St the
# two Red tracks run one above the other, 5.5 m apart.
OTHER_LEVEL_M = 3.0
# No rails are laid on this line beside San Francisco, the tube and West Oakland (s_main from, to): the other track there
# follows centerline_other.json and centerline_yellow_toward_balboa_park.json, up to 2.6 m from it. It is not a neighbour.
NOT_LAID = {"centerline_red_other.json": (0.0, 20068.0)}
CHUNK = 200  # points of another track measured against ours at once; only our stretch beside them is looked at


def other_tracks(centerline: Path, corridor: Path) -> list[np.ndarray]:
    """Points (s, east, north, up) of every track in the files beside this centerline and in the corridor, less our own."""
    out = []
    for f in sorted(centerline.parent.glob("centerline*.json")) + sorted(corridor.glob("track_*.json")):
        if f.resolve() == centerline.resolve():
            continue
        points = np.array(json.loads(f.read_text())["points"])
        if f.name in NOT_LAID:
            a, b = NOT_LAID[f.name]
            points = points[(points[:, 4] < a) | (points[:, 4] > b)]
        out.append(points[:, :4])
    return out


def facing_gaps(line: np.ndarray, data: dict, mains: list[np.ndarray]) -> list[tuple[float, float]]:
    """Where a side track's third rail would lie across the main track it joins: beside each of its switches that
    leaves the main on the side its third rail stands on. data is the side track's file, line its rows of s, east, north, up."""
    facing = [sw["one_rail_own_s"] for sw in data.get("switches", []) if sw["outer"] != data["third_rail_side"]]
    if not facing:
        return []
    return [(a, b) for a, b in third_rail_gaps(line, mains) if any(a <= hi and b >= lo for lo, hi in facing)]


def near_places(line: np.ndarray, points: np.ndarray) -> list[float]:
    """Our s beside each of another track's points that stands for a switch or a crossing on our level."""
    xy, hits = line[:, 1:3], []
    low, high = np.minimum(xy[:-1], xy[1:]) - THIRD_GAP_M, np.maximum(xy[:-1], xy[1:]) + THIRD_GAP_M  # each piece of ours, widened
    for p in np.array_split(points, len(points) // CHUNK + 1):
        beside = np.flatnonzero(((high > p[:, 1:3].min(0)) & (low < p[:, 1:3].max(0))).all(1)) if len(p) else []
        if not len(beside):
            continue
        start, step = xy[beside], xy[beside + 1] - xy[beside]
        rel = p[:, None, 1:3] - start[None]
        t = (rel * step).sum(2) / np.maximum((step**2).sum(1), 1e-12)
        d = np.linalg.norm(rel - np.clip(t, 0, 1)[..., None] * step, axis=2)
        nearest = d.argmin(1)
        row = np.arange(len(p))
        d, t, k = d[row, nearest], t[row, nearest], beside[nearest]
        past_end = ((k == 0) & (t < 0)) | ((k == len(line) - 2) & (t > 1))  # the next file's track carrying on
        along = np.clip(t, 0, 1)
        up = line[k, 3] + along * (line[k + 1, 3] - line[k, 3])
        use = (d > SAME_TRACK_M) & (d < THIRD_GAP_M) & ~past_end & (np.abs(p[:, 3] - up) < OTHER_LEVEL_M)
        hits += (line[k, 0] + along * (line[k + 1, 0] - line[k, 0]))[use].tolist()
    return hits


def third_rail_gaps(line: np.ndarray, others: list[np.ndarray]) -> list[tuple[float, float]]:
    """Stretches of this track, in its s, without a third rail. Rows of s, east, north, up."""
    gaps: list[list[float]] = []
    for s in sorted(s for points in others for s in near_places(line, points)):
        if gaps and s - gaps[-1][1] < 2 * THIRD_GAP_PAD_M:
            gaps[-1][1] = s
        else:
            gaps.append([s, s])
    return [(a - THIRD_GAP_PAD_M, b + THIRD_GAP_PAD_M) for a, b in gaps]


# The tracks that are drawn, by the name pipeline/check_rails.py has for them, and which file each is built from.
BUILT_FROM = {"centerline.json": ("main",), "centerline_red.json": ("main",), "centerline_west_oakland.json": ("main",), "centerline_red_millbrae.json": ("millbrae",),
              "centerline_red_other.json": ("other_south", "other_north"), "centerline_other.json": ("other_sf",), "centerline_yellow_toward_balboa_park.json": ("other_sf",)}


def drawn_tracks(sf: Path, corridor: Path) -> dict[str, np.ndarray]:
    """Every drawn track of the Red Line: rows of its own s, east, north, up, and the player's s beside it."""
    def load(f: Path) -> np.ndarray:
        p = np.array(json.loads(f.read_text())["points"], float)
        return p[:, :5] if p.shape[1] > 4 else np.column_stack([p[:, :4], p[:, 0]])

    red, other = load(sf / "centerline_red.json"), load(sf / "centerline_red_other.json")
    yellow = load(sf / "centerline_yellow_toward_balboa_park.json")  # the other track from Balboa Park to West Oakland
    leg = json.loads((sf / "centerline_red_millbrae.json").read_text())
    millbrae = np.array(leg["points"], float)
    out = {"main": red, "other_south": other[other[:, 4] < 0], "other_north": other[other[:, 4] > 20068.0],
           "other_sf": yellow[(yellow[:, 4] >= 0) & (yellow[:, 4] <= 20068.0)],
           "millbrae": np.column_stack([millbrae[:, :4], millbrae[:, 0]])[millbrae[:, 0] < leg["continues"]["shared_from_s"]]}
    return out | {f.stem.removeprefix("track_"): load(f) for f in sorted(corridor.glob("track_*.json"))}


def beside(centerline: Path, sf: Path, corridor: Path) -> list[np.ndarray]:
    """The drawn tracks but the one built from this file."""
    own = BUILT_FROM.get(centerline.name, (centerline.stem.removeprefix("track_"),))
    return [points[:, :4] for name, points in drawn_tracks(sf, corridor).items() if name not in own]


# Where the contact rail lies. It is not cut wherever another track comes near: BART's Cab Cam (yYVpPqd66FA,
# data/reference/frames/red/north at s 19000, 19060, 24001, 24379 and 37893) shows the outer rail and its cover running
# straight on past the switches of a crossover, which leave on the other side. It stops only where the other track lies on
# its own side. In the open the rail then goes on along the free side, as conductor rails do at turnouts; in a tunnel the
# walkway is there. Every end slopes down: "End Approaches: special sections of contact rail used at the ends of contact
# rail sections that ramp the collector shoe" (BART Facilities Standards, 34 24 13 1.03 H).
FACING_FROM_M = 0.15  # another track's middle this far over on the rail's side: from here to THIRD_GAP_M its wheels or cars would meet the rail
CLEAR_PAD_M = 2.0  # and this much further along
OVERLAP_M = 4.0  # the two sides run on past each other where it moves across
SHORTEST_M = 21.0  # no shorter piece is laid: a stub under a car's length feeds nothing (ASSUMED)
SIDE_SHORTEST_M = 40.0  # nor on a side track or crossover, whose trains are longer than this and draw from the rail ahead and behind (ASSUMED)
JOINED_M = 1.0  # a side track nearer than this to the one it leaves still lies in its bed, whose own rail is there
Run = tuple[float, float, int, bool, bool]


def facing(line: np.ndarray, others: list[np.ndarray], joins: bool = False) -> dict[int, list[tuple[float, float]]]:
    """For each side (+1 left, -1 right): the stretches of this track where a contact rail there would be in another track's way."""
    s = line[:, 0]
    fine = np.unique(np.concatenate([np.arange(s[0], s[-1], 1.0), [s[-1]]]))
    at = np.column_stack([np.interp(fine, s, line[:, k]) for k in (1, 2, 3)])
    way = np.gradient(at[:, :2], axis=0)
    way /= np.maximum(np.linalg.norm(way, axis=1), 1e-9)[:, None]
    bad = {1: np.zeros(len(fine), bool), -1: np.zeros(len(fine), bool)}
    start = np.vstack([o[:-1, 1:4] for o in others] or [np.zeros((0, 3))])
    step = np.vstack([np.diff(o[:, 1:4], axis=0) for o in others] or [np.zeros((0, 3))])
    long = np.hypot(step[:, 0], step[:, 1])
    real = (long > 0) & (long < 30)  # else two stretches of one file, not a piece of track
    start, step, long = start[real], step[real], long[real]
    low, high = np.minimum(start, start + step)[:, :2] - THIRD_GAP_M, np.maximum(start, start + step)[:, :2] + THIRD_GAP_M
    for part in np.array_split(np.arange(len(fine)), len(fine) // CHUNK + 1):
        p, w = at[part], way[part]
        near = ((high > p[:, :2].min(0)) & (low < p[:, :2].max(0))).all(1)
        if not near.any():
            continue
        a, d, n = start[near], step[near], long[near]
        rel = a[None, :, :2] - p[:, None, :2]
        t = -(rel * d[None, :, :2]).sum(2) / n**2
        beside = (t >= -1e-6) & (t <= 1 + 1e-6) & (np.abs(a[:, 2] + t * d[:, 2] - p[:, None, 2]) < OTHER_LEVEL_M)
        rel = rel + t[..., None] * d[None, :, :2]
        left = w[:, None, 0] * rel[..., 1] - w[:, None, 1] * rel[..., 0]
        for side in bad:
            over = side * left
            bad[side][part] |= (beside & (over > FACING_FROM_M) & (over < THIRD_GAP_M)).any(1)
            if joins:
                bad[side][part] |= (beside & (np.abs(over) < JOINED_M)).any(1)
    if joins:  # the next file's track, which only touches our end
        for end in (0, -1):
            touch = slice(0, 2) if end == 0 else slice(-2, None)
            for side in bad:
                if len(fine) > 4 and not bad[side][2 if end == 0 else -3]:
                    bad[side][touch] = False
    return {side: [(float(fine[i[0]]) - CLEAR_PAD_M, float(fine[i[-1]]) + CLEAR_PAD_M) for i in np.split(np.flatnonzero(b), np.flatnonzero(np.diff(np.flatnonzero(b)) > 2 * CLEAR_PAD_M) + 1) if len(i)]
            for side, b in bad.items()}


def less(a: float, b: float, cuts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """a..b without the cuts."""
    out = [(a, b)]
    for lo, hi in cuts:
        out = [p for x, y in out for p in ((x, min(y, lo)), (max(x, hi), y)) if p[1] - p[0] > 1e-6]
    return out


def goes_on(line: np.ndarray, others: list[np.ndarray], end: int) -> bool:
    """Whether another track carries on where this one ends (0 its start, -1 its end), in line with it."""
    p, inner = line[end], line[1 if end == 0 else -2]
    out = (p[1:3] - inner[1:3]) / max(np.linalg.norm(p[1:3] - inner[1:3]), 1e-9)
    for other in others:
        rel = other[:, 1:3] - p[1:3]
        ahead = rel @ out
        across = np.abs(rel @ np.array([-out[1], out[0]]))
        if np.any((ahead > 0.5) & (ahead < 6.0) & (across < 0.6) & (np.abs(other[:, 3] - p[3]) < 1.0)):
            return True
    return False


def laid_runs(line: np.ndarray, sides: list[tuple[float, float, int]], others: list[np.ndarray], open_air=lambda s: True, joins: bool = False) -> list[Run]:
    """The contact rail of one track as runs of (from, to, side, sloped at its start, sloped at its end).
    sides: (from, to, side) where it is wanted, away from platforms. joins: a side track, drawn into the track it leaves."""
    blocked, shortest = facing(line, others, joins), SIDE_SHORTEST_M if joins else SHORTEST_M
    shortest = min(shortest, 0.6 * (line[-1, 0] - line[0, 0]))  # a short track's own rail stays
    wanted: list[tuple[float, float, int]] = []
    for a, b, side in sides:  # neighbours on one side are one
        if wanted and wanted[-1][2] == side and a - wanted[-1][1] < 0.01:
            wanted[-1] = (wanted[-1][0], b, side)
        else:
            wanted.append((a, b, side))
    first, last = wanted[0][0], wanted[-1][1]
    own = [(p, q, side) for a, b, side in wanted for p, q in less(a if a == first else a - OVERLAP_M / 2, b if b == last else b + OVERLAP_M / 2, blocked[side])]
    own = [r for r in own if r[1] - r[0] >= shortest]
    holes = less(first, last, [(p, q) for p, q, _ in own])
    across = []
    for a, b in holes:
        side = -next(s for x, y, s in wanted if x <= (a + b) / 2 <= y)
        if open_air((a + b) / 2):
            across += [(p, q, side) for p, q in less(max(a - OVERLAP_M, first), min(b + OVERLAP_M, last), blocked[side])]
    runs = sorted(own + [r for r in across if r[1] - r[0] >= shortest])
    begins, ends = goes_on(line, others, 0) and first - line[0, 0] < 0.5, goes_on(line, others, -1) and line[-1, 0] - last < 0.5
    return [(a, b, side, not (begins and a == first), not (ends and b == last)) for a, b, side in runs]
