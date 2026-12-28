"""Ashby's signs, all of them crisp parts with their own light: they need no bake.

[FILM]  Cab Cam northbound, stopped at 364.0 s: a pair of lit boards round each lamp post along the platform, the white plates
        on the panels and the dark ASHBY boards among the ledge's louvres (data/stations/signs_1215/ashby_flat.py).
[PHOTO] Wikimedia Commons, March 2018: "Platform from fare mezzanine" (the steel frame at a climb's foot, its black board and
        the two small name boxes), "Platform" (the green boards under the southern deck). Sources and authors are in
        data/reference/stations/ashby/SOURCES.md.
[GUESS] today's service in the places of 2018's: Berryessa for Warm Springs.

Imported by build_station_ashby.py and ashby_mezzanine.py. Its checks run without Blender: python3 blender/ashby_signs.py
"""
from __future__ import annotations

import dark_boards
import lit_boards
import sign_lettering as T
import wall_names
import way_boards as W

INCH = 0.0254
NAME = "Ashby"
PLATE_TOP = 1.98  # [FILM] the white plates' upper edge over the platform
POST_BOARD = 2.90  # [FIT] a post board's middle over the platform: 9 ft stay free under it
POST_OFF, POST_HALF = 0.115, 0.05  # [FILM] the two boxes stand just clear of the pole, each 4 inches deep
WIRE, WIRE_UP = 0.004, 0.13  # [FILM] the thin wires that keep birds off
BOX_LONG, BOX_HIGH, BOX_HALF = 36 * INCH, 9 * INCH, 0.05  # [PHOTO] the small boxes on the frame, read off beside its posts
FRAME_BOARD = 77 * INCH  # [PHOTO] four times as wide as its two rows are high
DECK_OFF = 2.65  # [PHOTO] the green boards' middles from the island's middle: just past the shaft


def _materials(M) -> None:
    """Colours the builder does not have."""
    import station_kit as K
    M.way_glow = 2.0  # [PHOTO] as at 16th St: light boxes, brighter than the hall
    W._materials(M)
    if not hasattr(M, "dark_board"):
        M.dark_board = K.material("dark_board", (0.045, 0.042, 0.035), 0.6)  # [FILM] painted like the ledge
        M.dark_letters = K.material("dark_letters", (0.50, 0.50, 0.46), 0.5)
        M.plate_ink = K.material("plate_ink", wall_names.ink("ashby"), 0.5)


def wall_plate(st, M, name: str, s: float, face: float, facing: int, plat: float) -> None:
    """A white plate on the panels. face: the panel's l; facing: the l direction the plate looks."""
    _materials(M)
    wall_names.plate(st, "ashby", name, s, face + facing * 0.003, plat + PLATE_TOP, facing, M)


def ledge_board(st, M, name: str, s: float, face: float, facing: int, middle: float) -> None:
    """A dark ASHBY board on the ledge over the panels. middle: the height of its middle over the rail."""
    _materials(M)
    high = dark_boards.BOARDS["ASHBY"].high * INCH
    dark_boards.board(st, M, "ASHBY", name, s, face + facing * (0.01 - dark_boards.HALF), middle + high / 2, (facing,))


def post_boards(st, M, name: str, s: float, l: float, plat: float, climb: int) -> None:
    """The pair of lit boards round a lamp post at (s, l), each read from its own track. climb: the s direction of the
    nearest way up."""
    _materials(M)
    u, long = plat + POST_BOARD, lit_boards.wide(NAME) / 2
    import station_kit as K
    for f in (-1, 1):
        out, tag = l + f * POST_OFF, f"{name}_{'r' if f < 0 else 'l'}"
        lit_boards.board(st, M, tag, NAME, s, out, u, to=climb, down=False, faces=(f,), escalator=True, half=POST_HALF)
        low = u + lit_boards.HIGH / 2 + lit_boards.CASE_RIM
        K.box(st, f"{tag}_wire", (s - long, s + long), (out - WIRE, out + WIRE), (low + WIRE_UP - WIRE, low + WIRE_UP + WIRE), M.trim, crisp=True)
        for k, x in enumerate((-long, long)):
            K.box(st, f"{tag}_wire_{k}", (s + x - WIRE, s + x + WIRE), (out - WIRE, out + WIRE), (low, low + WIRE_UP), M.trim, crisp=True)


def frame_boards(st, M, name: str, s: float, l: float, u: float, climb: int, posts: tuple[float, float]) -> None:
    """Between the frame's posts (their l) the black board for both tracks, read on the way down; on each post a small box
    with the name. climb: the s direction in which the climb lies. u: the black board's middle."""
    import station_kit as K
    _materials(M)
    # a reader coming off the climb looks away from it; toward Richmond (+s) the Millbrae track is at their left
    sides = {"2": "left", "1": "right"} if climb < 0 else {"2": "right", "1": "left"}
    words = {"2": "Berryessa, Millbrae", "1": "Richmond"}
    W.board(st, M, f"{name}_board", {climb: tuple(W.Row(W.BLACK, words[n], (n,), sides[n], sides[n]) for n in "21")}, s, l, u, wide=FRAME_BOARD)
    for k, at in enumerate(posts):
        mid, low = s + climb * (0.07 + BOX_LONG / 2), u - 0.18 - BOX_HIGH
        K.box(st, f"{name}_box_{k}", (mid - BOX_LONG / 2, mid + BOX_LONG / 2), (at - BOX_HALF, at + BOX_HALF), (low, low + BOX_HIGH), M.trim, crisp=True)
        for f in (-1, 1):
            T.line(st, f"{name}_box_{k}_name_{f}", NAME, 4 * INCH, (mid + climb * 0.04, at + f * (BOX_HALF + 0.006), low + 0.36 * BOX_HIGH), f, M.way_white, font=T.BOLD_FONT)


def deck_boards(st, M, name: str, s: float, l: float, under: float, facing: int) -> None:
    """The two green boards under a deck's edge, one over each side of the platform; both arrows point to the island's middle,
    where the climb is. under: the deck's underside; facing: the s direction they look."""
    _materials(M)
    for k, off in enumerate((-DECK_OFF, DECK_OFF)):
        inward = "right" if off * facing < 0 else "left"  # looking at a face that looks to -s, +l is at the reader's left
        row = W.Row(W.GREEN, "EXIT to Concourse", ("wheelchair", "stairs", "escalator"), f"up_{inward}", inward)
        W.board(st, M, f"{name}_{k}", {facing: (row,)}, s, l + off, under - 0.10 - W.HIGH_ROW / 2 - W.CASE_RIM, hang=lambda _s, _l: under)


def check() -> None:
    assert POST_OFF - POST_HALF > 0.06, "the boxes clear the pole"
    assert POST_BOARD - lit_boards.HIGH / 2 - lit_boards.CASE_RIM > 2.7


if __name__ == "__main__":
    check()
    print("ashby_signs: checks passed")
