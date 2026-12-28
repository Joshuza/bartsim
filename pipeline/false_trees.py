"""Planned trees that are no trees: a power line, a roof's edge or a shipping container that the lidar pass read as leaves.

pipeline/open_air_plan.py takes every high spot outside a mapped building for a treetop. Wires, the last metre of a roof and the
containers of the Oakland yards are high spots too, and came out as rows of slim trees up to 43 m tall. A man-made edge shows itself
in the lidar: a line through the spot, 8 m each way, keeps to one slope within a few centimetres. Leaves never do.

Reads   data/open_air/<stretch>/plan_s*.json and lidar_s*.npz (USGS 3DEP heights in 0.5 m cells)
Writes  blender/false_trees.json, which blender/build_open_air.py leaves out of its tiles
Run it again after open_air_plan.py:  tools/lidar/.venv/bin/python pipeline/false_trees.py
"""
from __future__ import annotations

import json
import math
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PLANS = ROOT / "data/open_air"
OUT = ROOT / "blender/false_trees.json"
REACH_M, STEP_M = 8.0, 0.5
LEVEL_M = 1.6        # a cell this near the treetop's height belongs to the same thing
MIN_HALF_M = 5       # metres of the line that must be there on each side of the spot
MOST_SLOPE = 0.25
LOWEST_M = 4.0       # lower plants are not looked at
ANGLES = np.radians(np.arange(0, 180, 4))
# The limits below were set by eye on 80 random picks, each beside its aerial photo.
STRAIGHT_M, NEARLY_M = 0.10, 0.17  # how far the heights may stray from the slope
CROWN_R = 3.0        # a wider crown is a real tree, except in the container yards
ROW_M, SAME_TOP_M, ROW_R = 8.0, 0.35, 2.1  # a slim tree beside two false ones, its top level with theirs, is one more of the row
UNDER_WIRE_R = 1.9   # with something growing or standing lower down, only slimmer ones go: a real tree can stand under a wire


def straightness(heights: np.ndarray, x: float, y: float, top: float, cell: float) -> float | None:
    """How far the heights stray (m) from the best straight line through or just beside the spot; None if there is no such line."""
    along, across, best = np.arange(-REACH_M, REACH_M, STEP_M), np.array([-0.5, 0.0, 0.5]), None
    for beside in (0.0, -0.75, 0.75):
        for angle in ANGLES:
            c, s = np.cos(angle), np.sin(angle)
            px = x + c * along[:, None] - s * (across + beside)[None]
            py = y + s * along[:, None] + c * (across + beside)[None]
            h = heights[(py / cell).astype(int), (px / cell).astype(int)]
            h = np.where(np.abs(h - top) < LEVEL_M, h, -np.inf).max(1).reshape(-1, 2).max(1)  # one height a metre
            there = np.isfinite(h)
            half = len(h) // 2
            if min(there[:half].sum(), there[half:].sum()) < MIN_HALF_M:
                continue
            m = np.arange(len(h))[there]
            fit = np.polyfit(m, h[there], 1)
            stray = float((h[there] - np.polyval(fit, m)).std())
            if abs(fit[0]) < MOST_SLOPE and (best is None or stray < best):
                best = stray
    return best


def is_false(stray: float, radius: float, height: float, lower: float, level: float, yard: bool) -> bool:
    """lower, level: the shares of the 2.5 m round the trunk that stand well under the treetop, and at its height."""
    if stray < STRAIGHT_M:
        return (radius < CROWN_R or yard) if lower <= 0.25 else radius < UNDER_WIRE_R
    return stray < NEARLY_M and lower <= 0.2 and level < 0.5 and radius < 1.5 and height > 8.0


def with_rows(false: list, rest: list) -> list:
    """The false trees and those that go on in their rows, such as round a curved wall, where no straight line fits."""
    top = lambda t: t["ground"] + t["height"]
    while True:
        more = [t for t in rest if t["radius"] < ROW_R and sum(math.hypot(b["x"] - t["x"], b["y"] - t["y"]) < ROW_M and abs(top(b) - top(t)) < SAME_TOP_M for b in false) >= 2]
        if not more:
            return false
        false, rest = false + more, [t for t in rest if t not in more]


def in_plan(path: Path) -> tuple[str, list]:
    plan, grid = json.loads(path.read_text()), np.load(path.with_name(path.name.replace("plan_", "lidar_")).with_suffix(".npz"))
    heights, (x0, y0), cell = np.nan_to_num(grid["dsm"], nan=-999.0), grid["near_box"][:2], float(grid["cells"][0])
    edge, near = int((REACH_M + 2) / cell), int(2.5 / cell)
    yy, xx = np.mgrid[-near:near + 1, -near:near + 1] * cell
    found = []
    for t in plan["trees"]:
        x, y, top = t["x"] - x0, t["y"] - y0, t["ground"] + t["height"]
        col, row = int(x / cell), int(y / cell)
        if t["height"] < LOWEST_M or not (edge <= row < heights.shape[0] - edge and edge <= col < heights.shape[1] - edge):
            continue
        stray = straightness(heights, x, y, top, cell)
        if stray is None or stray >= NEARLY_M:
            continue
        h = heights[row - near:row + near + 1, col - near:col + near + 1]
        round_it = (np.hypot(xx, yy) <= 2.5) & (h > -900)
        up = h[round_it] - t["ground"]
        lower, level = np.mean((up > 1.2) & (up < t["height"] - 1.8)), np.mean(np.abs(up - t["height"]) < LEVEL_M)
        if is_false(stray, t["radius"], t["height"], float(lower), float(level), path.parent.name == "west_oakland"):
            found.append(t)
    return f"{path.parent.name} {float(path.stem.split('plan_s')[1]):.0f}", [[t["x"], t["y"]] for t in with_rows(found, [t for t in plan["trees"] if t not in found])]


def check() -> None:
    """A level wire over bare ground is found; a round crown is not."""
    grid = np.zeros((80, 80))
    grid[40, :] = 12.0
    assert straightness(grid, 20.0, 20.1, 12.0, 0.5) < 0.01
    yy, xx = np.mgrid[:80, :80]
    crown = 12.0 - ((yy - 40) ** 2 + (xx - 40) ** 2) / 60.0
    stray = straightness(crown, 20.0, 20.0, 12.0, 0.5)
    assert stray is None or stray > NEARLY_M


if __name__ == "__main__":
    check()
    with Pool(4) as pool:
        tiles = {k: v for k, v in pool.imap(in_plan, sorted(PLANS.glob("*/plan_s*.json"))) if v}
    OUT.write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in tiles.items()) + "\n}\n")
    print(f"{sum(map(len, tiles.values()))} false trees in {len(tiles)} tiles")
