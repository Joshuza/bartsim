"""What hangs on the cab's side of the A car's back wall: the steel face and louvres of the cab door, the screwed door posts
with the strike plate, the screwed cover strip over the panel joint behind the operator, and a small button box by the window.

[VIDEO] youtube.com/watch?v=7rNohBQM9bk (BART, "Come tour the BART Exhibit at the Western Railway Museum"), 2:46 to 3:06, in
the cab of A car 1164. The sizes are read by eye against the seat's back and the door post; the wall was plain before.
"""
from __future__ import annotations

import legacy_parts  # noqa: F401  first: it puts the legacy car's shape where the shared helpers read it
import numpy as np

import legacy_layout as L
from fotf_saloon_parts import rounded_rect
from legacy_cab_parts import ARC, BACK, GLOSS, LIT, METAL, CabPainter, cyl, frame_at, placed

POST_WIDE, POST_PROUD = 0.035, 0.016  # legacy_cab.py build_back_wall's door frame
LEAF_PROUD = 0.004  # the steel sheet in front of the door leaf
JOINT_X = -0.90  # the panel joint behind the operator
LOUVRE_W, LOUVRE_Z, LOUVRES = 0.46, (L.FLOOR_Z + 0.12, L.FLOOR_Z + 0.52), 9
SCREW_STEP = 0.26


def screws(pt: CabPainter, x: float, z0: float, z1: float, proud: float) -> None:
    """A column of screw heads on a face that stands `proud` metres in front of the wall."""
    for z in np.linspace(z0, z1, round((z1 - z0) / SCREW_STEP) + 1):
        cyl(pt, (x, z, proud + 0.001), 0.0055, 0.003, "Z", METAL, "steel_dark")


def plate(pt: CabPainter, x0: float, z0: float, x1: float, z1: float, low: float, high: float, mat: int, swatch: str, bevel: float = 0.0015) -> None:
    pt.moulding([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], "XY", low, high, mat, swatch, bevel)


def steel_door(pt: CabPainter) -> None:
    """A steel sheet over the leaf round its window, louvres at its foot and a lever at the lock."""
    x0, x1, z0, top = L.CAB_DOOR
    a, c, low, high = L.CAB_DOOR_WINDOW
    pt.frame(rounded_rect(x0 + 0.012, x1 - 0.012, z0 + 0.012, top - 0.012, 0.004, ARC), rounded_rect(a - 0.016, c + 0.016, low - 0.016, high + 0.016, 0.07, ARC),
             "XY", 0.0, LEAF_PROUD, METAL, "steel")
    foot, head = LOUVRE_Z
    pitch = (head - foot) / LOUVRES
    for k in range(LOUVRES):
        y = foot + pitch * k
        plate(pt, -LOUVRE_W / 2, y + 0.02 * pitch, LOUVRE_W / 2, y + 0.24 * pitch, LEAF_PROUD, LEAF_PROUD + 0.0055, LIT, "gap", 0.0)
        h = LEAF_PROUD
        pt.moulding([(y + 0.24 * pitch, h + 0.0145), (y + 0.34 * pitch, h + 0.0165), (y + 0.98 * pitch, h + 0.001), (y + 0.24 * pitch, h + 0.001)],
                    "YZ", -LOUVRE_W / 2, LOUVRE_W / 2, METAL, "steel", 0.0)
    plate(pt, x1 - 0.078, 1.88, x1 - 0.032, 2.08, LEAF_PROUD, LEAF_PROUD + 0.006, METAL, "steel_bright")
    cyl(pt, (x1 - 0.055, 2.01, LEAF_PROUD + 0.026), 0.011, 0.044, "Z", METAL, "steel_bright")
    plate(pt, x1 - 0.165, 2.000, x1 - 0.045, 2.020, LEAF_PROUD + 0.040, LEAF_PROUD + 0.054, METAL, "steel_bright", 0.004)


def build_back_details(pt: CabPainter) -> None:
    """Built with x to the car's left, y up and z out of the wall into the cab, then stood on the wall."""
    x0, x1, z0, top = L.CAB_DOOR
    with placed(pt, frame_at((0.0, BACK, 0.0), (1, 0, 0), (0, 0, 1))):
        steel_door(pt)
        for x in (x0 - POST_WIDE / 2, x1 + POST_WIDE / 2):
            screws(pt, x, z0 + 0.10, top - 0.08, POST_PROUD)
        plate(pt, x1 + 0.006, 1.93, x1 + 0.029, 2.07, POST_PROUD, POST_PROUD + 0.003, METAL, "steel_bright")
        plate(pt, JOINT_X - 0.021, z0 + 0.02, JOINT_X + 0.021, 2.955, 0.004, 0.009, LIT, "frame")
        for x in (JOINT_X - 0.013, JOINT_X + 0.013):
            screws(pt, x, z0 + 0.12, 2.90, 0.009)
        plate(pt, -1.235, 2.56, -1.175, 2.66, 0.004, 0.034, GLOSS, "grey_box", 0.004)
        cyl(pt, (-1.205, 2.625, 0.039), 0.011, 0.010, "Z", GLOSS, "white")
