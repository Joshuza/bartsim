"""The railroad beside BART at Richmond: the Union Pacific Martinez Subdivision's tracks, the Amtrak
island platform and its canopy, the fences between the two systems and BART's Richmond Yard north of
the station, from OpenStreetMap and the USGS 3DEP lidar.

Run with the lidar environment after pipeline/open_air_lidar.py and open_air_ground.py --fetch (whose
OSM ground caches, data/open_air/cache/ground_near_s<a>.json, hold every railway way near the track):
  tools/lidar/.venv/bin/python pipeline/open_air_rail.py [--check]
then build it: ... blender/build_open_air_rail.py

What the sources say:
  Wikipedia, "Richmond station (California)": the Amtrak platform is "an island platform served by
    two of the three tracks of the Union Pacific Railroad Martinez Subdivision", west of BART's.
  subwaynut.com/california/bart/richmond: "just west of it with grass, trees and a chain-linked fence
    separating the two systems that are both at similar levels basically at a grade on slight
    embankments", and "the tracks continue north to the Richmond Yard beyond the station".
  subwaynut.com/california/amtrak/richmond (photos of 2013): "In the middle of the platform covering
    about one to two cars is a teal colored canopy held up by modern supports", over the stairs to the
    underpass and "the windscreened waiting area in the middle of the platform"; "most of the platform
    is bare with white lampposts". greatamericanstations.com/stations/RIC calls the canopy "gently
    concave". Photos 1 and 4 show the roof's edges curving up over cream slats on teal trusses.
  OSM: the tracks (way 35677078 and the others, gauge=1435), the platform (way 155227274), the yard
    (way 1355060322, "BART Richmond Yard", its tracks railway=subway service=yard, gauge=1676).
What the lidar gives (USGS_LPC_CA_NoCAL_Wildfires_B5b_2018): the height of every track bed (its
bare-earth model along the way; on a bridge, the running median of the surface model, as
open_air_freeway.road_height), the platform's top, and the canopy, the lift tower and the lamp posts
standing on it (cells of the surface model over the platform, by height above its top).
The fence at the station: OSM maps none there. The lidar's surface model shows a thin line 1.4 to
3.4 m tall about FENCE_OUT_M outside BART's west track at s 41800, 41850, 41960 and 42080, where
subwaynut's chain-link fence stands, so it is drawn there for the platform's length.

Reads  data/open_air/red_north/lidar_s*.npz, the OSM ground caches above, data/open_air/cache/osm_red_north.json.
Writes data/open_air/red_north/rail.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import shapely
from scipy.ndimage import median_filter
from scipy.spatial import cKDTree
from shapely.geometry import LineString, MultiPoint, Polygon

import build_centerline as bc
import open_air_data as oa
import red_line_ground as rg
from open_air_freeway import resample, road_height, sample
from open_air_plan import Tile
from drawn_surface import STRUCTURE, DrawnSurface

sys.path.insert(0, str(bc.ROOT / "blender"))
from fresh import loaded_hash, stamp  # noqa: E402  (each output's stamp, read by the builds)
loaded_hash(Path(__file__))  # the code that runs is the code the stamps name

# Where freight runs beside BART, by open-air stretch: the s range, and the Amtrak platform's OSM way where
# there is one. Richmond: the Martinez Subdivision and a siding from s 39121 (from OSM). West Oakland: the UP Niles Subdivision main and 30 to 40 yard and spur tracks from s 17500 to 21000
# (ground_near_s18500 to s20500 caches).
RAIL = {"red_north": {"s": (39100.0, float("inf")), "platform": 155227274},
        "west_oakland": {"s": (17000.0, 21000.0), "platform": None},  # from 17000: the yard tracks ran to s 17500 and stopped in the open
        # Caltrain's two tracks beside our tunnel, on from where Millbrae's station model stops drawing them.
        # Past s -16500 they leave us for San Bruno's own Caltrain station. Fences there are pipeline/osm_fences.py's.
        "red_millbrae": {"s": (-18349.53, -14000.0), "platform": None, "tie": "concrete", "fences": False,
                         "join": {826634055: (15.3, 0.68), 826634052: (21.8, 0.68)}}}
ONE_BED_M, TWO_BEDS_M = 2.9, 4.4  # tracks nearer than the first share one height, beyond the second each keeps its own
JOIN_M = 80.0  # a track that a station model begins moves over from the station's place to the mapped one in this length
STRETCH = "red_north"  # main() sets these from --stretch
S0, S1 = RAIL[STRETCH]["s"]
SAMPLE_M = 2.5  # along each track; short enough that the rails follow the yard's turnouts
SMOOTH_SAMPLES = 9  # a 22.5 m running median of the bare earth along a bed on the ground
MAX_GRADE = 0.02  # over this a dip is a street below, not track (main lines stay under 1 in 50; a yard is flatter)
CLEAR_M = 2.5  # yard track this close to one of the sim's own tracks is the sim's track (its station model draws it)
UNDER_M = 5.0  # unless our rail runs this far over the ground there: the freight track passes below our viaduct
LINK_M = CLEAR_M + SAMPLE_M  # a track cut off at CLEAR_M ends at most one sample further from the track it met
BART_GAUGE = 1676  # mm; those ways are the sim's own tracks wherever they come this near
# Where the map ends a freight track and nothing joins it, the bed and rails run down into the dirt over BURY_M, to BURY_UNDER_M
# under the ground: the aerial photo shows bare dirt and weeds past such ends near West Oakland, and no buffer stop. ASSUMED sizes.
BURY_M, BURY_UNDER_M = 12.0, 0.45
RAILS = {"rail", "subway", "light_rail", "siding", "spur"}  # railway=yard is the outline of a yard, not a track
FENCE_STEP_M = 3.0
# A mapped fence stops this far short of either track's centre where it would stand at train height
# (OSM draws the yard's and I-80's fence lines straight over BART's tracks at s 39381 and 40040,
# where the real ones end at the trackway). A fence on a deck FENCE_OVER_M or more over the rail runs on.
FENCE_CLEAR_M, FENCE_OVER_M = 2.5, 4.5
FENCE_H_M = 1.83  # blender/build_open_air_rail.py FENCE_M: how high an upright face must reach to cross a fence
SURFACE_BELOW_M, SURFACE_ABOVE_M = 5.0, 2.0  # where a fence foot looks for the drawn ground round the bare earth
SURFACE_PAD_M = 20.0
DOUBLE_M = 1.5  # an OSM fence this near a fence another model draws is that one (pipeline/check_fences.py DOUBLE_M)
FENCE_OUT_M = 3.0  # the station fence's line outside BART's west track (lidar, see the header)
STATION_FENCE_S = (41700.0, 42110.0)  # the platform's length and its ramps
# A chain-link fence also runs right of our track, at the ballast's toe past the third rail, from the
# platform to the end of the line: Red Line Cab Cam (yYVpPqd66FA) at 451 and 453 s, stopped at
# Richmond (coordinator; data/stations/red_survey/richmond/after_sheet.jpg). OSM does not map it and the
# lidar there is cluttered by the trains, so its line is ASSUMED from the frame: 4 m out.
EAST_FENCE_M, EAST_FENCE_S = 4.0, (41700.0, 42282.0)
# Where the ground under those two fences lies more than STREET_UNDER_M below BART's rail, a street or the
# station's underpass runs under the line, and the fence stops at its edges (followed down onto
# Macdonald Avenue, the underpass and the street at the north end, it stood across the lanes, s 41702 to 41766,
# 41866 to 41896 and 42078 to 42118). Lidar: 5 to 8 m there; 0.1 to 1.7 m elsewhere along both fences.
STREET_UNDER_M = 2.5
CANOPY_H = (3.5, 5.5)  # a canopy cell stands this high over the platform's top (lidar: 4.1 to 4.5 m)
TOWER_MIN_H = 6.0  # the lift tower: everything taller (lidar: 9.1 to 9.7 m)
LAMP_MAX_M2 = 1.5  # a cluster of canopy-high cells smaller than this is a lamp post
# A track's centre stays this far from the platform's edge. OSM draws way 35677078 within 0.8 m of the
# platform, so its rail would run into the slab; the outline is trimmed back instead. ASSUMED 5 ft 4 in:
# CPUC General Order 26-D section 3.4 sets 7 ft 6 in only for platforms higher than 8 in over the rail.
EDGE_M = 1.63
TACTILE_M = 0.61  # ADA 2010 Standards 810.5.2 and 705: a 24 in detectable warning along a platform edge


def kind_of(tags: dict) -> str | None:
    """main, siding or yard for a track this model draws; None for BART's own and everything else."""
    rail, service = tags.get("railway"), tags.get("service")
    if rail == "subway":
        return "yard" if service == "yard" else None
    if rail not in ("rail", "siding", "spur"):
        return None
    if service in ("yard",) or tags.get("usage") == "industrial":
        return "yard"
    return "siding" if service in ("siding", "spur") else "main"


def osm_ways(line: rg.Line) -> dict[int, dict]:
    """Every way of the ground caches north of S0 and of the stretch's own OSM request, by id."""
    out = {}
    for path in sorted(oa.CACHE.glob("ground_near_s*.json")):
        if path.name.endswith(".meta.json") or not S0 - oa.TILE_M <= float(path.stem.split("_s")[1]) <= S1 + oa.TILE_M:
            continue
        for e in json.loads(path.read_text()).get("elements", []):
            if e["type"] == "way" and len(e.get("geometry", [])) >= 2:
                out[e["id"]] = e
    for e in oa.osm(line, oa.STRETCHES[STRETCH])["elements"]:
        if e["type"] == "way" and len(e.get("geometry", [])) >= 2:
            out.setdefault(e["id"], e)
    return out


def other_tree(line: rg.Line) -> cKDTree:
    """The sim's other track, drawn beside our centreline at its offset, north of S0."""
    m = (line.s >= S0 - oa.MID_M) & (line.s <= S1 + oa.MID_M)
    t = line.t[m, :2] / np.linalg.norm(line.t[m, :2], axis=1, keepdims=True)
    return cKDTree(line.xy[m] + line.off[m, None] * np.column_stack([-t[:, 1], t[:, 0]]))


def runs(keep: np.ndarray) -> list[slice]:
    """The slices of consecutive True values at least two long."""
    edges = np.flatnonzero(np.diff(np.r_[0, keep.astype(int), 0]))
    return [slice(a, b) for a, b in zip(edges[::2], edges[1::2]) if b - a >= 2]


def bed_height(dsm: np.ndarray, dtm: np.ndarray, bridge: bool) -> np.ndarray:
    """The top of the ties along a track: the lidar's road height, smoothed along a bed on the ground."""
    z = road_height(dsm, dtm, bridge)
    z = z if bridge else median_filter(z, size=SMOOTH_SAMPLES, mode="nearest")
    # No dip steeper than a railroad climbs: a street under the line pulled the rails 6 m down into it, off the ends
    # of the ways beside the bridge and through gaps in the surface over it (s 41740 to 41776).
    x = SAMPLE_M * np.arange(len(z))
    return (z - MAX_GRADE * np.abs(x[:, None] - x)).max(axis=1)


def loose_ends(ways: dict[int, dict]) -> dict[int, tuple[bool, bool]]:
    """For each rail way, whether its first and its last point join no other rail."""
    rails = {k: e for k, e in ways.items() if e["tags"].get("railway") in RAILS}
    seen = Counter(n for e in rails.values() for n in e["nodes"])
    return {k: (seen[e["nodes"][0]] == 1, seen[e["nodes"][-1]] == 1) for k, e in rails.items()}


def buried(z: np.ndarray, dtm: np.ndarray, first: bool, last: bool) -> np.ndarray:
    """The bed's heights with a loose first or last end run down under the ground."""
    at, over = np.arange(len(z)) * SAMPLE_M, min(BURY_M, (len(z) - 1) * SAMPLE_M / 3)
    near = np.minimum(at if first else np.inf, at[::-1] if last else np.inf)
    t = np.clip(1 - near / max(over, SAMPLE_M), 0, 1)
    t = t * t * (3 - 2 * t)
    # The ground it runs into is no higher than where the run down begins: a shed or a container the lidar's bare earth kept at
    # the very end of a way (OSM 36153374 at West Oakland, 1.2 m over the earth before it) left the end standing proud.
    ground = dtm.copy()
    k = int(round(over / SAMPLE_M))
    if first:
        ground[:k + 1] = np.minimum(ground[:k + 1], dtm[min(k, len(dtm) - 1)])
    if last:
        ground[len(dtm) - k - 1:] = np.minimum(ground[len(dtm) - k - 1:], dtm[max(len(dtm) - k - 1, 0)])
    return np.minimum(z, z * (1 - t) + (ground - BURY_UNDER_M) * t)


def side_tracks() -> dict[int, cKDTree]:
    """By OSM way, the points of the side track pipeline/red_corridor_tracks.py lays along it: this model leaves that length out."""
    points = {}
    for f in sorted((bc.DATA / "red_line" / "corridor").glob("track_*.json")):
        data = json.loads(f.read_text())
        for way in data.get("osm_way_ids", []):
            points.setdefault(way, []).extend(p[1:3] for p in data["points"])
    return {way: cKDTree(xy) for way, xy in points.items()}


def tracks(line: rg.Line, tiles: list[Tile], ways: dict[int, dict], other: cKDTree) -> list[dict]:
    out, loose, laid = [], loose_ends(ways), side_tracks()
    for e in ways.values():
        kind = kind_of(e["tags"])
        if kind is None:
            continue
        xy = resample(oa.way_xy(line, e["geometry"]), SAMPLE_M)
        d, at = line.tree.query(xy)
        ours = np.minimum(d, other.query(xy)[0])
        s = line.measure(xy)[0]
        dsm, dtm = sample(tiles, xy)
        over = (int(e["tags"].get("gauge", 1435)) != BART_GAUGE) & (line.u[at] - dtm >= UNDER_M)
        keep = (d <= oa.MID_M) & ((ours >= CLEAR_M) | over) & (s >= S0) & (s <= S1) & np.isfinite(dtm)
        if e["id"] in laid:
            keep &= laid[e["id"]].query(xy)[0] >= CLEAR_M
        bridge = e["tags"].get("bridge", "no") != "no"
        first, last = loose.get(e["id"], (False, False)) if not bridge and int(e["tags"].get("gauge", 1435)) != BART_GAUGE else (False, False)
        for sl in runs(keep):
            z = buried(bed_height(dsm[sl], dtm[sl], bridge), dtm[sl], first and sl.start == 0, last and sl.stop == len(xy))
            out.append({"osm_way": e["id"], "kind": kind, "bridge": bridge, "gauge": int(e["tags"].get("gauge", 1435)),
                        "s0": float(s[sl].min()), "s1": float(s[sl].max()), "s": np.round(s[sl], 1).tolist(),
                        "points": [[round(float(x), 2), round(float(y), 2), round(float(h), 2), round(float(g), 2), bool(n)]
                                   for (x, y), h, g, n in zip(xy[sl], z, dtm[sl], d[sl] <= oa.NEAR_M)]})
    return out


def without_links(found: list[dict], own: np.ndarray) -> list[dict]:
    """The tracks without BART's crossovers between two tracks the sim draws itself (points own): cut off at both, one is only loose
    rails in the gravel."""
    tree = cKDTree(own)
    return [t for t in found if t["gauge"] != BART_GAUGE or tree.query([t["points"][0][:2], t["points"][-1][:2]])[0].max() > LINK_M]


def join(line: rg.Line, t: dict, l: float, up: float) -> dict:
    """Track t begun at S0 where a station model ends it: l metres left of ours, tie tops up over our rail."""
    p = np.array([q[:4] for q in t["points"]], float)
    near = [q[4] for q in t["points"]]
    if np.linalg.norm(p[0, :2] - p_at(line, S0, l)) > np.linalg.norm(p[-1, :2] - p_at(line, S0, l)):
        p, near = p[::-1], near[::-1]
    start = np.r_[p_at(line, S0, l), np.interp(S0, line.s, line.u) + up]
    run = np.r_[0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]
    f = np.clip(1 - run / JOIN_M, 0, 1)
    f = f * f * (3 - 2 * f)
    p[:, :3] += f[:, None] * (start - p[0, :3])
    s = line.measure(p[:, :2])[0]
    s[0] = S0
    return {**t, "s": np.round(s, 1).tolist(),
            "points": [[round(float(v), 2) for v in q] + [n] for q, n in zip(p, near)]}


def level(found: list[dict]) -> list[dict]:
    """The tracks with one height where two run on one bed, at a switch: 5 cm apart, one's ballast lay in the other's tie tops."""
    done: list[dict] = []
    for t in found:
        p = np.array(t["points"], float)
        if done:
            before = np.concatenate([np.array(d["points"], float)[:, :3] for d in done])
            away, at = cKDTree(before[:, :2]).query(p[:, :2])
            f = np.clip((TWO_BEDS_M - away) / (TWO_BEDS_M - ONE_BED_M), 0, 1)
            p[:, 2] += f * (before[at, 2] - p[:, 2])
        done.append({**t, "points": [[*q[:2], round(float(z), 2), *q[3:]] for q, z in zip(t["points"], p[:, 2])]})
    return done


def p_at(line: rg.Line, s: float, l: float) -> np.ndarray:
    """x, y at l metres left of our track at s."""
    x, y = (np.interp(s, line.s, line.xy[:, k]) for k in (0, 1))
    tx, ty = (np.interp(s, line.s, line.t[:, k]) for k in (0, 1))
    return np.array([x - l * ty, y + l * tx])


def cells_in(tiles: list[Tile], poly: Polygon) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    parts = [t.cells(poly) for t in tiles]
    return np.vstack([p[0] for p in parts]), np.concatenate([p[1] for p in parts]), np.concatenate([p[2] for p in parts])


def clusters(xy: np.ndarray) -> list[Polygon]:
    """Groups of touching 0.5 m cells, largest first."""
    if not len(xy):
        return []
    merged = MultiPoint(xy).buffer(0.4)
    return sorted(getattr(merged, "geoms", [merged]), key=lambda p: -p.area)


def rect(poly: Polygon) -> list[list[float]]:
    """The four corners of the smallest rectangle round poly, counter-clockwise."""
    r = shapely.orient_polygons(poly.minimum_rotated_rectangle)
    return [[round(x, 2), round(y, 2)] for x, y in r.exterior.coords[:4]]


def tactile_strips(ring: np.ndarray) -> list[list[list[float]]]:
    """A TACTILE_M quad inside each edge of a counter-clockwise ring."""
    out = []
    for a, b in zip(ring[:-1], ring[1:]):
        t = (b - a) / max(np.linalg.norm(b - a), 1e-9)
        n = np.array([-t[1], t[0]]) * TACTILE_M
        out.append([[round(float(x), 2), round(float(y), 2)] for x, y in (a, b, b + n, a + n)])
    return out


def trimmed(poly: Polygon, tracks: list[dict]) -> Polygon:
    """poly less EDGE_M either side of every main line and siding, its largest piece kept."""
    lines = [LineString(np.array(t["points"])[:, :2]) for t in tracks if t["kind"] != "yard"]
    rest = poly.difference(shapely.union_all([g.buffer(EDGE_M, cap_style="flat") for g in lines])) if lines else poly
    return shapely.orient_polygons(max(getattr(rest, "geoms", [rest]), key=lambda g: g.area))


def platform(line: rg.Line, tiles: list[Tile], way: dict, tracks: list[dict]) -> dict:
    """The Amtrak island: its outline and top, and what stands on it, from the lidar."""
    poly = trimmed(Polygon(oa.way_xy(line, way["geometry"])), tracks)
    xy, z, g = cells_in(tiles, poly)
    top = float(np.median(g))
    h = z - top
    roof = clusters(xy[h > CANOPY_H[0]])[0]  # with the tower, which stands through the roof and would split it
    lamps = [c for c in clusters(xy[(h > CANOPY_H[0]) & (h < CANOPY_H[1])]) if c.area < LAMP_MAX_M2 and not c.intersects(roof)]
    on_roof = shapely.contains_xy(roof, xy[:, 0], xy[:, 1]) & (h > CANOPY_H[0]) & (h < CANOPY_H[1])
    tower = clusters(xy[h > TOWER_MIN_H])
    tower_top = float(z[h > TOWER_MIN_H][shapely.contains_xy(tower[0], *xy[h > TOWER_MIN_H].T)].max()) if tower else None
    ring = np.array(poly.exterior.coords)
    return {"osm_way": way["id"], "top": round(top, 2), "ring": ring[:-1].round(2).tolist(), "tactile": tactile_strips(ring),
            "canopy": {"corners": rect(roof), "edge": round(float(np.percentile(z[on_roof], 90)), 2),
                       "mid": round(float(np.percentile(z[on_roof], 25)), 2)},
            "tower": {"corners": rect(tower[0]), "top": round(tower_top, 2)} if tower else None,
            "lamps": [[round(c.centroid.x, 2), round(c.centroid.y, 2)] for c in lamps],
            "lamp_top": round(float(np.median([z[shapely.contains_xy(c, *xy.T)].max() for c in lamps])), 2) if lamps else None}


def fence_points(tiles: list[Tile], xy: np.ndarray, surface: DrawnSurface | None = None) -> list[list[list[float]]]:
    """The runs of a fence over the samples xy, each point [x, y, foot]. With surface (the drawn models, see
    drawn_surface) each foot stands on the drawn ground under it, found within SURFACE_BELOW_M under to
    SURFACE_ABOVE_M over the lidar's bare earth; a sample over a structure (a platform, a track bed, a station
    floor, a deck), over no drawn ground or within DOUBLE_M of another model's fence (a station's own) is left out,
    and a run breaks where an upright face (a wall, a column, a stair) crosses it (posts on the lidar's earth hung up to 1.6 m over the drawn ground or sank
    into it). Without surface the feet stand on the bare earth."""
    dtm = sample(tiles, xy)[1]
    ok = np.isfinite(dtm)
    if ok.sum() < 2:
        return []
    z = np.interp(np.arange(len(dtm)), np.flatnonzero(ok), dtm[ok])
    stand = np.ones(len(xy), bool)
    if surface is not None:
        z, made_of = surface.top(xy, z, SURFACE_BELOW_M, SURFACE_ABOVE_M)
        stand = np.isfinite(z) & np.array([not STRUCTURE.search(m) for m in made_of], bool) & ~surface.other_fence(xy, DOUBLE_M)
    pts = np.column_stack([xy, z])
    out = []
    for sl in runs(stand):
        run = [pts[sl.start]]
        for p in pts[sl.start + 1:sl.stop]:
            a = run[-1]
            if surface is not None and surface.crossing(a, p, min(a[2], p[2]), max(a[2], p[2]) + FENCE_H_M):
                out.append(run)
                run = [p]
            else:
                run.append(p)
        out.append(run)
    return [[[round(float(v), 2) for v in p] for p in r] for r in out if len(r) >= 2]


def surface_over(xys: list[np.ndarray]) -> DrawnSurface | None:
    """The drawn models within SURFACE_PAD_M of the fence samples of a stretch."""
    return DrawnSurface(np.concatenate(xys), SURFACE_PAD_M) if xys else None


def fence_on_track(ours: np.ndarray, ground: np.ndarray, rail: np.ndarray) -> np.ndarray:
    """Fence samples that would stand in the trains' way (FENCE_CLEAR_M, FENCE_OVER_M): ours is the
    distance to the nearer of BART's two tracks."""
    return (ours < FENCE_CLEAR_M) & ~(ground > rail + FENCE_OVER_M)


def on_the_bank(rail: np.ndarray, ground: np.ndarray) -> np.ndarray:
    """Samples of a station fence that stand on the line's bank, not over a street below it (STREET_UNDER_M)."""
    return ~(ground < rail - STREET_UNDER_M)


def fences(line: rg.Line, tiles: list[Tile], ways: dict[int, dict], other: cKDTree) -> list[dict]:
    """OSM's fences within NEAR_M north of S0, and the station's fence (see the header)."""
    todo = []
    for e in ways.values():
        if e["tags"].get("barrier") != "fence":
            continue
        xy = resample(oa.way_xy(line, e["geometry"]), FENCE_STEP_M)
        s, _, _, _, rail = line.measure(xy)
        d = line.tree.query(xy)[0]
        keep = (d <= oa.NEAR_M) & (s >= S0) & (s <= S1) & ~fence_on_track(np.minimum(d, other.query(xy)[0]), sample(tiles, xy)[1], rail)
        todo += [(e["id"], xy[sl]) for sl in runs(keep)]
    for (a, b), side in ((STATION_FENCE_S, "west"), (EAST_FENCE_S, "east")) if RAIL[STRETCH]["platform"] else ():
        m = (line.s >= a) & (line.s <= b)
        t = line.t[m, :2] / np.linalg.norm(line.t[m, :2], axis=1, keepdims=True)
        off = line.off[m] + np.sign(line.off[m]) * FENCE_OUT_M if side == "west" else np.full(m.sum(), -EAST_FENCE_M)
        xy = resample(line.xy[m] + off[:, None] * np.column_stack([-t[:, 1], t[:, 0]]), FENCE_STEP_M)
        _, _, _, _, rail = line.measure(xy)
        todo += [(None, xy[sl]) for sl in runs(on_the_bank(rail, sample(tiles, xy)[1]))]
    surface = surface_over([xy for _, xy in todo])
    out = []
    for way, xy in todo:
        for pts in fence_points(tiles, xy, surface):
            out.append({"osm_way": way, "points": pts, "s": float(np.median(line.measure(np.array(pts)[:, :2])[0]))})
    return out


def check() -> None:
    """Kinds, runs, the smoothed bed, the inward tactile strip and the cell clusters."""
    assert kind_of({"railway": "rail", "usage": "main"}) == "main"
    assert kind_of({"railway": "rail", "service": "siding"}) == "siding"
    assert kind_of({"railway": "subway", "service": "yard"}) == "yard" and kind_of({"railway": "subway"}) is None
    assert kind_of({"railway": "platform"}) is None
    assert kind_of({"railway": "yard", "landuse": "railway"}) is None, "the outline of BART's Richmond Yard is no track"
    ours = np.array([[x, y] for x in range(60) for y in (0.0, 5.0)])
    cross, spur, freight = ({"gauge": g, "points": [[10.0, 0.1], [40.0, y]]} for g, y in ((1676, 2.6), (1676, 30.0), (1435, 2.6)))
    assert without_links([cross, spur, freight], ours) == [spur, freight], "a crossover between two tracks of ours goes, a yard track stays"
    two = [{"points": [[x, 0.0, 5.0, 5.0, True] for x in range(9)]}, {"points": [[x, x * 1.0, 5.05, 5.0, True] for x in range(9)]}]
    assert [q[2] for q in level(two)[1]["points"]][::4] == [5.0, 5.04, 5.05], "one height at the switch, its own further on"
    way = lambda *nodes: {"tags": {"railway": "rail"}, "nodes": nodes}
    assert loose_ends({1: way(1, 2, 3), 2: way(5, 2)}) == {1: (True, True), 2: (True, False)}, "a track that ends on another is joined to it"
    down = buried(np.full(21, 10.2), np.full(21, 10.0), False, True)
    assert np.allclose(down[:15], 10.2) and np.isclose(down[-1], 10.0 - BURY_UNDER_M) and (np.diff(down) <= 0).all(), "only the loose end goes down"
    spike = buried(np.full(21, 10.2), np.r_[np.full(19, 10.0), 11.2, 11.2], False, True)  # a shed at the very end
    assert np.isclose(spike[-1], 10.0 - BURY_UNDER_M), "a bump at the end does not hold the end up"
    assert [(r.start, r.stop) for r in runs(np.array([1, 1, 0, 1, 0, 1, 1, 1], bool))] == [(0, 2), (5, 8)]
    assert list(on_the_bank(np.full(4, 12.0), np.array([11.0, 6.0, np.nan, 10.0]))) == [True, False, True, True], "a street 6 m down"
    dtm = np.full(20, 10.0)
    dtm[7] = 12.0  # a parked car on the ground model
    assert np.allclose(bed_height(np.full(20, np.nan), dtm, False), 10.0), "one bump does not lift the rails"
    dtm = np.r_[np.full(20, 10.0), np.full(8, 3.0)]  # a way that ends over the street under its bridge
    assert bed_height(dtm, dtm, False).min() > 9.5 and bed_height(dtm, dtm, True).min() > 9.5, "the rails do not dip into a street"
    strip = np.array(tactile_strips(np.array([[0.0, 0.0], [10.0, 0.0], [10.0, 4.0], [0.0, 0.0]]))[0])
    assert np.allclose(strip[2], [10.0, TACTILE_M]), "a counter-clockwise ring's strip lies inside it"
    blobs = clusters(np.array([[0.0, 0.0], [0.5, 0.0], [1.0, 0.0], [9.0, 9.0]]))
    assert len(blobs) == 2 and blobs[0].area > blobs[1].area
    cut = trimmed(Polygon([(0, 0), (100, 0), (100, 8), (0, 8)]), [{"kind": "main", "points": [[0, 8.5], [100, 8.5]]}])
    assert np.isclose(cut.bounds[3], 8.5 - EDGE_M), "the platform edge stands back from a track"
    across = fence_on_track(np.array([6.0, 1.0, 1.0, 3.0]), np.array([0.0, 0.0, 8.0, 0.0]), np.zeros(4))
    assert across.tolist() == [False, True, False, False], "a fence stops at the trackway, not on a deck over it"
    fake = SimpleNamespace(near_box=(0, 0, 10, 10), cell=0.5, dsm=np.full((20, 20), 1.0), dtm=np.full((20, 20), 1.0),
                           mid_box=(0, 0, 10, 10), mid_cell=1.0, mid_dsm=np.zeros((10, 10)), mid_dtm=np.zeros((10, 10)))
    assert fence_points([fake], np.array([[1.0, 1.0], [2.0, 1.0]]))[0][0][2] == 1.0
    drawn = SimpleNamespace(top=lambda xy, near, below, above: (np.array([0.4, 0.4, 1.4, 0.4, 0.4, 0.4]),
                                                                np.array(["red_ground_near"] * 2 + ["stn_mb_floor"] + ["red_ground_near"] * 3, object)),
                            crossing=lambda a, b, lo, hi: a[0] < 4.5 < b[0], other_fence=lambda xy, d: xy[:, 0] > 5.5)
    got = fence_points([fake], np.column_stack([np.arange(1.0, 7.0), np.ones(6)]), drawn)
    assert got == [[[1.0, 1.0, 0.4], [2.0, 1.0, 0.4]]], got  # on the drawn ground, off the floor, broken at the wall, and none beside another fence


def main() -> None:
    global STRETCH, S0, S1
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--stretch", choices=sorted(RAIL), default="red_north")
    args = ap.parse_args()
    STRETCH = args.stretch
    S0, S1 = RAIL[STRETCH]["s"]
    if args.check:
        check()
        print("open_air_rail checks pass")
        return
    line = rg.Line()
    out = oa.stretch_dir(oa.STRETCHES[STRETCH])
    tiles = [Tile(p) for p in sorted(out.glob("lidar_s*.npz")) if S0 - oa.MID_M <= float(p.stem.split("_s")[1]) <= S1 + oa.MID_M]
    ways = osm_ways(line)
    other = other_tree(line)
    found = without_links(tracks(line, tiles, ways, other), np.vstack([line.xy, other.data, *(tree.data for tree in side_tracks().values())]))
    found = [join(line, t, *RAIL[STRETCH]["join"][t["osm_way"]]) if t["osm_way"] in RAIL[STRETCH].get("join", {}) else t for t in found]
    found = level(found) if "join" in RAIL[STRETCH] else found
    plat = platform(line, tiles, ways[RAIL[STRETCH]["platform"]], found) if RAIL[STRETCH]["platform"] else None
    if plat:
        plat["s"] = round(float(line.measure(np.array(plat["ring"]).mean(0)[None])[0][0]), 1)  # which file it goes in
    fen = fences(line, tiles, ways, other) if RAIL[STRETCH].get("fences", True) else []
    s0 = min(t["s0"] for t in found)
    s1 = min(S1, oa.STRETCHES[STRETCH].s1)
    route = "red" if STRETCH.startswith("red") else None  # the Yellow route shares West Oakland
    (out / "rail.json").write_text(json.dumps({"stretch": STRETCH, "route": route, "tie": RAIL[STRETCH].get("tie", "wood"), "s0": s0, "s1": s1,
                                               "tracks": found, "platform": plat, "fences": fen}) + "\n")
    stamp(out / "rail.json", Path(__file__), S0, s1)
    km = {k: sum(len(t["points"]) for t in found if t["kind"] == k) * SAMPLE_M / 1000 for k in ("main", "siding", "yard")}
    bc.log(f"  {STRETCH}: tracks {len(found)} ({', '.join(f'{k} {v:.2f} km' for k, v in km.items())}), s {s0:.0f} on; {len(fen)} fences")
    if plat:
        bc.log(f"  platform top {plat['top']} m, canopy edge {plat['canopy']['edge']} mid {plat['canopy']['mid']}, "
               f"tower {plat['tower'] and plat['tower']['top']}, {len(plat['lamps'])} lamps")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    main()
