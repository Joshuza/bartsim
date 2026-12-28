"""The signs and small fittings of North Berkeley's platform: the name bands with their lamps, the words on the boards
before the escalators, the ELEVATOR boards of the northern pier and a lit poster (build_station_north_berkeley.py).

Everything here is drawn "crisp": it lights itself and stays out of the baked light. So it can change without a new bake
(BAKE_CHUNKS=none, station_baking.py).

Sources:
  [PHOTO]  Commons, "North Berkeley BART station 2016 1, 2, 3" and "North Berkeley BART station platform January 2026":
           a grey board with the station's name hangs over each platform edge and faces the platform, a lamp along its top;
           a beam of three black boards before the escalator, the trains' ways on each side of EXIT.
           "Platform elevator at North Berkeley station, April 2018": a board "EXIT EMERGENCY ONLY" on each side of the lift.
  [CABCAM] yYVpPqd66FA, 390 to 393 s: the bands at about 6, 15 and 30 m; the white box with a brown foot, a framed
           map at eye height on its south face and a small dark board high on the side toward our track.
"""
from __future__ import annotations

import amber_boards as A
import dark_boards
import station_kit as K

INCH = dark_boards.INCH
BAND_EVERY = 14.4  # [PHOTO] two of the wall's strips apart
LAMP_LONG, LAMP_IN, LAMP_U = 1.5, (0.255, 0.445), (4.21, 4.32)  # [PHOTO] January 2026: a box of its own toward the platform and a little higher
BAND_TOP = 4.19  # [CABCAM] just under the dark fascia; over a passenger's head by 2.8 m
WAY_WIDE, WAY_HIGH = 60 * A.INCH, 10 * A.INCH  # [PHOTO] one of the beam's three boards, six times as long as it is high; the inches [GUESS]
BAND_IN = 0.175  # [PHOTO] January 2026: out in the dark beside the coffer; in from the platform's edge, clear of the train
FRAME_OUT = 0.014  # [PHOTO] the dark channel round a board stands proud of it
POST_AT, POST_WIDE = 0.27, 0.045  # [PHOTO] two flat posts go up to the steel; from the middle, as a part of the width
ELEVATOR_WIDE, ELEVATOR_HIGH = 0.72, 0.15  # [YOUTUBE] beside the pier, 1.95 m wide


def name_bands(st: K.Station, M, name: str, s: tuple[float, float], edges: tuple[float, float], chord: tuple[float, float]) -> None:
    """A name board every BAND_EVERY over both platform edges (right, left), read from the platform's middle. Each hangs on two flat
    posts from the trusses' bar along the track, and so does its lamp. chord: that bar's middle in from the edge, its underside."""
    b = dark_boards.BOARDS[name]
    wide, high, rim, deep = b.wide * INCH, b.high * INCH, b.rim * INCH, dark_boards.HALF + FRAME_OUT
    for k in range(int((s[1] - s[0]) / BAND_EVERY) + 1):
        at = s[0] + k * BAND_EVERY
        for side, edge, inward in (("r", edges[0], 1), ("l", edges[1], -1)):
            tag = f"{side}_{k}"
            l = edge + inward * BAND_IN
            across = lambda p, q: tuple(sorted((edge + inward * p, edge + inward * q)))  # noqa: B023, E731
            part = lambda what, x, y, u, mat, **more: K.box(st, f"band_{tag}_{what}", x, y, u, mat, crisp=True, **more)  # noqa: B023, E731
            dark_boards.board(st, M, name, f"band_{tag}", at, l, BAND_TOP, (inward,))
            x0, x1, u0, u1 = at - wide / 2, at + wide / 2, BAND_TOP - high, BAND_TOP
            for what, x, u in (("top", (x0 - rim, x1 + rim), (u1, u1 + rim)), ("foot", (x0 - rim, x1 + rim), (u0 - rim, u0)), ("end_0", (x0 - rim, x0), (u0, u1)), ("end_1", (x1, x1 + rim), (u0, u1))):
                part(f"frame_{what}", x, (l - deep, l + deep), u, M.trim)
            a, b1 = at - LAMP_LONG / 2, at + LAMP_LONG / 2
            part("lamp_box", (a, b1), across(*LAMP_IN), LAMP_U, M.fixture)
            part("lamp", (a + 0.03, b1 - 0.03), across(LAMP_IN[0] + 0.02, LAMP_IN[1] - 0.02), (LAMP_U[0] - 0.006, LAMP_U[0]), M.lamp, drop="z+")
            for j, x in enumerate((at - POST_AT * wide, at + POST_AT * wide)):
                span = (x - POST_WIDE / 2, x + POST_WIDE / 2)
                part(f"post_{j}", span, (l - 0.01, l + 0.01), (u1 + rim, chord[1]), M.trim, drop="z-")
                part(f"arm_{j}", span, across(BAND_IN + 0.01, LAMP_IN[1] - 0.03), (chord[1] - 0.016, chord[1]), M.trim)
                part(f"strap_{j}", span, across(LAMP_IN[1] - 0.05, LAMP_IN[1] - 0.03), (LAMP_U[1], chord[1] - 0.016), M.trim, drop="z- z+")


def way_beam(st: K.Station, M, tag: str, s: float, mid: float, u: float, forward: bool, hang: float) -> None:
    """The three boards across the platform at s, for people who walk `forward` to the escalator: the trains of the track at
    each hand, with an arrow to it, and EXIT straight on. The photo shows only RICHMOND, in capitals; the line ends
    on the southbound side are today's [GUESS]."""
    d = 1 if forward else -1
    north, south = ("RICHMOND", False), ("BERRYESSA\nMILLBRAE", True)
    for hand, (words, plane) in (("left", south if forward else north), ("right", north if forward else south)):
        toward = d if hand == "left" else -d  # in l, which grows to the left of someone who walks north
        face = A.Face(f"down_{hand}", words, plane=plane, end=-1 if hand == "left" else 1, apart=not plane)
        A.board(st, M, f"way_{tag}_{hand}", s, mid + toward * WAY_WIDE, u, {-d: face}, wide=WAY_WIDE, high=WAY_HIGH, hang=hang)
    A.board(st, M, f"way_{tag}_exit", s, mid, u, {-d: A.Face("up", end=1, apart=True)}, wide=WAY_WIDE, high=WAY_HIGH, hang=hang)


def lift_boards(st: K.Station, M, s: float, l: tuple[float, float], u: float, facing: int, hang: float) -> None:
    """[PHOTO] EXIT EMERGENCY ONLY on each side of the lift's box, whose sides are l, read by people who come to it."""
    for k, at in enumerate((l[0] - 0.12 - WAY_WIDE / 2, l[1] + 0.12 + WAY_WIDE / 2)):
        A.board(st, M, f"lift_exit_{k}", s, at, u, {facing: A.Face(None, small=("EMERGENCY ONLY",))}, wide=WAY_WIDE, high=WAY_HIGH, hang=hang)


def elevator_ways(st: K.Station, M, s: float, l: tuple[float, float], u: float, hang: float) -> None:
    """[YOUTUBE] zhhnBfexr2o t2.5: a small ELEVATOR board on each side of the northern pier. Its arrow turns back: the elevator is
    at the other end of the platform."""
    import sign_lettering as T
    import way_boards as W
    W._materials(M)
    for k, (edge, out) in enumerate(((l[0], -1), (l[1], 1))):
        at = edge + out * (0.04 + ELEVATOR_WIDE / 2)
        a, b = at - ELEVATOR_WIDE / 2, at + ELEVATOR_WIDE / 2
        K.box(st, f"elevator_way_{k}", (s - 0.03, s + 0.03), (a, b), (u - ELEVATOR_HIGH / 2, u + ELEVATOR_HIGH / 2), M.sign_dark, crisp=True)
        for j, h in enumerate((-0.045, 0.045)):  # two pins into the pier
            K.box(st, f"elevator_way_{k}_pin_{j}", (s - 0.012, s + 0.012), tuple(sorted((edge, edge + out * 0.04))), (u + h - 0.012, u + h + 0.012), M.sign_dark, crisp=True, drop="y- y+")
        T.line(st, f"elevator_way_{k}_words", "ELEVATOR", 0.058, (s - 0.035, at + 0.09, u - 0.029), -1, M.way_white, font=T.OLD_FONT, across=True)
        # the reader looks north, so their right hand is at the lower l: a white square with a hooked arrow
        m = a + 0.10
        K.box(st, f"elevator_way_{k}_square", (s - 0.036, s - 0.03), (m - 0.055, m + 0.055), (u - 0.055, u + 0.055), M.way_white, crisp=True)
        for j, (p, q, w0, w1) in enumerate(((-0.03, 0.03, 0.018, 0.030), (-0.03, -0.018, -0.03, 0.030), (0.006, 0.030, -0.03, -0.018), (-0.03, 0.03, -0.03, -0.018))):
            if j != 2:
                K.box(st, f"elevator_way_{k}_arrow_{j}", (s - 0.040, s - 0.036), (m + p, m + q), (u + w0, u + w1), M.sign_dark, crisp=True)


def map_case(st: K.Station, M, name: str, s: float, l: tuple[float, float], u: tuple[float, float], north: bool = False) -> None:
    """A lit map and notices on a south face at s (or a north face). Its left, for someone who looks north, is toward +l."""
    a, b = (l[0], l[1]) if north else (l[1], l[0])
    K.picture(st, name, (st.x(s), a, u[1]), (0.0, b - a, 0.0), (0.0, 0.0, u[0] - u[1]), M.map_case)
