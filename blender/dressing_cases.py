"""The platform notices in the framed cases: "Stay behind the yellow strip", "Let riders off first", "Hold the handrail".

Each is drawn as a finished printed notice in BART's sign style:
a black head with white bold words, the same words in Spanish and Chinese under them, a full picture, and a printed foot.
Drawn here from shapes and our own words; no BART notice, photo or logo is copied.

[BART] BART Facilities Standards, "Architecture: Wayfinding and Signage", R3.0, January 2013
       (https://www.bart.gov/sites/default/files/docs/Criteria%20-%20Architecture%20-%20Wayfinding%20and%20Signage.pdf),
       5.4 and 5.5.1: Frutiger 65 Bold on black as the standard sign, safety red Pantone 485C, safety green Pantone 3415C.
       Open Sans Bold stands in for Frutiger, as on the project's other signs.
[BART] bart.gov "Injury Prevention & Evacuations" (https://www.bart.gov/node/11494): "Please stay behind the yellow platform edge
       detection tiles"; the tiles are bright yellow at the doors. bart.gov news, 16 May 2016 (news20160510): BART's newer notices
       use more pictograms and fewer words, with Spanish and Chinese where there is text.
[YOUTUBE] OdRCbAlknHc stills (data/reference/stations/north_berkeley/youtube/frames): the red quarry tiles, the yellow strip with
       its dark door mats, the cars' white sides with a blue band, riders standing beside the doors.

  python3 blender/dressing_cases.py [OUT.png]      checks itself, and draws the three side by side to look at
"""
from __future__ import annotations

import math
import sys
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONTS = Path(__file__).resolve().parents[1] / "data" / "fonts"
LATIN = FONTS / "OpenSans[wdth,wght].ttf"  # Open Sans on every safety and warning notice; SIL OFL
HAN = FONTS / "NotoSansTC[wght].ttf"  # Noto Sans TC, for the Traditional Chinese lines as on BART's notices; SIL OFL
WEIGHT = {0: 700, 7: 400}  # the faces asked for by number: 0 bold, 7 regular
SS = 3  # drawn this many times larger, then scaled down

BLACK, WHITE, INK = (18, 18, 20), (242, 242, 238), (34, 36, 40)
RED, GREEN = (206, 38, 30), (0, 122, 76)  # [BART] Pantone 485C and 3415C, near enough on screen
YELLOW, TILE, TRACK = (240, 196, 30), (150, 70, 46), (36, 36, 38)
SKIN = ((214, 170, 140), (150, 104, 76), (232, 196, 168), (110, 74, 52))
CLOTHES = ((52, 70, 104), (120, 40, 44), (70, 96, 70), (60, 60, 66), (170, 140, 90))

NOTICES = {  # picture: (English, Spanish, Chinese)
    "strip": ("Stay behind the\nyellow strip", "Permanezca detrás de\nla franja amarilla", "請站在黃線後"),
    "doors": ("Let riders\noff first", "Deje salir primero\na los pasajeros", "先讓乘客下車"),
    "stairs": ("Hold the\nhandrail", "Sujétese del\npasamanos", "請緊握扶手"),
}


@lru_cache(maxsize=None)
def font(px: float, face: int = 0, han: bool = False) -> ImageFont.FreeTypeFont:
    letters = ImageFont.truetype(str(HAN if han else LATIN), max(6, round(px)))
    letters.set_variation_by_axes([WEIGHT[face]] if han else [WEIGHT[face], 100])  # Open Sans: weight, then width
    return letters


def evening(w: int, h: int) -> Image.Image:
    """The wide advert low in a stairwell: a train along the hills at dusk, and two lines of our own words."""
    w, h = w * SS, h * SS
    image = Image.new("RGB", (w, h), (24, 40, 74))
    d = ImageDraw.Draw(image)
    edge = round(w * 0.34)
    for y in range(h):  # the sky, from blue down to orange
        t = y / h
        d.line((0, y, edge, y), fill=(round(52 + 190 * t), round(74 + 84 * t), round(120 - 26 * t)))
    for base, high, colour in ((0.62, 0.16, (92, 74, 98)), (0.74, 0.10, (54, 48, 74))):
        ridge = [(x, h * (base - high * (0.5 + 0.5 * math.sin(x / w * 23 + base * 40)) * (0.6 + 0.4 * math.sin(x / w * 61)))) for x in range(0, edge + 1, 6)]
        d.polygon([(0, h), *ridge, (edge, h)], fill=colour)
    d.rectangle((0, h * 0.90, edge, h), fill=(34, 32, 44))
    top, foot, car = h * 0.62, h * 0.88, w * 0.105
    for k in range(3):
        x = edge - w * 0.02 - (k + 1) * car
        d.rounded_rectangle((x, top, x + car - w * 0.003, foot), h * 0.03, fill=(226, 228, 230))
        d.rectangle((x, foot - h * 0.09, x + car - w * 0.003, foot - h * 0.045), fill=(20, 92, 160))
        for j in range(5):
            left = x + car * (0.06 + 0.185 * j)
            d.rectangle((left, top + h * 0.05, left + car * 0.12, top + h * 0.13), fill=(255, 226, 150))
    d.text((edge + w * 0.03, h * 0.40), "Skip the traffic tonight", font=font(h * 0.245), fill=WHITE, anchor="lm")
    d.text((edge + w * 0.03, h * 0.74), "Trains run until about midnight", font=font(h * 0.17, 7), fill=(236, 200, 96), anchor="lm")
    assert d.textlength("Skip the traffic tonight", font=font(h * 0.245)) < w * 0.61, "the words leave the advert"
    return image.resize((w // SS, h // SS), Image.LANCZOS)


def darker(rgb: tuple, by: int) -> tuple:
    return tuple(max(0, c - by) for c in rgb)


def rider(d: ImageDraw.ImageDraw, x: float, foot: float, tall: float, k: int, facing: float = 0.0) -> None:
    """A standing rider: legs, a coat, arms, a head with hair, `tall` px high; k picks the colours, facing turns the head."""
    coat, skin, legs = CLOTHES[k % len(CLOTHES)], SKIN[k % len(SKIN)], darker(CLOTHES[(k + 2) % len(CLOTHES)], 30)
    w = tall * 0.24
    d.rounded_rectangle((x - w * 0.42, foot - tall * 0.46, x - w * 0.04, foot), w * 0.12, fill=legs)
    d.rounded_rectangle((x + w * 0.04, foot - tall * 0.46, x + w * 0.42, foot), w * 0.12, fill=legs)
    d.rounded_rectangle((x - w * 0.5, foot - tall * 0.83, x + w * 0.5, foot - tall * 0.40), w * 0.3, fill=coat)
    d.rounded_rectangle((x - w * 0.66, foot - tall * 0.80, x - w * 0.42, foot - tall * 0.47), w * 0.12, fill=darker(coat, 26))
    d.rounded_rectangle((x + w * 0.42, foot - tall * 0.80, x + w * 0.66, foot - tall * 0.47), w * 0.12, fill=darker(coat, 26))
    r, cx = tall * 0.085, x + facing * tall * 0.025
    d.ellipse((cx - r, foot - tall * 0.99, cx + r, foot - tall * 0.99 + 2 * r), fill=skin)
    d.chord((cx - r * 1.02, foot - tall * 1.0, cx + r * 1.02, foot - tall * 1.0 + 2 * r), 180, 360, fill=darker(skin, 70))


def arrow(d: ImageDraw.ImageDraw, x0: float, y: float, x1: float, size: float, colour: tuple) -> None:
    """A fat arrow along y from x0 to x1."""
    s = 1 if x1 > x0 else -1
    head = x1 - s * size * 1.1
    d.rectangle((min(x0, head), y - size * 0.32, max(x0, head), y + size * 0.32), fill=colour)
    d.polygon(((head, y - size * 0.8), (x1, y), (head, y + size * 0.8)), fill=colour)


def strip_picture(d: ImageDraw.ImageDraw, box: tuple, w: float) -> None:
    """The platform edge in perspective from behind the strip: red tiles, the yellow strip with its domes, the track, a train coming."""
    x0, y0, x1, y1 = box
    vx, vy = x0 + (x1 - x0) * 0.30, y0 + (y1 - y0) * 0.32  # where the platform runs to
    d.rectangle(box, fill=(30, 32, 36))  # the dark box over the tracks
    near_edge, near_back = x0 + (x1 - x0) * 0.12, x0 + (x1 - x0) * 0.42  # the strip's two sides at our feet
    d.polygon(((near_edge, y1), (vx, vy), (x1, vy + (y1 - vy) * 0.05), (x1, y1)), fill=TILE)  # the floor, right of the edge
    for k in range(1, 16):  # tile joints across the floor, closer together toward the far end
        t = 1 - (1 - k / 16) ** 2
        y = y1 + (vy - y1) * t
        d.line((near_edge + (vx - near_edge) * t, y, x1, y), fill=(118, 52, 34), width=max(1, round(w * 0.004 * (1 - t))))
    d.polygon(((near_edge, y1), (vx, vy), (near_back + (vx - near_back) * 1.0, vy), (near_back, y1)), fill=YELLOW)
    for row in range(12):  # the domes, in rows that close up with distance
        t = 1 - (1 - row / 12) ** 1.7
        a, b = near_edge + (vx - near_edge) * t, near_back + (vx - near_back) * t
        y, r = y1 + (vy - y1) * t - 4, w * 0.007 * (1 - t) + 0.8
        for c in range(6):
            x = a + (b - a) * (c + 0.5) / 6
            d.ellipse((x - r, y - r * 0.55, x + r, y + r * 0.55), fill=(196, 152, 18))
    d.polygon(((x0, y1), (near_edge, y1), (vx, vy), (x0, vy)), fill=TRACK)  # the trackway beyond the edge
    for k, f in enumerate((0.35, 0.75)):  # its two rails
        d.line((x0 + (near_edge - x0) * f * 0.2, y1, vx - (vx - x0) * 0.05 * (k + 1), vy + 2), fill=(150, 146, 140), width=max(2, round(w * 0.006)))
    d.rounded_rectangle((vx - w * 0.06, vy - w * 0.07, vx + w * 0.02, vy + w * 0.01), w * 0.015, fill=(228, 228, 220))  # the train, far off
    for s in (-1, 1):
        x = vx - w * 0.02 + s * w * 0.025
        d.ellipse((x - w * 0.006, vy - w * 0.012, x + w * 0.006, vy), fill=(255, 250, 200))
    for k, (x, tall) in enumerate(((0.62, 0.52), (0.86, 0.64))):  # riders well back from the strip
        rider(d, x0 + (x1 - x0) * x, y1 - (y1 - y0) * 0.03, (y1 - y0) * tall, k + 1)
    d.line((near_edge + w * 0.01, y1 - (y1 - y0) * 0.05, near_back - w * 0.02, y1 - (y1 - y0) * 0.22), fill=RED, width=round(w * 0.022))
    d.line((near_edge + w * 0.01, y1 - (y1 - y0) * 0.22, near_back - w * 0.02, y1 - (y1 - y0) * 0.05), fill=RED, width=round(w * 0.022))


def doors_picture(d: ImageDraw.ImageDraw, box: tuple, w: float) -> None:
    """A car's open doors from the platform: riders stepping off between the door's sides, riders waiting beside them."""
    x0, y0, x1, y1 = box
    h = y1 - y0
    d.rectangle((x0, y0, x1, y0 + h * 0.76), fill=(226, 228, 228))  # the car's side
    d.rectangle((x0, y0 + h * 0.18, x1, y0 + h * 0.23), fill=(38, 92, 168))  # its blue band
    mid, half = (x0 + x1) / 2, (x1 - x0) * 0.20
    d.rectangle((mid - half, y0 + h * 0.08, mid + half, y0 + h * 0.76), fill=(70, 74, 80))  # the doorway, the car's inside
    d.rectangle((mid - half - w * 0.05, y0 + h * 0.08, mid - half, y0 + h * 0.76), fill=(176, 180, 184))  # the open leaves
    d.rectangle((mid + half, y0 + h * 0.08, mid + half + w * 0.05, y0 + h * 0.76), fill=(176, 180, 184))
    d.rectangle((x0, y0 + h * 0.76, x1, y1), fill=TILE)  # the platform
    d.rectangle((x0, y0 + h * 0.76, x1, y0 + h * 0.82), fill=YELLOW)
    d.rectangle((mid - half, y0 + h * 0.76, mid + half, y0 + h * 0.82), fill=(60, 60, 64))  # the dark mat at the door
    rider(d, mid - half * 0.35, y0 + h * 0.93, h * 0.62, 0)  # two stepping off
    rider(d, mid + half * 0.40, y0 + h * 0.97, h * 0.66, 3)
    rider(d, x0 + (x1 - x0) * 0.10, y1 - h * 0.01, h * 0.70, 2, 1)  # and the waiting, off to the sides
    rider(d, x1 - (x1 - x0) * 0.10, y1 - h * 0.01, h * 0.66, 4, -1)
    ax, top = mid, y0 + h * 0.10  # the way out is through the middle, toward us: the waiting stand aside
    d.polygon(((ax - w * 0.035, top), (ax + w * 0.035, top), (ax + w * 0.035, top + h * 0.10), (ax + w * 0.075, top + h * 0.10),
               (ax, top + h * 0.20), (ax - w * 0.075, top + h * 0.10), (ax - w * 0.035, top + h * 0.10)), fill=GREEN)


def stairs_picture(d: ImageDraw.ImageDraw, box: tuple, w: float) -> None:
    """An escalator seen from the side, going up to the right, its black handrail at hip height and a rider holding it."""
    x0, y0, x1, y1 = box
    h, span = y1 - y0, x1 - x0
    step = lambda x: y1 - h * 0.06 - h * 0.86 * (x - x0) / span  # noqa: E731  (the treads' line over x)
    d.rectangle(box, fill=(204, 208, 210))
    n = 10
    for k in range(n):  # each step: a riser, a tread with its yellow nosing
        a = x0 + span * k / n
        y = step(a + span / n)
        d.rectangle((a, y, x1, step(a)), fill=(92, 94, 98) if k % 2 else (112, 114, 118))
        d.line((a, y, a + span / n, y), fill=YELLOW, width=max(2, round(w * 0.008)))
    rail = lambda x: step(x) - h * 0.24  # noqa: E731
    d.polygon(((x0, rail(x0) + h * 0.03), (x1, rail(x1) + h * 0.03), (x1, step(x1) - h * 0.02), (x0, step(x0) - h * 0.02)), fill=(160, 164, 170))
    d.line((x0, rail(x0), x1, rail(x1)), fill=(20, 20, 22), width=round(w * 0.03))
    x = x0 + span * 0.42
    foot = step(x)
    tall = h * 0.46
    rider(d, x, foot, tall, 1, 1)
    hand = (x + tall * 0.2, rail(x + tall * 0.2))
    d.line((x + tall * 0.12, foot - tall * 0.76, *hand), fill=darker(CLOTHES[1], 26), width=round(w * 0.03))
    d.ellipse((hand[0] - w * 0.02, hand[1] - w * 0.02, hand[0] + w * 0.02, hand[1] + w * 0.02), fill=SKIN[1])


PICTURES = {"strip": strip_picture, "doors": doors_picture, "stairs": stairs_picture}


def draw(picture: str, w: int, h: int) -> Image.Image:
    """The notice for `picture` at w by h px: head, translations, picture, foot."""
    W, H = w * SS, h * SS
    img = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(img)
    english, spanish, chinese = NOTICES[picture]
    title = d.multiline_textbbox((W * 0.07, H * 0.035), english, font=font(W * 0.105), spacing=W * 0.012)
    under = d.multiline_textbbox((W * 0.07, title[3] + H * 0.022), spanish, font=font(W * 0.048, 7), spacing=W * 0.006)
    head = under[3] + H * 0.022  # measured, so the Spanish never crowds the English
    d.rectangle((0, 0, W, head), fill=BLACK)
    d.multiline_text((W * 0.07, H * 0.035), english, font=font(W * 0.105), fill=WHITE, spacing=W * 0.012)
    d.multiline_text((W * 0.07, title[3] + H * 0.022), spanish, font=font(W * 0.048, 7), fill=(206, 206, 200), spacing=W * 0.006)
    han = d.textbbox((W * 0.07, head + H * 0.016), chinese, font=font(W * 0.06, han=True))
    d.text((W * 0.07, head + H * 0.016), chinese, font=font(W * 0.06, han=True), fill=INK)
    box = (W * 0.07, han[3] + H * 0.022, W * 0.93, H * 0.88)
    assert under[2] <= W * 0.93 and han[2] <= W * 0.93 and box[1] <= H * 0.46, f"{picture}: the head text does not fit"
    PICTURES[picture](d, box, W)
    d.rectangle(box, outline=INK, width=max(2, round(W * 0.006)))
    d.rectangle((0, H * 0.92, W, H), fill=BLACK)  # the printed foot
    d.text((W * 0.07, H * 0.935), "Thank you for riding safely.", font=font(W * 0.038, 7), fill=(200, 200, 196))
    return img.resize((w, h), Image.LANCZOS).filter(ImageFilter.UnsharpMask(1, 30, 2))


def self_check() -> None:
    for picture in PICTURES:
        image = draw(picture, 152, 220)
        assert image.size == (152, 220)
        head = image.crop((0, 0, 152, 50)).convert("L")
        assert sum(head.get_flattened_data()) / (152 * 50) < 90, f"{picture}: the head is black"
        assert len(set(image.crop((20, 100, 130, 180)).get_flattened_data())) > 200, f"{picture}: the picture is drawn, not flat"
    print("dressing_cases self-check passed")


if __name__ == "__main__":
    self_check()
    if len(sys.argv) > 1:
        row = Image.new("RGB", (3 * 330, 480), (60, 60, 60))
        for k, picture in enumerate(PICTURES):
            row.paste(draw(picture, 304, 440), (k * 330 + 13, 20))
        row.save(sys.argv[1])
