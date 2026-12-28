"""The wear on a station's plain surfaces, drawn: one picture that repeats every TILE_M, read by sim/src/stationGrain.js.

  tools/lidar/.venv/bin/python pipeline/station_grain.py

A pale surface with no picture of its own (a painted wall, a plaster ceiling, a sealed floor) drew as one flat colour, which
reads as white card. Real ones are patchy: paint and concrete dry unevenly, water and dust run down a wall, a ceiling
darkens round its vents, a floor wears pale where people walk and dark where it is not cleaned. Each channel is one such
surface in light and shade alone, about middle grey: red for walls (patches, fine grain and runs down the face), green for
ceilings (soft patches and soot), blue for floors (patches, scuffs and specks). Every one is drawn here; no photo goes in.
Writes assets/sf/station_grain.jpg
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "blender"))
from procedural_textures import noise  # noqa: E402

TILE_M, PX = 4.0, 512  # 7.8 mm to a pixel, enough for grain seen from a platform; it repeats every 4 m
PX_M = PX / TILE_M
SPREAD = 0.16  # each channel's spread about the middle (the sim scales it again by how pale the surface is)
OUT = ROOT / "assets" / "sf" / "station_grain.jpg"


def blend(*layers: tuple[np.ndarray, float]) -> np.ndarray:
    """Weighted layers of unit spread, back to unit spread."""
    n = sum(w * layer for layer, w in layers)
    return n / n.std()


def wall() -> np.ndarray:
    """Patches at a metre and at a hand's width, fine grain, and long runs down the face (rows are height)."""
    runs = noise(PX, PX, (0.9 * PX_M, 0.035 * PX_M), 11)  # tall and thin: water and dust run straight down
    runs = np.minimum(runs + 1.3, 0.0)  # only the strongest few, and only darker than the wall round them
    return blend((noise(PX, PX, (0.9 * PX_M,) * 2, 12), 1.0), (noise(PX, PX, (0.15 * PX_M,) * 2, 13), 0.45),
                 (noise(PX, PX, (1.0, 1.0), 14), 0.3), (runs / (runs.std() + 1e-12), 0.3))


def ceiling() -> np.ndarray:
    """Soft patches and a few darker clouds of soot."""
    soot = np.minimum(noise(PX, PX, (0.6 * PX_M,) * 2, 21), 0.0)
    return blend((noise(PX, PX, (1.2 * PX_M,) * 2, 22), 1.0), (noise(PX, PX, (0.2 * PX_M,) * 2, 23), 0.35),
                 (noise(PX, PX, (1.0, 1.0), 24), 0.2), (soot, 0.6))


def floor() -> np.ndarray:
    """Patches, scuffs a hand long, and dark specks of grit and gum."""
    rng = np.random.default_rng(31)
    specks = np.zeros((PX, PX))
    specks[rng.integers(0, PX, 900), rng.integers(0, PX, 900)] = -1.0
    specks = np.fft.irfft2(np.fft.rfft2(specks) * np.fft.rfft2(np.pad([[0.25, 0.5, 0.25]], ((0, PX - 1), (0, PX - 3)))), (PX, PX))
    scuffs = np.minimum(noise(PX, PX, (0.01 * PX_M, 0.04 * PX_M), 32) + 1.0, 0.0)  # a few dark marks a hand long
    return blend((noise(PX, PX, (0.7 * PX_M,) * 2, 33), 1.0), (scuffs / (scuffs.std() + 1e-12), 0.2), (noise(PX, PX, (1.0, 1.0), 34), 0.3),
                 (specks / (specks.std() + 1e-12), 0.25))


def picture() -> np.ndarray:
    channels = [np.clip(0.5 + SPREAD * (c - c.mean()), 0, 1) for c in (wall(), ceiling(), floor())]  # middle grey changes nothing
    return (np.stack(channels, -1) * 255 + 0.5).astype(np.uint8)


def check(img: np.ndarray) -> None:
    """Middle grey on average, a real spread, and a seamless repeat (the last row and column run on into the first)."""
    assert img.shape == (PX, PX, 3)
    mean, spread = img.mean((0, 1)), img.std((0, 1))
    assert np.all(np.abs(mean - 128) < 6), mean
    assert np.all((spread > 0.08 * 255) & (spread < 0.25 * 255)), spread
    f = img.astype(float)
    inner = np.abs(np.diff(f, axis=0)).mean()
    seam = np.abs(f[0] - f[-1]).mean()
    assert seam < 2 * inner, (seam, inner)


def main() -> None:
    img = picture()
    check(img)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(img).save(OUT, quality=90, subsampling=0)  # whole colour: each channel is its own surface
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB), mean {img.mean((0, 1)).round(1)}, spread {img.std((0, 1)).round(1)}")


if __name__ == "__main__":
    main()
