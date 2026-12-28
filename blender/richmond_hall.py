"""Richmond's way down, its hall under the platform and the glazed strip along its roof, for
build_station_richmond.py (a closed white box stood where the stair and escalator go down,
and the roof was one blank sheet).

Sources:
  [PLAN]   511 SF Bay "Richmond Station" transit map, revised 7 January 2026: the hall with its gates and agent's
           booth on the north side of the passage under the tracks, the escalator and stair side by side at its
           near edge, the elevator at its far end, about 30 m from the middle of the passage.
  [LIDAR]  USGS 3DEP: the roof at 4.9 m over the rail, a strip 1.5 m wide along its middle 0.2 to 0.3 m higher,
           through which some pulses reach the platform; the elevator's tower at s 41918 to 41929.
  [PHOTO]  Commons: "Under the canopy at Richmond station, April 2018" (the open glazed strip with bars across it
           and pale upright sides), "Under-track concourse at Richmond station, April 2018" (buff tiles, lamps in long
           rows), "Richmond station help desk with new faregates" (steel booth, columns faced in brown granite).
  [GUESS]  the hall's floor level, which way the stair climbs (the plan shows it leaving the hall toward the
           passage, so up toward smaller s), and where the machines stand.
"""
from __future__ import annotations

from pathlib import Path

import station_concourse as C
import station_down as D
import station_kit as K
from station_down import PLAT, Way

HALL_S, HALL_L = (41868.0, 41926.0), (2.6, 12.6)  # [PLAN] from the passage to the elevator, kept under the platform
HALL_U = (-4.45, -1.45)  # [GUESS] floor and ceiling; the passage's own ground lies about 4 to 5 m under the rail
BAND = (9.2, 9.6)  # [PHOTO] a dark band two tiles wide runs along the hall; [GUESS] where across it
TOP = 41885.0  # [PLAN] the top steps; the feet then land 11 m north, inside the hall
WAYS = {"stair": Way("stair", TOP, 1, (5.45, 7.45)), "escalator": Way("escalator", TOP, 1, (7.95, 9.65))}
STRIP = 0.75  # [LIDAR] half the glazed strip's width
BARS_EVERY = 0.8  # [PHOTO]


def opening() -> tuple[float, float]:
    """s from the top steps to the far end of the longer hole."""
    return TOP, max(max(D.way_box(w, HALL_U[1])[0]) for w in WAYS.values())


def check(hole: tuple[float, float]) -> None:
    assert all(abs(p - q) < 0.6 for p, q in zip(hole, opening())), f"build_station_richmond.STAIR_S {hole} is not {opening()}"


def way_down(st: K.Station, M, tex: Path) -> None:
    """The hall, the holes into it, and the stair and escalator with a wall round both. tex: the station's drawn pictures."""
    H = D.materials(wall=(0.34, 0.33, 0.31))  # [PHOTO] grey concrete
    tiles = K.material("ri_hall_tiles", (1, 1, 1), 0.4, tex=tex / "hall_floor.jpg")  # [PHOTO] buff tiles
    dark = K.material("ri_hall_band", (0.22, 0.20, 0.19), 0.4, tex=tex / "hall_floor.jpg", tint=True)  # [PHOTO April 2018, March 2021]
    granite = K.material("hall_granite", (1, 1, 1), 0.25, tex=tex / "granite.jpg")  # [YOUTUBE] IQp4yhdicoY still 030
    D.hall(st, H, "hall", HALL_S, HALL_L, HALL_U, lamps=4, floor=False)
    for k, (l0, l1, mat) in enumerate(((HALL_L[0], BAND[0], tiles), (*BAND, dark), (BAND[1], HALL_L[1], tiles))):
        C.sheet(st, f"hall_floor_{k}", [(s, l, HALL_U[0]) for s, l in ((HALL_S[0], l0), (HALL_S[1], l0), (HALL_S[1], l1), (HALL_S[0], l1))],
                (sum(HALL_S) / 2, l0, 0.0), mat)
    C.cut_openings(st, [D.way_box(w, HALL_U[1]) for w in WAYS.values()])
    for name, way in WAYS.items():
        D.way_down(st, M, H, name, way, HALL_U[0], HALL_U[1], wall=H.wall)
    s1 = opening()[1]
    outer = (WAYS["stair"].l[0], WAYS["escalator"].l[1])
    D.guard(st, M, "guard", (TOP, s1), outer, -1, M.fascia, high=1.0, rail=False)
    between = (WAYS["stair"].l[1], WAYS["escalator"].l[0])
    K.box(st, "guard_between", (TOP, s1), between, (PLAT, PLAT + 1.0), M.fascia, (3.0, 1.0), drop="z-")
    floor = HALL_U[0]
    for k, (s, l) in enumerate((s, l) for s in (41879.0, 41903.0, 41914.0) for l in (4.0, 11.2)):
        K.box(st, f"hall_column_{k}", (s - 0.45, s + 0.45), (l - 0.45, l + 0.45), (floor, HALL_U[1]), granite, drop="z- z+")
    D.fare_gates(st, H, "gates", 41906.5, (4.6, 10.4), floor)
    D.agent_booth(st, H, "booth", (41908.5, 41911.5), (8.4, 10.6), floor)
    D.ticket_machines(st, H, "machines", (41915.5, 41921.0), HALL_L[0] + 0.05, 1, floor)


def boards(st: K.Station, M) -> None:
    """[PHOTO] April 2018 and March 2021: posters and map cases along the hall's walls and a board over the gates.
    Which wall has which is a [GUESS]."""
    import advert_atlas
    import amber_boards
    import station_details as Details
    low, high = HALL_U[0] + 0.75, HALL_U[0] + 2.05
    n = 0
    for l, face in zip(HALL_L, (1, -1)):
        for s in (41871.5, 41874.0, 41897.0, 41899.5):
            is_map = s == 41874.0
            uv = (0.0, 0.0, 1.0, 1.0) if is_map else advert_atlas.uv(n, advert_atlas.RICHMOND)
            Details.map_case(st, f"hall_case_{n}", s, l + face * 0.004, (low, high), 1.45 if is_map else 1.2, M.trim, M.map if is_map else M.advert, uv, facing=face, proud=0.006)
            n += 1
    amber_boards.board(st, M, "hall_board", 41908.0, 7.0, HALL_U[1] - 0.42, {1: amber_boards.Face("up", "TO ALL TRAINS"), -1: amber_boards.Face("up")},
                       hang=HALL_U[1], wide=amber_boards.LONG)


def glazed_strip(st: K.Station, M, s: tuple[float, float], mid: float, ceiling: float, top: float) -> None:
    """The raised glass strip between the two halves of the roof: pale uprights, bars across, glass on top. [PHOTO] Nov 2025: seen from
    below it is the brightest thing overhead, so its backs and bars are pale and its glass clear (the roof edge's black made it navy)."""
    (a, b), up = s, top + 0.24
    for k, d in enumerate((-1, 1)):
        K.sweep(st, f"strip_side_{k}", [(mid + d * STRIP, ceiling), (mid + d * STRIP, up)], a, b, M.strip_panel, (mid, ceiling), tile=(1.3, 1.3))
        K.sweep(st, f"strip_back_{k}", [(mid + d * STRIP, top), (mid + d * STRIP, up)], a, b, M.strip_panel, (mid + d * 5, ceiling), tile=(2.0, 1.0))
    bar = K.box(st, "strip_bar", (a + 0.3, a + 0.38), (mid - STRIP, mid + STRIP), (up - 0.10, up), M.strip_panel)
    K.array(bar, int((b - a - 0.4) / BARS_EVERY) + 1, BARS_EVERY)
    K.long_box(st, "strip_glass", (a, b), (mid - STRIP - 0.06, mid + STRIP + 0.06), (up, up + 0.02), M.strip_glass, (2.0, 2.0), crisp=True)
