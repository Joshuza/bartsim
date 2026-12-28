"""The paint on the streets beside the Red Line, as thin strips for Blender to lay on the ground.

The near ground tiles are painted at 0.6 m a pixel (pipeline/open_air_ground.py), and lane lines are
0.15 m wide: drawn into that picture they came out as rows of white blocks. Here each line,
dash and crosswalk bar is its own quad, in the track's frame, and blender/build_red_ground.py lays
them on the tile's ground. Where they go is OpenStreetMap's (the tiles' cached street data): the
streets with their lane counts, and the crossings people have mapped with the kind of paint they carry.
The centre, lane and edge lines, stop lines and junction crosswalks are laid out a whole road at a time by
pipeline/street_corridors.py, inside the asphalt street_surfaces.py drew.

Sizes are the California MUTCD's (2014 edition, part 3): normal lines 4 to 6 in wide, a double yellow
centre line on two-way streets, lane lines of 10 ft dashes with 30 ft gaps, and crosswalk bars 12 to
24 in wide, 12 to 60 in apart. Residential streets carry no centre line, as most in San Francisco and
the East Bay don't.

  tools/lidar/.venv/bin/python pipeline/street_markings.py --check
  tools/lidar/.venv/bin/python pipeline/street_markings.py            (every near tile, about a minute)
then blender/build_red_ground.py.

Reads  data/red_line/ground/tiles.json, <near tile>.npz (its box) and <near tile>_streets.npz (the asphalt),
       data/open_air/cache/ground_<tile>.json.
Writes data/red_line/ground/<near tile>_paint.npz: verts (n, 2), faces (m, 4) and yellow (m,) bool. Before San Bruno station
       (san_bruno_huntington.py) colour (m,), 0 white, 1 yellow, 2 red, stands for yellow, and up (n,) is metres over the asphalt.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

import numpy as np
import shapely
from shapely.geometry import LineString, box as rectangle
from shapely.ops import unary_union
from shapely.strtree import STRtree

import open_air_data as oa
import street_measured
import underpass_ground
import red_line_ground as rg
import san_bruno_huntington as huntington
import san_bruno_street  # in blender/ (red_line_ground puts it on the path)
from open_air_ground import STREET_W, airfield, as_it_lies, lifted, trenches
from street_surfaces import BAY_DEPTH_M, BAY_M, bays, driveways, is_lot, slanted_bays, ways_of

CENTRE_ON = {"trunk", "primary", "secondary", "tertiary"}
EDGE_ON = {"trunk", "primary", "secondary"}
LINE_M, DOUBLE_GAP_M, DASH_M, GAP_M = 0.15, 0.10, 3.05, 9.15
BAR_M, BAR_GAP_M, WALK_M, WALK_LINE_M = 0.5, 0.65, 3.0, 0.3
BAY_LINE_M = 0.1  # 4 in
TAXI_LINE_M = 0.3  # 12 in (FAA AC 150/5340-1M)
EDGE_IN_M = 0.5  # an edge line stands this far inside the asphalt
MEDIAN_YELLOW_NEAR_M = 3.0  # a planted median whose edge comes this close to yellow paint divides two directions
MEDIAN_YELLOW_SAME_M = 0.8  # its yellow edge line is left out where yellow already runs this close
SCRAP_RING_M = 20.0  # an edge line closed round less than this lies round a scrap of asphalt, not a kerb
LONE_EDGE_M = 20.0  # an edge line shorter than this, with no other line within LONE_JOIN_M of either end, is left out
LONE_JOIN_M = 3.0
# a road's own yellow shorter than this that runs mostly within MEDIAN_BESIDE_M of a median's edge line is left out: where
# the median's outline steps away from the lanes it stood beside the median's yellow as a second line, then ended
# (San Pablo Avenue at 10252,20970 and 10353,20789)
MEDIAN_STUB_M, MEDIAN_BESIDE_M, MEDIAN_STUB_SHARE = 25.0, 1.5, 0.8
LANE_M = 3.5  # ASSUMED: a lane's width, to keep a one-way street's lines to its mapped lanes
STOP_SHORT_M = 1.2  # lines end this far from a crosswalk
CLEAR_M = 0.05  # and a yellow this far clear of a stop bar or a junction's crosswalk line, so the two never lie in one plane
BESIDE_M = 1.5  # a white under a yellow for this long runs beside it; shorter, it crosses it, and stays whole (near_s-1000)
STEP_M = 4.0  # strips are cut this often, so they follow the ground
DASH_LEAST_M = 1.5  # a dash cut shorter than half its length, at a crossing or a street's end, is left out
DASH_PHASE = rg.OUT / "dash_phase.json"  # each major road's way's place in the dashes' rhythm (street_corridors.phase_table)
PHASE_NEAR_M = 15.0  # a lane line takes its dashes' rhythm from the road whose middle runs this near it
PHASE_COS = float(np.cos(np.radians(25.0)))  # and at no more than this to it
PHASE_STEP_M = 0.25  # the line is followed in steps this long to find its place in the rhythm
CROSSING_DEG = 30.0  # streets meeting at less than this run on into each other and keep their lines
WALK_REACH_M = 8.0  # a crossing is drawn on past its mapped ends this far, to the kerb
# OpenStreetMap's crossing nodes over the near tiles, fetched by pipeline/fetch_crossing_nodes.py; the ground
# fetch (open_air_ground) takes ways only
CROSSING_NODES = oa.CACHE / "crossing_nodes.json"
_CROSSING_NODES: dict | None = None
KEPT_PAINT = rg.OUT / "kept_paint.json"  # today's paint kept round each street_measured.KEPT place
_KEPT_PAINT: dict | None = None
NODE_WAY_NEAR_M = 3.0  # a crossing node this near a mapped crossing way is that crossing
SEEN_NODE_M = 6.0      # a walk read off the aerial with a marked node this near is the map's
SEEN_ROAD_M = 12.0     # the street a walk read off the aerial crosses runs this near its middle
# crossing:markings values drawn as bars along the walk, as two lines across the street, or not at all.
LINES, NONE = ("lines", "transverse"), ("no", "surface", "dashes", "dots")


def ribbon(line: LineString, width: float) -> tuple[np.ndarray, np.ndarray]:
    """The line as quads `width` wide: (vertices, faces)."""
    xy = shapely.get_coordinates(shapely.segmentize(line.simplify(0.02), STEP_M))
    seg = np.diff(xy, axis=0)
    n = np.column_stack([-seg[:, 1], seg[:, 0]]) / np.maximum(np.linalg.norm(seg, axis=1, keepdims=True), 1e-6)
    joint = np.vstack([n[:1], n[:-1] + n[1:], n[-1:]])
    joint /= np.maximum(np.linalg.norm(joint, axis=1, keepdims=True), 0.5)
    verts = np.stack([xy - joint * width / 2, xy + joint * width / 2], axis=1).reshape(-1, 2)
    k = np.arange(len(seg)) * 2
    return verts, np.column_stack([k, k + 2, k + 3, k + 1])


def pieces(geometry) -> list[LineString]:
    return [g for g in shapely.get_parts(geometry) if g.geom_type == "LineString" and g.length > 0.3]


def heading(line: LineString, at: shapely.Point) -> np.ndarray:
    d = line.project(at)
    a, b = line.interpolate(max(d - 2, 0)), line.interpolate(min(d + 2, line.length))
    v = np.array([b.x - a.x, b.y - a.y])
    return v / max(np.linalg.norm(v), 1e-6)


def marked_lanes(tags: dict) -> tuple[bool, int, float]:
    """Whether a street is one-way, its mapped lanes (0: not mapped), and how far from its middle the paint reaches.
    street_traffic.py drives its cars between the same lines."""
    one_way = tags.get("oneway", "no") in ("yes", "1", "-1")
    lanes = int(tags["lanes"]) if str(tags.get("lanes", "")).isdigit() else 0
    half = (tags.get("drawn_m") or STREET_W[tags["highway"]]) / 2  # drawn_m: street_surfaces.drawn_widths
    return one_way, lanes, min(half - EDGE_IN_M, (lanes or 2) * LANE_M / 2) if one_way else half - EDGE_IN_M


def streets_of(line: rg.Line, data: dict) -> list[dict]:
    out = []
    for e in map(as_it_lies, data["elements"]):
        tags = e.get("tags", {})
        kind = tags.get("highway")
        if e["type"] != "way" or kind not in STREET_W or kind == "service" or lifted(tags) or len(e.get("geometry", [])) < 2:
            continue
        axis = LineString(oa.way_xy(line, e["geometry"]))
        if axis.length < 1:
            continue
        one_way, lanes, marked = marked_lanes(tags)
        out.append({"axis": axis, "kind": kind.replace("_link", ""), "slip": kind.endswith("_link"), "one_way": one_way, "lanes": lanes, "marked": marked,
                    "area": axis.buffer(STREET_W[kind] / 2, cap_style="flat")})
    return out


def crossing_paint(tags: dict) -> str:
    """How a crossing's tags say it is painted: its crossing:markings, or, untagged, none where crossing says unmarked
    (or says nothing), and plain paint ('yes') otherwise."""
    return tags.get("crossing:markings", "no" if tags.get("crossing") in (None, "unmarked", "no") else "yes")


def walks_of(line: rg.Line, data: dict) -> list[tuple[LineString, str]]:
    """Crossings with paint: their path and how they are drawn, 'bars' or 'lines'. Mapped as footway or cycleway ways;
    mapped only as a node on the road (most of OpenStreetMap's), drawn square to the road there; and those
    street_measured.SEEN_WALKS reads off the aerial where the map has no marked crossing."""
    out = []
    for e in data["elements"]:
        tags = e.get("tags", {})
        if e["type"] != "way" or "crossing" not in (tags.get("footway"), tags.get("cycleway")) or len(e.get("geometry", [])) < 2:
            continue
        paint = crossing_paint(tags)
        if e.get("id") in street_measured.LADDERS and "crossing:markings" not in tags:
            paint = "ladder"  # untagged, but the aerial shows bars
        if not paint.startswith(NONE):
            out.append((LineString(oa.way_xy(line, e["geometry"])), "lines" if paint.startswith(LINES) else "bars"))
    nodes = node_walks(line, data, [p for p, _ in out])
    seen = [(LineString(p), w.style) for w in street_measured.SEEN_WALKS for p in w.paths]
    for p, style, marked in nodes:
        read = [s for q, s in seen if q.distance(p) < SEEN_NODE_M]
        if marked:
            out.append((p, read[0] if read else style))  # where the aerial shows the paint, its style wins over the tags'
    for q, style in seen:
        if not any(m and p.distance(q) < SEEN_NODE_M for p, _, m in nodes):
            out.append((square_to_road(q, data, line), style))  # the map has no marked crossing here (an unmarked node gives way to the aerial)
    return out


def crossing_nodes() -> dict:
    """OpenStreetMap's crossing nodes by id (CROSSING_NODES): their tags, or {} when that file is not there."""
    global _CROSSING_NODES
    if _CROSSING_NODES is None:
        got = json.loads(CROSSING_NODES.read_text())["elements"] if CROSSING_NODES.exists() else []
        _CROSSING_NODES = {e["id"]: e.get("tags", {}) for e in got if e["type"] == "node"}
    return _CROSSING_NODES


def roads_with_nodes(line: rg.Line, data: dict) -> Iterator[tuple[dict, np.ndarray]]:
    """The tile's street ways that cross paint can lie on, with their points."""
    for e in map(as_it_lies, data["elements"]):
        tags = e.get("tags", {})
        if e["type"] == "way" and tags.get("highway") in STREET_W and tags["highway"] != "service" and not lifted(tags) \
                and len(e.get("geometry", [])) >= 2:
            yield e, np.asarray(oa.way_xy(line, e["geometry"]))


def node_walks(line: rg.Line, data: dict, ways: list[LineString]) -> list[tuple[LineString, str, bool]]:
    """Each crossing node on one of the tile's streets, that no mapped crossing way already draws: a path across the
    street, square to it at the node and as long as the street is wide (walk_paint draws it on to the kerbs), its style,
    and whether it is painted at all."""
    nodes = crossing_nodes()
    if not nodes:
        return []
    on_ways = {n for e in data["elements"] if e["type"] == "way" for n in e.get("nodes", [])
               if "crossing" in (e.get("tags", {}).get("footway"), e.get("tags", {}).get("cycleway"))}
    out, done = [], set()
    for e, xy in sorted(roads_with_nodes(line, data), key=lambda r: -STREET_W[r[0]["tags"]["highway"]]):  # widest first
        width = STREET_W[e["tags"]["highway"]]
        for k, nid in enumerate(e.get("nodes", [])):
            tags = nodes.get(nid)
            if tags is None or nid in on_ways or nid in done or k >= len(xy):
                continue
            u = xy[min(k + 1, len(xy) - 1)] - xy[max(k - 1, 0)]
            u = u / max(float(np.hypot(*u)), 1e-9)
            across = np.array([-u[1], u[0]]) * width / 2
            path = LineString([xy[k] - across, xy[k] + across])
            if any(path.distance(w) < NODE_WAY_NEAR_M for w in ways) or any(path.intersects(q) for q, _, _ in out):
                continue  # drawn by a mapped way already, or a second node where two roads merge (West Street into MLK)
            done.add(nid)
            paint = crossing_paint(tags)
            out.append((path, "lines" if paint.startswith(LINES) else "bars", not paint.startswith(NONE)))
    return out


def square_to_road(path: LineString, data: dict, line: rg.Line) -> LineString:
    """A walk read off the aerial, turned square to the street it crosses (the one nearest its middle that runs most
    across it) about its middle, its length kept: read on the photo's grid, they lay square to the map's axes."""
    mid = path.interpolate(0.5, normalized=True)
    xy = shapely.get_coordinates(path)
    u = (xy[-1] - xy[0]) / max(path.length, 1e-9)
    best = None
    for _, pts in roads_with_nodes(line, data):
        road = LineString(pts)
        d = road.distance(mid)
        if d > SEEN_ROAD_M:
            continue
        v = heading(road, road.interpolate(road.project(mid)))
        if best is None or abs(float(u @ v)) < best[0] - 0.2 or (abs(float(u @ v)) < best[0] + 0.2 and d < best[1]):
            best = (abs(float(u @ v)), d, v)
    if best is None:
        return path
    v = best[2]
    n = np.array([-v[1], v[0]]) * (1 if float(np.array([-v[1], v[0]]) @ u) >= 0 else -1) * path.length / 2
    return LineString([(mid.x - n[0], mid.y - n[1]), (mid.x + n[0], mid.y + n[1])])


class PhaseField:
    """The dashes' rhythm over one tile: for each major road's chain, its middle line and, at every sample, the place in the
    rhythm that street_corridors.Chain.phase gives it."""

    def __init__(self, chains: list, table: dict) -> None:
        self.lines, self.arcs, self.phases = [], [], []
        for c in chains:
            if c.line is None or len(c.xy) < 2:
                continue
            self.lines.append(c.line)
            self.arcs.append(np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(c.xy, axis=0).T))]))
            self.phases.append(c.phase(table))
        self.tree = STRtree(self.lines) if self.lines else None

    def along(self, p: LineString) -> tuple[np.ndarray, np.ndarray] | None:
        """(metres along p, its place in the rhythm there) every PHASE_STEP_M, from the road it runs beside; None if none."""
        if self.tree is None:
            return None
        mid = p.interpolate(0.5, normalized=True)
        xy = shapely.get_coordinates(p)
        u = xy[-1] - xy[0]
        u /= max(float(np.hypot(*u)), 1e-9)
        best = None
        for i in self.tree.query(mid.buffer(PHASE_NEAR_M)):
            road = self.lines[i]
            t = road.project(mid)
            a, b = road.interpolate(max(t - 1.0, 0.0)), road.interpolate(min(t + 1.0, road.length))
            v = np.array([b.x - a.x, b.y - a.y])
            v /= max(float(np.hypot(*v)), 1e-9)
            d = road.distance(mid)
            if abs(float(u @ v)) >= PHASE_COS and d <= PHASE_NEAR_M and (best is None or d < best[0]):
                best = (d, i)
        if best is None:
            return None
        i = best[1]
        at = np.linspace(0.0, p.length, max(int(np.ceil(p.length / PHASE_STEP_M)), 1) + 1)
        t = shapely.line_locate_point(self.lines[i], shapely.line_interpolate_point(p, at))
        return at, np.interp(t, self.arcs[i], self.phases[i])


FIELD: PhaseField | None = None  # the rhythm of the tile being painted (paint sets it), or None: the old rule


def phase_table() -> dict:
    """street_corridors.phase_table as DASH_PHASE holds it, or {} before it is made."""
    if not DASH_PHASE.exists():
        return {}
    return {int(k): (float(v[0]), int(v[1])) for k, v in json.loads(DASH_PHASE.read_text()).items()}


def world_dash_spans(at: np.ndarray, phase: np.ndarray, length: float) -> list[tuple[float, float]] | None:
    """Dashes of a line by its place in the rhythm (phase, metres, at the points at along it): each covers the first DASH_M of
    every DASH_M + GAP_M. Where the road's rhythm starts again (a joint of two of its ways) the line is taken in parts: read
    as one, the place ran from 1,350 m back to 2 m along 155 m of Martin Luther King Junior Way (14800,10949), which drew
    one dash 85 m long and then none. None where the place hardly moves along the line anywhere, which then does
    not run along its road."""
    period, out, along = DASH_M + GAP_M, [], False
    cuts = np.flatnonzero(np.abs(np.diff(phase)) > 2 * np.diff(at) + PHASE_JUMP_M) + 1
    for a_, p_ in zip(np.split(at, cuts), np.split(phase, cuts)):
        if len(a_) < 2:
            continue
        if p_[-1] < p_[0]:
            p_ = -p_
        if p_[-1] - p_[0] < 0.5 * (a_[-1] - a_[0]):
            continue
        along = True
        p_ = np.maximum.accumulate(p_)
        lo, hi = (0.0 if a_[0] == at[0] else float(a_[0])), (length if a_[-1] == at[-1] else float(a_[-1]))
        for k in range(int(np.floor(p_[0] / period)) - 1, int(np.ceil(p_[-1] / period)) + 1):
            a, b = np.interp([k * period, k * period + DASH_M], p_, a_, left=lo, right=hi)
            if b - a >= DASH_LEAST_M:
                out.append((float(a), float(b)))
    return out if along else None


def dash_spans(p: LineString) -> list[tuple[float, float]]:
    """(start, end) along p of its dashes. Their rhythm is the road's, not the piece's: where FIELD holds the road p runs
    along, a dash covers the first DASH_M of every DASH_M + GAP_M of the road's own length, counted line-wide
    (street_corridors.phase_table), so every lane of a road is in step and the dashes keep their spacing through every
    joint and tile seam. The rule before, measured along one heading per piece from the frame's origin 15 km off, turned
    0.01 degrees of heading into 3 m of the rhythm: neighbouring lanes stood out of step, and on a curve each piece
    started its own. Without FIELD: along one heading per street direction (u), from the frame's origin. Each way
    began its own dashes at its start, so where a street is mapped as several ways the dashes either side of a joint stood
    up to 20 m apart, or left a stub. Stubs under DASH_LEAST_M are left out."""
    if FIELD is not None and (got := FIELD.along(p)) is not None and (spans := world_dash_spans(*got, p.length)) is not None:
        return spans
    period, xy = DASH_M + GAP_M, shapely.get_coordinates(p)
    d = xy[1] - xy[0]
    d /= max(float(np.hypot(*d)), 1e-9)
    u = d if (d[0], d[1]) > (0.0, 0.0) else -d  # the same heading whichever way the street was mapped
    sign, x0 = (1.0 if d @ u > 0 else -1.0), float(xy[0] @ u)
    lo_x, hi_x = sorted((x0, x0 + sign * p.length))
    out = []
    for k in range(int(np.floor(lo_x / period)) - 1, int(np.ceil(hi_x / period)) + 1):
        a, b = sorted((sign * (k * period - x0), sign * (k * period + DASH_M - x0)))
        a, b = max(a, 0.0), min(b, p.length)
        if b - a >= DASH_LEAST_M:
            out.append((a, b))
    return sorted(out)


def walk_paint(streets: list[dict], walks: list[tuple[LineString, str]]) -> list[tuple[LineString, float, bool]]:
    """Each crossing's paint where its path lies on asphalt."""
    out = []
    areas = [s["area"] for s in streets]
    tree = STRtree(areas)
    bands = [path.buffer(WALK_M / 2) for path, _ in walks]
    tree_walks = STRtree(bands)
    bars_of: dict[int, list] = {}  # each crossing's bars, once drawn
    for i, (path, style) in enumerate(walks):
        under = [areas[j] for j in tree.query(path)]
        if not under:
            continue
        # OpenStreetMap's crossing often stops short of our kerb (our asphalt is the street's usual width), so the bars
        # stopped part way across: it is drawn on along its ends to the asphalt's edge.
        xy = shapely.get_coordinates(path)
        ends = [(xy[0], xy[0] - xy[1]), (xy[-1], xy[-1] - xy[-2])]
        reach = [e + d / max(np.linalg.norm(d), 1e-6) * WALK_REACH_M for e, d in ends]
        longer = LineString([reach[0], *xy, reach[1]])
        asphalt = unary_union(under).buffer(-0.3)
        # drawn on, it stops at the next crossing: at a corner it ran over that one's bars (San Jose Avenue at
        # Lakeview Avenue); its own mapped length stays whole
        near = [k for k in tree_walks.query(longer.buffer(WALK_M)) if k != i]
        others = unary_union([bands[k] for k in near])
        earlier = [q for k in near for q in bars_of.get(k, [])]
        mine = bars_of.setdefault(i, [])
        room = asphalt.difference(others.difference(path.buffer(0.01))) if not others.is_empty else asphalt
        for p in [q for q in pieces(longer.intersection(room)) if q.intersects(path) or q.distance(path) < 0.01]:
            if style == "lines":
                for side in (-1, 1):
                    out += [(q, WALK_LINE_M, False) for q in pieces(p.offset_curve(side * (WALK_M - WALK_LINE_M) / 2))]
                continue
            for a in np.arange(BAR_M / 2, p.length, BAR_M + BAR_GAP_M):
                c = p.interpolate(a)
                d = heading(p, c)
                across = np.array([-d[1], d[0]]) * WALK_M / 2
                bar = LineString([(c.x - across[0], c.y - across[1]), (c.x + across[0], c.y + across[1])])
                # where two ladders meet at a corner, the one drawn first keeps its bars (San Jose Avenue at
                # Farallones Street)
                if any(bar.distance(q) < BAR_M for q in earlier):
                    continue
                mine.append(bar)
                out.append((bar, BAR_M, False))
    return out


def bay_lines(line: rg.Line, data: dict, near: shapely.Geometry) -> list[tuple[LineString, float, bool]]:
    """The lines between the bays of the car parks on the tile (near: its window), where road_traffic.py parks its
    cars. Every car park the tile lays as asphalt has them: they once stopped DETAIL_M from the track,
    and the lots past it lay bare."""
    ways = ways_of(line, data)
    lots = [xy for tags, xy in ways if is_lot(tags, xy)]
    roads, out = driveways(ways), {}
    mapped = [bay for xy in lots if near.intersects(LineString(xy)) for bay in bays(xy, roads)]
    for p, u, v, _ in [*mapped, *slanted_bays(roads)]:
        for side in (-1, 1):
            a, b = (p + side * u * BAY_M / 2 + end * v * BAY_DEPTH_M / 2 for end in (-1, 1))
            out[tuple(np.round((a + b) / 2, 1))] = LineString([a, b])  # neighbours share a line
    return [(s, BAY_LINE_M, False) for s in out.values() if near.contains(s)]


def taxi_lines(line: rg.Line, box: np.ndarray) -> list[tuple[LineString, float, bool]]:
    """The yellow centre lines of SFO's taxiways inside the tile."""
    ways = [LineString(oa.way_xy(line, e["geometry"])) for e in airfield() if e["type"] == "way" and e["tags"]["aeroway"] == "taxiway"]
    return [(p, TAXI_LINE_M, True) for w in ways for p in pieces(w.intersection(rectangle(*box)))]


def traced_paint(window: shapely.Geometry) -> Iterator[tuple[np.ndarray, np.ndarray, np.ndarray, int]]:
    """(vertices, their height over the asphalt, quads, colour) of the paint before San Bruno station, as it was traced there."""
    for strip, width, colour in huntington.painted():
        for p in pieces(strip.intersection(window)):
            v, f = ribbon(p, width)
            yield v, np.zeros(len(v)), f, colour
    for quad in huntington.arrows():
        if window.contains(shapely.Point(quad.mean(0))):
            yield quad, np.zeros(4), np.array([[0, 1, 2, 3]]), huntington.WHITE
    v, up, f = huntington.red_kerb()
    yield v, up, f[shapely.contains_xy(window, *v[f].mean(1).T)], huntington.RED


NOSE_SIDE_M = 6.0   # a median edge line shorter than this
NOSE_GAP_M = 0.5    # and no road's yellow this near is a nose's side, not a median's edge
NOSE_SIDES: list = []  # the nose sides the layouts of the tile being painted found, taken out once the layouts are picked


def nose_sides(edges: list, roads: list) -> list:
    """The median edge lines that are only a nose's slanted side: shorter than NOSE_SIDE_M and away from every road
    yellow, which passes clear of them (7th Street under the West Oakland viaduct, 12141 7655)."""
    yellow = shapely.union_all([p for p, _, y in roads if y])
    return [e for e in edges if e[0].length < NOSE_SIDE_M and yellow.distance(e[0]) > NOSE_GAP_M]


def bare_noses(roads: list) -> list:
    """The paint without the yellow on the nose sides of NOSE_SIDES. Taken out after picked(), so that each layout is
    still judged with them: taken out of the layouts, a road's choice turned and drew a white line across a junction
    (-1497,-2540). The white kerb line stays off those sides, as the yellow took its place."""
    if not NOSE_SIDES:
        return roads
    sides = shapely.union_all(NOSE_SIDES).buffer(0.05)
    return [r for r in roads if not (r[2] and r[0].within(sides))]


def median_edges(roads: list, beds: shapely.Geometry | None, asphalt: shapely.Geometry | None,
                 meets: shapely.Geometry | None = None) -> list:
    """A yellow edge line all round each planted median that a road's yellow paint meets, where no yellow runs already.
    A median is not asphalt, so the double yellow over it is clipped away, which left a road with yellow on
    one side of its median only and gaps at the median's nose. Like the median's own yellow (alongside), it
    runs along the road and stops where the nose turns."""
    import street_corridors
    yellow = shapely.union_all([p for p, _, y in roads if y])
    meets = yellow if meets is None else meets  # the yellow a median must come near to take its edge line
    if beds is None or asphalt is None or meets.is_empty:
        return []
    inside, near = asphalt.buffer(-street_corridors.CLIP_IN_M), yellow.buffer(MEDIAN_YELLOW_SAME_M)
    guides = [g for p, _, y in roads if y for g in pieces(p)]
    out = []
    for bed in shapely.get_parts(beds):
        ring = bed.buffer(EDGE_IN_M).exterior
        if ring.distance(meets) > MEDIAN_YELLOW_NEAR_M:
            continue
        # only the bed's sides along the road: round a pointed nose the bare tip took a yellow loop (12903,7250)
        rim = ring.intersection(inside).difference(near)
        # with no yellow road in the tile to run along (meets from beyond it), the whole rim as before
        # rounded as a split centre line's paths are: the drawn bed is a polygon
        out += [(street_corridors.rounded(q), LINE_M, True) for q in (street_corridors.alongside(rim, guides, trim=False) if guides else pieces(rim))
                if q.length >= street_corridors.MIN_PIECE_M]
    return out


PICK_OWN_M = 12.0
DASH_TWIN_M = 1.0  # two dashes of different chains this near, alongside, lie on top of each other (undouble)
PHASE_JUMP_M = 2.0  # the rhythm moving this much more than the line between two samples starts again there
DASH_BEND_DEG = 20.0  # a dash turning more than this along its length is left out (bent_dash)
STRETCH_MEET_M = 3.0  # a road ending this near a chain meets it, and picked() starts a new stretch there
STRETCH_LEAST_M = 5.0  # no stretch shorter than this at a chain's end
PICK_TWIN_M = 2.5  # an old crosswalk line this near a new one, parallel, draws the same crosswalk twice  # a line or a fault this near a road's line is that road's
LAST_PICK: dict[str, int] = {"new": 0, "before": 0, "old": 0}  # how many roads of the last tile painted took each layout


def candidate(module, line: rg.Line, data: dict, walks: list, asphalt, beds, edge) -> list:
    """One layout's road lines, with the median edge lines that go with them. A median's yellow edge line stops at the
    crosswalks, as the lanes' lines do, and takes the place of a white edge line along the same kerb: with its measured
    width the asphalt of John Daly Boulevard ends at its median, and its kerb's white line lay on the median's yellow."""
    import street_corridors
    got = module.lines(line, data, walks, asphalt, edge) if module.__name__ == "street_corridors" else module.lines(line, data, walks, asphalt)
    every = shapely.union_all([p for p, _, y, _ in got if y])
    rims = None if beds is None else beds.buffer(EDGE_IN_M).boundary.buffer(MEDIAN_BESIDE_M)
    # no edge line closed round a scrap of asphalt: the old layouts lined one 8 m round at Adeline Street (14502,12670)
    # a yellow a median's nose joins is the line it carries on, so it stays however short (-2491,-5992)
    noses = shapely.union_all([r[0].boundary for r in got if r[3] == "nose"]).buffer(0.05)
    kept = [r for r in got if (r[3] == "nose" or r[0].intersects(noses) or not median_stub(r[:3], rims)) and not (r[3] == "edge" and r[0].is_ring and r[0].length < SCRAP_RING_M)]
    kept = [r for r in kept if not lone_edge(r, kept)]
    edges = median_edges([r[:3] for r in kept], beds, asphalt, every)
    NOSE_SIDES.extend(p for p, _, _ in nose_sides(edges, [r[:3] for r in kept]))
    least = street_corridors.MIN_PIECE_M
    if walks:  # no yellow runs through a crosswalk: the kerb's along a median came after the lanes' lines were cut there
        crossed = shapely.union_all([drawn_on(path).buffer(WALK_M / 2) for path, _ in walks])
        edges = [(q, w, y) for p, w, y in edges for q in pieces(p.difference(crossed)) if q.length >= least]
    if not edges:
        return [r[:3] for r in kept]
    taken = shapely.union_all([p for p, _, _ in edges]).buffer(MEDIAN_YELLOW_SAME_M)
    out = []
    for p, w, y, what in kept:
        if y or what != "edge" or not p.intersects(taken):
            out.append((p, w, y))
        else:
            out += [(q, w, y) for q in pieces(p.difference(taken)) if q.length >= least]
    return out + edges


def kept_paint() -> dict[str, list[tuple[LineString, float, bool]]]:
    """KEPT_PAINT's lines by place (street_measured.KEPT), or {} when that file is not there."""
    global _KEPT_PAINT
    if _KEPT_PAINT is None:
        got = json.loads(KEPT_PAINT.read_text()) if KEPT_PAINT.exists() else {}
        _KEPT_PAINT = {place: [(LineString(xy), w, y) for xy, w, y in rows] for place, rows in got.items()}
    return _KEPT_PAINT


def as_kept(roads: list, crossings: list, window: shapely.Geometry) -> tuple[list, list]:
    """The paint with each street_measured.KEPT place drawn as kept_paint() has it: the other lines cut away round it and the
    kept ones put in."""
    kept = kept_paint()
    for k in street_measured.KEPT:
        zone = shapely.Point(k.centre).buffer(k.radius)
        if k.place not in kept or not zone.intersects(window):
            continue
        cut = lambda strips: [(q, w, y) for p, w, y in strips for q in pieces(p.difference(zone))]  # noqa: E731
        roads, crossings = cut(roads) + kept[k.place], cut(crossings)
    return roads, crossings


def lone_edge(r: tuple, strips: list) -> bool:
    """A short edge line with nothing at either end: no other line within LONE_JOIN_M of its ends. One 12 m long
    stood alone on Adeline Street's west kerb (14488,12664)."""
    if r[3] != "edge" or r[0].length >= LONE_EDGE_M:
        return False
    ends = [shapely.Point(r[0].coords[0]), shapely.Point(r[0].coords[-1])]
    return not any(q is not r and any(q[0].distance(e) < LONE_JOIN_M for e in ends) for q in strips)


def drawn_on(path: LineString) -> LineString:
    """A crossing as walk_paint draws it: on past its mapped ends by WALK_REACH_M, to the kerb."""
    xy = shapely.get_coordinates(path)
    ends = [e + d / max(np.linalg.norm(d), 1e-6) * WALK_REACH_M for e, d in ((xy[0], xy[0] - xy[1]), (xy[-1], xy[-1] - xy[-2]))]
    return LineString([ends[0], *xy, ends[1]])


def median_stub(road: tuple, rims: shapely.Geometry | None) -> bool:
    """A short yellow of a road's own that runs beside a planted median's edge line for most of its length
    (MEDIAN_STUB_M); rims: the medians' edge lines, MEDIAN_BESIDE_M wide."""
    p, _, is_yellow = road
    if not is_yellow or rims is None or p.length >= MEDIAN_STUB_M:
        return False
    return p.intersection(rims).length >= MEDIAN_STUB_SHARE * p.length


def as_paint(strips: list, window: shapely.Geometry) -> dict[str, np.ndarray]:
    """Lines as the paint file holds them: one quad strip per piece inside the window."""
    verts, faces, yellow, n = [], [], [], 0
    for strip, width, is_yellow in strips:
        for p in pieces(strip.intersection(window)):
            v, f = ribbon(p, width)
            verts.append(v)
            faces.append(f + n)
            yellow.append(np.full(len(f), is_yellow))
            n += len(v)
    if not verts:
        return {"verts": np.zeros((0, 2)), "faces": np.zeros((0, 4), np.int32), "yellow": np.zeros(0, bool)}
    return {"verts": np.vstack(verts), "faces": np.vstack(faces).astype(np.int32), "yellow": np.concatenate(yellow)}


def picked(line: rg.Line, data: dict, walks: list, box: np.ndarray, window: shapely.Geometry, asphalt, beds, ground,
           crossings: list = ()) -> list:
    """Each road's lines from whichever layout paints it with fewer faults: the new one (street_corridors.py)
    where none of the paint check's counts on that road is worse than the others', then the new one without its HALFWAY
    changes where that is no worse than the old one (street_corridors_old.py), else the old one. Taken everywhere, the
    HALFWAY changes mended Macdonald Avenue but painted 26 counts worse on other tiles. A road is a
    whole chain, never cut in the middle; lines no road owns (crosswalks the junctions add, a median's edges) come with
    the new layout. Each layout is judged as it will be drawn, clear of the crossings' bars (clear_of_bars)."""
    import street_corridors
    import street_corridors_old
    import street_paint_check as pc
    edge = rectangle(*box) if ground is None else ground
    new = candidate(street_corridors, line, data, walks, asphalt, beds, edge)
    street_corridors.HALFWAY = False
    try:
        before = candidate(street_corridors, line, data, walks, asphalt, beds, edge)
    finally:
        street_corridors.HALFWAY = True
    old = candidate(street_corridors_old, line, data, walks, asphalt, beds, edge)
    chains = stretches([c for c in street_corridors.chains_of(street_corridors.ways_of(line, data))
                        if c.kind in street_corridors.MAJOR and c.line is not None],
                       [Stretch(e["tags"].get("name", ""), e["tags"]["highway"], LineString(xy)) for e, xy in roads_with_nodes(line, data)])
    if not chains:
        LAST_PICK.update(new=0, before=0, old=0)
        return new
    tree = STRtree([c.line for c in chains])

    def owner(g: shapely.Geometry) -> int:
        p = g.interpolate(0.5, normalized=True) if g.geom_type == "LineString" else g
        i = int(tree.nearest(p))
        return i if chains[i].line.distance(p) <= PICK_OWN_M else -1

    def faults(strips: list) -> Counter:
        pc.WHERE.clear()
        pc.check_tile(line, data, as_paint(clear_of_bars(strips, list(crossings)), window), asphalt, box, beds)
        return Counter((i, w[0]) for w in pc.WHERE if (i := owner(shapely.Point(w[1], w[2]))) >= 0)
    got_new, got_before, got_old = faults(new), faults(before), faults(old)
    kinds = {k for _, k in got_new | got_before | got_old}
    worse_in_none = lambda a, b, i: all(a[(i, k)] <= b[(i, k)] for k in kinds)  # noqa: E731
    total = lambda a, i: sum(a[(i, k)] for k in kinds)  # noqa: E731

    def no_worse(a: Counter, b: Counter, i: int) -> bool:
        """a no worse than b on stretch i: in no count, or, each worse in a different one, in fewer faults all told. Each
        worse in one kind, the old layout always won, and on Macdonald Avenue its lens at 7490,22067 beat the new
        layout's yellow easing out of the split at 7218,22065."""
        return worse_in_none(a, b, i) or (not worse_in_none(b, a, i) and total(a, i) <= total(b, i))
    as_before = {i for i in range(len(chains)) if no_worse(got_before, got_old, i)}
    better = {i for i in range(len(chains)) if no_worse(got_new, got_old, i) and (i not in as_before or no_worse(got_new, got_before, i))}
    # the stretches of one road side by side take the HALFWAY changes together or not at all: Carlson Boulevard's two
    # carriageways took one each, and their yellows did not meet, a fault none of the layouts had (near_s41000)
    for group in side_by_side(chains):
        if not group <= better:
            better -= group
    as_before -= better

    def owners(strips: list) -> list[int]:
        # a crosswalk's two lines go together: each is owned where the middle between it and its partner is
        walk = [r[0] for r in strips if r[1] == WALK_LINE_M]
        return [owner(r[0]) if r[1] != WALK_LINE_M else owner(middle(r[0], walk)) for r in strips]

    of_new, of_before, of_old = owners(new), owners(before), owners(old)

    def mix(better: set, as_before: set) -> list:
        kept = [r for r, i in zip(new, of_new) if i < 0 or i in better]
        kept += [r for r, i in zip(before, of_before) if i in as_before]
        walks_new = [r[0] for r in kept if r[1] == WALK_LINE_M]
        return kept + [r for r, i in zip(old, of_old) if i >= 0 and i not in better and i not in as_before
                       and not (r[1] == WALK_LINE_M and doubles(r[0], walks_new))]

    # Each layout was judged whole, and a fault where chains meet is counted on whichever of them is nearest, so the mix can
    # keep a fault that another chain's layout would mend: on Macdonald Avenue (near_s41500) a yellow jumped where three
    # chains meet, counted on one whose layouts all had it, and mended only by another's new layout. Every chain
    # within PICK_OWN_M of a fault in the mix tries its other two layouts; a move is kept when no count on the tile gets
    # worse and the total drops. One pass, in chain order.
    def by_kind(found: Counter) -> Counter:
        out = Counter()
        for (_, k), n in found.items():
            out[k] += n
        return out

    got = faults(mix(better, as_before))
    spots = [shapely.Point(w[1], w[2]) for w in pc.WHERE]
    seams = [i for i, c in enumerate(chains) if any(c.line.distance(p) <= PICK_OWN_M for p in spots)]
    for i in seams:
        for nb, ab in ((better | {i}, as_before - {i}), (better - {i}, as_before | {i}), (better - {i}, as_before - {i})):
            if (nb, ab) == (better, as_before):
                continue
            tried = faults(mix(nb, ab))
            total, now = by_kind(tried), by_kind(got)
            if all(total[k] <= now[k] for k in total) and total.total() < now.total():
                better, as_before, got = nb, ab, tried
                break
    # never worse than the new layout painted whole: road by road, a chain left for the old layout over one fault far off
    # took the whole road with it, and near_s20068 had 22 faults where the new layout alone had 18
    whole, now = by_kind(got_new), by_kind(got)
    if all(whole[k] <= now[k] for k in whole) and whole.total() < now.total():
        better, as_before = set(range(len(chains))), set()
    held = {i for i, c in enumerate(chains) if any(c.line.distance(shapely.Point(h.centre)) <= h.radius for h in street_measured.AS_OLD)}
    fresh = {i for i, c in enumerate(chains) if any(c.line.distance(shapely.Point(h.centre)) <= h.radius for h in street_measured.AS_NEW)}
    better, as_before = (better - held) | fresh, as_before - held - fresh
    LAST_PICK.update(new=len(better), before=len(as_before), old=len(chains) - len(better) - len(as_before), seams=len(seams))
    return [r for r in undouble(mix(better, as_before), chains, owner) if not bent_dash(r)]


def bent_dash(r: tuple) -> bool:
    """A lane dash that turns more than DASH_BEND_DEG along its 3 m: laid round a chain's corner, it reads as an L
    (7th Street at 11679,7804)."""
    g = r[0]
    if r[2] or r[1] != LINE_M or g.geom_type != "LineString" or g.length > DASH_M + 0.5 or len(g.coords) < 3:
        return False
    d = np.diff(np.asarray(g.coords), axis=0)
    d = d[np.hypot(*d.T) > 1e-6]
    if len(d) < 2:
        return False
    a = np.arctan2(d[:, 1], d[:, 0])
    # any piece against the first: on 7th Street the middle piece turned 37 degrees and the last turned back (11679,7804)
    return float(np.max(np.abs(np.degrees(np.angle(np.exp(1j * (a - a[0]))))))) > DASH_BEND_DEG


def undouble(strips: list, chains: list, owner) -> list:
    """Where a two-way road splits into its one-way pair each chain draws its dashes up to the node, and two dashes lay
    on top of each other there, one turned towards the other carriageway (Broadway at 14566,7703 and 14731,8039):
    of two dashes of different chains within DASH_TWIN_M and alongside, the one less true to its own road goes."""
    dash = [k for k, r in enumerate(strips) if not r[2] and r[1] == LINE_M and r[0].geom_type == "LineString" and r[0].length <= DASH_M + 0.5]
    if len(dash) < 2:
        return strips
    tree = STRtree([strips[k][0] for k in dash])

    def skew(k: int) -> float:
        g = strips[k][0]
        i = owner(g)
        return 0.0 if i < 0 else 1.0 - abs(float(direction(g) @ heading(chains[i].line, g.interpolate(0.5, normalized=True))))
    drop = set()
    for k in dash:
        g = strips[k][0]
        for j in tree.query(g.buffer(DASH_TWIN_M)):
            m = dash[int(j)]
            if k in drop or m == k or m in drop or owner(g) == owner(strips[m][0]):
                continue
            if g.buffer(DASH_TWIN_M).intersection(strips[m][0]).length > 1.0:
                drop.add(max((k, m), key=skew))
    return [r for k, r in enumerate(strips) if k not in drop]


class Stretch(NamedTuple):
    """A chain between two of the roads that meet it: what picked() chooses a layout for."""
    name: str
    kind: str
    line: LineString


def stretches(chains: list, streets: list = ()) -> list[Stretch]:
    """Each chain cut where a road of another name crosses or meets it: a major one (chains), or any other street
    (streets, Stretch-like: name and line). Road by road, one fault far along a road took the old layout for all of it:
    on Macdonald Avenue a yellow easing out of the split at 7218,22065 drew the old layout's lens 270 m on at the next
    split, and cut only at major roads, the stretch from that split to 20th Street still took the old layout's dip at
    7482,22064 for the fault at its other end."""
    out = []
    for c in chains:
        cuts = set()
        for o in [*chains, *streets]:
            if o is c or o.name == c.name:
                continue
            meet = c.line.intersection(o.line)
            pts = [g for g in shapely.get_parts(meet) if g.geom_type == "Point"] if not meet.is_empty else []
            pts += [shapely.Point(q) for q in (o.line.coords[0], o.line.coords[-1]) if c.line.distance(shapely.Point(q)) <= STRETCH_MEET_M]
            cuts |= {round(c.line.project(q), 1) for q in pts}
        at = [0.0] + sorted(a for a in cuts if STRETCH_LEAST_M < a < c.line.length - STRETCH_LEAST_M) + [c.line.length]
        out += [Stretch(c.name, c.kind, shapely.ops.substring(c.line, a, b)) for a, b in zip(at, at[1:]) if b - a > 1e-3]
    return out


def side_by_side(parts: list[Stretch]) -> list[set[int]]:
    """Stretches of one road that run beside each other (its two carriageways), joined in groups: one lies beside the
    other where its middle stands within street_corridors.PAIR_M of the other's line, off neither of the other's ends."""
    import street_corridors
    group = list(range(len(parts)))

    def root(i: int) -> int:
        while group[i] != i:
            i = group[i]
        return i

    def beside(a: Stretch, b: Stretch) -> bool:
        mid = a.line.interpolate(0.5, normalized=True)
        return 0.0 < b.line.project(mid) < b.line.length and b.line.distance(mid) <= street_corridors.PAIR_M

    for i, a in enumerate(parts):
        for j in range(i + 1, len(parts)):
            b = parts[j]
            if a.name and a.name == b.name and a.kind == b.kind and (beside(a, b) or beside(b, a)):
                group[root(j)] = root(i)
    out: dict[int, set[int]] = {}
    for i in range(len(parts)):
        out.setdefault(root(i), set()).add(i)
    return list(out.values())


def clear_of_bars(roads: list, crossings: list) -> list:
    """The roads' lines where they meet white paint across them, so that no two colours lie in one plane, which flickers.
A yellow line stops STOP_SHORT_M short of a crossing's paint as walk_paint draws it: the lanes stop at the
    mapped crossing, but its bars run on to the kerb (WALK_REACH_M), and a yellow past the mapped end lay under them
    (near_s-3500). It stops just clear (CLEAR_M) of a junction's crosswalk line. A stop bar, which runs from the kerb to
    the yellow, ends just clear of it, so the centre line runs on whole, and so does every other thin white line: a
    median's yellow edge line takes the place of the kerb's white one in its own layout only (candidate), and where the
    road beside the median took another layout (picked) the white lay under the yellow (near_s27500)."""
    import street_corridors
    from street_corridors import STOP_M
    walks = [p.buffer(w / 2 + CLEAR_M, cap_style="flat") for p, w, y in roads if not y and w >= WALK_LINE_M and w != STOP_M]
    paint = shapely.union_all([p.buffer(w / 2 + STOP_SHORT_M, cap_style="flat") for p, w, _ in crossings] + walks)
    out, wide = [], {}  # the paint widened by a yellow's own half width, so its square end clears it at any angle
    for p, w, y in roads:
        if not y or paint.is_empty or not p.intersects(paint):
            out.append((p, w, y))
            continue
        if w not in wide:
            wide[w] = paint.buffer(w / 2)
        out += [(q, w, y) for q in pieces(p.difference(wide[w])) if q.length >= street_corridors.MIN_PIECE_M]
    yellow = shapely.union_all([p.buffer(w / 2 + CLEAR_M) for p, w, y in out if y])
    shapely.prepare(yellow)
    wider = {}  # the yellow widened by a white line's own half width, so a white beside it clears it too
    kept = []
    for p, w, y in out:
        if y or not (w == STOP_M or w < WALK_LINE_M) or yellow.is_empty or not yellow.intersects(p.buffer(w / 2)):
            kept.append((p, w, y))
            continue
        if w not in wider:
            wider[w] = yellow if w == STOP_M else yellow.buffer(w / 2)
        under = wider[w]
        if w != STOP_M:  # a thin white gives way only where it runs beside the yellow, not where it crosses it
            along = [q.buffer(w) for q in pieces(p.intersection(under)) if q.length >= BESIDE_M]
            if not along:
                kept.append((p, w, y))
                continue
            under = under.intersection(shapely.union_all(along))
        kept += [(q, w, y) for q in pieces(p.difference(under)) if q.length >= street_corridors.MIN_PIECE_M]
    return kept


def direction(g: LineString) -> np.ndarray:
    a = np.asarray(g.coords)[[0, -1]]
    return (a[1] - a[0]) / max(float(np.linalg.norm(a[1] - a[0])), 1e-6)


def middle(g: LineString, walk: list) -> shapely.Point:
    """The point halfway between a crosswalk line and its partner (parallel, the crosswalk's width apart), or its own
    middle when it has none."""
    p = g.interpolate(0.5, normalized=True)
    u = direction(g)
    near = [o for o in walk if o is not g and abs(float(u @ direction(o))) > 0.95 and 1.5 < o.distance(p) < WALK_M + 1.5]
    if not near:
        return p
    q = min(near, key=p.distance).interpolate(min(near, key=p.distance).project(p))
    return shapely.Point((p.x + q.x) / 2, (p.y + q.y) / 2)


def doubles(g: LineString, others: list) -> bool:
    """g runs beside one of others: parallel, within PICK_TWIN_M and alongside it. Where two roads of one junction took
    different layouts, each drew its own crosswalk across the same arm (San Pablo Avenue at Moeser Lane)."""
    u = direction(g)
    for o in others:
        if abs(float(u @ direction(o))) > 0.95 and g.distance(o) < PICK_TWIN_M and g.buffer(PICK_TWIN_M).intersection(o).length > 1.0:
            return True
    return False


def paint(line: rg.Line, data: dict, box: np.ndarray, floors: shapely.Geometry | None = None, traced: bool = False,
          asphalt: shapely.Geometry | None = None, beds: shapely.Geometry | None = None,
          ground: shapely.Geometry | None = None) -> dict[str, np.ndarray]:
    """floors: ground with no streets on it (open_air_ground.trenches); traced: with the street before San Bruno station;
    asphalt: the drawn streets, which the lanes fill (none: each street's mapped width); beds: their planted medians;
    ground: the tile's own ground, where its asphalt is cut off at the next tile's and no kerb runs (none: its box)."""
    import street_corridors  # it imports this module
    global FIELD
    FIELD = PhaseField([c for c in street_corridors.chains_of(street_corridors.ways_of(line, data)) if c.kind in street_corridors.MAJOR],
                       phase_table())
    streets, walks = streets_of(line, data), walks_of(line, data)
    window = rectangle(*box) if floors is None else rectangle(*box).difference(floors)
    whole = window
    if traced:
        window = window.difference(huntington.zone())
    verts, faces, yellow, n = [], [], [], 0
    crossings = walk_paint(streets, walks)
    NOSE_SIDES.clear()
    roads = clear_of_bars(bare_noses(picked(line, data, walks, box, window, asphalt, beds, ground, crossings)), crossings)
    roads, crossings = as_kept(roads, crossings, window)
    # no white paint on a planted median: a crosswalk's bars ran on over San Pablo Avenue's
    planted = window if beds is None or beds.is_empty else window.difference(beds)
    for strip, width, is_yellow in roads + crossings + taxi_lines(line, box) + bay_lines(line, data, window):
        for p in pieces(strip.intersection(window if is_yellow else planted)):
            v, f = ribbon(p, width)
            verts.append(v)
            faces.append(f + n)
            yellow.append(np.full(len(f), is_yellow))
            n += len(v)
    if not verts and not traced:
        return {"verts": np.zeros((0, 2)), "faces": np.zeros((0, 4), np.int32), "yellow": np.zeros(0, bool)}
    if not traced:
        return {"verts": np.vstack(verts), "faces": np.vstack(faces).astype(np.int32), "yellow": np.concatenate(yellow)}
    up, colour = [np.zeros(n)], [np.concatenate(yellow).astype(np.int32)]
    for v, over, f, kind in traced_paint(whole):
        verts.append(v)
        up.append(over)
        faces.append(f + n)
        colour.append(np.full(len(f), kind, np.int32))
        n += len(v)
    return {"verts": np.vstack(verts), "faces": np.vstack(faces).astype(np.int32), "colour": np.concatenate(colour), "up": np.concatenate(up)}


def check_median_edges() -> None:
    """A double yellow running up to a median: yellow along both sides of it, its noses bare; none round a median that
    no yellow comes near."""
    road = shapely.box(-10, 0, 10, 200)
    beds = shapely.union_all([shapely.box(-1, 50, 1, 150), shapely.box(-9.4, 170, -8.4, 190)])
    yellow = [(LineString([(-0.1, 0), (-0.1, 48)]), LINE_M, True), (LineString([(0.1, 0), (0.1, 48)]), LINE_M, True)]
    got = median_edges(yellow, beds, road.difference(beds))
    assert got and all(y for _, _, y in got)
    edge = shapely.union_all([p for p, _, _ in got])
    for x, y in ((-1.5, 100), (1.5, 100)):  # both sides
        assert edge.distance(shapely.Point(x, y)) < 0.1, (x, y)
    for x, y in ((0, 49.5), (0, 150.5)):  # and both noses bare, as on real medians
        assert edge.distance(shapely.Point(x, y)) > 0.5, (x, y)
    # a nose's short slanted side away from the road's yellow is left out after the pick, a long edge beside it kept
    side, long_edge = (LineString([(3.0, 60.0), (3.6, 64.0)]), LINE_M, True), (LineString([(1.4, 50), (1.4, 150)]), LINE_M, True)
    assert nose_sides([side, long_edge], yellow) == [side], "a lone short edge line is a nose's side"
    NOSE_SIDES[:] = [side[0]]
    assert bare_noses([side, long_edge]) == [long_edge], "and it is taken out of the paint"
    NOSE_SIDES.clear()
    assert edge.distance(shapely.Point(0, 20)) > 5, "none over the double yellow itself"
    assert edge.distance(shapely.Point(-8.9, 180)) > 5, "a median no yellow meets keeps no line"


def check() -> None:
    """A two-way street crossed by another: its yellow line stops at the crossing, and a mapped crosswalk has its bars."""
    frame = rg.Line().frame

    class FakeLine:
        pass
    FakeLine.frame = frame

    def way(points: list, **tags) -> dict:
        lonlat = frame.lonlat(np.array(points, float))
        return {"type": "way", "tags": tags, "geometry": [{"lat": float(a), "lon": float(o)} for o, a in lonlat]}
    data = {"elements": [way([(0, 0), (100, 0)], highway="tertiary", lanes="2"), way([(50, -40), (50, 40)], highway="residential"),
                         way([(20, -10), (20, 10)], highway="footway", footway="crossing", crossing="marked")]}
    got = paint(FakeLine, data, np.array([-10.0, -50.0, 110.0, 50.0]))
    quads = got["verts"][got["faces"]]
    centre = quads[got["yellow"]].mean(axis=1)
    assert len(centre) and not (np.abs(centre[:, 0] - 50) < 4).any(), "no centre line through the junction"
    assert not (np.abs(centre[:, 0] - 20) < WALK_M / 2).any(), "nor through the crosswalk"
    bars = quads[~got["yellow"]]
    assert 8 <= len(bars) <= 12 and np.allclose(bars.mean(axis=1)[:, 0], 20, atol=0.1), "a crosswalk across 12 m"
    widths = np.linalg.norm(quads[got["yellow"]][:, 0] - quads[got["yellow"]][:, 3], axis=1)
    assert np.allclose(widths, LINE_M, atol=0.01)

    # a two-way road that splits into two one-way carriageways 8 degrees either side, both mapped from one
    # node. Each carriageway's lines keep to its own side of the split: no white line on one side heads into the other.
    # The carriageways are named, as the road's are, and keep right: the eastbound one is the southern.
    up, down = (np.array([np.cos(np.radians(a)), np.sin(np.radians(a))]) * 100 for a in (8, -8))
    data = {"elements": [way([(-100, 0), (0, 0)], name="Test Ave", highway="secondary", lanes="4"),
                         way([tuple(up), (0, 0)], name="Test Ave", highway="secondary", lanes="2", oneway="yes"),
                         way([(0, 0), tuple(down)], name="Test Ave", highway="secondary", lanes="2", oneway="yes")]}
    got = paint(FakeLine, data, np.array([-20.0, -30.0, 90.0, 30.0]))
    quads = got["verts"][got["faces"]][~got["yellow"]]
    quads = quads[(quads[:, :, 0].mean(axis=1) > 3) & (quads[:, :, 0].mean(axis=1) < 80) & (np.abs(quads[:, :, 1].mean(axis=1)) > 0.3)]
    along = (quads[:, 1] - quads[:, 0]) * np.sign(quads[:, 1, 0] - quads[:, 0, 0] + 1e-9)[:, None]  # left to right
    slope = np.degrees(np.arctan2(along[:, 1], along[:, 0]))
    assert len(quads) and np.all(slope * np.sign(quads[:, :, 1].mean(axis=1)) > -1), "no line fans across the other carriageway"

    # a crossing mapped 6 m long over a 12 m street is drawn to both kerbs; a one-way tertiary street with
    # no lanes mapped gets the line between its two lanes, where street_traffic.py drives them.
    data = {"elements": [way([(0, 0), (100, 0)], highway="tertiary", lanes="2"),
                         way([(50, -3), (50, 3)], highway="footway", footway="crossing", crossing="marked"),
                         way([(0, 40), (100, 40)], highway="tertiary", oneway="yes")]}
    got = paint(FakeLine, data, np.array([-10.0, -20.0, 110.0, 60.0]))
    bars = got["verts"][got["faces"]][~got["yellow"]]
    bars = bars[np.abs(bars.mean(axis=1)[:, 0] - 50) < 2.5]
    assert bars[:, :, 1].min() < -5 and bars[:, :, 1].max() > 5, "the crosswalk reaches across the street"
    one_way = got["verts"][got["faces"]].mean(axis=1)
    assert (np.abs(one_way[:, 1] - 40) < 0.2).sum() > 5, "a one-way street with no lanes mapped has its lane line"

    # one street mapped as two ways, one of them drawn backwards, keeps one rhythm of dashes across the joint.
    # This is the rule without a phase table (dash_spans), which paint() above left set from its own made-up roads.
    global FIELD
    FIELD = None
    first, second = LineString([(3.0, 7.0), (50.0, 7.0)]), LineString([(91.0, 7.0), (50.0, 7.0)])
    period = DASH_M + GAP_M
    world = [(3.0 + a, 3.0 + b) for a, b in dash_spans(first)] + [(91.0 - b, 91.0 - a) for a, b in dash_spans(second)]
    assert len(world) >= 6 and all(np.floor(lo / period + 1e-9) == np.floor(hi / period - 1e-9) and hi - np.floor(lo / period + 1e-9) * period <= DASH_M + 1e-6
                                   for lo, hi in world), "every dash inside the one rhythm"
    assert all(DASH_LEAST_M <= b - a <= DASH_M + 1e-9 for a, b in dash_spans(first) + dash_spans(second)), "no stubs"


def drawn(name: str) -> shapely.Geometry | None:
    """A near tile's asphalt as street_surfaces.py drew it, or None before it has."""
    made = rg.OUT / f"{name}_streets.npz"
    if not made.exists():
        return None
    st = np.load(made)
    return shapely.union_all(shapely.polygons(st["road_v"][st["road_t"]][..., :2].astype(float)))


def footprint(name: str) -> shapely.Geometry:
    """A near tile's own ground, its 10 m cells together."""
    g = np.load(rg.OUT / f"{name}.npz")
    return shapely.union_all(shapely.polygons(g["verts"][g["faces"]][..., :2].astype(float)))


def planted(name: str) -> shapely.Geometry | None:
    """A near tile's planted medians as street_surfaces.py drew them, or None."""
    made = rg.OUT / f"{name}_streets.npz"
    st = np.load(made) if made.exists() else {}
    if "bed_v" not in st or not len(st["bed_t"]):
        return None
    return shapely.union_all(shapely.polygons(st["bed_v"][st["bed_t"]][..., :2].astype(float)))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("tiles", nargs="*")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        check()
        check_median_edges()
        import street_corridors
        street_corridors.check_split()
        print("street_markings checks pass")
        return
    line = rg.Line()
    total, floors = 0, trenches(line)
    for t in json.loads((rg.OUT / "tiles.json").read_text())["tiles"]:
        if not t["name"].startswith("near") or (args.tiles and t["name"] not in args.tiles):
            continue
        data = json.loads((oa.CACHE / f"ground_{t['name']}.json").read_text())
        got = paint(line, data, np.load(rg.OUT / f"{t['name']}.npz")["box"], floors, t["name"] in san_bruno_street.TILES, drawn(t["name"]),
                    planted(t["name"]), footprint(t["name"]))
        if (up := underpass_ground.paint_up(got["verts"], t["name"])) is not None:
            got = {**got, "up": up}
        np.savez_compressed(rg.OUT / f"{t['name']}_paint.npz", **got)
        total += len(got["faces"])
        print(f"  {t['name']}: {len(got['faces'])} strips; roads on the new layout {LAST_PICK['new']}, on it as before {LAST_PICK['before']}, on the old {LAST_PICK['old']}", flush=True)
    print(f"{total:,} strips")


if __name__ == "__main__":
    main()
