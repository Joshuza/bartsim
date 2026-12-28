"""The trees a thin lidar survey hides from the open-air plan.

The plan (pipeline/open_air_plan.py) reads a crown as a patch of leafy cells, each half a metre wide, and drops patches thinner than
1.5 m as wires and poles. The 2018 survey of Contra Costa County, El Cerrito to Richmond, left 60 of 100 cells empty. An empty cell
has no height, so the crowns there were full of holes and were dropped as thin: 20 to 100 trees a tile, where the 2021 survey of
Alameda County gives 300 to 700, and the houses round three stations stood on bare ground. Here an empty cell takes the height of its
highest neighbour. Everything else, such as how far a crown keeps from the track and the buildings, is the plan's own rule.

Measured on Alameda tiles thinned to 40 of 100 cells (s 26500, 32500 and 34500): this finds 97 to 98% of the canopy of the whole
survey, and 83 to 100% of what it finds is canopy there. The plan alone finds 7 to 30% of it. In Contra Costa the trees found lie on
the crowns in the aerial photo (looked at round s 37000 and 38000).

  tools/lidar/.venv/bin/python pipeline/sparse_trees.py [--stretch red_north] [--tile 38000]     about 10 s a tile
  tools/lidar/.venv/bin/python pipeline/sparse_trees.py --check
Reads  data/open_air/<stretch>/lidar_s*.npz and what the plan reads.
Writes data/open_air/<stretch>/sparse_s*.json, the trees of each tile where the plan missed most of the canopy, an empty list for the
       others. pipeline/verge_growth.py plants them.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import shapely
from scipy import ndimage
from scipy.spatial import cKDTree

import open_air_data as oa
import open_air_plan as plan
import red_line_ground as rg

LEAFY_SPLIT = 34  # percent of returns from split pulses, a little over the plan's 30: the filled gaps widen a crown's edge
MISSED = 2.0  # a tile takes these trees where they cover this many times the ground the plan's own crowns do


def closed(dsm: np.ndarray) -> np.ndarray:
    """The surface with each empty cell at the height of its highest neighbour, or empty still where none has one."""
    seen = np.isfinite(dsm)
    beside = ndimage.maximum_filter(np.where(seen, dsm, -np.inf), 3)
    return np.where(seen, dsm, np.where(np.isfinite(beside), beside, np.nan))


def found(tile: plan.Tile, *rules) -> list[dict]:  # noqa: ANN002
    """The plan's own crowns on the closed surface. rules: what plan.trees takes after the tile."""
    before, plan.LEAFY_SPLIT = plan.LEAFY_SPLIT, LEAFY_SPLIT
    tile.dsm = closed(tile.dsm)
    try:
        return plan.trees(tile, *rules)
    finally:
        plan.LEAFY_SPLIT = before


def cover(trees: list[dict]) -> float:
    return float(sum(np.pi * t["radius"] ** 2 for t in trees))


def check() -> None:
    rng = np.random.default_rng(1)
    crown = np.full((40, 40), np.nan)
    crown[10:26, 10:26] = np.where(rng.random((16, 16)) < 0.4, 12.0, np.nan)
    crown[33, 5:35] = 9.0  # a wire
    whole = lambda z: ndimage.binary_opening(np.nan_to_num(z) > plan.SHRUB_MIN_H, np.ones((3, 3), bool))  # noqa: E731  (as plan.canopy)
    assert whole(crown)[10:26, 10:26].mean() < 0.3 and whole(closed(crown))[10:26, 10:26].mean() > 0.9, "a crown full of gaps is a crown"
    tile = SimpleNamespace(dsm=np.full((4, 4), np.nan))
    assert np.isnan(closed(tile.dsm)).all(), "where nothing was seen nothing is made up"
    print("sparse_trees checks pass")


def stretch_trees(name: str, only: float | None) -> None:
    st, line = oa.STRETCHES[name], rg.Line()
    data = oa.osm(line, st)
    feet = [p for p in (plan.clean(f["ring"]) for f in oa.footprints(line, data)) if p is not None]
    tree, listed, out = shapely.STRtree(feet), plan.listed_trees(line, st), oa.stretch_dir(st)
    at = [oa.way_xy(line, [e])[0] for e in data["elements"] if e["type"] == "node" and e.get("tags", {}).get("power") == "tower"]
    towers = cKDTree(np.array(at)) if at else None
    for a, b in oa.tiles(line, st):
        path = out / f"lidar_s{a:.0f}.npz"
        if not path.exists() or (only is not None and abs(a - only) > 1):
            continue
        tile = plan.Tile(path)
        near = [feet[i] for i in tree.query(shapely.box(*tile.near_box))]
        got = found(tile, line, near, listed, towers, plan.decks(out))
        s = line.measure(np.array([[t["x"], t["y"]] for t in got]).reshape(-1, 2))[0]
        got = plan.standing(tile, line, [t for t, v in zip(got, s) if plan.owns(st, a, b, float(v))])
        planned = json.loads((out / f"plan_s{a:.0f}.json").read_text())["trees"]
        for t in got:
            t["d_track"] = round(float(line.tree.query([t["x"], t["y"]])[0]), 1)
        take = cover(got) > MISSED * cover(planned)
        (out / f"sparse_s{a:.0f}.json").write_text(json.dumps(got if take else []) + "\n")
        print(f"  {name} s {a:.0f}: the plan has {len(planned)} trees over {cover(planned):.0f} m2, here {len(got)} over {cover(got):.0f} m2{', taken' * take}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stretch", choices=sorted(oa.STRETCHES))
    ap.add_argument("--tile", type=float)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    for name in [args.stretch] if args.stretch else sorted(oa.STRETCHES):
        stretch_trees(name, args.tile)


if __name__ == "__main__":
    main()
