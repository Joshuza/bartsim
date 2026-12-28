"""The small parts on a Fleet of the Future car's side that a rider sees from a metre away: the bike and
wheelchair stickers on the door leaves, and between each two doors the wide grille, the key switch plate beside it
and the tall vent low under the second window. They were paint in the livery picture at 200 pixels a metre, which
shows square pixels and rough shapes up close. Here the plates stand off the side as pressed steel with a sunk
opening (the vent with its upright ribs), the stickers lie 3 mm off the leaf, and all of them take their faces from
one sharp picture, side_detail.jpg, at 1200 pixels a metre: about as fine as a 1440p screen shows a side 1 m away.

Places and sizes are fotf_paint's (grille_places, sticker_places). The shapes are read off [PHOTO] commons_187944673
(Lake Merritt, January 2026): the grille's pressed frame with
eight bolts round a perforated sheet with cut corners, the vent's frame with ten bolts round a dark opening of
upright ribs, the key switch plate with four screws and the lock in it, and the green sticker with a white bicycle
and "Bike Area" inside a thin light rim. The wheelchair sticker is BART's own symbol from the station signs
(sign_symbols._wheelchair), turned to face right, white on blue. No photo found shows whether the real one has
words under it, so it has none.

  build_side_plates(car, doors, frames, livery_span)    the plates, one mesh for both sides
  leaf_sticker, add_sticker, sticker_uvs                a sticker on a door leaf (fotf_door_leaves.build_leaf)
  side_detail_pictures(tex_dir)                         the picture and its surface picture, for make_materials
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from fotf_layout import DOOR_PROUD, SIDE_Z, half_width
from fotf_paint import (METAL_SURFACE, PAINT_SURFACE, STEEL, STICKER, STICKER_Z, Inside, Sheet, box, ellipse, grille_places,
                        path, polygon, rgb, sticker_places, word)

PX_PER_M = 1200
ATLAS = 1024  # side_detail.jpg is this many pixels a side; side_detail_surface.png a quarter of that


@dataclass(frozen=True)
class Item:
    """Where a part's picture lies in side_detail.jpg (left and top pixel) and how big the part is (metres)."""
    col: int
    row: int
    w: float
    h: float


ITEMS = {
    "grille": Item(0, 0, 0.48, 0.34),
    "vent": Item(0, 416, 0.375, 0.50),
    "key": Item(584, 0, 0.10, 0.11),
    "bike": Item(712, 0, STICKER, STICKER),
    "wheelchair": Item(712, 176, STICKER, STICKER),
}


@dataclass(frozen=True)
class Plate:
    """A pressed plate: its corner radius, its opening (insets from the left, right, foot and top, then the opening's
    corner and whether that corner is cut straight), and its bolts as (along, up) from the lower left corner."""
    r: float
    opening: tuple[float, float, float, float] | None
    opening_r: float
    cut: bool
    bolts: tuple[tuple[float, float], ...]


def _pairs(w: float, rows: list[tuple[float, float]]) -> tuple[tuple[float, float], ...]:
    """Bolts in mirrored pairs: (inset from the left and right edge, height)."""
    return tuple(p for inset, v in rows for p in ((inset, v), (w - inset, v)))


PLATES = {
    "grille": Plate(0.035, (0.056, 0.056, 0.058, 0.058), 0.016, True,
                    _pairs(0.48, [(0.075, 0.312), (0.026, 0.265), (0.026, 0.075), (0.070, 0.030)])),
    "vent": Plate(0.047, (0.082, 0.082, 0.079, 0.098), 0.006, False,
                  _pairs(0.375, [(0.085, 0.470), (0.026, 0.414), (0.035, 0.237), (0.050, 0.074), (0.120, 0.025)])),
    "key": Plate(0.012, None, 0.0, False, _pairs(0.10, [(0.013, 0.097), (0.013, 0.013)])),
}
KEY_AT, KEY_R = (0.048, 0.057), 0.010  # the lock, from the key plate's lower left
DIAL = (0.017, 0.023, 7)  # the marks round the lock's top on the photo: from and to this far out from its middle, and how many
SEAM_W, SINK = 0.0025, 0.001  # the dark line where a plate meets the skin, as wide as this; its skirt starts this far in the skin
PROUD, FOOT, RIM = 0.012, 0.0015, 0.006  # a plate's face off the skin, its edge off it, how far in its face starts
KEY_PROUD = 0.003  # the key plate is flat stock
RECESS = 0.003  # the floor of an opening: still in front of the skin, so the skin cannot hide it
WALL_UV = 0.004  # an opening's walls take this much of the dark picture inside its edge
# A sticker lies on the leaf's own face, this far off it, and the game draws it toward the eye (sim/src/carBatch.js
# ON_THE_BODY). 3 mm off, it widened the doors' outline by 4 mm and a car came within 4.8 cm of Balboa Park.
FILM = 0.0005
STICKER_GRID = (2, 5)  # points along and up a sticker: the leaf's face is flat along the car and bends upward
RIB_PITCH, RIB_HIGH = 0.0095, 0.004  # the vent's upright ribs: one every 9.5 mm, standing this high off its floor
SEGMENTS = 6  # points on a quarter of a rounded corner
BEND_TOL = 0.0008  # a flat face may lie this far off the curved side

PLATE_STEEL, PLATE_RIM = rgb(204, 201, 196), rgb(168, 165, 160)  # pressed and lit; its sloping edge, darker
SEAM = rgb(52, 50, 47)  # the dark line round every plate on the photos, where its edge meets the skin
BOLT, BOLT_HEAD = rgb(112, 110, 106), rgb(226, 224, 219)
MESH_SHEET, HOLE = rgb(150, 148, 144), rgb(22, 22, 24)
VENT_DARK, RIB = rgb(26, 24, 22), rgb(64, 61, 57)
LOCK, LOCK_FACE = rgb(60, 58, 55), rgb(186, 184, 178)
# The bike sticker's green off the photo, its warm station light taken out against the steel beside it.
BIKE_GREEN, WHEELCHAIR_BLUE = rgb(88, 116, 30), rgb(24, 72, 176)  # the blue is sign_symbols.BLUE
INK, RIM_LIGHT = rgb(240, 244, 242), rgb(214, 218, 206)
HOLE_PITCH, HOLE_R = 0.0065, 0.0024  # the perforated sheet: holes in staggered rows


# ---------------------------------------------------------------- outlines, shared by the pictures and the plates

def outline(u0: float, u1: float, v0: float, v1: float, r: float, cut: bool = False, ups: tuple[float, ...] = ()) -> list[tuple[float, float]]:
    """A rectangle with rounded (or cut) corners as SEGMENTS + 1 points a corner, anticlockwise from the lower right,
    with more points at the heights `ups` up its right side and down its left. Point k and point n - 1 - k are level."""
    points = []
    for cu, cv, start in ((u1 - r, v0 + r, -90), (u1 - r, v1 - r, 0), (u0 + r, v1 - r, 90), (u0 + r, v0 + r, 180)):
        if start in (0, 180):  # the straight upright side before this corner
            u, lo, hi = (u1, v0 + r, v1 - r) if start == 0 else (u0, v1 - r, v0 + r)
            points += [(u, v) for v in sorted(ups, reverse=hi < lo) if min(lo, hi) < v < max(lo, hi)]
        a, b = math.radians(start), math.radians(start + 90)
        for k in range(SEGMENTS + 1):
            t = k / SEGMENTS
            if cut:  # along the straight line between the corner's two ends
                points.append((cu + r * ((1 - t) * math.cos(a) + t * math.cos(b)), cv + r * ((1 - t) * math.sin(a) + t * math.sin(b))))
            else:
                points.append((cu + r * math.cos(a + t * (b - a)), cv + r * math.sin(a + t * (b - a))))
    return points


def bends(z0: float, v0: float, v1: float) -> list[float]:
    """Heights between v0 and v1 (up from z0) where a face must bend to stay on the side: of the side profile's knots,
    only those a straight face would pass more than BEND_TOL behind or in front of."""
    knots = [z - z0 for z in SIDE_Z if v0 < z - z0 < v1]
    out, start, points = [], v0, knots + [v1]
    for i, end in enumerate(points):
        if i + 1 < len(points):
            nxt = points[i + 1]
            chord = lambda v: half_width(z0 + start) + (half_width(z0 + nxt) - half_width(z0 + start)) * (v - start) / (nxt - start)
            if all(abs(chord(k) - half_width(z0 + k)) < BEND_TOL for k in knots if start < k < nxt):
                continue  # a face from start to the next point still lies on the side
        if end != v1:
            out.append(end)
            start = end
    return out


def plate_rings(item: str, z0: float = 0.0) -> dict[str, list[tuple[float, float]]]:
    """The outlines of a plate in its own frame: its edge, where its face starts, and its opening. The plate's foot is
    at height z0: the side is straight between the heights SIDE_Z, so its uprights get points only there."""
    it, p, d = ITEMS[item], PLATES[item], WALL_UV
    inset = 0.0015 if item == "key" else RIM
    shapes = {"edge": (0, it.w, 0, it.h, p.r, False),
              "face": (inset, it.w - inset, inset, it.h - inset, max(p.r - inset, 0.002), False)}
    if p.opening:
        left, right, foot, top = p.opening
        shapes["opening"] = (left, it.w - right, foot, it.h - top, p.opening_r, p.cut)
        shapes["wall_uv"] = (left + d, it.w - right - d, foot + d, it.h - top - d, max(p.opening_r - d, 0.001), p.cut)
    # rings are joined point for point, so a height goes in only where every ring's upright side reaches it
    shapes["seam_uv"] = (SEAM_W / 2, it.w - SEAM_W / 2, SEAM_W / 2, it.h - SEAM_W / 2, max(p.r - SEAM_W / 2, 0.001), False)
    low, high = max(v0 + r for _, _, v0, _, r, _ in shapes.values()), min(v1 - r for _, _, _, v1, r, _ in shapes.values())
    ups = tuple(bends(z0, low, high))
    return {name: outline(*shape, ups=ups) for name, shape in shapes.items()}


# ---------------------------------------------------------------- the pictures

def _holes(u0: float, v0: float) -> Inside:
    """The perforated sheet's holes, in staggered rows."""
    row_step = HOLE_PITCH * math.sqrt(3) / 2

    def test(x, z):
        row = np.round((z - v0) / row_step)
        shift = (row % 2) * 0.5
        xc = u0 + (np.round((x - u0) / HOLE_PITCH - shift) + shift) * HOLE_PITCH
        return np.hypot(x - xc, z - (v0 + row * row_step)) <= HOLE_R
    return test


def _ribs(u0: float) -> Inside:
    """The lit crest of each of the vent's ribs."""
    return lambda x, z: np.abs(((x - u0) / RIB_PITCH) % 1 - 0.5) < 0.12


def plate_picture(item: str) -> np.ndarray:
    it, p, rings = ITEMS[item], PLATES[item], plate_rings(item)
    sheet = Sheet(0, it.w, 0, it.h, PX_PER_M)
    sheet.fill(polygon(rings["edge"]), SEAM)
    sheet.fill(polygon(outline(SEAM_W, it.w - SEAM_W, SEAM_W, it.h - SEAM_W, max(p.r - SEAM_W, 0.001))), PLATE_RIM)
    sheet.fill(polygon(rings["face"]), PLATE_STEEL)
    if p.opening:
        left, _, foot, _ = p.opening
        inside = polygon(rings["wall_uv"])
        sheet.fill(polygon(rings["opening"]), HOLE if item == "grille" else VENT_DARK)
        if item == "grille":
            holes = _holes(left, foot)
            sheet.fill(inside, MESH_SHEET)
            sheet.fill(lambda x, z: inside(x, z) & holes(x, z), HOLE)
        else:
            ribs = _ribs(left)
            sheet.fill(lambda x, z: inside(x, z) & ribs(x, z), RIB)
    if item == "key":
        sheet.fill(ellipse(*KEY_AT, KEY_R + 0.003), LOCK)
        sheet.fill(ellipse(*KEY_AT, KEY_R - 0.001), LOCK_FACE)
        sheet.fill(box(KEY_AT[0] - 0.0012, KEY_AT[0] + 0.0012, KEY_AT[1] - 0.005, KEY_AT[1] + 0.005), LOCK)  # the key slot
        r0, r1, n = DIAL
        for k in range(n):  # the dial's marks over the lock, from lower left to lower right
            a = math.radians(160 - 140 * k / (n - 1))
            c, s = math.cos(a), math.sin(a)
            sheet.fill(path([(KEY_AT[0] + r0 * c, KEY_AT[1] + r0 * s), (KEY_AT[0] + r1 * c, KEY_AT[1] + r1 * s)], 0.0012), LOCK)
    for u, v in p.bolts:
        sheet.fill(ellipse(u, v, 0.0048), BOLT)
        sheet.fill(ellipse(u - 0.0008, v + 0.0008, 0.0026), BOLT_HEAD)
    return sheet.img


def _bike(s: float) -> list[Inside]:
    """The white bicycle in a square of side s, after the sticker on the photo: thick wheels with hubs, the frame,
    the saddle and the handlebar as short bars, and the words under it."""
    def ring(c):
        return lambda x, z: (np.hypot(x - c * s, z - 0.4625 * s) <= 0.182 * s) & (np.hypot(x - c * s, z - 0.4625 * s) >= 0.132 * s)
    frame = ([(0.225, 0.4625), (0.475, 0.4625), (0.33, 0.68), (0.225, 0.4625)], [(0.33, 0.68), (0.69, 0.68), (0.475, 0.4625)],
             [(0.69, 0.68), (0.775, 0.4625)], [(0.325, 0.66), (0.32, 0.79)], [(0.245, 0.79), (0.40, 0.79)],
             [(0.69, 0.68), (0.70, 0.79)], [(0.625, 0.79), (0.79, 0.79)])
    words, _ = word("Bike Area", 0.23 * s, 0.0625 * s, 0.08 * s, width=0.54 * s, bold=0.03)
    return ([ring(c) for c in (0.225, 0.775)] + [ellipse(c * s, 0.4625 * s, 0.045 * s) for c in (0.225, 0.775)]
            + [path([(u * s, v * s) for u, v in line], 0.048 * s) for line in frame] + [words])


def _wheelchair(s: float) -> list[Inside]:
    """sign_symbols._wheelchair in a square of side s, mirrored to face right (that file's points run down from the top)."""
    def at(u, v):
        return (1 - u) * s, (1 - v) * s

    def wheel(x, z):  # that file's arc from -48 to 160 degrees, its angles turning clockwise with y down
        du, dv = (1 - x / s) - 0.57, (1 - z / s) - 0.65
        r, turn = np.hypot(du, dv), np.degrees(np.arctan2(dv, du))
        return (r <= 0.26) & (r >= 0.208) & (turn >= -48) & (turn <= 160)
    return [ellipse(*at(0.61, 0.16), 0.082 * s), path([at(0.595, 0.31), at(0.60, 0.54)], 0.125 * s),
            path([at(0.57, 0.41), at(0.37, 0.43)], 0.055 * s), path([at(0.60, 0.56), at(0.39, 0.57), at(0.23, 0.82)], 0.085 * s), wheel]


def sticker_picture(item: str) -> np.ndarray:
    s = STICKER
    sheet = Sheet(0, s, 0, s, PX_PER_M)
    sheet.fill(box(0, s, 0, s, 0.010), RIM_LIGHT)
    sheet.fill(box(0.0025, s - 0.0025, 0.0025, s - 0.0025, 0.008), BIKE_GREEN if item == "bike" else WHEELCHAIR_BLUE)
    for mark in (_bike if item == "bike" else _wheelchair)(s):
        sheet.fill(mark, INK)
    return sheet.img


def side_detail_pictures(tex_dir: Path) -> dict:
    """side_detail.jpg and side_detail_surface.png (green: how rough, blue: how metallic; stickers are film, plates steel)."""
    from fotf_parts import write_image
    atlas = np.ones((ATLAS, ATLAS, 3)) * STEEL
    surface = np.ones((ATLAS // 4, ATLAS // 4, 3)) * METAL_SURFACE
    for name, it in ITEMS.items():
        sticker = name in ("bike", "wheelchair")
        img = sticker_picture(name) if sticker else plate_picture(name)
        h, w = img.shape[:2]
        atlas[it.row:it.row + h, it.col:it.col + w] = img
        if sticker:
            surface[it.row // 4:(it.row + h) // 4, it.col // 4:(it.col + w) // 4] = PAINT_SURFACE
    return {"side_detail": write_image(atlas, tex_dir / "side_detail.jpg", quality=90),
            "side_detail_surface": write_image(surface, tex_dir / "side_detail_surface.png")}


def atlas_uv(item: str, u: float, v: float) -> tuple[float, float]:
    """A point of a part's picture (metres from its lower left) as a uv of side_detail.jpg."""
    it = ITEMS[item]
    return (it.col + u * PX_PER_M) / ATLAS, 1 - (it.row + (it.h - v) * PX_PER_M) / ATLAS


# ---------------------------------------------------------------- the plates

class _Plate:
    """The faces of one plate on one side. (s, v): along the car from the plate's front edge, and up from its foot."""

    def __init__(self, bm: bmesh.types.BMesh, uv, item: str, side: int, y0: float, z0: float) -> None:
        self.bm, self.uv, self.item, self.side, self.y0, self.z0 = bm, uv, item, side, y0, z0
        self.w = ITEMS[item].w

    def vert(self, s: float, v: float, lift: float) -> bmesh.types.BMVert:
        z = self.z0 + v
        return self.bm.verts.new((self.side * (half_width(z) + lift), self.y0 + s, z))

    def face(self, verts: list, uvs: list[tuple[float, float]], toward: tuple[float, float, float]) -> None:
        f = self.bm.faces.new(verts)
        for loop, (s, v) in zip(f.loops, uvs):
            loop[self.uv].uv = atlas_uv(self.item, s if self.side > 0 else self.w - s, v)  # reads the right way from outside
        f.normal_update()
        if f.normal.dot(toward) < 0:
            f.normal_flip()

    def band(self, a: list[tuple[float, float]], lift_a: float, b: list[tuple[float, float]], lift_b: float,
             outward: bool, uv_b: list[tuple[float, float]] | None = None) -> None:
        """Quads between two outlines with as many points, facing away from the first one's middle (or toward it)."""
        ra = [self.vert(s, v, lift_a) for s, v in a]
        rb = [self.vert(s, v, lift_b) for s, v in b]
        cs, cv = np.mean(a, axis=0)
        way = 1 if outward else -1
        for i in range(len(a)):
            j = (i + 1) % len(a)
            ms, mv = (a[i][0] + a[j][0]) / 2 - cs, (a[i][1] + a[j][1]) / 2 - cv
            self.face([ra[i], ra[j], rb[j], rb[i]], [a[i], a[j], (uv_b or b)[j], (uv_b or b)[i]], (self.side * 0.3, way * ms, way * mv))

    def flat(self, ring: list[tuple[float, float]], lift: float) -> None:
        """A face inside an outline from outline(), in level strips, so it bends up the side with the skin."""
        verts = [self.vert(s, v, lift) for s, v in ring]
        n = len(ring)
        for k in range(n // 2 - 1):
            quad = [k, k + 1, n - 2 - k, n - 1 - k]
            self.face([verts[i] for i in quad], [ring[i] for i in quad], (self.side, 0, 0))

    def ribs(self, opening: list[tuple[float, float]]) -> None:
        """The vent's upright ribs on the floor of its opening, clear of its corners."""
        ss, vs = [s for s, _ in opening], [v for _, v in opening]
        s0, s1, v0, v1 = min(ss), max(ss), min(vs) + 0.004, max(vs) - 0.004
        n = int((s1 - s0) / RIB_PITCH)
        first = s0 + (s1 - s0 - n * RIB_PITCH) / 2
        levels = [v0, *bends(self.z0, v0, v1), v1]
        for i in range(n):
            a = first + i * RIB_PITCH
            for p, q, lp, lq in ((a, a + RIB_PITCH / 2, RECESS, RECESS + RIB_HIGH), (a + RIB_PITCH / 2, a + RIB_PITCH, RECESS + RIB_HIGH, RECESS)):
                lower = [self.vert(p, levels[0], lp), self.vert(q, levels[0], lq)]
                for va, vb in zip(levels[:-1], levels[1:]):
                    upper = [self.vert(p, vb, lp), self.vert(q, vb, lq)]
                    self.face([lower[0], lower[1], upper[1], upper[0]], [(p, va), (q, va), (q, vb), (p, vb)], (self.side, 0, 0))
                    lower = upper

    def lock(self) -> None:
        """The key switch's lock: a short round boss on the plate."""
        n, (cs, cv) = 10, KEY_AT
        turns = [-math.pi / 2 + 2 * math.pi * (k + 0.5) / n for k in range(n)]  # mirrored about the upright, as flat() wants
        ring = [(cs + KEY_R * math.cos(a), cv + KEY_R * math.sin(a)) for a in turns]
        self.band(ring, KEY_PROUD, ring, KEY_PROUD + 0.006, True)
        self.flat(ring, KEY_PROUD + 0.006)


def build_side_plates(car, doors: tuple[float, ...], frames: list[tuple[float, float]], livery_span: tuple[float, float]) -> None:
    """Every grille, key switch plate and vent on both sides, as one mesh. doors and frames are measured from the
    body's front end, as fotf_paint has them; livery_span is (the body's front end, its length)."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()
    for side in (1, -1):
        for item, at, z0 in grille_places(doors, frames):
            plate, rings = _Plate(bm, uv, item, side, livery_span[0] + at, z0), plate_rings(item, z0)
            top = KEY_PROUD if item == "key" else PROUD
            plate.band(rings["edge"], -SINK, rings["edge"], FOOT, True, rings["seam_uv"])  # the skirt under the edge, in the dark line
            plate.band(rings["edge"], FOOT, rings["face"], top, True)
            if "opening" not in rings:
                plate.flat(rings["face"], top)
                plate.lock()
                continue
            plate.band(rings["face"], top, rings["opening"], top, True)  # the face: a flat ring round the opening
            plate.band(rings["opening"], top, rings["opening"], RECESS, False, rings["wall_uv"])
            plate.flat(rings["opening"], RECESS)
            if item == "vent":
                plate.ribs(rings["opening"])
    car.add("side_plates", bm, ["side_detail"], smooth=30)


# ---------------------------------------------------------------- the stickers

def leaf_sticker(doors: tuple[float, ...], side: int, y0: float, y1: float, body_front: float) -> tuple[str, float] | None:
    """The sticker on the leaf from y0 to y1, if it has one: its kind and where its front edge is. doors are measured
    from the body's front end, which is at body_front."""
    for item, at in sticker_places(doors, side < 0):
        if y0 <= body_front + at and body_front + at + STICKER <= y1:
            return item, body_front + at
    return None


def add_sticker(bm: bmesh.types.BMesh, y0: float, side: int, slot: int) -> None:
    """A sticker on a leaf's face, FILM off it: each of its points is laid on the face found straight in from outside."""
    faces = BVHTree.FromBMesh(bm)
    def on_face(y: float, z: float) -> bmesh.types.BMVert:
        hit, normal, _, _ = faces.ray_cast(Vector((side * 2.0, y, z)), Vector((-side, 0.0, 0.0)))
        assert hit is not None and abs(hit.x) > half_width(z), f"no leaf face under the sticker at y {y:.3f}, z {z:.3f}"
        return bm.verts.new((hit.x + side * FILM, y, z))
    ys, zs = np.linspace(y0, y0 + STICKER, STICKER_GRID[0]), np.linspace(STICKER_Z, STICKER_Z + STICKER, STICKER_GRID[1])
    rows = [[on_face(float(y), float(z)) for y in ys] for z in zs]
    for a, b in zip(rows[:-1], rows[1:]):
        for i in range(len(ys) - 1):
            face = bm.faces.new([a[i], a[i + 1], b[i + 1], b[i]])
            face.material_index = slot
            face.normal_update()
            if face.normal.x * side < 0:
                face.normal_flip()


def sticker_uvs(mesh, slot: int, side: int, item: str) -> None:
    """Lay the sticker's picture over the faces of its slot, the right way round from outside."""
    uv = mesh.uv_layers["UVMap"].data
    faces = [f for f in mesh.polygons if f.material_index == slot]
    front = min(mesh.vertices[i].co.y for f in faces for i in f.vertices)
    for poly in faces:
        for li, vi in zip(poly.loop_indices, poly.vertices):
            s, v = mesh.vertices[vi].co.y - front, mesh.vertices[vi].co.z - STICKER_Z
            uv[li].uv = atlas_uv(item, s if side > 0 else STICKER - s, v)
