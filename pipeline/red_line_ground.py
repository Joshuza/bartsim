# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "pillow", "certifi"]
# ///
"""The ground along the Red Line's new track (south of Balboa Park and north of West Oakland):
the lidar ground draped with the aerial photo, and the buildings beside the track as blocks.
Also the open air from the Oakland portal to West Oakland (part west_oakland), which the
Yellow and Red routes share: its far ground reaches back over the Port of Oakland, whose
container cranes stand on the horizon (OSM man_made=crane nodes).

Two layers, as San Francisco has (build_above_ground.py near, build_far_terrain.py far):
  near  tiles of TILE_M of track, ground on a CELL_M grid out to NEAR_M either side, photo at
        NEAR_PX_M a pixel, OSM buildings as blocks. Streamed: each tile is shown near its stretch.
  far   one coarse ground out to FAR_M from the track, photo at FAR_PX_M, always shown, so the
        hills of the Peninsula and the East Bay stand on the horizon. Within NEAR_M of the track it
        sinks SINK_M (easing back by SINK_TO_M), so the near tiles lie on top of it.
The far layer leaves out San Francisco's own far ground (data/above_ground/far, a 12 km square);
there the near tiles lie on it, which build_far_terrain.py --red-line sinks along this track.

Shaped to the track: next to open track (at grade or in a cut) the ground is held under the
ballast, under aerial track it is held clear of the girders, and over a tunnel it is held over
the tunnel's roof; beyond the two tracks it slopes back to the lidar ground at 1 in 2, beside an aerial
along a hillside at 1 in 1 from nearer the deck (HILL_SLOPE).

Sources:
  USGS 3D Elevation Program, 3DEPElevation image service (bare earth, NAVD88 metres), public domain
  USGS National Map NAIP Plus orthoimagery (as pipeline/fetch_ortho.py), public domain
  OpenStreetMap building footprints through the Overpass API, ODbL; heights from height or
  building:levels tags, else ASSUMED (as fetch_far_terrain.py)

Run:  uv run pipeline/red_line_ground.py [--part south|north|west_oakland|millbrae|skirt]   (one part: the
      others stay as they are in tiles.json)
Reads assets/sf/centerline_red.json and centerline_red_other.json (pipeline/red_line_open.py), and
      centerline_red_millbrae.json (the Millbrae leg, part millbrae); data/open_air/*/freeway.json and
      rail.json, the roads and railroad tracks the ground is kept under.
Writes data/red_line/ground/near_s<a>.npz and .jpg per tile, far.npz and far_<part>.jpg, which
blender/build_red_ground.py turns into models. Downloads are cached in data/red_line/ground/cache.
"""
from __future__ import annotations

import io
import functools
import json
import subprocess
import math
import sys
import time
import urllib.parse
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

import build_centerline as bc
import fetch_ortho
from above_ground_textures import SRC as DETAIL_SRC, as_albedo, with_detail

sys.path.insert(0, str(bc.ROOT / "blender"))
from fresh import loaded_hash, stamp  # noqa: E402  (each output's stamp, read by the builds)
from ground_under import GAP_M, lowered, near_ground  # noqa: E402
loaded_hash(Path(__file__))  # the code that runs is the code the stamps name

RED = bc.ROOT / "assets" / "sf" / "centerline_red.json"
OTHER = bc.ROOT / "assets" / "sf" / "centerline_red_other.json"
MILLBRAE = bc.ROOT / "assets" / "sf" / "centerline_red_millbrae.json"  # the leg from Millbrae to SFO
OUT = bc.DATA / "red_line" / "ground"
CACHE = OUT / "cache"
SF_FAR = bc.DATA / "above_ground" / "far" / "far.json"  # San Francisco's far ground (its extent)
DEM_SERVICE = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer"
OLD_START, OLD_END = 0.0, 20068.0  # the West Oakland route's stretch, which has its own ground
TILE_M, NEAR_M, CELL_M, NEAR_PX_M = 500.0, 300.0, 10.0, 0.6  # the photo at 0.6 m, as San Francisco's
FAR_M, FAR_CELL_M, FAR_PX_M = 3000.0, 50.0, 12.0
SINK_M, SINK_TO_M = 3.0, 500.0
WO_FROM = 17457.0     # 300 m before the Oakland portal, where west_oakland.glb begins (models.d/west_oakland.json)
PORT_FROM = 13000.0   # the west_oakland far ground takes every cell nearest the track from here: the Transbay
                      # Tube's east end, so the bay and the Port of Oakland are drawn on the horizon
INTO_TUNNEL_M = 600.0  # near ground this far past a tunnel's mouth: the houses and trees of open_air_plan.py
                      # reach that far, and from a raised camera they stood on the bare far ground
CRANE_SIDE_M = 60.0   # sample the ground this far either side of a crane: the lower side is the water
BAND_M = 5.0          # the track bed reaches this far past either track's centre
UNDER_BALLAST = 0.8   # open track: ground this far under top of rail (the ballast toe, build_track.py)
UNDER_GIRDER = 3.6    # aerial track: under the pier caps (build_red_aerial.py: soffit 2.1 m, cap 1.2 m, a gap)
OVER_TUNNEL = 6.5     # tunnel: over the kit's roof (6.06 m from the track at most, build_red_tunnels.py log)
FAR_OVER_TUNNEL = 6.1  # the far ground over a tunnel: still over the kit's roof, 0.4 m under the near tiles' hold
# A far cell's corners can stand up to a diagonal (71 m) from a point over the tunnel, so where no near tile
# covers it the far hold stays flat this far past the bed before it slopes (at s 17400 the slope
# let the 50 m triangles dip through the Oakland box's roof between corners).
FAR_TUNNEL_SHELF_M = 1.5 * FAR_CELL_M
UNDERPASSES = bc.DATA / "red_line" / "ground" / "underpasses.json"  # written by open_air_freeway.underpasses, read by Line
# A coarse skirt of ground under everything, out to SKIRT_M round the whole line, so the ground never ends
# in view: from a raised camera the far ground's 50 m cells stopped in a stepped edge with the sky's grey
# beyond (on the Millbrae leg). It lies SKIRT_SINK_M under the 3DEP surface, and near the
# track under the rail by SKIRT_UNDER_RAIL_M, so it never shows through the near and far ground or a cut.
SKIRT_M, SKIRT_CELL_M, SKIRT_PX_M, SKIRT_SINK_M = 8000.0, 250.0, 20.0, 6.0
SKIRT_UNDER_RAIL_M, SKIRT_NEAR_M = 20.0, 600.0
ROAD_OVER_M, ROAD_STEP_M = 0.3, 3.0  # ground_under.GAP_M on top. The road plans hold the 0.2 m that the asphalt is drawn over its height, so the ground ends 0.2 m under the drawn road
FREIGHT_UNDER_M, FREIGHT_HALF_M = 0.2, 1.75  # the top of the railroad tracks' ballast is 1.75 m to a side (blender/build_open_air_rail.py BALLAST)
OWN_MOUTH_M, OWN_MOUTH_MOST_M = 1.5, 100.0  # see own_mouths(): nearer, the two tracks share a mouth; further, it is another tunnel's
OWN_WALL = 0.72  # the wall between the two there stands this share of the way to the other track: 7.6 of 10.6 m at s 21400 to 21438
# (3DEP lidar), past the middle track, which is 5.1 m from ours
SAME_LINE_M = 10.0  # see buildings()
UNDERPASS_MAX_M = 130.0  # longer "tunnels" are bores or boxes under the ground (the Colma box, s -3779 to -3631, is 148 m and has a portal headwall)
HILL_SLOPE, HILL_FROM_M = 1.0, 1.0  # a hillside beside an aerial: this steep, from this far inside the bed's edge (4 m from the
# track's centre). The deck is 1.7 m to a side there; steeper or nearer, a 10 m cell's quad would cut through it. ASSUMED.
SLOPE = 0.5           # 1 in 2 back to the lidar ground (ASSUMED, a usual cut or fill slope)
BANK_SLOPE = 1 / 1.5  # an earth bank's side, 1 in 1.5 (ASSUMED, the steepest usual for a railway fill)
BUILDING_CLEAR_M = 4.0  # no building within this of the track bed where the track is in the open
STOREY_M, DEFAULT_H = 3.0, 7.0  # ASSUMED as fetch_far_terrain.py
SF_BLOCKS_M = 1200.0  # build_far_terrain.py BUILDINGS_TO


def retry(fn, *args, tries: int = 10):  # noqa: ANN001, ANN201
    """fn(*args), tried again after a pause: the USGS services answer 502 now and then (at
    times for minutes, so up to 10 tries over about 15 minutes)."""
    for k in range(tries - 1):
        try:
            return fn(*args)
        except OSError as e:  # urllib's HTTPError and URLError are OSErrors
            bc.log(f"  retrying after: {e}")
            time.sleep(min(5 * 2 ** k, 120))
    return fn(*args)


def get(url: str) -> bytes:
    return retry(fetch_ortho.get, url)


class Line:
    """The player's track with the other track's offset, for measuring any point against both."""

    def __init__(self) -> None:
        red = json.loads(RED.read_text())
        pts = np.array(red["points"])
        s, xy = pts[:, 0], pts[:, 1:3]
        t = np.gradient(xy, axis=0)
        t /= np.linalg.norm(t, axis=1)[:, None]
        other = np.array(json.loads(OTHER.read_text())["points"])
        i = np.clip(np.searchsorted(s, other[:, 4]), 0, len(s) - 1)
        rel = other[:, 1:3] - xy[i]
        off = np.interp(s, other[::-1, 4], (t[i, 0] * rel[:, 1] - t[i, 1] * rel[:, 0])[::-1])
        # The Millbrae leg goes in front, up to where it joins SFO's stub: its s runs on from
        # -18580 to SFO's -15648, before centerline_red.json's first point, so every s range still works.
        # From shared_from_s on it is red's own stub, folded, and red's points already lie there.
        leg = json.loads(MILLBRAE.read_text())
        cut = leg["continues"]["shared_from_s"]
        lp = np.array(leg["points"])
        lp = lp[lp[:, 0] < cut]
        lt = np.gradient(lp[:, 1:3], axis=0)
        lt /= np.linalg.norm(lt, axis=1)[:, None]
        self.leg = (float(lp[0, 0]), float(cut))
        self.red_s0 = float(s[0])
        self.s, self.xy, self.u = np.r_[lp[:, 0], s], np.vstack([lp[:, 1:3], xy]), np.r_[lp[:, 3], pts[:, 3]]
        self.t = np.vstack([lt, t])
        self.off = np.r_[np.zeros(len(lp)), off]  # the leg is drawn as one track (track_red_millbrae)
        self.tree = cKDTree(self.xy)
        seg = [{**g, "s1": min(g["s1"], cut)} for g in leg["segments"] if g["s0"] < cut] + red["segments"]
        # Underpasses: short "tunnel" segments a road deck crosses, open to the sky beside it (the
        # I-80 underpass at s 39125 to 39213; ground held over it as over a bore stood 6 m up and left the sky
        # showing). pipeline/open_air_freeway.py finds them from its decks; the ground treats them as a cut.
        self.raw_segments = seg
        under = json.loads(UNDERPASSES.read_text()) if UNDERPASSES.exists() else []
        seg = [{**g, "kind": "cut"} if g["kind"] == "tunnel" and [g["s0"], g["s1"]] in under else g for g in seg]
        self.data = {**red, "segments": seg}
        self.other_u = np.interp(self.s, other[::-1, 4], other[::-1, 3], left=np.nan)
        self.other_u = np.where(np.isnan(self.other_u) | (self.s < self.red_s0), self.u, self.other_u)
        self.own = own_mouths(seg, json.loads(OTHER.read_text()))
        self.seg_s0 = np.array([g["s0"] for g in seg])
        self.seg_kind = np.array([g["kind"] for g in seg])
        self.frame = bc.Frame(red["origin"]["lat"], red["origin"]["lon"])

    def measure(self, xy: np.ndarray) -> tuple[np.ndarray, ...]:
        """For points (n, 2): nearest s, metres left, distance outside the track bed, kind, rail height."""
        _, i = self.tree.query(xy)
        rel = xy - self.xy[i]
        left = self.t[i, 0] * rel[:, 1] - self.t[i, 1] * rel[:, 0]
        lo, hi = np.minimum(0, self.off[i]) - BAND_M, np.maximum(0, self.off[i]) + BAND_M
        outside = np.maximum(np.maximum(lo - left, left - hi), 0)
        kind = self.seg_kind[np.clip(np.searchsorted(self.seg_s0, self.s[i], side="right") - 1, 0, len(self.seg_kind) - 1)]
        return self.s[i], left, outside, kind, self.u[i]

    def beside(self, xy: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """For points (n, 2): the kind and the rail height of whichever of the two tracks is nearer. measure() gives ours
        for both. West of Oakland's subway the other track dives first and goes under 38 m before ours."""
        s, left, _, kind, rail = self.measure(xy)
        i = np.clip(np.searchsorted(self.s, s), 0, len(self.s) - 1)
        off = np.where(self.off[i] == 0, 1e-9, self.off[i])
        theirs = left / off > 0.5
        for s0, s1, k in self.own:
            here = (s >= s0) & (s < s1)
            theirs = np.where(here, left / off > OWN_WALL, theirs)
            kind = np.where(theirs & here, k, kind)
        return kind, np.where(theirs, self.other_u[i], rail)

    def shape(self, xy: np.ndarray, z: np.ndarray) -> np.ndarray:
        """The lidar ground held under open and aerial track and over tunnels (see the header), and banked up
        to open track that lies higher: without that the ballast hung in the air, up to 7 m up."""
        _, _, outside, ours, rail = self.measure(xy)
        kind, near = self.beside(xy)
        low = np.minimum(rail, near)  # the lower of the two tracks, or its ballast would lie in the ground
        rail = np.where(kind == ours, rail, near)
        rise = SLOPE * outside
        shelf = SLOPE * np.maximum(outside - CELL_M, 0)  # flat for a cell past the bed, so no quad leans over the rails
        bank = BANK_SLOPE * np.maximum(outside - CELL_M / 2, 0)  # flat for half a cell, so no quad sags under the ballast
        z = np.where(np.isin(kind, ["at_grade", "cut"]), np.clip(z, low - UNDER_BALLAST - bank, low - UNDER_BALLAST + shelf), z)
        hill = HILL_SLOPE * np.maximum(outside + HILL_FROM_M, 0)
        z = np.where(kind == "bridge", np.minimum(z, rail - UNDER_GIRDER + hill), z)
        return np.where(kind == "tunnel", np.maximum(z, rail + OVER_TUNNEL - rise), z)


def own_mouths(segments: list[dict], other: dict) -> list[tuple[float, float, str]]:
    """(from, to, kind), in our track's s: where the other track is still in the open and ours in its tunnel, or the
    other way round, because it has a mouth of its own more than OWN_MOUTH_M from ours."""
    points = np.array(other["points"])
    theirs = [float(np.interp(b["s0"], points[:, 0], points[:, 4])) for a, b in zip(other["segments"], other["segments"][1:])
              if (a["kind"] == "tunnel") != (b["kind"] == "tunnel")]
    out = []
    for a, b in zip(segments, segments[1:]):
        if (a["kind"] == "tunnel") == (b["kind"] == "tunnel") or b["s0"] < points[:, 4].min():
            continue
        at = min(theirs, key=lambda s, ours=b["s0"]: abs(s - ours))
        if OWN_MOUTH_M < abs(at - b["s0"]) < OWN_MOUTH_MOST_M:
            out.append((at, b["s0"], b["kind"]) if at < b["s0"] else (b["s0"], at, a["kind"]))
    return out


def lonlat_box(line: Line, x0: float, y0: float, x1: float, y1: float) -> tuple[float, float, float, float]:
    (lon0, lat0), (lon1, lat1) = line.frame.lonlat(np.array([[x0, y0], [x1, y1]]))
    return lon0, lat0, lon1, lat1


def dem(line: Line, box: tuple[float, ...], cell: float, name: str) -> tuple[np.ndarray, tuple[float, ...]]:
    """3DEP heights over box (x0, y0, x1, y1) at about cell metres, north row first. Cached."""
    path = CACHE / f"dem_{name}.npy"
    if not path.exists():
        lon0, lat0, lon1, lat1 = lonlat_box(line, *box)
        w = max(2, int(round((box[2] - box[0]) / cell)))
        h = max(2, int(round(w * (lat1 - lat0) / (lon1 - lon0))))
        q = urllib.parse.urlencode({"bbox": f"{lon0},{lat0},{lon1},{lat1}", "bboxSR": 4326, "imageSR": 4326, "size": f"{w},{h}",
                                    "format": "tiff", "pixelType": "F32", "interpolation": "RSP_BilinearInterpolation", "f": "json"})
        meta = json.loads(get(f"{DEM_SERVICE}/exportImage?{q}"))
        z = np.asarray(Image.open(io.BytesIO(get(meta["href"]))), np.float32)
        np.save(path, np.where(np.isfinite(z) & (z > -100), z, 0.0))  # the bay has no land: sea level
    return np.load(path), box


def sample(grid: np.ndarray, box: tuple[float, ...], xy: np.ndarray) -> np.ndarray:
    """Bilinear height at points from a north-row-first grid over box."""
    rows, cols = grid.shape
    fx = np.clip((xy[:, 0] - box[0]) / (box[2] - box[0]) * (cols - 1), 0, cols - 1.001)
    fy = np.clip((box[3] - xy[:, 1]) / (box[3] - box[1]) * (rows - 1), 0, rows - 1.001)
    j, i = fx.astype(int), fy.astype(int)
    tx, ty = fx - j, fy - i
    return ((grid[i, j] * (1 - tx) + grid[i, j + 1] * tx) * (1 - ty) + (grid[i + 1, j] * (1 - tx) + grid[i + 1, j + 1] * tx) * ty)


def photo(line: Line, box: tuple[float, ...], px_m: float, path, detail: bool = False) -> None:
    """The aerial photo over box, as ground colour, saved as path (skipped when it is there). With
    detail, San Francisco's close-up grass and paving shading and warm shift go on top
    (above_ground_textures.with_detail), so the ground near the cab is not a blue-grey blur."""
    if path.exists():
        return
    lon0, lat0, lon1, lat1 = lonlat_box(line, *box)
    w = min(4000, int(round((box[2] - box[0]) / px_m)))
    h = int(round(w * (lat1 - lat0) / (lon1 - lon0)))
    assert h <= 4000, f"{path.name}: {h} pixels high, more than the service gives"
    img = as_albedo(retry(fetch_ortho.export, lon0, lat0, lon1, lat1, w, h))
    if detail:
        grass, paving = (Image.open(DETAIL_SRC / n).convert("RGB") for n in ("detail_grass.png", "detail_paving.png"))
        img = with_detail(img, (box[2] - box[0]) / w, grass, paving)
    img.save(path, quality=82)


@functools.cache
def sf_extent() -> dict:
    """Read once: far.json is 9 MB, and sf_far_block asks for every building (it was most of a north run)."""
    return json.loads(SF_FAR.read_text())["extent"]


def in_sf_square(xy: np.ndarray) -> np.ndarray:
    e = sf_extent()
    return (xy[:, 0] > e["x0"]) & (xy[:, 0] < e["x1"]) & (xy[:, 1] > e["y0"]) & (xy[:, 1] < e["y1"])


def sf_far_block(line: Line, xy: np.ndarray) -> bool:
    """San Francisco's far ground already draws footprints this near its open stretch as blocks
    (build_far_terrain.py BUILDINGS_TO 1200 m from the track at s 0 to 1560)."""
    near = line.xy[(line.s >= -60) & (line.s <= 1620)]
    return bool(in_sf_square(xy[None])[0] and np.hypot(*(near - xy).T).min() < SF_BLOCKS_M)


def grid_cells(box: tuple[float, ...], cell: float) -> tuple[np.ndarray, np.ndarray]:
    """Lattice cell indices (i, j) inside box on the global grid, and their centres."""
    i0, i1 = math.floor(box[0] / cell), math.ceil(box[2] / cell)
    j0, j1 = math.floor(box[1] / cell), math.ceil(box[3] / cell)
    ii, jj = np.meshgrid(np.arange(i0, i1), np.arange(j0, j1), indexing="ij")
    ij = np.column_stack([ii.ravel(), jj.ravel()])
    return ij, (ij + 0.5) * cell


def mesh(ij: np.ndarray, cell: float, height) -> tuple[np.ndarray, np.ndarray]:
    """Quads for the given cells sharing lattice corners: (vertices x, y, z) and faces."""
    corners = np.concatenate([ij, ij + [1, 0], ij + [1, 1], ij + [0, 1]])
    uniq, inv = np.unique(corners, axis=0, return_inverse=True)
    xy = uniq * cell
    faces = inv.reshape(4, -1).T
    return np.column_stack([xy, height(xy)]), faces


def buildings(line: Line, lo: float, hi: float, name: str) -> list[dict]:
    """OSM building footprints within NEAR_M of the track from s lo to hi (local frame), in one
    Overpass request along the track (the around filter takes a line), cached as JSON."""
    m = (line.s >= lo) & (line.s <= hi)
    lonlat = line.frame.lonlat(line.xy[m][::50])  # a point every 100 m: the line between bends stays within a metre or two
    # The request reaches 50 m past the tiles, so a line that moved a few metres still has its buildings in the
    # cached answer. Asked for anew, they came back with other shapes than the models beside them were built on,
    # and a busy server stopped the whole ground build.
    asked = CACHE / f"buildings_{name}.line.json"
    before = np.array(json.loads(asked.read_text())) if asked.exists() else np.zeros((0, 2))
    if before.shape == lonlat.shape and np.abs(line.frame.en(before[:, ::-1]) - line.frame.en(lonlat[:, ::-1])).max() < SAME_LINE_M:
        lonlat = before
    path_ll = ",".join(f"{la:.6f},{lo_:.6f}" for lo_, la in lonlat)
    query = f'[out:json][timeout:600];way["building"](around:{NEAR_M + 50:.0f},{path_ll});out geom;'
    path = bc.fetch(bc.OVERPASS_URL, CACHE / f"buildings_{name}.json", post=urllib.parse.urlencode({"data": query}).encode(), timeout=900)
    asked.write_text(json.dumps(np.asarray(lonlat).tolist()))
    out = []
    for way in json.loads(path.read_text())["elements"]:
        geom = way.get("geometry", [])
        if len(geom) < 4:
            continue
        xy = line.frame.en([(g["lat"], g["lon"]) for g in geom[:-1]])
        tags = way.get("tags", {})
        try:
            height = float(str(tags["height"]).split()[0]) if "height" in tags else float(tags["building:levels"]) * STOREY_M
        except (KeyError, ValueError):
            height = DEFAULT_H
        out.append({"osm_way": way["id"], "outline": xy, "height": height})
    return out


def part_ranges(line: Line) -> dict[str, tuple[float, float]]:
    return {"south": (line.red_s0, OLD_START), "north": (OLD_END, float(line.s[-1])), "west_oakland": (WO_FROM, OLD_END),
            "millbrae": line.leg}


def built_corners(part: str) -> dict[tuple[int, int], float]:
    """The corner heights of the near tiles other parts have built. Each tile samples its own DEM, so
    a corner two parts share came out up to 0.27 m apart and the gap showed as a straight seam where
    the Millbrae leg's cells meet the SFO stub's (s -16250). A part built later takes them."""
    index = OUT / "tiles.json"
    tiles = json.loads(index.read_text())["tiles"] if index.exists() else []
    out = {}
    for t in tiles:
        path = OUT / f"{t['name']}.npz"
        if t["name"].startswith("near") and t.get("part") != part and path.exists():
            v = np.load(path)["verts"].astype(float)
            out.update(zip(map(tuple, np.round(v[:, :2] / CELL_M).astype(int).tolist()), v[:, 2].tolist()))
    return out


def near_tiles(line: Line, part: str, lo: float, hi: float) -> list[dict]:
    edges = np.arange(math.floor(lo / TILE_M) * TILE_M, hi + TILE_M, TILE_M)
    open_ = [(g["s0"], g["s1"]) for g in line.data["segments"] if g["kind"] != "tunnel"]
    blds = [b for b in buildings(line, lo, hi, part) if not sf_far_block(line, b["outline"].mean(0))]
    b_s, b_l, _, _, _ = line.measure(np.array([b["outline"].mean(0) for b in blds]).reshape(-1, 2))
    bc.log(f"  {len(blds)} OSM buildings near the track")
    heights = built_corners(part)  # one height per lattice corner, so tiles meet exactly, other parts' too
    tiles = []
    for a, b in zip(edges, edges[1:]):
        a, b = max(a, lo), min(b, hi)
        if b - a < 1 or not any(x < b + INTO_TUNNEL_M and y > a - INTO_TUNNEL_M for x, y in open_):  # deep in a tunnel
            continue
        m = (line.s >= a) & (line.s <= b)
        box = (*(line.xy[m].min(0) - NEAR_M - CELL_M), *(line.xy[m].max(0) + NEAR_M + CELL_M))
        ij, centre = grid_cells(box, CELL_M)
        s_c, l_c, _, _, _ = line.measure(centre)
        own = (s_c >= a) & (s_c < b) & (np.abs(l_c) <= NEAR_M) & ~at_portal(line, ij, centre)
        if not own.any():
            continue
        name = f"near_s{round(a)}"
        grid, gbox = dem(line, box, CELL_M / 2, name)

        def height(xy: np.ndarray) -> np.ndarray:
            keys = [tuple(k) for k in np.round(xy / CELL_M).astype(int)]
            todo = [n for n, k in enumerate(keys) if k not in heights]
            if todo:
                z = line.shape(xy[todo], sample(grid, gbox, xy[todo]))
                heights.update({keys[n]: float(v) for n, v in zip(todo, z)})
            return np.array([heights[k] for k in keys])

        verts, faces = mesh(ij[own], CELL_M, height)
        cuts = bore_cuts(line, verts, faces)
        assert not len(cuts), f"{name} passes through a bore at s {np.unique(np.round(cuts, -1))[:10]}"
        covers = bed_covers(line, verts, faces)
        assert not len(covers), f"{name} covers the rails at s {np.unique(np.round(covers, -1))[:10]}"
        photo(line, box, NEAR_PX_M, OUT / f"{name}.jpg", detail=True)
        mine = [k for k in np.flatnonzero((b_s >= a) & (b_s < b) & (np.abs(b_l) <= NEAR_M))
                if not clashes(line, blds[k]["outline"])]
        # A footprint's base is shaped at its own corners, not through height(): that caches by lattice corner,
        # and a corner near the Millbrae portal took a footprint's tunnel hold, 6 m over the rail.
        rows = [{"outline": blds[k]["outline"].round(2).tolist(), "height": blds[k]["height"],
                 "base": float(line.shape(blds[k]["outline"], sample(grid, gbox, blds[k]["outline"])).min() - 0.3),
                 "osm_way": blds[k]["osm_way"]} for k in mine]
        np.savez_compressed(OUT / f"{name}.npz", verts=verts.astype(np.float32), faces=faces.astype(np.int32), box=np.array(box))
        stamp(OUT / f"{name}.npz", Path(__file__), a - NEAR_M, b + NEAR_M)
        (OUT / f"{name}.json").write_text(json.dumps({"s0": a, "s1": b, "part": part, "box": box, "buildings": rows}))
        tiles.append({"name": name, "part": part, "s0": a, "s1": b, "cells": int(own.sum()), "buildings": len(rows)})
        bc.log(f"  {name}: {own.sum()} cells, {len(rows)} buildings")
    return tiles


TUNNEL_HOLD_M = 11.0  # [LIDAR] how far outside a tunnel's bed the ground gives way to a road: by the Colma box I-280's edge is 11 to 19 m off, and
# with 20 m the bank lay up to 3 m over it. The corner nearer the box keeps the ground over its roof.


def road_points() -> np.ndarray:
    """(n, 3) across every freeway and ramp that lies on the ground (pipeline/open_air_freeway.py), ROAD_OVER_M
    over its surface. Run that script first: the ground here is let down under its roads."""
    out = []
    for path in sorted((bc.DATA / "open_air").glob("*/freeway.json")):
        for c in json.loads(path.read_text())["carriageways"]:
            pts = np.array([p[:3] for p in c["points"]], float)
            if c["bridge"] or c.get("approach") or len(pts) < 2:
                continue
            t = np.gradient(pts[:, :2], axis=0)
            left = np.column_stack([-t[:, 1], t[:, 0]]) / np.maximum(np.hypot(*t.T), 1e-9)[:, None]
            for d in np.linspace(-c["width"] / 2, c["width"] / 2, int(c["width"] // ROAD_STEP_M) + 2):
                out.append(np.column_stack([pts[:, :2] + d * left, pts[:, 2] + ROAD_OVER_M]))
    return np.concatenate(out) if out else np.zeros((0, 3))


def freight_points() -> np.ndarray:
    """(n, 3) across every railroad track that lies on the ground beside ours (pipeline/open_air_rail.py),
    raised so that the ground ends FREIGHT_UNDER_M under its tie tops. Without them the bank up to our own track
    spread over the Union Pacific track next to it and buried the rails (Richmond, s 41600)."""
    out = [np.zeros((0, 3))]
    for path in sorted((bc.DATA / "open_air").glob("*/rail.json")):
        for track in json.loads(path.read_text())["tracks"]:
            pts = np.array([p[:3] for p in track["points"]], float)
            if track["bridge"] or len(pts) < 2:
                continue
            t = np.gradient(pts[:, :2], axis=0)
            left = np.column_stack([-t[:, 1], t[:, 0]]) / np.maximum(np.hypot(*t.T), 1e-9)[:, None]
            out += [np.column_stack([pts[:, :2] + d * left, pts[:, 2] + GAP_M - FREIGHT_UNDER_M])
                    for d in (-FREIGHT_HALF_M, 0.0, FREIGHT_HALF_M)]
    return np.concatenate(out)


def under_roads(line: Line, names: list[str]) -> None:
    """Let the near tiles down under the freeways and the railroad tracks that lie on them. A 10 m cell cannot follow a graded road
    along a hillside, so an eighth of the carriageway lay under the ground and the roads seemed to stop
    (s -3800). All tiles move as one grid, so they still meet. Over a tunnel and on the track bed
    the ground keeps its own hold."""
    tiles = {n: dict(np.load(OUT / f"{n}.npz")) for n in names}
    verts = np.concatenate([t["verts"] for t in tiles.values()]).astype(float)
    corner = verts[:, :2].min(0)
    column, row = np.round((verts[:, :2] - corner) / CELL_M).astype(int).T
    z = np.full((row.max() + 1, column.max() + 1), np.nan)
    z[row, column] = verts[:, 2]
    down = lowered(z, corner, (CELL_M, CELL_M), np.concatenate([road_points(), freight_points()]))[row, column]
    moved = np.flatnonzero(down < verts[:, 2] - 1e-3)
    _, _, outside, kind, _ = line.measure(verts[moved, :2])
    moved = moved[np.where(kind == "tunnel", outside > TUNNEL_HOLD_M, (kind == "bridge") | (outside > 0))]  # under a viaduct a road's ground goes down on the bed too
    verts[moved, 2] = down[moved]
    at = 0
    for n, t in tiles.items():
        count = len(t["verts"])
        np.savez_compressed(OUT / f"{n}.npz", **{**t, "verts": verts[at:at + count].astype(np.float32)})
        at += count
    bc.log(f"  {len(moved)} ground corners let down under the freeways and railroad tracks")


def at_portal(line: Line, ij: np.ndarray, centre: np.ndarray, cell: float = CELL_M) -> np.ndarray:
    """Cells by the track bed whose corners are partly over a tunnel and partly beside open track. The
    ground is held 6.5 m over the rail on one side and under the ballast on the other, so such a cell
    would stand across the portal like a curtain (at s 17745). They
    are left out: the tunnel kit's portal wall stands there. The far ground's 50 m cells too:
    the near tiles cover the ground there. A near cell is left out only when it reaches onto the bed,
    where the opening is: cells beside it reaching 10 m out left holes round the portals that showed
    the sky (the box portal at southbound s 46092, 0.8 mi short of Colma)."""
    over = np.stack([line.beside((ij + d) * cell)[0] == "tunnel" for d in ((0, 0), (1, 0), (1, 1), (0, 1))])
    reach = cell if cell > CELL_M else cell / 2  # a near cell centred past this reaches no further than the bed's edge
    return over.any(0) & ~over.all(0) & (line.measure(centre)[2] < reach)


def clashes(line: Line, outline: np.ndarray) -> bool:
    """A footprint reaching onto open or aerial track bed (OSM sometimes maps station canopies as buildings)."""
    _, _, outside, kind, _ = line.measure(outline)
    return bool(np.any((outside < BUILDING_CLEAR_M) & (kind != "tunnel")))


def _surface(line: Line, verts: np.ndarray, faces: np.ndarray, kinds: tuple[str, ...], step: float = 1.0) -> np.ndarray:
    """Points every step metres on the quads that come within a quad's size of track of the given kinds
    (their corners or middle measured), bilinear between each quad's corners."""
    q = verts[faces]
    size = np.linalg.norm(q[:, 2, :2] - q[:, 0, :2], axis=1)
    probe = np.concatenate([q[:, :, :2], q[:, :, :2].mean(1, keepdims=True)], axis=1).reshape(-1, 2)
    outside, (kind, _) = line.measure(probe)[2], line.beside(probe)
    near = (np.isin(kind, kinds) & (outside < np.repeat(size, 5))).reshape(-1, 5).any(1)
    out = []
    for n in np.unique(np.maximum(2, np.ceil(size[near] / step).astype(int) + 1)):
        sel = q[near][np.maximum(2, np.ceil(size[near] / step).astype(int) + 1) == n]
        u = np.linspace(0, 1, n)
        a, b = (g.ravel()[None, :, None] for g in np.meshgrid(u, u))
        out.append(((1 - a) * (1 - b) * sel[:, None, 0] + a * (1 - b) * sel[:, None, 1] + a * b * sel[:, None, 2]
                    + (1 - a) * b * sel[:, None, 3]).reshape(-1, 3))
    return np.concatenate(out) if out else np.zeros((0, 3))


PORTAL_GRACE_M = 2.0  # the first metres inside a portal are the headwall's (the tunnel kit), not open bore


def bore_cuts(line: Line, verts: np.ndarray, faces: np.ndarray, clear: float = 4.5) -> np.ndarray:
    """s of the places where a quad's surface passes over a tunnel's bed band lower than clear over the
    rail (far_north at s 27609, inside the Adeline portal, stood at desk height in the cab).
    Sampled every metre, so a quad reaching only a little way into the band is still caught; the band's
    edge itself, 5 m from the track (BAND_M), is left out, where a portal's wing slope meets the hold."""
    pts = _surface(line, verts, faces, ("tunnel",))
    if not len(pts):
        return np.zeros(0)
    s, _, outside, _, _ = line.measure(pts[:, :2])
    mouths = np.array([e for g in line.data["segments"] if g["kind"] == "tunnel" for e in (g["s0"], g["s1"])])
    inside = np.abs(s[:, None] - mouths[None]).min(1) > PORTAL_GRACE_M  # the headwall's own thickness
    kind, rail = line.beside(pts[:, :2])
    return s[(kind == "tunnel") & (outside <= 0.0) & inside & (pts[:, 2] < rail + clear)]


def bed_covers(line: Line, verts: np.ndarray, faces: np.ndarray, over: float = 0.3) -> np.ndarray:
    """s of the places where a quad's surface stands over either open track's rails, at grade or in a
    cut, higher than over (ground and decks covering the trackway)."""
    pts = _surface(line, verts, faces, ("at_grade", "cut"))
    if not len(pts):
        return np.zeros(0)
    s, left, _, _, _ = line.measure(pts[:, :2])
    off = line.off[np.clip(np.searchsorted(line.s, s), 0, len(line.s) - 1)]
    on_rails = (np.abs(left) < 2.0) | (np.abs(left - off) < 2.0)
    kind, rail = line.beside(pts[:, :2])
    return s[np.isin(kind, ["at_grade", "cut"]) & on_rails & (pts[:, 2] > rail + over)]


def skirt(line: Line) -> dict:
    """The skirt (see SKIRT_M): one coarse mesh over the line's box, with a 20 m aerial photo."""
    box = (*(line.xy.min(0) - SKIRT_M), *(line.xy.max(0) + SKIRT_M))
    ij, centre = grid_cells(box, SKIRT_CELL_M)
    grid, gbox = dem(line, box, SKIRT_CELL_M / 2, "skirt")

    def height(xy: np.ndarray) -> np.ndarray:
        d, i = line.tree.query(xy)
        z = sample(grid, gbox, xy) - SKIRT_SINK_M
        return np.where(d < SKIRT_NEAR_M, np.minimum(z, line.u[i] - SKIRT_UNDER_RAIL_M), z)

    verts, faces = mesh(ij, SKIRT_CELL_M, height)
    photo(line, box, SKIRT_PX_M, OUT / "far_skirt.jpg")
    np.savez_compressed(OUT / "far_skirt.npz", verts=verts.astype(np.float32), faces=faces.astype(np.int32), box=np.array(box))
    stamp(OUT / "far_skirt.npz", Path(__file__), float(line.s[0]), float(line.s[-1]))
    (OUT / "far_skirt.json").write_text(json.dumps({"cranes": []}))
    bc.log(f"  far_skirt: {len(ij)} cells of {SKIRT_CELL_M:.0f} m, {verts[:, 2].min():.0f} to {verts[:, 2].max():.0f} m")
    return {"name": "far_skirt", "part": "skirt", "s0": -1e6, "s1": 1e6, "cells": int(len(ij)), "cranes": 0}


def far(line: Line, part: str, lo: float, hi: float, near: list[dict]) -> dict:
    lo = PORT_FROM if part == "west_oakland" else lo
    m = (line.s >= lo) & (line.s <= hi)
    box = (*(line.xy[m].min(0) - FAR_M - FAR_CELL_M), *(line.xy[m].max(0) + FAR_M + FAR_CELL_M))
    ij, centre = grid_cells(box, FAR_CELL_M)
    s_c, l_c, _, kind_c, _ = line.measure(centre)
    # Over a tunnel where a near tile already lies, the far cell is left out: its sloping 50 m triangles
    # sliced down through the Oakland box and the cab at s 17700, and the near cells hold there.
    under_near = np.any([(t["s0"] <= s_c) & (s_c < t["s1"]) for t in near] or [np.zeros(len(s_c), bool)], axis=0)
    under_near &= (kind_c == "tunnel") & (np.abs(l_c) < NEAR_M - FAR_CELL_M)
    own = (s_c >= lo) & (s_c <= hi) & (line.tree.query(centre)[0] <= FAR_M) & ~in_sf_square(centre) & ~at_portal(line, ij, centre, FAR_CELL_M) & ~under_near
    grid, gbox = dem(line, box, FAR_CELL_M / 2, f"far_{part}")

    def height(xy: np.ndarray) -> np.ndarray:
        s, left, outside, kind, rail = line.measure(xy)
        k = np.clip((SINK_TO_M - np.abs(left)) / (SINK_TO_M - NEAR_M), 0, 1)
        sink = SINK_M * k * k * (3 - 2 * k)
        # Over a tunnel the sinking must not bring the ground down into it (it stood across the Oakland
        # box tunnel's trackway at s 17745): held just under the near tiles' hold.
        # Under a near tile it slopes like the near hold, so it never rises through the near ground.
        # A near tile's end that borders no other near tile counts one far cell short: a far quad drawn
        # just past it shares that end's corners, and a corner sloping like the near hold there dragged
        # the 50 m quad down into the bore (far_north at s 32000, the Westbrae subway).
        starts, ends = {t["s0"] for t in near}, {t["s1"] for t in near}
        covered = np.any([(t["s0"] + (0 if t["s0"] in ends else FAR_CELL_M) <= s) & (s < t["s1"] - (0 if t["s1"] in starts else FAR_CELL_M))
                          for t in near] or [np.zeros(len(s), bool)], axis=0)
        flat = np.where(covered, 0.0, FAR_TUNNEL_SHELF_M)
        hold = rail + FAR_OVER_TUNNEL - SLOPE * np.maximum(outside - flat, 0)
        # The far ground sinks only to lie under near tiles. Over a tunnel with no near tile above it, it is
        # the street itself, the 3DEP surface, with the hold as a floor only: sunk 3 m, it stood 6.1 to 8.4 m
        # over the rail at Ashby, Downtown Berkeley and North Berkeley, where the street is about 11 m up,
        # and the stations' ceilings had to be squashed under it.
        bare = (kind == "tunnel") & ~covered
        sunk = line.shape(xy, sample(grid, gbox, xy)) - np.where(bare, 0.0, sink)
        return np.where(kind == "tunnel", np.maximum(sunk, hold), sunk)

    verts, faces = mesh(ij[own], FAR_CELL_M, height)
    corner = verts[:, :2].min(0)
    column, row = np.round((verts[:, :2] - corner) / FAR_CELL_M).astype(int).T
    z = np.full((row.max() + 1, column.max() + 1), np.nan)
    z[row, column] = verts[:, 2]
    _, _, outside, kind, _ = line.measure(verts[:, :2])
    open_land = (kind != "tunnel") | (outside > 2 * FAR_CELL_M)  # over a tunnel the hold above stands
    verts[open_land, 2] = lowered(z, corner, (FAR_CELL_M, FAR_CELL_M), np.concatenate([near_ground(), road_points()]))[row, column][open_land]
    cuts = bore_cuts(line, verts, faces)
    assert not len(cuts), f"far_{part} passes through a bore at s {np.unique(np.round(cuts, -2))[:10]}"
    photo(line, box, FAR_PX_M, OUT / f"far_{part}.jpg")
    np.savez_compressed(OUT / f"far_{part}.npz", verts=verts.astype(np.float32), faces=faces.astype(np.int32), box=np.array(box))
    stamp(OUT / f"far_{part}.npz", Path(__file__), lo, hi)
    bc.log(f"  far_{part}: {own.sum()} cells, {verts[:, 2].min():.0f} to {verts[:, 2].max():.0f} m")
    found = cranes(line, box, grid, gbox) if part == "west_oakland" else []
    (OUT / f"far_{part}.json").write_text(json.dumps({"cranes": found}))
    return {"name": f"far_{part}", "part": part, "s0": lo, "s1": hi, "cells": int(own.sum()), "cranes": len(found)}


def cranes(line: Line, box: tuple[float, ...], grid: np.ndarray, gbox: tuple[float, ...]) -> list[dict]:
    """The container cranes in box from OSM (man_made=crane, crane:type=portal_crane): where each stands,
    the wharf height under it, and the heading of its boom (toward the water, square to its row)."""
    lon0, lat0, lon1, lat1 = lonlat_box(line, *box)
    query = f'[out:json][timeout:120];node["man_made"="crane"]["crane:type"="portal_crane"]({lat0},{lon0},{lat1},{lon1});out;'
    path = retry(lambda: bc.fetch(bc.OVERPASS_URL, CACHE / "cranes.json", post=urllib.parse.urlencode({"data": query}).encode(), timeout=300))
    nodes = json.loads(path.read_text())["elements"]
    xy = line.frame.en([(n["lat"], n["lon"]) for n in nodes]).reshape(-1, 2)
    out = []
    for p in xy:
        row = xy[np.hypot(*(xy - p).T) < 400]
        along = np.linalg.svd(row - row.mean(0))[2][0] if len(row) > 1 else np.array([1.0, 0.0])
        square = np.array([-along[1], along[0]])
        sides = sample(grid, gbox, np.array([p + CRANE_SIDE_M * square, p - CRANE_SIDE_M * square]))
        boom = square if sides[0] < sides[1] else -square
        out.append({"x": round(float(p[0]), 1), "y": round(float(p[1]), 1), "z": round(float(sample(grid, gbox, p[None])[0]), 2),
                    "heading": round(math.degrees(math.atan2(boom[1], boom[0])), 1)})
    bc.log(f"  {len(out)} container cranes")
    return out


def check(line: Line, tiles: list[dict], ranges: list[tuple[float, float]]) -> None:
    """The ground never stands over open or aerial track, and every open stretch has near ground."""
    seg = next(g for g in line.data["segments"] if g["kind"] == "tunnel" and g["s1"] - g["s0"] > 500)
    i = int(np.abs(line.s - (seg["s0"] + 200)).argmin())
    n, t = np.array([-line.t[i][1], line.t[i][0]]), line.t[i][:2]
    quad = line.xy[i] + np.array([-8 * n - 5 * t, -8 * n + 5 * t, -3 * n + 5 * t, -3 * n - 5 * t])
    assert len(bore_cuts(line, np.column_stack([quad, np.full(4, line.u[i] + 1.0)]), np.array([[0, 1, 2, 3]]))), \
        "a quad reaching 2 m into a bore's band is caught"
    for t in tiles:
        if not t["name"].startswith("near"):
            continue
        v = np.load(OUT / f"{t['name']}.npz")["verts"]
        outside = line.measure(v[:, :2].astype(float))[2]
        kind, rail = line.beside(v[:, :2].astype(float))
        bed = (outside == 0) & np.isin(kind, ["at_grade", "cut", "bridge"])
        assert np.all(v[bed, 2] < rail[bed] - 0.5), f"{t['name']}: ground over the track"
    for g in line.data["segments"]:
        mid = (g["s0"] + g["s1"]) / 2
        if g["kind"] != "tunnel" and any(lo <= mid <= hi for lo, hi in ranges):  # the parts built this run
            assert any(t["s0"] <= mid <= t["s1"] for t in tiles), f"no near ground at s {mid:.0f}"


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    line = Line()
    only = sys.argv[sys.argv.index("--part") + 1] if "--part" in sys.argv else None
    index = OUT / "tiles.json"
    tiles = [t for t in json.loads(index.read_text())["tiles"] if t.get("part") != only] if only and index.exists() else []
    built = []
    if only == "skirt":
        tiles = [t for t in tiles if t["name"] != "far_skirt"] + [skirt(line)]
        (OUT / "tiles.json").write_text(json.dumps({"tiles": tiles}, indent=1) + "\n")
        return
    near = {}
    for part, (lo, hi) in part_ranges(line).items():
        if only and part != only:
            continue
        bc.log(f"{part}: s {lo:.0f} to {hi:.0f}")
        near[part] = near_tiles(line, part, lo, hi)
    under_roads(line, [t["name"] for t in sum(near.values(), [])])
    for part, (lo, hi) in part_ranges(line).items():  # after every near tile: it is let down under them all
        if part in near:
            built += near[part] + [far(line, part, lo, hi, near[part])]
    tiles += built if only else [*built, skirt(line)]
    # Only this run's tiles: another part's were made on the track as it was then, and its stamps say
    # whether that still holds (blender/fresh.py). Checking them here failed --part south on near_s25500,
    # a north tile made before the SR-24 underpass was lowered.
    check(line, built, [r for part, r in part_ranges(line).items() if not only or part == only])
    (OUT / "tiles.json").write_text(json.dumps({"tiles": tiles}, indent=1) + "\n")
    bc.log(f"wrote {len(tiles)} tiles to {OUT.relative_to(bc.ROOT)}")
    if "south" in near:  # its tiles were made anew, without the street over San Bruno station
        subprocess.run([sys.executable, str(Path(__file__).with_name("san_bruno_ground.py"))], check=True)


if __name__ == "__main__":
    main()
