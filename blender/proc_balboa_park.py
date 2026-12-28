"""Procedural surfaces for Balboa Park. The drawing tools are
in procedural_textures.py; run `python3 blender/procedural_textures.py balboa_park`. The builder
reads data/stations/balboa_park/tex_proc/ for these surfaces; signs and adverts still come from
balboa_park_textures.py.

They replace the delit photo crop of the board-formed wall, the shared tactile and door tile
crops, and the photo-sampled colours of the drawn pavers and stone floor.

[CABCAM] the 2025 Cab Cam stopped at Balboa Park (video 2Kqd at 112.0 s,
data/cabcam/frames/stops/east_balboa_park_112.0s.jpg): pale board-formed concrete on the
trackway wall (warm grey in the 2025 Red Line ride, red f0270 and red_south f0588) and the deck; red-brown brick pavers on the open half of the platform; the yellow
tactile strip. Layouts as before: 8 x 4 in pavers in running bond, long side across the track
[GUESS, the standard paver]; 2 ft marble slabs under the deck [PHOTO October 2026].
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_station_balboa_park as B  # noqa: E402
import procedural_textures as P  # noqa: E402
from proc_market_street import marble_slabs  # noqa: E402

OUT = B.DATA / "tex_proc"
IN = P.IN

# [CABCAM] medians (sRGB) at the stop, boxes on the sheet
CC = {"wall": (146, 142, 133), "pavers": (172, 120, 98), "tactile": (186, 160, 62)}
# [ASSUMED] albedo (linear luminance): weathered concrete, red brick, safety yellow
ALBEDO = {"wall": ("wall", 0.35), "pavers": ("pavers", 0.25), "paver_joint": ("grey", 0.15), "tactile": ("tactile", 0.45),
          "door": ("grey", 0.05)}
# [CABCAM] calibration through the bake, the sky light and the grade, as at 24th St
# (proc_24th_mission.GAIN), from the cab view at s 493 (the Cab Cam's stop is 493.2), fov 72.
# The sim's own daylight lights this open half (see build_station_balboa_park.SKY_BAKE), so the gains
# carry the brightness too, each channel between 0.3 and 1.6.
GAIN: dict[str, tuple[float, float, float]] = {
    "wall": (0.95, 0.95, 1.0),  # by eye against red f0270 and red_south f0561: 0.75 read dark, 1.35 cream under the lamps
    "pavers": (0.92, 1.10, 1.30),  # [CABCAM] red f0270: sunlit tile (195, 153, 128); (0.80, 0.78, 0.76) came out orange, (123, 81, 59) in shade
    "tactile": (0.75, 0.75, 0.75),
}
FOLLOW = {"paver_joint": "pavers", "door": "tactile"}


# [PHOTO March 2018, October 2026] deep red-brown upstairs, by eye in the game under the skylights: the platform's own bricks came out pale orange there
HALL_BRICK = np.array((0.24, 0.22, 0.22))


def hall_pavers(pavers: np.ndarray, band: np.ndarray) -> np.ndarray:
    """[PHOTO September 2017, March 2018] The concourse floor: the platform's bricks with a pale concrete band across every
    B.BAND_EVERY pictures of them. The image's x runs along the track."""
    floor = np.concatenate([pavers] * B.BAND_EVERY, axis=1)
    wide = round(B.BAND_WIDE / B.PAVER_TILE[0] * pavers.shape[1])
    grain = floor[:, :wide].mean(2, keepdims=True)
    floor[:, :wide] = band * (0.9 + 0.1 * grain / grain.mean())
    floor[:, [0, wide - 1]] *= 0.5  # the joints along its edges
    return floor


def images() -> dict[str, np.ndarray]:
    c = P.palette(CC, ALBEDO, GAIN, FOLLOW)
    # pavers: drawn with rows across the image, then turned so the image's x runs along the track
    pavers = P.tiles((4, 8), (8 * IN, 4 * IN), 400, c["pavers"], c["paver_joint"], 0.004, 0.5, 0.06, 61, dirt=0.08)
    pavers = np.transpose(pavers, (1, 0, 2))
    return {
        "concrete": P.board_formed(B.CONCRETE_TILE, 480, c["wall"], 0.15, 62, vary=0.02),
        # [PHOTO September 2017, March 2018] the mezzanine's low wall: the same boards, pale beige
        "panel": P.board_formed(B.CONCRETE_TILE, 480, c["wall"] * np.array((1.50, 1.32, 1.22)), 0.10, 67, vary=0.02),
        # [PHOTO 2019, 2023, 2026] greyer and darker than the wall, set in scene light against the photos
        "cast": P.concrete(B.CAST_TILE, 256, c["wall"] * 1.05 * np.array((0.6, 0.62, 0.66)), 66, patch=0.10, holes=60, streaks=0.12),
        "pavers": pavers,
        "hall_pavers": hall_pavers(pavers * HALL_BRICK, 0.6 * P.linear((176, 168, 152))),
        # [PHOTO October 2026] grey white marble with grey veins in 2 ft slabs, polished; two by two of
        # marble_slabs' four-slab repeat fill the old picture's 4 x 4 tiles
        "stone": np.tile(marble_slabs(48 * IN, P.linear((150, 148, 144)), 71, veins=0.6, px=256), (2, 2, 1)),
        "tactile": P.tactile(700, c["tactile"], 64),
        "door_tile": P.door_tile(700, c["door"], 65, B.DOOR_TILE),
    }
