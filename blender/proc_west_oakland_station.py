"""Procedural surfaces for West Oakland's platforms and canopies that proc_west_oakland.py
does not draw; the deck, parapet, column and tactile images stay that recipe's. Run
`python3 blender/procedural_textures.py west_oakland_station`; build_station_west_oakland.py reads
data/stations/west_oakland/tex_station/.

[CABCAM] 2025 Red Line ride (yYVpPqd66FA) at 260.5 s, under the canopies: a ceiling of dark slats
running along the track, (69, 56, 31) through the film, crossed by beams.
[PHOTO] Commons "Platforms at West Oakland station, December 2017" and "BART train at West Oakland
station, December 2018": the canopy roofs are pale green standing-seam metal.
[PHOTO] Commons "West Oakland BART station from parking lot, March 2018", "from below, March 2018" and
"exterior 2": the outer walls are tan concrete cast with upright ribs a hand wide; the buildings under
the tracks are dark red brick. "Blue Line train arriving, 2025": dark red floor tile behind the columns.
[DRAWN] the posters and the system map are the project's own (station_posters_drawn.py, station_map_drawn.py).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procedural_textures as P  # noqa: E402
import station_map_drawn  # noqa: E402
import station_posters_drawn  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "data" / "stations" / "west_oakland" / "tex_station"
SLAT_M = 0.10  # [ASSUMED] slat pitch; the 2013 photo shows many thin slats a metre wide repeat
RIB_M = 0.15  # [PHOTO] the cast ribs of the outer walls: about 40 between two posts 6.19 m apart
FLUTE_M = 3.0  # what one ribbed image covers, along and up the wall
ADS_PX = 512  # the poster sheet: two posters and the map side by side, each this wide
SEAM_M = 0.45  # [ASSUMED] standing-seam pitch of the roof sheets


def stripes(size_m: tuple[float, float], px_m: float, colour: np.ndarray, pitch_m: float, gap: float, dark: float, seed: int) -> np.ndarray:
    """Lines across the image's height every pitch_m along its width: a dark gap `gap` of each pitch."""
    img = P.concrete(size_m, px_m, colour, seed, patch=0.05, holes=0, grain=0.02)
    x = (np.arange(img.shape[1]) + 0.5) / px_m % pitch_m / pitch_m
    return img * np.where(x < gap, 1 - dark, 1.0)[None, :, None]


def ribbed(px_m: float, colour: np.ndarray, seed: int) -> np.ndarray:
    """Concrete cast against a ribbed form: a rounded rib, a narrow shaded groove, each rib its own shade, and
    long stains down the wall."""
    img = P.concrete((FLUTE_M, FLUTE_M), px_m, colour, seed, patch=0.09, holes=30, streaks=0.30, grain=0.03)
    x = (np.arange(img.shape[1]) + 0.5) / px_m / RIB_M
    across = np.abs(x % 1 - 0.5) * 2  # 0 at the middle of a rib, 1 in the groove
    groove = np.clip((across - 0.62) / 0.38, 0, 1) ** 1.5
    side = 0.06 * np.sin((x % 1 - 0.5) * 2 * np.pi)  # one flank of each rib catches more light
    each = np.random.default_rng(seed).normal(1.0, 0.05, round(FLUTE_M / RIB_M))[x.astype(int) % round(FLUTE_M / RIB_M)]
    return img * (each * (1 - 0.5 * groove + side))[None, :, None]


def poster_sheet() -> np.ndarray:
    """Two drawn posters and the system map, side by side, in linear light."""
    n = ADS_PX
    sheet = np.hstack([station_posters_drawn.row(2, 2, 2 * n, n), station_map_drawn.system_map(n, n)])
    return P.linear(sheet * 255)


def images() -> dict[str, np.ndarray]:
    slats = P.linear((69, 56, 31)) * 1.6  # [CABCAM] lifted out of shade to the slats' own colour, [ASSUMED] 1.6
    roof = P.albedo((120, 176, 150), 0.30)  # [PHOTO] pale green; [ASSUMED] albedo
    coping = P.albedo((150, 146, 136), 0.32)  # as the parapet's hue (proc_west_oakland CC)
    door = P.albedo((60, 60, 62), 0.05)  # [CABCAM 262.5 s] the dark door tile in the strip
    return {
        # the ceiling image's width runs across the track (the sweep's v), so the slats run along it
        "ceiling": stripes((1.0, 1.0), 256, slats, SLAT_M, 0.3, 0.55, 41).transpose(1, 0, 2),
        "roof": stripes((SEAM_M * 4, 2.0), 128, roof, SEAM_M, 0.06, 0.25, 42),
        "coping": P.concrete((0.6, 0.15), 512, coping, 43, patch=0.05, holes=40),
        "door_tile": P.door_tile(700, door, 44),
        "ribbed": ribbed(170, P.albedo((176, 164, 140), 0.36), 45),  # [PHOTO] warmer than the platform side; [ASSUMED] albedo
        "brickwork": P.tiles((8, 24), (0.2, 1.6 / 24), 256, P.albedo((122, 52, 42), 0.075), P.albedo((120, 100, 90), 0.12), 0.010, 0.5, 0.16, 46),
        "floor_tile": P.tiles((8, 8), (0.15, 0.15), 256, P.albedo((120, 62, 50), 0.075), P.albedo((90, 80, 74), 0.06), 0.006, 0.0, 0.10, 47, dirt=0.12),
        "posters": poster_sheet(),
    }
