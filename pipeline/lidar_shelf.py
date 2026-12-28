"""The USGS 3DEP lidar of the whole open-air line, as heights at any place.

pipeline/open_air_lidar.py keeps it as tiles (data/open_air/<stretch>/lidar_s*.npz), each with two layers: dsm, the
highest return in a cell, with no value where there was none, and dtm, the bare ground with its gaps filled in.
drawn_height() is the ground as the near tiles draw it (data/red_line/ground/near_s*.npz).
Used by open_air_freeway.py and by the scripts that take sample() from it.
  tools/lidar/.venv/bin/python pipeline/lidar_shelf.py   runs the check
"""
from __future__ import annotations

import functools
from collections.abc import Iterable
from pathlib import Path
from types import SimpleNamespace

import numpy as np

import red_line_ground as rg
from open_air_plan import Tile
from street_surfaces import Ground


def sample(tiles: Iterable[Tile], xy: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Surface and ground height under each point: from a tile's 0.5 m near grid, else from a 1 m mid grid, and
    from a cell with returns before any without. A tile's ground is filled in to the edges of its box, far past
    where it has returns, and the tile beside it has the readings: taken by its box alone, decks lost their
    heights and sank to that ground."""
    dsm, dtm = np.full(len(xy), np.nan), np.full(len(xy), np.nan)
    rank = np.full(len(xy), 9)
    for t in tiles:
        for level, (box, cell, s, g) in enumerate(((t.near_box, t.cell, t.dsm, t.dtm), (t.mid_box, t.mid_cell, t.mid_dsm, t.mid_dtm))):
            c, r = ((xy[:, 0] - box[0]) // cell).astype(int), ((xy[:, 1] - box[1]) // cell).astype(int)
            k = np.flatnonzero((c >= 0) & (r >= 0) & (c < s.shape[1]) & (r < s.shape[0]) & (rank > level))
            top, ground = s[r[k], c[k]], g[r[k], c[k]]
            here = np.where(np.isfinite(top), level, np.where(np.isfinite(ground), level + 2, 9))
            better = here < rank[k]
            dsm[k[better]], dtm[k[better]], rank[k[better]] = top[better], ground[better], here[better]
    return dsm, dtm


class Shelf:
    """The lidar tiles of the whole line, read from disk as they are asked for: together they are 5 GB."""

    def __init__(self, paths: list[Path]) -> None:
        self.boxes = {p: tuple(np.load(p)["mid_box"]) for p in paths}

    def over(self, xy: np.ndarray) -> Iterable[Tile]:
        (x0, y0), (x1, y1) = xy.min(0), xy.max(0)
        return (read_tile(p) for p, b in self.boxes.items() if b[0] <= x1 and b[2] >= x0 and b[1] <= y1 and b[3] >= y0)


@functools.lru_cache(maxsize=8)
def read_tile(path: Path) -> Tile:
    return Tile(path)


@functools.cache
def drawn_tiles() -> list[Ground]:
    return [Ground(g["verts"], g["faces"]) for g in (np.load(p) for p in sorted(rg.OUT.glob("near_s*.npz")) if p.stem.count("_") == 1)]


def drawn_height(xy: np.ndarray) -> np.ndarray:
    """The near tiles' own ground at points, NaN off them."""
    out = np.full(len(xy), np.nan)
    for g in drawn_tiles():
        k = np.flatnonzero(np.isnan(out))
        out[k] = g.height(xy[k])
    return out


def highest_across(xy: np.ndarray, ahead: np.ndarray, half: float) -> np.ndarray:
    """The near tiles' highest ground across a road half a width to each side, NaN off them."""
    left = np.column_stack([-ahead[:, 1], ahead[:, 0]])
    return functools.reduce(np.fmax, [drawn_height(xy + d * half * left) for d in np.linspace(-1, 1, 5)])


def check_sample() -> None:
    coarse = SimpleNamespace(near_box=(100, 100, 101, 101), cell=0.5, dsm=np.zeros((2, 2)), dtm=np.zeros((2, 2)),
                             mid_box=(0, 0, 10, 10), mid_cell=1.0, mid_dsm=np.full((10, 10), 9.0), mid_dtm=np.full((10, 10), 9.0))
    fine = SimpleNamespace(near_box=(0, 0, 10, 10), cell=0.5, dsm=np.ones((20, 20)), dtm=np.ones((20, 20)),
                           mid_box=(0, 0, 10, 10), mid_cell=1.0, mid_dsm=np.zeros((10, 10)), mid_dtm=np.zeros((10, 10)))
    at = np.array([[5.0, 5.0]])
    assert sample([coarse, fine], at)[1][0] == 1.0, "a near grid beats an earlier tile's mid grid"
    empty = SimpleNamespace(**{**vars(fine), "dsm": np.full((20, 20), np.nan), "mid_dsm": np.full((10, 10), np.nan)})
    assert sample([empty, coarse], at)[0][0] == 9.0, "a tile with returns beats one whose ground is only filled in"
    assert sample([empty], at)[1][0] == 1.0, "with no returns anywhere the filled ground does"


if __name__ == "__main__":
    check_sample()
    print("lidar_shelf checks pass")
