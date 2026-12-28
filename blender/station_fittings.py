"""Fittings the Red Line stations share that station_open.py does not have.

Imported by blender/build_station_<name>.py next to station_kit (K) and station_open (O); needs
Blender. Same frame as the kit: s along the track, l metres left of the track centre, u metres above
the top of rail. Every size that comes from no source is marked [ASSUMED].

What is here:
  ribbed_wall     a metal panel wall with real upright ribs and a cap rail (San Bruno, South San Francisco).
  deep_arch       a concrete cross beam with a flat top and a curved underside, wall to wall.
  lamp_beam       the steel channel hung over a platform edge, with separate lit lenses under it.
  stair           a flight with separate treads, closed cheeks, a soffit and rails on both sides.
  escalator       a truss with steps, skirts, balustrades and the moving handrail.
  well_fence      an upright-bar guard round the open sides of a stair's foot or well.
  lit_sign        an illuminated name sign with its block of pictograms, hung or on a post.
  vault_canopy    a fabric roof that arches across the platform between steel ribs, level or climbing.
  end_room        the service room that closes an island's end: wall, double door, EXIT sign.
  pylon           the stainless information post that stands on the Peninsula platforms.

Sources:
  [CABCAM]  BART's 2025 Cab Cam, the Red Line both ways (videos yYVpPqd66FA and 75uZBphGvhE).
  [SRC]     ASME A17.1 sets escalators at 30 degrees at most and their handrails 33 to 42 in over the
            step nosing; California Building Code 1011.5 sets stairs at 7 in risers and 11 in treads,
            with handrails 34 to 38 in over the nosing.
"""
from __future__ import annotations

import math

import station_doors as W
import station_kit as K
import station_open as O
from station_kit import IN

PLAT = O.PLAT
RISER, TREAD = 7 * IN, 11 * IN  # [SRC] CBC 1011.5.2
STAIR_BACK = 0.06  # how thick the wall across a climb's tall end is
STAIR_RAIL = 36 * IN  # [SRC] CBC 1014.2
ESC_SLOPE = math.tan(math.radians(30))  # [SRC] ASME A17.1
ESC_RAIL = 1.0  # [SRC] ASME A17.1: 33 to 42 in
ESC_LANDING = 1.6  # [ASSUMED] the level run at the foot, two flat steps and the comb plate
ESC_STEP = 0.40  # [SRC] ASME A17.1: at least 15.75 in deep


def ribbed_wall(st: K.Station, name: str, s: tuple[float, float], wall: float, sgn: int, u: tuple[float, float],
                sheets: list, rib, pitch: float, depth: float, width: float, sheet_m: float = 4.8, cap=None, side=None) -> None:
    """Metal panels at l = wall facing sgn (+1 toward +l) from u[0] to u[1], with ribs `depth` proud and
    `width` wide every `pitch`. The panels change through `sheets` (materials) every sheet_m; cap is the
    material of the flat rail along the top, or None. side: the material of the ribs' two sides, or None
    for rib's; they face the train, so in rib's colour the headlight lights them up far down the wall."""
    a, b = s
    look = (wall + sgn * 3.0, (u[0] + u[1]) / 2)
    n = max(1, round((b - a) / sheet_m))
    for k in range(n):
        x0, x1 = a + (b - a) * k / n, a + (b - a) * (k + 1) / n
        K.sweep(st, f"{name}_sheet_{k}", [(wall, u[0]), (wall, u[1])], x0, x1, sheets[k % len(sheets)], look, tile=(1.0, 2.0))
    first = a + pitch / 2
    l = tuple(sorted((wall, wall + sgn * depth)))
    ribs = K.box(st, f"{name}_rib", (first - width / 2, first + width / 2), l, u, rib, (1.0, 2.0),
                 drop="z- z+ " + ("y-" if sgn > 0 else "y+"))
    if side is not None:
        ribs.data.materials.append(side)
        for face in ribs.data.polygons:
            if abs(face.normal.x) > 0.9:
                face.material_index = 1
    K.array(ribs, int((b - first) / pitch) + 1, pitch)
    if cap is not None:
        K.long_box(st, f"{name}_cap", s, tuple(sorted((wall, wall + sgn * (depth + 0.05)))), (u[1] - 0.10, u[1] + 0.10), cap, (2.0, 0.2))


def deep_arch(st: K.Station, name: str, s: float, l: tuple[float, float], spring: float, crown: float, top: float,
              thick: float, mat, steps: int = 24, tile: tuple[float, float] = (3.0, 3.0)):
    """A concrete beam across the box at s: flat on top at `top`, its underside a circular segment
    that springs at `spring` at both walls and rises to `crown` in the middle."""
    under = [(l[0] + (l[1] - l[0]) * k / steps,
              K.arch_height(l[0] + (l[1] - l[0]) * k / steps, l, spring, crown)) for k in range(steps + 1)]
    return K.prism(st, name, [*under, (l[1], top), (l[0], top)], (s - thick / 2, s + thick / 2), mat, drop_top=False, tile=tile)


def vault_canopy(st: K.Station, name: str, path: list[tuple[float, float]], l: tuple[float, float], rise: float, skin, tube,
                 rib_every: float = 3.0, billow: float = 0.18, steps: int = 10) -> None:
    """A white fabric roof along the (s, u) points of path (u is its two edges' height), arching by
    `rise` across l[0] to l[1], swelling by `billow` between the steel ribs that stand every rib_every
    metres, with a steel tube along both edges. skin: a double-sided material, seen from below too."""
    import bmesh
    l0, l1 = l
    rows: list[tuple[float, float, float]] = []  # s, u, how far this row swells
    for k, ((s0, u0), (s1, u1)) in enumerate(zip(path, path[1:])):
        n = 2 * max(1, round(math.dist((s0, u0), (s1, u1)) / rib_every))
        rows += [(s0 + (s1 - s0) * j / n, u0 + (u1 - u0) * j / n, billow * (j % 2)) for j in range(1 if k else 0, n + 1)]
    across = [(l0 + (l1 - l0) * j / steps, math.sin(math.pi * j / steps)) for j in range(steps + 1)]
    bm = bmesh.new()
    grid = [[bm.verts.new((st.x(s), ll, u + (rise + swell) * h)) for ll, h in across] for s, u, swell in rows]
    for r0, r1 in zip(grid, grid[1:]):
        for j in range(steps):
            bm.faces.new((r0[j], r1[j], r1[j + 1], r0[j + 1])).smooth = True
    bm.normal_update()
    if sum(f.normal.z for f in bm.faces) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    K.uv_box(bm, (3.0, 3.0))
    K.mesh_object(st, f"{name}_skin", bm, [skin])
    for side, ll in enumerate((l0, l1)):
        K.pipe(st, f"{name}_edge_{side}", [(st.x(s), ll, u) for s, u in path], 0.11, tube)
    for k, (s, u, swell) in enumerate(rows[::2]):
        K.pipe(st, f"{name}_rib_{k}", [(st.x(s), ll, u + rise * h - 0.06) for ll, h in across[::2]], 0.05, tube)


def lamp_beam(st: K.Station, M, name: str, s: tuple[float, float], l: float, u: float, width: float = 0.45, deep: float = 0.42,
              lens: float = 1.45, every: float = 1.8, breaks: list[tuple[float, float]] = ()) -> None:
    """The channel along a platform edge with its middle at l and its underside at u, and a lit lens
    `lens` long every `every` metres under it. Needs M.beam and M.lamp. breaks: stretches without lamps."""
    a, b = s
    K.long_box(st, f"{name}_channel", s, (l - width / 2, l + width / 2), (u, u + deep), M.beam, (2.0, 0.5))
    k, x = 0, a + every / 2
    while x + lens / 2 < b:
        if not any(p < x + lens / 2 and x - lens / 2 < q for p, q in breaks):
            K.box(st, f"{name}_lens_{k}", (x - lens / 2, x + lens / 2), (l - width * 0.36, l + width * 0.36), (u - 0.035, u - 0.005), M.lamp, crisp=True, drop="z+")
        x += every
        k += 1


def _incline(foot: float, d: int, u0: float, slope: float, flat: float = 0.0):
    """Height of the nosing line at a distance x from the foot along the run (flat for the first `flat` m)."""
    return lambda x: u0 + max(0.0, x - flat) * slope


def _floor_bends(line, xs: tuple[float, ...], lo: float, hi: float, floor: float) -> list[float]:
    """The distances a panel from line + lo to line + hi is drawn at when floor holds its lower edge up: it begins where its
    top comes out of the floor and bends where its underside does. Drawn only at xs, the held-up edge ran straight from the
    foot to the next xs, up to half a metre over the incline, and the backs of an escalator's steps showed under it."""
    xs = list(xs)
    for off in (hi, lo):
        for a, b in zip(xs, xs[1:]):
            if line(a) + off < floor < line(b) + off:
                below, above = a, b
                for _ in range(60):
                    mid = (below + above) / 2
                    below, above = (mid, above) if line(mid) + off < floor else (below, mid)
                xs.append((below + above) / 2)
    xs = sorted(set(xs))
    out = [x for x in xs if line(x) + hi >= floor - 1e-9]
    return out or xs


def _band(st: K.Station, name: str, foot: float, d: int, line, xs: tuple[float, ...], lo: float, hi: float, l: tuple[float, float], mat,
          crisp: bool = False, floor: float | None = None, tile: tuple[float, float] = (1.5, 1.5)):
    """A flat panel that follows the incline from line + lo to line + hi at the distances xs, l[0] to
    l[1] wide; floor clamps its lower edge. Where the whole panel would lie under the floor it is left out: an outline that
    crossed itself there turned the panel inside out."""
    if floor is not None:
        xs = _floor_bends(line, xs, lo, hi, floor)
    under = [(foot + d * x, max(line(x) + lo, floor) if floor is not None else line(x) + lo) for x in xs]
    over = [(foot + d * x, max(line(x) + hi, u)) for x, (_, u) in zip(xs, under)]
    outline = under + over[::-1]
    clean = [p for k, p in enumerate(outline) if math.dist(p, outline[k - 1]) > 1e-4]
    obj = K.cross_prism(st, name, clean, l, mat, tile)
    if crisp:
        obj["crisp"] = True
    return obj


def stair(st: K.Station, M, name: str, foot: float, d: int, l: tuple[float, float], top_u: float, u0: float = PLAT,
          cheek=None, cheek_up: float = 0.10, base: bool = False, rail=None, step: tuple[float, float] = (RISER, TREAD), sunk: float = 0.0,
          tile: tuple[float, float] | None = None) -> float:
    """A stair from s foot at u0 climbing toward +s (d +1) or -s (-1) up to top_u. Treads in M.stair,
    closed cheeks 0.1 m thick in `cheek` (default M.fascia) standing cheek_up over the nosings (about 1 m
    makes a solid parapet), and a rail on each side. base: the cheeks run down to the platform, so
    the space under the flight is walled in, its tall end too. step: riser and tread, for the older,
    steeper stairs. sunk: how far that tall end stays inside the floor it meets; 5 mm keeps the two from
    flickering. tile: metres one picture of the cheeks' material covers. Returns the s of the top."""
    riser, tread = step
    cheek = cheek or M.fascia
    rail = rail or M.handrail
    l0, l1 = l
    n = math.ceil((top_u - u0) / riser)
    run, rise = n * tread, n * riser
    line = _incline(foot, d, u0, riser / tread)
    for k in range(n):
        x0, x1 = k * tread, (k + 1) * tread + 0.02
        K.box(st, f"{name}_tread_{k}", tuple(sorted((foot + d * x0, foot + d * x1))), (l0 + 0.1, l1 - 0.1),
              (u0 + k * riser, u0 + (k + 1) * riser), M.stair, (1.0, 1.0), drop="z-")
    xs = (0.0, 0.9, run / 2, run)
    for side, (a, b) in (("l0", (l0, l0 + 0.1)), ("l1", (l1 - 0.1, l1))):
        _band(st, f"{name}_cheek_{side}", foot, d, line, xs, -20.0 if base else -0.45, cheek_up + riser, (a, b), cheek, floor=u0 - 0.01, tile=tile or (1.5, 1.5))
        mid = (a + b) / 2
        K.pipe(st, f"{name}_rail_{side}", [(st.x(foot - d * 0.3), mid, u0 + STAIR_RAIL), (st.x(foot), mid, u0 + STAIR_RAIL + riser),
                                           (st.x(foot + d * run), mid, u0 + rise + STAIR_RAIL)], 0.024, rail)
        for k in range(int(run / 1.6) + 1):
            x = k * 1.6
            K.pipe(st, f"{name}_post_{side}_{k}", [(st.x(foot + d * x), mid, line(x) + min(cheek_up, 0.5)), (st.x(foot + d * x), mid, line(x) + STAIR_RAIL + riser)], 0.018, rail)
    _band(st, f"{name}_soffit", foot, d, line, xs, -0.40, -0.30, (l0 + 0.1, l1 - 0.1), cheek, floor=u0 - 0.02)
    if base:  # close the tall end, or a train coming the other way looks in under the treads
        K.box(st, f"{name}_back", tuple(sorted((foot + d * (run + sunk), foot + d * (run + STAIR_BACK)))), l, (u0, u0 + rise - sunk), cheek, tile or (1.0, 2.0), drop="z-")
    return foot + d * run


def escalator(st: K.Station, M, name: str, foot: float, d: int, l: tuple[float, float], top_u: float, u0: float = PLAT,
              side=None, base: bool = False, glass: bool = True, rails: bool = True) -> float:
    """An escalator from s foot climbing toward d to top_u: dark steps between stainless skirts, the
    truss clad in `side` (default M.steel), balustrades of glass (or steel) and the black handrail with
    its return at the foot (rails off: the station models its own). base: the cladding runs down to the platform. Returns the s of the top."""
    side = side or M.steel
    l0, l1 = l
    run = ESC_LANDING + (top_u - u0) / ESC_SLOPE
    line = _incline(foot, d, u0, ESC_SLOPE, ESC_LANDING)
    n = int((run - ESC_LANDING) / ESC_STEP)
    for k in range(n):
        x0 = ESC_LANDING + k * ESC_STEP
        K.box(st, f"{name}_step_{k}", tuple(sorted((foot + d * x0, foot + d * (x0 + ESC_STEP)))), (l0 + 0.25, l1 - 0.25),
              (line(x0) - 0.1, line(x0) + ESC_STEP * ESC_SLOPE), M.dark, (1.0, 1.0), drop="z- y- y+")  # the ends touch the cladding
        K.box(st, f"{name}_nose_{k}", tuple(sorted((foot + d * (x0 - 0.004), foot + d * (x0 + 0.03)))), (l0 + 0.25, l1 - 0.25),
              (line(x0) + ESC_STEP * ESC_SLOPE - 0.03, line(x0) + ESC_STEP * ESC_SLOPE + 0.004), M.steel, (1.0, 1.0), drop="z- y- y+")
    K.box(st, f"{name}_comb", tuple(sorted((foot - d * 0.6, foot + d * ESC_LANDING))), (l0 + 0.25, l1 - 0.25), (u0, u0 + 0.012), M.steel, (1.0, 1.0), drop="z-")
    xs = (0.0, ESC_LANDING, (run + ESC_LANDING) / 2, run)
    for tag, outer, inner in (("l0", l0, l0 + 0.25), ("l1", l1, l1 - 0.25)):
        band = tuple(sorted((outer, inner)))
        _band(st, f"{name}_truss_{tag}", foot, d, line, xs, -20.0 if base else -0.75, 0.22, band, side, floor=u0 - 0.01)
        if not rails:
            continue
        mid = (outer + inner) / 2
        _band(st, f"{name}_balustrade_{tag}", foot, d, line, xs, 0.22, ESC_RAIL - 0.05, (mid - 0.012, mid + 0.012), M.glass if glass else M.steel, crisp=glass)
        hand = [(st.x(foot - d * 0.05), mid, u0 + 0.55), (st.x(foot - d * 0.28), mid, u0 + 0.72), (st.x(foot - d * 0.25), mid, u0 + ESC_RAIL - 0.08),
                (st.x(foot), mid, u0 + ESC_RAIL), (st.x(foot + d * ESC_LANDING), mid, u0 + ESC_RAIL), (st.x(foot + d * run), mid, top_u + ESC_RAIL)]
        K.pipe(st, f"{name}_handrail_{tag}", hand, 0.042, M.trim)
    _band(st, f"{name}_soffit", foot, d, line, xs, -0.75, -0.65, (l0 + 0.25, l1 - 0.25), side, floor=u0 - 0.02)
    if base:
        K.box(st, f"{name}_back", tuple(sorted((foot + d * run, foot + d * (run + STAIR_BACK)))), l, (u0, top_u - 0.005), side, (1.0, 2.0), drop="z-")  # just under the floor it meets
    return foot + d * run


def well_fence(st: K.Station, mat, name: str, points: list[tuple[float, float]], u0: float = PLAT, high: float = O.GUARD,
               bar_every: float = 0.13) -> None:
    """A guard of upright bars between two rails along the (s, l) corner points. The bars stand wider than the
    4 in (0.10 m) gap the code allows, so a cab view keeps them as lines instead of shimmer."""
    for k, ((s0, l0), (s1, l1)) in enumerate(zip(points, points[1:])):
        for j, u in enumerate((u0 + 0.10, u0 + high)):
            K.pipe(st, f"{name}_{k}_rail_{j}", [(st.x(s0), l0, u), (st.x(s1), l1, u)], 0.022, mat)
        long = math.dist((s0, l0), (s1, l1))
        n = max(1, round(long / bar_every))
        along_s = abs(s1 - s0) > abs(l1 - l0)
        step = (s1 - s0) / n if along_s else (l1 - l0) / n
        assert min(abs(s1 - s0), abs(l1 - l0)) < 1e-6, "well_fence takes sides square to the track"
        bar = K.box(st, f"{name}_{k}_bar", (s0 - 0.009, s0 + 0.009), (l0 - 0.009, l0 + 0.009), (u0 + 0.10, u0 + high), mat, (1.0, 1.0), drop="z- z+")
        K.array(bar, n + 1, step, axis=0 if along_s else 1)


def side_bay(st: K.Station, M, name: str, s: tuple[float, float], back: float, sgn: int, depth: float, soffit: float, ceiling: float,
             wells: list[tuple[float, float, int]], well_w: float, elevator: tuple[float, float], parapet: tuple[float, float], pitch: float) -> None:
    """The strip outside a side platform's parapet line under the canopy, where an aerial station's stairs go
    down (El Cerrito Plaza, El Cerrito del Norte and West Oakland, from their lidar): floor and soffit, the
    outer wall (parapet: its height and panel length) with glass from it to the ceiling, closed ends, stair wells
    (s from, s to, down) and a glass elevator shaft from elevator[0] to [1]. The platform is at sgn from its track."""
    c0, c1 = s
    inner, outer = back + sgn * 0.25, back + sgn * depth
    skin = outer + sgn * 0.25
    high, panel = parapet
    across = tuple(sorted((inner, skin)))
    K.box(st, f"{name}_floor", (c0, c1), across, (soffit, PLAT), M.floor, (3.0, 4.0))
    O.parapet(st, M, f"{name}_wall", (c0, c1), outer, sgn, high, panel, 4)
    K.sweep(st, f"{name}_wall_back", [(skin, PLAT), (skin, PLAT + high)], c0, c1, M.parapet, (outer + sgn * 5.0, 2.0), tile=(panel, high))
    O.windbreak(st, M, f"{name}_glass", (c0, c1), outer + sgn * 0.12, (PLAT + high, ceiling), pitch)
    for end, (a, b) in (("in", (c0 - 0.2, c0)), ("out", (c1, c1 + 0.2))):
        K.box(st, f"{name}_end_{end}", (a, b), across, (soffit, ceiling), M.parapet, (3.0, 3.0))
    wl = tuple(sorted((back + sgn * 0.75, back + sgn * (0.75 + well_w))))
    for k, (s0, s1, down) in enumerate(wells):
        O.stair_well(st, M, f"{name}_well_{k}", (s0, s1), wl, down)
    O.elevator(st, M, f"{name}_elevator", elevator, tuple(sorted((back + sgn * 0.6, outer - sgn * 0.3))), ceiling - 0.3)


def well_mouths(wells: list[tuple[float, float, int]], wide: float = 3.2) -> list[tuple[float, float]]:
    """The gaps in the parapet where the platform opens to each of side_bay's wells, at the stair's top."""
    return [(s1, s1 + wide) if d < 0 else (s0 - wide, s0) for s0, s1, d in wells]


def lit_sign(st: K.Station, M, name: str, words: str, s: float, l: float, u: float, along: bool, faces: tuple[int, ...] = (-1, 1),
             cap: float = 0.17, hang: float | None = None, icons_first: bool = False) -> None:
    """[CABCAM] BART's current name sign: a white lit panel in a thin dark frame, navy lettering and a
    square block of four pictograms. along: the board runs along the track (read from the platform
    and the train's side) or across it (read from the cab). faces: which sides carry lettering. hang:
    the ceiling height its two rods reach, or None. Needs M.sign, M.ink, M.trim, M.blue."""
    high, icon = 2.3 * cap, 1.75 * cap
    text_w = 0.80 * cap * len(words)
    width = text_w + icon + 2.2 * cap
    half_w, half_h = width / 2, high / 2
    box = lambda n, w, t, uu, mat, crisp=True: K.box(  # noqa: E731
        st, n, (s + w[0], s + w[1]) if along else (s - t, s + t), (l - t, l + t) if along else (l + w[0], l + w[1]), uu, mat, crisp=crisp)
    box(f"{name}_frame", (-half_w - 0.03, half_w + 0.03), 0.055, (u - half_h - 0.03, u + half_h + 0.03), M.trim, crisp=False)
    box(f"{name}_panel", (-half_w, half_w), 0.060, (u - half_h, u + half_h), M.sign)
    for f in faces:
        # the reader's right along the board: facing +l reads toward -s, facing -s (a cab coming up) reads toward -l
        right = (-f if along else f)
        shift = right * (icon / 2 + 0.2 * cap) * (-1 if not icons_first else 1)
        t = K.text(st, f"{name}_text_{f}", words, cap, M.ink, font=O.FONT, crisp=True)
        off = f * 0.063
        if along:
            t.location, t.rotation_euler = (st.x(s + shift), l + off, u - cap / 2), (math.pi / 2, 0.0, math.pi if f > 0 else 0.0)
        else:
            t.location, t.rotation_euler = (st.x(s + off), l + shift, u - cap / 2), (math.pi / 2, 0.0, math.pi / 2 if f > 0 else -math.pi / 2)
        centre = right * (half_w - 0.35 * cap - icon / 2) * (1 if not icons_first else -1)
        for k, (dx, du) in enumerate(((-1, 1), (1, 1), (-1, -1), (1, -1))):
            q = icon / 4
            w = centre + dx * q
            face = tuple(sorted((off, off + f * 0.004)))
            uu = (u + du * q - q * 0.86, u + du * q + q * 0.86)
            span = (w - q * 0.86, w + q * 0.86)
            mat = M.blue if k == 0 else M.ink
            if along:
                K.box(st, f"{name}_icon_{f}_{k}", (s + span[0], s + span[1]), (l + face[0], l + face[1]), uu, mat, crisp=True)
            else:
                K.box(st, f"{name}_icon_{f}_{k}", (s + face[0], s + face[1]), (l + span[0], l + span[1]), uu, mat, crisp=True)
    if hang is not None:
        for k, w in enumerate((-half_w * 0.7, half_w * 0.7)):
            K.cylinder(st, f"{name}_rod_{k}", s + (w if along else 0.0), l + (0.0 if along else w), (u + half_h, hang), 0.014, M.trim, 6)


def exit_box(st: K.Station, M, name: str, s: float, l: float, u: float, facing: int, ink, *, across: bool = True,
             wide: float = 0.70, high: float = 0.24, deep: float = 0.10, face=None) -> None:
    """A small lit EXIT box over a door, with the word on its face in the light's colour. A box without it reads as a blank
    glowing panel. [PHOTO] El Cerrito Plaza, the 2021 tour (YouTube m9oej_M0PqA t1335.5): green letters on a
    pale face. (s, l): the middle of its back; u: its middle; facing: +1 or -1, the way the face looks, along s when across,
    else along l. face: the box's material, pale when None."""
    import sign_lettering as T
    if face is None:
        if not hasattr(M, "exit_face"):
            M.exit_face = K.material("exit_face", (0.80, 0.80, 0.78), 0.5)
        face = M.exit_face
    out = tuple(sorted((0.0, facing * deep)))
    side = (s - wide / 2, s + wide / 2) if not across else (l - wide / 2, l + wide / 2)
    ss, ll = ((s + out[0], s + out[1]), side) if across else (side, (l + out[0], l + out[1]))
    K.box(st, name, ss, ll, (u - high / 2, u + high / 2), face, crisp=True)
    cap, on = 0.55 * high, facing * (deep + 0.004)
    at = (s + on, l) if across else (s, l + on)
    T.line(st, f"{name}_words", "EXIT", cap, (*at, u - cap / 2), facing, ink, font=T.NARROW_FONT, across=across)


def end_room(st: K.Station, M, name: str, s: float, l: tuple[float, float], top: float, facing: int, wall, door, door_l: float | None = None,
             stripe=None) -> None:
    """[CABCAM] the wall across an island's end at s, seen by a cab looking toward -facing: a double
    door with its frame, a lit red EXIT sign over it, a notice, and optional bands of `stripe`."""
    l0, l1 = sorted(l)
    back = s - facing * 0.25
    m = door_l if door_l is not None else (l0 + l1) / 2
    half, high = 0.92, 2.13
    for part, ll, uu in (("a", (l0, m - half), (PLAT, top)), ("b", (m + half, l1), (PLAT, top)), ("over", (m - half, m + half), (PLAT + high, top))):  # a real hole for the door
        K.box(st, f"{name}_wall_{part}", tuple(sorted((s, back))), ll, uu, wall, (2.0, 2.0), drop="z-" if part != "over" else "")
    out = lambda a, b: tuple(sorted((s + facing * a, s + facing * b)))  # noqa: E731
    if stripe is not None:
        for k in range(int((top - PLAT) / 0.8)):
            u = PLAT + 0.4 + 0.8 * k
            for part, ll in (("a", (l0, m - half)), ("b", (m + half, l1))) if u < PLAT + high else (("", (l0, l1)),):
                K.box(st, f"{name}_stripe_{k}{part}", out(0.0, 0.012), ll, (u, u + 0.4), stripe, (2.0, 2.0))
    W.door(st, M, f"{name}_door", (s, m, PLAT), facing, door, W.EXIT_PAIR, across=True, wide=2 * half, high=high, recess=0.09)
    if not hasattr(M, "exit_dark"):
        M.exit_dark = K.material("exit_dark", (0.02, 0.02, 0.022), 0.5)  # [GUESS] glowing letters on a dark face read in any colour
    exit_box(st, M, f"{name}_exit", s, m, PLAT + 2.485, facing, M.led_exit if hasattr(M, "led_exit") else M.ink_light, wide=0.90, high=0.27,
             face=M.exit_dark)
    if m - 1.9 > l0:  # else it would hang in the air
        K.box(st, f"{name}_notice", out(0.0, 0.03), (m - 1.9, m - 1.35), (PLAT + 1.2, PLAT + 1.9), M.sign, crisp=False)


def pylon(st: K.Station, M, name: str, s: float, l: float, high: float = 2.0, width: float = 0.42) -> None:
    """[CABCAM] the stainless information post with its pointed cap and a dark panel on both cab-side faces."""
    h = width / 2
    K.box(st, f"{name}_body", (s - h, s + h), (l - h, l + h), (PLAT, PLAT + high - 0.18), M.steel, (1.0, 1.0), drop="z-")
    K.cylinder(st, f"{name}_cap", s, l, (PLAT + high - 0.18, PLAT + high - 0.12), h * 1.15, M.steel, 4, caps=True)
    for k, d in enumerate((-1, 1)):
        K.box(st, f"{name}_panel_{k}", tuple(sorted((s + d * h, s + d * (h + 0.01)))), (l - h * 0.7, l + h * 0.7), (PLAT + 1.25, PLAT + 1.65), M.trim)
