"""Where the trams stand in Muni's yard at Balboa Park, for blender/landmarks_west_trams.py.

The lidar saw them: rows of boxes 2.5 to 4.5 m high between the sheds and the BART station (data/open_air/red_south, the
near grid, 0.5 m a cell). The yard's tracks run straight at HEADING there, so each row is a line at one distance across
it, and a row is cut into trams of one length. The aerial of another day (USGS NAIP) shows the same rows, fuller or emptier.
The yard is level concrete from the station's wall to the sheds, with the rails let into it: PAVED is its outline.

  tools/lidar/.venv/bin/python pipeline/muni_yard.py
Writes data/landmarks/sites_trams.json
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import shapely

ROOT = Path(__file__).resolve().parent.parent
TILE, OUT = ROOT / "data/open_air/glen_park/lidar_s500.npz", ROOT / "data/landmarks/sites_trams.json"
# The open yard, in the sim's metres: the station on its left, the sheds' saw-edged front on its right
YARD = shapely.Polygon([(-1057.5, -1601), (-1047, -1592), (-1003, -1592), (-1001, -1618), (-1014, -1660), (-1024, -1693), (-1057, -1677)])
HEADING = 81.7  # degrees from east: measured on the picture of the lidar
TRAM_M, GAP_M = 22.9, 0.5  # a Siemens S200 SF over its couplers (Siemens data sheet: 22,860 mm), and the gap between two
TALL = (2.4, 4.6)  # metres over the ground; overhead wires and their posts are higher
TRACK_M = 3.5  # no two rows are nearer than this
# The level concrete, from the lidar's bare ground (66.27 m within 5 cm) and the aerial. Its east side runs a little under the sheds.
PAVED = shapely.Polygon([(-1036, -1568), (-999, -1568), (-990, -1592), (-989, -1612), (-998, -1640), (-1003, -1664), (-1012, -1680),
                         (-1020, -1694), (-1026, -1712), (-1058, -1712), (-1060.5, -1690), (-1059, -1668), (-1055.5, -1640), (-1052, -1612), (-1046.5, -1580)])
PAVED_Z = 66.35  # 8 cm over the ground the game draws there (above_ground.glb)
EMPTY = (-2.7, 7.9)  # metres across the yard: tracks with no tram on the lidar's day, full in the aerial
SLAB_M = 6.0  # [ASSUMED] the concrete is cast in squares about this large


def rows(u: np.ndarray, v: np.ndarray) -> list[tuple[float, np.ndarray]]:
    """Tracks with trams on them: the middle across the yard, and the places along it that something stands on."""
    spots = np.arange(v.min(), v.max(), 0.25)
    full = np.array([(np.abs(v - s) < 1.0).sum() for s in spots])
    out: list[tuple[float, np.ndarray]] = []
    for k in np.argsort(-full):
        if full[k] < 160:  # 2 m wide at 4 cells a square metre: 20 m of tram
            break
        if all(abs(spots[k] - s) >= TRACK_M for s, _ in out):
            out.append((float(spots[k]), np.sort(u[np.abs(v - spots[k]) < 0.6])))
    return sorted(out, key=lambda r: r[0])


def trams(along: np.ndarray) -> list[float]:
    """The middles of the trams on one track: every unbroken run, cut into whole trams."""
    cuts = np.nonzero(np.diff(along) > 2.5)[0]
    out = []
    for a, b in zip(along[np.r_[0, cuts + 1]], along[np.r_[cuts, len(along) - 1]]):
        count = round((b - a) / (TRAM_M + GAP_M))
        out += [(a + b) / 2 + (k - (count - 1) / 2) * (TRAM_M + GAP_M) for k in range(count)]
    return out


def paving(middle: np.ndarray, d: np.ndarray, n: np.ndarray) -> list[list]:
    """The concrete's slabs, square with the tracks, as outlines."""
    reach = np.arange(-20, 20) * SLAB_M
    cells = (shapely.Polygon([middle + d * (a + i) + n * (b + j) for i, j in ((0, 0), (SLAB_M, 0), (SLAB_M, SLAB_M), (0, SLAB_M))]) for a in reach for b in reach)
    cut = (PAVED.intersection(c) for c in cells)
    slabs = [p for c in cut for p in getattr(c, "geoms", [c]) if p.area > 0.01]
    assert abs(sum(p.area for p in slabs) - PAVED.area) < 1, "the slabs cover the yard"
    return [np.round(p.exterior.coords[:-1], 2).tolist() for p in slabs]


def tracks(across: list[float], middle: np.ndarray, d: np.ndarray, n: np.ndarray) -> list[list]:
    """Each track's middle line, from one end of the concrete to the other."""
    lines = [PAVED.buffer(-1.0).intersection(shapely.LineString([middle + n * v - d * 150, middle + n * v + d * 150])) for v in across]
    return [np.round(max(getattr(g, "geoms", [g]), key=lambda p: p.length).coords, 2).tolist() for g in lines]


def main() -> None:
    assert len(trams(np.arange(0, 47, 0.5))) == 2 and not trams(np.arange(0, 9, 0.5)), "47 m hold two trams, 9 m none"
    z = np.load(TILE)
    x0, y0, x1, y1 = z["near_box"]
    cell = float(z["cells"][0])
    high, ground = z["dsm"] - z["dtm"], z["dtm"]
    r, c = np.nonzero((high > TALL[0]) & (high < TALL[1]))
    x, y = x0 + (c + 0.5) * cell, y0 + (r + 0.5) * cell
    on = shapely.contains_xy(YARD, x, y)
    d = np.array([math.cos(math.radians(HEADING)), math.sin(math.radians(HEADING))])
    n = np.array([-d[1], d[0]])
    xy = np.column_stack([x[on], y[on]])
    middle = np.array(YARD.centroid.coords[0]).round(2)
    out = []
    found = rows((xy - middle) @ d, (xy - middle) @ n)
    for across, along in found:
        for a in trams(along):
            p = middle + d * a + n * across
            foot = [float(ground[int((q[1] - y0) / cell), int((q[0] - x0) / cell)]) for q in (p - d * 9, p + d * 9)]
            out.append([*p.round(2).tolist(), round(foot[0], 2), round(foot[1], 2)])
    assert 10 < len(out) < 60, len(out)
    assert all(PAVED.contains(shapely.Point(t[:2])) for t in out), "every tram stands on the concrete"
    laid = tracks(sorted([a for a, _ in found if any(trams(b) for c, b in found if c == a)] + list(EMPTY)), middle, d, n)
    assert len(laid) == 11, len(laid)
    low = min(min(t[2:]) for t in out)
    OUT.write_text(json.dumps({"muni_trams": {"name": "Trams in Muni's Green yard", "at": middle.tolist(), "ground": low, "parts": [], "heading": HEADING, "trams": out,
                                              "paved_z": PAVED_Z, "slabs": paving(middle, d, n), "tracks": laid}}, indent=1) + "\n")
    print(f"{len(laid)} tracks, {len(out)} trams, ground {low} to {max(max(t[2:]) for t in out)}")


if __name__ == "__main__":
    main()
