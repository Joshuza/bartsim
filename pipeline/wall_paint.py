"""The paint rolled over what was written on the walls beside the track, drawn: one picture that repeats along the wall, read by
sim/src/wallPaint.js. No letters are drawn.

  tools/lidar/.venv/bin/python pipeline/wall_paint.py

204.8 m of wall by 3.2 m of height, twice: the upper half for walls painted nearly all along, the lower half for the few south of Colma
with single coats. Red is how light the paint is, green how thick it lies: wallPaint.js breaks it up into flakes, bare where it is thin. Drawn after the ride film (Tunnel Vision)
north of Balboa Park and on the ramp under Oakland, looked at only; no photo goes in.
Writes assets/sf/wall_paint.webp
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "blender"))
from procedural_textures import noise  # noqa: E402

LONG_M, HIGH_M, PX_M = 204.8, 3.2, 0.05  # wallPaint.js LONG_M and HIGH_M
WIDE, HIGH = round(LONG_M / PX_M), round(HIGH_M / PX_M)
COATS, PATCHES = 8, 32  # along the whole length
OUT = ROOT / "assets" / "sf" / "wall_paint.webp"


def smooth(a: float, b: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def soft_noise(long_m: float, high_m: float, seed: int) -> np.ndarray:
    """About -1 to 1, repeating along the wall. Made four times as high as the paint, so that foot and top differ."""
    n = noise(4 * HIGH, WIDE, (high_m / PX_M, long_m / PX_M), seed)[:HIGH]
    return n / (2 * n.std())


def paint(much: float, seed: int) -> np.ndarray:
    """[height from the foot up, along, (tone, cover)]"""
    rng = np.random.default_rng(seed)
    along, up = np.meshgrid((np.arange(WIDE) + 0.5) * PX_M, (np.arange(HIGH) + 0.5) * PX_M)
    round_ = 2 * np.pi * along / LONG_M
    drift = 0.6 * np.sin(4 * round_) + 0.4 * np.sin(8 * round_ + 1.7)  # one slow wave for the coat's height, shade and wear
    edge = 0.10 * soft_noise(1.6, 0.8, seed) + 0.03 * soft_noise(0.35, 0.2, seed + 1)  # what a roller leaves
    flecks = soft_noise(0.11, 0.06, seed + 3)  # where a dry roller skips
    worn = soft_noise(1.1, 0.7, seed + 2) + 0.35 * flecks
    left = 1.0 - 0.08 * smooth(-0.6, 0.2, worn) - 0.44 * smooth(-0.3, 0.5, -drift) * smooth(-0.2, 0.6, worn)  # chalky in some stretches, the concrete shows through
    # One long coat from the ground up, with bare stretches between some of them. A coat runs out over a metre and a half, as a dry roller does.
    luck, gap = rng.random((2, COATS))
    stretch = LONG_M / COATS
    which = np.minimum((along / stretch).astype(int), COATS - 1)
    bare = np.where(luck < 1.4 - 1.3 * much, 1.5 + 7.0 * gap * (1.4 - much), -30.0)[which]
    thin = np.abs(along - (which + 0.5) * stretch + 0.35 * up + 0.8 * worn) - bare + 0.3 * flecks
    cover = left * smooth(-0.15, 0.15, 2.65 + 0.22 * drift - up + edge) * smooth(0, 1.6, thin)
    tone = 0.45 + 0.035 * drift + 0.012 * soft_noise(0.8, 0.4, seed + 4)
    # Single patches over it, rectangles with round corners.
    cell, corner = LONG_M / PATCHES, 0.15
    for k in np.flatnonzero(rng.random(PATCHES) <= 0.7 * much):
        half = np.array([rng.uniform(0.8, 2.3), rng.uniform(0.45, 0.95)])
        q = np.stack([np.abs(along - (k + 0.5) * cell) - half[0], np.abs(up - rng.uniform(0.9, 2.0)) - half[1]]) + corner
        inside = corner - np.hypot(*np.maximum(q, 0)) - np.minimum(q.max(0), 0) + 0.35 * edge
        over = smooth(-0.05, 0.05, inside)
        shade = rng.uniform(0.40, 0.51) if rng.random() < 0.75 else 0.33
        both = 1 - (1 - cover) * (1 - over)
        tone = np.where(over > 0, (tone * cover * (1 - over) + shade * over) / np.maximum(both, 1e-6), tone)
        cover = both
    return np.dstack([tone, cover])


def picture() -> np.ndarray:
    rows = np.vstack([paint(0.35, 7), paint(0.80, 2159)])[::-1]  # the picture's first row is its top
    return (np.dstack([rows, np.zeros(rows.shape[:2])]) * 255 + 0.5).clip(0, 255).astype(np.uint8)


def check(img: np.ndarray) -> None:
    f = img.astype(float) / 255
    dense, thin = f[:HIGH, :, 1], f[HIGH:, :, 1]
    assert 0.6 < dense[HIGH // 2 :].mean() < 0.95 and 0.1 < thin.mean() < 0.6, (dense.mean(), thin.mean())
    assert dense[0].max() == 0 and thin[0].max() == 0, "paint at the picture's top edge would be cut off straight"
    assert np.abs(f[:, 0] - f[:, -1]).mean() < 3 * np.abs(np.diff(f, axis=1)).mean() + 0.004, "a seam where it repeats"


def main() -> None:
    img = picture()
    check(img)
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT
    Image.fromarray(img).save(out, lossless=True, method=6)
    print(f"wrote {out} ({out.stat().st_size // 1024} KB, {img.shape[1]} x {img.shape[0]})")


if __name__ == "__main__":
    main()
