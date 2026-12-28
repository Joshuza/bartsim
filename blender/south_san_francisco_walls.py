"""The track walls of South San Francisco station: the folded metal panels, the dark red band, the pictures on them, the
walls that close the tall room at both ends of the island, and the lift tower and the red column on the island
(build_station_south_san_francisco.py).

Sources:
  [CABCAM] BART's 2025 Cab Cam, Red Line from Millbrae to Richmond (yYVpPqd66FA), stopped at 75.2 s with a train of six cars,
           46 m before the platform's end. Measured there with 12 inches from groove to groove: a wall bracket 37.5, 73.9 and
           110 ribs ahead, so 36 ribs (36 ft) from one truss to the next; the panels over the band change every 9 ribs, and a
           truss meets the middle of every second upright one. 12 such steps fit the 132 m between the two roof beams that the
           laser measured (south_san_francisco_hall.BEAMS), and the second truss stands 1.2 m past the northern beam.
           data/stations/south_san_francisco/rebuild_1216: film_n75.2.jpg, trusses.py and slit.py (the pictures).
  [PHOTO]  Commons, data/reference/stations/south_san_francisco. "Platforms of ... 20260813": 9.2 ribs in an upright panel, 7.7
           in a level one, a flat strip between them; a raised rib is as wide as a groove. "Platform elevator ..." and
           "Northbound BART train ...": the tower, flat with a steel door toward the south, round toward the north, and a
           round drum from over the door up to the ceiling. "SSF BART platform 1" (2009): the red column under the lobby.
           "South end of ... platform": the dark red wall over the end room.
  [GUESS]  which picture hangs where on the southbound wall; the column's place along the platform.

Self-check, no Blender needed: python3 blender/south_san_francisco_walls.py
"""
from __future__ import annotations

import math

FT = 0.3048
PLAT = 1.07
PITCH, FOLD = 1.0 * FT, 0.04  # from groove to groove; how far a rib stands proud
RIBS_IN_PICTURE = 4  # proc_south_san_francisco.py, wall.jpg
TRUSS_0, BAY = -7993.75, 36 * FT  # a truss, and the way to the next
PANEL = 9 * FT  # one panel, upright or level
STRIP = 0.14  # the flat strip between two panels
FOOT, RIB_TOP, BAND_TOP, PANEL_TOP = 0.05, 3.30, 4.65, 8.70  # over the rail; PANEL_TOP: under the low ceilings' spring
PICTURE_BAYS = {  # truss number: the film's colours on our side, from the platform's south end to the stop
    -12: ("hills",), -11: ("wharf", "boards"), -9: ("house",), -8: ("wharf", "boards"), -7: ("boards", "grove", "boards"),
    -6: ("night", "house"), -4: ("grove", "wharf"), -1: ("boards", "house", "boards")}
PICTURE_WIDE, HOUSE_WIDE = 1.25, 2.75
PICTURE_U, HOUSE_U = (1.65, 2.90), (1.50, 3.03)
COLUMNS, COLUMN_HALF = (-8092.5, -8076.7, -8061.0), 0.45  # [CAB] 2025, frames before 75 s, good to about 2 m; [PHOTO] 2009 for one
TOWER_R, TOWER_FRONT, DOOR_WALL = 1.65, 1.40, 2.75  # the drum; how far its flat front stands from its middle; the front's height


def trusses(a: float, b: float) -> dict[int, float]:
    """{number: s} of the trusses between a and b; number 0 is TRUSS_0."""
    first = math.ceil((a - TRUSS_0) / BAY)
    return {k: TRUSS_0 + k * BAY for k in range(first, math.floor((b - TRUSS_0) / BAY) + 1)}


def panels(a: float, b: float) -> list[tuple[float, float, bool]]:
    """(from, to, level) of the panels between a and b, the ones at the ends cut short."""
    out, k = [], math.floor((a - TRUSS_0) / PANEL) - 1
    while TRUSS_0 + (k - 0.5) * PANEL < b:
        x0, x1 = max(a, TRUSS_0 + (k - 0.5) * PANEL), min(b, TRUSS_0 + (k + 0.5) * PANEL)
        if x1 - x0 > 0.01:
            out.append((x0, x1, k % 2 == 1))
        k += 1
    return out


# ================================================================ Blender

def ribs(st, M, name: str, s: tuple[float, float], u: tuple[float, float], w: float, sgn: int, level: bool = False) -> None:
    """One panel of folded metal on the wall at l = w that faces sgn: upright ribs, or level ones. The folds are in the picture:
    as geometry they are finer than a pixel far down the wall and shimmer."""
    import station_kit as K
    face = w + sgn * FOLD
    tile = (2.0, RIBS_IN_PICTURE * PITCH) if level else (RIBS_IN_PICTURE * PITCH, 2.0)
    K.sweep(st, name, [(face, u[0]), (face, u[1])], *s, M.wall_level if level else M.wall, (w + sgn * 3.0, sum(u) / 2), tile=tile, s_origin=s[0])


def strip(st, M, name: str, s: float, u: tuple[float, float], w: float, sgn: int, half: float = STRIP / 2) -> None:
    import station_kit as K
    K.box(st, name, (s - half, s + half), tuple(sorted((w - sgn * 0.01, w + sgn * (FOLD + 0.005)))), u, M.rib, drop="z- z+ " + ("y-" if sgn > 0 else "y+"))


def track_walls(st, M, room: tuple[float, float], halls: list[tuple[float, float]], beams: tuple[float, float], top: float, bed: float,
                walls: tuple[tuple[str, float, int], ...]) -> None:
    """Both walls of the tall room. halls: where the ribs go on up to `top`; beams: between them the lower panels are all upright."""
    import station_kit as K
    for side, w, sgn in walls:
        rail = lambda out: tuple(sorted((w, w + sgn * (FOLD + out))))  # noqa: E731
        for k, (a, b, level) in enumerate(panels(*room)):
            ribs(st, M, f"upper_{side}_{k}", (a, b), (BAND_TOP, PANEL_TOP), w, sgn, level)
            strip(st, M, f"upper_{side}_strip_{k}", a, (BAND_TOP, PANEL_TOP), w, sgn)
            low = level and not (beams[0] < (a + b) / 2 < beams[1])
            ribs(st, M, f"lower_{side}_{k}", (a, b), (FOOT, RIB_TOP), w, sgn, low)
            if not beams[0] < a < beams[1]:
                strip(st, M, f"lower_{side}_strip_{k}", a, (FOOT, RIB_TOP), w, sgn)
        K.sweep(st, f"band_{side}", [(w + sgn * 0.02, RIB_TOP), (w + sgn * 0.02, BAND_TOP)], *room, M.maroon, (w + sgn * 3.0, 4.0), tile=(8 * FT, BAND_TOP - RIB_TOP))
        for k, (s, way) in enumerate(((room[0], 1), (room[1], -1))):  # where the thicker wall of the room ends
            K.box(st, f"jamb_{side}_{k}", tuple(sorted((s, s + way * 0.08))), tuple(sorted((w - sgn * 0.02, w + sgn * 0.085))), (bed, PANEL_TOP), M.rib, drop="z- z+")
        for name, u in (("cap", RIB_TOP), ("ledge", BAND_TOP)):
            K.long_box(st, f"{name}_{side}", room, rail(0.02), (u - 0.06, u + 0.06), M.rib, (2.0, 0.2))
        for k, (a, b) in enumerate(halls):
            n = round((b - a) / BAY)
            for j in range(n):
                ribs(st, M, f"high_{side}_{k}_{j}", (a + (b - a) * j / n, a + (b - a) * (j + 1) / n), (PANEL_TOP, top), w, sgn)
            K.long_box(st, f"high_{side}_{k}_cap", (a, b), rail(0.01), (PANEL_TOP - 0.06, PANEL_TOP + 0.06), M.rib, (2.0, 0.2))


def end_walls(st, M, room: tuple[float, float], box: tuple[float, float], wall_l: tuple[float, float], bed: float, arch: list[tuple[float, float]]) -> None:
    """The wall over each end room up to the ceiling, [PHOTO] dark red at the south end and [CABCAM] tan at the north end, and past
    it the low tan box to the tunnels."""
    import station_kit as K
    mid = sum(wall_l) / 2
    for end, s, out, skin in (("in", room[0], box[0], M.maroon), ("out", room[1], box[1], M.tan)):
        away = math.copysign(0.3, out - s)
        K.prism(st, f"end_wall_{end}", [(wall_l[0], BAND_TOP + 0.01), (wall_l[1], BAND_TOP + 0.01), *[(l, u + 0.4) for l, u in arch[::-1]]],
                tuple(sorted((s, s + away))), skin, tile=(8 * FT, 1.0))
        run = sorted((s, out))
        K.sweep(st, f"end_box_{end}", [(wall_l[0], bed), (wall_l[0], BAND_TOP), (wall_l[1], BAND_TOP), (wall_l[1], bed)], *run, M.tan, (mid, 2.0), tile=(3.0, 3.0))


def pictures(st, M, walls: tuple[tuple[str, float, int], ...]) -> None:
    """The tile pictures, each group in the middle under a truss's bracket."""
    import station_kit as K
    names = list(PICTURE_BAYS.values())
    for side, w, sgn in walls:
        for j, bay in enumerate(PICTURE_BAYS):
            group = names[j] if side == "r" else names[(j + 3) % len(names)]  # [GUESS] the southbound wall
            wide = [HOUSE_WIDE if n == "house" else PICTURE_WIDE for n in group]
            x = TRUSS_0 + bay * BAY - sum(wide) / 2
            for k, (name, size) in enumerate(zip(group, wide)):
                u, deep = (HOUSE_U, 0.11) if name == "house" else (PICTURE_U, 0.08)
                K.box(st, f"picture_{side}_{j}_{k}_back", (x, x + size), tuple(sorted((w + sgn * 0.01, w + sgn * deep))), u, M.trim)
                face = w + sgn * (deep + 0.004)
                left, right = (x + size, x) if sgn > 0 else (x, x + size)  # as seen from the platform
                K.picture(st, f"picture_{side}_{j}_{k}", (st.x(left), face, u[1]), (right - left, 0, 0), (0, 0, u[0] - u[1]), M.pictures[name], crisp=False)
                x += size


def upright(st, name: str, outline: list[tuple[float, float]], u: tuple[float, float], mat, cap: str = "") -> None:
    """A standing solid with the closed (s, l) outline; cap: 'low' closes it underneath."""
    import bmesh
    import station_kit as K
    bm = bmesh.new()
    rings = [[bm.verts.new((st.x(s), l, h)) for s, l in outline] for h in u]
    n = len(outline)
    faces = [bm.faces.new((rings[0][j], rings[0][(j + 1) % n], rings[1][(j + 1) % n], rings[1][j])) for j in range(n)]
    under = bm.faces.new(rings[0])
    over = bm.faces.new(rings[1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.delete(bm, geom=[over] if cap == "low" else [over, under], context="FACES_ONLY")
    along = [0.0]
    for a, b in zip(outline, [*outline[1:], outline[0]]):
        along.append(along[-1] + math.dist(a, b))
    K.uv_box(bm, (1.2, 1.2))
    layer = bm.loops.layers.uv["UVMap"]
    for j, f in enumerate(faces):  # the tiles run round it
        for loop in f.loops:
            end = loop.vert in (rings[0][(j + 1) % n], rings[1][(j + 1) % n])
            loop[layer].uv = (along[j + end] / 1.2, loop.vert.co.z / 1.2)
    bm.normal_update()
    K.mesh_object(st, name, bm, [mat])


def tower_outline(mid_s: float, mid_l: float, front: bool) -> list[tuple[float, float]]:
    """The drum, or the part under it with the flat front toward low s."""
    if not front:
        return [(mid_s + TOWER_R * math.cos(a), mid_l + TOWER_R * math.sin(a)) for a in (2 * math.pi * k / 40 for k in range(40))]
    back = [(mid_s + TOWER_R * math.sin(a), mid_l - TOWER_R * math.cos(a)) for a in (math.pi * k / 20 for k in range(21))]
    return [(mid_s - TOWER_FRONT, mid_l - TOWER_R), *back, (mid_s - TOWER_FRONT, mid_l + TOWER_R)]


def tower(st, M, mid_s: float, mid_l: float, lobby_u: float, top: float) -> None:
    """The lift tower from the platform through the lobby's floor; its doors face south."""
    import hall_fittings as H
    import station_kit as K
    finish = H.finishes()
    upright(st, "tower_foot", tower_outline(mid_s, mid_l, True), (PLAT, PLAT + DOOR_WALL), M.red)
    K.box(st, "tower_lid", (mid_s - TOWER_FRONT, mid_s), (mid_l - TOWER_R, mid_l + TOWER_R), (PLAT + DOOR_WALL - 0.01, PLAT + DOOR_WALL), M.red, drop="z-")
    upright(st, "tower_drum", tower_outline(mid_s, mid_l, False), (PLAT + DOOR_WALL, lobby_u - 0.3), M.red, cap="low")
    upright(st, "tower_lobby", tower_outline(mid_s, mid_l, True), (lobby_u, top), M.red)
    K.box(st, "tower_roof", (mid_s - TOWER_FRONT, mid_s + TOWER_R), (mid_l - TOWER_R, mid_l + TOWER_R), (top, top + 0.1), M.red)
    for k, floor in enumerate((PLAT, lobby_u)):
        H.lift_door(st, M, finish, f"tower_door_{k}", mid_s - TOWER_FRONT, -1, mid_l, floor, words=k == 1)


def columns(st, M, mid_l: float, top: float) -> None:
    """[PHOTO] 2009: square red columns with their corners cut, under the lobby."""
    h, c = COLUMN_HALF, 0.12
    corners = [(-h, -h + c), (-h + c, -h), (h - c, -h), (h, -h + c), (h, h - c), (h - c, h), (-h + c, h), (-h, h - c)]
    for k, s in enumerate(COLUMNS):
        upright(st, f"column_{k}", [(s + a, mid_l + b) for a, b in corners], (PLAT, top), M.red)


def self_check() -> None:
    room = (-8179.21, -7968.79)
    number = trusses(*room)
    assert (min(number), max(number)) == (-16, 2) and set(PICTURE_BAYS) < set(number)
    every = panels(*room)
    assert every[0][0] == room[0] and every[-1][1] == room[1]
    assert all(abs(a[1] - b[0]) < 1e-9 and a[2] != b[2] for a, b in zip(every, every[1:]))
    for s in number.values():  # [CABCAM] every truss meets the middle of an upright panel
        assert any(not level and abs((a + b) / 2 - s) < 0.01 for a, b, level in every), s
    assert PANEL_TOP > BAND_TOP > RIB_TOP > HOUSE_U[1] and TOWER_FRONT < TOWER_R
    print(f"south_san_francisco_walls: self-check passed; {len(number)} trusses, {len(every)} panels a wall")


if __name__ == "__main__":
    self_check()
