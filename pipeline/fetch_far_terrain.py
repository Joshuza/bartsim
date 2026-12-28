"""Fetch the ground for the far view around the open stretch: elevation, aerial photo and
building footprints over a 12 km square, so the hills of San Francisco (Mount Davidson, Twin
Peaks, Bernal Heights, the Excelsior and Glen Park slopes) stand on the horizon and the free
camera never looks past the edge of the world.

Run with the lidar environment, after pipeline/fetch_ortho.py and pipeline/above_ground_textures.py:
  tools/lidar/.venv/bin/python pipeline/fetch_far_terrain.py

Sources (all recorded in data/above_ground/sources.csv by above_ground_textures.py):
  USGS 3D Elevation Program, 3DEPElevation image service (bare earth, NAVD88 metres, as the lidar):
    https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer
  USGS National Map NAIP Plus orthoimagery (as pipeline/fetch_ortho.py)
  OpenStreetMap building footprints through the Overpass API (https://overpass-api.de)

Writes data/above_ground/far/dem.npz   heights on a grid in the centerline's frame (x east, y north)
       data/above_ground/far/ortho.jpg the aerial photo over the same square, as ground colour
       data/above_ground/far/far.json  the square's extent and the buildings within BUILDINGS_M
                                       (outline, base and height) for blender/build_far_terrain.py

Both image requests use a longitude/latitude grid, which the centerline's frame maps linearly
(see fetch_ortho.py), so nothing is reprojected.
"""
from __future__ import annotations

import io
import json
import urllib.parse
from pathlib import Path

import numpy as np
from PIL import Image

from above_ground_textures import as_albedo
from fetch_ortho import export, frame, get

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "above_ground" / "far"
DEM_SERVICE = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer"
OVERPASS = "https://overpass-api.de/api/interpreter"
HALF_M = 6000.0  # the square reaches this far from the open stretch's middle; the camera sees 6 km at most (cameras.js)
CENTRE_S = 900.0  # the open stretch's middle (s 768 to 1461)
DEM_PX = 640  # about 19 m a cell: the 3DEP 1/3 arc-second DEM is 10 m, finer than a far view needs
ORTHO_PX = 3000  # about 4 m a pixel
BUILDINGS_M = 2000.0  # simple massing for footprints this close to the stretch's middle
STOREY_M, DEFAULT_H = 3.0, 7.0  # ASSUMED: building:levels x 3 m; untagged, a two-storey house over a garage


def square() -> tuple[float, float, float, float, dict]:
    """The lon/lat box around the stretch's middle and the same box in the local frame."""
    lat0, lon0, n, e = frame()
    pts = np.array(json.loads((ROOT / "assets" / "sf" / "centerline.json").read_text())["points"])
    cx, cy = (float(np.interp(CENTRE_S, pts[:, 0], pts[:, k])) for k in (1, 2))
    x0, x1, y0, y1 = cx - HALF_M, cx + HALF_M, cy - HALF_M, cy + HALF_M
    return lon0 + x0 / e, lat0 + y0 / n, lon0 + x1 / e, lat0 + y1 / n, {"x0": x0, "x1": x1, "y0": y0, "y1": y1}


def dem(lon0: float, lat0: float, lon1: float, lat1: float) -> np.ndarray:
    """Heights, north row first, sized square in degrees as the service keeps pixels."""
    w = DEM_PX
    h = int(round(w * (lat1 - lat0) / (lon1 - lon0)))
    q = urllib.parse.urlencode({"bbox": f"{lon0},{lat0},{lon1},{lat1}", "bboxSR": 4326, "imageSR": 4326, "size": f"{w},{h}",
                                "format": "tiff", "pixelType": "F32", "interpolation": "RSP_BilinearInterpolation", "f": "json"})
    meta = json.loads(get(f"{DEM_SERVICE}/exportImage?{q}"))
    z = np.asarray(Image.open(io.BytesIO(get(meta["href"]))), np.float32)
    # Over the bay the service has no land: call it sea level.
    return np.where(np.isfinite(z) & (z > -100), z, 0.0)


def buildings(lon0: float, lat0: float, lon1: float, lat1: float, ext: dict, z: np.ndarray) -> list[dict]:
    """OSM footprints near the stretch's middle, in the local frame, with a height and a base."""
    lat_c, lon_c, n, e = frame()
    cx, cy = (ext["x0"] + ext["x1"]) / 2, (ext["y0"] + ext["y1"]) / 2
    s, w_, nn, ee = (lat_c + (cy - BUILDINGS_M) / n, lon_c + (cx - BUILDINGS_M) / e, lat_c + (cy + BUILDINGS_M) / n, lon_c + (cx + BUILDINGS_M) / e)
    query = f'[out:json][timeout:180];way["building"]({s},{w_},{nn},{ee});out geom;'
    data = json.loads(get(f"{OVERPASS}?{urllib.parse.urlencode({'data': query})}"))
    rows, cols = z.shape
    out = []
    for way in data["elements"]:
        geom = way.get("geometry", [])
        if len(geom) < 4:
            continue
        xy = np.array([((g["lon"] - lon_c) * e, (g["lat"] - lat_c) * n) for g in geom[:-1]])
        tags = way.get("tags", {})
        try:
            height = float(str(tags.get("height", "")).split()[0]) if "height" in tags else float(tags["building:levels"]) * STOREY_M
        except (KeyError, ValueError):
            height = DEFAULT_H
        c = xy.mean(0)
        col = int((c[0] - ext["x0"]) / (ext["x1"] - ext["x0"]) * (cols - 1))
        row = int((ext["y1"] - c[1]) / (ext["y1"] - ext["y0"]) * (rows - 1))
        out.append({"osm_way": way["id"], "outline": np.round(xy, 2).tolist(), "base": round(float(z[row, col]), 2), "height": round(height, 1)})
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    lon0, lat0, lon1, lat1, ext = square()
    z = dem(lon0, lat0, lon1, lat1)
    np.savez_compressed(OUT / "dem.npz", z=z, **ext)
    w = ORTHO_PX
    h = int(round(w * (lat1 - lat0) / (lon1 - lon0)))
    as_albedo(export(lon0, lat0, lon1, lat1, w, h)).save(OUT / "ortho.jpg", quality=86)
    blds = buildings(lon0, lat0, lon1, lat1, ext, z)
    (OUT / "far.json").write_text(json.dumps({"extent": ext, "buildings": blds}))
    # Check: the hills are there. The square's south edge takes in San Bruno Mountain, whose summit
    # is 402 m (https://en.wikipedia.org/wiki/San_Bruno_Mountain); a 19 m grid shaves its top a little.
    assert 380 < float(z.max()) < 410, f"highest ground {z.max():.0f} m: not San Bruno Mountain"
    print(f"wrote {OUT}: DEM {z.shape[1]} x {z.shape[0]} ({z.min():.0f} to {z.max():.0f} m), ortho {w} x {h}, {len(blds)} buildings")


if __name__ == "__main__":
    main()
