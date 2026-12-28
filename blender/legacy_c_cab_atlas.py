"""Draws the C car's cab pictures: data/train/legacy/tex/cab_c.jpg (the console's faces and the small signs) and
cab_c_cloth.png (the seat). legacy_c_cab.py runs it with the system's Python:  python3 blender/legacy_c_cab_atlas.py

It has the divisions of the A car's picture (legacy_cab_atlas.py), which draws whatever the two cabs share. Everything is
drawn here; no photo is copied. The words are those on Arlen's photo of 2006, with the A car's legends where it is too small to read.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import legacy_c_cab_layout as CC
import legacy_cab_layout as C
from legacy_cab_atlas import (FONTS, INK, OUT, Sheet, digit_bars, draw_radio, draw_signs, draw_small, draw_textures, mm_face, under_cup)

C.SWATCHES = {**C.SWATCHES, **CC.PAINT}  # before anything is drawn: the shared pictures take this car's paint
CREAM, WARM, CAP, WORD = (200, 197, 178), (208, 196, 170), (27, 27, 30), (146, 146, 144)
SILVER, SILVER_DARK = (182, 182, 178), (112, 111, 107)


def silver_key(s: Sheet, box, words: str = "", size: float = 2.2, colour=WORD) -> None:
    """A black cap that dips in the middle, between two silver rails: every key and lamp of this console."""
    a, b, c, d = box
    s.rect(a, b, c, d, SILVER_DARK)
    s.rect(a, b + 0.5, c, b + 2.4, SILVER)
    s.rect(a, d - 2.4, c, d - 0.5, SILVER)
    s.rect(a + 0.8, b + 3.0, c - 0.8, d - 3.0, CAP, 0.8)
    s.rect(a + 2.2, b + 4.0, c - 2.2, (b + d) / 2, (38, 38, 42), 0.8)
    if words:
        s.word(words, (a + c) / 2, (b + d) / 2, size, colour)


def on_mm(u0, u1, v0, v1) -> tuple[float, float, float, float]:
    return *mm_face(u0, v0), *mm_face(u1, v1)


def draw_communications(s: Sheet) -> None:
    for (u, v, _), text, dv in zip(CC.KNOBS, ("VOLUME", "CHANNEL"), (0.100, 0.100)):
        s.word(text, *mm_face(u, v + dv), 3.0)
    x, y = mm_face(*CC.KNOBS[1][:2])
    for k, text in enumerate("1234"):  # [reddit] thduhgg4lsdd1: four channels
        t = np.radians(160 - 40 * k)
        s.word(text, x + 14.0 * np.cos(t), y - 14.0 * np.sin(t), 2.6)
    for (col, row), words in zip(CC.COMM_KEYS, CC.COMM_WORDS):
        x, y = mm_face(*CC.comm_key(col, row))
        a, b = CC.COMM_KEY[0] * C.FACE_W * 500, CC.COMM_KEY[1] * C.FACE_H * 500
        s.rect(x - a - 0.8, y - b - 1.6, x + a + 0.8, y + b + 1.6, SILVER)
        silver_key(s, (x - a, y - b, x + a, y + b), words, 2.5)


def draw_middle(s: Sheet) -> None:
    a, b, c, d = on_mm(*CC.LCD_PLATE)
    s.rect(a, b, c, d, WARM, 1)
    s.draw.rectangle([*s.p(a, b), *s.p(c, d)], outline=(150, 138, 114), width=2)
    for x, y in ((a + 5, b + 5), (c - 5, b + 5), (a + 5, d - 5), (c - 5, d - 5)):
        s.dot(x, y, 2.6, (30, 29, 28))
    a, b, c, d = on_mm(*CC.LCD)
    s.rect(a, b, c, d, (52, 54, 50), 4)
    s.rect(a + 1.0, b + 1.0, c - 1.0, d - 1.0, (108, 118, 108), 4)
    u0, u1, v0, v1 = CC.LEDS
    for k in range(3):
        x, y = mm_face(u0 + (u1 - u0) * (0.13 + 0.37 * k), (v0 + v1) / 2)
        s.dot(x, y, 3.2, (120, 114, 102))
        s.dot(x, y, 2.3, (44, 44, 44))
        s.word(str(k + 1), x, y - 6.5, 2.4)
    s.word("NZSC", *mm_face(u0 - 0.014, (v0 + v1) / 2), 2.4)
    s.word("VERIFY\nTRAIN\nLENGTH", *mm_face(CC.VERIFY[0] - 0.045, CC.VERIFY[1] + 0.02), 2.4)
    x, y = mm_face(*CC.KNOBS[2][:2])
    for k in range(9):
        t = np.radians(200 - 27.5 * k)
        s.word(str(k + 2), x + 11.5 * np.cos(t), y - 11.5 * np.sin(t), 2.0)
    s.word("TRAIN\nLENGTH", x, y + 21, 3.2)
    a, b, c, d = on_mm(*CC.KEYPAD)
    s.rect(a, b, c, d, (36, 38, 42), 2)
    for k, text in enumerate("123C456D789EA0BF"):
        x, y = a + (c - a) * (0.155 + 0.23 * (k % 4)), b + (d - b) * (0.155 + 0.23 * (k // 4))
        pale = text in "ABCDEF"
        s.rect(x - 7.3, y - 7.3, x + 7.3, y + 7.3, (226, 226, 220) if pale else (54, 60, 70), 1.6)
        s.word(text, x, y, 6.4, (34, 34, 38) if pale else (222, 222, 218))
    for text, v in (("ENTER", 0.560), ("NEXT", 0.625), ("BACK", 0.745), ("CLEAR", 0.815)):
        s.word(text, (CC.KEYPAD[1] + 0.008) * C.FACE_W * 1000, v * C.FACE_H * 1000, 2.2, anchor="lm")
    x, y = mm_face(*CC.KNOBS[3][:2])
    s.word("POWER/", x + 6.5, y - 5.5, 1.9, anchor="lm")
    s.word("CONTRAST", x + 3.5, y + 6.5, 1.9, anchor="lm")
    for text, u in (("ON\nYES", 0.408), ("OFF\nNO", 0.444), ("SKIP", 0.482)):
        x, y = mm_face(u, 0.910)
        s.word(text, x, y - (2.3 if text == "SKIP" else 0), 2.2)
        s.line([(x - 5, y), (x + 5, y)], 0.45, INK)


def draw_utilities(s: Sheet) -> None:
    for cup, text in zip(CC.GUARDS, ("UNCOUPLE X", "UNCOUPLE Y", "REVERSE")):
        under_cup(s, text, cup, CC.KEY_ROWS[0][2])
    legends = ("PARKING\nBRAKE ON", "PARKING\nBRAKE OFF", "DEFOGGER\nCAB HEAT\nLOW   HIGH", "LAMP\nTEST", "PANEL LIGHTS\n \nLOW   HIGH", "OVERHEAD\nLIGHTS", "READING\nLIGHT", "INSPECTION\nLIGHTS")
    for box, text in zip(CC.KEY_ROWS, legends):
        silver_key(s, on_mm(*box), text, 1.7, (206, 206, 204))
    for box in CC.BLANKS:
        a, b, c, d = on_mm(*box)
        s.rect(a, b, c, d, (12, 12, 13), 1)
    for name, text in (("key_blue", "HOLD/DOOR\nCLOSE"), ("key_red", "AIR\nHORN"), ("key_black", "ELECTRIC\nHORN")):
        a, b, c, d = on_mm(*CC.BIG_KEYS[name])
        s.rect(a, b, c, d, (22, 20, 22), 1.5)
        s.rect(a + 3, b + 3, c - 3, d - 3, C.SWATCHES[name], 1.2)
        s.word(text, (a + c) / 2, (b + d) / 2, 2.6, (150, 140, 142))


def draw_face(atlas: Image.Image) -> None:
    w, h = C.FACE_W * 1000, C.FACE_H * 1000
    s = Sheet("face", w, h, CREAM)
    s.rect(0.262 * w, 0, 0.636 * w, h, WARM)
    for u in (0.262, 0.636):
        s.line([(u * w, 0), (u * w, h)], 0.8, (92, 84, 72))
    s.line([(0, 0.6), (w, 0.6)], 1.2, (92, 84, 72))
    draw_communications(s)
    draw_middle(s)
    draw_utilities(s)
    for u, v in ((0.026, 0.045), (0.213, 0.050), (0.028, 0.960), (0.234, 0.955), (0.296, 0.040), (0.600, 0.040), (0.280, 0.150), (0.618, 0.150), (0.280, 0.505),
                 (0.618, 0.505), (0.280, 0.880), (0.618, 0.860), (0.300, 0.970), (0.605, 0.970), (0.664, 0.050), (0.958, 0.045), (0.664, 0.955), (0.968, 0.950)):
        s.screw(*mm_face(u, v))
    s.onto(atlas, 1.0, 43)


def draw_panel(atlas: Image.Image) -> None:
    """The lamp panel: brown, black caps with grey words between silver rails, and the unlit digits in their colours."""
    s = Sheet("panel", 470, 77, (140, 124, 106))
    for name, (x0, y0, x1, y1) in CC.LAMPS["caps"].items():
        a, b, c, d = x0, 77 - y1, x1, 77 - y0
        s.rect(a - 2.6, b - 1.2, c + 2.6, d + 1.2, SILVER_DARK, 0.6)
        s.rect(a - 2.2, b - 0.8, a - 0.6, d + 0.8, SILVER)
        s.rect(c + 0.6, b - 0.8, c + 2.2, d + 0.8, SILVER)
        s.rect(a, b, c, d, CAP, 0.8)
        s.rect(a + 1.5, b + 1.5, c - 1.5, (b + d) / 2, (36, 36, 40), 0.8)
        if words := CC.LAMPS["words"].get(name):
            s.word(words, (a + c) / 2, (b + d) / 2, {1: 2.4, 2: 2.8, 4: 2.0}[words.count("\n") + 1], (112, 104, 100))
    for which, colour in (("command", (92, 76, 52)), ("actual", (46, 72, 46))):
        x0, y0, x1, y1 = CC.LAMPS[which]
        s.rect(x0, 77 - y1, x1, 77 - y0, (24, 20, 16))
        for bar in digit_bars(x0, x1, y0, y1):
            s.draw.polygon([s.p(x, 77 - y) for x, y in bar], colour)
    for text, x in (("COMMAND", 131), ("MPH", 162), ("ACTUAL", 191)):
        s.word(text, x, 77 - 14, 3.6, (40, 35, 30))
    for x, y in ((105, 62), (105, 12), (218, 62), (218, 12), (86, 7), (12, 30), (378, 9), (449, 41)):
        s.screw(x, 77 - y, 2.3)
    s.onto(atlas, 0.8, 45)


def draw_right(atlas: Image.Image) -> None:
    """The raised block at the right: a cream plate with the buttons, over the blue one of MANUAL CONTROL. [COMMONS], [350] 0:45"""
    (u0, u1), (v0, v1) = C.RIGHT_U, C.RIGHT_V
    s = Sheet("right", (u1 - u0) * C.FACE_W * 1000, (v1 - v0) * C.FACE_H * 1000, C.SWATCHES["console"])

    def at(u, v):
        return (u - u0) * C.FACE_W * 1000, (v - v0) * C.FACE_H * 1000
    s.rect(*at(1.037, -0.44), *at(1.340, 0.525), CREAM)
    s.draw.rectangle([*s.p(*at(1.037, -0.44)), *s.p(*at(1.340, 0.525))], outline=(60, 54, 46), width=3)
    silver_key(s, (*at(CC.READY[0], CC.READY[2]), *at(CC.READY[1], CC.READY[3])), "READY", 2.4)
    a, b, c, d = *at(CC.MODE_LABELS[0], CC.MODE_LABELS[2]), *at(CC.MODE_LABELS[1], CC.MODE_LABELS[3])
    s.rect(a - 1.2, b - 1.2, c + 1.2, d + 1.2, (22, 22, 23))
    kx, step = at(*CC.MODE)[0], (d - b) / 4
    for k, text in enumerate(("AUTOMATIC", "ROAD MAN", "OFF", "YARD MAN")):
        y = b + step * (k + 0.5)
        s.rect(a + 0.4, y - step / 2 + 0.7, c - 0.4, y + step / 2 - 0.7, (214, 214, 208))
        s.word(text, (a + c) / 2, y, 2.6, (24, 24, 26))
        s.line([(c + 1.5, y), (kx, y)], 0.7, INK)
    for u, v in ((1.066, 0.130), (1.112, 0.130), (1.066, 0.370), (1.112, 0.370), (1.145, 0.115), (1.145, 0.380), (1.266, 0.380), (1.045, 0.515), (1.330, 0.515),
                 (1.047, -0.425), (1.330, -0.425)):
        s.screw(*at(u, v), 2.2)
    s.rect(*at(C.MANUAL_PLATE[0], C.MANUAL_PLATE[2]), *at(C.MANUAL_PLATE[1], C.MANUAL_PLATE[3]), C.SWATCHES["blue"], 1.5)
    su, sv0, sv1 = C.SLOT
    s.rect(at(su, 0)[0] - 1.9, at(0, sv0)[1], at(su, 0)[0] + 1.9, at(0, sv1)[1], (10, 14, 20), 1.9)
    for text, v in (("STOP", 0.690), ("NEUTRAL", C.NEUTRAL_V), ("RUN", 0.925)):
        s.word(text, *at(1.115, v), 2.7, (16, 40, 66))
    for u, v in ((1.064, 0.588), (1.291, 0.588), (1.064, 0.980), (1.291, 0.980)):
        s.screw(*at(u, v), 2.4)
    s.onto(atlas, 1.0, 8)


def draw_knob_top(atlas: Image.Image) -> None:
    """The top of the mode knob, black, PRESS TO TURN in white on an arc of about 120 degrees, 25 mm from its middle: the knob's
    lobes reach 39 mm. [COMMONS]"""
    s = Sheet(CC.KNOB_BOX, 82, 67, C.SWATCHES["soft_black"])
    font = ImageFont.truetype(str(FONTS / "Arimo-w700.ttf"), 4.5 * s.ky / 0.716)
    text = "PRESS TO TURN"
    for k, letter in enumerate(text):
        turn = (k - (len(text) - 1) / 2) * 10.2
        tile = Image.new("L", (60, 60), 0)
        ImageDraw.Draw(tile).text((30, 30), letter, 255, font, anchor="mm")
        t = np.radians(90 - turn)
        x, y = s.p(41 + 23.8 * np.cos(t), 33.5 - 23.8 * np.sin(t))
        s.img.paste((206, 206, 202), (round(x) - 30, round(y) - 30), tile.rotate(-turn))
    s.onto(atlas, 0.4, 46)


def draw_breakers(atlas: Image.Image) -> None:
    """The steel plate of switches on the cabinet behind the operator. [ABC7] 0:34 and 1:34; its small words cannot be read, so
    they are ruled lines."""
    s = Sheet(CC.BREAKER_BOX, 456, 182, C.SWATCHES["steel"])
    for x0, x1 in ((6, 276), (290, 450)):
        s.draw.rectangle([*s.p(x0, 6), *s.p(x1, 176)], outline=(92, 92, 90), width=3)
        for x in (x0 + 9, x1 - 9):
            for y in (15, 167):
                s.screw(x, y, 3.5)
    for k in range(7):
        s.rect(28 + 33 * k, 26, 52 + 33 * k, 28, (92, 92, 90))
        s.rect(28 + 33 * k, 150, 46 + 33 * k, 152, (92, 92, 90))
    s.onto(atlas, 1.0, 47)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    atlas = Image.new("RGB", C.ATLAS, C.SWATCHES["console"])
    d = ImageDraw.Draw(atlas)
    for k, colour in enumerate(C.SWATCHES.values()):
        d.rectangle([k * C.CELL, 0, (k + 1) * C.CELL - 1, C.CELL - 1], colour)
    for draw in (draw_right, draw_radio, draw_signs, draw_small, draw_face, draw_panel, draw_knob_top, draw_breakers):
        draw(atlas)
    draw_textures(atlas, "navy", "cab_c_cloth.png")
    atlas.save(OUT / "cab_c.jpg", quality=92, subsampling=0)


if __name__ == "__main__":
    main()
