"""The pictures on the advert posters (station_posters_drawn.py), drawn from shapes, gradients and blur, so no photo pixels ship.

Each scene draws into an RGB image inside box (x0, y0, x1, y1), with a palette of three colours and a seeded random draw.
Shading is soft on purpose: a printed poster lit from behind reads as gradients, not flat fills.
"""
from __future__ import annotations

import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

Box = tuple[int, int, int, int]
SANS = "/System/Library/Fonts/HelveticaNeue.ttc"  # faces: 0 regular, 1 bold, 7 light
AVENIR = "/System/Library/Fonts/Avenir Next.ttc"  # faces: 0 bold, 2 demi bold, 5 medium
FUTURA = "/System/Library/Fonts/Supplemental/Futura.ttc"  # faces: 0 medium, 2 bold, 4 condensed extra bold


# ---- helpers
def mix(a, b, t: float) -> tuple:
    return tuple(int(round(p + (q - p) * t)) for p, q in zip(a, b))


def font(path: str, index: int, size: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, max(6, int(size)), index=index)


def gradient(w: int, h: int, top, bottom, curve: float = 1.0) -> Image.Image:
    """A vertical blend from top to bottom; curve above 1 holds the top colour longer."""
    t = (np.linspace(0, 1, h) ** curve)[:, None, None]
    rows = np.asarray(top, float) * (1 - t) + np.asarray(bottom, float) * t
    return Image.fromarray(np.repeat(rows, w, axis=1).clip(0, 255).astype(np.uint8))


def glow(img: Image.Image, centre, radius: float, rgb, strength: float = 1.0) -> None:
    """A soft round light laid over the image: a sun, a lamp."""
    w, h = img.size
    y, x = np.mgrid[0:h, 0:w]
    d = np.hypot(x - centre[0], y - centre[1]) / max(radius, 1)
    a = (np.exp(-d * d * 2.2) * strength).clip(0, 1)[..., None]
    px = np.asarray(img, float)
    img.paste(Image.fromarray((px + (np.asarray(rgb, float) - px) * a).clip(0, 255).astype(np.uint8)))


def shadow(img: Image.Image, mask: Image.Image, offset=(0, 0), blur: float = 12, opacity: float = 0.45) -> None:
    """A soft dark shadow of mask, under whatever is drawn next."""
    soft = mask.filter(ImageFilter.GaussianBlur(max(blur, 0.5))).point(lambda v: int(v * opacity))
    img.paste(Image.new("RGB", img.size, (10, 12, 16)), offset, soft)


def shaded(img: Image.Image, mask: Image.Image, left, right, middle, x0: int, x1: int) -> None:
    """Fill mask with a cylinder's shading from x0 to x1: dark edges and a lit band left of the middle."""
    w, h = img.size
    t = ((np.arange(w) - x0) / max(x1 - x0, 1)).clip(0, 1)
    light = np.cos((t - 0.38) * math.pi).clip(0, 1) ** 2
    edge = np.where((t < 0.38)[:, None], np.asarray(left, float), np.asarray(right, float))
    row = edge + (np.asarray(middle, float) - edge) * light[:, None]
    img.paste(Image.fromarray(np.repeat(row[None], h, axis=0).clip(0, 255).astype(np.uint8)), (0, 0), mask)


def ridge(rng: random.Random, w: int, base: float, rise: float) -> list[tuple[float, float]]:
    """The top line of a range of hills, as points across the width."""
    phases = [rng.uniform(0, 6.3) for _ in range(3)]
    return [(i / 64 * w, base - rise * sum(math.sin(i / 64 * (k + 1) * 2.3 + p) / (k + 1) for k, p in enumerate(phases)) / 1.6) for i in range(65)]


def fitted(d: ImageDraw.ImageDraw, words: str, path: str, index: int, size: float, width: float) -> ImageFont.FreeTypeFont:
    """The face at size, made smaller until words fit in width."""
    f = font(path, index, size)
    while d.textlength(words, font=f) > width and f.size > 7:
        f = font(path, index, f.size * 0.92)
    return f


# ---- scenes
def hills(img: Image.Image, box: Box, pal, rng: random.Random) -> None:
    """Evening over layered East Bay hills, haze thickening toward the sky, the bay in front."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    sky_top, sky_low, land = pal
    part = gradient(w, h, sky_top, sky_low, 0.9)
    sx, sy = w * rng.uniform(0.55, 0.75), h * 0.47
    glow(part, (sx, sy), h * 0.35, (255, 236, 196), 0.85)
    d = ImageDraw.Draw(part)
    d.ellipse((sx - h * 0.05, sy - h * 0.05, sx + h * 0.05, sy + h * 0.05), fill=(255, 240, 214))
    for k in range(4):
        d.polygon([*ridge(rng, w, h * (0.52 + 0.08 * k), h * (0.10 - 0.015 * k)), (w, h), (0, h)], fill=mix(sky_low, land, 0.35 + 0.22 * k))
    top = int(h * 0.84)
    d.rectangle((0, top, w, h), fill=mix(sky_low, land, 0.55))
    for k in range(30):  # the sun's broken path on the water
        yy = top + (h - top) * rng.random()
        half = w * (0.02 + 0.08 * (yy - top) / (h - top)) * rng.uniform(0.3, 1.0)
        mid = sx + rng.uniform(-0.3, 0.3) * half
        d.line((mid - half, yy, mid + half, yy), fill=mix((255, 228, 186), mix(sky_low, land, 0.55), rng.uniform(0.2, 0.7)), width=max(1, h // 400))
    img.paste(part.filter(ImageFilter.GaussianBlur(max(1, h // 500))), (x0, y0))


def fog_bridge(img: Image.Image, box: Box, pal, rng: random.Random) -> None:
    """A suspension bridge at night, fog rolling under the deck, a lit ferry crossing below."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    night, fog, lamp = pal
    part = gradient(w, h, mix(night, (0, 0, 0), 0.55), night, 1.2)
    glow(part, (w * 0.8, h * 0.16), h * 0.12, (226, 230, 236), 0.9)
    d = ImageDraw.Draw(part)
    d.ellipse((w * 0.8 - h * 0.03, h * 0.16 - h * 0.03, w * 0.8 + h * 0.03, h * 0.16 + h * 0.03), fill=(240, 240, 236))
    dark, deck = mix(night, (0, 0, 0), 0.72), h * 0.62
    towers = (0.22, 0.72)
    for tx in towers:
        for side in (-1, 1):
            d.rectangle((w * tx + side * w * 0.02 - w * 0.008, h * 0.2, w * tx + side * w * 0.02 + w * 0.008, h * 0.92), fill=dark)
        for yy in (0.24, 0.38, 0.52):
            d.rectangle((w * tx - w * 0.03, h * yy, w * tx + w * 0.03, h * yy + h * 0.012), fill=dark)

    def cable_y(x: float) -> float:  # main span sags between the towers, side spans fall to the anchors
        a, b = towers
        if a <= x <= b:
            return h * (0.21 + 0.36 * (1 - ((2 * x - a - b) / (b - a)) ** 2))
        out = (a - x) / a if x < a else (x - b) / (1 - b)
        return h * (0.21 + 0.4 * out)
    pts = [(x * w, cable_y(x)) for x in np.linspace(0, 1, 80)]
    d.line(pts, fill=dark, width=max(2, h // 170))
    for x in np.linspace(0.02, 0.98, 44):
        d.line((x * w, cable_y(x), x * w, deck), fill=dark, width=1)
    d.rectangle((0, deck, w, deck + h * 0.022), fill=dark)
    for x in np.linspace(0.03, 0.97, 24):
        r = max(1.5, h / 300)
        d.ellipse((x * w - r, deck - r * 1.5, x * w + r, deck + r * 0.5), fill=lamp)
    part = part.filter(ImageFilter.GaussianBlur(max(1, h // 600)))
    band = Image.new("L", (w, h), 0)
    bd = ImageDraw.Draw(band)
    for _ in range(10):
        cx, cy, r = rng.uniform(0, w), deck + h * rng.uniform(0.0, 0.16), h * rng.uniform(0.08, 0.15)
        bd.ellipse((cx - r * 2.6, cy - r * 0.55, cx + r * 2.6, cy + r * 0.55), fill=int(rng.uniform(140, 220)))
    bd.rectangle((0, deck + h * 0.15, w, h), fill=190)
    part.paste(Image.new("RGB", (w, h), fog), (0, 0), band.filter(ImageFilter.GaussianBlur(h / 25)))
    fd = ImageDraw.Draw(part)
    fx, fy = w * 0.34, h * 0.87
    hull = mix(fog, (0, 0, 0), 0.62)
    fd.polygon([(fx, fy), (fx + w * 0.22, fy), (fx + w * 0.19, fy + h * 0.03), (fx + w * 0.02, fy + h * 0.03)], fill=hull)
    fd.rectangle((fx + w * 0.05, fy - h * 0.028, fx + w * 0.16, fy), fill=mix(fog, (0, 0, 0), 0.5))
    for k in range(6):
        fd.rectangle((fx + w * (0.058 + 0.016 * k), fy - h * 0.02, fx + w * (0.066 + 0.016 * k), fy - h * 0.009), fill=lamp)
    img.paste(part, (x0, y0))


def ui_card(img: Image.Image, box: Box, pal, rng: random.Random) -> None:
    """A software screen on a soft card: a header, a bar chart in the accent colour, a total and a green tick."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    accent, pale, ink = pal
    cw, ch = w * 0.86, min(h * 0.8, w * 0.7)
    cx, cy = x0 + (w - cw) / 2, y0 + (h - ch) / 2
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((cx, cy, cx + cw, cy + ch), radius=ch * 0.06, fill=255)
    shadow(img, mask, (0, int(ch * 0.04)), ch * 0.05, 0.3)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((cx, cy, cx + cw, cy + ch), radius=ch * 0.06, fill=(252, 252, 250))
    d.rounded_rectangle((cx + cw * 0.06, cy + ch * 0.08, cx + cw * 0.06 + ch * 0.1, cy + ch * 0.18), radius=ch * 0.03, fill=accent)
    d.rounded_rectangle((cx + cw * 0.06 + ch * 0.14, cy + ch * 0.095, cx + cw * 0.62, cy + ch * 0.125), radius=ch * 0.015, fill=mix(ink, (255, 255, 255), 0.3))
    d.rounded_rectangle((cx + cw * 0.06 + ch * 0.14, cy + ch * 0.145, cx + cw * 0.48, cy + ch * 0.165), radius=ch * 0.01, fill=mix(ink, (255, 255, 255), 0.72))
    total = f"${rng.randint(120, 980)},{rng.randint(100, 999)}"
    d.text((cx + cw * 0.06, cy + ch * 0.24), total, fill=ink, font=fitted(d, total, SANS, 1, ch * 0.13, cw * 0.6))
    base, left, right, bars = cy + ch * 0.88, cx + cw * 0.06, cx + cw * 0.94, 9
    bw = (right - left) / bars
    for k in range(bars):
        top = base - ch * (0.1 + 0.34 * (0.35 + 0.65 * k / bars) * rng.uniform(0.75, 1.0))
        d.rounded_rectangle((left + k * bw + bw * 0.18, top, left + (k + 1) * bw - bw * 0.18, base), radius=bw * 0.12, fill=accent if k == bars - 1 else mix(accent, pale, 0.55))
    d.line((left, base, right, base), fill=mix(ink, (255, 255, 255), 0.8), width=max(1, int(ch / 250)))
    r, bx, by = ch * 0.065, cx + cw * 0.9, cy + ch * 0.13
    d.ellipse((bx - r, by - r, bx + r, by + r), fill=(52, 160, 96))
    d.line([(bx - r * 0.45, by), (bx - r * 0.1, by + r * 0.4), (bx + r * 0.5, by - r * 0.35)], fill=(255, 255, 255), width=max(2, int(r * 0.25)), joint="curve")


def can(img: Image.Image, box: Box, pal, rng: random.Random, label: str = "") -> None:
    """A tall drinks can on a surface, lit from the left, cold beads of water on it."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    body, band, ink = pal
    ch = h * 0.84
    cw = min(w * 0.5, ch * 0.42)
    cx, top = x0 + w / 2, y0 + h * 0.06
    left, right, bottom = cx - cw / 2, cx + cw / 2, top + ch
    floor = Image.new("L", img.size, 0)
    ImageDraw.Draw(floor).ellipse((left - cw * 0.2, bottom - cw * 0.06, right + cw * 0.7, bottom + cw * 0.1), fill=255)
    shadow(img, floor, (int(cw * 0.1), 0), cw * 0.08, 0.5)
    mask = Image.new("L", img.size, 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((left, top + cw * 0.06, right, bottom), radius=cw * 0.1, fill=255)
    md.ellipse((left, top, right, top + cw * 0.14), fill=255)
    shaded(img, mask, mix(body, (0, 0, 0), 0.45), mix(body, (0, 0, 0), 0.6), mix(body, (255, 255, 255), 0.35), int(left), int(right))
    lmask = Image.new("L", img.size, 0)
    ImageDraw.Draw(lmask).rectangle((left, top + ch * 0.36, right, top + ch * 0.6), fill=255)
    lmask = Image.fromarray(np.minimum(np.asarray(lmask), np.asarray(mask)))
    shaded(img, lmask, mix(band, (0, 0, 0), 0.4), mix(band, (0, 0, 0), 0.55), mix(band, (255, 255, 255), 0.3), int(left), int(right))
    d = ImageDraw.Draw(img)
    d.ellipse((left + cw * 0.04, top, right - cw * 0.04, top + cw * 0.12), fill=(198, 202, 206), outline=(150, 154, 158), width=max(1, int(cw / 60)))
    d.ellipse((cx - cw * 0.14, top + cw * 0.03, cx + cw * 0.1, top + cw * 0.08), fill=(160, 164, 168))
    if label:
        f = fitted(d, label, FUTURA, 2, cw * 0.22, cw * 0.78)
        d.text((cx - cw * 0.04, top + ch * 0.48), label, fill=ink, font=f, anchor="mm")
    for _ in range(70):  # cold beads
        bx, by, r = rng.uniform(left + cw * 0.08, right - cw * 0.1), rng.uniform(top + cw * 0.2, bottom - cw * 0.1), cw * rng.uniform(0.006, 0.016)
        d.ellipse((bx - r, by - r, bx + r, by + r), fill=mix(body, (255, 255, 255), 0.55))


def phone(img: Image.Image, box: Box, pal, rng: random.Random) -> None:
    """A phone upright with its screen on: a coloured wallpaper, the clock and two rows of app squares."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    screen_a, screen_b, frame = pal
    ph = h * 0.86
    pw = min(w * 0.6, ph * 0.49)
    px, py = x0 + (w - pw) / 2, y0 + (h - ph) / 2
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((px, py, px + pw, py + ph), radius=pw * 0.14, fill=255)
    shadow(img, mask, (int(pw * 0.08), int(pw * 0.1)), pw * 0.08, 0.5)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((px, py, px + pw, py + ph), radius=pw * 0.14, fill=frame)
    m = pw * 0.045
    sx0, sy0, sx1, sy1 = px + m, py + m, px + pw - m, py + ph - m
    scr = gradient(int(sx1 - sx0), int(sy1 - sy0), screen_a, screen_b)
    glow(scr, (scr.width * 0.2, scr.height * 0.3), scr.height * 0.4, mix(screen_a, (255, 255, 255), 0.4), 0.6)
    smask = Image.new("L", scr.size, 0)
    ImageDraw.Draw(smask).rounded_rectangle((0, 0, scr.width - 1, scr.height - 1), radius=pw * 0.11, fill=255)
    img.paste(scr, (int(sx0), int(sy0)), smask)
    d.rounded_rectangle((px + pw * 0.36, sy0 + pw * 0.03, px + pw * 0.64, sy0 + pw * 0.1), radius=pw * 0.04, fill=frame)
    d.text((px + pw / 2, sy0 + ph * 0.2), f"{rng.randint(7, 9)}:{rng.randint(10, 59)}", fill=(255, 255, 255), font=font(SANS, 7, pw * 0.26), anchor="mm")
    a = pw * 0.15
    for row in range(2):
        for col in range(4):
            ax, ay = sx0 + (sx1 - sx0) * (0.1 + 0.215 * col), sy1 - ph * (0.2 - 0.1 * row)
            d.rounded_rectangle((ax, ay, ax + a, ay + a), radius=a * 0.25, fill=mix((255, 255, 255), screen_b, rng.uniform(0.1, 0.6)))


def ocean_palm(img: Image.Image, box: Box, pal, rng: random.Random) -> None:
    """Sunset over open sea, a palm leaning in from the edge and an airliner high up."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    top, warm, sea = pal
    part = gradient(w, h, top, warm, 1.3)
    sun = (w * 0.42, h * 0.6)
    glow(part, sun, h * 0.4, (255, 214, 150), 0.9)
    d = ImageDraw.Draw(part)
    d.ellipse((sun[0] - h * 0.08, sun[1] - h * 0.08, sun[0] + h * 0.08, sun[1] + h * 0.08), fill=(255, 226, 170))
    hz = h * 0.64
    d.rectangle((0, hz, w, h), fill=sea)
    for k in range(18):
        yy, half = hz + (h - hz) * (k + 0.5) / 18, w * (0.05 + 0.012 * k)
        d.line((sun[0] - half * rng.uniform(0.6, 1.2), yy, sun[0] + half * rng.uniform(0.6, 1.2), yy), fill=mix((255, 214, 150), sea, 0.3 + k / 30), width=max(1, h // 200))
    dark = (24, 22, 30)
    trunk = [(w * (1.02 - 0.2 * t ** 1.3), h * (1.02 - 0.76 * t)) for t in np.linspace(0, 1, 20)]
    for k in range(len(trunk) - 1):
        d.line((trunk[k], trunk[k + 1]), fill=dark, width=max(2, int(h * (0.032 - 0.018 * k / 20))))
    crown = trunk[-1]
    for k in range(9):
        a = math.radians(190 + 320 * k / 9 + rng.uniform(-10, 10))
        tip = (crown[0] + math.cos(a) * h * 0.22, crown[1] + math.sin(a) * h * 0.13 + h * 0.06)
        mid = ((crown[0] + tip[0]) / 2, (crown[1] + tip[1]) / 2 - h * 0.035)
        n = (-(tip[1] - crown[1]), tip[0] - crown[0])
        ln = math.hypot(*n) or 1
        n = (n[0] / ln * h * 0.022, n[1] / ln * h * 0.022)
        d.polygon([crown, (mid[0] + n[0], mid[1] + n[1]), tip, (mid[0] - n[0], mid[1] - n[1])], fill=dark)
    jx, jy, s = w * 0.24, h * 0.2, h * 0.026
    plane = mix(top, dark, 0.55)
    d.polygon([(jx - s * 2.2, jy), (jx + s * 2.2, jy - s * 0.3), (jx + s * 2.2, jy + s * 0.12), (jx - s * 2.2, jy + s * 0.3)], fill=plane)
    d.polygon([(jx + s * 0.2, jy), (jx - s * 0.7, jy + s * 1.3), (jx + s * 0.6, jy + s * 0.05)], fill=plane)
    img.paste(part, (x0, y0))


def painting(img: Image.Image, box: Box, pal, rng: random.Random) -> None:
    """A coastal painting cropped close: swept strokes of sky and sea, pale crests over the deep water."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    a, b, c = pal
    part = gradient(w, h, mix(c, (255, 255, 255), 0.3), a)
    d = ImageDraw.Draw(part)
    for _ in range(min(5000, int(w * h / 700) + 400)):
        y = rng.uniform(0, h)
        depth = y / h
        tone = mix(mix(c, a, depth), b, rng.uniform(0, 0.5) * (depth > 0.5))
        if rng.random() < 0.2:
            tone = mix(tone, (255, 255, 255), rng.uniform(0, 0.25))
        x, ln = rng.uniform(-w * 0.1, w), w * rng.uniform(0.04, 0.16)
        bend = h * 0.03 * math.sin(x / w * 6 + depth * 9)
        d.line([(x, y), (x + ln / 2, y + bend), (x + ln, y)], fill=tone, width=max(2, int(h * rng.uniform(0.006, 0.016))), joint="curve")
    for k in range(5):
        y = h * (0.55 + 0.08 * k)
        d.line([(xx, y + h * 0.03 * math.sin(xx / w * 9 + k)) for xx in np.linspace(0, w, 40)], fill=mix(b, (255, 255, 255), 0.75), width=max(2, h // 120))
    img.paste(part.filter(ImageFilter.GaussianBlur(max(1, h // 700))), (x0, y0))


def campus(img: Image.Image, box: Box, pal, rng: random.Random) -> None:
    """A college building in afternoon sun: a long glazed block behind round trees and a lawn."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    sky, wall, leaf = pal
    part = gradient(w, h, sky, mix(sky, (255, 255, 255), 0.6), 0.8)
    d = ImageDraw.Draw(part)
    bx0, bx1, by0, by1 = w * 0.08, w * 0.92, h * 0.52, h * 0.86  # under the headline and the line below it
    d.rectangle((bx0, by0, bx1, by1), fill=wall)
    d.rectangle((bx0, by0, bx1, by0 + h * 0.03), fill=mix(wall, (0, 0, 0), 0.25))
    for r in range(2):
        for col in range(10):
            gx, gy = bx0 + (bx1 - bx0) * (0.04 + 0.096 * col), by0 + h * (0.06 + 0.12 * r)
            d.rectangle((gx, gy, gx + (bx1 - bx0) * 0.07, gy + h * 0.09), fill=mix((60, 90, 120), sky, rng.uniform(0.1, 0.5)))
    d.rectangle((0, by1, w, h), fill=mix(leaf, (255, 255, 255), 0.15))
    for k in range(7):
        tx, r = w * (0.06 + 0.15 * k + rng.uniform(-0.03, 0.03)), h * rng.uniform(0.1, 0.15)
        d.rectangle((tx - h * 0.01, by1 - r * 0.2, tx + h * 0.01, by1 + h * 0.04), fill=(80, 60, 44))
        for _ in range(3):
            ox, oy = rng.uniform(-r * 0.4, r * 0.4), rng.uniform(-r * 0.3, r * 0.2)
            d.ellipse((tx + ox - r * 0.7, by1 - r * 1.3 + oy, tx + ox + r * 0.7, by1 - r * 0.1 + oy), fill=mix(leaf, (0, 0, 0), rng.uniform(0, 0.3)))
    img.paste(part.filter(ImageFilter.GaussianBlur(max(1, h // 600))), (x0, y0))


def apartments(img: Image.Image, box: Box, pal, rng: random.Random) -> None:
    """A new block of flats at dusk, warm windows and balconies, seen from across the street."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    sky, wall, warm = pal
    part = gradient(w, h, mix(sky, (0, 0, 0), 0.25), mix(sky, (255, 210, 170), 0.5))
    d = ImageDraw.Draw(part)
    bx0, bx1, by0 = w * 0.08, w * 0.92, h * 0.56  # low enough to leave the sky for the headline and the line below it
    d.rectangle((bx0, by0, bx1, h), fill=wall)
    d.rectangle((bx0 + (bx1 - bx0) * 0.62, by0 - h * 0.04, bx1, h), fill=mix(wall, (0, 0, 0), 0.2))
    floors = 3
    for f in range(floors):
        for col in range(6):
            gx0, gy0 = bx0 + (bx1 - bx0) * (0.05 + 0.158 * col), by0 + (h - by0) * (0.1 + 0.3 * f)
            d.rectangle((gx0, gy0, gx0 + (bx1 - bx0) * 0.11, gy0 + (h - by0) * 0.2), fill=warm if rng.random() < 0.55 else mix(sky, (0, 0, 0), 0.5))
            d.rectangle((gx0 - (bx1 - bx0) * 0.01, gy0 + (h - by0) * 0.19, gx0 + (bx1 - bx0) * 0.12, gy0 + (h - by0) * 0.22), fill=mix(wall, (0, 0, 0), 0.45))
    img.paste(part, (x0, y0))


def sunburst(img: Image.Image, box: Box, pal, rng: random.Random) -> None:
    """A festival sun: banded rays, a big low sun printed in halftone dots and a wavy horizon."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    a, b, c = pal
    part = Image.new("RGB", (w, h), a)
    d = ImageDraw.Draw(part)
    cx, cy = w / 2, h * 0.72
    for k in range(1, 24, 2):
        t0, t1 = math.pi + k * math.pi / 24, math.pi + (k + 1) * math.pi / 24
        d.polygon([(cx, cy), (cx + math.cos(t0) * h * 2, cy + math.sin(t0) * h * 2), (cx + math.cos(t1) * h * 2, cy + math.sin(t1) * h * 2)], fill=mix(a, b, 0.25))
    r = min(w, h) * 0.32
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=b)
    step = max(4, int(r / 12))
    for yy in range(int(cy - r), int(cy), step):
        for xx in range(int(cx - r), int(cx + r), step):
            if math.hypot(xx - cx, yy - cy) < r:
                dot = step * 0.45 * (1 - (yy - (cy - r)) / r)
                d.ellipse((xx - dot, yy - dot, xx + dot, yy + dot), fill=mix(b, c, 0.4))
    for k in range(3):
        base = cy + h * 0.04 * k
        d.polygon([*[(xx, base + h * 0.025 * math.sin(xx / w * 8 + k)) for xx in np.linspace(0, w, 50)], (w, h), (0, h)], fill=mix(c, a, 0.25 * k))
    img.paste(part, (x0, y0))


def care(img: Image.Image, box: Box, pal, rng: random.Random) -> None:
    """A clinic's mark large: a rounded cross in a disc, soft rings behind it."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    a, b, c = pal
    part = Image.new("RGB", (w, h), mix(a, (255, 255, 255), 0.86))
    d = ImageDraw.Draw(part)
    cx, cy, r = w * 0.55, h * 0.5, min(w, h) * 0.34
    for k in range(4, 0, -1):
        rr = r * (0.7 + 0.22 * k)
        d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=mix(a, (255, 255, 255), 0.55 + 0.1 * k))
    d.ellipse((cx - r * 0.8, cy - r * 0.8, cx + r * 0.8, cy + r * 0.8), fill=a)
    arm, thick = r * 0.5, r * 0.18
    d.rounded_rectangle((cx - thick, cy - arm, cx + thick, cy + arm), radius=thick * 0.4, fill=(255, 255, 255))
    d.rounded_rectangle((cx - arm, cy - thick, cx + arm, cy + thick), radius=thick * 0.4, fill=(255, 255, 255))
    d.ellipse((cx + r * 0.55, cy - r * 0.95, cx + r * 0.95, cy - r * 0.55), fill=b)
    d.ellipse((cx - r * 1.05, cy + r * 0.6, cx - r * 0.8, cy + r * 0.85), fill=c)
    img.paste(part, (x0, y0))


def bandage(img: Image.Image, box: Box, pal, rng: random.Random) -> None:
    """A round adhesive bandage on a pale ground, as a vaccination notice shows it."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    a, b, _ = pal
    part = Image.new("RGB", (w, h), mix(a, (255, 255, 255), 0.88))
    glow(part, (w * 0.5, h * 0.5), min(w, h) * 0.5, mix(a, (255, 255, 255), 0.6), 0.8)
    r = min(w, h) * 0.26
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).ellipse((w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r), fill=255)
    shadow(part, mask, (int(r * 0.08), int(r * 0.12)), r * 0.15, 0.3)
    d = ImageDraw.Draw(part)
    d.ellipse((w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r), fill=b)
    d.ellipse((w / 2 - r * 0.45, h / 2 - r * 0.45, w / 2 + r * 0.45, h / 2 + r * 0.45), fill=mix(b, (255, 255, 255), 0.4))
    for k in range(12):
        t = 2 * math.pi * k / 12
        px, py = w / 2 + math.cos(t) * r * 0.72, h / 2 + math.sin(t) * r * 0.72
        d.ellipse((px - r * 0.03, py - r * 0.03, px + r * 0.03, py + r * 0.03), fill=mix(b, (0, 0, 0), 0.15))
    img.paste(part, (x0, y0))


def bubbles(img: Image.Image, box: Box, pal, rng: random.Random) -> None:
    """Two speech bubbles in Spanish, one answering the other."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    a, b, c = pal
    part = Image.new("RGB", (w, h), a)
    d = ImageDraw.Draw(part)
    for bx, by, bw, bh, tone, ink, words, tail in ((0.06, 0.1, 0.66, 0.32, b, (255, 255, 255), "Hola, ¿qué tal?", 0.2), (0.3, 0.54, 0.64, 0.3, (255, 255, 255), c, "¡Muy bien!", 0.8)):
        X0, Y0, X1, Y1 = w * bx, h * by, w * (bx + bw), h * (by + bh)
        d.rounded_rectangle((X0, Y0, X1, Y1), radius=(Y1 - Y0) * 0.3, fill=tone)
        tx = X0 + (X1 - X0) * tail
        d.polygon([(tx - w * 0.04, Y1 - 2), (tx + w * 0.04, Y1 - 2), (tx + w * (0.01 if tail < 0.5 else -0.03), Y1 + h * 0.08)], fill=tone)
        d.text(((X0 + X1) / 2, (Y0 + Y1) / 2), words, fill=ink, font=fitted(d, words, AVENIR, 0, (Y1 - Y0) * 0.34, (X1 - X0) * 0.84), anchor="mm")
    img.paste(part, (x0, y0))


def car(img: Image.Image, box: Box, pal, rng: random.Random) -> None:
    """A small hatchback side on, on a clean road under a pale sky."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    sky, body, road = pal
    part = gradient(w, h, sky, mix(sky, (255, 255, 255), 0.6))
    d = ImageDraw.Draw(part)
    gy = h * 0.74
    d.rectangle((0, gy, w, h), fill=road)
    d.rectangle((0, gy + h * 0.1, w, gy + h * 0.115), fill=(236, 236, 230))
    s, cx, base = min(w * 0.8, h * 1.2) / 10, w / 2, gy - h * 0.02
    road_shadow = Image.new("L", (w, h), 0)
    ImageDraw.Draw(road_shadow).ellipse((cx - 5.4 * s, base - s * 0.2, cx + 5.4 * s, base + s * 0.9), fill=255)
    shadow(part, road_shadow, (0, 0), s * 0.3, 0.55)
    outline = [(-5, -0.9), (-5, -1.6), (-3.6, -2), (-2, -3.6), (1.6, -3.7), (3.6, -2.1), (5, -1.6), (5, -0.9)]
    d.polygon([(cx + x * s, base + y * s) for x, y in outline], fill=body)
    d.polygon([(cx + x * s, base + y * s) for x, y in ((-1.8, -2.1), (-1.5, -3.3), (1.3, -3.35), (3.0, -2.1))], fill=mix(sky, (30, 40, 50), 0.55))
    d.line([(cx + 0.4 * s, base - 3.35 * s), (cx + 0.4 * s, base - 2.1 * s)], fill=body, width=max(2, int(s * 0.25)))
    for wx in (-3.0, 3.0):
        r = s * 0.95
        d.ellipse((cx + wx * s - r, base - r * 1.1, cx + wx * s + r, base + r * 0.9), fill=(28, 28, 30))
        d.ellipse((cx + wx * s - r * 0.5, base - r * 0.6, cx + wx * s + r * 0.5, base + r * 0.4), fill=(170, 172, 176))
    img.paste(part, (x0, y0))


def code(img: Image.Image, box: Box, pal, rng: random.Random) -> None:
    """Lines of code in an editor's colours, the way engineering job adverts show them."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    a, b, c = pal
    part = Image.new("RGB", (w, h), a)
    d = ImageDraw.Draw(part)
    lh = h / 16
    tones = (b, c, mix(b, c, 0.5), (190, 196, 210))
    for k in range(14):
        x = w * 0.08 + (k % 4 in (1, 2)) * w * 0.06 + (k % 7 == 3) * w * 0.12
        for _ in range(rng.randint(1, 4)):
            ln = w * rng.uniform(0.06, 0.22)
            if x + ln > w * 0.94:
                break
            d.rounded_rectangle((x, lh * (k + 1.2), x + ln, lh * (k + 1.62)), radius=lh * 0.2, fill=tones[rng.randint(0, 3)])
            x += ln + w * 0.03
    img.paste(part, (x0, y0))


SCENES = {f.__name__: f for f in (hills, fog_bridge, ui_card, can, phone, ocean_palm, painting, campus, apartments, sunburst, care, bandage, bubbles, car, code)}
