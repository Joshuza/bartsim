"""Procedural surfaces for South San Francisco station. Run `python3
blender/procedural_textures.py south_san_francisco`; build_station_south_san_francisco.py reads
data/stations/south_san_francisco/tex_proc/.

[CABCAM] BART's 2025 Red Line ride (yYVpPqd66FA) stopped at 74.5 to 76.5 s. [PHOTO] Commons, 2018 to 2026,
data/reference/stations/south_san_francisco. The walls are folded metal in one grey. The wall pictures are drawn here from simple shapes in the
colours of the real tile pictures; they copy no artwork.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procedural_textures as P  # noqa: E402
import station_map_drawn  # noqa: E402

FT = 0.3048
OUT = Path(__file__).resolve().parent.parent / "data" / "stations" / "south_san_francisco" / "tex_proc"
PANEL_M = 4 * FT  # [CABCAM] the red panels' joints, 1.15 to 1.34 m measured at 75.2 s
BAY_M = 36 * FT  # [CABCAM] one truss to the next; see south_san_francisco_walls.py
TRUSS_S = -7993.75  # [CABCAM] a truss; the floor's grey line runs under it
FLOOR_M = 3.21  # from the island's middle to its yellow strip
STRIP_M, LINE_M = 0.45, 1.0 * FT  # [PHOTO] the grey tiles beside the yellow strip; the lines across
PICTURES = ("boards", "house", "hills", "wharf", "grove", "night")


def grooves(size_m: tuple[float, float], px_m: float, colour: np.ndarray, pitch_m: float, seed: int) -> np.ndarray:
    """Metal with a dark groove every pitch_m, upright in the picture."""
    img = P.concrete(size_m, px_m, colour, seed, patch=0.04, holes=0, grain=0.01)
    x = (np.arange(img.shape[1]) + 0.5) / px_m % pitch_m / pitch_m
    return img * np.where(x < 0.3, 0.35, 1.0)[None, :, None]


def folded(seed: int) -> np.ndarray:
    """Four upright ribs of folded metal, mid grey [PHOTO] June 2018, 0.64 as bright as the floor [CABCAM] 75.2 s: half raised, half set back and a little darker, with the folds' sides as thin dark lines."""
    img = P.concrete((4 * FT, 2.0), 210, P.albedo((176, 171, 169), 0.31), seed, patch=0.05, holes=0, streaks=0.12, grain=0.012)
    x = (np.arange(img.shape[1]) + 0.5) / img.shape[1] * 4 % 1.0
    return img * np.select([x < 0.07, x < 0.5, x < 0.55], [0.22, 1.0, 0.45], 0.78)[None, :, None]


def grid(size_m: float, px_m: float, colour: np.ndarray, pane_m: tuple[float, float], bar_m: float, bar: np.ndarray, seed: int) -> np.ndarray:
    """Flat panes pane_m wide and high with bars bar_m thick between them."""
    img = P.concrete((size_m, size_m), px_m, colour, seed, patch=0.05, holes=0, grain=0.01)
    at = (np.arange(img.shape[0]) + 0.5) / px_m
    across, up = at % pane_m[0] < bar_m, at % pane_m[1] < bar_m
    return np.where((across[None, :] | up[:, None])[:, :, None], bar, img)


def floor() -> np.ndarray:
    """One bay of the island's half: along the track to the right, the yellow strip's side on top. [PHOTO] warm grey slabs, a
    grey line under each truss and two brick red ones 6 ft apart in the middle between, and grey tiles beside the yellow strip."""
    px = 160.0
    img = P.concrete((BAY_M, FLOOR_M), px, P.albedo((164, 158, 152), 0.25), 84, patch=0.10, holes=20, grain=0.03)
    h, w = img.shape[:2]
    along = ((np.arange(w) + 0.5) / px - TRUSS_S) % BAY_M
    down = (np.arange(h) + 0.5) / px
    grey, brick = P.albedo((112, 108, 104), 0.11), P.albedo((160, 137, 125), 0.21)  # [CABCAM] 75.2 s: the red lines hardly differ from the slabs
    shade = img.mean(axis=2, keepdims=True) / img.mean()
    for at, colour in ((0.0, grey), (15 * FT, brick), (21 * FT, brick)):
        near = np.abs((along - at + BAY_M / 2) % BAY_M - BAY_M / 2) < LINE_M / 2
        img[:, near] = (colour * shade)[:, near]
        joint = np.abs(np.abs((along - at + BAY_M / 2) % BAY_M - BAY_M / 2) - LINE_M / 2) < 0.006
        img[:, joint] *= 0.5
        img[np.ix_(down % LINE_M < 0.008, near)] *= 0.6  # the tiles of the line
    edge = down < STRIP_M
    img[edge] = (P.albedo((138, 134, 130), 0.18) * shade)[edge]
    img[np.ix_(edge, along % (2 * FT) < 0.008)] *= 0.6
    for y in (STRIP_M, (STRIP_M + FLOOR_M) / 2, FLOOR_M):  # joints along the platform
        img[np.abs(down - y) < 0.006] *= 0.5
    return img


def lobby_floor() -> np.ndarray:
    """[PHOTO] "Fare lobby ... June 2018": smooth grey slabs 4.6 m wide between 0.8 m bands of dark slate tiles, both ways."""
    size, band, px = 5.4, 0.8, 180.0
    img = P.concrete((size, size), px, P.albedo((122, 122, 112), 0.17), 92, patch=0.16, holes=0, grain=0.015)
    slate = P.concrete((size, size), px, P.albedo((84, 86, 86), 0.075), 93, patch=0.10, holes=0, grain=0.03)
    at = (np.arange(img.shape[0]) + 0.5) / px
    in_band, joint = at < band, (at % (band / 2) < 0.010) & (at < band + 0.01)
    across, along = in_band[None, :], in_band[:, None]
    out = np.where((across | along)[:, :, None], slate, img)
    seam = (joint[None, :] & ~along) | (joint[:, None] & ~across)
    tiles = at % (band / 2) < 0.010
    seam |= (across & tiles[:, None]) | (along & tiles[None, :])
    middle = np.abs(at - (band + size) / 2) < 0.005  # a saw cut down the middle of each slab
    seam |= (middle[None, :] & ~along) | (middle[:, None] & ~across)
    return np.where(seam[:, :, None], out * 0.5, out)


def tile_picture(kind: str, size_m: tuple[float, float], seed: int) -> np.ndarray:
    """A wall picture on clay tiles: plain shapes in two or three tones."""
    px = 200
    w, h = round(size_m[0] * px), round(size_m[1] * px)
    tones = {"boards": ((176, 142, 126), (134, 102, 90)), "house": ((214, 224, 236), (112, 144, 190)), "hills": ((168, 178, 160), (70, 88, 66)),
             "wharf": ((168, 154, 140), (84, 72, 64)), "grove": ((186, 174, 158), (50, 44, 42)), "night": ((96, 122, 168), (16, 18, 26))}
    light, dark = (np.array(c) for c in tones[kind])
    img = Image.new("L", (w, h), 235)
    d, rng = ImageDraw.Draw(img), np.random.default_rng(seed)
    if kind == "boards":
        for k in range(6):
            d.rectangle([0, h * k / 6, w, h * (k + 1) / 6], fill=int(rng.integers(150, 235)))
            d.line([0, h * k / 6, w, h * k / 6], fill=10, width=3)
    elif kind == "house":  # a shop front with three gables, a porch and windows
        for k in range(3):
            x = w * k / 3
            d.polygon([(x, h * 0.38), (x + w / 6, h * 0.10), (x + w / 3, h * 0.38)], fill=120, outline=30)
        d.rectangle([0, h * 0.38, w, h], fill=150)
        for k in range(9):
            x = w * (k + 0.25) / 9
            d.rectangle([x, h * 0.43, x + w / 18, h * 0.57], fill=225)
            d.rectangle([x, h * 0.66, x + w / 18, h * 0.95], fill=60)
        d.rectangle([0, h * 0.60, w, h * 0.63], fill=245)
    elif kind in ("hills", "wharf"):
        for k, tone in enumerate((190, 130, 60)):
            base, steps = h * (0.35 + 0.22 * k), np.arange(0, w + 8, 8)
            line = base + h * 0.09 * np.sin(steps / w * (5 + 3 * k) + seed + k)
            d.polygon([(0, h), *zip(steps.tolist(), line.tolist()), (w, h)], fill=tone)
        if kind == "wharf":
            for x in rng.uniform(0, w, 9):
                d.rectangle([x, h * 0.42, x + w * 0.07, h * 0.80], fill=int(rng.integers(20, 110)))
    elif kind == "grove":  # [PHOTO] 2009: uneven dark upright masses before a pale sky
        for tone in (130, 80, 35):
            for x in np.linspace(0, w, 12) + rng.uniform(-0.04, 0.04, 12) * w:
                top, wide = h * rng.uniform(0.12, 0.55), w * rng.uniform(0.025, 0.05)
                for k in range(14):  # rough tiers, wider towards the ground
                    y, half = top + (h - top) * k / 14, wide * (0.25 + 0.75 * k / 13) * rng.uniform(0.7, 1.2)
                    d.ellipse([x - half, y, x + half, y + h * 0.10], fill=tone)
        d.rectangle([0, h * 0.90, w, h], fill=45)
    else:  # houses at night, each with a lit window
        d.rectangle([0, h * 0.55, w, h], fill=25)
        for x in np.linspace(0, w, 9):
            top, wide = h * rng.uniform(0.22, 0.36), w * 0.045
            d.rectangle([x - wide, top, x + wide, h], fill=int(rng.integers(0, 60)))
            d.rectangle([x - wide / 4, top + wide, x + wide / 4, top + wide * 1.6], fill=240)
    img = img.filter(ImageFilter.GaussianBlur(0.012 * px))  # glaze has no sharp edges
    v = np.asarray(img, float) / 255
    v = np.clip(v + 0.05 * P.mottle(h, w, px, seed) + 0.03 * rng.standard_normal((h, w)), 0, 1)[..., None]
    lin = 0.55 * ((1 - v) * P.linear(tuple(dark)) + v * P.linear(tuple(light)))
    tile = round(0.25 * px)  # [PHOTO] the joints between the tiles show
    lin[np.arange(h) % tile < 2] *= 0.6
    lin[:, np.arange(w) % tile < 2] *= 0.6
    return lin


def images() -> dict[str, np.ndarray]:
    # [CABCAM] a faded brown red: green over red 0.25 to 0.56 in the film
    red = P.concrete((PANEL_M * 2, 1.0), 128, P.albedo((126, 94, 86), 0.11), 81, patch=0.05, holes=0, grain=0.01)
    x = (np.arange(red.shape[1]) + 0.5) / 128 % PANEL_M
    red *= np.where(x < 0.02, 0.5, 1.0)[None, :, None]
    sizes = {"boards": (1.25, 1.25), "house": (2.75, 1.53)}
    return {
        "wall": folded(82),
        "wall_level": np.rot90(folded(89)).copy(),  # the dark line lies under each raised rib
        "maroon": red,
        "ceiling": np.rot90(grooves((1.2, 1.2), 256, P.albedo((156, 157, 160), 0.45), 0.10, 83)).copy(),  # [PHOTO] fine grooves, [CABCAM] along the track
        "floor": floor(),
        "lobby_floor": lobby_floor(),
        "concrete": P.concrete((3.0, 1.5), 128, P.albedo((140, 138, 132), 0.22), 85, patch=0.08, holes=60, streaks=0.1),
        "coping": P.concrete((0.6, 0.15), 512, P.albedo((160, 154, 148), 0.20), 86, patch=0.05, holes=40),
        "tactile": P.tactile(700, P.albedo((224, 186, 96), 0.42), 87),
        "glazing": grid(1.0, 256, P.albedo((232, 238, 242), 0.80), (0.5, 0.25), 0.02, P.albedo((70, 74, 78), 0.06), 90),  # [PHOTO] the glass slopes' milky panes
        "panel": grid(3.0, 170, P.albedo((226, 226, 222), 0.62), (1.5, 1.0), 0.015, P.albedo((90, 90, 90), 0.10), 91),  # [PHOTO] the lobby's white panels
        "door_tile": P.door_tile(700, P.albedo((70, 70, 72), 0.05), 88),
        "map": P.linear(station_map_drawn.system_map(512, 614) * 255),  # The system map in the 1.0 by 1.2 m cases by the climbs
        **{f"picture_{k}": tile_picture(k, sizes.get(k, (2.5, 1.5)), 100 + n) for n, k in enumerate(PICTURES)},
    }
