"""Runs the near ground straight under each road deck. The 3DEP terrain fills in between a bridge's abutments,
so under some low decks the ground rose in a hump towards the deck: at SFO (way 35157100) from -2.2 m beside it to -0.5 m
under it, and a pickup on the street below stood half inside the deck. Here every near-tile corner under a deck, and
EDGE_M past its sides, goes down to the straight line between the ground's heights EDGE_M past its two sides, across the
deck at that point, but only within UNDER_M of a car lane that passes under the deck: elsewhere, at a deck's ends, the
ground rising under it is the abutment's fill, which the deck rests on (line-wide that would have dug up to 5.4 m out from
under 35 tiles' bridge ends). It only ever goes down: a real hill under a deck reaches past its sides as well, so the line
runs over it and nothing moves. Our own bed and the ground over our tunnels keep their hold (as in drawn_bed_ground).
  tools/lidar/.venv/bin/python pipeline/deck_ground.py           after drawn_bed_ground.py, before street_surfaces.py
  tools/lidar/.venv/bin/python pipeline/deck_ground.py --dry     say which tiles would change, write nothing
  tools/lidar/.venv/bin/python pipeline/deck_ground.py --check   the self-check
Reads  data/open_air/*/freeway.json (carriageways with bridge), data/red_line/ground/tiles.json and near_s*.npz,
       assets/sf/road_traffic.json (where the car lanes run: their places, not their heights, which follow this ground)
Writes the near_s*.npz that change, and their stamps
"""
import json
import sys

import numpy as np
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import cKDTree

import red_line_ground as rg

EDGE_M = 6.0    # past a deck's side, where the ground is read: about half a 10 m cell, past the hump the fill makes
LEAST_M = 0.05  # a smaller drop is not worth a tile (drawn_bed_ground.LEAST_M)
UNDER_M = 10.0  # from a car lane under a deck: one cell (rg.CELL_M), so the cells the lane crosses come down
BELOW_M = 1.0   # a lane point this far under the deck's road passes under it; nearer, it is on the deck or its ramp
LANES = rg.bc.ROOT / "assets" / "sf" / "road_traffic.json"


def decks() -> list[dict]:
    """Every deck the freeway plans draw, with its points (n, 2), across-direction (n, 2) and width."""
    out = []
    for path in sorted((rg.bc.DATA / "open_air").glob("*/freeway.json")):
        for c in json.loads(path.read_text())["carriageways"]:
            if not c["bridge"] or len(c["points"]) < 2:
                continue
            p = np.array([q[:2] for q in c["points"]], float)
            t = np.gradient(p, axis=0)
            left = np.column_stack([-t[:, 1], t[:, 0]]) / np.maximum(np.hypot(*t.T), 1e-9)[:, None]
            out.append({"way": c["osm_way"], "points": p, "left": left, "width": float(c["width"]),
                        "z": np.array([q[2] for q in c["points"]], float)})
    return out


def straight_under(xy: np.ndarray, ground, deck: dict) -> np.ndarray:
    """The height of the straight line across the deck under each point xy (n, 2); NaN for points not under the deck or
    EDGE_M past its sides, or past its ends. ground: a height at (n, 2) points."""
    p, left, half = deck["points"], deck["left"], deck["width"] / 2 + EDGE_M
    i = cKDTree(p).query(xy)[1]
    rel = xy - p[i]
    off = np.einsum("ij,ij->i", rel, left[i])
    along = np.einsum("ij,ij->i", rel, left[i][:, ::-1] * [1, -1])  # left turned back to the way the deck runs
    past_end = (i == 0) & (along < -1e-6) | (i == len(p) - 1) & (along > 1e-6)
    inside = (np.abs(off) < half) & ~past_end
    a, b = ground(p[i] - left[i] * half), ground(p[i] + left[i] * half)
    return np.where(inside, a + (b - a) * (off + half) / (2 * half), np.nan)


def lanes_under(deck: dict, lanes: np.ndarray) -> np.ndarray:
    """The car lane points (n, 2) under the deck, more than BELOW_M under its road. lanes: (n, 3)."""
    d, i = cKDTree(deck["points"]).query(lanes[:, :2])
    off = np.einsum("ij,ij->i", lanes[:, :2] - deck["points"][i], deck["left"][i])
    return lanes[(np.abs(off) < deck["width"] / 2) & (d < deck["width"]) & (lanes[:, 2] < deck["z"][i] - BELOW_M), :2]


def let_down(verts: np.ndarray, ground, all_decks: list[dict], kind: np.ndarray, outside: np.ndarray, lanes: np.ndarray) -> np.ndarray:
    """The corners' new heights: under each deck, near the car lanes that pass under it, the straight line where it is
    lower; our bed and our tunnels hold. lanes: the car lane points (n, 3)."""
    z = verts[:, 2].copy()
    for deck in all_decks:
        under = lanes_under(deck, lanes)
        if not len(under):
            continue
        near = (cKDTree(deck["points"]).query(verts[:, :2])[0] < deck["width"] + EDGE_M) & (cKDTree(under).query(verts[:, :2])[0] < UNDER_M)
        if not near.any():
            continue
        k = np.flatnonzero(near)
        line = straight_under(verts[k, :2], ground, deck)
        z[k] = np.where(np.isfinite(line) & (line < z[k] - LEAST_M), line, z[k])
    hold = (kind == "tunnel") & (outside <= 2 * rg.CELL_M) | (outside <= 0)
    return np.where(hold, verts[:, 2], z)


def check() -> None:
    x, y = (a.ravel() for a in np.meshgrid(np.arange(-50, 51, 10.0), np.arange(-50, 51, 10.0)))
    flat = -2.0 + 0.01 * x  # gently sloping ground
    hump = np.where(np.abs(y) <= 5, 1.5, 0.0)  # filled in under a deck that runs along x at y 0, 16 m wide
    verts = np.column_stack([x, y, flat + hump])
    deck = {"way": 1, "points": np.column_stack([np.arange(-40, 41, 10.0), np.zeros(9)]), "left": np.tile([0.0, 1.0], (9, 1)), "width": 16.0}
    ground = LinearNDInterpolator(verts[:, :2], verts[:, 2])
    open_ = np.full(len(x), "open", object), np.full(len(x), 50.0)
    deck["z"] = np.full(9, 2.2)
    lanes = np.column_stack([np.zeros(11), np.arange(-50, 51, 10.0), np.full(11, -2.0)])  # a street crossing under at x 0
    assert (let_down(verts, ground, [deck], *open_, lanes[:0]) == verts[:, 2]).all(), "with no lane under it, nothing moves"
    z = let_down(verts, ground, [deck], *open_, lanes)
    under = (np.abs(y) <= 10) & (np.abs(x) < 10)
    assert np.allclose(z[under], flat[under]), "under the deck, by the street, the ground runs straight between its sides"
    assert (z[~under] == verts[~under, 2]).all(), "nothing moves away from the street or the deck"
    assert (z <= verts[:, 2]).all(), "it only goes down"
    hill = np.column_stack([x, y, flat + np.where(np.abs(y) <= 30, 1.5, 0.0)])
    z = let_down(hill, LinearNDInterpolator(hill[:, :2], hill[:, 2]), [deck], *open_, lanes)
    assert np.allclose(z, hill[:, 2]), "a hill wider than the deck stays"
    bed = np.full(len(x), "open", object), np.zeros(len(x))
    assert (let_down(verts, ground, [deck], *bed, lanes) == verts[:, 2]).all(), "our bed holds"
    tunnel = np.full(len(x), "tunnel", object), np.full(len(x), 5.0)
    assert (let_down(verts, ground, [deck], *tunnel, lanes) == verts[:, 2]).all(), "the ground over our tunnel holds"
    high = lanes + [0, 0, 3.5]  # the deck's own ramp, 0.3 m under its road
    assert (let_down(verts, ground, [deck], *open_, high) == verts[:, 2]).all(), "a lane on the deck is not under it"


def main() -> None:
    unknown = [a for a in sys.argv[1:] if a.startswith("-") and a not in ("--dry", "--check")]
    if unknown:
        raise SystemExit(f"unknown option {unknown[0]}\n{__doc__}")
    if "--check" in sys.argv:
        check()
        print("deck_ground checks pass")
        return
    names = [t["name"] for t in json.loads((rg.OUT / "tiles.json").read_text())["tiles"] if t["name"].startswith("near")]
    tiles = {n: dict(np.load(rg.OUT / f"{n}.npz")) for n in names}
    verts = np.concatenate([t["verts"] for t in tiles.values()]).astype(float)
    all_decks = decks()
    # read the ground only near the decks: an interpolator over every tile is slow
    reach = max(d["width"] for d in all_decks) + 3 * EDGE_M
    close = cKDTree(np.concatenate([d["points"] for d in all_decks])).query(verts[:, :2])[0] < reach
    k = np.flatnonzero(close)
    ground = LinearNDInterpolator(verts[k, :2], verts[k, 2])
    _, _, outside, kind, _ = rg.Line().measure(verts[k, :2])
    z = verts[:, 2].copy()
    lanes = np.concatenate([np.array(c["points"], float).reshape(-1, 4)[:, :3] for c in json.loads(LANES.read_text())["lanes"]])
    z[k] = let_down(verts[k], ground, all_decks, kind, outside, lanes)
    at = 0
    for n, t in tiles.items():
        count = len(t["verts"])
        new = z[at:at + count]
        moved = new < t["verts"][:, 2] - 1e-3
        at += count
        if not moved.any():
            continue
        rg.bc.log(f"  {n}: {moved.sum()} corners let down under decks, most {float((t['verts'][:, 2] - new).max()):.2f} m")
        if "--dry" in sys.argv:
            continue
        np.savez_compressed(rg.OUT / f"{n}.npz", **{**t, "verts": np.column_stack([t["verts"][:, :2], new]).astype(np.float32)})
        info = json.loads((rg.OUT / f"{n}.json").read_text())
        rg.stamp(rg.OUT / f"{n}.npz", rg.Path(rg.__file__), info["s0"] - rg.NEAR_M, info["s1"] + rg.NEAR_M)


if __name__ == "__main__":
    main()
