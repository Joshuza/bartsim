"""The ends of the saloon: the lime walls with their posters and the amber sign, the short passage between the
lockers at a plain end, the two sliding leaves toward the next car, and the D car's single door to its cab.
Imported by fotf_saloon.py; nothing here runs on its own.

Every function takes `d`, which turns metres out of the wall toward the passengers into a y of the car.
x = the car's left, z = up, metres.
"""
from __future__ import annotations

import bmesh
from mathutils import Matrix, Vector

from fotf_d_nose import CAB_DOOR_WINDOW
from fotf_layout import END_CORNER_SEG, END_GLASS_IN, FLOOR_Z
from fotf_parts import end_door_window, mirror_x
from fotf_saloon_parts import Painter, rounded_rect
from fotf_saloon_plan import CEILING_Z, GLOW, LED, LIT, LOCKER_DEEP, PASSAGE_HALF, PROFILE, SIGNS
from fotf_saloon_walls import card, framed_poster, on_end

DOOR_TOP = 2.80  # the opening in the lime wall at the D car's cab door
# At a plain end the header's top stands 1.80 m over the floor and a green band about 68 mm tall lies between it and the
# amber sign, holding the car number plate (carNumbers.js): [PHOTO] car 4015 X and commons_67038466.
PLAIN_DOOR_TOP = 2.767
CAB_DOOR_HALF = 0.46
# The posters left and right of the door, as seen from inside [PHOTO] commons_90399746 and commons_67038466.
END_POSTERS = (("poster_evacuation", "poster_loop"), ("poster_prepared", "poster_evacuation"))


def lime_wall(pt: Painter, y: float, facing: int, door: float, top: float) -> None:
    """The lime wall itself, with an opening `door` wide to each side of its middle and `top` high, and the frame round that."""
    toward = Vector((0.0, y + facing * 5.0, 2.0))
    d = lambda k: y + facing * k  # noqa: E731
    above = [(0.55, 2.974), (0.485, 2.985), (0.46, CEILING_Z)]  # the ceiling over the opening
    half = above[:1] + [(x, z) for x, z, _ in PROFILE if x >= above[0][0]]  # this side's section, ceiling to floor
    for s in (1, -1):
        outline = [(s * x, z) for x, z in half] + [(s * door, FLOOR_Z), (s * door, top)]
        start = pt.mark()
        face = pt.bm.faces.new([pt.bm.verts.new((x, y, z)) for x, z in outline])
        face.normal_update()
        if face.normal.y * facing < 0:
            face.normal_flip()
        pt.paint(start, "end_lime", LIT)
    over = [(x, y, z) for x, z in above]
    pt.quad([(-door, y, top), (door, y, top), *over, *((-x, b, z) for x, b, z in reversed(over))], toward, LIT, "end_lime")
    # The jambs run up into the header; their faces stand 1 mm further back, so the header's face is the one seen.
    for x0, x1, z0, z1, out in ((-door - 0.05, -door + 0.01, FLOOR_Z, top, 0.029), (door - 0.01, door + 0.05, FLOOR_Z, top, 0.029),
                                (-door - 0.05, door + 0.05, top - 0.04, top + 0.02, 0.03)):
        pt.moulding(rounded_rect(x0, x1, z0, z1, 0.015, 2), "XZ", *sorted((d(0.0), d(out))), LIT, "end_steel", 0.008)


def passage(pt: Painter, y_wall: float, y_door: float, top: float) -> None:
    """The way between the lockers: steel walls, a ceiling with a small round lamp [PHOTO] commons_67038466."""
    x, middle = PASSAGE_HALF, (y_wall + y_door) / 2
    inside = Vector((0.0, middle, 2.0))
    for s in (1, -1):
        pt.quad([(s * x, y_wall, FLOOR_Z), (s * x, y_door, FLOOR_Z), (s * x, y_door, top), (s * x, y_wall, top)], inside, LIT, "end_steel")
    pt.quad([(-x, y_wall, top), (x, y_wall, top), (x, y_door, top), (-x, y_door, top)], inside, LIT, "ceiling")
    start = pt.mark()
    bmesh.ops.create_cone(pt.bm, cap_ends=True, segments=16, radius1=0.07, radius2=0.07, depth=0.016,
                          matrix=Matrix.Translation((0.0, middle, top - 0.008)))
    pt.paint(start, "led", LED)


def build_end(pt: Painter, y_door: float, facing: int, car_beyond: bool, posters: tuple[str, str]) -> float:
    """One end of the saloon, its end door at y_door. facing +1: it looks toward the rear, so it is the front end.
    car_beyond: a plain end with the sliding leaves toward the next car; without one it has the D car's cab door.
    Returns the y of the lime wall. [PHOTO] commons_90399746, commons_67038466, flickr_14186366864."""
    y = y_door + facing * (LOCKER_DEEP if car_beyond else 0.0)
    door = PASSAGE_HALF if car_beyond else CAB_DOOR_HALF
    top = PLAIN_DOOR_TOP if car_beyond else DOOR_TOP
    lime_wall(pt, y, facing, door, top)
    toward = Vector((0.0, y + facing * 5.0, 2.0))
    d = lambda k: y_door + facing * k  # noqa: E731
    at = on_end(facing, y)
    if car_beyond:
        passage(pt, y, y_door, top)
        sliding_leaves(pt, d, door, top, toward)
        for u, plate in ((-0.27, "no_entry"), (0.27, "no_standing")):  # stuck on the glass, about 1.05 m up [PHOTO] as above
            card(pt, on_end(facing, y_door), (u - 0.07, u + 0.07, FLOOR_Z + 1.05, FLOOR_Z + 1.121), END_GLASS_IN + 0.002, SIGNS, box=plate)
    else:
        cab_door(pt, d, door, DOOR_TOP, toward)
    for u, picture in zip((-0.86, 0.86), posters):
        framed_poster(pt, at, u, 1.95, (0.43, 0.55), picture)
    card(pt, at, (-1.07, -0.65, 2.535, 2.595), 0.007, SIGNS, box="equipment")
    card(pt, at, (0.755, 0.965, 2.535, 2.5875), 0.007, SIGNS, box="security")
    # The sign as in the photos: 0.71 by 0.085 m with its frame, 8.4 to 1
    pt.moulding(rounded_rect(-0.355, 0.355, 2.855, 2.94, 0.006, 2), "XZ", *sorted((y, y + facing * 0.010)), LIT, "black", 0.003)
    card(pt, at, (-0.342, 0.342, 2.8615, 2.9336), 0.016, GLOW, box="sign")
    return y


def _panel(pt: Painter, d, span: tuple, out: tuple, swatch: str, corner: float, edge: float) -> None:
    """A flat part with rounded corners. span: x0, x1, z0, z1; out: how far its back and front stand out."""
    pt.moulding(rounded_rect(*span, corner, 4 if corner > 0.05 else 2), "XZ", *sorted((d(out[0]), d(out[1]))), LIT, swatch, edge)


def sliding_leaves(pt: Painter, d, half: float, top: float, toward: Vector) -> None:
    """Two stainless leaves that meet on a black seal, a tall window in each: a raised steel ring and a dark rubber
    round a hole, the glass in it (end_door_<front|rear> in fotf_fittings.py), so the next car shows through.
    [PHOTO] commons_90399746 and commons_67038466; the window's size is END_DOOR_WINDOW (fotf_layout.py)."""
    for m in (1, -1):
        ring, rubber, hole = (end_door_window(m, grow) for grow in (0.024, 0.012, 0.0))
        pt.frame(mirror_x(rounded_rect(*sorted((0.008, half - 0.01)), FLOOR_Z, top - 0.03, 0.01, END_CORNER_SEG), m), ring, "XZ",
                 *sorted((d(-0.03), d(-0.005))), LIT, "end_steel")
        pt.frame(ring, rubber, "XZ", *sorted((d(-0.03), d(0.004))), LIT, "end_steel")
        pt.frame(rubber, hole, "XZ", *sorted((d(-0.03), d(-0.008))), LIT, "rubber")
    pt.quad([(-0.008, d(-0.01), FLOOR_Z), (0.008, d(-0.01), FLOOR_Z), (0.008, d(-0.01), top - 0.03), (-0.008, d(-0.01), top - 0.03)],
            toward, LIT, "rubber")


def cab_door(pt: Painter, d, half: float, top: float, toward: Vector) -> None:
    """One grey leaf on a long hinge, with steel posts beside it and a thick black rubber round its window.
    [PHOTO] flickr_14186366864, taken in the 2014 mockup and scaled by the sign above the door: leaf 0.81 m wide,
    window 0.62 m, rubber 5 cm, hinge on the car's left.
    The photo ends 0.6 m below the top, so the window's foot and the handle are GUESSES. The cab's side of the
    same door is in fotf_d_cab.py build_back_wall.
    The window is an opening through the leaf, with its glass in cab_door_glass (fotf_d_nose.py), so the cab shows
    through it and the saloon from the cab."""
    leaf, leaf_top = 0.405, top - 0.07
    window = rounded_rect(*CAB_DOOR_WINDOW, 0.105, 4)
    pt.frame(rounded_rect(-half, half, FLOOR_Z, top, 0.004, 4), window, "XZ", *sorted((d(-0.031), d(-0.03))), LIT, "rubber")
    for m in (1, -1):
        x0, x1 = sorted((m * (leaf + 0.008), m * half))  # a steel post; the door frame stands beside it
        _panel(pt, d, (x0, x1, FLOOR_Z, top - 0.03), (-0.03, 0.012), "handle", 0.004, 0.004)
    rubber = rounded_rect(-0.36, 0.36, 1.83, leaf_top - 0.06, 0.15, 4)
    pt.frame(rounded_rect(-leaf, leaf, FLOOR_Z + 0.01, leaf_top, 0.004, 4), rubber, "XZ", *sorted((d(-0.028), d(-0.002))), LIT, "steel_door")
    pt.frame(rubber, window, "XZ", *sorted((d(-0.028), d(0.006))), LIT, "rubber")
    pt.tube([(leaf + 0.004, d(0.004), FLOOR_Z + 0.03), (leaf + 0.004, d(0.004), leaf_top - 0.01)], 0.007, LIT, "handle", bend=None)  # the hinge
    x = -leaf + 0.022  # a short pull between the window and the edge
    pt.tube([(x, d(-0.002), 1.93), (x, d(0.04), 1.93), (x, d(0.04), 2.08), (x, d(-0.002), 2.08)], 0.008, LIT, "handle", bend=0.012)
