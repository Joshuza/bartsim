"""What is on the walls and the ceiling of the legacy saloon: window frames, door posts, boards, rails, lamps and the two ends.

Imported by legacy_saloon.py; nothing here runs on its own. Where each thing stands comes from legacy_saloon_plan.py. The
helpers that put a flat thing on a wall are the current car's (fotf_saloon_walls.py): `Place` turns "this far to the right,
this high, this far out of the wall" into a point of the car. x = the car's left, y = toward the rear, z = up, metres.
[PHOTO] commons_49273470 (2016) and flickr_51443900896 (2021) unless a line says otherwise; heights by eye against the
window's edges, good to about 5 cm.
"""
from __future__ import annotations

import bmesh
import numpy as np
from mathutils import Matrix, Vector

from fotf_parts import prism, rect
from fotf_parts import band_outline as any_band_outline
from fotf_parts import rounded as any_rounded
from fotf_saloon_parts import smooth_path
from fotf_saloon_walls import card, on_end, slab
from fotf_saloon_walls import on_side as on_any_side
from legacy_layout import (CAB_DOOR, CAB_DOOR_WINDOW, CEILING_Z, DOOR_HALF, END_DOOR_HALF, END_DOOR_Z, FLOOR_Z, SHELL, WINDOW_Z,
                           door_opening, half_width)
from legacy_saloon_parts import LegacyPainter, curved
from legacy_saloon_plan import CEILING, LED, LIT, RAIL_X, RAIL_Z, SIGNS, SLEEVE_HALF, STEEL, Plan, ceiling, pair_way, wall

PANE_LAP = 0.030  # how far the lining covers a window's 35 mm rubber, so that only a thin black line shows from a seat [PHOTO] Interior_of_BART_C_train
HOLE_Z = (WINDOW_Z[0] + PANE_LAP, WINDOW_Z[1] - PANE_LAP)
HOLE_R, DOOR_R = 0.05, 0.10
POST = (DOOR_HALF + 0.004, 0.780)  # a door post, from the doorway's middle
POST_OUT, BOX_OUT, BOX_WIDE = 0.045, 0.125, 1.03  # how far it stands out of the wall; its box below the waist, and where that ends beside an open space
BOARD_FROM_DOOR, BOARD = 1.375, (0.46, 1.90, 2.885)  # the middle of a wall board; its half width, foot and top
SHIELD_TOP = 1.955  # the steel shield between a priority pair and the doorway [PHOTO] car 1802, 2023
LAMPS_FROM_DOOR = (2.03, 2.76, 3.46, 4.15, 4.48)  # lamps across the car, the last only toward mid-car; an air slot after the second [PHOTO] as above
CORNER = 5  # straight pieces in the rounded corner of a window or doorway: from a seat 0.4 m away no facet shows
POSTERS = ("poster_a", "poster_b", "poster_c")
CAB_PANE = (0.52, 1.17, 1.87, 2.80)  # the large black edged window left of the cab door [PHOTO] commons_4415888


def rounded(points: list, r: float, seg: int = CORNER) -> list:
    return any_rounded(points, r, seg)


def band_outline(frame: tuple, r: float, d: float) -> list:
    return any_band_outline(frame, r, d, CORNER)


def opening(frame: tuple[float, float]) -> tuple[float, float]:
    """The hole in the lining at a window."""
    return frame[0] + PANE_LAP, frame[1] - PANE_LAP


def on_side(s: int, y: float):
    return on_any_side(s, y, wall)  # this saloon's wall, not the current train's


def cutters(bm: bmesh.types.BMesh, doors: tuple[float, ...], windows: tuple) -> None:
    """Solids right through the car for every window and doorway: they cut the lining."""
    for frame in windows:
        prism(bm, rounded(rect(*opening(frame), *HOLE_Z), HOLE_R), "YZ", -2.0, 2.0, LIT)
    for c in doors:
        y0, y1, z0, z1 = door_opening(c)
        prism(bm, [(y0, z0 - 0.1), (y1, z0 - 0.1), *[p for p in rounded(rect(y0, y1, z0, z1), DOOR_R) if p[1] > z0 + 0.5]], "YZ", -2.0, 2.0, LIT)


# ---------------------------------------------------------------- flat parts with holes

def pierced(pt: LegacyPainter, outer: list, holes: list, place, facing: Vector, mat: int, swatch: str) -> None:
    """A flat sheet with openings: outlines as (u, z), `place` puts each point in the car."""
    start = pt.mark()
    edges = []
    for loop in (outer, *holes):
        verts = [pt.bm.verts.new(place(*p)) for p in loop]
        edges += [pt.bm.edges.new((a, b)) for a, b in zip(verts, verts[1:] + verts[:1])]
    bmesh.ops.triangle_fill(pt.bm, use_beauty=True, use_dissolve=False, edges=edges)
    for f in pt.new_faces(start):
        f.normal_update()
        if f.normal.dot(facing) < 0:
            f.normal_flip()
    pt.paint(start, swatch, mat)


def bent(outline: list[tuple[float, float]], step: float = 0.15) -> list[tuple[float, float]]:
    """The outline with points along its upright edges, so that it follows the curved wall."""
    out = []
    for (y0, z0), (y1, z1) in zip(outline, outline[1:] + outline[:1]):
        n = max(1, round(abs(z1 - z0) / step))
        out += [(y0 + (y1 - y0) * k / n, z0 + (z1 - z0) * k / n) for k in range(n)]
    return out


def ring(pt: LegacyPainter, loops: list, inward: Vector, swatch: str, middle: Vector | None = None) -> None:
    """Bands between closed outlines with the same number of points: a frame round an opening. inward: into the car, or with
    middle, a point in the opening that the bands face."""
    start = pt.mark()
    rows = [[pt.bm.verts.new(p) for p in loop] for loop in loops]
    for a, b in zip(rows, rows[1:]):
        for i in range(len(a)):
            pt.bm.faces.new((a[i - 1], a[i], b[i], b[i - 1]))
    first = pt.new_faces(start)[0]
    first.normal_update()
    if middle is not None:
        inward = middle - first.calc_center_median()
        inward.x = 0.0
    if first.normal.dot(inward) < 0:
        bmesh.ops.reverse_faces(pt.bm, faces=pt.new_faces(start))
    pt.paint(start, swatch, LIT)


def window_frames(pt: LegacyPainter, windows: tuple) -> None:
    """Each pair of windows in one aluminium panel with a raised rim round each pane (the black rubber is outside, at the glass), small plates on the pillar between."""
    odd = len(windows) % 2  # the C car has one alone behind the cab
    panels = [windows[:odd]] * odd + list(zip(windows[odd::2], windows[odd + 1::2]))
    for s in (1, -1):
        on_wall = lambda out, s=s: lambda y, z: Vector((s * (wall(z) - out), y, z))  # noqa: E731
        for k, panel in enumerate(panels):
            holes = [opening(w) for w in panel]
            outer = bent(rounded(rect(holes[0][0] - 0.065, holes[-1][1] + 0.065, 1.80, 2.937), 0.09))
            pierced(pt, outer, [bent(rounded(rect(*h, *HOLE_Z), HOLE_R)) for h in holes], on_wall(0.007), Vector((-s, 0, 0)), LIT, "aluminium")
            for h in holes:
                rim = lambda d, h=h: bent(band_outline((*h, *HOLE_Z), HOLE_R, d))  # noqa: E731
                loops = [[on_wall(out)(*p) for p in rim(d)] for d, out in ((-0.011, 0.004), (-0.007, 0.0145), (0.001, 0.0145), (0.004, 0.0))]
                ring(pt, loops, Vector((-s, 0, 0)), "aluminium")
                skin = [[Vector((s * (half_width(z) - depth), y, z)) for y, z in rim(0.001)] for depth in (SHELL + 0.012, 0.002)]
                ring(pt, skin, Vector(), "aluminium", Vector((0.0, sum(h) / 2, sum(HOLE_Z) / 2)))  # from the lining out to the rubber: no gap to see daylight through
            if k == 1:  # the notice on the pillar at mid-car
                card(pt, on_side(s, (windows[-5][1] + windows[-4][0]) / 2), (-0.095, 0.095, 2.17, 2.67), 0.006, SIGNS, box="notice")
            if len(holes) == 1:
                continue
            at = on_side(s, (holes[0][1] + holes[1][0]) / 2)
            for i, name in enumerate(("rule_smoke", "rule_food", "rule_police") if k % 2 else ("rule_smoke", "rule_food")):
                top = 2.62 - 0.17 * i
                card(pt, at, (-0.045, 0.045, top - 0.131, top), 0.016, SIGNS, box=name)


# ---------------------------------------------------------------- the doorways

def post(pt: LegacyPainter, c: float, s: int, e: int, open_side: bool) -> None:
    """A cream moulding up the doorway's edge. Below the waist it swells into a box with a steel plate on its slope; beside an
    open space the box is wider. An aluminium foot runs round it."""
    near, far = c + e * POST[0], c + e * POST[1]
    wide = c + e * (BOX_WIDE if open_side else POST[1] - 0.004)

    def loop(z: float, out: float, end: float, grow: float = 0.0) -> list[Vector]:
        back, face, end = wall(z) + 0.004, wall(z) - out - grow, end + e * grow
        return [Vector((s * x, y, z)) for x, y in curved([(back, near, 0), (face, near, 0.022), (face, end, 0.034), (back, end, 0)], 0.0, 30)]
    rows = [(z, BOX_OUT, wide) for z in (FLOOR_Z + 0.10, 1.25, 1.43)]
    for k in range(1, 7):  # the box runs over into the post in one soft slope
        u = k / 6
        share = u * u * (3 - 2 * u)
        rows.append((1.43 + 0.35 * u, BOX_OUT + (POST_OUT - BOX_OUT) * share, wide + (far - wide) * share))
    rows += [(z, POST_OUT, far) for z in (2.2, 2.6, 2.93)]
    if open_side:
        pt.loft([loop(*r) for r in rows], LIT, "post")
        pt.loft([loop(z, BOX_OUT, wide, 0.004) for z in (FLOOR_Z, FLOOR_Z + 0.115)], LIT, "aluminium_dark")
    else:
        pt.loft([loop(z, POST_OUT, far) for z in (FLOOR_Z, 1.5, 1.78, 2.2, 2.6, 2.93)], LIT, "post")
        bow = [(0.185, FLOOR_Z + 0.185), (0.200, FLOOR_Z + 0.200), (0.262, FLOOR_Z + 0.40), (0.252, 1.62), (0.158, SHIELD_TOP - 0.012), (0.146, SHIELD_TOP)]
        pt.loft([loop(p.z, p.x, far, 0.003) for p in smooth_path([(out, 0.0, z) for out, z in bow], 0.12, False, 3)], LIT, "shield")
    at = on_side(s, (near + min(wide, far, key=lambda y: abs(y - near))) / 2 if not open_side else near + e * 0.125)
    if open_side:
        card(pt, at, (-0.085, 0.085, 1.27, 1.42), BOX_OUT + 0.005, LIT, box="kick_plate")
        card(pt, at, (0.0, 0.17, 1.15, 1.215) if s * e < 0 else (-0.17, 0.0, 1.15, 1.215), BOX_OUT + 0.005, SIGNS, box="release")
    y = far + e * 0.035 if open_side else far - e * 0.045  # the grab rail beside the post, or rising from the shield
    foot = [(1.84, 0.085), (1.84, 0.0)] if open_side else [(1.95, 0.085), (1.93, 0.085)]
    grab_rail(pt, [(s * (wall(z) - out), y, z) for z, out in ((2.80, 0.0), (2.80, 0.085), (2.35, 0.085), *foot)])


def grab_rail(pt: LegacyPainter, points: list) -> None:
    pt.tube(points, 0.0165, STEEL, bend=0.05, steps=3)
    for a, b in ((0, 1), (-1, -2)):
        foot, knee = Vector(points[a]), Vector(points[b])
        along = (Vector(points[b + (1 if b > 0 else -1)]) - knee).normalized()
        pt.tube([foot, knee, knee + along * 0.085], 0.027, LIT, "cast", segments=8, bend=0.05, steps=3)


def doorway(pt: LegacyPainter, c: float, first_poster: int) -> None:
    y0, y1, z0, z1 = door_opening(c)
    for s in (1, -1):
        def edge(d: float, out: float, s=s) -> list[Vector]:
            shape = [p for p in rounded(rect(y0 - d, y1 + d, z0 - 1.0, z1 + d), DOOR_R + d) if p[1] > z0]
            low = [(y0 - d, z0 + 0.002), (y1 + d, z0 + 0.002)]
            dense = [low[1], (y1 + d, 1.55), (y1 + d, 2.2), *shape, (y0 - d, 2.2), (y0 - d, 1.55), low[0]]
            return [Vector((s * (wall(z) - out), y, z)) for y, z in dense]
        start = pt.mark()  # the opening's cream edge, with a thin black rubber at the leaves [PHOTO] car 1802, yt_zp4z6VN51pU_0846
        rows = [[pt.bm.verts.new(p) for p in edge(d, out)] for d, out in ((0.014, 0.0), (0.012, POST_OUT + 0.006), (0.005, POST_OUT + 0.006), (0.004, 0.012), (-0.002, 0.010), (-0.003, -0.010))]
        for a, b in zip(rows, rows[1:]):
            for i in range(1, len(a)):
                f = pt.bm.faces.new((a[i - 1], a[i], b[i], b[i - 1]))
                f.normal_update()
        faces = pt.new_faces(start)
        top = max(faces, key=lambda f: (round(abs(f.normal.x), 1), f.calc_center_median().z))
        if top.normal.x * s > 0:
            bmesh.ops.reverse_faces(pt.bm, faces=faces)
        pt.paint(start, "post", LIT)
        black = {v for row in rows[3:] for v in row}
        pt.paint(start | {f for f in faces if not all(v in black for v in f.verts)}, "rubber", LIT)
        for e in (1, -1):
            paired = e == pair_way(s)
            post(pt, c, s, e, not paired)
            board(pt, s, c + e * BOARD_FROM_DOOR, paired, POSTERS[(first_poster + (s > 0)) % 3])
        # the threshold: ribbed aluminium from the lining out to under the shut leaves; past them it shone after dark
        z = FLOOR_Z + 0.006
        for k in range(4):
            a, b = (y0 + (y1 - y0) * j / 4 for j in (k, k + 1))
            pt.quad([(s * (wall(z) - 0.075), a, z), (s * (wall(z) - 0.075), b, z), (s * (half_width(z) - 0.030), b, z), (s * (half_width(z) - 0.030), a, z)],
                    Vector((0, c, 3.0)), LIT, box="sill")


def board(pt: LegacyPainter, s: int, y: float, paired: bool, poster: str) -> None:
    """The panel beside a doorway. Over a priority pair: a poster and the blue sign, the law under it. Over an open space: the
    system map on the car's left, the emergency instructions on its right."""
    at, (half, z0, z1) = on_side(s, y), BOARD
    slab(pt, at, (-half - 0.012, half + 0.012, z0 - 0.012, z1 + 0.012), -0.002, 0.010, "aluminium")
    card(pt, at, (-half, half, z0, z1), 0.012, LIT, "board")
    if paired:
        card(pt, at, (-0.21, 0.21, 2.21, 2.762), 0.016, SIGNS, box=poster)
        card(pt, at, (-0.24, 0.24, z0 + 0.075, z0 + 0.195), 0.016, SIGNS, box="priority")
        card(pt, at, (-0.40, 0.40, z0 - 0.115, z0 - 0.025), 0.006, SIGNS, box="law")
        return
    name = "map" if s > 0 else "emergency"
    wide = half - 0.01 if s > 0 else (z1 - z0 - 0.03) * 532 / 740 / 2
    card(pt, at, (-wide, wide, z0 + 0.015, z1 - 0.015), 0.016, SIGNS, box=name)
    if s > 0:
        card(pt, at, (-0.265, 0.265, z0 - 0.155, z0 - 0.035), 0.006, SIGNS, box="space")
        return
    card(pt, at, (-0.11, 0.11, 1.615, 1.745), 0.006, SIGNS, box="bike")  # and the padded bar to strap a bicycle to
    rail = [(s * (wall(z) - out), y + d, z) for z, out, d in ((1.80, 0.0, -0.40), (1.80, 0.07, -0.40), (1.80, 0.07, 0.40), (1.80, 0.0, 0.40))]
    pt.tube(rail, 0.021, LIT, "black", bend=0.04)
    for d in (-0.24, 0.27):
        x = s * (wall(1.7) - 0.085)
        pt.ribbon([(x, y + d - 0.02, 1.83), (x, y + d + 0.02, 1.83), (x, y + d + 0.045, 1.60), (x, y + d + 0.01, 1.52), (x, y + d - 0.03, 1.60)], 0.022, 0.004, LIT, "black",
                  (1.0, 0.0, 0.0))
    card(pt, at, (-0.15, 0.15, 1.18, 1.32), 0.005, LIT, box="grille")


# ---------------------------------------------------------------- ceiling and rails

def lamp(pt: LegacyPainter, x: tuple[float, float], y: tuple[float, float]) -> None:
    """One white lens in the opening of a metal plate on the ceiling [PHOTO] commons_49273470. Nothing lies behind the lens but the
    ceiling: a sheet there took the light of the lens's back in the bake and showed it as wedges on the frame."""
    bow = [x[0], *[a for a, _ in CEILING if x[0] < abs(a) < x[1]], x[1]]
    m, front = 0.032, 0.008
    lens = [(a, b, *y) for a, b in zip(bow, bow[1:])]
    plate = [(a, b, *w) for a, b, *_ in lens for w in ((y[0] - m, y[0]), (y[1], y[1] + m))]
    plate += [(a, b, y[0] - m, y[1] + m) for a, b in ((bow[0] - m, bow[0]), (bow[-1], bow[-1] + m))]
    for pieces, drop, mat, swatch in ((plate, front, LIT, "lamp_frame"), (lens, 0.006, LED, "led")):
        for a, b, ya, yb in pieces:
            for s in (1, -1):
                pt.quad([(s * a, ya, ceiling(a) - drop), (s * b, ya, ceiling(b) - drop), (s * b, yb, ceiling(b) - drop), (s * a, yb, ceiling(a) - drop)],
                        Vector((s * a, ya, 0.0)), mat, swatch)
    ends = [bow[0] - m, *bow[1:-1], bow[-1] + m]  # the plate's edge, up to the ceiling
    for s in (1, -1):
        for v, away in ((y[0] - m, -1), (y[1] + m, 1)):
            for a, b in zip(ends, ends[1:]):
                pt.quad([(s * a, v, ceiling(a) - front), (s * b, v, ceiling(b) - front), (s * b, v, ceiling(b)), (s * a, v, ceiling(a))], Vector((s * a, v + away, ceiling(a))), LIT, "lamp_frame")
        for a, away in ((ends[0], -1), (ends[-1], 1)):
            pt.quad([(s * a, y[0] - m, ceiling(a) - front), (s * a, y[1] + m, ceiling(a) - front), (s * a, y[1] + m, ceiling(a)), (s * a, y[0] - m, ceiling(a))], Vector((s * (a + away), y[0], ceiling(a))), LIT, "lamp_frame")


def flat(pt: LegacyPainter, x0: float, x1: float, y0: float, y1: float, drop: float, **look) -> None:
    pt.quad([(x0, y0, ceiling(x0) - drop), (x1, y0, ceiling(x1) - drop), (x1, y1, ceiling(x1) - drop), (x0, y1, ceiling(x0) - drop)], Vector(((x0 + x1) / 2, y0, 0.0)), LIT, **look)


def lamps(pt: LegacyPainter, doors: tuple[float, ...], y0: float, y1: float) -> None:
    """Over each doorway three lamps along the car on each side and one nearer the middle; over the seats a ladder of lamps
    across the car, one on each side of the rails, with
    dark air slots between [PHOTO] the ride film of car 1802, frames 0846 and 0923 in data/legacy/refs/saloon."""
    for c in doors:
        for d in (-0.93, 0.0, 0.93):
            lamp(pt, (0.94, 1.10), (c + d - 0.30, c + d + 0.30))
        lamp(pt, (0.60, 0.76), (c - 0.30, c + 0.30))
        flat(pt, -0.12, 0.12, c - 0.38, c + 0.38, 0.006, swatch="lamp_frame")
        flat(pt, -0.09, 0.09, c - 0.35, c + 0.35, 0.010, box="vent")
    for c, e, inner in ((doors[0], -1, False), (doors[0], 1, True), (doors[1], -1, True), (doors[1], 1, False)):
        ys = [c + e * d for d in (LAMPS_FROM_DOOR if inner else LAMPS_FROM_DOOR[:4])]
        for y in (y for y in ys if y0 + 0.15 < y < y1 - 0.15):  # one fewer by the C car's cab
            lamp(pt, (0.50, 1.18), (y - 0.050, y + 0.050))
        for y in ((ys[1] + ys[2]) / 2, *([ys[4] + e * 0.42] if inner else [])):
            for s in (1, -1):
                for u, v in ((0.52, 0.80), (0.80, 1.08), (1.08, 1.16)):
                    pt.quad([(s * u, y - 0.02, ceiling(u) - 0.004), (s * v, y - 0.02, ceiling(v) - 0.004), (s * v, y + 0.02, ceiling(v) - 0.004),
                             (s * u, y + 0.02, ceiling(u) - 0.004)], Vector((s * u, y, 0.0)), LIT, "slot")
    middle = sum(doors) / 2
    for y in (middle, doors[0] - 2.2, doors[1] + 2.2):  # a camera in a cream box
        pt.moulding(rect(-0.075, 0.075, y - 0.10, y + 0.10), "XY", CEILING_Z - 0.085, CEILING_Z + 0.002, LIT, "camera", 0.012, 3)
        for e in (1, -1):
            pt.moulding(rounded(rect(-0.028, 0.028, CEILING_Z - 0.075, CEILING_Z - 0.02), 0.02, 5), "XZ", *sorted((y + e * 0.095, y + e * 0.112)), LIT, "lens", 0.0)


def rails(pt: LegacyPainter, doors: tuple[float, ...], y0: float, y1: float) -> None:
    """Two steel rails on cast hangers, with an orange-brown sleeve over each doorway."""
    for s in (1, -1):
        x = s * RAIL_X
        pt.tube([(x, y0 + 0.35, CEILING_Z), (x, y0 + 0.35, RAIL_Z), (x, y1 - 0.35, RAIL_Z), (x, y1 - 0.35, CEILING_Z)], 0.0165, STEEL)
        for c in doors:
            pt.tube([(x, c - SLEEVE_HALF, RAIL_Z), (x, c + SLEEVE_HALF, RAIL_Z)], 0.0215, LIT, "sleeve")
        hangers = [c + d for c in doors for d in (-SLEEVE_HALF - 0.10, SLEEVE_HALF + 0.10)]
        between = [*np.arange(hangers[1] + 1.45, hangers[2] - 0.8, 1.52), *np.arange(hangers[0] - 1.5, y0 + 0.5, -1.5), *np.arange(hangers[3] + 1.5, y1 - 0.5, 1.5)]
        for y in map(float, (*hangers, *between)):
            pt.tube([(x, y, RAIL_Z), (x, y, CEILING_Z)], 0.014, LIT, "cast", segments=8)
            pt.tube([(x, y - 0.042, RAIL_Z), (x, y + 0.042, RAIL_Z)], 0.0235, LIT, "cast")
            start = pt.mark()
            bmesh.ops.create_cone(pt.bm, cap_ends=True, segments=16, radius1=0.028, radius2=0.044, depth=0.022, matrix=Matrix.Translation((x, y, ceiling(x) - 0.010)))
            pt.paint(start, "cast", LIT)


# ---------------------------------------------------------------- the ends

def end_wall(pt: LegacyPainter, y: float, back: float, facing: int, cab: bool) -> None:
    """The wall across the car at y, `back` the plane behind it. A plain end has the wide doorway to the next car (its two leaves
    are the outside lane's, legacy_body.build_plain_end); the A car's other end has the door to the cab in the middle and a large
    black edged window beside it. [PHOTO] commons_55080505, commons_4415888."""
    toward = Vector((0.0, facing, 0.0))
    on_plane = lambda k: lambda x, z: Vector((x, y + facing * k, z))  # noqa: E731
    low = [1.0, 1.3, 1.55, 1.9, 2.4, 2.93]
    half = [(wall(z) + 0.003, z) for z in (FLOOR_Z, *low[1:])] + [(x, z + 0.003) for x, z in reversed(CEILING[1:])]
    door, top = (CAB_DOOR[1] + 0.015, CAB_DOOR[3]) if cab else (END_DOOR_HALF - 0.03, END_DOOR_Z[1] - 0.02)
    outer = [(door, FLOOR_Z), *half, *[(-x, z) for x, z in reversed(half)], (-door, FLOOR_Z), (-door, top), (door, top)]
    a, b, c, d = CAB_PANE
    holes = [rounded(rect(a - 0.02, b + 0.02, c - 0.02, d + 0.02), 0.05)] if cab else []
    pierced(pt, outer, holes, on_plane(0.0), toward, LIT, "cab_wall" if cab else "wall")
    for s in (1, -1):  # the opening's sides, and an aluminium edge round it
        pt.quad([(s * door, y, FLOOR_Z), (s * door, back, FLOOR_Z), (s * door, back, top), (s * door, y, top)], Vector((0, y, 2)), LIT, "aluminium_dark")
        slab(pt, on_end(facing, y), (*sorted((s * door, s * (door + 0.035))), FLOOR_Z, top + 0.035), -0.001, 0.012, "aluminium")
    slab(pt, on_end(facing, y), (-door, door, top, top + 0.035), -0.001, 0.012, "aluminium")
    pt.quad([(-door, y, top), (door, y, top), (door, back, top), (-door, back, top)], Vector((0, y, 0)), LIT, "aluminium_dark")
    at = on_end(facing, y)  # u to the reader's right
    if cab:
        cab_side(pt, at, y, facing)
        return
    for u, picture in ((-0.93, "poster_c"), (0.93, "poster_a")):
        slab(pt, at, (u - 0.215, u + 0.215, 1.985, 2.535), -0.001, 0.010, "aluminium")
        card(pt, at, (u - 0.20, u + 0.20, 2.0, 2.52), 0.014, SIGNS, box=picture)
    card(pt, at, (-0.70, -0.646, 1.60, 1.92), 0.006, SIGNS, box="extinguisher")
    card(pt, at, (0.72, 0.86, 2.60, 2.674), 0.006, SIGNS, box="camera")
    card(pt, at, (0.70, 0.80, 1.80, 1.90), 0.006, SIGNS, box="between")
    shape = [(0.5 + 0.48 * np.cos(t), 0.565 + 0.42 * np.sin(t)) for t in np.linspace(-0.9, np.pi + 0.9, 28)] + [(0.5, 0.02)]
    face = pt.bm.faces.new([pt.bm.verts.new(at(-0.33 + 0.14 * u, 2.26 + 0.16 * v, -0.033)) for u, v in shape])  # 2 mm off the glass of the left leaf
    pt.picture(face, "round", shape)
    face.material_index = SIGNS
    face.normal_update()
    if face.normal.dot(toward) < 0:
        face.normal_flip()
    intercom(pt, at, -0.93, 1.72)


def intercom(pt: LegacyPainter, at, u: float, z: float) -> None:
    """The passenger intercom: a steel plate with a grille and a button. GUESS its size."""
    slab(pt, at, (u - 0.075, u + 0.075, z - 0.12, z + 0.12), -0.001, 0.010, "aluminium")
    card(pt, at, (u - 0.055, u + 0.055, z + 0.0, z + 0.09), 0.014, LIT, box="grille")
    slab(pt, at, (u - 0.018, u + 0.018, z - 0.075, z - 0.040), 0.009, 0.020, "red")


def cab_side(pt: LegacyPainter, at, y: float, facing: int) -> None:
    """The cab's wall from the saloon. The reader's left is the car's left."""
    x0, x1, z0, z1 = CAB_DOOR
    window = rounded(rect(*CAB_DOOR_WINDOW), 0.07)
    leaf = rounded(rect(x0 + 0.004, x1 - 0.004, FLOOR_Z + 0.008, z1 - 0.004), 0.01)
    span = sorted((y - facing * 0.032, y - facing * 0.006))
    pt.frame(leaf, rounded(rect(*[v + d for v, d in zip(CAB_DOOR_WINDOW, (-0.03, 0.03, -0.03, 0.03))]), 0.09), "XZ", *span, LIT, "end_door")
    pt.frame(rounded(rect(*[v + d for v, d in zip(CAB_DOOR_WINDOW, (-0.03, 0.03, -0.03, 0.03))]), 0.09), window, "XZ", *sorted((y - facing * 0.034, y)), LIT, "rubber")
    card(pt, at, (-0.16, 0.16, 1.62, 1.652), 0.004, SIGNS, box="block_door")
    a, b, c, d = CAB_PANE
    loops = [[Vector((x, y + facing * out, z)) for x, z in band_outline((a, b, c, d), 0.06, grow)] for grow, out in ((-0.028, 0.0), (-0.024, 0.010), (0.0, 0.010), (0.004, -0.02))]
    ring(pt, loops, Vector((0, facing, 0)), "rubber")
    slab(pt, at, (0.62, 1.05, 2.0, 2.55), -0.001, 0.010, "aluminium")
    card(pt, at, (0.635, 1.035, 2.015, 2.535), 0.014, SIGNS, box="poster_b")
    card(pt, at, (0.50, 0.554, 1.75, 2.07), 0.006, SIGNS, box="extinguisher")
    card(pt, at, (-0.485, -0.431, 1.60, 1.92), 0.006, SIGNS, box="call")
    card(pt, at, (0.80, 0.94, 2.62, 2.694), 0.006, SIGNS, box="camera")
    intercom(pt, at, -0.60, 1.60)


def door_flash(pt: LegacyPainter, s: int, doors: tuple[float, ...]) -> None:
    """The small red domes on the top brackets of the grab rails, facing the doorway. They flash while the doors close
    (data/legacy/REFERENCES.md, section 16). Slot 0 is their cast holder's place in the car, slot 1 the lens."""
    for c in doors:
        for e in (1, -1):
            y = c + e * (POST[1] + 0.035 if e != pair_way(s) else POST[1] - 0.045) - e * 0.022
            x = s * (wall(2.80) - 0.060)
            pt.loft([[Vector((x + r * np.cos(t), y - e * out, 2.80 + r * np.sin(t))) for t in np.linspace(0, 2 * np.pi, 12, endpoint=False)]
                     for r, out in ((0.017, 0.0), (0.016, 0.010), (0.009, 0.018))], 0, "red")


def build_walls(pt: LegacyPainter, places: Plan, doors: tuple[float, ...], windows: tuple, y0: float, y1: float) -> None:
    window_frames(pt, windows)
    for k, c in enumerate(doors):
        doorway(pt, c, k)
    lamps(pt, doors, y0, y1)
    rails(pt, doors, y0, y1)


assert SHELL < half_width(2.0) - wall(2.0), "the lining stands inside the shell"
