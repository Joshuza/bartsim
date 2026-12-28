"""The ways up at Downtown Berkeley: the rounded openings in the platform's ceiling, the stairs and the
escalator through them, and the lit concourse seen above (build_station_downtown_berkeley.py).

Sources:
  [PLAN]    BART, "Downtown Berkeley Station Modernization Plan" boards, September 2016, page 2, a drawn plan of the
            concourse (https://www.bart.gov/sites/default/files/docs/DTBerkeley_Boards_FINAL%20%28Medium%29.pdf). At 300 dpi
            its columns stand 60.9 px apart. Positions along it are `px` below. Its scale comes from two places it has in
            common with the platform: the north stair's foot [CABCAM] and the first stair's foot, about 24 m from the
            south wall [VISIT]. That makes 10.96 px a metre, and puts Allston Way within 2 m of where the street map has it.
  [VISIT]   17 photos taken on a visit, not published (downtown_berkeley_fittings.py): the first
            stair is open, the concourse's grey arches with black edges, its white wall panels and brown railings.
  [MAP]     BART's station map (https://www.bart.gov/sites/default/files/documents/station/downtown-berkeley-station-map.pdf):
            which climbs there are, the way each rises, and the elevator at the Addison Street (north) end. The
            southern paid area was closed in 2017; people use its stair again [VISIT].
  [PHOTO]   Commons, data/stations/red_survey/downtown_berkeley/photos. "Richmond-bound train ... November 2025": 10
            steps, a landing, 10 steps; with the camera 1.66 m over the floor the coffers' beams are 3.1 m over it and the
            stair is 1.9 m wide. "Stairs ... June 2019" and "Platform ... June 2019": the openings' round ends, the pale
            concrete band with dark balusters on it, the concourse's cream vault of slats with ribs and lamp panels.
  [SRC]     station_fittings.py, station_concourse.py: steps, escalator slope, landing length, guard height.
  [GUESS]   the concourse's width and height, and what stands in it: only its ceiling shows from the platform.

Self-check, no Blender needed: python3 blender/downtown_berkeley_climbs.py
"""
from __future__ import annotations

import math
from typing import NamedTuple

import station_concourse as C
import station_doors as W
import station_fittings as F
import station_kit as K
from north_berkeley_climbs import balusters

try:
    import bmesh
except ImportError:  # the layout and its check also run in system Python
    bmesh = None

PLAT = 1.07  # [SRC]
PLAN_S0, PX_M = 29863.82, 10.96  # [PLAN] s at px 0 and the plan's scale, set by the feet of the north and the south stair
HALF_RISERS = 10  # [PHOTO] risers on each side of the landing
FLOOR_U = PLAT + 2 * HALF_RISERS * F.RISER  # the concourse floor, 3.56 m over the platform
CEILING = PLAT + 3.1  # [PHOTO] the underside of the coffers' beams
HALF = 2.5  # [PLAN] half an opening's width, and the radius of its round end
BAND = 0.25  # [PHOTO] thickness of the concrete band round an opening
STAIR_W, ESC_W = 1.9, 1.3  # [PHOTO], [GUESS]
BRICK_TILE = (1.88, 1.008)  # metres one picture of the brick covers, as on the station's walls
STAIR_RUN = 2 * HALF_RISERS * F.TREAD + C.LANDING
ESC_RUN = F.ESC_LANDING + (FLOOR_U - PLAT) / F.ESC_SLOPE
HALL_HALF = 7.5  # [PLAN] from the middle to the columns
SPRING, CROWN = FLOOR_U + 2.7, FLOOR_U + 3.9  # [GUESS] the concourse vault
RIB_EVERY, RIB_W = 5.56, 0.9  # [PLAN] the column spacing; [VISIT]
PANEL_LONG, PANEL_DEEP, PLINTH = 1.5, 0.8, 0.35  # [VISIT] the white piers the arches stand on, and the stone under them
ARC = 10  # pieces in a round end


class Opening(NamedTuple):
    """One opening in the ceiling. round_end: +1 where its high-s end is the round one, -1 for the low-s end."""
    px: tuple[float, float]
    round_end: int
    kind: str | None  # stair, escalator, or None where it only lets light down

    @property
    def s(self) -> tuple[float, float]:
        return PLAN_S0 + self.px[0] / PX_M, PLAN_S0 + self.px[1] / PX_M

    @property
    def d(self) -> int:
        """The way its climb rises: away from the round end, up to the straight one."""
        return -self.round_end

    @property
    def top(self) -> float:
        return self.s[0] if self.round_end > 0 else self.s[1]

    @property
    def foot(self) -> float:
        return self.top - self.d * (ESC_RUN if self.kind == "escalator" else STAIR_RUN)


OPENINGS = (  # [PLAN], [MAP], from the south
    Opening((184, 267), -1, "stair"), Opening((441, 512), 1, None),
    Opening((670, 756), -1, None), Opening((848, 928), 1, "stair"),
    Opening((1059, 1140), -1, "stair"), Opening((1215, 1319), 1, "escalator"),
    Opening((1464, 1549), -1, None), Opening((1718, 1801), 1, "stair"))
CLIMBS = tuple(o for o in OPENINGS if o.kind)
ELEVATOR = (PLAN_S0 + 2026 / PX_M, PLAN_S0 + 2054 / PX_M)  # [PLAN]


def outline(o: Opening, mid: float, grow: float = 0.0) -> list[tuple[float, float]]:
    """(s, l) round an opening: from one corner of its straight end, round the other end, to the other corner."""
    r, e = HALF + grow, o.round_end
    straight, centre = (o.s[0] - grow, o.s[1] - HALF) if e > 0 else (o.s[1] + grow, o.s[0] + HALF)
    arc = [(centre + e * r * math.sin(math.pi * k / ARC), mid - r * math.cos(math.pi * k / ARC)) for k in range(ARC + 1)]
    return [(straight, mid - r), *arc, (straight, mid + r)]


def boxes(mid: float, deep: float) -> list[C.Box]:
    """What to take out of the ceiling. deep: from the beams' underside to the top of the coffers."""
    return [(o.s, (mid - HALF, mid + HALF), (CEILING - 0.02, CEILING + deep + 0.2)) for o in OPENINGS]


def flights(o: Opening) -> list[tuple[float, float, float]]:
    """(foot, u at the foot, u at the top) of a stair's two flights."""
    step, half = HALF_RISERS * F.TREAD + C.LANDING, HALF_RISERS * F.RISER
    return [(o.foot, PLAT, PLAT + half), (o.foot + o.d * step, PLAT + half, FLOOR_U)]


# ================================================================ Blender

def _faces(st: K.Station, name: str, quads: list, mat) -> None:
    """One mesh from flat faces, each given as its (s, l, u) corners and a point it faces."""
    bm = bmesh.new()
    for points, toward in quads:
        face = bm.faces.new([bm.verts.new((st.x(s), l, u)) for s, l, u in points])
        face.normal_update()
        to = [t - c for t, c in zip((st.x(toward[0]), *toward[1:]), face.calc_center_median())]
        if sum(a * b for a, b in zip(face.normal, to)) < 0:
            face.normal_flip()
    K.uv_box(bm, (2.0, 2.0))
    K.mesh_object(st, name, bm, [mat])


def _band(st: K.Station, M, name: str, o: Opening, mid: float, deep: float) -> None:
    """[PHOTO] the concrete band round an opening, and the corners of the square cut that its round end leaves."""
    inner, outer = outline(o, mid), outline(o, mid, BAND)
    low, top = CEILING - 0.12, FLOOR_U + 0.12
    centre = (sum(o.s) / 2, mid)
    inside, under = (*centre, (low + top) / 2), (*centre, -50.0)
    quads = []
    n = len(inner)
    for k in range(n):  # the last one closes the straight end
        (a, b), (c, d) = (inner[k], inner[(k + 1) % n]), (outer[k], outer[(k + 1) % n])
        away = (2 * c[0] - centre[0] + (c[0] - centre[0]) * 9, c[1] + (c[1] - mid) * 9, low)
        quads += [([(*a, low), (*b, low), (*b, top), (*a, top)], inside),
                  ([(*a, low), (*b, low), (*d, low), (*c, low)], under),
                  ([(*c, low), (*d, low), (*d, CEILING + deep), (*c, CEILING + deep)], away)]
    end = o.s[1] if o.round_end > 0 else o.s[0]
    bend = end - o.round_end * HALF  # where the sides start to turn; from here on the cut is wider than the band
    edges = [((end, mid - HALF), (end, mid + HALF)), ((bend, mid - HALF), (end, mid - HALF)), ((bend, mid + HALF), (end, mid + HALF))]
    quads += [([(*a, CEILING), (*b, CEILING), (*b, CEILING + deep), (*a, CEILING + deep)],
               ((a[0] + b[0]) / 2 * 2 - centre[0], a[1] + b[1] - mid, CEILING)) for a, b in edges]
    for half in (inner[1:ARC // 2 + 2], inner[ARC // 2 + 1:-1]):
        corner = (end, mid - HALF if half[0][1] < mid - 0.1 or half[-1][1] < mid - 0.1 else mid + HALF)
        quads += [([(*corner, CEILING + 0.01), (*a, CEILING + 0.01), (*b, CEILING + 0.01)], under) for a, b in zip(half, half[1:])
                  if math.dist(corner, a) > 1e-3 and math.dist(corner, b) > 1e-3]
    _faces(st, f"{name}_band", quads, M.band)


def _rail(st: K.Station, M, name: str, o: Opening, mid: float) -> None:
    """[PHOTO] dark balusters under a flat rail, on the band; open where a climb comes up, glass beside it."""
    path = outline(o, mid, BAND / 2)
    if o.kind is None:
        path = [*path, path[0]]
    balusters(st, M.bronze, name, [(s, l, FLOOR_U) for s, l in path], C.GUARD)
    if o.kind is None:
        return
    half = (ESC_W if o.kind == "escalator" else STAIR_W) / 2
    for k, l in enumerate(((mid - HALF, mid - half), (mid + half, mid + HALF))):
        C.sheet(st, f"{name}_glass_{k}", [(o.top, l[0], FLOOR_U), (o.top, l[1], FLOOR_U), (o.top, l[1], FLOOR_U + C.GUARD), (o.top, l[0], FLOOR_U + C.GUARD)],
                (o.foot, mid, FLOOR_U), M.glass, crisp=True)


def _climb(st: K.Station, M, name: str, o: Opening, mid: float) -> None:
    if o.kind == "escalator":
        F.escalator(st, M, name, o.foot, o.d, (mid - ESC_W / 2, mid + ESC_W / 2), FLOOR_U)
        return
    l, look = (mid - STAIR_W / 2, mid + STAIR_W / 2), dict(cheek=M.brick, base=True, rail=M.bronze, tile=BRICK_TILE)  # one tile, so the courses meet the landing's
    (foot, u0, u1), (foot2, v0, v1) = flights(o)
    end = F.stair(st, M, f"{name}_low", foot, o.d, l, u1 - 1e-4, u0=u0, **look)
    K.box(st, f"{name}_landing", tuple(sorted((end, foot2))), l, (PLAT, u1), M.brick, BRICK_TILE, drop="z- z+")
    K.box(st, f"{name}_landing_top", tuple(sorted((end, foot2))), l, (u1 - 0.05, u1), M.stair)
    for k, ll in enumerate((l[0] + 0.05, l[1] - 0.05)):
        K.pipe(st, f"{name}_landing_rail_{k}", [(st.x(end), ll, u1 + F.STAIR_RAIL), (st.x(foot2), ll, u1 + F.STAIR_RAIL)], 0.024, M.bronze)
    F.stair(st, M, f"{name}_high", foot2, o.d, l, v1 - 1e-4, u0=v0, **look)
    for k, side in enumerate(l):  # [VISIT] an orange steel door in the tall part of the stair's brick side
        x, out = o.top - o.d * 1.1, -1 if k == 0 else 1
        W.door(st, M, f"{name}_door_{k}", (x, side, PLAT), out, M.patch, W.STAFF)
    K.box(st, f"{name}_under", tuple(sorted((foot2, o.top + o.d * F.STAIR_BACK))), l, (PLAT, v0), M.brick, BRICK_TILE, drop="z- z+")


def _hall(st: K.Station, M, mid: float, s: tuple[float, float]) -> None:
    """[PHOTO] the concourse: plain walls, and a low vault of cream slats with ribs and lamp panels between them."""
    arch = lambda r, up: [(mid + r * t, SPRING + (CROWN - SPRING) * (1 - t * t) + up) for t in (k / 6 - 1.0 for k in range(13))]  # noqa: E731
    look = (mid, FLOOR_U + 1.5)
    K.sweep(st, "hall_vault", arch(HALL_HALF, 0.0), *s, M.slats, look, tile=(1.0, 1.0))
    bays = int((s[1] - s[0] - 1.0) / RIB_EVERY)
    for k, l in enumerate((mid - HALL_HALF, mid + HALL_HALF)):
        K.sweep(st, f"hall_wall_{k}", [(l, FLOOR_U), (l, SPRING)], *s, M.arch, look, tile=(3.0, 3.0))
        panels(st, M, f"hall_panel_{k}", s[0] + 0.3 + RIB_W / 2, l, 1 if k == 0 else -1, bays)
    K.sweep(st, "hall_floor_r", [(mid - HALL_HALF, FLOOR_U), (mid - HALF - BAND, FLOOR_U)], *s, M.floor, look, tile=(2.0, 2.0))
    K.sweep(st, "hall_floor_l", [(mid + HALF + BAND, FLOOR_U), (mid + HALL_HALF, FLOOR_U)], *s, M.floor, look, tile=(2.0, 2.0))
    ends = [s[0], *[v for o in OPENINGS for v in o.s], s[1]]
    for k, (a, b) in enumerate(zip(ends[::2], ends[1::2])):  # between the openings
        C.sheet(st, f"hall_floor_{k}", [(a, mid - HALF - BAND, FLOOR_U), (b, mid - HALF - BAND, FLOOR_U), (b, mid + HALF + BAND, FLOOR_U), (a, mid + HALF + BAND, FLOOR_U)],
                (a, mid, 99.0), M.floor)
    for k, x in enumerate(s):
        C.sheet(st, f"hall_end_{k}", [(x, mid - HALL_HALF, FLOOR_U), (x, mid + HALL_HALF, FLOOR_U), *[(x, l, u) for l, u in arch(HALL_HALF, 0.0)[::-1]]], (sum(s) / 2, *look), M.hall)
    face, back = arch(HALL_HALF, -0.34), arch(HALL_HALF, 0.0)
    rib = K.prism(st, "hall_rib", [*face, *back[::-1]], (s[0] + 0.3, s[0] + 0.3 + RIB_W), M.arch, drop_top=False, tile=(3.0, 3.0))
    K.array(rib, bays, RIB_EVERY)
    for k, x in enumerate((s[0] + 0.3, s[0] + 0.3 + RIB_W - 0.05)):  # [VISIT] a black line along both edges of every arch
        edge = K.sweep(st, f"hall_rib_edge_{k}", arch(HALL_HALF, -0.345), x, x + 0.05, M.trim, look)
        K.array(edge, bays, RIB_EVERY)
    for k, t in enumerate((-0.42, -0.14, 0.14, 0.42)):  # [PHOTO] four panels across, each most of a bay long
        l, u = mid + HALL_HALF * t, SPRING + (CROWN - SPRING) * (1 - t * t) - 0.05
        panel = K.box(st, f"hall_lamp_{k}", (s[0] + 1.6, s[0] + 5.6), (l - 0.3, l + 0.3), (u - 0.03, u), M.lamp, crisp=True)
        K.array(panel, bays, RIB_EVERY)
    for k in range(bays):
        K.bake_lamp(st, f"L_hall_{k}", "AREA", (st.x(s[0] + 3.6 + k * RIB_EVERY), mid, CROWN - 0.4), 420.0, (1.0, 0.96, 0.90),
                    shape="RECTANGLE", size=4.0, size_y=7.0)


def panels(st: K.Station, M, name: str, s: float, wall: float, out: int, count: int) -> None:
    """[VISIT] under every arch a white pier with black edges on a low stone plinth. out: the way it faces, +1 toward +l."""
    half, face = PANEL_LONG / 2, wall + out * PANEL_DEEP
    across = tuple(sorted((wall, face)))
    parts = [K.box(st, f"{name}_white", (s - half, s + half), across, (FLOOR_U + PLINTH, SPRING), M.panel, drop="z-"),
             K.box(st, f"{name}_plinth", (s - half - 0.12, s + half + 0.12), tuple(sorted((wall, face + out * 0.14))), (FLOOR_U, FLOOR_U + PLINTH), M.plinth, (1.5, 0.75), drop="z-")]
    for k, x in enumerate((s - half, s + half)):
        parts.append(K.box(st, f"{name}_edge_{k}", (x - 0.025, x + 0.025), tuple(sorted((face - out * 0.025, face + out * 0.012))), (FLOOR_U + PLINTH, SPRING), M.trim))
    parts.append(K.box(st, f"{name}_top", (s - half, s + half), tuple(sorted((wall, face + out * 0.012))), (SPRING - 0.04, SPRING + 0.012), M.trim))
    for part in parts:
        K.array(part, count, RIB_EVERY)


def _hall_boards(st: K.Station, M, mid: float) -> None:
    """[VISIT] IMG_4235: across the concourse a green board of two rows, "<- [exit] Exits [wheelchair] Shattuck
    Ave, Center St" over "Addison St [Exit B1] [escalator] [stairs] ->", the street names the largest words; beside it a black one,
    "down [stairs] [escalator] All trains". In way_boards the wheelchair square stands with the exit square, before the box.
    [GUESS] the photo's face is the one read walking south; the other face is its mirror."""
    import way_boards as Way
    north = Way.Row(Way.GREEN, "Exits", ("exit", "wheelchair"), boxed=True, then="Shattuck Ave, Center St")
    south = Way.Row(Way.GREEN, "Exit B1", ("stairs", "escalator"), boxed=True, then="Addison St")
    green = {f: (north._replace(arrow=north_end, end=north_end), south._replace(arrow=south_end, end=south_end))
             for f, north_end, south_end in ((1, "left", "right"), (-1, "right", "left"))}
    trains = Way.Row(Way.BLACK, "All trains", ("stairs_down", "escalator_down"), "down", "left")
    for k, o in enumerate((OPENINGS[2], OPENINGS[6])):
        Way.board(st, M, f"hall_board_{k}", green, o.s[0] - 2.2, mid, FLOOR_U + 2.55, wide=HALL_WIDE, hang=lambda s, l: CROWN)
    Way.board(st, M, "hall_trains", {-1: (trains,), 1: (trains,)}, OPENINGS[4].s[0] - 2.2, mid, FLOOR_U + 2.55, wide=Way.SHORT,
              row=Way.ROW, hang=lambda s, l: CROWN)


HALL_WIDE = 3.05  # [GUESS] metres: the green hall board, long enough for "Shattuck Ave, Center St" in way_boards' letters


def build(st: K.Station, M, mid: float, deep: float) -> None:
    """After the ceiling, before the boards: cut the openings, then put everything in and over them."""
    cut = C.cut_openings(st, boxes(mid, deep))
    assert cut, "the openings met no ceiling"
    for k, o in enumerate(OPENINGS):
        _band(st, M, f"open_{k}", o, mid, deep)
        _rail(st, M, f"open_{k}", o, mid)
        if o.kind:
            _climb(st, M, f"climb_{k}", o, mid)
    _hall(st, M, mid, (OPENINGS[0].s[0] - 8.0, OPENINGS[-1].s[1] + 8.0))
    _hall_boards(st, M, mid)


def self_check() -> None:
    assert len(CLIMBS) == 5 and [o.kind for o in CLIMBS].count("escalator") == 1
    for o, nxt in zip(OPENINGS, OPENINGS[1:]):
        assert o.s[1] + 2 * BAND < nxt.s[0], (o, nxt)
    assert abs(OPENINGS[-1].foot - 30027.4) < 0.1  # [CABCAM]
    assert abs(OPENINGS[0].foot - 29858.13 - 24.0) < 1.5, OPENINGS[0].foot  # [VISIT] from the south wall
    for o in CLIMBS:
        assert o.s[0] < o.foot < o.s[1], f"the foot of {o} stands under the ceiling"
        (_, _, a), (f2, b, top) = flights(o)
        assert a == b and abs(top - FLOOR_U) < 1e-9 and (o.kind == "escalator" or abs(f2 + o.d * HALF_RISERS * F.TREAD - o.top) < 1e-6)
    ring = outline(OPENINGS[0], 5.0)
    assert abs(min(l for _, l in ring) - 2.5) < 1e-9 and abs(min(s for s, _ in ring) - OPENINGS[0].s[0]) < 1e-9
    assert FLOOR_U > CEILING + 0.3
    print("downtown_berkeley_climbs: self-check passed")


if __name__ == "__main__":
    self_check()
