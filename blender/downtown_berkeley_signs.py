"""The signs over Downtown Berkeley's platform (build_station_downtown_berkeley.py): the pale blue station boards, black platform boards, the red LED boards' cases and the dark BERKELEY plates over both tracks.

All of it is drawn "crisp": it lights itself and stays out of the baked light, so it can change without a new bake
(BAKE_CHUNKS=none, station_baking.py). The green Exit and Elevator boards are way_boards'; the Exit boards' rods
are the one baked part and stay where they were.

Sources, Wikimedia Commons and BART's Cab Cam:
  [PHOTO]  "Elevator on platform at Downtown Berkeley station, December 2020": green boards with white symbols; a white board with the station's name in black along the platform. "... June 2019": dark grey plates
           with BERKELEY over each edge, their face toward the platform.
  [CABCAM] yYVpPqd66FA, 378.5 s: green boards across the platform, dark plates over the edge by our track.
  [VISIT]  downtown_berkeley_fittings.py: the pale blue lit station boards with symbols and arrows, "1 Richmond" and
           "2 Berryessa, Daly City, Millbrae" in white on black, the LED boards' hoods with PLATFORM 1 under the words.
  [ASSUMED] where the station and platform boards hang, beyond the ones in the photos.
"""
from __future__ import annotations

import downtown_berkeley_fittings as Fit
import sign_lettering as T
import station_kit as K

# [FIT] data/stations/signs_1215/solve_hung.py and solve_edge.py: the signs' sizes from the visit's photos, with cameras found
# from the south wall and the track wall.
PLATE = (2.2, 0.235)  # [FIT] a BERKELEY plate's length and height
PLATE_EVERY, FIRST_PLATE = 8.1, 1.6  # [FIT] good to about a metre: from one plate to the next, and from the south wall to the first one's middle
PLATE_OUT, PLATE_DROP = 0.80, 0.07  # [FIT] over the track, this far from the platform's edge; its top under the ceiling line
WHITE_LONG, WHITE_HIGH = 3.3, 0.33  # [FIT] the lit pane of a station board
WHITE_HALF = WHITE_HIGH / 2 + 0.035  # half its height with the frame
PLATFORM_HIGH = 0.245  # [FIT] a black platform board's face; its letters are 4 inches high
PLATFORM_LONG = {"richmond": 1.70, "south": 3.64}  # [FIT]
LED_WIDE, LED_HALF = 1.9, 0.30  # [VISIT] an LED board's case


def hung(st: K.Station, M, name: str, at: list[tuple[float, float]], u: float, ceiling: float) -> None:
    """Dark rods from the ceiling down to a board's top."""
    for k, (s, l) in enumerate(at):
        K.box(st, f"{name}_rod_{k}", (s - 0.012, s + 0.012), (l - 0.012, l + 0.012), (u, ceiling), M.sign_dark, crisp=True)


def stems(st: K.Station, M, name: str, at: list[tuple[float, float]], u: float, ceiling: float) -> None:
    """[VISIT] IMG_4236 and 4240: short black stems with a ball at both ends under a round cap, from the ceiling to a sign's top."""
    long = ceiling - u
    for k, (s, l) in enumerate(at):
        outline = [(0.055, long), (0.055, long - 0.05), (0.014, long - 0.055), (0.03, long - 0.09), (0.014, long - 0.12), (0.014, 0.07), (0.032, 0.035), (0.012, 0.0)]
        K.lathe(st, f"{name}_stem_{k}", outline, s, l, u, M.sign_dark, steps=6, crisp=True)


def station_board(st: K.Station, M, name: str, s: float, l: float, u: float, ceiling: float, stairs: bool) -> None:
    """[VISIT] A pale blue lit board along the platform in a black case: the station's name, and the symbols with arrows that
    point north on both faces, where the elevator is. stairs: one with an arrow to the stairs south of it too."""
    K.box(st, f"{name}_frame", (s - WHITE_LONG / 2 - 0.035, s + WHITE_LONG / 2 + 0.035), (l - 0.10, l + 0.10), (u - WHITE_HALF, u + WHITE_HALF), M.sign_dark, crisp=True)
    for face in (-1, 1):
        slot = ("station_right" if face < 0 else "station_left") + ("_stairs" if stairs else "")
        Fit.picture(st, f"{name}_{face}", slot, (s, l + face * 0.104, u), (WHITE_LONG, WHITE_HIGH), M.boards, along=face)
    stems(st, M, name, [(s - 1.0, l), (s + 1.0, l)], u + WHITE_HALF, ceiling)


def platform_board(st: K.Station, M, name: str, slot: str, s: float, l: tuple[float, float], u: float, ceiling: float) -> None:
    """[VISIT] a black board across the platform, over l, with a track's number and where its trains go, read from both ways."""
    (l0, l1), half = l, PLATFORM_HIGH / 2
    K.box(st, f"{name}_case", (s - 0.11, s + 0.11), l, (u - half - 0.01, u + half + 0.025), M.sign_dark, crisp=True)
    for face in (-1, 1):
        Fit.picture(st, f"{name}_{face}", slot, (s + face * 0.114, (l0 + l1) / 2, u), (l1 - l0, PLATFORM_HIGH), M.boards, across=face)
    stems(st, M, name, [(s, l0 + 0.22 * (l1 - l0)), (s, l1 - 0.22 * (l1 - l0))], u + half + 0.025, ceiling)


def led_board(st: K.Station, M, name: str, number: int, s: float, l: float, u: float, ceiling: float) -> None:
    """[VISIT] a red LED board across the platform: a black case with a hood over each face, PLATFORM and its number
    in white under the words, and a cream underside. The words themselves come from the sim (platformSigns.js)."""
    l0, l1 = l - LED_WIDE / 2, l + LED_WIDE / 2
    K.box(st, f"{name}_case", (s - 0.12, s + 0.12), (l0, l1), (u - LED_HALF, u + LED_HALF), M.sign_dark, crisp=True)
    K.box(st, f"{name}_hood", (s - 0.24, s + 0.24), (l0, l1), (u + LED_HALF - 0.02, u + LED_HALF + 0.02), M.sign_dark, crisp=True)
    K.box(st, f"{name}_under", (s - 0.20, s + 0.20), (l0, l1), (u - LED_HALF - 0.03, u - LED_HALF), M.cream, crisp=True)
    for k, ll in enumerate((l0, l1)):  # the hood's cheeks
        K.box(st, f"{name}_cheek_{k}", (s - 0.22, s + 0.22), (ll - 0.012, ll + 0.012), (u - LED_HALF, u + LED_HALF), M.sign_dark, crisp=True)
    for k, face in enumerate((-1, 1)):
        x = s + face * 0.125
        K.box(st, f"{name}_face_{k}", (x - 0.004, x + 0.004), (l0 + 0.10, l1 - 0.10), (u - 0.15, u + 0.20), M.led, crisp=True)
        T.line(st, f"{name}_text_{k}", f"PLATFORM {number}", 0.05, (s + face * 0.124, l - face * (LED_WIDE / 2 - 0.15 - 0.24), u - 0.27), face, M.ink_light, font=T.OLD_FONT, long=0.48, across=True)  # [VISIT] IMG_4251: 2 inch letters by the lower left corner
    hung(st, M, name, [(s, l - 0.6), (s, l + 0.6)], u + LED_HALF, ceiling)


def edge_plates(st: K.Station, M, s: tuple[float, float], edges: tuple[float, float], ceiling: float, under) -> None:
    """[VISIT] IMG_4241, 4242 and 4250: dark grey boxes with BERKELEY in white along both edges (right, left), over the track on
    two thin rods from the vault. under(d): the vault's height d metres from the platform's edge. Both sides carry the name [GUESS]."""
    (long, high), top, half = PLATE, ceiling - PLATE_DROP, 0.05
    for k in range(int((s[1] - s[0] - FIRST_PLATE) / PLATE_EVERY) + 1):
        at = s[0] + FIRST_PLATE + k * PLATE_EVERY
        for side, edge, inward in (("r", edges[0], 1), ("l", edges[1], -1)):
            l = edge - inward * PLATE_OUT
            K.box(st, f"plate_{side}_{k}", (at - long / 2, at + long / 2), (l - half, l + half), (top - high, top), M.edge_plate, crisp=True)
            for face in (-1, 1):  # the letters 6 mm off the plate: pipeline/check_flicker.py takes up to 4.5 mm as one plane
                T.line(st, f"plate_text_{side}_{k}_{face}", "BERKELEY", 0.1016, (at, l + face * (half + 0.006), top - 0.73 * high), face, M.ink_light, font=T.OLD_FONT, long=0.887)
            hung(st, M, f"plate_{side}_{k}", [(at - 0.30 * long, l), (at + 0.30 * long, l)], top, under(PLATE_OUT))
