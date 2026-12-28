"""Daly City's signs, all of them crisp parts.

[PHOTO] Wikimedia Commons, data/reference/stations/daly_city, August 2026 and January 2026: the old dark DALY CITY boards on the
        long beam's sides in the open ("Platforms 1 and 2 of Daly City station 20260813"); lit white boards there under the roof, with
        symbols at one end or at both ("... south 20260809", "Platform 3 ... south 20260809"); a green Exit board beside the red
        words just past each end of the roofs ("Platform 3 of Daly City station 20260813", "BART trains at Daly City January 2026").
[GUESS] how the boards are shared out along the beam, and the green boards over the heads of the ways down.

Imported by build_station_daly_city.py and daly_city_hall.py. Its checks run without Blender: python3 blender/daly_city_signs.py
"""
from __future__ import annotations

from types import SimpleNamespace

import dark_boards
import lit_boards
import open_signs
import way_boards as W

NAME = "Daly City"
BEAM_HALF = 0.17  # daly_city_roof.long_beam
PLATE_TOP = 3.55  # [PHOTO] the elevator plates' upper edge, just under the column's head
LIT_U, DARK_TOP = 4.07, 4.16  # [PHOTO] the white board's middle and the dark one's upper edge: both just clear the lamps under them


def _materials(M) -> SimpleNamespace:
    """The station's own with black cases; its trim is the grey of the red boards' cases."""
    import station_kit as K
    if not hasattr(M, "board_set"):
        M.board_set = SimpleNamespace(**{**vars(M), "trim": M.rubber, "dark_board": K.material("dark_board", (0.014, 0.014, 0.016), 0.5),
                                         "dark_letters": K.material("dark_letters", (0.62, 0.62, 0.60), 0.5)})
    return M.board_set


def between(s: float, first: float, every: float) -> float:
    """The middle between two cross beams that is nearest to s; first: the first beam's middle."""
    return first + every * (round((s - first) / every - 0.5) + 0.5)


def ends(s: float, lift: float, ways: list[float]) -> tuple[int, bool]:
    """Which way the elevator is from s, and whether there are stairs the other way too."""
    to = 1 if lift > s else -1
    return to, any((way - s) * to < 0 for way in ways)


def lit(st, M, name: str, s: float, l: float, sides: tuple[int, ...], lift: float, ways: list[float]) -> None:
    """A white board on each wanted side of the long beam (+1 or -1 of l)."""
    to, back = ends(s, lift, ways)
    for f in sides:
        lit_boards.board(st, _materials(M), f"{name}_{f}", NAME, s, l + f * (BEAM_HALF + lit_boards.CASE_HALF), LIT_U, to=to, down=True, faces=(f,), escalator=True,
                         back=("stairs",) if back else ())


def dark(st, M, name: str, s: float, l: float, sides: tuple[int, ...]) -> None:
    for f in sides:
        dark_boards.board(st, _materials(M), NAME.upper(), f"{name}_{f}", s, l + f * (BEAM_HALF + dark_boards.HALF), DARK_TOP, (f,))


def way_down(st, M, name: str, s: float, l: float, beam: float, reader: int, escalator: bool) -> None:
    """The green board over the head of a way down, read by someone who walks up to it."""
    M = _materials(M)
    M.way_glow = open_signs.DAY_GLOW  # by day under the roof, as every open-air board
    row = W.Row(W.GREEN, "Exit", ("escalator" if escalator else "stairs_down",), "down", "left", True)
    W.board(st, M, name, {reader: (row,)}, s, l, beam - open_signs.UNDER, wide=W.SHORT, row=W.ROW, hang=lambda _s, _l: beam)


def roof_end(st, M, name: str, s: float, l: float, beam: float, sgn: int, reader: int) -> None:
    """The green board beside the red words past the roof's end, for someone in the open. sgn: the l direction away from the track."""
    open_signs.way_out(st, _materials(M), name, s, l, beam, sgn, readers=(reader,), ahead=True)


def elevator_plate(st, M, name: str, s: float, face: float, facing: int, lift: float) -> None:
    """[PHOTO] "Platform 3 of Daly City station 20260813": a blue plate on a column, two symbols, ELEVATOR and an arrow. face: the column's
    side, facing the l direction it looks to; lift: where the elevator stands."""
    import blue_boards as B
    import sign_lettering as T
    import station_kit as K
    B._materials(M)
    right, on, side = -facing, face + facing * (B.PLATE_THICK + B.PRINT_OFF), 0.125
    K.box(st, f"{name}_plate", (s - 0.21, s + 0.21), tuple(sorted((face, face + facing * B.PLATE_THICK))), (PLATE_TOP - 0.45, PLATE_TOP), M.blue_plate, crisp=True)
    place = lambda w: (s + w, on)  # noqa: E731
    for kind, w in (("elevator_dark", -0.095), ("wheelchair_dark", 0.095)):
        B._square(st, M, f"{name}_{kind}", kind, place, right, right * w, PLATE_TOP - 0.10, side)
    T.line(st, f"{name}_word", "ELEVATOR", 0.052, (s, on, PLATE_TOP - 0.255), facing, M.blue_white, font=T.OLD_FONT, long=0.34)
    to = 1 if lift > s else -1
    B._square(st, M, f"{name}_arrow", "arrow", place, right, 0.0, PLATE_TOP - 0.355, side, mirrored=to == right)


def check() -> None:
    assert between(10.1, 0.0, 4.0) == 10.0 and between(8.1, 0.0, 4.0) == 10.0
    assert ends(5.0, 9.0, [7.0]) == (1, False) and ends(5.0, 1.0, [7.0]) == (-1, True)


if __name__ == "__main__":
    check()
    print("daly_city_signs: checks passed")
