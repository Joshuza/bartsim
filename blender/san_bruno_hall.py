"""The station hall at San Bruno, 107 m long at street level over the island: its floor with three openings, the climbs in
them, the elevator, the gates and the rooms. Its roof, its windows and the openings to the sky are in san_bruno_roof.py.

Everything stands on bays of 35 ft (10.668 m). The bay and its phase come from a camera solved in the photo of 2018, from the
film and from the lidar's openings, which agree to about 0.2 m (data/stations/signs_1215/sb_2018_place.py, film_san_bruno_s.py).

Sources:
  [LIDAR]   USGS 3DEP points of the station (data/stations/signs_1215/san_bruno_rail_heights.md, san_bruno_cross_sections.png),
            measured from the platform's middle and from a rail 1.07 m under the platform: the street is 8.6 m over the rail,
            the hall's walls stand at l 2.2 and 16.1, so it is not centred on the platform.
  [OSM]     way 76840170, the station building, its ends 1 m and 2.3 m outside the hall's end walls, like the roof's.
  [PHOTO]   Commons, data/reference/stations/san_bruno: "Platforms ... 20260813" (two stairs side by side that rise north,
            5.7 m inside the hall), "Fare lobby June 2018" and "Concourse August 2026" (the same view north from the top of those stairs:
            an escalator and a stair in the next opening, a striped wall at the left, tall windows between red columns at the
            right), "San Bruno BART station interior" (the gates), "platform April 2017" (the north climb, a stair and an escalator
            at its right), "San Bruno station 01" and "02", "Train arrives ..." (the tiled block, the elevator in sheet steel, the boards).
  [CABCAM]  yYVpPqd66FA, 50.9 to 52.5 s at 30 frames a second: where the feet, the tiled blocks, the elevator and the LED
            boards stand along the hall, to about 0.3 m. Its train has 8 cars and stops two cars before our 10-car mark.
  [GUESS]   the hall's inside between the photos: the rooms' length, the gates' and the booths' places, the openings' width.

Self-check, no Blender needed: python3 blender/san_bruno_hall.py
"""
from __future__ import annotations

import math

import san_bruno_curves as V
import station_concourse as C
import hall_fittings as H
import station_fittings as F
import station_kit as K
from north_berkeley_climbs import balusters

PLAT = 1.07  # [SRC]
BAY, ARCH_0 = 10.668, -12032.35  # [PHOTO 2017, 2018, CABCAM, LIDAR] 35 ft, and the arch in the middle of the south court


def arch(n: int) -> float:
    """Where the station's arches stand: 0 in the south court, 1 and 11 the hall's two end walls, 12 and 13 north of it."""
    return ARCH_0 + n * BAY


HALL = (arch(1), arch(11))
FLOOR_U = 8.6  # [LIDAR] street level
FLIGHTS = (7, 18, 18)  # [PHOTO 2026] the risers between the two landings
RISERS = sum(FLIGHTS)
RISER = (FLOOR_U - PLAT) / RISERS
THICK = 0.5
ARCH_T = 1.2  # [PHOTO 2018, LIDAR] the arches along the track
STAIR_RUN = C.flights_run(RISERS)
ESC_RUN = F.ESC_LANDING + (FLOOR_U - PLAT) / F.ESC_SLOPE
WALLS = (2.2, 16.1)  # [LIDAR] the hall's outer walls
MIDDLE, WING_L = (-11969.0, -11934.0), -2.2  # [LIDAR, OSM] the taller middle part, and how far it reaches over the Richmond-bound side
DECK_EDGE = 3.1  # [LIDAR] the street deck covers the Richmond-bound track up to here
DECK_UNDER = 7.9  # [LIDAR, PHOTO 2026] the underside of the street deck's edge
HIGH_WALL_L = 0.55  # [PHOTO, the interior] the striped wall under the taller roof, Huntington Avenue side
WELL_L = 7.8  # [GUESS] the openings' other edge, 0.3 m past the climbs
SOUTH_FOOT, SECOND_FOOT, NORTH_FOOT = -12016.0, -11994.65, -11919.8  # [PHOTO, CABCAM] the stairs' first steps
ESC_OUT = 0.9  # [PHOTO 2017] an escalator starts this much before the stair beside it
SECOND_ESC, NORTH_ESC = SECOND_FOOT - ESC_OUT, NORTH_FOOT + ESC_OUT
SOUTH_TOP, SECOND_TOP, NORTH_TOP = SOUTH_FOOT + STAIR_RUN, SECOND_FOOT + STAIR_RUN, NORTH_FOOT - STAIR_RUN
WELL_AFTER = 4.6  # [PHOTO 2018, 2026, CABCAM] the floor ends this far past a stair's first step, on the line of an arch
# [PHOTO 2026] the south opening is the largest: from the end wall to the top of the stairs and from the deck to the far wall, one beam across it
SOUTH_WELL, SECOND_WELL, NORTH_WELL = (HALL[0], SOUTH_TOP), (SECOND_FOOT + WELL_AFTER, SECOND_TOP), (NORTH_TOP, NORTH_FOOT - WELL_AFTER)
WELLS = (SOUTH_WELL, SECOND_WELL, NORTH_WELL)
WELL_ARCHES = (2, 4, 10)  # the arches whose place the openings take
WELL_BEAM_U, WELL_BEAM_S = 7.5, 0.45  # [PHOTO 2026] the straight beams at the south opening: their underside, and half the first one's width
SIDES, BETWEEN = (-2.08, 1.58), (-0.38, -0.12)  # [PHOTO] the climbs' outer sides, from the platform's middle; the gap between the south stairs
LIFT = (-11967.6, -11962.3)  # [CABCAM] one box of sheet steel
LIFT_L, LIFT_HALF = -0.15, 1.25  # [CABCAM] its middle from the platform's, and half its width
LIFT_HIGH, LIFT_BOW = 4.5, 0.6  # [PHOTO 2026] over the hall's floor: its sides, and how much its rounded top rises
ROOMS = (SOUTH_TOP + 1.05, -11971.5)  # [PHOTO 2026] the long wall at the left of the view north; its south end [GUESS]
PORTAL_FOOT, PORTAL_HALF = 13.6, 0.4  # [PHOTO 2026] the white beams' underside at both ends of the middle part, and half their width
TOWER = (ROOMS[0], -11993.5), (11.6, 16.0), 6.8, ((4.3, 4.9), (5.55, 6.8))  # [PHOTO 2026, the platform] the wall's south end reaches up to the roof: where, its height and its slate bands; its length [GUESS]
BLOCKS = ((1, SOUTH_FOOT, -12006.5), (1, SECOND_FOOT, -11982.7), (-1, NORTH_FOOT, -11928.2))  # [CABCAM] the way up, the foot and the upright end of the tiled wedge under each climb
V_TOP = 4.1  # the long wall's top over the floor, san_bruno_inside.RAIL_TOP
BAND = 0.4  # the height of one of its bands
CURB, UNDER_WINDOWS = 0.25, 0.9  # [PHOTO 2017, 2018] the low curb the railings stand on, and the concrete below the east windows
WELL_CURB, WELL_RAIL = 0.16, 1.08  # [PHOTO 2026] the steel curb round the openings to the platform and the rail's top, over the floor
FLOOR_BAND, FLOOR_BAND_AT = 0.71, ARCH_0 + 4 * BAY - 0.37  # [PHOTO 2026] the dark bands' width, and the middle of one; one every third of a bay
JOINTS, JOINT_AT = (BAY / 3, 1.845), 5.35  # [PHOTO 2026] the floor's slabs, and l of one joint
# [PHOTO gates] the lamps that hang in the middle part: rows 4.3 m apart, one every 2.3 m, the middle row half a step off. 17 show in the photo; that
# they go on the same way to the south end is a guess. Hung at 5.3 m the three rows stand evenly between the beam and the striped wall.
GLOBES_U, GLOBE_ROWS, GLOBE_EVERY = FLOOR_U + 5.3, ((10.7, 0.0, 19.0), (6.4, 0.5, 19.48), (2.1, 0.0, 19.2)), 2.3  # l, shift, the roof over them (san_bruno_roof.HIGH)
WELL_POSTS = ((-11988.3, 9.98), (-11985.7, 11.3))  # [PHOTO 2026] two lamp posts between the second climb's stair and escalator: where, and how high their lamps hang over the rail
POST_OUT = 1.2  # [PHOTO 2018] a lamp post this far before the feet


def climbs(mid: float) -> list[tuple[str, float, int, tuple[float, float]]]:
    """(kind, foot, the way it rises, its sides). Going up, an escalator is at the left of the second climb and at the right of the north one."""
    a, b = mid + SIDES[0], mid + SIDES[1]
    stair, escalator = (a, mid - 0.08), (mid + 0.08, b)
    return [("stair", SOUTH_FOOT, 1, (a, mid + BETWEEN[0])), ("stair", SOUTH_FOOT, 1, (mid + BETWEEN[1], b)),
            ("stair", SECOND_FOOT, 1, stair), ("escalator", SECOND_ESC, 1, escalator),
            ("stair", NORTH_FOOT, -1, stair), ("escalator", NORTH_ESC, -1, escalator)]


def stair_path() -> list[tuple[float, float]]:
    """(distance from the first step, height over the platform) at every corner of a stair with its two landings."""
    x, u, out = 0.0, 0.0, [(0.0, 0.0)]
    for k, n in enumerate(FLIGHTS):
        x, u = x + n * F.TREAD, u + n * RISER
        out.append((x, u))
        if k < len(FLIGHTS) - 1:
            x += C.LANDING
            out.append((x, u))
    return out


def stair_height(x: float) -> float:
    path = stair_path()
    for (x0, u0), (x1, u1) in zip(path, path[1:]):
        if x <= x1:
            return u0 + (u1 - u0) * max(0.0, x - x0) / (x1 - x0)
    return path[-1][1]


def under_climbs(x: float, escalator: bool) -> float:
    """The highest the tiles may reach, x metres past a stair's first step: under the stair's steps and the escalator's truss."""
    stair = stair_height(x) - 0.50
    return PLAT + (min(stair, (x + ESC_OUT - F.ESC_LANDING) * F.ESC_SLOPE - 0.80) if escalator else stair)


def floor_bands(st: K.Station, M, pieces: list) -> None:
    """[PHOTO 2018, 2026] broad dark bands across the hall's pale floor, three to a bay, and a dark border along the curved wall."""
    n = int((HALL[1] - HALL[0]) / (BAY / 3)) + 2
    half = FLOOR_BAND / 2
    for j in range(-n, n):
        s = FLOOR_BAND_AT + j * BAY / 3
        for k, ((a, b), near, far) in enumerate(pieces):
            x0, x1 = max(a, s - half), min(b, s + half)
            if x1 - x0 > 0.05:
                V.flat(st, f"hall_band_{j + n}_{k}", [(x, near(x), min(far(x), V.at(V.BORDER, x)) if ROOMS[0] < x < ROOMS[1] else far(x)) for x in (x0, (x0 + x1) / 2, x1)], FLOOR_U + 0.006, M.hall_band, tile=JOINTS, origin=(FLOOR_BAND_AT, JOINT_AT))
    V.flat(st, "hall_border", [(s, V.at(V.BORDER, s), V.wall(s) + 0.05) for s, _ in V.stretch(V.wall, *ROOMS)], FLOOR_U + 0.007, M.hall_band, tile=JOINTS, origin=(FLOOR_BAND_AT, JOINT_AT))


def second_well(st: K.Station, M) -> None:
    """[PHOTO 2026] the second opening's curved side: the floor's cut edge, a low steel curb and the railing on it."""
    a, b = SECOND_WELL
    edge = [*V.WELL_EDGE[:-1], (b, V.WELL_EDGE[-1][1])]
    V.upright(st, "well_cut", edge, (FLOOR_U - THICK, FLOOR_U), M.fascia, tile=(3.0, 3.0))
    path = [(b, WELL_L - 0.2), *reversed(edge), (a, DECK_EDGE)]
    V.rail(st, "well_curb", path, (-0.12, 0.13), (FLOOR_U, FLOOR_U + WELL_CURB), M.curb_steel)
    balusters(st, M.curb_steel, "well_rail", [(s, l, FLOOR_U + WELL_CURB - 0.06) for s, l in path], WELL_RAIL - WELL_CURB + 0.06, crisp=True)
    for k in range(int(V.length(path) / 2.0) + 1):
        (s, l), = V.part(path, 2.0 * k, 2.0 * k + 0.01)[:1]
        K.cylinder(st, f"well_post_{k}", s, l, (FLOOR_U + WELL_CURB, FLOOR_U + WELL_RAIL), 0.03, M.curb_steel, 8, crisp=True)


def south_opening(st: K.Station, M, L) -> None:
    """[PHOTO 2026] from the platform's south end one looks up through it into the roof: a straight beam crosses it at the first arch
    line, the floor begins at the top of the stairs over a second beam, and a ledge runs along the far windows."""
    s, far = arch(2), L.wall_l
    K.box(st, "south_beam", (s - WELL_BEAM_S, s + WELL_BEAM_S), (DECK_EDGE, far), (WELL_BEAM_U, FLOOR_U + CURB), M.fascia, (3.0, 3.0))
    K.box(st, "south_edge", (SOUTH_TOP - 0.03, SOUTH_TOP + 0.35), (WELL_L, far), (WELL_BEAM_U, FLOOR_U + CURB), M.fascia, (3.0, 3.0))
    K.box(st, "south_ledge", (HALL[0], SOUTH_TOP - 0.03), (far - 0.05, WALLS[1]), (FLOOR_U - 0.12, FLOOR_U), M.fascia, (3.0, 3.0))
    K.long_box(st, "south_curb", SOUTH_WELL, (DECK_EDGE - 0.25, DECK_EDGE), (FLOOR_U, FLOOR_U + UNDER_WINDOWS), M.fascia, (3.0, 3.0))
    balusters(st, M.handrail, "south_rail", [(SOUTH_TOP + 0.17, l, FLOOR_U + CURB - 0.1) for l in (far, L.mid + SIDES[1] + 0.1)], C.GUARD - CURB + 0.1)


def floor(st: K.Station, M, L) -> None:
    """The floor round its openings, with the concrete curbs and the railings along them."""
    look, (s0, s1) = (L.mid, FLOOR_U + 2.0), HALL
    ends = [*(x for well in WELLS for x in well)][1:] + [s1]
    flat = lambda l: lambda _s: l  # noqa: E731
    rooms = lambda s: V.wall(s) + 0.1 if ROOMS[0] < s < ROOMS[1] else WALLS[1]  # noqa: E731
    edge = [(SECOND_WELL[0], V.WELL_EDGE[0][1]), *V.WELL_EDGE[1:-1], (SECOND_WELL[1], V.WELL_EDGE[-1][1])]
    curve = lambda s: V.at(edge, s)  # noqa: E731
    straight = [((s0, s1), (L.wall_r, DECK_EDGE)), ((SOUTH_TOP, SECOND_WELL[0]), (WELL_L, WALLS[1])), ((SECOND_WELL[1], s1), (WELL_L, WALLS[1])), *[(s, (DECK_EDGE, WELL_L)) for s in zip(ends[::2], ends[1::2])]]
    for k, (s, l) in enumerate(straight):
        K.box(st, f"hall_slab_{k}", s, l, (FLOOR_U - THICK if k else DECK_UNDER, FLOOR_U - 0.01), M.vault, (3.0, 3.0))
    V.flat(st, "hall_slab_curved", [(s, l, WALLS[1]) for s, l in edge], FLOOR_U - THICK, M.vault, up=False, origin=(s0, 0.0))
    pieces = [(s, flat(max(l[0], WALLS[0])), flat(l[1])) for s, l in straight] + [(SECOND_WELL, curve, flat(WALLS[1]))]
    for k, ((a, b), near, far) in enumerate(pieces):
        V.flat(st, f"hall_floor_{k}", [(s, near(s), far(s)) for s, _ in V.stretch(near, a, b, 1.0)], FLOOR_U, M.hall_floor, tile=JOINTS, origin=(FLOOR_BAND_AT, JOINT_AT))
    floor_bands(st, M, [(s, near, rooms if l == WALLS[1] else far) for (s, near, far), l in zip(pieces, [l[1] for _, l in straight] + [WALLS[1]])])
    K.sweep(st, "hall_floor_wing", [(WING_L, FLOOR_U), (WALLS[0], FLOOR_U)], *MIDDLE, M.hall_floor, look, tile=JOINTS)
    for k, (a, b) in enumerate(((s0, MIDDLE[0]), (MIDDLE[1], s1))):  # the street beside the hall
        K.sweep(st, f"hall_deck_out_{k}", [(L.wall_r, FLOOR_U), (WALLS[0], FLOOR_U)], a, b, M.room, (0.0, FLOOR_U + 50.0), crisp=True)
    south_opening(st, M, L)
    second_well(st, M)
    K.long_box(st, "hall_curb_1", SECOND_WELL, (DECK_EDGE - 0.25, DECK_EDGE), (FLOOR_U, FLOOR_U + UNDER_WINDOWS), M.fascia, (3.0, 3.0))
    for k, (a, b) in enumerate(WELLS[2:], 2):  # the side where the climb arrives stays open
        near, far = (b, a) if k == 2 else (a, b)  # the edge over the climb's foot, and the one at its top
        way = 1 if near < far else -1
        K.long_box(st, f"hall_curb_{k}", (a, b), (DECK_EDGE - 0.25, DECK_EDGE), (FLOOR_U, FLOOR_U + UNDER_WINDOWS), M.fascia, (3.0, 3.0))
        K.box(st, f"hall_curb_foot_{k}", tuple(sorted((near, near - way * 0.25))), (DECK_EDGE, WELL_L), (FLOOR_U, FLOOR_U + CURB), M.fascia, (3.0, 3.0))
        K.long_box(st, f"hall_curb_side_{k}", (a, b), (WELL_L, WELL_L + 0.12), (FLOOR_U, FLOOR_U + CURB), M.fascia, (3.0, 3.0))
        path = [(far, WELL_L + 0.06), (near - way * 0.12, WELL_L + 0.06), (near - way * 0.12, DECK_EDGE)]
        balusters(st, M.curb_steel, f"hall_rail_{k}", [(s, l, FLOOR_U + CURB - 0.1) for s, l in path], C.GUARD - CURB + 0.1, crisp=True)


def tower(st: K.Station, M) -> None:
    """[PHOTO 2026, the platform] the long wall's south end goes on up to the roof, white with slate bands."""
    s, l, high, stripes = TOWER
    K.box(st, "tower", s, l, (FLOOR_U + V_TOP, FLOOR_U + high), M.tile_white, (2.4, 1.0), drop="z- z+")
    for k, (u0, u1) in enumerate(stripes):
        K.box(st, f"tower_band_{k}", (s[0] - 0.012, s[1] + 0.012), (l[0] - 0.012, l[1] + 0.012), (FLOOR_U + u0, FLOOR_U + u1 + 0.012 * k), M.tile_blue, (2.4, 1.0))


def hanging_globes(st: K.Station, M, h) -> None:
    """[PHOTO, the interior] saucer lamps on thin rods in three rows under the middle part's roof."""
    for j, (l, shift, roof) in enumerate(GLOBE_ROWS):
        for k in range(14):
            s = MIDDLE[1] - 2.3 - GLOBE_EVERY * (k + shift)
            K.cylinder(st, f"hung_{k}_{j}_rod", s, l, (GLOBES_U + 0.15, roof), 0.012, M.post, 4, crisp=True)
            K.lathe(st, f"hung_{k}_{j}_shade", [(0.0, 0.15), (0.055, 0.14), (0.21, 0.025), (0.21, 0.0)], s, l, GLOBES_U, M.post, 12, crisp=True)
            K.lathe(st, f"hung_{k}_{j}_globe", [(0.20, 0.0), (0.15, -0.08), (0.06, -0.13), (0.0, -0.14)], s, l, GLOBES_U, h.globe, 12, crisp=True)


def wedge(foot: float, d: int, end: float, escalator: bool, u: tuple[float, float]) -> list[tuple[float, float]]:
    """The (s, u) outline of one band of the tiles under a climb, from where the band first fits under it to the upright end."""
    far = abs(end - foot)
    xs = [0.05 * k for k in range(int(far / 0.05))] + [far]
    inside = [(x, min(u[1], under_climbs(x, escalator))) for x in xs if under_climbs(x, escalator) > u[0] + 0.02]
    if len(inside) < 2:
        return []
    kept = [inside[0]]
    for k in range(1, len(inside) - 1):  # only the corners
        (x0, u0), (x1, u1), (x2, u2) = inside[k - 1:k + 2]
        if abs((u1 - u0) * (x2 - x1) - (u2 - u1) * (x1 - x0)) > 1e-7:
            kept.append(inside[k])
    kept.append(inside[-1])
    return [(foot + d * x, round(v, 3)) for x, v in [(kept[0][0], u[0]), *kept, (far, u[0])]]


def blocks(st: K.Station, M, L) -> None:
    """[PHOTO, CABCAM] the space under each climb is walled in, from near its foot to an upright end, in bands of two tiles."""
    for k, (d, foot, end) in enumerate(BLOCKS):
        l = (L.mid + SIDES[0] + 0.05, L.mid + SIDES[1] - 0.05)
        top = under_climbs(abs(end - foot), k > 0)
        for j in range(int((top - PLAT) / BAND) + 1):
            outline = wedge(foot, d, end, k > 0, (PLAT + j * BAND, PLAT + (j + 1) * BAND))
            if outline:
                K.cross_prism(st, f"block_{k}_{j}", outline, l, M.room_stripe if j % 2 else M.room)
    F.end_room(st, M, "block_door", BLOCKS[2][2] - 0.26, (L.mid + SIDES[0] + 0.05, L.mid + SIDES[1] - 0.05), under_climbs(NORTH_FOOT - BLOCKS[2][2], True), -1, M.room, M.blue_door,
               door_l=L.mid, stripe=M.room_stripe)


def stair_rails(st: K.Station, M, name: str, foot: float, d: int, l: tuple[float, float]) -> None:
    """[PHOTO 2026] upright bars on both sides of a stair and a plain handrail up its middle."""
    path = [(foot + d * x, PLAT + u + RISER) for x, u in stair_path()]
    for k, x in enumerate((l[0] + 0.05, l[1] - 0.05)):
        balusters(st, M.handrail, f"{name}_side_{k}", [(s, x, u) for s, u in path], 1.0)
    mid = sum(l) / 2
    K.pipe(st, f"{name}_middle", [(st.x(foot - d * 0.3), mid, PLAT + F.STAIR_RAIL), *[(st.x(s), mid, u + F.STAIR_RAIL) for s, u in path]], 0.024, M.handrail)
    for k in range(int(STAIR_RUN / 2.0) + 1):
        x = 0.1 + 2.0 * k
        K.pipe(st, f"{name}_middle_post_{k}", [(st.x(foot + d * x), mid, PLAT + stair_height(x)), (st.x(foot + d * x), mid, PLAT + stair_height(x) + RISER + F.STAIR_RAIL)], 0.02, M.handrail)


def rise(st: K.Station, M, L) -> None:
    """The stairs and escalators."""
    for k, (kind, foot, d, l) in enumerate(climbs(L.mid)):
        if kind == "stair":  # its last step ends 3 mm under the floor it meets, or the two flicker
            C.flights(st, M, f"hall_stair_{k}", foot, d, l, PLAT, RISERS, step=(RISER - 0.003 / RISERS, F.TREAD), landing_in=0.1, plan=FLIGHTS, cheek=M.steel)
            stair_rails(st, M, f"hall_stair_{k}_rails", foot, d, l)
        else:
            F.escalator(st, M, f"hall_escalator_{k}", foot, d, l, FLOOR_U, glass=False)


def lamp_posts(mid: float) -> list[tuple[float, float, float]]:
    """(s, l, the floor's height): [PHOTO 2018, 2026] one before each climb, and one on the first landing between the south stairs."""
    between = mid + sum(BETWEEN) / 2
    landing = stair_path()[1]
    return [(SOUTH_FOOT - POST_OUT, between, PLAT), (SOUTH_FOOT + landing[0] + C.LANDING / 2, between, PLAT + landing[1]),
            (SECOND_ESC - POST_OUT, mid, PLAT), (NORTH_ESC + POST_OUT, mid, PLAT)]


def furnish(st: K.Station, M, L) -> None:
    """The elevator, the hall's hanging lamps, the wall's tall south end and the lamp posts. The rest is in san_bruno_inside.py."""
    h, lift = H.finishes(), L.mid + LIFT_L
    H.shaft(st, M, h, "lift", LIFT, (lift - LIFT_HALF, lift + LIFT_HALF), FLOOR_U + LIFT_HIGH, [(PLAT, -1), (FLOOR_U, -1)], M.steel, (3.0, 3.0), seams=True)
    bow = [(lift + LIFT_HALF * math.cos(math.pi * k / 12), FLOOR_U + LIFT_HIGH - 0.02 + LIFT_BOW * math.sin(math.pi * k / 12)) for k in range(13)]
    K.prism(st, "lift_top", bow, LIFT, M.steel, drop_top=False)
    tower(st, M)
    hanging_globes(st, M, h)
    for k, (s, l, u) in enumerate(lamp_posts(L.mid)):
        H.globe_post(st, M, h, f"globes_{k}", s, l, u)
    for k, (s, u) in enumerate(WELL_POSTS):
        foot = u - max(high for _, high in H.GLOBES)
        H.globe_post(st, M, h, f"well_globes_{k}", s, L.mid, foot)
        K.cylinder(st, f"well_globes_{k}_stem", s, L.mid, (PLAT, foot), 0.05, M.post, 12)


def build(st: K.Station, M, L) -> None:
    floor(st, M, L)
    rise(st, M, L)
    blocks(st, M, L)
    furnish(st, M, L)


def self_check() -> None:
    from math import isclose
    assert 0.17 < RISER < 0.1778 and isclose(FLOOR_U, PLAT + RISERS * RISER)
    assert isclose(stair_path()[-1][0], STAIR_RUN, abs_tol=0.01) and isclose(stair_path()[-1][1], FLOOR_U - PLAT)
    assert SOUTH_WELL[0] < arch(2) < SOUTH_WELL[1] and PLAT + stair_height(arch(2) + WELL_BEAM_S - SOUTH_FOOT) + 2.1 < WELL_BEAM_U, "a head meets the south beam"
    for n, edge, top in zip(WELL_ARCHES[1:], (SECOND_WELL[0], NORTH_WELL[1]), (SECOND_TOP, NORTH_TOP)):
        assert abs(arch(n) - edge) < 1.5, "an opening does not begin at its arch"  # [PHOTO] the beam over the climb is the arch's
        assert abs(top - edge) < BAY, "a climb is longer than its bay"
    for (a, b), esc_top in zip(WELLS[1:], (SECOND_ESC + ESC_RUN, NORTH_ESC - ESC_RUN)):
        assert a - 0.01 <= esc_top <= b + 0.01, "an escalator ends under the floor"
    assert PLAT + stair_height(WELL_AFTER) + 2.1 < FLOOR_U - THICK, "a head meets the floor's edge on the stairs"
    assert SECOND_WELL[1] + 8.0 < LIFT[0] < LIFT[1] < NORTH_WELL[0] - 8.0, "no room round the elevator"
    V.self_check()
    assert abs(V.WELL_EDGE[0][0] - SECOND_WELL[0]) < 0.01 and abs(V.WELL_EDGE[-1][0] - SECOND_WELL[1]) < 0.02
    tops = [under_climbs(abs(end - foot), k > 0) for k, (_, foot, end) in enumerate(BLOCKS)]
    assert all(4.0 < u < 7.0 for u in tops), tops  # [PHOTO 2017, CABCAM] the north one's end is 5.1 to 5.6 high
    assert all(wedge(foot, d, end, k > 0, (PLAT, PLAT + BAND)) for k, (d, foot, end) in enumerate(BLOCKS))
    print(f"san_bruno_hall: self-check passed; hall {HALL[0]:.2f} to {HALL[1]:.2f}; stairs {STAIR_RUN:.1f} m and escalators {ESC_RUN:.1f} m long; "
          f"openings {', '.join(f'{a:.1f} to {b:.1f}' for a, b in WELLS)}; tiled ends {', '.join(f'{u:.1f}' for u in tops)} over the rail")


if __name__ == "__main__":
    self_check()
