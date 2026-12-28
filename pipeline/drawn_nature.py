"""Bark, leaves, ivy, formed concrete and stucco for the open air, drawn instead of photographed
(no photo textures ship). Photos were only looked at, for shapes and levels. Every image
repeats without a seam, and comes out the same each run.

  tools/lidar/.venv/bin/python pipeline/drawn_nature.py out.png     a sheet of them all, to look at
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "blender"))
import procedural_textures as pt  # noqa: E402

SS = 2  # leaves are drawn at twice the size, then reduced, for smooth edges


def _level(shade: np.ndarray, colour: np.ndarray) -> np.ndarray:
    """colour (linear, per pixel or one for all) times shade, with shade's mean brought to 1."""
    return np.asarray(colour) * (shade / shade.mean())[..., None]


def bark(kind: str, colour: tuple, size: int = 512, seed: int = 20) -> np.ndarray:
    """Linear RGB. pine: plates parted by dark cracks, each its own grey to red-brown. cypress: long
    fibrous ridges. eucalyptus: smooth and pale, with long shed patches (Wikipedia's articles on
    Pinus radiata, Hesperocyparis macrocarpa and Eucalyptus globulus describe the three)."""
    h = w = size
    c = np.asarray(colour, float)
    fine = pt.noise(h, w, (2.5, 0.8), seed) * 0.10 + pt.noise(h, w, (0.7, 0.7), seed + 1) * 0.05
    if kind == "pine":
        rng = np.random.default_rng(seed)
        n = 300
        at = rng.uniform(0, 1, (n, 2)) * (h / 3.2, w)  # plates about three times as tall as wide
        from scipy.spatial import cKDTree  # noqa: PLC0415
        yx = np.stack(np.mgrid[0:h, 0:w], -1).reshape(-1, 2).astype(float)
        yx += np.column_stack([(2.5 * pt.noise(h, w, (9, 9), seed + k) + 1.2 * pt.noise(h, w, (3, 3), seed + k + 2)).ravel() for k in (2, 3)])
        yx[:, 0] /= 3.2
        box = (h / 3.2, w)
        d, i = cKDTree(at, boxsize=box).query(yx % box, k=2, workers=-1)
        edge = np.clip((d[:, 1] - d[:, 0]) / 5, 0, 1).reshape(h, w)
        edge = np.clip(edge + 0.15 * pt.noise(h, w, (14, 14), seed + 6), 0, 1)  # some plates run together
        red = rng.uniform(0, 1, n)[i[:, 0]].reshape(h, w)
        shade = (0.38 + 0.62 * edge) * (1 + 2 * fine) * (0.85 + 0.3 * rng.uniform(0, 1, n)[i[:, 0]].reshape(h, w))
        hue = 1 + (red[..., None] - 0.5) * np.array([0.14, 0, -0.14])
        return _level(shade, c * hue)
    if kind == "cypress":
        ridges = np.abs(pt.noise(h, w, (60, 4.0), seed + 2)) + 0.5 * np.abs(pt.noise(h, w, (34, 2.2), seed + 3))
        return _level(np.clip(0.30 + 0.75 * np.tanh(1.4 * ridges), 0, 2) * (1 + fine), c)
    patches = np.tanh(3 * pt.noise(h, w, (46, 9), seed + 2))[..., None]  # shed strips: pale new bark, tan old
    streaks = 0.07 * pt.noise(h, w, (40, 2.0), seed + 4)
    return _level(1 + streaks + 0.4 * fine, c * (1 + patches * np.array([0.10, 0.13, 0.17])))


def formed_wall(colour: tuple, size: int = 1024, size_m: float = 3.0, seed: int = 30) -> np.ndarray:
    """Cast concrete with its form panels' joints, 1.5 m each way, and their tie holes."""
    px_m = size / size_m
    img = pt.concrete((size_m, size_m), px_m, np.asarray(colour, float), seed, patch=0.045, holes=140, streaks=0.05, grain=0.02)[:size, :size]
    big = Image.new("L", (size * SS, size * SS), 0)
    d = ImageDraw.Draw(big)
    panel, line = size * SS / 2, max(1, round(0.006 * px_m * SS))
    for k in range(2):
        at = (k + 0.5) * panel
        d.line([(at, 0), (at, size * SS)], fill=120, width=line)
        d.line([(0, at), (size * SS, at)], fill=150, width=line)
    r = 0.014 * px_m * SS
    for x in np.arange(0.25, 4) * panel / 2:
        for y in np.arange(0.5, 4) * panel / 2:
            d.ellipse((x - r, y - r, x + r, y + r), fill=130)
    return img * (1 - np.asarray(big.resize((size, size), Image.BOX), float)[..., None] / 255)


def stucco(colour: tuple, size: int = 1024, seed: int = 40) -> np.ndarray:
    """Sand-finished stucco: fine even grain with faint trowel patches and weathering."""
    px_m = size / 3.0
    shade = 1 + 0.045 * pt.mottle(size, size, px_m, seed) + 0.045 * pt.noise(size, size, (1.1, 1.1), seed + 5)
    shade -= 0.05 * np.clip(pt.noise(size, size, (0.5 * px_m, 0.03 * px_m), seed + 6), 0, 2)
    return _level(shade, colour)


def _leaf(kind: str, n: int = 14) -> np.ndarray:
    """A leaf's outline about its middle, 1 long, tip toward +x."""
    if kind == "oval":
        t = np.linspace(0, 1, n)
        half = 0.21 * np.sin(np.pi * t ** 0.85) ** 0.75
        return np.vstack([np.column_stack([t - 0.5, half]), np.column_stack([t - 0.5, -half])[::-1]])
    a = np.radians([0, 22, 48, 72, 108, 150, 180, 210, 252, 288, 312, 338])  # ivy: three lobes and a notched base
    r = np.array([0.56, 0.27, 0.47, 0.27, 0.36, 0.36, 0.16, 0.36, 0.36, 0.27, 0.47, 0.27])
    return np.column_stack([r * np.cos(a), r * np.sin(a)])


def _scatter(size: tuple[int, int], places: np.ndarray, length: np.ndarray, turn: np.ndarray, greens: np.ndarray, kind: str,
             wrap: bool) -> Image.Image:
    """RGBA: each leaf in two tones either side of its midrib, the later ones on top."""
    w, h = size
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    shape = _leaf(kind)
    half = len(shape) // 2
    for (x, y), long, a, g in zip(places, length, turn, greens):
        rot = np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
        pts = shape @ rot * long * SS + np.array([x, y]) * SS
        for dx in (-w * SS, 0, w * SS) if wrap else (0,):
            p = [tuple(v) for v in pts + (dx, 0)]
            if wrap and (max(v[0] for v in p) < 0 or min(v[0] for v in p) > w * SS):
                continue
            d.polygon(p, fill=(*(int(v) for v in g), 255))
            side = p[:half] if kind == "oval" else p[:7]
            d.polygon(side, fill=(*(int(min(255, v * 1.16)) for v in g), 255))
    return img.resize((w, h), Image.LANCZOS)


def twigs(size: int, rng: np.random.Generator, arms: int = 9) -> list[tuple[np.ndarray, np.ndarray]]:
    """The twigs of one card in pixels, (start, end) each: arms of uneven length out from the middle,
    each with side twigs. A card's outline follows them, so a crown never shows its cards as discs."""
    out = []
    middle = np.full(2, size / 2)
    for k in range(arms):
        turn = 2 * np.pi * (k + rng.uniform(-0.3, 0.3)) / arms
        ahead = np.array([np.cos(turn), np.sin(turn)])
        end = middle + ahead * size * rng.choice([0.24, 0.34, 0.44]) * rng.uniform(0.9, 1.05)
        out.append((middle, end))
        for share in rng.uniform(0.35, 0.95, 4):
            side = turn + rng.choice([-1, 1]) * rng.uniform(0.5, 0.9)
            start = middle + share * (end - middle)
            tip = start + np.array([np.cos(side), np.sin(side)]) * size * rng.uniform(0.08, 0.18)
            out.append((start, tip.clip(size * 0.05, size * 0.95)))
    return out


def spray(count: int, leaf: tuple[float, float], size: int = 512, seed: int = 7, spread: float = 0.02, arms: int = 9) -> Image.Image:
    """A card of oval leaves set along branching twigs; leaf is their length as a share of the card, spread how
    far they stray from their twig, also as a share of it."""
    rng = np.random.default_rng(seed)
    lines = twigs(size, rng, arms)
    lengths = np.array([np.hypot(*(b - a)) for a, b in lines])
    pick = rng.choice(len(lines), count, p=lengths / lengths.sum())
    a, b = (np.array([line[k] for line in lines])[pick] for k in (0, 1))
    along = rng.uniform(size=(count, 1))
    at = a + along * (b - a) + rng.normal(0, size * spread, (count, 2))
    turn = np.arctan2(*(b - a).T[::-1]) + rng.choice([-1, 1], count) * rng.uniform(0.2, 1.1, count)
    depth = np.linspace(0.5, 1.2, count)[:, None]  # the first drawn lie behind, in the others' shade
    # Twigs stand at different depths and catch the light at their tips, so a spray has lumps of light and shade in it.
    lump = rng.uniform(0.7, 1.2, (len(lines), 1))[pick] * (0.85 + 0.3 * along)
    greens = np.array([98, 112, 50]) * depth * lump * rng.uniform(0.86, 1.14, (count, 1)) * rng.uniform(0.94, 1.06, (count, 3))
    return _scatter((size, size), at, rng.uniform(*leaf, count) * size, turn, greens.clip(0, 255), "oval", False)


def ivy(size: tuple[int, int] = (1024, 512), size_m: tuple[float, float] = (6.0, 3.0), seed: int = 50) -> Image.Image:
    """RGBA: English ivy hanging over a wall, solid at the top and ragged at the bottom, where runners
    hang past the rest. It repeats along the wall."""
    w, h = size
    rng = np.random.default_rng(seed)
    px_m = w / size_m[0]
    edge = h * (0.80 + 0.055 * pt.noise(1, w, (1, 40), seed)[0] + 0.025 * pt.noise(1, w, (1, 9), seed + 1)[0])
    n = 13000
    at = np.column_stack([rng.uniform(0, w, n), rng.uniform(0, 1.02, n) * h])
    runner = rng.uniform(size=n) < 0.02
    at = at[at[:, 1] < np.interp(at[:, 0], np.arange(w), edge) + runner * rng.uniform(0, 0.12, n) * h]
    n = len(at)
    clumps = pt.noise(h, w, (16, 16), seed + 2)[at[:, 1].astype(int).clip(0, h - 1), at[:, 0].astype(int).clip(0, w - 1)]
    tone = np.linspace(0.45, 1.1, n) * (1 + 0.16 * clumps) * rng.uniform(0.8, 1.2, n)
    new = rng.uniform(size=n) < 0.05  # a few pale new leaves
    greens = np.where(new[:, None], (104, 128, 60), (58, 84, 52)) * tone[:, None]
    turn = -np.pi / 2 + rng.normal(0, 0.7, n)  # tips hang down
    leaves = _scatter(size, at, rng.uniform(0.07, 0.13, n) * px_m, turn, greens.clip(0, 255), "ivy", True)
    a = np.asarray(leaves).copy()
    inside = np.arange(h)[:, None] < edge[None, :] - 0.06 * h  # the gaps between leaves are deep shade, not holes
    gap = inside & (a[..., 3] < 128)
    a[gap] = (20, 30, 18, 255)
    a[..., 3] = np.where(a[..., 3] > 127, 255, 0)
    return Image.fromarray(a, "RGBA")


def luminance_detail(kind: str, size: int = 512, seed: int = 60) -> np.ndarray:
    """Light and shade for the aerial photo's close-up (mean 1): tussocks of grass, or patched paving."""
    if kind == "grass":
        d = 1 + 0.30 * pt.noise(size, size, (2.0, 2.0), seed) + 0.22 * pt.noise(size, size, (9, 9), seed + 1)
    else:
        d = 1 + 0.10 * pt.noise(size, size, (1.0, 1.0), seed + 2) + 0.10 * pt.noise(size, size, (22, 22), seed + 3)
    return np.clip(d, 0.2, 2.5) / np.clip(d, 0.2, 2.5).mean()


def check() -> None:
    for kind in ("pine", "cypress", "eucalyptus"):
        b = bark(kind, (0.12, 0.09, 0.06), 128)
        assert np.allclose(b.mean((0, 1)), (0.12, 0.09, 0.06), rtol=0.12), f"{kind} bark is off its colour"
    a = np.asarray(ivy((256, 128)))
    assert a[:50, :, 3].min() == 255 and 0.1 < (a[90:, :, 3] > 0).mean() < 0.95, "ivy: solid above, ragged below"
    cover = (np.asarray(spray(700, (0.045, 0.075)))[..., 3] > 127).mean()
    assert 0.2 < cover < 0.6, f"the shrub card is {cover:.0%} leaf"


if __name__ == "__main__":
    check()
    sheet = Image.new("RGB", (2048, 1024), (90, 120, 200))
    drawn = [formed_wall((0.47, 0.455, 0.392)), stucco((0.40, 0.385, 0.355)), bark("pine", (0.135, 0.10, 0.07)), bark("cypress", (0.105, 0.09, 0.07)),
             bark("eucalyptus", (0.31, 0.30, 0.27)), spray(700, (0.045, 0.075)), ivy()]
    for i, img in enumerate(drawn):
        if isinstance(img, np.ndarray):
            img = Image.fromarray((np.clip(img, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8))
        img = img.resize((512 * (1 + (i == 6)), 512), Image.LANCZOS).convert("RGBA")
        sheet.paste(img, ((i % 4) * 512, (i // 4) * 512), img)
    sheet.save(sys.argv[1] if len(sys.argv) > 1 else "drawn_nature.png")
