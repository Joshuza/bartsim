"""What Balboa Park's climbs lead up to: the concourse over the platform, the cross walkway under its glass
canopy at the deck's north edge, and the way in from the south side of Geneva Avenue, a walkway over our track
with a stair to the street. Called by build_station_balboa_park.py before the openings are cut.

The sources behind [FILM], [PLAN] and the rest are listed in balboa_dims.py. The concourse is only ever seen
from below, through the openings and the glass, and in the Play screen. Its beams, skylights, windows, panelled wall and
railings follow photos of 2017, 2018 and 2026 and are in balboa_hall.py; this file has the floor, gates, booth and signs.
"""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np

import amber_boards as A
import balboa_climbs as W
import balboa_dims as B
import balboa_hall as H
import balboa_signs as B_SIGNS
import station_concourse as C
import station_details as D
import station_down as DN
import station_doors as Doors
import station_kit as K
from balboa_dims import CENTRE, CONCOURSE, DECK_END, HALL_END, LOW_FROM, UPPER

FAR = 2 * CENTRE - UPPER  # the far side's upper wall
CEILING = B.DECK_UNDER
GATES = ((416.5, (5.75, 10.95)), (364.5, (-1.75, 3.45)))  # [PLAN] the dotted rows: s, and from l to l
BOOTH = ((365.2, 367.6), (3.70, 5.50))  # [PLAN] the agent's booth, beside the second row
EXITS = (("stair_1", 348.6, CEILING), ("escalator_1", float(H.EDGES[3]) + 0.25, H.BEAM_UNDER), ("stair_2", float(H.EDGES[5]) + 0.25, H.BEAM_UNDER))  # past the top steps, the last for stair 2 and escalator 2: [PHOTO 2017, 2026] they hang from the deep beams

PARAPET = 8.55  # [PHOTO north end, 2018] concrete parapet over the deck's north edge
BARS = (10.2, 11.2)  # [PHOTO north end] two steel beams across the opening over it
EAVES, RIDGE, EAVES_L = 15.5, 17.2, (-2.0, 11.2)  # [LIDAR] the glass canopy, s 425 to 440
PURLINS, RAFTERS = 6, 5  # [PHOTO north end] glazing bars on each slope; steel frames along the track
GABLE_BAYS = 10  # [PHOTO 2019, 2023] the glazed end over the open cut: ten bays of white glazing bars, upright
GABLE_RAILS = (PARAPET, 12.0, EAVES)  # [PHOTO 2019] its rails: on the parapet, between the low and high panes, at the eaves

WALK_L = (UPPER, 2.03)  # [PLAN] exit A1's corridor, along the east wall; [CABCAM] its edge over our track
WALK_S = (313.0, LOW_FROM)  # [LIDAR] its floor ends and the street stair begins at 312 to 313
WALK_UNDER = 5.43  # [CABCAM] red_south f0588: its underside rests on the trench wall's overhang
DOOR_HIGH = CONCOURSE + 2.6  # [GUESS] the openings in the concourse's south wall
STREET_L = (UPPER, 1.50)  # [LIDAR] the stair from it up to Geneva Avenue: 7.8 at s 312, 10.7 at 306, 11.9 at 300
STREET_STEPS = 26
SHY = 0.01  # a wall or beam ends this much under the floor or roof it carries, so that the two do not flicker


def hall(st: K.Station, M) -> None:
    """The concourse itself, wall to wall over the deck: its floor here, the rest in balboa_hall.py, and the plaza on top."""
    both = lambda o: K.mirrored(st, o)  # noqa: E731
    up = (CENTRE, 20.0)
    both(K.sweep(st, "hall_floor", [(UPPER, CONCOURSE), (CENTRE, CONCOURSE)], LOW_FROM, DECK_END, M.hall_pavers, up, tile=(B.BAND_EVERY * B.PAVER_TILE[0], B.PAVER_TILE[1])))  # [PHOTO March 2018, October 2026] red brick
    # [LIDAR] the plaza on the deck, 13.6 m over the rail; its paving is a [GUESS]. The deck had no top: from the hill and from
    # over the cut one looked through the hall's ceiling onto the platform.
    both(K.sweep(st, "plaza_top", [(B.TOP_BACK, B.DECK_TOP), (CENTRE, B.DECK_TOP)], B.DECK_START, H.NORTH, M.cast, (CENTRE, 40.0), tile=B.CAST_TILE))
    both(K.sweep(st, "plaza_top_north", [(B.TOP_BACK, B.DECK_TOP), (H.WELL_HEAD[0], B.DECK_TOP)], H.NORTH, HALL_END, M.cast, (CENTRE, 40.0), tile=B.CAST_TILE))  # beside the skylights
    H.build(st, M)


def south_wall(st: K.Station, M) -> None:
    """The concourse's end over the trench's south part, down to the low ceiling's edge, with the openings stair 1
    and the walkway come in by [PLAN]."""
    s = (LOW_FROM - 0.3, LOW_FROM)
    (s0, _), (w0, w1), _ = W.openings()["stair_1"]
    pieces = [((UPPER, w0), (B.CEIL_BEAM, CONCOURSE)), ((w1, FAR), (B.CEIL_BEAM, CONCOURSE)),
              ((WALK_L[1], w0), (CONCOURSE, DOOR_HIGH)), ((w1, FAR), (CONCOURSE, DOOR_HIGH)), ((UPPER, FAR), (DOOR_HIGH, B.DECK_TOP - 1.0))]
    assert abs(s0 - (LOW_FROM - 0.4)) < 1e-6
    for k, (l, u) in enumerate(pieces):
        K.box(st, f"south_wall_{k}", s, l, u, M.cast, B.CAST_TILE)
    K.box(st, "deck_start_face", (B.DECK_START, B.DECK_START + 0.6), (B.TOP_BACK + SHY, 2 * CENTRE - B.TOP_BACK - SHY), (B.DECK_UNDER, B.DECK_TOP - SHY), M.cast, B.CAST_TILE)
    # [PHOTO south end][CABCAM] red_south, stopped: the plaza's beams over the trench, seven in sight between the camera's upper
    # edge and the opening. Their steps up the picture put them a fifteenth of the way to the opening apart, 2.0 +- 0.3 m
    for k, x in enumerate(np.arange(B.DECK_START + 2.0, LOW_FROM - 1.0, 2.0)):
        K.box(st, f"plaza_beam_{k}", (x, x + 0.4), (UPPER, FAR), (B.DECK_UNDER - 0.7, B.DECK_UNDER), M.cast, B.CAST_TILE, drop="z+")


MACHINES = (((355.5, 360.9), UPPER, 1), ((419.0, 423.4), FAR, -1))  # [GUESS] outside each row of gates, back to the wall
CASES = tuple((s, H.PANEL_L - 0.004, -1) for s in (371.0, 372.8, 374.6, 384.5, 395.4, 397.2, 399.0))  # [PHOTO 2017, 2018] in threes on the panelled wall


def furniture(st: K.Station, M) -> None:
    """[PLAN] the fare gates and the agent's booth, and an exit sign past each top step. [PHOTO September 2017, March 2018] maps
    and posters in black cases along the walls, ticket machines, and the board over the way to the trains; where
    each of those stands is a [GUESS]. All of it glows a little by itself, so it can be laid into the model without a bake."""
    glow = lambda name, colour, emit: K.material(name, colour, 0.45, emit=emit)  # noqa: E731
    P = SimpleNamespace(steel=glow("hall_steel", (0.46, 0.46, 0.45), 0.30), dark=M.trim, glass=M.glass, go=M.go, lamp=M.tube,
                        blue=glow("hall_blue", (0.012, 0.075, 0.26), 0.5), screen=glow("hall_screen", (0.10, 0.22, 0.45), 0.9))
    for k, (s, across) in enumerate(GATES):
        DN.fare_gates(st, P, f"gates_{k}", s, across, CONCOURSE)
    DN.agent_booth(st, P, "agent", *BOOTH, CONCOURSE)
    for name, s, hang in EXITS:
        A.board(st, M, f"hall_{name}", s, CENTRE, CONCOURSE + 2.6, {1: A.Face("up"), -1: A.Face("up")}, color=A.PALE, hang=hang)
    A.board(st, M, "hall_trains", 361.8, 0.85, CONCOURSE + 2.6, {1: A.Face("up"), -1: A.Face("up", "TO ALL TRAINS")}, color=A.PALE, hang=CEILING, wide=A.LONG)
    for k, (s, l, face) in enumerate(MACHINES):
        DN.ticket_machines(st, P, f"tickets_{k}", s, l + face * SHY, face, CONCOURSE)
    wide, high = B_SIGNS.SIZE["map"]
    for k, (s, l, face) in enumerate(CASES):
        is_map = k % 3 == 1
        width, tall = (wide + 0.10, high + 0.10) if is_map else (1.20, 1.55)
        uv = B_SIGNS.uv("map") if is_map else (0.25 * (k % 4), 0.0, 0.25 * (k % 4 + 1), 1.0)  # one of the four posters in ads.jpg
        D.map_case(st, f"hall_case_{k}", s, l + face * 0.004, (CONCOURSE + 0.80, CONCOURSE + 0.80 + tall), width, M.trim, M.boards if is_map else M.ads, uv, facing=face, proud=0.006)


def north_edge(st: K.Station, M) -> None:
    """[PHOTO north end, 2018][LIDAR] the deck's north edge over the open cut: the beam that carries the walkway,
    its parapet and the two steel beams over it, between posts. West and east of the cut the walkway runs on to
    exits A2 and B4 at the same height, and the plaza's own edge stands on either side behind it."""
    wide = (B.TOP_BACK, 2 * CENTRE - B.TOP_BACK)
    K.box(st, "deck_edge", (DECK_END - 0.6, DECK_END), wide, (B.CEIL_BEAM, CONCOURSE - SHY), M.cast, B.CAST_TILE)
    K.box(st, "deck_parapet", (DECK_END - 0.25, DECK_END), wide, (CONCOURSE, PARAPET), M.cast, B.CAST_TILE, drop="z-")
    for k, u in enumerate(BARS):
        K.box(st, f"edge_bar_{k}", (DECK_END - 0.30, DECK_END - 0.12), EAVES_L, (u, u + 0.25), M.grey)
    both = lambda o: K.mirrored(st, o)  # noqa: E731
    both(K.sweep(st, "exit_floor", [(B.CAP_OUT, CONCOURSE), (UPPER, CONCOURSE)], HALL_END, DECK_END, M.hall_pavers, (CENTRE, 20.0), tile=(B.BAND_EVERY * B.PAVER_TILE[0], B.PAVER_TILE[1])))  # [PHOTO March 2018, October 2026] red brick
    # these end 1 cm behind the long walls' faces, or the two would flicker
    both(K.box(st, "plaza_edge", (HALL_END - 0.4, HALL_END), (B.CAP_OUT, UPPER - 0.01), (CONCOURSE, B.DECK_TOP - SHY), M.cast, B.CAST_TILE))
    K.box(st, "plaza_edge_over", (HALL_END - 0.4, HALL_END), (UPPER - 0.01, FAR + 0.01), (CEILING - 0.6, B.DECK_TOP - SHY), M.cast, B.CAST_TILE)


def glass_roof(st: K.Station, M) -> None:
    """[LIDAR][PHOTO north end, bench] the gabled glass canopy over the cross walkway, on white steel frames. Its
    north end is glazed from the parapet up into the gable, so from the open cut it reads as a pale glass house
."""
    a, b = HALL_END - 0.4, DECK_END + 0.3
    (l0, l1), mid = EAVES_L, CENTRE
    for side, l in enumerate((l0, l1)):
        pane = [(a, l, EAVES), (b, l, EAVES), (b, mid, RIDGE), (a, mid, RIDGE)]
        C.sheet(st, f"roof_glass_{side}", pane, ((a + b) / 2, mid, 30.0), M.glass, crisp=True)
        for k in range(PURLINS + 1):
            t = k / PURLINS
            ll, u = l + (mid - l) * t, EAVES + (RIDGE - EAVES) * t
            K.box(st, f"roof_purlin_{side}_{k}", (a, b), (ll - 0.05, ll + 0.05), (u - 0.16, u - 0.02), M.paint)
    for k, s in enumerate(np.linspace(a + 0.1, b - 0.1, RAFTERS)):
        line = [(st.x(s), l0, EAVES - 0.12), (st.x(s), mid, RIDGE - 0.12), (st.x(s), l1, EAVES - 0.12)]
        K.pipe(st, f"roof_frame_{k}", line, 0.09, M.paint)
        K.pipe(st, f"roof_tie_{k}", [line[0], line[2]], 0.05, M.paint)
        for j, l in enumerate((l0, l1)):
            foot = CONCOURSE if s > HALL_END else B.DECK_TOP
            K.box(st, f"roof_post_{k}_{j}", (s - 0.1, s + 0.1), (l - 0.1, l + 0.1), (foot, EAVES), M.paint, drop="z- z+")
    g = b + 0.02  # off the end posts' faces, inside the mullions
    gable = [(g, l0, PARAPET), (g, l1, PARAPET), (g, l1, EAVES), (g, mid, RIDGE), (g, l0, EAVES)]
    C.sheet(st, "roof_gable", gable, (b + 30.0, mid, EAVES), M.glass, crisp=True)
    for k, l in enumerate(np.linspace(l0, l1, GABLE_BAYS + 1)):
        top = EAVES + (RIDGE - EAVES) * (1 - abs(l - mid) / (mid - l0))
        K.box(st, f"roof_mullion_{k}", (b - 0.06, b + 0.06), (l - 0.05, l + 0.05), (PARAPET, top), M.paint)
    for k, u in enumerate(GABLE_RAILS):
        K.box(st, f"roof_rail_{k}", (b - 0.06, b + 0.06), EAVES_L, (u, u + 0.12), M.paint)
    K.bake_lamp(st, "L_walkway", "AREA", (st.x((HALL_END + DECK_END) / 2), CENTRE, EAVES - 0.4), 300.0, (1.0, 0.96, 0.90), size=3.0)


def a1_walkway(st: K.Station, M) -> None:
    """[PLAN][CABCAM red_south f0588][PHOTO south end, 2018] exit A1: a concrete walkway along the wall over our
    track, a high fence of bars bent inward on its open side, and at its end a stair up to Geneva Avenue."""
    K.long_box(st, "a1_slab", WALK_S, WALK_L, (WALK_UNDER, CONCOURSE), M.cast, B.CAST_TILE, drop="y-")
    edge = WALK_L[1]
    K.long_box(st, "a1_kerb", WALK_S, (edge - 0.15, edge), (CONCOURSE, CONCOURSE + 0.25), M.cast, B.CAST_TILE, drop="z-")
    s0, s1, foot, knee = WALK_S[0], WALK_S[1] - 0.3, CONCOURSE + 0.25, CONCOURSE + 1.9
    top = (edge - 0.55, knee + 0.45)
    bar = K.prism(st, "a1_bar", [(edge - 0.09, foot), (edge - 0.07, foot), (edge - 0.07, knee), (top[0] + 0.02, top[1]), (top[0], top[1]), (edge - 0.09, knee)],
                  (s0, s0 + 0.018), M.galv, drop_top=False)
    pitch = 0.15  # wider than the photo's bars, so that they stay lines in the cab view
    K.array(bar, int((s1 - s0) / pitch), pitch)
    for k, (l, u) in enumerate(((edge - 0.08, foot + 0.1), (edge - 0.08, knee), top)):
        K.pipe(st, f"a1_fence_rail_{k}", [(st.x(s0), l, u), (st.x(s1), l, u)], 0.025, M.galv)
    parts = W._parts(M, M.cast)
    end = C.flights(st, parts, "a1_stair", s0, -1, STREET_L, CONCOURSE, STREET_STEPS, cheek=M.cast, cheek_up=0.85, rail=M.galv)
    street = CONCOURSE + STREET_STEPS * W.S.RISER
    K.box(st, "a1_street", (B.PORTAL_S + 0.25, end), (B.TOP_BACK + 0.02, STREET_L[1]), (street - 0.4, street), M.cast, B.CAST_TILE)


def south_headwall(st: K.Station, M) -> None:
    """[PHOTO south end, 2018] on the wall over the two tunnel mouths, seen from the platform: a grey door, a steel
    cabinet and a notice beside it, and four small lamps in a row above."""
    s = B.PORTAL_S + 0.25
    Doors.door(st, M, "south_door", (s, 5.0, B.PLAT), 1, M.grey, Doors.PLAIN, across=True, wide=0.96, high=2.15)
    K.box(st, "south_cabinet", (s, s + 0.30), (3.45, 4.05), (B.PLAT + 0.3, B.PLAT + 1.5), M.beige, drop="x-")
    K.picture(st, "south_notice", (st.x(s) + 0.02, 3.45, B.PLAT + 2.55), (0, 0.60, 0), (0, 0, -0.80), M.boards, uv=M.board_uv("notice"))
    for k in range(4):
        l = CENTRE - 2.1 + 1.4 * k
        K.box(st, f"south_lamp_{k}", (s, s + 0.22), (l - 0.14, l + 0.14), (5.30, 5.62), M.housing, drop="x-")
        K.box(st, f"south_lamp_lit_{k}", (s + 0.04, s + 0.18), (l - 0.10, l + 0.10), (5.29, 5.30), M.tube, crisp=True)


def build(st: K.Station, M) -> None:
    """Everything over the platform's ceiling. Cut the climbs' openings after this."""
    hall(st, M)
    furniture(st, M)
    south_wall(st, M)
    north_edge(st, M)
    glass_roof(st, M)
    a1_walkway(st, M)
    south_headwall(st, M)
