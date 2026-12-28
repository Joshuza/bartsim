"""The parts of a house that stand out from its walls: window frames, porches, canopies, garage surrounds,
balconies, awnings, eaves, parapets, chimneys and the plant on flat roofs. They go into the same mesh and the same
picture as the walls (house_fronts.py), so they cost triangles and no draw call. Where they sit on a wall comes
from the atlas (pipeline/house_atlas.py, "parts"), so a frame always lands on its painted window.

How much is built depends on the distance from the track and on whether the wall faces it:
  CLOSE  under 40 m: frames round every window, steps, porch posts
  NEAR   under 90 m: porches, canopies, garage surrounds, balconies, awnings; a head and a sill up to 60 m
  SEEN   under 330 m: bay windows; under 150 m eaves, parapets and chimneys
  FAR    flat walls

Sizes are common practice and ASSUMED for any one house: window trim 1x4 to 1x6 (9 to 14 cm), porches 6 ft deep
(1.8 m), eaves 22 in (0.55 m), awnings and canopies 2 to 4 ft deep, parapet copings about 30 cm wide.

  tools/lidar/.venv/bin/python blender/house_details.py      runs the check
"""
from __future__ import annotations

import numpy as np

from house_outlines import ears
from house_places import inside

FAR, SEEN, NEAR, CLOSE = range(4)
FAR_PARAPET_M = 0.03  # how thick a parapet seen only from afar is
CLOSE_M, SILL_M, NEAR_M, EDGE_M = 40.0, 60.0, 90.0, 150.0
TRIM, CONCRETE, STEEL = (238, 238, 232), (176, 174, 168), (168, 172, 174)
DARK_TRIMS = ((92, 86, 80), (72, 82, 88), (104, 78, 64), (70, 84, 74))  # brown, slate, red-brown and green window frames
FRAME_W, FRAME_OUT = 0.10, 0.09
PORCH_OUT, CANOPY_OUT, AWNING_OUT, BALCONY_OUT = 1.8, 0.8, 1.1, 1.1
EAVE_OUT, FASCIA, STEEPEST = 0.55, 0.18, 1.3
AWNINGS = ((150, 44, 40), (40, 84, 62), (36, 62, 110), (196, 160, 84), (70, 72, 76), (210, 206, 196))
ROOF_TILE_M2, MOST_PLANT = 450.0, 9
GEAR_M2, MOST_GEAR = 70.0, 16  # roof_gear()
CHIMNEY_CLEAR_M, CHIMNEY_OVER_M = 3.05, 0.61
CHIMNEYS = ((146, 116, 106), (214, 210, 200), (164, 134, 122))  # paler than brick: the film's colours turn a strong red into orange
CANOPY_DEEP, CANOPY_BAY_M, POST_IN = 0.35, 9.0, 0.4  # a roof on posts: its edge, and one post for about every three cars
HALL_M2, PANEL_STEP, MOST_PANELS = 1500.0, (9.0, 13.0), 70  # rows of skylights on halls and stores this large


def level_of(d_track: float, fine_m: float, faces_track: bool) -> int:
    if d_track >= fine_m:
        return FAR
    return (CLOSE if d_track < CLOSE_M else NEAR if d_track < NEAR_M else SEEN) if faces_track else SEEN


class Wall:
    """A frame of reference on one piece of wall: x along it from its left end, z upright, d out from it."""

    def __init__(self, out, a: np.ndarray, c: np.ndarray, plain: list) -> None:  # noqa: ANN001
        self.out, self.a, self.length = out, np.asarray(a, float), float(np.hypot(*(c - a)))
        self.along = (np.asarray(c, float) - a) / self.length
        self.away = np.array([self.along[1], -self.along[0]])
        self.plain = self.striped = plain  # the atlas corners of plain colour, and of an awning's stripes where the caller has them

    def at(self, x: float, d: float, z: float) -> tuple:
        return (*(self.a + self.along * x + self.away * d), z)

    def quad(self, corners, rgb, uv=None) -> None:  # noqa: ANN001
        self.out.add([self.at(*p) for p in corners], uv or self.plain, rgb)

    def box(self, x0: float, x1: float, z0: float, z1: float, d: float, rgb, faces: str = "ftblr", d0: float = 0.0, uv=None) -> None:  # noqa: ANN001
        """A block on the wall, standing out from d0 to d. faces: front, top, bottom, left, right."""
        for f in faces:
            self.quad({"f": ((x0, d, z0), (x1, d, z0), (x1, d, z1), (x0, d, z1)), "t": ((x0, d, z1), (x1, d, z1), (x1, d0, z1), (x0, d0, z1)),
                       "b": ((x0, d0, z0), (x1, d0, z0), (x1, d, z0), (x0, d, z0)), "l": ((x0, d0, z0), (x0, d, z0), (x0, d, z1), (x0, d0, z1)),
                       "r": ((x1, d, z0), (x1, d0, z0), (x1, d0, z1), (x1, d, z1))}[f], rgb, uv if f == "f" else None)


def trim_of(paint: tuple, seed: int) -> tuple:
    """The colour of a house's window frames: white on five houses in ten, the wall's own on three, dark on two. ASSUMED
    shares, after the Ohlone Greenway and Adeline walks (PDRET-3v-PE, TvfaP6b9OqE)."""
    k = seed % 10
    return TRIM if k < 5 else paint if k < 8 else DARK_TRIMS[seed // 10 % len(DARK_TRIMS)]


def dress(w: Wall, parts: list, x0: float, x1: float, z0: float, scale: float, paint: tuple, level: int, roomy: bool, seed: int, sills: bool = True, trim: tuple | None = None) -> None:
    """Build the parts of one storey. The atlas cell's x0 to x1 covers the wall; z0 is the storey's floor, scale its
    height over the cell's; roomy: nothing stands in front, so there is room for a porch or an awning; sills: near
    enough for the windows' heads and sills."""
    if level < NEAR:
        return
    trim = trim or paint
    stretch = w.length / (x1 - x0)
    for kind, px, pz, pw, ph in parts:
        left, right = (px - x0) * stretch, (px + pw - x0) * stretch
        if left < 0.05 or right > w.length - 0.05:
            continue
        low, high = z0 + pz * scale, z0 + (pz + ph) * scale
        if kind == "window" and sills:
            window(w, left, right, low, high, trim, level)
        elif kind == "door" and roomy and not any(p[0] in ("porch", "shop") for p in parts):
            if level == CLOSE:
                w.box(left - 0.25, right + 0.25, z0 - 0.4, z0 + 0.14, 0.9, CONCRETE, "ftlr")
            if seed % 3:
                w.box(left - 0.3, right + 0.3, high + 0.12, high + 0.24, CANOPY_OUT, paint, "ftblr")
        elif kind in ("garage", "rollup"):
            tone = trim if kind == "garage" else STEEL
            for jamb in (left - 0.16, right):
                w.box(jamb, jamb + 0.16, z0, high + 0.2, 0.12, tone, "flr")
            w.box(left, right, high, high + 0.2, 0.12, tone, "ftb")
        elif kind == "balcony" and roomy:
            balcony(w, left, right, z0, high, paint)
        elif kind == "porch" and roomy:
            porch(w, left, right, z0, high, paint, level)
        elif kind == "shop":
            shop(w, left, right, low, high, level, roomy, seed)


def window(w: Wall, left: float, right: float, low: float, high: float, paint: tuple, level: int) -> None:
    """A frame standing proud, so the glass lies in its shade; farther off a head and a sill."""
    f, d = FRAME_W, FRAME_OUT
    w.box(left - f - 0.05, right + f + 0.05, low - f - 0.03, low, d + 0.05, paint, "ft")
    w.box(left - f, right + f, high, high + f, d, paint, "fb")
    if level == CLOSE:
        w.box(left - f, left, low, high, d, paint, "flr")
        w.box(right, right + f, low, high, d, paint, "flr")


def balcony(w: Wall, left: float, right: float, floor: float, rail: float, paint: tuple) -> None:
    d = BALCONY_OUT
    w.box(left, right, floor - 0.16, floor, d, paint, "ftblr")
    w.box(left, right, floor, rail, d, tuple(0.9 * v for v in paint), "flr")
    w.quad(((right, d, floor), (left, d, floor), (left, d, rail), (right, d, rail)), paint)  # its inner side
    for x, y0, y1 in ((left, d, 0), (right, 0, d)):  # and its ends', or one looks through them from above
        w.quad(((x, y0, floor), (x, y1, floor), (x, y1, rail), (x, y0, rail)), tuple(0.9 * v for v in paint))
    w.box(left, right, rail, rail + 0.06, d + 0.03, TRIM, "ft", d - 0.06)


def porch(w: Wall, left: float, right: float, floor: float, high: float, paint: tuple, level: int) -> None:
    """A deck, posts and a shed roof in front of the door."""
    d, top = PORCH_OUT, high + 0.1
    w.box(left, right, floor - 0.5, floor + 0.16, d, CONCRETE, "ftlr")
    posts = (left + 0.05, (left + right) / 2 - 0.07, right - 0.19) if level == CLOSE else (left + 0.05, right - 0.19)
    for x in posts:
        w.box(x, x + 0.14, floor + 0.16, top, d - 0.08, TRIM, "flr" if level == CLOSE else "f", d - 0.22)
    if level == CLOSE:  # a rail between the posts
        w.box(left + 0.1, (left + right) / 2, floor + 0.95, floor + 1.03, d - 0.1, TRIM, "ft", d - 0.16)
        w.box(left + 0.1, (left + right) / 2, floor + 0.3, floor + 0.36, d - 0.1, TRIM, "ft", d - 0.16)
    w.box(left - 0.15, right + 0.15, top, top + 0.2, d + 0.2, TRIM, "fblr")
    out = d + 0.2
    w.quad(((left - 0.15, out, top + 0.2), (right + 0.15, out, top + 0.2), (right + 0.15, 0.0, top + 0.65), (left - 0.15, 0.0, top + 0.65)), (104, 102, 100))
    for x, order in ((left - 0.15, 1), (right + 0.15, -1)):
        side = ((x, 0.0, top + 0.2), (x, out, top + 0.2), (x, 0.0, top + 0.65))[::order]
        w.out.add([w.at(*p) for p in side], w.plain[:3], paint)


def shop(w: Wall, left: float, right: float, low: float, high: float, level: int, roomy: bool, seed: int) -> None:
    """The edges of a sign board that stands proud, and under two boards in three an awning."""
    w.box(left, right, high - 0.04, high + 0.06, 0.16, STEEL, "ftb")
    if not roomy or seed % 3 == 0:
        return
    cloth, d, drop = AWNINGS[seed // 3 % len(AWNINGS)], AWNING_OUT, 0.75
    uv = w.striped if seed // 18 % 2 else None
    top, edge = low, low - drop
    w.quad(((left, d, edge), (right, d, edge), (right, 0.02, top), (left, 0.02, top)), cloth, uv)
    w.quad(((left, d, edge - 0.22), (right, d, edge - 0.22), (right, d, edge), (left, d, edge)), cloth, uv)
    w.quad(((right, d, edge), (left, d, edge), (left, 0.02, top), (right, 0.02, top)), tuple(0.5 * v for v in cloth))  # from below
    if level == CLOSE:
        for x, order in ((left, 1), (right, -1)):
            w.out.add([w.at(*p) for p in ((x, 0.02, edge), (x, d, edge), (x, 0.02, top))[::order]], w.plain[:3], tuple(0.8 * v for v in cloth))


def parapet(w: Wall, eave: float, up: float, paint: tuple, trim: tuple, uv: list, level: int) -> None:
    """The wall carried up past a flat roof, with its inner side and, near the line, a coping. The inner side is
    there at every level: a far parapet without it was a card, and from behind or above the roof the sky showed
    through it (sim/scripts/see-through.mjs). A far one has no coping, so its two sides stand close together:
    24 cm apart, the gap between them was open from above; in one plane, the back flickered against roofs built on that line."""
    inner = -0.24 if level >= NEAR else -FAR_PARAPET_M
    w.quad(((0, 0, eave), (w.length, 0, eave), (w.length, 0, eave + up), (0, 0, eave + up)), paint, uv)
    if level >= NEAR:
        w.box(0, w.length, eave + up - 0.14, eave + up, 0.07, trim, "ft", inner)
    w.quad(((w.length, inner, eave), (0, inner, eave), (0, inner, eave + up), (w.length, inner, eave + up)), tuple(0.8 * v for v in paint))


# ------------------------------------------------------------------ roofs

def eaves(tris: np.ndarray, ring: np.ndarray, open_: np.ndarray) -> tuple[list, list]:
    """(roof triangles, fascia boards) carrying a pitched roof EAVE_OUT past its walls. tris: its planes; ring: the
    counter-clockwise outline; open_: which of its walls no neighbour stands against."""
    roof, boards = [], []
    ends = np.roll(ring, -1, axis=0)
    way = ends - ring
    length = np.maximum(np.hypot(*way.T), 1e-6)
    normal = np.column_stack([way[:, 1], -way[:, 0]]) / length[:, None]
    both = normal + np.roll(normal, 1, axis=0)  # a corner moves out along the middle of its two walls
    corners = ring + both * EAVE_OUT / np.maximum((both * normal).sum(1), 0.5)[:, None]
    for tri in tris:
        n = np.cross(tri[1] - tri[0], tri[2] - tri[0])
        if n[2] <= 1e-6 or np.hypot(n[0], n[1]) > STEEPEST * n[2]:
            continue
        height = lambda p, n=n, o=tri[0]: o[2] - (n[0] * (p[0] - o[0]) + n[1] * (p[1] - o[1])) / n[2]  # noqa: E731
        for k in range(3):
            p, q = tri[k], tri[(k + 1) % 3]
            if np.hypot(*(q - p)[:2]) < 0.4:
                continue
            off = [np.abs(((x[:2] - ring) * normal).sum(1)) for x in (p, q)]
            same = (off[0] < 0.15) & (off[1] < 0.15) & (normal @ np.array([(q - p)[1], -(q - p)[0]]) > 0.9 * np.hypot(*(q - p)[:2]))
            reach = [((x[:2] - ring) * way).sum(1) / length for x in (p, q)]
            same &= open_ & (np.minimum(*reach) > -0.2) & (np.maximum(*reach) < length + 0.2)
            if not same.any():
                continue
            j = int(np.argmax(same))
            outer = []
            for x in (p, q):
                at = [m for m in (j, (j + 1) % len(ring)) if np.hypot(*(ring[m] - x[:2])) < 0.2]
                to = corners[at[0]] if at else x[:2] + normal[j] * EAVE_OUT
                outer.append(np.array([*to, height(to)]))
            roof += [(q, p, outer[0]), (q, outer[0], outer[1])]
            down = np.array([0, 0, FASCIA])
            boards.append([outer[0] - down, outer[1] - down, outer[1], outer[0]])
    return roof, boards


def block(out, x: float, y: float, z0: float, z1: float, w: float, d: float, turn: np.ndarray, rgb, plain: list, sides: list | None = None) -> None:  # noqa: ANN001
    """A free-standing box on a roof, w along `turn`, d across it."""
    u, v = turn * w / 2, np.array([-turn[1], turn[0]]) * d / 2
    c = [np.array([x, y]) + s for s in (-u - v, u - v, u + v, v - u)]
    for a, b in zip(c, c[1:] + c[:1]):
        out.add([(*a, z0), (*b, z0), (*b, z1), (*a, z1)], sides or plain, rgb)
    out.add([(*p, z1) for p in c], plain, tuple(min(255, 1.06 * t) for t in rgb))


def canopy(out, ring: np.ndarray, foot: float, eave: float, rgb, plain: list) -> None:  # noqa: ANN001
    """A roof on posts with nothing between them, such as the solar roofs over a car park: its edge and underside, and
    two rows of posts along it. Its top is the plan's roof."""
    low = [(*p, eave - CANOPY_DEEP) for p in ring]
    for a, b in zip(low, low[1:] + low[:1]):
        out.add([a, b, (*b[:2], eave), (*a[:2], eave)], plain, rgb)
    for t in ears(ring):
        out.add([low[k] for k in t[::-1]], plain[:3], tuple(0.5 * c for c in rgb))
    k = int(np.argmax(np.hypot(*(np.roll(ring, -1, axis=0) - ring).T)))
    turn = ring[(k + 1) % len(ring)] - ring[k]
    turn = turn / np.hypot(*turn)
    side = np.array([-turn[1], turn[0]])
    (x0, x1), (y0, y1) = ((float((ring @ way).min()), float((ring @ way).max())) for way in (turn, side))
    posts = np.array([turn * x + side * y for x in np.linspace(x0 + 1.0, x1 - 1.0, max(2, round((x1 - x0) / CANOPY_BAY_M) + 1)) for y in (y0 + (y1 - y0) * 0.25, y0 + (y1 - y0) * 0.75)])
    if not inside(posts, ring).all():  # a bent roof, such as a covered walk round a corner: along its edges instead
        way = np.roll(ring, -1, axis=0) - ring
        long = np.hypot(*way.T)
        posts = np.concatenate([p + w * np.linspace(0, 1, max(2, round(m / CANOPY_BAY_M) + 1))[:-1, None] + POST_IN * np.array([w[0] - w[1], w[1] + w[0]]) / m
                                for p, w, m in zip(ring, way, long) if m > CANOPY_BAY_M / 3])
        posts = posts[inside(posts, ring)]
    for at in posts:
        block(out, *at, foot, eave - CANOPY_DEEP, 0.3, 0.3, turn, rgb, plain)


def plant(out, ring: np.ndarray, roof: float, works: bool, seed: int, plain: list, louvres: list, inside) -> None:  # noqa: ANN001
    """Air handlers, vents and skylights on a large flat roof, where the lidar shows few or none."""
    rng = np.random.default_rng(seed + 11)
    size = 0.5 * abs(float(np.sum(ring[:, 0] * np.roll(ring[:, 1], -1) - ring[:, 1] * np.roll(ring[:, 0], -1))))
    k = int(np.argmax(np.hypot(*(np.roll(ring, -1, axis=0) - ring).T)))
    turn = ring[(k + 1) % len(ring)] - ring[k]
    turn = turn / np.hypot(*turn)
    if size > HALL_M2:
        skylights(out, ring, roof, turn, plain, inside)
    for _ in range(min(MOST_PLANT, int(size // ROOF_TILE_M2) + 1)):
        at = rng.uniform(ring.min(0), ring.max(0), (12, 2))
        good = [p for p in at if inside(p + np.array([[0, 0], [3, 3], [-3, 3], [3, -3], [-3, -3]], float), ring).all()]
        if not good:
            return
        if works and rng.random() < 0.5:  # a low skylight
            block(out, *good[0], roof, roof + 0.35, 2.4, 1.2, turn, (196, 206, 210), plain)
        else:
            w = rng.uniform(1.6, 3.2)
            block(out, *good[0], roof, roof + rng.uniform(0.9, 1.7), w, rng.uniform(1.3, 2.0), turn, (190, 192, 190) if rng.random() < 0.6 else (150, 152, 150), plain, louvres)


def roof_gear(out, ring: np.ndarray, roof: float, seed: int, plain: list, louvres: list, inside) -> None:  # noqa: ANN001
    """What any flat roof carries, however small: the plumbing's pipes, a packaged air conditioner on its curb, a low skylight, a
    hatch. One piece for about every GEAR_M2 of it, set along the building. ASSUMED sizes."""
    rng = np.random.default_rng(seed + 37)
    size = 0.5 * abs(float(np.sum(ring[:, 0] * np.roll(ring[:, 1], -1) - ring[:, 1] * np.roll(ring[:, 0], -1))))
    way = np.roll(ring, -1, axis=0) - ring
    turn = way[np.hypot(*way.T).argmax()]
    turn = turn / np.hypot(*turn)
    over = np.array([-turn[1], turn[0]])
    taken: list[np.ndarray] = []
    for k, at in enumerate(rng.uniform(ring.min(0), ring.max(0), (60, 2))):
        if len(taken) >= min(MOST_GEAR, 2 + int(size // GEAR_M2)):
            return
        if any(np.hypot(*(at - t)) < 2.6 for t in taken) or not inside(at + np.array([a * turn + b * over for a, b in ((0, 0), (1.5, 1.2), (-1.5, 1.2), (1.5, -1.2), (-1.5, -1.2))]), ring).all():
            continue
        taken.append(at)
        pick, grey = (seed + 3 * len(taken)) % 10, tuple([int(rng.integers(150, 196))] * 3)
        if pick < 3 and size > 60:
            block(out, *at, roof, roof + 0.2, 2.0, 1.4, turn, (112, 110, 106), plain)
            block(out, *at, roof + 0.2, roof + rng.uniform(1.0, 1.35), 1.7, 1.15, turn, grey, plain, louvres)
        elif pick < 5:
            block(out, *at, roof, roof + 0.34, 1.25, 1.25, turn, (206, 214, 218), plain)
        elif pick == 5:
            block(out, *at, roof, roof + 0.55, 0.95, 0.8, turn, (134, 130, 122), plain)
        else:
            for j in range(1 + k % 3):
                p = at + turn * (0.6 * j - 0.6)
                block(out, *p, roof, roof + rng.uniform(0.3, 0.7), 0.13, 0.13, turn, (96, 94, 92) if j % 2 else (170, 170, 166), plain)


def wall_gear(w: Wall, base: float, eave: float, seed: int, paint: tuple, street: bool) -> None:
    """What hangs on a plain wall seen from close by: a downpipe at its end with the hopper under the eave, and off the street
    the meters by the corner and a vent high up. ASSUMED places."""
    if eave - base < 2.4 or w.length < 3.0:
        return
    pipe = TRIM if seed % 3 == 0 else tuple(0.86 * c for c in paint)
    x = w.length - 0.30
    w.box(x, x + 0.11, base + 0.15, eave - 0.05, 0.13, pipe, "flr", 0.03)
    w.box(x - 0.05, x + 0.16, eave - 0.32, eave - 0.05, 0.2, pipe, "fblr")
    if street or w.length < 5.0:
        return
    for k in range(1 + seed % 3):
        w.box(0.35 + 0.42 * k, 0.65 + 0.42 * k, base + 1.05, base + 1.5, 0.15, (120, 122, 122), "ftblr")
    if seed % 2:
        w.box(0.5, 0.8, eave - 0.75, eave - 0.52, 0.06, (150, 148, 142), "ftb")


def skylights(out, ring: np.ndarray, roof: float, turn: np.ndarray, plain: list, inside) -> None:  # noqa: ANN001
    """Rows of pale panels lying in the roof, as warehouses and large stores have them: two triangles each."""
    over = np.array([-turn[1], turn[0]])
    span = float(np.hypot(*np.ptp(ring, axis=0))) / 2
    grid = [ring.mean(0) + turn * x + over * y for x in np.arange(-span, span, PANEL_STEP[0]) for y in np.arange(-span, span, PANEL_STEP[1])]
    corners = [np.array([p - turn * 0.6 - over * 1.8, p + turn * 0.6 - over * 1.8, p + turn * 0.6 + over * 1.8, p - turn * 0.6 + over * 1.8]) for p in grid]
    fits = [c for c in corners if inside(c.mean(0) + (c - c.mean(0)) * 2.2, ring).all()]
    for c in fits[::len(fits) // MOST_PANELS + 1]:
        out.add([(x, y, roof + 0.12) for x, y in c], plain, (212, 220, 222))


SHED_M2, SHED_HIGH_M = 120.0, 4.5  # a blank building no larger and no higher is a shed or a garage: it has a door
SHED_DOORS = ((238, 238, 232), (112, 74, 52), (70, 92, 104), (92, 104, 84))  # white, stained wood, blue-grey, green


def shed_door(b, plain: list) -> None:  # noqa: ANN001
    """A garden shed's door, or a garage's on a wide enough wall, on its longest wall seen close from the track that has
    room in front and is not on the street; and a board along the roof's edge. b: a house_districts.Building."""
    seen = [(float(np.hypot(*(q - p))), p, q) for k, p, q, level in b.walls(2.0)
            if level >= NEAR and k != b.street() and b.site.around.free(b.site.i, p, q, 0.5)]
    for length, p, q in sorted(seen, key=lambda w: -w[0])[:1]:
        w = Wall(b.out, p, q, plain)
        wide, high = (2.4, 2.05) if length > 3.4 and b.seed % 2 else (0.9, 1.95)
        x = length / 2 if wide > 2 else length * (0.35 + 0.1 * (b.seed % 4))
        if b.eave - b.base > high + 0.2:
            w.box(x - wide / 2 - 0.08, x + wide / 2 + 0.08, b.base, b.base + high + 0.08, 0.03, TRIM, "f")
            w.box(x - wide / 2, x + wide / 2, b.base, b.base + high, 0.05, SHED_DOORS[b.seed // 3 % len(SHED_DOORS)], "f")
        w.box(-0.1, length + 0.1, b.eave - 0.14, b.eave + 0.03, 0.12, TRIM if b.seed % 3 else b.paint, "ft")


def roof_near(roof: np.ndarray, at: np.ndarray) -> float:
    """The highest point of the roof's triangles within CHIMNEY_CLEAR_M of a place, -inf where there is none."""
    round_ = [at + r * np.array([np.cos(t), np.sin(t)]) for r in (0.0, CHIMNEY_CLEAR_M / 2, CHIMNEY_CLEAR_M) for t in np.arange(12) * np.pi / 6]
    a, e, f = roof[:, 0], roof[:, 1] - roof[:, 0], roof[:, 2] - roof[:, 0]
    det = e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]
    a, e, f, det = (x[np.abs(det) > 1e-6] for x in (a, e, f, det))
    high = -np.inf
    for p in round_:
        d = p - a[:, :2]
        u, v = (d[:, 0] * f[:, 1] - d[:, 1] * f[:, 0]) / det, (e[:, 0] * d[:, 1] - e[:, 1] * d[:, 0]) / det
        on = (u > -0.01) & (v > -0.01) & (u + v < 1.01)
        high = max(high, (a[:, 2] + u * e[:, 2] + v * f[:, 2])[on].max(initial=-np.inf))
    return float(high)


def chimney(out, ring: np.ndarray, eave: float, roof: np.ndarray, seed: int, plain: list) -> None:  # noqa: ANN001
    """A chimney against the middle of one of the longer walls, 2 ft higher than any of the roof within 10 ft of it
    (International Residential Code, R1003.9). Up to the ridge it was a tower on a wide house."""
    way = np.roll(ring, -1, axis=0) - ring
    k = int(np.argmax(np.hypot(*way.T)))
    along = way[k] / np.hypot(*way[k])
    at = ring[k] + way[k] * (0.3 + 0.4 * (seed % 7) / 6) + np.array([-along[1], along[0]]) * 0.5
    block(out, *at, eave - 0.5, max(eave, roof_near(roof, at)) + CHIMNEY_OVER_M, 0.9, 0.55, along, CHIMNEYS[seed % 3], plain)


def vents(out, ring: np.ndarray, roof: np.ndarray, seed: int, plain: list, inside) -> None:  # noqa: ANN001
    """The plumbing's and the flue's pipes through a pitched roof."""
    rng = np.random.default_rng(seed + 23)
    for k, at in enumerate(rng.uniform(ring.min(0), ring.max(0), (6, 2))):
        z = height_on(roof, at)
        if k < 2 + seed % 2 and np.isfinite(z) and inside(at + np.array([[0, 0], [0.6, 0.6], [-0.6, 0.6], [0.6, -0.6], [-0.6, -0.6]]), ring).all():
            wide = 0.11 if k else 0.2
            block(out, *at, z - 0.1, z + (0.35 if k else 0.6), wide, wide, np.array([1.0, 0.0]), ((150, 152, 150), (96, 94, 92))[seed // 2 % 2], plain)


STAIR_OUT, STAIR_STEP = 1.3, (0.27, 0.19)  # a landing 4 ft deep, treads 10.5 in and risers 7.5 in
DECK_WOOD = ((150, 138, 124), (134, 112, 96), (206, 204, 196))


def back_stairs(b, plain: list) -> None:  # noqa: ANN001
    """An outside stair to the upper storey's back door, as many East Bay houses have, on a wall seen from close by with room
    behind it. b: a house_districts.Building."""
    if b.eave - b.base < 4.6 or b.seed // 5 % 2:
        return
    up = b.base + (b.eave - b.base) / max(2, round((b.eave - b.base) / 3.0))
    steps = int(round((up - b.base) / STAIR_STEP[1]))
    need = 1.6 + steps * STAIR_STEP[0]
    seen = [(float(np.hypot(*(q - p))), p, q) for k, p, q, level in b.walls(need + 0.6)
            if level == CLOSE and k != b.street() and b.site.around.free(b.site.i, p, q, STAIR_OUT + 0.6)]
    for length, p, q in sorted(seen, key=lambda w: -w[0])[:1]:
        w, wood, x = Wall(b.out, p, q, plain), DECK_WOOD[b.seed % 3], 0.3
        w.box(x + 0.3, x + 1.2, up, up + 2.05, 0.05, SHED_DOORS[b.seed // 3 % len(SHED_DOORS)], "f")
        w.box(x, x + 1.6, up - 0.2, up, STAIR_OUT, wood, "ftblr")
        for at, d in ((x, STAIR_OUT), (x + 1.5, STAIR_OUT)):
            w.box(at, at + 0.1, b.base - 0.3, up + 1.0, d, wood, "flrt", d - 0.1)
        w.box(x, x + 1.6, up + 0.92, up + 1.0, STAIR_OUT, wood, "ftb", STAIR_OUT - 0.08)
        w.box(x, x + 1.6, up + 0.45, up + 0.52, STAIR_OUT, wood, "ftb", STAIR_OUT - 0.05)
        for k in range(steps):
            z, left = up - (k + 1) * STAIR_STEP[1], x + 1.6 + k * STAIR_STEP[0]
            w.box(left, left + STAIR_STEP[0], z - 0.05, z, STAIR_OUT - 0.1, wood, "ftb", 0.25)
        x1, low = x + 1.6 + steps * STAIR_STEP[0], b.base
        for d in (STAIR_OUT, 0.25):  # the strings under the treads, and the rail over the outer one
            for z0, z1 in ((-0.28, 0.0), (0.85, 0.93)) if d == STAIR_OUT else ((-0.28, 0.0),):
                a = ((x + 1.6, d, up + z0), (x1, d, low + z0), (x1, d, low + z1), (x + 1.6, d, up + z1))
                w.quad(a, wood)
                w.quad(a[::-1], wood)


def height_on(roof: np.ndarray, at: np.ndarray) -> float:
    """The highest point of the roof's triangles right over a place, -inf where there is none."""
    a, e, f = roof[:, 0], roof[:, 1] - roof[:, 0], roof[:, 2] - roof[:, 0]
    det = e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]
    a, e, f, det = (x[np.abs(det) > 1e-6] for x in (a, e, f, det))
    d = at - a[:, :2]
    u, v = (d[:, 0] * f[:, 1] - d[:, 1] * f[:, 0]) / det, (e[:, 0] * d[:, 1] - e[:, 1] * d[:, 0]) / det
    on = (u > -0.01) & (v > -0.01) & (u + v < 1.01)
    return float((a[:, 2] + u * e[:, 2] + v * f[:, 2])[on].max(initial=-np.inf))


def under_the_sky(tris: np.ndarray, ring: np.ndarray, roof: float, inside):  # noqa: ANN001, ANN201
    """inside(), but only where nothing stands on the roof: the plan's buildings overlap, and gear set under a taller part came
    through its roof."""
    flat = tris[:, :, :2]
    high = tris[(tris[:, :, 2].max(1) > roof + 0.15) & (flat.max(1) > ring.min(0)).all(1) & (flat.min(1) < ring.max(0)).all(1)]
    return lambda places, r: inside(places, r) & np.array([height_on(high, p) == -np.inf for p in places])


def check() -> None:
    class Out:
        def __init__(self) -> None:
            self.co = []

        def add(self, co, uv, rgb) -> None:  # noqa: ANN001
            assert len(co) == len(uv) and len(rgb) == 3
            self.co.append(np.asarray(co, float))

    plain = [(0.1, 0.1)] * 4
    wide, gable = np.array([[0, 0], [24, 0], [24, 16], [0, 16]], float), np.array([[[0, 0, 3], [24, 0, 3], [24, 8, 8]], [[0, 0, 3], [24, 8, 8], [0, 8, 8]], [[24, 16, 3], [0, 16, 3], [0, 8, 8]], [[24, 16, 3], [0, 8, 8], [24, 8, 8]]], float)
    stack = Out()
    low, tall = np.array([[[0, 0, 3], [24, 0, 3], [24, 16, 3]]], float), np.array([[[0, 0, 9], [12, 0, 9], [0, 16, 9]]], float)
    clear = under_the_sky(np.concatenate([low, tall]), wide, 3.0, lambda p, r: np.ones(len(p), bool))
    assert clear(np.array([[2, 2], [20, 4]], float), wide).tolist() == [False, True], "no gear under a taller part of a building"
    chimney(stack, wide, 3.0, gable, 1, plain)
    assert 5.0 < max(c[:, 2].max() for c in stack.co) < 6.3, "a chimney at the wall clears the roof beside it, not the ridge 8 m away"
    assert all((max(c) - min(c)) / max(c) < 0.3 for c in CHIMNEYS), "a chimney's red stays weak enough for the film's colours"
    normal = lambda q: np.cross(q[1] - q[0], q[2] - q[0])  # noqa: E731
    out = Out()
    w = Wall(out, np.array([0.0, 0.0]), np.array([7.6, 0.0]), plain)
    w.striped = plain
    w.box(1, 2, 1, 2, 0.5, TRIM)
    centre = np.array([1.5, -0.25, 1.5])
    assert all(normal(q) @ (q.mean(0) - centre) > 0 for q in out.co), "a block's faces look outward"
    out.co.clear()
    balcony(w, 1.0, 3.0, 2.0, 3.0, TRIM)
    ends = [e for e in (normal(q)[:2] @ w.along / np.linalg.norm(normal(q)) for q in out.co if np.ptp(q[:, 2]) > 0.5) if abs(e) > 0.9]
    assert len(ends) == 4 and sum(e > 0 for e in ends) == 2, "a balcony's ends are drawn from outside and from inside"
    out.co.clear()
    parapet(w, 3.0, 0.5, TRIM, TRIM, [(0, 0)] * 4, SEEN)
    assert len(out.co) == 2 and np.ptp(np.concatenate(out.co)[:, 1]) <= FAR_PARAPET_M + 1e-9, "a far parapet's sides leave no gap to look into"
    counts = []
    for level in (FAR, SEEN, NEAR, CLOSE):
        out.co.clear()
        dress(w, [["window", 1.0, 0.8, 1.0, 1.4], ["porch", 2.5, 0.0, 4.3, 2.45], ["window", 7.2, 0.8, 1.0, 1.4]], 0.0, 7.6, 0.0, 1.0, TRIM, level, True, 1)
        counts.append(len(out.co))
    assert counts[0] == counts[1] == 0 < counts[2] < counts[3], counts
    assert min(q[:, 1].min() for q in out.co) >= -PORCH_OUT - 0.5 and max(q[:, 1].max() for q in out.co) <= 1e-9, "parts stand out of the wall, never into it"
    ring = np.array([[0, 0], [8, 0], [8, 10], [0, 10]], float)
    hip = [np.array([(0, 0, 3), (8, 0, 3), (4, 4, 5)], float), np.array([(8, 0, 3), (8, 10, 3), (4, 6, 5)], float)]
    roof, boards = eaves(np.array(hip), ring, np.ones(4, bool))
    assert not eaves(np.array(hip), ring, np.zeros(4, bool))[0], "no eave into a neighbour"
    assert len(boards) == 2 and all(normal(np.array(t))[2] > 0 for t in roof), "the overhang goes on from both slopes and faces up"
    assert abs(min(b[2][2] for b in boards) - 3.0 + EAVE_OUT / 2) < 1e-9, "it falls on with the slope, one in two"
    assert all(normal(np.array(b)) @ (np.array(b).mean(0) - (4, 5, 3)) > 0 for b in boards)
    class Around:
        def free(self, i, p, q, room) -> bool:  # noqa: ANN001
            return True

    class Shed:  # a 3 by 5 m shed 20 m from the track, its long walls facing it
        def __init__(self) -> None:
            self.out, self.base, self.eave, self.seed, self.paint = Out(), 0.0, 2.6, 4, TRIM
            self.ring = np.array([[0, 0], [5, 0], [5, 3], [0, 3]], float)
            self.site = type("Site", (), {"around": Around(), "i": 0})()

        def walls(self, least: float):  # noqa: ANN202
            return [(k, p, q, NEAR) for k, (p, q) in enumerate(zip(self.ring, np.roll(self.ring, -1, axis=0))) if np.hypot(*(q - p)) >= least]

        def street(self) -> None:
            return None

    shed = Shed()
    shed_door(shed, plain)
    doors = [c for c in shed.out.co if c[:, 2].max() < 2.2 and np.ptp(c[:, 0]) > 0.5]
    assert doors and all(c[:, 1].max() <= 1e-9 and c[:, 2].min() >= 0.0 for c in shed.out.co), "a door on the long wall, standing out of it"
    assert max(c[:, 2].max() for c in shed.out.co) > 2.6, "the board along the roof's edge"
    assert height_on(gable, np.array([12.0, 4.0])) == 5.5 and height_on(gable, np.array([40.0, 4.0])) == -np.inf
    pipes = Out()
    vents(pipes, wide, gable, 1, plain, lambda p, r: np.ones(len(p), bool))
    assert len(pipes.co) == 15 and all(c[:, 2].max() > 3.0 for c in pipes.co), "three pipes of four sides and a top"
    house = Shed()
    house.ring, house.eave, house.seed = np.array([[0, 0], [12, 0], [12, 9], [0, 9]], float), 6.0, 1
    house.walls = lambda least: [(0, house.ring[0], house.ring[1], CLOSE)]
    back_stairs(house, plain)
    assert house.out.co and all(c[:, 1].min() >= -STAIR_OUT - 1e-9 and c[:, 1].max() <= 1e-9 for c in house.out.co), "the stair stands behind the wall"
    print("house_details: ok")


if __name__ == "__main__":
    check()
