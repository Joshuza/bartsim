"""San Bruno's track where the lidar sees it: 7 m lower and up to 7 m further right than OpenStreetMap has it.

The survey sees the platform, the other track's bed and its wall through the two open ends of the station. The table
data/red_line/san_bruno.json holds, for the forward s, how far each point moves east and north, and the new height of
the rail. All three Red Line centerlines read it, so both tracks move together and stay as far apart as they were.

Every point keeps its s. So platforms, stations, signals and all that is placed along s keep their numbers, and a metre
of s is 0.997 to 1.001 m of track there. For that the scripts that work from a finished line take the move out first
(put_back), make their own line from the map as before, and move it at the end (moved).

  tools/lidar/.venv/bin/python pipeline/red_line_san_bruno.py     checks the table and the lines in assets/sf
Reads data/red_line/san_bruno.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
TABLE = ROOT / "data" / "red_line" / "san_bruno.json"
PLATFORM_SOURCE = ("USGS 3DEP lidar, seen through the station's open ends: platform 3.52 m at its middle, falling 0.31 percent to the "
                   "north, the rail 1.07 m under it")
PROFILE_NOTE = (" San Bruno lies where the lidar sees its platform (data/red_line/san_bruno.json). The dip under Colma Creek, "
                "s -10930 to -10740, is an estimate: the creek's bed is at 4.1 m and the subway has to pass 6.5 m under it.")


def table() -> np.ndarray:
    """Rows of forward s, metres east, metres north, rail height."""
    return np.array(json.loads(TABLE.read_text())["rows"], float)


def _shift(points: list[list[float]], sign: float) -> tuple[list[list[float]], np.ndarray]:
    """The points with their east and north moved, and the forward s of each."""
    s = np.array([p[4] if len(p) > 4 else p[0] for p in points], float)
    at, east, north, _ = table().T
    de, dn = (sign * np.interp(s, at, c, left=0.0, right=0.0) for c in (east, north))
    out = [p if not a and not b else [p[0], round(p[1] + float(a), 3), round(p[2] + float(b), 3), *p[3:]] for p, a, b in zip(points, de, dn)]
    return out, s


def moved(points: list[list[float]]) -> list[list[float]]:
    """A line's points [s, east, north, up, (forward s)] as the map has them -> where the lidar sees the track."""
    out, s = _shift(points, 1.0)
    at, _, _, up = table().T
    inside = (s >= at[0]) & (s <= at[-1])
    heights = np.interp(s, at, up)
    return [[*p[:3], round(float(u), 3), *p[4:]] if k else p for p, k, u in zip(out, inside, heights)]


def put_back(points: list[list[float]]) -> list[list[float]]:
    """The other way round, in plan only: the heights stay new, as no map has the old ones."""
    return _shift(points, -1.0)[0]


def check() -> None:
    t = table()
    assert (np.diff(t[:, 0]) > 0).all(), "the table's s must rise"
    assert np.hypot(*t[[0, -1], 1:3].T).max() < 0.01, "the line must meet the map's again at both ends"
    grade = np.abs(np.diff(t[:, 3]) / np.diff(t[:, 0]))
    assert grade.max() < 0.02, f"a grade of {100 * grade.max():.1f} percent in a subway that has 0.5"
    line = [[s, 10.0 * k, -3.0 * k, 5.0] for k, s in enumerate(np.arange(t[0, 0] - 50, t[-1, 0] + 50, 2.0))]
    there = moved(line)
    back = np.array(put_back(there))
    assert np.abs(back[:, :3] - np.array(line)[:, :3]).max() < 0.0011, "there and back again"
    assert there[0] == line[0] and there[-1] == line[-1], "points outside the table stay"
    assert [p[0] for p in there] == [p[0] for p in line], "every point keeps its s"
    own = [[1000.0 + k, p[1], p[2], p[3], p[0]] for k, p in enumerate(reversed(line))]
    assert np.allclose(np.array(moved(own))[::-1, 1:4], np.array(there)[:, 1:4]), "a southbound line goes by its forward s"
    for name in ("centerline_red", "centerline_red_other", "centerline_red_toward_millbrae"):
        pts = json.loads((ROOT / "assets" / "sf" / f"{name}.json").read_text())["points"]
        p = np.array(pts)
        s = p[:, 4] if p.shape[1] > 4 else p[:, 0]
        on = (s >= t[0, 0]) & (s <= t[-1, 0])
        off = np.abs(p[on, 3] - np.interp(s[on], t[:, 0], t[:, 3])).max()
        assert off < 0.002, f"{name}: its rail is up to {off:.2f} m off the table; run the line scripts again"


if __name__ == "__main__":
    check()
    print("red_line_san_bruno checks pass")
