"""Pieces for BART's open-air stations (aerial and at grade).

Imported by blender/build_station_<name>.py next to station_kit (K) and station_details (D); needs
Blender. Every piece works in the kit's station frame: s along the track, l metres left of the track
centre, u metres above top of rail. Each takes the platform's edge and back as l values, so one call
draws a platform on either side of a track (back < edge: the platform is on the right).

What is here:
  platform_slab   floor, coping, edge face, back face and soffit of one platform, with the warning strip
                  and door tiles where a Fleet of the Future train's doors stop.
  parapet         the low wall along a platform's back, in panels with joints and pilasters.
  canopy          a flat-ceilinged canopy on a row of columns, with a fascia and a low hipped roof.
  windbreak       glass panes in dark frames along the platform's back, under the canopy.
  light_pole      a teal lamp post that bends out over the platform, with a pole-mounted name sign.
  name_board      a station name sign: a board with the name in Open Sans, readable from the track.
  stair_well      an opening in the platform for a stair or escalator, with low walls and a rail.
  up_stair        a stair rising from the platform into the ceiling, with glass sides and rails.
  elevator        a glazed elevator shaft standing on the platform.
  furniture       benches, bins and a stainless cabinet, from the photos.
  end_gate        the railing and gate across a platform end.
  led_board       a destination board hung across the platform, its red LED face both ways; edge_boards
                  hangs them over the platform's edges, each near the track it serves.
  check_clear     stops the build if any part stands where a train on a track sweeps.
  write_people    writes data/stations/<key>/people.json, where passengers stand and walk (read by
                  pipeline/people_platforms.py).
  laid_track      a track the station lays itself (one no line's track model lays), with other_track_l
                  telling where a line's model lays the other direction's track.
  chain_link      the material of a chain-link fence.

Sources, as tags next to the numbers:
  [SRC]     published: ADA 705 (24 in warning strip), CBC 1015 (42 in guard), BART platform edge
            1.66 m from the track centre and 1.07 m above the rail (as station_kit_mission).
  [PHOTO]   the Commons photos each station script lists.
  [ASSUMED] a size chosen to look right where no source gives it.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import station_details as D
import station_doors as Doors
import station_kit as K
import track_open_air as OA
from station_kit import IN, ROOT

FONT = ROOT / "data" / "fonts" / "OpenSans[wdth,wght].ttf"  # the Frutiger stand-in
EDGE, PLAT = 1.66, 1.07  # [SRC]
STRIP_W = 24 * IN  # [SRC] ADA 705 detectable warning strip
SLAB, SLAB_OUT = 0.20, 0.9  # [CABCAM] South San Francisco, 75.2 s: the slab measures 0.16 to 0.19 m; how far it sticks out [GUESS]
COPING_W = 0.15  # [ASSUMED] the concrete nosing between the strip and the edge, as the SF stations
DOOR_TILE = 1.07  # [SRC] as station_kit_mission
GUARD = 42 * IN  # [SRC] guard rail height
# [CABCAM] stairs and escalators stand at least this far in from each platform end: at NB (f0121) and
# Ashby (f0177) the 6-car stop, about 51 m in, has open platform all the way to the end.
STOP_CLEAR_M = 60.0
LED_W = 1.4  # [CABCAM] the hanging LED boards are small boxes, about this wide (line audit, El Cerrito del Norte, NB, Ashby)
EDGE_IN, EDGE_LED_W = 0.6, 1.8  # [CABCAM] boards near an island's edge: how far in from the edge, and how wide (South San Francisco stop, f0151)


def toward_track(edge: float, back: float) -> K.LU:
    """A point over the track, for face_toward."""
    return (edge + (1.0 if back < edge else -1.0) * 2.0, 3.0)


def platform_slab(st: K.Station, M, name: str, s: tuple[float, float], edge: float, back: float, deck: float,
                  soffit: float | None = None, stop: float | None = None, reverse: bool = False,
                  floor_tile: tuple[float, float] = (3.0, 4.0), bands: list[tuple[float, float]] = (), band_tile: tuple[float, float] = (2.0, 2.0), door_tiles: bool = True,
                  under: tuple[float, float] | None = None) -> None:
    """One platform from s[0] to s[1]: floor, coping and strip with door marks, edge face down to the
    deck, the back face down to the soffit and the soffit under it (soffit None: at grade, no soffit).
    stop: where the train's nose stops (default the platform's high-s end); reverse: trains run toward
    low s here (the other track), so the door marks are turned end for end. bands: stretches (s0, s1)
    where the floor is M.brick (its picture band_tile metres large) in place of M.floor. door_tiles: whether
    dark tiles in the yellow strip mark the doors. under: the stretch below a roof, where M.floor_under and
    M.brick_under take their places: the same floors with the roof's lamps on them."""
    a, b = s
    sgn = 1.0 if back > edge else -1.0  # +1: the platform is on the track's left
    coping_in = edge + sgn * COPING_W
    strip_in = coping_in + sgn * STRIP_W
    look = (edge + sgn * 1.5, 3.0)
    across = sorted([(strip_in, PLAT), (back, PLAT)], key=lambda p: -sgn * p[0])
    cuts = sorted({a, b, *(x for band in (*bands, under or ()) for x in band if a < x < b)})
    for k, (x0, x1) in enumerate(zip(cuts, cuts[1:])):
        brick = any(b0 <= x0 and x1 <= b1 for b0, b1 in bands)
        plain, paved = (M.floor_under, M.brick_under) if under and under[0] <= x0 and x1 <= under[1] else (M.floor, M.brick if bands else None)
        K.sweep(st, f"{name}_floor_{k}", across, x0, x1, paved if brick else plain, look, tile=band_tile if brick else floor_tile)
    K.sweep(st, f"{name}_coping", [(edge + sgn * 0.02, PLAT), (coping_in, PLAT)], a, b, M.coping, look, tile=(0.6, COPING_W))
    lip = 0.03  # [ASSUMED] the nosing's chamfer and the lip under it, as station_details.coping_profile
    K.sweep(st, f"{name}_edge_face", [(edge + sgn * 0.02, PLAT), (edge, PLAT - 0.02), (edge, deck + lip), (edge + sgn * lip, deck)],
            a, b, M.edge, toward_track(edge, back), tile=(2.0, 2.0))
    st_stop = stop if stop is not None else b
    ends, _ = D.door_marks(st_stop, a, b)
    if reverse:
        ends = sorted(a + b - m for m in ends)
    D.tactile_strip(st, f"{name}_strip", s, ends if door_tiles else [], DOOR_TILE, strip_in, coping_in, PLAT, M.yellow, M.door if door_tiles else M.yellow, look, STRIP_W)
    if soffit is not None:
        K.sweep(st, f"{name}_back_face", [(back + sgn * 0.25, PLAT), (back + sgn * 0.25, soffit)], a, b, M.fascia, (back + sgn * 5.0, 0.0), tile=(3.0, 1.0))
        K.sweep(st, f"{name}_soffit", [(back + sgn * 0.25, soffit), (edge, soffit)], a, b, M.fascia, (edge, soffit - 5.0), tile=(3.0, 3.0))
    for end, sx in (("in", a), ("out", b)):  # the slab's ends
        K.box(st, f"{name}_end_{end}", (sx - 0.01, sx + 0.01), tuple(sorted((edge, back + sgn * 0.25))), (soffit if soffit is not None else deck, PLAT),
              M.fascia, (3.0, 1.0), drop="z+")


def slab_overhang(st: K.Station, name: str, s: tuple[float, float], edge: float, middle: float, deck: float, shade, end) -> None:
    """[CABCAM] 2025, the standing frames at Ashby, Downtown Berkeley and South San Francisco: the platform is a slab that sticks
    out over the trackway, with a dark gap under it. Goes with platform_slab(..., deck=PLAT - SLAB). middle: where the
    other half of the platform begins; shade, end: the materials in the gap and on the concrete that closes the platform's two ends."""
    way = 1 if middle > edge else -1
    back, under = edge + way * SLAB_OUT, PLAT - SLAB
    K.sweep(st, f"{name}_gap", [(edge + way * 0.03, under), (back, under), (back, deck)], *s, shade, (edge - way * 1.5, deck), tile=(3.0, 3.0))
    for k, (x, t) in enumerate(((s[0], 0.02), (s[1], -0.02))):
        K.box(st, f"{name}_gap_end_{k}", tuple(sorted((x, x + t))), tuple(sorted((edge + way * 0.03, middle))), (deck, under), end, (3.0, 1.0), drop="z- z+")


def parapet(st: K.Station, M, name: str, s: tuple[float, float], back: float, sgn: int, height: float, panel: float,
            pilaster_every: int, thick: float = 0.25) -> None:
    """The low wall along the platform's back from PLAT to PLAT + height, thick, its outer face at
    back + sgn * thick (sgn +1: the platform is left of its track); a pilaster 0.4 m wide standing
    0.08 m proud on the platform side at every pilaster_every-th panel joint."""
    a, b = s
    o = back + sgn * thick
    K.sweep(st, f"{name}_face", [(back, PLAT), (back, PLAT + height)], a, b, M.parapet, (back - sgn * 3.0, 2.0), tile=(panel, height))
    K.sweep(st, f"{name}_cap", [(back, PLAT + height), (o, PLAT + height)], a, b, M.parapet, (back, PLAT + height + 3.0), tile=(panel, thick))
    n = int((b - a) / panel)
    for k in range(0, n + 1, pilaster_every):
        x = a + k * panel
        if a + 0.3 < x < b - 0.3:
            K.box(st, f"{name}_pilaster_{k}", (x - 0.2, x + 0.2), tuple(sorted((back, back - sgn * 0.08))), (PLAT, PLAT + height + 0.05),
                  M.parapet, (0.4, 1.0), drop="z-")


def canopy(st: K.Station, M, name: str, s: tuple[float, float], front: float, back: float, ceiling: float, fascia: float,
           columns: list[float], column_l: float, column_w: float, beam_every: float) -> None:
    """A canopy from front (over the platform edge) to back: a flat slatted ceiling at u ceiling, a
    fascia band fascia deep all round, square columns at s in `columns` on the line column_l, and
    cross beams under the ceiling. The station lays its own roof on top."""
    a, b = s
    l0, l1 = sorted((front, back))
    mid = (l0 + l1) / 2
    top = ceiling + fascia
    K.sweep(st, f"{name}_ceiling", [(l0, ceiling), (l1, ceiling)], a, b, M.ceiling, (mid, ceiling - 3.0), tile=(1.0, 1.0))
    for side, l in (("front", front), ("back", back)):
        K.sweep(st, f"{name}_fascia_{side}", [(l, ceiling), (l, top)], a, b, M.fascia_paint, (l + (l - mid) * 3, ceiling), tile=(2.0, fascia))
    for end, sx, d in (("in", a, -1), ("out", b, 1)):
        K.box(st, f"{name}_fascia_{end}", (sx - 0.02, sx + 0.02), (l0, l1), (ceiling, top), M.fascia_paint, (2.0, fascia), drop="z-")
    for k, sx in enumerate(columns):
        K.box(st, f"{name}_column_{k}", (sx - column_w / 2, sx + column_w / 2), (column_l - column_w / 2, column_l + column_w / 2),
              (PLAT, ceiling), M.column, (column_w, 3.0), drop="z- z+")
    first = a + beam_every / 2
    beam = K.box(st, f"{name}_beam", (first - 0.10, first + 0.10), (l0 + 0.05, l1 - 0.05), (ceiling - 0.30, ceiling), M.beam, (1.0, 1.0), drop="z+")
    K.array(beam, max(1, int((b - first) / beam_every) + 1), beam_every)


def windbreak(st: K.Station, M, name: str, s: tuple[float, float], l: float, u: tuple[float, float], pitch: float) -> None:
    """Glass from u[0] to u[1] along l, with a dark mullion every pitch and rails top and bottom."""
    a, b = s
    K.sweep(st, f"{name}_glass", [(l, u[0]), (l, u[1])], a, b, M.glass, (l + 1.0, 2.0), tile=(pitch, u[1] - u[0]), crisp=True)
    for k, uu in enumerate(u):
        K.box(st, f"{name}_rail_{k}", (a, b), (l - 0.04, l + 0.04), (uu - 0.05, uu + 0.05), M.mullion, (2.0, 1.0))
    first = a + pitch / 2
    m = K.box(st, f"{name}_mullion", (first - 0.03, first + 0.03), (l - 0.05, l + 0.05), u, M.mullion, (1.0, 1.0), drop="z- z+")
    K.array(m, max(1, int((b - first) / pitch) + 1), pitch)


def light_pole(st: K.Station, M, name: str, s: float, l: float, height: float, reach: float, toward: int) -> None:
    """[PHOTO] a round post from the platform up to height above it, bending over at the top into an
    arm reach long toward +l (toward 1) or -l (-1), ending in a flat lamp head lit underneath."""
    u0, u1 = PLAT, PLAT + height
    bend = 0.6
    pts = [(st.x(s), l, u0), (st.x(s), l, u1 - bend)]
    for k in range(1, 5):  # a quarter bend of radius `bend`
        t = k / 4 * math.pi / 2
        pts.append((st.x(s), l + toward * bend * (1 - math.cos(t)), u1 - bend + bend * math.sin(t)))
    pts.append((st.x(s), l + toward * reach, u1))
    K.pipe(st, f"{name}_post", pts, 0.085, M.pole)
    head = l + toward * reach
    K.box(st, f"{name}_head", (s - 0.30, s + 0.30), (head - 0.22, head + 0.22), (u1 - 0.12, u1 + 0.05), M.pole, (1.0, 1.0))
    K.box(st, f"{name}_lens", (s - 0.24, s + 0.24), (head - 0.17, head + 0.17), (u1 - 0.13, u1 - 0.12), M.lamp, (1.0, 1.0), crisp=True, drop="z+")


def name_board(st: K.Station, M, name: str, words: str, s: float, l: float, u: float, facing: int, cap: float = 0.16,
               width: float | None = None, dark: bool = False, high: float | None = None) -> None:
    """A station name sign along the track at (s, l), its middle at height u, readable from the side
    its face looks to (facing +1: toward +l, -1: toward -l). White with navy lettering, or dark with
    white (dark=True). Width and height from the lettering when not given."""
    width = width or 0.77 * cap * len(words) + 2 * cap  # Open Sans: about 0.55 em a letter, cap height 0.714 em
    half = high / 2 if high else 1.1 * cap
    K.box(st, f"{name}_board", (s - width / 2, s + width / 2), (l - 0.02, l + 0.02), (u - half, u + half), M.sign_dark if dark else M.sign, (1.0, 1.0), crisp=True)
    t = K.text(st, f"{name}_text", words, cap, M.ink_light if dark else M.ink, font=FONT, crisp=True)
    t.location = (st.x(s), l + facing * 0.025, u - cap / 2)
    t.rotation_euler = (math.pi / 2, 0.0, math.pi if facing > 0 else 0.0)


def led_board(st: K.Station, M, name: str, s: float, l: tuple[float, float], u: float, ceiling: float) -> None:
    """[PHOTO] a destination board hung across the platform: black case, red LED face both ways."""
    K.box(st, f"{name}_case", (s - 0.09, s + 0.09), l, (u - 0.25, u + 0.25), M.trim)
    for k, d in enumerate((-0.095, 0.095)):
        K.box(st, f"{name}_face_{k}", (s + d - 0.005, s + d + 0.005), (l[0] + 0.08, l[1] - 0.08), (u - 0.17, u + 0.17), M.led, crisp=True)
    for k, ll in enumerate((l[0] + 0.15, l[1] - 0.15)):
        K.cylinder(st, f"{name}_rod_{k}", s, ll, (u + 0.25, ceiling), 0.012, M.mullion, 6)


def train_board(st: K.Station, M, name: str, s: float, l: float, under: float, platform: int, ceiling: float | None = None) -> None:
    """[PHOTO] BART's red board as led_case.py makes it, with its platform's number, clamped to what is overhead at the height
    under. ceiling: where that is higher, two square posts go down to the clamps."""
    import led_case as LedCase
    LedCase.board(st, M, name, s, l, under, platform)
    if ceiling is not None and ceiling > under + 0.02:
        for k, w in enumerate((-LedCase.CLAMP_AT, LedCase.CLAMP_AT)):
            at = l + w * LedCase.WIDE
            K.box(st, f"{name}_post_{k}", (s - 0.03, s + 0.03), (at - 0.03, at + 0.03), (under, ceiling), M.led_clamp, crisp=True, drop="z- z+")


def edge_boards(st: K.Station, M, name: str, s: float, right: float | None, left: float | None, u: float, ceiling: float) -> None:
    """[CABCAM] LED boards hung over the platform's edges, each near the track it serves: right and
    left are the island's edges, or None for no board on that side. Positions per station come from
    counting the red boards in the Cab Cam's approach and stop frames."""
    if right is not None:
        led_board(st, M, f"{name}_r", s, (right + EDGE_IN, right + EDGE_IN + EDGE_LED_W), u, ceiling)
    if left is not None:
        led_board(st, M, f"{name}_l", s, (left - EDGE_IN - EDGE_LED_W, left - EDGE_IN), u, ceiling)


def stair_well(st: K.Station, M, name: str, s: tuple[float, float], l: tuple[float, float], down: int, rail_mat=None) -> None:
    """An opening in the platform from s[0] to s[1] across l, a stair going down from its low-s end
    (down +1) or high-s end (-1), with a concrete upstand round three sides and a guard rail on top.
    The floor sweeps leave no hole; the well's dark box sits 1 cm over them. With the game's 0.1 m near plane a 2 mm lid flickered
    with the floor from about 55 m away; 1 cm holds to about 130 m."""
    a, b = s
    l0, l1 = l
    rise = 4.5  # [ASSUMED] the stair seen from the platform; its foot is out of sight
    K.box(st, f"{name}_hole", (a, b), (l0, l1), (PLAT - 0.4, PLAT + 0.01), M.dark, drop="z-")
    n = 12
    for k in range(n):  # the first steps down, seen over the upstand
        x0 = a + (b - a) * k / n if down > 0 else b - (b - a) * (k + 1) / n
        K.box(st, f"{name}_step_{k}", (x0, x0 + (b - a) / n), (l0 + 0.05, l1 - 0.05),
              (PLAT - rise * (k + 1) / n - 0.17, PLAT - rise * (k + 1) / n), M.stair, (1.0, 1.0), drop="z-")
    up = PLAT + GUARD
    wall_h = PLAT + 0.95
    t = 0.18
    for side, (w0, w1) in (("l0", (l0 - t, l0)), ("l1", (l1, l1 + t))):
        K.box(st, f"{name}_wall_{side}", (a - t, b + t), (w0, w1), (PLAT - 0.6, wall_h), M.parapet, (3.0, 1.0))
    closed = b if down > 0 else a - t
    K.box(st, f"{name}_wall_end", (closed, closed + t), (l0, l1), (PLAT - 0.6, wall_h), M.parapet, (3.0, 1.0))
    K.pipe(st, f"{name}_rail", [(st.x(a - t / 2), l0 - t / 2, up), (st.x(b + t / 2), l0 - t / 2, up), (st.x(b + t / 2), l1 + t / 2, up),
                                (st.x(a - t / 2), l1 + t / 2, up)], 0.025, rail_mat or M.handrail)
    for k in range(int((b - a) / 1.5) + 1):
        for ll in (l0 - t / 2, l1 + t / 2):
            x = st.x(a + k * 1.5)
            K.pipe(st, f"{name}_post_{k}_{ll:.1f}", [(x, ll, wall_h), (x, ll, up)], 0.02, rail_mat or M.handrail)


def up_stair(st: K.Station, M, name: str, foot: float, top: float, l: tuple[float, float], ceiling: float) -> None:
    """A stair rising from the platform at s foot to the ceiling (u ceiling) at s top, glass sides
    and a handrail each side."""
    l0, l1 = l
    n = 24
    for k in range(n):
        a = foot + (top - foot) * k / n
        b = foot + (top - foot) * (k + 1) / n
        K.box(st, f"{name}_step_{k}", tuple(sorted((a, b))), (l0, l1), (PLAT, PLAT + (ceiling - PLAT) * (k + 1) / n), M.stair, (1.0, 1.0), drop="z-")
    for side, ll in (("l0", l0), ("l1", l1)):
        K.sweep(st, f"{name}_glass_{side}", [(ll, PLAT), (ll, ceiling)], *sorted((foot, top)), M.glass, (ll + (1 if ll == l1 else -1), 2.0), tile=(1.5, 2.0), crisp=True)
        K.pipe(st, f"{name}_rail_{side}", [(st.x(foot), ll, PLAT + 0.9), (st.x(top), ll, ceiling + 0.9)], 0.025, M.handrail)


def elevator(st: K.Station, M, name: str, s: tuple[float, float], l: tuple[float, float], top: float) -> None:
    """A shaft of glass in a dark frame standing on the platform up to u top, a door facing the track."""
    a, b = s
    l0, l1 = l
    # the glass stops 5 mm under the roof box: a top in the roof's own plane flickered through the double-sided glass
    K.box(st, f"{name}_glass", (a + 0.06, b - 0.06), (l0 + 0.06, l1 - 0.06), (PLAT, top - 0.205), M.glass, crisp=True, drop="z-")
    K.box(st, f"{name}_roof", (a, b), (l0, l1), (top - 0.2, top), M.fascia_paint)
    for k, (sx, ll) in enumerate(((a, l0), (a, l1), (b, l0), (b, l1))):
        K.box(st, f"{name}_post_{k}", (sx - 0.06, sx + 0.06), (ll - 0.06, ll + 0.06), (PLAT, top - 0.2), M.mullion, drop="z-")
    near = l0 if abs(l0) < abs(l1) else l1
    out = -1 if near == l0 else 1
    Doors.door(st, M, f"{name}_door", ((a + b) / 2, near + out * 0.03, PLAT), out, M.steel, Doors.LIFT, wide=1.07, high=2.08)


def bench(st: K.Station, M, name: str, s: float, l: float, length: float = 2.4) -> None:
    D.slab_bench(st, name, s, l, PLAT, length, M.bench, M.trim)


def bin_(st: K.Station, M, name: str, s: float, l: float) -> None:
    """[PHOTO] a round bin, dark, 0.9 m high."""
    K.cylinder(st, f"{name}_body", s, l, (PLAT, PLAT + 0.85), 0.28, M.trim, 16, caps=True)
    K.cylinder(st, f"{name}_lid", s, l, (PLAT + 0.85, PLAT + 0.92), 0.30, M.steel, 16, caps=True)


CABINET_DEEP = 0.6  # [PHOTO] from the back wall to the doors
CABINET_PROUD = 0.008  # how far seam, handle foot and labels stand off the doors; less flickers from across the tracks


def cabinet(st: K.Station, M, name: str, s: float, back: float, sgn: int, along: float = 1.0, high: float = 1.7) -> None:
    """[PHOTO] a stainless steel equipment cabinet against the back wall (sgn as parapet). [CABCAM] El Cerrito Plaza 409 to
    413 s: two doors meet in a dark seam down the middle, white notices sit high on the far door; a plain box read as a block
    of concrete. Handle and labels are [ASSUMED] in size. M.label is optional, without it there are no notices."""
    front = back - sgn * CABINET_DEEP
    K.box(st, name, (s - along / 2, s + along / 2), tuple(sorted((back, front))), (PLAT, PLAT + high),
          getattr(M, "cabinet", M.steel), (1.0, 1.0), drop="z-")
    face = "y+" if sgn > 0 else "y-"  # the side of each piece that lies on the doors, dropped so nothing shares a plane

    def on_doors(part: str, ss: tuple[float, float], uu: tuple[float, float], mat, proud: float = CABINET_PROUD) -> None:
        K.box(st, f"{name}_{part}", ss, tuple(sorted((front, front - sgn * proud))), (PLAT + uu[0], PLAT + uu[1]), mat,
              (1.0, 1.0), drop=face)

    on_doors("seam", (s - 0.006, s + 0.006), (0.05, high - 0.05), M.trim)
    on_doors("handle", (s + 0.03, s + 0.05), (0.95, 1.20), getattr(M, "handrail", M.steel), 0.035)
    if getattr(M, "label", None) is not None:
        far = s + along / 2
        on_doors("label_0", (far - 0.36, far - 0.10), (high - 0.30, high - 0.12), M.label)
        on_doors("label_1", (far - 0.30, far - 0.16), (high - 0.50, high - 0.36), M.label)


def end_gate(st: K.Station, M, name: str, s: float, edge: float, back: float) -> None:
    """A guard rail across the platform end at s, with a gate (two rails and posts)."""
    l0, l1 = sorted((edge + (0.4 if back > edge else -0.4), back))
    for k, u in enumerate((PLAT + GUARD, PLAT + 0.55)):
        K.pipe(st, f"{name}_rail_{k}", [(st.x(s), l0, u), (st.x(s), l1, u)], 0.025, M.handrail)
    n = max(2, int((l1 - l0) / 1.2))
    for k in range(n + 1):
        ll = l0 + (l1 - l0) * k / n
        K.pipe(st, f"{name}_post_{k}", [(st.x(s), ll, PLAT), (st.x(s), ll, PLAT + GUARD)], 0.03, M.handrail)


def chunks_of(a: float, b: float, length: float = 40.0) -> list[float]:
    """Chunk bounds from a to b, about `length` metres each."""
    n = max(1, round((b - a) / length))
    return [a + (b - a) * k / n for k in range(n + 1)]


def check_clear(st: K.Station, objs: list, track_l: float = 0.0, half_w: float = 1.62, up: float = 4.0,
                from_s: float | None = None) -> None:
    """Nothing inside the box a train on the track at track_l sweeps (car 3.2 m wide, 4.0 m clearance as
    build_red_stations.py), checked on the finished chunks in the root frame. Once the station is
    bent onto the curve (follow_plan), a vertex's l is its signed distance from the track's real
    path there, so the check holds on curves too. from_s: where the track begins (a stub end's bumpers):
    nothing before it is checked."""
    import numpy as np
    for o in objs:
        co = np.empty(len(o.data.vertices) * 3)
        o.data.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        u = co[:, 2] - st.rail_drop(co[:, 0])
        keep = (u > 0.3) & (u < up)  # from over the third rail's cover board (0.25), which the collector shoes run under
        if from_s is not None:
            keep &= co[:, 0] >= st.x(from_s)
        co, u = co[keep], u[keep]
        if not len(co):
            continue
        if getattr(st, "bent", False):
            xs = np.arange(co[:, 0].min() - 2.0, co[:, 0].max() + 2.0, 0.25)
            path = K.plan_offset(st, xs, np.zeros_like(xs))
            tang = np.gradient(path, axis=0)
            tang /= np.linalg.norm(tang, axis=1)[:, None]
            near = np.abs(co[:, None, 0] - path[None, :, 0]).argmin(1)  # the path point level with each vertex
            d = co[:, :2] - path[near]
            l = tang[near, 0] * d[:, 1] - tang[near, 1] * d[:, 0]
        else:
            l = co[:, 1]
        inside = np.abs(l - track_l) < half_w
        assert not inside.any(), (f"{o.name}: {int(inside.sum())} vertices inside the clearance of the track at l {track_l}, "
                                  f"first at (x, l, u) {co[inside][0, 0]:.2f}, {l[inside][0]:.2f}, {u[inside][0]:.2f}")


def other_track_l(centerline: Path, other: Path, s: float, laid: bool = False) -> float:
    """Where the other centerline (e.g. centerline_red_other.json) runs across ours at s, in l. Plain
    Python, so the station scripts' self-checks can call it. Where centerline_red_other.json is not where
    southbound trains run (pipeline/southbound.py) it raises, unless laid says the caller means the
    track model laid on it."""
    import numpy as np
    sys.path.insert(0, str(ROOT / "pipeline"))
    import southbound
    southbound.check(other, s, s, laid)
    P = np.array(json.loads(centerline.read_text())["points"], float)
    Q = np.array(json.loads(other.read_text())["points"], float)
    p = np.array([np.interp(s, P[:, 0], P[:, i]) for i in (1, 2)])
    t = np.array([np.interp(s + 1, P[:, 0], P[:, i]) - np.interp(s - 1, P[:, 0], P[:, i]) for i in (1, 2)])
    t /= np.linalg.norm(t)
    d = Q[:, 1:3] - p
    along, across = d[:, 0] * t[0] + d[:, 1] * t[1], d[:, 1] * t[0] - d[:, 0] * t[1]
    near = (np.abs(along) < 5.0) & (np.abs(across) < 60.0)
    assert near.any(), f"{other.name} does not pass within 60 m of {centerline.name} at s {s:.0f}"
    return float(across[near].mean())


def track_materials() -> SimpleNamespace:
    """The open-air track's colours and textures, as blender/build_track.py gives them, so a track the
    station lays looks like the line's own beside it."""
    tex = ROOT / "data" / "above_ground" / "tex"
    concrete = K.material("lt_concrete", (0.176, 0.108, 0.070), 0.95)
    cover = K.material("lt_cover", (0.57, 0.54, 0.44), 0.65)
    concrete["keep_name"] = cover["keep_name"] = True  # the game stains and tints them as the line's own
    return SimpleNamespace(
        ballast=K.material("lt_ballast", (1, 1, 1), 1.0, tex=tex / "ballast.jpg"),
        ties=K.material("lt_ties", (1, 1, 1), 0.92, tex=tex / "ties.jpg"),
        concrete=concrete,
        head=K.material("lt_head", (0.36, 0.27, 0.21), 0.55, 0.5),
        rust=K.material("lt_rust", (0.20, 0.12, 0.08), 0.85),
        fastener=K.material("lt_fastener", (0.09, 0.065, 0.05), 0.8),
        cover=cover,
    )


# Running rail (119RE), slab, ties and third rail as blender/build_track.py draws them, from BART's
# Facilities Standards (34 11 25, 34 11 93, 34 24 13); that file cites each one.
RAIL_X, RAIL_H, RAIL_HEAD, RAIL_BASE, RAIL_WEB = 0.872, 0.173, 0.0675, 0.1397, 0.0159
PLINTH_W, PLINTH_TOP, INVERT, SLAB_HALF = 0.70, -0.213, -0.42, 1.66
TIE_L, TIE_W, TIE_TOP, BALLAST_TOP, BALLAST_HALF = 2.82, 0.28, -0.183, -0.213, 1.75
PITCH = 30 * IN  # ties and fasteners
THIRD_X, THIRD_TOP, THIRD_PITCH = 1.4986, 0.1524, 3.048


def laid_track(st: K.Station, M, name: str, l: float, s: tuple[float, float], deck: float, third_rail_side: int,
               kind: str = "slab", bed: tuple[float, float] | None = None) -> None:
    """A track at l, drawn as blender/build_track.py draws the lines' own, so the two match side by side.
    kind: "slab" (rails on fasteners on concrete plinths) or "ballast" (concrete ties). bed: the
    ballast's two edges, when it should run on to the next track's shoulder. The third rail and its
    cover board are on the side third_rail_side (+1 toward +l), away from the platform the track serves
    (CPUC GO 95 rule 79.3)."""
    a, b = s
    if not hasattr(M, "laid"):
        M.laid = track_materials()
    T = M.laid

    def sweep(part: str, line: list, mat, toward: K.LU, tile: tuple[float, float] = (1.0, 1.0)) -> "object":
        # K.sweep finds each point again by its first four decimals, so none may fall between two
        return K.sweep(st, f"{name}_{part}", [(round(x, 4), round(u, 4)) for x, u in line], a, b, mat, toward, tile=tile)

    ahead = [st.at(x)[:2] for x in ((a + b) / 2 - 1.0, (a + b) / 2 + 1.0)]
    shade = OA.shade_per_height((ahead[1][0] - ahead[0][0], ahead[1][1] - ahead[0][1]))
    if kind == "slab":
        flat = OA.slab_sections(shade, RAIL_X, RAIL_HEAD, PLINTH_W, PLINTH_TOP, INVERT, SLAB_HALF)
        K.array(K.box(st, f"{name}_fastener_l", (a + 0.3, a + 0.48), (l + RAIL_X - 0.18, l + RAIL_X + 0.18), (PLINTH_TOP, -RAIL_H), T.fastener, drop="z-"),
                int((b - a - 0.6) / PITCH), PITCH)
        K.array(K.box(st, f"{name}_fastener_r", (a + 0.3, a + 0.48), (l - RAIL_X - 0.18, l - RAIL_X + 0.18), (PLINTH_TOP, -RAIL_H), T.fastener, drop="z-"),
                int((b - a - 0.6) / PITCH), PITCH)
    else:
        flat = {}  # over ties and ballast the sun shadow maps draw the rails' shadow
        b0, b1 = bed or (l - BALLAST_HALF, l + BALLAST_HALF)
        sweep("ballast", [(b0, deck), (b0, BALLAST_TOP), (b1, BALLAST_TOP), (b1, deck)], T.ballast, (l, 3.0), tile=(1.0, 1.0))
        K.array(K.box(st, f"{name}_tie", (a + 0.3, a + 0.3 + TIE_W), (l - TIE_L / 2, l + TIE_L / 2), (TIE_TOP - 0.1, TIE_TOP), T.ties, drop="z-"),
                int((b - a - 0.6) / PITCH), PITCH)
    for mat, lines in flat.items():
        for k, line in enumerate(lines):
            x = line[0][0]  # a plinth's side faces away from its rail, everything else up
            upright = abs(line[0][0] - line[1][0]) < 1e-6
            out = math.copysign(1.0, abs(x) - RAIL_X) * math.copysign(1.0, x)
            sweep(f"{mat}_{k}", [(l + p, u) for p, u in line], getattr(T, mat),
                    (l + x + out * 3.0, 0.0) if upright else (l + x, 3.0), tile=(2.0, 2.0))
    h, w, f = RAIL_HEAD / 2, RAIL_WEB / 2, RAIL_BASE / 2
    for side in (1, -1):
        x = l + side * RAIL_X
        sweep(f"head_{side}", [(x - h, -0.008), (x - h + 0.009, 0.0), (x + h - 0.009, 0.0), (x + h, -0.008)], T.head, (x, 3.0))
        for d in (1, -1):  # each half of the web and foot faces its own side
            sweep(f"rail_{side}_{d}", [(x + d * f, -RAIL_H), (x + d * f, -RAIL_H + 0.011), (x + d * w, -RAIL_H + 0.0286), (x + d * w, -0.0476),
                                                    (x + d * h, -0.038), (x + d * h, -0.008)], T.rust, (x + d * 3.0, 0.5))
    c, t = l + third_rail_side * THIRD_X, third_rail_side
    sweep("third_top", [(c - 0.045, THIRD_TOP), (c + 0.045, THIRD_TOP)], T.rust, (c, 3.0))
    for d in (1, -1):
        sweep(f"third_{d}", [(c + d * 0.045, THIRD_TOP - 0.11), (c + d * 0.045, THIRD_TOP)], T.rust, (c + d * 3.0, 0.1))
    # the line's round cover, its faces turned up and out
    dome = sweep("cover", [(c + t * out, THIRD_TOP + up) for out, up in OA.COVER_DOME], T.cover, (c + t * 2.0, 1.7))
    dome.data.polygons.foreach_set("use_smooth", [True] * len(dome.data.polygons))
    K.array(K.box(st, f"{name}_insulator", (a + 1.0, a + 1.1), tuple(sorted((c - 0.05, c + 0.05))), (BALLAST_TOP, THIRD_TOP - 0.11), T.cover, drop="z- z+"),
            int((b - a - 1.5) / THIRD_PITCH), THIRD_PITCH)


MESH_TILE = 0.1016  # metres a repeat of chain_link's texture covers, as build_open_air_rail.py


def chain_link() -> "object":
    """Chain-link mesh: the wires cut out of a tiling texture (blender/build_open_air_rail.py draws it, a
    2 in diamond). A see-through grey sheet in its place read as frosted glass in daylight."""
    mat = K.material("lt_chainlink", (1, 1, 1), 0.6, 0.5, tex=ROOT / "data" / "above_ground" / "tex" / "chainlink.png", double=True)
    tex = next(n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE")
    mat.node_tree.links.new(tex.outputs["Alpha"], K.principled(mat).inputs["Alpha"])
    return mat


def model_path(live: Path) -> Path:
    """Where a builder writes its model: `live` in assets/, or the file named after --out on the command line, a trial
    that leaves the running simulator alone."""
    return Path(sys.argv[sys.argv.index("--out") + 1]).resolve() if "--out" in sys.argv else live


def write_people(key: str, name: str, kind: str, side: str, edge: float, *, centre: float | None = None,
                 far_edge: float | None = None, back: float | None = None, top: float | None = None, inner: float = 0.9,
                 obstacles: list = (), exits: list = ()) -> Path:
    """data/stations/<key>/people.json, where the people stand and walk: the
    platform in the Red north frame (s along centerline_red.json, l left of our track), boxes
    [s0, s1, l0, l1] they walk round, and exits [s, l, dir, angle_deg, "stair" or "escalator", optional across, optional deep],
    dir +1 when the way climbs toward +s. s is the foot of a way up and the top step of a way down, and
    the angle is "up" or "down" for this kit's own slope, or degrees (below 0 for down). Only a level
    doorway with `across` has 0. deep: metres from the platform to a stair's landing, if it comes before the
    game's 3.2 m: people cross it on a way up, and on a way down they go out of sight there. foot: metres from the platform down to
    the foot of a way down seen whole (a glass tower): people cross the landing at deep and go on down to the foot. rail: the l of a handrail up a stair's
    middle: l is then the middle of one half, and each way has a half to itself. back: |l| of a side platform's back wall, for a station whose obstacles reach
    past it (pipeline/people_platforms.py otherwise takes the furthest one). Rough boxes are enough: each spot is raycast later."""
    assert kind in ("island", "side") and side in ("left", "right", "both")
    assert (centre is not None) == (kind == "island") and (far_edge is not None) == (side == "both" and kind == "side")
    box = lambda b: [round(float(v), 2) for v in (min(b[:2]), max(b[:2]), min(b[2:]), max(b[2:]))]  # noqa: E731
    def way(e: tuple) -> list:
        s, l, d, angle, kind = e[:5]
        if angle in ("up", "down"):
            sign = 1 if angle == "up" else -1
            angle = sign * (30.0 if kind == "escalator" else math.degrees(math.atan2(7, 11)))  # station_fittings ESC_SLOPE; RISER, TREAD
            if kind == "escalator" and sign > 0:
                s += d * 1.6  # station_fittings ESC_LANDING: an escalator is level at its foot, and its steps run right up to its top
        return [round(s, 2), round(l, 2), int(d), round(float(angle), 1), kind, *[v and round(float(v), 2) for v in e[5:9]]]  # across, deep, foot, rail

    out = ROOT / "data" / "stations" / key / "people.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "name": name, "kind": kind, "side": side, "edge": round(abs(edge), 2),
        "centre": None if centre is None else round(centre, 2), "far_edge": None if far_edge is None else round(abs(far_edge), 2),
        **({} if back is None else {"back": round(abs(back), 2)}),
        "top": PLAT if top is None else top, "inner": inner, "obstacles": [box(b) for b in obstacles],
        "exits": [way(e) for e in exits],
    }, indent=1) + "\n")
    return out
