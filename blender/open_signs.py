"""The boards hung across the platform at the open-air stations with a platform on each side of the tracks: the green Exit and Elevator boards and the black one with the trains. way_boards.py draws them.

sgn is a platform's side: the l direction (+1 or -1) away from its track. foot is the height of what a board hangs under.

[PHOTO] El Cerrito Plaza, "Platforms at El Cerrito Plaza station, July 2018" (the green boards, arrow and symbols on the side away
        from the track); West Oakland, "Blue Line train at West Oakland station, March 2025" (the number on the track's side).

Imported by build_station_west_oakland.py, daly_city_signs.py and el_cerrito_roof.py. Its checks run without Blender:
python3 blender/open_signs.py
"""
from __future__ import annotations

import way_boards as W

UNDER = 0.35  # [PHOTO] a board's middle under what it hangs from
# How brightly a board seen by day under an open roof glows, as way_boards' way_glow. Its light boxes are lit from
# inside (BART Facilities Standards 10 14 33), but by day the canopy's daylight on the face gives most of what one sees. At
# 1.4 the green read as neon at El Cerrito del Norte. [PHOTO] San Bruno's boards fit at
# 0.4 (52/145/92 in the photo); El Cerrito del Norte's in YouTube Az7z5Aj7YFo t12.5 are a mid green under the roof, 76/166/151.
DAY_GLOW = 0.4


def outer(sgn: int, reader: int) -> str:
    """Where the side away from the track is for someone who reads a face that looks to `reader` (+1 or -1 of s)."""
    return "right" if reader * sgn > 0 else "left"  # facing +s (reader -1), +l is on the left


def _green(st, M, name: str, words: str, squares: tuple[str, ...], s: float, l: float, foot: float, sgn: int, under: float,
           readers: tuple[int, ...], ahead: bool) -> None:
    M.way_glow = DAY_GLOW
    rows = {f: (W.Row(W.GREEN, words, squares, "up" if ahead else outer(sgn, f), outer(sgn, f), words == "Exit"),) for f in readers}
    W.board(st, M, name, rows, s, l, foot - under, wide=W.SHORT, row=W.ROW, hang=lambda _s, _l: foot)


def way_out(st, M, name: str, s: float, l: float, foot: float, sgn: int, *, under: float = UNDER, readers: tuple[int, ...] = (-1, 1),
            ahead: bool = False) -> None:
    """Exit and the stairs. ahead: the stairs lie straight on, else on the side away from the track."""
    _green(st, M, name, "Exit", ("stairs_down",), s, l, foot, sgn, under, readers, ahead)


def elevator(st, M, name: str, s: float, l: float, foot: float, sgn: int, *, under: float = UNDER) -> None:
    _green(st, M, name, "Elevator", ("elevator", "wheelchair"), s, l, foot, sgn, under, (-1, 1), False)


def trains(st, M, name: str, number: str, lines: tuple[str, ...], s: float, l: float, foot: float, sgn: int, *, under: float = UNDER,
           plane: bool = False) -> None:
    """The platform's number, on its track's side, and its trains."""
    M.way_glow = DAY_GLOW
    W.trains(st, M, name, number, lines, s, l, foot - under, toward=-sgn, plane=plane, hang=lambda _s, _l: foot)


def check() -> None:
    assert outer(1, -1) == "left" and outer(-1, -1) == "right" and outer(1, 1) == "right"
    assert UNDER > W.ROW / 2 + W.CASE_RIM
    assert DAY_GLOW < 1.0  # by day under a roof: never the subway's light boxes


if __name__ == "__main__":
    check()
    print("open_signs: checks passed")
