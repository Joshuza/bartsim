"""Where each landmark stands: its outline, its ground, its height and how far it is from the track.

The landmark builders (blender/landmarks_west.py and landmarks_east.py) need these numbers, and Blender's own
Python cannot read the footprint file, so this script writes them out first. Each side keeps a short list of
what it wants, blender/landmark_wants_<side>.json:

  {"transamerica": {"name": "Transamerica Pyramid", "at": [37.7952, -122.4028]},     the building at this spot
   "millbrae_garage": {"name": "...", "at": [[37.6, -122.38], [37.6, -122.39]]},     several buildings, one model
   "downtown": {"around": [37.79, -122.40, 1500, 60]},      everything within 1500 m that is over 60 m tall
   "salesforce": {"osm": [452348290]},                                               or by OpenStreetMap way id
   "sutro": {"at": [37.7552, -122.4528], "outline": false}}                          no building there to replace
"ground" sets the ground's height by hand, for a bridge over water. "slope": 150 also writes the heights of the
distant ground the sim draws, every 10 m out to 150 m each way, for something that lies on a hillside.

Coordinates out are the sim's own: x metres east, y metres north of the line's origin, z metres above sea level.

Sources: outlines and heights from Overture Maps buildings (ODbL; OpenStreetMap, Microsoft and Esri outlines
together), fetched by pipeline/far_city.py. Lidar heights from the open-air stretches' USGS 3DEP grids, where the
building stands within their reach (about 600 m of open track). The ground is the lidar's where there is any, or
else the USGS point elevation service's (epqs.nationalmap.gov, asked once and kept in data/landmarks/ground.json).
The distant ground the sim draws is no use here: it is sunk along the line, 30 m or more above the tunnels.

  uv run --no-project --with duckdb --with numpy --with scipy --with shapely --with pillow \\
      python pipeline/landmark_sites.py west        (or east; --near 37.79,-122.40,300 lists what stands there)
Writes data/landmarks/sites_<side>.json
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

import numpy as np
import shapely
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import far_city as fc  # noqa: E402

OUT = ROOT / "data" / "landmarks"
LIDAR = ROOT / "data" / "open_air"
GROUND = OUT / "ground.json"
ASK_TRIES = 4  # times to ask the height service for one point
ASK_WAIT_S = 5.0  # wait this much longer after each failed try
NO_HEIGHT = -1e5  # its answer where it has no height (-1000000)
SAME_SPOT_M = 25.0  # a spot just outside an outline still means that building


def scale() -> tuple[float, float]:
    """Metres per degree east and north at the line's origin (as far_city.rectangles, WGS84)."""
    a, f = 6378137.0, 1 / 298.257223563
    e2, sn = f * (2 - f), math.sin(math.radians(fc.ORIGIN[0]))
    per_n = math.radians(a * (1 - e2) / (1 - e2 * sn * sn) ** 1.5)
    return math.radians(a / math.sqrt(1 - e2 * sn * sn) * math.cos(math.radians(fc.ORIGIN[0]))), per_n


def local(lat: float, lon: float) -> tuple[float, float]:
    per_e, per_n = scale()
    return (lon - fc.ORIGIN[1]) * per_e, (lat - fc.ORIGIN[0]) * per_n


@cache
def footprints() -> dict:
    import duckdb  # noqa: PLC0415
    rows = duckdb.sql(f"select height, num_floors, class, wkb, records from '{fc.OUT / 'buildings.parquet'}'").fetchnumpy()
    geo = shapely.from_wkb([bytes(b) for b in rows["wkb"]])
    per = scale()
    geo = shapely.transform(geo, lambda p: (p - (fc.ORIGIN[1], fc.ORIGIN[0])) * per)
    osm = []
    for r in rows["records"]:
        names = [str(n).split("@")[0] for n in (r if r is not None else [])]
        osm.append(next((n for n in names if n[:1] in "wr" and n[1:].isdigit()), None))
    return {"geo": geo, "tree": shapely.STRtree(geo), "osm": np.array(osm, object),
            "h": np.ma.filled(rows["height"], np.nan).astype(float), "floors": np.ma.filled(rows["num_floors"].astype(float), np.nan)}


def find(want: dict) -> list[int]:
    """Row numbers of the footprints a want names."""
    f = footprints()
    if "around" in want:  # every tall building round a spot, but for those that are landmarks themselves
        lat, lon, radius, least = want["around"]
        near = f["tree"].query(shapely.Point(local(lat, lon)), predicate="dwithin", distance=radius)
        return [int(i) for i in near if f["h"][i] >= least and f["osm"][i] not in want.get("but", ())]
    if "osm" in want:
        names = {f"w{n}" if isinstance(n, int) else n for n in want["osm"]}
        if missing := names - set(f["osm"]):
            print(f"  no footprint for {', '.join(sorted(missing))}")
        return [int(i) for i in np.nonzero(np.isin(f["osm"], list(names)))[0]]
    spots = want["at"] if isinstance(want["at"][0], list) else [want["at"]]
    out = []
    for spot in spots:
        p = shapely.Point(local(*spot))
        near = f["tree"].query(p, predicate="dwithin", distance=SAME_SPOT_M)
        if not len(near):
            print(f"  no building within {SAME_SPOT_M:.0f} m of {spot}")
            continue
        d = shapely.distance(f["geo"][near], p)
        inside = near[d == 0]
        out.append(int(max(inside, key=lambda i: f["geo"][i].area) if len(inside) else near[d.argmin()]))
    return list(dict.fromkeys(out))


@cache
def grids() -> list[dict]:
    out = []
    for path in sorted(LIDAR.glob("*/lidar_s*.npz")):
        z = np.load(path)
        out.append({"box": z["mid_box"], "path": path, "cell": float(z["cells"][1])})
    return out


@cache
def grid(path: Path) -> tuple[np.ndarray, np.ndarray]:
    z = np.load(path)
    return z["mid_dsm"], z["mid_dtm"]


def lidar(shape) -> dict | None:
    """Roof and ground heights inside an outline: the median roof, its highest 2 percent, and the ground beside it."""
    x0, y0, x1, y1 = shape.bounds
    for g in grids():
        a, b, c, d = g["box"]
        if not (a <= x0 and b <= y0 and c >= x1 and d >= y1):
            continue
        dsm, dtm = grid(g["path"])
        n = g["cell"]
        xs, ys = np.arange(x0, x1, n), np.arange(y0, y1, n)
        gx, gy = np.meshgrid(xs, ys)
        on = shapely.contains_xy(shape, gx, gy)
        i, j = rows_of(gy[on], g), ((gx[on] - a) / n).astype(int)
        top, low = dsm[i, j], dtm[i, j]
        top = top[np.isfinite(top)]
        if len(top) < 20:
            continue
        return {"roof": round(float(np.median(top)), 1), "top": round(float(np.percentile(top, 98)), 1),
                "ground": round(float(np.nanpercentile(low, 10)), 1), "from": g["path"].parent.name + "/" + g["path"].stem}
    return None


def rows_of(y: np.ndarray, g: dict) -> np.ndarray:
    """The grid row of each y; row 0 is the box's south edge (pipeline/open_air_lidar.py)."""
    return ((y - g["box"][1]) / g["cell"]).astype(int)


@cache
def line() -> tuple[cKDTree, np.ndarray, np.ndarray]:
    pts, is_open = fc.tracks()
    open_pts = pts[is_open]
    return cKDTree(open_pts[:, 1:3]), open_pts, pts


def bare_ground(spots: list[tuple[float, float]]) -> list[float]:
    """Height of the bare ground at each (x, y), in metres above sea level."""
    kept = json.loads(GROUND.read_text()) if GROUND.is_file() else {}
    per_e, per_n = scale()
    names = [f"{y / per_n + fc.ORIGIN[0]:.5f},{x / per_e + fc.ORIGIN[1]:.5f}" for x, y in spots]

    def ask(name: str) -> tuple[str, float | None]:
        lat, lon = name.split(",")
        url = f"https://epqs.nationalmap.gov/v1/json?x={lon}&y={lat}&wkid=4326&units=Meters"
        for attempt in range(ASK_TRIES):  # it sometimes answers with an error page, or no height (-1000000)
            got = subprocess.run(["curl", "-sf", "--retry", "4", "--max-time", "40", url], capture_output=True).stdout
            try:
                value = float(json.loads(got)["value"])
                if value > NO_HEIGHT:
                    return name, round(value, 1)
            except (ValueError, KeyError, TypeError):
                pass
            if attempt + 1 < ASK_TRIES:
                time.sleep(ASK_WAIT_S * (attempt + 1))
        return name, None

    with ThreadPoolExecutor(6) as pool:
        answers = dict(pool.map(ask, sorted(set(names) - set(kept))))
    kept |= {name: value for name, value in answers.items() if value is not None}
    GROUND.write_text(json.dumps(kept, indent=0, sort_keys=True) + "\n")  # keep what came, so a rerun asks only for the rest
    if missing := [name for name, value in answers.items() if value is None]:
        sys.exit(f"The USGS height service gave no height for {len(missing)} point(s) (lat,lon) after {ASK_TRIES} tries: "
                 f"{'; '.join(missing)}. The heights it did give are kept in {GROUND}; run the script again later.")
    return [kept[n] for n in names]


def site(key: str, want: dict) -> dict:
    f = footprints()
    rows = find(want) if want.get("outline", True) else []
    if rows:
        x, y = shapely.centroid(shapely.union_all(f["geo"][rows])).coords[0]
    else:
        x, y = local(*(want["at"][0] if isinstance(want["at"][0], list) else want["at"]))
    tree, open_pts, _ = line()
    d, i = tree.query((x, y))
    parts = []
    for r in rows:
        g = f["geo"][r]
        polys = [p for p in getattr(g, "geoms", [g])]
        for p in polys:
            parts.append({"osm": f["osm"][r], "outline": [[round(a, 2), round(b, 2)] for a, b in p.exterior.coords[:-1]],
                          "holes": [[[round(a, 2), round(b, 2)] for a, b in h.coords[:-1]] for h in p.interiors],
                          "height": None if np.isnan(f["h"][r]) else round(float(f["h"][r]), 1),
                          "floors": None if np.isnan(f["floors"][r]) else int(f["floors"][r]),
                          "area": round(p.area, 0), "lidar": lidar(p)})
    for p, g in zip(parts, bare_ground([tuple(np.mean(p["outline"], axis=0)) for p in parts])):
        p["ground"] = p["lidar"]["ground"] if p["lidar"] else g
    z = want["ground"] if "ground" in want else min(p["ground"] for p in parts) if parts else bare_ground([(x, y)])[0]
    slope = None
    if "slope" in want:
        steps = np.arange(-want["slope"], want["slope"] + 1, 10.0)
        gx, gy = np.meshgrid(steps, steps)
        drawn = fc.Surface()(np.column_stack([gx.ravel() + x, gy.ravel() + y])).reshape(gx.shape)
        slope = {"steps": steps.tolist(), "z": np.round(drawn, 2).tolist()}  # a row for each y
    return {"name": want.get("name", key), "slope": slope, "at": [round(x, 2), round(y, 2)], "ground": z,
            "from_track_m": round(float(d)), "nearest_s": round(float(open_pts[i, 0])), "parts": parts}


def list_near(spec: str) -> None:
    lat, lon, r = (float(v) for v in spec.split(","))
    f = footprints()
    p = shapely.Point(local(lat, lon))
    for i in sorted(f["tree"].query(p, predicate="dwithin", distance=r), key=lambda i: -f["geo"][i].area)[:40]:
        c = f["geo"][i].centroid
        per_e, per_n = scale()
        print(f["osm"][i], f"h {f['h'][i]:.0f} floors {f['floors'][i]:.0f} area {f['geo'][i].area:.0f}",
              f"at {c.y / per_n + fc.ORIGIN[0]:.5f},{c.x / per_e + fc.ORIGIN[1]:.5f}", lidar(f["geo"][i]) or "")


def main() -> None:
    if sys.argv[1] == "--near":
        return list_near(sys.argv[2])
    side = sys.argv[1]
    wants = json.loads((ROOT / "blender" / f"landmark_wants_{side}.json").read_text())
    own = [footprints()["osm"][i] for w in wants.values() if w.get("outline", True) and "around" not in w for i in find(w)]
    wants = {key: {**w, "but": own + w.get("but", [])} if "around" in w else w for key, w in wants.items()}
    sites = {key: site(key, want) for key, want in wants.items()}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"sites_{side}.json").write_text(json.dumps(sites, indent=1) + "\n")
    for key, s in sites.items():
        tall = [p["height"] for p in s["parts"]]
        print(f"{key:24s} {len(s['parts'])} outlines, heights {tall}, lidar {[p['lidar'] and p['lidar']['top'] for p in s['parts']]}, "
              f"ground {s['ground']}, {s['from_track_m']} m from open track at s {s['nearest_s']}")


if __name__ == "__main__":
    main()
