"""The lit boards that show the way on BART's platforms: green rows with a boxed "Exit" or "Elevator", and
black rows with a platform's trains. A board has one or two rows, and each row is set from one end: the arrow, the
symbols on white squares, then the words. emergency() is the red sign over an emergency exit, trains() the black board
with a platform's number and where its trains go, as at 16th St.

Measured on full-size photos, flattened: Montgomery 7 (a board of one row and one of two), Civic Center 1 (Elevator),
MacArthur 15 (a green row over a black one), 16th St Mission 8, 13, 14 and 17 (hang_flat.py) and Downtown Berkeley's platform boards. One size of letters everywhere,
capitals 4 inches high as on Downtown Berkeley's; everything else follows from the row's height.

Standards. BART Facilities Standards R3.2, section 10 14 33, Illuminated Cabinet Signage: an extruded
aluminium frame, mitred and welded, round one face of white translucent acrylic with translucent vinyl graphics, lit by
6500 K LED modules from inside; the box and its pendants black, satin. So the case and rods here are their own black
satin, whatever a station's trim is, and the whites and the coloured ground are one lit face. MTC Regional Transit
Wayfinding Guidelines and Standards (August 2019): exits in white on safety green, Pantone 3415 C (#007749), with the
exit symbol; way_green, lit, comes out within a few steps of it in sRGB (3, 128, 69).
  https://www.bart.gov/sites/default/files/docs/Criteria%20-%20Architecture%20-%20Wayfinding%20and%20Signage.pdf
  https://nvta.ca.gov/wp-content/uploads/2024/02/EXHIBIT-A_MTC-Wayfinding-Guidelines_2019.pdf

`python3 blender/way_boards.py` draws the symbols and runs the checks.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import NamedTuple

INCH = 0.0254
ROW, HIGH_ROW = 8.5 * INCH, 9.75 * INCH  # [FIT] a row at 16th St, and at Montgomery, Civic Center and MacArthur; the things in it are as large
LONG, SHORT = 96 * INCH, 66 * INCH  # [FIT] the boards of Montgomery, and of Civic Center and 16th St
CAPITAL = 4 * INCH
TILE = 0.87 * ROW
FIRST, PITCH = 0.52 * ROW, 0.97 * ROW  # the first thing's middle from the end, and from one square to the next
WORD_GAP = 0.40 * ROW  # from the last square to the words
BOX_PAD, BOX_HIGH, BOX_LINE = 0.28 * ROW, 0.87 * ROW, 0.022 * ROW  # the thin white box round "Exit"
CASE_RIM, CASE_HALF, OFF = 0.02, 0.08, 0.006
# How far a row's ground stands out of its case's face. pipeline/check_flicker.py takes two faces as one plane when they lie
# within 1.5 mm plus the web copy's grid of each (up to 1.5 mm in a station, optimize-models.mjs), 4.5 mm in all, so every
# step in depth that shows on a board must be more than 4.5 mm; check() asserts it for PROUD and OFF
PROUD = 0.005
ROD_PLATE = 0.095  # the round plate a stem ends in, its radius
KINDS = ("exit", "stairs", "escalator", "elevator", "wheelchair", "train")
SYMBOLS = Path(__file__).resolve().parent.parent / "data" / "stations" / "signs" / "way_symbols.png"
ON_BLACK = SYMBOLS.with_name("way_symbols_black.png")  # the same for a black row: what shows at the squares' round corners
FIRE, PLANE = SYMBOLS.with_name("fire_symbol.png"), SYMBOLS.with_name("plane_symbol.png")
PIXELS = 192
GREEN, BLACK = "green", "black"
RED_WIDE, RED_HIGH = 44 * INCH, 12 * INCH  # [FIT] the red sign over an emergency exit


class Row(NamedTuple):
    """One row as its reader sees it. end: "left" or "right", where it starts. squares: from that end inward, a kind of
    KINDS, a platform's number, "plane" for the airport, or "stairs_down" or "escalator_down". arrow: a key of TURN, or None. The figures look toward that
    end, and stairs and escalators climb toward it unless they are called "stairs_down"."""
    ground: str
    words: str
    squares: tuple[str, ...] = ()
    arrow: str | None = None
    end: str = "right"
    boxed: bool = False
    then: str = ""  # more words after the box, as in "Concourse [Exit]"
    far: str | None = None  # one more arrow at the other end, as at Powell St
    plane: bool = False  # the sign for the airport right after the words


TURN = {"right": 0.0, "up": math.pi / 2, "left": math.pi, "down": -math.pi / 2, "up_right": math.pi / 4, "up_left": math.pi * 3 / 4, "down_right": -math.pi / 4, "down_left": -math.pi * 3 / 4}

TURN["bent_up"] = math.pi / 2  # [PHOTO] Powell, September 2017: up, with the shaft coming in from the left


def layout(row: Row) -> list[tuple[str, str | None, float]]:
    """(what, which, middle from the row's end) for the arrow and the squares, then ("words", None, where they begin)."""
    things = [("arrow", row.arrow)] if row.arrow else []
    things += [("square", s) for s in row.squares]
    out = [(what, which, FIRST + k * PITCH) for k, (what, which) in enumerate(things)]
    begin = out[-1][2] + TILE / 2 + (0.1 * ROW + BOX_PAD if row.boxed and row.squares else WORD_GAP) if out else 0.4 * ROW + BOX_PAD * row.boxed
    return [*out, ("words", None, begin)]


def draw_symbols() -> None:
    """The symbols dark on white squares with round corners on the green, the wheelchair white on blue; side by side."""
    import sign_symbols as Y
    Y.strip(KINDS, Y.WHITE, (15, 42, 42), (10, 140, 77), PIXELS, SYMBOLS)
    Y.strip(KINDS, Y.WHITE, (15, 15, 18), (12, 12, 14), PIXELS, ON_BLACK)
    Y.strip(("fire",), Y.WHITE, (190, 24, 28), (200, 24, 28), PIXELS, FIRE)
    Y.strip(("plane",), (0, 0, 0), Y.WHITE, (0, 0, 0), PIXELS, PLANE)


def _materials(M) -> None:
    """This module's own colours, all lit from inside."""
    import station_kit as K
    if hasattr(M, "way_green"):
        return
    white = 0.9
    glow = white * getattr(M, "way_glow", 1.0)  # a station may light the green and the red more; the whites then would glare and hide the symbols
    M.way_green = K.material("way_green", getattr(M, "way_green_paint", (0.001, 0.215, 0.060)), 0.5, emit=glow)  # [FIT] in the game beside 16th St 14; between Civic Center 1, MacArthur 15 and 16th St 8, whose photo is overexposed
    M.way_black = K.material("way_black", (0.012, 0.012, 0.014), 0.5)
    M.way_case = K.material("way_case", (0.018, 0.018, 0.020), 0.45)  # [SPEC] 10 14 33: the box and pendants black, satin gloss
    M.way_white = K.material("way_white", (0.86, 0.90, 0.87), 0.5, emit=white)
    M.way_ink = K.material("way_ink", (0.012, 0.012, 0.014), 0.5)
    M.way_red = K.material("way_red", (0.62, 0.012, 0.010), 0.5, emit=min(glow, 1.29))  # [FIT] 16th St Mission 13; more would get a halo in the game
    M.way_fire = K.material("way_fire", (0.8, 0.8, 0.8), 0.5, tex=FIRE, emit=white)
    M.way_plane = K.material("way_plane", (0.8, 0.8, 0.8), 0.5, tex=PLANE, emit=white)
    M.way_symbols = K.material("way_symbols", (0.8, 0.8, 0.8), 0.5, tex=SYMBOLS, emit=white)
    M.way_symbols_black = K.material("way_symbols_black", (0.8, 0.8, 0.8), 0.5, tex=ON_BLACK, emit=white)


def _arrow(stroke, polygon, at: tuple[float, float], turn: float, size: float, bent: bool = False) -> None:
    """An arrow round `at`: a shaft drawn by stroke and two head bars drawn by polygon, `size` from its middle to its tip. bent: its shaft comes in from the left."""
    c, s = math.cos(turn), math.sin(turn)
    point = lambda a, b: (at[0] + (a * c - b * s) * size, at[1] + (a * s + b * c) * size)  # noqa: E731
    thick = 0.36 * size
    foot = -0.62 if bent else -1.0
    stroke(point(foot, 0), point(0.85, 0), thick)
    if bent:
        stroke(point(foot, 0), point(-0.88, 0.32), thick)
        stroke(point(-0.88, 0.32), point(-0.88, 1.0), thick)
    # Each head bar is cut along the arrow's axis, so the two meet in one point; two square ends crossed there
    far, near = (0.10, 0.88), (1.12, -0.13)
    long = math.hypot(near[0] - far[0], near[1] - far[1])
    da, db = -(near[1] - far[1]) / long * 0.18, (near[0] - far[0]) / long * 0.18
    slope = (near[0] - far[0]) / (far[1] - near[1])
    outer, inner = (far[0] + da, far[1] + db), (far[0] - da, far[1] - db)
    bar = [inner, (inner[0] + inner[1] * slope, 0.0), (outer[0] + outer[1] * slope, 0.0), outer]
    polygon([point(a, b) for a, b in bar])
    polygon([point(a, -b) for a, b in reversed(bar)])


def emergency(st, M, name: str, s: float, l: float, u: float, facing: int, *, along: bool = False) -> None:
    """The red sign on the wall over an emergency exit: the figure leaving a fire, EXIT, and two small lines. (s, l) is on the
    wall's face, u the sign's middle; it looks to facing 1 or -1 of s, or of l when along."""
    import sign_lettering as T
    import sign_symbols as Y
    import station_kit as K
    _materials(M)
    right, deep = -facing if along else facing, 0.10

    def place(w: float, out: float) -> tuple[float, float]:
        return (s + right * w, l + facing * out) if along else (s + facing * out, l + right * w)

    for part, rim, (o0, o1), mat in (("case", CASE_RIM, (0.0, deep), M.way_case), ("ground", 0.0, (deep - 0.01, deep + PROUD), M.way_red)):
        (s0, l0), (s1, l1) = place(-RED_WIDE / 2 - rim, o0), place(RED_WIDE / 2 + rim, o1)
        K.box(st, f"{name}_{part}", (min(s0, s1), max(s0, s1)), (min(l0, l1), max(l0, l1)), (u - RED_HIGH / 2 - rim, u + RED_HIGH / 2 + rim), mat, crisp=True)
    on, size, left = deep + PROUD + OFF, 0.52 * RED_HIGH, -0.448 * RED_WIDE
    (x0, y0), (x1, y1) = place(left, on), place(left + size, on)
    K.picture(st, f"{name}_fire", (st.x(x0), y0, u - 0.02 * RED_HIGH + size / 2), (st.x(x1) - st.x(x0), y1 - y0, 0), (0, 0, -size), M.way_fire, uv=Y.part(("fire",), "fire", False))
    for k, (what, cap, mid, base, long) in enumerate((("EXIT", 0.51, -0.080, -0.283, 0.370), ("Emergency", 0.161, 0.300, 0.058, 0.310), ("Exit Only", 0.161, 0.278, -0.242, 0.255))):
        T.line(st, f"{name}_words_{k}", what, cap * RED_HIGH, (*place(mid * RED_WIDE, on), u + base * RED_HIGH), facing, M.way_white, across=not along, font=T.NARROW_FONT if what == "EXIT" else T.BOLD_FONT, long=long * RED_WIDE)


ROD_CLEAR = 0.005  # a stem stops this short of its board and of what is over it: where the track climbs or falls, a long
# case's top and a ceiling run straight between their bent ends while each stem follows the curve, so a stem set flush sank
# a few mm into them (18 crossings in Powell's rebuild); at 4 m up the gap does not show


def rods(st, M, name: str, places: list[tuple[float, float]], top: float, hang) -> None:
    """The stems a board hangs on. hang(s, l) gives the height of what is over a place; each stem ends in a round plate there,
    thinner where a board hangs so close that the plate would reach into it."""
    import station_kit as K
    _materials(M)  # blue, amber and lit boards hang on these black stems too, and may come before the station's first way board
    for k, (s, l) in enumerate(places):
        end = hang(s, l) - ROD_CLEAR
        K.cylinder(st, f"{name}_rod_{k}", s, l, (top + ROD_CLEAR, end), 0.024, M.way_case, 10, crisp=True)
        K.cylinder(st, f"{name}_rod_{k}_plate", s, l, (max(end - 0.04, top + ROD_CLEAR), end), ROD_PLATE, M.way_case, 16, caps=True, crisp=True)  # closed: riders look up at it


class Shape(NamedTuple):
    """Sizes of a trains' board, in metres. ONE and TWO are the usual ones, for one line and for two."""
    high: float
    square: float  # the number's, a side
    cap: float
    up: tuple[float, ...]  # middles of the lines over the board's middle
    number_up: float  # the same for the square
    inset: float  # the square's middle from the board's end
    plane: float = 0.66 * ROW
    gap: float = 0.13  # from the words to the middle of a plane right after them


ONE = Shape(ROW, TILE, 3.6 * INCH, (0.0,), 0.0, 0.075 * SHORT)  # [FIT]
TWO = Shape(13.4 * INCH, 4.7 * INCH, 2.9 * INCH, (3.283 * INCH, -1.742 * INCH), 2.01 * INCH, 0.070 * SHORT)  # [FIT]

# [FIT] the boards 8 ft long at Montgomery (Commons, November 2017): letters 4 inches high on both kinds, as on the green rows
LONG_ONE = Shape(ROW, TILE, CAPITAL, (0.0,), 0.0, 4.7 * INCH, 6.7 * INCH)
LONG_TWO = Shape(2 * ROW, TILE, CAPITAL, (3.3 * INCH, -4.0 * INCH), 3.3 * INCH, 4.7 * INCH)
BETWEEN = (4.3 * INCH, 5.0 * INCH)  # [FIT] there, from the number's square to the plane's middle, and from that to the words


def trains(st, M, name: str, number: str, lines: tuple[str, ...], s: float, l: float, u: float, *, toward: int, plane: bool = False,
           faces: tuple[int, ...] = (-1, 1), hang=None, long: float = SHORT, beside: bool = False, shape: Shape | None = None,
           between: bool = False, case: bool = True) -> None:
    """A black board across the platform, read from +1 and -1 of s: the platform's number on a white square at the end
    toward its track (1 or -1 of l), then one line of large words or two of smaller ones. plane: the sign for the airport
    at the other end, right after the words (beside), or between the number and the words (between). case: False when it is
    the back of a board that board() has drawn already. long: the board's length; shape: its other sizes, where a station's are not the usual ones. (s, l, u) is its middle; hang as in board()."""
    import sign_lettering as T
    import sign_symbols as Y
    import station_kit as K
    _materials(M)
    one = len(lines) == 1
    high, square, cap, up, number_up, inset, plane_size, gap = shape or (ONE if one else TWO)
    on = CASE_HALF + PROUD + OFF
    if case:
        K.box(st, f"{name}_case", (s - CASE_HALF, s + CASE_HALF), (l - long / 2 - CASE_RIM, l + long / 2 + CASE_RIM), (u - high / 2 - CASE_RIM, u + high / 2 + CASE_RIM), M.way_case, crisp=True)
    plane_at = long / 2 - 0.065 * SHORT  # [FIT] its middle from the board's
    far = long / 2 - inset  # the square's middle from the board's
    words_far = far - square / 2 - (BETWEEN[0] + BETWEEN[1] if between else (0.70 if one else 0.77) * cap)  # where the words begin
    top, number_l = u + number_up, l + toward * far
    for f in faces:
        K.box(st, f"{name}_ground_{f}", (s + f * 0.01, s + f * (CASE_HALF + PROUD))[::f], (l - long / 2, l + long / 2), (u - high / 2, u + high / 2), M.way_black, crisp=True)
        K.box(st, f"{name}_square_{f}", (s + f * 0.01, s + f * on)[::f], (number_l - square / 2, number_l + square / 2), (top - square / 2, top + square / 2), M.way_white, crisp=True)
        T.line(st, f"{name}_number_{f}", number, 0.62 * square, (s + f * (on + OFF), number_l, top - 0.31 * square), f, M.way_ink, across=True)
        for k, words in enumerate(lines):
            room = words_far + (plane_at - plane_size if plane and not between else long / 2 - 0.02 * SHORT)
            wider = T.BOLD_FONT if one else T.SLIM_FONT  # [FIT] two lines on a board of 8 ft: 53 and 77 inches at Montgomery, July 2023
            for font, tight in ((wider, 1.02), (T.NARROW_FONT, 0.915))[0 if one or long > SHORT else 1:]:  # [FIT] two lines on a short one are in the condensed letters, and one that is too long [GUESS]
                wide = tight * length(words, cap, font)
                if wide < room:
                    break
            assert wide < room, (words, "too long for the board")
            middle = l + toward * (words_far - wide / 2)
            T.line(st, f"{name}_words_{f}_{k}", words, cap, (s + f * on, middle, u + up[k] - cap / 2), f, M.way_white, across=True, font=font, long=wide)
        if plane:
            if between:
                plane_at = -(far - square / 2 - BETWEEN[0])
            elif beside:
                plane_at = -(far - square / 2 - 0.70 * cap - wide - gap)  # [PHOTO] 19th_st 7, 12th_st 7
            K.picture(st, f"{name}_plane_{f}", (st.x(s + f * on), l - toward * plane_at - f * plane_size / 2, u + plane_size / 2), (0, f * plane_size, 0), (0, 0, -plane_size), M.way_plane, uv=Y.part(("plane",), "plane", False))
    if hang is not None:
        rods(st, M, name, [(s, l + w) for w in (-0.3 * long, 0.3 * long)], u + high / 2 + CASE_RIM, hang)


def length(words: str, cap: float, font: Path) -> float:
    """How long words are by the font's own widths."""
    import bpy

    import sign_lettering as T
    curve = bpy.data.curves.new("length", "FONT")
    curve.body, curve.size, curve.font = words, cap / T.capital(font), bpy.data.fonts.load(str(font), check_existing=True)
    obj = bpy.data.objects.new("length", curve)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    wide = obj.dimensions.x
    bpy.data.objects.remove(obj)
    bpy.data.curves.remove(curve)
    return wide


def board(st, M, name: str, faces: dict[int, tuple[Row, ...]], s: float, l: float, u: float, *, along: bool = False,
          wide: float = LONG, row: float = HIGH_ROW, hang=None) -> None:
    """One board with its middle at (s, l, u). faces: the rows, top first, on the side that looks to +1 or -1 (of s, or of l
    when the board runs along the track). hang: see rods(), or None."""
    import bmesh
    import bpy

    import sign_lettering as T
    import sign_symbols as Y
    import station_kit as K
    _materials(M)
    count = max(len(rows) for rows in faces.values())
    high = count * row

    def place(w: float, out: float) -> tuple[float, float]:
        return (s + w, l + out) if along else (s + out, l + w)

    def block(part: str, w: tuple[float, float], out: tuple[float, float], uu: tuple[float, float], mat) -> None:
        (s0, l0), (s1, l1) = place(w[0], out[0]), place(w[1], out[1])
        K.box(st, f"{name}_{part}", (min(s0, s1), max(s0, s1)), (min(l0, l1), max(l0, l1)), uu, mat, crisp=True)

    block("case", (-wide / 2 - CASE_RIM, wide / 2 + CASE_RIM), (-CASE_HALF, CASE_HALF), (u - high / 2 - CASE_RIM, u + high / 2 + CASE_RIM), M.way_case)
    for f, rows in faces.items():
        right = -f if along else f  # the reader's right, along the board
        front = f * (CASE_HALF + PROUD)
        on = front + f * OFF
        plain = bmesh.new()  # arrows and the box round "Exit"

        def polygon(corners: list[tuple[float, float]]) -> None:
            """A flat piece of the face: its corners to the reader's right and up, from the board's middle, anticlockwise for the reader."""
            quad = []
            for a, b in corners:
                ps, pl = place(right * a, on)
                quad.append(plain.verts.new((st.x(ps), pl, u + b)))
            plain.faces.new(quad).normal_update()

        def stroke(p: tuple[float, float], q: tuple[float, float], thick: float) -> None:
            """A straight line between two points of the face."""
            n = math.hypot(q[0] - p[0], q[1] - p[1])
            da, db = -(q[1] - p[1]) / n * thick / 2, (q[0] - p[0]) / n * thick / 2
            polygon([(p[0] - da, p[1] - db), (q[0] - da, q[1] - db), (q[0] + da, q[1] + db), (p[0] + da, p[1] + db)])

        def words(part: str, what: str, ground: str, side: int, begin: float, mid: float) -> float:
            """Words that begin at `begin` and run away from the row's end; gives back half their length."""
            t = T.line(st, f"{name}_{part}", what, CAPITAL, (*place(0.0, on), u + mid - CAPITAL / 2), f, M.way_white, across=not along,
                       font=T.BOLD_FONT)
            bpy.context.view_layer.update()
            half = t.dimensions.x / 2
            ws, wl = place(right * (begin - side * half), on)
            t.location = (st.x(ws), wl, t.location[2])
            return half

        for r, what_row in enumerate(rows):
            tag, mid = f"{f}_{r}", high / 2 - (r + 0.5) * row
            block(f"ground_{tag}", (-wide / 2, wide / 2), (0.0, front), (u + mid - row / 2, u + mid + row / 2), M.way_green if what_row.ground == GREEN else M.way_black)
            side = 1 if what_row.end == "right" else -1
            if what_row.far:
                _arrow(stroke, polygon, (-side * (wide / 2 - FIRST), mid), TURN[what_row.far], 0.29 * ROW, what_row.far == "bent_up")
            for k, (what, which, far) in enumerate(layout(what_row)):
                w = side * (wide / 2 - far)  # to the reader's right
                if what == "arrow":
                    _arrow(stroke, polygon, (w, mid), TURN[which], 0.29 * ROW)
                elif what == "square" and which.isdigit():
                    a, b = right * (w - TILE / 2), right * (w + TILE / 2)
                    block(f"square_{tag}_{k}", (min(a, b), max(a, b)), (0.0, on), (u + mid - TILE / 2, u + mid + TILE / 2), M.way_white)
                    ws, wl = place(right * w, on + f * OFF)
                    T.line(st, f"{name}_number_{tag}_{k}", which, 0.62 * TILE, (ws, wl, u + mid - 0.31 * TILE), f, M.way_ink, across=not along)
                elif what == "square":
                    kind, mirrored = which.removesuffix("_down"), which != "train" and (side > 0) != which.endswith("_down")  # the car's window stays at the left
                    if kind == "plane":
                        look, uv = M.way_plane, Y.part(("plane",), "plane", False)
                    else:
                        look, uv = M.way_symbols if what_row.ground == GREEN else M.way_symbols_black, Y.part(KINDS, kind, mirrored)
                    (x0, y0), (x1, y1) = place(right * (w - TILE / 2), on), place(right * (w + TILE / 2), on)
                    K.picture(st, f"{name}_{kind}_{tag}", (st.x(x0), y0, u + mid + TILE / 2), (st.x(x1) - st.x(x0), y1 - y0, 0), (0, 0, -TILE), look, uv=uv)
                else:
                    half = words(f"words_{tag}", what_row.words, what_row.ground, side, w, mid)
                    assert far + 2 * half + 0.02 < wide, (name, what_row.words, "too long for the board")
                    if what_row.plane:
                        a = w - side * (2 * half + WORD_GAP + TILE / 2)
                        (x0, y0), (x1, y1) = place(right * (a - TILE / 2), on), place(right * (a + TILE / 2), on)
                        K.picture(st, f"{name}_plane_{tag}", (st.x(x0), y0, u + mid + TILE / 2), (st.x(x1) - st.x(x0), y1 - y0, 0), (0, 0, -TILE), M.way_plane, uv=Y.part(("plane",), "plane", False))
                    if what_row.boxed:
                        a, b, h = w - side * (2 * half + BOX_PAD), w + side * BOX_PAD, BOX_HIGH / 2
                        a, b = min(a, b), max(a, b)
                        for p, q in (((a, h), (b, h)), ((a, -h), (b, -h)), ((a, -h), (a, h)), ((b, -h), (b, h))):
                            stroke((p[0], mid + p[1]), (q[0], mid + q[1]), BOX_LINE)
                        if what_row.then:
                            begin = 2 * half + BOX_PAD + WORD_GAP
                            rest = words(f"then_{tag}", what_row.then, what_row.ground, side, w - side * begin, mid)
                            assert far + begin + 2 * rest + 0.02 < wide, (name, what_row.then, "too long for the board")
            if r and rows[r - 1].ground == what_row.ground:  # a thin white line between two rows of one colour
                stroke((-wide / 2, mid + row / 2), (wide / 2, mid + row / 2), BOX_LINE)
        K.mesh_object(st, f"{name}_lines_{f}", plain, [M.way_white], True)
    if hang is not None:
        rods(st, M, name, [place(w, 0.0) for w in (-0.3 * wide, 0.3 * wide)], u + high / 2 + CASE_RIM, hang)


def check() -> None:
    """Squares never touch, the words begin after the last one, and no step in depth is thin enough to flicker (see PROUD)."""
    assert PITCH > TILE and FIRST > TILE / 2
    assert min(PROUD, OFF) > 0.0045
    for row in (Row(GREEN, "Exit", ("escalator", "stairs", "exit"), "up", boxed=True), Row(GREEN, "Elevator", ("elevator", "exit", "wheelchair"), None, "left")):
        at = layout(row)
        assert at[-1][2] > at[-2][2] + TILE / 2 + 0.2 * ROW * row.boxed, row


if __name__ == "__main__":
    check()
    draw_symbols()
    print("way_boards: checks passed, symbols drawn")
