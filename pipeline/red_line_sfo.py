"""The rail's height round the SFO wye, read from the USGS 3DEP lidar's surface model.

build_red_line.py ASSUMES aerial track 6.7 m over the ground. The real viaduct to the airport climbs to 19 m, and
the southbound track flies over ours at 21.5 m, so the sim's rail lay about 9 m too low from s -16950 to -14400.

How: the lidar's surface over each track is the deck or the ballast, except where it caught a train (3.2 m
tall), a canopy or a tree, or looked past the deck's edge to the street. GUIDE is the line the clean readings
follow, read off by eye at the heights in its comments. A reading within NEAR_M of it counts, as does one a
train's height over it, less the train, and red_line_decks.steady fits a smooth curve through them all.
Where the lidar cannot see the track (the platforms under their roof, the tunnel) the guide itself counts lightly.

The three tracks are tied where they run on one deck: the Millbrae leg takes ours from the junction to the
platform, and the other track takes ours from its crossover to the platform.

Run with the lidar environment:  tools/lidar/.venv/bin/python pipeline/red_line_sfo.py
Reads  data/open_air/red_south and red_millbrae lidar_s*.npz, assets/sf/centerline_red*.json (where the tracks run).
Writes data/red_line/sfo_heights.json: per track, [arclength, rail height] every 2 m. Arclengths are the player's
       (s_main for the other track). at_sfo hands them to the scripts that write the centerlines. Those and the
       models on them go live together.
       Until the SFO station is built for the raised rail, RAISED is False and at_sfo leaves the old heights alone.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from red_line_decks import MAX_GRADE, steady

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
OUT = ROOT / "data" / "red_line" / "sfo_heights.json"
RAISED = False  # True once the station, aerials and tunnels for the raised rail go into the game
# Until then the southbound track keeps the flyover that is in the game, with its rail up to 10.8 m lower.
LOW = OUT.with_name("southbound_heights.json")
LOW_TO_S = -13960.0  # where that ends
TRAIN_UP, NEAR_M = 3.2, 0.5  # red_line_decks.py gives the train's height; the guide is good to about 0.3 m
JOIN_M = 60.0  # the fit is led onto our rail over this
JUNCTION_M = 12.0  # past the points where two tracks part, their decks are still one
MIN_VERTICAL_RADIUS_M = 1500.0  # ASSUMED: BART's own minimum was not found; a 3 percent change then takes 45 m or more
PLATFORM_RAIL = 15.35  # ASSUMED level through the platforms, which their roof hides: the deck is 15.7 m at s -15378, just north of them
# [arclength, height]: clean lidar readings (both rails' width agrees), metres over sea level as the centerline's.
GUIDE = {
    "red": ((-15648, PLATFORM_RAIL), (-15414, PLATFORM_RAIL), (-15378, 15.66), (-15340, 16.09), (-15280, 16.61), (-15220, 17.03), (-15100, 18.0),
            (-15048, 18.39), (-14988, 18.80), (-14928, 19.06), (-14868, 18.85), (-14778, 17.12), (-14748, 16.15), (-14718, 15.2),
            (-14688, 14.4), (-14658, 13.39), (-14598, 11.6), (-14568, 10.7), (-14508, 8.85), (-14478, 8.0), (-14448, 7.1),
            (-14418, 6.35), (-14388, 5.77), (-14268, 5.5), (-14208, 5.46)),
    "other": ((-15010, 18.66), (-14950, 19.04), (-14920, 19.2), (-14890, 19.85), (-14860, 20.5), (-14770, 21.33), (-14740, 21.48), (-14710, 21.5),
              (-14680, 21.24), (-14650, 20.87), (-14620, 20.3), (-14590, 19.3), (-14560, 18.46), (-14500, 16.67), (-14470, 15.72),
              (-14440, 14.95), (-14380, 13.31), (-14290, 10.41), (-14260, 9.43), (-14230, 8.56), (-14200, 7.77), (-14170, 6.87),
              (-14140, 6.01), (-14110, 5.07), (-14080, 4.38)),
    # The box's roof shows from s -17120 to -17030, climbing at the same 2.9 percent 4.9 m over the rail's line.
    "leg": ((-17400, -1.1), (-17200, -1.1), (-17120, -0.65), (-17090, 0.04), (-17060, 0.91), (-17030, 1.74), (-17000, 2.60), (-16970, 3.44),
            (-16940, 4.31), (-16910, 5.24), (-16880, 6.12), (-16820, 7.95), (-16700, 11.49), (-16670, 12.42), (-16640, 13.5), (-16610, 14.42),
            (-16580, 15.33), (-16550, 16.2), (-16520, 17.1), (-16490, 17.65), (-16430, 18.47), (-16400, 18.84), (-16370, 18.91),
            (-16340, 18.85), (-16310, 18.8), (-16280, 18.59), (-16220, 18.2)),
}
EASE = {"red": (-14268.0, -14148.0), "other": (-14110.0, -14010.0), "leg": (-17400.0, -17200.0)}  # back onto the old profile here


def at_sfo(name: str, s: np.ndarray, u: np.ndarray) -> np.ndarray:
    """The rail heights u at the player's arclengths s, with the measured ones round SFO ("red", "other" or "leg").
    While RAISED is False only the southbound track ("other") has its own heights there."""
    s = np.asarray(s, float)
    if not RAISED and name != "other":
        return np.asarray(u, float)
    rows = json.loads(OUT.read_text())[name] if RAISED else json.loads(LOW.read_text())["sfo_low"]
    at, height = np.array(rows).T
    return np.where((s >= at[0]) & (s <= at[-1]), np.interp(s, at, height), u)


def track(name: str, column: int, a: float, b: float) -> tuple[np.ndarray, ...]:
    """Arclength (rising), east and north, left normals and the old height of a centerline from a to b."""
    p = np.array(json.loads((SF / name).read_text())["points"], float)
    p = p[(p[:, column] >= a) & (p[:, column] <= b)]
    p = p[np.argsort(p[:, column])]
    t = np.gradient(p[:, 1:3], axis=0)
    t /= np.hypot(*t.T)[:, None]
    return p[:, column], p[:, 1:3], np.column_stack([-t[:, 1], t[:, 0]]), p[:, 3]


def readings(tiles: list, xy: np.ndarray, left: np.ndarray, guide: np.ndarray) -> np.ndarray:
    """The deck's height at each point from the surface across the track, NaN where nothing near the guide was seen."""
    from open_air_freeway import sample  # noqa: PLC0415
    seen = np.array([sample(tiles, xy + d * left)[0] for d in (-1.2, -0.6, 0.0, 0.6, 1.2)])
    seen = np.vstack([seen, seen - TRAIN_UP])
    seen[np.abs(seen - guide) > NEAR_M] = np.nan
    return np.nanmedian(seen, axis=0)


def fit(s: np.ndarray, seen: np.ndarray, guide: np.ndarray, tie: np.ndarray) -> np.ndarray:
    """A smooth curve through what was seen, through the tie's heights where it has any, and the guide elsewhere."""
    known = np.where(np.isfinite(tie), tie, np.where(np.isfinite(seen), seen, guide))
    even = np.arange(s[0], s[-1] + 0.01, 2.0)
    return np.interp(s, even, steady(np.interp(even, s, known)))


def eased(s: np.ndarray, new: np.ndarray, old: np.ndarray, ease: tuple[float, float], towards_end: bool) -> np.ndarray:
    k = np.clip((s - ease[0]) / (ease[1] - ease[0]), 0, 1)
    k = k * k * (3 - 2 * k)
    return old * k + new * (1 - k) if towards_end else new * k + old * (1 - k)


def profiles() -> dict[str, dict]:
    import open_air_data as oa  # noqa: PLC0415
    from open_air_plan import Tile  # noqa: PLC0415
    tiles = [Tile(p) for st in ("red_south", "red_millbrae") for p in sorted(oa.stretch_dir(oa.STRETCHES[st]).glob("lidar_s*.npz"))
             if float(p.stem.split("_s")[1]) < -13000]
    leg_file = json.loads((SF / "centerline_red_millbrae.json").read_text())["continues"]
    fold, shared = leg_file["fold_s"], leg_file["shared_from_s"]
    out: dict[str, dict] = {}
    for name, file, column, a, b in (("red", "centerline_red.json", 0, -15648.0, -14000.0), ("other", "centerline_red_other.json", 4, -15648.0, -14000.0),
                                     ("leg", "centerline_red_millbrae.json", 0, -17500.0, fold)):
        s, xy, left, old = track(file, column, a, b)
        at, height = np.array(GUIDE[name], float).T
        guide = np.interp(s, at, height)
        seen = readings(tiles, xy, left, guide)
        tie = np.full(len(s), np.nan)
        if name != "red":
            ours, rail = out["red"]["s"], out["red"]["rail"]
            on_ours = s > shared - JUNCTION_M if name == "leg" else s < -15045.0 + JUNCTION_M
            tie[on_ours] = np.interp(2 * fold - s[on_ours] if name == "leg" else s[on_ours], ours, rail)
        new = fit(s, seen, guide, tie)
        if name != "red":  # on our deck it is our rail to the millimetre
            past = np.maximum(shared - JUNCTION_M - s, 0) if name == "leg" else np.maximum(s + 15045.0 - JUNCTION_M, 0)
            edge = float((new - np.where(on_ours, tie, new))[on_ours][0 if name == "leg" else -1])  # the fit's miss at the join, a few mm
            new = np.where(on_ours, tie, new - edge * np.clip(1 - past / JOIN_M, 0, 1) ** 2)
            seen[on_ours] = np.nan  # there it sees the platform's roof
        a, b = EASE[name]
        seen[(s > a) & (s < b)] = np.nan  # the old profile's, and a tunnel's roof beyond it
        seen[s <= a if name == "leg" else s >= b] = np.nan
        out[name] = {"s": s, "rail": eased(s, new, old, EASE[name], name != "leg"), "old": old, "seen": seen}
    return out


def check(name: str, p: dict) -> None:
    s, rail, seen = p["s"], p["rail"], p["seen"]
    even = np.arange(s[0], s[-1], 10.0)
    u = np.interp(even, s, rail)
    grade = np.diff(u) / 10.0
    radius = 10.0 / np.maximum(np.abs(np.diff(grade)), 1e-9)
    off = (rail - seen)[np.isfinite(seen)]
    print(f"{name}: raised by {(rail - p['old']).min():.1f} to {(rail - p['old']).max():.1f} m, highest {rail.max():.2f} at s {s[rail.argmax()]:.0f}; "
          f"steepest {100 * np.abs(grade).max():.2f} percent at s {even[np.abs(grade).argmax()]:.0f}; tightest vertical curve {radius.min():.0f} m at s "
          f"{even[1 + radius.argmin()]:.0f}; {len(off)} of {len(s)} points seen, off them by {np.median(np.abs(off)):.2f} m, 95 percent within {np.percentile(np.abs(off), 95):.2f}")
    assert np.abs(grade).max() <= MAX_GRADE, "steeper than BART builds"
    assert radius.min() >= MIN_VERTICAL_RADIUS_M, "a vertical curve too tight"


def main() -> None:
    made = profiles()
    for name, p in made.items():
        check(name, p)
    ours, over = made["red"], made["other"]
    s = np.arange(-15000.0, -14300.0, 10.0)
    print("southbound over ours: " + ", ".join(f"{x:.0f} {d:+.1f}" for x, d in zip(s[::5], (np.interp(s, over["s"], over["rail"]) - np.interp(s, ours["s"], ours["rail"]))[::5])))
    OUT.write_text(json.dumps({"source": "USGS 3DEP lidar surface over the tracks, pipeline/red_line_sfo.py",
                               **{n: np.round(np.column_stack([p["s"], p["rail"]]), 3).tolist() for n, p in made.items()}}) + "\n")
    print("wrote", OUT.relative_to(ROOT))


if __name__ == "__main__":
    sys.exit(main())
