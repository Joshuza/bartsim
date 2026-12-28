"""Draw the house fronts every building beside the Red Line wears: one picture of 96 cells, each one
storey of one house-wide front, drawn from measurements. No photo pixel goes in.

  tools/lidar/.venv/bin/python pipeline/house_atlas.py

Writes data/above_ground/tex/house_atlas.jpg and house_atlas.json: which cells are which, and where the windows,
doors and garages of each lie ("parts"), so that blender/house_details.py can build them in the round where the
train passes close. The walls are drawn near white; blender/house_fronts.py gives each house its own paint as a
vertex colour, multiplied in.

A row of the picture holds four versions of one storey in one finish. The picture repeats sideways, so a long
wall far from the track is one face per storey, with the four versions side by side along it, and a house keeps
its stucco or its boards on every storey.

What the fronts copy:
  [CABCAM] BART's 2025 Cab Cam ride (yYVpPqd66FA), s -2000 to 1600: rows of two-storey houses over a
           garage in white, pale grey and pastels, each 7 to 8 m wide, many with a bay window; from
           s 26000 on, stucco and wood houses with low pitched roofs and stucco apartments.
           Offices: s -3000, pale concrete with rows of blue-green glass; s 25000, a white frame round
           sky-blue glass.
  San Francisco Planning Department, "Residential Design Guidelines" (2003): lots are 25 ft (7.6 m) wide,
           the garage door and the entrance share the ground storey, bay windows project above them.
  Garage doors 8 to 9 ft by 7 ft; house windows 3 by 5 ft with sills about 3 ft up (common US sizes).
Sizes of one front are ASSUMED round these.
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

TEX = Path(__file__).resolve().parent.parent / "data" / "above_ground" / "tex"
CELL_W_M, CELL_H_M = 7.6, 3.0
COLS, ROWS, SIZE, TALL = 4, 24, 2048, 4096
CW, CH = SIZE // COLS, TALL // ROWS  # 512 by 170 px; the last 16 rows of pixels stay wall-coloured
SUPER = 3  # drawn this much larger, then averaged

WALL, TRIM = 0.80, 1.0  # relative to the house's paint (linear light)
BLINDS = ((0.50, 0.47, 0.40), (0.60, 0.59, 0.55), (0.36, 0.33, 0.28), (0.42, 0.27, 0.20))  # cream, white, linen, a red-brown curtain
DOOR_WOOD = (0.14, 0.07, 0.035)
DOOR_GREEN, DOOR_STEEL, DOOR_OFFICE = (0.05, 0.10, 0.045), (0.068, 0.062, 0.056), (0.135, 0.125, 0.115)  # none bluer than red: sim/src/litWindows.js takes dark blue for glass
GARAGES = {"white": (0.80, 0.80, 0.77), "brown": (0.20, 0.12, 0.07), "grey": (0.42, 0.43, 0.44)}


class Cell:
    """One front: x from its left edge, z from the storey's floor, in metres."""

    def __init__(self, seed: int, finish: str) -> None:
        self.rng = np.random.default_rng(seed)
        self.w, self.h = CW * SUPER, CH * SUPER
        self.sx, self.sz = self.w / CELL_W_M, self.h / CELL_H_M
        self.parts: list[tuple] = []  # (kind, x, z, width, height) of what stands proud or sits deep
        self.img = Image.new("RGB", (self.w, self.h))
        self.img.paste(Image.fromarray(to_srgb(self.wall(finish))))
        self.d = ImageDraw.Draw(self.img)

    def wall(self, finish: str) -> np.ndarray:
        small = self.rng.normal(0, 1, (4, 8))  # broad and faint: 30 cm clouds read as camouflage
        small[:, -1] = small[:, 0]
        cloud = np.asarray(Image.fromarray(small.astype(np.float32)).resize((self.w, self.h), Image.BICUBIC))
        a = WALL * (1 + 0.012 * cloud)
        z = (self.h - np.arange(self.h)) / self.sz
        if finish == "siding":  # 6 in boards showing 5 in, a shadow under each lap, no two boards quite the same
            lap, board = (z / 0.127) % 1.0, (z / 0.127).astype(int)
            tone = 1 + 0.035 * self.rng.normal(0, 1, board.max() + 1)[board]
            a = a * (tone * (0.66 + 0.36 * np.minimum(lap / 0.22, 1.0)))[:, None]
            x = np.arange(self.w) / self.sx
            for b in range(0, board.max() + 1, 3):  # where two lengths of board meet
                a[np.ix_(board == b, np.abs(x - self.rng.uniform(0, CELL_W_M)) < 0.008)] *= 0.82
        elif finish == "ribs":  # sheet metal, a rib every 30 cm
            rib = (np.arange(self.w) / self.sx / 0.304) % 1.0
            a = a * np.where(rib < 0.12, 1.12, np.where(rib < 0.28, 0.80, 1.0))[None, :]
        else:  # stucco: a coarse grain that still shows once the picture is made small
            coarse = self.rng.normal(0, 1, (self.h // 7 + 1, self.w // 7 + 1)).astype(np.float32)
            coarse = np.asarray(Image.fromarray(coarse).resize((self.w, self.h), Image.BICUBIC))
            a = a * (1 + 0.012 * self.rng.normal(0, 1, (self.h, self.w)) + 0.02 * coarse)
        return np.repeat(np.clip(a, 0, 1)[:, :, None], 3, 2)

    def rect(self, x: float, z: float, w: float, h: float, c) -> None:
        c = (c,) * 3 if np.isscalar(c) else c
        box = (round(x * self.sx), round(self.h - (z + h) * self.sz), round((x + w) * self.sx) - 1, round(self.h - z * self.sz) - 1)
        if box[2] >= box[0] and box[3] >= box[1]:
            self.d.rectangle(box, fill=tuple(int(v) for v in to_srgb(np.array(c, float))))

    def shade(self, x: float, z: float, w: float, h: float, k: float, soft: float = 0.06) -> None:
        """Darken what is drawn there to k of its light, with edges `soft` metres wide."""
        m = 2 * soft
        x0, x1 = max(0, round((x - m) * self.sx)), min(self.w, round((x + w + m) * self.sx))
        y0, y1 = max(0, round(self.h - (z + h + m) * self.sz)), min(self.h, round(self.h - (z - m) * self.sz))
        if x1 <= x0 or y1 <= y0:
            return
        mask = Image.new("L", (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(mask).rectangle((round(x * self.sx) - x0, round(self.h - (z + h) * self.sz) - y0, round((x + w) * self.sx) - x0, round(self.h - z * self.sz) - y0), fill=255)
        mask = np.asarray(mask.filter(ImageFilter.GaussianBlur(soft * self.sx * 0.6)), np.float32) / 255
        a = np.asarray(self.img.crop((x0, y0, x1, y1)), np.float32)
        self.img.paste(Image.fromarray((a * (1 - (1 - k ** (1 / 2.2)) * mask)[:, :, None]).astype(np.uint8)), (x0, y0))

    def streaks(self, x: float, z: float, w: float, n: int, length: float = 0.8, k: float = 0.86) -> None:
        """Rain marks running down the wall from a ledge at height z."""
        for _ in range(n):
            wide, long = self.rng.uniform(0.02, 0.07), length * self.rng.uniform(0.3, 1.0)
            left = x + self.rng.uniform(0, max(w - wide, 0.01))
            for part in (1.0, 0.65, 0.35):
                self.shade(left, z - long * part, wide, long * part, k ** 0.5, 0.03)

    def glass(self, x: float, z: float, w: float, h: float, blinds: float = 0.45) -> None:
        """Panes: a dark room, the sky faint in the upper part, and often a blind or curtain. The panes stay dark blue-grey,
        for sim/src/litWindows.js finds them by that colour and adds the light in them and the sky on them."""
        n = 24
        top = self.rng.uniform(0.05, 0.10)
        for k in range(n):
            f = (k + 0.5) / n
            v = 0.026 + top * max(0.0, f - 0.3) ** 1.5
            self.rect(x, z + h * k / n, w, h / n + 0.01, (0.80 * v, 0.96 * v, 1.22 * v))
        if self.rng.random() >= blinds:
            return
        cloth = np.array(BLINDS[self.rng.choice(4, p=(0.35, 0.35, 0.2, 0.1))]) * self.rng.uniform(0.6, 0.95)
        if self.rng.random() < 0.55:  # a blind, its slats just seen
            drop = self.rng.uniform(0.25, 1.0) * h
            self.rect(x, z + h - drop, w, drop, cloth)
            for k in range(int(drop / 0.09)):
                self.rect(x, z + h - (k + 1) * 0.09, w, 0.03, 0.72 * cloth)
        else:  # curtains drawn to the sides, in folds
            each = w * self.rng.uniform(0.18, 0.5)
            for left in (x, x + w - each):
                folds = max(2, round(each / 0.09))
                for k in range(folds):
                    self.rect(left + k * each / folds, z, each / folds + 0.005, h, cloth * (1.0 if k % 2 else 0.68))
        self.shade(x, z + h * 0.72, w, h * 0.28, 0.6, 0.1)

    def window(self, x: float, z: float, w: float, h: float, panes: int = 1, sash: bool = True, trim: float = 0.1) -> None:
        self.parts.append(("window", x, z, w, h))
        self.streaks(x - trim, z - trim - 0.05, w + 2 * trim, 2 + int(2 * w))
        self.shade(x - trim, z - trim - 0.14, w + 2 * trim + 0.05, h + 2 * trim + 0.12, 0.62, 0.05)  # the casing's own shadow
        self.rect(x - trim, z - trim, w + 2 * trim, h + 2 * trim, 0.88 * TRIM)
        self.rect(x - trim, z + h + trim - 0.025, w + 2 * trim, 0.025, TRIM)
        self.rect(x + w + trim - 0.02, z - trim, 0.02, h + 2 * trim, 0.6)
        self.rect(x - trim - 0.04, z - trim, w + 2 * trim + 0.08, 0.06, TRIM)  # the sill catches the light
        self.rect(x - trim - 0.04, z - trim - 0.05, w + 2 * trim + 0.08, 0.05, 0.36)  # and shades the wall under it
        self.rect(x - 0.02, z - 0.02, w + 0.04, h + 0.04, 0.30)  # the frame sits back in the wall
        each = w / panes
        for k in range(panes):
            self.glass(x + k * each + 0.03, z + 0.03, each - 0.06, h - 0.06)
            if k:
                self.rect(x + k * each - 0.03, z, 0.06, h, 0.72)
            if sash:
                self.rect(x + k * each + 0.02, z + h * 0.52, each - 0.04, 0.045, 0.74)
                self.rect(x + k * each + 0.03, z + h * 0.52 - 0.03, each - 0.06, 0.03, 0.02)
        self.shade(x, z + h - 0.12, w, 0.14, 0.3, 0.03)  # the head throws a shadow on the glass
        self.shade(x, z, 0.05, h, 0.5, 0.02)

    def door(self, x: float, w: float = 0.95, h: float = 2.1, recess: float = 0.0, colour=DOOR_WOOD) -> None:
        self.parts.append(("door", x, 0.0, w, h))
        if recess:
            self.rect(x - recess, 0, w + 2 * recess, h + 0.35, 0.10)
            self.shade(x - recess + 0.1, h - 0.3, w + 2 * recess - 0.2, 0.55, 0.45, 0.08)
            self.rect(x - recess - 0.05, 0, 0.05, h + 0.4, 0.85); self.rect(x + w + recess, 0, 0.05, h + 0.4, 0.6)
            self.rect(x - recess - 0.05, h + 0.35, w + 2 * recess + 0.1, 0.05, 0.9)
        else:
            self.shade(x - 0.1, 0, w + 0.26, h + 0.1, 0.6, 0.05)
            self.rect(x - 0.1, 0, w + 0.2, h + 0.1, 0.86)
        wood = np.array(colour)
        self.rect(x, 0.0, w, h, wood)
        for left in (0.13, w / 2 + 0.04):  # two sunk panels below, a pane above
            self.rect(x + left, 0.2, w / 2 - 0.17, 0.75, 0.5 * wood); self.rect(x + left + 0.03, 0.2, w / 2 - 0.2, 0.72, 1.15 * wood)
        self.rect(x + 0.2, 1.2, w - 0.4, 0.65, 0.4 * wood); self.rect(x + 0.24, 1.24, w - 0.48, 0.57, (0.03, 0.036, 0.045))
        self.rect(x + w - 0.12, 0.98, 0.05, 0.08, 0.45)
        self.shade(x, h - 0.2, w, 0.25, 0.4, 0.06)
        self.rect(x - 0.05, 0.0, w + 0.1, 0.06, 0.35)

    def garage(self, x: float, w: float, kind: str, h: float = 2.15) -> None:
        self.parts.append(("garage", x, 0.0, w, h))
        self.shade(x - 0.12, 0, w + 0.3, h + 0.1, 0.6, 0.06)
        self.rect(x - 0.12, 0, w + 0.24, h + 0.12, 0.86)
        paint = np.array(GARAGES[kind]) * self.rng.uniform(0.82, 1.0)
        self.rect(x, 0, w, h, paint)
        across = max(3, round(w / 0.62))
        for i in range(4):  # four sections, each of sunk panels
            self.rect(x, i * h / 4, w, 0.025, 0.4 * paint)
            for k in range(across):
                px, pw = x + (k + 0.12) * w / across, 0.76 * w / across
                self.rect(px, (i + 0.2) * h / 4, pw, 0.62 * h / 4, 0.66 * paint)
                self.rect(px + 0.025, (i + 0.2) * h / 4, pw - 0.025, 0.62 * h / 4 - 0.03, 1.0 * paint * 0.94)
        self.shade(x, h - 0.2, w, 0.25, 0.22, 0.08)
        self.shade(x, 0, w, 0.18, 0.7, 0.1)  # splashed from the drive
        self.shade(x, 0, 0.05, h, 0.5, 0.03)
        self.rect(x, 0, w, 0.03, 0.05)

    def pipe(self, x: float, z: float = 0.0, h: float = CELL_H_M, w: float = 0.07, tone: float = 0.82) -> None:
        """A downpipe or conduit and its shadow."""
        self.shade(x + 0.02, z, w + 0.05, h, 0.62, 0.03)
        self.rect(x, z, w, h, tone)
        self.rect(x + 0.65 * w, z, 0.35 * w, h, 0.6 * tone)
        for k in (0.12, 0.62):
            self.rect(x - 0.02, z + k * h, w + 0.04, 0.04, 0.55 * tone)

    def meter(self, x: float) -> None:
        """An electricity meter in its box, its conduit up the wall, the gas meter beside it."""
        self.pipe(x + 0.13, 1.6, 1.4, 0.05, 0.5)
        self.shade(x, 1.0, 0.36, 0.62, 0.55, 0.04)
        self.rect(x, 1.02, 0.32, 0.6, 0.36); self.rect(x + 0.07, 1.33, 0.18, 0.18, 0.12)
        self.rect(x + 0.42, 0.25, 0.26, 0.34, 0.30); self.rect(x + 0.5, 0.0, 0.04, 0.8, 0.2)

    def vent(self, x: float, z: float, w: float = 0.32, h: float = 0.2) -> None:
        if any(x < p[1] + p[3] + 0.15 and x + w > p[1] - 0.15 and z < p[2] + p[4] and z + h > p[2] for p in self.parts):
            return  # a door, a window or a porch is there
        self.shade(x, z - 0.05, w + 0.03, h + 0.03, 0.6, 0.03)
        self.rect(x, z, w, h, 0.6)
        for k in range(int(h / 0.05)):
            self.rect(x + 0.02, z + 0.01 + k * 0.05, w - 0.04, 0.02, 0.16)

    def lamp(self, x: float, z: float = 1.85) -> None:
        self.shade(x, z - 0.25, 0.14, 0.3, 0.7, 0.05)
        self.rect(x, z, 0.12, 0.22, 0.07); self.rect(x + 0.025, z + 0.04, 0.07, 0.12, (0.5, 0.45, 0.33))

    def band(self, z: float, h: float = 0.16) -> None:
        self.shade(0, z - 0.16, CELL_W_M, 0.18, 0.45, 0.06)
        self.rect(0, z, CELL_W_M, h, 0.88)
        self.rect(0, z + h - 0.03, CELL_W_M, 0.03, TRIM)
        self.rect(0, z + h * 0.35, CELL_W_M, 0.02, 0.62)

    def foot(self, uneven: float = 0.14) -> None:
        """Dirt and shade where the wall meets the ground: splashed to an uneven height, darkest at the bottom."""
        a = np.asarray(self.img, np.float32).copy()
        edge = np.interp(np.arange(self.w), np.linspace(0, self.w, 40), 0.42 + uneven * self.rng.normal(0, 1, 40).clip(-2, 2))
        z = (self.h - np.arange(self.h))[:, None] / self.sz
        a *= (1 - 0.30 * np.clip(1 - z / np.maximum(edge, 0.08), 0, 1) ** 1.3)[:, :, None] * np.array((1.0, 0.985, 0.955))[None, None] ** np.clip(1 - z, 0, 1)[:, :, None]
        self.img = Image.fromarray(a.clip(0, 255).astype(np.uint8))
        self.d = ImageDraw.Draw(self.img)


def to_srgb(lin: np.ndarray) -> np.ndarray:
    v = np.clip(lin, 0, 1)
    return np.round(255 * np.where(v <= 0.0031308, 12.92 * v, 1.055 * v ** (1 / 2.4) - 0.055)).astype(np.uint8)


# ------------------------------------------------------------------ the fronts, four of each

def row_ground(c: Cell, k: int) -> None:
    """A row house's ground storey: garage and entrance."""
    kind = ("white", "brown", "white", "grey", "white", "brown", "grey", "white")[k]
    if k in (0, 3):
        c.garage(0.7, 2.6, kind); c.door(5.2, recess=0.35)
    elif k in (1, 4):
        c.garage(4.2, 2.6, kind); c.door(1.2, recess=0.3); c.window(2.75, 1.2, 0.6, 0.9, sash=False)
    elif k == 2:  # the arched tunnel entrance of the Marina and Sunset rows
        c.garage(3.9, 2.8, kind); c.rect(0.7, 0, 1.7, 2.45, 0.05); c.rect(1.1, 0, 0.9, 2.05, (0.10, 0.06, 0.04))
    elif k == 5:
        c.garage(0.5, 2.4, kind); c.garage(3.2, 2.4, kind); c.door(6.2, w=0.85)
    elif k == 6:  # a double door beside a narrow entrance
        c.garage(0.6, 4.6, kind); c.door(6.0, w=0.9, recess=0.2)
    else:
        c.door(0.9, recess=0.3); c.garage(2.6, 2.6, kind); c.window(5.9, 1.1, 0.9, 1.0)
    c.band(2.62)
    x = {0: 3.75, 1: 0.2, 2: 2.9, 3: 3.75, 4: 0.2, 5: 5.68, 6: 5.42, 7: 0.1}[k]
    c.meter(x) if k in (0, 3) else c.lamp(x + 0.1)
    c.pipe(7.42, 0, 2.62)
    c.foot()


def row_upper(c: Cell, k: int) -> None:
    """A row house's upper storey. The middle is where a bay window goes, if it has one."""
    if k == 0:
        c.window(2.3, 0.75, 3.0, 1.65, panes=3)
    elif k == 1:
        c.window(0.9, 0.8, 1.9, 1.55, panes=2); c.window(4.8, 0.8, 1.9, 1.55, panes=2)
    elif k == 2:
        c.window(1.1, 0.7, 0.95, 1.7); c.window(3.3, 0.7, 0.95, 1.7); c.window(5.5, 0.7, 0.95, 1.7)
    elif k == 3:  # the wide picture window of the 1940s and 50s rows
        c.window(1.4, 0.75, 3.6, 1.5, panes=1, sash=False); c.window(5.9, 1.0, 0.7, 1.1)
    elif k == 4:
        c.window(0.7, 0.7, 0.8, 1.7); c.window(2.5, 0.65, 2.6, 1.75, panes=3); c.window(6.1, 0.7, 0.8, 1.7)
    elif k == 5:
        c.window(1.0, 0.75, 2.5, 1.6, panes=3); c.window(5.0, 1.0, 1.2, 1.2, panes=2)
    elif k == 6:
        railing(c, 0.7, 2.2, 0.35); c.window(0.9, 0.15, 1.8, 2.15, panes=2, sash=False); railing(c, 0.7, 2.2, None)
        c.window(4.3, 0.75, 2.3, 1.55, panes=2)
    else:
        c.window(2.6, 0.75, 2.4, 1.6, panes=2); c.band(2.5, 0.1)
    c.pipe(7.42)


def railing(c: Cell, x: float, w: float, back: float | None, h: float = 1.0) -> None:
    """A balcony: its dark back first, then, with back None, the bars in front of what stands on it."""
    if back is not None:
        c.parts.append(("balcony", x, 0.0, w, h))
        c.rect(x, 0.0, w, 2.45, back)
        return
    for i in range(int(w / 0.14)):
        c.rect(x + i * 0.14, 0.08, 0.045, h - 0.1, 0.22)
    c.rect(x, h - 0.06, w, 0.06, 0.25)
    c.rect(x, 0.0, w, 0.1, 0.6)


def side(c: Cell, k: int) -> None:
    """The long side of a house: few windows, small ones."""
    for x, z, w, h in (((3.2, 1.0, 0.9, 1.2),), ((1.3, 0.9, 0.9, 1.3), (5.2, 1.3, 0.6, 0.7)), ((2.0, 0.9, 1.5, 1.2),), ((0.9, 1.3, 0.6, 0.7), (4.6, 0.9, 1.0, 1.3)))[k]:
        c.window(x, z, w, h, panes=2 if w > 1.3 else 1)
    if k in (0, 2):
        c.vent((6.1, 0, 5.6)[k], 2.45)
    c.pipe(7.42) if k % 2 else c.pipe(0.12, w=0.05, tone=0.7)


def house_ground(c: Cell, k: int) -> None:
    """A detached house's ground storey."""
    if k == 0:
        c.door(1.2, recess=0.5); c.window(3.6, 0.75, 2.8, 1.45, panes=3)
    elif k == 1:
        c.window(0.8, 0.8, 2.2, 1.4, panes=2); c.door(3.6); c.window(5.4, 0.9, 1.3, 1.3)
    elif k == 2:
        c.garage(0.6, 2.7, "white"); c.window(4.3, 0.8, 2.4, 1.4, panes=2)
    else:  # a porch: the wall behind lies in shade
        c.rect(0.4, 0, 4.3, 2.5, 0.42); c.door(1.0); c.window(2.5, 0.85, 1.7, 1.35, panes=2); c.window(5.5, 0.85, 1.2, 1.35)
        c.parts.append(("porch", 0.4, 0.0, 4.3, 2.45))
    c.meter(6.75) if k == 0 else c.lamp({1: 3.25, 2: 3.7, 3: 2.12}[k])
    c.vent(0.2 if k == 0 else 4.75, 0.2, 0.36, 0.16)
    c.foot()


def bungalow(c: Cell, k: int) -> None:
    """The wood houses of the East Bay flatlands: most with a porch across half the front."""
    if k in (0, 2):
        x = 0.3 if k == 0 else 3.0
        c.rect(x, 0, 4.3, 2.5, 0.42); c.door(x + 0.5, colour=(DOOR_WOOD, DOOR_GREEN)[k // 2]); c.window(x + 2.0, 0.8, 1.9, 1.4, panes=2)
        c.parts.append(("porch", x, 0.0, 4.3, 2.45))
        c.window(5.4 if k == 0 else 0.9, 0.8, 1.2, 1.5)
    elif k == 1:
        c.window(0.9, 0.85, 1.0, 1.4); c.window(2.7, 0.85, 1.0, 1.4); c.door(4.7); c.window(6.3, 1.1, 0.6, 1.0)
    else:
        c.window(0.7, 0.75, 2.6, 1.5, panes=3); c.door(4.2); c.window(5.9, 0.9, 1.0, 1.3)
    c.lamp((1.85, 5.8, 4.55, 5.3)[k])
    for x in (0.7, 2.6, 5.2):  # vents to the crawl space
        c.vent(x, 0.15, 0.36, 0.16)
    c.foot()


def house_upper(c: Cell, k: int) -> None:
    for x, w, n in (((1.1, 1.0, 1), (5.4, 1.0, 1)), ((2.6, 2.2, 2),), ((0.9, 1.5, 2), (3.4, 0.7, 1), (5.2, 1.5, 2)), ((1.0, 1.9, 2), (5.0, 1.1, 1)))[k]:
        c.window(x, 0.8, w, 1.4, panes=n)


def short(c: Cell, k: int) -> None:
    """For walls under a lot's width: cut about the middle, so a window keeps its size."""
    if k < 2:
        c.window(3.25, 0.85, 1.1, 1.4)
    else:
        c.window(2.35, 0.85, 1.0, 1.4); c.window(4.25, 0.85, 1.0, 1.4)


def flat_slide(c: Cell, k: int) -> None:
    """An apartment block's storey with sliding windows."""
    for x, w in (((0.7, 2.4), (4.6, 1.6)), ((1.3, 1.2), (3.4, 0.7), (5.0, 1.9)), ((0.5, 1.6), (2.7, 2.2), (6.0, 0.9)), ((1.0, 2.0), (4.4, 2.4)))[k]:
        c.window(x, 0.9, w, 1.25, panes=2 if w > 1 else 1, sash=False, trim=0.05)
    c.rect(0, 0, CELL_W_M, 0.08, 0.66)


def flat_balcony(c: Cell, k: int) -> None:
    """One with a balcony to every flat."""
    x = (0.5, 4.0, 0.9, 3.6)[k]
    railing(c, x, 3.0, 0.20); c.glass(x + 0.35, 0.1, 2.3, 2.05); c.rect(x + 1.45, 0.1, 0.06, 2.05, 0.8)
    if k % 2:  # a solid parapet instead of bars
        c.rect(x, 0.0, 3.0, 1.0, 0.74)
    else:
        railing(c, x, 3.0, None)
    c.window((4.8, 0.8, 5.0, 0.7)[k], 0.9, (1.8, 1.9, 1.3, 1.6)[k], 1.3, panes=2, sash=False)
    c.rect(0, 0, CELL_W_M, 0.08, 0.66)


def flat_new(c: Cell, k: int) -> None:
    """A recent block: tall windows, some panels dark."""
    for x, w, dark in (((0.5, 2.6, 0.12), (4.5, 2.2, 0.30)), ((0.4, 1.5, 0.30), (2.8, 1.5, 0.30), (5.2, 1.5, 0.12)), ((1.0, 2.2, 0.30), (5.0, 1.6, 0.12)), ((0.5, 1.6, 0.12), (3.4, 3.2, 0.30)))[k]:
        c.rect(x, 0.3, w, 2.3, dark); c.window(x + 0.1, 0.4, w * 0.6, 2.05, sash=False, trim=0.04)
    c.rect(0, 0, CELL_W_M, 0.06, 0.5)


def flat_ground(c: Cell, k: int) -> None:
    if k == 0:  # cars under the block, behind posts
        c.rect(0, 0, CELL_W_M, 2.35, 0.045)
        for x in (0.0, 2.5, 5.0):
            c.rect(x, 0, 0.3, 2.35, 0.6)
    elif k == 1:
        c.door(3.2, w=1.6, h=2.3, recess=0.2, colour=DOOR_STEEL); c.window(0.6, 0.9, 1.6, 1.3, panes=2); c.window(5.6, 0.9, 1.4, 1.3)
    elif k == 2:
        c.garage(0.5, 2.7, "grey"); c.garage(3.6, 2.7, "grey"); c.door(6.5, w=0.8)
    else:
        c.window(0.8, 0.9, 2.0, 1.3, panes=2); c.window(4.6, 0.9, 2.0, 1.3, panes=2)
    c.foot()


SIGNS = ((0.45, 0.06, 0.04), (0.03, 0.13, 0.28), (0.04, 0.20, 0.09), (0.02, 0.02, 0.02), (0.55, 0.36, 0.05), (0.60, 0.58, 0.52), (0.02, 0.22, 0.24), (0.30, 0.03, 0.10))


WORDS = ("LIQUOR  &  GROCERY", "COIN LAUNDRY", "PRODUCE MARKET", "BARBER SHOP", "TAQUERIA", "HARDWARE", "AUTO PARTS", "NAILS  &  HAIR")  # kinds of shop, no real business
FONT = TEX.parent.parent / "fonts" / "Overpass-Bold.ttf"  # SIL Open Font License 1.1


def shop_ground(c: Cell, k: int) -> None:
    """A shop front: display glass over a low wall, a glazed door, a sign band with a blank board on it."""
    def display(x: float, w: float) -> None:
        n = max(1, round(w / 1.7))
        c.rect(x, 0.35, w, 2.0, 0.35)
        for i in range(n):
            c.glass(x + i * w / n + 0.04, 0.5, w / n - 0.08, 1.8, 0.1)

    door_x, left, right = ((5.1, (0.35, 4.4), (6.4, 0.9)), (3.3, (0.35, 2.7), (4.6, 2.7)), (0.6, (1.9, 5.3), None), (3.0, (0.4, 2.3), (4.4, 2.8)))[k % 4]
    if k in (3, 6):  # shut: a roll-down grille over the glass
        c.rect(left[0], 0.2, left[1], 2.15, 0.34)
        for i in range(14):
            c.rect(left[0], 0.25 + i * 0.15, left[1], 0.03, 0.18)
    else:
        display(*left)
    if right:
        display(*right)
    c.door(door_x, w=1.0, h=2.3, colour=DOOR_STEEL)
    c.rect(0.3, 2.42, 7.0, 0.5, SIGNS[k]); c.rect(0.3, 2.42, 7.0, 0.03, 0.3)
    c.d.text((c.w / 2, c.h - 2.66 * c.sz), WORDS[k], font=ImageFont.truetype(str(FONT), round(0.40 * c.sz)), anchor="mm", fill=(236, 232, 220) if k != 5 else (40, 40, 44))
    c.rect(0, 2.34, CELL_W_M, 0.08, 0.2)
    c.parts.append(("shop", 0.3, 2.42, 7.0, 0.5))
    c.foot()


def shop_upper(c: Cell, k: int) -> None:
    for x, w in (((0.9, 1.0), (3.3, 1.0), (5.7, 1.0)), ((1.0, 2.0), (4.6, 2.0)), ((0.8, 1.2), (2.6, 1.2), (5.2, 1.6)), ((1.2, 1.5), (4.9, 1.5)))[k]:
        c.window(x, 0.75, w, 1.5, panes=2 if w > 1.4 else 1)
    c.band(2.6, 0.12)


def works(c: Cell, k: int) -> None:
    """A warehouse's or shed's wall, one panel: a roll-up door, plain with a vent, a strip of windows under the eave, an office door."""
    if k == 0:
        c.rect(1.5, 0, 4.3, 2.85, 0.5); c.rect(1.65, 0, 4.0, 2.7, (0.50, 0.51, 0.51))
        for i in range(1, 14):
            c.rect(1.65, i * 0.19, 4.0, 0.03, 0.30)
        c.rect(1.65, 2.55, 4.0, 0.15, 0.12)
        c.parts.append(("rollup", 1.65, 0.0, 4.0, 2.7))
    elif k == 1:
        c.rect(3.3, 2.0, 0.9, 0.5, 0.25)
        for i in range(4):
            c.rect(3.34, 2.06 + i * 0.11, 0.82, 0.04, 0.5)
    elif k == 2:
        c.rect(0.5, 1.0, 6.6, 1.35, 0.35)
        for i in range(6):
            for j in range(2):
                c.glass(0.55 + i * 1.1, 1.05 + j * 0.64, 1.0, 0.58, 0.1)
        c.parts.append(("window", 0.5, 1.0, 6.6, 1.35))
    else:
        c.door(1.3, w=0.95, colour=DOOR_OFFICE); c.window(3.4, 1.0, 2.4, 1.1, panes=2, sash=False)
    c.rect(0, 0, 0.05, CELL_H_M, 0.55)  # the joint between two panels
    if k != 2:
        c.foot()


def fence_boards(c: Cell, x: float, w: float, h: float) -> None:
    """A panel of a yard's fence (blender/house_yards.py): boards 5.5 in wide, no two alike, a rail behind the gaps, a post at the end."""
    n = 17
    for i in range(n):
        tone, short = 0.80 * c.rng.uniform(0.74, 1.12), c.rng.uniform(0, 0.03)
        left, each = x + i * w / n, w / n
        c.rect(left, 0, each, h, 0.10)
        c.rect(left, 0.04, each - 0.012, h - 0.04 - short, tone)
        c.rect(left + 0.75 * each, 0.04, 0.1 * each, h - 0.04 - short, 0.86 * tone)
        for z in (0.35, h - 0.35):  # nails, and the rust under them
            c.rect(left + 0.4 * each, z - 0.12, 0.02, 0.14, 0.7 * tone)
    c.rect(x, 0, 0.1, h, 0.62)
    c.shade(x, 0, w, 0.25, 0.6, 0.12)
    c.shade(x, h - 0.12, w, 0.12, 0.85, 0.05)


def extra(c: Cell, k: int) -> None:
    """Plain colour for trim and other parts built in the round; striped awning cloth; a shipping container's side; louvres."""
    if k == 0:
        c.rect(0, 0, CELL_W_M, CELL_H_M, 1.0)
        fence_boards(c, 5.0, 2.4, 1.95)
    elif k == 1:
        c.rect(0, 0, CELL_W_M, CELL_H_M, 1.0)
        for i in range(19):
            c.rect(i * 0.4, 0, 0.2, CELL_H_M, 0.55)
    elif k == 2:
        for i in range(27):
            c.rect(i * 0.28, 0.12, 0.07, CELL_H_M - 0.24, 0.50); c.rect(i * 0.28 + 0.07, 0.12, 0.07, CELL_H_M - 0.24, 0.95)
        c.rect(0, 0, CELL_W_M, 0.12, 0.45); c.rect(0, CELL_H_M - 0.12, CELL_W_M, 0.12, 0.6); c.rect(0, 0, 0.12, CELL_H_M, 0.45)
    else:
        for i in range(20):
            c.rect(0, i * 0.15, CELL_W_M, 0.06, 0.35)


GLASS = np.array((0.10, 0.19, 0.22))  # tinted office glass with the sky in it, linear light; ASSUMED from the film's blue-green


def panes(c: Cell, x: float, z: float, w: float, h: float, n: int, frame: float = 0.06) -> None:
    """A strip of n office windows, each pane a little lighter or darker than the next."""
    c.rect(x, z, w, h, 0.30)
    for i in range(n):
        each = w / n
        c.rect(x + i * each + frame / 2, z + frame / 2, each - frame, h - frame, GLASS * c.rng.uniform(0.65, 1.45))
    c.rect(x, z + h - 0.08, w, 0.08, 0.06)


def office_upper(c: Cell, k: int) -> None:
    """An office storey in concrete: a window band from end to end, or bays between piers."""
    if k == 0:
        panes(c, 0, 0.95, CELL_W_M, 1.65, 5)
    elif k == 1:
        for x in (0.45, 4.25):
            panes(c, x, 0.8, 2.9, 1.85, 3)
    else:
        for x in (0.35, 2.25, 4.15, 6.05):
            panes(c, x, 0.75, 1.2, 1.75, 1)
    c.rect(0, 0, CELL_W_M, 0.07, 0.55)


def office_ground(c: Cell, k: int) -> None:
    """Its lobby: tall glass between piers."""
    for x in (0.4, 4.2):
        panes(c, x, 0.15, 3.0, 2.5, 3)
    c.rect(0, 2.8, CELL_W_M, 0.1, 0.5)
    c.foot()


def glass_upper(c: Cell, k: int) -> None:
    """A tower's glass front: panes from slab to slab, a darker strip at each floor; k 1 has a white frame round it."""
    panes(c, 0, 0.62, CELL_W_M, 2.38, 5 if k else 6, 0.05)
    panes(c, 0, 0, CELL_W_M, 0.62, 5 if k else 6, 0.05)
    c.d.rectangle((0, round(c.h - 0.62 * c.sz), c.w, c.h), fill=tuple(int(v) for v in to_srgb(GLASS * 0.75)))
    if k:
        c.rect(0, 0, CELL_W_M, 0.4, 0.9); c.rect(0, 0, 0.45, CELL_H_M, 0.9)


def office(c: Cell, k: int) -> None:
    office_upper(c, k) if k < 3 else office_ground(c, 0)


def tower(c: Cell, k: int) -> None:
    """Two glass fronts, then a blank wall of stucco and one of boards."""
    glass_upper(c, k) if k < 2 else c.foot(0.0)  # even: house_fronts.py stretches it down over tall foundations


# (group, finish, what draws its four versions, the first of them), a row of the picture each
ROWS_OF = (("row_ground", "stucco", row_ground, 0), ("row_ground", "stucco", row_ground, 4),
           ("row_upper_stucco", "stucco", row_upper, 0), ("row_upper_stucco", "stucco", row_upper, 4), ("row_upper_siding", "siding", row_upper, 2),
           ("house_ground_stucco", "stucco", house_ground, 0), ("house_ground_siding", "siding", bungalow, 0),
           ("house_upper_stucco", "stucco", house_upper, 0), ("house_upper_siding", "siding", house_upper, 0),
           ("side_stucco", "stucco", side, 0), ("side_siding", "siding", side, 0), ("short", "both", short, 0),
           ("flat_slide", "stucco", flat_slide, 0), ("flat_balcony", "stucco", flat_balcony, 0), ("flat_new", "stucco", flat_new, 0), ("flat_ground", "stucco", flat_ground, 0),
           ("shop_ground", "stucco", shop_ground, 0), ("shop_ground", "stucco", shop_ground, 4), ("shop_upper", "stucco", shop_upper, 0),
           ("works_ribs", "ribs", works, 0), ("works_block", "stucco", works, 0),
           ("office", "stucco", office, 0), ("tower", "walls", tower, 0), ("extra", "stucco", extra, 0))


def main() -> None:
    assert len(ROWS_OF) == ROWS
    cells, parts, sheet = {}, {}, Image.new("RGB", (SIZE, TALL), (200, 200, 200))
    for row, (name, finish, draw, first) in enumerate(ROWS_OF):
        for col in range(COLS):
            own = {"both": ("stucco", "siding"), "walls": ("stucco", "stucco", "stucco", "siding")}.get(finish, (finish,))
            c = Cell(1000 + row * COLS + col, own[col % len(own)])
            draw(c, first + col)
            sheet.paste(c.img.resize((CW, CH), Image.LANCZOS), (col * CW, row * CH))
            cells.setdefault(name, []).append([col / COLS, 1 - (row + 1) * CH / TALL, 1 / COLS, CH / TALL])
            parts.setdefault(name, []).append([[p[0], *(round(v, 3) for v in p[1:])] for p in c.parts])
    sheet.save(TEX / "house_atlas.jpg", quality=90)
    (TEX / "house_atlas.json").write_text(json.dumps({"cell_m": [CELL_W_M, CELL_H_M], "px": TALL, "cells": cells, "parts": parts}) + "\n")
    print(f"house_atlas.jpg {(TEX / 'house_atlas.jpg').stat().st_size / 1e3:.0f} KB, {ROWS * COLS} cells")


if __name__ == "__main__":
    main()
