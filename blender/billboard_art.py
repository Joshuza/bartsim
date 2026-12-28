"""The adverts on the roadside billboards beside the line, for pipeline/freeway_sign_faces.py.

Each carries on a campaign from the stations (station_posters_drawn.py, whose pictures it uses), laid out for a board seen
from a passing train: one picture, a few large words and the brand. No real brand, logo or wording is copied. The ground
colours follow the real boards' as the films show them: a dark one, a blue one with a red foot, one dark to the left and
yellow to the right, and a blue one with a yellow band.

  board("orbelle", 720, 196)      an RGB picture of that size
  tools/lidar/.venv/bin/python blender/billboard_art.py out.png      draws all four, one under the other
"""
from __future__ import annotations

import math
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import station_poster_scenes as S  # noqa: E402
import station_posters_drawn as P  # noqa: E402

FINE = 4  # drawn this many times larger, then scaled down
WHITE = (255, 255, 255)
AD = {ad["brand"]: ad for ad in P.ADS}


def words(d: ImageDraw.ImageDraw, lines: tuple[str, ...], x: float, y: float, size: float, width: float, fill, face: str = S.AVENIR, index: int = 0) -> None:
    """Lines of one size, the largest up to size at which the longest fits in width."""
    f = S.fitted(d, max(lines, key=lambda t: d.textlength(t, font=S.font(face, index, size))), face, index, size, width)
    for k, line in enumerate(lines):
        d.text((x, y + k * f.size * 1.04), line, fill=fill, font=f)


def fade(img: Image.Image, rgb, x0: float, x1: float) -> None:
    """rgb over the picture up to x0, thinning out to nothing at x1, so words can stand on it."""
    ramp = Image.new("L", (img.width, 1))
    ramp.putdata([round(255 * min(1, max(0, (x1 - x) / (x1 - x0))) ** 1.4) for x in range(img.width)])
    img.paste(Image.new("RGB", img.size, rgb), (0, 0), ramp.resize(img.size))


def smooth(points: list[tuple[float, float]], steps: int = 14) -> list[tuple[float, float]]:
    """A closed Catmull-Rom curve through the points."""
    out, n = [], len(points)
    for i in range(n):
        p0, p1, p2, p3 = (points[(i + k) % n] for k in (-1, 0, 1, 2))
        for t in (k / steps for k in range(steps)):
            out.append(tuple(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - e) * t * t + (3 * b - a - 3 * c + e) * t ** 3) for a, b, c, e in zip(p0, p1, p2, p3)))
    return out


def hatchback(img: Image.Image, cx: float, ground: float, m: float, body, glass) -> None:
    """A small car side on, facing right, 4.1 m long at m pixels to the metre, its wheels on y = ground."""
    def at(points):
        return [(cx + x * m, ground - y * m) for x, y in points]

    under = Image.new("L", img.size, 0)
    ImageDraw.Draw(under).ellipse((cx - 2.15 * m, ground - 0.10 * m, cx + 2.15 * m, ground + 0.16 * m), fill=255)
    S.shadow(img, under, (0, 0), 0.07 * m, 0.7)
    shell = smooth([(-2.02, 0.32), (-2.05, 0.75), (-1.92, 1.08), (-1.45, 1.45), (-0.6, 1.52), (0.25, 1.46), (0.80, 1.20), (1.18, 0.98), (1.75, 0.86), (2.02, 0.66), (2.04, 0.32), (1.2, 0.24), (-1.2, 0.24)])
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).polygon(at(shell), fill=255)
    lit = S.gradient(img.width, max(2, int(1.36 * m)), S.mix(body, WHITE, 0.35), S.mix(body, (0, 0, 0), 0.38), 1.5)
    paint = Image.new("RGB", img.size, body)
    paint.paste(lit, (0, int(ground - 1.56 * m)))
    img.paste(paint, (0, 0), mask)
    d = ImageDraw.Draw(img)
    line = S.mix(body, (0, 0, 0), 0.45)
    for pane in ([(-1.62, 1.02), (-1.30, 1.36), (-0.72, 1.42), (-0.72, 0.98)], [(-0.62, 0.98), (-0.62, 1.42), (0.20, 1.37), (0.84, 1.02), (0.80, 0.96)]):
        d.polygon(at(pane), fill=glass)
    d.polygon(at([(-0.30, 0.98), (0.02, 1.38), (0.22, 1.36), (-0.06, 0.97)]), fill=S.mix(glass, WHITE, 0.28))  # the sky in the glass
    for seam in ([(-0.67, 0.96), (-0.70, 0.40)], [(0.62, 0.95), (0.50, 0.40)], [(-0.70, 0.40), (0.50, 0.40)]):
        d.line(at(seam), fill=line, width=max(1, int(0.018 * m)))
    for x in (-0.55, 0.28):
        d.line(at([(x, 0.84), (x + 0.16, 0.84)]), fill=line, width=max(1, int(0.03 * m)))
    d.polygon(at([(1.62, 0.84), (1.94, 0.70), (1.95, 0.60), (1.66, 0.68)]), fill=(250, 246, 226))
    d.polygon(at([(-2.03, 0.92), (-1.84, 0.98), (-1.84, 0.74), (-2.05, 0.74)]), fill=(196, 34, 32))
    for x in (-1.27, 1.27):
        for r, tone in ((0.37, (18, 18, 22)), (0.31, (34, 34, 38)), (0.21, (196, 200, 206)), (0.06, (70, 74, 80))):
            d.ellipse((cx + (x - r) * m, ground - (0.31 + r) * m, cx + (x + r) * m, ground - (0.31 - r) * m), fill=tone)
        for k in range(5):
            a = 2 * math.pi * k / 5
            d.line(at([(x, 0.31), (x + math.cos(a) * 0.2, 0.31 + math.sin(a) * 0.2)]), fill=(120, 124, 132), width=max(1, int(0.035 * m)))


def orbelle(img: Image.Image, w: int, h: int, rng: random.Random) -> None:
    ad, night = AD["ORBELLE"], (14, 18, 30)
    S.fog_bridge(img, (int(w * 0.42), -int(h * 0.12), w, int(h * 1.02)), ((74, 98, 146), (206, 214, 226), (255, 220, 150)), rng)
    fade(img, night, w * 0.42, w * 0.58)
    d = ImageDraw.Draw(img)
    words(d, ("THE LAST", "FERRY"), h * 0.22, h * 0.10, h * 0.33, w * 0.40, WHITE, S.FUTURA, 2)
    P.logo(d, ad, h * 0.22, h * 0.81, h * 0.11, ad["accent"], night, w * 0.2)
    words(d, ("STARTS FRIDAY",), h * 1.05, h * 0.812, h * 0.085, w * 0.2, (206, 210, 218), S.AVENIR, 2)


def steadlane(img: Image.Image, w: int, h: int, rng: random.Random) -> None:
    ad, blue, red, foot = AD["Steadlane Insurance"], (28, 84, 190), (206, 52, 44), int(h * 0.76)
    left, road = int(w * 0.48), int(h * 0.60)
    img.paste(S.gradient(w - left, road, (120, 176, 234), (232, 240, 244)), (left, 0))
    S.hills(img, (left, int(road * 0.50), w, road), ((150, 190, 226), (226, 234, 236), (84, 116, 104)), rng)
    d = ImageDraw.Draw(img)
    d.rectangle((left, road, w, foot), fill=(74, 78, 88))
    d.rectangle((left, road, w, road + h * 0.012), fill=(188, 190, 188))
    for x in range(left, w, int(h * 0.30)):
        d.rectangle((x, road + h * 0.125, x + h * 0.16, road + h * 0.14), fill=(238, 232, 210))
    fade(img, blue, w * 0.48, w * 0.60)
    hatchback(img, w * 0.745, h * 0.68, h * 0.30, (240, 242, 246), (44, 60, 82))
    d = ImageDraw.Draw(img)
    words(d, ("Drive home", "covered."), h * 0.16, h * 0.08, h * 0.30, w * 0.45, WHITE)
    d.rectangle((0, foot, w, h), fill=red)
    P.logo(d, ad, h * 0.16, foot + (h - foot) * 0.24, (h - foot) * 0.52, WHITE, red, w * 0.6)
    d.text((w - h * 0.16, (foot + h) / 2), ad["url"], fill=WHITE, font=S.font(S.AVENIR, 2, (h - foot) * 0.40), anchor="rm")


def jefferson(img: Image.Image, w: int, h: int, rng: random.Random) -> None:
    dark, yellow, purple = (22, 20, 26), (238, 194, 36), (104, 40, 150)
    split = int(w * 0.47)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, split, h), fill=dark)
    d.rectangle((split, 0, w, h), fill=yellow)
    words(d, ("Learn Spanish", "on the way", "to work."), h * 0.14, h * 0.10, h * 0.27, split - h * 0.28, WHITE)
    x, right = split + h * 0.13, w - h * 0.12
    words(d, ("Habla Hoy",), x, h * 0.04, h * 0.38, right - x, dark)
    words(d, ("First month", "free."), x, h * 0.55, h * 0.17, h * 0.95, dark, S.AVENIR, 2)
    bubble = Image.new("L", img.size, 0)
    b = ImageDraw.Draw(bubble)
    left = split + h * 1.14
    b.rounded_rectangle((left, h * 0.51, right, h * 0.84), radius=h * 0.12, fill=255)
    b.polygon([(left + h * 0.12, h * 0.82), (left + h * 0.34, h * 0.82), (left + h * 0.06, h * 0.96)], fill=255)
    S.shadow(img, bubble, (int(h * 0.01), int(h * 0.02)), h * 0.02, 0.35)
    img.paste(Image.new("RGB", img.size, purple), (0, 0), bubble)
    d.text(((left + right) / 2, h * 0.675), "¡Hola!", fill=WHITE, font=S.fitted(d, "¡Hola!", S.AVENIR, 0, h * 0.24, (right - left) * 0.8), anchor="mm")


def west_oakland(img: Image.Image, w: int, h: int, rng: random.Random) -> None:
    ad, sky, band = AD["Kalea Air"], (34, 92, 168), (244, 204, 60)
    foot = int(h * 0.78)
    S.ocean_palm(img, (int(w * 0.36), -int(h * 0.05), w, int(h * 1.02)), (sky, (250, 186, 120), (22, 72, 140)), rng)
    fade(img, sky, w * 0.53, w * 0.61)
    d = ImageDraw.Draw(img)
    words(d, ("Oakland to", "Honolulu"), h * 0.12, h * 0.07, h * 0.32, w * 0.50, WHITE)
    d.rectangle((0, foot, w * 0.40, h), fill=band)
    d.text((h * 0.12, (foot + h) / 2), "from $149", fill=ad["ink"], font=S.font(S.AVENIR, 0, h * 0.17), anchor="lm")
    d.rectangle((w * 0.40, foot, w, h), fill=(244, 244, 240))
    P.logo(d, ad, w * 0.40 + h * 0.14, foot + h * 0.045, h * 0.13, ad["ink"], (244, 244, 240), w * 0.5)


BOARDS = {"orbelle": orbelle, "steadlane": steadlane, "jefferson": jefferson, "west_oakland": west_oakland}


def board(name: str, w: int, h: int) -> Image.Image:
    img = Image.new("RGB", (w * FINE, h * FINE))
    BOARDS[name](img, *img.size, random.Random(name))
    return img.resize((w, h), Image.LANCZOS)


if __name__ == "__main__":
    drawn = [board("orbelle", 720, 196), board("steadlane", 732, 244), board("jefferson", 500, 130), board("west_oakland", 408, 133)]  # the sizes on the sheet
    sheet = Image.new("RGB", (740, sum(b.height + 8 for b in drawn)), (90, 90, 90))
    y = 0
    for b in drawn:
        sheet.paste(b, (0, y))
        y += b.height + 8
    sheet.resize((1480, sheet.height * 2)).save(sys.argv[1])
