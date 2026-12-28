"""Every street of the world strip checked against OpenStreetMap.

The strip is the 10 m cells the near ground tiles of every line draw (data/red_line/ground/tiles.json). Each street OSM maps there that a car
may use (open_air_ground.STREET_W, service lanes among them) is walked every STEP_M, and a point counts as drawn where a
road surface lies under it seen from above:
  the tile's street asphalt   data/red_line/ground/near_s*_streets.npz, road and traced_road (pipeline/street_surfaces.py)
  a freeway or street bridge  assets/sf/open_air/freeway_*.glb, its road surfaces (blender/build_open_air_freeway.py)
  a far-world road            assets/sf/far_world/roads_*.glb and far_strip_*.glb, their street parts
It reports
  missing     a street (or a piece of one at least LEAST_M long) with no drawn point at all
  short       a run of undrawn points at least LEAST_M long that meets a drawn one: the street stops and goes on
  crossing    a street over, under or across a track that is drawn on one side of the track and not on the other
  paint       a lane line (near_s*_paint.npz) that ends further than JUNCTION_M from any junction or end of a street
  house       a house whose nearest street in OSM is within FRONT_M while no drawn street is near (it faces nothing)
  open        a square of OPEN_CELL_M with OPEN_LEAST_M2 or more of raised road surface whose underside can be seen (open_decks)
Usage: tools/lidar/.venv/bin/python pipeline/roads_osm_check.py [--out FILE.json] [--list FILE.txt] [--skip-bridges]
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import shapely
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]
import open_air_data as oa  # noqa: E402
import red_line_ground as rg  # noqa: E402
from drawn_ground import drawn_height  # noqa: E402
from ground_under import near_ground  # noqa: E402
from near_model import Glb, normals  # noqa: E402
from open_air_ground import STREET_W  # noqa: E402
from street_surfaces import is_lot, ways_of  # noqa: E402

DRIVE = set(STREET_W)
STEP_M, LEAST_M, EDGE_M = 2.0, 6.0, 0.5  # EDGE_M: a point this near a drawn surface's edge counts as on it
CROSS_M, BED_M = 30.0, 8.0  # a crossing looks this far along the street each side of the track, past the bed's half width
JUNCTION_M, TILE_EDGE_M, BAR_M = 15.0, 3.0, 8.0  # a lane line may end this near a junction or end of a street, the tile's edge or a crosswalk or stop bar
LINE_MOST_W, LINE_LEAST_L, DASH_GAP_M, DASH_TURN = 0.2, 1.0, 12.5, 0.95  # lane lines, not crosswalks; how dashes join (MUTCD: 30 ft gaps, longer on a bend's chord)
BURIED_M = 0.1  # a model's road this far under the near ground is hidden by it
DASH_M_MOST = 3.6  # a lane-line piece shorter than this is a dash (street_markings.DASH_M, 10 ft)
ALONG_M, ALONG_COS = 12.0, 0.9  # a lane line lies this near a street's axis and runs with it; car-park stalls do not
JOIN_M = 0.3  # two pieces of a line whose ends are this near are one line, round a bend too
FRONT_M, HOUSE_SLACK_M = 40.0, 15.0
FAR_HOUSE_M = 1000.0  # the far world's houses this near the track are looked at too (far_world_streets.DETAIL_M)
# The far world's road kinds by number, as pipeline/far_world_roads.py writes them (its KINDS: sorted WIDTH)
FAR_KINDS = sorted({*STREET_W, "motorway", "motorway_link", "unknown", "track", "footway", "path", "cycleway", "pedestrian"})
RAISED_M, RAYS = 1.5, 8  # a deck this far over the ground is looked under, from so many sides
LOOK_M, LOOK_DOWN_DEG = 30.0, (0.0, 20.0)  # how far and how steeply the open-deck rays look out
WATER_M = 1.61  # the bay's surface where no ground is drawn (shoreline.SEA_LEVEL_M)
ON_FACE_M = 0.1  # a ray starting this close in front of a face, as on a thin piece of road lying on a deck's end, is stopped by it
START_DOWN_M = 0.3  # they start this far under the road: a road falls 2% to its edges, and from 5 cm under it they passed over its edge
OPEN_CELL_M, OPEN_LEAST_M2 = 25.0, 5.0  # open deck is counted by square, and a square with this much of it is reported
ROAD_WORDS = ("road", "asphalt")


def meshes(path: Path) -> Iterator[tuple[str, str, np.ndarray]]:
    """(node name, material name, triangles (n, 3, 3) east, north, up) of every mesh part in a glb."""
    g = Glb(path)
    names = [m.get("name", "") for m in g.doc.get("materials", [])]
    for node in g.doc["nodes"]:
        if "mesh" in node:
            for m, tris in g.parts(node):
                yield node.get("name", ""), names[m], tris


def road_tops(path: Path) -> Iterator[tuple[str, np.ndarray]]:
    """(node name, up-facing road triangles) of each part with a road material."""
    for node, material, tris in meshes(path):
        if any(w in material for w in ROAD_WORDS):
            yield node, tris[normals(tris)[0][:, 2] > 0.5]


FAR_ROADS = ("far_asphalt", "far_deck")  # the far world's street parts (blender/build_far_world.py): not its walks or paint


def far_tops(path: Path) -> Iterator[np.ndarray]:
    """The up-facing triangles of a far-world model's streets and raised roads."""
    for node, _, tris in meshes(path):
        if node in FAR_ROADS or "street_far_strip" in _:
            yield tris[normals(tris)[0][:, 2] > 0.5]


class Drawn:
    """Whether a road surface lies under points, seen from above."""

    def __init__(self, tiles: list[dict], freeways: list[Path], far: list[Path]) -> None:
        asphalt = []
        for t in tiles:
            g = np.load(rg.OUT / f"{t['name']}_streets.npz")
            for part in ("road", "traced_road"):  # traced: Huntington Avenue by San Bruno (san_bruno_huntington.py)
                if f"{part}_t" in g and len(g[f"{part}_t"]):
                    asphalt.append(shapely.polygons(g[f"{part}_v"][g[f"{part}_t"]][..., :2]))
        self.asphalt = shapely.STRtree(np.concatenate(asphalt))
        tops = [t for p in freeways for _, t in road_tops(p) if len(t)] + [t for p in far for t in far_tops(p) if len(t)]
        if tops:  # a far road under the near ground is not seen: it counted as drawn where the near tiles had no street
            tops = np.concatenate(tops)
            ground = drawn_height(near_ground())(tops.mean(1)[:, :2])
            tops = tops[~(tops[..., 2].max(1) < ground - BURIED_M)]
        self.model = shapely.STRtree(shapely.polygons(tops[..., :2])) if len(tops) else None

    def __call__(self, points: np.ndarray) -> np.ndarray:
        on = np.zeros(len(points), bool)
        if not len(points):
            return on
        pts = shapely.points(points)
        on[self.asphalt.query(pts, predicate="dwithin", distance=EDGE_M)[0]] = True
        if self.model is not None:
            on[self.model.query(pts, predicate="dwithin", distance=EDGE_M)[0]] = True
        return on


class Strip:
    """Which CELL_M cells the near tiles draw: the world strip the check covers."""

    def __init__(self, tiles: list[dict]) -> None:
        keys = [np.round(t["verts"][t["faces"]][..., :2].min(1) / rg.CELL_M).astype(np.int64) for t in tiles]
        self.keys = np.unique(np.concatenate([self.key(k) for k in keys]))

    @staticmethod
    def key(ij: np.ndarray) -> np.ndarray:
        return (ij[:, 0] + 2**20) * 2**21 + ij[:, 1] + 2**20

    def __call__(self, xy: np.ndarray) -> np.ndarray:
        k = self.key(np.floor(xy / rg.CELL_M).astype(np.int64))
        at = np.minimum(np.searchsorted(self.keys, k), len(self.keys) - 1)  # keys are sorted: np.isin would sort them per call
        return self.keys[at] == k


def load(tiles: list[dict], line: rg.Line) -> tuple[dict, dict]:
    """(OSM ways a car may use: id to tags, xy and node ids), (node id to xy), from every near tile's map cache."""
    ways, nodes = {}, {}
    for t in tiles:
        cache = oa.CACHE / f"ground_{t['name']}.json"
        if not cache.exists():
            continue
        for e in json.loads(cache.read_text())["elements"]:
            tags = e.get("tags", {})
            if e["type"] != "way" or tags.get("highway") not in DRIVE or "geometry" not in e or e["id"] in ways or tags.get("area") == "yes":
                continue
            xy = np.asarray(oa.way_xy(line, e["geometry"]), float)
            ways[e["id"]] = {"tags": tags, "xy": xy, "nodes": e["nodes"]}
            nodes.update(zip(e["nodes"], map(tuple, xy)))
    return ways, nodes


def joints(ways: dict, nodes: dict) -> np.ndarray:
    """Where a lane line may end: every node two streets share and every end of a street, (n, 2)."""
    count = collections.Counter(n for w in ways.values() for n in set(w["nodes"]))
    ends = {w["nodes"][0] for w in ways.values()} | {w["nodes"][-1] for w in ways.values()}
    return np.array([nodes[n] for n in nodes if count[n] > 1 or n in ends])


def under_cover(tags: dict) -> bool:
    """Ways that are not open ground: tunnels, covered ways, and the aisles inside parking garages (indoor, or on a level
    over or under the ground's, as OSM maps a garage's floors)."""
    level = tags.get("level", "0").split(";")[0].strip()
    return (tags.get("tunnel", "no") != "no" or tags.get("covered", "no") != "no" or tags.get("indoor", "no") != "no"
            or level not in ("0", ""))


def roofed(tiles: list[dict]) -> shapely.STRtree:
    """The near tiles' building footprints: a way under one runs through a garage or a porch and has no ground to draw."""
    return shapely.STRtree([shapely.Polygon(b["outline"]) for t in tiles
                            for b in json.loads((rg.OUT / f"{t['name']}.json").read_text()).get("buildings", [])])


def walk(ways: dict, strip: Strip, drawn: Drawn, roofs: shapely.STRtree) -> dict:
    """Each street's runs of points inside the strip and whether each is drawn: (way, run) to (points (n, 2), drawn (n,))."""
    out = {}
    for wid, w in ways.items():
        if under_cover(w["tags"]) or len(w["xy"]) < 2:
            continue
        axis = shapely.LineString(w["xy"])
        at = shapely.get_coordinates(shapely.line_interpolate_point(axis, np.arange(0, axis.length, STEP_M)))
        inside = strip(at)
        edges = np.flatnonzero(np.diff(np.r_[0, inside.astype(int), 0]))
        for k, (a, b) in enumerate(zip(edges[::2], edges[1::2])):
            if b - a >= 2:
                on = drawn(at[a:b])
                on[roofs.query(shapely.points(at[a:b]), predicate="intersects")[0]] = True
                out[(wid, k)] = (at[a:b], on)
    return out


def gaps(walked: dict, ways: dict) -> tuple[list, list]:
    """(missing, short), each row (way, kind, metres, xy)."""
    missing, short = [], []
    for (wid, _), (at, on) in walked.items():
        kind = ways[wid]["tags"]["highway"]
        if not on.any():
            if len(on) * STEP_M >= LEAST_M:
                missing.append((wid, kind, len(on) * STEP_M, at[len(at) // 2].round(1).tolist()))
            continue
        edges = np.flatnonzero(np.diff(np.r_[1, on.astype(int), 1]))
        for a, b in zip(edges[::2], edges[1::2]):
            if (b - a) * STEP_M >= LEAST_M:
                short.append((wid, kind, (b - a) * STEP_M, at[a].round(1).tolist()))
    return missing, short


def crossings(ways: dict, tracks: list[shapely.LineString], drawn: Drawn) -> list:
    """Streets that cross a track and are drawn on one side of it only: (way, kind, xy)."""
    out, rails = [], shapely.union_all(tracks)
    for wid, w in ways.items():
        if under_cover(w["tags"]) or len(w["xy"]) < 2:
            continue
        axis = shapely.LineString(w["xy"])
        for p in shapely.get_parts(axis.intersection(rails)):
            if p.geom_type != "Point":
                continue
            d, sides = axis.project(p), []
            for lo, hi in ((d - CROSS_M, d - BED_M), (d + BED_M, d + CROSS_M)):
                ds = np.arange(max(lo, 0.0), min(hi, axis.length), STEP_M)
                if len(ds) >= 3:
                    sides.append(drawn(shapely.get_coordinates(shapely.line_interpolate_point(axis, ds))).mean() > 0.5)
            if len(sides) == 2 and sides[0] != sides[1]:
                out.append((wid, w["tags"]["highway"], np.round([p.x, p.y], 1).tolist()))
    return out


def bars(paint: dict) -> np.ndarray:
    """The middles of the crosswalk and stop bars (paint wider than a line), (n, 2)."""
    q = paint["verts"][paint["faces"]]
    wide = np.minimum(np.hypot(*(q[:, 1] - q[:, 0]).T), np.hypot(*(q[:, 2] - q[:, 1]).T)) > LINE_MOST_W
    return q[wide].mean(1)


def line_pieces(paint: dict) -> tuple[np.ndarray, np.ndarray]:
    """The two ends of each lane-line piece (dash or stretch), leaving out crosswalk bars and stop lines: (a, b), (n, 2) each."""
    q = paint["verts"][paint["faces"]]
    e01, e12 = np.hypot(*(q[:, 1] - q[:, 0]).T), np.hypot(*(q[:, 2] - q[:, 1]).T)
    long_first = e01 >= e12
    keep = (np.minimum(e01, e12) <= LINE_MOST_W) & (np.maximum(e01, e12) >= LINE_LEAST_L)
    q, long_first = q[keep], long_first[keep, None]
    a = np.where(long_first, (q[:, 0] + q[:, 3]) / 2, (q[:, 0] + q[:, 1]) / 2)
    b = np.where(long_first, (q[:, 1] + q[:, 2]) / 2, (q[:, 2] + q[:, 3]) / 2)
    return a, b


def loose_ends(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """The indices into vstack([a, b]) of the piece ends that no other piece goes on from: the same point, or the next
    dash straight ahead within DASH_GAP_M."""
    ends, n = np.vstack([a, b]), len(a)
    out_dir = np.vstack([a - b, b - a])
    out_dir /= np.maximum(np.hypot(*out_dir.T), 1e-9)[:, None]  # from each end outward along its piece
    tree, loose = cKDTree(ends), []
    for k, near in enumerate(tree.query_ball_point(ends, DASH_GAP_M)):
        go_on = False
        for j in near:
            if j % n == k % n:
                continue
            step = ends[j] - ends[k]
            dist = np.hypot(*step)
            if dist < JOIN_M or (step @ out_dir[k] > DASH_TURN * dist and -out_dir[j] @ out_dir[k] > DASH_TURN):
                go_on = True
                break
        if not go_on:
            loose.append(k)
    return np.array(loose, int)


def near_edge(strip: Strip, xy: np.ndarray) -> bool:
    """Whether a point is within TILE_EDGE_M of where the near tiles stop."""
    steps = TILE_EDGE_M * np.array([[1, 0], [-1, 0], [0, 1], [0, -1]])
    return not strip(xy + steps).all()


def lots(tiles: list[dict], line: rg.Line) -> shapely.STRtree:
    """The car parks OSM maps on the tiles, whose bay lines are no lane lines."""
    found = {}
    for t in tiles:
        cache = oa.CACHE / f"ground_{t['name']}.json"
        for tags, xy in ways_of(line, json.loads(cache.read_text())) if cache.exists() else []:
            if is_lot(tags, xy):
                found[xy.tobytes()] = shapely.Polygon(xy)
    return shapely.STRtree(list(found.values()))


class Axes:
    """The axes of the streets that carry lane lines (not car-park aisles), to tell their lines from stall lines."""

    def __init__(self, ways: dict, lots: shapely.STRtree) -> None:
        self.lots = lots
        runs = [w["xy"] for w in ways.values() if w["tags"].get("service") != "parking_aisle"]
        seg = np.concatenate([np.stack([xy[:-1], xy[1:]], 1) for xy in runs if len(xy) >= 2])
        steps = np.ceil(np.hypot(*(seg[:, 1] - seg[:, 0]).T) / STEP_M).astype(int).clip(1)
        k = np.repeat(np.arange(len(seg)), steps)
        f = (np.arange(len(k)) - np.repeat(np.cumsum(steps) - steps, steps) + 0.5) / steps[k]
        self.tree = cKDTree(seg[k, 0] + f[:, None] * (seg[k, 1] - seg[k, 0]))
        d = seg[k, 1] - seg[k, 0]
        self.dir = d / np.maximum(np.hypot(*d.T), 1e-9)[:, None]

    def along(self, a: np.ndarray, b: np.ndarray) -> np.ndarray:
        """Whether each piece a to b lies along a street."""
        d, k = self.tree.query((a + b) / 2)
        u = (b - a) / np.maximum(np.hypot(*(b - a).T), 1e-9)[:, None]
        in_lot = np.zeros(len(a), bool)
        in_lot[self.lots.query(shapely.points((a + b) / 2), predicate="intersects")[0]] = True
        return (d < ALONG_M) & (np.abs((u * self.dir[k]).sum(1)) > ALONG_COS) & ~in_lot


def paint_ends(tiles: list[dict], strip: Strip, allowed: cKDTree, axes: Axes) -> list:
    """Lane lines that end away from any junction, end of a street, bridge or tile edge: (tile, xy). All the tiles'
    pieces are looked at together: a line runs on into the next tile, and in each tile its piece ends at their seam,
    which counted as an end (465 ends)."""
    names, a, b, stops = [], [], [], []
    for t in tiles:
        path = rg.OUT / f"{t['name']}_paint.npz"
        if not path.exists():
            continue
        paint = dict(np.load(path))
        pa, pb = line_pieces(paint)
        names += [t["name"]] * len(pa)
        a.append(pa.reshape(-1, 2))
        b.append(pb.reshape(-1, 2))
        stops.append(bars(paint).reshape(-1, 2))
    if not names:
        return []
    return [(names[k % len(names)], xy) for k, xy in loose_paint(np.vstack(a), np.vstack(b), np.vstack(stops), strip, allowed, axes)]


def loose_paint(a: np.ndarray, b: np.ndarray, stops: np.ndarray, strip, allowed: cKDTree, axes) -> list:
    """(index into vstack([a, b]), xy) of the line ends away from any junction, end of a street, bridge, edge or bar."""
    if not len(a):
        return []
    # Ends are looked for among all pieces and only then kept to the street lines: a line that runs on through a
    # stretch Axes leaves out had a false end there (the I-280 bridge over Alemany Boulevard).
    keep = np.tile(axes.along(a, b), 2)
    stop = cKDTree(stops) if len(stops) else None
    loose = loose_ends(a, b)
    # A dashed line's end is the end of the gap after its last dash, as between two dashes: its first dash may stand
    # up to DASH_GAP_M past a junction or a stop bar.
    ends = np.vstack([a, b])
    alone = np.array([len(x) == 1 for x in cKDTree(ends).query_ball_point(ends, JOIN_M)])  # touches no other piece
    dash = np.tile(alone[:len(a)] & alone[len(a):] & (np.hypot(*(b - a).T) < DASH_M_MOST), 2)
    out = []
    for k in loose[keep[loose]]:
        xy, slack = ends[k], DASH_GAP_M if dash[k] else 0.0
        if near_edge(strip, xy) or allowed.query(xy)[0] < JUNCTION_M + slack or (stop is not None and stop.query(xy)[0] < BAR_M + slack):
            continue
        out.append((int(k), xy.round(1).tolist()))
    return out


def houses(tiles: list[dict], walked: dict) -> list:
    """Near-tile houses whose street OSM has but the world does not draw: (tile, xy, metres to OSM's street, to a drawn one)."""
    if not walked:
        return []
    every, flags = np.vstack([w[0] for w in walked.values()]), np.concatenate([w[1] for w in walked.values()])
    osm, drawn = cKDTree(every), cKDTree(every[flags]) if flags.any() else None
    out = []
    for t in tiles:
        for b in json.loads((rg.OUT / f"{t['name']}.json").read_text()).get("buildings", []):
            c = np.mean(b["outline"], axis=0)
            d_osm = osm.query(c)[0]
            d_drawn = drawn.query(c)[0] if drawn is not None else np.inf
            if d_osm <= FRONT_M and d_drawn > d_osm + HOUSE_SLACK_M:
                out.append((t["name"], c.round(1).tolist(), round(float(d_osm)), round(float(d_drawn))))
    return out


def far_houses(line: rg.Line, strip: Strip, drawn: Drawn) -> list:
    """The far world's houses within FAR_HOUSE_M of the track whose street OSM has (data/far_world/roads.npz holds every
    mapped road there) but the far models do not draw: (town file, xy, metres to OSM's street, to a drawn one). A road
    in a tunnel is no house's street there (the houses by Oakland's Posey and Webster tubes)."""
    r = dict(np.load(ROOT / "data/far_world/roads.npz"))
    road = np.clip(np.searchsorted(r["first"], np.arange(len(r["xy"])), side="right") - 1, 0, len(r["kind"]) - 1)
    drive = np.isin(np.array(FAR_KINDS)[r["kind"][road]], list(DRIVE)) & (line.tree.query(r["xy"])[0] < FAR_HOUSE_M + FRONT_M) & ~r["under"]
    xy = r["xy"][drive]
    on = drawn(xy) | strip(xy)  # under the near tiles the near check above has them
    osm, shown = cKDTree(xy), cKDTree(xy[on])
    out = []
    for path in sorted((ROOT / "data/far_world").glob("town_*.npz")):
        t = np.load(path)
        at = np.column_stack([t["house_x"], t["house_y"]])
        at = at[(line.tree.query(at)[0] < FAR_HOUSE_M) & ~strip(at)]
        d_osm, d_drawn = osm.query(at)[0], shown.query(at)[0]
        for k in np.flatnonzero((d_osm <= FRONT_M) & (d_drawn > d_osm + HOUSE_SLACK_M)):
            out.append((path.stem, at[k].round(1).tolist(), round(float(d_osm[k])), round(float(d_drawn[k]))))
    return out


class Terrain:
    """The drawn ground as triangles: its height under points, and with the models, what a ray hits."""

    def __init__(self, tris: np.ndarray) -> None:
        self.tris = tris
        self.tree = shapely.STRtree(shapely.polygons(tris[..., :2]))

    def height(self, xy: np.ndarray) -> np.ndarray:
        """The ground's height under each point (NaN off it), from the highest triangle that holds it: the far ground
        runs on, sunk, under the near tiles."""
        z = np.full(len(xy), np.nan)
        i, j = self.tree.query(shapely.points(xy), predicate="intersects")
        t = self.tris[j]
        v0, v1, v2 = t[:, 1, :2] - t[:, 0, :2], t[:, 2, :2] - t[:, 0, :2], xy[i] - t[:, 0, :2]
        den = v0[:, 0] * v1[:, 1] - v0[:, 1] * v1[:, 0]
        den = np.where(np.abs(den) < 1e-12, 1e-12, den)
        u = (v2[:, 0] * v1[:, 1] - v2[:, 1] * v1[:, 0]) / den
        v = (v0[:, 0] * v2[:, 1] - v0[:, 1] * v2[:, 0]) / den
        np.fmax.at(z, i, t[:, 0, 2] + u * (t[:, 1, 2] - t[:, 0, 2]) + v * (t[:, 2, 2] - t[:, 0, 2]))
        return z


def hits(start: np.ndarray, end: np.ndarray, tris: np.ndarray, tree: shapely.STRtree, back_m: float = 0.0) -> np.ndarray:
    """Whether each segment start to end (n, 3) passes through one of the triangles (Moller and Trumbore, both faces),
    counting from back_m behind its start, so that a face the start lies on counts too."""
    hit = np.zeros(len(start), bool)
    way = end - start
    back = start - way / np.maximum(np.linalg.norm(way, axis=1), 1e-9)[:, None] * back_m
    i, j = tree.query(shapely.linestrings(np.stack([back[:, :2], end[:, :2]], 1)), predicate="intersects")
    if not len(i):
        return hit
    d, t = end[i] - start[i], tris[j]
    e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    p = np.cross(d, e2)
    det = (e1 * p).sum(1)
    ok = np.abs(det) > 1e-9
    inv = 1 / np.where(ok, det, 1.0)
    s = start[i] - t[:, 0]
    u = (s * p).sum(1) * inv
    q = np.cross(s, e1)
    v = (d * q).sum(1) * inv
    f = (e2 * q).sum(1) * inv
    behind = -back_m / np.maximum(np.linalg.norm(d, axis=1), 1e-9)
    hit[i[ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (f > np.minimum(behind, 1e-4)) & (f < 1)]] = True
    return hit


def open_decks(paths: list[Path], terrain: Terrain) -> list:
    """Raised road surfaces whose underside shows: (model, xy of an OPEN_CELL_M square, open m² in it). From a point just
    under the road, rays run out LOOK_M in each of RAYS directions, level and LOOK_DOWN_DEG down. One that passes neither
    a model nor the ground ends in open air, so the underside is seen from there. A deck's girders and soffit stop
    them, and a road on fill its side walls; a ray that ends under the model ran along inside one and is not out. Rays
    aimed down to the ground right under the road, as before, reached it inside a fill closed all round."""
    out = []
    turn = np.linspace(0, 2 * np.pi, RAYS, endpoint=False)
    out_dir = np.column_stack([np.cos(turn), np.sin(turn)])
    filled = drawn_height(near_ground())  # the near ground with its street holes filled
    models = {path: list(meshes(path)) for path in paths}
    # every model is solid to every ray: where two stretches meet, one deck's end lies over the other's
    every = np.concatenate([t for parts in models.values() for _, _, t in parts])
    solid = np.concatenate([every, terrain.tris])
    tree = shapely.STRtree(shapely.polygons(solid[..., :2]))
    roof = shapely.STRtree(shapely.polygons(every[..., :2]))
    for path, parts in models.items():
        tops = [t[normals(t)[0][:, 2] > 0.5] for _, material, t in parts if any(w in material for w in ROAD_WORDS)]
        tops = np.concatenate(tops) if tops else np.zeros((0, 3, 3))
        mid, area = tops.mean(1), normals(tops)[1]
        h = mid[:, 2] - terrain.height(mid[:, :2])
        up = h > RAISED_M
        mid, area, h = mid[up], area[up], h[up]
        if not len(mid):
            continue
        seen = np.zeros(len(mid), bool)
        start = mid - [0, 0, START_DOWN_M]
        for down in np.radians(LOOK_DOWN_DEG):
            for d in out_dir:
                end = start + LOOK_M * np.array([d[0] * np.cos(down), d[1] * np.cos(down), -np.sin(down)])
                free = ~hits(start, end, solid, tree, ON_FACE_M)
                # a ray that ends under the model has run along inside a fill or a girder, closed all round: not out
                k, j = roof.query(shapely.points(end[free][:, :2]), predicate="intersects")
                inside = np.zeros(int(free.sum()), bool)
                inside[k[every[j][:, :, 2].max(1) > end[free][k, 2]]] = True
                # one that ends under the ground left the fill through a hole in it, where a street's own surface lies: no one stands there
                # and off every ground, over the bay, one that ends under its surface is under water
                under = np.fmax(terrain.height(end[free][:, :2]), filled(end[free][:, :2]))
                inside |= end[free][:, 2] < np.where(np.isnan(under), WATER_M, under)
                seen[np.flatnonzero(free)[~inside]] = True
        cell = np.floor(mid[seen, :2] / OPEN_CELL_M).astype(int)
        keys, inv = np.unique(cell, axis=0, return_inverse=True)
        sums = np.bincount(inv.ravel(), area[seen], len(keys))
        for k in np.flatnonzero(sums >= OPEN_LEAST_M2):
            out.append((path.name, ((keys[k] + 0.5) * OPEN_CELL_M).round(1).tolist(), round(float(sums[k]))))
    return out


def check() -> None:
    a, b = np.array([[0.0, 0], [4, 0]]), np.array([[4.0, 0], [8, 0]])  # one line in two pieces
    assert loose_ends(a, b).tolist() == [0, 3], "a line's two outer ends, not its joint"
    a, b = np.array([[0.0, 0], [12, 0]]), np.array([[3.0, 0], [15, 0]])  # two dashes 9 m apart
    assert loose_ends(a, b).tolist() == [0, 3], "the gap between dashes is no end"
    class Along:  # every piece is a street line
        def along(self, a, b):
            return np.ones(len(a), bool)
    seam = loose_paint(np.array([[0.0, 0], [10, 0]]), np.array([[10.0, 0], [20, 0]]), np.zeros((0, 2)),
                       lambda xy: np.ones(len(xy), bool), cKDTree([[500.0, 500]]), Along())
    assert sorted(xy[0] for _, xy in seam) == [0.0, 20.0], "a line running on into the next tile has no end at the seam"
    flat = np.array([[0.0, 0], [10, 0], [0, 10]])
    layers = np.stack([np.column_stack([flat, np.full(3, z)]) for z in (1.0, 5.0, 2.0)])  # far ground sunk under the near
    assert Terrain(layers).height(np.array([[1.0, 1], [20, 20]]))[0] == 5.0, "the highest ground counts"
    deck = np.array([[[0.0, -5, 0], [0, 5, 0], [0, 0, 5]]])  # a wall across x = 0 and a ray starting 5 cm in front of it
    tree = shapely.STRtree(shapely.polygons(deck[..., :2]))
    ray = np.array([[-0.05, 0, 1]]), np.array([[-10.0, 0, 1]])
    assert not hits(*ray, deck, tree)[0] and hits(*ray, deck, tree, ON_FACE_M)[0], "a face just behind the start counts"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--list")
    ap.add_argument("--skip-bridges", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--freeway-dir", default=str(ROOT / "assets/sf/open_air"), help="freeway_*.glb from here, e.g. a stage folder")
    args = ap.parse_args()
    if args.check:
        check()
        print("roads_osm_check checks pass")
        return
    line = rg.Line()
    every = json.loads((rg.OUT / "tiles.json").read_text())["tiles"]
    tiles = [t for t in every if t["name"].startswith("near") and (rg.OUT / f"{t['name']}_streets.npz").exists()]
    grounds = [dict(np.load(rg.OUT / f"{t['name']}.npz")) for t in tiles]
    strip = Strip(grounds)
    freeways = [p for p in sorted(Path(args.freeway_dir).glob("freeway_*.glb")) if ".web" not in p.name and "signs" not in p.name]
    ways, nodes = load(tiles, line)
    far = [p for pat in ("roads_*.glb", "far_strip_*.glb") for p in sorted((ROOT / "assets/sf/far_world").glob(pat)) if ".web" not in p.name]
    drawn = Drawn(tiles, freeways, far)
    roofs = roofed(tiles)
    walked = walk(ways, strip, drawn, roofs)
    missing, short = gaps(walked, ways)
    tracks = [shapely.LineString(np.array(json.loads(p.read_text())["points"])[:, 1:3]) for p in sorted((ROOT / "assets/sf").glob("centerline_*.json"))]
    crossed = crossings(ways, tracks, drawn)
    lifted = [w["xy"] for w in ways.values() if w["tags"].get("bridge", "no") != "no"]
    allowed = cKDTree(np.vstack([joints(ways, nodes), *lifted]))  # a line may stop where a bridge's deck takes over
    paint = paint_ends(tiles, strip, allowed, Axes(ways, lots(tiles, line)))
    # The near tiles place houses past their own ground too, on the far world's: their streets are looked for everywhere.
    front = houses(tiles, walk(ways, lambda at: np.ones(len(at), bool), drawn, roofs)) + far_houses(line, strip, drawn)
    opened = []
    if not args.skip_bridges:
        quads = [g["verts"][g["faces"]] for g in grounds]  # the near tiles' squares, as two triangles each
        near = np.concatenate([q[:, [0, 1, 2]] for q in quads] + [q[:, [0, 2, 3]] for q in quads])
        far_ground = [t for p in sorted((ROOT / "assets/sf/far_world").glob("ground_*.glb")) if ".web" not in p.name for _, _, t in meshes(p)]
        models = freeways + [p for p in sorted((ROOT / "assets/sf/far_world").glob("roads_*.glb")) if ".web" not in p.name]
        opened = open_decks(models, Terrain(np.concatenate([near, *far_ground]).astype(float)))
    public = lambda rows: [r for r in rows if r[1] != "service"]  # noqa: E731
    counts = {"missing": len(public(missing)), "missing_service": len(missing) - len(public(missing)),
              "short": len(public(short)), "short_service": len(short) - len(public(short)),
              "crossing": len(crossed), "paint": len(paint), "house": len(front), "open": len(opened)}
    print(json.dumps(counts))
    report = {"counts": counts, "missing": missing, "short": short, "crossing": crossed, "paint": paint, "house": front, "open": opened}
    if args.out:
        Path(args.out).write_text(json.dumps(report))
    if args.list:
        Path(args.list).write_text("\n".join(f"{k:9s} {r}" for k in report if k != "counts" for r in report[k]) + "\n")


if __name__ == "__main__":
    main()
