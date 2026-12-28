"""El Cerrito del Norte at street level, as rebuilt in 2021: one long paid lobby under the tracks with a stair
at its north end and an escalator in its middle up to each platform, rooms and lifts along its sides, the gates and the
agent's booth under a silver box at its south end, two glass towers with stairs up to the platforms' south ends, the old
north way in with its gates and closed booth, the twin piers of each bent and the paving round it.
build_station_el_cerrito.py calls build() after both platforms are modelled; its docstring explains the frame (s, l, u)
and the side P. The pieces both El Cerrito lobbies share are in el_cerrito_plaza_hall.py.

Sources:
  [PHOTO]  Wikimedia Commons, for reference only:
           "New lobby at El Cerrito del Norte station, March 2021" (Pi.1415926535, CC BY-SA 4.0): bare concrete floor, a
           ceiling of grey metal strips between concrete beams with square downlights, the gates under a box clad in silver
           panels, the agent's booth in stainless steel and glass beside them, a steel stair to the Richmond platform,
           glass towers at the side, a green EXIT sign and the system map case.
           "South plaza under El Cerrito del Norte station, March 2021" (same author and licence): concrete pavers, the two
           piers of bent P-308 (R1 and R2, MP 10.22) under a deep cross girder, the glass stair towers on both sides of the
           way in, dark mesh between the deck's beams.
           "North exit of El Cerrito del Norte station 20260816" (Evan0512, CC BY-SA 4.0): the old north way in, ribbed
           concrete, the new tall gates, a stainless booth marked closed, maps in cases on the wall.
  [MAP]    511 station map of El Cerrito del Norte, printed 2 August 2026: the
           paid area the whole length of the station, gates across both ends, the stairs at the north corners rising
           north, escalators in the middle rising south, rooms and restrooms along both sides, a lift on each side, the
           booth at the south gates and the stair towers beyond them, ticket machines outside the south gates.
           Placed along the track with its 100 ft bar, the building's north end on the roof's.
  [SRC]    build_station_el_cerrito.py: the roof's span and the del Norte window wall over the parapet just south of it,
           which is the top of our side's tower; data/red_line/aerial_piers.json: the bents.
  [GROUND] the game's ground under the station lies 6.27 to 6.9 m under the rail.
  [GUESS]  heights, the rooms' depth, the towers' width, the box's depth, where the machines stand.

Self-check, no Blender needed: python3 blender/el_cerrito_del_norte_hall.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

import el_cerrito_plaza_hall as Plaza  # noqa: E402
import el_cerrito_roof as Roof  # noqa: E402
import station_down as D  # noqa: E402
from el_cerrito_plaza_hall import climb_l, inner, skin  # noqa: E402

PLAT = D.PLAT
NAME = "El Cerrito Del Norte"
CANOPY = (38098.0, 38189.3)  # the roof's span (build_station_el_cerrito.CANOPY)
BLOCK = (38081.5, 38189.0)  # [MAP] the station's ground floor, its north end under the roof's
STREET = -6.20  # [GROUND] the floor, 7 cm over the highest ground under it
PAVING = STREET - 0.04  # the plaza round it
PLINTH = -7.25  # the paving's edge goes down past the lowest ground beside it
CEIL = -2.45  # [GUESS] the metal strips, about 3.75 m over the floor, under the platforms' slab
GIRDER_FOOT = -3.50  # [PHOTO] a girder across under every roof beam, as at Plaza
CAP_FOOT = -4.00  # [PHOTO] the deeper cross girder of each bent, between the platforms only
PIERS = (38104.54, 38129.56, 38154.58, 38179.6)  # [SRC] the bents under the station (aerial_piers.json)
PIER_L, PIER_W = (-1.0, 5.7), 1.3  # [PHOTO] R1 and R2, about 6.7 m apart under the deck
STAIR_FOOT, ESC_FOOT = 38174.0, 38160.3  # [MAP] the stairs rise north from here, the escalators south
ROOMS = (38125.3, 38145.0)  # [MAP] along both sides, between the lift and the escalator
ROOM_L = {-1: (-7.2, -2.9), 1: (7.5, 11.8)}  # [MAP][GUESS] how far in from each platform's side they reach
LIFT = (38112.0, 38114.6)  # [MAP] on each side, in the bay behind the platform
GATES = (38086.0, 38185.1)  # [MAP] the south and north gate lines
SOUTH_GATE_L, BOOTH = (-5.6, 5.2), ((38084.8, 38087.2), (5.8, 8.7))  # [PHOTO] the booth to the right of the gates
NORTH_GATE_L, OLD_BOOTH = (-2.7, 10.6), ((38184.0, 38186.4), (-5.8, -3.0))  # [PHOTO] the closed booth beside them
BOX = ((38083.0, 38090.5), STREET + 3.05)  # [PHOTO] the silver box over the gates: its length, and its underside
MAP_S, MAP_L = (38090.6, 38092.4), -4.3  # the map case, inside the south gates
# [VIDEO] No screens hang over the gates: YouTube LFUsYmLEbCQ (2021 tour) t10.5 shows only the green EXIT sign and the
# information booth there, so the two pairs of guessed screens came out.
TOWERS = (38082.0, 38097.8)  # [SRC][MAP] the glass towers, wholly south of the roof
TOWER_W, TOWER_TOP = 5.1, PLAT + 3.75  # [GUESS] their depth out from the platform; [SRC] the window wall's top
TOWER_STAIR_TOP = 38086.6  # the towers' stairs rise south to a landing at the platforms' level, and a door in the parapet
SOFFIT = -2.3  # build_station_el_cerrito.SOFFIT, the platforms' underside
MULLION = 1.5  # [PHOTO] the glass walls: steel posts this far apart


def ways(P: SimpleNamespace) -> list[D.Way]:
    """The escalator, climbing south from ESC_FOOT, and the stair, climbing north from STAIR_FOOT."""
    l = climb_l(P)
    esc = D.Way("escalator", ESC_FOOT - D.run(D.Way("escalator", 0.0, 1, l), STREET), 1, l)
    stair = D.Way("stair", STAIR_FOOT + D.run(D.Way("stair", 0.0, -1, l), STREET), -1, l)
    return [esc, stair]


def hole(w: D.Way) -> tuple[float, float]:
    return w.span(0.0, D.hole_length(w, GIRDER_FOOT))


def wells(P: SimpleNamespace) -> list[tuple[float, float, int]]:
    """(s from, s to, down) of each opening, as build_station_el_cerrito.wells() gives them, from the south."""
    return sorted((*hole(w), w.d) for w in ways(P))


def girders() -> list[float]:
    """The roof's beams, less those a bent's cross girder stands beside."""
    return [s for s in Roof.beams(*CANOPY) if all(abs(s - p) > 1.6 for p in PIERS)]


def near_l(P: SimpleNamespace) -> float:
    """The towers' side toward the tracks: out from behind the parapet and the window wall on it."""
    return P.back + P.sgn * (Roof.WALL + 0.02)


def tower_l(P: SimpleNamespace) -> tuple[float, float]:
    return tuple(sorted((near_l(P), near_l(P) + P.sgn * TOWER_W)))


def tower_way(P: SimpleNamespace) -> D.Way:
    """The tower's stair, against its side toward the tracks."""
    near = near_l(P)
    return D.Way("stair", TOWER_STAIR_TOP, 1, tuple(sorted((near + P.sgn * 0.15, near + P.sgn * 1.95))))


def door(P: SimpleNamespace) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float]]:
    """The opening in the parapet from the tower's top landing to the platform."""
    return (TOWERS[0] + 0.5, TOWER_STAIR_TOP - 0.3), tuple(sorted((P.back - P.sgn * 0.1, near_l(P) + P.sgn * 0.1))), (PLAT + 0.01, PLAT + 2.3)


def walls_l(sides: list[SimpleNamespace], s: float) -> tuple[float, float]:
    """The lobby's sides at s: the glass walls under the roof, the platforms' backs south of it."""
    if s >= CANOPY[0]:
        return inner(sides[0]), inner(sides[1])
    return sides[0].back, sides[1].back


# ================================================================ Blender

def materials(M: SimpleNamespace) -> SimpleNamespace:
    """Plaza's set, with del Norte's own floor, ceiling, silver cladding and steel."""
    import station_kit as K
    m = K.material
    H = Plaza.materials(M)
    H.floor = m("ecdn_floor", (0.279, 0.270, 0.246), 0.8)  # [PHOTO] bare concrete at the station's own concrete.jpg (sRGB
    # 144/142/134). Under the deck it renders 99/109/121 against 100/98/93 in the 2021 Commons photos and 94/86/80 in the tour
    # LFUsYmLEbCQ t10.5; 0.52 washed out and 0.145 (the photos' shaded pixels taken as the colour) went dark. The blue is the
    # shade's light, not the floor
    H.strips = m("ecdn_ceiling", (0.36, 0.37, 0.38), 0.6, 0.4)  # [PHOTO] grey metal strips
    H.silver = m("ecdn_silver", (0.62, 0.64, 0.66), 0.35, 0.7)  # [PHOTO] the box's panels
    H.frame = m("ecdn_frame", (0.55, 0.60, 0.64), 0.4, 0.6)  # [PHOTO] the towers' pale blue-grey steel
    return H


def build(st, M, sides: list[SimpleNamespace]) -> None:
    """Everything at street level, the climbs up to both platforms and the towers. sides: east (ours) first."""
    import station_concourse as C
    H = materials(M)
    shell(st, H, sides)
    lobby(st, H, sides)
    climbs = [(w, P) for P in sides for w in ways(P)]
    C.cut_openings(st, [D.way_box(w, GIRDER_FOOT) for w, _ in climbs] + [door(P) for P in sides])
    for w, P in climbs:
        tag = f"{P.tag}_{w.kind}"
        D.way_down(st, M, H, tag, w, STREET, GIRDER_FOOT, wall=H.concrete, glass=True)
        D.guard(st, M, f"{tag}_guard", hole(w), w.l, -w.d, M.parapet, skip=("l0",) if P.sgn < 0 else ("l1",))
    for P in sides:
        tower(st, M, H, P)
        street_lift(st, M, H, P)
    south_end(st, H, sides)
    north_end(st, H, sides)
    signs(st, M, H, sides)


def shell(st, H, sides) -> None:
    """The paving and floor, the ceiling and its lamps, the girders, the bents and the band under the platform storey."""
    import station_concourse as C
    import station_kit as K
    nb, sb = sides
    c0, c1 = CANOPY
    below = ((c0 + c1) / 2, 2.0, STREET)
    up = CEIL + Plaza.CEIL_LIFT
    edges = [BLOCK[0], c0, *girders(), c1]  # south of the roof the ceiling spans only between the platforms' backs
    for k, (a, b) in enumerate(zip(edges, edges[1:])):
        l0, l1 = (skin(nb), skin(sb)) if a >= c0 else (nb.back, sb.back)
        C.sheet(st, f"hall_ceiling_{k}", [(a, l0, up), (b, l0, up), (b, l1, up), (a, l1, up)], below, H.strips, (0.15, 3.0))
    for k, s in enumerate(girders()):
        K.box(st, f"girder_{k}", (s - Plaza.GIRDER_W / 2, s + Plaza.GIRDER_W / 2), (skin(nb), skin(sb)), (GIRDER_FOOT, CEIL),
              H.concrete, (3.0, 1.0), drop="z+")
    for k, s in enumerate(PIERS):
        # longer along the track than the aerial's pier cap (2 m), which it hides while that still stands
        K.box(st, f"bent_{k}", (s - 1.05, s + 1.05), (nb.back, sb.back), (CAP_FOOT, CEIL), H.concrete, (3.0, 1.0), drop="z+")
        for j, l in enumerate(PIER_L):
            Plaza.pier(st, H, f"bent_{k}_pier_{j}", s, l, (PAVING, CAP_FOOT), PIER_W)
    for P in sides:
        K.long_box(st, f"{P.tag}_band", CANOPY, tuple(sorted((inner(P), skin(P)))), (CEIL, Roof.WALL_FOOT), H.concrete, (3.0, 3.0))
    K.box(st, "end_band", (c1, c1 + 0.2), (skin(nb), skin(sb)), (CEIL, Roof.WALL_FOOT), H.concrete, (3.0, 3.0))
    along, across = (BLOCK[0] - 4.0, BLOCK[1] + Plaza.EDGE), (tower_l(nb)[0] - Plaza.EDGE, tower_l(sb)[1] + Plaza.EDGE)
    K.long_box(st, "paving", along, across, (PLINTH, PAVING), H.paving, (2.0, 2.0), drop="z-")
    Plaza.slopes(st, H, along, across, PAVING, Plaza.SLOPE_FOOT)
    C.sheet(st, "lobby_floor", [(BLOCK[0], skin(nb), STREET), (BLOCK[1], skin(nb), STREET), (BLOCK[1], skin(sb), STREET),
                                (BLOCK[0], skin(sb), STREET)], (BLOCK[0], 2.0, 50.0), H.floor, (3.0, 3.0))
    first, last = climb_l(nb)[1] + 0.4, climb_l(sb)[0] - 0.4  # [PHOTO] square downlights, clear of the climbs' openings
    for k, s in enumerate(x for x in range(int(BOX[0][1]) + 2, int(c1) - 1, 3) if all(abs(x - p) > 1.4 for p in PIERS)):
        a, b = walls_l(sides, s)
        lo, hi = max(first, a + 0.6), min(last, b - 0.6)
        lamp = K.box(st, f"downlight_{k}", (s - 0.2, s + 0.2), (lo, lo + 0.4), (CEIL - 0.03, CEIL - 0.005), H.lamp, crisp=True, drop="z+")
        K.array(lamp, 6, (hi - lo - 0.4) / 5, axis=1)


def lobby(st, H, sides) -> None:
    """Glass walls on steel posts along both sides under the roof, and the rooms with their ribbed faces."""
    import station_fittings as F
    import station_doors as Doors
    import station_kit as K
    for P in sides:
        glass_wall(st, H, f"{P.tag}_glass", (CANOPY[0], BLOCK[1]), inner(P), P.sgn, (STREET, CEIL))
        rl = ROOM_L[P.sgn]
        K.box(st, f"{P.tag}_rooms", (ROOMS[0] - 0.01, ROOMS[1]), rl, (STREET, CEIL), H.ribbed, (2.0, 2.0), drop="z- z+ y- y+")
        face = rl[0] if P.sgn > 0 else rl[1]  # the face toward the middle of the lobby
        F.ribbed_wall(st, f"{P.tag}_rooms_ribs", ROOMS, face, -P.sgn, (STREET, CEIL), [H.ribbed], H.ribbed, 0.30, 0.04, 0.12)
        for k, s in enumerate((ROOMS[0] + 3.0, ROOMS[0] + 11.0)):  # [MAP] the restrooms' doors
            Doors.door(st, H, f"{P.tag}_rooms_door_{k}", (s + 0.5, face - P.sgn * 0.05, STREET), -P.sgn, H.door, Doors.ROOM, high=2.15)


def glass_wall(st, H, name: str, s: tuple[float, float], l: float, out: int, u: tuple[float, float], rail: bool = True) -> None:
    """[PHOTO] glass on pale steel posts, a rail at hand height. out: the way the wall faces the street along l."""
    import station_kit as K
    a, b = s
    pane = tuple(sorted((l - out * 0.05, l - out * 0.07)))
    post_l = tuple(sorted((l, l - out * 0.12)))
    K.box(st, f"{name}_panes", s, pane, u, H.glass, crisp=True)
    n = max(1, round((b - a) / MULLION))
    post = K.box(st, f"{name}_post", (a - 0.04, a + 0.04), post_l, u, H.frame, drop="z- z+")
    K.array(post, n + 1, (b - a) / n)
    if rail:
        K.box(st, f"{name}_rail", s, post_l, (u[0] + 1.05, u[0] + 1.13), H.frame)


def tower(st, M, H, P) -> None:
    """[PHOTO] a tall glass box on pale steel beside the platform's south end, its stair rising south to a landing at
    the platform's level and a door through the parapet. Under the deck its north end is open to the lobby."""
    import station_concourse as C
    import station_fittings as S
    import station_kit as K
    a, b = TOWERS
    l0, l1 = tower_l(P)
    near, far = near_l(P), near_l(P) + P.sgn * TOWER_W
    w, tag = tower_way(P), f"{P.tag}_tower"
    glass_wall(st, H, f"{tag}_far", TOWERS, far, P.sgn, (PAVING, TOWER_TOP), rail=False)
    (d0, d1), _, (_, lintel) = door(P)
    for k, (s, u) in enumerate(((TOWERS, (PAVING, PLAT)), ((d1, b), (PLAT, TOWER_TOP)), ((a, d1), (lintel, TOWER_TOP)), ((a, d0), (PLAT, lintel)))):
        glass_wall(st, H, f"{tag}_near_{k}", s, near, -P.sgn, u, rail=False)  # all round the door to the platform
    for k, (s, u) in enumerate(((a, (PAVING, TOWER_TOP)), (b, (CEIL, TOWER_TOP)))):  # the north face only over the lobby
        K.box(st, f"{tag}_end_{k}", (s - 0.01, s + 0.01), (l0, l1), u, H.glass, crisp=True)
    for k, (s, l) in enumerate((s, l) for s in TOWERS for l in (l0, l1)):
        K.box(st, f"{tag}_corner_{k}", (s - 0.08, s + 0.08), (l - 0.08, l + 0.08), (PAVING, TOWER_TOP), H.frame, drop="z-")
    low, high = sorted((far, far - P.sgn * 0.12))
    K.box(st, f"{tag}_floor_line", TOWERS, (low - Plaza.PROUD, high + Plaza.PROUD), (PLAT - 0.3 - Plaza.PROUD, PLAT + Plaza.PROUD), H.frame)
    K.box(st, f"{tag}_roof", (a - 0.3, b + 0.3), (l0 - 0.3, l1 + 0.3), (TOWER_TOP, TOWER_TOP + 0.3), H.frame, (3.0, 3.0))
    K.box(st, f"{tag}_landing", (a, w.top), (l0, l1), (PLAT - 0.3, PLAT), H.floor, drop="z-")
    count = C.risers(PLAT - STREET)
    C.flights(st, M, tag, D.foot(w, STREET), -w.d, w.l, STREET, count, step=((PLAT - STREET) / count, S.TREAD))


def street_lift(st, M, H, P) -> None:
    """[MAP] the lift's shaft from the lobby up to the bay behind the platform, its doors toward the north."""
    import hall_fittings as HF
    import station_kit as K
    l = tuple(sorted((P.back + P.sgn * 0.6, P.back + P.sgn * (Roof.BAY - 0.6))))
    K.box(st, f"{P.tag}_lift_shaft", LIFT, l, (STREET, CEIL), H.silver, (1.0, 1.0), drop="z- z+")
    HF.lift_door(st, M, H, f"{P.tag}_lift_door", LIFT[1], 1, sum(l) / 2, STREET)


def south_end(st, H, sides) -> None:
    """[PHOTO][MAP] the gates and the booth under the silver box, fences to the platforms' sides, machines outside."""
    import station_kit as K
    nb, sb = sides
    s = GATES[0]
    D.fare_gates(st, H, "gates_south", s, SOUTH_GATE_L, STREET)
    D.agent_booth(st, H, "booth", *BOOTH, STREET)
    for k, span in enumerate(((nb.back, SOUTH_GATE_L[0]), (SOUTH_GATE_L[1], BOOTH[1][0]), (BOOTH[1][1], sb.back))):
        Plaza.fence(st, H, f"fence_south_{k}", s, span, STREET)
    (b0, b1), under = BOX
    K.box(st, "box", (b0, b1), (nb.back, sb.back), (under, CEIL), H.silver, (1.2, 3.0), drop="z+")
    lamp = K.cylinder(st, "box_light", b0 + 0.9, nb.back + 1.2, (under - 0.02, under - 0.004), 0.09, H.lamp, 12, caps=True)
    K.array(lamp, 9, (sb.back - nb.back - 2.4) / 8, axis=1)
    for P in sides:  # [MAP] outside the gates, their backs to the towers
        D.ticket_machines(st, H, f"{P.tag}_tickets", (TOWERS[0] + 0.4, TOWERS[0] + 2.5), near_l(P) - P.sgn * 0.09, -P.sgn, STREET)
    Plaza.map_case(st, H, "map_case", MAP_S, MAP_L, STREET)  # [PHOTO] just inside the gates


def north_end(st, H, sides) -> None:
    """[PHOTO][MAP] the old way in: gates across, the closed booth beside them, fences to the glass walls."""
    nb, sb = sides
    s = GATES[1]
    D.fare_gates(st, H, "gates_north", s, NORTH_GATE_L, STREET)
    D.agent_booth(st, H, "old_booth", *OLD_BOOTH, STREET)
    for k, span in enumerate(((inner(nb), OLD_BOOTH[1][0]), (NORTH_GATE_L[1], inner(sb)))):
        Plaza.fence(st, H, f"fence_north_{k}", s, span, STREET)


def signs(st, M, H, sides) -> None:
    """Boards at the climbs' feet, the EXIT sign and the name over the south way in."""
    import hall_fittings as HF
    import station_fittings as F
    import station_kit as K
    import way_boards as W
    low, high = GIRDER_FOOT - 0.45, GIRDER_FOOT - 0.05
    for P in sides:
        words = "Richmond" if P.sgn < 0 else "San Francisco Millbrae"
        for kind, w in [(w.kind, w) for w in ways(P)] + [("tower", tower_way(P))]:
            at, m, tag = w.s(D.run(w, STREET)) + w.d * 0.6, sum(w.l) / 2, f"{P.tag}_{kind}"
            K.box(st, f"{tag}_board", (at - 0.03, at + 0.03), (m - 1.6, m + 1.6), (low, high), M.trim)
            HF._letters(st, H, f"{tag}_words", words, 0.17, at + w.d * 0.035, m, low + 0.11, (w.d, 0))
    under = BOX[1]
    # [PHOTO] the 2021 tour (YouTube LFUsYmLEbCQ t10.5): a way board over the south gates, read on the way out. A green row
    # with an arrow up at each end, the exit symbol, Exit and Hill St; a black row with Garage to the left. The P and bus
    # squares beside them have no symbol in way_boards and are left out. A lit box without letters read as a blank panel
    rows = (W.Row(W.GREEN, "Exit", ("exit",), "up", "right", boxed=True, then="Hill St", far="up"),
            W.Row(W.BLACK, "Garage", ("elevator", "wheelchair"), "left", "left"))
    W.board(st, M, "exit_sign", {1: rows}, GATES[0] + 0.64, 0.2, under - 0.1 - W.HIGH_ROW - W.CASE_RIM, hang=lambda _s, _l: under)
    MS = SimpleNamespace(**vars(M), blue=H.blue)
    F.lit_sign(st, MS, "name_south", "El Cerrito del Norte", BOX[0][0] - 0.06, 2.35, (under + CEIL) / 2, along=False, faces=(-1,), cap=0.22)


def check() -> None:
    """Plain Python: the climbs fit the bay and land inside the paid area; the towers, gates and bents keep clear."""
    import json
    import build_station_el_cerrito as B
    assert B.canopy_span(NAME) == CANOPY
    for P in (B.side(-1), B.side(1)):
        esc, stair = ways(P)
        (e0, e1, _), (s0, s1, _) = wells(P)
        assert CANOPY[0] < e0 < e1 < s0 < s1 < CANOPY[1] - 0.5, wells(P)
        assert ROOMS[1] < D.foot(esc, STREET) - 1.0 and D.foot(stair, STREET) > D.foot(esc, STREET) + 2.0
        assert GATES[0] < LIFT[0] and LIFT[1] < ROOMS[0] and LIFT[1] < e0, "the lift stands in the bay south of the climbs"
        rl = ROOM_L[P.sgn]
        assert min(abs(x - y) for x in rl for y in climb_l(P)) > 0.2, "a room runs into a climb"
        tw = tower_way(P)
        foot = D.foot(tw, STREET)
        assert TOWERS[1] - 0.5 < foot < CANOPY[0] + 3.0 and tw.top - TOWERS[0] > 2.0, (foot, tw.top)
        assert abs(near_l(P) - P.back) > Roof.WALL, "the tower stands behind the window wall"
        (d0, d1), _, _ = door(P)
        assert TOWERS[0] < d0 < d1 < tw.top and d1 < CANOPY[0] - 10.2, "the door misses the del Norte window wall"
        print(f"{P.tag}: escalator {e0:.1f} to {e1:.1f} (foot {D.foot(esc, STREET):.1f}), stair {s0:.1f} to {s1:.1f} "
              f"(foot {D.foot(stair, STREET):.1f}); tower stair {tw.top:.1f} to {foot:.1f}")
    aerial = json.loads((Path(__file__).resolve().parent.parent / "data" / "red_line" / "aerial_piers.json").read_text())["piers"]
    assert PIERS == tuple(p["s"] for p in aerial if BLOCK[0] + 1.0 < p["s"] < BLOCK[1]), "the aerial's bents moved"
    assert all(abs(p - g) > 2.5 for p in PIERS for g in GATES), "a bent stands in a gate line"
    assert all(not (ROOMS[0] - 0.9 < p < ROOMS[1] + 0.9) or all(not (lo < l < hi) for lo, hi in ROOM_L.values() for l in PIER_L) for p in PIERS)
    assert BOX[0][0] < GATES[0] < BOX[0][1] < CANOPY[0] and BOOTH[0][0] < GATES[0] < BOOTH[0][1] and SOUTH_GATE_L[1] < BOOTH[1][0]
    assert OLD_BOOTH[0][0] < GATES[1] < OLD_BOOTH[0][1] and OLD_BOOTH[1][1] < NORTH_GATE_L[0]
    assert STREET + 2.6 < BOX[1] < CEIL < SOFFIT and CAP_FOOT < GIRDER_FOOT < CEIL
    assert BLOCK[0] < TOWERS[0] and TOWERS[1] < CANOPY[0] and abs(BLOCK[1] - CANOPY[1]) < 1.0
    print("el_cerrito_del_norte_hall self-check passed")


if __name__ == "__main__":
    check()
