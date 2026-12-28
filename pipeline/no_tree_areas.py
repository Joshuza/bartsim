"""Airfields, where no tree stands: every tree source drops its crowns here.

The open-air plans find trees in the lidar as canopy: height over the ground that no mapped building explains. At SFO's
United maintenance base, beside US 101 at Red s -15500 to -16500, parked aircraft and hangars read as canopy, and 330
crowns 14 to 18 m tall stood on the aprons. The real airfield has no trees inside its fence. The areas are the map's
airports (Overture infrastructure, subtype airport: SFO and Oakland along the line) with their runways, taxiways and
aprons; rooftop helipads are left out.

  uv run --no-project --with pyarrow --with shapely --with numpy --with scipy --with pillow --with contourpy \\
    --with pyproj --with laspy --with duckdb --with certifi python pipeline/no_tree_areas.py     (seconds)
  tools/lidar/.venv/bin/python pipeline/no_tree_areas.py --check     the unit check, then every crown file
Reads  data/far_world/map/infrastructure.parquet (making only)
Writes data/no_tree_areas.json: {"areas": [[[x, y], ...], ...]} outer rings in the track's metres
"""
from __future__ import annotations

import argparse
import functools
import glob
import json
import sys
from pathlib import Path

import numpy as np
import shapely

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "no_tree_areas.json"
# Where the aerial's dark green patches are containers, lorries and runway edges, and a reading of its colours for leaves plants a tree
# on each: 3,539 stood in the port. Outlines read off the aerial by hand: the Port of Oakland without its shoreline
# park, and the closed runways of Alameda Point. Only for trees read off a photo's colours; the lidar's stay.
NOT_LEAVES = ([(8550, 7500), (9000, 7560), (9250, 7760), (9450, 7810), (9830, 7730), (9870, 7400), (9800, 7100), (9760, 6950), (9700, 6880), (10700, 6600),
               (11400, 6330), (12480, 6280), (12550, 6420), (12500, 6950), (12350, 7180), (12090, 7205), (11840, 7310), (11700, 7460), (11480, 7700), (11480, 8000),
               (11560, 8250), (11750, 8480), (12050, 8750), (12100, 8830), (11500, 9120), (11200, 9120), (10780, 9180), (9950, 8130), (9000, 8250), (8550, 8000)],
              [(9100, 5400), (9080, 6600), (9250, 6720), (9650, 6500), (11050, 6080), (10950, 5990), (10950, 5400)])
# The planted islands between SFO's roads, inside the map's airport outline but outside the airfield's fence: rows of trees 15 to 22 m
# tall by the lidar of the plans, read off the aerial by hand. The rest of the landside is lots, viaducts and lamps, which
# the lidar takes for crowns, so it stays closed.
PLANTED = ([(3824, -13484), (3862, -13424), (3872, -13412), (3908, -13412), (3910, -13448), (3898, -13468), (3850, -13484)],
           [(3738, -13566), (3756, -13536), (3920, -13488), (3922, -13512), (3850, -13540), (3762, -13566)],
           [(3560, -13618), (3570, -13600), (3694, -13560), (3700, -13580), (3585, -13616)],
           [(3570, -13574), (3572, -13550), (3645, -13542), (3645, -13564), (3592, -13572)],
           [(3422, -13586), (3422, -13564), (3500, -13550), (3539, -13542), (3539, -13586), (3470, -13606), (3440, -13586)],
           [(3388, -13534), (3398, -13530), (3436, -13544), (3436, -13562), (3400, -13560)])
AIRFIELD = {"international_airport", "airport", "regional_airport", "municipal_airport", "airstrip", "runway", "taxiway", "apron"}


def make() -> None:
    sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]
    import pyarrow.parquet as pq
    import far_world_ground as fg
    import red_line_ground as rg

    line = rg.Line()
    shapes = []
    for r in pq.read_table(fg.OUT / "map" / "infrastructure.parquet").to_pylist():
        if r["subtype"] == "airport" and r["class"] in AIRFIELD:
            g = shapely.from_wkb(r["wkb"])
            if g.geom_type in ("Polygon", "MultiPolygon"):
                shapes.append(shapely.transform(g, lambda p: line.frame.en(p[:, ::-1])))
    union = shapely.union_all(shapes)
    rings = [np.asarray(p.exterior.coords).round(1).tolist() for p in getattr(union, "geoms", [union])]
    OUT.write_text(json.dumps({"areas": rings}) + "\n")
    print(f"wrote {OUT}: {len(rings)} areas, {union.area / 1e6:.1f} km2")


@functools.cache
def areas(path: Path = OUT) -> shapely.Geometry:
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing: run pipeline/no_tree_areas.py first")
    fields = shapely.union_all([shapely.Polygon(r) for r in json.loads(path.read_text())["areas"]])
    return fields.difference(shapely.union_all([shapely.Polygon(ring) for ring in PLANTED]))


def inside(xy, pad: float = 0.0, where: shapely.Geometry | None = None) -> np.ndarray:
    """For each point (n, 2), whether a crown there, of radius pad, would reach into an airfield."""
    xy = np.asarray(xy, float).reshape(-1, 2)
    zone = areas() if where is None else where
    if pad > 0:
        return shapely.distance(zone, shapely.points(xy)) < pad
    return shapely.contains_xy(zone, xy[:, 0], xy[:, 1])


@functools.cache
def not_leaves() -> shapely.Geometry:
    zone = shapely.union_all([shapely.Polygon(ring) for ring in NOT_LEAVES])
    shapely.prepare(zone)
    return zone


def crown_files() -> dict[str, np.ndarray]:
    """Every tree source's crowns, by file: far trees, the far world's towns, the open-air plans' lidar trees, verge shrubs,
    street trees."""
    out = {}
    for p in sorted((ROOT / "data/red_line/ground").glob("far_*_trees.npz")):
        d = np.load(p)
        out[p.name] = np.column_stack([d["x"], d["y"]])
    for p in sorted((ROOT / "data/far_world").glob("town_*.npz")):
        d = np.load(p)
        out[p.name] = np.column_stack([d["tree_x"], d["tree_y"]])
    for p in sorted(glob.glob(str(ROOT / "data/open_air/*/plan_*.json"))) + sorted(glob.glob(str(ROOT / "data/open_air/ground/*_growth.json"))):
        d = json.loads(Path(p).read_text())
        crowns = [[t["x"], t["y"]] for k in ("trees", "shrubs") for t in (d.get(k) or [])]
        if crowns:
            out[Path(p).name] = np.array(crowns, float)
    street = ROOT / "data/above_ground/street_trees.json"
    if street.exists():
        out[street.name] = np.array([[t["x"], t["y"]] for t in json.loads(street.read_text())], float).reshape(-1, 2)
    return out


def check() -> None:
    field = shapely.Polygon([(0, 0), (100, 0), (100, 100), (0, 100)])
    xy = np.array([[50.0, 50], [102.0, 50], [150.0, 50]])
    assert inside(xy, where=field).tolist() == [True, False, False], "the trunk inside"
    assert inside([[11000, 7000], [12500, 8000]], where=not_leaves()).tolist() == [True, False], "the port's yards, and West Oakland's streets"
    assert inside([[3830, -13530], [3700, -13300]]).tolist() == [False, True], "the trees between SFO's roads, and the apron beside them"
    assert inside(xy, pad=3.0, where=field).tolist() == [True, True, False], "or a crown reaching in"


def check_crowns() -> None:
    """No crown of any tree source stands on an airfield."""
    bad = {name: int(inside(xy).sum()) for name, xy in crown_files().items() if len(xy)}
    bad = {k: v for k, v in bad.items() if v}
    assert not bad, f"crowns on an airfield: {bad}"
    bad = {name: int(inside(xy, where=not_leaves()).sum()) for name, xy in crown_files().items() if name.startswith("town_")}
    bad = {k: v for k, v in bad.items() if v}
    assert not bad, f"trees among the port's containers: {bad}"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    if ap.parse_args().check:
        check()
        check_crowns()
        print("no_tree_areas checks pass")
    else:
        make()
