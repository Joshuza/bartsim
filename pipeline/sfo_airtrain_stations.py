"""Where SFO's AirTrain stations stand, for blender/landmarks_west_airtrain.py.

A station hangs on the guideway that pipeline/sfo_airtrain.py lays out: its floor and its roof are written as heights
over the lane beside it, read from data/open_air/sfo/airtrain.json. So when the guideway goes up or down with our BART
rail (sunk() there), run this and the Blender script again and the stations follow.

Not in here: the BART station's platform, which is part of the station model (blender/build_station_sfo_outside.py), the
two International Terminal platforms, which lie under the terminal's own roof, and Long Term Parking, 700 m past the end
of our guideway.

Sources: platforms from OpenStreetMap (data/open_air/cache/osm_sfo.json), their roofs from the USGS 3DEP lidar (the
returns over each platform, 2026-12-15: the number in ROOF_OVER_LANE_M is that roof less the lane beside it).

  tools/lidar/.venv/bin/python pipeline/sfo_airtrain_stations.py
Writes data/landmarks/sites_airtrain.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

import open_air_data as oa
import red_line_ground as rg
import sfo_airport as sfo

ROOT = Path(__file__).resolve().parent.parent
GUIDEWAY, OUT = ROOT / "data/open_air/sfo/airtrain.json", ROOT / "data/landmarks/sites_airtrain.json"
NEAR_LANE_M = 9.0  # a lane closer to the platform's middle than this serves it
EDGE_M = 1.65  # the platform ends this far from the middle of a lane; a car is 2.8 m wide

# name: OSM platform, the middle of the highest roof over the lane [LIDAR], the roof's kind and its two edges left and
# right of the platform's middle (None: 1 m past the platform), the OSM blocks it replaces
STATIONS = {
    "sfo_airtrain_terminals": {
        "Terminal 1": (298580344, 7.4, "arch", [220838192]),
        "Terminal 2": (298580341, 7.3, "arch", [220838186]),
        "Terminal 3": (298580343, 7.4, "arch", [220838193]),
    },
    "sfo_airtrain_hyatt": {
        "Garage A": (700740483, 9.0, "flat", []),
        "Grand Hyatt": (735035447, 7.6, "flat", [735035447, 735435838]),
    },
    "sfo_airtrain_west_field": {
        "West Field Road, to the terminals": (700740487, 5.4, "arch", [388618179]),
        "West Field Road, to Rental Car Center": (700740486, 5.4, "arch", [388618178]),
    },
    "sfo_airtrain_rental": {
        "Rental Car Center": (537360980, 5.1, "arch", [537360980]),
    },
}
NAMES = {"sfo_airtrain_terminals": "SFO AirTrain, Terminals 1 to 3", "sfo_airtrain_hyatt": "SFO AirTrain, Garage A and Grand Hyatt",
         "sfo_airtrain_west_field": "SFO AirTrain, West Field Road", "sfo_airtrain_rental": "SFO AirTrain, Rental Car Center"}
GROUND_M = 3.0  # [LIDAR] the streets under all of them lie at 2.8 to 3.2 m


def outlines(line: rg.Line) -> dict[int, np.ndarray]:
    """Every wanted OSM outline in the sim's metres. The Rental Car Center's roof is in no stretch's cache, so its six
    corners are from the footprint file (way 537360980, pipeline/landmark_sites.py)."""
    ways = {e["id"]: oa.way_xy(line, e["geometry"]) for e in json.loads(sfo.CACHE.read_text())["elements"] if e["type"] == "way" and len(e.get("geometry") or []) > 3}
    middle = np.array([2994.98, -12065.67])
    ways[537360980] = middle + [(-3.1, 22.8), (-7.8, 22.2), (-2.0, -23.4), (2.8, -22.8), (7.9, -22.2), (2.0, 23.4)]
    return {k: np.array(v)[:-1] if np.allclose(v[0], v[-1]) else np.array(v) for k, v in ways.items()}


def along(ring: np.ndarray) -> tuple[np.ndarray, np.ndarray, float, float]:
    """The platform's middle, its direction, its length and its width."""
    d = np.roll(ring, -1, axis=0) - ring
    u = d[np.hypot(*d.T).argmax()]
    u = u / np.hypot(*u)
    v = np.array([-u[1], u[0]])
    a, b = ring @ u, ring @ v
    return u * (a.max() + a.min()) / 2 + v * (b.max() + b.min()) / 2, u, float(np.ptp(a)), float(np.ptp(b))


def station(name: str, ring: np.ndarray, roof: float, kind: str, lanes: list[np.ndarray]) -> dict:
    middle, u, long, wide = along(ring)
    v = np.array([-u[1], u[0]])
    sides, heights = {}, []
    for lane in lanes:
        on = (np.abs((lane[:, :2] - middle) @ u) < long / 2 + 12) & (np.abs((lane[:, :2] - middle) @ v) < NEAR_LANE_M)
        p = lane[on]
        if len(p) < 4:
            continue
        off = float(np.median((p[:, :2] - middle) @ v))
        if abs(off) < abs(sides.get(off > 0, 99)):
            sides[off > 0] = off
            heights.append(float(np.median(p[:, 2])))
    assert heights, f"{name}: no lane beside it"
    left, right = (sides[True] - EDGE_M if True in sides else wide / 2), (sides[False] + EDGE_M if False in sides else -wide / 2)
    return {"name": name, "middle": middle.round(2).tolist(), "along": u.round(5).tolist(), "long": round(long, 1), "left": round(left, 2), "right": round(right, 2),
            "lanes": [k in sides for k in (True, False)], "lane_z": round(float(np.median(heights)), 2), "roof": roof, "kind": kind}


def main(guideway: Path = GUIDEWAY, out_file: Path = OUT) -> None:
    line = rg.Line()
    ways, lanes = outlines(line), [np.array(w["xyz"]) for w in json.loads(guideway.read_text())["lanes"]]
    out = {}
    for key, group in STATIONS.items():
        rows = [station(name, ways[osm], roof, kind, lanes) for name, (osm, roof, kind, _) in group.items()]
        at = np.mean([r["middle"] for r in rows], axis=0).round(2).tolist()
        parts = [{"osm": f"w{b}", "outline": ways[b].round(2).tolist(), "holes": [], "area": 0} for *_, blocks in group.values() for b in blocks]
        out[key] = {"name": NAMES[key], "at": at, "ground": GROUND_M, "parts": parts, "stations": rows}
        for r in rows:
            print(f"{r['name']:40s} {r['long']} m, {r['right']} to {r['left']}, lane at {r['lane_z']}, lanes left/right {r['lanes']}")
            assert 4 < r["left"] - r["right"] < 14, "a platform is 4 to 14 m wide"
    out_file.write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
