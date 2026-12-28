"""Procedural surfaces for Glen Park. The drawing tools are in
procedural_textures.py; run `python3 blender/procedural_textures.py glen_park`. The builder reads
data/stations/glen_park/tex_proc/ for these surfaces; the beams' paint atlas, signs, adverts and
metal strips still come from glen_park_textures.py (all drawn, apart from the posters).

They replace photo and film crops: the slate cut in small patches from one photo and stretched to
fill each block read as wood grain; the marble and granite were photo crops, the
tactile strip and door tile Montgomery St's, the walls past the platform end the film's stopped
frame.

[CABCAM] the 2025 Cab Cam stopped at Glen Park (video 2Kqd at 125.5 s,
data/cabcam/frames/2Kqd_125.5_stop.png): rough cleft slate in big blocks, one across each
pilaster bay and 0.5 to 0.9 m high, in tones from buff grey to near black, uplit from the plinth;
pale smooth concrete pilasters between; a pale marble floor; white granite columns. [NRHP] rough
Montana slate, white Vermont granite, white marble floor (see build_station_glen_park.py).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_station_glen_park as B  # noqa: E402
import procedural_textures as P  # noqa: E402

OUT = B.DATA / "tex_proc"
SLATE_BAYS = round(B.SLATE_TILE[0] / B.PIER_PITCH)  # bays across the slate image, so neighbouring bays differ
MARBLE_SLAB = (1.2, 0.6)  # [PHOTO 2018] long slabs in staggered rows along the track, about twice as long as wide; size by the door tiles

# [PHOTO 2026] what a vein takes from red, green and blue, and the veins themselves: width and length of the
# noise they follow (m), how sharp the line is, how dark it gets
VEIN_TAN, VEIN_GREY = np.array((0.82, 1.00, 1.28)), np.array((0.95, 1.00, 1.06))
VEINS = ((0.007, 0.16, 3.5, 0.20, VEIN_GREY), (0.013, 0.30, 7.0, 0.34, VEIN_GREY), (0.020, 0.36, 9.0, 0.36, VEIN_TAN), (0.050, 0.60, 20.0, 0.60, VEIN_TAN))

# [CABCAM] medians (sRGB) at the stop, boxes on the sheet
# slate: a neutral dark grey. The trackway wall's median is (56, 58, 61) in the May 2026 photo (Evan0512, CC BY-SA 4.0)
# and (25, 23, 17) in the March 2018 one under warmer lamps (Pi.1415926535, CC BY-SA 3.0); the Cab Cam's brown, from its
# warm grade, read in the game as rust brown wood slats
CC = {"slate": (58, 57, 56), "pilaster": (104, 97, 98), "floor": (70, 77, 69), "tactile": (117, 106, 55),
      "column": (86, 89, 94),
      "planter": (95, 88, 77),  # [PHOTO March 2018, 2026] the planters' undersides, a dark warm tan
      "arch": (83, 80, 75)}  # [PHOTO 2026] the arch, a neutral grey
# [ASSUMED] albedo (linear luminance) of each material: dark slate, pale concrete, white marble and
# granite, safety yellow, a dark door tile
ALBEDO = {
    "slate": ("slate", 0.14), "pilaster": ("pilaster", 0.29), "board": ("arch", 0.24), "concrete": ("arch", 0.27), "cheek": ("planter", 0.28),
    "floor": ("grey", 0.62), "floor_joint": ("grey", 0.46), "granite": ("column", 0.60),
    "tactile": ("tactile", 0.45), "door": ("grey", 0.05), "end": ("pilaster", 0.25),
}
# [CABCAM] calibration through the bake and the grade, as at 24th St (proc_24th_mission.GAIN), from
# the cab view at s 2342 (the Cab Cam's stop is 2342.9), fov 72. The tilt and brightness that every
# surface shared went to the lamps (build_station_glen_park.LAMP_TILT and PLATFORM_POWER); these keep
# only what differs per surface, each channel between 0.3 and 1.6. The slate wants more than 1.6, so
# its albedo is 0.14 [ASSUMED, rough grey slate], not 0.10.
GAIN: dict[str, tuple[float, float, float]] = {
    "slate": (0.94, 0.91, 0.95),  # [CABCAM] [PHOTO 2018, 2026] dark grey brown slate
    "pilaster": (0.82, 0.93, 0.90),  # [PHOTO 2018, 2026] the ribs between the slate read neutral grey, not cream; same brightness as
    "floor": (0.80, 0.78, 0.73),  # [PHOTO 2018, 2026] white, three to four times as bright as the bands, a touch warm
    "tactile": (0.8025, 0.7998, 1.4074),
    "granite": (0.71, 0.63, 0.54),  # [PHOTO 2018] grey speckled stone
}
# [PHOTO 2026] "Platforms of Glen Park station in 2026": the slate at platform height beside the white marble floor under the
# same lamps, linear, 0.143 : 0.115 : 0.091 of the floor; the 2025 Cab Cam stop (red-south s+040143) beside a white panel
# 1 : 0.83 : 0.69. A warm grey brown; the blocks' pink and green read purple on the walls. Our baked light takes
# green down by a tenth (screen 1 : 0.74 : 0.63 against the floor from 1 : 0.81 : 0.66), so the picture has a little more
SLATE_HUE = (1.0, 0.87, 0.67)
FOLLOW = {"board": "pilaster", "concrete": "pilaster", "cheek": "pilaster", "floor_joint": "floor", "door": "tactile", "end": "pilaster"}


def slate_tones(base: np.ndarray) -> list[np.ndarray]:
    """[PHOTO 2018, 2026] slab tones on the wall: greys from the median to near black, a few a little paler."""
    return [base, base * 0.72, base * 0.85, base * 1.18]


def marble(colour: np.ndarray, joint: np.ndarray) -> np.ndarray:
    """[PHOTO 2018, 2026] White marble: slabs in staggered rows, each cut from another place of the stone. Long fine
    veins in tan and grey flow across a slab in one direction, bend together, part and meet again. The joints show as
    thin grey lines in every photo: two pixels, 5 mm, a little darker than the joint colour."""
    px = 400
    rows, cols = 4, 2
    sw, sh = round(MARBLE_SLAB[0] * px), round(MARBLE_SLAB[1] * px)
    n = 2 * sw  # the side of the block of stone a slab is cut from
    rng = np.random.default_rng(46)
    yy, xx = np.mgrid[0:sh, 0:sw].astype(float)
    out = np.zeros((rows * sh, cols * sw, 3))

    def at(block: np.ndarray, v: np.ndarray, u: np.ndarray) -> np.ndarray:
        return ndimage.map_coordinates(block, (v, u), order=1, mode="grid-wrap")

    def slab(k: int) -> np.ndarray:
        slant = np.radians(rng.normal(24, 9)) + (np.pi if rng.random() < 0.5 else 0)
        u, v = xx * np.cos(slant) + yy * np.sin(slant), yy * np.cos(slant) - xx * np.sin(slant)
        v = v + 0.045 * px * at(P.noise(n, n, (0.16 * px, 0.28 * px), 700 + k), v, u) + 0.0035 * px * at(P.noise(n, n, (0.008 * px, 0.012 * px), 720 + k), v, u)
        img = np.broadcast_to(colour, (sh, sw, 3)) * rng.normal(1.0, 0.02)
        cloud = np.clip(at(P.noise(n, n, (0.05 * px, 0.30 * px), 740 + k), v, u), -1, 2)
        img = img * (1 - 0.05 * cloud[..., None] * VEIN_GREY)
        for layer, (across, along, sharp, deep, takes) in enumerate(VEINS):
            field = at(P.noise(n, n, (across * px, along * px), 200 + 20 * layer + k), v, u)
            fades = np.clip(0.35 + 0.55 * at(P.noise(n, n, (0.07 * px, 0.28 * px), 400 + 20 * layer + k), v, u), 0, 1)
            img = img * (1 - deep * (np.exp(-np.abs(field) * sharp) * fades)[..., None] * takes)
        img[:2], img[:, :2] = joint * 0.8, joint * 0.8
        return img

    for r in range(rows):
        row = np.concatenate([slab(r * cols + c) for c in range(cols)], axis=1)
        out[r * sh:(r + 1) * sh] = np.roll(row, (r % 2) * sw // 2, axis=1)
    return np.clip(out, 0, 1)


HALL_BOARD = 0.1125  # [PHOTO 2026] width of the boards the arches were cast in, from their pitch on the second arch


def weathered(size_m: tuple[float, float], px_m: float, colour: np.ndarray, seed: int) -> np.ndarray:
    """[PHOTO 2018, 2026] The arches and walls of the tall hall: narrow boards with sharp dark joints, stained in
    upright runs and patches, rough to the eye."""
    img = P.board_formed(size_m, px_m, colour, HALL_BOARD, seed, vary=0.08)
    h, w = img.shape[:2]
    x = (np.arange(w) + 0.5) / px_m / HALL_BOARD
    board, beside = np.floor(x).astype(int), np.minimum(x % 1, 1 - x % 1) * HALL_BOARD
    joint = np.random.default_rng(seed + 22).uniform(0.15, 0.6, board.max() + 1)[board] * np.exp(-((beside / 0.006) ** 2))
    runs = np.clip(P.noise(h, w, (0.55 * px_m, 0.03 * px_m), seed + 20), -1.5, 2)
    fine = P.noise(h, w, (0.10 * px_m, 0.005 * px_m), seed + 23)
    patches = np.clip(P.noise(h, w, (0.25 * px_m, 0.4 * px_m), seed + 21), -1.5, 2)
    shade = 1 - 0.05 * runs - 0.06 * patches - 0.09 * fine
    return img * np.clip(shade * (1 - joint)[None, :], 0.25, 1.6)[..., None]


def skylight() -> np.ndarray:
    """[PHOTO 2018, 2026] 4 x 4 m of the roof glazing: long panes in pale daylight between brown metal bars."""
    n, rng = 512, np.random.default_rng(60)
    panes = rng.uniform(0.85, 1.0, (6, 4)).repeat(86, 0)[:n].repeat(128, 1)[..., None] * (0.86, 0.94, 1.0)
    y, x = np.mgrid[0:n, 0:n]
    bar = (y % 86 < 7) | (x % 128 < 10)
    return np.where(bar[..., None], (0.10, 0.06, 0.045), panes)


def corrugated() -> np.ndarray:
    """[PHOTO 2026] 2.4 m of the translucent panels over the windows: upright waves, dark in their grooves."""
    n = 512
    y, x = np.mgrid[0:n, 0:n] / n
    wave = 0.5 + 0.5 * np.cos(x * 2 * np.pi * 15)
    light = 0.42 + 0.34 * wave - 0.30 * np.exp(-(1 - np.cos(x * 2 * np.pi * 7.5 + np.pi)) * 9) + 0.03 * P.noise(n, n, (60, 60), 61)
    return np.clip(light, 0, 1)[..., None] * (0.86, 0.95, 1.0)


def window() -> np.ndarray:
    """[PHOTO 2026] one bay of the windows: the freeway on its piers outside, shrubs under it, blue mullions."""
    h, w = 224, 780
    y, x = np.mgrid[0:h, 0:w] / h
    sky, deck, green = np.array((0.62, 0.72, 0.80)), np.array((0.24, 0.24, 0.23)), np.array((0.09, 0.115, 0.06))
    out = np.where(((y > 0.22) & (y < 0.40))[..., None], deck, sky)
    edge = 0.74 + 0.02 * P.noise(1, w, (1, 25), 62)[0] + 0.012 * P.noise(1, w, (1, 5), 66)[0]
    leaves = green * np.clip(1 + 0.18 * P.noise(h, w, (3, 3), 63), 0.5, 1.6)[..., None]
    out = np.where((y > edge)[..., None], leaves, out)
    return np.where((x % (w / h / 3) < 0.05)[..., None], (0.03, 0.10, 0.17), out)


MURAL = (B.FAR_WALL - B.WALL, 5.2)  # metres
# [PHOTO "Marble mural in Glen Park station, March 2018" and "Glen Park Station Mural"] the stones from the left: green, a tall white
# field with red, rose and ochre pieces set in it, then the dark green serpentine with its white veins. (from, to, top, foot) in shares
# of the wall, colour, how strongly it is veined
STONES = [((0.00, 0.17, 0, 1), (0.12, 0.17, 0.14), 0.3), ((0.17, 0.56, 0, 1), (0.66, 0.66, 0.68), 0.12),
          ((0.30, 0.39, 0.09, 0.56), (0.17, 0.045, 0.05), 0.3), ((0.39, 0.46, 0.09, 0.56), (0.42, 0.20, 0.12), 0.35), ((0.46, 0.53, 0.09, 0.56), (0.24, 0.07, 0.05), 0.3),
          ((0.30, 0.38, 0.56, 1), (0.36, 0.11, 0.05), 0.25), ((0.38, 0.45, 0.56, 1), (0.34, 0.22, 0.20), 0.5), ((0.45, 0.53, 0.56, 1), (0.34, 0.22, 0.14), 0.45),
          ((0.56, 0.73, 0, 1), (0.035, 0.055, 0.05), 0.8), ((0.73, 0.84, 0, 1), (0.075, 0.06, 0.055), 0.6), ((0.84, 1.0, 0, 1), (0.035, 0.055, 0.05), 0.8)]


def mural() -> np.ndarray:
    """The marble wall at the concourse's south end, by Ernest Born [NRHP]."""
    w, h = 1536, 512
    out = np.zeros((h, w, 3))
    veins = np.exp(-np.abs(P.noise(h, w, (26, 9), 64)) * 9)
    for k, ((a, b, top, foot), colour, strong) in enumerate(STONES):
        box = slice(round(top * h), round(foot * h)), slice(round(a * w), round(b * w))
        shape = out[box].shape[:2]
        tone = 1 + 0.12 * P.noise(*shape, (30, 12), 70 + k)
        light = np.array(colour) + (0.30 - np.array(colour) * 0.3) * strong * veins[box][..., None]
        out[box] = light * tone[..., None]
    out[::h // 3] *= 0.6  # the courses
    return np.clip(out, 0, 1)


def brick() -> np.ndarray:
    """[PHOTO 2026] one metre of the concourse's brick paving, red with a few yellow ones."""
    n, rng = 400, np.random.default_rng(65)
    y, x = np.mgrid[0:n, 0:n]
    row = y // 40
    col = ((x + (row % 2) * 40) % n) // 80
    shade = rng.normal(1.0, 0.16, (10, 5))[row, col][..., None]
    out = np.where((rng.random((10, 5)) < 0.16)[row, col][..., None], (0.40, 0.20, 0.07), (0.27, 0.075, 0.035)) * shade
    joint = (y % 40 < 3) | ((x + (row % 2) * 40) % 80 < 3)
    return np.clip(np.where(joint[..., None], (0.09, 0.07, 0.06), out), 0, 1)


def brushed(colour: tuple[float, float, float], seed: int, n: int = 512) -> np.ndarray:
    """[PHOTO 2018, 2026] 1.5 m of brushed steel: a fine upright grain, and the broad soft patches of what it mirrors."""
    rng = np.random.default_rng(seed)
    grain, sheen = (ndimage.gaussian_filter(rng.normal(size=(n, n)), blur, mode="wrap") for blur in ((30, 0.6), (70, 45)))
    shade = 1 + 0.035 * grain / grain.std() + 0.07 * sheen / sheen.std()
    return np.clip(np.array(colour) * shade[..., None], 0, 1)


def grooves(colour: tuple[float, float, float], across_m: float, share: float, dark: float, seed: int, n: int = 1024) -> np.ndarray:
    """[PHOTO 2026] One metre of ribbed metal: upright grooves every `across_m`, `share` of that wide and `dark` as bright as the ribs, a little worn."""
    at = (np.arange(n) / n * round(1 / across_m)) % 1.0
    rows = np.where(at < share, dark, 1.0) * np.ones((n, 1))
    wear = ndimage.gaussian_filter(np.random.default_rng(seed).normal(size=(n, n)), 40, mode="wrap")
    return np.clip(np.array(colour) * (rows * (1 + 0.06 * wear / wear.std()))[..., None], 0, 1)


def images() -> dict[str, np.ndarray]:
    c = P.palette(CC, ALBEDO, GAIN, FOLLOW)
    out = {
        # [PHOTO 2018, 2026] tall narrow slabs, three to a pilaster bay and about 1 to 1.6 m high, staggered
        "slate": P.toned(P.stones(B.SLATE_TILE, 300, slate_tones(c["slate"]), 3 * SLATE_BAYS, (1.0, 1.6), 0.015, 41, jitter=0.3), SLATE_HUE, 0.25),
        "pilaster": P.concrete((0.2, 1.5), 512, c["pilaster"], 42, patch=0.06, holes=150),
        "board": weathered(B.BOARD_TILE, 256, c["board"], 43),
        # concrete: one metre, the kit's default repeat
        "concrete": P.concrete((1.0, 1.0), 384, c["concrete"], 44, patch=0.12, holes=120, streaks=0.1),
        "marble": marble(c["floor"], c["floor_joint"]),
        "cheek": P.concrete((2.0, 1.0), 256, c["cheek"], 53, patch=0.08, holes=90),
        "aggregate": P.granite((2.0, 2.0), 256, np.array((0.16, 0.135, 0.11)), 54),  # [PHOTO 2018, 2026] pebbles in brown concrete
        "skylight": skylight(), "corrugated": corrugated(), "window": window(), "mural": mural(), "brick": brick(),
        "steel_side": brushed((0.20, 0.18, 0.155), 61), "steel_bright": brushed((0.62, 0.60, 0.55), 62),
        # the escalators' steps and plate; a flat face shows the image on its side, so there the grooves lie along the way one walks
        "step_riser": grooves((0.145, 0.095, 0.056), 0.018, 0.35, 0.6, 63),
        "step_tread": grooves((0.145, 0.095, 0.056), 0.018, 0.35, 0.6, 64).transpose(1, 0, 2),
        "step_plate": grooves((0.31, 0.28, 0.243), 0.04, 0.18, 0.55, 65).transpose(1, 0, 2),
        # the same steps in bare steel, for Balboa Park [PHOTO, see balboa_climbs.py]
        "steel_step_riser": grooves((0.19, 0.178, 0.16), 0.018, 0.35, 0.6, 63),
        "steel_step_tread": grooves((0.19, 0.178, 0.16), 0.018, 0.35, 0.6, 64).transpose(1, 0, 2),
        "steel_step_plate": grooves((0.30, 0.287, 0.268), 0.04, 0.18, 0.55, 65).transpose(1, 0, 2),
        "granite": P.granite((1.2, 1.2), 400, c["granite"], 47),
        "tactile": P.tactile(700, P.albedo((242, 170, 50), 0.42), 48),
        "door_tile": P.door_tile(700, c["door"], 49, B.DOOR_TILE),
    }
    run = B.MOUTH_N - B.PLAT_1  # the walls past the platform end, one image each, stained
    for name, height in (("end_left", B.SLAB_U - B.WALK), ("end_right", B.SLAB_U - B.FLOOR)):
        out[name] = P.concrete((run, height), 128, c["end"], 50 + len(name), patch=0.15, holes=60, streaks=0.3)
    out["end_head"] = P.concrete((B.SIDE - B.BOX_RIGHT, B.SLAB_U - B.FLOOR), 128, c["end"], 52, patch=0.15, holes=60, streaks=0.3)
    return out
