"""7th Street's underpass beneath the freight tracks near West Oakland, as part of the near ground tiles.

The two carriageways go down between upright concrete walls, a wall between them, and run through two boxes under the tracks'
bank. The tiles' cells are 10 m wide, so the road stopped at the bank there and the cars drove into it. Here the bank stands
at the lidar's level, the cut is upright at its walls, and the asphalt runs through the boxes under the bank's ground.

Run after freight_cut.py and before street_markings.py, which asks paint_up() how far the lines in the boxes lie under the bank:
  tools/lidar/.venv/bin/python pipeline/underpass_ground.py [--check]
Changes data/red_line/ground/near_s18000 and near_s18500, their _mouth.npz and _streets.npz, mouths.json, and lowers the coarse
sheet far_west_oakland.npz beneath the road.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import shapely
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]
import red_line_ground as rg  # noqa: E402
from freight_cut import apply  # noqa: E402
from port_mouth_ground import drape, lidar_level, tile_triangles  # noqa: E402
from street_surfaces import KERB_UP_M, LIFT_M  # noqa: E402
from wall_ground import EMPTY, faced  # noqa: E402

TILES = ("near_s18000", "near_s18500")
FAR = "far_west_oakland"
# [LIDAR] data/open_air/west_oakland, across the cut every 8 m from west to east: x, y of the south wall, of the middle of the
# wall between the carriageways and of the north wall; the south road's height, the north road's, and the middle wall's top.
ROWS = np.array([
    (11034.4, 7956.2, 11037.4, 7966.7, 11040.2, 7976.6, 2.77, 2.81, 3.6),
    (11038.9, 7953.0, 11042.4, 7965.3, 11045.3, 7975.4, 2.67, 2.70, 3.7),
    (11046.3, 7949.8, 11050.1, 7963.2, 11053.0, 7973.4, 2.42, 2.43, 3.7),
    (11054.3, 7948.8, 11057.9, 7961.2, 11060.7, 7971.3, 2.08, 2.11, 3.6),
    (11062.1, 7946.7, 11065.6, 7959.1, 11068.4, 7969.0, 1.68, 1.81, 3.6),
    (11069.7, 7944.4, 11073.3, 7956.9, 11076.0, 7966.5, 1.21, 1.46, 3.7),
    (11077.6, 7942.7, 11081.0, 7954.7, 11083.5, 7963.6, 0.70, 1.16, 4.0),
    (11085.5, 7941.2, 11088.7, 7952.6, 11091.1, 7961.2, 0.28, 0.85, 3.8),
    (11093.2, 7939.1, 11096.4, 7950.4, 11098.8, 7959.1, -0.13, 0.53, 3.8),
    (11100.9, 7937.2, 11104.1, 7948.3, 11106.6, 7957.0, -0.49, 0.21, 3.8),
    (11108.7, 7935.1, 11111.8, 7946.2, 11114.3, 7954.9, -0.80, -0.11, 3.8),
    (11116.4, 7933.1, 11119.5, 7944.2, 11122.0, 7952.9, -1.03, -0.38, 3.8),
    # the two boxes lie between these rows
    (11185.7, 7914.1, 11188.6, 7924.7, 11191.7, 7935.8, -1.00, 0.13, 4.8),
    (11193.3, 7911.7, 11196.3, 7922.5, 11199.4, 7933.9, -0.77, 0.50, 4.3),
    (11200.9, 7909.0, 11204.0, 7920.4, 11207.2, 7932.2, -0.46, 0.90, 4.2),
    (11208.5, 7906.7, 11211.7, 7918.2, 11215.0, 7930.4, -0.10, 1.22, 3.9),
    (11216.2, 7904.3, 11219.4, 7915.9, 11222.9, 7928.6, 0.28, 1.46, 3.5),
    (11223.9, 7902.1, 11227.1, 7913.8, 11230.7, 7926.9, 0.59, 1.69, 3.3),
    (11231.7, 7899.9, 11234.8, 7911.7, 11238.4, 7925.3, 0.84, 1.88, 3.3),
    (11239.7, 7897.7, 11242.5, 7909.7, 11245.8, 7923.7, 1.08, 2.02, 3.3),
    (11247.9, 7895.8, 11250.3, 7907.8, 11253.2, 7922.0, 1.28, 2.09, 3.3),
    (11256.0, 7894.0, 11258.2, 7906.2, 11260.6, 7920.5, 1.44, 2.15, 3.3),
    (11264.2, 7892.5, 11266.0, 7904.8, 11268.2, 7919.3, 1.55, 2.16, 3.3),
    (11272.3, 7891.2, 11274.0, 7903.8, 11275.9, 7918.4, 1.59, 2.15, 3.3),
    (11280.6, 7890.2, 11282.0, 7903.0, 11283.5, 7917.6, 1.55, 2.08, 3.3),
    (11289.0, 7889.6, 11290.0, 7902.2, 11291.0, 7917.4, 1.51, 1.95, 3.3),
    (11297.0, 7889.3, 11298.0, 7901.6, 11298.8, 7917.4, 1.45, 1.78, 3.3),
    # from here on no wall stands between the carriageways
    (11299.4, 7889.2, 11300.3, 7901.6, 11301.0, 7917.3, 1.42, 1.72, 1.72),
    (11312.0, 7889.0, 11312.4, 7902.8, 11312.8, 7916.8, 1.24, 1.39, 1.39),
    (11328.0, 7888.6, 11328.2, 7902.6, 11328.4, 7916.3, 0.81, 0.83, 0.83),
    (11344.0, 7888.3, 11344.0, 7902.2, 11344.0, 7916.0, 0.23, 0.23, 0.23),
    # the road goes on down beneath the railroad's bridge and I-880; under_track_streets.py has the ground there
    (11352.0, 7888.1, 11352.0, 7902.0, 11352.0, 7916.0, -0.03, -0.09, -0.09),
    (11360.0, 7887.6, 11360.0, 7901.6, 11360.0, 7916.0, -0.36, -0.40, -0.40),
    (11368.0, 7885.7, 11368.0, 7900.8, 11368.0, 7916.0, -0.68, -0.69, -0.69),
    (11376.0, 7883.9, 11376.0, 7900.0, 11376.0, 7916.0, -0.99, -0.94, -0.94),
    (11384.0, 7882.9, 11384.0, 7899.4, 11384.0, 7915.8, -1.26, -1.21, -1.21),
    (11392.0, 7882.7, 11392.0, 7898.5, 11392.0, 7914.4, -1.55, -1.48, -1.48),
    (11402.0, 7881.7, 11402.0, 7898.1, 11402.0, 7914.4, -1.83, -1.73, -1.73),
])
BAY_X = (11351.0, 11383.0)  # [LIDAR] between these the north wall is open: Bay Street comes down to the road
BAY_AXIS_X, BAY_HALF_M, BAY_BLEND_M = 11368.5, 11.0, 8.0  # Bay Street with its sidewalks keeps the ground it lies on
END_RISE_M = 0.3
LOWEST_M = -2.6       # [LIDAR] 7th Street's lowest place beneath I-880: the ground beside the cut's east end goes no lower
WEST = 12  # so many rows lie west of the boxes
PORTALS = ((-31.5, 30.5), (-26.7, 29.0))  # [LIDAR] the south and north box's ends, metres east of the boxes' middle
MIDDLE, EAST = np.array([11153.85, 7933.65]), np.array([0.96558, -0.26010])
MIDDLE_HALF_M = 1.0   # [LIDAR] the wall between the carriageways is 2 m thick
CEILING_M = 4.7       # ASSUMED: the boxes' height over the road; the bank lies 5.3 to 6 m over it [LIDAR] ...
ROOF_M = 0.45         # ... and at least this far over the ceiling
SURE_M = 14.0         # nearer than this to the boxes' middle the lidar's bare ground is the bank; farther out it leans into the cut
PARAPET_M, PARAPET_THICK_M = 0.9, 0.3  # [LIDAR] the walls stand 1 m over the ground beside them; the thickness ASSUMED
WALK_M = 2.2          # [LIDAR] the walk along the north wall is 0.15 m over the road
STEP_M = 2.0
FULL_M, BLEND_M = 10.0, 10.0  # the lidar's level reaches this far from the walls, then goes over into the old ground this far
END_M = 14.0          # at the cut's two ends its floor goes over into the old ground over this far
UNDER_M = 0.25        # the ground lies this far under the asphalt's own level, so its coarser triangles stay below it
FAR_UNDER_M = 1.5     # and the coarse sheet this far
WING_UP_M = 0.03      # the wing walls at Bay Street end this far over the bank, so no gap shows between its coarser triangles
FOOT_M = 0.3          # a wall goes this far under the road


class Road:
    """The cut and the boxes from west to east, a row every STEP_M: s, m, n (x, y of the south, middle and north wall), zs, zn, top."""

    def __init__(self) -> None:
        ends = sorted({e for box in PORTALS for e in box})
        west, east = ROWS[:WEST], ROWS[WEST:]
        between = []
        for a in ends:  # straight on through the boxes: the walls' lines at each portal
            t = (a - (west[-1, 2:4] - MIDDLE) @ EAST) / ((east[0, 2:4] - west[-1, 2:4]) @ EAST)
            row = west[-1] + t * (east[0] - west[-1])
            between.append(row)
        rows = np.vstack([west, between, east])
        run = np.r_[0, np.cumsum(np.hypot(*np.diff(rows[:, 2:4], axis=0).T))]
        at = np.unique(np.r_[np.arange(0, run[-1], STEP_M), run].round(3))
        at = at[np.r_[True, np.diff(at) > 0.05]]
        rows = np.column_stack([np.interp(at, run, rows[:, k]) for k in range(9)])
        self.along, self.s, self.m, self.n = at, rows[:, :2], rows[:, 2:4], rows[:, 4:6]
        self.z, self.top = rows[:, 6:8].copy(), rows[:, 8]
        self.a = (self.m - MIDDLE) @ EAST
        off = self.n - self.s
        off /= np.hypot(*off.T)[:, None]
        self.across = off
        self.ms, self.mn = self.m - MIDDLE_HALF_M * off, self.m + MIDDLE_HALF_M * off
        self.tree = cKDTree(self.m)
        self.walled = self.top - self.z.max(1) >= 0.3  # where a wall stands between the carriageways
        self.bay = (self.n[:, 0] > BAY_X[0]) & (self.n[:, 0] < BAY_X[1])

    def places(self, xy: np.ndarray) -> np.ndarray:
        """How far along the road each place lies."""
        k = np.clip(self.tree.query(xy)[1], 1, len(self.m) - 2)
        d = self.m[k + 1] - self.m[k - 1]
        t = np.clip(((xy - self.m[k - 1]) * d).sum(1) / (d ** 2).sum(1), 0, 1)
        return self.along[k - 1] + t * (self.along[k + 1] - self.along[k - 1])

    def eased(self, z: np.ndarray, xy: np.ndarray, was: np.ndarray) -> np.ndarray:
        """Heights in the cut that go over into the ground as it was at the cut's two ends."""
        at = self.places(xy)
        share = np.clip(1 - np.minimum(at, self.along[-1] - at) / END_M, 0, 1)
        was = np.where(at > self.along[-1] / 2, np.minimum(was, z + END_RISE_M), was)  # the old bank at the east end does not reach onto the road
        return np.where(share > 0, z * (1 - share) + np.nan_to_num(was) * share, z)

    def box(self, side: int) -> np.ndarray:
        """Which rows lie in the south (0) or north (1) box, its ends included."""
        return (self.a > PORTALS[side][0] - 0.01) & (self.a < PORTALS[side][1] + 0.01)

    def lane(self, side: int, inside: bool | None = None) -> shapely.Geometry:
        """One carriageway from wall to wall, seen from above: all of it, its box (True) or its open cut (False)."""
        a, b = ((self.s, self.ms), (self.mn, self.n))[side]
        whole = lambda k: shapely.Polygon(np.vstack([a[k], b[k][::-1]])).buffer(0)  # noqa: E731
        k = self.box(side)
        if inside is None:
            return whole(np.ones(len(k), bool))
        first, last = np.flatnonzero(k)[[0, -1]]
        return whole(k) if inside else shapely.union_all([whole(np.arange(first + 1)), whole(np.arange(last, len(k)))])

    def whole(self) -> shapely.Polygon:
        return shapely.Polygon(np.vstack([self.s, self.n[::-1]])).buffer(0)

    def open(self) -> shapely.Geometry:
        """The cut open to the sky: both carriageways and the wall between them."""
        first, last = (np.flatnonzero(self.box(0) | self.box(1))[k] for k in (0, -1))
        middle = shapely.union_all([shapely.Polygon(np.vstack([self.ms[k] - 0.01 * self.across[k], (self.mn[k] + 0.01 * self.across[k])[::-1]]))
                                    for k in (np.arange(first + 1), np.arange(last, len(self.a)))])
        return shapely.union_all([self.lane(0, False), self.lane(1, False), middle]).buffer(0.001).buffer(-0.001)

    def floor(self, xy: np.ndarray, side: np.ndarray | int) -> np.ndarray:
        """The road's height at each place on the south (0) or north (1) side."""
        at = self.places(xy)
        return np.where(np.asarray(side) == 0, np.interp(at, self.along, self.z[:, 0]), np.interp(at, self.along, self.z[:, 1]))


def across_of(way: np.ndarray) -> np.ndarray:
    return np.array([-way[1], way[0]])


def quad(p: np.ndarray, q: np.ndarray, low: tuple, high: tuple, toward: np.ndarray) -> np.ndarray:
    """An upright piece of wall from p to q that faces toward a place."""
    if (q[0] - p[0]) * (toward[1] - p[1]) - (q[1] - p[1]) * (toward[0] - p[0]) > 0:
        p, q, low, high = q, p, low[::-1], high[::-1]
    return np.array([[*p, low[0]], [*q, low[1]], [*q, high[1]], [*p, high[0]]])


def flat(a: np.ndarray, b: np.ndarray, c: np.ndarray, d: np.ndarray, up: bool) -> np.ndarray:
    """A level or sloping piece with corners a, b, c, d (x, y, z), its face up or down."""
    f = np.array([a, b, c, d], float)
    n = np.cross(f[1] - f[0], f[2] - f[0])[2]
    return f if (n > 0) == up else f[::-1]


def concrete(road: Road, level: callable) -> np.ndarray:
    """The walls, the parapets, the wall between the roads, the boxes' sides, ceilings and portals: quads (n, 4, 3)."""
    out = []
    ground = {k: level(p) for k, p in (("s", road.s - 0.6 * road.across), ("n", road.n + 0.6 * road.across))}
    boxes = [road.box(0), road.box(1)]
    for side, edge, key, sign in ((0, road.s, "s", -1), (1, road.n, "n", 1)):
        top, foot, inner = ground[key] + PARAPET_M, road.z[:, side] - FOOT_M, (road.ms, road.mn)[side]
        back = edge + sign * PARAPET_THICK_M * road.across
        for i in range(len(edge) - 1):
            j, mid = i + 1, inner[i]
            if boxes[side][i] and boxes[side][j]:
                continue
            if side == 1 and (road.bay[i] or road.bay[j]):  # Bay Street's opening: a wing wall as high as the bank, which falls to the road
                bank = level(edge[[i, j]] + 0.02 * road.across[[i, j]])
                if (bank > road.z[[i, j], side] + LIFT_M).any():
                    out.append(quad(edge[i], edge[j], (foot[i], foot[j]), tuple(np.maximum(bank + WING_UP_M, foot[[i, j]] + 0.01)), mid))
                continue
            tall = top - road.z[:, side] > 0.9 + PARAPET_M * 0.3
            if not (tall[i] or tall[j]):
                continue
            for k, on in ((i, -1), (j, 1)):  # the wall's own end, at Bay Street and at the east end
                if side == 1 and road.bay[min(max(k + on, 0), len(edge) - 1)] or k == len(edge) - 1:
                    out.append(quad(edge[k], back[k], (foot[k],) * 2, (top[k],) * 2, edge[k] + on * EAST))
            out.append(quad(edge[i], edge[j], (foot[i], foot[j]), (top[i], top[j]), mid))
            out.append(quad(back[i], back[j], (top[i] - PARAPET_M - 0.4, top[j] - PARAPET_M - 0.4), (top[i], top[j]), 2 * back[i] - mid))
            out.append(flat([*edge[i], top[i]], [*edge[j], top[j]], [*back[j], top[j]], [*back[i], top[i]], True))
    either = boxes[0] & boxes[1]
    for i in range(len(road.m) - 1):  # the wall between the roads, up to the bank within the boxes
        j = i + 1
        top = road.top[[i, j]]
        foot = road.z[[i, j]].min(1) - FOOT_M
        if not road.walled[[i, j]].all():
            continue
        if either[i] and either[j]:
            continue
        out.append(quad(road.ms[i], road.ms[j], tuple(foot), tuple(top), road.s[i]))
        out.append(quad(road.mn[i], road.mn[j], tuple(foot), tuple(top), road.n[i]))
        out.append(flat([*road.ms[i], top[0]], [*road.ms[j], top[1]], [*road.mn[j], top[1]], [*road.mn[i], top[0]], True))
    for k in np.flatnonzero(road.walled)[[0, -1]]:  # its two ends
        out.append(quad(road.ms[k], road.mn[k], (road.z[k].min() - FOOT_M,) * 2, (road.top[k],) * 2, road.m[k] + (road.m[k] - road.m[k - 1 if k else 1])))
    for side in (0, 1):
        a, b = ((road.s, road.ms), (road.mn, road.n))[side]
        k = np.flatnonzero(boxes[side])
        z = road.z[:, side]
        over = np.min([level(a + t * (b - a)) for t in np.linspace(0, 1, 7)], axis=0)[k].min() - ROOF_M  # level, under the bank's lowest place
        ceiling = np.minimum(z + CEILING_M, over)
        for i, j in zip(k, k[1:]):
            out.append(quad(a[i], a[j], (z[i] - FOOT_M, z[j] - FOOT_M), (ceiling[i], ceiling[j]), b[i]))
            out.append(quad(b[i], b[j], (z[i] - FOOT_M, z[j] - FOOT_M), (ceiling[i], ceiling[j]), a[i]))
            out.append(flat([*a[i], ceiling[i]], [*a[j], ceiling[j]], [*b[j], ceiling[j]], [*b[i], ceiling[i]], False))
        for i, out_way in ((k[0], -EAST), (k[-1], EAST)):  # over each opening, with the parapet along the bank's edge
            wide = (road.s, road.n)[side][i], road.m[i]
            crest = max(level(np.array([wide[0], road.m[i], a[i], b[i]]) - 1.0 * out_way)) + PARAPET_M
            out.append(quad(a[i], b[i], (ceiling[i],) * 2, (crest,) * 2, a[i] + 5 * out_way))
            deep = [p - PARAPET_THICK_M * out_way for p in (a[i], b[i])]
            out.append(quad(deep[0], deep[1], (crest - PARAPET_M - 0.4,) * 2, (crest,) * 2, a[i] - 5 * out_way))
            out.append(flat([*a[i], crest], [*b[i], crest], [*deep[1], crest], [*deep[0], crest], True))
        # and between the two portals' lines the wall in the middle stands up to the bank
    for e in (0, 1):
        i, j = sorted(np.flatnonzero(boxes[s])[(0, -1)[e]] for s in (0, 1))
        lone = road.ms if boxes[0][(i + j) // 2] else road.mn  # the box that reaches farther out: its ground is held along the middle
        other = road.n if lone is road.ms else road.s
        for p, q in zip(range(i, j), range(i + 1, j + 1)):
            high = level(np.array([road.m[p], road.m[q]]) - 1.0 * (-EAST if e == 0 else EAST)) + PARAPET_M
            edge = road.mn if lone is road.ms else road.ms
            out.append(quad(edge[p], edge[q], (road.top[p] - 0.4, road.top[q] - 0.4), tuple(high), other[p]))
        for p in (i, j):  # its own end
            way = -EAST if e == 0 else EAST
            crest = max(level(road.m[[p]] - way)) + PARAPET_M
            out.append(quad(road.ms[p], road.mn[p], (road.z[p].min() - FOOT_M,) * 2, (crest,) * 2, road.m[p] + 5 * way))
    end = road.s[-1] + np.linspace(0, 1, 17)[:, None] * (road.n[-1] - road.s[-1])  # the old bank's cut face across the east end
    bank, floor = level(end), road.z[-1].max()
    for i in range(len(end) - 1):
        if bank[i:i + 2].max() > floor + END_RISE_M:
            out.append(quad(end[i], end[i + 1], (floor - FOOT_M,) * 2, tuple(np.maximum(bank[i:i + 2], floor) + 0.15), end[i] - EAST))
    return np.array(out)


def surfaces(road: Road, old: callable) -> dict[str, np.ndarray]:
    """The asphalt of both roads, and the walk along the north wall with its kerb. old: the ground as it was, for the two ends."""
    kerb = road.n - np.where(road.bay, 0, WALK_M)[:, None] * road.across
    free = np.flatnonzero(road.walled)[-1]  # east of here one sheet of asphalt covers both carriageways

    def at(line: np.ndarray, side: int, up: float) -> np.ndarray:
        return np.column_stack([line, road.eased(road.z[:, side], line, old(line)) + up])

    lines = {"road": ((road.s, road.ms, 0, LIFT_M), (road.mn, kerb, 1, LIFT_M)), "walk": ((kerb, road.n, 1, LIFT_M + KERB_UP_M),)}
    out = {}
    for kind, strips in lines.items():
        tris = []
        for a, b, side, up in strips:
            across = [at(a + t * (b - a), side, up) for t in np.linspace(0, 1, 5 if kind == "road" else 2)]  # so its ends can lie on uneven ground
            for p, q in zip(across, across[1:]):
                for i in range(len(p) - 1):
                    f = flat(p[i], p[i + 1], q[i + 1], q[i], True)
                    tris += [f[[0, 1, 2]], f[[0, 2, 3]]]
        if kind == "road":
            a, b = at(road.ms, 0, LIFT_M), at(road.mn, 1, LIFT_M)
            for i in range(free, len(a) - 1):
                f = flat(a[i], a[i + 1], b[i + 1], b[i], True)
                tris += [f[[0, 1, 2]], f[[0, 2, 3]]]
        tris = np.array(tris)
        out[kind] = tris[shapely.area(shapely.polygons(tris[:, :, :2])) > 1e-6]
    z, tris = at(kerb, 1, LIFT_M)[:, 2], []
    for i in range(len(z) - 1):
        j = i + 1
        if road.bay[i] and road.bay[j]:
            continue
        f = quad(kerb[i], kerb[j], (z[i] - 0.02, z[j] - 0.02), (z[i] + KERB_UP_M, z[j] + KERB_UP_M), road.mn[i])
        tris += [f[[0, 1, 2]], f[[0, 2, 3]]]
    out["kerb"] = np.array(tris)
    return out


def clipped(tris: np.ndarray, area: shapely.Geometry) -> np.ndarray:
    """Surface triangles without what lies over an area; upright ones go with their middle."""
    if not len(tris):
        return tris
    flat_ones = shapely.polygons(tris[:, :, :2])
    size, hit = shapely.area(flat_ones), shapely.intersects(flat_ones, area)
    upright = size < 1e-6
    gone = upright & shapely.intersects_xy(area, *tris[:, :, :2].mean(1).T)
    out = [tris[~gone & (upright | ~hit)]]
    from wall_ground import plane, polygons, triangles
    for tri, poly in zip(tris[hit & ~upright], flat_ones[hit & ~upright]):
        for piece in polygons(poly.difference(area), 1e-4):
            xy = triangles(piece).reshape(-1, 2)
            made = np.column_stack([xy, plane(tri, xy)]).reshape(-1, 3, 3)
            turned = np.cross(made[:, 1] - made[:, 0], made[:, 2] - made[:, 0])[:, 2] < 0
            made[turned] = made[turned][:, ::-1]
            out.append(made)
    return np.concatenate(out)


def indexed(tris: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    v, at = np.unique(np.asarray(tris, float).reshape(-1, 3).round(4), axis=0, return_inverse=True)
    return v.astype(np.float32), at.reshape(-1, 3).astype(np.int32)


def floor_points() -> np.ndarray:
    """(n, 3) places on the road every STEP_M; far_world_ground.py lets the far ground down under them."""
    road = Road()
    rows = [np.column_stack([a + t * (b - a), road.z[:, side]]) for side, (a, b) in enumerate(((road.s, road.m), (road.m, road.n)))
            for t in np.linspace(0, 1, 7)]
    return np.concatenate(rows)


def paint_up(verts: np.ndarray, name: str) -> np.ndarray | None:
    """How far street lines lie over the ground they are cast on (blender/build_red_ground.py street_paint): in the boxes the road lies
    under the bank's ground. None for a tile without the underpass."""
    path = rg.OUT / f"{name}_mouth.npz"
    if name not in TILES or not path.exists() or "underpass" not in np.load(path).files:
        return None
    with np.load(rg.OUT / f"{name}.npz") as g, np.load(path) as m, np.load(rg.OUT / f"{name}_streets.npz") as s:
        ground = tile_triangles(dict(g), dict(m))[0]
        asphalt = s["road_v"][s["road_t"]].astype(float)
    here = shapely.intersects_xy(Road().whole(), *np.asarray(verts, float).T)
    up = np.zeros(len(verts))
    if here.any():
        up[here] = np.nan_to_num(drape(asphalt, verts[here]) - LIFT_M - drape(ground, verts[here]))
    return up.astype(np.float32)


def main() -> None:
    if "--check" in sys.argv:
        check()
        print("underpass_ground checks pass")
        return
    road = Road()
    files = {}
    for name in TILES:
        tile = dict(np.load(rg.OUT / f"{name}.npz"))
        path = rg.OUT / f"{name}_mouth.npz"
        mouth = {**EMPTY, **(dict(np.load(path)) if path.exists() else {})}
        streets = dict(np.load(rg.OUT / f"{name}_streets.npz"))
        assert "underpass" not in streets, "this has run already: first pipeline/ground_chain.sh from its start"
        files[name] = (tile, EMPTY if "underpass" in mouth else mouth, streets)  # run again alone: no other step cuts these two tiles
    before = {n: tile_triangles(t, m)[0] for n, (t, m, _) in files.items()}
    old = lambda xy: np.nanmax([drape(v, np.asarray(xy, float).reshape(-1, 2)) for v in before.values()], axis=0)  # noqa: E731
    rails = json.loads((ROOT / "data/open_air/west_oakland/rail.json").read_text())["tracks"]
    freight = [np.array([p[:3] for p in t["points"]], float) for t in rails if not t["bridge"]]
    whole, cut = road.whole(), road.open()
    band = whole.buffer(FULL_M + BLEND_M)
    side = 40 * across_of(EAST)
    sure = shapely.Polygon(MIDDLE + [side - SURE_M * EAST, side + SURE_M * EAST, SURE_M * EAST - side, -SURE_M * EAST - side])
    lidar = lidar_level(band.buffer(5).bounds, whole.difference(sure), freight)
    level = lambda xy: np.maximum(lidar(xy), LOWEST_M)  # noqa: E731

    def bank(xy: np.ndarray, z: np.ndarray) -> np.ndarray:
        """The lidar's ground beside the cut and over the boxes, going over into z away from it and at the cut's two ends."""
        off = shapely.distance(whole, shapely.points(xy))
        ends = np.minimum(np.hypot(*(xy - road.m[0]).T), np.hypot(*(xy - road.m[-1]).T))
        share = np.clip((FULL_M + BLEND_M - off) / BLEND_M, 0, 1) * np.clip((ends - 16) / 12, 0, 1)
        share = share * np.where(xy[:, 1] > road.n[road.bay][:, 1].min() - 1, np.clip((abs(xy[:, 0] - BAY_AXIS_X) - BAY_HALF_M) / BAY_BLEND_M, 0, 1), 1)
        return z + (level(xy) - z) * share

    shapely.prepare(whole)
    crest = lambda xy: bank(np.asarray(xy, float), old(xy))  # noqa: E731
    quads = concrete(road, crest)
    middles, every = quads.mean(1), surfaces(road, old)
    for name, (tile, mouth, streets) in files.items():
        up = lambda at, middle=None, z=None: bank(np.asarray(at, float), z) - z  # noqa: E731
        raised, _ = apply(tile, mouth, band, up)
        ground = raised["ground_v"][raised["ground_t"]].astype(float)

        def low(at: np.ndarray, middle: np.ndarray | None = None, z: np.ndarray | None = None) -> np.ndarray:
            at = np.asarray(at, float)
            return road.eased(np.minimum(road.floor(at, 0), road.floor(at, 1)) + LIFT_M - UNDER_M, at, old(at)) - z

        dug, _ = apply(tile, raised, cut, low)
        mine = np.isfinite(drape(before[name], middles[:, :2]))
        run = np.column_stack([np.zeros(mine.sum()), np.hypot(*(quads[mine][:, 1, :2] - quads[mine][:, 0, :2]).T)]) + road.tree.query(middles[mine][:, :2])[1][:, None] * STEP_M
        made = {**dug, **faced(mouth, quads[mine], run)}
        made["underpass"] = np.array(1)
        files[name] = (tile, {k: v for k, v in made.items() if k != "freight_cut" or "freight_cut" in mouth}, streets)
        new = {k: t[np.isfinite(drape(before[name], t.mean(1)[:, :2]))] for k, t in every.items()}
        # the streets as drawn give way over the cut, and beside it, where they lay on what is now the bank's edge
        beside = whole.buffer(6.0, cap_style="flat", join_style="mitre").difference(shapely.union_all([shapely.Point(road.m[k]).buffer(r) for k, r in ((0, 18), (-1, 14))]
                                                                                                            + [shapely.LineString(road.n[road.bay]).buffer(8)]))
        away = shapely.union_all([whole, beside])
        for kind in ("road", "walk", "kerb", "bed"):
            tris = streets[f"{kind}_v"][streets[f"{kind}_t"]].astype(float) if f"{kind}_v" in streets else np.zeros((0, 3, 3))
            rest = clipped(tris, away)
            if len(rest):  # what stays goes along with the ground under it
                v = rest.reshape(-1, 3)
                near = shapely.distance(whole, shapely.points(v[:, :2])) < FULL_M + BLEND_M
                rise = np.zeros(len(v))
                rise[near] = np.nan_to_num(crest(v[near, :2]) - old(v[near, :2]))
                v[:, 2] += rise
                rest = v.reshape(-1, 3, 3)
            both = np.concatenate([rest, new[kind]]) if kind in new else rest
            streets[f"{kind}_v"], streets[f"{kind}_t"] = indexed(both) if len(both) else (np.zeros((0, 3), np.float32), np.zeros((0, 3), np.int32))
            print(f"  {name} {kind}: {len(tris)} triangles before, {len(both)} now")
        streets["underpass"] = np.array(1)
        print(f"  {name}: {len(made['ground_t'])} pieces of ground, {int(mine.sum())} of concrete")
    index = rg.OUT / "mouths.json"
    index.write_text(json.dumps(sorted({*json.loads(index.read_text()), *files})) + "\n")
    for name, (_, mouth, streets) in files.items():
        np.savez_compressed(rg.OUT / f"{name}_mouth.npz", **mouth)
        np.savez_compressed(rg.OUT / f"{name}_streets.npz", **streets)
    far = dict(np.load(rg.OUT / f"{FAR}.npz"))
    v, reach = far["verts"].astype(float), whole.buffer(5)
    cells = shapely.intersects(shapely.polygons(v[far["faces"]][:, :, :2]), reach)
    under = np.unique(far["faces"][cells])
    z = np.minimum(v[under, 2], road.z.min() - FAR_UNDER_M)
    print(f"  {FAR}: {len(under)} corners lowered by up to {np.max(v[under, 2] - z, initial=0):.1f} m")
    far["verts"][under, 2] = z
    np.savez_compressed(rg.OUT / f"{FAR}.npz", **far)


def check() -> None:
    road = Road()
    assert (np.diff(road.a) > 0).all() and road.box(0).any() and road.box(1).any()
    assert road.lane(0, True).area > 500 and road.lane(1, True).area > 500 and road.lane(0).intersection(road.lane(1)).area < 1e-6
    assert not road.open().contains(shapely.Point(MIDDLE)) and road.whole().contains(shapely.Point(MIDDLE)), "the bank lies over the boxes"
    wide = np.hypot(*(road.n - road.s).T)
    assert (wide > 19).all() and (wide < 34).all(), "two roads wide everywhere"
    assert road.walled[road.a < 140].all() and not road.walled[-20:].any() and 10 < road.bay.sum() < 30
    level = lambda xy: np.full(len(xy), 4.8)  # noqa: E731
    q = concrete(road, level)
    normal = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
    assert np.isfinite(q).all() and (np.linalg.norm(normal, axis=1) > 1e-6).all()
    for side in (0, 1):  # nothing of concrete stands on a road
        inner = road.lane(side).buffer(-0.05)
        low = q[(q[:, :, 2].min(1) < 4.0)]
        upright = [shapely.LineString(f[:2, :2]) if np.hypot(*(f[1] - f[0])[:2]) > 1e-3 else shapely.LineString(f[1:3, :2]) for f in low if abs(np.cross(f[1] - f[0], f[2] - f[0])[2]) < 1e-3 and f[:, 2].min() < 1.5]
        assert not shapely.intersects(np.array(upright), inner).any(), "a wall stands across the road"
    s = surfaces(road, lambda xy: np.full(len(xy), 2.0))
    assert np.isclose(s["road"][0, 0, 2], 2.0 + LIFT_M), "its end lies on the old ground"
    assert (np.cross(s["road"][:, 1] - s["road"][:, 0], s["road"][:, 2] - s["road"][:, 0])[:, 2] > 0).all()
    tri = np.array([[[0, 0, 0], [4, 0, 0], [0, 4, 4]]], float)
    left = clipped(tri, shapely.box(-1, -1, 1, 9))
    assert abs(shapely.area(shapely.polygons(left[:, :, :2])).sum() - 4.5) < 1e-3 and np.allclose(left[:, :, 2], left[:, :, 1])


if __name__ == "__main__":
    main()
