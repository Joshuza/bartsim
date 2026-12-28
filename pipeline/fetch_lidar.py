"""Fetch the USGS 3DEP lidar point cloud for a corridor around the track and cache it.

The 2023 San Francisco collection (CA_SanFrancisco_B23, the newest 3DEP lidar over the
city, published 2024) is served by USGS on AWS as an Entwine Point Tile (EPT) octree in
web Mercator. Only the octree nodes that touch the corridor are downloaded, so the job
fetches tens of megabytes instead of the 140 MB tiles from the National Map.

Run (uses the isolated environment in tools/lidar/, which has laspy with lazrs):
  tools/lidar/.venv/bin/python pipeline/fetch_lidar.py [--s 0,1560] [--buffer 180] [--depth 10]

Reads assets/sf/centerline.json (track and its local frame).
Writes data/lidar/ept_nodes/*.laz (the raw nodes, a cache) and
data/lidar/corridor_points.npz: x east, y north (metres in the centerline's frame), z
(NAVD88 metres, as the centerline), classification, return number and number of returns.

Source: USGS 3D Elevation Program, public domain.
https://s3-us-west-2.amazonaws.com/usgs-lidar-public/CA_SanFrancisco_1_B23/ept.json
"""
from __future__ import annotations

import argparse
import json
import math
import ssl
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import certifi
import laspy
import numpy as np
from pyproj import Transformer

ROOT = Path(__file__).resolve().parent.parent
EPT = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/CA_SanFrancisco_1_B23"
CACHE = ROOT / "data" / "lidar" / "ept_nodes"
OUT = ROOT / "data" / "lidar" / "corridor_points.npz"
UA = "rail-map-research/0.1 (personal non-commercial use)"
TLS = ssl.create_default_context(cafile=certifi.where())  # python.org builds ship without CA certificates


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120, context=TLS) as r:
        return r.read()


class Frame:
    """The centerline's local frame: east and north metres, linear in longitude and latitude
    (same formula as pipeline/build_centerline.py, WGS84 radii of curvature at the origin)."""

    def __init__(self, lat0: float, lon0: float) -> None:
        a, f = 6378137.0, 1 / 298.257223563
        e2, s = f * (2 - f), math.sin(math.radians(lat0))
        self.lat0, self.lon0 = lat0, lon0
        self.n = math.radians(a * (1 - e2) / (1 - e2 * s * s) ** 1.5)
        self.e = math.radians(a / math.sqrt(1 - e2 * s * s) * math.cos(math.radians(lat0)))

    def en(self, lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
        return np.column_stack([(lon - self.lon0) * self.e, (lat - self.lat0) * self.n])

    def lonlat(self, x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        return x / self.e + self.lon0, y / self.n + self.lat0


def corridor(s_range: tuple[float, float]) -> tuple[Frame, np.ndarray]:
    data = json.loads((ROOT / "assets" / "sf" / "centerline.json").read_text())
    pts = np.array(data["points"])
    keep = (pts[:, 0] >= s_range[0]) & (pts[:, 0] <= s_range[1])
    return Frame(data["origin"]["lat"], data["origin"]["lon"]), pts[keep][::5, 1:3]


def nodes_touching(root: list[float], line_merc: np.ndarray, buffer_merc: float, depth: int) -> list[str]:
    """Octree keys D-X-Y-Z whose square comes within buffer_merc of the track (z ignored)."""
    hier = json.loads(get(f"{EPT}/ept-hierarchy/0-0-0-0.json"))
    width = root[3] - root[0]

    def near(d: int, x: int, y: int) -> bool:
        size = width / 2 ** d
        x0, y0 = root[0] + x * size, root[1] + y * size
        dx = np.maximum(0, np.maximum(x0 - line_merc[:, 0], line_merc[:, 0] - x0 - size))
        dy = np.maximum(0, np.maximum(y0 - line_merc[:, 1], line_merc[:, 1] - y0 - size))
        return bool(np.hypot(dx, dy).min() <= buffer_merc)

    keys, todo = [], dict(hier)
    while todo:
        key, count = todo.popitem()
        d, x, y, _ = map(int, key.split("-"))
        if d > depth or not near(d, x, y):
            continue
        if count == -1:  # this node's subtree lives in its own hierarchy file
            sub = json.loads(get(f"{EPT}/ept-hierarchy/{key}.json"))
            todo.update({k: v for k, v in sub.items() if k != key})
            count = sub.get(key, 0)
        if count > 0:
            keys.append(key)
    return keys


def fetch_node(key: str) -> Path:
    path = CACHE / f"{key}.laz"
    if not path.exists():
        path.write_bytes(get(f"{EPT}/ept-data/{key}.laz"))
    return path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--s", default="0,1560", help="arclength range of the corridor, metres")
    ap.add_argument("--buffer", type=float, default=180.0, help="metres either side of the track")
    ap.add_argument("--depth", type=int, default=10, help="deepest octree level (10 is about 0.13 m point spacing here)")
    args = ap.parse_args()
    s_range = tuple(float(v) for v in args.s.split(","))
    frame, line = corridor(s_range)
    meta = json.loads(get(f"{EPT}/ept.json"))
    assert meta["srs"]["horizontal"] == "3857", "expected web Mercator"
    to_merc = Transformer.from_crs(4326, 3857, always_xy=True)
    from_merc = Transformer.from_crs(3857, 4326, always_xy=True)
    lon, lat = frame.lonlat(line[:, 0], line[:, 1])
    mx, my = to_merc.transform(lon, lat)
    stretch = 1 / math.cos(math.radians(frame.lat0))  # Mercator metres per real metre here
    keys = nodes_touching(meta["bounds"], np.column_stack([mx, my]), args.buffer * stretch * 1.05, args.depth)
    CACHE.mkdir(parents=True, exist_ok=True)
    print(f"{len(keys)} octree nodes touch the corridor; downloading what is not cached", flush=True)
    with ThreadPoolExecutor(8) as pool:
        paths = list(pool.map(fetch_node, keys))
    parts = []
    for path in paths:
        las = laspy.read(path)
        lo, la = from_merc.transform(np.asarray(las.x), np.asarray(las.y))
        en = frame.en(np.asarray(lo), np.asarray(la))
        # Keep points within the buffer of the track (nodes are squares, the corridor is not).
        d = np.full(len(en), np.inf)
        for a, b in zip(line[:-1], line[1:]):
            ab = b - a
            t = np.clip(((en - a) @ ab) / (ab @ ab), 0, 1)
            d = np.minimum(d, np.hypot(*(en - a - np.outer(t, ab)).T))
        k = d <= args.buffer
        parts.append(np.column_stack([en[k], np.asarray(las.z)[k], np.asarray(las.classification)[k],
                                      np.asarray(las.return_number)[k], np.asarray(las.number_of_returns)[k]]))
    pts = np.vstack(parts)
    np.savez_compressed(OUT, x=pts[:, 0].astype(np.float32), y=pts[:, 1].astype(np.float32), z=pts[:, 2].astype(np.float32),
                        cls=pts[:, 3].astype(np.uint8), ret=pts[:, 4].astype(np.uint8), nret=pts[:, 5].astype(np.uint8),
                        source=np.array(f"{EPT}/ept.json"))
    classes, counts = np.unique(pts[:, 3].astype(int), return_counts=True)
    print(f"wrote {OUT}: {len(pts):,} points, classes {dict(zip(classes.tolist(), counts.tolist()))}")
    # Check: the lidar ground under the open stretch should agree with the centerline's top of
    # rail, which was itself taken from the 3DEP ground there (to within ballast and median).
    data = json.loads((ROOT / "assets" / "sf" / "centerline.json").read_text())
    tr = np.array(data["points"])
    for s in (900.0, 1100.0, 1300.0):
        e, n, z = (np.interp(s, tr[:, 0], tr[:, i]) for i in (1, 2, 3))
        g = (pts[:, 3] == 2) & (np.hypot(pts[:, 0] - e, pts[:, 1] - n) < 1.5)
        print(f"  s {s:.0f}: centerline rail {z:.2f} m, lidar ground within 1.5 m median {np.median(pts[g, 2]):.2f} m ({g.sum()} points)")


if __name__ == "__main__":
    main()
