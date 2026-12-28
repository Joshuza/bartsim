"""Gives light to the faces a light bake has missed.

A strip about one pixel of the light picture wide, or less, may hold no pixel's middle. Cycles then writes nothing for it, or a
single row that the JPEG mixes with what lies beside it, and the strip shows black or in its neighbour's colour: dashes on the lamps' frames, dark lines on thin edges. Such a strip is given
the baked light of the nearest face that was lit, looks the same way and has the same colour.

    light_slivers(obj, atlas, size)      after the bake; returns how many faces it moved
    even_strips(obj, atlas, light)       after that; gives each strip whose light is still blotchy one plain light
    blender --background --python blender/legacy_slivers.py      runs the self-check
"""
from __future__ import annotations

import bmesh
import bpy
import numpy as np
from bpy_extras import bmesh_utils

from legacy_even_light import even_points

THIN = 1.6  # pixels: an island this narrow is not trusted
SAME_COLOUR = 0.03  # of 1, in each channel
SAME_WAY = 0.7  # the cosine between two normals


def holds_a_pixel(corners: np.ndarray, size: int) -> bool:
    """Whether the middle of any pixel of a size x size picture lies in the polygon (its corners in UV)."""
    p = corners * size - 0.5
    lo, hi = np.ceil(p.min(0)).astype(int), np.floor(p.max(0)).astype(int)
    if (hi < lo).any():
        return False
    x, y = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1))
    inside = np.zeros(x.shape, bool)
    for a, b in zip(p, np.roll(p, -1, 0)):
        crosses = (a[1] > y) != (b[1] > y)
        if crosses.any():
            inside ^= crosses & (x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1] or 1.0) + a[0])
    return bool(inside.any())


def picture(image: bpy.types.Image) -> np.ndarray:
    w, h = image.size
    px = np.empty(w * h * 4, np.float32)
    image.pixels.foreach_get(px)
    return px.reshape(h, w, 4)[..., :3]


def face_colours(faces: list, layer, atlas: bpy.types.Image) -> np.ndarray:
    px = picture(atlas)
    h, w = px.shape[:2]
    middle = np.array([np.mean([lp[layer].uv[:] for lp in f.loops], axis=0) for f in faces]) % 1.0
    return px[(middle[:, 1] * h).astype(int), (middle[:, 0] * w).astype(int)]


def light_slivers(obj: bpy.types.Object, atlas: bpy.types.Image, size: int) -> int:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    light, colour = bm.loops.layers.uv["lightmap"], bm.loops.layers.uv["UVMap"]
    missed = np.zeros(len(bm.faces), bool)
    for island in bmesh_utils.bmesh_linked_uv_islands(bm, light):
        corners = [np.array([lp[light].uv[:] for lp in f.loops]) for f in island]
        if np.ptp(np.concatenate(corners), axis=0).min() * size < THIN or not any(holds_a_pixel(c, size) for c in corners):
            missed[[f.index for f in island]] = True
    faces = list(bm.faces)
    colours = face_colours(faces, colour, atlas)
    middles, ways = (np.array([v[:] for v in vs]) for vs in ([f.calc_center_median() for f in faces], [f.normal for f in faces]))
    slots, lit = np.array([f.material_index for f in faces]), np.flatnonzero(~missed)
    moved = 0
    for i in np.flatnonzero(missed):
        like = lit[(slots[lit] == slots[i]) & (np.abs(colours[lit] - colours[i]).max(1) < SAME_COLOUR)]
        same_way = like[ways[like] @ ways[i] > SAME_WAY]
        near = same_way if len(same_way) else like
        if not len(near):
            continue
        source = faces[near[np.argmin(((middles[near] - middles[i]) ** 2).sum(1))]]
        # the middle of a triangle always lies on the face, that of an L-shaped face may not
        a, b, c = (lp[light].uv.copy() for lp in source.loops[:3])
        for lp in faces[i].loops:
            lp[light].uv = (a + b + c) / 3
        moved += 1
    bm.to_mesh(obj.data)
    bm.free()
    return moved


def even_strips(obj: bpy.types.Object, atlas: bpy.types.Image, light: bpy.types.Image) -> int:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    uv, colour = bm.loops.layers.uv["lightmap"], bm.loops.layers.uv["UVMap"]
    island = np.zeros(len(bm.faces), int)
    for n, faces in enumerate(bmesh_utils.bmesh_linked_uv_islands(bm, uv)):
        island[[f.index for f in faces]] = n
    triangles = bm.calc_loop_triangles()
    of = np.array([t[0].face.index for t in triangles])
    corners = np.array([[lp.vert.co[:] for lp in t] for t in triangles])
    blotchy, points = even_points(corners, np.array([[lp[uv].uv[:] for lp in t] for t in triangles]),
                                  face_colours(list(bm.faces), colour, atlas)[of], island[of], picture(light))
    moved = {int(f): p for f, p in zip(of[blotchy], points[blotchy])}
    for f, point in moved.items():
        for lp in bm.faces[f].loops:
            lp[uv].uv = point
    bm.to_mesh(obj.data)
    bm.free()
    return len(moved)


def self_check() -> None:
    assert holds_a_pixel(np.array([(0.0, 0.0), (0.2, 0.0), (0.2, 0.2), (0.0, 0.2)]), 10)
    assert not holds_a_pixel(np.array([(0.0, 0.06), (1.0, 0.06), (1.0, 0.09), (0.0, 0.09)]), 10)
    assert holds_a_pixel(np.array([(0.0, 0.04), (1.0, 0.04), (1.0, 0.06), (0.0, 0.06)]), 10)
    bm = bmesh.new()
    light, colour = bm.loops.layers.uv.new("lightmap"), bm.loops.layers.uv.new("UVMap")
    for x, low, high in ((0.0, 0.0, 0.4), (2.0, 0.56, 0.59)):
        face = bm.faces.new([bm.verts.new((x + u, v, 0.0)) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))])
        for lp, (u, v) in zip(face.loops, ((0, low), (1, low), (1, high), (0, high))):
            lp[light].uv, lp[colour].uv = (u, v), (0.5, 0.5)
    mesh = bpy.data.meshes.new("check")
    bm.to_mesh(mesh)
    assert light_slivers(bpy.data.objects.new("check", mesh), bpy.data.images.new("check", 4, 4), 10) == 1
    assert max(loop.uv[1] for loop in mesh.uv_layers["lightmap"].data) <= 0.4001
    even_check()
    print("legacy_slivers: ok")


def even_check() -> None:
    """A slanted strip across a chequered part of the picture takes the plain light of the squares beside it."""
    size, (y, x) = 64, np.mgrid[0:64, 0:64]
    pixels = np.where((x + y) // 8 % 2, 0.9, 0.1)
    pixels[:, :16] = 0.5
    light = bpy.data.images.new("light", size, size, float_buffer=True)
    light.pixels.foreach_set(np.dstack([pixels] * 3 + [np.ones_like(pixels)]).astype(np.float32).ravel())
    bm = bmesh.new()
    uv, colour = bm.loops.layers.uv.new("lightmap"), bm.loops.layers.uv.new("UVMap")
    squares = [[(0.05, v), (0.2, v), (0.2, v + 0.05), (0.05, v + 0.05)] for v in np.arange(0.1, 0.9, 0.06)]
    for corners in [*squares, [(0.4, 0.4), (0.9, 0.9), (0.91, 0.9), (0.41, 0.4)]]:
        face = bm.faces.new([bm.verts.new((*c, 0.0)) for c in corners])
        for lp, c in zip(face.loops, corners):
            lp[uv].uv, lp[colour].uv = c, (0.5, 0.5)
    mesh = bpy.data.meshes.new("strip")
    bm.to_mesh(mesh)
    assert even_strips(bpy.data.objects.new("strip", mesh), bpy.data.images.new("plain", 4, 4), light) == 1
    assert max(loop.uv[0] for loop in mesh.uv_layers["lightmap"].data) <= 0.2001


if __name__ == "__main__":
    self_check()
