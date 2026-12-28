"""Balboa Park's ways up from the platform to the concourse: two stairs, two escalators and the lift, all on the
middle of the island, each through its own opening in the deck. Called by build_station_balboa_park.py.

The concourse the climbs lead to is balboa_concourse.py; the sources behind [FILM], [PLAN] and the rest are listed in balboa_dims.py.

Self-check, no Blender needed: python3 blender/balboa_climbs.py
"""
from __future__ import annotations

from typing import NamedTuple

import balboa_dims as B
import balboa_hall as H
import station_concourse as C
import station_escalator as E
import station_fittings as S
import station_kit as K
from balboa_dims import CENTRE, CONCOURSE, PLAT

WIDE = (3.80, 5.40)  # [FILM] outer faces of every climb and its walls, 1.6 m apart
WELL_L = (3.60, 5.60)  # the openings, a hand's width clear of them [GUESS]
TRUSS = 0.72  # the walls under an escalator stop just inside its cladding (station_fittings: 0.75 under the steps)


class Climb(NamedTuple):
    name: str
    foot: float
    d: int  # +1 climbs north
    wall_to: float  # s where the stone wall that closes the low space under it ends


STAIRS = (Climb("stair_1", 334.5, 1, 339.5),  # [FILM] foot 334.0, frames 26759 and 26776; [CABCAM] red_south f0588
          Climb("stair_2", 395.0, 1, 399.9))  # [FILM] frames 26864 and 26888
ESCALATORS = (Climb("escalator_1", 374.5, 1, 383.5),  # [FILM] frames 26816 and 26840
              Climb("escalator_2", 434.0, -1, 426.5))  # [FILM] frames 26915 and 26944 (+- 1.5 m); [PHOTO] platforms 2 and 3
FLIGHT = 18  # [SRC] risers in each of a stair's two flights: 12 ft at most between landings (CBC 1011.8)
TREADS_RUN = FLIGHT * S.TREAD
LIFT = ((349.3, 352.2), (3.90, 5.30))  # [FILM] frames 26792 and 26816: brushed steel below, dark concrete above
LIFT_STEEL = 3.9  # [FILM]
LIFT_CABINET = ((352.2, 356.2), 2.95)  # [FILM] a lower steel block behind the lift, and its top
STAIR_1_POSTS = (342.7, (3.95, 5.25))  # [FILM] two square posts under the upper flight
PIER = (426.5, 427.4)  # [FILM] the stone pier at the high end of escalator 2, with the system map on it


def stair_top(c: Climb) -> float:
    return c.foot + c.d * (2 * TREADS_RUN + C.LANDING)


def plan(c: Climb) -> C.Plan:
    """For an escalator: where its opening begins and ends."""
    return C.climb_plan(c.foot, c.d, PLAT, B.CEIL_BEAM, B.CEIL, CONCOURSE)


def openings() -> dict[str, C.Box]:
    """What each climb takes out of the deck, from under its beams to over the concourse floor. A stair's
    opening starts where a head would meet the beams; stair 1's runs out of the low ceiling's south edge, so it
    climbs in from the open trench as the plan draws it, between two walls."""
    u = (B.CEIL_BEAM - 0.02, CONCOURSE + 0.02)
    clear = (B.CEIL_BEAM - C.HEADROOM - PLAT) / (S.RISER / S.TREAD)
    out = {c.name: ((c.foot + clear, stair_top(c)), WELL_L, u) for c in STAIRS}
    out["stair_1"] = ((B.LOW_FROM - 0.4, stair_top(STAIRS[0])), WELL_L, u)
    for c in ESCALATORS:
        p = plan(c)
        out[c.name] = (p.span(p.open_at, p.top), WELL_L, u)
    return out


def rims(st: K.Station, M) -> None:
    """Concrete beams round each opening, deep enough to show the thickness of the concourse floor, and picket railings on
    their kerbs upstairs, open at the top step [PLAN: three sides; PHOTO September 2017, October 2026: the railings]."""
    up = {c.name: c.d for c in (*STAIRS, *ESCALATORS)}
    for name, ((s0, s1), (l0, l1), (u0, _)) in openings().items():
        wide, top = 0.22, CONCOURSE + H.KERB
        far_low = up[name] < 0  # the top step is at the opening's south end
        for k, l in enumerate(((l0 - wide, l0), (l1, l1 + wide))):
            K.long_box(st, f"{name}_rim_{k}", (s0, s1), l, (u0, top), M.cast, B.CAST_TILE)
            H.railing(st, M, f"{name}_guard_{k}", (s0, s1), sum(l) / 2 - 0.012, 1 if k == 0 else -1)
        for k, s in enumerate(((s0 - wide, s0), (s1, s1 + wide))):
            if name == "stair_1" and k == 0:
                continue  # it opens out of the deck's edge
            at_top_step = (k == 0) == far_low
            K.box(st, f"{name}_rim_end_{k}", s, (l0 - wide, l1 + wide), (u0, CONCOURSE - 0.01 if at_top_step else top), M.cast, B.CAST_TILE)
            if not at_top_step:
                H.railing_across(st, M, f"{name}_guard_end", sum(s) / 2, (l0 - wide / 2, l1 + wide / 2))


def stair(st: K.Station, M, c: Climb, tread) -> None:
    """[FILM] two flights with a landing between them: the lower one's stone sides run down to the floor, the
    upper one is open underneath."""
    look = {"cheek": M.stone, "cheek_up": 0.30, "rail": M.galv}
    parts = _parts(M, tread)
    mid_u = PLAT + FLIGHT * S.RISER
    end = S.stair(st, parts, f"{c.name}_low", c.foot, c.d, WIDE, mid_u - C.EPS, u0=PLAT, base=True, **look)
    flat = (end, end + C.LANDING)
    inside = (WIDE[0] + 0.05, WIDE[1] - 0.05)  # the slab ends inside its cheeks, in neither of their faces
    K.box(st, f"{c.name}_landing", flat, inside, (mid_u - 0.30, mid_u), M.stone, B.STONE_TILE)
    for k, l in enumerate(((WIDE[0], WIDE[0] + 0.1), (WIDE[1] - 0.1, WIDE[1]))):
        K.box(st, f"{c.name}_landing_cheek_{k}", flat, l, (mid_u - 0.35, mid_u + 0.30 + S.RISER), M.stone, B.STONE_TILE)
        rail = mid_u + S.STAIR_RAIL + S.RISER
        K.pipe(st, f"{c.name}_landing_rail_{k}", [(st.x(flat[0]), sum(l) / 2, rail), (st.x(flat[1]), sum(l) / 2, rail)], 0.024, M.galv)
    S.stair(st, parts, f"{c.name}_high", flat[1], c.d, WIDE, CONCOURSE - C.EPS, u0=mid_u, **look)


def _parts(M, tread):
    """station_fittings' names for this station's materials."""
    from types import SimpleNamespace
    return SimpleNamespace(**{**vars(M), "stair": tread, "dark": M.trim, "steel": M.galv, "fascia": M.stone, "handrail": M.galv})


def escalator(st: K.Station, M, c: Climb, side) -> None:
    """[FILM][PHOTO platform 2] broad steel balustrades with round ends, steel hoops that keep people from
    walking into its foot, a grating in the floor, and a stone wall that closes the low space under it."""
    E.steel_escalator(st, E.look(side=side, bright=M.galv, box=M.galv, panel=M.galv, steps="steel_step"), c.name, c.foot, c.d, WIDE, CONCOURSE, PLAT)
    p = plan(c)
    under = lambda x: p.line(x) - TRUSS  # noqa: E731
    far = abs(c.wall_to - c.foot)
    start = S.ESC_LANDING + (TRUSS + 0.02) / S.ESC_SLOPE  # where the truss leaves the floor
    K.cross_prism(st, f"{c.name}_wall", [(p.s(start), PLAT), (p.s(far), PLAT), (p.s(far), under(far)), (p.s(start), under(start))],
                  (WIDE[0] + 0.03, WIDE[1] - 0.03), M.stone, B.STONE_TILE)
    for k, l in enumerate((WIDE[0] - 0.12, WIDE[1] + 0.12)):
        x = [st.x(p.s(v)) for v in (-0.35, 0.75)]
        K.pipe(st, f"{c.name}_hoop_{k}", [(x[0], l, PLAT), (x[0], l, PLAT + 0.95), (x[1], l, PLAT + 0.95), (x[1], l, PLAT)], 0.024, M.galv)
    K.box(st, f"{c.name}_grating", p.span(-2.0, -E.PLATE_OUT), (WIDE[0], WIDE[1]), (PLAT, PLAT + 0.008), M.grey, drop="z-")


def louvre(st: K.Station, M) -> None:
    """[FILM] frame 26840: a small vent low in the wall under escalator 1."""
    for k in range(4):
        for j, l in enumerate(((WIDE[0] + 0.01, WIDE[0] + 0.03), (WIDE[1] - 0.03, WIDE[1] - 0.01))):
            K.box(st, f"louvre_{j}_{k}", (382.0, 382.6), l, (1.45 + 0.09 * k, 1.50 + 0.09 * k), M.trim)


def lift(st: K.Station, M) -> None:
    """[FILM][PLAN] the lift's shaft, whole from the platform to the concourse's ceiling (the plan takes it on to the
    street), its door to the south, and the steel cabinet behind it."""
    (a, b), (l0, l1) = LIFT
    K.box(st, "lift_steel", (a, b), (l0, l1), (PLAT, LIFT_STEEL), M.galv, drop="z-")
    K.box(st, "lift_shaft", (a + 0.04, b - 0.04), (l0 + 0.04, l1 - 0.04), (LIFT_STEEL, B.DECK_UNDER), M.cast, B.CAST_TILE, drop="z- z+")
    for tag, u in (("platform", PLAT), ("concourse", CONCOURSE)):
        K.box(st, f"lift_frame_{tag}", (a - 0.02, a + 0.02), (CENTRE - 0.60, CENTRE + 0.60), (u, u + 2.25), M.trim, drop="z- x+")
        for k, (p, q) in enumerate(((-0.53, -0.005), (0.005, 0.53))):
            K.box(st, f"lift_door_{tag}_{k}", (a - 0.03, a), (CENTRE + p, CENTRE + q), (u + 0.02, u + 2.15), M.paint, drop="x+")
    K.box(st, "lift_call", (a - 0.03, a), (l0 + 0.06, l0 + 0.15), (PLAT + 0.95, PLAT + 1.25), M.trim, drop="x+")
    (c, d), top = LIFT_CABINET
    K.box(st, "lift_cabinet", (c, d), (l0, l1), (PLAT, top), M.galv, drop="z- x-")
    K.box(st, "lift_cabinet_base", (a - 0.01, d + 0.01), (l0 - 0.01, l1 + 0.01), (PLAT, PLAT + 0.10), M.trim, drop="z- z+")
    for k in range(1, 4):  # the cabinet's doors
        s = c + k * (d - c) / 4
        K.box(st, f"lift_seam_{k}", (s - 0.008, s + 0.008), (l0 - 0.004, l1 + 0.004), (PLAT + 0.10, top - 0.02), M.trim, drop="z- z+")


def posts(st: K.Station, M) -> None:
    """[FILM] what holds the high ends up: two posts under stair 1, the pier under stair 2 (its north face a metal
    panel) and the pier under escalator 2, which carries the map."""
    s, ls = STAIR_1_POSTS
    for k, l in enumerate(ls):
        K.box(st, f"stair_1_post_{k}", (s - 0.13, s + 0.13), (l - 0.13, l + 0.13), (PLAT, 5.05), M.stone, B.STONE_TILE, drop="z- z+")
    K.box(st, "stair_2_panel", (400.02, 400.10), (CENTRE - 0.62, CENTRE + 0.62), (PLAT, PLAT + 2.4), M.galv, drop="z- x-")
    a, b = PIER
    K.box(st, "pier", (a, b), (WIDE[0] - 0.015, WIDE[1] + 0.015), (PLAT, 3.75), M.stone, B.STONE_TILE, drop="z-")  # just outside the balustrades that end in it


def build(st: K.Station, M) -> None:
    """All of it. The openings must have been cut already (station_concourse.cut_openings with openings())."""
    rims(st, M)
    for c, tread in zip(STAIRS, (M.stone, M.terracotta)):  # [FILM] pale treads on the first, red-brown on the second
        stair(st, M, c, tread)
    for c, side in zip(ESCALATORS, (M.stone, M.galv)):  # [FILM] pale sides on the first, steel on the second
        escalator(st, M, c, side)
    louvre(st, M)
    lift(st, M)
    posts(st, M)


def self_check() -> None:
    """The climbs meet the concourse, fit the film, and do not stand in each other's way."""
    for c in ESCALATORS:
        p = plan(c)
        assert not p.deep and abs(p.line(p.top) - CONCOURSE) < 1e-6, p
        assert p.line(abs(c.wall_to - c.foot)) - TRUSS < B.CEIL_BEAM, "the wall under it stays below the beams"
    assert abs(PLAT + 2 * FLIGHT * S.RISER - CONCOURSE) < 1e-6 and FLIGHT * S.RISER <= C.MAX_RISE
    assert abs(STAIRS[0].foot + TREADS_RUN - STAIRS[0].wall_to) < 0.3, "[FILM] where stair 1's stone sides end"
    spans = sorted([(min(c.foot, stair_top(c)), max(c.foot, stair_top(c))) for c in STAIRS]
                   + [plan(c).span(-0.6, plan(c).top) for c in ESCALATORS] + [(LIFT[0][0], LIFT_CABINET[0][1])])
    assert all(a[1] + 1.2 < b[0] for a, b in zip(spans, spans[1:])), spans
    for (s0, s1), _, _ in openings().values():
        assert B.LOW_FROM - 0.5 < s0 < s1 < B.DECK_END
    print("balboa_climbs: self-check passed")


if __name__ == "__main__":
    self_check()
