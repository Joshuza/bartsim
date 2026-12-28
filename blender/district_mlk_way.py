"""Martin Luther King Jr Way in North Oakland, MacArthur to Ashby (Red Line north, s 23500 to 28500), for
house_districts.py. The track stands in the middle of a wide avenue, so both its fronts are 20 to 40 m away.

Source, unless marked: BART's Cab Cam ride of 2025 (video yYVpPqd66FA, 346.8 to 356 s), gone through frame by frame.
The buildings a driver can tell apart there are in SEEN by their OpenStreetMap number, with their colour and parts.
They were matched to the map by their order along the avenue, the gaps between them and their size; near s 27000 the
reference frames' s runs about 80 m ahead of the place they show. Signs carry bars and no names, and the murals'
shapes are made up: they change, and a copied one would be a photo texture. Sizes are read by eye off the frames.
The old high school (s 26750 to 26900) and the three long apartment blocks north-west of it are landmark models, not here.

All other houses follow rules, each ASSUMED for any one house: a flat-roofed block of two or three storeys is flats
over garages, half with a thin roof edge for a parapet, some with a walkway and stairs along a free side; and a house
with nothing in front of its street wall gets a porch with steps and its own small gable.

  tools/lidar/.venv/bin/python blender/district_mlk_way.py      runs the check
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import house_details as details  # noqa: E402
import house_fronts as fronts  # noqa: E402

WHITE, CREAM, GREY, RED, GREEN, BLUE = (240, 240, 236), (240, 228, 188), (206, 206, 202), (190, 52, 48), (30, 140, 104), (52, 100, 170)
WOOD, ROOFING = (98, 66, 46), (104, 102, 100)
PANEL_OUT, MURAL_OUT = 0.16, 0.34  # a new front stands out over the frames of the windows behind it (0.14 m), a mural or a door over the new front's
FOREMOST_M = 6.0  # a wall this far behind the first one is no street front
NEAR_M, PORCH_M = 60.0, 55.0  # rules for unlisted houses reach this far from the track
PORCH_W, PORCH_OUT, PORCH_TOP = 2.6, 1.7, 2.75

# Whites, creams and greys make up most of the avenue; a green, yellow or rose house stands out every block or so.
HOUSES = ((26, (238, 238, 233)), (18, (236, 228, 206)), (12, (222, 208, 180)), (14, (208, 210, 210)), (7, (168, 172, 174)),
          (5, (204, 180, 148)), (4, (196, 210, 220)), (4, (198, 216, 186)), (4, (240, 224, 168)), (3, (228, 204, 196)),
          (2, (128, 108, 92)), (1, (96, 112, 122)))
PAINTS = {"house": HOUSES, "row": HOUSES, "flats": ((26, (238, 236, 228)), (26, (226, 210, 180)), (20, (208, 208, 204)), (16, (214, 196, 170)), (12, (238, 226, 190)))}


# ---- finding and changing what is there
def heading(b) -> np.ndarray:  # noqa: ANN001
    """The way a train to Richmond goes past the building. The avenue runs north, so it is the northerly one."""
    toward = b.site.toward / max(float(np.hypot(*b.site.toward)), 1e-6)
    along = np.array([-toward[1], toward[0]])
    return along if along[1] > 0 else -along


def wall(b, side: str) -> details.Wall:  # noqa: ANN001
    """The building's main wall toward the track, or the one a northbound (south) or southbound (north) driver sees:
    the longest that faces that way; toward the track only among the foremost, not one at the back of a court."""
    way = np.roll(b.ring, -1, axis=0) - b.ring
    out = np.column_stack([way[:, 1], -way[:, 0]])
    to = {"track": b.site.toward / np.hypot(*b.site.toward), "south": -heading(b), "north": heading(b)}[side]
    score, ahead = np.where(out @ to > 0.7 * np.hypot(*out.T), out @ to, -1), (b.ring + way / 2) @ to
    if side == "track" and (score > 2.5).any():
        score = np.where(ahead > ahead[score > 2.5].max() - FOREMOST_M, score, -1)
    k = int(np.argmax(score))
    return fronts.plain_wall(b.out, b.ring[k], b.ring[(k + 1) % len(b.ring)])


def repaint(b, paint: tuple) -> None:  # noqa: ANN001
    """The building's own paint and its darker shades (inner sides, undersides) changed for another. No two
    buildings draw the same numbers, so the paint itself tells whose a face is. house_fronts.building gives each
    house width of a row its own paint; along the avenue such a block is one building in one colour."""
    olds = [b.paint] + [fronts.pick(PAINTS["row"], np.random.default_rng([b.seed, lot + 1000])) for lot in range(-4, 5) if b.kind == "row"]
    for k in range(b.since, len(b.out.rgb)):
        for old in olds:
            share = np.array(b.out.rgb[k], float) / old
            if np.ptp(share) < 1e-9:
                b.out.rgb[k] = tuple(np.array(paint, float) * share[0])
                break
    b.paint = paint


def drop(b, tones: tuple) -> None:  # noqa: ANN001
    """Take away the building's faces in these colours and their shades: an awning or a wall the real one lacks."""
    low, high = b.ring.min(0) - 1.6, b.ring.max(0) + 1.6
    for k in range(len(b.out.rgb) - 1, b.since - 1, -1):
        if any(np.ptp(np.array(b.out.rgb[k], float) / t) < 1e-9 for t in tones):
            at = b.out.co[k][:, :2]
            if (at > low).all() and (at < high).all():
                del b.out.co[k], b.out.uv[k], b.out.rgb[k]


# ---- parts
def front(b, floors: tuple, sides: str = "track", lots: int = 99) -> None:  # noqa: ANN001
    """A new front over the wall, from the ground up: floors names an atlas cell for each storey ("shop_ground 3").
    lots: how many house widths of it, counted from the corner nearest the track."""
    for w in (wall(b, side) for side in sides.split()):
        if b.site.around.hidden(b.site.i, w.a, w.a + w.along * w.length) > b.eave - 1.0:
            continue
        n = max(1, round(w.length / fronts.LOT_M))
        first = 0 if (w.a - b.ring.mean(0)) @ b.site.toward > 0 else max(0, n - lots)
        wide, step = w.length / n, (b.eave - b.base) / len(floors)
        for lot in range(first, min(n, first + lots)):
            a = w.a + w.along * wide * lot + w.away * PANEL_OUT
            part = fronts.plain_wall(b.out, a, a + w.along * wide)
            for j, name in enumerate(floors):
                group, k = name.split()
                k, low = int(k) + lot * (group != "short"), b.base + j * step  # one window each, in the middle
                part.box(0, wide, low, low + step, 0.0, b.paint, "ftlr" if j == len(floors) - 1 else "flr", -PANEL_OUT, fronts.cell_uv(group, k))
                details.dress(part, fronts.PARTS[group][k % len(fronts.PARTS[group])], 0.0, fronts.LOT_M, low, step / fronts.CELL_H_M, details.TRIM, details.NEAR, False, 0)


def band(b, z0: float, z1: float, rgb: tuple, out: float = 0.3, sides: str = "track south north", x: tuple = (0.0, 1.0)) -> None:  # noqa: ANN001
    """A sign board, a cornice or a roof's edge along the walls; z0, z1 from the eave down where negative, else from the floor."""
    z0, z1 = (b.eave + z if z0 < 0 else b.base + z for z in (z0, z1))
    for w in (wall(b, side) for side in sides.split()):
        over = out if x == (0.0, 1.0) and len(sides.split()) > 1 else 0.0
        w.box(x[0] * w.length - over, x[1] * w.length + over, z0, z1, out, rgb, "ftblr", -0.25)


def awnings(b, rgb: tuple, top: float, side: str = "track", count: int = 1, share: float = 0.94, out: float = 1.2, drop_m: float = 0.8) -> None:  # noqa: ANN001
    """Sloping cloth over the shop windows: one long one, or `count` small ones over as many windows."""
    w, shade = wall(b, side), tuple(0.5 * v for v in rgb)
    z, pitch = b.base + top, w.length / count
    for n in range(count):
        x0, x1 = pitch * (n + 0.5 - share / 2), pitch * (n + 0.5 + share / 2)
        edge, d0 = z - drop_m, PANEL_OUT
        w.quad(((x0, out, edge), (x1, out, edge), (x1, d0, z), (x0, d0, z)), rgb)
        w.quad(((x0, out, edge - 0.25), (x1, out, edge - 0.25), (x1, out, edge), (x0, out, edge)), rgb)
        w.quad(((x1, out, edge), (x0, out, edge), (x0, d0, z), (x1, d0, z)), shade)
        for x, order in ((x0, 1), (x1, -1)):
            w.out.add([w.at(*p) for p in ((x, d0, edge), (x, out, edge), (x, d0, z))[::order]], w.plain[:3], rgb)


def letters(b, rgb: tuple, z: float, side: str, x: tuple, count: int, d: float = 0.2, high: float = 0.6) -> None:  # noqa: ANN001
    """A painted sign seen from a passing train: bars as tall as its letters, with no name in them."""
    w, z = wall(b, side), b.base + z
    step = (x[1] - x[0]) * w.length / count
    for n in range(count):
        if n != count // 2:  # the gap between two words
            a = x[0] * w.length + n * step
            w.quad([(a, d, z), (a + step * 0.62, d, z), (a + step * 0.62, d, z + high), (a, d, z + high)], rgb)


def false_front(b, up: float, rgb: tuple, trim: tuple, stepped: bool = False, out: float = PANEL_OUT) -> None:  # noqa: ANN001
    """The street wall carried up past the roof, so a shed behind looks like a shop; stepped: higher in the middle;
    out: 0.5 clears the eave of a pitched roof."""
    w, low = wall(b, "track"), b.eave - 0.7
    steps = ((0.0, 0.26, up), (0.26, 0.74, up + 0.8), (0.74, 1.0, up)) if stepped else ((0.0, 1.0, up),)
    for x0, x1, high in steps:
        x0, x1, high = x0 * w.length, x1 * w.length, b.eave + high
        w.box(x0, x1, low, high, out, rgb, "fblr", -0.3)
        w.quad([(x1, -0.3, low), (x0, -0.3, low), (x0, -0.3, high), (x1, -0.3, high)], tuple(0.8 * v for v in rgb))
        w.box(x0, x1, high, high + 0.12, out + 0.08, trim, "ftblr", -0.36)


def gallery(b, side: str, z: float, rgb: tuple, doors: int = 5, out: float = 1.3) -> None:  # noqa: ANN001
    """An open walkway along the upper flats, on posts, with a rail and the flats' doors behind it."""
    w, z = wall(b, side), b.base + z
    w.box(0, w.length, z - 0.22, z, out, rgb, "ftblr")
    for low, high in ((0.12, 0.18), (0.55, 0.6), (1.0, 1.07)):
        w.box(0, w.length, z + low, z + high, out, details.STEEL, "ft", out - 0.05)
    posts = max(2, round(w.length / 4.0) + 1)
    for x in np.linspace(0.05, w.length - 0.2, posts):
        w.box(x, x + 0.15, b.base - 0.2, b.eave, out, rgb, "flr", out - 0.15)
    for n in range(doors):
        x = w.length * (n + 0.5) / doors
        w.box(x - 0.45, x + 0.45, z, z + 2.1, MURAL_OUT, WOOD, "ftlr")


def stairs(b, side: str, z: float, rgb: tuple, inner: float = 1.3) -> None:  # noqa: ANN001
    """A straight flight beside the walkway, from the end nearest the track up to it."""
    w, out, run = wall(b, side), inner + 1.0, z * 1.45  # 7 in rise on a 10 in tread
    first = (w.a - b.ring.mean(0)) @ b.site.toward > 0
    x0, x1 = (0.8, 0.8 + run) if first else (w.length - 0.8, w.length - 0.8 - run)
    foot, top, turn = b.base - 0.1, b.base + z, 1 if first else -1
    for d, lo, hi, tone in ((out, -0.25, 0.05, rgb), (out, 0.85, 0.95, details.STEEL)):
        w.quad([(x0, d, foot + lo), (x1, d, top + lo), (x1, d, top + hi), (x0, d, foot + hi)][::turn], tone)
    w.quad([(x0, out, foot), (x1, out, top), (x1, inner, top), (x0, inner, foot)][::turn], details.CONCRETE)
    w.quad([(x0, inner, foot - 0.25), (x1, inner, top - 0.25), (x1, out, top - 0.25), (x0, out, foot - 0.25)][::turn], tuple(0.6 * v for v in rgb))


def mural(b, side: str, x: tuple, tones: tuple) -> None:  # noqa: ANN001
    """Large leaning fields of colour on a blank part of the wall."""
    w = wall(b, side)
    x0, wide, low, high = x[0] * w.length, (x[1] - x[0]) * w.length, b.base + 0.6, b.eave - 0.5
    w.box(x0, x0 + wide, low, high, MURAL_OUT, tones[0], "ftlr")
    for n, rgb in enumerate(tones[1:]):
        a, lean, d = wide * (n + 0.15) / len(tones), (0.5, -0.4, 0.2)[n % 3] * wide / len(tones), MURAL_OUT + 0.02 * (n + 1)
        z0, z1 = low + (0.0, 0.25, 0.1)[n % 3] * (high - low), high - (0.2, 0.0, 0.35)[n % 3] * (high - low)
        c = wide / len(tones)
        w.quad([(x0 + max(0, a), d, z0), (x0 + a + c, d, z0), (x0 + min(wide, a + c + lean), d, z1), (x0 + max(0, a + lean), d, z1)], rgb)


def pole_sign(b, rgb: tuple) -> None:  # noqa: ANN001
    """A filling station's sign on a pole by the avenue, with no name on it."""
    w = wall(b, "track")
    pole = w.a + w.along * (w.length + 1.2) + w.away * 1.2
    details.block(b.out, *pole, b.base - 0.5, b.base + 5.5, 0.25, 0.25, w.along, details.STEEL, w.plain)
    details.block(b.out, *pole, b.base + 5.5, b.base + 8.0, 1.7, 0.35, w.along, rgb, w.plain)


def porch(b, w: details.Wall, x: float) -> None:  # noqa: ANN001
    """A front door under its own small gable on two posts, up four steps, over the wall from x on."""
    x1, mid, out, floor, top, paint = x + PORCH_W, x + PORCH_W / 2, PORCH_OUT, b.base + 0.5, b.base + PORCH_TOP, b.paint
    w.box(x, x1, b.base, top, PANEL_OUT, paint, "flr")
    w.box(mid - 0.5, mid + 0.5, floor, floor + 2.1, PANEL_OUT + 0.04, details.TRIM, "f")
    w.box(mid - 0.42, mid + 0.42, floor, floor + 2.02, PANEL_OUT + 0.06, WOOD, "f")
    w.box(x, x1, b.base - 0.5, floor, out, details.CONCRETE, "ftlr")
    for n in (1, 2):
        w.box(mid - 0.65, mid + 0.65, b.base - 0.5, floor - 0.17 * n, out + 0.3 * n, details.CONCRETE, "ftlr", out)
    for a in (x + 0.04, x1 - 0.2):
        w.box(a, a + 0.16, floor, top, out - 0.05, details.TRIM, "flr", out - 0.21)
    w.box(x - 0.1, x1 + 0.1, top, top + 0.2, out, details.TRIM, "fblr")
    ridge, back, face = top + 0.2 + 0.36 * PORCH_W, -0.6, out + 0.25
    w.out.add([w.at(*p) for p in ((x - 0.1, out, top + 0.2), (x1 + 0.1, out, top + 0.2), (mid, out, ridge - 0.04))], w.plain[:3], paint)
    w.quad([(x - 0.3, face, top + 0.1), (mid, face, ridge), (mid, back, ridge), (x - 0.3, back, top + 0.1)], ROOFING)
    w.quad([(mid, face, ridge), (x1 + 0.3, face, top + 0.1), (x1 + 0.3, back, top + 0.1), (mid, back, ridge)], ROOFING)
    w.quad([(x - 0.3, face, top - 0.04), (mid, face, ridge - 0.14), (mid, face, ridge), (x - 0.3, face, top + 0.1)], details.TRIM)
    w.quad([(mid, face, ridge - 0.14), (x1 + 0.3, face, top - 0.04), (x1 + 0.3, face, top + 0.1), (mid, face, ridge)], details.TRIM)


def taken(b, w: details.Wall, x0: float, x1: float) -> bool:  # noqa: ANN001
    """Whether the building already has a step, a porch or a canopy standing out from this part of the wall."""
    for co in b.out.co[b.since:]:
        at = co[:, :2] - w.a
        along, away = at @ w.along, at @ w.away
        if (away > 0.5).any() and away.max() < 3.0 and along.max() > x0 and along.min() < x1 and co[:, 2].min() < b.base + 2.5:
            return True
    return False


# ---- the buildings the ride shows
MAROON, SLATE, TAN = (128, 36, 44), (70, 78, 86), (214, 184, 142)
# OpenStreetMap number: (kind or None for the usual one, paint, its parts in building order)
SEEN = {
    # east side, going north from 54th Street
    "w104336311": ("blank", WHITE, ((front, dict(floors=("flat_slide 0", "flat_slide 2"), sides="track south north")), (mural, dict(side="track", x=(0.04, 0.44), tones=((238, 226, 120), (120, 196, 206), (150, 206, 130), (226, 150, 120), (96, 150, 200)))),
                                    (mural, dict(side="track", x=(0.74, 0.9), tones=((196, 224, 130), (90, 180, 170), (240, 214, 110)))), (band, dict(z0=-0.4, z1=0.1, rgb=GREY)))),
    "w477589369": ("shop", (238, 212, 132), ((front, dict(floors=("shop_ground 6", "side_stucco 0"), sides="track south", lots=2)), (band, dict(z0=-2.6, z1=0.3, rgb=RED, out=0.28, sides="track", x=(0.0, 0.55))),
                                             (band, dict(z0=0.2, z1=2.5, rgb=BLUE, out=0.22, sides="south", x=(0.1, 0.5))))),
    "w226365561": ("blank", (244, 224, 158), ((front, dict(floors=("short 0",), sides="track south")), (awnings, dict(rgb=SLATE, top=4.1, count=5, share=0.36, out=0.9, drop_m=0.9)),
                                              (band, dict(z0=-0.35, z1=0.3, rgb=WHITE, out=0.25)))),
    "w477590514": ("blank", WHITE, ((front, dict(floors=("works_block 0",))), (band, dict(z0=-1.5, z1=0.5, rgb=WHITE, out=0.18, sides="south")), (letters, dict(rgb=(60, 76, 120), z=3.3, side="south", x=(0.1, 0.7), count=14)),
                                    (band, dict(z0=0.1, z1=2.4, rgb=BLUE, out=0.2, sides="south", x=(0.3, 0.75))), (awnings, dict(rgb=RED, top=4.4, drop_m=1.5)))),
    "w477590355": ("shop", (216, 212, 204), ((front, dict(floors=("shop_ground 1", "flat_slide 0"))), (band, dict(z0=3.5, z1=3.85, rgb=WHITE, out=0.35)), (band, dict(z0=-0.3, z1=0.35, rgb=WHITE, out=0.45)),
                                             (awnings, dict(rgb=BLUE, top=2.9, count=4, share=0.6)))),
    "w306604815": ("shop", TAN, ((front, dict(floors=("shop_ground 3", "shop_upper 1"), sides="track south", lots=2)), (band, dict(z0=2.9, z1=3.5, rgb=(66, 60, 58), out=0.9, sides="track south")),
                                 (band, dict(z0=-0.5, z1=0.1, rgb=(188, 154, 112), out=0.4)))),
    "w477590184": ("blank", WHITE, ((front, dict(floors=("shop_ground 2",))), (false_front, dict(up=1.9, rgb=WHITE, trim=GREEN, out=0.5)), (band, dict(z0=2.5, z1=3.0, rgb=GREEN, out=1.1, sides="track")),
                                    (letters, dict(rgb=RED, z=4.1, side="track", x=(0.3, 0.6), count=5, d=0.52)))),
    "w475899915": ("blank", (232, 242, 236), ((front, dict(floors=("shop_ground 5",))), (false_front, dict(up=1.7, rgb=(232, 242, 236), trim=GREEN, stepped=True, out=0.5)), (awnings, dict(rgb=GREEN, top=2.9)))),
    "w475901299": ("blank", GREY, ((front, dict(floors=("shop_ground 3",))), (band, dict(z0=-1.3, z1=0.3, rgb=WHITE, out=0.4, sides="track")))),
    "w475900067": ("blank", WHITE, ((front, dict(floors=("shop_ground 7",), sides="track north")), (band, dict(z0=-0.9, z1=0.2, rgb=SLATE, out=0.5, sides="track north")))),
    "w475901098": ("row", (234, 212, 188), ((front, dict(floors=("flat_ground 0", "flat_slide 1"), sides="track south")), (gallery, dict(side="south", z=4.7, rgb=(226, 206, 186), doors=6)), (stairs, dict(side="south", z=4.7, rgb=(226, 206, 186))),
                                              (gallery, dict(side="track", z=4.7, rgb=(226, 206, 186), doors=2)), (band, dict(z0=-0.9, z1=0.25, rgb=RED, out=1.75, sides="track south")))),
    "w475900607": ("shop", WHITE, ((front, dict(floors=("shop_ground 5", "shop_upper 1"))), (awnings, dict(rgb=(206, 66, 56), top=3.0, drop_m=0.6)))),
    "w475899954": ("blank", WHITE, ((front, dict(floors=("shop_ground 7", "flat_slide 2"), sides="track north")), (band, dict(z0=-2.1, z1=-1.6, rgb=MAROON, out=0.24, sides="track north")), (band, dict(z0=-0.3, z1=0.2, rgb=WHITE, out=0.5)))),
    "w475900127": ("blank", (240, 238, 234), ((front, dict(floors=("flat_ground 1", "flat_slide 0"), sides="track south")), (gallery, dict(side="south", z=3.0, rgb=(206, 200, 194), doors=4)),
                                              (stairs, dict(side="south", z=3.0, rgb=(206, 200, 194))), (band, dict(z0=-0.25, z1=0.1, rgb=WHITE, out=1.4)))),
    "w311302223": (None, (234, 220, 216), ()), "w311302213": (None, (244, 240, 226), ()), "w311302212": (None, (238, 232, 220), ()),
    "w475900585": ("row", (198, 228, 180), ((band, dict(z0=-0.15, z1=0.12, rgb=WHITE, out=0.5)),)),
    "w475900991": ("row", (234, 186, 112), ((band, dict(z0=-0.15, z1=0.12, rgb=WHITE, out=0.5)),)),
    "w475901304": ("row", WHITE, ()), "w475900356": ("row", (226, 196, 176), ()), "w475901308": ("row", WHITE, ()),
    "w475899962": ("flats", (228, 238, 238), ((band, dict(z0=-3.0, z1=-2.8, rgb=GREY, out=0.5)), (band, dict(z0=-0.1, z1=0.3, rgb=SLATE, out=1.1)))),
    "w475900736": ("row", (246, 234, 184), ((false_front, dict(up=0.6, rgb=(246, 234, 184), trim=WHITE, stepped=True)),)),
    "w475900595": ("row", (218, 230, 236), ()), "w475900907": ("row", CREAM, ()),
    "w469024707": ("shop", (236, 196, 180), ((front, dict(floors=("shop_ground 7", "shop_upper 3"), sides="track south", lots=3)), (awnings, dict(rgb=MAROON, top=3.4, side="track", out=1.4)), (awnings, dict(rgb=MAROON, top=3.4, side="south", out=1.4, share=0.98)),
                                             (band, dict(z0=0.1, z1=0.9, rgb=(138, 104, 176), out=0.2, sides="track south")))),
    # west side
    "w310320440": ("flats", (230, 222, 198), ()), "w477590643": ("flats", (226, 214, 184), ()), "w310320441": (None, (230, 226, 218), ()), "w477590875": ("shop", (184, 100, 94), ()),
    "w477588677": ("shop", WHITE, ((front, dict(floors=("shop_ground 0",), sides="track south north")), (band, dict(z0=-1.0, z1=0.1, rgb=WHITE, out=0.9)), (band, dict(z0=-0.7, z1=-0.35, rgb=RED, out=0.94)), (pole_sign, dict(rgb=WHITE)))),
    "w477590792": ("shop", (226, 206, 160), ((band, dict(z0=-0.7, z1=0.1, rgb=(112, 96, 84), out=1.2)),)),
    "w1242670491": ("row", (140, 152, 158), ((band, dict(z0=0.0, z1=0.75, rgb=(206, 182, 108), out=0.1)),)), "w1242670490": ("row", (150, 162, 168), ()), "w475900415": ("flats", (236, 238, 240), ()),
    "w475900817": ("row", (226, 228, 230), ()), "w475900105": ("shop", (160, 106, 92), ()), "w475900206": ("shop", (168, 114, 98), ()),
}


def kind(row: dict, ring: np.ndarray, height: float) -> str | None:
    """What the ride shows; else a flat-roofed block of two or three storeys the lidar is sure of is flats over garages."""
    if row["id"] in SEEN:
        return SEEN[row["id"]][0]
    plain = not (row.get("shop") or row.get("works") or row.get("face"))
    sure = row.get("roof") == "flat" and row.get("agree", 0.0) >= fronts.SURE_ROOF and row["id"][0] != "l"
    return "row" if plain and sure and 5.4 < height < 9.5 and 90.0 < abs(fronts.area(ring)) < fronts.FLATS_M2 and row.get("type") != "apartments" else None


def flats(b) -> None:  # noqa: ANN001
    """One paint, for half of them a thin roof edge, and for some with a free side a walkway and stairs along it."""
    repaint(b, b.paint)
    if b.seed % 2:
        band(b, -0.12, 0.12, details.TRIM if b.seed % 3 else b.paint, 0.5)
    for side in ("south", "north"):
        w = wall(b, side)
        if b.seed % 5 < 2 and w.length > 12 and b.site.around.free(b.site.i, w.a, w.a + w.along * w.length, 3.2):
            storeys = max(2, round((b.eave - b.base) / fronts.STOREY_M))
            z = (b.eave - b.base) * (storeys - 1) / storeys
            gallery(b, side, z, b.paint, max(2, round(w.length / 5)))
            stairs(b, side, z, b.paint)
            return


def extras(b) -> None:  # noqa: ANN001
    """The listed buildings as the ride shows them, the rest by rule."""
    if b.row["id"] in SEEN:
        _, paint, parts = SEEN[b.row["id"]]
        repaint(b, paint)
        if parts:
            drop(b, details.AWNINGS)
        for part, how in parts:
            part(b, **how)
        return
    if b.site.d_track > NEAR_M:
        return
    if b.kind == "row" and b.flat:
        flats(b)
    street = b.street()
    if b.kind != "house" or b.flat or street is None or b.site.d_track > PORCH_M or b.eave - b.base < PORCH_TOP:
        return
    p, q = b.ring[street], b.ring[(street + 1) % len(b.ring)]
    w = fronts.plain_wall(b.out, p, q)
    if w.length < PORCH_W + 1.5 or not b.site.around.free(b.site.i, p, q, PORCH_OUT + 0.8):
        return
    places = [w.length * s - PORCH_W / 2 for s in ((0.5, 0.25, 0.75), (0.25, 0.5, 0.75), (0.75, 0.5, 0.25))[b.seed % 3]]
    for x in places:
        if x > 0.4 and x + PORCH_W < w.length - 0.4 and not taken(b, w, -1.0, w.length + 1.0):
            porch(b, w, x)
            return


def check() -> None:
    from types import SimpleNamespace
    from house_districts import Building
    ring = np.array([[0, 0], [12, 0], [12, 20], [0, 20]], float)  # the track stands west of it
    def block(osm: str, what: str, flat: bool = True) -> Building:
        around = SimpleNamespace(hidden=lambda *_: -np.inf, free=lambda *_: True)
        site = SimpleNamespace(toward=np.array([-25.0, 0.0]), d_track=20.0, i=0, around=around, level=lambda p, q: details.NEAR)
        out, paint = fronts.Quads(), (200.0, 180.0, 160.0)
        out.add([(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)], fronts.PLAIN, paint)
        return Building(out, {"id": osm, "front": 3}, ring, 0.0, 6.0, 8.0, flat, what, "stucco", paint, 5, site)

    b = block("w1", "shop")
    assert np.allclose(wall(b, "track").away, (-1, 0)) and np.allclose(wall(b, "south").away, (0, -1)) and np.allclose(wall(b, "north").away, (0, 1))
    repaint(b, (100, 90, 80))
    assert b.out.rgb[0] == (100, 90, 80) and b.paint == (100, 90, 80)
    for osm in SEEN:
        b = block(osm, SEEN[osm][0] or "house", False)
        extras(b)
        at = np.concatenate(b.out.co)
        assert np.isfinite(at).all() and at[:, 0].min() > -6 and at[:, 0].max() < 18 and at[:, 2].max() < 15.0, osm
    b, counts = block("w7", "house", False), []
    for _ in range(2):
        extras(b)
        counts.append(len(b.out.co))
    assert counts[0] == counts[1] > 20, "a house with a bare front gets one porch"
    assert kind(row := {"id": "w9", "roof": "flat", "agree": 0.99, "type": "yes"}, ring, 6.5) == "row" and kind(row, ring, 3.0) is None and kind({**row, "shop": True}, ring, 6.5) is None
    print("district_mlk_way: ok")


if __name__ == "__main__":
    check()
