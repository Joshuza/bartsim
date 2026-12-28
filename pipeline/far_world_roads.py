"""The roads of the far world: where each runs, how high it lies and which of it is ours to draw.

Made once for the whole line, so that a road has the same height on both sides of a stretch's edge.
  lines    Overture Maps (pipeline/fetch_overture.py), a point every STEP_M and wherever the road crosses an edge of
           the ground's triangles, so that a flat piece of road never cuts through the ground
  bridges  CLEAR_M over the road, railway or water they cross, with ramps of RAMP on either side
  freeways those already modelled beside the track (pipeline/open_air_freeway.py) are left out where the model draws
           them. A road that runs on from one starts at its height and width
  Bay Bridge  a landmark (blender/landmarks_west_bridge.py) to the Oakland shore, where our road takes over

Reads  data/far_world/ground.npz and map/roads.parquet, data/open_air/*/freeway.json and freeway_in_sight.json,
       assets/sf/open_air/freeway_*.glb
Writes data/far_world/roads.npz, read by the other far_world scripts
"""
from __future__ import annotations

import ast
import heapq
import json
import math
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import shapely

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]
import build_centerline as bc  # noqa: E402
import far_world_ground as fg  # noqa: E402
import open_air_ground as og  # noqa: E402
import red_line_ground as rg  # noqa: E402
from fresh import loaded_hash, stamp, why_stale  # noqa: E402
from near_model import Glb, normals  # noqa: E402

loaded_hash(Path(__file__))

OUT = fg.OUT / "roads.npz"
WIDTH = {**og.STREET_W, "motorway": 18.0, "motorway_link": 8.0, "unknown": 4.0, "track": 4.0,
         "footway": 2.5, "path": 2.0, "cycleway": 3.0, "pedestrian": 4.0}
KINDS = sorted(WIDTH)
# The small ones are under a pixel wide farther off than this; the rest go on to the edge.
FOOT = {"footway", "path", "cycleway", "pedestrian", "track"}
TO_M = {"service": 1500.0, "unknown": 600.0, "track": 2500.0, "footway": 700.0, "path": 700.0, "cycleway": 1500.0, "pedestrian": 700.0}
STEP_M = 12.5
LIFT_M = 0.12          # a road's surface over the ground
CLEAR_M = 6.5          # ASSUMED: a bridge's road over the road below it, a level apart
WATER_CLEAR_M = 3.0    # ASSUMED: over a creek or a channel
RAMP = 0.05
BESIDE_M, ALONG = 3.0, 0.9  # a road of the map is a modelled one within this distance, at this cosine of the angle between them
BAY_BRIDGE_M = 30.0    # the map's carriageways lie within this distance of the landmark's
BAY_BRIDGE_ENDS = {"WESTBOUND": (-1, 11.0), "EASTBOUND": (-1, 11.0), "WEST": (0, 52.0)}  # its decks' heights at the two shores, as there
FOOTBRIDGE_M = 9.0     # ASSUMED: a footway higher than this is a corridor inside a building (SFO's terminals)


def bay_bridge() -> dict[str, np.ndarray]:
    """The landmark's lines by name, read from its source: the module itself only loads inside Blender."""
    lines = {}
    for node in ast.parse((ROOT / "blender" / "landmarks_west_bridge.py").read_text()).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") in ("WEST", "WESTBOUND", "EASTBOUND"):
            value = node.value.args[0] if isinstance(node.value, ast.Call) else node.value
            lines[node.targets[0].id] = np.array(ast.literal_eval(value), float)
    assert len(lines) == 3, "blender/landmarks_west_bridge.py has changed"
    return lines


def lines_of(frame: bc.Frame, wkb: list[bytes]) -> np.ndarray:
    """Shapes from longitude and latitude to the track's metres, all in one go."""
    return shapely.transform(shapely.from_wkb(wkb), lambda p: frame.en(p[:, ::-1]))


def read(line: rg.Line) -> tuple[list[dict], np.ndarray]:
    """(every road near enough to be drawn, the railways)."""
    rows = pq.read_table(fg.OUT / "map" / "roads.parquet").to_pylist()
    shapes = lines_of(line.frame, [r["wkb"] for r in rows])
    track = shapely.LineString(line.xy[::10])
    shapely.prepare(track)
    away = shapely.distance(shapes, track)
    roads = []
    for r, g, d in zip(rows, shapes, away):
        if r["subtype"] != "road" or g.geom_type != "LineString" or g.length < 2:
            continue
        flags = [(v, *(f["between"] or (0.0, 1.0))) for f in r["road_flags"] or [] for v in f["values"]]
        link = f"{r['class']}_link"
        kind = link if link in WIDTH and any(f[0] == "is_link" for f in flags) else r["class"]
        if kind not in WIDTH or d > TO_M.get(kind, fg.REACH_M):
            continue
        roads.append({"kind": kind, "line": g, "one_way": bool(r["one_way"]),
                      "bridge": [f[1:] for f in flags if f[0] == "is_bridge"],
                      "tunnel": [f[1:] for f in flags if f[0] in ("is_tunnel", "is_covered")],
                      "level": [(q["value"], *(q["between"] or (0.0, 1.0))) for q in r["level_rules"] or []]})
    rails = [g for r, g in zip(rows, shapes) if r["subtype"] == "rail" and r["class"] == "standard_gauge" and g.geom_type == "LineString"]
    return roads, np.array(rails)


class Modelled:
    """The freeways beside the track. They run on up to 600 m out, past the near tiles. The model draws their bridges
    and what stands on the near tiles; the stretches on the ground farther out are planned only, so those are ours."""

    def __init__(self) -> None:
        # With the roads pipeline/freeway_in_sight.py has the model lay past a plan's end: the far world drew US 101 there
        # a second time, beside and through the model's, with its ramps ending against it.
        plans = sorted((ROOT / "data" / "open_air").glob("*/freeway.json"))
        further = [path.with_name("freeway_in_sight.json") for path in plans if path.with_name("freeway_in_sight.json").exists()]
        ways = [c for path in plans for c in json.loads(path.read_text())["carriageways"] if len(c["points"]) > 1]
        ways += [c for path in further for c in json.loads(path.read_text())["further"] if len(c["points"]) > 1]
        self.points = [np.array([q[:3] for q in c["points"]], float) for c in ways]
        self.wide = np.array([c["width"] for c in ways])
        self.lines = np.array([shapely.LineString(p[:, :2]) for p in self.points])
        self.tree = shapely.STRtree(self.lines)
        self.ends = shapely.points(np.vstack([p[[0, -1], :2] for p in self.points]))
        self.end_tree = shapely.STRtree(self.ends)
        self.drawn = self._drawn()

    def _drawn(self) -> list[np.ndarray]:
        """For each carriageway, which of its points have a road surface of the model at their height."""
        models = sorted((ROOT / "assets" / "sf" / "open_air").glob("freeway_*.glb"))
        tris = np.concatenate([Glb(p).named("road", "concrete") for p in models if ".web" not in p.name])
        tris = tris[normals(tris)[0][:, 2] > 0.5]
        tree = shapely.STRtree(shapely.polygons(tris[..., :2]))
        z = tris[..., 2].mean(1)
        out = []
        for p in self.points:
            i, k = tree.query(shapely.points(p[:, :2]), predicate="intersects")
            on = np.zeros(len(p), bool)
            on[i[np.abs(z[k] - p[i, 2]) < 1.5]] = True
            out.append(on)
        return out

    def ends_on(self, g: shapely.LineString) -> np.ndarray:
        """How far along a road a modelled freeway ends on it, so that it can begin right there."""
        return shapely.line_locate_point(g, self.ends[self.end_tree.query(g, predicate="dwithin", distance=BESIDE_M)])

    def beside(self, p: np.ndarray, way: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(height, width, whether the model draws it) of the carriageway at each point. way: the roads' directions."""
        z, wide, drawn = np.full(len(p), np.nan), np.full(len(p), np.nan), np.zeros(len(p), bool)
        spots = shapely.points(p)
        i, j = self.tree.query(spots, predicate="dwithin", distance=BESIDE_M)
        nearest_last = np.argsort(-shapely.distance(spots[i], self.lines[j]), kind="stable")
        for i, j in zip(i[nearest_last], j[nearest_last]):
            q = self.points[j]
            run = np.r_[0, np.cumsum(np.hypot(*np.diff(q[:, :2], axis=0).T))]
            at = self.lines[j].project(spots[i])
            k = min(max(np.searchsorted(run, at), 1), len(q) - 1)
            d = q[k, :2] - q[k - 1, :2]
            if abs(d @ way[i]) > ALONG * np.hypot(*d):
                z[i], wide[i] = np.interp(at, run, q[:, 2]), self.wide[j]
                drawn[i] |= bool(self.drawn[j][k - 1] and self.drawn[j][k])
        return z, wide, drawn


def points_along(g: shapely.LineString, extra: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(distance along the road, point) every STEP_M, where it crosses the ground's triangles, and at the extra ones."""
    p = shapely.get_coordinates(g)
    run = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    at = [run, np.arange(0, run[-1], STEP_M), extra]
    for f in (p[:, 0], p[:, 1], p[:, 0] - p[:, 1]):  # the cells' two sides and their diagonal
        f = f / fg.CELL_M
        for k in np.flatnonzero(np.floor(f[:-1]) != np.floor(f[1:])):
            lo, hi = sorted((f[k], f[k + 1]))
            cross = np.arange(math.ceil(lo), math.floor(hi) + 1)
            at.append(run[k] + (cross - f[k]) / (f[k + 1] - f[k]) * (run[k + 1] - run[k]))
    at = np.unique(np.round(np.concatenate(at), 2))
    at = at[np.r_[True, np.diff(at) > 0.5]]
    at[-1] = run[-1]
    return at, np.column_stack([np.interp(at, run, p[:, k]) for k in (0, 1)])


def spans(along: np.ndarray, pairs: list[tuple[float, float]]) -> np.ndarray:
    """Which places along a road (0 to 1) lie in one of the pairs from, to."""
    return np.any([(along >= a - 1e-6) & (along <= b + 1e-6) for a, b in pairs] or [np.zeros(len(along), bool)], axis=0)


class Roads:
    """Every road's points in one long row. Road k has the points first[k] to first[k + 1]."""

    def __init__(self, roads: list[dict], modelled: Modelled) -> None:
        self.lines = np.array([r["line"] for r in roads])
        self.kind = np.array([KINDS.index(r["kind"]) for r in roads])
        self.one_way = np.array([r["one_way"] for r in roads])
        got = [points_along(r["line"], modelled.ends_on(r["line"])) for r in roads]
        self.first = np.r_[0, np.cumsum([len(a) for a, _ in got])]
        self.run, self.xy = np.concatenate([a for a, _ in got]), np.vstack([p for _, p in got])
        self.road = np.repeat(np.arange(len(roads)), np.diff(self.first))
        self.up, self.under, self.level = np.zeros(len(self.xy), bool), np.zeros(len(self.xy), bool), np.zeros(len(self.xy), int)
        for k, r in enumerate(roads):
            if not (r["bridge"] or r["tunnel"] or r["level"]):
                continue
            here = slice(self.first[k], self.first[k + 1])
            along = self.run[here] / self.run[here][-1]
            self.up[here], self.under[here] = spans(along, r["bridge"]), spans(along, r["tunnel"])
            for value, a, b in r["level"]:
                self.level[here][spans(along, [(a, b)])] = value
        self.next = np.r_[self.road[:-1] == self.road[1:], False]  # whether the row's next point is on the same road

    def ways(self) -> np.ndarray:
        """The direction at each point."""
        d = np.zeros_like(self.xy)
        step = np.flatnonzero(self.next)
        d[step] += self.xy[step + 1] - self.xy[step]
        d[step + 1] += self.xy[step + 1] - self.xy[step]
        return d / np.maximum(np.hypot(*d.T), 1e-6)[:, None]


def joints(r: Roads) -> dict[int, np.ndarray]:
    """For each point where a road ends on others: the points of those that lie in the same place (to a metre)."""
    key = np.round(r.xy).astype(np.int64) @ np.array([1 << 24, 1])
    ends = np.zeros(len(key), bool)
    ends[r.first[:-1]] = ends[r.first[1:] - 1] = True
    which = np.flatnonzero(np.isin(key, key[ends]))
    which = which[np.argsort(key[which], kind="stable")]
    out = {}
    for group in np.split(which, np.flatnonzero(np.diff(key[which])) + 1):
        for i in group:
            others = group if ends[i] else group[ends[group]]
            if len(others) > 1 or others[0] != i:
                out[int(i)] = others[others != i]
    return out


def held_up(r: Roads, rails: np.ndarray, ground: fg.Ground, z: np.ndarray, deck: np.ndarray) -> list[tuple[float, int]]:
    """(least height over the ground, point) wherever a road must be up: on bridges, on modelled freeways, at the Bay Bridge."""
    out = [(float(deck[i] - z[i] - LIFT_M), int(i)) for i in np.flatnonzero(deck - z > LIFT_M)]
    step = np.flatnonzero(r.up & r.next & np.r_[r.up[1:], False])
    pieces = shapely.linestrings(np.stack([r.xy[step], r.xy[step + 1]], 1))
    a, b = shapely.STRtree(r.lines).query(pieces, predicate="crosses")
    tops = np.full(len(step), -np.inf)
    cross = shapely.get_coordinates(shapely.centroid(shapely.intersection(pieces[a], r.lines[b])))
    for k, other, at in zip(a, b, cross):
        here = slice(r.first[other], r.first[other + 1])
        n = r.first[other] + int(np.hypot(*(r.xy[here] - at).T).argmin())
        if other != r.road[step[k]] and r.level[n] < r.level[step[k]] and not r.under[n]:
            tops[k] = max(tops[k], z[n] + CLEAR_M * max(1, r.level[step[k]]))
    a, b = shapely.STRtree(rails).query(pieces, predicate="crosses")
    np.maximum.at(tops, a, ground.surface(shapely.get_coordinates(shapely.centroid(pieces[a]))) + CLEAR_M * np.maximum(1, r.level[step[a]]))
    a, b = ground.shore.tree.query(pieces, predicate="intersects")
    np.maximum.at(tops, a, ground.shore.levels[b] + WATER_CLEAR_M)
    out += [(float(tops[k] - z[i]), int(i)) for k in np.flatnonzero(np.isfinite(tops)) for i in (step[k], step[k] + 1)]
    for name, (end, top) in BAY_BRIDGE_ENDS.items():
        near = np.hypot(*(r.xy - bay_bridge()[name][end]).T) < BAY_BRIDGE_M
        out += [(float(top - z[i]), int(i)) for i in np.flatnonzero(near & (r.kind[r.road] == KINDS.index("motorway")))]
    return out


def raised(r: Roads, z: np.ndarray, start: list[tuple[float, int]], joined: dict[int, np.ndarray]) -> np.ndarray:
    """How far each point lies over the ground: the start heights, and ramps down from them along the joined-up roads.
    A bridge keeps its own slope over whatever lies under it; a ramp comes down on the ground, hilly or not."""
    lift = np.zeros(len(z))
    queue = [(-h, i) for h, i in start if np.isfinite(h)]
    heapq.heapify(queue)
    while queue:
        h, i = heapq.heappop(queue)
        if not -h > lift[i] + 0.05:
            continue
        lift[i] = -h
        for j in ([i - 1] if i and r.next[i - 1] else []) + ([i + 1] if r.next[i] else []):
            if np.isfinite(z[j]):
                hill = z[j] - z[i] if r.up[i] and r.up[j] else 0.0
                heapq.heappush(queue, (h + RAMP * abs(r.run[j] - r.run[i]) + hill, j))
        for j in joined.get(i, ()):
            heapq.heappush(queue, (h, int(j)))
    return lift


def widths(road: np.ndarray, usual: np.ndarray, modelled: np.ndarray) -> np.ndarray:
    """How wide the road is at each point: as the modelled freeway there. Past its end a road keeps the width it had
    at the nearest modelled point, so that no step shows. A road with no modelled part has its kind's usual width."""
    out, n = usual.copy(), np.arange(len(road))
    known = np.flatnonzero(np.isfinite(modelled))
    if not len(known):
        return out
    after = np.searchsorted(known, n)
    far = np.full(len(road), len(road) + 1)
    for k in (known[np.maximum(after - 1, 0)], known[np.minimum(after, len(known) - 1)]):
        better = (road[k] == road) & (np.abs(k - n) < far)
        out[better], far[better] = modelled[k[better]], np.abs(k - n)[better]
    return out


def make() -> None:
    line, ground, modelled = rg.Line(), fg.load(), Modelled()
    rows, rails = read(line)
    r = Roads(rows, modelled)
    bc.log(f"  far world: {len(rows)} roads, {len(r.xy)} points")
    z = ground.surface(r.xy)
    deck, wide, drawn = modelled.beside(r.xy, r.ways())
    lift = raised(r, z, held_up(r, rails, ground, z, deck), joints(r))
    away = line.tree.query(r.xy)[0]
    reach = np.array([TO_M.get(k, fg.REACH_M) for k in KINDS])[r.kind[r.road]]
    landmark = shapely.dwithin(shapely.points(r.xy), shapely.union_all([shapely.LineString(p) for p in bay_bridge().values()]), BAY_BRIDGE_M)
    # the last point on a modelled freeway is ours too, to join there
    drawn &= np.r_[True, drawn[:-1] | ~r.next[:-1]] & np.r_[drawn[1:] | ~r.next[:-1], True]
    show = ~r.under & ~drawn & (away < reach) & np.isfinite(z) & ~(landmark & (r.up | (lift > 1)))
    show &= ~(np.isin(r.kind[r.road], [KINDS.index(k) for k in FOOT]) & (lift > FOOTBRIDGE_M))
    wide = widths(r.road, np.array([WIDTH[k] for k in KINDS])[r.kind[r.road]], wide)
    bc.log(f"  {show.sum()} points ours, {int((lift > 0.3).sum())} raised, highest {lift[show].max():.1f} m, {int(drawn.sum())} drawn by the freeway models")
    np.savez_compressed(OUT, first=r.first, kind=r.kind, one_way=r.one_way, wide=wide, xy=r.xy, run=r.run, z=z, lift=lift, up=r.up, under=r.under, show=show, away=away)
    stamp(OUT, Path(__file__), float(line.s[0]), float(line.s[-1]))


def load() -> dict[str, np.ndarray]:
    reason = why_stale(OUT, Path(__file__))
    if reason:
        raise SystemExit(f"data/far_world/roads.npz: {reason}. Run pipeline/far_world_roads.py")
    return dict(np.load(OUT))


def check() -> None:
    at, p = points_along(shapely.LineString([(10, 0), (110, 0)]), np.array([33.0]))
    assert {40.0, 90.0, 33.0} <= set(at) and at[-1] == 100 and np.allclose(p[:, 1], 0), "cut at the cells' sides and diagonals"
    got = widths(np.array([0, 0, 0, 0, 1]), np.full(5, 18.0), np.array([np.nan, 12.0, np.nan, 15.0, np.nan]))
    assert got.tolist() == [12, 12, 12, 15, 18], "the nearest modelled width of the same road"
    assert spans(np.array([0, 0.5, 1]), [(0.4, 0.6)]).tolist() == [False, True, False]


if __name__ == "__main__":
    check()
    if "--check" not in sys.argv:
        make()
