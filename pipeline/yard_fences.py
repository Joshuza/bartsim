"""Where the back and side yard fences beside the Red Line stand: on the lot lines. A lot line is a public record
and most East Bay and San Francisco yards are fenced along it; no source draws each fence, so that a yard HAS one is
ASSUMED, but for one line in eight left open.

  tools/lidar/.venv/bin/python pipeline/yard_fences.py [STRETCH [FOLDER [S0 ...]]]      one stretch, written elsewhere, some tiles

Reads the plans (data/open_air/<stretch>/plan_s*.json: outlines, ground), OSM's streets (data/open_air/cache/osm_*.json), the asphalt the
game draws (data/red_line/ground/near_*_streets.npz: run this after street_surfaces.py), the ground it draws (assets/sf/ground_red/near_s*.glb:
and after build_red_ground.py) and the lots:
  Alameda County, "Parcel Boundaries" (MacArthur to Albany)    services5.arcgis.com/ROBnTHSNjoZ2Wm1P, Parcels
  Contra Costa County Assessor, "Assessment Parcels" (El Cerrito, Richmond)    gis.cccounty.us, CCMAP/Assessment_Parcels_ArcPro
  San Francisco, "Parcels - Active and Retired", PDDL 1.0    data.sf.gov/d/acdm-wktn
  San Mateo County, "Active Parcels" (Daly City to San Bruno), as Foster City republishes it    services7.arcgis.com/CYn8XGt0yVlPlS5X
Only the shapes are asked for: no numbers, addresses or owners. The counties' own lines are kept in data/open_air/cache/lots.
Writes data/open_air/<stretch>/yard_fences.json: per tile, the fences' lines in the world frame, each with its lot's number, and
yard_things.json: per tile, what stands behind the houses (sheds, patios, decks, lawns, bins, planters, trampolines, tables, bushes).
No source lists those, so which yard has what is ASSUMED, drawn from the lot's number; each stands clear of every building and fence.
"""
import hashlib
import functools
import json
import ssl
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import certifi
import numpy as np
from shapely import STRtree, constrained_delaunay_triangles, points, polygons, prepare, Point
from shapely.geometry import LineString, Polygon, box, shape
from shapely.ops import unary_union

from build_centerline import ORIGIN, Frame
from check_flicker import read

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "blender"))
from clear_of_tracks import ground_at  # noqa: E402
import underpass_ground  # noqa: E402

OPEN_AIR, CACHE = ROOT / "data" / "open_air", ROOT / "data" / "open_air" / "cache" / "lots"
FRAME = Frame(*ORIGIN)
ARCGIS = {"alameda": "https://services5.arcgis.com/ROBnTHSNjoZ2Wm1P/arcgis/rest/services/Parcels/FeatureServer/0",
          "contra_costa": "https://gis.cccounty.us/arcgis/rest/services/CCMAP/Assessment_Parcels_ArcPro/MapServer/0",
          "san_mateo": "https://services7.arcgis.com/CYn8XGt0yVlPlS5X/arcgis/rest/services/San_Mateo_County___Active_Parcels/FeatureServer/0"}
SF = "https://data.sf.gov/resource/acdm-wktn.geojson"
STRETCHES = ("red_south", "red_north", "west_oakland")  # at Glen Park the line lies in a cut, below every yard
NEAR_M = {"red_south": 130.0}  # fences no farther from the track than this: past it the houses in front hide them
NEAR_ELSE_M = 85.0  # on the flat East Bay; Daly City climbs away from the line
LOT_M2 = (90.0, 1500.0)  # smaller is a strip of land, larger is flats, a school or a works
HOUSE_M2 = 420.0
RAILS_M = 5.0  # nothing nearer than this to a track's middle
WALL_M, STREET_M, BEHIND_M, LEAST_M = 0.5, 5.5, 1.0, 2.0
TWIN_M = 0.3  # two lots' own copies of one line lie no farther apart
IN_HEDGE = 0.8  # of a hedge's radius: a thing nearer its middle stands in it
DRAWN_M = 2.0  # a fence or a wall the world already has stands here
LANDMARK_M2 = 1000.0  # a landmark with a larger footprint than this is no house
OPEN_SHARE = 0.125
BARE_SHARE = 0.12  # and this share of the lots has no fence of its own
WORKS_M2, WORKS_LOT_M2 = 200.0, (300.0, 20000.0)  # a works' yard has a wire fence
YARD_M, YARD_M2 = 0.8, 14.0  # a yard's things keep this far from its lines; a smaller yard stays empty
# what, share of the yards, metres wide and deep, against the house (True) or the back lines (False)
THINGS = (("patio", 0.45, 4.2, 3.0, True), ("deck", 0.22, 3.6, 2.6, True), ("shed", 0.38, 2.6, 2.0, False), ("bins", 0.5, 2.0, 0.7, True), ("table", 0.25, 1.8, 1.8, True),
          ("trampoline", 0.07, 3.4, 3.4, False), ("planter", 0.3, 2.4, 1.1, False), ("planter", 0.18, 2.4, 1.1, False), ("pile", 0.12, 1.8, 1.0, False))
CELL_M = 4.0
OFF_GROUND_M = 0.3  # the builder knows the ground by its 10 m corners; at a tunnel mouth or a bank the drawn ground is this far off that, and nothing stands there
TILE_M = 520.0  # the next tile's streets reach into this one
PAVED_M, POLE_STEP_M, POLE_OUT_M = 0.4, 0.5, 7.0  # a fence ends and a pole stands this far off the asphalt; a pole is moved out in such steps, at most so far
POLED, POLE_EVERY_M, KERB_M, SPAN_M, POLE_CLEAR_M = 0.65, 38.0, 5.2, 62.0, 12.0  # the share of streets with poles; how far apart, from the street's middle, strung, from the tracks
POLE_OFF_CUT_M = 1.0  # and none stands nearer than this to the open cut of an underpass
FRONT_M = 12.0  # the street before a big landmark: no guessed pole stands there
POLE_OFF_FREEWAY_M = 1.0  # from the edge of a freeway, on the ground or on a deck
BUSHES, LAWN = (0, 5), 0.6  # bushes in a yard; the share of the yards with a lawn or bare earth of their own
PAGE = 2000


def get(url: str) -> dict:
    path = CACHE / f"{hashlib.sha1(url.encode()).hexdigest()[:16]}.json"
    if not path.exists():
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=90, context=ssl.create_default_context(cafile=certifi.where())) as r:
            data = json.loads(r.read())
        if "error" in data or "features" not in data:
            raise RuntimeError(f"{url}: {str(data)[:200]}")
        path.write_text(json.dumps(data))
        time.sleep(0.4)
    return json.loads(path.read_text())


def lots(source: str, box: tuple[float, float, float, float]) -> list[Polygon]:
    """The lots that touch box (x0, y0, x1, y1), in the world frame."""
    (lon0, lat0), (lon1, lat1) = FRAME.lonlat(np.array([box[:2], box[2:]])).round(6)
    found, start = [], 0
    while True:
        if source == "sf":
            q = {"$select": "shape", "$where": f"active=true and within_box(shape,{lat1},{lon0},{lat0},{lon1})", "$limit": PAGE, "$offset": start, "$order": ":id"}
            page = get(f"{SF}?{urllib.parse.urlencode(q)}")["features"]
        else:
            q = {"geometry": f"{lon0},{lat0},{lon1},{lat1}", "geometryType": "esriGeometryEnvelope", "inSR": 4326, "outSR": 4326, "where": "1=1",
                 "spatialRel": "esriSpatialRelIntersects", "outFields": "", "returnGeometry": "true", "f": "geojson", "resultOffset": start, "resultRecordCount": PAGE}
            page = get(f"{ARCGIS[source]}/query?{urllib.parse.urlencode(q)}")["features"]
        found += page
        start += len(page)
        if len(page) < PAGE:
            break
    out = []
    for f in found:
        if not f["geometry"]:
            continue
        shp = shape(f["geometry"])
        for part in getattr(shp, "geoms", [shp]):
            ll = np.array(part.exterior.coords)[:, :2]
            out.append(Polygon(FRAME.en(ll[:, ::-1])).buffer(0))
    return [p for p in out if p.geom_type == "Polygon" and not p.is_empty]


def sources(stretch: str, s0: float) -> tuple[str, ...]:
    if stretch in ("red_north", "west_oakland"):
        return ("alameda",) if s0 < 34000 else ("alameda", "contra_costa")
    return ("san_mateo", "sf")


def streets(stretch: str) -> STRtree:
    """The middle lines of the streets, without paths, alleys and driveways."""
    data = json.loads((OPEN_AIR / "cache" / f"osm_{stretch}.json").read_text())
    nodes = {e["id"]: (e["lat"], e["lon"]) for e in data["elements"] if e["type"] == "node"}
    lines = []
    for e in data["elements"]:
        if e["type"] != "way" or e.get("tags", {}).get("highway") not in ("primary", "secondary", "tertiary", "residential", "unclassified", "living_street", "trunk"):
            continue
        ll = [(p["lat"], p["lon"]) for p in e["geometry"]] if "geometry" in e else [nodes[n] for n in e["nodes"] if n in nodes]
        if len(ll) > 1:
            lines.append(LineString(FRAME.en(np.array(ll))))
    return STRtree(lines)


def rails() -> STRtree:
    lines = []
    for path in (ROOT / "assets" / "sf").glob("centerline_red*.json"):
        pts = np.array(json.loads(path.read_text())["points"], float)
        lines += [LineString(pts[k:k + 51, 1:3]) for k in range(0, len(pts) - 1, 50)]
    return STRtree(lines)


@functools.lru_cache(maxsize=1)
def side_rails() -> STRtree:
    """The yard, pocket and side tracks: two fences stood across those at Colma."""
    return STRtree([LineString(np.array(json.loads(path.read_text())["points"], float)[:, 1:3])
                    for path in sorted((ROOT / "data" / "red_line" / "corridor").glob("track_*.json"))])


def drawn(stretch: str) -> STRtree:
    """The fences and walls along the line that have their own models (osm_fences.py, the walls' plan), and the fronts of the
    big buildings that have one: the shops under a cinema have no garden fence."""
    marks = json.loads((ROOT / "assets/landmarks/landmarks.json").read_text())["landmarks"]
    rings = [np.array(r)[:, :2] for m in marks for r in m["hide"] if len(r) > 3]
    lines = [LineString([*r, r[0]]) for r in rings if Polygon(r).area > LANDMARK_M2]
    for name in ("fences", "walls"):
        path = OPEN_AIR / stretch / f"{name}.json"
        rows = json.loads(path.read_text())[name] if path.exists() else []
        lines += [LineString(np.array(r["points"], float)[:, :2]) for r in rows if len(r["points"]) > 1]
    return STRtree(lines)


def asphalt(s0: float):  # noqa: ANN201
    """The streets, driveways and car parks the game draws round a tile (street_surfaces.py), as one shape."""
    found = []
    for path in (ROOT / "data" / "red_line" / "ground").glob("near_s*_streets.npz"):
        if abs(float(path.stem.split("_s")[1].split("_")[0]) - s0) > TILE_M:
            continue
        with np.load(path) as made:
            at = made["road_v"][made["road_t"]][:, :, :2].astype(float) if len(made["road_t"]) else np.zeros((0, 3, 2))
        found += list(polygons(at))
    return unary_union([f for f in found if f.is_valid and f.area > 1e-4])


@functools.lru_cache(4)
def ground_drawn(name: str) -> np.ndarray | None:
    """(n, 3, 3) the ground's triangles in one near tile of the game."""
    path = ROOT / "assets" / "sf" / "ground_red" / f"{name}.glb"
    if not path.exists():
        return None
    tris, mat, names, _ = read(path)
    mine = [k for k, (n, _) in enumerate(names) if n == f"red_ground_{name}"]
    return np.stack([tris[..., 0], -tris[..., 2], tris[..., 1]], -1)[np.isin(mat, mine)].astype(float)


def grounded(s0: float):  # noqa: ANN201
    """Tells which places (n, 2) lie on ground the game draws at the height the builder takes for it (clear_of_tracks.ground_at)."""
    tris = np.concatenate([t for d in (-500, 0, 500) if (t := ground_drawn(f"near_s{s0 + d:.0f}")) is not None] or [np.zeros((0, 3, 3))])
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    det = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    flat = np.abs(det) > 1e-6
    a, b, c, det = a[flat], b[flat], c[flat], det[flat]
    tree = STRtree(polygons(tris[flat][:, :, :2]))

    def level(at: np.ndarray) -> np.ndarray:
        at = np.asarray(at, float).reshape(-1, 2)
        i, j = tree.query(points(at), predicate="intersects")
        x, y = (at[i] - c[j, :2]).T
        u = ((b[j, 1] - c[j, 1]) * x + (c[j, 0] - b[j, 0]) * y) / det[j]
        v = ((c[j, 1] - a[j, 1]) * x + (a[j, 0] - c[j, 0]) * y) / det[j]
        high = np.full(len(at), -np.inf)
        np.maximum.at(high, i, u * a[j, 2] + v * b[j, 2] + (1 - u - v) * c[j, 2])
        own = np.array([np.nan if (h := ground_at(*p)) is None else h for p in at], float)
        return np.abs(own - high) <= OFF_GROUND_M

    return level


def on_ground(line: LineString, level) -> list[LineString]:  # noqa: ANN001
    """The parts of a straight line that stand on the drawn ground."""
    n = max(2, int(line.length / 0.5) + 1)
    at = np.array([line.interpolate(v, normalized=True).coords[0] for v in np.linspace(0, 1, n)])
    good = level(at)
    good = good & np.append(good[1:], True) & np.append(True, good[:-1])  # a step back from the edge
    cut = np.flatnonzero(np.diff(np.concatenate([[0], good.astype(int), [0]])))
    return [LineString([at[a], at[b - 1]]) for a, b in zip(cut[::2], cut[1::2]) if b - 1 > a]


def far(tree: STRtree, what) -> float:  # noqa: ANN001
    return float(tree.query_nearest(what, return_distance=True)[1].min(initial=1e9))


def fenced(lot: Polygon, house: Polygon, roads: STRtree) -> list[LineString]:
    """The part of a lot's edge behind the street front of its house."""
    line = far(roads, house) + BEHIND_M
    edge = np.array(lot.simplify(0.15).exterior.coords)
    out = []
    for p, q in zip(edge[:-1], edge[1:]):
        length = float(np.hypot(*(q - p)))
        if length < LEAST_M:
            continue
        t = np.linspace(0, 1, max(2, int(length / 0.5) + 1))
        on = roads.query_nearest(points(p + (q - p) * t[:, None]), return_distance=True, all_matches=False)[1] > max(line, STREET_M)
        cut = np.flatnonzero(np.diff(np.concatenate([[0], on.astype(int), [0]])))
        out += [LineString([p + (q - p) * t[a], p + (q - p) * t[b - 1]]) for a, b in zip(cut[::2], cut[1::2]) if b - 1 > a]
    return out


def straight(shp) -> list[LineString]:  # noqa: ANN001
    if shp.is_empty:
        return []
    return [LineString(two) for part in getattr(shp, "geoms", [shp]) if part.geom_type == "LineString" for two in zip(part.coords[:-1], part.coords[1:])]


def yard_of(lot: Polygon, house: Polygon, roads: STRtree, solid) -> Polygon | None:  # noqa: ANN001
    """The open ground behind the middle of a house, clear of its lot's lines and of everything built."""
    middle = np.array(house.centroid.coords[0])
    street = roads.geometries[roads.query_nearest(house.centroid, all_matches=False)[0]]
    near = np.array(street.interpolate(street.project(house.centroid)).coords[0])
    back = (middle - near) / max(float(np.hypot(*(middle - near))), 1e-6)
    side = np.array([-back[1], back[0]])
    behind = Polygon([middle + side * 60, middle - side * 60, middle - side * 60 + back * 120, middle + side * 60 + back * 120])
    left = lot.buffer(-YARD_M).intersection(behind).difference(solid.buffer(YARD_M / 2)).buffer(-0.4).buffer(0.4)
    left = max(getattr(left, "geoms", [left]), key=lambda g: g.area)
    return left if left.geom_type == "Polygon" and left.area > YARD_M2 else None


def freeways(stretch: str) -> list:
    """The ground every carriageway of a freeway takes, decks too: a pole under one would stand up through its lanes."""
    ways = json.loads((OPEN_AIR / stretch / "freeway.json").read_text())["carriageways"]
    return [LineString([p[:2] for p in w["points"]]).buffer(w["width"] / 2, cap_style="flat") for w in ways if len(w["points"]) > 1]


def utility(roads: STRtree, area, solid: STRtree, line: STRtree, near: float, paved, level, freeway: STRtree) -> list[dict]:  # noqa: ANN001
    """Wooden poles along one side of the residential streets and the spans of wire between them. OSM has hardly any of the East Bay's
    and Daly City's; that a street has them, their side and their spacing are ASSUMED. No span comes near the tracks or over a freeway."""
    out, at, way = [], [], []
    for street in (roads.geometries[k] for k in roads.query(area)):
        seed = int(abs(street.centroid.x) * 7 + abs(street.centroid.y) * 3)
        if seed % 100 >= 100 * POLED or street.length < POLE_EVERY_M / 2:
            continue
        n = max(1, round(street.length / POLE_EVERY_M))
        for k in range(n):
            here = street.length * (k + 0.5) / n
            a, b = (np.array(street.interpolate(v).coords[0]) for v in (max(0, here - 1), min(street.length, here + 1)))
            along = (b - a) / max(float(np.hypot(*(b - a))), 1e-6)
            out_way = np.array([-along[1], along[0]]) * (1 if seed // 100 % 2 else -1)
            p = next((q for out_m in np.arange(KERB_M, KERB_M + POLE_OUT_M, POLE_STEP_M) if paved.distance(points(q := (a + b) / 2 + out_way * out_m)) >= PAVED_M), None)
            if p is None:
                continue
            spot = points(*p)
            if not POLE_CLEAR_M < far(line, spot) < near or far(solid, spot) < 1.2 or far(freeway, spot) < POLE_OFF_FREEWAY_M or far(roads, spot) < KERB_M - 0.6 or not level(p)[0] or at and np.hypot(*(np.array(at) - p).T).min() < 12:
                continue
            at.append(p)
            way.append(along)
            out.append({"k": "pole", "x": round(float(p[0]), 2), "y": round(float(p[1]), 2), "turn": round(float(np.arctan2(along[1], along[0])), 3), "height": round(9.5 + seed % 5 * 0.5 + k % 2 * 0.3, 1), "seed": seed % 9973})
    strung = set()
    for i, p in enumerate(at):
        for sign in (1, -1):
            to = np.array(at) - p
            long = np.hypot(*to.T)
            ahead = to @ (sign * way[i]) > 0.97 * long
            ok = np.flatnonzero(ahead & (long > 12) & (long < SPAN_M) & (np.abs(np.array(way) @ way[i]) > 0.9))
            if len(ok):
                j = int(ok[np.argmin(long[ok])])
                if (min(i, j), max(i, j)) not in strung and far(line, LineString([p, at[j]])) > POLE_CLEAR_M and far(freeway, LineString([p, at[j]])) > POLE_OFF_FREEWAY_M:
                    strung.add((min(i, j), max(i, j)))
                    out.append({"k": "wires", "a": out[i], "b": out[j], "seed": out[i]["seed"], "away": round(far(line, LineString([p, at[j]])), 1)})
    return out


def flat_pieces(shp: Polygon) -> list:
    """A yard cut along a CELL_M grid into triangles, so that its lawn can follow the ground."""
    x0, y0, x1, y1 = shp.bounds
    cells = [box(x, y, x + CELL_M, y + CELL_M).intersection(shp) for x in np.arange(x0, x1, CELL_M) for y in np.arange(y0, y1, CELL_M)]
    return [[[round(v, 2) for v in q] for q in t.exterior.coords[:3]] for c in cells if c.area > 0.3 for g in getattr(c, "geoms", [c]) if g.geom_type == "Polygon" for t in constrained_delaunay_triangles(g).geoms]


def things(lot: Polygon, house: Polygon, yard: Polygon, solid, seed: int) -> list[dict]:  # noqa: ANN001
    """What stands in one yard; each thing on ground nothing else has taken."""
    rng = np.random.default_rng(seed)
    r = np.array(house.minimum_rotated_rectangle.exterior.coords)
    turn = float(np.arctan2(*(r[1] - r[0])[::-1]))
    c, s = np.cos(turn), np.sin(turn)
    left, out = yard, []
    x0, y0, x1, y1 = yard.bounds
    if rng.random() < LAWN:
        out.append({"k": "lawn" if rng.random() < 0.65 else "earth", "tris": flat_pieces(yard.simplify(0.3))})
    has_shed = solid.difference(house.buffer(0.5)).intersection(yard.buffer(2.0)).area > 6.0
    for kind, share, wide, deep, by_house in THINGS:
        if rng.random() > share or kind == "shed" and has_shed or kind == "deck" and any(o["k"] == "patio" for o in out):
            continue
        wide, deep, across = wide * rng.uniform(0.8, 1.25), deep * rng.uniform(0.85, 1.2), rng.random() < 0.5
        w, d = (deep, wide) if across else (wide, deep)
        corners = np.array([[-w, -d], [w, -d], [w, d], [-w, d]]) / 2 @ np.array([[c, s], [-s, c]])
        spots = [Polygon(corners + at) for at in rng.uniform((x0, y0), (x1, y1), (60, 2))]
        spots = [q for q in spots if left.contains(q)]
        if not spots:
            continue
        best = min(spots, key=(lambda q: q.distance(house)) if by_house else (lambda q: q.distance(lot.exterior)))
        left = left.difference(best.buffer(0.35))
        out.append({"k": kind, "x": round(best.centroid.x, 2), "y": round(best.centroid.y, 2), "w": round(w, 2), "d": round(d, 2), "turn": round(turn, 3)})
        if left.is_empty:
            break
    inner = lot.buffer(-YARD_M - 0.3)  # a lot with a waist falls in two: its larger part
    edge = max(getattr(inner, "geoms", [inner]), key=lambda g: g.area).exterior
    for t in rng.random(int(rng.integers(*BUSHES))):
        at = edge.interpolate(t, normalized=True)
        if yard.buffer(0.5).contains(at) and left.buffer(0.3).contains(at):
            high = float(rng.uniform(0.8, 2.6))
            out.append({"k": "bush", "x": round(at.x, 2), "y": round(at.y, 2), "height": round(high, 2), "radius": round(high * float(rng.uniform(0.4, 0.7)), 2)})
    return [{**o, "seed": seed} for o in out]


def tile(plan: dict, source: tuple, roads: STRtree, line: STRtree, near: float, there: STRtree, paved, level, freeway: STRtree) -> tuple[list[dict], list[dict]]:  # noqa: ANN001
    shapes = [Polygon(b["outline"]).buffer(0) for b in plan["buildings"] if b.get("outline") and len(b["outline"]) > 2]
    close = [b for b in shapes if far(line, b) < near]
    if not close:
        return [], []
    every, all_, homes = STRtree(shapes), unary_union(shapes), [b for b in close if 25 < b.area < HOUSE_M2]
    box = unary_union(close).bounds
    out, taken, stuff = [], [], []
    works = [Polygon(b["outline"]).buffer(0) for b in plan["buildings"] if b.get("outline") and len(b["outline"]) > 2 and b.get("works")]
    works = [w for w in works if w.area > WORKS_M2 and far(line, w) < near]
    index = STRtree(homes) if homes else None
    for lot in (p for name in source for p in lots(name, box)):
        if far(line, lot) > near:
            continue
        mine = [homes[k] for k in index.query(lot) if homes[k].intersection(lot).area > 0.6 * homes[k].area] if index is not None and LOT_M2[0] < lot.area < LOT_M2[1] else []
        wire = False
        if not mine and WORKS_LOT_M2[0] < lot.area < WORKS_LOT_M2[1]:
            mine = [w for w in works if w.intersection(lot).area > 0.6 * w.area]
            wire = bool(mine)
        if not mine:
            continue
        house = max(mine, key=lambda h: h.area)
        seed = int(abs(house.centroid.x) * 10) % 9973
        if not wire:
            solid = unary_union([shapes[k] for k in every.query(lot)])
            yard = yard_of(lot, house, roads, solid.union(paved.intersection(lot.buffer(YARD_M))))
            if yard is not None and far(line, yard) > RAILS_M:
                stuff += [{**o, **({"away": round(far(line, points(o["x"], o["y"])), 1)} if o["k"] == "bush" else {})} for o in things(lot, house, yard, solid, seed)]
            if (seed * 37 + 11) % 1000 < 1000 * BARE_SHARE:
                continue
        before = STRtree(taken)
        for seg in fenced(lot, house, roads):
            middle = seg.interpolate(0.5, normalized=True)
            if (int(abs(middle.x) * 7) + int(abs(middle.y) * 13)) % 1000 < 1000 * OPEN_SHARE:
                continue
            others = [taken[k] for k in before.query(seg.buffer(TWIN_M))]
            left = seg.difference(unary_union(others).buffer(TWIN_M)) if others else seg
            left = left.difference(unary_union([shapes[k] for k in every.query(left.buffer(2.0))]).buffer(WALL_M))
            left = left.difference(unary_union([there.geometries[k] for k in there.query(seg.buffer(DRAWN_M))]).buffer(DRAWN_M))
            left = left.difference(paved.intersection(left.buffer(2.0)).buffer(PAVED_M))
            for piece in (part for whole in straight(left) for part in on_ground(whole, level)):
                if piece.length < LEAST_M or min(far(line, piece), far(side_rails(), piece)) < RAILS_M:
                    continue
                out.append({"p": [round(v, 2) for v in piece.coords[0]], "q": [round(v, 2) for v in piece.coords[-1]],
                            "seed": seed, "d": round(far(line, piece), 1), **({"wire": 1} if wire else {})})
                taken.append(piece)
    stuff = [{**o, "tris": [t for t, ok in zip(o["tris"], level(np.mean(o["tris"], axis=1))) if ok]} if o.get("tris") else o for o in stuff]
    stuff = [o for o in stuff if "x" not in o or level([o["x"], o["y"]])[0]]
    return out, stuff + utility(roads, unary_union(close).envelope, every, line, near, paved, level, freeway)


def out_of_hedges(yard: list[dict], s0: float) -> list[dict]:
    """The things but those inside a hedge of pipeline/verge_growth.py: a wood pile's side flickered in the leaves."""
    path = OPEN_AIR / "ground" / f"near_s{s0:.0f}_growth.json"
    hedges = [t for t in json.loads(path.read_text())["shrubs"] if t["species"] == "hedge"] if path.exists() else []
    return [o for o in yard if "x" not in o or all(np.hypot(o["x"] - t["x"], o["y"] - t["y"]) > IN_HEDGE * t["radius"] for t in hedges)]


def before_big_landmarks():  # noqa: ANN201
    """The ground of the big buildings that have their own model, and the street before them."""
    marks = json.loads((ROOT / "assets/landmarks/landmarks.json").read_text())["landmarks"]
    prints = [unary_union([Polygon(np.array(r)[:, :2]).buffer(0) for r in m["hide"] if len(r) > 3]) for m in marks if m["hide"]]
    return unary_union([p for p in prints if p.area > LANDMARK_M2]).buffer(FRONT_M)


def off_landmarks(yard: list[dict], fronts) -> list[dict]:  # noqa: ANN001
    """The things but the poles before a big landmark, and their wires. Poles are a guess, and the photos of Mayfair Station show none."""
    on = lambda p: fronts.covers(Point(p["x"], p["y"]))  # noqa: E731
    return [o for o in yard if not (o["k"] == "pole" and on(o) or o["k"] == "wires" and (on(o["a"]) or on(o["b"])))]


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    line, only = rails(), [float(v) for v in sys.argv[3:]]
    to = Path(sys.argv[2]) if len(sys.argv) > 2 else OPEN_AIR
    fronts = before_big_landmarks().union(underpass_ground.Road().open().buffer(POLE_OFF_CUT_M))  # nor in 7th Street's cut
    for stretch in sys.argv[1:2] or STRETCHES:
        roads, done, yards, there, freeway = None, {}, {}, drawn(stretch), STRtree(freeways(stretch))
        for path in sorted((OPEN_AIR / stretch).glob("plan_s*.json")):
            s0 = float(path.stem.split("_s")[1])
            if only and s0 not in only:
                continue
            roads = roads or streets(stretch)
            paved = asphalt(s0)
            prepare(paved)
            done[f"{s0:.0f}"], yards[f"{s0:.0f}"] = tile(json.loads(path.read_text()), sources(stretch, s0), roads, line, NEAR_M.get(stretch, NEAR_ELSE_M), there, paved, grounded(s0), freeway)
            yards[f"{s0:.0f}"] = off_landmarks(out_of_hedges(yards[f"{s0:.0f}"], s0), fronts)
            print(stretch, s0, len(done[f"{s0:.0f}"]), "fences", round(sum(np.hypot(*np.subtract(f["p"], f["q"])) for f in done[f"{s0:.0f}"])), "m", len(yards[f"{s0:.0f}"]), "things", flush=True)
        if done:
            (to / stretch).mkdir(parents=True, exist_ok=True)
            (to / stretch / "yard_fences.json").write_text(json.dumps(done))
            (to / stretch / "yard_things.json").write_text(json.dumps(yards))


if __name__ == "__main__":
    main()
