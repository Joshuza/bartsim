"""The ways up at North Berkeley: the open well over the middle of the platform with its two stairs, an
escalator beyond each end of it, and the hall of the station house above (build_station_north_berkeley.py).

Sources:
  [PHOTO]   Commons, data/stations/red_survey/north_berkeley/photos. "Central stairs at North Berkeley station, March 2018":
            a landing as wide as the well; from each end of it one stair goes down beside the middle and one goes up
            along the right-hand wall, 14 risers; teal tiles on the well's walls with white plaster below, a lit tube
            along the top of both long walls, an advert low on the end wall, dark balusters, red tiles with yellow
            nosings on concrete steps, benches under the landing. "North Berkeley BART station 2016 2" and "... 2016 3":
            the escalator's foot toward the platform's end, its sides clad down to the platform, its opening a little
            wider than it is, a dark board across the island in front of it.
  [MAP]     BART's station map (https://www.bart.gov/sites/default/files/documents/station/NorthBerkeley.pdf): an escalator
            at both ends of the stairs, the station house over the platform's middle, the elevator 19 m from the south end.
  [CABCAM]  red f0778 and f0779: the southern escalator's foot, 24 m before the platform's middle.
  [SRC]     station_fittings.py, station_concourse.py: steps, escalator slope, guard height, headroom.
            California Building Code 1011.8: at most 12 ft between landings, 20 risers of 7 in.
  [GUESS]   the hall's walls and ceiling. The real hall is round and taller; this one stays under the lidar ground
            (station_ground.py), and only a little of it shows from the platform.

Self-check, no Blender needed: python3 blender/north_berkeley_climbs.py
"""
from __future__ import annotations

import math

import station_concourse as C
import station_doors as Doors
import station_fittings as F
import station_kit as K

try:
    import bmesh
except ImportError:  # the layout and its check also run in system Python
    bmesh = None

PLAT = 1.07  # [SRC]
MIDDLE = 31643.3  # the platform's middle
LOW, HIGH = 20, 14  # risers: [SRC] as many as the code lets one flight have; [PHOTO]
LANDING_U = PLAT + LOW * F.RISER
FLOOR_U = LANDING_U + HIGH * F.RISER  # the hall's floor, 6.05 m over the platform
LANDING_HALF = 2.0  # [PHOTO] about 4 m from edge to edge
WELL_HALF = LANDING_HALF + HIGH * F.TREAD  # the upper flights end at the well's ends
WELL_W = 2.55  # [PHOTO] half the well's width, inside the coffer of an island 6.74 m wide
FLIGHT_W, FLIGHT_GAP = 1.7, 0.1  # [PHOTO]
WALL = 0.22  # the well's frame under the ceiling
TEAL_FROM = PLAT + 4.35  # [PHOTO] plaster below, tiles above
ESC_FOOT, ESC_W, ESC_HALF_HOLE = 24.0, 1.6, 1.15  # from the middle [CABCAM]; [PHOTO]
HALL_HALF = 4.6  # [GUESS]
# [PHOTO] "fare lobby panorama, March 2018": pale concrete walls with windows between piers, a grey concrete roof on ribs, long lamps
# between them, everything clearly darker than the daylight in the windows
WINDOWS, WINDOW_EVERY, PIER_WIDE = (0.95, 2.25), 2.4, 0.45  # over the floor; along the wall
# [PHOTO] the real hall is round: concrete ribs run out from a round skylight, with a ring of short lamps between them. Ours is long and low
# under the street, so its roof is that shallow cone over the well, cut off by the hall's four walls
SKYLIGHT_R, SKYLIGHT_UP, CONE_TOP = 1.75, 0.35, 9.9  # the opening, how far its glass lies over the ring, the ring's height
RIBS, RIB_WIDE, RIB_DEEP, LAMP_RING = 24, 0.16, 0.20, (3.1, 4.0)
HALL_LAMP_W, SKY_W, WELL_LAMP_W = 130.0, 580.0, 24.0  # the bake's, so that the concrete comes out as bright as in the panorama
HALL_S = (-19.0, 17.4)  # from the middle
CONE_FALL = 0.016  # per metre out from the skylight, so that people can stand up in the whole hall
BEND, BEND_FALL = 11.0, 0.19  # from here north, past the escalator's landing, the roof also falls with the street
GROUND = ((-19.0, 11.0), (-3.0, 10.9), (5.0, 10.4), (11.0, 10.1), (13.0, 9.7), (17.4, 8.9))  # (from the middle, u) the lowest street over the hall as the game shows it
BALUSTER_EVERY = 0.16

Point = tuple[float, float, float]


WELL_FIRST_CASE = 7  # the well's cases show these of the platform's (advert_atlas.NORTH_BERKELEY), after its walls' first ones


def escalators(soffit: float, slab: float) -> dict[int, C.Plan]:
    """By the way each one rises: +1 stands south of the well, -1 north of it."""
    return {d: C.climb_plan(MIDDLE - d * ESC_FOOT, d, PLAT, soffit, slab, FLOOR_U, end_wall=0.4) for d in (1, -1)}


def low_l(d: int, mid: float) -> tuple[float, float]:
    """Across the platform, the flight that comes up from the d end: beside the middle, next to the upper one."""
    inner = -d * (WELL_W - FLIGHT_W - FLIGHT_GAP)
    return tuple(sorted((mid + inner, mid + inner + d * FLIGHT_W)))


def high_l(d: int, mid: float) -> tuple[float, float]:
    """The flight from the landing up to the d end: on the right for someone walking that way."""
    return tuple(sorted((mid - d * WELL_W, mid - d * (WELL_W - FLIGHT_W))))


def low_foot(d: int) -> float:
    return MIDDLE + d * (LANDING_HALF + LOW * F.TREAD)


def well_box(mid: float, soffit: float, top: float) -> C.Box:
    return (MIDDLE - WELL_HALF, MIDDLE + WELL_HALF), (mid - WELL_W, mid + WELL_W), (soffit - 0.02, top + 0.05)


def cone(x: float, y: float) -> float:
    """The shallow cone's height at x along and y across from the middle."""
    return CONE_TOP - CONE_FALL * max(0.0, math.hypot(x, y) - SKYLIGHT_R)


def roof(x: float, y: float) -> float:
    """The cone, bent down in the north where the street falls."""
    return cone(x, y) - BEND_FALL * max(0.0, x - BEND)


def bent(points: list[Point]) -> list[list[Point]]:
    """A flat piece drawn on the cone, cut where the roof bends, with everything over the floor lowered past it."""
    out = []
    for sign in (-1, 1):
        ring = []
        for p, q in zip(points, points[1:] + points[:1]):
            a, b = sign * (p[0] - MIDDLE - BEND), sign * (q[0] - MIDDLE - BEND)
            if a >= 0:
                ring.append(p)
            if a * b < 0:
                ring.append(tuple(v + (w - v) * a / (a - b) for v, w in zip(p, q)))
        if len(ring) > 2 and max(p[0] for p in ring) - min(p[0] for p in ring) > 1e-6 or len(ring) == len(points):
            out.append([(s, l, u - (BEND_FALL * max(0.0, s - MIDDLE - BEND) if u > FLOOR_U + 0.01 else 0.0)) for s, l, u in ring])
    return out


def rays() -> list[tuple[float, float, float, bool]]:
    """Directions out from the skylight, in turn: (cos, sin, metres to the hall's wall, a rib stands on it). The corners get one too."""
    turns = [(2 * math.pi * (k + 0.5) / RIBS, True) for k in range(RIBS)]
    turns += [(math.atan2(y, x) % (2 * math.pi), False) for x in HALL_S for y in (-HALL_HALF, HALL_HALF)]
    out = []
    for t, rib in sorted(turns):
        c, s = math.cos(t), math.sin(t)
        out.append((c, s, min(HALL_S[c > 0] / c, HALL_HALF / abs(s)), rib))
    return out


# ================================================================ Blender

def balusters(st: K.Station, mat, name: str, path: list[Point], high: float, crisp: bool = False) -> None:
    """[PHOTO] upright bars under a rail, along (s, l, u) points at floor height. Also used by the other Berkeley stations.
    crisp: without a light picture, for near-black bars: hundreds of them take the room of whole walls in it."""
    bm = bmesh.new()
    for a, b in zip(path, path[1:]):
        n = max(1, round(math.dist(a, b) / BALUSTER_EVERY))
        for k in range(n):
            s, l, u = (p + (q - p) * k / n for p, q in zip(a, b))
            cube = bmesh.ops.create_cube(bm, size=1.0)["verts"]
            bmesh.ops.scale(bm, verts=cube, vec=(0.02, 0.02, high - 0.1))
            bmesh.ops.translate(bm, verts=cube, vec=(st.x(s), l, u + 0.1 + (high - 0.1) / 2))
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if abs(f.normal.z) > 0.9], context="FACES")
    K.uv_box(bm)
    K.mesh_object(st, f"{name}_balusters", bm, [mat], crisp)
    for tag, up in (("top", high), ("foot", 0.1)):
        K.pipe(st, f"{name}_{tag}", [(st.x(s), l, u + up) for s, l, u in path], 0.032 if tag == "top" else 0.018, mat)


def _flight(st: K.Station, M, name: str, foot: float, d: int, l: tuple[float, float], u0: float, count: int) -> None:
    """[PHOTO] concrete steps, a red tile on each tread with a yellow nosing, balusters on both sides."""
    F.stair(st, M, name, foot, d, l, u0 + count * F.RISER - 1e-4, u0=u0, cheek=M.step, cheek_up=-0.06, rail=M.trim)
    reds, yellows = bmesh.new(), bmesh.new()
    for k in range(count):
        u = u0 + (k + 1) * F.RISER + 0.004
        for bm, x0, x1 in ((yellows, 0.0, 0.055), (reds, 0.055, F.TREAD)):
            s = [foot + d * (k * F.TREAD + x) for x in (x0, x1)]
            face = bm.faces.new([bm.verts.new((st.x(a), b, u)) for a, b in ((s[0], l[0] + 0.14), (s[1], l[0] + 0.14), (s[1], l[1] - 0.14), (s[0], l[1] - 0.14))])
            face.normal_update()
            if face.normal.z < 0:
                face.normal_flip()
    for bm, tag, mat in ((reds, "treads", M.floor), (yellows, "nosings", M.nosing)):
        K.uv_box(bm, (2.0, 2.0))
        K.mesh_object(st, f"{name}_{tag}", bm, [mat])
    top = foot + d * count * F.TREAD
    for k, ll in enumerate((l[0] + 0.05, l[1] - 0.05)):
        balusters(st, M.trim, f"{name}_side_{k}", [(foot, ll, u0 + F.RISER), (top, ll, u0 + (count + 1) * F.RISER)], F.STAIR_RAIL)


def _stairs(st: K.Station, M, mid: float) -> None:
    a, b = MIDDLE - LANDING_HALF, MIDDLE + LANDING_HALF
    K.box(st, "landing", (a, b), (mid - WELL_W, mid + WELL_W), (LANDING_U - 0.35, LANDING_U), M.step, (2.0, 2.0))
    C.sheet(st, "landing_tiles", [(a, mid - WELL_W, LANDING_U + 0.004), (b, mid - WELL_W, LANDING_U + 0.004), (b, mid + WELL_W, LANDING_U + 0.004),
                                  (a, mid + WELL_W, LANDING_U + 0.004)], (MIDDLE, mid, 99.0), M.floor)
    for d, tag in ((1, "north"), (-1, "south")):
        low, high, edge = low_l(d, mid), high_l(d, mid), MIDDLE + d * LANDING_HALF
        _flight(st, M, f"low_{tag}", low_foot(d), -d, low, PLAT, LOW)
        _flight(st, M, f"high_{tag}", edge, d, high, LANDING_U, HIGH)
        free = sorted((mid + d * WELL_W, low[1] if d > 0 else low[0]))  # the landing's edge beside the two flights
        balusters(st, M.trim, f"landing_{tag}", [(edge - d * 0.05, l, LANDING_U) for l in free], C.GUARD)
    for k, l in enumerate((mid - 1.3, mid + 1.3)):  # [PHOTO] wooden benches under the landing
        K.box(st, f"well_bench_{k}", (MIDDLE - 1.8, MIDDLE + 1.8), (l - 0.25, l + 0.25), (PLAT + 0.38, PLAT + 0.45), M.wood)
        for j, s in enumerate((-1.5, 1.5)):
            K.box(st, f"well_bench_{k}_leg_{j}", (MIDDLE + s - 0.04, MIDDLE + s + 0.04), (l - 0.2, l + 0.2), (PLAT, PLAT + 0.38), M.trim, drop="z- z+")


def _well(st: K.Station, M, mid: float, soffit: float, slab: float) -> None:
    """The walls from the platform's ceiling to the hall's floor, the tubes along them, the adverts and the guard."""
    a, b, l0, l1 = MIDDLE - WELL_HALF, MIDDLE + WELL_HALF, mid - WELL_W, mid + WELL_W
    inside = (MIDDLE, mid, 5.5)
    C.rim(st, "well", ((a, b), (l0, l1), (soffit - 0.02, 0.0)), slab, M.wall_white, WALL)
    for k, l in enumerate((l0, l1)):  # the walls stand on the rim's beams, which reach up to the slab
        for tag, u0, u1, mat in (("plaster", slab, TEAL_FROM, M.wall_white), ("teal", TEAL_FROM, FLOOR_U, M.teal)):
            C.sheet(st, f"well_{tag}_{k}", [(a, l, u0), (b, l, u0), (b, l, u1), (a, l, u1)], inside, mat, (1.0, 1.0))
        sgn = 1 if k == 0 else -1
        # [PHOTO] central stairs, March 2018: a cream coping along the hall's floor and a thin line of light under it
        K.long_box(st, f"well_coping_{k}", (a, b), tuple(sorted((l - sgn * 0.04, l + sgn * 0.16))), (FLOOR_U - 0.12, FLOOR_U + 0.05), M.flange, (2.0, 1.0))
        K.long_box(st, f"well_tube_{k}", (a + 0.1, b - 0.1), tuple(sorted((l + sgn * 0.02, l + sgn * 0.11))), (FLOOR_U - 0.155, FLOOR_U - 0.121), M.tube, crisp=True)
        for j in range(4):
            K.bake_lamp(st, f"L_well_{k}_{j}", "POINT", (st.x(a + (b - a) * (j + 0.5) / 4), l + sgn * 0.5, FLOOR_U - 0.3), WELL_LAMP_W, (1.0, 0.97, 0.90), shadow_soft_size=0.1)
    for d, s in ((1, b), (-1, a)):
        C.sheet(st, f"well_end_{d}", [(s, l0, slab), (s, l1, slab), (s, l1, FLOOR_U), (s, l0, FLOOR_U)], inside, M.teal, (1.0, 1.0))
        high = high_l(d, mid)
        ad = sorted((mid + d * (WELL_W - 0.1), (high[1] if d > 0 else high[0]) + d * 0.1))  # [PHOTO] beside the upper flight
        K.box(st, f"well_ad_frame_{d}", tuple(sorted((s, s - d * 0.05))), tuple(ad), (soffit + 0.05, soffit + 0.85), M.trim)
        K.box(st, f"well_ad_{d}", tuple(sorted((s - d * 0.05, s - d * 0.055))), (ad[0] + 0.05, ad[1] - 0.05), (soffit + 0.1, soffit + 0.8), M.sign, crisp=True)
        _well_posters(st, M, f"well_ad_{d}", s - d * 0.056, (ad[0] + 0.05, ad[1] - 0.05), (soffit + 0.1, soffit + 0.8), d)
    out = 0.1  # the guard stands on the floor just outside the well
    n, s = high_l(1, mid), high_l(-1, mid)
    balusters(st, M.trim, "well_guard_r", [(b + out, n[1], FLOOR_U), (b + out, l1 + out, FLOOR_U), (a - out, l1 + out, FLOOR_U), (a - out, s[1], FLOOR_U)], C.GUARD)
    balusters(st, M.trim, "well_guard_l", [(a - out, s[0], FLOOR_U), (a - out, l0 - out, FLOOR_U), (b + out, l0 - out, FLOOR_U), (b + out, n[0], FLOOR_U)], C.GUARD)


def _windows(st: K.Station, M, name: str, l: float, inward: int, s0: float, s1: float) -> None:
    """[PHOTO] fare lobby panorama: bright panes between concrete piers, a dark bar down the middle of each and a dark frame round it."""
    n = int((s1 - s0 - PIER_WIDE) / WINDOW_EVERY)
    first = (s0 + s1 - n * WINDOW_EVERY) / 2
    u = (FLOOR_U + WINDOWS[0], FLOOR_U + WINDOWS[1])
    side = lambda a, b: tuple(sorted((l + inward * a, l + inward * b)))  # noqa: E731
    for k in range(n):
        a, b = first + k * WINDOW_EVERY + PIER_WIDE / 2, first + (k + 1) * WINDOW_EVERY - PIER_WIDE / 2
        if u[1] + 0.3 > min(roof(v - MIDDLE, HALL_HALF) for v in (a, b)) - RIB_DEEP:
            continue  # the low north end has no room for one
        K.box(st, f"{name}_frame_{k}", (a - 0.05, b + 0.05), side(0.0, 0.03), (u[0] - 0.05, u[1] + 0.05), M.bronze, crisp=True)
        K.box(st, f"{name}_pane_{k}", (a, b), side(0.03, 0.036), u, M.daylight, crisp=True)
        K.box(st, f"{name}_bar_{k}", ((a + b) / 2 - 0.025, (a + b) / 2 + 0.025), side(0.036, 0.06), u, M.bronze, crisp=True)


def _hall(st: K.Station, M, mid: float, plans: dict[int, C.Plan]) -> None:
    """The floor round the three openings, concrete walls with windows, and the ribbed roof round its skylight."""
    s0, s1 = MIDDLE + HALL_S[0], MIDDLE + HALL_S[1]
    l0, l1, look = mid - HALL_HALF, mid + HALL_HALF, (MIDDLE, mid, FLOOR_U + 1.0)
    holes = sorted([((MIDDLE - WELL_HALF, MIDDLE + WELL_HALF), WELL_W), *[(p.span(p.hall_at, p.top), ESC_HALF_HOLE) for p in plans.values()]])
    ends = [s0, *[v for h, _ in holes for v in h], s1]
    strips = [(*span, l0, l1) for span in zip(ends[::2], ends[1::2])]
    strips += [(a, b, *side) for (a, b), half in holes for side in ((l0, mid - half), (mid + half, l1))]
    for k, (a, b, p, q) in enumerate(strips):
        C.sheet(st, f"hall_floor_{k}", [(a, p, FLOOR_U), (b, p, FLOOR_U), (b, q, FLOOR_U), (a, q, FLOOR_U)], (MIDDLE, mid, 99.0), M.floor)
    around = rays()
    at = lambda c, s, r: (MIDDLE + c * r, mid + s * r, cone(c * r, s * r))  # noqa: E731

    def on_roof(name: str, points: list[Point], look: Point) -> None:
        for n, piece in enumerate(bent(points)):
            C.sheet(st, f"{name}_{n}", piece, look, M.hall_wall)

    for k, ((c, s, r, _), (c1, s1_, r1, _)) in enumerate(zip(around, around[1:] + around[:1])):
        on_roof(f"hall_roof_{k}", [at(c, s, SKYLIGHT_R), at(c, s, r), at(c1, s1_, r1)], look)
        on_roof(f"hall_roof_in_{k}", [at(c, s, SKYLIGHT_R), at(c1, s1_, r1), at(c1, s1_, SKYLIGHT_R)], look)
    ribs = [q for q in around if q[3]]
    for k, (c, s, r, _) in enumerate(ribs):
        side = lambda q, t, down: (q[0] - s * t, q[1] + c * t, q[2] - down)  # noqa: B023, E731
        n, f, h = at(c, s, SKYLIGHT_R - 0.02), at(c, s, r), RIB_WIDE / 2
        for tag, t in (("a", -h), ("b", h)):
            on_roof(f"hall_rib_{k}_{tag}", [side(n, t, 0), side(f, t, 0), side(f, t, RIB_DEEP), side(n, t, RIB_DEEP)], side(n, 9 * t, 0))
        on_roof(f"hall_rib_{k}_foot", [side(n, -h, RIB_DEEP), side(f, -h, RIB_DEEP), side(f, h, RIB_DEEP), side(n, h, RIB_DEEP)], look)
        turn = 2 * math.pi * k / len(ribs)  # halfway between this rib and the one before it
        c, s = math.cos(turn), math.sin(turn)
        p, q, w = at(c, s, LAMP_RING[0]), at(c, s, LAMP_RING[1]), 0.05
        C.sheet(st, f"hall_lamp_{k}", [(p[0] + s * w, p[1] - c * w, p[2] - 0.05), (q[0] + s * w, q[1] - c * w, q[2] - 0.05), (q[0] - s * w, q[1] + c * w, q[2] - 0.05), (p[0] - s * w, p[1] + c * w, p[2] - 0.05)], look, M.tube, crisp=True)
    circle = [(MIDDLE + SKYLIGHT_R * math.cos(2 * math.pi * k / 24), mid + SKYLIGHT_R * math.sin(2 * math.pi * k / 24)) for k in range(24)]
    ring, glass = CONE_TOP - RIB_DEEP - 0.04, CONE_TOP + SKYLIGHT_UP
    for k, (p, q) in enumerate(zip(circle, circle[1:] + circle[:1])):  # the skylight's concrete ring, and the bars across its glass
        C.sheet(st, f"hall_ring_{k}", [(*p, ring), (*q, ring), (*q, glass), (*p, glass)], (MIDDLE, mid, ring), M.hall_wall)
        if k % 2 == 0 and k < 12:
            c, s, far = (p[0] - MIDDLE) * 1.0, (p[1] - mid) * 1.0, circle[k + 12]
            w = (-s / SKYLIGHT_R * 0.03, c / SKYLIGHT_R * 0.03)
            C.sheet(st, f"hall_skylight_bar_{k}", [(p[0] + w[0], p[1] + w[1], glass - 0.03), (far[0] + w[0], far[1] + w[1], glass - 0.03), (far[0] - w[0], far[1] - w[1], glass - 0.03), (p[0] - w[0], p[1] - w[1], glass - 0.03)], look, M.bronze, crisp=True)
    C.sheet(st, "hall_skylight", [(*p, glass) for p in circle], look, M.daylight, crisp=True)
    K.bake_lamp(st, "L_skylight", "AREA", (st.x(MIDDLE), mid, ring), SKY_W, (0.95, 0.98, 1.0), shape="DISK", size=2 * SKYLIGHT_R)
    for k, x in enumerate((-14.0, -8.5, 8.0, 13.0)):  # the windows' and lamps' light away from the skylight
        K.bake_lamp(st, f"L_hall_{k}", "POINT", (st.x(MIDDLE + x), mid, FLOOR_U + 1.3), HALL_LAMP_W, (1.0, 0.98, 0.95), shadow_soft_size=0.6)
    for k in range(8):
        turn = math.pi * (k + 0.5) / 4
        K.bake_lamp(st, f"L_hall_ring_{k}", "POINT", (st.x(MIDDLE + 3.6 * math.cos(turn)), mid + 3.6 * math.sin(turn), CONE_TOP - 0.75), HALL_LAMP_W / 4, (1.0, 0.98, 0.93), shadow_soft_size=0.2)
    edge = [(c * r, s * r) for c, s, r, _ in around]
    for k, (l, sgn) in enumerate(((l0, -1), (l1, 1))):
        top = sorted((x for x, y in edge if abs(y - sgn * HALL_HALF) < 1e-6), reverse=True)
        on_roof(f"hall_wall_{k}", [(s0, l, FLOOR_U), (s1, l, FLOOR_U), *[(MIDDLE + x, l, cone(x, HALL_HALF)) for x in top]], look)
        _windows(st, M, f"hall_window_{k}", l, 1 if k == 0 else -1, s0, s1)
    for k, x in enumerate(HALL_S):
        top = sorted((y for q, y in edge if abs(q - x) < 1e-6), reverse=True)
        C.sheet(st, f"hall_end_{k}", [(MIDDLE + x, l0, FLOOR_U), (MIDDLE + x, l1, FLOOR_U), *[(MIDDLE + x, mid + y, roof(x, y)) for y in top]], look, M.hall_wall)


def _steel_side(st: K.Station, M, name: str, foot: float, d: int, line, run: float, l: tuple[float, float], inner: int) -> None:
    """[PHOTO] 2016 2 and 3: a side of the escalator, brushed steel 25 cm wide with a flat top and a round nose on a pale plinth, and
    the black handrail along the edge by the steps (inner: +1 or -1 across), over the nose and back in at its foot."""
    top, low, r = F.ESC_RAIL - 0.04, 0.22, (F.ESC_RAIL - 0.04 - 0.22) / 2
    F._band(st, f"{name}_body", foot, d, line, (0.0, F.ESC_LANDING, run), low, top, l, M.clad)
    turn = [math.pi / 2 + math.pi * j / 10 for j in range(11)]
    nose = [(foot + d * r * math.cos(t), PLAT + low + r + r * math.sin(t)) for t in turn]
    for f in K.cross_prism(st, f"{name}_nose", nose, l, M.clad).data.polygons:
        f.use_smooth = abs(f.normal.y) < 0.5
    K.box(st, f"{name}_plinth", tuple(sorted((foot - d * 0.24, foot))), l, (PLAT, PLAT + low + 0.03), M.steel, drop="z-")
    at = l[1] - 0.05 if inner > 0 else l[0] + 0.05
    hand = [(st.x(foot + d * (r + 0.02) * math.cos(t)), at, PLAT + low + r + (r + 0.02) * math.sin(t)) for t in turn[:0:-1]]
    hand += [(st.x(foot), at, PLAT + top + 0.02), (st.x(foot + d * F.ESC_LANDING), at, PLAT + top + 0.02), (st.x(foot + d * run), at, FLOOR_U + top + 0.02)]
    K.pipe(st, f"{name}_handrail", hand, 0.04, M.trim)


def _escalator_trim(st: K.Station, M, name: str, p: C.Plan, d: int, mid: float) -> None:
    """[PHOTO] 2016 2 and 3: wide steel sides, a yellow end to each step, a pale plate in the floor before the comb, and red tiles
    along the steel sides' foot. [YOUTUBE] OdRCbAlknHc t271 to t383: the tall end is a white wall with two white doors between
    upright strips of teal."""
    half = ESC_W / 2
    line = F._incline(p.foot, d, PLAT, F.ESC_SLOPE, F.ESC_LANDING)
    xs = (0.0, F.ESC_LANDING, p.top)
    run = F.ESC_LANDING + (FLOOR_U - PLAT) / F.ESC_SLOPE
    for k, (l0, l1, inner) in enumerate(((mid - half, mid - half + 0.25, 1), (mid + half - 0.25, mid + half, -1))):
        _steel_side(st, M, f"{name}_side_{k}", p.foot, d, line, run, (l0, l1), inner)
        l = l1 if inner > 0 else l0 - 0.03
        for j in range(int((run - F.ESC_LANDING) / F.ESC_STEP)):  # [PHOTO] a yellow end to each step
            x0 = F.ESC_LANDING + j * F.ESC_STEP
            u = line(x0) + F.ESC_STEP * F.ESC_SLOPE
            K.box(st, f"{name}_yellow_{k}_{j}", tuple(sorted((p.foot + d * (x0 - 0.008), p.foot + d * (x0 + 0.05)))), (l, l + 0.03), (u - 0.16, u + 0.007), M.nosing, drop="z- " + ("y-" if inner > 0 else "y+"))
    K.box(st, f"{name}_plate", tuple(sorted((p.foot - d * 1.45, p.foot - d * 0.6))), (mid - half - 0.05, mid + half + 0.05), (PLAT, PLAT + 0.006), M.steel, drop="z-")
    end = p.s(p.top) + d * F.STAIR_BACK
    out = lambda a, b: tuple(sorted((end + d * a, end + d * b)))  # noqa: E731
    K.box(st, f"{name}_end_wall", out(0.0, 0.012), (mid - half + 0.14, mid + half - 0.14), (PLAT, PLAT + 3.2), M.wall_white, (2.0, 2.0), drop="z-")
    for k, l in enumerate(((mid - half, mid - half + 0.14), (mid + half - 0.14, mid + half))):
        K.box(st, f"{name}_end_teal_{k}", out(0.0, 0.014), l, (PLAT, PLAT + 3.2), M.teal, (1.0, 1.0), drop="z-")
    Doors.door(st, M, f"{name}_end_door", (end + d * 0.012, mid, PLAT), d, M.wall_white, Doors.CABINET, across=True, wide=1.12, high=2.05)
    for k, l in enumerate((mid - half, mid + half)):  # red tiles outside, as far as the sides reach the floor
        o = tuple(sorted((l, l + (0.012 if k else -0.012))))
        K.box(st, f"{name}_side_tiles_{k}", tuple(sorted((p.foot + d * 1.2, end))), o, (PLAT, PLAT + 0.10), M.tiles_red, drop="z-")


def build(st: K.Station, M, mid: float, soffit: float, slab: float, void_top: float) -> None:
    """After the ceiling and the dark roof are modelled. slab: the ceiling over the louvres; void_top: that dark roof."""
    plans = escalators(soffit, slab)
    hole = (mid - ESC_HALF_HOLE, mid + ESC_HALF_HOLE)
    cuts = [well_box(mid, soffit, void_top)]
    for p in plans.values():
        cuts += [C.opening_box(p, hole), (p.span(p.open_at, p.top), hole, (void_top - 0.05, void_top + 0.05))]
    assert C.cut_openings(st, cuts), "the openings met no ceiling"
    _well(st, M, mid, soffit, slab)
    _stairs(st, M, mid)
    look = {**C.materials(), "wall": M.wall_white, "ceiling": M.wall_white, "rim": M.wall_white, "lamp": M.lamp}
    for d, p in plans.items():
        name = f"escalator_{'south' if d > 0 else 'north'}"
        C.rim(st, name, C.opening_box(p, hole), slab, M.wall_white)
        C._shaft(st, look, name, p, hole)
        C._guard(st, M, name, p, hole)
        F.escalator(st, M, name, p.foot, d, (mid - ESC_W / 2, mid + ESC_W / 2), FLOOR_U, side=M.clad, base=True, rails=False)  # [PHOTO] 2016 2 and 3: steel inside and out, no glass
        _escalator_trim(st, M, name, p, d, mid)
    _hall(st, M, mid, plans)


def self_check() -> None:
    soffit, slab = PLAT + 3.6, PLAT + 4.05
    assert abs(FLOOR_U - PLAT - 34 * F.RISER) < 1e-9 and LOW * F.RISER <= C.MAX_RISE
    for d in (1, -1):
        low, high = low_l(d, 0.0), high_l(d, 0.0)
        assert min(abs(low[0] - high[1]), abs(low[1] - high[0])) > FLIGHT_GAP - 1e-9, "the two flights meet"
        assert all(-WELL_W - 1e-9 <= v <= WELL_W + 1e-9 for v in (*low, *high))
        under_end = PLAT + (LOW - HIGH) * F.RISER  # the lower flight where it passes under the well's end
        assert soffit - under_end > C.HEADROOM, soffit - under_end
    for d, p in escalators(soffit, slab).items():
        assert p.foot == MIDDLE - d * ESC_FOOT and abs(p.s(p.top) - MIDDLE) > WELL_HALF + 2.0, "no way past the escalator's top"
        for k in range(41):  # headroom all the way up the shaft
            x = p.top * k / 40
            over = soffit if x < p.open_at else p.end_u + (x - p.open_at) * F.ESC_SLOPE if x < p.hall_at else 99.0
            assert over - p.line(x) > C.HEADROOM - 0.01, (d, x, over - p.line(x))
        assert HALL_S[0] < p.s(p.hall_at) - MIDDLE < HALL_S[1]
    for (x0, h0), (x1, h1) in zip(GROUND, GROUND[1:]):  # the roof stays under the street
        for x, h in ((x0, h0), ((x0 + x1) / 2, (h0 + h1) / 2), (x1, h1)):
            assert roof(x, 0.0) <= h - 0.3, (x, roof(x, 0.0), h)
    assert CONE_TOP + SKYLIGHT_UP < 10.6 - 0.3
    tops = [p.s(p.top) - MIDDLE for p in escalators(soffit, slab).values()]
    for x in (HALL_S[0], *tops):  # and over people's heads, ribs too, from the south wall to the top of the northern escalator
        assert roof(x, HALL_HALF) - RIB_DEEP - FLOOR_U > C.HEADROOM, (x, roof(x, HALL_HALF) - RIB_DEEP - FLOOR_U)
    square = [(MIDDLE + x, 0.0, u) for x, u in ((0.0, 9.0), (20.0, 9.0), (20.0, 8.0), (0.0, 8.0))]
    assert [len(p) for p in bent(square)] == [4, 4] and len(bent([(MIDDLE, 0.0, 9.0), (MIDDLE + 5, 0.0, 9.0), (MIDDLE, 1.0, 9.0)])) == 1
    print("north_berkeley_climbs: self-check passed")


def _well_posters(st: K.Station, M, name: str, s: float, l: tuple[float, float], u: tuple[float, float], d: int) -> None:
    """The drawn adverts in the well's case: cases of two posters (advert_atlas, the
    platform's set) side by side, read by somebody looking toward d along s, so the reader's right is toward -d * l."""
    import advert_atlas as A
    w, h, _, _ = A.NORTH_BERKELEY
    high = u[1] - u[0]
    n = max(1, round((l[1] - l[0]) / (high * w / h)))
    step = (l[1] - l[0]) / n
    for j in range(n):
        left = l[1] - j * step if d > 0 else l[0] + j * step
        K.picture(st, f"{name}_poster_{j}", (st.x(s), left, u[1]), (0.0, -d * step, 0.0), (0.0, 0.0, -high), M.ads, uv=A.uv(WELL_FIRST_CASE + j + n * (d > 0), A.NORTH_BERKELEY))


if __name__ == "__main__":
    self_check()

