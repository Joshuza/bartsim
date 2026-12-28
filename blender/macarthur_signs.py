"""MacArthur's signs, all of them crisp parts.

[FILM]  Cab Cam southbound, stopped at 111.0 s: a pair of lit white boards round every lamp pole, along the track, and the white
        plates on two posts by track 2's fence. Northbound at 334.9 s: the black "Richmond 1" board and the dark name board on
        the side of the north block.
[PHOTO] Wikimedia Commons, data/reference/stations/macarthur: "Southbound trains at MacArthur station" (the board over the stair, the
        white board along the track over it and the one over the elevator), "Antioch train arriving, January 2019" (PLATFORM 4 under
        the red words), "MacArthur BART Station platform" (the dark name board and the blue plates on a block).
[GUESS] "Berryessa, Millbrae" on the other island's boards, as Ashby writes it.

Imported by build_station_macarthur.py. Its checks run without Blender: python3 blender/macarthur_signs.py
"""
from __future__ import annotations

import blue_boards
import dark_boards
import lit_boards
import sign_lettering as T
import wall_names
import way_boards as W

INCH = 0.0254
NAME = "MacArthur"
POST_BOARD = 2.75  # [FILM] a pole board's middle over the platform
POST_OFF, POST_HALF = 0.23, 0.06  # [FILM] the two boxes stand clear of the 0.2 m pole, with a grey tray between them
TRAY_HIGH = 0.17
HANG = 0.72  # [PHOTO] a hanging board's middle under the slats' upper edge
BLOCK_BOARD = 2.95  # [FILM] the upper edge of the dark board on a block, over the platform
THERE = {0: ("Berryessa, Millbrae", ("4", "2")), 1: ("Antioch, Richmond", ("3", "1"))}  # the other island's trains and platforms, by island
PLATFORMS = {0: {-1: "1", 1: "3"}, 1: {-1: "4", 1: "2"}}  # by island and side
TRAINS = {"1": "Richmond", "3": "Antioch", "4": "San Francisco", "2": "Millbrae"}  # [FILM] Richmond 1, [PHOTO] Antioch; [GUESS] the others


def _materials(M) -> None:
    """Colours the builder does not have."""
    import station_kit as K
    M.way_green_paint = (0.001, 0.054, 0.016)  # [PHOTO] MacArthur 2025: 1/75/29 in the photo, 61/217/117 in ours with the usual green, the whites alike
    M.way_glow = 0.2  # [PHOTO] 2025: by day the green is dark, a tenth of the white letters' light; daylight on the board gives most of it
    W._materials(M)
    if not hasattr(M, "dark_board"):
        M.dark_board = K.material("dark_board", (0.014, 0.014, 0.016), 0.5)
        M.dark_letters = K.material("dark_letters", (0.62, 0.62, 0.60), 0.5)
        M.plate = K.material("plate", (0.80, 0.80, 0.78), 0.5)
        M.plate_ink = K.material("plate_ink", wall_names.ink("macarthur"), 0.5)
        M.tray = K.material("board_tray", (0.42, 0.43, 0.43), 0.6)


def pole_boards(st, M, name: str, s: float, l: float, plat: float, climb: int) -> None:
    """The pair of white boards round a lamp pole at (s, l), each read from its own track. climb: the s direction of the stairs."""
    import station_kit as K
    _materials(M)
    u, half = plat + POST_BOARD, lit_boards.wide(NAME) / 2
    for f in (-1, 1):
        lit_boards.board(st, M, f"{name}_{'r' if f < 0 else 'l'}", NAME, s, l + f * POST_OFF, u, to=climb, down=True, faces=(f,), escalator=True, half=POST_HALF, wires=True)
    inner = POST_OFF - POST_HALF  # The tray meets the boards' backs and stops there
    K.box(st, f"{name}_tray", (s - half, s + half), (l - inner, l + inner), (u + lit_boards.HIGH / 2 - TRAY_HIGH, u + lit_boards.HIGH / 2), M.tray, crisp=True)


def fence_plate(st, M, name: str, s: float, l: float, foot: float, top: float, facing: int) -> None:
    """The white plate on two posts beside an outer track."""
    _materials(M)
    wall_names.on_posts(st, "macarthur", name, s, l, foot, top, facing, M)


def way_down(st, M, name: str, island: int, s: float, l: float, ceiling: float, reader: int, escalator: bool,
             rods: float | None = None) -> None:
    """The board over a stair or an escalator, for someone who comes to it. reader: the side of it (+1 or -1 of s) they come from.
    rods: the height its rods reach, the ceiling if not given (under the slats, so that they do not pass through one)."""
    _materials(M)
    words, platforms = THERE[island]
    rows = (W.Row(W.GREEN, "Exit", ("escalator" if escalator else "stairs_down", "exit"), "down", "right", True, "Concourse"),
            W.Row(W.BLACK, words, platforms, "down"))
    W.board(st, M, name, {reader: rows}, s, l, ceiling - HANG, hang=lambda _s, _l: ceiling if rods is None else rods)


def elevator(st, M, name: str, island: int, s: float, l: float, plat: float, facing: int) -> None:
    """The board on the end of the elevator's block, over the stair. [PHOTO] three squares, and the names in the order of their numbers;
    by the pitch of the squares the board is 96 inches long."""
    _materials(M)
    words, platforms = THERE[island]
    rows = (W.Row(W.GREEN, "Elevator to Concourse", ("elevator", "exit", "wheelchair"), None, "left"),
            W.Row(W.BLACK, ", ".join(reversed(words.split(", "))), platforms[::-1], None, "left"))
    W.board(st, M, name, {facing: rows}, s + facing * (W.CASE_HALF - 0.04), l, plat + 2.50, wide=W.LONG, row=W.ROW)


def over_stair(st, M, name: str, s: float, l: float, ceiling: float, block: int) -> None:
    """The white name board along the track over the stair, between the stair's own board and the elevator's block, at the right
    hand of someone who comes to them (flattened from the photo: it begins where the stair board ends, 1.1 m from the middle). block: the s direction of the block."""
    _materials(M)
    lit_boards.board(st, M, name, NAME, s - block * 4.3, l - block * 1.1, ceiling - HANG, to=block, down=True, escalator=True, back=("", "stairs"), face=lit_boards.WIDE, hang=lambda _s, _l: ceiling)


def platform_board(st, M, name: str, island: int, side: int, s: float, l: float, ceiling: float, rods: float | None = None) -> None:
    """The black board with a platform's number and where its trains go. rods: as for way_down."""
    _materials(M)
    number = PLATFORMS[island][side]
    W.trains(st, M, name, number, (TRAINS[number],), s, l, ceiling - HANG, toward=side, hang=lambda _s, _l: ceiling if rods is None else rods)


def red_label(st, M, name: str, island: int, side: int, s: float, l: tuple[float, float], u: float) -> None:
    """PLATFORM and its number in small white letters under the words of a red board (station_open.led_board), by the reader's
    lower left corner. l: from where to where the case reaches; u: its middle."""
    _materials(M)
    long = 0.36  # [PHOTO] August 2019: a quarter of the board
    for f in (-1, 1):
        left = (l[0] if f > 0 else l[1]) + f * (0.10 + long / 2)  # looking at a face that looks to +s, +l is at the reader's right
        T.line(st, f"{name}_label_{f}", f"PLATFORM {PLATFORMS[island][side]}", 0.045, (s + f * 0.093, left, u - 0.232), f, M.way_white, font=T.OLD_FONT, long=long, across=True)


def block_boards(st, M, name: str, s: float, l: float, half: float, plat: float, elevator_plate: bool) -> None:
    """The dark name board on both long sides of a tiled block, and under it the blue plate where the block has the elevator."""
    _materials(M)
    for f in (-1, 1):
        dark_boards.board(st, M, "MACARTHUR", f"{name}_{f}", s, l + f * (half + dark_boards.HALF), plat + BLOCK_BOARD, (f,))
        if elevator_plate:
            blue_boards.plate(st, M, f"{name}_blue_{f}", s, l + f * half, f, plat + BLOCK_BOARD - 0.25)


def check() -> None:
    assert POST_OFF - POST_HALF > 0.11, "the boxes clear the pole"
    assert POST_BOARD - lit_boards.HIGH / 2 - lit_boards.CASE_RIM > 2.5
    assert set(PLATFORMS[0].values()) | set(PLATFORMS[1].values()) == set(TRAINS)


if __name__ == "__main__":
    check()
    print("macarthur_signs: checks passed")
