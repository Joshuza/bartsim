"""Procedural surfaces for Colma station. Run `python3 blender/procedural_textures.py colma`;
build_station_colma.py reads data/stations/colma/tex_proc/.

[CABCAM] BART's 2025 Red Line ride (yYVpPqd66FA) at 93 to 94 s, on the island in the sun: grey
concrete floor, a pale yellow warning strip, the fluted grey retaining wall right of the track.
[PHOTO] Commons "Colma station facing north, March 2018", "Southbound train at Colma station, March
2018" and "Grass growing on unused platform at Colma station, March 2018": salmon pink columns, pink
paver bands across the floor, white concrete canopies, fluted concrete walls.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procedural_textures as P  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "data" / "stations" / "colma" / "tex_proc"
FLUTE_M = 0.10  # [PHOTO] the wall's flutes, about a hand wide


def images() -> dict[str, np.ndarray]:
    floor = (156, 153, 143)  # [PHOTO] warm pale grey, "Platforms and fare mezzanine" (168, 166, 159); [CABCAM] neutral grey; the frame has the island in blue shade (86, 95, 107)
    strip = (215, 190, 120)  # [CABCAM][PHOTO] a pale, worn yellow
    x = (np.arange(256) + 0.5) / 256 * 1.0 % FLUTE_M / FLUTE_M
    flutes = 0.82 + 0.18 * np.sin(np.pi * x) ** 0.5  # rounded ribs, dark in the grooves
    wall = P.concrete((1.0, 2.0), 256, P.albedo((180, 180, 176), 0.40), 71, patch=0.06, holes=30, streaks=0.15) * flutes[None, :, None]
    x = (np.arange(512) + 0.5) / 512 * 8 % 1  # [CABCAM] red f0188: about eight narrow flutes a metre beside our track
    east = P.concrete((1.0, 2.0), 512, P.albedo((172, 178, 184), 0.215), 79, patch=0.06, holes=10, streaks=0.12) * np.where(x < 0.5, 1.0, 0.62 + 0.2 * (2 * x - 1))[None, :, None]  # ribs and shaded grooves
    raw = P.concrete((3.0, 3.0), 256, P.albedo((119, 117, 111), 0.18), 80, patch=0.05, holes=40, streaks=0.05)  # [PHOTO] smooth and even; stronger patches read as soot
    boards = (np.arange(768) + 0.5) / 768 * 20 % 1  # [PHOTO] "Under the mezzanine": the marks of boards about 15 cm wide
    tone = np.random.default_rng(81).uniform(0.95, 1.04, 20)[np.arange(768) * 20 // 768]
    raw = raw * np.where(boards < 0.05, 0.84, tone)[:, None, None]
    # [PHOTO] "Fare mezzanine", March 2018: slabs of worn grey concrete with thin dark joints, and dark blue-grey tiles, about 10 cm
    slab = P.concrete((3.0, 3.0), 256, P.albedo((132, 130, 120), 0.20), 82, patch=0.12, holes=20, grain=0.02)
    edge = (np.arange(768) + 0.5) / 256
    joint = np.minimum(edge, 3.0 - edge) < 0.008
    slab = slab * np.where(joint[:, None] | joint[None, :], 0.45, 1.0)[..., None]
    return {
        "hall_slab": slab,
        "hall_band": P.tiles((12, 12), (0.1, 0.1), 384, P.albedo((78, 80, 92), 0.075), P.albedo((130, 128, 124), 0.17), 0.006, 0.0, 0.08, 83),
        "raw": raw,
        "east_wall": east,
        "floor": P.concrete((3.0, 3.0), 128, P.albedo(floor, 0.27), 72, patch=0.07, holes=40, grain=0.03),
        "pavers": P.tiles((10, 10), (0.2, 0.2), 256, P.albedo((205, 150, 140), 0.32), P.albedo((170, 160, 150), 0.25), 0.006, 0.0, 0.05, 73),
        "wall": wall,
        "white": P.concrete((3.0, 3.0), 128, P.albedo((215, 213, 205), 0.60), 74, patch=0.05, holes=20, grain=0.015),
        "column": P.concrete((2.0, 2.0), 128, P.albedo((205, 171, 161), 0.44), 75, patch=0.04, holes=0, grain=0.03),
        "coping": P.concrete((0.6, 0.15), 512, P.albedo(floor, 0.33), 76, patch=0.05, holes=40),
        "edge": P.concrete((3.0, 1.5), 128, P.albedo((150, 142, 128), 0.16), 306, patch=0.15, holes=80, streaks=0.35),  # [CABCAM] the platforms' side faces are grimy, about half as bright as their tops
        "tactile": P.tactile(700, P.albedo(strip, 0.50), 77),
        "door_tile": P.door_tile(700, P.albedo((70, 70, 72), 0.05), 78),
    }
