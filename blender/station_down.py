"""The way down from a platform to the street-level hall, shared by the raised and open-air stations:
real stairs and escalators through a hole in the platform, and the lit hall at their foot.

How a station uses it, with its platforms already modelled and nothing yet standing in the holes:
  ways = [Way("escalator", top, d, l), ...]        plain numbers, no Blender; d is the way DOWN (+1 toward larger s)
  hall(st, H, "hall", s, l, u)                     the room below, or nothing where the street is open
  C.cut_openings(st, [way_box(w, under) for w in ways])
  for w in ways: way_down(st, M, H, name, w, street, under)
  guard(...)                                       the wall or rail round each hole
  fare_gates(...), agent_booth(...), ticket_machines(...)   what stands in the hall

Frame and units as the kit: s along the track, l metres left of it, u metres above top of rail.

Sources:
  [SRC]    station_fittings.py: escalators at 30 degrees (ASME A17.1), 7 in risers and 11 in treads
           (California Building Code 1011.5); station_concourse.py: 80 in of headroom (1011.3), landings.
           California Building Code 1015.3: guards 42 in high.
  [GUESS]  the sizes of the gates, booths and ticket machines, judged from photos of BART's halls.

Self-check, no Blender needed: python3 blender/station_down.py
"""
from __future__ import annotations

import math
from types import SimpleNamespace
from typing import NamedTuple

import station_concourse as C
import station_fittings as S
import station_kit as K

PLAT = 1.07  # station_open.PLAT, which needs Blender to import
GATE_HIGH = 1.83  # [GUESS] the clear doors of the new gates, about head height
CABINET = (1.65, 0.26, 1.05)  # [GUESS] a gate cabinet's length, width and height
LANE, WIDE_LANE = 0.60, 0.92  # [GUESS] between two cabinets; the accessible lane is the wide one


class Way(NamedTuple):
    """One stair or escalator going down from the platform."""
    kind: str  # "stair" or "escalator"
    top: float  # s of the top step
    d: int  # the way down: +1 toward larger s
    l: tuple[float, float]
    hole: float | None = None  # length of the opening from the top step, or None for just enough headroom

    def s(self, x: float) -> float:
        return self.top + self.d * x

    def span(self, a: float, b: float) -> tuple[float, float]:
        return tuple(sorted((self.s(a), self.s(b))))


def slope(kind: str) -> float:
    return S.ESC_SLOPE if kind == "escalator" else S.RISER / S.TREAD


def run(way: Way, street: float) -> float:
    """Length along the track from the top step to the foot."""
    rise = PLAT - street
    if way.kind == "escalator":
        return S.ESC_LANDING + rise / S.ESC_SLOPE
    return C.flights_run(C.risers(rise))


def to_landing(way: Way, street: float) -> float | None:
    """Metres from the platform down to a stair's first landing (station_concourse.flights), or None without one."""
    count = C.risers(PLAT - street)
    riser = (PLAT - street) / count
    plan = C.flight_plan(count, riser)
    return plan[-1] * riser if way.kind == "stair" and len(plan) > 1 else None


def foot(way: Way, street: float) -> float:
    return way.s(run(way, street))


def hole_length(way: Way, under: float) -> float:
    """How far the opening goes on from the top step: until a head clears the floor's underside (under)."""
    return way.hole or (PLAT - under + C.HEADROOM) / slope(way.kind) + 0.3


def way_box(way: Way, under: float) -> C.Box:
    """What to take out of the platform for this way, for station_concourse.cut_openings."""
    return way.span(0.0, hole_length(way, under)), way.l, (under - 0.12, PLAT + 0.05)  # 0.12: past the hall's lamps


# ================================================================ the climb and its shaft

def materials(wall: tuple[float, float, float] = (0.60, 0.56, 0.48), floor: tuple[float, float, float] = (0.20, 0.085, 0.06)) -> SimpleNamespace:
    """The hall's surfaces; give a station's own wall and floor colour. Walls, floor and ceiling carry proc_shared.py's
    joints and grime under that colour."""
    import proc_shared as T
    m = K.material

    def worn(name: str, colour: tuple[float, float, float], rough: float):
        return m(name, tuple(min(1.0, c / T.MEAN) for c in colour), rough, tex=T.OUT / f"{name}.jpg", tint=True)
    return SimpleNamespace(
        wall=worn("hall_wall", wall, 0.75), floor=worn("hall_floor", floor, 0.55), ceiling=worn("hall_ceiling", (0.46, 0.45, 0.42), 0.85),
        dark=m("hall_dark", (0.03, 0.032, 0.036), 0.5), steel=m("hall_steel", (0.50, 0.51, 0.52), 0.35, 0.8),
        blue=m("hall_blue", (0.012, 0.075, 0.26), 0.45), lamp=m("hall_lamp", (1.0, 0.96, 0.88), 0.5, emit=3.0),
        glass=m("hall_glass", (0.05, 0.068, 0.075), 0.08, alpha=0.3, double=True), go=m("hall_go", (0.03, 0.55, 0.20), 0.5, emit=1.4),
        screen=m("hall_screen", (0.30, 0.55, 0.85), 0.4, emit=0.9))


def shaft(st: K.Station, name: str, s: tuple[float, float], l: tuple[float, float], under: float, mat) -> None:
    """The cut edge of the platform round a hole: four upright faces from the floor to its underside."""
    mid = (sum(s) / 2, sum(l) / 2, (under + PLAT) / 2)
    corners = [(s[0], l[0]), (s[1], l[0]), (s[1], l[1]), (s[0], l[1])]
    for k, ((s0, l0), (s1, l1)) in enumerate(zip(corners, corners[1:] + corners[:1])):
        C.sheet(st, f"{name}_shaft_{k}", [(s0, l0, under), (s1, l1, under), (s1, l1, PLAT), (s0, l0, PLAT)], mid, mat)


def way_down(st: K.Station, M, H: SimpleNamespace, name: str, way: Way, street: float, under: float, wall=None,
             glass: bool = False, **look) -> float:
    """The climb, whole, from the street to the platform, and the cut edges of its hole. glass: see-through
    escalator sides. look: passed to station_fittings.stair. Returns the s of its foot."""
    at = foot(way, street)
    if way.kind == "escalator":
        S.escalator(st, M, name, at, -way.d, way.l, PLAT, u0=street, glass=glass)
        _escalator_head(st, M, H, name, way, street)
    else:
        count = C.risers(PLAT - street)
        C.flights(st, M, name, at, -way.d, way.l, street, count, step=((PLAT - street) / count, S.TREAD), **look)
    shaft(st, name, way.span(0.0, hole_length(way, under)), way.l, under, wall or H.wall)
    return at


def _escalator_head(st: K.Station, M, H: SimpleNamespace, name: str, way: Way, street: float) -> None:
    """Where the escalator meets the platform: the comb plate, and both sides run on level and turn down."""
    on = 1.3  # [GUESS] how far the newels stand back from the top step
    l0, l1 = way.l
    rest = ((PLAT - street) / S.ESC_SLOPE) % S.ESC_STEP  # the kit lays whole steps from the foot: the plate covers what is left over
    K.box(st, f"{name}_head", way.span(-on, rest), (l0 + 0.25, l1 - 0.25), (PLAT, PLAT + 0.012), H.steel, drop="z-")
    for k, (outer, inner) in enumerate(((l0, l0 + 0.25), (l1, l1 - 0.25))):
        band, mid = tuple(sorted((outer, inner))), (outer + inner) / 2
        K.box(st, f"{name}_head_skirt_{k}", way.span(-on, 0.0), band, (PLAT, PLAT + 0.22), H.steel, drop="z-")
        K.box(st, f"{name}_head_side_{k}", way.span(-on + 0.1, 0.0), (mid - 0.012, mid + 0.012), (PLAT + 0.22, PLAT + S.ESC_RAIL - 0.05), H.steel, drop="z-")
        at = lambda x, u: (st.x(way.s(x)), mid, PLAT + u)  # noqa: E731
        K.pipe(st, f"{name}_head_rail_{k}", [at(0.0, S.ESC_RAIL), at(-on + 0.1, S.ESC_RAIL), at(-on - 0.12, S.ESC_RAIL - 0.1),
                                             at(-on - 0.14, 0.72), at(-on + 0.05, 0.55)], 0.042, M.trim)


def guard(st: K.Station, M, name: str, s: tuple[float, float], l: tuple[float, float], open_end: int, mat, high: float = 0.95,
          thick: float = 0.18, cap=None, rail: bool = True, skip: tuple[str, ...] = ()) -> None:
    """A low wall round a hole, with a steel rail on it up to the code's 42 in. open_end: the side people
    come in from (-1 the low-s end, +1 the high-s end). skip: sides left out because a wall of the
    station's own stands there, any of "l0", "l1", "end"."""
    a, b = s
    top, up = PLAT + high, PLAT + C.GUARD
    end = (a - thick, a) if open_end > 0 else (b, b + thick)
    parts = {"l0": ((a - thick, b + thick), (l[0] - thick, l[0])), "l1": ((a - thick, b + thick), (l[1], l[1] + thick)), "end": (end, l)}
    for side, (ps, pl) in parts.items():
        if side in skip:
            continue
        K.box(st, f"{name}_wall_{side}", ps, pl, (PLAT, top), mat, (3.0, 1.0), drop="z-")
        if cap is not None:
            K.box(st, f"{name}_cap_{side}", (ps[0] - 0.03, ps[1] + 0.03), (pl[0] - 0.03, pl[1] + 0.03), (top, top + 0.06), cap, drop="z-")
        if rail and up > top + 0.08:
            middle = sum(ps if side == "end" else pl) / 2
            ends = [(middle, pl[0]), (middle, pl[1])] if side == "end" else [(ps[0], middle), (ps[1], middle)]
            _rail(st, M.handrail, f"{name}_{side}", ends, top, up)


def _rail(st: K.Station, mat, name: str, ends: list[tuple[float, float]], foot_u: float, up: float, every: float = 1.5) -> None:
    """A steel rail between two (s, l) points at height up, on posts from foot_u."""
    K.pipe(st, f"{name}_rail", [(st.x(s), l, up) for s, l in ends], 0.025, mat)
    count = max(1, round(math.dist(*ends) / every))
    for k in range(count + 1):
        s, l = (p + (q - p) * k / count for p, q in zip(*ends))
        K.box(st, f"{name}_post_{k}", (s - 0.015, s + 0.015), (l - 0.015, l + 0.015), (foot_u, up), mat, drop="z- z+")


# ================================================================ the hall at the foot

def hall(st: K.Station, H: SimpleNamespace, name: str, s: tuple[float, float], l: tuple[float, float], u: tuple[float, float],
         lamps: int = 2, walls: tuple[str, ...] = ("s0", "s1", "l0", "l1"), floor: bool = True) -> None:
    """A lit room under the platform from floor u[0] to ceiling u[1], faces inward: single sheets, since it
    is only seen from inside, down the holes. Cut the holes in its ceiling afterwards with way_box.
    lamps: rows of them along the track. walls: which of its four sides to close. floor: False when the station lays its own."""
    (a, b), (l0, l1), (lo, hi) = s, l, u
    mid = ((a + b) / 2, (l0 + l1) / 2, (lo + hi) / 2)
    for part, h, mat in (("floor", lo, H.floor), ("ceiling", hi, H.ceiling))[0 if floor else 1:]:
        C.sheet(st, f"{name}_{part}", [(a, l0, h), (b, l0, h), (b, l1, h), (a, l1, h)], mid, mat)
    sides = {"s0": ((a, l0), (a, l1)), "s1": ((b, l0), (b, l1)), "l0": ((a, l0), (b, l0)), "l1": ((a, l1), (b, l1))}
    for side in walls:
        (p0, q0), (p1, q1) = sides[side]
        C.sheet(st, f"{name}_wall_{side}", [(p0, q0, lo), (p1, q1, lo), (p1, q1, hi), (p0, q0, hi)], mid, H.wall)
    for r in range(lamps):
        lamp_row(st, H, f"{name}_lamps_{r}", (a + 1.0, b - 1.0), l0 + (l1 - l0) * (r + 0.5) / lamps, hi)


def lamp_row(st: K.Station, H: SimpleNamespace, name: str, s: tuple[float, float], l: float, ceiling: float, every: float = 3.6) -> None:
    """Long lamps end to end under a ceiling."""
    lamp = K.box(st, name, (s[0], s[0] + 2.4), (l - 0.14, l + 0.14), (ceiling - 0.10, ceiling - 0.01), H.lamp, crisp=True, drop="z+")
    K.array(lamp, max(1, int((s[1] - s[0] - 2.4) / every) + 1), every)


def fare_gates(st: K.Station, H: SimpleNamespace, name: str, at: float, across: tuple[float, float], floor: float, along_s: bool = True) -> None:
    """A row of BART's new gates: steel cabinets with a green light on each end and clear doors between.
    along_s: people walk along the track, so the row stands across it at s `at`, from l across[0] to
    across[1]; otherwise they walk across it and the row runs along s at l `at`. The last lane is the wide one."""
    long, wide, high = CABINET
    a, b = across
    count = max(1, int((b - a - wide - WIDE_LANE) / (wide + LANE)) + 1)
    starts = [a + k * (wide + LANE) for k in range(count)]
    starts += [starts[-1] + wide + WIDE_LANE]

    def part(n: str, walk: tuple[float, float], row: tuple[float, float], u: tuple[float, float], mat, **kw) -> None:
        walk = (at + walk[0], at + walk[1])
        K.box(st, f"{name}_{n}", *((walk, row) if along_s else (row, walk)), u, mat, **kw)

    for k, x in enumerate(starts):
        part(f"cabinet_{k}", (-long / 2, long / 2), (x, x + wide), (floor, floor + high), H.steel, drop="z-")
        part(f"top_{k}", (-long / 2 + 0.06, long / 2 - 0.06), (x + 0.04, x + wide - 0.04), (floor + high, floor + high + 0.012), H.dark, drop="z-")
        for j, d in enumerate((-1, 1)):
            e = d * long / 2
            part(f"light_{k}_{j}", tuple(sorted((e, e + d * 0.01))), (x + 0.07, x + wide - 0.07), (floor + high - 0.28, floor + high - 0.14), H.go, crisp=True)
        if k + 1 < len(starts):
            part(f"doors_{k}", (-0.008, 0.008), (x + wide, starts[k + 1]), (floor + 0.15, floor + GATE_HIGH), H.glass, crisp=True, drop="y- y+" if along_s else "x- x+")  # its ends lie on the cabinets


def agent_booth(st: K.Station, H: SimpleNamespace, name: str, s: tuple[float, float], l: tuple[float, float], floor: float, high: float = 2.6) -> None:
    """[GUESS] the station agent's booth: a steel base, windows all round and a lit roof band."""
    K.box(st, f"{name}_base", s, l, (floor, floor + 1.0), H.steel, drop="z-")
    K.box(st, f"{name}_counter", (s[0] - 0.12, s[1] + 0.12), (l[0] - 0.12, l[1] + 0.12), (floor + 1.0, floor + 1.06), H.dark)
    K.box(st, f"{name}_glass", s, l, (floor + 1.06, floor + high - 0.3), H.glass, crisp=True, drop="z- z+")
    for k, (x, y) in enumerate((x, y) for x in s for y in l):
        K.box(st, f"{name}_post_{k}", (x - 0.04, x + 0.04), (y - 0.04, y + 0.04), (floor + 1.0, floor + high - 0.3), H.steel, drop="z- z+")
    K.box(st, f"{name}_roof", (s[0] - 0.15, s[1] + 0.15), (l[0] - 0.15, l[1] + 0.15), (floor + high - 0.3, floor + high), H.blue)
    K.box(st, f"{name}_light", (s[0] + 0.2, s[1] - 0.2), (l[0] + 0.2, l[1] - 0.2), (floor + high - 0.33, floor + high - 0.31), H.lamp, crisp=True, drop="z+")


def ticket_machines(st: K.Station, H: SimpleNamespace, name: str, s: tuple[float, float], l: float, face: int, floor: float) -> None:
    """[GUESS] a row of ticket machines along s with their backs at l, facing `face` (+1 toward larger l)."""
    out = lambda p, q: tuple(sorted((l + face * p, l + face * q)))  # noqa: E731
    for k in range(max(1, int((s[1] - s[0]) / 1.05))):
        a = s[0] + k * 1.05
        K.box(st, f"{name}_{k}", (a, a + 0.95), out(0.0, 0.70), (floor, floor + 1.95), H.steel, drop="z-")
        K.box(st, f"{name}_head_{k}", (a, a + 0.95), out(0.0, 0.72), (floor + 1.95, floor + 2.25), H.blue, drop="z-")
        K.box(st, f"{name}_screen_{k}", (a + 0.12, a + 0.50), out(0.70, 0.71), (floor + 1.25, floor + 1.58), H.screen, crisp=True)
        K.box(st, f"{name}_slot_{k}", (a + 0.58, a + 0.86), out(0.70, 0.715), (floor + 0.95, floor + 1.58), H.dark)


def self_check() -> None:
    esc, up = Way("escalator", 100.0, 1, (0.0, 1.5)), Way("stair", 100.0, -1, (0.0, 1.5))
    street, under = PLAT - 6.6, PLAT - 0.6
    assert abs(run(esc, street) - (1.6 + 6.6 / math.tan(math.radians(30)))) < 1e-9
    assert foot(esc, street) > 110.0 and foot(up, street) < 90.0
    for way in (esc, up):
        hole = hole_length(way, under)
        assert hole * slope(way.kind) > PLAT - under + C.HEADROOM  # a head clears the floor's underside
        assert hole < run(way, street)
        (s0, s1), _, u = way_box(way, under)
        assert abs(s1 - s0 - hole) < 1e-9 and u[0] < under < PLAT < u[1] and way.top in (s0, s1)
    assert hole_length(esc._replace(hole=7.4), under) == 7.4
    assert to_landing(esc, street) is None and to_landing(up, PLAT - 3.0) is None
    assert 3.0 < to_landing(up, street) < 3.6  # 6.6 m in two flights, the upper one no longer than the lower
    print("station_down: self-check passed")


if __name__ == "__main__":
    self_check()
