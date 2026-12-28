"""Fetch the aerial photo (orthoimagery) that textures the terrain beside the open stretch.

Run before pipeline/plan_above_ground.py (which uses it to tell tree crowns from roofs and cars):
  tools/lidar/.venv/bin/python pipeline/fetch_ortho.py

Source: the USGS National Map "NAIP Plus" image service, which serves USDA National Agriculture
Imagery Program and high-resolution orthoimagery, public domain.
https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPPlus/ImageServer

The centerline's local frame is linear in longitude and latitude, so a picture requested on a
longitude/latitude grid is already axis-aligned in that frame and needs no reprojection. It is
fetched in tiles of at most 4000 pixels (the service's limit) and stitched.

Writes data/above_ground/ortho/ortho.jpg and ortho.json (its extent in the local frame and
where it came from).
"""
from __future__ import annotations

import io
import json
import math
import ssl
import urllib.parse
import urllib.request
from pathlib import Path

import certifi
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SERVICE = "https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPPlus/ImageServer"
OUT = ROOT / "data" / "above_ground" / "ortho"
PIXEL_M = 0.3  # the service's finest pixel here
S_RANGE = (0.0, 1560.0)  # the stretch plan_above_ground.py models
PAD_M = 165.0  # its terrain reaches 150 m either side of the track
MAX_PX = 4000
UA = "rail-map-research/0.1 (personal non-commercial use)"
TLS = ssl.create_default_context(cafile=certifi.where())
Image.MAX_IMAGE_PIXELS = None


def frame() -> tuple[float, float, float, float]:
    """(lat0, lon0, metres per degree north, metres per degree east), as build_centerline.py."""
    o = json.loads((ROOT / "assets" / "sf" / "centerline.json").read_text())["origin"]
    a, f = 6378137.0, 1 / 298.257223563
    e2, s = f * (2 - f), math.sin(math.radians(o["lat"]))
    return (o["lat"], o["lon"], math.radians(a * (1 - e2) / (1 - e2 * s * s) ** 1.5),
            math.radians(a / math.sqrt(1 - e2 * s * s) * math.cos(math.radians(o["lat"]))))


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=180, context=TLS) as r:
        return r.read()


def export(lon0: float, lat0: float, lon1: float, lat1: float, w: int, h: int) -> Image.Image:
    """One tile. The service keeps pixels square in degrees and widens the box to fit, so the
    request is sized that way and the extent it reports back is checked against the request."""
    q = urllib.parse.urlencode({"bbox": f"{lon0},{lat0},{lon1},{lat1}", "bboxSR": 4326, "imageSR": 4326, "size": f"{w},{h}",
                                "format": "jpg", "compressionQuality": 92, "bandIds": "0,1,2", "interpolation": "RSP_BilinearInterpolation",
                                "f": "json"})
    meta = json.loads(get(f"{SERVICE}/exportImage?{q}"))
    e = meta["extent"]
    tol = 0.51 * (lon1 - lon0) / w
    assert all(abs(a - b) < tol for a, b in ((e["xmin"], lon0), (e["xmax"], lon1), (e["ymin"], lat0), (e["ymax"], lat1))), f"extent moved: {e}"
    return Image.open(io.BytesIO(get(meta["href"]))).convert("RGB")


def main() -> None:
    track = np.array(json.loads((ROOT / "assets" / "sf" / "centerline.json").read_text())["points"])
    near = track[(track[:, 0] >= S_RANGE[0]) & (track[:, 0] <= S_RANGE[1])]
    x0, x1 = near[:, 1].min() - PAD_M, near[:, 1].max() + PAD_M
    y0, y1 = near[:, 2].min() - PAD_M, near[:, 2].max() + PAD_M
    lat0, lon0, kn, ke = frame()
    deg = PIXEL_M / kn  # square pixels in degrees: PIXEL_M north-south, less east-west
    cols, rows = math.ceil((x1 - x0) / ke / deg), math.ceil((y1 - y0) / kn / deg)
    nx, ny = math.ceil(cols / MAX_PX), math.ceil(rows / MAX_PX)
    tw, th = math.ceil(cols / nx), math.ceil(rows / ny)
    lon_w, lat_n = lon0 + x0 / ke, lat0 + y1 / kn
    mosaic = Image.new("RGB", (tw * nx, th * ny))
    for j in range(ny):  # rows of tiles from the north edge down, as image rows run
        for i in range(nx):
            a, b = lon_w + i * tw * deg, lon_w + (i + 1) * tw * deg
            n1, n0 = lat_n - j * th * deg, lat_n - (j + 1) * th * deg
            mosaic.paste(export(a, n0, b, n1, tw, th), (i * tw, j * th))
            print(f"tile {i},{j}: {tw} x {th}", flush=True)
    lon_e, lat_s = lon_w + tw * nx * deg, lat_n - th * ny * deg
    OUT.mkdir(parents=True, exist_ok=True)
    mosaic.save(OUT / "ortho.jpg", quality=92)
    extent = {"x0": (lon_w - lon0) * ke, "x1": (lon_e - lon0) * ke, "y0": (lat_s - lat0) * kn, "y1": (lat_n - lat0) * kn,
              "source": SERVICE, "licence": "public domain (USGS, USDA FSA)", "service_copyright": "USGS, USDA, The National Map: Orthoimagery"}
    (OUT / "ortho.json").write_text(json.dumps(extent, indent=1))
    px = np.asarray(mosaic.resize((64, 64)), float)
    assert px.std() > 10, "the ortho photo came back blank"
    print(f"wrote {OUT / 'ortho.jpg'}: {mosaic.size[0]} x {mosaic.size[1]} px over {extent['x1'] - extent['x0']:.0f} x {extent['y1'] - extent['y0']:.0f} m")


if __name__ == "__main__":
    main()
