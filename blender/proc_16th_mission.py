"""Procedural surfaces for 16th St Mission: the 24th St recipe as it stands, since the two
stations share one design and finish. [CABCAM] 2Kqd at 155.3 s shows the same grey concrete vault and
piers, white bay tiles and red quarry floor as 24th St at 143.5 s. The
bands of coloured tile on its walls are its own (mission_wall_art.py). Run `python3 blender/procedural_textures.py 16th_mission`.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_station_16th_mission as B  # noqa: E402
import mission_wall_art as A  # noqa: E402
import proc_24th_mission as P24  # noqa: E402
import procedural_textures as P  # noqa: E402

OUT = B.LAYOUT.data / "tex_proc"
# [CABCAM] 2Kqd 155.3 s, the lit part of the bay right of the cab: a warm off-white, where 24th St's bays are cream
CC = {**P24.CC, "bay": (214, 208, 190)}
# [PHOTO 2018, 2020, 2026] a redder quarry tile and tan ceiling tiles than 24th St's gains give here, set in the game
# against the photos in scene light: under these lamps the floor read pink and the ceiling white.
# floor: [PHOTO 2017 to 2020] red orange quarry tile, blue under green; it read mauve pink in game (x0.95, x0.8, x0.714)
# ceiling: [PHOTO 2017 to 2020] tan tiles in a dim hall; next to the lamps they read white in game (x0.55)
GAIN = {**P24.GAIN, "floor": (0.459, 0.526, 0.600), "ceiling": (0.246, 0.243, 0.228)}

# [PHOTO] the coloured tiles; sRGB read off the Commons photo "Colored tiles at 16th Street Mission station, December
# 2020" (credited in data/stations/16th_mission/sources.csv)
# The lime greener, as the Cab Cam has it; all of them darker by PAINT, with the white and cream.
# The sky blue, blue and teal are moved 0.45 of the way to their own grey (linear): the grade deepens colour, and at
# full strength they read pure royal blue and teal where the photo's are slate and sky blue
# The lime is yellower and the sky blue stronger again, part of the way to that photo.
COLOURS = {"O": (128, 118, 30), "L": (150, 188, 34), "S": (120, 176, 212), "B": (76, 92, 121), "T": (68, 85, 88)}
PAINT = 0.55


def wall_art(c: dict) -> np.ndarray:
    return P24.paint_walls(A.BANDS_16TH, {"W": P24.plain_tile(c["white"] * P24.CREAM_LIFT, P24.CREAM), **{k: P.linear(COLOURS[k]) * PAINT for k in "OLSBT"}}, np.array(P24.GROUT), 16)


def images() -> dict[str, np.ndarray]:
    # all of them: the kit's materials read an end-wall image even where, as here, no wall uses it
    # (build_station_16th_mission.END_WALLS is empty)
    c = P.palette(CC, P24.ALBEDO, GAIN, P24.FOLLOW)
    return {**P24.images(CC, GAIN), "wall_art": wall_art(c)}
