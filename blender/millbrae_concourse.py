"""The fare hall on Millbrae's terminal, over all the tracks, and what connects it to the platforms (build_station_millbrae.py).

Sources:
  [PHOTO]   Commons, data/stations/red_survey/millbrae/photos. "Millbrae station BART platform January 2026" and "Northbound
            Caltrain platform": from outside, an open floor under a steel roof, a railing round it and mint panelled rooms
            on it. "BART and Caltrain at Millbrae": on the shared platform, under the terminal, a row of fare gates between
            BART's side and Caltrain's.
  [WIKI]    https://en.wikipedia.org/wiki/Millbrae_station: the concourse spans the tracks, with the fare gates on it.
  [GUESS]   where the gates, the rooms and the lifts stand on the floor.

Self-check, no Blender needed: python3 blender/millbrae_concourse.py
"""
from __future__ import annotations

import hall_fittings as H
import station_down as D
import station_kit as K
from north_berkeley_climbs import balusters

PLAT = 1.07  # [SRC] station_open.py
LIFT_S, LIFT_HALF, LIFT_HIGH = (-18477.2, -18474.8), 1.0, 2.9  # between two columns
LIFTS = {"island": -10.4, "shared": 7.6}  # their middles across the platforms
CLIMB = (1.3, 1.9)  # build_station_millbrae.climb: how far a climb reaches to each side of its middle
CLIMBS = (-10.7, 6.8)  # the climbs' middles; both pairs arrive at the hall's two ends
LINES = {"east": -15.5, "west": 12.0}  # the lines of gates, past the climbs on both sides
GATES, BOOTH, TICKETS = (-18484.0, -18471.5), (-18470.9, -18468.0), (-18467.0, -18460.5)
FENCE = 1.4
ROOM_DEEP, ROOM_HIGH = 2.6, 3.4
ROOMS = ((-18519.0, -18503.0), (-18458.0, -18436.0))  # along each outer edge, clear of the way to the gates
TRANSFER, TRANSFER_L = (-18498.2, -18490.6), 7.5  # [PHOTO] the gates to Caltrain, between two of the platform's columns
STEPS = 4


def rail_spans(l: tuple[float, float]) -> list[tuple[float, float]]:
    """The railing along an end of the hall, with gaps at the tops of the climbs."""
    cuts = [l[0], *[x for mid in CLIMBS for x in (mid - CLIMB[0], mid + CLIMB[1])], l[1]]
    return list(zip(cuts[::2], cuts[1::2]))


def _rooms(st: K.Station, M, l: tuple[float, float], floor: float) -> None:
    """[PHOTO] mint panelled rooms along both outer edges, with a band of windows toward the hall."""
    for side, (back, sgn) in (("east", (l[0] + 0.3, 1)), ("west", (l[1] - 0.3, -1))):
        front = back + sgn * ROOM_DEEP
        for k, s in enumerate(ROOMS):
            K.box(st, f"hall_room_{side}_{k}", s, tuple(sorted((back, front))), (floor, floor + ROOM_HIGH), M.green, (2.4, 2.0), drop="z-")
            K.box(st, f"hall_room_{side}_{k}_roof", (s[0] - 0.2, s[1] + 0.2), tuple(sorted((back, front + sgn * 0.4))), (floor + ROOM_HIGH, floor + ROOM_HIGH + 0.15), M.cream)
            K.box(st, f"hall_room_{side}_{k}_glass", (s[0] + 0.8, s[1] - 0.8), tuple(sorted((front, front + sgn * 0.03))), (floor + 1.0, floor + 2.6), M.window_dark)
            n = round((s[1] - s[0] - 1.6) / 1.6)
            bar = K.box(st, f"hall_room_{side}_{k}_bar", (s[0] + 0.77, s[0] + 0.83), tuple(sorted((front, front + sgn * 0.06))), (floor + 0.95, floor + 2.65), M.mullion)
            K.array(bar, n + 1, (s[1] - s[0] - 1.6) / n)


def _transfer(st: K.Station, M, h, edge: float, low: float) -> None:
    """[PHOTO] the gates to Caltrain, and the steps down to its lower platform behind them. edge: where BART's floor ends."""
    D.fare_gates(st, h, "transfer", TRANSFER_L, TRANSFER, PLAT, along_s=False)
    if low >= PLAT - 0.01:  # one floor on both sides of the gates: no steps
        return
    rise = (PLAT - low) / (STEPS + 1)
    for k in range(STEPS):
        K.box(st, f"transfer_step_{k}", (TRANSFER[0] - 0.8, TRANSFER[1] + 0.8), (edge + 0.3 * k, edge + 0.3 * (k + 1)), (low, PLAT - rise * (k + 1)), M.fascia, drop="z- y-")


def obstacles() -> list[tuple[float, float, float, float]]:
    """What people on the shared platform walk round."""
    return [(*LIFT_S, LIFTS["shared"] - LIFT_HALF, LIFTS["shared"] + LIFT_HALF), (*TRANSFER, TRANSFER_L - D.CABINET[0] / 2, TRANSFER_L + D.CABINET[0] / 2)]


def build(st: K.Station, M, s: tuple[float, float], l: tuple[float, float], floor: float, edge: float, low: float) -> None:
    """s, l, floor: the terminal's slab. edge, low: where BART's floor ends on the shared platform and Caltrain's height."""
    h = H.finishes()
    K.sweep(st, "hall_floor", [(l[0], floor + 0.004), (l[1], floor + 0.004)], *s, M.floor, (0.0, floor + 5.0), tile=(3.0, 3.0))
    for k, at in enumerate((s[0] + 0.1, s[1] - 0.1)):  # open where a climb arrives
        for i, (l0, l1) in enumerate(rail_spans(l)):
            for j, u in enumerate((0.15, 0.5, 0.8, 1.07)):
                K.pipe(st, f"hall_end_{k}_{i}_{j}", [(st.x(at), l0, floor + u), (st.x(at), l1, floor + u)], 0.03, M.mullion)
    for side, at in enumerate((l[0] + 0.1, l[1] - 0.1)):
        for j, u in enumerate((0.15, 0.5, 0.8, 1.07)):
            K.pipe(st, f"hall_edge_{side}_{j}", [(st.x(s[0]), at, floor + u), (st.x(s[1]), at, floor + u)], 0.03, M.mullion)
    for side, line in LINES.items():
        D.fare_gates(st, h, f"gates_{side}", line, GATES, floor, along_s=False)
        D.agent_booth(st, h, f"booth_{side}", BOOTH, (line - 1.1, line + 1.1), floor)
        for k, span in enumerate(((s[0] + 0.1, GATES[0]), (BOOTH[1], s[1] - 0.1))):
            balusters(st, M.cream, f"gates_fence_{side}_{k}", [(span[0], line, floor), (span[1], line, floor)], FENCE)
        outer, sgn = (l[0] + 0.5, 1) if side == "east" else (l[1] - 0.5, -1)
        D.ticket_machines(st, h, f"tickets_{side}", TICKETS, outer, sgn, floor)
    _rooms(st, M, l, floor)
    for name, mid in LIFTS.items():
        H.shaft(st, M, h, f"lift_{name}", LIFT_S, (mid - LIFT_HALF, mid + LIFT_HALF), floor + LIFT_HIGH, [(PLAT, 1), (floor, 1)], M.green, (2.4, 2.0))
    _transfer(st, M, h, edge, low)


def self_check() -> None:
    assert [tuple(round(x, 1) for x in span) for span in rail_spans((-26.0, 18.6))] == [(-26.0, -12.0), (-8.8, 5.5), (8.7, 18.6)]
    assert ROOMS[0][1] < GATES[0] - 3.0 and TICKETS[1] < ROOMS[1][0], "the rooms stand in the way"
    assert GATES[1] < BOOTH[0] < BOOTH[1] < TICKETS[0]
    assert LIFT_S[0] > TRANSFER[1] and LINES["west"] + D.CABINET[0] / 2 < 18.6 - 0.5 - 0.7 - 1.5, "no way past the machines"
    print("millbrae_concourse: self-check passed")


if __name__ == "__main__":
    self_check()
