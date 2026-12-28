"""Procedural surfaces for this station: the Market Street recipe (proc_market_street.py) at the sizes of
build_station_civic_center.py. Run `python3 blender/procedural_textures.py civic_center`."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_station_civic_center as B  # noqa: E402
import civic_center_medallions as medallions  # noqa: E402
import procedural_textures as P  # noqa: E402
import proc_market_street as MARKET  # noqa: E402

OUT = B.DATA / "tex_proc"
CHIPS = ((150, 142, 126), (96, 92, 84), (186, 178, 160), (70, 60, 52))  # sRGB [PHOTO June 2026] the stone chips in the dark terrazzo
GROUND = (44, 43, 41)
SLAB_JOINT = 0.62  # [PHOTO] the joints between slabs are thin and pale


def terrazzo(size: float, px: int, seed: int) -> np.ndarray:
    """[PHOTO June 2026] the near-black terrazzo at every stair and escalator foot and on the round benches, with pale chips."""
    n = round(size * px)
    img = P.concrete((size, size), px, P.linear(GROUND), seed, patch=0.05, holes=0, streaks=0.0, grain=0.02)
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[-6:7, -6:7]
    for cx, cy, r, stretch, turn, tone in zip(rng.integers(0, n, 520), rng.integers(0, n, 520), rng.uniform(0.5, 2.2, 520) ** 1.2,
                                              rng.uniform(0.5, 1, 520), rng.uniform(0, 3.1, 520), rng.integers(0, len(CHIPS), 520)):
        u, v = x * np.cos(turn) + y * np.sin(turn), (y * np.cos(turn) - x * np.sin(turn)) / stretch
        hit = np.clip(r + 0.5 - np.hypot(u, v), 0, 1)[..., None]
        at = np.ix_((cy + np.arange(-6, 7)) % n, (cx + np.arange(-6, 7)) % n)  # wraps, so the picture tiles
        img[at] = img[at] * (1 - hit) + P.linear(CHIPS[tone]) * hit
    return img


def marble_rows(size: float, px: int, seed: int) -> np.ndarray:
    """[PHOTO December 2018, 2022; VIDEO UKNuRf10YCY] the platform's marble: slabs about 0.9 m across the platform and 0.45 m along
    it, in rows that do not line up, with veins that run aslant and differ from slab to slab. Across the picture is along the track."""
    n, rows, slabs = round(size * px), 8, 4
    field = MARKET.veined(n / px, np.ones(3), seed, px)[:n, :n]
    down, right = np.indices((n, n))
    field = field[down, (right + down) % n]  # aslant, and it still tiles
    out, rng = np.empty_like(field), np.random.default_rng(seed)
    deep, long = n // rows, n // slabs
    for r in range(rows):
        shift = int(rng.integers(0, long))
        for k in range(slabs):
            piece = np.roll(field, rng.integers(0, n, 2), (0, 1))[:long, :deep]
            piece = piece[:: rng.choice((-1, 1)), :: rng.choice((-1, 1))] * rng.normal(1.0, 0.035)
            piece[0] *= SLAB_JOINT
            piece[:, 0] *= SLAB_JOINT
            out[(shift + k * long + np.arange(long)) % n, r * deep: (r + 1) * deep] = piece
    return np.clip(P.linear(MARKET.COLOURS["civic_center"]["floor"]) * out / out.mean(), 0, 1)


def steel_sheets(size: float, px: int, seed: int) -> np.ndarray:
    """[CABCAM 189.8 s, PHOTO June 2026] the climbs' brushed stainless sheets: one upright seam to a repeat, wide soft clouds of
    reflected light and a brushing so fine that it hardly shows. Stronger streaks read as wood."""
    n = round(size * px)
    shade = 1 + 0.07 * P.noise(n, n, (0.22 * px, 0.22 * px), seed) + 0.015 * P.noise(n, n, (0.6, 0.20 * px), seed + 1) + 0.02 * P.noise(n, n, (0.05 * px, 0.05 * px), seed + 2)
    shade[:, :2] *= 0.30
    shade[:, 2:4] *= 1.25  # the sheet's folded edge catches the light
    return P.linear((156, 156, 151)) * shade[..., None]


def images() -> dict[str, np.ndarray]:
    return {**MARKET.images("civic_center", B), "floor": marble_rows(B.FLOOR_TILE, 280, 60),
            "terrazzo": terrazzo(1.0, 256, 61), "steel_sheets": steel_sheets(B.SHEET_M, 256, 62), "medallions": medallions.sheet()}
