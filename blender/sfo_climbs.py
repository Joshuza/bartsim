"""The way out of SFO's steel enclosures: an open doorway, and behind it an escalator and a stair up to the fare
mezzanine (the boxes were closed, so nobody could leave the platform).

Used by blender/build_station_sfo.py for both enclosures of both islands. The station frame: s along the track,
l metres left of our track, u metres above the rail. Inside an enclosure a place is x: metres in from its front.

Sources:
  [PHOTO]  Wikimedia Commons, "San Francisco Airport station, March 2005" and "BART train at SFO station, July 2014":
           an escalator and a stair side by side climb from each island to the mezzanine, clad in brushed steel,
           under black signs with yellow letters.
  [CABCAM] the enclosures' size, see build_station_sfo.py.
  [SRC]    the building and escalator codes named in station_concourse.py and station_fittings.py.
  [GUESS]  nothing shows it. The real climbs stand under a wide opening in the ceiling; here they are inside the box.

Self-check, no Blender needed: python3 blender/sfo_climbs.py
"""
from __future__ import annotations

import math

import station_concourse as C
import station_fittings as F
import station_kit as K

PLAT = F.PLAT
HALF, WALL = 1.30, 0.10  # [CABCAM] half an enclosure's width, [GUESS] its walls
DEEP = 10.0  # [CABCAM] an enclosure's length
HEAD_U = PLAT + 2.75  # [GUESS] the doorway's head: a foot over the 80 in the code asks
STEPS = 23  # [SRC] 0.178 m each
FLOOR_U = PLAT + STEPS * F.RISER  # the mezzanine's floor
TOP_U = 7.10  # the shaft's ceiling, inside the hall's roof (its underside is at 7.2)
SPLIT = 0.10  # escalator on our track's side of this, stair on the other
ESC_X, STAIR_X = 0.4, 1.2  # [GUESS] the feet
CUT_X = (2.4, DEEP - WALL)  # the opening in the hall's ceiling


def slope_u(x: float) -> float:
    """The shaft's ceiling: level behind the doorway's head, then up along with the steps."""
    return min(TOP_U, HEAD_U + max(0.0, x - 0.3) * F.ESC_SLOPE)


def exits(front: float, d: int, mid: float) -> list[tuple]:
    """The two ways up for people.json (station_open.write_people)."""
    landing = C.flight_plan(STEPS)[0] * F.RISER
    return [(front + d * ESC_X, mid + (SPLIT - HALF + WALL) / 2, d, "up", "escalator"),
            (front + d * STAIR_X, mid + (SPLIT + HALF - WALL) / 2, d, "up", "stair", None, landing)]


def opening(front: float, d: int, mid: float) -> tuple:
    """The box to take out of the hall's ceiling (station_concourse.cut_openings); ceiling_u is added by the caller."""
    return tuple(sorted(front + d * x for x in CUT_X)), (mid - HALF + WALL, mid + HALF - WALL)


def doorway(st, M, name: str, front: float, d: int, mid: float, ceiling: float) -> None:
    """Everything inside one enclosure, and the frame of its doorway. front: s of the open end; d: the way it climbs.
    M needs steel, stair, fascia, handrail, dark, trim, lamp, pane, sign_dark and exit."""
    s = lambda x: front + d * x  # noqa: E731
    l0, l1 = mid - HALF + WALL, mid + HALF - WALL
    centre = (s(5.0), mid, 3.5)
    bend = 0.3 + (TOP_U - HEAD_U) / F.ESC_SLOPE
    end = DEEP - WALL
    side = [(0.0, PLAT), (end, PLAT), (end, TOP_U), (bend, TOP_U), (0.3, HEAD_U), (0.0, HEAD_U)]
    for k, l in enumerate((l0, l1)):
        C.sheet(st, f"{name}_in_{k}", [(s(x), l, u) for x, u in side], centre, M.steel, (2.4, 2.4))
    across = lambda a, b: [(s(a[0]), l0, a[1]), (s(a[0]), l1, a[1]), (s(b[0]), l1, b[1]), (s(b[0]), l0, b[1])]  # noqa: E731
    for k, (a, b) in enumerate((((0.0, HEAD_U), (0.3, HEAD_U)), ((0.3, HEAD_U), (bend, TOP_U)), ((bend, TOP_U), (end, TOP_U)))):
        C.sheet(st, f"{name}_roof_{k}", across(a, b), (s(5.0), mid, PLAT), M.steel, (2.4, 2.4))
    C.sheet(st, f"{name}_back", across((end, PLAT), (end, TOP_U)), centre, M.steel, (2.4, 2.4))
    _front(st, M, name, s, mid, d, ceiling)
    top = F.escalator(st, M, f"{name}_esc", s(ESC_X), d, (l0, mid + SPLIT), FLOOR_U, glass=False)
    C.flights(st, M, f"{name}_stair", s(STAIR_X), d, (mid + SPLIT, l1), PLAT, STEPS, landing_in=0.1)
    K.box(st, f"{name}_top", tuple(sorted((top, s(end)))), (l0, mid + SPLIT), (FLOOR_U - 0.3, FLOOR_U), M.stair, (1.0, 1.0))
    stair_top = s(STAIR_X + C.flights_run(STEPS))
    K.box(st, f"{name}_top_stair", tuple(sorted((stair_top, s(end)))), (mid + SPLIT, l1), (FLOOR_U - 0.3, FLOOR_U), M.stair, (1.0, 1.0))
    # daylight over the top landing, as from the mezzanine's glass walls [GUESS]
    K.box(st, f"{name}_daylight", tuple(sorted((s(end - 0.03), s(end - 0.002)))), (l0 + 0.15, l1 - 0.15), (FLOOR_U + 0.9, TOP_U - 0.12), M.daylight, crisp=True)
    _lamps(st, M, name, s, mid, bend)


def _front(st, M, name: str, s, mid: float, d: int, ceiling: float) -> None:
    """The steel round the doorway, and a black EXIT sign over it [PHOTO]."""
    for k, l in enumerate(((mid - HALF, mid - HALF + WALL), (mid + HALF - WALL, mid + HALF))):
        K.box(st, f"{name}_jamb_{k}", tuple(sorted((s(0.0), s(0.12)))), l, (PLAT, HEAD_U), M.steel, (2.4, 2.4), drop="z- z+")
    K.box(st, f"{name}_head", tuple(sorted((s(0.0), s(0.12)))), (mid - HALF, mid + HALF), (HEAD_U, ceiling), M.steel, (2.4, 2.4), drop="z- z+")
    K.box(st, f"{name}_sign", tuple(sorted((s(-0.08), s(0.0)))), (mid - 0.62, mid + 0.62), (HEAD_U + 0.30, HEAD_U + 0.68), M.sign_dark, crisp=True)
    t = K.text(st, f"{name}_sign_text", "EXIT", 0.20, M.exit, font=F.O.FONT, crisp=True)
    t.location = (st.x(s(-0.10)), mid, HEAD_U + 0.39)
    t.rotation_euler = (math.pi / 2, 0.0, -d * math.pi / 2)


def _lamps(st, M, name: str, s, mid: float, bend: float) -> None:
    """[GUESS] three strip lamps in the sloping ceiling, and the same light for the bake."""
    for k in range(3):
        a, b = (0.3 + (bend - 0.3) * (k + t) / 3 for t in (0.25, 0.75))
        strip = [(s(a), mid - 0.12, slope_u(a) - 0.02), (s(a), mid + 0.12, slope_u(a) - 0.02),
                 (s(b), mid + 0.12, slope_u(b) - 0.02), (s(b), mid - 0.12, slope_u(b) - 0.02)]
        C.sheet(st, f"{name}_lamp_{k}", strip, (s(bend), mid, -9.0), M.lamp, crisp=True)
        x = (a + b) / 2
        K.bake_lamp(st, f"L_{name}_{k}", "POINT", (st.x(s(x)), mid, slope_u(x) - 0.25), C.SLOPE_LAMP_W, (1.0, 0.95, 0.88), shadow_soft_size=0.2)


def self_check() -> None:
    esc_top = ESC_X + F.ESC_LANDING + (FLOOR_U - PLAT) / F.ESC_SLOPE
    stair_top = STAIR_X + C.flights_run(STEPS)
    assert max(esc_top, stair_top) < DEEP - WALL - 0.6, (esc_top, stair_top)  # a landing is left at the top
    assert TOP_U - FLOOR_U > 1.9 and HEAD_U - PLAT > C.HEADROOM
    for k in range(1, 100):  # headroom over both climbs, up to the height people go out of sight at
        x = k / 10
        step = min(FLOOR_U, PLAT + max(0.0, x - ESC_X - F.ESC_LANDING + F.ESC_STEP) * F.ESC_SLOPE)
        assert slope_u(x) - step > 1.9, (x, slope_u(x), step)
    (a, b), _ = opening(-100.0, -1, 4.4)
    assert slope_u(CUT_X[0]) < PLAT + 4.2 + 0.1 and b < -100.0 and a > -100.0 - DEEP
    print(f"sfo_climbs self-check passed: escalator to x {esc_top:.2f}, stair to x {stair_top:.2f}, floor at {FLOOR_U:.2f}")


if __name__ == "__main__":
    self_check()
