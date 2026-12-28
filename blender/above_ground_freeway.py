"""I-280 beside the open stretch: its road surface, its concrete barriers and the San Jose Av /
Bosworth St exit sign the film shows over the northbound lanes.

Imported by blender/build_above_ground.py (needs Blender); it calls freeway() once per chunk
with that chunk's Builder, so the barriers load and unload with the ground they stand on.

Reads data/above_ground/plan.json's freeway (pipeline/plan_above_ground.py: each carriageway's
       OpenStreetMap centreline every 5 m with the lidar's road height, lanes, direction) through
       the caller, data/above_ground/tex/sign_bosworth.png (pipeline/open_air_textures.py) and
       the road squares data/above_ground/tex/freeway_road_<lanes>.jpg (above_ground_textures.py).

The road is its own surface over the ground photo: seen low across the lanes, the
photo's cars and the ground's paving detail smeared into a purple swirl. The squares are the Red
Line freeways' road (pipeline/open_air_freeway.road_texture, Caltrans lane lines) in concrete, as
the Cab Cam and the aerial photo show I-280 here.

Where things stand (Caltrans Highway Design Manual, 7th edition: 12 ft lanes, 10 ft outside and
5 ft inside shoulders; concrete barrier type 60, 36 in tall). The film shows a concrete barrier
along the northbound lanes on the track side (frames 28580 and 28686) and a median barrier
between the carriageways. The lidar shows no light poles along this stretch, so none are built.
"""
from __future__ import annotations

import math

import numpy as np

IN = 0.0254
ROAD_LIFT_M = 0.2  # over the ground, as blender/build_open_air_freeway.py
ROAD_REACH_M = 120.0  # roads within this of the track: past it the far overpass ends leave the ground
LANE, OUTSIDE_SHOULDER, INSIDE_SHOULDER = 12 * 12 * IN, 10 * 12 * IN, 5 * 12 * IN
# Concrete barrier type 60 (Caltrans standard plan A76A): 36 in tall, 24 in wide at the foot,
# with the safety-shape break 13 in up; the top is 6 in wide.
BARRIER = [(-12 * IN, 0.0), (-10 * IN, 3 * IN), (-6 * IN, 13 * IN), (-3 * IN, 36 * IN),
           (3 * IN, 36 * IN), (6 * IN, 13 * IN), (10 * IN, 3 * IN), (12 * IN, 0.0)]
MEDIAN_MAX_M = 40.0  # carriageways further apart than this have no shared median barrier
# The exit sign, placed from film frame 28686 (train at s 1100): it is 67 px wide at 1920, 215 px
# left of centre, so about 85 m ahead and 18 m to the left (fx 1022): s about 1183, on the
# northbound lanes' track-side shoulder. Its bottom stands about level with the overpass beyond.
SIGN_S, SIGN_W, SIGN_H, SIGN_BOTTOM_UP = 1183.0, 5.5, 2.75, 5.2
POST_W = 0.3


def leftward(pts: np.ndarray, ahead: np.ndarray | None = None) -> np.ndarray:
    """The step of one metre to the left at each point of a polyline. ahead: the road's direction at each point, if it
    is known. Without it the direction comes from the points, which at the end of a piece misses the bend beyond it, so
    two pieces that meet leave a wedge open between them."""
    if ahead is None:
        ahead = np.gradient(pts[:, :2], axis=0)
        ahead = ahead / np.maximum(np.linalg.norm(ahead, axis=1, keepdims=True), 1e-9)
    return np.column_stack([-ahead[:, 1], ahead[:, 0]])


def offset_line(pts: np.ndarray, d: float | np.ndarray, ahead: np.ndarray | None = None) -> np.ndarray:
    """A polyline moved sideways by d metres, or by d[i] at point i (positive to the left of its direction)."""
    out = pts.copy()
    out[:, :2] += np.reshape(d, (-1, 1)) * leftward(pts, ahead)
    return out


def cap(b, at: np.ndarray, left: np.ndarray, profile: list, mat, uv_tile: float, first_end: bool) -> None:
    """Closes one end of a swept shape with a flat face. Without it you look into a hollow deck or barrier."""
    ring = np.array([[*(at[:2] + x * left), at[2] + z] for x, z in profile])
    first, order = b.add_verts(ring), range(len(ring))
    b.face([first + k for k in (order if first_end else reversed(order))], mat,
           [(profile[k][0] / uv_tile, profile[k][1] / uv_tile) for k in (order if first_end else reversed(order))])


SHOULDER_M = 3.2  # the widest shoulder, 10 ft, and its line: where a road widens, this much at each side keeps its width and its edge line, and the lanes between take it up


def sweep_line(b, line: np.ndarray, profile: list, mat, uv_tile: float, ahead: np.ndarray | None = None, closed: bool = False, wider: np.ndarray | None = None) -> None:
    """Sweep a (lateral, up) profile along a polyline (lateral to the left of its direction). closed: with flat ends.
    wider: how much further out both sides lie at each point (SHOULDER_M), or how far each of the profile's points moves to the left at each point."""
    left = leftward(line, ahead)
    wider = np.zeros(len(line)) if wider is None else wider
    inner = max(max(abs(x) for x, _ in profile) - SHOULDER_M, 0.1)
    moves = wider if wider.ndim == 2 else wider[:, None] * [float(np.clip(x / inner, -1, 1)) for x, _ in profile]
    for k in (0, -1) if closed else ():
        cap(b, line[k], left[k], [(x + more, z) for more, (x, z) in zip(moves[k], profile)], mat, uv_tile, k == 0)
    m = len(profile)
    co = np.empty((len(line), m, 3))
    for k, (pl, pu) in enumerate(profile):
        co[:, k, :2] = line[:, :2] + (pl + moves[:, k])[:, None] * left
        co[:, k, 2] = line[:, 2] + pu
    first = b.add_verts(co.reshape(-1, 3))
    run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line[:, :2], axis=0), axis=1))]
    across = np.r_[0, np.cumsum(np.hypot(*np.diff(np.array(profile), axis=0).T))]
    for i in range(len(line) - 1):
        for k in range(m - 1):
            # right to left over the top, so faces point outward
            quad = [first + i * m + k, first + (i + 1) * m + k, first + (i + 1) * m + k + 1, first + i * m + k + 1]
            uv = [(run[i] / uv_tile, across[k] / uv_tile), (run[i + 1] / uv_tile, across[k] / uv_tile),
                  (run[i + 1] / uv_tile, across[k + 1] / uv_tile), (run[i] / uv_tile, across[k + 1] / uv_tile)]
            b.face(quad, mat, uv)


def track_side(line: np.ndarray, track) -> float:
    """+1 when the track lies to the left of this carriageway's direction, else -1."""
    mid = line[len(line) // 2]
    t = line[min(len(line) - 1, len(line) // 2 + 1), :2] - line[max(0, len(line) // 2 - 1), :2]
    left = np.array([-t[1], t[0]])
    i = int(np.hypot(*(track.xyz[:, :2] - mid[:2]).T).argmin())
    return 1.0 if (track.xyz[i, :2] - mid[:2]) @ left > 0 else -1.0


def in_chunk(line: np.ndarray, track, s0: float, s1: float) -> np.ndarray:
    """Mask of the line's points whose nearest track arclength is in [s0, s1)."""
    s = np.array([track.sl(p[:2])[0] for p in line])
    return (s >= s0) & (s < s1)


def runs(mask: np.ndarray) -> list[slice]:
    """Consecutive stretches of True, each with one point of overlap into the next."""
    out, start = [], None
    for i, m in enumerate(np.r_[mask, False]):
        if m and start is None:
            start = i
        elif not m and start is not None:
            out.append(slice(max(0, start - 1), min(len(mask), i + 1)))
            start = None
    return out


def median(near: dict, carriageways: list[dict]) -> np.ndarray | None:
    """Halfway between a carriageway and the nearest one running the other way, where they are close."""
    pts = np.array(near["points"])
    other = [np.array(c["points"]) for c in carriageways if c["with_train"] != near["with_train"]]
    if not other:
        return None
    them = np.vstack(other)
    out = []
    for p in pts:
        d = np.hypot(*(them[:, :2] - p[:2]).T)
        k = int(d.argmin())
        out.append((p + them[k]) / 2 if d[k] < MEDIAN_MAX_M else np.full(3, np.nan))
    return np.array(out)


def barriers(b, plan: dict, track, mat, s0: float, s1: float) -> None:
    """The barrier along each carriageway's track-side edge, and the median barrier."""
    ways = plan.get("freeway", [])
    for c in ways:
        pts = np.array(c["points"])
        side = track_side(pts, track)
        edge = offset_line(pts, side * (c["lanes"] * LANE / 2 + OUTSIDE_SHOULDER + 0.3))
        keep = in_chunk(edge, track, s0, s1)
        for r in runs(keep):
            if r.stop - r.start >= 2:
                sweep_line(b, edge[r], BARRIER, mat, 3.0)
        if c["with_train"] == 1:  # one median barrier per pair, drawn from the northbound side
            mid = median(c, ways)
            if mid is None:
                continue
            ok = ~np.isnan(mid[:, 0])
            for r in runs(ok & np.r_[in_chunk(np.nan_to_num(mid), track, s0, s1)]):
                if r.stop - r.start >= 2 and ok[r].all():
                    sweep_line(b, mid[r], BARRIER, mat, 3.0)


def box(b, corners: np.ndarray, z0: float, z1: float, mat) -> None:
    """An upright box over four plan corners (counter-clockwise), top and sides."""
    first = b.add_verts(np.vstack([np.column_stack([corners, np.full(4, z0)]), np.column_stack([corners, np.full(4, z1)])]))
    for k in range(4):
        k2 = (k + 1) % 4
        b.face([first + k, first + k2, first + 4 + k2, first + 4 + k], mat, [(0, 0), (1, 0), (1, 1), (0, 1)])
    b.face([first + 4, first + 5, first + 6, first + 7], mat, [(0, 0), (1, 0), (1, 1), (0, 1)])


def exit_sign(b, plan: dict, track, sign_mat, metal_mat, s0: float, s1: float) -> None:
    """The guide sign on two posts on the northbound lanes' track-side shoulder, facing traffic."""
    if not s0 <= SIGN_S < s1:
        return
    north = [c for c in plan.get("freeway", []) if c["with_train"] == 1]
    if not north:
        return
    pos, t, _ = track.frame(np.array([SIGN_S]))
    best = min(north, key=lambda c: np.hypot(*(np.array(c["points"])[:, :2] - pos[0, :2]).T).min())
    pts = np.array(best["points"])
    k = int(np.hypot(*(pts[:, :2] - pos[0, :2]).T).argmin())
    side = track_side(pts, track)
    shoulder = offset_line(pts, side * (best["lanes"] * LANE / 2 + OUTSIDE_SHOULDER / 2))[k]
    d = pts[min(k + 1, len(pts) - 1), :2] - pts[max(k - 1, 0), :2]
    d /= np.linalg.norm(d)
    across = np.array([-d[1], d[0]])  # the sign's width runs across the lanes
    centre = shoulder[:2]
    bottom = shoulder[2] + SIGN_BOTTOM_UP
    # Panel: front faces oncoming traffic (against the carriageway's direction), back plain metal.
    corners = [centre - across * SIGN_W / 2, centre + across * SIGN_W / 2]
    front = b.add_verts(np.array([[*corners[0], bottom], [*corners[1], bottom], [*corners[1], bottom + SIGN_H], [*corners[0], bottom + SIGN_H]]))
    facing = np.cross(np.r_[across, 0.0], [0.0, 0.0, 1.0])[:2]
    order = [0, 1, 2, 3] if facing @ -d > 0 else [1, 0, 3, 2]
    uv = {0: (0, 0), 1: (1, 0), 2: (1, 1), 3: (0, 1)}
    if order[0] == 1:
        uv = {1: (0, 0), 0: (1, 0), 3: (1, 1), 2: (0, 1)}
    b.face([front + i for i in order], sign_mat, [uv[i] for i in order])
    back = b.add_verts(np.array([[*c, z] for c, z in ((corners[0], bottom), (corners[1], bottom), (corners[1], bottom + SIGN_H), (corners[0], bottom + SIGN_H))])
                       - np.r_[-d * 0.05, 0.0])
    b.face([back + i for i in order[::-1]], metal_mat, [(0, 0), (1, 0), (1, 1), (0, 1)])
    # Two posts just behind the panel from the road up to its top, a third of the way in from each end.
    for f in (-1 / 3, 1 / 3):
        p = centre + across * f * SIGN_W + d * 0.25
        sq = np.array([p + POST_W / 2 * (o[0] * d + o[1] * across) for o in ((-1, -1), (1, -1), (1, 1), (-1, 1))])  # counter-clockwise
        box(b, sq, shoulder[2] - 0.3, bottom + SIGN_H, metal_mat)


def roads(b, plan: dict, track, roads_by_lanes: dict, s0: float, s1: float) -> None:
    """Each carriageway's asphalt and lane lines, one road square across and repeating along. The
    square's rows run from the left edge to the right, as sweep_line's v from right to left."""
    for c in plan.get("freeway", []):
        pts = np.array(c["points"]) + (0.0, 0.0, ROAD_LIFT_M)
        sl = np.array([track.sl(p[:2]) for p in pts])
        keep = (sl[:, 0] >= s0) & (sl[:, 0] < s1) & (np.abs(sl[:, 1]) < ROAD_REACH_M)
        half = (c["lanes"] * LANE + OUTSIDE_SHOULDER + INSIDE_SHOULDER) / 2
        for r in runs(keep):
            if r.stop - r.start >= 2:
                sweep_line(b, pts[r], [(-half, 0.0), (half, 0.0)], roads_by_lanes[c["lanes"]], 2 * half)


def freeway(b, plan: dict, track, mats, s0: float, s1: float) -> None:
    roads(b, plan, track, mats.road, s0, s1)
    barriers(b, plan, track, mats.barrier, s0, s1)
    exit_sign(b, plan, track, mats.sign, mats.sign_back, s0, s1)


def _check() -> None:
    """Offsets and stretches: a line moved 2 m left of an eastbound line is 2 m north of it."""
    line = np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0], [20.0, 0.0, 0.0]])
    assert np.allclose(offset_line(line, 2.0)[:, 1], 2.0)
    assert runs(np.array([False, True, True, False, True])) == [slice(0, 4), slice(3, 5)]
    assert math.isclose(BARRIER[3][1], 36 * IN)


if __name__ == "__main__":
    _check()
    print("above_ground_freeway checks pass")
