"""Fetch the city's street trees beside the open stretch, so the tree models can tell a street
tree from the cypresses, pines and blue gums the lidar sees on the slopes.

Run after pipeline/plan_above_ground.py:
  python3 pipeline/fetch_street_trees.py

Source (recorded in data/above_ground/sources.csv by above_ground_textures.py):
  San Francisco Street Tree Inventory, San Francisco Public Works, DataSF dataset tkzw-k3nq,
  Open Data Commons Public Domain Dedication and License: https://data.sf.gov/d/tkzw-k3nq

Writes data/above_ground/street_trees.json: [{"x", "y", "species", "dbh_in"}] in the centerline's
       frame (x east, y north, metres), for every listed tree within 200 m of the open stretch.
"""
from __future__ import annotations

import json
import urllib.parse
from pathlib import Path

import numpy as np

from fetch_ortho import frame, get

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "above_ground" / "street_trees.json"
API = "https://data.sf.gov/resource/tkzw-k3nq.json"
S_RANGE = (0.0, 1560.0)  # the corridor's rows (plan_above_ground.py)
MARGIN_M = 200.0


def main() -> None:
    lat0, lon0, n, e = frame()
    pts = np.array(json.loads((ROOT / "assets" / "sf" / "centerline.json").read_text())["points"])
    near = pts[(pts[:, 0] >= S_RANGE[0]) & (pts[:, 0] <= S_RANGE[1])]
    x0, x1 = near[:, 1].min() - MARGIN_M, near[:, 1].max() + MARGIN_M
    y0, y1 = near[:, 2].min() - MARGIN_M, near[:, 2].max() + MARGIN_M
    where = (f"latitude between '{lat0 + y0 / n:.6f}' and '{lat0 + y1 / n:.6f}' "
             f"and longitude between '{lon0 + x0 / e:.6f}' and '{lon0 + x1 / e:.6f}'")
    q = urllib.parse.urlencode({"$where": where, "$limit": 50000, "$select": "species,mapdbh,latitude,longitude"})
    rows = json.loads(get(f"{API}?{q}"))
    trees = []
    for r in rows:
        if "latitude" not in r or "longitude" not in r:
            continue
        x, y = (float(r["longitude"]) - lon0) * e, (float(r["latitude"]) - lat0) * n
        try:
            dbh = float(r.get("mapdbh", ""))
        except ValueError:
            dbh = None
        trees.append({"x": round(x, 2), "y": round(y, 2), "species": r.get("species", "").split("::")[-1].strip(), "dbh_in": dbh})
    OUT.write_text(json.dumps(trees))
    # Check: the inventory lists thousands of trees in these blocks; a few hundred would mean a bad box.
    assert len(trees) > 1000, f"only {len(trees)} street trees: the query box is wrong"
    print(f"wrote {OUT}: {len(trees)} street trees")


if __name__ == "__main__":
    main()
