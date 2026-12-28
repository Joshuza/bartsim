"""OpenStreetMap's crossing nodes (highway=crossing, or any node tagged crossing=*) over every near tile, in one Overpass
request, into data/open_air/cache/crossing_nodes.json, which street_markings reads to tell marked crossings from
unmarked ones. Only the nodes are fetched; the tiles' ground files are left as they are.
  fetch_crossing_nodes.py"""
import sys
import urllib.parse
from pathlib import Path
import numpy as np
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / "blender")]
import build_centerline as bc, open_air_data as oa, red_line_ground as rg
OUT = oa.CACHE / "crossing_nodes.json"
line = rg.Line()
parts = []
for f in sorted(rg.OUT.glob("near_s*_paint.npz")):
    box = np.load(rg.OUT / f"{f.name[:-len('_paint.npz')]}.npz")["box"]
    lon0, lat0, lon1, lat1 = rg.lonlat_box(line, *box)
    bb = f"{min(lat0, lat1):.6f},{min(lon0, lon1):.6f},{max(lat0, lat1):.6f},{max(lon0, lon1):.6f}"
    parts += [f'node["highway"="crossing"]({bb});', f'node["crossing"]({bb});']
query = "[out:json][timeout:300];(" + "".join(parts) + ");out;"
print(len(parts) // 2, "tiles")
path = bc.fetch(bc.OVERPASS_URL, OUT, post=urllib.parse.urlencode({"data": query}).encode(), timeout=600)
print(path, path.stat().st_size)
