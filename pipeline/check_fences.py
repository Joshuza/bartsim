# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy"]
# ///
"""Every fence in the shipped models, against what is drawn round it.

A fence is any part whose material is chain link or a fence's steel (FENCE). For each fence this reports:
  floating   a post's foot hangs more than FLOAT_M over the highest surface drawn under it, or over nothing at all
  buried     a surface lies between BURY_M and SEEK_M over a post's foot: the fence stands under a platform, deck or slope
  bed        a post stands on a track bed: the surface under its foot is ballast, ties or a trackbed (BED)
  through    a panel runs through a wall, column, stair or platform edge: an upright face of another part crosses it
             away from the panel's ends, at the panel's height
  double     a panel has another fence's panel along the same edge, within DOUBLE_M to its side, for DOUBLE_LENGTH_M or more
The surface is every other part of every model, leaves, weeds and wires left out (NOT_SURFACE).
Counts come per model file, which is one stretch of one builder (models.d's name says which).

Run:  uv run pipeline/check_fences.py                  every model of assets/sf/models.d
      uv run pipeline/check_fences.py --near X Y R     only fences within R metres of (X east, Y north)
      uv run pipeline/check_fences.py --json FILE      also write every fault found, with its place
      uv run pipeline/check_fences.py --self-check     check this script on fences made up for it
Exits 1 when a fence is floating, buried, on a bed, through something or doubled.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_track import read_glb  # noqa: E402
from drawn_surface import FENCE, NOT_SURFACE, cross_at, heights_at, parts, segment  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
PANEL = re.compile(r"chain|^oa_wall_fence|^stn_mb_fence|^lineside_fence")  # the mesh itself, not its posts and rails
BED = re.compile(r"ballast|tie|sleeper|fastener|trackbed|_bed\b|^stn_lt_|steel_running|rail_head|stn_mb_rail", re.I)
POST_CELL_M = 0.25   # a fence's corners this close in plan are one post
POST_LEAST_H = 0.8   # shorter than this, a group of corners is a rail or a kerb, not a post
FLOAT_M = 0.15       # a foot this high over the ground shows a gap from a few metres off
BURY_M = 0.4         # the ground may cover a foot by this much (a post is set in a footing)
SEEK_M = 3.0         # surfaces this far over a foot count when looking for one it stands under
END_M = 0.3          # a wall that meets a panel this near its end is where the fence ends on it
CROSS_LEAST_M = 0.3  # an upright face must overlap the panel by this much in height to go through it
DOUBLE_M, DOUBLE_LENGTH_M, DOUBLE_ANGLE = 1.5, 3.0, np.radians(10)




def posts(tris: np.ndarray) -> np.ndarray:
    """(x, y, foot, top) of each upright group of a fence's corners."""
    c = tris.reshape(-1, 3)
    cell = np.round(c[:, :2] / POST_CELL_M).astype(np.int64)
    key = cell[:, 0] * 100_000_000 + cell[:, 1]
    order = np.argsort(key, kind="stable")
    key, c = key[order], c[order]
    start = np.r_[0, np.nonzero(np.diff(key))[0] + 1]
    low, high = np.minimum.reduceat(c[:, 2], start), np.maximum.reduceat(c[:, 2], start)
    xy = np.add.reduceat(c[:, :2], start) / np.diff(np.r_[start, len(c)])[:, None]
    tall = high - low >= POST_LEAST_H
    return np.column_stack([xy[tall], low[tall], high[tall]])




def panels(tris: np.ndarray) -> np.ndarray:
    """(x0, y0, x1, y1, bottom, top) of each upright face of chain link, its two triangles as one."""
    out = []
    for t in tris:
        a, b, n = segment(t)
        if n < 0.2 or np.ptp(t[:, 2]) < POST_LEAST_H:
            continue
        a, b = (a, b) if (a[0], a[1]) <= (b[0], b[1]) else (b, a)
        out.append([a[0], a[1], b[0], b[1], t[:, 2].min(), t[:, 2].max()])
    return np.unique(np.round(np.array(out), 2), axis=0) if out else np.zeros((0, 6))




def crosses(p: np.ndarray, walls: np.ndarray) -> np.ndarray:
    """For each panel, whether an upright face (x0, y0, x1, y1, bottom, top) crosses it away from its ends."""
    if not len(walls) or not len(p):
        return np.zeros(len(p), bool)
    tree = cKDTree((walls[:, :2] + walls[:, 2:4]) / 2)
    reach = float(np.linalg.norm(walls[:, 2:4] - walls[:, :2], axis=1).max() / 2)
    return np.array([cross_at(r[:2], r[2:4], r[4], r[5], walls, tree, reach, END_M, CROSS_LEAST_M) for r in p], bool)


def doubled(p: np.ndarray, owner: np.ndarray) -> np.ndarray:
    """For each panel, whether another fence's panel runs along it (two panels of one fence never count)."""
    hit = np.zeros(len(p), bool)
    if len(p) < 2:
        return hit
    mid = (p[:, :2] + p[:, 2:4]) / 2
    d = p[:, 2:4] - p[:, :2]
    length = np.linalg.norm(d, axis=1)
    u = d / np.maximum(length, 1e-9)[:, None]
    for i, j in cKDTree(mid).query_pairs(DOUBLE_M + length.max() / 2):
        if owner[i] == owner[j] or abs(u[i] @ u[j]) < np.cos(DOUBLE_ANGLE):
            continue
        q = mid[j] - mid[i]
        if abs(u[i, 0] * q[1] - u[i, 1] * q[0]) > DOUBLE_M:
            continue
        a = (p[j, :2] - p[i, :2]) @ u[i], (p[j, 2:4] - p[i, :2]) @ u[i]
        if min(length[i], max(a)) - max(0.0, min(a)) >= min(DOUBLE_LENGTH_M, length[i], length[j]) - 1e-6:
            hit[i] = hit[j] = True
    return hit


def fences_of(models: list[dict], assets: Path) -> tuple[list[dict], np.ndarray, np.ndarray, dict]:
    """The models that hold fences, their posts (owner, x, y, foot, top) and panels (owner, x0, y0, x1, y1, bottom, top)."""
    owners, post_rows, panel_rows, cache = [], [], [], {}
    for e in models:
        path = assets / e["url"].removeprefix("sf/")
        if path.suffix != ".glb" or not path.exists():
            continue
        doc, _ = read_glb(path)
        if not any(FENCE.search(m.get("name", "")) for m in doc.get("materials", [])):
            continue
        cache[e["url"]] = parts(path)
        o = len(owners)
        owners.append(e)
        for name, t in cache[e["url"]]:
            if FENCE.search(name):
                post_rows += [(o, *r) for r in posts(t)]
                if PANEL.search(name):
                    panel_rows += [(o, *r) for r in panels(t)]
    return owners, np.array(post_rows, float).reshape(-1, 5), np.array(panel_rows, float).reshape(-1, 7), cache


def check(models: list[dict], near: tuple[float, float, float] | None = None, assets: Path = SF) -> dict:
    owners, P, Q, cache = fences_of(models, assets)
    if near:
        P = P[np.hypot(P[:, 1] - near[0], P[:, 2] - near[1]) < near[2]]
        Q = Q[np.hypot((Q[:, 1] + Q[:, 3]) / 2 - near[0], (Q[:, 2] + Q[:, 4]) / 2 - near[1]) < near[2]]
    under = np.full(len(P), -np.inf)   # the highest surface at or under each foot (up to BURY_M over it)
    over = np.full(len(P), -np.inf)    # the highest surface over a foot by more than BURY_M, up to SEEK_M
    under_mat = np.full(len(P), "", object)
    walls = []
    if len(P):
        tree = cKDTree(P[:, 1:3])
        lo, hi = P[:, 1:3].min(0) - 5, P[:, 1:3].max(0) + 5
        for e in models:
            path = assets / e["url"].removeprefix("sf/")
            if path.suffix != ".glb" or not path.exists():
                continue
            for name, t in cache.get(e["url"]) or parts(path):
                if FENCE.search(name) or NOT_SURFACE.search(name) or not len(t):
                    continue
                keep = (t[..., 0].max(1) >= lo[0]) & (t[..., 1].max(1) >= lo[1]) & (t[..., 0].min(1) <= hi[0]) & (t[..., 1].min(1) <= hi[1])
                t = t[keep]
                if not len(t):
                    continue
                n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
                nz = np.abs(n[:, 2]) / np.maximum(np.linalg.norm(n, axis=1), 1e-12)
                for i, z, _ in heights_at(t[nz > 0.3], P[:, 1:3], tree):
                    foot = P[i, 3]
                    if z <= foot + BURY_M:
                        if z > under[i]:
                            under[i], under_mat[i] = z, name
                    elif z <= foot + SEEK_M:
                        over[i] = max(over[i], z)
                for w in t[nz < 0.2]:
                    a, c, n2 = segment(w)
                    if n2 > 0.05 and np.ptp(w[:, 2]) > CROSS_LEAST_M:
                        walls.append([a[0], a[1], c[0], c[1], w[:, 2].min(), w[:, 2].max()])
    floating = P[:, 3] - under > FLOAT_M
    buried = over > -np.inf
    bed = np.array([bool(BED.search(m)) for m in under_mat], bool) & ~floating
    W = np.array(walls, float).reshape(-1, 6)
    if len(Q) and len(W):  # only the faces near some panel matter
        mid = (W[:, :2] + W[:, 2:4]) / 2
        W = W[cKDTree((Q[:, 1:3] + Q[:, 3:5]) / 2).query(mid, distance_upper_bound=60)[0] < np.inf]
    through = crosses(Q[:, 1:], W)
    double = doubled(Q[:, 1:], Q[:, 0])
    rows: dict[int, dict] = defaultdict(lambda: defaultdict(int))
    faults = []
    for i in range(len(P)):
        o = int(P[i, 0])
        rows[o]["posts"] += 1
        for kind, bad in (("floating", floating[i]), ("buried", buried[i]), ("bed", bed[i])):
            if bad:
                rows[o][kind] += 1
                faults.append({"kind": kind, "model": owners[o]["url"], "xy": P[i, 1:3].round(1).tolist(), "foot": round(float(P[i, 3]), 2),
                               "under": None if under[i] == -np.inf else round(float(under[i]), 2), "over": None if over[i] == -np.inf else round(float(over[i]), 2), "on": under_mat[i]})
    for i in range(len(Q)):
        o = int(Q[i, 0])
        rows[o]["panels"] += 1
        for kind, bad in (("through", through[i]), ("double", double[i])):
            if bad:
                rows[o][kind] += 1
                faults.append({"kind": kind, "model": owners[o]["url"], "xy": ((Q[i, 1:3] + Q[i, 3:5]) / 2).round(1).tolist()})
    table = [{"model": owners[o]["url"], "name": owners[o].get("name"), "s0": owners[o].get("s0"), **dict(r)} for o, r in sorted(rows.items())]
    return {"table": table, "faults": faults}


KINDS = ("floating", "buried", "bed", "through", "double")


def print_table(result: dict) -> int:
    print(f"{'model':60s} {'posts':>6s} {'panels':>6s} " + " ".join(f"{k:>8s}" for k in KINDS))
    total: dict[str, int] = defaultdict(int)
    for r in result["table"]:
        for k in ("posts", "panels", *KINDS):
            total[k] += r.get(k, 0)
        if any(r.get(k) for k in KINDS):
            print(f"{r['model'][:60]:60s} {r.get('posts', 0):6d} {r.get('panels', 0):6d} " + " ".join(f"{r.get(k, 0):8d}" for k in KINDS))
    print(f"{'all ' + str(len(result['table'])) + ' models with fences':60s} {total['posts']:6d} {total['panels']:6d} " + " ".join(f"{total[k]:8d}" for k in KINDS))
    return sum(total[k] for k in KINDS)


def self_check() -> None:
    """Posts and panels of made-up fences, a wall across one, one beside another, and heights under points."""
    def quad(x0: float, y0: float, x1: float, y1: float, z0: float, z1: float) -> np.ndarray:
        a, b, c, d = [x0, y0, z0], [x1, y1, z0], [x1, y1, z1], [x0, y0, z1]
        return np.array([[a, b, c], [a, c, d]], float)
    assert len(posts(np.r_[quad(0, 0, 5, 0, 0, 1.8), quad(5, 0, 10, 0, 0, 1.8)])) == 3, "three posts on a two-panel fence"
    assert len(panels(quad(0, 0, 5, 0, 0, 1.8))) == 1, "a quad's two triangles are one panel"
    p = panels(quad(0, 0, 10, 0, 0, 1.8))
    assert crosses(p, np.array([[5, -1, 5, 1, 0, 3]], float)).tolist() == [True], "a wall across the middle goes through"
    assert crosses(p, np.array([[10, -1, 10, 1, 0, 3]], float)).tolist() == [False], "a wall at the end is where it stops"
    assert crosses(p, np.array([[5, -1, 5, 1, 2.5, 3]], float)).tolist() == [False], "a wall over its top does not"
    two = np.r_[panels(quad(0, 0, 10, 0, 0, 1.8)), panels(quad(0, 0.8, 10, 0.8, 0, 1.2))]
    assert doubled(two, np.array([0, 1])).tolist() == [True, True], "a second fence 0.8 m beside the first doubles it"
    assert doubled(two, np.array([0, 0])).tolist() == [False, False], "one fence's own panels never double it"
    floor = np.array([[[-50, -50, 0], [50, -50, 0], [50, 50, 0]], [[-50, -50, 0], [50, 50, 0], [-50, 50, 0]]], float)
    xy = np.array([[0.0, 0.0], [60.0, 0.0]])
    assert {(i, round(z, 2)) for i, z, _ in heights_at(floor, xy, cKDTree(xy))} == {(0, 0.0)}, "only the point over the floor has a height"
    print("self-check passed")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--near", nargs=3, type=float, metavar=("X", "Y", "R"))
    ap.add_argument("--json", type=Path)
    ap.add_argument("--assets", type=Path, default=SF)
    ap.add_argument("--self-check", action="store_true")
    a = ap.parse_args()
    if a.self_check:
        self_check()
        return 0
    models = [json.loads(f.read_text()) for f in sorted((a.assets / "models.d").glob("*.json"))]
    result = check(models, tuple(a.near) if a.near else None, a.assets)
    bad = print_table(result)
    if a.json:
        a.json.write_text(json.dumps(result, indent=1) + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
