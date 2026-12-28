"""West Oakland's canopies, the bays behind its platforms and the ways down to the street, for
blender/build_station_west_oakland.py. What stands at street level is in
blender/west_oakland_street.py.

Everything here is drawn once for a platform and is the same on both. x is the distance out from a
platform's edge, away from its track; Side.band() and Side.l() turn it into the kit's l.

Sources:
  [LIDAR] USGS 3DEP point cloud CA_AlamedaCo_2_2021 (public domain), in the station's frame, data/stations/
          climbs2_1215/lid_woak.npz: the roofs' outline and height, the lift towers, the roof over each
          outer stair (level at u -4.27 to s 19666.8, then up at 30 degrees to 3.82 at s 19680.5, level to 19690),
          and a few points off the stairs under it. The same points put the platform 1.05 over the rail, and the
          street 8.5 to 8.8 m under the platform, a check on the rail's height.
  [PHOTO] Commons "West Oakland BART station from parking lot, March 2018" and "from below, March 2018",
          "West Oakland station exterior 2", "Blue Line train arriving, 2025", "Platforms, December 2017"
          (data/stations/west_oakland/photos). Heights on the outer wall were read against the window sill and
          the street, places along it from the teal posts, whose spacing the lidar's roof fixes.
  [PLAN]  511 SF Bay's "Transit Stops" sheet for the station: per platform a stair on the west side, a lift,
          and on the east side an escalator with a stair outside it; the gates across the hall.
  [GUESS] not shown by any of them.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

try:  # the plain-Python self-check runs without Blender
    import bmesh
except ImportError:
    bmesh = None

import station_concourse as C
import station_down as D
import station_fittings as F
import station_kit as K

PLAT = 1.07
STREET = -7.32  # just over the drawn ground's highest point under the hall (station_ground.ground_under: -7.34)
SILL, FOOT = 2.17, -0.82  # [PHOTO] the outer wall's window sill and its lower edge, scaled between the sill and the street
IN, OUT = 6.5, 6.75  # [LIDAR][PHOTO] the outer wall's two faces: 0.4 m inside the roof's edge
ROOF, EAVE, SLATS = 4.95, 4.42, 4.55  # [LIDAR] roof top and the fascia's lower edge; the slatted ceiling [GUESS]
ENDS = (19616.2, 19703.3)  # [LIDAR] the roof's ends at the fascia's lower edge
FLARE = (19655.0, 19658.2, 19661.8, 19665.0)  # [LIDAR] the roof and wall swing out to the tower and back
POSTS = [19655.0 + 6.19 * k for k in range(-6, 8)]  # [PHOTO] one post stands where the flare begins
TOWER_X, TOWER_TOP = (7.6, 11.9), 5.55  # [LIDAR]
BOX = (19682.0, 19690.0)  # [LIDAR] the level landing at the head of the outer stairs: the points off the stairs' slope run out here
SHED = (7.15, 10.1)  # [LIDAR] the outer stairs' enclosure across
SHED_LOW, SHED_HIGH, SHED_KNEES = -4.27, 3.82, (19666.8, 19680.5)  # [LIDAR]
BASE = -5.56  # [PHOTO] the sill of the hall's tall glazing
WEST_TOP, WEST_X = 19637.2, (4.95, 6.45)  # [PHOTO] the inner stair's top step, from the slope on the outer wall
WEST_STEP = (0.1778, 0.3048)  # [GUESS] 7 in by 12 in: the photo's slope, about 0.52 with its landings
EAST_TOP, ESC_X, STAIR_X = BOX[0], (7.35, 8.7), (8.75, 9.85)  # [LIDAR] under the shed; [PLAN] the stair is the outer one
PIECE = 9.5  # no wall piece longer than this, so it bends with the track and splits into chunks


@dataclass(frozen=True)
class Side:
    """One platform: its track's l, its edge, and the way out from the track (-1 south, +1 north)."""
    track: float
    edge: float
    sgn: int
    tag: str

    def l(self, x: float) -> float:
        return self.edge + self.sgn * x

    def band(self, a: float, b: float) -> tuple[float, float]:
        return tuple(sorted((self.l(a), self.l(b))))


# ================================================================ small drawing helpers in (s, x, u)

def box(st, P: Side, name: str, s, x, u, mat, tile=(3.0, 3.0), **kw):
    return K.box(st, f"{P.tag}_{name}", s, P.band(*x), u, mat, tile, **kw)


def slab(st, P: Side, name: str, plan: list, u: tuple[float, float], mat, tile=(3.0, 3.0)):
    """A solid with an (s, x) outline, standing from u[0] to u[1]."""
    bm = bmesh.new()
    face = bm.faces.new([bm.verts.new((st.x(s), P.l(x), u[0])) for s, x in plan])
    geom = bmesh.ops.extrude_face_region(bm, geom=[face])["geom"]
    bmesh.ops.translate(bm, verts=[g for g in geom if isinstance(g, bmesh.types.BMVert)], vec=(0, 0, u[1] - u[0]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    K.uv_box(bm, tile)
    return K.mesh_object(st, f"{P.tag}_{name}", bm, [mat])


def face(st, P: Side, name: str, points: list, toward: tuple, mat, tile=(2.0, 2.0), crisp: bool = False):
    """One flat face through (s, x, u) points, facing the point `toward`."""
    place = lambda p: (p[0], P.l(p[1]), p[2])  # noqa: E731
    return C.sheet(st, f"{P.tag}_{name}", [place(p) for p in points], place(toward), mat, tile, crisp)


def pieces(a: tuple, b: tuple) -> list[tuple]:
    """A plan line cut into lengths of at most PIECE."""
    n = max(1, math.ceil(math.dist(a, b) / PIECE))
    at = lambda t: tuple(p + (q - p) * t for p, q in zip(a, b))  # noqa: E731
    return [(at(k / n), at((k + 1) / n)) for k in range(n)]


def wall(st, P: Side, name: str, a: tuple, b: tuple, u: tuple[float, float], outside, inside, thick: float = 0.25) -> None:
    """An upright wall along the plan line a to b, (s, x) points on its outer face; its thickness goes toward the track."""
    run = math.dist(a, b)
    ns, nx = (b[1] - a[1]) / run, -(b[0] - a[0]) / run  # square to the line, toward the track when b is farther on
    for k, (p, q) in enumerate(pieces(a, b)):
        for tag, t0, t1, mat in (("out", 0.0, thick / 2, outside), ("in", thick / 2, thick, inside)):
            off = lambda r, t: (r[0] + ns * t, r[1] + nx * t)  # noqa: E731
            slab(st, P, f"{name}_{tag}_{k}", [off(p, t0), off(q, t0), off(q, t1), off(p, t1)], u, mat)


def glazing(st, M, P: Side, name: str, a: tuple, b: tuple, lo, hi, panes: int) -> None:
    """Panes between the plan points a and b, from lo(s) up to hi(s), with a teal bar at every joint and along
    both edges. lo and hi may be numbers. [PHOTO] the panes are about 1.2 m wide."""
    low, high = (f if callable(f) else (lambda s, v=f: v) for f in (lo, hi))
    at = [tuple(p + (q - p) * k / panes for p, q in zip(a, b)) for k in range(panes + 1)]
    for k, (p, q) in enumerate(zip(at, at[1:])):
        ring = [(*p, low(p[0])), (*q, low(q[0])), (*q, high(q[0])), (*p, high(p[0]))]
        face(st, P, f"{name}_pane_{k}", ring, (p[0], p[1] + 9.0, low(p[0])), M.glass, crisp=True)
    for k, (s, x) in enumerate(at):
        box(st, P, f"{name}_bar_{k}", (s - 0.03, s + 0.03), (x - 0.04, x + 0.04), (low(s), high(s)), M.mullion, drop="z- z+")
    for tag, f in (("lo", low), ("hi", high)):
        K.pipe(st, f"{P.tag}_{name}_{tag}", [(st.x(s), P.l(x), f(s)) for s, x in at], 0.045, M.mullion)


# ================================================================ the canopy

def _outline(out: float, end: float, flare: float) -> list[tuple[float, float]]:
    """The roof's plan, (s, x) round from its low front corner: `out` the back's x, `end` how far the ends are
    drawn in, `flare` the x of the swing round the tower."""
    f0, f1, f2, f3 = FLARE
    return [(ENDS[0] + end, out), (f0 + end / 3, out), (f1 + end / 3, flare), (f2 - end / 3, flare), (f3 - end / 3, out), (ENDS[1] - end, out)]


def _outward(a: tuple, b: tuple, middle: tuple) -> tuple[float, float]:
    """A point well outside the roof's edge a to b, square to it."""
    (s, x), run = tuple((p + q) / 2 for p, q in zip(a, b)), math.dist(a, b)
    ns, nx = (b[1] - a[1]) / run, -(b[0] - a[0]) / run
    out = 1 if ns * (s - middle[0]) + nx * (x - middle[1]) > 0 else -1
    return s + 30 * out * ns, x + 30 * out * nx


def canopy(st, M, P: Side) -> None:
    """The flat roof with its sloping teal fascia, the slatted ceiling and the beams under it."""
    low = [(ENDS[0], -0.65), *_outline(7.3, 0.0, 9.9), (ENDS[1], -0.65)]
    top = [(ENDS[0] + 0.6, 0.0), *_outline(6.8, 0.6, 9.4), (ENDS[1] - 0.6, 0.0)]
    middle = (sum(ENDS) / 2, 3.2)
    n = len(low)
    for k in range(n):
        j = (k + 1) % n
        away = _outward(low[k], low[j], middle)
        parts = max(1, math.ceil(math.dist(low[k], low[j]) / PIECE))
        at = lambda ring, t: tuple(p + (q - p) * t for p, q in zip(ring[k], ring[j]))  # noqa: E731,B023
        for m in range(parts):
            t0, t1 = m / parts, (m + 1) / parts
            b0, b1, c0, c1 = at(low, t0), at(low, t1), at(top, t0), at(top, t1)
            face(st, P, f"fascia_{k}_{m}", [(*b0, EAVE), (*b1, EAVE), (*c1, ROOF), (*c0, ROOF)], (*away, 9.0), M.fascia_paint)
            face(st, P, f"fascia_back_{k}_{m}", [(*b0, EAVE), (*b1, EAVE), (*b1, SLATS), (*b0, SLATS)], (*middle, 4.5), M.beam)
    a, b = top[0][0], top[-1][0]
    for tag, (x0, x1), u, mat, up in (("roof", (0.0, 6.8), ROOF, M.roof, 9.0), ("slats", (-0.63, 7.28), SLATS, M.ceiling, 0.0)):
        K.sweep(st, f"{P.tag}_{tag}", [(P.l(x0), u), (P.l(x1), u)], a if up else ENDS[0], b if up else ENDS[1], mat, (P.l(3.0), up), tile=(1.8, 2.0) if up else (1.0, 1.0))
        ring = [(s, x) for s, x in _outline(x1, 0.0, 9.4 if up else 9.88)[1:5]]
        face(st, P, f"{tag}_flare", [(*p, u) for p in ring], (ring[0][0], 5.0, up * 2 - 4.0), mat)
    seams(st, M, P)
    beam = box(st, P, "beam", (ENDS[0] + 1.5, ENDS[0] + 1.7), (-0.6, 6.6), (SLATS - 0.28, SLATS), M.beam, drop="z+")
    K.array(beam, 28, 3.095)  # [PHOTO] one at each post and one between


def seams(st, M, P: Side) -> None:
    """[PHOTO] the standing seams of the fascia, one about every 1.24 m, front and back."""
    for tag, (x0, x1), spans in (("front", (-0.65, 0.0), [ENDS]), ("back", (7.3, 6.8), [(ENDS[0], FLARE[0]), (FLARE[3], ENDS[1])])):
        for j, (a, b) in enumerate(spans):
            first, out = a + 0.9, -0.03 if tag == "front" else 0.03
            outline = [(P.l(x0 + out), EAVE), (P.l(x1 + out), ROOF + 0.02), (P.l(x1), ROOF + 0.02), (P.l(x0), EAVE)]
            K.array(K.prism(st, f"{P.tag}_seam_{tag}_{j}", outline, (first, first + 0.03), M.pole, drop_top=False), int((b - a - 1.5) / 1.238) + 1, 1.238)


# ================================================================ the bay behind the platform

def bay(st, M, P: Side, back: float) -> None:
    """The floor between the platform's back line and the outer wall, that wall with its windows and posts,
    and the swing round the lift tower. back: x of the platform slab's back face."""
    a, b = ENDS[0] + 0.3, ENDS[1] - 0.3
    f0, f1, f2, f3 = FLARE
    K.sweep(st, f"{P.tag}_bay_floor", [(P.l(back), PLAT), (P.l(IN), PLAT)], a, b, M.brick, (P.l(5.0), 4.0), tile=(1.2, 1.2))
    K.sweep(st, f"{P.tag}_bay_soffit", [(P.l(back), FOOT), (P.l(OUT), FOOT)], a, b, M.column, (P.l(5.0), -5.0), tile=(3.0, 3.0))
    ring = [(f0, IN), (f1, 9.0), (f1, TOWER_X[0]), (f2, TOWER_X[0]), (f2, 9.0), (f3, IN)]
    slab(st, P, "flare_slab", ring, (FOOT, PLAT - 0.005), M.column)
    face(st, P, "flare_floor", [(*p, PLAT) for p in ring], (f0, 5.0, 9.0), M.brick, (1.2, 1.2))
    runs = [((a, OUT), (f0, OUT)), ((f0, OUT), (f1, 9.2)), ((f2, 9.2), (f3, OUT)), ((f3, OUT), (BOX[0] + 0.1, OUT)), ((BOX[1] - 0.1, OUT), (b, OUT))]
    for k, (p, q) in enumerate(runs):
        wall(st, P, f"bay_wall_{k}", p, q, (FOOT, SILL), M.flute, M.column)
        inner = lambda r: (r[0], r[1] - 0.13)  # noqa: E731
        glazing(st, M, P, f"bay_glass_{k}", inner(p), inner(q), SILL, SLATS, max(1, round(math.dist(p, q) / 1.238)))
    for end, s in (("in", a), ("out", b)):  # [PHOTO] the ends stay open above a low wall
        box(st, P, f"bay_end_{end}", (s - 0.12, s + 0.12), (back, OUT), (FOOT, SILL), M.flute)
    for k, s in enumerate(POSTS):
        if BOX[0] < s < BOX[1] or FLARE[0] + 1.0 < s < FLARE[3]:
            continue
        box(st, P, f"bay_post_{k}", (s - 0.09, s + 0.09), (OUT + 0.02, OUT + 0.20), (SILL - 1.2, EAVE + 0.3), M.pole, drop="z+")
        box(st, P, f"bay_bracket_{k}", (s - 0.17, s + 0.17), (OUT, OUT + 0.25), (SILL - 1.25, SILL - 0.85), M.cabinet)


def tower(st, M, P: Side) -> None:
    """[LIDAR][PHOTO] the lift's plain concrete shaft, its corners cut off on the street side."""
    f1, f2 = FLARE[1], FLARE[2]
    x0, x1 = TOWER_X
    ring = [(f1, x0), (f1, x1 - 1.0), (f1 + 0.9, x1), (f2 - 0.9, x1), (f2, x1 - 1.0), (f2, x0)]
    slab(st, P, "tower", ring, (STREET - 0.6, TOWER_TOP), M.column)
    mid = (f1 + f2) / 2
    for tag, u in (("up", PLAT), ("street", STREET)):  # [GUESS] doors toward the platform on both levels
        box(st, P, f"lift_frame_{tag}", (mid - 0.70, mid + 0.70), (x0 - 0.05, x0), (u, u + 2.30), M.mullion, drop="z-")
        box(st, P, f"lift_door_{tag}", (mid - 0.55, mid + 0.55), (x0 - 0.07, x0 - 0.04), (u, u + 2.13), M.cabinet, drop="z-")
        box(st, P, f"lift_gap_{tag}", (mid - 0.01, mid + 0.01), (x0 - 0.075, x0 - 0.06), (u, u + 2.13), M.trim, drop="z-")
        box(st, P, f"lift_call_{tag}", (mid + 0.85, mid + 1.0), (x0 - 0.03, x0), (u + 0.95, u + 1.25), M.handrail)


# ================================================================ the inner stair, down from the bay

def west_line(s: float) -> float:
    """Height of the inner stair's slope at s, its landing spread along it."""
    return PLAT - (s - WEST_TOP) * (PLAT - STREET) / (west_foot() - WEST_TOP)


def west_count() -> int:
    return round((PLAT - STREET) / WEST_STEP[0])


def west_foot() -> float:
    count = west_count()
    return WEST_TOP + count * WEST_STEP[1] + (len(C.flight_plan(count, WEST_STEP[0])) - 1) * C.LANDING


def west_hole() -> tuple[float, float]:
    """The opening in the bay's floor: until a head clears the floor's underside."""
    slope = (PLAT - STREET) / (west_foot() - WEST_TOP)
    return WEST_TOP, WEST_TOP + (PLAT - FOOT + C.HEADROOM) / slope + 0.2


def west_box(P: Side) -> C.Box:
    """What to take out of the bay's floor and soffit, for station_concourse.cut_openings."""
    return west_hole(), P.band(WEST_X[0], IN), (FOOT - 0.1, PLAT + 0.05)  # out to the wall, or a strip of brick floor stays


def _cross(line, level: float) -> float:
    """The s where a falling straight line reaches a level."""
    a, b = line(19640.0), line(19650.0)
    return 19640.0 + 10.0 * (level - a) / (b - a)


def west_stair(st, M, H, P: Side) -> None:
    """The stair, its guard, and the sloping band it makes on the outer wall under the windows."""
    count, l = west_count(), P.band(*WEST_X)
    C.flights(st, M, f"{P.tag}_west", west_foot(), -1, l, STREET, count, step=((PLAT - STREET) / count, WEST_STEP[1]), cheek=M.column)
    D.shaft(st, f"{P.tag}_west", west_hole(), l, FOOT, M.column)
    D.guard(st, M, f"{P.tag}_west_guard", west_hole(), l, -1, M.column, skip=("l0" if P.sgn < 0 else "l1",))
    under, over = (lambda s: west_line(s) - 1.25), (lambda s: west_line(s) + 1.0)  # [PHOTO] the band's two edges
    stop = STREET + 2.4  # [PHOTO] where a head no longer fits, the space under the slope is walled off
    a, b, c, d = _cross(under, FOOT), _cross(over, FOOT), _cross(under, stop), _cross(over, BASE)
    band = [(a, FOOT), (b, FOOT), (d, BASE), (FLARE[0], BASE), (FLARE[0], STREET - 0.6), (c, STREET - 0.6), (c, stop)]
    K.cross_prism(st, f"{P.tag}_west_band", band, P.band(IN, OUT), M.flute, (3.0, 3.0))
    inner = [(a, FOOT), (b, FOOT), (west_foot(), over(west_foot())), (west_foot(), STREET), (c, STREET), (c, stop)]
    K.cross_prism(st, f"{P.tag}_west_cheek", inner, P.band(WEST_X[0] - 0.14, WEST_X[0]), M.column, (3.0, 3.0))
    box(st, P, "west_back", (c, c + 0.12), (WEST_X[0], IN), (STREET, stop), M.column, drop="z- z+")
    # [PHOTO] the hall's tall windows, from the slope to the tower, swinging out with the wall over them
    first = b + 1.2
    glazing(st, M, P, "hall_glass", (first, OUT - 0.2), (FLARE[0], OUT - 0.2), lambda s: max(BASE, over(s)), FOOT, 9)
    glazing(st, M, P, "hall_glass_flare", (FLARE[0], OUT - 0.2), (FLARE[1], 9.0), BASE, FOOT, 4)
    wall(st, P, "hall_base_flare", (FLARE[0], OUT), (FLARE[1], 9.2), (STREET - 0.6, BASE), M.flute, M.column)


# ================================================================ the outer stair and escalator

def shed_nose(s: float) -> float:
    """Height of the outer stairs' slope at s."""
    return PLAT - F.ESC_SLOPE * (EAST_TOP - s)


def shed_roof(s: float) -> float:
    low, high = SHED_KNEES
    return SHED_LOW + (SHED_HIGH - SHED_LOW) * min(1.0, max(0.0, (s - low) / (high - low)))


def east_ways(st, M, H, P: Side) -> None:
    """The escalator and the stair outside it, from the landing down to the hall."""
    way = D.Way("escalator", EAST_TOP, -1, P.band(*ESC_X))
    F.escalator(st, M, f"{P.tag}_esc", D.foot(way, STREET), 1, way.l, PLAT, u0=STREET, glass=False)
    D._escalator_head(st, M, H, f"{P.tag}_esc", way, STREET)
    count = C.risers(PLAT - STREET)
    foot = EAST_TOP - C.flights_run(count)
    C.flights(st, M, f"{P.tag}_east", foot, 1, P.band(*STAIR_X), STREET, count, step=((PLAT - STREET) / count, F.TREAD), cheek=M.column)


def shed(st, M, P: Side) -> None:
    """[LIDAR][PHOTO] the enclosure round them: concrete bands at the slope, a strip of glass over each, the
    light roof panel, and the level landing that opens into the bay."""
    x0, x1 = SHED
    a, b = BOX
    foot = FLARE[2] + 0.1
    over, stop = (lambda s: shed_nose(s) + 1.0), STREET + 2.4
    s_at = lambda off, level: EAST_TOP - (PLAT + off - level) / F.ESC_SLOPE  # noqa: E731
    upper = [(a, SILL), (a, FOOT), (s_at(-1.2, FOOT), FOOT), (s_at(-1.2, stop), stop), (s_at(-1.2, stop), STREET - 0.6)]
    knee = (s_at(1.0, BASE), BASE)
    outer = [*upper, (foot, STREET - 0.6), (foot, BASE), knee]
    door = FLARE[3] + 0.3  # the inner band stops here: the way into the hall is round the tower's inner side
    inner = [*upper, (door, STREET - 0.6), (door, BASE), knee]
    K.cross_prism(st, f"{P.tag}_shed_out", outer, P.band(x1 - 0.2, x1), M.flute, (3.0, 3.0))
    K.cross_prism(st, f"{P.tag}_shed_in", inner, P.band(x0, x0 + 0.15), M.flute, (3.0, 3.0))
    low = lambda s: max(BASE, over(s))  # noqa: E731
    glazing(st, M, P, "shed_glass_out", (foot, x1 - 0.1), (a, x1 - 0.1), low, lambda s: shed_roof(s) - 0.25, 14)
    glazing(st, M, P, "shed_glass_in", (door, x0 + 0.07), (a, x0 + 0.07), low, lambda s: shed_roof(s) - 0.25, 11)
    c = s_at(-1.2, stop)
    box(st, P, "shed_back", (c - 0.12, c), (x0, x1 - 0.2), (STREET - 0.3, stop), M.column, drop="z- z+")
    face(st, P, "shed_soffit", [(c, x0, stop), (c, x1, stop), (s_at(-1.2, FOOT), x1, FOOT), (s_at(-1.2, FOOT), x0, FOOT)], (c + 6.0, 8.0, -9.0), M.column)
    _shed_roof(st, M, P, foot)
    _landing(st, M, P)
    _shed_posts(st, M, P, x1)


def _shed_roof(st, M, P: Side, foot: float) -> None:
    b = BOX[1] + 0.2
    top = [(foot, SHED_LOW), (SHED_KNEES[0], SHED_LOW), (SHED_KNEES[1], SHED_HIGH), (b, SHED_HIGH)]
    ring = lambda t: [*top, *((s, u - t) for s, u in reversed(top))]  # noqa: E731
    K.cross_prism(st, f"{P.tag}_shed_roof", ring(0.22), P.band(SHED[0] - 0.02, SHED[1] + 0.08), M.coping, (3.0, 3.0))
    for tag, x in (("out", SHED[1] + 0.08), ("in", SHED[0] - 0.07)):
        K.cross_prism(st, f"{P.tag}_shed_trim_{tag}", ring(0.34), P.band(x, x + 0.05), M.fascia_paint, (3.0, 3.0))
    box(st, P, "shed_trim_end", (b, b + 0.05), (SHED[0], SHED[1] + 0.13), (SHED_HIGH - 0.34, SHED_HIGH), M.fascia_paint)


def _landing(st, M, P: Side) -> None:
    (a, b), x1 = BOX, SHED[1]
    box(st, P, "landing", (a, b), (OUT - 0.02, x1), (FOOT, PLAT - 0.005), M.column)
    face(st, P, "landing_floor", [(a, IN, PLAT), (b, IN, PLAT), (b, x1, PLAT), (a, x1, PLAT)], (a, 8.0, 9.0), M.brick, (1.2, 1.2))
    wall(st, P, "landing_wall", (a, x1), (b, x1), (FOOT - 0.01, SILL), M.flute, M.column)
    box(st, P, "landing_end", (b - 0.25, b), (OUT, x1 - 0.01), (FOOT - 0.01, SILL), M.flute)
    glazing(st, M, P, "landing_glass", (a, x1 - 0.1), (b - 0.1, x1 - 0.1), SILL, SHED_HIGH - 0.25, 9)
    glazing(st, M, P, "landing_glass_end", (b - 0.1, OUT + 0.2), (b - 0.1, x1 - 0.1), SILL, SHED_HIGH - 0.25, 3)
    box(st, P, "landing_lamp", (a + 1.0, b - 1.0), (8.5, 8.75), (SHED_HIGH - 0.30, SHED_HIGH - 0.23), M.lamp, crisp=True)
    rail = [(st.x(EAST_TOP + 0.1), P.l(x), PLAT + u) for x, u in ((ESC_X[0], 0.95), (SHED[0] + 0.15, 0.95))]
    K.pipe(st, f"{P.tag}_landing_rail", rail, 0.025, M.handrail)


def _shed_posts(st, M, P: Side, x1: float) -> None:
    """[PHOTO] teal posts down the outside of the glass, as on the bay's wall."""
    for k, s in enumerate((19667.8, 19671.5, 19675.2, 19678.9, 19682.7, 19686.3, BOX[1] - 0.1)):
        sill = min(SILL, shed_nose(s) + 1.0)
        box(st, P, f"shed_post_{k}", (s - 0.06, s + 0.06), (x1 + 0.01, x1 + 0.13), (sill - 0.8, shed_roof(s) - 0.1), M.pole)


def self_check() -> None:
    """Plain numbers: the ways fit the roof, the bay and the hall."""
    assert 19652.0 < west_foot() < FLARE[0], west_foot()
    assert west_hole()[1] < FLARE[0] - 1.0, "room is left to walk past the opening to the lift"
    for s in (19666.0, 19670.0, 19675.0, EAST_TOP):
        assert shed_roof(s) - 0.35 - max(STREET, shed_nose(s)) > C.HEADROOM, s
    assert FLARE[2] < EAST_TOP - F.ESC_LANDING - (PLAT - STREET) / F.ESC_SLOPE, "the escalator's foot is past the tower"
    assert ENDS[0] < POSTS[0] and POSTS[-1] < ENDS[1]
