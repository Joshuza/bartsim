"""The middle of South San Francisco station: the tall hall over the platform, the fare lobby that bridges the
tracks at street level, and the climb that rises to it from each side (build_station_south_san_francisco.py).

Sources:
  [LIDAR]  USGS 3DEP, CA_CaliforniaGaps_3_B23, heights over our rail. Flat lids at 12.4 over both ends
           of the platform. From s -8127 to -7995 a roof in steps: arches with their tops at 18.6, 20.7, 22.8, 20.7 and 18.5
           that change at s -8120, -8099, -8083, -8047, -8032 and -8000, and a slope of glass down to the lid at each
           end. The street stands at 12.3, the same height as 63 steps over the platform.
  [PHOTO]  Commons, data/stations/red_survey/south_san_francisco/photos. "Platform at ... June 2018": a low ribbed
           ceiling with a shiny strip along its middle; past its end the hall, with windows between concrete piers;
           a stair with an escalator on its right rising north to the front of the lobby, a sloping lamp channel
           between them. "Platform ... facing south": the same from the other side. "... from south escalator":
           the slope of glass over its concrete beam. "Fare lobby ...": white panels, dark lattice windows over them.
           "Platform elevator ...": the maroon elevator.
  [MAP]    BART station overview, https://www.bart.gov/sites/default/files/documents/station/SouthSF.pdf: the
           elevator 38 m south of the hall's north front, close to the southern climb's top.
  [GUESS]  what the photos leave open, such as the depth of the lobby floor.

Self-check, no Blender needed: python3 blender/south_san_francisco_hall.py
"""
from __future__ import annotations

import math
from typing import NamedTuple

import hall_fittings as H
import south_san_francisco_lobby as Y
import south_san_francisco_walls as W
import station_concourse as C
import station_down as D
import station_fittings as F
import station_kit as K
from north_berkeley_climbs import balusters

PLAT = 1.07  # [SRC]
BEAMS = (-8127.0, -7995.0)  # [LIDAR] the concrete beams where the low ceilings end and the glass starts
ROOF = (-8120.0, -8000.0)  # [LIDAR] where the glass meets the roof
RISERS = 63
STAIR_RUN = C.flights_run(RISERS)
FEET = (-8116.6, -8034.8, -8014.4)  # the three climbs' first steps, see climbs(). Southern: [PHOTO] "... from south escalator" and
# "Platform ... June 2018", good to 0.5 m. Middle: [CAB] frames before 75 s, good to about 2 m. Northern: [PHOTO][CAB], 0.7 m.
# Measured in data/stations/south_san_francisco/rebuild_1216 (stair_fit.py, stair_fit_south.py, south_count.py)
LOBBY = (round(FEET[0] + STAIR_RUN, 2), round(FEET[2] - STAIR_RUN, 2))  # the lobby's two fronts: where the outer climbs end
ROOF_STEPS = (-8099.0, -8032.0)  # [LIDAR] the roof rises over the lobby from here, 3.7 m outside each front
FLOOR_U = PLAT + RISERS * F.RISER  # [LIDAR] the street
LOW_SPRING, LOW_CROWN = W.PANEL_TOP, 11.0  # [PHOTO] on the wall's panels; measured against the maroon band in "Platform ... June 2018"
STRIP_HALF = 1.2  # [PHOTO] the shiny strip
LEDGE_U, SILL_U = FLOOR_U + 0.1, 14.2  # [PHOTO] the ribbed walls' top, the windows' foot
SET_BACK = 1.2  # [LIDAR] the roof starts this far outside the platform walls
PIER_EVERY = 4.6  # [PHOTO]
ELEVATOR_S = -8084.7  # [MAP] the lift tower's middle
ELEVATOR = (ELEVATOR_S - 1.65, ELEVATOR_S + 1.65)
GATE_LINE, GATES, BOOTH = 9.0, (-8078.0, -8066.5), (-8066.0, -8063.0)  # [PHOTO] beside the wells; how far from the middle [GUESS]
ESC_RUN = F.ESC_LANDING + (FLOOR_U - PLAT) / F.ESC_SLOPE
STAIR_L, ESC_L, LAMP_L = (0.15, 2.0), (-1.65, -0.25), (-0.23, 0.13)  # [PHOTO] from the platform's middle
TWIN_L = ((-1.72, -0.23), (0.13, 1.80))  # [PHOTO] the northern climb: two stairs, no escalator
WALLED = 12.0  # [CAB] how far from the foot the space under a climb is walled in: 11 to 13 m
WELL_LONG, WELL_HALF = 7.0, 2.05  # [PHOTO] "Fare lobby": the railed opening over the middle climb


class Climb(NamedTuple):
    foot: float
    d: int  # the way it rises
    stairs: tuple[tuple[float, float], ...]  # where they lie across the platform, from its middle
    escalator: bool


class Vault(NamedTuple):
    s: tuple[float, float]
    half: float  # half its width
    spring: float
    crown: float


def vaults(half: float) -> list[Vault]:
    """[LIDAR] the roof's five arches, 0.3 m under what the laser saw; half: from the platform's middle to a wall."""
    side, wing, middle = (half + SET_BACK, 15.4, 18.2), (13.0, 15.4, 20.3), (15.4, 16.4, 22.4)
    cuts = (ROOF[0], ROOF_STEPS[0], -8083.0, -8047.0, ROOF_STEPS[1], ROOF[1])
    return [Vault(s, *shape) for s, shape in zip(zip(cuts, cuts[1:]), (side, wing, middle, wing, side))]


def climbs() -> list[Climb]:
    """From south to north. The outer two end at the lobby's fronts, the middle one comes up through the lobby's floor. [SRC] BART,
    21 November 2012: the station has two escalators. [PHOTO] they are in the southern and the middle climb."""
    south, middle, north = FEET
    return [Climb(south, 1, (STAIR_L,), True), Climb(middle, -1, (STAIR_L,), True), Climb(north, -1, TWIN_L, False)]


def well() -> tuple[float, float]:
    """The opening in the lobby's floor, from the middle climb's top step back over the steps."""
    top = climbs()[1].foot - STAIR_RUN
    return top, top + WELL_LONG


def clear_of_climbs(s: float, room: float) -> bool:
    """Whether a thing at s with `room` metres round it stands free of the climbs and the elevator."""
    taken = [*[tuple(sorted((f - d * 2.0, f + d * WALLED))) for f, d, *_ in climbs()], ELEVATOR]
    return all(s + room < a or s - room > b for a, b in taken)


def arch(mid: float, half: float, spring: float, crown: float, n: int = 20) -> list[tuple[float, float]]:
    span = (mid - half, mid + half)
    return [(round(l, 3), round(K.arch_height(l, span, spring, crown), 3)) for l in (span[0] + (span[1] - span[0]) * k / n for k in range(n + 1))]


def low_ceiling(st: K.Station, M, L, name: str, s: tuple[float, float]) -> None:
    """[PHOTO] two ribbed wings up from the walls, and the shiny strip with its small lamps between them."""
    line = arch(L.mid, L.wall_l - L.mid, LOW_SPRING, LOW_CROWN, 24)
    edge_u = round(K.arch_height(L.mid - STRIP_HALF, (L.wall_r, L.wall_l), LOW_SPRING, LOW_CROWN), 3)
    for side, sgn in (("r", -1), ("l", 1)):
        wing = [(l, u) for l, u in line if sgn * (l - L.mid) > STRIP_HALF]
        edge = (round(L.mid + sgn * STRIP_HALF, 3), edge_u)
        K.sweep(st, f"{name}_wing_{side}", [*wing, edge] if sgn < 0 else [edge, *wing], *s, M.ceiling, (L.mid, 0.0), tile=(1.2, 1.2))
        K.sweep(st, f"{name}_lip_{side}", [edge, (edge[0], edge_u + 0.35)], *s, M.drum, (L.mid, edge_u))
    K.sweep(st, f"{name}_strip", [(L.mid - STRIP_HALF, edge_u + 0.35), (L.mid + STRIP_HALF, edge_u + 0.35)], *s, M.mirror, (L.mid, 0.0))
    for k in range(int((s[1] - s[0]) / 6.0)):
        K.cylinder(st, f"{name}_lamp_{k}", s[0] + 3.0 + 6.0 * k, L.mid, (edge_u + 0.31, edge_u + 0.345), 0.12, M.lamp, 12, caps=True)


def glass_slope(st: K.Station, M, L, k: int) -> None:
    """[PHOTO] the glass from the beam up to the roof's end, with its bars."""
    foot, head = BEAMS[k], ROOF[k]
    v = vaults(L.wall_l - L.mid)[0 if k == 0 else -1]
    top = arch(L.mid, v.half, v.spring, v.crown, 12)
    low = LEDGE_U + 0.2
    look = ((foot + head) / 2, L.mid, PLAT)
    for j, ((l0, u0), (l1, u1)) in enumerate(zip(top, top[1:])):
        C.sheet(st, f"glass_{k}_{j}", [(foot, l0, low), (foot, l1, low), (head, l1, u1), (head, l0, u0)], look, M.glazing, (1.0, 1.0))
    for j, (l, u) in enumerate(top):
        K.pipe(st, f"glass_{k}_bar_{j}", [(st.x(foot), l, low), (st.x(head), l, u)], 0.06, M.truss)
    for l, u in (top[0], top[-1]):
        C.sheet(st, f"glass_{k}_cheek_{l:.0f}", [(foot, l, low - 0.2), (head, l, low - 0.2), (head, l, u), (foot, l, low)], look, M.fascia)
    K.pipe(st, f"glass_{k}_head", [(st.x(head), l, u - 0.05) for l, u in top], 0.12, M.truss)
    F.deep_arch(st, f"beam_{k}", foot, (L.wall_r - SET_BACK, L.wall_l + SET_BACK), LOW_SPRING - 0.85, LOW_CROWN - 0.6, low, 0.8, M.fascia)


def window_wall(st: K.Station, M, L, k: int, s: tuple[float, float]) -> None:
    """[PHOTO] over the ribbed walls: a ledge, leaning concrete, a row of windows, and piers that widen upward."""
    for side, w, sgn in (("r", L.wall_r, 1), ("l", L.wall_l, -1)):
        name, back, look = f"window_{side}_{k}", w - sgn * SET_BACK, (L.mid, 14.0)
        K.long_box(st, f"{name}_ledge", s, tuple(sorted((back, w + sgn * 0.14))), (LEDGE_U - 0.12, LEDGE_U), M.fascia, (3.0, 1.0))
        K.sweep(st, f"{name}_lean", [(w - sgn * 0.35, LEDGE_U), (back + sgn * 0.1, SILL_U)], *s, M.fascia, look, tile=(3.0, 3.0))
        K.sweep(st, f"{name}_glass", [(back + sgn * 0.1, SILL_U), (back + sgn * 0.1, 15.5)], *s, M.glazing, look, tile=(1.0, 1.0))
        n = max(1, round((s[1] - s[0]) / PIER_EVERY))
        for j in range(n + 1):
            x = s[0] + 0.3 + (s[1] - s[0] - 0.6) * j / n
            K.prism(st, f"{name}_pier_{j}", [(back, LEDGE_U), (w - sgn * 0.25, LEDGE_U), (w + sgn * 0.12, 15.6), (back, 15.6)], (x - 0.3, x + 0.3), M.pier)


def roof(st: K.Station, M, L) -> None:
    """The five arches, and the glass where one stands over the next."""
    every = vaults(L.wall_l - L.mid)
    for k, v in enumerate(every):
        K.sweep(st, f"roof_{k}", arch(L.mid, v.half, v.spring, v.crown), *v.s, M.ceiling, (L.mid, FLOOR_U), tile=(1.2, 1.2))
    for k, (step, front) in enumerate(zip(ROOF_STEPS, LOBBY)):  # [PHOTO] inside, the low arch runs on to the lobby's front
        side = every[0 if k == 0 else -1]
        K.sweep(st, f"roof_lining_{k}", arch(L.mid, side.half, side.spring, side.crown), *sorted((step, front)), M.ceiling, (L.mid, FLOOR_U), tile=(1.2, 1.2))
    for k, (a, b) in enumerate(zip(every, every[1:])):
        small, big, into = (a, b, 1) if b.half > a.half else (b, a, -1)
        outer = [(L.mid - big.half, FLOOR_U), *arch(L.mid, big.half, big.spring, big.crown), (L.mid + big.half, FLOOR_U)]
        inner = [(L.mid + small.half, FLOOR_U), *arch(L.mid, small.half, small.spring, small.crown)[::-1], (L.mid - small.half, FLOOR_U)]
        s = a.s[1]
        C.sheet(st, f"roof_step_{k}", [(s, l, u) for l, u in (*outer, *inner)], (s + into * 5.0, L.mid, 15.0), M.glazing, (1.0, 1.0))
        K.pipe(st, f"roof_rib_{k}", [(st.x(s), l, u) for l, u in inner[1:-1]], 0.16, M.beam)


def lobby(st: K.Station, M, L) -> None:
    """The floor over the tracks, its two fronts, its side walls and the elevator."""
    half = L.wall_l - L.mid
    for k, v in enumerate(vaults(half)[1:-1]):
        K.sweep(st, f"lobby_floor_{k}", [(L.mid - v.half, FLOOR_U), (L.mid + v.half, FLOOR_U)], max(v.s[0], LOBBY[0]), min(v.s[1], LOBBY[1]), M.lobby_floor, (L.mid, 15.0), tile=(5.4, 5.4))
        for side, sgn in (("r", -1), ("l", 1)):  # [PHOTO] white panels, dark lattice windows over them
            l = L.mid + sgn * v.half
            K.sweep(st, f"lobby_wall_{side}_{k}", [(l, FLOOR_U), (l, 14.6)], *v.s, M.panel, (L.mid, 13.0), tile=(3.0, 3.0))
            K.sweep(st, f"lobby_lattice_{side}_{k}", [(l, 14.6), (l, v.spring)], *v.s, M.truss, (L.mid, 13.0))
    open_well(st, M, L)
    v = vaults(half)[0]
    for k, (s, into) in enumerate(((LOBBY[0], 1), (LOBBY[1], -1))):
        F.deep_arch(st, f"front_{k}", s + into * 0.3, (L.wall_r, L.wall_l), LOW_SPRING - 0.05, LOW_CROWN - 0.4, FLOOR_U - 0.35, 0.6, M.fascia)
        K.box(st, f"front_{k}_edge", tuple(sorted((s - into * 0.02, s + into * 0.6))), (L.wall_r, L.wall_l), (FLOOR_U - 0.35, FLOOR_U + 0.01), M.beam)
        for side, sgn in (("r", -1), ("l", 1)):
            outer, inner = L.mid + sgn * v.half, L.mid + sgn * 4.6
            head = [(l, K.arch_height(l, (L.mid - v.half, L.mid + v.half), v.spring, v.crown)) for l in (inner + (outer - inner) * j / 6 for j in range(7))]
            if k == 0:  # the northern front has the lobby's own walls (south_san_francisco_lobby.py)
                K.prism(st, f"front_{k}_block_{side}", [(outer, FLOOR_U), (inner, FLOOR_U), *head], tuple(sorted((s, s + into * 3.0))), M.panel, tile=(3.0, 3.0))
            gap = L.mid + (STAIR_L[1] if sgn > 0 else ESC_L[0])
            balusters(st, M.beam, f"front_{k}_rail_{side}", [(s + into * 0.1, inner, FLOOR_U), (s + into * 0.1, gap, FLOOR_U)], C.GUARD)
    every = vaults(half)
    Y.lobby_walls(st, M, L, FLOOR_U, LOBBY[1], every[2:4])
    Y.roof_lamps(st, M, L, LOBBY, every)
    elevator(st, M, L)
    fare_lines(st, M, L)


def open_well(st: K.Station, M, L) -> None:
    """[PHOTO] "Fare lobby ... June 2018": the opening the middle climb comes up through, its sides and the rail round it."""
    s, l = well(), (L.mid - WELL_HALF, L.mid + WELL_HALF)
    low = LOW_CROWN - 0.7
    assert C.cut_openings(st, [(s, l, (low, FLOOR_U + 0.05))]), "the well met no floor"
    straight = (s[0], s[1] - WELL_HALF)
    for k, ll in enumerate(l):
        K.box(st, f"well_side_{k}", straight, tuple(sorted((ll, ll + math.copysign(0.15, ll - L.mid)))), (low, FLOOR_U + 0.02), M.fascia, (3.0, 3.0))
    K.box(st, "well_end", (s[0] - 0.15, s[0]), (l[0] - 0.15, l[1] + 0.15), (low, FLOOR_U + 0.005), M.fascia, (3.0, 3.0))
    Y.round_end(st, M, L, s[1], WELL_HALF, low, FLOOR_U)
    for side, ll in zip("rl", l):
        balusters(st, M.beam, f"well_rail_{side}", [(straight[0], ll, FLOOR_U), (straight[1], ll, FLOOR_U)], C.GUARD)


def elevator(st: K.Station, M, L) -> None:
    """[PHOTO] the dark red tower from the platform to the lobby, and the red columns under the lobby."""
    W.tower(st, M, ELEVATOR_S, L.mid, FLOOR_U, FLOOR_U + 3.2)
    W.columns(st, M, L.mid, LOW_CROWN + 0.2)


def fare_lines(st: K.Station, M, L) -> None:
    """[PHOTO] "Fare lobby ... June 2018": on both sides of the wells a line of white fence and fare gates along the hall,
    the agent's booth in the one on the left, and the way to the street beyond it."""
    h, wall = H.finishes(), max(v.half for v in vaults(L.wall_l - L.mid))
    for side, sgn in (("r", -1), ("l", 1)):
        line = L.mid + sgn * GATE_LINE
        D.fare_gates(st, h, f"gates_{side}", line, GATES, FLOOR_U, along_s=False)
        north = GATES[1]
        if sgn > 0:
            D.agent_booth(st, h, "booth", BOOTH, (line - 1.1, line + 1.1), FLOOR_U)
            north = BOOTH[1]
        for k, s in enumerate(((LOBBY[0] + 3.0, GATES[0]), (north, Y.WALL_END - 0.05))):
            balusters(st, M.pier, f"gates_fence_{side}_{k}", [(s[0], line, FLOOR_U), (s[1], line, FLOOR_U)], 1.5)
        face = L.mid + sgn * (wall - 0.05)
        H.street_doors(st, M, f"doors_{side}", sum(GATES) / 2, face, -sgn, FLOOR_U, 6, M.glazing)
        D.ticket_machines(st, h, f"tickets_{side}", (GATES[1] + 1.0, GATES[1] + 7.0), face, -sgn, FLOOR_U)


def build_climbs(st: K.Station, M, L) -> None:
    """Each climb's stairs of four flights and its escalator, the lamp channel between them, and under them the pale wall with maps."""
    slope = (FLOOR_U - PLAT) / STAIR_RUN
    for k, (foot, d, stairs, moving) in enumerate(climbs()):
        for j, across in enumerate(stairs):
            C.flights(st, M, f"stair_{k}_{j}", foot, d, tuple(L.mid + x for x in across), PLAT, RISERS, landing_in=0.1, cheek=M.beam)
        if moving:
            F.escalator(st, M, f"escalator_{k}", foot + d * (STAIR_RUN - ESC_RUN), d, tuple(L.mid + x for x in ESC_L), FLOOR_U, side=M.steel, glass=False)
        line = [(foot + d * x, PLAT + x * slope + 2.75) for x in (-0.5, STAIR_RUN + 0.5)]
        l = tuple(L.mid + x for x in LAMP_L)
        K.cross_prism(st, f"lamp_slope_{k}", [*line, *[(s, u + 0.34) for s, u in line[::-1]]], l, M.beam)
        K.cross_prism(st, f"lamp_slope_{k}_lens", [*[(s, u - 0.03) for s, u in line], *[(s, u - 0.004) for s, u in line[::-1]]], (l[0] + 0.05, l[1] - 0.05), M.lamp)
        under = [(foot + d * x, PLAT + (x - F.ESC_LANDING) * F.ESC_SLOPE - 0.81) for x in (3.1, WALLED)]
        K.cross_prism(st, f"climb_wall_{k}", [(under[0][0], PLAT + 0.05), (under[1][0], PLAT + 0.05), under[1], under[0]], (L.mid + ESC_L[0] + 0.02, L.mid + STAIR_L[1] - 0.02), M.enclosure)
        K.long_box(st, f"climb_wall_{k}_foot", tuple(sorted((under[0][0], under[1][0]))), (L.mid + ESC_L[0], L.mid + STAIR_L[1]), (PLAT, PLAT + 0.10), M.red, (2.0, 0.2))  # [CAB]
        for j, mat in enumerate((M.sign, M.tile_blue)):
            s = foot + d * (6.2 + 1.3 * j)
            K.box(st, f"map_{k}_{j}", (s - 0.5, s + 0.5), (L.mid + ESC_L[0] - 0.02, L.mid + ESC_L[0] + 0.02), (PLAT + 0.5, PLAT + 1.7), mat, crisp=True)
            if mat is M.sign:  # The lit case shows the system map to the platform at -l, whose reader has +s on the right
                K.picture(st, f"map_{k}_{j}_sheet", (st.x(s - 0.5), L.mid + ESC_L[0] - 0.021, PLAT + 1.7), (1.0, 0.0, 0.0), (0.0, 0.0, -1.2), M.map)


def build(st: K.Station, M, L) -> None:
    roof(st, M, L)
    for k, s in enumerate(((BEAMS[0], LOBBY[0]), (LOBBY[1], BEAMS[1]))):
        glass_slope(st, M, L, k)
        window_wall(st, M, L, k, s)
    lobby(st, M, L)
    build_climbs(st, M, L)


def bake_lights(st: K.Station, L, day: float) -> None:
    """Daylight through the glass at both ends of the hall, and the lobby's lamps. day: watts per slope."""
    for k, (foot, head) in enumerate(zip(BEAMS, ROOF)):
        K.bake_lamp(st, f"L_glass_{k}", "AREA", (st.x((foot + head) / 2 + (4.0 if k == 0 else -4.0)), L.mid, 15.0), day, (0.90, 0.95, 1.0), shape="RECTANGLE", size=8.0, size_y=12.0)
    # day / 4 burns the panels and the floor out between the hall's side walls; the finished file was toned
    # down afterwards, so look at the hall again after the next bake
    for k in range(4):
        K.bake_lamp(st, f"L_lobby_{k}", "AREA", (st.x(LOBBY[0] + 7.5 + 15.0 * k), L.mid, 18.0), day / 9, (1.0, 0.97, 0.92), shape="RECTANGLE", size=8.0, size_y=10.0)


def self_check() -> None:
    assert abs(FLOOR_U - 12.3) < 0.1, FLOOR_U  # [LIDAR] the street
    assert abs(STAIR_RUN - ESC_RUN) < 1.0, (STAIR_RUN, ESC_RUN)
    assert LOW_CROWN < FLOOR_U - 0.6
    under = K.arch_height(0.0, (-SET_BACK, 16.0 + SET_BACK), LOW_SPRING - 0.85, LOW_CROWN - 0.6)
    assert LOW_SPRING - 0.3 < under <= LOW_SPRING, (under, "the beams' underside meets the wall no higher than the low ceiling")
    assert all(min(BEAMS) + 3.0 < c.foot < max(BEAMS) - 3.0 for c in climbs()) and sum(c.escalator for c in climbs()) == 2
    assert abs(sum(LOBBY) / 2 - sum(ROOF_STEPS) / 2) < 0.1, "[LIDAR] the fronts measured in photos lie evenly under the roof"
    assert BOOTH[1] < well()[0] and well()[1] < LOBBY[1] - 3.0 and all(not well()[0] < s < well()[1] for s in W.COLUMNS)
    assert LOBBY[0] + 5.0 < ELEVATOR[0] < ELEVATOR[1] < LOBBY[1]
    assert LOBBY[0] + 3.0 < GATES[0] < GATES[1] < BOOTH[0] < BOOTH[1] < LOBBY[1] - 3.0 and GATE_LINE > 4.6
    assert not clear_of_climbs(climbs()[0][0], 0.5) and clear_of_climbs(-8070.0, 1.0)
    Y.self_check(LOBBY[1], well(), WELL_HALF, ELEVATOR)
    print(f"south_san_francisco_hall: self-check passed; floor {FLOOR_U:.2f}, feet {FEET}, fronts {LOBBY}")


if __name__ == "__main__":
    self_check()
