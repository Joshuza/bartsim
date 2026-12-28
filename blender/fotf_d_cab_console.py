"""The operator's console in the D car cab, and the seat in front of it.

Imported by fotf_d_cab.py; nothing here runs on its own. Where the layout comes from is in the
header of fotf_d_cab.py. Everything is added to the cab's Painter (one mesh, baked as a whole),
except the two screens: cab_display_main and cab_display_side are separate flat quads whose
UVs run 0..1 across them (u to the viewer's right, v up), for the simulator to draw on
(sim/src/cabDisplays.js).

Seen from the operator, left to right (x falls from -0.50 to -1.42), after the production
console photos (flickr_30323745672, fotf_d_cab.py, and photos of 2018 and 2019 that are not in the repository):
  the main display (speed) in a light grey housing that slopes up under the windshield; the second
  display (operating) beside it, turned toward the operator. The telephone hangs on the wall at the
  housing's left (fotf_d_cab.py).
  On the light grey desk a pale plate in an L: the inset keypad plate (a black knob,
  two keys over four, a steel pull knob), AIR HORN, ELECTRIC HORN, RESET, a second lit button,
  the EMERGENCY STOP mushroom, the LATCHED lamps, two UNCOUPLE cups and REVERSE JOG, the heat
  switch, and on the wider part at the operator's right hand the master controller in its lit
  green slot under MANUAL CONTROL, COUPLED / UNCOUPLED, HOLD DOOR CLOSE, INSPECTION LIGHT
  and the driving mode switch (AUTO, ROAD MAN, OFF, YARD MAN), each with its label on the plate. Where they
  all stand, and the words: fotf_d_cab_desk.py. What the game moves are nodes of their own (Movers): cab_handle,
  cab_mode, cab_stop, cab_air_horn, cab_electric_horn and, on the wall behind the seat, cab_door_close.
A door control panel on the car's left wall (not seen on any photo: INVENTED), a cabinet under the
car's left windshield, and the seat on a pedestal.

Blender frame: x = the car's left, y = toward the rear, z = up, metres.
"""
from __future__ import annotations

import math

import bmesh
import numpy as np
from mathutils import Matrix, Vector

import fotf_d_cab_desk as D
from cab_moving import Movers
from fotf_d_cab_desk import DESK_FRONT, HOUSING_FOOT_Y, HOUSING_SPLIT_X, SIDE_TURN, at_px, front_curve
from fotf_d_cab_parts import (CAB_HALF, CONSOLE_LEFT, DESK_TOP, EYE, FABRIC, GLOSS, GLOW, LIT, METAL, box, brushed, cyl,
                              decal, fabric_uv, lathe, lining_y, placed)
from fotf_layout import FLOOR_Z
from fotf_parts import Car, rounded
from fotf_saloon_parts import Painter, rounded_rect

# The display housing: a sloping face under the windshield, raked back so the screens face the
# eye (36 degrees: the eye is 0.34 m above and 0.48 m behind the screens' middle), with a
# rounded brow at the top. Its height is chosen so the tops of the screens show along the
# bottom of the simulator's level cab view. Profile (w, z): w is toward the glass from its foot.
HOUSING_PROFILE = [(0.0, DESK_TOP), (-0.215, 2.04), (-0.228, 2.068), (-0.26, 2.074), (-0.26, DESK_TOP)]
# The main part ends at HOUSING_SPLIT_X (fotf_d_cab_desk.py); the part beyond it turns toward the eye by SIDE_TURN.
SIDE_LEN = 0.32
SCREENS = {  # name: (width, height, distance along the housing, picture material); both 4:3
    "cab_display_main": (0.30, 0.225, -0.84, "screen_main"),
    "cab_display_side": (0.24, 0.18, -0.165, "screen_side"),
}
BEZEL = 0.032  # the black frame round each screen [PHOTO] a photo of 2019 and BART's of 2025
SCREEN_FOOT = 0.07  # the bezels stand this far up the housing's face
SEAT_AT = (EYE[0], EYE[1] + 0.18)  # pedestal centre: the eye sits a little ahead of the hips


def screen_matrix(right: Vector, up: Vector, normal: Vector, centre: Vector) -> Matrix:
    """Local x -> right, local y -> into the face (-normal), local z -> up, origin at centre."""
    into = -normal
    return Matrix(((right.x, into.x, up.x, centre.x), (right.y, into.y, up.y, centre.y),
                   (right.z, into.z, up.z, centre.z), (0, 0, 0, 1)))


def build_screen(car: Car, pt: Painter, name: str, place: Matrix) -> None:
    """A screen in a black bezel with a screw in each corner; the bare screen is its own object."""
    w, h, _, picture = SCREENS[name]
    with placed(pt, place):
        pt.moulding(rounded_rect(-w / 2 - BEZEL, w / 2 + BEZEL, -h / 2 - BEZEL, h / 2 + BEZEL, 0.012, 6),
                    "XZ", -0.010, 0.004, GLOSS, "bezel", 0.004, 2)
        for sx in (-1, 1):
            for sz in (-1, 1):
                cyl(pt, (sx * (w / 2 + BEZEL * 0.72), -0.0105, sz * (h / 2 + BEZEL * 0.5)), 0.0045, 0.002, "Y",
                    METAL, "metal")
        if name == "cab_display_side":  # [PHOTO] 2019: one small amber lamp in the bezel, left of the picture
            cyl(pt, (-w / 2 - BEZEL * 0.45, -0.0105, h * 0.22), 0.0016, 0.0015, "Y", GLOW, "lit_amber")
    bm = bmesh.new()
    face = bm.faces.new([bm.verts.new((a * w / 2, -0.0112, b * h / 2)) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    uv = bm.loops.layers.uv.verify()
    for loop in face.loops:
        loop[uv].uv = (loop.vert.co.x / w + 0.5, loop.vert.co.z / h + 0.5)
    bmesh.ops.transform(bm, verts=bm.verts, matrix=place)
    car.add(name, bm, [picture], car.cab)


def mitred(pt: Painter, profile: list, x0: float, side_len: float, swatch: str) -> None:
    """One moulding of `profile` (w, z) along both parts of the housing, bent at the split: the
    two parts meet on the line that halves the angle, so no gap opens between them."""
    foot = Vector((HOUSING_SPLIT_X, HOUSING_FOOT_Y, 0.0))
    turn = Matrix.Rotation(-SIDE_TURN, 3, "Z")
    half = math.tan(SIDE_TURN / 2)
    pt.loft([[Vector((x0, HOUSING_FOOT_Y + w, z)) for w, z in profile],
             [foot + Vector((w * half, w, z)) for w, z in profile],
             [foot + turn @ Vector((-side_len, w, z)) for w, z in profile]], LIT, swatch)


def build_housing(car: Car, pt: Painter) -> None:
    """The sloping display housing, bent toward the operator past the main screen, its pale sill
    and its two screens. [PHOTO] 2019 and [VIDEO] 2025: one piece, with nothing else on it."""
    mitred(pt, rounded(HOUSING_PROFILE, 0.008, 2), CONSOLE_LEFT, SIDE_LEN, "housing")
    lip = [(-0.262, 2.064), (-0.206, 2.064), (-0.206, 2.080), (-0.262, 2.080)]  # the pale sill over the screens [VIDEO] 2025
    mitred(pt, rounded(lip, 0.005, 2), CONSOLE_LEFT, SIDE_LEN + 0.004, "diffuser")
    foot = Vector((HOUSING_SPLIT_X, HOUSING_FOOT_Y, DESK_TOP))
    turn = Matrix.Rotation(-SIDE_TURN, 4, "Z")

    rise = Vector((0.0, HOUSING_PROFILE[1][0], HOUSING_PROFILE[1][1] - DESK_TOP)).normalized()
    up_main = rise
    right_main = Vector((-1.0, 0.0, 0.0))
    normal_main = right_main.cross(up_main)  # out of the face, toward the operator
    w, h, along, _ = SCREENS["cab_display_main"]
    on_face = SCREEN_FOOT + h / 2 + BEZEL
    centre = Vector((along, HOUSING_FOOT_Y, DESK_TOP)) + up_main * on_face
    build_screen(car, pt, "cab_display_main", screen_matrix(right_main, up_main, normal_main, centre))

    turn3 = turn.to_3x3()
    right_side, up_side, normal_side = (turn3 @ v for v in (right_main, up_main, normal_main))
    w, h, along, _ = SCREENS["cab_display_side"]
    centre = foot + right_side * -along + up_side * (SCREEN_FOOT + h / 2 + BEZEL)
    build_screen(car, pt, "cab_display_side", screen_matrix(right_side, up_side, normal_side, centre))


def build_desk(pt: Painter) -> None:
    """The desk top with its dark edge band, the cabinet under it with a knee recess and a
    footrest, the seams, speaker grille and lock on its front."""
    back = [(x, lining_y(x, DESK_TOP)) for x in np.linspace(-CAB_HALF, CONSOLE_LEFT, 8)]
    top = front_curve(DESK_FRONT) + back
    band = front_curve(DESK_FRONT, 0.003) + back
    pt.moulding(top, "XY", DESK_TOP - 0.008, DESK_TOP, LIT, "console", 0.003, 1)
    pt.moulding(band, "XY", DESK_TOP - 0.020, DESK_TOP - 0.008, GLOSS, "edge", 0.002, 1)  # [PHOTO] 2019: a thin black line
    pt.moulding(top, "XY", DESK_TOP - 0.045, DESK_TOP - 0.020, LIT, "console", 0.006, 1)

    # Cabinet: a block at each end, a knee recess between (x -0.62 to -1.10), an apron over it.
    low = FLOOR_Z + 0.002
    cab_back = lambda x: lining_y(x, 1.2)  # noqa: E731
    pt.moulding([(-0.50, cab_back(-0.50)), (-0.50, 0.575), (-0.62, 0.575), (-0.62, cab_back(-0.62))],
                "XY", low, DESK_TOP - 0.045, LIT, "console", 0.006, 2)
    pt.moulding([(-1.10, cab_back(-1.10)), (-1.10, 0.735), (-CAB_HALF, 0.735), (-CAB_HALF, cab_back(-CAB_HALF))],
                "XY", low, DESK_TOP - 0.045, LIT, "console", 0.006, 2)
    pt.moulding([(-0.62, cab_back(-0.62)), (-0.62, 0.30), (-1.10, 0.30), (-1.10, cab_back(-1.10))],
                "XY", low, DESK_TOP - 0.045, LIT, "console_dark", 0.004, 1)  # the back of the recess
    pt.moulding([(-0.62, 0.40), (-0.62, 0.595), (-1.10, 0.595), (-1.10, 0.40)], "XY", 1.60, DESK_TOP - 0.045,
                LIT, "console", 0.006, 2)
    # footrest: a ribbed plate sloping up to the back of the recess, a pedal in its middle
    rest = Matrix.Translation((-0.86, 0.44, FLOOR_Z + 0.06)) @ Matrix.Rotation(math.radians(-25), 4, "X")
    with placed(pt, rest):
        box(pt, (-0.20, -0.12, -0.012), (0.20, 0.12, 0.0), METAL, "steel_dark", 0.003)
        box(pt, (-0.07, -0.08, 0.0), (0.07, 0.08, 0.018), GLOSS, "rubber", 0.006)
    decal(pt, (-0.86, 0.44, FLOOR_Z + 0.0605), (-1, 0, 0), (0, -math.cos(math.radians(25)), math.sin(math.radians(25))),
          0.38, 0.22, METAL, "ribbed")
    # seams, grille and key lock on the fronts
    for y, x0, x1 in ((0.7365, -1.12, -1.40), (0.5765, -0.51, -0.61)):
        for z in (1.18, 1.46):
            box(pt, (x1, y - 0.001, z), (x0, y + 0.002, z + 0.004), LIT, "steel_dark", 0.0)
    box(pt, (-1.262, 0.7355, low + 0.02), (-1.258, 0.7385, DESK_TOP - 0.06), LIT, "steel_dark", 0.0)
    decal(pt, (-1.19, 0.737, 1.32), (-1, 0, 0), (0, 0, 1), 0.11, 0.11, LIT, "speaker")
    cyl(pt, (-1.36, 0.742, 1.58), 0.011, 0.012, "Y", METAL, "metal")
    cyl(pt, (-1.36, 0.749, 1.58), 0.004, 0.002, "Y", METAL, "black")


# The desk's controls. Their places and words are in fotf_d_cab_desk.py, which also checks that every label is whole on the plate
# and clear of every control. x falls to the operator's right; y grows toward the operator.
def desk_frame(x: float, y: float, z: float) -> Matrix:
    """A control's own frame: x to the operator's right, y away from the operator, z up."""
    return Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.pi, 4, "Z")


def add_labels(car: Car, name: str, words: dict, matrix: Matrix) -> None:
    """The words as one mesh of flat cards with the picture cab_labels.png, each {name: (text, right, toward the operator, height)}
    from `matrix`. Black on clear, so they need no baked light."""
    bm, places = bmesh.new(), D.places()
    uv = bm.loops.layers.uv.verify()
    for key, (_, x, y, _) in words.items():
        a, b, c, d = places[key]
        w, h = (c - a) / D.px_per_mm(key) / 2000, (d - b) / D.px_per_mm(key) / 2000
        face = bm.faces.new([bm.verts.new((x + i * w, -y + j * h, 0.0)) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
        for loop, (u, v) in zip(face.loops, ((a, d), (c, d), (c, b), (a, b))):
            loop[uv].uv = (u / D.SHEET[0], 1 - v / D.SHEET[1])
    bmesh.ops.transform(bm, matrix=matrix, verts=bm.verts)
    car.add(name, bm, ["cab_labels"], car.cab)


def ringed_button(pt: Painter, x: float, y: float, top: float, r: float, face: str, mat: int = GLOSS) -> None:
    """A round push button in a bright steel ring that slopes up to it [PHOTO] 2019."""
    lathe(pt, (x, y, top), [(r, 0), (r, 0.0018), (r * 0.94, 0.0030), (r * 0.76, 0.0030), (r * 0.74, 0.0012)], METAL, "steel_bright")
    button_cap(pt, x, y, top, r, face, mat)


def button_cap(pt: Painter, x: float, y: float, top: float, r: float, face: str, mat: int = GLOSS) -> None:
    lathe(pt, (x, y, top), [(r * 0.70, 0.0012), (r * 0.70, 0.0046), (r * 0.64, 0.0054), (r * 0.3, 0.0056)], mat, face)


def cup_button(pt: Painter, x: float, y: float, top: float, r: float) -> None:
    """A deep steel cup with a dark button sunk in it: the two UNCOUPLE buttons."""
    lathe(pt, (x, y, top), [(r, 0), (r, 0.0150), (r * 0.97, 0.0158), (r * 0.90, 0.0158), (r * 0.87, 0.0150), (r * 0.84, 0.0040)], METAL, "steel_bright")
    lathe(pt, (x, y, top), [(r * 0.62, 0.0038), (r * 0.62, 0.0075), (r * 0.54, 0.0082)], GLOSS, "steel_dark")


def screw(pt: Painter, x: float, y: float, top: float, r: float = 0.0032) -> None:
    lathe(pt, (x, y, top), [(r, 0), (r, 0.0008), (r * 0.7, 0.0016)], METAL, "metal")
    if r > 0.0025:
        cyl(pt, (x, y, top + 0.0017), r * 0.38, 0.0003, "Z", GLOSS, "black")


def build_keypad(pt: Painter, top: float) -> float:
    """The inset plate at the left: brushed steel in a dark frame with a screw at each corner,
    a black knob and a small lamp, two keys on top (green, yellow), four green keys below and a
    steel pull knob at its right ([PHOTO] user's photos of 2018 and 2019). Returns the height of its face."""
    (x0, y0), (x1, y1) = at_px(0, 40), at_px(540, 305)
    def outline(d: float) -> list:  # [PHOTO] 2019: the corner nearest the operator's left hand is cut off in a curve
        return rounded([(x1 + d, y0 + d), (x0 - d, y0 + d), (x0 - d, y1 - 0.040 - d), (x0 - 0.034 - d, y1 - d), (x1 + d, y1 - d)], 0.012, 6)
    pt.moulding(outline(0.0), "XY", top, top + 0.0012, GLOSS, "black", 0.0)
    start = pt.mark()
    pt.moulding(outline(0.0022), "XY", top, top + 0.0025, METAL, "metal", 0.0006, 1)
    brushed(pt, start)
    plate = top + 0.0025
    for u, v in ((22, 62), (518, 62), (112, 288), (518, 285)):
        screw(pt, *at_px(u, v), plate)
    x, y, r = D.ROUND["volume"]
    lathe(pt, (x, y, plate), [(r, 0), (r, 0.0035), (r * 0.94, 0.0042)], METAL, "steel_dark")  # the knob's skirt
    lathe(pt, (x, y, plate), [(0.0085, 0.0035), (0.0080, 0.0108), (0.0072, 0.0118), (0.003, 0.0120)], GLOSS, "black")
    cyl(pt, (*at_px(235, 125), plate + 0.001), 0.0025, 0.002, "Z", GLOW, "lit_white")
    keys = [(312, 120, "key_green"), (390, 120, "yellow")] + [(u, 205, "key_green") for u in (128, 210, 293, 375)]
    for u, v, colour in keys:
        x, y = at_px(u, v)
        box(pt, (x - 0.0135, y - 0.012, plate), (x + 0.0135, y + 0.012, plate + 0.004), GLOSS, "black", 0.0015)
        box(pt, (x - 0.0118, y - 0.0103, plate + 0.004), (x + 0.0118, y + 0.0103, plate + 0.010), GLOSS, colour, 0.0025, 2)
    x, y = at_px(485, 140)  # steel pull knob on a short stem
    cyl(pt, (x, y, plate + 0.005), 0.004, 0.010, "Z", METAL, "metal")
    lathe(pt, (x, y, plate), [(0.0075, 0.009), (0.0085, 0.010), (0.0082, 0.0155), (0.0070, 0.0168), (0.003, 0.0172)], METAL, "steel_bright")
    return plate


def build_desk_controls(car: Car, pt: Painter, movers: Movers) -> None:
    """The pale plate in an L (painted on the photos of 2019 and 2025) and all that stands on it. [PHOTO] photos of
    January 2018 (front on) and March 2019 (close), and flickr_30323745672 (from above, which gives the labels)."""
    pt.moulding(D.plate(), "XY", DESK_TOP, DESK_TOP + 0.003, LIT, "console", 0.0015, 1)
    top = DESK_TOP + 0.003
    for x, y, r in D.SCREWS.values():
        screw(pt, x, y, top, r)
    keypad = build_keypad(pt, top)
    at = D.ROUND

    x, y, r = at["air_horn"]
    lathe(pt, (x, y, top), [(r, 0), (r, 0.0018), (r * 0.94, 0.0030), (r * 0.76, 0.0030), (r * 0.74, 0.0012)], METAL, "steel_bright")
    with movers.moving("cab_air_horn", desk_frame(x, y, top), press=0.0025):
        button_cap(pt, x, y, top, r, "black")
    x, y, a, b = D.SQUARE["electric_horn"]  # a square rocker in a steel frame
    box(pt, (x - a, y - b, top), (x + a, y + b, top + 0.005), METAL, "steel_bright", 0.0025, 2)
    box(pt, (x - 0.0115, y - 0.0105, top + 0.0045), (x + 0.0115, y + 0.0105, top + 0.0052), GLOSS, "black", 0.0)
    with movers.moving("cab_electric_horn", desk_frame(x, y, top), press=0.0020):
        box(pt, (x - 0.0105, y - 0.0095, top + 0.0040), (x + 0.0105, y + 0.0095, top + 0.0078), GLOSS, "black", 0.001)
    ringed_button(pt, *at["reset"][:2], top, at["reset"][2], "cap_red")  # dark red and unlit [PHOTO] 2019
    ringed_button(pt, *at["amber"][:2], top, at["amber"][2], "lit_amber", GLOW)  # amber [VIDEO] 2025
    build_emergency_stop(pt, movers, *at["emergency"], top)
    for name, lamp, mat in (("unlatched", "lit_red", GLOW), ("latched", "black", GLOSS)):
        x, y, r = at[name]
        lathe(pt, (x, y, top), [(r, 0), (r, 0.0026), (r * 0.7, 0.0040), (r * 0.3, 0.0044)], mat, lamp)
    for name in ("uncouple_1", "uncouple_2"):
        cup_button(pt, *at[name][:2], top, at[name][2])
    for name, face in (("jog", "steel_dark"), ("coupled", "white"), ("hold", "black"), ("inspection", "black")):
        ringed_button(pt, *at[name][:2], top, at[name][2], face)
    x, y, r = at["heat"]  # a black bar knob on a round base, turned to OFF, which is at the left
    lathe(pt, (x, y, top), [(r, 0), (r * 0.97, 0.0050), (r * 0.90, 0.0062)], GLOSS, "black")
    box(pt, (x - 0.0125, y - 0.0045, top + 0.006), (x + 0.0125, y + 0.0045, top + 0.019), GLOSS, "black", 0.003, 2)
    box(pt, (x + 0.0045, y - 0.0007, top + 0.019), (x + 0.0110, y + 0.0007, top + 0.0194), LIT, "white", 0.0)
    build_mode_switch(pt, movers, *at["mode"], top)
    build_controller(car, pt, movers, top)

    add_labels(car, "cab_labels", {k: (w, -(x - D.HOUSING_SPLIT_X), y, h) for k, (w, x, y, h) in D.LABELS.items() if k != "volume"},
               desk_frame(D.HOUSING_SPLIT_X, 0.0, top + 0.0004))
    w, x, y, h = D.LABELS["volume"]
    add_labels(car, "cab_labels_keypad", {"volume": (w, 0.0, 0.0, h)}, desk_frame(x, y, keypad + 0.0004))


def build_emergency_stop(pt: Painter, movers: Movers, x: float, y: float, r: float, top: float) -> None:
    """A red mushroom on a steel stem."""
    lathe(pt, (x, y, top), [(0.0130, 0), (0.0130, 0.0070), (0.0118, 0.0082), (0.0095, 0.0082)], METAL, "metal")
    with movers.moving("cab_stop", desk_frame(x, y, top), press=0.0060):
        lathe(pt, (x, y, top), [(0.0088, 0.0070), (0.0088, 0.0230)], METAL, "steel_dark")
        lathe(pt, (x, y, top), [(0.0088, 0.0222), (r * 0.93, 0.0226), (r, 0.0250), (r, 0.0305), (r * 0.95, 0.0338), (r * 0.80, 0.0362), (r * 0.50, 0.0378), (r * 0.15, 0.0382)],
              GLOSS, "red")


def build_mode_switch(pt: Painter, movers: Movers, x: float, y: float, r: float, top: float) -> None:
    """The driving mode switch: a black bar across a round black base, a white dot at one end that points at AUTO, ROAD MAN at the
    left, OFF, or YARD MAN at the right [PHOTO] flickr_30323745672 for the words and the size, 2019 (hdnux17095128) for the bar."""
    lathe(pt, (x, y, top), [(r, 0), (r, 0.0030), (r * 0.97, 0.0042), (r * 0.80, 0.0050)], GLOSS, "black")
    with movers.moving("cab_mode", desk_frame(x, y, top), road=math.pi / 2):  # modelled at AUTO, away from the operator
        lathe(pt, (x, y, top), [(r * 0.62, 0.0045), (r * 0.58, 0.0120), (r * 0.50, 0.0135)], GLOSS, "black")
        pt.moulding(rounded_rect(x - 0.0075, x + 0.0075, y - r * 0.92, y + r * 0.92, 0.0070, 5), "XY", top + 0.0110, top + 0.0270, GLOSS, "black", 0.0020, 2)
        lathe(pt, (x, y - r * 0.72, top), [(0.0026, 0.0265), (0.0026, 0.0274)], LIT, "white")


def build_controller(car: Car, pt: Painter, movers: Movers, top: float) -> None:
    """The master controller [PHOTO] flickr_30323745672: a white plate in a dark frame with a green field, a slot in it and a screw
    in each corner, STOP, NEUTRAL and RUN at the slot's left. The handle is a flat steel plate with the words MANUAL CONTROL on a
    blade, the legacy cars' handle again; it is modelled at NEUTRAL."""
    cx, cy, a, b = D.SQUARE["controller"]
    pt.moulding(rounded_rect(cx - a, cx + a, cy - b, cy + b, 0.006, 5), "XY", top, top + 0.0030, GLOSS, "black", 0.0008, 1)
    pt.moulding(rounded_rect(cx - a + 0.0016, cx + a - 0.0016, cy - b + 0.0016, cy + b - 0.0016, 0.005, 5), "XY", top + 0.002, top + 0.0036, LIT, "white", 0.0)
    face = top + 0.0036
    slot = cy + D.ON_CONTROLLER["neutral"][2]
    for x0, x1, y0, y1, h, mat, swatch in ((-0.042, 0.030, -b + 0.0016, b - 0.0016, 0.0002, LIT, "green"), (-0.0155, 0.0155, -b + 0.0016, b - 0.0016, 0.0003, LIT, "key_green"),
                                           (-0.0045, 0.0045, -0.026, 0.024, 0.0004, METAL, "metal"), (-0.0018, 0.0018, -0.024, 0.022, 0.0005, GLOSS, "black")):
        start = pt.mark()
        pt.bm.faces.new([pt.bm.verts.new((cx + x, (slot if swatch in ("metal", "black") else cy) + y, face + h)) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])
        pt.paint(start, swatch, mat)
    for sx in (-1, 1):
        for sy in (-1, 1):
            screw(pt, cx + sx * (a - 0.0065), cy + sy * (b - 0.0065), face, 0.0040)
    stop, neutral, run = (D.ON_CONTROLLER[k][2] for k in ("stop", "neutral", "run"))
    wide, deep, high = D.HANDLE
    frame = desk_frame(cx, slot, face)
    with movers.moving("cab_handle", frame, stop=stop - neutral, run=run - neutral):
        box(pt, (cx - 0.0014, slot - 0.0065, face - 0.0010), (cx + 0.0014, slot + 0.0065, face + high - 0.001), METAL, "steel_dark", 0.0006)
        pt.moulding(rounded_rect(cx - wide / 2, cx + wide / 2, slot - deep / 2, slot + deep / 2, 0.0025, 4), "XY", face + high - 0.0025, face + high, METAL, "steel_bright", 0.0006, 1)
    add_labels(car, "cab_labels_controller", {k: (w, -x, y, h) for k, (w, x, y, h) in D.ON_CONTROLLER.items()}, desk_frame(cx, cy, face + 0.0007))
    add_labels(car, "cab_handle_label", D.HANDLE_WORDS, Matrix.Translation((0, 0, high + 0.0004)))  # Movers.split hangs it on the handle


def door_panel(pt: Painter, side: int) -> None:
    """Door controls on the side wall below the side window: lit buttons and a key switch on a grey
    box. INVENTED, and only on the car's left (side +1): the operator's own door buttons are on
    the breaker wall behind the seat (fotf_d_cab.build_breaker_wall), and no photo shows the left."""
    face = side * (CAB_HALF - 0.045)
    inward = Vector((-side, 0, 0))
    lo, hi = sorted((side * CAB_HALF, face))
    box(pt, (lo, 1.00, 1.64), (hi, 1.34, 1.88), LIT, "console_dark", 0.008)
    along = Vector((0, -side, 0))  # the viewer's right, facing the wall
    decal(pt, (face - side * 0.0005, 1.17, 1.76), tuple(along), (0, 0, 1), 0.30, 0.20, LIT, "door_panel")
    for y, swatch in ((1.255, "lit_green"), (1.17, "lit_blue"), (1.085, "lit_red")):
        centre = Vector((face, y, 1.80))
        cyl(pt, tuple(centre + inward * 0.004), 0.022, 0.008, "X", GLOSS, "steel_dark")
        cyl(pt, tuple(centre + inward * 0.012), 0.016, 0.010, "X", GLOW, swatch)
    cyl(pt, (face - side * 0.006, 1.17, 1.69), 0.012, 0.012, "X", METAL, "metal")
    box(pt, (face - side * 0.014 - 0.002, 1.165, 1.68), (face - side * 0.014 + 0.002, 1.175, 1.70), METAL, "black", 0.0)


def build_left_cabinet(pt: Painter) -> None:
    """Under the car's left windshield: an equipment cabinet with a counter and a breaker panel."""
    top = 1.60
    back = [(x, lining_y(x, top)) for x in np.linspace(CAB_HALF, 0.50, 7)]
    plan = [(0.50, 0.66), (CAB_HALF, 0.66)] + back
    pt.moulding(plan, "XY", FLOOR_Z + 0.002, top - 0.03, LIT, "console", 0.006, 2)
    pt.moulding([(x, y + (0.004 if y > 0.6 else 0)) for x, y in plan], "XY", top - 0.03, top - 0.008, GLOSS, "edge", 0.003, 1)
    pt.moulding(plan, "XY", top - 0.008, top, LIT, "console", 0.003, 1)
    decal(pt, (0.96, 0.55, top + 0.0006), (-1, 0, 0), (0, -1, 0), 0.32, 0.12, LIT, "breakers")
    for z in (1.12, 1.36):
        box(pt, (0.52, 0.659, z), (1.40, 0.662, z + 0.004), LIT, "steel_dark", 0.0)
    box(pt, (0.958, 0.6595, FLOOR_Z + 0.03), (0.962, 0.6625, top - 0.04), LIT, "steel_dark", 0.0)
    for x in (0.90, 1.02):
        cyl(pt, (x, 0.666, 1.25), 0.009, 0.010, "Y", METAL, "metal")


def build_seat(pt: Painter) -> None:
    """A high-backed seat on a pedestal with fold-up arms: one tall back with a rounded top, in dark
    teal ([VIDEO] BART, OBm9mtqV8xE, 2025, and kobqYB80ii0, 2017). ASSUMPTION: the sizes, those of
    an ordinary operator's seat; no source gives them."""
    x, y = SEAT_AT
    pan_z = FLOOR_Z + 0.50
    cyl(pt, (x, y, FLOOR_Z + 0.01), 0.20, 0.02, "Z", METAL, "steel_dark")
    cyl(pt, (x, y, FLOOR_Z + 0.22), 0.045, 0.40, "Z", METAL, "metal")
    cyl(pt, (x, y, pan_z - 0.06), 0.11, 0.05, "Z", LIT, "seat_shell")
    pt.moulding(rounded_rect(x - 0.25, x + 0.25, y - 0.24, y + 0.22, 0.06, 8), "XY", pan_z - 0.04, pan_z - 0.01, LIT,
                "seat_shell", 0.01, 2)
    start = pt.mark()
    pt.moulding(rounded_rect(x - 0.24, x + 0.24, y - 0.25, y + 0.20, 0.08, 8), "XY", pan_z - 0.01, pan_z + 0.07, FABRIC,
                "seat_shell", 0.03, 1)
    fabric_uv(pt, start)
    lean = Matrix.Translation((x, y + 0.24, pan_z + 0.06)) @ Matrix.Rotation(math.radians(-12), 4, "X")
    with placed(pt, lean):
        back = [(-0.20, 0.0), (0.20, 0.0), (0.235, 0.34), (0.175, 0.76), (-0.175, 0.76), (-0.235, 0.34)]
        pt.moulding(rounded(back, 0.11, 8), "XZ", 0.02, 0.06, LIT, "seat_shell", 0.012, 1)
        start = pt.mark()
        pt.moulding(rounded([(x * 0.96, 0.03 + z * 0.95) for x, z in back], 0.12, 8), "XZ", -0.06, 0.03, FABRIC, "seat_shell", 0.028, 2)
        fabric_uv(pt, start)
    for sx in (-1, 1):  # arms, folded down, level, on a bracket from the back's frame
        pt.moulding(rounded_rect(x + sx * 0.27 - 0.025, x + sx * 0.27 + 0.025, pan_z + 0.20, pan_z + 0.245, 0.020, 8), "XZ", y - 0.16, y + 0.22,
                    GLOSS, "seat_shell", 0.012, 3)
        box(pt, (x + sx * 0.27 - 0.012, y + 0.17, pan_z + 0.06), (x + sx * 0.27 + 0.012, y + 0.22, pan_z + 0.20), METAL,
            "steel_dark", 0.005)


def build_console(car: Car, pt: Painter, movers: Movers) -> None:
    build_desk(pt)
    build_housing(car, pt)
    build_desk_controls(car, pt, movers)
    door_panel(pt, 1)
    build_left_cabinet(pt)
    build_seat(pt)
