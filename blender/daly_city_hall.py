"""Daly City's ways down and the street-level hall under its platforms, for build_station_daly_city.py.

The order matters: deck and platforms first, then cut(), which takes the openings out of them and builds
each way down, then the rest.

Where it stands, and how we know (s along the track, l left of our track, as in the builder):
  [PLAN]    BART and 511's Transit Stops sheet for Daly City, revised 24 August 2026. Seven street crossings and
            the footbridge stair, which OpenStreetMap has too, tie the sheet to our frame within about a metre.
            It gives the five ways down, the two elevators, the gates, the agent's booth, the ticket machines,
            the walls of the paid area and the octagonal piers, 22.8 m apart.
  [LIDAR]   USGS 3DEP (the half-metre grid in data/open_air/red_south): the two glass lean-tos behind the side
            platform, the elevator tower between them, the glass over the two feet at the street, the footbridge,
            the lamp posts along the kerb and the height of the street, 6.5 to 7 m under the platform.
  [PHOTO]   Commons: "West side of Daly City station (1) June 2018" (lean-tos, tower, the solid wedge under the
            escalator), "Platforms 1 and 2 - north 20260809" (the long concrete walls round an island well, the
            handrail's end at its north end) and "- south 20260809" (the concrete elevator shaft).
  [GUESS]   everything inside the hall that no photo shows: the make of the gates and booth, the lamps.

Imported by build_station_daly_city.py and daly_city_fittings.py. Its check runs without Blender: python3 blender/daly_city_hall.py
"""
from __future__ import annotations

import math
from types import SimpleNamespace

import station_concourse as C
import station_down as D
import station_fittings as S
import station_kit as K
from station_down import PLAT, Way

SOFFIT = -2.3  # the deck's underside, build_station_daly_city.SOFFIT
BACK = 20.25  # the outer face of the side platform's back wall, build_station_daly_city.DECK_L
STREET = ((-2590.0, -6.85), (-2550.0, -6.34), (-2510.0, -6.04), (-2490.0, -5.95), (-2470.0, -5.74), (-2450.0, -5.40), (-2440.0, -5.05),
          (-2420.0, -3.4), (-2400.0, -1.9))  # [LIDAR] the pavement, kept just over our ground model
ISLAND_L = (4.55, 5.93)  # [PHOTO] beside the column line, leaving 2.7 m of platform to our edge
STAIR_L = (4.25, 5.93)
SIDE_BACK = 20.0  # the side platform's floor ends here, build_station_daly_city.SIDE
BAY_L = (20.45, 21.83)  # [LIDAR] inside the lean-to
WAYS = {  # [PLAN] which way each climbs; [LIDAR] the two feet under glass; the tops follow from the height
    "island_south": Way("escalator", -2499.6, 1, ISLAND_L),
    "island_mid": Way("escalator", -2455.0, -1, ISLAND_L),
    "island_north": Way("stair", -2441.0, -1, STAIR_L),
    # [PHOTO] "Platform 3 - south 20260809": the well's guard ends about 4 m short of the lean-to's north end, leaving
    # a recess with a wall seat. Under the lean-to the climb only has to clear its floor slab, so 5.8 m of
    # opening still leaves it over 2.5 m of headroom.
    "side_south": Way("escalator", -2497.0, 1, BAY_L, 5.8),
    "side_north": Way("stair", -2458.8, -1, BAY_L),
}
BAYS = ((-2514.3, -2486.7), (-2468.4, -2440.7))  # [LIDAR]
RECESS = 0, 1  # [PHOTO] the south bay's north end, where the seat recess is: its inside corner is square, so the wall runs straight to the end
BAY_WALL, BAY_OUT = 21.95, 22.15  # [LIDAR] the lean-to's outer wall
SILL, EAVE, RIDGE = 2.15, 3.35, 3.85  # [LIDAR] the glass's foot (the wall's top) and the lean-to's two edges
BAY_UNDER = -1.9  # [PHOTO] the bay's wall comes down a little less than the deck
TOWER = (-2478.4, -2475.7), (SIDE_BACK, 22.6), 4.95  # [LIDAR]
SHAFT = (-2477.8, -2475.2), (4.45, 6.65)  # [PLAN] the island's elevator
PIER_EVERY, PIER_AT, PIER_L = 22.8, -2442.0, (2.4, 16.6)  # [PLAN] rows of piers; l [GUESS] within a metre
WALL_E = (3.95, 4.15)  # [PLAN] the paid area's east wall


def street(s: float) -> float:
    """Height of the pavement and of the hall's floor at s."""
    for (s0, u0), (s1, u1) in zip(STREET, STREET[1:]):
        if s <= s1:
            return u0 + (u1 - u0) * (s - s0) / (s1 - s0)
    return STREET[-1][1]


def foot_level(way: Way) -> float:
    """The floor at the way's foot: the foot's place depends on the rise, so settle it by repeating."""
    u = street(way.top)
    for _ in range(4):
        u = street(D.foot(way, u))
    return u


def hole(way: Way) -> tuple[float, float]:
    return way.span(0.0, D.hole_length(way, SOFFIT))


# ================================================================ cut the openings, build the ways

def cut(st: K.Station, M) -> SimpleNamespace:
    """Bay floors, then every opening, then every way down. Returns the hall's materials."""
    H = _materials(M)
    for k, (a, b) in enumerate(BAYS):
        K.box(st, f"bay_{k}_floor", (a, b), (SIDE_BACK, BAY_WALL), (PLAT - 0.35, PLAT), M.floor, (3.0, 3.0))
    C.cut_openings(st, [D.way_box(w, SOFFIT) for w in WAYS.values()])
    climb = SimpleNamespace(**{**vars(M), "trim": M.rubber, "fascia": M.column})  # black handrails here, not the grey of the LED cases
    for name, way in WAYS.items():
        D.way_down(st, climb, H, name, way, foot_level(way), SOFFIT, wall=M.column, **({"cheek": M.column} if way.kind == "stair" else {}))
        bay = way.l == BAY_L
        # [PHOTO] plain concrete walls round the well, no rail on them
        D.guard(st, M, f"{name}_guard", hole(way), way.l, way.d * -1, M.column, high=1.0, thick=0.16, rail=False, skip=("l1",) if bay else ())
        _exit_sign(st, M, name, way)
    for k, bay in enumerate(BAYS):
        _lean_to(st, M, f"bay_{k}", bay, square=RECESS[1] if k == RECESS[0] else None)
    for name in ("side_south", "side_north"):
        _street_foot(st, M, name, WAYS[name])
    return H


def _materials(M) -> SimpleNamespace:
    """The hall in the station's own materials, so it adds few draw calls."""
    H = D.materials()
    return SimpleNamespace(**{**vars(H), "wall": M.column, "floor": M.floor, "steel": M.steel, "lamp": M.lamp, "glass": M.glass, "dark": M.rubber,
                              "screen": M.sign})


def _exit_sign(st: K.Station, M, name: str, way: Way) -> None:
    """A green board over the head of each way on the island, clear of the boards on the long beam beside it."""
    import daly_city_roof as R
    import daly_city_signs as Signs
    if way.l != BAY_L:  # the lean-to is too low for one
        Signs.way_down(st, M, f"{name}_exit", way.s(-0.4), sum(way.l) / 2 - 0.3, R.BEAM[0], -way.d, way.kind == "escalator")


# ================================================================ the glass lean-tos behind the side platform

def _lean_to(st: K.Station, M, name: str, bay: tuple[float, float], square: int | None = None) -> None:
    """[PHOTO][LIDAR] a concrete wall with a glazed strip over it and a sloping glass roof in thin frames.
    square: the end (0 the low-s one, 1 the other) whose corner is not cut off."""
    a, b = bay
    cut_in = 1.5  # [PHOTO] the wall's outer corners are cut off
    cuts = [0.0 if k == square else cut_in for k in (0, 1)]
    K.box(st, f"{name}_wall", (a + cuts[0], b - cuts[1]), (BAY_WALL, BAY_OUT), (BAY_UNDER, SILL), M.column, (3.0, 3.0))
    for k, (s0, s1) in enumerate(((a, a + cut_in), (b, b - cut_in))):
        if k == square:
            continue
        out = ((s0 * 2 - s1), BAY_OUT + 3.0, 0.0)
        inside = (s1, BACK, 0.5)
        for side, off, to in (("out", 0.0, out), ("in", -0.2, inside)):
            quad = [(s0, BACK + off, BAY_UNDER), (s1, BAY_OUT + off, BAY_UNDER), (s1, BAY_OUT + off, SILL), (s0, BACK + off, SILL)]
            C.sheet(st, f"{name}_corner_{k}_{side}", quad, to, M.column, (3.0, 3.0))
    C.sheet(st, f"{name}_under", [(a, BACK - 0.5, BAY_UNDER + 0.01), (b, BACK - 0.5, BAY_UNDER + 0.01), (b - cuts[1], BAY_OUT, BAY_UNDER + 0.01),
                                  (a + cuts[0], BAY_OUT, BAY_UNDER + 0.01)], (a, BACK, -9.0), M.column, (3.0, 3.0))
    _cut_under(st, f"{name}_under", bay)
    mid = (BAY_WALL + BAY_OUT) / 2
    K.sweep(st, f"{name}_glass", [(mid, SILL), (mid, EAVE), (BACK, RIDGE)], a, b, M.glass, (mid + 4.0, 9.0), crisp=True)
    for k, s in enumerate((a, b)):
        C.sheet(st, f"{name}_end_{k}", [(s, BACK, SILL), (s, mid, SILL), (s, mid, EAVE), (s, BACK, RIDGE)], (s + (9 if k else -9), mid, 3.0), M.glass, crisp=True)
    count = round((b - a) / 1.25)
    rib = K.box(st, f"{name}_mullion", (a - 0.03, a + 0.03), (mid - 0.04, mid + 0.04), (SILL, EAVE), M.frame, drop="z-")
    bar = _rafter(st, M, f"{name}_rafter", a, mid)
    for part in (rib, bar):
        K.array(part, count + 1, (b - a) / count)
    for part, l, u in (("sill", mid, SILL), ("eave", mid, EAVE), ("ridge", BACK, RIDGE)):
        K.box(st, f"{name}_{part}", (a, b), (l - 0.05, l + 0.05), (u - 0.04, u + 0.04), M.frame)


def _cut_under(st: K.Station, sheet: str, bay: tuple[float, float]) -> None:
    """Open the bay's underside where its way goes down."""
    way = next(w for w in WAYS.values() if w.l == BAY_L and bay[0] < w.top < bay[1])
    full = way.span(0.0, D.hole_length(way._replace(hole=None), SOFFIT))  # the climb goes through it past a shortened opening
    C.cut_openings(st, [(full, BAY_L, (BAY_UNDER - 0.1, BAY_UNDER + 0.1))])


def _rafter(st: K.Station, M, name: str, s: float, mid: float):
    """One bar of the lean-to's roof, from the eave to the ridge."""
    import bmesh
    bm = bmesh.new()
    w = 0.03
    ends = [(mid, EAVE), (BACK, RIDGE)]
    rows = [[bm.verts.new((st.x(s + d), l, u + h)) for d, h in ((-w, 0.0), (w, 0.0), (w, 0.07), (-w, 0.07))] for l, u in ends]
    for k in range(4):
        bm.faces.new((rows[0][k], rows[0][(k + 1) % 4], rows[1][(k + 1) % 4], rows[1][k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    K.uv_box(bm)
    return K.mesh_object(st, name, bm, [M.frame])


def _street_foot(st: K.Station, M, name: str, way: Way) -> None:
    """[PHOTO] what shows from the street: the solid concrete wedge the climb rests on, and the glass
    round its foot. The wedge's tall end leans out under the bay."""
    u0, slope = foot_level(way), D.slope(way.kind)
    at = D.foot(way, u0)
    up = -way.d  # the way the climb goes up along s
    flat = S.ESC_LANDING if way.kind == "escalator" else 0.0
    top_x = flat + (BAY_UNDER - u0) / slope
    p = lambda x, u: (at + up * x, u)  # noqa: E731
    wedge = [p(-0.4, u0 - 0.3), p(-0.4, u0 + 1.0), p(flat + 0.2, u0 + 1.0), p(top_x - 1.0 / slope + 0.2, BAY_UNDER), p(top_x + 1.2, BAY_UNDER), p(top_x - 0.9, u0 - 0.3)]
    for side, l, to in (("out", BAY_OUT, BAY_OUT + 5), ("in_lining", BAY_WALL, BACK), ("in", BAY_L[0] - 0.16, BACK - 5)):
        face = wedge if side != "in" else [p(flat + 1.4, u0 - 0.3), p(flat + 1.4, u0 + 1.0 + 1.2 * slope), *wedge[3:]]  # open beside the foot: people come in there
        C.sheet(st, f"{name}_wedge_{side}", [(s, l, u) for s, u in face], (at, to, u0), M.column, (3.0, 3.0))
    e0, e1 = wedge[-1], wedge[-2]
    C.sheet(st, f"{name}_wedge_end", [(e0[0], BAY_L[0] - 0.16, e0[1]), (e0[0], BAY_OUT, e0[1]), (e1[0], BAY_OUT, e1[1]), (e1[0], BAY_L[0] - 0.16, e1[1])],
            (at + up * 30, BAY_WALL, u0), M.column, (3.0, 3.0))
    low, high = u0 + 2.75, u0 + 4.0  # [LIDAR] the glass roof over the foot climbs from -2.5 to -1.5
    cover = [p(-0.4, u0 + 1.0), p(flat + 0.2, u0 + 1.0), p(top_x - 1.0 / slope + 0.2, BAY_UNDER), p(3.4, min(high, BAY_UNDER)), p(-0.4, low)]
    C.sheet(st, f"{name}_foot_glass", [(s, BAY_OUT - 0.05, u) for s, u in cover], (at, 40.0, u0), M.glass, crisp=True)
    (sa, ua), (sb, ub) = cover[-1], cover[-2]
    C.sheet(st, f"{name}_foot_roof", [(sa, BACK, ua), (sa, BAY_OUT, ua), (sb, BAY_OUT, ub), (sb, BACK, ub)], (at, 21.0, 9.0), M.glass, crisp=True)
    C.sheet(st, f"{name}_foot_end", [(sa, BACK, u0), (sa, BAY_OUT, u0 + 0.0), (sa, BAY_OUT, ua), (sa, BACK, ua)], (at - up * 9, 21.0, u0), M.glass, crisp=True)
    for k, (s, l) in enumerate(((sa, BAY_OUT - 0.05), (sb, BAY_OUT - 0.05), (sa, BACK))):
        K.box(st, f"{name}_foot_post_{k}", (s - 0.04, s + 0.04), (l - 0.04, l + 0.04), (u0, ua if k != 1 else ub), M.frame)


# ================================================================ elevators

def elevators(st: K.Station, M) -> None:
    """[LIDAR][PHOTO] the concrete tower behind the side platform and the concrete shaft on the island."""
    (a, b), (l0, l1), top = TOWER
    K.box(st, "tower", (a, b), (l0, l1), (street((a + b) / 2) - 0.3, top), M.column, (3.0, 3.0), drop="z-")
    _lift_door(st, M, "tower_door", (a + b) / 2, l0, -1, PLAT)
    (a, b), (l0, l1) = SHAFT
    K.box(st, "shaft", (a, b), (l0, l1), (street((a + b) / 2) - 0.3, 4.5), M.column, (3.0, 3.0), drop="z-")
    for k, (l, face) in enumerate(((l0, -1), (l1, 1))):
        _lift_door(st, M, f"shaft_door_{k}", (a + b) / 2, l, face, PLAT)
    _lift_door(st, M, "shaft_door_street", (a + b) / 2, l1, 1, street((a + b) / 2))


def _lift_door(st: K.Station, M, name: str, s: float, l: float, face: int, floor: float) -> None:
    out = lambda d: tuple(sorted((l, l + face * d)))  # noqa: E731
    K.box(st, f"{name}_frame", (s - 0.68, s + 0.68), out(0.03), (floor, floor + 2.25), M.frame, drop="z-")
    for k, x in enumerate((s - 0.55, s + 0.005)):
        K.box(st, f"{name}_leaf_{k}", (x, x + 0.545), out(0.045), (floor, floor + 2.13), M.steel, drop="z-")
    K.box(st, f"{name}_call", (s + 0.85, s + 0.97), out(0.02), (floor + 0.95, floor + 1.25), M.steel)
    K.box(st, f"{name}_sign", (s - 0.45, s + 0.45), out(0.03), (floor + 2.35, floor + 2.65), M.blue)
    t = K.text(st, f"{name}_words", "Elevator", 0.11, M.ink_light, font=_font(), crisp=True)
    t.location, t.rotation_euler = (st.x(s), l + face * 0.035, floor + 2.45), (math.pi / 2, 0.0, math.pi if face > 0 else 0.0)


def _font():
    import station_open as O
    return O.FONT


# ================================================================ the hall at street level

def hall(st: K.Station, M, H: SimpleNamespace) -> None:
    """The floor under the platforms, the paid area's walls, gates, booth and machines, and the piers."""
    # [PHOTO] red-brown brick, paler than on the platforms' walls
    brick = K.material("dc_hall_brick", (0.62, 0.56, 0.53), 0.7, tex=K.ROOT / "data/stations/daly_city/tex_proc/brick.jpg", tint=True)
    cuts = [-2541.0, *[s for s, _ in STREET if -2541.0 < s < -2441.0], -2441.0]
    for k, (a, b) in enumerate(zip(cuts, cuts[1:])):  # [PLAN] the paved strip under the platforms, sloping with the street
        C.sheet(st, f"hall_floor_{k}", [(a, 0.9, street(a)), (b, 0.9, street(b)), (b, 20.2, street(b)), (a, 20.2, street(a))], (a, 10.0, 9.0), brick, (2.0, 2.0))
    walls = {  # [PLAN]
        "east_south": ((-2494.7, -2478.9), WALL_E), "east_north": ((-2474.1, -2447.0), WALL_E),
        "south_end": ((-2494.7, -2494.5), (4.15, 6.3)), "south_inner": ((-2494.5, -2491.0), (6.1, 6.3)),
        "mid_inner": ((-2465.0, -2457.2), (6.1, 6.3)), "stair_inner": ((-2452.5, -2447.0), (6.1, 6.3)),
        "west_lift": ((-2482.4, -2479.0), (19.9, 20.1)), "west_lift_n": ((-2475.1, -2470.9), (19.9, 20.1)),
        "west_mid": ((-2466.0, -2460.6), (19.9, 20.1)), "rooms": ((-2460.6, -2443.5), (12.6, 19.9)),
    }
    for name, (s, l) in walls.items():
        K.box(st, f"hall_{name}", s, l, (street(s[0]) - 0.1, SOFFIT + 0.02), M.column, (3.0, 3.0), drop="z- z+")
    _lift_door(st, M, "tower_door_street", sum(TOWER[0]) / 2, SIDE_BACK, -1, street(-2477.0))
    for k, l in enumerate((14.2, 17.0)):  # [PLAN] the two restrooms
        s = -2460.6
        K.box(st, f"hall_restroom_{k}", (s - 0.03, s), (l - 0.5, l + 0.5), (street(s), street(s) + 2.13), M.blue, drop="z-")
    D.fare_gates(st, H, "gates_south", -2492.1, (9.7, 17.8), street(-2492.1))
    D.fare_gates(st, H, "gates_north", -2451.0, (7.2, 11.6), street(-2451.0))
    _fence(st, M, "gates_south_fence", -2492.1, (18.1, 19.9))
    D.agent_booth(st, H, "booth", (-2493.6, -2491.0), (6.9, 9.1), street(-2492.0))
    for k, (s, l, face) in enumerate((((-2503.0, -2499.0), 16.9, -1), ((-2510.0, -2506.0), 16.9, -1), ((-2503.0, -2499.0), 4.6, 1), ((-2510.0, -2506.0), 4.6, 1))):
        D.ticket_machines(st, H, f"machines_{k}", s, l, face, street(s[0]))
    for k, l in enumerate((8.0, 11.5, 15.5)):
        D.lamp_row(st, H, f"hall_lamps_{k}", (-2538.0, -2462.0 if l > 12 else -2444.0), l, SOFFIT, every=4.8)
    _piers(st, M)


def boards(st: K.Station, M) -> None:
    """[PHOTO] "Fare lobby at Daly City station, March 2018": a map case out on the brick and boards hung before the gates."""
    import amber_boards
    import daly_city_fittings as F
    for k, (s, l) in enumerate(((-2505.0, 10.8), (-2447.0, 5.6))):
        F.map_case(st, M, f"hall_map_{k}", s, l, 1, floor=street(s))
    for k, (s, l, into) in enumerate(((-2494.0, 13.7, 1), (-2449.2, 9.4, -1))):  # into: which way of s leads through the gates to the trains
        faces = {-into: amber_boards.Face("up", "TO ALL TRAINS"), into: amber_boards.Face("up")}
        amber_boards.board(st, M, f"hall_board_{k}", s, l, street(s) + 2.75, faces, hang=SOFFIT, wide=amber_boards.LONG)


def _fence(st: K.Station, M, name: str, s: float, l: tuple[float, float]) -> None:
    u = street(s)
    for k, h in enumerate((1.1, 0.6, 0.15)):
        K.pipe(st, f"{name}_{k}", [(st.x(s), l[0], u + h), (st.x(s), l[1], u + h)], 0.025, M.handrail)
    for k, x in enumerate(l):
        K.box(st, f"{name}_post_{k}", (s - 0.03, s + 0.03), (x - 0.03, x + 0.03), (u, u + 1.12), M.steel)


def _piers(st: K.Station, M) -> None:
    """[PLAN][PHOTO] octagonal concrete piers with a wide head, wherever the deck stands clear of the ground."""
    for j in range(-1, 7):
        s = PIER_AT - (j * PIER_EVERY)
        if not st.s0 + 2.0 < s < st.s1 - 2.0:
            continue
        for k, l in enumerate(PIER_L):
            K.cylinder(st, f"pier_{j}_{k}", s, l, (street(s) - 0.6, SOFFIT), 0.95, M.column, 8)
            K.box(st, f"pier_head_{j}_{k}", (s - 1.3, s + 1.3), (l - 1.3, l + 1.3), (SOFFIT - 0.5, SOFFIT + 0.02), M.column, (3.0, 3.0), drop="z+")


# ================================================================ beside the station

def street_side(st: K.Station, M) -> None:
    """[LIDAR][PHOTO] along the western kerb: square lamps on thin posts and a row of bike loops."""
    for k, s in enumerate((-2510.0, -2494.6, -2479.0, -2464.0, -2448.5, -2427.0, -2412.5)):
        l, u, top = 23.6, street(min(s, -2441.0)) - 0.3, -0.75
        K.box(st, f"kerb_lamp_{k}_post", (s - 0.07, s + 0.07), (l - 0.07, l + 0.07), (u, top - 0.3), M.rubber, drop="z- z+")
        K.box(st, f"kerb_lamp_{k}_head", (s - 0.3, s + 0.3), (l - 0.75, l + 0.75), (top - 0.32, top), M.frame)
        K.box(st, f"kerb_lamp_{k}_lens", (s - 0.22, s + 0.22), (l - 0.65, l + 0.65), (top - 0.33, top - 0.32), M.lamp, crisp=True, drop="z+")
    for k in range(6):
        s, u = -2513.0 + 0.9 * k, street(-2511.0)
        K.pipe(st, f"bike_loop_{k}", [(st.x(s), 19.0, u), (st.x(s), 19.0, u + 0.75), (st.x(s), 19.2, u + 0.9), (st.x(s), 19.6, u + 0.9),
                                      (st.x(s), 19.8, u + 0.75), (st.x(s), 19.8, u)], 0.03, M.steel)


BRIDGE = ((-2517.0, -4.3), (-2508.1, -23.9), 0.75, 1.15)  # [LIDAR] the footbridge over Niantic Avenue: its ends, floor height and half width


LANDINGS = ((-2508.9, -2498.4), (-27.5, -22.7)), ((-2503.5, -2479.5), (-30.4, -27.5))  # [LIDAR] s and l of the raised
# walk the footbridge ends on, at the bridge's own height: it steps back and runs north along the car park
CAR_PARK = -1.0  # [LIDAR] the car park at the walk's north end


def footbridge(st: K.Station, M) -> None:
    """[LIDAR][PLAN] the concrete footbridge from the car park to a stair beside the hall's south end."""
    (s0, l0), (s1, l1), u, half = BRIDGE
    long = math.hypot(s1 - s0, l1 - l0)
    ns, nl = -(l1 - l0) / long * half, (s1 - s0) / long * half  # across the bridge
    ring = [(s0 - ns, l0 - nl), (s0 + ns, l0 + nl), (s1 + ns, l1 + nl), (s1 - ns, l1 - nl)]
    mid = ((s0 + s1) / 2, (l0 + l1) / 2)
    C.sheet(st, "bridge_floor", [(s, l, u) for s, l in ring], (*mid, 9.0), M.floor, (3.0, 3.0))
    C.sheet(st, "bridge_under", [(s, l, u - 0.6) for s, l in ring], (*mid, -9.0), M.column, (3.0, 3.0))
    for k, (p, q, sign) in enumerate(((ring[0], ring[3], -1), (ring[1], ring[2], 1))):
        far = (mid[0] + sign * ns * 9, mid[1] + sign * nl * 9, u)
        for side, to in (("out", far), ("in", (*mid, u + 0.5))):
            C.sheet(st, f"bridge_side_{k}_{side}", [(*p, u - 0.6), (*q, u - 0.6), (*q, u + 1.05), (*p, u + 1.05)], to, M.column, (3.0, 3.0))
    _bridge_stair(st, M, u)
    _bridge_landing(st, M, u)


def _bridge_landing(st: K.Station, M, u: float) -> None:
    """[LIDAR] the raised walk's two parts with their parapets. That they are solid, and the stair at the end, are a [GUESS]."""
    (a, b), (c, d) = LANDINGS
    for k, (s, l) in enumerate(LANDINGS):
        K.box(st, f"bridge_bank_{k}", s, l, (-5.0, u - 0.02), M.column, (3.0, 3.0), drop="z-")
        C.sheet(st, f"bridge_bank_floor_{k}", [(s[0], l[0], u), (s[1], l[0], u), (s[1], l[1], u), (s[0], l[1], u)], (s[0], l[0], 9.0), M.floor, (3.0, 3.0))
    t, top = 0.2, u + 1.05
    walls = (  # the side toward the tracks, the south end, the two steps back, the far side and the north end
        ((-2506.8, a[1]), (b[1] - t, b[1])), ((a[0], a[0] + t), (b[0], -24.6)), ((a[0], c[0]), (b[0], b[0] + t)),
        ((c[0], c[0] + t), (d[0], d[1])), (c, (d[0], d[0] + t)), ((a[1] - t, a[1]), b), ((a[1], c[1]), (d[1] - t, d[1])))
    for k, (s, l) in enumerate(walls):
        K.box(st, f"bridge_bank_wall_{k}", s, l, (u - 0.05, top), M.column, (3.0, 3.0), drop="z-")
    count = C.risers(u - CAR_PARK)
    S.stair(st, M, "bridge_bank_stair", c[1] + (count - 1) * S.TREAD, -1, (d[0] + t, d[1] - t), u - 0.001, u0=CAR_PARK, step=((u - CAR_PARK) / count, S.TREAD), cheek=M.column, cheek_up=0.9)


def _bridge_stair(st: K.Station, M, top: float) -> None:
    """Two flights that turn back on themselves, with a landing between [PLAN]."""
    start, l_out, l_in = -2518.2, (-4.35, -2.95), (-2.75, -1.35)
    ground = street(start)
    count = C.risers(top - ground)
    half = count // 2
    step = ((top - ground) / count, S.TREAD)
    middle = ground + half * step[0]
    K.box(st, "bridge_head", (start, -2515.6), (l_out[0], l_out[1] + 0.1), (top - 0.3, top), M.floor, (3.0, 3.0))
    K.box(st, "bridge_head_wall", (start, -2515.6), (l_out[1] - 0.05, l_out[1] + 0.1), (top - 0.3, top + 1.05), M.column, (3.0, 3.0))  # [GUESS] its parapet goes round the head
    turn = start - (count - half) * S.TREAD
    S.stair(st, M, "bridge_stair_upper", turn, 1, l_out, top - 0.001, u0=middle, step=step, cheek=M.column, cheek_up=0.9)
    S.stair(st, M, "bridge_stair_lower", turn + half * S.TREAD, -1, l_in, middle - 0.001, u0=ground, step=step, cheek=M.column, cheek_up=0.9)
    K.box(st, "bridge_landing", (turn - 1.5, turn), (l_out[0], l_in[1]), (ground - 0.2, middle), M.column, (3.0, 3.0), drop="z-")


def self_check() -> None:
    for name, way in WAYS.items():
        u = foot_level(way)
        at, (h0, h1) = D.foot(way, u), hole(way)
        assert abs(street(at) - u) < 0.01, name
        assert h1 - h0 < abs(at - way.top), name
    spans = sorted(hole(w) for w in WAYS.values() if w.l != BAY_L) + [SHAFT[0]]
    for (a0, a1), (b0, b1) in zip(sorted(spans), sorted(spans)[1:]):
        assert a1 + 0.4 < b0, (a1, b0)
    for name, (a, b) in zip(("side_south", "side_north"), BAYS):
        h0, h1 = hole(WAYS[name])
        assert a + 0.5 < h0 < h1 < b - 0.5, (name, h0, h1)
    # the seat recess: 3.7 m of straight wall past the guard's end (0.16 thick, station_down.guard), and headroom over the climb there
    way = WAYS["side_south"]
    assert BAYS[RECESS[0]][RECESS[1]] - (hole(way)[1] + 0.16) > 3.7
    assert PLAT - 0.35 - (PLAT - (way.hole - 0.3) * D.slope(way.kind)) > 2.5
    # [LIDAR] the glass over the two feet at the street: s -2486.6 to -2483.4 and -2471.2 to -2468.8
    assert abs(D.foot(WAYS["side_south"], foot_level(WAYS["side_south"])) + 2483.4) < 1.0
    assert abs(D.foot(WAYS["side_north"], foot_level(WAYS["side_north"])) + 2471.2) < 1.0
    print("daly_city_hall: self-check passed;", {n: (round(D.foot(w, foot_level(w)), 1), *map(lambda v: round(v, 1), hole(w))) for n, w in WAYS.items()})


if __name__ == "__main__":
    self_check()
