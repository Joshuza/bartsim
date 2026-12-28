"""Cuts the near ground away beside a railroad track that runs lower than the ground next to it.

The near ground (red_line_ground.py) is a grid of 10 m cells. Beside our tunnel and our high bed it has to stay up, and
under_roads() can only move whole corners, so the cells between the two leaned across Caltrain's tracks north of Millbrae
and buried their ties under up to 4 m of earth. The survey (data/open_air/red_millbrae/lidar_s*.npz) has no slope there: the tracks lie
on level ground that ends at the upright concrete side of BART's box or bed. Here the ground is cut that way: level under
the ties out to FREE_M from the track or to the side of our own bed, and a concrete face where the ground beside it is higher.

Run after port_mouth_ground.py (mouth_ground.py makes its files anew; then the steps after it, then this):
  tools/lidar/.venv/bin/python pipeline/freight_cut.py [--check] [--dry]
then blender/build_red_ground.py for the tiles it names. --dry says what it would cut and writes nothing.
Reads   data/open_air/<stretch>/rail.json
Changes data/red_line/ground/near_s*_mouth.npz (its ground pieces and faces) and mouths.json for the tiles it cuts.
"""
from __future__ import annotations

import json
import sys

import numpy as np
import shapely
from scipy.spatial import cKDTree

import red_line_ground as rg
from port_mouth_ground import drape, tile_triangles
from wall_ground import EMPTY, LEAST_M, faced, welded

STEP_M = 1.0      # along each track
BURIED_M = 0.02   # ground this much over a tie's top, anywhere across it, is cut
TIE_HALF_M = 1.4  # across: the ties are 2.6 m long
FREE_M = 8.0      # the level ground reaches this far from the track's middle beside a buried place ...
BED_M = 2.8       # ... and draws in to this TAPER_M past it, so the face turns away from the track as a wing wall does
TAPER_M = 14.0
BOX_M, OPEN_M = 5.6, 8.5  # [LIDAR] from the middle of our own track to the side of its box and to the edge of its bed in the open


def tracks() -> list[np.ndarray]:
    """The railroad tracks on the ground, a point every STEP_M: x, y and the top of the ties."""
    out = []
    for path in sorted((rg.bc.DATA / "open_air").glob("*/rail.json")):
        for t in json.loads(path.read_text())["tracks"]:
            p = np.array([q[:3] for q in t["points"]], float)
            if t["bridge"] or len(p) < 2:
                continue
            run = np.r_[0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]
            at = np.linspace(0, run[-1], max(2, int(run[-1] / STEP_M) + 1))
            out.append(np.column_stack([np.interp(at, run, p[:, k]) for k in range(3)]))
    return out


def buried(tris: np.ndarray, track: np.ndarray, tree: shapely.STRtree | None = None) -> np.ndarray:
    """At which of a track's points the ground stands over the ties."""
    d = np.gradient(track[:, :2], axis=0)
    left = np.column_stack([-d[:, 1], d[:, 0]]) / np.maximum(np.hypot(*d.T), 1e-9)[:, None]
    over = [np.nan_to_num(drape(tris, track[:, :2] + o * left, tree) - track[:, 2], nan=-1.0) for o in (-TIE_HALF_M, 0.0, TIE_HALF_M)]
    return np.max(over, axis=0) > BURIED_M


def clearing(track: np.ndarray, bad: np.ndarray) -> shapely.Geometry:
    """The ground to cut along one track: FREE_M wide beside its buried places, drawing in past them."""
    if not bad.any():
        return shapely.Polygon()
    n = np.arange(len(track))
    past = np.abs(n[:, None] - np.flatnonzero(bad)[None]).min(1) * STEP_M
    wide = BED_M + (FREE_M - BED_M) * np.clip(1 - past / TAPER_M, 0, 1)
    k = np.flatnonzero(past < TAPER_M)
    pairs = [(i, i + 1) for i in k if i + 1 < len(track)]
    discs = shapely.buffer(shapely.points(track[:, :2]), wide, quad_segs=4)
    i, j = np.array(pairs).T
    return shapely.union_all(shapely.convex_hull(shapely.union(discs[i], discs[j]))).simplify(0.05)


def own_bed(line: rg.Line) -> shapely.Geometry:
    """Our own two tracks with their box or bed, which keep their ground."""
    left = np.column_stack([-line.t[:, 1], line.t[:, 0]])
    out = []
    for off in (np.zeros(len(line.s)), line.off):
        p = line.xy + off[:, None] * left
        room = np.where(line.measure(p)[3] == "tunnel", BOX_M, OPEN_M)
        out.append(shapely.union_all(shapely.buffer(shapely.linestrings(np.stack([p[:-1], p[1:]], axis=1)), np.minimum(room[:-1], room[1:]))))
    return shapely.union_all(out)


def down_to(points: np.ndarray):
    """up(places, middle, heights): how far the ground goes, negative down, to lie under the ties of the nearest track."""
    tree = cKDTree(points[:, :2])

    def up(at: np.ndarray, middle: np.ndarray | None = None, z: np.ndarray | None = None) -> np.ndarray:
        level = points[tree.query(np.asarray(at).reshape(-1, 2))[1], 2] - rg.FREIGHT_UNDER_M
        return np.minimum(level - z, 0)
    return up


def apply(tile: dict, mouth: dict, land: shapely.Geometry, up) -> tuple[dict | None, float]:
    """The tile's mouth file with the land cut down, or None when nothing on it stands higher; and the height of its highest face."""
    tris, cell = tile_triangles(tile, mouth)
    here = shapely.box(*tris[:, :, :2].reshape(-1, 2).min(0), *tris[:, :, :2].reshape(-1, 2).max(0))
    land = shapely.union_all([p for p in shapely.get_parts(land) if p.intersects(here)])  # whole, or the tile's edge would get a face
    if land.is_empty:
        return None, 0.0
    hit = shapely.intersects(land, shapely.polygons(tris[:, :, :2]))
    hit |= np.isin(cell, cell[hit]) & (cell >= 0)  # whole cells only
    if not hit.any():
        return None, 0.0
    made = welded(tris[hit], land, up)
    quads, along = faces_down(land, tris, up)
    most = np.max(quads[:, 2:, 2] - quads[:, 1::-1, 2], initial=0)
    stay = mouth["ground_v"][mouth["ground_t"][~hit[cell < 0]]].reshape(-1, 3)
    verts, index = np.unique(np.vstack([stay, made.reshape(-1, 3)]).round(4), axis=0, return_inverse=True)
    out = {**mouth, "ground_v": verts.astype(np.float32), "ground_t": index.reshape(-1, 3).astype(np.int32),
           "gone": np.union1d(mouth["gone"], cell[hit & (cell >= 0)]).astype(np.int32), "freight_cut": np.array(1)}
    return out | faced(out, quads, along), float(most)


def faces_down(land: shapely.Geometry, tris: np.ndarray, up) -> tuple[np.ndarray, np.ndarray]:
    """bed_hold's faces, for ground that goes down: from the cut's floor up to the ground beside it, facing the track."""
    quads, along = [np.zeros((0, 4, 3))], [np.zeros((0, 2))]
    for part in shapely.get_parts(land):
        if part.geom_type != "Polygon":
            continue
        for ring in shapely.get_rings(shapely.orient_polygons(part)):
            p = shapely.get_coordinates(shapely.segmentize(ring, 1.0))[::-1]  # the cut lies right of it, so (along, up) faces in
            own = drape(tris, p + 1e-4)
            low = own + up(p, None, own)
            run = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
            deep = own - low > LEAST_M
            k = np.flatnonzero((deep[1:] | deep[:-1]) & np.isfinite(own[1:] + own[:-1]))
            foot, top = np.column_stack([p, low - LEAST_M]), np.column_stack([p, own])
            quads.append(np.stack([foot[k], foot[k + 1], top[k + 1], top[k]], axis=1))
            along.append(np.column_stack([run[k], run[k + 1]]))
    return np.concatenate(quads), np.concatenate(along)


def check() -> None:
    """A track at 0 beside ground that leans up 4 m: level under the ties, upright at the cut's edge and faced towards the track."""
    track = np.column_stack([np.arange(0, 41.0), np.full(41, 6.0), np.zeros(41)])
    quad = np.array([[0, 0, -1], [40, 0, -1], [40, 20, 7], [0, 20, 7]], float)
    tile = {"verts": quad, "faces": np.array([[0, 1, 2, 3]])}
    bad = buried(tile_triangles(tile, EMPTY)[0], track)
    assert bad.all()
    got, most = apply(tile, {**EMPTY}, clearing(track, bad), down_to(track))
    level = -rg.FREIGHT_UNDER_M
    z = drape(got["ground_v"][got["ground_t"]].astype(float), np.column_stack([np.full(3, 20.3), [4.6, 6.0, 13.0]]))
    assert (z < level + 2e-3).all() and (z > level - 0.5).all(), z
    assert abs(drape(got["ground_v"][got["ground_t"]].astype(float), np.array([[20.3, 15.0]]))[0] - 5.0) < 2e-3
    f = got["face_v"][got["face_t"]].astype(float)
    n = np.cross(f[:, 1] - f[:, 0], f[:, 2] - f[:, 0])
    far = f.mean(1)[:, 1] > 13.5
    assert far.any() and (n[far, 1] < 0).all(), "the face looks at the track"
    assert 3 < most < 8, most
    low = track - [0, 0, -9]
    assert not buried(tile_triangles(tile, EMPTY)[0], low).any(), "ground under the ties is left alone"
    print("freight_cut checks pass")


def main() -> None:
    if "--check" in sys.argv:
        check()
        return
    dry = "--dry" in sys.argv
    index = rg.OUT / "mouths.json"
    named = set(json.loads(index.read_text()))
    tiles = []
    for t in json.loads((rg.OUT / "tiles.json").read_text())["tiles"]:
        if not t["name"].startswith("near"):
            continue
        path = rg.OUT / f"{t['name']}_mouth.npz"
        mouth = {**EMPTY, **(dict(np.load(path)) if path.exists() else {})}
        if "freight_cut" in mouth:
            raise SystemExit(f"{t['name']}: this has run already: first mouth_ground.py and the steps after it again")
        with np.load(rg.OUT / f"{t['name']}.npz") as g:
            tiles.append((t["name"], dict(g), mouth))
    runs = tracks()
    ground = np.concatenate([tile_triangles(tile, mouth)[0] for _, tile, mouth in tiles])
    lo, hi = (f(np.concatenate(runs)[:, :2], axis=0) for f in (np.min, np.max))
    near = (ground[:, :, :2].max(1) > lo - rg.CELL_M).all(1) & (ground[:, :, :2].min(1) < hi + rg.CELL_M).all(1)
    ground = ground[near]
    tree = shapely.STRtree(shapely.polygons(ground[:, :, :2]))
    land = shapely.union_all([clearing(t, buried(ground, t, tree)) for t in runs]).difference(own_bed(rg.Line())).buffer(0)
    up = down_to(np.concatenate(runs))
    cut = []
    for name, tile, mouth in tiles:
        out, most = apply(tile, mouth, land, up)
        if out is None or most < LEAST_M:
            continue
        cut.append(name)
        print(f"  {name}: faces up to {most:.2f} m high, {len(out['face_t']) - len(mouth['face_t'])} face triangles")
        if not dry:
            np.savez_compressed(rg.OUT / f"{name}_mouth.npz", **out)
    if not dry:
        index.write_text(json.dumps(sorted(named | set(cut))) + "\n")
    print(f"cut the ground beside the railroad in {len(cut)} tiles: {' '.join(cut)}")


if __name__ == "__main__":
    main()
