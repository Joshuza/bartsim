"""El Cerrito Plaza at street level: the fare lobby under the tracks with its gates, booth, ticket machines,
map case and signs, the escalator and stair from each platform down into it, the street lifts, the rooms at both
ends, the piers, girders and dark ceiling under the station, and the paving round it. build_station_el_cerrito.py calls
build() after both platforms are modelled; its docstring explains the frame (s, l, u) and the side P.

Sources:
  [PHOTO]  Wikimedia Commons, for reference only:
           "Fare lobby at El Cerrito Plaza station, July 2018" (CC BY-SA 3.0): red quarry tile in a running bond; a black
           open grid ceiling with long tube lamps; a deep concrete girder across; tall narrow windows in bronze frames over a
           brown dado; a stair rising along the window wall and an escalator; two ticket machines side by side with the
           parking machines beside them; a lit case with the schedules and the system map; gates and the agent's booth by
           the way out; a black "Richmond" board and a blue Addfare cube.
           "West side of El Cerrito Plaza station, July 2018" and "AC Transit buses at El Cerrito Plaza station, July 2018"
           (CC BY-SA 3.0): the board-formed upper storey with a deep band under its windows, grey ribbed concrete rooms
           under it, a pier with cut corners (P-180), sidewalks and bus stops under the overhang, and a dark ceiling
           between concrete beams.
           "El Cerrito Plaza Station 2778 09.JPG", 2012 (CC0): the street lift in ribbed concrete, a round lamp in the
           ceiling, blue doors. "Tilework at El Cerrito Plaza station, July 2018" (CC BY-SA 3.0): mosaic walls along the
           stair down.
  [MAP]    BART and MTC's 511 station map of El Cerrito Plaza, revised 24 July 2025 (data/stations/climbs2_1215/maps/plza.pdf):
           the paid area in the middle of the station's length, a stair at each of its north corners and an escalator at
           each of its south corners, the agent's booth on its north side, Addfare inside, the lifts north of it beside a
           block of rooms.
  [GROUND] the game's ground under the station lies 6.80 to 7.00 m under the rail.
  [SRC]    station_down.py: the climbs, gates, booth and machines; hall_fittings.py: lift and street doors.
  [GUESS]  sizes read off the photos by eye, and what the map only sketches: the gate lines, the piers' rows, the heights
           of the ceiling and girders, the rooms' extent.

Self-check, no Blender needed: python3 blender/el_cerrito_plaza_hall.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
MAP_TEX = Path(__file__).resolve().parents[1] / "data" / "stations" / "el_cerrito" / "tex_proc" / "map.jpg"

import el_cerrito_roof as Roof  # noqa: E402
import station_down as D  # noqa: E402

PLAT = D.PLAT
CANOPY = (35135.8, 35227.3)  # the roof's span (build_station_el_cerrito.CANOPY); the girders follow its beams
STREET = -6.74  # [GROUND] the lobby's floor, 6 cm over the highest ground under it
PAVING = STREET - 0.04  # the sidewalks under the overhang, a threshold lower
PLINTH = -7.45  # how far the paving's edge goes down, under the lowest ground round it; the slab has no underside
CEIL = -2.60  # [GUESS] the black ceiling, about 4.1 m over the floor
CEIL_LIFT = 0.01  # the ceiling's sheet lies this far over the foot of the band round it, which shared its plane
PROUD = 0.008  # how far a thin part stands out of a face it would share: rails, transoms, floor lines
GIRDER_FOOT, GIRDER_W = -3.50, 0.90  # [PHOTO] a girder across under every roof beam
BAND_FOOT = Roof.WALL_FOOT  # the platform storey's wall comes down to here; the band under it goes on to CEIL
LOBBY = (35146.0, 35199.0)  # [MAP][GUESS] the glazed lobby
SERVICE = (35136.6, 35146.0)  # [PHOTO] grey ribbed rooms at the south end, by the 72 stop
ROOMS = ((35199.0, 35226.5), (-4.5, 9.2))  # [MAP] the block of rooms north of the lobby, sidewalks on both sides
GATES = (35149.6, 35190.5)  # [MAP][GUESS] the south and north gate lines, the south one clear of the pier at 35151.95
GATE_L = (-6.6, 11.6)  # [GUESS] where each gate line runs across, between the two climbs
BOOTH = ((35190.9, 35193.3), (0.9, 3.8))  # [MAP] on the north side of the paid area
LIFT = (35202.3, 35204.9)  # [MAP] beside the rooms, outside the paid area
ESC_FOOT, STAIR_FOOT = 35153.0, 35186.2  # [MAP] the escalators' feet at the paid area's south end, the stairs' at its north
CLIMB_W, CLIMB_IN = 1.8, 0.16  # a climb's width and its gap to the wall behind the platform
PIER_W = 1.2  # [PHOTO] square piers with cut corners at the building's edge, on the sidewalk (P-180 at MP 8.40)
PIERS = (35151.95, 35176.97, 35202.0)  # [SRC] the aerial's bents inside the station (data/red_line/aerial_piers.json)
EDGE = 1.5  # how far the paving reaches past the building
SLOPE = 20.0  # metres along for each metre down where the paving runs out to the ground at both ends
SLOPE_FOOT = -7.15  # the slope ends here, just under the lowest ground at the ends, so it runs into it without a step
WALL_T, DADO, PANE = 0.12, 1.0, 0.72  # [PHOTO] the window wall's thickness, the brown band under it, the windows' pitch
DOORS = {"south": 35148.3, "north": 35195.0}  # [GUESS] four glass doors in each long wall of each free area
DOOR_HALF = 2.3


def inner(P: SimpleNamespace) -> float:
    """The inner face of the wall behind the platform; the lobby's windows stand under it."""
    return P.back + P.sgn * Roof.BAY


def skin(P: SimpleNamespace) -> float:
    return inner(P) + P.sgn * Roof.WALL


def climb_l(P: SimpleNamespace) -> tuple[float, float]:
    """Both climbs of a platform run in the bay behind it, beside its back wall."""
    out = inner(P) - P.sgn * CLIMB_IN
    return tuple(sorted((out, out - P.sgn * CLIMB_W)))


def ways(P: SimpleNamespace) -> list[D.Way]:
    """The escalator, climbing north from the paid area's south end, and the stair, climbing south from its north end."""
    l = climb_l(P)
    esc = D.Way("escalator", ESC_FOOT + D.run(D.Way("escalator", 0.0, -1, l), STREET), -1, l)
    stair = D.Way("stair", STAIR_FOOT - D.run(D.Way("stair", 0.0, 1, l), STREET), 1, l)
    return [esc, stair]


def hole(w: D.Way) -> tuple[float, float]:
    """The opening through the platform storey: long enough that a head clears the girders."""
    return w.span(0.0, D.hole_length(w, GIRDER_FOOT))


def wells(P: SimpleNamespace) -> list[tuple[float, float, int]]:
    """(s from, s to, down) of each opening, as build_station_el_cerrito.wells() gives them."""
    return [(*hole(w), w.d) for w in ways(P)]


def girders() -> list[float]:
    return Roof.beams(*CANOPY)


def cross_girders() -> list[float]:
    """The girders under the roof's beams, less those a pier's deeper cross girder stands in place of."""
    return [s for s in girders() if all(abs(s - p) > 1.6 for p in PIERS)]


def lamp_bays() -> list[float]:
    """The middle of each bay between girders inside the lobby, but not where a pier's cross girder is."""
    gs = girders()
    return [m for m in ((a + b) / 2 for a, b in zip(gs, gs[1:])) if LOBBY[0] < m < LOBBY[1] and all(abs(m - p) > 1.2 for p in PIERS)]


# ================================================================ Blender

def materials(M: SimpleNamespace) -> SimpleNamespace:
    """The hall's finishes: station_down's and hall_fittings', the station's own, and what only this lobby has."""
    import hall_fittings as HF
    import station_kit as K
    m = K.material
    return SimpleNamespace(
        **vars(HF.finishes()), quarry=M.brick, concrete=M.fascia,
        grid=m("ecp_hall_ceiling", (0.025, 0.025, 0.027), 0.9),  # [PHOTO] the black grid
        paving=m("ecp_paving", (1, 1, 1), 0.85, tex=MAP_TEX.parent / "paving.jpg"),
        # the slopes go into the ground at their feet, so their name must not read as a track bed's (pipeline/check_cover.py SHEET)
        slope=m("ecp_slope", (1, 1, 1), 0.85, tex=MAP_TEX.parent / "paving.jpg"),
        ribbed=m("ecp_ribbed", (1, 1, 1), 0.9, tex=MAP_TEX.parent / "ribbed.jpg"),  # [PHOTO] the grey rooms
        bronze=m("ecp_bronze", (0.20, 0.14, 0.09), 0.5, 0.3),  # [PHOTO] window frames
        dado=m("ecp_dado", (0.26, 0.16, 0.10), 0.6),  # [PHOTO]
        mosaic=m("ecp_mosaic", (1, 1, 1), 0.4, tex=MAP_TEX.parent / "mosaic.jpg"),  # [PHOTO] the stair walls' tiles
        door=m("ecp_blue_door", (0.04, 0.10, 0.42), 0.5),  # [PHOTO] the rooms' doors
        map=m("ecp_map", (1, 1, 1), 0.6, tex=MAP_TEX, emit=0.5),  # [DRAWN]
        exit=m("ecp_exit", (0.05, 0.60, 0.25), 0.5, emit=1.5))


def build(st, M, sides: list[SimpleNamespace]) -> None:
    """Everything at street level, and the climbs up to both platforms. sides: the two platforms, east (ours) first."""
    import station_concourse as C
    H = materials(M)
    shell(st, H, sides)
    lobby_walls(st, M, H, sides)
    climbs = [(w, P) for P in sides for w in ways(P)]
    C.cut_openings(st, [D.way_box(w, GIRDER_FOOT) for w, _ in climbs])
    for w, P in climbs:
        tag = f"{P.tag}_{w.kind}"
        D.way_down(st, M, H, tag, w, STREET, GIRDER_FOOT, wall=H.mosaic, glass=True)
        D.guard(st, M, f"{tag}_guard", hole(w), w.l, -w.d, M.parapet, skip=("l0",) if P.sgn < 0 else ("l1",))
    inside(st, H, sides)
    signs(st, M, H, sides)
    for P in sides:
        street_lift(st, M, H, P)
    rooms(st, H, sides)


def shell(st, H, sides) -> None:
    """The paving, the band under the platform storey, the black ceiling, the girders and the piers."""
    import station_concourse as C
    import station_kit as K
    (c0, c1), (nb, sb) = CANOPY, sides
    l0, l1 = skin(nb), skin(sb)
    below = ((c0 + c1) / 2, 2.0, STREET)
    gs, up = girders(), CEIL + CEIL_LIFT
    for k, (a, b) in enumerate(zip([c0, *gs], [*gs, c1])):
        C.sheet(st, f"hall_ceiling_{k}", [(a, l0, up), (b, l0, up), (b, l1, up), (a, l1, up)], below, H.grid)
    for k, s in enumerate(cross_girders()):
        K.box(st, f"girder_{k}", (s - GIRDER_W / 2, s + GIRDER_W / 2), (l0, l1), (GIRDER_FOOT, CEIL), H.concrete, (3.0, 1.0), drop="z+")
    for k, s in enumerate(PIERS):  # a wider girder over each pair of piers; 3 cm lower than the aerial's pier cap
        K.box(st, f"pier_girder_{k}", (s - 0.7, s + 0.7), (l0, l1), (GIRDER_FOOT - 0.03, CEIL), H.concrete, (3.0, 1.0), drop="z+")
        for P in sides:  # just outside the windows, up into the band; 2 cm in from its face so no two faces share a plane
            pier(st, H, f"{P.tag}_pier_{k}", s, inner(P) + P.sgn * (PIER_W / 2 + 0.02), (PAVING, BAND_FOOT), drop="z-")
    for P in sides:
        K.long_box(st, f"{P.tag}_band", CANOPY, tuple(sorted((inner(P), skin(P)))), (CEIL, BAND_FOOT), H.concrete, (3.0, 3.0))
    for end, s in (("in", c0), ("out", c1)):
        K.box(st, f"end_band_{end}", (s - 0.2, s) if end == "in" else (s, s + 0.2), (l0, l1), (CEIL, BAND_FOOT), H.concrete, (3.0, 3.0))
    K.long_box(st, "paving", (c0 - EDGE, c1 + EDGE), (l0 - EDGE, l1 + EDGE), (PLINTH, PAVING), H.paving, (2.0, 2.0), drop="z-")
    slopes(st, H, (c0 - EDGE, c1 + EDGE), (l0 - EDGE, l1 + EDGE), PAVING, SLOPE_FOOT)


def slopes(st, H, s: tuple[float, float], l: tuple[float, float], top: float, foot: float) -> None:
    """The paving from s[0] to s[1] runs on past both ends down to the ground, where it stood up as a ledge."""
    import station_concourse as C
    import station_kit as K
    along = (top - foot) * SLOPE
    n = math.ceil(along / K.PIECE_M)
    (l0, l1), low = l, foot - 1.0
    for end, a, way in (("in", s[0], -1), ("out", s[1], 1)):
        steps = [(a + way * along * k / n, top + (foot - top) * k / n) for k in range(n + 1)]
        for k, ((s0, u0), (s1, u1)) in enumerate(zip(steps, steps[1:])):
            C.sheet(st, f"slope_{end}_{k}", [(s0, l0, u0), (s1, l0, u1), (s1, l1, u1), (s0, l1, u0)], (s0, (l0 + l1) / 2, 50.0), H.slope)
            for side, x, out in (("l0", l0, l0 - 50.0), ("l1", l1, l1 + 50.0)):  # its sides, down into the ground
                C.sheet(st, f"slope_{end}_{k}_{side}", [(s0, x, low), (s1, x, low), (s1, x, u1), (s0, x, u0)], (s0, out, foot), H.slope)


def pier(st, H, name: str, s: float, l: float, u: tuple[float, float], width: float = PIER_W, drop: str = "z- z+") -> None:
    """[PHOTO] a square pier with its corners cut, from u[0] up to u[1]."""
    import station_kit as K
    half, cut = width / 2, 0.15
    K.box(st, name, (s - half + cut, s + half - cut), (l - half, l + half), u, H.concrete, (1.0, 3.0), drop=drop)
    K.box(st, f"{name}_x", (s - half, s + half), (l - half + cut, l + half - cut), u, H.concrete, (1.0, 3.0), drop=drop)


def lobby_walls(st, M, H, sides) -> None:
    """The red tile floor, and in each long wall the dado and tall windows in bronze frames, with doors to each free area."""
    import station_concourse as C
    import station_kit as K
    a, b = LOBBY
    l0, l1 = inner(sides[0]), inner(sides[1])
    C.sheet(st, "lobby_floor", [(a, l0, STREET), (b, l0, STREET), (b, l1, STREET), (a, l1, STREET)], (a, 2.0, 50.0), H.quarry, (1.5, 1.5))
    gaps = sorted((s - DOOR_HALF, s + DOOR_HALF) for s in DOORS.values())
    runs = [(a, gaps[0][0]), (gaps[0][1], gaps[1][0]), (gaps[1][1], b)]
    for P in sides:
        for k, span in enumerate(runs):
            window_run(st, H, f"{P.tag}_windows_{k}", span, inner(P), P.sgn)
        for name, s in DOORS.items():
            doors(st, M, H, f"{P.tag}_doors_{name}", s, inner(P), P.sgn)
    for k, s in enumerate(LOBBY):
        K.box(st, f"lobby_end_{k}", (s - 0.15, s + 0.15), (l0 + PROUD, l1 - PROUD), (STREET, CEIL), H.ribbed, (2.0, 2.0), drop="z- z+")


def window_run(st, H, name: str, s: tuple[float, float], l: float, out: int) -> None:
    """[PHOTO] the dado, then tall panes between bronze mullions up to the ceiling. out: the way the wall faces the street."""
    import station_kit as K
    a, b = s
    wall = tuple(sorted((l, l - out * WALL_T)))
    pane = tuple(sorted((l - out * (WALL_T / 2 - 0.01), l - out * (WALL_T / 2 + 0.01))))
    K.box(st, f"{name}_dado", s, wall, (STREET, STREET + DADO), H.dado, (1.0, 1.0), drop="z-")
    K.box(st, f"{name}_glass", s, pane, (STREET + DADO, CEIL), H.glass, crisp=True)
    n = max(1, round((b - a) / PANE))
    post = K.box(st, f"{name}_mullion", (a - 0.035, a + 0.035), wall, (STREET + DADO, CEIL), H.bronze, drop="z- z+")
    K.array(post, n + 1, (b - a) / n)
    K.box(st, f"{name}_rail", s, (wall[0] - PROUD, wall[1] + PROUD), (STREET + DADO - 0.05, STREET + DADO + 0.05), H.bronze)


def doors(st, M, H, name: str, s: float, l: float, out: int) -> None:
    """Four glass doors, glass over them, and a lit EXIT sign inside."""
    import hall_fittings as HF
    import station_kit as K
    pane = tuple(sorted((l - out * (WALL_T / 2 - 0.01), l - out * (WALL_T / 2 + 0.01))))
    HF.street_doors(st, M, name, s, l - out * WALL_T, out, STREET, 4, H.glass)
    K.box(st, f"{name}_over", (s - DOOR_HALF, s + DOOR_HALF), pane, (STREET + 2.44, CEIL), H.glass, crisp=True)
    low, high = sorted((l, l - out * WALL_T))  # the transom covers the steel header of the doors
    K.box(st, f"{name}_transom", (s - DOOR_HALF, s + DOOR_HALF), (low - PROUD, high + PROUD), (STREET + 2.30 - PROUD, STREET + 2.44 + PROUD), H.bronze)
    for k, x in enumerate((s - DOOR_HALF, s + DOOR_HALF)):
        K.box(st, f"{name}_jamb_{k}", (x - 0.05, x + 0.05), tuple(sorted((l, l - out * WALL_T))), (STREET, CEIL), H.bronze, drop="z- z+")
    import station_fittings as F
    F.exit_box(st, M, f"{name}_exit", s, l - out * 0.30, STREET + 2.74, -out, H.exit, across=False, deep=0.12)


def inside(st, H, sides) -> None:
    """[PHOTO][MAP] the gates and fences, the booth, the machines, the map case, the lamps."""
    import station_kit as K
    nb, sb = sides
    l0, l1 = inner(nb), inner(sb)
    south, north = GATES
    D.fare_gates(st, H, "gates_south", south, GATE_L, STREET)
    D.fare_gates(st, H, "gates_north_e", north, (GATE_L[0], BOOTH[1][0] - 0.3), STREET)
    D.fare_gates(st, H, "gates_north_w", north, (BOOTH[1][1] + 0.3, GATE_L[1]), STREET)
    D.agent_booth(st, H, "booth", *BOOTH, STREET)
    for k, (s, span) in enumerate((s, span) for s in GATES for span in ((l0, GATE_L[0]), (GATE_L[1], l1))):
        fence(st, H, f"fence_{k}", s, span)
    D.ticket_machines(st, H, "tickets_e", (35194.6, 35196.7), 2.30, -1, STREET)  # [PHOTO] two pairs back to back
    D.ticket_machines(st, H, "tickets_w", (35194.6, 35196.7), 2.40, 1, STREET)
    D.ticket_machines(st, H, "addfare", (35187.2, 35188.2), 2.35, 1, STREET)  # [MAP] inside the north gates
    map_case(st, H, "map_case", (35196.8, 35198.6), 6.2)
    first, last = climb_l(nb)[1] + 0.3, climb_l(sb)[0] - 0.3 - 2.4  # the lamps keep clear of the climbs' openings
    for k, s in enumerate(lamp_bays()):
        lamp = K.box(st, f"lobby_lamps_{k}", (s - 0.14, s + 0.14), (first, first + 2.4), (CEIL - 0.10, CEIL - 0.01), H.lamp, crisp=True, drop="z+")
        K.array(lamp, 5, (last - first) / 4, axis=1)


def fence(st, H, name: str, s: float, l: tuple[float, float], floor: float = STREET) -> None:
    """[PHOTO] stainless pickets beside the gates, 1.8 m high."""
    import station_kit as K
    a, b = l
    for k, u in enumerate((floor + 0.08, floor + 1.78)):
        K.box(st, f"{name}_rail_{k}", (s - 0.03, s + 0.03), (a, b), (u - 0.03, u + 0.03), H.steel)
    n = max(2, int((b - a) / 0.15))
    picket = K.box(st, f"{name}_picket", (s - 0.02, s + 0.02), (a, a + 0.05), (floor, floor + 1.8), H.steel, drop="z- z+")
    K.array(picket, n, (b - a - 0.05) / (n - 1), axis=1)


def map_case(st, H, name: str, s: tuple[float, float], l: float, floor: float = STREET) -> None:
    """[PHOTO] the schedules and the system map, two lit panels in a steel frame on legs, read from both sides."""
    import station_kit as K
    K.box(st, f"{name}_frame", s, (l - 0.08, l + 0.08), (floor + 0.7, floor + 2.1), H.steel)
    a, b, top, high = s[0] + 0.06, s[1] - 0.06, floor + 2.02, 1.24
    K.box(st, f"{name}_panels", (a, b), (l - 0.09, l + 0.09), (floor + 0.78, top), H.steel)
    for d, corner, across in ((-1, a, b - a), (1, b, a - b)):  # the map whole on both faces, left to right for who reads it
        K.picture(st, f"{name}_map_{d}", (st.x(corner), l + d * 0.098, top), (across, 0, 0), (0, 0, -high), H.map)
    for k, x in enumerate(s):
        K.box(st, f"{name}_leg_{k}", (x - 0.03, x + 0.03), (l - 0.03, l + 0.03), (floor, floor + 0.7), H.steel, drop="z-")


def signs(st, M, H, sides) -> None:
    """Boards at the climbs' feet, the Addfare cube, and the name over each way in."""
    import hall_fittings as HF
    import station_fittings as F
    import station_kit as K
    low, high = GIRDER_FOOT - 0.45, GIRDER_FOOT - 0.05  # under the girders, which some boards stand beside
    for P in sides:
        words = "Richmond" if P.sgn < 0 else "San Francisco Millbrae"
        mid = sum(climb_l(P)) / 2
        for w in ways(P):
            at = w.s(D.run(w, STREET)) + w.d * 0.6  # just before the foot, read by somebody walking up to it
            K.box(st, f"{P.tag}_{w.kind}_board", (at - 0.03, at + 0.03), (mid - 1.6, mid + 1.6), (low, high), M.trim)
            HF._letters(st, H, f"{P.tag}_{w.kind}_words", words, 0.17, at + w.d * 0.035, mid, low + 0.11, (w.d, 0))
    # [VIDEO] no screens over the gates: YouTube m9oej_M0PqA (2021) t1335.5 shows the green Central Ave EXIT sign and the lit
    # ceiling band there, so the guessed screens came out.
    K.box(st, "addfare_cube", (35187.35, 35188.05), (2.0, 2.7), (low - 0.3, high), H.board, crisp=True)
    for f in (1, -1):
        HF._letters(st, H, f"addfare_words_{f}", "Addfare", 0.13, 35187.7 + f * 0.36, 2.35, low - 0.1, (f, 0))
    MS = SimpleNamespace(**vars(M), blue=H.blue)
    for P in sides:
        for name, s in DOORS.items():
            F.lit_sign(st, MS, f"{P.tag}_name_{name}", "El Cerrito Plaza", s, skin(P) + P.sgn * 0.08, (CEIL + BAND_FOOT) / 2,
                       along=True, faces=(P.sgn,), cap=0.20)


def street_lift(st, M, H, P) -> None:
    """[PHOTO] the lift's shaft at street level in ribbed concrete, its doors toward the lobby, outside the paid area."""
    import hall_fittings as HF
    import station_kit as K
    l = tuple(sorted((P.back + P.sgn * 0.6, P.back + P.sgn * (Roof.BAY - 0.6))))
    K.box(st, f"{P.tag}_lift_shaft", LIFT, l, (PAVING, CEIL), H.ribbed, (1.0, 1.0), drop="z- z+")
    HF.lift_door(st, M, H, f"{P.tag}_lift_door", LIFT[0], -1, sum(l) / 2, PAVING)
    K.cylinder(st, f"{P.tag}_lift_lamp", LIFT[0] - 1.5, sum(l) / 2, (CEIL - 0.04, CEIL - 0.005), 0.22, H.lamp, 16, caps=True)


def rooms(st, H, sides) -> None:
    """[PHOTO][MAP] the grey ribbed rooms: a block across the whole width at the south end, and a narrower one north of
    the lobby, each with a blue door in its long walls."""
    import station_fittings as F
    import station_doors as Doors
    import station_kit as K
    l0, l1 = inner(sides[0]) + 0.3, inner(sides[1]) - 0.3
    for name, s, l in (("service", SERVICE, (l0, l1)), ("rooms", *ROOMS)):
        K.box(st, name, s, l, (PAVING, CEIL), H.ribbed, (2.0, 2.0), drop="z- z+ y- y+")
        for j, (wall, out) in enumerate(((l[0], -1), (l[1], 1))):
            F.ribbed_wall(st, f"{name}_ribs_{j}", s, wall, out, (PAVING, CEIL), [H.ribbed], H.ribbed, 0.30, 0.04, 0.12)
            door = s[0] + 3.0
            Doors.door(st, H, f"{name}_door_{j}", (door + 0.9, wall + out * 0.05, PAVING), out, H.door, Doors.ROOM_PAIR, wide=1.8, high=2.15)


def check() -> None:
    """Plain Python: the climbs land inside the paid area, clear its gates and each other, and fit the bay."""
    import build_station_el_cerrito as B
    assert B.canopy_span("El Cerrito Plaza") == CANOPY
    for P in (B.side(-1), B.side(1)):
        l = climb_l(P)
        assert min(abs(x - P.back) for x in l) > 0.15 and abs(l[1] - l[0] - CLIMB_W) < 1e-9, l
        assert all(abs(x - inner(P)) >= WALL_T + 0.03 for x in l), "a climb runs into the window wall"
        esc, stair = ways(P)
        assert GATES[0] < esc.s(D.run(esc, STREET)) - 0.6 and stair.s(D.run(stair, STREET)) < GATES[1] - 0.5
        (e0, e1, _), (s0, s1, _) = wells(P)
        assert CANOPY[0] < e0 < e1 < s0 < s1 < CANOPY[1], wells(P)
        assert LIFT[0] > s1 and all(not (DOORS[k] - DOOR_HALF < x < DOORS[k] + DOOR_HALF) for k in DOORS for x in (e0, s1))
        print(f"{P.tag}: escalator {e0:.1f} to {e1:.1f}, stair {s0:.1f} to {s1:.1f}, across {l[0]:.2f} to {l[1]:.2f}")
    assert LOBBY[0] == SERVICE[1] and LOBBY[1] == ROOMS[0][0] and LOBBY[0] < GATES[0] and GATES[1] < BOOTH[0][0] < BOOTH[0][1] < LOBBY[1]
    assert PAVING < STREET and GIRDER_FOOT < CEIL < BAND_FOOT and STREET + 2.6 < GIRDER_FOOT  # the booth clears the girders
    assert len(lamp_bays()) >= 8 and len(cross_girders()) == len(girders()) - 2
    import json
    aerial = json.loads((Path(__file__).resolve().parent.parent / "data" / "red_line" / "aerial_piers.json").read_text())["piers"]
    assert PIERS == tuple(p["s"] for p in aerial if LOBBY[0] < p["s"] < ROOMS[0][1]), "the aerial's bents moved"
    assert all(abs(p - GATES[0]) > 1.65 / 2 + 0.8 + 0.3 for p in PIERS), "a gate cabinet runs into the aerial's column"
    assert all(not (DOORS[k] - DOOR_HALF - PIER_W / 2 < p < DOORS[k] + DOOR_HALF + PIER_W / 2) for k in DOORS for p in PIERS)
    print("el_cerrito_plaza_hall self-check passed")


if __name__ == "__main__":
    check()
