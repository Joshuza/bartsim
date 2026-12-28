"""Procedural surfaces for 12th St and 19th St Oakland (blender/build_station_red_oakland.py). The
drawing tools are in procedural_textures.py; run `python3 blender/procedural_textures.py red_12th`
(or red_19th), which reads proc_red_12th.py / proc_red_19th.py, both thin wrappers round this.

[CABCAM] medians (sRGB) of boxes at each stop, 2025 Cab Cam Red ride, 640 px frames in
data/cabcam/red: 12th St f0594, 19th St f0614 (the boxes are listed in CC_BOXES).
[COMMONS] tile sizes and the brick, as build_station_red_oakland's header lists.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_station_red_oakland as B  # noqa: E402
import procedural_textures as P  # noqa: E402
import oakland_climbs as W  # noqa: E402
import station_map_drawn  # noqa: E402
import station_posters_drawn as ADS  # noqa: E402

# box -> (x0, y0, x1, y1) in the 640 x 360 frame
CC_BOXES = {
    "12th": {"wall": (500, 180, 600, 250), "band": (470, 15, 600, 70), "slats": (240, 58, 300, 72), "floor": (15, 270, 90, 330),
             "tactile": (65, 333, 115, 352), "trackbed": (330, 328, 420, 358), "base": (430, 277, 443, 284), "fascia": (40, 8, 100, 25),
             "enclosure": (230, 135, 255, 165), "coping": (150, 262, 175, 270)},
    "19th": {"wall": (470, 250, 560, 300), "band": (470, 20, 600, 70), "slats": (300, 60, 360, 80), "floor": (15, 270, 90, 330),
             "tactile": (80, 330, 130, 350), "trackbed": (320, 330, 400, 358), "base": (468, 306, 484, 314), "fascia": (60, 5, 110, 20),
             "enclosure": (136, 135, 156, 165)},
}
# The walls' hue is set by eye: their medians, (158, 168, 180) and (205, 197, 187), and fitted gains came out
# lilac in the sim where both frames show plain off-white paint.
CC = {
    "12th": {"wall": (170, 172, 170), "band": (86, 36, 27), "slats": (147, 150, 141), "floor": (192, 188, 164), "tactile": (223, 216, 115),
             "trackbed": (106, 106, 101), "base": (65, 76, 72), "fascia": (22, 8, 5), "enclosure": (92, 45, 37), "coping": (189, 183, 141)},
    # [ASSUMED] the blue tile's hue: the only tile in frame is in shadow and reads neutral (69, 69, 70); Wikipedia calls it blue
    "19th": {"wall": (204, 200, 193), "band": (26, 43, 72), "slats": (145, 132, 114), "floor": (194, 179, 158), "tactile": (204, 174, 100),
             "trackbed": (97, 78, 60), "base": (84, 76, 70), "fascia": (130, 118, 103), "enclosure": (52, 62, 88)},
}
# [ASSUMED] albedo (linear luminance) of each material: white paint, painted panels, stone, safety yellow,
# brick or glazed tile, stained concrete
ALBEDO = {
    "wall": ("wall", 0.55), "base": ("base", 0.10), "band": ("band", 0.20), "louvre": ("slats", 0.60), "beam": ("slats", 0.65),
    "edge_beam": ("fascia", 0.08), "floor": ("floor", 0.40), "floor_joint": ("floor", 0.25), "coping": ("coping", 0.35),
    "tactile": ("tactile", 0.45), "door": ("grey", 0.05), "trackbed": ("trackbed", 0.22), "concrete": ("slats", 0.30),
    "enclosure": ("enclosure", 0.12), "joint": ("grey", 0.05),
}


def edge_albedo(key: str) -> dict:
    """ALBEDO with each station's own values: 19th St's edge beam is pale concrete, 12th St's near black [CABCAM]."""
    if key == "19th":
        # its wall is clean white panels, the brightest thing in both Cab Cam stop frames
        return {**ALBEDO, "edge_beam": ("fascia", 0.60), "base": ("base", 0.10), "wall": ("wall", 0.74)}
    # 12th St's walls are fresher white paint and its brick darker, both matched to the Cab Cam at the southbound stop
    return {**ALBEDO, "edge_beam": ("fascia", 0.01), "base": ("base", 0.20), "wall": ("wall", 0.70), "enclosure": ("enclosure", 0.09)}


FOLLOW = {"beam": "louvre", "floor_joint": "floor", "coping": "floor", "door": "tactile", "concrete": "louvre", "joint": "floor"}


def louvre(px_m: float, colour: np.ndarray, gap: np.ndarray, seed: int) -> np.ndarray:
    """[CABCAM f0593, f0613] slats along the track: 8 of 0.15 m in a 1.2 m repeat across it, a dark gap of
    0.04 m between them, each slat lit a little brighter on one edge."""
    n = round(1.2 * px_m)
    x = (np.arange(n * P.SS) + 0.5) / (P.SS * px_m) % 0.15
    profile = np.where(x < 0.04, 0.0, 1.0 + 0.08 * (x - 0.04) / 0.11)
    row = profile.reshape(n, P.SS).mean(1)
    row = row[:, None, None]  # the image runs along the track, so the slats lie across its height
    img = np.repeat(np.where(row > 0.5, colour * row, gap * (1 - row) + colour * row), n, 1)
    return img * (1 + 0.03 * P.mottle(n, n, px_m, seed))[..., None]


# [COMMONS] the bricks of one pier, sorted into four shades: the share of each, and its red, green and blue against the wall's mean.
# 12th St "Platform stairs", April 2021: most are dark red brown, one in seven is bright orange. 19th St "Stairs", January 2020:
# slate, two blues and nearly black
BRICK_SHADES = {
    "12th": ((0.33, (0.70, 0.90, 1.10)), (0.30, (0.55, 0.62, 0.80)), (0.23, (1.25, 1.15, 1.05)), (0.14, (1.85, 1.50, 0.95))),
    "19th": ((0.40, (0.98, 0.88, 0.75)), (0.29, (1.07, 1.16, 1.25)), (0.16, (0.57, 0.48, 0.41)), (0.15, (1.38, 1.66, 1.87))),
}


# The long wall beside that pier is more even than the pier, so a brick leaves the mean by this part of its shade. At 19th St the
# photos show light and dark bricks clearly apart on the long walls too.
SPREAD = {"12th": 0.5, "19th": 0.8}
PANEL_M = 2.44  # the white wall's panels, as long as the band's over them: at 19th St the joints run on from one to the other


def bricks(colour: np.ndarray, joint: np.ndarray, shades: tuple, seed: int, spread: float = 0.5) -> np.ndarray:
    """Running bond with each brick in one of the shades, dark joints about 3/8 in wide, and a little of its own besides."""
    white = np.ones(3)
    cols, rows = W.BRICK_GRID
    mask = P.tiles((cols, rows), W.BRICK, 512, white, np.zeros(3), 0.009, 0.5, 0.0, seed, dirt=0.0)[..., :1].clip(0, 1)
    h, w = mask.shape[:2]
    pick = np.random.default_rng(seed).choice(len(shades), (rows, cols), p=[share for share, _ in shades])
    row = np.arange(h) * rows // h
    col = (np.arange(w)[None, :] / w * cols - (row[:, None] % 2) * 0.5) % cols
    face = (1 + spread * (np.array([tint for _, tint in shades]) - 1))[pick[row[:, None], col.astype(int)]] * colour
    own = P.tiles((cols, rows), W.BRICK, 512, white, white, 0.0, 0.5, 0.10, seed + 1, dirt=0.05)
    return (face * mask + joint * (1 - mask)) * own


def panelled_wall(colour: np.ndarray) -> np.ndarray:
    """[COMMONS November 2025] one clean white panel with a hairline joint at its ends: specks, no runs of dirt."""
    img = P.concrete((PANEL_M, 3.0), 256, colour, 1, patch=0.015, holes=40)
    img[:, [0, -1]] *= 0.3
    return img


def cases() -> np.ndarray:
    """[DRAWN] what the map cases and the columns' screens show: the system map, then two tall posters."""
    wide, high, first, each = W.CASE_PX
    return np.hstack([station_map_drawn.system_map(first, high), *(ADS.poster(k, each, high) for k in (2, 6))])


def images(key: str, gain: dict, paint: dict | None = None) -> dict[str, np.ndarray]:
    """gain: a station's calibration over ALBEDO; paint: linear colours that replace those outright."""
    c = P.palette(CC[key], edge_albedo(key), gain, FOLLOW) | {k: np.array(v) for k, v in (paint or {}).items()}
    concrete, tiles = P.concrete, P.tiles
    out = {
        "wall": panelled_wall(c["wall"]) if key == "19th" else concrete((4.0, 3.0), 256, c["wall"], 1, patch=0.015, holes=40, streaks=0.03),
        "base": concrete((4.0, 1.0), 256, c["base"], 2, patch=0.12, holes=40, streaks=0.15),
        # [COMMONS May 2024] painted panels, about 8 ft wide, the band's full height
        "band": tiles((1, 1), (2.44, 1.69), 200, c["band"], c["band"] * 0.55, 0.012, 0.0, 0.0, 3, dirt=0.06),
        "louvre": louvre(400, c["louvre"], c["louvre"] * 0.05, 4),
        "beam": concrete((1.0, 1.0), 256, c["beam"], 5, patch=0.03, holes=20),
        "edge_beam": concrete((3.0, 1.0), 200, c["edge_beam"], 6, patch=0.05, holes=30),
        "floor": tiles((4, 2), B.FLOOR_TILE, 512, c["floor"], c["floor_joint"], 0.004, 0.0, 0.03, 7, dirt=0.05),
        "coping": concrete((0.6, 0.15), 512, c["coping"], 8, patch=0.05, holes=50),
        "tactile": P.tactile(700, c["tactile"], 9),
        "door_tile": P.door_tile(700, c["door"], 10),
        "concrete": concrete((3.0, 3.0), 1024 / 3, c["concrete"], 11, patch=0.08, holes=120, streaks=0.1),
        "ads": P.linear(np.vstack([ADS.row(2 * k, 2, 1024, B.AD_PX) for k in range(B.AD_SLOTS)]) * 255),
        "cases": P.linear(cases() * 255),
        "trackbed": concrete((2.0, 2.0), 256, c["trackbed"], 12, patch=0.10, holes=50, grain=0.05),
    }
    out["enclosure"] = bricks(c["enclosure"], c["joint"], BRICK_SHADES[key], 14, SPREAD[key])
    return out
