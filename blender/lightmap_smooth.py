"""Takes the render noise out of a station's lightmap without softening its edges.

Cycles cannot denoise a bake, so a wall lit only by light that bounced has blotches a few texels wide. Seen
along a ceiling they stretch into streaks, as if the concrete were smeared. This averages each texel with
neighbours up to 14 texels away that are about as bright, so a lamp's pool, a shadow's edge and the black
between two pieces of the map stay where they are. It works on the finished picture, where equal steps look equal.

    python3 blender/lightmap_smooth.py                     runs the self-check
    python3 blender/lightmap_smooth.py light_a.jpg ...     smooths finished lightmaps in place, once; then
                                                           export the station again with BAKE_CHUNKS=none
Needs numpy, and Pillow for the second use. station_baking.compose_lightmap calls smooth() for every new bake.
"""
from __future__ import annotations

import sys

import numpy as np

STEPS = (1, 2, 4)  # texels between the samples of each pass: together they reach 14 texels
KERNEL = (1 / 16, 4 / 16, 6 / 16, 4 / 16, 1 / 16)
ALIKE = 0.055  # neighbours this much brighter or darker (of 1) count for a third
EMPTY = 0.012  # darker than this is the gap between two pieces of the map
JPEG_QUALITY = 92


def _shifted(a: np.ndarray, dy: int, dx: int) -> np.ndarray:
    """a moved by (dy, dx), its border repeated."""
    h, w = a.shape[:2]
    return a[np.clip(np.arange(h) + dy, 0, h - 1)][:, np.clip(np.arange(w) + dx, 0, w - 1)]


def smooth(srgb: np.ndarray) -> np.ndarray:
    """The lightmap (height, width, 3; 0 to 1, as displayed) with its noise averaged out."""
    out = srgb.astype(np.float32)
    for step in STEPS:
        grey = out.mean(-1)
        filled = grey > EMPTY
        total, weight = np.zeros_like(out), np.zeros_like(grey)
        for j, kj in enumerate(KERNEL):
            for i, ki in enumerate(KERNEL):
                dy, dx = (j - 2) * step, (i - 2) * step
                near = _shifted(grey, dy, dx)
                w = kj * ki * np.exp(-(((near - grey) / ALIKE) ** 2)) * (near > EMPTY)
                total += w[..., None] * _shifted(out, dy, dx)
                weight += w
        out = np.where(filled[..., None], total / np.maximum(weight, 1e-6)[..., None], out)
    return out


def self_check() -> None:
    rng = np.random.default_rng(1)
    clean = np.zeros((96, 96, 3), np.float32)
    clean[8:48, 8:88], clean[52:88, 8:88] = 0.35, 0.60  # two pieces with a gap between them
    clean[20:30, 20:60] = 0.70  # a lamp's pool with a hard edge
    noisy = np.where(clean > 0, clean + rng.normal(0, 0.03, clean.shape), 0).astype(np.float32)
    done = smooth(noisy)
    plain = np.s_[34:44, 12:84]
    assert done[plain].std() < 0.35 * noisy[plain].std(), (done[plain].std(), noisy[plain].std())
    assert abs(done[plain].mean() - 0.35) < 0.005
    assert done[25, 58].mean() > 0.66 and done[25, 62].mean() < 0.39, "the pool's edge moved"
    assert done[49:51].max() == 0 and abs(done[47, 40].mean() - 0.35) < 0.03, "the gap leaked in"
    print("lightmap_smooth: self-check passed")


def main(files: list[str]) -> None:
    if not files:
        self_check()
        return
    from PIL import Image
    for name in files:
        before = np.asarray(Image.open(name).convert("RGB"), np.float32) / 255
        Image.fromarray((np.clip(smooth(before), 0, 1) * 255).round().astype(np.uint8)).save(name, quality=JPEG_QUALITY, subsampling=0)
        print("smoothed", name)


if __name__ == "__main__":
    main(sys.argv[1:])
