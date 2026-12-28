"""The legacy A car's console and everything the operator works: the sloping desk with its lamps, keys and MANUAL CONTROL
handle, the door box, the telephone handset, the destination sign's black CONTROL CONSOLE, the radio. Imported by legacy_cab.py.

[PHOTO] commons 64380630 (car 1164, October 2017) and 67734237 (March 2018), both Pi.1415926535, and the preserved console of
the Western Railway Museum (data/legacy/CAB.md). The face is the picture drawn by legacy_cab_atlas.py; the keys are parts of
the same picture lifted off it. The lamps' light is not in the model: cab_lamps is a skin over them that the game draws on.
"""
from __future__ import annotations

import math
from contextlib import contextmanager, nullcontext

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

import legacy_cab_layout as C
import legacy_layout as L
from fotf_parts import Car
from fotf_saloon_parts import rounded_rect, smooth_path
from legacy_saloon_parts import curved
from legacy_cab_parts import (GLOSS, LIT, METAL, SLOTS, CabPainter, box, coil, cyl, flat, frame_at, lathe, lining_y, placed, raised, textured_box)

FACE_SIZE = (C.FACE_W, C.FACE_H)
RIGHT_SIZE = ((C.RIGHT_U[1] - C.RIGHT_U[0]) * C.FACE_W, (C.RIGHT_V[1] - C.RIGHT_V[0]) * C.FACE_H)
FACE = frame_at(C.on(0, 1), (-1, 0, 0), [-c for c in C.DOWN])  # local x across, y up the slope, z off the face, from its lower left
RIGHT = frame_at(C.on(C.RIGHT_U[0], C.RIGHT_V[1]), (-1, 0, 0), [-c for c in C.DOWN])
PANEL = frame_at(C.FACE_O, (-1, 0, 0), C.PANEL_UP)
LEFT_X, RIGHT_X = C.on(-0.035, 0)[0], C.on(C.RIGHT_U[1] + 0.012, 0)[0]
SPLIT_X = C.on(1.015, 0)[0]


def on_face(u: float, v: float) -> tuple[float, float]:
    return u * C.FACE_W, (1 - v) * C.FACE_H


def on_right(u: float, v: float) -> tuple[float, float]:
    return (u - C.RIGHT_U[0]) * C.FACE_W, (C.RIGHT_V[1] - v) * C.FACE_H


def build_housing(pt: CabPainter) -> None:
    """The sheet-metal body: one profile along the car, higher at the lamps' hood, lower at the right-hand block."""
    lip, back = C.on(0, 1.055), C.on(0, C.RIGHT_V[0] - 0.02)
    foot = [(lip[1], lip[2] - 0.030), (0.955, 1.785), (0.800, C.LEDGE_Z), (0.56, C.LEDGE_Z)]  # [PHOTO] 67734237: it narrows to its foot
    hood_y, hood_z = C.HOOD_EDGE
    panel_top = C.on_panel(0, C.LAMPS["panel"]["mm"][1] + 4)  # on the panel's own plane: higher, the metal cut through the panel
    main = [(lip[1], lip[2] - 0.001), *foot, (0.61, 1.96), (0.685, hood_z + 0.004), (hood_y - 0.006, hood_z + 0.006), (hood_y, hood_z), (hood_y - 0.002, hood_z - 0.010),
            (panel_top[1], panel_top[2]), (C.FACE_O[1], C.FACE_O[2])]
    pt.moulding(main, "YZ", SPLIT_X, LEFT_X, LIT, "console", 0.0)
    right = [(lip[1], lip[2] - 0.001), foot[0], (0.955, 1.785), (0.86, 1.72), (0.70, 1.80), (back[1], back[2] - 0.05), (back[1], back[2] - 0.001)]
    pt.moulding(right, "YZ", RIGHT_X, SPLIT_X, LIT, "console", 0.0)
    box(pt, (-0.965, 0.58, C.LEDGE_Z), (-0.90, 0.74, 1.80), LIT, "console", 0.004)  # [PHOTO] 67734237: the strut under the block
    for x0, x1 in ((LEFT_X - 0.012, LEFT_X), (SPLIT_X, SPLIT_X + 0.010)):  # the hood's cheeks
        cheek = [(hood_y, hood_z), (0.69, hood_z + 0.002), (0.64, 1.99), (0.72, 1.955), (0.828, 1.919), (0.800, 1.945), (0.772, 1.985)]
        pt.moulding(curved(cheek, 0.022, 9), "YZ", x0, x1, LIT, "console", 0.002, 2)
    box(pt, (SPLIT_X, hood_y - 0.010, hood_z - 0.010), (LEFT_X, hood_y + 0.003, hood_z + 0.006), LIT, "console_edge", 0.004, 2)
    with placed(pt, FACE):  # the raised rim along the front edge and up the left side, rubbed bright
        pt.moulding(rounded_rect(-0.017, RIGHT_SIZE[0] + C.RIGHT_U[0] * C.FACE_W + 0.005, -0.012, -0.002, 0.002, 3), "XY", -0.018, 0.0035, METAL, "console_edge", 0.0015, 1)
        pt.moulding(rounded_rect(-0.017, -0.004, -0.002, C.FACE_H, 0.002, 3), "XY", -0.014, 0.0035, LIT, "console", 0.0015, 1)


def build_face(pt: CabPainter, at=C) -> None:
    """The sloping face and what stands on it, where the layout `at` puts it: this car's, or legacy_c_cab_layout.py."""
    w, h = FACE_SIZE
    with placed(pt, FACE):
        flat(pt, 0, 0, w, h, 0.0012, LIT, "face")
        half = (at.COMM_KEY[0] * w / 2, at.COMM_KEY[1] * h / 2)
        for col, row in at.COMM_KEYS:
            x, y = on_face(*at.comm_key(col, row))
            raised(pt, (x - half[0], y - half[1], x + half[0], y + half[1]), FACE_SIZE, 0.0075, "face", GLOSS, at.COMM_SIDE)
        for u0, u1, v0, v1 in at.KEY_ROWS:
            (x0, y1), (x1, y0) = on_face(u0, v0), on_face(u1, v1)
            raised(pt, (x0 + 0.0004, y0 + 0.0035, x1 - 0.0004, y1 - 0.0035), FACE_SIZE, 0.0055, "face", GLOSS, "steel")
        for name, (u0, u1, v0, v1) in at.BIG_KEYS.items():
            (x0, y1), (x1, y0) = on_face(u0, v0), on_face(u1, v1)
            node = {"key_red": "cab_air_horn", "key_black": "cab_electric_horn"}.get(name)
            middle = FACE @ Matrix.Translation(((x0 + x1) / 2, (y0 + y1) / 2, 0))
            with pt.movers.moving(node, middle, press=0.003) if node else nullcontext():
                raised(pt, (x0, y0, x1, y1), FACE_SIZE, 0.009, "face", GLOSS, "key_black", 0.002)
        u0, u1, v0, v1 = at.KEYPAD
        (x0, y1), (x1, y0) = on_face(u0, v0), on_face(u1, v1)
        raised(pt, (x0, y0, x1, y1), FACE_SIZE, 0.007, "face", GLOSS, "soft_black")
        for u, v, r in at.KNOBS:
            x, y = on_face(u, v)
            tall = 0.021 if r > 0.009 else 0.017
            lathe(pt, (x, y, 0), [(r * 1.04, 0), (r, tall * 0.9), (r * 0.9, tall), (r * 0.3, tall)], GLOSS, "soft_black")
            box(pt, (x - 0.0006, y, tall - 0.0004), (x + 0.0006, y + r * 0.86, tall + 0.0004), LIT, "white", 0)
        x, y = on_face(*at.VERIFY)
        lathe(pt, (x, y, 0), [(0.0062, 0), (0.0062, 0.006), (0.0045, 0.006), (0.0045, 0.012), (0.0042, 0.0125)], METAL, "steel_bright")
        cyl(pt, (x, y, 0.014), 0.0045, 0.006, "Z", GLOSS, "black")
        for u, v, r, tall, cap in at.GUARDS:  # chromed cups; the button lies at the bottom
            x, y = on_face(u, v)
            lathe(pt, (x, y, 0), [(r * 1.22, 0), (r * 1.22, 0.005), (r, 0.007), (r, tall), (r * 0.86, tall + 0.0005), (r * 0.84, 0.010)], METAL, "steel_bright")
            lathe(pt, (x, y, 0), [(r * 1.45, 0), (r * 1.45, 0.006), (r * 1.1, 0.0065)], METAL, "steel", segments=6)  # its hexagonal nut
            cyl(pt, (x, y, 0.0115 if tall > 0.03 else tall - 0.003), r * 0.80, 0.004, "Z", GLOSS, cap)


def build_lamp_panel(pt: CabPainter, at=C) -> None:
    w, h = (mm / 1000 for mm in C.LAMPS["panel"]["mm"])
    with placed(pt, PANEL):
        flat(pt, 0, 0, w, h, 0.0012, LIT, "panel")
        for x0, y0, x1, y1 in at.LAMPS["caps"].values():
            raised(pt, (x0 / 1000 - 0.002, y0 / 1000 - 0.001, x1 / 1000 + 0.002, y1 / 1000 + 0.001), (w, h), 0.0032, "panel", GLOSS, "cap_frame", 0.0006)


def scalloped(pt: CabPainter, centre, r: float, z0: float, z1: float, lobes: int = 8) -> None:
    angles = np.linspace(0, 2 * math.pi, lobes * 10, endpoint=False)
    ring = [(centre[0] + rr * math.cos(a), centre[1] + rr * math.sin(a)) for a in angles for rr in [r * (0.93 + 0.07 * math.cos(lobes * a))]]
    pt.moulding(ring, "XY", z0, z1, GLOSS, "soft_black", 0.002, 1)


ROAD_TURN = math.radians(15)  # AUTOMATIC to ROAD MAN: the words beside the knob stand this far apart, seen from its middle


def build_stop(pt: CabPainter, x: float, y: float) -> None:
    """The red mushroom, on the right block's face."""
    with pt.movers.moving("cab_stop", RIGHT @ Matrix.Translation((x, y, 0)), press=0.006):
        lathe(pt, (x, y, 0.012), [(0.011, 0), (0.011, 0.014), (0.0195, 0.020), (0.0205, 0.026), (0.018, 0.031), (0.010, 0.0335)], GLOSS, "red")


@contextmanager
def mode_knob(pt: CabPainter, x: float, y: float):
    """The large knob of the driving mode, modelled at AUTOMATIC. What is built inside the `with` block turns with it."""
    with pt.movers.moving("cab_mode", RIGHT @ Matrix.Translation((x, y, 0)), road=ROAD_TURN):
        lathe(pt, (x, y, 0), [(0.0215, 0), (0.0205, 0.036)], GLOSS, "soft_black")
        scalloped(pt, (x, y), 0.039, 0.036, 0.052)
        yield


def build_right_block(pt: CabPainter) -> None:
    w, h = RIGHT_SIZE
    with placed(pt, RIGHT):
        flat(pt, 0, 0, w, h, 0.0012, LIT, "right")
        x, y = on_right(*C.STOP)  # the red mushroom in its steel collar
        lathe(pt, (x, y, 0), [(0.0175, 0), (0.0175, 0.009), (0.014, 0.012), (0.013, 0.012)], METAL, "steel_bright")
        build_stop(pt, x, y)
        x, y = on_right(*C.DOA)
        lathe(pt, (x, y, 0), [(0.0095, 0), (0.0095, 0.007), (0.008, 0.009), (0.0075, 0.013), (0.006, 0.0145)], GLOSS, "red")
        x, y = on_right(*C.MODE)
        with mode_knob(pt, x, y):
            cyl(pt, (x, y, 0.0525), 0.0045, 0.002, "Z", METAL, "steel")
        box(pt, (x - 0.021, y + 0.024, 0.0), (x - 0.010, y + 0.034, 0.003), GLOSS, "white", 0.0005)


def build_handle(car: Car) -> bpy.types.Object:
    """The MANUAL CONTROL handle, on its own so that the game can slide it along its slot: its origin is where the steel
    blade leaves the slot at NEUTRAL, and the node's own y axis runs up the face, toward STOP."""
    pt = CabPainter()
    box(pt, (-0.0015, -0.012, -0.004), (0.0015, 0.012, 0.045), METAL, "steel", 0.0008)
    wide, deep = C.HANDLE_BAR
    with placed(pt, Matrix.Translation((0, 0.002, 0.0465)) @ Matrix.Rotation(math.radians(12), 4, "X")):
        pt.moulding(rounded_rect(-wide / 2, wide / 2, -deep / 2, deep / 2, 0.002, 2), "XY", -0.0015, 0.0015, METAL, "steel", 0.0006, 1)
        flat(pt, -wide / 2 + 0.001, -deep / 2 + 0.001, wide / 2 - 0.001, deep / 2 - 0.001, 0.0018, METAL, "manual")
    handle = car.add("cab_handle", pt.bm, ["cab_control"], car.cab, smooth=40)
    x, y = on_right(C.SLOT[0], C.NEUTRAL_V)
    handle.matrix_local = RIGHT @ Matrix.Translation((x, y, 0.001))
    return handle


def build_lamp_skin(car: Car, at=C, radio: Matrix | None = None, cluster: bool = True) -> bpy.types.Object:
    """cab_lamps: rectangles a hair above the lamp panel, the screen and whatever else lights up, laid out on
    one picture (sim/src/legacyCabLamps.js) that the game draws and adds as light. `radio`: where the radio is, if not in its place
    here; `cluster`: whether the car has the black CONTROL CONSOLE."""
    radio = radio or RADIO
    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()
    wide, high = C.LAMPS["canvas"]

    def skin(matrix: Matrix, x0, y0, x1, y1, z, name) -> None:
        a, b, c, d = C.LAMPS[name]["at"]
        face = bm.faces.new([bm.verts.new(matrix @ Vector(p)) for p in ((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z))])
        for loop, at in zip(face.loops, ((a, d), (c, d), (c, b), (a, b))):
            loop[uv].uv = (at[0] / wide, 1 - at[1] / high)
    skin(PANEL, 0, 0, C.LAMPS["panel"]["mm"][0] / 1000, C.LAMPS["panel"]["mm"][1] / 1000, 0.0048, "panel")
    for name, (u0, u1, v0, v1), lift in (("lcd", at.LCD, at.LCD_LIFT), ("leds", at.LEDS, 0.0028)):
        (x0, y1), (x1, y0) = on_face(u0, v0), on_face(u1, v1)
        skin(FACE, x0, y0, x1, y1, lift, name)
    for name, (col, row) in at.LIT_KEYS.items():  # two of the keys that work the intercom
        x, y = on_face(*at.comm_key(col, row))
        half = (at.COMM_KEY[0] * FACE_SIZE[0] / 2 - 0.0015, at.COMM_KEY[1] * FACE_SIZE[1] / 2 - 0.0015)
        skin(FACE, x - half[0], y - half[1], x + half[0], y + half[1], 0.0090, name)
    u0, u1, v0, v1 = C.MODE_LABELS
    (x0, y1), (x1, y0) = on_right(u0, v0), on_right(u1, v1)
    skin(RIGHT, x0, y0, x1, y1, 0.0028, "mode")
    cw, ch = CLUSTER_SIZE
    if cluster:
        skin(CLUSTER, cw * (30 / 330 - 0.5), ch * (0.5 - 64 / 132), cw * (152 / 330 - 0.5), ch * (0.5 - 38 / 132), 0.0026, "cluster")
    rw, rh = RADIO_SIZE
    skin(radio, rw * (106 / 160 - 0.5), rh * (0.5 - 47 / 54), rw * (153 / 160 - 0.5), rh * (0.5 - 8 / 54), 0.0026, "radio_keys")
    x0, x1, y0, y1 = rw * (36 / 160 - 0.5), rw * (98 / 160 - 0.5), rh * (0.5 - 39 / 54), rh * (0.5 - 9 / 54)
    skin(radio, x0, y0, x1, y1, 0.0026, "radio")
    return car.add("cab_lamps", bm, ["cab_lamps"], car.cab)


def build_door_box(pt: CabPainter) -> None:
    """The small box at the right that works the doors. [PHOTO] 64380630: on this car an orange OPEN under a clear hinged
    cover, an amber RELEASE, a black button and a blue CLOSE deep in a steel guard."""
    w, h, d = 0.124, 0.142, 0.085
    frame = frame_at(C.BOX_AT, (-0.995, -0.10, 0.0), (0.094, -0.935, 0.34))
    with placed(pt, frame):
        textured_box(pt, w, h, d, "door_box", "console", LIT, 0.003)
        lathe(pt, (-0.030, 0.043, 0), [(0.0125, 0), (0.0125, 0.008), (0.0105, 0.009), (0.010, 0.012)], METAL, "steel_bright")  # RELEASE
        cyl(pt, (-0.030, 0.043, 0.0125), 0.0100, 0.004, "Z", GLOSS, "orange")
        lathe(pt, (-0.030, -0.026, 0), [(0.0185, 0), (0.0185, 0.014), (0.0155, 0.0145), (0.015, 0.004)], METAL, "steel_bright")  # OPEN
        with pt.movers.moving("cab_door_open", frame @ Matrix.Translation((-0.030, -0.026, 0)), press=0.003):
            cyl(pt, (-0.030, -0.026, 0.007), 0.0135, 0.004, "Z", GLOSS, "orange")
        lathe(pt, (0.032, 0.043, 0), [(0.0165, 0), (0.0165, 0.009), (0.0135, 0.011), (0.013, 0.013)], METAL, "steel_bright")
        cyl(pt, (0.032, 0.043, 0.0135), 0.0125, 0.005, "Z", GLOSS, "black")
        lathe(pt, (0.032, -0.022, 0), [(0.020, 0), (0.020, 0.012), (0.0155, 0.015), (0.0155, 0.032), (0.0135, 0.0325), (0.013, 0.012)], METAL, "steel_bright")  # CLOSE
        with pt.movers.moving("cab_door_close", frame @ Matrix.Translation((0.032, -0.022, 0)), press=0.003):
            cyl(pt, (0.032, -0.022, 0.018), 0.0130, 0.004, "Z", GLOSS, "blue")


def build_handset(pt: CabPainter) -> None:
    """The black telephone on the console's left side and its long coiled cord, which hangs past the ledge."""
    x, y = LEFT_X, 0.835
    box(pt, (x, 0.745, 1.675), (x + 0.004, 0.885, 1.835), LIT, "console", 0.001)  # its plate
    box(pt, (x + 0.004, y - 0.030, 1.79), (x + 0.030, y + 0.030, 1.83), GLOSS, "black", 0.006)
    body = [(0.026, 1.872), (0.052, 1.878), (0.066, 1.850), (0.071, 1.775), (0.066, 1.700), (0.050, 1.672), (0.024, 1.668), (0.022, 1.706), (0.044, 1.722),
            (0.050, 1.775), (0.044, 1.828), (0.024, 1.842)]
    pt.moulding([(x + a, z) for a, z in body], "XZ", y - 0.019, y + 0.019, GLOSS, "black", 0.007, 2)
    for z in (1.853, 1.690):  # ear and mouth pieces
        cyl(pt, (x + 0.030, y, z), 0.026, 0.030, "X", GLOSS, "black", r2=0.029)
    line = smooth_path([(-0.330, y, 1.662), (-0.342, y, 1.49), (-0.303, y, 1.335), (-0.250, y, 1.45), (-0.286, y, 1.65), (-0.272, y, 1.80), (-0.305, y, 1.885)], 0.05, False, 8)
    cord = coil(pt, line, 0.0110, 0.0036, 58)
    pt.tube([tuple(cord[-1]), (x + 0.03, y - 0.03, 1.895), (x + 0.004, y - 0.05, 1.880)], 0.0036, GLOSS, "black", 8, bend=0.01, steps=6)


CLUSTER_SIZE = (0.330, 0.132)
CLUSTER = frame_at((-0.105, 0.612, 1.735), (-0.995, 0.09, 0.0), (0.05, -0.80, 0.60))


def build_cluster(pt: CabPainter) -> None:
    """The black CONTROL CONSOLE for the destination signs, tilted up at the operator on its bracket, and behind it the
    back of the front destination sign, a long grey box under the windshield."""
    with placed(pt, CLUSTER):
        textured_box(pt, *CLUSTER_SIZE, 0.055, "cluster", "soft_black", GLOSS, 0.004)
    for x in (-0.02, -0.20):
        box(pt, (x - 0.012, 0.567, C.LEDGE_Z), (x + 0.012, 0.627, 1.67), METAL, "steel_dark", 0.002)
    x0, x1, z0, z1 = L.SIGN_PANEL
    y = float(L.nose_front(x0 - 0.015, z1 + 0.012)) + 0.03
    box(pt, (x0 - 0.019, y, z0 - 0.02), (x1 + 0.02, y + 0.054, z1 + 0.018), LIT, "grey_box", 0.004)  # its back stays clear of the console's keys


RADIO_SIZE = (0.165, 0.056)
RADIO = frame_at((0.080, 0.592, 2.000), (-0.965, 0.10, 0.14), (0.14, -0.30, 0.94))


def build_radio(pt: CabPainter, at: Matrix = RADIO) -> None:
    """The radio head on the wall left of the windshield, on a bracket. The car's number stands over it on a black plate."""
    with placed(pt, at):
        textured_box(pt, *RADIO_SIZE, 0.042, "radio", "soft_black", GLOSS, 0.004)
        cyl(pt, (-0.0645, 0.009, 0.006), 0.0075, 0.012, "Z", GLOSS, "black")
        cyl(pt, (-0.0645, -0.016, 0.004), 0.0045, 0.008, "Z", GLOSS, "black")
        box(pt, (-0.05, -0.012, -0.10), (0.05, 0.012, -0.040), GLOSS, "black", 0.003)


def build_number_plate(car: Car) -> None:
    """cab_number_plate: the car's own number in amber stencilled figures on black; the game writes the number."""
    centre = Vector((0.145, 0.0, 2.072))
    centre.y = lining_y(centre.x, centre.z) + 0.004
    m = frame_at(centre, (-0.985, 0.05, 0.16), (0.12, 0.42, 0.90))
    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()
    face = bm.faces.new([bm.verts.new(m @ Vector((a * 0.066, b * 0.0235, 0))) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    for loop, at in zip(face.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
        loop[uv].uv = at
    car.add("cab_number_plate", bm, ["cab_number"], car.cab)


def build_console(car: Car, pt: CabPainter) -> None:
    for part in (build_housing, build_face, build_lamp_panel, build_right_block, build_door_box, build_handset, build_cluster, build_radio):
        part(pt)
    build_handle(car)
    build_lamp_skin(car)
    build_number_plate(car)
