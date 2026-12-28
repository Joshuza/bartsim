"""Procedural surfaces for Richmond station. Run `python3 blender/procedural_textures.py richmond`;
build_station_richmond.py reads data/stations/richmond/tex_proc/.

[CABCAM] BART's 2025 Red Line ride (yYVpPqd66FA) stopped at 451 to 453 s: the open island in pale
beige-grey concrete (about RGB 181 168 158 in the sun at 451 s; the line audit's grade=0 check reads
it as concrete, not pavers),
the yellow strip, the canopy's cream ceiling between orange beams behind.
[PHOTO] Commons "Amtrak and BART trains at Richmond.jpg" and "Platform of Richmond BART station 202511
01.jpg": the island paved in salmon concrete pavers about 30 by 15 cm in running bond; "Under the canopy
at Richmond station, April 2018.JPG": square concrete columns, a white ceiling of smooth boards across
the platform and ribbed metal along it; terracotta tiles at the roof's south end, dark red slabs after them.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procedural_textures as P  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "data" / "stations" / "richmond" / "tex_proc"
BOARD_M, RIB_M, JOINT_M = 0.40, 0.125, 0.012  # [PHOTO] the ceiling's boards and ribs, the floors' joints


def striped(seed: int, every: float, wide: float, dark: float, across: bool) -> np.ndarray:
    """A white 2 m sheet with a darker line `wide` at every `every` metres, across the platform or along it."""
    img = P.concrete((2.0, 2.0), 128, P.albedo((222, 221, 217), 0.78), seed, patch=0.04, holes=0, grain=0.01)
    at = (np.arange(img.shape[0]) + 0.5) / 128 % every
    line = np.where(at < wide, dark, 1.0)
    return img * (line[None, :, None] if across else line[:, None, None])


def jointed(size: float, colour: np.ndarray, seed: int, **kind: float) -> np.ndarray:
    """One concrete slab of size by size metres with its joints on two sides."""
    img = P.concrete((size, size), 128, colour, seed, **kind)
    img[:round(JOINT_M * 128) + 1] *= 0.45
    img[:, :round(JOINT_M * 128) + 1] *= 0.45
    return img


def advert() -> np.ndarray:
    """[DRAWN] eight different posters for the shelters' cases, from station_posters_drawn.py, in place of one invented
    picture shown in every case."""
    import advert_atlas as A
    import station_posters_drawn as D
    w, h, cols, rows = A.RICHMOND
    atlas = np.zeros((A.HIGH, A.WIDE, 3))
    for n in range(cols * rows):
        x, y = A.slot(n, A.RICHMOND)
        atlas[y:y + h, x:x + w] = D.poster(n + 3, w, h)
    return P.linear(atlas * 255)


def system_map() -> np.ndarray:
    """[DRAWN] the BART system map in the rooms' map cases (station_map_drawn.py)."""
    import station_map_drawn
    return P.linear(station_map_drawn.system_map(512, 448) * 255)


def images() -> dict[str, np.ndarray]:
    return {
        "floor": jointed(4.0, P.albedo((181, 168, 158), 0.22), 101, patch=0.08, holes=30, grain=0.02),
        "slabs": jointed(2.0, P.albedo((178, 146, 128), 0.15), 109, patch=0.08, holes=10, grain=0.02),
        "strip_panel": jointed(1.3, P.albedo((214, 200, 172), 0.55), 113, patch=0.10, holes=0, grain=0.02),  # [PHOTO] cream panels inside the raised glass strip
        "tiles": P.tiles((10, 10), (0.20, 0.20), 256, P.albedo((178, 134, 104), 0.17), P.albedo((96, 80, 68), 0.06), 0.010, 0.5, 0.06, 110),
        # [CABCAM] red south, Richmond stop t000.5 and t003.5: from the south room to the roof the island is laid in salmon pavers
        # in running bond, long side along the track ([PHOTO] about 30 by 15 cm; here 2 m / 6 by 2 m / 12 so the picture repeats). Film
        # median (linear) 0.202 0.147 0.112, green to red 0.71, blue to red 0.56; 0.84 of the bare concrete's luminance past the room
        "pavers": P.tiles((6, 12), (2.0 / 6, 2.0 / 12), 256, P.albedo((125, 107, 95), 0.185), P.albedo((96, 80, 68), 0.07), 0.008, 0.5, 0.06, 117),
        "advert": advert(),
        "map": system_map(),
        # [YOUTUBE] IQp4yhdicoY still 030: the hall's walls and columns, polished dark brown granite
        "granite": P.granite((1.0, 1.0), 256, P.albedo((92, 66, 58), 0.075), 131),
        "room": P.concrete((3.0, 3.0), 128, P.albedo((206, 200, 186), 0.40), 111, patch=0.05, holes=10, grain=0.01),
        "concrete": P.concrete((3.0, 3.0), 128, P.albedo((176, 172, 164), 0.32), 102, patch=0.06, holes=60, grain=0.02),
        "ceiling": striped(104, BOARD_M, 0.010, 0.75, True),
        "ceiling_rib": striped(112, RIB_M, 0.045, 0.68, False),
        # [PHOTO] the hall's buff tiles, about 8 by 4 inches, with dark joints (Wikimedia Commons, Richmond station fare gates)
        "hall_floor": P.tiles((10, 20), (0.20, 0.10), 128, P.albedo((203, 163, 118), 0.30), P.albedo((92, 80, 70), 0.10), 0.008, 0.5, 0.06, 108),
        "coping": P.concrete((0.6, 0.15), 512, P.albedo((206, 198, 184), 0.42), 105, patch=0.05, holes=40),
        "edge": P.concrete((3.0, 1.5), 128, P.albedo((150, 142, 128), 0.16), 302, patch=0.15, holes=80, streaks=0.35),  # [CABCAM] the platforms' side faces are grimy, about half as bright as their tops
        "tactile": P.tactile(700, P.albedo((224, 186, 96), 0.42), 106),
        "door_tile": P.door_tile(700, P.albedo((60, 60, 62), 0.05), 107),
    }
