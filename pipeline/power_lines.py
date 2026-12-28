"""Plan the 115 kV power lines beside the Millbrae leg and the SFO junction: where each tower stands, how tall
it is and which towers its wires run to. blender/build_power_lines.py builds them.

    tools/lidar/.venv/bin/python pipeline/power_lines.py

Reads data/osm/peninsula_power.json [OSM, ODbL], an Overpass answer with every power=tower node and power=line way within
600 m of the track from s -18500 to -14000, and the lidar grids of pipeline/open_air_data.py [LIDAR] for the ground under
each tower and its top. A tower the lidar does not show is left out, with the wires to it.
Writes data/open_air/power_lines.json.
"""
from __future__ import annotations

import json

import numpy as np

import open_air_data as oa
import red_line_ground as rg

SOURCE = oa.bc.DATA / "osm" / "peninsula_power.json"
PLAN = oa.OUT / "power_lines.json"
VOLTS = "115000"
REACH_M = 420.0  # from the track; farther ones stand behind the freeway's trees
S_RANGE = (-18100.0, -13700.0)  # south of it the track is in the box to Millbrae
TOP_WITHIN_M = 3.0  # a tower's top lies this close to its mapped middle
HEIGHTS_M = (18.0, 50.0)  # what a tower of these lines can measure


class Lidar:
    """The ground and the tops, from whichever grid covers a place."""

    def __init__(self) -> None:
        self.grids = []
        for stretch in ("red_millbrae", "red_south"):
            for path in sorted((oa.OUT / stretch).glob("lidar_s-1[4-8]*.npz")):
                z = np.load(path)
                self.grids.append((z["mid_box"], float(z["cells"][1]), z["mid_dtm"], z["mid_dsm"]))

    def tower(self, x: float, y: float) -> tuple[float, float] | None:
        """(ground, height) of what stands at a place, the tallest any grid shows."""
        found = []
        for box, cell, ground, top in self.grids:
            col, row, r = int((x - box[0]) / cell), int((y - box[1]) / cell), int(TOP_WITHIN_M / cell)
            if not (r <= col < ground.shape[1] - r and r <= row < ground.shape[0] - r):
                continue
            around = (slice(row - r, row + r + 1), slice(col - r, col + r + 1))
            if np.isfinite(ground[around]).any() and np.isfinite(top[around]).any():
                low = float(np.nanmedian(ground[around]))
                found.append((low, float(np.nanmax(top[around])) - low))
        return max(found, key=lambda f: f[1]) if found else None


def plan(line: rg.Line, data: dict, lidar: Lidar) -> dict:
    nodes = {e["id"] for e in data["elements"] if e["type"] == "node"}
    places, spans = {}, set()
    for way in data["elements"]:
        tags = way.get("tags", {})
        if way["type"] != "way" or tags.get("power") != "line" or tags.get("voltage") != VOLTS:
            continue
        for node, (x, y) in zip(way["nodes"], oa.way_xy(line, way["geometry"])):
            places[node] = (float(x), float(y))
        spans |= {tuple(sorted(pair)) for pair in zip(way["nodes"], way["nodes"][1:])}
    towers = {}
    for node, (x, y) in places.items():
        s, left, *_ = line.measure(np.array([[x, y]]))
        seen = lidar.tower(x, y) if node in nodes and abs(left[0]) < REACH_M and S_RANGE[0] < s[0] < S_RANGE[1] else None
        if seen and HEIGHTS_M[0] <= seen[1] <= HEIGHTS_M[1]:
            towers[node] = {"x": round(x, 2), "y": round(y, 2), "ground": round(seen[0], 2), "height": round(seen[1], 1),
                            "s": round(float(s[0]), 1), "l": round(float(left[0]), 1)}
    order = sorted(towers, key=lambda n: towers[n]["s"])
    at = {node: k for k, node in enumerate(order)}
    return {"towers": [{"id": n, **towers[n]} for n in order],
            "spans": sorted([at[a], at[b]] for a, b in spans if a in at and b in at)}


def main() -> None:
    made = plan(rg.Line(), json.loads(SOURCE.read_text()), Lidar())
    assert made["towers"] and all(a != b for a, b in made["spans"])
    PLAN.write_text(json.dumps(made, indent=1) + "\n")
    print(f"{len(made['towers'])} towers, {len(made['spans'])} spans: {PLAN}")


if __name__ == "__main__":
    main()
