"""The wear on concrete and asphalt beside the track, drawn: one picture that repeats, read by sim/src/builtWear.js.

  tools/lidar/.venv/bin/python pipeline/built_wear.py

Its three channels are three kinds of wear, each neutral where nothing shows. Red: water and rust running straight down a
face, 16 m along by 8 m high, no two runs alike. Green: the sealed cracks of an old road, 20 m on a side: long ones that
wander with it and across it, and short branches. Blue: soft patches of every size, for stains. Drawn after the runs on the
pier caps and columns at Daly City and the road there (walk video uTXzJitenEo, looked at only); no photo goes in.
Writes assets/sf/built_wear.webp
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "blender"))
from procedural_textures import noise  # noqa: E402

PX, SS = 1024, 2
RUNS_M, ROAD_M = (16.0, 8.0), 20.0  # builtWear.js RUNS_M and ROAD_M
OUT = ROOT / "assets" / "sf" / "built_wear.webp"


def runs(rng: np.random.Generator) -> np.ndarray:
    """0 clean to 1 dark. Runs start together along a drip line, thin out downwards and end at their own lengths."""
    sheet = np.zeros((PX, PX))
    along, down = PX / RUNS_M[0], PX / RUNS_M[1]
    rows = np.arange(PX)
    for _ in range(26):  # a group of runs under one leak
        middle, top, spread = rng.uniform(0, PX), rng.uniform(0, PX), rng.uniform(0.15, 0.9) * along
        for _ in range(int(rng.integers(3, 12))):
            x, wide = middle + rng.normal(0, spread), max(0.8, rng.lognormal(-3.0, 0.6) * along)
            long, dark = rng.lognormal(0.5, 0.6) * down, rng.uniform(0.2, 0.75)
            far = (rows - top - rng.uniform(0, 0.15) * down) % PX / min(long, 0.9 * PX)
            body = np.where(far < 1, dark * np.minimum(far * 14, 1) * np.maximum(1 - far, 0) ** 0.8, 0)
            cols = np.arange(int(x - 3 * wide) - 1, int(x + 3 * wide) + 2)
            wander = x + 0.6 * wide * np.sin(rows / PX * 2 * np.pi * rng.integers(2, 6) + rng.uniform(0, 6))
            streak = body[:, None] * np.exp(-(((cols[None] - wander[:, None]) / wide) ** 2))
            at = cols % PX
            sheet[:, at] = 1 - (1 - sheet[:, at]) * (1 - streak)
    fine = 1 + 0.25 * noise(PX, PX, (0.6 * down, 0.02 * along), 5)
    return np.clip(sheet * fine, 0, 1)


def cracks(rng: np.random.Generator) -> np.ndarray:
    """0 whole to 1 sealed crack, at a tar band's width of 5 to 9 cm."""
    side = PX * SS
    img = Image.new("L", (side, side), 0)
    d = ImageDraw.Draw(img)
    m = side / ROAD_M

    def crack(at: np.ndarray, turn: float, long: float, wide: float, shade: int, branches: int) -> None:
        path, home = [], turn
        for _ in range(int(long / 0.25)):
            path.append(at.copy())
            turn += rng.normal(0, 0.28) + 0.25 * (home - turn)
            at = at + 0.25 * m * np.array([np.cos(turn), np.sin(turn)])
        for dx in (-side, 0, side):
            for dy in (-side, 0, side):
                d.line([(x + dx, y + dy) for x, y in path], fill=shade, width=max(1, round(wide * m)), joint="curve")
        for _ in range(branches):
            crack(path[int(rng.integers(len(path)))].copy(), home + rng.choice((-1, 1)) * rng.uniform(0.7, 1.6), rng.uniform(0.6, 3.0), wide * 0.6, int(shade * 0.8), 0)

    for k in range(11):
        crack(rng.uniform(0, side, 2), (0 if k % 2 else np.pi / 2) + rng.normal(0, 0.12), rng.uniform(4, 13), rng.uniform(0.05, 0.09), int(rng.integers(150, 256)), int(rng.integers(0, 5)))
    return np.asarray(img.resize((PX, PX), Image.LANCZOS), float) / 255


def patches() -> np.ndarray:
    """Soft patches about middle grey."""
    n = sum(w * noise(PX, PX, (s * PX, s * PX), 40 + k) for k, (s, w) in enumerate(((0.11, 1.0), (0.045, 0.6), (0.018, 0.4), (0.006, 0.25))))
    return np.clip(0.5 + 0.17 * n / n.std(), 0, 1)


def picture() -> np.ndarray:
    rng = np.random.default_rng(1990)
    return (np.dstack([runs(rng), cracks(rng), patches()]) * 255 + 0.5).astype(np.uint8)


def check(img: np.ndarray) -> None:
    f = img.astype(float) / 255
    assert 0.03 < f[..., 0].mean() < 0.3 and 0.01 < f[..., 1].mean() < 0.12, f.mean((0, 1))
    assert abs(f[..., 2].mean() - 0.5) < 0.03 and 0.1 < f[..., 2].std() < 0.22
    for axis in (0, 1):  # it repeats without a seam
        g = np.moveaxis(f, axis, 0)
        assert np.all(np.abs(g[0] - g[-1]).mean(0) < 2.5 * np.abs(np.diff(g, axis=0)).mean((0, 1)) + 0.004), axis


def main() -> None:
    img = picture()
    check(img)
    Image.fromarray(img).save(OUT, quality=72, method=6)
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB), mean {(img.mean((0, 1)) / 255).round(3)}")


if __name__ == "__main__":
    main()
