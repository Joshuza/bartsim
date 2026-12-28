#!/usr/bin/env python3
"""Spectrograms of the sound recordings made by scripts/audio-capture.mjs.

    python3 scripts/spectrograms.py            # every .wav in ../data/sim_screens/audio/

For each recording NAME.wav (the mix) and NAME.train.wav, NAME.cab.wav,
NAME.platform.wav (each group of sounds on its own) this writes a PNG next to
it: a spectrogram (0 to 8 kHz), the level over time in dBFS, and the cue events
from NAME.json marked on both, so each layer can be checked without listening.
"""
import json
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from scipy.signal import spectrogram  # noqa: E402

AUDIO_DIR = Path(__file__).resolve().parent.parent.parent / "data/sim_screens/audio"
SAMPLE_RATE = 32000
LEVEL_WINDOW_S = 0.1


def decode(path: Path) -> np.ndarray:
    raw = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "-"],
        check=True, capture_output=True,
    ).stdout
    return np.frombuffer(raw, np.float32)


def plot(path: Path) -> None:
    x = decode(path)
    log = path.parent / f"{path.name.split('.')[0]}.json"
    cues = json.loads(log.read_text()) if log.exists() else {"events": []}
    f, t, s = spectrogram(x, SAMPLE_RATE, nperseg=2048, noverlap=1536)
    hop = int(SAMPLE_RATE * LEVEL_WINDOW_S)
    level = [20 * np.log10(np.sqrt(np.mean(x[i:i + hop] ** 2)) + 1e-9) for i in range(0, len(x) - hop, hop)]

    fig, (top, bottom) = plt.subplots(2, 1, figsize=(16, 7), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    top.pcolormesh(t, f, 10 * np.log10(s + 1e-14), vmin=-120, vmax=-40, shading="auto", cmap="magma")
    top.set_ylim(0, 8000)
    top.set_ylabel("Hz")
    top.set_title(f"{path.name}: peak {20 * np.log10(np.abs(x).max() + 1e-9):.1f} dBFS, "
                  f"RMS {20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9):.1f} dBFS")
    bottom.plot(np.arange(len(level)) * LEVEL_WINDOW_S, level)
    bottom.set_ylim(-80, 0)
    bottom.set_ylabel("dBFS")
    bottom.set_xlabel("seconds")
    bottom.grid(alpha=0.3)
    for event in cues["events"]:
        for axis in (top, bottom):
            axis.axvline(event["t"], color="cyan", alpha=0.6, lw=1)
        top.text(event["t"], 7600, event["type"], color="cyan", rotation=90, va="top", fontsize=8)
    plt.tight_layout()
    image = path.with_suffix(".png")
    plt.savefig(image, dpi=70)
    plt.close(fig)
    print(f"wrote {image}")


if __name__ == "__main__":
    for recording in sorted(AUDIO_DIR.glob("*.wav")):
        plot(recording)
