"""Procedural surfaces for the 19th St Oakland station: proc_red_oakland.py holds the recipe, PAINT this station's colours."""
from __future__ import annotations

import proc_red_oakland as R
import build_station_red_oakland as B

OUT = B.LAYOUTS["19th"].data / "tex_proc"
# How much red, green and blue light each surface gives back (linear, 0 to 1). [CABCAM f0614] fitted together with the lamps in
# scene light: the first set was fitted under lamps twice too strong and had a concrete beam
# that gave back 99 % of its light and a yellow strip that was nearly grey. The floor and the glazed brick were set again against
# the rider photos of 2018 to 2024: pale grey stone, deep cobalt tile.
PAINT: dict[str, tuple[float, float, float]] = {
    "wall": (0.80, 0.77, 0.75),
    "band": (0.075, 0.125, 0.22),
    "louvre": (0.86, 0.86, 0.88),  # [PHOTO 2018 to 2024] white slats; the model read them dark brown grey
    "beam": (0.60, 0.57, 0.54),
    "edge_beam": (0.05, 0.047, 0.043),
    "base": (0.17, 0.165, 0.14),
    "floor": (0.34, 0.32, 0.30),
    "floor_joint": (0.19, 0.18, 0.17),
    "coping": (0.30, 0.27, 0.24),
    "tactile": (0.27, 0.18, 0.06),
    "trackbed": (0.14, 0.11, 0.09),
    # [COMMONS 2017 to 2025, seven photos] dark slate navy: the brick's blue is 1.3 to 3.8 times its red there. The film's grade
    # widens that, so the paint has 1.9 times, which shows as 3.4 in the game; the cobalt before it showed as 12.
    "enclosure": (0.060, 0.074, 0.115),
    "joint": (0.022, 0.023, 0.026),
}


def images() -> dict:
    return R.images("19th", {}, PAINT)
