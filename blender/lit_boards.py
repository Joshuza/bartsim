"""Today's lit station boards on the platforms: a white face 8 ft long (10 ft at 16th and 24th St) and 1 ft
high in a black case, the station's name with capitals 6 inches high, and at its ends the symbols with their arrows: the
elevator in the upper row, the stairs and the escalator in the lower, each at the end nearest to them.

Measured on seven photos of five stations, flattened (data/stations/signs_1215/flat_boards.py): El Cerrito Plaza 3, El
Cerrito del Norte 11, West Oakland 2 and 13, Balboa Park 15 and 17, Daly City 5; 16th St Mission 3 in mission_flat2.py. The feet and inches are the whole ones
that fit; Downtown Berkeley's longer board has its own drawing. The stair symbol runs down toward the arrow where the
platform is above the street, and up toward it where it is below.

`python3 blender/lit_boards.py` draws the symbols and runs the checks.
"""
from __future__ import annotations

from pathlib import Path

INCH = 0.0254
WIDE, HIGH = 96 * INCH, 12 * INCH  # [FIT] the white face
LENGTHS = {"16th St Mission": 120 * INCH, "24th St Mission": 120 * INCH, "12th St/Oakland": 120 * INCH, "19th St/Oakland": 120 * INCH, "Ashby": 72 * INCH}  # [FIT] faces of other lengths
CASE_RIM, CASE_HALF = 0.03, 0.10  # the black case round it, and half its depth
CAPITAL, BASE = 6 * INCH, 0.73  # the baseline is this part of the way down
LONG = {  # the name's length as a part of the face, where a photo shows it
    "El Cerrito Plaza": 0.620, "El Cerrito Del Norte": 0.650, "West Oakland": 0.595, "Balboa Park": 0.495, "Daly City": 0.385,
    "16th St Mission": 0.500, "24th St Mission": 0.505, "Ashby": 0.331, "MacArthur": 0.455,
    "12th St/Oakland": 0.555, "19th St/Oakland": 0.555,  # [FIT] 12th_st 7, 19th_st 12 (lit_12_19.py)
    "San Bruno": 0.434,  # [FIT] South end, June 2018
}
NARROW = ("El Cerrito Del Norte",)  # set in the narrower cut, as the photo shows
SHIFT = 0.0275  # a name longer than 0.55 of the face moves this far from the symbols
AWAY = {"12th St/Oakland": 0.018, "19th St/Oakland": 0.018, "Ashby": 0.125, "MacArthur": 0.102, "Richmond": 0.102}  # [FILM] the name stands about in the middle of what the symbols leave free; Richmond as MacArthur [GUESS]
TILE = 5 * INCH  # a symbol's side
ROWS = (0.275, 0.755)  # middles of the two rows, down the face
ARROW, COLUMNS = 0.085, (0.234, 0.385)  # middles from the end in metres: the arrow, then the two symbols
# The arrow round its middle, pointing along +x: the shaft and the two head bars, 16 mm thick. The bars are cut along the axis and
# meet there in one point; with square ends the tip had a notch.
_HEAD = ((0.0054, 0.0353), (0.0416, 0.0), (0.0644, 0.0), (0.0166, 0.0467))
ARROW_PARTS = (((-0.052, -0.008), (0.049, -0.008), (0.049, 0.008), (-0.052, 0.008)), _HEAD, tuple((x, -y) for x, y in _HEAD))
WIRE, WIRE_HIGH = 0.004, 0.13  # [PHOTO] Richmond, [FILM] MacArthur: half its thickness, and its height
PROUD = 0.006  # the face stands this far before its case: at 2 mm the web copy's rounded points pressed the two together
OFF = 0.006  # letters and symbols stand this far off the face: at 3 mm they were lost in it at a distance
KINDS = ("wheelchair", "elevator", "escalator", "stairs")  # drawn in sign_symbols.py
SYMBOLS = Path(__file__).resolve().parent.parent / "data" / "stations" / "signs" / "board_symbols.png"
PIXELS = 192


def wide(words: str) -> float:
    return LENGTHS.get(words, WIDE)


def tiles(end: int, stairs: bool, escalator: bool) -> list[tuple[str, int, int]]:
    """Which symbol stands in which column (0 beside the arrow) and row; end: +1 at the reader's right. Escalator and stairs
    stand in this order from the left at either end [FILM] [PHOTO]."""
    lower = [("stairs", 0, 1)] if not escalator else [("escalator", int(end > 0), 1), ("stairs", int(end < 0), 1)]
    return [("elevator", 0, 0), ("wheelchair", 1, 0), *(lower if stairs else [])]


def middle(words: str, end: int) -> float:
    """Where the name's middle is along the face, from its middle; end: +1 with the symbols at the reader's right."""
    return -end * (AWAY.get(words, 0.0) or (SHIFT if LONG.get(words, 0.0) > 0.55 else 0.0)) * wide(words)


def draw_symbols() -> None:
    """The four symbols side by side, white on dark."""
    import sign_symbols as Y
    Y.strip(KINDS, (14, 15, 20), Y.WHITE, (236, 239, 240), PIXELS, SYMBOLS)


def _symbols_material(M):
    """The symbols, lit as much as the white face."""
    import station_kit as K
    from station_modelling import principled
    if not hasattr(M, "board_symbols"):
        glow = principled(M.sign).inputs["Emission Strength"].default_value
        M.board_symbols = K.material("board_symbols", (0.3, 0.3, 0.3), 0.5, tex=SYMBOLS, emit=glow)
    return M.board_symbols


def board(st, M, name: str, words: str, s: float, l: float, u: float, *, to: int, down: bool, along: bool = True,
          faces: tuple[int, ...] = (-1, 1), stairs: bool = True, escalator: bool = False, back: tuple[str, ...] = (), hang=None,
          half: float = CASE_HALF, face: float | None = None, wires: bool = False, apart: bool = False) -> None:
    """One board with its middle at (s, l, u). along: it runs along the track, read from +l and -l, else across it, read
    from +s and -s. to: the direction along the board (+1 or -1 in s, or in l when across) of the elevator, and of the stairs
    and the escalator if the board shows them there. down: the stairs lead down from the platform. back: one or two symbols, from the top row down ("" leaves a row empty), with arrows the other way
    at the other end; an elevator there has its wheelchair beside it. hang: see way_boards.rods(), or None. half: half the case's depth. face: the face's length where it is not
    the station's usual one; the name then stands in the middle. wires: a thin wire stands on
    each end of the case, against birds. apart: the elevator at one end and the escalator and the stairs at the other, each pair in
    one row halfway up, as at Powell St. Needs M.sign, M.ink, M.trim."""
    import bmesh

    import sign_lettering as T
    import sign_symbols as Y
    import station_kit as K

    def place(w: float, out: float) -> tuple[float, float]:
        return (s + w, l + out) if along else (s + out, l + w)

    def block(part: str, side: float, back_to: float, deep: float, high: float, mat) -> None:
        (s0, l0), (s1, l1) = place(-side, -back_to), place(side, deep)
        K.box(st, f"{name}_{part}", (min(s0, s1), max(s0, s1)), (min(l0, l1), max(l0, l1)), (u - high, u + high), mat, crisp=True)

    face_long = face or wide(words)
    block("case", face_long / 2 + CASE_RIM, half, half, HIGH / 2 + CASE_RIM, M.trim)
    block("face", face_long / 2, *(half + PROUD if f in faces else 0.0 for f in (-1, 1)), HIGH / 2, M.sign)
    for k, w in enumerate((-face_long / 2, face_long / 2) if wires else ()):
        (ws, wl), foot = place(w, 0.0), u + HIGH / 2 + CASE_RIM
        K.box(st, f"{name}_wire_{k}", (ws - WIRE, ws + WIRE), (wl - WIRE, wl + WIRE), (foot, foot + WIRE_HIGH), M.trim, crisp=True, drop="z-")
    top, long = u + HIGH / 2, None if face else LONG.get(words)
    for f in faces:
        right = -f if along else f  # the reader's right along the board
        end, out = to * right, f * (half + PROUD + OFF)
        ws, wl = place(0.0 if face else right * middle(words, end), out)
        T.line(st, f"{name}_text_{f}", words.replace("/", "\u2009/\u2009"), CAPITAL, (ws, wl, top - BASE * HIGH), f, M.ink, long=long and long * face_long, across=not along, word_gap=1.2,
               font=T.NARROW_FONT if words in NARROW else T.PLATE_FONT)
        ends = [(to, kind, column, ROWS[row]) for kind, column, row in tiles(end, stairs, escalator)]
        ends += [(-to, kind, column, ROWS[row]) for row, top_kind in enumerate(back) if top_kind for column, kind in enumerate((top_kind, "wheelchair") if top_kind == "elevator" else (top_kind,))]
        if apart:  # [PHOTO] Powell, June 2019: from the left the stairs, then the escalator
            ends = [(to, "elevator", 0, 0.5), (to, "wheelchair", 1, 0.5), (-to, "stairs", int(end < 0), 0.5), (-to, "escalator", int(end > 0), 0.5)]
        for way, kind, column, row in ends:
            mid, reach = way * (face_long / 2 - COLUMNS[column]), right * TILE / 2
            (x0, y0), (x1, y1) = place(mid - reach, out), place(mid + reach, out)
            mirrored = (way * right > 0) != (down and kind in ("stairs", "escalator"))  # they look and climb toward the arrow
            K.picture(st, f"{name}_{kind}_{way}_{f}", (st.x(x0), y0, top - row * HIGH + TILE / 2), (x1 - x0, y1 - y0, 0), (0, 0, -TILE), _symbols_material(M), uv=Y.part(KINDS, kind, mirrored))
        bm = bmesh.new()
        for way, row in [(to, 0.5), (-to, 0.5)] if apart else [(to, r) for r in ROWS[:1 + stairs]] + [(-to, r) for r, kind in zip(ROWS, back) if kind]:
            for corners in ARROW_PARTS:
                quad = []
                for a, b in corners:
                    ps, pl = place(way * (face_long / 2 - ARROW + a), out)
                    quad.append(bm.verts.new((st.x(ps), pl, top - row * HIGH + b)))
                arrow = bm.faces.new(quad)
                arrow.normal_update()
                if arrow.normal[1 if along else 0] * f < 0:
                    arrow.normal_flip()
        K.mesh_object(st, f"{name}_arrows_{f}", bm, [M.ink], True)
    if hang is not None:
        import way_boards
        way_boards.rods(st, M, name, [place(w, 0.0) for w in (-0.25 * face_long, 0.25 * face_long)], u + HIGH / 2 + CASE_RIM, hang)


def check() -> None:
    """The name never reaches the symbols or the other end, and the symbols stay on the face."""
    for words, long in LONG.items():
        inner = 0.5 - (COLUMNS[1] + TILE / 2) / wide(words)
        for end in (-1, 1):
            m = end * middle(words, end) / wide(words)  # toward the symbols
            assert m + long / 2 < inner + 0.005 and long / 2 - m < 0.49, words
    assert set(NARROW) <= set(LONG) and set(LENGTHS) <= set(LONG)
    for end in (-1, 1):  # from the reader's left: escalator, stairs
        at = {kind: end * -column for kind, column, row in tiles(end, True, True)}
        assert at["escalator"] < at["stairs"], end
    assert all(TILE / 2 < r * HIGH < HIGH - TILE / 2 for r in ROWS)
    assert (ROWS[1] - ROWS[0]) * HIGH > TILE and COLUMNS[1] - COLUMNS[0] > TILE


if __name__ == "__main__":
    check()
    draw_symbols()
    print("lit_boards: checks passed, symbols drawn")
