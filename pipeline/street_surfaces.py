"""The streets beside the Red Line as surfaces: asphalt with a crisp edge, a kerb and a raised sidewalk.

The near ground tiles paint their streets at 0.6 m a pixel (pipeline/open_air_ground.py), which from the
outside camera was a grey smear with no edge under the parked cars. Here they are polygons
from the same OpenStreetMap data and the same widths (STREET_W, so the cars of road_traffic.py stand
inside the kerb), laid on the tile's own ground:
  asphalt   every street, driveway and surface car park out to the tile's edge, one shape, so junctions
            are clean, with the corners rounded as kerbs are
  sidewalk  a raised band each side of the streets that have one, within DETAIL_M of the open track
  kerb      the sidewalk's upright edge on both sides, and a kerb round each car park
Bridges and freeways are left out (pipeline/street_bridges.py, open_air_freeway.py draw them), and so are
the track's bed, the trenches and whatever a building stands on.

A shape is laid on the ground by cutting it along the ground's own cells, so it follows the slopes and no
corner of the ground stands through it. Where the ground is flat, 2 by 2 or 4 by 4 cells are taken at once.

  tools/lidar/.venv/bin/python pipeline/street_surfaces.py --check
  tools/lidar/.venv/bin/python pipeline/street_surfaces.py [near_s33500 ...]     (every near tile, or these)
then pipeline/street_markings.py and blender/build_red_ground.py. Run it after open_air_plan.py, whose trees it goes round.

Reads  data/red_line/ground/tiles.json, <near tile>.npz and .json, data/open_air/cache/ground_<tile>.json,
       data/open_air/*/freeway.json, walls.json and plan_s*.json (trees),
       data/red_line/aerial_piers.json
Writes data/red_line/ground/<near tile>_streets.npz: verts (n, 3) and tris (m, 3) of each of road, walk
       and kerb, as road_v, road_t and so on; street_asphalt.png and street_concrete.png beside them, drawn by noise
Run pipeline/wall_ground.py after it: that raises the ground and the streets behind the retaining walls.
"""
from __future__ import annotations

import argparse
import functools
import json
from collections.abc import Iterator

import numpy as np
import shapely
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Polygon, box as rectangle

import build_centerline as bc
import open_air_data as oa
import red_line_ground as rg
import san_bruno_huntington as huntington
import san_bruno_street  # in blender/
from open_air_ground import SIDEWALK_M, SIDEWALK_ON, STREET_W, as_it_lies, lifted, paved_stations, trenches
from shoreline import joined, noise, polygons, triangles
import street_measured
import street_widths

DETAIL_M = 130.0       # sidewalks, kerbs and parking bays this near the open track; asphalt alone further off
AISLE_W = 6.0          # a car park's aisle, as open_air_ground paints it
CORNER_R_M = 4.5       # a kerb's radius at a corner, 15 ft (ASSUMED, usual for local streets)
CORNER_MOST_M2 = 40.0  # a filled corner is no larger; a wider gap is a median or a block's inside
KERB_UP_M = 0.15       # 6 in, the usual kerb
LOT_KERB_M = 0.15
WALK_LEAST_M = 1.2      # 4 ft: what a street leaves in front of a house that stands nearer than its usual kerb
HOUSE_GAP_M = 7.5      # the kerb runs straight past gaps between houses narrower than this; across a street that is CARRIAGE_LEAST_M and two sidewalks
CARRIAGE_LEAST_M = 5.0  # but no street gets narrower than this
ISLAND_M = 1.6         # nor does a street run up against a column of the aerial track
TREE_BED_M = 0.9       # a car park's trees stand in raised beds this far out from the trunk
BED_DOWN_M = 0.04     # a planted bed's earth under its kerb
LIFT_M = 0.07          # the asphalt over the drawn ground
FLAT_M = 0.02          # ground this close to a plane is taken as flat
TRACK_CLEAR_M = 4.0    # no street this near a track's centre where it runs on the ground
ROAD_CLEAR_M = 0.3     # past a freeway's edge
LEAST_M2 = 0.05
# Stations that stand on ground of their own, as (s0, s1, l0, l1): Millbrae's track bed between its fences, and
# the part of the road its terminal's columns stand in (blender/build_station_millbrae.py FENCE_L, TERMINAL);
# San Bruno's hall and its openings to the sky. The street runs on over the rest of that station.
STATION_GROUND = ((-18585.0, -18349.0, -19.8, 26.0), (-18522.0, -18430.0, -24.0, 0.0), *san_bruno_street.CUTS)
TEX_M, TEX_PX = 6.0, 512  # the asphalt and concrete pictures (build_red_ground.STREET_TEX_M)
# sRGB, as painted: the game multiplies them by MODELS.paintGain (sim/src/config.js), which made the Cab Cam's own grey brown.
# In its light they are an albedo of 0.12 and 0.24: worn asphalt has 0.10 to 0.15 and old concrete about 0.20,
# new 0.35 (Berkeley Lab, https://eta-publications.lbl.gov/sites/default/files/e-b-cool-pavement-campaign.pdf).
ASPHALT, CONCRETE = (52, 54, 55), (76, 78, 77)
BAY_M, BAY_DEPTH_M = 2.7, 5.5  # 9 ft by 18 ft bays
LANE_BETWEEN_M = 7.3   # 24 ft between rows
CAR_HALF_W, CAR_HALF_L, CLIP_M2 = 0.95, 2.4, 0.2  # a car and the room round it; that may reach this far over a kerb
# A divided road: each one-way half is drawn its class's width on the right, but on the left only as far as
# its lanes and a gutter reach, and between the two halves lies a kerbed, planted median. Its lanes stand centred on the
# mapped line, as street_corridors.py paints them (that module reaches this one through street_markings.py).
LANE_M = 3.6           # 12 ft (Caltrans Highway Design Manual 301.1; street_corridors.LANE_M)
GUTTER_M = 0.6         # 2 ft: the gutter pan between the inner lane and the median kerb (ASSUMED, the usual cast-in gutter)
MEDIAN_LEAST_M = 1.2   # a median narrower than this is left to the asphalt (ASSUMED)
PAIR_M = 40.0          # the two halves of one road lie no farther apart than this (street_corridors.PAIR_M)
PAIR_STEP_M = 2.0      # the halves are compared this often along them
MEDIAN_AREA_M2 = 10.0  # and a piece of one smaller than this, by a junction
AERIAL_PAST_M = 3.0    # ASSUMED: a BART aerial's deck reaches about 2.3 m past each track's centre, its shade a little more
EASE_SAMPLES = 5       # a half's inner edge eases over this many steps where its median starts or ends
# A median is one width along its road, its edges smooth (the halves' mapped lines wander, and a median
# drawn to their gap kinked, and the yellow lines round it with it): the aerial's (street_measured) or else the gap's
# median less the lanes, between MEDIAN_LEAST_M and MEDIAN_MOST_M; the gap is smoothed over GAP_SMOOTH samples first.
MEDIAN_MOST_M = 6.0    # ASSUMED: wider than this, the halves are two streets more than one road's median
GAP_SPIKE, GAP_SMOOTH = 9, 21   # samples (PAIR_STEP_M apart): a median filter for steps, then a mean


class Ground:
    """A near tile's drawn ground: a grid of square cells, each two triangles split from its south-west corner."""

    def __init__(self, verts: np.ndarray, faces: np.ndarray, cell: float = rg.CELL_M) -> None:
        v = verts.astype(float)
        self.cell = cell
        ij = np.round(v[:, :2] / cell).astype(int)
        self.at = ij.min(0)  # the first corner, in cells
        ij = ij - self.at
        self.z = np.full(ij.max(0) + 1, np.nan)
        self.z[tuple(ij.T)] = v[:, 2]
        self.drawn = np.zeros(np.array(self.z.shape) - 1, bool)
        self.drawn[tuple(ij[faces].min(1).T)] = True

    def height(self, xy: np.ndarray) -> np.ndarray:
        """The drawn ground's height at points; NaN off the tile."""
        f = np.asarray(xy, float).reshape(-1, 2) / self.cell - self.at
        shape = np.array(self.drawn.shape)
        k = np.clip(np.floor(f).astype(int), 0, shape - 1)
        inside = ((f > -1e-3) & (f < shape + 1e-3)).all(1)
        (u, v), (i, j) = np.clip(f - k, 0, 1).T, k.T
        near = np.where(u > v, self.z[i + 1, j], self.z[i, j + 1])  # the corner of the half the point lies in
        corners = np.stack([self.z[i, j], near, self.z[i + 1, j + 1]])
        share = np.stack([1 - np.maximum(u, v), abs(u - v), np.minimum(u, v)])
        share[share < 1e-3] = 0  # on an edge the far corner may be off the tile
        z = np.where(share > 0, share * corners, 0).sum(0) / share.sum(0)
        return np.where(inside, z, np.nan)

    def outline(self) -> shapely.Geometry:
        i, j = np.nonzero(self.drawn)
        x, y = (i + self.at[0]) * self.cell, (j + self.at[1]) * self.cell
        return shapely.union_all(shapely.box(x, y, x + self.cell, y + self.cell))

    def patches(self) -> np.ndarray:
        """The ground cut into pieces that are each flat to FLAT_M: 4 by 4, 2 by 2 or single cells, or half a cell."""
        out = []
        for i in range(0, self.drawn.shape[0], 4):
            for j in range(0, self.drawn.shape[1], 4):
                out += self._patch(i, j, 4)
        return np.array(out, object)

    def _patch(self, i: int, j: int, n: int) -> list[Polygon]:
        here = self.drawn[i:i + n, j:j + n]
        if not here.any():
            return []
        x, y = (i + self.at[0]) * self.cell, (j + self.at[1]) * self.cell
        size = n * self.cell
        if here.shape == (n, n) and here.all():
            z = self.z[i:i + n + 1, j:j + n + 1]
            a, b = np.mgrid[0:n + 1, 0:n + 1]
            A = np.column_stack([a.ravel(), b.ravel(), np.ones(a.size)])
            if np.abs(A @ np.linalg.lstsq(A, z.ravel(), rcond=None)[0] - z.ravel()).max() < FLAT_M / 2:
                return [rectangle(x, y, x + size, y + size)]
        if n == 1:
            return [Polygon([(x, y), (x + size, y), (x + size, y + size)]), Polygon([(x, y), (x + size, y + size), (x, y + size)])]
        h = n // 2
        return [p for a in (0, h) for b in (0, h) for p in self._patch(i + a, j + b, h)]


def is_street(tags: dict) -> bool:
    """A street this script draws: not a freeway, a bridge or a tunnel."""
    kind = tags.get("highway", "")
    return kind in STREET_W and not kind.startswith("motorway") and not lifted(tags)


def is_lot(tags: dict, xy: np.ndarray) -> bool:
    return (tags.get("amenity") == "parking" and tags.get("parking", "surface") == "surface" and not lifted(tags)
            and len(xy) >= 4 and np.allclose(xy[0], xy[-1]))


def ways_of(line: rg.Line, data: dict) -> list[tuple[dict, np.ndarray]]:
    return [(e["tags"], oa.way_xy(line, e["geometry"])) for e in map(as_it_lies, data["elements"])
            if e["type"] == "way" and "tags" in e and len(e.get("geometry", [])) >= 2]


def near_tiles() -> list[str]:
    return [t["name"] for t in json.loads((rg.OUT / "tiles.json").read_text())["tiles"] if t["name"].startswith("near")]


@functools.lru_cache(maxsize=1)
def near_elements() -> tuple[dict, ...]:
    """The ways of every near tile's street data, each once. The tiles were downloaded on different days, and a
    street mapped in between was in one and not the next, so it stopped at their border."""
    by_id = {e["id"]: as_it_lies(e) for n in near_tiles() for e in json.loads((oa.CACHE / f"ground_{n}.json").read_text())["elements"] if e["type"] == "way"}
    return tuple(e for e in by_id.values() if "tags" in e and len(e.get("geometry", [])) >= 2)


@functools.lru_cache(maxsize=1)
def all_ways(line: rg.Line) -> tuple[list[tuple[dict, np.ndarray]], shapely.STRtree]:
    """Every near tile's ways (near_elements), each street's tags carrying the width it is drawn (drawn_m)."""
    widths = drawn_widths(line)
    ways = [({**e["tags"], "drawn_m": widths[e["id"]]} if e["id"] in widths else e["tags"], oa.way_xy(line, e["geometry"]))
            for e in near_elements()]
    return ways, shapely.STRtree([LineString(xy) for _, xy in ways])


SAME_ROAD_M = 150.0  # a street piece with no lanes of its own, or a short one, is drawn as wide as its road this near


@functools.lru_cache(maxsize=1)
def drawn_widths(line: rg.Line) -> dict[int, float]:
    """How wide each street is drawn, by way id, where that is not its class's width (street_widths). One table for
    the whole line, so a street is as wide on both sides of a tile's edge. A piece takes the length-weighted median of
    the pieces of its road (same name, one-way or not) within SAME_ROAD_M that have a width of their own, so a short turn
    pocket or an untagged piece makes no step; then the width is capped where it would reach a building or the track."""
    rows = []
    for e in near_elements():
        t = e["tags"]
        if not is_street(t) or t.get("service") or t["highway"] not in street_widths.LANE_KINDS or not street_widths.in_batch(t) \
                or (t.get("name") in street_widths.DIVIDED_ONLY and not street_widths.one_way(t)):
            continue
        xy = oa.way_xy(line, e["geometry"])
        mid = np.asarray(LineString(xy).interpolate(0.5, normalized=True).coords)
        measured = street_measured.width_at(t.get("name", ""), mid)[0]
        known = not np.isnan(measured) or street_widths.tagged_width(t) is not None or str(t.get("lanes", "")).isdigit()
        rows.append((e["id"], t, xy, street_widths.width(t, None if np.isnan(measured) else measured), known))
    if not rows:
        return {}
    axes = [LineString(xy) for _, _, xy, _, _ in rows]
    tree = shapely.STRtree(axes)
    buildings, beside = all_buildings(), no_streets(line)
    out = {}
    for i, (ident, t, xy, own, known) in enumerate(rows):
        mates = [j for j in tree.query(axes[i], predicate="dwithin", distance=SAME_ROAD_M) if rows[j][4]
                 and rows[j][1].get("name") == t.get("name") and street_widths.one_way(rows[j][1]) == street_widths.one_way(t)]
        want = own if not t.get("name") or not mates else weighted_median([rows[j][3] for j in mates], [axes[j].length for j in mates])
        before = STREET_W[t["highway"]]
        if want == before:
            continue
        near = buildings.geometries.take(buildings.query(axes[i].buffer(want / 2 + SIDEWALK_M)))
        walls = shapely.union_all([*near, beside.intersection(axes[i].buffer(want / 2 + SIDEWALK_M))])
        walk = SIDEWALK_M if t["highway"] in SIDEWALK_ON and t.get("sidewalk") not in ("no", "none", "separate") else 0.0
        out[ident] = street_widths.capped(want, before, xy, walls, walk)
    return out


def weighted_median(values: list[float], weights: list[float]) -> float:
    order = np.argsort(values)
    v, w = np.asarray(values, float)[order], np.cumsum(np.asarray(weights, float)[order])
    return float(v[np.searchsorted(w, w[-1] / 2)])


def ways_by(line: rg.Line, area: shapely.Geometry) -> list[tuple[dict, np.ndarray]]:
    every, tree = all_ways(line)
    return [every[k] for k in sorted(tree.query(area, predicate="dwithin", distance=30.0))]


@functools.cache
def all_buildings() -> shapely.STRtree:
    """Every near tile's buildings: one that reaches over a border is listed in one tile only."""
    rows = [b for n in near_tiles() for b in json.loads((rg.OUT / f"{n}.json").read_text())["buildings"]]
    return shapely.STRtree([shapely.make_valid(Polygon(b["outline"])) for b in rows])


def width_of(tags: dict) -> float:
    """A street's asphalt, kerb to kerb: its kind's usual width, if nothing better is known (san_bruno_huntington.widths)."""
    return tags.get("drawn_m") or (AISLE_W if tags.get("service") == "parking_aisle" else STREET_W[tags["highway"]])


def strip(xy: np.ndarray, width: float) -> shapely.Geometry:
    return LineString(xy).buffer(width / 2, quad_segs=3)


def lanes_of(tags: dict) -> int:
    """A one-way half's lanes as mapped, else two."""
    return int(tags["lanes"]) if str(tags.get("lanes", "")).isdigit() else 2


def halves(ways: list[tuple[dict, np.ndarray]]) -> dict[int, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """The one-way halves of divided roads, by their index in ways: samples (n, 2) in the direction of travel, the
    left of travel at each (n, 2), and the distance to the road's other half on that side (NaN where there is none).
    The other half is a one-way way of the same name heading the other way, as street_corridors.partner_gap finds it."""
    picks = [k for k, (t, _) in enumerate(ways)
             if is_street(t) and t.get("oneway") in ("yes", "1", "-1") and not t["highway"].endswith("_link") and t.get("name")]
    samples = {}
    for k in picks:
        t, xy = ways[k]
        line = LineString(xy[::-1] if t.get("oneway") == "-1" else xy)
        at = np.linspace(0, line.length, max(int(line.length // PAIR_STEP_M), 1) + 1)
        p = shapely.get_coordinates(shapely.line_interpolate_point(line, at))
        ahead = np.gradient(p, axis=0)
        ahead /= np.maximum(np.hypot(*ahead.T), 1e-9)[:, None]
        samples[k] = (p, ahead, np.column_stack([-ahead[:, 1], ahead[:, 0]]))
    out = {}
    for k in picks:
        p, ahead, left = samples[k]
        mates = [j for j in picks if j != k and ways[j][0]["name"] == ways[k][0]["name"]]
        if not mates:
            continue
        q, q_ahead = np.vstack([samples[j][0] for j in mates]), np.vstack([samples[j][1] for j in mates])
        d, i = cKDTree(q).query(p, distance_upper_bound=PAIR_M)
        ok = np.isfinite(d)
        i = np.where(ok, i, 0)
        lateral = np.einsum("ij,ij->i", q[i] - p, left)
        ok &= (np.einsum("ij,ij->i", q_ahead[i], ahead) < -0.7) & (lateral > 0)
        if ok.any():
            out[k] = (p, left, np.where(ok, lateral, np.nan))
    return out


def smooth_gap(gap: np.ndarray) -> np.ndarray:
    """The gap to the other half without the steps and wander of the mapped lines; NaN where there is none."""
    ok = np.isfinite(gap)
    if ok.sum() < 2:
        return gap
    filled = np.interp(np.arange(len(gap)), np.flatnonzero(ok), gap[ok])
    calm = ndimage.uniform_filter1d(ndimage.median_filter(filled, GAP_SPIKE, mode="nearest"), GAP_SMOOTH, mode="nearest")
    return np.where(ok, calm, np.nan)


def aerial_median(tags: dict, p: np.ndarray) -> bool:
    """Whether the aerial measured this divided road's median here (street_measured)."""
    # with its widths (street_widths.BATCH): at its class's width the median's lanes do not fit (San Pablo Avenue, s 35500 to 36500)
    return street_widths.in_batch(tags) and bool(np.isfinite(street_measured.median_at(tags.get("name", ""), p[[len(p) // 2]])[0]))


def median_width(tags: dict, gap: np.ndarray, p: np.ndarray) -> tuple[float, bool]:
    """The one width of a divided road's median along this half, and whether the aerial gave it: the aerial's, else
    the gap less the lanes."""
    measured = street_measured.median_at(tags.get("name", ""), p[[len(p) // 2]])[0]
    if not np.isnan(measured):
        return float(measured), True
    own = lanes_of(tags) * LANE_M + 2 * GUTTER_M
    spare = gap[np.isfinite(gap)] - own
    return (float(np.clip(np.median(spare), MEDIAN_LEAST_M, MEDIAN_MOST_M)) if len(spare) else MEDIAN_LEAST_M), False


def inner_edge(tags: dict, gap: np.ndarray, p: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """How far a half's asphalt reaches on its left at each sample, and where a median lies beyond it. Where the aerial
    measured the median (street_measured): to its edge, half its one width short of the smoothed middle, where
    that leaves the half a lane (the mapped centrelines of Junipero Serra lie 12 m apart round a 5 m median). Elsewhere
    past the half's lanes and gutter where that leaves MEDIAN_LEAST_M to the middle. Else to the middle and a little
    over, so the two meet."""
    half, own = width_of(tags) / 2, lanes_of(tags) * LANE_M / 2 + GUTTER_M
    if not aerial_median(tags, p):  # the map's gap, as before: past the half's own lanes and gutter
        median = ~np.isnan(gap) & (np.nan_to_num(gap) / 2 - own >= MEDIAN_LEAST_M / 2)
        reach = np.where(np.isnan(gap), half, np.where(median, min(own, half), np.minimum(half, np.nan_to_num(gap) / 2 + 0.5)))
        return ndimage.uniform_filter1d(reach, EASE_SAMPLES, mode="nearest"), median
    g = smooth_gap(gap)
    wide, _ = median_width(tags, g, p)
    median = np.isfinite(g) & (np.nan_to_num(g) - wide >= LANE_M)
    reach = np.where(np.isnan(g), half, np.where(median, np.minimum(half, np.nan_to_num(g) / 2 - wide / 2),
                                                 np.minimum(half, np.nan_to_num(g) / 2 + 0.5)))
    return ndimage.uniform_filter1d(reach, EASE_SAMPLES, mode="nearest"), median


def carriageway(tags: dict, pair: tuple[np.ndarray, np.ndarray, np.ndarray]) -> shapely.Geometry:
    """A divided road's half: its class's width on the right of travel, its inner_edge on the left, round at the ends."""
    p, left, gap = pair
    half = width_of(tags) / 2
    reach, _ = inner_edge(tags, gap, p)
    right = LineString(p).buffer(-half, single_sided=True)
    inside = shapely.make_valid(Polygon(np.vstack([p, (p + left * reach[:, None])[::-1]])))
    ends = [shapely.Point(p[e]).buffer(reach[e], quad_segs=3) for e in (0, -1)]
    return shapely.union_all([right, inside, *ends])


def medians(ways: list[tuple[dict, np.ndarray]], pairs: dict, aerial: bool = False) -> shapely.Geometry:
    """The ground between the two halves of each divided road, where it is at least MEDIAN_LEAST_M wide: a band
    across from each sample with a median to the other half. aerial: only the medians the aerial measured."""
    cuts = []
    for k, (p, left, gap) in pairs.items():
        if aerial and not aerial_median(ways[k][0], p):
            continue
        _, median = inner_edge(ways[k][0], gap, p)
        cuts += [LineString([a, a + side * g]) for a, side, g in zip(p[median], left[median], gap[median])]
    return shapely.union_all(shapely.buffer(cuts, PAIR_STEP_M * 0.6, cap_style="flat")) if cuts else Polygon()


def drawn_streets(ways: list[tuple[dict, np.ndarray]], pairs: dict) -> shapely.Geometry:
    """Each street's own asphalt, before its corners are rounded."""
    return shapely.union_all([carriageway(t, pairs[k]) if k in pairs else strip(xy, width_of(t))
                              for k, (t, xy) in enumerate(ways) if is_street(t)])


def roadway(ways: list[tuple[dict, np.ndarray]]) -> shapely.Geometry:
    """The asphalt of the streets and driveways, its corners rounded; without the car parks."""
    streets = drawn_streets(ways, halves(ways))
    rounded = streets.buffer(CORNER_R_M, quad_segs=3).buffer(-CORNER_R_M, quad_segs=3)
    corners = [p for p in polygons(rounded.difference(streets)) if p.area < CORNER_MOST_M2]
    return shapely.union_all([streets, *corners]).buffer(0.02).simplify(0.05)


def past_houses(streets: shapely.Geometry, ways: list[tuple[dict, np.ndarray]], houses: np.ndarray) -> shapely.Geometry:
    """The asphalt drawn in where houses stand in it or against it: OpenStreetMap has no width for these streets, and
    the usual one for their kind is more than the gap between the houses."""
    shapely.prepare(streets)
    against = houses[shapely.intersects(streets, houses)]
    if not len(against):
        return streets
    fronts = shapely.union_all(against).buffer(HOUSE_GAP_M / 2, join_style="mitre").buffer(WALK_LEAST_M - HOUSE_GAP_M / 2, join_style="mitre")
    least = shapely.union_all([strip(xy, CARRIAGE_LEAST_M) for t, xy in ways if is_street(t)])
    return shapely.union_all([streets.difference(fronts), least])


@functools.cache
def trunks() -> np.ndarray:
    """(x, y) of every tree the open-air tiles plant: open_air_plan.py's, with those the lidar gave since in their place."""
    from verge_growth import both  # it plants them; imported here, for it reads the streets
    rows = [both(json.loads(p.read_text())["trees"], json.loads(p.with_name(p.name.replace("plan", "sparse", 1)).read_text()))
            for p in sorted(oa.OUT.glob("*/plan_s*.json"))]
    return np.array([[t["x"], t["y"]] for row in rows for t in row]).reshape(-1, 2)


@functools.cache
def columns() -> np.ndarray:
    """(x, y) of the aerial track's columns (red_line_open.py, piers_off_streets.py)."""
    rows = json.loads((bc.DATA / "red_line" / "aerial_piers.json").read_text())["piers"]
    return np.array([[p["east"], p["north"]] for p in rows])


@functools.cache
def tree_beds() -> shapely.STRtree:
    return shapely.STRtree(shapely.buffer(shapely.points(trunks()), TREE_BED_M, quad_segs=2))


def driveways(ways: list[tuple[dict, np.ndarray]]) -> shapely.STRtree:
    """The streets' lines that keep a car park's bays off them."""
    lines = [LineString(xy) for t, xy in ways if t.get("highway") in STREET_W and t.get("service") != "parking_aisle"]
    return shapely.STRtree(lines or [shapely.Point(1e9, 1e9)])


TRUCK_YARDS = [(12545.0, 7350.0)]  # a point in each lot mapped as a car park that is full of trailers: 5th Street, West Oakland
# (its trailers are in data/landmarks/traced_yards.json)


def bays(xy: np.ndarray, roads: shapely.STRtree) -> Iterator[tuple[np.ndarray, np.ndarray, np.ndarray, int]]:
    """A car park's bays: (middle, unit vector across the bay, unit vector along it, which way its head lies).
    Double rows along the lot's longest side, LANE_BETWEEN_M between; none on a driveway (roads: their lines) or a tree.
    The one layout for the painted lines (street_markings.py) and the parked cars (road_traffic.py)."""
    lot = shapely.make_valid(Polygon(xy)).buffer(-0.4)
    if lot.area < 120 or any(lot.contains(shapely.Point(p)) for p in TRUCK_YARDS):
        return
    corners = np.array(shapely.minimum_rotated_rectangle(lot).exterior.coords)
    sides = np.diff(corners, axis=0)[:2]
    size = np.hypot(*sides.T)
    long, short = sides[np.argmax(size)], sides[1 - np.argmax(size)]
    length, width = size.max(), size.min()
    u, v = long / length, short / width
    corner = min(corners[:4], key=lambda c: np.dot(c, u + v))
    shapely.prepare(lot)
    y = BAY_DEPTH_M / 2
    while y < width - BAY_DEPTH_M / 2 + 0.1:  # a row, an aisle, then rows in pairs back to back
        facing = y + BAY_DEPTH_M + LANE_BETWEEN_M
        for at, head in [(y, 1)] + ([(facing, -1)] if facing < width else []):
            for x in np.arange(BAY_M / 2, length, BAY_M):
                p = corner + u * x + v * at
                stall = Polygon([p + a * u * CAR_HALF_W + b * v * CAR_HALF_L for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
                if (lot.contains(stall) and not len(roads.query(stall, predicate="dwithin", distance=2.6))
                        and not len(tree_beds().query(stall, predicate="intersects"))):
                    yield p, u, v, head
        y += 2 * BAY_DEPTH_M + LANE_BETWEEN_M


def slanted_bays(roads: shapely.STRtree) -> Iterator[tuple[np.ndarray, np.ndarray, np.ndarray, int]]:
    """The bays traced on a hand-drawn lot (paved_stations.json "bays"), as bays() gives them, but the step u to the next bay
    is not square to the bay. A row: from x, to x, its middle y, which way it leans, one or two bays deep."""
    for name, plan in paved_stations()["bays"].items():
        lot = Polygon(paved_stations()["asphalt"][name]).buffer(-0.4)
        lean, u = np.radians(plan["lean_deg"]), np.array([plan["pitch_m"] / BAY_M, 0.0])
        for x0, x1, y, way, deep in plan["rows"]:
            v = np.array([way * np.cos(lean), np.sin(lean)])
            for x in np.arange(x0, x1, plan["pitch_m"]):
                for along, head in [(0.0, 1)] if deep == 1 else [(-BAY_DEPTH_M / 2, 1), (BAY_DEPTH_M / 2, -1)]:
                    p = np.array([x, y]) + along * v
                    stall = LineString([p - v * CAR_HALF_L, p + v * CAR_HALF_L]).buffer(CAR_HALF_W, cap_style="flat")
                    if (lot.contains(stall) and not len(roads.query(stall, predicate="dwithin", distance=2.0))
                            and not len(tree_beds().query(stall, predicate="intersects"))):
                        yield p, u, v, head


@functools.cache
def freeways() -> shapely.Geometry:
    """Where the freeways lie on the ground (open_air_freeway.py draws them)."""
    rows = [c for p in sorted(oa.OUT.glob("*/freeway.json")) for c in json.loads(p.read_text())["carriageways"]
            if not c["bridge"] and len(c["points"]) > 1]
    return shapely.union_all([LineString([q[:2] for q in c["points"]]).buffer(c["width"] / 2 + ROAD_CLEAR_M, cap_style="flat") for c in rows])


@functools.lru_cache(maxsize=1)
def overhead(line: rg.Line) -> shapely.Geometry:
    """The ground under a BART aerial or a freeway deck. A median there is bare worn concrete: no photo shows anything
    growing in the shade under the 7th Street columns."""
    left = np.column_stack([-line.t[:, 1], line.t[:, 0]])
    spans = []
    for g in line.data["segments"]:
        on = (line.s >= g["s0"]) & (line.s <= g["s1"])
        if g["kind"] == "bridge" and on.sum() > 1:
            lo, hi = (f(0.0, line.off[on])[:, None] + sign * AERIAL_PAST_M for f, sign in ((np.minimum, -1), (np.maximum, 1)))
            spans.append(shapely.make_valid(Polygon(np.vstack([line.xy[on] + lo * left[on], (line.xy[on] + hi * left[on])[::-1]]))))
    rows = [c for p in sorted(oa.OUT.glob("*/freeway.json")) for c in json.loads(p.read_text())["carriageways"] if c["bridge"] and len(c["points"]) > 1]
    decks = [LineString([q[:2] for q in c["points"]]).buffer(c["width"] / 2 + ROAD_CLEAR_M, cap_style="flat") for c in rows]
    return shapely.union_all([*spans, *decks])


@functools.lru_cache(maxsize=1)
def no_streets(line: rg.Line) -> shapely.Geometry:
    """The track's bed where it runs on the ground, the trenches' floors, the freeways and some stations' grounds."""
    left = np.column_stack([-line.t[:, 1], line.t[:, 0]])
    beds = []
    for g in line.data["segments"]:
        on = (line.s >= g["s0"]) & (line.s <= g["s1"])
        under_street = san_bruno_street.STATION_S[0] < (g["s0"] + g["s1"]) / 2 < san_bruno_street.STATION_S[1]  # San Bruno's openings, in STATION_GROUND
        if g["kind"] in ("at_grade", "cut") and on.sum() > 1 and not under_street:
            beds += [LineString(line.xy[on] + off * left[on]).buffer(TRACK_CLEAR_M, cap_style="flat") for off in (0.0, line.off[on][:, None])]
    for s0, s1, l0, l1 in STATION_GROUND:
        on = (line.s >= s0) & (line.s <= s1)
        beds.append(shapely.make_valid(Polygon(np.vstack([line.xy[on] + l0 * left[on], (line.xy[on] + l1 * left[on])[::-1]]))))
    return shapely.union_all([*beds, trenches(line), freeways()])


@functools.lru_cache(maxsize=1)
def by_the_track(line: rg.Line) -> shapely.Geometry:
    opened = [LineString(line.xy[on]) for g in line.data["segments"] if g["kind"] != "tunnel"
              and (on := (line.s >= g["s0"]) & (line.s <= g["s1"])).sum() > 1]
    return shapely.union_all([p.buffer(DETAIL_M) for p in opened])


def clean(g: shapely.Geometry) -> shapely.Geometry:
    return shapely.union_all(polygons(shapely.set_precision(g, 1e-3), LEAST_M2))


def shapes(ways: list[tuple[dict, np.ndarray]], taken: shapely.Geometry, detail: shapely.Geometry, window: shapely.Geometry,
           trees: np.ndarray = np.zeros((0, 2)), columns: np.ndarray = np.zeros((0, 2)),
           houses: np.ndarray = np.zeros(0, object), overhead: shapely.Geometry = Polygon(), yards: shapely.Geometry = Polygon()) -> tuple[shapely.Geometry, shapely.Geometry, shapely.Geometry]:
    """(asphalt, raised concrete, planted medians) in plan; taken is ground with something else on it. A median under
    overhead (a deck) is raised concrete, not planted. yards: paved ground no map has, laid like a car park."""
    pairs = halves(ways)
    between = medians(ways, pairs).difference(drawn_streets(ways, pairs))  # a cross street opens the median
    # a median the aerial measured is laid wherever its road runs on the tile, not only near the track (John Daly
    # Boulevard 300 m out); the rest only near the track, as before (laid tile-wide, Alemany Boulevard's lines broke)
    lay = shapely.union(detail, medians(ways, pairs, aerial=True))
    bed = shapely.union_all(polygons(between.buffer(-MEDIAN_LEAST_M / 4).buffer(MEDIAN_LEAST_M / 4), MEDIAN_AREA_M2)).intersection(lay)
    # The halves stop at their lanes where a median lies between them, so what of it is not laid (out of the band by the
    # track, where nothing is raised, or too small a piece) is asphalt, else it would be a hole in the street.
    beyond = between.difference(bed)
    bare, bed = bed.intersection(overhead), bed.difference(overhead)
    streets = shapely.union(past_houses(roadway(ways), ways, houses), beyond).difference(bed).difference(bare)
    walks = shapely.union_all([strip(xy, width_of(t) + 2 * SIDEWALK_M) for t, xy in ways
                               if is_street(t) and t["highway"] in SIDEWALK_ON and t.get("sidewalk") not in ("no", "none", "separate")])
    # a freeway ramp that comes down to the street opens its sidewalk: the ramp's road runs on into the street
    ramps = shapely.union_all([strip(xy, STREET_W[t["highway"]]) for t, xy in ways if t.get("highway") == "motorway_link" and not lifted(t)])
    walks = walks.difference(streets).difference(bed).difference(ramps)
    paved = shapely.union_all([walks, streets])
    lots = shapely.union_all([shapely.make_valid(Polygon(xy)) for t, xy in ways if is_lot(t, xy)] + [yards]).difference(paved)
    edges = shapely.union_all([p.boundary for p in polygons(lots, 20.0)]).difference(paved.buffer(0.3))
    lot_kerbs = edges.buffer(LOT_KERB_M, cap_style="flat").intersection(lots)
    shapely.prepare(lots)
    beds = shapely.buffer(shapely.points(trees[shapely.contains_xy(lots, *trees.T)]), TREE_BED_M, quad_segs=2)  # a tree in a car park
    islands = shapely.union_all(shapely.buffer(shapely.points(columns), ISLAND_M, quad_segs=2)).intersection(shapely.union_all([streets, lots]))
    here = window.difference(taken)
    raised = clean(shapely.union_all([walks, lot_kerbs, *beds.ravel(), islands, bare]).intersection(detail).intersection(here))
    bed = clean(bed.intersection(lay).intersection(here).difference(raised))
    asphalt = clean(shapely.union_all([streets, lots]).intersection(here).difference(raised).difference(bed))
    return asphalt, raised, bed


def faces_along(ring: np.ndarray, edge: shapely.Geometry, ground: Ground, lift: float) -> np.ndarray:
    """Upright faces (m, 3, 3) from the ground to lift under the sides of ring that lie on edge (the others
    are cuts along the ground's cells); the raised side is on the left of the ring's direction."""
    on = shapely.dwithin(shapely.points((ring[:-1] + ring[1:]) / 2), edge, 0.01)
    p, q = ring[:-1][on], ring[1:][on]
    zp, zq = ground.height(p), ground.height(q)
    a, b, c, d = (np.column_stack([e, z + h]) for e, z, h in ((p, zp, 0.0), (q, zq, 0.0), (q, zq, lift), (p, zp, lift)))
    return np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])


def laid(shape: shapely.Geometry, patches: np.ndarray, ground: Ground, lift: float, edged: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """A plan shape as triangles (n, 3, 3) lift over the ground and, if edged, the upright faces round it."""
    top, faces = [np.zeros((0, 3, 3))], [np.zeros((0, 3, 3))]
    edge = shape.boundary
    shapely.prepare([shape, edge])
    for cut in shapely.intersection(shape, patches[shapely.intersects(shape, patches)]):
        for piece in polygons(cut, LEAST_M2):
            xy = triangles(piece)
            top.append(np.dstack([xy, (ground.height(xy.reshape(-1, 2)) + lift).reshape(-1, 3)]))
            if edged:
                solid = shapely.geometry.polygon.orient(piece)  # the inside on the left of every ring
                faces += [faces_along(np.asarray(r.coords)[:, :2], edge, ground, lift) for r in (solid.exterior, *solid.interiors)]
    return np.concatenate(top), np.concatenate(faces)


def tile(line: rg.Line, name: str) -> dict[str, np.ndarray]:
    g = np.load(rg.OUT / f"{name}.npz")
    ground = Ground(g["verts"], g["faces"])
    window = ground.outline()
    ways = ways_by(line, window)
    traced = name in san_bruno_street.TILES
    if traced:
        ways = huntington.widths(line, ways, STREET_W)
    blocks = all_buildings()
    houses = blocks.geometries[blocks.query(window)]
    taken = shapely.union_all([*houses, no_streets(line).intersection(window)])
    yards = shapely.union_all([Polygon(paved_stations()["asphalt"][k]) for k in paved_stations()["laid"]])  # the rest have a station model's own ground, or look right painted
    asphalt, raised, bed = shapes(ways, taken, by_the_track(line), window, trunks(), columns(), houses, overhead(line), yards)
    if traced:
        whole = shapely.union(huntington.zone(), huntington.parts()["road"])  # its asphalt runs past the zone into five side streets
        asphalt, raised, bed = (g.difference(whole) for g in (asphalt, raised, bed))
    patches = ground.patches()
    road = np.concatenate([laid(g, patches, ground, LIFT_M)[0] for g in (huntington.bands(asphalt) if traced else [asphalt])])
    walk, kerb = laid(raised, patches, ground, LIFT_M + KERB_UP_M, edged=True)
    planted, bed_kerb = laid(bed, patches, ground, LIFT_M + KERB_UP_M - BED_DOWN_M, edged=True)  # a divided road's median
    drawn = [("road", road), ("walk", walk), ("kerb", np.concatenate([kerb, bed_kerb])), ("bed", planted)]
    if traced:
        here = {k: clean(g.intersection(window).difference(no_streets(line))) for k, g in huntington.parts().items()}
        walk, kerb = laid(here["walk"], patches, ground, LIFT_M + KERB_UP_M, edged=True)
        drawn += [("traced_road", laid(here["road"], patches, ground, LIFT_M)[0]), ("traced_walk", walk), ("traced_kerb", kerb),
                  ("traced_bed", laid(here["bed"], patches, ground, LIFT_M + KERB_UP_M - BED_DOWN_M)[0])]
    out = {}
    for part, tri in drawn:
        if np.isnan(tri).any():
            raise ValueError(f"{name}: {part} reaches off the tile's ground")
        out[f"{part}_v"], out[f"{part}_t"] = joined(tri) if len(tri) else (np.zeros((0, 3), np.float32), np.zeros((0, 3), np.int32))
        if part.startswith("traced"):
            out[f"{part}_uv"] = huntington.along(out[f"{part}_v"][:, :2].astype(float)).astype(np.float32)
    if traced:
        out["road_shade"] = huntington.shade(out["road_v"][:, :2].astype(float), asphalt, ASPHALT).astype(np.float32)
    return out


def on_asphalt(made: dict[str, np.ndarray], cars: np.ndarray) -> np.ndarray:
    """Which of the cars (x, y, heading) stand on a tile's asphalt and clear of its kerbs; made: what tile() gives."""
    ahead = np.column_stack([np.cos(cars[:, 2]), np.sin(cars[:, 2])])
    side = np.column_stack([-ahead[:, 1], ahead[:, 0]])
    body = shapely.polygons(np.stack([cars[:, :2] + a * CAR_HALF_L * ahead + b * CAR_HALF_W * side for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], 1))
    road, walk = (shapely.STRtree(shapely.polygons(np.concatenate([made[f"{p}_v"][made[f"{p}_t"]][:, :, :2] for p in parts if f"{p}_v" in made]).astype(float)))
                  for parts in (("road", "traced_road"), ("walk", "traced_walk", "traced_bed", "bed")))
    ok = np.zeros(len(cars), bool)
    ok[road.query(shapely.points(cars[:, :2]), predicate="intersects")[0]] = True
    i, j = walk.query(body, predicate="intersects")
    return ok & (np.bincount(i, shapely.area(shapely.intersection(body[i], walk.geometries[j])), len(cars)) < CLIP_M2)


def surface(name: str, colour: tuple[int, int, int], patches: float, grain: float, seed: int) -> None:
    """A wrapping picture TEX_M across of one surface: its colour, worn patches a metre or so wide and the stones' grain."""
    n = TEX_PX
    wear = sum(noise(n, n, (m * n / TEX_M, m * n / TEX_M), seed + k) for k, m in enumerate((1.0, 0.3))) / np.sqrt(2)
    speckle = np.random.default_rng(seed + 9).standard_normal((n, n))
    shade = 1 + patches * wear + grain * speckle
    Image.fromarray(np.clip(np.array(colour) * shade[..., None], 0, 255).round().astype(np.uint8)).save(rg.OUT / f"street_{name}.png")


def check() -> None:
    """Two streets crossing on a slope with a hollow: the asphalt covers both once, over the ground everywhere,
    with a kerb's height up to the sidewalk."""
    n = 13
    X, Y = np.meshgrid(np.arange(n) * 10.0, np.arange(n) * 10.0, indexing="ij")
    z = 0.03 * X + 1.5 * np.exp(-((X - 80) ** 2 + (Y - 60) ** 2) / 300)
    i, j = (a.ravel() for a in np.meshgrid(np.arange(n - 1), np.arange(n - 1), indexing="ij"))
    faces = np.column_stack([i * n + j, (i + 1) * n + j, (i + 1) * n + j + 1, i * n + j + 1])
    ground = Ground(np.column_stack([X.ravel(), Y.ravel(), z.ravel()]), faces)
    ways = [({"highway": "residential"}, np.array([[5.0, 60], [115, 60]])), ({"highway": "residential"}, np.array([[60.0, 5], [60, 115]]))]
    window, patches = ground.outline(), ground.patches()
    assert abs(sum(p.area for p in patches) - 120 ** 2) < 1e-6 and len(patches) < 2 * 144, "the patches cover the ground, some of them merged"
    asphalt, raised, _ = shapes(ways, Polygon(), window, window)
    w = STREET_W["residential"]
    assert 2 * 110 * w - w ** 2 < asphalt.area < 2 * (110 + w) * w - w ** 2 + 4 * 6, "both streets, the crossing once, the corners rounded"
    assert raised.intersection(asphalt).area < 0.01
    ramp = ({"highway": "motorway_link", "oneway": "yes"}, np.array([[90.0, 115], [90, 60 + w / 2]]))
    mouth = shapely.Point(90, 60 + w / 2 + SIDEWALK_M / 2)
    assert raised.contains(mouth) and not shapes([*ways, ramp], Polygon(), window, window)[1].contains(mouth), "no sidewalk across a ramp's mouth"
    road, _ = laid(asphalt, patches, ground, LIFT_M)
    walk, kerb = laid(raised, patches, ground, LIFT_M + KERB_UP_M, edged=True)
    a, b = road[:, 1, :2] - road[:, 0, :2], road[:, 2, :2] - road[:, 0, :2]
    plan = (a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) / 2
    assert (plan > 0).all() and abs(plan.sum() - asphalt.area) < 0.5, "the road faces up and covers its plan"
    share = np.random.default_rng(1).dirichlet((1, 1, 1), 20)
    for tri, lift in ((road, LIFT_M), (walk, LIFT_M + KERB_UP_M)):
        p = np.einsum("kc,tcx->tkx", share, tri).reshape(-1, 3)
        over = p[:, 2] - ground.height(p[:, :2])
        assert abs(over - lift).max() < 2 * FLAT_M, f"{over.min():.3f} to {over.max():.3f} over the ground"
    normal = np.cross(kerb[:, 1] - kerb[:, 0], kerb[:, 2] - kerb[:, 0])
    ahead = kerb.mean(1)[:, :2] + 0.05 * normal[:, :2] / np.linalg.norm(normal, axis=1, keepdims=True)
    assert len(kerb) and not shapely.contains_xy(raised, *ahead.T).any(), "the kerb faces away from the sidewalk"
    assert 0.4 < shapely.contains_xy(asphalt, *ahead.T).mean() < 0.6, "half of it to the street, half to the lots"
    houses = np.array([rectangle(x, 63.0, x + 8, 70.0) for x in (20, 30)], object)  # their fronts 3 m from a middle that has 5.2 m of asphalt
    asphalt, raised, _ = shapes(ways, shapely.union_all(houses), window, window, houses=houses)
    asphalt, raised = asphalt.buffer(1e-3), raised.buffer(1e-3)
    assert not asphalt.intersects(shapely.Point(29, 62.8)) and raised.contains(shapely.Point(24, 62.75)), "a sidewalk in front of the houses and past the gap between"
    assert asphalt.contains(shapely.Point(24, 62.4)) and asphalt.contains(shapely.Point(50, 65)), "the least carriageway stays, and further on the usual width"
    made = {"road_v": road.reshape(-1, 3), "road_t": np.arange(len(road) * 3).reshape(-1, 3), "walk_v": walk.reshape(-1, 3), "walk_t": np.arange(len(walk) * 3).reshape(-1, 3)}
    kerb_y = 60 - w / 2
    assert on_asphalt(made, np.array([[30, kerb_y + 1.2, 0], [30, kerb_y + 0.5, 0], [30, 30, 0]])).tolist() == [True, False, False], "cars beside, over and far from the kerb"
    # a divided road (7th Street in West Oakland): two one-way halves 13 m apart, two lanes each, have a
    # planted median between their lanes, kerbed and clear of sidewalk; mapped 7 m apart they are one sheet of asphalt
    for apart, median in ((13.0, True), (7.0, False)):
        halves = [({"highway": "secondary", "oneway": "yes", "lanes": "2", "name": "A"}, np.array([[5.0, 60], [115, 60]])),
                  ({"highway": "secondary", "oneway": "yes", "lanes": "2", "name": "A"}, np.array([[115.0, 60 + apart], [5, 60 + apart]]))]
        asphalt, raised, bed = shapes(halves, Polygon(), window, window)
        middle = shapely.Point(60, 60 + apart / 2)
        assert bed.contains(middle) == median and asphalt.contains(middle) != median, f"{apart} m apart: median {bed.contains(middle)}"
        assert asphalt.contains(shapely.Point(60, 60 + LANE_M / 2)) and asphalt.contains(shapely.Point(60, 60 + apart - LANE_M / 2)), "both inner lanes are asphalt"
        assert raised.intersection(bed).area < 0.01 and asphalt.intersection(bed).area < 0.01
        if median:
            wide = apart - 2 * (2 * LANE_M / 2 + GUTTER_M)
            assert abs(bed.area / 110 - wide) < 0.6, f"the median {bed.area / 110:.2f} m wide, {wide:.2f} wanted"
            deck = shapely.box(40, 0, 80, 120)  # under an aerial the median is bare kerbed concrete, planted either side
            asphalt, raised, bed = shapes(halves, Polygon(), window, window, overhead=deck)
            assert raised.contains(middle) and not bed.contains(middle) and not asphalt.contains(middle), "a median under a deck is raised concrete"
            assert bed.contains(shapely.Point(20, 60 + apart / 2)), "and planted out from under it"
            band = shapely.box(0, 0, 60, 120)  # out of the band by the track nothing is raised: the median stays street, not a hole
            asphalt, raised, bed = shapes(halves, Polygon(), band, window)
            beyond = shapely.Point(90, 60 + apart / 2)
            assert asphalt.contains(beyond) and bed.contains(shapely.Point(30, 60 + apart / 2)), "a median past the band is asphalt"
    # Junipero Serra by Daly City: halves mapped 12 m apart, 3 lanes and 2, round the 5 m median the aerial shows
    js = [({"highway": "secondary", "oneway": "yes", "lanes": "3", "name": "Junipero Serra Boulevard"}, np.array([[-3200.0, -4000], [-3090, -4000]])),
          ({"highway": "secondary", "oneway": "yes", "lanes": "2", "name": "Junipero Serra Boulevard"}, np.array([[-3090.0, -3988], [-3200, -3988]]))]
    box = shapely.box(-3210, -4020, -3080, -3970)
    _, _, bed = shapes(js, Polygon(), box, box)
    across = bed.intersection(LineString([(-3145, -4010), (-3145, -3978)])).length
    assert 4.0 < across < 5.6, f"the aerial's median is laid where the mapped halves leave half a lane: {across:.1f} m"
    _, _, bed = shapes(js, Polygon(), shapely.box(-3210, -4020, -3150, -3970), box)
    assert bed.contains(shapely.Point(-3110, -3994)), "and past the band by the track, as the aerial shows it"
    lot =np.array([[0, 0], [60, 0], [60, 36], [0, 36], [0, 0]], float)
    got = list(bays(lot, driveways([])))
    assert not list(bays(lot - lot[:-1].mean(0) + TRUCK_YARDS[0], driveways([]))), "a truck yard has no car bays"
    assert 60 <= len(got) <= 88 and all(0 < p[0] < 60 and 0 < p[1] < 36 for p, *_ in got), f"{len(got)} bays in a 60 by 36 m lot"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tiles", nargs="*")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        check()
        print("street_surfaces checks pass")
        return
    surface("asphalt", ASPHALT, 0.03, 0.07, 1)
    surface("concrete", CONCRETE, 0.04, 0.03, 2)
    line = rg.Line()
    names = args.tiles or near_tiles()
    total = 0
    for name in names:
        got = tile(line, name)
        np.savez_compressed(rg.OUT / f"{name}_streets.npz", **got)
        counts = {k[:-2]: len(t) for k, t in got.items() if k.endswith("_t")}
        total += sum(counts.values())
        bc.log(f"  {name}: {sum(counts.values()):,} triangles {counts}")
    bc.log(f"{total:,} triangles in {len(names)} tiles, {total // max(len(names), 1):,} a tile")


if __name__ == "__main__":
    main()
