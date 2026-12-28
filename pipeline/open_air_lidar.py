"""Lidar height grids for each tile of an open-air stretch, from the USGS 3DEP point cloud.

Run with the lidar environment (laspy with lazrs, shapely), one stretch at a time:
  tools/lidar/.venv/bin/python pipeline/open_air_lidar.py --stretch glen_park
Downloading is a step of its own: first run it with --fetch, which
only fills the caches (octree nodes, DEMs), then the run above finds them on disk.

For every tile (open_air_data.tiles) it streams the Entwine octree nodes that touch the tile, one
node in memory at a time, into two sets of grids in the centerline's frame:
  near  0.5 m cells out to NEAR_M + LIDAR_PAD_M from the track, every octree level:
        dsm   highest return that is not noise (roofs, crowns, poles)
        dtm   mean of the ground returns (class 2), gaps filled from the nearest ground
        ground_n  ground returns per cell (0 where the dtm is filled)
        multi share of returns from pulses that split (leaves let a pulse through, roofs do not),
              per 1 m cell, in percent
        low   lowest return that is not ground (a post's shaft under its lamp; nothing under a wire)
  mid   1 m cells out to MID_M + 40 m, octree levels down to MID_DEPTH only (about one return a
        square metre is plenty for one height per building): dsm and dtm as above.

Alignment (after berkeley-campus pipeline/bake/terrain.py, which measured the Alameda County
lidar 1.15 m east of OpenStreetMap): the horizontal shift of each lidar project against the
OSM footprints is the offset that best overlaps the footprints with returns over 2.5 m above
the ground, found by cross-correlation on the first tile with enough buildings, and subtracted
from every point. The vertical datum is checked against the 3DEP bare-earth DEM, which gave the
centerlines their heights (build_centerline.py): the median of DEM minus lidar ground over flat
cells. Both go into data/open_air/<stretch>/lidar.json.

Where a stretch has several projects, the first covers what it can and the next fill its holes,
moved onto the first's datum by the median difference where both have ground.

Writes data/open_air/<stretch>/lidar_s<a>.npz per tile and lidar.json; the raw octree nodes are
cached in data/open_air/cache/ept/<project>/ (San Francisco's in data/lidar/ept_nodes, which
pipeline/fetch_lidar.py fetched for the first stretch, are used where they are).
"""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import laspy
import numpy as np
import shapely
from scipy import ndimage

import build_centerline as bc
import open_air_data as oa
import red_line_ground as rg

NEAR_CELL, MID_CELL = 0.5, 1.0
FULL_DEPTH = 12  # deeper than any of these projects goes
MID_DEPTH = 8  # about 0.5 m spacing in these projects (fetch_lidar.py: level 10 is about 0.13 m)
NOISE = (7, 18)  # ASPRS low and high noise
GROUND = 2
OLD_SF_NODES = bc.DATA / "lidar" / "ept_nodes"  # fetch_lidar.py's cache of CA_SanFrancisco_1_B23
SHIFT_RANGE_M = 4.0
HAG_STRUCT = 2.5  # returns this far over the ground are structures, for the shift
FLAT_SLOPE = 0.03  # DEM cells flatter than this count for the datum
DATUM_MIN_M = 0.15  # smaller datum differences are left alone (DEM noise)


class Project:
    """One 3DEP project's Entwine Point Tiles: its octree and its cached nodes."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.url = f"{oa.EPT_BASE}/{name}"
        self.dir = oa.CACHE / "ept" / name
        self.meta = json.loads(self._cached("ept.json").read_text())
        self._hier: dict[str, dict] = {}

    def _cached(self, rel: str) -> Path:
        path = self.dir / rel
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(rg.get(f"{self.url}/{rel}"))
        return path

    def node_square(self, key: str) -> tuple[float, float, float]:
        d, x, y, _ = map(int, key.split("-"))
        b = self.meta["bounds"]
        w = (b[3] - b[0]) / 2 ** d
        return b[0] + x * w, b[1] + y * w, w

    def nodes(self, line_merc: np.ndarray, reach_merc: float, depth: int) -> list[str]:
        """Octree nodes with points whose square comes within reach of the track points."""
        tree_pts = shapely.multipoints(line_merc)

        def near(key: str) -> bool:
            x0, y0, w = self.node_square(key)
            return shapely.box(x0, y0, x0 + w, y0 + w).distance(tree_pts) <= reach_merc

        out, todo, seen = [], ["0-0-0-0"], set()
        while todo:
            h = todo.pop()
            if h in seen:
                continue
            seen.add(h)
            for key, n in json.loads(self._cached(f"ept-hierarchy/{h}.json").read_text()).items():
                if int(key.split("-")[0]) > depth or not near(key):
                    continue
                if n == -1:
                    todo.append(key)
                elif n > 0:
                    out.append(key)
        return sorted(set(out))

    def node_path(self, key: str) -> Path:
        old = OLD_SF_NODES / f"{key}.laz"
        if self.name == "CA_SanFrancisco_1_B23" and old.exists():
            return old
        return self._cached(f"ept-data/{key}.laz")


class Grids:
    """Accumulators over a box at one cell size; row 0 is the box's south edge (y0)."""

    def __init__(self, box: tuple[float, ...], cell: float) -> None:
        self.x0, self.y0, self.cell = box[0], box[1], cell
        self.shape = (int(np.ceil((box[3] - box[1]) / cell)), int(np.ceil((box[2] - box[0]) / cell)))
        n = self.shape[0] * self.shape[1]
        self.dsm = np.full(n, -np.inf, np.float32)
        self.gsum = np.zeros(n, np.float64)
        self.gcnt = np.zeros(n, np.uint32)
        self.split = np.zeros(n, np.uint32)  # returns of pulses with more than one return
        self.count = np.zeros(n, np.uint32)
        self.low = np.full(n, np.inf, np.float32)  # lowest return that is not ground: a post's shaft, a crown's underside

    def add(self, xy: np.ndarray, z: np.ndarray, cls: np.ndarray, nret: np.ndarray) -> None:
        c = np.floor((xy[:, 0] - self.x0) / self.cell).astype(np.int64)
        r = np.floor((xy[:, 1] - self.y0) / self.cell).astype(np.int64)
        ok = (c >= 0) & (r >= 0) & (c < self.shape[1]) & (r < self.shape[0]) & ~np.isin(cls, NOISE)
        flat = r[ok] * self.shape[1] + c[ok]
        z, cls, nret = z[ok], cls[ok], nret[ok]
        np.maximum.at(self.dsm, flat, z)
        g = cls == GROUND
        np.add.at(self.gsum, flat[g], z[g])
        np.add.at(self.gcnt, flat[g], 1)
        np.add.at(self.count, flat, 1)
        np.minimum.at(self.low, flat[~g], z[~g])
        np.add.at(self.split, flat[nret > 1], 1)

    def result(self) -> dict[str, np.ndarray]:
        sh = self.shape
        dsm = np.where(np.isfinite(self.dsm), self.dsm, np.nan).reshape(sh)
        gcnt = self.gcnt.reshape(sh)
        dtm = np.where(gcnt > 0, self.gsum.reshape(sh) / np.maximum(gcnt, 1), np.nan).astype(np.float32)
        return {"dsm": dsm.astype(np.float32), "dtm": dtm, "ground_n": np.minimum(gcnt, 65535).astype(np.uint16),
                "count": self.count.reshape(sh), "split": self.split.reshape(sh),
                "low": np.where(np.isfinite(self.low), self.low, np.nan).reshape(sh).astype(np.float32)}


def rasterize(line: rg.Line, proj: Project, keys: list[str], grids: list[Grids], shift: tuple[float, float]) -> int:
    """One pass over the nodes (downloaded 8 at a time first), each point into every grid."""
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(proj.node_path, keys))
    n = 0
    for i, key in enumerate(keys):
        las = laspy.read(proj.node_path(key))
        xy = oa.merc_to_local(line, np.asarray(las.x, np.float64), np.asarray(las.y, np.float64)) - shift
        z, cls, nret = np.asarray(las.z, np.float32), np.asarray(las.classification, np.uint8), np.asarray(las.number_of_returns, np.uint8)
        for g in grids:
            g.add(xy, z, cls, nret)
        n += len(z)
        if i % 200 == 0:
            bc.log(f"    {proj.name}: {i}/{len(keys)} nodes, {n / 1e6:.1f}M points")
    return n


def fill(a: np.ndarray) -> np.ndarray:
    """NaN cells take the nearest value (ground under roofs and dense crowns)."""
    bad = np.isnan(a)
    if not bad.any() or bad.all():
        return a
    idx = ndimage.distance_transform_edt(bad, return_distances=False, return_indices=True)
    return a[tuple(idx)]


def footprint_mask(line: rg.Line, st: oa.Stretch, shape: tuple[int, int], x0: float, y0: float, cell: float) -> np.ndarray:
    feet = [shapely.Polygon(f["ring"]) for f in oa.footprints(line, oa.osm(line, st))]
    ys, xs = (np.arange(n) * cell + o + cell / 2 for n, o in ((shape[0], y0), (shape[1], x0)))
    X, Y = np.meshgrid(xs, ys)
    union = shapely.union_all([p.buffer(0) for p in feet if p.area > 20])
    shapely.prepare(union)
    return shapely.contains_xy(union, X, Y)


def measure_shift(mask: np.ndarray, hag: np.ndarray, cell: float) -> tuple[float, float, float, float]:
    """(dx, dy, overlap before, overlap after): how far east and north the lidar's structures sit
    from the footprints. Cross-correlation by FFT, a parabola through the peak for the fraction."""
    hi = (np.nan_to_num(hag) > HAG_STRUCT).astype(np.float32)
    m = mask.astype(np.float32)
    corr = np.real(np.fft.ifft2(np.fft.fft2(hi) * np.conj(np.fft.fft2(m)))) / max(m.sum(), 1)
    corr = np.fft.fftshift(corr)
    cy, cx = corr.shape[0] // 2, corr.shape[1] // 2
    R = int(SHIFT_RANGE_M / cell)
    win = corr[cy - R:cy + R + 1, cx - R:cx + R + 1]
    iy, ix = np.unravel_index(np.argmax(win), win.shape)

    def vertex(a: float, b: float, c: float) -> float:
        d = a - 2 * b + c
        return 0.0 if d >= 0 else 0.5 * (a - c) / d

    fx = vertex(*win[iy, ix - 1:ix + 2]) if 0 < ix < 2 * R else 0.0
    fy = vertex(*win[iy - 1:iy + 2, ix]) if 0 < iy < 2 * R else 0.0
    return (ix - R + fx) * cell, (iy - R + fy) * cell, float(win[R, R]), float(win[iy, ix])


def datum(line: rg.Line, name: str, near: dict, box: tuple[float, ...]) -> tuple[float, int]:
    """Median (3DEP DEM - lidar ground) over flat cells with measured ground, and how many cells."""
    dem, dbox = rg.dem(line, box, 5.0, f"open_air_{name}")
    gy, gx = np.gradient(dem, 5.0)
    rows, cols = dem.shape
    yy, xx = np.mgrid[0:rows, 0:cols]
    pts = np.column_stack([dbox[0] + (xx.ravel() + 0.5) * (dbox[2] - dbox[0]) / cols, dbox[3] - (yy.ravel() + 0.5) * (dbox[3] - dbox[1]) / rows])
    c = ((pts[:, 0] - box[0]) / NEAR_CELL).astype(int)
    r = ((pts[:, 1] - box[1]) / NEAR_CELL).astype(int)
    sh = near["dtm"].shape
    ok = (c >= 0) & (r >= 0) & (c < sh[1]) & (r < sh[0]) & (np.hypot(gx, gy).ravel() < FLAT_SLOPE)
    lid = np.full(len(pts), np.nan)
    lid[ok] = np.where(near["ground_n"][r[ok], c[ok]] > 0, near["dtm"][r[ok], c[ok]], np.nan)
    d = dem.ravel() - lid
    d = d[np.isfinite(d)]
    return (float(np.median(d)) if len(d) else 0.0), int(len(d))


def tile_keys(line: rg.Line, proj: Project, a: float, b: float) -> tuple[list[str], list[str]]:
    """The octree nodes one tile reads from a project: every level near the track, the upper levels out to MID_M."""
    m = (line.s >= a - oa.MID_M) & (line.s <= b + oa.MID_M)
    mt = (line.s >= a - 20) & (line.s <= b + 20)
    stretch = 1 / np.cos(np.radians(line.frame.lat0))  # Mercator metres per metre here
    keys_near = proj.nodes(oa.local_to_merc(line, line.xy[mt][::5]), (oa.NEAR_M + oa.LIDAR_PAD_M + 10) * stretch, FULL_DEPTH)
    keys_mid = proj.nodes(oa.local_to_merc(line, line.xy[m][::10]), (oa.MID_M + 60) * stretch, MID_DEPTH)
    return keys_near, keys_mid


def fetch(line: rg.Line, st: oa.Stretch) -> None:
    """Download every node the stretch's tiles will read, 8 at a time, and each tile's DEM for the datum."""
    for a, b in oa.tiles(line, st):
        rg.dem(line, oa.tile_box(line, a, b, oa.NEAR_M + oa.LIDAR_PAD_M), 5.0, f"open_air_{st.name}_{a:.0f}")
    for name in st.projects:
        proj = Project(name)
        keys = sorted({k for a, b in oa.tiles(line, st) for k in sum(tile_keys(line, proj, a, b), [])})
        bc.log(f"{name}: {len(keys)} nodes")
        with ThreadPoolExecutor(8) as pool:
            for i, _ in enumerate(pool.map(proj.node_path, keys)):
                if i % 500 == 0:
                    bc.log(f"  {i}/{len(keys)}")


def tile_pass(line: rg.Line, st: oa.Stretch, a: float, b: float, shifts: dict) -> tuple[dict, dict, dict]:
    """Near and mid grids for one tile, each project filling the previous ones' holes."""
    near_box = oa.tile_box(line, a, b, oa.NEAR_M + oa.LIDAR_PAD_M)
    mid_box = oa.tile_box(line, a, b, oa.MID_M + 40)
    near_out, mid_out, info = None, None, {}
    for name in st.projects:
        proj = Project(name)
        shift = tuple(shifts.get(name, (0.0, 0.0)))
        near, mid = Grids(near_box, NEAR_CELL), Grids(mid_box, MID_CELL)
        keys_near, keys_mid = tile_keys(line, proj, a, b)
        if not keys_near and not keys_mid:
            continue
        bc.log(f"  {name}: {len(keys_near)} near nodes, {len(keys_mid)} mid nodes")
        # The mid levels are part of the near set too: points from nodes in both go to both grids.
        both = sorted(set(keys_near) & set(keys_mid))
        pts = rasterize(line, proj, both, [near, mid], shift)
        pts += rasterize(line, proj, sorted(set(keys_near) - set(keys_mid)), [near], shift)
        pts += rasterize(line, proj, sorted(set(keys_mid) - set(keys_near)), [mid], shift)
        nr, mr = near.result(), mid.result()
        info[name] = {"points": pts, "near_cover": round(float(np.isfinite(nr["dsm"]).mean()), 3)}
        if near_out is None:
            near_out, mid_out = nr, mr
            continue
        for out, new in ((near_out, nr), (mid_out, mr)):
            both_g = np.isfinite(out["dtm"]) & np.isfinite(new["dtm"])
            off = float(np.median(out["dtm"][both_g] - new["dtm"][both_g])) if both_g.sum() > 200 else 0.0
            hole = ~np.isfinite(out["dsm"])
            hole = ndimage.binary_dilation(hole, iterations=4)  # a little over the hole's edge, so its rim is one survey
            for k in ("dsm", "dtm", "low"):
                out[k] = np.where(hole & np.isfinite(new[k]), new[k] + off, out[k])
            for k in ("ground_n", "count", "split"):
                out[k] = np.where(hole, new[k], out[k])
            info[name]["offset_to_first"] = round(off, 3)
    return near_out, mid_out, {"info": info, "near_box": near_box, "mid_box": mid_box}


def save(path: Path, near: dict, mid: dict, meta: dict, offset: float) -> None:
    """dtm filled and both moved onto the DEM's datum by offset; the split share at 1 m."""
    sh = near["count"].shape
    h, w = sh[0] // 2 * 2, sh[1] // 2 * 2
    two = lambda a: a[:h, :w].reshape(h // 2, 2, w // 2, 2).sum((1, 3))  # noqa: E731
    multi = (100 * two(near["split"]) / np.maximum(two(near["count"]), 1)).astype(np.uint8)
    np.savez_compressed(path, dsm=near["dsm"] + offset, dtm=fill(near["dtm"]) + offset, ground_n=near["ground_n"], multi=multi, low=near["low"] + offset,
                        mid_dsm=mid["dsm"] + offset, mid_dtm=fill(mid["dtm"]) + offset,
                        near_box=np.array(meta["near_box"]), mid_box=np.array(meta["mid_box"]), cells=np.array([NEAR_CELL, MID_CELL]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stretch", required=True, choices=sorted(oa.STRETCHES))
    ap.add_argument("--tile", type=float, help="only the tile starting at this s")
    ap.add_argument("--fetch", action="store_true", help="only download the nodes (run)")
    args = ap.parse_args()
    st = oa.STRETCHES[args.stretch]
    line = rg.Line()
    if args.fetch:
        fetch(line, st)
        return
    out = oa.stretch_dir(st)
    report_path = out / "lidar.json"
    report = json.loads(report_path.read_text()) if report_path.exists() else {"tiles": {}}
    todo = [t for t in oa.tiles(line, st) if args.tile is None or abs(t[0] - args.tile) < 1]
    report.setdefault("shift", {})
    unmeasured = [name for name in st.projects if name not in report["shift"]]
    if unmeasured:
        # Measure each project's shift on the tile with the most buildings near the track among those it
        # covers (on red_north the Contra Costa survey starts where the Alameda ones stop, at s 35500).
        feet = oa.footprints(line, oa.osm(line, st))
        s_feet = line.measure(np.array([f["ring"].mean(0) for f in feet]))[0] if feet else np.zeros(0)
        for name in unmeasured:
            covered = [t for t in oa.tiles(line, st) if tile_keys(line, Project(name), *t)[0]]
            if not covered:
                continue
            busiest = max(covered, key=lambda t: int(((s_feet >= t[0]) & (s_feet < t[1])).sum()))
            bc.log(f"measuring {name}'s shift on the tile s {busiest[0]:.0f} to {busiest[1]:.0f}")
            one = oa.Stretch(st.name, st.s0, st.s1, (name,), st.route)
            near, _, meta = tile_pass(line, one, *busiest, {})
            if near is None:
                continue
            box = meta["near_box"]
            mask = footprint_mask(line, st, near["dsm"].shape, box[0], box[1], NEAR_CELL)
            dx, dy, before, after = measure_shift(mask, near["dsm"] - fill(near["dtm"]), NEAR_CELL)
            report["shift"][name] = {"dx": round(dx, 2), "dy": round(dy, 2), "overlap_before": round(before, 3), "overlap_after": round(after, 3),
                                     "tile": busiest[0]}
            bc.log(f"  {name}: lidar sits {dx:+.2f} m east, {dy:+.2f} m north of the OSM footprints (overlap {before:.3f} -> {after:.3f})")
    shifts = {k: (v["dx"], v["dy"]) for k, v in report["shift"].items()}
    for a, b in todo:
        bc.log(f"tile s {a:.0f} to {b:.0f}")
        near, mid, meta = tile_pass(line, st, a, b, shifts)
        if near is None:
            bc.log("  no lidar here")
            continue
        off, n = datum(line, f"{st.name}_{a:.0f}", near, meta["near_box"])
        if "datum_applied" not in report and n > 500:
            # One offset for the whole stretch, from the first tile with enough flat ground, so tiles meet without a step.
            report["datum_applied"] = round(off, 3) if abs(off) > DATUM_MIN_M else 0.0
        applied = report.get("datum_applied", 0.0)
        save(out / f"lidar_s{a:.0f}.npz", near, mid, meta, applied)
        report["tiles"][f"{a:.0f}"] = {"s0": a, "s1": b, **meta["info"], "datum_measured": round(off, 3), "datum_cells": n,
                                       "ground_cover": round(float((near["ground_n"] > 0).mean()), 3)}
        bc.log(f"  DEM - lidar ground {off:+.2f} m over {n} flat cells; applied {applied:+.2f}")
        report_path.write_text(json.dumps(report, indent=1) + "\n")


if __name__ == "__main__":
    main()
