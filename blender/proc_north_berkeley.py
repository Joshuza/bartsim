"""Procedural surfaces for North Berkeley station. Run `python3 blender/procedural_textures.py
north_berkeley`; build_station_north_berkeley.py reads data/stations/north_berkeley/tex_proc/.

[CABCAM] BART's 2025 Red Line ride (yYVpPqd66FA) stopped at 391 to 392 s: glossy red-brown tiles on
the island (about RGB 119 86 62 at 391 s, browner than terracotta), pale grey upright panels on
the wall right of our track, the yellow strip.
[PHOTO] Commons "North Berkeley BART station 2016 1.jpg", "North Berkeley BART station platform January
2026.jpg" and "Platform elevator at North Berkeley station, April 2018.JPG": red quarry tiles about 20
by 10 cm in running bond, the wall in panels about 1.2 m wide, the cream ceiling.
[YOUTUBE] "BART: Fleet of the Future and Legacy Trains at North Berkeley + New Real-Time Station Displays" (OdRCbAlknHc),
stills in data/reference/stations/north_berkeley/youtube/frames: the wall panels mid grey with fine upright
ribs, dark joints and grime runs; the louvres across the island quilted in rows of pillowed squares; the stair well in a fine
teal glass mosaic; backlit advert cases, two posters each in a black frame, on the walls between the pilasters.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procedural_textures as P  # noqa: E402
import station_map_drawn  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "data" / "stations" / "north_berkeley" / "tex_proc"
PANEL_M = 1.2  # [PHOTO] the wall panels' width


RIB_M = 0.075  # [YOUTUBE] OdRCbAlknHc stills 012 and 031: the fine upright ribs on each panel, [ASSUMED] pitch


def panels(px_m: float) -> np.ndarray:
    """Mid grey panels PANEL_M wide in four upright slats each [CABCAM], finely ribbed, with a dark joint between panels
    and grime run down from the top."""
    img = P.concrete((2 * PANEL_M, 2.0), px_m, P.albedo((212, 207, 197), 0.48), 111, patch=0.05, holes=0, streaks=0.08, grain=0.008)
    x = (np.arange(img.shape[1]) + 0.5) / px_m % PANEL_M
    slat, rib = x % (PANEL_M / 4), x % RIB_M / RIB_M
    shade = np.where(np.minimum(slat, PANEL_M / 4 - slat) < 0.006, 0.62, 1.0) * np.where(np.minimum(x, PANEL_M - x) < 0.012, 0.45, 1.0)
    shade = shade * (0.93 + 0.09 * np.sin(np.pi * rib) ** 2)  # each rib lit on its crown, a little shade in the groove
    return img * shade[None, :, None]


SHEET_M, PANEL_HIGH = 1.08, 0.36  # [PHOTO] January 2026: a pressed sheet holds three panels (north_berkeley_ceiling.PANELS_ACROSS)


def cushions(px_m: float) -> np.ndarray:
    """[PHOTO] January 2026 and 2016 2: one pressed sheet of the ceiling beams, three panels, with a dark joint at its ends. The hollows and
    the ridges are modelled and lit (north_berkeley_ceiling.py); this adds the paint, the bright ridges and the shade that gathers toward
    the foot."""
    w, h = round(SHEET_M * px_m), round(PANEL_HIGH * px_m)
    y, x = np.mgrid[0:h, 0:w] + 0.5
    down, along = y / h, x / w * 3
    shade = np.interp(down, (0, 0.12, 0.38, 0.62, 0.86, 1), (0.92, 1.0, 0.92, 0.60, 0.34, 0.46))
    side = (along + 0.5) % 1 - 0.5  # from the nearest ridge, in panels
    leaf = 0.062 * np.sin(np.pi * np.clip(down, 0, 1)) ** 0.8 + 0.004  # a ridge is widest at mid height
    beside = np.exp(-(np.clip(np.abs(side) - leaf, 0, None) / 0.05) ** 2)
    shade = shade * (1 - 0.16 * beside)  # the metal darkens where it turns up into the ridge
    ridge = np.clip((leaf - np.abs(side)) / 0.010 + 0.5, 0, 1)
    shade = shade * (1 - ridge) + ridge * np.where(side < 0, 1.12, 0.80) * (1 - 0.18 * down)
    end = np.minimum(along, 3 - along) / 3 * SHEET_M
    shade = np.where(end < 0.0022, 0.30, shade)
    base = P.concrete((SHEET_M, PANEL_HIGH), px_m, P.albedo((236, 230, 216), 0.70), 120, patch=0.003, holes=0, grain=0.001)
    return base[:h, :w] * shade[..., None]


def beam_foot(px_m: float) -> np.ndarray:
    """[PHOTO] January 2026: the smooth foot of a beam, cream enamel, with one fine dark joint a picture."""
    img = P.concrete((1.8, 0.45), px_m, P.albedo((236, 230, 216), 0.66), 130, patch=0.003, holes=0, grain=0.001)
    x = (np.arange(img.shape[1]) + 0.5) / px_m
    return img * np.where(np.minimum(x, 1.8 - x) < 0.0025, 0.35, 1.0)[None, :, None]


def brushed(px_m: float) -> np.ndarray:
    """[PHOTO] 2016 3: stainless panels with fine upright brush marks and a thin joint every metre."""
    h = w = round(px_m)
    rng = np.random.default_rng(127)
    marks = 1 + 0.05 * rng.standard_normal((1, w)) + 0.015 * rng.standard_normal((h, w))
    cloud = 1 + 0.05 * P.mottle(h, w, px_m, 128)
    x = (np.arange(w) + 0.5) / px_m
    joint = np.where(np.minimum(x, 1 - x) < 0.003, 0.45, 1.0)
    return (P.albedo((206, 205, 201), 0.56) * (marks * cloud * joint[None])[..., None])


def enclosure(px_m: float) -> np.ndarray:
    """[PHOTO] Platform elevator April 2018, 2016 1: the pier, the elevator and the end rooms are plain smooth white paint."""
    return P.concrete((2.0, 2.0), px_m, P.albedo((238, 237, 232), 0.80), 121, patch=0.012, holes=0, streaks=0.012, grain=0.003)


def adverts() -> np.ndarray:
    """[DRAWN] the backlit cases' posters, two to a case, from station_posters_drawn.py: no photo pixels."""
    import advert_atlas as A
    import station_posters_drawn as D
    w, h, cols, rows = A.NORTH_BERKELEY
    atlas = np.zeros((A.HIGH, A.WIDE, 3))
    for n in range(cols * rows):
        x, y = A.slot(n, A.NORTH_BERKELEY)
        atlas[y:y + h, x:x + w] = D.row(2 * n + n // 8, 2, w, h)
    return np.where(atlas <= 0.04045, atlas / 12.92, ((atlas + 0.055) / 1.055) ** 2.4)  # sRGB to the linear values P.save takes


# The floor and panels are duller here than in the photos: the game's film look adds contrast and colour of
# its own, and with the photos' values the floor came out orange and the walls white. The tiles are
# nearly all one red, as in the photos.
def map_case() -> np.ndarray:
    """The system map at the shape of the sheet by the emergency exit, 76 by 85 cm."""
    return P.linear(station_map_drawn.system_map(512, 572) * 255)


def images() -> dict[str, np.ndarray]:
    return {
        # [PHOTO] 2016 3: beside the 61 cm tactile tiles a brick is 20 by 10 cm with its long side across the platform, in dark joints about 1 cm
        # wide. The colour is fitted in the game, brick against white pier, to the April 2018 photo and three walk-through videos: the
        # film look makes reds stronger, so the brick is much duller here than on screen. The joints hardly show from standing height.
        "floor": np.swapaxes(P.tiles((10, 20), (0.20, 0.10), 256, np.array((0.142, 0.08, 0.072)), np.array((0.07, 0.0487, 0.0438)), 0.0085, 0.5, 0.06, 112), 0, 1),
        "panels": panels(128),
        "brushed": brushed(256),
        "map_case": map_case(),
        "concrete": P.concrete((3.0, 3.0), 128, P.albedo((150, 148, 142), 0.25), 113, patch=0.06, holes=60, grain=0.02),
        # [PHOTO] January 2026: tan metal tiles about 36 cm square in fine dark joints, hardly two alike
        "ceiling": P.tiles((4, 4), (0.36, 0.36), 640, P.albedo((222, 210, 199), 0.55), P.albedo((110, 100, 92), 0.16), 0.004, 0.0, 0.03, 114, dirt=0.004),
        # [PHOTO] Central stairs, March 2018; [YOUTUBE] still 014: a glass mosaic of tiles about 2.5 cm, each its own teal
        "teal": P.tiles((40, 40), (0.025, 0.025), 512, P.albedo((98, 152, 152), 0.30), P.albedo((150, 160, 150), 0.3), 0.002, 0.0, 0.14, 118, dirt=0.06),
        "louvre": cushions(950),
        "beam_foot": beam_foot(512),
        "enclosure": enclosure(128),
        "hall_wall": P.concrete((2.0, 2.0), 128, P.albedo((222, 221, 217), 0.75), 129, patch=0.06, holes=20, streaks=0.05, grain=0.012),
        "plaster": P.concrete((2.0, 2.0), 128, P.albedo((222, 222, 216), 0.62), 122, patch=0.04, holes=0, streaks=0.05, grain=0.008),
        "board": P.board_formed((1.0, 1.0), 256, P.albedo((150, 146, 138), 0.22), 0.15, 123),  # [PHOTO] the flights' concrete sides
        "worn": P.concrete((1.0, 1.0), 256, P.albedo((120, 108, 96), 0.12), 124, patch=0.10, holes=60, grain=0.04),
        "stone": P.granite((1.0, 1.0), 256, P.albedo((170, 166, 156), 0.30), 125),  # [YOUTUBE] still 008: the round stone benches
        "pilaster": P.concrete((1.0, 2.0), 128, np.array([0.17, 0.07, 0.052]), 126, patch=0.06, holes=0, streaks=0.08, grain=0.01),
        "ads": adverts(),
        "coping": P.concrete((0.6, 0.15), 512, P.albedo((200, 194, 180), 0.40), 115, patch=0.05, holes=40),
        "tactile": P.tactile(700, P.albedo((235, 200, 60), 0.48), 116),
        "door_tile": P.door_tile(700, P.albedo((60, 60, 62), 0.05), 117),
    }
