"""Procedural surfaces for San Francisco International Airport station. Run `python3
blender/procedural_textures.py sfo`; build_station_sfo.py reads data/stations/sfo/tex_proc/.

[CABCAM] BART's 2025 Red Line ride (yYVpPqd66FA) at 27 to 33 s: a pale terrazzo floor, a bright yellow
warning strip, light grey metal ceiling panels, stainless steel stair enclosures.
[PHOTO] Commons "Platforms 1 and 2 of San Francisco International Airport station 20260813.jpg" and
"SFO BART platform.jpg": the terrazzo in bands across the platform, white and mid grey, each about a
stride and a half wide; pale concrete columns. The hall photos of 2018 to 2025
show the darker bands as charcoal with pale specks, about a quarter of the white bands' brightness.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procedural_textures as P  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "data" / "stations" / "sfo" / "tex_proc"
BAND_M = 1.5  # [PHOTO] each terrazzo band across the platform
PANEL_M = 1.2  # [CABCAM] the ceiling panels' joints


def terrazzo(px_m: float) -> np.ndarray:
    """Two bands BAND_M wide along the image's width (along the track): white, then charcoal, speckled."""
    white = P.granite((2 * BAND_M, 2 * BAND_M), px_m, P.albedo((222, 222, 218), 0.55), 61)
    grey = P.granite((2 * BAND_M, 2 * BAND_M), px_m, P.albedo((104, 106, 108), 0.13), 62)
    x = (np.arange(white.shape[1]) + 0.5) / px_m
    return np.where((x < BAND_M)[None, :, None], white, grey)


def panels(size_m: tuple[float, float], px_m: float, colour: np.ndarray, seed: int) -> np.ndarray:
    img = P.concrete(size_m, px_m, colour, seed, patch=0.03, holes=0, grain=0.01)
    x = (np.arange(img.shape[1]) + 0.5) / px_m % PANEL_M
    y = (np.arange(img.shape[0]) + 0.5) / px_m % PANEL_M
    joint = (np.minimum(x, PANEL_M - x)[None, :] < 0.008) | (np.minimum(y, PANEL_M - y)[:, None] < 0.008)
    return img * np.where(joint, 0.6, 1.0)[:, :, None]


def cladding(px_m: float) -> np.ndarray:
    """Outside (build_station_sfo_outside.py) [PHOTO "SFO station side view from AirTrain, July 2018.jpg"]: silver
    panels 1.6 x 0.8 m, each a slightly different shade, dark joints."""
    silver = P.albedo((176, 184, 192), 0.42)
    return P.tiles((2, 2), (1.6, 0.8), px_m, silver, silver * 0.35, 0.018, 0.0, 0.035, 69, dirt=0.04)


def roofing(px_m: float) -> np.ndarray:
    """[PHOTO "SFO station from AirTrain, July 2018.JPG"] pale metal roofing, a raised seam every 0.4 m along the track."""
    img = P.concrete((1.6, 3.2), px_m, P.albedo((190, 194, 196), 0.45), 70, patch=0.04, holes=0, grain=0.01)
    x = (np.arange(img.shape[1]) + 0.5) / px_m % 0.4
    return img * np.where(x < 0.03, 1.15, np.where(x < 0.06, 0.62, 1.0))[None, :, None]


def steel(px_m: float) -> np.ndarray:
    """[CABCAM 27 s] the stair enclosures' brushed stainless sheets, 1.2 m wide, fine level grain, dark seams."""
    img = P.concrete((2.4, 2.4), px_m, P.albedo((206, 208, 210), 0.62), 71, patch=0.02, holes=0, grain=0.0)
    img = img * (1 + 0.035 * np.random.default_rng(72).standard_normal((img.shape[0], 1, 1)))
    x = (np.arange(img.shape[1]) + 0.5) / px_m % 1.2
    return img * np.where(np.minimum(x, 1.2 - x) < 0.006, 0.35, 1.0)[None, :, None]


def louvre(px_m: float) -> np.ndarray:
    """[CABCAM 27 s] the slats over the middle track, across it, one every 0.15 m."""
    img = P.concrete((1.2, 1.2), px_m, P.albedo((190, 186, 176), 0.36), 73, patch=0.02, holes=0, grain=0.01)
    x = (np.arange(img.shape[1]) + 0.5) / px_m % 0.15
    return img * np.where(x < 0.02, 0.45, 1.0)[None, :, None]


def images() -> dict[str, np.ndarray]:
    return {
        "floor": terrazzo(128),
        "ceiling": panels((2 * PANEL_M, 2 * PANEL_M), 128, P.albedo((198, 201, 205), 0.27), 63),  # [PHOTO, all] mid grey, not white
        "steel": steel(160),
        "louvre": louvre(256),
        "concrete": P.concrete((3.0, 3.0), 128, P.albedo((196, 194, 188), 0.40), 65, patch=0.05, holes=40, grain=0.02),
        # [PHOTO February 2019] cool grey concrete cast against upright boards, wrapped once round a column
        "column": P.board_formed((4.2, 4.8), 200, P.albedo((176, 177, 174), 0.34), 0.14, 74, vary=0.035),
        "cladding": cladding(160),
        "roofing": roofing(160),
        "coping": P.concrete((0.6, 0.15), 512, P.albedo((215, 215, 210), 0.45), 66, patch=0.04, holes=30),
        "tactile": P.tactile(700, P.albedo((240, 200, 40), 0.50), 67),
        "door_tile": P.door_tile(700, P.albedo((70, 70, 72), 0.05), 68),
    }
