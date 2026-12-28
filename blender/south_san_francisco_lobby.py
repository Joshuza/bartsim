"""The inside of South San Francisco's fare lobby: the panelled walls beside the way in from the northern climb, their
doorways, the leaning pylons beyond them, the lamps in the roof and the round end of the opening over the middle climb.

[PHOTO] Commons, "Fare lobby at South San Francisco station, June 2018" (Pi.1415926535, CC BY-SA 3.0), taken from the northern front
looking south. A doorway is taken as 2.4 m high; the other heights and widths are read from the picture against it and the railing.
Called by south_san_francisco_hall.py; its self-check also checks the numbers here.
"""
from __future__ import annotations

import math

import station_concourse as C
import station_kit as K
from north_berkeley_climbs import balusters

INNER = 4.6  # [PHOTO] from the lobby's middle to the walls: 2.5 m beside the railing
WALL_END = -8052.0  # [PHOTO] the walls end a little past the opening's round end
PANEL_H = 3.5  # [PHOTO] white panels, then dark lattice windows up to the roof
DOORWAYS, DOOR_W, DOOR_H, JAMB, PROUD = (-8040.5, -8047.5), 1.9, 2.4, 0.35, 0.55  # [PHOTO] cream frames that stand out from the wall
PYLONS, PYLON_BASE = (-8055.2, -8061.0), 1.6  # [PHOTO] cream feet, white panels above, wider toward the top
LATTICE_EVERY = 0.75
LAMP_L, LAMP_EVERY = 2.6, 5.4  # [PHOTO] two rows of round lamps
ARC = 10  # pieces in the opening's round end


def lobby_walls(st: K.Station, M, L, floor_u: float, front: float, vaults: list) -> None:
    """vaults: the roof's arches between WALL_END and the front, with the span of s each one covers."""
    top = floor_u + PANEL_H
    for side, sgn in (("r", -1), ("l", 1)):
        def span(a: float, b: float) -> tuple[float, float]:
            return tuple(sorted((L.mid + sgn * a, L.mid + sgn * b)))
        name = f"lobby_in_{side}"
        K.box(st, f"{name}_panel", (WALL_END, front), span(INNER, INNER + 0.3), (floor_u, top), M.panel, (3.0, 3.0))
        for k, (s, v) in enumerate(((max(v.s[0], WALL_END), min(v.s[1], front)), v) for v in vaults):
            lattice(st, M, f"{name}_lattice_{k}", s, span(INNER + 0.1, INNER + 0.3), (top, head(L, v, INNER + 0.3)), L.mid + sgn * (INNER + 0.1), sgn)
        for k, (s, into, v) in enumerate(((front, -1, vaults[-1]), (WALL_END, 1, vaults[0]))):  # the walls' ends, across to the hall's own walls
            ls = [INNER + 0.3 + (v.half - INNER - 0.35) * j / 6 for j in range(7)]
            K.prism(st, f"{name}_end_{k}", [(L.mid + sgn * ls[-1], floor_u), (L.mid + sgn * ls[0], floor_u), *[(L.mid + sgn * l, head(L, v, l)) for l in ls]],
                    tuple(sorted((s, s + into * 0.3))), M.panel, tile=(3.0, 3.0))
        for k, s in enumerate(DOORWAYS):
            doorway(st, M, f"{name}_door_{k}", s, L.mid + sgn * INNER, -sgn, floor_u)
        for k, s in enumerate(PYLONS):
            v = vaults[0]
            foot, body = floor_u + PYLON_BASE, head(L, v, 7.0)
            lean = 0.6 * PYLON_BASE / (body - floor_u)
            ps = (s - 0.5, s + 0.5)
            K.prism(st, f"{name}_pylon_{k}_foot", [(L.mid + sgn * l, u) for l, u in ((5.6, floor_u), (6.6, floor_u), (6.6 + lean / 2, foot), (5.6 - lean, foot))], ps, M.pier)
            K.prism(st, f"{name}_pylon_{k}", [(L.mid + sgn * l, u) for l, u in ((5.6 - lean, foot), (6.6 + lean / 2, foot), (6.9, body), (5.0, body))], ps, M.panel, tile=(3.0, 3.0))
        s = (PYLONS[-1], WALL_END - 0.02)
        lattice(st, M, f"{name}_lattice_far", s, span(6.0, 6.2), (top, head(L, vaults[0], 6.2)), L.mid + sgn * 6.0, sgn)
        K.box(st, f"{name}_beam", s, span(5.9, 6.3), (top - 0.35, top), M.panel, (3.0, 3.0))


def head(L, v, l: float) -> float:
    """Just under the arch v at l metres from the lobby's middle."""
    return K.arch_height(L.mid + l, (L.mid - v.half, L.mid + v.half), v.spring, v.crown) - 0.05


def lattice(st: K.Station, M, name: str, s: tuple[float, float], l: tuple[float, float], u: tuple[float, float], face: float, sgn: int) -> None:
    """A dark window with upright bars on the face at l = face, which looks toward -sgn."""
    K.box(st, name, s, l, u, M.truss)
    n = max(1, round((s[1] - s[0]) / LATTICE_EVERY))
    bar = tuple(sorted((face - sgn * 0.05, face + sgn * 0.02)))
    for k in range(n):
        x = s[0] + (s[1] - s[0]) * (k + 0.5) / n
        K.box(st, f"{name}_bar_{k}", (x - 0.03, x + 0.03), bar, (u[0] + 0.01, u[1] - 0.01), M.beam)


def doorway(st: K.Station, M, name: str, s: float, face: float, out: int, floor_u: float) -> None:
    """A cream frame round a dark door, under a dark hood that slopes away from the wall; out: the way the wall looks."""
    half, proud, back = DOOR_W / 2, face + out * PROUD, face - out * 0.05
    across = tuple(sorted((back, proud)))
    for k, sgn in enumerate((-1, 1)):
        K.box(st, f"{name}_jamb_{k}", tuple(sorted((s + sgn * half, s + sgn * (half - JAMB)))), across, (floor_u, floor_u + DOOR_H), M.pier)
    K.box(st, f"{name}_lintel", (s - half + JAMB, s + half - JAMB), tuple(sorted((back, proud - out * 0.01))), (floor_u + DOOR_H - 0.3, floor_u + DOOR_H - 0.002), M.pier)
    K.box(st, f"{name}_leaf", (s - half + JAMB, s + half - JAMB), tuple(sorted((back, face + out * 0.04))), (floor_u, floor_u + DOOR_H - 0.3), M.mullion)
    K.prism(st, f"{name}_hood", [(back, floor_u + DOOR_H + 0.004), (proud + out * 0.05, floor_u + DOOR_H + 0.004), (proud + out * 0.05, floor_u + DOOR_H + 0.08), (back, floor_u + DOOR_H + 0.5)],
            (s - half - 0.05, s + half + 0.05), M.truss, drop_top=False)


def roof_lamps(st: K.Station, M, L, lobby: tuple[float, float], vaults: list) -> None:
    n = int((lobby[1] - lobby[0] - 2.0) / LAMP_EVERY)
    for k in range(n):
        s = lobby[0] + 1.0 + LAMP_EVERY * (k + 0.5)
        v = next(v for v in vaults if v.s[0] <= s <= v.s[1])
        for j, sgn in enumerate((-1, 1)):
            u = K.arch_height(L.mid + LAMP_L, (L.mid - v.half, L.mid + v.half), v.spring, v.crown)
            K.cylinder(st, f"lobby_lamp_{k}_{j}", s, L.mid + sgn * LAMP_L, (u - 0.13, u - 0.03), 0.14, M.lamp, 12, caps=True)


def round_end(st: K.Station, M, L, s1: float, half: float, low: float, floor_u: float) -> list[tuple[float, float, float]]:
    """[PHOTO] the opening's north end is a half circle. Fills the corners of the square cut and lines the curve.
    Returns the railing's points round it, from the right side to the left."""
    s0 = s1 - half
    arc = [(s0 + half * math.sin(math.pi * k / ARC), L.mid - half * math.cos(math.pi * k / ARC)) for k in range(ARC + 1)]
    for k, (a, b) in enumerate(zip(arc, arc[1:])):
        C.sheet(st, f"well_round_{k}", [(*a, low), (*b, low), (*b, floor_u + 0.02), (*a, floor_u + 0.02)], (s0, L.mid, (low + floor_u) / 2), M.fascia, (3.0, 3.0))
    mid = ARC // 2
    for side, part, corner in (("r", arc[:mid + 1], (s1, L.mid - half)), ("l", arc[mid:], (s1, L.mid + half))):
        for k, (a, b) in enumerate(zip(part, part[1:])):
            for tag, u, look, mat, tile in (("top", floor_u, 50.0, M.lobby_floor, (5.4, 5.4)), ("under", low + 0.02, -50.0, M.fascia, (3.0, 3.0))):
                C.sheet(st, f"well_corner_{side}_{k}_{tag}", [(*corner, u), (*a, u), (*b, u)], (s0, L.mid, look), mat, tile)
    path = [(s, l, floor_u) for s, l in arc]
    K.pipe(st, "well_round_curb", [(st.x(s), l, u + 0.05) for s, l, u in path], 0.05, M.steel)
    balusters(st, M.beam, "well_round_rail", path, C.GUARD)
    return path


def self_check(front: float, well: tuple[float, float], well_half: float, elevator_s: tuple[float, float]) -> None:
    assert WALL_END < well[1] - well_half and WALL_END > well[0], "[PHOTO] the walls end beside the opening"
    assert INNER - PROUD - well_half > 1.2, "room to walk between a doorway and the railing"
    assert all(WALL_END + DOOR_W < s < front - DOOR_W for s in DOORWAYS)
    assert elevator_s[1] + 2.0 < min(PYLONS) and max(PYLONS) + 0.5 < WALL_END
