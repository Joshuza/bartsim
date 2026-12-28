"""Shapes for the Fleet of the Future passenger saloon: swept tubes and straps, bevelled
mouldings, the moulded bucket seat, and the bmesh "Painter" that gives every face a colour
from the saloon's atlas image.

Imported by fotf_saloon.py, which lays the saloon out and explains where each shape comes
from; nothing here runs on its own. Blender frame as for the car: x = the car's left,
y = toward the rear, z = up, metres.
"""
from __future__ import annotations

import math

import bmesh
import numpy as np
from mathutils import Matrix, Vector

from fotf_parts import ROUND, frame, prism, rounded

ATLAS = 1024
CELL = 32  # colour swatches are CELL px squares along the top rows of the atlas
INSET = 4  # px kept clear inside each picture's edge, so tiles meet without a seam

# sRGB swatches, matched by eye to commons_90399746 and commons_67038466 (fotf_saloon.py). The greys are
# warm and the blue is dull because the simulator's film look cools and deepens them. The floor is the
# photos' cool mid grey, darker than the walls: about a third as bright as the brightest tenth of the baked saloon
# (linear light, data/train/signs_1300/floor_pixels.py). The photos measure 0.44 to 0.59, but they are phone shots
# exposed for the bright ceiling, so it is set by eye; (100, 98, 95) gave 0.16 and (140, 132, 123) a beige 0.48.
# Keep the slight warmth: the film look cools and then saturates, so (118, 118, 124) came out lavender, while the
# old floor's tint renders as a neutral, slightly cool grey. In the game that floor still came out
# brighter than the walls beside it (sRGB 195 against 167 from a seat, interior/shots/before/floor_poles.jpg),
# where in the photos it is clearly darker: 67 against 125 in commons_78910750, 96 to 111 against 130 to 150 in
# commons_90399746. Darkened to land near those, set by eye like the rest.
# That went too far: (86, 84, 81) came out at 0.28 of the wall's brightness from a seat, below every photo: 0.54 and
# about 0.74 in the two Commons photos, 0.74 and 0.82 in the Reddit ones (data/reference/reddit/answers/car_interior.md,
# vencsm5s0nof1 and 1nqj1lv1isne1). Times 1.35 gave 0.53 in the game; times 1.5 turned the floor white, and the old
# (123, 121, 118) was brighter than the walls, so it stays below that.
# end_lime: (164, 175, 100) rendered red over green, about (230, 228, 102) from a seat, where the
# photos have green over red, (223, 228, 86) in commons_67038466 and (201, 213, 75) in commons_90399746.
SWATCHES = {
    "wall": (208, 204, 196), "ceiling": (200, 197, 190), "panel": (201, 198, 191), "frame": (190, 187, 181),
    "seat_blue": (72, 103, 114), "seat_lime": (170, 186, 86), "seat_shell": (186, 183, 177), "end_lime": (150, 175, 88),
    "black": (24, 25, 27), "rubber": (34, 35, 37), "door_grey": (201, 198, 191), "window": (28, 34, 40),
    "led": (250, 252, 255), "led_red": (255, 46, 24), "heater": (154, 151, 145), "threshold": (172, 170, 164),
    "poster_red": (196, 40, 44), "poster_white": (236, 236, 232), "poster_blue": (40, 110, 190), "bike_green": (60, 150, 70),
    "floor": (116, 113, 109), "floor_edge": (226, 222, 178), "handle": (166, 163, 157), "screen": (14, 18, 24),
    "surround": (168, 165, 158), "pole_yellow": (236, 178, 40), "seat_blue_seam": (49, 70, 78), "steel_door": (175, 172, 166),
    "kick": (138, 136, 131), "glow_strip": (206, 203, 150),
    # the end door's leaves, its frame and the passage to it: bare stainless, greyer than the walls [PHOTO]
    # commons_90399746, commons_67038466; the cab door keeps steel_door
    "end_steel": (158, 160, 160),
}
# Pictures in the atlas below the swatches: (x0, y0, x1, y1) in atlas pixels, top row first.
BOXES = {
    "map": (0, 128, 512, 416),  # the map screen, drawn by the sim (trainSigns.js)
    "sign": (512, 128, 1024, 189),  # the amber sign, drawn by the sim; less INSET, as long against its height as its card
    "side_sign": (512, 832, 1024, 912),  # the destination in the side windows, drawn by the sim
    "grille": (512, 224, 1024, 288),  # the air diffuser slots along the ceiling
    "floor": (512, 304, 768, 560),  # one square metre of floor
    "wheelchair": (0, 432, 256, 688),  # the floor symbol of the wheelchair space
    "sill": (0, 700, 256, 796),  # a piece of threshold
    "vent": (0, 808, 512, 904),  # one metre of the steel panel at the foot of the walls
}

# The printed signs and posters have a picture of their own, signs.jpg (fotf_saloon_cards.py), about
# 0.4 mm to a pixel: their places in it, as above, and its size.
SIGN_SHEET = (2048, 3072)
SIGN_BOXES = {
    "poster_evacuation": (0, 0, 880, 1126), "poster_loop": (888, 0, 1768, 1126), "intercom": (1776, 0, 2016, 950),
    "door_lean": (1776, 958, 2016, 1098),
    "poster_train": (0, 1134, 660, 1978), "poster_board": (668, 1134, 1328, 1978), "poster_prepared": (1336, 1134, 1996, 1978),
    "priority": (0, 1987, 1150, 2424), "rule_food": (1158, 1987, 1358, 2399), "rule_smoke": (1366, 1987, 1566, 2399),
    "rule_music": (1574, 1987, 1774, 2399), "rule_panhandling": (1782, 1987, 1982, 2399),
    "release": (0, 2432, 240, 3072), "exit": (248, 2432, 370, 2948), "hearing": (378, 2432, 590, 2708),
    "bike": (598, 2432, 1478, 2676), "door_hold": (1486, 2432, 1726, 2572), "no_entry": (1734, 2432, 1974, 2554),
    "equipment": (598, 2684, 1348, 2791), "space": (1356, 2684, 1980, 2864), "security": (598, 2799, 1198, 2949),
    "no_standing": (1206, 2872, 1446, 2994),
}


class Painter:
    """A bmesh with a UV layer; paint() points every face added since `start` at a swatch.
    The swatches, pictures and atlas size default to the saloon's; the cab (fotf_d_cab.py)
    passes its own."""

    def __init__(self, swatches: dict = SWATCHES, boxes: dict = BOXES, atlas: int = ATLAS) -> None:
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.verify()
        self.round = self.bm.faces.layers.int.new(ROUND)  # tube sides, kept smooth across (fotf_parts.shade_smooth)
        self.swatches, self.boxes, self.atlas = swatches, boxes, atlas

    def mark(self) -> set:
        """The faces there are now. new_faces(mark) is what was added since: by identity, not by
        index, as some bmesh operators (triangle_fill) do not append in order."""
        return set(self.bm.faces)

    def new_faces(self, start: set) -> list:
        return [f for f in self.bm.faces if f not in start]

    def paint(self, start: set, swatch: str, mat: int | None = None) -> None:
        r, c = divmod(list(self.swatches).index(swatch), self.atlas // CELL)
        uv = ((c + 0.5) * CELL / self.atlas, 1 - (r + 0.5) * CELL / self.atlas)
        for f in self.new_faces(start):
            if mat is not None:
                f.material_index = mat
            for loop in f.loops:
                loop[self.uv].uv = uv

    def picture(self, face, box: str, corners_uv: list[tuple[float, float]]) -> None:
        """Map the atlas picture `box` onto a face; corners_uv are 0..1 in the picture, per loop."""
        own = box in self.boxes
        x0, y0, x1, y1 = self.boxes[box] if own else SIGN_BOXES[box]
        wide, high = (self.atlas, self.atlas) if own else SIGN_SHEET
        inset = INSET if own else 1  # keep mipmaps off the neighbours; the signs lie 8 px apart
        x0, y0, x1, y1 = x0 + inset, y0 + inset, x1 - inset, y1 - inset
        for loop, (u, v) in zip(face.loops, corners_uv):
            loop[self.uv].uv = ((x0 + u * (x1 - x0)) / wide, 1 - (y1 - v * (y1 - y0)) / high)

    def quad(self, corners: list, facing: Vector, mat: int, swatch: str | None = None, box: str | None = None):
        """A quad facing the point `facing`. With box, the picture is mapped bottom left,
        bottom right, top right, top left onto the corners as given."""
        start = self.mark()
        face = self.bm.faces.new([self.bm.verts.new(c) for c in corners])
        face.material_index = mat
        face.normal_update()
        flip = face.normal.dot(facing - face.calc_center_median()) < 0
        if box is None:
            self.paint(start, swatch)
        else:
            self.picture(face, box, [(0, 0), (1, 0), (1, 1), (0, 1)])
        if flip:
            face.normal_flip()
        return face

    def moulding(self, outline: list, plane: str, lo: float, hi: float, mat: int, swatch: str,
                 bevel: float = 0.01, segments: int = 2, rot: Matrix | None = None) -> None:
        """A prism of `outline` (fotf_parts.prism planes) with its sharp edges rounded off by
        `bevel` metres: a moulded panel rather than a box."""
        start = self.mark()
        prism(self.bm, outline, plane, lo, hi, mat)
        faces = self.new_faces(start)
        edges = {e for f in faces for e in f.edges if e.is_manifold and e.calc_face_angle(0) > math.radians(35)}
        if bevel > 0 and edges:
            bmesh.ops.bevel(self.bm, geom=list(edges), offset=bevel, segments=segments, affect="EDGES",
                            profile=0.5, clamp_overlap=True)
        if rot is not None:
            verts = {v for f in self.new_faces(start) for v in f.verts}
            bmesh.ops.transform(self.bm, matrix=rot, verts=list(verts))
        self.paint(start, swatch, mat)

    def frame(self, outer: list, inner: list, plane: str, lo: float, hi: float, mat: int, swatch: str) -> None:
        """A prism of `outer` with the opening `inner` through it: a door leaf round its window, a rubber round
        its glass. Both outlines need as many points, in the same order (rounded_rect with the same seg)."""
        start = self.mark()
        frame(self.bm, outer, inner, plane, lo, hi, mat)
        self.paint(start, swatch, mat)

    def tube(self, points: list, r: float, mat: int, swatch: str = "threshold", segments: int = 8,
             closed: bool = False, bend: float | None = 0.06, steps: int = 3) -> None:
        """A round tube along a polyline, its corners rounded with radius `bend` (None: a path
        that is already smooth, such as a coil, is followed as it is)."""
        path = [Vector(p) for p in points] if bend is None else smooth_path(points, bend, closed, steps)
        self._sweep(path, [(r * math.cos(a), r * math.sin(a))
                                                         for a in np.linspace(0, 2 * math.pi, segments, endpoint=False)],
                    mat, swatch, closed, round_sides=True)

    def ribbon(self, points: list, width: float, thick: float, mat: int, swatch: str, across: Vector,
               bend: float | None = 0.02) -> None:
        """A flat strap along a closed path lying in a plane; its width runs along `across`,
        the plane's normal."""
        self._sweep([Vector(p) for p in points] if bend is None else smooth_path(points, bend, True), [(-thick / 2, -width / 2), (thick / 2, -width / 2),
                                                      (thick / 2, width / 2), (-thick / 2, width / 2)], mat, swatch, True,
                    Vector(across))

    def loft(self, rings: list, mat: int, swatch: str) -> None:
        """A closed skin through `rings`, each a closed loop with the same number of points."""
        start = self.mark()
        loops = [[self.bm.verts.new(p) for p in ring] for ring in rings]
        n = len(loops[0])
        for a, b in zip(loops[:-1], loops[1:]):
            for k in range(n):
                self.bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
        for ring in (loops[0], loops[-1]):
            self.bm.faces.new(ring)
        bmesh.ops.recalc_face_normals(self.bm, faces=self.new_faces(start))
        self.paint(start, swatch, mat)

    def _sweep(self, path: list[Vector], section: list[tuple[float, float]], mat: int, swatch: str, closed: bool,
               across: Vector | None = None, round_sides: bool = False) -> None:
        start = self.mark()
        rings = []
        normal = None
        for i, p in enumerate(path):
            a, b = path[max(i - 1, 0)], path[min(i + 1, len(path) - 1)]
            if closed:
                a, b = path[i - 1], path[(i + 1) % len(path)]
            t = (b - a).normalized()
            if across is not None:  # a flat path: the section's second axis stays on `across`
                normal = across.cross(t).normalized()
            elif normal is None:  # any vector across the first tangent, then carried along (no twist)
                normal = t.orthogonal().normalized()
            normal = (normal - t * normal.dot(t)).normalized()
            side = t.cross(normal)
            rings.append([self.bm.verts.new(p + normal * u + side * v) for u, v in section])
        n = len(section)
        spans = range(len(rings)) if closed else range(len(rings) - 1)
        for i in spans:
            ra, rb = rings[i], rings[(i + 1) % len(rings)]
            for k in range(n):
                face = self.bm.faces.new((ra[k], ra[(k + 1) % n], rb[(k + 1) % n], rb[k]))
                face.material_index = mat
                face[self.round] = int(round_sides)
        if not closed:
            for ring in (rings[0], rings[-1]):
                self.bm.faces.new(ring).material_index = mat
        bmesh.ops.recalc_face_normals(self.bm, faces=self.new_faces(start))
        self.paint(start, swatch, mat)


def round_sides(r: float, off: float = 0.00008) -> int:
    """How many sides a circle of radius r needs to stay within `off` metres of the true one. The cabs' default is about half a
    pixel at 1440p for something 0.6 m from the operator's eye at the closest zoom."""
    return min(64, max(12, math.ceil(math.pi / math.acos(1 - off / r))))


def smooth_path(points: list, bend: float, closed: bool, steps: int = 3) -> list[Vector]:
    """A polyline with each inner corner replaced by an arc-like curve of radius about `bend`, in `steps` pieces."""
    pts = [Vector(p) for p in points]
    out = []
    for i in range(len(pts)):
        p = pts[i]
        if not closed and i in (0, len(pts) - 1):
            out.append(p)
            continue
        a, c = pts[i - 1], pts[(i + 1) % len(pts)]
        t = min(bend, 0.45 * (a - p).length, 0.45 * (c - p).length)
        p0, p1 = p + (a - p).normalized() * t, p + (c - p).normalized() * t
        out += [(1 - k) ** 2 * p0 + 2 * k * (1 - k) * p + k * k * p1 for k in (i / steps for i in range(steps + 1))]
    return out


def rounded_rect(x0: float, x1: float, z0: float, z1: float, r: float, seg: int = 3) -> list[tuple[float, float]]:
    return rounded([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], r, seg)


# ---------------------------------------------------------------- the seat

SEAT_W = 0.46  # [PHOTO] two seats fill about 0.95 m between the wall and the aisle
SEAT_H = 0.46  # top of the cushion above the floor
# The seat from the side, (y forward, z up), from the cushion's front lip to the top of the back:
# the line the pad lies on. [PHOTO] commons_67038466: one pad, a crease where the seat meets the
# back, a back that leans and curves a little; the half widths follow the same photo.
SPINE = [(0.470, 0.418), (0.468, 0.440), (0.440, 0.458), (0.330, 0.456), (0.190, 0.446), (0.085, 0.448), (0.040, 0.474), (0.014, 0.540),
         (-0.012, 0.680), (-0.040, 0.820), (-0.076, 0.960), (-0.102, 1.040), (-0.108, 1.056)]
HALF = [0.180, 0.192, 0.200, 0.204, 0.204, 0.202, 0.200, 0.200, 0.203, 0.202, 0.194, 0.180, 0.164]
PAD = [0.004, 0.020, 0.034, 0.034, 0.030, 0.022, 0.020, 0.028, 0.036, 0.032, 0.032, 0.022, 0.004]  # its thickness


SHELL_STATIONS = (0, 1, 2, 5, 6, 8, 10, 11, 12)  # enough for the shell; 5 and 6 keep it under the pad's crease


def seat_rings(xc: float, section, stations=range(len(SPINE))) -> list[list[Vector]]:
    """A ring of points round the seat at the given stations of SPINE; section(half, thick) gives the
    ring as (across, off the line toward the sitter)."""
    rings = []
    for i in stations:
        (ya, za), (yb, zb) = SPINE[max(i - 1, 0)], SPINE[min(i + 1, len(SPINE) - 1)]
        length = math.hypot(yb - ya, zb - za)
        ny, nz = (zb - za) / length, (ya - yb) / length  # square to the line, toward the sitter
        y, z = SPINE[i]
        rings.append([Vector((xc + u, y + ny * n, z + nz * n)) for u, n in section(HALF[i], PAD[i])])
    return rings


def seat(pt: Painter, xc: float, colour: str, mat: int) -> None:
    """One moulded seat centred at x = xc, facing +y, its back at y = 0, floor at z = 0.
    [PHOTO] commons_67038466 and commons_90399746: one pad over seat and back in a grey shell
    whose rim stands round it, and a handle in a loop over the top."""
    pt.loft(seat_rings(xc, lambda h, t: [(-h, 0.0), (-h * 0.97, t * 0.7), (-h * 0.86, t), (-h * 0.45, t * 0.8), (h * 0.45, t * 0.8),
                                         (h * 0.86, t), (h * 0.97, t * 0.7), (h, 0.0)]), mat, colour)
    pt.loft(seat_rings(xc, lambda h, t: [(-h - 0.024, -0.016), (-h - 0.022, 0.014), (-h - 0.004, 0.014), (-h * 0.9, 0.001), (h * 0.9, 0.001),
                                         (h + 0.004, 0.014), (h + 0.022, 0.014), (h + 0.024, -0.016), (h * 0.85, -0.034),
                                         (-h * 0.85, -0.034)], SHELL_STATIONS), mat, "seat_shell")
    top_y, top_z = SPINE[-1]
    pt.tube([(xc - 0.186, top_y + 0.022, top_z - 0.075), (xc - 0.172, top_y - 0.004, top_z + 0.048),
             (xc + 0.172, top_y - 0.004, top_z + 0.048), (xc + 0.186, top_y + 0.022, top_z - 0.075)], 0.017, mat, "handle",
            segments=6, bend=0.07)
    (ya, za), (yb, zb) = (-0.026, 0.906), (-0.0285, 0.914)  # the stitched line across the upper back
    pt.quad([(xc - 0.09, ya, za), (xc + 0.09, ya, za), (xc + 0.09, yb, zb), (xc - 0.09, yb, zb)], Vector((xc, 2.0, 1.2)), mat,
            colour + "_seam" if colour == "seat_blue" else "seat_shell")


def seat_pair(pt: Painter, colour: str, wall_x: float, mat: int) -> None:
    """Two seats side by side on the car's left (+x) against the wall at wall_x, facing +y,
    backs at y = 0, floor at z = 0, on the grey cantilever bracket BART uses (no legs:
    commons_90399746 shows the floor clear under the seats)."""
    outer = wall_x - 0.05
    for xc in (outer - SEAT_W / 2, outer - SEAT_W * 1.5 - 0.01):
        seat(pt, xc, colour, mat)
    inner = outer - 2 * SEAT_W - 0.01
    # the bracket: a tapered arm under the pan from the wall, and its brace down to the wall
    pt.moulding([(inner + 0.05, SEAT_H - 0.12), (wall_x, SEAT_H - 0.12), (wall_x, SEAT_H - 0.075),
                 (inner + 0.05, SEAT_H - 0.075)], "XZ", 0.16, 0.30, mat, "seat_shell", 0.01)
    # (its foot 3 cm in from wall_x: the car side curves in below the seat)
    # [PHOTO] commons_117345939: the brace is an arch, open under the seat
    pt.moulding([(wall_x - 0.60, SEAT_H - 0.115), (wall_x - 0.60, SEAT_H - 0.14), (wall_x - 0.36, SEAT_H - 0.165), (wall_x - 0.20, SEAT_H - 0.23),
                 (wall_x - 0.11, SEAT_H - 0.33), (wall_x - 0.10, 0.06), (wall_x - 0.03, 0.06), (wall_x, SEAT_H - 0.115)], "XZ", 0.205, 0.255,
                mat, "handle", 0.0)


def strap(pt: Painter, mat: int) -> None:
    """One hanging strap: flat black webbing from the rail, its two sides together near the top
    and open in a long loop below [PHOTO] commons_90399746."""
    side = [(0.010, 0.0), (0.011, -0.10), (0.030, -0.20), (0.046, -0.28), (0.042, -0.325), (0.018, -0.35)]
    path = [(0.0, -y, z) for y, z in side] + [(0.0, y, z) for y, z in reversed(side)]
    pt.ribbon(path, 0.020, 0.0035, mat, "black", (1.0, 0.0, 0.0), bend=None)  # about 170 in a car: keep them cheap
