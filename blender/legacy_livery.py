"""What lies on the legacy cars' side, as thin shapes with sharp edges: the blue stripes with their ribs, vents, joints, number
plates, the mark, the flag and the wheelchair. They were a picture before, and blurred from the platform.

Imported by build_legacy_car.py. Everything wears one material, livery_detail; its picture is legacy_paint.detail_picture.
[SCAN] is commons_197009881, the line scan of car 1272.
"""
from __future__ import annotations

import math
import re
from collections.abc import Callable

import bmesh
import numpy as np
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

import legacy_layout as L
import legacy_paint as paint
from fotf_paint import MARK, svg_outline
from fotf_parts import Car

SIDES = ((1, "left"), (-1, "right"))
FLAT, RAISED, ON_TOP = 0.0025, 0.0065, 0.0050  # how far things stand off the skin: a stripe or joint, a rib, a sticker over a joint
JOINT_W = 0.005
VENT_HALF = 0.14
EDGE_OF_DOORWAY = L.DOORWAY_HALF + 0.026  # just outside the frame round it
SHEET = 3.1  # [SCAN] the lower sheets' length
PENCIL_Z = 1.80  # [SCAN] a thin pale blue line between the stripes and the windows
HATCH = (0.03, 0.235, 1.005, 1.455)  # [SCAN] a screwed plate behind the A car's nose joint: from the joint, to, bottom, top

Half = Callable[[float, float], float]


class Side:
    """One side of the car: everything is placed by (y, z) and its height off the skin."""

    def __init__(self, bm: bmesh.types.BMesh, side: int) -> None:
        self.bm, self.side = bm, side
        self.uv = bm.loops.layers.uv.verify()
        self.half: Half = lambda y, z: float(L.half_width(z))

    def vert(self, y: float, z: float, lift: float) -> bmesh.types.BMVert:
        return self.bm.verts.new((self.side * (self.half(y, z) + lift), y, z))

    def face(self, verts: list[bmesh.types.BMVert], colour: str, out: Vector | None = None) -> bmesh.types.BMFace:
        f = self.bm.faces.new(verts)
        f.normal_update()
        if f.normal.dot(out or Vector((self.side, 0, 0))) < 0:
            f.normal_flip()
        for loop in f.loops:
            loop[self.uv].uv = paint.swatch_uv(colour)
        return f

    def strip(self, y0: float, y1: float, profile: list[tuple[float, float]], colours: str | list[str], ends: bool = False, cuts: int = 1) -> None:
        """A band along the car; profile: (z, lift) from its foot to its top, colours: one for all, or one for each step of it."""
        rows = [[self.vert(float(y), z, lift) for z, lift in profile] for y in np.linspace(y0, y1, cuts + 1)]
        for p, q in zip(rows, rows[1:]):
            for k in range(len(profile) - 1):
                self.face([p[k], q[k], q[k + 1], p[k + 1]], colours if isinstance(colours, str) else colours[k])
        if ends:
            for row, way in ((rows[0], -1), (rows[-1], 1)):
                self.face([self.bm.verts.new(v.co) for v in row], colours if isinstance(colours, str) else colours[0], Vector((0, way, 0)))

    def sheet(self, y0: float, y1: float, z0: float, z1: float, lift: float, colour: str, cuts: int = 1) -> None:
        """A flat piece that bends where the skin does."""
        zs = [z0, *[z for z in L.SIDE_Z if z0 + 1e-4 < z < z1 - 1e-4], z1]
        self.strip(y0, y1, [(z, lift) for z in zs], colour, cuts=cuts)

    def picture(self, y0: float, y1: float, z0: float, z1: float, name: str) -> None:
        """A sticker with a picture that reads the right way round on either side."""
        a, b, c, d = paint.DETAIL_BOXES[name]
        w, h = paint.DETAIL_W, paint.DETAIL_H
        f = self.face([self.vert(y, z, ON_TOP) for y, z in ((y0, z0), (y1, z0), (y1, z1), (y0, z1))], "blue")
        for loop in f.loops:
            u = (loop.vert.co.y - y0) / (y1 - y0)
            u = u if self.side > 0 else 1 - u
            v = float(loop.vert.co.z > (z0 + z1) / 2)
            loop[self.uv].uv = ((a + 1 + u * (c - a - 2)) / w, 1 - (d - 1 - v * (d - b - 2)) / h)


def without(a: float, b: float, holes: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """What is left of a..b beside the holes."""
    out = []
    for lo, hi in sorted(holes):
        if lo > a + 0.005 and a < b:
            out.append((a, min(lo, b)))
        a = max(a, hi)
    return [*out, (a, b)] if b > a + 0.005 else out


def stripes(s: Side, a: float, b: float, vents: list[float]) -> None:
    """Four blue bands: a blue sheet with three pale ribs on it, that end at the vents' blue louvres [SCAN]."""
    z0, z1 = L.STRIPES_Z
    step = (z1 - z0) / 3.62
    s.sheet(a, b, z0, z1, FLAT, "blue")
    here = [c for c in vents if a < c < b]
    for k in range(3):
        top = z1 - (k + 0.62) * step
        foot = top - 0.38 * step
        for p, q in without(a, b, [(c - VENT_HALF, c + VENT_HALF) for c in here]):
            s.strip(p, q, [(foot, FLAT), (foot + 0.002, RAISED), (top - 0.002, RAISED), (top, FLAT)], ["groove", "rib", "rib"], ends=True)
    for c in here:
        tall = (z1 - z0 - 0.016) / 5
        for k in range(5):
            z = z0 + 0.008 + k * tall
            s.strip(c - VENT_HALF + 0.004, c + VENT_HALF - 0.004, [(z, FLAT), (z + 0.007, RAISED + 0.003), (z + tall - 0.002, FLAT + 0.0018)], ["groove", "blue"], ends=True)


def joints(s: Side, a: float, b: float, windows: list[tuple[float, float, float, float]]) -> None:
    """The dark lines between the side's sheets, from doorway to doorway; the upper two stop at the windows' rubbers."""
    w = JOINT_W / 2
    for z in L.SEAMS_Z:
        holes = []
        if z > 1.9:
            in_corner = min(z - L.WINDOW_Z[0], L.WINDOW_Z[1] - z)  # how far inside the frame's own height the joint runs
            reach = lambda r: r - math.sqrt(max(r * r - (r - in_corner) ** 2, 0.0)) if in_corner < r else 0.0  # noqa: E731
            holes = [(y0 + reach(r0) + 0.001, y1 - reach(r1) - 0.001) for y0, y1, r0, r1 in windows]
        for p, q in without(a, b, holes):
            s.sheet(p, q, z - w, z + w, FLAT, "joint")
    s.sheet(a, b, PENCIL_Z - 0.003, PENCIL_Z + 0.003, FLAT, "pale_blue")


def outline_marks() -> tuple[float, list[tuple[str, list[list[tuple[float, float]]]]]]:
    """The mark's closed lines from train_mark.svg, in widths of the mark from its lower left corner, and its height."""
    svg = MARK.read_text()
    _, _, w, h = (float(n) for n in re.search(r'viewBox="([^"]+)"', svg)[1].split())
    parts = []
    for name, colour in (("blue", "mark_blue"), ("black", "black"), ("word", "black")):
        data = re.search(rf'id="{name}"[^>]* d="([^"]+)"', svg)[1]
        parts.append((colour, [thin([(x / w, (h - y) / w) for x, y in line]) for line in svg_outline(data)]))
    return h / w, parts


def thin(line: list[tuple[float, float]], slack: float = 0.0008) -> list[tuple[float, float]]:
    """Leave out points that lie on the way between their neighbours."""
    out, last = [line[0]], 0
    for i in range(1, len(line)):
        p, r = Vector(out[-1]), Vector(line[(i + 1) % len(line)])
        between = [Vector(q) for q in line[last + 1:i + 1]]
        along = (r - p).normalized() if (r - p).length > 1e-9 else Vector((1, 0))
        if any(abs((q - p).x * along.y - (q - p).y * along.x) > slack or (q - p).dot(along) < 0 for q in between):
            out.append(line[i])
            last = i
    return out if math.dist(out[0], out[-1]) > 1e-6 else out[:-1]


def rings_of(lines: list[list[tuple[float, float]]]) -> list[list[list[tuple[float, float]]]]:
    """Outer lines each with the holes that lie in them."""
    area = lambda line: abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(line, line[1:] + line[:1]))) / 2  # noqa: E731

    def holds(line: list[tuple[float, float]], p: tuple[float, float]) -> bool:
        inside = False
        for (x0, y0), (x1, y1) in zip(line, line[1:] + line[:1]):
            inside ^= (y0 > p[1]) != (y1 > p[1]) and p[0] < x0 + (p[1] - y0) * (x1 - x0) / (y1 - y0)
        return inside
    order = sorted(lines, key=area, reverse=True)
    groups: list[list] = []
    for line in order:
        home = next((g for g in groups if holds(g[0], line[0])), None)
        if home is None:
            groups.append([line])
        else:
            home.append(line)
    return groups


def mark(s: Side, middle: float) -> None:
    """The game's own mark beside a doorway, cut out of flat sheet."""
    _, parts = outline_marks()
    left, foot = middle - s.side * L.LOGO_W / 2, L.LOGO_Z - 0.107
    for k, (colour, lines) in enumerate(parts):
        lift = FLAT + 0.0002 if k == 0 else ON_TOP
        for group in rings_of(lines):
            flat = [[Vector((x, y, 0)) for x, y in line] for line in group]
            points = [p for line in flat for p in line]
            verts = [s.vert(left + s.side * p.x * L.LOGO_W, foot + p.y * L.LOGO_W, lift) for p in points]
            for tri in tessellate_polygon(flat):
                if len(set(tri)) == 3 and Vector(points[tri[1]] - points[tri[0]]).cross(points[tri[2]] - points[tri[0]]).length > 1e-9:
                    s.face([verts[i] for i in tri], colour)


def hatch(s: Side, start: float) -> None:
    y0, y1, z0, z1 = start + HATCH[0], start + HATCH[1], *HATCH[2:]
    w = 0.0035
    for a, b, c, d in ((y0, y1, z0, z0 + w), (y0, y1, z1 - w, z1), (y0, y0 + w, z0 + w, z1 - w), (y1 - w, y1, z0 + w, z1 - w)):
        s.sheet(a, b, c, d, FLAT, "joint")
    for y in (y0 + 0.018, y1 - 0.018):
        for z in np.linspace(z0 + 0.025, z1 - 0.025, 6):
            turns = np.linspace(0, 2 * math.pi, 9)[:-1]
            s.face([s.vert(y + 0.0055 * math.cos(t), float(z) + 0.0055 * math.sin(t), FLAT) for t in turns], "joint")


def seam_gasket(bm: bmesh.types.BMesh, y: float) -> None:
    """The dark joint between the white moulding and the metal side, round the body from sill to sill."""
    uv = bm.loops.layers.uv.verify()
    half = [(float(L.half_width(z)), z) for z in L.SIDE_Z] + list(L.ROOF_LINE)
    line = half + [(-x, z) for x, z in reversed(half[:-1])]
    rows = []
    for dy, lift in ((-0.007, 0.0), (-0.0045, 0.0035), (0.0075, 0.0035), (0.010, 0.0)):
        row = []
        for i, (x, z) in enumerate(line):
            p, q = line[max(i - 1, 0)], line[min(i + 1, len(line) - 1)]
            d = math.dist(p, q)
            row.append(bm.verts.new((x + (q[1] - p[1]) / d * lift, y + dy, z - (q[0] - p[0]) / d * lift)))
        rows.append(row)
    for p, q in zip(rows, rows[1:]):
        for i in range(len(line) - 1):
            f = bm.faces.new((p[i], p[i + 1], q[i + 1], q[i]))
            f.normal_update()
            if f.normal.dot(Vector((f.calc_center_median().x, 0, f.calc_center_median().z - 1.6))) < 0:
                f.normal_flip()
            for loop in f.loops:
                loop[uv].uv = paint.swatch_uv("joint")


def build_side_details(car: Car, kind: str, doors: tuple[float, ...], windows: tuple, start: float, y1: float) -> None:
    """start: where the metal side begins; y1: the rear end wall."""
    alone = 2 if kind == "c" else 0
    big, small = L.WINDOW_R, 0.008
    frames = [(a, b, *((big, big) if i < alone else (big, small) if (i - alone) % 2 == 0 else (small, big))) for i, (a, b) in enumerate(windows)]
    plates = [(y1 - L.NUMBER_PLATE_LEN, y1 - 0.004), *{"a": [], "b": [(start + 0.004, start + L.NUMBER_PLATE_LEN)], "c": [L.C_PLATE]}[kind]]
    vents = [d + k * 1.35 for d in doors for k in (-1, 1)] + [y1 - 0.85, start + 0.95]
    edge = 0.012 if kind != "b" else 0.004  # clear of the joint to the moulding
    ends = [start + edge, *[e for c in doors for e in (c - EDGE_OF_DOORWAY, c + EDGE_OF_DOORWAY)], y1 - 0.004]
    gaps = list(zip(ends[::2], ends[1::2]))
    for side, name in SIDES:
        bm = bmesh.new()
        s = Side(bm, side)
        for a, b in gaps:
            for p, q in without(a, b, plates):
                stripes(s, p, q, vents)
            joints(s, a, b, frames)
        w = JOINT_W / 2
        for a, b in plates:
            s.sheet(a, b, 1.465, 1.68, FLAT + 0.0005, "blue")
        for y in np.arange(start + SHEET, y1 - 0.3, SHEET):  # the short upright joints of the lower sheets
            s.sheet(y - w, y + w, L.SILL_Z + 0.004, 0.68 - w, FLAT, "joint")
        for i, c in enumerate(doors):
            mark(s, c + (-1 if i == 0 else 1) * L.LOGO_FROM_DOOR)
            s.sheet(c - EDGE_OF_DOORWAY, c + EDGE_OF_DOORWAY, 0.68 - w, 0.68 + w, FLAT, "joint")
        door, k = (doors[-1], 1) if side < 0 else (doors[0], -1)  # the doorway on the reader's left: a flag before it, a wheelchair after
        a = door + k * (0.735 + paint.FLAG_SIZE[0] / 2)
        s.picture(a - paint.FLAG_SIZE[0] / 2, a + paint.FLAG_SIZE[0] / 2, 1.90, 1.90 + paint.FLAG_SIZE[1], "flag")
        a = door - k * (0.75 + paint.WHEELCHAIR_SIZE / 2)
        s.picture(a - paint.WHEELCHAIR_SIZE / 2, a + paint.WHEELCHAIR_SIZE / 2, 1.90, 1.90 + paint.WHEELCHAIR_SIZE, "wheelchair")
        if kind == "a":
            hatch(s, start)
            s.half = lambda y, z: float(L.nose_side(y, z))  # the plate on the moulding
            s.sheet(*paint.FRONT_PLATE, 1.465, 1.68, FLAT + 0.0005, "blue", cuts=12)
        car.add(f"side_details_{name}", bm, ["livery_detail"], smooth=30)
    if kind != "b":
        bm = bmesh.new()
        seam_gasket(bm, start)
        car.add("nose_joint", bm, ["livery_detail"], smooth=40)


if __name__ == "__main__":
    assert without(0, 10, [(2, 3), (5, 6)]) == [(0, 2), (3, 5), (6, 10)]
