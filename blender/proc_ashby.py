"""Procedural surfaces for Ashby station. Run `python3 blender/procedural_textures.py ashby`;
build_station_ashby.py reads data/stations/ashby/tex_proc/.

[CABCAM] BART's 2025 Red Line ride (yYVpPqd66FA) stopped at 362.5 to 363.5 s: tall pale wall panels lit from a cove at
their top, dark concrete over them, a tan tiled island floor, the yellow strip.
[PHOTO] Commons, data/reference/stations/ashby/SOURCES.md. The floor's tiles were measured in "Ashby station platform, March
2018.JPG" laid out flat, against the yellow strip (0.61 m): 6 by 12 inches, the long side along the platform, in rows
across it, each row half a tile over. Brown board-formed concrete, upright tan bricks on the climbs' sides, slatted
low ceilings, finely ribbed concrete on the wall beside the Richmond-bound track.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procedural_textures as P  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "data" / "stations" / "ashby" / "tex_proc"
PANEL_M = 1.2  # [CABCAM, PHOTO] the wall panels' width
JOINT_M = 0.028  # [PHOTO] March 2018: an open dark gap between two panels
TILE, TILES = (0.1524, 0.3048), (24, 12)  # across the platform, along it; how many in the picture
FLOOR_M = 24 * 0.1524  # the floor picture is square, this many metres a side
FLOOR_JOINT = 0.010  # [PHOTO] March 2018 and May 2015: dark open joints, 6 to 8 % of a tile's width
ODD_TILES = 0.07  # [PHOTO] about one tile in fourteen is darker and pinker than its neighbours
JOINT_LUM = 0.10  # [PHOTO] clear dark joints in the Nov 2026 and March 2018 platform photos. [CABCAM] red-north_s+028121: the joints read faint, the floor's 10th over 90th percentile of luminance 0.86 against
# ours 0.59 with joints at 0.07; 0.32 with less spread and dirt gives the picture 0.92 instead of 0.80


# [CABCAM, PHOTO] what each colour still lacked beside the film's and photos' after a bake, red, green, blue
# (data/stations/climbs_1215/ashby/tint.py): the lamps and the bounced light are yellower than the real hall. The floor's
# share moved into its material in build_station_ashby.py
AFTER_BAKE = {"panels": (1.03, 1.03, 1.08), "ceiling": (0.78, 0.80, 0.76)}


def floor(px_m: float) -> np.ndarray:
    """Pale yellow tan tiles. Width of the picture: along the platform."""
    img = P.tiles(TILES, TILE, px_m, P.albedo((205, 178, 141), 0.42), P.albedo((92, 82, 70), JOINT_LUM), FLOOR_JOINT, 0.5, 0.015, 92, dirt=0.03)
    h, w = img.shape[:2]
    y, x = np.mgrid[0:h, 0:w] + 0.5
    row = np.minimum((y / px_m / TILE[1]).astype(int), TILES[1] - 1)
    col = np.floor((x / px_m - (row % 2) * 0.5 * TILE[0]) % FLOOR_M / TILE[0]).astype(int) % TILES[0]
    odd = np.random.default_rng(77).random(TILES[::-1])[row, col] < ODD_TILES
    return (img * np.where(odd[..., None], (0.94, 0.89, 0.87), 1.0)).transpose(1, 0, 2)


def panels(px_m: float) -> np.ndarray:
    """Pale panels PANEL_M wide with an open dark joint between. Their green is in the lamps, not in the metal."""
    img = P.concrete((2 * PANEL_M, 2.0), px_m, P.albedo((210, 207, 196), 0.50), 91, patch=0.02, holes=0, grain=0.01)
    x = (np.arange(img.shape[1]) + 0.5) / px_m % PANEL_M / PANEL_M
    shade = np.where(np.minimum(x, 1 - x) * PANEL_M < JOINT_M / 2, 0.06, 1.0)
    return img * shade[None, :, None]


def grooved(img: np.ndarray, px_m: float, every: float, dark: float, share: float = 0.5) -> np.ndarray:
    """img with upright grooves `every` metres apart: `share` of each is darkened to `dark`, with soft edges."""
    x = (np.arange(img.shape[1]) + 0.5) / px_m % every / every
    groove = np.clip((share / 2 - np.abs(x - 0.5)) * every * px_m + 0.5, 0.0, 1.0)
    return img * (1 - (1 - dark) * groove)[None, :, None]


def images() -> dict[str, np.ndarray]:
    slat = P.concrete((2.0, 2.0), 256, P.albedo((188, 182, 172), 0.40), 101, patch=0.04, holes=0, grain=0.01)
    wall = P.concrete((2.0, 2.0), 256, P.albedo((126, 123, 117), 0.22), 102, patch=0.08, holes=20, streaks=0.1)
    out = {
        "floor": floor(200),
        "panels": panels(250),
        "concrete": P.board_formed((3.0, 1.5), 128, P.albedo((129, 122, 110), 0.21), 0.15, 93, vary=0.03),
        "reveal": P.concrete((3.0, 1.5), 128, P.albedo((170, 167, 160), 0.36), 103, patch=0.06, holes=60, streaks=0.08),  # [PHOTO] paler round the windows
        "corrugated": grooved(wall, 256, 2.0 / 26, 0.45),
        "slats": grooved(slat, 256, 0.1, 0.12, 0.22),
        "kerb": P.concrete((3.0, 1.5), 128, P.albedo((118, 118, 108), 0.26), 98, patch=0.06, holes=40, streaks=0.12),  # [CABCAM] under the panels
        "ceiling": P.concrete((2.0, 2.0), 128, P.albedo((171, 163, 147), 0.26), 94, patch=0.06, holes=20, grain=0.02),
        # [PHOTO] the climbs' sides: upright tan bricks, 0.1 by 0.3 m. 2 m square.
        # [PHOTO] "Southbound train at Ashby station, March 2018": the climbs' tiles read (153, 139, 130), a grey tan, not rust
        "wall_tiles": P.tiles((7, 20), (2.0 / 7, 0.10), 256, P.albedo((204, 186, 172), 0.42), P.albedo((92, 82, 70), JOINT_LUM), 0.008, 0.5, 0.03, 99).transpose(1, 0, 2),
        "coping": P.concrete((0.6, 0.15), 512, P.albedo((196, 190, 176), 0.40), 95, patch=0.05, holes=40),
        "tactile": P.tactile(700, P.albedo((235, 200, 60), 0.48), 96),
        "door_tile": P.door_tile(700, P.albedo((60, 60, 62), 0.05), 97),
    }
    return {k: img * AFTER_BAKE.get(k, 1.0) for k, img in out.items()}
