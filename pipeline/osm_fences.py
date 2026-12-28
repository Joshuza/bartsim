"""The fences OpenStreetMap maps beside the Red Line, for every open-air stretch.

The open-air request (open_air_data.osm) has always asked for barrier=fence within NEAR_M of the track, but
only open_air_rail.py built them, for the railroad at Richmond and West Oakland. Car parks, yards and back lots
along the rest of the line stood open. Here every mapped fence is laid on the lidar's bare earth the way
open_air_rail.py lays its own (FENCE_STEP_M samples, its fence_points), and blender/build_open_air_rail.py
--fences builds them as the same 6 ft chain-link.

Where a fence is left out:
  - within FENCE_CLEAR_M of either BART track at train height (open_air_rail.fence_on_track);
  - on a street's carriageway (STREET_W across its centreline): OpenStreetMap draws a car park's fence
    through its gates, and a fence ring round a lot closes over the driveway;
  - fences open_air_rail.py already draws (any stretch's rail.json), so none stands twice.

Run with the lidar environment:
  tools/lidar/.venv/bin/python pipeline/osm_fences.py [--check]
then build: <blender> --background --python blender/build_open_air_rail.py -- --fences --stretch <name>

Reads  data/open_air/cache/osm_<stretch>.json, data/open_air/<stretch>/lidar_s*.npz and rail.json.
Writes data/open_air/<stretch>/fences.json: {stretch, route, s0, s1, tracks: [], platform: null, fences}, the
       shape of rail.json, each fence {osm_way, points [[x, y, ground]], s}.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely.geometry import LineString

import build_centerline as bc
import open_air_data as oa
import red_line_ground as rg
from open_air_ground import STREET_W
from open_air_plan import Tile
from open_air_rail import FENCE_STEP_M, fence_on_track, fence_points, resample, runs, sample, surface_over

sys.path.insert(0, str(bc.ROOT / "blender"))
from fresh import loaded_hash, stamp  # noqa: E402
loaded_hash(Path(__file__))

KERB_SLACK_M = 0.5  # a fence this far inside a street's kerb line still stands on the sidewalk's edge


def other_tree(line: rg.Line, st: oa.Stretch) -> cKDTree:
    """The sim's other track, drawn beside our centreline at its offset (as open_air_rail.other_tree)."""
    m = (line.s >= st.s0 - oa.MID_M) & (line.s <= st.s1 + oa.MID_M)
    t = line.t[m, :2] / np.linalg.norm(line.t[m, :2], axis=1, keepdims=True)
    return cKDTree(line.xy[m] + line.off[m, None] * np.column_stack([-t[:, 1], t[:, 0]]))


def carriageways(line: rg.Line, elements: list[dict]) -> shapely.Geometry:
    """Every mapped street's carriageway, kerb to kerb, that is on the ground."""
    out = [LineString(oa.way_xy(line, e["geometry"])).buffer(STREET_W[e["tags"]["highway"]] / 2 - KERB_SLACK_M, cap_style="flat")
           for e in elements if e["type"] == "way" and e.get("tags", {}).get("highway") in STREET_W and len(e.get("geometry", [])) > 1
           and e["tags"].get("bridge", "no") == "no" and e["tags"].get("tunnel", "no") == "no"]
    return shapely.union_all(out) if out else shapely.GeometryCollection()


def keep(xy: np.ndarray, near: np.ndarray, on_track: np.ndarray, streets: shapely.Geometry) -> np.ndarray:
    """Which fence samples stand: near the line, clear of the trains and off the streets."""
    return near & ~on_track & ~shapely.contains_xy(streets, xy[:, 0], xy[:, 1])


def stretch_fences(line: rg.Line, st: oa.Stretch) -> list[dict]:
    out_dir = oa.stretch_dir(st)
    elements = oa.osm(line, st)["elements"]
    drawn = {f["osm_way"] for o in oa.STRETCHES.values() if (oa.stretch_dir(o) / "rail.json").exists()
             for f in json.loads((oa.stretch_dir(o) / "rail.json").read_text())["fences"]}  # any stretch's
    tiles = [Tile(p) for p in sorted(out_dir.glob("lidar_s*.npz"))]
    streets, other = carriageways(line, elements), other_tree(line, st)
    shapely.prepare(streets)
    todo = []
    for e in elements:
        if e["type"] != "way" or e.get("tags", {}).get("barrier") != "fence" or e["id"] in drawn or len(e.get("geometry", [])) < 2:
            continue
        xy = resample(oa.way_xy(line, e["geometry"]), FENCE_STEP_M)
        s, _, _, _, rail_z = line.measure(xy)
        d = line.tree.query(xy)[0]
        ground = sample(tiles, xy)[1]
        on = keep(xy, (d <= oa.NEAR_M) & (s >= st.s0 - oa.NEAR_M) & (s <= st.s1 + oa.NEAR_M),
                  fence_on_track(np.minimum(d, other.query(xy)[0]), ground, rail_z), streets)
        todo += [(e["id"], xy[sl]) for sl in runs(on)]
    surface = surface_over([xy for _, xy in todo])
    return [{"osm_way": way, "points": pts, "s": float(np.median(line.measure(np.array(pts)[:, :2])[0]))}
            for way, xy in todo for pts in fence_points(tiles, xy, surface)]


def check() -> None:
    xy = np.column_stack([np.arange(0.0, 30.0, 3.0), np.zeros(10)])
    street = LineString([(12.0, -20.0), (12.0, 20.0)]).buffer(STREET_W["residential"] / 2 - KERB_SLACK_M, cap_style="flat")
    shapely.prepare(street)
    got = keep(xy, np.ones(10, bool), np.r_[np.ones(2, bool), np.zeros(8, bool)], street)
    assert got.tolist() == [False, False, True, False, False, False, True, True, True, True], got  # the trains' way, then the street at x 9 to 15
    assert [(r.start, r.stop) for r in runs(got)] == [(6, 10)], "a lone sample left between the track and the street makes no fence"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--stretch", choices=sorted(oa.STRETCHES), help="only this one")
    args = ap.parse_args()
    check()
    if args.check:
        print("osm_fences checks pass")
        return
    line = rg.Line()
    for st in oa.STRETCHES.values():
        if args.stretch not in (None, st.name):
            continue
        found = stretch_fences(line, st)
        path = oa.stretch_dir(st) / "fences.json"
        s0, s1 = (min(f["s"] for f in found), max(f["s"] for f in found)) if found else (st.s0, st.s1)
        path.write_text(json.dumps({"stretch": st.name, "route": st.route, "s0": s0, "s1": s1,
                                    "tracks": [], "platform": None, "fences": found}) + "\n")
        stamp(path, Path(__file__), st.s0, st.s1)
        km = sum(len(f["points"]) - 1 for f in found) * FENCE_STEP_M / 1000
        bc.log(f"  {st.name}: {len(found)} fences, {km:.2f} km")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    main()
