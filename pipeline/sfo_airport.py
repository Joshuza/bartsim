"""SFO's airport around the BART station, low poly. This part: the canopies
(OSM building=roof) round the station, and the space the AirTrain's lanes take, which the trees keep
out of (open_air_crowns.py). The AirTrain itself is pipeline/sfo_airtrain.py's. The terminals and garages
are the open-air stretches' mid-band blocks (open_air_plan.py).

What and where, from OpenStreetMap within REACH_M of the station (one cached Overpass request):
  AirTrain   every railway=monorail way on a bridge: the "SFO AirTrain" line and its yard, spur
             and crossover tracks (way 427295091 and others; layer 5). Each way is one lane of
             guideway, LANE_W_M wide (ASSUMED: the CX-100 car is 2.84 m wide, Bombardier's data
             sheet, with a walkway each side).
  canopies   building=roof ways, the open shelters over curbs, walks and the AirTrain stations.
Heights from the lidar the open-air stretches already hold (open_air_lidar.py: red_south's and
red_millbrae's tiles reach 640 m from the track, 1 m cells, 0.5 m within 170 m):
  guideway   the parapet's top is the median surface height across the way (DECK_PROBE_M either
             side), where it stands DECK_MIN_UP_M or more over the ground and outside every building
             and canopy footprint (a roof over the track hides the deck). Each way is kept from its
             first reading to its last, split where the readings stop for over MAX_GAP_M (past the
             lidar's 640 m reach, or a long run under a roof), so no end is guessed; the shorter gaps
             are bridged from the readings either side, spikes taken out by a median over
             SPIKE_M, the whole smoothed over SMOOTH_M and held to MAX_GRADE (ASSUMED: people-mover
             guideways climb at a few percent; unheld, readings off cars and the terminals' edges
             gave grades up to 45%).
             Pieces under MIN_PIECE_M are dropped. The deck lies PARAPET_UP_M under that top.
  canopies   the roof is the CANOPY_PCT percentile of the surface inside the footprint, 1 m in.
Nothing within the BART station's own footprint (open_air_plan.in_station), which its own model covers. Where
the guideway crosses over BART's track bed (red_line_ground.BAND_M), its soffit must stand CLEAR_M
over BART's rail (ASSUMED: a 3.5 m car and a margin; our rail heights are partly ASSUMED, so real
clearance does not guarantee ours); a piece that fails is left out and logged, to be looked at.

  tools/lidar/.venv/bin/python pipeline/sfo_airport.py --fetch    (Overpass only;
        needs SSL_CERT_FILE set to certifi's bundle)
  tools/lidar/.venv/bin/python pipeline/sfo_airport.py
Reads  data/open_air/cache/osm_sfo.json, data/open_air/red_south and red_millbrae lidar_s*.npz.
Writes data/open_air/sfo/airport.json (stamped), which blender/build_sfo_airport.py builds.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
from pathlib import Path

import numpy as np
import shapely
from scipy import ndimage
from shapely.geometry import LineString, Polygon

import build_centerline as bc
import open_air_data as oa
import red_line_ground as rg
from open_air_plan import Tile, in_station

sys.path.insert(0, str(bc.ROOT / "blender"))
from fresh import loaded_hash, stamp  # noqa: E402
loaded_hash(Path(__file__))

OUT = oa.OUT / "sfo"
CACHE = oa.CACHE / "osm_sfo.json"
STATION = "San Francisco International Airport"
REACH_M = 1200.0
STEP_M = 2.0
LANE_W_M = 4.0
DECK_PROBE_M = (0.0, 0.8, 1.6)
DECK_MIN_UP_M, PARAPET_UP_M, MIN_READ = 3.0, 1.0, 0.3  # MIN_READ: of a canopy's cells
SMOOTH_M, SPIKE_M, MAX_GAP_M, MIN_PIECE_M, MAX_GRADE = 40.0, 60.0, 60.0, 10.0, 0.07
GIRDER_DEPTH_M, CLEAR_M = 1.8, 5.0   # ASSUMED depth under the deck
CANOPY_PCT, CANOPY_MIN_UP_M = 90, 2.5
# No column within this of a BART track's bed: half a bed (BART's aerial deck is about 5 m wide per
# track, blender/build_red_aerial.py) and the freeway's 2 m clear (open_air_freeway.COLUMN_CLEAR_M).
BED_HALF_M, COLUMN_CLEAR_M = 2.5, 2.0
CORRIDOR = bc.DATA / "red_line" / "corridor"
STRETCHES = ("red_south", "red_millbrae")


def centre(line: rg.Line) -> np.ndarray:
    st = next(x for x in line.data["stations"] if x["name"] == STATION)
    return line.xy[np.argmin(np.abs(line.s - st["s_center"]))]


def fetch(line: rg.Line) -> dict:
    lon, lat = line.frame.lonlat(centre(line)[None])[0]
    around = f"around:{REACH_M:.0f},{lat:.6f},{lon:.6f}"
    query = (f'[out:json][timeout:300];(way["railway"]({around});way["aeroway"]({around});'
             f'way["building"]({around});relation["building"]({around});'
             f'way["man_made"="bridge"]({around});way["highway"]["bridge"]({around}););out geom;')
    path = rg.retry(lambda: bc.fetch(bc.OVERPASS_URL, CACHE, post=urllib.parse.urlencode({"data": query}).encode(), timeout=400))
    return json.loads(path.read_text())


class Lidar:
    """Surface and ground height at any point the stretches' lidar tiles cover (NaN elsewhere): the
    near grid where it reaches, else the mid grid."""

    def __init__(self, box: tuple[float, float, float, float]) -> None:
        self.tiles = []
        for st in STRETCHES:
            for p in sorted((oa.OUT / st).glob("lidar_s*.npz")):
                t = Tile(p)
                b = t.mid_box
                if b[0] < box[2] and b[2] > box[0] and b[1] < box[3] and b[3] > box[1]:
                    self.tiles.append(t)

    def at(self, xy: np.ndarray, ground: bool = False) -> np.ndarray:
        out = np.full(len(xy), np.nan)
        for mid in (False, True):
            for t in self.tiles:
                box, cell = (t.mid_box, t.mid_cell) if mid else (t.near_box, t.cell)
                grid = (t.mid_dtm if ground else t.mid_dsm) if mid else (t.dtm if ground else t.dsm)
                c = np.floor((xy[:, 0] - box[0]) / cell).astype(int)
                r = np.floor((xy[:, 1] - box[1]) / cell).astype(int)
                inside = np.isnan(out) & (c >= 0) & (r >= 0) & (c < grid.shape[1]) & (r < grid.shape[0])
                out[inside] = grid[r[inside], c[inside]]
        return out


def resample(xy: np.ndarray, step: float) -> np.ndarray:
    ln = LineString(xy)
    return np.array([ln.interpolate(d).coords[0] for d in np.arange(0, ln.length + 1e-6, min(step, ln.length))])


def bridged(z: np.ndarray, ok: np.ndarray) -> np.ndarray:
    """z with the samples not ok filled in from the ok ones either side, despiked, smoothed and held to MAX_GRADE."""
    k = np.arange(len(z))
    filled = np.interp(k, k[ok], z[ok])
    spike, n = int(round(SPIKE_M / STEP_M)) | 1, max(1, int(round(SMOOTH_M / STEP_M)))
    return graded(ndimage.uniform_filter1d(ndimage.median_filter(filled, spike, mode="nearest"), n, mode="nearest"))


def graded(z: np.ndarray) -> np.ndarray:
    """z held to MAX_GRADE: the mean of a pass forward and a pass back that each clamp every step."""
    rise = MAX_GRADE * STEP_M
    fwd, back = z.copy(), z.copy()
    for i in range(1, len(z)):
        fwd[i] = np.clip(fwd[i], fwd[i - 1] - rise, fwd[i - 1] + rise)
        back[-1 - i] = np.clip(back[-1 - i], back[-i] - rise, back[-i] + rise)
    return 0.5 * (fwd + back)


def pieces(ok: np.ndarray) -> list[tuple[int, int]]:
    """(first, last) sample of each run from a reading to a reading with no gap over MAX_GAP_M, at least MIN_PIECE_M long."""
    read = np.flatnonzero(ok)
    if not len(read):
        return []
    cuts = np.flatnonzero(np.diff(read) * STEP_M > MAX_GAP_M)
    runs = zip(np.r_[read[0], read[cuts + 1]], np.r_[read[cuts], read[-1]])
    return [(int(a), int(b)) for a, b in runs if (b - a) * STEP_M >= MIN_PIECE_M]


def guideway(lidar: Lidar, xy: np.ndarray, covers: shapely.Geometry) -> tuple[list[tuple[int, int, np.ndarray]], float]:
    """The way's pieces (first and last sample, parapet tops) and the share of its samples read from the lidar."""
    t = np.gradient(xy, axis=0)
    n = np.column_stack([-t[:, 1], t[:, 0]]) / np.maximum(np.linalg.norm(t, axis=1), 1e-9)[:, None]
    probes = np.array([lidar.at(xy + d * n) for d in DECK_PROBE_M] + [lidar.at(xy - d * n) for d in DECK_PROBE_M[1:]])
    with np.errstate(all="ignore"):
        top = np.nanmedian(np.where(np.isfinite(probes), probes, np.nan), axis=0) if np.isfinite(probes).any() else np.full(len(xy), np.nan)
    ground = lidar.at(xy, ground=True)
    ok = np.isfinite(top) & np.isfinite(ground) & (top - ground >= DECK_MIN_UP_M) & ~shapely.contains_xy(covers, xy[:, 0], xy[:, 1])
    return [(a, b, bridged(top[a:b + 1], ok[a:b + 1])) for a, b in pieces(ok)], float(ok.mean())


def track_beds(line: rg.Line) -> shapely.Geometry:
    """Every BART track bed near SFO, COLUMN_CLEAR_M wider each side: the Red Line's two tracks and the
    Millbrae leg (rg.Line's points and other-track offsets), and the other lines' tracks beside them
    (pipeline/red_corridor_tracks.py), each BED_HALF_M either side of its centre."""
    other = line.xy + line.off[:, None] * np.column_stack([-line.t[:, 1], line.t[:, 0]])
    ends = np.flatnonzero(np.hypot(*np.diff(line.xy, axis=0).T) > STEP_M * 5) + 1  # the Millbrae leg and the Red Line do not join up
    beds = [LineString(run).buffer(BED_HALF_M + COLUMN_CLEAR_M) for xy in (line.xy, other) for run in np.split(xy, ends) if len(run) > 1]
    for f in sorted(CORRIDOR.glob("track_*.json")):
        pts = np.array(json.loads(f.read_text())["points"])
        beds.append(LineString(pts[:, 1:3]).buffer(BED_HALF_M + COLUMN_CLEAR_M))
    return shapely.union_all(beds)


def canopy(lidar: Lidar, poly: Polygon) -> float | None:
    inner = poly.buffer(-1.0)
    if inner.is_empty:
        inner = poly
    x0, y0, x1, y1 = inner.bounds
    gx, gy = np.meshgrid(np.arange(x0, x1, 0.5), np.arange(y0, y1, 0.5))
    pts = np.column_stack([gx.ravel(), gy.ravel()])
    pts = pts[shapely.contains_xy(inner, pts[:, 0], pts[:, 1])]
    if not len(pts):
        return None
    top, ground = lidar.at(pts), lidar.at(pts, ground=True)
    ok = np.isfinite(top) & np.isfinite(ground)
    if ok.mean() < MIN_READ:
        return None
    roof = float(np.percentile(top[ok], CANOPY_PCT))
    return roof if roof - float(np.median(ground[ok])) >= CANOPY_MIN_UP_M else None


def plan(line: rg.Line, data: dict) -> dict:
    c = centre(line)
    lidar = Lidar((c[0] - REACH_M, c[1] - REACH_M, c[0] + REACH_M, c[1] + REACH_M))
    els = [e for e in data["elements"] if e["type"] == "way" and len(e.get("geometry", [])) >= 2]
    shapes = [(e, oa.way_xy(line, e["geometry"])) for e in els]
    roofs = [(e, xy) for e, xy in shapes if e["tags"].get("building") == "roof" and len(xy) >= 4]
    blocks = [Polygon(xy) for e, xy in shapes if "building" in e["tags"] and len(xy) >= 4]
    covers = shapely.union_all([p.buffer(0) for p in blocks])
    ways = []
    for e, xy in shapes:
        tags = e["tags"]
        if tags.get("railway") != "monorail" or tags.get("bridge") != "yes":
            continue
        pts = resample(xy, STEP_M)
        keep = ~in_station(line, pts)
        if keep.sum() < 2:
            continue
        got, share = guideway(lidar, pts[keep], covers)
        if not got:
            bc.log(f"  AirTrain way {e['id']}: no lidar reading, left out")
            continue
        for k, (a, b, top) in enumerate(got):
            xy_k = pts[keep][a:b + 1]
            _, _, outside, kind, rail = line.measure(xy_k)
            low = (outside <= 0) & (kind != "tunnel") & (top - PARAPET_UP_M - GIRDER_DEPTH_M < rail + CLEAR_M)
            if low.any():
                bc.log(f"  AirTrain way {e['id']} piece {k}: soffit within {CLEAR_M:.0f} m of BART's rail over {low.sum()} samples, left out")
                continue
            ways.append({"id": e["id"], "piece": k, "service": tags.get("service", "main"), "xy": np.round(xy_k, 2).tolist(),
                         "top": np.round(top, 2).tolist(), "read": round(share, 2)})
    shelters = []
    for e, xy in roofs:
        if in_station(line, xy).any():
            continue
        top = canopy(lidar, Polygon(xy))
        if top is not None:
            shelters.append({"id": e["id"], "outline": np.round(xy, 2).tolist(), "top": round(top, 2)})
    bc.log(f"  sfo: {len(ways)} AirTrain ways ({sum(len(w['xy']) for w in ways) * STEP_M / 1000:.1f} km), "
           f"{len(shelters)} of {len(roofs)} canopies, {len(lidar.tiles)} lidar tiles")
    return {"station": STATION, "lane_w": LANE_W_M, "parapet_up": PARAPET_UP_M, "ways": ways, "canopies": shelters}


def s_range(line: rg.Line, ways: list[dict], canopies: list[dict]) -> tuple[float, float]:
    xy = np.vstack([np.array(w["xy"]) for w in ways] + [np.array(c["outline"]) for c in canopies])
    s = line.measure(xy)[0]
    return float(s.min()), float(s.max())


def check() -> None:
    z = np.array([10.0, 10.0, 99.0, np.nan, 10.0, 10.0])
    ok = np.array([True, True, False, False, True, True])
    assert np.allclose(bridged(z, ok), 10.0), "a roof over the guideway is bridged over"
    assert len(resample(np.array([[0.0, 0.0], [10.0, 0.0]]), STEP_M)) == 6
    steep = graded(np.r_[np.zeros(20), np.full(20, 10.0)])
    assert np.abs(np.diff(steep)).max() <= MAX_GRADE * STEP_M + 1e-9, "a step in the readings becomes a ramp"
    gap = int(MAX_GAP_M / STEP_M) + 2
    ok = np.r_[np.zeros(3, bool), np.ones(10, bool), np.zeros(gap, bool), np.ones(10, bool), np.zeros(3, bool)]
    assert pieces(ok) == [(3, 12), (13 + gap, 22 + gap)], "trimmed to the readings and split at a long gap"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true", help="only download the OSM")
    args = ap.parse_args()
    check()
    line = rg.Line()
    data = fetch(line)
    if args.fetch:
        return
    OUT.mkdir(parents=True, exist_ok=True)
    result = plan(line, data)
    s0, s1 = s_range(line, result["ways"], result["canopies"])
    path = OUT / "airport.json"
    path.write_text(json.dumps({**result, "s0": round(s0, 1), "s1": round(s1, 1)}) + "\n")
    stamp(path, Path(__file__), s0, s1)
    bc.log(f"  wrote {path} (s {s0:.0f} to {s1:.0f})")


if __name__ == "__main__":
    main()
