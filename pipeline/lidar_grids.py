"""Turn the corridor's lidar points into height grids in the track's frame.

Run after pipeline/fetch_lidar.py, with the lidar environment:
  tools/lidar/.venv/bin/python pipeline/lidar_grids.py

Reads data/lidar/corridor_points.npz.
Writes data/lidar/corridor_grids.npz, 0.5 m cells, axis-aligned in the centerline's frame
(x east, y north, metres; heights NAVD88 metres):
  ground  bare earth: mean of points classed ground (2), holes filled from their neighbours
  top     highest return that is not noise (classes 1, 2, 17): roofs, tree crowns, decks
  deck    highest bridge-deck return (class 17, the USGS bridge class), NaN elsewhere
  deck_low lowest bridge-deck return, so the deck's underside can be estimated
and data/lidar/previews/*.png (hillshade and heights above ground) to look at.

The 2023 collection classes only ground, bridge decks and noise; buildings, trees, walls
and fences are all "unclassified" (1). build_above_ground.py separates them with OpenStreetMap.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
POINTS = ROOT / "data" / "lidar" / "corridor_points.npz"
OUT = ROOT / "data" / "lidar" / "corridor_grids.npz"
PREVIEW = ROOT / "data" / "lidar" / "previews"
CELL = 0.5  # metres; the lidar has about 80 points per square metre here, so every cell is filled


def grid_reduce(ix: np.ndarray, iy: np.ndarray, v: np.ndarray, shape: tuple[int, int], how: str) -> np.ndarray:
    flat = iy * shape[1] + ix
    out = np.full(shape[0] * shape[1], np.nan, np.float32)
    if how == "mean":
        s = np.bincount(flat, v, minlength=out.size)
        n = np.bincount(flat, minlength=out.size)
        out[n > 0] = (s[n > 0] / n[n > 0]).astype(np.float32)
    else:
        order = np.argsort(v) if how == "max" else np.argsort(-v)
        out[flat[order]] = v[order]  # later writes win: the max (or min) lands last
    return out.reshape(shape)


def fill_holes(a: np.ndarray) -> np.ndarray:
    """Fill NaN cells with the nearest valid cell (under buildings and dense trees there is no ground)."""
    bad = np.isnan(a)
    if not bad.any():
        return a
    idx = ndimage.distance_transform_edt(bad, return_distances=False, return_indices=True)
    return a[tuple(idx)]


def hillshade(z: np.ndarray) -> np.ndarray:
    gy, gx = np.gradient(z, CELL)
    n = np.dstack([-gx, -gy, np.ones_like(z)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    light = np.array([-0.5, 0.5, 0.7])
    return np.clip(n @ (light / np.linalg.norm(light)), 0, 1)


def main() -> None:
    p = np.load(POINTS)
    x, y, z, cls = p["x"], p["y"], p["z"], p["cls"]
    keep = cls != 7
    keep &= cls != 18
    x0, y0 = np.floor(x.min()), np.floor(y.min())
    shape = (int((y.max() - y0) / CELL) + 1, int((x.max() - x0) / CELL) + 1)
    ix, iy = ((x - x0) / CELL).astype(np.int32), ((y - y0) / CELL).astype(np.int32)
    g = cls == 2
    ground = grid_reduce(ix[g], iy[g], z[g], shape, "mean")
    known = ~np.isnan(ground)
    ground = fill_holes(ground)
    top = grid_reduce(ix[keep], iy[keep], z[keep], shape, "max")
    top = np.where(np.isnan(top), ground, top)
    d = cls == 17
    deck = grid_reduce(ix[d], iy[d], z[d], shape, "max")
    deck_low = grid_reduce(ix[d], iy[d], z[d], shape, "min")
    np.savez_compressed(OUT, ground=ground, ground_measured=known, top=top, deck=deck, deck_low=deck_low,
                        x0=x0, y0=y0, cell=CELL)
    PREVIEW.mkdir(parents=True, exist_ok=True)
    Image.fromarray((hillshade(ground)[::-1] * 255).astype(np.uint8)).save(PREVIEW / "ground_hillshade.png")
    above = np.clip((top - ground) / 20.0, 0, 1)
    Image.fromarray((above[::-1] * 255).astype(np.uint8)).save(PREVIEW / "height_above_ground.png")
    print(f"wrote {OUT}: {shape[1]} x {shape[0]} cells of {CELL} m from ({x0:.0f}, {y0:.0f}); "
          f"ground measured in {known.mean():.0%} of cells, bridge deck in {(~np.isnan(deck)).sum()} cells")


if __name__ == "__main__":
    main()
