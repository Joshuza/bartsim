"""The ground's close-up, drawn: one picture that repeats every TILE_M, read by sim/src/groundDetail.js.

  tools/lidar/.venv/bin/python pipeline/ground_tile.py

Its three channels are three surfaces in light and shade alone, each about middle grey, and the sim lays one or
another over the ground's own colour: red for grass (tufts of blades seen from above), green for gravel and bare
earth, blue for paving (grit, worn patches and cracks). Every one is drawn here; no photo goes in.
Writes assets/sf/ground_tile.jpg
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "blender"))
import procedural_textures as pt  # noqa: E402

TILE_M, PX = 2.56, 512  # 5 mm to a pixel: a gravel stone is 8 pixels, a blade of grass 1
SS = 2  # drawn at twice the size, then reduced
SPREAD = 0.17  # each channel's spread about the middle
OUT = ROOT / "assets" / "sf" / "ground_tile.jpg"


def lines(img: ImageDraw.ImageDraw, points: np.ndarray, shade: int, width: int) -> None:
    """A line through the points, again on every side of the picture it runs off, so the tile repeats."""
    side = PX * SS
    for dx in (-side, 0, side):
        for dy in (-side, 0, side):
            moved = points + (dx, dy)
            if (moved.max(0) > 0).all() and (moved.min(0) < side).all():
                img.line([tuple(p) for p in moved], fill=shade, width=width)


def grass(rng: np.random.Generator) -> np.ndarray:
    """Tufts of blades leaning out of their middles, the first drawn deep in the others' shade."""
    img = Image.new("L", (PX * SS,) * 2, 60)
    d = ImageDraw.Draw(img)
    tufts = 1500
    for k in range(tufts):
        middle, lean = rng.uniform(0, PX * SS, 2), rng.uniform(0, 2 * np.pi)
        for _ in range(16):
            turn, long = lean + rng.normal(0, 1.2), rng.uniform(0.05, 0.16) / TILE_M * PX * SS
            end = middle + long * np.array([np.cos(turn), np.sin(turn)])
            lines(d, np.array([middle, end]), int(np.clip((50 + 110 * k / tufts) * rng.uniform(0.75, 1.45), 0, 255)), 3)
    return np.asarray(img.resize((PX, PX), Image.LANCZOS), np.float32)


def gravel() -> np.ndarray:
    stone = pt.crushed_stone((TILE_M, TILE_M), PX / TILE_M, np.array([0.2, 0.2, 0.2]), seed=1215, stone_m=0.035, fines=0.6)
    return np.sqrt(stone.mean(-1))[:PX, :PX]


def paving(rng: np.random.Generator) -> np.ndarray:
    """Fine grit and worn patches, crossed by a few cracks."""
    flat = 1 + 0.10 * pt.noise(PX, PX, (0.8, 0.8), 3) + 0.10 * pt.noise(PX, PX, (40, 40), 4) + 0.05 * pt.noise(PX, PX, (6, 6), 5)
    img = Image.new("L", (PX * SS,) * 2, 0)
    d = ImageDraw.Draw(img)
    for _ in range(5):
        at, turn, path = rng.uniform(0, PX * SS, 2), rng.uniform(0, 2 * np.pi), []
        for _ in range(int(rng.integers(30, 70))):
            path.append(at.copy())
            turn += rng.normal(0, 0.2)
            at += 14 * np.array([np.cos(turn), np.sin(turn)])
        lines(d, np.array(path), 255, 3)
    crack = np.asarray(img.resize((PX, PX), Image.LANCZOS), np.float32) / 255
    return flat * (1 - 0.35 * crack)


def levelled(shade: np.ndarray) -> np.ndarray:
    """The shade about 0.5, so the sim can take it off again and the ground keeps its colour on the whole."""
    even = shade - ndimage.gaussian_filter(shade, 90, mode="wrap")
    return np.clip(0.5 + SPREAD * even / even.std(), 0, 1)


def check(tile: np.ndarray) -> None:
    for k, name in enumerate(("grass", "gravel", "paving")):
        a = tile[..., k].astype(float) / 255
        assert abs(a.mean() - 0.5) < 0.02 and 0.1 < a.std() < 0.2, f"{name}: middle {a.mean():.2f}, spread {a.std():.2f}"
        seam, inside = np.abs(a[0] - a[-1]).mean(), np.abs(np.diff(a, axis=0)).mean()
        assert seam < 1.6 * inside, f"{name} shows a seam where it repeats"


def main() -> None:
    rng = np.random.default_rng(1215)
    tile = np.dstack([levelled(a) for a in (grass(rng), gravel(), paving(rng))])
    tile = (tile * 255 + 0.5).astype(np.uint8)
    check(tile)
    Image.fromarray(tile).save(OUT, quality=82, subsampling=0)
    print(f"{OUT.name}: {OUT.stat().st_size / 1000:.0f} kB")


if __name__ == "__main__":
    main()
