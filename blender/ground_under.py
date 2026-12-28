"""Keep the far ground under the near ground. Both cover the same land beside the track: the near
tiles in 10 m cells, the far ones in cells of about 50 m, which cannot follow a road cut, so they rose
through the near ground as pale patches on the streets. Sinking the far ground by a fixed
3 m was not enough where a cut is deeper than that.

Used by pipeline/red_line_ground.py (the Red Line's far ground) and blender/build_far_terrain.py (San
Francisco's). numpy only, since Blender's Python has no scipy.

  python3 blender/ground_under.py   runs the check
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

GAP_M = 0.5  # the far ground stays at least this far under the near

NEAR_TILES = Path(__file__).resolve().parent.parent / "data" / "red_line" / "ground"


def near_ground(folder: Path = NEAR_TILES) -> np.ndarray:
    """(n, 3) every vertex of the near tiles on disk. The far ground is let down under all of them, so it
    can only be made after the near tiles of every part."""
    tiles = [p for p in sorted(folder.glob("near_s*.npz")) if p.stem.count("_") == 1]  # not their paint or trees
    listed = json.loads((folder / "tiles.json").read_text())["tiles"] if (folder / "tiles.json").exists() else []
    missing = [t["name"] for t in listed if t["name"].startswith("near") and not (folder / f"{t['name']}.npz").exists()]
    if missing or not tiles:
        raise SystemExit(f"the far ground needs the near tiles first ({', '.join(missing[:5]) or 'none'} of them missing, {len(tiles)} on disk): "
                         "run pipeline/red_line_ground.py with no --part")
    return np.concatenate([np.load(p)["verts"] for p in tiles])


def lowered(z: np.ndarray, corner: tuple[float, float], cell: tuple[float, float], near: np.ndarray) -> np.ndarray:
    """The far ground's height grid z[row, column] (row 0 in the south, its first point at corner), with
    each cell that rises through the near ground let down by as much as it does. Only those cells move,
    so on a plain hillside, where the two already agree, no gap opens at the near ground's edge."""
    u, v = ((near[:, :2] - corner) / cell).T
    c, r = np.floor(u).astype(int), np.floor(v).astype(int)
    on = (c >= 0) & (r >= 0) & (c < z.shape[1] - 1) & (r < z.shape[0] - 1)
    c, r, u, v, top = c[on], r[on], (u - np.floor(u))[on], (v - np.floor(v))[on], near[on, 2]
    sw, se, nw, ne = z[r, c], z[r, c + 1], z[r + 1, c], z[r + 1, c + 1]
    # The cell is two triangles; whichever way it is split, the surface is no higher than the larger of these.
    split_a = np.where(u > v, sw + u * (se - sw) + v * (ne - se), sw + v * (nw - sw) + u * (ne - nw))
    split_b = np.where(u + v < 1, sw + u * (se - sw) + v * (nw - sw), ne + (1 - u) * (nw - ne) + (1 - v) * (se - ne))
    rise = np.nan_to_num(np.maximum(split_a, split_b) - (top - GAP_M), nan=0.0)
    drop = np.zeros(z.shape)
    for dr, dc in ((0, 0), (0, 1), (1, 0), (1, 1)):
        np.maximum.at(drop, (r + dr, c + dc), rise)
    return z - drop


def check() -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as empty:
        try:
            near_ground(Path(empty))
            raise AssertionError("no near tiles should be an error")
        except SystemExit as e:
            assert "near tiles first" in str(e)
    x, y = (a.ravel() for a in np.meshgrid(np.arange(0, 400, 10.0), np.arange(0, 400, 10.0)))
    hill = 0.2 * x
    cut = np.where(np.abs(x - 225) < 12, 8.0, 0.0)  # a road 8 m down across the hillside
    near = np.column_stack([x, y, hill - cut])
    far = np.tile(0.2 * np.arange(0, 1000, 50.0) - 3, (20, 1))  # the same hill, sunk 3 m
    z = lowered(far, (0.0, 0.0), (50.0, 50.0), near)
    assert np.allclose(z[2, 4:6] - far[2, 4:6], -5.5), "down to GAP_M under the road"
    assert np.allclose(np.delete(z[2], (4, 5)), np.delete(far[2], (4, 5))), "the rest of the hill stays"


if __name__ == "__main__":
    check()
    print("ground_under checks pass")
