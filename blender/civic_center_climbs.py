"""Civic Center's ways up from the platform: two banks of two escalators, a pair of stairs near each end
that cross inside one opening, and the lift behind its gates at the north end.
Called by build_station_civic_center.py.

Sources:
  [FILM]   cab film frames 39840 to 40478, with the model's edges drawn over 18 of them: +- 0.5 m along
           the track, 0.2 m across.
  [1966]   "Civic Center Station, Platform Plans and Longitudinal Section" (Reid & Tarics, scan by Eric
           Fischer, flickr.com/photos/24431382@N03/6074341081): which way each climb goes, the 19 columns and
           the heights of the three levels.
  [MAP]    BART's station map (bart.gov, 2018): the same climbs, and which are escalators today.
  [CABCAM] BART's 2025 Cab Cam both ways (videos yYVpPqd66FA and 75uZBphGvhE).
  [PHOTO]  "BART Yellow Line train approaching Civic Center, January 2026" and "BART car 4760 at Civic Center station,
           June 2026", Wikimedia Commons.
  [VIDEO]  platform video UKNuRf10YCY (YouTube): the steel sides, the dark floor at each foot, the black bars.
  [GUESS]  not visible in any of these.

Self-check, no Blender needed: python3 blender/civic_center_climbs.py
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import NamedTuple

import market_street_climbs as MS
import market_signs
import station_concourse as C
import station_details as D
import station_fittings as S
import station_kit as K

PLAT, SOFFIT, SLAB, CENTRE = 1.07, 4.22, 4.76, 7.0  # as in build_station_civic_center.py, which checks them
PLAT_0, PLAT_1 = 8029.5, 8237.0
COL_0, BAY, COL_W = 8037.5, 35 * K.FT, 0.86  # [FILM, 1966] 19 columns 35 ft apart; width over six frames
WELL_L = (4.5, 9.5)  # [FILM] every opening is this wide

STEPS_UP = 67  # [1966] 7 in risers: the concourse is 39 ft (11.9 m) over the platform
CONCOURSE = PLAT + STEPS_UP * S.RISER
MUNI_STEPS = 37  # [1966] risers to the Muni level, in two flights
MUNI = PLAT + MUNI_STEPS * S.RISER
MUNI_TOP = 11.3  # [1966] underside of the Muni level's ceiling
MUNI_RUN = C.flights_run(MUNI_STEPS)


class Bank(NamedTuple):
    """Two escalators side by side, one each side of the column at their opening."""
    tag: str
    foot: float
    d: int
    shut: float  # where the opening ends, metres from the foot: at the next column [FILM]
    pillar: int  # the column that goes up through the opening
    fence: tuple[float, float]  # the fence round the low space beneath, metres from the foot
    case: float  # the map cases beyond the fence


class Stairs(NamedTuple):
    """Two stairs side by side that climb opposite ways to the Muni level, with the next flights over them."""
    tag: str
    near_foot: float  # the stair on the Richmond-bound side
    near_d: int
    far_foot: float  # the other one, which climbs the other way
    opening: tuple[float, float]
    pillars: tuple[int, int]


BANKS = (Bank("b", 8126.3, -1, 13.7, 8, (5.1, 8.5), 8.75), Bank("c", 8161.9, 1, 13.9, 12, (4.7, 8.8), 9.1))  # [FILM, 1966, MAP]
ESC_L = ((4.65, 6.35), (7.65, 9.35))  # [FILM]
STAIRS = (Stairs("south", 8078.0, 1, 8092.3, (8079.75, 8090.6), (4, 5)),  # [FILM, 1966, MAP]
          Stairs("north", 8209.3, -1, 8195.2, (8196.95, 8207.55), (15, 16)))
NEAR_L, FAR_L = (4.6, 6.4), (7.6, 9.4)  # [FILM]
PARAPET = 0.85  # [FILM] solid steel parapets about 1 m over the steps
PARAPET_PAST = 0.92  # [FILM] they go on level past the foot
CLAD_DEEP, SIDE_HIGH = 1.75, 0.90  # [FILM] an escalator's steel sides, from this far below its steps to this far above
STAIR_DEEP = 0.9  # [FILM] underside of a stair below its steps
NEAR_CLOSED = 5.0  # [FILM] the near stairs are walled down to the floor this far from the foot
PATCH_BEFORE, PATCH_PAST = 1.9, 2.3  # [VIDEO 13.5 s, 246 s; PHOTO June 2026] the dark floor at each foot, along the track
SHEET = (1.22, 1.22)  # [VIDEO] steel sheets seam to seam, as steel_sheets.jpg is drawn (build_station_civic_center.SHEET_M)
SPOT_R, SPOTS = 0.11, (2.2, 4.3)  # [CABCAM 189.8 s] round lamps set in an escalator's underside, metres on from where it leaves the floor
ROOM_S, ROOM_L = 3.0, 1.3  # [GUESS] how much of the Muni level shows round an opening

# green signs before each foot: (s, middle across the platform) [FILM]
EXIT_SIGNS = ((8076.7, 5.5), (8093.5, 8.2), (8126.8, 5.7), (8161.4, 5.7), (8193.4, 8.2), (8210.4, 5.5))
DOUBLE_CASES = ((8053.5, 7.0), (8223.2, 6.6))  # [FILM, PHOTO] two sheets side by side, along the track
CASE_U = (1.47, 2.85)  # [FILM]
CASE_L = (5.5, 7.45)  # [FILM] the two cases beside each escalator bank

BRICK_S = 8233.6  # [FILM] face of the brick end room
LIFT_S, LIFT_L = 8236.2, (6.0, 8.0)  # [FILM] the lift's door, and the gap in the brick in front of it
PEN_S, PEN_L = 8231.0, (5.75, 8.25)  # [FILM] ribbed fence about 2 m high, from the gates to the brick
GATE_LONG = 1.5  # [FILM]
BRICK_TILE = (0.82, 0.30)  # brick.png holds 4 x 4 bricks of 8 x 2.7 in [PHOTO]


def column(i: int) -> float:
    return COL_0 + i * BAY


def plan(b: Bank) -> C.Plan:
    return C.climb_plan(b.foot, b.d, PLAT, SOFFIT, SLAB, CONCOURSE)._replace(shut_at=b.shut)


def patches() -> list[tuple[float, float]]:
    """Where dark terrazzo takes the place of the marble along the track: from before each foot to a little past it."""
    return sorted(tuple(sorted((foot - d * PATCH_BEFORE, foot + d * PATCH_PAST))) for foot, d in feet())


def feet() -> list[tuple[float, int]]:
    """Where each way up begins, and which way it climbs."""
    return [(b.foot, b.d) for b in BANKS] + [pair for t in STAIRS for pair in ((t.near_foot, t.near_d), (t.far_foot, -t.near_d))]


def openings() -> list[C.Box]:
    """Every hole in the platform's ceiling."""
    return [C.opening_box(plan(b), WELL_L) for b in BANKS] + [(t.opening, WELL_L, (SOFFIT - 0.02, SLAB + 0.2)) for t in STAIRS]


def both_ways(t: Stairs) -> tuple:
    """(name, foot, direction, across) of a pair's two stairs."""
    return ("near", t.near_foot, t.near_d, NEAR_L), ("far", t.far_foot, -t.near_d, FAR_L)


def nosing(x: float) -> float:
    """Height of a stair's steps x metres from its foot, level on its landing."""
    first = C.flight_plan(MUNI_STEPS)[0] * S.TREAD
    return PLAT + (min(x, first) + max(0.0, x - first - C.LANDING)) * S.RISER / S.TREAD


# ================================================================ escalators

def bank(st: K.Station, M, hall: dict, b: Bank, font) -> None:
    """[FILM] B has solid stainless balustrades, C black ones; both have deep steel undersides."""
    p = plan(b)
    look = M if b.tag == "b" else SimpleNamespace(**{**vars(M), "glass": M.trim})
    for k, l in enumerate(ESC_L):
        S.escalator(st, look, f"esc_{b.tag}_{k}", b.foot, b.d, l, CONCOURSE, u0=PLAT, glass=b.tag == "c")
        at = lambda x, up: (p.s(x), max(PLAT, p.line(x) + up))  # noqa: E731
        a, c = (S.ESC_LANDING + h / S.ESC_SLOPE for h in (0.7, CLAD_DEEP))
        under = [at(c, -CLAD_DEEP), at(19.0, -CLAD_DEEP)]  # to 19 m: there it has passed into the shaft's floor
        K.cross_prism(st, f"esc_{b.tag}_{k}_clad", [at(a, -0.7), *under, at(19.0, -0.7)], (l[0] + 0.01, l[1] - 0.01), M.clad, tile=SHEET)
        for j, past in enumerate(SPOTS):
            spot(st, M, f"esc_{b.tag}_{k}_spot_{j}", *at(c + past, -CLAD_DEEP), sum(l) / 2, b.d)
        sides = [(p.s(0.0), PLAT), *under, at(19.0, SIDE_HIGH), at(S.ESC_LANDING, SIDE_HIGH), at(0.0, SIDE_HIGH)]
        for j, x in enumerate((l[0] - 0.01, l[1] - 0.02)):
            K.cross_prism(st, f"esc_{b.tag}_{k}_side_{j}", sides, (x, x + 0.03), M.clad, tile=SHEET)
    C.climb_well(st, M, hall, f"well_{b.tag}", p, WELL_L, rim_mat=M.beam, font=font)
    pillar(st, M, b.pillar, 6.5)  # its top is behind the shaft's sloped ceiling
    bank_fence(st, M, b, p)
    s, name = p.s(b.case), f"case_{b.tag}"
    for k, l in enumerate(CASE_L):
        map_case(st, M, f"{name}_{k}", s, l, b.d)


def spot(st: K.Station, M, name: str, s: float, u: float, l: float, d: int) -> None:
    """A round lamp in an escalator's sloping underside: a steel ring and a lit lens, square to the slope."""
    import math
    from mathutils import Matrix
    centre = (st.x(s), l, u)
    for part, r, deep, mat in (("ring", SPOT_R + 0.025, 0.012, M.steel), ("lens", SPOT_R, 0.018, M.lightbox)):
        o = K.cylinder(st, f"{name}_{part}", s, l, (u - deep, u + 0.005), r, mat, 20, caps=True, crisp=part == "lens")
        o.data.transform(Matrix.Translation(centre) @ Matrix.Rotation(-d * math.atan(S.ESC_SLOPE), 4, "Y") @ Matrix.Translation([-v for v in centre]))


def bank_fence(st: K.Station, M, b: Bank, p: C.Plan) -> None:
    """[FILM] round the space too low to walk under: grey panels at B, bars at C."""
    (a, c), (l0, l1) = b.fence, (ESC_L[0][0], ESC_L[1][1])
    if b.tag == "c":
        S.well_fence(st, M.bars, "fence_c", [(p.s(a), l0), (p.s(c), l0), (p.s(c), l1), (p.s(a), l1)], PLAT, 1.0)
        return
    for k, l in enumerate((l0, l1)):
        K.box(st, f"fence_b_{k}", p.span(a, c), (l - 0.02, l + 0.02), (PLAT + 0.05, PLAT + 0.95), M.grey)
    K.box(st, "fence_b_end", p.span(c - 0.02, c + 0.02), (l0, l1), (PLAT + 0.05, PLAT + 0.95), M.grey)


def pillar(st: K.Station, M, i: int, top: float) -> None:
    """[FILM] where a column stands in an opening, it goes on up as a white pillar."""
    h = COL_W / 2
    K.box(st, f"pillar_{i:02d}", (column(i) - h, column(i) + h), (CENTRE - h, CENTRE + h), (SOFFIT - 0.02, top), M.beam, (2.0, 2.0), drop="z+")


# ================================================================ stairs

def stair(st: K.Station, M, name: str, foot: float, d: int, l: tuple[float, float], closed: float) -> None:
    """[FILM] one stair to the Muni level: red-brown steps between steel parapets, clad underneath.
    closed: how far from the foot the cladding stands on the floor."""
    C.flights(st, M, name, foot, d, l, PLAT, MUNI_STEPS, cheek=M.clad, cheek_up=PARAPET, rail=M.steel)
    for k, side in enumerate(((l[0], l[0] + 0.1), (l[1] - 0.1, l[1]))):
        K.box(st, f"{name}_newel_{k}", tuple(sorted((foot - d * PARAPET_PAST, foot))), side, (PLAT, PLAT + PARAPET + S.RISER), M.clad, drop="z-")
    first = C.flight_plan(MUNI_STEPS)[0] * S.TREAD
    bends = (first, first + C.LANDING, MUNI_RUN)
    lifts = 0.4 * S.TREAD / S.RISER
    outline = [(lifts, PLAT), (closed, PLAT), (closed + 1e-3, nosing(closed) - STAIR_DEEP), *((x, nosing(x) - STAIR_DEEP) for x in bends),
               *((x, nosing(x) - 0.4) for x in bends[::-1])]
    K.cross_prism(st, f"{name}_clad", [(foot + d * x, max(PLAT, u)) for x, u in outline], (l[0] + 0.01, l[1] - 0.01), M.clad, tile=SHEET)


def upper_stair(st: K.Station, M, name: str, foot: float, d: int, l: tuple[float, float], edge: float) -> None:
    """[1966] the next stair, from the Muni level to the concourse, over the first. Only its underside and its
    parapets can be seen from the platform, so it has no steps. edge: the end of the opening it lands at."""
    run = C.flights_run(STEPS_UP - MUNI_STEPS)
    slope = (CONCOURSE - MUNI) / run
    band = lambda lo, hi: [(foot + d * x, MUNI + x * slope + h) for x, h in ((0.0, lo), (run, lo), (run, hi), (0.0, hi))]  # noqa: E731
    K.cross_prism(st, f"{name}_slab", band(-0.35, 0.0), l, M.beam)
    for k, side in enumerate(((l[0] - 0.02, l[0] + 0.06), (l[1] - 0.06, l[1] + 0.02))):
        K.cross_prism(st, f"{name}_parapet_{k}", band(-0.15, 1.0), side, M.clad)
    K.box(st, f"{name}_landing", tuple(sorted((foot + d * run, edge))), l, (CONCOURSE - 0.35, CONCOURSE), M.beam, (2.0, 2.0))


def stairs(st: K.Station, M, hall: dict, t: Stairs) -> None:
    """Both stairs of a pair, the flights over them and the low fence under the open one."""
    s0, s1 = t.opening
    for way, foot, d, l in both_ways(t):
        name = f"stair_{t.tag}_{way}"
        stair(st, M, name, foot, d, l, NEAR_CLOSED if way == "near" else STAIR_DEEP * S.TREAD / S.RISER)
        edge = s1 if d > 0 else s0
        K.box(st, f"{name}_top", tuple(sorted((foot + d * MUNI_RUN, edge))), (l[0] - 0.1, l[1] + 0.1), (MUNI - 0.35, MUNI), M.beam, (2.0, 2.0))
        upper_stair(st, M, f"{name}_upper", foot + d * 0.2, d, l, edge)
        if way == "far":  # [FILM] bars where a head would meet the underside
            a, c = foot + d * 3.0, foot + d * 5.2
            S.well_fence(st, M.bars, f"{name}_fence", [(a, l[0] + 0.1), (c, l[0] + 0.1), (c, l[1] - 0.1), (a, l[1] - 0.1)], PLAT, 1.0)
        else:  # [FILM] two louvred steel panels in the closed end
            at = foot + d * NEAR_CLOSED
            for k, c in enumerate((l[0] + 0.48, l[1] - 0.48)):
                K.box(st, f"{name}_louvre_{k}", tuple(sorted((at, at + d * 0.03))), (c - 0.36, c + 0.36), (PLAT + 0.3, PLAT + 1.9), M.grey)
    for i in t.pillars:
        pillar(st, M, i, CONCOURSE + C.ROOM_HIGH)
    muni_level(st, M, hall, t)


def ring(st: K.Station, name: str, s: tuple, l: tuple, inner: tuple, u: float, look_u: float, mat) -> None:
    """A floor or ceiling at height u with the opening (s, l of inner) left out, seen from height look_u."""
    (a, b), (c, d), ((s0, s1), (l0, l1)) = s, l, inner
    for k, (p, q) in enumerate((((a, b), (c, l0)), ((a, b), (l1, d)), ((a, s0), (l0, l1)), ((s1, b), (l0, l1)))):
        C.sheet(st, f"{name}_{k}", [(p[0], q[0], u), (p[1], q[0], u), (p[1], q[1], u), (p[0], q[1], u)], (sum(p) / 2, sum(q) / 2, look_u), mat)


def upright(st: K.Station, name: str, s: tuple, l: tuple, u: tuple, mat) -> None:
    """Four walls round a box, seen from inside it."""
    mid = (sum(s) / 2, sum(l) / 2, sum(u) / 2)
    corners = [(s[0], l[0]), (s[1], l[0]), (s[1], l[1]), (s[0], l[1])]
    for k, (p, q) in enumerate(zip(corners, corners[1:] + corners[:1])):
        C.sheet(st, f"{name}_{k}", [(*p, u[0]), (*q, u[0]), (*q, u[1]), (*p, u[1])], mid, mat)


def muni_level(st: K.Station, M, hall: dict, t: Stairs) -> None:
    """[1966] the opening's shaft, the lit Muni level round it [GUESS: its looks], and the shaft on to the concourse."""
    s, l, name = t.opening, WELL_L, f"muni_{t.tag}"
    C.rim(st, name, (s, l, (SOFFIT - 0.02, SLAB)), SLAB, M.beam)
    upright(st, f"{name}_shaft", s, l, (SLAB, MUNI), hall["wall"])
    for k, ll in enumerate(l):  # the parapet along the opening
        C.sheet(st, f"{name}_guard_{k}", [(s[0], ll, MUNI), (s[1], ll, MUNI), (s[1], ll, MUNI + C.GUARD), (s[0], ll, MUNI + C.GUARD)],
                (sum(s) / 2, CENTRE, MUNI), M.steel)
    rs, rl = (s[0] - ROOM_S, s[1] + ROOM_S), (l[0] - ROOM_L, l[1] + ROOM_L)
    ring(st, f"{name}_floor", rs, rl, (s, l), MUNI, MUNI + 1.0, hall["floor"])
    ring(st, f"{name}_ceiling", rs, rl, (s, l), MUNI_TOP, MUNI, hall["ceiling"])
    upright(st, f"{name}_wall", rs, rl, (MUNI, MUNI_TOP), hall["wall"])
    for k, ll in enumerate((l[0] - ROOM_L / 2, l[1] + ROOM_L / 2)):
        D.fluorescent(st, f"{name}_lamps_{k}", (rs[0] + 0.4, rs[1] - 0.4), ll, MUNI_TOP, hall["rim"], hall["lamp"], pitch=1.9, width=0.30)
        for j, x in enumerate((s[0] - 1.0, sum(s) / 2, s[1] + 1.0)):
            K.bake_lamp(st, f"L_{name}_{k}_{j}", "AREA", (st.x(x), ll, MUNI_TOP - 0.15), 200.0, (1.0, 0.95, 0.88), size=1.0)
    C.box_well(st, hall, f"{name}_upper", s, l, (MUNI_TOP, CONCOURSE + C.ROOM_HIGH), watts=260.0)


# ================================================================ map cases and the lift

def map_case(st: K.Station, M, name: str, s: float, l: float, face: int) -> None:
    """[FILM] a steel case on one leg across the platform, its lit map facing `face` along the track."""
    half = 0.68
    K.box(st, f"{name}_frame", (s - 0.09, s + 0.09), (l - half, l + half), CASE_U, M.steel)
    K.box(st, f"{name}_leg", (s - 0.07, s + 0.07), (l - 0.12, l + 0.12), (PLAT, CASE_U[0]), M.steel, drop="z- z+")
    wide, high = 2 * half - 0.12, CASE_U[1] - CASE_U[0] - 0.12
    K.picture(st, f"{name}_map", (st.x(s) + face * 0.095, l - face * wide / 2, CASE_U[1] - 0.06), (0, face * wide, 0), (0, 0, -high), M.ads, uv=M.map_uv)


def double_case(st: K.Station, M, name: str, s: float, l: float) -> None:
    """[FILM, PHOTO] two sheets side by side in one steel case on two legs, on both of its long faces."""
    K.box(st, f"{name}_frame", (s - 1.25, s + 1.25), (l - 0.10, l + 0.10), CASE_U, M.steel)
    for k, x in enumerate((s - 0.65, s + 0.65)):
        K.box(st, f"{name}_leg_{k}", (x - 0.12, x + 0.12), (l - 0.07, l + 0.07), (PLAT, CASE_U[0]), M.steel, drop="z- z+")
        for out in (-1, 1):
            K.picture(st, f"{name}_sheet_{k}_{out}", (st.x(x + out * 0.56), l + out * 0.105, CASE_U[1] - 0.10), (-out * 1.12, 0, 0),
                      (0, 0, CASE_U[0] - CASE_U[1] + 0.20), M.ads, uv=M.map_uv if (k == 0) == (out < 0) else M.emblem_uv)


def lift(st: K.Station, M, hall: dict, font) -> None:
    """[FILM, MAP, PHOTO] the lift in the brick end room, with a ribbed fence and fare gates across its front."""
    y = MS.Layout(PLAT, SOFFIT, SLAB, CENTRE, (0.0, 0.0), ())
    look = SimpleNamespace(**vars(M), plain_steel=M.steel, enclosure=M.brick)
    MS.lift_lobby(st, look, hall, y, (BRICK_S + 0.4, LIFT_S), LIFT_L, font, gates=False)
    K.box(st, "lift_lintel", (BRICK_S - 0.02, BRICK_S - 0.01), LIFT_L, (PLAT + 2.9, SLAB), M.brick, BRICK_TILE)
    for k, l in enumerate(PEN_L):
        S.well_fence(st, M.steel, f"pen_{k}", [(PEN_S, l), (BRICK_S, l)], PLAT, 2.0)
    (l0, l1), gate = PEN_L, (PEN_S, PEN_S + GATE_LONG)  # two lanes between three cabinets; their sizes [GUESS] from BART's new gates
    for k, l in enumerate((l0 + 0.16, CENTRE, l1 - 0.16)):
        K.bevelled(K.box(st, f"gate_{k}", gate, (l - 0.13, l + 0.13), (PLAT, PLAT + MS.GATE_HIGH), M.steel, drop="z-"), 0.02)
        K.box(st, f"gate_{k}_light", (gate[0] - 0.01, gate[0]), (l - 0.06, l + 0.06), (PLAT + 0.78, PLAT + 0.90), M.green, crisp=True)
    for k, (a, b) in enumerate(((l0 + 0.29, CENTRE - 0.13), (CENTRE + 0.13, l1 - 0.29))):
        K.box(st, f"gate_flap_{k}", (gate[0] + 0.74, gate[0] + 0.76), (a, b), (PLAT + 0.15, PLAT + 1.75), M.glass, crisp=True)
    market_signs.elevator(st, M, "civic_center", "elevator_sign", BRICK_S - 0.02 - market_signs.W.CASE_HALF, CENTRE, 3.85)


def build(st: K.Station, M, font) -> None:
    """All of it. The openings must have been cut already (C.cut_openings with openings()).
    M also needs map_uv and emblem_uv, places in the advert atlas."""
    hall = {**C.materials(), "wall": K.material("hall_wall", (0.52, 0.49, 0.45), 0.8)}  # [FILM] mid grey-beige in the openings
    for b in BANKS:
        bank(st, M, hall, b, font)
    for t in STAIRS:
        stairs(st, M, hall, t)
    for k, (s, l) in enumerate(DOUBLE_CASES):
        double_case(st, M, f"double_case_{k}", s, l)
    lift(st, M, hall, font)


def obstacles() -> list[tuple[float, float, float, float]]:
    """Floor boxes (s0, s1, l0, l1) that people walk round, for the simulator's people (benches, columns and
    gates apart): each climb as far as a head would meet its underside."""
    out = []
    for b in BANKS:
        s = plan(b).span(-0.3, b.case + 0.1)
        out.append((*s, ESC_L[0][0], ESC_L[1][1]))
    for t in STAIRS:
        for way, foot, d, l in both_ways(t):
            out.append((*sorted((foot - d * PARAPET_PAST, foot + d * 5.3)), *l))
    out += [(s - 1.3, s + 1.3, l - 0.15, l + 0.15) for s, l in DOUBLE_CASES]
    return [tuple(round(v, 2) for v in box) for box in out + [(PEN_S, BRICK_S, *PEN_L)]]


def self_check() -> None:
    """The plan against the film's openings, and that no shaft, room or column stands in another's way."""
    assert abs(CONCOURSE - PLAT - 11.9) < 0.05 and C.flight_plan(MUNI_STEPS) == [19, 18]
    spans = sorted(s for s, _, _ in openings())
    assert all(a[1] + 0.44 < b[0] for a, b in zip(spans, spans[1:])) and PLAT_0 < spans[0][0] and spans[-1][1] < PLAT_1, spans
    rooms = [plan(b).span(plan(b).hall_at - C.ROOM_BEHIND, plan(b).top + C.ROOM_PAST) for b in BANKS]
    rooms = sorted(rooms + [(t.opening[0] - ROOM_S, t.opening[1] + ROOM_S) for t in STAIRS])
    assert all(a[1] < b[0] for a, b in zip(rooms, rooms[1:])), rooms
    for t in STAIRS:
        for _, foot, d, _ in both_ways(t):
            s0, s1 = t.opening
            assert s0 < foot + d * MUNI_RUN < s1, "a stair's top step is inside its opening"
            into = (s0 - foot if d > 0 else foot - s1)
            assert SOFFIT - nosing(into) > 1.9, "head room under the opening's edge"
    assert abs(nosing(MUNI_RUN) - MUNI) < 1e-6
    assert all(a[1] < b[0] for a, b in zip(patches(), patches()[1:])) and len(patches()) == 6
    for s0, s1, l0, l1 in obstacles():
        assert l0 > 1.69 + 2.0 and l1 < 2 * CENTRE - 1.69 - 2.0, "2 m of platform beside everything"
    for l0, l1 in (*ESC_L, NEAR_L, FAR_L):
        assert l1 < CENTRE - COL_W / 2 or l0 > CENTRE + COL_W / 2, "no column stands in a climb's way"
    print("civic_center_climbs: self-check passed")


if __name__ == "__main__":
    self_check()
