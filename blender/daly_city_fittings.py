"""What stands on Daly City's platforms: windscreens with benches, the operators' booth, map cases, the advert
boards between the tracks, for build_station_daly_city.py.

Sources:
  [PHOTO]   Commons: "Platforms 1 and 2 of Daly City station - south 20260809" (grey steel screens with wide panes along
            the island's middle, returns at their ends and benches against them),
            "Under the canopy ... March 2018" (the operators' booth: a concrete base, a window band and a lit
            yellow strip; two advert boards between the middle and the west track), "West side ... June 2018" (a
            system map in the lean-to's glass), "... from footbridge, March 2018" (three short concrete benches
            in a row, set across the platform).
  [GUESS]   where each screen and booth stands along the platform, between the openings the plan gives.

Imported by build_station_daly_city.py. Its check runs without Blender: python3 blender/daly_city_fittings.py
"""
from __future__ import annotations

import math

import station_concourse as C
import station_doors as Doors
import station_kit as K
from station_down import PLAT

SCREENS = ((-2522.5, -2514.0), (-2488.6, -2479.4), (-2473.6, -2466.6), (-2431.0, -2423.0))
BOOTHS = ((-2509.4, -2505.2), (-2435.4, -2431.6))  # [GUESS] one at each end of the openings
BOOTH_L = (4.9, 6.55)
END_POST_L = 5.86  # between an end's two windows; the map hangs before the first
SCREEN_L = 5.75  # [PHOTO] just in front of the columns, which show through the panes
SCREEN_U = (PLAT + 0.95, PLAT + 2.25)  # [PHOTO] the panes' foot and head
MAP_UV, POSTER_UV = (0.0, 0.0, 0.5, 1.0), [(0.5 + 0.25 * (k % 2), 0.5 * (k // 2), 0.75 + 0.25 * (k % 2), 0.5 + 0.5 * (k // 2)) for k in range(4)]


def picture(st: K.Station, M, name: str, quad: list[tuple[float, float, float]], toward: tuple[float, float, float], uv: tuple[float, float, float, float]) -> None:
    """One printed sheet from boards.jpg. quad: lower left, lower right, upper right, upper left as the reader sees it."""
    obj = C.sheet(st, name, quad, toward, M.boards, crisp=True)
    u0, v0, u1, v1 = uv
    want = [((st.x(s), l, u), t) for (s, l, u), t in zip(quad, ((u0, v0), (u1, v0), (u1, v1), (u0, v1)))]
    layer = obj.data.uv_layers["UVMap"].data
    for loop in obj.data.loops:
        layer[loop.index].uv = min(want, key=lambda w: math.dist(w[0], obj.data.vertices[loop.vertex_index].co))[1]  # noqa: B023


def screen(st: K.Station, M, name: str, s: tuple[float, float], l: float) -> None:
    """A steel screen along the island's middle, with a short return and a bench on each side."""
    a, b = s
    count = max(2, round((b - a) / 2.2))
    pitch = (b - a) / count
    parts = [("along", lambda x, y: ((x, y), (l - 0.04, l + 0.04)), a, b)]
    for k, end in enumerate((a, b)):  # the returns, 1.1 m to each side
        parts.append((f"return_{k}", lambda x, y, e=end: ((e - 0.04, e + 0.04), (x, y)), l - 1.1, l + 1.1))
    for tag, at, x0, x1 in parts:
        for n, u, mat, crisp in (("panel", (PLAT + 0.05, SCREEN_U[0]), M.screen, False), ("head", (SCREEN_U[1], SCREEN_U[1] + 0.1), M.screen, False)):
            K.box(st, f"{name}_{tag}_{n}", *at(x0, x1), u, mat, crisp=crisp)
        (sa, sb), (la, lb) = at(x0, x1)
        pane = [(sa, (la + lb) / 2), (sb, (la + lb) / 2)] if tag == "along" else [((sa + sb) / 2, la), ((sa + sb) / 2, lb)]
        C.sheet(st, f"{name}_{tag}_glass", [(*pane[0], SCREEN_U[0]), (*pane[1], SCREEN_U[0]), (*pane[1], SCREEN_U[1]), (*pane[0], SCREEN_U[1])],
                (a - 50.0, l + 60.0, 2.0), M.glass, crisp=True)
    for k in range(count + 1):
        x = a + k * pitch
        K.box(st, f"{name}_post_{k}", (x - 0.06, x + 0.06), (l - 0.06, l + 0.06), (PLAT, SCREEN_U[1] + 0.1), M.screen, drop="z-")
    for k, d in enumerate((-1, 1)):
        for j, x in enumerate((a + 1.6, b - 1.6)):
            K.box(st, f"{name}_bench_{k}_{j}", (x - 1.0, x + 1.0), tuple(sorted((l + d * 0.12, l + d * 0.56))), (PLAT + 0.42, PLAT + 0.47), M.bench_wood)
            K.box(st, f"{name}_bench_back_{k}_{j}", (x - 1.0, x + 1.0), tuple(sorted((l + d * 0.05, l + d * 0.09))), (PLAT + 0.55, PLAT + 0.85), M.bench_wood)
            for i, y in enumerate((x - 0.75, x + 0.75)):
                K.box(st, f"{name}_bench_leg_{k}_{j}_{i}", (y - 0.04, y + 0.04), tuple(sorted((l + d * 0.1, l + d * 0.5))), (PLAT, PLAT + 0.42), M.screen, drop="z-")


def booth(st: K.Station, M, name: str, s: tuple[float, float]) -> None:
    """[PHOTO] the train operators' booth: board-marked concrete to the sill, windows all round in pale frames, a pale casing with a yellow
    strip over them, up against the long beam. One sees through it, past a counter and the wall between its two rooms."""
    a, b = s
    l0, l1 = BOOTH_L
    sill, head, top = PLAT + 1.25, PLAT + 2.35, PLAT + 2.72
    K.box(st, f"{name}_base", s, BOOTH_L, (PLAT, sill), M.column, (3.0, 3.0), drop="z-")
    K.box(st, f"{name}_wall", ((a + b) / 2 - 0.05, (a + b) / 2 + 0.05), (l0 + 0.05, l1 - 0.05), (sill, head), M.room, drop="z- z+")
    for k, x in enumerate((a + 0.75, b - 0.75)):  # a screen on the counter of each room
        K.box(st, f"{name}_desk_{k}", (x - 0.03, x + 0.03), (l1 - 0.80, l1 - 0.30), (sill + 0.12, sill + 0.44), M.rubber)
        K.box(st, f"{name}_desk_foot_{k}", (x - 0.02, x + 0.02), (l1 - 0.60, l1 - 0.50), (sill, sill + 0.12), M.rubber, drop="z- z+")
    count = round((b - a) / 1.2)
    for k, l in enumerate(BOOTH_L):
        C.sheet(st, f"{name}_glass_{k}", [(a, l, sill), (b, l, sill), (b, l, head), (a, l, head)], (a, 60.0 * (1 if k else -1), 2.0), M.glass, crisp=True)
        post = K.box(st, f"{name}_post_{k}", (a - 0.035, a + 0.035), (l - 0.035, l + 0.035), (sill, head), M.pale, drop="z- z+")
        K.array(post, count + 1, (b - a) / count)
        d = 1 if k else -1
        K.box(st, f"{name}_strip_{k}", (a + 0.1, b - 0.1), tuple(sorted((l + d * 0.05, l + d * 0.17))), (head + 0.03, head + 0.05), M.lamp, crisp=True, drop="z+")
        K.box(st, f"{name}_sill_{k}", (a - 0.045, b + 0.045), (l - 0.045, l + 0.045), (sill - 0.02, sill + 0.04), M.pale)
    for k, x in enumerate(s):
        C.sheet(st, f"{name}_end_{k}", [(x, l0, sill), (x, l1, sill), (x, l1, head), (x, l0, head)], (x + (9 if k else -9), l0, 2.0), M.glass, crisp=True)
        K.box(st, f"{name}_end_post_{k}", (x - 0.035, x + 0.035), (END_POST_L - 0.035, END_POST_L + 0.035), (sill, head), M.pale, drop="z- z+")
        K.box(st, f"{name}_end_sill_{k}", (x - 0.045, x + 0.045), (l0 + 0.045, l1 - 0.045), (sill - 0.02, sill + 0.04), M.pale, drop="y- y+")
    K.box(st, f"{name}_roof", (a - 0.08, b + 0.08), (l0 - 0.20, l1 + 0.20), (head + 0.05, top), M.pale)
    _stops_sign(st, M, f"{name}_stops", a + 0.6, l0)
    door = a + 1.2
    Doors.door(st, M, f"{name}_door", (door, l1, PLAT), 1, M.screen, Doors.PLAIN, wide=0.82, high=2.05)


def _stops_sign(st: K.Station, M, name: str, s: float, l: float) -> None:
    """[PHOTO] "Under the canopy ... March 2018": a white plate low in the booth's window, toward our track."""
    import sign_lettering as T
    u = PLAT + 1.32
    K.box(st, f"{name}_plate", (s - 0.42, s + 0.42), (l - 0.065, l - 0.050), (u, u + 0.26), M.sign, crisp=True)
    for k, words in enumerate(("ALL TRAINS MAKE ALL STOPS", "IN SAN FRANCISCO")):
        T.line(st, f"{name}_words_{k}", words, 0.036, (s, l - 0.071, u + 0.160 - 0.095 * k), -1, M.ink, font=T.OLD_FONT)


def booth_map(st: K.Station, M, name: str, s: float, l: float) -> None:
    """The system map on a booth's north end, over its window by the platform's edge. It stood on legs 0.6 m before the booth, edge-on to
    whoever walked there."""
    half, low, high = 0.40, PLAT + 1.33, PLAT + 2.20
    K.box(st, f"{name}_case", (s + 0.04, s + 0.09), (l - half - 0.04, l + half + 0.04), (low - 0.04, high + 0.04), M.rubber, crisp=True)
    x = s + 0.096
    picture(st, M, f"{name}_map", [(x, l - half, low), (x, l + half, low), (x, l + half, high), (x, l - half, high)], (s + 9.0, l, low), MAP_UV)


def hose_cabinet(st: K.Station, M, name: str, s: float, l: float) -> None:
    """[PHOTO] "Platforms 1 and 2 of Daly City station 20260813": the fire hose's stainless cabinet, set across the platform on a concrete
    curb, with two red plates and a pull high on its north side."""
    import sign_lettering as T
    half, deep, foot, top = 0.55, 0.23, PLAT + 0.08, PLAT + 1.78
    K.box(st, f"{name}_curb", (s - deep - 0.02, s + deep + 0.02), (l - half - 0.02, l + half + 0.02), (PLAT, foot), M.column, (3.0, 3.0), drop="z-")
    K.box(st, name, (s - deep, s + deep), (l - half, l + half), (foot, top), M.cabinet, (1.0, 1.0), drop="z-")
    face = s + deep
    K.box(st, f"{name}_door_seam", (face, face + 0.004), (l + half - 0.06, l + half - 0.05), (foot + 0.04, top - 0.04), M.rubber, crisp=True, drop="x-")
    K.box(st, f"{name}_handle", (face, face + 0.02), (l + half - 0.17, l + half - 0.10), (PLAT + 0.95, PLAT + 1.05), M.steel, crisp=True, drop="x-")
    for k, (words, u) in enumerate((("FIRE HOSE", 1.60), ("WET STANDPIPE", 1.48))):
        K.box(st, f"{name}_plate_{k}", (face, face + 0.006), (l - 0.05, l + 0.25), (PLAT + u - 0.045, PLAT + u + 0.045), M.red_plate, crisp=True, drop="x-")
        T.line(st, f"{name}_words_{k}", words, 0.024, (face + 0.012, l + 0.10, PLAT + u - 0.012), 1, M.sign, font=T.OLD_FONT, across=True)
    K.box(st, f"{name}_pull", (face, face + 0.006), (l - 0.24, l - 0.12), (PLAT + 1.44, PLAT + 1.64), M.red_plate, crisp=True, drop="x-")


def map_case(st: K.Station, M, name: str, s: float, l: float, face: int, floor: float = PLAT) -> None:
    """A framed system map on two legs, 1.1 m wide, facing +l (face 1) or -l."""
    half, low, high = 0.55, floor + 0.75, floor + 1.95
    K.box(st, f"{name}_case", (s - half - 0.05, s + half + 0.05), (l - 0.05, l + 0.05), (low - 0.05, high + 0.22), M.rubber)
    for k, x in enumerate((s - half, s + half)):
        K.box(st, f"{name}_leg_{k}", (x - 0.04, x + 0.04), (l - 0.04, l + 0.04), (floor, low), M.steel, drop="z-")
    for d in (face, -face):
        y, right = l + d * 0.056, -d  # facing +l the reader's right is toward -s
        picture(st, M, f"{name}_map_{d}", [(s - right * half, y, low), (s + right * half, y, low), (s + right * half, y, high), (s - right * half, y, high)],
                (s, l + d * 9, low), MAP_UV)


def advert(st: K.Station, M, name: str, s: float, l: float, which: int) -> None:
    """[PHOTO] one of the boards between the tracks, read from the platforms on both sides."""
    half, low, high = 0.62, -0.35, 1.75
    K.box(st, f"{name}_case", (s - half - 0.07, s + half + 0.07), (l - 0.10, l + 0.10), (low - 0.3, high + 0.08), M.bench_wood)
    for k, d in enumerate((1, -1)):
        y, right = l + d * 0.106, -d
        picture(st, M, f"{name}_sheet_{k}", [(s - right * half, y, high - 1.24), (s + right * half, y, high - 1.24), (s + right * half, y, high), (s - right * half, y, high)],
                (s, l + d * 9, low), POSTER_UV[(which + k) % 4])


def cross_benches(st: K.Station, M, name: str, s: float, l: float) -> None:
    """[PHOTO] three short concrete benches one behind the other, each set across the platform."""
    import station_details as Det
    for k in range(3):
        Det.slab_bench(st, f"{name}_{k}", s + 2.1 * k, l, PLAT, 1.3, M.coping, M.coping, along=False)


def self_check() -> None:
    import daly_city_hall as H
    island = [H.hole(w) for w in H.WAYS.values() if w.l != H.BAY_L] + [H.SHAFT[0]]
    stands = sorted([(a, b) for a, b in (*island, *SCREENS, *BOOTHS)])
    for (a0, a1), (b0, b1) in zip(stands, stands[1:]):
        assert a1 + 0.3 < b0, f"{a1} and {b0} collide"
    assert math.isclose(POSTER_UV[3][2], 1.0)
    print("daly_city_fittings: self-check passed")


if __name__ == "__main__":
    self_check()
