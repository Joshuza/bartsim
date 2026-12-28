"""Shapes for the legacy cars' saloon: the double seat, and the Painter that gives every face its place in this saloon's own
pictures. The tubes, mouldings and straps are the current car's (fotf_saloon_parts.py). Imported by legacy_saloon*.py.
x = the car's left, y = toward the rear, z = up, metres.

THE SEAT [PHOTO] flickr_7435280466 (the new vinyl seats, 2012), commons_110847682 and commons_49273470 (2016 and 2017),
  commons_55080505 (a seat from behind). Two places in one unit that hangs from the wall, with no legs. Sage green vinyl: a
  lighter fleck insert between plain bolsters and under a plain head roll. A cream shell: its side panel at the aisle runs
  down the back and sweeps forward under the cushion. Dark armrests, a dark grab handle on the aisle corner of the back, and
  behind, a bright strip where the vinyl ends over the cream back panel.
  The yellow of the priority seats by the doors: flickr_51443900896 (2021).
"""
from __future__ import annotations

import math

from mathutils import Matrix, Vector

from fotf_saloon_parts import Painter
from legacy_layout import FLOOR_Z
from legacy_saloon_plan import BACK_DEEP, SEAT_AISLE, SEAT_H, SEAT_W, SEAT_WALL, wall

ATLAS = 1536
# sRGB, by eye on the photos above. The film look of the simulator cools and deepens, so they are a little warm.
SWATCHES = {
    "wall": (216, 208, 189), "ceiling": (190, 182, 164), "post": (219, 211, 194), "cove": (216, 208, 189),
    "sage": (120, 126, 122), "yellow": (198, 178, 137), "shell": (219, 210, 193), "shell_dark": (208, 198, 180), "seat_under": (52, 54, 54),
    "arm": (78, 75, 73), "aluminium": (176, 176, 172), "aluminium_dark": (128, 128, 125), "black": (24, 25, 26), "rubber": (44, 44, 46),
    "cast": (198, 197, 191), "sleeve": (168, 82, 40), "lamp_frame": (214, 206, 185), "led": (255, 247, 230), "red": (190, 30, 28),
    "kick": (150, 148, 142), "board": (226, 217, 194), "end_door": (188, 187, 181), "grime": (132, 124, 106), "screw": (120, 118, 112),
    "camera": (222, 219, 208), "slot": (62, 60, 55), "shield": (150, 149, 144), "lens": (18, 19, 22), "cab_wall": (205, 195, 170), "threshold": (176, 176, 172),
}
# Pictures under the two rows of plain colours: (x0, y0, x1, y1) in pixels, top row first.
BOXES = {
    "back_sage": (0, 40, 384, 520), "back_yellow": (392, 40, 776, 520), "cushion_sage": (784, 40, 1168, 424), "cushion_yellow": (1176, 40, 1536, 384),
    "floor": (0, 528, 512, 1040), "floor_aisle": (520, 528, 1032, 1040), "vent": (1040, 528, 1264, 592), "sill": (1040, 600, 1264, 696),
    "kick_plate": (1040, 704, 1168, 832), "panel": (0, 1048, 768, 1384), "grille": (784, 1048, 1272, 1112),
    "marker": (1280, 528, 1536, 1040),
}
# The printed signs have a picture of their own (legacy_saloon_signs.py).
SIGN_SHEET = (2048, 1024)
SIGN_BOXES = {
    "map": (0, 0, 700, 740), "emergency": (708, 0, 1240, 740), "poster_a": (1248, 0, 1628, 500), "poster_b": (1636, 0, 2016, 500),
    "poster_c": (1248, 508, 1628, 1008), "priority": (0, 748, 480, 868), "law": (0, 876, 640, 948), "bike": (488, 748, 700, 872),
    "space": (708, 748, 1240, 868), "rule_smoke": (1784, 508, 1894, 668), "rule_food": (1902, 508, 2012, 668),
    "rule_police": (1902, 676, 2012, 866), "extinguisher": (1636, 696, 1690, 1016), "call": (1698, 696, 1752, 1016), "camera": (1760, 696, 1894, 766),
    "block_door": (708, 876, 1008, 906), "between": (1760, 774, 1860, 874), "release": (1016, 876, 1240, 940), "notice": (1636, 508, 1728, 688), "round": (1760, 882, 1880, 1018),
    "door_hold": (1888, 880, 2048, 976),
}


def curved(points: list, r: float, step: float = 22.0) -> list[tuple[float, float]]:
    """A closed outline, convex or not, with its corners rounded: a point is (a, b) or (a, b, radius of its own). A corner gets a
    straight piece for every `step` degrees it turns, so shallow bends cost little and no facet shows."""
    out, flat = [], [Vector(p[:2]) for p in points]
    for i, b in enumerate(flat):
        a, c, radius = flat[i - 1], flat[(i + 1) % len(flat)], points[i][2] if len(points[i]) > 2 else r
        into, away = b - a, c - b
        if radius <= 0:
            out.append(tuple(b))
            continue
        t = min(radius, 0.45 * into.length, 0.45 * away.length)
        n = max(1, math.ceil(math.degrees(into.angle(away)) / step))
        p0, p1 = b - into.normalized() * t, b + away.normalized() * t
        out += [tuple((1 - k) ** 2 * p0 + 2 * k * (1 - k) * b + k * k * p1) for k in (j / n for j in range(n + 1))]
    return out


class LegacyPainter(Painter):
    def __init__(self) -> None:
        super().__init__(SWATCHES, BOXES, ATLAS)

    def picture(self, face, box: str, corners_uv: list[tuple[float, float]]) -> None:
        own = box in BOXES
        x0, y0, x1, y1 = BOXES[box] if own else SIGN_BOXES[box]
        wide, high = (ATLAS, ATLAS) if own else SIGN_SHEET
        inset = 3 if own else 1
        x0, y0, x1, y1 = x0 + inset, y0 + inset, x1 - inset, y1 - inset
        for loop, (u, v) in zip(face.loops, corners_uv):
            loop[self.uv].uv = ((x0 + u * (x1 - x0)) / wide, 1 - (y1 - v * (y1 - y0)) / high)

    def tube(self, points: list, r: float, mat: int, swatch: str = "threshold", segments: int = 10, closed: bool = False,
             bend: float | None = 0.06, steps: int = 4) -> None:
        super().tube(points, r, mat, swatch, segments, closed, bend, steps)

    def padded(self, outline: list, lo: float, hi: float, mat: int, swatch: str, r: float, crown: float = 0.0,
               toward: tuple[float, float] = (0.0, 1.0), arc: int = 2) -> None:
        """A YZ outline drawn out from x = lo to hi with both ends rounded by r. crown: how far its middle swells out where it looks
        `toward`, as upholstery does. The outline's own corners must be rounder than r (curved())."""
        pts = [Vector(p) for p in outline]
        area = sum(a.x * b.y - b.x * a.y for a, b in zip(pts, pts[1:] + pts[:1]))
        out, look = [], Vector(toward).normalized()
        for i, p in enumerate(pts):
            t = ((p - pts[i - 1]).normalized() + (pts[(i + 1) % len(pts)] - p).normalized()).normalized()
            out.append(Vector((t.y, -t.x)) * (1 if area > 0 else -1))
        ring = lambda x, d, swell=0.0: [(x, *(p - n * (d - swell * max(0.0, n.dot(look))))) for p, n in zip(pts, out)]  # noqa: E731
        turns = [math.pi / 2 * k / arc for k in range(arc + 1)]
        ends = [(r * (1 - math.cos(t)), r * (1 - math.sin(t))) for t in turns]
        middle = [ring(lo + (hi - lo) * u, 0.0, crown * (1 - (2 * u - 1) ** 2)) for u in (0.5,)] if crown else []
        self.loft([ring(lo + x, d) for x, d in ends] + middle + [ring(hi - x, d) for x, d in reversed(ends)], mat, swatch)

    def drape(self, start: set, box: str, facing: Vector, across: tuple[float, float], along: tuple[float, float], axis: int) -> None:
        """Lay a picture over those new faces that look `facing`: u is x between `across`, v the coordinate `axis` between `along`."""
        for f in self.new_faces(start):
            f.normal_update()
            if f.normal.dot(facing) < 0.55:
                continue
            fit = lambda v, a, b: min(1.0, max(0.0, (v - a) / (b - a)))  # noqa: E731
            self.picture(f, box, [(fit(lp.vert.co.x, *across), fit(lp.vert.co[axis], *along)) for lp in f.loops])


# The seat from the side, (y forward of the foot of the back, z over the floor). The line a rider's back lies on is the current
# car's (fotf_saloon_parts.SPINE), so the same sitting people fit both.
CUSHION = curved([(-0.03, 0.345), (0.512, 0.322), (0.520, 0.468), (0.25, SEAT_H - 0.005), (0.02, SEAT_H - 0.010)], 0.062)
BACK = curved([(0.028, SEAT_H - 0.06), (0.040, 0.52), (0.012, 0.70), (-0.036, 0.944), (-0.186, 0.942), (-0.176, 0.74), (-0.145, 0.62), (-0.09, 0.42)], 0.068)
BACK_PANEL = curved([(-0.179, 0.74, 0), (-0.189, 0.74, 0), (-0.158, 0.62), (-0.10, 0.36), (-0.03, 0.30, 0), (-0.02, 0.32, 0), (-0.08, 0.40)], 0.10)
SIDE = curved([(-0.198, 0.946), (-0.040, 0.946), (0.020, 0.655), (0.345, 0.655, 0.02), (0.345, 0.385, 0.05), (0.522, 0.375, 0.022), (0.528, 0.303, 0.022), (0.00, 0.272, 0.09),
               (-0.10, 0.36, 0.05), (-0.165, 0.62, 0.05)], 0.055, 30)
ARM_Z = 0.665


def double_seat(pt: LegacyPainter, colour: str, mat: int, folded: bool = True) -> None:
    """Two places on the car's left, facing +y, the foot of the back at y = 0, the floor at z = 0."""
    for k in range(2):
        a, b = SEAT_WALL - (k + 1) * SEAT_W + 0.001, SEAT_WALL - k * SEAT_W - 0.001
        start = pt.mark()
        pt.padded(CUSHION, a, b, mat, colour, 0.018, 0.007, (0.0, 1.0))
        pt.drape(start, f"cushion_{colour}", Vector((0, 0.35, 1.0)).normalized(), (a, b), (0.0, 0.52), 1)
        start = pt.mark()
        pt.padded(BACK, a, b, mat, colour, 0.018, 0.007, (1.0, 0.0))
        pt.drape(start, f"back_{colour}", Vector((0, -0.7, 0.7)), (a, b), (0.03, 0.94), 2)  # the roll seen from behind: the picture's top fifth
        pt.drape(start, f"back_{colour}", Vector((0, 1.0, 0.25)).normalized(), (a, b), (SEAT_H - 0.02, 0.94), 2)
    a, b = SEAT_AISLE, SEAT_WALL
    pt.moulding(BACK_PANEL, "YZ", a, b, mat, "shell", 0.0)
    pt.moulding([(-0.172, 0.735), (-0.197, 0.735), (-0.200, 0.760), (-0.174, 0.760)], "YZ", a, b, mat, "aluminium", 0.0)
    pt.moulding([(0.08, 0.25), (0.34, 0.25), (0.40, 0.340), (0.02, 0.346)], "YZ", a + 0.10, SEAT_WALL + 0.08, mat, "seat_under", 0.0)  # what it hangs on
    # the aisle side: the cream shell, its darker inset, the armrest
    pt.padded(SIDE, a - 0.036, a - 0.002, mat, "shell", 0.010, arc=1)
    inset = curved([(0.045, 0.635), (0.322, 0.635), (0.322, 0.40), (0.06, 0.365)], 0.018)
    pt.quad([(a - 0.0375, y, z) for y, z in inset], Vector((-5, 0.2, 0.5)), mat, "shell_dark")
    arm = curved([(-0.012, ARM_Z - 0.010), (0.350, ARM_Z - 0.010), (0.362, ARM_Z + 0.032), (-0.026, ARM_Z + 0.032)], 0.018, 30)
    pt.padded(arm, a - 0.047, a + 0.018, mat, "arm", 0.012)
    # at the window the same armrest on a thin dark panel, which stands on the cushion's edge [PHOTO] flickr_7435280466
    pt.padded(arm, SEAT_WALL - 0.020, SEAT_WALL + 0.042, mat, "arm", 0.012)
    pt.moulding([(-0.07, 0.42), (0.335, 0.42), (0.335, ARM_Z), (-0.07, ARM_Z)], "YZ", SEAT_WALL + 0.002, SEAT_WALL + 0.030, mat, "arm", 0.004, 1)
    x = a - 0.018  # the grab handle: a bright foot on the shell, a dark grip along the top of the back
    pt.tube([(x, -0.130, 0.80), (x, -0.130, 0.990), (x + 0.06, -0.130, 1.004)], 0.011, mat, "cast", segments=8, bend=0.05, steps=3)
    pt.tube([(x + 0.035, -0.130, 1.002), (x + 0.235, -0.130, 0.998), (x + 0.265, -0.130, 0.930)], 0.0155, mat, "arm", bend=0.05)


def loop_strap(pt: LegacyPainter, length: float, mat: int) -> None:
    """One black webbing loop hanging from the rail, 34 mm wide: narrow under the rail, round at the foot [PHOTO]
    flickr_51443900896, commons Bart_C1_car_Interior."""
    low = -length
    path = curved([(-0.010, 0.0, 0), (-0.014, 0.30 * low), (-0.048, 0.70 * low), (-0.047, low), (0.047, low), (0.048, 0.70 * low), (0.014, 0.30 * low), (0.010, 0.0, 0)], 0.045, 11.0)  # finer than most: a rider's eye is a hand away from it
    pt.ribbon([(0.0, y, z) for y, z in path], 0.034, 0.0055, mat, "black", (1.0, 0.0, 0.0), bend=None)
    pt.moulding([(-0.019, -0.030), (0.019, -0.030), (0.019, 0.006), (-0.019, 0.006)], "XZ", -0.016, 0.016, mat, "black", 0.005, 2)  # the clamp that closes it


def strap_wrap(pt: LegacyPainter, mat: int) -> None:
    """The webbing round the rail over a loop; the rail runs along y, its middle at z = 0."""
    pt.tube([(0.0, -0.018, 0.0), (0.0, 0.018, 0.0)], 0.0205, mat, "black", segments=16, bend=None)


def turned_to_aisle(pt: LegacyPainter, back_x: float) -> None:
    """Turn a double seat to face the aisle from the car's left, its middle at y = 0, the foot of its back at x = back_x."""
    import bmesh
    middle = (SEAT_WALL + SEAT_AISLE) / 2
    move = Matrix.Translation((back_x, 0.0, 0.0)) @ Matrix.Rotation(math.pi / 2, 4, "Z") @ Matrix.Translation((-middle, 0.0, 0.0))
    bmesh.ops.transform(pt.bm, matrix=Matrix.Diagonal((1.0, -1.0, 1.0, 1.0)) @ move, verts=list(pt.bm.verts))
    bmesh.ops.reverse_faces(pt.bm, faces=list(pt.bm.faces))  # its shell at the +y end, beside the doorway


def follow_wall(pt: LegacyPainter) -> None:
    """What would stick through the wall is pushed back inside."""
    for v in pt.bm.verts:
        v.co.x = min(v.co.x, wall(FLOOR_Z + v.co.z) - 0.003)


assert max(-y for y, _ in SIDE + BACK) <= BACK_DEEP
