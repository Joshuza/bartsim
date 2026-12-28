"""Four tall buildings of downtown Oakland that a rider sees over the freeway from far off: two new
apartment towers and one a little older, and the blue office slab of 1959. Build them with
landmarks_east_towers.py or with the rest of the East Bay.

Plans: the map's outlines, split into tower and low base with aerial photos and, for 1330 Broadway, with the lidar.
Roofs were checked against two long views: the Cab Cam ride southbound at 121.5 to 122 s, and a photo from
Kensington (KENSINGTON below) in which the low sun picks out every step of the crowns. Both were scaled by the two
roofs of 1330 Broadway, which the lidar knows; they put the crowns of the two newest towers 9 to 13 m above the
published heights, which must count to the roof of the top floor only. Good to about 3 m.
No train comes nearer than 570 m, so the near model leaves out whatever is smaller than a window.

Imported by landmarks_east.py, which builds them (the command is in landmark_kit.py, step 3, with landmarks_east.py).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_faces import Wall, grid, sides  # noqa: E402
from landmark_kit import CONCRETE, DARK_GLASS, GRAVEL, SINK_M, Model, Style, landmark, main, mix  # noqa: E402

TOWER = dict(near_m=1200, show_m=9000)
COMMONS = "https://commons.wikimedia.org/wiki/File:"
KENSINGTON = COMMONS + "Oakland,_CA_skyline_banner_(2025).jpg"
ROOF, DARK = (0.34, 0.34, 0.33), (0.03, 0.035, 0.04)
FLOOR = 3.05  # metres from floor to floor in all three apartment towers: their height over their number of floors


def plan(corner, north):
    """A ruler laid along the streets: f(e, n) is the spot e metres towards Franklin Street and n metres up Broadway
    from a building's south-west corner."""
    n = np.asarray(north, float) / np.hypot(*north)
    east = np.array([n[1], -n[0]])
    return lambda e, up: np.asarray(corner, float) + east * e + n * up


def shape(f, corners) -> np.ndarray:
    return np.array([f(e, n) for e, n in corners])


def balconies(m: Model, w: Wall, u0: float, u1: float, z0: float, z1: float, every: float, rgb, deep: float = 0.0) -> None:
    """A column of balconies: a dark slot with a railing at each level, and the floor you see from below.
    deep is how far back the slot goes; with 0 the wall behind it has been drawn already."""
    if deep:
        a, b, c, d = w.at(u0), w.at(u0, -deep), w.at(u1, -deep), w.at(u1)
        for p, q in ((a, b), (b, c), (c, d)):
            m.panel(p, q, z0, z1, DARK)
    for k in range(round((z1 - z0) / every)):
        z = z0 + k * every
        w.patch(u0, u1, z, z + 1.25, rgb)
        if m.near and deep:
            m.quad("matte", [(*p, z) for p in (w.at(u0, -deep), w.at(u1, -deep), w.at(u1), w.at(u0))], mix(rgb, (0, 0, 0), 0.4))


# ------------------------------------------------------------------ 1900 Broadway

CHAMPAGNE = (0.44, 0.37, 0.27)
SKY_GLASS = Style("curtain", glass=(0.055, 0.115, 0.20), frame=(0.10, 0.15, 0.21), bay=3.0, storey=FLOOR, fin=0.0, blinds=0.05, lamps=0.02, far_storeys=3)


def champagne_wall(m: Model, w: Wall, z0: float, z1: float) -> None:
    """Blue glass with pale metal fins two floors tall, each row moved half a step along from the one below."""
    step, rows = 3.0, round((z1 - z0) / (2 * FLOOR))
    if not m.near:  # far off the fins melt into paler stripes, wide enough not to flicker
        return _champagne_far(w, z0, z1)
    m.wall(w.p, w.at(w.length), z0, z1, SKY_GLASS)
    tall = (z1 - z0) / rows
    for r in range(rows):
        u = 0.6 + step / 2 * (r % 2)
        while u < w.length - 0.5:
            w.patch(u, u + 0.45, z0 + r * tall, z0 + (r + 1) * tall, CHAMPAGNE, "metal", 0.25)
            u += step
    return None


def _champagne_far(w: Wall, z0: float, z1: float) -> None:
    rows, pairs = 6, max(1, round(w.length / 5.5))
    tall, wide = (z1 - z0) / rows, w.length / pairs / 2
    pale = mix(SKY_GLASS.glass, CHAMPAGNE, 0.25)
    for r in range(rows):
        for k in range(pairs * 2):
            w.patch(k * wide, (k + 1) * wide, z0 + r * tall, z0 + (r + 1) * tall, pale if (k + r) % 2 else SKY_GLASS.glass, "glass")


@landmark("broadway_1900", refs=["https://sfyimby.com/?p=24921", "https://sfyimby.com/?p=15548", KENSINGTON], **TOWER)
def broadway_1900(m: Model) -> None:
    """Blue glass with champagne fins, 39 floors and 120.4 m (395 ft) to the main roof, a slot of big terraces
    on Broadway and a tan screen round the machines. The step in the south wall is ASSUMED 1.2 m deep."""
    f = plan((-25.6, -5.5), (25.7, 52.1))
    low, top, roof = 12.0, 120.4, 125.2
    slot = (37.0, 46.5)
    ring = shape(f, [(0, 0), (15, 0), (15, 1.2), (28, 1.2), (28, 58), (0, 58), (0, slot[1]), (4, slot[1]), (4, slot[0]), (0, slot[0])])
    m.skin(ring, -SINK_M, 0, CONCRETE)
    for i, (p, q) in enumerate(sides(ring)):
        w = Wall(m, p, q)
        if i == 7:
            balconies(m, Wall(m, f(0, slot[1]), f(0, slot[0])), 0, slot[1] - slot[0], low, top, 2 * FLOOR, (0.36, 0.33, 0.28))
        if w.length < 5 or i == 7:
            m.panel(p, q, 0, top, DARK)
            continue
        m.wall(p, q, 0, low, Style("bands", wall=(0.34, 0.32, 0.28), glass=DARK_GLASS, bay=4, storey=6, win_h=0.6, fin=0, far_storeys=2))
        champagne_wall(m, w, low, top)
    m.flat(ring, top, ROOF)
    _crown_1900(m, f, top, roof)
    base = shape(f, [(12, -21), (45, -21), (45, 18), (28, 18), (28, 1.2), (12, 0)])  # the low part with the pool on its roof
    m.skin(base, -SINK_M, 0, CONCRETE)
    m.walls(base, 0, 16, Style("punched", wall=(0.40, 0.38, 0.34), bay=5, storey=4, win_w=0.5, far_storeys=2), skip=(3, 4))
    m.flat(base, 16, GRAVEL)


def _crown_1900(m: Model, f, top: float, roof: float) -> None:
    """The set-back top floor, the thin roof over its terrace, and the screen: highest at the north end of Broadway."""
    tan = (0.46, 0.40, 0.31)
    for e0, e1, n0, n1 in ((2.5, 25.5, 6, 37), (4, 25.5, 37, 46.5)):
        m.walls(shape(f, [(e0, n0), (e1, n0), (e1, n1), (e0, n1)]), top, roof - 0.5, Style("curtain", glass=(0.09, 0.14, 0.19), frame=(0.3, 0.33, 0.35), bay=3, storey=4.5, fin=0))
    m.block(shape(f, [(1.0, 1.5), (26.5, 2.5), (26.5, 46.4), (4.1, 46.4), (4.1, 37), (1.0, 37)]), roof - 0.5, roof, (0.42, 0.45, 0.47), top_rgb=ROOF, under=True)
    m.block(shape(f, [(0.05, 46.5), (12.5, 46.5), (12.5, 57.9), (0.05, 57.9)]), top, 133.0, tan, top_rgb=ROOF)
    m.block(shape(f, [(1.5, 13), (20, 13), (20, 46.4), (1.5, 46.4)]), roof + 0.02, 130.8, tan, top_rgb=ROOF)


# ------------------------------------------------------------------ The Alfred

LIMESTONE = Style("punched", wall=(0.56, 0.51, 0.44), glass=(0.06, 0.075, 0.085), bay=3.7, storey=FLOOR, win_w=0.56, win_h=0.68, sill=0.12, depth=0.25, blinds=0.08, lamps=0.02)
SEA_GLASS = Style("curtain", glass=(0.065, 0.145, 0.155), frame=(0.30, 0.34, 0.36), bay=2.4, storey=FLOOR, fin=0.0, blinds=0.07, lamps=0.02, far_storeys=2)


@landmark("the_alfred", refs=["https://scb.com/?p=24126", COMMONS + "Broadway_northbound_at_14th_Street,_May_2020.jpg",
                              COMMONS + "Aerial_view_of_Uptown_Oakland_and_Lakeside_(2),_September_2022.JPG", KENSINGTON], **TOWER)
def the_alfred(m: Model) -> None:
    """Apartments at 17th and Broadway, 34 floors: a warm stone-coloured grid with two dark columns of balconies to the south,
    green glass on Broadway, and a north part that rises 11 m above the rest, to the 116 m
    of the map; the older lidar saw 112 m.
    The north and east walls are only known from far away: their window pattern is ASSUMED."""
    f = plan((-29.8, -10.1), (19.9, 40.0))
    deck, roof, high = 20.0, 105.0, 116.1
    ring = shape(f, [(0, 18.2), (18, 19.2), (44.2, 18.2), (44.2, 44.6), (0, 44.6), (0, 35.2), (3, 35.2), (3, 31.8), (0, 31.8)])
    walls = sides(ring)
    for p, q in walls[:2]:
        grid(m, p, q, deck + 4, roof, LIMESTONE)
        m.panel(p, q, deck, deck + 4, DARK)  # the open terrace under the tower
    _alfred_balconies(m, walls, deck + 4, roof)
    grid(m, *walls[3], deck, high - 7, LIMESTONE)
    m.panel(*walls[3], 0, deck, SEA_GLASS.frame)
    m.panel(*walls[3], high - 7, high, (0.14, 0.17, 0.18))
    for i in (2, 4, 5, 6, 7, 8):
        p, q = walls[i]
        m.wall(p, q, deck if i in (2, 8) else 0, high if i == 4 else roof, SEA_GLASS)
    m.flat(ring, roof, ROOF)
    top = shape(f, [(0, 35.2), (44.2, 35.2), (44.2, 44.6), (0, 44.6)])  # the taller north part, grey metal on its back
    for i in (0, 1):
        m.panel(*sides(top)[i], roof, high, (0.33, 0.35, 0.37))
    m.flat(top, high, ROOF)
    _alfred_low_parts(m, f, deck, roof)


def _alfred_balconies(m: Model, walls, low: float, roof: float) -> None:
    """Both dark columns on the stone side: the third and the seventh of twelve bays, seen from the street."""
    for (p, q), share in ((walls[0], 2.5 / 4.9), (walls[1], 1.6 / 7.1)):
        w = Wall(m, p, q)
        u = w.length * share
        w.patch(u - 1.7, u + 1.7, low, roof - 1.5, DARK, out=0.12)
        if m.near:
            for k in range(round((roof - low) / FLOOR) - 1):
                w.proud(u - 1.7, u + 1.7, low + k * FLOOR, low + k * FLOOR + 1.1, 1.3, (0.17, 0.20, 0.22), back=0.2)


def _alfred_low_parts(m: Model, f, deck: float, roof: float) -> None:
    """The garage behind its pleated metal screen, and the steel frame that stands round the roof terrace."""
    base = shape(f, [(0, 0), (44.2, 0), (44.2, 44.6), (3.1, 44.6), (3.1, 35), (0, 35)])
    hidden = (2, 3, 4)  # against or inside the tower
    m.skin(base, -SINK_M, 0, CONCRETE)
    m.walls(base, 0, 5, Style("curtain", glass=DARK_GLASS, bay=4, storey=5, fin=0), skip=hidden)
    m.walls(base, 5, deck, Style("bands", wall=(0.50, 0.50, 0.51), glass=(0.20, 0.19, 0.18), bay=5, storey=3.75, win_h=0.08, fin=0, blinds=0, lamps=0), skip=hidden)
    m.flat(base, deck, GRAVEL)
    if not m.near:
        return
    steel, spots = (0.16, 0.19, 0.21), [f(0.6, 31), f(0.6, 18.9), f(18, 19.8), f(43.6, 18.9)]
    for a, b in zip(spots, spots[1:]):
        for z in (roof + 4.5, roof + 6.8):
            m.beam((*a, z), (*b, z), 0.35, steel)
        for share in np.linspace(0, 1, 5):
            p = a + (b - a) * share
            m.beam((*p, roof), (*p, roof + 6.8), 0.3, steel)


# ------------------------------------------------------------------ Atlas

FRAME = (0.41, 0.40, 0.38)
NIGHT_GLASS = Style("curtain", glass=(0.04, 0.085, 0.14), frame=(0.035, 0.045, 0.055), bay=2.6, storey=FLOOR, fin=0.0, blinds=0.05, lamps=0.02, far_storeys=3)


def two_floor_grid(m: Model, w: Wall, u0: float, u1: float, z0: float, z1: float) -> None:
    """Grey posts and beams that hold the windows in pairs, two floors to a frame."""
    if not m.near:
        grid(m, w.at(u0), w.at(u1), z0, z1, Style("punched", wall=FRAME, glass=NIGHT_GLASS.glass, bay=3.4, storey=2 * FLOOR, win_w=0.74, win_h=0.86, sill=0.07), 3)
        return
    bays, rows = round((u1 - u0) / 3.4), round((z1 - z0) / (2 * FLOOR))
    wide, tall, post, beam = (u1 - u0) / bays, (z1 - z0) / rows, 0.42, 0.45
    for r in range(rows):
        low = z0 + r * tall
        w.patch(u0, u1, low, low + 2 * beam, FRAME)
        for k in range(bays):
            a, b, half = u0 + k * wide + post, u0 + (k + 1) * wide - post, low + tall / 2 + beam
            for bottom, top in ((low + 2 * beam, half - 0.35), (half + 0.35, low + tall)):
                colour, mat = m.pane(NIGHT_GLASS)
                w.patch(a, b, bottom, top, colour, mat, -0.02)
            w.patch(a, b, half - 0.35, half + 0.35, NIGHT_GLASS.frame, out=-0.02)
    for k in range(bays + 1):
        u = u0 + k * wide
        w.proud(max(u - post, u0), min(u + post, u1), z0, z1, 0.2, FRAME)


def _atlas_side(m: Model, p, q, low: float, shoulder: float, top: float, glass_first: bool) -> None:
    """One side of the tower: the grid, a column of balconies, then dark glass that runs on to the very top. Seen from
    the street the glass is on the right on the two long sides and on the left on the two short ones."""
    w = Wall(m, p, q)
    share = 0.47 if glass_first else 0.34
    edge, slot = w.length * share, 2.2
    if glass_first:
        glass, column, frame = (0, edge - slot), (edge - slot, edge), (edge, w.length)
    else:
        glass, column, frame = (w.length - edge + slot, w.length), (w.length - edge, w.length - edge + slot), (0, w.length - edge)
    m.wall(w.at(glass[0]), w.at(glass[1]), low, top, NIGHT_GLASS)
    balconies(m, w, *column, low, shoulder, FLOOR, (0.10, 0.12, 0.14), 1.5)
    w.patch(*column, shoulder, top, NIGHT_GLASS.frame)
    two_floor_grid(m, w, *frame, low, shoulder)
    m.wall(w.at(frame[0], -0.6), w.at(frame[1], -0.6), shoulder, top, Style("curtain", glass=(0.07, 0.13, 0.19), frame=(0.12, 0.16, 0.19), bay=1.7, storey=4.2, fin=0, blinds=0, lamps=0))
    inner = w.at(frame[0] if glass_first else frame[1])  # close the step where the set-back glass meets the balconies
    behind = inner - w.n * 0.6
    m.panel(*((behind, inner) if glass_first else (inner, behind)), shoulder, top, NIGHT_GLASS.frame)
    m.panel(*((inner, behind) if glass_first else (behind, inner)), shoulder, top, NIGHT_GLASS.frame)
    m.quad("matte", [(*x, shoulder) for x in (w.at(frame[0]), w.at(frame[1]), w.at(frame[1], -0.6), w.at(frame[0], -0.6))], FRAME)


@landmark("atlas_oakland", refs=["https://sfyimby.com/2021/01/construction-finished-for-385-14th-street-downtown-oakland.html",
                                 "https://sfyimby.com/2021/08/sfyimby-visits-atlas-downtown-oaklands-tallest-residential-tower.html",
                                 COMMONS + "Aerial_view_of_Downtown_Oakland,_December_2022.JPG", KENSINGTON], **TOWER)
def atlas_oakland(m: Model) -> None:
    """Apartments on Franklin Street, 40 floors and 122 m (400 ft) before its crown: a grey grid whose opposite corners turn to dark glass, over
    a low block round a courtyard. The courtyard's size is ASSUMED."""
    f = plan((-51.8, 0.5), (23.1, 46.9))
    shoulder, top, wide, long = 118.0, 125.3, 24.0, 52.3
    ring = shape(f, [(0, 0), (wide, 0), (wide, long), (0, long)])
    m.skin(ring, -SINK_M, 6, (0.06, 0.06, 0.06))
    for i, (p, q) in enumerate(sides(ring)):
        _atlas_side(m, p, q, 6, shoulder, top, glass_first=i % 2 == 0)
    m.flat(ring, top - 0.3, ROOF)
    m.block(shape(f, [(2, 15), (wide - 6, 15), (wide - 6, long - 2), (2, long - 2)]), top - 0.3, 131.5, (0.50, 0.48, 0.44), top_rgb=ROOF)
    _atlas_block(m, f, wide, long)


def _atlas_block(m: Model, f, wide: float, long: float) -> None:
    """The low block of 29 m (95 ft): cream panels, dark brown at the corner of 13th and Webster and along the top floor."""
    yard = [f(wide, 37), f(wide + 22, 37), f(wide + 22, 15), f(wide, 15)]
    south = [(-52.9, -7.6), (-41.4, -12.9), (27.1, -48.2)]
    ring = np.array([f(wide, long), *yard, f(wide, 0), f(0, 0), *south, (54.4, 7.8)], float)
    cream = Style("punched", wall=(0.50, 0.46, 0.39), glass=(0.07, 0.09, 0.10), bay=4.2, storey=3.3, win_w=0.55, win_h=0.66, sill=0.17, far_storeys=2)
    brown = Style("punched", wall=(0.075, 0.065, 0.062), glass=(0.09, 0.13, 0.15), bay=4.2, storey=3.3, win_w=0.55, win_h=0.66, sill=0.17, far_storeys=2)
    for i, (p, q) in enumerate(sides(ring)):
        if i in (0, 4, 5):  # these stand against the tower
            continue
        w, dark = Wall(m, p, q), 18.0
        m.panel(p, q, -SINK_M, 0, CONCRETE)
        m.wall(p, q, 0, 8, Style("curtain", glass=DARK_GLASS, frame=brown.wall, bay=5, storey=4, fin=0, far_storeys=2))
        parts = {8: ((0, w.length - dark, cream), (w.length - dark, w.length, brown)), 9: ((0, dark, brown), (dark, w.length, cream))}
        for u0, u1, style in parts.get(i, ((0, w.length, cream),)):
            grid(m, w.at(u0), w.at(u1), 8, 25.7, style, 3)
        grid(m, p, q, 25.7, 29, brown, 3)
    m.flat(ring, 29, (0.27, 0.27, 0.27))
    m.flat(np.array(yard), 13, (0.20, 0.22, 0.14))


# ------------------------------------------------------------------ 1330 Broadway

@landmark("broadway_1330", refs=[COMMONS + "1330_Broadway,_Oakland.jpg", COMMONS + "1330_Broadway,_Oakland_2.jpg",
                                 COMMONS + "Aerial_view_of_Downtown_Oakland,_December_2022.JPG"], **TOWER)
def broadway_1330(m: Model) -> None:
    """The office slab of 1959 over 14th Street: stripes of blue glass and blue-grey metal between thin bright bars, held up
    over a two-storey base, with a plain concrete stem behind it that rises above the roof. Shape and heights from the lidar."""
    up = m.site.up
    slab = np.array([(-33.2, 11.2), (28.6, -20.3), (37.3, -2.8), (-24.8, 27.9)])
    stem = np.array([(-15.8, -9.0), (-2.0, -15.6), (6.2, 1.5), (-8.2, 8.3)])
    base, soffit, roof = up(23.4), 14.2, up(89.8)
    blue = Style("bands", wall=(0.115, 0.145, 0.165), glass=(0.08, 0.20, 0.28), frame=(0.36, 0.38, 0.39), bay=1.75, storey=3.95, sill=0.28,
                 win_h=0.52, fin=0.09, depth=0.02, blinds=0.04, lamps=0.01)
    pale = (0.36, 0.385, 0.385)
    m.skin(m.site.outline, -SINK_M, 0, CONCRETE)
    m.walls(m.site.outline, 0, 5, Style("punched", wall=(0.48, 0.43, 0.38), bay=6, storey=5, win_w=0.6))
    m.walls(m.site.outline, 5, base, Style("curtain", glass=(0.07, 0.085, 0.085), frame=(0.25, 0.26, 0.26), bay=2.4, storey=base - 5, fin=0))
    m.flat(m.site.outline, base, GRAVEL)
    middle = slab.mean(axis=0)
    m.skin(middle + (slab - middle) * (0.94, 0.80), base, soffit, DARK)
    m.flat(slab, soffit, (0.16, 0.17, 0.17), down=True)
    m.walls(slab, soffit, roof - 0.8, blue)
    m.skin(slab, roof - 0.8, roof, pale)
    m.flat(slab, roof, (0.50, 0.50, 0.49))
    m.block(stem, base, up(104.5), pale, top_rgb=ROOF)


if __name__ == "__main__":
    main("east")
