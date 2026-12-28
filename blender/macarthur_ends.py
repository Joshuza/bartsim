"""What stands on MacArthur's open platforms and at their ends: the arrow pads behind the warning strip, the
stands with two red boards, the steel cabinets, the concrete end walls with their gates and notices, the red EXIT boards,
BART's old mark at the south end, the pale pipe between tracks 3 and 4, and the red quarry tiles at the heads of the stairs.
build_station_macarthur.py calls these.

Frame as the station: s along the track toward Richmond, l metres left of track 1, u metres above its rail.

Sources, all in data/reference (private, looked at only):
  [2018] Commons, "Antioch bound train at MacArthur station, June 2018": round seats, bins, stands and cabinet.
  [2019] YouTube YXDxyeiZ1Mc, September 2019, from the south end of the west platform: the pads, the end walls, the mark, the pipe.
  [2023] Commons, "Yellow Line train at MacArthur station, July 2023": the pads and the unbroken yellow strip.
  [2025] Commons, "Southbound trains at MacArthur station": the quarry tiles.
  [2026] YouTube 7wOTtEzvqhg, February 2026: the north end; Commons, "Platforms 2 and 4 of MacArthur station (July 2026)".
  [GUESS] sizes, read by eye against the 0.61 m strip and the 3.2 m cars.
"""
from __future__ import annotations

import math

import station_kit as K
import station_open as O

PLAT, DECK = 1.07, -0.45  # as build_station_macarthur
PAD_LONG, PAD_DEEP, PAD_BAR = 1.5, 0.45, 0.06  # [2023][2026]
PAD_GAP = 0.23  # [2023] the red tile line lies between the strip and the pad
PAD_UP = (0.010, 0.016)  # the pad and its paint over the floor, as station_details.DECAL_UP
ARROWS = ((-0.48, 45.0), (-0.16, 0.0), (0.16, 0.0), (0.48, -45.0))  # [2019][2023] along the pad, and how far each turns from straight inward
PIPE_L, PIPE_U, PIPE_R = 14.08, -0.15, 0.19  # [2026] close behind the frame's posts, clear of track 3's third rail at 13.8
WALL_HIGH, WALL_HALF = 1.15, 0.08  # [2019] the end walls
GATE = (2.4, 3.6)  # the emergency steps' width from the island's middle (macarthur_platform.end_steps)
FLOOR_LONG, FLOOR_DEEP, TILE_LINE = 7.46, 3.73, 0.19  # floor.jpg: metres along and across it, and its red line at the top row (proc_macarthur)
COLUMNS = 12  # of posters.jpg: eight posters, the map over two, then two of small panels (proc_macarthur.posters)
PANELS = {"map": (8, 0.0, 10, 1.0), "danger": (10, 0.5, 11, 1.0), "help": (10, 0.0, 11, 0.5),
          "schedule": (11, 2 / 3, 12, 1.0), "mark": (11, 1 / 3, 12, 2 / 3), "exit": (11, 0.0, 12, 1 / 3)}


def panel(st: K.Station, M, name: str, which: str, s: float, l: float, u: tuple[float, float], wide: float, facing: int, across: bool) -> None:
    """A printed panel with its middle at (s, l): across the platform, looking to facing * s, or along it, looking to facing * l."""
    k0, v0, k1, v1 = PANELS[which]
    if across:  # looking at a face that looks to +s, +l is at the reader's right
        corner, side = (st.x(s), l - facing * wide / 2, u[1]), (0.0, facing * wide, 0.0)
    else:
        corner, side = (st.x(s + facing * wide / 2), l, u[1]), (-facing * wide, 0.0, 0.0)
    K.picture(st, name, corner, side, (0.0, 0.0, u[0] - u[1]), M.posters, uv=(k0 / COLUMNS, v0, k1 / COLUMNS, v1))


def _paint(st: K.Station, name: str, quads: list[list[tuple[float, float]]], u: float, mat) -> None:
    """Flat (s, l) shapes on the floor as one object, faces up."""
    import bmesh
    bm = bmesh.new()
    for quad in quads:
        face = bm.faces.new([bm.verts.new((st.x(s), l, u)) for s, l in quad])
        face.normal_update()
        if face.normal.z < 0:
            face.normal_flip()
    K.uv_box(bm)
    K.mesh_object(st, name, bm, [mat])


def pads(st: K.Station, M, name: str, doors: list[float], inner: float, inward: int) -> None:
    """[2019][2023][2026] a grey pad on the concrete at every door mark: white bars at its ends and four arrows that lead
    riders away from the train. inner: the strip's inner edge; inward: the l direction into the platform."""
    near = inner + inward * PAD_GAP
    middle = near + inward * PAD_DEEP / 2
    box = lambda s0, s1, l0, l1: [(s0, l0), (s1, l0), (s1, l1), (s0, l1)]  # noqa: E731
    for k, door in enumerate(doors):
        half = PAD_LONG / 2
        _paint(st, f"{name}_{k}", [box(door - half, door + half, near, near + inward * PAD_DEEP)], PLAT + PAD_UP[0], M.pad)
        ink = [box(door + e * half - e * PAD_BAR, door + e * half, near, near + inward * PAD_DEEP) for e in (-1, 1)]
        for along, turn in ARROWS:
            c, n = math.cos(math.radians(turn)), math.sin(math.radians(turn))
            at = lambda x, y: (door + along + x * c - y * n, middle + inward * (x * n + y * c))  # noqa: B023, E731
            ink.append([at(-0.016, -0.12), at(0.016, -0.12), at(0.016, 0.02), at(-0.016, 0.02)])
            ink.append([at(-0.09, 0.02), at(0.09, 0.02), at(0.0, 0.13)])
        _paint(st, f"{name}_ink_{k}", ink, PLAT + PAD_UP[1], M.pad_ink)


def led_pair(st: K.Station, M, name: str, s: float, l: float) -> None:
    """[2018][2019][2023] two slim posts on low blocks carry a wide pale beam across the platform, a red board under each of its ends."""
    for k, d in enumerate((-1, 1)):
        K.box(st, f"{name}_foot_{k}", (s - 0.16, s + 0.16), (l + d * 0.38 - 0.16, l + d * 0.38 + 0.16), (PLAT, PLAT + 0.12), M.fascia, drop="z-")
        K.box(st, f"{name}_post_{k}", (s - 0.045, s + 0.045), (l + d * 0.38 - 0.045, l + d * 0.38 + 0.045), (PLAT + 0.12, PLAT + 3.3), M.pole, drop="z- z+")
        O.led_board(st, M, f"{name}_board_{k}", s, tuple(sorted((l + d * 1.65, l + d * 3.05))), PLAT + 2.88, PLAT + 3.3)
    K.box(st, f"{name}_beam", (s - 0.17, s + 0.17), (l - 3.1, l + 3.1), (PLAT + 3.3, PLAT + 3.46), M.beam_pale)
    K.box(st, f"{name}_beam_edge", (s - 0.18, s + 0.18), (l - 3.11, l + 3.11), (PLAT + 3.27, PLAT + 3.31), M.trim)


def cabinet(st: K.Station, M, name: str, s: float, l: float) -> None:
    """[2018][2019][2023] a plain stainless cabinet as high as a person."""
    K.box(st, f"{name}_foot", (s - 0.27, s + 0.27), (l - 0.27, l + 0.27), (PLAT, PLAT + 0.08), M.fascia, drop="z-")
    K.box(st, f"{name}_body", (s - 0.25, s + 0.25), (l - 0.25, l + 0.25), (PLAT + 0.08, PLAT + 1.80), M.steel, drop="z-")


def end_wall(st: K.Station, M, name: str, end: float, d: int, l: tuple[float, float], mid: float, t: int) -> None:
    """[2019][2026] the concrete wall across a platform's end. A steel gate with DANGER on it closes the way to the
    emergency steps. d: which way is off the platform; t: as macarthur_platform.end_steps."""
    s, top = end - d * 0.1, PLAT + WALL_HIGH
    g0, g1 = sorted((mid - t * GATE[0], mid - t * GATE[1]))
    span = (s - WALL_HALF, s + WALL_HALF)
    for k, part in enumerate(((l[0], g0), (g1, l[1]))):
        K.box(st, f"{name}_{k}", span, part, (PLAT, top), M.fascia, (3.0, 1.5), drop="z-")
    K.box(st, f"{name}_gate", (s - 0.03, s + 0.03), (g0 + 0.03, g1 - 0.03), (PLAT + 0.08, top - 0.05), M.gate)
    panel(st, M, f"{name}_danger", "danger", s - d * 0.036, (g0 + g1) / 2, (PLAT + 0.55, PLAT + 0.97), 0.56, -d, True)
    panel(st, M, f"{name}_help", "help", s - d * (WALL_HALF + 0.006), mid + t * 2.9, (PLAT + 0.38, PLAT + 1.02), 0.85, -d, True)


def exit_board(st: K.Station, M, name: str, s: float, l: float) -> None:
    """[2026] the red EXIT board on a post that stands on the north wall, for people who look north."""
    foot, low = PLAT + WALL_HIGH, PLAT + 2.55
    K.box(st, f"{name}_post", (s - 0.03, s + 0.03), (l - 0.03, l + 0.03), (foot, low), M.pole, drop="z- z+")
    K.box(st, f"{name}_board", (s - 0.03, s + 0.03), (l - 0.48, l + 0.48), (low, low + 0.30), M.exit_red)
    panel(st, M, f"{name}_words", "exit", s - 0.037, l, (low + 0.01, low + 0.29), 0.92, -1, True)


def old_mark(st: K.Station, M, s: float, l: float) -> None:
    """[1998][2019] the BART sign, plain letters in a rounded cream box on a post beyond the east platform's south end, read from both sides."""
    low, high = 3.75, 4.55
    K.box(st, "mark_post", (s - 0.05, s + 0.05), (l - 0.05, l + 0.05), (DECK, low), M.pole, drop="z- z+")
    K.box(st, "mark_box", (s - 0.14, s + 0.14), (l - 0.58, l + 0.58), (low, high), M.cream)
    for f in (-1, 1):
        panel(st, M, f"mark_face_{f}", "mark", s + f * 0.148, l, (low + 0.05, high - 0.05), 1.05, f, True)


def pipe(st: K.Station, M, s: tuple[float, float]) -> None:
    """[1998][2019][2023][2026] the thick pale pipe that lies beside the frame between tracks 3 and 4, on low blocks. Only
    its upper half is drawn: nobody sees under it."""
    arc = [(PIPE_L + PIPE_R * math.cos(math.pi * k / 7), PIPE_U + PIPE_R * math.sin(math.pi * k / 7)) for k in range(8)]
    K.sweep(st, "pipe", [(round(l, 4), round(u, 4)) for l, u in arc], *s, M.pipe, (PIPE_L, 3.0))
    K.array(K.box(st, "pipe_block", (s[0] + 1.0, s[0] + 1.25), (PIPE_L - PIPE_R + 0.01, PIPE_L + PIPE_R - 0.01), (DECK, PIPE_U + 0.02), M.trim, drop="z-"),
            int((s[1] - s[0] - 1.5) / 6.1), 6.1)
    for k, x in enumerate(s):  # a block closes each end
        a = x if k == 0 else x - 0.4
        K.box(st, f"pipe_end_{k}", (a, a + 0.4), (PIPE_L - PIPE_R, PIPE_L + PIPE_R), (DECK, PIPE_U + PIPE_R + 0.02), M.fascia, drop="z-")


def quarry(st: K.Station, M, name: str, s: tuple[float, float], l: tuple[float, float]) -> None:
    """[2025] red quarry tiles laid over the floor: rows along the track, taken from the red line in the floor's own picture."""
    rows = max(1, round((l[1] - l[0]) / 0.205))
    deep = (l[1] - l[0]) / rows
    uv = (0.0, 1.0 - TILE_LINE / FLOOR_DEEP, (s[1] - s[0]) / FLOOR_LONG, 1.0)
    for k in range(rows):
        far = l[0] + (k + 1) * deep - 0.006
        K.picture(st, f"{name}_{k}", (st.x(s[0]), far, PLAT + PAD_UP[0]), (s[1] - s[0], 0.0, 0.0), (0.0, 0.012 - deep, 0.0), M.brick, uv=uv)
