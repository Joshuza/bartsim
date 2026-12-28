"""What stands on the island at 16th St Mission and 24th St Mission: the escalator, the two stairs and the
elevator up to the concourse, the two emergency exits, the tiled walls between them, and the signs, maps
and benches.

The two stations are one design, and measured on the film their islands match block for block: every s at
24th St is the one at 16th St less 1424.7 m, to about half a metre. So there is one plan here, in metres
from the south end of the first tiled wall, and a station gives its Layout: where that point is, and the
few things that differ.

All three climbs go up toward the south (-s), with their feet at the north.

Sources:
  [FILM]   cab film, frames 36870 to 37436 (16th St) and 33945 to 34513 (24th St): floor mosaics made with
           station_film.py, calibrated on both yellow strips. Good to about 0.5 m along, 0.15 m across.
  [PHOTO]  Commons, "North stairs on 16th Street Mission station platform, December 2020", "South stairs ..."
           and "Colored tiles at 16th Street Mission station, December 2020" by Pi.1415926535, CC BY-SA 4.0.
           A least-squares fit of the stairs gives 21 risers, 10 to a landing and 11 above it, the riser
           0.686 of the tread and the landing 4.27 treads deep. With 11 in treads that is a 7.5 in riser
           and a 48 in landing, so the concourse is 4.0 m over the platform.
  [MAP]    the 511 SF Bay (MTC) station maps: one escalator, two stairs and one elevator, the climbs all
           going up to the south, the escalator the southernmost and the elevator the northernmost.
  [SRC]    California Building Code 1011.5 and 1011.6 (treads of 11 in, landings of 48 in).
  [GUESS]  not visible in any of these.

Self-check, no Blender needed: python3 blender/mission_climbs.py
"""
from __future__ import annotations

from typing import NamedTuple

import lit_boards as B
import mission_lift_door as LD
import mission_wall_art as A
import sign_lettering as T
import station_concourse as C
import station_fittings as S
import station_doors as Doors
import station_kit as K
import station_kit_mission as MS
import way_boards as W
from station_kit import IN

PLAT, SLAB, CENTRE = MS.PLAT, MS.CEIL_PLAT, MS.CENTRE
SOUTH = -1  # the way every climb goes up

RISER, TREAD, LANDING = 7.5 * IN, 11 * IN, 48 * IN  # [PHOTO] with [SRC]'s tread
LOWER, STEPS = 10, 21  # [PHOTO] risers to the landing, and in all
CONCOURSE = PLAT + STEPS * RISER  # 5.07
FLAT_FROM = (LOWER - 1) * TREAD  # where the landing begins, metres from the first riser
FLAT_TO = FLAT_FROM + LANDING
STAIR_TOP = FLAT_TO + (STEPS - LOWER - 1) * TREAD  # the last riser
STAIR_OPEN = -0.5  # [PHOTO] the ceiling opens about this far before the first riser
NEWEL = 0.6  # [PHOTO] the parapets start this far before it
CLIMB_W, PARAPET_W, PARAPET_H = 2.1, 0.18, 0.95  # [PHOTO] the stairs over all; [FILM] the escalator as wide; heights over the nosings
WELL = MS.across(CLIMB_W + 0.06)  # [PHOTO] the opening is as wide as the stair, so its sides carry on up the parapets
TILE_UNDER = 0.30  # [PHOTO] the tiles end this far under the line of the nosings, with concrete above
BASE = 0.17  # [FILM] the red tile foot of every wall, under the first joint of the tile above it
ESC_TILE = (S.ESC_LANDING, 6.6)  # [FILM] the tiles rise beside the escalator from the floor to the ceiling, metres from its foot
ESC_CLEAR = 2.75  # [GUESS] open from over its first steps, as the stairs are, so a rider sees the concourse
ESC_CASE, ESC_SIDE = 0.23, 0.90  # [FILM] its solid stainless sides: how thick [GUESS], and how high over the steps

Span = tuple[float, float]


class Block(NamedTuple):
    """Something that stands on the island's middle, up to the ceiling. s from the plan's origin."""
    tag: str
    kind: str  # wall, exit (an emergency stair's room), escalator, stair, lift
    s0: float
    s1: float
    wide: float
    foot: float = 0.0  # a climb's first riser or comb plate


# [FILM] the island from south to north
BLOCKS = (Block("wall_0", "wall", 0.0, 9.1, 0.8), Block("wall_1", "wall", 16.0, 24.6, 0.8), Block("exit_s", "exit", 31.7, 42.7, 1.4),
          Block("esc", "escalator", 68.32, 81.3, CLIMB_W, 81.0), Block("stair_a", "stair", 95.6, 105.0, CLIMB_W, 104.4),
          Block("stair_b", "stair", 118.4, 127.9, CLIMB_W, 127.3), Block("lift", "lift", 138.7, 142.7, 2.3),
          Block("exit_n", "exit", 148.7, 158.4, 1.4), Block("wall_2", "wall", 164.9, 173.2, 0.8))  # [FILM] mosaics from 4.5 and 7 m away
BENCHES, BENCH = (49.3, 54.7, 60.0, 91.9), (3.4, 1.3)  # [FILM] where; [GUESS] length and width, from how they look beside the train
MAP_STANDS = (44.4, 113.4)  # [FILM] framed maps on two posts, across the platform
# [FILM] the lit station boards; three moved by 0.1 m to clear a wall. [PHOTO] 16th_mission 3, 7 and 17: along the platform, a little to one side
# of the middle row of lamps. Their height is [FIT], to 0.1 m, and just under the cross beams
NAME_SIGNS = (-6.1, 10.9, 26.4, 44.3, 58.6, 83.2, 108.8, 132.9, 144.4, 160.0, 175.9, 185.5)
NAME_SIGN_L, NAME_SIGN_U = MS.CENTRE - 0.30, 3.755  # clear of the middle row of lamps, 0.19 either way, and the stems' plates
LED_BOARDS = (29.7, 78.1, 115.3, 157.4)  # [FILM] a pair of arrival boards, one over each walkway
TRAIN_SIGNS = (53.1, 93.4)  # [FILM] a pair of dark signs with where each platform's trains go
EXIT_SIGNS = (42.24, 104.9, 127.8)  # [FILM] a pair of green signs; [PHOTO] at the foot of each stair
EMERGENCY_SIGNS = (145.4,)  # [FILM] a red pair ahead of the north emergency exit
# [FILM] flat on the walls, metres from each wall's south end: dark displays, the steel cabinets of the fire equipment, and
# at 16th St alone small name boards
SCREENS, SCREEN_U = {"wall_0": (5.5, 8.0), "exit_s": (8.7, 9.6), "esc": (0.15, 0.65), "stair_a": (0.05, 0.45), "lift": (3.15, 3.65), "wall_2": (5.45, 8.15)}, (3.20, 3.82)
CABINETS, CABINET_U = {"wall_1": 1.0, "esc": 1.1, "wall_2": 6.35}, (2.05, 3.02)
CABINET_L = 0.86
STRIPS, STRIP_L = {"wall_0": 0.35, "wall_1": 3.1, "exit_s": 3.6, "exit_n": 3.1}, 2.45
# [PHOTO] 16th_mission 17 (2017): platform, words, toward which track its number stands, the airport's sign. The words of platform 2 are
# today's service [GUESS]
TRAINS = (("2", ("Richmond, Antioch,", "Dublin/Pleasanton, Berryessa"), -1, False), ("1", ("Daly City, Millbrae",), 1, True))


class Layout(NamedTuple):
    origin: float  # [FILM] s of the first tiled wall's south end
    room: tuple[float, float, float]  # [FILM] the white room at the north end: s0, s1, width
    steel_room: tuple[float, float, float] | None = None  # [FILM] a stainless room round the second wall's south end
    steel_corner: bool = False  # [CABCAM] stainless guards on the ends beside the two stops (24th St)
    olive_lift: bool = False  # [PHOTO] cream and olive tile round the elevator's doors, in steel (16th St)
    strips: bool = False  # [FILM] small name boards along the walls (16th St)


# ================================================================ the plan in numbers

def climbs(y: Layout) -> list[tuple[Block, C.Plan]]:
    return [(b, climb(y, b)) for b in BLOCKS if b.kind in ("stair", "escalator")]


def climb(y: Layout, b: Block) -> C.Plan:
    foot = y.origin + b.foot
    if b.kind == "escalator":
        return C.climb_plan(foot, SOUTH, PLAT, MS.BEAM_SOFFIT, SLAB, CONCOURSE, headroom=ESC_CLEAR)
    return C.Plan(foot, SOUTH, PLAT, MS.BEAM_SOFFIT, SLAB, CONCOURSE, open_at=STAIR_OPEN, shut_at=STAIR_TOP,
                  hall_at=STAIR_OPEN, top=STAIR_TOP, end_u=CONCOURSE - C.FLOOR_THICK)


def openings(y: Layout) -> list[C.Box]:
    return [C.opening_box(p, WELL) for _, p in climbs(y)]


def footprints(y: Layout) -> list[tuple[float, float, float, float]]:
    """(s0, s1, l0, l1) of every block, for the lamps and the check."""
    rooms = [(a, b, *MS.across(wide)) for a, b, wide in filter(None, (y.room, y.steel_room))]
    return sorted([(y.origin + b.s0, y.origin + b.s1, *MS.across(b.wide)) for b in BLOCKS] + rooms)


def obstacles(y: Layout) -> list[tuple[float, float, float, float]]:
    """Everything that stands on the platform floor, for the people of the simulator (peoplePlacement.js)."""
    half, wide = BENCH[0] / 2, MS.across(BENCH[1])
    return sorted(footprints(y) + [(y.origin + s - half, y.origin + s + half, *wide) for s in BENCHES]
                  + [(y.origin + s - 0.1, y.origin + s + 0.1, *MS.across(0.83)) for s in MAP_STANDS])


def lamp_free(y: Layout, s0: float, s1: float) -> bool:
    """Whether a fitting of the middle row fits between s0 and s1: not in a block, nor in an opening."""
    taken = [(a, b) for a, b, *_ in footprints(y)] + [box[0] for box in openings(y)]
    return all(s1 < a - 0.1 or s0 > b + 0.1 for a, b in taken)


def nosings() -> list[tuple[float, float]]:
    """(metres from the first riser, height) of the line along a stair's nosings, level over the landing."""
    return [(0.0, PLAT + RISER), (FLAT_FROM, PLAT + LOWER * RISER), (FLAT_TO - TREAD, PLAT + LOWER * RISER), (STAIR_TOP, CONCOURSE)]


# ================================================================ parts

def art(st: K.Station, y: Layout, b: Block, obj, **ends):
    """That wall's own design on a mesh of it (mission_wall_art.place)."""
    return A.place(obj, b.tag, st.x(y.origin + b.s0), MS.across(b.wide)[0], PLAT + BASE, **ends)


def tiled(st: K.Station, M, y: Layout, b: Block, name: str, s: Span, l: Span, drop: str = "z- z+", **ends) -> None:
    """A wall or a block of patterned tile from its red tile foot to the ceiling."""
    art(st, y, b, K.box(st, name, s, l, (PLAT + BASE, SLAB), M.wall_art, drop=drop), **ends)
    foot(st, M, name, s, l)


def foot(st: K.Station, M, name: str, s: Span, l: Span) -> None:
    K.box(st, f"{name}_foot", (s[0] - 0.01, s[1] + 0.01), (l[0] - 0.01, l[1] + 0.01), (PLAT, PLAT + BASE), M.sill, (0.3, 0.3), drop="z-")


def face(st: K.Station, name: str, s: float, l: Span, u: Span, way: int, mat, uv=(0.0, 0.0, 1.0, 1.0)) -> None:
    """A picture across the platform at s; way -1 for one seen from the south, +1 from the north."""
    wide = l[1] - l[0]
    K.picture(st, name, (st.x(s), l[1] if way < 0 else l[0], u[1]), (0, way * wide, 0), (0, 0, u[0] - u[1]), mat, uv=uv)


def side_face(st: K.Station, name: str, s: Span, l: float, u: Span, way: int, mat, uv=(0.0, 0.0, 1.0, 1.0)) -> None:
    """The same along the platform: way -1 faces our track, +1 the other."""
    wide = s[1] - s[0]
    K.picture(st, name, (st.x(s[0] if way < 0 else s[1]), l, u[1]), (-way * wide, 0, 0), (0, 0, u[0] - u[1]), mat, uv=uv)


def hung(st: K.Station, M, name: str, s: float, l: Span, u: Span, deep: float = 0.06) -> None:
    """A dark board hung across the platform on two rods, from the edge beam or from the slab behind it. Rods and board are
    left out of the baked light (crisp), so a sign can be moved without a new bake."""
    K.box(st, f"{name}_body", (s - deep, s + deep), l, u, M.trim, crisp=True)
    for k, at in enumerate((l[0] + 0.2, l[1] - 0.2)):
        under_beam = at < MS.BEAM_IN or at > 2 * CENTRE - MS.BEAM_IN
        K.cylinder(st, f"{name}_rod_{k}", s, at, (u[1], MS.BEAM_SOFFIT if under_beam else SLAB), 0.015, M.trim, 6, crisp=True)


def ceiling(L, s: float, l: float) -> float:
    """What is over a place on the platform: the edge beams, a cross beam or the slab."""
    under_beam = l < MS.BEAM_IN or l > 2 * CENTRE - MS.BEAM_IN
    return MS.BEAM_SOFFIT if under_beam or MS.in_cross_beam(L, s) else SLAB


def pair(l: Span) -> tuple[Span, Span]:
    """The same place over our walkway and over the other track's."""
    return l, (2 * CENTRE - l[1], 2 * CENTRE - l[0])


# ================================================================ the climbs

def stair_flights(st: K.Station, M, name: str, p: C.Plan, l: Span) -> None:
    """[PHOTO] red tile steps with a paler nosing: one saw-toothed solid, level at the landing."""
    outline, u = [(p.s(0.0), PLAT)], PLAT
    for k in range(STEPS):
        x = k * TREAD if k < LOWER else FLAT_TO + (k - LOWER) * TREAD
        outline += [(p.s(x), u), (p.s(x), u + RISER)] if k else [(p.s(x), u + RISER)]
        u += RISER
        K.box(st, f"{name}_nosing_{k}", p.span(x - 0.012, x + 0.04), l, (u - 0.035, u + 0.004), M.nosing, drop="y- y+ z-")
    K.cross_prism(st, f"{name}_steps", outline + [(p.s(STAIR_TOP), PLAT)], l, M.sill, (0.3, 0.3))


def parapet(st: K.Station, M, y: Layout, b: Block, name: str, p: C.Plan, outer: float, out: int) -> None:
    """One side of a stair: the concrete parapet with its broad cap and a round handrail inside, and the
    tiles on its outer face under the line of the steps. out: -1 on our track's side, +1 on the other's."""
    line = [(-NEWEL, PLAT + RISER), *nosings()]
    top = [(p.s(x), u + PARAPET_H) for x, u in line]
    skin = 0.012
    inner = outer - out * PARAPET_W
    K.cross_prism(st, f"{name}_wall", [(p.s(-NEWEL), PLAT), *top, (p.s(STAIR_TOP), PLAT)], tuple(sorted((outer - out * skin, inner))), M.raw, (2.0, 2.0))
    mid = (outer + inner) / 2
    K.cross_prism(st, f"{name}_cap", top + [(s, u + 0.09) for s, u in reversed(top)], (mid - 0.13, mid + 0.13), M.cap)
    rail = inner - out * 0.07
    K.pipe(st, f"{name}_rail", [(st.x(s), rail, u - 0.08) for s, u in top], 0.024, M.steel)
    start = (BASE + TILE_UNDER - RISER) * TREAD / RISER  # where the tiles' sloping edge leaves the foot
    edge = [(x, u - TILE_UNDER) for x, u in nosings() if x > start and u - TILE_UNDER < SLAB]
    last_x, last_u = edge[-1]
    meet = last_x + (SLAB - last_u) * TREAD / RISER
    tiles = [(start, PLAT + BASE), *edge, (meet, SLAB), (STAIR_TOP, SLAB), (STAIR_TOP, PLAT + BASE)]
    art(st, y, b, K.cross_prism(st, f"{name}_tiles", [(p.s(x), u) for x, u in tiles], tuple(sorted((outer, outer - out * skin))), M.wall_art))
    K.box(st, f"{name}_foot", p.span(start, STAIR_TOP), tuple(sorted((outer + out * 0.01, outer - out * skin))), (PLAT, PLAT + BASE), M.sill, (0.3, 0.3), drop="z-")


def stair(st: K.Station, M, y: Layout, b: Block, p: C.Plan) -> None:
    l0, l1 = MS.across(b.wide)
    stair_flights(st, M, b.tag, p, (l0 + PARAPET_W, l1 - PARAPET_W))
    for out, outer in ((-1, l0), (1, l1)):
        parapet(st, M, y, b, f"{b.tag}_side_{out}", p, outer, out)
    tiled(st, M, y, b, f"{b.tag}_back", (y.origin + b.s0, p.s(STAIR_TOP)), (l0, l1), drop="z- z+ x+")


def escalator(st: K.Station, M, y: Layout, b: Block, p: C.Plan) -> None:
    """[FILM] no glass: solid stainless sides that round off at the foot, tiled walls under their slope."""
    l0, l1 = MS.across(b.wide)
    S.escalator(st, M, b.tag, p.foot, p.d, (l0 + ESC_CASE, l1 - ESC_CASE), CONCOURSE, u0=PLAT, side=M.stainless, glass=False)
    (x0, x1), up = ESC_TILE, lambda x: p.line(x) + ESC_SIDE
    nose = [(-0.05, 0.0), (-0.30, 0.22), (-0.42, 0.46), (-0.36, 0.70), (-0.16, 0.86), (0.10, ESC_SIDE)]
    case = [(x, PLAT + u) for x, u in nose] + [(x0, up(x0)), (p.top, up(p.top)), (p.top, p.line(p.top)), (x0, PLAT)]
    at = p.shut_at + 0.05
    tiles = [(x0, PLAT + BASE), (x1, p.line(x1)), (x1, SLAB), (at, SLAB), (at, PLAT + BASE)]
    for k, (outer, inner) in enumerate(((l0, l0 + ESC_CASE), (l1, l1 - ESC_CASE))):
        l = tuple(sorted((outer, inner)))
        K.cross_prism(st, f"{b.tag}_case_{k}", [(p.s(x), u) for x, u in case], l, M.stainless)
        art(st, y, b, K.cross_prism(st, f"{b.tag}_tiles_{k}", [(p.s(x), u) for x, u in tiles], (l[0] + 0.005, l[1] - 0.005), M.wall_art))
        out = -0.01 if outer < inner else 0.01
        K.box(st, f"{b.tag}_foot_{k}", p.span(x0, at), tuple(sorted((outer + out, inner))), (PLAT, PLAT + BASE), M.sill, (0.3, 0.3), drop="z-")
    tiled(st, M, y, b, f"{b.tag}_back", (y.origin + b.s0, p.s(at)), (l0, l1), drop="z- z+")


def hall_materials(M) -> dict:
    """The concourse over the stairs: [PHOTO] bare concrete walls and a brown slatted ceiling with lit white cones."""
    return {**C.materials(), "wall": M.raw, "ceiling": M.slats, "rim": M.beam}


# ================================================================ the other blocks

def emergency_exit(st: K.Station, M, y: Layout, b: Block, s: Span, l: Span) -> None:
    """[FILM] a tiled room whose south end is a steel door in a concrete frame under a lit red sign."""
    tiled(st, M, y, b, b.tag, (s[0] + 0.25, s[1]), l, drop="z- z+ x-")
    K.box(st, f"{b.tag}_front", (s[0], s[0] + 0.26), (l[0] - 0.01, l[1] + 0.01), (PLAT, SLAB), M.pier, (2.0, 2.0), drop="z- z+")
    Doors.door(st, M, f"{b.tag}_door", (s[0], CENTRE, PLAT), -1, M.paint, Doors.EXIT, across=True, wide=0.95, high=2.13)  # [PHOTO] north exit, December 2020
    W.emergency(st, M, f"{b.tag}_sign", s[0], CENTRE, PLAT + 2.42, -1)


def deep_doorway(st: K.Station, M, y: Layout, b: Block, s: Span, l: Span, d: Span, top: float) -> None:
    """[PHOTO, December 2020] 16th St: the elevator's block with a doorway let into its south end, three steel leaves at the
    back of it and steel round its sides (mission_lift_door.py)."""
    a, back, base = s[0], s[0] + LD.DEEP, (PLAT, PLAT + BASE)
    own = {"south_face": "lift_front"}
    art(st, y, b, K.box(st, b.tag, (back, s[1]), l, (PLAT + BASE, SLAB), M.wall_art, drop="x- z- z+"), **own)
    K.box(st, f"{b.tag}_foot", (back, s[1] + 0.01), (l[0] - 0.01, l[1] + 0.01), base, M.sill, (0.3, 0.3), drop="x- z-")
    for k, (side, inner) in enumerate((((l[0], d[0]), "y+"), ((d[1], l[1]), "y-"))):
        art(st, y, b, K.box(st, f"{b.tag}_front_{k}", (a, back), side, (PLAT + BASE, SLAB), M.wall_art, drop=f"x+ z- z+ {inner}"), **own)
        rim = (side[0] - 0.01, side[1]) if k == 0 else (side[0], side[1] + 0.01)
        K.box(st, f"{b.tag}_front_foot_{k}", (a - 0.01, back), rim, base, M.sill, (0.3, 0.3), drop=f"x+ z- {inner}")
    art(st, y, b, K.box(st, f"{b.tag}_over", (a, back), d, (top, SLAB), M.wall_art, drop="x+ y- y+ z- z+"), **own)
    leaf, down, wide = st.x(back - 0.02), (0, 0, PLAT - top), d[1] - d[0]  # seen from the south, left is the far side (d[1])
    deep = LD.DEEP - 0.02
    for part, corner, across, fall in (("leaves", (leaf, d[1], top), (0, -wide, 0), down), ("left", (st.x(a), d[1], top), (deep, 0, 0), down),
                                       ("right", (leaf, d[0], top), (-deep, 0, 0), down), ("soffit", (leaf, d[1], top), (-deep, 0, 0), (0, -wide, 0))):
        K.picture(st, f"{b.tag}_steel_{part}", corner, across, fall, M.lift_steel, crisp=False, uv=LD.part_uv(part))


def lift(st: K.Station, M, y: Layout, b: Block, s: Span, l: Span) -> None:
    """[FILM] the elevator's tiled shaft, its doors toward an arriving northbound train, the call panel
    on our track's side of them and a lit sign above. At 16th St the door side is cream with olive round plain steel doors
    (data/stations/16th_mission/refs_1218/pairs.jpg row 2); the film has the station's bands on the shaft's
    long sides. At 24th St the doors are dark brushed steel in a brown frame (24th_mission/refs_1218/pairs.jpg)."""
    frame, door = (M.stainless, M.lift_steel) if y.olive_lift else (M.lift_frame, M.lift_door)
    (d0, d1), top, a = MS.across(1.07), PLAT + 2.13, s[0]
    if y.olive_lift:
        deep_doorway(st, M, y, b, s, l, (d0, d1), top)
    else:
        tiled(st, M, y, b, b.tag, s, l)
    for k, side in enumerate(((d0 - 0.16, d0), (d1, d1 + 0.16))):
        K.box(st, f"{b.tag}_jamb_{k}", (a - 0.05, a), side, (PLAT, top + 0.16), frame, drop="x+ z-")
    K.box(st, f"{b.tag}_head", (a - 0.05, a), (d0, d1), (top, top + 0.16), frame, drop="x+")
    if not y.olive_lift:
        for k, leaf in enumerate(((d0, CENTRE - 0.004), (CENTRE + 0.004, d1))):
            K.box(st, f"{b.tag}_door_{k}", (a - 0.02, a), leaf, (PLAT + 0.01, top), door, drop="x+ z-")
        K.box(st, f"{b.tag}_gap", (a - 0.012, a), (d0, d1), (PLAT, top), M.trim, drop="x+ z-")
    K.box(st, f"{b.tag}_panel", (a - 0.03, a), (d0 - 0.50, d0 - 0.24), (PLAT + 0.85, PLAT + 1.45), M.stainless, drop="x+")
    K.box(st, f"{b.tag}_button", (a - 0.035, a - 0.03), (d0 - 0.40, d0 - 0.34), (PLAT + 1.08, PLAT + 1.14), M.green, crisp=True, drop="x+")
    W.board(st, M, f"{b.tag}_sign", {-1: (W.Row(W.GREEN, "Elevator", ("elevator", "exit", "wheelchair"), None, "left"),)}, a - W.CASE_HALF, CENTRE,
            top + 0.165 + W.ROW / 2 + W.CASE_RIM, wide=W.SHORT, row=W.ROW)  # [PHOTO] 16th_mission 8: right over the door's head


def end_rooms(st: K.Station, M, y: Layout) -> None:
    a, b, wide = y.room
    K.box(st, "end_room", (a, b), MS.across(wide), (PLAT, SLAB), M.room, (2.4, 2.4), drop="z- z+")
    foot(st, M, "end_room", (a, b), MS.across(wide))
    if y.steel_room:  # [FILM, 24th St] a white door and a small lit panel on its south side
        a, b, wide = y.steel_room
        K.box(st, "steel_room", (a, b), MS.across(wide), (PLAT, SLAB), M.stainless, drop="z- z+")
        Doors.door(st, M, "steel_room_door", (a, CENTRE, PLAT), -1, M.paint, Doors.PLAIN, across=True, wide=0.95, high=2.13)
        K.box(st, "steel_room_light", (a - 0.06, a), MS.across(0.5), (PLAT + 2.3, PLAT + 2.5), M.tube, crisp=True)


def dressing(st: K.Station, M, y: Layout, b: Block, s: Span, l: Span, words: str) -> None:
    """[FILM] what hangs on the blocks: switched-off screens, small name boards along the walls, the steel cabinets
    of the fire equipment and the telephone cabinet behind stair B."""
    for k, (at, out) in enumerate(zip(l, (-1, 1))):
        if b.tag in STRIPS and y.strips:
            c = s[0] + STRIPS[b.tag] + STRIP_L / 2
            K.box(st, f"{b.tag}_strip_{k}", (c - STRIP_L / 2, c + STRIP_L / 2), tuple(sorted((at, at + out * 0.05))), (3.30, 3.50), M.trim, crisp=True)
            T.line(st, f"{b.tag}_strip_words_{k}", words, 0.08, (c, at + out * 0.055, 3.36), out, M.dark_letters, font=T.OLD_FONT, long=1.20, word_gap=1.3)
        if b.tag in SCREENS:
            a0, a1 = SCREENS[b.tag]
            K.box(st, f"{b.tag}_side_screen_{k}", (s[0] + a0, s[0] + a1), tuple(sorted((at, at + out * 0.07))), SCREEN_U, M.trim)
        if b.tag in CABINETS:
            fire_cabinet(st, M, f"{b.tag}_cabinet_{k}", s[0] + CABINETS[b.tag], at, out)
    if b.tag in ("esc", "stair_a"):
        K.box(st, f"{b.tag}_screen", (s[0] - 0.07, s[0]), MS.across(1.6), (3.22, 3.90), M.trim, drop="x+")
    if b.tag == "stair_b":
        K.box(st, "phone_cabinet", (s[0] - 0.14, s[0]), (CENTRE - 0.45, CENTRE + 0.15), (PLAT + 0.75, PLAT + 1.65), M.stainless, drop="x+")
        K.box(st, "phone_face", (s[0] - 0.145, s[0] - 0.14), (CENTRE - 0.36, CENTRE + 0.06), (PLAT + 0.95, PLAT + 1.55), M.trim, drop="x+")


def fire_cabinet(st: K.Station, M, name: str, a: float, l: float, out: int) -> None:
    """[FILM] and [CABCAM] f0330: a brushed steel cabinet let into the tile, open in front, with a white label over a dark
    niche, something red in it and a steel door below."""
    side = lambda near, far: tuple(sorted((l + out * near, l + out * far)))
    b, (u0, u1) = a + CABINET_L, CABINET_U
    K.box(st, name, (a, b), side(0.0, 0.035), (u0, u1), M.stainless)
    K.box(st, f"{name}_label", (a + 0.18, b - 0.18), side(0.035, 0.040), (u1 - 0.19, u1 - 0.09), M.paint, crisp=True)
    K.box(st, f"{name}_niche", (a + 0.09, b - 0.09), side(0.035, 0.039), (u0 + 0.30, u1 - 0.27), M.trim, crisp=True)
    K.box(st, f"{name}_red", (a + 0.36, a + 0.52), side(0.039, 0.075), (u0 + 0.33, u0 + 0.60), M.red, crisp=True)


def corner_guards(st: K.Station, M, name: str, s: float, way: int, l: Span) -> None:
    """[CABCAM] 24th St, 164.2 s north and 264.0 s south: a broad stainless guard on either corner of the wall's end, the
    yellow tile between them. way: -1 on a south end, +1 on a north one."""
    third = (l[1] - l[0]) / 3
    for k, side in enumerate(((l[0] - 0.006, l[0] + third), (l[1] - third, l[1] + 0.006))):
        K.box(st, f"corner_guard_{name}_{k}", tuple(sorted((s + way * 0.006, s - way * 0.05))), side, (PLAT + BASE, PLAT + 2.72), M.stainless, drop="z-")


# ================================================================ on and over the platform

def furniture(st: K.Station, M, y: Layout) -> None:
    """[FILM] concrete slab benches on one solid foot, and the system map in cases on stair A and on two stands."""
    for k, s in enumerate(y.origin + b for b in BENCHES):
        (long, wide) = BENCH
        K.bevelled(K.box(st, f"bench_{k}", (s - long / 2, s + long / 2), MS.across(wide), (PLAT + 0.28, PLAT + 0.46), M.bench, (2.0, 2.0)), 0.015)
        K.box(st, f"bench_{k}_foot", (s - long / 2 + 0.4, s + long / 2 - 0.4), MS.across(wide - 0.4), (PLAT, PLAT + 0.28), M.bench, (2.0, 2.0), drop="z- z+")
    s = y.origin + 99.6  # [FILM] on our track's side; [GUESS] the same on the other
    for k, (l, out) in enumerate(zip(MS.across(CLIMB_W), (-1, 1))):
        K.bevelled(K.box(st, f"stair_map_{k}", (s - 0.54, s + 0.54), tuple(sorted((l, l + out * 0.06))), (2.10, 3.10), M.trim), 0.015)
        side_face(st, f"stair_map_{k}_sheet", (s - 0.49, s + 0.49), l + out * 0.065, (2.15, 3.05), out, M.map, (0.0, 0.0, 1.0, 1.0))
    for k, s in enumerate(y.origin + m for m in MAP_STANDS):
        l, u = MS.across(0.83), (1.90, 3.15)
        K.box(st, f"map_stand_{k}", (s - 0.05, s + 0.05), l, u, M.trim)
        for j, at in enumerate((l[0] + 0.05, l[1] - 0.05)):
            K.cylinder(st, f"map_stand_{k}_post_{j}", s, at, (PLAT, u[0]), 0.03, M.steel, 10)
        for way in (-1, 1):
            face(st, f"map_stand_{k}_{way}", s + way * 0.055, (l[0] + 0.05, l[1] - 0.05), (u[0] + 0.10, u[1] - 0.10), way, M.map)


def ways(y: Layout, s: float) -> tuple[int, int]:
    """Which way along the platform the elevator is from s, and the foot of the nearest stair or escalator."""
    lift_at = y.origin + next(b.s0 for b in BLOCKS if b.kind == "lift")
    foot_at = min((p.foot for _, p in climbs(y)), key=lambda f: abs(f - s))
    return (1 if lift_at > s else -1), (1 if foot_at > s else -1)


def signs(st: K.Station, M, L) -> None:
    """Everything hung from the ceiling, lettered on both faces [FILM: places; PHOTO: the boards themselves, lit_boards.py and
    way_boards.py]. The boards are left out of the bake (crisp), so they throw no black block of shadow on the floor."""
    y, over = L.climbs, lambda s, l: ceiling(L, s, l)
    for i, s in enumerate(y.origin + n for n in NAME_SIGNS):
        lift_way, stair_way = ways(y, s)
        same = lift_way == stair_way  # [PHOTO] 16th_mission 7 and 17 have both at one end, 3 has the stairs at the other
        B.board(st, M, f"name_sign_{i}", L.name, s, NAME_SIGN_L, NAME_SIGN_U, to=lift_way, down=False, stairs=same, back=() if same else ("stairs",), hang=over)
    for i, s in enumerate(y.origin + n for n in LED_BOARDS):  # the simulator writes the next trains on these (platformSigns.js)
        for k, (a, b) in enumerate(pair((2.45, 3.85))):
            hung(st, M, f"led_{i}_{k}", s, (a, b), (3.38, 3.83), 0.09)
            for way in (-1, 1):
                K.box(st, f"led_{i}_{k}_{way}", tuple(sorted((s + way * 0.09, s + way * 0.10))), (a + 0.05, b - 0.05), (3.48, 3.73), M.led, crisp=True)
                T.line(st, f"led_{i}_{k}_{way}_platform", f"PLATFORM {2 - k}", 0.038, (s + way * 0.094, (a + b) / 2 - way * 0.42, 3.405), way, M.paint, font=T.PLATE_FONT, across=True)  # [PHOTO] 16th_mission 13
    for i, s in enumerate(y.origin + n for n in TRAIN_SIGNS):
        for (number, lines, toward, plane), l in zip(TRAINS, pair((2.55, 4.05))):
            W.trains(st, M, f"trains_{i}_{number}", number, lines, s, sum(l) / 2, 3.60, toward=toward, plane=plane, hang=over)
    for i, s in enumerate(y.origin + n for n in EXIT_SIGNS):  # the arrow points at the island's middle, where the stair is
        for k, l in enumerate(pair((2.21, 3.89))):  # [PHOTO] 16th_mission 14: from the stair's side outward
            to_stair = 1 if k == 0 else -1
            rows = {f: (W.Row(W.GREEN, "Exit", ("stairs", "exit"), *(("up_right", "right") if f * to_stair > 0 else ("up_left", "left")), boxed=True),) for f in (-1, 1)}
            W.board(st, M, f"exit_{i}_{k}", rows, s, sum(l) / 2, 3.52, wide=W.SHORT, row=W.ROW, hang=over)
    for i, s in enumerate(y.origin + n for n in EMERGENCY_SIGNS):
        for k, l in enumerate(pair((2.15, 3.30))):
            mid = sum(l) / 2
            for way in (-1, 1):
                W.emergency(st, M, f"emergency_{i}_{k}_{way}", s, mid, 3.55, way)
            W.rods(st, M, f"emergency_{i}_{k}", [(s, mid - 0.35), (s, mid + 0.35)], 3.55 + W.RED_HIGH / 2 + W.CASE_RIM, over)


def build(st: K.Station, M, L) -> None:
    """Everything on the island. The openings must have been cut already (C.cut_openings with openings())."""
    y = L.climbs
    hall = hall_materials(M)
    for b, p in climbs(y):
        (stair if b.kind == "stair" else escalator)(st, M, y, b, p)
        C.climb_well(st, M, hall, f"well_{b.tag}", p, WELL, rim_mat=M.beam, font=MS.FONT)
    for b in BLOCKS:
        s, l = (y.origin + b.s0, y.origin + b.s1), MS.across(b.wide)
        if b.kind == "wall":
            inside = y.steel_room and s[0] < y.steel_room[1] < s[1]
            ends = {"south_face": "end"} if b.tag == "wall_2" else {}
            if b.tag == "wall_1" and y.steel_corner:  # the second pattern of "end" starts four tiles along
                ends = {"north_face": ("end", 4 * A.COL)}
            tiled(st, M, y, b, b.tag, (y.steel_room[1] if inside else s[0], s[1]), l, **ends)
            if y.steel_corner and b.tag in ("wall_1", "wall_2"):
                corner_guards(st, M, b.tag, *((s[1], 1) if b.tag == "wall_1" else (s[0], -1)), l)
        elif b.kind == "exit":
            emergency_exit(st, M, y, b, s, l)
        elif b.kind == "lift":
            lift(st, M, y, b, s, l)
        dressing(st, M, y, b, s, l, L.words)
    end_rooms(st, M, y)
    furniture(st, M, y)
    signs(st, M, L)


# ================================================================ check

def check(y: Layout, plat: Span) -> None:
    """Nothing stands or hangs in anything else, every climb has room at its foot, and the trains have theirs."""
    stands = obstacles(y)
    assert plat[0] < stands[0][0] and stands[-1][1] < plat[1] + 0.2, (stands[0], stands[-1], plat)
    assert min(o[2] for o in stands) > MS.TACTILE_IN + 1.0, "the walkway beside every block is at least a metre wide"
    blocks = footprints(y)
    hung_at = [y.origin + n for group in (NAME_SIGNS, TRAIN_SIGNS, EXIT_SIGNS, LED_BOARDS) for n in group]
    for s in (y.origin + n for n in NAME_SIGNS):
        half = B.wide("16th St Mission") / 2 + B.CASE_RIM
        assert all(s + half < a or s - half > b for a, b, *_ in blocks), ("a name sign in a wall", s - y.origin)
    for s in hung_at:
        assert sum(abs(s - t) < 0.15 for t in hung_at) == 1, ("two signs in one place", s - y.origin)
    for b, p in climbs(y):
        assert p.foot > y.origin + b.s0 and p.s(p.top) > y.origin + b.s0, b
        ahead = [o for o in stands if p.foot + 1.0 < o[1] and o[0] < p.foot + 2.5]
        assert not ahead, ("something stands at the foot of a climb", b.tag, ahead)
        assert MS.BEAM_SOFFIT - PLAT - (0 if b.kind == "stair" else p.line(p.open_at) - PLAT) > C.HEADROOM - 1e-6, b.tag
    rooms = sorted(p.span(p.hall_at - C.ROOM_BEHIND, p.top + C.ROOM_PAST) for _, p in climbs(y))
    assert all(a[1] < b[0] for a, b in zip(rooms, rooms[1:])), rooms


if __name__ == "__main__":
    import importlib
    assert abs(CONCOURSE - 5.0705) < 1e-6 and abs(STAIR_TOP - 6.5201) < 0.01, (CONCOURSE, STAIR_TOP)
    for key in ("16th_mission", "24th_mission"):
        L = importlib.import_module(f"build_station_{key}").LAYOUT
        check(L.climbs, L.plat)
        print(key, "obstacles", [[round(v, 2) for v in o] for o in obstacles(L.climbs)])
        print(key, "exits (foot s, l, way up, kind)", [(round(p.foot, 1), CENTRE, p.d, b.kind) for b, p in climbs(L.climbs)])
        print(key, "openings", [[[round(v, 2) for v in r] for r in box] for box in openings(L.climbs)])
    print("mission_climbs: self-check passed")
