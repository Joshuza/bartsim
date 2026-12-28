"""The Colma yard beyond the side tracks' reach, as a plain bed of gravel with rails on it.

BART's yard between Colma and Daly City fans out to about 150 m left of the Red Line's northbound track. Within
40 m of it pipeline/red_corridor_tracks.py lays each yard track in full (sleepers, fastenings, a third rail). Further
out the cab sees the yard from 40 m and more away, where the ground's picture only paints it flat on the ground. Here
those far tracks become one low gravel bed over the whole yard with two plain rails on each track, about six
triangles a metre of track, so the cab sees rails standing on gravel where the film shows them.

How:
  1. Every OSM way tagged service=yard is resampled every STEP_M and kept where it lies more than REACH_M left of our
     track (the corridor's reach), within the yard's stretch of the line, and outside the buildings the near tiles
     draw (the yard's sheds are closed boxes in the game, so what lies in them is never seen). The rails start right
     at REACH_M, where the corridor's tracks end; the bed starts a bed's half width further out, so it never lies
     against the corridor tracks' own ballast.
  2. The bed: square cells of CELL_M whose centre lies within BED_HALF_M of a kept track. Its corners stand LIFT_M
     over the game's own near ground (data/red_line/ground/near_s-*.npz), except corners on the bed's edge, which
     sink EDGE_SINK_M into it, so the bed meets the ground in a short slope and never floats or flickers against it.
  3. Each track gets two rails, RAIL_H_M tall, whose foot stands on the ground LIFT_M up, where the bed's full
     cells stand too: a top and two sides each. (Read off the bed's own corners the foot dropped up to 0.17 m
     in edge cells, whose split into triangles is arbitrary, and the rail tops lay in the ballast and flickered.)
  4. Ties: a flat board each, TIE_UP_M over the bed (pipeline/tie_tops.py). Without them the rails lay on bare gravel.

Sources:
  [OSM]   OpenStreetMap railway=subway ways with service=yard (ODbL), cached in data/osm/peninsula_bart.json
  [AREMA] the rail head and gauge: build_track.py's 1676 mm gauge and 115 RE rail
ASSUMED: the yard's gravel lies at the near ground's height. The lidar puts the yard 0.7 to 1.1 m under our rail,
which the near ground follows.

Run:   python3 pipeline/far_yard.py [--out FOLDER]
Reads  assets/sf/centerline_red.json, data/osm/peninsula_bart.json, data/red_line/ground/near_s-*.npz
Writes FOLDER/yard_colma.npz (default data/red_line/corridor/): verts, faces, material per face, uv per corner;
       blender/build_far_yard.py makes the model from it.
"""
from __future__ import annotations

import argparse
import json
import re
from collections.abc import Callable
from pathlib import Path

import numpy as np
from matplotlib.path import Path as Outline
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import cKDTree

import build_centerline as bc
import red_corridor_tracks as corridor
import tie_tops

GROUND = bc.DATA / "red_line" / "ground"
OUT = bc.DATA / "red_line" / "corridor"
S_RANGE = (-5300.0, -4600.0)  # the yard's stretch of our track
REACH_M = 40.0      # red_corridor_tracks.py REACH_M: nearer than this the corridor lays the track in full
STEP_M = 3.0
CELL_M = 2.0
BED_HALF_M = 2.6    # build_track.py BALLAST_TOE_HALF_W
LIFT_M, EDGE_SINK_M = 0.25, 0.10
GAUGE_M, HEAD_M, RAIL_H_M = 1.676, 0.07, 0.17  # [AREMA] build_track.py: rail centres 0.873 m either side
BUDGET_TRIANGLES = 60_000  # ASSUMED: the most triangles for the whole yard, seen at s -4800
TIE_UP_M = 0.05  # the ties' tops over the bed, as build_track.py's stand
BALLAST, RAIL_TOP, RAIL_SIDE, TIE = 0, 1, 2, 3  # material indices, named in blender/build_far_yard.py


def red_frame() -> tuple[np.ndarray, cKDTree]:
    """Our track's points and their search tree, as the corridor reads them."""
    pts, _, tree = corridor.red_frame()
    return pts, tree


def to_sl(red: tuple[np.ndarray, cKDTree], xy: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """s along our track and l metres left of it, for each point: the corridor's own measure, so REACH_M means
    the same here as there."""
    return corridor.to_sl(*red, xy)


def near_tiles() -> list[Path]:
    """The near ground tiles beside the yard (the line passes over itself elsewhere), without their _mouth, _paint and _streets parts."""
    tiles = []
    for f in sorted(GROUND.glob("near_s-*.npz")):
        span = json.loads(f.with_suffix(".json").read_text()) if re.fullmatch(r"near_s-\d+\.npz", f.name) else None
        if span and span["s1"] > S_RANGE[0] - 500 and span["s0"] < S_RANGE[1] + 500:
            tiles.append(f)
    return tiles


def sheds() -> list[Outline]:
    """Every building those tiles draw."""
    return [Outline(np.array(b["outline"])) for f in near_tiles()
            for b in json.loads(f.with_suffix(".json").read_text()).get("buildings", []) if "outline" in b]


def in_shed(shed: list[Outline], xy: np.ndarray) -> np.ndarray:
    """Whether each point lies inside one of the buildings."""
    return np.any([o.contains_points(xy) for o in shed], axis=0) if shed else np.zeros(len(xy), bool)


def yard_tracks(red: tuple[np.ndarray, cKDTree], shed: list[Outline], beyond_m: float) -> list[np.ndarray]:
    """The yard ways more than beyond_m left of our track, resampled: one (n, 2) array of east, north per kept run."""
    frame = bc.Frame(*bc.ORIGIN)
    elements = json.loads((bc.DATA / "osm" / "peninsula_bart.json").read_text())["elements"]
    nodes = {e["id"]: (e["lat"], e["lon"]) for e in elements if e["type"] == "node"}
    runs = []
    for way in (e for e in elements if e["type"] == "way" and e.get("tags", {}).get("service") == "yard"):
        xy = frame.en([nodes[n] for n in way["nodes"] if n in nodes])
        if len(xy) < 2:
            continue
        xy = bc.resample(xy, np.arange(0.0, bc.arclength(xy)[-1] + 1e-6, STEP_M))
        s, l = to_sl(red, xy)
        keep = (l > beyond_m) & (s > S_RANGE[0]) & (s < S_RANGE[1])
        keep &= ~in_shed(shed, xy)
        edges = np.flatnonzero(np.diff(np.r_[0, keep.astype(int), 0]))
        runs += [xy[a:b] for a, b in zip(edges[::2], edges[1::2]) if b - a >= 2]
    return runs


def near_ground() -> LinearNDInterpolator:
    """The game's own near ground under the yard, as height by east, north."""
    v = np.concatenate([np.load(f)["verts"] for f in near_tiles()]).astype(float)
    return LinearNDInterpolator(v[:, :2], v[:, 2])


def bed(runs: list[np.ndarray], ground: LinearNDInterpolator, shed: list[Outline]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The gravel bed: verts, quad faces and per-corner uv (metres, for the shared ballast picture)."""
    track = cKDTree(np.concatenate(runs))
    lo = np.floor(np.concatenate(runs).min(0) / CELL_M) * CELL_M - CELL_M
    hi = np.ceil(np.concatenate(runs).max(0) / CELL_M) * CELL_M + CELL_M
    nx, ny = ((hi - lo) / CELL_M).astype(int)
    centres = lo + (np.stack(np.meshgrid(np.arange(nx), np.arange(ny), indexing="ij"), -1) + 0.5) * CELL_M
    flat = centres.reshape(-1, 2)
    inside = ((track.query(flat)[0] < BED_HALF_M) & ~in_shed(shed, flat)).reshape(nx, ny)
    corner = np.zeros((nx + 1, ny + 1), int)  # cells touching each corner that are in the bed
    for dx in (0, 1):
        for dy in (0, 1):
            corner[dx:dx + nx, dy:dy + ny] += inside
    used = corner > 0
    index = -np.ones(used.shape, int)
    index[used] = np.arange(used.sum())
    gx, gy = np.nonzero(used)
    xy = lo + np.column_stack([gx, gy]) * CELL_M
    z = ground(xy) + np.where(corner[used] == 4, LIFT_M, -EDGE_SINK_M)
    cx, cy = np.nonzero(inside)
    faces = np.column_stack([index[cx, cy], index[cx + 1, cy], index[cx + 1, cy + 1], index[cx, cy + 1]])
    return np.column_stack([xy, z]), faces, xy - lo


def rails(runs: list[np.ndarray], height: Callable[[np.ndarray], np.ndarray]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Two rails per track, their foot at height(xy): a top and two sides each, as quads; and each face's material."""
    verts, faces, mats = [], [], []
    for xy in runs:
        t = np.gradient(xy, axis=0)
        n = np.column_stack([-t[:, 1], t[:, 0]]) / np.linalg.norm(t, axis=1)[:, None]
        foot = height(xy)
        for side in (1, -1):
            centre = xy + n * side * (GAUGE_M + HEAD_M) / 2
            corners = [(-HEAD_M / 2, 0.0), (-HEAD_M / 2, RAIL_H_M), (HEAD_M / 2, RAIL_H_M), (HEAD_M / 2, 0.0)]
            first = sum(len(v) for v in verts)
            ring = [np.column_stack([centre + n * a, foot + u]) for a, u in corners]
            verts.append(np.stack(ring, 1).reshape(-1, 3))  # point by point, four corners each
            k = np.arange(len(xy) - 1)[:, None] * 4 + first
            for c, mat in ((0, RAIL_SIDE), (1, RAIL_TOP), (2, RAIL_SIDE)):
                faces.append(np.column_stack([k + c, k + c + 4, k + c + 5, k + c + 1]).reshape(-1, 4))
                mats.append(np.full(len(k), mat))
    return np.concatenate(verts), np.concatenate(faces), np.concatenate(mats)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=OUT)
    out = ap.parse_args().out
    red = red_frame()
    shed = sheds()
    runs = yard_tracks(red, shed, REACH_M)  # the rails go on from where the corridor's tracks end
    ground = near_ground()
    bv, bf, buv = bed(yard_tracks(red, shed, REACH_M + BED_HALF_M), ground, shed)  # off the corridor's ballast
    rv, rf, rm = rails(runs, lambda xy: ground(xy) + LIFT_M)
    ties = np.concatenate(tie_tops.lay([(np.column_stack([r, ground(r) + LIFT_M + TIE_UP_M]), True) for r in runs], tie_tops.BART))
    if np.isnan(bv[:, 2]).any() or np.isnan(rv[:, 2]).any():
        raise SystemExit("far_yard: some of the yard lies outside the near ground; widen the ground tiles or S_RANGE")
    if 2 * (len(bf) + len(rf) + len(ties)) > BUDGET_TRIANGLES:
        raise SystemExit(f"far_yard: {2 * (len(bf) + len(rf) + len(ties))} triangles, over the budget of {BUDGET_TRIANGLES}")
    verts = np.concatenate([bv, rv, ties.reshape(-1, 3)])
    faces = np.concatenate([bf, rf + len(bv), np.arange(4 * len(ties)).reshape(-1, 4) + len(bv) + len(rv)])
    mats = np.concatenate([np.full(len(bf), BALLAST), rm, np.full(len(ties), TIE)])
    uv = np.concatenate([buv, np.zeros((len(verts) - len(bv), 2))])
    s, _ = to_sl(red, verts[:, :2])
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "yard_colma.npz", verts=verts.astype(np.float32), faces=faces.astype(np.int32),
                        material=mats.astype(np.int8), uv=uv.astype(np.float32), s_range=np.array([s.min(), s.max()]))
    track_m = sum(float(bc.arclength(r)[-1]) for r in runs)
    print(f"far_yard: {len(runs)} runs, {track_m:.0f} m of track, bed {len(bf)} cells, {len(ties)} ties, "
          f"{2 * len(faces)} triangles, s {s.min():.0f} to {s.max():.0f} -> {out / 'yard_colma.npz'}")


if __name__ == "__main__":
    main()
