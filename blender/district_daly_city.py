"""San Francisco's Outer Mission and Daly City (house_districts.py): attached houses one lot wide. The line passes
behind many of them, so this file mostly builds backs: rear porches closed in with windows, wooden decks with a
stair down to the yard, and small windows and vent pipes on the party walls that rise over a lower neighbour. The
street side gets stepped parapets, roofed entrances, and on some houses a skirt of tiles right round a flat roof.

References, looked at only:
  [FILM] the repo's 2023 cab film, 1014 to 1041 s (s -1500 to -1000, about 130 m behind its own s there): mint,
         pale blue, cream, pink and white houses with a deck and stairs at the back of a mint one (1024 s), a yellow
         house with a maroon tile skirt (1018 s); 1194 s: the beige town houses with iron balconies above Balboa Park
  [AIR]  the NAIP aerial, data/open_air/red_south/aerial_s-1500.jpg: yards about 4 m deep between the row and the track
  San Francisco Planning Department, Residential Design Guidelines, 2003: lots, parapets, rear decks
Which house has which part, and all sizes, are ASSUMED; each is drawn from the house's own number.

  tools/lidar/.venv/bin/python blender/district_daly_city.py      runs the check
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import house_details as details  # noqa: E402
import house_fronts as fronts  # noqa: E402
from house_places import toward_track  # noqa: E402

# Read by eye from [FILM]: fewer greys than the line's other rows, more mint, cream, blue and pink.
PAINTS = {"row": ((22, (238, 238, 234)), (16, (236, 230, 214)), (13, (222, 210, 190)), (10, (206, 208, 208)), (4, (164, 168, 170)),
                  (8, (200, 211, 220)), (4, (150, 168, 186)), (4, (196, 212, 200)), (3, (170, 204, 184)), (4, (184, 194, 170)), (8, (236, 226, 190)),
                  (5, (230, 210, 202)), (4, (226, 200, 176)), (2, (84, 104, 126)), (2, (138, 174, 170)), (3, (140, 118, 102)), (1, (140, 96, 88)))}
TOWN_HOUSES = range(289931892, 289931908)  # OpenStreetMap ways: the beige row at glen_park s 1070 to 1135 [FILM]
MOST_ROW_M, YARD_OUT, CLEAR_M = 13.5, 2.1, 5.5  # a row house's height; how deep a deck is; what stays free beside a track's middle
WOOD = ((128, 112, 94), (148, 140, 128), (108, 92, 78), (226, 224, 216))
STEP_BACK_M, MOST_OUT = 0.9, 2.4  # how far an outline may fall back behind one deck; the farthest a part may stand from its house
NO_STREET_M = 24.0  # a wall this near the track faces yards, whatever the plan calls its front: no street fits between [AIR]
SKIRT = ((122, 62, 52), fronts.TILE, (106, 84, 70))
IRON = (54, 56, 58)
SKIRT_OUT, SKIRT_IN, SKIRT_LOW, SKIRT_UP = 0.4, 0.4, 0.15, 1.1


def kind(row: dict, ring: np.ndarray, height: float) -> str | None:
    """Four storeys on one lot is still a row house: on the hillside the garage storey shows at the back."""
    narrow = fronts.SHED_M2 < abs(fronts.area(ring)) < fronts.LOT_M2
    if narrow and height < MOST_ROW_M and round(height / fronts.STOREY_M) >= 4 and row.get("type") != "apartments" and not (row.get("works") or row.get("shop")):
        return "row"
    return None


# ------------------------------------------------------------------ what house_fronts.building drew

def storeys_of(b) -> int:  # noqa: ANN001
    height = b.eave - b.base
    n = max(1, int(round(height / fronts.STOREY_M)))
    return max(2, n) if b.kind == "row" and height >= fronts.ROW_LEAST_M else n


def style_of(b) -> int:  # noqa: ANN001
    """The number the building's windows were drawn from: the draw that gave it this paint."""
    for twist in range(4):
        paint, look, _ = fronts.looks(b.row, b.kind, twist, PAINTS)
        if np.allclose(paint, b.paint):
            return look
    return 0


def lots(b, p: np.ndarray, q: np.ndarray):  # noqa: ANN001, ANN201
    """(number, start, end, paint, style) of each house along a wall of a row, as house_fronts.building draws them."""
    f = b.street()
    a, c = b.ring[f], b.ring[(f + 1) % len(b.ring)]
    way, length = (c - a) / np.hypot(*(c - a)), float(np.hypot(*(q - p)))
    n = max(1, int(round(length / fronts.LOT_M)))
    along = abs((q - p) @ way) / length > 0.8
    for j in range(n):
        s, e = p + (q - p) * j / n, p + (q - p) * (j + 1) / n
        lot = int(((s + e) / 2 - a) @ way // fronts.LOT_M)
        paint, style = b.paint, style_of(b)
        if along and n > 1:
            rng = np.random.default_rng([b.seed, lot + 1000])
            paint = fronts.pick(PAINTS["row"], rng) if lot else paint
            style = int(rng.integers(1 << 16))
        yield lot, s, e, paint, style


def foot(b) -> float:  # noqa: ANN001
    """How far down posts and low walls go: to the ground, as the house's own walls do on a slope."""
    return min(b.base - 0.5, fronts.foot_of({"base": b.base}, b.ring))


def level_yard(b) -> bool:  # noqa: ANN001
    """Whether the ground lies near the ground storey's floor, so that a stair down to it arrives somewhere."""
    return foot(b) > b.base - 1.2


def wall_on(b, a: np.ndarray, c: np.ndarray) -> details.Wall:  # noqa: ANN001
    return fronts.plain_wall(b.out, a, c)


def room(b, a: np.ndarray, c: np.ndarray, deep: float) -> bool:  # noqa: ANN001
    """Whether a part this deep stands clear of neighbours and of the trains."""
    w = wall_on(b, a, c)
    ends = [np.array(w.at(x, deep, 0.0)[:2]) for x in (0.0, w.length / 2, w.length)]
    return b.site.around.free(b.site.i, a, c, deep + 0.3) and min(np.hypot(*toward_track(*e)) for e in ends) > CLEAR_M


# ------------------------------------------------------------------ the back

def rear_porch(b, w: details.Wall, paint: tuple, style: int, level: int, deep: float) -> None:  # noqa: ANN001
    """A glazed porch over the whole width of the back: the kitchen or laundry porch. It stands on posts, or
    on the ground where it was closed in below too."""
    n, finish = storeys_of(b), "siding" if style % 3 else "stucco"
    step, x1 = (b.eave - b.base) / n, w.length
    top, shut = b.eave - 0.4, bool(style % 2)
    front = wall_on(b, np.array(w.at(0, deep, 0)[:2]), np.array(w.at(x1, deep, 0)[:2]))
    for j in range(0 if shut else 1, n):
        z0, z1 = b.base + j * step, min(b.base + (j + 1) * step, top)
        group = f"row_upper_{finish}" if j else f"side_{finish}"
        version = (style // 7) % len(fronts.CELLS[group])
        whole = x1 >= fronts.SHORT_M
        lo, hi = (0.0, fronts.LOT_M) if whole else ((fronts.LOT_M - x1) / 2, (fronts.LOT_M + x1) / 2)
        if not whole:
            group, version = "short", 2 * (x1 > fronts.PAIR_M) + (finish == "siding")
        front.quad(((0, 0, z0), (x1, 0, z0), (x1, 0, z1), (0, 0, z1)), paint, fronts.cell_uv(group, version, lo, hi))
        details.dress(front, fronts.PARTS[group][version], lo, hi, z0, (z1 - z0) / fronts.CELL_H_M, paint, level, False, style, b.site.sills)
        side = fronts.cell_uv("tower", fronts.BLANK[finish], 0, deep, fronts.CELL_H_M, 0.6 if j else 0.0)  # the dirt at the cell's foot belongs on the ground
        back = b.eave - 0.1 if j == n - 1 else z1
        w.quad(((0, 0, z0), (0, deep, z0), (0, deep, z1), (0, 0, back)), paint, side)
        w.quad(((x1, deep, z0), (x1, 0, z0), (x1, 0, back), (x1, deep, z1)), paint, side)
    w.quad(((-0.1, deep + 0.15, top - 0.02), (x1 + 0.1, deep + 0.15, top - 0.02), (x1 + 0.1, 0, b.eave - 0.08), (-0.1, 0, b.eave - 0.08)), (108, 106, 104))
    front.box(-0.1, x1 + 0.1, top - 0.16, top, 0.15, fronts.TRIM, "fb")
    if shut:
        w.box(0, x1, foot(b), b.base, deep, paint, "flr")
    else:
        floor = b.base + step
        w.quad(((0, 0, floor), (x1, 0, floor), (x1, deep, floor), (0, deep, floor)), tuple(0.5 * v for v in paint))
        for x in (0.0, x1 - 0.16):
            w.box(x, x + 0.16, foot(b), floor, deep, paint, "flr", deep - 0.16)


def deck(b, w: details.Wall, style: int, level: int, inner: float = 0.0) -> None:  # noqa: ANN001
    """A wooden deck off the first floor, with a stair along the wall down to the yard where it fits. inner: how
    far its floor runs on in under the steps of an uneven back."""
    wood, deep = WOOD[style % len(WOOD)], min(YARD_OUT - 0.1, MOST_OUT - inner)
    floor = b.base + (b.eave - b.base) / storeys_of(b)
    run = 1.05 * (floor - b.base)
    stair = w.length > run + 2.8 and level_yard(b)
    x0, x1 = 0.25, (w.length - run - 0.3 if stair else w.length - 0.25)
    w.box(x0, x1, floor - 0.22, floor, deep, wood, "ftblr", -inner)
    for x in (x0 + 0.1, x1 - 0.24):
        w.box(x, x + 0.14, foot(b), floor - 0.22, deep - 0.1, wood, "flr", deep - 0.24)
    rail(w, x0, x1, deep, floor, wood, stair)
    if stair:
        steps(w, x1, x1 + run, deep, b.base, floor, wood, 8 if level == details.CLOSE else 1)


def rail(w: details.Wall, x0: float, x1: float, deep: float, floor: float, wood: tuple, open_right: bool) -> None:
    """Boards from the deck up to the hand rail, on three sides; the stair leaves half of the right side open."""
    lo, hi, dark = floor + 0.08, floor + 0.98, tuple(0.8 * v for v in wood)
    far = deep - 1.0 if open_right else deep
    for (xa, da), (xb, db) in (((x0, 0.0), (x0, deep)), ((x0, deep), (x1, deep)), ((x1, far), (x1, 0.0))):
        if np.hypot(xb - xa, db - da) < 0.05:
            continue
        w.quad(((xa, da, lo), (xb, db, lo), (xb, db, hi), (xa, da, hi)), wood)
        w.quad(((xb, db, lo), (xa, da, lo), (xa, da, hi), (xb, db, hi)), dark)
    w.box(x0 - 0.04, x1 + 0.04, hi, hi + 0.06, deep + 0.05, wood, "ft", deep - 0.08)


def steps(w: details.Wall, x0: float, x1: float, deep: float, low: float, high: float, wood: tuple, n: int) -> None:
    """A straight stair from (x0, high) down to (x1, low): n treads, or one slope from farther off."""
    inner, dark = deep - 0.95, tuple(0.75 * v for v in wood)
    for k in range(n if n > 1 else 0):
        a, c = x0 + (x1 - x0) * k / n, x0 + (x1 - x0) * (k + 1) / n
        z, under = high - (high - low) * (k + 1) / (n + 1), high - (high - low) * (k + 2) / (n + 1)
        w.quad(((a, deep, z), (c, deep, z), (c, inner, z), (a, inner, z)), wood)
        w.quad(((c, deep, under), (c, inner, under), (c, inner, z), (c, deep, z)), dark)
    if n == 1:
        w.quad(((x0, deep, high), (x1, deep, low), (x1, inner, low), (x0, inner, high)), wood)
    for d, order in ((deep, 1), (inner, -1)):
        w.quad(((x0, d, high - 0.35), (x1, d, low - 0.35), (x1, d, low + 0.05), (x0, d, high + 0.05))[::order], dark)
        w.quad(((x0, d, high + 0.85), (x1, d, low + 0.85), (x1, d, low + 0.95), (x0, d, high + 0.95))[::order], wood)


def whole_back(b, away: np.ndarray) -> tuple[np.ndarray, np.ndarray]:  # noqa: ANN001
    """The ends of one straight line across the back, through its outermost point; away: out of the back. It stops
    where the outline falls back more than a deck's floor reaches in, or the deck would hang off a corner."""
    along = np.array([-away[1], away[0]])
    x, d = b.ring @ along, b.ring @ away
    x = x[d > d.max() - STEP_BACK_M]
    return along * x.min() + away * d.max(), along * x.max() + away * d.max()


def back(b, walls: list, level: int) -> None:  # noqa: ANN001
    """Porches and decks on the back's walls; where its steps leave no wall wide enough, one deck across all."""
    if b.eave - b.base < 4.4 or storeys_of(b) < 2 or not walls:
        return
    share = (0.42, 0.9) if level == details.CLOSE else (0.36, 0.74)
    wide = [(k, p, q) for k, p, q in walls if np.hypot(*(q - p)) >= 3.4]
    if not wide:
        way = walls[0][2] - walls[0][1]
        a, c = whole_back(b, np.array([way[1], -way[0]]) / np.hypot(*way))
        if 3.4 < np.hypot(*(c - a)) < 11.0 and room(b, a, c, YARD_OUT):
            deck(b, wall_on(b, a, c), b.seed // 3, level, STEP_BACK_M)
    for k, p, q in wide:
        for lot, a, c, paint, style in lots(b, p, q):
            rng = np.random.default_rng([b.seed, lot + 3000])
            draw, w = rng.random(), wall_on(b, a, c)
            if w.length < 3.4 or not room(b, a, c, YARD_OUT) or b.site.around.yard(b.site.i, a, c) > b.base + 1.0:
                continue
            if draw < share[0]:
                rear_porch(b, w, paint, int(rng.integers(1 << 16)), level, float(rng.uniform(1.1, 1.9)))
            elif draw < share[1]:
                deck(b, w, int(rng.integers(1 << 16)), level)


# ------------------------------------------------------------------ the sides and the street

def party_wall(b, a: np.ndarray, c: np.ndarray, level: int) -> None:  # noqa: ANN001
    """Windows and a vent pipe on a side wall the atlas left blank because a neighbour stands close: over the
    neighbour's roof, and down into the gap between the two where there is one (the light well of a row)."""
    w, n, around = wall_on(b, a, c), storeys_of(b), b.site.around
    yard, step, covered = around.yard(b.site.i, a, c), (b.eave - b.base) / n, around.hidden(b.site.i, a, c)
    if w.length < 3.0 or yard < b.base + 1.0:  # the atlas gave this wall its windows
        return
    glass, tall = fronts.cell_uv("side_stucco", 1, 1.3, 2.2, 2.2, 0.9), min(1.25, 0.45 * step)
    seen = False
    for j in range(n):
        z0, z1 = b.base + j * step, b.base + (j + 1) * step
        if z0 + 1.0 >= yard or z1 - max(z0, covered) < tall + 0.5:
            continue
        seen = True
        for x in (0.28, 0.7) if w.length > 7.0 else (0.4,):
            left, low = w.length * x + 0.1 * (b.seed % 5), z1 - tall - 0.35
            w.quad(((left, 0.03, low), (left + 0.9, 0.03, low), (left + 0.9, 0.03, low + tall), (left, 0.03, low + tall)), b.paint, glass)
            if level == details.CLOSE:
                details.window(w, left, left + 0.9, low, low + tall, b.paint, details.NEAR)
    if seen:
        x = w.length * 0.55
        w.box(x, x + 0.1, max(covered, b.base), b.eave + 0.9, 0.12, tuple(0.82 * v for v in b.paint), "flr")


def iron_balconies(b, a: np.ndarray, c: np.ndarray) -> None:  # noqa: ANN001
    """The town houses' shallow balconies: a thin slab and black bars."""
    w, n = wall_on(b, a, c), storeys_of(b)
    if w.length < 3.4:
        return
    step, half = (b.eave - b.base) / n, min(1.2, w.length / 2 - 0.4)
    for j in range(1, n):
        z, x0, x1 = b.base + j * step, w.length / 2 - half, w.length / 2 + half
        w.box(x0, x1, z - 0.1, z, 0.6, b.paint, "ftb")
        for lo in (0.1, 0.95):
            w.box(x0, x1, z + lo, z + lo + 0.05, 0.6, IRON, "f")
        for x in np.linspace(x0, x1 - 0.04, 7):
            w.box(x, x + 0.04, z, z + 0.95, 0.59, IRON, "f")


def street_front(b, p: np.ndarray, q: np.ndarray, k: int, level: int) -> None:  # noqa: ANN001
    """A stepped parapet on about one house in three, and a roofed entrance round the door."""
    for n, (lot, a, c, paint, style) in enumerate(lots(b, p, q)):
        w, rng = wall_on(b, a, c), np.random.default_rng([b.seed, lot + 4000])
        if b.flat and w.length > 5.0 and style % 7 != 3 and rng.random() < 0.34:
            x0, x1 = w.length * 0.28, w.length * 0.72
            w.box(x0, x1, b.eave, b.eave + 1.4, 0.05, paint, "flr", -0.26)
            w.box(x0 - 0.06, x1 + 0.06, b.eave + 1.4, b.eave + 1.5, 0.1, fronts.TRIM, "ftlr", -0.3)
            w.quad(((x1, -0.26, b.eave), (x0, -0.26, b.eave), (x0, -0.26, b.eave + 1.4), (x1, -0.26, b.eave + 1.4)), tuple(0.8 * v for v in paint))
        if b.kind != "row" or storeys_of(b) < 2 or w.length < fronts.SHORT_M or level < details.NEAR:
            continue
        part = fronts.PARTS["row_ground"][style % len(fronts.PARTS["row_ground"])]
        door = next((d for d in part if d[0] == "door"), None)
        if door and (style + k * 5 + n) % 3 == 0 and room(b, a, c, 1.0):  # the others wear house_details' canopy
            entrance(b, w, door, paint)


def entrance(b, w: details.Wall, door: list, paint: tuple) -> None:  # noqa: ANN001
    scale, rise = w.length / fronts.LOT_M, (b.eave - b.base) / storeys_of(b) / fronts.CELL_H_M
    left, right, high = door[1] * scale - 0.1, (door[1] + door[3]) * scale + 0.1, b.base + door[4] * rise + 0.08
    for x in (left - 0.25, right):
        w.box(x, x + 0.25, b.base - 0.3, high, 0.7, paint, "flr")
    w.box(left - 0.25, right + 0.25, high, high + 0.25, 0.7, paint, "fblr")
    w.quad(((left - 0.35, 0.85, high + 0.22), (right + 0.35, 0.85, high + 0.22), (right + 0.35, 0.0, high + 0.65), (left - 0.35, 0.0, high + 0.65)), fronts.TILE)


def tile_skirt(b) -> None:  # noqa: ANN001
    """Tiles on a slope round all the open sides of a flat roof, mitred at the corners [FILM 1018 s]."""
    ring, tone = b.ring, SKIRT[b.seed // 7 % len(SKIRT)]
    turn = [np.cross([*(ring[i] - ring[i - 1]), 0], [*(ring[(i + 1) % len(ring)] - ring[i]), 0])[2] for i in range(len(ring))]
    low, high = b.eave - SKIRT_LOW, b.eave + SKIRT_UP
    for k, p, q, _ in b.walls(0.5):
        w = wall_on(b, p, q)
        s, e = (1 if turn[j] > 0 else -1 for j in (k, (k + 1) % len(ring)))  # 1 at an outer corner, -1 at an inner one
        if w.length < 2 * SKIRT_IN + 0.2:
            s = e = 0
        x0, x1, i0, i1 = -s * SKIRT_OUT, w.length + e * SKIRT_OUT, s * SKIRT_IN, w.length - e * SKIRT_IN
        w.quad(((x0, SKIRT_OUT, low), (x1, SKIRT_OUT, low), (i1, -SKIRT_IN, high), (i0, -SKIRT_IN, high)), tone)
        w.quad(((i1, -SKIRT_IN, b.eave), (i0, -SKIRT_IN, b.eave), (i0, -SKIRT_IN, high), (i1, -SKIRT_IN, high)), tuple(0.8 * v for v in b.paint))
        w.quad(((0, 0, low), (w.length, 0, low), (x1, SKIRT_OUT, low), (x0, SKIRT_OUT, low)), fronts.TRIM)


def skirted(b) -> bool:  # noqa: ANN001
    """One house in eight of those that stand on a single lot and whose front parapet would not poke through."""
    style = style_of(b)
    way = np.roll(b.ring, -1, axis=0) - b.ring
    long = np.hypot(*way.T)
    square = np.abs((np.roll(way, 1, axis=0) * way).sum(1)) < 0.4 * np.roll(long, 1) * long  # its corners would not meet on an odd outline
    return square.all() and long.min() > 1.0 and b.flat and b.kind == "row" and b.seed % 8 == 3 and abs(fronts.area(b.ring)) < fronts.LOT_M2 and style % 7 != 3 and (style // 18) % 97 < 30


def extras(b) -> None:  # noqa: ANN001
    if b.kind not in ("row", "house", "flats") or b.site.d_track > details.EDGE_M:
        return
    near = [(k, p, q, level) for k, p, q, level in b.walls(1.0) if level >= details.NEAR]
    f, backs = b.street(), []
    if f is None:
        for _, p, q, level in near:
            party_wall(b, p, q, level)
        return
    way = b.ring[(f + 1) % len(b.ring)] - b.ring[f]
    way = way / np.hypot(*way)
    turned = b.site.d_track < NO_STREET_M and any(k == f for k, *_ in near)
    skirt = skirted(b)
    if skirt:
        tile_skirt(b)
    for k, p, q, level in near:
        runs = (q - p) @ way / np.hypot(*(q - p))
        if b.seed in TOWN_HOUSES:
            iron_balconies(b, p, q)
        elif runs > 0.8 if turned else runs < -0.8:
            backs.append((k, p, q))
        elif abs(runs) < 0.5:
            party_wall(b, p, q, level)
    if b.kind != "flats":
        back(b, backs, max((n[3] for n in near), default=0))
    if not turned and not skirt:
        p, q = b.ring[f], b.ring[(f + 1) % len(b.ring)]
        if any(k == f for k, *_ in b.walls()):
            street_front(b, p, q, f, b.site.level(p, q))


# ------------------------------------------------------------------ the check

def sample(ring: np.ndarray, height: float, nearness: int, kind_: str = "row", seed: int = 12345, neighbour: float = -np.inf):  # noqa: ANN201
    """A building standing alone near an imaginary track, for this check and district_peninsula's."""
    from house_districts import Building

    class Near:
        hidden = staticmethod(lambda i, p, q: -np.inf)
        yard = staticmethod(lambda i, p, q: neighbour)
        free = staticmethod(lambda i, p, q, d: True)

    class Site:
        around, i, d_track, sills = Near, 0, 30.0, True
        level = staticmethod(lambda p, q: nearness)

    row = {"id": f"w{seed}", "front": 0}
    return Building(fronts.Quads(), row, np.array(ring, float), 0.0, height, height, True, kind_, "stucco", fronts.looks(row, kind_, 0, PAINTS)[0], seed, Site)


def check() -> None:
    house = [(0, 0), (7.6, 0), (7.6, 14), (0, 14)]
    assert kind({"type": "yes"}, np.array(house, float), 12.2) == "row" and kind({"type": "apartments"}, np.array(house, float), 12.2) is None
    made = []
    for seed in range(1000, 1040):
        b = sample(house, 6.2, details.CLOSE, seed=seed)
        extras(b)
        made.append(sum(len(c) - 2 for c in b.out.co))
        for c, uv in zip(b.out.co, b.out.uv):
            assert len(c) == len(uv) and np.isfinite(c).all()
            reach = np.maximum(np.maximum(-c[:, :2], c[:, :2] - (7.6, 14)).max(), 0)
            assert reach < 2.45, "no part stands farther out than the sweep allows"
    assert len(set(made)) > 5 and 60 < max(made) < 400, f"houses differ, and none costs too much: {sorted(made)}"
    b = sample(house, 6.2, details.CLOSE, neighbour=4.3)
    b.site.around.hidden = staticmethod(lambda i, p, q: 4.3)
    party_wall(b, b.ring[1], b.ring[2], details.CLOSE)
    assert all(c[:, 2].min() >= 4.2 for c in b.out.co), "a party wall's windows sit over the neighbour"
    a, c = whole_back(b, np.array([0.0, 1.0]))
    assert np.allclose(sorted([tuple(a), tuple(c)]), [(0, 14), (7.6, 14)]) and np.allclose(wall_on(b, a, c).away, (0, 1)), "the back's line looks out"
    b = sample(house, 6.2, details.CLOSE)
    tile_skirt(b)
    ends = {tuple(np.round(c[i], 3)) for c in b.out.co[::3] for i in (0, 1)}
    assert len(ends) == 4, "the skirt's corners meet"
    assert all(np.cross(c[1] - c[0], c[2] - c[0])[2] > 0 for c in b.out.co[::3]), "and its tiles face up"
    print("district_daly_city: ok")


if __name__ == "__main__":
    check()
