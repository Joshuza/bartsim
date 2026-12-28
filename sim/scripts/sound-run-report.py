#!/usr/bin/env python3
"""Check a recorded run's sound by measurement: order of events, levels, repetition.

    python3 scripts/sound-run-report.py       after scripts/sound-run-check.mjs

Reads ../data/sim_screens/audio_run/run_NN.wav (the mix), run_NN.train/.cab/.platform.wav and
run_NN.json (cue events and the speed log), and events.json (every event, this train's and the
other track's, over the whole run).
Writes ../data/sim_screens/audio_run/report.json and run_overview.png (the mix's spectrogram
over the whole stretch, each group's level, the events and the speed), and prints:
  - the events at each stop, checked against BART's order, and each other-track train's;
  - each group's level: its loudest and quietest second while it sounds, and peaks near
    full scale;
  - repetition: for the train's sound at steady speed, how alike its spectrum is to itself
    3 to 15 s later. A loop repeating audibly shows as a strong match at one fixed lag.
"""
import json
import os
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from scipy.signal import stft  # noqa: E402

RUN_DIR = Path(__file__).resolve().parents[2] / ("data/sim_screens/audio_run" + (f"_{TRAIN}" if (TRAIN := os.environ.get("TRAIN", "fotf")) != "fotf" else ""))  # TRAIN=legacy
RATE = 16000
LEVEL_S = 1.0
BART_ORDER = ["train_arriving", "doors_open", "train_now_boarding", "train_doors_closing", "door_chime", "doors_close", "train_next_station"]
REPEAT_LAGS_S = (3, 15)


def decode(path: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32)


def levels_db(x: np.ndarray) -> np.ndarray:
    n = int(LEVEL_S * RATE)
    return np.array([10 * np.log10(np.mean(x[i:i + n] ** 2) + 1e-12) for i in range(0, len(x) - n + 1, n)])


def repetition(x: np.ndarray, steady: np.ndarray) -> dict:
    """Best match of the spectral envelope with itself at a lag of 3 to 15 s, over steady stretches."""
    f, t, z = stft(x, RATE, nperseg=2048, noverlap=2048 - RATE // 10)
    env = 10 * np.log10(np.abs(z[(f > 100) & (f < 6000)]) ** 2 + 1e-12)
    env = env - env.mean(1, keepdims=True)
    hop = 0.1
    ok = steady[np.minimum((t / LEVEL_S).astype(int), len(steady) - 1)]
    best = (0.0, 0.0)
    for lag_s in np.arange(*REPEAT_LAGS_S, 0.1):
        k = int(round(lag_s / hop))
        both = ok[:-k] & ok[k:]
        if both.sum() < 50:
            continue
        a, b = env[:, :-k][:, both], env[:, k:][:, both]
        a = a - a.mean(0)
        b = b - b.mean(0)
        r = float(np.mean(np.sum(a * b, 0) / (np.linalg.norm(a, axis=0) * np.linalg.norm(b, axis=0) + 1e-9)))
        best = max(best, (r, lag_s))
    return {"best_match": round(best[0], 3), "at_lag_s": round(best[1], 1)}


def main() -> None:
    pieces = sorted(p for p in RUN_DIR.glob("run_[0-9][0-9].wav"))
    offset, events, log, audio = 0.0, [], [], {k: [] for k in ("mix", "train", "cab", "platform")}
    for p in pieces:
        meta = json.loads(p.with_suffix(".json").read_text())
        events += [{**e, "t": round(e["t"] + offset, 2)} for e in meta["events"]]
        log += [{**e, "t": round(e["t"] + offset, 2)} for e in meta["log"]]
        for key in audio:
            audio[key].append(decode(p if key == "mix" else p.with_name(f"{p.stem}.{key}.wav")))
        offset += len(audio["mix"][-1]) / RATE
    audio = {k: np.concatenate(v) for k, v in audio.items()}
    # The page-wide event log, when there is one, has the events that fell between two pieces.
    if (RUN_DIR / "events.json").exists():
        events = json.loads((RUN_DIR / "events.json").read_text())

    # Order at each stop: the events between one departure's "next station" and the next.
    stops, current = [], []
    for e in events:
        current.append(e["type"])
        if e["type"] == "train_next_station":
            stops.append(current)
            current = []
    stops.append(current)
    order = []
    for k, seen in enumerate(stops):
        wanted = [t for t in BART_ORDER if t in seen]
        positions = [seen.index(t) for t in wanted]
        order.append({"stop": k, "events": seen, "in_order": positions == sorted(positions)})

    # The other track's trains: each one's station events, in the order opposite.js plays them.
    opposite_order = ["opposite_approaching", "opposite_arrival", "opposite_doors_open", "opposite_now_boarding",
                      "opposite_door_chime", "opposite_departure"]
    others = {}
    for e in events:
        if e["type"].startswith("opposite_"):
            others.setdefault(e["train"], []).append(e["type"])
    opposite = [{"train": k, "events": v, "in_order": [opposite_order.index(x) for x in v] == sorted(opposite_order.index(x) for x in v)}
                for k, v in others.items()]

    # Levels: each group's loudest and quietest second while it is sounding, and peaks.
    level = {k: levels_db(x) for k, x in audio.items()}
    loudness = {}
    for k, l in level.items():
        sounding = l[l > -60]
        loudness[k] = {"loudest_s_db": round(float(sounding.max()), 1) if len(sounding) else None,
                       "quietest_sounding_s_db": round(float(sounding.min()), 1) if len(sounding) else None,
                       "peak_dbfs": round(float(20 * np.log10(np.abs(audio[k]).max() + 1e-9)), 1),
                       "seconds_sounding": int(len(sounding))}

    # Repetition of the train's sound where the speed holds steady (within 1 mph over 3 s).
    t_log = np.array([e["t"] for e in log])
    mph = np.array([e["mph"] for e in log])
    seconds = np.arange(len(level["train"])) * LEVEL_S
    speed = np.interp(seconds, t_log, mph)
    steady = np.array([abs(speed[max(i - 1, 0)] - speed[min(i + 1, len(speed) - 1)]) < 1 and speed[i] > 5 for i in range(len(speed))])
    repeat = repetition(audio["train"], steady)

    report = {"seconds": round(offset, 1), "stops": order, "other_trains": opposite, "levels": loudness, "train_repetition": repeat,
              "events": events}
    (RUN_DIR / "report.json").write_text(json.dumps(report, indent=1) + "\n")

    fig, (top, mid) = plt.subplots(2, 1, figsize=(22, 9), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    f, t, z = stft(audio["mix"], RATE, nperseg=2048, noverlap=2048 - 800)
    db = 10 * np.log10(np.abs(z) ** 2 + 1e-12)
    top.pcolormesh(t, f, db, shading="auto", cmap="magma", vmin=np.percentile(db, 40), vmax=np.percentile(db, 99.8))
    top.set_ylim(0, 4000)
    top.set_ylabel("Hz")
    for k, l in level.items():
        mid.plot(np.arange(len(l)) * LEVEL_S, l, label=k, lw=1)
    mid.set_ylim(-70, 0)
    mid.set_ylabel("dBFS, 1 s")
    sp = mid.twinx()
    sp.plot(t_log, mph, "k:", lw=1)
    sp.set_ylabel("mph")
    for e in events:
        for ax in (top, mid):
            ax.axvline(e["t"], color="c", alpha=0.4, lw=0.8)
        top.text(e["t"], 3900, e["type"], rotation=90, va="top", fontsize=6, color="c")
    mid.legend(loc="lower left", fontsize=7)
    mid.set_xlabel("seconds")
    fig.tight_layout()
    fig.savefig(RUN_DIR / "run_overview.png", dpi=55)
    plt.close(fig)

    print(f"{offset:.0f} s recorded, {len(events)} events")
    for o in order:
        print(f"  stop {o['stop']}: {'in order' if o['in_order'] else 'OUT OF ORDER'}: {', '.join(o['events'])}")
    for o in opposite:
        print(f"  other-track train {o['train']}: {'in order' if o['in_order'] else 'OUT OF ORDER'}: {', '.join(o['events'])}")
    for k, v in loudness.items():
        print(f"  {k:9} {v}")
    print(f"  train sound against itself 3 to 15 s later at steady speed: {repeat}")


if __name__ == "__main__":
    main()
