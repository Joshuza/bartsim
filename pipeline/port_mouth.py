"""The cut where the Transbay Tube comes up in Oakland, s 17757 to 17995: two concrete walls with mesh fences on
them, and the walk between the tracks at the mouth. port_mouth_ground.py makes the ground round it.

The lidar has it all: the fences are its highest returns beside the tracks, and the ground behind a wall is level.

  tools/lidar/.venv/bin/python pipeline/port_mouth.py [OUT_DIR]
Reads  data/open_air/west_oakland/lidar_s17500.npz and lidar_s18000.npz (USGS 3DEP).
Writes data/port/mouth.json: walls and walks as pipeline/open_air_walls.py has them.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import median_filter, uniform_filter1d

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]
import red_line_ground as rg  # noqa: E402

OUT = ROOT / "data" / "port"
LINES = ROOT / "assets" / "sf"  # the driven lines the walk keeps clear of (a trial may point this at its own)
MOUTH_S, FENCE_END_S, STEP_M = 17757.2, 17995.0, 2.0
SIDES = {"right": ((-4.0, -2.0), (-6.5, -4.5), -1), "left": ((6.0, 8.5), (8.6, 10.5), 1)}  # metres left of our track: where the fence is, where the ground behind it is, and the way out
FACE_M = 0.15  # the fence stands this far behind the wall's face
# The railing and the left wall come no nearer to any other line a train drives; the southbound line is
# 5.4 m from ours at the mouth and 4.30 m from s 18050 on (following the lidar). From that line: the car's widest half, 1.68 m with its doors out
# (blender/tunnel_clearance.py CAR_HALF, from bart.gov's car widths), sim/scripts/intrusions.mjs's 5 cm, 4.5 in for the
# car's yaw and sway on ballasted track (MARTA System Design Criteria vol. 1, 1997: not BART's, whose dynamic envelope
# figure is not published that we could find), and the bars' 5 cm.
THEIR_CLEAR_M = 1.68 + 0.05 + 4.5 * 0.0254 + 0.05
CURB_BACK_M = 2.62  # each wall face 2 cm behind West Oakland's ramp curb, whose outer face stands 2.60 m from its track
# (blender/build_west_oakland.py DECK_R - 0.25 by ours, DECK_L + 0.25 moving with the other track by it); on that plane, or
# crossing it, the two flickered (check_flicker). It is wider than the stray check's wall line by the other track
# (sim/scripts/stray-triangles.mjs HALF_M: walls stand from about 2.3 m; a wall top 4 m up nearer reads as a sheet).
CLEAR_M = {"right": CURB_BACK_M, "left": CURB_BACK_M}  # from ours on the right, from the other track on the left. A car is 1.6 m to each side. The fences stand 10 m apart at the mouth, 9 m at the bridge, the tracks 5 m
FOOT_M = 1.4  # the wall's foot under the rail: the floor of the cut at the mouth
CURB_M = 0.0  # where the ground falls away the wall stays a curb this high over the rail (its coping comes on top)
COPING_M, WALL_T = 0.3, 0.4  # blender/build_open_air_walls.py
WALK = ((17760.0, 17812.0), 3.05, 1.95)  # s, its edge by the other track with the railing, its edge by ours [FILM]


class Lidar:
    def __init__(self) -> None:
        self.tiles = [np.load(ROOT / f"data/open_air/west_oakland/lidar_s{s}.npz") for s in (17500, 18000)]

    def read(self, name: str, places: np.ndarray) -> np.ndarray:
        out = np.full(len(places), np.nan)
        for tile in self.tiles:
            cell = np.floor((places - tile["near_box"][:2]) / tile["cells"][0]).astype(int)
            on = (cell >= 0).all(1) & (cell[:, 1] < tile[name].shape[0]) & (cell[:, 0] < tile[name].shape[1]) & np.isnan(out)
            out[on] = tile[name][cell[on, 1], cell[on, 0]]
        return out


def rows(line: rg.Line, s: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The middle of our track at s, the way to its left and the rail's height."""
    at = np.column_stack([np.interp(s, line.s, line.xy[:, k]) for k in (0, 1)])
    along = np.column_stack([np.interp(s, line.s, line.t[:, k]) for k in (0, 1)])
    along /= np.hypot(*along.T)[:, None]
    return at, np.column_stack([-along[:, 1], along[:, 0]]), np.interp(s, line.s, line.u)


def smooth(values: np.ndarray) -> np.ndarray:
    return uniform_filter1d(median_filter(values, 15, mode="reflect"), 9, mode="nearest")


def wall(line: rg.Line, lidar: Lidar, side: str) -> tuple[dict, np.ndarray]:
    """The run and its face (metres left of our track), at every STEP_M."""
    fence, behind, out = SIDES[side]
    s = np.arange(MOUTH_S, FENCE_END_S, STEP_M)
    at, left, rail = rows(line, s)
    over = np.arange(*fence, 0.25)
    high = np.array([lidar.read("dsm", at + o * left) for o in over]).T - rail[:, None]
    inside = np.interp(s, line.s, line.off) if out > 0 else 0.0  # the other track at each row: it spreads to 5.4 m at the mouth
    face = smooth(over[np.nanargmax(high, axis=1)]) - out * FACE_M
    face = inside + out * np.maximum(out * (face - inside), CLEAR_M[side])
    ground = smooth(np.nanmedian([lidar.read("dtm", at + o * left) for o in np.arange(*behind, 0.25)], axis=0))
    top = np.maximum(ground, rail + CURB_M)
    panel = smooth(np.nanmax(high, axis=1)) + rail - top - COPING_M
    points = np.column_stack([at + face[:, None] * left, rail - FOOT_M, top, panel]).round(3)
    return {"side": side, "s0": s[0], "s1": s[-1], "osm_ways": [], "points": points.tolist()}, face


def nearest_other(at: np.ndarray, left: np.ndarray) -> np.ndarray:
    """How far left of our track the nearest other driven line lies, at each row (every centerline_*.json in LINES)."""
    from scipy.spatial import cKDTree  # noqa: PLC0415
    best = np.full(len(at), np.inf)
    for path in sorted(LINES.glob("centerline_*.json")):
        p = np.array(json.loads(path.read_text())["points"], float)[:, 1:3]
        d, i = cKDTree(p).query(at)
        off = ((p[i] - at) * left).sum(1)
        best = np.where((d < 15) & (off > 1.0) & (off < best), off, best)
    return best


def walk(line: rg.Line) -> dict:
    (a, b), by_theirs, by_ours = WALK
    at, left, rail = rows(line, np.arange(a, b, STEP_M))
    theirs = np.minimum(by_theirs, nearest_other(at, left) - THEIR_CLEAR_M)
    assert (theirs - by_ours > 0.4).all(), "no room for the walk between the tracks"
    return {"rail": True, "points": np.column_stack([at + theirs[:, None] * left, at + by_ours * left, rail]).round(3).tolist()}


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT
    out.mkdir(parents=True, exist_ok=True)
    line, lidar = rg.Line(), Lidar()
    walls = []
    for side in SIDES:
        run, face = wall(line, lidar, side)
        walls.append(run)
        p = np.array(run["points"])
        theirs = 0 if side == "right" else np.interp(np.arange(MOUTH_S, FENCE_END_S, STEP_M), line.s, line.off)
        assert (np.abs(face - theirs) >= CLEAR_M[side] - 0.01).all(), "a wall in the way of a train"
        print(side, "face", face[[0, 40, 80, -1]].round(2), "wall", (p[[0, 40, 80, -1], 3] - p[[0, 40, 80, -1], 2]).round(2), "fence", p[[0, 40, 80, -1], 4].round(2))
    plan = {"stretch": "port", "route": None, "walls": walls, "walks": [walk(line)], "walk_up": 0.05}
    (out / "mouth.json").write_text(json.dumps(plan))


if __name__ == "__main__":
    main()
