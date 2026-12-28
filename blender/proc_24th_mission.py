"""Procedural surfaces for 24th St Mission. The drawing tools
are in procedural_textures.py; run `python3 blender/procedural_textures.py 24th_mission`.

[CABCAM] what the stop frame shows: smooth pale concrete with bug holes on the piers and vault,
6 in quarry tiles on the sill, red tile past the yellow strip like the floor's, light grey joints on the floor.
[PHOTO] tile sizes already measured off the 2026 platform photo in station_kit_mission
(FLOOR_TILE, BAY_TILE). [SRC] ADA 705.1 for the tactile domes (see procedural_textures.tactile).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_station_24th_mission as B  # noqa: E402
import mission_wall_art as A  # noqa: E402
import procedural_textures as P  # noqa: E402
import station_kit_mission as MS  # noqa: E402
from station_map_drawn import system_map  # noqa: E402

OUT = B.LAYOUT.data / "tex_proc"

# [CABCAM] medians (sRGB) at the 24th St stop, 2025 Cab Cam video 2Kqd at 143.5 s
# (data/cabcam/frames/2Kqd_143.5_stop.png); the boxes are drawn on the sample sheet
# [CABCAM] the bay tiles are cream at 24th St (the same frame and 478.5 s, right of the cab) and a warm off-white at
# 16th St (proc_16th_mission); their joints hardly show, so the joint keeps the tile's hue a little darker.
# The pier's and vault's own medians, (119, 128, 133) and (91, 94, 88), carry the camera's cool cast: in the sim
# they read as blue-green beside the Cab Cam's neutral grey, so their hue is set by eye.
CC = {"pier": (132, 130, 124), "vault": (94, 94, 89), "cream": (208, 207, 186), "white": (212, 211, 199), "soffit": (124, 119, 114), "floor": (152, 112, 92),
      "tactile": (156, 146, 79), "bay": (202, 197, 174), "sill": (84, 50, 38), "low_wall": (112, 110, 103),
      "trackbed": (76, 69, 63), "edge_beam": (72, 68, 59),
      "raw": (124, 117, 108)}  # [PHOTO] the stairs' sides and the beams: between the brown of two photos and the grey of two more
# [ASSUMED] each surface's Cab Cam box (its hue) and albedo (linear luminance): pale cast concrete,
# quarry tile, glazed white tile, safety yellow, a dark rubber door tile and a stained trackbed.
# The box past the platform takes the soffit's grey-beige: its lamps already carry the film's
# green cast, and the vault's green on top of it read as mould from outside.
ALBEDO = {
    "pier": ("pier", 0.40), "cove": ("vault", 0.40), "soffit": ("soffit", 0.40), "concrete": ("soffit", 0.35),
    # [PHOTO] 16th_mission, September 2017 and December 2020: unpainted, under the same lamps a fifth to a third as bright as the
    # ceiling tiles beside it. It had the ceiling's colour before and read as white paint
    "beam": ("raw", 0.15), "raw": ("raw", 0.135),
    "edge_beam": ("edge_beam", 0.055),  # [CABCAM] f0330 and f0354: stained, nearly black
    "low_wall": ("low_wall", 0.26), "end": ("soffit", 0.30), "trackbed": ("trackbed", 0.18), "floor": ("floor", 0.22),
    "floor_joint": ("grey", 0.30), "sill": ("sill", 0.15), "coping": ("floor", 0.22), "tactile": ("tactile", 0.45),
    "door": ("grey", 0.05), "bay": ("bay", 0.36), "bay_joint": ("bay", 0.30), "ceiling": ("soffit", 0.60),
    "cream": ("cream", 0.28), "white": ("white", 0.30), "wall_joint": ("grey", 0.20),  # [ASSUMED] glazed wall tile on the stairs
}
# [CABCAM] render calibration: the station's baked light and the sim's grade were tuned on the dark
# photo crops, so physical albedos rendered two to six times too bright. Each surface's colour is
# multiplied per channel by the square root of linear(Cab Cam median) / linear(sim median) at the
# same surface, from the stop view (s 5010, cab, fov 72), five passes in all. The root damps it: the
# bake bounces light between surfaces and the grade boosts saturation, so a full step overshoots.
# The pier is lit unlike the Cab Cam's (one beside a lamp, one in shade), so it sits between them.
# After the noise fix the brightness the floor, tactile strip and ceiling shared went to the
# platform fixtures, and the bays' to their tubes (build_station_24th_mission.LAYOUT extras); these keep
# what differs per surface, each channel between 0.3 and 1.6.
# The 2048 px bake left the fixture-lit surfaces a third too bright, so the
# floor read near white. One more step in scene light (pipeline/grade_model.py, stop view s 5010): the lamp
# groups took what the floor, tactile strip, ceiling, vault and piers share (each group's share of each box
# from the bakes of each lamp group), and these gains the rest: the bays x1.3, the sill x0.49, the trackbed x0.76.
GAIN: dict[str, tuple[float, float, float]] = {
    # [CABCAM] dusty pink-brown: red over green 1.26 and blue over green 0.89 in the four stopped frames at 24th and
    # 16th (red_north and red_south, 2025), where one gain of 0.75 for all three gave 1.39 and 0.76 in the simulator
    # Under the cooler lamps: x0.855, x0.925, x0.885, the mean of both stations at two spots each (f0330, f0354)
    # [PHOTO 2019] then redder still against the February 2019 photos in scene light: the floor read pink,
    # and again less green in the Feb 2019 photos' terracotta (x0.92, x0.846, x0.96)
    # [PHOTO 2015, 2019] then less blue: the floor read mauve in game where the photos' quarry tile is red orange, blue
    # under green (x0.924, x0.818, x0.556)
    "floor": (0.410, 0.394, 0.400),
    "tactile": (0.41, 0.41, 0.41),  # one gain for all three: the fitted one turned the strip olive green in game (16th St)
    "pier": (1.25, 1.25, 1.25),  # [CABCAM] f0329 and f0352: the pier reads as light as the vault or lighter
    "bay": (1.0, 1.0, 1.0),  # [CABCAM] the lit bays read near white at both stops; the fitted gains left them dark grey. Hue: 466.6 s read (119, 119, 131), which came out lilac in game, so a warm grey [GUESS]
    "cove": (0.88, 0.88, 0.88),
    # [PHOTO 2019] tan tiles between the dark beams in a dim hall, set in scene light; next to the lamps they read white
    "ceiling": (0.185, 0.187, 0.179),
    "trackbed": (0.30, 0.30, 0.30),  # one gain for all three: the fitted one turned the film's brown dust blue-grey.
    # [CABCAM] between the rails the four stop frames read (46, 38, 38) to (68, 62, 58), ours read 90 to 125 before
    "sill": (0.22, 0.25, 0.29),
    "soffit": (0.85, 0.91, 0.98),
    "white": (0.65, 0.62, 0.60),  # [CABCAM] f0354: 16th St's plain wall tile, the mean of four spots
    # [PHOTO 2019] the island's cream wall tile, set in scene light against the February 2019 photo; the Cab Cam's
    # f0330 gain read grey green in the game
    "cream": (0.85, 0.76, 0.81),
}
# surfaces with no box of their own take the brightness of one that has: concrete walls the vault,
# the low wall the pier
FOLLOW = {"concrete": "cove", "end": "cove", "beam": "cove", "low_wall": "pier", "floor_joint": "floor", "coping": "floor",
          "door": "tactile", "bay_joint": "bay"}


# [CABCAM] f0330 and the stop frames at 164.2 s and 264.0 s: cream glazed tile, here and there a whiter column, a lemon
# yellow line, olive gold, tan brown; [FILM] a few slate tiles. sRGB, as the frames show them under the hall's lamps
# The blocks' places are the film's; their colours are the February 2019 photos', since
# the Cab Cam turns the yellow green.
YELLOW, GOLD, BROWN, SLATE = (208, 178, 48), (166, 122, 48), (158, 94, 46), (92, 98, 100)
PLAIN = (199, 191, 166)  # [PHOTO February 2019, December 2020] the warm hue of the plain tiles
CREAM, CREAM_LIFT = (203, 201, 194), 2.1  # [CABCAM, PHOTO February 2019] beside the lit sign the plain tiles are pale cream, about twice as light as they were and hardly yellow
GROUT = (0.105, 0.092, 0.075)  # [PHOTO December 2020] the joints are a dark grey brown, linear
NEWER = 0.03  # [PHOTO December 2020] this share of the plain tiles has been replaced and is whiter
PAINT = 0.42  # the frames' colours are of lit tile; under the baked light the tile itself is this much darker (linear)
WALL_PX, WALL_JOINT = 128, 0.008  # the picture's pixels a metre; [PHOTO] the joints' width in metres
SHIFTED = 0.16  # [CABCAM] about one column in six has its joints half a course off, and is a little whiter


def paint_walls(designs: dict, colours: dict[str, np.ndarray], joint: np.ndarray, seed: int) -> np.ndarray:
    """All the walls of the island in one picture (mission_wall_art.sheet). "L" at 24th St is tile laid flat."""
    letters = A.sheet(designs)
    rows, cols = letters.shape
    flat = letters == "L" if isinstance(designs["wall_0"], str) else np.zeros_like(letters, bool)
    plain = np.isin(letters, ("C", "W"))
    rng = np.random.default_rng(seed)
    w, h = round(A.SHEET_M[0] * WALL_PX), round(A.SHEET_M[1] * WALL_PX)
    x, y = (np.arange(w) + 0.5) / w * cols, (np.arange(h) + 0.5) / h * rows
    col, row = x.astype(int), y.astype(int)
    off = np.repeat((rng.random((rows // A.HALVES, cols)) < SHIFTED), A.HALVES, axis=0) & plain
    course = (np.arange(rows)[:, None] + off) // 2
    tone = np.random.default_rng(seed + 1).normal(1.0, 0.035, (rows // 2 + 1, cols))[course, np.arange(cols)[None]]
    tone = tone * np.where(plain, np.where(off, 1.10, 1.0), 1.0)
    fresh = np.random.default_rng(seed + 3).random((rows // 2 + 1, cols // 2 + 1)) < NEWER
    tone = tone * np.where(plain & fresh[course, (np.arange(cols) // 2)[None]], 1.30, 1.0)
    keys = sorted(colours)
    cell = np.stack([colours[k] for k in keys])[np.searchsorted(keys, letters)] * tone[..., None]
    # joints: which sides of a cell have one
    other = lambda a, axis: a != np.roll(a, 1, axis)
    up = other(letters, 0) | flat | ((np.arange(rows)[:, None] + off) % 2 == 0)  # under this cell
    left = other(letters, 1) | ~flat | (np.arange(cols)[None] % 2 == 0)
    # how much of each pixel a joint covers: its half width less the distance to the cell's side, in pixels
    px_x, px_y, reach = A.COL * WALL_PX, A.HALF * WALL_PX, WALL_JOINT / 2 * WALL_PX + 0.5
    fx, fy = x % 1, (y % 1)[:, None]
    cover = np.zeros((h, w), np.float32)
    for near, has in ((fy * px_y, up[row]), ((1 - fy) * px_y, up[(row + 1) % rows]), (fx * px_x, left[row]), ((1 - fx) * px_x, np.roll(left, -1, 1)[row])):
        np.maximum(cover, np.clip(reach - near, 0, 1) * has[:, col], out=cover)
    out = cell[row][:, col] * (1 - cover[..., None]) + joint * cover[..., None]
    grime = 1 - 0.03 * np.clip(P.mottle(h, w, WALL_PX, seed + 2), -1, 3)
    return (out * grime[..., None])[::-1]


def plain_tile(colour: np.ndarray, hue: tuple[int, int, int] = PLAIN) -> np.ndarray:
    """The plain tiles: as bright as the station's calibration has them, in the photos' warm hue or the one given."""
    return P.albedo(hue, float(colour @ (0.2126, 0.7152, 0.0722)))


def wall_art(c: dict) -> np.ndarray:
    paint = {k: P.linear(v) * PAINT for k, v in (("L", YELLOW), ("G", GOLD), ("O", BROWN), ("D", SLATE))}
    return paint_walls(A.BLOCKS_24TH, {"C": plain_tile(c["cream"] * CREAM_LIFT, CREAM), **paint}, np.array(GROUT), 24)


def images(cc: dict[str, tuple[int, int, int]] = CC, gains: dict | None = None) -> dict[str, np.ndarray]:
    """Every surface's image. cc and gains: the station's own colours and gains (16th St passes its own)."""
    c = P.palette(cc, ALBEDO, GAIN if gains is None else gains, FOLLOW)
    concrete, tiles = P.concrete, P.tiles
    out = {
        # concrete: 512 px/m on the piers beside the cab, less on the vault and beams overhead
        "pier_concrete": concrete((2.0, 2.0), 512, c["pier"], 1, patch=0.06, holes=250, streaks=0.07),
        "cove_concrete": concrete((3.0, 3.0), 1024 / 3, c["cove"], 2, patch=0.075, holes=100, streaks=0.07),
        "soffit_concrete": concrete((3.0, 3.0), 1024 / 3, c["soffit"], 20, patch=0.05, holes=100, streaks=0.03),
        "concrete": concrete((3.0, 3.0), 1024 / 3, c["concrete"], 3, patch=0.04, holes=150, streaks=0.03),
        "bench_concrete": concrete((3.0, 3.0), 1024 / 3, c["concrete"] * 0.45, 3, patch=0.04, holes=150, streaks=0.03),
        "beam_concrete": concrete((2.0, 2.0), 256, c["beam"], 4, patch=0.14, holes=150, streaks=0.12),
        "raw_concrete": P.board_formed((2.0, 2.0), 256, c["raw"], 0.2, 22, vary=0.05),
        "edge_beam_concrete": concrete((3.0, 3.0), 256, c["edge_beam"], 21, patch=0.16, holes=60, streaks=0.22),
        "low_wall": concrete((4.0, 1.5), 256, c["low_wall"], 5, patch=0.06, holes=100, streaks=0.10),
        "trackbed": concrete((2.0, 2.0), 256, c["trackbed"], 6, patch=0.09, holes=50, grain=0.05),
        # tiles; sizes in metres from FLOOR_TILE, BAY_TILE and the sweeps' repeats in station_kit_mission
        "quarry_tile": tiles((8, 4), MS.FLOOR_TILE, 768, c["floor"], c["floor_joint"], 0.005, 0.5, 0.04, 7),
        "sill_tile": tiles((2, 2), (0.15, 0.15), 768, c["sill"], c["floor_joint"] * 0.6, 0.005, 0.0, 0.05, 8, dirt=0.1),
        "coping": tiles((1, 1), (0.30, 0.15), 768, c["coping"], c["coping"] * 0.6, 0.004, 0.0, 0.0, 9, dirt=0.1),
        "bay_tile": tiles((8, 4), (MS.BAY_TILE[0] / 8, MS.BAY_TILE[1] / 4), 512, c["bay"], c["bay_joint"], 0.005, 0.0, 0.012, 10, dirt=0.02),
        "ceiling_tile": tiles((2, 2), (0.6, 0.6), 427, c["ceiling"], c["ceiling"] * 0.45, 0.012, 0.0, 0.03, 11, dirt=0.04),
        "wall_art": wall_art(c),
        "system_map": P.linear(system_map(576, 628) * 255),
        "tactile": P.tactile(700, c["tactile"], 12),
        "door_tile": P.door_tile(700, c["door"], 13),
    }
    for side, (_, (s0, s1), (u0, u1)) in B.END_WALLS.items():  # whole walls, one image each, stained
        out[f"end_{side}"] = concrete((s1 - s0, u1 - u0), 128, c["end"], 14 + len(side), patch=0.08, holes=60, streaks=0.2)
    return out
