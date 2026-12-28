"""San Bruno station stands by the site of the Tanforan detention camp, where Japanese Americans were imprisoned in 1942.
BART's memorial exhibit in the station shows this framed notice, so the model does too. It is drawn here: the words of the instructions posted with Civilian Exclusion
Order No. 5, typeset in the layout of the posted sheet. Words and layout are read from NARA 536452 (Dorothea Lange, April
1942, public domain), which is only looked at: no pixel of the photo is in the picture. The sheet is 0.373 by 0.51 m in the
hall, and each line stands where and about as large as the photo shows it.

  tools/lidar/.venv/bin/python blender/san_bruno_notice_drawn.py [OUT.jpg]
      default OUT: data/stations/san_bruno/tex_proc/notice_1942.jpg, read by build_station_san_bruno (material notice_1942)
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "data" / "stations" / "san_bruno" / "tex_proc" / "notice_1942.jpg"
SIZE = (599, 820)  # pixels, the sheet's 0.373 by 0.51 m
FINE = 4  # drawn this many times larger, then scaled down
PAPER, INK = 246, 30  # grey levels; the material tints them (tint=True)
SANS = "/System/Library/Fonts/Supplemental/Futura.ttc"  # face 0 medium, 2 bold, as station_poster_scenes uses
SERIF = "/System/Library/Fonts/Supplemental/Times New Roman.ttf"
LEAD, GAP = 1.18, 0.35  # line spacing and the extra space before a paragraph, in font sizes

# (words, font face index in Futura, middle of the line as a share of the height, width as a share of the width)
HEADING = (
    ("WESTERN DEFENSE COMMAND AND FOURTH ARMY", 2, 0.027, 0.68),
    ("WARTIME CIVIL CONTROL ADMINISTRATION", 2, 0.049, 0.65),
    ("Presidio of San Francisco, California", 0, 0.071, 0.37),
    ("April 1, 1942", 0, 0.089, 0.15),
    ("INSTRUCTIONS", 2, 0.122, 0.37),
    ("TO ALL PERSONS OF", 2, 0.153, 0.55),
    ("JAPANESE", 2, 0.207, 0.60),
    ("ANCESTRY", 2, 0.256, 0.27),
    ("Living in the Following Area:", 2, 0.287, 0.36),
)
BODY_TOP, BODY_FOOT, LEFT, RIGHT = 0.304, 0.866, 0.155, 0.845  # the small print's block, shares of the sheet
FOOT_TOP, FOOT_FOOT = 0.876, 0.915  # the bold line at the bottom
FOOT = ("Go to the Civil Control Station at 1701 Van Ness Avenue, San Francisco, California, between 8:00 a. m. and "
        "5:00 p. m., Thursday, April 2, 1942, or between 8:00 a. m. and 5:00 p. m., Friday, April 3, 1942, "
        "to receive further instructions.")
# the small print by paragraph; how: "" text, "centre" a centred line, "bold" a sans heading, "item" an upright list item
BODY = (
    ("All that portion of the City and County of San Francisco, State of California, lying generally west of the north-south "
     "line established by Junipero Serra Boulevard, Worchester Avenue, and Nineteenth Avenue, and lying generally north of the "
     "east-west line established by California Street, to the intersection of Market Street, and thence on Market Street to "
     "San Francisco Bay.", ""),
    ("All Japanese persons, both alien and non-alien, will be evacuated from the above designated area by 12:00 o'clock noon "
     "Tuesday, April 7, 1942.", ""),
    ("No Japanese person will be permitted to enter or leave the above described area after 8:00 a. m., Thursday, April 2, "
     "1942, without obtaining special permission from the Provost Marshal at the Civil Control Station located at:", ""),
    ("1701 Van Ness Avenue", "centre"),
    ("San Francisco, California", "centre"),
    ("The Civil Control Station is equipped to assist the Japanese population affected by this evacuation in the following "
     "ways:", ""),
    ("1. Give advice and instructions on the evacuation.", "item"),
    ("2. Provide services with respect to the management, leasing, sale, storage or other disposition of most kinds of "
     "property including: real estate, business and professional equipment, buildings, household goods, boats, automobiles, "
     "livestock, etc.", "item"),
    ("3. Provide temporary residence elsewhere for all Japanese in family groups.", "item"),
    ("4. Transport persons and a limited amount of clothing and equipment to their new residence, as specified below.", "item"),
    ("The Following Instructions Must Be Observed:", "bold"),
    ("1. A responsible member of each family, preferably the head of the family, or the person in whose name most of the "
     "property is held, and each individual living alone, will report to the Civil Control Station to receive further "
     "instructions. This must be done between 8:00 a. m. and 5:00 p. m., Thursday, April 2, 1942, or between 8:00 a. m. and "
     "5:00 p. m., Friday, April 3, 1942.", "item"),
    ("2. Evacuees must carry with them on departure for the Reception Center, the following property:", "item"),
    ("(a) Bedding and linens (no mattress) for each member of the family;", "item"),
    ("(b) Toilet articles for each member of the family;", "item"),
    ("(c) Extra clothing for each member of the family;", "item"),
    ("(d) Sufficient knives, forks, spoons, plates, bowls and cups for each member of the family;", "item"),
    ("(e) Essential personal effects for each member of the family.", "item"),
    ("All items carried will be securely packaged, tied and plainly marked with the name of the owner and numbered in "
     "accordance with instructions received at the Civil Control Station.", ""),
    ("The size and number of packages is limited to that which can be carried by the individual or family group.", ""),
    ("No contraband items as described in paragraph 6, Public Proclamation No. 3, Headquarters Western Defense Command and "
     "Fourth Army, dated March 24, 1942, will be carried.", ""),
    ("3. The United States Government through its agencies will provide for the storage at the sole risk of the owner of the "
     "more substantial household items, such as iceboxes, washing machines, pianos and other heavy furniture. Cooking utensils "
     "and other small items will be accepted if crated, packed and plainly marked with the name and address of the owner. Only "
     "one name and address will be used by a given family.", "item"),
    ("4. Each family, and individual living alone, will be furnished transportation to the Reception Center. Private means of "
     "transportation will not be utilized. All instructions pertaining to the movement will be obtained at the Civil Control "
     "Station.", "item"),
)


def _font(path: str, size: float, index: int = 0) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, max(1, round(size)), index=index)


def _wrap(words: str, font: ImageFont.FreeTypeFont, width: float) -> list[str]:
    lines, line = [], ""
    for word in words.split():
        if line and font.getlength(f"{line} {word}") > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return lines + [line]


def _body(size: float, width: float) -> list[tuple[str, bool, str, ImageFont.FreeTypeFont]]:
    """(line, starts a paragraph, how, font) for the small print at this font size."""
    out = []
    for words, how in BODY:
        font = _font(SANS, size * 1.05, 2) if how == "bold" else _font(SERIF, size)
        lines = [words] if how == "centre" else _wrap(words, font, width)
        out += [(line, k == 0, how, font) for k, line in enumerate(lines)]
    return out


def _tall(lines: list, size: float) -> float:
    return len(lines) * LEAD * size + sum(first for _, first, _, _ in lines) * GAP * size


def _body_size(width: float, room: float) -> float:
    """The largest small print whose lines fill the block."""
    low, high = 2.0, 80.0
    for _ in range(30):
        size = (low + high) / 2
        low, high = (size, high) if _tall(_body(size, width), size) <= room else (low, size)
    return low


def draw() -> Image.Image:
    w, h = SIZE[0] * FINE, SIZE[1] * FINE
    img = Image.new("L", (w, h), PAPER)
    d = ImageDraw.Draw(img)
    for words, index, y, share in HEADING:
        font = _font(SANS, 100 * share * w / _font(SANS, 100, index).getlength(words), index)
        d.text((w / 2, y * h), words, fill=INK, font=font, anchor="mm")
    left, width = LEFT * w, (RIGHT - LEFT) * w
    size = _body_size(width, (BODY_FOOT - BODY_TOP) * h)
    y = BODY_TOP * h
    for line, first, how, font in _body(size, width):
        y += GAP * size if first else 0.0
        if how in ("centre", "bold"):
            d.text((w / 2, y), line, fill=INK, font=font, anchor="ma")
        else:
            d.text((left, y), line, fill=INK, font=font)
        y += LEAD * size
    band = (FOOT_FOOT - FOOT_TOP) * h
    foot_size = next(s for s in range(round(band), 1, -1) if len(_wrap(FOOT, _font(SANS, s, 2), width)) * 1.2 * s <= band)
    foot = _font(SANS, foot_size, 2)
    for k, line in enumerate(_wrap(FOOT, foot, width)):
        d.text((w / 2, FOOT_TOP * h + k * 1.2 * foot_size), line, fill=INK, font=foot, anchor="ma")
    return img.resize(SIZE, Image.LANCZOS).convert("RGB")


def self_check(img: Image.Image) -> None:
    assert img.size == SIZE and abs(SIZE[0] / SIZE[1] - 0.373 / 0.51) < 0.01, "the sheet's shape"
    grey = img.convert("L")
    ink = sum(1 for p in grey.get_flattened_data() if p < 128) / (SIZE[0] * SIZE[1])
    assert 0.03 < ink < 0.4, f"ink covers {ink:.2f} of the sheet"
    assert all(grey.getpixel((x, SIZE[1] - 3)) > 200 for x in range(0, SIZE[0], 7)), "the bottom margin stays paper"
    print(f"san_bruno_notice_drawn: self-check passed, ink {ink:.2f}")


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT
    sheet = draw()
    self_check(sheet)
    sheet.save(out, quality=92)
    print("wrote", out)
