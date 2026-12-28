"""Procedural surfaces for San Bruno station. Run `python3 blender/procedural_textures.py
san_bruno`; build_station_san_bruno.py reads data/stations/san_bruno/tex_proc/.

[CABCAM] BART's 2025 Red Line ride (yYVpPqd66FA) at 52 to 53.5 s: grey metal wall panels with upright
ribs, a light grey tiled floor, the yellow strip, board-formed concrete over the panels.
[PHOTO] Commons "BART-sanbruno-platform.jpg", "San Bruno platform 2019.jpg" and "Train at San Bruno
BART station, September 2017.jpg": square light grey tiles with panels of dark grey tiles across the
island, dark ribbed wall panels, a dark concrete vault.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procedural_textures as P  # noqa: E402
import san_bruno_posters as B  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "data" / "stations" / "san_bruno" / "tex_proc"
TILE_M = 0.6  # [PHOTO] the floor's dark tiles, about two feet square; the pale slabs are about 1.5 m
RIB_M = 0.20  # [CABCAM f0108] the upper tier's narrow metal boards, a thin dark joint between each two


def ribs(size_m: tuple[float, float], px_m: float, colour: np.ndarray, pitch_m: float, seed: int) -> np.ndarray:
    img = P.concrete(size_m, px_m, colour, seed, patch=0.04, holes=0, grain=0.01)
    x = (np.arange(img.shape[1]) + 0.5) / px_m % pitch_m / pitch_m
    return img * np.where(x < 0.08, 0.25, np.where(x < 0.16, 1.12, 1.0))[None, :, None]


def round_ribs(seed: int) -> np.ndarray:
    """Close round corrugation, five upright ribs to a metre: lit in front, dark in the grooves."""
    img = P.concrete((1.0, 2.0), 256, P.albedo((150, 148, 142), 0.30), seed, patch=0.04, holes=0, grain=0.01)
    x = (np.arange(img.shape[1]) + 0.5) / img.shape[1] / RIB_M % 1.0
    return img * (0.35 + 0.65 * np.sin(np.pi * x) ** 0.6)[None, :, None]


def framed(pitch: tuple[float, float], pane: np.ndarray, bar: np.ndarray, bars: list[tuple[str, float, float, float]], seed: int, size_m: float, px_m: float = 256) -> np.ndarray:
    """Panes of pitch metres in a picture of about size_m metres, each with its own shade. bars: (which way it runs, where in the
    pane it lies, its width in metres, how much of the pane's light it takes)."""
    cols, rows = (max(1, round(size_m / p)) for p in pitch)
    h, w = round(rows * pitch[1] * px_m), round(cols * pitch[0] * px_m)
    y, x = (np.mgrid[0:h, 0:w] + 0.5) / px_m
    rng = np.random.default_rng(seed)
    shade = rng.normal(1.0, 0.035, (rows, cols))[np.minimum((y / pitch[1]).astype(int), rows - 1), np.minimum((x / pitch[0]).astype(int), cols - 1)]
    img = pane * (shade * (1 + 0.03 * P.mottle(h, w, px_m, seed, (0.3, 0.05))))[..., None]
    for way, at, wide, takes in bars:
        p = pitch[1] if way == "flat" else pitch[0]
        d = (y if way == "flat" else x) - at * p
        on = np.abs((d + p / 2) % p - p / 2) < wide / 2
        img = np.where(on[..., None], img * (1 - takes) + bar * takes, img)
    return img


def ripple(seed: int) -> np.ndarray:
    """The waves in the blocks' glass, for a picture of 1.2 m."""
    n = round(1.2 * 256)
    return (1 + 0.10 * P.mottle(n, n, 256, seed, (0.05, 0.02)))[..., None].clip(0.7, 1.25)


def slabs(colour: np.ndarray, joint: np.ndarray, seed: int, px_m: float = 160) -> np.ndarray:
    """One polished concrete slab of the hall's floor, 3.556 x 1.845 m, with its dark joint."""
    img = P.concrete((3.556, 1.845), px_m, colour, seed, patch=0.05, holes=4, grain=0.015)
    img[:1] = img[-1:] = joint  # 12 mm
    return img


def deck(seed: int) -> np.ndarray:
    """The roof's ribbed sheet: pale ridges and shaded flutes, 15 cm apart, across the trusses' way."""
    img = P.concrete((1.2, 1.2), 256, P.albedo((176, 176, 170), 0.50), seed, patch=0.05, holes=0, grain=0.01)
    x = (np.arange(img.shape[0]) + 0.5) / 256 % 0.15 / 0.15
    return img * np.where(x < 0.12, 0.22, np.where(x < 0.45, 0.62, 1.0))[:, None, None]


def images() -> dict[str, np.ndarray]:
    joint = P.albedo((150, 150, 146), 0.25)
    return {
        "floor": P.tiles((2, 2), (1.5, 1.5), 128, P.albedo((205, 203, 196), 0.28), P.albedo((110, 106, 100), 0.10), 0.014, 0.0, 0.03, 91),
        "small_tiles": P.tiles((10, 10), (TILE_M / 2, TILE_M / 2), 128, P.albedo((178, 176, 172), 0.21), joint, 0.005, 0.0, 0.03, 99),
        "dark_tiles": P.tiles((5, 5), (TILE_M, TILE_M), 128, P.albedo((120, 120, 118), 0.11), joint, 0.006, 0.0, 0.04, 92),
        # [CABCAM 2025, both stops] silver-grey panels with a darker blue-grey sheet between, pale concrete arches
        "wall": ribs((1.0, 2.0), 128, P.albedo((176, 176, 172), 0.34), RIB_M, 93),
        "wall_dark": ribs((1.0, 2.0), 128, P.albedo((127, 128, 130), 0.235), RIB_M, 100),
        "panel": round_ribs(101),
        "concrete": P.concrete((3.0, 3.0), 128, P.albedo((170, 166, 156), 0.32), 94, patch=0.12, holes=60, streaks=0.14),  # [PHOTO 2018, 2026] smooth, stained, no boards
        "roof_sheet": deck(102),
        "rib_panel": ribs((1.0, 1.0), 256, P.albedo((170, 168, 160), 0.36), 0.10, 103),
        # [PHOTO 2026] the windows: a bar every 0.455 m with a thin line between, uprights every 0.62 m; blocks of 0.3 m in pale joints
        "panes": framed((0.62, 0.455), P.linear((205, 222, 221)), np.array([0.06, 0.065, 0.07]), [("flat", 0.0, 0.050, 0.95), ("flat", 0.5, 0.016, 0.7), ("up", 0.0, 0.016, 0.7)], 104, 1.85),
        # [PHOTO, the street] from outside: nearly neutral grey, 69/76/80 in the shade, the bars hardly darker
        "panes_out": framed((0.62, 0.455), P.linear((196, 201, 201)), np.array([0.30, 0.31, 0.31]), [("flat", 0.0, 0.040, 0.8), ("flat", 0.5, 0.016, 0.5), ("up", 0.0, 0.016, 0.5)], 116, 1.85),
        # [PHOTO, the street] the north end wall never sees the sun: the photo's panes have an eighth of the sunlit roof's light, hardly bluer than it.
        # The game's shade is lighter and bluer, so the paint makes up the rest: measured in the game's picture, then warmed until half of the blue cast that was left had gone.
        "panes_shade": framed((0.62, 0.455), P.linear((196, 201, 201)) * np.array([0.626, 0.545, 0.443]), np.array([0.170, 0.15, 0.120]), [("flat", 0.0, 0.040, 0.8), ("flat", 0.5, 0.016, 0.5), ("up", 0.0, 0.016, 0.5)], 116, 1.85),
        "blocks_out": framed((0.30, 0.30), P.linear((206, 211, 208)), np.array([0.22, 0.23, 0.23]), [("flat", 0.0, 0.028, 0.9), ("up", 0.0, 0.028, 0.9)], 121, 1.2) * ripple(122),
        **{f"board_{colour}": P.linear(B.board(colour)) for colour in B.BOARDS},
        "blocks": framed((0.30, 0.30), P.linear((200, 219, 226)), np.array([0.20, 0.22, 0.23]), [("flat", 0.0, 0.028, 0.9), ("up", 0.0, 0.028, 0.9)], 105, 1.2) * ripple(106),
        "hall_floor": slabs(np.array([0.296, 0.250, 0.209]), np.array([0.07, 0.06, 0.05]), 107),
        "hall_band": slabs(np.array([0.074, 0.068, 0.061]), np.array([0.03, 0.028, 0.026]), 108),
        # [PHOTO 2026] big flat tiles with thin joints; the slate ones are 98/113/124, the foot of the wall 86/108/132; the game's grade strengthens a tint, so these are greyer
        "slate": P.tiles((2, 1), (1.2, 1.0), 128, np.array([0.172, 0.187, 0.200]), np.array([0.05, 0.06, 0.07]), 0.008, 0.0, 0.02, 109),
        "dado_slate": P.tiles((4, 2), (0.6, 0.5), 128, np.array([0.188, 0.232, 0.246]), np.array([0.05, 0.065, 0.085]), 0.008, 0.0, 0.02, 110),
        "pane_gold": np.array([0.66, 0.38, 0.035]) * (1 + 0.28 * P.mottle(384, 384, 256, 111, (0.3, 0.08, 0.02)))[..., None].clip(0.35, 1.5),
        **{f"picture_{colour}": P.linear(B.exhibit(colour)) for colour in B.EXHIBIT},
        "vault": P.concrete((3.0, 3.0), 128, P.albedo((140, 138, 132), 0.24), 95, patch=0.1, holes=30, streaks=0.1),
        "coping": P.concrete((0.6, 0.15), 512, P.albedo((205, 205, 200), 0.36), 96, patch=0.05, holes=40),
        "tactile": P.tactile(700, P.albedo((235, 205, 60), 0.48), 97),
        "door_tile": P.door_tile(700, P.albedo((70, 70, 72), 0.05), 98),
    }
