"""Measure the ground and the buildings beside the track from the Oakland portal to past West
Oakland, for blender/build_west_oakland.py.

    uv run --with numpy pipeline/west_oakland_surroundings.py

Reads  assets/sf/centerline_west_oakland.json (track and its local frame)
Writes data/stations/west_oakland/surroundings.json:
  ground     a grid of bare-earth heights (NAVD 88 metres) every GRID_M metres, REACH_M either side
             of the track from S_FROM on, from the USGS 3DEP elevation service (public domain),
             cached per point in data/elevation/3dep_samples.json as build_centerline.py does
  buildings  OpenStreetMap building footprints within REACH_M of the track (local x east, y north),
             with a height: the height tag, else building:levels x 3.2 m, else 7 m (ASSUMED,
             two storeys, the usual West Oakland house or warehouse); OpenStreetMap, ODbL
All in the centerline's frame: x east, y north, metres.
"""
import json
import sys
import urllib.parse
from pathlib import Path

import numpy as np

sys.argv = [sys.argv[0], "--route", "west-oakland"]  # build_centerline reads its route from the command line
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_centerline as bc  # noqa: E402

OUT = bc.ROOT / "data" / "stations" / "west_oakland" / "surroundings.json"
S_FROM = 17600.0      # a little before the Oakland portal
REACH_M = 220.0       # what can be seen from the aerial track, roughly
GRID_M = 20.0
LEVEL_M, DEFAULT_HEIGHT_M = 3.2, 7.0


def track() -> tuple[bc.Frame, np.ndarray, np.ndarray]:
    data = json.loads(bc.OUT.read_text())
    pts = np.array(data["points"])
    keep = pts[:, 0] >= S_FROM
    return bc.Frame(data["origin"]["lat"], data["origin"]["lon"]), pts[keep, 0], pts[keep, 1:3]


def ground_grid(frame: bc.Frame, en: np.ndarray) -> dict:
    lo, hi = en.min(0) - REACH_M, en.max(0) + REACH_M
    xs, ys = np.arange(lo[0], hi[0] + GRID_M, GRID_M), np.arange(lo[1], hi[1] + GRID_M, GRID_M)
    gx, gy = np.meshgrid(xs, ys)
    cells = np.column_stack([gx.ravel(), gy.ravel()])
    # only cells near the track: the far corners of the bounding box are never seen
    near = np.array([np.hypot(*(en[::10] - c).T).min() < REACH_M + GRID_M for c in cells])
    z = np.full(len(cells), np.nan)
    z[near] = bc.dem_elevations([tuple(p) for p in frame.lonlat(cells[near])])
    return {"x0": float(xs[0]), "y0": float(ys[0]), "step": GRID_M, "nx": len(xs), "ny": len(ys),
            "z": [None if np.isnan(v) else round(float(v), 2) for v in z]}


def building_height(tags: dict) -> float:
    for key, scale in (("height", 1.0), ("building:levels", LEVEL_M)):
        try:
            return float(tags[key].split()[0]) * scale
        except (KeyError, ValueError):
            continue
    return DEFAULT_HEIGHT_M


def buildings(frame: bc.Frame, en: np.ndarray) -> list[dict]:
    ll = frame.lonlat(np.vstack([en.min(0) - REACH_M, en.max(0) + REACH_M]))
    bbox = f"{ll[0, 1]:.5f},{ll[0, 0]:.5f},{ll[1, 1]:.5f},{ll[1, 0]:.5f}"
    query = f"[out:json][timeout:90][bbox:{bbox}];way[building];out body;>;out skel qt;"
    path = bc.fetch(bc.OVERPASS_URL, bc.DATA / "osm" / "west_oakland_buildings.json", post=urllib.parse.urlencode({"data": query}).encode())
    raw = json.loads(path.read_text())
    nodes = {e["id"]: (e["lat"], e["lon"]) for e in raw["elements"] if e["type"] == "node"}
    out = []
    for w in (e for e in raw["elements"] if e["type"] == "way" and "tags" in e):
        if not all(n in nodes for n in w["nodes"]):
            continue
        xy = frame.en([nodes[n] for n in w["nodes"]])
        if np.hypot(*(en[::10, None, :] - xy[None]).transpose(2, 0, 1)).min() > REACH_M:
            continue
        out.append({"osm_id": w["id"], "height_m": round(building_height(w["tags"]), 1),
                    "height_source": "osm" if {"height", "building:levels"} & set(w["tags"]) else "assumed",
                    "footprint": [[round(float(x), 2), round(float(y), 2)] for x, y in xy[:-1]]})
    return out


def main() -> None:
    frame, s, en = track()
    doc = {"what": __doc__.split("\n\n")[0], "s_from": S_FROM, "reach_m": REACH_M,
           "sources": {"ground": "USGS 3DEP ImageServer getSamples, public domain, " + bc.DEM_URL,
                       "buildings": "OpenStreetMap contributors, ODbL, via " + bc.OVERPASS_URL},
           "ground": ground_grid(frame, en), "buildings": buildings(frame, en)}
    known = [v for v in doc["ground"]["z"] if v is not None]
    assert len(known) > 100 and -5 < min(known) and max(known) < 60, "ground heights are implausible for West Oakland"
    assert len(doc["buildings"]) > 20, "too few buildings: the OpenStreetMap query went wrong"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc))
    print(f"wrote {OUT}: {len(known)} ground points ({min(known):.1f} to {max(known):.1f} m), {len(doc['buildings'])} buildings, "
          f"{sum(b['height_source'] == 'osm' for b in doc['buildings'])} with an OSM height")


if __name__ == "__main__":
    main()
