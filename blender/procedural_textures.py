"""Procedural textures for station surfaces: concrete, tile, the tactile strip and the door tile,
drawn from noise and measured layouts. No photo or film pixels go into them; photos and Cab Cam
frames are only looked at and measured.

This module holds the drawing tools. Each station's recipe is blender/proc_<key>.py: its Cab Cam
medians, the albedo of each material, the calibration GAIN, and the list of images to draw. Run in
plain Python 3 with numpy and Pillow (no Blender needed):
    python3 blender/procedural_textures.py 24th_mission
It writes data/stations/<key>/tex_proc/, which the station's builder reads in place of its photo
crops. The method and its limits are in docs/station-modelling.md, "Procedural surfaces".

Colours. Each surface's hue is the Cab Cam's at that station's stop: the median of a box on the
surface, made linear and scaled to a plausible albedo for the material (albedo()). GAIN then fits
each surface through the station's lighting and the simulator's grade to the same Cab Cam boxes,
and surfaces without a box of their own follow the nearest one that has (palette()).

Every texture tiles: the noise is filtered white noise in the frequency domain, which wraps, and
tile joints are drawn supersampled (SS) so their edges are antialiased.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))

IN = 0.0254
GREY = (128, 128, 128)  # a neutral hue for surfaces the Cab Cam can't show
SS = 3  # supersampling of joints, holes and domes


def linear(srgb: tuple[float, float, float]) -> np.ndarray:
    c = np.asarray(srgb, np.float64) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def albedo(cabcam_srgb: tuple[float, float, float], luminance: float) -> np.ndarray:
    """The Cab Cam median's hue at the given luminance (linear)."""
    c = linear(cabcam_srgb)
    return c / (c @ (0.2126, 0.7152, 0.0722)) * luminance


def toned(lin: np.ndarray, hue: tuple[float, float, float], keep: float) -> np.ndarray:
    """A linear image in one hue: each pixel keeps its luminance and `keep` (0 to 1) of how far its own hue strays
    from the image's mean, so stones still differ a little but none reads pink or green."""
    lum = np.maximum(0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2], 1e-5)[..., None]
    own = lin / lum
    h = np.asarray(hue, np.float64)
    return np.clip(lum * h / (h @ (0.2126, 0.7152, 0.0722)) * (own / own.reshape(-1, 3).mean(0)) ** keep, 0, 1)


def palette(cc: dict, albedos: dict, gains: dict, follow: dict) -> dict[str, np.ndarray]:
    """Linear colour of each surface: albedos maps a surface to (Cab Cam box, luminance); a surface
    with its own entry in gains takes that gain per channel, one that follows another (follow)
    takes only the brightness of that one's gain."""
    out = {}
    for surface, (box, lum) in albedos.items():
        g = np.asarray(gains.get(follow.get(surface, surface), (1.0, 1.0, 1.0)))
        if surface in follow:
            g = np.full(3, float(g @ (0.2126, 0.7152, 0.0722)))
        out[surface] = albedo(cc.get(box, GREY), lum) * g
    return out


def save(lin: np.ndarray, path: Path, quality: int = 90) -> None:
    c = np.clip(lin, 0, 1)
    srgb = np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((srgb * 255 + 0.5).astype(np.uint8)).save(path, quality=quality)


def noise(h: int, w: int, sigma: tuple[float, float], seed: int) -> np.ndarray:
    """Smooth tileable noise with unit spread: white noise low-passed by a Gaussian of sigma
    (rows, columns) pixels, in the frequency domain so it wraps."""
    f = np.fft.rfft2(np.random.default_rng(seed).standard_normal((h, w)))
    ky, kx = np.fft.fftfreq(h)[:, None], np.fft.rfftfreq(w)[None, :]
    f *= np.exp(-2 * np.pi ** 2 * ((sigma[0] * ky) ** 2 + (sigma[1] * kx) ** 2))
    f[0, 0] = 0  # zero mean: with sigma near the image size the DC term outlived the rest and set the level
    n = np.fft.irfft2(f, (h, w))
    return n / (n.std() + 1e-12)


def mottle(h: int, w: int, px_m: float, seed: int, scales_m=(0.5, 0.12, 0.025)) -> np.ndarray:
    """Patchy variation at a few sizes, unit spread."""
    n = sum(noise(h, w, (s * px_m, s * px_m), seed + i) / (i + 1) for i, s in enumerate(scales_m))
    return n / n.std()


def bug_holes(h: int, w: int, px_m: float, per_m2: float, seed: int) -> np.ndarray:
    """Coverage (0..1) of the small air voids in formed concrete, 1.5 to 6 mm across."""
    rng = np.random.default_rng(seed)
    n = int(per_m2 * h * w / px_m ** 2)
    W, H = w * SS, h * SS
    big = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(big)
    for x, y, r in zip(rng.uniform(0, W, n), rng.uniform(0, H, n), rng.uniform(0.00075, 0.003, n) * px_m * SS):
        for dx in (-W, 0, W):
            for dy in (-H, 0, H):
                d.ellipse((x + dx - r, y + dy - r * 0.8, x + dx + r, y + dy + r * 0.8), fill=255)
    return np.asarray(big.resize((w, h), Image.BOX), np.float32) / 255


def concrete(size_m: tuple[float, float], px_m: float, colour: np.ndarray, seed: int, patch: float = 0.07,
             holes: float = 250, streaks: float = 0.0, grain: float = 0.025) -> np.ndarray:
    """Cast concrete: patchy shade, fine grain, bug holes, and (streaks > 0) darker runs down the face."""
    w, h = round(size_m[0] * px_m), round(size_m[1] * px_m)
    rng = np.random.default_rng(seed)
    shade = 1 + patch * mottle(h, w, px_m, seed) + grain * rng.standard_normal((h, w))
    if streaks:  # long upright runs, fading out at random: water and dirt down the wall
        runs = np.clip(noise(h, w, (0.6 * px_m, 0.015 * px_m), seed + 7), 0, 2) / 2
        shade -= streaks * runs * np.clip(0.5 + 0.5 * noise(h, w, (0.3 * px_m, 0.3 * px_m), seed + 8), 0, 1)
    shade *= 1 - 0.35 * bug_holes(h, w, px_m, holes, seed + 9)
    # shade only, no per-channel noise: the Cab Cam's concrete barely changes hue across a face
    # (G/R spread 0.006 on the West Oakland deck), and the grade turned 1.5 % tint noise into green
    # and pink patches that read as olive or mould
    return colour * shade[..., None]


def tiles(grid: tuple[int, int], tile_m: tuple[float, float], px_m: float, colour: np.ndarray, joint: np.ndarray,
          joint_m: float, bond: float, spread: float, seed: int, dirt: float = 0.05) -> np.ndarray:
    """A grid of cols x rows tiles of tile_m (along the image's width, height): each tile its own
    shade, joints joint_m wide, every other row moved by `bond` of a tile, dirt in patches."""
    cols, rows = grid
    w, h = round(cols * tile_m[0] * px_m), round(rows * tile_m[1] * px_m)
    rng = np.random.default_rng(seed)
    y, x = (np.mgrid[0:h * SS, 0:w * SS] + 0.5) / (SS * px_m)
    row = np.floor(y / tile_m[1]).astype(int)
    xs = (x - (row % 2) * bond * tile_m[0]) % (cols * tile_m[0])
    col = np.floor(xs / tile_m[0]).astype(int) % cols
    fx, fy = xs / tile_m[0] % 1, y / tile_m[1] % 1
    in_joint = (np.minimum(fx, 1 - fx) * tile_m[0] < joint_m / 2) | (np.minimum(fy, 1 - fy) * tile_m[1] < joint_m / 2)
    shade = rng.normal(1.0, spread, (rows, cols))[row % rows, col]
    big = np.where(in_joint[..., None], joint, colour * shade[..., None])
    img = big.reshape(h, SS, w, SS, 3).mean((1, 3))
    grime = 1 - dirt * np.clip(mottle(h, w, px_m, seed + 1), -1, 3)
    return img * (grime * (1 + 0.02 * rng.standard_normal((h, w))))[..., None]


def stones(size_m: tuple[float, float], px_m: float, colours: list[np.ndarray], cols: int, course_m: tuple[float, float],
           joint_m: float, seed: int, relief: float = 0.25, jitter: float = 0.0) -> np.ndarray:
    """Rough cleft stone laid in blocks: `cols` columns across the image (jitter moves the inner
    column edges by up to that share of a column; 0 keeps them on a pilaster grid), each stacked
    with blocks course_m high (min, max) that wrap top to bottom. Each block takes one of
    `colours` with its own shade. The face is rough and lumpy, as cleft slate is; the block edges
    are darker and the joints dark."""
    w, h = round(size_m[0] * px_m), round(size_m[1] * px_m)
    rng = np.random.default_rng(seed)
    edges = np.linspace(0, 1, cols + 1)
    edges[1:-1] += rng.uniform(-jitter, jitter, cols - 1) / cols
    edges = np.round(edges * w).astype(int)
    out, mask, edge = np.zeros((h, w, 3)), np.zeros((h, w)), np.zeros((h, w))
    jp = max(1, round(joint_m * px_m))
    for c0, c1 in zip(edges, edges[1:]):
        n = max(1, round(size_m[1] / np.mean(course_m)))
        heights = rng.uniform(*course_m, n)
        bounds = np.round(np.r_[0, np.cumsum(heights) / heights.sum()] * h).astype(int)
        shift = int(rng.integers(0, h))
        col, jm = np.zeros((h, c1 - c0, 3)), np.zeros((h, c1 - c0))
        dist = np.full((h, c1 - c0), 1e9)  # pixels to the nearest block edge
        x = np.arange(c1 - c0)
        for y0, y1 in zip(bounds, bounds[1:]):
            col[y0:y1] = colours[rng.integers(len(colours))] * rng.normal(1.0, 0.12) * (1 + 0.04 * rng.standard_normal(3))
            jm[y0:y0 + jp] = 1
            y = np.arange(y0, y1)[:, None]
            dist[y0:y1] = np.minimum(np.minimum(y - y0, y1 - 1 - y), np.minimum(x, c1 - c0 - 1 - x)[None, :])
        out[:, c0:c1], mask[:, c0:c1], edge[:, c0:c1] = np.roll(col, shift, 0), np.roll(jm, shift, 0), np.roll(dist, shift, 0)
        mask[:, c0:c0 + jp] = 1
    # cleft face: lumps 1 to 4 cm across lit from below (the uplights at its foot), patches of
    # lighter and darker stone, and a few dark fissures
    hgt = noise(h, w, (0.035 * px_m,) * 2, seed + 1) + 0.4 * noise(h, w, (0.012 * px_m,) * 2, seed + 2)
    lit = 1 + relief * (np.roll(hgt, -1, 0) - np.roll(hgt, 1, 0)) / 2 * (0.035 * px_m)
    lit *= 1 + 0.2 * np.clip(mottle(h, w, px_m, seed + 4, (0.15, 0.05)), -2, 2)
    fissure = np.exp(-np.abs(noise(h, w, (0.08 * px_m,) * 2, seed + 5)) * 7) * (noise(h, w, (0.2 * px_m,) * 2, seed + 6) > 1.0)
    lit *= 1 - 0.6 * fissure
    rough = 1 - 0.35 * np.exp(-edge / (0.02 * px_m))  # broken arrises
    stain = 1 - 0.12 * np.clip(mottle(h, w, px_m, seed + 3, (0.3, 0.08)), -1, 2)
    img = out * np.clip(lit * rough * stain, 0.2, 2)[..., None]
    return img * (1 - 0.85 * mask)[..., None]


def board_formed(size_m: tuple[float, float], px_m: float, colour: np.ndarray, plank_m: float, seed: int,
                 vary: float = 0.05) -> np.ndarray:
    """Concrete cast against upright boards plank_m wide: each board's imprint a slightly
    different shade (by about `vary`), a fine ridge at each board edge, and the cast's patches and bug holes."""
    img = concrete(size_m, px_m, colour, seed, patch=0.08, holes=120, grain=0.02)
    w = img.shape[1]
    n = max(1, round(size_m[0] / plank_m))
    x = (np.arange(w) + 0.5) / w * n
    board = np.random.default_rng(seed + 1).normal(1.0, vary, n)[np.floor(x).astype(int) % n]
    ridge = 1 - 0.25 * np.exp(-((np.minimum(x % 1, 1 - x % 1) * plank_m * px_m) ** 2) / 2)
    return img * (board * ridge)[None, :, None]


def crushed_stone(size_m: tuple[float, float], px_m: float, colour: np.ndarray, seed: int, stone_m: float = 0.045,
                  fines: float = 0.35, tone: float = 0.22) -> np.ndarray:
    """Track ballast seen from above: angular stones about stone_m across, each one facet tilted its own
    way to the light, with dark gaps between and smaller stones down in them. fines is how far the
    small stones and dust fill the gaps (old, dirty ballast is fuller), tone the spread between stones."""
    from scipy.spatial import cKDTree  # noqa: PLC0415  (only the trackbed needs scipy)
    w, h = round(size_m[0] * px_m), round(size_m[1] * px_m)
    yx = np.stack(np.mgrid[0:h, 0:w], axis=-1).reshape(-1, 2) / px_m + 0.5 / px_m
    warp = np.column_stack([noise(h, w, (0.006 * px_m,) * 2, seed + k).ravel() for k in (1, 2)]) * 0.0022  # chipped edges
    light = np.array([-0.5, -0.45, 0.74])

    def layer(size: float, k: int) -> tuple[np.ndarray, np.ndarray]:
        """(shade, height 0 at the gaps to 1) of one layer of stones."""
        rng = np.random.default_rng(seed + 10 * k)
        n = round(size_m[0] * size_m[1] / size ** 2)
        at = rng.uniform(0, 1, (n, 2)) * (size_m[1], size_m[0])
        d, i = cKDTree(at, boxsize=(size_m[1], size_m[0])).query((yx + warp) % (size_m[1], size_m[0]), k=2, workers=-1)
        near = i[:, 0]
        edge = np.clip((d[:, 1] - d[:, 0]) / (0.55 * size), 0, 1)
        tilt = rng.normal(0, 0.45, (n, 2))
        off = (yx - at[near] + np.array([size_m[1], size_m[0]]) / 2) % (size_m[1], size_m[0]) - np.array([size_m[1], size_m[0]]) / 2
        normal = np.column_stack([tilt[near] + off / size * 0.22, np.ones(len(near))])
        normal /= np.linalg.norm(normal, axis=1, keepdims=True)
        lit = np.clip(normal @ light, 0.15, 1) / light[2]
        return lit * (1 + tone * rng.standard_normal(n))[near].clip(0.45, 1.9), edge

    top, rise = layer(stone_m, 1)
    under, low = layer(stone_m * 0.4, 2)
    cover = np.clip((rise - 0.14) / 0.1, 0, 1)
    shade = cover * top * (0.55 + 0.45 * np.clip(rise * 2.2, 0, 1)) + (1 - cover) * under * (0.25 + 0.75 * fines) * np.clip(0.4 + low, 0, 1)
    grain = 0.10 * noise(h, w, (0.7, 0.7), seed + 3) + 0.09 * noise(h, w, (0.003 * px_m,) * 2, seed + 4)  # the rock's own speckle
    shade = shade.reshape(h, w) * (1 + grain) * (1 + 0.06 * mottle(h, w, px_m, seed + 5))
    dust = (1 - cover.reshape(h, w))[..., None] * np.array([0.0, 0.10, 0.22])  # brown fines between the stones
    out = colour * (shade / shade.mean())[..., None] * (1 - dust)
    return out * (colour.mean() / out.mean())


def granite(size_m: tuple[float, float], px_m: float, colour: np.ndarray, seed: int) -> np.ndarray:
    """Pale granite: a light ground speckled with dark mica and grey quartz grains, 1 to 4 mm."""
    w, h = round(size_m[0] * px_m), round(size_m[1] * px_m)
    rng = np.random.default_rng(seed)
    dark = np.clip(noise(h, w, (0.0012 * px_m,) * 2, seed) - 1.6, 0, 1) * 2.5
    grey = np.clip(noise(h, w, (0.002 * px_m,) * 2, seed + 1) - 0.8, 0, 1)
    shade = (1 - 0.75 * np.clip(dark, 0, 1)) * (1 - 0.18 * grey) * (1 + 0.03 * rng.standard_normal((h, w)))
    return colour * shade[..., None]


def marble(grid: tuple[int, int], tile_m: tuple[float, float], px_m: float, colour: np.ndarray, joint: np.ndarray,
           seed: int) -> np.ndarray:
    """Pale marble slabs: tiles() with faint grey veins wandering across each slab."""
    img = tiles(grid, tile_m, px_m, colour, joint, 0.003, 0.0, 0.03, seed, dirt=0.03)
    h, w = img.shape[:2]
    vein = np.exp(-np.abs(noise(h, w, (0.15 * px_m, 0.15 * px_m), seed + 5)) * 12)
    return img * (1 - 0.18 * vein)[..., None]


def tactile(px_m: float, colour: np.ndarray, seed: int) -> np.ndarray:
    """[SRC] three 24 in tiles of truncated domes in line, 2.12 in apart (measured), 0.9 in across
    at the base and half that on top (ADA 705.1), lit from above the platform: the top of each dome
    is lighter, its far flank darker, and a thin joint between tiles."""
    tile = 24 * IN
    w, h = round(3 * tile * px_m), round(tile * px_m)
    y, x = (np.mgrid[0:h * SS, 0:w * SS] + 0.5) / (SS * px_m)
    pitch, base, top = 2.12 * IN, 0.45 * IN, 0.225 * IN
    dx, dy = (x % tile) % pitch - pitch / 2, y % pitch - pitch / 2
    r = np.hypot(dx, dy)
    shade = np.ones_like(r)
    flank = (r < base) & (r >= top)
    shade[flank] = 1 + 0.35 * (-dy[flank] / r[flank])
    shade[r < top] = 1.18
    joint = np.minimum(x % tile, tile - x % tile) < 0.002
    shade[joint] = 0.55
    img = (colour * shade[..., None]).reshape(h, SS, w, SS, 3).mean((1, 3))
    return img * (1 - 0.06 * np.clip(mottle(h, w, px_m, seed), -1, 3))[..., None]


def door_tile(px_m: float, colour: np.ndarray, seed: int, length_m: float = 1.07) -> np.ndarray:
    """The dark tile at each door, length_m along the edge: raised bars along the track, 1.56 in
    apart along it and 0.9 in apart across it (measured), each bar lit on its upper edge."""
    w, h = round(length_m * px_m), round(24 * IN * px_m)
    y, x = (np.mgrid[0:h * SS, 0:w * SS] + 0.5) / (SS * px_m)
    along, across = 1.56 * IN, 0.9 * IN
    fx, fy = x % along / along, y % across / across
    bar = (np.abs(fx - 0.5) < 0.38) & (np.abs(fy - 0.5) < 0.22)
    shade = np.where(bar, np.where(fy < 0.4, 1.8, 1.3), 1.0)
    img = (colour * shade[..., None]).reshape(h, SS, w, SS, 3).mean((1, 3))
    return img * (1 - 0.08 * np.clip(mottle(h, w, px_m, seed), -1, 3))[..., None]


def check() -> None:
    """The noise wraps, tile rows line up with the repeat, and colours keep their luminance."""
    n = noise(64, 96, (6, 6), 0)
    assert abs(n.std() - 1) < 1e-6 and np.abs(n[0] - n[-1]).mean() < np.abs(n[0] - n[32]).mean()
    assert abs(noise(64, 64, (60, 60), 1).mean()) < 1e-9, "noise must have zero mean, or it shifts a texture's level"
    t = tiles((2, 2), (0.15, 0.15), 200, np.ones(3) * 0.5, np.zeros(3), 0.01, 0.0, 0.0, 0, dirt=0.0)
    assert t.shape == (60, 60, 3) and t[1, 30].mean() < 0.1 < 0.4 < t[15, 15].mean()
    assert abs(albedo((152, 121, 97), 0.22) @ (0.2126, 0.7152, 0.0722) - 0.22) < 1e-9
    p = palette({"a": (200, 100, 50)}, {"a": ("a", 0.3), "b": ("x", 0.2)}, {"a": (2.0, 1.0, 1.0)}, {"b": "a"})
    assert np.allclose(p["a"], albedo((200, 100, 50), 0.3) * (2, 1, 1)) and np.ptp(p["b"]) < 1e-12
    c = concrete((0.5, 0.5), 64, np.array([0.3, 0.2, 0.1]), 0, streaks=0.2)
    assert np.allclose(c[..., 1] / c[..., 0], 2 / 3), "concrete must keep its colour's hue"
    s = crushed_stone((0.5, 0.5), 256, np.array([0.2, 0.2, 0.2]), 0)
    assert abs(s.mean() - 0.2) < 1e-6 and s.std() > 0.04, "stones keep the level asked for and show their gaps"
    assert np.abs(s[0] - s[-1]).mean() < 0.7 * np.abs(s[0] - s[64]).mean(), "and wrap"


def write(out: Path, images: dict[str, np.ndarray]) -> dict[str, tuple[int, int]]:
    """Save each image as out/<name>.jpg; returns their sizes in pixels."""
    for name, img in images.items():
        save(img, out / f"{name}.jpg")
    return {k: v.shape[1::-1] for k, v in images.items()}


if __name__ == "__main__":
    check()
    key = sys.argv[1] if len(sys.argv) > 1 else "24th_mission"
    recipe = importlib.import_module(f"proc_{key}")
    print("[procedural textures]", recipe.OUT, write(recipe.OUT, recipe.images()))
