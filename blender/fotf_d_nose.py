"""The D car's shell and its cab end, seen from outside: the nose moulding, glazing, lamps and
fittings.

Imported by blender/build_fotf_car.py; nothing here runs on its own. The nose surface is one
formula (nose_depth): in plan three flat facets, the centre one standing proud, with a corner
post on each side turned further back; above the windshield base it leans back. Every nose
part is laid onto that surface, and the cab interior in fotf_d_cab.py uses the same formula
and the same window outlines, so its openings line up with the glass here.

Blender frame: x = the car's left, y = toward the rear, z = up. Origin on the track
centreline at top of rail, under the front face of the nose (the foremost point of the
centre facet). Source tags are explained in the header of build_fotf_car.py.
"""
from __future__ import annotations

import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from fotf_layout import (CORNER_SEG, FLOOR_Z, END_R, FRAME_LAP, FRAME_W, HW, LENGTH_OVER_COUPLERS, PLAIN_END_REACH, SHELL, SILL_Z, WINDOW_R, nose_loop,
                         roof_z)
from fotf_paint import NOSE_LAT, NOSE_UP, SEAM_Y, nose_front
from fotf_parts import (WORK, Car, add_box, add_cyl, apply_modifiers, body_slot, boolean_cut, end_rounding, extrude_section,
                        flank_bands, flank_sheet, inset, livery_uvs, mirror_x, prism, rect, roof_uvs, rounded, section_face,
                        set_mat, shade_smooth, write_image)
from fotf_side import FRAME_RINGS

COUPLER_REACH = 0.40  # [PHOTO]+[CLOUD] coupler face ahead of the nose face
BODY_LEN = LENGTH_OVER_COUPLERS - COUPLER_REACH - PLAIN_END_REACH  # nose face to rear end wall, 20.746 m
SEAM_GAP = 0.006  # the open joint between the nose moulding and the body side, a dark line on the photos

# Nose surface in plan [PHOTO]+[CLOUD]: depth behind the centre facet, by |lat|.
CENTRE_HALF = 0.47  # the centre facet: the end door and its black frame
CENTRE_PROUD = 0.025  # it stands this far ahead of the windshield facets (the step shows as a shadow line)
STEP_W = 0.004  # the step is modelled as a ramp this wide
# The windshield facets turn back 10 degrees. In the Millbrae three-quarter photo (camera
# 36.5 degrees off the axis) the two equal panes are 295 and 215 px wide, and
# cos(t - 36.5) / cos(t + 36.5) = 1.37 gives t = 10 to 12 degrees; the Spotter cloud's depth
# of 0.116 m at 1.05 m off centre picks the lower end.
SIDE_SLOPE = math.tan(math.radians(10))
CREASE = 1.35  # where a windshield facet meets the corner post (head-on photo)
# The corner posts turn back 20 degrees: they look 0.27 to 0.29 m wide on the head-on photo
# and 0.26 to 0.28 m on both three-quarter photos (43 and 36.5 degrees off the axis); one
# flat post 0.28 m wide turned back about 20 degrees fits all four.
POST_SLOPE = math.tan(math.radians(20))
RAKE, RAKE_Z0 = 0.096, 1.75  # [CLOUD] the windshield leans back about 5.5 degrees above its base
NOSE_R = 0.22  # [PHOTO] rounding of the nose's bottom edge, and how far back the top edge starts to curve down
NOSE_TOP_DROP = 0.06  # [PHOTO] commons_63270197: the roof's front lip is only this much lower than the roof
SIDE_R = 0.05  # [PHOTO] the tight rounding where a corner post meets the body side
# [PHOTO] commons_63270197 and commons_67894880 solved together: the white corners reach down to 0.414 m and end
# in a pointed foot at 0.845 m from the middle, beside the dark open space under the anticlimber.
NOSE_BOTTOM_Z = 0.414  # the fascia hangs lower than the body sill
NOSE_CORNER = (0.95, 0.714, 0.60, 0.30)  # lower corners of the fascia: quarter ellipse, centre (|lat|, z) and radii

# Nose features, (|lat|, z) read off the head-on photo [PHOTO]
# The glass edge, anticlockwise. Its foot stays inside the black band painted round it (fotf_paint.MASK_HALF).
WINDSHIELD = [(0.49, 1.630), (0.90, 1.660), (1.13, 1.718), (1.287, 1.785), (1.20, 2.81), (0.49, 2.81)]
FRIT = 0.035  # the black ceramic border inside the glass edge, as the cab's own frames show it
# What can be seen through, behind the wide black borders printed on the glass [PHOTO], anticlockwise:
CLEAR_LEFT = [(0.602, 1.81), (1.246, 1.866), (1.178, 2.60), (0.602, 2.60)]  # the car's left pane, under the destination sign
CLEAR_RIGHT = [(0.586, 1.81), (1.246, 1.878), (1.146, 2.716), (0.578, 2.716)]  # the operator's pane
CAB_DOOR_WINDOW = (-0.31, 0.31, 1.88, 2.62)  # the window in the door between the cab and the saloon: x0, x1, bottom, top
CAB_DOOR_GLASS_Y = 2.44  # its glass, inside the door (the cab's back wall stands at 2.40, the saloon's end door at 2.46)
CLEAR_DOOR = (0.145, 1.81, 2.60)  # the end door's window: half width, bottom, top
DOOR_GLASS = (0.185, 1.60, 2.64)  # half width, bottom, top
END_DOOR_HALF, END_DOOR_TOP = 0.44, 2.956  # the centre (emergency) door in the nose
# Headlight housing: a slanted, rounded pocket with a black rim and two round lamp units.
# Lamps and their housings, from the two photos solved together and read back onto the nose (about 1 cm).
HEADLIGHT_HOUSING = [(0.989, 1.129), (1.003, 1.111), (1.116, 1.136), (1.239, 1.181), (1.31, 1.241), (1.339, 1.34), (1.354, 1.48),
                     (1.355, 1.617), (1.243, 1.596), (1.154, 1.533), (1.101, 1.462), (1.011, 1.199)]
HEADLIGHTS = [(1.242, 1.462, 0.071), (1.166, 1.262, 0.077)]  # |lat|, z, lens radius: upper, lower
# A wedge: its top runs down from a sharp outer corner to a point toward the coupler.
TAIL_HOUSING = [(0.939, 0.508), (1.204, 0.557), (1.267, 0.596), (1.293, 0.712), (1.304, 0.772), (0.898, 0.627), (0.877, 0.585),
                (0.887, 0.518)]
TAILLIGHT = (1.152, 0.634, 0.064)
# [PHOTO] commons_150153902, commons_63270197: seven small LEDs in each headlight's dark reflector, one in the middle
LED_RING, LED_R = 0.034, 0.016
# The narrow covers up each corner post: (top z, bottom z) and the line their middles follow,
# (z, |lat|). [PHOTO] commons_185834212 (Millbrae 2026) and commons_80644044 (MacArthur 2019)
# show flush covers with a dark finger slot at the foot of each pair; the 2016 display car in
# commons_63270197 had open handle recesses there.
POST_COVERS = ((2.750, 2.345), (2.338, 1.930), (1.855, 1.445), (1.438, 1.000))
POST_SLOTS = ((1.925, 1.895), (0.995, 0.965))
POST_LINE = ((0.96, 1.418), (1.44, 1.478), (1.86, 1.500), (1.93, 1.474), (2.75, 1.388))
POST_COVER_HALF = 0.033
# The lamp over the end door: a dark plate bolted into the roof's front edge, with a sunken window
# in which 80 small round lights stand in four rows, every other row half a step aside. [PHOTO]
# commons_158194275 and commons_109969477 at full size; the plate bends with the roof.
MARKER_PLATE = (0.435, 3.058, 3.174)  # half width, bottom, top on the centreline
MARKER_LENS = (0.40, 3.091, 3.141)  # the window in it
MARKER_FRONT, MARKER_BEVEL, MARKER_FLOOR = 0.016, 0.006, -0.010  # ahead of the nose surface; its window's floor is behind it
MARKER_LEDS, MARKER_ROWS, MARKER_LED_R = 20, (0.14, 0.38, 0.62, 0.86), 0.0052  # in a row; the rows' heights in the window
MARKER_BOLTS = (-0.375, -0.1875, 0.0, 0.1875, 0.375)
SIGN = (0.60, 1.13, 2.677, 2.77)  # lat0, lat1, z0, z1 (car's left pane)
ANTICLIMBER = (0.735, 0.678, 0.858)  # half width at the top, bottom, top [PHOTO]
ANTICLIMBER_FOOT = 0.78  # black rubber, wider at the bottom
ANTICLIMBER_RIBS = (0.722, 0.818)  # two rounded ribs with the groove between them at 0.773
SAFETY_CHAIN = (-0.313, 0.576)  # the orange hook on the car's right of the coupler [PHOTO] commons_63270197
# The wiper on the car's right pane (the operator's side): the arm's pivot and tip, and the
# blade parked upright along the pane's outer edge (lat, z0, z1). [PHOTO] commons_63270197
# head-on (about 1.47 mm per pixel on the pane): the twin-bar arm hangs from the top of the pane
# and ends 0.15 m in from its outer edge at about eye height, where the blade stands upright.
# The arm used to run on to z 2.09, 0.86 m long, across the middle of the operator's view.
WIPER = ((-0.87, 2.88), (-1.09, 2.29))
WIPER_BLADE = (-1.12, 2.06, 2.61)
# The opening of the cab's side window: y0, y1, z0, z1 [PHOTO] commons_80644044, with the solved
# camera: the frame's outer edges are at y 0.94 and 1.76, its foot at z 1.87.
CAB_WINDOW = (0.975, 1.725, 1.905, 2.80)
# The opening between the fascia's two legs, where the anticlimber and the coupler sit [PHOTO].
MOUTH = [(-0.86, 0.2), (0.86, 0.2), (0.845, 0.425), (0.793, 0.488), (0.763, 0.628), (0.752, 0.70), (-0.752, 0.70), (-0.763, 0.628),
         (-0.793, 0.488), (-0.845, 0.425)]  # the white corners' inner edges, up behind the anticlimber
CAMERA = (-0.57, 2.92, 0.045)  # [PHOTO] the dome camera above the operator's pane: lat, z, radius
POCKET = 0.03  # INVENTED depth of the lamp pockets (the shell is 0.04 m)
SLOT_DEPTH = 0.022  # INVENTED depth of the finger slots under the corner post covers


def post_outline(top: float, foot: float) -> list[tuple[float, float]]:
    """The four corners of one cover (or slot) up the car's left corner post, anticlockwise."""
    low, high = (float(np.interp(z, *zip(*POST_LINE))) for z in (foot, top))
    w = POST_COVER_HALF
    return [(low - w, foot), (low + w, foot), (high + w, top), (high - w, top)]


def roof_bend(x: float) -> float:
    """How much lower the roof's edge is at lateral position x than on the centreline."""
    return roof_z(float(x)) - roof_z(0.0)


def nose_texture() -> bpy.types.Image:
    """The picture on the front of the nose. The thin parts that lie flush in the moulding (the black
    rims of the lamp pockets, the joints round the corner post covers) are painted here: a thin sheet
    laid on a surface that bends shows as broken lines."""
    # [PHOTO] commons_185834212: a thick black rim round the headlights, a thin one round the tail light
    rims = [rounded(mirror_x(inset(HEADLIGHT_HOUSING, -0.024), side), 0.055) for side in (1, -1)]
    rims += [rounded(mirror_x(inset(TAIL_HOUSING, -0.012), side), 0.02) for side in (1, -1)]
    joints = [mirror_x(post_outline(*cover), side) for cover in POST_COVERS for side in (1, -1)]
    return write_image(nose_front(rims=rims, joints=joints), WORK / "tex" / "nose_front.jpg", quality=90)


def nose_depth(lat, z):
    """Depth of the nose surface behind y = 0. Works on floats and numpy arrays."""
    a = np.minimum(np.abs(lat), HW)
    return (CENTRE_PROUD * np.clip((a - CENTRE_HALF) / STEP_W, 0.0, 1.0)
            + SIDE_SLOPE * np.maximum(0.0, a - CENTRE_HALF)
            + (POST_SLOPE - SIDE_SLOPE) * np.maximum(0.0, a - CREASE)
            + RAKE * np.maximum(0.0, z - RAKE_Z0))


def facet_turn(lat: float) -> Matrix:
    """Rotation that turns a part facing -y to face out of the nose facet at lat."""
    a = abs(lat)
    slope = POST_SLOPE if a > CREASE else SIDE_SLOPE if a > CENTRE_HALF else 0.0
    return Matrix.Rotation(math.copysign(math.atan(slope), lat), 4, "Z")


def nose_sheet(bm: bmesh.types.BMesh, outline: list[tuple[float, float]], lift: float, mat: int = 0,
               hole: list[tuple[float, float]] | None = None, hole_mat: int | None = None) -> None:
    """A sheet lying on the nose surface, `lift` in front of it (negative = set back inside).

    With `hole`, the sheet is the ring between the two outlines and, if hole_mat is given,
    the hole is filled with a second face of that material (frit border and clear glass).
    """
    def ring(points: list[tuple[float, float]]) -> list[bmesh.types.BMVert]:
        return [bm.verts.new((x, float(nose_depth(x, z)) - lift, z)) for x, z in points]

    outer = ring(outline)
    if hole is None:
        faces = [bm.faces.new(outer)]
    else:
        inner = ring(hole)
        edges = [bm.edges.new((r[i - 1], r[i])) for r in (outer, inner) for i in range(len(r))]
        fill = bmesh.ops.triangle_fill(bm, use_beauty=True, edges=edges)["geom"]
        faces = [f for f in fill if isinstance(f, bmesh.types.BMFace)]
    for f in faces:
        f.material_index = mat
    if hole is not None and hole_mat is not None:
        faces.append(bm.faces.new(inner))
        faces[-1].material_index = hole_mat
    bm.normal_update()
    bmesh.ops.reverse_faces(bm, faces=[f for f in faces if f.normal.y > 0])  # face forward (-Y)


def nose_pocket(bm: bmesh.types.BMesh, outline: list[tuple[float, float]], depth: float, mat: int) -> None:
    """A solid to cut a pocket `depth` deep into the nose: its front stands well clear of the
    surface, its back follows the surface. Long edges get extra points so the back bends
    with the facets and the rake."""
    dense = []
    for i, p in enumerate(outline):
        q = outline[(i + 1) % len(outline)]
        n = max(1, math.ceil(math.dist(p, q) / 0.05))
        dense += [(p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n) for k in range(n)]
    front = [bm.verts.new((x, float(nose_depth(x, z)) - 0.08, z)) for x, z in dense]
    back = [bm.verts.new((x, float(nose_depth(x, z)) + depth, z)) for x, z in dense]
    faces = [bm.faces.new(front), bm.faces.new(back)]
    faces += [bm.faces.new((front[i - 1], front[i], back[i], back[i - 1])) for i in range(len(dense))]
    for f in faces:
        f.material_index = mat
    bmesh.ops.triangulate(bm, faces=faces[:2])
    bmesh.ops.recalc_face_normals(bm, faces=[f for f in bm.faces if f.is_valid])


HULL_SLOTS = ["nose_paint", "livery", "paint_white", "roof_white", "underframe", "black_trim", "end_blue",
              "lamp_housing", "anticlimber_rubber", "shell_inner"]  # shell_inner last: Solidify's inner faces take it
# The shell's inside under the cab floor, in the first metres of the car, shows through the opening beside the coupler;
# shell_inner is self-lit, so there it glowed white by night. It takes the anticlimber's black rubber instead.
DARK_INSIDE = (1.2, FLOOR_Z - 0.04)  # behind the nose face, up from the rail


def glazing_cutters(car: Car) -> bpy.types.Object:
    """Solids for every opening in the cab end: both windshields, the end door window, the
    cab side windows and the coupler pocket. Used to cut both the shell and the cab lining."""
    bm = bmesh.new()
    trim = HULL_SLOTS.index("black_trim")
    for side in (1, -1):
        prism(bm, rounded(mirror_x(WINDSHIELD, side), 0.06), "XZ", -0.3, 1.0, trim)
    half, z0, z1 = DOOR_GLASS
    prism(bm, rounded(rect(-half, half, z0, z1), 0.04), "XZ", -0.3, 1.0, trim)
    y0, y1, z0, z1 = CAB_WINDOW
    prism(bm, rounded(rect(y0, y1, z0, z1), 0.08), "YZ", -1.9, 1.9, trim)
    prism(bm, MOUTH, "XZ", -0.5, 1.25, HULL_SLOTS.index("underframe"))
    return car.add("glazing_cutters", bm, HULL_SLOTS)


def detail_cutters(bm: bmesh.types.BMesh) -> None:
    """Pockets in the nose for the lamps and the finger slots of the corner post covers."""
    for side in (1, -1):
        nose_pocket(bm, rounded(mirror_x(HEADLIGHT_HOUSING, side), 0.035), POCKET, HULL_SLOTS.index("lamp_housing"))
        nose_pocket(bm, rounded(mirror_x(TAIL_HOUSING, side), 0.015), POCKET, HULL_SLOTS.index("black_trim"))
        for top, foot in POST_SLOTS:
            nose_pocket(bm, mirror_x(post_outline(top, foot), side), SLOT_DEPTH, HULL_SLOTS.index("black_trim"))
    half, z0, z1 = MARKER_LENS
    xs = np.linspace(-half - 0.006, half + 0.006, 9)
    edge = [(float(x), z0 - 0.006 + roof_bend(x)) for x in xs] + [(float(x), z1 + 0.006 + roof_bend(x)) for x in xs[::-1]]
    nose_pocket(bm, edge, 0.018, HULL_SLOTS.index("black_trim"))


def body_tube(bm: bmesh.types.BMesh) -> None:
    """The body from the rear end wall (its corners rounded by scaling the section) forward to the
    joint with the nose moulding, open at the front."""
    rings = end_rounding(END_R)[::-1]
    face = section_face(bm, BODY_LEN, rings[0][1])
    for i, ((dist, scale), (_, prev)) in enumerate(zip(rings[1:], rings[:-1])):
        face = extrude_section(bm, face, BODY_LEN - dist, scale / prev, keep=i == 0)  # the first face is the rear wall
    face = extrude_section(bm, face, SEAM_Y + SEAM_GAP)
    bmesh.ops.delete(bm, geom=[face], context="FACES_ONLY")


def nose_tube(bm: bmesh.types.BMesh) -> None:
    """The nose moulding, open at the back: its own cross-section from the joint forward, then
    extruded and scaled six times for the rounded top and bottom edges (and the tight side
    edges); a grid cut into the front face is pushed back onto the facets and the rake."""
    back = bm.faces.new([bm.verts.new((x, SEAM_Y, z)) for x, z in nose_loop()])
    face = extrude_section(bm, back, NOSE_R)
    shrink_z = lambda a: 1 - NOSE_R / 1.3 * (1 - math.cos(a))  # noqa: E731
    shrink_x = lambda a: 1 - SIDE_R / HW * (1 - math.cos(a))  # noqa: E731
    steps = np.radians(np.arange(15, 91, 15))
    for prev, a in zip([0.0, *steps], steps):
        face = extrude_section(bm, face, NOSE_R * (1 - math.sin(a)), shrink_x(a) / shrink_x(prev), shrink_z(a) / shrink_z(prev))

    # A grid in the flat front face, so it can take the facets and the rake.
    xs = set(np.round(np.arange(-1.45, 1.46, 0.1), 4))
    for v in (CENTRE_HALF, CENTRE_HALF + STEP_W, CREASE):
        xs |= {v, -v}
    for axis, values in ((0, sorted(xs)), (2, np.arange(0.95, 3.0, 0.1))):
        for value in values:
            cap = [f for f in bm.faces if all(abs(v.co.y) < 1e-6 for v in f.verts)]
            geom = cap + list({e for f in cap for e in f.edges}) + list({v for f in cap for v in f.verts})
            co, no = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
            co[axis], no[axis] = float(value), 1.0
            bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=co, plane_no=no)

    stretch = (1.3 - NOSE_BOTTOM_Z) / (1.3 - SILL_Z)  # the nose mask hangs lower than the sill
    xc, zc, a, b = NOSE_CORNER
    for v in bm.verts:
        if v.co.y <= NOSE_R + 1e-4:
            if v.co.z > 1.95:  # undo most of the top's rounding: the lip over the marker bar is high
                turn = 1 - math.sqrt(max(0.0, 1 - min(1.0, 1 - v.co.y / NOSE_R) ** 2))
                v.co.z = 1.95 + (v.co.z - 1.95) * (1 - NOSE_TOP_DROP / 1.3 * turn) / (1 - NOSE_R / 1.3 * turn)
            v.co.y += float(nose_depth(v.co.x, v.co.z))
            if v.co.z < 1.3:
                v.co.z = 1.3 - (1.3 - v.co.z) * stretch
            # round the lower corners: the square-to-circle map on the corner quadrant
            u, w = (abs(v.co.x) - xc) / a, (zc - v.co.z) / b
            if u > 0 and w > 0:
                k = max(u, w) / math.hypot(u, w)
                v.co.x, v.co.z = math.copysign(xc + a * u * k, v.co.x), zc - b * w * k


def hull_slot(n: Vector, c: Vector) -> int:
    """Material slot of a hull face by its normal and middle."""
    slot = HULL_SLOTS.index
    if n.y > 0.9 and c.y > BODY_LEN - 0.01:
        return slot("end_blue")
    if c.y > SEAM_Y:
        return body_slot(HULL_SLOTS, n)
    # The centre facet's step faces sideways; in the nose paint the sun lit it as a white line beside the door seam. It is
    # the side of the door's black frame and shows as a shadow line.
    if abs(n.x) > 0.7 and c.y < 0.3 and CENTRE_HALF - 0.002 < abs(c.x) < CENTRE_HALF + STEP_W + 0.002:
        return slot("black_trim")
    if n.y < -0.55 or (abs(c.x) < CREASE and c.y < 0.3 and abs(n.z) < 0.5):  # with the step beside the centre door
        return slot("nose_paint")
    return slot("paint_white") if abs(n.z) > 0.5 else slot("livery")  # the moulding's side: white post, then blue


def build_hull(car: Car, extra_cutters: bpy.types.Object) -> bpy.types.Object:
    """The shell: the body tube and the nose moulding, given a wall thickness, with every opening
    cut out."""
    bm = bmesh.new()
    nose_tube(bm)
    body_tube(bm)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        n, c = f.normal, f.calc_center_median()
        assert n.x * c.x > -0.5 and (abs(n.z) < 0.9 or n.z * (c.z - 1.9) > 0), f"a hull face looks inward at {tuple(c)}"
        f.material_index = hull_slot(n, c)
    hull = car.add("body_shell", bm, HULL_SLOTS)

    solid = hull.modifiers.new("shell thickness", "SOLIDIFY")
    solid.thickness, solid.offset = SHELL, -1.0
    solid.material_offset = len(HULL_SLOTS)  # clamps to the last slot: shell_inner
    apply_modifiers(hull)
    cutters = glazing_cutters(car)
    bm = bmesh.new()
    bm.from_mesh(cutters.data)
    detail_cutters(bm)
    bm.from_mesh(extra_cutters.data)
    bm.to_mesh(cutters.data)
    bm.free()
    boolean_cut(hull, cutters)
    for o in (cutters, extra_cutters):
        bpy.data.objects.remove(o, do_unlink=True)
    for poly in hull.data.polygons:
        c = poly.center
        if poly.material_index == len(HULL_SLOTS) - 1 and c.y < DARK_INSIDE[0] and c.z < DARK_INSIDE[1]:
            poly.material_index = HULL_SLOTS.index("anticlimber_rubber")

    # UVs: front elevation for the nose, side elevation for the livery, plan for the roof.
    slot = HULL_SLOTS.index
    mesh = hull.data
    uv = mesh.uv_layers.new(name="UVMap").data
    for poly in mesh.polygons:
        if poly.material_index == slot("nose_paint"):
            for li in poly.loop_indices:
                co = mesh.vertices[mesh.loops[li].vertex_index].co
                uv[li].uv = ((co.x - NOSE_LAT[0]) / (NOSE_LAT[1] - NOSE_LAT[0]), (co.z - NOSE_UP[0]) / (NOSE_UP[1] - NOSE_UP[0]))
    livery_uvs(mesh, slot("livery"), 0.0, BODY_LEN)
    roof_uvs(mesh, slot("roof_white"), 0.0, BODY_LEN)
    shade_smooth(mesh, 40)
    ok, hit, _, _ = hull.ray_cast(Vector((0.9, -1.0, 2.2)), Vector((0, 1, 0)))
    assert ok and hit.y > 5.0, "the windshield opening was not cut"
    ok, hit, _, _ = hull.ray_cast(Vector((2.0, 8.0, 1.4)), Vector((-1, 0, 0)))  # below the windows
    assert ok and abs(hit.x) > 1.5, "the side wall between the doors is missing"
    return hull


def build_glazing(car: Car) -> None:
    """Windshields, end door window and cab side windows: one-sided dark glass facing out."""
    slots = ["glass_frit", "glass_clear"]
    for side, name in ((1, "left"), (-1, "right")):
        bm = bmesh.new()
        nose_sheet(bm, rounded(mirror_x(WINDSHIELD, side), 0.06), -0.025, 0,
                   hole=rounded(mirror_x(CLEAR_LEFT if side > 0 else CLEAR_RIGHT, side), 0.05), hole_mat=1)
        car.add(f"windshield_glass_{name}", bm, slots)
        bm = bmesh.new()
        y0, y1, z0, z1 = [v + FRAME_LAP * k for v, k in zip(CAB_WINDOW, (-1, 1, -1, 1))]  # the frame's outer edge
        flank_bands(bm, (y0, y1, z0, z1), WINDOW_R, FRAME_RINGS, side, 0, seg=CORNER_SEG)
        d = FRAME_W - 0.004
        flank_sheet(bm, y0 + d, y1 - d, z0 + d, z1 - d, -0.013, side, 1, WINDOW_R - d, CORNER_SEG)
        car.add(f"cab_side_glass_{name}", bm, ["rubber", "glass_side"], smooth=50)
    half, z0, z1 = DOOR_GLASS
    clear, c0, c1 = CLEAR_DOOR
    bm = bmesh.new()
    nose_sheet(bm, rounded(rect(-half, half, z0, z1), 0.04), -0.025, 0, hole=rounded(rect(-clear, clear, c0, c1), 0.03), hole_mat=1)
    car.add("end_door_glass", bm, slots)
    # The window of the door between the cab and the saloon: one face toward the cab, in the side windows'
    # glass. From inside each, the sim draws it clear (cabGlass.js from the cab, saloonGlass.js from the saloon).
    bm = bmesh.new()
    bm.faces.new([bm.verts.new((x, CAB_DOOR_GLASS_Y, z)) for x, z in rounded(rect(*CAB_DOOR_WINDOW), 0.105)])
    car.add("cab_door_glass", bm, ["glass_side"])


def lamp_disc(bm: bmesh.types.BMesh, x: float, z: float, r: float, back: float, mat: int, dome: bool = False,
              segments: int = 24) -> None:
    """A round lamp part in a pocket, facing out of the facet at x: a drum 12 mm deep whose
    face is `back` in front of the pocket floor. A dome narrows the face a little."""
    depth = 0.012
    face_y = float(nose_depth(x, z)) + POCKET - back
    add_cyl(bm, (x, face_y + depth / 2, z), r, depth, "Y", mat, segments, r * 0.8 if dome else r, facet_turn(x))


def led_places(x: float, z: float) -> list[tuple[float, float]]:
    """The seven LEDs of a headlight centred at (x, z): one in the middle and six round it."""
    return [(x, z)] + [(x + LED_RING * math.cos(k * math.pi / 3), z + LED_RING * math.sin(k * math.pi / 3)) for k in range(6)]


def marker_point(x: float, z: float, ahead: float) -> tuple[float, float, float]:
    """A point of the lamp over the door: z as on the centreline, `ahead` of the nose surface."""
    z += roof_bend(x)
    return (float(x), float(nose_depth(x, z)) - ahead, z)


def marker_leds() -> list[tuple[float, float]]:
    """Where the 80 small lights stand, as shares (across, up) of the lamp's window."""
    return [((i + (0.25 if row % 2 else 0.75)) / MARKER_LEDS, up) for row, up in enumerate(MARKER_ROWS) for i in range(MARKER_LEDS)]


def marker_texture(size: tuple[int, int] = (640, 64)) -> bpy.types.Image:
    """What glows in the lamp: the tinted window dimly, the small lights brightly, with a halo round each.
    From afar the picture averages to one even amber bar, as on the photos taken underground."""
    w, h = size
    across, up = np.meshgrid((np.arange(w) + 0.5) / w, 1 - (np.arange(h) + 0.5) / h)
    half, z0, z1 = MARKER_LENS
    light = np.full((h, w), 0.0)
    for a, b in marker_leds():
        d = np.hypot((across - a) * 2 * half, (up - b) * (z1 - z0)) / MARKER_LED_R
        light = np.maximum(light, np.where(d < 1, 1.0, 0.45 * np.exp(-((d - 1) / 0.8) ** 2)))
    lens, glow = np.array((0.50, 0.25, 0.04)), np.array((1.0, 0.74, 0.28))  # INVENTED mix, matched by eye
    return write_image(lens + (glow - lens) * light[..., None], WORK / "tex" / "marker_lamp.png")


def build_marker(car: Car) -> None:
    """The amber lamp in the roof's front edge: the plate with its sunken window, the bolts, and the
    glowing floor of the window with a low dome for every small light."""
    half, z0, z1 = MARKER_PLATE
    lens, w0, w1 = MARKER_LENS
    front, edge = MARKER_FRONT, MARKER_FRONT - MARKER_BEVEL
    # One upright cut through the plate, from behind its top edge round the window to behind its foot.
    cut = [(-0.06, z1 + 0.002), (edge, z1), (front, z1 - MARKER_BEVEL), (front, w1), (MARKER_FLOOR, w1), (MARKER_FLOOR, w0),
           (front, w0), (front, z0 + MARKER_BEVEL), (edge, z0), (-0.03, z0)]
    side = [(half, -0.06, False), (half, edge, False), (half - MARKER_BEVEL, front, False), (lens, front, False)]
    inner = [(float(x), front, True) for x in np.linspace(-lens, lens, 17)]
    columns = [(-x, d, o) for x, d, o in side] + inner + side[::-1]  # (across, furthest ahead, is the window open here)
    bm = bmesh.new()
    grid = [[bm.verts.new(marker_point(x, z, min(far, front if not is_open and d == MARKER_FLOOR else d))) for d, z in cut]
            for x, far, is_open in columns]
    for c in range(len(columns) - 1):
        for r in range(len(cut) - 1):
            if r == 4 and columns[c][2] and columns[c + 1][2]:
                continue  # the window: the glowing part fills it
            bm.faces.new((grid[c][r], grid[c][r + 1], grid[c + 1][r + 1], grid[c + 1][r]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-5)
    bm.normal_update()
    assert sum(f.normal.y * f.calc_area() for f in bm.faces) < 0, "the lamp's plate faces backward"
    for x in MARKER_BOLTS:
        for z in ((w1 + z1 - MARKER_BEVEL) / 2, (w0 + z0 + MARKER_BEVEL) / 2):
            px, py, pz = marker_point(x, z, front)
            add_cyl(bm, (px, py, pz), 0.007, 0.004, "Y", 1, 8)
    car.add("marker_bar_housing", bm, ["anticlimber", "black_trim"], smooth=20)

    bm = bmesh.new()
    xs = np.linspace(-lens, lens, 17)
    foot, head = ([bm.verts.new(marker_point(x, z, MARKER_FLOOR)) for x in xs] for z in (w0, w1))
    for i in range(len(xs) - 1):
        bm.faces.new((foot[i], foot[i + 1], head[i + 1], head[i]))
    turns = [math.tau * k / 6 for k in range(6)]
    for across, up in marker_leds():
        x, z = lens * (2 * across - 1), w0 + (w1 - w0) * up
        ring = [bm.verts.new(marker_point(x + MARKER_LED_R * math.cos(t), z + MARKER_LED_R * math.sin(t), MARKER_FLOOR)) for t in turns]
        tip = bm.verts.new(marker_point(x, z, MARKER_FLOOR + 0.005))
        for k in range(6):
            bm.faces.new((ring[k - 1], ring[k], tip))
    bm.normal_update()
    assert all(f.normal.y < 0 for f in bm.faces), "part of the lamp faces backward"
    uv = bm.loops.layers.uv.verify()
    for face in bm.faces:
        for loop in face.loops:
            x, _, z = loop.vert.co
            loop[uv].uv = ((x + lens) / (2 * lens), (z - roof_bend(x) - w0) / (w1 - w0))
    car.add("marker_bar", bm, ["emit_marker"])


def build_lights(car: Car) -> None:
    """Lamps. The glowing lenses are separate objects, each with its own material, so the sim
    can switch them; their housings (reflector, a dark lens behind) stay when they are off."""
    for side, name in ((1, "left"), (-1, "right")):
        bm = bmesh.new()  # what stays when the lamps are off: dark chrome reflectors, the lenses and the headlights' LEDs
        for lat, z, r in HEADLIGHTS + [TAILLIGHT]:
            lamp_disc(bm, side * lat, z, r + 0.014, 0.020, 0)  # dark chrome reflector
            lamp_disc(bm, side * lat, z, r, 0.022, 1 if (lat, z, r) != TAILLIGHT else 2)  # dark lens behind
        for lat, z, _ in HEADLIGHTS:
            for x, zz in led_places(side * lat, z):
                lamp_disc(bm, x, zz, LED_R, 0.024, 3, segments=6)
        car.add(f"lamp_housings_{name}", bm, ["chrome_dark", "lens_off", "lens_off_red", "led_off"])
        bm = bmesh.new()  # lit, the seven LEDs run together into one light [PHOTO] commons_150153902
        for lat, z, _ in HEADLIGHTS:
            lamp_disc(bm, side * lat, z, LED_RING + LED_R * 1.2, 0.026, 0, segments=20)  # flat: a dome let the LEDs through
        car.add(f"headlight_{name}", bm, ["emit_headlight"])
        bm = bmesh.new()
        lat, z, r = TAILLIGHT
        lamp_disc(bm, side * lat, z, r * 0.92, 0.026, 0, dome=True, segments=20)
        car.add(f"taillight_{name}", bm, ["emit_taillight"])

    build_marker(car)

    # Destination sign: a flat panel in the top of the car's left pane, standing on the pane
    # 12 mm behind the nose surface, in front of the glass. Its UVs run 0..1 across it (u to
    # the viewer's right, v up), so the simulator can draw another destination on it.
    lat0, lat1, z0, z1 = SIGN
    bm = bmesh.new()
    corners = [(lat0, z0), (lat1, z0), (lat1, z1), (lat0, z1)]
    face = bm.faces.new([bm.verts.new((x, float(nose_depth(x, z)) + 0.012, z)) for x, z in corners])
    bm.normal_update()
    if face.normal.y > 0:
        face.normal_flip()
    uv = bm.loops.layers.uv.verify()
    for loop in face.loops:
        loop[uv].uv = ((loop.vert.co.x - lat0) / (lat1 - lat0), (loop.vert.co.z - z0) / (z1 - z0))
    car.add("destination_sign_panel", bm, ["destination_sign"])


SIGN_PX = (512, 90)  # the sign texture, about the panel's 0.53 x 0.093 m shape
SIGN_AMBER, SIGN_LINE = (1.0, 0.63, 0.16), (1.0, 0.86, 0.0)  # [PHOTO] the LED colour; the Yellow line's colour


def sign_texture(text: str = "Antioch") -> bpy.types.Image:
    """The default sign picture: a line colour square and the destination in amber on black,
    as on the photos (commons_109969477 shows an orange square and amber lettering). The
    letters are Blender's own font, turned to triangles and filled into the image."""
    w, h = SIGN_PX
    ss = 3  # supersampling, for smooth letter edges
    img = np.zeros((h * ss, w * ss, 3))
    img[int(0.2 * h * ss):int(0.8 * h * ss), int(0.03 * w * ss):int(0.03 * w * ss + 0.6 * h * ss)] = SIGN_LINE
    font = bpy.data.curves.new("sign_text", "FONT")
    font.body, font.size = text, 1.0
    obj = bpy.data.objects.new("sign_text", font)
    bpy.context.scene.collection.objects.link(obj)
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.curves.remove(font)
    pts = np.array([v.co[:2] for v in mesh.vertices])
    mesh.calc_loop_triangles()
    tris = [t.vertices[:] for t in mesh.loop_triangles]
    bpy.data.meshes.remove(mesh)
    lo, hi = pts.min(0), pts.max(0)
    scale = min(0.62 * h / (hi[1] - lo[1]), 0.78 * w / (hi[0] - lo[0])) * ss
    px = np.column_stack([(pts[:, 0] - lo[0]) * scale + 0.16 * w * ss, (h * ss) / 2 + ((hi[1] + lo[1]) / 2 - pts[:, 1]) * scale])
    for a, b, c in tris:  # fill each triangle: pixel centres inside all three edges
        tri = px[[a, b, c]]
        x0, y0 = np.floor(tri.min(0)).astype(int)
        x1, y1 = np.ceil(tri.max(0)).astype(int)
        yy, xx = np.mgrid[y0:y1, x0:x1] + 0.5
        edge = [(tri[i], tri[(i + 1) % 3]) for i in range(3)]
        sides = [(q[0] - p[0]) * (yy - p[1]) - (q[1] - p[1]) * (xx - p[0]) for p, q in edge]
        inside = (np.all([d >= 0 for d in sides], axis=0) | np.all([d <= 0 for d in sides], axis=0))
        img[y0:y1, x0:x1][inside] = SIGN_AMBER
    img = img.reshape(h, ss, w, ss, 3).mean(axis=(1, 3))
    return write_image(img, WORK / "tex" / "destination_sign.png")


WIPER_BARS = 0.035  # [PHOTO] the arm is two parallel bars (a pantograph arm) this far apart


WIPER_PIECES = 5  # straight pieces per bar, so it follows the nose surface
BAR_SIZE = (0.016, 0.012)  # an arm bar's width and depth
BLADE_SIZE = (0.022, 0.018)


def add_bar(bm: bmesh.types.BMesh, mat: int, start: tuple, end: tuple, size: tuple) -> None:
    """A thin bar 3 cm out from the glass from (lat, z) start to end, in straight pieces."""
    (x0, z0), (x1, z1) = start, end
    for t in np.linspace(0, 1, WIPER_PIECES + 1)[:-1]:
        step = 1 / WIPER_PIECES
        a = (x0 + (x1 - x0) * t, z0 + (z1 - z0) * t)
        b = (x0 + (x1 - x0) * (t + step), z0 + (z1 - z0) * (t + step))
        ya, yb = float(nose_depth(*a)) - 0.03, float(nose_depth(*b)) - 0.03
        mid = Vector(((a[0] + b[0]) / 2, (ya + yb) / 2, (a[1] + b[1]) / 2))
        along = Vector((b[0] - a[0], yb - ya, b[1] - a[1]))
        rot = along.to_track_quat("Z", "Y").to_matrix().to_4x4()
        set_mat(bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(mid) @ rot
                                      @ Matrix.Diagonal((*size, along.length, 1))), mat)


def add_wiper(bm: bmesh.types.BMesh, mat: int) -> None:
    """The one wiper, on the operator's pane: two parallel bars from the pivot to the tip, and
    the blade parked upright along the pane's outer edge. [PHOTO] the three head-on photos
    commons_63270197, the Hayward station photo of March 2018 and BART 3004 at Rockridge all
    show one wiper, a twin-bar arm parked hanging down. Also used by the cab (fotf_d_cab.py),
    which the simulator shows when it hides the exterior."""
    (x0, z0), (x1, z1) = WIPER
    across = Vector((-(z1 - z0), x1 - x0)).normalized() * WIPER_BARS / 2
    for side in (-1, 1):
        ox, oz = side * across.x, side * across.y
        add_bar(bm, mat, (x0 + ox, z0 + oz), (x1 + ox, z1 + oz), BAR_SIZE)
    lat, bottom, top = WIPER_BLADE
    add_bar(bm, mat, (lat, bottom), (lat, top), BLADE_SIZE)


def build_nose_parts(car: Car) -> None:
    """Anticlimber, air tanks, wiper and the camera dome. Positions are from the photos,
    the shapes are simplified."""
    half, z0, z1 = ANTICLIMBER
    bm = bmesh.new()
    # (x, y): almost flush with the nose, its ends turned back [PHOTO] commons_185834212, commons_134710448. Black rubber,
    # wider at the bottom, in three steps, with two rounded ribs along its face [PHOTO].
    width = lambda z: float(np.interp(z, (z0, z1), (ANTICLIMBER_FOOT, half)))  # noqa: E731
    steps = np.linspace(z0, z1, 4)
    for lo, hi in zip(steps[:-1], steps[1:]):
        w = width((lo + hi) / 2)
        prism(bm, rounded(rect(-w, w, -0.03, 0.30), 0.09), "XY", float(lo), float(hi), 0)
    for z in ANTICLIMBER_RIBS:
        add_cyl(bm, (0.0, -0.03, z), 0.032, 2 * (width(z) - 0.09), "X", 0, 12)
    car.add("anticlimber", bm, ["anticlimber_rubber"], smooth=35)

    # Under it, dark open space: the draft gear deep behind the coupler, cables across, two brackets and the orange
    # safety chain hook [PHOTO] commons_63270197, commons_67894880.
    bm = bmesh.new()
    add_box(bm, (-0.74, 0.45, 0.30), (0.74, 1.25, z0 + 0.02), 0)
    for x in (-0.45, 0.45):
        add_box(bm, (x - 0.03, 0.18, 0.28), (x + 0.03, 0.45, z0 + 0.01), 1)
    for z, r in ((0.35, 0.016), (0.39, 0.012), (0.62, 0.014)):
        add_cyl(bm, (0.0, 0.30, z), r, 1.0, "X", 1, 8)
    x, z = SAFETY_CHAIN
    add_box(bm, (x - 0.018, 0.10, z - 0.022), (x + 0.018, 0.17, z + 0.022), 2)
    add_cyl(bm, (x, 0.12, z - 0.06), 0.008, 0.10, "Z", 1, 6)  # the chain, hanging from it
    car.add("nose_gear", bm, ["gear_dark", "gear_grey", "orange"], smooth=35)

    bm = bmesh.new()  # the dark air tanks either side of the coupler [PHOTO] commons_63270197
    for side in (1, -1):
        add_cyl(bm, (side * 0.76, 0.80, 0.43), 0.145, 0.34, "Z", 0, 16)
    car.add("nose_tanks", bm, ["underframe"], smooth=40)

    bm = bmesh.new()
    add_wiper(bm, 0)
    lat, z, r = CAMERA
    bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=6, radius=r,
                              matrix=Matrix.Translation((lat, float(nose_depth(lat, z)) - 0.01, z)))
    car.add("wiper_and_camera", bm, ["black_trim"], smooth=40)
