"""Procedural surfaces for Daly City station. Run `python3 blender/procedural_textures.py
daly_city`; build_station_daly_city.py reads data/stations/daly_city/tex_proc/.

[CABCAM] BART's 2025 Red Line ride (yYVpPqd66FA) at 113.5 s, on the island in the sun: concrete floor
(165, 166, 165), the brick band (161, 136, 132), the warning strip (237, 222, 134), the parapet
(101, 103, 98) in its own shade. The bricks run along the track in running bond.
[PHOTO] Commons "Under the canopy at Daly City station, March 2018" and "Platforms 1 and 2 of Daly
City station - south 20260809": a pale ribbed steel deck under the roof, crossed by dark beams;
board-formed concrete on the stair walls and columns.
[PHOTO] Commons "Daly City station from footbridge, March 2018": the flat roofs' pale covering, laid in wide
strips, with dark stains where water stands.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procedural_textures as P  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "data" / "stations" / "daly_city" / "tex_proc"
BRICK = (0.20, 0.10)  # [ASSUMED] a paver 200 x 100 mm, the long side along the track
RIB_M = 0.20  # [ASSUMED] the steel deck's rib pitch


ROOF_M = 7.65  # two bays of the roof's beams (daly_city_roof.EVERY)


def roof() -> np.ndarray:
    """The roofs' covering: strips about a metre wide along the roof, each a little different, dark stains."""
    px = 64
    img = P.concrete((ROOF_M, ROOF_M), px, P.albedo((176, 176, 172), 0.30), 70, patch=0.05, holes=0, grain=0.02)
    h, w = img.shape[:2]
    across = (np.arange(h) + 0.5) / h * 7  # seven strips
    tone = np.random.default_rng(71).normal(1.0, 0.04, 7)[np.floor(across).astype(int)]
    lap = 1 - 0.30 * np.exp(-((np.minimum(across % 1, 1 - across % 1) * ROOF_M / 7 * px) ** 2) / 1.5)
    wet = np.clip(P.noise(h, w, (0.5 * px, 0.8 * px), 72) - 0.7, 0, 1)
    return img * (tone * lap)[:, None, None] * (1 - 0.30 * wet)[..., None]


def boards() -> np.ndarray:
    """What is printed on the station's boards, one picture for them all: the system map on the left half, four
    adverts (our own, station_posters_drawn.py) on the right."""
    import station_map_drawn
    import station_posters_drawn
    sheet = np.zeros((512, 1024, 3), np.float32)
    sheet[:, :512] = station_map_drawn.system_map(512, 512)
    for k in range(4):  # v runs up, so the first row of adverts lies at the bottom
        y, x = 256 * (1 - k // 2), 512 + 256 * (k % 2)
        sheet[y:y + 256, x:x + 256] = station_posters_drawn.poster(k + 2, 256, 256)
    return np.where(sheet <= 0.04045, sheet / 12.92, ((sheet + 0.055) / 1.055) ** 2.4)


def images() -> dict[str, np.ndarray]:
    ribs = (np.arange(128) + 0.5) / 128 % RIB_M / RIB_M  # rows: across the sweep, so the ribs run along the track
    deck = P.concrete((1.0, 1.0), 128, P.albedo((190, 188, 180), 0.45), 61, patch=0.04, holes=0, grain=0.015)
    return {
        "floor": P.concrete((3.0, 3.0), 128, P.albedo((172, 164, 148), 0.27), 62, patch=0.07, holes=40, grain=0.03),
        "brick": P.tiles((10, 20), BRICK, 256, P.albedo((164, 116, 98), 0.20), P.albedo((150, 145, 140), 0.25),
                         0.008, 0.5, 0.08, 63),
        "ceiling": deck * np.where(ribs < 0.3, 0.7, 1.0)[:, None, None],
        "concrete": P.board_formed((3.0, 1.5), 128, P.albedo((152, 146, 134), 0.30), 0.15, 64),
        "parapet": P.concrete((3.0, 1.5), 128, P.albedo((128, 122, 110), 0.28), 65, patch=0.08, holes=60, streaks=0.1),
        "coping": P.concrete((0.6, 0.15), 512, P.albedo((168, 164, 154), 0.35), 66, patch=0.05, holes=40),
        "edge": P.concrete((3.0, 1.5), 128, P.albedo((150, 142, 128), 0.16), 307, patch=0.15, holes=80, streaks=0.35),  # [CABCAM] the platforms' side faces are grimy, about half as bright as their tops
        "tactile": P.tactile(700, P.albedo((224, 190, 92), 0.42), 67),
        "roof": roof(),
        "boards": boards(),
        "door_tile": P.door_tile(700, P.albedo((70, 70, 72), 0.05), 68),
    }
