"""Berkeley's north edge, Albany, El Cerrito and Richmond (red_north from s 28500): small stucco houses of the
1920s to 40s seen from the aerial track, which runs past their back gardens a storey above them. So the parts here
are the ones a driver looks down on: back doors with their steps, porches built on at the back, clay tiles, pipes,
solar panels and sheds. house_districts.py says how a district is called.

What is known, and from where:
  colours     BART's Cab Cam ride (video yYVpPqd66FA) at 405 to 415 s, s 34500 to 35800: nearly all white, cream,
              tan and pale grey, with a few red-brown tile roofs. Strong blues and greens are rare.
  tile, arch  Albany's Residential Design Guidelines (2018) name the "clay tile roof, decorative vent pipes" and vents
              under the gable of the houses Charles MacGregor built; macgregorhouses.com/about: stucco, an arched doorway
              up a short flight of steps, about 900 square feet (84 square metres), mostly around 1940.
  the block at s 36640 on the left is flats in pale panels with balconies: Cab Cam at s 36500.
ASSUMED: which house has which part, every share below, and all sizes (common practice: a door 0.9 by 2.05 m, steps
of 18 cm, solar panels 1 by 1.7 m). Rafter tails are left out: the eaves hide them from a driver above the roofs.

  tools/lidar/.venv/bin/python blender/district_berkeley.py      runs the check
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import house_details as details  # noqa: E402
import house_fronts as fronts  # noqa: E402

# (share, sRGB), read by eye from the frames above
PAINTS = {
    "house": ((20, (240, 239, 233)), (18, (236, 228, 208)), (9, (224, 212, 186)), (9, (212, 196, 168)), (9, (214, 214, 210)), (6, (190, 190, 186)),
              (5, (166, 162, 154)), (5, (238, 226, 184)), (4, (232, 206, 186)), (4, (186, 168, 144)), (3, (190, 198, 176)), (2, (200, 212, 218)),
              (2, (150, 162, 170)), (2, (130, 110, 94)), (2, (206, 168, 146))),
    "flats": ((28, (238, 235, 226)), (20, (226, 216, 194)), (18, (212, 212, 208)), (12, (204, 186, 160)), (10, (180, 180, 178)), (7, (230, 206, 186)), (5, (166, 140, 120))),
    "shop": ((32, (238, 237, 232)), (20, (228, 220, 202)), (18, (210, 210, 206)), (12, (204, 188, 162)), (8, (190, 168, 146)), (10, (172, 172, 168))),
    "works": ((34, (232, 231, 226)), (22, (206, 205, 200)), (18, (222, 213, 194)), (10, (172, 174, 172)), (6, (188, 200, 206)), (6, (168, 148, 126))),
    "blank": ((24, (228, 226, 218)), (20, (206, 194, 172)), (20, (156, 138, 118)), (14, (182, 182, 178)), (12, (126, 112, 98)), (10, (164, 172, 154))),  # sheds
}
FLATS = {"r17927751"}  # flats the shared rule takes for an office, see above
STORE_M2 = 1500.0  # a store this large turns its loading side to the track, between the line and San Pablo Avenue: s 36500, left
SHED_M2, SHED_HIGH_M = 45.0, 4.5  # a smaller, low building stands in a back garden: a shed or a garage, with no house windows
DOOR_W, DOOR_H, STEP, FLOOR = 0.9, 2.05, 0.18, 0.45
PORCH_W, PORCH_OUT, DECK_W, DECK_OUT = 2.3, 1.5, 3.2, 2.0
ENTRY_W, ENTRY_OUT, ARCH = 2.2, 1.1, ((0.0, 0.0), (0.0, 1.65), (0.18, 2.0), (0.6, 2.2))  # half an arch: from its side, height
CARPORT_OUT, CARPORT_HIGH, CARPORT_LEAST = 2.3, 2.35, 10.0  # check_buildings.py takes anything 2.5 m outside a wall for a fault
ROOF_M = 90.0  # how far from the track pipes, panels and gable vents are built
TILE, TILE_M, TILE_OFF = (140, 99, 85), 7.0, 0.06  # the striped cell is 7.6 m wide; tiles lie this far over the roof
WOOD, DOORS, STEEL, PANEL = (150, 128, 104), ((238, 238, 232), (112, 74, 52), (70, 92, 104), (92, 104, 84)), (176, 178, 178), (30, 36, 52)
SHADE, GLASS = (52, 47, 44), (44, 50, 58)


def kind(row: dict, ring: np.ndarray, height: float) -> str | None:
    if row["id"] in FLATS:
        return "flats"
    if row.get("shop") and abs(fronts.area(ring)) > STORE_M2:
        return "works"
    if not row["id"].startswith("l") and not row.get("shop") and abs(fronts.area(ring)) < SHED_M2 and height < SHED_HIGH_M:
        return "blank"
    return None


def extras(b) -> None:  # noqa: ANN001
    if b.kind == "house":
        back(b)
        entry(b)
        roof_parts(b)
        tile_roof(b) if tiled(b) else None
    elif b.kind == "flats":
        carport(b)


# ------------------------------------------------------------------ what the painted walls already hold

def openings(b, p: np.ndarray, q: np.ndarray) -> list[tuple[str, float, float, float]]:  # noqa: ANN001
    """(kind, left, right, bottom) of every window and door painted on the ground storey of the wall p to q, in metres
    from p. Read back from the wall just drawn, because which cell it wears depends on its neighbours too."""
    along = (q - p) / np.hypot(*(q - p))
    away = np.array([along[1], -along[0]])
    found = []
    for co, uv in zip(reversed(b.out.co), reversed(b.out.uv)):
        if np.abs(co[0, :2] - p).max() > 80:
            break  # an earlier building
        if len(co) != 4 or abs(co[0, 2] - b.base) > 0.02 or co[2, 2] - b.base < 2.0 or np.abs((co[:, :2] - p) @ away).max() > 0.02:
            continue
        left, right = (co[0, :2] - p) @ along, (co[1, :2] - p) @ along
        for group, cells in fronts.CELLS.items():
            for k, (u, v, w, h) in enumerate(cells):
                if not (v < uv[0, 1] < v + h and u - 1e-6 <= uv[0, 0] < u + w - 1e-6):
                    continue
                x0, x1 = ((uv[n, 0] - u) / w * fronts.LOT_M for n in (0, 1))
                size = (right - left) / max(x1 - x0, 1e-6)
                found += [(name, left + (x - x0) * size, left + (x + wide - x0) * size, low) for name, x, low, wide, _ in fronts.PARTS.get(group, [[]] * 9)[k]]
    return [f for f in found if f[2] > 0 and f[1] < np.hypot(*(q - p))]


def gap(taken: list, length: float, need: float, seed: int) -> float | None:
    """The middle of a stretch of wall at least `need` wide without a window or a door, or None."""
    edges, free = [0.3, *sorted(x for t in taken for x in (t[1] - 0.2, t[2] + 0.2)), length - 0.3], []
    for x0, x1 in zip(edges, edges[1:]):
        if x1 - x0 >= need and not any(t[1] < (x0 + x1) / 2 < t[2] for t in taken):
            free.append((x0, x1))
    if not free:
        return None
    x0, x1 = free[seed % len(free)]
    return x0 + need / 2 + (x1 - x0 - need) * (seed % 5) / 4


def wall_of(b, p: np.ndarray, q: np.ndarray) -> details.Wall:  # noqa: ANN001
    return details.Wall(b.out, p, q, fronts.PLAIN)


def seen_walls(b, least: float, room: float) -> list:  # noqa: ANN001
    """The walls toward the track, longest first, that are not on the street and have room in front."""
    walls = [(np.hypot(*(q - p)), p, q) for k, p, q, level in b.walls(least)
             if level >= details.NEAR and k != b.street() and b.site.around.free(b.site.i, p, q, room)]
    return [(p, q) for _, p, q in sorted(walls, key=lambda w: -w[0])]


# ------------------------------------------------------------------ the back of a house

def door(w: details.Wall, x: float, z: float, d: float, rgb: tuple, wide: float = DOOR_W, high: float = DOOR_H) -> None:
    """A door leaf in a white frame, with a pane in it, on a face standing d out from the wall."""
    for out, side, top, low, tone in ((0.03, 0.1, 0.1, 0.0, details.TRIM), (0.05, 0.0, 0.0, 0.0, rgb), (0.07, -0.2, -0.25, high * 0.55, GLASS)):
        w.box(x - wide / 2 - side, x + wide / 2 + side, z + low, z + high + top, d + out, tone, "f")


def steps(w: details.Wall, x: float, z0: float, floor: float, d: float, rgb: tuple, deep: float = 1.0) -> None:
    """A landing in front of a door and the steps down from it, straight out."""
    count = max(1, int(round((floor - z0) / STEP)) - 1)
    w.box(x - 0.7, x + 0.7, z0 - 0.4, floor, d + deep, rgb, "ftlr", d)
    for n in range(1, count + 1):
        w.box(x - 0.55, x + 0.55, z0 - 0.4, floor - n * (floor - z0) / (count + 1), d + deep + 0.28 * n, rgb, "ftlr", d + deep + 0.28 * (n - 1))


def back(b) -> None:  # noqa: ANN001
    """One way out to the garden: a door and steps, a porch built on (the laundry), or a wooden deck."""
    floor = b.base + min(FLOOR, b.eave - b.base - DOOR_H - 0.15)
    for p, q in seen_walls(b, 3.5, PORCH_OUT + 1.2):
        length, style = float(np.hypot(*(q - p))), b.seed // 7 % 5
        taken = openings(b, p, q)
        if any(t[0] in ("door", "garage", "porch") for t in taken):
            return
        for need in ((PORCH_W if style < 2 else 1.5), 1.2):
            x = gap(taken, length, need, b.seed)
            if x is not None:
                break
        else:
            continue
        w, leaf = wall_of(b, p, q), DOORS[b.seed // 3 % len(DOORS)]
        if style < 2 and need == PORCH_W and b.eave - floor > 2.35:
            back_porch(b, w, x, floor, leaf)
            return
        door(w, x, floor, 0.0, leaf)
        if style == 2 and b.site.around.free(b.site.i, p, q, DECK_OUT + 0.6):
            deck(w, min(max(x, DECK_W / 2 + 0.1), max(length - DECK_W / 2 - 0.1, DECK_W / 2)), x, b.base, floor)
        else:
            steps(w, x, b.base, floor, 0.0, details.CONCRETE)
        if b.seed % 2 and floor + DOOR_H + 0.45 < b.eave:  # a small roof over the door
            z = floor + DOOR_H + 0.12
            w.quad(((x - 0.7, 0.75, z), (x + 0.7, 0.75, z), (x + 0.7, 0, z + 0.28), (x - 0.7, 0, z + 0.28)), (104, 102, 100))
            w.box(x - 0.7, x + 0.7, z - 0.1, z, 0.75, details.TRIM, "flr")
        return


def back_porch(b, w: details.Wall, x: float, floor: float, leaf: tuple) -> None:  # noqa: ANN001
    """The small room at the kitchen door that these houses have at the back, under its own lean-to roof."""
    left, right, high = x - PORCH_W / 2, x + PORCH_W / 2, min(floor + 2.5, b.eave - 0.1)
    low = high - 0.28
    w.box(left, right, b.base - 0.4, low, PORCH_OUT, b.paint, "flr")
    for at, order in ((left, 1), (right, -1)):
        b.out.add([w.at(*c) for c in ((at, 0, low), (at, PORCH_OUT, low), (at, 0, high))[::order]], fronts.PLAIN[:3], b.paint)
    out, drop = PORCH_OUT + 0.2, low - 0.04
    w.quad(((left - 0.15, out, drop), (right + 0.15, out, drop), (right + 0.15, 0, high + 0.02), (left - 0.15, 0, high + 0.02)), (112, 110, 106))
    w.box(left - 0.15, right + 0.15, drop - 0.12, drop, out, details.TRIM, "f")
    door(w, x - 0.45, floor, PORCH_OUT, leaf, 0.8, min(DOOR_H, low - floor - 0.12))
    for grow, d, tone in ((0.08, 0.03, details.TRIM), (0.0, 0.05, GLASS)):
        w.box(x + 0.35 - grow, x + 0.9 + grow, floor + 0.95 - grow, floor + 1.75 + grow, PORCH_OUT + d, tone, "f")
    steps(w, x - 0.45, b.base, floor, PORCH_OUT, details.CONCRETE, 0.3)


def deck(w: details.Wall, middle: float, x: float, z0: float, floor: float) -> None:
    """A wooden deck with a rail; its steps go down in front of the door."""
    left, right = middle - DECK_W / 2, middle + DECK_W / 2
    w.box(left, right, z0 - 0.4, floor, DECK_OUT, WOOD, "ftlr")
    way = min(max(x, left + 0.55), right - 0.55)
    for a, c in ((left, way - 0.5), (way + 0.5, right)):
        if c - a > 0.2:
            w.box(a, c, floor + 0.86, floor + 0.96, DECK_OUT, WOOD, "ft", DECK_OUT - 0.1)
            for post in (a, c - 0.09):
                w.box(post, post + 0.09, floor, floor + 0.86, DECK_OUT, WOOD, "fl", DECK_OUT - 0.09)
    w.box(way - 0.5, way + 0.5, z0 - 0.4, (z0 + floor) / 2, DECK_OUT + 0.3, WOOD, "ftlr", DECK_OUT)


# ------------------------------------------------------------------ fronts and flats

def entry(b) -> None:  # noqa: ANN001
    """The Mediterranean entry: an arch in a small tile-capped porch round the front door."""
    k = b.street()
    if k is None or b.finish != "stucco" or b.seed % 5 > 2 or b.eave - b.base < 2.75:
        return
    p, q = b.ring[k], b.ring[(k + 1) % len(b.ring)]
    if b.site.level(p, q) < details.NEAR or not b.site.around.free(b.site.i, p, q, ENTRY_OUT + 0.5):
        return
    taken = openings(b, p, q)
    found = [t for t in taken if t[0] == "door"]
    if not found or any(t[0] == "porch" for t in taken):
        return
    w, x, half = wall_of(b, p, q), (found[0][1] + found[0][2]) / 2, ENTRY_W / 2
    if x - half < 0 or x + half > w.length:
        return
    top = b.base + 2.5
    w.box(x - half, x + half, b.base - 0.4, top, ENTRY_OUT, b.paint, "flr")
    for (a, low), (c, high) in zip(ARCH, ARCH[1:]):  # a dark opening, a strip for each piece of the curve
        w.quad(((x - 0.6 + a, ENTRY_OUT + 0.02, b.base + low), (x + 0.6 - a, ENTRY_OUT + 0.02, b.base + low),
                (x + 0.6 - c + 1e-3, ENTRY_OUT + 0.02, b.base + high), (x - 0.6 + c - 1e-3, ENTRY_OUT + 0.02, b.base + high)), SHADE)
    tiles(b, [w.at(x - half - 0.15, ENTRY_OUT + 0.25, top - 0.08), w.at(x + half + 0.15, ENTRY_OUT + 0.25, top - 0.08),
              w.at(x + half + 0.15, 0, top + 0.42), w.at(x - half - 0.15, 0, top + 0.42)])
    for at, order in ((x - half, 1), (x + half, -1)):
        b.out.add([w.at(*c) for c in ((at, 0, top), (at, ENTRY_OUT, top), (at, 0, top + 0.4))[::order]], fronts.PLAIN[:3], b.paint)


def carport(b) -> None:  # noqa: ANN001
    """Parking under the upper floors of the flats of the 1950s and 60s: open bays, and a flat roof on posts in front."""
    if b.row["id"] in FLATS or b.eave - b.base < 4.0:
        return
    for p, q in seen_walls(b, CARPORT_LEAST, CARPORT_OUT + 1.0)[:1]:
        w, top = wall_of(b, p, q), b.base + CARPORT_HIGH
        bays = min(3, int((w.length - 0.6) // fronts.LOT_M)) or 1
        each = min(fronts.LOT_M, w.length - 0.6)
        left = (w.length - bays * each) / 2
        for n in range(bays):  # the atlas's three open bays, standing clear of the window frames they replace
            w.box(left + n * each, left + (n + 1) * each, b.base, top, 0.17, b.paint, "f", uv=fronts.cell_uv("flat_ground", 0, z1=CARPORT_HIGH))
        w.box(left, left + bays * each, top, top + 0.22, CARPORT_OUT, details.TRIM, "flr")
        w.box(left, left + bays * each, top, top + 0.22, CARPORT_OUT, (150, 149, 145), "t")
        for n in range(bays * 2 + 1):
            x = min(left + n * each / 2, left + bays * each - 0.12)
            w.box(x, x + 0.12, b.base - 0.4, top, CARPORT_OUT - 0.1, STEEL, "flr" if b.site.sills else "f", CARPORT_OUT - 0.22)


# ------------------------------------------------------------------ roofs

def tiled(b) -> bool:  # noqa: ANN001
    return b.finish == "stucco" and b.seed // 11 % 4 == 0 and b.site.d_track < details.EDGE_M


def slopes(b) -> tuple[list, list, float]:  # noqa: ANN001
    """(slopes, gable ends, eave) of a pitched roof that house_fronts.tile made up: the same numbers give the same roof.
    Nothing for one the lidar found, whose planes a district is not given."""
    made = None if b.flat or b.row["roof"] != "flat" else fronts.pitched(b.ring, b.row["eave"], b.base, b.site.i)
    return (made[1], made[2], made[0]) if made else ([], [], b.eave)


def tiles(b, corners: list, rgb: tuple = TILE) -> None:  # noqa: ANN001
    """Clay tiles on a slope given as its lower left, lower right, upper right and upper left corners (or three): the
    atlas's stripes run down it like the rows of round tiles."""
    c = [np.asarray(v, float) for v in corners]
    wide = float(np.linalg.norm(c[1] - c[0]))
    along = (c[1] - c[0]) / max(wide, 1e-6)
    pieces = max(1, int(np.ceil(wide / TILE_M))) if len(c) == 4 else 1
    u, v, w, h = fronts.CELLS["extra"][1]
    for n in range(pieces):
        f0, f1 = n / pieces, (n + 1) / pieces
        part = c if pieces == 1 else [c[0] + (c[1] - c[0]) * f0, c[0] + (c[1] - c[0]) * f1, c[3] + (c[2] - c[3]) * f1, c[3] + (c[2] - c[3]) * f0]
        x = np.array([(at - c[0]) @ along for at in part])
        x = (x - x.min()) * min(1.0, TILE_M / max(np.ptp(x), 1e-6)) / fronts.LOT_M
        b.out.add(part, [(u + w * t, v + h * (0.2 if k < 2 else 0.8)) for k, t in enumerate(x)], rgb)


def tile_roof(b) -> None:  # noqa: ANN001
    """Clay tiles: over the whole of a pitched roof, or as a cap along the parapet of a flat one."""
    for slope in slopes(b)[0]:
        tiles(b, [np.asarray(c, float) + (0, 0, TILE_OFF) for c in slope])
    if not b.flat:
        return
    for _, p, q, level in b.walls(2.5):
        if level >= details.NEAR or b.site.d_track >= details.NEAR_M:
            w = wall_of(b, p, q)
            tiles(b, [w.at(-0.3, 0.3, b.eave + 0.08), w.at(w.length + 0.3, 0.3, b.eave + 0.08), w.at(w.length, -0.26, b.eave + 0.54), w.at(0, -0.26, b.eave + 0.54)])
            w.quad(((w.length, -0.26, b.eave), (0, -0.26, b.eave), (0, -0.26, b.eave + 0.54), (w.length, -0.26, b.eave + 0.54)), tuple(0.8 * v for v in b.paint))  # its back, seen over the roof


def on_slope(slope: np.ndarray, across: float, up: float) -> np.ndarray:
    """The point a share of the way along a slope and a share of the way up it."""
    c = np.asarray(slope, float)
    top = (c[2], c[3]) if len(c) == 4 else (c[2], c[2])
    low = c[0] + (c[1] - c[0]) * across
    return low + (top[1] + (top[0] - top[1]) * across - low) * up


def roof_parts(b) -> None:  # noqa: ANN001
    """The pipes every roof has, and on one in six solar panels; a louvre under each gable toward the track."""
    if b.site.d_track >= ROOF_M:
        return
    planes, ends, eave = slopes(b)
    turn = b.ring[1] - b.ring[0]
    turn = turn / np.hypot(*turn)
    sunny = b.seed // 5 % 6 == 0
    if planes:
        # ASSUMED: the panels lie on the slope nearest south, as installers place them
        south = min(planes[:2] if len(planes) > 1 else planes, key=lambda s: np.cross(s[1] - s[0], s[2] - s[0])[1])
        if sunny and len(south) == 4:
            b.out.add([on_slope(south, a, u) + (0, 0, 0.14) for a, u in ((0.25, 0.22), (0.75, 0.22), (0.72, 0.8), (0.28, 0.8))], fronts.PLAIN, PANEL)
        other = next(s for s in planes if s is not south)
        pipes = [on_slope(other, 0.3 + 0.1 * (b.seed % 5), 0.6)]
    elif b.flat:
        middle = b.ring.mean(0)
        if not fronts.inside(np.array([middle + o for o in ((2, 2), (-2, 2), (2, -2), (-2, -2))]), b.ring).all():
            return
        if sunny:
            flat_panels(b, middle)
        pipes = [np.array([*(middle + turn * (1.9 if b.seed % 2 else -1.9)), b.eave])]
    else:
        pipes = []
    for x, y, z in pipes:  # the water heater's flue and its cap
        details.block(b.out, x, y, z - 0.1, z + 0.6, 0.16, 0.16, turn, STEEL, fronts.PLAIN)
        if b.site.d_track < details.CLOSE_M:
            details.block(b.out, x, y, z + 0.6, z + 0.72, 0.32, 0.32, turn, STEEL, fronts.PLAIN)
    for end in ends:
        gable_vent(b, end, eave)


def flat_panels(b, middle: np.ndarray) -> None:  # noqa: ANN001
    """Two rows of panels leaning ten degrees to the south, with their backs closed."""
    for row in (-0.95, 0.95):
        x, y = middle + (0.0, row)
        lo, hi = b.eave + 0.12, b.eave + 0.42
        a, c, e, f = (x - 1.7, y - 0.8), (x + 1.7, y - 0.8), (x + 1.7, y + 0.8), (x - 1.7, y + 0.8)
        b.out.add([(*a, lo), (*c, lo), (*e, hi), (*f, hi)], fronts.PLAIN, PANEL)
        b.out.add([(*e, b.eave), (*f, b.eave), (*f, hi), (*e, hi)], fronts.PLAIN, STEEL)


def gable_vent(b, end: np.ndarray, eave: float) -> None:  # noqa: ANN001
    """A louvre in a white frame under the ridge."""
    p, q, top = end[0][:2], end[1][:2], float(end[2][2])
    if b.site.level(p, q) < details.NEAR or top - eave < 0.9:
        return
    w = wall_of(b, p, q)
    x, z = w.length / 2, eave + (top - eave) * 0.3
    w.box(x - 0.33, x + 0.33, z - 0.07, z + 0.52, 0.03, details.TRIM, "f")
    w.box(x - 0.26, x + 0.26, z, z + 0.45, 0.05, (190, 188, 182), "f", uv=fronts.LOUVRES)


def check() -> None:
    from house_districts import Building

    def house(ring: np.ndarray, flat: bool, seed: int, **more) -> tuple:  # noqa: ANN003
        row = {"id": f"w{seed}", "type": "house", "front": 0, "roof": "flat", "eave": 4.0, "storeys": 1, **more}
        out, site = fronts.Quads(), fronts.Site(fronts.Around([[ring]], [4.0]), 0, ring, 20.0, 330.0)
        site.level, site.d_track = lambda p, q: details.CLOSE, 20.0  # every wall close by, wherever the track runs
        what = kind(row, ring, 4.0) or "house"
        fronts.building(out, ring, 0.0, 4.0, 0.0, row, False, flat, site)
        before = len(out.co)
        extras(Building(out, row, ring, 0.0, 4.0, 5.0, flat, what, "stucco", (200, 200, 200), seed, site))
        return what, out, before

    box = lambda w, d: np.array([[0, 0], [w, 0], [w, d], [0, d]], float) + 500.0  # noqa: E731
    assert house(box(4, 5), True, 3)[0] == "blank" and house(box(9, 12), True, 3)[0] == "house", "a shed is no house"
    most, kinds = 0, set()
    for seed in range(120):
        _, out, before = house(box(9, 12), seed % 2 == 0, seed)
        new = out.co[before:]
        spent = sum(len(c) - 2 for c in new)
        most = max(most, spent)
        kinds.add(spent)
        assert all(np.isfinite(c).all() and len(c) == len(u) for c, u in zip(out.co, out.uv))
        assert all(np.linalg.norm(np.cross(c[1] - c[0], c[2] - c[0])) > 1e-6 for c in new), "no part without a size"
        low, high = np.min([c.min(0) for c in new] or [[500, 500, 0]], 0), np.max([c.max(0) for c in new] or [[500, 500, 0]], 0)
        assert (low > (496.5, 496.5, -0.5)).all() and (high < (512.5, 515.5, 7.5)).all(), (seed, low, high)
    assert 40 < most < 160 and len(kinds) > 8, (most, len(kinds))
    _, out, before = house(box(9, 12), True, 4)
    b = Building(out, {"front": 0}, box(9, 12), 0.0, 4.0, 4.0, True, "house", "stucco", (0, 0, 0), 4, None)
    assert openings(b, b.ring[0], b.ring[1]), "the front's door and windows are read back from its wall"
    assert gap([("window", 3.0, 4.0, 0.8)], 7.6, 1.5, 0) < 3.0 and gap([("window", 0.5, 7.0, 0.8)], 7.6, 1.5, 0) is None
    print("district_berkeley: ok, at most", most, "triangles on a house")


if __name__ == "__main__":
    check()
