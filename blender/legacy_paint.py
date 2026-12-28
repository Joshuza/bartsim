"""The legacy cars' paint, all drawn: both flanks, the nose, the roof, the car numbers and the lamps.

The train is a clean, cared-for one, without the rust, soot and dust in the photos.
What has a sharp edge on the side (stripes, joints, number plates, mark) is modelled in legacy_livery.py; here is only the plain metal.

No photo's pixels are used. What the photos show (docs/car-coverage.md):
  commons_197009881 (the line scan) the stripes, joints and stickers; commons_28132746 the nose;
  commons_85416008 and commons_68330892 the roof: joints across the car, a riveted gutter, the big number.
Distances along the car are from the body's front end (the nose tip or the front end wall).
Where the real cars carry BART's logo, on both sides and on the nose, these carry the game's own mark.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable

import bpy
import numpy as np

import legacy_layout as L
from fotf_layout import LIV_Z, WIDTH
from fotf_paint import DIGIT_H, FLAG_WHITE, NUMBER_H, NUMBER_W, Sheet, blotches, box, flag, rgb, train_mark, wheelchair, word
from fotf_parts import ROOT, WORK, write_image

PX_PER_M = 180
# [PHOTO] commons_28132746: the side reads darker than the nose; the line scan has both as one pale, faintly warm white
ALUMINIUM, NOSE_WHITE, NUMBER_WHITE = rgb(196, 196, 194), rgb(202, 202, 199), rgb(232, 231, 226)
DIGITS = json.loads((ROOT / "sim/src/legacyDigits.js").read_text().split("export const DIGITS =", 1)[1].split(";", 1)[0])
DIGIT_GAP = 26  # as GAP in legacyDigits.js
# [PHOTO] the blue against the white or the metal beside it on Millbrae, 372, 1212 and 1223: hue 204 to 215, saturation 0.57 to 0.75.
# Paler here than there: the game's own grade deepens it again, and at the photos' saturation it came out royal blue
BLUE, JOINT = rgb(92, 138, 166), rgb(74, 75, 77)
LOGO_BLACK, LOGO_BLUE = rgb(38, 34, 44), rgb(72, 118, 158)  # [PHOTO] the same four
RIB = rgb(212, 212, 209)  # [PHOTO] the ribs catch more light than the side round them
NOSE_LAT, NOSE_UP = (-1.7, 1.7), (0.45, 3.25)  # what the nose picture covers
FRONT_PLATE = (0.75, 1.736)  # [SCAN] the blue number plate on the nose's side, behind the tip


# The picture of livery_detail, the material of all that lies on the side: the flag, the wheelchair and squares of plain colour
DETAIL_W, DETAIL_H = 512, 256
DETAIL_BOXES = {"flag": (0, 0, 256, 155), "wheelchair": (264, 0, 464, 200)}  # pixels, from the top left
FLAG_SIZE, WHEELCHAIR_SIZE = (0.24, 0.145), 0.19
SWATCH = 32
DETAIL_COLOURS = {"blue": BLUE, "rib": RIB, "groove": BLUE * 0.62, "joint": JOINT, "black": LOGO_BLACK, "mark_blue": LOGO_BLUE, "pale_blue": rgb(160, 176, 188), "metal": ALUMINIUM}


def swatch_uv(name: str) -> tuple[float, float]:
    """The middle of a plain colour in the detail picture."""
    k = list(DETAIL_COLOURS).index(name)
    return (k + 0.5) * SWATCH / DETAIL_W, 0.5 * SWATCH / DETAIL_H


def detail_picture() -> bpy.types.Image:
    img = np.ones((DETAIL_H, DETAIL_W, 3)) * RIB
    for name, width, height, layers in (("flag", *FLAG_SIZE, flag(*FLAG_SIZE)),
                                        ("wheelchair", WHEELCHAIR_SIZE, WHEELCHAIR_SIZE, [(box(-1, 1, -1, 1), BLUE), *[(m, FLAG_WHITE) for m in wheelchair(WHEELCHAIR_SIZE)]])):
        x0, y0, x1, y1 = DETAIL_BOXES[name]
        sheet = Sheet(0, width, 0, height, (x1 - x0) / width)
        for inside, colour in layers:
            sheet.fill(inside, colour)
        img[y0:y1, x0:x1] = sheet.img[:y1 - y0, :x1 - x0]
    for k, colour in enumerate(DETAIL_COLOURS.values()):
        img[-SWATCH:, k * SWATCH:(k + 1) * SWATCH] = colour
    return write_image(np.clip(img, 0, 1), WORK / "tex" / "livery_detail.png")


def flank(body_len: float, kind: str, flip: bool) -> Sheet:
    """One side's metal: satin aluminium, brushed along the car, a little darker where it folds in below."""
    rng = np.random.default_rng(1272 + flip)
    sheet = Sheet(0, body_len, *LIV_Z, PX_PER_M, flip)
    z = sheet.heights()
    sheet.img[:] = ALUMINIUM * (1 - 0.03 * np.clip((1.0 - z) / 0.5, 0, 1))[..., None]
    grain = np.random.default_rng(7).normal(0, 0.0015, (sheet.h, 1)) + rng.normal(0, 0.0025, (sheet.h, sheet.w))
    grain += 0.0025 * blotches(rng, 40, 5, sheet.w, sheet.h)
    sheet.img *= (1 + grain)[..., None]
    np.clip(sheet.img, 0, 1, out=sheet.img)
    return sheet


def livery(body_len: float, kind: str) -> bpy.types.Image:
    """Both flanks in one picture, laid out as fotf_parts.livery_uvs reads it."""
    sides = [flank(body_len, kind, flip).img for flip in (False, True)]
    return write_image(np.concatenate(sides, axis=0), WORK / "tex" / f"livery_{kind}.jpg", quality=86)


def roof(body_len: float, name: str, w: int = 384, px_per_m: int = 60) -> bpy.types.Image:
    """The roof from above, u from the car's right to its left, v along the car. Sheets 1.9 m long, their joints faint and broken."""
    h = round(body_len * px_per_m)
    rng = np.random.default_rng(1853)
    x = np.linspace(-WIDTH / 2, WIDTH / 2, w)[None, :]
    y = ((np.arange(h)[::-1] + 0.5) / px_per_m)[:, None]
    white = rgb(200, 200, 198)  # as light as the car's side
    tex = np.ones((h, w, 1)) * white * (1 + 0.012 * blotches(rng, 6, 30, w, h) + rng.normal(0, 0.004, (h, w)))[..., None]
    # [PHOTO] 68330892, 68296125: thin joints about 1.9 m apart and rows of small rivets
    pitch = 1.9
    off = np.abs((y / pitch) % 1 - 0.5) * pitch  # metres from a sheet's middle: half the pitch on a joint
    seam = np.clip(1 - (pitch / 2 - off) / 0.014, 0, 1) * 0.45
    tex += (JOINT * 1.3 - tex) * np.broadcast_to(seam, (h, w))[..., None]
    for across in np.linspace(-1.08, 1.08, 7):
        for along in np.arange(0.35, body_len, 0.475):
            row, col = int((body_len - along) * px_per_m), int((across + WIDTH / 2) / WIDTH * w)
            tex[row:row + 1, col:col + 1] *= 0.86
    # [PHOTO] 68296125: a black channel along the roof's edge, about 1 cm high from the side
    channel = np.broadcast_to((np.abs(x) > 1.278) & (np.abs(x) < 1.300), (h, w))[..., None]
    tex += (rgb(58, 59, 61) - tex) * 0.85 * channel
    return write_image(np.clip(tex, 0, 1), WORK / "tex" / f"roof_{name}.jpg", quality=84)


# Small pictures of the C car's front parts, in the nose picture where the gap in its foot is: x0, x1, z0, z1
C_PATCHES = {"beam": (-0.92, 0.92, 0.835, 0.965), "tread": (-0.92, 0.16, 0.66, 0.82), "reflector": (0.20, 0.42, 0.60, 0.82), "red": (0.46, 0.68, 0.60, 0.82)}
C_WHITE = rgb(204, 205, 204)  # [PHOTO] against the grey concrete and the overcast sky beside it, a neutral white without the A cars' warm film
BEAM_METAL, BEAM_JOINT = rgb(168, 169, 170), rgb(70, 71, 73)


def c_patches(sheet: Sheet, rng: np.random.Generator) -> None:
    def part(name: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        x0, x1, z0, z1 = C_PATCHES[name]
        rows, cols = slice(round((sheet.z1 - z1) * sheet.k), round((sheet.z1 - z0) * sheet.k)), slice(round((x0 - sheet.x0) * sheet.k), round((x1 - sheet.x0) * sheet.k))
        view = sheet.img[rows, cols]
        v, u = np.meshgrid(np.linspace(1, 0, view.shape[0]), np.linspace(0, 1, view.shape[1]), indexing="ij")
        return view, u, v
    view, u, v = part("beam")  # clean rolled aluminium
    h, w = view.shape[:2]
    view[:] = BEAM_METAL * (1 + rng.normal(0, 0.012, (h, 1)) + rng.normal(0, 0.008, (h, w)))[..., None]
    view, u, v = part("tread")  # the plates one steps on, with their joint
    h, w = view.shape[:2]
    view[:] = rgb(178, 178, 176) * (1 + rng.normal(0, 0.012, (h, w)))[..., None]
    view[np.abs(v - 0.55) < 0.02] = BEAM_JOINT
    view, u, v = part("reflector")  # a silvered bowl: bright above, darker below, the bulb in the middle
    r = np.hypot(u - 0.5, v - 0.5) * 2
    shine = 0.62 + 0.30 * (v - 0.5) + 0.10 * np.cos(9 * r)
    shine = np.where(r < 0.16, 0.92, shine) * np.clip(1.2 - 0.5 * r ** 4, 0, 1)
    view[:] = np.clip(shine, 0.10, 0.97)[..., None] * rgb(226, 229, 232)
    view, u, v = part("red")  # a ribbed lens, dark when unlit
    r = np.hypot(u - 0.5, v - 0.5) * 2
    glint = np.exp(-(((u - 0.38) / 0.10) ** 2 + ((v - 0.70) / 0.07) ** 2))
    view[:] = rgb(70, 26, 28) * (0.78 + 0.16 * np.sin(34 * r) + 0.10 * np.sin(60 * u))[..., None] + 0.30 * glint[..., None]


def c_front(px: int = 1280) -> bpy.types.Image:
    """The C car's flat front seen square on: white, the mark right of the doors [PHOTO] Exterior_of_BART_C_train."""
    rng = np.random.default_rng(315)
    sheet = Sheet(*NOSE_LAT, *NOSE_UP, px / (NOSE_LAT[1] - NOSE_LAT[0]))
    z = sheet.heights()
    sheet.img[:] = C_WHITE
    wide = 1.04  # [PHOTO] Millbrae: the mark here is a little broader for its height than the A car's
    sheet.decal(0.595, 0.595 + 0.71 * wide, 1.975, [(lambda a, b, inside=inside: inside(a / wide, b), colour) for inside, colour in train_mark(0, 0, 0.71, LOGO_BLACK, LOGO_BLUE)])
    x = np.linspace(sheet.x0, sheet.x1, sheet.w)[None, :]
    for s in (1, -1):  # the lamps' cups, dark where they are deep: toward the middle of the car and at the top
        for at, cup, ring in ((1.475, 0.140, 0.115), (1.145, 0.140, 0.122), (0.845, 0.108, 0.090)):
            dx, dz = (x - s * 1.17) * s, z - at
            r = np.hypot(dx, dz)
            deep = np.clip((cup - r) / (cup - ring + 0.012), 0, 1) * np.clip(0.26 - 0.18 * dx / cup + 0.08 * dz / cup, 0.05, 0.45)
            sheet.img += (rgb(120, 121, 123) - sheet.img) * deep[..., None]
    c_patches(sheet, rng)
    np.clip(sheet.img, 0, 1, out=sheet.img)
    return write_image(sheet.img, WORK / "tex" / "nose_front_c.jpg", quality=88)


def nose_front(px: int = 1280) -> bpy.types.Image:
    """The nose seen square on: clean white with the big mark, shaded only in the hollows round the headlights."""
    sheet = Sheet(*NOSE_LAT, *NOSE_UP, px / (NOSE_LAT[1] - NOSE_LAT[0]))
    z = sheet.heights()
    sheet.img[:] = NOSE_WHITE
    x0, x1, z0, _ = L.NOSE_LOGO
    sheet.decal(x0, x1, z0, train_mark(0, 0, x1 - x0, LOGO_BLACK, LOGO_BLUE))
    x = np.linspace(sheet.x0, sheet.x1, sheet.w)[None, :]
    hx, hz, hr = L.HEADLIGHT
    for s in (1, -1):  # the hollows round the headlights: darkest at the ring and under the upper edge, gone at the rim [PHOTO] car 1208
        r = np.hypot(x - s * hx, z - hz)
        deep = np.clip((0.165 - r) / (0.135 - hr), 0, 1) * np.clip(0.20 + 0.12 * (z - hz) / 0.13, 0.05, 0.35)
        sheet.img += (rgb(120, 121, 123) - sheet.img) * deep[..., None]
    np.clip(sheet.img, 0, 1, out=sheet.img)
    return write_image(sheet.img, WORK / "tex" / "nose_front.jpg", quality=88)


def digits(text: str, u: float, v: float, width: float, height: float) -> Callable[[np.ndarray, np.ndarray], np.ndarray]:
    """A car number in the legacy digits as a shape for Sheet.fill, as fillNumber in sim/src/legacyDigits.js draws it."""
    outlines, at = [], 0.0
    for d in text:
        for outline in DIGITS[d]:
            line = []
            for i, corner in enumerate(outline):
                p, b, q = (np.array(c[:2], float) for c in (outline[i - 1], corner, outline[(i + 1) % len(outline)]))
                back, on = np.linalg.norm(p - b), np.linalg.norm(q - b)
                t = min(corner[2] if len(corner) > 2 else 0, 0.45 * back, 0.45 * on)
                start, end = b + (p - b) / back * t, b + (q - b) / on * t
                line += [(1 - k) ** 2 * start + 2 * k * (1 - k) * b + k * k * end for k in (np.linspace(0, 1, 6) if t else (0.0,))]
            outlines.append(np.array(line) + (at, 0))
        at += max(c[0] for c in DIGITS[d][0]) + DIGIT_GAP
    scale = (width / (at - DIGIT_GAP), height / 100)

    def test(x: np.ndarray, z: np.ndarray) -> np.ndarray:
        inside = np.zeros(np.broadcast(x, z).shape, bool)
        for line in outlines:
            pts = line * scale + (u, v)
            for (x0, z0), (x1, z1) in zip(pts, np.roll(pts, -1, axis=0)):
                if z0 != z1:
                    inside ^= ((z0 > z) != (z1 > z)) & (x < x0 + (z - z0) * (x1 - x0) / (z1 - z0))
        return inside
    return test


def number_picture(text: str, letter: str, colour: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(RGB, alpha) of a car number, laid out as the current cars' (fotf_paint.number_picture), so the game can redraw it."""
    sheet = Sheet(0, NUMBER_W, 0, NUMBER_H, 400)
    sheet.img[:] = colour
    wide = 0.415 * (len(text) * 126 - 26) / 478  # a C car has three digits, as wide as the others' four
    sheet.fill(digits(text, 0.012, 0.015, wide, DIGIT_H), colour)
    if letter:
        sheet.fill(word(letter, 0.032 + wide, 0.015 + DIGIT_H * 0.42, DIGIT_H * 0.58)[0], colour)
    return sheet.img, sheet.alpha


def numbers(number: str, name: str) -> tuple[bpy.types.Image, bpy.types.Image]:
    """The flanks' picture (the Y end's number above, the X end's below) and the roof's."""
    parts = [number_picture(number, letter, NUMBER_WHITE) for letter in "YX"]
    side = write_image(np.vstack([p[0] for p in parts]), WORK / "tex" / f"car_number_{name}.png", alpha=np.vstack([p[1] for p in parts]))
    colour, alpha = number_picture(number, "", rgb(24, 22, 22))
    return side, write_image(colour, WORK / "tex" / f"roof_number_{name}.png", alpha=alpha)


def lamp_dots(kind: str, size: tuple[int, int] = (160, 80)) -> bpy.types.Image:
    """The amber lamp box's face: a grid of small lamps, all lit. On the A car a few along the foot are dead [PHOTO]
    commons_67073193, 65691481, 70455337; on the C car two dark bars cross it [PHOTO] Exterior_of_BART_C_train."""
    w, h = size
    pitch = w // 16
    x, y = np.meshgrid(np.arange(w) + 0.5, np.arange(h) + 0.5)  # row 0 is the top
    d = np.hypot(x % pitch - pitch / 2, y % pitch - pitch / 2)
    if kind == "a":
        dead = (y // pitch == h // pitch - 1) & np.isin(x // pitch, (2, 3, 7, 11))
    else:
        dead = np.minimum(np.abs(x / w - 0.34), np.abs(x / w - 0.70)) < 0.025
    light = (np.clip(1.9 - d / 3.0, 0.08, 1.0) * np.where(dead, 0.12, 1.0))[..., None]
    return write_image(np.array((1.0, 0.50, 0.12)) * light, WORK / "tex" / f"marker_lamp_{kind}.png")


def headlight(px: int = 256) -> bpy.types.Image:
    """A lit sealed beam lamp: a warm white middle, upright flutes and a few cross lines in the glass, darker and more amber
    toward a dark rim [PHOTO] car 1212 at Coliseum. The material multiplies it (legacy_parts.py EMISSION)."""
    x, y = np.meshgrid(np.linspace(-1, 1, px), np.linspace(-1, 1, px))  # row 0 is the top
    r = np.hypot(x, y)
    hot = np.exp(-((x / 0.34) ** 2 + ((y - 0.04) / 0.27) ** 2))
    flutes = 1 - 0.40 * (0.5 + 0.5 * np.cos(x * np.pi * 14)) * (1 - 0.6 * hot)
    lines = 1 - 0.14 * (np.abs((y * 3.5) % 1 - 0.5) > 0.44)
    level = (0.07 + 0.93 * hot) * flutes * lines
    amber, white = np.array([1.0, 0.72, 0.42]), np.array([1.0, 0.93, 0.78])
    warm = amber + (white - amber) * np.clip(hot * 1.3, 0, 1)[..., None]
    rim = np.clip((r - 0.90) / 0.05, 0, 1)[..., None]
    colour = level[..., None] * warm * (1 - rim) + np.array([0.035, 0.028, 0.02]) * rim
    return write_image(np.clip(colour, 0, 1) ** (1 / 2.2), WORK / "tex" / "headlight.png")


def headlight_off(px: int = 128) -> bpy.types.Image:
    """The same lamp unlit: pale frosted glass, faintly fluted, darker toward the rim [PHOTO] car 1208 in the shop."""
    x, y = np.meshgrid(np.linspace(-1, 1, px), np.linspace(-1, 1, px))  # row 0 is the top
    r = np.hypot(x, y)
    flutes = 1 - 0.09 * (0.5 + 0.5 * np.cos(x * np.pi * 14))
    lines = 1 - 0.06 * np.exp(-(((y * 1.5) % 1 - 0.5) / 0.05) ** 2)
    patch = lambda u, v, w, h: np.exp(-(((x - u) / w) ** 2 + ((y - v) / h) ** 2))  # the reflector behind the glass, in soft patches
    bowl = 0.98 + 0.12 * patch(0.2, -0.6, 0.12, 0.25) + 0.08 * patch(-0.35, -0.6, 0.1, 0.2) + 0.10 * patch(0, 0.32, 0.6, 0.12) - 0.09 * patch(0, 0, 0.5, 0.2) - 0.06 * patch(-0.05, -0.65, 0.14, 0.2)
    edge = 1 - 0.55 * np.clip((r - 0.84) / 0.16, 0, 1) ** 1.5
    lens = np.array([194, 186, 170]) * (flutes * lines * bowl * edge)[..., None]
    glass = np.where((r < 1)[..., None], lens, [186, 182, 170])  # the corner is plain: the amber box's face shares the material
    return write_image(np.clip(glass / 255, 0, 1), WORK / "tex" / "headlight_off.png")


def sign(text: str = "RICHMOND") -> bpy.types.Image:
    """The default destination in yellow-green dots, 5 by 7 to a letter, as the sign on the sill shows it [PHOTO] commons_65691481.
    The letters are the ones the platform signs use (sim/src/platformSignText.js)."""
    glyphs = dict(re.findall(r"^  (\w): '([01 ]+)',", (ROOT / "sim/src/platformSignText.js").read_text(), re.M))
    dot, rows, columns = 8, 11, round(11 * (L.SIGN_PANEL[1] - L.SIGN_PANEL[0]) / (L.SIGN_PANEL[3] - L.SIGN_PANEL[2]))
    lit = np.zeros((rows, columns))
    for i, letter in enumerate(text):
        for r, row in enumerate(glyphs[letter].split()):
            lit[2 + r, 3 + 6 * i:8 + 6 * i] = [int(c) for c in row]
    y, x = np.mgrid[0:rows * dot, 0:columns * dot] % dot + 0.5
    round_dot = np.clip(3.6 - np.hypot(x - dot / 2, y - dot / 2), 0, 1)
    light = np.kron(0.05 + 0.95 * lit, np.ones((dot, dot))) * round_dot
    return write_image(rgb(6, 9, 6) + light[..., None] * (rgb(222, 226, 74) - rgb(6, 9, 6)), WORK / "tex" / "destination_sign.png")
