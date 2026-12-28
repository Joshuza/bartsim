"""The four boards on San Bruno's track wall and the four panels of the exhibit up in its hall, as riders can read them.

The colours are those the Cab Cam shows there in passing (brown with a blue foot, slate with a pale foot, blue, pale). What the real
boards say is not known: [GUESS]. These carry BART's own rules in our words and our drawings:
  tracks   bart.gov/guide/safety/safety (leave what fell, ask the Station Agent, stay behind the yellow tiles)
  bikes    bart.gov/guide/bikes/rules (not in the first car, never in a crowded one, no riding in the station)
  police   bart.gov/contact (a text line, an emergency number; both numbers are made up, 555-01xx)
  fare     bart.gov/tickets/contactless (the same card or phone both times, one for each rider)

The exhibit is BART's own, "Tanforan Incarceration 1942: Resilience Behind Barbed Wire". Its sections are Injustice, Resilience, Legacy
and Action, and the photo of 2026 shows RESILIENCE on the blue panel and LEGACY on the green one; which of the others is grey and which
is red is a [GUESS]. The sentences are facts from bart.gov/node/36606, told in our words. Only the one about artists who taught has
another source, topazmuseum.org/topaz-history/topaz-art-school: Chiura Obata started the art school at Tanforan, and George Matsusaburo
Hibi and others taught there. It is a memorial to people who were imprisoned, so check every fact there
before changing it, and use no invented photographs.

See them: python3 blender/san_bruno_posters.py sheet.png   (it also checks that every line fits)
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONTS = Path(__file__).resolve().parents[1] / "data/fonts"
BOLD, PLAIN = FONTS / "OpenSans-w700-87.ttf", FONTS / "OpenSans-w630-93.ttf"
W, H, SS = 1024, 708, 2  # 1.65 x 1.14 m: 1.6 mm a pixel
EDGE = 0.06  # the margin, as a part of the width
WHITE, CREAM, YELLOW, INK = (244, 244, 240), (238, 226, 196), (247, 202, 69), (38, 34, 40)


class Board:
    """One board; places in parts of its width from the left (x) and from the top (y)."""

    def __init__(self, ground: tuple[int, int, int], foot: tuple[int, int, int] | None = None, high: int = H) -> None:
        self.n, self.tall, self.high = W * SS, high / W, high
        self.img = Image.new("RGB", (W * SS, high * SS), ground)
        self.d = ImageDraw.Draw(self.img)
        self.ground = ground
        if foot:
            self.box(0, self.tall - 0.1, 1, self.tall, foot)

    def box(self, x0: float, y0: float, x1: float, y1: float, fill: tuple[int, int, int], round_: float = 0.0) -> None:
        self.d.rounded_rectangle([v * self.n for v in (x0, y0, x1, y1)], round_ * self.n, fill=fill)

    def line(self, points: list[tuple[float, float]], wide: float, fill: tuple[int, int, int]) -> None:
        self.d.line([(x * self.n, y * self.n) for x, y in points], fill=fill, width=round(wide * self.n), joint="curve")

    def ring(self, x: float, y: float, r: float, wide: float, fill: tuple[int, int, int]) -> None:
        self.d.ellipse([v * self.n for v in (x - r, y - r, x + r, y + r)], outline=fill, width=round(wide * self.n))

    def text(self, words: str, x: float, y: float, size: float, fill: tuple[int, int, int], font: Path = PLAIN, room: float = 1 - EDGE) -> None:
        """One line; y is its middle. It must end before `room`."""
        f = ImageFont.truetype(str(font), round(size * self.n))
        end = x + f.getlength(words) / self.n
        assert end <= room, f"{words!r} ends at {end:.3f}, room until {room:.3f}"
        self.d.text((x * self.n, y * self.n), words, fill=fill, font=f, anchor="lm")

    def upright(self, words: str, x: float, size: float, fill: tuple[int, int, int]) -> None:
        """A word that runs up the board's side from its foot; x is the middle of its letters."""
        f = ImageFont.truetype(str(BOLD), round(size * self.n))
        strip = Image.new("L", (round(f.getlength(words)), round(1.5 * size * self.n)), 0)
        assert strip.width < 0.94 * self.high * SS, f"{words!r} is too long for the board's side"
        ImageDraw.Draw(strip).text((0, strip.height // 2), words, fill=255, font=f, anchor="lm")
        strip = strip.rotate(90, expand=True)
        self.img.paste(Image.new("RGB", strip.size, fill), (round(x * self.n) - strip.width // 2, round(0.03 * self.n)), strip)

    def done(self) -> np.ndarray:
        return np.asarray(self.img.resize((W, self.high), Image.LANCZOS), np.float32)


def tracks() -> Board:
    b = Board((127, 116, 108), (63, 97, 134))
    b.text("Dropped something", EDGE, 0.085, 0.078, CREAM, BOLD)
    b.text("on the tracks?", EDGE, 0.17, 0.078, CREAM, BOLD)
    b.text("Leave it there.", EDGE, 0.30, 0.056, WHITE, BOLD)
    for k, words in enumerate(("Never go onto the trackway.", "Ask the Station Agent or use", "a white courtesy phone.")):
        b.text(words, EDGE, 0.385 + 0.06 * k, 0.043, WHITE, room=0.69)
    for y in (0.36, 0.49):  # two rails on their ties, and a phone between them
        b.line([(0.70, y), (0.95, y)], 0.014, CREAM)
    for k in range(5):
        b.line([(0.725 + 0.05 * k, 0.335), (0.725 + 0.05 * k, 0.515)], 0.009, CREAM)
    b.box(0.775, 0.385, 0.885, 0.465, (127, 116, 108), 0.012)
    b.box(0.785, 0.395, 0.875, 0.455, YELLOW, 0.010)
    b.box(0.800, 0.402, 0.860, 0.448, INK)
    b.text("Stay behind the yellow tiles.", EDGE, b.tall - 0.05, 0.046, WHITE, BOLD)
    return b


def bikes() -> Board:
    b = Board((103, 120, 142), (176, 178, 178))
    b.text("Bikes on BART", EDGE, 0.10, 0.098, WHITE, BOLD)
    for k, words in enumerate(("Not in the first car", "Never in a crowded car", "No riding in the station")):
        y = 0.25 + 0.095 * k
        b.box(EDGE, y - 0.012, EDGE + 0.024, y + 0.012, YELLOW)
        b.text(words, EDGE + 0.045, y, 0.046, WHITE, room=0.665)
    back, front, low = (0.735, 0.43), (0.895, 0.43), (0.805, 0.43)
    for wheel in (back, front):
        b.ring(*wheel, 0.058, 0.010, WHITE)
    seat, head = (0.782, 0.325), (0.872, 0.325)
    b.line([back, seat, low, back], 0.010, WHITE)
    b.line([low, head, seat], 0.010, WHITE)
    b.line([front, (0.865, 0.295), (0.900, 0.285)], 0.010, WHITE)
    b.line([(0.760, 0.308), (0.800, 0.308)], 0.013, WHITE)
    b.line([seat, (0.777, 0.308)], 0.010, WHITE)
    b.text("Folded bikes may ride in any car.", EDGE, b.tall - 0.05, 0.046, INK, BOLD)
    return b


def police() -> Board:
    b = Board((63, 89, 127), (40, 60, 92))
    b.text("See something?", EDGE, 0.085, 0.078, WHITE, BOLD)
    b.text("Text BART Police.", EDGE, 0.17, 0.078, WHITE, BOLD)
    b.box(EDGE, 0.25, 0.80, 0.40, WHITE, 0.024)  # a speech bubble
    b.d.polygon([(x * b.n, y * b.n) for x, y in ((0.14, 0.39), (0.22, 0.39), (0.12, 0.45))], fill=WHITE)
    b.text("510-555-0101", EDGE + 0.035, 0.325, 0.104, (40, 60, 92), BOLD, 0.79)
    b.text("Any hour, any day. You can send pictures.", EDGE, 0.51, 0.043, WHITE)
    b.text("Emergency: call 911 or 510-555-0100", EDGE, b.tall - 0.05, 0.046, YELLOW, BOLD)
    return b


def fare() -> Board:
    b = Board((171, 165, 165), (188, 188, 186))
    red = (128, 44, 46)
    b.text("Tap in. Tap out.", EDGE, 0.10, 0.098, red, BOLD)
    for k, words in enumerate(("Use the same card or phone", "when you enter and when", "you leave.", "One card or phone", "for each rider.")):
        b.text(words, EDGE, 0.225 + 0.062 * k + (0.03 if k > 2 else 0.0), 0.046, INK, room=0.67)
    for k, (words, ahead) in enumerate((("IN", 1), ("OUT", -1))):  # two gates, the way through them and the card on the reader
        y = 0.235 + 0.19 * k
        b.box(0.70, y - 0.075, 0.94, y + 0.085, red, 0.016)
        b.text(words, 0.72, y - 0.035, 0.050, WHITE, BOLD, 0.94)
        a, c = (0.73, 0.83) if ahead > 0 else (0.83, 0.73)
        b.line([(a, y + 0.04), (c, y + 0.04)], 0.012, WHITE)
        b.line([(c - ahead * 0.028, y + 0.015), (c, y + 0.04), (c - ahead * 0.028, y + 0.065)], 0.012, WHITE)
        b.box(0.855, y + 0.005, 0.925, y + 0.050, WHITE, 0.008)
        b.box(0.855, y + 0.015, 0.925, y + 0.024, INK)
    b.text("Clipper, bank card or phone", EDGE, b.tall - 0.05, 0.046, INK, BOLD)
    return b


BOARDS = {"brown": tracks, "grey": bikes, "blue": police, "pale": fare}


EXHIBIT = {  # which panel: its size in metres (san_bruno_inside.PICTURES), its ground, its section, its sentences
    "blue": ((3.05, 1.78), (59, 79, 108), "RESILIENCE", ("In 1942, nearly 8,000 people", "of Japanese descent were", "imprisoned at the Tanforan", "racetrack, where this station", "stands now.", "", "Behind the barbed wire,", "artists taught and made art.")),
    "green": ((3.05, 1.58), (101, 104, 78), "LEGACY", ("Families and artists keep", "the memory of Tanforan.", "", "A memorial to the people", "who were held here stands", "outside. It was dedicated", "in August 2022.")),
    "grey": ((2.8, 1.58), (111, 114, 111), "ACTION", ("An earlier exhibit here", "marked 70 years since", "Tanforan.", "", "This one adds personal", "stories and the work", "of artists.")),
    "red": ((2.6, 1.58), (124, 63, 56), "INJUSTICE", ("Families had to live in horse", "stables, behind barbed wire", "and armed guards. Most of", "them were American citizens.", "", "Later they were sent to", "long-term camps across", "the West and in Arkansas."))}


def exhibit(colour: str) -> np.ndarray:
    """A panel of the exhibit, as values from 0 to 255: the section's name up its side and a few sentences."""
    (wide, tall), ground, name, lines = EXHIBIT[colour]
    b = Board(ground, high=round(W * tall / wide))
    b.upright(name, 0.085, 0.088, WHITE)
    step = (b.tall - 0.12) / len(lines)
    for k, words in enumerate(lines):
        b.text(words, 0.22, 0.06 + step * (k + 0.5), 0.047, WHITE, room=0.97)
    return b.done()


def board(colour: str) -> np.ndarray:
    """The board of this colour, as values from 0 to 255."""
    return BOARDS[colour]().done()


if __name__ == "__main__":
    sheets = [board(c) for c in BOARDS]
    assert all(s.shape == (H, W, 3) for s in sheets)
    assert all(exhibit(c).shape[1] == W for c in EXHIBIT)
    if len(sys.argv) > 1:
        panels = [np.asarray(Image.fromarray(exhibit(c).astype(np.uint8)).resize((W, H))) for c in EXHIBIT]  # all to one height, for the sheet only
        Image.fromarray(np.vstack([np.hstack(r) for r in (sheets[:2], sheets[2:], panels[:2], panels[2:])]).astype(np.uint8)).save(sys.argv[1])
    print("san_bruno_posters: self-check passed")
