"""Lets the near ground down under every tie and bed that a station or open-air model draws.
red_line_ground.under_roads lets it down under the freeways and the railroad tracks of rail.json, but the side tracks of a
station, the Millbrae tail tracks and their concrete beds are drawn by their own models, so the 10 m cells stood up to 2 m
over them: a tie square sunk in the grass and a bed with the ground coming through it. Here the ground ends DRAWN_UNDER_M
under each tie top and bed. Each cell whose surface rises through one goes down by as much as it does, with its four
corners, so the ground goes back up to its own height over the next cell (ground_under.lowered).
Ties and beds deeper than check_cover.DEEP_M under the ground are in a tunnel or an underground station and are left out,
and so is the ground over our own tunnels, which keeps its hold (as in under_roads).
  tools/lidar/.venv/bin/python pipeline/drawn_bed_ground.py            after red_line_ground.py and san_bruno_ground.py,
                                                                         before mouth_ground.py (which reads the tiles)
  tools/lidar/.venv/bin/python pipeline/drawn_bed_ground.py --dry      say which tiles would change, write nothing
  ... --assets DIR    take the ties and beds from a staged copy of assets/sf (the models about to be installed)
  tools/lidar/.venv/bin/python pipeline/drawn_bed_ground.py --check    the self-check
Reads  data/red_line/ground/tiles.json and near_s*.npz, assets/sf/models.d and the models it names
Writes the near_s*.npz that change, and their stamps
"""
import json
import re
import sys
from pathlib import Path

import numpy as np

import check_cover as cc
import red_line_ground as rg

DRAWN_UNDER_M = 0.1  # under a tie's top or a bed's surface: the ballast and the slab's edge cover the rest
LEAST_M = 0.05       # a smaller drop still leaves the ground under the tie (check_cover.BURY_M), and is not worth a tile
# Our own two tracks keep their ground from red_line_ground; the corridor's side and yard tracks are drawn like a station's
# (at the Colma yard box the ground stood up to 1.6 m over their ties)
CORRIDOR = "sf/track_red_corridor_"
# A corridor tie this far over our rail is not in our tunnel, where the line measures "tunnel": north of MacArthur the
# three tracks beside ours run 3 to 6.7 m over our rail as ours goes down into its tunnel, and the mound over our mouth
# covered them up to 2.35 m. The ground there comes down to them, except over our bed, which holds our roof.
OVER_OWN_M = 2.0
# Laid on the ground as it is drawn (blender/build_station_grounds.py), so it follows the ground and must not push it down
LAID = "sf/open_air/station_"
NOT_DRAWN = re.compile(rf"^sf/track_(?!{CORRIDOR.removeprefix('sf/track_')})")


def drawn_points(line: rg.Line, assets: Path = cc.SF) -> tuple[np.ndarray, np.ndarray]:
    """(n, 3) on every tie and bed sheet the models draw, raised so that lowered() leaves the ground DRAWN_UNDER_M under them,
    and which are a corridor track's. Those count only off our bed and away from our tunnels: over a tunnel they are in its
    box (the MacArthur box, the Colma yard box), and on our bed red_line_ground holds the ground under our ballast."""
    models = [json.loads(f.read_text()) for f in sorted((assets / "models.d").glob("*.json"))]
    models = [e for e in models if not e["url"].startswith(LAID)]
    P, urls = cc.gather(models, assets, NOT_DRAWN)
    P = P[P[:, 1] < 2]
    corridor = np.array([u.startswith(CORRIDOR) for u in urls], bool)[P[:, 0].astype(int)] if urls else np.zeros(len(P), bool)
    _, _, outside, kind, rail = line.measure(P[:, 2:4])
    keep = ~corridor | ((outside > 0) & ((kind != "tunnel") | (P[:, 4] > rail + OVER_OWN_M)))
    P, corridor = P[keep], corridor[keep]
    return np.column_stack([P[:, 2:4], P[:, 4] + rg.GAP_M - DRAWN_UNDER_M]), corridor


def shallow(z: np.ndarray, corner: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """Points whose highest cell corner stands less than DEEP_M over them: under the open ground, not in a tunnel."""
    c, r = np.floor((pts[:, :2] - corner) / rg.CELL_M).astype(int).T
    on = (c >= 0) & (r >= 0) & (c < z.shape[1] - 1) & (r < z.shape[0] - 1)
    c, r = np.where(on, c, 0), np.where(on, r, 0)
    top = np.nanmax(np.stack([z[r, c], z[r, c + 1], z[r + 1, c], z[r + 1, c + 1]]), axis=0)
    return on & np.isfinite(top) & (top - (pts[:, 2] - rg.GAP_M + DRAWN_UNDER_M) < cc.DEEP_M)


def let_down(verts: np.ndarray, pts: np.ndarray, kind: np.ndarray, outside: np.ndarray, bed_holds: bool = False) -> np.ndarray:
    """The corners' new heights. kind and outside: line.measure() of each corner. bed_holds: corners on our bed stay (for a
    corridor track's ties: a cell over our bed and a lower side track beside it dropped our ballast's ground 1.3 m, s 25630),
    and only they: a corridor tie beside our tunnel is over it (drawn_points), so the ground beside the tunnel comes down to
    it while the bed, which covers the tunnel's box, keeps the roof's hold."""
    corner = verts[:, :2].min(0)
    column, row = np.round((verts[:, :2] - corner) / rg.CELL_M).astype(int).T
    z = np.full((row.max() + 1, column.max() + 1), np.nan)
    z[row, column] = verts[:, 2]
    pts = pts[shallow(z, corner, pts)]
    # By how much, not to what: two tiles may hold a shared corner at heights apart, and only one of them is in z.
    drop = (z - rg.lowered(z, corner, (rg.CELL_M, rg.CELL_M), pts))[row, column]
    hold = (outside <= 0) if bed_holds else (kind == "tunnel") & (outside <= 2 * rg.CELL_M)
    return np.where(hold | (drop < LEAST_M), verts[:, 2], verts[:, 2] - drop)


def check() -> None:
    x, y = (a.ravel() for a in np.meshgrid(np.arange(0, 100, 10.0), np.arange(0, 100, 10.0)))
    verts = np.column_stack([x, y, np.full(len(x), 1.0)])
    open_ = np.full(len(x), "open", object), np.full(len(x), 50.0)
    bed = np.array([[45.0, 45.0, 0.6 + rg.GAP_M - DRAWN_UNDER_M]])  # a bed at 0.6 under ground at 1.0
    z = let_down(verts, bed, *open_)
    moved = np.flatnonzero(z < 1.0)
    assert sorted(map(tuple, verts[moved, :2].tolist())) == [(40, 40), (40, 50), (50, 40), (50, 50)], moved
    assert np.allclose(z[moved], 0.5), z[moved]  # the cell's surface ends DRAWN_UNDER_M under the bed
    deep = bed - [0, 0, 4.0]
    assert (let_down(verts, deep, *open_) == 1.0).all(), "a bed in a tunnel moves nothing"
    tunnel = np.full(len(x), "tunnel", object), np.zeros(len(x))
    assert (let_down(verts, bed, *tunnel) == 1.0).all(), "the ground over our tunnel keeps its hold"
    on_bed = np.full(len(x), "open", object), np.where(x < 45, 0.0, 50.0)  # our bed covers the cells' west corners
    z = let_down(verts, bed, *on_bed, bed_holds=True)
    assert (z[x < 45] == 1.0).all() and (z[(x >= 45) & (z < 1.0)] == 0.5).all() and (z < 1.0).any(), "our bed holds under a corridor tie"
    beside = np.full(len(x), "tunnel", object), np.where(x < 45, 0.0, 8.0)  # our tunnel's bed to the west, the corridor tie beside it
    z = let_down(verts, bed, *beside, bed_holds=True)
    assert (z[x < 45] == 1.0).all() and (z < 1.0).any(), "beside our tunnel a corridor tie takes the ground down, our bed holds"
    assert NOT_DRAWN.search("sf/track_red_s-5000.glb") and not NOT_DRAWN.search("sf/track_red_corridor_35.glb"), "corridor ties count"


def main() -> None:
    unknown = [a for a in sys.argv[1:] if a.startswith("-") and a not in ("--dry", "--check", "--assets")]
    if unknown:
        raise SystemExit(f"unknown option {unknown[0]}\n{__doc__}")  # without this, --help rewrote five tiles
    if "--check" in sys.argv:
        check()
        print("drawn_bed_ground checks pass")
        return
    names = [t["name"] for t in json.loads((rg.OUT / "tiles.json").read_text())["tiles"] if t["name"].startswith("near")]
    tiles = {n: dict(np.load(rg.OUT / f"{n}.npz")) for n in names}
    verts = np.concatenate([t["verts"] for t in tiles.values()]).astype(float)
    line = rg.Line()
    _, _, outside, kind, _ = line.measure(verts[:, :2])
    assets = Path(sys.argv[sys.argv.index("--assets") + 1]) if "--assets" in sys.argv else cc.SF
    pts, corridor = drawn_points(line, assets)
    z = np.minimum(let_down(verts, pts[~corridor], kind, outside), let_down(verts, pts[corridor], kind, outside, bed_holds=True))
    at = 0
    for n, t in tiles.items():
        count = len(t["verts"])
        new = z[at:at + count]
        moved = new < t["verts"][:, 2] - 1e-3
        at += count
        if not moved.any():
            continue
        rg.bc.log(f"  {n}: {moved.sum()} corners let down, most {float((t['verts'][:, 2] - new).max()):.2f} m")
        if "--dry" in sys.argv:
            continue
        np.savez_compressed(rg.OUT / f"{n}.npz", **{**t, "verts": np.column_stack([t["verts"][:, :2], new]).astype(np.float32)})
        info = json.loads((rg.OUT / f"{n}.json").read_text())
        rg.stamp(rg.OUT / f"{n}.npz", rg.Path(rg.__file__), info["s0"] - rg.NEAR_M, info["s1"] + rg.NEAR_M)


if __name__ == "__main__":
    main()
