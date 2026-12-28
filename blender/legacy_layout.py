"""Where everything is on BART's legacy A, B and C cars: numbers and plain geometry, no Blender objects.

Shared by build_legacy_car.py and all the legacy_ files. Changes after the first version are announced in data/legacy/LAYOUT_CHANGES.md.

FRAME  x = the car's left, y = toward the rear, z = up, metres, on the track centreline at top of rail.
  A car: y = 0 is the nose tip. B and C car: y = 0 is the front coupler face. (glTF: x, z, -y.)

SOURCES, the tag after a constant
  [PUB]   bart.gov/about/history/facts: A car 75 ft with cab, B car 70 ft, 10 ft 6 in wide and high, headroom 6 ft 9 in.
  [B86]   BART Book 86, Vol. 1, Ch. 1, Oct 2000, from an NTSB docket: data/legacy/refs/docs/ntsb_book86.pdf. Trucks 50 ft
          apart, floor 39 in, side doors 4 ft 6 in by 6 ft 4 in, end doors 46.75 in, cab door 30 in, equipment down to 33 in
          under the floor. It prints 75 ft for the B2 as well, which must be a slip: data/legacy/REFERENCES.md, section 1.
  [SCAN]  the line scan of car 1272 by Daniel Lu (CC BY-SA 4.0, measured only), commons_197009881, at 10267 x 4096 px.
          Along: 436.2 px/m from the 50 ft truck spacing. Up: 409 px/m from rail to floor, and the
          same scale puts the car's top at the published 3.20 m. A second measurement of the same
          scan (data/legacy/scan_1272.json) agrees within 1 cm along and 2 cm up.
  [PHOTO] commons_67073193 (West Oakland, 4.5 degrees off head-on, about 380 px/m), commons_148160585 (a car's end).
          Good to about 4 cm.
  GUESS   no source yet.
"""
from __future__ import annotations

import numpy as np

Number = float | np.ndarray

# ---------------------------------------------------------------- lengths and heights
A_LENGTH, B_LENGTH = 75 * 0.3048, 70 * 0.3048  # [PUB]
WIDTH = 126 * 0.0254  # [PUB]
HW = WIDTH / 2
FLOOR_Z = 39 * 0.0254  # [PUB][B86]
ROOF_Z = 126 * 0.0254  # [PUB][B86] rail to car top, without antennas
CEILING_Z = FLOOR_Z + 81 * 0.0254  # [PUB][B86] headroom in the middle of the aisle
SILL_Z = 0.51  # [SCAN] bottom edge of the side skin
GAUGE = 1.676
TRUCK_CENTRES_APART = 50 * 0.3048  # [B86]
WHEELBASE, WHEEL_R = 7 * 0.3048, 15 * 0.0254  # [B86]

A_BODY = (0.0, 22.598)  # [SCAN] nose tip to rear end wall
END_REACH = A_LENGTH - A_BODY[1]  # 0.262: the coupler face beyond a plain end wall
B_BODY = (END_REACH, B_LENGTH - END_REACH)  # the A car's rear half mirrored about its door centre gives 70 ft
SEAM_Y = 1.742  # [SCAN] joint between the A car's nose moulding and its side skin
BUMPER_FRONT_Y = -0.087  # [SCAN] the A car's rubber anticlimber stands this far ahead of the nose tip
A_TRUCKS = (4.557, 4.557 + TRUCK_CENTRES_APART)  # [SCAN]
B_TRUCKS = (B_LENGTH / 2 - TRUCK_CENTRES_APART / 2, B_LENGTH / 2 + TRUCK_CENTRES_APART / 2)

# ---------------------------------------------------------------- cross-section
# Widest at the blue stripes, leaning in above and folding in below [PHOTO].
SIDE_Z = (0.51, 0.55, 0.68, 0.99, 1.30, 1.55, 1.70, 1.90, 2.20, 2.55, 2.93, 2.98)
# The lower half is the outline of car 1275 in commons_67073193, good to 1 cm: its blue plate gives the scale, and the
# same scale puts the sill at 0.507 m.
SIDE_IN = (0.158, 0.148, 0.130, 0.073, 0.020, 0.0, 0.003, 0.030, 0.081, 0.141, 0.205, 0.215)
LINING_IN = (0.150, 0.130, 0.095, 0.045, 0.010, 0.0, 0.006, 0.030, 0.081, 0.141, 0.205, 0.215)  # the lining under it, less WALL
ROOF_LINE = ((1.360, 3.020), (1.305, 3.063), (1.21, 3.095), (1.00, 3.133), (0.70, 3.168), (0.35, 3.193), (0.0, ROOF_Z))
WALL = 0.09  # GUESS skin to the inner face of the lining; the saloon's inner half width is inner_half(z)
SEAMS_Z = (2.93, 1.91, 0.985, 0.955, 0.68)  # [SCAN] the joints that run the length of the side

# ---------------------------------------------------------------- doors and windows
DOOR_OPENING = 54 * 0.0254  # [B86] clear width
DOORWAY_HALF = 0.70  # [SCAN] half of the frame round the two leaves
DOOR_Z = (FLOOR_Z, 3.03)  # [SCAN] the leaves, from the threshold to the frame's top
DOOR_HEAD_Z = FLOOR_Z + 76 * 0.0254  # [B86] clear height inside
DOORWAY_R = 0.12  # [PHOTO] commons_10612237: the frame's upper corners
DOOR_RECESS = 0.045  # [PHOTO] commons_10612237: the leaves run behind the whole thickness of the side, about 5 cm in
DOOR_TRAVEL = DOOR_OPENING / 2 - 0.001  # the leaves slide into pockets inside the wall, clear of the opening; only their rubber edge shows
A_DOORS = (6.862, 17.525)  # [SCAN] door centres
DOOR_PITCH = A_DOORS[1] - A_DOORS[0]
B_DOORS = (B_LENGTH / 2 - DOOR_PITCH / 2, B_LENGTH / 2 + DOOR_PITCH / 2)
LEAF_WINDOW = (0.085, 0.615, 1.90, 2.92)  # [SCAN] the glass with its rubber: from the meeting line, to, bottom, top
LEAF_WINDOW_R = 0.10
WINDOW_Z = (1.90, 2.94)  # [SCAN] outer edge of the side windows' rubber
WINDOW_R = 0.06
WINDOW_FRAME_W = 0.035
_TO_END = ((1.968, 3.185), (3.312, 4.533))  # [SCAN] window frames beyond a door, from its centre
_MIDDLE = ((0.247, 1.732), (1.866, 3.356))  # [SCAN] window frames between the doors, from the middle


def _windows(doors: tuple[float, float]) -> tuple[tuple[float, float], ...]:
    mid = (doors[0] + doors[1]) / 2
    front = [(doors[0] - b, doors[0] - a) for a, b in reversed(_TO_END)]
    middle = [(mid - b, mid - a) for a, b in reversed(_MIDDLE)] + [(mid + a, mid + b) for a, b in _MIDDLE]
    return tuple(front + middle + [(doors[1] + a, doors[1] + b) for a, b in _TO_END])


A_WINDOWS, B_WINDOWS = _windows(A_DOORS), _windows(B_DOORS)  # (y0, y1) of the eight frames on a side, front to rear

# A plain end: the doorway to the next car [B86] width, GUESS height; two sliding leaves
END_DOOR_HALF = 46.75 * 0.0254 / 2
END_DOOR_Z = (FLOOR_Z, FLOOR_Z + 76 * 0.0254)
END_DOOR_WINDOW = (0.10, 0.44, 1.75, 2.75)  # GUESS |x| from, to, bottom, top in each leaf

# ---------------------------------------------------------------- livery
STRIPES_Z = (1.475, 1.67)  # [SCAN] four blue bands with three thin light gaps
NUMBER_PLATE_LEN = 0.54  # [SCAN] the blue plate with the car number at a plain end
LOGO_FROM_DOOR = 1.30  # [SCAN] the mark's middle, from the door centre toward the car's end; its middle's height:
LOGO_Z, LOGO_W = 2.41, 0.36

# ---------------------------------------------------------------- the A car's nose
CHIN_Z = 1.174  # [SCAN] the sharp edge at the nose tip
# Depth of the centreline behind the tip, by height [SCAN].
_CENTRE_Z = (1.174, 1.54, 1.724, 2.824, 3.105, 3.173, 3.20)
_CENTRE_Y = (0.0, 0.172, 0.275, 0.814, 0.997, 1.295, 1.742)
_BOW_Z, _BOW = (1.174, 2.20, 3.10), (0.287, 0.230, 0.150)  # [SCAN] how much further back the corner edge is
_CORNER_Z, _CORNER_X = (1.174, 3.10), (1.37, 1.28)  # [PHOTO] |x| of the edge between front and side
# How much further back the moulding is below the chin [SCAN]: at the centreline, at the mouth's upright edge, and at the
# corner, where the side's edge curls under and back. Between those two the face turns away from the mouth to the side.
_UNDER_Z = (0.51, 0.525, 0.56, 0.60, 0.67, 0.74, 0.79, 0.90, 1.00, 1.085, 1.174)
_UNDER = (0.11, 0.11, 0.11, 0.11, 0.11, 0.11, 0.11, 0.11, 0.11, 0.05, 0.0)
_UNDER_MOUTH = (1.601, 1.601, 0.86, 0.72, 0.42, 0.113, 0.113, 0.113, 0.113, 0.055, 0.0)
_UNDER_CORNER = (1.455, 1.455, 1.133, 0.935, 0.690, 0.52, 0.433, 0.263, 0.115, 0.013, 0.0)
_FLARE = 1.8  # GUESS how round the nose's sides are in plan

# Glass edge of the only windshield pane, on the operator's side (x < 0), (x, z) anticlockwise from the front [PHOTO][SCAN]
WINDSHIELD = ((-1.25, 1.74), (-0.095, 1.74), (-0.095, 2.95), (-1.16, 2.88))
WINDSHIELD_R = 0.08
WINDSHIELD_FRAME_W = 0.045  # [PHOTO] the rubber round it and the worn metal edge outside that
# There is no second pane and no door in the nose: the car's left half is plain moulding with the mark.
UNDERFRAME_BOTTOM = FLOOR_Z - 33 * 0.0254  # [B86]
# Glass of the cab's side windows, both sides alike, (y, z) [SCAN]
CAB_WINDOW = ((1.56, 1.907), (1.56, 2.91), (1.353, 2.91), (1.27, 2.80), (0.905, 1.97), (0.94, 1.907))
CAB_WINDOW_R = 0.05
CAB_BACK = 2.15  # GUESS the wall between cab and saloon: behind the nose joint, ahead of the first window's frame (2.33)
CAB_WALL = 0.05  # GUESS
CAB_DOOR = (-0.381, 0.381, FLOOR_Z, FLOOR_Z + 76 * 0.0254)  # [B86] 30 in wide; GUESS that it is in the middle
CAB_DOOR_WINDOW = (-0.22, 0.22, 1.75, 2.65)  # GUESS
WIPER_PIVOT = (-0.63, 3.08)  # [PHOTO] (x, z)
WIPER_ARM_END = (-1.19, 2.66)  # [PHOTO] parked: twin arms, 0.70 m long, 37 degrees below level toward the outer edge
WIPER_BLADE = ((-1.15, 2.83), (-1.24, 2.35))  # [PHOTO]
HEADLIGHT = (1.174, 1.367, 0.0865)  # [PHOTO][SCAN] |x|, z, radius of the lens, six photos
TAILLIGHT = (1.172, 0.979, 0.053)
SIGN_BOX = (0.017, 0.342, 2.895, 3.090, 0.785)  # x0, x1, z0, z1 and the y of its front [PHOTO][SCAN]: the amber lamp box
MOUTH_HALF, MOUTH_TOP = 0.94, 0.975  # [PHOTO] the opening the anticlimber stands in
SIGN_PANEL = (-0.84, -0.17, 1.775, 1.895)  # x0, x1, z0, z1 [PHOTO] the lit destination sign, inside at the windshield's foot
ANTICLIMBER = (0.892, 0.712, 0.915)  # half width, bottom, top [PHOTO][SCAN]
NOSE_LOGO = (0.31, 0.985, 2.125, 2.55)  # x0, x1, z0, z1 [PHOTO]


def half_width(z: Number) -> Number:
    """Half width of the outer skin at height z, sill to the roof's edge."""
    return HW - np.interp(z, SIDE_Z, SIDE_IN)


def roof_lean(z: Number) -> Number:
    """How far the skin at height z stands in from half_width(z), over the side, where it bends into the roof."""
    heights, halves = [SIDE_Z[-1], *[h for _, h in ROOF_LINE]], [HW - SIDE_IN[-1], *[x for x, _ in ROOF_LINE]]
    return HW - SIDE_IN[-1] - np.interp(z, heights, halves)


def leaf_forward(z: Number) -> Number:
    """How much further out than DOOR_RECESS a leaf runs: near the floor the lining leaves less room behind it."""
    return np.maximum(0.0, DOOR_RECESS + 0.044 - (half_width(z) - inner_half(z)))


def inner_half(z: Number) -> Number:
    """|x| of the lining's face at height z: the space the saloon and the cab may fill."""
    return HW - np.interp(z, SIDE_Z, LINING_IN) - WALL


def roof_z(x: Number) -> Number:
    """Height of the roof's outer face at x."""
    xs, zs = zip(*reversed(ROOF_LINE))
    return np.interp(np.abs(x), xs, zs)


def nose_corner(z: Number) -> Number:
    """|x| of the edge between the nose's front and its side at height z."""
    return np.interp(z, _CORNER_Z, _CORNER_X)


def nose_front(x: Number, z: Number) -> Number:
    """Depth of the front face behind the tip, out to the corner edge."""
    t = np.minimum(np.abs(x) / nose_corner(z), 1.0)
    m = MOUTH_HALF / nose_corner(z)
    centre, mouth, corner = (np.interp(z, _UNDER_Z, row) for row in (_UNDER, _UNDER_MOUTH, _UNDER_CORNER))
    under = np.where(t <= m, centre + (mouth - centre) * (t / m) ** 2, mouth + (corner - mouth) * np.clip((t - m) / (1 - m), 0.0, 1.0))
    return np.interp(z, _CENTRE_Z, _CENTRE_Y) + under + np.interp(z, _BOW_Z, _BOW) * t ** 2


def nose_depth(x: Number, z: Number) -> Number:
    """How far behind the nose tip the A car's moulding is at (x, z); numbers or numpy arrays. Past the corner edge it
    runs back along the side and reaches the joint (SEAM_Y) at the full half width."""
    corner, front = nose_corner(z), np.minimum(nose_front(x, z), SEAM_Y)
    out = np.clip((np.abs(x) - corner) / np.maximum(half_width(z) - corner, 1e-3), 0.0, 1.0)
    return front + (SEAM_Y - front) * (1.0 - (1.0 - out) ** (1.0 / _FLARE))


def nose_side(y: Number, z: Number) -> Number:
    """|x| of the moulding's side at depth y, for corner edge <= y <= SEAM_Y (the inverse of nose_depth)."""
    corner = nose_corner(z)
    start = np.minimum(nose_front(corner, z), SEAM_Y - 1e-3)
    t = np.clip((y - start) / (SEAM_Y - start), 0.0, 1.0)
    return corner + (half_width(z) - corner) * (1.0 - (1.0 - t) ** _FLARE)


# ---------------------------------------------------------------- the C car: a B car's length with a cab in its front end
# y = 0 is the front coupler's face. [SCAN] here is the line scan of car 315, see legacy_c_nose.py.
C_LENGTH, C_TRUCKS = B_LENGTH, B_TRUCKS  # the trucks and both ends of the scan add up to 70 ft within 1 mm
C_FACE_Y, C_SEAM_Y = 0.142, 0.894  # the middle of the front, and the joint between its white moulding and the side
C_BODY = (C_FACE_Y, C_LENGTH - 0.178)
C_DOORS = (5.443, 16.061)
C_CAB_WINDOW, C_FIRST_WINDOW = (0.992, 1.654), (1.983, 3.462)
C_WINDOWS = (C_CAB_WINDOW, C_FIRST_WINDOW, *_windows(C_DOORS)[2:])  # the cab's, one alone, then pairs as on the A car
C_CAB_BACK = 1.82  # GUESS between those two windows
C_PLATE = (1.097, 1.581)  # the number's blue plate under the cab window

# ---------------------------------------------------------------- the names fotf_layout uses, so code can be shared
SHELL = 0.04  # thickness of the outer shell; the lining stands inside it
DOOR_HALF = DOOR_OPENING / 2
DOORWAY_Z = (FLOOR_Z, DOOR_HEAD_Z)
DOOR_WINDOW = LEAF_WINDOW
FRAME_LAP = 0.015  # how much of a window's rubber lies on the skin; the hole is smaller by this
FRAMES_A, FRAMES_B = A_WINDOWS, B_WINDOWS
DOOR_CENTRES_A, DOOR_CENTRES_B = A_DOORS, B_DOORS
CAB_WALL_A = CAB_BACK + CAB_WALL
END_WALL_REAR_A = A_BODY[1]
END_WALL_FRONT_B, END_WALL_REAR_B = B_BODY


def opening(frame: tuple[float, float]) -> tuple[float, float]:
    """The hole in the skin behind a window frame."""
    return frame[0] + FRAME_LAP, frame[1] - FRAME_LAP


def door_opening(c: float) -> tuple[float, float, float, float]:
    """(y0, y1, z0, z1) of the clear doorway at centre c."""
    return c - DOOR_HALF, c + DOOR_HALF, *DOORWAY_Z


def section_loop() -> list[tuple[float, float]]:
    """The body's closed section (x, z), anticlockwise seen from the front."""
    half = section_half()
    return half + [(-x, z) for x, z in reversed(half) if x > 1e-9]


def section_half() -> list[tuple[float, float]]:
    """The body's section for x >= 0, from the middle of the underside to the middle of the roof."""
    return [(0.0, SILL_Z + 0.03), (float(half_width(SILL_Z)) - 0.03, SILL_Z + 0.03)] + [(float(half_width(z)), z) for z in SIDE_Z] + list(ROOF_LINE)


if __name__ == "__main__":  # python3 blender/legacy_layout.py
    assert abs(END_REACH - 0.262) < 0.002 and abs(half_width(1.55) - HW) < 1e-9
    assert abs(sum(B_DOORS) / 2 - B_LENGTH / 2) < 1e-9 and abs(sum(A_DOORS) / 2 - sum(A_TRUCKS) / 2) < 0.03
    for doors, windows, (y0, y1) in ((A_DOORS, A_WINDOWS, (CAB_BACK, A_BODY[1])), (B_DOORS, B_WINDOWS, B_BODY)):
        assert all(a[1] < b[0] for a, b in zip(windows, windows[1:])) and y0 < windows[0][0] and windows[-1][1] < y1
        for c in doors:  # a leaf in its pocket must not cross a window
            assert min(abs(e - c) for w in windows for e in w) > DOORWAY_HALF + DOOR_TRAVEL
    zz, xx = np.meshgrid(np.linspace(CHIN_Z, 2.9, 30), np.linspace(-1.3, 1.3, 41))
    assert nose_depth(xx, zz).min() >= 0 and nose_depth(xx, zz).max() <= SEAM_Y
    assert abs(nose_side(nose_depth(1.45, 1.6), 1.6) - 1.45) < 1e-6 and abs(nose_depth(HW, 1.55) - SEAM_Y) < 1e-6
    print("layout ok; A windows", [tuple(round(v, 2) for v in w) for w in A_WINDOWS], "B doors", [round(d, 3) for d in B_DOORS])
