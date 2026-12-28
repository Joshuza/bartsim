"""What stands on North Berkeley's platform: the white piers with their fire hoses, the elevator with its glass front, the white
rooms across both ends and the round concrete benches (build_station_north_berkeley.py).

Sources:
  [PHOTO]   Commons. "Platform elevator at North Berkeley station, April 2018": the front of dark bronze and glass, open in the
            middle under a crossbar, a fare gate behind the pane at the left, steel doors at the right, white walls that run
            back to the end room over one row of red tiles, a steel conduit and the call box by the right post. The metres come
            from the elevator's 7 ft door and from the platform's edge lines. "2016 1": the pier and the south room from 40 m.
  [YOUTUBE] zhhnBfexr2o t2.5 and t10.5, the northern pier and room: a dark case with a pane and a red tag at waist height, small
            ELEVATOR boards on both sides; in the room's front a door at each side with EXIT EMERGENCY ONLY over it, and
            another hose case under a poster between them. OdRCbAlknHc t142.5, the south room: one door, at the left.
  [CABCAM]  yYVpPqd66FA t392.5: the northern room with both doors and both lit boards.
"""
from __future__ import annotations

from pathlib import Path

import station_doors as Doors
import station_kit as K

PRESSED_M = 0.41  # [PHOTO] 2016 1: from rib to rib in the ceiling's pressed panels (proc_north_berkeley.cushions)
TILE_HIGH, TILE_OUT = 0.10, 0.012  # [PHOTO] the row of red tiles
POST = 0.12  # [PHOTO] the bronze posts
CROSSBAR = (2.12, 2.27)  # [PHOTO] over the opening
SILL = 0.36  # [PHOTO] the bronze panel under each pane
DOOR_AT, DOOR_WIDE = 1.75, 0.95  # the end rooms' doors: from the island's middle
EXIT_DOOR = Doors.Look("bar", kick=True)
EXIT_WIDE = 1.05  # [CABCAM]: each lit EXIT board about as wide as its door
NOTICE_FONT = Path(__file__).resolve().parent.parent / "data" / "fonts" / "OpenSans-w700-100.ttf"  # the safety signs' font
PANEL_HALF = 0.50  # [CABCAM] the cooler panel between the doors, about a door wide
POST_IN, POST_SIDE, POST_HIGH = 0.06, 0.08, 0.95  # [CABCAM] 393.44 s: the yellow uprights at the wall's outer corners, below the gate's top [GUESS: sizes]


def tile_foot(st, M, name: str, s: tuple[float, float], l: tuple[float, float], floor: float, sides: str = "x-x+y-y+") -> None:
    """One row of red tiles round a white box. sides: which faces get it."""
    (s0, s1), (l0, l1), u, t = s, l, (floor, floor + TILE_HIGH), TILE_OUT
    for tag, ss, ll in (("x-", (s0 - t, s0), (l0 - t, l1 + t)), ("x+", (s1, s1 + t), (l0 - t, l1 + t)), ("y-", (s0, s1), (l0 - t, l0)), ("y+", (s0, s1), (l1, l1 + t))):
        if tag in sides:
            K.box(st, f"{name}_tiles_{tag}", ss, ll, u, M.tiles_red, drop="z-")


def hose_case(st, M, name: str, s: float, facing: int, l: float, floor: float) -> None:
    """[YOUTUBE] a dark case with a pane, the red tag on it and a white label over that; under it a small black socket."""
    out = lambda a, b: tuple(sorted((s + facing * a, s + facing * b)))  # noqa: E731
    K.box(st, f"{name}_case", out(0.0, 0.03), (l - 0.36, l + 0.36), (floor + 0.62, floor + 1.52), M.bronze)
    K.box(st, f"{name}_pane", out(0.03, 0.036), (l - 0.25, l + 0.25), (floor + 0.76, floor + 1.18), M.mullion, crisp=True)
    K.box(st, f"{name}_label", out(0.03, 0.036), (l - 0.13, l + 0.13), (floor + 1.32, floor + 1.40), M.gate, crisp=True)
    K.box(st, f"{name}_tag", out(0.036, 0.042), (l - 0.12, l + 0.12), (floor + 0.86, floor + 0.95), M.danger, crisp=True)
    K.box(st, f"{name}_socket", out(0.0, 0.02), (l - facing * 0.42 - 0.06, l - facing * 0.42 + 0.06), (floor + 0.22, floor + 0.38), M.mullion, crisp=True)


def pier(st, M, name: str, s: tuple[float, float], l: tuple[float, float], facing: int, floor: float, top: float) -> None:
    """A white pier up to the ceiling. facing: the way along s that its fire hose looks."""
    K.box(st, name, s, l, (floor, top), M.enclosure, (2.0, 2.0), drop="z- z+")
    tile_foot(st, M, name, s, l, floor)
    face, mid = s[1] if facing > 0 else s[0], sum(l) / 2
    hose_case(st, M, f"{name}_hose", face, facing, mid, floor)
    K.box(st, f"{name}_sign", tuple(sorted((face, face + facing * 0.012))), (mid - 0.19, mid + 0.19), (floor + 2.12, floor + 2.32), M.mullion, crisp=True)


def elevator(st, M, s: tuple[float, float], mid: float, half: float, lobby: float, floor: float, top: float) -> None:
    """From the end room's front s[0] to the glass s[1], whose reader looks south: their right is toward +l."""
    s0, front = s
    back = front - lobby
    for tag, l in (("left", (mid - half, mid - half + 0.10)), ("right", (mid + half - 0.10, mid + half))):
        K.box(st, f"elevator_wall_{tag}", (s0, front - POST), l, (floor, top), M.enclosure, (2.0, 2.0), drop="z- z+ x-")
        tile_foot(st, M, f"elevator_{tag}", (s0, front - POST), l, floor, "y-" if tag == "left" else "y+")
    K.box(st, "elevator_back", (back - 0.10, back), (mid - half + 0.10, mid + half - 0.10), (floor, top), M.enclosure, (2.0, 2.0), drop="z- z+ y- y+")
    Doors.door(st, M, "elevator_door", (back, mid + 0.42, floor), 1, M.clad, Doors.LIFT, across=True, wide=1.07, high=2.13, frame=M.steel)
    # the front: posts, crossbar, panes, and the bronze panels under the two side panes
    deep = (front - POST, front)
    inner = (mid - half + POST + 0.45, mid + half - POST - 0.52)  # the opening between the inner posts
    posts = (mid - half, inner[0] - POST, inner[1], mid + half - POST)
    for k, l in enumerate(posts):
        K.box(st, f"elevator_post_{k}", deep, (l, l + POST), (floor, top), M.bronze, drop="z- z+")
    K.box(st, "elevator_crossbar", deep, inner, (floor + CROSSBAR[0], floor + CROSSBAR[1]), M.bronze, drop="y- y+")
    middle = (front - POST / 2 - 0.006, front - POST / 2 + 0.006)
    for tag, l in (("left", (posts[0] + POST, posts[1])), ("right", (posts[2] + POST, posts[3]))):
        K.box(st, f"elevator_sill_{tag}", (front - POST + 0.02, front - 0.02), l, (floor, floor + SILL), M.bronze, drop="z- y- y+")
        K.box(st, f"elevator_pane_{tag}", middle, l, (floor + SILL, top), M.glass, crisp=True, drop="z- z+ y- y+")
    K.box(st, "elevator_pane_top", middle, inner, (floor + CROSSBAR[1], top), M.glass, crisp=True, drop="z- z+ y- y+")
    K.box(st, "elevator_lamp", (back + 0.35, back + 0.45), (mid - 1.0, mid + 1.0), (top - 0.06, top - 0.01), M.lamp, crisp=True)
    K.bake_lamp(st, "L_elevator", "POINT", (st.x(back + 0.9), mid, top - 0.4), 32.0, (1.0, 0.97, 0.92), shadow_soft_size=0.3)  # [PHOTO] April 2018: white inside
    # [PHOTO] the fare gate behind the left pane: a steel cabinet on a black foot, a black reader on top, a green arrow at its end
    g0, g1, gl = front - 1.75, front - 0.35, (inner[0] - 0.24, inner[0] + 0.04)
    K.box(st, "fare_gate_foot", (g0 + 0.03, g1 - 0.03), (gl[0] + 0.02, gl[1] - 0.02), (floor, floor + 0.10), M.trim, drop="z-")
    K.box(st, "fare_gate", (g0, g1), gl, (floor + 0.10, floor + 1.0), M.clad, (1.0, 1.0))
    K.box(st, "fare_gate_reader", (g1 - 0.42, g1 - 0.14), (gl[0] + 0.04, gl[1] - 0.04), (floor + 1.0, floor + 1.05), M.trim)
    K.box(st, "fare_gate_go", (g1, g1 + 0.004), (gl[0] + 0.07, gl[1] - 0.07), (floor + 0.70, floor + 0.84), M.go, crisp=True)
    # [PHOTO] by the right post: the call box with its plate, and a conduit along the wall
    call = mid + half
    K.box(st, "elevator_call", (front - 0.10, front + 0.05), (call - 0.10, call + 0.06), (floor + 0.80, floor + 1.55), M.steel)
    K.box(st, "elevator_call_plate", (front + 0.05, front + 0.056), (call - 0.08, call + 0.04), (floor + 1.08, floor + 1.14), M.trim, crisp=True)
    K.pipe(st, "elevator_conduit", [(st.x(front - 0.30), call + 0.035, floor + 0.95), (st.x(front - 0.30), call + 0.035, floor + 2.55), (st.x(front - 1.6), call + 0.035, floor + 2.55)], 0.018, M.gate)


def end_room(st, M, end: str, s: float, facing: int, mid: float, half: float, floor: float, top: float) -> None:
    """The fittings on an end room's front at s that looks toward `facing`. The north room has two ways out, the south one a door
    toward our track and the elevator before its middle."""
    out = lambda a, b: tuple(sorted((s + facing * a, s + facing * b)))  # noqa: E731
    K.box(st, f"room_{end}_tiles", out(0.0, TILE_OUT), (mid - half, mid + half), (floor, floor + TILE_HIGH), M.tiles_red, drop="z-")
    for k, side in enumerate((-1, 1) if end == "out" else (-1,)):
        l = mid + side * DOOR_AT
        left = side * facing < 0  # the door on the left as one faces the room (checked against the cab and platform pictures)
        paint, look, edge = (M.enclosure, EXIT_DOOR, M.gate) if end != "out" else north_door(M, left)
        Doors.door(st, M, f"room_{end}_door_{k}", (s, l, floor), facing, paint, look, across=True, wide=DOOR_WIDE, frame=edge, hinge=side * facing)
        if end == "out" and left:
            north_door_marks(st, out, f"room_{end}_door_{k}", l, floor)
        if end == "out":
            exit_board(st, M, f"room_{end}_exit_{k}", s + facing * 0.12, facing, l, floor + 2.45, half - DOOR_AT)
            small = not left  # [CABCAM] the cream door's notice is smaller than the grey door's; both read dark on their doors
            wide, high = (0.16, 0.20) if small else (0.24, 0.32)
            K.box(st, f"room_{end}_door_{k}_notice", out(0.045, 0.049), (l - wide / 2, l + wide / 2), (floor + 1.45, floor + 1.45 + high), paint_of("nb_notice_dark", (0.10, 0.11, 0.13)), crisp=True)
    if end == "out":
        north_middle(st, M, out, mid, floor, s, facing)
    if end == "out":
        for k, side in enumerate((-1, 1)):  # [CABCAM] 393.30 and 393.44 s: a short yellow upright at each outer corner, by the gates
            l = mid + side * (half - POST_IN)
            K.box(st, f"room_{end}_upright_{k}", out(0.0, POST_SIDE), (l - POST_SIDE / 2, l + POST_SIDE / 2), (floor, floor + POST_HIGH), paint_of("nb_upright", (0.92, 0.72, 0.06)))
    K.bake_lamp(st, f"L_room_{end}", "POINT", (st.x(s + facing * 0.9), mid - 1.7, top - 0.4), 30.0, (1.0, 0.96, 0.90), shadow_soft_size=0.3)
    if end == "out":
        K.bake_lamp(st, f"L_room_{end}_l", "POINT", (st.x(s + facing * 0.9), mid + 1.7, top - 0.4), 30.0, (1.0, 0.96, 0.90), shadow_soft_size=0.3)


def paint_of(name: str, colour: tuple[float, float, float], rough: float = 0.5, metal: float = 0.0):
    import bpy
    return bpy.data.materials.get(K.PREFIX + name) or K.material(name, colour, rough, metal=metal)


def north_door(M, left: bool):
    """[CABCAM] 393.20 to 393.44 s: the north room's left door is a clear mid grey, its kick plate and push bar darker
    (north_door_marks draws those); the right one is cream, a step darker than the wall, with a dark edge. The paints are set lower than
    they look in the film, because the baked light on this wall lifts them nearly threefold. left: the door on the left as one faces the room.
    Returns the leaf's paint, its look and its frame's paint."""
    if left:
        return paint_of("nb_door_grey", (0.17, 0.18, 0.19)), Doors.Look("none"), M.gate
    return paint_of("nb_door_cream", (0.36, 0.32, 0.24)), Doors.Look("bar", kick=False), paint_of("nb_door_edge", (0.16, 0.15, 0.14))


def north_door_marks(st, out, name: str, l: float, floor: float) -> None:
    """[CABCAM]: the grey door's dark kick plate and dark push bar, a little proud of the leaf."""
    dark = paint_of("nb_door_marks", (0.07, 0.07, 0.08), 0.6)
    half = DOOR_WIDE / 2 - 0.05
    K.box(st, f"{name}_kick", out(0.046, 0.050), (l - half, l + half), (floor + 0.04, floor + 0.30), dark, crisp=True)
    K.box(st, f"{name}_bar", out(0.060, 0.095), (l - half + 0.05, l + half - 0.05), (floor + 0.98, floor + 1.04), dark)


def north_middle(st, M, out, mid: float, floor: float, s: float, facing: int) -> None:
    """[CABCAM] 393.20 to 393.44 s: between the north room's doors a cooler panel, a little proud of the wall with a dark
    reveal round it so it reads as set in; on it a white notice with a heading, a few lines and a big number (BART's 988 notice
    as drawn for Embarcadero from its film, lines as bars since none can be read) and below that a dark-framed cabinet with a glass
    front and a handle (what is inside cannot be made out, so nothing is drawn there)."""
    a, b, low, high = mid - PANEL_HALF, mid + PANEL_HALF, floor + 0.12, floor + 2.30
    K.box(st, "room_out_panel_reveal", out(0.002, 0.006), (a - 0.03, b + 0.03), (low - 0.03, high + 0.03), paint_of("nb_reveal", (0.15, 0.16, 0.17)), crisp=True)
    K.box(st, "room_out_panel", out(0.006, 0.010), (a, b), (low, high), paint_of("nb_panel_cool", (0.26, 0.31, 0.38)), crisp=True)
    K.box(st, "room_out_notice", out(0.010, 0.013), (mid - 0.30, mid + 0.30), (floor + 1.55, floor + 2.20), M.gate, crisp=True)
    notice_print(st, out, mid, floor + 2.10, s, facing)
    K.box(st, "room_out_cabinet", out(0.010, 0.10), (mid - 0.28, mid + 0.28), (floor + 0.62, floor + 1.32), paint_of("nb_cabinet", (0.14, 0.14, 0.15), 0.5, 0.0))
    K.box(st, "room_out_cabinet_front", out(0.102, 0.106), (mid - 0.23, mid + 0.23), (floor + 0.68, floor + 1.26), paint_of("nb_cabinet_glass", (0.70, 0.74, 0.77), 0.15, 0.0), crisp=True)
    hand = mid + facing * 0.18  # [GUESS] the handle on the right as one faces it
    K.box(st, "room_out_cabinet_handle", out(0.106, 0.124), (hand - 0.012, hand + 0.012), (floor + 0.86, floor + 1.08), paint_of("nb_cabinet", (0.14, 0.14, 0.15), 0.5, 0.0))


def notice_print(st, out, mid: float, top: float, s: float, facing: int) -> None:
    """BART's 988 notice as Embarcadero's drawing of it (data/stations/embarcadero/tex/notice_988.png, [FILM] 46520): four grey
    lines, a big red 988, two grey lines. After the bake pipeline/north_berkeley_notice.py puts real words in the bars' place. Drawn as parts, not a picture, so it goes into the baked model without a new image.
    Laid out in that drawing's pixels (300 wide), from its top left as one faces the notice."""
    import math
    k = 0.56 / 300  # metres a pixel
    at = lambda px: mid - facing * 0.28 + facing * px * k  # noqa: E731  the drawing's x, along the wall
    grey, red = paint_of("nb_notice_grey", (0.42, 0.42, 0.42)), paint_of("nb_notice_red", (0.62, 0.07, 0.08))
    for i, (x1, y) in enumerate(((250, 22), (230, 42), (260, 62), (210, 82), (240, 190), (200, 208))):
        K.box(st, f"room_out_notice_line_{i}", out(0.013, 0.014), tuple(sorted((at(40), at(x1)))), (top - (y + 10) * k, top - y * k), grey, crisp=True)
    t = K.text(st, "room_out_notice_988", "988", 0.13, red, font=NOTICE_FONT, crisp=True)
    t.location = (st.x(s + facing * 0.0142), mid, top - 168 * k)  # its baseline under the middle of the drawing's 988
    t.rotation_euler = (math.pi / 2, 0, math.pi / 2 if facing > 0 else -math.pi / 2)


def exit_board(st, M, name: str, s: float, facing: int, l: float, u: float, room: float) -> None:
    """[CABCAM] the lit EXIT EMERGENCY ONLY over a door, against the wall."""
    import amber_boards as A
    import north_berkeley_signs as Signs
    A.board(st, M, name, s, l, u, {facing: A.Face(None, small=("EMERGENCY ONLY",))}, wide=min(EXIT_WIDE, 2 * room), high=Signs.WAY_HIGH)


def round_bench(st, M, name: str, s: float, mid: float, floor: float) -> None:
    """[PHOTO] 2016 1: a round concrete seat 1.17 m wide on a narrower drum, its height a third of its width."""
    K.cylinder(st, f"{name}_drum", s, mid, (floor, floor + 0.35), 0.40, M.bench, 24)
    K.cylinder(st, f"{name}_seat", s, mid, (floor + 0.33, floor + 0.45), 0.585, M.bench, 32, caps=True)
