"""Shared pieces of the legacy A car's cab: the inside of its shell, its materials and small modelling helpers. Imported by
legacy_cab.py and legacy_cab_console.py; nothing here runs on its own. Where things are: legacy_cab_layout.py."""
from __future__ import annotations

import math
from contextlib import contextmanager

import legacy_parts  # noqa: F401  first: it puts the legacy car's shape where the shared helpers read it
import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

import legacy_cab_layout as C
from cab_moving import Movers
import legacy_layout as L
from fotf_parts import WORK, Car, add_cyl, principled
from fotf_saloon_parts import Painter, round_sides, rounded_rect

SLOTS = ["cab_lit", "cab_gloss", "cab_metal", "cab_cloth"]
LIT, GLOSS, METAL, CLOTH = range(len(SLOTS))
CLOTH_TILE = 0.10
LINING_IN = 0.060  # the lining's face stands this far behind the nose's outer surface, and THICK from its own back
THICK = 0.018
CEILING = 2.985
BACK = L.CAB_BACK


# ---------------------------------------------------------------- the inside of the shell

def front_y(x, z, off: float = LINING_IN):
    """Depth of the lining's face on the nose's front."""
    return L.nose_front(x, z) + off


def side_x(y: float, z: float, off: float = LINING_IN) -> float:
    """|x| of the lining's face on the side: the nose's flank, then the body's wall."""
    wall = float(L.half_width(z)) - L.WALL * off / LINING_IN
    if y >= L.SEAM_Y:
        return wall
    return min(float(L.nose_side(y, z)) - 1.15 * off, wall)


def corner(z: float, off: float = LINING_IN) -> tuple[float, float]:
    """(x, y) of the edge where the lining's front meets its side at height z."""
    lo, hi = 0.8, 1.6
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if side_x(float(front_y(mid, z, off)), z, off) > mid else (lo, mid)
    return lo, float(front_y(lo, z, off))


def plan(z: float, off: float = LINING_IN, front: int = 9, side: int = 9) -> list[tuple[float, float]]:
    """Half of the lining's outline at height z, from the middle of the front round the corner to the back wall."""
    xc, yc = corner(z, off)
    a = [(float(x), float(front_y(x, z, off))) for x in np.linspace(0, xc, front)]
    b = [(side_x(float(y), z, off), float(y)) for y in np.linspace(yc, BACK, side)[1:]]
    return a + b


def lining_y(x: float, z: float) -> float:
    """The cab side of the lining at (x, z): where parts against the front start."""
    xc, yc = corner(z)
    return float(front_y(min(abs(x), xc), z))


# ---------------------------------------------------------------- materials

def add_materials(car: Car, pictures: tuple[str, str] = ("cab.jpg", "cab_cloth.png")) -> None:
    """The cab's body materials. Metal stays mostly dielectric so that its baked light, a diffuse bake, is not black."""
    def picture(name: str) -> bpy.types.Image:
        image = bpy.data.images.load(str(WORK / "tex" / name), check_existing=True)
        image.reload()
        return image

    def textured(name: str, image: bpy.types.Image, metallic: float, roughness: float):
        mat = bpy.data.materials.new(f"fotf_{name}")
        bsdf, nodes = principled(mat), mat.node_tree
        bsdf.inputs["Metallic"].default_value, bsdf.inputs["Roughness"].default_value = metallic, roughness
        tex = nodes.nodes.new("ShaderNodeTexImage")
        tex.image = image
        nodes.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        mat.use_backface_culling = True
        return mat, tex, bsdf

    atlas, cloth, film = picture(pictures[0]), picture(pictures[1]), picture("cab_visor.png")
    atlas.alpha_mode = cloth.alpha_mode = "NONE"
    for name, image, metallic, roughness in (("cab_lit", atlas, 0.0, 0.62), ("cab_gloss", atlas, 0.0, 0.32), ("cab_metal", atlas, 0.45, 0.34),
                                             ("cab_cloth", cloth, 0.0, 0.95), ("cab_control", atlas, 0.45, 0.34)):
        car.mats[name] = textured(name, image, metallic, roughness)[0]
    mat, tex, bsdf = textured("cab_visor", film, 0.0, 0.35)
    mat.node_tree.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    methods = [i.identifier for i in mat.bl_rna.properties["surface_render_method"].enum_items]
    mat.surface_render_method = next(m for m in methods if m.startswith("BLEND"))
    mat.use_backface_culling = False
    car.mats["cab_visor"] = mat
    for name in ("cab_lamps", "cab_number"):  # the game draws on these (sim/src/legacyCab.js); black until it does
        mat = bpy.data.materials.new(f"fotf_{name}")
        principled(mat).inputs["Base Color"].default_value = (0.005, 0.005, 0.005, 1)
        mat.use_backface_culling = True
        car.mats[name] = mat

ARC = 10  # straight pieces in each rounded corner of a window frame, a pane or a cushion


# ---------------------------------------------------------------- helpers

class CabPainter(Painter):
    """The saloon's Painter on the cab's atlas, which is twice as wide as it is high."""

    def __init__(self) -> None:
        super().__init__(C.SWATCHES, C.BOXES, C.ATLAS[0])
        self.movers = Movers(self)  # the controls the game moves

    def paint(self, start: set, swatch: str, mat: int | None = None) -> None:
        at = C.swatch_uv(swatch)
        for f in self.new_faces(start):
            if mat is not None:
                f.material_index = mat
            for loop in f.loops:
                loop[self.uv].uv = at

    def picture(self, face, box: str, corners_uv: list) -> None:
        x0, y0, x1, y1 = C.BOXES[box]
        for loop, (u, v) in zip(face.loops, corners_uv):
            loop[self.uv].uv = C.uv(x0 + 1 + u * (x1 - x0 - 2), y1 - 1 - v * (y1 - y0 - 2))


@contextmanager
def placed(pt: Painter, matrix: Matrix):
    """Everything added inside the `with` block is built at the origin and then moved by matrix."""
    start = pt.mark()
    yield
    verts = list({v for f in pt.new_faces(start) for v in f.verts})
    bmesh.ops.transform(pt.bm, matrix=matrix, verts=verts)


def frame_at(origin, right, up) -> Matrix:
    """Local x -> right, y -> up, z -> right x up, from origin."""
    r, u, o = Vector(right).normalized(), Vector(up).normalized(), Vector(origin)
    n = r.cross(u)
    return Matrix(((r.x, u.x, n.x, o.x), (r.y, u.y, n.y, o.y), (r.z, u.z, n.z, o.z), (0, 0, 0, 1)))


def box(pt: Painter, lo, hi, mat: int, swatch: str, bevel: float = 0.003, segments: int = 1) -> None:
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    pt.moulding([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], "XZ", y0, y1, mat, swatch, bevel, segments)


def cyl(pt: Painter, centre, r: float, depth: float, axis: str, mat: int, swatch: str, *, r2: float | None = None) -> None:
    start = pt.mark()
    add_cyl(pt.bm, centre, r, depth, axis, mat, round_sides(max(r, r2 or 0)), r2)
    pt.paint(start, swatch, mat)


def lathe(pt: Painter, centre, profile: list, mat: int, swatch: str, segments: int | None = None) -> None:
    """A round shape about the local z axis through `profile`, (radius, height) from the bottom outside, over the top, to the
    inside: a tube, a cup or a button. Nothing closes its foot. `segments` is for a shape with flat sides, such as a nut."""
    cx, cy, cz = centre
    segments = segments or round_sides(max(r for r, _ in profile))
    start = pt.mark()
    rings = [[pt.bm.verts.new((cx + r * math.cos(a), cy + r * math.sin(a), cz + h)) for a in np.linspace(0, 2 * math.pi, segments, endpoint=False)]
             for r, h in profile]
    for a, b in zip(rings[:-1], rings[1:]):
        for k in range(segments):
            pt.bm.faces.new((a[k], a[(k + 1) % segments], b[(k + 1) % segments], b[k]))
    pt.bm.faces.new(rings[-1])
    pt.paint(start, swatch, mat)


def flat(pt: Painter, x0: float, y0: float, x1: float, y1: float, z: float, mat: int, name: str,
         part: tuple[float, float, float, float] = (0, 0, 1, 1)):
    """A rectangle in the local xy plane facing +z with the picture `name` on it, or a part of it (u0, v0, u1, v1; v up)."""
    face = pt.bm.faces.new([pt.bm.verts.new(p) for p in ((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z))])
    face.material_index = mat
    u0, v0, u1, v1 = part
    pt.picture(face, name, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
    return face


def decal(pt: Painter, w: float, h: float, outline: list, mat: int, name: str) -> None:
    """A sticker w by h in the local xy plane, cut to `outline`, points (u, v) of its picture, v up, anticlockwise."""
    face = pt.bm.faces.new([pt.bm.verts.new(((u - 0.5) * w, (v - 0.5) * h, 0)) for u, v in outline])
    face.material_index = mat
    pt.picture(face, name, outline)


def raised(pt: Painter, rect, size, h: float, name: str, mat: int = GLOSS, swatch: str = "key_black", slope: float = 0.0012) -> None:
    """A key: the part `rect` (x0, y0, x1, y1, metres from the picture's lower left) of a picture of this `size` lifted by h,
    on sides of a plain colour."""
    x0, y0, x1, y1 = rect
    w, high = size
    start = pt.mark()
    foot = [pt.bm.verts.new(p) for p in ((x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0))]
    top = [pt.bm.verts.new(p) for p in ((x0 + slope, y0 + slope, h), (x1 - slope, y0 + slope, h), (x1 - slope, y1 - slope, h), (x0 + slope, y1 - slope, h))]
    for k in range(4):
        pt.bm.faces.new((foot[k], foot[(k + 1) % 4], top[(k + 1) % 4], top[k]))
    pt.paint(start, swatch, mat)
    face = pt.bm.faces.new(top)
    face.material_index = mat
    pt.picture(face, name, [(v.co.x / w, v.co.y / high) for v in top])


def textured_box(pt: Painter, w: float, h: float, d: float, name: str, swatch: str, mat: int = GLOSS, bevel: float = 0.004) -> None:
    """A box w by h by d deep, centred, its picture on the +z face, which is at z 0."""
    pt.moulding(rounded_rect(-w / 2, w / 2, -h / 2, h / 2, 0.004, 4), "XY", -d, 0.0, mat, swatch, bevel, 1)
    i = bevel
    flat(pt, -w / 2 + i, -h / 2 + i, w / 2 - i, h / 2 - i, 0.0006, mat, name, (i / w, i / h, 1 - i / w, 1 - i / h))


def cloth_uv(pt: Painter, start: set) -> None:
    for f in pt.new_faces(start):
        f.material_index = CLOTH
        n = f.normal
        a, b = (1, 2) if abs(n.x) >= max(abs(n.y), abs(n.z)) else (0, 2) if abs(n.y) >= abs(n.z) else (0, 1)
        for loop in f.loops:
            loop[pt.uv].uv = (loop.vert.co[a] / CLOTH_TILE, loop.vert.co[b] / CLOTH_TILE)


def pillow(pt: Painter, half_w: float, half_d: float, thick: float, crown: float, matrix: Matrix, under: float = 0.0) -> None:
    """A stuffed pad with soft edges all round: its face swells by `crown`, its back by `under`."""
    start = pt.mark()
    back = [(-under, 0.25), (-under * 0.6, 0.58)] if under else []
    rings = []
    for z, k in (*back, (0.0, 0.83), (thick * 0.07, 0.915), (thick * 0.20, 0.968), (thick * 0.38, 0.995), (thick * 0.55, 1.0), (thick * 0.72, 0.985), (thick * 0.87, 0.945), (thick * 0.97, 0.87),
                 (thick + crown * 0.45, 0.70), (thick + crown * 0.85, 0.42), (thick + crown, 0.16)):
        outline = rounded_rect(-half_w * k, half_w * k, -half_d * k, half_d * k, min(half_w, half_d) * 0.44 * k, ARC)
        rings.append([matrix @ Vector((x, y, z)) for x, y in outline])
    pt.loft(rings, LIT, "teal")
    cloth_uv(pt, start)


def coil(pt: Painter, line: list, radius: float, wire: float, turns: int, steps: int = 10, normal: tuple = (0.0, 1.0, 0.0)) -> list:
    """A telephone cord wound about `line`, a path in a plane with this normal. Returns its points."""
    path = np.array([tuple(p) for p in line])
    at = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    middle = np.stack([np.interp(np.linspace(0, at[-1], turns * steps + 1), at, path[:, k]) for k in range(3)], axis=1)
    way = np.gradient(middle, axis=0)
    across = np.cross(way / np.linalg.norm(way, axis=1, keepdims=True), normal)
    t = 2 * math.pi * np.arange(len(middle)) / steps
    points = middle + radius * (np.cos(t)[:, None] * np.array(normal) + np.sin(t)[:, None] * across)
    pt.tube([Vector(p) for p in points], wire, GLOSS, "black", 5, bend=None)
    return [Vector(p) for p in points]


def louvres(pt: Painter, w: float, z0: float, z1: float, count: int) -> None:
    """Slats of a ventilated door in the local xy plane (y up), each leaning out at its foot over a dark gap."""
    flat_start = pt.mark()
    pt.bm.faces.new([pt.bm.verts.new(p) for p in ((-w / 2, z0, 0.0006), (w / 2, z0, 0.0006), (w / 2, z1, 0.0006), (-w / 2, z1, 0.0006))])
    pt.paint(flat_start, "gap", LIT)
    pitch = (z1 - z0) / count
    for k in range(count):
        y = z0 + pitch * k
        pt.moulding([(y + 0.24 * pitch, 0.0125), (y + 0.32 * pitch, 0.0145), (y + 0.98 * pitch, 0.001), (y + 0.24 * pitch, 0.001)], "YZ", -w / 2, w / 2,
                    LIT, "wall", 0.0)


def grain(mesh: bpy.types.Mesh) -> None:
    """Give every plain wall, ledge, ceiling and console colour its place in the picture of grained paint:
    the picture is the wall's colour, so only wall faces take it."""
    n = len(mesh.loops)
    uv, vert = np.zeros(n * 2, np.float32), np.zeros(n, np.int32)
    co, normal = np.zeros(len(mesh.vertices) * 3, np.float32), np.zeros(len(mesh.polygons) * 3, np.float32)
    mesh.uv_layers[0].data.foreach_get("uv", uv)
    mesh.loops.foreach_get("vertex_index", vert)
    mesh.vertices.foreach_get("co", co)
    mesh.polygons.foreach_get("normal", normal)
    uv, at = uv.reshape(-1, 2), co.reshape(-1, 3)[vert]
    side = np.repeat(np.abs(normal.reshape(-1, 3)).argmax(axis=1), [p.loop_total for p in mesh.polygons])
    plain = np.abs(uv - C.swatch_uv("wall")).max(axis=1) < 1e-4
    along = np.where(side == 0, at[:, 1], at[:, 0] + 1.6) / 3.3
    up = np.where(side == 2, at[:, 1], at[:, 2] - 0.95) / 2.4
    x0, y0, x1, y1 = C.BOXES["paint"]
    uv[plain] = np.stack([(x0 + 3 + (x1 - x0 - 6) * np.clip(along, 0, 1)) / C.ATLAS[0], 1 - (y0 + 3 + (y1 - y0 - 6) * np.clip(up, 0, 1)) / C.ATLAS[1]], axis=1)[plain]
    mesh.uv_layers[0].data.foreach_set("uv", uv.ravel())
