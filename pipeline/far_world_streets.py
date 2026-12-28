"""The streets of the far world as meshes, one file for each stretch of track.

  to DETAIL_M   areas: the asphalt of all roads joined, sidewalks beside it, yellow middle lines and white lane dashes,
                cut along the ground's triangles (pipeline/on_ground.py) and along the edge of the near tiles
  farther off   plain strips, two triangles a step: a line of paint is under a pixel wide there
  freeways      their lane lines and the lines at both edges, on the ground and on bridges, to DETAIL_M
  bridges       strips too, with a parapet and a side down to the girder, and a pier every third point
Every piece belongs to the stretch and the part ("inner" or "outer") of the 50 m cell it lies in, so no road is drawn
twice and none is cut off where two stretches meet.

Reads  data/far_world/ground.npz and roads.npz
Writes data/far_world/streets_<where the stretch begins>.npz:  <part>_<surface>_v and _f
Run    far_world_streets.py [stretch ...]      all of them when none is named
"""
from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import shapely
from shapely.ops import substring

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]
import build_centerline as bc  # noqa: E402
import far_world_ground as fg  # noqa: E402
import far_world_roads as fr  # noqa: E402
import open_air_ground as og  # noqa: E402
from fresh import loaded_hash, stamp  # noqa: E402
from on_ground import BLOCK_M, laid  # noqa: E402
from street_markings import CENTRE_ON, DASH_M, DOUBLE_GAP_M, EDGE_ON, GAP_M, LINE_M  # noqa: E402
from street_bridges import INSIDE_M, LANE_M, OUTSIDE_M  # noqa: E402

loaded_hash(Path(__file__))

DETAIL_M = 1000.0
HIGH_M = 0.3                # a road this far over the ground is on a bridge or a ramp
PAINT_M = 0.03              # over the asphalt
PARAPET_M, GIRDER_M = 0.8, 1.6
PIER_OVER_M, PIER_EVERY = 3.0, 3
AROUND_M = 60.0             # how far past a block its streets are still looked at, so corners match across the edge
WHITE_WIDER_M = 0.10        # a lane dash is drawn this much wider than it is, or it would flicker at this distance
SURFACES = ("asphalt", "walk", "deck", "yellow", "white")
PARTS = ("outer", "inner")

Mesh = tuple[np.ndarray, np.ndarray]


def joined(tris: list[np.ndarray]) -> Mesh:
    """(vertices, triangles) from lists of loose triangles (n, 3, 3)."""
    if not sum(map(len, tris)):
        return np.zeros((0, 3), np.float32), np.zeros((0, 3), np.int32)
    v, index = np.unique(np.round(np.concatenate(tris).reshape(-1, 3), 2), axis=0, return_inverse=True)
    f = index.reshape(-1, 3)
    good = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])
    return v.astype(np.float32), f[good].astype(np.int32)


def quads(a: np.ndarray, b: np.ndarray, c: np.ndarray, d: np.ndarray) -> np.ndarray:
    """Two triangles for each four corners, given counter-clockwise: (n, 2, 3, 3)."""
    return np.stack([np.stack([a, b, c], 1), np.stack([a, c, d], 1)], 1)


class Net:
    """The roads of roads.npz with what every part of this file needs to know of their points."""

    def __init__(self, ground: fg.Ground) -> None:
        r = fr.load()
        self.ground, self.xy, self.wide = ground, r["xy"], r["wide"]
        self.lift, self.up, self.z = r["lift"], r["up"], r["z"]
        self.road = np.repeat(np.arange(len(r["kind"])), np.diff(r["first"]))
        self.kind = np.array(fr.KINDS)[r["kind"]]
        self.one_way = r["one_way"]
        self.foot = np.isin(self.kind, list(fr.FOOT))
        self.high = self.lift > HIGH_M
        self.near = (r["away"] < DETAIL_M) & ~self.high
        self.show, self.run = r["show"], r["run"]
        self.freeway = self.kind == "motorway"
        self.in_detail = r["away"] < DETAIL_M
        self.covered = ground.near(self.xy)

    def steps(self, mask: np.ndarray) -> np.ndarray:
        """The points with a next one on the same road, where both are in the mask."""
        return np.flatnonzero((self.road[:-1] == self.road[1:]) & mask[:-1] & mask[1:])

    def edges(self) -> tuple[np.ndarray, np.ndarray]:
        """Left and right edge at each point, square across the road's turns (mitred, at most 1.6 times as wide)."""
        along = np.zeros_like(self.xy)
        k = self.steps(np.ones(len(self.xy), bool))
        d = self.xy[k + 1] - self.xy[k]
        d /= np.maximum(np.hypot(*d.T), 1e-6)[:, None]
        along[k] += d
        along[k + 1] += d
        along /= np.maximum(np.hypot(*along.T), 1e-6)[:, None]
        cosine = np.ones(len(self.xy))
        cosine[k] = (along[k] * d).sum(1)
        half = np.minimum(1 / np.maximum(cosine, 0.3), 1.6) * self.wide / 2
        across = np.column_stack([-along[:, 1], along[:, 0]]) * half[:, None]
        return self.xy + across, self.xy - across

    def beside(self, edge: np.ndarray) -> np.ndarray:
        """The ground at each point's edge, or at the point itself where the ground ends between the two."""
        z = self.ground.surface(edge)
        return np.where(np.isnan(z), self.z, z)

    def flat_lines(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(the road, its middling width, the line) of each run of points near the track and on the ground."""
        k = self.steps(self.show & self.near)
        runs = np.split(k, np.flatnonzero(np.diff(k) != 1) + 1) if len(k) else []
        wide = np.array([np.median(self.wide[q[0]:q[-1] + 2]) for q in runs])
        return np.array([self.road[q[0]] for q in runs], int), wide, np.array([shapely.LineString(self.xy[q[0]:q[-1] + 2]) for q in runs])


def strips(net: Net) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """The far roads and all bridges: surface to (middle of each step, its triangles (n, m, 3, 3))."""
    left, right = net.edges()
    k = net.steps(net.show)
    k = k[~(net.near[k] & net.near[k + 1]) & ~(net.covered[k] & net.covered[k + 1])]
    level = net.z + net.lift
    top_l, top_r = (np.where(net.high, level, np.maximum(net.beside(e), 0)) + fr.LIFT_M for e in (left, right))
    l3, r3 = np.column_stack([left, top_l]), np.column_stack([right, top_r])
    k = k[np.isfinite(l3[k] + r3[k] + l3[k + 1] + r3[k + 1]).all(1)]
    middle = (net.xy[k] + net.xy[k + 1]) / 2
    foot = net.foot[net.road[k]]
    flat = quads(l3[k], r3[k], r3[k + 1], l3[k + 1])
    out = {"asphalt": (middle[~foot], flat[~foot]), "walk": (middle[foot], flat[foot])}
    raised = k[net.high[k] | net.high[k + 1]]
    sides = np.concatenate([side(net, raised, e, outward) for e, outward in ((l3, False), (r3, True))], 1)
    post = raised[net.up[raised] & (level[raised] - net.z[raised] > PIER_OVER_M) & (raised % PIER_EVERY == 0)]
    posts = piers(net.xy[post], left[post] - right[post], level[post] - 1.2, net.z[post] - 0.5, net.wide[post])
    out["deck"] = ((net.xy[raised] + net.xy[raised + 1]) / 2, sides)
    out["piers"] = (net.xy[post], posts)
    return out | raised_lines(net, l3, r3, k)


def lanes_of(wide: np.ndarray) -> np.ndarray:
    """How many lanes a freeway this wide has, beside its two shoulders (pipeline/open_air_freeway.py)."""
    return np.maximum(np.round((wide - INSIDE_M - OUTSIDE_M) / LANE_M), 1).astype(int)


def raised_lines(net: Net, left: np.ndarray, right: np.ndarray, k: np.ndarray) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """The paint on the freeways that are drawn as strips: (middle, triangles) of the white and the yellow lines. left and
    right are the strips' edges at each point, k the steps. A one-way road runs as its traffic does, so its left is inside."""
    k = k[net.freeway[net.road[k]] & net.in_detail[k]]
    wide, lanes, every = net.wide[k], lanes_of(net.wide[k]), DASH_M + GAP_M
    half = (LINE_M + WHITE_WIDER_M) / 2

    def painted(i: np.ndarray, a: np.ndarray, b: np.ndarray, off: np.ndarray) -> np.ndarray:
        """A line on step k[i], from a to b of its length (0 to 1), this far from the road's left edge."""
        def at(share: np.ndarray, o: np.ndarray) -> np.ndarray:
            l, r = (e[k[i]] + (e[k[i] + 1] - e[k[i]]) * share[:, None] for e in (left, right))
            return l + (r - l) * (o / wide[i])[:, None] + (0, 0, PAINT_M)
        return quads(at(a, off - half), at(a, off + half), at(b, off + half), at(b, off - half))

    start, long = net.run[k], np.maximum(net.run[k + 1] - net.run[k], 1e-6)
    whole, zero, one = np.arange(len(k)), np.zeros(len(k)), np.ones(len(k))
    white, yellow = [painted(whole, zero, one, wide - OUTSIDE_M)], painted(whole, zero, one, np.full(len(k), INSIDE_M))
    first = np.floor(start / every)
    count = (np.floor((start + long) / every) - first + 1).astype(int)
    i = np.repeat(whole, count)
    dash = (first[i] + np.arange(len(i)) - np.repeat(np.cumsum(count) - count, count)) * every
    a, b = (np.clip((d - start[i]) / long[i], 0, 1) for d in (dash, dash + DASH_M))
    for n in range(1, lanes.max(initial=1)):
        on = (b > a) & (n < lanes[i])
        white.append(painted(i[on], a[on], b[on], np.full(on.sum(), INSIDE_M + n * LANE_M)))
    white = np.concatenate(white)
    return {"white": (white.mean((1, 2))[:, :2], white), "yellow": (yellow.mean((1, 2))[:, :2], yellow)}


def side(net: Net, k: np.ndarray, edge: np.ndarray, right: bool) -> np.ndarray:
    """The outer face of a bridge or ramp under one edge, and its parapet's inner face: (n, 4, 3, 3)."""
    ground = net.ground.surface(edge[:, :2]) - 0.5
    ground = np.where(np.isfinite(ground), ground, edge[:, 2] - GIRDER_M)
    foot = np.where(net.up, np.maximum(edge[:, 2] - GIRDER_M, ground), ground)
    at = lambda i, z: np.column_stack([edge[i, :2], z])  # noqa: E731
    top, low = edge[:, 2] + PARAPET_M, edge[:, 2] - 0.05
    outer = quads(at(k, foot[k]), at(k + 1, foot[k + 1]), at(k + 1, top[k + 1]), at(k, top[k]))
    inner = quads(at(k + 1, low[k + 1]), at(k, low[k]), at(k, top[k]), at(k + 1, top[k + 1]))
    both = np.concatenate([outer, inner], 1)
    return both if right else both[:, :, ::-1]


def piers(p: np.ndarray, across: np.ndarray, top: np.ndarray, foot: np.ndarray, wide: np.ndarray) -> np.ndarray:
    """A pier under each point, four upright faces: (n, 8, 3, 3)."""
    a = across / np.maximum(np.hypot(*across.T), 1e-6)[:, None]
    t = np.column_stack([a[:, 1], -a[:, 0]]) * 0.7
    a = a * np.minimum(wide * 0.3, 3.0)[:, None]
    corner = [p + a * x + t * y for x, y in ((-1, -1), (-1, 1), (1, 1), (1, -1))]
    at = lambda q, z: np.column_stack([q, z])  # noqa: E731
    return np.concatenate([quads(at(q, foot), at(e, foot), at(e, top), at(q, top)) for q, e in zip(corner, corner[1:] + corner[:1])], 1)


class Flat:
    """The streets near the track, as shapes."""

    def __init__(self, net: Net) -> None:
        self.ground = net.ground
        road, self.wide, self.line = net.flat_lines()
        kind = net.kind[road]
        self.foot = net.foot[road]
        self.paved = np.isin(kind, list(og.SIDEWALK_ON))
        self.yellow = np.isin(kind, list(CENTRE_ON)) & ~net.one_way[road]
        self.tree = shapely.STRtree(self.line)
        freeway = np.flatnonzero(kind == "motorway")
        lanes = lanes_of(self.wide)
        middle = [(i, off, DASH_M) for i in np.flatnonzero(np.isin(kind, list(EDGE_ON)))
                  for off in ((-self.wide[i] / 4, self.wide[i] / 4) if self.yellow[i] else (0.0,))]
        middle += [(i, self.wide[i] / 2 - INSIDE_M - n * LANE_M, DASH_M) for i in freeway for n in range(1, lanes[i])]
        self.white = self.dashes(middle + [(i, OUTSIDE_M - self.wide[i] / 2, DASH_M + GAP_M) for i in freeway])
        self.inside = self.dashes([(i, self.wide[i] / 2 - INSIDE_M, DASH_M + GAP_M) for i in freeway])
        self.white_tree, self.inside_tree = shapely.STRtree(self.white), shapely.STRtree(self.inside)

    def dashes(self, lines: list[tuple[int, float, float]]) -> np.ndarray:
        """Painted lines in pieces: (the street, how far left of its middle, how long a piece is; as long as the step from
        one to the next, they make a whole line). None where another street joins or crosses."""
        own, out = [], []
        for i, off, long in lines:
            for p in shapely.get_parts(shapely.offset_curve(self.line[i], off) if off else self.line[i]):
                if p.geom_type == "LineString":
                    cut = [substring(p, u, u + long) for u in np.arange(0, p.length - long, DASH_M + GAP_M)]
                    out += cut
                    own += [i] * len(cut)
        own, out = np.array(own, int), np.array(out)
        if not len(out):
            return out
        middle = shapely.line_interpolate_point(out, 0.5, normalized=True)
        a, b = self.tree.query(middle, predicate="dwithin", distance=self.wide.max() / 2)
        hit = (b != own[a]) & ~self.foot[b] & (shapely.distance(middle[a], self.line[b]) < self.wide[b] / 2)
        return shapely.buffer(np.delete(out, np.unique(a[hit])), (LINE_M + WHITE_WIDER_M) / 2, cap_style="flat")

    def shapes(self, square: shapely.Polygon) -> dict[str, shapely.Geometry]:
        """The surfaces in a block, each as one shape, before they are cut at its edge."""
        k = self.tree.query(square.buffer(25), predicate="intersects")
        near = shapely.intersection(self.line[k], square.buffer(AROUND_M))
        wide, foot, paved, yellow = self.wide[k], self.foot[k], self.paved[k], self.yellow[k]
        road = shapely.union_all(shapely.buffer(near[~foot], wide[~foot] / 2, quad_segs=3))
        kerbs = shapely.buffer(near[paved], wide[paved] / 2 + og.SIDEWALK_M, cap_style="flat", join_style="mitre", mitre_limit=2.0)
        walk = shapely.union_all([*kerbs, *shapely.buffer(near[foot], wide[foot] / 2, cap_style="flat")]).difference(road)
        lines = []
        for c in np.flatnonzero(yellow):  # both lines of the pair as one, broken where another street joins or crosses
            others = ~foot & (np.arange(len(k)) != c) & shapely.intersects(near, near[c])
            crossing = shapely.union_all(shapely.buffer(near[others], wide[others] / 2, cap_style="flat"))
            lines.append(shapely.buffer(near[c], LINE_M + DOUBLE_GAP_M / 2, cap_style="flat").difference(crossing))
        white = shapely.union_all(self.white[self.white_tree.query(square)])
        lines += list(self.inside[self.inside_tree.query(square)])
        return {"asphalt": road, "walk": walk, "yellow": shapely.union_all(lines), "white": white}

    def cell_at(self, square: shapely.Polygon) -> float:
        """The size of the ground's cells in a block: the near tiles' own where their apron reaches into it."""
        x0, y0, x1, y1 = square.bounds
        g = np.stack(np.meshgrid(np.arange(x0, x1, fg.FINE_M), np.arange(y0, y1, fg.FINE_M)), -1).reshape(-1, 2) + fg.FINE_M / 2
        return fg.FINE_M if self.ground.surface.on_apron(g).any() else fg.CELL_M


def blocks(ground: fg.Ground, mine: np.ndarray) -> Iterator[tuple[shapely.Polygon, shapely.Geometry]]:
    """(block, the part of it in the cells mine and under no near tile)."""
    at = np.floor(ground.cells * fg.CELL_M / BLOCK_M).astype(int)
    for i, j in np.unique(at[mine], axis=0):
        own = ground.cells[mine & (at == (i, j)).all(1)] * fg.CELL_M
        square = shapely.box(i * BLOCK_M, j * BLOCK_M, (i + 1) * BLOCK_M, (j + 1) * BLOCK_M)
        n = int(BLOCK_M / fg.FINE_M)
        fine = np.stack(np.meshgrid(range(n), range(n)), -1).reshape(-1, 2) * fg.FINE_M + (i * BLOCK_M, j * BLOCK_M)
        hidden = fine[ground.near(fine + fg.FINE_M / 2)]
        area = shapely.union_all(shapely.box(*own.T, *(own + fg.CELL_M).T))
        yield square, area.difference(shapely.union_all(shapely.box(*hidden.T, *(hidden + fg.FINE_M).T))) if len(hidden) else area


def stretch(ground: fg.Ground, flat: Flat, far: dict, start: float) -> dict[str, np.ndarray]:
    """Every surface of one stretch, by part."""
    out = {}
    for part, inner in zip(PARTS, (False, True)):
        tris: dict[str, list] = {s: [] for s in SURFACES}
        for name, (at, t) in far.items():
            whose, is_inner = ground.owner(at)
            tris["deck" if name == "piers" else name].append(t[(whose == start) & (is_inner == inner)].reshape(-1, 3, 3))
        mine = (ground.stretch == start) & (ground.inner == inner) & (ground.distance < DETAIL_M + fg.CELL_M)
        for square, area in blocks(ground, mine):
            for name, shape in flat.shapes(square).items():
                paint = name in ("yellow", "white")
                shape = shape.intersection(area).simplify(0.02 if paint else 0.15)
                v, f = laid(shape, ground.surface, flat.cell_at, fr.LIFT_M + (PAINT_M if paint else 0.0))
                tris[name].append(v[f])
        for name in SURFACES:
            out[f"{part}_{name}_v"], out[f"{part}_{name}_f"] = joined(tris[name])
    return out


def make(wanted: list[float]) -> None:
    ground = fg.load()
    net = Net(ground)
    far, flat = strips(net), Flat(net)
    bc.log(f"  far world: {len(flat.line)} streets near the track, {len(flat.white)} lane dashes, {len(far['piers'][0])} piers")
    for start in wanted or np.unique(ground.stretch):
        got = stretch(ground, flat, far, start)
        path = fg.OUT / f"streets_{start:.0f}.npz"
        np.savez_compressed(path, **got)
        stamp(path, Path(__file__), float(start), float(start + fg.STRETCH_M))
        bc.log(f"  {path.name}: " + ", ".join(f"{k[:-2]} {len(v)}" for k, v in got.items() if k.endswith("_f") and len(v)))


def check() -> None:
    box = np.array([[0.0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]])
    v, f = joined([quads(*box[:, None]).reshape(-1, 3, 3)])
    assert v.shape == (4, 3) and f.shape == (2, 3) and np.cross(v[f[0, 1]] - v[f[0, 0]], v[f[0, 2]] - v[f[0, 0]])[2] > 0, "faces up"
    post = piers(np.zeros((1, 2)), np.array([[4.0, 0]]), np.array([5.0]), np.array([0.0]), np.array([10.0]))[0]
    n = np.cross(post[:, 1] - post[:, 0], post[:, 2] - post[:, 0])
    assert ((n * post.mean(1) * (1, 1, 0)).sum(1) > 0).all(), "a pier is seen from outside"
    wide = INSIDE_M + 3 * LANE_M + OUTSIDE_M
    net = type("Net", (), {"freeway": np.array([True]), "road": np.zeros(3, int), "in_detail": np.ones(3, bool), "wide": np.full(3, wide), "run": np.array([0.0, 20, 40])})
    edge = lambda y: np.column_stack([net.run, np.full(3, y), np.full(3, 7.0)])  # noqa: E731
    got = raised_lines(net, edge(wide), edge(0.0), np.array([0, 1]))
    assert np.allclose(got["yellow"][0][:, 1], wide - INSIDE_M) and np.isclose(got["white"][1][..., 1].min(), OUTSIDE_M - (LINE_M + WHITE_WIDER_M) / 2), "yellow on the left, white on the right"
    v = got["white"][1].reshape(-1, 3, 3)
    n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])[:, 2]
    assert (n > 0).all() and np.isclose(n[4 * 1:].sum() / 2, 2 * 4 * DASH_M * (LINE_M + WHITE_WIDER_M), rtol=0.2), "two rows of dashes between three lanes, facing up"


if __name__ == "__main__":
    check()
    if "--check" not in sys.argv:
        make([float(a) for a in sys.argv[1:]])
