"""The legacy cars' passenger doors: two leaves a doorway that slide apart into pockets inside the wall.

Imported by build_legacy_car.py. Leaves are door_<side>_<n><a|b> with their glass as a child, and carry the four clips the
simulator plays (fotf_doors.clip_names). They do not move outward first as the new cars' doors do: they stand
DOOR_RECESS behind the skin and slide straight along. [SCAN] thin rubber round the pane, a black rubber where they meet.
"""
from __future__ import annotations

import bmesh
import bpy

import legacy_layout as L
from fotf_doors import CLOSE_S, OPEN_S, SIDES, _clip
from legacy_saloon_parts import SIGN_BOXES, SIGN_SHEET
from fotf_parts import Car, flank_ring, flank_sheet, livery_uvs, rect, rounded
from legacy_body import corner_outline, lean_in, side_bands

THICK = 0.030
LIP = 0.022  # the pressed lip of the leaf's sheet round the pane's rubber [PHOTO] commons_10612237
LAP = 0.030  # how far that rubber runs on behind the leaf: with less one looked past it into the car at a slant
MEET = 0.026  # each leaf's half of the black rubber between them [SCAN] 24 px of 436 to the metre; the same from inside, [PHOTO] kD9Wks3bZSM 3:15
HIDDEN = 0.025  # how far a shut leaf runs on behind the skin


def add_card(car: Car, leaf: bpy.types.Object, name: str, ys: list[float], lift: float, side: int) -> None:
    """"Do NOT hold doors", stuck high on the pane inside [PHOTO] car 1802, yt_zp4z6VN51pU_0846."""
    if "saloon_signs" not in car.mats:  # a car with an empty stand-in saloon has no sign sheet yet
        return
    z0, z1 = 2.70, 2.70 + (ys[1] - ys[0]) * 0.6
    x0, y0, x1, y1 = SIGN_BOXES["door_hold"]
    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()
    corners = {(y, z): bm.verts.new((side * (float(L.half_width(z)) + lift), y, z)) for y in ys for z in (z0, z1)}
    f = bm.faces.new([corners[k] for k in ((ys[0], z0), (ys[1], z0), (ys[1], z1), (ys[0], z1))])
    f.normal_update()
    if f.normal.x * side > 0:  # it faces the saloon
        f.normal_flip()
    for loop in f.loops:
        across = (loop.vert.co.y - ys[0]) / (ys[1] - ys[0])
        u, v = (1 - across if side > 0 else across), float(loop.vert.co.z > z0 + 0.01)
        loop[uv].uv = ((x0 + 1 + u * (x1 - x0 - 2)) / SIGN_SHEET[0], 1 - (y1 - 1 - v * (y1 - y0 - 2)) / SIGN_SHEET[1])
    car.add(name.replace("door_", "door_card_", 1), bm, ["saloon_signs"], parent=leaf)


def build_leaf(car: Car, name: str, c: float, along: int, side: int, livery_span: tuple[float, float]) -> bpy.types.Object:
    """along: -1 for the leaf that slides toward the front, +1 toward the rear."""
    def y(d: float) -> float:
        return c + along * d

    def outline(d0: float, d1: float, z0: float, z1: float, r: float) -> list[tuple[float, float]]:
        a, b = sorted((y(d0), y(d1)))
        return corner_outline(a, b, z0, z1, (r, r, r, r))

    outer, inner = -L.DOOR_RECESS, -L.DOOR_RECESS - THICK
    a, b, wz0, wz1 = L.LEAF_WINDOW
    lo, hi = sorted((y(MEET), y(L.DOORWAY_HALF + HIDDEN)))
    z0, z1 = L.DOOR_Z[0] + 0.004, L.DOOR_Z[1] + 0.002
    bm = bmesh.new()
    pane = [outline(a + d, b - d, wz0 + d, wz1 - d, L.LEAF_WINDOW_R - d) for d in (0.0, 0.005, 0.026)]
    def pressed(d: float) -> list[tuple[float, float]]:
        return outline(a + d, b - d, wz0 + d, wz1 - d, L.LEAF_WINDOW_R - d)
    flank_ring(bm, rect(lo, hi, z0, z1), rounded(rect(*sorted((y(a - LIP), y(b + LIP))), wz0 - LIP, wz1 + LIP), L.LEAF_WINDOW_R + LIP), outer, side, 0, 0.12)
    side_bands(bm, [(pressed(-LIP), outer), (pressed(-0.010), outer + 0.007), (pressed(-0.002), outer + 0.006), (pressed(0.0), outer)], side, [0, 0, 0])
    side_bands(bm, [(pane[0], outer - 0.001), (pane[1], outer + 0.007), (pressed(0.011), outer + 0.007), (pressed(0.013), outer + 0.001),  # two rubbers, one in the other
                    (pressed(0.016), outer + 0.004), (pane[2], outer + 0.002), (pane[2], outer - 0.008)], side, [1] * 6)
    before = set(bm.faces)
    flank_ring(bm, rect(lo, hi, z0, z1), rounded(rect(*sorted((y(a), y(b))), wz0, wz1), L.LEAF_WINDOW_R), inner, side, 2, 0.12)
    side_bands(bm, [(pane[0], inner), (pane[2], inner - 0.004), (pane[2], outer - 0.010)], side, [1, 1])
    bmesh.ops.reverse_faces(bm, faces=[f for f in bm.faces if f not in before])
    # the meeting rubber, a strip closed on three sides, and the leaf's foot
    for lift, flip in ((outer - 0.004, False), (inner + 0.004, True)):
        old = set(bm.faces)
        flank_sheet(bm, *sorted((y(0.0), y(MEET + LAP))), z0, z1, lift, side, 1, 0.002)
        if flip:
            bmesh.ops.reverse_faces(bm, faces=[f for f in bm.faces if f not in old])
    zs = [z0 + (z1 - z0) * k / 12 for k in range(13)]
    for p, q in zip(zs[:-1], zs[1:]):
        quad = [bm.verts.new((side * (float(L.half_width(z)) + lift), y(0.0), z)) for z, lift in ((p, inner), (p, outer - 0.004), (q, outer - 0.004), (q, inner))]
        f = bm.faces.new(quad)
        f.material_index = 1
        f.normal_update()
        if f.normal.y * along > 0:  # it faces the other leaf
            f.normal_flip()
    for v in bm.verts:
        v.co.x += side * float(L.leaf_forward(v.co.z))
    lean_in(bm.verts)
    leaf = car.add(name, bm, ["livery", "rubber", "door_inside"], smooth=40)
    livery_uvs(leaf.data, 0, *livery_span)
    if "door_hold" in SIGN_BOXES:
        add_card(car, leaf, name, sorted((y(a + 0.10), y(a + 0.24))), inner + 0.006, side)

    bm = bmesh.new()
    d = 0.024
    flank_sheet(bm, *sorted((y(a + d), y(b - d))), wz0 + d, wz1 - d, outer - 0.007, side, 0, L.LEAF_WINDOW_R - d)
    car.add(name.replace("door_", "door_glass_", 1), bm, ["glass_door"], parent=leaf, smooth=40)
    return leaf


def build_doors(car: Car, doors: tuple[float, ...], livery_span: tuple[float, float]) -> None:
    for side, name in SIDES.items():
        for i, c in enumerate(doors, 1):
            for letter, along in (("a", -1), ("b", 1)):
                leaf = build_leaf(car, f"door_{name}_{i}{letter}", c, along, side, livery_span)
                shut, slid = (0.0, 0.0, 0.0), (0.0, along * L.DOOR_TRAVEL, 0.0)
                _clip(leaf, f"door_open_{name}", [(0.0, shut), (OPEN_S, slid)])
                _clip(leaf, f"door_close_{name}", [(0.0, slid), (CLOSE_S, shut)])
    bpy.context.scene.frame_set(0)
