"""The symbols on BART's station signs, drawn by hand after photos: elevator, way out, wheelchair, stairs,
escalator, the airport, the train, and the running figure of the red emergency exits. All of them look to the left, as on a board whose arrow is at
its left end; at the right end a board shows them mirrored, so a figure always goes the way the arrow points.

Looked at for the shapes: Civic Center 1 and 16th St Mission 8, 13 and 14 (data/stations/signs_1215/film/sym.jpg), Balboa
Park 15 and Ashby in the Cab Cam film for the escalator.

`python3 blender/sign_symbols.py` draws them all on one sheet, data/stations/signs/symbols_check.png.
"""
from __future__ import annotations

import math
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # inside Blender, which only asks where a symbol lies in a picture already drawn
    Image = ImageDraw = ImageFont = None

BLUE, WHITE = (24, 72, 176), (240, 244, 242)
KINDS = ("wheelchair", "elevator", "escalator", "stairs", "exit", "fire", "plane", "train")
FINE = 1024  # drawn this large, then made smaller
OUT = Path(__file__).resolve().parent.parent / "data" / "stations" / "signs"

Colour = tuple[int, int, int]


class _Pen:
    """Draws in parts of the tile: 0 to 1 from the left and from the top."""

    def __init__(self, paper: Colour) -> None:
        self.img = Image.new("RGB", (FINE, FINE), paper)
        self.d = ImageDraw.Draw(self.img)

    def dot(self, x: float, y: float, r: float, c: Colour) -> None:
        self.d.ellipse([v * FINE for v in (x - r, y - r, x + r, y + r)], fill=c)

    def line(self, points: list[tuple[float, float]], wide: float, c: Colour, round_ends: bool = True) -> None:
        self.d.line([(x * FINE, y * FINE) for x, y in points], fill=c, width=round(wide * FINE), joint="curve")
        for x, y in (points[0], points[-1]) if round_ends else ():
            self.dot(x, y, wide / 2, c)

    def shape(self, points: list[tuple[float, float]], c: Colour) -> None:
        self.d.polygon([(x * FINE, y * FINE) for x, y in points], fill=c)

    def arrow(self, x: float, top: float, bottom: float, up: bool, c: Colour) -> None:
        tip, way = (top, 1) if up else (bottom, -1)
        self.line([(x, top), (x, bottom)], 0.032, c, False)
        self.line([(x - 0.085, tip + way * 0.095), (x, tip), (x + 0.085, tip + way * 0.095)], 0.032, c)


def _wheelchair(p: _Pen, ink: Colour) -> None:
    p.dot(0.61, 0.16, 0.082, ink)
    p.line([(0.595, 0.31), (0.60, 0.54)], 0.125, ink)
    p.line([(0.57, 0.41), (0.37, 0.43)], 0.055, ink)
    p.line([(0.60, 0.56), (0.39, 0.57), (0.23, 0.82)], 0.085, ink)
    p.d.arc([v * FINE for v in (0.31, 0.39, 0.83, 0.91)], -48, 160, fill=ink, width=round(0.052 * FINE))


def _elevator(p: _Pen, ink: Colour, paper: Colour) -> None:
    for x in (0.185, 0.825):
        p.line([(x, 0.10), (x, 0.90)], 0.026, ink, False)
    p.arrow(0.375, 0.12, 0.275, True, ink)
    p.arrow(0.635, 0.12, 0.275, False, ink)
    p.shape([(0.285, 0.335), (0.725, 0.335), (0.725, 0.87), (0.285, 0.87)], ink)
    p.dot(0.415, 0.42, 0.05, paper)
    p.shape([(0.335, 0.49), (0.50, 0.49), (0.50, 0.66), (0.485, 0.66), (0.485, 0.845), (0.425, 0.845), (0.418, 0.70), (0.41, 0.845), (0.35, 0.845), (0.35, 0.66), (0.335, 0.66)], paper)
    p.line([(0.48, 0.525), (0.60, 0.545)], 0.045, paper)
    p.shape([(0.63, 0.45), (0.675, 0.45), (0.675, 0.585), (0.63, 0.585)], paper)


def _exit(p: _Pen, ink: Colour) -> None:
    p.line([(0.21, 0.135), (0.87, 0.135), (0.87, 0.88), (0.21, 0.88)], 0.045, ink, False)
    p.dot(0.245, 0.315, 0.042, ink)
    p.line([(0.315, 0.43), (0.335, 0.58)], 0.115, ink)
    p.line([(0.275, 0.41), (0.215, 0.515), (0.155, 0.545)], 0.04, ink)
    p.line([(0.36, 0.405), (0.425, 0.49), (0.415, 0.585)], 0.04, ink)
    p.line([(0.31, 0.60), (0.285, 0.71), (0.20, 0.80)], 0.055, ink)
    p.line([(0.355, 0.60), (0.375, 0.71), (0.425, 0.805)], 0.055, ink)


def _escalator(p: _Pen, ink: Colour, paper: Colour) -> None:
    p.line([(0.11, 0.36), (0.30, 0.36), (0.68, 0.84), (0.89, 0.84)], 0.155, ink)
    p.line([(0.13, 0.36), (0.29, 0.36), (0.67, 0.84), (0.87, 0.84)], 0.05, paper)
    p.dot(0.60, 0.18, 0.075, ink)
    p.line([(0.60, 0.33), (0.60, 0.55)], 0.10, ink)


def _stairs(p: _Pen, ink: Colour) -> None:
    steps, x, y, points = 6, 0.12, 0.17, []
    wide, high = 0.76 / steps, 0.66 / (steps - 1)
    for k in range(steps):
        points += [(x + k * wide, y + k * high), (x + (k + 1) * wide, y + k * high)]
    p.line(points, 0.058, ink, False)


def _fire(p: _Pen, ink: Colour, paper: Colour) -> None:
    """The way out with a fire behind the running figure, red on white."""
    p.shape([(0.12, 0.12), (0.52, 0.12), (0.52, 0.86), (0.12, 0.86)], ink)
    p.line([(0.12, 0.885), (0.90, 0.885)], 0.035, ink, False)
    p.dot(0.275, 0.25, 0.062, paper)
    p.line([(0.315, 0.39), (0.395, 0.53)], 0.135, paper)
    p.line([(0.27, 0.37), (0.17, 0.47), (0.20, 0.57)], 0.05, paper)
    p.line([(0.37, 0.37), (0.49, 0.44)], 0.05, paper)
    p.line([(0.375, 0.56), (0.275, 0.65), (0.285, 0.82)], 0.07, paper)
    p.line([(0.42, 0.55), (0.50, 0.66)], 0.07, paper)
    p.line([(0.50, 0.66), (0.62, 0.60)], 0.07, ink)
    for x, tall, wide in ((0.655, 0.17, 0.05), (0.745, 0.33, 0.065), (0.84, 0.22, 0.05)):  # tongues that lean over at the tip
        left, right = [], []
        for k in range(21):
            t = k / 20
            lean, half = 0.030 * math.sin(math.tau * 0.85 * t) + 0.02 * t, wide * (1 - t) ** 0.8 * (0.75 + 0.9 * t)
            left.append((x + lean - half, 0.845 - tall * t))
            right.append((x + lean + half, 0.845 - tall * t))
        p.shape(left + right[::-1], ink)


def _plane(p: _Pen, ink: Colour) -> None:
    """An airliner from above, nose up, and SFO under it."""
    p.line([(0.50, 0.07), (0.50, 0.56)], 0.10, ink)
    p.shape([(0.50, 0.20), (0.91, 0.42), (0.91, 0.49), (0.50, 0.385), (0.09, 0.49), (0.09, 0.42)], ink)
    p.shape([(0.50, 0.47), (0.67, 0.58), (0.67, 0.63), (0.50, 0.58), (0.33, 0.63), (0.33, 0.58)], ink)
    font = ImageFont.truetype(str(Path(__file__).resolve().parent.parent / "data" / "fonts" / "OpenSans-w700-100.ttf"), round(0.36 * FINE))
    p.d.text((0.50 * FINE, 0.955 * FINE), "SFO", fill=ink, font=font, anchor="ms")


def _train(p: _Pen, ink: Colour, paper: Colour) -> None:
    """The old BART car from the front: the driver's window at the left, the dark door side, two lamps and the coupler under it.
    The window is at the left at both ends of a board [PHOTO] 12th St Oakland, May 2024, and 19th St Oakland, 2020."""
    p.shape([(0.22, 0.14), (0.35, 0.12), (0.65, 0.12), (0.78, 0.14), (0.83, 0.20), (0.875, 0.48), (0.865, 0.62), (0.82, 0.74), (0.18, 0.74), (0.135, 0.62), (0.125, 0.48), (0.17, 0.20)], ink)
    p.shape([(0.235, 0.18), (0.365, 0.18), (0.365, 0.455), (0.175, 0.455), (0.195, 0.22)], paper)
    for x in (0.225, 0.775):
        p.dot(x, 0.58, 0.055, paper)
    p.shape([(0.35, 0.665), (0.65, 0.665), (0.655, 0.705), (0.345, 0.705)], paper)
    for x in (0.32, 0.68):
        p.line([(x, 0.73), (x, 0.86)], 0.035, ink, False)


def tile(kind: str, paper: Colour, ink: Colour, around: Colour, size: int) -> Image.Image:
    """One symbol in ink on paper with rounded corners, what lies behind the corners in `around`. The wheelchair is always
    white on blue, with a thin rim of the paper where the paper is light."""
    if kind == "wheelchair":
        p = _Pen(BLUE)
        _wheelchair(p, WHITE)
        if sum(paper) > 380:
            p.d.rounded_rectangle((0, 0, FINE - 1, FINE - 1), 0.075 * FINE, outline=WHITE, width=round(0.03 * FINE))
    else:
        p = _Pen(paper)
        {"elevator": lambda: _elevator(p, ink, paper), "exit": lambda: _exit(p, ink), "stairs": lambda: _stairs(p, ink),
         "escalator": lambda: _escalator(p, ink, paper), "fire": lambda: _fire(p, ink, paper), "plane": lambda: _plane(p, ink),
         "train": lambda: _train(p, ink, paper)}[kind]()
    mask = Image.new("L", (FINE, FINE), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, FINE - 1, FINE - 1), 0.075 * FINE, fill=255)
    out = Image.new("RGB", (FINE, FINE), around)
    out.paste(p.img, (0, 0), mask)
    return out.resize((size, size), Image.LANCZOS)


def strip(kinds: tuple[str, ...], paper: Colour, ink: Colour, around: Colour, size: int, to: Path) -> None:
    """Several symbols side by side in one picture file, for a board's material."""
    page = Image.new("RGB", (size * len(kinds), size))
    for k, kind in enumerate(kinds):
        page.paste(tile(kind, paper, ink, around, size), (k * size, 0))
    to.parent.mkdir(exist_ok=True)
    page.save(to)


def part(kinds: tuple[str, ...], kind: str, mirrored: bool) -> tuple[float, float, float, float]:
    """Where a symbol is on such a strip, as a picture's uv."""
    u0, u1 = kinds.index(kind) / len(kinds), (kinds.index(kind) + 1) / len(kinds)
    return (u1, 0.0, u0, 1.0) if mirrored else (u0, 0.0, u1, 1.0)


if __name__ == "__main__":
    size, rows = 300, (((20, 22, 28), WHITE, WHITE), (WHITE, (14, 60, 38), (16, 140, 62)), (WHITE, (190, 24, 28), (200, 24, 28)))
    sheet = Image.new("RGB", ((size + 10) * len(KINDS), (size + 10) * len(rows)), (120, 120, 120))
    for r, (paper, ink, around) in enumerate(rows):
        for k, kind in enumerate(KINDS):
            sheet.paste(tile(kind, paper, ink, around, size), (k * (size + 10), r * (size + 10)))
    sheet.save(OUT / "symbols_check.png")
    assert part(("a", "b"), "b", False) == (0.5, 0.0, 1.0, 1.0)
    print("symbols drawn", sheet.size)
