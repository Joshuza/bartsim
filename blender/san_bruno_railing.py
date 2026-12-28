"""The railing, the lamp posts and the signs on the island beside San Bruno station's drop-off lane.

Where they stand: data/red_line/ground/san_bruno_trace.json. How they look: two photos of July and June 2018
(data/reference/stations/san_bruno/SOURCES.md): a plain steel railing at hip height with two bars, and black posts with one arm
and a flat lamp, as tall as two and a half people. Their spacing is measured from their shadows in the aerial.
build_red_ground.py adds this to its tiles.
"""
from __future__ import annotations

import json
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

DATA = Path(__file__).resolve().parent.parent / "data" / "red_line" / "ground"
ON_M = 0.20                       # the island's top over the ground (street_surfaces LIFT_M and KERB_UP_M), and 2 cm into it
POST_EVERY_M, POST_W, BAR_W = 2.0, 0.05, 0.045
BARS_UP = (1.05, 0.55)            # 42 in, the usual height of a railing beside traffic
LAMP_UP, LAMP_W, ARM_M = 4.3, 0.11, 0.75  # [photo] beside the 1.45 m of a parked car
STEEL, BLACK = (0.17, 0.165, 0.155), (0.012, 0.012, 0.014)
WHITE, YELLOW = (0.72, 0.72, 0.70), (0.80, 0.55, 0.02)  # [ASSUMED] sign sheeting, a little under full white and yellow
# Sizes and heights over the island measured in the July 2018 photo, scaled by the diamond
SIGN_PAST_M, SIGN_POST_UP, SIGN_T = 1.5, 1.62, 0.03  # the post stands on the island's nose, past the railing, and ends at the plate's top
DROP_OFF = (0.6, 0.64, 1.3)     # width, height and the middle's height: a little taller than wide
DIAMOND = (0.65, 0.65, 0.65)    # an OM1-1 object marker, an 18 in square turned on its corner (MUTCD 2003 3C.01), just under the plate
NO_PARKING = (0.3, 0.45, 2.3)   # 12 x 18 in, the usual R7 size


def box(p0, p1, w: float, h: float | None = None, diamond: bool = False) -> tuple[list, list]:
    """A straight bar from p0 to p1, w wide and h high (or deep); a diamond turns its cross-section a quarter round."""
    a, b = np.array(p0, float), np.array(p1, float)
    d = (b - a) / np.linalg.norm(b - a)
    side = np.cross(d, [0, 0, 1.0]) if abs(d[2]) < 0.99 else np.array([1.0, 0, 0])
    side = side / np.linalg.norm(side)
    up = np.cross(side, d)
    corners = ((1, 0), (0, 1), (-1, 0), (0, -1)) if diamond else ((1, 1), (-1, 1), (-1, -1), (1, -1))
    ring = [side * w / 2 * i + up * (h or w) / 2 * j for i, j in corners]
    verts = [tuple(p + r) for p in (a, b) for r in ring]
    # wound so every face points out (review2 R2-6): the ring runs clockwise seen from p1
    return verts, [(4, 5, 1, 0), (5, 6, 2, 1), (6, 7, 3, 2), (7, 4, 0, 3), (0, 1, 2, 3), (7, 6, 5, 4)]


def bars(ground: bpy.types.Object) -> tuple[list[tuple[tuple, int]], list[tuple]]:
    """(box() arguments, material) of everything that stands on this tile's ground, and the sign plates' faces as
    san_bruno_road_signs.lay() takes them: (plate, width, height, the face's middle, the way it looks)."""
    trace = json.loads((DATA / "san_bruno_trace.json").read_text())
    tree = BVHTree.FromObject(ground, bpy.context.evaluated_depsgraph_get())

    def on(p) -> np.ndarray | None:
        hit = tree.ray_cast((p[0], p[1], 500.0), (0, 0, -1))[0]
        return None if hit is None else np.array([p[0], p[1], hit.z + ON_M])
    line = np.array(trace["railing"])
    at = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    n = int(at[-1] // POST_EVERY_M)
    feet = [on([np.interp(d, at, line[:, k]) for k in (0, 1)]) for d in np.linspace(0, at[-1], n + 1)]
    up = np.array([0, 0, 1.0])
    out = [((f, f + up * BARS_UP[0], POST_W), 0) for f in feet if f is not None]
    out += [((a + up * h, b + up * h, BAR_W), 0) for a, b in zip(feet, feet[1:]) if a is not None and b is not None for h in BARS_UP]
    along = (line[-1] - line[0]) / np.linalg.norm(line[-1] - line[0])
    arm = np.array([-along[1], along[0], 0]) * ARM_M  # over the drop-off lane
    for p in trace["lamps"]:
        f = on(p)
        if f is not None:
            top = f + up * LAMP_UP
            out += [((f, top, LAMP_W), 1), ((top - arm * 0.1, top + arm, 0.26, 0.07), 1)]
    # The signs of the July 2018 photo, facing Huntington Avenue, away from the drop-off lane: past the
    # railing's north end a post with the white Passenger Drop-Off sign over a yellow diamond, and a white No Parking
    # plate on the last lamp post. Their words and reflectors are san_bruno_road_signs.py's.
    face = -arm / ARM_M * SIGN_T / 2
    plates = []
    f = on(line[-1] + along[:2] * SIGN_PAST_M)
    if f is not None:
        out += [((f, f + up * SIGN_POST_UP, POST_W), 0)]
        for (w, h, z), kind, turned, plate in ((DROP_OFF, 2, False, "drop_off"), (DIAMOND, 3, True, "diamond")):
            c = f + up * z + face * 3  # just in front of the post
            out += [((c - face, c + face, w, h, turned), kind)]
            plates.append((plate, w, h, c + face, face))
    f = on(trace["lamps"][-1])
    if f is not None:
        c = f + up * NO_PARKING[2] + face * 6  # just in front of the lamp post
        out += [((c - face, c + face, NO_PARKING[0], NO_PARKING[1]), 2)]
        plates.append(("no_parking", NO_PARKING[0], NO_PARKING[1], c + face, face))
    return out, plates


def build(name: str, ground: bpy.types.Object) -> bpy.types.Object | None:
    import san_bruno_road_signs as R
    paints = {"steel": STEEL, "black": BLACK, "white": WHITE, "yellow": YELLOW, **R.COLOURS}  # in material order
    verts, faces, kinds = [], [], []
    boxes, plates = bars(ground)
    for args, kind in boxes:
        v, f = box(*args)
        faces += [tuple(i + len(verts) for i in q) for q in f]
        verts += v
        kinds += [kind] * len(f)
    for plate in plates:
        v, f, colours = R.lay(*plate)
        faces += [tuple(i + len(verts) for i in q) for q in f]
        verts += v
        kinds += [list(paints).index(c) for c in colours]
    if not faces:
        return None
    mesh = bpy.data.meshes.new(f"{name}_railing")
    mesh.from_pydata(verts, [], faces)
    for k, colour in paints.items():
        mat = bpy.data.materials.new(f"san_bruno_railing_{k}")
        mat.use_nodes = True
        shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        shader.inputs["Base Color"].default_value = (*colour, 1)
        shader.inputs["Roughness"].default_value = 0.6
        mesh.materials.append(mat)
    mesh.polygons.foreach_set("material_index", np.array(kinds, np.int32))
    obj = bpy.data.objects.new(f"{name}_railing", mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj
