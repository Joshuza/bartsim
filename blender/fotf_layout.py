"""Where everything is on the body of a Fleet of the Future car: its cross-section, the roof
fairing, the doors and the windows. Numbers and plain geometry only, no Blender objects.

Imported by the other fotf_*.py files. Frame: x = the car's left, y = toward the rear, z = up,
origin on the track centreline at top of rail. Source tags ([PUB], [PHOTO], INVENTED) as in the
header of build_fotf_car.py. docs/car-differences.md tells how the photo figures were measured.

THE CROSS-SECTION, which is what makes this train look like itself [PHOTO]
  The side is widest just below the windows (z 1.6 m). Above that it leans in as an almost flat
  plane, 21 cm by the top; below, it folds in under the car, 17 cm by the sill. A white fairing
  with a flat underside runs along the top of the side and stands 8 cm proud of it: that is the
  ridge. The doors hang outside the skin and are 5 cm proud.
  Measured on commons_187944673 (Lake Merritt, looking along the car side, 5539 px original):
  the edge of an open door leaf was traced and the camera's 4.7 degree tilt solved from it.
"""
from __future__ import annotations

import math

import numpy as np

# ---------------------------------------------------------------- published
LENGTH_OVER_COUPLERS = 21.336  # [PUB] 70 ft, the same figure for D and E cars
# [PUB] bart.gov/about/history/facts: "Nominal width at Carbody (at closed door panels) - 126 in
# (130in)". Read as: the body is 126 in wide, and 130 in where the closed doors stand proud.
WIDTH, WIDTH_AT_DOORS = 126 * 0.0254, 130 * 0.0254
HW = WIDTH / 2
FLOOR_Z = 0.99  # [PUB] 39 in
GAUGE = 1.676  # [PUB] 5 ft 6 in

# ---------------------------------------------------------------- cross-section
SILL_Z = 0.72  # [PHOTO] bottom of the side skin, commons_154179477
ROOF_Z = 3.20  # [PHOTO] see the header of build_fotf_car.py
CANTRAIL_Z = 2.87  # the skin's top edge, hidden behind the fairing
# How far the skin lies inside its widest point, by height [PHOTO].
SIDE_Z = (0.72, 0.86, 1.00, 1.15, 1.30, 1.45, 1.60, 1.76, 1.93, 2.10, 2.30, 2.55, 2.87)
SIDE_IN = (0.170, 0.142, 0.104, 0.067, 0.032, 0.009, 0.0, 0.007, 0.032, 0.066, 0.108, 0.161, 0.214)
# The roof over the saloon, from the skin's top edge to the middle (x, z).
ROOF_LINE = ((1.368, 2.94), (1.31, 3.02), (1.225, 3.085), (1.05, 3.122), (0.80, 3.157), (0.55, 3.181), (0.28, 3.196))
# The fairing's outline, from the inner end of its flat underside, round the ridge, to the groove
# where it meets the roof sheets (x, z). [PHOTO] commons_194890618, commons_187944673
FAIRING_Z = 2.856
FAIRING = ((1.376, 2.856), (1.462, 2.856), (1.474, 2.866), (1.474, 2.900), (1.462, 2.946), (1.437, 2.990),
           (1.396, 3.030), (1.345, 3.058), (1.275, 3.094), (1.232, 3.108), (1.228, 3.080))
# The nose moulding of a D car is wider than the side at its top and foot: it is flush with the
# fairing. [PHOTO] commons_63270197 (head-on), its outline at eight heights.
NOSE_Z = (0.49, 0.72, 0.87, 1.10, 1.30, 1.50, 1.65, 1.90, 2.20, 2.50, 2.87)
NOSE_HALF = (1.395, 1.440, 1.472, 1.530, 1.568, 1.595, 1.600, 1.588, 1.558, 1.520, 1.476)

SHELL = 0.04  # INVENTED wall thickness, only seen in the window reveals
END_R = 0.03  # [PHOTO] commons_194890618: the end wall meets the side at an almost sharp corner
PLAIN_END_REACH = 0.19  # [PHOTO] coupler face beyond a plain end wall: two coupled cars are 0.38 m apart
# The window in the left leaf of a plain end's door (x0, x1, z0, z1; the right leaf's is mirrored) and the radius of
# its corners. One hole through the leaf, the end wall and the door's outer face, so the next car shows through.
# [PHOTO] commons_90399746 and commons_67038466, scaled by the doorway, 1.1 m wide: each window about 0.32 m
# wide, 0.30 m from the middle, its foot 0.35 m and its top 1.70 m over the floor, with large round corners.
END_DOOR_WINDOW = (0.115, 0.435, FLOOR_Z + 0.35, FLOOR_Z + 1.70)
END_DOOR_WINDOW_R = 0.09
END_CORNER_SEG = 8  # pieces in its corners: it stands inside the gangway's rubber walls
# The glass sits in the leaf, this far out of the saloon from the leaves' plane (the saloon's end, 2 cm inside the end wall).
END_GLASS_IN = -0.021  # 1 mm into the end wall's hole, off the plane of its inner face

# ---------------------------------------------------------------- doors and windows
# [PHOTO] All from one fit of three photos (docs/car-differences.md): good to about 3 cm on an E
# car. The D car's front section came out 0.5 m too long for 70 ft, so its doors are drawn 3 %
# closer together than measured to keep the published length.
DOOR_PITCH_E, DOOR_PITCH_D = 5.42, 5.25
DOOR_LEAF = 0.80  # each leaf; it overlaps the doorway's edge
DOOR_HALF = 0.68  # half of the doorway
# The leaf, from the threshold plate's top (fotf_saloon_walls.build_sill) to just under the fairing: a shut micro-plug leaf
# closes onto the threshold, it does not hang below the floor beside the platform.
DOOR_Z = (FLOOR_Z + 0.008, 2.845)
DOORWAY_Z = (0.97, 2.80)
SILL_HALF = 5.053 * 0.3048  # [SRC] the car at floor level, BART Facilities Standards R2.1, Train Data, figure 7: 3 in from the platform
DOOR_PROUD = (WIDTH_AT_DOORS - WIDTH) / 2  # the closed leaf's face ahead of the skin, 5 cm
# Leaf window: from the meeting edge, from the leaf's outer edge, bottom, top. Measured on photos, see fotf_door_leaves.py.
DOOR_WINDOW = (0.07, 0.155, 1.91, 2.77)

FRAME_W = 0.070  # the black rubber frame round a window, seen from outside
FRAME_LAP = 0.035  # how much of it lies on the skin; the rest hangs in the opening
WINDOW_R = 0.13  # the frame's outer corner radius
CORNER_SEG = 12  # pieces in a window rubber's round corner: three showed straight facets at 1 m
INNER_CORNER_SEG = 8  # the same seen only from inside: a door leaf's gasket round its glass
FRAME_Z = (1.804, 2.845)  # outer bottom and top of the side windows' frames
WINDOW_Z = (FRAME_Z[0] + FRAME_LAP, FRAME_Z[1] - FRAME_LAP)  # the opening in the skin
PAIR_W, PAIR_GAP = 0.916, 0.138  # the pair between two doors, centred: one frame's width, the gap
WINDOWS_TO_END_E = ((1.66, 2.81), (2.875, 4.11))  # frames between the last door and a plain end, from the door's centre
WINDOWS_TO_END_D = ((1.62, 2.76), (2.825, 4.05))
DOOR_TRAVEL = DOOR_HALF - 0.02  # how far an open leaf has slid: its edge stops just inside the doorway's edge
BELT_Z, BELT_HALF = 1.62, 0.025  # the dark line under the windows
LIV_Z = (0.40, 3.06)  # what the livery picture covers, over the body length


def half_width(z: float) -> float:
    """Body half width at height z on the side, sill to cantrail."""
    return HW - float(np.interp(z, SIDE_Z, SIDE_IN))


def _closed(half: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """A section given for x >= 0 from the middle of the floor to the middle of the roof, with
    its mirror image: anticlockwise seen from the front."""
    return half + [(-x, z) for x, z in reversed(half) if x > 1e-9]


def section_loop() -> list[tuple[float, float]]:
    """The body skin's closed cross-section (x, z). The fairing is a part of its own."""
    half = [(0.0, SILL_Z - 0.04), (0.5, SILL_Z - 0.04), (1.0, SILL_Z - 0.04), (HW - SIDE_IN[0] - 0.05, SILL_Z - 0.04),
            (HW - SIDE_IN[0] - 0.012, SILL_Z - 0.025)]
    half += [(half_width(z), z) for z in SIDE_Z]
    return _closed(half + list(ROOF_LINE) + [(0.0, ROOF_Z)])


def nose_loop() -> list[tuple[float, float]]:
    """The nose moulding's cross-section: the fairing's outline is its shoulder."""
    half = [(x, SILL_Z) for x in np.arange(0.0, 1.31, 0.2)] + [(1.39, SILL_Z)]
    half += [(float(np.interp(z, NOSE_Z, NOSE_HALF)), z) for z in np.arange(0.78, 2.80, 0.1475)]
    half += [p for p in FAIRING[3:-1]] + [p for p in ROOF_LINE[3:]]
    return _closed(half + [(0.0, ROOF_Z)])


def roof_z(x: float) -> float:
    """Height of the roof sheets at lateral position x (inside the fairings)."""
    xs, zs = zip(*[(0.0, ROOF_Z), *reversed(ROOF_LINE)])
    return float(np.interp(abs(x), xs, zs))


def fairing_half(z: float) -> float:
    """Half width of the fairing's outer face at height z."""
    xs, zs = zip(*FAIRING[2:-1])
    return float(np.interp(z, zs, xs))


# ---------------------------------------------------------------- spans along the car

def window_frames(doors: tuple[float, ...], to_end: tuple, plain_front: bool) -> list[tuple[float, float]]:
    """(y0, y1) of every passenger window's frame for doors at these centres, front to rear. The
    rear end is always plain; plain_front mirrors its pair ahead of the first door (E car)."""
    out = [(doors[0] - b, doors[0] - a) for a, b in reversed(to_end)] if plain_front else []
    for a, b in zip(doors[:-1], doors[1:]):
        mid = (a + b) / 2
        out += [(mid - PAIR_GAP / 2 - PAIR_W, mid - PAIR_GAP / 2), (mid + PAIR_GAP / 2, mid + PAIR_GAP / 2 + PAIR_W)]
    return out + [(doors[-1] + a, doors[-1] + b) for a, b in to_end]


def opening(frame: tuple[float, float]) -> tuple[float, float]:
    """The hole in the skin behind a window frame."""
    return frame[0] + FRAME_LAP, frame[1] - FRAME_LAP


# The posts beside each doorway, inside: a moulding that follows the wall from the floor to the
# ceiling and stands out from it [PHOTO] commons_90399746. POST_Y: where it stands, from the door's
# centre. Its depth is by eye from that photo.
POST_Y = (DOOR_HALF + 0.03, DOOR_HALF + 0.20)


def post_face(z: float) -> float:
    """|x| of the door post's face toward the aisle at height z."""
    return half_width(z) - SHELL - 0.012 - float(np.interp(z, (1.0, 1.3, 1.9, 2.5, 2.86), (0.12, 0.12, 0.13, 0.11, 0.07)))


def door_opening(c: float) -> tuple[float, float, float, float]:
    """(y0, y1, z0, z1) of the doorway at centre c."""
    return c - DOOR_HALF, c + DOOR_HALF, *DOORWAY_Z


if __name__ == "__main__":  # python3 blender/fotf_layout.py: the figures the photos gave, and what must fit
    assert abs(half_width(1.6) - 1.6002) < 1e-3 and half_width(2.85) < 1.39 and half_width(0.8) < 1.46
    assert all(math.dist(a, b) > 1e-4 for loop in (section_loop(), nose_loop()) for a, b in zip(loop, loop[1:] + loop[:1]))
    assert max(half_width(z) + DOOR_PROUD for z in (2.7, 2.84)) < FAIRING[2][0], "a door leaf sticks out past the ridge"
    for pitch, to_end in ((DOOR_PITCH_E, WINDOWS_TO_END_E), (DOOR_PITCH_D, WINDOWS_TO_END_D)):
        first = window_frames((0.0, pitch), to_end, False)[0][0]
        assert first > DOOR_HALF + DOOR_LEAF, f"an open door covers the next window ({first:.2f} m)"
    window_out = DOOR_LEAF - DOOR_WINDOW[1]  # the leaf window's outer edge, from the meeting line
    assert 0.02 < DOOR_HALF - window_out < 0.08, "seen from inside, a strip of the leaf shows past its window"
    assert DOOR_WINDOW[3] < DOORWAY_Z[1] - 0.02, "the leaf window's top shows under the door header"
    print("layout ok")
