"""Make the textures that make the open stretch south of Glen Park look like the film: the
trackbed in the open (ballast, concrete ties), leaf cards and bark for four kinds of tree,
facades of the houses beside the track, and the freeway's exit sign.

Run with the lidar environment (it has Pillow, numpy and scipy):
  tools/lidar/.venv/bin/python pipeline/open_air_textures.py

Nothing here is a photo: the surfaces are drawn by blender/procedural_textures.py and
pipeline/drawn_nature.py, and the sign by sign().
Writes data/above_ground/tex/ballast.jpg, ties.jpg        the open trackbed (blender/build_track.py)
       data/above_ground/tex/cut_floor.jpg                   the cut's floor beside the tracks
       data/above_ground/tex/leaf_<kind>.png                 trees, leaves and bark (blender/tree_shapes.py ATLAS)
       data/above_ground/tex/facade_<look>_<colour>.jpg    buildings: blender/bake_facades.py's procedural bakes, tinted (no photos)
       data/above_ground/tex/sign_bosworth.png              the I-280 exit sign (blender/above_ground_freeway.py)
       data/above_ground/tex/open_air.json                  tile sizes in metres
and the credits, through pipeline/above_ground_textures.py's write_sources.

Each texture is scaled to a surface colour: the film's where the film shows the surface clearly
(ballast, ties, the sign's green), a typical albedo otherwise.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "blender"))
import procedural_textures as pt  # noqa: E402

import drawn_nature  # noqa: E402

AG = ROOT / "data" / "above_ground"
TEX = AG / "tex"
Image.MAX_IMAGE_PIXELS = None

# Trackbed colours. The film (frames 28580 and 28686, s 1010 and 1100) shows ballast (146, 102, 75)
# and tie tops (183, 135, 97), but it is graded warm (README, Colour grade) and the sim adds that
# grade on top, so textures at the film's colour came out orange twice over.
# BART's 2025 Cab Cam (true colour, data/cabcam/frames/open_air/east_116.5 to 119.5, trackbed
# patches) has the bed a dull grey-brown, red about 1.15 times green, blue about green; its exposure
# is set for the sky, so only the ratios are used. Concrete ties are grey with rust stains.
BALLAST_ALBEDO = (0.135, 0.115, 0.102)
FLOOR_ALBEDO = (0.115, 0.105, 0.095)  # the cut's floor beside the ballast: older, greyer stone and dirt (film s 1010)
TIE_ALBEDO = (0.205, 0.180, 0.155)
# Leaf colours, before the sim's gain on them (LEAF_GAIN). The old ones came out of the gain with red at 0.86 of
# green and read as pale yellow-green; leaves throw back about half to three quarters as much red as green
# (Jacquemoud and Baret 1990, PROSPECT). In the Cab Cam the sunlit crowns beside the line read (126, 139, 94) on
# a cypress at s -500, (104, 120, 93) on a pine at s -2000 and (137, 145, 89) on street trees at s 36500, their
# shaded sides (42, 54, 20) (data/reference, quartiles by brightness); ours were matched to those on screen.
LEAF_ALBEDO = {"cypress": (0.080, 0.102, 0.080), "pine": (0.070, 0.092, 0.080), "eucalyptus": (0.126, 0.134, 0.110), "shrub": (0.058, 0.088, 0.062),
               "street": (0.054, 0.088, 0.060), "oak": (0.052, 0.080, 0.060), "palm": (0.084, 0.105, 0.084),
               "weeds": (0.125, 0.128, 0.082)}  # weeds: straw, 0.24, 0.20, 0.10 after the gain (the painted verge's own)
LEAF_GAIN = (1.95, 1.58, 1.27)  # sim/src/config.js MODELS.paintGain for leaves; the bark in the same picture is divided by it
# Blue gum bark is smooth and pale: grey-white, cream or grey-blue, shedding in ribbons that leave tan
# and reddish-brown patches (Australian National Botanic Gardens, Eucalyptus globulus floral emblem
# description, anbg.gov.au/emblems/eucalyptus-globulus-official-desc.html; EUCLID, Eucalyptus globulus
# subsp. globulus, apps.lucidcentral.org). Brightness in scene light (pipeline/grade_model.py's
# inverse()): a blue gum trunk beside the track in the Red Line Cab Cam (yYVpPqd66FA at 122 s, s about
# -1250) is a neutral grey that the sim would show from 0.18 of light, and the sim lights a trunk at
# about half its albedo (0.145 from the old 0.22 bark at s -14800), so 0.36. Motion blur mixes sky
# into that trunk, so the albedo is set a little under it. The old 0.22 bark kept the photo's tan,
# which the film grade turned orange.
# Pine and cypress bark: dark grey-brown; redder, the film grade turned sunlit trunks orange.
BARK_ALBEDO = {"pine": (0.092, 0.079, 0.066), "cypress": (0.092, 0.083, 0.070), "eucalyptus": (0.31, 0.30, 0.27)}
BARK_OF = {"oak": "cypress", "street": "pine", "shrub": "cypress", "palm": "pine", "weeds": "cypress"}  # the rest have their own
FACADE_PX = 512  # a facade atlas side: 8 mm a pixel on a bay, finer than the cab resolves past 15 m
FACADE_ALBEDO = 0.33  # median of light stucco and painted siding (0.3 to 0.5); the film's houses are pale
# Caltrans guide sign: green background, white legend and border, an exit-only panel in yellow
# with black text (California MUTCD 2014, sign E11-1). The legend is read from film frame 28686.
SIGN_GREEN, SIGN_YELLOW = (0, 105, 70), (255, 190, 0)
SIGN_LINES = ("San Jose Av", "Bosworth St")
FONT = Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")  # stands in for the FHWA Highway Gothic font


def linear(img: Image.Image) -> np.ndarray:
    return (np.asarray(img.convert("RGB"), np.float32) / 255) ** 2.2


def srgb(lin: np.ndarray) -> np.ndarray:
    return (np.clip(lin, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)


def recoloured(img: Image.Image, albedo: tuple, keep_hue: float = 0.25, weights: np.ndarray | None = None) -> np.ndarray:
    """An image's brightness pattern on a new mean colour (linear), keeping a little of its own hue."""
    lin = linear(img)
    lum = lin.mean(axis=2, keepdims=True)
    w = np.ones(lum.shape[:2], bool) if weights is None else weights
    detail = lum / max(float(lum[w].mean()), 1e-4)
    own = lin / np.maximum(lum, 1e-4)  # the image's hue at constant brightness
    tint = np.array(albedo, np.float32) * ((1 - keep_hue) + keep_hue * own)
    return tint * detail


def small_png(img: Image.Image, path: Path) -> None:
    """Save as a 256-colour PNG, alpha kept: a quarter of the bytes, about 3 levels in 255 off in colour."""
    img.quantize(256, method=Image.Quantize.FASTOCTREE).save(path, optimize=True)


# ------------------------------------------------------------ trackbed

def trackbed() -> None:
    """Ballast, the cut's floor and the concrete ties, drawn, 1 m a repeat (no photo textures)."""
    # Stones of 3.5 cm and a narrow spread between them: at 4.5 cm and 0.22 the bed read as blotchy crazy paving, light and
    # dark flakes that showed the 1 m repeat. Main-line ballast, AREMA No. 4A, is
    # 3/4 to 2 in (19 to 51 mm; UFC 4-860-01FA table, buildingcriteria2.tpub.com/ufc_4_860_01fa/ufc_4_860_01fa0067.htm).
    ballast = pt.crushed_stone((1.0, 1.0), 1024, np.array(BALLAST_ALBEDO), seed=346, stone_m=0.035, tone=0.12)
    floor = pt.crushed_stone((1.0, 1.0), 1024, np.array(FLOOR_ALBEDO), seed=347, stone_m=0.032, fines=0.75, tone=0.16)
    tie = pt.concrete((1.0, 1.0), 512, np.array(TIE_ALBEDO), seed=348, patch=0.10, holes=500, grain=0.05)
    rust = np.clip(pt.noise(512, 512, (30, 9), 349) - 0.7, 0, 1.5)[..., None] * 0.16  # runs down from the rail seats
    tie *= 1 - rust * np.array([0.35, 0.75, 1.0])
    for name, img in (("ballast", ballast), ("cut_floor", floor), ("ties", tie)):
        pt.save(img, TEX / f"{name}.jpg", quality=88)


# ------------------------------------------------------------ bridge undersides

# The underside of a road deck sees the ground and a sliver of sky, not the sky: in film frame
# 28847 (s 1240, under the overpass) the soffit's median is (36, 34, 33) against the cut wall's
# (122, 113, 107) beside it, about a fifteenth in linear light. The sim lights an underside from a
# sky that is dimmed below the horizon but not shadowed, so the soffit's albedo carries most of it.
SOFFIT_SHADE = 0.2


def soffit() -> None:
    """data/above_ground/tex/soffit.jpg: the cut wall's concrete (wall.jpg, from
    pipeline/above_ground_textures.py) at SOFFIT_SHADE, for deck undersides and girders."""
    Image.fromarray(srgb(linear(Image.open(TEX / "wall.jpg")) * SOFFIT_SHADE)).save(TEX / "soffit.jpg", quality=86)


# ------------------------------------------------------------ trees

def as_leaf(card: Image.Image, albedo: tuple) -> Image.Image:
    """Leaf colour scaled to an albedo, and the colour of the opaque pixels pushed into the
    transparent ones so mipmaps do not darken or tint the edges."""
    a = np.asarray(card, np.float32)
    alpha = a[..., 3] / 255
    solid = alpha > 0.5
    lin = recoloured(Image.fromarray(a[..., :3].astype(np.uint8)), albedo, keep_hue=0.5, weights=solid)
    rgb = srgb(lin).astype(np.float32)
    mean = rgb[solid].mean(axis=0)
    rgb[~solid] = mean
    alpha = np.where(alpha > 0.5, 1.0, 0.0)  # cut-out, as glTF alphaMode MASK draws it
    return Image.fromarray(np.dstack([rgb, alpha * 255]).astype(np.uint8), "RGBA")


# Drawn foliage. Photo crops keyed out of the sky carried whole branches in deep shade, so every card
# was a dark blotch with a hard edge. These are drawn leaf by leaf, at the sizes the
# sources give, on a card CARD_M across (KINDS card size times a crown radius, tree_shapes.py):
#   Monterey cypress: tiny scale leaves on dense, plume-like sprays (Wikipedia, Hesperocyparis macrocarpa).
#   Monterey pine: needles 8 to 15 cm in bundles of three, in tufts at the twig ends (Wikipedia, Pinus radiata).
#   Blue gum: adult leaves lance-shaped and curved, 15 to 30 cm long and 2 to 3.5 cm wide, hanging
#   (Little and Skolmen, Common Forest Trees of Hawaii).
# The colours are scaled to LEAF_ALBEDO afterwards (as_leaf); a leaf's own shade varies about a fifth.
CARD_M = 3.2  # the width a card stands for on a 15 m tree, to draw leaves at their real size
FOLIAGE_SS = 2  # drawn at twice the size, then reduced, for smooth edges


def _px(m: float, size: int) -> float:
    return m / CARD_M * size * FOLIAGE_SS


def _green(rng, base: tuple, spread: float = 0.2) -> tuple:
    k = rng.uniform(1 - spread, 1 + spread)
    return tuple(int(np.clip(c * k * rng.uniform(0.93, 1.07), 0, 255)) for c in base) + (255,)


def cypress_card(size: int = 512, seed: int = 22) -> Image.Image:
    """Plume-like sprays along branching twigs: each forks into branchlets, a chain of overlapping
    scale-leaf tufts, lighter at the growing tips and darker where the sprays overlap."""
    rng = np.random.default_rng(seed)
    lines = drawn_nature.twigs(size * FOLIAGE_SS, rng, arms=7)
    img = Image.new("RGBA", (size * FOLIAGE_SS,) * 2, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    tuft = _px(0.05, size)  # a spray's scale-leaf tufts: 3 cm across, drawn at 5 to show
    for layer, (count, shade) in enumerate(((900, 0.5), (620, 1.0))):  # sprays behind, then in front
        for _ in range(count):
            a, b = lines[rng.integers(len(lines))]
            p, ang = a + rng.uniform(0.1, 0.9) * (b - a), np.arctan2(*(b - a)[::-1])
            base = tuple(c * shade for c in ((60, 86, 42) if rng.uniform() < 0.7 else (74, 100, 50)))
            for _ in range(rng.integers(6, 11)):  # branchlets fanning from the twig
                q, a = p.copy(), ang + rng.normal(0, 0.6)
                n = rng.integers(4, 7)
                for k in range(n):
                    q = q + _px(0.034, size) * np.array([np.cos(a), np.sin(a)])
                    a += rng.normal(0, 0.25)
                    r = 0.7 * tuft * (1.0 - 0.45 * k / n) * rng.uniform(0.7, 1.3)
                    tip = 1.0 + 0.25 * k / n  # the new growth at the tips is lighter
                    colour = _green(rng, tuple(min(255, c * tip) for c in base), 0.12)
                    d.ellipse([q[0] - r, q[1] - r * rng.uniform(0.6, 1.0), q[0] + r, q[1] + r * rng.uniform(0.6, 1.0)], fill=colour)
    return img.resize((size, size), Image.LANCZOS)


# The needles are drawn at half their length and four times as many, as the gum's leaves are: a card grows with its tree, and at
# full length the tufts of a tall pine beside the track were stars half a metre across.
TUFTS, PINE_ARMS = 1800, 10  # of needles on a card, and the twigs they stand on


def pine_card(size: int = 512, seed: int = 12) -> Image.Image:
    """Tufts of needles along twigs and at their ends, pointing out and up from the tuft's centre. The twigs give the card its
    ragged outline: spread evenly over a round card, the tufts made a pine a pile of discs."""
    rng = np.random.default_rng(seed)
    big = size * FOLIAGE_SS
    lines = drawn_nature.twigs(big, rng, arms=PINE_ARMS)
    reach = np.array([np.hypot(*(b - a)) for a, b in lines])
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # Needles are ~1.5 mm thick; drawn at 6 mm so a tuft still reads as a mass once mipmapped.
    width = max(2, int(_px(0.006, size)))
    for k in range(TUFTS):
        a, b = lines[rng.choice(len(lines), p=reach / reach.sum())]
        c = a + rng.uniform(0.15, 1.0) * (b - a) + rng.normal(0, _px(0.04, size), 2)
        up = rng.uniform(0, 2 * np.pi)
        deep = 0.5 + 0.6 * k / TUFTS  # the first drawn lie behind, in the others' shade
        base = tuple(v * deep * rng.uniform(0.88, 1.12) for v in ((58, 86, 40) if rng.uniform() < 0.6 else (70, 98, 46)))
        for _ in range(46):
            turn = up + rng.normal(0, 1.1)
            length = _px(rng.uniform(0.05, 0.095), size)
            start = c + rng.normal(0, _px(0.0075, size), 2)
            end = start + length * np.array([np.cos(turn), np.sin(turn)])
            d.line([tuple(start), tuple(end)], fill=_green(rng, base, 0.11), width=width)
    return img.resize((size, size), Image.LANCZOS)


GUM_CLUMPS, GUM_ARMS = 210, 9
# Adult leaves are 12 to 25 cm long and 1.7 to 3 cm wide (Kew, powo.science.kew.org, Eucalyptus globulus). A card stands for
# CARD_M on a 15 m tree and the gums along the line are about 30 m, so a leaf is drawn at half its length: at full length
# the crowns beside the track looked like straw.
GUM_LEAF_M, GUM_LEAF_WIDE_M = (0.075, 0.14), (0.010, 0.017)


def blue_gum_card(size: int = 512, seed: int = 13) -> Image.Image:
    """Lance-shaped leaves hanging in clumps from the ends of twigs, with gaps between the clumps. Spread evenly over a round
    card, they made every gum a pile of smooth lumps with grass on them."""
    rng = np.random.default_rng(seed)
    big = size * FOLIAGE_SS
    lines = drawn_nature.twigs(big, rng, arms=GUM_ARMS)
    reach = np.array([np.hypot(*(b - a)) for a, b in lines])
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for k in range(GUM_CLUMPS):
        a, b = lines[rng.choice(len(lines), p=reach / reach.sum())]
        p = a + rng.uniform(0.25, 1.0) * (b - a) + rng.normal(0, _px(0.05, size), 2)
        front = k / GUM_CLUMPS  # the first drawn lie behind, in the others' shade
        base = tuple(v * (0.42 + 0.68 * front) * rng.uniform(0.85, 1.15) for v in ((88, 104, 78) if rng.uniform() < 0.6 else (74, 92, 66)))
        for _ in range(rng.integers(26, 44)):
            q = p + rng.normal(0, 1, 2) * (_px(0.10, size), _px(0.13, size))
            length, width = _px(rng.uniform(*GUM_LEAF_M), size), _px(rng.uniform(*GUM_LEAF_WIDE_M), size)
            turn = np.pi / 2 + rng.normal(0, 0.45)  # hanging, image y points down
            axis, side = np.array([np.cos(turn), np.sin(turn)]), np.array([-np.sin(turn), np.cos(turn)])
            t = np.linspace(0, 1, 12)
            bend = 0.12 * length * t ** 2 * rng.choice([-1, 1])  # the curve of a sickle-shaped leaf
            half = width / 2 * np.sin(np.pi * t) ** 0.8
            spine = q + np.outer(t * length, axis) + np.outer(bend, side)
            outline = np.vstack([spine + np.outer(half, side), (spine - np.outer(half, side))[::-1]])
            d.polygon([tuple(v) for v in outline], fill=_green(rng, base, 0.10))
    return img.resize((size, size), Image.LANCZOS)


ATLAS_PX = 1024


def no_specks(card: Image.Image) -> Image.Image:
    """The card without its loose leaves: standing clear of the rest, they showed as dust in the sky round a crown."""
    a = np.asarray(card).copy()
    label, n = ndimage.label(a[..., 3] > 127)
    size = np.bincount(label.ravel())
    a[..., 3][(size < SPECK_SHARE * size[1:].max())[label]] = 0
    return Image.fromarray(a)


GAP_M, GAP_DEPTH = (0.07, 0.20), 0.45  # the sizes of the lumps the gaps part, metres, and how much darker the gaps get


def gaps_shaded(card: Image.Image) -> Image.Image:
    """The card with the leaves that lie behind their neighbours darker still, and those in front lighter. Less sky
    reaches between the leaves, and a crown without those dark gaps read as smooth paint from the train."""
    a = np.asarray(card, np.float32).copy()
    solid = a[..., 3] > 127
    light = a[..., :3].mean(axis=2)
    for lump in GAP_M:
        sigma = lump / CARD_M * len(a)
        share = ndimage.gaussian_filter(solid.astype(np.float32), sigma) + 1e-3
        around = ndimage.gaussian_filter(np.where(solid, light, 0), sigma) / share
        a[..., :3] *= np.clip(1 + GAP_DEPTH * (light / np.maximum(around, 1) - 1), 0.5, 1.4)[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA")


def atlas(sprays: list[Image.Image], kind: str) -> tuple[Image.Image, Image.Image]:
    """leaf_<kind>.png, every surface of a tree in one picture, its parts where blender/tree_shapes.py ATLAS says:
    three sprays, leaves without a gap (the sprays piled up); and its bark strip, which goes in the corner."""
    sprays = [gaps_shaded(no_specks(card)) for card in sprays]
    half = ATLAS_PX // 2
    img = Image.new("RGBA", (ATLAS_PX, ATLAS_PX), (0, 0, 0, 0))
    for card, at in zip(sprays, ((0, 0), (half, 0), (0, half))):
        inner = card.resize((half - 2 * ATLAS_EDGE,) * 2, Image.LANCZOS)  # clear round each, so no part bleeds into the next in the mipmaps
        img.paste(inner, (at[0] + ATLAS_EDGE, at[1] + ATLAS_EDGE))
    solid = np.asarray(sprays[0], np.float32)
    under = solid[solid[..., 3] > 127][:, :3].mean(axis=0) * 0.55
    pile = Image.new("RGBA", (half, half), (*(int(v) for v in under), 255))
    rng = np.random.default_rng(5)
    for k in range(22):
        card = sprays[k % 3].rotate(0 if kind in ("eucalyptus", "palm") else float(rng.uniform(0, 360)))
        pile.alpha_composite(Image.fromarray(np.roll(np.asarray(card), rng.integers(0, half, 2), axis=(0, 1))))
    img.paste(pile.crop((0, 0, half - 120, half)), (half, half))
    bark = drawn_nature.bark(BARK_OF.get(kind, kind), BARK_ALBEDO[BARK_OF.get(kind, kind)]) / np.array(LEAF_GAIN)
    return as_leaf(img, LEAF_ALBEDO[kind]), Image.fromarray(srgb(bark)).crop((0, 0, BARK_PX, half))


ATLAS_EDGE = 8  # pixels left clear round each spray
BARK_PX = 120
SPECK_SHARE = 0.02  # of the card's biggest piece
BARK_SHADES = 40


def save_atlas(leaves: Image.Image, bark: Image.Image, path: Path) -> None:
    """One 256-colour PNG (small_png) with BARK_SHADES of its colours kept for the bark, which came out blotched green
    when the leaves took them all."""
    few = 256 - BARK_SHADES
    a = leaves.quantize(few, method=Image.Quantize.FASTOCTREE)
    b = bark.convert("RGBA").quantize(BARK_SHADES, method=Image.Quantize.FASTOCTREE)
    at = np.asarray(a).copy()
    at[ATLAS_PX // 2:, ATLAS_PX - BARK_PX:] = np.asarray(b) + few
    table = np.zeros((256, 4), np.uint8)
    for start, img in ((0, a), (few, b)):
        colours = np.array(img.getpalette("RGBA"), np.uint8).reshape(-1, 4)
        table[start:start + len(colours)] = colours
    out = Image.fromarray(at, "P")
    out.putpalette(table.ravel().tobytes(), "RGBA")
    out.save(path, optimize=True)


def trees() -> None:
    seeds = (1, 2, 3)
    cards = {
        "cypress": [cypress_card(seed=20 + k) for k in seeds],
        "pine": [pine_card(seed=10 + k) for k in seeds],
        "eucalyptus": [blue_gum_card(seed=30 + k) for k in seeds],
        # Street trees' leaves are 5 to 10 cm (SelecTree, UFEI Cal Poly: swamp myrtle, strawberry tree), coast live oak's
        # 2 to 6 cm (Wikipedia, Quercus agrifolia), on a card 2 to 3 m across.
        "shrub": [drawn_nature.spray(5200, (0.020, 0.036), seed=40 + k, spread=0.045) for k in seeds],
        "street": [drawn_nature.spray(6000, (0.020, 0.034), seed=50 + k, spread=0.045, arms=10) for k in seeds],
        "oak": [drawn_nature.spray(8000, (0.016, 0.028), seed=60 + k, spread=0.05, arms=11) for k in seeds],
        "palm": [palm_frond(seed=70 + k) for k in seeds],
        "weeds": [weed_card(80 + k) for k in seeds],
    }
    for kind, sprays in cards.items():
        save_atlas(*atlas(sprays, kind), TEX / f"leaf_{kind}.png")


# ------------------------------------------------------------ houses

# Wall colours of the buildings beside the line, median sRGB of wall patches in the film: frame
# 28660 (s 1090: cream siding in sun and shade, and the pale end wall) and frame 28615 (s 1040: the
# white, cream and pale blue blocks above the right-hand wall; the blue taken from (164, 194, 196)
# further toward grey, as the grade turns shade teal). Each atlas is made neutral and then
# tinted to each of these, taken halfway toward neutral as the film is graded warm (and teal in the
# shadows). Which colour a building gets is by its OSM way id (above_ground_facades.py).
WALL_COLOURS = {"cream": (196, 180, 148), "pale": (203, 197, 178), "stone": (181, 173, 155),
                "white": (209, 206, 197), "blue": (180, 196, 200)}


def neutral_tint(rgb: tuple) -> tuple:
    """A film colour as a tint for a neutral wall: its hue relative to its own grey, halved."""
    lin = linear(Image.fromarray(np.array([[rgb]], np.uint8)))[0, 0]
    return tuple(float(x) for x in 1.0 + 0.5 * (lin / lin.mean() - 1.0))


def facades() -> None:
    """facade_<look>_<colour>.jpg from blender/bake_facades.py's neutral procedural bakes, tinted to each
    wall colour (brick keeps its own). No photo goes into a facade."""
    bakes = np.load(TEX / "facade_bakes.npz")
    brick = set(bakes["brick"].tolist())
    looks = [k for k in bakes.files if k != "brick"]
    for look in looks:
        lin = bakes[look].astype(np.float32)
        for colour, rgb in WALL_COLOURS.items():
            tint = np.ones(3, np.float32) if look in brick else np.array(neutral_tint(rgb), np.float32)
            Image.fromarray(srgb(lin * tint)).save(TEX / f"facade_{look}_{colour}.jpg", quality=88)
    siding = np.asarray(Image.open(TEX / "facade_siding_white.jpg"), np.float32).mean(axis=2)
    px = FACADE_PX / 6.5
    window = siding[int((6.0 - (3.0 + 0.85 + 0.75)) * px), int(1.45 * px)]  # bake_facades house_a's first upper window
    assert window < 0.6 * np.median(siding), "the baked window is darker than the siding"
    flat = [np.asarray(Image.open(TEX / f"facade_{k}_white.jpg"), np.float32).mean(axis=2) for k in looks]
    assert all(np.abs(a - b).mean() > 2.0 for i, a in enumerate(flat) for b in flat[i + 1:]), "no two looks alike"


# ------------------------------------------------------------ the freeway sign

def sign() -> Image.Image:
    """The exit sign the film shows over I-280 northbound at s 1100 (frame 28686): two lines of
    legend, a down-left exit arrow and a yellow EXIT ONLY panel along the bottom. 1024 x 512,
    the sign's 2:1 shape as measured on the frame."""
    w, h = 1024, 512
    img = Image.new("RGB", (w, h), SIGN_GREEN)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((10, 10, w - 10, h - 10), radius=28, outline=(255, 255, 255), width=10)
    font = ImageFont.truetype(str(FONT), 112)
    for k, line in enumerate(SIGN_LINES):
        d.text((70, 50 + k * 140), line, font=font, fill=(255, 255, 255))
    d.rectangle((260, 360, 900, 470), fill=SIGN_YELLOW)
    d.text((420, 372), "EXIT ONLY", font=ImageFont.truetype(str(FONT), 76), fill=(0, 0, 0))
    d.line((180, 360, 80, 460), fill=(255, 255, 255), width=26)  # the arrow, pointing down and left
    d.polygon([(60, 480), (70, 400), (140, 470)], fill=(255, 255, 255))
    return img.filter(ImageFilter.SMOOTH)


def main() -> None:
    trackbed()
    soffit()
    trees()
    facades()
    small_png(sign(), TEX / "sign_bosworth.png")
    tiles = {"ballast.jpg": [1.0, 1.0], "cut_floor.jpg": [1.0, 1.0], "ties.jpg": [1.0, 1.0], "facade_<look>_<colour>.jpg": [6.5, 3.0],
             "sign_bosworth.png": [5.5, 2.75]}
    (TEX / "open_air.json").write_text(json.dumps({"tiles_m": tiles}, indent=1))
    from above_ground_textures import write_sources  # noqa: PLC0415  (it imports this file)
    for path in (AG / "sources.csv", ROOT / "assets" / "sf" / "above_ground.sources.csv"):
        write_sources(path)
    # Checks: every leaf card is part leaf, part hole; the trackbed is grey-brown, neither orange nor grey.
    for kind in LEAF_ALBEDO:
        cover = (np.asarray(Image.open(TEX / f"leaf_{kind}.png").convert("RGBA"))[..., 3] > 0).mean()  # the PNGs are palette images
        assert 0.15 < cover < 0.95, f"leaf_{kind}.png is {cover:.0%} leaf"
    bark = linear(Image.open(TEX / "leaf_eucalyptus.png").convert("RGB").crop((930, 540, 1010, 1000))).mean(axis=(0, 1)) * LEAF_GAIN
    assert bark.max() - bark.min() < 0.08 and bark[1] > 0.2, "blue gum bark is not pale grey"
    r, g, b = np.asarray(Image.open(TEX / "ballast.jpg"), np.float32).reshape(-1, 3).mean(0)
    assert r > g > b and 5 < r - b < 30, "ballast is not a dull grey-brown (Cab Cam 2025)"
    print(f"wrote the open-air textures to {TEX}")


if __name__ == "__main__":
    main()
