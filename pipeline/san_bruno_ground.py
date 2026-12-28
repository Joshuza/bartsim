"""The street over San Bruno station.

OpenStreetMap maps the station as a tunnel with two open cuts. red_line_ground.py slopes the ground down into an open cut,
which is right beside open track and wrong here: these openings have upright walls, and the street runs on round them.
This script lays the street over the whole station at its measured height. blender/build_red_ground.py then cuts the
rectangles of blender/san_bruno_street.py out of it, where the station's own model stands.

The national survey agrees with the street to 2 cm, but it has the open pits in it as smooth dips. There the heights come
from a table measured in the raw laser points.

  tools/lidar/.venv/bin/python pipeline/san_bruno_ground.py            red_line_ground.py runs it; before ground_chain.sh
  tools/lidar/.venv/bin/python pipeline/san_bruno_ground.py --check    the self-check

Reads  data/red_line/ground/near_s-12500 and near_s-12000 (.npz, .json), cache/dem_*.npy, san_bruno_street.csv
Writes the same two tiles
"""
from __future__ import annotations

import csv
import json
import sys

import numpy as np

import red_line_ground as rg  # puts blender/ on the path
from san_bruno_street import BOX_L, HALL, STATION_S, STREET_U, TILES

REACH_M = 45.0    # the old rail lay 7.5 m higher and held the ground up this far beside the track at most
PAST_M = 250.0   # and this far past the station along it
DIP_M = 0.3       # the survey lies in a pit where it is this far under the measured street
PITS_L = (-5.0, 22.0)  # between these the openings' dips reach
COVER_M = 0.05    # the street over the plain top of the box
DOOR_M = 12.0     # ground corners this near the hall: a cell's edge there ends at its floor
UNDER_DOOR_M = 0.22  # so that the sidewalk, 0.22 over the ground (street_surfaces LIFT_M and KERB_UP_M), meets the hall's floor


def covered(line: rg.Line) -> rg.Line:
    """The same line with the station all in its tunnel, as the street sees it."""
    middle = (line.seg_s0 + np.r_[line.seg_s0[1:], line.s[-1]]) / 2
    line.seg_kind = np.where((middle > STATION_S[0]) & (middle < STATION_S[1]), "tunnel", line.seg_kind)
    line.own = [m for m in line.own if not STATION_S[0] < m[0] < STATION_S[1]]
    return line


def street_table() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(s, l, metres over the rail) measured in the laser points; a gap in a strip is filled along the track."""
    rows = list(csv.reader((rg.OUT / "san_bruno_street.csv").open()))
    l = np.array([np.mean([float(v) for v in name.removeprefix("l ").split(" to ")]) for name in rows[0][2:]])
    u = np.array([[float(v) if v else np.nan for v in row[2:]] for row in rows[1:]])
    s = np.array([float(row[0]) for row in rows[1:]])
    have = np.isfinite(u).any(0)
    filled = np.column_stack([np.interp(s, s[np.isfinite(c)], c[np.isfinite(c)]) for c in u[:, have].T])
    return s, l[have], filled


def street(line: rg.Line, xy: np.ndarray, survey: np.ndarray) -> np.ndarray:
    """The street's height at points: the survey's, with its dips at the pits filled from the table, over the box's top
    and no higher than the hall's floor beside the hall."""
    s, left, _, _, rail = line.measure(xy)
    at, strips, over = street_table()
    row = np.column_stack([np.interp(s, at, c) for c in over.T])
    measured = rail + np.array([np.interp(l, strips, r) for l, r in zip(left, row)])
    pit = (s > at[0]) & (s < at[-1]) & (left > PITS_L[0]) & (left < PITS_L[1]) & (survey < measured - DIP_M)
    z = np.where(pit, measured, survey)
    on_box = (s > STATION_S[0] - rg.CELL_M) & (s < STATION_S[1] + rg.CELL_M) & (left > BOX_L[0] - rg.CELL_M) & (left < BOX_L[1] + rg.CELL_M)
    z = np.where(on_box, np.maximum(z, rail + STREET_U + COVER_M), z)
    s0, s1, l0, l1 = HALL
    by_hall = (s > s0) & (s < s1) & (left > l0 - DOOR_M) & (left < l1 + DOOR_M)
    return np.where(by_hall, np.minimum(z, rail + STREET_U - UNDER_DOOR_M), z)


def tile(line: rg.Line, name: str, drawn: set, shared: dict) -> dict[str, np.ndarray]:
    """One tile with the street over the station, and with the cells that were left out at the two open cuts.
    shared holds the heights by corner, so that two tiles meet exactly."""
    info = json.loads((rg.OUT / f"{name}.json").read_text())
    old, box = np.load(rg.OUT / f"{name}.npz"), tuple(info["box"])
    ij, centre = rg.grid_cells(box, rg.CELL_M)
    s, _, outside, _, _ = line.measure(centre)
    missing = [c for c in map(tuple, ij[(s >= info["s0"]) & (s < info["s1"]) & (outside < rg.CELL_M)].tolist()) if c not in drawn]
    first = np.round(old["verts"][old["faces"]].min(1)[:, :2] / rg.CELL_M).astype(int)
    before = dict(zip(map(tuple, np.round(old["verts"][:, :2] / rg.CELL_M).astype(int).tolist()), old["verts"][:, 2].tolist()))
    survey = np.load(rg.CACHE / f"dem_{name}.npy")

    def height(xy: np.ndarray) -> np.ndarray:
        new = line.shape(xy, street(line, xy, rg.sample(survey, box, xy)))
        kept = np.array([before.get(tuple(k), np.nan) for k in np.round(xy / rg.CELL_M).astype(int).tolist()])
        s, _, outside, _, _ = line.measure(xy)
        near = (outside < REACH_M) & (s > STATION_S[0] - PAST_M) & (s < STATION_S[1] + PAST_M)
        z = np.where(near | np.isnan(kept), new, kept)
        return np.array([shared.setdefault(tuple(k), v) for k, v in zip(np.round(xy / rg.CELL_M).astype(int).tolist(), z.tolist())])

    verts, faces = rg.mesh(np.concatenate([first, np.array(missing, int).reshape(-1, 2)]), rg.CELL_M, height)
    rows = []
    for b in info["buildings"]:
        outline = np.array(b["outline"])
        s, _, outside, _, _ = line.measure(outline)
        if outside.min() < REACH_M and STATION_S[0] - PAST_M < s.mean() < STATION_S[1] + PAST_M:
            b = {**b, "base": float(line.shape(outline, street(line, outline, rg.sample(survey, box, outline))).min() - 0.3)}
        rows.append(b)
    rg.bc.log(f"  {name}: {len(missing)} cells closed, {sum(a['base'] != b['base'] for a, b in zip(rows, info['buildings']))} buildings on new ground")
    # blender/build_red_ground.py asks for the key san_bruno: red_line_ground.py makes these tiles anew without the street.
    return {"npz": {"verts": verts.astype(np.float32), "faces": faces.astype(np.int32), "box": old["box"], "san_bruno": np.array(1)}, "json": {**info, "buildings": rows}}


def check() -> None:
    line = covered(rg.Line())
    assert (line.measure(line.xy[(line.s > STATION_S[0]) & (line.s < STATION_S[1])])[3] == "tunnel").all(), "the station counts as covered"
    i = int(np.abs(line.s + 12037).argmin())  # in the south opening
    n = np.array([-line.t[i, 1], line.t[i, 0]])
    pit = line.xy[i] + 8 * n
    filled = street(line, pit[None], np.array([line.u[i] + 1.1]))[0] - line.u[i]
    assert 8.6 <= filled < 9.2, f"the pit is filled to the street, not {filled:.1f}"
    i = int(np.abs(line.s + 11950).argmin())
    door = line.xy[i] - 6 * np.array([-line.t[i, 1], line.t[i, 0]])
    assert street(line, door[None], np.array([line.u[i] + 9.0]))[0] < line.u[i] + STREET_U, "no ground over the hall's floor at its doors"


def main() -> None:
    if "--check" in sys.argv:
        check()
        print("san_bruno_ground checks pass")
        return
    line = covered(rg.Line())
    drawn = {c for n in TILES for g in [np.load(rg.OUT / f"{n}.npz")]
             for c in map(tuple, np.round(g["verts"][g["faces"]].min(1)[:, :2] / rg.CELL_M).astype(int).tolist())}
    shared: dict[tuple[int, int], float] = {}
    made = {n: tile(line, n, drawn, shared) for n in TILES}
    for name, t in made.items():
        np.savez_compressed(rg.OUT / f"{name}.npz", **t["npz"])
        (rg.OUT / f"{name}.json").write_text(json.dumps(t["json"]))
    rg.under_roads(line, list(TILES))
    for name, t in made.items():
        rg.stamp(rg.OUT / f"{name}.npz", rg.Path(rg.__file__), t["json"]["s0"] - rg.NEAR_M, t["json"]["s1"] + rg.NEAR_M)
    rg.bc.log("the street lies over San Bruno station")


if __name__ == "__main__":
    main()
