"""San Bruno's signs, all of them crisp parts, so they can change without a new bake: white lit boards on
the lamp channels, white plates with screws on the walls, the trains' black boards and green Exit boards at the stairs.

[PHOTO] Wikimedia Commons, data/reference/stations/san_bruno: "South end of San Bruno station platform June 2018" (lit board, plate,
        "1 Millbrae" and "2 Richmond, Antioch, ..." before the stairs), "Platforms of San Bruno BART station 20260813" (the same
        boards today, the green one beside the stairs). Its "Warm Springs" is Berryessa on today's maps.
        Measured in the second photo (data/stations/signs_1215/sb_exit_place.py): the green board is two thirds of the usual
        size, hangs in the middle of the platform on the cross channel under the hall's end wall, its top 0.3 m under it.
        In the first photo the trains' boards hang one arch before that: the one of one line is small and on longer rods,
        both end right under the edge channels (measured in the photo at its full size, against the channel). "No Smoking" strips were peeling in 2018, blank
        in 2019 and gone in 2026, so there are none. The channel over the south climb read EXIT, Millbrae, San Francisco/East Bay, EXIT in
        August 2015 and is blank in 2026, so the same words on the north one (April 2017) are left out too.
        "platform April 2017": the green board of the north climb begins with an arrow up at its left. "Train arrives ...", "San Bruno
        station 02": small green Elevator boards hang over both edges near the elevator, their arrow toward it.
[CABCAM] yYVpPqd66FA, 51.1 to 52.5 s: a second set of the trains' boards north of the hall, a green board before the second climb.
[GUESS] what the Elevator boards say on their other side.

Imported by build_station_san_bruno.py. Its checks run without Blender: python3 blender/san_bruno_signs.py
"""
from __future__ import annotations

import lit_boards
import san_bruno_hall as W
import wall_names
import way_boards

NAME, STATION = "San Bruno", "san_bruno"
CHANNEL_HALF = 0.225  # station_fittings.lamp_beam
LIT_HALF = CHANNEL_HALF + 0.05  # [PHOTO] the case wraps the channel and stands a little proud of it
LIT_U = 0.25  # the board's middle over the channel's underside
# [CABCAM 43 to 52] framed boards on the wall by the Richmond-bound track: their middles, measured from the name plates beside them, and what
# colour they are. The exposure draws everything a metre longer (the 1.5 m plates too), so 2.8 m in the film are 1.75. [GUESS] what they show.
BOARDS, BOARD_U, BOARD_WIDE = ((-11977.5, "brown"), (-11970.1, "grey"), (-11958.0, "blue"), (-11950.6, "pale")), (1.0, 2.24), 1.75
PLATE_TOP = 2.72  # [CABCAM] just under the rail between the two tiers of the wall
TRAINS = {1: ("1", ("Millbrae",)), -1: ("2", ("Richmond, Antioch,", "Dublin/Pleasanton, Berryessa"))}  # by the side of l their track is on
TRAINS_UNDER = {1: 0.46, -1: 0.385}  # [PHOTO 2018] the board's middle under the channel, by side
TRAINS_LONG = {1: 1.11, -1: 1.74}
SHAPES = {1: way_boards.Shape(0.166, 0.126, 0.077, (0.0,), 0.0, 0.071, 0.138, 0.097),
          -1: way_boards.Shape(0.290, 0.126, 0.0737, (0.076, -0.058), 0.063, 0.085)}
TRAINS_RODS = 0.24  # of its length, each side of the middle
GREEN_SIZE, GREEN_UNDER = 2 / 3, 0.40  # [PHOTO] its scale, and its middle under the channel
EXITS = ((W.arch(1), 1), (W.arch(3), 1), (W.arch(11), -1))  # [PHOTO, CABCAM] the channel, and the way its readers walk
TRAINS_AT = (W.arch(0), W.arch(12))  # [PHOTO 2018, CABCAM]
ELEVATOR_AT = W.arch(6)  # [CABCAM]
PLACES = (*(s for s, _ in EXITS), *TRAINS_AT, ELEVATOR_AT)


def toward_lift(s: float) -> int:
    return 1 if s < sum(W.LIFT) / 2 else -1


def name_board(st, M, name: str, s: float, l: float, under: float) -> None:
    """under: the channel's underside."""
    between = W.HALL[0] < s < W.HALL[1]  # [PHOTO] San_Bruno_station_01: the way to both climbs, the lift and a stair one way, an escalator and a stair the other
    lit_boards.board(st, M, name, NAME, s, l, under + LIT_U, to=toward_lift(s), down=False, escalator=not between, back=("escalator", "stairs") if between else (), half=LIT_HALF)


def wall_plate(st, M, name: str, s: float, wall: float, facing: int) -> None:
    wall_names.plate(st, STATION, name, s, wall + facing * 0.08, PLATE_TOP, facing, M)


def boards(st, M, wall: float) -> None:
    import station_details as D
    for k, (s, colour) in enumerate(BOARDS):
        D.map_case(st, name=f"wall_board_{k}", s=s, l=wall + 0.06, u=BOARD_U, width=BOARD_WIDE, frame=M.cap, poster=getattr(M, f"board_{colour}"), facing=1, proud=0.006)


def shrink(st, parts: list, at: tuple[float, float, float], size: float) -> None:
    """Make these parts smaller around one point (s, l, u), across and up. They keep their depth, so that no layer sinks into the one behind it."""
    from mathutils import Matrix, Vector
    middle = Matrix.Translation(Vector((st.x(at[0]), at[1], at[2])))
    for o in parts:
        own, to = o.matrix_basis.copy(), middle @ Matrix.Diagonal((1.0, size, size, 1.0)) @ middle.inverted()
        if o.type == "FONT":  # a text's letters do not follow its data's transform
            o.matrix_basis = to @ own
        else:
            o.data.transform(own.inverted() @ to @ own)


def exit_board(st, M, name: str, s: float, l: float, u: float, walk: int, top: float) -> None:
    """walk: the way (+1 or -1 in s) its reader walks. top: what it hangs from."""
    row = way_boards.Row(way_boards.GREEN, "Exit", ("stairs", "exit"), "up", "right", True)
    if walk < 0:  # [PHOTO 2017] at the north climb it begins at the left, and has the escalator too
        row = way_boards.Row(way_boards.GREEN, "Exit", ("stairs", "escalator", "exit"), "up", "left", True)
    before = set(st.coll.objects)
    way_boards.board(st, M, name, {-walk: (row,)}, s, l, u, wide=way_boards.SHORT, row=way_boards.ROW)
    shrink(st, [o for o in st.coll.objects if o not in before], (s, l, u), GREEN_SIZE)
    reach = GREEN_SIZE * way_boards.SHORT
    way_boards.rods(st, M, name, [(s, l + w * reach) for w in (-0.27, 0.25)], u + GREEN_SIZE * (way_boards.ROW / 2 + way_boards.CASE_RIM), lambda _s, _l: top)


def elevator_board(st, M, name: str, s: float, l: float, u: float, side: int, top: float) -> None:
    """Over the edge at the `side` of l, read from both ways, its arrow toward the middle of the platform."""
    faces = {}
    for f in (-1, 1):  # the reader's right is +l on the face that looks to +s
        to = "left" if side * f > 0 else "right"
        faces[f] = (way_boards.Row(way_boards.GREEN, "Elevator", ("elevator", "exit", "wheelchair"), to, to),)
    before = set(st.coll.objects)
    way_boards.board(st, M, name, faces, s, l, u, wide=way_boards.SHORT, row=way_boards.ROW)
    shrink(st, [o for o in st.coll.objects if o not in before], (s, l, u), GREEN_SIZE)
    reach = GREEN_SIZE * way_boards.SHORT
    way_boards.rods(st, M, name, [(s, l + w * reach) for w in (-0.27, 0.27)], u + GREEN_SIZE * (way_boards.ROW / 2 + way_boards.CASE_RIM), lambda _s, _l: top)


def hanging(st, M, L, beams: list[float], under: float) -> None:
    """The boards under the cross channels: green ones before the climbs, the trains' boards, and those at the elevator."""
    edge = {1: L.left - 0.55, -1: L.right + 0.55}
    on = lambda s: min(beams, key=lambda b: abs(b - s))  # noqa: E731
    for k, (s, walk) in enumerate(EXITS):
        exit_board(st, M, f"exit_{k}", on(s), L.mid, under - GREEN_UNDER, walk, under)
    for k, s in enumerate(TRAINS_AT):
        for side, (number, lines) in TRAINS.items():
            name, shape, long, u = f"trains_{k}_{side}", SHAPES[side], TRAINS_LONG[side], under - TRAINS_UNDER[side]
            l = edge[side] - side * (0.22 + long / 2)
            way_boards.trains(st, M, name, number, lines, on(s), l, u, toward=side, plane=number == "1", beside=True, long=long, shape=shape)
            way_boards.rods(st, M, name, [(on(s), l + w * long) for w in (-TRAINS_RODS, TRAINS_RODS)], u + shape.high / 2 + way_boards.CASE_RIM, lambda _s, _l: under)
    for side in (-1, 1):
        elevator_board(st, M, f"elevator_{side}", on(ELEVATOR_AT), edge[side] - side * 0.75, under - GREEN_UNDER, side, under)


def check() -> None:
    assert toward_lift(W.HALL[0]) == 1 and toward_lift(W.HALL[1]) == -1
    assert PLATE_TOP - wall_names.size(STATION)[1] > 1.5


if __name__ == "__main__":
    check()
    print("san_bruno_signs: checks passed")
