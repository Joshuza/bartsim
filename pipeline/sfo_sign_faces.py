"""The faces of the blue signs over the roads into San Francisco Airport, all in one small picture.

    tools/lidar/.venv/bin/python pipeline/sfo_sign_faces.py [FOLDER]

Wording, arrows, tabs and proportions are read from two photos on Wikimedia Commons, dated 2006 and 2007: "SFOIntTermexterior
(4450348537).jpg" (CC BY-SA 2.0), taken from an airport ramp, and "International Terminal of San Francisco International
Airport2.jpg" (CC BY 3.0). Everything here is drawn anew; no part of a photo is used. The wording may have changed since. The
letters are Open Sans Bold (SIL Open Font License 1.1, data/fonts/OpenSans-OFL.txt), close to the photos' rounded sans serif.

Writes sfo_signs.png and sfo_signs.json: for each face its place in the picture (u0, v0, u1, v1, v up) and its size in
metres, and for each plain colour the middle of its patch, for blender/build_sfo_road_signs.py.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from open_air_textures import small_png

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "open_air" / "tex"
FONT = ROOT / "data" / "fonts" / "OpenSans-w700-100.ttf"
PX_M = 72
SIZE = (1024, 512)
GAP_PX = 8
STRIP_M = 0.4  # the pale strip along a panel's foot that carries the arrows
BIG_M, SMALL_M = 0.5, 0.32  # sizes of the two kinds of line
# Paint. The game's sun lifts a plain colour, so these are darker than they look in the photos
BLUE, WHITE, PALE, BLACK = (12, 47, 108), (205, 207, 206), (172, 174, 172), (22, 22, 24)
PEACH, LIME = (196, 146, 92), (150, 164, 48)
PLAIN = {"steel": (118, 121, 123), "concrete": (122, 120, 114), "blue": BLUE, "lamp": (150, 152, 152)}

# key: width, height, lines, arrows as (place across, degrees turned from down), pale strip or not
ARRIVING, DEPARTING = ("Arriving Flights", "Baggage Claim"), ("Departing Flights", "Ticketing/Check-in")
FACES = {
    "hourly_wide": (5.2, 1.9, ("Hourly Parking",), ((0.08, 0), (0.92, 0)), True),
    "hourly": (3.6, 1.9, ("Hourly Parking",), ((0.1, 0), (0.9, 0)), True),
    "arriving": (3.8, 1.9, ARRIVING, ((0.12, 0), (0.6, 0)), True),
    "departing": (3.8, 1.9, DEPARTING, ((0.14, 0), (0.74, 0)), True),
    "mcdonnell": (3.3, 1.9, ("McDonnell Rd",), ((0.14, 0), (0.86, 0)), True),
    "domestic_terminals": (3.4, 2.0, ("Domestic", "Terminals"), ((0.5, 0),), True),
    "hourly_mcdonnell": (4.5, 2.0, ("Hourly Parking", "McDonnell Rd"), ((0.37, 135),), True),
    "hourly_right": (3.8, 1.9, ("Hourly Parking",), ((0.93, 90),), False),
    "buses": (3.1, 1.8, ("Buses and", "Shuttles"), ((0.5, 0),), False),
}
TABS = {"tab_domestic": ("Domestic", PEACH), "tab_international": ("International", LIME)}
TAB_M = (1.9, 0.34)


def words(d: ImageDraw.ImageDraw, text: str, x: float, y: float, size_m: float, room: float, colour) -> None:
    """One line about (x, y), made smaller if it is wider than room."""
    size = size_m * PX_M
    wide = ImageFont.truetype(str(FONT), 200).getlength(text) / 200
    d.text((x, y), text, font=ImageFont.truetype(str(FONT), round(min(size, room / wide))), fill=colour, anchor="mm")


def arrow(img: Image.Image, x: float, y: float, turn: float, disc: bool) -> None:
    """An arrow pointing down, turned anticlockwise; on the pale strip it is pale in a black disc."""
    r = round(0.17 * PX_M) * 4  # drawn four times too large, then shrunk
    a = Image.new("RGBA", (2 * r, 2 * r))
    d = ImageDraw.Draw(a)
    if disc:
        d.ellipse((0, 0, 2 * r - 1, 2 * r - 1), fill=(*BLACK, 255))
    d.line((r, r * 0.35, r, r * 1.5), fill=(*WHITE, 255), width=round(r * 0.26))
    d.line((r * 0.5, r * 1.0, r, r * 1.55, r * 1.5, r * 1.0), fill=(*WHITE, 255), width=round(r * 0.26), joint="curve")
    a = a.rotate(turn).resize((r // 2, r // 2), Image.LANCZOS)
    img.paste(a, (round(x - a.width / 2), round(y - a.height / 2)), a)


def face(w_m: float, h_m: float, lines: tuple[str, ...], arrows, strip: bool) -> Image.Image:
    w, h = round(w_m * PX_M), round(h_m * PX_M)
    img = Image.new("RGB", (w, h), BLUE)
    d = ImageDraw.Draw(img)
    foot = h - round(STRIP_M * PX_M)
    if strip:
        d.rectangle((0, foot, w, h), fill=PALE)
    field = foot if strip or lines[0].startswith("Buses") else round(h * 0.55)
    right = w * 0.88 if arrows[0][1] == 90 else w  # an arrow stands beside the words
    small = len(lines) == 2 and lines[0].split()[0] in ("Arriving", "Departing", "Hourly")  # the second line is the smaller
    if len(lines) == 1:
        words(d, lines[0], right / 2, field * 0.52, BIG_M, right * 0.88, WHITE)
    else:
        words(d, lines[0], right / 2, field * (0.36 if small else 0.28), BIG_M, right * 0.88, WHITE)
        words(d, lines[1], right / 2, field * (0.74 if small else 0.72), SMALL_M if small else BIG_M, right * 0.88, WHITE)
    for f, turn in arrows:
        y = field * 0.52 if turn == 90 else (foot + h) / 2
        arrow(img, f * w, y, turn, strip)
    if arrows[0][1] == 90:  # the lit message board under the words, dark by day
        d.rectangle((w * 0.05, h * 0.58, w * 0.95, h * 0.84), fill=BLACK)
    return img


def tab(text: str, colour) -> Image.Image:
    img = Image.new("RGB", (round(TAB_M[0] * PX_M), round(TAB_M[1] * PX_M)), colour)
    words(ImageDraw.Draw(img), text, img.width / 2, img.height / 2, 0.27, img.width * 0.86, BLACK)
    return img


def main() -> None:
    sheet = Image.new("RGB", SIZE, BLUE)
    pieces = {k: (face(*v), v[:2]) for k, v in FACES.items()} | {k: (tab(*v), TAB_M) for k, v in TABS.items()}
    faces, plain, x, y, row = {}, {}, 0, 0, 0
    for key, (img, size) in pieces.items():
        if x + img.width > SIZE[0]:
            x, y, row = 0, y + row + GAP_PX, 0
        assert y + img.height <= SIZE[1], "the faces do not fit in the picture"
        sheet.paste(img, (x, y))
        faces[key] = {"uv": [x / SIZE[0], 1 - (y + img.height) / SIZE[1], (x + img.width) / SIZE[0], 1 - y / SIZE[1]], "m": list(size)}
        x, row = x + img.width + GAP_PX, max(row, img.height)
    side = 40
    for k, (key, colour) in enumerate(PLAIN.items()):
        x0, y0 = SIZE[0] - (k + 1) * side, SIZE[1] - side
        assert x <= SIZE[0] - len(PLAIN) * side or y + row <= y0, "the plain patches lie on a face"
        sheet.paste(colour, (x0, y0, x0 + side, y0 + side))
        plain[key] = [(x0 + side / 2) / SIZE[0], (side / 2) / SIZE[1]]
    small_png(sheet, OUT / "sfo_signs.png")
    (OUT / "sfo_signs.json").write_text(json.dumps({"faces": faces, "plain": plain}, indent=1) + "\n")
    print(f"wrote {len(faces)} faces to {OUT / 'sfo_signs.png'}")


if __name__ == "__main__":
    main()
