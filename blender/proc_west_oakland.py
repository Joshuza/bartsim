"""Procedural surfaces for West Oakland station and its aerial structure. The
drawing tools are in procedural_textures.py; run `python3 blender/procedural_textures.py west_oakland`.
build_west_oakland.py reads the images from data/stations/west_oakland/tex_proc/.

They replace the photo crops of pipeline/west_oakland_textures.py, which were cut from oblique
Commons photos and stretched flat: the stretch smeared each pixel into a streak, and tiled along
the track the streaks read as wood grain.

[CABCAM] what the 2025 Cab Cam shows at the stop (video 2Kqd at 236.9 s, and 234.5 to 236.0 s on
the approach): precast parapet panels about 3 m long with a joint between each pair, smooth pale
grey-beige concrete; a plain beige deck with sawn control joints across it; 24 in yellow tactile
tiles at the edge. No red band.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procedural_textures as P  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "data" / "stations" / "west_oakland" / "tex_proc"
PANEL_M = 3.0  # [CABCAM] parapet panel length, and the deck's joint spacing; the sweeps repeat at it
DECK_M = 4.0   # the deck's repeat across the platform, about its width

# [CABCAM] medians (sRGB) at the stop, 2Kqd 236.9 s (data/cabcam/frames/stops/east_west_oakland_236.9s.jpg);
# our (right) platform, which is in shade like most of what the sim's sun lights from above
CC = {"deck": (150, 138, 126), "parapet": (148, 144, 133)}
# [ASSUMED] albedo (linear luminance): weathered concrete, ADA safety yellow
ALBEDO = {"parapet": ("parapet", 0.35), "deck": ("deck", 0.30), "column": ("parapet", 0.35),
          "girder": ("parapet", 0.40)}  # [FILM] the 2025 Cab Cam at s -15300 and -14500: girders paler than the platforms' panels
# [CABCAM] calibration through the sim's sun, sky and grade, as at 24th St (proc_24th_mission.GAIN),
# from the cab view at s 19738, fov 72 (11 m short of the Cab Cam's stop: the sim ends the trip at
# 19748.8). The frame is in direct sun and the sim's open air is overcast, like most of the film. Under
# an overcast sky upright faces really are darker beside the deck than in sun, so only the deck
# matches the frame's brightness. The parapet keeps its assumed albedo and takes only the
# frame's hue (the hue of the gain it wanted, at luminance 1); it reads darker than the film, as it should.
GAIN: dict[str, tuple[float, float, float]] = {
    "deck": (0.60, 0.60, 0.60),
    "parapet": (1.0186, 0.9987, 0.9598),
}
FOLLOW = {"column": "parapet", "girder": "parapet"}


def joint(img: np.ndarray, px_m: float, width_m: float, dark: float) -> np.ndarray:
    """Darken an upright joint width_m wide at the image's left edge (and so between repeats),
    antialiased by its pixel coverage."""
    w = img.shape[1]
    x = (np.arange(w) + 0.5) / px_m
    d = np.minimum(x, w / px_m - x)
    cover = np.clip((width_m / 2 - d) * px_m + 0.5, 0, 1)
    return img * (1 - dark * cover)[None, :, None]


def images() -> dict[str, np.ndarray]:
    c = P.palette(CC, ALBEDO, GAIN, FOLLOW)
    px = 256
    parapet = P.concrete((PANEL_M, 1.0), px, c["parapet"], 31, patch=0.08, holes=80, grain=0.02)
    deck = P.concrete((PANEL_M, DECK_M), px, c["deck"], 32, patch=0.06, holes=15, grain=0.03)
    return {
        "parapet": joint(parapet, px, 0.02, 0.45),
        "deck": joint(deck, px, 0.008, 0.35),
        "column": P.concrete((3.0, 3.0), 128, c["column"], 33, patch=0.08, holes=60, streaks=0.1),
        # The aerials' and the AirTrain's own concrete. [FILM] the same frames: smooth faces, no cloudy patches (they read as
        # shine at SFO) and only a faint casting joint across the girder.
        "girder": joint(P.concrete((PANEL_M, 1.0), px, c["girder"], 35, patch=0.025, holes=40, grain=0.015), px, 0.012, 0.14),
        "pier": P.concrete((3.0, 3.0), 128, c["girder"], 36, patch=0.035, holes=40, streaks=0.04),
        # [CABCAM 262.5 s] safety yellow in sun; the shaded calibration above read tan in the sim
        "edge": P.concrete((3.0, 1.5), 128, P.albedo((150, 142, 128), 0.16), 304, patch=0.15, holes=80, streaks=0.35),  # [CABCAM] the platforms' side faces are grimy, about half as bright as their tops
        "tactile": P.tactile(700, P.albedo((224, 186, 96), 0.42), 34),
    }
