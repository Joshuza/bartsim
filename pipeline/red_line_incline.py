"""The Red Line's rail height from Oakland's tunnel mouth up to MacArthur, and of the four tracks that climb away
north of the station, read from the USGS 3DEP lidar.

build_red_line.py took the ground there, smoothed: at the mouth the rail lay 1.3 m too high, and 280 m on, by
the bridge at s 23700, 2 m too low. The lidar shows one even climb of 4 percent on both tracks, which then
eases off onto the bridge. The four tracks beside ours at s 25322 to 25640 were drawn level with ours; three of
them climb with the freeway and lie 5.4 m over ours at the end, the fourth 2.9 m.

What is measured and what is not:
  from the mouth (s 23417) on     the trackbed in the lidar, ground and bridge deck points, plus RAIL_OVER_BED_M
  s 22950 to the mouth            ASSUMED: a tunnel's floor is not in any lidar. The rail takes the smoothest way
                                  from its old height past 19th Street to the measured height and slope at the mouth
  steepest grade                  4 percent, as build_red_line.MAX_GRADE
  the curves in the slope         not checked against a BART figure: none was found (radius at least CURVE_M here)

How: the lidar points within HALF_M of each track's middle are put into steps of STEP_M. In each step every height
with enough points counts as a level, and the bed is the chain of levels that runs on evenly from the known
height in the north, so a bridge over the line and a train on it drop out. The rail is the line nearest that bed
whose slope changes most evenly, within the limits above (linear programming).

The lidar lies 0.80 m east and 0.60 m south of the map here: it uses NAD83, and the map WGS84, which are
1.4 m apart in this region. SHIFT was fitted on the rails themselves at 19 places between s 18300 and 25400.

Run with the lidar environment:  tools/lidar/.venv/bin/python pipeline/red_line_incline.py [--check]
Reads  assets/sf/centerline_red.json and centerline_red_other.json, data/red_line/corridor/track_*.json and the
       public lidar store (kept in data/open_air/cache).
Writes data/red_line/rail_heights.json (one stretch, read by build_centerline.rail_heights), the part of
       data/red_line/southbound_heights.json under Oakland that has to follow, and data/red_line/climbing_tracks.json
       (read by red_corridor_tracks.py). Then run with --line to put the heights into centerline_red.json, and
       after it red_line_open.py, build_reverse_lines.py and red_corridor_tracks.py.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SF, RED_LINE = ROOT / "assets" / "sf", ROOT / "data" / "red_line"
HEIGHTS, SOUTHBOUND, CLIMBING = (RED_LINE / f"{n}.json" for n in ("rail_heights", "southbound_heights", "climbing_tracks"))
SURVEY = "CA_AlamedaCo_2_2021"
SHIFT = np.array([0.80, -0.60])  # metres east and north, the lidar against the map
S0, MOUTH, S1 = 22950.0, 23420.0, 23840.0  # past 19th Street's station box (s 22928), the tunnel mouth, back on the old height
APART_S = 23140.0  # from here the two bores lie side by side (8 m), so the southbound one may take its own height
RAIL_OVER_BED_M = 0.2  # the drawn track's own, as the lidar reads it where the two agree
MAX_GRADE, CURVE_M = 0.04, 1800.0
STEP_M, HALF_M, LEVEL_M, LEAST = 2.0, 0.6, 0.15, 6
FIT_M = 5.0  # the fitted line has a point this often
CLIMBING_TRACKS = {"01": 154657788, "10": 154657680, "11": 154657614, "12": 154657746}  # corridor track and its first map way
CLIMB_EASE_M = {"01": 60.0, "10": 100.0, "11": 60.0, "12": 60.0}  # from the old height at the platform's end (01, 12) or at the switch off our tracks (10, 11)


def levels(s: np.ndarray, height: np.ndarray, start: float, end: float) -> list[tuple[float, list[float]]]:
    """Per step: every height at which at least LEAST points lie within LEVEL_M."""
    out = []
    for a in np.arange(start, end, STEP_M):
        h, found = np.sort(height[(s >= a) & (s < a + STEP_M)]), []
        while len(h) >= LEAST:
            i = int(np.argmax(np.searchsorted(h, h + LEVEL_M) - np.arange(len(h))))
            near = h[(h >= h[i]) & (h <= h[i] + LEVEL_M)]
            if len(near) < LEAST:
                break
            found.append(float(np.median(near)))
            h = h[(h < h[i] - LEVEL_M) | (h > h[i] + 2 * LEVEL_M)]
        out.append((a + STEP_M / 2, found))
    return out


def chain(steps: list[tuple[float, list[float]]], known: float) -> np.ndarray:
    """The bed: from the known height at the far end back, always the level nearest to where the last ones point."""
    rows, last = [], steps[-1][0] + STEP_M / 2
    for x, found in reversed(steps):
        back = rows[-min(len(rows), 10):]
        slope = (back[-1][1] - back[0][1]) / (back[-1][0] - back[0][0]) if len(back) >= 10 else 0.0
        want = (rows[-1][1] if rows else known) + slope * (x - last)
        near = [h for h in found if abs(h - want) < 0.2 + 0.03 * (last - x)]
        if near:
            rows.append((x, min(near, key=lambda h: abs(h - want))))
            last = x
    return np.array(rows[::-1])


def smoothest(s: np.ndarray, want: np.ndarray, ends: tuple[float, float, float, float], under: np.ndarray | None = None) -> np.ndarray:
    """Heights at s nearest the points want ([s, height]) with the most even slope; ends: the first two and last two heights.
    under: heights it must not rise above (NaN where free)."""
    from scipy.optimize import linprog  # noqa: PLC0415
    n, m, step = len(s), len(want), s[1] - s[0]
    i = np.clip(((want[:, 0] - s[0]) // step).astype(int), 0, n - 2)
    t = (want[:, 0] - s[i]) / step
    near = np.zeros((m, n))
    near[np.arange(m), i], near[np.arange(m), i + 1] = 1 - t, t
    slope = (np.eye(n, k=1) - np.eye(n))[:-1] / step
    bend = (slope[1:] - slope[:-1]) / step
    change = bend[1:] - bend[:-1]
    q = len(change)
    z, one = np.zeros, np.eye
    rows = [np.block([near, -one(m), z((m, q))]), np.block([-near, -one(m), z((m, q))]),
            np.block([change, z((q, m)), -one(q)]), np.block([-change, z((q, m)), -one(q)])]
    rows += [np.hstack([k * part, z((len(part), m + q))]) for part in (slope, bend) for k in (1, -1)]
    limit = [want[:, 1], -want[:, 1], z(2 * q), np.full(2 * (n - 1), MAX_GRADE), np.full(2 * (n - 2), 1 / CURVE_M)]
    if under is not None:
        held = np.isfinite(under)
        rows.append(np.hstack([one(n)[held], z((held.sum(), m + q))]))
        limit.append(under[held])
    fixed = z((4, n + m + q))
    fixed[[0, 1, 2, 3], [0, 1, n - 2, n - 1]] = 1
    got = linprog(np.r_[z(n), np.full(m, 1 / m), np.full(q, 150.0)], A_ub=np.vstack(rows), b_ub=np.concatenate(limit),
                  A_eq=fixed, b_eq=ends, bounds=[(None, None)] * n + [(0, None)] * (m + q))
    if not got.success:
        raise SystemExit(f"no line from s {s[0]:.0f} to {s[-1]:.0f} within the limits: {got.message}")
    return got.x[:n]


def fine(s: np.ndarray, u: np.ndarray, at: np.ndarray) -> np.ndarray:
    from scipy.interpolate import CubicSpline  # noqa: PLC0415
    return CubicSpline(s, u)(at)


def lidar_over(track: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The lidar within HALF_M of a track's middle ([s, east, north, up]): s on the track, and height."""
    from concurrent.futures import ThreadPoolExecutor  # noqa: PLC0415

    import laspy  # noqa: PLC0415
    import open_air_data as oa  # noqa: PLC0415
    import open_air_lidar as ol  # noqa: PLC0415
    import red_line_ground as rg  # noqa: PLC0415
    from scipy.spatial import cKDTree  # noqa: PLC0415
    line, survey = rg.Line(), ol.Project(SURVEY)
    keys = survey.nodes(oa.local_to_merc(line, track[::3, 1:3] + SHIFT), 8.0, ol.FULL_DEPTH)
    with ThreadPoolExecutor(8) as pool:
        files = list(pool.map(survey.node_path, keys))
    tree, tan = cKDTree(track[:, 1:3]), np.gradient(track[:, 1:3], axis=0)
    tan /= np.linalg.norm(tan, axis=1)[:, None]
    s, z = [], []
    for path in files:
        las = laspy.read(path)
        en = oa.merc_to_local(line, np.asarray(las.x, float), np.asarray(las.y, float)) - SHIFT
        far, k = tree.query(en, distance_upper_bound=4.0)
        ok = np.isfinite(far) & ~np.isin(las.classification, (7, 18))  # 7 and 18 are noise
        k, d = k[ok], en[ok] - track[k[ok], 1:3]
        left = d[:, 1] * tan[k, 0] - d[:, 0] * tan[k, 1]
        mid = np.abs(left) < HALF_M
        s.append((track[k, 0] + (d * tan[k]).sum(1))[mid])
        z.append(np.asarray(las.z, float)[ok][mid])
    return np.concatenate(s), np.concatenate(z)


def bed(track: np.ndarray, start: float, end: float) -> np.ndarray:
    s, z = lidar_over(track)
    return chain(levels(s, z, start, end), float(np.interp(end, track[:, 0], track[:, 3])) - RAIL_OVER_BED_M)


def main_line(red: np.ndarray) -> np.ndarray:
    """[s, rail] every 2 m from S0 to S1."""
    part = red[(red[:, 0] >= S0 - 20) & (red[:, 0] <= S1 + 20)]
    seen = bed(part, MOUTH, S1)
    s = np.arange(S0, S1 + 1, FIT_M)
    old = np.interp(s, red[:, 0], red[:, 3])
    new = smoothest(s, seen + [0, RAIL_OVER_BED_M], (*old[:2], *old[-2:]))
    off = seen[:, 1] + RAIL_OVER_BED_M - np.interp(seen[:, 0], s, new)
    print(f"our track: bed seen in {len(seen)} steps; the bed less the line: median {np.median(off):+.2f}, worst {np.abs(off).max():.2f} m")
    at = red[(red[:, 0] >= S0) & (red[:, 0] <= S1), 0]
    return np.column_stack([at, fine(s, new, at)])


def southbound(red: np.ndarray, new: np.ndarray, drop: np.ndarray) -> np.ndarray:
    """The drop file's [s, how far below ours] with the southbound rail on its own even way up to the mouth. While its bore
    is under ours it keeps the distance it had, or more."""
    s = np.arange(S0, MOUTH + 1, FIT_M)
    ours = np.interp(s, new[:, 0], new[:, 1])
    today = np.interp(s, drop[:, 0], drop[:, 1])
    ends = ours - np.where(s >= MOUTH - FIT_M - 1, 0.0, today)
    stacked = s <= APART_S
    rail = smoothest(s, np.column_stack([s[2:-2], (ours - today)[2:-2]]), (*ends[:2], *ends[-2:]), np.where(stacked, ours - today + 1e-6, np.nan))
    below = np.interp(drop[:, 0], s, ours - rail)
    inside = (drop[:, 0] >= S0) & (drop[:, 0] <= MOUTH)
    return np.column_stack([drop[:, 0], np.where(inside, below, np.where(drop[:, 0] > MOUTH, 0.0, drop[:, 1]))])


def climbing(name: str, red: np.ndarray) -> list[list[float]]:
    """[east, north, rail] along one of the tracks that climb away, eased in where it starts beside a track that stays."""
    d = json.loads((RED_LINE / "corridor" / f"track_{name}.json").read_text())
    if CLIMBING_TRACKS[name] not in d["osm_way_ids"]:
        raise SystemExit(f"track_{name} is another track now: look up the four tracks' numbers again")
    p = np.array([q[:5] for q in d["points"]], float)
    p[:, 3] = np.interp(p[:, 4], red[:, 0], red[:, 3])  # level with our track, where it starts
    s, z = lidar_over(p)
    top = np.array([(x, max(h)) for x, h in levels(s, z, 0.0, p[-1, 0]) if h])  # nothing lies over them, so the top is the bed
    steady = np.polynomial.Polynomial.fit(top[:, 0], top[:, 1], 5)
    for _ in range(5):  # without a passing train or a mast
        ok = np.abs(top[:, 1] - steady(top[:, 0])) < 0.3
        steady = np.polynomial.Polynomial.fit(top[ok, 0], top[ok, 1], 5)
    w = np.clip(p[:, 0] / CLIMB_EASE_M[name], 0, 1) if name in CLIMB_EASE_M else np.ones(len(p))
    w = w * w * (3 - 2 * w)
    rail = p[:, 3] + w * (steady(p[:, 0]) + RAIL_OVER_BED_M - p[:, 3])
    grade = np.diff(rail) / np.diff(p[:, 0])
    print(f"track {name}: {ok.mean():.0%} of the steps used, off the bed by {np.abs(top[ok, 1] - steady(top[ok, 0])).max():.2f} m at most; "
          f"rises {rail[-1] - p[-1, 3]:+.2f} m over the old height, steepest {100 * np.abs(grade).max():.2f} percent")
    return np.round(np.column_stack([p[:, 1:3], rail]), 3).tolist()


def check() -> None:
    s = np.arange(0.0, 600.0, 0.05)
    ground = 10 + 0.04 * s
    rng = np.random.default_rng(3)
    seen = ground + rng.normal(0, 0.03, len(s))
    over = np.where((s > 200) & (s < 240), ground + 6.0, seen)  # a bridge over the line hides the bed
    got = chain(levels(s, over, 0.0, 600.0), 10 + 0.04 * 600)
    assert np.abs(got[:, 1] - (10 + 0.04 * got[:, 0])).max() < 0.1 and got[0, 0] < 2, "the chain crosses a bridge and stays on the bed"
    at = np.arange(0.0, 601.0, 5.0)
    true = 0.04 * np.clip(at - 200, 0, 250) + 5
    line = smoothest(at, np.column_stack([at[2:-2], true[2:-2]]), (5.0, 5.0, true[-2], true[-1]))
    assert np.abs(np.diff(line)).max() / 5 <= MAX_GRADE + 1e-9 and np.abs(line - true).max() < 1.0, "the line keeps the limits and rounds a 4 percent corner off by under 1 m"


def put_into_line() -> None:
    """rail_heights.json's stretch into centerline_red.json, which is what build_red_line.py would write."""
    import build_centerline as bc  # noqa: PLC0415
    red = json.loads((SF / "centerline_red.json").read_text())
    s, old = np.array([q[:4] for q in red["points"]], float)[:, [0, 3]].T
    new = bc.rail_heights(s, old)
    moved = np.abs(new - old) > 0.0005
    if moved.any() and (s[moved].min() < S0 or s[moved].max() > S1):
        raise SystemExit(f"heights outside s {S0:.0f} to {S1:.0f} would move too: s {s[moved].min():.0f} to {s[moved].max():.0f}")
    points = [[*q[:3], round(float(u), 3)] if m else q for q, u, m in zip(red["points"], new, moved)]
    (SF / "centerline_red.json").write_text(json.dumps({**red, "points": points}, separators=(",", ":"), ensure_ascii=False))
    print(f"centerline_red.json: {moved.sum()} points moved, by {(new - old).min():+.2f} to {(new - old).max():+.2f} m")


def main() -> None:
    check()
    if "--check" in sys.argv:
        return print("red_line_incline: ok")
    if "--line" in sys.argv:
        return put_into_line()
    red = np.array([q[:4] for q in json.loads((SF / "centerline_red.json").read_text())["points"]], float)
    new = main_line(red)
    heights = json.loads(HEIGHTS.read_text())
    others = [r for r in heights["stretches"] if not (r[0][0] == S0 and r[-1][0] == S1)]
    note = (f" s {S0:.0f} to {S1:.0f}: pipeline/red_line_incline.py. From the tunnel mouth at s 23417 on measured in the lidar, "
            "before it ASSUMED; its vertical curves are not checked against a BART figure.")
    HEIGHTS.write_text(json.dumps({"about": heights["about"].split(f" s {S0:.0f} to")[0] + note, "stretches": others + [np.round(new, 3).tolist()]}) + "\n")
    low = json.loads(SOUTHBOUND.read_text())
    drop = southbound(red, new, np.array(low["oakland_drop"]))
    SOUTHBOUND.write_text(json.dumps({**low, "oakland_drop": np.round(drop, 3).tolist()}) + "\n")
    CLIMBING.write_text(json.dumps({"about": "Read by pipeline/red_corridor_tracks.py: east, north and rail height of the tracks that climb away from "
                                             "ours north of MacArthur, measured in the lidar by pipeline/red_line_incline.py.",
                                    "tracks": [climbing(n, red) for n in CLIMBING_TRACKS]}) + "\n")
    print("wrote", HEIGHTS.name, SOUTHBOUND.name, CLIMBING.name)


if __name__ == "__main__":
    main()
