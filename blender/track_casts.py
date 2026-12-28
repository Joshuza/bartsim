"""The check that no model crosses the space the trains run in: segments cast along both tracks
against every triangle of the given meshes.

Imported by blender/build_far_terrain.py and blender/build_above_ground.py (needs Blender, for
mathutils' BVH trees). Each builder fails its build on any hit.

Two kinds of segment, at every track point (2 m apart in assets/sf/centerline*.json):
  up     from LOW to HIGH above the rail, which catches ground or a roof lying over the track;
  along  from this point to the next at each of HEIGHTS above the rail, which catches a wall or a
         slope standing across the track (an up segment runs parallel to those and misses them).
LOW to HIGH covers the train's full height (a car is about 3.5 m over the rail) and a little more.
"""
from __future__ import annotations

import numpy as np

LOW, HIGH = 0.6, 4.2
HEIGHTS = (0.6, 1.8, 3.0, 4.2)


def bvh_trees(objects: list) -> list:
    """(name, BVH tree in world space) for each mesh object."""
    from mathutils.bvhtree import BVHTree  # noqa: PLC0415
    out = []
    for o in objects:
        co = np.empty(len(o.data.vertices) * 3)
        o.data.vertices.foreach_get("co", co)
        m = np.array(o.matrix_world)
        co = co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
        out.append((o.name, BVHTree.FromPolygons(co.tolist(), [tuple(f.vertices) for f in o.data.polygons])))
    return out


def hits(trees: list, lines: list[tuple[str, np.ndarray, np.ndarray]]) -> list[tuple[str, int, str, str]]:
    """(track, s, object, "up" or "along") for each segment that meets a triangle. lines holds
    (track name, points x y rail, s at each point), points in order along the track."""
    from mathutils import Vector  # noqa: PLC0415
    out = []
    for name, xyz, ss in lines:
        for k in range(len(xyz)):
            x, y, rail = xyz[k]
            segments = [("up", Vector((x, y, rail + LOW)), Vector((0, 0, 1)), HIGH - LOW)]
            if k + 1 < len(xyz):
                step = Vector(xyz[k + 1] - xyz[k])
                if step.length > 1e-6:
                    segments += [("along", Vector((x, y, rail + h)), step.normalized(), step.length) for h in HEIGHTS]
            for obj, tree in trees:
                for kind, origin, direction, length in segments:
                    if tree.ray_cast(origin, direction, length)[0] is not None:
                        out.append((name, round(float(ss[k])), obj, kind))
                        break
    return out


def runs(found: list[tuple[str, int, str, str]]) -> list[str]:
    """Hits grouped by track and object as readable lines: 'main far_r1_c1 s 430 to 1476 (36)'."""
    groups: dict[tuple[str, str], list[int]] = {}
    for name, s, obj, _ in found:
        groups.setdefault((name, obj), []).append(s)
    return [f"{name} {obj} s {min(ss)} to {max(ss)} ({len(ss)})" for (name, obj), ss in sorted(groups.items())]
