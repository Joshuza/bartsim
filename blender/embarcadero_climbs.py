"""Embarcadero's ways up from the platform: four banks of an escalator beside a stair, the lift in the
middle, and a stair that doubles back at each platform end. Called by build_station_embarcadero.py.

Sources:
  [FILM]   cab film frames 46092 to 46510, measured with station_film.py on the platform floor and the
           ceiling line (+- 0.5 m along the track, 0.3 m across).
  [CABCAM] BART's 2025 Cab Cam at the stop both ways, at 1080p (videos yYVpPqd66FA and 75uZBphGvhE).
  [MAP]    BART's station map of Embarcadero (bart.gov, 2019): plan and section. It agrees with the film
           within about 2 m, and bart.gov/about/planning/sf-escalators counts four platform escalators.
  [PHOTO]  "Antioch-bound train at Embarcadero station, July 2020", Wikimedia Commons.
  [GUESS]  not visible in any of these.

Imported by build_station_embarcadero.py. Its check runs without Blender: python3 blender/embarcadero_climbs.py
"""
from __future__ import annotations

import station_concourse as C
import station_fittings as S
import station_doors as Doors
import station_kit as K
from station_kit import IN

PLAT, SOFFIT, SLAB, CENTRE = 1.09, 3.95, 4.62, 5.65  # as in build_station_embarcadero.py, which checks them
PLAT_0, PLAT_1 = 10133.5, 10339.9

# [FILM] foot of each bank's escalator and the way it climbs; [MAP] the two south banks climb south-west
BANKS = (("a", 10172.0, -1), ("b", 10190.4, -1), ("c", 10274.2, 1), ("d", 10298.0, 1))
ESC_L, STAIR_L = (4.10, 5.90), (6.00, 7.40)  # [FILM] for a bank that climbs +s; the others are turned half round
WELL_L = (3.05, 8.25)  # [FILM] the beams beside the openings stand at l 2.9 and 8.4
STEPS_UP = 56  # 7 in risers to the concourse, which passes over the Muni level [MAP section]; its height (9.96 m) a [GUESS] from the map
CONCOURSE = PLAT + STEPS_UP * S.RISER
HEADROOM = 1.9  # [FILM] the openings start 3.3 m after the foot
ROOM_D = (6.0, 9.8)  # [FILM] a closed steel room under bank D, s 10304 to 10307.8; top about u 3.4
# [FILM data/stations/climbs_1215/emb_side.jpg] two dark upright panels in the room's low end, and a single rail in front of it
# with a post at each end; places read against the standing people, +- 0.3 m
ROOM_D_PANELS, ROOM_D_RAIL = (5.40, 6.40), 5.0
MAP_CASES = (("a", 10.5, (4.80, 6.00)), ("b", 10.4, (4.80, 6.00)), ("c", 10.5, (5.30, 6.50)))  # [FILM] A's and B's; C's a [GUESS]

LIFT = ((10232.5, 10236.3), (4.25, 7.05))  # [FILM]
LIFT_OPEN = ((10230.0, 10237.0), (3.2, 8.1))  # [FILM] the dark opening round it
LIFT_TOP = 9.0  # [GUESS] only the dark below it shows
PEN_S, PEN_L = (10228.5, 10232.5), (4.20, 7.10)  # [FILM] ribbed steel fence, about 2 m high, in front of the lift
GATES_S = (10226.2, 10227.9)  # [FILM] the fare gates at its south end

# [FILM] the north end stair; the south one is the same turned half round [MAP]
END_STEP = (7.5 * IN, 10 * IN)  # [FILM] climbs about 0.75 m a metre
END_FOOT, END_L1, END_L2 = 10329.4, (6.30, 7.50), (4.20, 5.40)
END_RISERS = 17  # to the landing, whose underside is at u 3.9
END_BACK = 35  # from the landing to the concourse
END_LANDING = (10333.7, 10336.0)
END_OPEN = ((10330.4, 10336.4), WELL_L)  # start [FILM]; width as the banks'
END_POSTS = ((10329.7, 10332.3), (3.90, 7.60))  # [FILM] s; across: just outside the flights, the second read as 7.25 in the film, which is on the steps
END_U = PLAT + END_RISERS * END_STEP[0]


def turned(s: float) -> float:
    """The same place at the other end of the platform."""
    return PLAT_0 + PLAT_1 - s


def turned_l(l: tuple[float, float]) -> tuple[float, float]:
    return 2 * CENTRE - l[1], 2 * CENTRE - l[0]


def plan(foot: float, d: int) -> C.Plan:
    return C.climb_plan(foot, d, PLAT, SOFFIT, SLAB, CONCOURSE, headroom=HEADROOM, stair=STEPS_UP)


def lanes(d: int) -> tuple[tuple[float, float], tuple[float, float]]:
    """Escalator and stair, across the platform."""
    return (ESC_L, STAIR_L) if d > 0 else (turned_l(ESC_L), turned_l(STAIR_L))


def feet() -> list[tuple[float, int]]:
    """Where each way up begins, and which way it climbs."""
    return [(foot, d) for _, foot, d in BANKS] + [(END_FOOT, 1), (turned(END_FOOT), -1)]


def openings() -> list[C.Box]:
    """Every hole in the platform's ceiling."""
    u = (SOFFIT - 0.02, SLAB + 0.2)
    (s0, s1), l = END_OPEN
    return [C.opening_box(plan(foot, d), WELL_L) for _, foot, d in BANKS] + [
        (*LIFT_OPEN, u), ((s0, s1), l, u), ((turned(s1), turned(s0)), turned_l(l), u)]


def bank(st: K.Station, M, hall: dict, tag: str, foot: float, d: int, font) -> None:
    """[FILM, PHOTO] an escalator with solid stainless sides and a stair beside it, open underneath."""
    p, (esc_l, stair_l) = plan(foot, d), lanes(d)
    S.escalator(st, M, f"esc_{tag}", foot, d, esc_l, CONCOURSE, u0=PLAT, glass=False)
    ribbed_plate(st, M, f"esc_{tag}_comb")
    start = foot + d * C.stair_start(p, STEPS_UP)  # so that both reach the top together
    C.flights(st, M, f"stair_{tag}", start, d, stair_l, PLAT, STEPS_UP, cheek=M.steel, cheek_up=0.75, rail=M.trim)
    past = 3.0 if tag == "a" else C.ROOM_PAST  # the south end stair's shaft stands just beyond A's room
    C.climb_well(st, M, hall, f"well_{tag}", p, WELL_L, rim_mat=M.island, font=font, past=past)
    under_bank(st, M, tag, p, (min(esc_l[0], stair_l[0]), max(esc_l[1], stair_l[1])))


def ribbed_plate(st: K.Station, M, name: str) -> None:
    """The plate at an escalator's foot, with ribs along the climb every 5 cm [SRC ASME A17.1: grooved; pitch
    widened so that it shows]. Plain, it read as a blank white sheet."""
    mesh = next(o for o in K.station_objects(st) if o.name == f"{st.key}_{name}").data
    mesh.materials[0] = M.steps
    for loop in mesh.uv_layers.active.data:
        along, across = loop.uv
        loop.uv = (across / 0.05, along)


def under_bank(st: K.Station, M, tag: str, p: C.Plan, l: tuple[float, float]) -> None:
    """What stands in the low space under a bank: guard rails [FILM], and D's closed steel room [FILM]."""
    if tag == "d":
        a, b = ROOM_D
        top = [(p.s(a), p.line(a) - 0.80), (p.s(a + 0.95), 3.4), (p.s(b), 3.4)]
        K.cross_prism(st, "room_d", [(p.s(a), PLAT), *top, (p.s(b), PLAT)], l, M.room_steel)
        Doors.door(st, M, "room_d_door", (p.s(b), CENTRE, PLAT), 1 if p.s(b + 1.0) > p.s(b) else -1, M.room_door, Doors.PLAIN, across=True, high=2.04)
        for k, x in enumerate((7.2, 8.5)):
            K.box(st, f"room_d_seam_{k}", p.span(x - 0.006, x + 0.006), (l[0] - 0.004, l[1] + 0.004), (PLAT, 2.9), M.trim, drop="z- z+")
        K.box(st, "room_d_foot", p.span(a - 0.006, b), (l[0] - 0.006, l[1] + 0.006), (PLAT, PLAT + 0.05), M.trim, drop="z- z+")
        for k, c in enumerate(ROOM_D_PANELS):
            K.box(st, f"room_d_panel_{k}", p.span(a - 0.012, a), (c - 0.22, c + 0.22), (PLAT + 0.15, PLAT + 1.55), M.room_door)
        rail = p.span(ROOM_D_RAIL - 0.02, ROOM_D_RAIL + 0.02)
        K.box(st, "room_d_rail", rail, (l[0] + 0.05, l[1] - 0.05), (PLAT + 0.96, PLAT + 1.0), M.steel)
        for k, c in enumerate((l[0] + 0.07, (l[0] + l[1]) / 2, l[1] - 0.07)):
            K.box(st, f"room_d_rail_post_{k}", rail, (c - 0.02, c + 0.02), (PLAT, PLAT + 0.96), M.steel, drop="z- z+")
        return
    ends = (3.0, 6.9)  # where a head would hit the underside
    for k, side in enumerate((l[0] + 0.1, l[1] - 0.1)):
        for j, u in enumerate((PLAT + 0.55, PLAT + 1.0)):
            K.pipe(st, f"under_{tag}_rail_{k}_{j}", [(st.x(p.s(ends[0])), side, u), (st.x(p.s(ends[1])), side, u)], 0.022, M.steel)
        for j, x in enumerate((4.3, 5.6, ends[1])):
            K.cylinder(st, f"under_{tag}_post_{k}_{j}", p.s(x), side, (PLAT, PLAT + 1.0), 0.022, M.steel, 6)
    K.pipe(st, f"under_{tag}_rail_end", [(st.x(p.s(ends[1])), l[0] + 0.1, PLAT + 1.0), (st.x(p.s(ends[1])), l[1] - 0.1, PLAT + 1.0)], 0.022, M.steel)


def map_cases(st: K.Station, M, map_uv: tuple[float, float, float, float]) -> None:
    """[FILM] free-standing lit cases on legs under the high ends of the banks, read from both ways."""
    feet = {tag: (foot, d) for tag, foot, d in BANKS}
    for tag, x, places in MAP_CASES:
        s = feet[tag][0] + feet[tag][1] * x
        for k, l in enumerate(places):
            name = f"case_{tag}_{k}"
            K.box(st, f"{name}_frame", (s - 0.08, s + 0.08), (l - 0.55, l + 0.55), (PLAT + 0.70, PLAT + 2.15), M.trim)
            for j, leg in enumerate((l - 0.50, l + 0.50)):
                K.box(st, f"{name}_leg_{j}", (s - 0.03, s + 0.03), (leg - 0.03, leg + 0.03), (PLAT, PLAT + 0.70), M.trim, drop="z- z+")
            for j, f in enumerate((-1, 1)):
                K.picture(st, f"{name}_face_{j}", (st.x(s) + f * 0.085, l - f * 0.49, PLAT + 2.09), (0, f * 0.98, 0), (0, 0, -1.33), M.ads, uv=map_uv)


def lift(st: K.Station, M, hall: dict, poster_uv) -> None:
    """[FILM, MAP] the platform lift: a stainless shaft through the ceiling, its fenced waiting space and gates."""
    (a, b), (l0, l1) = LIFT
    K.box(st, "lift", (a, b), (l0, l1), (PLAT, LIFT_TOP), M.steel, (1.5, 1.5), drop="z- z+")
    K.box(st, "lift_base", (a - 0.01, b + 0.01), (l0 - 0.01, l1 + 0.01), (PLAT, PLAT + 0.10), M.trim, drop="z- z+")
    for k, s in enumerate((a + 0.95, a + 1.9, a + 2.85)):
        K.box(st, f"lift_seam_{k}", (s - 0.006, s + 0.006), (l0 - 0.004, l1 + 0.004), (PLAT + 0.1, SLAB), M.trim, drop="z- z+")
    Doors.door(st, M, "lift_door", (a, CENTRE, PLAT), -1, M.grey, Doors.LIFT, across=True, wide=1.07, high=2.13, frame=M.trim)
    K.box(st, "lift_ad_frame", (b, b + 0.04), (CENTRE - 0.70, CENTRE + 0.70), (1.75, 3.25), M.trim, drop="x-")
    K.picture(st, "lift_ad", (st.x(b) + 0.045, CENTRE - 0.64, 3.19), (0, 1.28, 0), (0, 0, -1.38), M.ads, uv=poster_uv(17))
    C.box_well(st, hall, "lift_well", *LIFT_OPEN, (SLAB, LIFT_TOP), wall=M.dark)
    C.rim(st, "lift_open", (*LIFT_OPEN, (SOFFIT - 0.02, SLAB)), SLAB, M.island)
    for k, l in enumerate(PEN_L):
        K.box(st, f"pen_{k}", PEN_S, (l - 0.02, l + 0.02), (PLAT + 0.08, PLAT + 2.0), M.steel, drop="z-")
        rib = K.box(st, f"pen_{k}_rib", (PEN_S[0] + 0.04, PEN_S[0] + 0.07), (l - 0.045, l + 0.045), (PLAT + 0.08, PLAT + 2.0), M.grey, drop="z-")
        K.array(rib, int((PEN_S[1] - PEN_S[0]) / 0.16), 0.16)
    gates(st, M)


def gates(st: K.Station, M) -> None:
    """[FILM] the fare gates across the fence's south end: two lanes between three steel cabinets with
    their flaps shut, and a lit arrow; their sizes are a [GUESS] from BART's new gates."""
    l0, l1 = PEN_L
    for k, l in enumerate((l0, CENTRE, l1)):
        K.bevelled(K.box(st, f"gate_{k}", GATES_S, (l - 0.13, l + 0.13), (PLAT, PLAT + 1.05), M.steel, drop="z-"), 0.02)
        K.box(st, f"gate_{k}_top", (GATES_S[0] + 0.1, GATES_S[0] + 0.45), (l - 0.09, l + 0.09), (PLAT + 1.05, PLAT + 1.07), M.trim, drop="z-")
        K.box(st, f"gate_{k}_light", (GATES_S[0] - 0.01, GATES_S[0]), (l - 0.06, l + 0.06), (PLAT + 0.78, PLAT + 0.90), M.green, crisp=True)
    mid = sum(GATES_S) / 2
    for k, (a, b) in enumerate(((l0 + 0.14, CENTRE - 0.14), (CENTRE + 0.14, l1 - 0.14))):
        K.box(st, f"gate_flap_{k}", (mid - 0.01, mid + 0.01), (a, b), (PLAT + 0.15, PLAT + 1.75), M.glass, crisp=True)
    K.box(st, "gate_fill", (GATES_S[1], PEN_S[0]), (l0 - 0.02, l0 + 0.02), (PLAT + 0.08, PLAT + 2.0), M.steel)
    K.box(st, "gate_fill_far", (GATES_S[1], PEN_S[0]), (l1 - 0.02, l1 + 0.02), (PLAT + 0.08, PLAT + 2.0), M.steel)


def end_stair(st: K.Station, M, hall: dict, tag: str, flip: bool) -> None:
    """[FILM, MAP] up to a landing just under the ceiling, then back over itself through the ceiling."""
    at = turned if flip else (lambda s: s)
    side = turned_l if flip else (lambda l: l)
    span = lambda a, b: tuple(sorted((at(a), at(b))))  # noqa: E731
    d = -1 if flip else 1
    look = {"cheek": M.beam, "rail": M.steel, "step": END_STEP}
    S.stair(st, M, f"end_{tag}_up", at(END_FOOT), d, side(END_L1), END_U - C.EPS, u0=PLAT, **look)
    a, b = END_LANDING
    l = (END_L2[0] - 0.25, END_L1[1])
    K.box(st, f"end_{tag}_landing", span(a, b), side(l), (END_U - 0.40, END_U), M.beam, (2.0, 2.0))
    K.box(st, f"end_{tag}_fascia", span(a - 0.02, b + 0.02), side((l[0] - 0.02, l[1] + 0.02)), (END_U - 0.32, END_U - 0.04), M.grey, drop="z- z+")
    back = C.flights(st, M, f"end_{tag}_back", at(a), -d, side(END_L2), END_U, END_BACK, **look)
    far = (turned(back) if flip else back) - 0.3  # the shaft goes a little past the top step
    (o0, o1), ol = END_OPEN
    C.rim(st, f"end_{tag}_open", (span(o0, o1), side(ol), (SOFFIT - 0.02, SLAB)), SLAB, M.island)
    C.box_well(st, hall, f"end_{tag}_well", span(far, o1), side(ol), (SLAB, CONCOURSE + C.ROOM_HIGH), watts=200.0)
    for k, (s0, l0, s1, l1) in enumerate(((a, l[0], b, l[0]), (b, l[0], b, l[1]), (a, l[1], b, l[1]))):  # glass and a rail round the landing
        (p0, p1), q0, q1 = (at(s0), at(s1)), side((l0, l0))[0], side((l1, l1))[0]
        u0, u1 = END_U, END_U + C.GUARD
        C.sheet(st, f"end_{tag}_glass_{k}", [(p0, q0, u0), (p1, q1, u0), (p1, q1, u1), (p0, q0, u1)], (at(a), CENTRE, u0), M.glass, crisp=True)
        K.pipe(st, f"end_{tag}_rail_{k}", [(st.x(p0), q0, u1), (st.x(p1), q1, u1)], 0.024, M.steel)
    end_posts(st, M, tag, at, side)


def end_posts(st: K.Station, M, tag: str, at, side) -> None:
    """[FILM] four dark posts beside an end stair, and the rail that keeps heads out from under its landing."""
    for k, s in enumerate(END_POSTS[0]):
        for j, l in enumerate(END_POSTS[1]):
            c, top = side((l, l))[0], SOFFIT if k == 0 else END_U - 0.1
            K.box(st, f"end_{tag}_post_{k}{j}", (at(s) - 0.075, at(s) + 0.075), (c - 0.075, c + 0.075), (PLAT, top), M.trim, drop="z- z+")
    low = [(END_LANDING[0] - 1.2, END_L2[0]), (END_LANDING[0] - 1.2, END_L1[0] - 0.1)]
    for j, u in enumerate((PLAT + 0.55, PLAT + 1.0)):
        K.pipe(st, f"end_{tag}_low_rail_{j}", [(st.x(at(s)), side((l, l))[0], u) for s, l in low], 0.022, M.steel)


def self_check() -> None:
    """The plan against the film's openings, and that no shaft or room stands in another's way."""
    for _, foot, d in BANKS:
        p = plan(foot, d)
        assert abs(p.open_at - 3.3) < 0.3 and abs(p.shut_at - 9.4) < 0.5, p
        assert p.top >= C.flights_run(STEPS_UP), "the stair would start before the escalator's foot"
    for l in END_POSTS[1]:
        assert all(l + 0.075 < e[0] or l - 0.075 > e[1] for e in (END_L1, END_L2)), "a post stands on the steps"
    spans = sorted(s for s, _, _ in openings())
    assert all(a[1] + 0.44 < b[0] for a, b in zip(spans, spans[1:])), spans
    assert PLAT_0 < spans[0][0] and spans[-1][1] < PLAT_1
    print("embarcadero_climbs: self-check passed")


def build(st: K.Station, M, font, poster_uv, map_uv: tuple[float, float, float, float]) -> None:
    """All of it. poster_uv(i) and map_uv are places in the advert atlas.
    The openings must have been cut already (C.cut_openings with openings())."""
    hall = {**C.materials(), "wall": M.island}  # [COMMONS: Heading down to Embarcadero BART station.JPG] raw grey concrete down the shafts
    for tag, foot, d in BANKS:
        bank(st, M, hall, tag, foot, d, font)
    map_cases(st, M, map_uv)
    lift(st, M, hall, poster_uv)
    for tag, flip in (("north", False), ("south", True)):
        end_stair(st, M, hall, tag, flip)


if __name__ == "__main__":
    self_check()
