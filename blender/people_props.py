"""What the people carry, made here with bmesh: a phone, headphones and a backpack.

Each maker returns one mesh with no materials: every face's material_index names one of its PARTS, and the build paints
each part as a plain colour in the person's cell of the picture (build_people_rocketbox.py paint_prop), but for the
phone's glass, which shows a lit screen (screen()).

People face -y, so their left is +x and their back is +y. The phone is made in its own frame (long side along y,
glass facing +z, centred); the headphones and the backpack are made where they sit on the body, from the body's
own vertices.
"""
from __future__ import annotations

import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

PARTS = {"phone": ("frame", "glass", "camera"), "headphones": ("band", "cups", "pads"),
         "backpack": ("body", "pocket", "straps")}
# Each person's colours, picked by number so the cast doesn't all carry the same thing
PHONE_FRAMES = ((0.06, 0.06, 0.07), (0.75, 0.75, 0.77), (0.16, 0.22, 0.36), (0.80, 0.66, 0.60), (0.92, 0.92, 0.90))
HEADPHONE_SHELLS = ((0.05, 0.05, 0.05), (0.90, 0.90, 0.88), (0.12, 0.15, 0.28), (0.45, 0.08, 0.08))
PACKS = ((0.10, 0.14, 0.28), (0.07, 0.07, 0.08), (0.36, 0.08, 0.10), (0.27, 0.30, 0.18), (0.40, 0.42, 0.45))

PHONE_M = (0.071, 0.147, 0.008)  # width, length, thickness: a 6.1 inch phone
PHONE_CORNER_M = 0.009
PHONE_BEZEL_M = 0.0025
PHONE_EDGE_M = 0.0035  # the rounded side's radius
# the camera bump on the back: its middle this far in from the +x and +y edges, its width, length and depth
PHONE_BUMP_M = (0.019, 0.020, 0.026, 0.028, 0.0016)
CUP = (0.040, 0.034, 0.026)  # radius at the pad, radius outside, depth: a shell that narrows outward
PAD = (0.040, 0.036, 0.014)
BAND = (0.028, 0.008)  # width, thickness
BAND_N = 3  # the band's superellipse power: 2 is a half ellipse, higher squarer
SIDES = 16  # round each cup and pad
EAR_ABOVE_HEAD_BONE_M = 0.035  # the ear's middle over the head bone's start, at the top of the neck
CLEAR_M = 0.004  # the band's gap over the hair
# How a part's strip of the picture is shared out (default: evenly); the phone's glass gets half, for its screen
SHARES = {"phone": (0.25, 0.5, 0.25), "backpack": (0.6, 0.25, 0.15)}
# A school daypack, width, depth, height (JanSport SuperBreak: 42 x 33 x 21 cm by its listings, e.g. altitude-sports.com), packed half full
PACK_M = (0.31, 0.17, 0.42)
POCKET_M = (0.24, 0.06, 0.19)
STRAP = (0.055, 0.012)  # width, thickness: padded straps
STRAP_OFF_M = 0.085  # from the spine to the middle of each strap, over the top of the shoulder
STRAP_SPREAD_M = 0.045  # how much further out each strap is at its lower end on the chest
UNDER_STRAP = (0.032, 0.007)  # width, thickness of the strap from the armpit to the pack's lower corner
UNDER_STEPS = 4  # points between each two of its corners, so it bends round the side instead of in angles


def colours(kind: str, i: int) -> list:
    """One colour per part of PARTS[kind], for person i."""
    if kind == "phone":
        frame = PHONE_FRAMES[i % len(PHONE_FRAMES)]
        return [frame, (0.015, 0.017, 0.022), tuple(c * 0.6 for c in frame)]
    if kind == "headphones":
        shell = HEADPHONE_SHELLS[i % len(HEADPHONE_SHELLS)]
        return [shell, shell, (0.10, 0.10, 0.10)]
    pack = PACKS[i % len(PACKS)]
    return [pack, tuple(c * 0.75 for c in pack), (0.05, 0.05, 0.05)]


def _new_faces(bm, before: set, part: int) -> None:
    for f in bm.faces:
        if f not in before:
            f.material_index = part


def _box(bm, centre, size, part: int, bevel: float = 0.0) -> None:
    before = set(bm.faces)
    verts = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(centre) @ Matrix.Diagonal((*size, 1)))["verts"]
    if bevel:
        edges = list({e for v in verts for e in v.link_edges})
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=2, affect="EDGES", profile=0.5)
    _new_faces(bm, before, part)


def _sweep(bm, points: list, side: Vector, width: float, thick: float, part: int) -> None:
    """A flat band along points: width along side, thickness across it, ends capped."""
    before = set(bm.faces)
    rings = []
    for k, p in enumerate(points):
        ahead = (points[min(k + 1, len(points) - 1)] - points[max(k - 1, 0)]).normalized()
        across = (side - ahead * side.dot(ahead)).normalized()
        up = ahead.cross(across)
        rings.append([bm.verts.new(p + across * a * width / 2 + up * b * thick / 2)
                      for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    for r0, r1 in zip(rings, rings[1:]):
        for j in range(4):
            bm.faces.new((r0[j], r0[(j + 1) % 4], r1[(j + 1) % 4], r1[j]))
    _new_faces(bm, before, part)


def _mesh(bm, name: str):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def phone(name: str):
    """A slab with rounded sides, its glass on +z a little inside the frame, and a camera bump on the back near the
    top (+y). Made centred, the long side along y."""
    w, length, t = PHONE_M
    r, e = PHONE_CORNER_M, PHONE_EDGE_M
    corners = ((w / 2 - r, length / 2 - r, 0), (-w / 2 + r, length / 2 - r, 90),
               (-w / 2 + r, -length / 2 + r, 180), (w / 2 - r, -length / 2 + r, 270))
    bm = bmesh.new()
    rings = []
    for a in (-90, -30, 30, 90):  # the side's profile, a half round from the back to the glass
        inset = e * (1 - math.cos(math.radians(a)))
        z = t / 2 * math.sin(math.radians(a))
        rings.append([bm.verts.new((cx + (r - inset) * math.cos(math.radians(a0 + d)),
                                    cy + (r - inset) * math.sin(math.radians(a0 + d)), z))
                      for cx, cy, a0 in corners for d in range(0, 91, 18)])
    n = len(rings[0])
    for low, high in zip(rings, rings[1:]):
        for k in range(n):
            bm.faces.new((low[k], low[(k + 1) % n], high[(k + 1) % n], high[k]))
    bm.faces.new(rings[0][::-1])
    glass = bm.faces.new(rings[-1])
    bmesh.ops.inset_individual(bm, faces=[glass], thickness=PHONE_BEZEL_M)  # the ring stays frame, the middle is glass
    _new_faces(bm, set(), 0)
    glass.material_index = 1
    ix, iy, bw, bl, depth = PHONE_BUMP_M
    _box(bm, Vector((w / 2 - ix, length / 2 - iy, -t / 2 - depth / 2)), (bw, bl, depth), 2)
    return _mesh(bm, name)


def screen(w: int, h: int, i: int) -> np.ndarray:
    """A phone's lit screen, w x h pixels (row 0 at the bottom): a feed of pictures and lines of text, light or dark."""
    dark = i % 3 == 0
    bg, ink = ((0.07, 0.08, 0.10), (0.70, 0.72, 0.76)) if dark else ((0.95, 0.95, 0.97), (0.40, 0.42, 0.46))
    px = np.ones((h, w, 4), dtype=np.float32)
    px[..., :3] = bg
    rows = np.random.default_rng(i)
    y = h - max(2, h // 24)
    px[y:, :, :3] = (0.2, 0.2, 0.22) if not dark else (0.0, 0.0, 0.0)  # the status bar
    y -= max(2, h // 32)
    m = max(1, w // 12)
    while y > h // 16:
        if rows.random() < 0.4:  # a picture
            tall = h // 5
            px[max(0, y - tall):y, m:w - m, :3] = rows.uniform(0.25, 0.85, 3)
            y -= tall + max(1, h // 48)
        else:  # a few lines of text
            for _ in range(rows.integers(1, 4)):
                px[max(0, y - max(1, h // 64)):y, m:m + int((w - 2 * m) * rows.uniform(0.4, 1.0)), :3] = ink
                y -= max(2, h // 24)
            y -= max(1, h // 48)
    return px


def _cups_x(bm, centre, radii: tuple, side: int, part: int) -> None:
    """A round cup on the x axis, radii (at the ear, outside, depth), narrowing away from the head."""
    before = set(bm.faces)
    r_in, r_out, depth = radii
    turn = Matrix.Translation(centre) @ Matrix.Rotation(side * math.pi / 2, 4, "Y")  # the cone's +z away from the head
    bmesh.ops.create_cone(bm, cap_ends=True, segments=SIDES, radius1=r_in, radius2=r_out, depth=depth, matrix=turn)
    _new_faces(bm, before, part)


def _ear(skin: np.ndarray, ear_z: float, side: int) -> tuple:
    """(x, y) of the outermost skin at ear height on one side: the ear itself."""
    band = skin[np.abs(skin[:, 2] - ear_z) < 0.015]
    k = band[:, 0].argmax() if side > 0 else band[:, 0].argmin()
    return float(band[k, 0]), float(band[k, 1])


def headphones(name: str, skin: np.ndarray, head: np.ndarray, ear_z: float):
    """A cup with a pad on each ear and a band over the crown, just clear of the hair.
    skin: rest positions of the head's skin (no hair); head: of everything the head bone moves, hair too;
    ear_z: the height of the ears."""
    bm = bmesh.new()
    sides = {}
    for side in (1, -1):
        x, y = _ear(skin, ear_z, side)
        _cups_x(bm, Vector((x + side * PAD[2] / 2, y, ear_z)), PAD, side, 2)
        _cups_x(bm, Vector((x + side * (PAD[2] + CUP[2] / 2), y, ear_z)), CUP, side, 1)
        sides[side] = (x + side * (PAD[2] + CUP[2] + BAND[1] / 2), y)
    (xl, yl), (xr, yr) = sides[1], sides[-1]
    cx, y = (xl + xr) / 2, (yl + yr) / 2
    half = (xl - xr) / 2
    # The arc is half a superellipse from cup to cup (|dx/half|^n + |dz/high|^n = 1), its sides rising steeply from the
    # cups as a real band's do, just high enough to clear the hair under it: a point dx across and dz up from the ears'
    # middle is under it when high >= dz / (1 - |dx/half|^n)^(1/n). Points near the cups are left to them, and a stray
    # strand or two (the top 2%) may poke through. A half ellipse (n = 2) let hair near the cups lift it 9 cm over
    # person05's head, so the top also never goes higher than the hair's top and the gap: hair at the sides
    # then goes under the band, pressed down as real headphones press it.
    near = head[np.abs(head[:, 1] - y) < BAND[0]] - (cx, 0, ear_z)
    near = near[(np.abs(near[:, 0]) < 0.85 * half) & (near[:, 2] > 0)]
    over = near[:, 2] / (1 - np.abs(near[:, 0] / half) ** BAND_N) ** (1 / BAND_N)
    gap = CLEAR_M + BAND[1] / 2
    high = min(float(np.percentile(over, 98)), float(near[:, 2].max())) + gap if len(over) else half
    arc = [Vector((cx + half * math.copysign(abs(math.cos(a)) ** (2 / BAND_N), math.cos(a)), y,
                   ear_z + high * math.sin(a) ** (2 / BAND_N))) for a in np.linspace(0, math.pi, 25)]
    _sweep(bm, arc, Vector((0, 1, 0)), BAND[0], BAND[1], 0)
    return _mesh(bm, name)


def _loft(bm, rings: list, part: int) -> None:
    """Close a stack of rings (lists of points, bottom to top, the same count each) into one shell, each end a fan
    round its middle."""
    before = set(bm.faces)
    vs = [[bm.verts.new(p) for p in ring] for ring in rings]
    n = len(vs[0])
    for low, high in zip(vs, vs[1:]):
        for k in range(n):
            bm.faces.new((low[k], low[(k + 1) % n], high[(k + 1) % n], high[k]))
    for ring, flip in ((vs[0], True), (vs[-1], False)):
        mid = bm.verts.new(sum((v.co for v in ring), Vector()) / n)
        for k in range(n):
            a, b = ring[k], ring[(k + 1) % n]
            bm.faces.new((b, a, mid) if flip else (a, b, mid))
    _new_faces(bm, before, part)


def _pillow(cx: float, y0: float, z0: float, size: tuple, around: int, bulge: float) -> list:
    """The rings of a padded bag from its back panel at y0 outward (+y) and from z0 up: a rounded oblong in plan, flat
    against what it lies on and rounder on its outer face, fuller in the middle than at the ends, narrowing a little
    toward a domed top. size: width, depth, height."""
    w, d, h = size
    profile = [(0.0, 0.80), (0.025, 0.96)] + [(f, 1.0) for f in (0.12, 0.3, 0.48, 0.66)]
    profile += [(0.78 + 0.22 * math.sin(math.radians(a)), math.cos(math.radians(a))) for a in (20, 42, 62, 80)]
    rings = []
    for f, scale in profile:
        width = w * (1 - 0.10 * f) * scale
        depth = d * (1 - bulge + bulge * math.sin(math.pi * min(f / 0.78, 1.0))) * max(scale, 0.35)
        ring = []
        for k in range(around):
            a = 2 * math.pi * k / around
            c, s = math.cos(a), math.sin(a)
            n = 2.4 if s > 0 else 6.0  # the outer face rounder, the back panel nearly flat
            x = width / 2 * math.copysign(abs(c) ** (2 / n), c)
            y = depth / 2 * (1 + math.copysign(abs(s) ** (2 / n), s))
            ring.append(Vector((cx + x, y0 + y, z0 + f * h)))
        rings.append(ring)
    return rings


def _rounded(points: list, steps: int) -> list:
    """The points, with steps more between each two on a Catmull-Rom curve through them."""
    ends = [points[0], *points, points[-1]]
    out = []
    for k in range(1, len(ends) - 2):
        p0, p1, p2, p3 = ends[k - 1:k + 3]
        for j in range(steps + 1):
            t = j / (steps + 1)
            out.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (3 * p1 - p0 - 3 * p2 + p3) * t * t * t))
    return [*out, points[-1]]


def backpack(name: str, chest: np.ndarray, back_y: float, reach, back_at=None):
    """A padded daypack against the back, its top a little under the shoulders: a domed main bag, a front pocket, a
    haul loop, and two shoulder straps that lie on the body, from the top of the pack, over each shoulder and down
    the chest, then under the arm to the pack's lower corner. chest: the chest's rest vertices; back_y: where its
    back is; reach(origin, direction): how far a ray from inside the body runs to the skin of the torso and
    shoulders, or None; back_at(z): where the back is at height z, so the bag follows it in toward the waist."""
    lo, hi = chest.min(0), chest.max(0)
    cx, mid_z = (lo[0] + hi[0]) / 2, (lo[2] + hi[2]) / 2
    cy = float(np.median(chest[:, 1]))
    up, t = Vector((0, 0, 1)), STRAP[1] / 2 + 0.004  # the strap's middle, off the skin
    tops = {s: reach(Vector((cx + s * STRAP_OFF_M, cy, mid_z)), up) for s in (1, -1)}
    top_z = mid_z + min(d for d in tops.values() if d is not None)  # the lower shoulder, where the straps go over
    w, d, h = PACK_M
    y0 = back_y + 0.006
    pack_top = top_z - 0.05
    z0 = pack_top - h
    bm = bmesh.new()
    _loft(bm, _pillow(cx, y0, z0, (w, d, h), 20, 0.25), 0)
    pw, pd, ph = POCKET_M
    _loft(bm, _pillow(cx, y0 + d * 0.86, z0 + 0.05, (pw, pd, ph), 14, 0.2), 1)
    loop = [Vector((cx + dx, y0 + 0.03, pack_top - 0.01 + lift)) for dx, lift in ((-0.035, 0), (-0.02, 0.03), (0, 0.038), (0.02, 0.03), (0.035, 0))]
    _sweep(bm, loop, Vector((0, 1, 0)), 0.022, 0.006, 2)

    def lean(z: float) -> float:
        """How far in from back_y the back is at height z: the bag comes in with it."""
        return min(0.0, back_at(z) - back_y) if back_at else 0.0

    for v in bm.verts:
        v.co.y += lean(v.co.z)
    for s in (1, -1):
        x = cx + s * STRAP_OFF_M
        path = [Vector((x, y0 + 0.02 + lean(pack_top - 0.04), pack_top - 0.04))]
        for a in range(20, 261, 10):  # degrees from the back (+y), up over the shoulder (+z), down the chest (-y)
            # down the chest the strap leans out toward the armpit, as a worn pack's straps do
            xa = x + s * STRAP_SPREAD_M * max(0.0, (a - 100) / 160)
            centre = Vector((xa, cy, top_z - 0.12))
            ray = Vector((0, math.cos(math.radians(a)), math.sin(math.radians(a))))
            far = reach(centre, ray)
            if far is None:
                continue
            p = centre + ray * (far + t)
            if p.z > mid_z - 0.11 and (p.y < y0 or p.z > pack_top - 0.02):
                path.append(p)
        _sweep(bm, path, Vector((1, 0, 0)), STRAP[0], STRAP[1], 2)
        end = path[-1]
        side = cx + s * (np.abs(chest[:, 0] - cx).max() - 0.02)
        corner = y0 + 0.02 + lean(z0 + 0.07)
        under = [end, Vector((end.x + s * 0.02, end.y + 0.01, end.z - 0.03)),
                 Vector((side, (end.y + corner) / 2, mid_z - 0.06)), Vector((cx + s * (w / 2 - 0.03), corner, z0 + 0.07))]
        _sweep(bm, _rounded(under, UNDER_STEPS), Vector((0, 0, 1)), *UNDER_STRAP, 2)
    obj = _mesh(bm, name)
    obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))
    return obj


def pack_texture(w: int, h: int, colour: tuple, part: int, i: int) -> np.ndarray:
    """A pack part's picture, w x h pixels (row 0 at the bottom), the part seen from behind as its UVs lay it (x across,
    z up): woven fabric, darker toward the edges and the bottom, a piped seam round the edge, and on the main bag the
    zip that runs over its top, on the pocket the zip across its top with a pull."""
    rng = np.random.default_rng(1000 + 7 * i + part)
    v, u = np.mgrid[0:h, 0:w]
    u, v = (u + 0.5) / w, (v + 0.5) / h
    weave = 0.03 * np.sign(np.sin(u * w * 1.6) * np.sin(v * h * 1.6)) + rng.normal(0, 0.025, (h, w))
    edge = np.minimum(np.minimum(u, 1 - u), np.minimum(v, 1 - v))
    shade = (0.78 + 0.22 * np.clip(edge / 0.12, 0, 1)) * (0.9 + 0.1 * np.clip(v / 0.15, 0, 1)) * (1 + weave)
    if part < 2:
        shade = np.where(np.abs(edge - 0.035) < 1.2 / min(w, h), shade * 0.7, shade)  # piping
    if part == 0:  # the zip round the top: half an ellipse over the bag's upper half
        r = np.hypot((u - 0.5) / 0.40, (v - 0.55) / 0.36)
        zip_ = (np.abs(r - 1) * 0.36 * h < 1.3) & (v > 0.55)
        shade = np.where(zip_, 0.45 * (1 + 0.25 * (np.floor(u * w + v * h) % 2)), shade)
    if part == 1:  # the pocket's zip and its pull
        zip_ = np.abs(v - 0.86) * h < 1.3
        shade = np.where(zip_, 0.45, shade)
        pull = (np.abs(u - 0.72) * w < 2.5) & (v < 0.86) & (v > 0.86 - 10 / h)
        rgb = np.dstack([np.clip(np.array(colour)[k] * shade, 0, 1) for k in range(3)])
        rgb[pull] = (0.55, 0.55, 0.57)
        return np.dstack([rgb, np.ones((h, w))])
    rgb = np.dstack([np.clip(np.array(colour)[k] * shade, 0, 1) for k in range(3)])
    return np.dstack([rgb, np.ones((h, w))])
