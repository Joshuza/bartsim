"""The round medallions on Civic Center's far wall, drawn from measured shapes: a bearded bronze head on broken stone, and the
United Nations' emblem inside grey rings. No photo pixels go into them.

[PHOTO] "Civic Center detail00 BART.jpg" (Celeste Hutchins, 2006) and "Civic Center UN Plaza BART 2022.jpg", Wikimedia Commons, and
the platform video UKNuRf10YCY at 29.5 s: the order head, emblem, head, the colours, and each figure's size in its disc.

Look at them without Blender: python3 blender/civic_center_medallions.py out.png
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procedural_textures as P  # noqa: E402

PX = 640  # of one disc
BRONZE = (112, 97, 48)  # sRGB [PHOTO 2006], the warm light divided out
RING, FACE, LINE = (150, 153, 156), (78, 80, 84), (196, 198, 200)  # the emblem's grey rings, its dark middle and its pale lines
SOFT = 4  # the emblem is drawn this many times larger and brought down, for smooth lines


def grid() -> tuple[np.ndarray, np.ndarray]:
    """x to the right and y down, each -1 to 1 across the disc."""
    v = (np.arange(PX) + 0.5) / PX * 2 - 1
    return np.meshgrid(v, v)


def bump(x: np.ndarray, y: np.ndarray, at: tuple[float, float], size: tuple[float, float], high: float, sharp: float = 2.0, turn: float = 0.0) -> np.ndarray:
    """A smooth mound (or a hollow, for a negative height) on an ellipse."""
    c, s = np.cos(turn), np.sin(turn)
    dx, dy = x - at[0], y - at[1]
    r = np.hypot((c * dx + s * dy) / size[0], (c * dy - s * dx) / size[1])
    return high * np.exp(-(r ** sharp))


def curls(seed: int) -> np.ndarray:
    """Locks of hair and beard: rounded ridges that wander, about a tenth of the head across, with finer strands on them."""
    ridge = lambda size, k: 1 - 2.2 * np.abs(P.noise(PX, PX, size, seed + k))  # noqa: E731
    return 0.75 * np.clip(ridge((20, 13), 0), -1, 1) + 0.25 * np.clip(ridge((8, 5), 1), -1, 1)


def broken_stone(x: np.ndarray, y: np.ndarray, seed: int) -> np.ndarray:
    """The rough blocks the head stands on: courses of unequal stones, chipped and out of line."""
    h, row, top = np.zeros((PX, PX)), 0, -1.1
    rng = np.random.default_rng(seed)
    x, y = x + 0.03 * P.noise(PX, PX, (25, 25), seed + 1), y + 0.03 * P.noise(PX, PX, (25, 25), seed + 2)
    while top < 1.1:
        deep, left = rng.uniform(0.14, 0.26), -1.2 + rng.uniform(0, 0.2)
        while left < 1.2:
            wide = rng.uniform(0.16, 0.42)
            edge = np.minimum(np.minimum(x - left, left + wide - x), np.minimum(y - top, top + deep - y))
            h = np.where(edge > 0, rng.uniform(-0.02, 0.04) + 0.05 * np.clip(edge / 0.03, 0, 1), h)
            left += wide
        top, row = top + deep, row + 1
    return h + 0.02 * P.noise(PX, PX, (14, 14), seed + 3)


def head(seed: int) -> np.ndarray:
    """A bearded head in relief on broken stone, lit from above, in linear light."""
    x, y = grid()
    stone = 0.45 * broken_stone(x, y, seed + 40)
    x, y = 0.80 * x + 0.012 * P.noise(PX, PX, (60, 60), seed + 9), 0.80 * y + 0.03  # the head fills most of the disc
    rough = 0.05 * P.noise(PX, PX, (22, 22), seed + 8)
    solid = lambda at, size: np.clip((1 - np.hypot((x - at[0]) / size[0], (y - at[1]) / size[1]) + rough) * 5, 0, 1)  # noqa: E731
    skull = np.maximum(solid((0, -0.20), (0.62, 0.66)), solid((0, 0.42), (0.50, 0.55)))  # hair and beard
    face = np.clip((1 - np.hypot(x / 0.34, (y + 0.10) / 0.44)) * 4, 0, 1)
    beard = np.clip((y - 0.17) * 9, 0, 1) * np.clip((1 - np.hypot(x / 0.40, (y - 0.42) / 0.52)) * 5, 0, 1)
    bare = face * (1 - beard)  # skin, with neither hair nor beard over it
    h = stone * (1 - skull) + 0.30 * skull + 0.10 * bare + 0.075 * skull * (1 - bare) * curls(seed + 20)
    skin = bump(x, y, (0, -0.03), (0.055, 0.19), 0.17) + bump(x, y, (0, 0.11), (0.085, 0.045), 0.10)  # nose
    skin += bump(x, y, (0, -0.33), (0.25, 0.10), 0.05)  # forehead
    for side in (-1, 1):
        skin += bump(x, y, (side * 0.150, -0.185), (0.135, 0.042), 0.14, 2, side * 0.16)  # brow
        skin += bump(x, y, (side * 0.140, -0.095), (0.085, 0.045), -0.13)  # eye socket
        skin += bump(x, y, (side * 0.140, -0.090), (0.045, 0.020), 0.07)  # eye
        skin += bump(x, y, (side * 0.205, 0.045), (0.075, 0.10), 0.07)  # cheek
        skin += bump(x, y, (side * 0.105, 0.205), (0.130, 0.036), 0.12, 2, side * 0.50)  # moustache
    skin += bump(x, y, (0, 0.275), (0.080, 0.022), -0.13) + bump(x, y, (0, 0.32), (0.070, 0.026), 0.07)  # mouth
    h += skin * skull
    dy, dx = np.gradient(h, 2 / PX)
    light = (0.62 - 0.40 * dy - 0.25 * dx) / np.sqrt(1 + dx ** 2 + dy ** 2)
    wide = lambda size: np.asarray(Image.fromarray(h.astype(np.float32)).resize((size, size), Image.BOX).resize((PX, PX), Image.BICUBIC))  # noqa: E731
    shade = light * 1.25 + 1.6 * (h - wide(24)) + 0.8 * (h - wide(8))  # hollows darken, what stands out catches the light
    shade = np.clip(shade, 0.12, 1.8) * (1 + 0.07 * P.noise(PX, PX, (3, 3), seed + 30) + 0.10 * P.noise(PX, PX, (50, 30), seed + 31))
    return np.clip(P.linear(BRONZE) * shade[..., None], 0, 1)


def emblem() -> np.ndarray:
    """The UN emblem's globe seen from over the pole between two olive branches, on a dark face in two grey rings, in linear light."""
    n = PX * SOFT
    img = Image.new("RGB", (n, n), RING)
    d = ImageDraw.Draw(img)
    at = lambda r, a: (n / 2 * (1 + r * np.cos(a)), n / 2 * (1 + r * np.sin(a)))  # noqa: E731
    disc = lambda r, **look: d.ellipse([n / 2 * (1 - r), n / 2 * (1 - r), n / 2 * (1 + r), n / 2 * (1 + r)], **look)  # noqa: E731
    thin = n // 260
    for r in (0.90, 0.81, 0.72):  # rings of small capitals, too small to read from a train: a row of short strokes
        for k in range(int(r * 150)):
            a = 2 * np.pi * k / int(r * 150)
            if k % 7:
                d.line([at(r - 0.018, a), at(r + 0.018, a)], fill=LINE, width=thin)
    disc(0.60, fill=FACE)
    globe = 0.36
    land = [((0.02, -0.16), (0.16, 0.09)), ((0.15, 0.02), (0.08, 0.15)), ((-0.17, -0.04), (0.08, 0.13)), ((-0.10, 0.20), (0.07, 0.09)),
            ((0.10, 0.23), (0.06, 0.06)), ((0.24, -0.12), (0.05, 0.06))]
    for (a, b), (w, h) in land:
        ring = []
        for k in range(26):
            t, wob = 2 * np.pi * k / 26, 1 + 0.28 * np.sin(5 * k + 40 * a) * np.cos(3 * k + 30 * b)
            ring.append((n / 2 * (1 + a + w * wob * np.cos(t)), n / 2 * (1 + b + h * wob * np.sin(t))))
        d.polygon(ring, fill=LINE)
    for r in (0.09, 0.18, 0.27, globe):
        disc(r, outline=LINE, width=int(thin * 1.4))
    for k in range(8):
        d.line([at(0.09, k * np.pi / 4), at(globe, k * np.pi / 4)], fill=LINE, width=thin)
    for side in (-1, 1):  # the branches: leaves in pairs along an arc from the bottom, round and up
        for k in range(9):
            a = np.pi / 2 - side * (0.22 + k * 0.235)
            for out, lean in ((0.455, 0.55), (0.515, -0.55)):
                x, y = at(out, a)
                way, long, wide = a - side * np.pi / 2 + lean * 0.8, n * 0.036, n * 0.011
                u, v = np.array([np.cos(way), np.sin(way)]), np.array([-np.sin(way), np.cos(way)])
                p = np.array([x, y])
                d.polygon([tuple(p - u * long), tuple(p + v * wide), tuple(p + u * long), tuple(p - v * wide)], fill=LINE)
    small = np.asarray(img.resize((PX, PX), Image.LANCZOS), np.float64)
    return P.linear(small) * (1 + 0.03 * P.noise(PX, PX, (40, 40), 5))[..., None]


def sheet() -> np.ndarray:
    """Both heads and the emblem side by side: head, emblem, head."""
    return np.clip(np.concatenate([head(3), emblem(), head(11)], 1), 0, 1)


if __name__ == "__main__":
    P.save(sheet(), Path(sys.argv[1]))
