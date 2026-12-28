"""The fill north of MacArthur that carries the four tracks which climb away beside ours, and its walls.

North of MacArthur the two Red tracks run level into a covered box, while the tracks of the other lines climb 6 m beside and
between them to pass over it. From the street bridge at s 25509 to the box's mouth at s 25639 the four stand on fill between
upright concrete walls, so each Red track lies in a slot. Every track is drawn from data/red_line/corridor; this adds what is
under them.

What is measured and what is not:
  heights      from the tracks themselves, which pipeline/red_line_incline.py measured in the lidar (USGS 3DEP): the fill's
               top is their ballast's. In the same lidar's ground the walls stand upright on both sides of each Red track.
  walls        the lidar has their faces 2.9 to 3.4 m from each Red track's middle. The drawn tracks beside them lie up to
               0.6 m nearer than the real ones, so a face moves in where the ballast behind it would come through.
  the rest     [CABCAM] BART Cab Cam, Red Line to Millbrae (75uZBphGvhE) at 105 to 106 s: pale plain concrete, a railing of
               two wires on thin posts along both tops, and a low ledge at the foot of the wall on the southbound train's left.
               The railing's height is 42 in (OSHA 1910.29); the ledge's size is read off the film.

Beyond the next street both Red tracks run through a second covered box, s 25753 to 25870, under an embankment that carries the
four tracks and the freeway's ramps. Its shape is the lidar's own ground, held over the box's roof and clear of the tracks outside it.

  tools/lidar/.venv/bin/python pipeline/macarthur_fill.py [OUT_DIR]
Run it again when the freeway's model has changed: the embankment ends at the ramps' own drawn surface.
Reads  assets/sf/open_air/freeway_red_north.glb, data/red_line/corridor/track_01, 10, 11 and 12.json, both Red tracks, data/open_air/red_north/walls.json and its lidar,
       data/red_line/ground/near_s25500.npz and near_s26000.npz.
Writes data/port/macarthur_north.json (blender/build_port.py builds it).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

import check_flicker
from macarthur_cut import COPING_M, FOOT_M, OUT, ROOT, WALL_T, Frame, bar
from open_air_freeway import sample
from open_air_plan import Tile
from scipy.interpolate import LinearNDInterpolator

STEP_M = 2.0
BERM_S, BRIDGE_S, WALLS_S, MOUTH_S = 25400.0, 25472.0, 25509.0, 25638.8  # past the platform; the street bridge's two ends; the box's mouth
UNDER_RAIL_M = 0.40  # the fill's top under the rails it carries: just under the top of their ballast (blender/build_track.py)
BESIDE_M = 2.62  # the ballast's foot is 2.60 m from a track's middle
FACE_M, NEAREST_M = 3.0, 2.15  # a wall's usual distance from a Red track's middle, and the least
OUTER_M, SLOPE = 3.4, (1.0, 1.5)  # how far the fill runs on past the last track, and its side: metres out, metres down
BANK_S, BANK_LEFT, BANK_STEP_M = (25748.0, 25906.0), (-36.0, 36.0), 2.0  # the embankment, and its grid
BOX_S, BOX_SIDE_M, BOX_ROOF_M, LIP_M = (25752.91, 25869.87), 3.2, 5.1, 4.7  # the second box (centerline_red.json's segment); its outside from a track's middle and over the rail; over its openings
UNDER_LIDAR_M, SUNK_M, BED_M = 0.45, 0.3, -0.85  # under the lidar's ground, which takes in the rails and the ramps' paving; under our own ground; a track's bed
ROAD_OVER_M, ROAD_NEAR_M, ROAD_DROP_M = 0.35, 2.2, 0.3  # the bank keeps this far under a road, out to a little over one grid step beside it; a road lower than this under the bank is left alone
LEDGE_W, LEDGE_UP, LEDGE_CLEAR_M = 0.6, 0.45, 1.97  # [CABCAM]; never nearer the track's middle than the last


class Beside:
    """A track's place beside ours: metres left of it, and its rail's height, by our s."""

    def __init__(self, f: Frame, points: np.ndarray) -> None:
        line, p = f.line, points[(points[:, 4] > BERM_S - 60) & (points[:, 4] < MOUTH_S + 60)]
        k = np.abs(line.s[:, None] - p[:, 4]).argmin(axis=0)
        rel, t = p[:, 1:3] - line.xy[k], line.t[k]
        s, left = line.s[k] + (rel * t).sum(1), t[:, 0] * rel[:, 1] - t[:, 1] * rel[:, 0]
        order = np.argsort(s)
        self.s, self.left, self.up = s[order], left[order], p[order, 3]

    def at(self, s: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        return np.interp(s, self.s, self.left), np.interp(s, self.s, self.up)


def steps(a: float, b: float) -> np.ndarray:
    return np.r_[np.arange(a, b - 0.5, STEP_M), b]


def fill(f: Frame, s: np.ndarray, right: np.ndarray, left: np.ndarray, tracks: list[Beside], slopes: tuple[bool, bool]) -> dict:
    """The gravel top from edge to edge, level across under each track; on a side without a wall it runs down into the ground."""
    places = [t.at(s) for t in tracks]
    rows = [(right, places[0][1]), *places, (left, places[-1][1])]
    rows = [(at, up - UNDER_RAIL_M) for at, up in rows]
    if slopes[0]:
        rows.insert(0, (rows[0][0] - SLOPE[0], rows[0][1] - SLOPE[1]))
    if slopes[1]:
        rows.append((rows[-1][0] + SLOPE[0], rows[-1][1] - SLOPE[1]))
    return {"rows": np.stack([np.column_stack([f.xy(s, at), up]) for at, up in rows], 1).round(3).tolist(), "foot": float((f.rail(s) - FOOT_M).min())}


def wall(f: Frame, side: str, s: np.ndarray, face: np.ndarray, top: np.ndarray) -> dict:
    """A wall whose concrete ends COPING_M over the fill behind it (blender/build_open_air_walls.py adds that)."""
    return {"side": side, "s0": float(s[0]), "s1": float(s[-1]),
            "points": np.column_stack([f.xy(s, face), f.rail(s) - FOOT_M, top, np.zeros(len(s))]).round(3).tolist()}


def found_wall(side: str) -> np.ndarray:
    """[east, north, foot, top, fence] along the wall the lidar search already gave this side (pipeline/open_air_walls.py)."""
    runs = json.loads((ROOT / "data/open_air/red_north/walls.json").read_text())["walls"]
    return np.array(next(w["points"] for w in runs if w["side"] == side and WALLS_S < w["s0"] and w["s1"] < MOUTH_S + 2))


def under_roads(at: np.ndarray, up: np.ndarray) -> np.ndarray:
    """The bank's heights with every point at or beside a drawn ramp held under its paving."""
    tris, which, mats, _ = check_flicker.read(ROOT / "assets/sf/open_air/freeway_red_north.glb")
    road = tris[np.isin(which, [i for i, (name, _) in enumerate(mats) if name.startswith("oa_freeway_road")])][:, :, [0, 2, 1]] * [1, -1, 1]
    lo, hi = at.reshape(-1, 2).min(0) - 5, at.reshape(-1, 2).max(0) + 5
    road = road[(road[:, :, :2].max(1) > lo).all(1) & (road[:, :, :2].min(1) < hi).all(1)]
    w = np.array([(i, k, 8 - i - k) for i in range(9) for k in range(9 - i)]) / 8  # points all over each face
    q = np.einsum("wk,tkd->twd", w, road).reshape(-1, 3)
    out = up.copy()
    for i in np.ndindex(up.shape):
        near = q[np.hypot(*(q[:, :2] - at[i]).T) < ROAD_NEAR_M, 2]
        near = near[near > up[i] - ROAD_DROP_M]
        if len(near):
            out[i] = min(up[i], near.min() - ROAD_OVER_M)
    return out


def bank(f: Frame, south: np.ndarray) -> dict:
    """The embankment over the second box, as a grid of rows across our track."""
    lips = BOX_S[0] - 0.3, BOX_S[1] + 0.3  # a row just outside each of the box's openings: over them the bank begins at LIP_M
    s = np.arange(*BANK_S, BANK_STEP_M)
    s = np.sort(np.r_[s[np.abs(s[:, None] - (*BOX_S, *lips)).min(1) > 0.5], lips, BOX_S[0] + 0.1, BOX_S[1] - 0.1])
    left = np.arange(BANK_LEFT[0], BANK_LEFT[1] + 1, BANK_STEP_M)
    at = np.stack([f.xy(s, np.full(len(s), v)) for v in left], 1)
    tiles = [Tile(ROOT / f"data/open_air/red_north/lidar_s{k}.npz") for k in (25500, 26000)]
    near = np.vstack([np.load(ROOT / f"data/red_line/ground/near_s{k}.npz")["verts"] for k in (25500, 26000)])
    near = near[np.hypot(*(near[:, :2] - at.mean((0, 1))).T) < 200]
    ours, rail = (v.reshape(at.shape[:2]) for v in (LinearNDInterpolator(near[:, :2], near[:, 2])(at.reshape(-1, 2)), np.repeat(f.rail(s), len(left))))
    up = sample(tiles, at.reshape(-1, 2))[1].reshape(ours.shape) - UNDER_LIDAR_M
    p = south[(south[:, 4] > BANK_S[0] - 40) & (south[:, 4] < BANK_S[1] + 40)]
    gap = np.abs(left), np.hypot(*(at[:, :, None] - p[None, None, :, 1:3]).transpose(3, 0, 1, 2)).min(-1)  # to our track, to the southbound one
    theirs = left[gap[1].argmin(1)][:, None]
    up = under_roads(at, up)
    roof = (left > -BOX_SIDE_M - BANK_STEP_M) & (left < theirs + BOX_SIDE_M + BANK_STEP_M)
    inside = ((s >= BOX_S[0]) & (s <= BOX_S[1]))[:, None]
    up = np.where(roof & inside, np.maximum(up, rail + BOX_ROOF_M), up)
    up = np.where(~inside & ((gap[0] < BOX_SIDE_M + BANK_STEP_M) | (gap[1] < BOX_SIDE_M + BANK_STEP_M)), np.minimum(up, rail + BED_M), up)
    sunk = ~(up > ours)  # also where there is no lidar
    up = np.where(sunk, np.fmin(up, ours - SUNK_M), up)
    corners = sunk[:-1, :-1] & sunk[1:, :-1] & sunk[:-1, 1:] & sunk[1:, 1:]
    for lip, outside in zip(np.searchsorted(s, lips), (-1, 0)):
        up[lip, roof[lip]] = rail[lip, roof[lip]] + LIP_M
        corners[lip + outside] |= roof[lip, :-1] & roof[lip, 1:]  # nothing hangs from there across the opening
    return {"rows": np.dstack([at, up]).round(3).tolist(), "foot": float(np.nanmin(ours)), "hidden": corners.tolist()}


def plan(f: Frame) -> dict:
    corridor = {n: Beside(f, np.array(json.loads((ROOT / f"data/red_line/corridor/track_{n}.json").read_text())["points"], float)) for n in ("01", "10", "11", "12")}
    theirs_at = np.array(json.loads((ROOT / "assets/sf/centerline_red_toward_millbrae.json").read_text())["points"], float)
    south = Beside(f, theirs_at)
    # Before the street bridge the four stand only 0.4 to 1 m over ours: low banks of gravel, no walls.
    s = steps(BERM_S, BRIDGE_S)
    (l12, _), (l01, _), (l10, _), (l11, _), (theirs, _) = (t.at(s) for t in (corridor["12"], corridor["01"], corridor["10"], corridor["11"], south))
    late = s >= 25450.0  # 10 and 11 leave our tracks' switches just before
    fills = [fill(f, s, l12 - BESIDE_M, l01 + BESIDE_M, [corridor["12"], corridor["01"]], (True, True)),
             fill(f, s[late], np.maximum(l10 - BESIDE_M, theirs + NEAREST_M)[late], l10[late] + BESIDE_M, [corridor["10"]], (True, True)),
             fill(f, s[late], l11[late] - BESIDE_M, np.minimum(l11 + BESIDE_M, -NEAREST_M)[late], [corridor["11"]], (True, True))]

    s = steps(WALLS_S, MOUTH_S)
    (l12, u12), (l01, u01), (l10, u10), (l11, u11), (theirs, _) = (t.at(s) for t in (corridor["12"], corridor["01"], corridor["10"], corridor["11"], south))
    middle = np.clip(l12 - BESIDE_M, NEAREST_M, FACE_M), np.clip(l01 + BESIDE_M, theirs - FACE_M, theirs - NEAREST_M)  # our left wall, the southbound track's right one
    ours = np.clip(l11 + BESIDE_M, -FACE_M, -NEAREST_M)
    walls = [wall(f, "left", s, middle[0], u12 - UNDER_RAIL_M), wall(f, "right", s, middle[1], u01 - UNDER_RAIL_M)]
    tops = [(s, middle[0] + WALL_T / 2, u12 - UNDER_RAIL_M + COPING_M), (s, middle[1] - WALL_T / 2, u01 - UNDER_RAIL_M + COPING_M)]
    # The outer two walls are there from s 25540 and 25602 on. Each gets its low beginning, led into its first point.
    edges = []
    for side, mine, up, sign in (("right", ours, u11, -1), ("left", theirs + FACE_M, u10, 1)):
        there = found_wall(side)
        old = Beside(f, np.column_stack([0 * there[:, 0], there[:, 0], there[:, 1], there[:, 3], [f.line.s[np.hypot(*(f.line.xy - q).T).argmin()] for q in there[:, :2]]]))
        joins = old.s[0]
        ease = np.clip((s - joins + 20.0) / 20.0, 0, 1)
        face = np.where(s < joins, mine + ease * (old.left[0] - mine), np.interp(s, old.s, old.left))
        top = np.where(s < joins, up - UNDER_RAIL_M + ease * (old.up[0] - np.interp(joins, s, up) + UNDER_RAIL_M), np.interp(s, old.s, old.up))
        new = s < joins
        at = np.r_[s[new], joins]
        walls.append(wall(f, side, at, np.interp(at, s, face) if len(at) < 2 else np.r_[face[new], old.left[0]], np.r_[top[new], old.up[0]]))
        tops.append((s, face + sign * WALL_T / 2, top + COPING_M))
        edges.append(face + sign * WALL_T / 2)
    fills += [fill(f, s, middle[0] + WALL_T / 2, middle[1] - WALL_T / 2, [corridor["12"], corridor["01"]], (False, False)),
              fill(f, s, l11 - OUTER_M, edges[0], [corridor["11"]], (True, False)),
              fill(f, s, edges[1], l10 + OUTER_M, [corridor["10"]], (False, True))]
    fills.append(bank(f, theirs_at))
    inner = np.minimum(middle[1] + LEDGE_W, theirs - LEDGE_CLEAR_M)
    ledge = bar(f, s, middle[1] - 0.05, np.maximum(inner, middle[1]), f.rail(s) - FOOT_M, f.rail(s) + LEDGE_UP)
    for at, face in ((0.0, middle[0]), (0.0, ours), (theirs, middle[1])):
        assert (np.abs(at - face) >= NEAREST_M - 1e-6).all(), "a wall stands too near a track"
    return {"s0": BERM_S, "s1": BANK_S[1], "walls": walls, "bars": [ledge], "fills": fills,
            "railings": [np.column_stack([f.xy(a, left), up]).round(3).tolist() for a, left, up in tops]}


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT
    made = plan(Frame())
    (out / "macarthur_north.json").write_text(json.dumps(made))
    for w in made["walls"]:
        tall = [p[3] + COPING_M - p[2] - FOOT_M for p in w["points"]]
        print(f"{w['side']:5} wall s {w['s0']:.0f} to {w['s1']:.0f}: {tall[0]:.1f} to {tall[-1]:.1f} m over the rail")


if __name__ == "__main__":
    main()
