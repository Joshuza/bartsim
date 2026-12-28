"""The way up from an underground platform, shared by the stations: the opening in the ceiling over a
stair or an escalator, the shaft above it, and a lit piece of the concourse at the top.

How a station uses it, after its ceiling and lamps are modelled and before its fittings:
  plan = climb_plan(foot, d, ...)          where things are along the track (plain numbers, no Blender)
  cut_openings(st, [opening_box(plan, l)]) takes the ceiling, its ribs and its lamps out of the hole
  climb_well(st, M, C, name, plan, l, ...) rim, shaft walls, sloped ceiling, concourse room, its lamps
  S.escalator(...) and flights(...)        the climbs themselves, up to plan.floor_u

It only has to hold up from where a player can look: the cab, the platform and the outside camera, all
below the ceiling. So the faces are single sheets that face the shaft, and the room has no more in it
than can be seen from the platform floor.

Distances in a plan are metres from the foot, positive the way the climb goes (d is +1 toward larger s).

Sources:
  [SRC]     ASME A17.1 (escalators at 30 degrees); California Building Code 1011.8 (at most 12 ft of rise
            between a stair's landings), 1011.6 (a landing 48 in deep in a straight run), 1011.3 (80 in of
            headroom over a stair), 1015.3 (guards 42 in high).
  [FILM]    Embarcadero's openings start 3.3 m after the escalator's foot and end 9.4 m after it
            (cab film frames 46092 to 46510; see build_station_embarcadero.py).
  [GUESS]   what the concourse room looks like; its height is each station's own number.

Self-check, no Blender needed: python3 blender/station_concourse.py
"""
from __future__ import annotations

import math
import os
from typing import NamedTuple

import station_details as D
import station_fittings as S
import station_kit as K
from station_kit import FT, IN

try:
    import bmesh
    import bpy
except ImportError:  # the plans and their check also run in system Python
    bpy = None

HEADROOM = 80 * IN  # [SRC] CBC 1011.3
STAIR_CLEAR = 2.1  # what the builders leave over a stair's nosings: the code's 2.03 m and a little
MAX_RISE = 12 * FT  # [SRC] CBC 1011.8
LANDING = 48 * IN  # [SRC] CBC 1011.6
GUARD = 42 * IN  # [SRC] CBC 1015.3
TRUSS = 0.75  # station_fittings.escalator: how far its underside is below the step line
FLOOR_THICK = 0.6  # [GUESS] the concourse floor, its beams left out
ROOM_HIGH = 3.0  # [GUESS] concourse floor to ceiling
SHAFT_LIGHT = float(os.environ.get("SHAFT_LIGHT", 0.5))  # full light burnt the walls out to white; 1 for single
# pieces of a station whose other pieces were baked with the full light
SLOPE_LAMP_W, ROOM_LAMP_W = 70.0 * SHAFT_LIGHT, 260.0 * SHAFT_LIGHT  # [GUESS]
RIM_WIDE = 0.22  # [GUESS] the beams round an opening in the ceiling
ROOM_PAST, ROOM_BEHIND, ROOM_SIDE = 4.0, 1.5, 1.2  # [GUESS] the room past the top step, behind the opening, beside it
PLAIN_TILE = (2.0, 2.0)  # metres of a picture on a plain wall, where it does not matter
FOOT_HIGH = 0.95  # [COMMONS, Montgomery BART escalator.JPG] a dark band beside the steps, up to the handrail
SMALL_PART = 2.0  # a loose part shorter than this that reaches into an opening (a lamp) goes whole
EPS = 1e-4

Box = tuple[tuple[float, float], tuple[float, float], tuple[float, float]]  # (s0, s1), (l0, l1), (u0, u1)


class Plan(NamedTuple):
    """One climb along the track. Distances are metres from the foot, the way it climbs."""
    foot: float
    d: int
    u0: float  # the platform
    soffit: float  # underside of the deepest ceiling beam
    slab: float  # underside of the ceiling slab
    floor_u: float  # the concourse floor
    open_at: float  # where the ceiling opening begins
    shut_at: float  # where it ends: the truss has passed up through the slab
    hall_at: float  # where the opening in the concourse floor begins
    top: float  # the top step
    end_u: float  # top of the upright wall over the opening's near end

    def s(self, x: float) -> float:
        return self.foot + self.d * x

    def span(self, a: float, b: float) -> tuple[float, float]:
        return tuple(sorted((self.s(a), self.s(b))))

    def line(self, x: float) -> float:
        """Height of the escalator's step line."""
        return self.u0 + max(0.0, x - S.ESC_LANDING) * S.ESC_SLOPE

    @property
    def deep(self) -> bool:
        """A sloped shaft joins two openings; otherwise the concourse is right over the platform."""
        return self.hall_at > self.open_at + EPS


def climb_plan(foot: float, d: int, u0: float, soffit: float, slab: float, floor_u: float,
               headroom: float = HEADROOM, end_wall: float = 1.75, stair: int = 0) -> Plan:
    """headroom: from the step line to the edge of the opening. end_wall: how far the upright wall goes up
    over that edge before the shaft's ceiling starts to slope along with the steps. stair: the risers of a stair
    beside the escalators that reaches the top with them (stair_start). Such a stair starts before the escalator's
    incline and is steeper, so the opening then starts early enough to leave STAIR_CLEAR over its nosings too."""
    at = lambda u: S.ESC_LANDING + (u - u0) / S.ESC_SLOPE  # noqa: E731  where the step line is at height u
    under = floor_u - FLOOR_THICK
    open_at = at(soffit - headroom)
    top = at(floor_u)
    if stair:
        open_at = min(open_at, top - flights_run(stair) + nosing_reach(soffit - u0 - STAIR_CLEAR, stair))
    open_at = max(0.3, open_at)
    shut_at = min(at(slab + TRUSS), top)
    end_u = min(soffit + end_wall, under)
    hall_at = open_at + (under - end_u) / S.ESC_SLOPE
    p = Plan(foot, d, u0, soffit, slab, floor_u, open_at, shut_at, hall_at, top, end_u)
    if stair:
        room = stair_room(p, stair_start(p, stair), stair)
        assert room >= HEADROOM, f"{room:.2f} m over the stair at s {foot:.0f}, under the code's {HEADROOM:.2f} m"
    return p


def stair_start(p: Plan, count: int) -> float:
    """Where, metres past the escalators' foot, a stair of `count` risers begins so that both reach the top together."""
    return p.top - flights_run(count)


def nosing_rise(x: float, count: int) -> float:
    """Height over its foot of the line of a stair's nosings x metres past its foot, flights laid as flights() lays them."""
    if x < 0:
        return 0.0
    rise = 0.0
    for n in flight_plan(count):
        if x < n * S.TREAD:
            return rise + min(n, x // S.TREAD + 1) * S.RISER
        rise, x = rise + n * S.RISER, x - n * S.TREAD - LANDING
        if x < 0:
            return rise  # on the landing
    return rise


def nosing_reach(h: float, count: int) -> float:
    """How far past its foot a stair's nosings first stand h over the foot."""
    x = rise = 0.0
    for n in flight_plan(count):
        if h <= rise + n * S.RISER:
            return x + max(0, math.ceil((h - rise) / S.RISER - EPS) - 1) * S.TREAD
        rise, x = rise + n * S.RISER, x + n * S.TREAD + LANDING
    return x


def stair_room(p: Plan, start: float, count: int) -> float:
    """The least room over a stair's nosings, straight up to the platform's ceiling or the shaft's sloping one
    (CBC 1011.3 measures headroom from the line of the nosings). start: metres past the plan's foot."""
    under = p.floor_u - FLOOR_THICK

    def ceiling(x: float) -> float:
        if x < p.open_at:
            return p.soffit
        if not p.deep or x >= p.hall_at:
            return math.inf  # the concourse's own ceiling, far over a head
        return min(under, p.end_u + (x - p.open_at) * S.ESC_SLOPE)

    run = flights_run(count)
    xs = [start + k * 0.05 for k in range(int(run / 0.05) + 1)] + [p.open_at - EPS]
    return min(ceiling(x) - p.u0 - nosing_rise(x - start, count) for x in xs if start <= x <= start + run)


def opening_box(plan: Plan, l: tuple[float, float]) -> Box:
    """The part of the ceiling to take out for a climb: from just under its beams to just over its slab."""
    return plan.span(plan.open_at, plan.shut_at), l, (plan.soffit - 0.02, plan.slab + 0.2)


def risers(rise: float) -> int:
    return max(1, round(rise / S.RISER))


def flight_plan(count: int, riser: float = S.RISER) -> list[int]:
    """Risers per flight, as even as they go, so that none climbs more than the code's 12 ft."""
    n = math.ceil(count * riser / MAX_RISE - EPS)
    return [count // n + (1 if k < count % n else 0) for k in range(n)]


def flights_run(count: int) -> float:
    """Length along the track of a stair of `count` risers with its landings."""
    return count * S.TREAD + (len(flight_plan(count)) - 1) * LANDING


# ================================================================ the opening

def _touches(lo: tuple, hi: tuple, box: Box) -> bool:
    return all(a < q - EPS and b > p + EPS for a, b, (p, q) in zip(lo, hi, box))


def _bounds(verts: list) -> tuple[tuple, tuple]:
    return tuple(min(v.co[i] for v in verts) for i in range(3)), tuple(max(v.co[i] for v in verts) for i in range(3))


def _loose_parts(bm: "bmesh.types.BMesh") -> list[list]:
    """The vertices of each connected piece."""
    seen, parts = set(), []
    for v in bm.verts:
        if v in seen:
            continue
        seen.add(v)
        stack, part = [v], []
        while stack:
            w = stack.pop()
            part.append(w)
            for e in w.link_edges:
                o = e.other_vert(w)
                if o not in seen:
                    seen.add(o)
                    stack.append(o)
        parts.append(part)
    return parts


def _cut_mesh(bm: "bmesh.types.BMesh", box: Box) -> bool:
    """Take what is inside the box (root space) out of one mesh. Returns whether anything changed."""
    small = []
    for part in _loose_parts(bm):
        lo, hi = _bounds(part)
        if _touches(lo, hi, box) and max(b - a for a, b in zip(lo, hi)) < SMALL_PART:
            small += part
    if small:
        bmesh.ops.delete(bm, geom=small, context="VERTS")
    for axis, at in ((0, box[0][0]), (0, box[0][1]), (1, box[1][0]), (1, box[1][1])):
        faces = [f for f in bm.faces if _touches(*_bounds(f.verts), box)]
        if not faces:
            break
        geom = list(dict.fromkeys(g for f in faces for g in (f, *f.edges, *f.verts)))  # not a set: its order changes from run to run,
        # and with it the order of the mesh's points, which a lightmap is bound to
        co, no = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
        co[axis], no[axis] = at, 1.0
        bmesh.ops.bisect_plane(bm, geom=geom, dist=EPS, plane_co=co, plane_no=no)
    gone = [f for f in bm.faces if _touches(*_bounds(f.verts), box)]
    if gone:
        bmesh.ops.delete(bm, geom=gone, context="FACES")
    return bool(small or gone)


def cut_openings(st: K.Station, boxes: list[Box]) -> int:
    """Take the given boxes out of everything modelled so far: the ceiling sheet, its beams and ribs, and
    any lamp that reaches in. An object that is cut has its modifiers applied. Returns how many were cut."""
    local = [((st.x(s[0]), st.x(s[1])), l, u) for s, l, u in boxes]
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    cut = []
    for obj in [o for o in st.coll.objects if o.type == "MESH" and not o.get("helper")]:
        mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(graph))
        mesh.transform(obj.matrix_basis)
        bm = bmesh.new()
        bm.from_mesh(mesh)
        hit = [b for b in local if len(bm.verts) and _touches(*_bounds(bm.verts), b)]
        if any([_cut_mesh(bm, b) for b in hit]):  # a list, so every box is cut
            bm.to_mesh(mesh)
            cut.append((obj, mesh))
        else:
            bpy.data.meshes.remove(mesh)
        bm.free()
    for obj, mesh in cut:  # after the loop: changing an object makes the evaluated copies stale
        obj.modifiers.clear()
        obj.data = mesh
        obj.matrix_basis.identity()
    return len(cut)


# ================================================================ the shaft and the room

def materials() -> dict:
    """Plain painted surfaces, all [GUESS] but the wall: warm beige in the film and the Cab Cam at Embarcadero."""
    m = K.material
    return {"wall": m("concourse_wall", (0.66, 0.60, 0.50), 0.7), "ceiling": m("concourse_ceiling", (0.62, 0.61, 0.58), 0.8),
            "floor": m("concourse_floor", (0.40, 0.38, 0.36), 0.5), "rim": m("concourse_rim", (0.36, 0.35, 0.33), 0.8),
            "lamp": m("concourse_lamp", (1.0, 0.96, 0.88), 0.5, emit=4.0)}


def sheet(st: K.Station, name: str, points: list[tuple[float, float, float]], toward: tuple[float, float, float], mat,
          tile: tuple[float, float] = (2.0, 2.0), crisp: bool = False) -> "bpy.types.Object":
    """One flat face through (s, l, u) points that faces the point `toward`."""
    bm = bmesh.new()
    face = bm.faces.new([bm.verts.new((st.x(s), l, u)) for s, l, u in points])
    bm.normal_update()
    to = [t - c for t, c in zip((st.x(toward[0]), *toward[1:]), face.calc_center_median())]
    if sum(a * b for a, b in zip(face.normal, to)) < 0:
        face.normal_flip()
    K.uv_box(bm, tile)
    return K.mesh_object(st, name, bm, [mat], crisp)


def rim(st: K.Station, name: str, box: Box, slab: float, mat, wide: float = RIM_WIDE) -> None:
    """The beams that frame a ceiling opening (box, as it was cut), outside it, up to the slab: they close
    the cut ends of the ceiling's ribs, and the shaft's walls stand on them."""
    (s0, s1), (l0, l1), u = box[0], box[1], (box[2][0], slab)
    for k, l in enumerate(((l0 - wide, l0), (l1, l1 + wide))):
        K.long_box(st, f"{name}_rim_l{k}", (s0 - wide, s1 + wide), l, u, mat, (2.0, 1.0))
    for k, s in enumerate(((s0 - wide, s0), (s1, s1 + wide))):
        K.box(st, f"{name}_rim_s{k}", s, (l0, l1), u, mat, (2.0, 1.0), drop="y- y+")


def _shaft(st: K.Station, C: dict, name: str, p: Plan, l: tuple[float, float]) -> None:
    """Both side walls, the upright wall over the near end, the sloped ceiling and the floor under the trusses."""
    under = p.floor_u - FLOOR_THICK
    mid = (p.s((p.open_at + p.top) / 2), sum(l) / 2, (p.soffit + p.floor_u) / 2)
    below = lambda x: p.line(x) - TRUSS - 0.05  # noqa: E731
    closed = p.top > p.shut_at + 0.1  # the steps go on above the slab, so the shaft has a floor
    low = [(p.open_at, p.slab), (p.shut_at, p.slab), (p.top, below(p.top) if closed else p.slab), (p.top, p.floor_u)]
    high = [(p.hall_at, p.floor_u), (p.hall_at, under), (p.open_at, p.end_u)]
    outline = [q for k, q in enumerate(low + high) if math.dist(q, (low + high)[k - 1]) > 1e-3]
    for k, side in enumerate(l):
        sheet(st, f"{name}_wall_{k}", [(p.s(x), side, u) for x, u in outline], mid, C["wall"], C.get("wall_tile", PLAIN_TILE))
    across = lambda a, b: [(p.s(a[0]), l[0], a[1]), (p.s(a[0]), l[1], a[1]), (p.s(b[0]), l[1], b[1]), (p.s(b[0]), l[0], b[1])]  # noqa: E731
    near = (p.s(p.open_at + 1.0), mid[1], p.soffit)
    sheet(st, f"{name}_wall_end", across((p.open_at, p.slab), (p.open_at, p.end_u if p.deep else p.floor_u)), near, C.get("slope", C["wall"]))
    if closed:
        sheet(st, f"{name}_bottom", across((p.shut_at, p.slab), (p.top, below(p.top))), (p.s(p.top), mid[1], 99.0), C["rim"])
    else:
        sheet(st, f"{name}_wall_far", across((p.top + 0.012, p.slab), (p.top + 0.012, p.floor_u)), near, C["wall"])  # behind the last riser, or the two flicker
    if closed and "foot" in C:
        _foot_band(st, C, name, p, l)
    if not p.deep:
        return
    sheet(st, f"{name}_slope", across((p.open_at, p.end_u), (p.hall_at, under)), (p.s(p.hall_at), mid[1], -9.0), C.get("slope", C["ceiling"]))
    sheet(st, f"{name}_riser", across((p.hall_at, under), (p.hall_at, p.floor_u)), (p.s(p.top), mid[1], p.floor_u), C["wall"])
    _slope_lamps(st, C, name, p, mid[1])


def _foot_band(st: K.Station, C: dict, name: str, p: Plan, l: tuple[float, float]) -> None:
    """The dark band along the steps on both shaft walls, up to the handrail. Not baked, as the last riser."""
    at = lambda u: p.top - (p.line(p.top) - u) / S.ESC_SLOPE  # noqa: E731  where the steps reach the height u
    band = [(at(p.slab - FOOT_HIGH), p.slab), (p.shut_at, p.slab), (p.top, p.line(p.top) - TRUSS - 0.05), (p.top, p.floor_u),
            (min(p.top, at(p.floor_u - FOOT_HIGH)), p.floor_u)]
    for k, side in enumerate((l[0] + 0.015, l[1] - 0.015)):
        sheet(st, f"{name}_foot_{k}", [(p.s(x), side, u) for x, u in band], (p.s(p.top), sum(l) / 2, p.floor_u), C["foot"], crisp=True)


def _slope_lamps(st: K.Station, C: dict, name: str, p: Plan, l: float) -> None:
    """[GUESS] lamps set in the shaft's sloped ceiling, and the same lights for the bake."""
    run = p.hall_at - p.open_at
    count = max(1, round(run / 2.4))
    top = lambda x: p.end_u + (x - p.open_at) * S.ESC_SLOPE - 0.02  # noqa: E731
    for k in range(count):
        a, b = (p.open_at + run * (k + t) / count for t in (0.25, 0.75))
        strip = [(p.s(a), l - 0.15, top(a)), (p.s(a), l + 0.15, top(a)), (p.s(b), l + 0.15, top(b)), (p.s(b), l - 0.15, top(b))]
        sheet(st, f"{name}_slope_lamp_{k}", strip, (p.s(p.hall_at), l, -9.0), C["lamp"], crisp=True)
        x = (a + b) / 2
        K.bake_lamp(st, f"L_{name}_slope_{k}", "POINT", (st.x(p.s(x)), l, top(x) - 0.25), SLOPE_LAMP_W, (1.0, 0.95, 0.88), shadow_soft_size=0.2)


def _guard(st: K.Station, M, name: str, p: Plan, l: tuple[float, float]) -> None:
    """Glass with a steel handrail round the three closed sides of the opening in the concourse floor."""
    corners = [(p.s(p.top), l[0]), (p.s(p.hall_at), l[0]), (p.s(p.hall_at), l[1]), (p.s(p.top), l[1])]
    for k, ((s0, l0), (s1, l1)) in enumerate(zip(corners, corners[1:])):
        sheet(st, f"{name}_guard_{k}", [(s0, l0, p.floor_u), (s1, l1, p.floor_u), (s1, l1, p.floor_u + GUARD), (s0, l0, p.floor_u + GUARD)],
              (p.s(p.top), sum(l) / 2, p.floor_u), M.glass, crisp=True)
    K.pipe(st, f"{name}_guard_rail", [(st.x(s), ll, p.floor_u + GUARD) for s, ll in corners], 0.025, M.steel)


def _room(st: K.Station, M, C: dict, name: str, p: Plan, l: tuple[float, float], sign: str | None, past: float) -> None:
    """The lit concourse over the top of the climb: floor round the opening, walls, ceiling, two rows of lamps."""
    a, b = p.hall_at - ROOM_BEHIND, p.top + past
    r0, r1 = l[0] - ROOM_SIDE, l[1] + ROOM_SIDE
    u, top = p.floor_u, p.floor_u + ROOM_HIGH
    mid = (p.s((a + b) / 2), sum(l) / 2, u + ROOM_HIGH / 2)
    flat = lambda x, ll, h: [(p.s(x[0]), ll[0], h), (p.s(x[1]), ll[0], h), (p.s(x[1]), ll[1], h), (p.s(x[0]), ll[1], h)]  # noqa: E731
    for k, (x, ll) in enumerate((((a, b), (r0, l[0])), ((a, b), (l[1], r1)), ((a, p.hall_at), l), ((p.top, b), l))):
        sheet(st, f"{name}_floor_{k}", flat(x, ll, u), mid, C["floor"])
    sheet(st, f"{name}_ceiling", flat((a, b), (r0, r1), top), mid, C["ceiling"])
    for k, ll in enumerate((r0, r1)):
        sheet(st, f"{name}_room_l{k}", [(p.s(a), ll, u), (p.s(b), ll, u), (p.s(b), ll, top), (p.s(a), ll, top)], mid, C["wall"], C.get("wall_tile", PLAIN_TILE))
    for k, x in enumerate((a, b)):
        sheet(st, f"{name}_room_s{k}", [(p.s(x), r0, u), (p.s(x), r1, u), (p.s(x), r1, top), (p.s(x), r0, top)], mid, C["wall"],
              C.get("wall_tile", PLAIN_TILE))
    if "foot" in C:  # a dark skirting and a dark band under the ceiling, not baked
        for j, (u0, u1) in enumerate(((u, u + 0.15), (top - 0.22, top))):
            for k, ll in enumerate((r0 + 0.015, r1 - 0.015)):
                sheet(st, f"{name}_skirt_{j}_l{k}", [(p.s(a), ll, u0), (p.s(b), ll, u0), (p.s(b), ll, u1), (p.s(a), ll, u1)], mid, C["foot"], crisp=True)
            for k, x in enumerate((a + 0.015, b - 0.015)):
                sheet(st, f"{name}_skirt_{j}_s{k}", [(p.s(x), r0, u0), (p.s(x), r1, u0), (p.s(x), r1, u1), (p.s(x), r0, u1)], mid, C["foot"], crisp=True)
    if p.top > p.shut_at + 0.1:  # the last riser, up to the floor: without it someone on the top step looked out under the
        # concourse. Not baked, so that a station's finished lightmaps still fit.
        low = p.line(p.top) - TRUSS - 0.05
        sheet(st, f"{name}_last_riser", [(p.s(p.top), l[0], low), (p.s(p.top), l[1], low), (p.s(p.top), l[1], u), (p.s(p.top), l[0], u)],
              (p.s(p.hall_at), mid[1], u), M.steel, crisp=True)
    _guard(st, M, name, p, l)
    for k, ll in enumerate((l[0] + 0.5, l[1] - 0.5)):
        D.fluorescent(st, f"{name}_lamps_{k}", p.span(a + 0.3, b - 0.3), ll, top, C["rim"], C["lamp"], pitch=1.9, width=0.30)
    count = max(1, round((b - a) / 4.0))
    for k in range(count):
        K.bake_lamp(st, f"L_{name}_room_{k}", "AREA", (st.x(p.s(a + (b - a) * (k + 0.5) / count)), mid[1], top - 0.15), ROOM_LAMP_W,
                    (1.0, 0.95, 0.88), size=1.5)
    if sign:
        _sign(st, M, name, p.s(b - 1.0), p.d, mid[1], top, sign)


EXIT_WIDE = 36 * 0.0254  # [PHOTO] 16th St, north stairs, December 2020: a real Exit board's row fills about two thirds of it.
# This row, the exit symbol and the boxed word, is 0.60 m long in way_boards' letters (measured in an export), so
# 36 in leaves a third; on way_boards' usual 66 in it sat at one end of a long empty board


def _sign(st: K.Station, M, name: str, s: float, d: int, l: float, top: float, words: str) -> None:
    """A lit green board hung from the ceiling past the top step, read by someone coming up: the exit symbol and the words
    in a thin box, in way_boards' measured design, the board as long as they need."""
    import way_boards as Way
    row = Way.Row(Way.GREEN, words, ("exit",), boxed=True)
    wide = EXIT_WIDE if words == "Exit" else Way.SHORT  # EXIT_WIDE is measured on that word
    Way.board(st, M, f"{name}_sign", {-d: (row,)}, s, l, top - 0.575, wide=wide, hang=lambda _s, _l: top)


def climb_well(st: K.Station, M, C: dict, name: str, plan: Plan, l: tuple[float, float], rim_mat=None,
               sign: str | None = "Exit", font=None, past: float = ROOM_PAST, rim_wide: float = RIM_WIDE) -> None:
    """Everything round one climb but the climb: needs M.glass and M.steel; C is materials(). font: no longer used, the sign
    has way_boards' letters.
    C may also hold: wall_tile, metres one picture of the wall covers; slope, for the shaft's ceiling and the wall over the opening;
    foot, for a dark band beside the steps and along the room's walls.
    past: how far the room goes on beyond the top step, less where another shaft is in the way. rim_wide: width of the beams round
    the opening, less where they must stay inside a thinner wall."""
    rim(st, name, opening_box(plan, l), plan.slab, rim_mat or C["rim"], rim_wide)
    _shaft(st, C, name, plan, l)
    _room(st, M, C, name, plan, l, sign, past)


def box_well(st: K.Station, C: dict, name: str, s: tuple[float, float], l: tuple[float, float], u: tuple[float, float],
             wall=None, watts: float = 0.0) -> None:
    """A plain upright shaft over an opening, from the slab (u[0]) to a closed top: a lift's, or an end stair's.
    watts: a lamp at its top, or none for a dark one."""
    wall = wall or C["wall"]
    mid = ((s[0] + s[1]) / 2, (l[0] + l[1]) / 2, (u[0] + u[1]) / 2)
    for k, ll in enumerate(l):
        sheet(st, f"{name}_side_{k}", [(s[0], ll, u[0]), (s[1], ll, u[0]), (s[1], ll, u[1]), (s[0], ll, u[1])], mid, wall)
    for k, x in enumerate(s):
        sheet(st, f"{name}_end_{k}", [(x, l[0], u[0]), (x, l[1], u[0]), (x, l[1], u[1]), (x, l[0], u[1])], mid, wall)
    sheet(st, f"{name}_top", [(s[0], l[0], u[1]), (s[1], l[0], u[1]), (s[1], l[1], u[1]), (s[0], l[1], u[1])], mid, C["ceiling"] if watts else wall)
    if watts:
        K.box(st, f"{name}_lamp", (mid[0] - 1.2, mid[0] + 1.2), (mid[1] - 0.15, mid[1] + 0.15), (u[1] - 0.06, u[1] - 0.02), C["lamp"], crisp=True)
        K.bake_lamp(st, f"L_{name}", "AREA", (st.x(mid[0]), mid[1], u[1] - 0.15), watts, (1.0, 0.95, 0.88), size=1.5)


def flights(st: K.Station, M, name: str, foot: float, d: int, l: tuple[float, float], u0: float, count: int,
            step: tuple[float, float] = (S.RISER, S.TREAD), landing_in: float = 0.0, plan: tuple[int, ...] | None = None, **look) -> float:
    """A stair of `count` risers, broken by landings as the code asks. look goes to station_fittings.stair.
    Returns the s of the top."""
    # landing_in: pass 0.1 with every new full bake, so that the landing ends between the cheeks like the treads (it flickers
    # in their plane). The default only keeps the light of older bakes usable: lightmap_keep.py finds triangles by their corners.
    # plan: the risers of each flight, where a photo shows them; by default as even as they go.
    u, cheek, riser = u0, look.get("cheek") or M.fascia, step[0]
    plan = plan or flight_plan(count, riser)
    assert sum(plan) == count, (plan, count)
    for k, n in enumerate(plan):
        foot = S.stair(st, M, f"{name}_f{k}", foot, d, l, u + n * riser - EPS, u0=u, step=step, **look)
        u += n * riser
        if k == len(plan) - 1:
            return foot
        flat = tuple(sorted((foot, foot + d * LANDING)))
        K.box(st, f"{name}_landing_{k}", flat, (l[0] + landing_in, l[1] - landing_in), (u - 0.30, u), M.stair, (1.0, 1.0))
        for j, side in enumerate(((l[0], l[0] + 0.1), (l[1] - 0.1, l[1]))):
            K.box(st, f"{name}_landing_{k}_cheek_{j}", flat, side, (u - 0.35, u + look.get("cheek_up", 0.10) + riser), cheek)
        foot += d * LANDING
    return foot


def self_check() -> None:
    """Embarcadero's numbers against the film, and a concourse right over the platform."""
    p = climb_plan(10172.0, -1, 1.09, 3.95, 4.62, 11.05, headroom=1.9)
    assert abs(p.open_at - 3.3) < 0.2 and abs(p.shut_at - 9.4) < 0.5, p
    assert p.deep and p.open_at < p.hall_at < p.top and abs(p.line(p.top) - p.floor_u) < 1e-6
    under = lambda x: p.end_u + (x - p.open_at) * S.ESC_SLOPE  # noqa: E731
    assert all(under(x) - p.line(x) > HEADROOM for x in (p.open_at, p.hall_at)), "the shaft's ceiling clears a head"
    assert p.span(0.0, p.top) == (p.s(p.top), p.foot)
    assert stair_room(p, stair_start(p, 56), 56) < HEADROOM, "sized by the escalator alone, the stair beside it hits its head"
    q = climb_plan(10172.0, -1, 1.09, 3.95, 4.62, 11.05, headroom=1.9, stair=56)
    assert q.open_at < p.open_at and stair_room(q, stair_start(q, 56), 56) >= STAIR_CLEAR, q
    assert nosing_rise(0.0, 56) == S.RISER and nosing_reach(S.RISER, 56) == 0.0 and nosing_rise(nosing_reach(2.0, 56), 56) >= 2.0
    shallow = climb_plan(0.0, 1, 1.07, 4.2, 4.4, 5.6)
    assert not shallow.deep and shallow.shut_at <= shallow.top
    assert flight_plan(56) == [19, 19, 18] and all(n * S.RISER <= MAX_RISE + EPS for n in flight_plan(97))
    assert sum(flight_plan(97)) == 97 and flight_plan(5) == [5]
    print("station_concourse: self-check passed")


if __name__ == "__main__":
    self_check()
