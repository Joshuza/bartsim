"""The two ends of Ashby's platform: the headwall where the ribbed vault stops, the low beamed ceiling between it and
the tunnels, the room that closes the island, and the dark passages the tracks run into (build_station_ashby.py).

Sources:
  [CABCAM]  BART's 2025 Cab Cam, northbound yYVpPqd66FA (359 to 364 s) and southbound 75uZBphGvhE (85 to 95 s): the vault ends
            at a concrete wall about 11 m before the platform does, and a pipe comes down the southern one; under its foot a low
            ceiling of long beams; the tan room stands across the island's end, and both tracks run on beside it into the dark.
  [PHOTO]   Commons, "Ashby station platform, May 2015.jpg", taken under the southern one: beams along the platform about 1.8 m
            apart, slats between them, short lamps lying across every bay about 1.6 m apart.
  [SRC]     tunnel_common.py: the tunnel box each track's passage has to meet (L.box).
  [GUESS]   the northern end is like the southern; how thick the beams are.

The emergency ways off each end of the island, beside the room: platform_end_exits.py.
"""
from __future__ import annotations

import math
from types import SimpleNamespace

import platform_end_exits as X
import station_doors as Doors
import station_kit as K
import way_boards as W

VAULT_IN = 11.0  # [CABCAM] the vault starts this far in from the platform's ends
PANELS_OUT = 3.0  # [CABCAM] the lit panels go on this far past them
LOW, SLAB = 4.05, 4.80  # the beams' underside, over the rail: as low as a train allows; [PHOTO] the slats about 0.7 m higher
BEAM_EVERY, BEAM_W = 1.8, 0.37  # [PHOTO] May 2015
LAMP_EVERY, LAMP_LONG = 1.6, 1.1  # [PHOTO] the same
ROOM_HALF, ROOM_GAP = 2.7, 0.6  # [CABCAM]
WHITE = (1.0, 0.96, 0.90)


def beamed(st: K.Station, M, name: str, s: tuple[float, float], l: tuple[float, float], u: tuple[float, float], skin,
           lamps: tuple[float, float] | None, rows: int = 2, power: float = 14.0, beam=None) -> None:
    """A ceiling of long beams from u[0] up to a skin at u[1], with short lamps across the bays within `rows` of the
    middle one. lamps: the stretch that has them; beam: the beams' material, the ceiling's without one."""
    mid, half = (l[0] + l[1]) / 2, (l[1] - l[0]) / 2
    K.sweep(st, f"{name}_skin", [(l[1], u[1]), (l[0], u[1])], *s, skin, (mid, u[1] - 3.0), tile=(2.0, 2.0))
    count = int(half / BEAM_EVERY + 0.5)
    for k in range(-count, count):
        at = mid + (k + 0.5) * BEAM_EVERY
        if abs(at - mid) + BEAM_W / 2 < half:
            K.long_box(st, f"{name}_beam_{k + count}", s, (at - BEAM_W / 2, at + BEAM_W / 2), (u[0], u[1]), beam or M.ceiling, (2.0, 2.0), drop="z+")
    if not lamps:
        return
    n = int((lamps[1] - lamps[0] - 0.8) / LAMP_EVERY) + 1
    for k in range(-rows, rows + 1):
        at, s0 = mid + k * BEAM_EVERY, lamps[0] + 0.7
        if abs(at - mid) + LAMP_LONG / 2 > half:
            continue
        lamp = K.box(st, f"{name}_lamp_{k + rows}", (s0, s0 + 0.16), (at - LAMP_LONG / 2, at + LAMP_LONG / 2), (u[1] - 0.10, u[1] - 0.04), M.tube, crisp=True)
        K.array(lamp, n, LAMP_EVERY)
        for j in range(0, n, 2):
            K.bake_lamp(st, f"L_{name}_{k + rows}_{j}", "POINT", (st.x(s0 + 0.08 + j * LAMP_EVERY), at, u[1] - 0.25), power, WHITE, shadow_soft_size=0.15)


def _end(st: K.Station, M, L, tag: str, p: float, out: int, box_end: float) -> None:
    """One end. p: the platform's end; out: +1 when the tunnels lie toward +s."""
    box_l, _, box_top = L.box
    span = lambda x, y: tuple(sorted((p + out * x, p + out * y)))  # noqa: E731
    K.box(st, f"headwall_{tag}", span(-VAULT_IN, 0.3 - VAULT_IN), (L.up_r, L.up_l), (LOW, L.crown), M.fascia, (3.0, 1.5), drop="z+")
    beamed(st, M, f"low_{tag}", span(0.3 - VAULT_IN, PANELS_OUT), (L.up_r, L.up_l), (LOW, SLAB), M.slats, span(0.6 - VAULT_IN, -0.4))
    # past the panels: a solid core between two passages as wide as the tunnels' boxes
    deep = tuple(sorted((p + out * PANELS_OUT, box_end)))
    K.box(st, f"passage_{tag}_top", deep, (L.up_r, L.up_l), (box_top, SLAB + 0.2), M.fascia, (3.0, 1.5), drop="z+")
    for k, l in enumerate(((L.up_r, L.wall_r), (box_l, L.sb - box_l), (L.wall_l, L.up_l))):
        K.box(st, f"passage_{tag}_{k}", deep, l, (L.deck, box_top), M.fascia, (3.0, 1.5), drop="z- z+")
    _room(st, M, L, tag, span)
    X.ways_out(st, M, tag, exits(L, p, out, box_end))
    for k, (w, sgn) in enumerate(((L.wall_r, 1), (L.wall_l, -1))):  # a pier closes the panels' hollow end
        K.box(st, f"panels_{tag}_stop_{k}", span(PANELS_OUT - 0.12, PANELS_OUT), tuple(sorted((w, w + sgn * 0.35))), (L.deck, L.ledge), M.fascia, (3.0, 1.5), drop="z-")


def _room(st: K.Station, M, L, tag: str, span) -> None:
    """[CABCAM] the tan room across the island's end, with a grey door, a red light over it and notices beside it."""
    K.box(st, f"room_{tag}", span(ROOM_GAP, PANELS_OUT), (L.mid - ROOM_HALF, L.mid + ROOM_HALF), (L.deck, SLAB), M.tiles, (2.0, 2.0), drop="z- z+")
    front = lambda x: span(ROOM_GAP - x, ROOM_GAP)  # noqa: E731
    wall, off = span(ROOM_GAP, ROOM_GAP)[0], front(1.0)
    Doors.door(st, M, f"room_{tag}_door", (wall, L.mid - 1.1, L.plat), 1 if off[1] > wall + 0.5 else -1, M.room_door, Doors.PLAIN, across=True)
    # [CABCAM, PHOTO 2026] the red light over the door is BART's lit emergency exit sign, as over the concourse's
    # emergency door (Commons, "Emergency exit of Ashby station 20261129"); it was a bare red box
    toward = 1 if off[1] > wall + 0.5 else -1
    W.emergency(st, M, f"room_{tag}_exit", wall, L.mid - 1.1, L.plat + 2.375, toward)
    for k, off in enumerate((0.7, 1.5, 2.2)):
        K.box(st, f"room_{tag}_notice_{k}", front(0.03), (L.mid + off - 0.22, L.mid + off + 0.22), (L.plat + 1.2, L.plat + 1.85), (M.blue, M.cove, M.cove)[k])


def exits(L, p: float, out: int, box_end: float) -> SimpleNamespace:
    """What platform_end_exits.ways_out needs at one end; the red signs hang just under the low beams. [PHOTO 2026] Commons,
    "Platforms of Ashby station - north 20261129": over the way out a red lit sign with white letters."""
    return SimpleNamespace(p=p, out=out, right=L.right, left=L.left, mid=L.mid, sb=L.sb, room_half=ROOM_HALF, room_front=ROOM_GAP,
                           room_back=PANELS_OUT, plat=L.plat, deck=L.deck, tile=L.tile, box_end=box_end, sign_u=LOW - 0.05, lettered=True)


def build(st: K.Station, M, L) -> None:
    _end(st, M, L, "in", L.p0, -1, L.a)
    _end(st, M, L, "out", L.p1, 1, L.b)
    s, l = L.p0 + VAULT_IN + 0.12, L.sb + 1.2  # [CABCAM] the grey pipe on the southern headwall, over the Millbrae-bound track
    K.pipe(st, "headwall_pipe", [(st.x(s), l, L.crown - 1.0), (st.x(s), l, LOW + 0.55), (st.x(s), l + 0.35, LOW + 0.25), (st.x(s), L.up_l - 0.05, LOW + 0.25)], 0.11, M.pole)


def self_check(L) -> None:
    box_l, box_r, box_top = L.box
    assert LOW > 4.0, "a train would touch the low ceiling"
    assert LOW < box_top < SLAB, "the passages must reach the tunnels' boxes"
    assert L.up_r < box_r < L.wall_r, "the pier beside the passage covers the tunnel box's edge"
    assert math.isclose(L.b - L.p1, L.p0 - L.a, abs_tol=0.01) and L.b - L.p1 > PANELS_OUT + 5.0
    assert ROOM_HALF < (L.left - L.right) / 2 - 0.6, "there is a platform edge left beside the room"
    X.self_check(exits(L, L.p1, 1, L.b))
