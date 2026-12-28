"""What stands on Colma's fare mezzanine, its lifts, the stairs to the side platform and the guards along its sides
(build_station_colma.py).

Sources:
  [PHOTO]   Commons, data/stations/red_survey/colma/photos. "Platforms and fare mezzanine at Colma station, March 2018": a
            stair up to the mezzanine from the side platform too, steel and glass guards. "Under the mezzanine at Colma
            station, March 2018": a steel lift on each platform under the mezzanine.
  [LIDAR]   the way over our track to the street on the east, and the garage against the west side.
  [GUESS]   the gates across those two ways out, and everything's exact place.

Self-check, no Blender needed: python3 blender/colma_hall.py
"""
from __future__ import annotations

import hall_fittings as H
import station_concourse as C
import station_down as D
import station_fittings as F
import station_kit as K
from north_berkeley_climbs import balusters

PLAT = 1.07  # [SRC] station_open.py
LIFT_S, LIFT_HALF, LIFT_HIGH = (-5036.7, -5034.3), 0.95, 2.9  # between two of the island's columns
SIDE_LIFT_L = 18.2
SIDE_STAIR = (17.5, 19.3)
GATES, BOOTH = (-5044.0, -5032.0), (-5031.4, -5028.4)
EAST_LINE, WEST_LINE = -0.8, 21.4  # the rows of gates: across the way over our track, and before the garage
GUARD_HIGH = 1.95


def _guard(st: K.Station, M, name: str, s: tuple[float, float], l: float, floor: float) -> None:
    """[PHOTO] the steel and glass guard along a side of the mezzanine."""
    K.box(st, f"{name}_glass", s, (l - 0.02, l + 0.02), (floor, floor + GUARD_HIGH - 0.05), M.glass, crisp=True, drop="z-")
    for j, u in enumerate((0.12, 1.07, GUARD_HIGH)):
        K.pipe(st, f"{name}_rail_{j}", [(st.x(s[0]), l, floor + u), (st.x(s[1]), l, floor + u)], 0.035, M.handrail)
    n = max(1, round((s[1] - s[0]) / 1.5))
    for j in range(n + 1):
        x = st.x(s[0] + (s[1] - s[0]) * j / n)
        K.pipe(st, f"{name}_post_{j}", [(x, l, floor), (x, l, floor + GUARD_HIGH)], 0.03, M.handrail)


def build(st: K.Station, M, ends: tuple[float, float], sides: tuple[float, float], ways: tuple[float, float], mid: float, floor: float) -> None:
    """ends, sides, floor: the mezzanine's slab. ways: between which s people leave it, east and west. mid: the island's middle."""
    h = H.finishes()
    for tag, at in (("east", sides[0] + 0.05), ("west", sides[1] - 0.05)):
        for k, s in enumerate(((ends[0], ways[0]), (ways[1], ends[1]))):
            _guard(st, M, f"side_{tag}_{k}", s, at, floor)
    for tag, line in (("east", EAST_LINE), ("west", WEST_LINE)):
        D.fare_gates(st, h, f"gates_{tag}", line, GATES, floor, along_s=False)
        D.agent_booth(st, h, f"booth_{tag}", BOOTH, (line - 1.1, line + 1.1), floor)
        for k, s in enumerate(((ways[0], GATES[0]), (BOOTH[1], ways[1]))):
            balusters(st, M.handrail, f"gates_fence_{tag}_{k}", [(s[0], line, floor), (s[1], line, floor)], 1.5)
    for k, s in enumerate(ways):  # the fence turns back to the side's guard
        balusters(st, M.handrail, f"gates_turn_{k}", [(s, WEST_LINE, floor), (s, sides[1], floor)], 1.5)
    D.ticket_machines(st, h, "tickets", (ways[1] - 6.5, ways[1] - 1.0), sides[1] - 0.1, -1, floor)
    for tag, l in (("island", mid), ("side", SIDE_LIFT_L)):
        H.shaft(st, M, h, f"lift_{tag}", LIFT_S, (l - LIFT_HALF, l + LIFT_HALF), floor + LIFT_HIGH, [(PLAT, 1), (floor, 1)], M.steel, seams=True)
    count = C.risers(floor - PLAT)
    for e, d in enumerate((1, -1)):
        C.flights(st, M, f"side_stair_{e}", ends[e] - d * C.flights_run(count), d, SIDE_STAIR, PLAT, count, step=((floor - PLAT) / count, F.TREAD), cheek=M.beam)


def obstacles(mid: float) -> list[tuple[float, float, float, float]]:
    return [(*LIFT_S, mid - LIFT_HALF, mid + LIFT_HALF)]


def self_check() -> None:
    assert GATES[1] < BOOTH[0] and SIDE_STAIR[1] < 20.0 - 0.38, "the side platform's columns"
    assert SIDE_LIFT_L - LIFT_HALF > 15.2 + 1.66 and SIDE_LIFT_L + LIFT_HALF < 20.0 - 0.38
    print("colma_hall: self-check passed")


if __name__ == "__main__":
    self_check()
