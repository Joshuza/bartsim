"""Bridges over the open stretch, built as structures: a concrete deck slab with parapets (or, on
the footbridge, railings), girders under it, bents of columns with a cap beam, and abutment walls
where the deck meets the ground.

Imported by blender/build_above_ground.py (needs Blender); it calls bridge() for each deck.

Reads each deck of data/above_ground/plan.json (pipeline/plan_above_ground.py: the lidar's bridge
       class as a 1 m grid of cells and their top heights) through the caller.

How a deck becomes a bridge. Its long axis is the main direction of its cells. Every STATION_M
along that axis the cells within a metre of the cross line give the deck's two edges and its top
(the lower quartile of their heights, so railings standing on the deck do not lift it). The
pieces are swept between those stations. The film shows the Paulding Street overpass (s 1240,
frame 28847) as a concrete slab on deep girders with a solid parapet, its underside and girders
in deep shade (mats.soffit, pipeline/open_air_textures.py SOFFIT_SHADE), and the footbridge (s 950,
frame 28460) as a narrow deck with mesh railings. The lidar does not see under a deck, so
girders, bents and abutments are ASSUMED typical Caltrans sizes.
"""
from __future__ import annotations

import numpy as np

STATION_M = 2.0
SMOOTH_STATIONS = 5
SLAB_T = 0.30  # deck slab thickness
GIRDER_W, GIRDER_D, GIRDER_EVERY = 0.45, 1.0, 2.6  # concrete girders under a road deck (ASSUMED)
FOOT_MAX_W = 5.0  # a deck narrower than this is a footbridge
PARAPET = [(-0.25, 0.0), (-0.25, 0.85), (0.0, 0.85), (0.0, 0.0)]  # a road deck's solid parapet, 0.85 m (ASSUMED), inside to outside
RAIL_H = 1.2  # footbridge railing height (ASSUMED)
MESH_M = 0.1016  # what one repeat of chainlink.png covers, as build_open_air_walls.py
BENT_EVERY, COLUMN_W, CAP_D = 18.0, 0.9, 0.9  # bents of columns under road decks, square columns, cap beam depth
MIN_CLEAR = 1.0  # build supports only where the deck's underside is this far above the ground


def smoothed(v: np.ndarray) -> np.ndarray:
    """A running mean over SMOOTH_STATIONS stations, the ends held."""
    k = min(SMOOTH_STATIONS, len(v))
    padded = np.pad(v, k // 2, mode="edge")
    return np.convolve(padded, np.ones(k) / k, mode="valid")[:len(v)]


def stations(d: dict) -> dict | None:
    """The deck as cross-sections along its long axis: centre xy, cross direction, edge offsets and top z."""
    mask, top, c = np.array(d["mask"], bool), np.array(d["top"]), d["cell"]
    rr, qq = np.nonzero(mask)
    pts = np.column_stack([d["x0"] + (qq + 0.5) * c, d["y0"] + (rr + 0.5) * c])
    z = top[rr, qq]
    centre = pts.mean(0)
    axis, cross = np.linalg.svd(pts - centre, full_matrices=False)[2][:2]
    if axis[0] * cross[1] - axis[1] * cross[0] < 0:  # cross to the left of axis, so swept faces wind outward
        cross = -cross
    along, side = (pts - centre) @ axis, (pts - centre) @ cross
    rows = []
    for t in np.arange(along.min() + 0.5, along.max() - 0.4, STATION_M):
        here = np.abs(along - t) < 1.0
        if here.sum() < 2:
            continue
        lo, hi = side[here].min() - 0.5, side[here].max() + 0.5
        rows.append((t, lo, hi, float(np.percentile(z[here], 25))))
    if len(rows) < 2:
        return None
    t, lo, hi, zt = (np.array(v) for v in zip(*rows))
    # The cells step a metre at a time along a skewed or curved edge: smooth over SMOOTH_STATIONS.
    lo, hi, zt = (smoothed(v) for v in (lo, hi, zt))
    return {"centre": centre, "axis": axis, "cross": cross, "t": t, "lo": lo, "hi": hi, "top": zt,
            "width": float(np.median(hi - lo))}


def at(st: dict, offset: np.ndarray, up: np.ndarray) -> np.ndarray:
    """World points at each station: offset across the deck, up from its top (arrays per station)."""
    xy = st["centre"] + np.outer(st["t"], st["axis"]) + np.outer(offset, st["cross"])
    return np.column_stack([xy, st["top"] + up])


def skin(b, rings: list[np.ndarray], mat, closed: bool = False, along_m: float = 3.0, across: float = 1 / 3) -> None:
    """Quads between consecutive stations for a list of point rows (each row one profile point per station). The
    picture repeats every along_m, and this much of it (across) lies between two rows."""
    m = len(rings)
    n = len(rings[0])
    first = b.add_verts(np.stack(rings, axis=1).reshape(-1, 3))
    edges = list(zip(range(m - 1), range(1, m))) + ([(m - 1, 0)] if closed else [])
    run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(rings[0][:, :2], axis=0), axis=1))]
    for i in range(n - 1):
        for a, c in edges:
            quad = [first + i * m + a, first + (i + 1) * m + a, first + (i + 1) * m + c, first + i * m + c]
            b.face(quad, mat, [(run[i] / along_m, a * across), (run[i + 1] / along_m, a * across), (run[i + 1] / along_m, c * across), (run[i] / along_m, c * across)])


def bar(b, st: dict, offset: np.ndarray, width: float, z_top: np.ndarray, z_bottom: np.ndarray, mat) -> None:
    """A longitudinal box (girder, parapet, rail) of a given width centred on offset, from z_bottom up to z_top (relative to the deck top)."""
    corners = [(offset - width / 2, z_bottom), (offset - width / 2, z_top), (offset + width / 2, z_top), (offset + width / 2, z_bottom)]
    skin(b, [at(st, o, u) for o, u in corners], mat, closed=True)


def bridge(b, d: dict, mats, ground_at, clear_of_tracks) -> None:
    st = stations(d)
    if st is None:
        return
    n = len(st["t"])
    zero = np.zeros(n)
    foot = st["width"] < FOOT_MAX_W
    lo, hi = st["lo"], st["hi"]
    # slab: deck top and edges in one sweep (right edge, over the top, left edge), the underside in shade
    skin(b, [at(st, lo, zero - SLAB_T), at(st, lo, zero), at(st, hi, zero), at(st, hi, zero - SLAB_T)], mats.wall)
    skin(b, [at(st, hi, zero - SLAB_T), at(st, lo, zero - SLAB_T)], mats.soffit)
    if foot:
        for edge in (lo + 0.05, hi - 0.05):
            bar(b, st, edge, 0.06, zero + RAIL_H, zero + RAIL_H - 0.06, mats.rust)  # top rail
            skin(b, [at(st, edge, zero), at(st, edge, zero + RAIL_H)], mats.chainlink, along_m=MESH_M, across=RAIL_H / MESH_M)
        for edge in (lo + 0.3, hi - 0.3):
            bar(b, st, edge, 0.35, zero - SLAB_T, zero - SLAB_T - 0.45, mats.rust)  # steel edge beams
        girders = []
    else:
        for edge, inward in ((lo, 1), (hi, -1)):
            bar(b, st, edge + inward * 0.125, 0.25, zero + 0.85, zero, mats.wall)
        count = max(2, int(round(st["width"] / GIRDER_EVERY)))
        girders = [lo + (hi - lo) * (k + 0.5) / count for k in range(count)]
        for g in girders:
            bar(b, st, g, GIRDER_W, zero - SLAB_T, zero - SLAB_T - GIRDER_D, mats.soffit)
    underside = SLAB_T + (0.45 if foot else GIRDER_D)
    supports(b, st, mats, ground_at, clear_of_tracks, underside, foot)


def supports(b, st: dict, mats, ground_at, clear_of_tracks, underside: float, foot: bool) -> None:
    """Bents every BENT_EVERY (two or more columns under a cap beam; one column under a
    footbridge) and an abutment wall at each end, wherever the deck is above the ground and
    the support would stand clear of the tracks."""
    n = len(st["t"])
    picks = [0, n - 1] + list(range(int(BENT_EVERY / STATION_M), n - 1, int(BENT_EVERY / STATION_M)))
    for i in sorted(set(picks)):
        is_end = i in (0, n - 1)
        bottom = st["top"][i] - underside
        if is_end:  # abutment: a wall across the deck's end down to the ground
            mid = st["centre"] + st["t"][i] * st["axis"]
            g = ground_at(mid)
            if g is None or bottom - g < MIN_CLEAR or not clear_of_tracks(mid):
                continue
            ends = [mid + st["lo"][i] * st["cross"], mid + st["hi"][i] * st["cross"]]
            back = -st["axis"] * 0.6 if i == 0 else st["axis"] * 0.6
            corners = np.array([ends[0], ends[1], ends[1] + back, ends[0] + back])
            box_up(b, corners, g - 0.5, bottom, mats.wall)
            continue
        offs = [(st["lo"][i] + st["hi"][i]) / 2] if foot else [st["lo"][i] + 1.2, st["hi"][i] - 1.2]  # a curved deck leaves its axis
        placed = []
        for o in offs:
            p = st["centre"] + st["t"][i] * st["axis"] + o * st["cross"]
            g = ground_at(p)
            if g is None or bottom - g < MIN_CLEAR or not clear_of_tracks(p):
                continue
            placed.append((p, g))
        capped = len(placed) == 2  # a column alone has no cap beam and goes up to the girders itself
        w = COLUMN_W / 2 if not foot else 0.25
        for p, g in placed:
            sq = np.array([p + w * (sa * st["axis"] + sc * st["cross"]) for sa, sc in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
            box_up(b, sq, g - 0.5, bottom - (CAP_D if capped else 0), mats.wall)
        if capped:  # cap beam across the bent, under the girders
            (a, _), (c, _) = placed
            corners = np.array([a - 0.5 * st["axis"] - 0.6 * st["cross"], c - 0.5 * st["axis"] + 0.6 * st["cross"],
                                c + 0.5 * st["axis"] + 0.6 * st["cross"], a + 0.5 * st["axis"] - 0.6 * st["cross"]])
            box_up(b, corners, bottom - CAP_D, bottom, mats.wall)


def box_up(b, corners: np.ndarray, z0: float, z1: float, mat) -> None:
    """An upright box over four plan corners, sides and both ends, wound outward whichever way the corners run."""
    area = 0.5 * np.sum(corners[:, 0] * np.roll(corners[:, 1], -1) - np.roll(corners[:, 0], -1) * corners[:, 1])
    c = corners if area > 0 else corners[::-1]
    first = b.add_verts(np.vstack([np.column_stack([c, np.full(4, z0)]), np.column_stack([c, np.full(4, z1)])]))
    for k in range(4):
        k2 = (k + 1) % 4
        run = float(np.hypot(*(c[k2] - c[k])))
        b.face([first + k, first + k2, first + 4 + k2, first + 4 + k], mat, [(0, z0 / 3), (run / 3, z0 / 3), (run / 3, z1 / 3), (0, z1 / 3)])
    b.face([first + 4, first + 5, first + 6, first + 7], mat, [(0, 0), (1, 0), (1, 1), (0, 1)])
    b.face([first + 3, first + 2, first + 1, first], mat, [(0, 0), (1, 0), (1, 1), (0, 1)])


def _check() -> None:
    """A straight deck 4 cells wide and 30 long becomes stations along its length, 4 m wide,
    with the cross direction to the left of the axis (so swept faces wind outward)."""
    mask = np.zeros((30, 4), bool)
    mask[:, :] = True
    st = stations({"mask": mask.tolist(), "top": np.full((30, 4), 10.0).tolist(), "cell": 1.0, "x0": 0.0, "y0": 0.0})
    assert st is not None and abs(st["width"] - 4.0) < 1e-6, st and st["width"]
    assert abs(abs(st["axis"][1]) - 1) < 1e-6 and st["axis"][0] * st["cross"][1] - st["axis"][1] * st["cross"][0] > 0
    assert np.allclose(st["top"], 10.0) and len(st["t"]) >= 14


if __name__ == "__main__":
    _check()
    print("above_ground_bridges checks pass")
