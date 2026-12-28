"""The faces of the green guide signs over the freeways beside the Red Line, all in one picture;
and of the four billboards beside the line in Oakland.

    tools/lidar/.venv/bin/python pipeline/freeway_sign_faces.py

The words on each panel are OpenStreetMap's destination tags for the lanes under it ([OSM], way ids below), and its
size and layout are read from BART's Cab Cam ([CABCAM], video yYVpPqd66FA at 318.3 s), rounded to whole feet. White
legend and border on green, as California signs its guide signs (California MUTCD 2014, Part 2, Chapter 2D); place names
in capitals and lower case, the lower case 3/4 as tall (MUTCD 2009, Section 2E.14). The letters are Overpass Bold, a free
font drawn after the FHWA Highway Gothic alphabets (https://github.com/RedHatOfficial/Overpass, commit c580d28, SIL Open
Font License 1.1, data/fonts/Overpass-OFL.txt), in data/fonts/Overpass-Bold.ttf. A lane that only leaves the freeway gets a
black on yellow EXIT ONLY plaque along its panel's foot, a down arrow between the words (MUTCD 2009, Section 2E.24 and
Figure 2E-16; the two yellow plaques under the I-80 panels in the Cab Cam at 435.4 s).

Writes data/open_air/tex/freeway_signs.png and freeway_signs.json: for each panel its place in the picture (u0, v0,
u1, v1, v up, as Blender reads it) and its width and height in metres, for blender/build_freeway_signs.py.
Writes freeway_sign_geneva.png, the one panel that hangs on a footbridge (blender/build_balboa_footbridge.py).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from open_air_textures import SIGN_GREEN, small_png

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "blender"))
from billboard_art import board  # noqa: E402
FONT = ROOT / "data" / "fonts" / "Overpass-Bold.ttf"
if not FONT.exists():
    raise SystemExit(f"{FONT} is missing: fetch fonts/ttf/Overpass-Bold.ttf and OFL.txt from https://github.com/RedHatOfficial/Overpass")
_H = ImageFont.truetype(str(FONT), 1000).getbbox("H")
CAP_SHARE = (_H[3] - _H[1]) / 1000  # the capitals' height as a share of the font's size: 0.70 for Overpass Bold
TEX = ROOT / "data" / "open_air" / "tex"
PX_M = 100  # picture pixels to a metre of sign: capitals 41 px tall
SIZE = (2048, 2304)
GAP_PX = 16
CAP_M = 0.41  # [ASSUMED] 16 in capitals, the usual size on a freeway guide sign
LINE_M = 0.72  # [ASSUMED] from one line's foot to the next
SHIELD_M = 0.95  # [ASSUMED] the route shields are a little over 3 ft tall
WHITE = (255, 255, 255)
RED, BLUE = (175, 30, 45), (0, 60, 135)  # the Interstate shield's
YELLOW, BLACK = (250, 200, 20), (20, 20, 20)  # the EXIT ONLY plaque's
PLAQUE_M = 0.76  # [ASSUMED] the plaque's height

# Each panel: key, width and height in metres [CABCAM], route shield or None, lines, down arrows as fractions across.
PANELS = (
    # I-980 north at s 23982, over the five lanes of ways 28183700 and 10713932 [OSM way 28183698 destination:lanes]
    ("i980n_24", 7.32, 3.05, ("CA", "24"), ("Berkeley", "Walnut Creek"), ()),  # lanes 1 and 2
    ("i980n_mlk", 5.79, 3.05, None, ("Martin Luther King Jr Way", "51st Street"), ()),  # lane 3; a third line too small to read is left out
    ("i980n_580", 6.40, 3.05, ("I", "580"), ("San Francisco", "Hayward"), (0.28, 0.72)),  # lanes 4 and 5
    # The I-580 connector at s 24219, three lanes [OSM way 10718888 destination:lanes]; OSM's "MacArthur Freeway", I-580's
    # name, is left off, as no frame shows where on the panels it stands
    ("c580_west", 6.10, 2.44, ("I", "580"), ("WEST", "San Francisco"), (0.2, 0.8)),  # lanes 1 and 2
    ("c580_east", 6.10, 2.44, ("I", "580"), ("EAST", "Hayward"), (0.3,)),  # lane 3
    # I-80 east on the bridge over the line south of El Cerrito del Norte, s 39138: the two right lanes leave for San Pablo
    # Avenue and Macdonald Avenue [OSM way 864168130 destination:lanes]; 19 ft by 9 ft, the panels' top and foot [LIDAR]
    ("i80e_sanpablo", 5.79, 2.74, None, ("San Pablo Ave",), ()),
    ("i80e_macdonald", 5.79, 2.74, None, ("Macdonald Ave",), ()),
    # The ramp from 5th Street to I-880 beside the line at s 20400 [OSM way 25965740 destination, destination:ref]. The Cab
    # Cam at 269.75 s shows two green panels, a yellow plaque at the left one's foot; which word stands on which is ASSUMED
    ("i880s_south", 9.0, 3.05, ("I", "880"), ("SOUTH",), ()),
    ("i880s_sanjose", 9.0, 3.05, None, ("San Jose",), ()),
    # I-980 west beside the line at s 24125 and 23937, facing the traffic toward downtown [OSM ways 28183733 and 28183724
    # destination, 10718723 destination:lanes]; heights [LIDAR], the panels' widths ASSUMED
    ("i980w_18th", 7.32, 2.59, None, ("18th Street", "14th Street"), ()),
    ("i980w_27th", 7.32, 2.59, None, ("27th Street", "West Grand Ave"), ()),
    ("i980w_18th_exit", 5.0, 2.55, None, ("18th Street", "14th Street"), ()),
    # SR-24 east past MacArthur, s 25685: Broadway and Claremont Avenue half a mile on [OSM way 619027311, whose exit
    # leaves 0.72 km ahead], and beside it the exit lanes' two panels [OSM way 76790391 destination:lanes]. The Cab Cam at
    # 344.3 s shows the green one's three lines, and two teal ones; the words on those by OSM, their widths ASSUMED
    ("sr24e_claremont", 6.4, 2.55, None, ("Claremont Ave", "Broadway", "½ MILE"), ()),
    ("sr24e_mlk", 5.79, 2.59, None, ("Martin Luther", "King Jr Way"), ()),
    ("sr24e_51st", 5.49, 2.59, None, ("51st Street",), ()),
    # The ramp down to I-980 west at s 24311, two panels of two lines each (Cab Cam southbound, video 75uZBphGvhE at
    # 118.6 s, too small to read). The words are ASSUMED from the exits after it; OSM has none for this ramp
    ("i980w_oakland", 5.9, 2.55, ("I", "980"), ("Downtown", "Oakland"), ()),
    # On a post in I-280's median by Daly City, s -3506: three lines, too small to read (video 75uZBphGvhE at 327.7 s). The
    # words are ASSUMED: the next exit's [OSM way 510147900 destination, junction:ref]
    ("i280s_eastmoor", 6.4, 2.44, None, ("Eastmoor Ave", "Sullivan Ave", "EXIT 48"), ()),
    ("i980w_grand", 5.8, 2.55, None, ("27th Street", "West Grand Ave"), ()),
)
# The other side of that sign, for the traffic going our way: names on the left, miles on the right, a route shield before the
# first. The names, their places and the panel's shape are from the film (Tunnel Vision, 800 to 803 s). The shield's
# number and the miles are too small to read there: they are the exits' [OSM ways 184573316, 395804914 and 23875544, junction:ref
# 49B, 51 and 52], in quarters of a mile
DISTANCES = {"i280n_19th": (6.4, 2.44, ("CA", "1"), (("19th Avenue", "¾"), ("Geneva Avenue", "2¼"), ("San Jose Avenue", "3¼")))}
# A panel's back: dull bare aluminium with the seams of its sheets and two rails across. One drawing for every sign, laid over
# the whole back; its colours and the seams' places are ASSUMED
BACK_KEY, BACK_M, BACK_PX = "back", (7.32, 2.44), (366, 122)
ALUMINIUM, SEAM, RAIL, RAIL_SHADE = (122, 126, 127), (98, 102, 104), (142, 146, 146), (84, 88, 90)
MILES_W_M, SIDE_M = 1.1, 0.3  # [ASSUMED] room for the miles, and the margin at both sides
# The billboards (blender/build_freeway_signs.py BOARDS and WALL_BOARDS): width and height in metres, picture pixels to the
# metre, and the advert on it (blender/billboard_art.py), which carries on a campaign from the stations in the colours the
# films show. Nobody comes nearer than 20 m to them; the last two have only as many pixels as the sheet has room for
ADVERTS = {
    "advert_dark": (18.0, 4.9, 40, "orbelle"),
    "advert_blue": (18.3, 6.1, 40, "steadlane"),
    "advert_jefferson": (13.9, 3.6, 36, "jefferson"),
    "advert_west_oakland": (11.34, 3.7, 36, "west_oakland"),
}
# On the footbridge over I-280 at s -615: words, size and letters read from the 2160p cab film (Tunnel Vision) at
# 1063.5 s; 1/2 mile before exit 51 to Geneva and Ocean Avenues
GENEVA = {"w_m": 6.8, "h_m": 3.7, "route": None, "lines": ("Geneva Ave", "Ocean Ave", "½ MILE"), "arrows": (), "cap": 0.56, "step": 1.05}
EXIT_ONLY = {"i80e_sanpablo", "i80e_macdonald", "i880s_south", "i980w_18th_exit"}


def shield(d: ImageDraw.ImageDraw, kind: str, number: str, box: tuple[int, int, int, int]) -> None:
    """California's green spade or the red and blue Interstate shield, white edged, with the route's number."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0

    def at(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [(x0 + px * w, y0 + py * h) for px, py in points]

    if kind == "CA":  # the miner's spade: square shoulders, a round top and a point below
        d.polygon(at([(0.5, 0.0), (0.68, 0.06), (0.98, 0.08), (1.0, 0.5), (0.85, 0.8), (0.5, 1.0), (0.15, 0.8), (0.0, 0.5), (0.02, 0.08), (0.32, 0.06)]), fill=WHITE)
        d.polygon(at([(0.5, 0.06), (0.66, 0.12), (0.92, 0.14), (0.93, 0.5), (0.8, 0.76), (0.5, 0.93), (0.2, 0.76), (0.07, 0.5), (0.08, 0.14), (0.34, 0.12)]), fill=SIGN_GREEN)
    else:  # the Interstate shield: a red band over a blue field, the bottom drawn to a point
        d.polygon(at([(0.0, 0.0), (0.5, 0.06), (1.0, 0.0), (1.0, 0.55), (0.5, 1.0), (0.0, 0.55)]), fill=WHITE)
        d.polygon(at([(0.06, 0.09), (0.5, 0.14), (0.94, 0.09), (0.94, 0.27), (0.06, 0.27)]), fill=RED)
        d.polygon(at([(0.06, 0.3), (0.94, 0.3), (0.94, 0.53), (0.5, 0.92), (0.06, 0.53)]), fill=BLUE)
    font = ImageFont.truetype(str(FONT), int(h * (0.42 if len(number) < 3 else 0.34)))
    d.text((x0 + w / 2, y0 + h * 0.58), number, font=font, fill=WHITE, anchor="mm")


def line_of_text(text: str, cap_px: int, room_px: int) -> Image.Image:
    """One line as a mask, squeezed across if it would not fit (Highway Gothic E(M) is narrower than Overpass)."""
    font = ImageFont.truetype(str(FONT), round(cap_px / CAP_SHARE))
    left, top, right, bottom = font.getbbox(text)
    img = Image.new("L", (right - left + 4, bottom - top + 4), 0)
    ImageDraw.Draw(img).text((2 - left, 2 - top), text, font=font, fill=255)
    return img.resize((room_px, img.height), Image.LANCZOS) if img.width > room_px else img


def exit_only(d: ImageDraw.ImageDraw, w: int, h: int, edge: int) -> None:
    """The black on yellow EXIT ONLY plaque along a panel's foot, a down arrow between the words."""
    font = ImageFont.truetype(str(FONT), round(CAP_M * PX_M / CAP_SHARE))
    gap, head, pad = round(0.3 * PX_M), round(0.16 * PX_M), round(0.1 * PX_M)
    a, b = d.textlength("EXIT", font=font), d.textlength("ONLY", font=font)
    group = a + b + 2 * gap
    y1 = h - edge * 2
    y0, cy = y1 - round(PLAQUE_M * PX_M), y1 - round(PLAQUE_M * PX_M) // 2
    left = (w - group) / 2
    d.rectangle((left - 2 * pad, y0, left + group + 2 * pad, y1), fill=YELLOW)
    d.text((left, cy), "EXIT", font=font, fill=BLACK, anchor="lm")
    d.text((left + a + 2 * gap, cy), "ONLY", font=font, fill=BLACK, anchor="lm")
    x = left + a + gap
    d.rectangle((x - head * 0.4, y0 + pad, x + head * 0.4, y1 - pad - head), fill=BLACK)
    d.polygon([(x - head, y1 - pad - head), (x + head, y1 - pad - head), (x, y1 - pad)], fill=BLACK)


def panel(w_m: float, h_m: float, route: tuple[str, str] | None, lines: tuple[str, ...], arrows: tuple[float, ...],
          only: bool = False, cap: float = CAP_M, step: float = LINE_M) -> Image.Image:
    w, h = round(w_m * PX_M), round(h_m * PX_M)
    img = Image.new("RGB", (w, h), SIGN_GREEN)
    d = ImageDraw.Draw(img)
    edge = round(0.06 * PX_M)
    d.rounded_rectangle((edge, edge, w - edge, h - edge), radius=round(0.2 * PX_M), outline=WHITE, width=round(0.04 * PX_M))
    left = edge * 3
    if route:
        size = round(SHIELD_M * PX_M)
        top = (h - size) // 2 if not arrows else edge * 3
        shield(d, *route, (left, top, left + round(size * 0.95), top + size))
        left += round(size * 0.95) + edge * 2
    room = w - left - edge * 3
    block = round(((len(lines) - 1) * step + cap) * PX_M)
    foot = round(PLAQUE_M * PX_M) + edge * 2 if only else 0  # the words stand in the middle of the green above a plaque
    top = (h - foot - block) // 2 if not arrows else edge * 4
    for k, text in enumerate(lines):
        glyphs = line_of_text(text, round(cap * PX_M), room)
        img.paste(WHITE, (left + (room - glyphs.width) // 2, top + round(k * step * PX_M)), glyphs)
    for f in arrows:  # a down arrow over each lane it stands for
        x, y1 = round(f * w), h - edge * 3
        shaft, head = round(0.09 * PX_M), round(0.22 * PX_M)
        d.rectangle((x - shaft, y1 - round(0.8 * PX_M), x + shaft, y1 - head), fill=WHITE)
        d.polygon([(x - head, y1 - head), (x + head, y1 - head), (x, y1)], fill=WHITE)
    if only:
        exit_only(d, w, h, edge)
    return img


def distance_panel(w_m: float, h_m: float, route: tuple[str, str], rows: tuple[tuple[str, str], ...]) -> Image.Image:
    """Places on the left and how many miles to each on the right, with the route's shield before the first."""
    img = panel(w_m, h_m, None, (), ())
    size, side, miles_w, cap = (round(m * PX_M) for m in (SHIELD_M * 0.75, SIDE_M, MILES_W_M, CAP_M))
    top = (img.height - round(2 * LINE_M * PX_M) - cap) // 2
    for k, (name, miles) in enumerate(rows):
        y, left = top + round(k * LINE_M * PX_M), side + (round(size * 1.3) if k == 0 else 0)
        number = line_of_text(miles, cap, miles_w)
        words = line_of_text(name, cap, img.width - left - side * 2 - miles_w)
        img.paste(WHITE, (left, y), words)
        img.paste(WHITE, (img.width - side - number.width, y), number)
    shield(ImageDraw.Draw(img), *route, (side, top - (size - cap) // 2, side + round(size * 0.95), top + (size + cap) // 2))
    return img


def back() -> Image.Image:
    """The back of a panel, for all of them."""
    w, h = BACK_PX
    img = Image.new("RGB", BACK_PX, ALUMINIUM)
    d = ImageDraw.Draw(img)
    for k in range(1, 6):
        d.line((k * w / 6, 0, k * w / 6, h), fill=SEAM, width=2)
    for share in (0.22, 0.78):
        y = round(h * share)
        d.rectangle((0, y - 4, w, y + 3), fill=RAIL)
        d.rectangle((0, y + 4, w, y + 6), fill=RAIL_SHADE)
    d.rectangle((0, 0, w - 1, h - 1), outline=SEAM, width=2)
    return img


def main() -> None:
    sheet = Image.new("RGB", SIZE, SIGN_GREEN)
    places, rows = {}, []  # each row: its top, its height and how far it is filled
    drawn = [(key, w_m, h_m, panel(w_m, h_m, route, lines, arrows, key in EXIT_ONLY)) for key, w_m, h_m, route, lines, arrows in PANELS]
    drawn += [(key, w_m, h_m, board(name, round(w_m * px), round(h_m * px))) for key, (w_m, h_m, px, name) in ADVERTS.items()]
    drawn += [(key, *spec[:2], distance_panel(*spec)) for key, spec in DISTANCES.items()]
    drawn.append((BACK_KEY, *BACK_M, back()))
    for key, w_m, h_m, img in sorted(drawn, key=lambda p: -p[3].height):  # tallest first, so a row holds the rest
        row = next((r for r in rows if r[2] + img.width <= SIZE[0]), None)
        if row is None:
            row = [rows[-1][0] + rows[-1][1] + GAP_PX if rows else 0, img.height, 0]
            rows.append(row)
        y, _, x = row
        assert y + img.height <= SIZE[1], "the panels do not fit in the picture"
        sheet.paste(img, (x, y))
        places[key] = {"uv": [x / SIZE[0], 1 - (y + img.height) / SIZE[1], (x + img.width) / SIZE[0], 1 - y / SIZE[1]], "m": [w_m, h_m]}
        row[2] = x + img.width + GAP_PX
    TEX.mkdir(parents=True, exist_ok=True)
    sheet.save(TEX / "freeway_signs.png", optimize=True)  # all its colours: 256 would band the adverts' skies
    small_png(panel(**GENEVA), TEX / "freeway_sign_geneva.png")
    (TEX / "freeway_signs.json").write_text(json.dumps(places, indent=1) + "\n")
    print(f"wrote {len(places)} sign faces to {TEX / 'freeway_signs.png'}")


if __name__ == "__main__":
    main()
