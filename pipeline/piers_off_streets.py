"""Slides the aerial track's columns along the line until they stand beside the streets, not in them.

pipeline/red_line_open.py sets a pier every 25 m whatever lies below, so one in seven stood in a roadway;
BART's engineers stepped over the streets. Here each run of piers is moved as little as it
takes, with no span outside SPAN_M. A pier that cannot get clear (the viaduct runs along the street) stays,
and pipeline/street_surfaces.py puts a raised island round it. The SFO wye's piers stay where they are.

  tools/lidar/.venv/bin/python pipeline/piers_off_streets.py            (says what would move)
  tools/lidar/.venv/bin/python pipeline/piers_off_streets.py --write    (after red_line_open.py; then
                                        pipeline/street_surfaces.py and blender/build_red_aerial.py)
Reads and writes data/red_line/aerial_piers.json; reads the near tiles' ground and street data.
"""
from __future__ import annotations

import json
import sys

import numpy as np
import shapely

import build_centerline as bc
import red_line_ground as rg
from red_line_open import FLY_S, PIERS
from street_surfaces import Ground, all_ways, near_tiles, roadway

SPAN_M = (16.0, 34.0)   # ASSUMED: the shortest and longest span; evenly set they are 24 to 28 m
SLIDE_M, STEP_M = 10.0, 0.5
CLEAR_M = 1.3           # a column's centre this far from the kerb: 0.8 m of column and 0.5 m to spare
# [LIDAR] The bridge south of MacArthur: its six columns stand where the survey shows them, whatever lies below.
MEASURED_S = (23678.0, 23830.0)  # from the south end of the bridge
MEASURED = [
    {"s": 23711.0, "l": 4.919, "east": 14489.3175, "north": 8737.3355, "rail_u": 14.482, "ground_u": 8.68},
    {"s": 23735.0, "l": 4.823, "east": 14493.7755, "north": 8761.1015, "rail_u": 14.986, "ground_u": 9.14},
    {"s": 23755.5, "l": 4.702, "east": 14498.152, "north": 8780.74, "rail_u": 15.318, "ground_u": 9.31},
    {"s": 23780.5, "l": 4.534, "east": 14504.4545, "north": 8806.0695, "rail_u": 15.627, "ground_u": 9.47},
    {"s": 23801.5, "l": 4.438, "east": 14509.536, "north": 8825.4505, "rail_u": 15.776, "ground_u": 10.14},
    {"s": 23821.5, "l": 4.379, "east": 14514.68, "north": 8844.793, "rail_u": 15.987, "ground_u": 9.88},
]
IN_STREET = 1e4         # the cost of standing in a street, far above any slide's


def settled(s: np.ndarray, blocked: np.ndarray, slides: np.ndarray) -> np.ndarray:
    """Each pier's slide, for one run of piers at s: blocked[k, j] says pier k would stand in a street after
    slides[j]. The cheapest set of slides, found pier by pier, whose spans all keep within SPAN_M."""
    cost = slides ** 2 + IN_STREET * blocked
    total, came = cost[0], []
    for k in range(1, len(s)):
        span = s[k] + slides[None, :] - s[k - 1] - slides[:, None]
        step = total[:, None] + np.where((span >= SPAN_M[0]) & (span <= SPAN_M[1]), 0.0, np.inf)
        came.append(step.argmin(0))
        total = step.min(0) + cost[k]
    j = [int(total.argmin())]
    for back in reversed(came):
        j.append(int(back[j[-1]]))
    return slides[j[::-1]]


def runs(piers: list[dict]) -> list[list[int]]:
    """The piers of each unbroken stretch of aerial, as places in the list."""
    out, last = [], -np.inf
    for k, p in enumerate(piers):
        if p["s"] <= FLY_S[1] or "on" in p:
            continue
        if p["s"] - last > SPAN_M[1]:
            out.append([])
        out[-1].append(k)
        last = p["s"]
    return out


def moved(line: rg.Line, piers: list[dict], street: shapely.Geometry) -> list[dict]:
    slides = np.arange(-SLIDE_M, SLIDE_M + STEP_M / 2, STEP_M)
    slides = slides[np.argsort(np.abs(slides), kind="stable")]  # of equal ones the first is taken, so none moves for nothing
    left = np.column_stack([-line.t[:, 1], line.t[:, 0]])
    along = lambda s, row: np.interp(s, line.s, row)  # noqa: E731
    near = street.buffer(CLEAR_M)
    shapely.prepare(near)
    grounds = [Ground(g["verts"], g["faces"]) for g in (np.load(rg.OUT / f"{n}.npz") for n in near_tiles())]
    out = list(piers)
    for run in runs(piers):
        s, l0 = (np.array([piers[k][key] for k in run]) for key in ("s", "l"))
        at = s[:, None] + slides
        l = l0[:, None] + (along(at, line.off) - along(s, line.off)[:, None]) / 2  # still halfway between the tracks
        xy = np.stack([along(at, line.xy[:, c]) + l * along(at, left[:, c]) for c in (0, 1)], -1)
        pick = settled(s, shapely.contains_xy(near, *xy.reshape(-1, 2).T).reshape(at.shape), slides)
        for i, (k, d) in enumerate(zip(run, pick)):
            if d == 0:
                continue
            j = int(np.flatnonzero(slides == d)[0])
            ground = next((z for g in grounds if np.isfinite(z := g.height(xy[i, j])[0])), piers[k]["ground_u"])
            out[k] = {**piers[k], "s": round(float(at[i, j]), 2), "l": round(float(l[i, j]), 3), "east": float(xy[i, j, 0]), "north": float(xy[i, j, 1]),
                      "rail_u": round(piers[k]["rail_u"] + float(along(at[i, j], line.u) - along(s[i], line.u)), 3), "ground_u": round(float(ground), 3)}
    return out


def with_measured(piers: list[dict]) -> list[dict]:
    """The piers with the measured ones in place of whatever stood between MEASURED_S."""
    rest = [p for p in piers if not MEASURED_S[0] < p["s"] < MEASURED_S[1]]
    return sorted([*rest, *MEASURED], key=lambda p: p["s"])


def check() -> None:
    """A street 14 m wide under the third of five piers: only as much moves as must, and the spans hold."""
    slides = np.arange(-10, 10.5, 0.5)
    slides = slides[np.argsort(np.abs(slides), kind="stable")]
    s = np.arange(5) * 25.0
    at = s[:, None] + slides
    got = s + settled(s, (at > 42) & (at < 56), slides)
    assert not ((got > 42) & (got < 56)).any() and got[2] == 56.0, got
    assert (np.diff(got) >= SPAN_M[0]).all() and (np.diff(got) <= SPAN_M[1]).all(), np.diff(got)
    assert (got == s).sum() == 4, "the others stay"
    assert (settled(s, at > -1e9, slides) == 0).all(), "a viaduct along a street keeps its piers"
    even = [{"s": x} for x in np.arange(23650.0, 23900.0, 25.0)]
    once = with_measured(even)
    assert [p for p in once if p in MEASURED] == MEASURED and with_measured(once) == once, "the measured piers replace the even ones"


def main() -> None:
    check()
    line = rg.Line()
    data = json.loads(PIERS.read_text())
    street = roadway(all_ways(line)[0])
    shapely.prepare(street)
    new = moved(line, data["piers"], street)
    inside = [int(shapely.contains_xy(street, [p["east"] for p in rows], [p["north"] for p in rows]).sum()) for rows in (data["piers"], new)]
    slid = np.array([abs(a["s"] - b["s"]) for a, b in zip(data["piers"], new)])
    s = [np.array([p["s"] for p in new])[run] for run in runs(data["piers"])]
    spans = np.concatenate([np.diff(r) for r in s])
    bc.log(f"{len(new)} piers: {inside[0]} stood in a roadway, {inside[1]} do now; {(slid > 0).sum()} slid, "
           f"{slid[slid > 0].mean():.1f} m on average and {slid.max():.1f} m at most; spans {spans.min():.1f} to {spans.max():.1f} m")
    if "--write" in sys.argv:
        PIERS.write_text(json.dumps({**data, "piers": with_measured(new)}, indent=0) + "\n")
        bc.log(f"wrote {PIERS.relative_to(bc.ROOT)}")


if __name__ == "__main__":
    main()
