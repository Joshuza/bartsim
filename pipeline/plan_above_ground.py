"""Measure everything above ground on the first stretch (Balboa Park to the Glen Park portal)
from lidar and OpenStreetMap, ready for blender/build_above_ground.py to model.

Run after pipeline/fetch_lidar.py, pipeline/lidar_grids.py and pipeline/fetch_ortho.py, with the lidar environment:
  tools/lidar/.venv/bin/python pipeline/plan_above_ground.py
  ... pipeline/plan_above_ground.py --fences-only   lays FILM_FENCES over plan.npz's fences, measuring nothing again

Reads  data/lidar/corridor_grids.npz (bare earth, highest return, bridge decks, 0.5 m cells),
       data/above_ground/osm/corridor.json (OpenStreetMap: buildings, streets, the other track),
       assets/sf/centerline.json, assets/sf/sections.json.
Writes data/above_ground/plan.npz   terrain cross-sections (one row every ROW_M metres of track),
                                    walls, ivy, fences and the other track's offset per row
       data/above_ground/plan.json  bridge decks, trees, buildings and I-280's carriageways
                                    (each building with its lidar roof, flat or gabled, and the
                                    outline edge facing its street)

Everything is in the centerline's frame: x east, y north, z NAVD88 metres (as track.glb), and
along the track s (arclength) and l (metres left of the track centre).

How the open cut is read from the lidar. For each cross-section the ground is sampled across
the track. The cut floor is the level ground around the track; walking outward, the wall foot
is where the ground first rises 0.8 m above the floor, and the wall top is where the ground
stops climbing steeper than 45 degrees. That finds tall retaining walls and low ledges below
planted slopes alike. Ivy is where unclassified returns (plants) rise above a wall's top.
"""
from __future__ import annotations

import json
import math
import warnings
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
GRIDS = ROOT / "data" / "lidar" / "corridor_grids.npz"
OSM = ROOT / "data" / "above_ground" / "osm" / "corridor.json"
OUT = ROOT / "data" / "above_ground"

S_RANGE = (0.0, 1560.0)  # terrain from the south end of Balboa Park to past the Glen Park portal
ROW_M = 2.0  # one cross-section every 2 m, as the centerline's points
# Over open track nothing of a tree stands between the cut's walls or within the ballast's reach of
# either track, and no leaf hangs lower than CROWN_OVER_RAIL_M over the rail there. Crowns on the
# banks lean over the cut, and a crown's trunk was put under its highest return: that left a
# full-size tree between the tracks at s 809, and 61 of 684 trunks stood on
# the bed. BART's dynamic envelope tops out about 4.4 m over the rail (Facilities Standards); 5.5
# leaves the roof clear with room for the crowns' sway.
CROWN_OVER_RAIL_M = 5.5
REACH_M = 150.0  # terrain this far either side of the track (the lidar corridor is 180 m)
# Lateral offsets of the terrain columns beyond each wall, dense near the track.
SIDE_OFFSETS = [0.0, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.5, 8.0, 10.0, 12.0, 15.0, 18.0, 22.0, 26.0,
                31.0, 37.0, 44.0, 52.0, 61.0, 71.0, 83.0, 97.0, 113.0, 130.0, 150.0]
DECK_CELL_M = 1.0  # bridge decks are modelled as 1 m height fields
FLOOR_COLUMNS = 18  # columns across the cut floor between the two wall feet
CAP_M = 0.3  # concrete coping on top of each wall, ASSUMED
FLOOR_U = -0.45  # cut floor below our top of rail: between ballast top (-0.21) and toe (-0.75), build_track.py
BOX_CLEAR_U = 5.0  # over the tunnel kit's boxes the ground stays this high (BOX_TOP 4.45 + roof)
OTHER_HALF_M = 3.4  # either side of the other track's centre, the ground over its own tunnel is held as over a box (half of 5 m, plus outline)
BOX_HALF = (-3.6, 4.2)  # l range kept clear over a box (BOX_RIGHT -2.25 and BOX_LEFT 2.75 plus outline)
STATION = (280.0, 533.17)  # the station model's gap (tunnel kit: platform +- 20 m)
# Balboa Park's model (blender/build_station_balboa_park.py) builds its cut walls up to strips
# of ground from l -6.7 to +15.9 and ends at its north headwall at s 515.5, where a box stub
# runs on to the tunnel kit's box; the terrain leaves that open, and keeps the stub buried.
STATION_CUT = (-6.7, 15.9)
STATION_HOLE_END = 515.5
STATION_DECK_U = 12.0  # inside the station's cut, ground lower than this is the station's own
# [FILM] frames 28680 to 28740: from s 1086 to 1172 the right side of the cut is no wall but a low
# kerb at the ballast's edge with a chain-link fence on it and the apartment block's yard behind. The
# lidar's wall search runs past it (lower than its 0.8 m step) out to the yard's far edge, 7 to 10 m
# away. (s0, s1, foot l, top above the rail, fence height); top and fence ASSUMED from the frames.
KERB_RIGHT = (1086.0, 1172.0, -3.2, 0.25, 1.8)
FENCE_RANGE_M = (1.0, 2.6)  # a chain-link fence on a wall top stands this tall (lidar, s 1270 to 1420)
# [FILM] Up to the Glen Park mouth a chain-link fence stands on both walls' tops (Cab Cam north 141.75 s on
# the right, south 286.8 s on the left of a northbound train). The lidar sees its thin wire only in pieces, too few for
# fence_on's runs: over the right wall from s 1290 to 1420 its highest returns stand 1.9 to 2.4 m over the top, and
# on the left the trees behind hide it. (side, s0, s1, height over the top); s1 is past the mouth, so it runs to the cut's end.
FILM_FENCES = (("right", 1290.0, 1470.0, 2.2), ("left", 1368.0, 1470.0, 2.2))
IVY_MAX_M = 3.0  # taller growth behind a wall is a tree, not ivy
BALLAST_CLEAR_M = 2.9  # wall feet stay at least this far from a track centre (ballast toe 2.6 m)
TREE_MIN_H = 2.5  # canopy taller than this above ground becomes a tree; 1.0 near the track (hedges)
MIN_GREENNESS = 0.05  # excess green of a crown in the aerial photo (leaves, not cars or roofs)
MIN_CROWN_M2, MIN_CROWN_FAR_M2 = 4.0, 20.0  # smallest crown kept within / beyond 60 m of the track
OTHER_TRACK_WAY = 28049692  # OSM way of the other (southbound) track through the open stretch
FREEWAY_STEP_M = 5.0  # I-280's carriageways are sampled this often
GABLE_MIN_DROP_M = 1.0  # a roof whose sides fall this much below its ridge is pitched (a 3/12 pitch on a 5 m half-width falls 1.25 m)
GABLE_RECT = 0.8  # pitched roofs only on footprints this close to their bounding rectangle
STREET_KINDS = {"residential", "tertiary", "secondary", "primary", "unclassified", "living_street"}
FRONT_M = 30.0  # a house fronts the nearest street this close (ASSUMED: the standard San Francisco lot is 100 ft, 30.5 m, deep)
GABLE_FIT = 0.8  # ...and only where the gable leaves this much of the flat roof's scatter or less


class Frame:
    """The centerline's local frame (pipeline/build_centerline.py): linear in longitude and latitude."""

    def __init__(self, lat0: float, lon0: float) -> None:
        a, f = 6378137.0, 1 / 298.257223563
        e2, s = f * (2 - f), math.sin(math.radians(lat0))
        self.lat0, self.lon0 = lat0, lon0
        self.n = math.radians(a * (1 - e2) / (1 - e2 * s * s) ** 1.5)
        self.e = math.radians(a / math.sqrt(1 - e2 * s * s) * math.cos(math.radians(lat0)))

    def en(self, lon: float, lat: float) -> tuple[float, float]:
        return (lon - self.lon0) * self.e, (lat - self.lat0) * self.n


class Track:
    def __init__(self) -> None:
        self.data = json.loads((ROOT / "assets" / "sf" / "centerline.json").read_text())
        p = np.array(self.data["points"])
        self.s, self.xyz = p[:, 0], p[:, 1:4]
        self.frame = Frame(self.data["origin"]["lat"], self.data["origin"]["lon"])

    def at(self, s: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(x, y, z) of the rail centre, unit tangent and unit left normal, for each s."""
        s = np.atleast_1d(s)
        pos = np.column_stack([np.interp(s, self.s, self.xyz[:, k]) for k in range(3)])
        d = np.column_stack([np.interp(s + 1, self.s, self.xyz[:, k]) - np.interp(s - 1, self.s, self.xyz[:, k]) for k in (0, 1)])
        t = d / np.linalg.norm(d, axis=1, keepdims=True)
        return pos, t, np.column_stack([-t[:, 1], t[:, 0]])

    def sl(self, xy: np.ndarray) -> np.ndarray:
        """(s, l) of world points (nearest centerline point, projected on its tangent)."""
        out = []
        for p in np.atleast_2d(xy):
            i = int(np.hypot(*(self.xyz[:, :2] - p).T).argmin())
            _, t, n = self.at(self.s[i])
            v = p - self.xyz[i, :2]
            out.append((self.s[i] + v @ t[0], v @ n[0]))
        return np.array(out)


class Grids:
    def __init__(self) -> None:
        g = np.load(GRIDS)
        self.ground, self.top, self.deck = g["ground"], g["top"], g["deck"]
        self.x0, self.y0, self.cell = float(g["x0"]), float(g["y0"]), float(g["cell"])

    def sample(self, grid: np.ndarray, x: np.ndarray, y: np.ndarray, order: int = 1) -> np.ndarray:
        return ndimage.map_coordinates(grid, [(y - self.y0) / self.cell, (x - self.x0) / self.cell], order=order, mode="nearest")

    def xy(self, rows: np.ndarray, cols: np.ndarray) -> np.ndarray:
        return np.column_stack([self.x0 + cols * self.cell, self.y0 + rows * self.cell])


def kit_ranges() -> tuple[tuple[float, float], list[tuple[float, float]]]:
    """The open range this model cuts (from the end of the tunnel kit's box into daylight to
    the start of its box at the far portal) and the boxes the kit builds, from sections.json."""
    rows = json.loads((ROOT / "assets" / "sf" / "sections.json").read_text())["sections"]
    open_rows = [r for r in rows if r["type"] in ("open_cut", "at_grade") and r["s0"] < S_RANGE[1]]
    cut = (min(r["s0"] for r in open_rows), max(r["s1"] for r in open_rows))
    boxes = [(0.0, STATION[0]), (STATION_HOLE_END, cut[0]), (cut[1], S_RANGE[1])]
    return cut, boxes


# ------------------------------------------------------------ the cut

def cut_edges(track: Track, grids: Grids, s_rows: np.ndarray) -> dict[str, np.ndarray]:
    """Wall foot and top on each side of the cut for every row (NaN where none is found)."""
    lat = np.arange(-25.0, 35.0, 0.25)
    pos, _, n = track.at(s_rows)
    x = pos[:, :1] + lat[None, :] * n[:, :1]
    y = pos[:, 1:2] + lat[None, :] * n[:, 1:2]
    G = grids.sample(grids.ground, x, y) - pos[:, 2:3]
    out = {k: np.full(len(s_rows), np.nan) for k in ("lR", "topR", "lL", "topL", "floor")}
    centre = np.searchsorted(lat, 0.0)
    for i, row in enumerate(G):
        floor = float(np.median(row[(lat > -1.5) & (lat < 1.5)]))
        if floor > 2.0:  # roofed: no cut at this row
            continue
        out["floor"][i] = floor
        for side, step, lk, tk in ((-1, -1, "lR", "topR"), (1, 1, "lL", "topL")):
            j = centre + step * 4  # start a metre out from the centre (clear of the rails)
            while 0 < j < len(lat) - 1 and row[j] < floor + 0.8:
                j += step
            if not 0 < j < len(lat) - 1:
                continue
            foot = j - step  # last floor sample
            k = j
            while 0 < k + 2 * step < len(lat) and (row[k + 2 * step] - row[k]) / 0.5 > 1.0:
                k += 2 * step
            out[lk][i] = lat[foot] + step * 0.125
            out[tk][i] = row[k]
    return out


def smooth_along(v: np.ndarray, median_rows: int = 5, sigma_rows: float = 1.5) -> np.ndarray:
    """Fill gaps (under bridges, at the roofed portal) from neighbours, then median and Gaussian."""
    ok = ~np.isnan(v)
    if not ok.any():
        return v
    idx = np.arange(len(v))
    filled = np.interp(idx, idx[ok], v[ok])
    return ndimage.gaussian_filter1d(ndimage.median_filter(filled, median_rows, mode="nearest"), sigma_rows, mode="nearest")


def plants_over(track: Track, grids: Grids, s_rows: np.ndarray, l: np.ndarray, top_u: np.ndarray) -> np.ndarray:
    """Height of low plants (ivy, hedge) just behind a wall's top, 0 where bare. The median of
    three samples 0.5 to 1.5 m behind the wall; anything over IVY_MAX_M is a tree standing
    behind the wall rather than ivy on it (the trees are modelled on their own)."""
    pos, _, n = track.at(s_rows)
    side = np.sign(l)
    heights = [grids.sample(grids.top, pos[:, 0] + (l + side * back) * n[:, 0], pos[:, 1] + (l + side * back) * n[:, 1])
               - pos[:, 2] - top_u for back in (0.5, 1.0, 1.5)]
    plant = np.median(heights, axis=0)
    plant = np.where(plant > IVY_MAX_M, 0.0, plant)
    return np.clip(ndimage.median_filter(plant, 5), 0, IVY_MAX_M)


def fence_on(track: Track, grids: Grids, s_rows: np.ndarray, l: np.ndarray, top_u: np.ndarray) -> np.ndarray:
    """Height of a chain-link fence on a wall's top, 0 where there is none: a thin line of
    returns FENCE_RANGE_M above the top within a quarter metre behind the wall, lower
    a metre further back (a hedge or a tree would not be)."""
    pos, _, n = track.at(s_rows)
    side = np.sign(l)
    near, far = ([grids.sample(grids.top, pos[:, 0] + (l + side * back) * n[:, 0], pos[:, 1] + (l + side * back) * n[:, 1])
                  - pos[:, 2] - top_u for back in (0.25, 1.25)])
    fence = (near > FENCE_RANGE_M[0]) & (near < FENCE_RANGE_M[1]) & (far < near - 0.4)
    fence = ndimage.binary_closing(ndimage.binary_opening(fence, iterations=2), iterations=3)  # runs, not single rows
    return np.where(fence, np.clip(ndimage.median_filter(near, 9), *FENCE_RANGE_M), 0.0)


def film_fences(s_rows: np.ndarray, right: np.ndarray, left: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The right and left fence heights with FILM_FENCES laid over them."""
    out = {"right": right.copy(), "left": left.copy()}
    for side, s0, s1, height in FILM_FENCES:
        out[side][(s_rows >= s0) & (s_rows <= s1)] = height
    return out["right"], out["left"]


# ------------------------------------------------------------ terrain rows

def terrain_rows(track: Track, grids: Grids, s_rows: np.ndarray, walls: dict, cut: tuple[float, float],
                 boxes: list[tuple[float, float]], l_other: np.ndarray) -> dict[str, np.ndarray]:
    """Cross-section vertices per row with a fixed column layout, so rows stitch into a grid:
    right terrain (outer to inner), right wall cap, right wall foot, floor, left wall foot, left
    cap, left terrain (inner to outer). Rows without a cut keep the layout with every vertex on
    the ground. kind per column: 0 terrain, 1 wall top, 2 wall foot, 3 floor."""
    pos, _, n = track.at(s_rows)
    rail = pos[:, 2]
    side = np.array(SIDE_OFFSETS)
    rows_l, rows_z, rows_kind = [], [], []
    in_cut = (s_rows >= cut[0]) & (s_rows <= cut[1])
    for i, s in enumerate(s_rows):
        lR, lL = walls["lR"][i], walls["lL"][i]
        right = np.maximum(lR - CAP_M - side, -REACH_M)[::-1]
        left = np.minimum(lL + CAP_M + side, REACH_M)
        floor = np.linspace(lR, lL, FLOOR_COLUMNS)
        l = np.concatenate([right, [lR, lR], floor, [lL, lL], left])
        kind = np.concatenate([np.zeros(len(right)), [1, 2], np.full(FLOOR_COLUMNS, 3), [2, 1], np.zeros(len(left))]).astype(np.int8)
        x, y = pos[i, 0] + l * n[i, 0], pos[i, 1] + l * n[i, 1]
        z = grids.sample(grids.ground, x, y)
        if in_cut[i]:
            top_r, top_l = rail[i] + walls["topR"][i], rail[i] + walls["topL"][i]
            nR = len(right)
            z[nR - 1] = max(z[nR - 1], top_r)  # coping and wall top on the right
            z[nR] = top_r
            z[nR + 1:nR + 2 + FLOOR_COLUMNS + 1] = rail[i] + FLOOR_U
            z[nR + 2 + FLOOR_COLUMNS + 1] = top_l
            z[nR + 2 + FLOOR_COLUMNS + 2] = max(z[nR + 2 + FLOOR_COLUMNS + 2], top_l)
        else:
            for a, b in boxes:  # keep the tunnel kit's boxes buried, and the other track's tunnel beside ours
                if a - 1 <= s <= b + 1:
                    over = ((l > BOX_HALF[0]) & (l < BOX_HALF[1])) | (np.abs(l - l_other[i]) < OTHER_HALF_M)
                    z[over] = np.maximum(z[over], rail[i] + BOX_CLEAR_U)
        rows_l.append(l)
        rows_z.append(z)
        rows_kind.append(kind)
    return {"l": np.array(rows_l), "z": np.array(rows_z), "kind": np.array(rows_kind)}


def station_hole(s_rows: np.ndarray, rows: dict, rail: np.ndarray) -> np.ndarray:
    """Faces to leave out (by their lower-left vertex): inside the station's cut, wherever the
    ground is below the deck, since the station model builds all of that."""
    hole = np.zeros(rows["z"].shape, bool)
    inside = (s_rows >= STATION[0]) & (s_rows <= STATION_HOLE_END)
    k = rows["kind"][0]
    lo = int(np.argmax(k == 1))
    hi = len(k) - 1 - int(np.argmax(k[::-1] == 1))
    # A face is left out by its first vertex, so the left wall top's own column is kept: its face runs
    # from the top at STATION_CUT[1], where the station's ground strip ends, outward (a 0.3 m slot)
    for i in np.nonzero(inside)[0]:
        low = rows["z"][i] < rail[i] + STATION_DECK_U
        hole[i, lo:hi] = low[lo:hi]
    return hole


# ------------------------------------------------------------ OpenStreetMap

def osm_ways(track: Track) -> tuple[dict, list]:
    osm = json.loads(OSM.read_text())
    nodes = {e["id"]: track.frame.en(e["lon"], e["lat"]) for e in osm["elements"] if e["type"] == "node" and "lon" in e}
    ways = [e for e in osm["elements"] if e["type"] == "way"]
    return nodes, ways


def other_track(track: Track, nodes: dict, ways: list, s_rows: np.ndarray) -> np.ndarray:
    """Offset of the other track (left of ours) per row, smoothed from its OSM way. OSM puts it
    5.3 m left through the open stretch (6.2 m where it leaves its own tunnel at s 790)."""
    way = next(w for w in ways if w["id"] == OTHER_TRACK_WAY)
    sl = track.sl(np.array([nodes[k] for k in way["nodes"] if k in nodes]))
    order = np.argsort(sl[:, 0])
    off = np.interp(s_rows, sl[order, 0], sl[order, 1])
    return ndimage.gaussian_filter1d(off, 10)


def buildings(track: Track, grids: Grids, nodes: dict, ways: list, streets: cKDTree) -> list[dict]:
    """OSM footprints near the track with their height from the lidar (90th percentile of the
    highest returns inside the footprint above its lowest ground)."""
    from matplotlib.path import Path as Poly  # noqa: PLC0415  (only this step needs it)
    out = []
    for w in ways:
        if "building" not in w.get("tags", {}) or w["nodes"][0] != w["nodes"][-1]:
            continue
        poly = np.array([nodes[k] for k in w["nodes"] if k in nodes])
        c = poly.mean(0)
        s, l = track.sl(c[None])[0]
        if not (S_RANGE[0] - 60 < s < S_RANGE[1] + 60 and abs(l) < REACH_M - 5):
            continue
        lo, hi = poly.min(0), poly.max(0)
        c0, r0 = ((lo - [grids.x0, grids.y0]) / grids.cell).astype(int)
        c1, r1 = ((hi - [grids.x0, grids.y0]) / grids.cell).astype(int) + 1
        if c0 < 0 or r0 < 0 or r1 >= grids.ground.shape[0] or c1 >= grids.ground.shape[1]:
            continue
        rr, cc = np.mgrid[r0:r1 + 1, c0:c1 + 1]
        inside = Poly(poly).contains_points(grids.xy(rr.ravel(), cc.ravel())).reshape(rr.shape)
        if inside.sum() < 8:
            continue
        top, ground = grids.top[r0:r1 + 1, c0:c1 + 1][inside], grids.ground[r0:r1 + 1, c0:c1 + 1][inside]
        base = float(np.percentile(ground, 5))
        height = float(np.percentile(top, 90)) - base
        if height < 2.0:
            continue
        xy = grids.xy(rr.ravel(), cc.ravel())[inside.ravel()]
        poly = poly[:-1]
        out.append({"osm_way": w["id"], "s": round(float(s), 1), "outline": np.round(poly, 2).tolist(),
                    "base": round(base, 2), "height": round(height, 2), "roof": roof(poly, xy, top - base, height), "front": front(poly, streets),
                    "tags": {k: w["tags"][k] for k in ("building", "name") if k in w["tags"]}})
    return out


def street_points(nodes: dict, ways: list) -> cKDTree:
    """Points every 2 m along the streets (OSM highway ways that carry cars to front doors)."""
    pts = []
    for w in ways:
        if w.get("tags", {}).get("highway") not in STREET_KINDS:
            continue
        xy = np.array([nodes[k] for k in w["nodes"] if k in nodes])
        for a, b in zip(xy[:-1], xy[1:]):
            n = max(1, int(np.hypot(*(b - a)) / 2))
            pts.extend(a + (b - a) * f for f in np.linspace(0, 1, n, endpoint=False))
    return cKDTree(np.array(pts))


def front(outline: np.ndarray, streets: cKDTree) -> int | None:
    """Index k of the outline edge (outline[k] to outline[k + 1]) that faces the nearest street:
    the front with the garage and the stairs to the door. None when no street is within FRONT_M."""
    best = None
    m = len(outline)
    for k in range(m):
        p, q = outline[k], outline[(k + 1) % m]
        d = q - p
        length = float(np.hypot(*d))
        if length < 3.0:
            continue
        mid = (p + q) / 2
        dist, i = streets.query(mid)
        to = streets.data[i] - mid
        # outward normal is to the right of p->q on a counter-clockwise outline
        area = np.sum(outline[:, 0] * np.roll(outline[:, 1], -1) - np.roll(outline[:, 0], -1) * outline[:, 1])
        out = np.array([d[1], -d[0]]) / length * (1 if area > 0 else -1)
        if dist < FRONT_M and out @ to / max(dist, 1e-6) > 0.5 and (best is None or dist < best[0]):
            best = (dist, k)
    return None if best is None else best[1]


def roof(outline: np.ndarray, xy: np.ndarray, rise: np.ndarray, height: float) -> dict:
    """A footprint's roof from the lidar's highest returns: a gable when the roof cells fall away
    in a straight line from a middle ridge to both long sides (by GABLE_MIN_DROP_M or more, and the
    gable fits much better than a flat roof), on a near-rectangular footprint; otherwise flat.
    Heights are above the footprint's base: eave where the slopes end, ridge along the middle."""
    _, _, vt = np.linalg.svd(outline - outline.mean(0))
    along = outline @ vt.T
    centre = (along.min(0) + along.max(0)) / 2 @ vt  # the bounding rectangle's middle
    ext = (along.max(0) - along.min(0)) / 2  # its half length along the long axis, half width across
    flat = {"shape": "flat"}
    on_roof = rise > 0.5 * height  # leaves out low cells (yards, overhanging trees' gaps)
    poly_area = 0.5 * abs(np.sum(outline[:, 0] * np.roll(outline[:, 1], -1) - np.roll(outline[:, 0], -1) * outline[:, 1]))
    if on_roof.sum() < 12 or poly_area < GABLE_RECT * 4 * ext[0] * ext[1]:
        return flat
    best = None
    for k in (0, 1):  # ridge along the long axis (k 0) or across it
        across = np.abs((xy[on_roof] - centre) @ vt[1 - k]) / ext[1 - k]
        A = np.column_stack([np.ones_like(across), across])
        coef, *_ = np.linalg.lstsq(A, rise[on_roof], rcond=None)
        resid = float(np.std(rise[on_roof] - A @ coef))
        if best is None or resid < best[0]:
            best = (resid, k, coef)
    resid, k, (ridge, slope) = best
    drop = -slope
    if drop < GABLE_MIN_DROP_M or resid > GABLE_FIT * float(np.std(rise[on_roof])):
        return flat
    return {"shape": "gable", "axis": np.round(vt[k], 4).tolist(), "centre": np.round(centre, 2).tolist(), "ridge": round(float(ridge), 2),
            "eave": round(float(ridge - drop), 2)}


def freeway(track: Track, grids: Grids, nodes: dict, ways: list) -> list[dict]:
    """The carriageways of I-280 beside the open stretch (OpenStreetMap highway=motorway): each
    way's centreline every FREEWAY_STEP_M metres with the road's height from the lidar's bare
    earth, its lane count, and which way traffic runs relative to the train (+1 the same way)."""
    out = []
    for w in ways:
        if w.get("tags", {}).get("highway") != "motorway":
            continue
        xy = np.array([nodes[k] for k in w["nodes"] if k in nodes])
        sl = track.sl(xy)
        if not ((sl[:, 0] > S_RANGE[0] - 60) & (sl[:, 0] < S_RANGE[1] + 60) & (np.abs(sl[:, 1]) < REACH_M)).any():
            continue
        run = np.r_[0, np.cumsum(np.hypot(*np.diff(xy, axis=0).T))]
        at = np.linspace(0, run[-1], max(2, int(run[-1] / FREEWAY_STEP_M) + 1))
        pts = np.column_stack([np.interp(at, run, xy[:, 0]), np.interp(at, run, xy[:, 1])])
        z = grids.sample(grids.ground, pts[:, 0], pts[:, 1])
        out.append({"osm_way": w["id"], "lanes": int(w["tags"].get("lanes", 4)), "ref": w["tags"].get("ref", ""),
                    "with_train": 1 if sl[-1, 0] > sl[0, 0] else -1,
                    "points": np.round(np.column_stack([pts, z]), 2).tolist()})
    return out


def footprint_mask(grids: Grids, blds: list[dict]) -> np.ndarray:
    from matplotlib.path import Path as Poly  # noqa: PLC0415
    mask = np.zeros(grids.ground.shape, bool)
    for b in blds:
        poly = np.array(b["outline"])
        lo, hi = poly.min(0) - 1, poly.max(0) + 1
        c0, r0 = ((lo - [grids.x0, grids.y0]) / grids.cell).astype(int)
        c1, r1 = ((hi - [grids.x0, grids.y0]) / grids.cell).astype(int) + 1
        rr, cc = np.mgrid[r0:r1 + 1, c0:c1 + 1]
        mask[r0:r1 + 1, c0:c1 + 1] |= Poly(poly).contains_points(grids.xy(rr.ravel(), cc.ravel()), radius=1.5).reshape(rr.shape)
    return mask


# ------------------------------------------------------------ bridges and trees

def decks(track: Track, grids: Grids) -> list[dict]:
    """Bridge decks from the lidar's bridge class, as a 1 m height field each: which cells are
    deck and the deck's top in each (the highest return, so railings lift it a little), so a
    curved ramp keeps its shape. Also where each deck crosses our stretch."""
    have = ~np.isnan(grids.deck)
    lab, count = ndimage.label(have, structure=np.ones((3, 3)))
    step = int(round(DECK_CELL_M / grids.cell))
    out = []
    for i, box in enumerate(ndimage.find_objects(lab), start=1):
        m = lab[box] == i
        if m.sum() * grids.cell ** 2 < 60:
            continue
        m = ndimage.binary_closing(np.pad(m, 2), iterations=2)[2:-2, 2:-2]
        top = np.where(m, np.nan_to_num(grids.deck[box], nan=np.nanmedian(grids.deck[box][m])), np.nan)
        h, w = (m.shape[0] + step - 1) // step, (m.shape[1] + step - 1) // step
        pad = lambda a, v: np.pad(a, ((0, h * step - a.shape[0]), (0, w * step - a.shape[1])), constant_values=v)  # noqa: E731
        coarse_m = pad(m, False).reshape(h, step, w, step).mean(axis=(1, 3)) >= 0.5
        with warnings.catch_warnings():  # cells with no deck return are empty, and expected
            warnings.simplefilter("ignore", RuntimeWarning)
            coarse_top = np.nanmedian(pad(top, np.nan).reshape(h, step, w, step).transpose(0, 2, 1, 3).reshape(h, w, -1), axis=2)
        coarse_m &= ~np.isnan(coarse_top)
        # Railings and lamp posts stand above the deck: a median over 3 m keeps the road surface.
        filled = np.where(coarse_m, coarse_top, np.nanmedian(coarse_top[coarse_m]))
        coarse_top = np.where(coarse_m, ndimage.median_filter(filled, 3), np.nan)
        rr, cc = np.nonzero(m)
        pts = grids.xy(rr + box[0].start, cc + box[1].start)
        sl = track.sl(pts[:: max(1, len(pts) // 200)])
        out.append({"x0": grids.x0 + box[1].start * grids.cell, "y0": grids.y0 + box[0].start * grids.cell, "cell": DECK_CELL_M,
                    "mask": coarse_m.astype(int).tolist(), "top": np.round(np.nan_to_num(coarse_top), 2).tolist(),
                    "s0": round(float(sl[:, 0].min()), 1), "s1": round(float(sl[:, 0].max()), 1),
                    "l_min": round(float(np.abs(sl[:, 1]).min()), 1), "area_m2": round(float(m.sum() * grids.cell ** 2))})
    return out


class Ortho:
    """The aerial photo from pipeline/fetch_ortho.py, sampled at points of the local frame."""

    def __init__(self) -> None:
        Image.MAX_IMAGE_PIXELS = None
        self.info = json.loads((OUT / "ortho" / "ortho.json").read_text())
        self.rgb = np.asarray(Image.open(OUT / "ortho" / "ortho.jpg").convert("RGB"), np.float32)

    def greenness(self, xy: np.ndarray) -> float:
        """Median excess green, (2G - R - B) / (R + G + B): above about 0.05 is leaves."""
        h, w, _ = self.rgb.shape
        e = self.info
        c = np.clip(((xy[:, 0] - e["x0"]) / (e["x1"] - e["x0"]) * w).astype(int), 0, w - 1)
        r = np.clip(((e["y1"] - xy[:, 1]) / (e["y1"] - e["y0"]) * h).astype(int), 0, h - 1)
        px = self.rgb[r, c]
        return float(np.median((2 * px[:, 1] - px[:, 0] - px[:, 2]) / (px.sum(axis=1) + 1)))


def trees(track: Track, grids: Grids, blds: list[dict], ortho: Ortho) -> list[dict]:
    """Tree crowns from the highest returns: canopy height model, split into crowns by watershed
    from the local maxima, each crown a cloud of (x, y, z) points for a convex hull."""
    chm = grids.top - grids.ground
    chm[~np.isnan(grids.deck)] = 0
    chm[footprint_mask(grids, blds)] = 0
    rr, cc = np.mgrid[0:chm.shape[0], 0:chm.shape[1]]
    sl_near = near_track_mask(track, grids, 30.0)
    canopy = (chm > TREE_MIN_H) | (sl_near & (chm > 1.0))
    canopy = ndimage.binary_opening(canopy, iterations=1)
    smooth = ndimage.gaussian_filter(np.where(canopy, chm, 0), 1.5)
    peaks = (smooth == ndimage.maximum_filter(smooth, size=9)) & canopy & (smooth > 1.0)
    markers, _ = ndimage.label(peaks)
    inv = (255 - np.clip(smooth * 8, 0, 255)).astype(np.uint8)
    seg = ndimage.watershed_ift(inv, markers.astype(np.int32))
    seg[~canopy] = 0
    near_far = ~near_track_mask(track, grids, 60.0)  # beyond 60 m only sizeable crowns are kept
    out = []
    rng = np.random.default_rng(7)
    for k, sl_ in enumerate(ndimage.find_objects(seg), start=1):
        if sl_ is None:
            continue
        m = seg[sl_] == k
        r, c = np.nonzero(m)
        r, c = r + sl_[0].start, c + sl_[1].start
        far = near_far[r[0], c[0]]
        if m.sum() * grids.cell ** 2 < (MIN_CROWN_FAR_M2 if far else MIN_CROWN_M2):
            continue
        green = ortho.greenness(grids.xy(r, c))
        if green < MIN_GREENNESS:
            continue  # not leaves from above: a car, a parked train, a sign, a shed
        top = grids.top[r, c]
        ground = float(np.percentile(grids.ground[r, c], 20))
        height = float(top.max() - ground)
        base = ground + max(0.3, (0.35 if height > 4 else 0.1) * height)
        xy = grids.xy(r, c)
        pick = rng.choice(len(xy), min(len(xy), 70), replace=False)
        crown = np.column_stack([xy[pick], top[pick]])
        edge = m ^ ndimage.binary_erosion(m)
        er, ec = np.nonzero(edge)
        ring = grids.xy(er + sl_[0].start, ec + sl_[1].start)
        ring = ring[rng.choice(len(ring), min(len(ring), 30), replace=False)]
        crown = np.vstack([crown, np.column_stack([ring, np.full(len(ring), base)])])
        centre = xy[int(top.argmax())]
        s, l = track.sl(centre[None])[0]
        out.append({"s": round(float(s), 1), "l": round(float(l), 1), "ground": round(ground, 2), "height": round(height, 1),
                    "trunk": np.round([*centre, ground, base], 2).tolist(), "points": np.round(crown, 2).tolist()})
    return out


def clear_trackway(tree_list: list[dict], track: Track, rows: dict, open_ranges: list[tuple[float, float]]) -> list[dict]:
    """The trees with nothing on the open trackway (CROWN_OVER_RAIL_M): a trunk there drops the tree,
    and crown points over it lower than the limit are cut off. rows: plan.npz's s, l_other,
    wall_lR, wall_lL and rail."""
    def bed(s_at: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        i = np.clip(np.searchsorted(rows["s"], s_at), 0, len(rows["s"]) - 1)
        other = rows["l_other"][i]
        lo = np.minimum(np.nan_to_num(rows["wall_lR"][i], nan=-BALLAST_CLEAR_M), np.minimum(0, other) - BALLAST_CLEAR_M)
        hi = np.maximum(np.nan_to_num(rows["wall_lL"][i], nan=BALLAST_CLEAR_M), np.maximum(0, other) + BALLAST_CLEAR_M)
        opened = np.zeros(len(s_at), bool)
        for a, b in open_ranges:
            opened |= (s_at >= a) & (s_at <= b)
        return lo, hi, rows["rail"][i], opened
    out = []
    for t in tree_list:
        lo, hi, _, opened = bed(np.array([t["s"]]))
        if opened[0] and lo[0] < t["l"] < hi[0]:
            continue
        pts = np.array(t["points"])
        sl = track.sl(pts[:, :2])
        lo, hi, rail, opened = bed(sl[:, 0])
        keep = ~(opened & (sl[:, 1] > lo) & (sl[:, 1] < hi) & (pts[:, 2] < rail + CROWN_OVER_RAIL_M))
        if keep.sum() >= 8:
            out.append({**t, "points": pts[keep].tolist()})
    return out


def near_track_mask(track: Track, grids: Grids, within: float) -> np.ndarray:
    pts = track.xyz[(track.s >= S_RANGE[0]) & (track.s <= S_RANGE[1]), :2][::3]
    mask = np.zeros(grids.ground.shape, bool)
    rr = ((pts[:, 1] - grids.y0) / grids.cell).astype(int)
    cc = ((pts[:, 0] - grids.x0) / grids.cell).astype(int)
    ok = (rr >= 0) & (rr < mask.shape[0]) & (cc >= 0) & (cc < mask.shape[1])
    mask[rr[ok], cc[ok]] = True
    return ndimage.distance_transform_edt(~mask) * grids.cell < within


# ------------------------------------------------------------ main

def open_track(track: Track) -> list[tuple[float, float]]:
    return [(g["s0"], g["s1"]) for g in track.data["segments"] if g["kind"] != "tunnel"]


def trees_only() -> None:
    """Apply clear_trackway to the trees already in plan.json, without measuring everything again."""
    track = Track()
    plan = json.loads((OUT / "plan.json").read_text())
    before = len(plan["trees"])
    plan["trees"] = clear_trackway(plan["trees"], track, dict(np.load(OUT / "plan.npz")), open_track(track))
    (OUT / "plan.json").write_text(json.dumps(plan))
    print(f"trees: {before} before, {len(plan['trees'])} kept clear of the trackway")


def fences_only() -> None:
    """Lay FILM_FENCES over the fences already in plan.npz, without measuring everything again."""
    rows = dict(np.load(OUT / "plan.npz"))
    right, left = film_fences(rows["s"], rows["fence_right"], rows["fence_left"])
    rows["fence_right"], rows["fence_left"] = np.where(rows["in_cut"], right, 0), np.where(rows["in_cut"], left, 0)
    np.savez_compressed(OUT / "plan.npz", **rows)
    on = rows["in_cut"] & (rows["s"] >= min(f[1] for f in FILM_FENCES))
    print(f"fences: right {rows['fence_right'][on].min():.1f} to {rows['fence_right'][on].max():.1f} m, "
          f"left {rows['fence_left'][on].min():.1f} to {rows['fence_left'][on].max():.1f} m from s {rows['s'][on][0]:.0f} to {rows['s'][on][-1]:.0f}")


def main() -> None:
    track, grids = Track(), Grids()
    cut, boxes = kit_ranges()
    s_rows = np.arange(S_RANGE[0], S_RANGE[1] + 1e-6, ROW_M)
    # Close the cut with a vertical face where the tunnel kit's boxes end and begin.
    s_rows = np.unique(np.concatenate([s_rows, [cut[0] - 0.05, cut[0], cut[1], cut[1] + 0.05]]))
    pos, _, _ = track.at(s_rows)
    nodes, ways = osm_ways(track)
    l_other = other_track(track, nodes, ways, s_rows)
    raw = cut_edges(track, grids, s_rows)
    walls = {}
    in_cut = (s_rows >= cut[0]) & (s_rows <= cut[1])
    for k in ("lR", "topR", "lL", "topL"):
        v = np.where(in_cut, raw[k], np.nan)
        walls[k] = np.where(in_cut, smooth_along(v), np.nan)
    # A wall never stands on ballast: the ballast toe is 2.6 m from each track's centre (build_track.py).
    walls["lR"] = np.minimum(walls["lR"], -BALLAST_CLEAR_M)
    walls["lL"] = np.maximum(walls["lL"], l_other + BALLAST_CLEAR_M)
    kerb = (s_rows >= KERB_RIGHT[0]) & (s_rows <= KERB_RIGHT[1]) & in_cut
    walls["lR"] = np.where(kerb, KERB_RIGHT[2], walls["lR"])
    walls["topR"] = np.where(kerb, KERB_RIGHT[3], walls["topR"])
    # Outside the cut the wall columns still need positions (they lie on the ground there).
    station = (s_rows >= STATION[0]) & (s_rows <= STATION[1])
    walls["lR"] = np.where(in_cut, walls["lR"], np.where(station, STATION_CUT[0], BOX_HALF[0]))
    walls["lL"] = np.where(in_cut, walls["lL"], np.where(station, STATION_CUT[1], BOX_HALF[1]))
    rows = terrain_rows(track, grids, s_rows, walls, cut, boxes, l_other)
    hole = station_hole(s_rows, rows, pos[:, 2])
    ivyR = plants_over(track, grids, s_rows, np.nan_to_num(walls["lR"], nan=-3.6), np.nan_to_num(walls["topR"]))
    ivyL = plants_over(track, grids, s_rows, np.nan_to_num(walls["lL"], nan=4.2), np.nan_to_num(walls["topL"]))
    fenceR = fence_on(track, grids, s_rows, np.nan_to_num(walls["lR"], nan=-3.6), np.nan_to_num(walls["topR"]))
    fenceR = np.where(kerb, KERB_RIGHT[4], fenceR)
    fenceL = fence_on(track, grids, s_rows, np.nan_to_num(walls["lL"], nan=4.2), np.nan_to_num(walls["topL"]))
    fenceR, fenceL = film_fences(s_rows, fenceR, fenceL)
    np.savez_compressed(OUT / "plan.npz", s=s_rows, fence_right=np.where(in_cut, fenceR, 0), fence_left=np.where(in_cut, fenceL, 0), l=rows["l"], z=rows["z"], kind=rows["kind"], hole=hole,
                        rail=pos[:, 2], in_cut=in_cut, l_other=l_other, ivy_right=np.where(in_cut, ivyR, 0),
                        ivy_left=np.where(in_cut, ivyL, 0), **{f"wall_{k}": v for k, v in walls.items()})
    blds = buildings(track, grids, nodes, ways, street_points(nodes, ways))
    plan = {
        "about": "Measured by pipeline/plan_above_ground.py from USGS 3DEP lidar (CA_SanFrancisco_B23) and OpenStreetMap.",
        "cut": cut, "boxes": boxes, "station": STATION, "floor_u": FLOOR_U,
        "decks": decks(track, grids), "buildings": blds,
        "trees": clear_trackway(trees(track, grids, blds, Ortho()), track, dict(np.load(OUT / "plan.npz")), open_track(track)),
        "freeway": freeway(track, grids, nodes, ways),
    }
    (OUT / "plan.json").write_text(json.dumps(plan))
    report(s_rows, walls, in_cut, plan, l_other)


def report(s_rows: np.ndarray, walls: dict, in_cut: np.ndarray, plan: dict, l_other: np.ndarray) -> None:
    print(f"open cut s {plan['cut'][0]:.1f} to {plan['cut'][1]:.1f}; {len(plan['decks'])} decks, "
          f"{len(plan['buildings'])} buildings, {len(plan['trees'])} trees")
    for s in range(800, 1461, 60):
        i = int(np.argmin(np.abs(s_rows - s)))
        print(f"  s {s}: right wall l {walls['lR'][i]:+.1f} top {walls['topR'][i]:+.1f}, left wall l {walls['lL'][i]:+.1f} "
              f"top {walls['topL'][i]:+.1f}, other track l {l_other[i]:+.2f}")
    for d in plan["decks"]:
        print(f"  deck s {d['s0']}..{d['s1']}, {d['area_m2']} m2, nearest {d['l_min']} m from the track")
    # Checks: the cut is wide enough for both tracks and their ballast, and walls stand outside it.
    ok = in_cut
    assert np.all(walls["lR"][ok] <= -BALLAST_CLEAR_M + 1e-6), "a right wall stands on our ballast"
    assert np.all(walls["lL"][ok] >= l_other[ok] + BALLAST_CLEAR_M - 1e-6), "a left wall stands on the other track's ballast"
    assert np.all(walls["topR"][ok] > -1) and np.all(walls["topL"][ok] > -1), "a wall top is below the floor"


if __name__ == "__main__":
    import sys
    if "--trees-only" in sys.argv:
        trees_only()
        plan = json.loads((OUT / "plan.json").read_text())
        rows = dict(np.load(OUT / "plan.npz"))
        bad = [t for t in plan["trees"] if 789.44 <= t["s"] <= 1467.97
               and -BALLAST_CLEAR_M < t["l"] < float(np.interp(t["s"], rows["s"], rows["l_other"])) + BALLAST_CLEAR_M]
        assert not bad, f"{len(bad)} trunks still on the open trackway"
    elif "--fences-only" in sys.argv:
        fences_only()
    else:
        main()
