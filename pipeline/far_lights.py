"""The lights of the streets and houses past the street lamps of night_lamps.py, out to the hills.

A lamp every SPACING_M along each street of the far world (Overture Maps), and one lit window on WINDOW_SHARE of the houses.
All of them are ASSUMED, on mapped streets and mapped houses.

  tools/lidar/.venv/bin/python with pyarrow: pipeline/far_lights.py [OUT]
Reads  data/far_world/roads.npz (pipeline/far_world_roads.py), data/far_world/dem.npy, data/far_city/buildings.parquet.
Writes assets/sf/far_lights.bin, which sim/src/farLights.js reads: six little-endian float32 (the lowest corner, then one step
       of each axis, metres east, up, south), then four uint16 for each light: x, y, z in steps, and its kind.
Kinds: 0 a side street's lamp, 1 a main road's, 2 a window.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import shapely
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]
import far_world_ground as fw  # noqa: E402
import far_world_roads as fr  # noqa: E402
import night_lamps as near  # noqa: E402
import red_line_ground as rg  # noqa: E402

OUT = ROOT / "assets" / "sf" / "far_lights.bin"
SPACING_M = {**near.SPACING_M, "motorway": 60.0}
SIDE_STREET_HEAD_M, MAIN_ROAD_HEAD_M = near.HEAD_M[:2]
WINDOW_SHARE, WINDOW_M = 0.35, 3.0
STREET_NEAR_M = 120.0  # a house farther than this from any lamp stays dark: its height is taken from the lamp
LOWEST_M = 0.3  # a street this near sea level by the elevation model is a bridge


def street_lamps(line: rg.Line, near_open: cKDTree) -> np.ndarray:
    """(x, y, height of the light, kind)."""
    streets = dict(np.load(fw.OUT / "roads.npz"))
    out = []
    for number, (a, b) in enumerate(zip(streets["first"][:-1], streets["first"][1:])):
        name = fr.KINDS[streets["kind"][number]]
        if name not in SPACING_M or b - a < 2:
            continue
        xy = streets["xy"][a:b]
        metres = np.append(0, np.cumsum(np.hypot(*np.diff(xy, axis=0).T)))
        if metres[-1] < 15:
            continue
        at = np.arange(SPACING_M[name] / 2, metres[-1], SPACING_M[name])
        at = at if len(at) else np.array([metres[-1] / 2])
        side = name in near.SIDE_STREETS
        head = SIDE_STREET_HEAD_M if side else MAIN_ROAD_HEAD_M
        x, y, ground = (np.interp(at, metres, v) for v in (xy[:, 0], xy[:, 1], streets["z"][a:b]))
        out.append(np.column_stack([x, y, ground + head, np.full(len(at), float(not side))]))
    out = np.concatenate(out)
    # The far world has no heights for San Francisco over the tunnels; the elevation model does.
    none = np.isnan(out[:, 2])
    low = np.floor((line.xy.min(0) - fw.REACH_M) / fw.CELL_M - 2) * fw.CELL_M
    out[none, 2] = fw.Surface.read(np.load(fw.OUT / "dem.npy"), low / fw.DEM_PX_M, fw.DEM_PX_M, out[none, :2]) + SIDE_STREET_HEAD_M
    out = out[~none | (out[:, 2] > SIDE_STREET_HEAD_M + LOWEST_M)]
    out = out[near_open.query(out[:, :2])[0] >= near.FAR_M]
    return np.delete(out, sorted({max(pair) for pair in cKDTree(out[:, :2]).query_pairs(near.APART_M)}), axis=0)


def windows(line: rg.Line, near_open: cKDTree, lamps: np.ndarray) -> np.ndarray:
    """(x, y, height, kind) of a lit window on a share of the houses, over the ground of the nearest street."""
    houses = pq.read_table(ROOT / "data/far_city/buildings.parquet", columns=["wkb"])["wkb"].to_pylist()
    middles = line.frame.en(shapely.get_coordinates(shapely.centroid(shapely.from_wkb(np.array(houses, object))))[:, ::-1])
    middles = middles[near_open.query(middles)[0] >= near.FAR_M]
    middles = middles[np.random.default_rng(1221).random(len(middles)) < WINDOW_SHARE]
    away, lamp = cKDTree(lamps[:, :2]).query(middles)
    close = away < STREET_NEAR_M
    heights = lamps[lamp[close], 2] - SIDE_STREET_HEAD_M + WINDOW_M
    return np.column_stack([middles[close], heights, np.full(len(heights), 2.0)])


def packed(lights: np.ndarray) -> bytes:
    points = np.column_stack([lights[:, 0], lights[:, 2], -lights[:, 1]])
    low = points.min(0)
    step = (points.max(0) - low) / 65535
    rows = np.column_stack([np.round((points - low) / step), lights[:, 3]])
    return np.concatenate([low, step]).astype("<f4").tobytes() + rows.astype("<u2").tobytes()


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT
    line = rg.Line()
    near_open = cKDTree(line.xy[line.measure(line.xy)[3] != "tunnel"])
    lamps = street_lamps(line, near_open)
    lit = windows(line, near_open, lamps)
    lights = np.concatenate([lamps, lit])
    assert np.isfinite(lights).all(), "every light has a place"
    out.write_bytes(packed(lights))
    print(f"{out}: {len(lamps)} lamps, {len(lit)} windows, {out.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
