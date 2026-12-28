"""What is fixed to the outside of the body side: the window frames and glass, the white roof
fairing that stands proud above them (the ridge along the top of the side), and the rail the
door leaves run on.

Imported by build_fotf_car.py and build_fotf_e_car.py; nothing here runs on its own. Shapes and
places are in fotf_layout.py.

What the photos show [PHOTO]
  commons_194890618 (Civic Center, June 2026) and commons_187944673 (Lake Merritt, January 2026):
  thick black rubber frames with round corners, standing a little proud of the metal; above them
  a smooth white moulding with a flat underside that throws a shadow on the top of the side. It
  is made of pieces about 2.6 m long with a fine joint between them, has a small black sensor
  over each doorway, and ends at each plain car end in a blue cap that is slightly thicker.
  commons_154179477 (Hayward yard, solved camera) and commons_150153902: below the steel hangs a
  painted strip. Its lower edge is 0.60 m above the rail past the trucks, 0.67 m between the doors
  and 0.55 m under each door, with sloped steps.
"""
from __future__ import annotations

import bmesh
import numpy as np

from fotf_layout import (CORNER_SEG, CANTRAIL_Z, DOOR_HALF, DOOR_PROUD, DOOR_TRAVEL, DOOR_Z, FAIRING, FAIRING_Z, FLOOR_Z, FRAME_W, FRAME_Z,
                         HW, LIV_Z, ROOF_LINE, SILL_HALF, SILL_Z, WIDTH, WINDOW_R, fairing_half, half_width)
from fotf_paint import CAP_LEN
from fotf_parts import Car, add_box, flank_bands, flank_sheet, prism, rect, rounded

PIECE, JOINT = 2.6, 0.005  # the fairing's pieces and the gap between them
CAP_PROUD = 0.006  # the blue end caps stand this far off the white pieces
# The window frame, from its outer edge to the glass: (distance in, lift off the skin).
FRAME_RINGS = [(0.0, -0.002), (0.005, 0.013), (0.052, 0.016), (FRAME_W, -0.012)]
RAIL = (0.766, 0.793)  # the door rail under the leaves, bottom and top
RAIL_TRACK = 0.728  # the dark foot of the slotted track under the rail [PHOTO] commons_154179477
NOSE = (FLOOR_Z - 0.02, DOOR_Z[0])  # the threshold plate's nose, foot and top; the shut leaves stand on its top
SILL_END, SILL_TRUCK, SILL_MID, SILL_DOOR = 0.675, 0.60, 0.67, 0.555  # the lower edge of the strip below the side
UNDER_DOOR, SILL_STEP = (-1.35, 1.18), 0.15  # the deep part about a door's centre, and how long each sloped step is


def build_windows(car: Car, frames: list[tuple[float, float]]) -> None:
    for side, name in ((1, "left"), (-1, "right")):
        bm = bmesh.new()
        for y0, y1 in frames:
            flank_bands(bm, (y0, y1, *FRAME_Z), WINDOW_R, FRAME_RINGS, side, 0, seg=CORNER_SEG)
            d = FRAME_W - 0.004
            flank_sheet(bm, y0 + d, y1 - d, FRAME_Z[0] + d, FRAME_Z[1] - d, -0.013, side, 1, WINDOW_R - d, CORNER_SEG)
        car.add(f"windows_{name}", bm, ["rubber", "glass_side"], smooth=50)


def _pieces(y0: float, y1: float, caps: tuple[bool, bool]) -> list[tuple[float, float, bool]]:
    """(start, end, is a blue cap) of every fairing piece between y0 and y1."""
    a, b = y0 + (CAP_LEN if caps[0] else 0.0), y1 - (CAP_LEN if caps[1] else 0.0)
    cuts = np.linspace(a, b, round((b - a) / PIECE) + 1)
    white = [(float(p), float(q), False) for p, q in zip(cuts[:-1], cuts[1:])]
    return ([(y0, a, True)] if caps[0] else []) + white + ([(b, y1, True)] if caps[1] else [])


def build_fairing(car: Car, y0: float, y1: float, caps: tuple[bool, bool], livery_span: tuple[float, float],
                  doors: tuple[float, ...]) -> None:
    """The roof fairing along both sides from y0 to y1. caps: whether the (front, rear) end is a
    plain car end with a blue cap. Its outer face takes the top rows of the livery picture
    (livery_span = the body's front end and length), its upper part the roof picture."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()
    start, length = livery_span
    ends = {y0, y1}

    def paint(face, side: int) -> None:
        on_side = min(v.co.z for v in face.verts) < LIV_Z[1] - 0.01
        face.material_index = 0 if on_side else 1
        for loop in face.loops:
            x, y, z = loop.vert.co
            t, h = (y - start) / length, (max(z, FAIRING_Z + 0.012) - LIV_Z[0]) / (LIV_Z[1] - LIV_Z[0])
            side_uv = (t, 0.5 + 0.5 * h) if side > 0 else (1.0 - t, 0.5 * h)
            loop[uv].uv = side_uv if on_side else ((x + HW) / WIDTH, t)

    for side in (1, -1):
        for a, b, cap in _pieces(y0, y1, caps):
            lift = CAP_PROUD if cap else 0.0
            profile = [(x + (lift if x > 1.38 else 0.0), z + (lift if z > 2.95 else 0.0)) for x, z in FAIRING]
            near, far = [[bm.verts.new((side * x, y, z)) for x, z in profile] for y in (a + JOINT / 2, b - JOINT / 2)]
            for i in range(len(profile) - 1):
                ring = (near[i], far[i], far[i + 1], near[i + 1])
                paint(bm.faces.new(ring if side > 0 else ring[::-1]), side)
            for y, row in ((a, near), (b, far)):
                if cap or y in ends:  # close the ends that show, down to the skin behind
                    back = [bm.verts.new((side * x, row[0].co.y, z)) for x, z in ((ROOF_LINE[2][0], ROOF_LINE[2][1]), (half_width(CANTRAIL_Z) - 0.01, CANTRAIL_Z))]
                    face = bm.faces.new(row + back)
                    face.normal_update()
                    if (face.normal.y > 0) != (y == b):
                        face.normal_flip()
                    paint(face, side)
        for _, joint, _ in _pieces(y0, y1, caps):  # dark rubber behind the joints, or the sky shows through them
            if joint in ends:
                continue
            for (xa, za), (xb, zb) in zip(FAIRING[:-2], FAIRING[1:-1]):
                ring = [bm.verts.new((side * (x - 0.004), y, z + (0.004 if z < FAIRING_Z + 0.02 else -0.004)))
                        for x, y, z in ((xa, joint - JOINT, za), (xa, joint + JOINT, za), (xb, joint + JOINT, zb), (xb, joint - JOINT, zb))]
                bm.faces.new(ring if side > 0 else ring[::-1]).material_index = 2
        for c in doors:  # the small black sensor over each doorway
            x = fairing_half(2.905)
            lo, hi = sorted((side * (x - 0.02), side * (x + 0.004)))
            add_box(bm, (lo, c - 0.05, 2.890), (hi, c + 0.05, 2.920), 2)
    car.add("roof_fairing", bm, ["livery", "roof_white", "rubber"], smooth=40)
    build_sill_plates(car, y0 if caps[0] else y0 + 0.50, y1, doors, livery_span)


def sill_edge(y0: float, y1: float, doors: tuple[float, ...]) -> list[tuple[float, float]]:
    """(distance, height) along the lower edge of the painted strip, front to rear. The rear door's
    deep part is the front door's turned round (ASSUMPTION: the photos show the front two)."""
    edge = [(y0, SILL_END), (y0 + 0.85, SILL_END), (y0 + 0.85 + SILL_STEP, SILL_TRUCK)]
    for i, c in enumerate(doors):
        first, last = i == 0, i == len(doors) - 1
        a, b = (-UNDER_DOOR[1], -UNDER_DOOR[0]) if last else UNDER_DOOR
        edge += [(c + a, SILL_TRUCK if first else SILL_MID), (c + a + SILL_STEP, SILL_DOOR),
                 (c + b - SILL_STEP, SILL_DOOR), (c + b, SILL_TRUCK if last else SILL_MID)]
    return edge + [(y1 - 0.85 - SILL_STEP, SILL_TRUCK), (y1 - 0.85, SILL_END), (y1, SILL_END)]


def build_sill_plates(car: Car, y0: float, y1: float, doors: tuple[float, ...], livery_span: tuple[float, float]) -> None:
    """The painted strip that hangs below the steel side. The livery picture has no room for it under
    the sill, so it wears the paint of the strip just above (fotf_paint.sill_strip)."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()
    start, length = livery_span
    top = SILL_Z + 0.012
    edge = sill_edge(y0, y1, doors)
    assert all(a[0] <= b[0] for a, b in zip(edge, edge[1:])), "the steps of the sill strip overlap"
    for side in (1, -1):
        rows = [[bm.verts.new((side * (half_width(z) + 0.003 - 0.2 * max(0.0, SILL_Z - z)), y, z)) for z in (top, foot)] for y, foot in edge]
        for (a, b), (c, d) in zip(rows[:-1], rows[1:]):
            face = bm.faces.new((a, b, d, c) if side > 0 else (c, d, b, a))
            for loop in face.loops:
                t, h = (loop.vert.co.y - start) / length, (np.interp(loop.vert.co.z, (SILL_DOOR, top), (0.70, 0.785)) - LIV_Z[0]) / (LIV_Z[1] - LIV_Z[0])
                loop[uv].uv = (t, 0.5 + 0.5 * h) if side > 0 else (1.0 - t, 0.5 * h)
            face.normal_update()
            if face.normal.x * side < 0:
                face.normal_flip()
    car.add("sill_plates", bm, ["livery"])


def build_door_rails(car: Car, doors: tuple[float, ...]) -> None:
    """The rail along the foot of each doorway that carries the open leaves, and the threshold's nose: the upright
    outer edge of the plate on the doorway floor (fotf_saloon_walls.build_sill), just under the shut leaves. The nose
    is outside the car, so it is the car's steel, lit by the light out there. In the saloon's lit material it glowed
    as a bright line under every shut door at night."""
    bm = bmesh.new()
    reach = DOOR_HALF + DOOR_TRAVEL + 0.14
    for side in (1, -1):
        for c in doors:
            lo, hi = sorted((side * (half_width(RAIL[0]) - 0.02), side * (half_width(RAIL[1]) + DOOR_PROUD - 0.004)))
            prism(bm, rounded(rect(lo, hi, c - reach, c + reach), (hi - lo) * 0.45, 3), "XY", *RAIL, 0)  # rounded ends
            x = side * (half_width(RAIL[0]) + DOOR_PROUD - 0.022)
            x0, x1 = sorted((x, x - side * 0.05))
            prism(bm, rounded(rect(x0, x1, c - reach + 0.04, c + reach - 0.04), 0.02, 1), "XY", RAIL_TRACK, RAIL[0], 1)
            a, b = c - DOOR_HALF, c + DOOR_HALF
            nose = [(a, NOSE[0]), (b, NOSE[0]), (b, NOSE[1]), (a, NOSE[1])]  # wound to face +x
            bm.faces.new([bm.verts.new((side * SILL_HALF, y, z)) for y, z in (nose if side > 0 else nose[::-1])])
    assert RAIL[1] < DOOR_Z[0], "the door leaves cut through their rail"
    car.add("door_rails", bm, ["steel", "rubber"], smooth=40)
