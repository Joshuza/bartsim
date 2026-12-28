"""What the platform staff bring with them, made with bmesh: a cleaner's cart, and a busker's classical guitar,
stool and open guitar case. Built as people_props.py builds what riders carry: one mesh each, every face's
material_index naming one of its PARTS, painted a plain colour in the picture (build_staff_rocketbox.py).

They are made in the frame of the one who uses them, standing at the origin and facing -y (their left is +x): the
cart's handle where the cleaner's hands hold it, the stool under the seat. The guitar is made in a frame of its own
and the build places it on the busker's lap (build_staff_rocketbox.py hold_guitar). The sim hangs each on its person,
so it goes where they go.

Sizes: the cart [GUESS] from common janitor carts; the guitar a classical one, 650 mm scale with 12 frets clear of
the body (the usual classical sizes: en.wikipedia.org/wiki/Classical_guitar), its outline simplified to two circles.
Colours [GUESS] plain. The busker plays a guitar to match the one recording we may use (CC0), and a guitar
is easy to carry down to a platform [GUESS]. An open case on the floor holds the tips.
"""
from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Vector

PARTS = {
    "cart": ("frame", "bin", "bucket", "bag", "handle"),
    "guitar": ("body", "top", "hole", "neck", "board", "strings"),
    "stool": ("seat", "legs"),
    "case": ("shell", "lining"),
}
COLOURS = {
    "cart": ((0.30, 0.31, 0.33), (0.12, 0.25, 0.45), (0.85, 0.68, 0.10), (0.03, 0.03, 0.03), (0.05, 0.05, 0.05)),
    "guitar": ((0.22, 0.11, 0.05), (0.74, 0.55, 0.32), (0.03, 0.02, 0.02), (0.30, 0.17, 0.08), (0.06, 0.04, 0.03),
               (0.80, 0.76, 0.66)),
    "stool": ((0.06, 0.06, 0.06), (0.35, 0.36, 0.38)),
    "case": ((0.05, 0.05, 0.055), (0.32, 0.06, 0.08)),
}
CART = {"length": 0.95, "width": 0.52, "deck": 0.18, "handle_w": 0.46, "bin": (0.19, 0.78), "bucket": (0.36, 0.30, 0.30)}
# The guitar in its own frame: the waist's middle at the origin, the neck toward +x, the top facing +z. Bouts are
# (centre x, radius); the body is DEPTH deep, centred on z = 0. Nut and fret 12 follow from the 650 mm scale.
# Bouts 37 and 29 cm wide, the body 53 cm long with a 25 cm waist (a full-size classical guitar: body 487 to
# 490 mm, lower bout 370, upper 290, waist 248; cordobaguitars.com/product/c12-sp, Yamaha C40 specs).
GUITAR = {"lower": (-0.12, 0.185), "upper": (0.08, 0.145), "depth": 0.095, "hole": (0.06, 0.043),
          "neck": (0.22, 0.55, 0.026), "head": (0.55, 0.73, 0.035), "bridge": -0.10, "waist": 0.25}
# Where the busker's hands go (the end of each hand bone, about the knuckles), in the guitar's frame: the right over
# the strings between the hole and the bridge, the left round the neck's lower edge at about the fifth fret.
# A picking hand floats a few centimetres over the strings by the sound hole and moves from the wrist; the fretting
# hand's thumb is behind the neck and its fingers arch over onto the board (musicradar.com/how-to/how-to-hold-a-
# guitar, and guitar teachers' first lessons agree). The right hand's knuckles sweep STRUM_SWING_M either way across
# the strings (along y), STRUMS_PER_S times a second; FINGER_CURL_DEG bends each finger's three joints toward the palm.
STRUM = (-0.05, 0.03, 0.085)
# FRET is where the left wrist goes, under the neck's lower edge and a little behind it; the hand turns from there
# toward FRET_KNUCKLES, its index finger toward the head, so the palm faces the neck, the thumb lies behind it and
# the fingers arch over onto the board (a seated player from the front: the fingers over the strings, the back of
# the hand below the neck).
FRET = (0.38, -0.10, -0.015)
FRET_KNUCKLES = (0.38, -0.045, 0.045)
ELBOW_POLE = (0.0, -1.0, -0.8)  # the left elbow hangs below the neck and back toward the body
STRINGS_Y = (-0.022, -0.0132, -0.0044, 0.0044, 0.0132, 0.022)  # six strings across the board, 1.2 mm thick
STRUM_SWING_M = 0.035
STRUMS_PER_S = 2
FINGER_CURL_DEG = {"Left": (50, 70, 45), "Right": (25, 35, 25)}
THUMB_CURL_DEG = {"Left": (10, 20, 10), "Right": (5, 10, 5)}
# The bends swell and ease by this share as he plays: the left hand as it moves between chords, every other second,
# the right with each strum. The glTF exporter also leaves out a bone whose turn never changes, so fingers held
# still lose their bend in staff.glb.
FINGER_MOVE = 0.15
STOOL = (0.34, 0.30)  # seat width and depth
CASE = (1.05, 0.40, 0.10)  # a classical guitar's case, lying open: length, width, the bottom half's height


def _box(bm, lo, hi, part: int) -> None:
    """An axis-aligned box from corner lo to corner hi, its faces in `part`."""
    made = bmesh.ops.create_cube(bm, size=1.0)
    verts = made["verts"]
    centre = (Vector(lo) + Vector(hi)) / 2
    size = Vector(hi) - Vector(lo)
    for v in verts:
        v.co = Vector((centre.x + v.co.x * size.x, centre.y + v.co.y * size.y, centre.z + v.co.z * size.z))
    for f in {f for v in verts for f in v.link_faces}:
        f.material_index = part


def _cylinder(bm, centre, radius: float, height: float, part: int, segments: int = 12) -> None:
    """An upright cylinder standing on centre."""
    made = bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius, radius2=radius, depth=height)
    for v in made["verts"]:
        v.co += Vector((centre[0], centre[1], centre[2] + height / 2))
    for f in {f for v in made["verts"] for f in v.link_faces}:
        f.material_index = part


def _mesh(bm, name: str):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def cart(name: str, handle_y: float, handle_z: float):
    """A janitor's cart: a deck on four small wheels, a trash bin, a yellow mop bucket and a bag hung at the side, its
    handle across the cleaner's hands at (handle_y, handle_z), the rest ahead of them (toward -y)."""
    c = CART
    bm = bmesh.new()
    near, far = handle_y - 0.08, handle_y - 0.08 - c["length"]
    half = c["width"] / 2
    _box(bm, (-half, far, c["deck"] - 0.04), (half, near, c["deck"]), 0)  # the deck
    for x in (-half + 0.05, half - 0.05):
        for y in (far + 0.06, near - 0.06):
            _cylinder(bm, (x, y, 0.0), 0.05, 0.04, 4, segments=8)  # wheels
    for x in (-c["handle_w"] / 2, c["handle_w"] / 2):  # the handle's two posts, up from the deck's near end
        _box(bm, (x - 0.015, near - 0.03, c["deck"]), (x + 0.015, near, handle_z), 4)
    _box(bm, (-c["handle_w"] / 2, handle_y - 0.02, handle_z - 0.015), (c["handle_w"] / 2, handle_y + 0.02, handle_z + 0.015), 4)
    radius, high = c["bin"]
    _cylinder(bm, (0.0, far + 0.05 + radius, c["deck"]), radius, high, 1, segments=16)  # the bin at the front
    w, d, h = c["bucket"]
    _box(bm, (-w / 2, near - 0.06 - d, c["deck"]), (w / 2, near - 0.06, c["deck"] + h), 2)  # the bucket behind it
    _box(bm, (half, far + 0.25, c["deck"] + 0.15), (half + 0.08, far + 0.55, c["deck"] + 0.62), 3)  # a bag on the side
    return _mesh(bm, name)


def _exit(centre: float, radius: float, d: Vector) -> float:
    """How far a ray from x = 0 along d runs inside a circle at (centre, 0) of radius."""
    p = Vector((-centre, 0.0))
    along = p.dot(d)
    return -along + math.sqrt(along * along - p.length_squared + radius * radius)


def _soft_max(a: float, b: float, k: float = 0.06) -> float:
    """The larger of a and b, rounded where they are within k: fills the sharp corner where two bouts meet."""
    h = max(k - abs(a - b), 0.0) / k
    return max(a, b) + h * h * k / 4


def _outline(bm, bouts: tuple, z0: float, height: float, part: int, inset: float = 0.0, segments: int = 48) -> None:
    """The guitar's body seen from the top as one shape, the two bouts joined at the waist (their union, traced
    round from a point inside both), made a solid from z0 up by height."""
    lo = max(x - r for x, r in bouts)
    hi = min(x + r for x, r in bouts)
    cx = (lo + hi) / 2
    ring = []
    for i in range(segments):
        t = 2 * math.pi * i / segments
        d = Vector((math.cos(t), math.sin(t)))
        lower, upper = (_exit(x - cx, r, d) for x, r in bouts)
        reach = _soft_max(lower, upper) - inset
        ring.append((cx + d.x * reach, d.y * reach))
    low = [bm.verts.new((x, y, z0)) for x, y in ring]
    high = [bm.verts.new((x, y, z0 + height)) for x, y in ring]
    faces = [bm.faces.new(low[::-1]), bm.faces.new(high)]
    faces += [bm.faces.new((low[i], low[i - 1], high[i - 1], high[i])) for i in range(segments)]
    for f in faces:
        f.material_index = part


def guitar(name: str, place):
    """A classical guitar, made in its own frame (GUITAR) and moved by `place`, a 4x4 matrix into the busker's frame."""
    g = GUITAR
    half = g["depth"] / 2
    bm = bmesh.new()
    bouts = (g["lower"], g["upper"])
    _outline(bm, bouts, -half, g["depth"] - 0.005, 0)  # back and sides
    _outline(bm, bouts, half - 0.005, 0.005, 1, inset=0.004)  # the spruce top
    x, r = g["hole"]
    _cylinder(bm, (x, 0.0, half), r, 0.002, 2, segments=16)
    _box(bm, (g["bridge"] - 0.025, -0.08, half), (g["bridge"] + 0.005, 0.08, half + 0.01), 4)
    start, nut, w = g["neck"]
    _box(bm, (start, -w, half - 0.045), (nut, w, half), 3)  # the neck, its back rounded off by nothing
    _box(bm, (0.08, -w, half), (nut, w, half + 0.006), 4)  # the fingerboard, over the top up to the hole
    start, end, w = g["head"]
    _box(bm, (start, -w, half - 0.03), (end, w, half - 0.01), 3)
    for y in STRINGS_Y:  # from the bridge over the hole and the board to the nut
        _box(bm, (g["bridge"], y - 0.0006, half + 0.009), (g["neck"][1], y + 0.0006, half + 0.0102), 5)
    bm.transform(place)
    return _mesh(bm, name)


def stool(name: str, seat_z: float):
    """A plain stool under the busker, its seat's top at seat_z."""
    w, d = STOOL
    bm = bmesh.new()
    _box(bm, (-w / 2, -d / 2, seat_z - 0.05), (w / 2, d / 2, seat_z), 0)
    for x in (-w / 2 + 0.03, w / 2 - 0.03):
        for y in (-d / 2 + 0.03, d / 2 - 0.03):
            _box(bm, (x - 0.015, y - 0.015, 0.0), (x + 0.015, y + 0.015, seat_z - 0.05), 1)
    return _mesh(bm, name)


def case(name: str):
    """The guitar's case lying open on the floor, its lid flat behind it; tips go on the lining. Its near
    long edge at the origin, the case toward -y and the lid toward +y."""
    w, d, h = CASE
    bm = bmesh.new()
    _box(bm, (-w / 2, -d, 0.0), (w / 2, 0.0, h), 0)  # the case's bottom half
    _box(bm, (-w / 2 + 0.02, -d + 0.02, h - 0.005), (w / 2 - 0.02, -0.02, h + 0.002), 1)  # its lining
    _box(bm, (-w / 2, 0.0, 0.0), (w / 2, d, 0.02), 0)  # the lid lying open
    _box(bm, (-w / 2 + 0.02, 0.02, 0.019), (w / 2 - 0.02, d - 0.02, 0.025), 1)
    return _mesh(bm, name)
