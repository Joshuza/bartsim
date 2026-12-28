"""Shapes the legacy cars' outside is made of: bars that follow a surface, lines with round corners, smooth shading after a cut.

Used by legacy_body.py, legacy_livery.py, legacy_nose.py and legacy_c_nose.py.
"""
from __future__ import annotations

import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc

SMOOTH_TURN = math.cos(math.radians(38))  # a face turned further than this from the uncut shape is the side of a hole


def bend(points: list[tuple[float, float]], r: float, seg: int = 5) -> list[tuple[float, float]]:
    """An open line with its corners rounded; its two ends stay."""
    out = [tuple(points[0])]
    for a, b, c in zip(points, points[1:], points[2:]):
        a, b, c = Vector(a), Vector(b), Vector(c)
        t = min(r, 0.45 * (a - b).length, 0.45 * (c - b).length)
        p, q = b + (a - b).normalized() * t, b + (c - b).normalized() * t
        out += [tuple((1 - k) ** 2 * p + 2 * k * (1 - k) * b + k * k * q) for k in np.linspace(0, 1, seg + 1)]
    return [*out, tuple(points[-1])]


def steps(points: list[tuple[float, float]], step: float) -> list[tuple[float, float]]:
    """An open line with more points, none further apart than step."""
    out = [tuple(points[0])]
    for p, q in zip(points, points[1:]):
        n = max(1, math.ceil(math.dist(p, q) / step))
        out += [tuple(a + (b - a) * k / n for a, b in zip(p, q)) for k in range(1, n + 1)]
    return out


def sweep(bm: bmesh.types.BMesh, path: list[Vector], ups: list[Vector], section: list[tuple[float, float]], mat: int) -> None:
    """A bar along a path on a surface. ups: the way out of the surface at each point; section: (across, out) from one foot to the other."""
    rows = []
    for i, (p, up) in enumerate(zip(path, ups)):
        before = (p - path[i - 1]).normalized() if i else (path[1] - p).normalized()
        after = (path[i + 1] - p).normalized() if i + 1 < len(path) else before
        along = (before + after).normalized()
        up = (up - along * up.dot(along)).normalized()
        across = along.cross(up)
        wide = 1 / max(along.dot(after), 0.5)  # keeps the bar as wide round a corner
        rows.append([bm.verts.new(p + across * a * wide + up * o) for a, o in section])
    faces = [bm.faces.new((p[k], p[k + 1], q[k + 1], q[k])) for p, q in zip(rows, rows[1:]) for k in range(len(section) - 1)]
    faces += [bm.faces.new(rows[0]), bm.faces.new(rows[-1])]
    for f in faces:
        f.material_index = mat
        f.normal_update()
    middle = len(faces) // 2
    k = (len(section) - 1) // 2
    row = middle // (len(section) - 1)
    test = faces[row * (len(section) - 1) + k]
    if test.normal.dot(ups[row]) < 0:
        bmesh.ops.reverse_faces(bm, faces=faces[:-2])
    for cap, away in ((faces[-2], path[0] - path[1]), (faces[-1], path[-1] - path[-2])):
        if cap.normal.dot(away) < 0:
            cap.normal_flip()


def bead(width: float, height: float, foot: float = -0.004) -> list[tuple[float, float]]:
    """The section of a bar with rounded shoulders."""
    w, r = width / 2, min(width, height) * 0.35
    half = [(-w, foot), (-w, height - r), (-w + 0.3 * r, height - 0.3 * r), (-w + r, height)]
    return half + [(-a, o) for a, o in reversed(half)]


def ring(outline: list[tuple[float, float]], seg: int, cuts: int) -> list[tuple[float, float]]:
    """A rounded() outline with `cuts` pieces in each straight edge, so that rings of any size have as many points."""
    out = []
    for i, (p, q) in enumerate(zip(outline, outline[1:] + outline[:1])):
        k = cuts if i % (seg + 1) == seg else 1
        out += [(p[0] + (q[0] - p[0]) * t / k, p[1] + (q[1] - p[1]) * t / k) for t in range(k)]
    return out


class Smooth:
    """The smooth normals of a shape before anything is cut from it. A cut leaves large many-sided faces, on which Blender's own
    smoothing leaves dents and dark smears; laying the uncut shape's normals over them shows none."""

    def __init__(self, bm: bmesh.types.BMesh) -> None:
        bm.normal_update()
        bm.verts.index_update()
        self.points = [v.co.copy() for v in bm.verts]
        self.normals = [v.normal.copy() for v in bm.verts]
        self.faces = [[v.index for v in f.verts] for f in bm.faces]
        self.tree = BVHTree.FromPolygons(self.points, self.faces)

    def at(self, co: Vector) -> Vector:
        near, _, face, _ = self.tree.find_nearest(co)
        ids = self.faces[face]
        shares = poly_3d_calc([self.points[i] for i in ids], near)
        return sum((self.normals[i] * w for i, w in zip(ids, shares)), Vector()).normalized()

    def lay_on(self, mesh: bpy.types.Mesh, slots: set[int]) -> None:
        """Give the outside faces of these material slots the uncut shape's normals. Call last: other edits drop them."""
        at = {}
        normals = [n.vector.copy() for n in mesh.corner_normals]
        for poly in mesh.polygons:
            if poly.material_index not in slots:
                continue
            for li in poly.loop_indices:
                v = mesh.loops[li].vertex_index
                if v not in at:
                    at[v] = self.at(mesh.vertices[v].co)
                if at[v].dot(poly.normal) > SMOOTH_TURN:
                    normals[li] = at[v]
        mesh.normals_split_custom_set(normals)
