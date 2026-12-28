"""Compare a sim run's speed with the filmed train's, along the San Francisco line.

Reads the speed log that sim/scripts/drive-auto.mjs writes from a run under automatic train
operation (data/sim_screens/driving/auto_run.csv) and the film's speed at every frame
(assets/sf/film_alignment.json, frames 26716 to 46662: Balboa Park to Embarcadero). Prints:

  - what the film says about BART's driving, the figures config.js fits to: time from a
    standstill to 25 mph after each departure, and the braking rate over the last 100 m of each stop
  - each leg's running time, film against sim, and the BART timetable
  - how far apart the two speeds are, by arclength

and draws both speed profiles and their difference to data/sim_screens/driving/speed_vs_film.png.

The sim's 8-car train stops centred on the platform, about 21 m short of where the film's
full-length train stops (config.js STOP), so speeds are also compared with each leg of the sim
run stretched to the film's stop and start points ("aligned at the stops").

    uv run --with numpy --with matplotlib sim/scripts/compare-speeds.py [auto_run.csv]
    ... compare-speeds.py --check       the self-check only

The run must call at every station from Balboa Park to Embarcadero, northbound; it may be longer.
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
LOG = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "data/sim_screens/driving/auto_run.csv"
PLOT = REPO / "data/sim_screens/driving/speed_vs_film.png"
FIRST, LAST = 26716, 46662   # Balboa Park platform entry to Embarcadero stop (pipeline/align_film.py)
FPS = 24
MPH = 0.44704
SMOOTH_FRAMES = 12           # the film's per-frame speed is noisy; average over half a second
GRID_M = 2.0
SAME_STOP_M = 60             # the two trains stop this close together at one station, and stations are 1 km apart
FILM_BLUE, SIM_ORANGE, INK, MUTED = "#257de0", "#f47230", "#222222", "#8a8a8a"


def film():
    doc = json.loads((REPO / "assets/sf/film_alignment.json").read_text())
    n = LAST - FIRST + 1
    s = np.array(doc["arclength_m"][:n])
    v = np.convolve(np.array(doc["speed_m_s"][:n]), np.ones(SMOOTH_FRAMES) / SMOOTH_FRAMES, mode="same")
    pins = [p for p in doc["pins"] if p["stop"] <= LAST]
    return s, v, pins


def sim_log():
    with LOG.open() as f:
        rows = list(csv.DictReader(f))
    s = np.array([float(r["s_m"]) for r in rows])
    v = np.array([float(r["v_m_s"]) for r in rows])
    t = np.array([float(r["clock_s"]) for r in rows])
    return t, s, v


def profile(s, v, grid):
    """Speed on an arclength grid, from samples taken while moving forward."""
    moving = np.r_[True, np.diff(s) > 1e-3]
    return np.interp(grid, s[moving], v[moving])


def film_habits(s, v, pins):
    print("The film's driving (figures config.js fits to):")
    for p in pins:
        i, d = p["stop"] - FIRST, p["depart"] - FIRST
        to25 = (np.argmax(v[d:] > 25 * MPH)) / FPS if d < len(v) - 1 else float("nan")
        before = s[:i + 1]
        moving = np.r_[True, np.diff(before) > 1e-3]
        v100 = np.interp(before[-1] - 100, before[moving], v[:i + 1][moving])
        print(f"  {p['name']:26s} 0-25 mph in {to25:4.1f} s;  last 100 m braking {v100 ** 2 / 200 / MPH:4.2f} mph/s")


def leg_between(sim_legs, a, b):
    """The sim's leg (seconds, from s, to s) between two of the film's stops, wherever the run began."""
    for leg in sim_legs:
        if abs(leg[1] - a["s_stop"]) < SAME_STOP_M and abs(leg[2] - b["s_stop"]) < SAME_STOP_M:
            return leg
    sys.exit(f"the run in {LOG} has no leg from {a['name']} to {b['name']}: drive one from Balboa Park to Embarcadero")


def check():
    sim_legs = [(140.0, 2340.0, 5010.0), (91.0, 5010.0, 6430.0)]  # a run that began at the second stop
    stops = [{"name": n, "s_stop": s} for n, s in (("one", 513.0), ("two", 2363.0), ("three", 5035.0))]
    assert leg_between(sim_legs, stops[1], stops[2])[0] == 140.0
    try:
        leg_between(sim_legs, stops[0], stops[1])
    except SystemExit as stop:
        assert "no leg from one to two" in str(stop)
    else:
        raise AssertionError("a leg the run did not drive was compared with another one")
    print("self-check passed")


def legs(pins, t, s, v, centerline):
    """Running time of each leg (doors closed to stop) in the film and the sim."""
    schedule = {(r["from"], r["to"]): r["seconds"] for r in centerline["scheduled_run_times_s"]}
    stopped = v < 0.01
    starts = np.flatnonzero(stopped[:-1] & ~stopped[1:])  # last standing sample before each departure
    ends = np.flatnonzero(~stopped[:-1] & stopped[1:]) + 1
    sim_legs = [(t[b] - t[a], s[a], s[b]) for a, b in zip(starts, ends[ends > starts[0]])]
    print("\nLeg running times, departure to stop (s):")
    print(f"  {'leg':48s} {'film':>6s} {'sim':>6s} {'timetable':>9s}")
    rows = []
    for a, b in zip(pins, pins[1:]):
        secs, s0, s1 = leg_between(sim_legs, a, b)
        film_s = (b["stop"] - a["depart"]) / FPS
        print(f"  {a['name'] + ' -> ' + b['name']:48s} {film_s:6.1f} {secs:6.1f} {schedule.get((a['name'], b['name']), float('nan')):9.0f}")
        rows.append((a, b, s0, s1, film_s, secs))
    film_total, sim_total = sum(r[4] for r in rows), sum(r[5] for r in rows)
    print(f"  {'total':48s} {film_total:6.1f} {sim_total:6.1f}  (sim {100 * (sim_total / film_total - 1):+.1f}%)")
    return rows


def aligned(rows, s, v, grid):
    """The sim's speed with each leg stretched so its start and stop land on the film's."""
    out = np.full_like(grid, np.nan)
    for a, b, s0, s1, _, _ in rows:
        f0, f1 = a["s_stop"], b["s_stop"]
        inside = (grid >= f0) & (grid <= f1)
        leg = (s >= s0) & (s <= s1)
        mapped = f0 + (s[leg] - s0) * (f1 - f0) / (s1 - s0)
        out[inside] = profile(mapped, v[leg], grid[inside])
    return out


def report(name, diff):
    ok = ~np.isnan(diff)
    d = diff[ok] / MPH
    print(f"  {name:22s} mean {d.mean():+5.2f} mph, RMS {np.sqrt((d ** 2).mean()):4.2f} mph, "
          f"within 3 mph {100 * (np.abs(d) <= 3).mean():4.1f}% of the line, within 5 mph {100 * (np.abs(d) <= 5).mean():4.1f}%")


def plot(grid, film_v, sim_v, sim_aligned, centerline):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(15, 7.5), sharex=True, height_ratios=[3, 1.3])
    km = grid / 1000
    top.plot(km, film_v / MPH, color=FILM_BLUE, lw=2, label="Film (Tunnel Vision)")
    top.plot(km, sim_v / MPH, color=SIM_ORANGE, lw=2, label="Sim, automatic train operation")
    for i, st in enumerate(centerline["stations"]):
        for ax in (top, bottom):
            ax.axvspan(st["s_platform_start"] / 1000, st["s_platform_end"] / 1000, color="#eeeeee", lw=0, zorder=0)
        top.text(st["s_center"] / 1000, 74 - 4 * (i % 2), st["name"].split(" / ")[0], ha="center", fontsize=8.5, color=INK)
    # The film skips ahead at frame 38152, just after 16th St (pipeline/align_film.py, hidden cuts);
    # its speed is a straight line across the gap.
    top.annotate("gap in the film", xy=(6.55, 27), xytext=(6.75, 14), fontsize=8, color=MUTED, arrowprops={"arrowstyle": "-", "color": MUTED})
    top.set_ylabel("Speed (mph)", color=INK)
    top.set_ylim(0, 78)
    top.legend(loc="lower left", frameon=False, fontsize=9)
    top.set_title("Speed along Balboa Park to Embarcadero: the filmed train and the sim under ATO", loc="left", fontsize=11, color=INK)
    bottom.axhline(0, color=MUTED, lw=1)
    bottom.plot(km, (sim_aligned - film_v) / MPH, color=SIM_ORANGE, lw=1.5)
    bottom.set_ylabel("Sim minus film\n(mph, aligned at stops)", color=INK, fontsize=9)
    bottom.set_ylim(-20, 20)
    bottom.set_xlabel("Arclength along the centerline (km); grey bands are platforms", color=INK)
    for ax in (top, bottom):
        ax.grid(axis="y", color="#e2e2e2", lw=0.8)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(colors=MUTED)
    fig.tight_layout()
    PLOT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(PLOT, dpi=130)
    print(f"\nplot {PLOT}")


def main():
    centerline = json.loads((REPO / "assets/sf/centerline.json").read_text())
    s_film, v_film, pins = film()
    t, s, v = sim_log()
    film_habits(s_film, v_film, pins)
    rows = legs(pins, t, s, v, centerline)
    grid = np.arange(pins[0]["s_stop"], pins[-1]["s_stop"], GRID_M)
    film_v, sim_v = profile(s_film, v_film, grid), profile(s, v, grid)
    sim_al = aligned(rows, s, v, grid)
    print("\nSim speed against the film's, every 2 m from the Balboa Park stop to the Embarcadero stop:")
    report("by arclength", sim_v - film_v)
    report("aligned at the stops", sim_al - film_v)
    plot(grid, film_v, sim_v, sim_al, centerline)


if __name__ == "__main__":
    check() if sys.argv[1:] == ["--check"] else main()
