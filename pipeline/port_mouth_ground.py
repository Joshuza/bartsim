"""The ground round the cut where the Transbay Tube comes up in Oakland, as part of the near ground tile.

The tile's cells are 10 m wide, so the cut was a funnel 40 m wide there, and 7th Street and its cars went down into it. Here
those cells give way to a finer sheet: level with the lidar behind the two walls (port_mouth.py), the floor of the cut between
them, and fitted to the cells round it. The street's surface keeps its distance to the ground and so comes up with it; the
painted lines are laid on the ground by the build.

Run after mouth_ground.py and street_surfaces.py; each of them makes its own file anew, and then this has to run again.
  tools/lidar/.venv/bin/python pipeline/port_mouth_ground.py
Changes data/red_line/ground/near_s17500_mouth.npz and near_s17500_streets.npz.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import shapely
from scipy.ndimage import gaussian_filter
from scipy.spatial import Delaunay, cKDTree

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]
import port_mouth as pm  # noqa: E402
import red_line_ground as rg  # noqa: E402

TILE = "near_s17500"
START_S, END_S, CUT_END_S, SIDE_M = 17742.0, 17945.0, 17928.0, 45.0  # from where to where the sheet goes, where the cut's floor has come up to the ground
GRID_M, EDGE_M = 2.5, 2.0  # between the sheet's points, and between those on its edges
BLEND_M = 8.0  # over this far the sheet goes over into the cells round it
SMOOTH_M = 4.0
IN_FRONT_M = 0.5  # a piece of the mouth's own ground that starts this far past the mouth lies in front of its face
BED_M, BED_UNDER_M = 2.6, 0.35  # half a freight track's bed, and how far the ground stays under its ties


def tile_triangles(tile: dict, mouth: dict) -> tuple[np.ndarray, np.ndarray]:
    """Corners of the tile's cells (two triangles each) and of its tunnel mouth's pieces, and each one's cell, -1 for a mouth's."""
    cells = np.delete(np.arange(len(tile["faces"])), mouth["gone"])
    quads = tile["verts"][tile["faces"][cells]].astype(float)
    pieces = mouth["ground_v"][mouth["ground_t"]].astype(float)
    return np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]], pieces]), np.r_[cells, cells, np.full(len(pieces), -1)]


def drape(tris: np.ndarray, at: np.ndarray, tree: shapely.STRtree | None = None) -> np.ndarray:
    """The height of a surface of triangles at each place, NaN beside it. tree: of the triangles seen from above, to look many times."""
    out = np.full(len(at), np.nan)
    which, places = (tree or shapely.STRtree(shapely.polygons(tris[:, :, :2]))).query(shapely.points(at), predicate="intersects")[::-1]
    a, b, c = (tris[which, k] for k in range(3))
    u, v, w = b[:, :2] - a[:, :2], c[:, :2] - a[:, :2], at[places] - a[:, :2]
    area = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    p, q = (w[:, 0] * v[:, 1] - w[:, 1] * v[:, 0]) / area, (u[:, 0] * w[:, 1] - u[:, 1] * w[:, 0]) / area
    out[places] = a[:, 2] + p * (b[:, 2] - a[:, 2]) + q * (c[:, 2] - a[:, 2])
    return out


def lidar_level(box: tuple, floor: shapely.Polygon, freight: list[np.ndarray]) -> callable:
    """The lidar's bare ground without its roughness, and lower under the freight tracks, whose beds have their own model.
    The cut itself is left out, or its floor would draw the ground down behind the walls."""
    x, y = np.arange(box[0], box[2], 1.0), np.arange(box[1], box[3], 1.0)
    places = np.array(np.meshgrid(x, y)).reshape(2, -1).T
    z = pm.Lidar().read("dtm", places).reshape(len(y), len(x))
    known = ~np.isnan(z) & ~shapely.contains_xy(floor.buffer(1.0), *places.T).reshape(z.shape)
    z = gaussian_filter(np.where(known, z, 0), SMOOTH_M) / np.maximum(gaussian_filter(known.astype(float), SMOOTH_M), 1e-9)
    beds = cKDTree(np.vstack(freight)[:, :2])
    tie = np.vstack(freight)[:, 2]

    def level(at: np.ndarray) -> np.ndarray:
        i, j = (np.clip(((at[:, k] - box[k]) / 1.0).round().astype(int), 0, n - 1) for k, n in ((0, len(x)), (1, len(y))))
        far, near = beds.query(at)
        under = tie[near] - BED_UNDER_M + np.maximum(far - BED_M, 0)
        return np.minimum(z[j, i], np.where(far < BED_M + 2, under, np.inf))
    return level


def finer(v: np.ndarray, t: np.ndarray, there: shapely.Polygon) -> tuple[np.ndarray, np.ndarray]:
    """A surface with its triangles split until no side within the sheet is longer than GRID_M, so that it can follow the ground."""
    tris = v[t]
    while True:
        side = np.linalg.norm(tris - np.roll(tris, -1, 1), axis=2)
        side[~shapely.intersects(shapely.polygons(tris[:, :, :2]), there)] = 0
        k = side.argmax(1)
        long = side.max(1) > GRID_M
        if not long.any():
            break
        a, b, c = (tris[long, (k[long] + n) % 3] for n in range(3))
        tris = np.concatenate([tris[~long], np.stack([a, (a + b) / 2, c], 1), np.stack([(a + b) / 2, b, c], 1)])
    both, at = np.unique(tris.reshape(-1, 3).round(4), axis=0, return_inverse=True)
    return both, at.reshape(-1, 3)


def sheet(part: shapely.Polygon, height: callable) -> np.ndarray:
    """Triangles over one part, with points along its edge and in a grid inside."""
    ring = shapely.get_coordinates(shapely.segmentize(part, EDGE_M))
    x0, y0, x1, y1 = part.bounds
    grid = np.array(np.meshgrid(np.arange(x0, x1, GRID_M), np.arange(y0, y1, GRID_M))).reshape(2, -1).T
    grid = grid[shapely.contains_xy(part.buffer(-GRID_M / 2), grid[:, 0], grid[:, 1])]
    flat = np.unique(np.vstack([ring, grid]).round(3), axis=0)
    tris = flat[Delaunay(flat).simplices]
    mid = tris.mean(1)
    size = shapely.area(shapely.polygons(tris))
    tris = tris[shapely.contains_xy(part, mid[:, 0], mid[:, 1]) & (size > 1e-3)]
    used, at = np.unique(tris.reshape(-1, 2), axis=0, return_inverse=True)
    return np.column_stack([used, height(used)])[at.ravel()].reshape(-1, 3, 3)


def cut_floor(line: rg.Line, walls: list[dict]) -> shapely.Polygon:
    """The cut from above: from the middle of one wall to the middle of the other."""
    edges = []
    for run in walls:
        p = np.array(run["points"])[:, :2]
        s = line.measure(p)[0]
        _, left, _ = pm.rows(line, s)
        edges.append((p + pm.SIDES[run["side"]][2] * pm.WALL_T / 2 * left)[s < CUT_END_S])
    return shapely.Polygon(np.vstack([edges[0], edges[1][::-1]])).buffer(0)


def raised(line: rg.Line, mouth: dict, walls: list[dict], freight: list[np.ndarray]) -> dict:
    """The mouth's own ground behind the face, but nowhere under the street's level beside the cut: there the 10 m cells leaned
    down into it, which left a pit between the hill over the tunnel and 7th Street."""
    v = mouth["ground_v"].astype(float)
    s, left = line.measure(v[:, :2])[:2]
    beside = (s > START_S) & (s < pm.MOUTH_S + 1) & (left > pm.SIDES["left"][1][0]) & (left < SIDE_M)
    at = v[beside]
    box = (*(at[:, :2].min(0) - 20), *(at[:, :2].max(0) + 20))
    v[beside, 2] = np.maximum(at[:, 2], lidar_level(box, cut_floor(line, walls), freight)(at[:, :2]))
    return {**mouth, "ground_v": v.astype(np.float32)}


def new_ground(line: rg.Line, tile: dict, mouth: dict, walls: list[dict], freight: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """The sheet's triangles, the old ones it takes the place of, the cells among those, and which mouth pieces stay."""
    tris, cell = tile_triangles(tile, mouth)
    mid = tris.mean(1)
    s, left = line.measure(mid[:, :2])[:2]
    before = line.measure(tris[cell < 0].reshape(-1, 3)[:, :2])[0].reshape(-1, 3).min(1) > pm.MOUTH_S + IN_FRONT_M
    s[cell < 0] = np.where(before, s[cell < 0], START_S)  # of the mouth's own pieces only those before its face, all of them
    inside = (s > START_S) & (s < END_S) & (np.abs(left - 2.5) < SIDE_M)
    inside |= np.isin(cell, cell[inside]) & (cell >= 0)  # whole cells only
    area = shapely.unary_union(shapely.polygons(tris[inside][:, :, :2])).buffer(0.002).buffer(-0.002)
    rest = tris[~inside]
    floor = cut_floor(line, walls)
    level = lidar_level(area.buffer(5).bounds, floor, freight)
    edge = shapely.get_coordinates(shapely.segmentize(area.boundary, EDGE_M))
    edge = edge[~shapely.contains_xy(floor, edge[:, 0], edge[:, 1])]
    held = drape(rest, edge)
    edge, held = edge[~np.isnan(held)], held[~np.isnan(held)]
    off, near = held - level(edge), cKDTree(edge)
    s, left = line.measure(edge)[:2]
    off[(np.abs(s - pm.MOUTH_S) < 2) & (left > pm.SIDES["right"][1][0]) & (left < pm.SIDES["left"][1][1] + 4)] = 0  # against the tunnel's face the ground may end at any height

    def outside(at: np.ndarray) -> np.ndarray:
        far, k = near.query(at)
        return level(at) + off[k] * np.clip(1 - far / BLEND_M, 0, 1)

    def below(at: np.ndarray) -> np.ndarray:
        old = drape(tris, at)
        return np.where(np.isnan(old), pm.rows(line, line.measure(at)[0])[2] - 0.94, np.minimum(old, pm.rows(line, line.measure(at)[0])[2] - 0.8))

    parts = [(p, outside) for p in shapely.get_parts(area.difference(floor))] + [(p, below) for p in shapely.get_parts(area.intersection(floor))]
    made = np.concatenate([sheet(p, how) for p, how in parts if p.area > 0.5])
    return made, tris[inside], np.unique(cell[inside & (cell >= 0)]), ~inside[cell < 0]


def main() -> None:
    line = rg.Line()
    tile, mouth, streets = (dict(np.load(rg.OUT / f"{TILE}{k}.npz")) for k in ("", "_mouth", "_streets"))
    assert "port" not in mouth and "port" not in streets, "this has run already: first mouth_ground.py and street_surfaces.py again"
    plan = json.loads((pm.OUT / "mouth.json").read_text())
    rails = json.loads((ROOT / "data/open_air/west_oakland/rail.json").read_text())["tracks"]
    freight = [np.array([p[:3] for p in t["points"]], float) for t in rails if not t["bridge"]]
    mouth = raised(line, mouth, plan["walls"], freight)
    made, old, cells, stay = new_ground(line, tile, mouth, plan["walls"], freight)
    up = np.cross(made[:, 1] - made[:, 0], made[:, 2] - made[:, 0])[:, 2] < 0
    made[up] = made[up][:, ::-1]
    verts, at = np.unique(made.reshape(-1, 3).round(4), axis=0, return_inverse=True)
    keep = mouth["ground_v"][mouth["ground_t"][stay]].reshape(-1, 3)
    mouth = {**mouth, "ground_v": np.vstack([keep, verts]).astype(np.float32), "gone": np.union1d(mouth["gone"], cells).astype(np.int32), "port": np.array(1),
             "ground_t": np.vstack([np.arange(len(keep)).reshape(-1, 3), at.reshape(-1, 3) + len(keep)]).astype(np.int32)}
    floor = cut_floor(line, plan["walls"])
    there = shapely.box(*made.reshape(-1, 3).min(0)[:2], *made.reshape(-1, 3).max(0)[:2])
    for kind in (k for k in ("road", "walk", "kerb", "bed") if f"{k}_v" in streets):  # bed: a planted median
        v, t = finer(streets[f"{kind}_v"].astype(float), streets[f"{kind}_t"], there)
        t = t[~shapely.intersects(shapely.polygons(v[t][:, :, :2]), floor.buffer(-0.05))]  # none hangs over the wall into the cut
        rise = drape(made, v[:, :2]) - drape(old, v[:, :2])
        v[:, 2] += np.nan_to_num(rise)
        streets[f"{kind}_v"], streets[f"{kind}_t"] = v.astype(np.float32), t.astype(np.int32)
        print(kind, int((np.abs(np.nan_to_num(rise)) > 0.01).sum()), "points moved, by", np.nanmin(rise, initial=0).round(2), "to", np.nanmax(rise, initial=0).round(2))
    np.savez_compressed(rg.OUT / f"{TILE}_mouth.npz", **mouth)
    np.savez_compressed(rg.OUT / f"{TILE}_streets.npz", **streets, port=np.array(1))
    print(len(cells), "cells give way to", len(made), "triangles")


if __name__ == "__main__":
    main()
