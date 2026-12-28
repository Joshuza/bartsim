"""MacArthur's ways down and the street-level concourse they lead to. build_station_macarthur.py
calls concourse() once its platforms are modelled and before anything stands in the holes.

Frame as the station: s along the track toward Richmond, l metres left of track 1, u metres above its rail.
Island 0 lies between tracks 1 and 3, island 1 between 4 and 2.

Sources:
  [OSM]    OpenStreetMap, data/osm/stations/macarthur.json: on each island an escalator going down toward larger
           s from 25205 (its landing, see ESCALATORS), a stair from 25238 and one from 25252.6 that go down toward each other and turn at 25243
           and 25246.5 toward the middle of the station, an elevator between them at 25245, and an escalator going
           down toward smaller s from 25284. At street level a passage from s 25238 to 25251 comes in from the
           plaza, under the freeway on the east side. The plaza: s 25219.6 to 25282.2, l -58 to -8.
  [BART]   BART's station map of MacArthur, 28 March 2019: the same two escalators and one elevator a platform,
           and the entrance on the east side.
  [LIDAR]  USGS 3DEP point cloud of 2021: a box 5.8 m up on the roof over the elevator, s 25242.2 to 25246.7 and
           2.5 m wide; 40th Street at u -5.9 to -6.2. Its l is 1.45 m less than ours, so 1.45 is added.
  [CABCAM] BART's 2025 Cab Cam, the Yellow Line both ways (2KqdAlQvj1A at 288 s, A0pzxLuFbIs at 318 s): pale
           walls 1.1 m high on a red tile foot round the wells, with a blue cap on the stairs' but not on the
           escalators'; the cream elevator block between the two stairs.
  [SRC]    station_down.py and station_concourse.py: slopes, steps and headroom from the code.
  [GUESS]  the hall itself. No open photo of it was found, so its floor, walls, gates, booth and machines are
           plain, after BART's other street-level halls.

Imported by build_station_macarthur.py and macarthur_platform.py. Its check runs without Blender: python3 blender/macarthur_hall.py
"""
from __future__ import annotations

from types import SimpleNamespace

import macarthur_ends as E
import station_concourse as C
import station_down as D
import station_fittings as S
import station_kit as K
import station_open as O

HALL_END = 25281.0  # [GUESS] the hall's north wall, on 40th Street
PLAT, DECK = 1.07, -0.45  # the platform floor and the trackway's, as build_station_macarthur
BRIDGE_S, BRIDGE_L = (HALL_END, 25321.0), (-3.4, 32.2)  # over 40th Street, from the hall's end to the model's; as wide as the trackway
BRIDGE_U = (-0.85, -1.97)  # [GUESS] the slab's underside, and the girders', on the pier cap blender/build_red_aerial.py puts at -1.98
GIRDERS, GIRDER_W = (3.9, 9.2, 12.3, 16.5, 19.6, 25.6), 1.2  # [GUESS] their middles: under tracks 3 and 4 and clear of the escalators
STREET = -5.8  # [LIDAR] the plaza side, a little above 40th Street
UNDER = -1.3  # the hall's ceiling: an escalator's hole then comes out 8 m long, which is what [OSM] has
HALL_S, HALL_L = (25204.0, HALL_END), (-3.1, 30.9)  # [GUESS] under the whole width of the station
ENTRANCE = (25237.0, 25252.0)  # [OSM] the passage's two edges, 25238 and 25251, with a metre beside them
APRON = (25232.0, 25276.0, -20.0)  # the piece of plaza laid here: s from, s to, and its outer l
APRON_U = (-4.8, -5.8)  # the ground at the apron's two outer corners (ground_red_near_s25000)

ESC_HALF, STAIR_HALF = 0.75, 0.85  # [CABCAM] the walls' faces stand 1.0 m off the island's middle
# Top step and way down. [PHOTO, August 2019 at the south end][CABCAM 332.3 s at the north end] the walls beside them begin 6.9 m and 4.8 m
# from the end blocks; OpenStreetMap ends its ways where the landings do, 4 to 6 m farther out.
ESCALATORS = ((25209.2, 1), (25277.9, -1))
HEAD = 1.55  # [FRAME, February 2026] the walls go on past the top step until they cover the turned-down handrails
STAIRS = ((25238.0, 1), (25252.6, -1))  # [OSM]
FLIGHT = 18  # [OSM] steps before the turn: 5.0 m
LANDING = 1.3
LOBBY = 1.35  # [PHOTO, 2025] the floor between the elevator doors and the end wall of the north stair's well
BAND = 0.80  # [PHOTO, 2025] over this height a stair's walls are three rows of blue tile
LIFT_S, LIFT_HALF = (25242.5, 25246.7), 1.15  # [LIDAR] the block round the elevator and over the stairs' landings
RISERS = 38
RISER = (PLAT - STREET) / RISERS
WALL_UP, WALL_THICK = 1.1, 0.18  # [CABCAM]
TURN_HOLE = 2.4  # how far past the landing the turned flight still needs the hall's ceiling open


def wells() -> list[tuple[float, float]]:
    """The holes in each platform's floor along s, for the people and for what stands beside them."""
    esc = [tuple(sorted((top, top + d * D.hole_length(_escalator(top, d, 0.0), UNDER)))) for top, d in ESCALATORS]
    first, second = (_landing(k) for k in range(2))
    return [esc[0], (STAIRS[0][0], first[1]), (second[0], STAIRS[1][0]), esc[1]]


def _escalator(top: float, d: int, mid: float) -> D.Way:
    return D.Way("escalator", top, d, (mid - ESC_HALF, mid + ESC_HALF))


def _landing(k: int) -> tuple[float, float]:
    top, d = STAIRS[k]
    a = top + d * FLIGHT * S.TREAD
    return tuple(sorted((a, a + d * LANDING)))


# ================================================================ the whole of it

def concourse(st: K.Station, M, islands: tuple[float, float]) -> SimpleNamespace:
    """The hall under the station, the holes into it and every way down. islands: the middle of each."""
    H = D.materials(wall=(0.72, 0.70, 0.65))  # [PHOTO] Commons, July 2026: white walls
    H.floor = M.hall_floor
    # the station's own lamps, glass and steel, so the hall adds few draw calls
    H.lamp, H.go, H.screen, H.glass, H.steel, H.blue = M.lamp, M.green, M.sign, M.glass, M.steel, M.blue
    D.hall(st, H, "hall", HALL_S, HALL_L, (STREET, UNDER), lamps=0, walls=("s0", "s1", "l1"))
    bridge(st, M)
    boxes = []
    for k, mid in enumerate(islands):
        boxes += [D.way_box(_escalator(top, d, mid), UNDER) for top, d in ESCALATORS]
        boxes += [(span, across, (UNDER - 0.1, u)) for j in range(2) for span, across, u in _stair_holes(j, mid, _turn(k))]
    C.cut_openings(st, boxes)
    for k, mid in enumerate(islands):
        for j, (top, d) in enumerate(ESCALATORS):
            escalator(st, M, H, f"i{k}_esc_{j}", _escalator(top, d, mid))
        for j in range(2):
            turned_stair(st, M, H, f"i{k}_stair_{j}", j, mid, _turn(k))
        lift_block(st, M, H, f"i{k}_lift", mid)
    furnish(st, M, H, islands)
    entrance(st, M, H)
    return H


def bridge(st: K.Station, M) -> None:
    """The underside of the deck over 40th Street: a slab on girders between the two outer tracks'
    own, which are the line's (blender/build_red_aerial.py). Before the openings are cut: an escalator passes it."""
    K.long_box(st, "bridge_slab", BRIDGE_S, BRIDGE_L, (BRIDGE_U[0], DECK - 0.02), M.parapet, (3.0, 1.5), drop="z+")
    for k, l in enumerate(GIRDERS):
        K.long_box(st, f"bridge_girder_{k}", BRIDGE_S, (l - GIRDER_W / 2, l + GIRDER_W / 2), BRIDGE_U[::-1], M.parapet, (3.0, 1.5), drop="z+")


def _turn(island: int) -> int:
    """[OSM] both islands' stairs turn toward the strip between tracks 3 and 4."""
    return 1 if island == 0 else -1


def _stair_holes(j: int, mid: float, t: int) -> list[tuple]:
    """(s span, l span, top) of the two boxes a turned stair needs: the well itself through the platform, and
    under the platform the first metres of the turned flight, through the trackway's floor and the hall's ceiling."""
    land, (top, _) = _landing(j), STAIRS[j]
    well = (min(top, land[0]), max(top, land[1]))
    across = tuple(sorted((mid + t * STAIR_HALF, mid + t * (STAIR_HALF + TURN_HOLE))))
    return [(well, (mid - STAIR_HALF, mid + STAIR_HALF), PLAT + 0.05), (land, across, DECK + 0.1)]


# ================================================================ the ways down

def well_wall(st: K.Station, M, name: str, s: tuple[float, float], l: tuple[float, float], open_end: int, cap, closed: bool = True) -> None:
    """[CABCAM] the wall round a well on its red tile foot. cap: its blue top, or None. closed: whether its far
    end has a wall of its own (the elevator block stands across a stair's)."""
    t, proud, lean = WALL_THICK, 0.012, 0.14
    far, near = (s[0] - t, s[1]) if open_end > 0 else (s[1] + t, s[0])
    out = lambda u: near + open_end * lean * (1 - (u - PLAT) / WALL_UP)  # noqa: E731  [PHOTO, 2025] the open ends lean back
    bands = [(PLAT, PLAT + BAND, M.stucco), (PLAT + BAND, PLAT + WALL_UP, cap)] if cap is not None else [(PLAT, PLAT + WALL_UP, M.stucco)]
    for k, across in enumerate(((l[0] - t, l[0]), (l[1], l[1] + t))):
        for j, (lo, hi, mat) in enumerate(bands):
            K.cross_prism(st, f"{name}_wall_{k}_{j}", [(far, lo), (out(lo), lo), (out(hi), hi), (far, hi)], across, mat, (2.0, 2.0))
        face = (across[0] - proud, across[0]) if k == 0 else (across[1], across[1] + proud)
        K.box(st, f"{name}_foot_{k}", tuple(sorted((far, near + open_end * (lean + proud)))), face, (PLAT, PLAT + 0.2), M.foot, drop="z-")
        K.box(st, f"{name}_foot_end_{k}", tuple(sorted((near + open_end * (lean - 0.03), near + open_end * (lean + proud)))), across, (PLAT, PLAT + 0.2), M.foot, drop="z-")
        E.quarry(st, M, f"{name}_line_{k}", tuple(sorted((far, near))), tuple(sorted((across[k], across[k] + (0.21 if k else -0.21)))))
    if closed:
        for j, (lo, hi, mat) in enumerate(bands):
            K.box(st, f"{name}_wall_end_{j}", tuple(sorted((far, far + open_end * t))), l, (lo, hi), mat, (2.0, 2.0), drop="z- y- y+")


def escalator(st: K.Station, M, H, name: str, way: D.Way) -> None:
    D.way_down(st, M, H, name, way, STREET, UNDER, wall=M.stucco)
    (s0, s1), l, _ = D.way_box(way, UNDER)
    well_wall(st, M, f"{name}_well", (s0 - HEAD, s1) if way.d > 0 else (s0, s1 + HEAD), l, -way.d, None)


def turned_stair(st: K.Station, M, H, name: str, j: int, mid: float, t: int) -> None:
    """One stair: 18 steps along the platform, a landing, and 20 steps across toward the station's middle."""
    (top, d), land = STAIRS[j], _landing(j)
    l, low = (mid - STAIR_HALF, mid + STAIR_HALF), PLAT - FLIGHT * RISER
    S.stair(st, M, f"{name}_upper", top + d * FLIGHT * S.TREAD, -d, l, PLAT - 0.002, u0=low, step=(RISER, S.TREAD), cheek=M.stucco)
    K.box(st, f"{name}_landing", land, l, (low - 0.3, low), M.stair)
    cross_stair(st, M, f"{name}_lower", land, mid + t * STAIR_HALF, t, low, RISERS - FLIGHT, M.stucco)
    _stair_shaft(st, M, name, j, mid, t)
    well = _stair_holes(j, mid, t)[0][0]
    far = LIFT_S[0] if d > 0 else LIFT_S[1]
    lobby = d < 0  # the elevator's doors look north, over the second stair's well
    if lobby:
        far += LOBBY
        C.sheet(st, f"{name}_lobby", [(LIFT_S[1], l[0], PLAT), (far, l[0], PLAT), (far, l[1], PLAT), (LIFT_S[1], l[1], PLAT)], (far, mid, 9.0), M.brick, (7.46, 3.73))
        K.box(st, f"{name}_lobby_slab", (LIFT_S[1], far), l, (PLAT - 0.15, PLAT - 0.005), M.stucco, (2.0, 2.0), drop="z+ y- y+")
        assert PLAT - 0.15 - (PLAT - int((top - far) / S.TREAD) * RISER) > C.HEADROOM, "the lobby hangs too low over the stair"
    well_wall(st, M, f"{name}_well", tuple(sorted((top, far))), l, -d, M.blue_tile, closed=lobby)
    E.quarry(st, M, f"{name}_head", tuple(sorted((top - d * 0.02, top - d * 1.75))), (mid - STAIR_HALF - WALL_THICK - 0.21, mid + STAIR_HALF + WALL_THICK + 0.21))
    assert well[0] <= min(top, far) and max(top, far) <= well[1] + 0.5


def _stair_shaft(st: K.Station, M, name: str, j: int, mid: float, t: int) -> None:
    """The sides of a turned stair's hole, down to the hall's ceiling, and the low room under the platform that
    the turned flight goes through."""
    (well, across, _), (land, beyond, _) = _stair_holes(j, mid, t)
    inner, outer = mid + t * STAIR_HALF, mid + t * (STAIR_HALF + TURN_HOLE)
    roof, far = PLAT - 0.15, land[1] if STAIRS[j][1] > 0 else land[0]
    near = land[0] if far == land[1] else land[1]
    start = well[0] if far == well[1] else well[1]
    centre = (sum(well) / 2, mid, -1.0)
    sheet = lambda n, pts, to=centre: C.sheet(st, f"{name}_shaft_{n}", pts, to, M.stucco)  # noqa: E731
    up = lambda p, q, lo, hi: [(*p, lo), (*q, lo), (*q, hi), (*p, hi)]  # noqa: E731
    sheet("back", up((well[0], mid - t * STAIR_HALF), (well[1], mid - t * STAIR_HALF), UNDER, PLAT))
    sheet("side", up((start, inner), (near, inner), UNDER, PLAT))
    sheet("head", up((start, across[0]), (start, across[1]), UNDER, PLAT))
    sheet("end", up((far, mid - t * STAIR_HALF), (far, outer), UNDER, roof))
    sheet("over", up((near, inner), (far, inner), roof, PLAT))
    room = (sum(land) / 2, sum(beyond) / 2, -1.0)
    sheet("under_side", up((near, inner), (near, outer), UNDER, roof), room)
    sheet("under_far", up((near, outer), (far, outer), UNDER, roof), room)
    sheet("under_roof", [(near, inner, roof), (far, inner, roof), (far, outer, roof), (near, outer, roof)], room)


def cross_stair(st: K.Station, M, name: str, s: tuple[float, float], top_l: float, t: int, top_u: float, count: int, cheek,
                cheek_up: float = 0.10, riser: float = RISER) -> float:
    """A stair going down across the track, from l top_l toward t (station_fittings.stair only runs along it).
    s: its width. Returns the l of its foot."""
    tread, run = S.TREAD, count * S.TREAD
    at = lambda x: top_l + t * x  # noqa: E731
    for k in range(count - 1):
        u = top_u - (k + 1) * riser
        K.box(st, f"{name}_tread_{k}", (s[0] + 0.1, s[1] - 0.1), tuple(sorted((at(k * tread - 0.02), at((k + 1) * tread)))), (u - riser, u), M.stair, drop="z-")
    line = [(0.0, top_u + cheek_up), (run, top_u - count * riser + cheek_up + riser), (run, top_u - count * riser), (run - 0.8, top_u - count * riser - 0.01), (0.0, top_u - 0.45)]
    for k, side in enumerate(((s[0], s[0] + 0.1), (s[1] - 0.1, s[1]))):
        K.prism(st, f"{name}_cheek_{k}", [(at(x), u) for x, u in line], side, cheek, drop_top=False)
        mid = sum(side) / 2
        rail = lambda x, up: (st.x(mid), at(x), top_u - x * riser / tread + up)  # noqa: B023, E731
        K.pipe(st, f"{name}_rail_{k}", [rail(0.0, S.STAIR_RAIL), rail(run, S.STAIR_RAIL)], 0.024, M.handrail)
        for j in range(int(run / 1.6) + 1):
            K.pipe(st, f"{name}_post_{k}_{j}", [rail(j * 1.6, cheek_up), rail(j * 1.6, S.STAIR_RAIL)], 0.018, M.handrail)
    return at(run)


def lift_block(st: K.Station, M, H, name: str, mid: float) -> None:
    """[LIDAR][CABCAM] the cream block between the two stairs, from the floor to the slats: elevator doors to both
    edges, its blue signs and panel, and the shaft below down to the hall."""
    (a, b), w = LIFT_S, LIFT_HALF
    top, shaft = 4.5, (_landing(0)[1], _landing(1)[0])
    K.box(st, f"{name}_body", (a, b), (mid - w, mid + w), (PLAT, top), M.stucco, (2.0, 2.0))  # its underside shows from the stairs
    K.box(st, f"{name}_shaft", shaft, (mid - 0.95, mid + 0.95), (STREET, PLAT), M.stucco, (2.0, 2.0), drop="z- z+")
    doors = (shaft[0] + 0.35, shaft[1] - 0.35)
    for k, d in enumerate((-1, 1)):
        face = lambda p, q, half=w: tuple(sorted((mid + d * (half + p), mid + d * (half + q))))  # noqa: B023, E731
        K.box(st, f"{name}_foot_{k}", (a - 0.012, b + 0.012), face(0.0, 0.012), (PLAT, PLAT + 0.2), M.foot, drop="z-")
        K.box(st, f"{name}_frame_down_{k}", (doors[0] - 0.1, doors[1] + 0.1), face(0.0, 0.03, 0.95), (STREET, STREET + 2.25), M.trim, drop="z-")
        K.box(st, f"{name}_door_down_{k}", doors, face(0.03, 0.045, 0.95), (STREET, STREET + 2.13), M.steel, drop="z-")
    # [PHOTO, 2025] steel doors in a steel frame on the north end, over their own floor; [PHOTO, 2009] a blue panel on the other end
    K.box(st, f"{name}_frame_up", (b, b + 0.05), (mid - 0.68, mid + 0.68), (PLAT, PLAT + 2.28), M.steel, drop="z- x-")
    for k, d in enumerate((-1, 1)):
        K.box(st, f"{name}_leaf_{k}", (b + 0.05, b + 0.06), tuple(sorted((mid + d * 0.01, mid + d * 0.54))), (PLAT, PLAT + 2.13), M.leaf, drop="z- x-")
        K.box(st, f"{name}_pane_{k}", (b + 0.06, b + 0.066), tuple(sorted((mid + d * 0.16, mid + d * 0.40))), (PLAT + 0.75, PLAT + 1.65), M.window, drop="x-")
    K.box(st, f"{name}_panel", (a - 0.05, a), (mid - 0.5, mid + 0.5), (PLAT + 0.95, PLAT + 2.2), M.blue, drop="x+")


# ================================================================ the street-level hall

def furnish(st: K.Station, M, H, islands: tuple[float, float]) -> None:
    """[GUESS] what stands in the hall: columns under the tracks, lamps, gates across the passage, the agent's
    booth beside them, ticket machines outside them, and maps and benches at the escalators' feet."""
    for k, s in enumerate((25212.0, 25222.0, 25232.0, 25254.0, 25264.0, 25274.0)):
        for j, l in enumerate((1.2, 11.2, 17.3, 27.3)):
            K.box(st, f"hall_column_{k}_{j}", (s - 0.35, s + 0.35), (l - 0.35, l + 0.35), (STREET, UNDER), M.fascia, (1.5, 1.5), drop="z- z+")
    for k, l in enumerate((2.7, 9.4, 14.2, 19.0, 25.8)):
        D.lamp_row(st, H, f"hall_lamps_{k}", (HALL_S[0] + 1.0, HALL_S[1] - 1.0), l, UNDER)
    D.fare_gates(st, H, "gates", 1.2, (ENTRANCE[0] + 1.3, ENTRANCE[1] - 3.0), STREET, along_s=False)
    for side, (a, b) in (("south", (HALL_S[0], ENTRANCE[0] + 1.2)), ("north", (ENTRANCE[1] + 3.2, HALL_S[1]))):
        K.box(st, f"paid_rail_{side}", (a, b), (1.16, 1.24), (STREET, STREET + 1.25), H.steel, drop="z-")
    D.agent_booth(st, H, "booth", (ENTRANCE[1] - 0.6, ENTRANCE[1] + 2.6), (0.2, 2.4), STREET)
    D.ticket_machines(st, H, "tickets", (ENTRANCE[0] - 8.5, ENTRANCE[0] - 1.0), HALL_L[0] + 0.05, 1, STREET)
    for k, mid in enumerate(islands):
        for j, (s, d) in enumerate(((25228.5, -1), (25259.5, 1))):
            map_stand(st, M, f"hall_map_{k}_{j}", s, mid, d, STREET)
    for k, l in enumerate((13.2, 15.3)):
        bike_rack(st, M, f"hall_rack_{k}", 25229.4, l)


def bike_rack(st: K.Station, M, name: str, s: float, l: float) -> None:
    """[PHOTO] Commons "Concourse of MacArthur station", July 2026: cream hoops in a row on two flat rails. Where in the hall, and how many, [GUESS]."""
    half, bar, high = 0.30, 0.06, 0.92
    arch = lambda r, top: [(l - r, STREET), (l - r, top - 0.8 * r), (l, top), (l + r, top - 0.8 * r), (l + r, STREET)]  # noqa: E731
    for k in range(4):
        a = s + 0.2 + 0.9 * k
        K.prism(st, f"{name}_hoop_{k}", arch(half, STREET + high) + arch(half - bar, STREET + high - 1.15 * bar)[::-1], (a, a + bar), M.cream, drop_top=False)
    for k, at in enumerate((l - half, l + half - bar)):
        K.box(st, f"{name}_rail_{k}", (s, s + 3.2), (at - 0.03, at + bar + 0.03), (STREET, STREET + 0.03), M.cream, drop="z- x- x+")


MAP_SHAPE = 384 / 512  # high / wide of the map in posters.jpg (proc_macarthur.posters: 512 by 384 pixels)


def map_stand(st: K.Station, M, name: str, s: float, l: float, d: int, floor: float) -> None:
    """A free-standing lit map case across the hall, its face toward d (the foot of an escalator), a bench before it. Each
    pane shows the system map sheet of the platform's cases (macarthur_ends.PANELS "map"); [PHOTO] Commons, "Concourse of
    MacArthur station", July 2026: lit cases with maps and notices by the gates."""
    import macarthur_ends as E
    K.box(st, f"{name}_frame", (s - 0.10, s + 0.10), (l - 1.35, l + 1.35), (floor, floor + 2.5), M.blue, drop="z-")
    for k in range(2):
        a = l - 1.22 + 1.25 * k
        K.box(st, f"{name}_face_{k}", tuple(sorted((s + d * 0.10, s + d * 0.115))), (a, a + 1.18), (floor + 0.75, floor + 2.3), M.sign, crisp=True)
        sheet = 1.18 * MAP_SHAPE  # the map at its own shape, its middle at the pane's
        E.panel(st, M, f"{name}_map_{k}", "map", s + d * 0.116, a + 0.59, (floor + 1.525 - sheet / 2, floor + 1.525 + sheet / 2), 1.18, d, True)
    K.box(st, f"{name}_bench", tuple(sorted((s + d * 0.5, s + d * 0.95))), (l - 1.0, l + 1.0), (floor + 0.38, floor + 0.48), M.bench)
    K.box(st, f"{name}_bench_foot", tuple(sorted((s + d * 0.6, s + d * 0.85))), (l - 0.8, l + 0.8), (floor, floor + 0.38), M.bench, drop="z- z+")


def entrance(st: K.Station, M, H) -> None:
    """The station's wall on the plaza side with the way in, the piece of plaza before it, and the wall and the
    bridge's underside at 40th Street. [OSM] where; [GUESS] how they look."""
    (s0, s1), l, (a, b) = HALL_S, HALL_L[0], ENTRANCE
    head = STREET + 3.1
    for tag, span, low in (("south", (s0, a), STREET - 0.6), ("north", (b, s1), STREET - 0.6), ("over", (a, b), head)):
        K.box(st, f"entrance_wall_{tag}", span, (l - 0.3, l), (low, DECK - 0.4), M.parapet, (3.0, 1.5), drop="y+")
        C.sheet(st, f"entrance_inside_{tag}", [(span[0], l, low), (span[1], l, low), (span[1], l, UNDER), (span[0], l, UNDER)], (a, 5.0, -3.0), H.wall)
    for k, s in enumerate((a, b)):  # the way in's two jambs, and its head
        K.box(st, f"entrance_jamb_{k}", (s - 0.2, s + 0.2), (l - 0.5, l + 0.1), (STREET, head), M.rust, drop="z-")
    K.box(st, "entrance_sign", (a - 0.2, b + 0.2), (l - 0.55, l - 0.3), (head, head + 0.7), M.sign_dark)
    O.name_board(st, M, "entrance_name", "MacArthur Station", (a + b) / 2, l - 0.58, head + 0.35, -1, cap=0.28, dark=True)
    s_a, s_b, out = APRON
    pts = [(s_a, l, STREET), (s_b, l, STREET), (s_b, out, APRON_U[1]), (s_a, out, APRON_U[0])]
    C.sheet(st, "plaza", pts, (a, -10.0, 5.0), M.fascia, (3.0, 3.0))
    C.sheet(st, "plaza_wall", [(s_a, l, STREET), (s_a, out, APRON_U[0]), (s_a, out, APRON_U[0] + 0.5), (s_a, l, STREET + 3.0)], (b, -10.0, -4.0), M.parapet, (3.0, 1.5))
    K.box(st, "street_wall", (s1, s1 + 0.3), (l - 0.3, HALL_L[1]), (STREET - 1.0, DECK), M.parapet, (3.0, 1.5), drop="x- z-")


def self_check() -> None:
    """Plain numbers: the holes are where the photos have them and nobody hits their head."""
    esc, first, second, north = wells()
    assert abs(esc[1] - 25216.9) < 0.6 and abs(north[0] - 25270.2) < 0.6, (esc, north)
    assert first[1] < second[0] - 1.5, "room for the elevator between the landings"
    assert first[1] < LIFT_S[1] and LIFT_S[0] - first[0] > 4.0
    low = PLAT - FLIGHT * RISER
    for x, over in ((0.0, PLAT - 0.15), (TURN_HOLE, UNDER)):  # where the turned flight passes under each lid
        assert over - (low - x * RISER / S.TREAD) > C.HEADROOM, (x, over)
    face = LIFT_S[0] - STAIRS[0][0]
    assert PLAT - (PLAT - face * RISER / S.TREAD) > C.HEADROOM, "under the elevator block's front"
    assert all(abs(l - sum(i) / 2) > GIRDER_W / 2 + ESC_HALF + 0.2 for l in GIRDERS for i in ((0.0, 12.3), (16.5, 28.86))), "a girder stands under an escalator"
    foot = D.foot(_escalator(*ESCALATORS[0], 0.0), STREET)
    assert HALL_S[0] < foot < 25224.0 and abs(RISER - S.RISER) < 0.005, (foot, RISER)
    print(f"macarthur_hall self-check passed: wells {[(round(a, 1), round(b, 1)) for a, b in wells()]}, riser {RISER:.3f}, escalator foot {foot:.1f}")


if __name__ == "__main__":
    self_check()
