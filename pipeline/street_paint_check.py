"""Checks every near tile's street paint against how real roads are painted. On trunk to tertiary roads,
outside junctions, it counts:
  across    a line running more than ACROSS_DEG off its road's heading: a line that crosses a lane
            (a lane drop's taper, 1 in 15 or gentler, stays under it; a yellow line round a median's nose is not one)
  solid     a solid white line SOLID_M or longer with traffic going one way on both sides of it
  joint     a place where two ways of one road meet end to end and a line stops or shifts sideways across the meeting
  opposed   a place every STATION_M along a road with traffic both ways and neither a yellow line nor a median
            between the two directions
  junction  a line inside a junction box, where the asphalt of two crossing roads overlaps
  overlaid  a white dash within OVERLAID_M of a solid line running alongside it: a turn bay's line on a lane
            line, or two ways of one road each painted. A solid and a broken yellow line together are a turn lane's
  pattern   a place every STATION_M along a road whose broken lane lines either side of its yellow line do not give the
            lanes its map piece has there, each way (Masonic Avenue had a lane line on one side only)
Lines are told from crosswalk bars, stop lines and car park bays by their width (street_markings.LINE_M).

  python street_paint_check.py [tile ...] [--paint tile=/abs/paint.npz ...] [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import shapely
import shapely.ops
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "pipeline" / "street_markings.py").exists())
sys.path[:0] = [str(Path(__file__).resolve().parent), str(ROOT / "pipeline"), str(ROOT / "blender")]
import open_air_data as oa  # noqa: E402
import red_line_ground as rg  # noqa: E402
import street_corridors as sc  # noqa: E402
import street_markings as sm  # noqa: E402
import street_measured  # noqa: E402

ACROSS_DEG = 8.0        # a taper at 1 in 15 turns 3.8 degrees
SOLID_M = 6.0           # longer than a dash (3.05 m)
POCKET_M = 120.0        # a solid line up to this long that ends at a junction is a turn lane's line
JOINT_WINDOW_M = 15.0   # lines are compared this far either side of a joint: more than one dash and gap (12.2 m)
MEDIAN_HUG_M = 1.0      # a yellow line this close to a planted median is its edge line
JOINT_SHIFT_M = 0.3     # a line that moves sideways more than this across a joint has jumped
JOINT_DRIFT = 0.05      # and this much more for each metre from the joint: a taper's lines curve as it opens
JUNCTION_JOIN_M = 6.0  # overlap boxes this close belong to one junction (a divided road's medians are narrower)
CLEAR_M = 20.0          # joints and stations this close to a junction box are left to the junction
STATION_M = 20.0
SIDE_PROBE_M = 1.8      # half a lane: where the traffic either side of a line is looked for
LANE_ROOM_M = 3.3       # bare asphalt this wide beyond a solid line is a lane left unmarked (a parking strip is 2.4 to 2.7 m)
KERB_HUG_M = 1.0        # a line this near the drawn kerb all along follows it
OVERLAID_M = 1.5        # a dash this near a parallel solid line lies on it or beside it, never a lane apart
PARALLEL_DEG = 10.0
WHERE: list = []
KINDS = ("across", "solid", "joint", "opposed", "junction", "overlaid", "pattern")


def strips(paint: dict) -> list[dict]:
    """The paint's lines: each run of quads that share edges joined back into one middle line, with width and colour."""
    v, f = paint["verts"], paint["faces"]
    colour = paint["colour"] if "colour" in paint else paint["yellow"].astype(int)
    out, k = [], 0
    while k < len(f):
        j = k
        while j + 1 < len(f) and f[j + 1][0] == f[j][1] and f[j + 1][3] == f[j][2] and colour[j + 1] == colour[k]:
            j += 1
        q = v[f[k:j + 1]]
        mid = np.vstack([(q[:, 0] + q[:, 3]) / 2, (q[-1:, 1] + q[-1:, 2]) / 2])
        out.append({"line": LineString(mid), "width": float(np.median(np.hypot(*(q[:, 0] - q[:, 3]).T))),
                    "yellow": colour[k] == 1})
        k = j + 1
    return [s for s in out if s["line"].length > 0.5]


class Roads:
    """The tile's trunk to tertiary ways (no slips), their junction boxes and the joints where a road's ways meet."""

    def __init__(self, line, data: dict, asphalt: shapely.Geometry | None = None, box=None, beds: shapely.Geometry | None = None):
        # the tile paints only inside its box: stations and joints are looked at a margin inside it
        self.inside = shapely.box(*box).buffer(-CLEAR_M) if box is not None else shapely.box(-1e9, -1e9, 1e9, 1e9)
        shapely.prepare(self.inside)
        every = sc.ways_of(line, data)
        self.ways = [w for w in every if w["kind"] in sm.CENTRE_ON and not w["slip"]]
        if asphalt is None:  # no drawn streets: the ways' nominal widths
            asphalt = shapely.union_all([w["area"] for w in self.ways]) if self.ways else shapely.Polygon()
        self.asphalt = asphalt
        shapely.prepare(self.asphalt)
        self.kerb = asphalt.boundary
        shapely.prepare(self.kerb)
        self.median = beds.buffer(MEDIAN_HUG_M) if beds is not None else shapely.Polygon()
        shapely.prepare(self.median)
        self.tree = STRtree([w["area"] for w in self.ways])
        boxes = []
        for i, w in enumerate(self.ways):
            for j in self.tree.query(w["area"]):
                o = self.ways[j]
                if j > i and o["name"] != w["name"] and self.crossing(w, o):
                    boxes.append(w["area"].intersection(o["area"]).convex_hull.buffer(-0.5))
        # a divided road's junction is one box over both carriageways and the median between: the hull of each cluster
        clusters = shapely.get_parts(shapely.union_all([b.buffer(JUNCTION_JOIN_M) for b in boxes])) if boxes else []
        self.junction = shapely.union_all([c.convex_hull.buffer(-JUNCTION_JOIN_M) for c in clusters]) if boxes else shapely.Polygon()
        self.near_junction = self.junction.buffer(CLEAR_M)
        # any street or slip meeting one of these: lines may stop at its mouth, so joints there are not judged
        mouths = [o["area"].intersection(w["area"]) for w in self.ways for o in every
                  if o["name"] != w["name"] and o["area"].intersects(w["area"])]
        mouths += [path.buffer(sm.WALK_M / 2) for path, _ in sm.walks_of(line, data)]  # lines stop at crosswalks too
        self.mouth = shapely.union_all(mouths) if mouths else shapely.Polygon()
        self.near_mouth = self.mouth.buffer(JOINT_WINDOW_M)
        for g in (self.junction, self.near_junction, self.mouth, self.near_mouth):
            shapely.prepare(g)
        self.joints = self.find_joints()

    @staticmethod
    def crossing(w: dict, o: dict) -> bool:
        a, b = shapely.ops.nearest_points(w["axis"], o["axis"])
        return abs(float(sm.heading(w["axis"], a) @ sm.heading(o["axis"], b))) < np.cos(np.radians(sm.CROSSING_DEG))

    def find_joints(self) -> list[tuple[np.ndarray, int, int]]:
        """(point, way, way) where a way's end meets another way of the same name, away from junctions."""
        ends = [(np.array(w["axis"].coords[k]), i) for i, w in enumerate(self.ways) for k in (0, -1)]
        if not ends:
            return []
        tree = cKDTree([p for p, _ in ends])
        out = []
        for a, b in tree.query_pairs(sc.JOIN_M):
            (p, i), (_, j) = ends[a], ends[b]
            w, o = self.ways[i], self.ways[j]
            # a one-way way meeting a two-way one is a road splitting round a median: its lines part there
            if i != j and w["name"] == o["name"] and w["one_way"] == o["one_way"] and self.inside.contains(Point(p)) \
                    and not self.near_mouth.contains(Point(p)):
                out.append((p, i, j))
        return out

    def mate_gap(self, i: int, p: Point) -> float:
        """For a one-way way, how far away its other carriageway (same name, running the other way) is; inf if none."""
        w = self.ways[i]
        if not w["one_way"]:
            return np.inf
        t = sm.heading(w["axis"], p)
        gaps = [o["axis"].distance(p) for o in self.ways if o is not w and o["one_way"] and o["name"] == w["name"]
                and o["axis"].distance(p) < sc.PAIR_M and float(sm.heading(o["axis"], shapely.ops.nearest_points(p, o["axis"])[1]) @ t) < -0.7]
        return min(gaps, default=np.inf)

    def way_at(self, p: Point) -> int:
        """The way whose asphalt holds the point, nearest axis first; -1 off every way."""
        got = [j for j in self.tree.query(p, predicate="intersects")]
        return min(got, key=lambda j: self.ways[j]["axis"].distance(p)) if got else -1

    def frame(self, i: int, p: Point) -> tuple[np.ndarray, np.ndarray, float]:
        """At the point, way i's heading, its right-hand normal and how far right of the axis the point is."""
        axis = self.ways[i]["axis"]
        on = axis.interpolate(axis.project(p))
        t = sm.heading(axis, on)
        right = np.array([t[1], -t[0]])
        return t, right, float((np.array(p.coords[0]) - np.array(on.coords[0])) @ right)

    def flow(self, p: Point) -> np.ndarray | None:
        """Which way traffic goes at the point; None off the drawn asphalt."""
        i = self.way_at(p)
        if i < 0 or not self.asphalt.contains(p):
            return None
        t, _, side = self.frame(i, p)
        return t if self.ways[i]["one_way"] or side >= 0 else -t


def direction(s: LineString, at: float) -> np.ndarray:
    a, b = s.interpolate(max(at - 1.5, 0)), s.interpolate(min(at + 1.5, s.length))
    d = np.array([b.x - a.x, b.y - a.y])
    return d / max(np.hypot(*d), 1e-6)


def painted_beside(tree: STRtree, at: np.ndarray, t: np.ndarray, side: np.ndarray) -> bool:
    """Any line in a strip beside the point: from 1 m to two lanes out, a dash and a gap either way along."""
    a, b = 1.0, 4 * SIDE_PROBE_M
    corners = [at + side * a - t * JOINT_WINDOW_M / 2, at + side * b - t * JOINT_WINDOW_M / 2,
               at + side * b + t * JOINT_WINDOW_M / 2, at + side * a + t * JOINT_WINDOW_M / 2]
    return len(tree.query(shapely.Polygon(corners), predicate="intersects")) > 0


def line_faults(roads: Roads, lines: list[dict]) -> dict[str, int]:
    count = {"across": 0, "solid": 0, "junction": 0}
    tree = STRtree([s["line"] for s in lines])
    for s in lines:
        mid = s["line"].interpolate(0.5, normalized=True)
        hugs = s["yellow"] and roads.median.contains(mid)  # a median's own edge line, round its nose too
        # a line that follows the kerb, round a median's nose or a corner, crosses no lane
        hugs = hugs or roads.kerb.dwithin(shapely.points(np.array(s["line"].coords)), KERB_HUG_M).all()
        if roads.junction.contains(mid) and not hugs:
            count["junction"] += 1
            WHERE.append(("junction", *mid.coords[0]))
            continue
        i = roads.way_at(mid)
        if i < 0:
            continue
        t, right, _ = roads.frame(i, mid)
        if not hugs and s["line"].length > 2 and np.degrees(np.arccos(min(1.0, abs(float(direction(s["line"], s["line"].length / 2) @ t))))) > ACROSS_DEG:
            count["across"] += 1
            WHERE.append(("across", *mid.coords[0]))
        if not s["yellow"] and s["line"].length >= SOLID_M:
            here = np.array(mid.coords[0])
            # traffic going one way half a lane out on each side
            flows = [roads.flow(Point(here + k * right)) for k in (SIDE_PROBE_M, -SIDE_PROBE_M)]
            # and on each side another line, or a lane's width of bare asphalt: an edge line has only a parking or
            # bike strip beyond it
            ends = shapely.points(np.array(s["line"].coords)[[0, -1]])
            pocket = s["line"].length <= POCKET_M and (roads.near_junction.contains(ends).any() or roads.near_mouth.contains(ends).any())
            if not pocket and all(f is not None for f in flows) and float(flows[0] @ flows[1]) > 0.5 \
                    and all(painted_beside(tree, here, t, k * right) or roads.flow(Point(here + k * LANE_ROOM_M * right)) is not None
                            for k in (1, -1)):
                count["solid"] += 1
                WHERE.append(("solid", *mid.coords[0]))
    return count


def cross_section(roads: Roads, ways: tuple[int, int], at: np.ndarray, half: float, tree: STRtree, lines: list[dict],
                  hug: bool = False, index: bool = False) -> list[tuple]:
    """Where lines running along the road cross it at a point: (sideways offset from the axis, yellow, how far right
    the line moves for each metre along the road). hug: leave out yellow lines beside a planted median, which part
    round it."""
    k = min(ways, key=lambda k: roads.ways[k]["axis"].distance(Point(at)))
    axis = roads.ways[k]["axis"]
    on = axis.interpolate(axis.project(Point(at)))
    t = sm.heading(axis, on)
    right, o = np.array([t[1], -t[0]]), np.array(on.coords[0])
    # a divided road's carriageway: only its own half of the space between the two
    cut = LineString([o - min(half, roads.mate_gap(k, on) / 2) * right, o + half * right])
    out = []
    for n in tree.query(cut, predicate="intersects"):
        s = lines[n]["line"]
        for hit in shapely.get_parts(cut.intersection(s)):
            if hug and lines[n]["yellow"] and roads.median.contains(hit):
                continue
            d = direction(s, s.project(hit))
            if hit.geom_type == "Point" and abs(float(d @ t)) > 0.9:
                d = d if float(d @ t) > 0 else -d
                got = (float((np.array(hit.coords[0]) - o) @ right), lines[n]["yellow"], float(d @ right) / float(d @ t))
                out.append((*got, n) if index else got)
    return out


def joint_faults(roads: Roads, lines: list[dict]) -> int:
    """Joints where a line seen in the cross-sections on one side is missing from those on the other, within
    JOINT_SHIFT_M sideways: it stops or jumps at the joint. Cross-sections every metre see every dash at least once."""
    tree = STRtree([s["line"] for s in lines])
    bad = 0
    for p, i, j in roads.joints:
        hug = roads.median.dwithin(Point(p), JOINT_WINDOW_M)  # a median here: its yellow edge lines part round it
        t, _, _ = roads.frame(i, Point(p))
        half = roads.ways[i]["width"] / 2 + 1
        # each line carried along its own heading to the joint: a taper's lines meet there, a jump's do not
        sides = [[(off - slope * sign * d, yellow, d) for d in np.arange(1.0, JOINT_WINDOW_M, 1.0)
                  for off, yellow, slope in cross_section(roads, (i, j), p + sign * d * t, half, tree, lines, hug)]
                 for sign in (-1, 1)]
        if not sides[0] or not sides[1]:
            continue  # the road ends or leaves the tile here
        lone = [o for a, b in (sides, sides[::-1]) for o, y, d in a
                # a white line may leave a yellow one there: a turn bay's line opening off it
                if not any(abs(o - o2) < JOINT_SHIFT_M + JOINT_DRIFT * (d + d2) and (y == y2 or not y) for o2, y2, d2 in b)]
        bad += bool(lone)
        if lone:
            WHERE.append(("joint", *p))
    return bad


def short_gap(stops: shapely.Geometry, axis: LineString, a: float) -> bool:
    """Whether the station a metres along the axis lies between two stops (mouths, crosswalks) closer than the
    shortest yellow the paint draws (street_corridors.MIN_YELLOW_M), where a centre line is left out on purpose."""
    steps = np.arange(-sc.MIN_YELLOW_M, sc.MIN_YELLOW_M + 1e-6, 0.5)
    at = np.clip(a + steps, 0, axis.length)
    pts = shapely.points(np.array([axis.interpolate(d).coords[0] for d in at]))
    hit = shapely.contains(stops, pts)
    behind, ahead = steps[(steps < 0) & hit], steps[(steps > 0) & hit]
    return bool(len(behind) and len(ahead) and ahead.min() - behind.max() < sc.MIN_YELLOW_M)


def opposed_faults(roads: Roads, lines: list[dict], walks: shapely.Geometry | None = None) -> int:
    """Stations along the roads with traffic both ways across them and neither a yellow line nor a median between.
    walks: the crosswalks the paint draws at junctions; a centre line stops at those as at mapped ones."""
    yellow = [s["line"] for s in lines if s["yellow"]]
    if walks is not None:
        shapely.prepare(walks)
    ytree = STRtree(yellow) if yellow else None
    stops = roads.mouth if walks is None else shapely.union_all([roads.mouth, walks])
    shapely.prepare(stops)
    bad = 0
    for i, w in enumerate(roads.ways):
        half = w["width"] / 2
        for a in np.arange(STATION_M / 2, w["axis"].length, STATION_M):
            p = w["axis"].interpolate(a)
            # lines stop at every street's mouth; and only the tile's drawn streets are judged
            if roads.near_junction.contains(p) or roads.mouth.contains(p) or not roads.inside.contains(p) or not roads.asphalt.contains(p):
                continue
            if (walks is not None and walks.contains(p)) or short_gap(stops, w["axis"], a):
                continue
            if w["one_way"]:
                t = sm.heading(w["axis"], p)
                mates = [o for o in roads.ways if o is not w and o["one_way"] and o["name"] == w["name"] and o["axis"].distance(p) < sc.PAIR_M]
                ends = [q for q in (shapely.ops.nearest_points(p, o["axis"])[1] for o in mates)]
                ends = [q for q, o in zip(ends, mates) if float(sm.heading(o["axis"], q) @ t) < -0.7]  # the other carriageway runs the other way
                if not ends:
                    continue
                q = min(ends, key=p.distance)
                between = LineString([p, q])
                if not roads.asphalt.contains(between):
                    continue  # a median
            else:
                _, right, _ = roads.frame(i, p)
                c = np.array(p.coords[0])
                between = LineString([c - half * right, c + half * right])
            if ytree is None or not len(ytree.query(between, predicate="intersects")):
                bad += 1
                WHERE.append(("opposed", *p.coords[0]))
    return bad


def is_dash(s: dict) -> bool:
    return s["line"].length <= sm.DASH_M + 0.2


def overlaid_faults(lines: list[dict]) -> int:
    """White dashes with a solid line running alongside them within OVERLAID_M."""
    solid = [s for s in lines if not is_dash(s) and s["line"].length >= SOLID_M]
    if not solid:
        return 0
    tree, bad = STRtree([s["line"] for s in solid]), 0
    for s in lines:
        if s["yellow"] or not is_dash(s):
            continue
        mid = s["line"].interpolate(0.5, normalized=True)
        d = direction(s["line"], s["line"].length / 2)
        for j in tree.query(mid, predicate="dwithin", distance=OVERLAID_M):
            o = solid[j]["line"]
            if abs(float(d @ direction(o, o.project(mid)))) > np.cos(np.radians(PARALLEL_DEG)):
                bad += 1
                WHERE.append(("overlaid", *mid.coords[0]))
                break
    return bad


def expected_lanes(w: dict) -> dict[int, int] | None:
    """The through lanes each way the way's own tags give (1: along it, -1: against it); None where they do not say
    clearly (an odd count with no split mapped)."""
    measured = street_measured.lanes_at(w["name"], np.array(w["axis"].interpolate(0.5, normalized=True).coords))[0] \
        if "name" in w and "axis" in w else np.nan
    if not np.isnan(measured):  # counted on the aerial where the tags are short of it
        return {1: int(measured)} if w["one_way"] else {1: int(measured), -1: int(measured)}
    if w["one_way"]:
        n, left, right = w["dirs"][1]
        return {1: max(n - left - right, 1)} if n else None
    if any(w["dirs"][k][0] for k in (1, -1)):
        return {k: max(w["dirs"][k][0] - w["dirs"][k][1] - w["dirs"][k][2], 1) for k in (1, -1)} if all(w["dirs"][k][0] for k in (1, -1)) else None
    n = w["lanes"] - (1 if w["centre"] else 0)
    if not w["lanes"]:
        return {1: 1, -1: 1}
    return {1: n // 2, -1: n // 2} if n % 2 == 0 and n > 0 else None


def merged(offsets: list[float], apart: float = 0.8) -> list[float]:
    """One offset for each line: offsets nearer than apart, the same line seen at several points, as one."""
    out: list[float] = []
    for o in sorted(offsets):
        if not out or o - out[-1] > apart:
            out.append(o)
    return out


def pattern_faults(roads: Roads, lines: list[dict]) -> int:
    """Stations where the broken white lines either side of the yellow line do not number the mapped lanes less one."""
    tree, bad = STRtree([s["line"] for s in lines]), 0
    for i, w in enumerate(roads.ways):
        want = expected_lanes(w)
        if want is None or w["axis"].length < sc.THROUGH_M:
            continue
        half = w["width"] / 2 + 1
        for a in np.arange(STATION_M / 2, w["axis"].length, STATION_M):
            p = w["axis"].interpolate(a)
            if roads.near_junction.contains(p) or roads.near_mouth.contains(p) or not roads.inside.contains(p) or not roads.asphalt.contains(p):
                continue
            t, _, _ = roads.frame(i, p)
            seen = sorted({(off, yellow, is_dash(lines[n])) for d in np.arange(-6.0, 6.5, 1.0)
                           for off, yellow, _, n in cross_section(roads, (i, i), np.array(p.coords[0]) + d * t, half, tree, lines, index=True)})
            yellow = [o for o, y, _ in seen if y]
            if not w["one_way"] and not yellow:
                continue  # no centre line at all: opposed counts it
            mid = float(np.mean(yellow)) if yellow and not w["one_way"] else -np.inf
            dashes = merged([o for o, y, dash in seen if dash and not y])
            got = {1: len([o for o in dashes if o > mid]) + 1}
            if not w["one_way"]:
                got[-1] = len([o for o in dashes if o < mid]) + 1
            if got != want:
                bad += 1
                WHERE.append(("pattern", *p.coords[0]))
    return bad


def drawn(name: str) -> shapely.Geometry | None:
    """The tile's drawn asphalt, as built_red_ground lays it."""
    path = rg.OUT / f"{name}_streets.npz"
    if not path.exists():
        return None
    st = np.load(path)
    return shapely.union_all(shapely.polygons(st["road_v"][st["road_t"]][..., :2].astype(float))).buffer(0.05)


def check_tile(line, data: dict, paint: dict, asphalt: shapely.Geometry | None = None, box=None,
               beds: shapely.Geometry | None = None) -> dict[str, int]:
    roads = Roads(line, data, asphalt, box, beds)
    every = strips(paint)
    lines = [s for s in every if abs(s["width"] - sm.LINE_M) < 0.03]
    if not roads.ways or not lines:
        return dict.fromkeys(KINDS, 0)
    # a drawn crosswalk (its two lines, or a ladder's bars) and the road between, as far again either side
    drawn = [s["line"] for s in every if not s["yellow"] and min(abs(s["width"] - w) for w in (sm.WALK_LINE_M, sm.BAR_M)) < 0.03]
    walks = shapely.union_all([g.buffer(sm.WALK_M) for g in drawn]) if drawn else None
    return {**line_faults(roads, lines), "joint": joint_faults(roads, lines), "opposed": opposed_faults(roads, lines, walks),
            "overlaid": overlaid_faults(lines), "pattern": pattern_faults(roads, lines)}


def self_check() -> None:
    """Two quads that share an edge make one strip; a separate quad makes another."""
    v = np.array([[0, 0], [1, 0], [1, .15], [0, .15], [2, 0], [2, .15], [5, 5], [6, 5], [6, 5.15], [5, 5.15]], float)
    got = strips({"verts": v, "faces": np.array([[0, 1, 2, 3], [1, 4, 5, 2], [6, 7, 8, 9]]), "yellow": np.array([0, 0, 1], bool)})
    assert [round(s["line"].length, 2) for s in got] == [2.0, 1.0] and [s["yellow"] for s in got] == [False, True], got
    assert abs(got[0]["width"] - 0.15) < 1e-6
    # a road whose two ways meet at x 0 beside a planted median that widens there. Its yellow edge lines
    # part round the median and are not judged; a white line that jumps sideways beside it is.
    roads = Roads.__new__(Roads)
    roads.ways = [{"axis": LineString([(-40, 0), (0, 0)]), "kind": "primary", "width": sc.STREET_W["primary"], "one_way": False, "name": "A"},
                  {"axis": LineString([(0, 0), (40, 0)]), "kind": "primary", "width": sc.STREET_W["primary"], "one_way": False, "name": "A"}]
    roads.joints = [(np.array([0.0, 0.0]), 0, 1)]
    roads.median = shapely.union(shapely.box(-40, -1, 0, 1), shapely.box(0, -2, 40, 2)).buffer(MEDIAN_HUG_M)
    edges = [LineString([(-40, k * 1.5), (0, k * 1.5)]) for k in (1, -1)] + [LineString([(0, k * 2.5), (40, k * 2.5)]) for k in (1, -1)]
    white = [LineString([(-40, 5.0), (0, 5.0)]), LineString([(0, 5.0), (40, 5.0)])]
    yellow_only = [{"line": g, "yellow": True} for g in edges]
    assert joint_faults(roads, yellow_only + [{"line": g, "yellow": False} for g in white]) == 0, "yellow parting round a median"
    jump = [LineString([(-40, 5.0), (0, 5.0)]), LineString([(0, 7.5), (40, 7.5)])]  # past any taper's drift
    assert joint_faults(roads, yellow_only + [{"line": g, "yellow": False} for g in jump]) == 1, "a white line jumping beside it"
    # what the tags say each way, and none where an odd count leaves it open
    def way(**k):
        return {"one_way": False, "lanes": 0, "centre": False, "dirs": {1: (0, 0, 0), -1: (0, 0, 0)}, **k}
    assert expected_lanes(way()) == {1: 1, -1: 1} and expected_lanes(way(lanes=4)) == {1: 2, -1: 2}
    assert expected_lanes(way(lanes=3)) is None and expected_lanes(way(lanes=3, centre=True)) == {1: 1, -1: 1}
    assert expected_lanes(way(lanes=3, dirs={1: (1, 0, 0), -1: (2, 0, 1)})) == {1: 1, -1: 1}
    assert merged([0.0, 0.3, 0.5, 3.6, 3.9]) == [0.0, 3.6]
    dash = {"line": LineString([(0, 1.0), (3, 1.0)]), "yellow": False}
    assert overlaid_faults([dash, {"line": LineString([(-10, 0), (20, 0)]), "yellow": False}]) == 1, "a dash beside a solid line"
    assert overlaid_faults([dash, {"line": LineString([(-10, 4.6), (20, 4.6)]), "yellow": False}]) == 0, "a lane apart"
    WHERE.clear()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("tiles", nargs="*")
    ap.add_argument("--paint", action="append", default=[], help="tile=/abs/paint.npz: check this paint for that tile")
    ap.add_argument("--json")
    args = ap.parse_args()
    self_check()
    staged = dict(p.split("=", 1) for p in args.paint)
    names = args.tiles or sorted(p.name[:-len("_paint.npz")] for p in rg.OUT.glob("near_s*_paint.npz"))
    line = rg.Line()
    table = {}
    for name in names:
        cache = oa.CACHE / f"ground_{name}.json"
        if not cache.exists():
            continue
        paint = dict(np.load(staged.get(name, rg.OUT / f"{name}_paint.npz")))
        table[name] = check_tile(line, json.loads(cache.read_text()), paint, drawn(name), np.load(rg.OUT / f"{name}.npz")["box"],
                                 sm.planted(name))
        print(name, table[name], flush=True)
    total = {k: sum(r[k] for r in table.values()) for k in KINDS}
    print("all tiles", total)
    if args.json:
        Path(args.json).write_text(json.dumps({"total": total, "tiles": table, "where": WHERE}, indent=1))


if __name__ == "__main__":
    main()
