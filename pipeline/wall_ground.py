"""Raises the near ground behind the retaining walls to where the lidar has it.

The ground beside open track is a grid of 10 m cells that slopes down to the ballast. It knows nothing of the walls that hold
the land up (open_air_walls.py), so behind them it lay 2 to 13 m too low: trees hung in the air there, and the streets and
their cars went down into a ditch. Here the cells behind a wall are cut along its back and laid on the lidar's ground, which
goes over into the old ground at the ends and 45 m back. The streets keep their distance to the ground and come up with it.
Past a wall's end, as beside a bridge, and over a wall's top the land may still stand upright. There it gets a concrete face,
as a tunnel mouth has.

Run after mouth_ground.py and street_surfaces.py; each of them makes its own file anew, and then this has to run again.
  tools/lidar/.venv/bin/python pipeline/wall_ground.py [--check]
then bed_hold.py (it holds the bed up beside I-280 at Daly City), verge_growth.py, road_traffic.py,
blender/build_red_ground.py and blender/build_open_air.py.
Reads   data/open_air/<stretch>/walls.json and lidar_s*.npz, data/red_line/ground/near_s*.npz
Changes data/red_line/ground/near_s*_mouth.npz, near_s*_streets.npz and mouths.json for the tiles with such a wall.
Writes  data/red_line/ground/held.npz: how much the ground was raised, for height() below
"""
from __future__ import annotations

import functools
import json
import sys

import numpy as np
import shapely
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree
from shapely.geometry.polygon import orient

import open_air_data as oa
import red_line_ground as rg
from port_mouth_ground import drape, finer, tile_triangles
from shoreline import polygons, triangles

STRETCHES = ("red_south", "red_north")  # each raised on its own; no tile has walls of both
HELD = rg.OUT / "held.npz"
GRID_M = 5.0         # between the points of the raised ground; two to a cell of the tile's own
BACK_M = 0.2         # the cut lies under the wall's cap (WALL_T in blender/build_open_air_walls.py)
REACH_M = 45.0       # the old slope has met the lidar this far behind the highest wall
PAST_M, FADE_M = 16.0, 8.0  # the land runs on this far past a wall's ends, and the raise fades out over this far at its other edges
LEVEL_M = GRID_M * 1.5  # nothing is raised this near such an edge: a square of the grid across it would stand upright there
SMOOTH = 3.0         # of the lidar's half-metre cells
BED_M, PAST_BED_M = 2.4, 2.8  # no land reaches this near the middle of a track, beside a wall and past its ends
PART_M, EDGE_M = 200.0, 8.0  # the lidar is read in squares this wide, and this far past them for the smoothing
SHOULDER_M = 6.0     # a wall this near a freeway's edge stands at its shoulder: no land shows between them
WALL_NEAR_M = 0.6    # a wall this near the land's edge closes it
MOUTH_M = 3.0        # this near a mouth the lidar's bare ground already dips to the track in front of it
PAST_IN = 5          # beside its left side the walls' land still reaches this many metres past each of its ends
ROOF_IN_M = 0.4      # a box's roof starts this far inside its mouth, behind the mouth's own face (mouth_ground.BEHIND_M)
LEAST_M = 0.05       # less than this is left alone
STRIP_M = 0.25       # a mouth's face that has to rise is cut into strips this wide, so its top follows the land's bends
SIDE_M, TOUCH_M = 0.02, 0.1  # the ground is looked at this far either side of a face; a top this near it was laid on it
# The box at s -3984 to -3953: the lidar has its roof level with the street that crosses it, 11.0 to 11.6 m over the rail from
# 17 m left of our track to the land behind the walls on the right. The mouths' hill dips to 6.5 m there, so the land stopped in a cliff
# in the air beside it. (from s, to s, metres left, metres right); no other box on the line is drawn more than 3 m under the lidar.
ROOFS = ((-3984.0, -3953.0, 17.0, 14.0),)
TRAIN_M, TRAIN_U = 1.7, (0.3, 3.8)  # half a train's width, and from where to where over the rail nothing of ours may stand in its way
SLAB_OVER_M, UNDER_FLOOR_M = 0.12, 0.05  # land over a slab stays this far above its underside, and low ground this far under the floor below it
RECESS_ROOM_M, RECESS_MID_M = 2.5, 2.0  # low ground this near the recess; what lies this far over the floor is land, not low ground
FRONT_FLAT_M, FRONT_M, FRONT_CLIMB = 4.0, 8.0, 0.3  # before the wall no bank may stand over the outer track: flat this far out, then climbing
# [CAB CAM] Behind the walls of these stretches the land comes down to the wall's top and rises behind it as a bank.
# Cab Cam red-south_s+046251 and s+046498 show a planted bank over the right wall outside the Colma box's south mouth, and no
# concrete over the wall. The lidar had the land up to 3.5 m over the wall's top within a metre of its back, and upright() closed
# that with concrete whose top followed the land: peaks of 5.2 m over a 2.5 m wall at s -3997, a ragged top at s -4775.
BANKS = ((-4100.0, -3984.0), (-4800.0, -4740.0))  # our s, from and to
BANK_LIP_M, BANK_SLOPE = 0.2, 0.7  # at the wall's back the land lies this far over its top, and rises this much a metre behind it
EMPTY = {"ground_v": np.zeros((0, 3), np.float32), "ground_t": np.zeros((0, 3), np.int32), "face_v": np.zeros((0, 3), np.float32),
         "face_t": np.zeros((0, 3), np.int32), "face_uv": np.zeros((0, 2), np.float32), "gone": np.zeros(0, np.int32)}


def behind(wall: dict) -> tuple[shapely.Geometry, shapely.Geometry, shapely.Geometry]:
    """(the land behind a wall, the line of its back), both run on straight by PAST_M at the wall's ends, and the back of the wall alone."""
    p = np.array(wall["points"], float)[:, :2]
    side = -1 if wall["side"] == "right" else 1
    alone = shapely.LineString(p).offset_curve(side * BACK_M)
    a, b = p[0] - p[min(3, len(p) - 1)], p[-1] - p[max(-4, -len(p))]
    p = np.vstack([p[0] + a / np.hypot(*a) * PAST_M, p, p[-1] + b / np.hypot(*b) * PAST_M])
    face = shapely.LineString(p)
    return shapely.make_valid(face.buffer(side * REACH_M, single_sided=True)).difference(face.buffer(BACK_M)), face.offset_curve(side * BACK_M), alone


def roofs(line: rg.Line) -> tuple[list[shapely.Geometry], list[shapely.Geometry], list[shapely.Geometry]]:
    """(land, its ends at the two mouths and its left side, what lies left of it) of every box in ROOFS: its edges stand upright, as
    behind a wall, and no wall's land runs on past its left side, where a street lies low.
    Its height is not read within MOUTH_M of a mouth."""
    lands, edges, past = [], [], []
    tunnels = np.array([(g["s0"], g["s1"]) for g in line.data["segments"] if g["kind"] == "tunnel"])
    for s0, s1, left, right in ROOFS:
        s0, s1 = tunnels[np.abs(tunnels - [s0, s1]).sum(1).argmin()]  # the mouths themselves: 0.3 m off, the roof's end stood across the tracks
        s = np.linspace(s0 + ROOF_IN_M, s1 - ROOF_IN_M, int(s1 - s0) + 1)
        at = np.column_stack([np.interp(s, line.s, line.xy[:, k]) for k in (0, 1)])
        t = np.column_stack([np.interp(s, line.s, line.t[:, k]) for k in (0, 1)])
        n = np.column_stack([-t[:, 1], t[:, 0]]) / np.hypot(*t.T)[:, None]
        ring = np.vstack([at - right * n, (at + left * n)[::-1]])
        lands.append(shapely.Polygon(ring))
        low = slice(PAST_IN, -PAST_IN)
        past.append(shapely.Polygon(np.vstack([(at + left * n)[low], (at + (left + REACH_M) * n)[low][::-1]])))
        edges.append(shapely.LineString(np.vstack([ring[0], ring[-1:len(s) - 1:-1], ring[len(s) - 1]])))
    return lands, edges, past


def in_the_way(line: rg.Line, shapes: np.ndarray) -> np.ndarray:
    """Which of these triangles or four-sided faces (n, 3 or 4, 3) stand where a train runs, on either track."""
    hit = np.zeros(len(shapes), bool)
    if not len(shapes):
        return hit
    n = shapes.shape[1]
    for k in range(n + 1):  # the middle, and a place near each corner
        share = np.full(n, 1 / n) if k == n else np.full(n, 0.2 / (n - 1)) + (0.8 - 0.2 / (n - 1)) * (np.arange(n) == k)
        p = np.einsum("ijk,j->ik", shapes, share)
        s, left, _, _, rail = line.measure(p[:, :2])
        near = np.minimum(np.abs(left), np.abs(left - np.interp(s, line.s, line.off))) < TRAIN_M
        hit |= near & (p[:, 2] - rail > TRAIN_U[0]) & (p[:, 2] - rail < TRAIN_U[1])
    return hit


def lidar(stretch: str, box: tuple, land: shapely.Geometry) -> tuple[np.ndarray, np.ndarray]:
    """(height, where it is known) of the bare ground on a half-metre grid over a box, smoothed over the land behind the walls
    alone, or the floor in front would draw it down."""
    high, wide = (round((box[k + 2] - box[k]) / 0.5) for k in (1, 0))
    z = np.full((high, wide), np.nan)
    for path in sorted(oa.stretch_dir(oa.STRETCHES[stretch]).glob("lidar_s*.npz")):
        with np.load(path) as grid:
            x0, y0, x1, y1 = grid["near_box"]
            if x0 >= box[2] or x1 <= box[0] or y0 >= box[3] or y1 <= box[1]:
                continue
            dtm = grid["dtm"]
        i, j = round((y0 - box[1]) / 0.5), round((x0 - box[0]) / 0.5)
        a, b, c, d = max(i, 0), min(i + dtm.shape[0], high), max(j, 0), min(j + dtm.shape[1], wide)
        part = dtm[a - i:b - i, c - j:d - j]
        z[a:b, c:d] = np.where(np.isnan(z[a:b, c:d]), part, z[a:b, c:d])
    y, x = np.mgrid[0:high, 0:wide] * 0.5 + 0.25
    known = ~np.isnan(z) & shapely.contains_xy(land, x + box[0], y + box[1])
    share = gaussian_filter(known.astype(float), SMOOTH)
    return gaussian_filter(np.where(known, z, 0), SMOOTH) / np.maximum(share, 1e-9), share > 0.02


def levels(stretch: str, xy: np.ndarray, land: shapely.Geometry) -> np.ndarray:
    """The lidar's height at each place, NaN where it has none, read a square of PART_M at a time: the whole line at once is 1.5 GB."""
    out = np.full(len(xy), np.nan)
    _, part = np.unique(np.floor(xy / PART_M).astype(int), axis=0, return_inverse=True)
    for k in range(part.max() + 1):
        here = np.flatnonzero(part.ravel() == k)
        box = tuple(np.r_[np.floor(xy[here].min(0)) - EDGE_M, np.ceil(xy[here].max(0)) + EDGE_M])
        z, known = lidar(stretch, box, land)
        i, j = (((xy[here, n] - box[n]) / 0.5).astype(int) for n in (1, 0))
        out[here] = np.where(known[i, j], z[i, j], np.nan)
    return out


def corners(land: shapely.Geometry) -> np.ndarray:
    """The squares of the raised ground's grid that reach into the land, by their south-west corners."""
    x0, y0, x1, y1 = np.array(land.bounds) / GRID_M
    ij = np.array(np.meshgrid(np.arange(np.floor(x0), np.ceil(x1)), np.arange(np.floor(y0), np.ceil(y1)))).reshape(2, -1).T
    return ij[shapely.intersects(land, shapely.box(*(ij * GRID_M).T, *((ij + 1) * GRID_M).T))].astype(int)


def raised(stretch: str, land: shapely.Geometry, back: shapely.Geometry, tris: np.ndarray, roof: shapely.Geometry, ends: shapely.Geometry) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(corner, metres up, height then) over the land: the lidar's height less the drawn ground's, fading out at every edge but the wall's.
    A box's roof (roofs()) does not fade where other land ends beside it."""
    at = np.unique((corners(land)[:, None] + [[0, 0], [1, 0], [0, 1], [1, 1]]).reshape(-1, 2), axis=0)
    xy = at * GRID_M
    was = drape(tris, xy + 1e-4)
    level = levels(stretch, xy, land.difference(ends.buffer(MOUTH_M).intersection(roof)))
    on_roof = shapely.distance(roof, shapely.points(xy)) < GRID_M * 1.5
    if (blank := on_roof & np.isnan(level)).any():  # beside a mouth the roof runs on as high as the lidar last had it
        known = np.flatnonzero(on_roof & ~np.isnan(level))
        level[blank] = level[known[cKDTree(xy[known]).query(xy[blank])[1]]]
    up = level - was
    edge = shapely.distance(land.boundary.difference(back.buffer(1.0)), shapely.points(xy))
    inside = shapely.distance(land, shapely.points(xy)) < GRID_M * 1.5  # the corners in front of the wall count for the squares it cuts
    fade = np.where(on_roof, 1.0, np.clip((edge - LEVEL_M) / FADE_M, 0, 1))
    up = np.where(inside, np.maximum(np.nan_to_num(up), 0) * fade, 0)
    up = np.where(up > 0, np.maximum(under_roads(stretch, at, was + up) - was, 0), 0)
    up[up < LEAST_M] = 0
    return at, up, was + up


def under_roads(stretch: str, at: np.ndarray, z: np.ndarray) -> np.ndarray:
    """The heights kept under the roads and railroad tracks that lie on this land or cross it, as the tiles' own cells are."""
    low = at.min(0)
    grid = np.full((at.max(0) - low + 1)[::-1], np.nan)
    column, row = (at - low).T
    grid[row, column] = z
    return rg.lowered(grid, low * GRID_M, (GRID_M, GRID_M), np.concatenate([decks(stretch), rg.freight_points()]))[row, column]


def carriageways(stretch: str) -> list[dict]:
    path = oa.stretch_dir(oa.STRETCHES[stretch]) / "freeway.json"
    return [c for c in json.loads(path.read_text())["carriageways"] if len(c["points"]) > 1]


def decks(stretch: str) -> np.ndarray:
    """(n, 3) across every drawn carriageway, ROAD_OVER_M over its road as rg.road_points(). Unlike road_points() this keeps
    the bridges and their approaches, at their road height, so under a deck the raised land may come up to its road (without that,
    the land behind the MacArthur cut's west wall stood 0.5 m into Northgate Avenue's soffit; deck_end_slopes.py lays it
    there for now)."""
    out = []
    for c in carriageways(stretch):
        p = np.array([q[:3] for q in c["points"]], float)
        t = np.gradient(p[:, :2], axis=0)
        left = np.column_stack([-t[:, 1], t[:, 0]]) / np.maximum(np.hypot(*t.T), 1e-9)[:, None]
        for d in np.linspace(-c["width"] / 2, c["width"] / 2, int(c["width"] // rg.ROAD_STEP_M) + 2):
            out.append(np.column_stack([p[:, :2] + d * left, p[:, 2] + rg.ROAD_OVER_M]))
    return np.concatenate(out)


def halves(at: np.ndarray) -> np.ndarray:
    """The two triangles (n, 3, 2) of each square, split from its south-west corner as the tile's cells are."""
    return np.concatenate([at[:, None] + [[0, 0], [1, 0], [1, 1]], at[:, None] + [[0, 0], [1, 1], [0, 1]]])


def welded(tris: np.ndarray, land: shapely.Geometry, up) -> np.ndarray:
    """Ground triangles cut along the land's edge and the grid, those on the land raised by up(places, middle, heights)."""
    out = []
    cut = halves(corners(land)) * GRID_M
    squares = shapely.polygons(cut)
    tree = shapely.STRtree(squares)
    for tri in tris:
        whole = shapely.Polygon(tri[:, :2])
        pieces = [(p, False) for p in polygons(whole.difference(land), 1e-4)]
        pieces += [(p, True) for k in tree.query(whole, predicate="intersects") for p in polygons(whole.intersection(squares[k]).intersection(land), 1e-4)]
        for piece, on in pieces:
            xy = triangles(piece).reshape(-1, 2)
            z = plane(tri, xy)
            z = z + (up(xy, shapely.get_coordinates(piece.centroid)[0], z) if on else 0)
            out.append(np.column_stack([xy, z]).reshape(-1, 3, 3))
    return np.concatenate(out)


def plane(tri: np.ndarray, xy: np.ndarray) -> np.ndarray:
    a, n = tri[0], np.cross(tri[1] - tri[0], tri[2] - tri[0])
    return a[2] - ((xy - a[:2]) @ n[:2]) / n[2]


class Raised:
    """How far the ground was raised at any place: the numbers of held.npz."""

    def __init__(self, at: np.ndarray, up: np.ndarray, land: shapely.Geometry, outside: float = 0.0) -> None:
        self.low = at.min(0) - 2
        self.up = np.full(at.max(0) - self.low + 4, outside)
        self.up[tuple((at - self.low).T)] = up
        self.land = land
        shapely.prepare(land)

    def flat(self, xy: np.ndarray, middle: np.ndarray | None = None) -> np.ndarray:
        """Straight between the grid's points, also in front of the wall; middle: a place in the one triangle all of them share."""
        f = np.asarray(xy, float).reshape(-1, 2) / GRID_M - self.low
        k = np.floor(f if middle is None else np.broadcast_to(middle / GRID_M - self.low, f.shape)).astype(int)
        k = np.clip(k, 0, np.array(self.up.shape) - 2)
        (u, v), (i, j) = (f - k).T, k.T
        lower = u > v if middle is None else np.full(len(f), np.subtract(*(middle / GRID_M - self.low - k[0])) > 0)
        near = np.where(lower, self.up[i + 1, j], self.up[i, j + 1])
        return self.up[i, j] * (1 - np.maximum(u, v)) + near * np.abs(u - v) + self.up[i + 1, j + 1] * np.minimum(u, v)

    def height(self, xy: np.ndarray) -> np.ndarray:
        """Metres the ground was raised at each place, 0 off the land behind the walls."""
        xy = np.asarray(xy, float).reshape(-1, 2)
        return np.where(shapely.intersects_xy(self.land, *xy.T), self.flat(xy), 0.0)


@functools.lru_cache(maxsize=1)
def held() -> tuple[Raised, ...]:
    """What was raised in each stretch."""
    if not HELD.exists():
        return ()
    with np.load(HELD) as f:
        return tuple(Raised(f[f"{n}_at"], f[f"{n}_up"], shapely.from_wkb(f[f"{n}_land"].tobytes())) for n in STRETCHES if f"{n}_at" in f)


def height(xy: np.ndarray) -> np.ndarray:
    """What to add to a near tile's own ground (near_s*.npz) at each place, for what stands on it."""
    return sum((r.height(xy) for r in held()), np.zeros(len(np.asarray(xy).reshape(-1, 2))))


def no_higher(lift: Raised, top: Raised, tris: np.ndarray):
    """lift.flat(), but nowhere above the raised ground's own level: where the old ground is steep between two points of the
    grid, as beside a tunnel's mouth, its foot and its top were both raised by what the foot needed."""
    def up(xy: np.ndarray, middle: np.ndarray | None = None, z: np.ndarray | None = None) -> np.ndarray:
        z = drape(tris, xy + 1e-4) if z is None else z
        level = top.flat(xy, middle)
        return np.clip(np.where(np.isfinite(level - z), level - z, np.inf), 0, lift.flat(xy, middle))
    return up


def clear_recesses(recesses: list[dict], tris: np.ndarray) -> np.ndarray:
    """Ground triangles with none in the recess under a street's slab (RECESSES in open_air_walls.py): the land over the slab no
    longer dips through its underside, and the low ground beside it lies under the recess's floor. On the tracks' side
    of it nothing stands over that floor."""
    for w in recesses:
        p = np.array(w["points"], float)
        slab = shapely.make_valid(shapely.Polygon(np.vstack([p[:, :2], p[::-1, 2:4]]))).buffer(SLAB_OVER_M)
        near, out = cKDTree(p[:, :2]), []
        edge, right = shapely.LineString(p[:, :2]), -1 if w.get("side", "left") == "left" else 1
        flat, front = (shapely.make_valid(shapely.buffer(edge, right * m, single_sided=True)).difference(slab) for m in (FRONT_FLAT_M, FRONT_M))
        for tri in tris:
            whole = shapely.Polygon(tri[:, :2])
            beside, rest = whole.difference(front), slab.buffer(RECESS_ROOM_M)
            for zone, on in ((whole.intersection(slab), True), (beside.intersection(rest).difference(slab), False), (beside.difference(rest).difference(slab), None),
                             (whole.intersection(flat), "front"), (whole.intersection(front).difference(flat), "front")):
                for piece in polygons(zone, 1e-4):
                    xy = triangles(piece).reshape(-1, 2)
                    z = plane(tri, xy)
                    foot, soffit = p[near.query(xy)[1], 4:6].T
                    if on == "front":
                        z = np.minimum(z, foot - UNDER_FLOOR_M + FRONT_CLIMB * np.maximum(shapely.distance(edge, shapely.points(xy)) - FRONT_FLAT_M, 0))
                    elif on is not None and (z - foot).mean() < RECESS_MID_M:
                        z = np.minimum(z, foot - UNDER_FLOOR_M)
                    elif on:
                        z = np.maximum(z, soffit + SLAB_OVER_M)
                    out.append(np.column_stack([xy, z]).reshape(-1, 3, 3))
        tris = np.concatenate(out)
    return tris


def recesses_cleared(stretch: str, names: list[str]) -> None:
    """clear_recesses() on the tiles' files, after their land was raised."""
    recesses = json.loads((oa.stretch_dir(oa.STRETCHES[stretch]) / "walls.json").read_text()).get("recesses", [])
    room = shapely.union_all([shapely.LineString(np.array(w["points"])[:, k:k + 2]).buffer(FRONT_M) for w in recesses for k in (0, 2)])
    for name in names if recesses else ():
        path = rg.OUT / f"{name}_mouth.npz"
        if not path.exists():
            continue
        tile, mouth = dict(np.load(rg.OUT / f"{name}.npz")), dict(np.load(path))
        tris, cell = tile_triangles(tile, mouth)
        hit = shapely.intersects(room, shapely.polygons(tris[:, :, :2]))
        hit |= np.isin(cell, cell[hit]) & (cell >= 0)  # whole cells only
        if not hit.any():
            continue
        stay = mouth["ground_v"][mouth["ground_t"][~hit[cell < 0]]].reshape(-1, 3)
        verts, index = np.unique(np.vstack([stay, clear_recesses(recesses, tris[hit]).reshape(-1, 3)]).round(4), axis=0, return_inverse=True)
        np.savez_compressed(path, **{**mouth, "ground_v": verts.astype(np.float32), "ground_t": index.reshape(-1, 3).astype(np.int32),
                                     "gone": np.union1d(mouth["gone"], cell[hit & (cell >= 0)]).astype(np.int32)})
        print(f"  {name}: the ground kept out of a recess under a slab, {int(hit.sum())} triangles looked at")


def in_banks(line: rg.Line, xy: np.ndarray) -> np.ndarray:
    """Which places lie beside our track within BANKS."""
    s = line.measure(np.asarray(xy, float).reshape(-1, 2))[0]
    return np.any([(s >= a) & (s <= b) for a, b in BANKS], axis=0)


def bank_top(xy: np.ndarray, walls: shapely.Geometry, crest: np.ndarray, here) -> np.ndarray:
    """The highest the land may stand at each place: no limit but where here(places), and there the nearest wall's top with
    BANK_LIP_M, and BANK_SLOPE for every metre behind the walls' backs. crest: (x, y, top) along the walls."""
    xy = np.asarray(xy, float).reshape(-1, 2)
    out, k = np.full(len(xy), np.inf), here(xy)
    if k.any():
        top = crest[cKDTree(crest[:, :2]).query(xy[k])[1], 2]
        out[k] = top + BANK_LIP_M + BANK_SLOPE * shapely.distance(walls, shapely.points(xy[k]))
    return out


def banked(capped, tris: np.ndarray, top_at):
    """capped(), but nowhere above top_at(places); where the old ground is not known it is left to capped()."""
    def up(xy: np.ndarray, middle: np.ndarray | None = None, z: np.ndarray | None = None) -> np.ndarray:
        z = drape(tris, xy + 1e-4) if z is None else z
        got, room = capped(xy, middle, z), top_at(xy) - z
        return np.where(np.isfinite(room), np.minimum(got, np.maximum(room, 0)), got)
    return up


def check() -> None:
    """A wall along x = 0 with land 4 m up behind it: cut upright at the wall, level behind it, nothing in front."""
    at = np.array([(i, j) for i in range(-8, 2) for j in range(-8, 9)])
    land = shapely.box(-30, -30, 0, 30)
    up = Raised(at, np.where(at[:, 0] > -5, 4.0, 0.0), land)
    flat = np.array([[[-10, 0, 1], [10, 0, 1], [10, 10, 1]], [[-10, 0, 1], [10, 10, 1], [-10, 10, 1]]], float)
    got = welded(flat, land, lambda xy, middle, z: up.flat(xy, middle))
    area = shapely.area(shapely.polygons(got[:, :, :2]))
    assert np.isclose(area.sum(), 200) and set(np.round(got[:, :, 2].ravel(), 6)) == {1.0, 5.0}
    assert (got[got[:, :, 0].mean(1) > 0][:, :, 2] == 1).all() and np.allclose(up.height([[-5, 3], [5, 3]]), [4, 0])
    quads, _ = upright(up, up.flat, shapely.LineString([(0, -50), (0, 4)]), np.array([[0, y, 4.0 if y < 0 else 9.0] for y in range(-50, 5)]), np.concatenate([flat, flat - [0, 10, 0]]))  # the wall ends at y = 4, and is too low before y = 0
    front = quads[np.isclose(quads[:, :, 0], 0).all(1) & (quads[:, :, 1] < 9).all(1) & (quads[:, :, 1] > -9).all(1)]
    over, front = front[(front[:, :, 1] < -1).all(1)], front[(front[:, :, 1] > 1).all(1)]
    assert len(over) and np.allclose(over[:, :2, 2], 4 - LEAST_M) and np.allclose(over[:, 2:, 2], 5), "over the wall's top only"
    out = np.cross(front[:, 1] - front[:, 0], front[:, 3] - front[:, 0])
    assert len(front) and front[:, :, 1].min() >= 4 and np.allclose(front[:, 2, 2], 5) and (out[:, 0] > 0).all()
    # Within BANKS: the same land behind a wall whose top is 2 m. It comes down to the top at the wall's back and rises
    # BANK_SLOPE a metre behind it to its own 5 m, and the concrete over the wall's top is no taller than BANK_LIP_M.
    wall = shapely.LineString([(0, -50), (0, 50)])
    low = np.array([[0, y, 2.0] for y in range(-50, 51)])
    top_at = functools.partial(bank_top, walls=wall, crest=low, here=lambda xy: np.ones(len(xy), bool))
    bank = banked(lambda xy, middle=None, z=None: up.flat(xy, middle), flat, top_at)
    got = welded(flat, land, bank)
    behind_x = got[:, :, 0].ravel() < 0
    z_got, x_got = got[:, :, 2].ravel()[behind_x], got[:, :, 0].ravel()[behind_x]
    assert np.allclose(z_got, np.minimum(5.0, 2.0 + BANK_LIP_M + BANK_SLOPE * -x_got)), "a bank from the wall's top"
    assert np.isclose(z_got.max(), 5.0) and np.isclose(1.0 + bank(np.array([[-1e-3, 3.0]]))[0], 2.0 + BANK_LIP_M, atol=0.01)
    quads, _ = upright(up, bank, wall, low, flat)
    assert len(quads) and np.ptp(quads[:, :, 2], axis=1).max() <= BANK_LIP_M + LEAST_M + 1e-6, "only a lip of concrete over the wall"
    assert np.isinf(bank_top([[0.0, 0.0]], wall, low, lambda xy: np.zeros(len(xy), bool))).all(), "no limit outside BANKS"
    capped = no_higher(up, Raised(at, np.full(len(at), 5.0), land), flat + [0, 0, 3])  # ground that is 3 m higher here than at the grid's points
    assert np.allclose(capped(np.array([[-5.0, 3.0]])), 1.0), "the raised ground stops at its level"
    # A mouth's face along y = 0 from x = 0 to 2, its top on the ground behind it (y > 0) at 4 m; that ground goes up 3 m on
    # the right half only. A second, lower panel (a walkway's end) touches no ground and stays.
    ground = lambda dz: np.array([[[0, 0, 4], [2, 0, 4 + dz], [2, 9, 4 + dz]], [[0, 0, 4], [2, 9, 4 + dz], [0, 9, 4]]], float)  # noqa: E731
    face = {"face_v": np.array([[0, 0, 0], [2, 0, 0], [2, 0, 4], [0, 0, 4], [0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1]], np.float32),
            "face_uv": np.array([[0, 0], [2, 0], [2, 4], [0, 4], [0, 0], [1, 0], [1, 1], [0, 1]], np.float32)}
    up = faces_up(face, ground(0), ground(3))
    tops = up["face_v"].reshape(-1, 4, 3)
    raised = tops[np.isclose(tops[:, 0, 2], 0) & (tops[:, 3, 2] > 1.5)]
    assert len(raised) == 2 / STRIP_M and np.allclose(raised[:, 3, 2], 4 + 1.5 * raised[:, 3, 0]), "the top follows the ground up"
    assert np.allclose(up["face_uv"].reshape(-1, 4, 2)[:, 3, 1], tops[:, 3, 2]) and len(up["face_t"]) == 2 * len(tops)
    assert sum(np.allclose(q[:, 2], [0, 0, 1, 1]) for q in tops) == 1, "the low panel that touches no ground stays"
    slab = [{"points": [[x, 0.0, x, 4.0, 0.0, 5.0] for x in (0.0, 10.0)]}]  # floor at 0 m, underside at 5 m, from y = 0 to 4
    over, low = np.array([[[0, -9, 3], [10, -9, 3], [5, 9, 6]]], float), np.array([[[0, -9, 1], [10, -9, 1], [5, 9, 1]]], float)
    got = clear_recesses(slab, np.concatenate([over, low]))
    y, height = got[:, :, 1].mean(1), got[:, :, 2]
    in_slab, near, land = (y > 0) & (y < 4), (y > -FRONT_FLAT_M) & (y < 4 + RECESS_ROOM_M), height.mean(1) > RECESS_MID_M
    before = (y > -FRONT_M) & (y < -FRONT_FLAT_M)
    assert np.isclose(shapely.area(shapely.polygons(got[:, :, :2])).sum(), 180), "nothing lost, nothing doubled"
    assert (in_slab & land).any() and height[in_slab & land].min() > 5, "the land over the slab stays over its underside"
    assert (near & ~land).any() and np.allclose(height[near & ~land], -UNDER_FLOOR_M), "low ground is under the floor"
    assert (y[land] > 0).any() and not (land & (near | before) & (y < 0)).any(), "no bank before the wall"
    assert height[before].max() <= FRONT_CLIMB * (FRONT_M - FRONT_FLAT_M) and np.allclose(height[~near & ~before & ~land], 1), "and stays as it is further off"


def main() -> None:
    if "--check" in sys.argv:
        check()
        print("wall_ground checks pass")
        return
    line, done = rg.Line(), {}
    names = json.loads((rg.OUT / "tiles.json").read_text())["tiles"]
    names = [t["name"] for t in names if t["name"].startswith("near")]
    # Before anything is written: ground or streets that were raised already would be raised twice (it stopped half way once).
    raised_already = [n for n in names for kind in ("mouth", "streets") if (p := rg.OUT / f"{n}_{kind}.npz").exists() and "held" in np.load(p).files]
    assert not raised_already, f"raised already in {' '.join(sorted(set(raised_already)))}: first mouth_ground.py and street_surfaces.py again"
    for stretch in STRETCHES:
        done |= raise_stretch(stretch, line, names)
        recesses_cleared(stretch, names)
    np.savez_compressed(HELD, **done)


def raise_stretch(stretch: str, line: rg.Line, names: list[str]) -> dict[str, np.ndarray]:
    """Raises the land behind one stretch's walls in its tiles' files; what it raised, for held.npz."""
    print(stretch)
    walls = json.loads((oa.stretch_dir(oa.STRETCHES[stretch]) / "walls.json").read_text())["walls"]
    lands, backs, alone = zip(*(behind(w) for w in walls))
    land = shapely.union_all(lands).difference(shapely.union_all([
        beds_of(line, BED_M), beds_of(line, PAST_BED_M).difference(shapely.union_all(alone).buffer(1.0)), shoulders(stretch, shapely.union_all(backs))]))
    over, ends, past = roofs(line) if stretch == "red_south" else ([], [], [])
    land, backs = shapely.union_all([land.difference(shapely.union_all(past)), *over]), (*backs, *ends, *(p.boundary for p in past))
    tiles = {}
    for name in names:
        with np.load(rg.OUT / f"{name}.npz") as g:
            if land.intersects(shapely.box(*g["box"][:4])):
                tiles[name] = dict(g)
    mouths = {n: {**EMPTY, **(dict(np.load(p)) if (p := rg.OUT / f"{n}_mouth.npz").exists() else {})} for n in tiles}
    parts = {n: tile_triangles(tiles[n], mouths[n]) for n in tiles}
    ground = np.concatenate([t for t, _ in parts.values()])
    at, up, top = raised(stretch, land, shapely.union_all(backs), ground, shapely.union_all(over), shapely.union_all(ends))
    crest = np.array([(p[0], p[1], p[3]) for w in walls for p in w["points"]])
    wall_backs = shapely.union_all(alone)
    top_at = functools.partial(bank_top, walls=wall_backs, crest=crest, here=functools.partial(in_banks, line))
    room = top_at(at * GRID_M) - (top - up)
    kept = np.where(np.isfinite(room), np.clip(room, 0, up), up)  # held.npz keeps this, for what stands on the land
    up, top = kept, top - (up - kept)
    lift, raised_in = Raised(at, up, land), []
    capped = banked(no_higher(lift, Raised(at, top, land, np.nan), ground), ground, top_at)
    quads, along = upright(lift, capped, wall_backs, crest, ground)
    blocked = quads[in_the_way(line, quads)]
    assert not len(blocked), f"{len(blocked)} faces stand across a track, near {blocked[0].mean(0).round(1)}: nothing is written"
    high = at[up > 0]
    there = shapely.union_all(shapely.box(*((high - 1) * GRID_M).T, *((high + 1) * GRID_M).T)).intersection(land)  # where anything is raised
    for name, (tris, cell) in parts.items():
        hit = shapely.intersects(there, shapely.polygons(tris[:, :, :2]))
        hit |= np.isin(cell, cell[hit]) & (cell >= 0)  # whole cells only
        if not hit.any():
            continue
        made = welded(tris[hit], land, capped)
        stay = mouths[name]["ground_v"][mouths[name]["ground_t"][~hit[cell < 0]]].reshape(-1, 3)
        verts, index = np.unique(np.vstack([stay, made.reshape(-1, 3)]).round(4), axis=0, return_inverse=True)
        out = {**mouths[name], "ground_v": verts.astype(np.float32), "ground_t": index.reshape(-1, 3).astype(np.int32),
               "gone": np.union1d(mouths[name]["gone"], cell[hit & (cell >= 0)]).astype(np.int32), "held": np.array(1)}
        out |= faces_up(out, tris, tile_triangles(tiles[name], out)[0])
        x0, y0, x1, y1 = tiles[name]["box"][:4]
        mine = (quads[:, 0, :2] >= [x0, y0]).all(1) & (quads[:, 0, :2] < [x1, y1]).all(1)
        out |= faced(out, quads[mine], along[mine])
        np.savez_compressed(rg.OUT / f"{name}_mouth.npz", **out)
        raised_in.append(name)
        print(f"  {name}: {int(hit.sum())} triangles give way to {len(made)}, {streets_up(name, lift, capped, there)} street points raised, by up to {lift.height(made.reshape(-1, 3)[:, :2]).max():.1f} m")
    print(f"  {len(quads)} m of concrete face where the land stands upright past a wall's end, up to {np.ptp(quads[:, :, 2], axis=1).max():.1f} m tall")
    index = rg.OUT / "mouths.json"
    index.write_text(json.dumps(sorted({*json.loads(index.read_text()), *raised_in})) + "\n")
    return {f"{stretch}_at": at, f"{stretch}_up": up.astype(np.float32), f"{stretch}_land": np.frombuffer(shapely.to_wkb(land), np.uint8)}


def upright(lift: Raised, capped, walls: shapely.Geometry, crest: np.ndarray, tris: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(corners (n, 4, 3), metres along (n, 2)) of the faces, a metre wide each, that close the land's edge where no wall does.
    crest: (x, y, top) along the walls; where the land stands higher than that, only the part over the wall gets a face."""
    quads, along, tree = [np.zeros((0, 4, 3))], [np.zeros((0, 2))], cKDTree(crest[:, :2])
    for part in shapely.get_parts(lift.land):
        part = orient(part)  # the land lies left of every ring
        for ring in (part.exterior, *part.interiors):
            p = shapely.get_coordinates(shapely.segmentize(ring, 1.0))
            up, run = capped(p), np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
            hidden = shapely.distance(walls, shapely.points(p)) <= WALL_NEAR_M
            own = drape(tris, p + 1e-4)
            top = np.where(hidden, np.maximum(own, crest[tree.query(p)[1], 2]), own)
            rise = own + up - top
            shown = (up > LEAST_M) & (rise > LEAST_M)
            k = np.flatnonzero((shown[1:] | shown[:-1]) & np.isfinite(rise[1:] + rise[:-1]))
            if len(k):
                low, high = np.column_stack([p, top]), np.column_stack([p, np.maximum(top, own + up)])
                quads.append(np.stack([low[k] - [0, 0, LEAST_M], low[k + 1] - [0, 0, LEAST_M], high[k + 1], high[k]], axis=1))
                along.append(np.column_stack([run[k], run[k + 1]]))
    return np.concatenate(quads), np.concatenate(along)


def faces_up(mouth: dict, before: np.ndarray, after: np.ndarray) -> dict:
    """A tile's mouth faces (pipeline/mouth_ground.py) with their tops moved up as far as the ground they were laid on was
    raised: else the land over a mouth stands over the face's old top and the sky shows between them (s -3984).
    before, after: the tile's ground triangles before and after the raise. A face that has to rise is cut into strips."""
    quads = mouth["face_v"].reshape(-1, 4, 3).astype(float)
    uvs = mouth["face_uv"].reshape(-1, 4, 2).astype(float)
    q_out, uv_out = [], []
    for q, uv in zip(quads, uvs):
        n = np.cross(q[1] - q[0], q[3] - q[0])[:2]
        if np.hypot(*n) < 1e-9:
            q_out.append(q[None]), uv_out.append(uv[None])
            continue
        t = np.linspace(0, 1, max(1, int(np.ceil(np.hypot(*(q[1, :2] - q[0, :2])) / STRIP_M))) + 1)[:, None]
        low, high = q[0] + (q[1] - q[0]) * t, q[3] + (q[2] - q[3]) * t
        rise = np.zeros(len(t))
        for at in (high[:, :2] + n / np.hypot(*n) * SIDE_M, high[:, :2] - n / np.hypot(*n) * SIDE_M):
            old, new = drape(before, at), drape(after, at)
            rise = np.fmax(rise, np.where(np.abs(old - high[:, 2]) < TOUCH_M, new - old, np.nan))
        if not (rise > LEAST_M).any():
            q_out.append(q[None]), uv_out.append(uv[None])
            continue
        lift = np.maximum(rise, 0)
        u_low, u_high = uv[0] + (uv[1] - uv[0]) * t, uv[3] + (uv[2] - uv[3]) * t + np.column_stack([0 * lift, lift])
        high[:, 2] += lift
        q_out.append(np.stack([low[:-1], low[1:], high[1:], high[:-1]], axis=1))
        uv_out.append(np.stack([u_low[:-1], u_low[1:], u_high[1:], u_high[:-1]], axis=1))
    quads, uvs = np.concatenate([np.zeros((0, 4, 3)), *q_out]), np.concatenate([np.zeros((0, 4, 2)), *uv_out])
    return {"face_v": quads.reshape(-1, 3).astype(np.float32), "face_uv": uvs.reshape(-1, 2).astype(np.float32),
            "face_t": (4 * np.arange(len(quads))[:, None, None] + [[0, 1, 2], [0, 2, 3]]).reshape(-1, 3).astype(np.int32)}


def faced(mouth: dict, quads: np.ndarray, along: np.ndarray) -> dict:
    """A tile's concrete faces with these added to them."""
    first = len(mouth["face_v"]) + 4 * np.arange(len(quads))[:, None, None]
    uv = np.stack([along[:, [0, 1, 1, 0]], quads[:, :, 2] - quads[:, :, 2].min(initial=0)], axis=2)
    return {"face_v": np.concatenate([mouth["face_v"], quads.reshape(-1, 3)]).astype(np.float32),
            "face_t": np.concatenate([mouth["face_t"], (first + [[0, 1, 2], [0, 2, 3]]).reshape(-1, 3)]).astype(np.int32),
            "face_uv": np.concatenate([mouth["face_uv"], uv.reshape(-1, 2)]).astype(np.float32)}


def beds_of(line: rg.Line, room: float) -> shapely.Geometry:
    """The room of both our tracks in the open, this far to each side, which no land may reach into."""
    left = np.column_stack([-line.t[:, 1], line.t[:, 0]])
    kind = line.measure(line.xy)[3]
    beds = []
    for off in (np.zeros(len(line.s)), line.off):
        p = line.xy + off[:, None] * left
        open_air = kind != "tunnel"
        pieces = np.stack([p[:-1], p[1:]], axis=1)[open_air[:-1] & open_air[1:]]
        beds.append(shapely.union_all(shapely.buffer(shapely.linestrings(pieces), room)))
    return shapely.union_all(beds)


def shoulders(stretch: str, walls: shapely.Geometry) -> shapely.Geometry:
    """The narrow gaps between a freeway on the ground and a wall. Raised, they would be a strip of earth above the road."""
    roads = []
    for c in carriageways(stretch):
        if c["highway"].startswith("motorway") and not c["bridge"]:  # the file has streets too
            roads.append(shapely.LineString([p[:2] for p in c["points"]]).buffer(c["width"] / 2, cap_style="flat"))
    roads = shapely.union_all(roads)
    closed = shapely.union(roads, walls).buffer(SHOULDER_M / 2).buffer(-SHOULDER_M / 2)
    return closed.difference(roads).intersection(walls.buffer(SHOULDER_M))  # not the gaps between two carriageways


def streets_up(name: str, lift: Raised, capped, there: shapely.Geometry) -> int:
    """Raises a tile's asphalt, sidewalks and kerbs with the ground under them; the number of points raised."""
    path, moved = rg.OUT / f"{name}_streets.npz", 0
    streets = dict(np.load(path))
    for kind in (k for k in ("road", "walk", "kerb", "bed") if f"{k}_v" in streets):  # bed: a planted median
        v, t = finer(streets[f"{kind}_v"].astype(float), streets[f"{kind}_t"], there)
        up = np.where(shapely.intersects_xy(lift.land, *v[:, :2].T), capped(v[:, :2]), 0.0)
        streets[f"{kind}_v"], streets[f"{kind}_t"] = np.column_stack([v[:, :2], v[:, 2] + up]).astype(np.float32), t.astype(np.int32)
        moved += int((up > LEAST_M).sum())
    np.savez_compressed(path, **streets, held=np.array(1))
    return moved


if __name__ == "__main__":
    main()
