"""Holds the ground up under open track where a 10 m cell of the near ground sags under the ballast.

The near ground (red_line_ground.py) is a grid of 10 m cells shaped to the track bed. Where a freeway runs close beside the
track, under_roads() lets a corner down to the road and the cell between it and the bed leans: south of Daly City I-280's
carriageway lies 7 m from the southbound track and 3 to 4 m lower, and the ballast hung 2.5 m over the ground for 128 m
(pipeline/check_track.py "hangs"). Here such ground is cut along a strip of HALF_M each side of the track and held at the
ballast toe, with a concrete face down to the ground beside it: BART's Cab Cam (yYVpPqd66FA at 105.5 s, s -3363) shows the
tracks on a bed held up by concrete walls with the freeway below.

Run after wall_ground.py (mouth_ground.py and street_surfaces.py make their files anew; then wall_ground.py, then this):
  tools/lidar/.venv/bin/python pipeline/bed_hold.py [--check]
then blender/build_red_ground.py for the tiles it names.
Changes data/red_line/ground/near_s*_mouth.npz (its ground pieces and faces) and mouths.json for the tiles it holds.
"""
from __future__ import annotations

import json
import sys

import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely.geometry.polygon import orient

import red_line_ground as rg
from port_mouth_ground import drape, tile_triangles
from wall_ground import EMPTY, LEAST_M, faced, welded

STEP_M = 1.0    # along each track
SAG_M = 0.3     # ground more than this under the ballast toe (UNDER_BALLAST) is held up; the check's HANG_M is 1.2 under the rail
HALF_M = 3.5    # the held bed reaches this far each side of the track's centre: past the ballast toe (about 2.6 m) by a little
ALONG_M = 4.0   # and runs on this far past the last sagging place
# Where the bed is held: (which track, from s, to s, why), in the player's s (centerline_red.json). Elsewhere ground that lies low
# under the track is meant: a station, a deck or an underpass carries it there (check_track.py counts them), so only the
# stretches it finds hanging are listed.
HOLD = [
    ("other", -3470.0, -3270.0, "southbound south of Daly City beside I-280; Cab Cam yYVpPqd66FA 105.5 s"),
]


def tracks(line: rg.Line, hold: list = HOLD) -> list[tuple[np.ndarray, np.ndarray]]:
    """(xy, rail height) of both our tracks in the open where HOLD names them, every STEP_M."""
    left = np.column_stack([-line.t[:, 1], line.t[:, 0]])
    s = np.arange(line.s[0], line.s[-1], STEP_M)
    out = []
    for way, off, rail in (("ours", np.zeros(len(line.s)), line.u), ("other", line.off, line.other_u)):
        p = line.xy + off[:, None] * left
        xy = np.column_stack([np.interp(s, line.s, p[:, k]) for k in (0, 1)])
        kind = line.measure(xy)[3]
        listed = np.zeros(len(s), bool)
        for which, a, b, _ in hold:
            listed |= (which == way) & (s >= a) & (s <= b)
        keep = np.isin(kind, ["at_grade", "cut"]) & listed
        out.append((xy[keep], np.interp(s, line.s, rail)[keep]))
    return out


def strip(xy: np.ndarray, sag: np.ndarray) -> shapely.Geometry:
    """The ground to hold: HALF_M each side of every run of sagging places, ALONG_M past its ends."""
    at = np.flatnonzero(sag)
    if not len(at):
        return shapely.Polygon()
    runs = np.split(at, np.flatnonzero(np.diff(at) > 1) + 1)
    pieces = [shapely.LineString(xy[r]).buffer(HALF_M, cap_style="flat") for r in runs if len(r) > 1]
    ends = [shapely.Point(xy[r[k]]).buffer(max(ALONG_M, HALF_M)) for r in runs for k in (0, -1)]
    return shapely.union_all(pieces + ends).buffer(0)


def held_up(xy: np.ndarray, rail: np.ndarray):
    """up(places, middle, heights): how far to raise the ground to the ballast toe of the nearest track place."""
    tree = cKDTree(xy)

    def up(at: np.ndarray, middle: np.ndarray | None = None, z: np.ndarray | None = None) -> np.ndarray:
        top = rail[tree.query(np.asarray(at).reshape(-1, 2))[1]] - rg.UNDER_BALLAST
        return np.maximum(top - z, 0)
    return up


def faces_round(land: shapely.Geometry, tris: np.ndarray, up) -> tuple[np.ndarray, np.ndarray]:
    """(quads (n, 4, 3), metres along (n, 2)): concrete from the ground beside the held bed up to its edge, facing out."""
    quads, along = [np.zeros((0, 4, 3))], [np.zeros((0, 2))]
    for part in shapely.get_parts(land):
        ring = orient(part).exterior  # the held ground lies left of it, so (along, up) faces out
        p = shapely.get_coordinates(shapely.segmentize(ring, 1.0))
        own = drape(tris, p + 1e-4)
        high = own + up(p, None, own)
        run = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
        k = np.flatnonzero(((high - own)[1:] > LEAST_M) | ((high - own)[:-1] > LEAST_M))
        k = k[np.isfinite(own[k] + own[k + 1])]
        low, top = np.column_stack([p, own - LEAST_M]), np.column_stack([p, high])
        quads.append(np.stack([low[k], low[k + 1], top[k + 1], top[k]], axis=1))
        along.append(np.column_stack([run[k], run[k + 1]]))
    return np.concatenate(quads), np.concatenate(along)


def hold(tris: np.ndarray, track: list[tuple[np.ndarray, np.ndarray]]) -> tuple[shapely.Geometry, object]:
    """The strip of this ground that sags under a track, and how far to raise each place on it."""
    lands = []
    for xy, rail in track:
        z = drape(tris, xy)
        lands.append(strip(xy, np.isfinite(z) & (z < rail - rg.UNDER_BALLAST - SAG_M)))
    return shapely.union_all(lands), held_up(np.concatenate([x for x, _ in track]), np.concatenate([r for _, r in track]))


def apply(tile: dict, mouth: dict, track) -> tuple[dict | None, float]:
    """The tile's mouth file with its sagging bed held up, or None when nothing sags; and the area held."""
    tris, cell = tile_triangles(tile, mouth)
    near = [(xy[m], r[m]) for xy, r in track if (m := shapely.contains_xy(shapely.box(*tris[:, :, :2].reshape(-1, 2).min(0), *tris[:, :, :2].reshape(-1, 2).max(0)), *xy.T)).any()]
    if not near:
        return None, 0.0
    land, up = hold(tris, near)
    if land.is_empty:
        return None, 0.0
    hit = shapely.intersects(land, shapely.polygons(tris[:, :, :2]))
    hit |= np.isin(cell, cell[hit]) & (cell >= 0)  # whole cells only
    made = welded(tris[hit], land, up)
    stay = mouth["ground_v"][mouth["ground_t"][~hit[cell < 0]]].reshape(-1, 3)
    verts, index = np.unique(np.vstack([stay, made.reshape(-1, 3)]).round(4), axis=0, return_inverse=True)
    out = {**mouth, "ground_v": verts.astype(np.float32), "ground_t": index.reshape(-1, 3).astype(np.int32),
           "gone": np.union1d(mouth["gone"], cell[hit & (cell >= 0)]).astype(np.int32), "bed_held": np.array(1)}
    quads, along = faces_round(land, tris, up)
    return out | faced(out, quads, along), float(land.area)


def check() -> None:
    """A track 1 m over a cell that leans 4 m down to one side: held at the ballast toe, faced at the edge; flat ground left alone."""
    xy = np.column_stack([np.arange(0, 21.0), np.full(21, 5.0)])
    track = [(xy, np.full(21, 1.0))]
    quad = np.array([[0, 0, 0.2], [20, 0, 0.2], [20, 10, -3.8], [0, 10, -3.8]], float)
    got, area = apply({"verts": quad, "faces": np.array([[0, 1, 2, 3]])}, {**EMPTY}, track)
    assert got is not None and area > 20 * HALF_M
    z = drape(got["ground_v"][got["ground_t"]], xy[2:-2] + 1e-3)
    assert np.allclose(z, 1.0 - rg.UNDER_BALLAST, atol=1e-3), z
    assert len(got["face_t"]) and got["face_v"][:, 2].max() <= 1.0 - rg.UNDER_BALLAST + 1e-3
    flat = np.array([[0, 0, 0.2], [20, 0, 0.2], [20, 10, 0.2], [0, 10, 0.2]], float)
    assert apply({"verts": flat, "faces": np.array([[0, 1, 2, 3]])}, {**EMPTY}, track)[0] is None, "ground at the bed is left alone"
    print("bed_hold checks pass")


def main() -> None:
    if "--check" in sys.argv:
        check()
        return
    line = rg.Line()
    track = tracks(line)
    index = rg.OUT / "mouths.json"
    named = set(json.loads(index.read_text()))
    held = []
    for t in json.loads((rg.OUT / "tiles.json").read_text())["tiles"]:
        if not t["name"].startswith("near"):
            continue
        path = rg.OUT / f"{t['name']}_mouth.npz"
        mouth = {**EMPTY, **(dict(np.load(path)) if path.exists() else {})}
        if "bed_held" in mouth:
            raise SystemExit(f"{t['name']}: this has run already: first mouth_ground.py, street_surfaces.py and wall_ground.py again")
        with np.load(rg.OUT / f"{t['name']}.npz") as g:
            tile = dict(g)
        out, area = apply(tile, mouth, track)
        if out is None:
            continue
        np.savez_compressed(path, **out)
        named.add(t["name"])
        held.append(t["name"])
        print(f"  {t['name']}: {area:.0f} m2 of bed held up, {len(out['face_t']) - len(mouth['face_t'])} face triangles")
    index.write_text(json.dumps(sorted(named)) + "\n")
    print(f"held the bed in {len(held)} tiles: {' '.join(held)}")


if __name__ == "__main__":
    main()
