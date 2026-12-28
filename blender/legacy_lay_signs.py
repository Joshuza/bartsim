"""Lays the saloon's printed signs flat on what is behind them.

The walls bend and some signs lie on boards and frames, so a sign placed by one distance from a smooth wall floats 4 to 9 mm
off it. A sign on a flat place moves back. One over a bend is first cut in ROWS, and each row is laid on its own.
pipeline/lay_signs.py does the same to a finished car file.

    blender --background --python-expr "import sys; sys.path.insert(0, 'blender'); import legacy_lay_signs as l; l.self_check()"
"""
from __future__ import annotations

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

REST = 0.0022  # off its wall; under 2 mm the web copy's rounding makes sign and wall flicker
REACH = 0.026  # what stands off further is meant to
BEND = 0.0008  # a wall whose distance changes by more is bent
ROWS = 12
INSET = 0.98  # measured just inside the edge, so that a neighbour's side is not hit


def lay_signs(obj: bpy.types.Object, slot: int) -> int:
    """Every face of the object with the material `slot` is one sign. Returns how many were laid."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    behind = BVHTree.FromPolygons([v.co[:] for v in bm.verts], [[v.index for v in f.verts] for f in bm.faces if f.material_index != slot])
    laid = 0
    for face in [f for f in bm.faces if f.material_index == slot]:
        way, middle = face.normal.copy(), face.calc_center_median()

        def gap(point: Vector) -> float | None:
            return behind.ray_cast(middle + (point - middle) * INSET, -way, REACH)[3]

        corners = [v.co for v in face.verts]
        places = [a.lerp(b, k / 6) for k in range(7) for a, b in zip(corners, corners[::-1])]  # from edge to edge
        gaps = [g for p in places if (g := gap(p)) is not None]
        if not gaps or np.median(gaps) <= REST + 1e-4:
            continue
        bent = len(face.verts) == 4 and max(gaps) - min(gaps) > BEND
        pieces = [face]
        if bent:
            up = (Vector((0, 0, 1)) - way * way.z).normalized()
            heights = [v.co.dot(up) for v in face.verts]
            for h in np.linspace(min(heights), max(heights), ROWS + 1)[1:-1]:
                cut = bmesh.ops.bisect_plane(bm, geom=[*pieces, *{e for f in pieces for e in f.edges}, *{v for f in pieces for v in f.verts}],
                                             dist=1e-6, plane_co=up * float(h), plane_no=up)
                pieces = [g for g in cut["geom"] if isinstance(g, bmesh.types.BMFace)]
            levels: dict[float, list] = {}
            for v in {v for f in pieces for v in f.verts}:
                levels.setdefault(round(v.co.dot(up), 4), []).append(v)
        else:
            levels = {0.0: list(face.verts)}
        steps = {}
        for level, verts in levels.items():
            here = [g for v in verts if (g := gap(v.co)) is not None] if bent else gaps
            steps[level] = min(here) if here else None
        known = sorted((level, g) for level, g in steps.items() if g is not None)
        for level, verts in levels.items():  # a row with nothing behind it goes between its neighbours
            g = float(np.interp(level, *zip(*known)))
            for v in verts:
                v.co -= way * (g - REST)
        laid += 1
    bm.to_mesh(obj.data)
    bm.free()
    return laid


def self_check() -> None:
    bm = bmesh.new()
    face = lambda points, mat: setattr(bm.faces.new([bm.verts.new(p) for p in points]), "material_index", mat)  # noqa: E731
    face([(-1, 0, 0), (1, 0, 0), (1, 0, 1), (-1, 0, 1)], 0)  # a wall toward -y that leans back above z = 1
    face([(-1, 0, 1), (1, 0, 1), (1, 0.05, 2), (-1, 0.05, 2)], 0)
    face([(-0.9, -0.01, 0.2), (-0.5, -0.01, 0.2), (-0.5, -0.01, 0.5), (-0.9, -0.01, 0.5)], 1)
    face([(0.1, -0.006, 0.8), (0.5, -0.006, 0.8), (0.5, -0.006, 1.2), (0.1, -0.006, 1.2)], 1)
    face([(0.6, -0.1, 0.2), (0.9, -0.1, 0.2), (0.9, -0.1, 0.5), (0.6, -0.1, 0.5)], 1)
    mesh = bpy.data.meshes.new("check")
    bm.to_mesh(mesh)
    assert lay_signs(bpy.data.objects.new("check", mesh), 1) == 2, "the one 100 mm off hangs free"
    signs = [mesh.vertices[i].co for p in mesh.polygons if p.material_index == 1 for i in p.vertices]
    off = [max(0.0, (p.z - 1) * 0.05) - p.y for p in signs if p.y > -0.05]
    assert len(off) == 4 + 4 * ROWS and max(abs(o - REST) for o in off) < 3e-4, off
    print("legacy_lay_signs: ok")
