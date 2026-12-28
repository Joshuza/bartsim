"""Where everything is in the operator's cab of a legacy A car, and where its pictures lie in the cab's atlas. Plain numbers:
used by legacy_cab*.py inside Blender and by legacy_cab_atlas.py outside it.

FRAME  as legacy_layout.py: x = the car's left, y = toward the rear, z = up, metres.

Almost every figure was measured on one photo, Pi.1415926535's "Cab of BART A car, October 2017" (car 1164, CC BY-SA 3.0,
measured only). The console face gave the camera, the windshield's edges placed it in the car; they agree to 7 mm. How,
and the other sources: data/legacy/CAB.md.

THE CONSOLE is measured in its own face: u across from its left edge, v from the hinge of the lamp panel down to the
front lip, both 0..1; on(u, v, h) turns that, and a height h above the face, into car coordinates.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAMPS = json.loads((ROOT / "sim/src/legacyCabLamps.js").read_text().split("export const LAMPS =", 1)[1].rsplit(";", 1)[0])

EYE = (-0.80, 1.30, 2.23)  # over the seat, 1.24 m above the floor; the console's middle is 0.55 m ahead
LAMP_AT = (-0.55, 1.35, 2.95)  # GUESS the cab's ceiling lamp: no photo shows the ceiling

# ---------------------------------------------------------------- the console
FACE_O = (-0.377, 0.765, 1.943)  # u 0, v 0
FACE_W, FACE_H = 0.470, 0.227
SLOPE, PANEL_SLOPE = math.radians(24.3), math.radians(24.3 + 41.0)
RIGHT_U, RIGHT_V = (1.030, 1.360), (-0.47, 1.0)  # the raised block at the operator's right hand
HOOD_EDGE = (0.745, 2.045)  # y, z of the front edge of the hood over the lamps
DOWN = (0.0, math.cos(SLOPE), -math.sin(SLOPE))  # along v
OUT = (0.0, math.sin(SLOPE), math.cos(SLOPE))  # off the face
PANEL_UP = (0.0, -math.cos(PANEL_SLOPE), math.sin(PANEL_SLOPE))
PANEL_OUT = (0.0, math.sin(PANEL_SLOPE), math.cos(PANEL_SLOPE))


def on(u: float, v: float, h: float = 0.0) -> tuple[float, float, float]:
    """A point of the console's face, h metres off it."""
    x, y, z = FACE_O
    d = v * FACE_H
    return x - u * FACE_W, y + d * DOWN[1] + h * OUT[1], z + d * DOWN[2] + h * OUT[2]


def on_panel(mm_x: float, mm_y: float, h: float = 0.0) -> tuple[float, float, float]:
    """A point of the lamp panel, millimetres from its lower left corner, h metres off it."""
    x, y, z = FACE_O
    d = mm_y / 1000
    return x - mm_x / 1000, y + d * PANEL_UP[1] + h * PANEL_OUT[1], z + d * PANEL_UP[2] + h * PANEL_OUT[2]


# (u, v) of what stands on the face
KNOBS = ((0.075, 0.235, 0.0095), (0.075, 0.335, 0.0095), (0.180, 0.275, 0.0095), (0.340, 0.845, 0.0075), (0.572, 0.725, 0.0075))  # and radius
VERIFY = (0.340, 0.735)
COMM_KEYS = [(c, r) for r in range(4) for c in range(3) if (c, r) not in ((1, 1), (1, 2))]  # a yellow note covers the other two
COMM_PITCH, COMM_FIRST, COMM_KEY = (0.071, 0.127), (0.062, 0.425), (0.060, 0.098)
LCD = (0.350, 0.560, 0.210, 0.530)  # u0, u1, v0, v1
LCD_LIFT = 0.0028  # its light's height above the face
COMM_SIDE = "key_cream"
LIT_KEYS = {"power": (2, 0), "pa": (2, 2)}  # keys that light, by the name the game gives their light
KEYPAD = (0.380, 0.550, 0.540, 0.895)
LEDS = (0.306, 0.374, 0.627, 0.667)  # NZSC 1 2 3
GUARDS = ((0.735, 0.255, 0.0165, 0.040, "guard_yellow"), (0.822, 0.255, 0.0165, 0.040, "guard_yellow"), (0.905, 0.245, 0.0150, 0.020, "cap_black"))  # radius, height
KEY_ROWS = [(0.705 + 0.060 * k, 0.705 + 0.060 * (k + 1), v0, v1) for v0, v1, n in ((0.38, 0.49, 4), (0.515, 0.635, 4), (0.67, 0.79, 2)) for k in range(n)]
BIG_KEYS = {"key_blue": (0.842, 0.935, 0.675, 0.780), "key_red": (0.708, 0.808, 0.815, 0.918), "key_black": (0.842, 0.942, 0.815, 0.918)}
READY = (1.075, 1.130, -0.290, -0.185)
STOP, DOA, MODE = (1.225, -0.215), (1.240, -0.085), (1.200, 0.250)
MODE_LABELS = (1.060, 1.118, 0.160, 0.335)
MANUAL_PLATE = (1.055, 1.300, 0.570, 1.000)
SLOT = (1.180, 0.660, 0.950)  # u, v0, v1
NEUTRAL_V = 0.805
HANDLE_BAR = (0.087, 0.021)  # wide, deep


def comm_key(col: int, row: int) -> tuple[float, float]:
    return COMM_FIRST[0] + COMM_PITCH[0] * col, COMM_FIRST[1] + COMM_PITCH[1] * row


# ---------------------------------------------------------------- the room
LEDGE_Z, LEDGE_FRONT = 1.59, 0.68  # the sill under the windshield
LEFT_CABINET = ((0.085, 0.30), (0.070, 0.68), (0.140, 1.02), (1.50, 1.02))  # plan of its right and rear faces
LEFT_CABINET_Z = 1.74
KNEE = (-0.345, -1.020, 0.50, 1.525)  # x0, x1, back y, top z: the space for the operator's knees
SEAT = (-0.80, 1.235, 1.46)  # middle of the cushion, its top's height
WALL_WINDOW = (0.52, 1.17, 1.87, 2.80)  # x0, x1, z0, z1 of the window beside the cab door [PHOTO] commons_4415888, to 5 cm
BOX_AT = (-1.069, 0.857, 1.875)  # the door box at the console's right end

# ---------------------------------------------------------------- the atlas, 2048 x 1024
ATLAS = (2048, 1024)
CELL = 32
SWATCHES = {  # sRGB by eye on the 2017 and 2018 photos
    "wall": (180, 181, 172), "ceiling": (200, 199, 190), "ledge": (168, 169, 160), "console": (185, 178, 162), "console_edge": (212, 206, 192),
    "console_dark": (92, 84, 72), "frame": (173, 173, 163), "rubber": (24, 24, 24), "black": (20, 20, 21), "soft_black": (36, 36, 37),
    "steel": (172, 171, 167), "steel_bright": (186, 184, 178), "steel_dark": (98, 97, 94), "gap": (44, 41, 36), "inside": (112, 106, 94),
    "floor": (40, 39, 38), "seat_shell": (54, 56, 57), "red": (206, 30, 44), "guard_yellow": (178, 122, 34), "cap_black": (38, 48, 56),
    "key_blue": (38, 64, 156), "key_red": (104, 20, 32), "key_black": (26, 26, 30), "cap_red": (98, 22, 28), "cap_frame": (26, 23, 22),
    "key_cream": (206, 202, 178), "key_pink": (196, 168, 188), "key_mint": (158, 190, 178), "key_grey": (112, 118, 122),
    "orange": (222, 104, 26), "blue": (38, 118, 200), "mirror": (176, 180, 172), "grey_box": (92, 92, 90), "toggle": (150, 52, 36), "screw": (150, 146, 136),
    "amber": (196, 140, 52), "yellow": (232, 200, 32), "white": (232, 230, 222), "teal": (38, 74, 84),
    "navy": (40, 48, 66), "vinyl": (92, 100, 98), "shade": (17, 17, 18),  # the C car's seat, floor and window shade
}
BOXES = {  # (x0, y0, x1, y1) in pixels
    "face": (4, 40, 1179, 608), "panel": (4, 616, 1179, 809), "right": (1187, 40, 1575, 875),
    "cluster": (1583, 40, 2039, 222), "radio": (1583, 230, 2039, 384), "phones": (1583, 392, 1743, 526), "caution": (1751, 392, 1915, 526),
    "door_box": (1583, 534, 1749, 724), "grille": (1583, 732, 1903, 966),
    "paint": (4, 817, 404, 1017), "brushed": (412, 817, 668, 945), "mat": (676, 817, 804, 945),
    "manual": (1020, 817, 1179, 857),
}


def uv(px: float, py: float) -> tuple[float, float]:
    return px / ATLAS[0], 1 - py / ATLAS[1]


def swatch_uv(name: str) -> tuple[float, float]:
    row, col = divmod(list(SWATCHES).index(name), ATLAS[0] // CELL)
    return uv((col + 0.5) * CELL, (row + 0.5) * CELL)


assert len(SWATCHES) <= ATLAS[0] // CELL, "the plain colours have one row above the pictures"
