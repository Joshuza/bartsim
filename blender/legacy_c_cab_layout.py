"""Where everything is in the operator's cab of a legacy C car: what differs from the A car's (legacy_cab_layout.py), whose
console it shares. Plain numbers, used by legacy_c_cab.py inside Blender and by legacy_c_cab_atlas.py outside it.

[COMMONS] BART_C-car_control_panel.jpg, 8 July 2006, Arlen, CC BY 2.0: the places on the console's face, rectified from its corners
[350]     "Driving BART", youtube kD9Wks3bZSM, car 350, looked at only: three frames gave SHIFT and the room's figures
          (data/legacy/refs/cab/fit_c_console.py), across and along the car to 2 cm, in height to 5 cm
[ABC7]    youtube 9xm4M8TOu3I, a C car of 2019 or so, looked at only
More on each: data/legacy/CAB.md.
"""
from __future__ import annotations

import json

import legacy_cab_layout as A
import legacy_layout as L

LAMPS = json.loads((A.ROOT / "sim/src/legacyCabLampsC.js").read_text().split("export const LAMPS_C =", 1)[1].rsplit(";", 1)[0])

SHIFT = (-0.300, -0.085, -0.090)  # the console, from where the A car's stands [350]
EYE = (-1.10, 1.215, 2.16)  # over the seat, 1.17 m above the floor
LAMP_AT = (-1.00, 1.25, 2.95)  # GUESS: no picture shows the ceiling

# ---------------------------------------------------------------- the console's face, (u, v) [COMMONS]
KNOBS = ((0.076, 0.148, 0.0125), (0.191, 0.144, 0.0105), (0.347, 0.803, 0.0075), (0.587, 0.679, 0.0075))  # volume, channel, train length, contrast; and radius
VERIFY = (0.341, 0.645)
COMM_KEYS = [(0, 0), (1, 0), (2, 0), (0, 1), (2, 1), (0, 2), (2, 2), (0, 3), (1, 3), (2, 3)]
COMM_WORDS = ("TT", "TRANS", "", "TT-PA", "TEST", "PA", "POWER", "INT", "REL", "ATT\nSIG")
COMM_PITCH, COMM_FIRST, COMM_KEY = (0.0595, 0.1700), (0.0740, 0.3270), (0.0570, 0.0900)
COMM_SIDE = "key_black"
LIT_KEYS = {"power": (2, 2), "pa": (0, 2)}  # [350] 0:41: POWER glows a warm white, PA red
LCD_PLATE = (0.303, 0.592, 0.093, 0.499)  # the pale plate round the screen, 4 mm off the face
LCD_PLATE_H = 0.004
LCD, LCD_LIFT = (0.365, 0.531, 0.168, 0.425), LCD_PLATE_H + 0.0018
KEYPAD = (0.381, 0.542, 0.526, 0.853)
LEDS = (0.304, 0.372, 0.546, 0.586)
GUARDS = ((0.722, 0.226, 0.0165, 0.034, "yellow"), (0.818, 0.214, 0.0165, 0.034, "yellow"), (0.906, 0.188, 0.0150, 0.015, "cap_black"))  # radius, height
KEY_ROWS = [(0.697 + 0.0600 * k, 0.697 + 0.0600 * (k + 1), v0, v1) for v0, v1 in ((0.342, 0.458), (0.496, 0.612)) for k in range(4)]
BLANKS = [(0.700, 0.763, 0.645, 0.760), (0.764, 0.827, 0.645, 0.760)]
BIG_KEYS = {"key_blue": (0.842, 0.944, 0.657, 0.751), "key_red": (0.708, 0.819, 0.790, 0.892), "key_black": (0.842, 0.952, 0.788, 0.892)}

READY = (1.078, 1.124, -0.265, -0.165)  # the right block: a small black key, the red mushroom, a dark round button, the mode knob
STOP, DOA, MODE = (1.225, -0.215), (1.236, -0.060), A.MODE
MODE_LABELS = A.MODE_LABELS


def comm_key(col: int, row: int) -> tuple[float, float]:
    return COMM_FIRST[0] + COMM_PITCH[0] * col, COMM_FIRST[1] + COMM_PITCH[1] * row


# ---------------------------------------------------------------- the room
BACK = L.C_CAB_BACK
WALL_X = -0.50  # the cab's side of the wall to the passage: the edge of the doors in the car's front
POST_Y = 0.60  # [350] that wall ends here at a post; behind it is the door
DOOR = (0.605, 1.775, L.FLOOR_Z, 2.90)  # y0, y1, z0, z1 of the cab door, which has hinges at its rear edge [ABC7]
DOOR_GLASS = (0.70, 1.68, 1.42, 2.80)  # [ABC7] 1:02, its foot GUESS
SILL_Z = 1.84  # [350] the black top under the windshield, level with the top of the destination sign's box
SHELF = (0.44, 1.62)  # [350] the radio's shelf left of the console: its front edge's y and its height
STRIP_Y = 0.84  # [350] the upright screwed strip on the wall
SHADE = ((-0.655, 2.55), (-1.375, 2.55))  # the lower corners of the black shade, (x, z): [350] 2.50 to 2.59, [ABC7] level
ROD_STOP = (-1.385, 2.31)  # [350] x, z
MIRROR = ((-0.767, 0.525, 2.215), (-0.799, 0.602, 0.0), (0.150, 0.220))  # [350] middle, the way its width runs, size: fitted to three frames
MIRROR_HINGE = ((-0.545, 0.628), (2.075, 2.185))  # [350]
RADIO_AT = (-0.600, 0.470, 1.895)  # [350]
DISC_AT = (-0.546, 0.385, 1.975)  # [350] the round black pad on a stalk behind the radio
GRILLE = (0.87, 1.33)  # [COMMONS] y, z of the heater's slats low on the wall at the right
SEAT = (-1.10, 1.200, 1.40)

# [COMMONS] The paint, against the white of the mode labels beside it: a yellower cream than the A car's walls, and a console a
# third darker than the cream of its own plates. The ceiling, which no picture shows, takes the walls' hue.
PAINT = {"wall": (184, 181, 160), "frame": (177, 173, 153), "ledge": (172, 169, 149), "ceiling": (204, 199, 176),
         "console": (170, 163, 151), "console_edge": (182, 175, 162)}

BOXES = A.BOXES  # the C car's picture has the A car's divisions; two of them hold something else:
KNOB_BOX, BREAKER_BOX = "caution", "cluster"  # the top of the mode knob, and the breaker panel [ABC7]
