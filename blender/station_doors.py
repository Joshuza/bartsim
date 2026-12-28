"""Doors in the stations' walls: staff rooms, plant rooms and emergency exits. They were flat coloured slabs.

A door is a steel frame on the wall with the leaf lying lower inside it and a dark gap all round, then its hardware. Where the
wall leaves a real hole behind it, `recess` sets the leaf that deep into it. Lifts have hall_fittings.lift_door.

Sources:
  [VISIT]   Downtown Berkeley, an unpublished photo: leaf and narrow frame in one orange, three hinges in
            the same paint, a round knob on a tall steel plate, a louvre at the foot, a red notice and a small black plate up high.
  [FRAME]   MacArthur, a public platform video of February 2026 (7wOTtEzvqhg, 0:27 to 0:59): navy leaf, black hinges, lever,
            louvre, a small dark plate up high. The end houses' doors are the same navy.
  [PHOTO]   Commons. "South emergency exit at South San Francisco station, December 2020": two pale leaves set back in a pale frame,
            push bars with black end boxes and upright rods. "North emergency exit at 16th Street Mission station, December 2020":
            one white leaf with a push bar and a small upright pane, a narrow white frame.
  [ASSUMED] sizes not measured in a photo: 1.5 mm steel frames 5 cm wide and 3 in hinges are the usual American hollow metal door.
"""
from __future__ import annotations

import math
from types import SimpleNamespace
from typing import NamedTuple

import station_kit as K

FRAME, PROUD = 0.05, 0.03  # the frame's width on the wall, and how far it stands off it
GAP, FLOOR_GAP = 0.006, 0.012  # the dark lines round a leaf and under it
THIN = 0.01  # a part thinner than this is only its front: its edges are not seen, and each would take a place in the light picture
LEAF_AT = 0.006  # the leaf's face over the wall: 24 mm lower than the frame's
EXIT_BAR = 1.0  # a push bar's height
KNOB = ((0.030, 0.0), (0.030, 0.005), (0.011, 0.007), (0.011, 0.038), (0.024, 0.042), (0.031, 0.051), (0.028, 0.062), (0.016, 0.069), (0.0, 0.070))  # (radius, off the leaf)


class Look(NamedTuple):
    """What one door has on it. handle: knob, lever, bar, or none for a lift's sliding leaves. call: a lift's call plate. notices: the red notice and the small black plate.
    plate: only a small dark plate up high."""
    handle: str = "lever"
    leaves: int = 1
    louvre: bool = False
    pane: bool = False
    kick: bool = False
    closer: bool = False
    notices: bool = False
    plate: bool = False
    dark_hinges: bool = False
    call: bool = False


STAFF = Look("knob", louvre=True, notices=True)  # [VISIT]
ROOM = Look("lever", louvre=True, plate=True, dark_hinges=True)  # [FRAME]
ROOM_PAIR = Look("lever", leaves=2, louvre=True)  # two leaves of the same
PLAIN = Look("lever", kick=True, closer=True)
EXIT = Look("bar", pane=True)  # [PHOTO] 16th Street
EXIT_PAIR = Look("bar", leaves=2, closer=True)  # [PHOTO] South San Francisco
CABINET = Look("lever", leaves=2)  # low steel doors on a plant box
LIFT = Look("none", leaves=2, call=True)


def materials(M) -> SimpleNamespace:
    """The hardware's colours, made once for a station."""
    if not hasattr(M, "door_parts"):
        m = K.material
        M.door_parts = SimpleNamespace(
            steel=m("door_steel", (0.55, 0.55, 0.54), 0.35, 0.7), dark=m("door_dark", (0.012, 0.012, 0.013), 0.6),
            red=m("door_red", (0.50, 0.025, 0.02), 0.5), white=m("door_white", (0.78, 0.78, 0.75), 0.5), glass=m("door_pane", (0.05, 0.06, 0.065), 0.12))
    return M.door_parts


def step(M):
    """The plain concrete of a doorstep."""
    if not hasattr(M, "door_step"):
        M.door_step = K.material("door_step", (0.40, 0.39, 0.37), 0.9)
    return M.door_step


def door(st: K.Station, M, name: str, at: tuple[float, float, float], facing: int, paint, look: Look = PLAIN, *, across: bool = False,
         wide: float = 0.92, high: float = 2.1, frame=None, hinge: int = -1, recess: float = 0.0) -> None:
    """A door in an upright wall. at: (s, l, u) of its foot's middle on the wall's face. facing: the l direction the face looks,
    or the s direction for a wall across the track (across=True). wide, high: the opening, the frame goes round it. paint: the
    leaf; frame: its frame, the same paint when None. hinge: -1 at the left of somebody who faces it, 1 at the right."""
    s, l, u = at
    P, frame = materials(M), frame or paint
    right = facing if across else -facing  # the way the right hand points along the wall
    away = ("x" if across else "y") + ("-" if facing > 0 else "+")

    def put(part: str, x: tuple[float, float], out: tuple[float, float], z: tuple[float, float], mat, drop: str = ""):
        """A box by its place to the right of the middle, off the wall and over the floor, without the side against the wall."""
        if out[1] - out[0] < THIN:
            drop = ("y- y+" if across else "x- x+") + " z- z+"
        side = tuple(sorted(((l if across else s) + right * v for v in x)))
        deep = tuple(sorted(((s if across else l) + facing * v for v in out)))
        ss, ll = (deep, side) if across else (side, deep)
        return K.box(st, f"{name}_{part}", ss, ll, (u + z[0], u + z[1]), mat, drop=f"{away} {drop}".strip())

    def spun(part: str, x: float, out: float, z: float, outline, mat):
        """A round thing whose axis stands straight out of the wall."""
        side, deep = (l if across else s) + right * x, (s if across else l) + facing * out
        made = K.lathe(st, f"{name}_{part}", list(outline), *((deep, side) if across else (side, deep)), u + z, mat, 12)
        made.rotation_euler = (0.0, facing * math.pi / 2, 0.0) if across else (-facing * math.pi / 2, 0.0, 0.0)

    half, back = wide / 2, -recess
    face = back + LEAF_AT
    for k, e in enumerate((-1, 1)):
        put(f"jamb_{k}", tuple(sorted((e * half, e * (half + FRAME)))), (back, PROUD), (0.0, high + FRAME), frame, "z-")
    put("head", (-half, half), (back, PROUD), (high, high + FRAME), frame)
    put("gap", (-half, half), (back, back + 0.003), (0.0, high), P.dark, "z- z+")
    span = (wide - GAP * (look.leaves + 1)) / look.leaves
    for k in range(look.leaves):
        a = -half + GAP + k * (span + GAP)
        _leaf(put, spun, P, f"{k}", (a, a + span), face, high, paint, look, hinge if look.leaves == 1 else (-1, 1)[k], frame)
    if look.call:  # on the right of somebody who faces the door
        put("call", (half + FRAME + 0.15, half + FRAME + 0.29), (0.0, 0.015), (0.92, 1.22), P.steel)
        put("button", (half + FRAME + 0.20, half + FRAME + 0.24), (0.015, 0.023), (1.05, 1.09), P.white)
    if look.notices:
        _notices(st, put, P, name, at, facing, across, right, half, face, high, -hinge)


def _leaf(put, spun, P, k: str, x: tuple[float, float], face: float, high: float, paint, look: Look, hinge: int, frame) -> None:
    a, b = x
    top = high - GAP
    put(f"leaf_{k}", x, (face - 0.004, face), (FLOOR_GAP, top), paint)
    hung = a if hinge < 0 else b
    for j, z in enumerate((0.22, high / 2, high - 0.24) if look.handle != "none" else ()):  # three hinges stand in the gap
        put(f"hinge_{k}_{j}", (hung - 0.012, hung + 0.012), (face, face + 0.016), (z - 0.05, z + 0.05), P.dark if look.dark_hinges else frame)
    lock, inward = (b, -1) if hinge < 0 else (a, 1)  # the lock's edge, and the way from it to the hinges
    span = lambda p, q: tuple(sorted((lock + inward * p, lock + inward * q)))  # noqa: E731
    if look.handle == "bar":
        put(f"bar_{k}", (a + 0.07, b - 0.07), (face + 0.035, face + 0.065), (EXIT_BAR - 0.025, EXIT_BAR + 0.025), P.steel)
        for j, p in enumerate(((a + 0.05, a + 0.11), (b - 0.11, b - 0.05))):
            put(f"bar_end_{k}_{j}", p, (face, face + 0.075), (EXIT_BAR - 0.045, EXIT_BAR + 0.045), P.dark)
        if look.leaves == 2:
            for j, z in enumerate(((0.05, EXIT_BAR - 0.045), (EXIT_BAR + 0.045, top - 0.03))):
                put(f"rod_{k}_{j}", span(0.073, 0.087), (face + 0.02, face + 0.034), z, P.steel)
    elif look.handle != "none":
        put(f"plate_{k}", span(0.035, 0.105), (face, face + 0.004), (0.86, 1.10), P.steel)
        put(f"lock_{k}", span(0.056, 0.084), (face + 0.004, face + 0.015), (1.036, 1.064), P.steel)
        if look.handle == "knob":
            spun(f"knob_{k}", lock + inward * 0.07, face + 0.004, 0.96, KNOB, P.steel)
        else:
            put(f"neck_{k}", span(0.058, 0.082), (face + 0.004, face + 0.045), (0.948, 0.972), P.steel)
            put(f"lever_{k}", span(0.058, 0.185), (face + 0.045, face + 0.060), (0.948, 0.972), P.steel)
    if look.louvre:
        m, w = (a + b) / 2, (b - a) / 2 - 0.13
        put(f"louvre_{k}", (m - w, m + w), (face, face + 0.0028), (0.15, 0.55), P.dark)
        for j, (p, q, z) in enumerate(((m - w - 0.02, m - w, (0.13, 0.57)), (m + w, m + w + 0.02, (0.13, 0.57)), (m - w, m + w, (0.13, 0.15)), (m - w, m + w, (0.55, 0.57)))):
            put(f"louvre_edge_{k}_{j}", (p, q), (face, face + 0.012), z, paint)
        K.array(put(f"louvre_slat_{k}", (m - w, m + w), (face, face + 0.008), (0.165, 0.187), paint), 10, 0.0385, axis=2)
    if look.pane:  # [PHOTO] 16th Street: a small upright pane at eye height
        m = (a + b) / 2
        put(f"pane_edge_{k}", (m - 0.085, m + 0.085), (face, face + 0.007), (1.33, 1.65), P.steel)
        put(f"pane_{k}", (m - 0.065, m + 0.065), (face, face + 0.009), (1.35, 1.63), P.glass)
    if look.plate:
        put(f"plate_high_{k}", span(0.10, 0.16), (face, face + 0.004), (high - 0.42, high - 0.35), P.dark)
    if look.kick:
        put(f"kick_{k}", (a + 0.03, b - 0.03), (face, face + 0.003), (0.04, 0.27), P.steel)
    if look.closer:
        c = hung + (0.10 if hinge < 0 else -0.10)
        far = c + (0.27 if hinge < 0 else -0.27)
        put(f"closer_{k}", tuple(sorted((c, far))), (face, face + 0.055), (top - 0.10, top - 0.04), P.steel)
        put(f"closer_arm_{k}", tuple(sorted((far - 0.012, far + 0.012))), (face + 0.02, face + 0.05), (top - 0.04, high + 0.01), P.steel)


def _notices(st, put, P, name: str, at, facing: int, across: bool, right: int, half: float, face: float, high: float, side: int) -> None:
    """[VISIT] a red notice and a white and red sheet near the top of the lock's side, and a small black plate under them."""
    import sign_lettering as T
    x = side * (half - 0.22)
    put("notice", (x - 0.075, x + 0.075), (face, face + 0.003), (high - 0.52, high - 0.30), P.red)
    edge = side * (half - 0.075)
    put("sheet", (edge - 0.05, edge + 0.05), (face, face + 0.003), (high - 0.42, high - 0.14), P.white)
    put("sheet_red", (edge - 0.036, edge + 0.036), (face, face + 0.0049), (high - 0.35, high - 0.25), P.red)
    put("plate_black", (edge - 0.085, edge - 0.02) if side > 0 else (edge + 0.02, edge + 0.085), (face, face + 0.005), (high - 0.54, high - 0.44), P.dark)
    s, l, u = at
    for k, (words, z) in enumerate((("FIRE DOOR", high - 0.375), ("KEEP", high - 0.425), ("CLOSED", high - 0.475))):
        on = face + 0.0055
        where = (s + facing * on, l + right * x) if across else (s + right * x, l + facing * on)
        T.line(st, f"{name}_notice_words_{k}", words, 0.022, (*where, u + z), facing, P.white, font=T.NARROW_FONT, across=across)
