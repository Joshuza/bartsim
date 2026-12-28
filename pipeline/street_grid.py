"""Which way the streets run, everywhere near the Red Line, as one small picture.

  tools/lidar/.venv/bin/python pipeline/street_grid.py

A sidewalk is scored into squares that lie along its street, and a utility trench runs along or across it. The street models
have no direction in them (their pictures repeat east and north), so sim/src/builtWear.js reads it here: one pixel for each
CELL_M of ground, its grey the angle of the streets there from east, 0 to 90 degrees, in steps of STEP degrees so that
neighbours on one grid share one angle exactly. A street and its cross street give the same angle.
Reads  the near tiles' OpenStreetMap ways (street_surfaces.all_ways). Writes assets/sf/street_grid.png
"""
from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "sf" / "street_grid.png"
CELL_M, STEP = 32.0, 3
WEST, SOUTH, WIDE, HIGH = -6400.0, -17600.0, 704, 1312  # builtWear.js GRID: the picture's south-west corner, metres, and its size
SMOOTH_CELLS = 1.2


def grid(lines: Iterable[np.ndarray]) -> np.ndarray:
    """The picture from streets as (n, 2) east and north points; its first row is the northernmost."""
    total = np.zeros((HIGH, WIDE), complex)
    for xy in lines:
        for a, d in zip(xy[:-1], np.diff(xy, axis=0)):
            long = float(np.hypot(*d))
            if long < 0.1:
                continue
            n = int(long // 8) + 1
            at = a + d * ((np.arange(n) + 0.5) / n)[:, None]
            col, row = np.floor((at[:, 0] - WEST) / CELL_M).astype(int), np.floor((at[:, 1] - SOUTH) / CELL_M).astype(int)
            ok = (col >= 0) & (col < WIDE) & (row >= 0) & (row < HIGH)
            np.add.at(total, (row[ok], col[ok]), long / n * np.exp(4j * np.arctan2(d[1], d[0])))
    soft = ndimage.gaussian_filter(total.real, SMOOTH_CELLS) + 1j * ndimage.gaussian_filter(total.imag, SMOOTH_CELLS)
    _, (r, c) = ndimage.distance_transform_edt(np.abs(soft) < 1e-3, return_indices=True)  # empty land takes the nearest streets'
    angle = np.degrees(np.angle(soft[r, c])) / 4 % 90
    steps = np.round(angle / STEP).astype(int) % (90 // STEP)
    return (steps * STEP).astype(np.uint8)[::-1]


def check() -> None:
    turn = np.radians(33)
    a, b = np.array([np.cos(turn), np.sin(turn)]), np.array([-np.sin(turn), np.cos(turn)])
    img = grid([np.array([-300 * a, 300 * a]), np.array([-200 * b, 200 * b])])
    assert img[HIGH - 1 - int(-SOUTH // CELL_M), int(-WEST // CELL_M)] == 33


def main() -> None:
    check()
    import red_line_ground as rg  # noqa: PLC0415
    from open_air_ground import STREET_W  # noqa: PLC0415
    from street_surfaces import all_ways  # noqa: PLC0415
    ways, _ = all_ways(rg.Line())
    lines = [xy for t, xy in ways if t.get("highway") in STREET_W and t.get("service") is None]
    pts = np.concatenate(lines)
    print("streets", len(lines), "from", pts.min(0).round(), "to", pts.max(0).round())
    img = grid(lines)
    Image.fromarray(img).save(OUT, optimize=True)
    print(f"wrote {OUT} ({OUT.stat().st_size / 1000:.1f} kB), {len(np.unique(img))} angles")


if __name__ == "__main__":
    main()
