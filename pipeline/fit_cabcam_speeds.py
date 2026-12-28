"""Speed codes for the Red Line where OpenStreetMap has no maxspeed, fitted to BART's 2025 Cab Cam.

The sim used to run those stretches on the 70 mph default, and its automatic run from MacArthur
to Richmond came out 25% faster than the timetable. The real trains hold well under
70 there. This script measures how fast, and prints spans snapped to BART's speed codes, ready
to paste into DERIVED_MPH in red_line_speeds.py. The sim never reads the videos.

Ride (watched and measured only, data/cabcam/video/, docs/cabcam.md): "Red Line from Millbrae to Richmond"
(yYVpPqd66FA), on centerline_red.json's forward s. The Richmond-bound codes also serve the line the
other way: build_reverse_lines.py gives the reverse line the forward track's limits beside it, as it
always has. The Richmond to Millbrae ride (75uZBphGvhE) was measured too, but the tracker does not
hold its trackbed: its shifts stay near zero at line speed (0.4 against 3 units a frame on the same
aerial), so its speeds are noise and it is not used. The cause was not found.

Method:
  1. Trackbed odometry with align_cabcam.py's measure and track_shifts (10 real s per video s).
  2. Stops are taken from the 2 fps frames (data/cabcam/red), listed in STILL below:
     the brightness detector splits some stops and misses dark ones.
  3. Each leg's shift is scaled so it covers the centerline distance between the two stop marks
     exactly (front 21.34 m short of the platform end, config.js STOP). So each leg's mean speed is
     exact, and the shape between stops is the odometry's.
  4. The speed is median filtered over HELD_SMOOTH_S real seconds. A plateau is a stretch of at
     least PLATEAU_MIN_M where it stays within HELD_TOL_MPH of the stretch's median.
  5. A plateau's code is the lowest BART code at or above its level less SNAP_UNDER_MPH (ATO holds
     a little under the code: the PL-2 performance level runs a 27 mph code at "quite close to
     25 mph", CPUC Resolution ST-180, 2015). Between plateaus, the higher of the two neighbours'
     codes, since ATO brakes to meet a lower code before it starts and accelerates where it ends.
     From a stop to the first plateau, or from the last plateau to a stop, that plateau's code.
     A leg with no plateau takes the code of its top speed.
  6. Spans are kept only inside FIT_SPANS, the stretches where the centerline's limit was the
     70 mph default before this fit; OSM's own limits stand everywhere else. In San Francisco the
     forward run uses the 2023 film's limits instead (sim/src/track.js withFilmLimits), so these
     spans there reach only the reverse line.

Noise: the tracker loses the trackbed in blur at speed and in dark bores, and fills those frames
from its neighbours (track_shifts' "weak" share, printed per leg). Single readings over 75 mph are
slips, which the median filter removes. Plateau levels are good to about 3 mph, span ends to about
50 m, and stops are read to 5 real s. A plateau shorter than PLATEAU_MIN_M is not trusted.

Stages:
  measure   decode the ride: about 6 min, 0.6 GB resident (run it niced)
  fit       print the DERIVED_MPH rows for "red", and a plot

    uv run --with numpy --with scipy --with matplotlib python3 pipeline/fit_cabcam_speeds.py fit
"""
import json
import sys

import numpy as np
from scipy.ndimage import median_filter

import align_cabcam as ac
import build_centerline as bc

ac.CACHE = bc.ROOT / "data" / "cabcam" / "align"
# The vanishing point fitted to the rails in these two videos' stopped frames (camera mounted the same way).
ac.RIDES["red_north"] = {"video": "yYVpPqd66FA", "window_s": (0.0, 454.0), "vanishing_point": (961, 455)}
SF = bc.ROOT / "assets" / "sf"
MPH = 0.44704
CODES = (6, 18, 27, 36, 50, 70)          # BART SCOA (Arup 2013) p. 23; 80 is not used in service
STOP_SHORT_M = 21.34                     # an 8-car train's front stops one car short of the platform end
HELD_SMOOTH_S = 12.0
HELD_TOL_MPH = 3.0
PLATEAU_MIN_M = 250.0
SNAP_UNDER_MPH = 3.0

# Still runs per stop in video seconds, (first still, last still), in the ride's station order,
# read from the 2 fps frames. The ride starts at Millbrae, which is on centerline_red_millbrae.json,
# so its first leg (fitted before) is left out.
STILL = {
    "red_north": [(28.0, 33.0), (53.5, 57.0), (75.0, 77.0), (93.5, 95.0), (113.5, 115.5), (134.5, 136.0),
                  (148.0, 149.5), (164.0, 165.5), (175.5, 177.5), (190.0, 191.5), (199.0, 202.0), (209.0, 212.0),
                  (218.0, 224.5), (262.0, 264.0), (296.0, 297.5), (304.5, 307.0), (332.0, 340.0), (362.0, 364.5),
                  (376.5, 378.5), (391.0, 392.5), (410.5, 413.0), (428.5, 431.0), (451.5, 453.0)],
}
LINES = {"red_north": "centerline_red.json"}
# Where OSM has no maxspeed, so the line ran on the 70 mph default (as of 2026-12-06), on forward s:
# San Francisco's subway, and 19th St to Richmond. The SFO wye and the Millbrae leg were
# fitted before (DERIVED_MPH's first rows); the 15 m default stub near Daly City is left alone.
FIT_SPANS = {"red_north": [(544.29, 10831.31), (23417.28, 42282.0)]}


def leg_speeds(name: str) -> list[dict]:
    """Per leg: s and speed (mph) at every video frame between the two stops."""
    d = np.load(ac.CACHE / f"{name}.npz")
    t0 = float(d["t0"])
    shift, weak = ac.track_shifts(d["profiles"], d["wgrid"])
    stops = [(int(round((a - t0) * ac.FPS)), int(round((b + 0.5 - t0) * ac.FPS))) for a, b in STILL[name]]
    for a, b in stops:
        shift[a:b] = 0.0
    cum = np.r_[0.0, np.cumsum(shift)]
    line = json.loads((SF / LINES[name]).read_text())
    marks = [st["s_platform_end"] - STOP_SHORT_M for st in line["stations"]]
    assert len(marks) == len(stops), f"{name}: {len(stops)} stops for {len(marks)} stations"
    legs = []
    for (_, b), (a2, _), s_a, s_b, st in zip(stops, stops[1:], marks, marks[1:], line["stations"][1:]):
        frac = (cum[b:a2] - cum[b]) / (cum[a2] - cum[b])
        v = (s_b - s_a) / (cum[a2] - cum[b]) * shift[b:a2] * ac.FPS / ac.TIMELAPSE / MPH
        smooth = int(HELD_SMOOTH_S / ac.TIMELAPSE * ac.FPS) | 1
        legs.append({"to": st["name"], "s": s_a + (s_b - s_a) * frac, "mph": median_filter(v, smooth, mode="nearest"),
                     "weak": float(weak[b:a2].mean()), "run_s": (a2 - b) / ac.FPS * ac.TIMELAPSE})
    return legs


def snap(mph: float) -> int:
    return next((c for c in CODES if c >= mph - SNAP_UNDER_MPH), CODES[-1])


def plateaus(s: np.ndarray, v: np.ndarray) -> list[tuple[float, float, int]]:
    """Held stretches (s0, s1, code), greedy from the start of the leg."""
    out, i = [], 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and abs(v[j + 1] - np.median(v[i : j + 2])) <= HELD_TOL_MPH:
            j += 1
        level = float(np.median(v[i : j + 1]))
        if s[j] - s[i] >= PLATEAU_MIN_M and level > 10:
            out.append((float(s[i]), float(s[j]), snap(level)))
        i = j + 1
    return out


def leg_codes(leg: dict) -> list[tuple[float, float, int]]:
    """Codes over a whole leg, stop to stop (step 5 of the method)."""
    s, v = leg["s"], leg["mph"]
    held = plateaus(s, v)
    if not held:
        return [(float(s[0]), float(s[-1]), snap(float(v.max())))]
    out = [(float(s[0]), held[0][0], held[0][2])]
    for (a0, a1, ca), (b0, _, cb) in zip(held, held[1:]):
        out += [(a0, a1, ca), (a1, b0, max(ca, cb))]
    out += [held[-1], (held[-1][1], float(s[-1]), held[-1][2])]
    return merged([r for r in out if r[1] > r[0]])


def merged(rows: list[tuple[float, float, int]]) -> list[tuple[float, float, int]]:
    out = []
    for a, b, c in rows:
        if out and abs(out[-1][1] - a) < 1.0:
            a = out[-1][1]  # legs meet at a stop mark; close the few centimetres between them
            if out[-1][2] == c:
                out[-1] = (out[-1][0], b, c)
                continue
        out.append((a, b, c))
    return out


def clip(rows: list[tuple[float, float, int]], keep: list[tuple[float, float]]) -> list[tuple[float, float, int]]:
    out = [(max(a, k0), min(b, k1), c) for a, b, c in rows for k0, k1 in keep if min(b, k1) - max(a, k0) > 1.0]
    return merged(sorted(out))


def check() -> None:
    """The fitting rules on a made-up leg: 0 to 50 mph, held at 50, down to 36, held, then a stop."""
    s = np.arange(0.0, 3000.0, 5.0)
    v = np.interp(s, [0, 300, 1200, 1400, 2600, 3000], [0, 49, 49, 35, 35, 0])
    rows = leg_codes({"s": s, "mph": v})
    assert [c for *_, c in rows] == [50, 36], rows
    assert 1150 < rows[0][1] < 1450, rows  # the step down falls where the braking to 36 ends
    assert snap(25) == 27 and snap(34) == 36 and snap(68) == 70 and snap(40) == 50
    assert clip([(0, 100, 50), (100, 300, 36)], [(50, 200)]) == [(50, 100, 50), (100, 200, 36)]


def fit() -> None:
    check()
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(18, 4.5))
    for name, key in (("red_north", "red"),):
        keep = FIT_SPANS[name]
        rows = []
        for leg in leg_speeds(name):
            codes = leg_codes(leg)
            rows += codes
            ax.plot(leg["s"], leg["mph"], color="#257de0", lw=1)
            print(f"  {name} to {leg['to']:34s} run {leg['run_s']:4.0f} s  weak {leg['weak']:.2f}  codes {[c for *_, c in codes]}")
        rows = clip(merged(rows), keep)
        for a, b, c in rows:
            ax.plot([a, b], [c, c], color="#f47230", lw=2)
        for a, b in keep:
            ax.axvspan(a, b, color="#eee", zorder=0)
        ax.set_ylim(0, 80)
        ax.set_title(f"{name}: Cab Cam speed (blue) and fitted codes (orange) where the limit was the 70 mph default (grey)")
        print(f'    "{key}": [' + ", ".join(f"({a:.2f}, {b:.2f}, {c})" for a, b, c in rows) + "],")
    out = bc.ROOT / "data" / "sim_screens" / "audit" / "ato" / "cabcam_codes.png"
    fig.tight_layout()
    fig.savefig(out, dpi=100)
    print(f"plot: {out}")


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "fit"
    if stage not in ("measure", "fit", "check"):
        sys.exit(__doc__)
    if stage == "measure":
        ac.measure("red_north")
    elif stage == "check":
        check()
        print("check passed")
    else:
        fit()
