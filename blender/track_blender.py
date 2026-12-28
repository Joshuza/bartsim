"""Blender helpers of blender/build_track.py: sweep a cross-section along a path, set copies along it, read the mesh back."""
from __future__ import annotations

from collections.abc import Callable

from mathutils import Matrix
import bmesh
import bpy
import numpy as np

from track_sections import XY


def log(*a: object) -> None:
    print("[track]", *a, flush=True)


def principled(mat: bpy.types.Material) -> bpy.types.ShaderNode:
    """The material's Principled BSDF node, found by type because node names are localized."""
    if mat.node_tree is None or not mat.node_tree.nodes:
        mat.use_nodes = True  # older Blender; from 5.x a new material already has its nodes
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def link(obj: bpy.types.Object) -> bpy.types.Object:
    bpy.context.scene.collection.objects.link(obj)
    return obj


def path_object(name: str, points: list, profile: bpy.types.Object | None = None) -> bpy.types.Object:
    """A 3D poly curve through points, upright (no roll), optionally beveled with a profile object."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.twist_mode = "Z_UP"  # keeps the cross-section upright, so rails never twist on curves
    sp = cu.splines.new("POLY")
    sp.points.add(len(points) - 1)
    sp.points.foreach_set("co", [c for p in points for c in (p[0], p[1], p[2], 1.0)])
    if profile is not None:
        cu.bevel_mode = "OBJECT"
        cu.bevel_object = profile
        cu.use_fill_caps = False
    return link(bpy.data.objects.new(name, cu))


def profile_object(name: str, polylines: list[list[XY]], to_profile: Callable[[XY], XY]) -> bpy.types.Object:
    """A 2D curve holding cross-section polylines, converted from (left, up) with to_profile."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "2D"
    cu.fill_mode = "NONE"
    for pts in polylines:
        sp = cu.splines.new("POLY")
        sp.points.add(len(pts) - 1)
        sp.points.foreach_set("co", [c for p in pts for c in (*to_profile(p), 0.0, 1.0)])
    return link(bpy.data.objects.new(name, cu))


def arrayed(name: str, mesh: bpy.types.Mesh, path: bpy.types.Object, first: float, pitch: float, count: int) -> bpy.types.Object:
    """Copies of mesh every pitch metres along path (Array + Curve modifiers), first copy at first."""
    shifted = mesh.copy()
    shifted.transform(Matrix.Translation((first, 0, 0)))
    obj = link(bpy.data.objects.new(name, shifted))
    arr = obj.modifiers.new("array", "ARRAY")
    arr.fit_type = "FIXED_COUNT"
    arr.count = count
    arr.use_relative_offset = False
    arr.use_constant_offset = True
    arr.constant_offset_displace = (pitch, 0, 0)
    cur = obj.modifiers.new("curve", "CURVE")
    cur.object = path
    cur.deform_axis = "POS_X"
    return obj


def boxes_mesh(name: str, boxes: list[tuple[float, ...]], material: str) -> bpy.types.Mesh:
    """A mesh of boxes given as (x0, x1, y0, y1, z0, z1), open underneath."""
    bm = bmesh.new()
    for x0, x1, y0, y1, z0, z1 in boxes:
        made = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
                                     @ Matrix.Diagonal((x1 - x0, abs(y1 - y0), z1 - z0, 1.0)))
        faces = {f for v in made["verts"] for f in v.link_faces}
        for f in faces:
            f.normal_update()
        bmesh.ops.delete(bm, geom=[f for f in faces if f.normal.z < -0.9], context="FACES")
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh["material"] = material
    return mesh


def strap_mesh(name: str, half: float, y0: float, y1: float, z0: float, z1: float, material: str) -> bpy.types.Mesh:
    """A clamp over the third rail's cover: a top and the two ends that face along the track, no sides or bottom,
    which are seen edge on or not at all (6 triangles)."""
    (y0, y1), x0, x1 = sorted((y0, y1)), -half, half
    verts = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], [(4, 5, 6, 7), (1, 2, 6, 5), (0, 4, 7, 3)])  # top (+z), end at +x, end at -x
    mesh.update()
    mesh["material"] = material
    return mesh


def evaluated_mesh(obj: bpy.types.Object, depsgraph: bpy.types.Depsgraph) -> bpy.types.Mesh:
    return bpy.data.meshes.new_from_object(obj.evaluated_get(depsgraph), depsgraph=depsgraph)


def calibrate() -> tuple[Callable[[XY], XY], bool, float]:
    """Learn how this Blender maps a bevel profile and a Curve modifier onto a path.

    Sweeps a tiny test along a path heading north, where left is -x and up is +z.
    Returns (to_profile, flip_winding, lateral_sign): the map from (left, up) to profile
    x, y; whether polylines must be reversed for outward normals; and the object y sign
    that means left under the Curve modifier.
    """
    path = [(0, 0, 0), (0, 10, 0)]
    prof = profile_object("cal_profile", [[(1, 0), (2, 0), (2, 1)]], lambda p: p)
    swept = path_object("cal_sweep", path, prof)
    mesh = bpy.data.meshes.new("cal_point")
    mesh.from_pydata([(5, 1, 0), (5, 1.2, 0), (5.2, 1, 0)], [], [(0, 1, 2)])
    arr = arrayed("cal_array", mesh, path_object("cal_path", path), 0.0, 1.0, 1)
    dg = bpy.context.evaluated_depsgraph_get()
    m = evaluated_mesh(swept, dg)
    left_up = lambda v: (-v.co.x, v.co.z)
    # The start ring holds the images of (1,0), (2,0) and (2,1), at distances 1, 2 and 2.24 from the path.
    p10, p20, p21 = sorted((np.array(left_up(v)) for v in m.vertices if abs(v.co.y) < 1e-4), key=np.linalg.norm)
    ex, ey = p20 - p10, p21 - p20  # images of profile unit x and y
    basis = np.column_stack([ex, ey])  # profile -> (left, up)
    assert np.allclose(basis @ basis.T, np.eye(2), atol=1e-4), f"profile does not map rigidly: {basis}"
    inv = np.linalg.inv(basis)
    to_profile = lambda p: tuple(float(c) for c in inv @ np.array(p))
    # Winding: the face swept by (1,0)->(2,0) should have the clockwise turn of ex as its normal.
    mid = p10 + ex / 2
    face = min(m.polygons, key=lambda f: np.linalg.norm(np.array([-f.center.x, f.center.z]) - mid))
    flip = float(np.array([-face.normal.x, face.normal.z]) @ np.array([ex[1], -ex[0]])) < 0
    lateral = 1.0 if evaluated_mesh(arr, dg).vertices[0].co.x < 0 else -1.0
    v0 = evaluated_mesh(arr, dg).vertices[0].co
    assert abs(v0.y - 5) < 1e-3 and abs(abs(v0.x) - 1) < 1e-3, f"Curve modifier does not map x to arclength: {tuple(v0)}"
    for o in (prof, swept, arr, arr.modifiers["curve"].object):
        bpy.data.objects.remove(o)
    log(f"calibration: profile basis {basis.round(3).tolist()}, flip winding {flip}, object +y is {'left' if lateral > 0 else 'right'}")
    return to_profile, flip, lateral
