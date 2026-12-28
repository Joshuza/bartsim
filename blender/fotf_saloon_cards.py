"""The printed signs and posters of the saloon, drawn into a picture of their own (signs.jpg, drawn at
0.4 mm to a pixel and written at 0.53 mm), so that they can be read from a seat. Imported by fotf_saloon.py.

What hangs in a Fleet of the Future car, and where it was seen [PHOTO] (data/car_images/fotf):
  end walls    commons_90399746: left "Emergency Evacuation" under a red strip "Emergency Equipment",
               right the blue "Where's the loop?". In 67038466: left "Are you prepared?", right the evacuation
               poster under a small white plate "For Security:". On the end doors a no entry sign and
               "Do NOT stand between cars".
  side walls   commons_67038466: the gold "Is that my train?" with a framed "Daly City";
               commons_78910750: the green "Where to board?" with its row of four pictures
  door posts   commons_90399746: the hearing loop sign, the door release, the intercom, EXIT
  under the map screens  commons_67038466, commons_117345939: the priority seating sign
  between two windows    commons_67038466, commons_90399746: four white plates, each with a red ring. The lowest shows an
               open hand, and its one long word fits "panhandling"
  bicycle area commons_149504860: the green sign
The words are BART's. Titles and signs are read off the photos. The small print of the posters cannot be
read there, so it is BART's text for the same titles at bart.gov/cars, and for the evacuation poster
the text of its train placard (bart.gov, "Train Emergency Placard"), both read on 16 December 2026.

The wheelchair, the ear, the stroller and a few others are public domain symbols, kept as outlines in
sign_pictograms.json with the source of each. The rest is drawn here.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from fotf_paint import FONT, Inside, Sheet, box, ellipse, outline, path, polygon, rgb
from fotf_parts import WORK, write_image
from fotf_saloon_parts import SIGN_BOXES, SIGN_SHEET

# Open Sans, close to the lettering on the signs. True is the heavy weight of signs, "title" the posters' titles.
FONTS = {False: FONT, True: FONT.with_name("OpenSans-w700-100.ttf"), "title": FONT.with_name("OpenSans-w630-100.ttf")}
SYMBOLS = json.loads(Path(__file__).with_name("sign_pictograms.json").read_text())

WHITE, INK, GREY = rgb(244, 244, 240), rgb(28, 30, 34), rgb(112, 114, 118)
RED, BLUE, NAVY = rgb(196, 32, 42), rgb(62, 112, 192), rgb(30, 54, 98)
GREEN, GOLD, LIME, PALE = rgb(74, 132, 46), rgb(166, 122, 44), rgb(172, 196, 52), rgb(228, 224, 182)
PLATE, DARK_PLATE = rgb(208, 206, 200), rgb(92, 92, 90)


# ---------------------------------------------------------------- type and symbols

@lru_cache(maxsize=None)
def type_line(words: str, bold: bool | str) -> tuple[np.ndarray, float]:
    """The triangles of a line of Open Sans, its baseline at 0, a capital H one unit tall; and its width."""
    import bpy  # only the lettering needs Blender
    def triangles(text: str) -> np.ndarray:
        curve = bpy.data.curves.new("type", "FONT")
        curve.font = bpy.data.fonts.load(str(FONTS[bold]), check_existing=True)
        curve.body, curve.resolution_u = text, 5
        obj = bpy.data.objects.new("type", curve)
        bpy.context.scene.collection.objects.link(obj)
        graph = bpy.context.evaluated_depsgraph_get()
        graph.update()
        mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(graph))
        mesh.calc_loop_triangles()
        out = np.array([[mesh.vertices[i].co[:2] for i in t.vertices] for t in mesh.loop_triangles])
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.curves.remove(curve)
        bpy.data.meshes.remove(mesh)
        return out
    capital = np.ptp(triangles("H")[..., 1])
    shape = triangles(words) / capital
    return shape, float(shape[..., 0].max())


def outlines(loops: list[np.ndarray]) -> Inside:
    """Inside closed outlines, holes left open (even-odd rule)."""
    tests = [polygon([tuple(p) for p in loop]) for loop in loops]

    def test(x, z):
        inside = np.zeros(x.shape, bool)
        for t in tests:
            inside ^= t(x, z)
        return inside
    return test


class Card(Sheet):
    """One sign in its own pixels: x to the right, z up from its lower edge. It is as large as its place on the sheet
    unless `size` says otherwise."""

    def __init__(self, name: str, ground: np.ndarray, size: tuple[int, int] | None = None) -> None:
        x0, y0, x1, y1 = SIGN_BOXES[name]
        w, h = size or (x1 - x0, y1 - y0)
        super().__init__(0, w, 0, h, 1.0)
        self.img[:] = ground

    def line(self, words: str, x: float, z: float, size: float, colour=WHITE, bold: bool | str = False, align: float = 0.0) -> float:
        """A line of words on the baseline z, its capitals `size` tall. align: how much of its width
        lies left of x (0 starts there, 0.5 is centred). Returns its width."""
        shape, width = type_line(words, bold)
        tris = shape * size + (x - align * width * size, z)
        (c0, r0), (c1, r1) = np.floor(tris.min((0, 1))).astype(int), np.ceil(tris.max((0, 1))).astype(int)
        c0, r0, c1, r1 = max(c0, 0), max(r0, 0), min(c1, self.w), min(r1, self.h)
        soft = 4
        cover = np.zeros(((r1 - r0) * soft, (c1 - c0) * soft), bool)
        for t in (tris - (c0, r0)) * soft:
            (a0, b0), (a1, b1) = np.maximum(np.floor(t.min(0)), 0).astype(int), np.ceil(t.max(0)).astype(int) + 1
            part = cover[b0:b1, a0:a1]
            if not part.size:
                continue
            px, pz = np.arange(a0, a0 + part.shape[1]) + 0.5, np.arange(b0, b0 + part.shape[0])[:, None] + 0.5
            side = [(q[0] - p[0]) * (pz - p[1]) - (q[1] - p[1]) * (px - p[0]) for p, q in zip(t, np.roll(t, -1, axis=0))]
            part |= np.all([s >= 0 for s in side], axis=0) | np.all([s <= 0 for s in side], axis=0)
        share = cover.reshape(r1 - r0, soft, c1 - c0, soft).mean(axis=(1, 3))[::-1, :, None]
        area = self.img[self.h - r1:self.h - r0, c0:c1]
        area += (colour - area) * share
        return width * size

    def paragraph(self, words: str, x0: float, x1: float, z: float, size: float, colour=WHITE, align: float = 0.0, step: float = 1.95) -> float:
        """Words broken into lines between x0 and x1, the first baseline at z. Returns the next baseline."""
        rows, row = [], ""
        for word in words.split():
            longer = f"{row} {word}".strip()
            if row and type_line(longer, False)[1] * size > x1 - x0:
                rows.append(row)
                longer = word
            row = longer
        for row in [*rows, row]:
            self.line(row, x0 + align * (x1 - x0), z, size, colour, align=align)
            z -= step * size
        return z

    def symbol(self, name: str, x: float, z: float, height: float, colour=WHITE) -> None:
        """A public domain symbol, its lower left corner at x, z."""
        k = height / 1000
        loops = [np.array(loop).reshape(-1, 2) * k + (x, z) for loop in SYMBOLS[name]["loops"]]
        self.fill(outlines(loops), colour, (x - 1, x + SYMBOLS[name]["width"] * k + 1, z - 1, z + height + 1))

    def strokes(self, lines: list, width: float, colour=WHITE) -> None:
        """Round-ended lines, each a list of points."""
        for points in lines:
            xs, zs = zip(*points)
            self.fill(path(points, width), colour, (min(xs) - width, max(xs) + width, min(zs) - width, max(zs) + width))

    def disc(self, x: float, z: float, r: float, colour=WHITE) -> None:
        self.fill(ellipse(x, z, r), colour, (x - r - 1, x + r + 1, z - r - 1, z + r + 1))

    def block(self, x0: float, x1: float, z0: float, z1: float, colour=WHITE, r: float = 0) -> None:
        self.fill(box(x0, x1, z0, z1, r), colour, (x0 - 1, x1 + 1, z0 - 1, z1 + 1))


# ---------------------------------------------------------------- people and things

def senior(card: Card, x: float, z: float, h: float, skirt: bool, colour=WHITE) -> None:
    """Someone bent forward on a cane, walking to the right, as on the priority seating sign."""
    at = lambda *points: [(x + u * h, z + v * h) for u, v in points]  # noqa: E731
    card.disc(x + 0.10 * h, z + 0.905 * h, 0.078 * h, colour)
    card.strokes([at((-0.03, 0.52), (0.035, 0.74))], 0.17 * h, colour)
    card.strokes([at((0.05, 0.72), (0.13, 0.56), (0.24, 0.50))], 0.055 * h, colour)
    card.strokes([at((0.21, 0.515), (0.27, 0.50), (0.27, 0.0))], 0.028 * h, colour)
    if skirt:
        card.fill(polygon(at((-0.12, 0.56), (0.07, 0.56), (0.13, 0.22), (-0.20, 0.22))), colour)
        legs = [at((-0.10, 0.24), (-0.11, 0.03), (-0.05, 0.03)), at((0.04, 0.24), (0.06, 0.03), (0.12, 0.03))]
    else:
        legs = [at((-0.05, 0.50), (-0.06, 0.26), (-0.13, 0.03), (-0.07, 0.03)), at((0.0, 0.50), (0.05, 0.27), (0.04, 0.03), (0.11, 0.03))]
    card.strokes(legs, (0.06 if skirt else 0.085) * h, colour)


def pregnant(card: Card, x: float, z: float, h: float, colour=WHITE) -> None:
    """A pregnant woman from the side, facing right."""
    at = lambda *points: [(x + u * h, z + v * h) for u, v in points]  # noqa: E731
    card.disc(x + 0.01 * h, z + 0.92 * h, 0.076 * h, colour)
    card.strokes([at((-0.02, 0.50), (-0.005, 0.76))], 0.15 * h, colour)
    card.disc(x + 0.07 * h, z + 0.545 * h, 0.105 * h, colour)
    card.fill(polygon(at((-0.09, 0.56), (0.165, 0.52), (0.10, 0.22), (-0.10, 0.22))), colour)
    card.strokes([at((-0.035, 0.25), (-0.03, 0.03), (0.03, 0.03)), at((0.045, 0.25), (0.04, 0.03), (0.09, 0.03))], 0.062 * h, colour)


def traveller(card: Card, x: float, z: float, h: float, colour) -> None:
    """Someone standing, seen from the front, between two pieces of luggage."""
    card.disc(x, z + 0.91 * h, 0.08 * h, colour)
    card.block(x - 0.15 * h, x + 0.15 * h, z + 0.44 * h, z + 0.80 * h, colour, 0.06 * h)
    card.block(x - 0.095 * h, x + 0.095 * h, z, z + 0.5 * h, colour, 0.02 * h)
    for x0, x1, top in ((-0.38, -0.18, 0.34), (0.18, 0.44, 0.46)):
        card.block(x + x0 * h, x + x1 * h, z + 0.03 * h, z + top * h, colour, 0.025 * h)
        middle = x + (x0 + x1) / 2 * h
        card.strokes([[(middle - 0.05 * h, z + top * h), (middle - 0.05 * h, z + (top + 0.07) * h), (middle + 0.05 * h, z + (top + 0.07) * h),
                       (middle + 0.05 * h, z + top * h)]], 0.025 * h, colour)


def bicycle(card: Card, x: float, z: float, w: float, colour=WHITE) -> None:
    """A bicycle w wide, its back wheel at the left."""
    r, thick = 0.21 * w, 0.034 * w
    for cx in (x + r, x + w - r):
        card.fill(lambda a, b, c=cx: np.abs(np.hypot(a - c, b - z - r) - r + thick / 2) <= thick / 2, colour, (cx - r - 1, cx + r + 1, z - 1, z + 2 * r + 1))
    at = lambda u, v: (x + u * w, z + v * w)  # noqa: E731
    back, crank, front, seat, head = at(0.21, 0.21), at(0.43, 0.20), at(0.79, 0.21), at(0.345, 0.47), at(0.675, 0.47)
    card.strokes([[back, crank, head, front], [back, at(0.355, 0.44), head], [crank, seat], [at(0.28, 0.485), at(0.41, 0.485)],
                  [head, at(0.655, 0.56), at(0.735, 0.575)]], thick, colour)
    card.disc(*crank, 0.04 * w, colour)


def ladder(card: Card, x: float, z: float, h: float, colour=WHITE) -> None:
    w = 0.42 * h
    card.strokes([[(x, z), (x, z + h)], [(x + w, z), (x + w, z + h)], *([(x, z + h * k), (x + w, z + h * k)] for k in (0.12, 0.31, 0.5, 0.69, 0.88))],
                 0.07 * h, colour)


def loop_symbol(card: Card, x: float, z: float, w: float, h: float) -> None:
    """The hearing loop symbol as BART prints it: the ear of the International Symbol of Access for Hearing
    Loss, the band from corner to corner behind it, cut into stripes below the ear, and a T."""
    ear = min(0.66 * w, 0.50 * h)  # the symbol's own band is left out: BART's runs to the corners of its sign
    k, left, foot = ear / 600, x + w / 2 - 0.45 * ear, z + 0.22 * h
    for loop in SYMBOLS["ear"]["loops"][1:3]:
        points = np.array(loop).reshape(-1, 2) * k + (left - 158 * k, foot - 58 * k)
        card.fill(outlines([points]), WHITE, (left - 1, left + ear + 1, foot - 1, foot + 800 * k))
    half = 0.085 * w
    a, b = np.array((x, z)), np.array((x + w, z + h))
    along = (b - a) / np.hypot(*(b - a))
    across = np.array((-along[1], along[0])) * half
    length = float(np.hypot(*(b - a)))

    def band(start: float, end: float) -> None:
        p, q = a + along * start * length, a + along * end * length
        shape, inside = polygon([tuple(p - across), tuple(q - across), tuple(q + across), tuple(p + across)]), box(x, x + w, z, z + h)
        card.fill(lambda u, v: shape(u, v) & inside(u, v), WHITE)
    band(0.80, 1.1)
    for k in range(5):
        band(-0.05 + 0.085 * k, -0.05 + 0.085 * k + 0.05)
    card.line("T", x + 0.80 * w, z + 0.08 * h, 0.15 * h, WHITE, bold=True, align=0.5)


# ---------------------------------------------------------------- the signs

def screws(card: Card, places: list, r: float = 7) -> None:
    for x, z in places:
        card.disc(x, z, r, rgb(120, 119, 115))
        card.disc(x, z, r * 0.5, rgb(70, 70, 68))


def release_card() -> Card:
    """Emergency Door Release: a pale plate, the handle's recess, a red label with a yellow foot."""
    card = Card("release", PLATE)
    w, h = card.w, card.h
    card.fill(outline(5, w - 5, 5, h - 5, 5), rgb(150, 148, 143))
    screws(card, [(x, z) for x in (w * 0.3, w * 0.7) for z in (24, h - 26)])
    card.block(34, w - 34, 60, 396, RED, 8)
    for k, words in enumerate(("Emergency", "Door", "Release")):
        card.line(words, w / 2, 350 - 34 * k, 18, align=0.5)
    z = card.paragraph("If instructed to open doors in emergency, pull cover panel away.", 46, w - 46, 238, 9)
    card.paragraph("DANGER. Do not touch the electric third rail.", 46, w - 46, z - 12, 9)
    card.block(46, w - 46, 262, 265, WHITE)
    card.block(34, w - 34, 60, 88, rgb(236, 214, 96))
    card.line("Pull to open", w / 2, 68, 12, RED, True, 0.5)
    return card


def intercom_card() -> Card:
    """On the rear post: the key switch plate, the red label and the intercom to the train operator."""
    card = Card("intercom", rgb(201, 198, 191))
    w = card.w
    for z0, z1, colour in ((666, 940, PLATE), (10, 530, DARK_PLATE)):
        card.block(12, w - 12, z0, z1, colour, 22)
        card.fill(outline(16, w - 16, z0 + 4, z1 - 4, 4), colour * 0.72)
        screws(card, [(x, z) for x in (38, w - 38) for z in (z0 + 26, z1 - 26)], 8)
    card.disc(w / 2, 803, 30, rgb(150, 150, 147))
    card.disc(w / 2, 803, 19, rgb(206, 205, 200))
    card.block(w / 2 - 4, w / 2 + 4, 789, 817, INK)
    card.block(12, w - 12, 548, 648, RED, 8)
    card.symbol("phone", 30, 562, 72)
    card.line("Call train", 74, 610, 19)
    card.line("operator", 74, 572, 19)
    card.line("Intercom", w / 2, 470, 15, WHITE, align=0.5)
    for x in range(72, 172, 14):
        for z in range(310, 430, 14):
            card.disc(x, z, 4, INK)
    card.disc(w / 2, 210, 34, rgb(160, 160, 157))
    card.disc(w / 2, 210, 24, rgb(206, 34, 34))
    card.line("Press to talk", w / 2, 132, 12, align=0.5)
    return card


def exit_card() -> Card:
    """EXIT, one red letter under the other, on a strip that glows in the dark."""
    card = Card("exit", PALE)
    card.fill(outline(4, card.w - 4, 4, card.h - 4, 4), PALE * 0.8)
    for k, letter in enumerate("EXIT"):
        card.line(letter, card.w / 2, card.h - 116 - 112 * k, 66, RED, True, 0.5)
    return card


def priority_card() -> Card:
    """Priority seating: three white-edged pictures on navy, the law on lime."""
    card = Card("priority", NAVY)
    h, wide = card.h, 194
    for k in range(3):
        x = 22 + k * (wide + 14)
        card.fill(outline(x, x + wide, 22, h - 22, 5), rgb(170, 192, 222))
        middle = x + wide / 2
        if k == 0:  # someone with a white cane
            senior(card, middle - 22, 52, 320, False)
        elif k == 1:
            senior(card, middle - 46, 60, 270, True)
            senior(card, middle + 22, 60, 280, False)
        else:
            pregnant(card, middle - 8, 52, 330)
    x0 = 22 + 3 * (wide + 14)
    card.block(x0, card.w - 22, 22, h - 22, LIME, 16)
    width = card.line("Federal law", x0 + 26, h - 92, 29, bold=True)
    card.line("requires", x0 + 38 + width, h - 92, 29)
    card.paragraph("these seats be made available to seniors and persons with disabilities.", x0 + 26, card.w - 36, h - 158, 29, step=2.2)
    return card


def ringed(card: Card, x: float, z: float, r: float) -> None:
    """The red ring and its bar."""
    card.fill(lambda a, b: np.abs(np.hypot(a - x, b - z) - r) <= 0.085 * r, RED, (x - 1.2 * r, x + 1.2 * r, z - 1.2 * r, z + 1.2 * r))
    d = r * 0.70
    card.strokes([[(x - d, z + d), (x + d, z - d)]], 0.15 * r, RED)


def rule_card(name: str, words: tuple[str, str], draw) -> Card:
    """One plate: a red ring over a black picture, NO and what is not allowed, and the fine."""
    card = Card(name, WHITE)
    card.fill(outline(4, card.w - 4, 4, card.h - 4, 5), rgb(138, 138, 134))  # the thin grey rim of commons_67038466
    x, z, r = card.w / 2, card.h - 106, 80
    draw(card, x, z, r)
    ringed(card, x, z, r)
    gap = 7
    # The photo's NO is only a little heavier than the words after it: the 630 weight, not the 700.
    no, rest = (type_line(w, b)[1] * 19 if w else 0 for w, b in (("NO", "title"), (words[0], False)))
    left = x - (no + (gap + rest if words[0] else 0)) / 2
    card.line("NO", left, 170, 19, RED, "title")
    if words[0]:
        card.line(words[0], left + no + gap, 170, 19, INK)
    card.line(words[1], x, 130, 19, INK, align=0.5)
    card.line("Subject to fine", x, 60, 13, GREY, align=0.5)
    return card


def food(card: Card, x: float, z: float, r: float) -> None:
    """A burger and a cup with a straw."""
    at = lambda *points: [(x + u * r, z + v * r) for u, v in points]  # noqa: E731
    card.fill(polygon(at((0.08, 0.30), (0.56, 0.30), (0.48, -0.46), (0.16, -0.46))), INK)
    card.block(x + 0.04 * r, x + 0.60 * r, z + 0.28 * r, z + 0.36 * r, INK)
    card.strokes([at((0.32, 0.34), (0.40, 0.66), (0.54, 0.70))], 0.055 * r, INK)
    bun = ellipse(x - 0.34 * r, z - 0.12 * r, 0.30 * r, 0.24 * r)
    card.fill(lambda a, b: bun(a, b) & (b > z - 0.10 * r), INK)
    for low, high in ((-0.23, -0.15), (-0.46, -0.28)):
        card.block(x - 0.64 * r, x - 0.04 * r, z + low * r, z + high * r, INK, 0.03 * r)


def cigarette(card: Card, x: float, z: float, r: float) -> None:
    card.symbol("cigarette", x - 0.66 * r, z - 0.42 * r, 0.93 * r, INK)


def radio(card: Card, x: float, z: float, r: float) -> None:
    """A portable radio with two notes over it."""
    card.block(x - 0.54 * r, x + 0.54 * r, z - 0.48 * r, z + 0.06 * r, INK, 0.05 * r)
    card.strokes([[(x - 0.36 * r, z + 0.06 * r), (x - 0.36 * r, z + 0.17 * r), (x + 0.36 * r, z + 0.17 * r), (x + 0.36 * r, z + 0.06 * r)]], 0.05 * r, INK)
    for side in (-1, 1):
        card.disc(x + side * 0.30 * r, z - 0.23 * r, 0.17 * r, WHITE)
        card.disc(x + side * 0.30 * r, z - 0.23 * r, 0.09 * r, INK)
    for u, v in ((-0.22, 0.36), (0.22, 0.42)):
        card.disc(x + u * r, z + v * r, 0.075 * r, INK)
        card.strokes([[(x + (u + 0.06) * r, z + v * r), (x + (u + 0.06) * r, z + (v + 0.30) * r), (x + (u + 0.18) * r, z + (v + 0.20) * r)]], 0.04 * r, INK)


def open_hand(card: Card, x: float, z: float, r: float) -> None:
    """A sleeve from the left and an open hand, palm up, its fingers curled up at the right."""
    at = lambda *points: [(x + u * r, z + v * r) for u, v in points]  # noqa: E731
    card.fill(polygon(at((-0.74, -0.50), (-0.40, -0.42), (-0.46, 0.04), (-0.80, 0.0))), INK)
    card.strokes([at((-0.30, -0.18), (-0.04, -0.25), (0.26, -0.22))], 0.24 * r, INK)
    card.strokes([at((0.24, -0.22), (0.50, -0.12), (0.62, 0.12))], 0.15 * r, INK)
    card.strokes([at((-0.16, -0.10), (0.02, 0.06), (0.20, 0.10))], 0.12 * r, INK)


def bike_card() -> Card:
    card = Card("bike", GREEN)
    bicycle(card, 34, 52, 236)
    card.line("Bicycle Priority Area", 306, 134, 36, bold=True)
    card.line("Subject to bike rules", 306, 66, 28)
    return card


def hearing_card() -> Card:
    card = Card("hearing", NAVY)
    loop_symbol(card, 0, 0, card.w, card.h)
    card.fill(outline(3, card.w - 3, 3, card.h - 3, 6), WHITE)
    return card


def space_card() -> Card:
    """By the wheelchair space [PHOTO] commons_90399746, its words half hidden there by a rail."""
    card = Card("space", NAVY)
    card.symbol("wheelchair", 24, 20, card.h - 40)
    x = 44 + SYMBOLS["wheelchair"]["width"] * (card.h - 40) / 1000
    width = card.line("Federal law", x, card.h - 56, 23, bold=True)
    card.line("requires", x + width + 12, card.h - 56, 23)
    card.paragraph("this space be made available to persons using wheelchairs.", x, card.w - 16, card.h - 104, 23, step=2.05)
    return card


def door_card(name: str, words: str, draw) -> Card:
    """The small plates on the door leaves: Do NOT lean on doors, Do NOT hold doors [PHOTO] commons_90399746, commons_149504860."""
    card = Card(name, WHITE)
    card.fill(outline(2, card.w - 2, 2, card.h - 2, 2), rgb(176, 176, 172))
    x, z, r = 70, card.h / 2, 52
    draw(card, x, z, r)
    ringed(card, x, z, r)
    width = card.line("Do", 138, card.h - 46, 17, INK)
    card.line("NOT", 146 + width, card.h - 46, 17, RED, True)
    card.paragraph(words, 138, card.w - 4, card.h - 82, 17, INK, step=2.1)
    return card


def leaning(card: Card, x: float, z: float, r: float) -> None:
    """Someone with their back against a door."""
    at = lambda *points: [(x + u * r, z + v * r) for u, v in points]  # noqa: E731
    card.strokes([at((0.50, 0.66), (0.50, -0.66))], 0.07 * r, INK)
    card.disc(x + 0.26 * r, z + 0.46 * r, 0.13 * r, INK)
    card.strokes([at((0.22, 0.22), (0.08, -0.10))], 0.24 * r, INK)
    card.strokes([at((0.06, -0.12), (-0.12, -0.38), (-0.30, -0.64)), at((0.10, -0.12), (0.02, -0.40), (-0.10, -0.66))], 0.11 * r, INK)


def holding(card: Card, x: float, z: float, r: float) -> None:
    """Someone with both arms out between two door leaves."""
    at = lambda *points: [(x + u * r, z + v * r) for u, v in points]  # noqa: E731
    for side in (-1, 1):
        card.strokes([at((side * 0.52, 0.62), (side * 0.52, -0.62))], 0.09 * r, INK)
        card.strokes([at((0, 0.20), (side * 0.46, 0.24))], 0.09 * r, INK)
        card.strokes([at((side * 0.06, -0.10), (side * 0.12, -0.62))], 0.11 * r, INK)
    card.disc(x, z + 0.48 * r, 0.13 * r, INK)
    card.strokes([at((0, 0.18), (0, -0.08))], 0.22 * r, INK)


def equipment_card() -> Card:
    """The red strip over the poster beside the cupboard with the extinguisher and the ladder."""
    card = Card("equipment", RED)
    ladder(card, 30, 20, 66)
    card.symbol("extinguisher", 84, 18, 70)
    card.line("Emergency Equipment", 152, 38, 31)
    x = card.w - 96
    card.strokes([[(x, 82), (x + 54, 24)], [(x + 12, 24), (x + 54, 24), (x + 54, 66)]], 11)
    return card


def security_card() -> Card:
    """The white plate over the other poster. Only "For Security:" can be read in the photo. The second line
    is a GUESS; its number is a made-up one from the 555-01xx range."""
    card = Card("security", WHITE)
    card.fill(outline(3, card.w - 3, 3, card.h - 3, 4), rgb(150, 150, 148))
    x, z = 84, card.h / 2  # an old telephone: the receiver over its body
    card.strokes([[(x - 46, z + 14), (x - 34, z + 36), (x + 34, z + 36), (x + 46, z + 14)]], 20, INK)
    card.fill(polygon([(x - 18, z + 22), (x + 18, z + 22), (x + 44, z - 42), (x - 44, z - 42)]), INK)
    card.disc(x, z - 12, 13, WHITE)
    card.line("For Security:", 166, z + 12, 30, INK, True)
    card.line("Text 510-555-0101", 166, z - 44, 30, INK)
    return card


def end_door_card(name: str) -> Card:
    """The plates on the windows of the end doors: no entry at the left, a ring at the right. The words of the first are
    hidden behind a pole in the photo, so they are a GUESS."""
    card = Card(name, WHITE)
    x, z, r = 62, card.h / 2, 48
    if name == "no_entry":
        card.disc(x, z, r, RED)
        card.block(x - 34, x + 34, z - 9, z + 9, WHITE)
        rows = (("No", False), ("entry", False))
    else:
        ringed(card, x, z, r - 4)
        rows = (("Do NOT", True), ("stand", False), ("between", False), ("cars", False))
    for k, (words, bold) in enumerate(rows):
        card.line(words, 178, card.h / 2 + 14 * len(rows) - 14 - 7 - 28 * k + 4, 15, INK, bold, 0.5)
    return card


# ---------------------------------------------------------------- the posters

FOOT = 128  # the white band at a poster's foot
POSTER = (880, 1126)  # the size a poster is drawn at; the sheet keeps some at three quarters of it


def three_quarters(img: np.ndarray) -> np.ndarray:
    """The same picture with three pixels for every four."""
    for _ in range(2):  # the rows, then the columns
        rows = img.shape[0] * 3 // 4
        img = np.repeat(img, 3, axis=0)[:rows * 4].reshape(rows, 4, img.shape[1], 3).mean(axis=1).transpose(1, 0, 2)
    return img


def welcome_poster(name: str, ground: np.ndarray, title: str, text: str) -> Card:
    """The plain posters of the new cars: a title, room for a picture, the text and a white foot."""
    card = Card(name, ground, POSTER)
    x = card.w / 2
    card.line(title, x, card.h - 190, 58, bold="title", align=0.5)
    a, b = "Welcome aboard the", "Fleet of the Future."
    width = type_line(a, False)[1] * 21 + 12 + type_line(b, True)[1] * 21
    card.line(a, x - width / 2, 400, 21)
    card.line(b, x + width / 2, 400, 21, bold=True, align=1.0)
    card.paragraph(text, 90, card.w - 90, 352, 21, align=0.5)
    card.block(0, card.w, 0, FOOT, WHITE)
    card.line("Thank you for riding.", 48, 52, 20, GREY)  # the real foot has a web address and the BART mark; the game leaves both out
    return card


def loop_poster() -> Card:
    card = welcome_poster("poster_loop", BLUE, "Where's the loop?",
                          "The center of each car has a hearing loop system for riders who use hearing aids or cochlear implants. "
                          "Consult your audiologist for optimal device settings.")
    size, x, z = 270, card.w / 2 - 135, 530
    loop_symbol(card, x, z, size, size)
    card.fill(outline(x, x + size, z, z + size, 8), WHITE)
    return card


def train_poster() -> Card:
    card = welcome_poster("poster_train", GOLD, "Is that my train?",
                          "Exterior digital signs on the side and front of the train show the train destination and line color.")
    card.fill(outline(150, card.w - 150, 590, 780, 4), WHITE)
    card.line("Daly City", card.w / 2, 652, 66, align=0.5)
    return card


def board_poster() -> Card:
    card = welcome_poster("poster_board", GREEN, "Where to board?",
                          "Decals on the train exterior mark doors that have wheelchair areas, multipurpose space, and bike areas.")
    dark = rgb(30, 58, 40)
    card.symbol("wheelchair", 110, 590, 180)
    traveller(card, 384, 590, 226, dark)
    card.symbol("stroller", 490, 590, 160)
    bicycle(card, 648, 590, 196, dark)
    return card


def prepared_poster() -> Card:
    card = welcome_poster("poster_prepared", rgb(176, 32, 46), "Are you prepared?",
                          "Become familiar with the emergency equipment and procedures on this train. "
                          "Check the emergency information posted in each car.")
    shift = 70  # the three, moved right to fill the place the BART mark had
    card.symbol("extinguisher", 176 + shift, 590, 178)
    ladder(card, 366 + shift, 590, 178, rgb(112, 16, 28))
    card.symbol("phone", 496 + shift, 590, 182)
    return card


def oblique(x0: float, z0: float, k: float):
    """Turns metres along, across and up into a place on the poster: the drawings look down on a
    train that runs from the upper left to the lower right."""
    return lambda along, across, up: (x0 + k * (0.84 * along + 0.60 * across), z0 + k * (-0.50 * along + 0.36 * across + 0.92 * up))


def train_drawing(card: Card, x: float, z: float, k: float, tunnel: bool) -> None:
    """A train beside its walkway, on an aerial structure under a pale sky or in a dark tunnel: a white roof, a blue
    wedge down its side by the nose, and dark windows in a white front. x, z: the foot of the nose."""
    at = oblique(x, z, k)

    def face(corners: list, shade) -> None:
        card.fill(polygon([at(*c) for c in corners]), shade if isinstance(shade, np.ndarray) else rgb(shade, shade + 2, shade + 6))

    def flat(a0: float, a1: float, y0: float, y1: float, up: float, shade) -> None:
        face([(a0, y0, up), (a1, y0, up), (a1, y1, up), (a0, y1, up)], shade)

    def side(a0: float, a1: float, y: float, up0: float, up1: float, shade) -> None:
        face([(a0, y, up0), (a1, y, up0), (a1, y, up1), (a0, y, up1)], shade)
    card.img[:] = rgb(44, 46, 52) if tunnel else rgb(200, 214, 234)
    flat(-30, 30, -12, 7, 0, 92 if tunnel else 180)
    for y in (-9.4, -8.0, -0.2, 1.2, 4.6, 6.0):
        flat(-30, 30, y, y + 0.14, 0.02, 60 if tunnel else 120)
    side(-30, 30, -4.4, 0, 0.8, 64 if tunnel else 118)
    flat(-30, 30, -4.4, -2.2, 0.8, 168 if tunnel else 216)
    side(-30, 0, -1.2, 0.5, 3.4, 188 if tunnel else 206)  # the car: side, roof, front
    flat(-30, 0, -1.2, 2.0, 3.4, 248)
    face([(0, -1.2, 0.5), (0, 2.0, 0.5), (0, 2.0, 3.4), (0, -1.2, 3.4)], 238)
    face([(-3.2, -1.21, 3.3), (-0.9, -1.21, 3.3), (-0.1, -1.21, 0.6), (-1.0, -1.21, 0.6)], rgb(44, 78, 140))
    for y in (-0.95, 0.12, 1.05):
        face([(0.01, y, 1.7), (0.01, y + 0.78, 1.7), (0.01, y + 0.78, 3.0), (0.01, y, 3.0)], 38)
    face([(0.01, -1.2, 0.2), (0.01, 2.0, 0.2), (0.01, 2.0, 0.6), (0.01, -1.2, 0.6)], 50)
    for a in (-5.6, -11.4, -17.2):
        side(a, a + 1.5, -1.22, 0.6, 3.0, 34)  # an open door
        for b in (a - 1.9, a + 2.2):
            side(b, b + 1.3, -1.22, 1.8, 2.9, 66)
    for a in (-7.4, -4.4, -1.6, 1.2, 4.2, 7.6):  # riders on the walkway
        (px, pz), tall = at(a, -3.2, 0.8), 1.75 * k
        card.strokes([[(px, pz + 0.1 * tall), (px, pz + 0.66 * tall)]], 0.24 * tall, WHITE)
        card.disc(px, pz + 0.90 * tall, 0.13 * tall, WHITE)


def evacuation_poster() -> Card:
    card = Card("poster_evacuation", WHITE)
    w, h = card.w, card.h
    left, right, high, split = 46, 548, 384, 560
    for z0, nose, scale, tunnel in ((512, (270, 220), 26, False), (104, (420, 208), 30, True)):
        part = Card("poster_evacuation", WHITE, (right - left, high))  # so the drawing ends at its frame
        train_drawing(part, *nose, scale, tunnel)
        card.img[h - z0 - high:h - z0, left:right] = np.clip(part.img, 0, 1)
    card.line("Aerial Structures", right - 14, 862, 17, INK, True, 1.0)
    card.paragraph("To exit train, use grab rail and inset crew step next to train door.", 346, right - 14, 834, 11.5, INK, 1.0)
    card.line("Tunnel & Subway Areas", left + 14, 196, 17, WHITE, True)
    card.paragraph("Watch your step when exiting train. Walk along walkway, to cross-passage door.", left + 14, 300, 170, 11.5, WHITE)
    card.line("Step down carefully to walkway.", left, 66, 12, GREY)
    card.block(0, w, h - 176, h, RED)
    card.line("Emergency Evacuation", 34, h - 92, 43, bold=True)
    card.line("Wait for instructions from train operator.", 34, h - 146, 20)
    x0, x1 = split + 4, w - 30
    side = (x1 - x0 - 8) / 3
    for k in range(3):  # look, listen, respond
        x, z = x0 + k * (side + 4), h - 212 - side
        card.block(x, x + side, z, z + side, INK)
        middle = x + side / 2
        if k == 0:
            card.fill(lambda a, b, m=middle, n=z + side / 2: (np.hypot(a - m, b - n + 18) < 38) & (np.hypot(a - m, b - n - 18) < 38), WHITE, (x, x + side, z, z + side))
            card.disc(middle, z + side / 2, 12, INK)
        elif k == 1:
            size = side * 0.8
            loops = [np.array(loop).reshape(-1, 2) * size / 1000 + (middle - 0.47 * size, z + 0.12 * side) for loop in SYMBOLS["ear"]["loops"][1:3]]
            card.fill(outlines(loops), WHITE, (x, x + side, z, z + side))
        else:
            traveller(card, middle, z + 0.12 * side, 0.76 * side, WHITE)
    z = h - 212 - side - 40
    for title, text in (("Look, listen, respond", "Be aware of your travel environment. Follow directions in an emergency."),
                        ("Emergency Door Release", "If instructed to open doors in emergency, pull cover panel away."),
                        ("Intercom", "To talk to train operator, press intercom button, release button, wait for operator to respond, then speak."),
                        ("Assistance", "Rescue personnel will assist passengers with disabilities. Leave wheelchairs on train.")):
        symbol = {"Intercom": "phone", "Assistance": "wheelchair"}.get(title)
        if symbol:
            card.disc(x0 + 52, z - 34, 50, rgb(206, 208, 212))
            card.symbol(symbol, x0 + 52 - SYMBOLS[symbol]["width"] * 0.031, z - 65, 62, INK)
            z -= 112
        card.line(title, x0, z, 15, RED, True)
        z = card.paragraph(text, x0, x1, z - 32, 13, INK) - 22
    card.fill(outline(3, w - 3, 3, h - 3, 4), rgb(170, 170, 168))
    return card


def signs_image():
    """Every sign in its place on one sheet, written as signs.jpg."""
    cards = {
        "release": release_card(), "intercom": intercom_card(), "exit": exit_card(), "priority": priority_card(),
        "rule_food": rule_card("rule_food", ("eating", "or drinking"), food),
        "rule_smoke": rule_card("rule_smoke", ("smoking", "or vaping"), cigarette),
        "rule_music": rule_card("rule_music", ("loud", "music"), radio),
        "rule_panhandling": rule_card("rule_panhandling", ("", "panhandling"), open_hand),
        "bike": bike_card(), "hearing": hearing_card(), "space": space_card(),
        "door_lean": door_card("door_lean", "lean on doors", leaning), "door_hold": door_card("door_hold", "hold doors", holding),
        "no_entry": end_door_card("no_entry"), "no_standing": end_door_card("no_standing"),
        "equipment": equipment_card(), "security": security_card(),
        "poster_evacuation": evacuation_poster(), "poster_loop": loop_poster(),
        "poster_train": train_poster(), "poster_board": board_poster(), "poster_prepared": prepared_poster(),
    }
    w, h = SIGN_SHEET
    sheet = np.ones((h, w, 3)) * GREY
    for name, card in cards.items():
        x0, y0, x1, y1 = SIGN_BOXES[name]
        img = card.img if card.w == x1 - x0 else three_quarters(card.img)
        sheet[y0:y1, x0:x1] = np.clip(img, 0, 1)
    # Drawn at 0.4 mm to a pixel, written at three quarters of that (0.53 mm, about a screen pixel at 1 m) and at JPEG
    # quality 84 so the D car stays under its 6 MB (fotf_parts.py SIZE_BUDGET; 84 saves 57 KB on 88, 448,227 bytes
    # against 505,339). The UVs come from SIGN_SHEET's boxes, so they do not change.
    return write_image(three_quarters(sheet), WORK / "tex" / "signs.jpg", quality=84)
