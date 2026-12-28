"""The shapes and the one picture of a blue light station: the caged blue lamp, the grey cabinet, the conduit between them,
the glow on the wall and the Tube's exit sign. blender/build_blue_lights.py puts them along the line.

Nothing here is copied from a photo or a film; the picture is drawn below, with the letters of data/fonts/Overpass-Bold.ttf
(SIL Open Font License, a free relative of the letters on the real plates).

Sources
[MANUAL] BART Fire Manual, September 2016, page 16, a labelled drawing: "grey box", a little wider than tall, with two hinges on
  its left edge. A door on the left covers the phone and the button; a raised panel on the right has two small plates that
  read PHONE JACK and AC RECEPTACLE.
  https://sccfd.org/wp-content/uploads/documents/mutual_aid_plan/18C%20BART%20Fire%20Manual%20Revision%202016.pdf
[BFS] BART Facilities Standards 34 21 35, 2.E: aluminium of at least 1/8 in, two compartments, the left door on spring hinges with
  a pull handle and a magnetic latch, so it stands shut. 26 50 00, 2.06 B, the lamp: a grey polyester housing and outlet
  box with mounting ears, tapped for 3/4 in conduit, a blue heat-resistant glass globe, a metal guard.
[FILM] a northbound cab ride, watched and measured only. At 12:25 a lamp passes close by in daylight: an upright jar of deep blue glass
  with a round top, in a guard of round wire with two hoops, on a ribbed grey collar. In the Tube the lamp throws
  a blue light on the wall above it, and the handrail runs on below the cabinet.
[TUBE] BART's own film "All About BART: The Transbay Tube" at 2:26, https://www.youtube.com/watch?v=6E9uI2NgIjo: the sign on the
  gallery wall beside a door. DOOR 51 and DOOR 52 in its upper corners, a black double arrow with 20' EXIT 335' in it.
[ASSUMED] the sizes, from the drawing's and the film's proportions.
"""
from __future__ import annotations

import io
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from plain_glb import area_normal

FONT = Path(__file__).resolve().parent.parent / "data" / "fonts" / "Overpass-Bold.ttf"

# ---------------------------------------------------------------------------- the picture

SHEET = 1024
PAINT = (0, 512, 512, 1024)  # the cabinet's grey paint, PAINT_M wide and tall
PAINT_M = 0.62
SIGN, SIGN_M = (0, 0, 640, 270), (0.90, 0.38)  # the size of the plainer signs between the doors (blender/build_transbay_tube.py)
JACK, OUTLET = (656, 0, 808, 248), (820, 0, 972, 248)
GLASS = (656, 264, 912, 392)
GLYPHS, GLYPH_W, GLYPH_H = "0123456789'", 48, 72
GLYPH_TOP = {"black": 280, "cream": 360}
SWATCH = {name: (560 + 56 * k, 560) for k, name in enumerate(("grey", "steel", "dark", "black", "collar", "edge", "cream"))}
CREAM, BLACK = (214, 186, 104), (22, 20, 20)
COLOURS = {"grey": (118, 121, 124), "steel": (150, 151, 150), "dark": (62, 64, 66), "black": BLACK, "collar": (128, 126, 126), "edge": (96, 99, 102), "cream": CREAM}


GLOW_STRENGTH = 3.0  # of the glass; the film shows the lamp nearly white in its middle
TUNNEL_LIGHT = (0.32, 0.31, 0.29)  # what falls on the paint away from the headlights, as a share of white
HALO_X = 0.09  # before the glass and its cage
HALO_CORE_M, HALO_SIDES = 0.06, 24
HALO_M = 0.42  # [FILM] from the middle to the edge: some 12 px across at 60 m in a frame 1920 wide


def draw_picture() -> Image.Image:
    sheet = Image.new("RGB", (SHEET, SHEET), COLOURS["grey"])
    pen = ImageDraw.Draw(sheet)
    font = lambda size: ImageFont.truetype(str(FONT), size)  # noqa: E731
    middle = dict(anchor="mm")
    pen.rectangle(SIGN, fill=CREAM)
    tip, head, up, shaft = 26, 158, 105, 76  # [TUBE] the arrow: points at both ends, swept-back barbs, a straight shaft
    x0, x1, y = SIGN[0] + tip, SIGN[2] - tip, 145
    pen.polygon([(x0, y), (x0 + head, y - up), (x0 + head - 14, y - shaft), (x1 - head + 14, y - shaft), (x1 - head, y - up), (x1, y),
                 (x1 - head, y + up), (x1 - head + 14, y + shaft), (x0 + head - 14, y + shaft), (x0 + head, y + up)], fill=BLACK)
    for word, x, up, (wide, tall), (ink, ground) in (("EXIT", 320, y, (190, 124), (CREAM, BLACK)), ("DOOR", 50, 27, (62, 27), (BLACK, CREAM)), ("DOOR", 590, 27, (62, 27), (BLACK, CREAM))):
        sheet.paste(_narrow(word, wide, tall, ink, ground), (x - wide // 2, up - tall // 2))  # [TUBE] tall, narrow letters
    for name, top in GLYPH_TOP.items():
        ink, ground = (BLACK, CREAM) if name == "black" else (CREAM, BLACK)
        pen.rectangle((0, top, GLYPH_W * len(GLYPHS), top + GLYPH_H), fill=ground)
        for k, letter in enumerate(GLYPHS):
            pen.text((GLYPH_W * (k + 0.5), top + GLYPH_H * 0.80), letter, font=font(70), fill=ink, anchor="ms")
    for (a, b, c, d), rows in ((JACK, ("PHONE JACK",)), (OUTLET, ("AC RECEPTACLE",))):  # [MANUAL]
        pen.rectangle((a, b, c, d), fill=(170, 171, 169))
        pen.rectangle((a + 3, b + 3, c - 3, d - 3), outline=(70, 71, 72), width=2)
        for k, row in enumerate(rows):
            size = 24
            while pen.textlength(row, font=font(size)) > c - a - 16:
                size -= 1
            pen.text(((a + c) / 2, d - 22), row, font=font(size), fill=BLACK, **middle)
    for name, (x, y) in SWATCH.items():
        pen.rectangle((x - 28, y - 28, x + 27, y + 27), fill=COLOURS[name])
    return Image.fromarray(np.round(_paint(np.array(sheet, float))).astype(np.uint8))


def _narrow(word: str, wide: int, tall: int, ink: tuple, ground: tuple) -> Image.Image:
    """A word drawn to fill a box exactly."""
    big = ImageFont.truetype(str(FONT), 200)
    a, b, c, d = big.getbbox(word)
    cut = Image.new("RGB", (c - a, d - b), ground)
    ImageDraw.Draw(cut).text((-a, -b), word, font=big, fill=ink)
    return cut.resize((wide, tall), Image.LANCZOS)


def _paint(px: np.ndarray) -> np.ndarray:
    """Old grey enamel: soft patches, faint runs of dust from the top, darker towards the foot. And the unlit blue glass."""
    a, b, c, d = PAINT
    n, rng = c - a, np.random.default_rng(2722)
    soft = lambda cells, box: np.array(Image.fromarray(rng.random(cells).astype(np.float32)).resize(box, Image.BICUBIC))  # noqa: E731
    v = np.linspace(0, 1, d - b)[:, None]
    shade = 1 + 0.10 * (soft((9, 9), (n, n)) - 0.5) + 0.07 * (soft((40, 40), (n, n)) - 0.5) - 0.10 * np.clip(soft((3, 70), (n, n)) - 0.62, 0, 1) * 2 - 0.10 * v ** 2
    px[b:d, a:c] = np.clip(px[b:d, a:c] * shade[..., None] * (1.0, 0.995, 0.985), 0, 255)
    a, b, c, d = GLASS
    px[b:d, a:c] = np.array((14, 16, 120)) * _ribs(c - a, d - b)[..., None]
    return px


def _ribs(wide: int, tall: int) -> np.ndarray:
    u = np.linspace(0, 1, wide)[None]
    return 0.82 + 0.18 * np.cos(2 * math.pi * 20 * u) * np.ones((tall, 1))


def draw_glow() -> Image.Image:
    """What shines by itself: the glass, brightest round the lamp inside it, and everything else as faintly as the dim tunnel lights it.
    Without that the cabinets were black where a train's headlights do not reach."""
    paint = (np.array(draw_picture(), float) / 255) ** 2.2 * TUNNEL_LIGHT / GLOW_STRENGTH
    px = 255 * paint ** (1 / 2.2)
    a, b, c, d = GLASS
    v = np.linspace(1, 0, d - b)[:, None]  # 0 at the collar, 1 at the top
    core = np.exp(-((v - 0.42) / 0.26) ** 2) * _ribs(c - a, d - b)
    rim = np.array((10, 14, 190.0))
    px[b:d, a:c] = rim * (0.55 + 0.45 * core[..., None]) + core[..., None] ** 2 * np.array((95, 125, 65.0))
    return Image.fromarray(np.clip(np.round(px), 0, 255).astype(np.uint8))


def draw_halo(size: int = 128) -> Image.Image:
    """The lamp as a driver sees it from far down the tunnel: a pale core in a round of deep blue [FILM]."""
    y, x = np.mgrid[0:size, 0:size] / (size - 1) * 2 - 1
    r = np.hypot(x, y)
    core = np.exp(-(r / 0.13) ** 2)[..., None]
    px = np.zeros((size, size, 4))
    px[..., :3] = np.array((22, 16, 235)) * (1 - core) + np.array((190, 215, 255)) * core
    px[..., 3] = 255 * np.maximum(0.8 * np.clip(1 - r, 0, 1) ** 1.3, core[..., 0])
    return Image.fromarray(np.round(px).astype(np.uint8), "RGBA")


def halo(wall) -> Part:
    """A round of light on each side of the lamp, across the track's line: each faces the trains that come from its side, in front of
    the glass. Edge on, from a seat beside it, they are not there. `wall(x, z)` is how far out the wall is; the light has faded to
    nothing where it gets there, or the wall would cut it off in a straight line."""
    part, middle = Part(), sum(GLASS_Z) / 2
    for x in (-HALO_X, HALO_X):
        rims = []
        for t in np.linspace(0, 2 * math.pi, HALO_SIDES + 1):
            out, up = math.cos(t), math.sin(t)
            edge = min([HALO_M, *(r for r in np.arange(0.02, HALO_M, 0.01) if LAMP_OUT + r * out < wall(x, middle + r * up) + 0.01)])
            core = min(HALO_CORE_M, edge / 2)  # the pale middle keeps its own size
            rims.append([((x, LAMP_OUT + r * out, middle + r * up), (0.5 + share * out / 2, 0.5 - share * up / 2)) for r, share in ((core, core / HALO_M), (edge, 1.0))])
        centre = ((x, LAMP_OUT, middle), (0.5, 0.5))
        for (a, b), (c, d) in zip(rims, rims[1:]):
            for corners in ((centre, a, c), (a, b, d, c)):
                part.face([q[0] for q in corners], [q[1] for q in corners], (0, LAMP_OUT, middle))
    return part


def draw_wall_glow(size: int = 128) -> Image.Image:
    """Blue light on the wall round the lamp, fading to nothing at the card's edge. [FILM] it reaches farther up than down."""
    y, x = np.mgrid[0:size, 0:size] / (size - 1) * 2 - 1
    up = -y
    r = np.hypot(x, np.where(up > 0, up, up * 1.35))
    alpha = 0.46 * np.clip(1 - r, 0, 1) ** 1.6 / (1 + 1.5 * r * r)  # the wall's own stains show through it
    px = np.zeros((size, size, 4))
    px[..., :3] = (46, 34, 255)
    px[..., 3] = 255 * alpha
    return Image.fromarray(np.round(px).astype(np.uint8), "RGBA")


def png(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, "PNG", optimize=True)
    return out.getvalue()


def uv(px: float, py: float) -> tuple[float, float]:
    return px / SHEET, py / SHEET


def swatch(name: str) -> tuple[float, float]:
    return uv(*SWATCH[name])


# ---------------------------------------------------------------------------- shapes
# x to the right along the wall as one faces it, y out of the wall, z up, from a point on the wall. Every face is turned
# to look away from a point inside its own shape, so the order of its corners does not matter.


class Part:
    """Faces with their places in the picture, in the axes plain_glb wants (y the other way)."""

    def __init__(self) -> None:
        self.faces: list[np.ndarray] = []
        self.uvs: list[np.ndarray] = []

    def face(self, corners, places, inside) -> None:
        f = np.array(corners, float) * (1, -1, 1)
        places = np.array(places if not isinstance(places, tuple) else [places] * len(f), float)
        if area_normal(f) @ (f.mean(0) - np.array(inside, float) * (1, -1, 1)) < 0:
            f, places = f[::-1], places[::-1]
        self.faces.append(f)
        self.uvs.append(places)

    @property
    def triangles(self) -> int:
        return sum(len(f) - 2 for f in self.faces)

    def moved(self, by) -> "Part":
        out = Part()
        out.faces, out.uvs = [f + np.array(by, float) * (1, -1, 1) for f in self.faces], self.uvs
        return out

    def __iadd__(self, other: "Part") -> "Part":
        self.faces, self.uvs = self.faces + other.faces, self.uvs + other.uvs
        return self


def painted(p) -> tuple[float, float]:
    """The place in the grey paint of a point of the cabinet."""
    a, b, c, d = PAINT
    return uv(a + (0.5 + (p[0] + 0.3 * p[1]) / PAINT_M) * (c - a), b + (0.5 - p[2] / PAINT_M) * (d - b))


def across(rect, x: tuple, z: tuple):
    """Places a picture's rectangle over x and z."""
    a, b, c, d = rect
    return lambda p: uv(a + (p[0] - x[0]) / (x[1] - x[0]) * (c - a), d - (p[2] - z[0]) / (z[1] - z[0]) * (d - b))


def rounded(x: tuple, z: tuple, r: float, steps: int = 3) -> list[tuple[float, float]]:
    """A rectangle's edge with round corners."""
    if not steps:
        return [(x[1], z[1]), (x[0], z[1]), (x[0], z[0]), (x[1], z[0])]
    return [(cx + r * math.cos(t), cz + r * math.sin(t)) for cx, cz, turn in ((x[1] - r, z[1] - r, 0), (x[0] + r, z[1] - r, 1), (x[0] + r, z[0] + r, 2), (x[1] - r, z[0] + r, 3))
            for t in (math.pi / 2 * (turn + k / steps) for k in range(steps + 1))]


def slab(part: Part, x: tuple, y: tuple, z: tuple, r: float, soft: float, look=painted, front=None, steps: int = 3) -> None:
    """A box on the wall with round corners and a round front edge (soft, its radius). No back: it is in the wall or on a box."""
    look = look if callable(look) else (lambda p, place=look: place)
    front = front or look
    rings = [(0.0, y[0]), (0.0, y[1] - soft)] + ([(soft * (1 - math.cos(a)), y[1] - soft * (1 - math.sin(a))) for a in (math.pi / 6, math.pi / 3, math.pi / 2)] if soft else [])
    edges = [[(px, out, pz) for px, pz in rounded((x[0] + i, x[1] - i), (z[0] + i, z[1] - i), max(r - i, 1e-4), steps)] for i, out in rings]
    inside = (sum(x) / 2, sum(y) / 2, sum(z) / 2)
    for near, far in zip(edges, edges[1:]):
        for k in range(len(near)):
            j = (k + 1) % len(near)
            quad = [near[k], near[j], far[j], far[k]]
            part.face(quad, [look(p) for p in quad], inside)
    part.face(edges[-1], [front(p) for p in edges[-1]], inside)


def tube(part: Part, path, r: float, sides: int, place: tuple, closed: bool = False, ends: bool = True) -> None:
    """Round bar or pipe along points."""
    path = np.array(path, float)
    n = len(path)
    ahead = (np.roll(path, -1, 0) - np.roll(path, 1, 0)) if closed else np.gradient(path, axis=0)
    rings, across_ = [], None
    for p, t in zip(path, ahead):
        t = t / np.linalg.norm(t)
        if across_ is None:
            across_ = np.cross(t, (0, 0, 1.0) if abs(t[2]) < 0.9 else (0, 1.0, 0))
        across_ = across_ - t * (across_ @ t)
        across_ /= np.linalg.norm(across_)
        other = np.cross(t, across_)
        rings.append([p + r * (math.cos(a) * across_ + math.sin(a) * other) for a in 2 * math.pi * np.arange(sides) / sides])
    for i in range(n if closed else n - 1):
        j = (i + 1) % n
        for k in range(sides):
            m = (k + 1) % sides
            part.face([rings[i][k], rings[i][m], rings[j][m], rings[j][k]], place, (path[i] + path[j]) / 2)
    if ends and not closed:
        part.face(rings[0], place, path[1])
        part.face(rings[-1], place, path[-2])


def turned(part: Part, at: tuple[float, float], outline: list[tuple[float, float]], sides: int, look, cap: bool = True) -> None:
    """A shape turned on an upright axis at (x, y): outline is (radius, z) from the foot up. look: a place, or (turn 0 to 1, z) to one."""
    look = look if callable(look) else (lambda u, z, place=look: place)
    p = lambda q, k, z: (at[0] + q * math.cos(2 * math.pi * k / sides), at[1] + q * math.sin(2 * math.pi * k / sides), z)  # noqa: E731
    for (r0, z0), (r1, z1) in zip(outline, outline[1:]):
        inner = (at[0], at[1], (z0 + z1) / 2 - (r0 - r1) * 2)  # under a face that looks up, over one that looks down
        for k in range(sides):
            u0, u1 = k / sides, (k + 1) / sides
            part.face([p(r0, k, z0), p(r0, k + 1, z0), p(r1, k + 1, z1), p(r1, k, z1)], [look(u0, z0), look(u1, z0), look(u1, z1), look(u0, z1)], inner)
    if cap:
        r, z = outline[-1]
        part.face([p(r, k, z) for k in range(sides)], [look(k / sides, z) for k in range(sides)], (at[0], at[1], z - 1))


def screw(part: Part, x: float, y: float, z: float, r: float = 0.005) -> None:
    ring = [(x + r * math.cos(a), z + r * math.sin(a)) for a in math.pi / 3 * np.arange(6)]
    for (a, b), (c, d) in zip(ring, ring[1:] + ring[:1]):
        part.face([(a, y, b), (c, y, d), (c, y + r * 0.6, d), (a, y + r * 0.6, b)], swatch("steel"), (x, y, z))
    part.face([(a, y + r * 0.6, b) for a, b in ring], swatch("steel"), (x, y - 1, z))


# ---------------------------------------------------------------------------- the lamp

LAMP_OUT = 0.10  # the glass's axis from the wall
GLASS_R, GLASS_Z = 0.057, (-0.07, 0.10)
COLLAR_FOOT, OUTLET_Z = -0.145, (-0.255, -0.140)
CAGE_R, CAGE_TOP = 0.069, 0.118
PIPE_R, PIPE_OUT = 0.0134, 0.040  # [BFS] 3/4 in conduit is 26.7 mm across; its axis from the wall


def glass_place(u: float, z: float) -> tuple[float, float]:
    a, b, c, d = GLASS
    return uv(a + 2 + u * (c - a - 4), d - 2 - np.clip((z - GLASS_Z[0]) / (GLASS_Z[1] - GLASS_Z[0]), 0, 1) * (d - b - 4))


def globe(part: Part, at: tuple[float, float]) -> None:
    """The ribbed collar, the glass and its guard."""
    foot, top = GLASS_Z
    collar = [(0.040, COLLAR_FOOT), (0.060, COLLAR_FOOT + 0.006), (0.061, -0.124), (0.066, -0.120), (0.066, -0.106), (0.061, -0.100), (0.069, -0.092), (0.069, -0.074), (0.058, -0.068)]
    turned(part, at, collar, 16, swatch("collar"))
    dome = GLASS_R
    outline = [(GLASS_R * 0.97, foot), (GLASS_R, foot + 0.012), (GLASS_R, top - dome)]
    outline += [(GLASS_R * math.cos(a), top - dome + dome * math.sin(a)) for a in np.radians((18, 36, 54, 72, 84))]
    turned(part, at, outline, 20, glass_place)
    wire, steel = 0.0024, swatch("steel")
    for k in range(6):
        a = math.pi / 6 + k * math.pi / 3
        curve = [(CAGE_R, -0.082), (CAGE_R, CAGE_TOP - CAGE_R)] + [(CAGE_R * math.cos(t), CAGE_TOP - CAGE_R + CAGE_R * math.sin(t)) for t in np.radians((27, 54, 80))]
        tube(part, [(at[0] + q * math.cos(a), at[1] + q * math.sin(a), z) for q, z in curve], wire, 4, steel, ends=False)
    for q, z, n in ((CAGE_R + 0.002, -0.022, 18), (CAGE_R + 0.002, 0.034, 18), (0.013, CAGE_TOP - 0.0005, 8)):
        tube(part, [(at[0] + q * math.cos(a), at[1] + q * math.sin(a), z) for a in 2 * math.pi * np.arange(n) / n], wire, 4, steel, closed=True)


def lamp() -> Part:
    """The lamp on its outlet box. arm() holds it to the wall."""
    part, collar = Part(), swatch("collar")
    globe(part, (0, LAMP_OUT))
    slab(part, (-0.052, 0.052), (LAMP_OUT - 0.052, LAMP_OUT + 0.052), OUTLET_Z, 0.012, 0.006, collar, steps=2)
    part.face([(x, LAMP_OUT - 0.052, z) for x, z in rounded((-0.052, 0.052), OUTLET_Z, 0.012, 2)], collar, (0, 1, 0))
    for x in (-0.036, 0.036):
        for z in (sum(OUTLET_Z) / 2 - 0.040, sum(OUTLET_Z) / 2 + 0.040):
            screw(part, x, LAMP_OUT + 0.052, z, 0.004)
    return part


def arm(wall: float) -> Part:
    """The stub of conduit from the outlet box back to a flange on the wall, which a round tunnel's wall leaves far behind the lamp."""
    part, z, steel = Part(), sum(OUTLET_Z) / 2, swatch("steel")
    tube(part, [(0, wall - 0.02, z), (0, LAMP_OUT - 0.045, z)], 0.0165, 10, swatch("collar"), ends=False)
    ring = [(0.045 * math.cos(a), z + 0.045 * math.sin(a)) for a in 2 * math.pi * np.arange(12) / 12]
    for (a, b), (c, d) in zip(ring, ring[1:] + ring[:1]):
        part.face([(a, wall - 0.03, b), (c, wall - 0.03, d), (c, wall + 0.008, d), (a, wall + 0.008, b)], steel, (0, wall, z))
    part.face([(a, wall + 0.008, b) for a, b in ring], steel, (0, wall - 1, z))
    for a in (45, 135, 225, 315):
        screw(part, 0.032 * math.cos(math.radians(a)), wall + 0.008, z + 0.032 * math.sin(math.radians(a)), 0.0045)
    return part


# ---------------------------------------------------------------------------- the cabinet

CASE_X, CASE_Z = (-0.27, 0.27), (-0.245, 0.245)  # [MANUAL] 1.1 times as wide as tall
SPLIT_X, CASE_OUT = 0.05, 0.13


def case() -> Part:
    part, steel, dark = Part(), swatch("steel"), swatch("dark")
    slab(part, CASE_X, (-0.14, CASE_OUT), CASE_Z, 0.018, 0.0, painted, lambda p: dark)  # its front shows only as the seam round the door
    door_x, door_out = (CASE_X[0] + 0.006, SPLIT_X - 0.006), CASE_OUT + 0.020
    slab(part, door_x, (CASE_OUT - 0.002, door_out), (CASE_Z[0] + 0.007, CASE_Z[1] - 0.007), 0.016, 0.006)
    panel_x, panel_out = (SPLIT_X, CASE_X[1] + 0.004), CASE_OUT + 0.036
    slab(part, panel_x, (-0.05, panel_out), (CASE_Z[0] - 0.008, CASE_Z[1] + 0.008), 0.018, 0.006)
    for z in (0.150, -0.150):  # [MANUAL] two hinges on the left edge, each three knuckles on a pin
        for k in (-1, 0, 1):
            turned(part, (CASE_X[0] - 0.009, CASE_OUT + 0.004), [(0.0088, z + k * 0.024 - 0.011), (0.0088, z + k * 0.024 + 0.011)], 9, steel)
        turned(part, (CASE_X[0] - 0.009, CASE_OUT + 0.004), [(0.004, z - 0.041), (0.004, z + 0.041)], 6, dark)
        slab(part, (CASE_X[0] - 0.004, CASE_X[0] + 0.040), (CASE_OUT, door_out + 0.003), (z - 0.034, z + 0.034), 0.004, 0.0, steel, steps=1)
        for dz in (-0.020, 0.020):
            screw(part, CASE_X[0] + 0.024, door_out + 0.003, z + dz, 0.0045)
    x = door_x[1] - 0.030  # [BFS] the pull handle, and the latch's plate behind it
    slab(part, (x - 0.014, x + 0.014), (door_out - 0.002, door_out + 0.003), (-0.074, 0.074), 0.006, 0.0, steel, steps=1)
    tube(part, [(x, door_out, -0.055), (x, door_out + 0.024, -0.053), (x, door_out + 0.032, -0.044), (x, door_out + 0.032, 0.044), (x, door_out + 0.024, 0.053), (x, door_out, 0.055)], 0.0058, 6, swatch("edge"), ends=False)
    wide, tall, up = 0.086, 0.140, 0.150  # [MANUAL] the two plates
    for rect, cx in ((JACK, SPLIT_X + 0.060), (OUTLET, SPLIT_X + 0.160)):
        px, pz, out = (cx - wide / 2, cx + wide / 2), (up - tall / 2, up + tall / 2), panel_out + 0.003
        slab(part, px, (panel_out - 0.001, out), pz, 0.003, 0.0, steel, across(rect, px, pz), steps=1)
        for sx in (-1, 1):
            screw(part, cx + sx * (wide / 2 - 0.009), out, pz[1] - 0.009, 0.0035)
        if rect is JACK:  # a round weather cap with its strap
            ring = [(cx + 0.026 * math.cos(a), up + 0.012 + 0.026 * math.sin(a)) for a in 2 * math.pi * np.arange(12) / 12]
            for (a, b), (c, d) in zip(ring, ring[1:] + ring[:1]):
                part.face([(a, out, b), (c, out, d), (c, out + 0.012, d), (a, out + 0.012, b)], dark, (cx, out, up + 0.012))
            part.face([(a, out + 0.012, b) for a, b in ring], dark, (cx, 0, up))
            slab(part, (cx - 0.008, cx + 0.008), (out, out + 0.018), (up - 0.014, up + 0.046), 0.004, 0.0, swatch("edge"), steps=1)
        else:  # an oval lid hinged on its left
            slab(part, (cx - 0.022, cx + 0.030), (out, out + 0.014), (up - 0.034, up + 0.056), 0.025, 0.0, dark, steps=4)
            slab(part, (cx - 0.032, cx - 0.016), (out, out + 0.018), (up - 0.004, up + 0.026), 0.003, 0.0, swatch("edge"), steps=1)
    for x in (SPLIT_X + 0.016, CASE_X[1] - 0.012):
        for z in (CASE_Z[0] + 0.010, CASE_Z[1] - 0.004):
            screw(part, x, panel_out, z)
    turned(part, (0.0, PIPE_OUT), [(0.020, CASE_Z[1] - 0.002), (0.020, CASE_Z[1] + 0.016)], 12, steel)  # the nut round the conduit
    return part


def conduit(points: list[tuple[float, float, float]], clamps: list[tuple[float, float, float]]) -> Part:
    """The pipe from the cabinet to the lamp, and the straps that hold it to the wall at (x, wall, z)."""
    part, steel = Part(), swatch("steel")
    points, bent = [np.array(p, float) for p in points], []
    for before, p, after in zip([None, *points], points, [*points[1:], None]):  # each corner is a bend, as a pipe bender makes it
        if before is None or after is None:
            bent.append(p)
            continue
        into, out = (q + (p - q) * max(0.55, 1 - 0.05 / np.linalg.norm(p - q)) for q in (before, after))
        bent += [into, (into + out + 2 * p) / 4, out]
    tube(part, bent, PIPE_R, 10, swatch("collar"), ends=False)
    for x, wall, z in clamps:
        arch = [(-0.034, 0.0), (-0.019, 0.0), (-0.0165, PIPE_OUT + 0.006), (-0.008, PIPE_OUT + 0.0155), (0.008, PIPE_OUT + 0.0155), (0.0165, PIPE_OUT + 0.006), (0.019, 0.0), (0.034, 0.0)]
        for (a, b), (c, d) in zip(arch, arch[1:]):
            y0, y1 = wall + b + 0.003, wall + d + 0.003
            part.face([(x + a, y0, z - 0.011), (x + c, y1, z - 0.011), (x + c, y1, z + 0.011), (x + a, y0, z + 0.011)], steel, (x, wall - 0.01, z))
        for dx in (-0.027, 0.027):
            screw(part, x + dx, wall + 0.003, z, 0.004)
    return part


# ---------------------------------------------------------------------------- the Tube's sign, the glow and the far shape


def exit_sign(left: tuple[int, int], right: tuple[int, int]) -> Part:
    """[TUBE] left and right: the number of the door that way and the feet to it."""
    part = Part()
    (wide, tall), out = SIGN_M, 0.012
    x, z = (-wide / 2, wide / 2), (-tall / 2, tall / 2)
    slab(part, x, (-0.02, out), z, 0.030, 0.0, swatch("cream"), across(SIGN, x, z))
    metre = wide / (SIGN[2] - SIGN[0])  # of a pixel

    def write(text: str, middle: float, up: float, high: float, ink: str) -> None:
        first, last = 9, 60  # the rows of a glyph's cell its ink stands in
        step = high * GLYPH_W / (last - first) * 0.86
        for k, letter in enumerate(text):
            cx = middle + (k - (len(text) - 1) / 2) * step
            a, b = GLYPHS.index(letter) * GLYPH_W + 1, GLYPH_TOP[ink]
            quad = [(cx + sx * step / 2, out + 0.004, up + sz * high / 2) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            trim = GLYPH_W * 0.07
            part.face(quad, [uv(a + (trim if q[0] < cx else GLYPH_W - 2 - trim), b + (first if q[2] > up else last)) for q in quad], (cx, 0, up))

    for side, (door, feet) in ((-1, left), (1, right)):
        write(str(door), side * (270 * metre), (135 - 67) * metre, 0.060, "black")
        write(f"{feet}'", side * (168 * metre), (135 - 147) * metre, 0.050, "cream")
    for px, pz in ((-0.30, 0.172), (0.30, 0.172), (-0.30, -0.172), (0.30, -0.172), (-0.434, -0.03), (0.434, -0.03)):
        screw(part, px, out, pz, 0.006)
    return part


def far(lamp_at, case_at, sign_at=None) -> Part:
    """The same station as a few flat faces, for where it is some pixels tall."""
    part, grey, collar = Part(), painted((0, 0, 0)), swatch("collar")

    def block(at, x, y, z, place) -> None:
        x, y, z = [(a[0] + o, a[1] + o) for a, o in zip((x, y, z), at)]
        slab(part, x, y, z, 1e-4, 0.0, place, steps=0)

    turned(part, (lamp_at[0], lamp_at[1] + LAMP_OUT), [(GLASS_R, lamp_at[2] + GLASS_Z[0]), (GLASS_R, lamp_at[2] + 0.06), (0.025, lamp_at[2] + GLASS_Z[1])], 6,
           lambda u, z: glass_place(u, z - lamp_at[2]))
    block(lamp_at, (-0.05, 0.05), (0.045, 0.155), (OUTLET_Z[0], GLASS_Z[0]), collar)
    block(case_at, CASE_X, (-0.12, 0.155), CASE_Z, grey)
    if sign_at is not None:
        block(sign_at, (-0.45, 0.45), (-0.02, 0.015), (-0.19, 0.19), swatch("cream"))
        block(sign_at, (-0.30, 0.30), (0.015, 0.03), (-0.07, 0.07), swatch("black"))
    return part


def check() -> None:
    for shape, most in ((lamp(), 1600), (case(), 1400)):
        assert 200 < shape.triangles < most, shape.triangles
    assert lamp().triangles + case().triangles + 340 <= 3000, "more than 3,000 triangles in one station"
    assert np.array(draw_glow())[np.array(draw_picture()).min(2) > 150].min() > 20, "white paint gives off no light: a cabinet away from the headlights is black"
    probe = Part()
    slab(probe, (0, 1), (0, 1), (0, 1), 0.2, 0.1)
    turned(probe, (5, 0), [(1, 0), (1, 1), (0.5, 1.4)], 12, (0, 0))
    for f in probe.faces:
        middle = np.array((0.5, -0.5, 0.5) if f[:, 0].max() < 3 else (5, 0, 0.3))
        assert area_normal(f) @ (f.mean(0) - middle) > 0, "a face looks into its own shape"
    print(f"lamp {lamp().triangles}, cabinet {case().triangles}, sign {exit_sign((51, 20), (52, 335)).triangles} triangles")


if __name__ == "__main__":
    check()
