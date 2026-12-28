"""Shared inputs for the open-air scenery rebuild (the open_air_*.py steps): which stretches there
are, the tiles each is cut into, and the OpenStreetMap features beside the track.

The open air is rebuilt from the USGS 3DEP lidar point cloud, after the approach of
github.com/Aidenn8/berkeley-campus (pipeline/bake: lidar grids, roof fitting, crowns, lamp posts,
and a roof audit against the lidar). None of its code is used; these files are written fresh.

Bands of detail, finest beside the track, since far things are small on the screen:
  near  within NEAR_M of the track: lidar roofs of every class, rooftop units, trees, poles
  mid   NEAR_M to MID_M: one block per footprint at its lidar height, coloured from the aerial
  far   beyond MID_M: left to the far terrain (build_far_terrain.py, red_line_ground.py far),
        which the sim's haze fades out (config.js DAYLIGHT.hazeFarM)

Every stretch is measured along the Red Line's centerline (assets/sf/centerline_red.json): it
shares its frame and arclength with the San Francisco and West Oakland centerlines where the
routes run together, so one measure serves them all.

Sources:
  USGS 3DEP lidar as Entwine Point Tiles on AWS (public domain), project names from
    https://github.com/hobuinc/usgs-lidar/blob/master/boundaries/resources.geojson
  OpenStreetMap through the Overpass API (ODbL)
"""
from __future__ import annotations

import json
import math
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapely.ops

import build_centerline as bc
import red_line_ground as rg

OUT = bc.DATA / "open_air"
CACHE = OUT / "cache"
EPT_BASE = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public"
NEAR_M = 150.0  # full detail this close to the track
MID_M = 600.0  # simple massing out to here
LIDAR_PAD_M = 20.0  # the near lidar reaches this far past NEAR_M, so footprints on the edge are whole
TILE_M = 500.0  # tiles of track, as the Red Line's ground tiles (red_line_ground.TILE_M)
MERC_R = 6378137.0  # the EPT's web Mercator sphere (EPSG:3857)


@dataclass(frozen=True)
class Stretch:
    """An open-air stretch: arclength range on the Red Line centerline, the lidar projects that
    cover it (best first), and the route tag of its models (None: every route that runs there)."""
    name: str
    s0: float
    s1: float
    projects: tuple[str, ...]
    route: str | None


# Lidar projects found by testing the centerline against the USGS boundaries (resources.geojson).
# San Francisco: CA_SanFrancisco_1_B23 (flown 2023). West Oakland: CA_AlamedaCo_2_2021 alone. Its
# boundary file says CA_AlamedaCo_3_2021 covers it too, but the full-detail nodes held no points within
# 170 m of the track there (data/open_air/west_oakland_lidar.log), so it only adds coarse points that
# cannot be lined up. Berkeley (berkeley-campus pipeline/report.json) uses _3 with _2 over its gaps.
# San Mateo County: CA_CaliforniaGaps_3_B23.
STRETCHES = {s.name: s for s in (
    Stretch("glen_park", 0.0, 1480.0, ("CA_SanFrancisco_1_B23",), None),
    Stretch("west_oakland", 17457.0, 20068.0, ("CA_AlamedaCo_2_2021",), None),
    Stretch("red_south", -15648.0, -69.0, ("CA_SanFrancisco_1_B23", "CA_CaliforniaGaps_3_B23"), "red"),
    # CA_ContraCosta_1_2022 holds nothing near this track (data/open_air/red_north_nodes.log: 0 nodes); El Cerrito
    # and Richmond, s 35500 on, are in the 2018 survey after the North Bay fires (resources.geojson).
    Stretch("red_north", 20068.0, 42282.0, ("CA_AlamedaCo_3_2021", "CA_AlamedaCo_2_2021", "USGS_LPC_CA_NoCAL_Wildfires_B5b_2018"), "red"),
    # The Millbrae leg up to SFO's stub, measured along it: red_line_ground.Line puts it in front.
    Stretch("red_millbrae", -18579.88, -16173.88, ("CA_CaliforniaGaps_3_B23",), "red"),
)}


def stretch_dir(st: Stretch) -> Path:
    path = OUT / st.name
    path.mkdir(parents=True, exist_ok=True)
    return path


def open_ranges(line: rg.Line, st: Stretch) -> list[tuple[float, float]]:
    """The stretch's pieces of track not in a tunnel."""
    out = []
    for g in line.data["segments"]:
        a, b = max(g["s0"], st.s0), min(g["s1"], st.s1)
        if g["kind"] != "tunnel" and b > a:
            out.append((a, b))
    return out


def tiles(line: rg.Line, st: Stretch) -> list[tuple[float, float]]:
    """Tiles of TILE_M on the global grid of s, kept where open track is within MID_M (a tile
    wholly in a tunnel and far from any portal shows nothing)."""
    edges = np.arange(math.floor(st.s0 / TILE_M) * TILE_M, st.s1 + TILE_M, TILE_M)
    opened = open_ranges(line, st)
    out = []
    for a, b in zip(edges, edges[1:]):
        a, b = max(float(a), st.s0), min(float(b), st.s1)
        if b - a >= 1 and any(x < b + MID_M and y > a - MID_M for x, y in opened):
            out.append((a, b))
    return out


def tile_box(line: rg.Line, a: float, b: float, reach: float) -> tuple[float, float, float, float]:
    """Axis-aligned box (x0, y0, x1, y1) round the track from s a to b, reach metres out."""
    m = (line.s >= a - reach) & (line.s <= b + reach)
    lo, hi = line.xy[m].min(0) - reach, line.xy[m].max(0) + reach
    return float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])


def merc_to_local(line: rg.Line, mx: np.ndarray, my: np.ndarray) -> np.ndarray:
    """Web Mercator metres to the centerline's frame (x east, y north)."""
    lon = np.degrees(mx / MERC_R)
    lat = np.degrees(2 * np.arctan(np.exp(my / MERC_R)) - math.pi / 2)
    return line.frame.en(np.column_stack([lat, lon]))


def local_to_merc(line: rg.Line, xy: np.ndarray) -> np.ndarray:
    lon, lat = line.frame.lonlat(np.asarray(xy, float).reshape(-1, 2)).T
    return np.column_stack([MERC_R * np.radians(lon), MERC_R * np.log(np.tan(math.pi / 4 + np.radians(lat) / 2))])


# ------------------------------------------------------------------ OpenStreetMap

def osm(line: rg.Line, st: Stretch) -> dict:
    """Buildings within MID_M of the stretch's open track, and the street furniture, trees,
    fences and streets within NEAR_M, from one Overpass request per stretch (cached; Overpass
    answers 504 often, so it is retried as red_line_ground.retry does)."""
    pts = []
    for a, b in open_ranges(line, st):
        m = (line.s >= a) & (line.s <= b)
        pts.append(line.xy[m][::50])  # a point every 100 m
        pts.append(line.xy[m][-1:])
    lonlat = line.frame.lonlat(np.vstack(pts))
    path_ll = ",".join(f"{la:.6f},{lo:.6f}" for lo, la in lonlat)
    near = f"around:{NEAR_M + 30:.0f},{path_ll}"
    query = (f'[out:json][timeout:900];('
             f'way["building"](around:{MID_M + 40:.0f},{path_ll});'
             f'relation["building"](around:{MID_M + 40:.0f},{path_ll});'
             f'way["highway"]({near});'
             f'node["natural"="tree"]({near});'
             f'node["highway"="street_lamp"]({near});'
             f'node["power"~"pole|tower"]({near});'
             f'way["barrier"~"fence|wall"]({near});'
             f');out geom;')
    path = rg.retry(lambda: bc.fetch(bc.OVERPASS_URL, CACHE / f"osm_{st.name}.json",
                                     post=urllib.parse.urlencode({"data": query}).encode(), timeout=1200))
    return json.loads(path.read_text())


WORK_LANDUSE = "industrial|railway|port|commercial|retail"  # commercial and retail: shop rows


def work_areas(line: rg.Line, st: Stretch, only: str | tuple[str, ...] | None = None) -> list[np.ndarray]:
    """Outlines of OSM industrial, railway and port land within MID_M of the stretch's open track (closed
    ways, and the closed outer rings of relations), from one cached Overpass request. Untagged
    buildings standing on such land are warehouses, sheds and tanks (open_air_plan.works). only picks
    one landuse value."""
    pts = []
    for a, b in open_ranges(line, st):
        m = (line.s >= a) & (line.s <= b)
        pts.append(line.xy[m][::50])
        pts.append(line.xy[m][-1:])
    lonlat = line.frame.lonlat(np.vstack(pts))
    path_ll = ",".join(f"{la:.6f},{lo:.6f}" for lo, la in lonlat)
    query = (f'[out:json][timeout:600];(way["landuse"~"^({WORK_LANDUSE})$"](around:{MID_M + 40:.0f},{path_ll});'
             f'relation["landuse"~"^({WORK_LANDUSE})$"](around:{MID_M + 40:.0f},{path_ll}););out geom;')
    path = rg.retry(lambda: bc.fetch(bc.OVERPASS_URL, CACHE / f"landuse2_{st.name}.json",
                                     post=urllib.parse.urlencode({"data": query}).encode(), timeout=900))
    rings = []
    for e in json.loads(path.read_text())["elements"]:
        if only and e.get("tags", {}).get("landuse") not in ((only,) if isinstance(only, str) else only):
            continue
        geoms = [e.get("geometry", [])] if e["type"] == "way" else [m.get("geometry", []) for m in e.get("members", []) if m.get("role") == "outer"]
        rings += [way_xy(line, g[:-1]) for g in geoms if len(g) >= 4 and g[0] == g[-1]]
    return rings


def way_xy(line: rg.Line, geom: list[dict]) -> np.ndarray:
    return line.frame.en([(g["lat"], g["lon"]) for g in geom]).reshape(-1, 2)


def outer_rings(rel: dict) -> list[list[dict]]:
    """A relation's closed outer rings, its open outer pieces joined end to end. SFO's International
    Terminal Main Hall, Terminal 1 and Domestic Garage are each drawn from open pieces, and keeping only
    the members that closed on their own left all three out."""
    lines = [[(p["lon"], p["lat"]) for p in m["geometry"]] for m in rel.get("members", [])
             if m.get("role") == "outer" and len(m.get("geometry", [])) >= 2]
    rings = shapely.ops.polygonize(shapely.ops.linemerge(lines)) if lines else []
    return [[{"lon": x, "lat": y} for x, y in poly.exterior.coords] for poly in getattr(rings, "geoms", rings)]


def footprints(line: rg.Line, data: dict) -> list[dict]:
    """Closed building ways and the outer rings of building relations: {id, tags, ring (n, 2)}."""
    out = []
    for e in data["elements"]:
        tags = e.get("tags", {})
        if "building" not in tags or tags.get("building") in ("no", "roof", "construction", "ruins"):
            continue
        if tags.get("location") == "underground" or tags.get("layer", "0").lstrip("-").isdigit() and int(tags.get("layer", "0")) < 0:
            continue
        rings = []
        if e["type"] == "way" and len(e.get("geometry", [])) >= 4:
            rings = [e["geometry"]]
        elif e["type"] == "relation":
            rings = outer_rings(e)
        for k, g in enumerate(rings):
            out.append({"id": f"{e['type'][0]}{e['id']}" + (f"_{k}" if k else ""), "tags": tags, "ring": way_xy(line, g[:-1])})
    return out


def write_sources() -> Path:
    """data/open_air/sources.csv: every lidar survey the stretches read, for pipeline/build_credits.py."""
    import csv
    path = OUT / "sources.csv"
    OUT.mkdir(parents=True, exist_ok=True)
    surveys = sorted({name for st in STRETCHES.values() for name in st.projects})
    with open(path, "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["kind", "file", "page_url", "file_url", "author", "licence", "use"])
        for name in surveys:
            url = f"{EPT_BASE}/{name}/ept.json"
            where = ", ".join(st.name for st in STRETCHES.values() if name in st.projects)
            out.writerow(["lidar", "", url, url, f"USGS 3D Elevation Program, {name}", "public domain",
                          f"ground, walls, roofs, tree crowns and building heights of the open air ({where})"])
    return path


if __name__ == "__main__":
    print("wrote", write_sources())
    line = rg.Line()
    xy = line.xy[1000:1003]
    back = merc_to_local(line, *local_to_merc(line, xy).T)
    assert np.abs(back - xy).max() < 1e-3, "web Mercator round trip"
    for st in STRETCHES.values():
        print(st.name, tiles(line, st)[:3], "...")
    print("open_air_data checks pass")
