"""Shared pieces of the D car's operator cab: where things are, its texture atlas and
materials, and small modelling helpers.

Imported by fotf_d_cab.py (the shell, windows, ceiling and back wall) and fotf_d_cab_console.py
(the desk, displays, controls and seat); nothing here runs on its own. Where the layout comes
from is in the header of fotf_d_cab.py.

What it writes: data/train/tex/cab.png (the atlas: colour swatches and small drawn pictures
such as the speaker grille, the radio face and the sign by the windshield) and
data/train/tex/cab_fabric.png (the seat fabric, a small tile that repeats).

Blender frame as for the whole car: x = the car's left, y = toward the rear, z = up, origin on
the track centreline at top of rail under the nose face.
"""
from __future__ import annotations

import math
from contextlib import contextmanager

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from fotf_d_nose import CENTRE_HALF, CREASE, RAKE_Z0, STEP_W, nose_depth
from fotf_layout import SHELL
from fotf_paint import Sheet, ellipse, outline, path, word
from fotf_paint import box as patch
from fotf_parts import WORK, Car, add_cyl, principled, prism, write_image
from fotf_saloon_parts import CELL, INSET, Painter, round_sides

# ---------------------------------------------------------------- layout (metres)
# Operator eye (x, y, z): centred on the right-hand windshield (its glass spans |x| 0.49 to
# 1.30), 0.84 m behind the nose face, about 0.7 m behind the glass, and 2.24 m above the
# rail (0.99 m floor [PUB] plus a 1.25 m seated eye height). The simulator's CAR.eye.
EYE = (-0.86, 0.84, 2.24)
CAB_HALF = 1.42  # inside half width of the cab, clear of the 1.46 to 1.56 m shell
CAB_CEILING, CAB_BACK = 2.94, 2.40  # the back wall stands 2.4 m behind the nose face
LINING = SHELL + 0.015  # the lining's front face sits this far behind the nose surface
LINING_THICK = 0.02
LINING_BACK = LINING + LINING_THICK  # where cab parts may start
DESK_TOP = 1.745  # 0.755 m above the floor, a usual desk height for a seated operator
CONSOLE_LEFT = -0.50  # the console's end beside the centre door (its frame is at |x| 0.44)

# ---------------------------------------------------------------- atlas
# sRGB swatches. [VIDEO] BART, YouTube OBm9mtqV8xE (2025), 46 s: walls, housing and desk are one light
# grey. They are a touch cool here because the lamp adds the warmth: in the baked cab a wall of
# (206, 209, 211) reaches the screen as (206, 207, 197), but (208, 209, 208) as (202, 200, 184), beige.
ATLAS_PX = 512
SWATCHES = {
    "wall": (206, 209, 211), "ceiling": (217, 220, 222), "console": (203, 207, 209), "console_dark": (166, 171, 175),
    "edge": (34, 32, 31), "bezel": (30, 32, 35), "black": (17, 18, 20), "rubber": (25, 25, 26),
    "metal": (176, 179, 180), "steel_dark": (96, 98, 101), "floor": (62, 61, 59), "seat_shell": (38, 42, 45),
    "red": (204, 32, 28), "green": (30, 138, 84), "recess": (133, 133, 131), "yellow": (238, 206, 64),
    "white": (236, 239, 240), "blind": (76, 84, 94), "steel_bright": (224, 225, 223), "key_green": (22, 88, 60),
    "lit_red": (235, 40, 26), "lit_green": (28, 176, 92), "lit_amber": (255, 176, 70), "lit_white": (255, 250, 240),
    "extinguisher": (178, 24, 22), "diffuser": (232, 235, 236), "housing": (198, 201, 203), "lit_blue": (70, 140, 240),
    "cap_red": (140, 24, 20), "plastic": (76, 75, 72), "breaker": (28, 118, 186), "orange": (226, 112, 22),
}
# Pictures below the swatch rows: (x0, y0, x1, y1) in atlas pixels.
BOXES = {
    "sign": (0, 256, 112, 496),  # the no-phones notice beside the windshield
    "ribbed": (96, 64, 224, 128),  # ribbed aluminium plate under the keypad
    "speaker": (224, 64, 288, 128),  # perforated speaker grille
    "vent": (288, 64, 416, 96),  # slotted air outlet
    "door_panel": (336, 96, 416, 160),  # door control legends
    "breakers": (160, 144, 288, 192),  # row of circuit breakers
    "handset": (128, 256, 192, 448),  # the radio handset's face: display over a keypad
    "paint": (192, 192, 392, 392),  # the walls' paint, a little uneven (weather_walls)
    "breaker_row": (192, 392, 444, 432),  # the wall behind the seat: one row of circuit breakers
    "breaker_label": (192, 432, 444, 456),  # and the steel strip under it; its names are fotf_d_cab_desk.STRIPS
    "brushed": (192, 456, 320, 512),  # brushed steel plate
    "marks": (416, 144, 480, 160),  # two lines of small print
}
BREAKERS = 24  # in a row of the breaker wall, counted on the photo as well as its blur allows
PAINT_SPAN = 2.95  # metres along a wall the picture "paint" covers; its height is floor to ceiling
SLOTS = ["cab_lit", "cab_gloss", "cab_metal", "cab_glow", "cab_fabric"]
LIT, GLOSS, METAL, GLOW, FABRIC = range(len(SLOTS))


def _region(img: np.ndarray, name: str) -> np.ndarray:
    x0, y0, x1, y1 = BOXES[name]
    return img[y0:y1, x0:x1]


def _draw_pictures(img: np.ndarray, col: dict) -> None:
    rng = np.random.default_rng(11)
    yy, xx = np.mgrid[0:img.shape[0], 0:img.shape[1]]

    _region(img, "sign")[:] = phone_sign(col)
    _region(img, "handset")[:] = handset_face(col)

    r = _region(img, "ribbed")  # [PHOTO] mockup: diagonal ribs under the green keys
    h, w = r.shape[:2]
    ry, rx = np.mgrid[0:h, 0:w]
    rib = ((rx + 0.5 * ry) % 10) < 4
    r[:] = col["metal"] * (0.82 + 0.25 * rib[..., None]) + rng.normal(0, 0.01, (h, w, 1))

    g = _region(img, "speaker")  # [PHOTO] mockup: the speaker grille in the cabinet front
    g[:] = col["console"]
    gy, gx = np.mgrid[0:64, 0:64]
    g[((gx % 6) < 3) & ((gy % 6) < 3) & ((gx // 6 + gy // 6) % 2 == 0)] = col["bezel"]

    v = _region(img, "vent")
    v[:] = col["ceiling"]
    for x in range(4, v.shape[1] - 4, 8):
        v[6:-6, x:x + 4] = col["bezel"]

    dp = _region(img, "door_panel")  # door controls: grey face, legends under three buttons
    dp[:] = col["console_dark"]
    for x in (8, 32, 56):
        dp[44:48, x:x + 16] = col["white"]
    dp[54:58, 8:72] = col["yellow"]

    b = _region(img, "breakers")
    b[:] = col["console_dark"]
    for x in range(4, b.shape[1] - 8, 12):
        b[8:40, x:x + 9] = col["breaker"]
        b[12:18, x + 2:x + 7] = col["white"]
    b[0:5], b[-5:] = col["steel_dark"], col["steel_dark"]
    _draw_breaker_wall(img, col, rng)
    _region(img, "paint")[:] = wall_paint(col["wall"], rng)


def _draw_breaker_wall(img: np.ndarray, col: dict, rng: np.random.Generator) -> None:
    """[PHOTO] SF Chronicle, 18 March 2019, hdnux17095128 ("several dozen blue circuit-breaker
    switches"): blue breakers side by side between two lines of steel terminal screws, and under
    each row a steel strip engraved with their names."""
    b = _region(img, "breaker_row")
    b[:] = col["steel_dark"] * 0.7
    step = b.shape[1] / BREAKERS
    for k in range(BREAKERS):
        x = round(k * step)
        b[7:33, x + 1:x + 10] = col["breaker"]
        b[7:33, x + 1:x + 2] = col["breaker"] * 0.6
        b[15:25, x + 3:x + 8] = col["black"]
        b[1:6, x + 3:x + 8] = b[34:39, x + 3:x + 8] = col["metal"]
        b[3:4, x + 4:x + 7] = b[36:37, x + 4:x + 7] = col["bezel"]
    for name in ("brushed", "breaker_label", "marks"):
        m = _region(img, name)
        grain = rng.normal(0, 1, m.shape[:2] + (1,))
        if name == "breaker_label":  # drawn large, so the grain runs the whole strip: short strokes look like stains
            grain = np.repeat(grain[:, :1] * 0.3, m.shape[1], 1)
        m[:] = col["metal"] * (1 + 0.05 * (grain + np.roll(grain, 1, 1) + np.roll(grain, 2, 1) + np.roll(grain, 3, 1)) / 2)
    m = _region(img, "marks")
    m[:] = col["wall"]
    m[2:6, 6:58] = m[9:13, 14:50] = col["steel_dark"]


def wall_paint(colour: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """The walls' paint: soft patches a hand wide and wider, a fine
    grain, and a little more wear toward the floor. Every wall shows the same picture."""
    x0, y0, x1, y1 = BOXES["paint"]
    n = x1 - x0
    at = np.linspace(0, 1, n)
    tone = np.zeros((n, n))
    for cells, strength in ((6, 0.017), (17, 0.010), (45, 0.005)):
        grid, knots = rng.normal(0, 1, (cells, cells)), np.linspace(0, 1, cells)
        wide = np.array([np.interp(at, knots, row) for row in grid])
        tone += strength * np.array([np.interp(at, knots, wide[:, k]) for k in range(n)]).T
    tone += rng.normal(0, 0.005, (n, n))
    tone -= 0.07 * np.clip((at[:, None] - 0.82) / 0.18, 0, 1)  # rows run from the ceiling to the floor
    return colour * (1 + tone[..., None])


def phone_sign(col: dict) -> np.ndarray:
    """[VIDEO] BART, YouTube OBm9mtqV8xE (2025), 46 s: a tall white card with a black edge, a red
    ring over a telephone, a music player and a tablet, and five lines of text. Nothing may stand
    in the outer INSET pixels: the wall shows the card without them."""
    x0, y0, x1, y1 = BOXES["sign"]
    s = Sheet(0, x1 - x0, 0, y1 - y0, 1.0)
    s.img[:] = col["white"]
    e = INSET + 1.25
    s.fill(outline(e, s.w - e, e, s.h - e, 2.5), col["black"])
    s.fill(patch(26, 50, 172, 200, 3), col["black"])  # the music player
    s.fill(patch(28.5, 47.5, 174.5, 197.5, 2), col["white"])
    s.fill(ellipse(38, 183, 6), col["black"])
    s.fill(ellipse(38, 183, 2.5), col["white"])
    s.fill(patch(66, 86, 164, 206, 3), col["black"])  # the telephone
    s.fill(patch(69, 83, 190, 202), col["white"])
    for k in range(9):
        s.fill(patch(69 + 5 * (k % 3), 72.5 + 5 * (k % 3), 168 + 7 * (k // 3), 172 + 7 * (k // 3)), col["white"])
    s.fill(patch(34, 76, 137, 164, 3), col["black"])  # the tablet
    s.fill(patch(37, 73, 141, 161), col["white"])
    ring, hole = ellipse(56, 176, 45), ellipse(56, 176, 37.5)
    s.fill(lambda x, z: ring(x, z) & ~hole(x, z), col["red"])
    s.fill(path([(27, 205), (85, 147)], 7.5), col["red"])
    for k, words in enumerate(("Use of personal", "electronic devices", "prohibited while", "operating this", "vehicle")):
        tail = 3.0 if set("pgjqy") & set(words) else 0.0  # the letters that hang below the line
        size = 11.5 + tail
        width = min(0.9 * word(words, 0, 0, size)[1], s.w - 24)  # clear of the border
        s.fill(word(words, (s.w - width) / 2, 103 - 21 * k - tail, size, width, 0.012)[0], col["black"], (4, s.w - 4, 94 - 21 * k, 122 - 21 * k))
    return s.img


def handset_face(col: dict) -> np.ndarray:
    """[VIDEO] the same frame: a grey display at the top, a silver navigation key under it, and
    twelve round pale keys."""
    x0, y0, x1, y1 = BOXES["handset"]
    s = Sheet(0, x1 - x0, 0, y1 - y0, 1.0)
    s.img[:] = col["black"]
    s.fill(patch(10, 54, 112, 166, 4), col["steel_dark"])
    s.fill(patch(13, 51, 118, 160), np.array((0.30, 0.36, 0.34)))
    for z in (148, 136):
        s.fill(patch(17, 44, z, z + 4), np.array((0.62, 0.70, 0.64)))
    s.fill(ellipse(32, 92, 20, 15), col["metal"])
    s.fill(ellipse(32, 92, 8, 6), col["bezel"])
    for k in range(12):
        s.fill(ellipse(14 + 18 * (k % 3), 64 - 15 * (k // 3), 7, 5), col["white"])
    return s.img


def atlas_image() -> bpy.types.Image:
    """cab.png: the swatches in 32 px squares along the top, then the drawn pictures. PNG keeps
    the flat swatches exact (JPEG would bleed between neighbouring colours)."""
    img = np.zeros((ATLAS_PX, ATLAS_PX, 3))
    col = {k: np.array(v) / 255.0 for k, v in SWATCHES.items()}
    per_row = ATLAS_PX // CELL
    assert len(SWATCHES) <= 2 * per_row, "the swatches no longer fit in two rows above the pictures"
    for i, name in enumerate(SWATCHES):
        r, c = divmod(i, per_row)
        img[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL] = col[name]
    _draw_pictures(img, col)
    return write_image(np.clip(img, 0, 1), WORK / "tex" / "cab.png")


def fabric_image() -> bpy.types.Image:
    """cab_fabric.png: the seat's dark teal moquette with a fine rib ([VIDEO] BART, YouTube
    OBm9mtqV8xE, 2025, 46 s; the same teal in flickr_30323745672). One tile is FABRIC_TILE metres
    square; it repeats."""
    rng = np.random.default_rng(5)
    px = 64
    yy, xx = np.mgrid[0:px, 0:px]
    rib = 0.86 + 0.24 * ((xx + (yy // 4 % 2) * 2) % 4 < 2)
    img = np.array((44, 70, 78)) / 255.0 * rib[..., None] * (1 + rng.normal(0, 0.07, (px, px, 1)))
    return write_image(np.clip(img, 0, 1), WORK / "tex" / "cab_fabric.png")


FABRIC_TILE = 0.12


def add_materials(car: Car) -> None:
    """The cab's body materials, all on the atlas except the fabric. Roughness and metalness by
    the kind of surface: matt moulded plastic, glossier screen bezels and keys, brushed metal.
    Metal stays half dielectric so its baked light (a diffuse bake) is not black."""
    atlas, fabric = atlas_image(), fabric_image()
    for image in (atlas, fabric):
        image.alpha_mode = "NONE"

    def textured(name: str, image: bpy.types.Image, metallic: float, roughness: float, glow: float = 0.0):
        mat = bpy.data.materials.new(f"fotf_{name}")
        bsdf = principled(mat)
        bsdf.inputs["Metallic"].default_value, bsdf.inputs["Roughness"].default_value = metallic, roughness
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = image
        if glow:
            bsdf.inputs["Base Color"].default_value = (0.02, 0.02, 0.02, 1)
            mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = glow
        else:
            mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        mat.use_backface_culling = True
        return mat

    labels = textured("cab_labels", bpy.data.images.load(str(WORK / "tex" / "cab_labels.png"), check_existing=True), 0.0, 0.5)
    tex = next(n for n in labels.node_tree.nodes if n.type == "TEX_IMAGE")
    labels.node_tree.links.new(tex.outputs["Alpha"], principled(labels).inputs["Alpha"])
    methods = [i.identifier for i in labels.bl_rna.properties["surface_render_method"].enum_items]
    labels.surface_render_method = next(m for m in methods if m.startswith("BLEND"))
    car.mats["cab_labels"] = labels
    car.mats.update(cab_lit=textured("cab_lit", atlas, 0.0, 0.62), cab_gloss=textured("cab_gloss", atlas, 0.0, 0.32),
                    cab_metal=textured("cab_metal", atlas, 0.45, 0.38), cab_glow=textured("cab_glow", atlas, 0.0, 0.5, 1.5),
                    cab_fabric=textured("cab_fabric", fabric, 0.0, 0.95))


# ---------------------------------------------------------------- helpers

def painter() -> Painter:
    return Painter(SWATCHES, BOXES, ATLAS_PX)


@contextmanager
def placed(pt: Painter, matrix: Matrix):
    """Everything added inside the `with` block is built at the origin and then moved by matrix."""
    start = pt.mark()
    yield
    verts = list({v for f in pt.new_faces(start) for v in f.verts})
    bmesh.ops.transform(pt.bm, matrix=matrix, verts=verts)


def box(pt: Painter, lo, hi, mat: int, swatch: str, bevel: float = 0.004, segments: int = 1) -> None:
    """A box from lo to hi with its edges bevelled."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    pt.moulding([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], "XZ", y0, y1, mat, swatch, bevel, segments)


def cyl(pt: Painter, centre, r: float, depth: float, axis: str, mat: int, swatch: str, *, r2: float | None = None) -> None:
    start = pt.mark()
    add_cyl(pt.bm, centre, r, depth, axis, mat, round_sides(max(r, r2 or 0)), r2)
    pt.paint(start, swatch, mat)


def lathe(pt: Painter, centre, profile: list, mat: int, swatch: str) -> None:
    """A round knob, cup or button standing on `centre`: `profile` is (radius, height) from the foot outside, over the top, to
    the inside."""
    x, y, z = centre
    n = round_sides(max(r for r, _ in profile))
    pt.loft([[Vector((x + r * math.cos(a), y + r * math.sin(a), z + h)) for a in np.linspace(0, 2 * math.pi, n, endpoint=False)] for r, h in profile], mat, swatch)


def fabric_uv(pt: Painter, start: set) -> None:
    """Box-project the faces added since `start` onto the repeating fabric tile."""
    for f in pt.new_faces(start):
        f.material_index = FABRIC
        n = f.normal
        a, b = (1, 2) if abs(n.x) >= max(abs(n.y), abs(n.z)) else (0, 2) if abs(n.y) >= abs(n.z) else (0, 1)
        for loop in f.loops:
            loop[pt.uv].uv = (loop.vert.co[a] / FABRIC_TILE, loop.vert.co[b] / FABRIC_TILE)


def swatch_uv(name: str) -> tuple[float, float]:
    r, c = divmod(list(SWATCHES).index(name), ATLAS_PX // CELL)
    return (c + 0.5) * CELL / ATLAS_PX, 1 - (r + 0.5) * CELL / ATLAS_PX


def weather_walls(mesh: bpy.types.Mesh) -> None:
    """Give every face painted plain wall, console or housing grey its part of the picture "paint"
    instead, by where it is in the cab: along the wall and up it. [VIDEO] OBm9mtqV8xE: they are all
    the same paint, and it is not quite even."""
    n = len(mesh.loops)
    uv, vert, face = np.zeros(n * 2, np.float32), np.zeros(n, np.int32), np.zeros(len(mesh.polygons) * 3, np.float32)
    co = np.zeros(len(mesh.vertices) * 3, np.float32)
    mesh.uv_layers[0].data.foreach_get("uv", uv)
    mesh.loops.foreach_get("vertex_index", vert)
    mesh.polygons.foreach_get("normal", face)
    mesh.vertices.foreach_get("co", co)
    uv, at = uv.reshape(-1, 2), co.reshape(-1, 3)[vert]
    normal = np.abs(face.reshape(-1, 3))[np.repeat(np.arange(len(mesh.polygons)), [p.loop_total for p in mesh.polygons])]
    plain = np.any([np.abs(uv - swatch_uv(s)).max(axis=1) < 1e-4 for s in ("wall", "console", "housing")], axis=0)
    side, level = normal.argmax(axis=1) == 0, normal.argmax(axis=1) == 2
    along = np.where(side, at[:, 1], at[:, 0] + CAB_HALF + 0.04)
    up = np.where(level, 0.25 + 0.3 * at[:, 1], (at[:, 2] - 0.95) / 2.0)  # 0 floor to 1 ceiling; a level face skips the worn foot
    x0, y0, x1, y1 = BOXES["paint"]
    size = x1 - x0 - 6
    u = (x0 + 3 + size * np.clip(along / PAINT_SPAN, 0, 1)) / ATLAS_PX
    v = 1 - (y1 - 3 - size * np.clip(up, 0, 1)) / ATLAS_PX
    uv[plain] = np.stack([u, v], axis=1)[plain]
    mesh.uv_layers[0].data.foreach_set("uv", uv.ravel())


def brushed(pt: Painter, start: set) -> None:
    """Brushed steel on the faces added since `start`: the grain runs along the longer side."""
    faces = pt.new_faces(start)
    pts = np.array([v.co for f in faces for v in f.verts])
    lo, span = pts.min(0), np.maximum(np.ptp(pts, axis=0), 1e-4)
    a, b = sorted(np.argsort(span)[1:], key=lambda k: -span[k])
    x0, y0, x1, y1 = BOXES["brushed"]
    for f in faces:
        f.material_index = METAL
        for loop in f.loops:
            p = loop.vert.co
            loop[pt.uv].uv = ((x0 + 3 + (x1 - x0 - 6) * (p[a] - lo[a]) / span[a]) / ATLAS_PX,
                              1 - (y0 + 3 + (y1 - y0 - 6) * (p[b] - lo[b]) / span[b]) / ATLAS_PX)


def steel_plate(pt: Painter, lo, hi, bevel: float = 0.001) -> None:
    start = pt.mark()
    box(pt, lo, hi, METAL, "metal", bevel)
    brushed(pt, start)


def coil(pt: Painter, line: list, radius: float, wire: float, turns: int, steps: int = 9) -> list:
    """A telephone cord wound about `line`, a path in a plane of constant x. Returns its points."""
    path = [Vector(p) for p in line]
    at = np.cumsum([0.0] + [(b - a).length for a, b in zip(path[:-1], path[1:])])
    xyz = np.array(path)
    middle = np.stack([np.interp(np.linspace(0, at[-1], turns * steps + 1), at, xyz[:, k]) for k in range(3)], axis=1)
    way = np.gradient(middle, axis=0)
    across = np.cross(way / np.linalg.norm(way, axis=1, keepdims=True), (1.0, 0.0, 0.0))
    t = 2 * math.pi * np.arange(len(middle)) / steps
    points = middle + radius * (np.cos(t)[:, None] * np.array((1.0, 0.0, 0.0)) + np.sin(t)[:, None] * across)
    pt.tube([Vector(p) for p in points], wire, GLOSS, "black", 5, bend=None)
    return [Vector(p) for p in points]


def decal(pt: Painter, centre, right, up, w: float, h: float, mat: int, box_name: str) -> None:
    """A flat picture from the atlas, w by h metres, centred at `centre`, its picture's x along
    `right` and y along `up`; it faces right x up."""
    c, r, u = (np.array(v, float) for v in (centre, right, up))
    corners = [c - r * w / 2 - u * h / 2, c + r * w / 2 - u * h / 2, c + r * w / 2 + u * h / 2, c - r * w / 2 + u * h / 2]
    face = pt.bm.faces.new([pt.bm.verts.new(tuple(p)) for p in corners])
    face.material_index = mat
    pt.picture(face, box_name, [(0, 0), (1, 0), (1, 1), (0, 1)])


def nose_grid_solid(pt: Painter, x0: float, x1: float, z0: float, z1: float, offset: float, thick: float,
                    mat: int, swatch: str, step: float = 0.5) -> None:
    """A thin closed slab following the nose surface: its front face is `offset` behind the
    surface, and it is `thick` deep. The surface is flat between the facet edges and the
    rake's start, which always get vertices, so a coarse `step` follows it exactly."""
    start = pt.mark()
    bm = pt.bm
    xs = np.linspace(x0, x1, max(1, math.ceil((x1 - x0) / step)) + 1)
    breaks = [b for c in (CENTRE_HALF, CENTRE_HALF + STEP_W, CREASE) for b in (c, -c) if x0 < b < x1]
    xs = np.unique(np.concatenate([xs, breaks]))  # vertices on the facet edges, so the slab follows them
    zs = np.linspace(z0, z1, max(1, math.ceil((z1 - z0) / step)) + 1)
    zs = np.unique(np.concatenate([zs, [RAKE_Z0] if z0 < RAKE_Z0 < z1 else []]))  # the windshield's rake starts here
    grid = [[bm.verts.new((float(x), float(nose_depth(x, z)) + offset, float(z))) for x in xs] for z in zs]
    faces = [bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
             for j in range(len(zs) - 1) for i in range(len(xs) - 1)]
    geom = bmesh.ops.extrude_face_region(bm, geom=faces)["geom"]
    bmesh.ops.translate(bm, verts=[g for g in geom if isinstance(g, bmesh.types.BMVert)], vec=(0, thick, 0))
    bmesh.ops.recalc_face_normals(bm, faces=pt.new_faces(start))
    pt.paint(start, swatch, mat)


def nose_ring(pt: Painter, outer: list, inner: list, offset: float, thick: float, mat: int, swatch: str) -> None:
    """The band between two (lat, z) outlines on the nose surface, `offset` behind it and
    `thick` deep: a window gasket or trim seen from inside. Long edges get extra points so the
    band bends with the facets and the rake."""
    start = pt.mark()
    bm = pt.bm

    def ring(points):
        dense = []
        for i, p in enumerate(points):
            q = points[(i + 1) % len(points)]
            n = max(1, math.ceil(math.dist(p, q) / 0.3))
            dense += [(p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n) for k in range(n)]
        return [bm.verts.new((x, float(nose_depth(x, z)) + offset, z)) for x, z in dense]

    a, b = ring(outer), ring(inner)
    edges = [bm.edges.new((r[i - 1], r[i])) for r in (a, b) for i in range(len(r))]
    faces = [f for f in bmesh.ops.triangle_fill(bm, use_beauty=True, edges=edges)["geom"] if isinstance(f, bmesh.types.BMFace)]
    geom = bmesh.ops.extrude_face_region(bm, geom=faces)["geom"]
    bmesh.ops.translate(bm, verts=[g for g in geom if isinstance(g, bmesh.types.BMVert)], vec=(0, thick, 0))
    bmesh.ops.recalc_face_normals(bm, faces=pt.new_faces(start))
    pt.paint(start, swatch, mat)


def lining_y(x: float, z: float) -> float:
    """The cab side of the lining at (x, z): where parts against the front wall start."""
    return float(nose_depth(x, z)) + LINING_BACK


def plan_slab(pt: Painter, lat0: float, lat1: float, back: float, z0: float, z1: float, mat: int, swatch: str) -> None:
    """A horizontal slab from z0 to z1 whose front edge follows the back of the lining."""
    start = pt.mark()
    front = [(float(x), lining_y(x, z1)) for x in np.linspace(lat0, lat1, 9)]
    prism(pt.bm, [(lat1, back), (lat0, back)] + front, "XY", z0, z1, mat)
    pt.paint(start, swatch, mat)

