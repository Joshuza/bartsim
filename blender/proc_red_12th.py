"""Procedural surfaces for the 12th St Oakland station: proc_red_oakland.py holds the recipe, PAINT this station's colours."""
from __future__ import annotations

import proc_red_oakland as R
import build_station_red_oakland as B

OUT = B.LAYOUTS["12th"].data / "tex_proc"
# How much red, green and blue light each surface gives back (linear, 0 to 1). [CABCAM f0594] fitted together with the lamps in
# scene light: the first set was fitted under lamps that were twice too strong. The band, slats and
# brick were set again in scene light against the rider photos of 2017 to 2025: orange red enamel, warm grey slats,
# darker brick.
PAINT: dict[str, tuple[float, float, float]] = {
    "wall": (0.74, 0.80, 0.88),
    "band": (0.62, 0.25, 0.18),
    "louvre": (0.64, 0.61, 0.62),  # [PHOTO] the track ceiling slats a warm light grey (152, 141, 122 on screen)
    "beam": (0.42, 0.43, 0.42),
    "edge_beam": (0.025, 0.022, 0.016),
    "base": (0.06, 0.075, 0.075),
    "floor": (0.33, 0.315, 0.27),
    "floor_joint": (0.16, 0.15, 0.13),
    "coping": (0.28, 0.27, 0.22),
    "tactile": (0.40, 0.34, 0.07),
    "trackbed": (0.16, 0.17, 0.14),
    "enclosure": (0.10, 0.040, 0.032),
}


def images() -> dict:
    return R.images("12th", {}, PAINT)
