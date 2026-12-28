"""The dark name boards from before today's signs: near black, the name in light letters of Helvetica's kind set
wide apart. Some stations still have them beside the new ones: under the edge beams at 16th and 24th St they read
"16 STREET MISSION".

Measured on the full-size photo 24th St Mission 16, its camera solved from the piers and the platform's edge
(data/stations/signs_1215/beam_fit.py, mission_flat2.py). The Peninsula stations have their own, in small letters: their figures stand beside them below.

Imported by the station scripts that hang these boards. Its check runs without Blender: python3 blender/dark_boards.py
"""
from __future__ import annotations

from typing import NamedTuple

INCH = 0.0254
HALF = 0.07  # half the board's depth [PHOTO]
HANGER = 0.05  # [PHOTO] the dark blocks that hold it under the beam


class Board(NamedTuple):
    wide: float  # inches
    high: float
    long: float  # the name's length as a part of the width
    base: float  # the baseline, from the top, as a part of the height
    mid: float = 0.5  # the name's middle from the reader's left
    cap: float = 4.0  # a capital's height, inches
    second: tuple[str, float, float] | None = None  # a second line: its words, length and baseline, as parts like the first's
    weight: int = 700  # of the letters, a cut of pipeline/sign_fonts.py
    rim: float = 0.0  # a black rim round the board, inches


BOARDS = {
    "16 STREET MISSION": Board(108, 10, 0.632, 0.695, 0.49),  # [FIT] 24th_mission 16
    "24 STREET MISSION": Board(108, 10, 0.632, 0.695, 0.49),
    "19 STREET OAKLAND": Board(80, 9, 0.92, 0.72),  # [PHOTO] 19th_st 18: the proportions are measured; the letters as far apart as at 16th St
    "OAKLAND CITY CENTER - 12 ST": Board(113, 11, 0.96, 0.69),  # [PHOTO] 12th_st 10 and 11, as above
    "ASHBY": Board(33, 9.3, 0.60, 0.70, 0.45),  # [FILM] n 364 s, between two louvres of the ledge over the panels
    "DALY CITY": Board(84, 9.3, 0.429, 0.705, 0.511),  # [FIT] daly_city 4 (hang_flat.py)
    "MACARTHUR": Board(88, 9.2, 0.468, 0.710, 0.492),  # [FIT] macarthur 17
    "RICHMOND": Board(88, 9.2, 0.453, 0.700, 0.494),  # richmond 0: the name's place is measured, the size is MacArthur's [GUESS]
    "NORTH BERKELEY": Board(105, 10.5, 0.604, 0.69, 0.498, 4.0, None, 550, 1.0),  # [FIT] platform January 2026; the strokes and the rim [PHOTO] 2016 1 and 2
    "GLEN PARK": Board(81, 6, 0.39, 0.72, 0.51, 2.7),  # [FIT] evening light and from the escalator, March 2018: solved cameras, 2.0 to 2.1 m by 0.15 m (data/stations/climbs_1215/glen/strip_fit.py)
    "BALBOA PARK": Board(100, 9.3, 0.50, 0.70),  # [PHOTO] platform October 2026: the name's place is measured, the size is Daly City's letters [GUESS]
    # the stations of 1996 and 2003 write their names in small letters, the letters 0.09 of a capital farther apart than the font sets them
    "Colma": Board(72, 12, 0.354, 0.65, 0.526, 5.3),  # [FIT] Cab Cam s 339.4 and n 94.1
    "Millbrae": Board(72, 12, 0.46, 0.67, 0.5, 5.3),  # [CABCAM] n 1.3: the proportions are measured, the size is Colma's [GUESS]
    "South San Francisco": Board(72, 11.2, 0.90, 0.68, 0.5, 4.0),  # [PHOTO] platforms 20260813: the proportions are measured; 72 inches [GUESS]
    "San Francisco": Board(72, 13.7, 0.70, 0.46, 0.5, 4.4, ("International Airport", 0.96, 0.91)),  # [CABCAM] n 28.7, as above
}


def board(st, M, words: str, name: str, s: float, l: float, top: float, faces: tuple[int, ...], hang: float | None = None,
          across: bool = False) -> None:
    """One board along the track with its middle at (s, l) and its upper edge at top, lettered on the sides that look to
    +1 or -1 of l. hang: the height of what its two blocks hold on to. across: the board stands across the track and its
    faces look to +1 or -1 of s. Needs M.dark_board and M.dark_letters."""
    import sign_lettering as T
    import station_kit as K
    b = BOARDS[words]
    wide, high, rim, deep = b.wide * INCH, b.high * INCH, b.rim * INCH, HALF - 0.004

    def block(part: str, w: tuple[float, float], half: float, u: tuple[float, float]) -> None:
        along, deep = (s + w[0], s + w[1]) if not across else (s - half, s + half), (l - half, l + half) if not across else (l + w[0], l + w[1])
        K.box(st, f"{name}_{part}", along, deep, u, M.dark_board, crisp=True)

    block("board", (-wide / 2, wide / 2), HALF, (top - high, top))
    if b.rim:
        K.box(st, f"{name}_rim", *((s - wide / 2 - rim, s + wide / 2 + rim), (l - deep, l + deep)) if not across else ((s - deep, s + deep), (l - wide / 2 - rim, l + wide / 2 + rim)),
              (top - high - rim, top + rim), M.trim, crisp=True)
    for f in faces:
        for k, (line, long, base) in enumerate(((words, b.long, b.base), *((b.second,) if b.second else ()))):
            aside, out = (b.mid - 0.5) * wide, f * (HALF + 0.005)
            at = (s + out, l + f * aside) if across else (s - f * aside, l + out)
            T.line(st, f"{name}_words_{f}" + (f"_{k}" if k else ""), line, b.cap * INCH, (*at, top - base * high), f, M.dark_letters,
                   font=T.FONTS / f"Arimo-w{b.weight}.ttf", long=long * wide, word_gap=1.3 if words.isupper() else 1.0, across=across)
    if hang is not None:
        for k, w in enumerate((-0.27 * wide, 0.27 * wide)):
            block(f"hanger_{k}", (w - 0.05, w + 0.05), HANGER, (top, hang))


def check() -> None:
    for words, b in BOARDS.items():
        assert b.long / 2 + abs(b.mid - 0.5) < 0.485 and b.cap < b.base * b.high < b.high - 1, words


if __name__ == "__main__":
    check()
    print(len(BOARDS), "dark boards fit")
