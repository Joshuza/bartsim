"""West Oakland at street level, under and beside the platforms, for blender/build_station_west_oakland.py: the paving, the hall with its gates and booth, the brick buildings, the columns, and the
racks, lockers and lamps round them. The ways down to it are in blender/west_oakland_hall.py.

Sources: [PHOTO], [LIDAR], [PLAN] and [GUESS] as that file names them, and
  [OSM]  OpenStreetMap, data/osm/stations/west_oakland.json: the walkway under the tracks at s 19640.
"""
from __future__ import annotations

import math

import station_concourse as C
import station_down as D
import station_fittings as F
import station_doors as Doors
import station_kit as K
import west_oakland_hall as W

OTHER = 4.3  # the westbound track, as the builder's
DECK_UNDER = -2.3  # the aerial's underside (blender/build_west_oakland.py)
COLUMNS = (19593.6, 19614.9, 19636.2, 19657.5, 19678.8, 19700.1, 19721.4, 19742.7)  # [PHOTO][PLAN] 21.3 m apart
GATES_S = 19649.0  # [PLAN]
PORTAL_U = W.STREET + 2.67  # [PHOTO] the lower edge of the band over the ways in
KIOSK = ((19629.0, 19636.4), (0.2, 4.1))  # [PHOTO][PLAN] the brick building before the gates; its size [GUESS]
ROOMS = ((19665.6, 19698.0), (-1.7, 6.0))  # [PLAN] the brick building under the tracks, s 19665 to 19700
# [GUESS] heights that keep the paving just over the drawn ground along its two edges (station_ground.ground_under),
# which dips 1.2 m under the station where the lidar saw no street
PAVING = ((19612.0, -8.31, -8.21, -8.06, -7.97), (19620.0, -8.24, -8.20, -8.10, -8.00), (19628.0, -8.19, -8.03, -7.98, -7.95),
          (19634.0, -8.08, -7.63, -7.63, -7.85), (19639.0, -7.97, -7.34, -7.34, -7.77), (19644.0, -7.77, -7.34, -7.34, -7.72), (19649.0, -7.57, -7.34, -7.34, -7.61))
PAVING_L = (-14.0, -8.3, 12.6, 18.0)


def paving(st, M) -> None:
    """[PHOTO] the paving that runs from the kerb in under the station, and the red tile of the hall's floor [GUESS]."""
    for k, (a, b) in enumerate(zip(PAVING, PAVING[1:])):
        for j in range(3):
            ring = [(a[0], PAVING_L[j], a[j + 1]), (b[0], PAVING_L[j], b[j + 1]), (b[0], PAVING_L[j + 1], b[j + 2]), (a[0], PAVING_L[j + 1], a[j + 2])]
            for n, tri in enumerate((ring[:3], [ring[0], *ring[2:]])):  # two flat halves: the four corners are not level
                C.sheet(st, f"paving_{k}_{j}_{n}", tri, (a[0], 0.0, 50.0), M.floor, (3.0, 4.0))
    a, f0, f1, b = 19639.0, W.FLARE[0], W.FLARE[1], W.FLARE[3] + 0.6
    far = lambda x: (-1.66 - x, OTHER + 1.66 + x)  # noqa: E731
    (l0, l1), (m0, m1) = far(W.OUT - 0.1), far(9.9)
    ring = [(a, l0), (f0, l0), (f1, m0), (b, m0), (b, m1), (f1, m1), (f0, l1), (a, l1)]
    C.sheet(st, "hall_floor", [(s, l, W.STREET) for s, l in ring], (a, 2.0, 50.0), M.brick, (1.2, 1.2))


def hall(st, M, H) -> None:
    """The hall: lamps under its ceiling, the row of gates with the agent's booth, and what is bought outside them."""
    floor = W.STREET
    for k, l in enumerate((-0.6, 4.9)):
        D.lamp_row(st, H, f"hall_lamps_{k}", (19638.5, 19665.0), l, DECK_UNDER)
    for k, l in enumerate((-4.6, 8.9)):
        D.lamp_row(st, H, f"hall_lamps_bay_{k}", (19638.5, 19657.0), l, W.FOOT)
    D.fare_gates(st, H, "gates_south", GATES_S, (-3.0, 1.1), floor)  # the aerial's own column stands between the two rows
    D.fare_gates(st, H, "gates_north", GATES_S, (3.2, 7.6), floor)
    D.agent_booth(st, H, "booth", (GATES_S - 0.4, GATES_S + 2.2), (-5.9, -3.5), floor)  # [PLAN] on the south side
    K.box(st, "gates_fence", (GATES_S - 0.03, GATES_S + 0.03), (8.4, 10.7), (floor, floor + 1.9), M.mullion, (1.0, 1.0))
    (s0, s1), (l0, l1) = KIOSK
    for k, (l, out) in enumerate(((l0, -1), (l1, 1))):
        D.ticket_machines(st, H, f"tickets_{k}", (s0 + 2.4, s1 - 0.6), l, out, floor - 0.15)
    D.ticket_machines(st, H, "addfare", (19656.0, 19658.2), 1.0, -1, floor)  # [PLAN] inside the gates
    K.box(st, "addfare_back", (19655.8, 19658.4), (1.0, 3.3), (floor, floor + 2.6), M.brickwork, (1.6, 1.6), drop="z-")


def portals(st, M) -> None:
    """[PHOTO] the teal band with the station's name over each way in, between the brick building and the stair's wall."""
    (_, s0), (l0, l1) = KIOSK
    s1 = 19645.0
    for k, (l, out) in enumerate(((l0 - 0.6, -1), (l1 + 0.6, 1))):
        K.box(st, f"portal_band_{k}", (19627.0, s1), (l - 0.12, l + 0.12), (PORTAL_U, PORTAL_U + 0.5), M.fascia_paint, (2.0, 1.0))
        for j, s in enumerate((s0 + 0.3, s1 - 0.1)):
            K.box(st, f"portal_post_{k}_{j}", (s - 0.1, s + 0.1), (l - 0.1, l + 0.1), (W.STREET - 0.4, PORTAL_U), M.pole, drop="z- z+")
        F.lit_sign(st, M, f"portal_sign_{k}", "West Oakland", (s0 + s1) / 2, l + out * 0.14, PORTAL_U + 0.25, along=True, faces=(out,), cap=0.17)


def brick_buildings(st, M) -> None:
    """[PHOTO] red brick, blue doors, and a dark louvre strip under the deck."""
    for name, (s, l), top in (("kiosk", KIOSK, DECK_UNDER - 0.65), ("rooms", ROOMS, DECK_UNDER - 0.05)):
        K.box(st, f"{name}_walls", s, l, (W.STREET - 1.2, top - 0.75), M.brickwork, (1.6, 1.6), drop="z-")
        K.box(st, f"{name}_louvre", (s[0] + 0.05, s[1] - 0.05), (l[0] + 0.05, l[1] - 0.05), (top - 0.75, top), M.trim, (1.0, 1.0))
    (s0, s1), (l0, l1) = ROOMS
    for k, s in enumerate((s0 + 6.0, s0 + 13.0, s0 + 21.0, s1 - 4.0)):
        for j, l in enumerate((l0, l1)):
            Doors.door(st, M, f"rooms_door_{k}_{j}", (s, l, W.STREET), (-1, 1)[j], M.door_blue, Doors.ROOM_PAIR, wide=1.8)
            K.box(st, f"rooms_step_{k}_{j}", (s - 0.95, s + 0.95), (l - 0.45, l) if j == 0 else (l, l + 0.45), (W.STREET - 0.6, W.STREET), Doors.step(M), drop="z-")  # the street falls away here
    for k, P_l in enumerate(((-1.66 - W.SHED[0], l0), (l1, OTHER + 1.66 + W.SHED[0]))):  # the hall's east end, beside the rooms
        s = W.FLARE[3] + 0.5
        K.box(st, f"hall_end_{k}", (s, s + 0.2), P_l, (W.STREET - 0.4, W.BASE), M.column, (3.0, 3.0), drop="z-")
        K.box(st, f"hall_end_glass_{k}", (s + 0.09, s + 0.11), P_l, (W.BASE, W.FOOT), M.glass, crisp=True)
        n = 5
        for j in range(n + 1):
            l = P_l[0] + (P_l[1] - P_l[0]) * j / n
            K.box(st, f"hall_end_bar_{k}_{j}", (s + 0.06, s + 0.14), (l - 0.03, l + 0.03), (W.BASE, W.FOOT), M.mullion, drop="z- z+")


def columns(st, M, P: W.Side, plain_wall: float) -> None:
    """[PHOTO] square concrete columns, and the cap over each that comes out through the wall with its faces
    sloped. plain_wall: x of the platform's outer wall where there is no bay."""
    for k, s in enumerate(COLUMNS):
        under_bay = W.ENDS[0] < s < W.ENDS[1]
        wall = W.OUT if under_bay else plain_wall
        inside = W.FLARE[0] < s < W.FLARE[3]  # [PLAN] in the hall the column stands farther out, with no cap to be seen
        x = wall - 1.4 if inside else wall - 3.2
        foot = W.STREET - 1.4
        W.box(st, P, f"column_{k}", (s - 0.65, s + 0.65), (x - 0.65, x + 0.65), (foot, W.FOOT if inside else -2.6), M.column, (3.0, 3.0), drop="z- z+")
        if inside:
            continue
        covered = W.BOX[0] - 8.0 < s < W.BOX[1]  # behind the outer stairs the cap stops at the wall
        nose = [(wall, W.FOOT - 0.01), (wall, -1.9)] if covered else [(wall, 0.75), (wall + 0.75, 0.55), (wall + 1.1, -1.15), (wall + 0.5, -1.75)]
        outline = [(x - 2.2, W.FOOT - 0.01), *([] if covered else [(wall, W.FOOT - 0.01)]), *nose, (x + 0.7, -2.9), (x - 0.7, -2.9), (x - 2.2, -2.2)]
        K.prism(st, f"{P.tag}_cap_{k}", [(P.l(a), u) for a, u in outline], (s - 1.0, s + 1.0), M.column, drop_top=False, tile=(3.0, 3.0))
    s = 19684.8
    W.box(st, P, "landing_column", (s - 0.4, s + 0.4), (9.0, 9.8), (W.STREET - 0.9, W.FOOT), M.column, (3.0, 3.0), drop="z- z+")  # [PHOTO]


def racks(st, M, P: W.Side) -> None:
    """[PHOTO] the hoops along the hall's wall, and the steel bike lockers beside the outer stair, where the
    lidar has boxes 1.35 m high."""
    for k in range(9):
        s, x, u = 19646.6 + 0.95 * k, 9.4, W.STREET - 0.35
        hoop = [(st.x(s), P.l(x + r * 0.38), u + h) for r, h in ((-1, 0.0), (-1, 0.65), (-0.6, 0.95), (0.6, 0.95), (1, 0.65), (1, 0.0))]
        K.pipe(st, f"{P.tag}_hoop_{k}", hoop, 0.03, M.handrail)
    runs = ((19667.0, 4, 10.5), (19678.2, 11, 10.5)) if P.sgn < 0 else ((19690.6, 6, 7.2),)
    for j, (s0, count, x) in enumerate(runs):
        for k in range(count):
            s = s0 + 1.02 * k
            W.box(st, P, f"locker_{j}_{k}", (s, s + 0.98), (x, x + 1.9), (W.STREET - 0.7, W.STREET + 1.05), M.cabinet, drop="z-")
            W.box(st, P, f"locker_gap_{j}_{k}", (s + 0.47, s + 0.51), (x + 1.9, x + 1.91), (W.STREET - 0.2, W.STREET + 1.0), M.trim)


def lamps(st, M, P: W.Side) -> None:
    """[PHOTO] the plaza's lamps: a grey post, a glass cup widening upward and a flat cap. And BART's own sign."""
    for k, s in enumerate((19630.0, 19652.0, 19668.5, 19684.0, 19699.0)):
        l, u = P.l(13.3 if P.sgn < 0 else 12.6), W.STREET - 0.9
        K.cylinder(st, f"{P.tag}_lamp_post_{k}", s, l, (u, u + 4.0), 0.06, M.cabinet, 8)
        K.lathe(st, f"{P.tag}_lamp_cup_{k}", [(0.12, 0.0), (0.24, 0.42)], s, l, u + 4.0, M.ink_light, 10, crisp=True)
        K.cylinder(st, f"{P.tag}_lamp_cap_{k}", s, l, (u + 4.42, u + 4.5), 0.34, M.cabinet, 12, caps=True)
    s, l, u = 19659.0, P.l(13.6 if P.sgn < 0 else 13.0), W.STREET
    K.cylinder(st, f"{P.tag}_bart_post", s, l, (u - 0.6, u + 2.4), 0.05, M.cabinet, 8)
    K.box(st, f"{P.tag}_bart_board", (s - 0.5, s + 0.5), (l - 0.05, l + 0.05), (u + 2.4, u + 3.2), M.sign, crisp=True)
    for out in (-1, 1):
        t = K.text(st, f"{P.tag}_bart_text_{out}", "BART", 0.24, M.blue, font=F.O.FONT, crisp=True)
        t.location, t.rotation_euler = (st.x(s), l + out * 0.055, u + 2.68), (math.pi / 2, 0.0, math.pi if out > 0 else 0.0)


def build(st, M, H, sides: list, plain_wall: float) -> None:
    paving(st, M)
    hall(st, M, H)
    portals(st, M)
    brick_buildings(st, M)
    for P in sides:
        columns(st, M, P, plain_wall)
        racks(st, M, P)
        lamps(st, M, P)
