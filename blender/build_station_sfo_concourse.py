"""The terminal end of San Francisco International Airport station: what lies past the buffers and round the fare gates,
as far as the International Terminal's doors and a lobby behind them.

A model of its own, because the hall (red_san_francisco_international_airport.glb) can no longer be rebuilt from its
builder. The hall's own floor, ceiling and blank far wall are cut out there; this model stands in the opening. The gates themselves, the hall's side walls, windows and wall columns are the hall's.

What it makes, walking from the train: the buffer stop at each track's end, glass guards beside it, and a barred fence behind it; a round column and a steel cabinet on each
island; amber signs before the gates; the station agent's booth between the two gate banks; ticket machines in a steel side wall,
a map case and A-frame boards; the dark band with the airport's name; a wall of sliding glass doors; and behind them a white lobby
under a skylight that opens into a dim corridor with pictures, which turns a corner, so that no view ends in a void.

How to run it:
  python3 blender/procedural_textures.py sfo_concourse
  /Applications/Blender.app/Contents/MacOS/Blender --background --python blender/build_station_sfo_concourse.py [-- --no-bake]
  python3 blender/build_station_sfo_concourse.py        # self-check, plain Python
EXPORT_DIR in the environment writes a trial there instead of into the game. SHADE names the hall's triangles near the gates
(cut_live.py writes them), which shade and reflect the light in the bake and are not exported.

Frame: s along assets/sf/centerline_red.json, l metres left of the middle track, u metres over its rail; F is the floor.
Facts, photos and guesses. Sizes marked [PHOTO] are read off those photos, about 10 % either way.
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sfo_concourse_layout import JOINT_M, OUT as TEX, SPOTS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CENTERLINE = ROOT / "assets" / "sf" / "centerline_red.json"
KEY, NAME = "sfo_concourse", "San Francisco International Airport"
GLB_NAME = "red_san_francisco_international_airport_concourse"
STEEL_TEX, CONCRETE_TEX = (ROOT / "data" / "stations" / "sfo" / "tex_proc" / f"{n}.jpg" for n in ("steel", "concrete"))

# the hall, as it stands in the live model
F = 1.07
BUMPER, GATES = -15648.0, -15660.0
WALL_R, WALL_L = -11.40, 11.25
BAY = 6.67  # the top of the dark spaces over the tracks
CEILING = 5.25  # two centimetres under the hall's own ceiling, which reaches a little way over the concourse
TRACKS = (0.0, 8.85, -9.0)  # build_station_sfo.py TRACK_L and TRACK_R
TRACK_HALF = 1.60
GAUGE_HALF = 0.838  # BART's broad gauge, 1676 mm
BUFFER = (-15647.30, -15646.80)  # the beam, its face where the old block's was, so the train stops as far from it as before
PORTAL = -15647.62
EDGES = ((1.66, 1), (7.19, -1), (-1.68, -1), (-7.34, 1))  # the four platform edges beside a track, and which way the platform lies
GUARD_END, GUARD_IN = -15634.0, 0.45  # how far the guards reach [CABCAM], and how far behind the edge they stand
GAP_HALF = 2.13  # between the two gate banks

# this model
SIDE_L = 10.10  # the steel wall with the ticket machines stands before the hall's columns
SIDE_FROM = -15661.4
BAND = -15665.5  # [PHOTO] the dark band with the name, over the edge of a lower ceiling
SOFFIT = F + 3.25
DOORS = -15671.5  # [PHOTO] 11 to 12 m past the gates
DOOR_HIGH, HEAD = 2.40, 0.25
BAY_WIDE, PILLAR = 4.10, 0.90  # [PHOTO] four leaves, then a steel pillar
BAYS = (-7.5, -2.5, 2.5, 7.5)  # [ASSUMED] four of them
OPEN_BAYS = (-2.5, 2.5)
LOBBY_END = -15678.2
LOBBY_L = 9.9
LOBBY_HIGH = F + 3.60
MOUTH = 5.4  # half of the opening from the lobby into the corridor
MOUTH_HIGH = F + 2.75
TERMINAL_FACE = -15681.6  # the wall of the International Terminal's own model (assets/landmarks/sfo_international.glb) stands here
CORRIDOR = (TERMINAL_FACE + 0.15, LOBBY_END - 0.6)
CORRIDOR_L = (-9.6, 6.2)
CORRIDOR_HIGH = F + 3.0
BOOTH_S, BOOTH = -15660.1, ((-2.1, -1.0), (-2.1, 1.0), (-1.0, 1.9), (1.0, 1.9), (2.1, 1.0), (2.1, -1.0), (1.0, -1.9), (-1.0, -1.9))  # (s, l) round it
BOOTH_COUNTER, BOOTH_HEAD, BOOTH_TOP = 1.0, 2.4, 3.7  # over the floor
COLUMN_S, COLUMN_L = -15653.5, (-4.45, 4.45)
CHUNKS = (-15692.0, DOORS - 0.1, GUARD_END + 0.1)
WARM, DAY = (1.0, 0.93, 0.82), (0.92, 0.95, 1.0)


def spaced(a: float, b: float, step: float) -> list[float]:
    """Points about `step` apart, with the same gap at both ends."""
    n = max(1, round((b - a) / step))
    return [a + (b - a) * (k + 0.5) / n for k in range(n)]


def log(*a: object) -> None:
    print("[sfo concourse]", *a, flush=True)


# ================================================================ Blender

def materials() -> SimpleNamespace:
    import station_kit as K
    m = K.material
    return SimpleNamespace(
        floor=m("sfo_floor", (0.62, 0.64, 0.78), 0.30, tex=TEX / "floor.jpg", tint=True),  # the mid grey of the photos under these warm lamps; this name has the polished floor's mirror (config.js)
        slats=m("sfo_slats", (1, 1, 1), 0.45, 0.4, tex=TEX / "slats.jpg"),
        white=m("sfo_stainless_white", (0.96, 0.98, 1.0), 0.45, tex=TEX / "white.jpg", tint=True),  # painted panels; "stainless" only keeps the dirt off, as below
        charcoal=m("sfo_charcoal", (1, 1, 1), 0.4, tex=TEX / "charcoal.jpg"),
        # "stainless": the game lays dirt over every other steel (sim/src/stationGrain.js), and it looked like stained concrete.
        # Half metal: a full metal shows only the reflections, takes none of the baked light, and came out near black
        steel=m("sfo_stainless", (0.86, 0.87, 0.88), 0.32, 0.45, tex=STEEL_TEX, tint=True),
        concrete=m("sfo_concrete", (0.80, 0.80, 0.80), 0.85, tex=CONCRETE_TEX, tint=True),
        column=m("sfo_column_smooth", (0.96, 0.98, 1.0), 0.6, tex=CONCRETE_TEX, tint=True),  # [PHOTO] smooth and pale; the game lays no dirt on "column_smooth"
        frame=m("sfo_stainless_frame", (0.72, 0.73, 0.74), 0.34, 0.4),
        plaster=m("sfo_plaster", (0.74, 0.74, 0.72), 0.7),
        dim=m("sfo_dim_ceiling", (0.16, 0.14, 0.12), 0.8),
        picket=m("sfo_white_paint", (0.80, 0.80, 0.78), 0.5),
        olive=m("sfo_buffer", (0.36, 0.35, 0.28), 0.55),  # [CABCAM] [PHOTO] olive grey paint
        coping=m("sfo_coping", (0.62, 0.61, 0.58), 0.7, tex=CONCRETE_TEX, tint=True),
        dark=m("sfo_dark", (0.025, 0.025, 0.028), 0.6),
        green=m("sfo_bin_green", (0.03, 0.22, 0.10), 0.6),
        belt=m("sfo_belt", (0.50, 0.03, 0.04), 0.6),
        glass=m("sfo_glass", (0.70, 0.78, 0.80), 0.06, alpha=0.16, double=True),
        signs=m("sfo_signs", (1, 1, 1), 0.5, tex=TEX / "signs.jpg", emit=0.75),
        letters=m("sfo_letters_lit", (1.0, 0.97, 0.90), 0.5, emit=1.6),
        lamp=m("sfo_lamp", (1.0, 0.95, 0.86), 0.5, emit=4.0),
        daylight=m("sfo_daylight", (0.80, 0.86, 0.92), 0.1, emit=1.3),  # follows the hour, as the hall's windows do (models.js DAY_PANES)
    )


def sheet(st, name: str, a: tuple[float, float], b: tuple[float, float], u: tuple[float, float], mat, toward: tuple[float, float],
          tile: tuple[float, float] = (1.0, 1.0), uv: tuple | None = None, crisp: bool = False):
    """An upright face over the plan line from a to b (each s, l), between two heights, that faces the plan point `toward`.
    The picture runs along the line in metres, or fills the face with the part uv of it."""
    import bmesh
    import station_kit as K
    ahead = (b[0] - a[0], b[1] - a[1])
    if ahead[0] * (toward[1] - a[1]) - ahead[1] * (toward[0] - a[0]) > 0:  # `toward` must lie to the right of a to b
        a, b = b, a
    long = math.dist(a, b)
    u0, v0, u1, v1 = uv or (0.0, 0.0, long / tile[0], (u[1] - u[0]) / tile[1])
    bm = bmesh.new()
    layer = bm.loops.layers.uv.new("UVMap")
    corners = ((a, u[0], u0, v0), (b, u[0], u1, v0), (b, u[1], u1, v1), (a, u[1], u0, v1))
    face = bm.faces.new([bm.verts.new((st.x(p[0]), p[1], h)) for p, h, _, _ in corners])
    for loop, (_, _, x, y) in zip(face.loops, corners):
        loop[layer].uv = (x, y)
    return K.mesh_object(st, name, bm, [mat], crisp)


def flat(st, name: str, plan: list[tuple[float, float]], u: float, mat, up: bool, tile: float = 1.0, crisp: bool = False):
    """A level face with a plan outline of (s, l) points, seen from above or from below."""
    import station_concourse as C
    s, l = (sum(p[k] for p in plan) / len(plan) for k in (0, 1))
    return C.sheet(st, name, [(*p, u) for p in plan], (s, l, u + (5 if up else -5)), mat, tile=(tile, tile), crisp=crisp)


def sign(st, M, name: str, spot: str, s: float, l: float, u: float, wide: float, face: int, high: float | None = None):
    """A sign from the page, flat on the plane s, its middle at (l, u), that faces larger s (+1) or smaller s (-1)."""
    p = SPOTS[spot]
    high = high or wide * p.h / p.w
    return sheet(st, name, (s, l - wide / 2), (s, l + wide / 2), (u - high / 2, u + high / 2), M.signs, (s + face, l), uv=p.uv(), crisp=True)


def downlight(st, M, name: str, s: float, l: float, u: float) -> None:
    import station_kit as K
    K.cylinder(st, f"{name}_ring", s, l, (u - 0.015, u + 0.005), 0.13, M.frame, 12, crisp=True)
    ring = [(s + 0.115 * math.cos(math.tau * k / 12), l + 0.115 * math.sin(math.tau * k / 12)) for k in range(12)]
    flat(st, f"{name}_light", ring, u - 0.012, M.lamp, False, crisp=True)


def shell(st, M) -> None:
    """Floor, slatted ceilings with their beams and lights, and the steel and dark walls."""
    import station_kit as K
    K.sweep(st, "floor", [(WALL_R, F), (WALL_L, F)], CORRIDOR[0], BUMPER, M.floor, (0.0, F + 3), tile=(JOINT_M, JOINT_M), s_origin=GATES + 1.2)
    K.sweep(st, "ceiling", [(WALL_R, CEILING), (WALL_L, CEILING)], BAND - 0.1, BUMPER, M.slats, (0.0, 0.0), tile=(1.2, 1.2))
    K.sweep(st, "soffit", [(WALL_R, SOFFIT), (WALL_L, SOFFIT)], DOORS - 0.05, BAND - 0.12, M.slats, (0.0, 0.0), tile=(1.2, 1.2))
    for k, (l0, l1) in enumerate(((WALL_R, -7.64), (-1.36, 1.36), (7.49, WALL_L))):  # where the dark spaces over the tracks end
        sheet(st, f"space_end_{k}", (BUMPER, l0), (BUMPER, l1), (CEILING, BAY), M.concrete, (BUMPER + 1, 0), (3.0, 3.0))
    for k, s in enumerate((-15655.3, -15663.3)):  # [PHOTO] deep concrete beams across
        K.box(st, f"beam_{k}", (s - 0.45, s + 0.45), (WALL_R, WALL_L), (CEILING - 0.38, CEILING), M.concrete, (3.0, 3.0), drop="z+ y- y+")
    for k, s in enumerate((-15649.6, -15652.4, -15658.0, -15661.2)):
        for j, l in enumerate(spaced(WALL_R + 0.6, SIDE_L, 3.4)):
            downlight(st, M, f"light_{k}_{j}", s, l, CEILING)
    for k, s in enumerate((-15667.2, -15669.9)):
        for j, l in enumerate(spaced(WALL_R + 0.6, SIDE_L, 2.5)):
            downlight(st, M, f"soffit_light_{k}_{j}", s, l, SOFFIT)
    # the side wall with the machines: steel to a little over head height, dark panels above
    here = (GATES, 0.0)
    sheet(st, "side_steel", (DOORS, SIDE_L), (SIDE_FROM, SIDE_L), (F, F + 2.75), M.steel, here, (2.4, 2.4))
    sheet(st, "side_dark", (DOORS, SIDE_L), (SIDE_FROM, SIDE_L), (F + 2.75, CEILING), M.charcoal, here, (3.0, 2.1))
    sheet(st, "side_end", (SIDE_FROM, SIDE_L), (SIDE_FROM, WALL_L), (F, CEILING), M.charcoal, (BUMPER, SIDE_L), (3.0, 2.1))
    K.box(st, "side_rail", (DOORS + 0.2, SIDE_FROM - 0.05), (SIDE_L - 0.03, SIDE_L), (F + 2.72, F + 2.78), M.frame, drop="y+")


def name_band(st, M) -> None:
    """[PHOTO] the near-black band across the hall with the airport's name in lit letters."""
    import sign_lettering as T
    import station_kit as K
    K.box(st, "band", (BAND - 0.12, BAND), (WALL_R, SIDE_L), (SOFFIT - 0.02, CEILING), M.dark, drop="z+ y- y+")
    T.line(st, "band_name", "SAN FRANCISCO INTERNATIONAL AIRPORT", 0.42, (BAND + 0.012, -0.3, SOFFIT + 0.24), 1, M.letters, font=T.OLD_FONT, long=17.0, across=True)


def bar(st, name: str, outline: list[tuple[float, float]], s: tuple[float, float], mat) -> None:
    """A solid bar along the track with a cross-section of (l, u) points, both ends closed."""
    import station_concourse as C
    middle = [sum(p[k] for p in outline) / len(outline) for k in (0, 1)]
    for k, (p, q) in enumerate(zip(outline, outline[1:] + outline[:1])):
        out = [p[n] + q[n] - middle[n] for n in (0, 1)]
        C.sheet(st, f"{name}_{k}", [(s[0], *p), (s[1], *p), (s[1], *q), (s[0], *q)], (sum(s) / 2, *out), mat)
    for k, (at, away) in enumerate(((s[0], -5.0), (s[1], 5.0))):
        C.sheet(st, f"{name}_end_{k}", [(at, *p) for p in outline], (at + away, *middle), mat)


def buffer_stop(st, M, name: str, l: float) -> None:
    """[CABCAM] [PHOTO] what ends each track: a deep olive grey beam on two tapered feet clamped to the rails, with a plate in its
    middle, a tie between the feet and a ram behind it, and a portal of square steel posts between it and the fence."""
    import station_kit as K
    back, front = BUFFER
    K.box(st, f"{name}_beam", (back, front - 0.05), (l - 1.27, l + 1.27), (0.50, 1.00), M.olive)
    K.box(st, f"{name}_face", (front - 0.05, front), (l - 1.27, l + 1.27), (0.50, 0.82), M.olive, drop="x-")
    K.box(st, f"{name}_plate", (front - 0.05, front + 0.04), (l - 0.18, l + 0.18), (0.83, 1.03), M.frame, drop="x-")
    for k, side in enumerate((-1, 1)):
        rail = l + side * GAUGE_HALF
        bar(st, f"{name}_foot_{k}", [(rail - 0.11, 0.12), (rail + 0.11, 0.12), (rail + 0.21, 0.495), (rail - 0.21, 0.495)], (back + 0.05, front - 0.10), M.olive)
        K.box(st, f"{name}_clamp_{k}", (back + 0.10, front - 0.04), (rail - 0.08, rail + 0.08), (-0.10, 0.115), M.dark, drop="z- z+")
        K.box(st, f"{name}_post_{k}", (PORTAL - 0.10, PORTAL + 0.10), (l + side * 0.92 - 0.10, l + side * 0.92 + 0.10), (-0.45, F + 1.55), M.olive, drop="z-")
    K.box(st, f"{name}_tie", (back + 0.12, back + 0.22), (l - GAUGE_HALF + 0.14, l + GAUGE_HALF - 0.14), (0.24, 0.35), M.olive, drop="y- y+")
    K.box(st, f"{name}_lintel", (PORTAL - 0.095, PORTAL + 0.095), (l - 0.82, l + 0.82), (F + 1.33, F + 1.545), M.olive, drop="y- y+")
    bar(st, f"{name}_ram", [(l + 0.09 * math.cos(a), 0.75 + 0.09 * math.sin(a)) for a in (math.tau * k / 8 for k in range(8))], (BUMPER, back), M.picket)


def fences(st, M) -> None:
    """[CABCAM] [PHOTO] steel bars across each track's end, with the boards that stand behind them, and a wet floor board."""
    import station_kit as K
    s = BUMPER - 0.12
    for k, l in enumerate(TRACKS):
        buffer_stop(st, M, f"stop_{k}", l)
        a, b = l - TRACK_HALF - 0.05, l + TRACK_HALF + 0.05
        K.box(st, f"fence_{k}_foot", (s - 0.05, s + 0.05), (a, b), (F, F + 0.09), M.steel, (2.4, 2.4), drop="z-")
        for j, u in enumerate((0.17, 1.08)):
            K.box(st, f"fence_{k}_rail_{j}", (s - 0.025, s + 0.025), (a, b), (F + u - 0.02, F + u + 0.02), M.frame)
        for j, x in enumerate(spaced(a, b, 0.12)):
            K.box(st, f"fence_{k}_bar_{j}", (s - 0.02, s + 0.02), (x - 0.008, x + 0.008), (F + 0.19, F + 1.06), M.frame, drop="z- z+")
        for j, x in enumerate((a, b)):
            K.box(st, f"fence_{k}_post_{j}", (s - 0.03, s + 0.03), (x - 0.03, x + 0.03), (F, F + 1.12), M.frame, drop="z-")
        for j, (x, top, spot) in enumerate(((l - 0.72, 1.16, "trains"), (l - 0.01, 1.04, "manners"), (l + 0.70, 1.00, "terminals"))):
            at = s - 0.22 - 0.05 * (j % 2)
            K.box(st, f"fence_{k}_board_{j}", (at - 0.02, at), (x - 0.34, x + 0.34), (F, F + top), M.picket, drop="z-")
            sign(st, M, f"fence_{k}_notice_{j}", spot, at + 0.008, x, F + top - 0.35, 0.64, 1)
    at, l = s - 0.75, 1.95
    K.box(st, "wet_board", (at - 0.02, at), (l - 0.17, l + 0.17), (F + 0.02, F + 1.32), M.dark)
    sign(st, M, "wet_face", "wet", at + 0.008, l, F + 1.09, 0.33, 1)


def guards(st, M) -> None:
    """[CABCAM] [PHOTO] beside each track's end the platform's edge is bare stone, and a glass guard stands back from it on steel posts.
    The hall's old guard stood on the edge itself, two centimetres inside the space a train needs."""
    import station_kit as K
    for k, (edge, inward) in enumerate(EDGES):
        l0, l1 = sorted((edge + inward * 0.02, edge + inward * 0.76))
        flat(st, f"stone_{k}", [(BUMPER + 0.002, l0), (GUARD_END, l0), (GUARD_END, l1), (BUMPER + 0.002, l1)], F + 0.012, M.coping, True, 2.0)
        sheet(st, f"stone_lip_{k}", (BUMPER + 0.002, edge + inward * 0.02), (GUARD_END, edge + inward * 0.02), (F, F + 0.012), M.coping, (BUMPER, edge - inward))
        l = edge + inward * GUARD_IN
        posts = [BUMPER - 0.12 + (GUARD_END - 0.05 - BUMPER + 0.12) * j / 8 for j in range(9)]
        for j, s in enumerate(posts):
            K.box(st, f"guard_{k}_post_{j}", (s - 0.03, s + 0.03), (l - 0.03, l + 0.03), (F + 0.012, F + 1.08), M.frame, drop="z- z+")
        for j, u in enumerate((0.12, 1.08)):
            half = 0.02 if j == 0 else 0.032
            K.box(st, f"guard_{k}_rail_{j}", (posts[0], posts[-1]), (l - half, l + half), (F + u - 0.02, F + u + 0.02), M.frame)
        for j, (a, b) in enumerate(zip(posts, posts[1:])):
            sheet(st, f"guard_{k}_glass_{j}", (a + 0.04, l), (b - 0.04, l), (F + 0.15, F + 1.05), M.glass, (a, 99.0), crisp=True)


def paid_side(st, M) -> None:
    """Between the buffers and the gates: a round column and a steel cabinet on each island, the hanging signs, the belts."""
    import station_kit as K
    for k, l in enumerate(COLUMN_L):
        side = 1 if l > 0 else -1
        K.cylinder(st, f"column_{k}", COLUMN_S, l, (F, CEILING), 0.55, M.column, 28)
        K.cylinder(st, f"column_{k}_foot", COLUMN_S, l, (F, F + 0.15), 0.565, M.steel, 28)
        c0, c1 = sorted((l + side * 0.75, l + side * 2.55))
        K.box(st, f"cabinet_{k}", (-15653.0, -15651.9), (c0, c1), (F + 0.08, F + 2.25), M.steel, (2.4, 2.4), drop="z-")
        K.box(st, f"cabinet_{k}_foot", (-15652.96, -15651.94), (c0 + 0.04, c1 - 0.04), (F, F + 0.08), M.dark, drop="z- z+")
        sign(st, M, f"cabinet_{k}_poster", "poster", -15651.892, (c0 + c1) / 2 - 0.3, F + 1.45, 0.62, 1)
        # amber boards before each bank, toward the outside, so that the name behind stays in sight
        s, at, u, wide = GATES + 1.2, side * 8.0, F + 3.05, 3.1
        K.box(st, f"hanging_{k}", (s - 0.08, s + 0.08), (at - wide / 2, at + wide / 2), (u - 0.23, u + 0.23), M.dark)
        sign(st, M, f"hanging_{k}_out", "way_out", s + 0.088, at, u, wide - 0.04, 1)
        sign(st, M, f"hanging_{k}_in", "to_trains", s - 0.088, at, u, wide - 0.04, -1)
        for j, d in enumerate((-1.0, 1.0)):
            K.cylinder(st, f"hanging_{k}_rod_{j}", s, at + d, (u + 0.23, CEILING), 0.014, M.frame, 6)
    posts = [(-15656.7, l) for l in (-1.7, 0.0, 1.7)]
    for k, (s, l) in enumerate(posts):
        K.cylinder(st, f"belt_post_{k}", s, l, (F, F + 0.98), 0.032, M.dark, 10, caps=True)
        K.cylinder(st, f"belt_foot_{k}", s, l, (F, F + 0.03), 0.17, M.dark, 16, caps=True)
    K.box(st, "belt", (posts[0][0] - 0.004, posts[0][0] + 0.004), (posts[0][1], posts[-1][1]), (F + 0.89, F + 0.94), M.belt)


def booth(st, M) -> None:
    """[PHOTO] the station agent's booth: eight sides, a steel base with a counter, windows, and a tall steel band over them."""
    import station_kit as K
    middle = (BOOTH_S, 0.0)

    def ring(grow: float) -> list[tuple[float, float]]:
        return [(BOOTH_S + s * grow, l * grow) for s, l in BOOTH]

    def sides(name: str, grow: float, u: tuple[float, float], mat, crisp: bool = False, tile=(2.4, 2.4)) -> None:
        pts = ring(grow)
        for k, (a, b) in enumerate(zip(pts, pts[1:] + pts[:1])):
            away = (a[0] + b[0] - middle[0], a[1] + b[1] - middle[1])
            sheet(st, f"booth_{name}_{k}", a, b, u, mat, away, tile, crisp=crisp)

    sides("base", 1.0, (F, F + BOOTH_COUNTER), M.steel)
    sides("counter", 1.06, (F + BOOTH_COUNTER, F + BOOTH_COUNTER + 0.05), M.frame)
    flat(st, "booth_counter_top", ring(1.06), F + BOOTH_COUNTER + 0.05, M.frame, True)
    flat(st, "booth_counter_under", ring(1.06), F + BOOTH_COUNTER, M.frame, False)
    sides("window", 0.985, (F + BOOTH_COUNTER + 0.05, F + BOOTH_HEAD), M.glass, True)
    for k, (s, l) in enumerate(ring(0.98)):
        K.cylinder(st, f"booth_post_{k}", s, l, (F + BOOTH_COUNTER + 0.05, F + BOOTH_HEAD), 0.035, M.frame, 8)
    sides("head", 1.03, (F + BOOTH_HEAD, F + BOOTH_TOP), M.steel)
    flat(st, "booth_head_under", ring(1.03), F + BOOTH_HEAD, M.plaster, False)
    flat(st, "booth_head_top", ring(1.03), F + BOOTH_TOP, M.dark, True)
    downlight(st, M, "booth_light", BOOTH_S, 0.0, F + BOOTH_HEAD)
    # inside, seen through the windows: a cupboard, two screens and a chair's back
    K.box(st, "booth_cupboard", (BOOTH_S - 0.35, BOOTH_S + 0.35), (-0.55, 0.55), (F + BOOTH_COUNTER + 0.05, F + 1.75), M.plaster, drop="z-")
    for k, (s, l) in enumerate(((-1.25, 0.4), (1.25, -0.4))):
        K.box(st, f"booth_monitor_{k}", (BOOTH_S + s - 0.03, BOOTH_S + s + 0.03), (l - 0.27, l + 0.27), (F + 1.18, F + 1.52), M.dark)
        K.box(st, f"booth_stand_{k}", (BOOTH_S + s - 0.05, BOOTH_S + s + 0.05), (l - 0.05, l + 0.05), (F + BOOTH_COUNTER + 0.05, F + 1.18), M.dark, drop="z- z+")
    back, front = BOOTH_S - 2.1 * 1.03, BOOTH_S + 2.1 * 1.03
    K.box(st, "booth_screen", (back - 0.07, back), (-0.88, 0.88), (F + 2.56, F + 3.58), M.dark, drop="x+")
    sign(st, M, "booth_screen_face", "screen", back - 0.078, 0.0, F + 3.07, 1.62, -1)
    for k, (s, face) in enumerate(((front, 1), (BOOTH_S - 2.1, -1))):
        u = F + (2.75 if face > 0 else 0.72)
        K.box(st, f"booth_plate_{k}", tuple(sorted((s, s + face * 0.02))), (-0.62, 0.62), (u - 0.12, u + 0.12), M.dark, drop="x-" if face > 0 else "x+")
        sign(st, M, f"booth_plate_{k}_face", "agent", s + face * 0.028, 0.0, u, 1.24, face, 0.24)
    # closes the line to the gate cabinets at both sides, as high as the gates' glass
    for k, side in enumerate((-1, 1)):
        a, b = sorted((side * 1.905, side * (GAP_HALF - 0.012)))
        K.box(st, f"booth_filler_{k}", (GATES - 0.12, GATES + 0.12), (a, b), (F, F + 1.83), M.steel, (2.4, 2.4), drop="z-")


def unpaid_side(st, M) -> None:
    """Between the gates and the doors: machines in the side wall, columns, a map case, A-frame boards, bins."""
    import station_kit as K
    for k, l in enumerate(COLUMN_L):
        K.cylinder(st, f"door_column_{k}", BAND - 1.0, l + (0.55 if l > 0 else -0.55), (F, SOFFIT), 0.42, M.column, 24)
    for k, s in enumerate((-15663.2, -15664.4, -15665.6, -15666.8, -15668.4)):
        spot = "machine" if k < 4 else "change"
        K.box(st, f"machine_{k}", (s - 0.50, s + 0.50), (SIDE_L - 0.42, SIDE_L), (F, F + 1.98), M.steel, (2.4, 2.4), drop="z- y+")
        sheet(st, f"machine_{k}_front", (s - 0.46, SIDE_L - 0.428), (s + 0.46, SIDE_L - 0.428), (F + 0.06, F + 1.94), M.signs, (s, 0.0), uv=SPOTS[spot].uv(), crisp=True)
    K.box(st, "tickets_board", (-15666.5, -15663.5), (SIDE_L - 0.14, SIDE_L), (F + 2.22, F + 2.60), M.dark, drop="y+")
    sheet(st, "tickets_face", (-15666.5, SIDE_L - 0.148), (-15663.5, SIDE_L - 0.148), (F + 2.22, F + 2.60), M.signs, (-15665.0, 0.0), uv=SPOTS["tickets"].uv(), crisp=True)
    sheet(st, "side_map", (-15671.0, SIDE_L - 0.01), (-15669.9, SIDE_L - 0.01), (F + 0.75, F + 2.38), M.signs, (-15670.4, 0.0), uv=SPOTS["map"].uv(), crisp=True)
    # the map case near the windows
    s, l = -15666.4, -8.3
    K.box(st, "case", (s - 0.10, s + 0.10), (l - 0.75, l + 0.75), (F + 0.25, F + 2.30), M.frame)
    for k, d in enumerate((-0.65, 0.65)):
        K.box(st, f"case_leg_{k}", (s - 0.05, s + 0.05), (l + d - 0.05, l + d + 0.05), (F, F + 0.25), M.frame, drop="z- z+")
    for face in (1, -1):
        sign(st, M, f"case_head_{face}", "information", s + face * 0.108, l, F + 2.12, 1.36, face, 0.32)
        sign(st, M, f"case_map_{face}", "map", s + face * 0.108, l - 0.02, F + 1.10, 1.02, face)
    for k, (s, l) in enumerate(((-15667.2, -1.0), (-15667.5, 0.0), (-15667.2, 1.0))):
        a_frame(st, M, f"stand_{k}", s, l)
    for k, (s, l) in enumerate(((-15669.2, SIDE_L - 0.45), (-15670.8, -9.5), (-15656.0, 9.3))):
        K.cylinder(st, f"bin_{k}", s, l, (F, F + 0.86), 0.28, M.steel, 18)
        K.cylinder(st, f"bin_{k}_lid", s, l, (F + 0.86, F + 1.0), 0.29, M.green, 18, caps=True)


def a_frame(st, M, name: str, s: float, l: float) -> None:
    """[PHOTO] a white folding board that stands on the floor, with the same notice on both sides."""
    import bmesh
    import station_kit as K
    wide, high, foot, head = 0.62, 1.05, 0.30, 0.03
    for face in (1, -1):
        for part, inset, out, mat, uv in (("board", 0.0, 0.0, M.picket, (0, 0, 1, 1)), ("notice", 0.04, 0.008, M.signs, SPOTS["stand"].uv())):
            def at(w: float, t: float, inset=inset, out=out, face=face) -> tuple[float, float, float]:
                h = inset + t * (high - 2 * inset)
                return (st.x(s + face * (foot + (head - foot) * h / high + out)), l + w * (wide / 2 - inset), F + 0.01 + h)
            u0, v0, u1, v1 = uv
            bm = bmesh.new()
            layer = bm.loops.layers.uv.new("UVMap")
            corners = ((-face, 0, u0, v0), (face, 0, u1, v0), (face, 1, u1, v1), (-face, 1, u0, v1))  # the reader's left is at smaller l for a face toward the trains
            f = bm.faces.new([bm.verts.new(at(w, t)) for w, t, _, _ in corners])
            for loop, (_, _, x, y) in zip(f.loops, corners):
                loop[layer].uv = (x, y)
            bm.normal_update()
            if f.normal.x * face < 0:
                f.normal_flip()
            K.mesh_object(st, f"{name}_{part}_{face}", bm, [mat], part == "notice")


def door_wall(st, M) -> None:
    """[PHOTO] four bays of sliding glass doors in aluminium frames between brushed steel pillars, with boards over them."""
    import station_kit as K
    s, top = DOORS, F + DOOR_HIGH
    edges = [BAYS[0] - BAY_WIDE / 2 - PILLAR] + [b + BAY_WIDE / 2 for b in BAYS]
    for k, l in enumerate(edges):
        K.box(st, f"pillar_{k}", (s - 0.25, s + 0.10), (l, min(l + PILLAR, SIDE_L - 0.005)), (F, F + 2.75), M.steel, (2.4, 2.4), drop="z- z+")
    sheet(st, "door_corner", (s, WALL_R), (s, edges[0]), (F, SOFFIT), M.charcoal, (GATES, 0.0), (3.0, 2.1))
    sheet(st, "over_out", (s + 0.10, edges[0]), (s + 0.10, SIDE_L), (F + 2.75, SOFFIT), M.charcoal, (GATES, 0.0), (3.0, 2.1))
    sheet(st, "over_in", (s - 0.25, edges[0]), (s - 0.25, SIDE_L), (F + 2.75, LOBBY_HIGH), M.white, (LOBBY_END, 0.0), (3.0, 1.8))
    flat(st, "over_under", [(s - 0.25, edges[0]), (s + 0.10, edges[0]), (s + 0.10, SIDE_L), (s - 0.25, SIDE_L)], F + 2.75, M.dark, False)
    for k, l in enumerate(BAYS):
        a, b = l - BAY_WIDE / 2, l + BAY_WIDE / 2
        K.box(st, f"door_{k}_head", (s - 0.14, s + 0.06), (a, b), (top, top + HEAD), M.frame, drop="y- y+")
        K.box(st, f"door_{k}_eye", (s + 0.06, s + 0.10), (l - 0.13, l + 0.13), (top + 0.06, top + 0.12), M.dark, drop="x-")
        for face, spot, at in ((1, "welcome", s + 0.10), (-1, "city", s - 0.25)):
            K.box(st, f"door_{k}_board_{face}", tuple(sorted((at, at + face * 0.05))), (a + 0.1, b - 0.1), (F + 2.70, F + 3.16), M.dark, drop="x-" if face > 0 else "x+")
            sign(st, M, f"door_{k}_words_{face}", spot, at + face * 0.058, l, F + 2.93, BAY_WIDE - 0.2, face, 0.46)
        leaves(st, M, f"door_{k}", l, l in OPEN_BAYS)
    for k, l in enumerate((-5.0, 5.0)):
        K.box(st, f"exit_{k}", (s + 1.2, s + 1.26), (l - 0.22, l + 0.22), (SOFFIT - 0.26, SOFFIT - 0.03), M.dark)
        sign(st, M, f"exit_{k}_face", "exit_green", s + 1.268, l, SOFFIT - 0.145, 0.42, 1)
        sign(st, M, f"hours_{k}", "hours", s - 0.258, l, F + 1.55, 0.60, -1)


def leaves(st, M, name: str, l: float, open_: bool) -> None:
    """Four leaves; the two in the middle stand behind the outer two when the doors are open."""
    import station_kit as K
    wide = BAY_WIDE / 4
    for j in range(4):
        slides = j in (1, 2)
        s = DOORS - (0.09 if slides else 0.0)
        a = l - BAY_WIDE / 2 + wide * j + (wide * 0.92 * (-1 if j == 1 else 1) if slides and open_ else 0.0)
        a, b = a + 0.004, a + wide - 0.004
        for k, (x0, x1, u0, u1) in enumerate(((a, a + 0.07, 0.01, DOOR_HIGH), (b - 0.07, b, 0.01, DOOR_HIGH), (a + 0.07, b - 0.07, 0.01, 0.26),
                                              (a + 0.07, b - 0.07, 0.98, 1.07), (a + 0.07, b - 0.07, DOOR_HIGH - 0.10, DOOR_HIGH))):
            K.box(st, f"{name}_leaf_{j}_{k}", (s - 0.025, s + 0.025), (x0, x1), (F + u0, F + u1), M.frame, drop="z- z+" if k < 2 else "y- y+")
        sheet(st, f"{name}_glass_{j}", (s, a + 0.07), (s, b - 0.07), (F + 0.26, F + DOOR_HIGH - 0.10), M.glass, (GATES, l), crisp=True)


def lobby(st, M) -> None:
    """[PHOTO] the white lobby behind the doors, and the corridor it opens into."""
    import station_kit as K
    s0, s1 = LOBBY_END, DOORS - 0.25
    here = ((s0 + s1) / 2, 0.0)
    for side in (-1, 1):
        a, b = (s1, side * LOBBY_L), (s0, side * MOUTH)
        sheet(st, f"lobby_wall_{side}", a, b, (F, LOBBY_HIGH), M.white, here, (3.0, 1.8))
        sheet(st, f"lobby_foot_{side}", *((p[0], p[1] - side * 0.012) for p in (a, b)), (F, F + 0.12), M.frame, here)
        sheet(st, f"mouth_{side}", (s0, side * MOUTH), (CORRIDOR[1], side * MOUTH), (F, MOUTH_HIGH), M.white, (s0 - 0.3, 0.0), (3.0, 1.8))
    along = lambda t, off: (s1 + (s0 - s1) * t - off * 0.44, LOBBY_L + (MOUTH - LOBBY_L) * t - off * 0.9)  # noqa: E731  a point on the l > 0 wall, off it by `off`
    sheet(st, "service_door_gap", along(0.34, 0.030), along(0.62, 0.030), (F, F + 2.22), M.dark, here)
    for k, (t0, t1) in enumerate(((0.345, 0.4775), (0.4825, 0.615))):
        sheet(st, f"service_door_{k}", along(t0, 0.040), along(t1, 0.040), (F + 0.02, F + 2.18), M.plaster, here)
    sheet(st, "service_handle", along(0.465, 0.052), along(0.474, 0.052), (F + 0.98, F + 1.12), M.dark, here)
    # the lintel, its board, and the ceiling with a skylight
    sheet(st, "lintel", (s0, -MOUTH), (s0, MOUTH), (MOUTH_HIGH, LOBBY_HIGH), M.white, here, (3.0, 1.8))
    flat(st, "lintel_under", [(s0, -MOUTH), (s0, MOUTH), (CORRIDOR[1], MOUTH), (CORRIDOR[1], -MOUTH)], MOUTH_HIGH, M.plaster, False)
    K.box(st, "airport_board", (s0, s0 + 0.08), (-2.9, 2.9), (F + 2.92, F + 3.42), M.dark, drop="x-")
    sign(st, M, "airport_face", "airport", s0 + 0.088, 0.0, F + 3.17, 5.76, 1, 0.49)
    sky = ((LOBBY_END + 0.9, LOBBY_END + 4.2), (-3.4, 3.4))
    wide = lambda s: MOUTH + (LOBBY_L - MOUTH) * (s - s0) / (s1 - s0)  # noqa: E731  half of the lobby at s
    (a, b), (c, d) = sky
    for name, plan in (("near", [(b, -wide(b)), (b, wide(b)), (s1, LOBBY_L), (s1, -LOBBY_L)]), ("far", [(s0, -MOUTH), (s0, MOUTH), (a, wide(a)), (a, -wide(a))]),
                       ("left", [(a, d), (a, wide(a)), (b, wide(b)), (b, d)]), ("right", [(a, c), (a, -wide(a)), (b, -wide(b)), (b, c)])):
        flat(st, f"lobby_ceiling_{name}", plan, LOBBY_HIGH, M.plaster, False)
    up = LOBBY_HIGH + 0.55
    corners = [(a, c), (b, c), (b, d), (a, d)]
    for k, (p, q) in enumerate(zip(corners, corners[1:] + corners[:1])):
        sheet(st, f"skylight_side_{k}", p, q, (LOBBY_HIGH, up), M.plaster, ((a + b) / 2, 0.0))
    flat(st, "skylight", corners, up, M.daylight, False, crisp=True)
    for k, s in enumerate(spaced(a, b, 1.1)[:-1]):
        K.box(st, f"skylight_bar_{k}", (s + 0.52, s + 0.60), (c, d), (up - 0.16, up - 0.01), M.picket, drop="y- y+ z+")
    for k, (s, l) in enumerate((s, l) for s in (-15672.8, LOBBY_END + 0.4) for l in (-4.5, -1.5, 1.5, 4.5)):
        downlight(st, M, f"lobby_light_{k}", s, l, LOBBY_HIGH)
    corridor(st, M)


def corridor(st, M) -> None:
    """A dimmer passage across the end, with lines of light and three pictures. It goes on round the corner at l < 0."""
    import station_kit as K
    s0, s1 = CORRIDOR
    l0, l1 = CORRIDOR_L
    here = ((s0 + s1) / 2, 0.0)
    flat(st, "corridor_ceiling", [(s0, l0), (s1, l0), (s1, l1), (s0, l1)], CORRIDOR_HIGH, M.dim, False)
    sheet(st, "corridor_back", (s0, l0), (s0, l1), (F, CORRIDOR_HIGH), M.white, here, (3.0, 1.8))
    sheet(st, "corridor_side", (s0, l1), (s1, l1), (F, CORRIDOR_HIGH), M.white, here, (3.0, 1.8))
    sheet(st, "corridor_turn", (s0, l0), (s1, l0), (F, CORRIDOR_HIGH), M.white, here, (3.0, 1.8))
    for k, (a, b) in enumerate(((l0, -MOUTH), (MOUTH, l1))):
        sheet(st, f"corridor_front_{k}", (s1, a), (s1, b), (F, CORRIDOR_HIGH), M.white, here, (3.0, 1.8))
    sheet(st, "corridor_front_top", (s1, -MOUTH), (s1, MOUTH), (MOUTH_HIGH, CORRIDOR_HIGH), M.white, here, (3.0, 1.8))
    sheet(st, "corridor_foot", (s0 + 0.012, l0), (s0 + 0.012, l1), (F, F + 0.12), M.frame, here)
    for k, l in enumerate((-3.3, 0.0, 3.3)):
        K.box(st, f"picture_{k}", (s0, s0 + 0.05), (l - 1.28, l + 1.28), (F + 0.72, F + 2.48), M.dark, drop="x-")
        sign(st, M, f"picture_{k}_face", f"picture_{k}", s0 + 0.058, l, F + 1.60, 2.4, 1)
    for k, l in enumerate((-7.6, -4.4, -1.5, 1.5, 4.4)):
        K.box(st, f"corridor_line_{k}", (s0 + 0.6, s1 - 0.4), (l - 0.05, l + 0.05), (CORRIDOR_HIGH - 0.03, CORRIDOR_HIGH - 0.004), M.lamp, crisp=True, drop="z+")


def bake_lights(st) -> None:
    """Lamps for the bake only: the downlights, daylight from the hall's windows and the skylight, the corridor's lines."""
    import station_kit as K
    for s in (-15649.6, -15652.4, -15658.0, -15661.2, -15664.6):
        for l in spaced(WALL_R + 0.6, SIDE_L, 3.4):
            K.bake_lamp(st, f"L_down_{s:.0f}_{l:.0f}", "POINT", (st.x(s), l, CEILING - 0.12), 60.0, WARM, shadow_soft_size=0.12)
    for s in (-15667.2, -15669.9):
        for l in spaced(WALL_R + 0.6, SIDE_L, 2.5):
            K.bake_lamp(st, f"L_soffit_{s:.0f}_{l:.0f}", "POINT", (st.x(s), l, SOFFIT - 0.12), 32.0, WARM, shadow_soft_size=0.12)
    for name, l, turn, s, long in (("r", WALL_R + 0.25, -1, (-15671.0, BUMPER), 23.0), ("l", WALL_L - 0.25, 1, (SIDE_FROM, BUMPER), 13.4)):
        lamp = K.bake_lamp(st, f"L_window_{name}", "AREA", (st.x(sum(s) / 2), l, 3.4), 62.0 * long, DAY, shape="RECTANGLE", size=long, size_y=3.6)
        lamp.rotation_euler = (turn * math.pi / 2, 0.0, 0.0)  # a lamp shines down until it is turned: toward the middle of the hall
    K.bake_lamp(st, "L_skylight", "AREA", (st.x(LOBBY_END + 2.55), 0.0, LOBBY_HIGH + 0.45), 400.0, DAY, shape="RECTANGLE", size=3.1, size_y=6.6)
    for s in (-15672.8, LOBBY_END + 0.4):
        for l in (-4.5, -1.5, 1.5, 4.5):
            K.bake_lamp(st, f"L_lobby_{s:.0f}_{l:.0f}", "POINT", (st.x(s), l, LOBBY_HIGH - 0.12), 20.0, WARM, shadow_soft_size=0.12)
    for l in (-7.6, -4.4, -1.5, 1.5, 4.4):
        K.bake_lamp(st, f"L_corridor_{l:.0f}", "POINT", (st.x(sum(CORRIDOR) / 2), l, CORRIDOR_HIGH - 0.12), 26.0, WARM, shadow_soft_size=0.1)
    K.bake_lamp(st, "L_booth", "POINT", (st.x(BOOTH_S), 0.9, F + BOOTH_HEAD - 0.12), 35.0, WARM, shadow_soft_size=0.12)


def hall_round_it(st) -> None:
    """The hall's gates, walls and columns as a plain grey shape: they throw their shadows into the bake and are never exported."""
    import bpy
    import numpy as np
    path = os.environ.get("SHADE")
    if not path:
        return
    tris = np.load(path).reshape(-1, 3).astype(float)
    tris[:, 0] -= st.s0
    mesh = bpy.data.meshes.new("hall round it")
    mesh.from_pydata(tris.tolist(), [], np.arange(len(tris)).reshape(-1, 3).tolist())
    mat = bpy.data.materials.new("hall round it")
    mat.diffuse_color = (0.45, 0.45, 0.44, 1.0)
    mesh.materials.append(mat)
    obj = bpy.data.objects.new("hall round it", mesh)
    obj.parent = st.root  # the track is straight and level here, so the shape needs no bending
    bpy.context.scene.collection.objects.link(obj)
    log(f"{len(tris) // 3} triangles of the hall shade the bake")


def build():
    import station_kit as K
    K.reset_datablocks(KEY, NAME)
    st = K.Station(KEY, NAME, CHUNKS[0], CHUNKS[-1], centerline=CENTERLINE)
    M = materials()
    for part in (shell, name_band, fences, guards, paid_side, booth, unpaid_side, door_wall, lobby):
        part(st, M)
    bake_lights(st)
    hall_round_it(st)
    log(f"modelled {len(st.coll.objects)} objects")
    return st


def run(argv: list[str]) -> None:
    import bpy
    import station_details as D
    import station_kit as K
    bpy.ops.wm.read_factory_settings(use_empty=True)
    st = build()
    chunks = K.bake_chunks(st, list(CHUNKS), ROOT / "data" / "stations" / KEY / "bake", bake="--no-bake" not in argv,
                           size=2048, samples=64, blur=4, bend=True, merge=True, light_only=True, min_used=0.15)
    trial = os.environ.get("EXPORT_DIR")
    glb = Path(trial or ROOT / "assets" / "sf" / "stations") / f"{GLB_NAME}.glb"
    res = K.export_glb(chunks, glb, D.JPEG_QUALITY)
    assert res["triangles"] < 60_000, res  # the model's budget
    if not trial:
        (ROOT / "assets" / "sf" / "models.d" / f"station_{GLB_NAME}.json").write_text(json.dumps(
            {"url": f"sf/stations/{GLB_NAME}.glb", "kind": "station", "route": "red", "name": NAME, "s0": CHUNKS[0], "s1": CHUNKS[-1]}, indent=1) + "\n")
    log(f"wrote {glb}: {json.dumps(res)}")


def check() -> None:
    """Plain Python: the parts fit between one another and inside the station building."""
    assert TERMINAL_FACE < CORRIDOR[0] < CORRIDOR[1] < LOBBY_END < DOORS < BAND < SIDE_FROM < GATES < BUMPER
    assert max(l for _, l in BOOTH) < GAP_HALF and F + BOOTH_TOP < CEILING - 0.38 < CEILING
    assert BAYS[0] - BAY_WIDE / 2 - PILLAR > WALL_R and BAYS[-1] + BAY_WIDE / 2 < SIDE_L
    assert all(abs(b - a - BAY_WIDE - PILLAR) < 1e-9 for a, b in zip(BAYS, BAYS[1:]))
    assert DOOR_HIGH + HEAD <= 2.75 and F + 3.16 < SOFFIT and MOUTH_HIGH < CORRIDOR_HIGH < LOBBY_HIGH
    assert GUARD_IN - 0.032 > 0.05  # clear of a train
    assert BUMPER < PORTAL - 0.10 and PORTAL + 0.10 < BUFFER[0] < BUFFER[1] < GUARD_END
    assert MOUTH < min(CORRIDOR_L[1], -CORRIDOR_L[0]) and CORRIDOR_L[0] > WALL_R and LOBBY_L < SIDE_L
    points = spaced(0.0, 10.0, 3.4)
    assert len(points) == 3 and abs(points[0] - (10.0 - points[-1])) < 1e-9
    print("build_station_sfo_concourse self-check passed")


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        check()
    else:
        run(sys.argv)
