"""Daly City's two flat roofs, the open steelwork joining them, and the beam that carries on along each
platform into the open, for build_station_daly_city.py (from outside the roofs were
blank grey sheets).

Sources:
  [LIDAR]   USGS 3DEP, the half-metre grid in data/open_air/red_south, lowered by 0.27 m so that its platforms lie at
            ours: roof tops at u 4.8, raised edges at 4.95; open beams across the tracks every 3.8 m with their
            tops at 4.67; the single beams past each end at 4.75; the long beam over each platform's open ends at 4.33.
  [PHOTO]   Commons: "Under the canopy ... March 2018" and "Platforms 1 and 2 ... north 20260809" (a ribbed steel deck on
            dark cross beams, which sit on one long beam over the columns; lamps in a line along that beam; a strip
            of steel mesh between beam and deck), "Daly City station from footbridge, March 2018" (a pale flat roof in
            sheets, the tracks' beams in plain grey, conduits along the top of the long beam), "West side ..." (the
            roof's edge: a steel channel with short posts under a thin raised edge, and a low fan box).
  [GUESS]   the drains and their number.
"""
from __future__ import annotations

import station_kit as K

SHORTEST_LAMP = 0.9
EVERY = 3.825  # [LIDAR] 28 equal spaces from the first beam to the last
TOP, RAISED = 4.80, 4.95  # [LIDAR]
CEILING = 4.56  # [GUESS] the ribbed deck is about 0.2 m thick with its covering
BEAM = (4.06, 4.50)  # [PHOTO] the cross beams under the deck, kept over the train's 4.0 m clearance
LONG_BEAM = (3.78, 4.33)  # [LIDAR] its top in the open; [PHOTO] about as deep as the cross beams
OPEN_BEAM = (4.14, 4.67)  # [LIDAR] its top, over the tracks
GANTRY = (4.20, 4.75)  # [LIDAR] its top, the beams across past each end
MESH_U = (4.33, 4.56)


def roof(st: K.Station, M, name: str, s: tuple[float, float], l: tuple[float, float]) -> None:
    """One roof: covering, ribbed ceiling, raised edge, steel channel with short posts, cross beams."""
    (a, b), (l0, l1) = s, l
    mid = (l0 + l1) / 2
    K.sweep(st, f"{name}_top", [(l0 + 0.2, TOP), (l1 - 0.2, TOP)], a + 0.2, b - 0.2, M.roof, (mid, 20.0), tile=(7.65, 7.65))
    K.sweep(st, f"{name}_ceiling", [(l0 + 0.1, CEILING), (l1 - 0.1, CEILING)], a, b, M.ceiling, (mid, 0.0), tile=(1.0, 1.0))
    for k, (edge, d) in enumerate(((l0, 1), (l1, -1))):
        K.sweep(st, f"{name}_edge_{k}", [(edge + d * 0.2, TOP), (edge + d * 0.2, RAISED), (edge - d * 0.04, RAISED), (edge - d * 0.04, 4.62), (edge + d * 0.1, 4.62)],
                a, b, M.frame, (edge - d * 0.5, 5.2), tile=(2.0, 1.0))
        K.sweep(st, f"{name}_channel_{k}", [(edge + d * 0.12, BEAM[1] + 0.06), (edge, BEAM[1] + 0.06), (edge, BEAM[0]), (edge + d * 0.12, BEAM[0])],
                a, b, M.frame, (edge - d * 3.0, 4.2), tile=(2.0, 1.0))
        stub = K.box(st, f"{name}_stub_{k}", (a + 0.25, a + 0.40), tuple(sorted((edge - d * 0.07, edge + d * 0.02))), (BEAM[0], 4.64), M.frame)
        K.array(stub, round((b - a) / EVERY) + 1, (b - a - 0.65) / round((b - a) / EVERY))
    for k, (end, d) in enumerate(((a, 1), (b, -1))):
        K.box(st, f"{name}_end_{k}", tuple(sorted((end, end + d * 0.2))), (l0 - 0.04, l1 + 0.04), (BEAM[0], RAISED), M.frame)
    beam = K.box(st, f"{name}_beam", (a + 0.25, a + 0.41), (l0 + 0.02, l1 - 0.02), BEAM, M.beam, drop="z+")
    K.array(beam, round((b - a) / EVERY) + 1, (b - a - 0.65) / round((b - a) / EVERY))
    _on_top(st, M, name, s, l)


def _on_top(st: K.Station, M, name: str, s: tuple[float, float], l: tuple[float, float]) -> None:
    """[PHOTO] the covering's raised seams, a pipe along it, fan boxes; [GUESS] drains."""
    (a, b), (l0, l1) = s, l
    seam = K.box(st, f"{name}_seam", (a + EVERY, a + EVERY + 0.06), (l0 + 0.2, l1 - 0.2), (TOP, TOP + 0.03), M.seam, drop="z-")
    K.array(seam, round((b - a) / EVERY) - 1, EVERY)
    middle = (l0 + l1) / 2
    K.pipe(st, f"{name}_pipe", [(st.x(a + 3.0), middle + 0.6, TOP + 0.10), (st.x(b - 3.0), middle + 0.6, TOP + 0.10)], 0.035, M.steel)
    for k in range(4):
        x = a + (b - a) * (k + 0.5) / 4
        K.cylinder(st, f"{name}_drain_{k}", x + 2.0, middle - 1.2, (TOP, TOP + 0.05), 0.16, M.rubber, 10, caps=True)
        if k % 2 == 0:
            K.box(st, f"{name}_fan_{k}", (x - 0.45, x + 0.45), (middle - 0.5, middle + 0.4), (TOP, TOP + 0.42), M.frame, drop="z-")
            K.box(st, f"{name}_fan_cap_{k}", (x - 0.6, x + 0.6), (middle - 0.65, middle + 0.55), (TOP + 0.42, TOP + 0.50), M.steel)


def open_steel(st: K.Station, M, s: tuple[float, float], l: tuple[float, float], gantries: tuple[float, ...], across: tuple[float, float]) -> None:
    """[LIDAR] the bare beams over the two western tracks, and one beam right across past each end."""
    (a, b) = s
    beam = K.box(st, "open_beam", (a + 0.20, a + 0.48), (l[0] + 0.0, l[1] - 0.0), OPEN_BEAM, M.open_steel, drop="y- y+")
    K.array(beam, round((b - a) / EVERY) + 1, (b - a - 0.65) / round((b - a) / EVERY))
    for k, x in enumerate(gantries):
        K.box(st, f"gantry_{k}", (x - 0.2, x + 0.2), across, GANTRY, M.open_steel)


def lamp_pieces(x0: float, x1: float, gaps: tuple) -> list[tuple[float, float]]:
    """What the gaps leave of a lamp from x0 to x1. Pieces under SHORTEST_LAMP are left out. [PHOTO] the troughs run on up to
    each name board (Platforms_1_and_2_of_Daly_City_station_20260813.jpg); whole lamps left 18 m dark by night."""
    left = [(x0, x1)]
    for g0, g1 in gaps:
        left = [piece for a, b in left for piece in ((a, min(b, g0)), (max(a, g1), b)) if piece[1] > piece[0]]
    return [(a, b) for a, b in left if b - a >= SHORTEST_LAMP]


def long_beam(st: K.Station, M, name: str, s: tuple[float, float], l: float, under_roof: bool, gaps: tuple = ()) -> None:
    """[PHOTO] the beam on the columns. In the open three conduits lie on it; under the roof a strip of mesh fills
    the gap up to the deck. A line of lamps hangs along each side, in the open too ([CABCAM] cK6rSb_XNwo 420 s, stopped
    at the south end: a pale strip under both long beams), where it breaks for what hangs from the beam (gaps, s ranges)."""
    a, b = s
    K.box(st, f"{name}_web", (a, b), (l - 0.17, l + 0.17), LONG_BEAM, M.beam if under_roof else M.frame)
    if not under_roof:
        for k, (d, r) in enumerate(((-0.10, 0.035), (0.0, 0.045), (0.11, 0.03))):
            K.pipe(st, f"{name}_conduit_{k}", [(st.x(a), l + d, LONG_BEAM[1] + r), (st.x(b), l + d, LONG_BEAM[1] + r)], r, M.steel)
        for k, d in enumerate((-1, 1)):
            side = tuple(sorted((l + d * 0.17, l + d * 0.33)))
            for j in range(int((b - a - 1.0) / EVERY)):
                x = a + 0.6 + j * EVERY
                for n, (x0, x1) in enumerate(lamp_pieces(x, x + 3.6, gaps)):
                    key = f"{k}_{j}_{n}"
                    K.box(st, f"{name}_lamp_case_{key}", (x0, x1), side, (LONG_BEAM[0] + 0.03, LONG_BEAM[0] + 0.13), M.open_steel)
                    K.box(st, f"{name}_lamp_{key}", (x0 + 0.05, x1 - 0.05), (side[0] + 0.02, side[1] - 0.02), (LONG_BEAM[0] - 0.01, LONG_BEAM[0] + 0.03), M.lamp, crisp=True)
        return
    K.box(st, f"{name}_mesh", (a, b), (l - 0.03, l + 0.03), MESH_U, M.beam)
    for k, d in enumerate((-1, 1)):
        side = tuple(sorted((l + d * 0.17, l + d * 0.33)))
        case = K.box(st, f"{name}_lamp_case_{k}", (a + 0.6, a + 4.2), side, (LONG_BEAM[0] + 0.03, LONG_BEAM[0] + 0.13), M.open_steel)
        lamp = K.box(st, f"{name}_lamp_{k}", (a + 0.65, a + 4.15), (side[0] + 0.02, side[1] - 0.02), (LONG_BEAM[0] - 0.01, LONG_BEAM[0] + 0.03), M.lamp, crisp=True)
        for part in (case, lamp):
            K.array(part, int((b - a - 1.0) / EVERY), EVERY)
