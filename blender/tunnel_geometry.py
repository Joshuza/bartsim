"""Tunnel geometry: the cross-section of each kit and the Blender machinery that bends it
onto the real centerline.

skin_profile and service_profiles give the outlines of the lining and of what runs along it
(handrail, conduits, cable trays) in (left, up). sweep sweeps an outline along the track as a
curve with a bevel profile and gives the lining its texture coordinates; arrayed and placed
put copies of a part (light, ring joint, pier) along the track with a Curve modifier. Kit
holds what one run shares: the calibration of how this Blender maps profiles, the profile
curves, the part meshes and the materials.

Imported by build_tunnels.py; reads and writes nothing itself.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix

from tunnel_common import (
    BORE_LEFT, BORE_R, BORE_UP, BOX_LEFT, BOX_RIGHT, BOX_TOP, FLANGE, FLOOR, PIER_RIGHT, RIB_COUNT,
    LIGHT_PHASE, RIB_HALF, RING, TILE, VARIANTS, Track, WALK_EDGE, WALK_TOP, WIDE_LEFT,
)
from tunnel_clearance import walk_setback


# ------------------------------------------------------------ cross-sections

def circle_point(theta: float, r: float) -> tuple[float, float]:
    """A point of the bore; theta runs from the left springline (0) over the crown (pi/2)."""
    return BORE_LEFT + r * math.cos(theta), BORE_UP + r * math.sin(theta)


def bore_arc(r: float) -> tuple[float, float]:
    """Angles where a circle of radius r meets the walkway top (left) and the floor (right)."""
    return math.asin((WALK_TOP - BORE_UP) / r), math.pi - math.asin((FLOOR - BORE_UP) / r)


# The twin box's floor lies this far under ours. It is swept along our track, while the other track's slab top
# (build_track.py INVERT) stands 1 cm over FLOOR measured from its own rail. Where that rail runs about 1 cm under
# ours the two floors met in one plane, which can flicker (22 m2 at the Transbay Tube's Oakland end,
# s 16770 to 16790).
TWIN_UNDER_M = 0.03


# [FILM] the sloped top corners of the short box between Colma and Daly City: metres along the roof and down the
# wall, measured in the ride film at its south mouth against the 5 m between the walls. Good to about 0.1 m.
HAUNCH_ACROSS_M, HAUNCH_DOWN_M = 0.9, 0.6


# Where a bay reaches further left (far_shift), the wide roof's picture stretches from here on, just past the lamps at 1.4 m,
# so the shade baked round each lamp stays with it.
WIDE_HOLD_M = 1.7


def skin_profile(kit: str) -> np.ndarray:
    """The lining as one polyline: up the walkway face, along its top, around the lining, and
    back along the floor to where it started (texture v runs along it)."""
    foot = [(WALK_EDGE, FLOOR), (WALK_EDGE, WALK_TOP)]
    if kit == "wide":  # walkway up to the piers, then down into the other track's bay
        body = [(PIER_RIGHT, WALK_TOP), (PIER_RIGHT, FLOOR), (WIDE_LEFT, FLOOR), (WIDE_LEFT, BOX_TOP), (WIDE_HOLD_M, BOX_TOP), (BOX_RIGHT, BOX_TOP), (BOX_RIGHT, FLOOR)]
        return np.array([*foot, *body, (WALK_EDGE, FLOOR)])
    if kit == "twin":  # the other track's box beside ours: shared wall, floor, far wall, roof, closed
        wall, floor = BOX_LEFT + 0.05, FLOOR - TWIN_UNDER_M  # just behind our left wall, whose back the sim does not draw
        return np.array([(wall, floor), (WIDE_LEFT, floor), (WIDE_LEFT, BOX_TOP), (wall, BOX_TOP), (wall, floor)])
    if kit == "haunchleft":  # the slope across the box's top left corner, and the same on the right
        return np.array([(BOX_LEFT, BOX_TOP - HAUNCH_DOWN_M), (BOX_LEFT - HAUNCH_ACROSS_M, BOX_TOP)])
    if kit == "haunchright":
        return np.array([(BOX_RIGHT + HAUNCH_ACROSS_M, BOX_TOP), (BOX_RIGHT, BOX_TOP - HAUNCH_DOWN_M)])
    if kit == "box":
        body = [(BOX_LEFT, WALK_TOP), (BOX_LEFT, BOX_TOP), (BOX_RIGHT, BOX_TOP), (BOX_RIGHT, FLOOR)]
        return np.array([*foot, *body, (WALK_EDGE, FLOOR)])
    r = BORE_R + FLANGE if kit == "steel" else BORE_R
    a0, a1 = bore_arc(r)
    step = 2 * math.pi / RIB_COUNT
    marks = [a0]
    k = math.ceil((a0 - step / 2) / step)
    while (rib := step / 2 + k * step) < a1 - 0.03:  # ribs sit symmetric about the crown
        if rib > a0 + 0.03:
            marks.append(rib)
        k += 1
    marks.append(a1)
    arc, half = [circle_point(a0, r)], RIB_HALF / r
    for a, b in zip(marks, marks[1:]):
        if kit != "steel":
            arc += [circle_point(a + (b - a) * f, r) for f in (1 / 3, 2 / 3, 1.0)]
        elif b == marks[-1]:
            arc += [circle_point((a + b) / 2, r), circle_point(b, r)]
        else:  # a rib at b: a tooth from the skin in to the flange tips, with a flat tip that catches light
            tip = 0.4 * half * r / BORE_R
            arc += [circle_point((a + b) / 2, r), circle_point(b - half, r), circle_point(b - tip, BORE_R), circle_point(b + tip, BORE_R), circle_point(b + half, r)]
    return np.array([*foot, *arc, (WALK_EDGE, FLOOR)])


def along_profile(kit: str, outline: np.ndarray) -> np.ndarray:
    """Each outline point's place in the lining's texture, 0 to 1 along the profile. The twin box borrows
    the box's lining read from the far track, which runs the other way: its left wall, with the lamps, is
    the wall it shares with us. So each side takes the box's own stretch of texture, and the pools baked
    under the lamps fall on that wall and on the roof beside it."""
    length = lambda p: np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])  # noqa: E731
    if kit.startswith("haunch"):  # the lining's own stretch of wall and roof round that corner
        box = length(skin_profile("box"))
        corner, ends = (box[3], (-HAUNCH_DOWN_M, HAUNCH_ACROSS_M)) if kit == "haunchleft" else (box[4], (-HAUNCH_ACROSS_M, HAUNCH_DOWN_M))
        return np.array([corner + e for e in ends]) / box[6]
    if kit != "twin":
        return length(outline) / length(outline)[-1]
    box = length(skin_profile("box"))  # foot, walkway edge, wall foot, wall top, roof's far end, far wall's foot, foot
    return np.array([box[6], box[5], box[4], box[3], box[3] - (BOX_TOP - FLOOR + TWIN_UNDER_M)]) / box[6]


def polygon(cx: float, cy: float, r: float, n: int = 6) -> list[tuple[float, float]]:
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def service_profiles(kit: str) -> list[list[tuple[float, float]]]:
    """Closed outlines of everything that runs the length of the tunnel: handrail, conduits,
    cable trays. [LOOK] positions from the station-end stills; sizes ASSUMED."""
    if kit in ("litbox", "litwide"):  # [FILM] the Peninsula and Colma boxes: a bare right wall and two thin
        # cables on the roof (film 6:00, 7:00, 8:51; Cab Cam yYVpPqd66FA 49 s), the box's handrail on its walkway
        cables = [polygon(-0.6 + 0.15 * i, BOX_TOP - 0.03, 0.015) for i in range(2)]
        return ([polygon(BOX_LEFT - 0.10, WALK_TOP + 1.0, 0.022)] if kit == "litbox" else []) + cables
    if kit == "box":
        rail = polygon(BOX_LEFT - 0.10, WALK_TOP + 1.0, 0.022)
        bank = [polygon(BOX_RIGHT + 0.07, 2.9 + 0.13 * i, 0.045) for i in range(6)]
        low = [polygon(BOX_LEFT - 0.07, WALK_TOP + 0.12 + 0.11 * i, 0.04) for i in range(3)]
        roof = [polygon(-0.6 + 0.16 * i, BOX_TOP - 0.07, 0.045) for i in range(4)]
        return [rail, *bank, *low, *roof]
    if kit == "wide":  # [LOOK] a dense conduit run along the ceiling
        bank = [polygon(BOX_RIGHT + 0.07, 2.9 + 0.13 * i, 0.045) for i in range(6)]
        roof = [polygon(-1.4 + 0.16 * i, BOX_TOP - 0.07, 0.045) for i in range(12)]
        return [*bank, *roof]  # the other track's rails are track_other.glb's
    r = BORE_R - 0.06
    wall = BORE_LEFT + math.sqrt(BORE_R ** 2 - (WALK_TOP + 1.0 - BORE_UP) ** 2)
    rail = polygon(wall - 0.10, WALK_TOP + 1.0, 0.022)
    left = [polygon(*circle_point(math.radians(a), r), 0.04) for a in (66, 70, 74)]  # upper left bundle
    right = [polygon(*circle_point(math.radians(a), r), 0.04) for a in (126, 130)]  # upper right
    x, y = circle_point(math.radians(90), BORE_R - 0.09)
    crown = [(x - 0.22, y), (x + 0.22, y), (x + 0.22, y + 0.05), (x - 0.22, y + 0.05)]  # cable run on the crown
    x, y = circle_point(math.radians(196), BORE_R - 0.02)
    tray = [(x, y), (x + 0.25, y), (x + 0.25, y + 0.08), (x, y + 0.08)]  # cable tray, right wall: 0.25 m clears a car on the 131 m curve
    return [rail, *left, *right, crown, tray]

# ------------------------------------------------------------ Blender helpers


def link(obj: bpy.types.Object) -> bpy.types.Object:
    bpy.context.scene.collection.objects.link(obj)
    return obj


def discard(*objs: bpy.types.Object) -> None:
    for o in objs:
        data = o.data
        bpy.data.objects.remove(o)
        if data is not None and data.users == 0:
            (bpy.data.curves if isinstance(data, bpy.types.Curve) else bpy.data.meshes).remove(data)


def curve_object(name: str, polylines: list, dims: str, profile: bpy.types.Object | None = None,
                 cyclic: bool = False) -> bpy.types.Object:
    """Poly curves through the given point lists. 3D paths stay upright (Z-up twist) and can
    carry a bevel profile; 2D ones are profiles."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = dims
    if dims == "3D":
        cu.twist_mode = "Z_UP"
    else:
        cu.fill_mode = "NONE"
    for pts in polylines:
        sp = cu.splines.new("POLY")
        sp.points.add(len(pts) - 1)
        sp.points.foreach_set("co", [c for p in pts for c in (*p, *([0.0] * (3 - len(p))), 1.0)])
        sp.use_cyclic_u = cyclic
    if profile is not None:
        cu.bevel_mode, cu.bevel_object, cu.use_fill_caps = "OBJECT", profile, False
    return link(bpy.data.objects.new(name, cu))


def realized(obj: bpy.types.Object) -> bpy.types.Mesh:
    dg = bpy.context.evaluated_depsgraph_get()
    return bpy.data.meshes.new_from_object(obj.evaluated_get(dg), depsgraph=dg)


def mesh_co(mesh: bpy.types.Mesh) -> np.ndarray:
    co = np.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def calibrate() -> tuple[np.ndarray, float]:
    """How this Blender maps a bevel profile and a Curve modifier onto a path (the test
    build_track.py makes): (profile (x, y) -> (left, up) basis, object y sign that means left)."""
    prof = curve_object("cal_profile", [[(1, 0), (2, 0), (2, 1)]], "2D")
    swept = curve_object("cal_sweep", [[(0, 0, 0), (0, 10, 0)]], "3D", prof)
    mesh = realized(swept)
    start = [np.array([-c[0], c[2]]) for c in mesh_co(mesh) if abs(c[1]) < 1e-4]
    p10, p20, p21 = sorted(start, key=np.linalg.norm)
    basis = np.column_stack([p20 - p10, p21 - p20])
    assert np.allclose(basis @ basis.T, np.eye(2), atol=1e-4), f"profile does not map rigidly: {basis}"
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=0.1, matrix=Matrix.Translation((5, 1, 0)))
    probe = bpy.data.meshes.new("cal_probe")
    bm.to_mesh(probe)
    bm.free()
    path = curve_object("cal_path", [[(0, 0, 0), (0, 10, 0)]], "3D")
    arr = link(bpy.data.objects.new("cal_array", probe))
    mod = arr.modifiers.new("curve", "CURVE")
    mod.object, mod.deform_axis = path, "POS_X"
    got = mesh_co(realized(arr)).mean(0)
    assert abs(got[1] - 5) < 1e-3 and abs(abs(got[0]) - 1) < 1e-3, f"Curve modifier does not map x to arclength: {got}"
    discard(swept, prof, arr, path)
    bpy.data.meshes.remove(mesh)
    return basis, (1.0 if got[0] < 0 else -1.0)


class Kit:
    """Everything shared by one run: calibration, profile curves, part meshes, materials."""

    def __init__(self) -> None:
        self.basis, self.lateral = calibrate()
        self.to_profile = np.linalg.inv(self.basis)
        self.profiles: dict[str, bpy.types.Object] = {}
        self.materials: dict[str, bpy.types.Material] = {}
        self.parts: dict[str, bpy.types.Mesh] = {}
        self.skins: dict[str, list[bpy.types.Material]] = {}  # lining materials per kit, tunnel_materials.skin_materials

    def profile(self, key: str, polylines: list, cyclic: bool) -> bpy.types.Object:
        if key not in self.profiles:
            pts = [[tuple(self.to_profile @ np.array(p)) for p in line] for line in polylines]
            self.profiles[key] = curve_object(f"profile_{key}", pts, "2D", cyclic=cyclic)
        return self.profiles[key]


# ------------------------------------------------------------ sweeping and arraying
def segment_u(s: np.ndarray, shift: np.ndarray, lit: np.ndarray, flip: np.ndarray) -> np.ndarray:
    """Texture u at arclength s in a segment: s / TILE - shift, or that mirrored about the light's
    place in the tile (lit) or about the middle of the tile's first ring (between lights). Both
    pivots sit mid-ring, so joints land on joints and the hangers' every-fourth rings on theirs."""
    u = np.asarray(s) / TILE - shift
    return np.where(flip, 2 * np.where(lit, LIGHT_PHASE, RING / 2) / TILE - u, u)


def sweep(kit: Kit, track: Track, name: str, key: str, ring_s: np.ndarray, material,
          textured: bool, u0: float = 0.0, segs: tuple | None = None, far_shift=None, shape=None) -> bpy.types.Object:
    """Sweep profile `key` ("skin_steel", "services_box", ...) along the track through the
    points at ring_s. Textured sweeps get u = arclength in tiles (minus u0), v = distance
    along the profile, and are checked against the intended section. With `segs` = (edges,
    shifts, material indices) a face in segment i gets u = s / TILE - shifts[i] and material
    material[indices[i]] (material is then a list), so each light segment carries its own pool;
    u0 there is a whole number of tiles taken off only to keep u small. `far_shift(s)` moves the
    profile's far-left points (the wide kit's far wall, at WIDE_LEFT) that many metres further
    left at arclength s, so the bay follows where the other track really runs. `shape(s, left, up)` gives
    how far (left, up) each point of the outline moves at s (the Oakland wye's boxes, oakland_wye.py)."""
    kind = key.split("_")[1]
    lines = [skin_profile(kind)] if textured else service_profiles(kind)
    origin = track.pos(ring_s[0])
    pts = track.pos(ring_s) - origin
    path = curve_object(f"path_{name}", [[tuple(p) for p in pts]], "3D", kit.profile(key, lines, cyclic=not textured))
    mesh = realized(path)
    discard(path)
    mesh.name = name
    obj = link(bpy.data.objects.new(name, mesh))
    obj.location = origin
    mesh.materials.append(material[0] if isinstance(material, list) else material)
    if not textured:
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(mesh)
        bm.free()
        mesh.shade_smooth()
        return obj
    lu = lines[0]
    n, k = len(ring_s), len(lu)
    co = mesh_co(mesh)
    assert len(co) == n * k, f"{name}: sweep made {len(co)} vertices, expected {n}x{k}"
    chord = np.diff(pts, axis=0)
    chord /= np.linalg.norm(chord, axis=1)[:, None]
    tan = np.vstack([chord[:1], chord[:-1] + chord[1:], chord[-1:]])  # a poly curve turns at the bisector
    # The end rings stand square to the track, on Track.frame's tangent as a joint's plate does (plate()). Square to the
    # last 0.5 m chord they turned a quarter of that chord's bend away from the plate: 7 mm at 2.75 m on the Oakland
    # wye's curve, a slit riders saw out through (north main s 21722).
    tan[0], tan[-1] = track.frame(float(ring_s[0]))[0], track.frame(float(ring_s[-1]))[0]
    tan /= np.linalg.norm(tan, axis=1)[:, None]
    lefts = np.column_stack([-tan[:, 1], tan[:, 0], np.zeros(n)])
    lefts /= np.linalg.norm(lefts, axis=1)[:, None]
    ups = np.cross(tan, lefts)
    want = pts[:, None] + lu[None, :, :1] * lefts[:, None] + lu[None, :, 1:] * ups[:, None]
    orders = {"ring-major": co.reshape(n, k, 3), "profile-major": co.reshape(k, n, 3).transpose(1, 0, 2)}
    errs = {o: float(np.abs(g - want).max()) for o, g in orders.items()}
    order = min(errs, key=errs.get)
    assert errs[order] < 0.06, f"{name}: swept section is {errs[order] * 100:.1f} cm off the profile ({errs})"
    idx = np.arange(n * k)
    ring, prof = (idx // k, idx % k) if order == "ring-major" else (idx % n, idx // n)
    for end in (0, n - 1):  # the curve object turned its end rings to the end chords; set them square
        here = ring == end
        co[here] = want[end, prof[here]]
    if far_shift is not None:
        far = lu[prof, 0] >= WIDE_LEFT - 1e-6
        co[far] += np.asarray(far_shift(ring_s[ring[far]]))[:, None] * lefts[ring[far]]
    if shape is not None:
        out, over = shape(ring_s[ring], lu[prof, 0], lu[prof, 1])
        co += out[:, None] * lefts[ring] + over[:, None] * ups[ring]
    walk = np.abs(lu[prof, 0] - WALK_EDGE) < 1e-6  # the walkway's edge, set back on tight curves
    co[walk] += walk_setback(track, ring_s[ring[walk]])[:, None] * lefts[ring[walk]]
    mesh.vertices.foreach_set("co", co.ravel())
    mesh.update()
    along = along_profile(kind, lu)
    vi = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", vi)
    u = ring_s[ring][vi] / TILE - u0
    if segs is not None:  # per face: the texture phase of its light segment, and lit or flat material
        edges, shifts, mats, flips = segs
        for extra in material[1:]:
            mesh.materials.append(extra)
        tot = np.empty(len(mesh.polygons), np.int32)
        mesh.polygons.foreach_get("loop_total", tot)
        face_of = np.repeat(np.arange(len(tot)), tot)
        face_s = np.bincount(face_of, ring_s[ring][vi]) / tot
        seg = np.clip(np.searchsorted(edges, face_s) - 1, 0, len(shifts) - 1)
        f = seg[face_of]
        u = segment_u(ring_s[ring][vi], shifts[f], mats[f] < VARIANTS, flips[f]) - u0  # u0: whole tiles, same look
        mesh.polygons.foreach_set("material_index", mats[seg].astype(np.int32))
    uv = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
    uv.data.foreach_set("uv", np.column_stack([u, along[prof][vi]]).ravel())
    mesh.update()
    normals = np.empty(len(mesh.polygons) * 3)
    centres = np.empty(len(mesh.polygons) * 3)
    areas = np.empty(len(mesh.polygons))
    mesh.polygons.foreach_get("normal", normals)
    mesh.polygons.foreach_get("center", centres)
    mesh.polygons.foreach_get("area", areas)
    starts = np.empty(len(mesh.polygons), np.int32)
    mesh.polygons.foreach_get("loop_start", starts)
    fr = ring[vi][starts]  # each face's own ring: on a long bend the mean point is outside the tunnel
    axis = pts[fr] + BORE_LEFT * lefts[fr] + (BORE_UP + 0.5) * ups[fr]
    facing = np.einsum("ij,ij->i", normals.reshape(-1, 3), axis - centres.reshape(-1, 3))
    if (np.sign(facing) * areas).sum() < 0:  # the lining faces the track
        mesh.flip_normals()
    mesh.shade_smooth()
    mesh.set_sharp_from_angle(angle=math.radians(35))
    return obj


def arrayed(kit: Kit, track: Track, name: str, part: bpy.types.Mesh, first_s: float, pitch: float,
            count: int, a: float, b: float, v_step: float = 0.0, v_first: float = 0.0) -> bpy.types.Object:
    """Copies of a part every `pitch` metres along the track between a and b (Array + Curve
    modifiers on a path through every centerline point), realized to a mesh."""
    s = np.concatenate([[a], track.s[(track.s > a + 1e-6) & (track.s < b - 1e-6)], [b]])
    origin = track.pos(a)
    path = curve_object(f"path_{name}", [[tuple(p) for p in track.pos(s) - origin]], "3D")
    mesh = part.copy()
    mesh.use_fake_user = False
    mesh.transform(Matrix.Translation((first_s - a, 0, 0)))
    if v_first and mesh.uv_layers.active:
        uv = np.empty(len(mesh.loops) * 2)
        mesh.uv_layers.active.data.foreach_get("uv", uv)
        uv[1::2] += v_first
        mesh.uv_layers.active.data.foreach_set("uv", uv)
    obj = link(bpy.data.objects.new(name, mesh))
    arr = obj.modifiers.new("array", "ARRAY")
    arr.fit_type, arr.count = "FIXED_COUNT", count
    arr.use_relative_offset, arr.use_constant_offset = False, True
    arr.constant_offset_displace = (pitch, 0, 0)
    arr.offset_v = v_step
    cur = obj.modifiers.new("curve", "CURVE")
    cur.object, cur.deform_axis = path, "POS_X"
    out = link(bpy.data.objects.new(name, realized(obj)))
    out.location = origin
    discard(obj, path)
    return out


def placed(kit: Kit, track: Track, name: str, part: bpy.types.Mesh, positions: list[float], a: float, b: float,
           v_offsets: list[float] | None = None, l_offsets: list[float] | None = None) -> bpy.types.Object:
    """Copies of a part at the given arclengths between a and b, bent onto the track; copy i
    has its texture v moved by v_offsets[i] (the fin atlas row) and is moved l_offsets[i] m further left."""
    bm = bmesh.new()
    for i, s in enumerate(positions):
        n0, f0 = len(bm.verts), len(bm.faces)
        bm.from_mesh(part)
        bm.verts.ensure_lookup_table()
        bmesh.ops.translate(bm, verts=bm.verts[n0:], vec=(s - a, l_offsets[i] if l_offsets else 0.0, 0))
        if v_offsets is not None and v_offsets[i]:
            bm.faces.ensure_lookup_table()
            uvl = bm.loops.layers.uv.active
            for f in bm.faces[f0:]:
                for loop in f.loops:
                    loop[uvl].uv.y += v_offsets[i]
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for m in part.materials:
        mesh.materials.append(m)
    out = arrayed(kit, track, name, mesh, a, 1.0, 1, a, b)
    bpy.data.meshes.remove(mesh)
    return out


def grid_positions(a: float, b: float, pitch: float, phase: float) -> tuple[float, int]:
    """First position and count of the global grid phase + k * pitch inside [a, b)."""
    k0 = math.ceil((a - phase) / pitch - 1e-9)
    k1 = math.ceil((b - phase) / pitch - 1e-9)
    return phase + k0 * pitch, max(0, k1 - k0)
