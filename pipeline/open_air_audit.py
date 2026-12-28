"""How far are the drawn roofs from the lidar? Rasters each near building's roof triangles (the
very ones build_open_air.py draws, from plan_s<a>.npz) onto the 0.5 m lidar grid and compares
them cell by cell inside the footprint, 1 m in from its edge, as berkeley-campus audits its bake
(pipeline/audit/geometry.py). The measure is the share of roof area more than TOL_M off.

  tools/lidar/.venv/bin/python pipeline/open_air_audit.py --stretch glen_park [--top 15]

"clear of trees" leaves out leafy cells (a crown over a roof is not the roof's error). Buildings the
lidar did not see (source "osm": built after it was flown, as 1666 7th Street in West Oakland, or
hidden) take their height from OSM tags; they are counted apart, as the lidar cannot judge them.
Writes data/open_air/<stretch>/audit.json and prints the worst buildings by wrong volume.
"""
from __future__ import annotations

import argparse
import json

import numpy as np
import shapely
from scipy import ndimage
from shapely.geometry import Polygon

import open_air_data as oa
import open_air_roofs as roofs
from open_air_plan import LEAFY_SPLIT, Tile

TOL_M = 2.5


def drawn(tris: np.ndarray, shape: tuple[int, int], x0: float, y0: float, cell: float) -> np.ndarray:
    """Highest triangle over each cell centre (NaN where none)."""
    H = np.full(shape, -np.inf, np.float32)
    for a, b, c in tris.astype(np.float64):
        lo, hi = np.minimum(np.minimum(a, b), c), np.maximum(np.maximum(a, b), c)
        i0, i1 = max(int(np.ceil((lo[0] - x0) / cell - 0.5)), 0), min(int(np.floor((hi[0] - x0) / cell - 0.5)), shape[1] - 1)
        j0, j1 = max(int(np.ceil((lo[1] - y0) / cell - 0.5)), 0), min(int(np.floor((hi[1] - y0) / cell - 0.5)), shape[0] - 1)
        if i1 < i0 or j1 < j0:
            continue
        X = x0 + (np.arange(i0, i1 + 1) + 0.5) * cell
        Y = (y0 + (np.arange(j0, j1 + 1) + 0.5) * cell)[:, None]
        det = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(det) < 1e-9:
            continue
        u = ((b[1] - c[1]) * (X - c[0]) + (c[0] - b[0]) * (Y - c[1])) / det
        v = ((c[1] - a[1]) * (X - c[0]) + (a[0] - c[0]) * (Y - c[1])) / det
        z = np.where((u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6), u * a[2] + v * b[2] + (1 - u - v) * c[2], -np.inf)
        np.maximum(H[j0:j1 + 1, i0:i1 + 1], z.astype(np.float32), out=H[j0:j1 + 1, i0:i1 + 1])
    return np.where(np.isfinite(H), H, np.nan)


def audit_tile(out, a: float) -> list[dict]:
    plan = json.loads((out / f"plan_s{a:.0f}.json").read_text())
    geo = np.load(out / f"plan_s{a:.0f}.npz")
    tile = Tile(out / f"lidar_s{a:.0f}.npz")
    box, cell = tile.near_box, tile.cell
    leafy = np.repeat(np.repeat(tile.multi, 2, 0), 2, 1)
    leafy = np.pad(leafy, ((0, tile.dsm.shape[0] - leafy.shape[0]), (0, tile.dsm.shape[1] - leafy.shape[1])), mode="edge")
    leafy = ndimage.binary_dilation(leafy > LEAFY_SPLIT, iterations=2)
    rows = []
    for k, b in enumerate(plan["buildings"]):
        if b["band"] != "near" or b["source"] != "lidar":
            continue
        p = Polygon(b["outline"], b["holes"]).buffer(-1.0)
        if p.is_empty or p.area < 30:
            continue
        sel = (geo["owner"] == k) & np.isin(geo["part"], [roofs.ROOF, roofs.UNIT])
        x0, y0, x1, y1 = p.bounds
        c0, r0 = int((x0 - box[0]) / cell), int((y0 - box[1]) / cell)
        c1, r1 = int((x1 - box[0]) / cell) + 1, int((y1 - box[1]) / cell) + 1
        if c0 < 0 or r0 < 0 or c1 > tile.dsm.shape[1] or r1 > tile.dsm.shape[0]:
            continue
        H = drawn(geo["tris"][sel], (r1 - r0, c1 - c0), box[0] + c0 * cell, box[1] + r0 * cell, cell)
        rr, cc = np.mgrid[r0:r1, c0:c1]
        inside = shapely.contains_xy(p, box[0] + (cc + 0.5) * cell, box[1] + (rr + 0.5) * cell)
        lid = tile.dsm[r0:r1, c0:c1]
        ok = inside & np.isfinite(lid)
        if ok.sum() < 40:
            continue
        off = np.abs(np.nan_to_num(H, nan=b["base"]) - lid)[ok]
        clear = ~leafy[r0:r1, c0:c1][ok]
        rows.append({"id": b["id"], "roof": b["roof"], "area": round(p.area, 1), "bad": float((off > TOL_M).mean()),
                     "bad_clear": float((off[clear] > TOL_M).mean()) if clear.any() else 0.0, "clear_area": float(p.area * clear.mean()),
                     "err": float(off.mean()), "d_track": b["d_track"], "tile": a})
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stretch", required=True, choices=sorted(oa.STRETCHES))
    ap.add_argument("--top", type=int, default=15)
    args = ap.parse_args()
    out = oa.stretch_dir(oa.STRETCHES[args.stretch])
    rows, unseen = [], []
    for key in sorted(json.loads((out / "plan.json").read_text())["tiles"], key=float):
        rows += audit_tile(out, float(key))
        plan = json.loads((out / f"plan_s{float(key):.0f}.json").read_text())
        unseen += [b["id"] for b in plan["buildings"] if b["band"] == "near" and b["source"] != "lidar"]
    A = np.array([r["area"] for r in rows])
    C = np.array([r["clear_area"] for r in rows])
    share = float((A * [r["bad"] for r in rows]).sum() / A.sum())
    share_clear = float((C * [r["bad_clear"] for r in rows]).sum() / max(C.sum(), 1))
    summary = {"buildings": len(rows), "roof_area_m2": round(float(A.sum())), "share_off": round(share, 4), "share_off_clear_of_trees": round(share_clear, 4),
               "over_20pct": int(sum(r["bad"] > 0.2 for r in rows)), "over_40pct": int(sum(r["bad"] > 0.4 for r in rows)), "tolerance_m": TOL_M,
               "not_seen_by_lidar": unseen}
    rows.sort(key=lambda r: -r["area"] * r["err"])
    (out / "audit.json").write_text(json.dumps({"summary": summary, "worst": rows[:50]}, indent=1) + "\n")
    print(f"{args.stretch}: {summary['buildings']} near buildings, {summary['roof_area_m2']} m2 of roof. More than {TOL_M} m off: "
          f"{100 * share:.1f}% of the area ({100 * share_clear:.1f}% clear of trees); {summary['over_20pct']} buildings over 20% wrong, "
          f"{summary['over_40pct']} over 40%. {len(unseen)} near buildings without lidar roofs (outside the near grid or newer than the survey; OSM heights): {', '.join(unseen[:6]) + (' ...' if len(unseen) > 6 else '') or 'none'}")
    print(f"{'worst by wrong volume':24s} {'roof':>9s} {'m2':>7s} {'off%':>5s} {'clear%':>6s} {'err m':>6s} {'track m':>7s}")
    for r in rows[:args.top]:
        print(f"{r['id']:24s} {r['roof']:>9s} {r['area']:7.0f} {100 * r['bad']:5.0f} {100 * r['bad_clear']:6.0f} {r['err']:6.2f} {r['d_track']:7.0f}")


if __name__ == "__main__":
    main()
