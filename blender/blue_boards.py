"""BART's blue elevator signs from before today's green ones, all of them crisp parts: the light blue board on two rods
with the word, two symbols and an arrow in pale squares, the same board fixed flat on a face along the track, and the dark blue
plate on a wall.

[PHOTO] Wikimedia Commons: "Platform elevator at South San Francisco station, December 2020" (both boards, flat enough to measure the
        places on), "Platform at South San Francisco station facing south, June 2018" (the board flat on each lamp channel), "MacArthur BART Station platform" (the plate, small: two symbols, ELEVATOR and a second line under it).
        The board's size from the same photo with its camera solved (data/stations/signs_1215/ssf_blue_place.py): 1.52 by 0.28 m.
[GUESS] CONCOURSE on the plate's second line, which the photo does not show well enough to read.

`python3 blender/blue_boards.py` draws the symbols and runs the checks.
"""
from __future__ import annotations

from pathlib import Path

INCH = 0.0254
WIDE, HIGH, HALF = 60 * INCH, 11 * INCH, 0.06
TILE = 0.114 * WIDE  # [PHOTO] a square's side, and the middles of the three from the arrow's end
PLACES = {"arrow": 0.105, "elevator": 0.251, "wheelchair": 0.399}
WORD, CAPITAL = (0.522, 0.893), 0.29 * HIGH  # where the word lies, from the arrow's end
PLATE_WIDE, PLATE_HIGH, PLATE_THICK = 48 * INCH, 12 * INCH, 0.015
PRINT_OFF = 0.009  # words and squares stand this far off a flat board, over what the web copy rounds away
KINDS = ("arrow", "elevator", "wheelchair", "elevator_dark", "wheelchair_dark")
SYMBOLS = Path(__file__).resolve().parent.parent / "data" / "stations" / "signs" / "blue_symbols.png"
PIXELS = 192
BOARD, PLATE = (0.075, 0.27, 0.66), (0.020, 0.065, 0.42)  # linear colours
FADED = (0.035, 0.085, 0.20)  # [PHOTO, Millbrae 2026] a duller, darker blue, read against the white squares beside it
PAPER, NAVY, PALE, DARK = (214, 222, 222), (28, 52, 110), (196, 208, 240), (38, 72, 172)  # of the pictures


def _elevator(p, ink) -> None:
    """The old drawing: a car in outline with three people, two arrows over it."""
    p.line([(0.28, 0.42), (0.72, 0.42), (0.72, 0.86), (0.28, 0.86), (0.28, 0.42)], 0.04, ink)
    p.arrow(0.39, 0.14, 0.33, True, ink)
    p.arrow(0.61, 0.14, 0.33, False, ink)
    for x in (0.39, 0.50, 0.61):
        p.dot(x, 0.54, 0.030, ink)
        p.line([(x, 0.60), (x, 0.74)], 0.062, ink)


def _wheelchair(p, ink) -> None:
    """The old drawing in thin lines."""
    p.dot(0.36, 0.17, 0.052, ink)
    p.line([(0.37, 0.24), (0.40, 0.56), (0.62, 0.56), (0.72, 0.80), (0.82, 0.76)], 0.042, ink)
    p.line([(0.39, 0.40), (0.58, 0.40)], 0.036, ink)
    from sign_symbols import FINE
    p.d.arc([v * FINE for v in (0.20, 0.44, 0.64, 0.88)], 20, 250, fill=ink, width=round(0.040 * FINE))


def _arrow(p, ink) -> None:
    p.line([(0.24, 0.50), (0.96, 0.50)], 0.085, ink, False)
    p.line([(0.54, 0.17), (0.20, 0.50), (0.54, 0.83)], 0.085, ink, False)


def draw_symbols() -> None:
    """All squares side by side; what lies behind their round corners is the board's blue."""
    from PIL import Image, ImageDraw

    import sign_symbols as Y
    page = Image.new("RGB", (PIXELS * len(KINDS), PIXELS))
    for k, kind in enumerate(KINDS):
        dark = kind.endswith("_dark")
        p = Y._Pen(DARK if dark else PAPER)
        {"arrow": _arrow, "elevator": _elevator, "wheelchair": _wheelchair}[kind.removesuffix("_dark")](p, PALE if dark else NAVY)
        mask = Image.new("L", (Y.FINE, Y.FINE), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, Y.FINE - 1, Y.FINE - 1), 0.04 * Y.FINE, fill=255)
        out = Image.new("RGB", (Y.FINE, Y.FINE), DARK if dark else (78, 142, 212))
        out.paste(p.img, (0, 0), mask)
        page.paste(out.resize((PIXELS, PIXELS), Image.LANCZOS), (k * PIXELS, 0))
    SYMBOLS.parent.mkdir(exist_ok=True)
    page.save(SYMBOLS)


def _materials(M, paint: tuple = BOARD) -> None:
    import station_kit as K
    if not hasattr(M, "blue_board"):
        M.blue_board = K.material("blue_board", paint, 0.5, emit=0.25)
        M.blue_plate = K.material("blue_plate", PLATE, 0.5)
        M.blue_white = K.material("blue_white", (0.80, 0.82, 0.82), 0.5, emit=0.25)
        M.blue_symbols = K.material("blue_symbols", (1, 1, 1), 0.5, tex=SYMBOLS)


def _square(st, M, name: str, kind: str, place, right: int, w: float, u: float, side: float, mirrored: bool = False) -> None:
    """One square with its middle w from the board's middle toward +l or +s. place(w) gives (s, l) on the face; right: the reader's right."""
    import sign_symbols as Y
    import station_kit as K
    (s0, l0), (s1, l1) = place(w - right * side / 2), place(w + right * side / 2)
    K.picture(st, name, (st.x(s0), l0, u + side / 2), (st.x(s1) - st.x(s0), l1 - l0, 0), (0, 0, -side), M.blue_symbols, uv=Y.part(KINDS, kind, mirrored))


def board(st, M, name: str, s: float, l: float, u: float, to: int, hang, faces: tuple[int, ...] = (-1, 1), paint: tuple = BOARD) -> None:
    """The light blue board across the platform with its middle at (s, l, u), read from +s and -s. to: the l direction of the elevator.
    hang(s, l): the height of what its two rods hang from. paint: the board's linear colour, one per station. Needs M.trim."""
    import sign_lettering as T
    import station_kit as K
    import way_boards
    _materials(M, paint)
    K.box(st, f"{name}_board", (s - HALF, s + HALF), (l - WIDE / 2, l + WIDE / 2), (u - HIGH / 2, u + HIGH / 2), M.blue_board, crisp=True)
    for f in faces:
        right, on = f, s + f * (HALF + 0.006)  # looking at a face that looks to +s, +l is at the reader's right
        place = lambda w, on=on: (on, l + w)  # noqa: E731
        for kind, part in PLACES.items():
            _square(st, M, f"{name}_{kind}_{f}", kind, place, right, to * (0.5 - part) * WIDE, u, TILE, mirrored=kind == "arrow" and to == right)
        middle = to * (0.5 - sum(WORD) / 2) * WIDE
        T.line(st, f"{name}_word_{f}", "Elevator", CAPITAL, (on, l + middle, u - CAPITAL / 2), f, M.blue_white, font=T.OLD_FONT, long=(WORD[1] - WORD[0]) * WIDE, across=True)
    way_boards.rods(st, M, name, [(s, l + w * WIDE) for w in (-0.35, 0.35)], u + HIGH / 2, hang)


def flat(st, M, name: str, s: float, face: float, facing: int, u: float, to: int) -> None:
    """The light blue board fixed flat on a face along the track, with its middle at (s, u): face is that face's l, facing the l
    direction it looks to, to the s direction of the elevator, where the squares and the arrow go."""
    import sign_lettering as T
    import station_kit as K
    _materials(M)
    right, on = -facing, face + facing * (PLATE_THICK + PRINT_OFF)  # looking at a face that looks to +l, +s is at the reader's left
    K.box(st, f"{name}_board", (s - WIDE / 2, s + WIDE / 2), tuple(sorted((face, face + facing * PLATE_THICK))), (u - HIGH / 2, u + HIGH / 2), M.blue_board, crisp=True)
    for kind, part in PLACES.items():
        _square(st, M, f"{name}_{kind}", kind, lambda w: (s + w, on), right, to * (0.5 - part) * WIDE, u, TILE, mirrored=kind == "arrow" and to == right)
    middle = to * (0.5 - sum(WORD) / 2) * WIDE
    T.line(st, f"{name}_word", "Elevator", CAPITAL, (s + middle, on, u - CAPITAL / 2), facing, M.blue_white, font=T.OLD_FONT, long=(WORD[1] - WORD[0]) * WIDE)


def plate(st, M, name: str, s: float, wall: float, facing: int, top: float) -> None:
    """The dark blue plate on a wall along the track, read from the side it faces. wall: the wall's l; top: the plate's upper edge."""
    import sign_lettering as T
    import station_kit as K
    _materials(M)
    u, on, right = top - PLATE_HIGH / 2, wall + facing * (PLATE_THICK + PRINT_OFF), -facing
    K.box(st, f"{name}_plate", (s - PLATE_WIDE / 2, s + PLATE_WIDE / 2), tuple(sorted((wall, wall + facing * PLATE_THICK))), (top - PLATE_HIGH, top), M.blue_plate, crisp=True)
    for k, kind in enumerate(("elevator_dark", "wheelchair_dark")):
        _square(st, M, f"{name}_{kind}", kind, lambda w: (s + w, on), right, right * (-0.5 + 0.115 + 0.19 * k) * PLATE_WIDE, u, 0.18 * PLATE_WIDE)
    for words, up, cap in (("ELEVATOR", 0.20, 0.23 * PLATE_HIGH), ("CONCOURSE", -0.22, 0.18 * PLATE_HIGH)):  # the longer word is smaller, so that both end together
        T.line(st, f"{name}_{words}", words, cap, (s + right * 0.20 * PLATE_WIDE, on, u + up * PLATE_HIGH - cap / 2), facing, M.blue_white, font=T.OLD_FONT, long=0.46 * PLATE_WIDE)


def check() -> None:
    draw_symbols()
    from PIL import Image
    assert Image.open(SYMBOLS).size == (PIXELS * len(KINDS), PIXELS)
    ends = [(v * WIDE - TILE / 2, v * WIDE + TILE / 2) for v in PLACES.values()]
    assert all(a[1] < b[0] for a, b in zip(ends, ends[1:])) and ends[-1][1] < WORD[0] * WIDE, "the squares and the word do not touch"
    assert TILE < HIGH


if __name__ == "__main__":
    check()
    print("blue_boards: checks passed")
