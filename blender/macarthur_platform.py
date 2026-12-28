"""What stands on and over MacArthur's two platforms: the blocks at the canopy's ends, the glazed waiting rooms,
bins, boards, the roofs' steel, the control tower, the service houses and the steps at the platform ends. build_station_macarthur.py calls these; the ways down are in macarthur_hall.py.

Frame as the station: s along the track toward Richmond, l metres left of track 1, u metres above its rail.

Sources:
  [OSM]    data/osm/stations/macarthur.json: the tower (way 1076895091) s 25286 to 25289, l 12.2 to 16.5, with a
           walk and a ladder to the roof of the west island; the service houses s 25316 to 25319; the emergency
           steps at both ends of both platforms, going down across the platform.
  [LIDAR]  USGS 3DEP, 2021 (1.45 m added to its l): roofs flat, 4.9 m over the rail; two thin girders along each
           roof, 3.1 m in from its edges, 5.55 m up; the portal beams over them to 6.1; the tower's roof 8.36; a
           hatch at s 25200.3 to 25203.2 and the elevator's box at s 25240.5 to 25246.7, both 5.8 m up and
           2.5 m wide; the service houses' roofs 5.43.
  [CABCAM] BART's 2025 Cab Cam: Red Line (yYVpPqd66FA, 329 to 336 s), Yellow Line both ways (2KqdAlQvj1A, 288 s;
           A0pzxLuFbIs, 317 to 319 s): blue panels on the outer faces of the end blocks, blue doors toward the
           tracks, a map case and notices on the faces under the canopy; glazed rooms with a bench along them
           between the wells; square stone bins with a raised steel lid; the steel beams are I sections; posters
           between tracks 3 and 4 and on the east wall; the tower is brown with a wide flat roof; the service
           house is cream with a blue door under a small brown roof.
  [PHOTO]  Commons, "MacArthur BART Station platform": the glazed rooms have cream frames.
  [GUESS]  sizes not listed above.
"""
from __future__ import annotations

import macarthur_ends as E
import macarthur_hall as H
import station_concourse as C
import station_doors as W
import station_fittings as S
import station_kit as K
import station_open as O

PLAT, DECK = H.PLAT, H.DECK
NAME = "MacArthur"
BLOCK_HALF = (1.4, 1.5)  # [CABCAM] the end blocks: half the length (332.3 s) and half the width (faces 4.66 m from track 1)
ROOM_GAP, ROOM_HALF, ROOM_HIGH = (0.5, 5.2), 1.0, 2.4  # a waiting room: clear of the escalator's well [PHOTO, August 2019] and of the stair's, half its width, its height
TOWER = ((25286.0, 25288.7), (12.8, 15.9), (6.0, 8.1))  # [OSM][LIDAR]
ROOF_TOP = 4.9  # [LIDAR]
GIRDERS = (3.1, 9.15)  # [LIDAR] from the roof's right edge
POSTERS = 8  # the first columns of posters.jpg (proc_macarthur.py); macarthur_ends.PANELS has the others


def rooms() -> list[tuple[float, float]]:
    """The two glazed rooms of an island, each between an escalator's well and a stair's."""
    first, stair_up, stair_down, last = H.wells()
    return [(first[1] + ROOM_GAP[0], stair_up[0] - ROOM_GAP[1]), (stair_down[1] + ROOM_GAP[1], last[0] - ROOM_GAP[0])]


# ================================================================ on the platform

def end_block(st: K.Station, M, name: str, s: float, l: float, outward: int, ceiling: float, middle: int) -> None:
    """The cream block at one end of the canopy. outward: the side that looks at the open platform. middle: the l direction of
    tracks 3 and 4. [PHOTO, July 2026] the south block has a blue double door in its outer end; [FRAME, February 2026] the north
    one a dark steel door toward the middle tracks, and both have a framed notice and a call box where there is no door."""
    h, w = BLOCK_HALF
    out = lambda d, p, q: tuple(sorted((s + d * (h + p), s + d * (h + q))))  # noqa: E731
    K.box(st, f"{name}_body", (s - h, s + h), (l - w, l + w), (PLAT, ceiling), M.tan, (2.0, 2.0), drop="z- z+")
    K.box(st, f"{name}_foot", (s - h - 0.012, s + h + 0.012), (l - w - 0.012, l + w + 0.012), (PLAT, PLAT + 0.2), M.foot, drop="z-")
    south = outward < 0
    if south:
        W.door(st, M, f"{name}_doors", (s + outward * h, l - 0.1, PLAT), outward, M.navy, W.ROOM_PAIR, across=True, wide=2.2, high=2.6)
    else:
        K.box(st, f"{name}_panel", out(outward, 0.0, 0.04), (l - 1.0, l + 0.9), (PLAT + 1.15, PLAT + 2.45), M.navy)
        K.box(st, f"{name}_panel_low", out(outward, 0.0, 0.03), (l - 1.0, l + 0.9), (PLAT + 0.25, PLAT + 1.1), M.steel)
    inward = -outward
    K.box(st, f"{name}_case", out(inward, 0.0, 0.07), (l - 0.37, l + 1.07), (PLAT + 0.95, PLAT + 2.05), M.steel)
    E.panel(st, M, f"{name}_map", "map", s + inward * (h + 0.076), l + 0.35, (PLAT + 1.0, PLAT + 2.0), 1.34, inward, True)  # [PHOTO] February 2026
    for k, d in enumerate((-1, 1)):
        face = lambda p, q: tuple(sorted((l + d * (w + p), l + d * (w + q))))  # noqa: B023, E731
        if not south and d == middle:
            W.door(st, M, f"{name}_door", (s - outward * 0.4, l + d * w, PLAT), d, M.trim, W.ROOM, wide=0.95)
        for j, off in enumerate((0.6, -0.15) if south or d != middle else ()):
            q = s + outward * off
            K.box(st, f"{name}_small_{k}_{j}", (q - 0.2, q + 0.2), face(0.0, 0.03), (PLAT + 1.15, PLAT + 1.75), M.sign, crisp=True)
        O.name_board(st, M, f"{name}_name_{k}", NAME, s, l + d * (w + 0.06), PLAT + 2.85, d, cap=0.13, dark=True)


def waiting_room(st: K.Station, M, name: str, s: tuple[float, float], l: float, first_poster: int) -> None:
    """[CABCAM][PHOTO] a glazed room down the island's middle: a low cream wall, cream frames with glass between, a
    flat top, a door at one end, a bench along each side and a poster in two of its panes."""
    (a, b), w = s, ROOM_HALF
    sill, head, n = PLAT + 0.85, PLAT + ROOM_HIGH, max(3, round((b - a) / 1.5))
    step = (b - a) / n
    for k, d in enumerate((-1, 1)):
        face = lambda p, q: tuple(sorted((l + d * (w + p), l + d * (w + q))))  # noqa: B023, E731
        K.box(st, f"{name}_wall_{k}", (a, b), face(-0.08, 0.0), (PLAT, sill), M.stucco, (2.0, 2.0), drop="z-")
        K.box(st, f"{name}_glass_{k}", (a, b), face(-0.045, -0.035), (sill, head), M.glass, crisp=True, drop="z- z+ x- x+")
        post = K.box(st, f"{name}_post_{k}", (a, a + 0.08), face(-0.08, 0.0), (sill, head), M.cream, drop="z- z+")
        K.array(post, n + 1, (b - a - 0.08) / n)
        # [PHOTO] 2009 and 2019: a pale slatted seat with a back stands along the wall, between two glazed screens
        for j, (part, u) in enumerate((((0.10, 0.22), (0.42, 0.45)), ((0.24, 0.36), (0.42, 0.45)), ((0.38, 0.50), (0.42, 0.45)), ((0.06, 0.09), (0.55, 0.66)), ((0.03, 0.06), (0.70, 0.81)))):
            K.box(st, f"{name}_seat_{k}_{j}", (a + 0.4, b - 0.4), face(*part), (PLAT + u[0], PLAT + u[1]), M.slats)
        for j, x in enumerate((a, b)):
            K.box(st, f"{name}_screen_post_{k}_{j}", (x - 0.04, x + 0.04), face(0.46, 0.54), (PLAT, head), M.cream, drop="z-")
            for i, u in enumerate((PLAT + 0.05, head - 0.08)):
                K.box(st, f"{name}_screen_rail_{k}_{j}_{i}", (x - 0.03, x + 0.03), face(0.0, 0.46), (u, u + 0.08), M.cream, drop="y- y+")
            K.box(st, f"{name}_screen_glass_{k}_{j}", (x - 0.005, x + 0.005), face(0.0, 0.46), (PLAT + 0.13, head - 0.08), M.glass, crisp=True, drop="z- z+ y- y+")
        leg = K.box(st, f"{name}_leg_{k}", (a + 0.7, a + 0.8), face(0.12, 0.46), (PLAT, PLAT + 0.40), M.trim, drop="z- z+")
        K.array(leg, max(2, int((b - a - 1.4) / 1.8) + 1), 1.8)
        for j, pane in enumerate((1, n - 2)):
            x = a + (pane + 0.5) * step
            poster(st, M, f"{name}_poster_{k}_{j}", (x - 0.48, x + 0.48), l + d * (w + 0.012), (sill + 0.12, head - 0.1), d, first_poster + 2 * k + j)
    K.box(st, f"{name}_times", (a - 0.10, a - 0.05), (l - 1.42, l - 0.48), (PLAT + 1.40, PLAT + 2.06), M.trim)  # [PHOTO] August 2019
    E.panel(st, M, f"{name}_times_sheet", "schedule", a - 0.107, l - 0.95, (PLAT + 1.43, PLAT + 2.03), 0.88, -1, True)
    K.box(st, f"{name}_top", (a - 0.1, b + 0.1), (l - w - 0.1, l + w + 0.1), (head, head + 0.16), M.cream)
    for k, x in enumerate((a, b)):
        K.box(st, f"{name}_end_{k}", (x - 0.04, x + 0.04), (l - w, l - 0.5), (PLAT, head), M.cream, drop="z- z+")
        K.box(st, f"{name}_end_glass_{k}", (x - 0.005, x + 0.005), (l - 0.5, l + w), (PLAT + 0.1, head), M.glass, crisp=True, drop="z- z+")


def poster(st: K.Station, M, name: str, s: tuple[float, float], l: float, u: tuple[float, float], facing: int, which: int) -> None:
    """One invented poster on a face that looks toward facing * l."""
    k = which % POSTERS
    left = s[1] if facing > 0 else s[0]  # the reader's left
    K.picture(st, name, (st.x(left), l, u[1]), (-facing * (s[1] - s[0]), 0.0, 0.0), (0.0, 0.0, u[0] - u[1]), M.posters,
              uv=(k / E.COLUMNS, 0.0, (k + 1) / E.COLUMNS, 1.0))


def stone_bin(st: K.Station, M, name: str, s: float, l: float) -> None:
    """[CABCAM] a square bin of grey stone with a dark foot and a steel lid on four short legs."""
    K.box(st, f"{name}_foot", (s - 0.27, s + 0.27), (l - 0.27, l + 0.27), (PLAT, PLAT + 0.08), M.trim, drop="z-")
    K.box(st, f"{name}_body", (s - 0.30, s + 0.30), (l - 0.30, l + 0.30), (PLAT + 0.08, PLAT + 0.88), M.fascia)
    K.box(st, f"{name}_mouth", (s - 0.20, s + 0.20), (l - 0.20, l + 0.20), (PLAT + 0.88, PLAT + 0.90), M.trim, drop="z-")
    K.box(st, f"{name}_lid", (s - 0.22, s + 0.22), (l - 0.22, l + 0.22), (PLAT + 1.10, PLAT + 1.13), M.steel)
    for k, d in enumerate((-1, 1)):  # [PHOTO] June 2018, February 2026: two sloped cheeks carry the lid, open between them
        out = [(l + d * 0.28, PLAT + 0.88), (l + d * 0.21, PLAT + 1.10), (l + d * 0.18, PLAT + 1.10), (l + d * 0.24, PLAT + 0.88)]
        for j, e in enumerate((-1, 1)):
            K.prism(st, f"{name}_leg_{k}_{j}", out, tuple(sorted((s + e * 0.21, s + e * 0.13))), M.steel)


def service_house(st: K.Station, M, name: str, l: float) -> None:
    """[OSM][CABCAM] the cream house at the platform's north end: a blue door to the south under a small brown roof."""
    a, b, top = 25316.1, 25318.8, 5.43
    K.box(st, f"{name}_body", (a, b), (l - 1.35, l + 1.35), (PLAT, top), M.house, (2.0, 2.0), drop="z-")
    K.box(st, f"{name}_foot", (a - 0.012, b + 0.012), (l - 1.362, l + 1.362), (PLAT, PLAT + 0.15), M.foot, drop="z-")
    K.box(st, f"{name}_lip", (a - 0.06, b + 0.06), (l - 1.41, l + 1.41), (top, top + 0.07), M.house)
    K.box(st, f"{name}_awning", (a - 0.75, a), (l - 1.35, l + 1.35), (PLAT + 2.55, PLAT + 2.75), M.fascia_paint, drop="x+")
    W.door(st, M, f"{name}_door", (a, l + 0.35, PLAT), -1, M.navy, W.PLAIN, across=True)


def end_steps(st: K.Station, M, name: str, mid: float, end: float, d: int, t: int) -> None:
    """[OSM][CABCAM] the emergency steps beyond a platform's end: out onto a small landing and down across the
    platform behind a solid concrete wall, to the trackway. d: which way is off the platform."""
    span = tuple(sorted((end + d * 0.1, end + d * 1.4)))
    top_l, count = mid - t * 2.4, round((PLAT - DECK) / S.RISER)
    K.box(st, f"{name}_landing", span, tuple(sorted((top_l, top_l - t * 1.2))), (DECK, PLAT), M.fascia, (1.5, 1.5), drop="z-")
    H.cross_stair(st, M, f"{name}_steps", span, top_l, t, PLAT, count, M.fascia, cheek_up=0.95, riser=(PLAT - DECK) / count)


# ================================================================ over the platforms

def roof_steel(st: K.Station, M, name: str, s: tuple[float, float], right: float, left: float, hatches: tuple) -> None:
    """[LIDAR] what lies on a roof: the weathered covering, two girders along it and the low boxes over the hatch and the elevator."""
    n = max(1, round((s[1] - s[0]) / 8.0))
    for k in range(n):
        a, b = (s[0] + (s[1] - s[0]) * x / n for x in (k, k + 1))
        C.sheet(st, f"{name}_cover_{k}", [(a, right + 0.12, ROOF_TOP + 0.02), (b, right + 0.12, ROOF_TOP + 0.02), (b, left - 0.12, ROOF_TOP + 0.02), (a, left - 0.12, ROOF_TOP + 0.02)],
                ((a + b) / 2, (right + left) / 2, 20.0), M.roofing, (8.0, 4.0))
        for j, off in enumerate(GIRDERS):
            l = right + off
            K.box(st, f"{name}_girder_{j}_{k}", (a, b), (l - 0.015, l + 0.015), (ROOF_TOP, 5.5), M.rust, (2.0, 1.0), drop="z- z+ x- x+")
            K.box(st, f"{name}_flange_{j}_{k}", (a, b), (l - 0.12, l + 0.12), (5.5, 5.55), M.rust, (2.0, 1.0), drop="x- x+")
    for k, (a, b) in enumerate(hatches):
        mid = (right + left) / 2
        K.box(st, f"{name}_hatch_{k}", (a, b), (mid - 1.25, mid + 1.25), (ROOF_TOP, 5.8), M.stucco, (2.0, 2.0), drop="z- z+")
        K.box(st, f"{name}_hatch_lid_{k}", (a - 0.08, b + 0.08), (mid - 1.33, mid + 1.33), (5.8, 5.88), M.fascia_paint)


def i_beams(st: K.Station, M, first: float, count: int, every: float, across: tuple[float, float], u: tuple[float, float]) -> None:
    """[CABCAM] the portal beams over both islands, I sections: a web, two flanges and stiffeners at the ends."""
    for tag, half, (u0, u1) in (("web", 0.02, u), ("low", 0.2, (u[0], u[0] + 0.05)), ("top", 0.2, (u[1] - 0.05, u[1]))):
        K.array(K.box(st, f"portal_{tag}", (first - half, first + half), across, (u0, u1), M.rust, (2.0, 1.0)), count, every)
    for k, l in enumerate((across[0] + 0.2, (across[0] + across[1]) / 2, across[1] - 0.2)):
        K.array(K.box(st, f"portal_stiff_{k}", (first - 0.18, first + 0.18), (l - 0.015, l + 0.015), u, M.rust, drop="z- z+"), count, every)


def tower(st: K.Station, M) -> None:
    """[OSM][LIDAR][CABCAM] the control tower over tracks 3 and 4: a brown cabin standing on the portal beams, a
    window band round it, a wide flat roof, and the walk across to the west roof with its ladder."""
    s, l, (u0, u1) = TOWER
    K.box(st, "tower_cabin", s, l, (u0, u1), M.rust, (2.0, 2.0))
    K.box(st, "tower_window", (s[0] - 0.02, s[1] + 0.02), (l[0] + 0.35, l[1] - 0.35), (u0 + 1.0, u1 - 0.35), M.window, drop="z- z+ y- y+")
    K.box(st, "tower_window_side", (s[0] + 0.35, s[1] - 0.35), (l[0] - 0.02, l[1] + 0.02), (u0 + 1.0, u1 - 0.35), M.window, drop="z- z+ x- x+")
    K.box(st, "tower_roof", (s[0] - 0.75, s[1] + 0.65), (l[0] - 0.65, l[1] + 0.65), (u1, 8.36), M.fascia_paint)
    for k, x in enumerate((s[0] + 0.15, s[1] - 0.15)):  # the sills that carry it from beam to beam
        K.box(st, f"tower_sill_{k}", (25283.9, 25291.2), tuple(sorted((l[k] - 0.1, l[k] + 0.1))), (u0 - 0.25, u0), M.rust)
    a, b = 25287.4, 25288.3
    K.box(st, "tower_walk", (a, b), (l[1], 19.6), (u0 - 0.08, u0), M.steel)
    K.box(st, "tower_steps", (a, b), (19.6, 20.5), (ROOF_TOP, ROOF_TOP + 0.55), M.steel, drop="z-")
    for k, x in enumerate((a, b)):
        K.pipe(st, f"tower_rail_{k}", [(st.x(x), l[1], u0 + 1.0), (st.x(x), 19.6, u0 + 1.0), (st.x(x), 20.5, ROOF_TOP + 1.0)], 0.025, M.handrail)


def ad_boards(st: K.Station, M, name: str, posts: list[float], l: float, facing: tuple[int, ...], u: tuple[float, float], first: int,
              half: float = 0.05) -> None:
    """[CABCAM] a black frame with three posters on each face in each of the given bays; posts: each bay's first post.
    half: half the frame's depth. Where the frame stands in a line of braced posts it must hold the braces inside it,
    or they come through the posters."""
    for k, s in enumerate(posts):
        a, b = s + 0.6, s + 6.5
        K.box(st, f"{name}_{k}", (a, b), (l - half, l + half), u, M.trim)
        for d in facing:
            for j in range(3):
                w = (b - a - 0.3) / 3
                x = a + 0.15 + j * w
                poster(st, M, f"{name}_{k}_{d}_{j}", (x + 0.08, x + w - 0.08), l + d * (half + 0.006), (u[0] + 0.1, u[1] - 0.1), d, first + k * 3 + j)
