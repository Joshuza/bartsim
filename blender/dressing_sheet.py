"""The one picture sheet of the small things in the stations: colours, notices, labels, and marks on floors and walls.

Everything is drawn here from shapes and our own plain words. The photos in data/stations and data/reference/stations were only
looked at: no photo, logo or real notice is copied. The upper part is solid pictures for the models of build_station_dressing.py. The
lower part is dark marks on nothing (gum, scuffs, stains, a shadow underfoot), whose alpha says how much of the floor's light they take.

  python3 blender/dressing_sheet.py [OUT]        writes assets/sf/dressing.webp
SLOTS gives each picture's place, and is read inside Blender too, where there is no Pillow: so Pillow is imported only to draw.
"""
from __future__ import annotations

import math
import random
import sys
from pathlib import Path

SIZE = 1024  # the layout's units; the picture is SCALE times as many pixels, so every uv_box stays as it was
SCALE = 2  # The notices drawn sharp enough to read from the platform
GAP = 8  # px round each picture, filled with its own edge, so that small mipmaps do not mix neighbours
OUT = Path(__file__).resolve().parents[1] / "assets" / "sf" / "dressing.webp"
STATIONS = Path(__file__).resolve().parents[1] / "data" / "stations"

BLUE, WHITE, INK, RED = (20, 74, 136), (238, 238, 232), (34, 36, 40), (186, 34, 30)
COLOURS = {
    "steel": (150, 153, 155), "steel_dark": (84, 87, 90), "grey": (128, 130, 130), "white": (222, 221, 214), "concrete": (164, 160, 150),
    "black": (26, 27, 29), "red": (172, 30, 26), "orange": (226, 82, 22), "yellow": (232, 186, 30), "blue": (30, 78, 138),
    "rubber": (44, 45, 47), "wood": (150, 118, 78), "bird": (126, 124, 120), "bird_dark": (66, 65, 64), "bird_wing": (168, 165, 158), "pink": (176, 98, 88), "paper": (226, 222, 208),
}
NOTICES = (  # sheets of paper: heading, lines, colour of the band
    ("Elevator out\nof service", "Please ask the\nstation agent\nfor help with\nyour trip.", RED),
    ("Escalator\nrepairs", "Use the stairs\nor the elevator\nuntil Friday.", BLUE),
    ("Night\ncleaning", "Floors may\nbe wet after\nmidnight.", (36, 110, 84)),
    ("Lost\nsomething?", "Ask at the booth\nor call the lost\nproperty office.", BLUE),
)
CASES = (  # framed posters: words, ground, ink, picture
    ("Stay behind\nthe yellow\nstrip", BLUE, WHITE, "strip"),
    ("Let riders\noff first", (238, 190, 44), INK, "doors"),
    ("Hold the\nhandrail", (36, 110, 84), WHITE, "stairs"),
    ("Weekend\ntrack work", (236, 236, 230), BLUE, "track_work"),  # a service notice in place of the bike sign
)
SIZES = {  # px, wide and high; the marks come last
    **{f"case_{i}": (152, 220) for i in range(len(CASES))}, "wet_floor": (96, 200), **{f"notice_{i}": (120, 164) for i in range(len(NOTICES))},
    "call_front": (112, 164), "danger": (176, 140), "warning": (112, 140), "cone": (40, 140), "hose_front": (148, 180), "no_smoking": (108, 140),
    "newspaper": (148, 110), "extinguisher": (72, 108), "bin_front": (100, 108), "grille": (64, 64), "niche": (72, 108), "alarm": (56, 56),
    **{name: (28, 28) for name in COLOURS},
    "gum_0": (148, 148), "gum_1": (148, 148), "scuff_0": (200, 120), "scuff_1": (200, 120), "spill": (148, 148), "worn": (128, 128), "shadow": (80, 80),
    "streaks_0": (148, 188), "streaks_1": (148, 188), "smear": (200, 120),
}
MARKS = ("gum_0", "gum_1", "scuff_0", "scuff_1", "spill", "worn", "shadow", "streaks_0", "streaks_1", "smear")


def _packed() -> dict[str, tuple[int, int, int, int]]:
    """Rows of pictures from the top, in the order of SIZES: name to (left, top, right, bottom) in px."""
    slots, x, y, high = {}, GAP, GAP, 0
    for name, (w, h) in SIZES.items():
        if x + w + GAP > SIZE or name == MARKS[0]:
            x, y, high = GAP, y + high + 2 * GAP, 0
        slots[name] = (x, y, x + w, y + h)
        x, high = x + w + 2 * GAP, max(high, h)
    assert y + high + GAP <= SIZE, f"the sheet is full: {y + high} px"
    return slots


# the stone and brick of the benches, in the room left beside other pictures, so that every older picture stays where it was
STONES = {"terrazzo": (792, 828, 888, 924), "aggregate": (904, 828, 1000, 924), "brick": (792, 940, 1000, 1012), "brick_blue": (460, 548, 652, 604),
          "wood_red": (924, 8, 988, 40)}  # North Berkeley's benches
ADVERT = {"advert_wide": (668, 548, 988, 610)}  # over a stairwell's opening, in room left over too
# 12th and 19th St: the benches are the walls' own brick, cut from the picture the station's builder lays on them, so that a wall drawn
# again takes its benches with it: run this file after proc_red_oakland.py. BRICK_LIGHT is the baked light on those walls at a bench's
# height, over what stationDressing.js gives a bench's front (STATION_LIGHT: 0.52), then corrected on pictures of the game until the
# fronts were on average within 2 % of the wall over and beside them in red, green and blue
BRICKS = {"brick": "red_12th", "brick_blue": "red_19th"}
BRICK_LIGHT = {"brick": (1.296, 1.315, 1.234), "brick_blue": (1.319, 1.218, 1.099)}
WALL_BRICKS = 8, 24  # bricks and courses in a wall's picture
BRICK_ACROSS, BRICK_UP = 5, 8  # bricks and courses in the picture
BRICK_M = (0.2031, 0.0677)  # one brick with its joint, as the walls have it

SLOTS = _packed() | STONES | ADVERT


def uv_box(name: str) -> tuple[float, float, float, float]:
    """A picture's left, bottom, right and top in the sheet, 0 to 1 from the lower left corner as Blender counts."""
    x0, y0, x1, y1 = SLOTS[name]
    return (x0 / SIZE, 1 - y1 / SIZE, x1 / SIZE, 1 - y0 / SIZE)


def _draw_all():
    import numpy as np
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import dressing_cases

    chance = random.Random(1597)
    font = lambda px, face=1: dressing_cases.font(px, 0 if face == 1 else 7)  # Open Sans, bold or regular  # noqa: E731
    SS = 2  # drawn twice as large, then scaled down

    def canvas(name, ground):
        w, h = SIZES[name]
        image = Image.new("RGB", (w * SS, h * SS), ground)
        return image, ImageDraw.Draw(image), w * SS, h * SS

    def words(d, at, text, px, ink, face=1, anchor="la", gap=4, within=None):
        """Draws text and returns its box. Text that would leave `within` (by default the canvas less 4 px) is set
        smaller until it fits, down to 85 % of `px`; past that the layout is wrong and the build stops."""
        x0, y0, x1, y1 = within or (4, 4, d.im.size[0] - 4, d.im.size[1] - 4)
        align = "center" if anchor[0] == "m" else "left"
        for size in range(round(px), round(px * 0.85) - 1, -1):
            box = d.multiline_textbbox(at, text, font=font(size, face), anchor=anchor, spacing=gap, align=align)
            if box[0] >= x0 and box[1] >= y0 and box[2] <= x1 and box[3] <= y1:
                d.multiline_text(at, text, font=font(size, face), fill=ink, anchor=anchor, spacing=gap, align=align)
                return box
        raise ValueError(f"{text!r} at {px} px does not fit in {(x0, y0, x1, y1)}: {box}")

    def solid(name):
        if name in COLOURS:
            image, *_ = canvas(name, COLOURS[name])
            return image
        kind, _, number = name.rpartition("_")
        if kind == "notice":
            heading, lines, band = NOTICES[int(number)]
            image, d, w, h = canvas(name, (240, 238, 230))
            d.rectangle((0, 0, w, h * 0.36), fill=band)
            words(d, (16, 18), heading, 36, WHITE, within=(16, 0, w - 16, h * 0.36 - 8))
            words(d, (16, h * 0.42), lines, 26, INK, gap=9)  # bold and large: thin lines burnt out in the sun at San Bruno
            for x in (w * 0.06, w * 0.94):  # tape on the corners
                d.rectangle((x - 14, 0, x + 14, 10), fill=(214, 206, 176))
            return image
        if kind == "case" and CASES[int(number)][3] == "track_work":  # a printed service notice: a band, a few lines and the closed stretch
            text, ground, ink, _ = CASES[int(number)]
            image, d, w, h = canvas(name, ground)
            margin = 26  # one left edge for every line, measured, not placed by eye
            title = d.multiline_textbbox((margin, 24), text, font=font(40), spacing=6)
            band = title[3] + 22  # the band ends a set gap under the title's last line
            d.rectangle((0, 0, w, band), fill=ink)
            words(d, (margin, 24), text, 40, WHITE, gap=6, within=(margin, 0, w - margin, band - 12))
            body = words(d, (margin, band + 20), "Saturday and Sunday\none track is closed\nfor repairs. Trains\nrun every 20 minutes.", 21, INK, 0, gap=8,
                         within=(margin, band, w - margin, h))
            y, left, right, a, b = body[3] + 42, w * 0.10, w * 0.90, w * 0.38, w * 0.66
            for dy in (-7, 7):  # two tracks, and one through the work zone
                d.line((left, y + dy, a, y + dy), fill=ink, width=5)
                d.line((b, y + dy, right, y + dy), fill=ink, width=5)
            d.line((a, y, b, y), fill=ink, width=5)
            for x in (a, b):
                d.line((x, y - 7, x, y + 7), fill=ink, width=5)
            for k in range(5):  # the closed track: yellow and black hatching over the single-track stretch
                x = a + 18 + k * (b - a - 36) / 4
                d.polygon(((x - 10, y - 16), (x + 4, y - 16), (x + 10, y - 28), (x - 4, y - 28)), fill=(236, 190, 40))
            for x in (0.10, 0.38, 0.66, 0.90):
                d.ellipse((w * x - 11, y - 11, w * x + 11, y + 11), fill=WHITE, outline=INK, width=4)
            foot = words(d, (margin, y + 28), "Allow extra time\nfor your trip.", 21, INK, 1, gap=8, within=(margin, y + 20, w - margin, h - 20))
            d.rectangle((margin, foot[3] + 10, w * 0.45, foot[3] + 12), fill=(150, 150, 146))
            return image
        if kind == "case" and CASES[int(number)][3] in dressing_cases.PICTURES:  # finished notices in BART's sign style
            w, h = SIZES[name]
            return dressing_cases.draw(CASES[int(number)][3], w * SCALE, h * SCALE)
        if kind == "case":
            text, ground, ink, picture = CASES[int(number)]
            image, d, w, h = canvas(name, ground)
            words(d, (20, 22), text, 42, ink, gap=6)
            if picture == "strip":
                d.rectangle((0, h * 0.74, w, h * 0.84), fill=(236, 190, 40))
                for k in range(12):
                    d.ellipse((k * 28 + 4, h * 0.775, k * 28 + 14, h * 0.775 + 10), fill=(200, 154, 24))
                d.rectangle((0, h * 0.84, w, h), fill=(20, 24, 30))
                for x in (0.36, 0.60):
                    d.ellipse(((x - 0.04) * w, h * 0.47, (x + 0.04) * w, h * 0.515), fill=WHITE)
                    d.rounded_rectangle(((x - 0.06) * w, h * 0.525, (x + 0.06) * w, h * 0.72), 10, fill=WHITE)
            elif picture == "doors":
                d.rounded_rectangle((w * 0.14, h * 0.45, w * 0.86, h * 0.93), 14, fill=(206, 210, 212))
                d.rectangle((w * 0.36, h * 0.50, w * 0.64, h * 0.93), fill=INK)
                for k, x in enumerate((0.42, 0.5, 0.58)):
                    d.ellipse(((x - 0.03) * w, h * (0.60 + 0.03 * (k % 2)), (x + 0.03) * w, h * (0.64 + 0.03 * (k % 2))), fill=ground)
                    d.rounded_rectangle(((x - 0.035) * w, h * (0.65 + 0.03 * (k % 2)), (x + 0.035) * w, h * 0.90), 6, fill=ground)
            elif picture == "stairs":
                for k in range(6):
                    d.rectangle((w * 0.12 * k + w * 0.14, h * (0.88 - 0.07 * k), w * 0.92, h * (0.95 - 0.07 * k)), fill=(220, 232, 224) if k % 2 else (176, 206, 190))
                d.line((w * 0.10, h * 0.70, w * 0.80, h * 0.38), fill=(238, 190, 44), width=14)
            return image
        image, d, w, h = canvas(name, COLOURS["steel"])
        if name == "wet_floor":
            d.rectangle((0, 0, w, h), fill=(236, 190, 30))
            words(d, (w / 2, 24), "CAUTION", 36, INK, anchor="ma")
            d.polygon(((w / 2, 100), (w - 34, 236), (34, 236)), outline=INK, width=9)
            d.ellipse((w / 2 + 6, 136, w / 2 + 24, 154), fill=INK)
            d.line(((w / 2 - 22, 218), (w / 2 + 2, 190), (w / 2 + 12, 160), (w / 2 - 18, 170)), fill=INK, width=10)
            words(d, (w / 2, 262), "WET\nFLOOR", 46, INK, anchor="ma")
        elif name == "call_front":
            d.rectangle((0, 0, w, h), fill=COLOURS["blue"])
            words(d, (w / 2, 16), "STATION\nAGENT", 36, WHITE, anchor="ma", within=(10, 8, w - 10, 108))
            d.rounded_rectangle((34, 116, w - 34, h - 66), 12, fill=COLOURS["steel"])
            for k in range(5):
                d.rectangle((58, 134 + 15 * k, w - 58, 140 + 15 * k), fill=INK)
            d.ellipse((w / 2 - 22, 216, w / 2 + 22, 260), fill=RED)
            words(d, (w / 2, h - 50), "Push to talk", 24, WHITE, 0, "ma")
        elif name == "danger":
            d.rectangle((0, 0, w, h), fill=WHITE)
            d.rectangle((10, 10, w - 10, 100), fill=INK)
            d.ellipse((40, 16, w - 40, 94), fill=RED)
            words(d, (w / 2, 55), "DANGER", 54, WHITE, anchor="mm", within=(56, 20, w - 56, 90))
            words(d, (w / 2, 120), "LIVE THIRD RAIL", 37, INK, anchor="ma")
            words(d, (w / 2, 178), "DO NOT GO\nON THE TRACK", 32, RED, anchor="ma")
        elif name == "warning":
            d.rectangle((0, 0, w, h), fill=WHITE)
            d.rectangle((8, 8, w - 8, 70), fill=RED)
            words(d, (w / 2, 39), "STAFF ONLY", 33, WHITE, anchor="mm", within=(18, 12, w - 18, 66))
            words(d, (w / 2, 90), "No entry past\nthis point.\nTrains run at\nall hours.", 28, INK, 0, "ma", 8)
        elif name == "cone":
            d.rectangle((0, 0, w, h), fill=COLOURS["orange"])
            d.rectangle((0, h * 0.20, w, h * 0.40), fill=(232, 232, 226))
            d.rectangle((0, h * 0.50, w, h * 0.62), fill=(232, 232, 226))
        elif name == "hose_front":
            d.rectangle((0, 0, w, h), fill=COLOURS["steel_dark"])
            d.rectangle((10, 10, w - 10, h - 10), outline=(120, 124, 126), width=5)
            d.rectangle((34, 96, w - 34, h - 92), fill=(30, 32, 34))
            for k in range(6):  # the folded hose behind the glass
                d.rounded_rectangle((52 + 32 * k, 110, 72 + 32 * k, h - 104), 8, fill=(196, 188, 166))
            for y, text in ((28, "FIRE HOSE"), (h - 74, "EXTINGUISHER")):
                d.rectangle((34, y, w - 34, y + 48), fill=RED)
                words(d, (w / 2, y + 24), text, 30, WHITE, anchor="mm", within=(48, y + 4, w - 48, y + 44))
        elif name == "no_smoking":
            d.rectangle((0, 0, w, h), fill=WHITE)
            d.rectangle((62, 88, 154, 106), fill=INK)
            d.ellipse((40, 24, w - 40, 24 + w - 80), outline=RED, width=16)
            d.line((66, 50, w - 66, 134), fill=RED, width=16)
            words(d, (w / 2, 178), "NO SMOKING", 31, INK, anchor="ma")
            words(d, (w / 2, 222), "No vaping", 28, INK, 0, "ma")
        elif name == "newspaper":
            d.rectangle((0, 0, w, h), fill=(214, 210, 196))
            words(d, (w / 2, 10), "The Morning Post", 33, INK, anchor="ma")
            d.line((12, 54, w - 12, 54), fill=INK, width=3)
            d.rectangle((14, 66, w * 0.5, 146), fill=(120, 122, 120))
            for column, x in enumerate((0.54, 0.77)):
                for k in range(16):
                    d.rectangle((x * w, 68 + 9 * k, (x + 0.20 - 0.03 * chance.random()) * w, 71 + 9 * k), fill=(110, 108, 102))
            for k in range(6):
                d.rectangle((14, 158 + 9 * k, w * 0.5, 161 + 9 * k), fill=(110, 108, 102))
        elif name == "extinguisher":
            d.rectangle((0, 0, w, h), fill=RED)
            d.rectangle((14, 60, w - 14, 156), fill=(236, 232, 220))
            for k in range(6):
                d.rectangle((24, 72 + 13 * k, w - 24 - 10 * (k % 3), 77 + 13 * k), fill=(90, 90, 90))
        elif name == "bin_front":
            d.rectangle((0, 0, w, h), fill=COLOURS["white"])
            d.rounded_rectangle((34, 22, w - 34, 78), 8, fill=(24, 25, 27))
            words(d, (w / 2, 106), "TRASH", 38, (60, 64, 68), anchor="ma")
        elif name == "grille":
            d.rectangle((0, 0, w, h), fill=(70, 73, 76))
            for y in range(6, h, 12):
                for x in range(6, w, 12):
                    d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(20, 21, 22))
        elif name == "niche":
            d.rectangle((10, 10, w - 10, h - 10), fill=(58, 60, 62))
            d.rectangle((24, 20, w - 24, h * 0.62), fill=(34, 35, 37))
            d.ellipse((26, h * 0.62, w - 26, h * 0.84), fill=(176, 180, 182))
            d.ellipse((w / 2 - 8, h * 0.70, w / 2 + 8, h * 0.76), fill=(40, 42, 44))
        elif name == "alarm":
            d.rectangle((0, 0, w, h), fill=RED)
            d.rectangle((18, 40, w - 18, 60), fill=WHITE)
            words(d, (w / 2, 8), "FIRE", 24, WHITE, anchor="ma")
            words(d, (w / 2, 74), "PULL", 22, WHITE, anchor="ma")
        return image

    def stone(name):
        """Ground stone, cast concrete and brick, drawn from chance: no artist's pattern is copied (Millbrae's benches)."""
        x0, y0, x1, y1 = SLOTS[name]
        w, h = (x1 - x0) * SS, (y1 - y0) * SS
        if name in BRICKS:
            wall = Image.open(STATIONS / BRICKS[name] / "tex_proc" / "enclosure.jpg").convert("RGB")
            wide, high = (size / count for size, count in zip(wall.size, WALL_BRICKS))
            image = wall.crop((0, 0, round(BRICK_ACROSS * wide), round(BRICK_UP * high)))
            for row in range(1, BRICK_UP, 2):  # these courses begin and end in half a brick, which must be the same one
                half = image.crop((0, round(row * high), round(wide / 2), round((row + 1) * high)))
                image.paste(half.transpose(Image.Transpose.FLIP_LEFT_RIGHT), (image.width - half.width, round(row * high)))
            lit = np.asarray(image, float) * np.array(BRICK_LIGHT[name]) ** (1 / 2.2)
            return Image.fromarray(np.clip(lit, 0, 255).astype("uint8")).resize((w, h), Image.LANCZOS)
        if name == "wood_red":  # varnished slats, YouTube OdRCbAlknHc t335: grain along them
            image = Image.new("RGB", (w, h), (112, 58, 40))
            d = ImageDraw.Draw(image)
            for y in range(0, h, 3):
                shade = chance.uniform(0.82, 1.14)
                d.line((0, y, w, y + chance.uniform(-3, 3)), fill=tuple(int(v * shade) for v in (112, 58, 40)), width=3)
            return image
        ground, chips, count, size = {"terrazzo": ((84, 100, 90), ((50, 66, 58), (122, 128, 116), (66, 84, 74), (150, 152, 142)), 1500, (1.0, 3.4)),
                                      "aggregate": ((158, 153, 142), ((132, 126, 116), (178, 173, 162), (112, 106, 98)), 900, (0.6, 2.0))}[name]
        image = Image.new("RGB", (w, h), ground)
        d = ImageDraw.Draw(image)
        for _ in range(count):
            x, y, r = chance.uniform(0, w), chance.uniform(0, h), chance.uniform(*size)
            d.polygon([(x + r * chance.uniform(0.6, 1.2) * math.cos(a), y + r * chance.uniform(0.6, 1.2) * math.sin(a)) for a in (0.3, 1.6, 2.9, 4.4, 5.6)], fill=chance.choice(chips))
        return image

    def mark(name):
        """How dark the mark is, 0 to 1, as a picture of grey."""
        w, h = (2 * v for v in SIZES[name])
        image = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(image)
        kind = name.rpartition("_")[0] or name
        if kind == "gum":  # trodden flat: small dark rounds with ragged edges
            for _ in range(13 if name == "gum_0" else 8):
                x, y, r = chance.uniform(24, w - 24), chance.uniform(24, h - 24), chance.uniform(3.5, 8)
                edge = [(x + r * chance.uniform(0.75, 1.2) * math.cos(a), y + r * chance.uniform(0.7, 1.1) * math.sin(a)) for a in [k * math.tau / 10 for k in range(10)]]
                d.polygon(edge, fill=chance.randint(110, 170))
            return image.filter(ImageFilter.GaussianBlur(1.2))
        if kind == "scuff":  # soles and wheels drag along the platform: soft, nearly straight, side by side. Short curved strokes read as little drawings
            for soft, count, wide, dark in ((7, 7, (8, 18), (26, 52)), (1.5, 8, (2, 3), (26, 48))):
                layer = Image.new("L", (w, h), 0)
                for _ in range(count):
                    x, y, a, reach = chance.uniform(110, w - 110), chance.uniform(50, h - 50), chance.gauss(0.0, 0.09), chance.uniform(30, 85)
                    ImageDraw.Draw(layer).line([(x - reach * math.cos(a), y - reach * math.sin(a)), (x + reach * math.cos(a), y + reach * math.sin(a))], fill=chance.randint(*dark), width=chance.randint(*wide))
                image = ImageChops.lighter(image, layer.filter(ImageFilter.GaussianBlur(soft)))
            return image
        if kind == "spill":  # a dried drink: a faint pool with a darker rim and drops beside it
            edge = [(w / 2 + w * (0.26 + 0.05 * math.sin(3 * a + 1) + 0.025 * math.sin(7 * a)) * math.cos(a), h / 2 + h * (0.22 + 0.04 * math.sin(2 * a)) * math.sin(a)) for a in [k * math.tau / 60 for k in range(60)]]
            d.polygon(edge, fill=52)
            d.line([*edge, edge[0]], fill=104, width=5)
            for _ in range(9):
                x, y, r = chance.uniform(30, w - 30), chance.uniform(30, h - 30), chance.uniform(2, 6)
                d.ellipse((x - r, y - r, x + r, y + r), fill=84)
            return image.filter(ImageFilter.GaussianBlur(2))
        if kind == "streaks":  # water that ran down a wall, from its top edge
            for _ in range(15):
                x, wide, long = chance.uniform(20, w - 20), chance.uniform(3, 16), chance.uniform(0.3, 0.95) * h
                for k in range(40):
                    y = long * k / 40
                    d.rectangle((x + 2 * math.sin(k / 5) - wide / 2, y, x + 2 * math.sin(k / 5) + wide / 2, y + long / 40 + 1), fill=int(chance.uniform(0.9, 1) * 92 * (1 - k / 40)))
            top = np.minimum(1, np.arange(h) / 90)[:, None] ** 1.5 * np.minimum(1, np.minimum(np.arange(w), w - 1 - np.arange(w)) / 20)[None]
            return Image.fromarray((np.asarray(image.filter(ImageFilter.GaussianBlur(3)), float) * top).astype("uint8"))
        y, x = np.mgrid[0:h, 0:w]
        r = np.hypot((x - w / 2) / (w / 2), (y - h / 2) / (h / 2))
        if kind == "shadow":  # strong at its middle: on a floor as bright as a station's a pale one does not show
            return Image.fromarray((190 * np.clip(1 - r, 0, 1) ** 1.4).astype("uint8"))
        cloud = np.asarray(Image.effect_noise((w // 16, h // 16), 70).resize((w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(14)), float) / 128
        strength = 58 if kind == "worn" else 80
        soft = np.clip(1 - r, 0, 1) ** 1.5  # no edge to see
        return Image.fromarray(np.clip(strength * soft * np.clip(cloud, 0.2, 1.8), 0, 255).astype("uint8"))

    sheet = np.zeros((SIZE * SCALE, SIZE * SCALE, 4), "uint8")
    for name, slot in SLOTS.items():
        x0, y0, x1, y1 = (v * SCALE for v in slot)
        small = (x1 - x0, y1 - y0)
        if name in MARKS:
            alpha = np.asarray(mark(name).resize(small, Image.LANCZOS)).copy()
            alpha[[0, -1]] = 0
            alpha[:, [0, -1]] = 0
            part = np.dstack([np.full((*alpha.shape, 3), (30, 24, 18), "uint8"), alpha])
        else:
            picture = dressing_cases.evening(*small) if name in ADVERT else (stone if name in STONES else solid)(name)
            part = np.asarray(picture.resize(small, Image.LANCZOS).convert("RGBA"))
            part = part.astype(float)
            part[..., :3] += np.asarray(Image.effect_noise(small, 5), float)[..., None] - 128  # nothing in a station is one flat colour
            part = np.clip(part, 0, 255).astype("uint8")
        pad = GAP * SCALE
        sheet[y0 - pad:y1 + pad, x0 - pad:x1 + pad] = np.pad(part, ((pad, pad), (pad, pad), (0, 0)), "edge")
    return Image.fromarray(sheet)


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT
    _draw_all().save(out, quality=84, alpha_quality=90, method=6, exact=True)
    print(out, f"{out.stat().st_size / 1024:.0f} KB")
