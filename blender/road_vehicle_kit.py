"""The tools build_road_vehicles.py makes its cars, trucks and buses with.

A vehicle's body is a stack of outlines seen from above, from the sill up to the shoulder (shell()). Each
outline runs from the middle of the nose, round the corner, along the side and round to the middle of the
tail, so the bumpers and lamps wrap round the corners as they do on a real car. The roof and its windows
are a second stack standing on the first. Glass, lamps, grilles and stripes are areas of that surface
(Area), so nothing is laid on top and nothing flickers. Wheel arches and a pickup's bed are cut out.

The same description gives every grade of detail: a coarse grade has fewer lines between the areas.

+X is forward, +Y the vehicle's left, the origin on the road under the middle. Metres.
"""
import math
from dataclasses import dataclass

import bmesh
import bpy
import numpy as np

# What each part is made of: colour (linear) and roughness. Paint is white here and has no roughness of
# its own; the sim gives every copy its colour and the paint its lacquer (sim/src/traffic.js).
FINISHES = {
    "paint": ((1.0, 1.0, 1.0), None),
    "recess": ((1.0, 1.0, 1.0), None),     # paint that is pressed in: behind a number plate, along a van's side
    "glass": ((.020, .022, .022), .06),
    "seat": ((.070, .066, .062), .07),     # what shows of the seats through a window, which shines as the glass does
    "gloss": ((.009, .009, .010), .16),    # black trim round the windows
    "seal": ((.008, .008, .008), .60),     # rubber, and the gaps round the doors
    "plastic": ((.022, .022, .023), .62),
    "under": ((.006, .006, .006), .90),
    "tyre": ((.017, .017, .017), .88),
    "rim": ((.36, .37, .385), .34),
    "dark_rim": ((.12, .122, .126), .34),
    "steel": ((.20, .20, .205), .50),
    "lamp": ((.26, .28, .30), .10),        # the clear cover and the dark behind it
    "beam": ((.78, .81, .85), .12),        # the light itself
    "tail": ((.20, .004, .006), .14),
    "tail_lit": ((.60, .022, .020), .20),  # the bright band in a tail lamp, and the bumper's reflectors
    "reverse": ((.62, .61, .58), .16),     # the clear part over the reversing light
    "amber": ((.20, .050, .005), .25),     # a turn signal that is off: a dark lens
    "plate": ((.62, .63, .64), .45),
    "ink": ((.10, .12, .24), .45),
    "chrome": ((.50, .51, .53), .20),
    "white": ((.70, .71, .70), .38),
    "silver": ((.42, .43, .44), .36),
    "green": ((.010, .085, .050), .38),
    "red": ((.46, .018, .022), .38),
    "blue": ((.022, .055, .24), .38),
    "sign": ((.50, .17, .012), .40),       # a bus's lit destination sign
}
SLOTS = list(FINISHES)
SMOOTH_DEG = 42
WELD_M = 0.0006


@dataclass(frozen=True)
class Area:
    """Part of a shell made of something other than paint. `zone` is f (front), s (side) or r (rear); `lo`
    to `hi` is across it (f and r: share of the half width; s: see shell()); `bottom` to `top` is up it,
    0 at the sill and 1 at the shoulder. `fine` 1 is left out of the far grade, 2 of the mid one too."""
    zone: str
    lo: float
    hi: float
    bottom: float
    top: float
    finish: str
    fine: int = 0


class Soup:
    """Faces, each with what it is made of. Points that coincide are joined when it becomes a mesh."""

    def __init__(self) -> None:
        self.verts, self.faces, self.slots = [], [], []
        self.wheels = []  # axle x, radius and inner face y of each pair, for the sim to turn them by

    def face(self, pts: list, finish: str = "paint") -> None:
        first = len(self.verts)
        self.verts += [tuple(map(float, p)) for p in pts]
        self.faces.append(tuple(range(first, first + len(pts))))
        self.slots.append(SLOTS.index(finish))

    def both(self, pts: list, finish: str = "paint") -> None:
        """The face and its mirror image; `pts` are for the left side, anticlockwise seen from outside."""
        self.face(pts, finish)
        self.face([(x, -y, z) for x, y, z in reversed(pts)], finish)

    def box(self, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, finish: str = "paint", mirror: bool = False) -> None:
        p = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
        for q in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
            (self.both if mirror else self.face)([p[i] for i in q], finish)

    def to_object(self, name: str, solid: bool = False) -> bpy.types.Object:
        """`solid`: a closed piece, whose faces can be turned to point outward by themselves."""
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.verts, [], self.faces)
        for slot in SLOTS:
            me.materials.append(bpy.data.materials.get(slot) or bpy.data.materials.new(slot))
        me.polygons.foreach_set("material_index", self.slots)
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=WELD_M)
        bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=WELD_M)
        if solid:
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        ob["wheels"] = [float(v) for wheel in self.wheels for v in wheel]
        return ob


def curve(points: list):
    """A smooth line through (at, value) points, level where it turns, so it never overshoots."""
    at, value = (np.array(v, float) for v in zip(*sorted(points)))
    if len(at) == 1:
        return lambda t: float(value[0])
    step = np.diff(value) / np.diff(at)
    slope = np.r_[step[0], [0 if a * b <= 0 else 2 * a * b / (a + b) for a, b in zip(step, step[1:])], step[-1]]

    def read(t: float) -> float:
        t = min(max(t, at[0]), at[-1])
        k = min(int(np.searchsorted(at, t, "right")) - 1, len(at) - 2)
        h = at[k + 1] - at[k]
        f = (t - at[k]) / h
        return float(value[k] * (1 + 2 * f) * (1 - f) ** 2 + slope[k] * h * f * (1 - f) ** 2
                     + value[k + 1] * f * f * (3 - 2 * f) + slope[k + 1] * h * f * f * (f - 1))
    return read


def outline(zone: str, u: float, nose: float, tail: float, half: float, ends: tuple, by_share: bool) -> tuple:
    """A point of one outline. The ends are superellipses: (power, length) of the nose's and of the tail's."""
    (nf, lf), (nr, lr) = ends
    if zone == "f":
        return nose - lf + lf * (1 - u ** nf) ** (1 / nf), u * half
    if zone == "r":
        return tail + lr - lr * (1 - u ** nr) ** (1 / nr), u * half
    a, b = nose - lf, tail + lr
    return (a + (b - a) * u if by_share else min(max(u, b), a)), half


def lines(areas: list, fill: dict, rows: list, sides: tuple) -> tuple:
    """The columns (zone, u) round a shell and its rows: every edge of an area, and those wanted for shape."""
    cols = []
    for zone in "fsr":
        edges = {round(v, 5) for a in areas if a.zone == zone for v in (a.lo, a.hi)}
        if zone == "s":
            at = sorted(edges | set(fill["s"]) | set(sides), reverse=sides[0] > sides[1])
        else:
            at = sorted((edges | set(fill[zone]) | {0.0}) - {1.0}, reverse=zone == "r")
        cols += [(zone, u) for u in at]
    heights = sorted({round(v, 5) for a in areas for v in (a.bottom, a.top)} | set(rows) | {0.0, 1.0})
    return cols, heights


def finish_at(areas: list, a: tuple, b: tuple, bottom: float, top: float, base: str) -> str:
    """What the patch between columns a and b is made of; the last area that covers it wins."""
    zone = a[0] if a[0] == b[0] else ("f" if a[0] == "f" else "r")
    lo, hi = (a[1], b[1]) if a[0] == b[0] else ((a[1], 1.0) if zone == "f" else (b[1], 1.0))
    u, h = (lo + hi) / 2, (bottom + top) / 2
    for area in reversed(areas):
        if area.zone == zone and min(area.lo, area.hi) < u < max(area.lo, area.hi) and area.bottom < h < area.top:
            return area.finish
    return base


def shell(soup: Soup, cols: list, rows: list, point, areas: list, cap: dict, base: str = "paint") -> None:
    """The sides, the top and the floor of a stack of outlines. point(zone, u, row) is on the left side."""
    grid = [[point(*c, r) for c in cols] for r in rows]
    for (low, high), (r0, r1) in zip(zip(grid, grid[1:]), zip(rows, rows[1:])):
        for k in range(len(cols) - 1):
            soup.both([low[k + 1], low[k], high[k], high[k + 1]], finish_at(areas, cols[k], cols[k + 1], r0, r1, base))
    rim = grid[-1]
    shares, crown, over = cap["shares"], cap["crown"], cap.get("finish", lambda x, share: base)

    def across(p: tuple, share: float) -> tuple:
        return (p[0], p[1] * share, p[2] + crown * (1 - share ** 2) * min(1.0, p[1] / max(cap["half"], 1e-6)))

    for k in range(len(cols) - 1):
        for s0, s1 in zip(shares, shares[1:]):
            a, b = rim[k], rim[k + 1]
            soup.both([across(b, s0), across(a, s0), across(a, s1), across(b, s1)], over((a[0] + b[0]) / 2, (s0 + s1) / 2))
        a, b = grid[0][k], grid[0][k + 1]
        soup.both([a, b, (b[0], 0, b[2]), (a[0], 0, a[2])], "under")


def cylinder(x: float, z: float, r: float, y0: float, y1: float, sides: int, finish: str) -> bpy.types.Object:
    """A solid drum across the vehicle, to cut a wheel arch with."""
    s = Soup()
    ring = [(x + r * math.cos(2 * math.pi * (k + .5) / sides), z + r * math.sin(2 * math.pi * (k + .5) / sides)) for k in range(sides)]
    for (ax, az), (bx, bz) in zip(ring, ring[1:] + ring[:1]):
        s.face([(ax, y0, az), (bx, y0, bz), (bx, y1, bz), (ax, y1, az)], finish)
    s.face([(a, y0, b) for a, b in ring], finish)
    s.face([(a, y1, b) for a, b in reversed(ring)], finish)
    return s.to_object("cutter", solid=True)


def cut(ob: bpy.types.Object, cutters: list) -> None:
    """Take the cutters out of a closed piece. The new faces are made of what the cutter is."""
    for cutter in cutters:
        mod = ob.modifiers.new("cut", "BOOLEAN")
        mod.operation, mod.solver, mod.object, mod.material_mode = "DIFFERENCE", "EXACT", cutter, "TRANSFER"
    made = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    ob.modifiers.clear()
    ob.data = made
    for cutter in cutters:
        bpy.data.objects.remove(cutter)


def drop_faces(ob: bpy.types.Object, hidden) -> None:
    """Remove the faces whose every corner `hidden` says nobody can see."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(hidden(v.co) for v in f.verts)], context="FACES")
    bm.to_mesh(ob.data)
    bm.free()


def set_in(ob: bpy.types.Object, finishes: tuple, width: float, depth: float, ring: str = "seal") -> None:
    """Sink each patch made of any of the finishes into the body, with a `ring` of this width round it."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    wanted = {SLOTS.index(f) for f in finishes}
    made = bmesh.ops.inset_region(bm, faces=[f for f in bm.faces if f.material_index in wanted], thickness=width, depth=-depth,
                                  use_even_offset=True, use_boundary=True)
    for f in made["faces"]:
        f.material_index = SLOTS.index(ring)
    bm.to_mesh(ob.data)
    bm.free()


def thin_flat(ob: bpy.types.Object, degrees: float) -> None:
    """Merge neighbouring faces of one finish that are flat to within `degrees`: a coarse grade needs no more."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(degrees), verts=bm.verts, edges=bm.edges, delimit={"MATERIAL"})
    bm.to_mesh(ob.data)
    bm.free()


def joined(name: str, parts: list, flat_deg: float) -> bpy.types.Object:
    """One object from the parts, smooth but for its creases, with each face's finish in its vertex colours.
    Faces flat to within `flat_deg` of each other are merged."""
    wheels = [v for p in parts for v in p.get("wheels", ())]
    for p in parts:
        thin_flat(p, flat_deg)
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    ob = parts[0]
    ob.name = ob.data.name = name
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()
    me = ob.data
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(SMOOTH_DEG))
    weigh = ob.modifiers.new("normals", "WEIGHTED_NORMAL")  # big faces set the shading, so flat sides look flat
    weigh.keep_sharp = True
    bpy.ops.object.modifier_apply(modifier=weigh.name)
    paint_vertices(ob)
    ob["wheels"] = wheels
    return ob


def paint_vertices(ob: bpy.types.Object) -> None:
    """Put each face's colour, and in the alpha 1 for paint or 0.9 times the roughness, into its corners, and
    leave the one material all the vehicles share."""
    me = ob.data
    colour = me.color_attributes.new("Color", "FLOAT_COLOR", "CORNER")
    values = np.zeros((len(me.loops), 4), np.float32)
    for poly in me.polygons:
        rgb, rough = FINISHES[SLOTS[poly.material_index]]
        values[list(poly.loop_indices)] = (*rgb, 1.0 if rough is None else .9 * rough)
    colour.data.foreach_set("color", values.ravel())
    me.color_attributes.active_color = colour
    me.materials.clear()
    me.materials.append(bpy.data.materials.get("road_vehicle") or bpy.data.materials.new("road_vehicle"))
    me.polygons.foreach_set("material_index", np.zeros(len(me.polygons), np.int32))
    me.update()
