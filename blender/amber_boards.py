"""The black boards that show the way at the Peninsula stations: EXIT in wide-set amber capitals with an
arrow cut out of an amber square, and the trains' boards in white. They hang across the platform, or run along it.

[PHOTO] South San Francisco ("Platforms ... 20260813", "Platform ... facing south, June 2018", "South end ... December 2020" for
        the emergency door, and the Cab Cam, n 75.8), San Francisco International Airport ("Platforms 1 and 2 ... 20260"),
        Millbrae ("Platforms 1 and 2 ... south in August 2026").
        North Berkeley ("2016 2" and "3", "platform January 2026", "Platform elevator ... April 2018"), with boards 10 inches high.
[GUESS] the size: a foot high like the name boards of the same stations. The proportions are measured.
"""
from __future__ import annotations

import math
from typing import NamedTuple

INCH = 0.0254
HIGH, HALF = 12 * INCH, 0.09
WIDE, LONG = 60 * INCH, 80 * INCH  # EXIT; the trains ([PHOTO] South San Francisco, June 2018: 6.7 times as wide as high)
CAPITAL, WHITE_CAPITAL = 0.58 * HIGH, 0.29 * HIGH
# [PHOTO] South San Francisco, "South emergency exit", December 2020: two small lines (Emergency, Only) stand as tall together
# as EXIT, each about 0.078 m high, which is 0.26 of a foot high board; SMALL_STEP is from one line's foot to the next, in boards
SMALL, SMALL_STEP = 0.26 * HIGH, 0.345
SQUARE = 0.60 * HIGH
WORD_LONG = 3.5 * CAPITAL  # EXIT
EDGE, GAP = 0.07 * WIDE, 0.09 * WIDE  # the square from the board's end, and the word from the square
AMBER = (0.83, 0.40, 0.07)
YELLOW = (0.95, 0.72, 0.03)  # at the airport
PALE = (0.80, 0.80, 0.78)  # [PHOTO] Balboa Park 2

LINE_STEP = 1.4  # from line to line where a board has two, in capitals


class Face(NamedTuple):
    """What one side says. arrow: a key of way_boards.TURN; an arrow to the right stands at the right end, every other one at the left."""
    arrow: str | None
    words: str = "EXIT"  # other words are a train's, in white; a line break sets them on two lines
    small: tuple[str, ...] = ()  # two small lines after EXIT, or one that is larger
    plane: bool = False  # the sign for the airport after the words
    end: int = 0  # +1 or -1: the square stands at the reader's right or left end whatever the arrow says
    apart: bool = False  # the words begin at the end that is free
    both: bool = False  # the same arrow stands at the other end too, and the words in the middle between them
    tall: float = 1.0  # the letters' height, and
    broad: float = 1.0  # their breadth, against the usual ones
    spread: float = 1.0  # the words drawn out by more room between the letters
    plane_size: float = 0.7  # the airport sign against the square


def _exit_ink(M, color):
    """The colour of EXIT, one material for each colour a station has."""
    import station_kit as K
    if not hasattr(M, "amber_inks"):
        M.amber_inks = {}
        M.amber_board = K.material("sign_amber_board", (0.012, 0.012, 0.014), 0.5)
    if color not in M.amber_inks:
        M.amber_inks[color] = K.material(f"sign_amber_{len(M.amber_inks)}", color, 0.5, emit=0.9)
    return M.amber_inks[color]


def board(st, M, name: str, s: float, l: float, u: float, readers: dict[int, Face], *, along: bool = False, hang: float | None = None,
          color=AMBER, half: float = HALF, wide: float | None = None, high: float = HIGH, rods: float = 0.28) -> None:
    """One board with its middle at (s, l, u). readers: what the faces say that look to +1 or -1 of s (of l when along).
    wide and high: its size where it is not the usual one; the letters follow the height. rods: how far the two rods
    stand from the middle, as a share of the width; less where an outer rod would go through a lamp."""
    import bmesh

    import sign_lettering as T
    import sign_symbols as Y
    import station_kit as K
    import way_boards as W
    exit_ink = _exit_ink(M, color)
    W._materials(M)
    exit_ = all(face.words == "EXIT" for face in readers.values())
    wide, on, front = wide or (WIDE if exit_ else LONG), half + 0.005, half + 0.010
    z = high / HIGH
    side, edge, gap = SQUARE * z, EDGE * z, GAP * z

    def place(w: float, out: float) -> tuple[float, float]:
        return (s + w, l + out) if along else (s + out, l + w)

    def block(part: str, w0: float, w1: float, o0: float, o1: float, u0: float, u1: float, mat) -> None:
        (s0, l0), (s1, l1) = place(w0, o0), place(w1, o1)
        K.box(st, f"{name}_{part}", (min(s0, s1), max(s0, s1)), (min(l0, l1), max(l0, l1)), (u0, u1), mat, crisp=True)

    block("board", -wide / 2, wide / 2, -half, half, u - high / 2, u + high / 2, M.amber_board)
    for f, face in readers.items():
        right, end = -f if along else f, face.end or (1 if "right" in (face.arrow or "") else -1)
        ink = exit_ink if face.words == "EXIT" else M.way_white
        square = end * (wide / 2 - edge - side / 2)
        squares = [] if not face.arrow else [square, -square] if face.both else [square]
        for k, at in enumerate(squares):
            a, b = sorted((right * (at - side / 2), right * (at + side / 2)))
            block(f"square_{f}" + (f"_{k}" if k else ""), a, b, 0.0, f * on, u - side / 2, u + side / 2, ink)

        def words(part: str, what: str, cap: float, begin: float, base: float, long: float) -> None:
            line = T.line(st, f"{name}_{part}_{f}", what, cap, (*place(right * (begin - end * long / 2), f * on), u + base), f, ink, font=T.OLD_FONT, long=long / face.broad, across=not along)
            line.scale.x = face.broad

        cap = z * face.tall * (CAPITAL if exit_ else WHITE_CAPITAL)
        rows = face.words.split("\n")
        one = len(face.small) == 1  # [PHOTO] North Berkeley, April 2018: EXIT is set close before EMERGENCY ONLY
        long = z * WORD_LONG * face.tall * face.broad if exit_ and not one else 1.03 * face.spread * max(W.length(line, cap, T.OLD_FONT) for line in rows)
        begin = square - end * (side / 2 + (gap if exit_ and not face.small else 0.4 * gap)) if face.arrow else end * (wide / 2 - edge)
        if face.apart:
            begin = -end * (wide / 2 - edge) + end * long
        if face.both:
            begin = end * long / 2
        room = abs(begin + end * wide / 2) - 0.02
        assert long + side * face.plane < room, (name, face.words, "too long for the board")
        plane = face.plane_size * side  # it stands at the reader's right of the words
        middle = begin - plane / 2 if end > 0 else begin + long + 0.05 + plane / 2
        begin -= (plane + 0.05) * (face.plane and end > 0)
        for k, line in enumerate(rows):
            base = -cap / 2 + (len(rows) - 1 - 2 * k) * 0.5 * LINE_STEP * cap
            words("words" + (f"_{k}" if k else ""), line, cap, begin, base, long if len(rows) == 1 else 1.03 * face.spread * W.length(line, cap, T.OLD_FONT))
        for k, line in enumerate(face.small):
            room = wide - edge - long - 0.05 * wide - 0.03  # what EXIT leaves; [PHOTO] the line fills it at North Berkeley
            size = min(cap / 1.9, room / (1.03 * W.length(line, 1.0, T.OLD_FONT))) if one else z * SMALL
            after, small = begin - end * (long + (0.05 * wide if one else 0.04)), 1.03 * W.length(line, size, T.OLD_FONT)
            assert abs(after - end * small) < wide / 2 - 0.01, (name, line, "too long for the board")
            two = ((SMALL_STEP - SMALL / HIGH) / 2 - k * SMALL_STEP) * high  # the two lines' block centred on the board, as EXIT is
            words(f"small_{k}", line, size, after, -size / 2 if one else two, small)
        if face.plane:
            (x0, y0), (x1, y1) = place(right * (middle - plane / 2), f * on), place(right * (middle + plane / 2), f * on)
            K.picture(st, f"{name}_plane_{f}", (st.x(x0), y0, u + plane / 2), (st.x(x1) - st.x(x0), y1 - y0, 0), (0, 0, -plane), M.way_plane, uv=Y.part(("plane",), "plane", False))
        if not face.arrow:
            continue
        lines = bmesh.new()

        def polygon(corners: list[tuple[float, float]]) -> None:
            at = [(place(right * x, f * front), u + y) for x, y in corners]
            lines.faces.new([lines.verts.new((st.x(ps), pl, up)) for (ps, pl), up in at])

        def stroke(p: tuple[float, float], q: tuple[float, float], thick: float) -> None:
            n = math.hypot(q[0] - p[0], q[1] - p[1])
            da, db = -(q[1] - p[1]) / n * thick / 2, (q[0] - p[0]) / n * thick / 2
            polygon([(p[0] - da, p[1] - db), (q[0] - da, q[1] - db), (q[0] + da, q[1] + db), (p[0] + da, p[1] + db)])

        for at in squares:
            W._arrow(stroke, polygon, (at, 0.0), W.TURN[face.arrow], 0.34 * side)
        K.mesh_object(st, f"{name}_arrow_{f}", lines, [M.amber_board], True)
    if hang is not None:
        W.rods(st, M, name, [place(w, 0.0) for w in (-rods * wide, rods * wide)], u + high / 2, lambda _s, _l: hang)


def check() -> None:
    assert EDGE + SQUARE + GAP + WORD_LONG < WIDE - EDGE and CAPITAL < HIGH


if __name__ == "__main__":
    check()
    print("amber_boards: checks passed")
