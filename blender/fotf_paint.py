"""The paint of the Fleet of the Future cars, all of it drawn: the flanks, the plate with the
game's own mark, the flag, the car numbers, the front of the nose and the roof sheets. Colours and shapes were
measured on photos; no photo's pixels are in any picture made here.

Imported by blender/build_fotf_car.py and build_fotf_e_car.py. Only the lettering needs Blender
(it fills Open Sans, the project's stand-in for the Frutiger on the real cars), so
  python3 blender/fotf_paint.py <folder>
draws everything but the letters for a quick look.

How a picture is drawn
  A Sheet is an image that covers a rectangle of the car in metres. fill() colours the pixels
  for which a small function of the metre coordinates says "inside", with soft edges; decal()
  does the same for something a person reads, so it comes out the right way round on both sides.

Measured on [PHOTO]
  commons_80644044 (MacArthur, the D car's right side) and commons_194890618 (Civic Center, two
  E car ends), through the solved cameras of compare_fotf_cars.py: every paint edge below as
  (distance along the car, height). commons_154179477 (car 4502 side-on): the mark plate's size.
  commons_63270197 (head-on): the nose, 293 pixels per metre.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Callable, Sequence

import numpy as np

from fotf_layout import BELT_HALF, BELT_Z, CANTRAIL_Z, DOOR_HALF, DOOR_LEAF, FAIRING_Z, LIV_Z, WIDTH

FONT = Path(__file__).resolve().parents[1] / "data" / "fonts" / "OpenSans[wdth,wght].ttf"
PX_PER_M = 200  # livery resolution, along the car and up the side
# (a number, roughness, metallic) of the paint and of the bare steel, the last two in the order glTF stores them in.
# glTF leaves the first one free: panel_numbers() puts a number for each door leaf and panel there.
# The steel is not all metal: in a tunnel the simulator has nothing for a mirror to reflect. But mostly,
# so that outdoors it takes the sky above the belt line and the ground below it, as on the photos.
PAINT_SURFACE, METAL_SURFACE = np.array((1.0, 0.32, 0.0)), np.array((1.0, 0.26, 0.74))
SOFT = 3  # each pixel is tested at SOFT x SOFT points, for smooth edges


def rgb(r: int, g: int, b: int) -> np.ndarray:
    return np.array((r, g, b)) / 255


# The steel mirrors as much light as bare iron does, the nearest metal in Filament's table of measured materials
# (https://google.github.io/filament/notes/material_properties.html); stainless is not in it. At (148, 145, 140), half of
# that, the doors stood dark in bright stations: on photos shut doors have 0.5 to 0.64 of the light of the
# white fairing over them, 0.4 to 0.55 under the belt line [PHOTO] commons_187944673, commons_83071333, commons_80644044.
WHITE, STEEL = rgb(232, 234, 236), rgb(192, 189, 186)
ROOF_WHITE, ROOF_GREY = rgb(226, 228, 230), rgb(216, 219, 222)  # from above the sheets are nearly as white as the fairings beside them [PHOTO]
# The blues are a little greyer than in the photos, because the simulator's film look deepens them again.
# At (64, 118, 156) the side came out 1.6 times as bright as at Civic Center [PHOTO] commons_194890618.
NOSE_BLUE, SEAM_BLUE = rgb(50, 97, 135), rgb(54, 104, 142)  # the side behind the nose moulding; the moulding itself
END_BLUE = rgb(48, 102, 127)
BELT, JOINT = rgb(66, 61, 55), rgb(84, 82, 78)
# The painted sheet along the foot of the side, under a joint [PHOTO] commons_154179477, commons_150153902.
SILL_PAINT, SILL_JOINT = rgb(140, 140, 138), 0.797
# A little warmer where the side folds under: there it mirrors the yellow strip and the lit platform floor, which the
# simulator's reflections leave out [PHOTO] commons_83071333, commons_194890618.
SILL_TINT = np.array((0.99, 0.95, 0.88))
RUST = rgb(150, 96, 48)  # under the grilles [PHOTO] commons_187944673
CREAM = rgb(236, 227, 200)
# Two plain strips in the part of the livery picture below the sill, for the door leaves' rubber and
# their light inside: (height, colour). One material for the whole leaf is one thing to draw, not three.
SPARE_RUBBER, SPARE_GREY = (0.48, rgb(20, 21, 23)), (0.62, rgb(168, 167, 164))
MARK = Path(__file__).with_name("train_mark.svg")
LOGO_BLACK, LOGO_GREY, LOGO_BLUE, LOGO_SKY = rgb(16, 17, 19), rgb(58, 70, 88), rgb(0, 108, 190), rgb(0, 122, 188)
FLAG_RED, FLAG_WHITE, FLAG_BLUE = rgb(172, 46, 50), rgb(234, 228, 214), rgb(44, 50, 82)
MASK, MASK_DOOR = rgb(10, 12, 14), rgb(20, 24, 29)  # the black band across the nose; its centre door

Inside = Callable[[np.ndarray, np.ndarray], np.ndarray]


# ---------------------------------------------------------------- shapes, as tests on (x, z)

def polygon(points: list[tuple[float, float]]) -> Inside:
    """Inside a polygon (even-odd rule)."""
    def test(x, z):
        inside = np.zeros(x.shape, bool)
        for (ax, az), (bx, bz) in zip(points, points[1:] + points[:1]):
            if az != bz:
                inside ^= ((az > z) != (bz > z)) & (x < (bx - ax) * (z - az) / (bz - az) + ax)
        return inside
    return test


def box(x0: float, x1: float, z0: float, z1: float, r: float = 0.0) -> Inside:
    """Inside a rectangle with corners of radius r."""
    def test(x, z):
        if not r:
            return (x >= x0) & (x <= x1) & (z >= z0) & (z <= z1)
        dx = np.maximum(np.maximum(x0 + r - x, x - (x1 - r)), 0)
        dz = np.maximum(np.maximum(z0 + r - z, z - (z1 - r)), 0)
        return np.hypot(dx, dz) <= r
    return test


def ellipse(x0: float, z0: float, rx: float, rz: float | None = None) -> Inside:
    return lambda x, z: ((x - x0) / rx) ** 2 + ((z - z0) / (rz or rx)) ** 2 <= 1


def path(points: list[tuple[float, float]], width: float) -> Inside:
    """Within width / 2 of a line through the points."""
    def test(x, z):
        near = np.zeros(x.shape, bool)
        for (ax, az), (bx, bz) in zip(points[:-1], points[1:]):
            dx, dz = bx - ax, bz - az
            t = np.clip(((x - ax) * dx + (z - az) * dz) / max(dx * dx + dz * dz, 1e-12), 0, 1)
            near |= np.hypot(x - ax - t * dx, z - az - t * dz) <= width / 2
        return near
    return test


def outline(x0: float, x1: float, z0: float, z1: float, width: float) -> Inside:
    return path([(x0, z0), (x1, z0), (x1, z1), (x0, z1), (x0, z0)], width)


def edge(points: list[tuple[float, float]], smooth: float = 0.16) -> Callable[[np.ndarray], np.ndarray]:
    """A paint edge measured at a few (distance, height) points, as distance by height, its
    corners rounded off over `smooth` metres."""
    along, heights = np.array(points).T
    order = np.argsort(heights)
    z = np.arange(LIV_Z[0] - 0.5, LIV_Z[1] + 0.5, 0.01)
    raw = np.interp(z, heights[order], along[order])
    n = max(1, round(smooth / 0.01))
    soft = np.convolve(np.pad(raw, n, mode="edge"), np.ones(n) / n, mode="same")[n:-n]
    return lambda h: np.interp(h, z, soft)


# ---------------------------------------------------------------- the sheet

class Sheet:
    """An RGB picture of the rectangle x0..x1 by z0..z1 (metres), top row first. With flip, x
    runs to the left: the car's right side, seen by someone facing it."""

    def __init__(self, x0: float, x1: float, z0: float, z1: float, px_per_m: float, flip: bool = False) -> None:
        self.x0, self.x1, self.z0, self.z1, self.k, self.flip = x0, x1, z0, z1, px_per_m, flip
        self.h, self.w = round((z1 - z0) * px_per_m), round((x1 - x0) * px_per_m)
        self.img = np.ones((self.h, self.w, 3)) * STEEL
        self.alpha = np.zeros((self.h, self.w))  # how much paint each pixel has had, for cut-out pictures

    def heights(self) -> np.ndarray:
        """The height of every pixel row, as a column."""
        return (self.z1 - (np.arange(self.h) + 0.5) / self.k)[:, None]

    def fill(self, inside: Inside, colour, within: tuple[float, float, float, float] | None = None, opacity: float = 1.0) -> None:
        """Colour where inside(x, z) holds. `within` (x0, x1, z0, z1) bounds the work."""
        x0, x1, z0, z1 = within or (self.x0, self.x1, self.z0, self.z1)
        a, b = (self.x1 - x1, self.x1 - x0) if self.flip else (x0 - self.x0, x1 - self.x0)
        c0, c1 = max(0, int(a * self.k) - 1), min(self.w, int(b * self.k) + 2)
        r0, r1 = max(0, int((self.z1 - z1) * self.k) - 1), min(self.h, int((self.z1 - z0) * self.k) + 2)
        if c1 <= c0 or r1 <= r0:
            return
        px = (np.arange(c0 * SOFT, c1 * SOFT) + 0.5) / (self.k * SOFT)
        pz = self.z1 - (np.arange(r0 * SOFT, r1 * SOFT) + 0.5) / (self.k * SOFT)
        x, z = np.meshgrid(self.x1 - px if self.flip else self.x0 + px, pz)
        cover = inside(x, z).reshape(r1 - r0, SOFT, c1 - c0, SOFT).mean(axis=(1, 3)) * opacity
        part = self.img[r0:r1, c0:c1]
        part += (np.asarray(colour) - part) * cover[..., None]
        self.alpha[r0:r1, c0:c1] = np.maximum(self.alpha[r0:r1, c0:c1], cover)

    def decal(self, x0: float, x1: float, z0: float, layers: list[tuple[Inside, np.ndarray]]) -> None:
        """Layers drawn in the reader's own frame: u to the reader's right from the left edge, v up
        from z0. The decal covers x0..x1 whichever side it is on."""
        near = (x0 - 0.02, x1 + 0.02, z0 - 0.02, z0 + 1.2 * (x1 - x0))
        for inside, colour in layers:
            if self.flip:
                self.fill(lambda x, z, shape=inside: shape(x1 - x, z - z0), colour, near)
            else:
                self.fill(lambda x, z, shape=inside: shape(x - x0, z - z0), colour, near)


# ---------------------------------------------------------------- lettering

def letters(text: str, bold: float) -> tuple[list[np.ndarray], float, float]:
    """The triangles of a word in Open Sans, its width and its height, with the lower left corner
    of its ink at (0, 0). `bold` thickens the strokes: Blender reads only the regular weight from
    the variable font file."""
    import bpy  # only the lettering needs Blender
    curve = bpy.data.curves.new("letters", "FONT")
    curve.font = bpy.data.fonts.load(str(FONT), check_existing=True)
    curve.body, curve.size, curve.offset, curve.resolution_u = text, 1.0, bold, 4
    obj = bpy.data.objects.new("letters", curve)
    bpy.context.scene.collection.objects.link(obj)
    graph = bpy.context.evaluated_depsgraph_get()
    graph.update()
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(graph))
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.curves.remove(curve)
    points = np.array([v.co[:2] for v in mesh.vertices])
    mesh.calc_loop_triangles()
    triangles = [points[list(t.vertices)] for t in mesh.loop_triangles]
    bpy.data.meshes.remove(mesh)
    lo, hi = points.min(0), points.max(0)
    return [t - lo for t in triangles], float(hi[0] - lo[0]), float(hi[1] - lo[1])


def word(text: str, u: float, v: float, height: float, width: float | None = None, bold: float = 0.022) -> tuple[Inside, float]:
    """A word with its lower left corner at (u, v), `height` tall (and stretched to `width`), as a
    shape; also its width."""
    try:
        triangles, w, h = letters(text, bold)
    except ImportError:  # outside Blender: a plain block where the word goes
        width = width or height * 0.62 * len(text)
        return box(u, u + width, v, v + height), width
    sx, sy = (width / w if width else height / h), height / h

    def test(x, z):
        inside = np.zeros(x.shape, bool)
        for t in triangles:
            p = t * (sx, sy) + (u, v)
            lo, hi = p.min(0), p.max(0)
            near = (x >= lo[0]) & (x <= hi[0]) & (z >= lo[1]) & (z <= hi[1])
            if not near.any():
                continue
            px, pz = x[near], z[near]
            turns = [(q[0] - o[0]) * (pz - o[1]) - (q[1] - o[1]) * (px - o[0]) for o, q in zip(p, np.roll(p, -1, axis=0))]
            inside[near] |= np.all([d >= 0 for d in turns], axis=0) | np.all([d <= 0 for d in turns], axis=0)
        return inside
    return test, w * sx


# ---------------------------------------------------------------- logo, flag and numbers

def svg_outline(d: str) -> list[list[tuple[float, float]]]:
    """The closed outlines of an SVG path that uses only absolute M, L, C and Z, its curves cut into 24 straight steps."""
    loops: list[list[tuple[float, float]]] = []
    for command, numbers in re.findall(r"([MLC])([^MLCZ]*)", d):
        v = [float(n) for n in numbers.split()]
        points = list(zip(v[::2], v[1::2]))
        if command == "M":
            loops.append(points)
        elif command == "L":
            loops[-1] += points
        else:
            p = np.array([loops[-1][-1], *points])
            t = np.linspace(0, 1, 25)[1:, None]
            curve = (1 - t) ** 3 * p[0] + 3 * t * (1 - t) ** 2 * p[1] + 3 * t * t * (1 - t) * p[2] + t ** 3 * p[3]
            loops[-1] += [(float(x), float(y)) for x, y in curve]
    return loops


def train_mark(u: float, v: float, width: float, dark: np.ndarray, blue: np.ndarray) -> list[tuple[Inside, np.ndarray]]:
    """The game's own "bs" mark, lower left corner at (u, v), where the real cars carry BART's. Its shape is
    train_mark.svg: swap that file to change the mark on every train."""
    svg = MARK.read_text()
    _, _, w, h = (float(n) for n in re.search(r'viewBox="([^"]+)"', svg)[1].split())
    k = width / w

    def shape(name: str) -> Inside:
        path_data = re.search(rf'id="{name}"[^>]* d="([^"]+)"', svg)[1]
        loops = [polygon([(u + x * k, v + (h - y) * k) for x, y in loop]) for loop in svg_outline(path_data)]
        return lambda a, b: np.logical_xor.reduce([loop(a, b) for loop in loops])

    return [(shape("blue"), blue), (shape("black"), dark), (shape("word"), dark)]


PLATE_W, PLATE_H = 0.42, 0.31


def mark_plate() -> list[tuple[Inside, np.ndarray]]:
    """The white plate with the mark on each plain car end."""
    mark = PLATE_W / 1.34  # [PHOTO] commons_67038550: the plate is 1.34 marks wide
    return [(box(0, PLATE_W, 0, PLATE_H, 0.035), rgb(196, 196, 194)),
            (box(0.004, PLATE_W - 0.004, 0.004, PLATE_H - 0.004, 0.032), rgb(238, 237, 233)),
            *train_mark((PLATE_W - mark) / 2, (PLATE_H - mark * 0.6) / 2 - 0.004, mark, LOGO_BLACK, LOGO_BLUE)]


def flag(w: float, h: float) -> list[tuple[Inside, np.ndarray]]:
    """The flag behind the D car's nose: 13 stripes, a canton seven stripes deep, 50 stars, and the
    thin pale border the sticker has."""
    cw, ch = 0.4 * w, 7 / 13 * h
    stars = [(cw * (i + 1) / 12, h - ch * (j + 1) / 10) for j in range(9) for i in range(11) if (i + j) % 2 == 0]
    layers = [(box(-0.006, w + 0.006, -0.006, h + 0.006), FLAG_WHITE)]
    layers += [(box(0, w, h * k / 13, h * (k + 1) / 13), FLAG_RED) for k in range(0, 13, 2)]
    layers.append((box(0, cw, h - ch, h), FLAG_BLUE))
    layers.append((lambda x, z: np.any([ellipse(sx, sz, 0.0042)(x, z) for sx, sz in stars], axis=0), FLAG_WHITE))
    return layers


# The car number's place: a panel that holds four digits and the small raised X or Y after them
# [PHOTO]. The simulator draws each car's own number on it.
NUMBER_W, NUMBER_H = 0.56, 0.17  # the panel's size
DIGIT_H = 0.135
CAB_NUMBER_AT, END_NUMBER_AT = (0.79, 1.045), (0.045, 1.065)  # (distance from the body's end, bottom z)


def number_picture(text: str, suffix: str, colour: np.ndarray, px_per_m: float = 400) -> tuple[np.ndarray, np.ndarray]:
    """(RGB, alpha) of a car number: upright bold digits and the raised letter, if there is one."""
    sheet = Sheet(0, NUMBER_W, 0, NUMBER_H, px_per_m)
    sheet.img[:] = colour
    digits, w = word(text, 0.012, 0.015, DIGIT_H, 0.415)
    sheet.fill(digits, colour)
    if suffix:
        sheet.fill(word(suffix, 0.012 + w + 0.02, 0.015 + DIGIT_H * 0.42, DIGIT_H * 0.58)[0], colour)
    return sheet.img, sheet.alpha


# ---------------------------------------------------------------- the flanks

# The nose moulding: a white corner post, then blue to the joint at SEAM_Y. Behind it the blue ends
# on a curve, with a white band behind that. (distance behind the nose face, height)
SEAM_Y = 0.74
POST_EDGE = edge([(0.40, 0.70), (0.425, 1.65), (0.465, 2.90)])
NOSE_BLUE_EDGE = edge([(2.46, 2.95), (2.44, 2.84), (2.41, 2.71), (2.26, 2.13), (2.19, 1.85), (2.07, 1.63), (1.94, 1.47),
                       (1.71, 1.27), (1.50, 1.07), (1.21, 0.91), (0.98, 0.72)])
NOSE_WHITE_EDGE = edge([(2.82, 2.95), (2.78, 2.78), (2.70, 2.10), (2.68, 1.88), (2.59, 1.77), (2.43, 1.60), (2.13, 1.34),
                        (1.82, 1.08), (1.56, 0.92), (1.22, 0.72)])
# The belt line of a D car turns down behind the white band instead of ending in a point.
NOSE_BELT = [(3.45, BELT_Z), (3.24, BELT_Z - 0.003), (3.10, 1.585), (2.98, 1.515), (2.50, 1.225), (2.18, 1.035), (1.91, 0.89), (1.60, 0.70)]
END_EDGE = edge([(0.31, 2.95), (0.32, 2.86), (0.36, 2.72), (0.40, 2.53), (0.47, 2.15), (0.54, 1.96), (0.57, 1.77), (0.585, 1.58),
                 (0.59, 1.39), (0.61, 1.15), (0.63, 0.87), (0.64, 0.72)])
BELT_POINT, BELT_FULL = 0.92, 1.75  # the line's taper at a plain end: where it starts, where it is full
CAP_LEN, BLUE_TOP = 0.35, 2.99  # the blue end cap on the fairing; how high the nose's blue goes on it


def blotches(rng: np.random.Generator, across: int, along: int, w: int, h: int) -> np.ndarray:
    """Soft random patches: a small grid of noise (across x along cells), smoothly enlarged to w x h."""
    grid = rng.normal(0, 1, (along + 1, across + 1))
    wide = np.array([np.interp(np.linspace(0, across, w), np.arange(across + 1), row) for row in grid])
    return np.array([np.interp(np.linspace(0, along, h), np.arange(along + 1), col) for col in wide.T]).T


def metal(sheet: Sheet) -> None:
    """Satin stainless, clean. Its streaks and its film of dust are not painted here: this picture is the same on every car,
    so anything painted came back at the same place on each. The simulator draws them, different for every
    door leaf and every car (sim/src/steel.js)."""
    fold = np.clip((1.52 - sheet.heights()) / (1.52 - 0.72), 0, 1) ** 1.1
    sheet.img[:] = (STEEL * (1 - fold * (1 - SILL_TINT)))[:, None]


PANELS, PANEL_STEP = 12, 21  # how many different numbers there are, and how far apart they are in the picture (of 255)


def panel_numbers(sheet: Sheet, doors: tuple[float, ...]) -> np.ndarray:
    """A number for every pixel column, one for each door leaf and each stretch of side between doorways, so that the
    simulator can give each streaks of its own. The right side's numbers go on from the left side's."""
    along = (np.arange(sheet.w) + 0.5) / sheet.k
    along = sheet.x1 - along if sheet.flip else along
    edges = sorted(c + k * DOOR_LEAF for c in doors for k in (-1, 0, 1))
    number = np.searchsorted(edges, along) + (5 if sheet.flip else 0)
    return number % PANELS * PANEL_STEP / 255


def stain(sheet: Sheet, x: float, half: float, top: float, foot: float, colour, strength: float) -> None:
    """A run of dirt: strongest along its middle and at the top, gone at its foot and its edges."""
    a = (sheet.x1 - x if sheet.flip else x - sheet.x0) * sheet.k
    c0, c1 = max(0, int(a - 2 * half * sheet.k)), min(sheet.w, int(a + 2 * half * sheet.k) + 1)
    r0, r1 = max(0, int((sheet.z1 - top) * sheet.k)), min(sheet.h, int((sheet.z1 - foot) * sheet.k))
    if c1 <= c0 or r1 <= r0:
        return
    across = np.exp(-(((np.arange(c0, c1) - a) / (half * sheet.k)) ** 2))
    down = np.linspace(1, 0, r1 - r0) ** 1.3
    part = sheet.img[r0:r1, c0:c1]
    part += (np.asarray(colour) - part) * (down[:, None] * across * strength)[..., None]


def grille_places(doors: tuple[float, ...], frames: list[tuple[float, float]]) -> list[tuple[str, float, float]]:
    """Between each two doors: a wide mesh grille that interrupts the belt line, a small key switch plate beside it and
    a tall vent low under the second window, as (part, front edge along the body, foot). Places read off
    commons_187944673 (292 pixels per metre) [PHOTO]; commons_154179477 shows the same order from front to rear. The
    same on both sides. The parts themselves are fotf_side_detail.py's."""
    places = []
    for a in doors[:-1]:
        first, second = sorted(f for f in frames if f[0] > a)[:2]
        places += [("grille", first[0] + 0.25, 1.40), ("key", first[0] + 0.09, 1.41), ("vent", second[0] + 0.62, 0.98)]
    return places


def grilles(sheet: Sheet, doors: tuple[float, ...], frames: list[tuple[float, float]]) -> None:
    """The rust run down from each grille and vent (the parts stand on the side: fotf_side_detail.py). No two grilles
    on commons_187944673 are stained alike, so each gets its own share of the rust and its own length of run (shares
    by eye). Seeded by the car's length and side: a build paints the same."""
    dirt = np.random.default_rng((round(sheet.x1 * 100), int(sheet.flip)))
    for part, y0, z0 in grille_places(doors, frames):
        if part == "grille":
            level, run = dirt.uniform(0.3, 1.1), dirt.uniform(0.6, 1.2)
            for dx, w, k in ((0.06, 0.07, 0.15), (0.21, 0.13, 0.10), (0.40, 0.06, 0.15)):  # rust from its foot
                stain(sheet, y0 + dx, w, z0, z0 - 0.50 * run * dirt.uniform(0.7, 1.3), RUST, k * level * dirt.uniform(0.5, 1.5))
        elif part == "vent":
            level = dirt.uniform(0.3, 1.1)
            for dx, w, k in ((0.05, 0.05, 0.15), (0.19, 0.15, 0.12), (0.33, 0.05, 0.15)):
                stain(sheet, y0 + dx, w, z0 + 0.10, SILL_JOINT, RUST, k * level * dirt.uniform(0.5, 1.5))


STICKER, STICKER_Z = 0.14, 1.70  # a door sticker's side and its foot


def wheelchair(s: float) -> list[Inside]:
    """The international symbol of access in a square of side s: the wheel, the head, the back with seat and leg, the arm.
    For the legacy cars (legacy_paint.py); the Fleet of the Future's sticker is fotf_side_detail.py's."""
    rim, hub = ellipse(0.44 * s, 0.34 * s, 0.25 * s), ellipse(0.44 * s, 0.34 * s, 0.17 * s)
    person = [(0.40, 0.72), (0.43, 0.44), (0.66, 0.44), (0.76, 0.18), (0.86, 0.21)]
    return [lambda x, z: rim(x, z) & ~hub(x, z) & ((x < 0.42 * s) | (z < 0.36 * s)), ellipse(0.40 * s, 0.85 * s, 0.08 * s),
            path([(a * s, b * s) for a, b in person], 0.09 * s), path([(0.42 * s, 0.59 * s), (0.63 * s, 0.59 * s)], 0.07 * s)]


def sticker_places(doors: tuple[float, ...], flip: bool) -> list[tuple[str, float]]:
    """A small square sticker under a door leaf's window, as (kind, front edge along the body): a bicycle at both end
    doors, on the leaf nearer the car's middle, and a wheelchair at the middle door, on its right leaf [PHOTO]
    commons_154179477 (all three doors of car 4502), commons_187944673. flip: the car's right side. The inside has
    the same: bicycle spaces at the end doors, the wheelchair spaces at the middle one (fotf_saloon_plan.py)."""
    places = []
    for i, c in enumerate(doors):
        bike = i != len(doors) // 2
        toward = 1 if i == 0 else -1 if bike or flip else 1  # along the car: +1 the leaf nearer the rear
        places.append(("bike" if bike else "wheelchair", c + 0.39 if toward > 0 else c - 0.39 - STICKER))
    return places


def sill_strip(sheet: Sheet, body_len: float) -> None:
    """The painted strip along the foot of the side: its joint with the steel above, and an upright
    joint between its sheets. fotf_side.build_sill_plates hangs lower sheets in the same paint."""
    sheet.fill(box(0, body_len, 0.69, SILL_JOINT), SILL_PAINT, (0, body_len, 0.68, SILL_JOINT + 0.02))
    sheet.fill(box(0, body_len, SILL_JOINT - 0.004, SILL_JOINT + 0.003), JOINT * 0.7, (0, body_len, 0.78, 0.82))
    for y in np.arange(1.3, body_len, 2.6):
        sheet.fill(box(y - 0.003, y + 0.003, 0.69, SILL_JOINT), JOINT, (y - 0.02, y + 0.02, 0.68, 0.82))


def plain_end(sheet: Sheet, dist: Callable[[np.ndarray], np.ndarray], plate_at: float) -> None:
    """The blue of a car end without a cab, dist(x) being the distance from it, and the plate with the mark."""
    sheet.fill(lambda x, z: np.where(z < FAIRING_Z, dist(x) < END_EDGE(z), dist(x) < CAP_LEN) & (z > SILL_JOINT), END_BLUE)
    sheet.decal(plate_at, plate_at + PLATE_W, 2.19, mark_plate())


def cab_end(sheet: Sheet) -> None:
    """The D car's front: the belt line turning down, the white band, the blue, the nose moulding's
    side with its white corner post, and the flag."""
    near = (0, 3.2, *LIV_Z)
    sheet.fill(path(NOSE_BELT, 2 * BELT_HALF), BELT, (1.5, 3.5, 0.6, 1.8))
    sheet.fill(lambda x, z: (z < FAIRING_Z) & (x < NOSE_WHITE_EDGE(z)), WHITE, near)
    sheet.fill(lambda x, z: (z < FAIRING_Z) & (x < NOSE_BLUE_EDGE(z)), NOSE_BLUE, near)
    sheet.fill(box(-1, 2.50, 2.0, BLUE_TOP, 0.09), NOSE_BLUE, (0, 2.6, FAIRING_Z, LIV_Z[1]))
    sheet.fill(lambda x, z: (x < SEAM_Y) & (z < BLUE_TOP), SEAM_BLUE, near)
    sheet.fill(lambda x, z: x < POST_EDGE(z), WHITE, near)
    sheet.decal(0.87, 1.30, 1.245, flag(0.43, 0.226))
    for z in (1.03, 1.72, 2.62):  # the bolts along the moulding's joint
        sheet.fill(ellipse(SEAM_Y - 0.05, z, 0.011), rgb(176, 190, 200), (0.6, 0.8, z - 0.05, z + 0.05))


def flank(body_len: float, cab_front: bool, doors: tuple[float, ...], frames: list[tuple[float, float]], flip: bool) -> Sheet:
    """One side of the car. `doors` and `frames` are measured from the body's front end."""
    sheet = Sheet(0, body_len, *LIV_Z, PX_PER_M, flip)
    metal(sheet)
    for c in doors:  # panel joints either side of a doorway, clear of the open leaves
        for y in (c - DOOR_HALF - DOOR_LEAF - 0.06, c + DOOR_HALF + DOOR_LEAF + 0.06):
            sheet.fill(box(y - 0.002, y + 0.002, 0.7, CANTRAIL_Z), JOINT, (y - 0.02, y + 0.02, 0.7, CANTRAIL_Z), 0.8)
    sill_strip(sheet, body_len)

    def belt(x, z):  # comes to a point near a plain end
        ahead = np.where(x > 3.4, 1.0, 0.0) if cab_front else (x - BELT_POINT) / (BELT_FULL - BELT_POINT)
        behind = (body_len - x - BELT_POINT) / (BELT_FULL - BELT_POINT)
        return np.abs(z - BELT_Z) < BELT_HALF * np.clip(np.minimum(ahead, behind), 0, 1)
    sheet.fill(belt, BELT, (0, body_len, BELT_Z - 0.05, BELT_Z + 0.05))
    grilles(sheet, doors, frames)
    sheet.fill(box(0, body_len, FAIRING_Z, LIV_Z[1]), ROOF_WHITE)
    for z, colour in (SPARE_RUBBER, SPARE_GREY):
        sheet.fill(box(0, body_len, z - 0.06, z + 0.06), colour, (0, body_len, z - 0.06, z + 0.06))

    plain_end(sheet, lambda x: body_len - x, body_len - 0.20 - PLATE_W)
    if cab_front:
        cab_end(sheet)
    else:
        plain_end(sheet, lambda x: x, 0.20)
    return sheet


def livery_atlas(body_len: float, cab_front: bool, doors: tuple[float, ...], frames: list[tuple[float, float]], file: Path):
    """Both flanks in one image (see fotf_parts.livery_uvs): the left side on top with the front at
    the left; the right side below with the rear at the left, as a person facing it sees it.
    Returns that picture and a small second one that says which parts are bare metal and which
    are painted: {"livery": ..., "livery_surface": ...} (see fotf_parts.make_materials)."""
    from fotf_parts import write_image
    sides = [flank(body_len, cab_front, doors, frames, flip) for flip in (False, True)]
    bare = 1 - np.concatenate([s.alpha for s in sides], axis=0)[::4, ::4, None]
    surface = PAINT_SURFACE + (METAL_SURFACE - PAINT_SURFACE) * bare
    half = len(surface) // 2
    for rows, s in zip((surface[:half], surface[half:]), sides):
        rows[..., 0] = panel_numbers(s, doors)[::4]
    return {"livery": write_image(np.concatenate([s.img for s in sides], axis=0), file, quality=86),
            "livery_surface": write_image(surface, file.with_name(f"{file.stem}_surface.png"))}


# ---------------------------------------------------------------- roof and nose

def roof_texture(file: Path, w: int = 512, h: int = 1024):
    """The roof from above (u = 0 at the car's right edge, v along the car): light grey sheets
    along the car with a raised joint every 0.21 m [PHOTO] commons_186689883, dust and darker
    smears along them [PHOTO] commons_184118505, and a dark channel where they meet the white fairings."""
    from fotf_parts import write_image
    rng = np.random.default_rng(186)
    x = np.linspace(-WIDTH / 2, WIDTH / 2, w)
    # [PHOTO] commons_133850500: nearly plain white, a few faint streaks along the car and no blotches
    streaks = np.convolve(rng.random(w), np.ones(9) / 9, mode="same")
    dirt = np.broadcast_to(np.clip(streaks - 0.55, 0, 1)[None, :, None] * 0.12, (h, w, 1)) + 0.015 * blotches(rng, 26, 9, w, h)[..., None]
    tex = ROOF_GREY * (1 - dirt) + rgb(140, 138, 136) * dirt
    off = np.abs(((x + 0.105) / 0.21) % 1 - 0.5)  # 0.5 on a joint: a lit edge beside a dark line
    tex[:, off > 0.47] *= 0.95  # fine lines, as the roof looks from a bridge [PHOTO] commons_186689883
    tex[:, (off > 0.435) & (off <= 0.47)] *= 1.01
    tex[:, np.abs(x) > 1.222] = ROOF_WHITE
    tex[:, np.abs(np.abs(x) - 1.222) < 0.014] = rgb(70, 72, 75)
    return write_image(np.clip(tex, 0, 1), file, quality=86)


NOSE_LAT, NOSE_UP = (-1.7, 1.7), (0.3, 3.3)  # what nose_front.jpg covers, (lat, z)
# The black band across the nose, read off commons_63270197 on the car's left; the right is the same.
MASK_HALF = [(0.0, 3.026), (0.35, 3.018), (0.67, 3.004), (1.00, 2.965), (1.15, 2.932), (1.205, 2.905), (1.232, 2.861), (1.285, 2.401),
             (1.337, 1.764), (1.20, 1.714), (1.063, 1.672), (0.90, 1.632), (0.768, 1.611), (0.60, 1.597), (0.445, 1.592), (0.0, 1.592)]
GAP_HALF, GAP_FOOT, GAP_TOP = 0.415, 0.91, 2.946  # the centre door's gap lines: half width, foot, top
POST_SEAM = [(1.15, 2.835), (1.284, 2.82), (1.335, 2.30), (1.400, 1.755), (1.408, 1.526), (1.37, 1.15), (1.322, 0.879)]
HATCH = (-0.701, -0.524, 1.352, 1.539)  # the small square cover on the car's right of the door


def nose_front(px: int = 2048, rims: Sequence = (), joints: Sequence = ()) -> np.ndarray:
    """The front of the nose, seen square on, with every joint where the head-on photo has it.
    `rims` are outlines to fill black, `joints` outlines to draw as the thin gap round a cover."""
    sheet = Sheet(*NOSE_LAT, *NOSE_UP, px / (NOSE_LAT[1] - NOSE_LAT[0]))
    sheet.img[:] = WHITE * (1 - 0.10 * np.clip((1.0 - sheet.heights()) / 0.5, 0, 1))[..., None]  # a little road dirt at the foot
    gap, joint, bolt = rgb(10, 11, 12), rgb(120, 122, 125), rgb(150, 152, 155)
    for side in (1, -1):  # under the black band, where the seam does not show
        sheet.fill(path([(side * x, h) for x, h in POST_SEAM] + [(side * 1.60, 0.87)], 0.006), joint)
    sheet.fill(polygon(MASK_HALF + [(-x, h) for x, h in reversed(MASK_HALF)]), MASK)
    sheet.fill(box(-GAP_HALF, GAP_HALF, MASK_HALF[-1][1], GAP_TOP), MASK_DOOR)
    sheet.fill(path([(-GAP_HALF, GAP_FOOT), (-GAP_HALF, GAP_TOP), (GAP_HALF, GAP_TOP)], 0.026), gap)  # the hinge side's gap is wider
    sheet.fill(path([(GAP_HALF, GAP_TOP), (GAP_HALF, GAP_FOOT)], 0.012), gap)
    sheet.fill(outline(-0.185, 0.185, 1.602, 2.645, 0.005), rgb(52, 58, 66))  # the panel round the door's window
    sheet.fill(box(-0.363, -0.333, 1.917, 2.017, 0.008), rgb(6, 6, 7))  # the door's handle
    for side in (1, -1):
        for x, h in ((1.395, 2.76), (1.425, 1.66), (1.395, 0.94)):
            sheet.fill(ellipse(side * x, h, 0.010), bolt)
    for rim in rims:
        sheet.fill(polygon(rim), gap)
    for points in joints:
        sheet.fill(path([*points, points[0]], 0.005), rgb(74, 76, 79))
    x0, x1, z0, z1 = HATCH
    sheet.fill(outline(x0, x1, z0, z1, 0.005), joint)
    sheet.fill(ellipse((x0 + x1) / 2, z1 - 0.045, 0.011), joint)
    sheet.decal(-0.16, 0.193, 1.194, train_mark(0.0, 0.0, 0.353, LOGO_GREY, LOGO_SKY))
    return sheet.img


if __name__ == "__main__":
    import sys

    from PIL import Image

    from fotf_layout import DOOR_PITCH_D, DOOR_PITCH_E, PLAIN_END_REACH, WINDOWS_TO_END_D, WINDOWS_TO_END_E, window_frames
    out = Path(sys.argv[1])
    e_len, d_len = 21.336 - 2 * PLAIN_END_REACH, 20.746
    e_doors = tuple(e_len / 2 + k * DOOR_PITCH_E for k in (-1, 0, 1))
    d_doors = tuple(5.24 + k * DOOR_PITCH_D for k in (0, 1, 2))
    pictures = {"nose": nose_front(), "e_left": flank(e_len, False, e_doors, window_frames(e_doors, WINDOWS_TO_END_E, True), False).img,
                "d_right": flank(d_len, True, d_doors, window_frames(d_doors, WINDOWS_TO_END_D, False), True).img}
    for name, img in pictures.items():
        Image.fromarray((np.clip(img, 0, 1) * 255).astype("uint8")).save(out / f"paint_{name}.png")
