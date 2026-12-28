"""Trucks and underfloor equipment of the legacy cars. Imported by build_legacy_car.py.

Rockwell HPD-3 trucks have inboard bearings, so the frame stands behind the wheels and the whole wheel shows from the side
(Book 86; [SCAN]). The equipment cases are the ones the scan shows on car 1272's right side (data/legacy/scan_1272.json,
underframe_boxes); the left side is ASSUMED to be the same, no square photo of it was found.
"""
from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix, Vector

import legacy_layout as L
from fotf_parts import Car, add_box, add_cyl, prism, rounded
import fotf_underframe
from fotf_paint import rgb
from fotf_underframe import grime

# near black under the car, with the faintest film of dust: a cared-for train
fotf_underframe.ROAD_DUST, fotf_underframe.TRUCK_RUST = rgb(74, 72, 69), rgb(70, 68, 65)
fotf_underframe.TRUCK_GREY = rgb(58, 58, 59)

BOTTOM = L.UNDERFRAME_BOTTOM
# [PHOTO][SCAN] the Millbrae C train and both ends of the C1 train's line scan, within 2 cm of each other. The two fleets never couple
LEGACY_COUPLER_Z, COUPLER_HALF, COUPLER_UP = 0.610, 0.245, 0.125  # the middle, half the width and half the height of its frame
PIN_U = -0.105  # the pin, to the left as seen from ahead
HOOD_Z = (0.295, 0.415)  # the electric head under the coupler
# (near end, far end, bottom, what it is), metres ahead of the rear end wall. Edges [SCAN]; what each one is [SCAN] with its shadows
# lifted, and commons_66800588
CASES = ((0.076, 1.241, BOTTOM, "pale"), (5.49, 7.004, BOTTOM, "dark"), (7.137, 7.321, 0.168, "pale"), (7.325, 7.945, 0.160, "grille"),
         (8.323, 9.183, BOTTOM, "dark"), (9.206, 10.422, BOTTOM, "dark"), (10.445, 11.283, BOTTOM, "dark"), (11.507, 12.459, BOTTOM, "tank"),
         (12.934, 13.106, 0.173, "pale"), (13.118, 13.714, 0.173, "grille"), (14.265, 15.756, BOTTOM, "dark"))
CAB_CASES = ((20.436, 20.975, BOTTOM, "pale"), (20.975, 21.693, BOTTOM, "grille"))  # [SCAN] a latched cabinet, then a black grille in a pale frame
B_CASE = (19.65, 20.80, BOTTOM, "dark")  # a B car's Y end: the battery box's place
HOSES = ((7.945, 8.323), (12.459, 12.934), (13.714, 14.265))  # where cables hang between two cases [SCAN]
TANK_Z, TANK_R = 0.33, 0.17
# The truck's side, from the scan's two trucks: metres from a wheel's centre along the car, and over the rail [SCAN]
RING_R, CENTRE_R = 0.335, 0.323  # the bright edge inside the dark tyre
COLLECTOR = (-0.53, 0.49, 0.275, 0.39)  # the third-rail board across the outer wheel: from the truck's middle outward, then bottom and top
CAB_CASE_INNER = 0.57  # [PHOTO] San Leandro, Lafayette and Hayward: the cab's case is narrow and hangs on the car's right side only
BRAKE = (0.27, 0.72, 0.11, 0.35)  # the brake unit in front of the rear wheel
TRUCK_HALF = L.WHEELBASE / 2 + COLLECTOR[1]  # the game takes a truck's centre from its bounds, so both its ends lie this far out
CASE_HALF, CAB_CASE_HALF = 1.355, 1.12  # under the nose they stand further in [PHOTO] shop view of car 1208


def build_truck_side(bm: bmesh.types.BMesh, yc: float, s: int, collector: bool) -> None:
    """What hangs outside the wheels on one side (s is 1 or -1) of the truck at yc, for the car's right side [SCAN]. The left
    side is ASSUMED to be the same. The scan shows a third-rail board on the front truck and none on the rear one."""
    def box(x: tuple[float, float], y: tuple[float, float], z: tuple[float, float], slot: int) -> None:
        (x0, x1), (y0, y1) = sorted((s * x[0], s * x[1])), sorted(y)
        add_box(bm, (x0, y0, z[0]), (x1, y1, z[1]), slot)

    front, rear = yc - L.WHEELBASE / 2, yc + L.WHEELBASE / 2
    near, far, low, high = BRAKE  # a body with two ribs under a wider lid
    box((0.99, 1.10), (rear - near, rear - far), (low + 0.03, high - 0.03), 1)
    box((0.74, 1.14), (rear - near, rear - far + 0.08), (high - 0.03, high), 1)
    for d in (0.42, 0.56):
        box((1.10, 1.13), (rear - d - 0.02, rear - d + 0.02), (low, high - 0.03), 1)
    if not collector:
        return
    inner, outer, low, high = COLLECTOR  # held at both ends, with its cast paddle at the end by the truck's middle
    box((1.09, 1.16), (front - inner, front - outer + 0.11), (low, high), 1)  # up to the paddle
    box((1.08, 1.17), (front - outer + 0.11, front - outer), (low, high), 0)
    for d in (inner + 0.05, outer - 0.05):
        box((0.70, 1.10), (front - d - 0.04, front - d + 0.04), (low + 0.02, high - 0.02), 1)
    box((1.10, 1.18), (front - inner, front - inner - 0.10), (0.17, high), 1)
    box((1.16, 1.36), (front - inner + 0.02, front - inner - 0.20), (0.165, 0.195), 0)


def build_truck(car: Car, name: str, yc: float, collector: bool) -> bpy.types.Object:
    bm = bmesh.new()
    r = L.WHEEL_R
    for y in (yc - L.WHEELBASE / 2, yc + L.WHEELBASE / 2):
        add_cyl(bm, (0, y, r), 0.075, 1.7, "X", 1, 12)
        for s in (1, -1):
            tread = s * (L.GAUGE / 2 + 0.0675)
            add_cyl(bm, (tread, y, r), r, 0.135, "X", 0, 36)
            add_cyl(bm, (s * (L.GAUGE / 2 - 0.015), y, r), r + 0.027, 0.03, "X", 0, 36)
            face = s * (L.GAUGE / 2 + 0.136)
            for radius, thick, slot in ((r - 0.006, 0.006, 1), (RING_R, 0.012, 0), (CENTRE_R, 0.018, 1)):  # dark tyre, bright ring, dark centre
                add_cyl(bm, (face, y, r), radius, thick, "X", slot, 32)
            add_cyl(bm, (face + s * 0.025, y, r), 0.085, 0.04, "X", 1, 14)
            add_cyl(bm, (s * 0.40, y, r), 0.25, 0.05, "X", 0, 20)  # brake disc
        add_box(bm, (-0.36, y - 0.28, 0.20), (0.36, y + 0.28, 0.54), 1)  # motor and gear unit
    for s in (1, -1):  # the frame, between the wheels: from the side nothing shows through under it [SCAN]
        line = rounded([(yc - TRUCK_HALF, 0.44), (yc - 0.95, 0.40), (yc - 0.68, 0.15), (yc + 0.68, 0.15), (yc + 0.95, 0.40), (yc + TRUCK_HALF, 0.44),
                        (yc + TRUCK_HALF, 0.57), (yc - TRUCK_HALF, 0.57)], 0.05, 1)
        prism(bm, line, "YZ", *sorted((s * 0.60, s * 0.74)), 1)
        add_cyl(bm, (s * 1.02, yc, 0.52), 0.21, 0.22, "Z", 1, 18)  # air bellows
        add_box(bm, (min(s * 0.74, s * 1.22), yc - 0.24, 0.32), (max(s * 0.74, s * 1.22), yc + 0.24, 0.41), 1)  # its bracket
        build_truck_side(bm, yc, s, collector)
    add_box(bm, (-0.9, yc - 0.22, 0.36), (0.9, yc + 0.22, 0.56), 1)
    return car.add(name, bm, ["steel", "underframe"], smooth=40)


DARK, PALE, STEEL, BLACK = range(4)  # the underfloor's materials


def add_hose(bm: bmesh.types.BMesh, a: Vector, b: Vector, sag: float, radius: float = 0.018, steps: int = 5, sides: int = 4) -> None:
    """A cable hung between two points."""
    rings = []
    for k in range(steps + 1):
        t = k / steps
        p = a.lerp(b, t) - Vector((0, 0, 4 * sag * t * (1 - t)))
        slope = math.atan2((b - a).z - 4 * sag * (1 - 2 * t), (b - a).y)
        rings.append([bm.verts.new(p + Vector((radius * math.cos(w), -radius * math.sin(w) * math.sin(slope), radius * math.sin(w) * math.cos(slope))))
                      for w in (2 * math.pi * i / sides for i in range(sides))])
    for p, q in zip(rings, rings[1:]):
        for i in range(sides):
            f = bm.faces.new((p[i - 1], p[i], q[i], q[i - 1]))
            f.material_index = BLACK
            f.normal_update()
            if f.normal.dot(f.calc_center_median() - sum((v.co for v in p + q), Vector()) / (2 * sides)) < 0:
                f.normal_flip()


def build_case(bm: bmesh.types.BMesh, s: int, y0: float, y1: float, bottom: float, half: float, what: str, inner: float = 0.30) -> None:
    """One underfloor case on one side, from y0 to y1, its outer face at half and its inner one at inner [SCAN]."""
    top, sill = L.SILL_Z + 0.03, L.SILL_Z

    def box(x: tuple[float, float], y: tuple[float, float], z: tuple[float, float], slot: int) -> None:
        xa, xb = sorted((s * x[0], s * x[1]))
        add_box(bm, (xa, y[0], z[0]), (xb, y[1], z[1]), slot)

    if what == "tank":  # an air tank along the car in two straps, a dark case behind it
        x = s * (half - TANK_R)
        add_cyl(bm, (x, (y0 + y1) / 2, TANK_Z), TANK_R, y1 - y0 - 0.12, "Y", STEEL, 16)
        for y in (y0 + 0.03, y1 - 0.03):  # its domed ends
            add_cyl(bm, (x, y, TANK_Z), TANK_R * 0.86, 0.06, "Y", STEEL, 12)
        for y in (y0 + 0.24, y1 - 0.24):
            add_cyl(bm, (x, y, TANK_Z), TANK_R + 0.007, 0.045, "Y", DARK, 16)
        box((0.30, half - 2 * TANK_R - 0.05), (y0, y1), (bottom, top), DARK)
        return
    if what == "grille":  # a dark mesh set back in a frame
        rim, back = 0.045, 0.05
        edge = PALE if half == CAB_CASE_HALF else DARK
        box((inner + 0.01, half - back), (y0 + 0.008, y1 - 0.008), (bottom + 0.008, top - 0.008), BLACK)
        box((half - back - 0.01, half), (y0, y1), (bottom, bottom + rim), edge)
        box((half - back - 0.01, half), (y0, y1), (sill - rim, top), edge)
        for a, b in ((y0, y0 + rim), (y1 - rim, y1)):
            box((half - back - 0.01, half - 0.001), (a, b), (bottom + rim, sill - rim), edge)
        if edge == PALE:  # the slanted plate in its upper front corner
            prism(bm, [(y0 + rim, sill - rim), (y0 + rim, sill - rim - 0.13), (y0 + rim + 0.10, sill - rim)], "YZ", *sorted((s * (half - 0.02), s * (half - 0.004))), PALE)
            for a, b in ((inner, inner + 0.17), (half - 0.20, half - back - 0.012)):  # what shows from ahead: two pale uprights, dark between [PHOTO]
                box((a, b), (y0 - 0.004, y0 + 0.03), (bottom + 0.004, top - 0.004), PALE)
        return
    slot = PALE if what == "pale" else DARK
    low, high, step = (0.38, 0.44, 0.045) if what == "pale" else (sill - 0.075, sill - 0.03, 0.035)  # the ledge that catches the light [SCAN]
    prism(bm, [(s * x, z) for x, z in ((inner, bottom), (half - 0.02, bottom), (half, bottom + 0.02), (half, low), (half - step, high), (half - step, top), (inner, top))], "XZ", y0, y1, slot)
    n = max(1, round((y1 - y0) / 0.75))
    for k in range(n):  # its covers, each with a latch at the foot
        p, q = y0 + (y1 - y0) * k / n + 0.03, y0 + (y1 - y0) * (k + 1) / n - 0.03
        if q - p > 0.2:
            box((half - 0.01, half + 0.010), (p, q), (bottom + 0.045, low - 0.02), slot)
            for y in (p + 0.25 * (q - p), p + 0.75 * (q - p)) if slot == PALE else ((p + q) / 2,):
                box((half, half + 0.024), (y - 0.022, y + 0.022), (bottom + 0.035, bottom + 0.105), STEEL if slot == PALE else DARK)


def build_draft_gear(bm: bmesh.types.BMesh, back: float) -> None:
    """What carries the A car's folded coupler behind the bumper: two cheeks, a stub under them, and beams back to the case at y = back [SCAN]."""
    front, rear, foot = L.BUMPER_FRONT_Y + 0.26, L.BUMPER_FRONT_Y + 0.72, 0.42
    for s in (1, -1):
        prism(bm, [(front, foot), (rear, foot), (rear + 0.05, 0.62), (rear, 0.80), (front, 0.80)], "YZ", *sorted((s * 0.262, s * 0.31)), DARK)
        prism(bm, [(rear - 0.02, foot + 0.01), (back + 0.02, 0.33), (back + 0.02, 0.41), (rear - 0.02, foot + 0.10)], "YZ", *sorted((s * 0.268, s * 0.304)), DARK)
        for y in (front + 0.10, rear - 0.10):
            add_cyl(bm, (s * 0.315, y, 0.52), 0.028, 0.03, "X", DARK, 6)
        add_hose(bm, Vector((s * 0.36, rear - 0.05, 0.52)), Vector((0.29 if s > 0 else -0.60, back + (0.14 if s > 0 else 0.02), 0.47)), 0.07)
    add_box(bm, (-0.262, front + 0.12, 0.37), (0.262, front + 0.26, 0.435), DARK)
    add_box(bm, (-CAB_CASE_INNER, back + 0.012, 0.30), (0.31, back + 0.20, L.SILL_Z + 0.03), DARK)  # the cross beam they end at, beside the case
    add_box(bm, (0.56, front + 0.30, 0.50), (0.60, front + 0.32, 0.80), DARK)  # a strap that hangs on the open side [PHOTO]


def build_running_gear(car: Car, trucks: tuple[float, float], rear_wall: float, kind: str) -> list[bpy.types.Object]:
    objs = [build_truck(car, n, y, n == "truck_front") for n, y in zip(("truck_front", "truck_rear"), trucks)]
    bm = bmesh.new()
    top = L.SILL_Z + 0.03
    cab_cases = CAB_CASES if kind == "a" else ()
    for a, b, bottom, what in CASES + cab_cases + ((B_CASE,) if kind == "b" else ()):
        under_cab = (a, b, bottom, what) in cab_cases
        for s in (-1,) if under_cab else (1, -1):
            build_case(bm, s, rear_wall - b, rear_wall - a, bottom, CAB_CASE_HALF if under_cab else CASE_HALF, what, CAB_CASE_INNER if under_cab else 0.30)
    for a, b in HOSES:
        for s in (1, -1):
            add_hose(bm, Vector((s * 1.22, rear_wall - b - 0.02, 0.50)), Vector((s * 1.22, rear_wall - a + 0.02, 0.47)), 0.08)
    if kind == "a":
        build_draft_gear(bm, rear_wall - CAB_CASES[-1][1])
    if kind == "c":  # no case under its cab, only an air tank on either side [PHOTO] car 372, [SCAN] car 349
        for s in (1, -1):
            add_cyl(bm, (s * 1.02, 1.12, 0.49), 0.185, 0.66, "X", DARK, 20)
    middle = sum(trucks) / 2
    add_box(bm, (-0.20, middle - 5.4, 0.26), (0.20, middle + 5.4, top), DARK)  # the dark spine: ducts and pipes
    for x in (-0.55, 0.62):
        add_cyl(bm, (x, middle, 0.44), 0.035, 9.8, "Y", DARK, 8)
    car.add("underfloor", bm, ["underframe", "cast_iron", "steel", "black_trim"], smooth=35)
    grime(car, objs)
    return objs


def build_couplers(car: Car, front_face_y: float, rear_face_y: float) -> None:
    """The couplers, each with its face at the given y [PHOTO] the Millbrae C train, 67894532: a cast frame with round shoulders, a
    bolted pin on one side, a tapered funnel for the other car's pin on the other, two air pipes in a slotted foot, and the
    electric head's box below. Seen from ahead the pin is left of the funnel at both ends, so any two cars mate."""
    half, up, depth, rim = COUPLER_HALF, COUPLER_UP, 0.30, 0.016
    divide = -0.022  # the bar between the pin's side and the funnel
    for name, face, back in (("coupler_front", front_face_y, 1), ("coupler_rear", rear_face_y, -1)):
        def at(u: float, d: float, z: float) -> tuple[float, float, float]:  # u to the right as seen from ahead, d into the car
            return back * u, face + back * d, LEGACY_COUPLER_Z + z

        def box(a: tuple[float, float, float], b: tuple[float, float, float], mat: int) -> None:
            pa, pb = at(*a), at(*b)
            add_box(bm, tuple(map(min, pa, pb)), tuple(map(max, pa, pb)), mat)

        def skin(loops: list, mat: int, toward: tuple[float, float, float] | None = None) -> None:
            """Walls between loops of points; `toward` is a point their faces look at, else they look away from the middle."""
            rows = [[bm.verts.new(at(*p)) for p in line] for line in loops]
            for near, far in zip(rows, rows[1:]):
                for i in range(len(near)):
                    f = bm.faces.new((near[i - 1], near[i], far[i], far[i - 1]))
                    f.material_index = mat
                    f.normal_update()
                    middle = Vector(at(*(toward or (0.0, depth / 2, 0.0))))
                    if (f.normal.dot(middle - f.calc_center_median()) < 0) == (toward is not None):
                        f.normal_flip()

        bm = bmesh.new()
        shoulder = rounded([(-half, -up), (half, -up), (half, up), (-half, up)], 0.030, 3)
        cx, cz = 0.0, 0.0
        def grown(k: float, line: list = shoulder) -> list[tuple[float, float]]:
            return [(cx + (x - cx) * (1 - k / half), cz + (z - cz) * (1 - k / up)) for x, z in line]
        skin([[(x, d, z) for x, z in grown(k)] for d, k in ((0.004, 0.004), (0.010, 0.0), (0.16, 0.0), (depth, 0.030))], 0)  # it narrows toward the shank
        for x0, x1 in ((-half + 0.002, divide), (divide, half - 0.002)):  # the face: two mouths with round corners in one rim
            cell = rounded([(x0 + rim, -up + 0.022), (x1 - rim / 2, -up + 0.022), (x1 - rim / 2, up - rim), (x0 + rim, up - rim)], 0.022, 2)
            edge = [(min(max(x0, x + math.copysign(rim * 1.6, x - (x0 + x1) / 2)), x1), max(-up + (0.010 if abs(x) > half - 0.03 else 0), min(up - (0.010 if abs(x) > half - 0.03 else 0), z + math.copysign(rim * 1.6, z)))) for x, z in cell]
            skin([[(x, 0.004, z) for x, z in edge], [(x, 0.002, z) for x, z in cell]], 0, ((x0 + x1) / 2, -1.0, 0.0))
            if x0 < divide:  # the pin's side: a shallow tray
                foot = [((x0 + x1) / 2 + (x - (x0 + x1) / 2) * 0.86, z * 0.86) for x, z in cell]
                skin([[(x, 0.002, z) for x, z in cell], [(x, 0.13, z) for x, z in foot]], 0, ((x0 + x1) / 2, 0.05, 0.0))
                f = bm.faces.new([bm.verts.new(at(x, 0.13, z)) for x, z in foot])
            else:  # the funnel, down to the hole
                round_at = [math.atan2(z / 0.09, (x - 0.11) / 0.09) for x, z in cell]
                hole = [(0.075 + 0.036 * math.cos(t), 0.036 * math.sin(t)) for t in round_at]
                skin([[(x, 0.002, z) for x, z in cell], [(x, 0.24, z) for x, z in hole]], 0, (0.10, 0.05, 0.0))
                f = bm.faces.new([bm.verts.new(at(x, 0.24, z)) for x, z in hole])
                f.material_index = 1
            f.normal_update()
            if f.normal.y * back > 0:
                f.normal_flip()
        box((-0.05, 0.03, up - 0.002), (0.03, 0.15, up + 0.022), 0)  # the tab on its top
        for x0, x1 in ((-half, -half + 0.035), (half - 0.035, half)):  # its foot: two legs, a bar and the pipes between them
            box((x0, 0.012, -up - 0.070), (x1, 0.24, -up + 0.025), 0)
        box((-half + 0.035, 0.05, -up - 0.030), (half - 0.035, 0.24, -up), 1)
        box((-half + 0.035, 0.020, -up - 0.072), (half - 0.035, 0.22, -up - 0.050), 0)
        turn = Matrix.Rotation(math.pi, 4, "X") if back < 0 else None
        for u, r in ((-0.150, 0.030), (0.150, 0.021)):
            x, y, z = at(u, 0.054, -up - 0.028)
            add_cyl(bm, (x, y, z), r, 0.10, "Y", 0, 14)
            x, y, z = at(u, 0.0035, -up - 0.028)
            add_cyl(bm, (x, y, z), r * 0.62, 0.006, "Y", 1, 12)
        x, y, z = at(PIN_U, 0.10, 0.0)
        add_cyl(bm, (x, y, z), 0.058, 0.07, "Y", 0, 20, 0.050, turn)  # the pin's boss and collar; the pin ahead of the face is build_front_gear's
        x, y, z = at(PIN_U, 0.05, 0.0)
        add_cyl(bm, (x, y, z), 0.036, 0.10, "Y", 3, 16)
        for k in range(4):
            x, y, z = at(PIN_U + 0.045 * math.cos(0.8 + k * math.pi / 2), 0.060, 0.045 * math.sin(0.8 + k * math.pi / 2))
            add_cyl(bm, (x, y, z), 0.008, 0.012, "Y", 3, 6)
        folded = back == 1 and face > 0  # the A car's, folded away under its nose
        top, low = HOOD_Z[1] - LEGACY_COUPLER_Z, HOOD_Z[0] - LEGACY_COUPLER_Z  # the electric head: a sloping pale lid over a rusty box
        w = 0.225
        for line, mat in ((((0.012, low + 0.004), (0.016, low), (0.30, low), (0.30, top - 0.055), (0.012, top - 0.055)), 2), (((0.004, top - 0.055), (0.31, top - 0.055), (0.31, top), (0.06, top), (0.004, top - 0.045)), 0)):
            if not folded:  # [SCAN] nothing hangs that low under an A car's nose
                prism(bm, [(face + back * d, LEGACY_COUPLER_Z + z) for d, z in line], "YZ", -w - 0.004 * (mat == 0), w + 0.004 * (mat == 0), mat)
        if not folded:
            box((0.088, 0.0, low - 0.022), (0.124, 0.010, top - 0.052), 0)  # the strap of its cover
        x, y, z = at(0.0, 0.59, 0.0)
        add_cyl(bm, (x, y, z), 0.08, 0.62, "Y", 1, 12)  # the shank back to the draft gear
        if folded:  # all dark in the photos [PHOTO] 65691481, 67073193
            for part in bm.faces:
                part.material_index = 1
        car.add(name, bm, ["cast_iron", "underframe", "coupler_hood", "chrome"], smooth=35)
