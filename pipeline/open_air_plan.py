"""Measure the buildings, trees and poles beside an open-air stretch from its lidar grids, ready
for blender/build_open_air.py to model. Run after pipeline/open_air_lidar.py, with the lidar
environment:
  tools/lidar/.venv/bin/python pipeline/open_air_plan.py --stretch glen_park

Per tile it writes data/open_air/<stretch>/plan_s<a>.json and plan_s<a>.npz:
  near buildings (within NEAR_M of the track): footprint, base (lowest ground round it), eave and
      roof shape fitted to the lidar 1 m in from the edge (open_air_roofs.fit), rooftop units,
      roof colour from the aerial photo, a wall colour, storeys, and the wall facing the street.
      The roof's triangles (roof, gable ends, units) are in the npz with a colour each, so the
      audit (open_air_audit.py) scores exactly what Blender draws.
  mid buildings (NEAR_M to MID_M): one block each, walls and a flat top at the median lidar
      height of its roof, coloured as above; triangles in the npz.
  trees (within NEAR_M): local tops of the canopy (lidar surface minus ground, leafy and off the
      buildings), each with its crown's area as a radius and its height; the species from the
      city's street tree inventory where one is listed within 3 m.
  poles (within POLE_M): lamp posts and utility poles, lidar spikes standing clear of anything.
And data/open_air/<stretch>/plan.json, the counts and how many buildings got each roof.

Approach after berkeley-campus pipeline/bake (buildings.py, trees.py, crowns.py, lamps.py);
the code is ours. Wall colours: San Francisco's are those measured from the film
(open_air_textures.py WALL_COLOURS); a footprint takes one by its OSM id (ASSUMED: nothing says
which colour a given house is). Photos are never stretched over walls.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import warnings
from pathlib import Path

import numpy as np
import shapely
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree
from shapely.geometry import Polygon

import build_centerline as bc
import open_air_crowns
import open_air_data as oa
import open_air_roofs as roofs
import no_tree_areas
import red_line_ground as rg
from open_air_crowns import DECK_CLEAR_M, FILL_R, clear_of_track, decks, fill_circles, off_the_street, under_deck
from open_air_textures import WALL_COLOURS
from street_surfaces import roadway, ways_by

sys.path.insert(0, str(bc.ROOT / "blender"))
from fresh import loaded_hash, stamp  # noqa: E402  (each output's stamp, read by the builds)
loaded_hash(Path(__file__))  # the code that runs is the code the stamps name

AERIAL_PX_M = 0.6  # the NAIP aerial's own pixel (red_line_ground.NEAR_PX_M)
AERIAL_MAX_PX = 3990  # the image service gives at most 4,000 pixels a side
SHRINK_M = roofs.EDGE_M  # roofs are read this far in from the footprint's edge (walls and eaves blur the edge)
STRUCT_M = 2.0  # cells this far over the ground are part of a building
YARD_M2 = 20.0  # open ground this big inside a footprint is a yard, cut out of the building
MIN_STRUCT_SHARE = 0.5  # less than this share of a footprint standing up: the lidar did not see the building
STOREY_M = 3.0  # as above_ground_facades.STOREY_M
# Mid-band walls reach this far under their base: the ground out there is the far terrain's (20 m DEM
# samples, sunk up to 3 m under the corridor: build_far_terrain.SINK_M), not the lidar's.
MID_FOOTING_M = 3.0
DEFAULT_H = {"garage": 3.0, "garages": 3.0, "shed": 2.6, "carport": 2.6}  # ASSUMED for footprints the lidar missed
# Footprints may come this close to the track bed (red_line_ground.BAND_M, 5 m past either track's
# centre): the apartments on Arco Way stand 1.6 m past it, behind the cut's wall (film frames 28615 to 28686).
CLEAR_OF_TRACK_M = 0.5
MAPPED_CLEAR_M = 3.3  # [CABCAM] s 41550: a warehouse wall runs 4 m from our track's centre; a car's side is 1.6 m
# from it (3.2 m wide, bart.gov System Facts), and OpenStreetMap's outlines are good to a metre or so
TREE_MIN_H, TREE_MIN_M2 = 3.0, 3.0  # canopy starts here (berkeley-campus crowns.py MIN_H); smaller crowns are clutter
# Within SHRUB_TO_M of the track leafy patches from SHRUB_MIN_H up count too, and are drawn as shrubs
# (above_ground_trees.kind_of: under 4.5 m). Along the Ohlone Greenway the Red Line Cab Cam
# (yYVpPqd66FA, 397.7 to 415.8 s) has dense shrubs up to the viaduct where the sim had scattered trees.
SHRUB_MIN_H, SHRUB_TO_M = 1.5, 40.0
ROOF_SEEN_SHARE = 0.15  # a roof is read clear of the trees over it where this much of it shows
LEAFY_SPLIT = 30  # percent of returns from split pulses: leaves (roofs and walls rarely split a pulse)
STREET_TREE_M = 3.0
TREE_SMALL_TO_M, TREE_FAR_M2 = 60.0, 15.0  # past 60 m only crowns of 15 m2 and more: small ones are lost in the distance
# A watershed region wider than CROWN_MAX_R is many crowns or a wide low patch around one tall top (5,600
# crowns on three stretches: 99% under 9.4 m, then a gap to 22 regions of 12 to 39 m). Its crown is held to
# CROWN_MAX_R; where its middle height is under SPIKE_SHARE of its top, the top is a spike over brush (a
# power tower, a pole) and is dropped.
CROWN_MAX_R, SPIKE_SHARE = 12.0, 0.25
TOWER_CLEAR_M = 20.0  # a crown whose top is this close to an OSM power tower is the tower, its crossarms and wires
# (beside the SFO wye, s -14786, a 44 m lattice tower read as a crown 20 m across, its top on a crossarm 15 m
# from the mapped node; utilities keep trees off a tower's footing, so nothing real is lost)
TREE_MAX_H = 45.0  # no tree here is taller (Glen Park's tallest crowns are 28 m); West Oakland's four 55 to
                   # 59 m "crowns" are tall structures that have no OSM footprint
POLE_M = 60.0  # poles are looked for this close to the track
POLE_H = (4.0, 16.0)  # a lamp post or a utility pole stands this tall
SHAFT_BELOW_TOP_M = 2.0  # a post shows returns at least this far under its top
STREETS = {"residential", "tertiary", "secondary", "primary", "unclassified", "living_street", "service", "trunk"}
FRONT_M = 30.0  # as plan_above_ground.FRONT_M
# Warehouses, depots, sheds and tanks get windowless metal or concrete walls (build_open_air.py), not a
# house's. West Oakland's Kinder Morgan tanks and sheds (OSM building=yes, man_made=
# storage_tank, beside s 18300) and the USPS Oakland Processing and Distribution Center (way 52538639,
# 26,657 m2, amenity=post_depot) wore apartment windows. A footprint is a works building when OSM says
# so (WORKS_TAGS), or when it is an untagged building=yes standing on industrial, railway or port land
# (oa.work_areas) or bigger than WORKS_M2: West Oakland's biggest residential footprint is 2,909 m2
# (The Black Panther apartments, way 306334302, tagged apartments), its biggest untagged one 26,657 m2.
WORKS_TAGS = {"building": {"industrial", "warehouse", "storage_tank", "hangar", "service", "transportation", "manufacture",
                           "parking", "shed", "digester", "silo"},
              "man_made": {"storage_tank", "silo", "works", "wastewater_plant"},
              "amenity": {"post_depot", "parking", "bus_station", "fuel"}}
WORKS_M2 = 3000.0
# Big buildings whose real front is a run of open decks or of glass from end to end (blender/open_air_fronts.py),
# near and mid alike. SFO's terminals and garages stood as blank slabs. OSM tags all fifteen of its
# terminal buildings aeroway=terminal, and garages building=parking or amenity=parking.
BIG_FRONTS = {"deck": {"building": {"parking"}, "amenity": {"parking"}}, "glass": {"building": {"train_station"}, "aeroway": {"terminal"}}}
# Station footprints keep no lidar trees or OSM blocks: the stations are modelled on their own
# (blender/build_station_*.py). At SFO crowns grew up through the platform hall at s -15470 and
# -15400, because the trees were only kept off the track bed. A station's
# footprint is its platform's s range from the centerline (s_platform_start and s_platform_end)
# STATION_END_M past each end, and STATION_SIDE_M past either outer track: SFO's hall spans about
# l -15 to +15 (from OSM), the widest of the Red Line's open-air stations.
STATION_END_M, STATION_SIDE_M = 15.0, 15.0
# Halls in a trench that OpenStreetMap maps as a tunnel. The ground is cut away over them (blender/build_red_ground.py HALL),
# so a tree planned there hangs in the air inside the hall (six at San Bruno, s -11871 to -11857). Trees over
# the other underground stations stand on the street and stay. The walls stand this far past the two tracks' centres, and
# the hall ends this far past the platform.
OPEN_HALLS, HALL_WALL_M, HALL_END_M = ("San Bruno",), 2.45, 20.0
# Structures the lidar sees that OSM does not map: the Port of Oakland's container stacks and trailer
# rows and unmapped warehouses beside the West Oakland aerial (s 18009 to 18809 drew flat
# ground where the Cab Cam shows dense yards; at s 18000 about 27,700 m2 of solid, leafless returns
# 2.5 to 30 m tall stand outside every OSM footprint). Within NEAR_M each such patch of at least
# UNMAPPED_M2 becomes a block, read like an OSM footprint (near_building), unless it lies on the track
# bed, a road (trucks), a freeway or a road bridge (their decks read as solid too), in a station, or mostly
# over a railway track (parked trains in BART's Daly City yard and the Union Pacific's stack cars are not
# buildings). Railway land as a whole is not left out: the container stacks of the UP and Port yards
# stand on it beside the tracks (leaving the land out kept West Oakland sparse).
RAIL_TRACK_M, ON_RAILS_SHARE = 2.5, 0.4
UNMAPPED_H, UNMAPPED_M2 = (2.4, 30.0), 30.0
UNMAPPED_FILL = 0.55  # a patch filling less of its smallest rectangle is a hedge, a fence or scattered junk, not a block
HIDDEN_SHARE = 0.9  # a footprint this much inside a taller one is not drawn: their shared walls flickered
OPEN_M = 2.5  # patches thinner than this are poles, wires and signs (a square opening)
ROAD_HALF_M = {"motorway": 9.0, "trunk": 8.0, "primary": 7.0, "secondary": 6.0, "tertiary": 5.0}  # ASSUMED carriageway halves


class Tile:
    """A tile's lidar grids with lookups by world position."""

    def __init__(self, path) -> None:
        d = np.load(path)
        self.dsm, self.dtm, self.ground_n, self.multi = d["dsm"], d["dtm"], d["ground_n"], d["multi"]
        self.low = d["low"] if "low" in d else np.full(self.dsm.shape, np.nan, np.float32)
        self.mid_dsm, self.mid_dtm = d["mid_dsm"], d["mid_dtm"]
        self.near_box, self.mid_box = tuple(d["near_box"]), tuple(d["mid_box"])
        self.cell, self.mid_cell = (float(c) for c in d["cells"])
        self.leafy: np.ndarray | None = None  # made on first use (leafy_at)

    def leafy_at(self, xy: np.ndarray) -> np.ndarray:
        """Whether leaves stand over each point: many of the pulses split there (near tile only)."""
        if self.leafy is None:
            self.leafy = ndimage.uniform_filter(self.multi.astype(np.float32), 3) > LEAFY_SPLIT
        ij = ((xy - np.array(self.near_box[:2])) / (2 * self.cell)).astype(int)  # multi's cells are twice the surface's
        return self.leafy[np.clip(ij[:, 1], 0, self.leafy.shape[0] - 1), np.clip(ij[:, 0], 0, self.leafy.shape[1] - 1)]

    def cells(self, poly: Polygon, mid: bool = False) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Centres (n, 2), surface heights and ground heights of the cells inside poly."""
        box, cell = (self.mid_box, self.mid_cell) if mid else (self.near_box, self.cell)
        dsm, dtm = (self.mid_dsm, self.mid_dtm) if mid else (self.dsm, self.dtm)
        x0, y0, x1, y1 = poly.bounds
        c0, c1 = max(0, int((x0 - box[0]) / cell)), min(dsm.shape[1], int((x1 - box[0]) / cell) + 1)
        r0, r1 = max(0, int((y0 - box[1]) / cell)), min(dsm.shape[0], int((y1 - box[1]) / cell) + 1)
        if c1 <= c0 or r1 <= r0:
            return np.zeros((0, 2)), np.zeros(0), np.zeros(0)
        rr, cc = np.mgrid[r0:r1, c0:c1]
        xy = np.column_stack([box[0] + (cc.ravel() + 0.5) * cell, box[1] + (rr.ravel() + 0.5) * cell])
        inside = shapely.contains_xy(poly, xy[:, 0], xy[:, 1])
        z, g = dsm[rr.ravel(), cc.ravel()][inside], dtm[rr.ravel(), cc.ravel()][inside]
        ok = np.isfinite(z) & np.isfinite(g)
        return xy[inside][ok], z[ok], g[ok]

    def ground_at(self, xy: np.ndarray, mid: bool = False) -> np.ndarray:
        box, cell, dtm = (self.mid_box, self.mid_cell, self.mid_dtm) if mid else (self.near_box, self.cell, self.dtm)
        c = np.clip(((xy[:, 0] - box[0]) / cell).astype(int), 0, dtm.shape[1] - 1)
        r = np.clip(((xy[:, 1] - box[1]) / cell).astype(int), 0, dtm.shape[0] - 1)
        return dtm[r, c]


def fetch_aerial(line: rg.Line, box: tuple, path) -> None:
    """The aerial at AERIAL_PX_M, or coarser where the box is more than the service's 4,000 pixels
    across either way (a tile on a curve, such as s -4000 at Colma, has a tall box)."""
    px = max(AERIAL_PX_M, (box[2] - box[0]) / AERIAL_MAX_PX, (box[3] - box[1]) / AERIAL_MAX_PX)
    rg.photo(line, box, px, path)


class Aerial:
    """The NAIP aerial over a box, as surface colour (red_line_ground.photo, already scaled to albedo)."""

    def __init__(self, line: rg.Line, box: tuple, path) -> None:
        fetch_aerial(line, box, path)
        self.img = np.asarray(Image.open(path).convert("RGB"))
        self.box = box

    def colour(self, poly: Polygon) -> tuple[int, int, int] | None:
        h, w, _ = self.img.shape
        x0, y0, x1, y1 = poly.bounds
        c0, c1 = int((x0 - self.box[0]) / (self.box[2] - self.box[0]) * w), int((x1 - self.box[0]) / (self.box[2] - self.box[0]) * w) + 1
        r0, r1 = int((self.box[3] - y1) / (self.box[3] - self.box[1]) * h), int((self.box[3] - y0) / (self.box[3] - self.box[1]) * h) + 1
        c0, r0, c1, r1 = max(c0, 0), max(r0, 0), min(c1, w), min(r1, h)
        if c1 <= c0 or r1 <= r0:
            return None
        rr, cc = np.mgrid[r0:r1, c0:c1]
        x = self.box[0] + (cc + 0.5) / w * (self.box[2] - self.box[0])
        y = self.box[3] - (rr + 0.5) / h * (self.box[3] - self.box[1])
        m = shapely.contains_xy(poly, x, y)
        if m.sum() < 4:
            return None
        return tuple(int(v) for v in np.median(self.img[rr[m], cc[m]], axis=0))


def clean(ring: np.ndarray) -> Polygon | None:
    p = Polygon(ring).simplify(0.15, preserve_topology=True)
    p = p if p.is_valid else p.buffer(0)
    parts = list(getattr(p, "geoms", [p]))
    p = max(parts, key=lambda g: g.area) if parts else None
    return p if p is not None and p.area >= 6.0 else None


def palette(st: oa.Stretch) -> list[str]:
    """The wall colours a stretch draws from. The pale blue was measured on San Francisco blocks in the
    film (frame 28615, s 1040), and beside Glen Park it stays. Elsewhere it is left out: it had
    landed on the Del Norte Place apartments at Richmond (s 38500), which the Red Line Cab Cam
    (yYVpPqd66FA, frame f0866 in data/cabcam/red) shows as pale stucco under terracotta roofs, and
    under the sim's sky light it read saturated blue."""
    names = sorted(WALL_COLOURS)
    return names if st.name == "glen_park" else [n for n in names if n != "blue"]


def wall_colour(osm_id: str, names: list[str]) -> tuple[str, tuple[int, int, int]]:
    """One of the film's San Francisco wall colours (of names, see palette), picked by OSM id as
    above_ground_facades.py does (ASSUMED: nothing says which colour a given house is)."""
    k = int("".join(ch for ch in osm_id if ch.isdigit()) or 0)
    name = names[(k // 3) % len(names)]
    return name, WALL_COLOURS[name]


def street_tree(points: np.ndarray, names: list[str], c: np.ndarray) -> str | None:
    if not len(points):
        return None
    d, i = cKDTree(points).query(c)
    return names[i] if d < STREET_TREE_M else None


def streets_tree(line: rg.Line, data: dict) -> cKDTree | None:
    pts = []
    for e in data["elements"]:
        if e["type"] == "way" and e.get("tags", {}).get("highway") in STREETS:
            xy = oa.way_xy(line, e["geometry"])
            for a, b in zip(xy[:-1], xy[1:]):
                n = max(1, int(np.hypot(*(b - a)) / 2))
                pts.extend(a + (b - a) * f for f in np.linspace(0, 1, n, endpoint=False))
    return cKDTree(np.array(pts)) if pts else None


def front_edge(poly: Polygon, streets: cKDTree | None) -> int | None:
    """Index k of the (counter-clockwise) outline edge facing the nearest street within FRONT_M."""
    if streets is None:
        return None
    ring = np.asarray(poly.exterior.coords)[:-1]
    best = None
    for k in range(len(ring)):
        p, q = ring[k], ring[(k + 1) % len(ring)]
        ln = float(np.hypot(*(q - p)))
        if ln < 3.0:
            continue
        mid = (p + q) / 2
        dist, i = streets.query(mid)
        out = np.array([q[1] - p[1], p[0] - q[0]]) / ln
        if dist < FRONT_M and out @ (streets.data[i] - mid) > 0.5 * max(dist, 1e-6) and (best is None or dist < best[0]):
            best = (dist, k)
    return None if best is None else best[1]


# ------------------------------------------------------------------ buildings

def storeys_of(tags: dict, height: float) -> int:
    """Rows of windows: OSM's building:levels where mapped, else the lidar's wall height in STOREY_M.
    UCSF Benioff Children's Outpatient Center by MacArthur (way 582010500, 5 levels) stands
    25.7 m in the lidar, hospital floors being about 5 m, and drew nine rows of windows at 3 m each."""
    levels = str(tags.get("building:levels", "")).split(";")[0].strip()
    if levels.replace(".", "", 1).isdigit() and float(levels) >= 1:
        return int(round(float(levels)))
    return max(1, int(round(height / STOREY_M)))


# Shops: storefronts below, a plain wall over them (build_open_air's "shop" look). The
# commercial strip on San Pablo Avenue by El Cerrito Plaza drew identical apartment rows. A footprint is a
# shop when OSM tags it one (SHOP_TAGS, or any shop=*), or when it is an untagged building=yes of at most
# SHOP_MAX_STOREYS on commercial or retail land.
SHOP_TAGS = {"building": {"retail", "commercial", "supermarket", "kiosk", "office"},
             "amenity": {"restaurant", "cafe", "fast_food", "bank", "pharmacy", "bar", "pub", "fuel"}}
SHOP_MAX_STOREYS = 2


def shop(tags: dict, poly: Polygon, storeys: int, areas: list[Polygon]) -> bool:
    """A storefront building (see SHOP_TAGS)."""
    if "shop" in tags or any(tags.get(k) in v for k, v in SHOP_TAGS.items()):
        return True
    return tags.get("building") == "yes" and storeys <= SHOP_MAX_STOREYS and any(a.contains(poly.centroid) for a in areas)


def works(tags: dict, poly: Polygon, areas: list[Polygon]) -> bool:
    """A warehouse, depot, shed or tank (see WORKS_TAGS)."""
    if any(tags.get(k) in v for k, v in WORKS_TAGS.items()):
        return True
    if tags.get("building") != "yes":
        return False  # tagged as a house, apartments, a church, a school: keep the windows
    return poly.area > WORKS_M2 or any(a.contains(poly.centroid) for a in areas)


def rail_tracks(line: rg.Line, st: oa.Stretch) -> Polygon | None:
    """Every railway track the ground caches map near the stretch (rail, subway, light rail), buffered by
    RAIL_TRACK_M: where parked trains stand."""
    shapes = []
    lo, hi = st.s0 - oa.TILE_M, st.s1 + oa.TILE_M
    for path in sorted(oa.CACHE.glob("ground_near_s*.json")):
        if path.name.endswith(".meta.json") or not lo <= float(path.stem.split("_s")[1]) <= hi:
            continue
        for e in json.loads(path.read_text()).get("elements", []):
            if e["type"] == "way" and e.get("tags", {}).get("railway") in ("rail", "subway", "light_rail") and len(e.get("geometry", [])) >= 2:
                shapes.append(shapely.LineString(oa.way_xy(line, e["geometry"])).buffer(RAIL_TRACK_M))
    if not shapes:
        return None
    union = shapely.union_all(shapes)
    shapely.prepare(union)
    return union


def roads_union(line: rg.Line, data: dict, freeway_path) -> Polygon | None:
    """Every road's carriageway (OSM highway ways buffered, see ROAD_HALF_M; 4 m for the rest) and the
    planned freeway decks, where solid lidar returns are traffic or decks, not buildings."""
    shapes = []
    for e in data["elements"]:
        kind = e.get("tags", {}).get("highway")
        if e["type"] == "way" and kind and kind not in ("footway", "path", "steps", "cycleway", "pedestrian"):
            xy = oa.way_xy(line, e["geometry"])
            if len(xy) >= 2:
                shapes.append(shapely.LineString(xy).buffer(ROAD_HALF_M.get(kind.replace("_link", ""), 4.0)))
    if freeway_path.exists():
        for c in json.loads(freeway_path.read_text())["carriageways"]:
            xy = np.array([q[:2] for q in c["points"]])
            if len(xy) >= 2:
                shapes.append(shapely.LineString(xy).buffer(c["lanes"] * 1.83 + 3.0))
    if not shapes:
        return None
    union = shapely.union_all(shapes)
    shapely.prepare(union)
    return union


def unmapped(line: rg.Line, tile: Tile, polys: list[Polygon], roads: Polygon | None, rails: Polygon | None = None) -> list[dict]:
    """Footprints for the solid structures OSM leaves out (see UNMAPPED_H), as {id, tags, ring}."""
    hag, leafy, built = canopy(tile, polys)
    solid = (hag > UNMAPPED_H[0]) & (hag < UNMAPPED_H[1]) & ~built & ~ndimage.binary_dilation(leafy, iterations=2)
    k = max(1, round(OPEN_M / tile.cell))
    solid = ndimage.binary_opening(solid, np.ones((k, k), bool))
    lab, _ = ndimage.label(solid)
    box, cell = tile.near_box, tile.cell
    out = []
    for n, sl in enumerate(ndimage.find_objects(lab), start=1):
        if sl is None:
            continue
        m = lab[sl] == n
        if m.sum() * cell * cell < UNMAPPED_M2:
            continue
        rects = []
        for r in range(m.shape[0]):  # one rectangle per run of cells along each row
            edges = np.flatnonzero(np.diff(np.r_[0, m[r].astype(np.int8), 0]))
            y = box[1] + (r + sl[0].start) * cell
            for c0, c1 in zip(edges[::2], edges[1::2]):
                rects.append(shapely.box(box[0] + (c0 + sl[1].start) * cell, y, box[0] + (c1 + sl[1].start) * cell, y + cell))
        shape = shapely.union_all(rects)
        shape = roofs.squared(max(getattr(shape, "geoms", [shape]), key=lambda g: g.area))
        poly = clean(np.asarray(shape.exterior.coords)[:-1]) if shape is not None else None
        if poly is None or poly.area < UNMAPPED_M2 or poly.area < UNMAPPED_FILL * poly.minimum_rotated_rectangle.area or line.tree.query(np.asarray(poly.centroid.coords))[0][0] > oa.NEAR_M:
            continue
        if roads is not None and poly.intersection(roads).area > 0.3 * poly.area:
            continue
        if rails is not None and poly.intersection(rails).area > ON_RAILS_SHARE * poly.area:
            continue
        if on_track_bed(line, poly) or in_station(line, [poly.centroid.coords[0]])[0]:
            continue
        # Its height is the patch's own median: container rows and trailers are too narrow for near_building's
        # roof fit, which reads 1 m in from the edge (22 of 115 patches at s 18000 survived it).
        out.append({"id": f"l{box[0]:.0f}_{box[1]:.0f}_{n}", "tags": {"building": "yes"}, "ring": np.asarray(poly.exterior.coords)[:-1],
                    "lidar_h": round(float(np.median(hag[sl][m])), 2)})
    return out


def near_building(f: dict, poly: Polygon, tile: Tile, aerial: Aerial, streets, areas: tuple[list[Polygon], list[Polygon]],
                  names: list[str]) -> tuple[dict, roofs.Mesh] | None:
    """areas: (industrial, railway and port land; commercial and retail land)."""
    inner = poly.buffer(-SHRINK_M)
    if inner.is_empty or inner.area < 4.0:
        inner = poly.buffer(-0.4)
    if inner.is_empty:
        inner = poly
    xy, z, g = tile.cells(inner)
    rim = np.asarray(poly.buffer(0.6).exterior.coords)
    ground = tile.ground_at(rim)
    base = float(np.percentile(ground[np.isfinite(ground)], 10)) if np.isfinite(ground).any() else float(np.median(g)) if len(g) else None
    if base is None:
        return None
    tags = f["tags"]
    seen = len(z) >= 8 and float((z - g > STRUCT_M).mean()) >= MIN_STRUCT_SHARE
    if "lidar_h" in f:  # an unmapped structure (see unmapped): the lidar drew its outline, so it stands
        roof = roofs.Roof("flat", base + f["lidar_h"], base + f["lidar_h"])
        source = "lidar_only"
    elif seen:
        keep = z - g > 1.5
        poly = without_yards(poly, xy[~keep], tile.cell)
        # A tree over a low roof was read as the roof, and then as a tall blank box on it.
        bare = keep & ~tile.leafy_at(xy)
        read = bare if bare.sum() >= max(8, ROOF_SEEN_SHARE * keep.sum()) else keep
        roof = roofs.fit(poly, xy[read], z[read])
        roof.units = roofs.raised_parts(poly, roof, xy[bare], z[bare], tile.cell) if bare.sum() >= 8 else []
        source = "lidar"
    else:
        h = _tag_height(tags)
        if h is None:
            return None  # nothing stands there in the survey and the map says nothing: a pad, a pool, a lot
        roof = roofs.Roof("flat", base + h, base + h)
        source = "osm"
    mapped = _tag_height(tags)
    if source == "lidar" and newer_than_survey(mapped, roof.eave - base):
        roof = roofs.Roof("flat", base + mapped, base + mapped)  # built since the survey: OSM's height
        source = "osm_newer"
    if roof.eave - base < 2.2:  # a canopy or a low shed: walls at least a storey's height
        roof.eave = base + 2.4
        roof.top = max(roof.top, roof.eave)
    poly = shapely.geometry.polygon.orient(poly, 1.0)
    wall_name, wall_rgb = wall_colour(f["id"], names)
    roof_rgb = aerial.colour(inner) or (110, 108, 104)
    mesh = roofs.mesh(poly, roof)
    row = {"id": f["id"], "band": "near", "outline": np.round(np.asarray(poly.exterior.coords)[:-1], 2).tolist(),
           "holes": [np.round(np.asarray(h.coords)[:-1], 2).tolist() for h in poly.interiors],
           "base": round(base, 2), "eave": round(roof.eave, 2), "top": round(roof.top, 2), "roof": roof.kind,
           "slope": round(roof.slope, 3), "agree": round(roof.agree, 3), "units": len(roof.units), "source": source,
           "storeys": storeys_of(tags, roof.eave - base), "front": front_edge(poly, streets),
           "wall": wall_name, "wall_rgb": wall_rgb, "roof_rgb": roof_rgb, "face": big_front(tags), "type": tags.get("building"),
           "upper": [{"outline": np.round(np.asarray(p.exterior.coords)[:-1], 2).tolist(), "base": round(z0, 2), "eave": round(z1, 2),
                      "storeys": storeys_of({}, z1 - z0)} for p, z0, z1 in map(oriented, filter(roofs.has_facade, roof.units))],
           # An unmapped patch is a container stack, a trailer or a shed: no windows and no front door.
           "works": "lidar_h" in f or works(tags, poly, areas[0]), "shop": "lidar_h" not in f and shop(tags, poly, storeys_of(tags, roof.eave - base), areas[1])}
    return row, mesh


def hidden(rows: list[dict]) -> list[int]:
    """The near buildings that stand inside a taller one (OSM maps some houses twice, or a part and its whole)."""
    near = [(k, Polygon(r["outline"]).buffer(0), r["top"]) for k, r in enumerate(rows) if r["band"] == "near"]
    tree = shapely.STRtree([p for _, p, _ in near])
    out = []
    for i, (k, p, top) in enumerate(near):
        for j in tree.query(p):
            _, q, other = near[j]
            if j != i and (round(top, 1), p.area, i) < (round(other, 1), q.area, j) and p.intersection(q).area > HIDDEN_SHARE * p.area:
                out.append(k)
                break
    return out


def oriented(unit: tuple) -> tuple:
    part, z0, z1 = unit
    return shapely.geometry.polygon.orient(part, 1.0), z0, z1


def without_yards(poly: Polygon, low: np.ndarray, cell: float) -> Polygon:
    """The footprint less the open ground inside it (a courtyard, a yard the map drew in): groups of
    YARD_M2 or more cells where the lidar stands under STRUCT_M, reaching out to the edge they read
    in from. Where that splits the building, its largest part stays (known limit: one wing only)."""
    if len(low) * cell * cell < YARD_M2:
        return poly
    cells = shapely.union_all(shapely.box(low[:, 0] - cell / 2, low[:, 1] - cell / 2, low[:, 0] + cell / 2, low[:, 1] + cell / 2))
    yards = [g for g in getattr(cells, "geoms", [cells]) if g.area >= YARD_M2]
    if not yards:
        return poly
    squares = [q for q in (roofs.squared(g, poly) for g in yards) if q is not None]
    left = poly.difference(shapely.union_all([q.buffer(SHRINK_M, join_style="mitre") for q in squares]))
    left = left.buffer(-0.5, join_style="mitre").buffer(0.5, join_style="mitre")  # drops strips under a metre wide between two cuts
    parts = [g for g in getattr(left, "geoms", [left]) if g.geom_type == "Polygon"]
    best = max(parts, key=lambda g: g.area) if parts else poly
    return best.simplify(0.15) if best.area >= 6.0 else poly


def newer_than_survey(mapped: float | None, seen: float) -> bool:
    """OSM's height well over the lidar's: the building went up after the 2018 to 2020 survey.
    The Union Apartments by West Oakland station (way 1152487438, 6 levels, open since the survey) stood
    6 m tall in the lidar, a construction podium, and drew as a low row; the Cab Cam (2025) has six storeys."""
    return mapped is not None and mapped > 1.5 * seen + STOREY_M


def _tag_height(tags: dict) -> float | None:
    for key, scale in (("height", 1.0), ("building:levels", STOREY_M)):
        try:
            return float(str(tags[key]).split()[0]) * scale
        except (KeyError, ValueError):
            pass
    return DEFAULT_H.get(tags.get("building"))


def big_front(tags: dict) -> str | None:
    """"deck" for a garage, "glass" for a terminal, else None (see BIG_FRONTS)."""
    return next((face for face, want in BIG_FRONTS.items() if any(tags.get(k) in v for k, v in want.items())), None)


def mid_face(f: dict, poly: Polygon, areas: list[Polygon]) -> str:
    """What a mid building's walls show: a big front, "windows", or "plain" for a works building."""
    return big_front(f["tags"]) or ("plain" if "lidar_h" in f or works(f["tags"], poly, areas) else "windows")


def mid_building(f: dict, poly: Polygon, tile: Tile, aerial: Aerial, names: list[str], areas: list[Polygon]) -> tuple[dict, roofs.Mesh] | None:
    poly = shapely.geometry.polygon.orient(poly.simplify(0.5, preserve_topology=True), 1.0)
    inner = poly.buffer(-SHRINK_M)
    xy, z, g = tile.cells(inner if not inner.is_empty and inner.area > 4 else poly, mid=True)
    rim = tile.ground_at(np.asarray(poly.exterior.coords), mid=True)
    base = float(np.nanmin(rim)) if np.isfinite(rim).any() else None
    if base is None:
        return None
    up = z - g > STRUCT_M
    if len(z) >= 4 and up.mean() >= MIN_STRUCT_SHARE:
        top = float(np.median(z[up]))
    else:
        h = _tag_height(f["tags"])
        if h is None:
            return None
        top = base + h
    top = max(top, base + 2.4)
    roof_rgb = aerial.colour(inner if not inner.is_empty else poly) or (110, 108, 104)
    m = roofs.Mesh()
    m.surface(poly, lambda c: np.full(len(c), top), roofs.ROOF)
    ring = np.asarray(poly.exterior.coords)
    for p, q in zip(ring[:-1], ring[1:]):
        out = np.array([q[1] - p[1], p[0] - q[0], 0.0])
        foot = base - MID_FOOTING_M
        m.facing([(*p, foot), (*q, foot), (*q, top), (*p, top)], roofs.INFILL, out)
    _, wall_rgb = wall_colour(f["id"], names)
    return {"id": f["id"], "band": "mid", "base": round(base, 2), "top": round(top, 2), "roof_rgb": roof_rgb, "wall_rgb": wall_rgb,
            "storeys": storeys_of(f["tags"], top - base), "face": mid_face(f, poly, areas)}, m


# ------------------------------------------------------------------ trees and poles

def canopy(tile: Tile, feet: list[Polygon]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Heights over the ground (0.5 m), the leafy canopy mask (off the buildings), and the
    buildings with 0.9 m round them."""
    hag = np.nan_to_num(tile.dsm - tile.dtm)
    built = np.zeros(hag.shape, bool)
    box, cell = tile.near_box, tile.cell
    rr, cc = np.mgrid[0:hag.shape[0], 0:hag.shape[1]]
    X, Y = box[0] + (cc + 0.5) * cell, box[1] + (rr + 0.5) * cell
    if feet:
        union = shapely.union_all([p.buffer(0.9) for p in feet])
        shapely.prepare(union)
        built = shapely.contains_xy(union, X, Y)
    leafy = np.repeat(np.repeat(tile.multi, 2, 0), 2, 1)
    leafy = np.pad(leafy, ((0, hag.shape[0] - leafy.shape[0]), (0, hag.shape[1] - leafy.shape[1])), mode="edge")
    leafy = ndimage.uniform_filter(leafy.astype(np.float32), 3) > LEAFY_SPLIT
    mask = (hag > SHRUB_MIN_H) & leafy & ~built
    mask = ndimage.binary_opening(mask, np.ones((3, 3), bool))  # wires and poles are thinner than 1.5 m
    return hag, mask, built


def fill_trees(tile: Tile, line: rg.Line, hag: np.ndarray, mask: np.ndarray, crowns: list[dict], listed, towers,
               overhead) -> list[dict]:
    """More crowns where the crowns leave canopy bare near the track (see FILL_R)."""
    box, cell = tile.near_box, tile.cell
    r, c = np.nonzero(mask)
    xy = np.column_stack([box[0] + (c + 0.5) * cell, box[1] + (r + 0.5) * cell])
    near = line.tree.query(xy, distance_upper_bound=SHRUB_TO_M)[0] < SHRUB_TO_M
    r, c, xy = r[near], c[near], xy[near]
    if not len(r):
        return []
    _, _, outside, kind, rail = line.measure(xy)
    ground = tile.ground_at(xy)
    tops = ndimage.maximum_filter(np.where(mask, hag, 0), size=2 * int(FILL_R[0] / cell) + 1)  # the top a crown at each cell would have
    high = tops[r, c]
    ok = (high <= TREE_MAX_H) & ~no_tree(line, xy, pad=3.0)
    if towers is not None:
        ok &= towers.query(xy)[0] >= TOWER_CLEAR_M
    if overhead is not None:
        d, i = overhead[0].query(xy)
        ok &= (d >= overhead[1][i, 3] + DECK_CLEAR_M) | (ground + high <= overhead[1][i, 2])
    bare, room = np.zeros(mask.shape, bool), np.zeros(mask.shape)
    bare[r, c] = ok
    room[r, c] = clear_of_track(outside, kind, rail, ground, ground + high)
    for t in crowns:
        k = math.ceil(t["radius"] / cell) + 1
        i, j = int((t["y"] - box[1]) / cell), int((t["x"] - box[0]) / cell)
        rows, cols = np.arange(max(0, i - k), min(mask.shape[0], i + k + 1)), np.arange(max(0, j - k), min(mask.shape[1], j + k + 1))
        if len(rows) and len(cols):
            off = np.hypot(*np.meshgrid(box[0] + (cols + 0.5) * cell - t["x"], box[1] + (rows + 0.5) * cell - t["y"]))
            bare[np.ix_(rows, cols)] &= off > t["radius"]
    out = []
    for i, j, radius in fill_circles(bare, room, cell):
        x, y = box[0] + (j + 0.5) * cell, box[1] + (i + 0.5) * cell
        height = float(tops[i, j])
        floor = float(tile.ground_at(np.array([[x, y]]))[0])
        radius = under_deck(overhead, (x, y), (x, y), floor + height, radius)
        if radius < FILL_R[0]:
            continue
        out.append({"x": round(x, 2), "y": round(y, 2), "ground": round(floor, 2), "height": round(height, 2),
                    "radius": round(radius, 2), "species": street_tree(listed[0], listed[1], np.array([x, y]))})
    return out


def trees(tile: Tile, line: rg.Line, feet: list[Polygon], listed: tuple[np.ndarray, list[str]], towers: cKDTree | None,
          overhead: tuple[cKDTree, np.ndarray] | None = None) -> list[dict]:
    """One crown per local top of the smoothed canopy: watershed regions, each a disc of its area."""
    hag, mask, _ = canopy(tile, feet)
    sm = ndimage.gaussian_filter(np.where(mask, hag, 0), 1.2)
    peak = (sm >= ndimage.maximum_filter(sm, size=7) - 1e-6) & mask & (sm > SHRUB_MIN_H)
    markers, n = ndimage.label(peak)
    if not n:
        return []
    inv = (255 - np.clip(sm * 6, 0, 255)).astype(np.uint8)
    seg = ndimage.watershed_ift(inv, markers.astype(np.int32))
    seg[~mask] = 0
    out = []
    box, cell = tile.near_box, tile.cell
    for k, sl in enumerate(ndimage.find_objects(seg), start=1):
        if sl is None:
            continue
        m = seg[sl] == k
        area = m.sum() * cell * cell
        if area < TREE_MIN_M2:
            continue
        r, c = np.nonzero(m)
        h = hag[sl][m]
        top = int(np.argmax(h))
        # The trunk stands between the crown's highest point and its middle (crowns lean to the light).
        cy, cx = (r[top] + r.mean()) / 2 + sl[0].start, (c[top] + c.mean()) / 2 + sl[1].start
        x, y = box[0] + (cx + 0.5) * cell, box[1] + (cy + 0.5) * cell
        dist = line.tree.query([x, y])[0]
        if dist > oa.NEAR_M or (dist > TREE_SMALL_TO_M and area < TREE_FAR_M2):
            continue
        if h.max() < TREE_MIN_H and dist > SHRUB_TO_M:
            continue  # low growth only near the track (SHRUB_MIN_H)
        if h.max() > TREE_MAX_H:
            continue
        top_xy = (box[0] + (c[top] + sl[1].start + 0.5) * cell, box[1] + (r[top] + sl[0].start + 0.5) * cell)
        if towers is not None and towers.query(top_xy)[0] < TOWER_CLEAR_M:
            continue
        _, _, outside, kind, rail = line.measure(np.array([[x, y]]))
        ground = float(tile.ground_at(np.array([[x, y]]))[0])
        radius = math.sqrt(area / math.pi)
        if radius > CROWN_MAX_R:
            if np.median(h) < SPIKE_SHARE * h.max():
                continue
            radius = CROWN_MAX_R
        if no_tree(line, [[x, y]], pad=min(radius, 3.0))[0]:
            continue  # no tree in a station (STATION_SIDE_M)
        radius = min(radius, float(clear_of_track(outside, kind, rail, ground, ground + h.max())[0]))
        radius = under_deck(overhead, (x, y), top_xy, ground + float(h.max()), radius)
        if radius < 0.8:
            continue
        species = street_tree(listed[0], listed[1], np.array([x, y]))
        out.append({"x": round(x, 2), "y": round(y, 2), "ground": round(ground, 2), "height": round(float(h.max()), 2),
                    "radius": round(radius, 2), "species": species})
    return out + fill_trees(tile, line, hag, mask, out, listed, towers, overhead)


def standing(tile: Tile, line: rg.Line, crowns: list[dict]) -> list[dict]:
    """The crowns on the ground where they stand now (off_the_street moves some), still clear of the track and the stations."""
    if not crowns:
        return []
    xy = np.array([[t["x"], t["y"]] for t in crowns])
    _, _, outside, kind, rail = line.measure(xy)
    ground = tile.ground_at(xy)
    room = np.minimum([t["radius"] for t in crowns], clear_of_track(outside, kind, rail, ground, ground + [t["height"] for t in crowns]))
    ok = (room >= 0.8) & ~no_tree(line, xy)
    return [{**t, "ground": round(float(g), 2), "radius": round(float(r), 2)} for t, g, r, k in zip(crowns, ground, room, ok) if k]


def poles(tile: Tile, line: rg.Line, feet: list[Polygon], streets) -> list[dict]:
    """Lamp posts and utility poles: a cell or two of POLE_H over the ground with almost nothing
    round it (berkeley-campus lamps.py reads clear-standing posts the same way)."""
    hag, crowns, built = canopy(tile, feet)
    # Within 3 m of a crown (its own twigs) or 2 m of a building (balconies, eaves): not a post.
    by_crown = ndimage.binary_dilation(crowns, iterations=6) | ndimage.binary_dilation(built, iterations=2)
    top = (hag >= ndimage.maximum_filter(hag, size=5)) & (hag >= POLE_H[0]) & (hag <= POLE_H[1]) & ~by_crown
    k = np.ones((7, 7), np.float32)  # 3.5 m square
    k[2:5, 2:5] = 0  # the post's own 1.5 m
    ring = ndimage.convolve((hag > 1.5).astype(np.float32), k, mode="constant") / k.sum()
    body = ndimage.convolve((hag > 2.0).astype(np.float32), np.ones((3, 3), np.float32), mode="constant")
    # A post has returns down its shaft, well under its top; a wire has nothing under it (its lowest
    # return is the wire itself), so a spike with nothing below it is a span of wire.
    low = np.nan_to_num(tile.low - tile.dtm, nan=99.0)
    shaft = ndimage.maximum_filter(((low > 0.3) & (low < hag - SHAFT_BELOW_TOP_M)).astype(np.uint8), size=3) > 0
    r, c = np.nonzero(top & (ring <= 0.10) & (body <= 5) & shaft)
    box, cell = tile.near_box, tile.cell
    xy = np.column_stack([box[0] + (c + 0.5) * cell, box[1] + (r + 0.5) * cell])
    out, taken = [], []
    for (x, y), h in sorted(zip(xy, hag[r, c]), key=lambda t: -t[1]):
        if line.tree.query([x, y])[0] > POLE_M or any(math.hypot(x - a, y - b) < 2.0 for a, b in taken):
            continue
        _, _, outside, kind, _ = line.measure(np.array([[x, y]]))
        if outside[0] < 1.5 and kind[0] != "tunnel":
            continue  # on the track bed: the train's own equipment or a signal, not a post
        taken.append((x, y))
        road, at = streets.query([x, y]) if streets is not None else (99.0, None)
        to = streets.data[at] - (x, y) if at is not None else np.array([1.0, 0.0])
        out.append({"heading": round(math.degrees(math.atan2(to[1], to[0])), 1), "x": round(float(x), 2), "y": round(float(y), 2), "ground": round(float(tile.ground_at(np.array([[x, y]]))[0]), 2),
                    "height": round(float(h), 2), "kind": "lamp" if road < 6.0 and h <= 11.0 else "pole"})
    return out


# ------------------------------------------------------------------ per tile

def owns(st: oa.Stretch, a: float, b: float, s: float) -> bool:
    """Whether the tile from s a to b holds a thing at s: its own stretch of track, and the last tile
    everything past the stretch's end. Tiles' lidar boxes overlap, so a crown or pole seen by two
    tiles is kept by one only. Nothing before the stretch's start: the track before each stretch
    already has ground with blocks (the Red Line's near tiles south of Balboa Park), which would
    double them. Past the end only up to where the next stretch starts (West Oakland's end is the
    Red Line north's start; the Red Line south ends 69 m before Glen Park), as that stretch's first
    tile holds what comes after."""
    following = min((o.s0 for o in oa.STRETCHES.values() if o.s0 >= st.s1), default=float("inf"))
    return a <= s < b or (b == st.s1 and st.s1 <= s < following)


def ahead_m(line: rg.Line, xy: np.ndarray) -> np.ndarray:
    """For each point, how far it lies along the track from its nearest centerline point: about zero
    beside the track, more past an end. The Red Line turns back at SFO's bumpers (the Millbrae leg
    runs in, the line north runs out from the same point), and line.measure takes everything east of
    them as beside that one point: Terminal 3, 240 m away, measured in the station and was left out.
   red_line_ground.measure has the same blind spot, harmless there: past the bumpers the
    ground is only held under the aerial's girders (rail 9.1 m less 3.6 m, rising), above SFO's 3 m
    ground."""
    _, i = line.tree.query(np.asarray(xy, float).reshape(-1, 2))
    rel = np.asarray(xy, float).reshape(-1, 2) - line.xy[i]
    return np.abs(line.t[i, 0] * rel[:, 0] + line.t[i, 1] * rel[:, 1])


def in_station(line: rg.Line, xy: np.ndarray, pad: float = 0.0) -> np.ndarray:
    """For each point, whether it lies within pad of a station's footprint (see STATION_SIDE_M)."""
    xy = np.asarray(xy, float).reshape(-1, 2)
    s, left, _, kind, _ = line.measure(xy)
    left = np.where(ahead_m(line, xy) <= STATION_END_M + pad + line.data["spacing_m"], left, np.inf)  # past an end
    off = line.off[np.clip(np.searchsorted(line.s, s), 0, len(line.s) - 1)]
    beside = (left >= np.minimum(0, off) - STATION_SIDE_M - pad) & (left <= np.maximum(0, off) + STATION_SIDE_M + pad)
    hit = np.zeros(len(xy), bool)
    for st in line.data["stations"]:
        a, b = sorted((st["s_platform_start"], st["s_platform_end"]))
        hit |= (s >= a - STATION_END_M - pad) & (s <= b + STATION_END_M + pad) & beside & (kind != "tunnel")
    return hit


def no_tree(line: rg.Line, xy: np.ndarray, pad: float = 0.0) -> np.ndarray:
    """For each point, whether a tree there would stand in a station: within pad of its footprint, or with its trunk over
    a hall that is open to the sky (see OPEN_HALLS); or on an airfield, where the lidar's canopy is aircraft and hangars
    (no_tree_areas)."""
    xy = np.asarray(xy, float).reshape(-1, 2)
    s, left = line.measure(xy)[:2]
    off = line.off[np.clip(np.searchsorted(line.s, s), 0, len(line.s) - 1)]
    between = (left >= np.minimum(0, off) - HALL_WALL_M) & (left <= np.maximum(0, off) + HALL_WALL_M)
    hit = in_station(line, xy, pad) | no_tree_areas.inside(xy, pad)
    for st in line.data["stations"]:
        if st["name"] in OPEN_HALLS:
            a, b = sorted((st["s_platform_start"], st["s_platform_end"]))
            hit |= (s >= a - HALL_END_M) & (s <= b + HALL_END_M) & between
    return hit


def on_track_bed(line: rg.Line, poly: Polygon, clear_m: float = rg.BAND_M + CLEAR_OF_TRACK_M) -> bool:
    """A footprint within clear_m of the centre of either Red track where it is open or aerial, or with one
    running through it: El Cerrito Plaza's station building (OSM way 549563833) stood across both tracks in
    the cab view. A mapped building is let as near as MAPPED_CLEAR_M, where real ones stand."""
    if not hasattr(line, "open_tracks"):
        left = np.column_stack([-line.t[:, 1], line.t[:, 0]])
        runs = line.measure(line.xy)[3] != "tunnel"
        line.open_tracks = np.vstack([line.xy[runs], (line.xy + line.off[:, None] * left)[runs]])
    ring = np.asarray(poly.exterior.coords)
    c, reach = ring.mean(0), clear_m + 5.0
    near = line.open_tracks[np.abs(line.open_tracks - c).max(1) < np.abs(ring - c).max() + reach]
    return len(near) > 0 and bool(np.any(shapely.distance(shapely.points(near), poly) < clear_m))


def into_tunnel(line: rg.Line, poly: Polygon, tile: "Tile") -> bool:
    """A footprint whose walls would reach down into a shallow tunnel: over the tunnel's bed the lidar
    ground round it (where the walls start) lies under the tunnel's roof (rail + rg.OVER_TUNNEL).
    Near a portal a cut-and-cover box runs just under the street; a house there stood in the bore
    0.5 m off the centre (s -12092 by San Bruno)."""
    x0, y0, x1, y1 = poly.bounds
    gx, gy = np.meshgrid(np.arange(x0, x1 + 2, 2.0), np.arange(y0, y1 + 2, 2.0))
    inside = shapely.contains_xy(poly, gx.ravel(), gy.ravel())
    xy = np.vstack([np.asarray(poly.buffer(0.6).exterior.coords), np.column_stack([gx.ravel(), gy.ravel()])[inside]])
    _, _, outside, kind, rail = line.measure(xy)
    over = (kind == "tunnel") & (outside < CLEAR_OF_TRACK_M)
    if not over.any():
        return False
    ground = tile.ground_at(xy[over])
    return bool(np.any(np.isfinite(ground) & (ground < rail[over] + rg.OVER_TUNNEL)))


def plan_tile(line: rg.Line, st: oa.Stretch, a: float, b: float, feet: list[dict], streets, listed, towers, areas: tuple,
              roads: Polygon | None = None, rails: Polygon | None = None) -> dict:
    out = oa.stretch_dir(st)
    tile = Tile(out / f"lidar_s{a:.0f}.npz")
    aerial = Aerial(line, tile.mid_box, out / f"aerial_s{a:.0f}.jpg")
    rows, tris, parts, owner, colours = [], [], [], [], []
    names = palette(st)
    left_out = []  # footprints this tile owns but does not draw; other ground builds leave them out too
    extra = unmapped(line, tile, [p for p in (clean(f["ring"]) for f in feet) if p is not None], roads, rails)
    if extra:
        for f, s_at in zip(extra, line.measure(np.array([f["ring"].mean(0) for f in extra]))[0]):
            f["s"] = float(s_at)
    for f in feet + extra:
        poly = clean(f["ring"])
        if poly is None or not owns(st, a, b, f["s"]):
            continue
        if on_track_bed(line, poly, MAPPED_CLEAR_M) or in_station(line, [poly.centroid.coords[0]])[0] or into_tunnel(line, poly, tile):
            left_out.append(f["id"])
            continue  # reaches onto the track bed (OSM maps some station canopies as buildings) or into a tunnel
        dist = float(line.tree.query(np.asarray(poly.exterior.coords))[0].min())
        if dist > oa.MID_M:
            continue
        got = (near_building(f, poly, tile, aerial, streets, areas, names) if dist <= oa.NEAR_M
               else mid_building(f, poly, tile, aerial, names, areas[0]))
        if got is None:
            if np.isfinite(tile.cells(poly, mid=dist > oa.NEAR_M)[1]).sum() >= 4:
                left_out.append(f["id"])  # the lidar looked and shows no building there, and OSM gives no height
            continue
        row, mesh = got
        t, p = mesh.arrays()
        unit_rgb = tuple(int(0.5 * v + 0.5 * 150) for v in row["roof_rgb"])
        rgb = {roofs.ROOF: row["roof_rgb"], roofs.INFILL: row["wall_rgb"], roofs.UNIT: unit_rgb}
        tris.append(t)
        parts.append(p)
        owner.append(np.full(len(p), len(rows), np.int32))
        colours.append(np.array([rgb[int(q)] for q in p], np.uint8).reshape(-1, 3))
        row["d_track"] = round(dist, 1)
        rows.append(row)
    for k in reversed(hidden(rows)):
        left_out.append(rows[k]["id"])
        for xs in (rows, tris, parts, owner, colours):
            del xs[k]
    owner = [np.full(len(p), k, np.int32) for k, p in enumerate(parts)]
    listed_here = listed
    all_polys = [p for p in (clean(f["ring"]) for f in feet + extra) if p is not None]
    mine = lambda items: [q for q, s in zip(items, line.measure(np.array([[q["x"], q["y"]] for q in items]).reshape(-1, 2))[0])
                          if owns(st, a, b, float(s))]  # noqa: E731
    street = roadway(ways_by(line, shapely.box(*tile.near_box)))
    crowns = standing(tile, line, off_the_street(mine(trees(tile, line, all_polys, listed_here, towers, decks(out))), street))
    for c in crowns:  # the builder picks a crown's type partly by how near the track it stands
        c["d_track"] = round(float(line.tree.query([c["x"], c["y"]])[0]), 1)
    posts = off_the_street(mine(poles(tile, line, all_polys, streets)), street)
    cat = lambda xs, shape, dt: np.concatenate(xs) if xs else np.zeros(shape, dt)  # noqa: E731
    np.savez_compressed(out / f"plan_s{a:.0f}.npz", tris=cat(tris, (0, 3, 3), np.float32), part=cat(parts, (0,), np.uint8),
                        owner=cat(owner, (0,), np.int32), rgb=cat(colours, (0, 3), np.uint8))
    plan = {"stretch": st.name, "route": st.route, "s0": a, "s1": b, "buildings": rows, "left_out": left_out, "trees": crowns, "poles": posts}
    (out / f"plan_s{a:.0f}.json").write_text(json.dumps(plan))
    stamp(out / f"plan_s{a:.0f}.json", Path(__file__), a - oa.MID_M, b + oa.MID_M)
    kinds = {k: sum(r.get("roof") == k for r in rows) for k in ("flat", "hipped", "pyramid", "gabled", "skillion")}
    bc.log(f"  s {a:.0f}: {sum(r['band'] == 'near' for r in rows)} near and {sum(r['band'] == 'mid' for r in rows)} mid buildings "
           f"{kinds}, {sum(len(t) for t in tris)} triangles; {len(crowns)} trees, {len(posts)} poles")
    return {"s0": a, "near": sum(r["band"] == "near" for r in rows), "mid": sum(r["band"] == "mid" for r in rows), "roofs": kinds,
            "units": sum(r.get("units", 0) for r in rows), "triangles": int(sum(len(t) for t in tris)), "trees": len(crowns), "poles": len(posts)}


# Oakland's street trees, from the City of Oakland's inventory as published in McCoy et al., "A dataset
# of 5 million city trees from 63 US cities" (Scientific Data, 2022; Zenodo record 6726506, CC BY 4.0).
OAKLAND_TREES_URL = "https://zenodo.org/records/6726506/files/Oakland_Final_2022-06-18.csv"
OAKLAND_TREES = oa.CACHE / "trees" / "oakland_2022-06-18.csv"


def listed_trees(line: rg.Line, st: oa.Stretch) -> tuple[np.ndarray, list[str]]:
    """Street trees from the city's inventory where it covers the stretch: San Francisco's
    (fetch_street_trees.py: common names) at Glen Park, Oakland's (scientific names) in Oakland."""
    if st.name == "glen_park":
        rows = json.loads((bc.DATA / "above_ground" / "street_trees.json").read_text())
        return np.array([[t["x"], t["y"]] for t in rows]).reshape(-1, 2), [t["species"] for t in rows]
    if st.name not in ("west_oakland", "red_north"):
        return np.zeros((0, 2)), []
    if not OAKLAND_TREES.exists():
        OAKLAND_TREES.parent.mkdir(parents=True, exist_ok=True)
        OAKLAND_TREES.write_bytes(rg.get(OAKLAND_TREES_URL))
    with OAKLAND_TREES.open(newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["latitude_coordinate"] != "NA" and r["scientific_name"] != "NA"]
    ll = np.array([[float(r["latitude_coordinate"]), float(r["longitude_coordinate"])] for r in rows]).reshape(-1, 2)
    return line.frame.en(ll), [r["scientific_name"] for r in rows]


def check() -> None:
    """Tile ownership at the stretch ends: nothing claimed twice and nothing past the next stretch."""
    wo, rs, gp = oa.STRETCHES["west_oakland"], oa.STRETCHES["red_south"], oa.STRETCHES["glen_park"]
    assert owns(wo, wo.s1 - 500, wo.s1, wo.s1 - 1) and not owns(wo, wo.s1 - 500, wo.s1, wo.s1 + 5)
    assert owns(rs, rs.s1 - 500, rs.s1, -30.0) and not owns(rs, rs.s1 - 500, rs.s1, 10.0)
    assert not owns(gp, gp.s0, gp.s0 + 500, -30.0) and owns(gp, gp.s0, gp.s0 + 500, 10.0)
    assert not owns(rs, rs.s1 - 1000, rs.s1 - 500, -30.0), "only the last tile takes the overrun"
    shed, yard = Polygon([(0, 0), (20, 0), (20, 20), (0, 20)]), [Polygon([(-50, -50), (50, -50), (50, 50), (-50, 50)])]
    assert works({"building": "yes"}, shed, yard) and not works({"building": "yes"}, shed, []), "an untagged shed on industrial land"
    assert works({"building": "yes", "man_made": "storage_tank"}, shed, []) and not works({"building": "house"}, shed, yard)
    assert "blue" in palette(oa.STRETCHES["glen_park"]) and "blue" not in palette(oa.STRETCHES["red_north"])
    open_air_crowns.check()
    box = lambda x, top: {"band": "near", "outline": [[x, 0], [x + 9, 0], [x + 9, 9], [x, 9]], "top": top}  # noqa: E731
    assert hidden([box(0, 5.0), box(0, 5.0), box(0.2, 4.0), box(20, 4.0), box(0, 9.0)]) == [0, 1, 2], "only the tallest of a stack is drawn"
    line = rg.Line()
    sfo = next(x for x in line.data["stations"] if x["name"].startswith("San Francisco Int"))
    i = int(np.abs(line.s - (-15470.0)).argmin())
    n = np.array([-line.t[i][1], line.t[i][0]])  # to the left of travel
    assert in_station(line, [line.xy[i] + 10 * n])[0] and not in_station(line, [line.xy[i] - 40 * n])[0], "SFO's hall clears trees"
    # San Bruno's hall: the lidar's crowns that hung in it, and a shrub 6 m outside its wall.
    hung = [(1624.75, -10929.22), (1625.16, -10927.75), (1624.9, -10931.49), (1624.4, -10934.49), (1623.32, -10921.72)]
    assert no_tree(line, hung).all() and not no_tree(line, [(1742.13, -11138.11)]).any(), "no tree hangs in a hall the ground is cut away for"
    bumpers = line.xy[int(np.abs(line.s - sfo["s_platform_start"]).argmin())]
    t3 = Polygon([(4250, -13450), (4450, -13450), (4450, -13250), (4250, -13250)])  # a block 340 m east of the bumpers, where Terminal 3 stands
    assert not in_station(line, [t3.centroid.coords[0]])[0] and not on_track_bed(line, t3), "past the bumpers is not the station"
    assert in_station(line, [bumpers + 5 * n])[0], "the hall's end at the bumpers still is"
    assert sfo["s_platform_start"] < -15470 < sfo["s_platform_end"] or sfo["s_platform_end"] < -15470 < sfo["s_platform_start"]
    i = int(np.abs(line.s - 19000.0).argmin())  # a 20 m block and a pole 60 m right of the West Oakland aerial
    c = line.xy[i] - 60 * np.array([-line.t[i][1], line.t[i][0]])
    from types import SimpleNamespace
    fake = SimpleNamespace(near_box=(c[0] - 50, c[1] - 50, c[0] + 50, c[1] + 50), cell=0.5, dtm=np.zeros((200, 200)),
                           dsm=np.zeros((200, 200)), multi=np.zeros((100, 100)))
    fake.dsm[80:120, 80:120] = 5.0
    fake.dsm[20:22, 20:22] = 8.0
    found = unmapped(line, fake, [], None)
    assert len(found) == 1 and abs(Polygon(found[0]["ring"]).area - 400) < 40, "the block, not the pole"
    assert storeys_of({"building:levels": "5"}, 25.7) == 5 and storeys_of({}, 25.7) == 9 and storeys_of({"building:levels": "x"}, 6.1) == 2
    assert [mid_face({"tags": t}, shed, []) for t in ({"building": "transportation", "aeroway": "terminal"}, {"building": "warehouse"}, {"building": "house"})] == ["glass", "plain", "windows"]
    assert shop({"shop": "bakery", "building": "yes"}, shed, 3, []) and shop({"building": "yes"}, shed, 1, yard)
    assert not shop({"building": "yes"}, shed, 4, yard) and not shop({"building": "house"}, shed, 1, yard)
    assert newer_than_survey(18.0, 6.0) and not newer_than_survey(12.0, 10.3) and not newer_than_survey(None, 4.0)
    depot = Polygon([(0, 0), (200, 0), (200, 130), (0, 130)])  # the USPS plant's size
    assert works({"building": "yes"}, depot, []) and not works({"building": "apartments"}, depot, []), "big and untagged is not a home"
    line = rg.Line()
    i = int(np.searchsorted(line.s, 35181.0))  # El Cerrito Plaza, aerial track
    p, n = line.xy[i], np.array([-line.t[i, 1], line.t[i, 0]])
    box = lambda c: Polygon(c + np.array([[-15, -15], [15, -15], [15, 15], [-15, 15]]))  # noqa: E731
    assert on_track_bed(line, box(p)), "a footprint spanning the tracks is on the bed"
    assert not on_track_bed(line, box(p + 60 * n)), "a footprint 45 m clear of the track is not"
    i = int(np.abs(line.s - 41540).argmin())  # the warehouse beside our track
    wall = Polygon([line.xy[i] + a * line.t[i] + side * np.array([line.t[i, 1], -line.t[i, 0]]) for a, side in ((-6, 4), (6, 4), (6, 12), (-6, 12))])
    assert on_track_bed(line, wall) and not on_track_bed(line, wall, MAPPED_CLEAR_M), "a mapped building may stand 4 m from the track"
    # West Oakland: OSM's station footprint, way 28714777, spans both tracks with no corner
    # on the bed, and a block whose edge stands a metre past the other track is on that track's bed.
    i = int(np.searchsorted(line.s, 19660.0))
    p, n, off = line.xy[i], np.array([-line.t[i, 1], line.t[i, 0]]), float(line.off[i])
    side = np.sign(off) * n
    t = line.t[i, :2] / np.linalg.norm(line.t[i, :2])
    at = lambda a, l: p + t * a + side * l  # noqa: E731  (metres along the track and toward the other track)
    assert on_track_bed(line, Polygon([at(-43, -14), at(43, -14), at(43, 18), at(-43, 18)])), "the station block"
    assert on_track_bed(line, Polygon([at(-6, abs(off) + 1), at(6, abs(off) + 1), at(6, abs(off) + 7), at(-6, abs(off) + 7)])), \
        "a block by the other track"


def main() -> None:
    warnings.filterwarnings("ignore", "invalid value encountered", RuntimeWarning)
    ap = argparse.ArgumentParser()
    ap.add_argument("--stretch", choices=sorted(oa.STRETCHES))
    ap.add_argument("--tile", type=float, help="only the tile starting at this s")
    ap.add_argument("--check", action="store_true", help="run the tile ownership check and stop")
    ap.add_argument("--fetch", action="store_true",
                    help="only download what the plan reads (OSM and each tile's aerial)")
    args = ap.parse_args()
    if args.check:
        check()
        print("open_air_plan checks pass")
        return
    if args.stretch is None:
        ap.error("--stretch is required")
    st = oa.STRETCHES[args.stretch]
    line = rg.Line()
    data = oa.osm(line, st)
    areas = tuple([g for g in (clean(r) for r in oa.work_areas(line, st, only=kinds)) if g is not None]
                  for kinds in (("industrial", "railway", "port"), ("commercial", "retail")))
    if args.fetch:  # network only: the downloads wait on slow services, so they are a step of their own
        listed_trees(line, st)
        for p in sorted(oa.stretch_dir(st).glob("lidar_s*.npz")):
            fetch_aerial(line, Tile(p).mid_box, p.with_name(p.name.replace("lidar_", "aerial_").replace(".npz", ".jpg")))
            bc.log(f"  {p.stem}: aerial cached")
        return
    feet = oa.footprints(line, data)
    s_feet = line.measure(np.array([f["ring"].mean(0) for f in feet]))[0]
    for f, s in zip(feet, s_feet):
        f["s"] = float(s)
    streets, listed = streets_tree(line, data), listed_trees(line, st)
    tower_xy = [oa.way_xy(line, [e])[0] for e in data["elements"] if e["type"] == "node" and e.get("tags", {}).get("power") == "tower"]
    towers = cKDTree(np.array(tower_xy)) if tower_xy else None
    roads = roads_union(line, data, oa.stretch_dir(st) / "freeway.json")
    rails = rail_tracks(line, st)
    out = oa.stretch_dir(st)
    summary_path = out / "plan.json"
    summary = json.loads(summary_path.read_text()) if summary_path.exists() else {"tiles": {}}
    for a, b in oa.tiles(line, st):
        if args.tile is not None and abs(a - args.tile) > 1:
            continue
        if not (out / f"lidar_s{a:.0f}.npz").exists():
            bc.log(f"  s {a:.0f}: no lidar grids, skipped")
            continue
        summary["tiles"][f"{a:.0f}"] = plan_tile(line, st, a, b, feet, streets, listed, towers, areas, roads, rails)
        summary_path.write_text(json.dumps(summary, indent=1) + "\n")


if __name__ == "__main__":
    main()
