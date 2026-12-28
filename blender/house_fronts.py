"""Houses, row houses, apartments and shops out of footprints: which front each wall wears, in which paint,
and the parapets, bay windows and pitched roofs that a box does not have. Used by build_open_air.py for
every building beside the Red Line. Plain numpy, so it checks itself without Blender:
  tools/lidar/.venv/bin/python blender/house_fronts.py

Reads data/above_ground/tex/house_atlas.json (pipeline/house_atlas.py): the cells, each one storey of one
front 7.6 m wide. What stands out from the walls is in house_details.py; what stands round a building, and so
which walls show, in house_places.py.

  row    San Francisco and Daly City: a house is one lot wide (25 ft, 7.6 m; San Francisco Planning
         Department, Residential Design Guidelines, 2003), so a longer front is several houses, each with
         its own paint, windows, parapet and perhaps a bay. The garage is on the ground storey.
  house  elsewhere: one or two storeys, one paint, and a hipped or gabled roof where the footprint is
         simple and the lidar did not already give the roof's shape.
  flats  four storeys or more, or a large residential footprint: one front repeated.
  shop   storefronts below, a plain wall above.
  works  sheet metal or concrete, doors below and perhaps a strip of windows at the top.
  box    a shipping container or a trailer: ribbed steel in a shipping line's colour.
  office five storeys or more, or a large hall too tall for one: pale concrete with bands of windows.
  glass  most buildings over 40 m.
Which house has which paint is ASSUMED: shares read by eye from BART's 2025 Cab Cam ride (video
yYVpPqd66FA), drawn from each building's OpenStreetMap number so that a rebuild gives the same street.
Brick is left out: the frames show next to none in houses.
"""
from __future__ import annotations

import functools
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import house_details as details  # noqa: E402
import house_districts as districts  # noqa: E402
import house_heights as heights  # noqa: E402
from house_outlines import area, ears, moved, outline, simple  # noqa: E402
from house_places import Around, ground_under, inside, lowest_ground, toward_track  # noqa: E402

ATLAS = json.loads((Path(__file__).resolve().parent.parent / "data" / "above_ground" / "tex" / "house_atlas.json").read_text())
CELLS, PARTS, (LOT_M, CELL_H_M) = ATLAS["cells"], ATLAS["parts"], ATLAS["cell_m"]
INSET = 1.5 / ATLAS["px"]  # keeps a cell's edge off its neighbour's pixels
STOREY_M = 3.05
ROW_LEAST_M, FRONT_M, LOT_M2 = 5.2, 4.0, 200.0  # a row house this tall has two storeys; a larger footprint than LOT_M2 is a
# row of houses (a lot is 7.6 by about 30 m, half of it built on)
SLIT_M, SHORT_M, PAIR_M = 2.2, 5.2, 3.8  # a wall under SLIT_M has no door, one under SHORT_M one window or (from PAIR_M) two
BAY_WALL_M, BAY_LIGHT_M = 1.2, 1.5  # the map draws a row house's bay window as steps in its outline: a step this wide holds one
# light, cut from this much of the window's picture (so on the narrowest the light is 0.9 m wide)
FLATS_STOREYS, FLATS_M2 = 4, 330.0
TURRET_M2 = 100.0
PUBLIC, WORSHIP = {"school", "college", "university", "hospital", "public", "civic", "government", "police_station"}, {"church", "temple", "chapel", "mosque", "synagogue"}
BOX_M2 = 700.0  # a single storey larger than this is a hall or a store, not a house
STORE_M2, STORE_HIGH_M, STORE_STOREY_M = 1200.0, 10.0, 4.5  # a shop this large and no higher is a store or a hall: tall storeys, and
# no house windows in its sides but plain wall, a door or a loading door (ASSUMED; the aerial of Patio Espanol and of 2965 Junipero Serra)
BAY_W, BAY_OUT, BAY_SIDE = 3.1, 0.75, 0.55  # bay window: width, how far it stands out, width of each slanted side
PARAPET = (0.25, 1.0)
PITCH, EAVE_OUT, ROOF_MAX_M2 = (0.33, 0.5), details.EAVE_OUT, 420.0  # 4 in 12 to 6 in 12, common on the East Bay's houses
TRIM, TILE = (238, 238, 232), (150, 78, 54)

# (share, sRGB)
ROW_PAINT = ((19, (238, 238, 234)), (12, (234, 229, 216)), (12, (208, 210, 211)), (9, (164, 168, 171)), (8, (176, 198, 214)),
             (5, (132, 152, 170)), (6, (194, 208, 184)), (4, (156, 168, 144)), (8, (238, 226, 184)), (7, (232, 200, 186)),
             (6, (205, 186, 158)), (3, (180, 140, 118)), (3, (74, 88, 100)), (4, (134, 116, 100)), (5, (150, 194, 176)), (4, (142, 176, 202)), (4, (184, 200, 146)), (4, (222, 196, 160)))
HOUSE_PAINT = ((11, (238, 238, 233)), (11, (234, 224, 200)), (11, (212, 196, 168)), (9, (190, 170, 142)), (10, (204, 207, 208)),
               (9, (156, 162, 166)), (8, (164, 178, 152)), (6, (238, 224, 172)), (8, (134, 154, 170)), (6, (130, 108, 90)),
               (5, (226, 192, 170)), (5, (88, 104, 112)), (4, (156, 190, 174)), (4, (140, 164, 184)), (4, (170, 180, 138)), (8, (160, 150, 136)), (4, (112, 122, 106)))
# Warehouses and sheds: white, grey, tan and pale blue sheet metal and concrete (ASSUMED shares).
WORKS_PAINT = ((24, (226, 226, 222)), (18, (196, 196, 190)), (14, (212, 202, 180)), (10, (164, 168, 168)), (6, (172, 190, 200)),
               (5, (150, 120, 96)), (4, (126, 140, 130)))
# Containers and trailers: rust red, orange, two blues, green, grey and white (ASSUMED shares).
BOX_PAINT = ((20, (142, 66, 52)), (14, (188, 104, 58)), (16, (62, 92, 132)), (10, (110, 140, 168)), (12, (70, 108, 88)), (14, (150, 152, 152)), (14, (214, 214, 208)))
SIDING = {"house": 0.45, "row": 0.3}  # the share in boards rather than stucco, ASSUMED; a works' share is in ribbed steel
RIBBED = 0.55
ROW_HOUSES_FROM_S = -4000.0  # south of here the Red Line's own s is past Daly City, in Colma and South San Francisco
BOX_YARD_M2, BOX_HIGH_M = 160.0, 8.5  # what only the lidar knows and is no larger: containers (2.4 by 6 or 12 m, 2.6 m high, up to three
# on one another), trailers and tanks in yards. On no map, so ASSUMED
SHED_M2 = 60.0  # a smaller one is a shed, a tank or a trailer: plain
FLATS_PAINT = ((24, (236, 232, 222)), (20, (222, 208, 180)), (16, (206, 208, 206)), (12, (200, 178, 148)), (10, (170, 172, 172)),
               (8, (226, 196, 172)), (6, (150, 166, 176)), (4, (172, 120, 92)))
OFFICE_PAINT = ((30, (232, 230, 224)), (25, (216, 214, 208)), (20, (228, 222, 208)), (15, (200, 202, 202)), (10, (208, 198, 184)))
OFFICE_STOREYS, TOWER_M, HALL_M, HALL_M2 = 5, 40.0, 11.0, 1000.0  # [CABCAM] s -3000 and 25000
HALL_LOW_M, HALL_DEEP_M, HALL_FILLED, HALL_LEAST_M2 = 6.0, 20.0, 0.85, 600.0
MOST_HUE, MOST_COOL = 0.20, 0.25  # no wall is stronger than this (largest less smallest channel, over the largest): the film's
# strongest warm ones beside the line are about there, and paler ones look orange already in the low sun of the sim.
# Its greens and blues go further (MOST_COOL): mint and sky-blue houses at s -1500 and 26500


TWIN_M, SAME_PAINT = 25.0, 14.0  # no two houses this near wear the same windows or paints this close (of 255)
PLANT_M2 = 260.0  # plant on flat roofs from this size up
BOARD = np.array([0.0, 0.0, details.FASCIA])
GRAIN_M, ROLL, GRAIN_TONE = 3.0, 5.0, 0.83  # pipeline/roof_grain.py: the picture's width, how much larger it lies on a flat roof, its mean


class Quads:
    """Faces of three or four corners, each with its place on the atlas and one paint."""

    def __init__(self) -> None:
        self.co: list[np.ndarray] = []
        self.uv: list[np.ndarray] = []
        self.rgb: list[tuple] = []

    def add(self, co, uv, rgb) -> None:
        self.co.append(np.asarray(co, float))
        self.uv.append(np.asarray(uv, float))
        self.rgb.append(tuple(rgb))


UNIT_IN_M = 0.06  # more than the web copies of the longest tiles round two walls together


def pick(shares: tuple, rng: np.random.Generator, free: bool = False) -> tuple:
    """A paint by its share, a little lighter or darker; free: steel, whose colour is not held to the houses'."""
    w = np.array([s for s, _ in shares], float)
    base = np.array(shares[int(rng.choice(len(w), p=w / w.sum()))][1], float)
    hue = (base.max() - base.min()) / base.max()
    most = 1.0 if free else MOST_COOL if base[0] < base[1:].max() else MOST_HUE
    if hue > most:
        base = base.max() - (base.max() - base) * most / hue
    return tuple(np.clip(base * rng.uniform(0.93, 1.04), 0, 255))


def cell_uv(group: str, k: int, x0: float = 0.0, x1: float = LOT_M, z1: float = CELL_H_M, z0: float = 0.0) -> list[tuple[float, float]]:
    """The corners (lower left, lower right, upper right, upper left) of a part of a cell, in metres on it. Past
    LOT_M it runs on into the next versions of the same storey: the picture repeats sideways."""
    u, v, w, h = CELLS[group][k % len(CELLS[group])]
    a, c = u + w * x0 / LOT_M, u + w * x1 / LOT_M
    lo, hi = (v + INSET + (h - 2 * INSET) * z / CELL_H_M for z in (z0, z1))
    return [(a, lo), (c, lo), (c, hi), (a, hi)]


PLAIN = cell_uv("extra", 0, 3.0, 4.0, 2.0, 1.0)
BOARDS = cell_uv("extra", 0, 5.0, 7.4, 1.95, 0.0)  # a panel of fence boards
STRIPED, LOUVRES = cell_uv("extra", 1, 0.0, 6.0, 2.5, 0.5), cell_uv("extra", 3, 1.0, 4.0)


def upright(out: Quads, p: np.ndarray, q: np.ndarray, z0: float, z1: float, uv, rgb) -> None:
    """A wall from p to q, its outside to the right of p to q seen from above."""
    out.add([(*p, z0), (*q, z0), (*q, z1), (*p, z1)], uv, rgb)


def row_city(stretch: str, s0: float) -> bool:
    """Whether a tile stands where houses are built wall to wall: San Francisco and Daly City."""
    return stretch == "glen_park" or (stretch == "red_south" and s0 >= ROW_HOUSES_FROM_S)


def seed_of(row: dict) -> int:
    return int("".join(ch for ch in row["id"] if ch.isdigit()) or 0)


def is_round(ring: np.ndarray) -> bool:
    """A tank: an outline of many short sides that encloses nearly as much as a circle of its length (1 for a circle, 0.95 for eight sides)."""
    around = np.hypot(*(np.roll(ring, -1, axis=0) - ring).T).sum()
    return len(ring) >= 10 and 4 * np.pi * abs(area(ring)) / around ** 2 > 0.96


def is_hall(ring: np.ndarray, height: float) -> bool:
    """Too deep for rooms with windows and too low for two floors of them: a warehouse, as on 4th Street in Oakland. Flats
    round a court fill less of their rectangle. The limits are ASSUMED, and set so that 13 of 18 looked at over the aerial
    photo came out as halls and the five homes among them did not."""
    steps = np.roll(ring, -1, axis=0) - ring
    way = steps[np.hypot(*steps.T).argmax()]
    way = way / np.hypot(*way)
    long, deep = np.ptp(ring @ way), np.ptp(ring @ np.array([-way[1], way[0]]))
    return height < HALL_LOW_M and min(long, deep) > HALL_DEEP_M and abs(area(ring)) > HALL_FILLED * long * deep


def kind_of(row: dict, ring: np.ndarray, height: float, rows: bool) -> str:
    size, tagged = abs(area(ring)), row.get("type")
    if is_round(ring):
        return "blank"  # no windows and no doors
    storeys = max(1, round(height / STOREY_M))
    works = row.get("works") or row.get("face") == "plain"
    if tagged in PUBLIC and size > SHED_M2:
        return "office"
    if size > SHED_M2 and tagged != "apartments" and (height > TOWER_M or storeys >= OFFICE_STOREYS or works and height > HALL_M and size > HALL_M2):
        return "glass" if height > TOWER_M and seed_of(row) % 4 else "office"
    if row["id"].startswith("l") and size < BOX_YARD_M2 and height < BOX_HIGH_M:
        return "box"
    if row.get("shop"):
        return "shop"
    if works:
        return "works" if size > SHED_M2 else "blank"
    if size > BOX_M2 and storeys == 1:
        return "shop" if size < 3000 else "works"
    if tagged != "apartments" and size < TURRET_M2 and height > 2 * size ** 0.5:
        return "blank"  # twice as high as it is wide: a stair, hose or sign tower
    if tagged in (None, "yes") and size > HALL_LEAST_M2 and row["id"][0] != "r" and is_hall(ring, height):
        return "works"  # the map draws a building round a court as a relation, "r..."
    if tagged in WORSHIP:
        return "house"  # tall windows and a pitched roof, never an apartment block's balconies
    if tagged == "apartments" or storeys >= FLATS_STOREYS or (size > FLATS_M2 and storeys >= 2 and not (rows and storeys <= 3)):
        return "flats"
    return "row" if rows and size > 45 else "house"


BLOCKS = {"office", "glass", "shop", "works", "flats"}  # what stands on one of these is part of it, never a house


def kind_in(part: object, row: dict, ring: np.ndarray, height: float, rows: bool) -> str:
    """kind_of, unless the map (pipeline/building_uses.py) or the building's district knows better."""
    if row.get("use") in ("office", "canopy"):
        return row["use"]
    own = part.kind(row, ring, height) if hasattr(part, "kind") else None
    kind = own or kind_of(row, ring, height, rows)
    if row.get("on") in BLOCKS and kind in ("house", "row", "blank"):
        return row["on"]
    return "blank" if kind == "box" and part is not None and not getattr(part, "YARDS", False) else kind  # containers stand in yards


class Site:
    """Where a building stands: its number in the tile, what is round it, how far the track is, and how much of it is built."""

    def __init__(self, around: Around, i: int, ring: np.ndarray, d_track: float, fine_m: float) -> None:
        self.around, self.i, self.fine_m = around, i, fine_m
        self.toward = toward_track(*ring.mean(0))
        half = float(np.hypot(*(ring - ring.mean(0)).T).max())
        self.d_track = max(d_track, float(np.hypot(*self.toward)) - half)  # the plan's distance counts the tunnels too
        self.sills = self.d_track < details.SILL_M

    def level(self, p: np.ndarray, q: np.ndarray) -> int:
        return details.level_of(self.d_track, self.fine_m, bool((q - p)[1] * self.toward[0] - (q - p)[0] * self.toward[1] > 0))


PAINTS = {"row": ROW_PAINT, "flats": FLATS_PAINT, "works": WORKS_PAINT, "blank": WORKS_PAINT, "box": BOX_PAINT, "office": OFFICE_PAINT, "glass": OFFICE_PAINT[:1]}


def looks(row: dict, kind: str, twist: int = 0, own: dict | None = None) -> tuple[tuple, int, str]:
    """A building's paint, the number its windows are drawn from, and its finish. twist: another draw, for one that
    came out the same as its neighbour; own: the district's paints by kind."""
    rng = np.random.default_rng([seed_of(row), twist] if twist else seed_of(row))
    paint = pick({**PAINTS, **(own or {})}.get(kind, HOUSE_PAINT), rng, kind == "box")
    look = int(rng.integers(1 << 16))
    other = rng.random()
    return paint, look, ("ribs" if other < RIBBED else "block") if kind == "works" else "siding" if other < SIDING.get(kind, 0.0) else "stucco"


def building(out: Quads, ring: np.ndarray, base: float, eave: float, foot: float, row: dict, rows: bool, flat: bool, site: Site, twist: int = 0, part: object = None) -> None:
    """The walls of one building from its counter-clockwise outline; foot: where the plain wall under the
    ground storey starts; rows: in the row-house city; flat: a flat roof, so a parapet; part: its district's
    module (house_districts.py)."""
    seed, height = seed_of(row), eave - base
    kind = kind_in(part, row, ring, height, rows)
    storeys = max(1, int(round(height / STOREY_M)))
    if kind == "row" and height >= ROW_LEAST_M:
        storeys = max(2, storeys)
    if kind in ("flats", "shop") and row.get("storeys"):
        storeys = min(max(1, row["storeys"]), max(1, int(height / 2.6)))
    paint, look, finish = looks(row, kind, twist, getattr(part, "PAINTS", None))
    if kind == "canopy":
        return details.canopy(out, ring, foot, eave, paint, PLAIN)
    store = kind == "shop" and abs(area(ring)) > STORE_M2 and height < STORE_HIGH_M
    if store:
        storeys = max(1, round(height / STORE_STOREY_M))
    ends = np.roll(ring, -1, axis=0)
    lengths = np.hypot(*(ends - ring).T)
    street = row.get("front")
    facing = street
    if facing is None:  # a row's street front is its long side, one lot's a short wall
        facing = int(np.argmax(lengths) if abs(area(ring)) > LOT_M2 else np.argmin(np.where(lengths < FRONT_M, np.inf, lengths)))
    way = (ends[facing] - ring[facing]) / max(lengths[facing], 1e-6)  # along the street
    slack = 0.0 if rows else 1.2  # a made-up pitched roof brings the neighbour's eave down by up to this
    for k, (p, q, length) in enumerate(zip(ring, ends, lengths)):
        if length < 0.15:
            continue
        hidden = site.around.hidden(site.i, p, q) - slack
        if hidden >= eave:
            continue
        runs = (q - p) @ way / length  # 1 along the street front, -1 along the back
        front = k == facing if street is not None or kind == "shop" else length >= FRONT_M and (kind != "row" or runs > 0.8)
        front |= kind == "row" and length < SLIT_M and runs > 0.3  # a step of the front's bay
        along = kind != "row" or abs(runs) > 0.8  # a row's lots lie side by side along its front and its back
        level = site.level(p, q)
        face = Face(*(("works", "block") if store and not front else (kind, finish)), storeys, front, row.get("raised", False), level,
                    site.around.free(site.i, p, q, details.PORCH_OUT + 0.4) if level >= details.NEAR else False, site.sills)
        edge = level if site.d_track < details.EDGE_M else details.FAR
        if foot < base - 0.05 and hidden < base:
            upright(out, p, q, foot, base, cell_uv("tower", 2, 0, min(length, LOT_M), 0.4), paint)
        lots = max(1, int(round(length / LOT_M)))
        each = kind in ("row", "works", "office", "glass") or level >= details.NEAR
        cuts = site.around.ends_of(site.i, p, q, base) if site.d_track < details.EDGE_M else []
        each |= len(cuts) > 0
        pieces = in_lots([p, *cuts, q]) if each else [p, q]
        for n, (a, c) in enumerate(zip(pieces, pieces[1:])):
            lot = int(((a + c) / 2 - ring[facing]) @ way // LOT_M)  # the same house at the front and at the back
            house = np.random.default_rng([seed, lot + 1000]) if kind == "row" and along and lots > 1 else None
            own = pick(getattr(part, "PAINTS", {}).get("row", ROW_PAINT), house) if house is not None and lot else paint
            style = int(house.integers(1 << 16)) if house is not None else look
            face.yard = site.around.yard(site.i, a, c)
            wall_unit(out, a, c, 1 if each else lots, base, eave, hidden, face, style, own, k * 5 + n)
            if n == len(pieces) - 2 and level >= details.NEAR and kind in ("row", "house", "flats", "shop", "works") and hidden < base + 0.5:
                details.wall_gear(plain_wall(out, a, c), base, eave, style + k, own, front)
            if flat and kind not in ("blank", "box"):
                top_edge(out, a, c, eave, face, edge, style, own)


def in_lots(ends: list[np.ndarray]) -> list[np.ndarray]:
    """The corners of a wall's pieces, each about one lot wide, with a corner at every one of `ends`."""
    out = [ends[0]]
    for a, c in zip(ends, ends[1:]):
        lots = max(1, int(round(float(np.hypot(*(c - a))) / LOT_M)))
        out += [a + (c - a) * n / lots for n in range(1, lots + 1)]
    return out


class Face:
    """What the pieces of one wall have in common."""

    def __init__(self, kind: str, finish: str, storeys: int, front: bool, raised: bool, level: int, roomy: bool, sills: bool = False) -> None:
        self.kind, self.finish, self.storeys, self.front, self.yard, self.raised = kind, finish, storeys, front, -np.inf, raised  # yard: how high a neighbour stands close in front
        self.level, self.roomy, self.sills = level, roomy, sills  # house_details.py: how much is built, and whether there is room in front


BLANK = {"stucco": 2, "siding": 3, "ribs": 2, "block": 2}  # the blank walls among the "tower" cells
FLATS = ("flat_slide", "flat_balcony", "flat_new")


def cell_for(face: Face, j: int, top: bool, length: float, lots: int, style: int, place: int, shut: bool = False) -> tuple:
    """The part of the atlas one storey of a piece of wall wears: (group, version, from x, to x, from z, to z).
    j: the storey, 0 at the street; top: the uppermost; lots: how many house widths the piece spans;
    shut: a neighbour stands close in front, so no windows."""
    kind, finish, front = face.kind, face.finish, face.front
    whole = (0.0, lots * LOT_M, 0.0, CELL_H_M)
    if kind == "box":
        return ("extra", 2, 0.0, min(length, LOT_M), 0.0, CELL_H_M)
    if kind == "works":
        if length >= SHORT_M and not shut:
            if top and j > 0 and style % 2 == 0:
                return (f"works_{finish}", 2, *whole)
            if j == 0:
                turn = (style + place) % 4
                # roll-up door, plain or (on one in three) a band of windows, door and window, plain
                return (f"works_{finish}", (0, 2 if style % 3 == 0 else 1, 3, 1)[turn], *whole)
        return (f"works_{finish}", 1, 0.1, min(length, LOT_M), 0.0 if j == 0 else 0.6, 1.9)
    if kind in ("row", "house", "flats") and BAY_WALL_M <= length < SLIT_M and not shut and (j or not front or kind != "row"):  # under a row house's bay is the garage
        wide = max(length, BAY_LIGHT_M)
        return ("short", int(finish == "siding"), (LOT_M - wide) / 2, (LOT_M + wide) / 2, 0.0, CELL_H_M)
    if kind == "blank" or shut or length < (3.5 if kind in ("office", "glass") else SLIT_M):
        return ("tower", BLANK[finish], 0.0, min(length, LOT_M), 0.0 if j == 0 else 0.6, CELL_H_M)
    if kind in ("office", "glass"):
        return ("office", 3, *whole) if j == 0 else ("office", style % 3, *whole) if kind == "office" else ("tower", style % 2, *whole)
    if lots == 1 and length < SHORT_M:
        return ("short", (0 if length < PAIR_M else 2) + (finish == "siding"), (LOT_M - length) / 2, (LOT_M + length) / 2, 0.0, CELL_H_M)
    if kind == "flats":
        return ("flat_ground", style + place, *whole) if j == 0 and front else (FLATS[style % 3], style // 3 + place, *whole)
    if kind == "shop":
        return (("shop_ground" if j == 0 else "shop_upper") if front else "side_stucco", style + place, *whole)
    if kind == "row" and j == 0 and face.storeys > 1:
        return ("row_ground" if front else f"side_{finish}", style + (0 if front else place), *whole)
    if kind == "row" and j > 0:
        return (f"row_upper_{finish}", style, *whole)
    if not front and place % 3:
        return (f"side_{finish}", style + place, *whole)
    return (f"house_ground_{finish}" if j == 0 and front else f"house_upper_{finish}", style + place, *whole)


def plain_wall(out: Quads, a: np.ndarray, c: np.ndarray) -> details.Wall:
    w = details.Wall(out, a, c, PLAIN)
    w.striped = STRIPED
    return w


def wall_unit(out: Quads, a: np.ndarray, c: np.ndarray, lots: int, base: float, eave: float, hidden: float, face: Face, style: int, paint: tuple, place: int) -> None:
    """One piece of wall, storey by storey, leaving out the storeys a neighbour stands against."""
    length, step = float(np.hypot(*(c - a))), (eave - base) / face.storeys
    for level in range(face.storeys):
        z0, z1 = base + level * step, base + (level + 1) * step
        if z1 <= hidden + 0.05:
            continue
        group, k, x0, x1, low, high = cell_for(face, level + face.raised, level == face.storeys - 1, length, lots, style, place, z0 + 1.0 < face.yard)
        upright(out, a, c, z0, z1, cell_uv(group, k, x0, x1, high, low), paint)
        if face.level >= details.NEAR and lots == 1:
            parts = PARTS[group][k % len(PARTS[group])]
            details.dress(plain_wall(out, a, c), parts, x0, x1, z0, step / CELL_H_M, paint, face.level, face.roomy, style + place, face.sills, details.trim_of(paint, style // 7))
    if (face.kind == "row" and face.front and face.level > details.FAR and not face.raised and face.storeys > 1
            and length > BAY_W + 2 and style % 9 < 5 and hidden < base):
        bay(out, a, c, base + step, eave - 0.2, face, paint, (style // 9) % 2 == 0, style)


def bay(out: Quads, a: np.ndarray, c: np.ndarray, z0: float, z1: float, face: Face, paint: tuple, slanted: bool, style: int = 0) -> None:
    """A bay window over the upper storeys in the middle of the front from a to c."""
    along = (c - a) / np.hypot(*(c - a))
    away = np.array([along[1], -along[0]])
    mid = (a + c) / 2
    back = [mid - along * BAY_W / 2, mid + along * BAY_W / 2]
    cut = BAY_SIDE if slanted else 0.0
    fp, fq = back[0] + along * cut + away * BAY_OUT, back[1] - along * cut + away * BAY_OUT
    group, storeys = f"row_upper_{face.finish}", face.storeys - 1
    wide, narrow = (0, 2) if face.finish == "stucco" else (2, 0)  # the version with three lights in the middle, and the one with a single at the left
    step = (z1 - z0) / storeys
    for j in range(storeys):
        lo, hi = z0 + j * step, z0 + (j + 1) * step
        upright(out, fp, fq, lo, hi, cell_uv(group, wide, 2.1, 5.5), paint)
        if face.level >= details.NEAR:
            details.dress(plain_wall(out, fp, fq), PARTS[group][wide], 2.1, 5.5, lo, step / CELL_H_M, paint, face.level, False, 0, face.sills, details.trim_of(paint, style // 7))
        for p, q in ((back[0], fp), (fq, back[1])):
            upright(out, p, q, lo, hi, cell_uv(group, narrow, 0.95, 2.2) if slanted else cell_uv(f"side_{face.finish}", 0, 0, 1.0), paint)
    for z, order, tone in ((z1, 1, TRIM), (z0, -1, tuple(0.5 * v for v in paint))):
        out.add([(*x, z) for x in (back[0], fp, fq, back[1])][::order], PLAIN, tone)


def top_edge(out: Quads, a: np.ndarray, c: np.ndarray, eave: float, face: Face, level: int, style: int, paint: tuple) -> None:
    """The parapet of a flat roof: on a row house's street front its height and its finish differ from house to
    house, and some wear a strip of clay tiles."""
    along = (c - a) / max(float(np.hypot(*(c - a))), 1e-6)
    away = np.array([along[1], -along[0]])
    street = face.kind == "row" and face.front
    if level == details.FAR and not street:
        return
    if street and style % 7 == 3:  # clay tiles on a small slope
        lo, hi = [x + away * 0.45 for x in (a, c)], [x - away * 0.25 for x in (a, c)]
        out.add([(*lo[0], eave - 0.15), (*lo[1], eave - 0.15), (*hi[1], eave + 0.75), (*hi[0], eave + 0.75)], PLAIN, TILE)
        out.add([(*hi[1], eave), (*hi[0], eave), (*hi[0], eave + 0.75), (*hi[1], eave + 0.75)], PLAIN, tuple(0.8 * v for v in paint))  # its back, seen from above and behind
        return
    f = ((style // 18) % 97) / 96
    up = PARAPET[0] + f * (PARAPET[1] - PARAPET[0]) if street else PARAPET[0] if face.kind in ("row", "house") else 0.6
    details.parapet(plain_wall(out, a, c), eave, up, paint, paint if style % 3 else TRIM, cell_uv("tower", 2, 0, LOT_M, 1.2, 0.8), level)


# ------------------------------------------------------------------ pitched roofs

def pitched(ring: np.ndarray, middle: float, base: float, seed: int) -> tuple[float, list[np.ndarray], list[np.ndarray], np.ndarray | None] | None:
    """A hipped or gabled roof whose mean height is about `middle`: (eave height, its slopes, the gable ends,
    the flat top left over or None). None where the footprint is too large, too small or too odd for one."""
    ring = simple(ring)
    size = area(ring)
    if len(ring) < 4 or not 40.0 < size < ROOF_MAX_M2:
        return None
    rng = np.random.default_rng(seed + 5)
    pitch = rng.uniform(*PITCH)
    e = np.roll(ring, -1, axis=0) - ring
    ln = np.hypot(*e.T)
    square = len(ring) == 4 and abs(ln[0] - ln[2]) < 0.12 * ln[0] and abs(ln[1] - ln[3]) < 0.12 * ln[1]
    half = min(ln[0], ln[1]) / 2 if square else 0.0
    inner = None
    if not square:
        for half in (3.2, 2.4, 1.6, 1.0):
            inner = moved(ring, half)
            if inner is not None and ears(inner):
                break
        else:
            return None
    rise = half * pitch
    eave = max(middle - 0.45 * rise, base + 2.3)
    edge = moved(ring, -EAVE_OUT)
    if edge is None:
        return None
    low, top = eave - EAVE_OUT * pitch, eave + rise
    up = lambda p, z: np.array([p[0], p[1], z])  # noqa: E731
    if not square:
        n = len(ring)
        return eave, [np.array([up(edge[k], low), up(edge[(k + 1) % n], low), up(inner[(k + 1) % n], top), up(inner[k], top)]) for k in range(n)], [], \
            np.column_stack([inner, np.full(n, top)])
    k = 0 if ln[0] <= ln[1] else 1  # walls k and k + 2 are the short ones
    i = [k, (k + 1) % 4, (k + 2) % 4, (k + 3) % 4]
    m0, m1 = (ring[i[0]] + ring[i[1]]) / 2, (ring[i[2]] + ring[i[3]]) / 2
    axis = (m1 - m0) / np.hypot(*(m1 - m0))
    gabled = rng.random() < 0.5
    r0, r1 = (m0 - axis * EAVE_OUT, m1 + axis * EAVE_OUT) if gabled else (m0 + axis * half * 0.98, m1 - axis * half * 0.98)
    c = [up(edge[j], low) for j in i]
    slopes = [np.array([c[1], c[2], up(r1, top), up(r0, top)]), np.array([c[3], c[0], up(r0, top), up(r1, top)])]
    if not gabled:
        return eave, slopes + [np.array([c[0], c[1], up(r0, top)]), np.array([c[2], c[3], up(r1, top)])], [], None
    ends = [np.array([up(ring[i[0]], eave), up(ring[i[1]], eave), up(m0, top - 0.02)]), np.array([up(ring[i[2]], eave), up(ring[i[3]], eave), up(m1, top - 0.02)])]
    return eave, slopes, ends, None


# ------------------------------------------------------------------ a whole tile

ROOF, INFILL, UNIT = 1, 2, 3  # pipeline/open_air_roofs.py's mesh parts: roof planes; walls above an eave and every mid wall; rooftop units
STEEPLE = 0.6  # a lidar roof rising more than this share of the house's width is a tree over a shed: drawn flat (29 of them)
UNIT_RGB = (146, 147, 146)  # air handlers are grey steel; the aerial's shadow made them the darkest thing on a roof
MID_FOOT_M = 3.0  # a building's walls start this far under its base where the ground is not known
STRETCH_M = 1.0
FOOT_M, DEEPEST_M = 0.3, 16.0  # else this far under the lowest ground along them, and never farther down than DEEPEST_M
SURE_ROOF = 0.85  # below this share of agreeing lidar points a "flat" East Bay roof is a pitched one it could not fit
# The aerial photo's haze leaves every roof near one blue-grey (median (108, 108, 113), the middle half of them
# within 12 of it at s 33000 to 36000): the spread is stretched about the median, which is drawn neutral.
HAZE, CONTRAST, HUE, MIDDLE = np.array([108.0, 108.0, 113.0]), 1.7, 0.8, np.array([110.0, 108.0, 105.0])


def roof_paint(rgb: np.ndarray) -> np.ndarray:
    off = np.asarray(rgb, float) - HAZE
    light = off.mean(-1, keepdims=True)
    return np.clip(MIDDLE + CONTRAST * light + HUE * (off - light), 35, 215)


def wall_rings(tris: np.ndarray) -> list[np.ndarray]:
    """A mid building's outlines out of its walls: two triangles a wall, in ring order, the outside on the right."""
    walls = []
    for c0, c1, c2 in tris[::2]:
        far = max((c1[:2], c2[:2]), key=lambda c: float(np.hypot(*(c - c0[:2]))))
        walls.append((c0[:2], far))
    rings, start = [], 0
    for k, (_, q) in enumerate(walls):
        if np.hypot(*(q - walls[start][0])) < 0.02:
            rings.append(np.array([p for p, _ in walls[start:k + 1]]))
            start = k + 1
    assert start == len(walls), "a mid building's walls close"
    return rings


def foot_of(bl: dict, ring: np.ndarray) -> float:
    """Where a building's walls have to start so that no daylight shows under them on a slope."""
    low, base = lowest_ground(ring), bl["base"]
    if low is None:
        return base - MID_FOOT_M
    return max(low - FOOT_M, base - DEEPEST_M) if low < base - 0.05 else base


def alike(row: dict, kind: str, centre: np.ndarray, worn: list, own: dict | None) -> int:
    """The draw (looks' twist) that keeps a building from coming out as one already standing near it."""
    close = [w for w in worn if np.hypot(*(w[0] - centre)) < TWIN_M]
    for twist in range(4):
        paint, look, _ = looks(row, kind, twist, own)
        if not any(np.abs(np.subtract(paint, p)).max() < SAME_PAINT or v % 24 == look % 24 for _, p, v in close[-6:]):
            break
    worn.append((centre, paint, look))
    return twist


def corrected(bl: dict, ring: np.ndarray, tris: np.ndarray, mine: np.ndarray, part: np.ndarray) -> dict:
    """The building without the heights of the trees over it (house_heights.py); its triangles are moved to fit."""
    roof, units = mine[part[mine] == ROOF], mine[part[mine] == UNIT]
    if len(ring) != len(bl["outline"]):  # straightened: the plan's number of the street wall means nothing now
        bl = {**bl, "front": None}
    eave = heights.shed_eave(bl, ring)
    if eave < bl["eave"]:
        tris[mine, :, 2] = eave
        return {**bl, "eave": eave, "top": eave, "roof": "flat", "storeys": 1}
    uppers, tris[roof] = heights.low_towers(bl, ring, tris[roof])
    slopes = bl["roof"] != "flat"
    tris[units] = heights.low_units(tris[units], bl["top"] if slopes else bl["eave"], area(ring), slopes)
    return {**bl, "upper": uppers}


def is_shed(b: districts.Building, part_of: object) -> bool:
    """A small, low blank building that its district does not draw by name: a shed or a garage, so it gets a door.
    Tanks and the narrow towers kind_of also calls blank are left plain."""
    named = {**getattr(part_of, "SEEN", {}), **getattr(part_of, "KINDS", {})}
    return (b.kind == "blank" and b.row["id"] not in named and not is_round(b.ring) and abs(area(b.ring)) <= details.SHED_M2
            and b.eave - b.base <= details.SHED_HIGH_M)


def on_the_roof(b: districts.Building, close: bool, part_of: object, roof: np.ndarray, around: np.ndarray) -> None:
    """What is added once the walls stand: a chimney, the district's own parts, plant on a large flat roof."""
    if not b.flat and b.kind in ("house", "row") and b.site.d_track < details.EDGE_M and b.seed % 3 == 0:
        details.chimney(b.out, b.ring, b.eave, roof, b.seed, PLAIN)
    if close and not b.flat and b.kind in ("house", "row"):
        details.vents(b.out, b.ring, roof, b.seed, PLAIN, inside)
    if close and b.kind == "house":
        details.back_stairs(b, PLAIN)
    if close and is_shed(b, part_of):
        details.shed_door(b, PLAIN)
    if close and b.kind != "box" and hasattr(part_of, "extras"):
        part_of.extras(b)
    size, bare = area(b.ring), not b.row.get("units") and not b.row.get("upper")
    if b.flat and b.kind in ("shop", "works", "office", "glass", "flats") and size > PLANT_M2 and (bare or size > details.HALL_M2):
        details.plant(b.out, b.ring, b.eave, b.kind == "works", b.seed, PLAIN, LOUVRES, inside)
    if close and b.flat and b.kind not in ("box", "canopy") and size > 30:
        details.roof_gear(b.out, b.ring, b.eave, b.seed, PLAIN, LOUVRES, details.under_the_sky(around, b.ring, b.eave, inside))


def outlines(buildings: list[dict], near: list[bool], mine: list[np.ndarray], tris: np.ndarray, part: np.ndarray) -> list[list[np.ndarray]]:
    """Each building's outline and its courtyards'. Far off the plan has none, so they are read from its walls."""
    return [[outline(bl), *(np.array(r, float) for r in bl["holes"])] if near[i] else wall_rings(tris[mine[i][part[mine[i]] == INFILL]])
            for i, bl in enumerate(buildings)]


def triangles_of(owner: np.ndarray, count: int) -> list[np.ndarray]:
    """The numbers of each building's triangles."""
    order = np.argsort(owner, kind="stable")
    first = np.searchsorted(owner[order], np.arange(count + 1))
    return [order[first[i]:first[i + 1]] for i in range(count)]


def made_roof(made: tuple, boarded: bool) -> tuple[float, list, list, float]:
    """(eave, roof triangles, eaves boards, ridge) of a roof made up by pitched()."""
    eave, slopes, _, top = made
    faces = [(f[0], f[k], f[k + 1]) for f in slopes for k in range(1, len(f) - 1)]
    faces += [tuple(top[list(t)]) for t in ears(top[:, :2])] if top is not None else []
    boards = [[f[0] - BOARD, f[1] - BOARD, f[1], f[0]] for f in slopes] if boarded else []
    return eave, faces, boards, max(f[:, 2].max() for f in slopes)


def top_of(i: int, bl: dict, rings: list, eave: float, base: float, rows: bool, house: bool, boarded: bool,
           tris: np.ndarray, planes: np.ndarray, risers: np.ndarray, around: Around) -> tuple[bool, bool, float, list, list, list, float]:
    """What stands on building i's walls: (made up here?, flat?, eave, added roof triangles, eaves boards, painted
    triangles above the eave, ridge). A roof the lidar got wrong is laid flat, in place (the tile's own copy)."""
    ring, near = rings[0], bl["band"] == "near"
    flat = not near or bl["roof"] == "flat"
    if not flat and (heights.torn(bl, ring) or (len(planes) and tris[planes][:, :, 2].max() - eave > STEEPLE * area(ring) ** 0.5)):
        flat, tris[planes, :, 2], tris[risers, :, 2] = True, eave, eave
    unsure = not rows and (not near or (flat and bl["agree"] < SURE_ROOF and not bl["upper"]))
    made = pitched(ring, eave, base, i) if unsure and len(rings) == 1 and house else None
    if made:
        eave, faces, boards, ridge = made_roof(made, boarded)
        return True, False, eave, faces, boards, made[2], ridge
    if near and len(ring) != len(bl["outline"]):  # straightened, so the plan's roof no longer fits
        return True, True, eave, [np.column_stack([ring[list(t)], np.full(3, eave)]) for t in ears(ring)], [], [], eave
    faces, boards = [], []
    if not flat:
        open_ = np.array([around.hidden(i, p, q) < eave - 1.0 for p, q in zip(ring, np.roll(ring, -1, axis=0))])
        faces, boards = details.eaves(tris[planes].astype(float), ring, open_)
    # the lidar roofs' gable ends, and on a flat roof the walls of a half storey set back on it
    ends = [tri for tri in tris[risers] if np.ptp(tri[:, 2]) > 0.05] if near else []
    return False, flat, eave, faces, boards, ends, bl["top"]


@functools.cache
def uses() -> dict[str, str]:
    """What the untagged buildings are used for (pipeline/building_uses.py)."""
    return json.loads(Path(__file__).resolve().with_name("building_uses.json").read_text())


def with_use(bl: dict) -> dict:
    use = uses().get(bl["id"])
    if use == "canopy":
        return {**bl, "use": use, "face": use}
    return {**bl, "use": use, **({"works": False} if use == "office" else {use: True})} if use else bl


def tile(buildings: list[dict], tris: np.ndarray, part: np.ndarray, owner: np.ndarray, rgb: np.ndarray, rows: bool, fine_m: float, part_of: object = None) -> tuple[Quads, np.ndarray, np.ndarray]:
    """(walls, roof triangles, their sRGB) of a tile's buildings: all but the garages' and terminals' fronts
    (build_open_air.walls). Buildings out of the row-house city whose roof the lidar did not
    resolve get a pitched one in the aerial's colour. part_of: the tile's district (house_districts.district)."""
    out, keep, tris, rgb = Quads(), part != INFILL, tucked(tris, part), rgb.copy()
    new_tris, new_rgb, worn = [], [], []
    mine, buildings = triangles_of(owner, len(buildings)), [with_use(bl) for bl in buildings]
    near = [bl["band"] == "near" for bl in buildings]
    rings = outlines(buildings, near, mine, tris, part)
    around = Around(rings, [bl["eave"] if n else bl["top"] for bl, n in zip(buildings, near)])
    paints = getattr(part_of, "PAINTS", None)
    for i, bl in enumerate(buildings):
        if bl.get("face") in ("deck", "glass") or not rings[i]:
            continue
        if near[i]:
            bl = corrected(bl, rings[i][0], tris, mine[i], part)
            stands = heights.on_ground(bl, ground_under(rings[i][0]))
            tris[mine[i], :, 2] += stands["eave"] - bl["eave"]
            bl = stands
        ring, site = rings[i][0], Site(around, i, rings[i][0], bl["d_track"], fine_m)
        base, eave = bl["base"], bl["eave"] if near[i] else bl["top"]
        kind, foot = kind_in(part_of, bl, ring, eave - base, rows), foot_of(bl, ring)
        if not near[i] and base - foot < STRETCH_M:  # far off its ground storey is drawn a little taller instead
            base = foot
        twist = alike(bl, kind, ring.mean(0), worn, paints) if near[i] else 0
        paint, _, finish = looks(bl, kind, twist, paints)
        planes, risers = mine[i][part[mine[i]] == ROOF], mine[i][part[mine[i]] == INFILL]
        made, flat, eave, faces, boards, ends, ridge = top_of(i, bl, rings[i], eave, base, rows, kind == "house", site.d_track < details.EDGE_M, tris, planes, risers, around)
        if made:
            keep[mine[i]] = False
        new_tris += faces
        new_rgb += [bl["roof_rgb"]] * len(faces)
        since = len(out.co)
        building(out, ring, base, eave, foot, bl, rows, flat, site, twist, part_of)
        rgb[mine[i][part[mine[i]] == UNIT]] = UNIT_RGB if area(ring) > heights.HOUSE_M2 else np.multiply(paint, 0.9)  # on a house, a storey built on
        if kind == "box":
            rgb[planes] = np.multiply(paint, 0.8)
        for hole in rings[i][1:]:  # a courtyard: plain, and the front is counted along the outline
            building(out, hole, base, eave, foot, {**bl, "works": True, "front": None}, rows, flat, site, twist, part_of)
        for board in boards:
            out.add(board, PLAIN, TRIM if seed_of(bl) % 3 else paint)
        for end in ends:
            out.add(end, gable_uv(end, eave, finish), paint)
        for upper in bl["upper"] if near[i] else []:  # a tower on its podium
            building(out, np.array(upper["outline"], float), upper["base"], upper["eave"], upper["base"],
                     {**bl, **upper, "front": None, "shop": False, "raised": True, "on": "office" if kind == "shop" else kind}, rows, True, site, twist, part_of)
        standing = districts.Building(out, bl, ring, base, eave, max(ridge, eave), flat, kind, finish, paint, seed_of(bl), site, since)
        roof = np.array(faces, float).reshape(-1, 3, 3) if made else np.concatenate([tris[planes].astype(float), np.array(faces, float).reshape(-1, 3, 3)])
        on_the_roof(standing, near[i] and site.d_track < fine_m, part_of, roof, tris)
    roofs = np.concatenate([tris[keep], np.array(new_tris, float).reshape(-1, 3, 3)])
    return out, roofs, roof_paint(np.concatenate([rgb[keep], np.array(new_rgb, float).reshape(-1, 3)]))


def tucked(tris: np.ndarray, part: np.ndarray) -> np.ndarray:
    """The roofs with the walls of what stands on them (dormers, plant rooms) UNIT_IN_M in from their own lids. The lidar's boxes are cut
    off at the building's outline, so on a gabled house such a wall lay in the gable's own plane and the two flickered."""
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]).astype(float)
    size = np.linalg.norm(n, axis=1)
    wall = (part == UNIT) & (size > 1e-6) & (np.abs(n[:, 2]) < 0.1 * size)
    out = tris.copy()
    out[wall] -= (n[wall] / size[wall, None] * UNIT_IN_M)[:, None].astype(tris.dtype)
    return out


def gable_uv(tri: np.ndarray, eave: float, finish: str) -> list[tuple[float, float]]:
    """The blank wall's finish on a triangle above the eave, its boards as wide as those below."""
    x = np.hypot(*(tri[:, :2] - tri[0, :2]).T)
    z = tri[:, 2] - min(eave, tri[:, 2].min())
    z = z * min(1.0, 2.3 / max(z.max(), 1e-6)) + 0.6  # over the dirt at the foot of the cell
    (a, lo), (c, _), (_, hi), _ = cell_uv("tower", BLANK[finish])
    return [(a + (c - a) * min(u / LOT_M, 1.0), lo + (hi - lo) * v / CELL_H_M) for u, v in zip(x, z)]


def roof_uv(tris: np.ndarray) -> np.ndarray:
    """Where the roofing picture (pipeline/roof_grain.py) lies on each roof triangle: its courses run level across a
    slope and true to size; on a flat roof it is ROLL times larger, so the courses become laps of roll roofing."""
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    n = n / np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
    lean = np.hypot(n[:, 0], n[:, 1])
    flat = lean < 0.08
    level = np.where(flat[:, None], (0.9563, 0.2924), np.column_stack([-n[:, 1], n[:, 0]]) / np.maximum(lean, 1e-9)[:, None])  # 17 degrees off east for the flat ones
    level = np.column_stack([level, np.zeros(len(level))])
    up = np.cross(n, level)
    at = tris - np.floor(tris.min((0, 1)) / GRAIN_M) * GRAIN_M if len(tris) else tris  # one origin, or the picture jumps between two triangles of a roof
    uv = np.stack([np.einsum("ijk,ik->ij", at, level), np.einsum("ijk,ik->ij", at, up)], 2)
    return uv / (GRAIN_M * np.where(flat, ROLL, 1.0))[:, None, None]


def check() -> None:
    box = np.array([[0, 0], [9, 0], [9, 8], [0, 8]], float)
    assert kind_in(None, {"id": "w1", "on": "office"}, box, 3.0, False) == "office" and kind_in(None, {"id": "w1"}, box, 3.0, False) == "house"
    box = lambda w, d, x=0.0: np.array([[x, 0], [x + w, 0], [x + w, d], [x, d]], float)  # noqa: E731
    normal = lambda q: np.cross(q[1] - q[0], q[2] - q[0])  # noqa: E731
    row = {"id": "w1234567", "type": "yes", "front": 0, "storeys": 2}
    site = lambda ring: Site(Around([[ring]], [0.0]), 0, ring, 200.0, 330.0)  # noqa: E731
    out = Quads()
    building(out, box(30.4, 12), 0.0, 6.4, -1.0, row, True, True, site(box(30.4, 12)))
    paints = {tuple(np.round(c)) for q, c in zip(out.co, out.rgb) if np.allclose(q[:, 1], 0) and q[:, 2].min() == 0}
    assert len(paints) >= 3, f"a 30 m front is four houses, each in its own paint: {paints}"
    for q in out.co:
        centre = q.mean(0)
        if abs(normal(q)[2]) < 1e-6 and abs(centre[1]) < 0.01 and abs(normal(q)[0]) < 1e-6 and centre[2] < 6.4:  # over the eave a parapet has a back too
            assert normal(q)[1] < 0, "a front faces the street"
    store = Quads()
    building(store, box(60, 40), 0.0, 6.0, 0.0, {**row, "shop": True}, False, True, site(box(60, 40)))
    house = [cell_uv("side_stucco", k) for k in range(len(CELLS["side_stucco"]))]
    assert store.co and not any(np.allclose(uv, h) for uv in store.uv if len(uv) == 4 for h in house), "a large store has no house windows in its sides"
    assert kind_of({**row, "type": "school"}, box(40, 18), 6.4, False) == "office" and kind_of({**row, "type": "church"}, box(30, 18), 8.0, False) == "house"
    roof = Quads()
    building(roof, box(40, 12), 0.0, 4.5, 0.0, {**row, "use": "canopy"}, False, True, site(box(40, 12)))
    assert min(q[:, 2].min() for q in map(np.array, roof.co)) == 0 and not any(np.ptp(q[:, 2]) > 1 and np.ptp(q[:, :2], 0).max() > 1 for q in map(np.array, roof.co)), "a canopy has posts and no walls"
    assert kind_of({**row, "type": "apartments"}, box(40, 18), 12.5, True) == "flats"
    court = np.array([(0, 0), (30, 0), (30, 30), (20, 30), (20, 10), (10, 10), (10, 30), (0, 30)], float)
    assert [kind_of({**row, "type": "yes"}, r, z, False) for r, z in ((box(30, 30), 5.0), (box(30, 30), 8.0), (box(60, 14), 5.0), (court, 5.0))] == ["works", "flats", "flats", "flats"] and kind_of({**row, "type": "yes", "id": "r7"}, box(30, 30), 5.0, False) == "flats", "only a deep, low, filled block is a hall"
    drum = lambda n: 8 * np.array([(np.cos(t), np.sin(t)) for t in np.arange(n) * 2 * np.pi / n])  # noqa: E731
    assert kind_of({**row, "works": True}, drum(17), 5.6, False) == "blank" and not is_round(drum(8)) and not is_round(box(9, 9)), "a tank has no doors, a house with eight sides does"
    assert kind_of(row, box(40, 40), 56.0, False) in ("glass", "office") and kind_of({**row, "works": True}, box(60, 40), 17.9, False) == "office"
    assert kind_of({**row, "id": "l100_200_3", "works": True}, box(12, 2.5), 2.6, False) == "box"
    assert all(max(c) - min(c) <= (MOST_HUE + 0.01) * max(c) for c in (pick(((1, (166, 112, 90)),), np.random.default_rng(k)) for k in range(9)))
    assert kind_of(row, box(11, 13), 3.2, False) == "house" and kind_of(row, box(30.4, 12), 6.4, True) == "row"
    ell = np.array([[0, 0], [14, 0], [14, 7], [8, 7], [8, 13], [0, 13]], float)
    for ring in (box(9, 13), box(13, 9), ell):
        for seed in range(6):
            eave, slopes, ends, top = pitched(ring, 4.5, 0.0, seed)
            assert all(normal(q)[2] > 0 for q in slopes), "a roof's slopes face up"
            assert all(abs(normal(q)[2]) < 1e-6 for q in ends) and 2.3 <= eave < 4.5
    assert pitched(box(40, 30), 9.0, 0.0, 1) is None, "no pitched roof on a hall"
    yoke = np.array([[0, 0], [18, 0], [18, 14], [12, 14], [12, 6], [6, 6], [6, 14], [0, 14]], float)
    up = np.array(made_roof(pitched(yoke, 4.5, 0.0, 1), False)[1])
    assert (np.cross(up[:, 1] - up[:, 0], up[:, 2] - up[:, 0])[:, 2] > 0).all(), "every part of a made roof faces up"

    def mid(i: int, ring: np.ndarray) -> tuple:
        wall = [t for p, q in zip(ring, np.roll(ring, -1, axis=0)) for t in (((*p, -3), (*q, -3), (*q, 4)), ((*p, -3), (*q, 4), (*p, 4)))]
        lid = [[(*ring[k], 4) for k in t] for t in ((0, 1, 2), (0, 2, 3))]
        return {"id": f"w{7 + i}", "band": "mid", "base": 0.0, "top": 4.0, "storeys": 1, "face": "windows", "d_track": 400.0, "roof_rgb": (108, 108, 113)}, lid + wall

    def given(*rings: np.ndarray) -> tuple:
        made = [mid(i, r) for i, r in enumerate(rings)]
        return [m[0] for m in made], np.array([t for m in made for t in m[1]], float), np.array(([ROOF] * 2 + [INFILL] * 8) * len(made)), np.repeat(np.arange(len(made)), 10), np.full((10 * len(made), 3), 108.0)

    one = given(box(9, 12))
    assert np.allclose(wall_rings(one[1][2:])[0], box(9, 12))
    _, roofs, colours = tile(*one, False, 330.0)
    assert np.ptp(roofs[:, :, 2]) > 1 and len(roofs) == len(colours), "an East Bay house out of reach of the near lidar gets a pitched roof"
    uv = roof_uv(roofs)
    size = lambda t: np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)  # noqa: E731
    assert np.allclose(size(np.dstack([uv * GRAIN_M, np.zeros(uv.shape[:2])])), size(roofs), rtol=0.03), "the roofing picture keeps its size on a slope"
    assert np.allclose(tile(*one, True, 330.0)[1], one[1][:2]), "San Francisco's stay flat"
    halves = roof_uv(np.array([[[1, 1, 5], [10, 1, 5], [10, 10, 5]], [[10, 10, 5], [1, 10, 5], [1, 1, 5]]], float))
    assert np.allclose(halves[0, 2], halves[1, 0]), "the roofing picture runs on across a roof's triangles"
    alone = len(tile(*one, True, 330.0)[0].co)
    assert len(tile(*given(box(9, 12), box(9, 12, 9.0)), True, 330.0)[0].co) < 2 * alone, "two houses wall to wall draw no wall between them"
    yard = {"id": "w8", "band": "near", "base": 0.0, "eave": 7.0, "top": 7.0, "storeys": 2, "type": "yes", "front": 4, "roof": "flat", "agree": 1.0, "upper": [], "roof_rgb": (108, 108, 113),
            "d_track": 90.0, "outline": [(0, 0), (30, 0), (30, 30), (20, 30), (10, 30), (0, 30)], "holes": [[(10, 10), (10, 20), (20, 20), (20, 10)]]}
    assert len(tile([yard], np.zeros((0, 3, 3)), np.zeros(0, int), np.zeros(0, int), np.zeros((0, 3)), False, 330.0)[0].co) > 10, "a front past the courtyard's corners"
    face = lambda raised=False, front=True: Face("house", "stucco", 1, front, raised, details.FAR, False)  # noqa: E731
    assert cell_for(face(), 0, True, 7.6, 1, 0, 0)[0] == "house_ground_stucco" and cell_for(face(), 1, True, 7.6, 1, 0, 0)[0] == "house_upper_stucco"
    assert cell_for(face(), 0, True, 3.0, 1, 0, 0)[0] == "short", "a short wall has a window too, at its true size"
    assert cell_for(face(), 0, True, 7.6, 1, 0, 0, True)[0] == "tower", "and one that faces a neighbour's has none"
    assert cell_for(face(), 0, True, 1.4, 1, 0, 0)[0] == "short" and cell_for(face(), 0, True, 1.0, 1, 0, 0)[0] == "tower", "a bay's side has a light, a mere step none"
    pair, half = Around([[box(6, 16)], [box(5, 8, 7.0)]], [6.0, 6.0]), Quads()  # the neighbour stands a metre off the lower half of the side wall
    close = Site(pair, 0, box(6, 16), 100.0, 330.0)
    close.d_track = 100.0
    building(half, box(6, 16), 0.0, 6.0, 0.0, row, False, True, close)
    v0, v1 = sorted(v for _, v in cell_uv("tower", 2)[1:3])
    side = [(q[:, 1].mean(), all(v0 - 0.01 < v < v1 + 0.01 for _, v in uv)) for q, uv in zip(half.co, half.uv) if np.allclose(q[:, 0], 6) and np.ptp(q[:, 2]) > 2]
    assert any(y > 8 and not p for y, p in side) and all(p for y, p in side if y < 7), "only the part of a wall that a neighbour stands before is blank"
    ring3 = np.column_stack([box(2, 3), np.full(4, 5.0)])
    dormer = np.array([[p, q, q + (0, 0, 2)] for p, q in zip(ring3, np.roll(ring3, -1, axis=0))] + [ring3[:3] + (0, 0, 2)], float)
    put = tucked(dormer, np.full(5, UNIT))
    assert np.allclose(put[4], dormer[4]) and np.allclose([np.ptp(put[[1, 3], :, 0]), np.ptp(put[[0, 2], :, 1])], np.ptp(ring3, axis=0)[:2] - 2 * UNIT_IN_M), "a dormer's walls stand in from its lid"
    print("house_fronts: ok")


if __name__ == "__main__":
    check()
