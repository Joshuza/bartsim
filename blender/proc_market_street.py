"""Procedural surfaces for the four Market Street stations: Civic Center, Powell St, Montgomery St and
Embarcadero. The drawing tools are in procedural_textures.py; run for example
`python3 blender/procedural_textures.py powell`, which reads proc_powell.py and calls images() below.

These replace crops of film frames and photos that smeared along the walls and carried the 2023 film's
grade, which left the walls grey or blue and the brick floors tan.

[CABCAM] what the 2025 Cab Cam stop frames show (Red Line from Millbrae, data/cabcam/red): near-white wall
panels with fine dark joints at Civic Center (f0381), Powell (f0399) and Montgomery (f0419), red-brown brick
in herringbone at Powell and Montgomery, grey marble at Civic Center, and at Embarcadero (f0437) a warm
white relief wall with shallow arcs over a grey terrazzo floor.
[PHOTO] photos of 2017 to 2022 since set the floors where they differ: grey-brown brick at Powell and Montgomery,
and at Embarcadero white marble slabs with grey veins and dark joints (COLOURS and marble_slabs below).
[SRC] William Mitchell's cast concrete reliefs cover Embarcadero's trackway walls; ADA 705.1 for the domes.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import ModuleType

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procedural_textures as P  # noqa: E402
import station_film as F  # noqa: E402

# sRGB as drawn. Set from the Cab Cam's medians at the stop frames against the audit stills of the old
# build at the same places (data/stations/audit_1213/sheet_e.jpg and sheet_g.jpg), taking about the square
# root of the difference, since the bake bounces light between surfaces and the grade pushes it further.
# The brick of Powell and Montgomery was (104, 76, 60) and showed bright orange in the game. The photos (Montgomery
# November 2017, August 2017, October 2017, July 2019, data/stations/montgomery/refs_1218/sources.csv) show it grey brown,
# floor over wall about (0.89, 0.72, 0.67), the 2025 Cab Cam (f0419) about (0.76, 0.62, 0.48). Their mean on the game's own
# wall, taken back through the grade to scene light (pipeline/grade_model.py), asks for this.
BRICK = (94, 84, 78)
BRICK_SPREAD = 0.05  # [PHOTO] neighbouring bricks differ only a little in shade; 0.10 read as a patchwork through the grade
COLOURS = {
    "civic_center": {"panel": (160, 163, 160), "floor": (120, 119, 117)},  # grey-veined marble, darker than the white walls: photos of 2018 and 2022
    "powell": {"panel": (172, 175, 176), "floor": BRICK},
    "montgomery": {"panel": (172, 175, 172), "floor": BRICK},
    # cooler wall, whiter marble: photos of 2017 to 2020. The wall is neutral grey with the film grade off
    # (?grade=0), so the grade's warmth is not pushed into the picture
    "embarcadero": {"panel": (152, 151, 153), "floor": (122, 121, 118)},
}
CONCRETE, YELLOW, RUBBER = (112, 110, 105), (176, 148, 52), (62, 62, 63)
BENCH = (178, 174, 166)  # [PHOTO April 2016] the round benches, white beside the grey floor; set by eye against the floor's colour
TRACKBED = (72, 66, 59)  # [CABCAM] brake dust: (74, 81, 70) to (86, 90, 83) between the rails at Powell; (106, 103, 98) gave 126 to 130
JOINT = 0.006  # [CABCAM] the joint along the panels' upper part reads as a hairline
UPPER_JOINT = 0.20  # [CABCAM] it runs a fifth of the panel's height below its top (f0399, f0419)
JOINT_SHADE = 0.45  # [PHOTO] the joints read dark grey against the white slabs


def wall_panels(size: tuple[float, float], colour: np.ndarray, seed: int, joint: bool) -> np.ndarray:
    """Painted cast panels: an even pale coat, a little soot at the foot, faint streaks, chips, and one
    level joint near the top. The upright joints are modelled (station_details.panel_wall)."""
    px = 220
    img = P.concrete(size, px, colour, seed, patch=0.012, holes=4, streaks=0.015, grain=0.005)
    h = img.shape[0]
    down = (np.arange(h) + 0.5) / px  # metres below the top
    img = img * (1 - 0.22 * np.exp(-(size[1] - down) / 0.18))[:, None, None]
    if joint:
        img[np.abs(down - UPPER_JOINT * size[1]) < JOINT / 2] *= 0.35
    return img


def stained_wall(size: tuple[float, float], seed: int) -> np.ndarray:
    """The bare concrete of the box sections past the platform ends."""
    return P.concrete(size, 128, P.linear((96, 94, 88)), seed, patch=0.10, holes=60, streaks=0.25)


def veined(size: float, colour: np.ndarray, seed: int, px: int = 320) -> np.ndarray:
    """White marble with smoky grey veins [PHOTO April 2016, the bench's edge]: creases of a noise that is
    stretched one way and has fine detail, strong in some places and gone in others. px: pixels a metre."""
    n = round(size * px)
    shade = np.ones((n, n))
    for k, (along, across, dark) in enumerate(((0.45, 0.16, 0.45), (0.16, 0.06, 0.30))):
        field = P.noise(n, n, (across * px, along * px), seed + 10 * k)
        field = field + 0.30 * P.noise(n, n, (0.035 * px, 0.05 * px), seed + 10 * k + 1) + 0.10 * P.noise(n, n, (0.010 * px, 0.012 * px), seed + 10 * k + 2)
        crease, where = np.abs(field), np.clip(0.5 + 0.7 * P.noise(n, n, (0.25 * px, 0.25 * px), seed + 10 * k + 3), 0, 1.4)
        shade -= dark * where * (0.65 * np.exp(-crease / 0.035) + 0.35 * np.exp(-crease / 0.20))
    cloud = P.concrete((size, size), px, np.ones(3), seed + 5, patch=0.05, holes=0, streaks=0.0, grain=0.004)
    return colour * cloud * np.clip(shade, 0.25, 1)[..., None]


def marble_slabs(repeat: float, colour: np.ndarray, seed: int, veins: float = 0.6, px: int = 320) -> np.ndarray:
    """Polished marble slabs, two by two to a repeat, each with veins of its own and a thin dark joint round it
    [PHOTO Embarcadero July 2018 and July 2020: white squares, grey veins, dark joints]. Four different slabs keep
    the veins from lining up down the platform; veins (0..1) scales how dark they are; px: pixels a metre."""
    half = repeat / 2
    slabs = [1 - veins * (1 - veined(half, np.ones(3), seed + 7 * k, px)) for k in range(4)]
    n = slabs[0].shape[0]
    for slab in slabs:
        slab[[0, -1], :] *= JOINT_SHADE  # one pixel each side of the joint: 6 mm in all at 320 px a metre, 12 mm at 160
        slab[:, [0, -1]] *= JOINT_SHADE
    rows = [np.concatenate(slabs[0:2], 1), np.concatenate(slabs[2:4], 1)]
    assert rows[0].shape == (n, 2 * n, 3)
    return colour * np.concatenate(rows, 0)



def brick(colour: tuple[int, int, int]) -> np.ndarray:
    """Glossy brick in herringbone, four repeats, with joints a little lighter than the bricks."""
    c = np.array(colour) / 255
    return P.linear(np.clip(F.herringbone(c, np.clip(c * 1.35 + 0.03, 0, 1), spread=BRICK_SPREAD), 0, 1) * 255)


def images(key: str, build: ModuleType) -> dict[str, np.ndarray]:
    """Every surface of one station, in linear light, keyed by file name."""
    panel, floor = (P.linear(COLOURS[key][k]) for k in ("panel", "floor"))
    out = {"concrete": P.concrete((3.0, 3.0), 1024 / 3, P.linear(CONCRETE), 3, patch=0.06, holes=120, streaks=0.06),
           "trackbed": P.concrete((2.0, 2.0), 256, P.linear(TRACKBED), 6, patch=0.09, holes=50, grain=0.05),
           "tactile": P.tactile(700, P.linear(YELLOW), 12), "door_tile": P.door_tile(700, P.linear(RUBBER), 13)}
    if key == "embarcadero":
        return {**out, "relief_wall": build.Reliefs.picture(build.RELIEF_TILE, panel, 41, 146),
                # 160 px a metre: the slabs are 1.5 m, and 320 made a 976 px picture for little more to see
                "floor": marble_slabs(build.FLOOR_REPEAT, floor, 42, veins=0.45, px=160),
                "bench": veined(build.BENCH_TILE, P.linear(BENCH), 45),
                "granite": P.granite(build.GRANITE_TILE, 400, P.linear((120, 108, 106)), 43),
                "orange_wall": P.concrete((3.0, 3.0), 256, P.linear((150, 82, 42)), 44, patch=0.15, holes=80, streaks=0.2)}
    end = (build.END_WALL[1] - build.END_WALL[0], 3.7)
    if key == "civic_center":
        return {**out, "wall_panel": wall_panels((build.PANEL_W, build.PANEL_TOP - build.DADO_TOP), panel, 31, False),
                # [PHOTO 2018, 2022] cloudy grey marble, veined all over, 0.6 m slabs
                "floor": marble_slabs(build.FLOOR_TILE, floor, 32, veins=0.8)
                * P.concrete((build.FLOOR_TILE,) * 2, 320, np.ones(3), 34, patch=0.12, holes=0, streaks=0.0, grain=0.0),
                "end_wall": stained_wall(end, 33), "end_right": stained_wall(end, 34)}
    return {**out, "wall_panel": wall_panels((build.WALL_TILE, build.WHITE_TOP - build.DADO_TOP), panel, 21 if key == "powell" else 22, True),
            "floor": brick(COLOURS[key]["floor"]), "end_wall": stained_wall(end, 23)}
