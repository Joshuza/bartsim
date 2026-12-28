"""The Red Line's rail height where the track's model ran far off the real deck, read from the USGS 3DEP
lidar's surface model. build_red_line.py knows no deck heights and ASSUMES aerial track 6.7 m over
the ground. From Daly City Yard to Balboa Park the guideway runs along a hillside, and that put it up to 7 m
too low: in the cab the hill and the freeway ramp on it stood over the train where the Cab Cam looks across.
South of Daly City the real line climbs at an even 3 percent; the guess ran 3.4 m over it and then came into
the station up to 4.5 m under the real platforms.

How: every point of the track takes the surface height over our track and over the other one, the lower of the
two (the lidar caught trains, 3.2 m tall, on one and then the other), or the higher where they lie further
apart than a train is tall on a bridge, as one then missed its deck. Tunnel roofs and platform canopies are left out
(HIDDEN). What trains are left are shorter than the curve bends, and a curve fitted by least absolute error
passes under them.

Run with the lidar environment:  tools/lidar/.venv/bin/python pipeline/red_line_decks.py [--write]
Reads  data/open_air/red_south and red_north lidar_s*.npz and assets/sf/centerline_red.json.
Writes data/red_line/deck_heights.json (red_line_finish.py lays the rail on it), and with --write puts the same
       heights into centerline_red.json. Then run red_line_open.py, build_reverse_lines.py and every model of
       the stretch.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
HEIGHTS = ROOT / "data" / "red_line" / "deck_heights.json"
RED = ROOT / "assets" / "sf" / "centerline_red.json"
# Where the old profile is back on the lidar, or on a platform or in a tunnel, at both ends. The last four are the
# stretches north of Oakland where the guess ran 1 to 2.8 m off: by Ashby's portal, by North Berkeley's,
# round El Cerrito Plaza, and up to Richmond, where the rail stood 2.8 m over the Union Pacific track beside it.
SPANS = ((-3950.0, -2250.0), (-1980.0, -180.0), (26840.0, 27560.0), (32340.0, 33400.0), (34350.0, 36200.0), (40700.0, 41790.0))
NORTH_S = 21000.0  # from here the lidar lies in the red_north folder, and tunnels and platforms keep the old height
PLATFORM_PAST_M = 20.0  # as alignment.py holds them
# The box under the freeway ramps, and Daly City's canopy.
HIDDEN = ((-3845.0, -3625.0), (-2600.0, -2395.0))
TRAIN_M = 5.0  # over the height of a train with its air conditioners, 3.2 m, and the lidar's scatter
EASE_M = 60.0
MAX_GRADE = 0.04  # build_red_line.MAX_GRADE
STIFF, CLOSE_M = 1e6, 0.05  # the curve's stiffness (at 2 m a point), and the error under which a point counts in full


def steady(z: np.ndarray) -> np.ndarray:
    """A smooth curve through z that lets short humps stand out of it, and bridges the gaps (NaN)."""
    from scipy.sparse import diags  # noqa: PLC0415  (red_line_finish.py only needs on_decks)
    from scipy.sparse.linalg import spsolve  # noqa: PLC0415
    n, known = len(z), np.isfinite(z)
    bend = diags([1.0, -2.0, 1.0], [0, 1, 2], shape=(n - 2, n))
    w, y = known.astype(float), np.where(known, z, 0.0)
    for _ in range(60):
        curve = spsolve((diags(w) + STIFF * CLOSE_M * bend.T @ bend).tocsc(), w * y)
        w = known * CLOSE_M / np.maximum(np.abs(y - curve), CLOSE_M)
    return curve


def on_decks(s: np.ndarray, u: np.ndarray) -> np.ndarray:
    """The rail heights u at s, with the measured decks' where there are any."""
    if not HEIGHTS.exists():  # the guessed heights are up to 7 m off, so never go on without them
        raise SystemExit(f"{HEIGHTS} is missing: run pipeline/red_line_decks.py first")
    out = np.array(u, float)
    for span in json.loads(HEIGHTS.read_text())["spans"]:
        at, height = np.array(span).T
        inside = (s >= at[0]) & (s <= at[-1])
        ease = np.clip(np.minimum(s - at[0], at[-1] - s) / EASE_M, 0, 1)
        ease = ease * ease * (3 - 2 * ease)
        out = np.where(inside, out + ease * (np.interp(s, at, height) - out), out)
    return out


def one_deck(ours: np.ndarray, other: np.ndarray, bridge: np.ndarray) -> np.ndarray:
    """The deck's height out of the surface over the two tracks; bridge: where the street can show beside it."""
    return np.where(bridge & (np.abs(ours - other) > TRAIN_M), np.fmax(ours, other), np.fmin(ours, other))


def measure(span: tuple[float, float]) -> np.ndarray:
    import open_air_data as oa  # noqa: PLC0415
    import red_line_ground as rg  # noqa: PLC0415
    from open_air_freeway import sample  # noqa: PLC0415
    from open_air_plan import Tile  # noqa: PLC0415
    line = rg.Line()
    north = span[0] > NORTH_S
    folder = oa.stretch_dir(oa.STRETCHES["red_north" if north else "red_south"])
    tiles = [Tile(p) for p in sorted(folder.glob("lidar_s*.npz")) if span[0] - 600 < float(p.stem.split("_s")[1]) < span[1] + 100]
    i = np.flatnonzero((line.s >= span[0]) & (line.s <= span[1]))
    left = np.column_stack([-line.t[i, 1], line.t[i, 0]])
    over = [np.nanmedian([sample(tiles, line.xy[i] + (o + d)[:, None] * left)[0] for d in (-1.0, -0.5, 0.0, 0.5, 1.0)], axis=0)
            for o in (np.zeros(len(i)), line.off[i])]
    s, deck = line.s[i], one_deck(*over, np.array(line.measure(line.xy[i])[3]) == "bridge")
    for a, b in HIDDEN:
        deck[(s > a) & (s < b)] = np.nan
    if north:  # the lidar sees a tunnel's roof and a station's canopy, and the station models stand on the old rail
        held = np.isin(line.measure(line.xy[i])[3], ["tunnel"])
        for st in line.data["stations"]:
            held |= (s > st["s_platform_start"] - PLATFORM_PAST_M) & (s < st["s_platform_end"] + PLATFORM_PAST_M)
        deck = np.where(held, line.u[i], deck)
    return np.column_stack([s, steady(deck)])


def check() -> None:
    x = np.arange(0, 1000, 2.0)
    deck = 90 - 0.02 * x
    seen = deck + np.where((x > 300) & (x < 360), 3.2, 0.0)
    assert np.abs(steady(seen) - deck)[10:-10].max() < 0.35, "60 m of two trains side by side do not lift the deck"
    given = one_deck(np.array([90.0, 93.2, np.nan, 90.0]), np.array([93.2, 90.0, 90.0, 78.0]), np.ones(4, bool))
    assert (given == 90).all(), "a train on one track, no reading, and a reading of the street under the deck"


def main() -> None:
    ap = argparse.ArgumentParser(description="Reads the rail heights from the lidar and writes data/red_line/deck_heights.json.")
    ap.add_argument("--write", action="store_true", help="also put them into centerline_red.json")
    ap.add_argument("--check", action="store_true", help="only check this script on made-up heights, and write nothing")
    args = ap.parse_args()
    check()
    if args.check:
        return
    red = json.loads(RED.read_text())
    s, old = np.array(red["points"])[:, [0, 3]].T
    spans = [measure(sp) for sp in SPANS]
    HEIGHTS.write_text(json.dumps({"source": "USGS 3DEP lidar surface over the track, pipeline/red_line_decks.py",
                                   "spans": [np.round(p, 3).tolist() for p in spans]}) + "\n")
    new = on_decks(s, old)
    moved = np.abs(new - old) > 0.005
    grade = np.abs(np.diff(new) / np.diff(s))
    print(f"moved {moved.sum()} points, s {s[moved].min():.0f} to {s[moved].max():.0f}, by {(new - old).min():.1f} to {(new - old).max():.1f} m; "
          f"steepest grade there {100 * grade[moved[1:]].max():.2f} percent")
    for a in range(int(SPANS[0][0]), int(SPANS[-1][1]), 100):
        k = int(np.abs(s - a).argmin())
        print(f"  s {a}: {old[k]:.1f} to {new[k]:.1f}")
    assert grade[moved[1:]].max() <= MAX_GRADE, "steeper than BART builds"
    if args.write:
        points = [[*p[:3], round(float(u), 3)] if m else p for p, u, m in zip(red["points"], new, moved)]
        RED.write_text(json.dumps({**red, "points": points}, separators=(",", ":"), ensure_ascii=False))
        print("wrote", RED)


if __name__ == "__main__":
    main()
