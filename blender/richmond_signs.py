"""Richmond's signs, all of them crisp parts.

[FILM]  Cab Cam northbound at 451.7 s and southbound at 2.2 s: on every lamp post a lit white board toward the nearer track and
        the old dark RICHMOND board on its other side; the white plates on two posts beyond track 2.
[PHOTO] Wikimedia Commons, data/reference/stations/richmond: "BART train at Richmond station, April 2018" (the two boards on a post
        with the dark tray between them, the black board at the canopy's end, a plate on posts), "Platform of Richmond BART station
        202511 01" (the white boards along the glazed strip).
[GUESS] Berryessa for Warm Springs, platform 1's board, and how far apart the plates stand.

Imported by build_station_richmond.py. Its checks run without Blender: python3 blender/richmond_signs.py
"""
from __future__ import annotations

import dark_boards
import lit_boards
import wall_names
import way_boards as W

INCH = 0.0254
NAME = "Richmond"
POST_BOARD = 2.95  # [PHOTO] the white board's middle over the platform
LIT_OFF, LIT_HALF = 0.28, 0.09  # [PHOTO] from the post's middle to the white box, and half the depth of that box
DARK_OFF = 0.24
HANG = 0.30  # [PHOTO] a hung board's middle under the channel
SOUTHBOUND = "Berryessa, Millbrae"


def _materials(M) -> None:
    """Colours the builder does not have."""
    import station_kit as K
    M.way_green_paint = (0.001, 0.054, 0.016)  # [PHOTO] MacArthur 2025: 1/75/29 in the photo, 61/217/117 in ours with the usual green, the whites alike
    M.way_glow = 0.2  # by day, as at MacArthur (no photo of a green board here)
    W._materials(M)
    if not hasattr(M, "dark_board"):
        M.dark_board = K.material("dark_board", (0.014, 0.014, 0.016), 0.5)
        M.dark_letters = K.material("dark_letters", (0.62, 0.62, 0.60), 0.5)
        M.plate = K.material("plate", (0.80, 0.80, 0.78), 0.5)
        M.plate_ink = K.material("plate_ink", wall_names.ink("richmond"), 0.5)


def post_boards(st, M, name: str, s: float, l: float, plat: float, out: int, climb: int) -> None:
    """The two boards on a lamp post at (s, l). out: the l direction of its nearer track; climb: the s direction of the stairs."""
    import station_kit as K
    _materials(M)
    u, half = plat + POST_BOARD, lit_boards.wide(NAME) / 2
    lit_boards.board(st, M, f"{name}_lit", NAME, s, l + out * LIT_OFF, u, to=climb, down=True, faces=(out,), escalator=True, half=LIT_HALF, wires=True)
    dark_boards.board(st, M, NAME.upper(), f"{name}_dark", s, l - out * DARK_OFF, u + 0.06, (-out,))
    K.box(st, f"{name}_tray", (s - half, s + half), tuple(sorted((l - out * (DARK_OFF - 0.05), l + out * (LIT_OFF - LIT_HALF)))), (u - 0.13, u + 0.03), M.dark_board, crisp=True)


def strip_boards(st, M, name: str, s: float, mid: float, half: float, under: float, climb: int) -> None:
    """The white boards hung along both sides of the glazed strip, each lit toward its own track. under: the channel's underside."""
    _materials(M)
    for f in (-1, 1):
        lit_boards.board(st, M, f"{name}_{'r' if f < 0 else 'l'}", NAME, s, mid + f * half, under - HANG, to=climb, down=True, faces=(f,), escalator=True,
                         hang=lambda _s, _l: under)


def end_board(st, M, name: str, number: str, side: int, s: float, l: float, ceiling: float, beam: float) -> None:
    """The black board at the canopy's end with a platform's number and its trains. side: the l direction of its track; beam: the
    height it hangs under."""
    _materials(M)
    W.trains(st, M, name, number, (SOUTHBOUND,), s, l, beam - 0.22, toward=side, plane=True, hang=lambda _s, _l: ceiling)


def way_down(st, M, name: str, s: float, l: float, under: float, reader: int) -> None:
    """The green board before the stair and the escalator. reader: the s side its reader comes from."""
    _materials(M)
    W.board(st, M, name, {reader: (W.Row(W.GREEN, "Exit", ("stairs_down", "escalator", "exit"), "down", "right", True, "Concourse"),)}, s, l, under - 0.36, hang=lambda _s, _l: under)


def fence_plate(st, M, name: str, s: float, l: float, foot: float, top: float, facing: int) -> None:
    """The white plate on two posts beyond a track."""
    _materials(M)
    wall_names.on_posts(st, "richmond", name, s, l, foot, top, facing, M)


def check() -> None:
    assert min(LIT_OFF - LIT_HALF, DARK_OFF - dark_boards.HALF) > 0.1, "the boards clear the post"
    assert POST_BOARD - lit_boards.HIGH / 2 > 2.6


if __name__ == "__main__":
    check()
    print("richmond_signs: checks passed")
