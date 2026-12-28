"""The ways up and down at 12th St Oakland and 19th St Oakland, and what stands round them on the island:
stairs, escalators, the wells to the lower platform, the open balconies of the concourse, the concourse
itself, benches, columns, map cases and elevators. The signs are in oakland_signs.py.

blender/build_station_red_oakland.py builds the rest of both stations and calls build() here. The two
stations were built to one design, so they share every shape; CLIMBS holds what stands where in each.

How a station works. The concourse is on top, our platform (an island) under it and the southbound
platform under that. Along the island stand "banks": two lanes side by side between brick walls, the lane on
our train's side ("near") and the one on the far track's side ("far").
  near lane   a long escalator from the lower platform straight up to the concourse. It comes up through a
              well in our platform, with a railing round it.
  far lane    a stair, or a short escalator, from our platform to the concourse.
  bank kind "down" has a stair and an escalator that only joins the two platforms.
At the ends and in the middle are zigzag stairs: up and back over a half landing, and the same again down.

A place in a bank is given as x: metres from the front of its walls (w), the way it climbs (d, +1 toward larger s).
The rest is the station frame: s along the track, l metres left of our track, u metres above the rail.

Sources:
  [FILM]   the Tunnel Vision film, Dublin to Antioch, 2023 (data/film; times 2544 to 2572 s and 2650 to 2673 s). It
           passes both islands on the far track. Distances were measured from one frame to the next and set by the
           door marks, which are 10.67 m apart (a car and its coupler). The real platforms are 213 m and the model's
           are 237 m ([OSM], which counts the end rooms), so places are stretched to fit; sizes are not.
  [CABCAM] BART's Cab Cam of 2025, Red Line both ways (data/cabcam/red and red_south).
  [MAP]    the 511.org station maps of 12th St and 19th St: which climbs there are and what they join.
  [COMMONS] Wikimedia Commons photos of both stations, 2017 to 2025 (the categories of the two station names).
  [SRC]    the building and escalator codes named in station_concourse.py.
  [GUESS]  nothing shows it.

Self-check, no Blender needed: python3 blender/oakland_climbs.py
"""
from __future__ import annotations

from typing import NamedTuple

import station_concourse as C
import station_fittings as F
import station_doors as Doors
import station_kit as K

PLAT, CEIL, BEAM_BOTTOM = 1.07, 4.70, 4.40  # our platform, its ceiling slats and the underside of their beams
C2_L, C2_U = -3.07, -5.5  # how far the lower level's track and floor are from ours (see the builder)
# One brick with its joint: 8 in long, three courses to 8 in. [COMMONS] "Platform stairs at 12th Street, April 2021": the pier at the stair's foot
# shows bricks 2.8 times as long as a course on its front and 1.3 times on its side, so 3.1 times once both are turned to face the camera
BRICK = (8 * 0.0254, 8 / 3 * 0.0254)
BRICK_GRID = (8, 24)  # bricks along and up in the picture (proc_red_oakland)
BRICK_TILE = (BRICK_GRID[0] * BRICK[0], BRICK_GRID[1] * BRICK[1])
LOWER, LOWER_CEIL, LOWER_BEAM = PLAT + C2_U, CEIL + C2_U, BEAM_BOTTOM + C2_U

HALF_RISERS = 13  # [COMMONS] counted to the half landing in the zigzag stairs' photos, at both stations
FLOOR_U = PLAT + 2 * HALF_RISERS * F.RISER  # the concourse floor: 4.6 m over our platform
HALL_U = FLOOR_U + 3.0  # [GUESS] the concourse's ceiling at 12th St
LOW_HALL_U = FLOOR_U + 2.3  # 19th St's: the street falls toward 20th St, and 3.0 m left 0.34 m of ground over the roof (station_ground.SLAB_M asks 1.0)
HALL_HEADROOM = 2.05  # under the concourse's beams; ADA 307.4 asks 80 in, 2.03 m
HALL_PITCH = 4.6 / 3  # [COMMONS] from one beam of the concourse to the next: "Mezzanine of 19th Street", January 2020, against its columns
HALL_L = 0.4  # [GUESS] its brick walls stand this far outside the two tracks' middles
VOID_L = 2.35  # [COMMONS] the balconies' edges, just inside the platform's edge beams

HALF, WALL, LANE = 1.70, 0.20, 1.40  # [FILM] half a bank's width, its walls, a lane
PARAPET = 1.05  # [COMMONS] the brick parapets, over the floor or the steps
WELL_X = -6.4  # [FILM][CABCAM] where the railing round a well begins
UNDER_X = -7.1  # its opening in the lower ceiling starts here, for headroom over the steps [SRC]; the front wall leans up to WELL_X
CROSS_X = 0.35  # [FILM] the long escalator's steps come through our platform's floor here
STAIR_X, SHORT_X = 0.6, -1.0  # [FILM] the foot of a bank's stair and of its short escalator
HOLE_X = (2.3, 9.3)  # the opening over a bank: 2.1 m of headroom at its near edge [SRC], past the top step at its far one
CLOSED_X = 12.7  # [FILM] the brick wall with steel doors that closes a bank's tall end
ESC_TOP_X = 1.2  # [COMMONS] a "down" bank's escalator starts here, beside the stair's foot
ZIG_FOOT, ZIG_TURN, ZIG_END = 0.45, 0.45 + HALF_RISERS * F.TREAD, 6.2  # [COMMONS][FILM] first step, half landing, end wall
LINTEL = 0.45  # [COMMONS] six courses of brick
DOWN_RISERS = 31  # 16 and 15 to the lower platform, 0.177 m each
DOWN_TURN = 16 * F.TREAD
COLLAR = 0.22  # how thick the concourse floor's edge beams are drawn
KERB = 0.02  # they stand this much over the floor's tiles; level with them the two flicker
SIGN_X = -1.3  # [FILM] the green sign hangs just before a climb's foot
CASE = (0.91, 1.40)  # a map case's picture, width and height
CASE_PX = (1280, 640, 448, 416)  # cases.jpg (proc_red_oakland): its size, the map's width, each poster's width


class Bank(NamedTuple):
    name: str
    kind: str  # the far lane: "stair", "short" (escalator), or "down" (a stair, with the near lane's escalator going down)
    w: float  # s of the front of its walls
    d: int
    exit: str
    maps: bool = False  # [FILM][CABCAM] map cases on both its walls


class Zigzag(NamedTuple):
    name: str
    w: float
    d: int
    exit: str


class Bench(NamedTuple):
    """Brick seats round a column or a pier in the island's middle."""
    s0: float
    s1: float
    pier: tuple  # the column's size along and across the track
    back: bool = False  # a raised back along the middle
    cases: bool = False  # map cases on the pier


class Climbs(NamedTuple):
    banks: tuple
    zigzags: tuple
    voids: tuple  # (s0, s1): where the ceiling is open to the concourse from balcony to balcony
    benches: tuple
    names: tuple  # s of the hanging station name signs
    boards: tuple  # s of the red arrival boards
    lift_high: bool  # [FILM] 19th St: an elevator, a steel cabinet and a steel door at the high-s end; 12th St has wide steel doors
    hall_u: float = HALL_U


COLUMN, PIER = (0.9, 0.9), (1.6, 1.2)
CLIMBS = {
    "12th": Climbs(
        (Bank("A", "stair", 22128.4, -1, "12th St"), Bank("B", "short", 22151.3, -1, "12th St"),
         Bank("C", "short", 22195.2, 1, "13th St", maps=True), Bank("D", "down", 22244.8, -1, "13th St"),
         Bank("E", "short", 22265.9, 1, "14th St"), Bank("F", "stair", 22289.5, 1, "14th St")),
        (Zigzag("Z1", 22108.3, -1, "12th St"), Zigzag("Z2", 22214.9, 1, "13th St"), Zigzag("Z3", 22310.6, 1, "14th St")),
        ((22167.6, 22197.5), (22249.3, 22268.2)),
        (Bench(22168.0, 22177.5, COLUMN, back=True), Bench(22183.4, 22186.5, COLUMN), Bench(22253.8, 22258.5, PIER, cases=True)),
        (22136.0, 22159.0, 22227.7, 22247.2, 22281.0), (22112.0, 22210.0, 22305.4), False),
    "19th": Climbs(
        (Bank("A", "stair", 22711.3, -1, "19th St"), Bank("B", "short", 22733.4, -1, "19th St", maps=True),
         Bank("C", "down", 22753.7, 1, "19th St"), Bank("D", "short", 22802.5, -1, "19th St"),
         Bank("E", "short", 22849.5, 1, "20th St"), Bank("F", "stair", 22872.5, 1, "20th St")),
        (Zigzag("Z1", 22691.0, -1, "19th St"), Zigzag("Z2", 22783.2, -1, "19th St"), Zigzag("Z3", 22892.3, 1, "20th St")),
        ((22731.1, 22756.0), (22800.2, 22822.4), (22842.9, 22851.8)),
        (Bench(22743.3, 22747.6, COLUMN), Bench(22814.0, 22817.7, COLUMN), Bench(22822.6, 22831.3, COLUMN, back=True),
         Bench(22837.2, 22841.8, PIER, cases=True)),
        (22719.0, 22786.5, 22824.8, 22864.2), (22694.6, 22770.0, 22888.4), True, LOW_HALL_U),
}


# ================================================================ plain numbers

def at(climb, x: float) -> float:
    """s of the place x in a bank or zigzag."""
    return climb.w + climb.d * x


def span(climb, a: float, b: float) -> tuple[float, float]:
    return tuple(sorted((at(climb, a), at(climb, b))))


def rider(b: Bank) -> Bank:
    """The frame of a bank's near escalator: the bank's own, or for a "down" bank one that climbs the other
    way and comes out of the floor beside the stair's foot."""
    return b if b.kind != "down" else b._replace(w=b.w + b.d * (ESC_TOP_X + CROSS_X), d=-b.d)


def lower_foot(b: Bank) -> float:
    """s of a bank's escalator's foot on the lower platform."""
    return at(rider(b), CROSS_X - (-C2_U / F.ESC_SLOPE + F.ESC_LANDING))


def holes(L: Climbs, c: float) -> list[tuple]:
    """Every opening in our ceiling: (s0, s1, l0, l1, the s of the end people walk out of, or None)."""
    out = [(s0, s1, VOID_L, 2 * c - VOID_L, None) for s0, s1 in L.voids]
    out += [(*span(b, *HOLE_X), c - HALF, c + HALF, at(b, HOLE_X[1])) for b in L.banks]
    return out + [(*span(z, 0.3, ZIG_END), c - HALF, c + HALF, at(z, 0.3)) for z in L.zigzags]


def edges(hs: list[tuple]) -> list[tuple]:
    """The sides of the openings, less what one shares with its neighbour: (s0, s1, l0, l1, outward, walk) with
    s0 == s1 for a side across the track; outward is +1 or -1; walk: people pass here, so no railing."""
    out = []
    for s0, s1, l0, l1, way in hs:
        out += [(s0, s1, l0, l0, -1, False), (s0, s1, l1, l1, 1, False)]
        for s, outward in ((s0, -1), (s1, 1)):
            shared = [(p, q) for a, b, p, q, _ in hs if abs((b if outward < 0 else a) - s) < 0.01]
            marks = [l0, *(v for p, q in shared for v in (max(p, l0), min(q, l1))), l1]
            walk = way is not None and abs(way - s) < 0.01
            out += [(s, s, p, q, outward, walk) for p, q in zip(marks[::2], marks[1::2]) if q - p > 0.01]
    return out


def cut_boxes(L: Climbs, c: float) -> list[tuple]:
    """What to take out of the sheets already modelled: our ceiling with the concourse floor over it, our
    platform's floor over each way down, and the lower platform's ceiling under it."""
    floor, under = (PLAT - 0.06, PLAT + 0.03), (LOWER_BEAM - 0.02, LOWER_CEIL + 0.2)
    out = [((s0, s1), (l0, l1), (BEAM_BOTTOM - 0.02, FLOOR_U + 0.1)) for s0, s1, l0, l1, _ in holes(L, c)]
    for b in L.banks:
        r = rider(b)
        out += [(span(r, WELL_X, well_end(b)), (c - HALF + WALL, c - WALL / 2), floor), (span(r, UNDER_X, -1.5), (c - HALF + WALL, c), under)]
    for z in L.zigzags:
        out += [(span(z, 0.28, ZIG_END), (c + WALL / 2, c + HALF - WALL), floor), (span(z, 1.5, 5.97), (c - HALF + WALL, c), under)]
    return out


def well_end(b: Bank) -> float:
    """x in rider(b) where the hole in our floor ends: where the truss has come up through it, or the top plate."""
    return CROSS_X if b.kind == "down" else 1.65


def recesses(L: Climbs) -> list[tuple]:
    """Where the lower platform's front wall opens to a climb: (s0, s1, None or the s range of the way
    through its back wall to a half landing)."""
    out = [(*span(rider(b), -13.8, -1.4), None) for b in L.banks] + [(*span(z, -3.0, 6.0), span(z, DOWN_TURN, 5.97)) for z in L.zigzags]
    return sorted(out, key=lambda r: r[0])


def lamp_reach(L: Climbs, c: float, s: float) -> float | None:
    """How far in from l 2.6 a ceiling lamp at s may reach: short of a bank's walls; None under an open ceiling."""
    if any(a - 0.3 < s < b + 0.3 for a, b in L.voids):
        return None
    stands = [span(b, 1.0, CLOSED_X) for b in L.banks] + [span(z, 0.0, ZIG_END) for z in L.zigzags]
    return c - HALF - 0.1 if any(a - 0.3 < s < b + 0.3 for a, b in stands) else c - 0.3


def obstacles(L: Climbs, c: float) -> list[tuple]:
    """Boxes (s0, s1, l0, l1) on our platform's floor that people walk round."""
    out = []
    for b in L.banks:
        near = (c - HALF, c - WALL / 2)
        if b.kind == "down":
            out += [(*span(b, 0.0, CLOSED_X), near[1], c + HALF), (*span(rider(b), WELL_X, CROSS_X + 1.2), *near)]
        else:
            out += [(*span(b, 0.0, CLOSED_X), c - HALF, c + HALF), (*span(b, WELL_X, 0.0), *near), (*span(b, -2.3, -1.5), c - 0.1, c + 0.5)]
    out += [(*span(z, 0.0, ZIG_END), c - HALF, c + HALF) for z in L.zigzags]
    return out + [(b.s0, b.s1, c - 0.75, c + 0.75) for b in L.benches]


def exits(L: Climbs, c: float) -> list[tuple]:
    """Where people leave our platform for the concourse: (s of the foot, l, direction, "stair" or "escalator")."""
    far = c + (HALF - WALL + WALL / 2) / 2
    out = [(at(b, SHORT_X if b.kind == "short" else STAIR_X), far, b.d, "escalator" if b.kind == "short" else "stair") for b in L.banks]
    return sorted(out + [(at(z, ZIG_FOOT), 2 * c - far, z.d, "stair") for z in L.zigzags])


# ================================================================ small pieces

def brick(st, M, name: str, climb, outline: list[tuple[float, float]], l: tuple[float, float], mat=None) -> None:
    """A wall l[0] to l[1] thick whose side is the (x, u) outline."""
    K.cross_prism(st, name, [(at(climb, x), u) for x, u in outline], l, mat or M.enclosure, tile=BRICK_TILE)


def guard(st, M, bars: bool, name: str, points: list[tuple[float, float]], u0: float, every: float = 0.13) -> None:
    """A railing through (s, l) points: dark bars at 12th St, glass under a steel rail at 19th St [COMMONS]."""
    if bars:
        F.well_fence(st, M.rail, name, points, u0=u0, bar_every=every)
        return
    for k, ((s0, l0), (s1, l1)) in enumerate(zip(points, points[1:])):
        (a, b), (p, q) = sorted((s0, s1)), sorted((l0, l1))
        K.box(st, f"{name}_glass_{k}", (a - 0.006, b + 0.006), (p - 0.006, q + 0.006), (u0 + 0.05, u0 + 1.02), M.rail, crisp=True)
        K.box(st, f"{name}_shoe_{k}", (a - 0.02, b + 0.02), (p - 0.02, q + 0.02), (u0, u0 + 0.06), M.steel)
    K.pipe(st, f"{name}_rail", [(st.x(s), l, u0 + 1.05) for s, l in points], 0.028, M.handrail)


def case_uv(n: int) -> tuple[float, float, float, float]:
    """The part of cases.jpg with the system map (0) or a tall poster (1, 2)."""
    wide, _, first, each = CASE_PX
    a = 0 if n == 0 else first + (n - 1) * each
    return (a + 0.5) / wide, 0.001, (a + (first if n == 0 else each) - 0.5) / wide, 0.999


def panel(st, M, name: str, s: float, l: float, u: float, facing: str, size: tuple[float, float], n: int) -> None:
    """A picture in a dark frame on a wall at (s, l), its top at u. facing: "s-", "s+", "l-" or "l+"."""
    (w, h), way = size, 1 if facing[1] == "+" else -1
    off, half = way * 0.05, w / 2
    back = lambda v: tuple(sorted((v, v + off)))  # noqa: E731
    along = facing[0] == "l"
    wide = lambda v: (v - half - 0.06, v + half + 0.06)  # noqa: E731
    K.box(st, f"{name}_frame", wide(s) if along else back(s), back(l) if along else wide(l), (u - h - 0.06, u + 0.06), M.trim)
    if along:  # someone facing -l has +s on the left
        K.picture(st, name, (st.x(s + way * half), l + off * 1.1, u), (-way * w, 0, 0), (0, 0, -h), M.cases, uv=case_uv(n))
    else:
        K.picture(st, name, (st.x(s + off * 1.1), l - way * half, u), (0, way * w, 0), (0, 0, -h), M.cases, uv=case_uv(n))


def lamp(st, C_mats, name: str, s: tuple[float, float], l: float, u: float, watts: float) -> None:
    """A strip lamp under a ceiling at u, and the same light for the bake."""
    K.box(st, name, s, (l - 0.1, l + 0.1), (u - 0.06, u - 0.01), C_mats["lamp"], crisp=True, drop="z+")
    K.bake_lamp(st, f"L_{name}", "AREA", (st.x(sum(s) / 2), l, u - 0.1), watts, (1.0, 0.96, 0.90), shape="RECTANGLE", size=s[1] - s[0], size_y=0.2)


# ================================================================ the concourse and the openings

def hall(st, M, plat: tuple[float, float], c: float, top: float) -> None:
    """The concourse over the whole platform, before the openings are cut: floor, brick walls, and the beams and
    lamps of its ceiling [COMMONS: both stations "from the paid area"]."""
    p0, p1 = plat
    l0, l1, mid = -HALL_L, 2 * c + HALL_L, (c, FLOOR_U + 1.5)
    K.sweep(st, "hall_floor", [(l0, FLOOR_U), (l1, FLOOR_U)], p0, p1, M.floor, mid, tile=(0.3, 0.6))
    K.sweep(st, "hall_ceiling", [(l0, top), (l1, top)], p0, p1, M.louvre, mid, tile=(1.2, 1.2))
    for k, l in enumerate((l0, l1)):
        K.sweep(st, f"hall_wall_{k}", [(l, FLOOR_U), (l, top)], p0, p1, M.enclosure, mid, tile=BRICK_TILE)
    for k, s in enumerate((p0, p1)):
        C.sheet(st, f"hall_end_{k}", [(s, l0, FLOOR_U), (s, l1, FLOOR_U), (s, l1, top), (s, l0, top)], ((p0 + p1) / 2, *mid), M.enclosure, BRICK_TILE)
    pitch, deep = HALL_PITCH, min(0.40, top - FLOOR_U - HALL_HEADROOM)
    n = int((p1 - p0 - 3.0) / pitch)
    K.sweep(st, "hall_girder", [(c - 0.45, top - deep - 0.01), (c + 0.45, top - deep - 0.01)], p0, p1, M.beam, mid, tile=(2.0, 2.0))
    K.array(K.box(st, "hall_beam", (p0 + 1.0, p0 + 1.35), (l0, l1), (top - deep, top), M.beam, drop="z+ y- y+"), n + 1, pitch)
    for k, l in enumerate((c - 2.6, c + 2.6)):
        K.array(K.box(st, f"hall_lamp_{k}", (p0 + 1.86, p0 + 2.02), (l - 1.2, l + 1.2), (top - 0.14, top - 0.06), M.lamp, crisp=True), n, pitch)
    for k in range(0, n, 6):  # under the beams, which would shade the rest
        K.bake_lamp(st, f"L_hall_{k}", "AREA", (st.x(p0 + 5.8 + k * pitch), c, top - deep - 0.05), 420.0, (1.0, 0.96, 0.90), shape="RECTANGLE", size=4.0, size_y=8.0)


def rims(st, M, L: Climbs, c: float, bars: bool) -> None:
    """Round every opening, the edge of the concourse floor down to our ceiling's beams, and the railing on it.
    Beams cross the wide openings [COMMONS: "12th Street station island platform from mezzanine"]."""
    u = (BEAM_BOTTOM - 0.02, FLOOR_U + KERB)
    for k, (s0, s1, l0, l1, out, walk) in enumerate(edges(holes(L, c))):
        across = s0 == s1
        s = tuple(sorted((s0, s0 + out * COLLAR))) if across else (s0, s1)
        l = (l0, l1) if across else tuple(sorted((l0, l0 + out * COLLAR)))
        K.long_box(st, f"rim_{k}", s, l, u, M.void, (2.0, 2.0))
        if walk:
            continue
        g = out * 0.08
        guard(st, M, bars, f"hall_rail_{k}", [(s0 + g, l0), (s0 + g, l1)] if across else [(s0, l0 + g), (s1, l0 + g)], FLOOR_U, every=0.2)
    for k, s in enumerate(void_beams(L)):
        K.box(st, f"void_beam_{k}", (s - 0.2, s + 0.2), (VOID_L, 2 * c - VOID_L), (BEAM_BOTTOM - 0.02, BEAM_BOTTOM + 0.8), M.beam, (1.0, 1.0))


def void_beams(L: Climbs) -> list[float]:
    """s of the beams across the wide openings: one over each climb's sign, and others about 9 m apart."""
    out = []
    for s0, s1 in L.voids:
        signs = [at(b, SIGN_X) for b in L.banks if s0 < at(b, SIGN_X) < s1]
        marks = [s0, *sorted(signs), s1]
        out += signs
        for a, b in zip(marks, marks[1:]):
            n = max(1, round((b - a) / 9.0))
            out += [a + (b - a) * k / n for k in range(1, n)]
    return sorted(out)


# ================================================================ a bank

def far_wall(kind: str) -> list[tuple[float, float]]:
    """The side of the wall along a bank's far lane, as (x, u): a parapet that climbs with the stair, or one that
    stands at the escalator's foot and then climbs just over its steps."""
    if kind == "short":
        bend, top, over = 0.6 + (PARAPET - 0.3) / F.ESC_SLOPE, 8.6, 0.3
    else:
        bend, top, over = STAIR_X, 9.1, PARAPET
    return [(0.0, PLAT), (0.0, PLAT + PARAPET), (bend, PLAT + PARAPET), (top, FLOOR_U + over), (top, CEIL), (CLOSED_X, CEIL), (CLOSED_X, PLAT)]


def near_wall() -> list[tuple[float, float]]:
    """The side of the wall along the long escalator: from the floor up, just over its steps [CABCAM]."""
    top = CROSS_X + (FLOOR_U - PLAT) / F.ESC_SLOPE
    return [(0.1, PLAT), (top, FLOOR_U + 0.25), (top, CEIL), (CLOSED_X, CEIL), (CLOSED_X, PLAT)]


def top_x(b: Bank, near: bool) -> float | None:
    """x of the last step of a bank's near or far lane; None where the near lane only goes down."""
    if near:
        return None if b.kind == "down" else CROSS_X + (FLOOR_U - PLAT) / F.ESC_SLOPE
    return SHORT_X + F.ESC_LANDING + (FLOOR_U - PLAT) / F.ESC_SLOPE if b.kind == "short" else STAIR_X + C.flights_run(2 * HALF_RISERS)


def top_floor(st, M, n: str, b: Bank, c: float, bars: bool) -> None:
    """The concourse floor from each lane's last step to the edge of the opening, and a railing where a lane only goes down."""
    for tag, near, l in (("near", True, (c - HALF, c)), ("far", False, (c, c + HALF))):
        x = top_x(b, near)
        if x is None:
            guard(st, M, bars, f"{n}_top_rail", [(at(b, HOLE_X[1]), l[0]), (at(b, HOLE_X[1]), l[1])], FLOOR_U, every=0.2)
        else:
            K.box(st, f"{n}_top_{tag}", span(b, x, HOLE_X[1]), l, (FLOOR_U - 0.30, FLOOR_U), M.floor, (0.3, 0.6))


def bank(st, M, C_mats, b: Bank, c: float, bars: bool, top: float) -> None:
    n, near, far = f"bank_{b.name}", (c - HALF + WALL, c - WALL / 2), (c + WALL / 2, c + HALF - WALL)
    stair = b.kind != "short"
    if stair:
        C.flights(st, M, f"{n}_stair", at(b, STAIR_X), b.d, far, PLAT, 2 * HALF_RISERS, cheek=M.enclosure)
    else:
        F.escalator(st, M, f"{n}_short", at(b, SHORT_X), b.d, far, FLOOR_U, glass=False)
    brick(st, M, f"{n}_far", b, far_wall(b.kind), (far[1], far[1] + WALL))
    brick(st, M, f"{n}_middle", b, far_wall(b.kind) if stair else near_wall(), (near[1], far[0]))
    r = rider(b)
    if b.kind == "down":
        F.escalator(st, M, f"{n}_lower", lower_foot(b), r.d, near, PLAT, u0=LOWER, glass=False)
        for k, l in enumerate((near[0] + 0.125, near[1] - 0.125)):  # the balustrades' rounded ends on our floor
            K.bevelled(K.box(st, f"{n}_newel_{k}", span(b, 0.1, ESC_TOP_X + 0.05), (l - 0.09, l + 0.09), (PLAT, PLAT + 0.98), M.steel), 0.08, 3)
        K.box(st, f"{n}_plate", span(b, -0.5, ESC_TOP_X), near, (PLAT, PLAT + 0.012), M.steel, drop="z-")
        brick(st, M, f"{n}_near", b, [(0.0, PLAT), (0.0, PLAT + PARAPET), (2.4, PLAT + PARAPET), (2.4, PLAT)], (near[0] - WALL, near[0]))
    else:
        F.escalator(st, M, f"{n}_long", lower_foot(b), b.d, near, FLOOR_U, u0=LOWER, glass=False)
        brick(st, M, f"{n}_near", b, near_wall(), (near[0] - WALL, near[0]))
        _screen_column(st, M, n, b, c, top)
    top_floor(st, M, n, b, c, bars)
    _closed_end(st, M, n, b, c)
    _well(st, M, C_mats, n, b, c, bars)
    if b.maps:
        for k, (x, p) in enumerate(((7.6, 0), (9.0, 1))):  # [FILM] two cases on the tall part of both walls
            panel(st, M, f"{n}_case_{k}", at(b, x), c - HALF, PLAT + 2.1, "l-", CASE, p)
            panel(st, M, f"{n}_case_far_{k}", at(b, x), c + HALF, PLAT + 2.1, "l+", CASE, p)


def _screen_column(st, M, n: str, b: Bank, c: float, top: float) -> None:
    """[FILM][CABCAM] the column at a bank's front, with a lit screen on both sides. It is drawn thinner than
    the real one (about 0.9 m) and set over toward the far lane, so it clears the well's railing."""
    K.box(st, f"{n}_column", span(b, -2.3, -1.5), (c - 0.1, c + 0.5), (PLAT, top), M.enclosure, BRICK_TILE, drop="z- z+")
    for k, (x, way) in enumerate(((-2.3, -b.d), (-1.5, b.d))):
        panel(st, M, f"{n}_screen_{k}", at(b, x), c + 0.2, PLAT + 2.35, "s+" if way > 0 else "s-", (0.48, 0.74), 1 + k)


def _closed_end(st, M, n: str, b: Bank, c: float) -> None:
    """[FILM] brick across a bank's tall end with stainless doors between its piers."""
    l0, l1 = (c - WALL / 2 if b.kind == "down" else c - HALF), c + HALF
    K.box(st, f"{n}_end", span(b, CLOSED_X - 0.3, CLOSED_X), (l0, l1), (PLAT, CEIL), M.enclosure, BRICK_TILE, drop="z- z+")
    steel_doors(st, M, f"{n}_doors", at(b, CLOSED_X), b.d, (l0 + l1) / 2, PLAT, 1 if b.kind == "down" else 2, CEIL - PLAT - 0.35)


def steel_doors(st, M, name: str, s: float, way: int, l: float, u0: float, leaves: int, high: float) -> None:
    """Stainless doors on a wall at s that faces way, with a steel panel over them up to `high`."""
    half = 0.5 * leaves
    out = lambda a, b: tuple(sorted((s + way * a, s + way * b)))  # noqa: E731
    K.box(st, f"{name}_frame", out(0.0, 0.03), (l - half - 0.09, l + half + 0.09), (u0, u0 + high), M.conduit, drop="z-")
    K.box(st, f"{name}_over", out(0.0, 0.05), (l - half, l + half), (u0 + 2.16, u0 + high - 0.06), M.steel)
    look = Doors.PLAIN._replace(leaves=leaves, kick=False)
    Doors.door(st, M, name, (s + way * 0.03, l, u0), way, M.steel, look, across=True, wide=2 * half - 0.10)


def _well(st, M, C_mats, n: str, b: Bank, c: float, bars: bool) -> None:
    """The way down from our floor to the lower platform round the near escalator: its walls, the beams
    round the hole in the lower ceiling, brick under the truss, and the railing on our floor."""
    r, l, end = rider(b), (c - HALF + WALL, c), well_end(b)
    mid = (at(r, -3.0), sum(l) / 2, 0.0)
    for k, ll in enumerate(l):
        C.sheet(st, f"{n}_well_{k}", [(at(r, x), ll, u) for x, u in ((UNDER_X, LOWER_CEIL), (end, LOWER_CEIL), (end, PLAT), (WELL_X, PLAT))], mid, M.enclosure, BRICK_TILE)
    C.sheet(st, f"{n}_well_end", [(at(r, x), ll, u) for x, ll, u in ((UNDER_X, l[0], LOWER_CEIL), (UNDER_X, l[1], LOWER_CEIL), (WELL_X, l[1], PLAT), (WELL_X, l[0], PLAT))], mid, M.enclosure, BRICK_TILE)
    lower_rim(st, M, n, span(r, UNDER_X, -1.5), l)
    C.sheet(st, f"{n}_under", [(at(r, x), l[0] - 0.01, u) for x, u in ((-1.4, LOWER), *under_truss(b))],
            (mid[0], -9.0, LOWER), M.enclosure, BRICK_TILE)
    edge, inner = l[0] - 0.05, c - WALL / 2 + 0.04
    near_end = at(b, 2.4) if b.kind == "down" else at(b, 1.4)
    far_end = at(b, 2.4) if b.kind == "down" else at(b, 0.0)
    s = at(r, WELL_X) - r.d * 0.05
    guard(st, M, bars, f"{n}_rail", [(near_end, edge), (s, edge), (s, inner)] + ([] if b.kind == "down" else [(far_end, inner)]), PLAT)


def under_truss(b: Bank) -> list[tuple[float, float]]:
    """The underside of a bank's near escalator from x -1.4 down to the lower floor, as (x, u) in rider(b), 5 cm up
    into it so that no gap shows. station_fittings.escalator draws it straight from the foot to half way up."""
    rise = (PLAT if b.kind == "down" else FLOOR_U) - LOWER
    foot = CROSS_X + C2_U / F.ESC_SLOPE  # where the steps start to climb
    half = (rise / F.ESC_SLOPE / 2, rise / 2 - C.TRUSS)  # along and up from there
    end = -1.4 - foot
    high = end * half[1] / half[0] if end <= half[0] else half[1] + (end - half[0]) * F.ESC_SLOPE
    bend = [] if end <= half[0] else [(foot + half[0], LOWER + half[1] + 0.05)]
    return [(-1.4, LOWER + high + 0.05), *bend, (foot - 0.1, LOWER)]


def lower_rim(st, M, n: str, s: tuple[float, float], l: tuple[float, float]) -> None:
    """The beams round a hole in the lower platform's ceiling, on the three sides away from its back wall."""
    u = (LOWER_BEAM - 0.02, LOWER_CEIL)
    K.long_box(st, f"{n}_lower_rim", (s[0] - COLLAR, s[1] + COLLAR), (l[0] - COLLAR, l[0]), u, M.beam)
    for k, a in enumerate((s[0] - COLLAR, s[1])):
        K.box(st, f"{n}_lower_rim_{k}", (a, a + COLLAR), l, u, M.beam)


# ================================================================ a zigzag stair

def zigzag(st, M, C_mats, z: Zigzag, c: float) -> None:
    """Up the near lane, over a half landing and back up the far lane; and down the far lane, over a lower
    landing and back down the near lane to the lower platform [COMMONS: both stations' "stairs" photos]."""
    n, near, far = f"stair_{z.name}", (c - HALF + WALL, c - WALL / 2), (c + WALL / 2, c + HALF - WALL)
    turn = PLAT + HALF_RISERS * F.RISER
    rise = -C2_U / DOWN_RISERS
    low = LOWER + 16 * rise
    steps = (rise, F.TREAD)
    F.stair(st, M, f"{n}_up", at(z, ZIG_FOOT), z.d, near, turn - C.EPS, cheek=M.enclosure)
    F.stair(st, M, f"{n}_up_back", at(z, ZIG_TURN), -z.d, far, FLOOR_U - C.EPS, u0=turn, cheek=M.void)
    F.stair(st, M, f"{n}_down_back", at(z, 0.0), z.d, near, low - C.EPS, u0=LOWER, cheek=M.enclosure, base=True, step=steps)
    F.stair(st, M, f"{n}_down", at(z, DOWN_TURN), -z.d, far, PLAT - C.EPS, u0=low, cheek=M.enclosure, step=steps)
    K.box(st, f"{n}_landing", span(z, ZIG_TURN, 6.0), (near[0], far[1]), (turn - 0.30, turn), M.void)
    K.box(st, f"{n}_landing_low", span(z, DOWN_TURN, ZIG_END), (near[0], far[1]), (low - 0.30, low), M.stair)
    _zigzag_walls(st, M, n, z, c, turn)
    _zigzag_shaft(st, M, C_mats, n, z, c, low)
    lamp(st, C_mats, f"{n}_lamp", span(z, ZIG_TURN + 0.2, 5.8), far[0] + 0.7, turn - 0.30, 45.0)
    lamp(st, C_mats, f"{n}_lamp_low", span(z, 4.6, 5.9), near[0] + 0.7, PLAT - 0.30, 45.0)


def _zigzag_walls(st, M, n: str, z: Zigzag, c: float, turn: float) -> None:
    """The brick round a zigzag on our floor: a parapet that climbs on both sides of the stair up, a level one
    round the way down, and the end under the landing with its corner pier."""
    low, high, under = PLAT + PARAPET, turn + PARAPET, turn - 0.30
    climb = [(0.0, PLAT), (0.0, low), (ZIG_FOOT, low), (ZIG_TURN, high)]
    brick(st, M, f"{n}_wall_near", z, [*climb, (6.0, high), (6.0, PLAT)], (c - HALF, c - HALF + WALL))
    brick(st, M, f"{n}_wall_middle", z, [*climb, (ZIG_TURN, under), (6.0, under), (6.0, PLAT)], (c - WALL / 2, c + WALL / 2))
    outer = (c + HALF - WALL, c + HALF)
    brick(st, M, f"{n}_wall_far", z, [(0.0, PLAT), (0.0, low), (6.0, low), (6.0, PLAT)], outer)
    back = lambda x: turn + (ZIG_TURN - x) * F.RISER / F.TREAD  # noqa: E731  the returning flight's steps
    brick(st, M, f"{n}_wall_back", z, [(ZIG_TURN, under), (ZIG_FOOT, back(ZIG_FOOT) - 0.40), (ZIG_FOOT, back(ZIG_FOOT) + PARAPET), (ZIG_TURN, high)], outer)
    brick(st, M, f"{n}_wall_turn", z, [(ZIG_TURN, under), (ZIG_TURN, high), (6.0, high), (6.0, under)], outer)
    s = span(z, 6.0, ZIG_END)
    proud = span(z, 6.0, ZIG_END + 0.04)  # the landing's concrete edge shows over the opening, standing out of the brick
    K.box(st, f"{n}_lintel", proud, (c + 0.02, c + HALF - 0.32), (under, under + LINTEL), M.beam, (1.0, 1.0))
    for k, (l, u) in enumerate((((c - HALF, c + 0.1), (PLAT, high)), ((c + 0.1, c + HALF - 0.4), (PLAT, low)),
                                ((c + 0.1, c + HALF - 0.4), (under + LINTEL, high)), ((c + HALF - 0.4, c + HALF), (PLAT, high)))):
        K.box(st, f"{n}_end_{k}", s, l, u, M.enclosure, BRICK_TILE)


def _zigzag_shaft(st, M, C_mats, n: str, z: Zigzag, c: float, low: float) -> None:
    """The walls round the flights under our floor, between the two levels."""
    l0, l1, top = c - HALF + WALL, c + HALF - WALL, PLAT - 0.30
    wall = lambda k, x, l, u, to: C.sheet(st, f"{n}_shaft_{k}", [(at(z, x[0]), l[0], u[0]), (at(z, x[1]), l[1], u[0]), (at(z, x[1]), l[1], u[1]), (at(z, x[0]), l[0], u[1])],  # noqa: E731
                                          (at(z, to[0]), to[1], to[2]), M.enclosure, BRICK_TILE)
    near, far = (3.0, c - 0.8, 0.0), (3.0, c + 0.8, 0.0)
    wall("near", (1.5, ZIG_END), (l0, l0), (LOWER_CEIL, top), near)
    wall("front", (1.5, 1.5), (l0, c), (LOWER_CEIL, top), near)
    wall("middle", (1.5, DOWN_TURN), (c, c), (LOWER_CEIL, top), near)
    wall("middle_far", (0.0, DOWN_TURN), (c + WALL / 2, c + WALL / 2), (low - 0.3, PLAT), far)
    wall("far", (0.0, ZIG_END), (l1, l1), (low - 0.3, PLAT), far)
    wall("end", (ZIG_END, ZIG_END), (l0, l1), (low - 0.3, PLAT), far)
    wall("slab", (DOWN_TURN, ZIG_END), (c + WALL / 2, c + WALL / 2), (top, PLAT), far)
    C.sheet(st, f"{n}_shaft_top", [(at(z, 1.5), l0, top), (at(z, ZIG_END), l0, top), (at(z, ZIG_END), c + WALL / 2, top), (at(z, 1.5), c + WALL / 2, top)], (at(z, 3.0), c, -9.0), M.beam)
    lower_rim(st, M, n, span(z, 1.5, 5.97), (l0, c))


# ================================================================ what else stands on the island

def bench(st, M, k: int, b: Bench, c: float, top: float) -> None:
    """[FILM][COMMONS] a brick seat round a column; some have a raised back, one a wide pier with map cases."""
    n, mid, (long, wide) = f"bench_{k}", (b.s0 + b.s1) / 2, b.pier
    K.box(st, n, (b.s0, b.s1), (c - 0.75, c + 0.75), (PLAT, PLAT + 0.45), M.enclosure, BRICK_TILE, drop="z-")
    if b.back:
        K.box(st, f"{n}_back", (b.s0 + 0.9, b.s1), (c - 0.25, c + 0.25), (PLAT + 0.45, PLAT + 0.95), M.enclosure, BRICK_TILE, drop="z-")
    K.box(st, f"{n}_column", (mid - long / 2, mid + long / 2), (c - wide / 2, c + wide / 2), (PLAT, top), M.enclosure, BRICK_TILE, drop="z- z+")
    if b.cases:
        for j, (s, l, way) in enumerate(((mid, c - wide / 2, "l-"), (mid, c + wide / 2, "l+"), (mid - long / 2, c, "s-"), (mid + long / 2, c, "s+"))):
            panel(st, M, f"{n}_case_{j}", s, l, PLAT + 2.25, way, CASE, 0 if j < 2 else j - 1)


def elevator(st, M, name: str, s: float, way: int, l: float, u0: float) -> None:
    """[FILM][COMMONS] the elevator's stainless front on an end wall at s that faces way: a door with two narrow
    panes, the call plate, and its sign."""
    out = lambda a, b: tuple(sorted((s + way * a, s + way * b)))  # noqa: E731
    K.box(st, f"{name}_front", out(0.0, 0.08), (l - 1.1, l + 1.1), (u0, u0 + 2.55), M.steel, drop="z-")
    K.box(st, f"{name}_reveal", out(0.08, 0.085), (l - 0.55, l + 0.55), (u0, u0 + 2.16), M.trim, drop="z-")
    K.box(st, f"{name}_door", out(0.085, 0.10), (l - 0.50, l + 0.50), (u0 + 0.02, u0 + 2.12), M.handrail, drop="z-")
    for k, ll in enumerate((l - 0.18, l + 0.18)):
        K.box(st, f"{name}_pane_{k}", out(0.10, 0.104), (ll - 0.07, ll + 0.07), (u0 + 0.75, u0 + 1.85), M.trim)
    K.box(st, f"{name}_call", out(0.08, 0.10), (l - way * 0.83 - 0.07, l - way * 0.83 + 0.07), (u0 + 0.9, u0 + 1.25), M.trim)
    import oakland_signs  # it reads this file's climbs
    oakland_signs.elevator(st, M, f"{name}_sign", s + way * 0.12, l, u0 + 2.80, way)


def ends(st, M, L: Climbs, c: float, plat: tuple[float, float]) -> None:
    """The two end walls of the island and the low-s end of the lower platform."""
    lo, hi = plat[0] + 0.15, plat[1] - 0.15  # the walls' faces
    elevator(st, M, "lift_low", lo, 1, c, PLAT)  # [MAP] an elevator here at both stations; [GUESS] its place across the island
    elevator(st, M, "lift_c2", lo, 1, 3.9 + C2_L, LOWER)
    if L.lift_high:  # [FILM] 19th St's high-s end: elevator, a steel cabinet and a steel door in the blue brick
        elevator(st, M, "lift_high", hi, -1, c - 0.9, PLAT)
        K.box(st, "end_cabinet", (hi - 0.08, hi), (c + 1.3, c + 2.5), (PLAT + 0.45, PLAT + 1.75), M.steel)
        steel_doors(st, M, "end_door", hi, -1, c + 3.1, PLAT, 1, 2.25)
    else:  # [FILM] 12th St's: wide steel doors in the brick
        steel_doors(st, M, "end_door", hi, -1, c + 0.3, PLAT, 2, 2.4)


def lower_fittings(st, M, L: Climbs, c: float) -> None:
    """Map cases on the lower platform's front wall before each escalator's recess [GUESS: none of the sources
    shows the wall's whole length]."""
    for k, b in enumerate(L.banks):
        r = rider(b)
        s, taken = at(r, -13.8) - r.d * 1.4, [(a - 0.8, z + 0.8) for a, z, _ in recesses(L)]
        if any(a < s < z for a, z in taken):
            continue
        panel(st, M, f"case_c2_{k}", s, 5.20 + C2_L, LOWER + 2.1, "l-", CASE, k % 3)


def build(st, M, L: Climbs, c: float, plat: tuple[float, float], bars: bool) -> None:
    """Everything here, after the openings are cut (cut_boxes)."""
    C_mats = C.materials()
    rims(st, M, L, c, bars)
    for b in L.banks:
        bank(st, M, C_mats, b, c, bars, L.hall_u)
    for z in L.zigzags:
        zigzag(st, M, C_mats, z, c)
    for k, b in enumerate(L.benches):
        bench(st, M, k, b, c, L.hall_u if any(a < b.s0 and b.s1 < e for a, e in L.voids) else CEIL)
    ends(st, M, L, c, plat)
    lower_fittings(st, M, L, c)


def self_check() -> None:
    """The climbs of each station stand clear of each other on both platforms, with headroom and room to pass."""
    for name, L in CLIMBS.items():
        c = {"12th": 6.08, "19th": 5.88}[name]
        obs = sorted(obstacles(L, c))
        for i, p in enumerate(obs):
            for q in obs[i + 1:]:
                apart = p[1] <= q[0] + 0.01 or q[1] <= p[0] + 0.01 or p[3] <= q[2] + 0.01 or q[3] <= p[2] + 0.01
                assert apart, (name, p, q)
        assert min(o[2] for o in obs) > 1.65 + 1.75, "room to walk past on our side"
        for s, l, d, _ in exits(L, c):  # 1 m square of floor before each foot
            a, b = sorted((s - d * 0.1 - d * 1.0, s - d * 0.7))
            assert not any(o[0] < b and a < o[1] and o[2] < l - 0.2 and l + 0.2 < o[3] for o in obs), (name, s)
        rec = recesses(L)
        assert all(p[1] + 0.6 < q[0] for p, q in zip(rec, rec[1:])), (name, rec)
        for s0, s1 in L.voids:  # an opening ends where a bank's begins, or stands clear of it
            for a, b, *_ in holes(L, c)[len(L.voids):]:
                assert b <= s0 + 0.01 or a >= s1 - 0.01, (name, (s0, s1), (a, b))
        assert all(k.exit.isascii() for k in (*L.banks, *L.zigzags)), "the sign font has only plain letters"
        up = (HOLE_X[0] - STAIR_X) * F.RISER / F.TREAD
        assert BEAM_BOTTOM - PLAT - up > C.HEADROOM and abs(FLOOR_U - 5.69) < 0.01
        step = PLAT + (UNDER_X - CROSS_X) * F.ESC_SLOPE  # of the escalator under the front beam of its opening
        assert LOWER_BEAM - 0.02 - step > C.HEADROOM, ("headroom over the long escalators", LOWER_BEAM - 0.02 - step)
        print(f"{name}: {len(L.banks)} banks and {len(L.zigzags)} zigzags, {len(exits(L, c))} ways up, {len(rec)} from the lower platform")
    print("oakland_climbs: self-check passed")


if __name__ == "__main__":
    self_check()
