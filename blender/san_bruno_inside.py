"""What stands in San Bruno's hall at street level: the long curved wall with its doors and the pictures on it, the lamp rail that goes
on over the entrance, the wall and the gates on the Huntington Avenue side, the agent's booth, ticket machines, the information case
and the bicycle racks. The floor, the climbs and the elevator are in san_bruno_hall.py, the curves in san_bruno_curves.py.

Sources:
  [PHOTO 2026]   "Concourse ... August 2026", camera solved: the wall's line, its doors, pictures and bands, the rail's height.
  [PHOTO gates]  "San Bruno BART station interior": the view north from s -11957.5. Places from data/stations/signs_1215/sb_gates_place.py,
                 good to about half a metre: its machines, its pier and its booth fall on the mirrored line of the curved wall.
  [GUESS]        what the pictures show, the entrance's gates behind the booth, everything those two photos do not show.

Self-check, no Blender needed: python3 blender/san_bruno_inside.py
"""
from __future__ import annotations

from types import SimpleNamespace

import san_bruno_curves as V
import san_bruno_hall as W
import station_down as D
import station_kit as K

F = W.FLOOR_U
BACK = W.WALLS[1] - 0.06
SOUTH, NORTH = (W.ROOMS[0], W.ROOMS[1]), (-11940.5, W.HALL[1] - 0.12)  # the two stretches of the long wall, the entrance between them
LAYERS = ((0.0, 1.0, "hall_dado"), (1.0, 1.6, "tile_white"), (1.6, 1.91, "tile_blue"), (1.91, 2.38, "tile_white"), (2.38, 2.79, "tile_blue"), (2.79, 3.27, "tile_white"))  # [PHOTO 2026] over the floor
RAIL_FOOT, RAIL_TOP = 3.27, 4.1  # [PHOTO 2026, gates] the slate band over the wall, which goes on as a free beam over the entrance
LAMP_U, LAMP_EVERY, LAMP_LONG = 3.72, 1.8, 1.3  # [PHOTO 2026]
DOOR_W, DOOR_HIGH = 0.95, 2.13  # [PHOTO 2026]
DOORS = (-11996.2, -11989.5, -11980.9)  # [PHOTO 2026] their south edges, the first one behind the camera [GUESS]
PICTURES = ((-11988.15, -11985.1, "picture_blue", (0.62, 2.40)), (-11984.75, -11981.7, "picture_green", (0.75, 2.33)), (-11979.4, -11976.6, "picture_grey", (0.75, 2.33)),
            (-11976.2, -11973.6, "picture_red", (0.75, 2.33)))  # [PHOTO 2026] where, and their feet and tops over the floor
NOTICE = (-11990.35, -11989.88), (1.15, 1.76)  # [PHOTO 2026] the framed sheet between the first two doors
NORTH_DOORS = (-11933.2, -11924.0)  # [PHOTO gates] the first, [GUESS] the second
LOW_WALL, LOW_WALL_U = 3.3, (2.6, 3.46)  # [PHOTO gates] the Huntington Avenue side under its striped upper wall: its line, and the tiled beam over its opening
OPENING = (-11958.5, -11943.6)  # [PHOTO gates] its opening with the gates; the south edge [GUESS]
EAST_GATES, WEST_GATES = (-11957.5, -11945.0), (-11965.5, -11952.5)  # [PHOTO gates] and [GUESS]
BOOTH = (-11947.9, -11943.6), (15.75, 18.2)  # [PHOTO gates]
CASE_AT, CASE_SIZE = (-11950.8, 9.0), (0.80, 0.30, 2.0)  # [PHOTO gates] the information case
ALL_TRAINS = (-11936.0, 5.6, 2.40)  # [PHOTO gates] the black board before the north climb
RACKS = (-11934.9, (7.7, 8.8), 5)  # [PHOTO gates]


def finishes() -> SimpleNamespace:
    """The hall's equipment in San Bruno's own stainless steel: metal without a reflected room around it would draw black."""
    h, m = D.materials(), K.material
    h.steel = m("sb_stainless", (0.40, 0.395, 0.375), 0.35, 0.1)
    h.dark = m("sb_equipment_dark", (0.075, 0.078, 0.082), 0.5)
    h.blue = h.steel  # [PHOTO gates] the booth's roof band and the machines' heads are steel too
    h.screen = m("sb_screen", (0.30, 0.55, 0.85), 0.4, emit=0.7)
    h.teal = m("sb_case_poster", (0.10, 0.30, 0.36), 0.5, emit=0.25)
    h.leaf = m("sb_case_leaf", (0.60, 0.64, 0.64), 0.6)
    return h


def line(s0: float, s1: float) -> V.Path2:
    return V.stretch(V.wall, s0, s1)


def closed(s0: float, s1: float, ends: tuple[bool, bool]) -> V.Path2:
    """The wall from s0 to s1 with the returns at its free ends."""
    return [*([(s0, BACK)] if ends[0] else []), *line(s0, s1), *([(s1, BACK)] if ends[1] else [])]


def fixture(st, M, name: str, s: float, way: int = 1) -> None:
    """A blue door in its frame, on the curved wall."""
    path = line(s, s + DOOR_W)
    V.rail(st, f"{name}_frame", line(s - 0.09, s + DOOR_W + 0.09), (0.0, 0.035), (F, F + DOOR_HIGH + 0.09), M.slate_dark, foot=False)
    V.rail(st, f"{name}_leaf", path, (0.0, 0.05), (F + 0.01, F + DOOR_HIGH), M.hall_door, foot=False)
    fixture_steel(st, M, name, s, way)


def fixture_steel(st, M, name: str, s: float, way: int) -> None:
    """Its gap, hinges, lock plate, lever, closer and kick plate. way: the end of the leaf the lock is at."""
    import station_doors as Doors
    P = Doors.materials(M)
    lock, inward = (s + DOOR_W, -1) if way > 0 else (s, 1)

    def put(part, a, b, off, u, mat):
        """A piece from a to b metres in from the lock's edge, off the wall, over the floor."""
        V.rail(st, f"{name}_{part}", line(*sorted((lock + inward * a, lock + inward * b))), off, (F + u[0], F + u[1]), mat, foot=False)

    put("gap_lock", -0.008, 0.0, (0.0, 0.052), (0.0, DOOR_HIGH), P.dark)
    put("gap_hinge", DOOR_W, DOOR_W + 0.008, (0.0, 0.052), (0.0, DOOR_HIGH), P.dark)
    put("gap_head", 0.0, DOOR_W, (0.0, 0.052), (DOOR_HIGH, DOOR_HIGH + 0.008), P.dark)
    for k, u in enumerate((0.22, DOOR_HIGH / 2, DOOR_HIGH - 0.24)):
        put(f"hinge_{k}", DOOR_W - 0.012, DOOR_W + 0.012, (0.05, 0.066), (u - 0.05, u + 0.05), M.slate_dark)
    put("plate", 0.035, 0.105, (0.05, 0.054), (0.86, 1.10), P.steel)
    put("neck", 0.058, 0.082, (0.054, 0.095), (0.948, 0.972), P.steel)
    put("lever", 0.058, 0.185, (0.095, 0.11), (0.948, 0.972), P.steel)
    put("kick", 0.03, DOOR_W - 0.03, (0.05, 0.053), (0.04, 0.27), P.steel)
    put("closer", DOOR_W - 0.37, DOOR_W - 0.10, (0.05, 0.105), (DOOR_HIGH - 0.10, DOOR_HIGH - 0.04), P.steel)


def long_wall(st, M) -> None:
    """[PHOTO 2026] tiles in slate and white, doors, a row of pictures; the same wall north of the entrance."""
    for name, (s0, s1), ends in (("south", SOUTH, (True, True)), ("north", NORTH, (True, False))):
        path = closed(s0, s1, ends)
        for k, (u0, u1, mat) in enumerate(LAYERS):
            V.upright(st, f"long_wall_{name}_{k}", path, (F + u0, F + u1), getattr(M, mat), tile=(2.4, 1.0), floor=F)
        V.flat(st, f"long_wall_{name}_lid", [(s, l + 0.2, BACK) for s, l in line(s0, s1)], F + RAIL_TOP, M.room, origin=(s0, 0.0))
    for k, s in enumerate(DOORS):
        fixture(st, M, f"wall_door_{k}", s)
    for k, s in enumerate(NORTH_DOORS):
        fixture(st, M, f"wall_door_n{k}", s, -1)
    (s0, s1), (u0, u1) = NOTICE
    V.rail(st, "wall_notice_frame", line(s0, s1), (0.0, 0.03), (F + u0, F + u1), M.slate_dark, crisp=True)
    sheet = line(s0 + 0.05, s1 - 0.05)
    V.rail(st, "wall_notice_sheet", sheet, (0.0, 0.030), (F + u0 + 0.05, F + u1 - 0.05), M.tile_white, crisp=True)
    # [PHOTO 2026] the sheet is the exhibit's 1942 notice, typeset anew by san_bruno_notice_drawn.py from NARA 536452's words
    V.upright(st, "wall_notice_print", V.beside(sheet, 0.038), (F + u0 + 0.05, F + u1 - 0.05), M.notice_1942, tile=(V.length(sheet), u1 - u0 - 0.1), floor=F + u0 + 0.05)
    for k, (s0, s1, mat, (u0, u1)) in enumerate(PICTURES):
        path = line(s0, s1)
        V.upright(st, f"wall_picture_{k}", V.beside(path, 0.026), (F + u0, F + u1), getattr(M, mat), tile=(V.length(path), u1 - u0), floor=F + u0)
        V.rail(st, f"wall_picture_edge_{k}", path, (0.0, 0.018), (F + u0, F + u1), M.slate_dark, crisp=True)


def lamp_rail(st, M) -> None:
    """[PHOTO 2026, gates] a slate beam along the whole curve with lamps under dark hoods, and the flat ceiling behind it over the entrance."""
    s0, s1 = SOUTH[0], NORTH[1]
    whole = line(s0, s1)
    V.rail(st, "lamp_rail", whole, (-0.20, 0.04), (F + RAIL_FOOT, F + RAIL_TOP), M.slate_dark, tile=(2.4, 1.0))
    V.flat(st, "entrance_ceiling", [(s, l + 0.15, W.WALLS[1]) for s, l in line(SOUTH[1] - 0.02, NORTH[0] + 0.02)], F + RAIL_FOOT + 0.02, M.room, up=False, origin=(s0, 0.0))
    V.flat(st, "entrance_lid", [(s, l + 0.2, W.WALLS[1]) for s, l in line(SOUTH[1], NORTH[0])], F + RAIL_TOP, M.room, origin=(s0, 0.0))
    n = int(V.length(whole) / LAMP_EVERY)
    for k in range(n):
        piece = V.part(whole, 0.3 + LAMP_EVERY * k, 0.3 + LAMP_EVERY * k + LAMP_LONG)
        V.rail(st, f"rail_hood_{k}", piece, (0.04, 0.26), (F + LAMP_U, F + LAMP_U + 0.14), M.beam, crisp=True)
        V.rail(st, f"rail_lamp_{k}", V.part(piece, 0.05, V.length(piece) - 0.05), (0.07, 0.24), (F + LAMP_U - 0.03, F + LAMP_U - 0.002), M.lamp, crisp=True)


def east_side(st, M) -> None:
    """[PHOTO gates] toward Huntington Avenue: a striped wall with an opening, a tiled beam over it, and a flat ceiling back to the street."""
    (m0, m1), l, (u0, u1), out = W.MIDDLE, LOW_WALL, LOW_WALL_U, W.WING_L - 0.1
    m0, m1 = m0 + W.PORTAL_HALF, m1 - W.PORTAL_HALF
    K.long_box(st, "east_beam", (m0, m1), (l - 0.15, l), (F + u0, F + u1), M.tile_white, (2.4, 1.0))
    for name, (a, b), end in (("s", (m0, OPENING[0]), 1), ("n", (OPENING[1], m1), 0)):
        path = [(b, l), (a, l)] if end == 0 else [(b, l), (a, l)]
        back = [(b, out), (b, l)] if end else [(a, l), (a, out)]
        for k, (p, q, mat) in enumerate(LAYERS):
            q = min(q, u0)
            if q > p:
                V.upright(st, f"east_wall_{name}_{k}", path, (F + p, F + q), getattr(M, mat), tile=(2.4, 1.0), floor=F)
                V.upright(st, f"east_return_{name}_{k}", back, (F + p, F + q), getattr(M, mat), tile=(2.4, 1.0), floor=F)
                # its other side, under the ceiling toward the street: seen from the street over the low wall
                V.upright(st, f"east_return_{name}_{k}_back", back, (F + p, F + q), getattr(M, mat), side=-1, tile=(2.4, 1.0), floor=F)
    for tag, u, up in (("ceiling", u0 + 0.01, False), ("lid", u1 - 0.01, True)):
        K.sweep(st, f"east_{tag}", [(out, F + u), (l - 0.1, F + u)], m0, m1, M.room, (l, F + (50.0 if up else 0.0)), tile=(3.0, 3.0))
    # the street edge between ceiling and lid: open, it let the street see the ceiling's top. It faces the open
    # cut, so it is lit as the street (san_bruno_outside.STREET, entrance_edge_...): baked, it came out black.
    V.upright(st, "entrance_edge_east", [(m0, out), (m1, out)], (F + u0 + 0.01, F + u1 - 0.01), M.room, tile=(3.0, 3.0), floor=F, crisp=True)


def bicycle_racks(st, M) -> None:
    s, (l0, l1), n = RACKS
    for k in range(n):
        l = l0 + (l1 - l0) * k / (n - 1)
        K.pipe(st, f"rack_{k}", [(st.x(s - 0.35), l, F), (st.x(s - 0.35), l, F + 0.72), (st.x(s - 0.2), l, F + 0.87), (st.x(s + 0.2), l, F + 0.87), (st.x(s + 0.35), l, F + 0.72), (st.x(s + 0.35), l, F)], 0.025, M.curb_steel)["crisp"] = 1


def information(st, M, h) -> None:
    """[PHOTO gates] the case that faces people who come from the south: steel, a poster under glass, a black head."""
    import sign_lettering as T
    (s, l), (wide, deep, high) = CASE_AT, CASE_SIZE
    K.box(st, "case", (s, s + deep), (l - wide / 2, l + wide / 2), (F, F + high), h.steel, (2.0, 2.0), drop="z-")
    for part, (a, b), (u0, u1), out, mat in (("head", (0.04, 0.96), (1.80, 1.96), 0.006, h.steel), ("glass", (0.09, 0.91), (0.94, 1.76), 0.006, h.teal), ("leaf", (0.24, 0.76), (1.08, 1.50), 0.010, h.leaf), ("shelf", (0.08, 0.92), (0.80, 0.86), 0.05, h.dark), ("flap", (0.10, 0.90), (0.18, 0.46), 0.008, h.steel)):
        K.box(st, f"case_{part}", (s - out, s + 0.01), (l - wide / 2 + a * wide, l - wide / 2 + b * wide), (F + u0, F + u1), mat, crisp=part in ("glass", "leaf"))
    T.line(st, "case_word", "Information", 0.075, (s - 0.012, l, F + 1.845), -1, M.ink, across=True, font=T.BOLD_FONT)


def equipment(st, M, h) -> None:
    import way_boards as Y
    D.agent_booth(st, h, "booth", *BOOTH, F, high=RAIL_FOOT - 0.02)
    K.box(st, "booth_foot", BOOTH[0], (W.WALLS[1] + 0.02, BOOTH[1][1]), (F - 0.4, F), M.fascia, (3.0, 3.0))  # down into the street, which is not quite level
    D.fare_gates(st, h, "gates_east", LOW_WALL - 0.4, EAST_GATES, F, along_s=False)
    D.fare_gates(st, h, "gates_west", BACK + 0.6, WEST_GATES, F, along_s=False)
    D.ticket_machines(st, h, "tickets_east", (OPENING[1] + 0.8, OPENING[1] + 4.0), LOW_WALL + 0.02, 1, F)
    D.ticket_machines(st, h, "tickets_west", (-11938.6, -11936.4), min(V.wall(-11938.6), V.wall(-11936.4)) - 0.02, -1, F)
    information(st, M, h)
    bicycle_racks(st, M)
    s, l, u = ALL_TRAINS
    Y.board(st, M, "all_trains", {f: (Y.Row(Y.BLACK, "All Trains", ("train",), "down", "right"),) for f in (-1,)}, s, l, F + u, wide=Y.LONG, row=Y.ROW, hang=lambda _s, _l: W.PORTAL_FOOT)


def build(st, M, L) -> None:
    h = finishes()
    long_wall(st, M)
    lamp_rail(st, M)
    east_side(st, M)
    equipment(st, M, h)


def self_check() -> None:
    assert all(a < b for a, b in zip(DOORS, DOORS[1:])) and SOUTH[0] < DOORS[0] and DOORS[-1] + DOOR_W < SOUTH[1]
    taken = sorted([(s, s + DOOR_W) for s in DOORS[1:]] + [p[:2] for p in PICTURES] + [NOTICE[0]])
    assert all(a[1] < b[0] for a, b in zip(taken, taken[1:])), "a picture hangs over a door"
    assert BOOTH[0][1] < NORTH[0] and BOOTH[1][0] > W.WALLS[1] - 0.4, "the booth stands under the entrance roof"
    assert OPENING[0] <= EAST_GATES[0] < EAST_GATES[1] < OPENING[1] and SOUTH[1] < WEST_GATES[0] < WEST_GATES[1] < BOOTH[0][0]
    assert W.LIFT[1] < RACKS[0] - 0.4 < RACKS[0] + 0.4 < W.NORTH_WELL[0] and all(V.wall(s) < BACK for s in range(-12000, -11916))
    print("san_bruno_inside: self-check passed")


if __name__ == "__main__":
    self_check()
