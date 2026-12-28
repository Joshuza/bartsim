"""Procedural surfaces for Millbrae station. Run `python3 blender/procedural_textures.py
millbrae`; build_station_millbrae.py reads data/stations/millbrae/tex_proc/.

[CABCAM] BART's 2025 Red Line ride (yYVpPqd66FA) at 1 to 2 s: a pale concrete platform, the bright
yellow strip, pale sea green panelled walls with windows under a white canopy.
[PHOTO] Commons "Millbrae station BART platform January 2026.jpg" and "Milbrae BART platforms, August
2016.jpg": light grey concrete platforms with sawn joints, ballasted Caltrain track beside.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procedural_textures as P  # noqa: E402
import proc_el_cerrito as E  # noqa: E402  (its drawn "Public Schedules" and "BART System Map" panels)

OUT = Path(__file__).resolve().parent.parent / "data" / "stations" / "millbrae" / "tex_proc"
JOINT_M = 3.0  # [PHOTO] the sawn joints across the platform
FORM_M = 1.22  # a 4 by 8 ft plywood sheet
PANEL_M = 1.2  # [CABCAM] the wall panels


def joints(img: np.ndarray, px_m: float, every_m: float, dark: float, upright: bool = True) -> np.ndarray:
    n = img.shape[1] if upright else img.shape[0]
    x = (np.arange(n) + 0.5) / px_m % every_m
    line = np.where(np.minimum(x, every_m - x) < 0.006, 1 - dark, 1.0)
    return img * (line[None, :, None] if upright else line[:, None, None])


def ribs(img: np.ndarray, count: int) -> np.ndarray:
    """Fine ribs along the image's width, `count` of them in its height, dark in the grooves."""
    y = (np.arange(img.shape[0]) + 0.5) / img.shape[0] * count % 1
    return img * (0.80 + 0.26 * np.sin(np.pi * y) ** 0.5)[:, None, None]


def images() -> dict[str, np.ndarray]:
    floor = P.concrete((JOINT_M, JOINT_M), 128, P.albedo((188, 186, 178), 0.34), 71, patch=0.06, holes=20, grain=0.03)
    green = P.concrete((2 * PANEL_M, 2.0), 128, P.albedo((158, 190, 180), 0.42), 72, patch=0.03, holes=0, grain=0.01)
    ballast = P.granite((2.0, 2.0), 128, P.albedo((120, 116, 108), 0.12), 73)
    return {
        "floor": joints(floor, 128, JOINT_M, 0.35),
        "green": joints(green, 128, PANEL_M, 0.45),
        "concrete": P.concrete((3.0, 3.0), 128, P.albedo((176, 174, 166), 0.32), 74, patch=0.07, holes=50, streaks=0.1),
        # [PHOTO] the terminal slab's underside: fine ribs along the tracks, about 5 cm apart, and thin lines between the forms' panels
        "soffit": ribs(joints(joints(P.concrete((2 * FORM_M, FORM_M), 256, P.albedo((174, 177, 178), 0.34), 79, patch=0.02, holes=4, grain=0.012), 256, 2 * FORM_M, 0.4), 256, FORM_M, 0.4, upright=False), 24),
        "ceiling": P.concrete((2.0, 2.0), 128, P.albedo((226, 224, 216), 0.60), 75, patch=0.03, holes=0, grain=0.01),
        "coping": P.concrete((0.6, 0.15), 512, P.albedo((200, 198, 190), 0.40), 76, patch=0.05, holes=40),
        "edge": P.concrete((3.0, 1.5), 128, P.albedo((150, 142, 128), 0.16), 303, patch=0.15, holes=80, streaks=0.35),  # [CABCAM] the platforms' side faces are grimy, about half as bright as their tops
        "tactile": P.tactile(700, P.albedo((224, 186, 96), 0.42), 77),
        "door_tile": P.door_tile(700, P.albedo((70, 70, 72), 0.05), 78),
        "ballast": ballast,
        "map": E.system_map(),  # [PHOTO] Evan0512 2026, Platform 3 north: a case of notices and the system map on the slate wall
    }
