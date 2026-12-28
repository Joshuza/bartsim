"""Draws the legacy cab's pictures: data/train/legacy/tex/cab.jpg (plain colours, the console's faces with their engraved words,
the small signs), cab_cloth.png (the seat, a small tile) and cab_visor.png (the film of the sun shade). legacy_cab.py runs it with the system's Python, since
Blender's has no Pillow:  python3 blender/legacy_cab_atlas.py

Everything is drawn here; no photo is copied. The words are those on the consoles in the photos listed in
data/legacy/CAB.md. Words that no photo shows clearly enough to read are left out: the A car's three knobs at the left, the
pale keys under them and the note between them.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import legacy_cab_layout as C

OUT = C.ROOT / "data" / "train" / "legacy" / "tex"
FONTS = C.ROOT / "data" / "fonts"
OVER = 2  # drawn at twice the size, then shrunk, for smooth edges
INK, PALE = (48, 44, 40), (214, 208, 196)


class Sheet:
    """One picture of the atlas, drawn in units of its own (width, height), y down."""

    def __init__(self, box: str, width: float, height: float, colour) -> None:
        x0, y0, x1, y1 = C.BOXES[box]
        self.at, self.size = (x0, y0), (x1 - x0, y1 - y0)
        self.kx, self.ky = self.size[0] * OVER / width, self.size[1] * OVER / height
        self.img = Image.new("RGB", (self.size[0] * OVER, self.size[1] * OVER), colour)
        self.draw = ImageDraw.Draw(self.img)

    def p(self, x: float, y: float) -> tuple[float, float]:
        return x * self.kx, y * self.ky

    def rect(self, x0, y0, x1, y1, colour, r: float = 0.0) -> None:
        self.draw.rounded_rectangle([*self.p(x0, y0), *self.p(x1, y1)], r * self.kx, colour)

    def dot(self, x, y, r, colour) -> None:
        (a, b), k = self.p(x, y), r * self.kx
        self.draw.ellipse([a - k, b - k, a + k, b + k], colour)

    def line(self, points, width, colour) -> None:
        self.draw.line([self.p(*q) for q in points], colour, max(1, round(width * self.kx)), joint="curve")

    def word(self, text, x, y, high, colour=INK, font="Arimo-w550.ttf", anchor="mm") -> None:
        """Centred on (x, y); `high` is the height of its capitals."""
        self.draw.text(self.p(x, y), text, colour, ImageFont.truetype(str(FONTS / font), high * self.ky / 0.716), anchor=anchor, align="center",
                       spacing=high * self.ky * 0.45)

    def screw(self, x, y, r=2.6) -> None:
        self.dot(x + 0.25, y + 0.35, r * 1.12, (96, 88, 76))
        self.dot(x, y, r, (170, 168, 160))
        self.dot(x, y, r * 0.45, (58, 55, 50))

    def onto(self, atlas: Image.Image, grain: float = 0.0, seed: int = 0) -> None:
        small = self.img.resize(self.size, Image.LANCZOS)
        if grain:
            small = grained(small, grain, seed)
        atlas.paste(small, self.at)


def grained(img: Image.Image, amount: float, seed: int) -> Image.Image:
    """A fine even grain, so that paint does not look like plastic. No dirt, no patches."""
    a = np.asarray(img, float)
    out = a * (1 + amount * 0.010 * np.random.default_rng(seed).normal(0, 1, a.shape[:2]))[..., None]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def mm_face(u: float, v: float) -> tuple[float, float]:
    return u * C.FACE_W * 1000, v * C.FACE_H * 1000


def under_cup(s: Sheet, text: str, cup: tuple, keys: float) -> None:
    """A guarded button's name, between the foot of its cup and the keys below it (their top edge, `keys`, is a share of the face)."""
    u, v, r = cup[:3]
    x, foot = mm_face(u, v)
    foot += r * 1450 * 0.866  # the nut's flat side (legacy_cab_console.py build_face)
    top = keys * C.FACE_H * 1000
    y = min((foot + top) / 2, foot + 4.0)
    assert y - 1.1 > foot + 1 and y + 1.1 < top - 1, f"{text} is covered by its cup or by the keys"
    s.word(text, x, y, 2.2)


def draw_face(atlas: Image.Image) -> None:
    """The console's face in millimetres. [PHOTO] 67734237 and 64380630 for the layout, the preserved console for the words."""
    w, h = C.FACE_W * 1000, C.FACE_H * 1000
    s = Sheet("face", w, h, C.SWATCHES["console"])
    s.rect(0, 0, 0.265 * w, h, (190, 184, 160))  # the communications panel is a shade greener
    for u in (0.265, 0.645):
        s.line([(u * w, 0), (u * w, h)], 0.7, (92, 84, 72))
    s.line([(0, 0.6), (w, 0.6)], 1.2, (92, 84, 72))
    # communications panel: a thin frame round the knobs and one round the keys
    s.draw.rectangle([*s.p(11, 28), *s.p(113, 77)], outline=(128, 120, 102), width=2)
    s.rect(11, 82, 113, 197, (112, 106, 92))
    s.rect(12.5, 83.5, 111.5, 195.5, (176, 170, 148))
    x0, y0 = mm_face(*C.comm_key(1, 1))
    s.rect(x0 - 15, y0 - 12, x0 + 15, y0 + 42, (214, 196, 104))  # the yellow note: its words cannot be read, so it is only ruled
    for k in range(5):
        s.line([(x0 - 11, y0 - 4 + 5.5 * k), (x0 + 11 - 3 * (k % 2), y0 - 4 + 5.5 * k)], 0.7, (150, 128, 66))
    # middle: screen surround, lamps, legends
    u0, u1, v0, v1 = C.LCD
    (a, b), (c, d) = mm_face(u0, v0), mm_face(u1, v1)
    s.rect(a - 1.2, b - 1.2, c + 1.2, d + 1.2, (120, 112, 96), 7)
    s.rect(a, b, c, d, (54, 56, 50), 6)
    s.rect(a + 1.5, b + 2.5, c - 1.5, d - 1.5, (118, 128, 112), 5)
    for k, u in enumerate((0.315, 0.340, 0.365)):
        x, y = mm_face(u, 0.647)
        s.dot(x, y, 3.0, (120, 114, 102))
        s.dot(x, y, 2.2, (150, 152, 140))
        s.word(str(k + 1), x, y - 7.0, 2.4)
    s.word("NZSC", *mm_face(0.287, 0.647), 2.4)
    s.word("VERIFY\nTRAIN\nLENGTH", *mm_face(0.295, 0.735), 2.4)
    x, y = mm_face(*C.KNOBS[3][:2])
    for k in range(9):  # train length 2 to 10, round the knob
        t = np.radians(200 - 27.5 * k)
        s.word(str(k + 2), x + 11.5 * np.cos(t), y - 11.5 * np.sin(t), 2.0)
    s.word("TRAIN\nLENGTH", x, y + 24, 3.4)
    ku1 = C.KEYPAD[1]
    for text, v in (("ENTER", 0.585), ("NEXT", 0.655), ("BACK", 0.775), ("CLEAR", 0.835)):
        s.word(text, (ku1 + 0.008) * w, v * h, 2.3, anchor="lm")
    x, y = mm_face(*C.KNOBS[4][:2])
    s.word("POWER/", x + 9, y - 3.0, 2.2, anchor="lm")
    s.word("CONTRAST", x + 9, y + 3.0, 2.2, anchor="lm")
    for text, u in (("ON\nYES", 0.408), ("OFF\nNO", 0.444), ("SKIP", 0.482)):
        x, y = mm_face(u, 0.940)
        s.word(text, x, y - (2.3 if text == "SKIP" else 0), 2.2)
        s.line([(x - 5, y), (x + 5, y)], 0.45, INK)
    # right: what the guarded buttons and the keys do
    for cup, text in zip(C.GUARDS, ("UNCOUPLE X", "UNCOUPLE Y", "REVERSE")):
        under_cup(s, text, cup, C.KEY_ROWS[0][2])
    legends = ("PARKING\nBRAKE\nON", "PARKING\nBRAKE\nOFF", "CAB HEAT", "LAMP\nTEST", "PANEL\nLIGHTS", "OVERHEAD\nLIGHTS", "READING\nLIGHTS", "MAP\nSPOT",
               "AUX\nON", "AUX\nOFF")
    for (u0, u1, v0, v1), text in zip(C.KEY_ROWS, legends):
        (a, b), (c, d) = mm_face(u0, v0), mm_face(u1, v1)
        s.rect(a, b, c, d, (196, 196, 192))
        s.rect(a, b + 3.6, c, d - 3.6, (128, 126, 120))
        s.rect(a + 0.9, b + 4.6, c - 0.9, d - 4.6, (98, 104, 108), 1.0)
        if text:
            s.word(text, (a + c) / 2, (b + d) / 2, 2.0, (222, 224, 222))
    draw_caps(s)
    for u, v in ((0.035, 0.025), (0.225, 0.030), (0.040, 0.965), (0.228, 0.965), (0.303, 0.045), (0.602, 0.040), (0.277, 0.125), (0.630, 0.125), (0.277, 0.49),
                 (0.630, 0.49), (0.279, 0.855), (0.630, 0.855), (0.306, 0.970), (0.605, 0.970), (0.686, 0.040), (0.949, 0.035), (0.686, 0.966), (0.949, 0.962)):
        s.screw(*mm_face(u, v))
    s.onto(atlas, 1.0, 3)


def draw_caps(s: Sheet) -> None:
    """The tops of the keys that stand off the face: each key's own part of the picture lies on it."""
    for col, row in C.COMM_KEYS:
        x, y = mm_face(*C.comm_key(col, row))
        a, b = C.COMM_KEY[0] * C.FACE_W * 500, C.COMM_KEY[1] * C.FACE_H * 500
        colour = {(1, 0): "key_pink", (2, 0): "key_mint", (2, 1): "key_pink"}.get((col, row), "key_cream")
        s.rect(x - a, y - b, x + a, y + b, C.SWATCHES[colour], 1.5)
        s.rect(x - a + 2, y - b + 2, x + a - 2, y + b - 2, tuple(min(255, c + 14) for c in C.SWATCHES[colour]), 1.5)
    u0, u1, v0, v1 = C.KEYPAD
    (a, b), (c, d) = mm_face(u0, v0), mm_face(u1, v1)
    s.rect(a, b, c, d, (40, 42, 46), 2)
    for k, text in enumerate("123C456D789EA0BF"):
        x, y = a + (c - a) * (0.155 + 0.23 * (k % 4)), b + (d - b) * (0.155 + 0.23 * (k // 4))
        pale = text in "ABCDEF"
        s.rect(x - 7.6, y - 7.6, x + 7.6, y + 7.6, (222, 222, 216) if pale else (58, 62, 68), 1.6)
        s.word(text, x, y, 6.6, (34, 34, 38) if pale else (222, 222, 218))
    for name, text in (("key_blue", "HOLD\nDOOR CLOSE"), ("key_red", "AIR\nHORN"), ("key_black", "ELECTRIC\nHORN")):
        u0, u1, v0, v1 = C.BIG_KEYS[name]
        (a, b), (c, d) = mm_face(u0, v0), mm_face(u1, v1)
        s.rect(a, b, c, d, (22, 20, 22), 1.5)
        s.rect(a + 2.5, b + 2.5, c - 2.5, d - 2.5, C.SWATCHES[name], 1.5)
        s.word(text, (a + c) / 2, (b + d) / 2, 2.7, (206, 204, 204))


def seven(s: Sheet, box, colour) -> None:
    """Two unlit seven-segment digits in their window: the segments show pale on the black."""
    x0, y0, x1, y1 = box  # y up from the panel's foot
    s.rect(x0, 77 - y1, x1, 77 - y0, (24, 20, 16))
    for bar in digit_bars(x0, x1, y0, y1):
        s.draw.polygon([s.p(x, 77 - y) for x, y in bar], colour)


def digit_bars(x0, x1, y0, y1):
    """The fourteen bars of a two-digit window, as polygons in the panel's millimetres; the digits lean four degrees."""
    d = C.LAMPS["digit"]
    left, foot = (x0 + x1 - 2 * d["width"] - d["gap"]) / 2, (y0 + y1 - d["height"]) / 2
    t, w, h = d["stroke"], d["width"], d["height"]
    for k in range(2):
        ox = left + k * (w + d["gap"])
        for a, b, c, e in ((t, h - t, w - t, h), (w - t, h / 2, w, h - t / 2), (w - t, t / 2, w, h / 2), (t, 0, w - t, t), (0, t / 2, t, h / 2),
                           (0, h / 2, t, h - t / 2), (t, h / 2 - t / 2, w - t, h / 2 + t / 2)):
            g = 0.25
            yield [(ox + x + 0.07 * (y - h / 2), foot + y) for x, y in ((a + g, b + g), (c - g, b + g), (c - g, e - g), (a + g, e - g))]


CAP_WORDS = {"brk2": "BRK 2", "brk3": "BRK 3", "brake_on": "BRAKE\nON", "friction_brake": "FRICTION\nBRAKE", "auxiliaries": "AUXILIARIES", "bypass": "BYPASS\nACTIVATED",
             "door_open": "DOOR\nOPEN", "dynamic_brake": "DYNAMIC\nBRAKE", "propulsion": "PROPULSION", "cut_out": "DYNAMIC AND\nPROPULSION\nCUT-OUT"}


def draw_panel(atlas: Image.Image) -> None:
    s = Sheet("panel", 470, 77, (166, 155, 136))
    for name, (x0, y0, x1, y1) in C.LAMPS["caps"].items():
        s.rect(x0 - 3, 77 - y1 - 1.5, x1 + 3, 77 - y0 + 1.5, C.SWATCHES["cap_frame"], 1)
        s.rect(x0, 77 - y1, x1, 77 - y0, (98, 22, 28), 1.2)
        s.rect(x0 + 1.5, 77 - y1 + 1.5, x1 - 1.5, 77 - (y0 + y1) / 2, (108, 27, 33), 1.0)
        if name in CAP_WORDS:
            size = 2.0 if name == "cut_out" else 2.2 if name in ("auxiliaries", "propulsion", "bypass") else 2.9
            s.word(CAP_WORDS[name], (x0 + x1) / 2, 77 - (y0 + y1) / 2, size, (176, 108, 104))
    seven(s, C.LAMPS["command"], (150, 126, 88))
    seven(s, C.LAMPS["actual"], (62, 104, 66))
    for text, x in (("COMMAND", 131), ("MPH", 162), ("ACTUAL", 191)):
        s.word(text, x, 77 - 16, 3.4, (40, 35, 30))
    for x, y in ((105, 60), (105, 12), (218, 60), (218, 12), (98, 8), (12, 34), (376, 8), (447, 38)):
        s.screw(x, 77 - y, 2.3)
    s.onto(atlas, 0.8, 5)


def draw_right(atlas: Image.Image) -> None:
    """The raised block at the right: u and v as on the face."""
    (u0, u1), (v0, v1) = C.RIGHT_U, C.RIGHT_V
    s = Sheet("right", (u1 - u0) * C.FACE_W * 1000, (v1 - v0) * C.FACE_H * 1000, C.SWATCHES["console"])

    def at(u, v):
        return (u - u0) * C.FACE_W * 1000, (v - v0) * C.FACE_H * 1000
    s.draw.rectangle([*s.p(*at(1.037, -0.44)), *s.p(*at(1.340, 0.525))], outline=(108, 100, 86), width=3)
    a, b, c, d = *at(C.READY[0], C.READY[2]), *at(C.READY[1], C.READY[3])
    s.rect(a, b, c, d, (190, 190, 186))
    s.rect(a, b + 4, c, d - 4, (52, 58, 64))
    s.word("READY", (a + c) / 2, (b + d) / 2, 2.4, (170, 176, 178))
    a, b = at(1.075, -0.400)
    s.rect(a, b, a + 25, b + 13, (214, 212, 204), 2)  # a paper label nobody can read on the photos
    x, y = at(*C.DOA)
    s.rect(x - 13, y - 13, x + 9, y + 11, (150, 20, 34))
    s.word("DOA\nTEST", x - 10, y + 7, 1.6, (220, 200, 196), anchor="lm")
    x, y = at(*C.STOP)
    s.word("STOP", x - 27.5, y, 2.4)  # clear of the mushroom
    a, b, c, d = *at(C.MODE_LABELS[0], C.MODE_LABELS[2]), *at(C.MODE_LABELS[1], C.MODE_LABELS[3])
    s.rect(a - 0.8, b - 0.8, c + 0.8, d + 0.8, (30, 30, 30))
    kx, ky = at(*C.MODE)
    step = (d - b) / 4
    for k, text in enumerate(("AUTOMATIC", "ROAD MAN", "OFF", "YARD MAN")):
        y = b + step * (k + 0.5)
        s.rect(a + 0.4, y - step / 2 + 0.7, c - 0.4, y + step / 2 - 0.7, (178, 184, 184))
        s.word(text, (a + c) / 2, y, 2.6, (24, 24, 26))
        s.line([(c + 1.5, y), (kx, y)], 0.7, INK)
    for u, v in ((1.066, 0.130), (1.112, 0.130), (1.066, 0.370), (1.112, 0.370), (1.145, 0.115), (1.145, 0.380), (1.266, 0.380), (1.045, 0.515), (1.330, 0.515)):
        s.screw(*at(u, v), 2.2)
    a, b, c, d = *at(C.MANUAL_PLATE[0], C.MANUAL_PLATE[2]), *at(C.MANUAL_PLATE[1], C.MANUAL_PLATE[3])
    s.rect(a, b, c, d, C.SWATCHES["blue"], 1.5)
    su, sv0, sv1 = C.SLOT
    s.rect(at(su, 0)[0] - 1.9, at(0, sv0)[1], at(su, 0)[0] + 1.9, at(0, sv1)[1], (10, 14, 20), 1.9)
    for text, v in (("STOP", 0.690), ("NEUTRAL", C.NEUTRAL_V), ("RUN", 0.925)):
        s.word(text, *at(1.115, v), 2.7, (16, 40, 66))
    for u, v in ((1.064, 0.588), (1.291, 0.588), (1.064, 0.980), (1.291, 0.980)):
        s.screw(*at(u, v), 2.4)
    s.onto(atlas, 1.0, 8)


def draw_cluster(atlas: Image.Image) -> None:
    """The black CONTROL CONSOLE on the sill, which sets the train's destination sign. [PHOTO] 64380630"""
    s = Sheet("cluster", 330, 132, (44, 45, 48))
    s.rect(16, 18, 316, 122, (176, 180, 182), 2)
    s.rect(20, 28, 162, 74, (22, 26, 26), 3)
    s.rect(30, 38, 152, 64, (38, 62, 56), 1)  # its green display: dark, what it showed cannot be read
    s.word("CONTROL CONSOLE", 88, 84, 7, (24, 26, 30), "Arimo-w700.ttf")
    s.rect(24, 98, 54, 110, (30, 32, 36), 1)
    for x, text in ((82, "A"), (134, "B")):
        s.rect(x - 13, 94, x + 13, 108, (206, 210, 210), 1)
        s.word(text, x, 101, 4)
    s.word("DESTINATION", 108, 114, 4)
    for x, y, text in ((196, 48, ""), (196, 84, "ENTER")):
        s.rect(x - 14, y - 8, x + 14, y + 8, (206, 210, 210), 1)
        s.word(text, x, y, 3.4)
    for k, text in enumerate(("1", "2", "3", "4", "5", "6", "7", "8", "9", "", "0", "")):
        x, y = 240 + 26 * (k % 3), 34 + 22 * (k // 3)
        s.rect(x - 11, y - 9, x + 11, y + 9, (206, 210, 210), 1)
        s.word(text, x, y, 6)
    s.onto(atlas, 0.5, 9)


def draw_radio(atlas: Image.Image) -> None:
    """The train radio: a mobile head with a two-line display and a keypad. [PHOTO] 64380630, [VIDEO] VJwRmwJ-pRo"""
    s = Sheet("radio", 160, 54, (30, 31, 34))
    s.rect(33, 8, 101, 40, (14, 18, 20), 2)
    s.rect(36, 9, 98, 39, (28, 52, 58), 1)
    s.dot(17, 18, 8, (18, 18, 20))
    s.dot(17, 18, 5.5, (52, 53, 56))
    s.dot(17, 42, 5, (18, 18, 20))
    for k in range(5):
        s.rect(37 + 12.4 * k, 43, 47 + 12.4 * k, 49, (66, 72, 76), 1)
    for k in range(16):
        x, y = 112 + 11.5 * (k % 4), 13 + 9.6 * (k // 4)
        s.rect(x - 4.4, y - 3.3, x + 4.4, y + 3.3, (196, 92, 40) if k == 15 else (150, 152, 152), 1.2)
        s.word("123A456B789C*0#"[k:k + 1], x, y, 3.2, (24, 24, 26))
    s.onto(atlas, 0.4, 10)


def draw_signs(atlas: Image.Image) -> None:
    """The yellow signs. [PHOTO] 64380630: the triangle's small words can be read there, the round label's cannot."""
    s = Sheet("phones", 80, 67, C.SWATCHES["wall"])
    s.draw.polygon([s.p(*q) for q in ((40, 1), (78, 57), (78, 66), (2, 66), (2, 57))], (226, 186, 34))
    s.rect(2, 50, 78, 66, (24, 24, 24))
    s.word("Use of Personal Electronic\nDevices are prohibited while\noperating this vehicle.", 40, 58, 2.7, (226, 186, 34))
    for x, y in ((40, 18), (24, 38), (56, 38)):
        s.dot(x, y, 10, (206, 40, 40))
        s.dot(x, y, 7.8, (238, 234, 224))
        s.rect(x - 2.2, y - 5, x + 2.2, y + 5, (24, 24, 24), 0.8)
        s.line([(x - 6, y - 6), (x + 6, y + 6)], 2.2, (206, 40, 40))
    s.onto(atlas, 0.4, 11)
    s = Sheet("caution", 82, 67, C.SWATCHES["ledge"])
    s.draw.ellipse([*s.p(1, 1), *s.p(81, 66)], (24, 24, 22))
    s.draw.ellipse([*s.p(2.5, 2.5), *s.p(79.5, 64.5)], (228, 198, 28))
    s.draw.polygon([s.p(*q) for q in ((41, 7), (62, 42), (20, 42))], (24, 24, 22))
    s.draw.polygon([s.p(*q) for q in ((41, 14), (55.5, 38.5), (26.5, 38.5))], (228, 198, 28))
    s.rect(39.6, 20, 42.4, 31, (24, 24, 22), 1)
    s.dot(41, 35, 1.7, (24, 24, 22))
    s.rect(16, 45, 66, 57, (24, 24, 22))
    for y, x in ((48, 45), (51, 42), (54, 38)):
        s.line([(41 - x / 2, y), (41 + x / 2, y)], 0.8, (168, 146, 30))
    s.onto(atlas, 0.4, 12)


def draw_small(atlas: Image.Image) -> None:
    s = Sheet("door_box", 124, 142, C.SWATCHES["console"])
    for text, x, y in (("OPEN", 32, 121), ("RELEASE", 32, 47), ("CLOSE", 94, 121)):
        s.word(text, x, y, 3.2)
    for x, y in ((63, 12), (6, 70), (63, 134)):
        s.screw(x, y, 3)
    s.onto(atlas, 0.8, 13)
    s = Sheet("grille", 320, 234, C.SWATCHES["steel"])  # the slotted plate in front of the operator's feet
    for row in range(2):
        for k in range(12):
            x, y = 32 + 23 * k, 28 + 98 * row
            s.rect(x, y, x + 9, y + 78, (18, 18, 18), 4.5)
    s.onto(atlas, 1.2, 14)
    s = Sheet("paint", 100, 50, C.SWATCHES["wall"])
    s.onto(atlas, 0.3, 16)
    s = Sheet("mat", 32, 32, C.SWATCHES["floor"])  # ribbed black rubber
    for k in range(16):
        s.rect(2 * k, 0, 2 * k + 0.9, 32, (62, 60, 57))
    s.onto(atlas, 1.0, 17)
    s = Sheet("manual", 159, 40, (150, 146, 136))  # the bar of the handle [PHOTO] 67734237
    s.word("MANUAL CONTROL", 79, 20, 9, (62, 58, 52))
    s.onto(atlas, 1.5, 18)


def draw_textures(atlas: Image.Image, colour: str = "teal", name: str = "cab_cloth.png") -> None:
    rng = np.random.default_rng(20)
    x0, y0, x1, y1 = C.BOXES["brushed"]
    grain = rng.normal(0, 1, (y1 - y0, x1 - x0))
    grain = sum(np.roll(grain, k, 1) for k in range(24)) / 24 ** 0.5
    steel = np.array(C.SWATCHES["steel"]) * (1 + 0.018 * grain[..., None])
    atlas.paste(Image.fromarray(np.clip(steel, 0, 255).astype(np.uint8)), (x0, y0))
    # The seat cloth, a coarse weave of teal and near-black threads [PHOTO] 64380630. It repeats, so it wraps at the edges.
    n = 128
    yy, xx = np.mgrid[0:n, 0:n]
    over = ((xx // 2 + yy // 2) % 2).astype(float)
    thread = 0.62 + 0.55 * over + rng.normal(0, 0.10, (n, n))
    cloth = np.array(C.SWATCHES[colour]) * thread[..., None]
    Image.fromarray(np.clip(cloth, 0, 255).astype(np.uint8)).save(OUT / name)


def visor() -> Image.Image:
    """The sun shade: a clean smoky brown film. The colour is what the film lets through: sim/src/legacyCab.js multiplies the view
    behind it by this. The alpha is for Blender only."""
    return Image.new("RGBA", (64, 32), (148, 122, 82, 165))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    atlas = Image.new("RGB", C.ATLAS, C.SWATCHES["console"])
    d = ImageDraw.Draw(atlas)
    for k, colour in enumerate(C.SWATCHES.values()):
        d.rectangle([k * C.CELL, 0, (k + 1) * C.CELL - 1, C.CELL - 1], colour)
    for draw in (draw_face, draw_panel, draw_right, draw_cluster, draw_radio, draw_signs, draw_small, draw_textures):
        draw(atlas)
    atlas.save(OUT / "cab.jpg", quality=92, subsampling=0)
    visor().save(OUT / "cab_visor.png")


if __name__ == "__main__":
    main()
