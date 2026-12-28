"""The drawn signs of Downtown Berkeley station, all in one picture (signs.jpg): the pale blue station boards with their
symbols and arrows, the black platform boards, the warning board, the fire hose cabinet's front and the boarding plate's
arrows. Where each one lies is SLOTS in downtown_berkeley_fittings.py; proc_downtown_berkeley.py saves the picture.

[VISIT] 17 photos taken on a visit, not published (downtown_berkeley_fittings.py). Redrawn, not copied;
the letters are Open Sans, the project's stand-in for the signs' Frutiger. Lengths on that page are in units of SLOTS.
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import downtown_berkeley_fittings as Fit
import station_open as O

INK, PALE, WHITE, BLUE = (22, 24, 30), (158, 204, 226), (236, 240, 238), (22, 62, 150)
BLACK, RED, YELLOW, STEEL = (20, 21, 24), (186, 28, 30), (226, 180, 60), (138, 136, 128)
PIXELS = 2  # of signs.jpg to a unit of SLOTS
SMOOTH = 5  # drawn this many times larger than a unit, then reduced


CAPITAL = 0.714  # an Open Sans capital's height for a text size of 1


def font(px: float, style: str | tuple[int, int] = "SemiBold") -> ImageFont.FreeTypeFont:
    """style: a named weight, or (weight, width in percent)."""
    f = ImageFont.truetype(str(O.FONT), round(px * SMOOTH))
    if isinstance(style, str):
        f.set_variation_by_name(style)
    else:
        f.set_variation_by_axes(list(style))
    return f


class Board:
    """One drawing, in its own pixels from its top left corner."""

    def __init__(self, slot: str | tuple[int, int, int, int], ground: tuple[int, int, int]) -> None:
        self.x, self.y, self.w, self.h = Fit.SLOTS[slot] if isinstance(slot, str) else slot
        self.img = Image.new("RGB", (self.w * SMOOTH, self.h * SMOOTH), ground)
        self.d = ImageDraw.Draw(self.img)

    @classmethod
    def blank(cls, wide: int, high: int, ground: tuple[int, int, int]) -> Board:
        return cls((0, 0, wide, high), ground)

    def text(self, x: float, y: float, words: str, px: float, ink: tuple, anchor: str = "lm", style: str | tuple[int, int] = "SemiBold") -> None:
        self.d.text((x * SMOOTH, y * SMOOTH), words, font=font(px, style), fill=ink, anchor=anchor)

    def fit(self, x: float, base: float, words: str, cap: float, ink: tuple, long: float | None, style: tuple[int, int]) -> float:
        """Words from x on a baseline, their capitals `cap` high and pressed or stretched to `long`. Gives back where they end."""
        f = font(cap / CAPITAL, style)
        left, top, right, bottom = f.getbbox(words, anchor="ls")
        mask = Image.new("L", (right - left, bottom - top))
        ImageDraw.Draw(mask).text((-left, -top), words, font=f, fill=255, anchor="ls")
        if long is not None:
            mask = mask.resize((round(long * SMOOTH), mask.height), Image.LANCZOS)
        self.img.paste(ink, (round(x * SMOOTH), round(base * SMOOTH) + top), mask)
        return x + mask.width / SMOOTH

    def box(self, x: float, y: float, w: float, h: float, ink: tuple) -> None:
        self.d.rectangle((x * SMOOTH, y * SMOOTH, (x + w) * SMOOTH - 1, (y + h) * SMOOTH - 1), fill=ink)

    def line(self, points: list[tuple[float, float]], wide: float, ink: tuple) -> None:
        self.d.line([(x * SMOOTH, y * SMOOTH) for x, y in points], fill=ink, width=round(wide * SMOOTH), joint="curve")

    def dot(self, x: float, y: float, r: float, ink: tuple) -> None:
        self.d.ellipse([v * SMOOTH for v in (x - r, y - r, x + r, y + r)], fill=ink)

    def arrow(self, x: float, y: float, size: float, degrees: float, wide: float, ink: tuple) -> None:
        """An arrow whose middle is at (x, y). degrees: 0 points right, 90 down."""
        a = math.radians(degrees)
        at = lambda f, r: (x + size * (f * math.cos(a) - r * math.sin(a)), y + size * (f * math.sin(a) + r * math.cos(a)))  # noqa: E731
        self.line([at(-0.5, 0), at(0.42, 0)], wide, ink)
        self.line([at(0.08, -0.40), at(0.5, 0), at(0.08, 0.40)], wide, ink)

    def onto(self, sheet: Image.Image) -> None:
        sheet.paste(self.img.resize((self.w * PIXELS, self.h * PIXELS), Image.LANCZOS), (self.x * PIXELS, self.y * PIXELS))


SQUARE = 34  # a symbol's side on a station board


def _symbol(b: Board, kind: str, x: float, y: float) -> None:
    """A white symbol on a dark square, the wheelchair's on blue, its top left corner at (x, y)."""
    n = 62  # drawn on a square this wide, then brought to SQUARE
    s = Board.blank(n, n, BLUE if kind == "wheelchair" else INK)
    if kind == "wheelchair":
        s.dot(26, 11, 5, WHITE)
        s.line([(26, 19), (28, 36), (42, 36), (48, 50)], 5, WHITE)
        s.d.arc([v * SMOOTH for v in (12, 25, 42, 55)], 20, 250, fill=WHITE, width=4 * SMOOTH)
    elif kind == "elevator":  # a person between two doorposts, arrows over the lintel
        for post in (8, 54):
            s.line([(post, 6), (post, 56)], 3, WHITE)
        s.line([(14, 24), (48, 24), (48, 56), (14, 56), (14, 24)], 2.5, WHITE)
        s.dot(31, 31, 3.2, WHITE)
        s.line([(31, 36), (31, 54)], 7, WHITE)
        s.arrow(23, 13, 13, -90, 3.5, WHITE)
        s.arrow(39, 13, 13, 90, 3.5, WHITE)
    elif kind == "escalator":  # a person on a moving stair between its two handrail ends
        s.line([(8, 52), (18, 52), (42, 24), (54, 24)], 9, WHITE)
        s.line([(10, 52), (18, 52), (42, 24), (52, 24)], 3, INK)
        s.dot(25, 12, 4.5, WHITE)
        s.line([(25, 19), (25, 36)], 6, WHITE)
    else:  # stairs
        s.line([(8, 54), (17, 54), (17, 44), (26, 44), (26, 34), (35, 34), (35, 24), (44, 24), (44, 14), (55, 14)], 5, WHITE)
    b.img.paste(s.img.resize((SQUARE * SMOOTH, SQUARE * SMOOTH), Image.LANCZOS), (round(x * SMOOTH), round(y * SMOOTH)))


def _station(slot: str) -> Board:
    """[VISIT] IMG_4240 and 4249, flattened (data/stations/signs_1215/db_flat2.py): a pale blue pane ten times as long as high,
    the name 0.68 of its length with capitals 0.475 of its height, four symbols with two arrows at the end toward the
    elevator. Beside the stairs there is also an arrow to them at the other end. The far face is the mirror image [GUESS]."""
    b, mirrored = Board(slot, PALE), "left" in slot
    at = lambda x, wide: b.w - x - wide if mirrored else x  # noqa: E731
    b.fit(at(120, 544) if "stairs" in slot else at(108, 544), 62, "Downtown Berkeley", 38, INK, 544, (630, 100))
    for k, kind in enumerate(("wheelchair", "elevator", "escalator", "stairs")):
        _symbol(b, kind, at(678, 76) + 42 * (k % 2), 3.5 + 40 * (k // 2))
    for y in (21, 61):
        b.arrow(at(761, 27) + 13.5, y, 27, 180 if mirrored else 0, 3.6, INK)
    if "stairs" in slot:
        _symbol(b, "stairs", at(44, SQUARE), 5)
        b.arrow(at(10, 27) + 13.5, 22, 27, 0 if mirrored else 180, 3.6, INK)
    return b


def _platform(slot: str, number: str, words: str) -> Board:
    """[VISIT] IMG_4236 and 4244: the number on a pale square 0.76 of the board's height, then white words in bold with capitals
    4 inches high, 0.41 of the height. One size of letters on every board, so the long one is longer."""
    b = Board(slot, BLACK)
    q, cap = 0.76 * b.h, 0.415 * b.h
    b.box(0.2 * q, (b.h - q) / 2, q, q, PALE)
    b.text(0.7 * q, b.h / 2, number, 0.62 * q / CAPITAL, INK, "mm", (630, 100))
    end = b.fit(1.62 * q, (b.h + cap) / 2, words, cap, WHITE, None, (700, 100))
    if number == "2":  # a plane, for the airport
        x, u = end + 0.75 * q, q / 100
        b.line([(x, b.h / 2 + 42 * u), (x, b.h / 2 - 42 * u)], 11 * u, WHITE)
        b.line([(x - 42 * u, b.h / 2 + 12 * u), (x, b.h / 2 - 16 * u), (x + 42 * u, b.h / 2 + 12 * u)], 10 * u, WHITE)
        b.line([(x - 18 * u, b.h / 2 + 42 * u), (x, b.h / 2 + 30 * u), (x + 18 * u, b.h / 2 + 42 * u)], 8 * u, WHITE)
    return b


def _danger(b: Board, box: tuple[float, float, float, float], lines: tuple, cap: float) -> None:
    """[VISIT] IMG_4241 and 4239: DANGER in a red oval with a white rim on a black field, black thin letters under it.
    box: the black field, left, top, right, bottom; lines: (words, middle of the line, length); cap: a capital's height. In parts of
    the board."""
    x0, y0, x1, y1 = box[0] * b.w, box[1] * b.h, box[2] * b.w, box[3] * b.h
    b.box(x0, y0, x1 - x0, y1 - y0, BLACK)
    rim, gap = 0.012 * b.w, 0.02 * b.h
    for inset, ink in ((gap, WHITE), (gap + rim, RED)):
        b.d.ellipse([v * SMOOTH for v in (x0 + inset, y0 + inset, x1 - inset, y1 - inset)], fill=ink)
    b.fit((x0 + x1) / 2 - (x1 - x0) * 0.32, (y0 + y1) / 2 + (y1 - y0) * 0.225, "DANGER", (y1 - y0) * 0.45, WHITE, (x1 - x0) * 0.64, (700, 80))
    for words, y, wide in lines:
        b.fit(b.w * (1 - wide) / 2, (y + cap / 2) * b.h, words, cap * b.h, INK, wide * b.w, (430, 90))
    for x in (0.035, 0.965):
        for y in (0.05, 0.95):
            b.dot(x * b.w, y * b.h, 0.009 * b.w, (96, 96, 92))


def _hose() -> Board:
    """[VISIT] IMG_4240: the fire hose cabinet's steel front, with a window on a red valve and a folded hose. [GUESS] the red label's words."""
    b = Board("hose", (146, 138, 120))
    at = lambda x0, y0, x1, y1: (x0 * b.w, y0 * b.h, (x1 - x0) * b.w, (y1 - y0) * b.h)  # noqa: E731
    for inset, ink in ((0.055, (92, 84, 70)), (0.062, (134, 126, 108)), (0.108, (84, 76, 64)), (0.116, (152, 144, 126))):
        b.box(*at(inset, inset * b.w / b.h, 1 - inset, 1 - inset * b.w / b.h), ink)
    b.box(*at(0.41, 0.046, 0.615, 0.09), WHITE)
    b.box(*at(0.335, 0.145, 0.685, 0.245), WHITE)
    b.fit(0.375 * b.w, 0.222 * b.h, "FIRE HOSE", 21, (200, 70, 40), 0.27 * b.w, (560, 90))
    for y, words in ((0.285, "FIRE EXTINGUISHER"), (0.345, "FIRE HOSE")):
        b.box(*at(0.395, y, 0.85, y + 0.045), BLACK)
        b.text(0.83 * b.w, (y + 0.0235) * b.h, words, 15, WHITE, "rm", (600, 78))
    b.box(*at(0.165, 0.415, 0.875, 0.595), (70, 62, 52))
    b.dot(0.245 * b.w, 0.535 * b.h, 0.072 * b.w, (150, 34, 36))
    b.dot(0.245 * b.w, 0.535 * b.h, 0.026 * b.w, (96, 22, 24))
    for k in range(9):  # the hose hangs in upright folds
        x = 0.43 + 0.048 * k
        b.line([(x * b.w, 0.43 * b.h), ((x + 0.008 * (k % 3 - 1)) * b.w, 0.585 * b.h)], 0.036 * b.w, (196 - 14 * (k % 2), 186 - 14 * (k % 2), 160 - 12 * (k % 2)))
    b.d.rounded_rectangle([v * SMOOTH for v in (0.35 * b.w, 0.605 * b.h, 0.715 * b.w, 0.715 * b.h)], 8 * SMOOTH, fill=(206, 34, 30))
    for y, words in ((0.64, "FIRE"), (0.682, "EXTINGUISHER")):
        b.text(0.532 * b.w, y * b.h, words, 19, WHITE, "mm", (700, 78))
    b.dot(0.53 * b.w, 0.845 * b.h, 0.022 * b.w, (226, 188, 70))
    b.dot(0.088 * b.w, 0.54 * b.h, 0.018 * b.w, WHITE)
    return b


def _corner_label() -> Board:
    """[VISIT] IMG_4241: a yellow strip low on the wall: a small black drawing, two short lines of words and a long arrow down.
    [GUESS] the words, too small to read."""
    b = Board("label", (238, 222, 24))
    b.line([(13, 14), (25, 26), (37, 14)], 5, INK)
    b.dot(25, 12, 4, INK)
    for y, words in ((48, "LOW"), (72, "STEP")):
        b.text(25, y, words, 17, INK, "mm", (700, 78))
    b.line([(25, 92), (25, 152)], 3, INK)
    b.d.polygon([v * SMOOTH for v in (16, 148, 34, 148, 25, 170)], fill=INK)
    b.box(14, 178, 22, 8, INK)
    return b


def signs() -> np.ndarray:
    """The whole picture, sRGB 0 to 255."""
    sheet = Image.new("RGB", (Fit.SIGNS_PX * PIXELS, Fit.SIGNS_PX * PIXELS), STEEL)
    boards = [_station(slot) for slot in ("station_right", "station_left", "station_right_stairs", "station_left_stairs")]
    boards += [_platform("richmond", "1", "Richmond"), _platform("south", "2", "Berryessa, Daly City, Millbrae")]
    danger, gate = Board("danger", WHITE), Board("danger_gate", WHITE)
    _danger(danger, (0.12, 0.0, 0.88, 0.43), (("ELECTRIC", 0.53, 0.50), ("3RD RAIL", 0.71, 0.51), ("DO NOT ENTER", 0.885, 0.79)), 0.145)
    _danger(gate, (0.04, 0.04, 0.96, 0.38), (("ELECTRIC 3RD RAIL", 0.53, 0.88), ("DO NOT ENTER", 0.79, 0.70)), 0.17)
    hose, label = _hose(), _corner_label()
    plate = Board("plate", BLACK)
    for x in (0, 374):
        plate.box(x, 0, 26, 99, YELLOW)
    for x, degrees in ((68, -45), (156, 90), (244, 90), (332, -135)):  # the top of the drawing is the track's side
        plate.arrow(x, 50, 56, degrees, 13, WHITE)
    for b in (*boards, danger, gate, hose, label, plate):
        b.onto(sheet)
    return np.asarray(sheet)
