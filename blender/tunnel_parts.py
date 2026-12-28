"""The small parts of the tunnel kit, modelled in Blender as meshes in (along, left, up)
that arrayed and placed (tunnel_geometry.py) then bend onto the track: light fittings,
cable hangers, the steel liner's ring-joint flanges and their bolts, the
centre-wall piers of the double box, the bulkhead ring in the bore before 24th St, signal heads
and switch machines at the crossovers, the posts of the walkway railing in the airport boxes, and in
the Peninsula boxes the yellow cross passage doors with their amber lamps and the orange plates
that point to them.

Imported by build_tunnels.py; reads and writes nothing itself.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix

from tunnel_common import (
    BORE_LEFT, BORE_R, BORE_UP, BOX_LEFT, BOX_TOP, FIN_SEGMENTS, FLANGE,
    FLOOR, LIGHT_ANGLE, PIER_LEFT, PIER_RIGHT, RIB_COUNT, TILE, TILE_RINGS,
    WALK_EDGE, WALK_TOP,
)
from tunnel_geometry import Kit, bore_arc, circle_point, mesh_co

# ------------------------------------------------------------ kit parts

def finish_part(kit: Kit, bm: bmesh.types.BMesh, name: str, materials: list[bpy.types.Material]) -> bpy.types.Mesh:
    """A part modelled in (along, left, up) becomes a mesh in the space the Curve modifier bends."""
    if kit.lateral < 0:  # mirroring turns faces inside out, so turn them back
        bmesh.ops.scale(bm, vec=(1, -1, 1), verts=bm.verts)
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for m in materials:
        mesh.materials.append(m)
    mesh.use_fake_user = True
    return mesh


def box_part(kit: Kit, name: str, boxes: list[tuple], materials: list[bpy.types.Material],
             place: Matrix | None = None) -> bpy.types.Mesh:
    """A part made of boxes (along0, along1, left0, left1, up0, up1, material index), moved
    as a whole by `place` (a fixture is modelled hanging at the origin, then set on the wall)."""
    bm = bmesh.new()
    for a0, a1, l0, l1, u0, u1, mi in boxes:
        centre = ((a0 + a1) / 2, (l0 + l1) / 2, (u0 + u1) / 2)
        made = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(centre) @ Matrix.Diagonal((a1 - a0, abs(l1 - l0), u1 - u0, 1.0)))
        for f in {f for v in made["verts"] for f in v.link_faces}:
            f.material_index = mi
    if place is not None:
        bmesh.ops.transform(bm, matrix=place, verts=bm.verts)
    return finish_part(kit, bm, name, materials)


def on_bore(theta: float, inset: float) -> Matrix:
    """Places a part modelled at the origin (its +up pointing at the lining) on the bore at
    angle theta, `inset` metres inside the flange tips."""
    left, up = circle_point(theta, BORE_R - inset)
    return Matrix.Translation((0, left, up)) @ Matrix.Rotation(theta - math.pi / 2, 4, "X")


def fin_part(kit: Kit, material: bpy.types.Material) -> bpy.types.Mesh:
    """One liner-ring joint: the pair of bolted flanges seen from inside the bore, as a flat
    annulus from the skin to the flange tips. Its texture row is one ring of the atlas."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=FIN_SEGMENTS, radius1=BORE_R + FLANGE + 0.05, radius2=BORE_R, depth=0.0)
    hidden = []
    for f in bm.faces:
        c = f.calc_center_median()
        left, up = BORE_LEFT + c.x, BORE_UP + c.y
        if up < FLOOR - 0.25 or (left > WALK_EDGE + 0.25 and up < WALK_TOP - 0.25):
            hidden.append(f)  # buried in the invert or the walkway
    bmesh.ops.delete(bm, geom=hidden, context="FACES")
    uv = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        mid = math.atan2(f.calc_center_median().x, f.calc_center_median().y)  # 0 at the crown; the seam is at the bottom
        for loop in f.loops:
            x, y = loop.vert.co.x, loop.vert.co.y
            ang = math.atan2(x, y)
            ang += 2 * math.pi * round((mid - ang) / (2 * math.pi))
            loop[uv].uv = (ang / (2 * math.pi) + 0.5, (0.04 if math.hypot(x, y) > BORE_R + 0.01 else 0.96) / TILE_RINGS)
    for v in bm.verts:  # annulus (x, y) is (left, up) about the bore centre
        v.co = (0.0, BORE_LEFT + v.co.x, BORE_UP + v.co.y)
    bm.normal_update()
    if next(iter(bm.faces)).normal.x > 0:  # the face the cab sees looks back down the track
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    return finish_part(kit, bm, "fin", [material])


def bolts_part(kit: Kit) -> bpy.types.Mesh:
    """Bolt heads on the cab-facing side of a ring joint, four to a pocket. Only the bake
    sees them: they leave their shadow and occlusion in the fin texture."""
    bm = bmesh.new()
    a0, a1 = bore_arc(BORE_R + FLANGE)
    n = round((a1 - a0) / (2 * math.pi / RIB_COUNT / 4))
    for i in range(n):
        left, up = circle_point(a0 + (a1 - a0) * (i + 0.5) / n, BORE_R + FLANGE / 2)
        bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=0.02, radius2=0.02, depth=0.03,
                              matrix=Matrix.Translation((-0.015, left, up)) @ Matrix.Rotation(math.pi / 2, 4, "Y"))
    return finish_part(kit, bm, "bolts", [])


# The row of pale blue shapes on the right wall, every 32 m, are the milepost plates (build_mileposts.py);
# the last one before a station looks like a lit box in a blurred frame. There are no cabinets here.


RAIL_LEFT = PIER_RIGHT - 0.08  # the railing stands just in from the walkway's edge
RAIL_UP = (0.5, 1.0)  # its two pipes over the walkway
LAP_M = 0.015  # how far a light fitting's housing goes into the wall, and its tube into the housing


def make_parts(kit: Kit) -> None:
    """Every part of the kit, into kit.parts by name (the materials must already be in kit.materials)."""
    m = kit.materials
    lamp = [m["housing"], m["lamp"]]
    # A fluorescent fitting, tube about 4 ft long, modelled hanging at the origin. These boxes are for the bake of its light:
    # blender/round_wall_lamps.py gives them their real shape afterwards. sections.json
    # has them high on the left of the bores and on the left wall of the box sections.
    # The housing's back goes LAP_M into the wall and the tube LAP_M into the housing: flush, both pairs lay in one plane and
    # could flicker, the most the guard counts in a tunnel (15.5 m2 of housing on tube in one piece). The web
    # copy rounds a tunnel piece's points to about 3.5 mm, so faces closer than about 9 mm still meet (check_flicker).
    fitting = [(-0.63, 0.63, -0.09, 0.09, -0.08, LAP_M, 0), (-0.60, 0.60, -0.06, 0.06, -0.10, -0.08 + LAP_M, 1)]
    assert fitting[0][5] >= 0.012 and fitting[1][5] - fitting[0][4] >= 0.012, "a lamp's housing or tube lies flush again"
    kit.parts["bore_light"] = box_part(kit, "bore_light", fitting, lamp, on_bore(LIGHT_ANGLE, 0.02))
    kit.parts["box_light"] = box_part(kit, "box_light", fitting, lamp, Matrix.Translation((0, BOX_LEFT, 3.15)) @ Matrix.Rotation(-math.pi / 2, 4, "X"))
    # the far track's box beside ours: its lamps hang on the wall the two boxes share, as our own do on our left
    # wall (2025 Cab Cam southbound, 75uZBphGvhE: lamps on the left all along the Peninsula boxes)
    kit.parts["twin_light"] = box_part(kit, "twin_light", fitting, lamp, Matrix.Translation((0, BOX_LEFT + 0.05, 3.15)) @ Matrix.Rotation(math.pi / 2, 4, "X"))
    # [LOOK] in the double box the fittings hang from the ceiling over the walkway
    kit.parts["wide_light"] = box_part(kit, "wide_light", fitting, lamp, Matrix.Translation((0, 1.4, BOX_TOP)))
    # [FILM] the post of the pipe railing along the walkway between the two tracks of the airport extension's wide
    # boxes (film 3:08 to 3:14): about knee and hand high, posts every 2 m or so. Sizes ASSUMED.
    kit.parts["rail_post"] = box_part(kit, "rail_post", [(-0.025, 0.025, -0.025, 0.025, 0.0, RAIL_UP[-1], 0)], [m["services_lit"]],
                                      Matrix.Translation((0, RAIL_LEFT, WALK_TOP)))
    # The Peninsula boxes' cross passage doors and the arrows to them are a model of their own (blender/build_cross_passages.py),
    # as the blue light stations beside them are (blender/build_blue_lights.py).
    kit.parts["pier"] = pier_part(kit, "pier", 6.0, stripes=True)  # [LOOK] the long pier before the Embarcadero switch
    kit.parts["column"] = pier_part(kit, "column", 1.0, stripes=False)  # [LOOK] the columns past it
    kit.parts["wall"] = pier_part(kit, "wall", 6.0, stripes=False)  # the solid centre wall, in 6 m panels
    kit.parts["bulkhead"] = bulkhead_part(kit)
    kit.parts["signal"] = box_part(kit, "signal", SIGNAL, [m["housing"], m["red"], m["steel_dark"]])
    kit.parts["switch_machine"] = box_part(kit, "switch_machine", SWITCH_MACHINE, [m["steel_dark"], m["services"]])
    # [LOOK] the pale hangers of the cable run on the crown, which the film shows as rows of white dashes
    hangers = [(-0.15, 0.15, s * 0.20 - 0.03, s * 0.20 + 0.03, -0.12, -0.09, 0) for s in (-1, 1)]
    kit.parts["bore_bracket"] = box_part(kit, "bore_bracket", hangers, [m["bracket"]], on_bore(math.pi / 2, 0.0))
    kit.parts["fin"] = fin_part(kit, m["fins"])


def planar_uvs(mesh: bpy.types.Mesh, scale: dict[int, float]) -> None:
    """Texture coordinates projected onto each face's own plane, `scale` metres per texture
    repeat by material index (the box lining tile for concrete, half a metre for stripes)."""
    co = mesh_co(mesh)
    vi = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", vi)
    uv = np.zeros((len(mesh.loops), 2))
    for f in mesh.polygons:
        n = np.abs(np.array(f.normal))
        a, b = [(1, 2), (0, 2), (0, 1)][int(n.argmax())]  # the two axes the face spans most
        rep = scale.get(f.material_index, 1.0)
        for li in f.loop_indices:
            p = co[vi[li]]
            uv[li] = (p[a] / rep, p[b] / rep if rep != TILE else 0.25 + p[b] / 20)
    mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", uv.ravel())


def pier_part(kit: Kit, name: str, along: float, stripes: bool) -> bpy.types.Mesh:
    """A pier of the centre wall between the two tracks of the double box: concrete with its
    vertical corners chamfered, a plinth at the foot and a haunch under the roof, a conduit
    running down the face toward our track on clamps, and on the long pier a red and white
    clearance panel on the end facing the train. [LOOK] from the film at s 10045 to 10075 and
    the white pier at the 24th St crossover; sizes ASSUMED."""
    bm = bmesh.new()
    a, chamfer = along / 2, 0.05
    body = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0, (PIER_LEFT + PIER_RIGHT) / 2, (FLOOR + BOX_TOP) / 2))
                                 @ Matrix.Diagonal((along, PIER_LEFT - PIER_RIGHT, BOX_TOP - FLOOR, 1)))
    upright = [e for e in {e for v in body["verts"] for e in v.link_edges} if abs(e.verts[0].co.z - e.verts[1].co.z) > 1]
    bmesh.ops.bevel(bm, geom=upright, offset=chamfer, segments=1, affect="EDGES")
    out = 0.04
    for a0, a1, l0, l1, u0, u1, mi in (
            (-a - out, a + out, PIER_RIGHT - out, PIER_LEFT + out, FLOOR, FLOOR + 0.30, 0),  # plinth
            (-a - 0.25, a + 0.25, PIER_RIGHT - 0.08, PIER_LEFT + 0.08, BOX_TOP - 0.35, BOX_TOP, 0),  # haunch
            *[(a - 0.25, a - 0.17, PIER_RIGHT - 0.07, PIER_RIGHT, u, u + 0.05, 1) for u in (0.6, 1.8, 3.0)]):  # conduit clamps
        made = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(((a0 + a1) / 2, (l0 + l1) / 2, (u0 + u1) / 2))
                                     @ Matrix.Diagonal((a1 - a0, l1 - l0, u1 - u0, 1)))
        for f in {f for v in made["verts"] for f in v.link_faces}:
            f.material_index = mi
    made = bmesh.ops.create_cone(bm, cap_ends=False, segments=8, radius1=0.035, radius2=0.035, depth=BOX_TOP - 0.35 - 0.3,
                                 matrix=Matrix.Translation((a - 0.21, PIER_RIGHT - 0.045, (0.3 + BOX_TOP - 0.35) / 2)))
    for f in {f for v in made["verts"] for f in v.link_faces}:
        f.material_index = 1
    if stripes:  # on the end the train comes toward, 0.4 m wide, 0.4 to 1.6 m up
        made = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((-a - 0.006, (PIER_LEFT + PIER_RIGHT) / 2, 1.0))
                                     @ Matrix.Diagonal((0.01, 0.4, 1.2, 1)))
        for f in {f for v in made["verts"] for f in v.link_faces}:
            f.material_index = 2
    # Its top stands on the roof and its foot on the floor: those faces lie in the lining's planes, where they can only
    # flicker, never be seen (39 m2 under the roof of Colma's yard box).
    hidden = [f for f in bm.faces if all(abs(v.co.z - BOX_TOP) < 1e-4 for v in f.verts) or all(abs(v.co.z - FLOOR) < 1e-4 for v in f.verts)]
    bmesh.ops.delete(bm, geom=hidden, context="FACES_ONLY")
    m = kit.materials
    mesh = finish_part(kit, bm, name, [m["pier_lining"], m["services"], m["stripes"]])
    planar_uvs(mesh, {0: TILE, 1: 1.0, 2: 0.5})
    return mesh


BULKHEAD_S = 4179.0  # [FILM] the camera passes it at film frame 33132 (s 4178 on film_alignment.json)
BULKHEAD_ALONG, BULKHEAD_INNER = 0.9, BORE_R - 0.25  # [LOOK] a collar about a metre thick standing well proud of the rings


def bulkhead_part(kit: Kit) -> bpy.types.Mesh:
    """The heavy ring that crosses the ring bore before 24th St ([FILM] frames 33100 to 33132):
    a steel collar from the skin in to well inside the flange tips, dark, with a yellow placard
    on the right. Only the arc above the walkway and the trackbed is built."""
    n = 36
    front, back = -BULKHEAD_ALONG / 2, BULKHEAD_ALONG / 2
    outer, inner = BORE_R + FLANGE, BULKHEAD_INNER
    bm = bmesh.new()
    rings = {}
    for r in (outer, inner):  # each edge runs from the walkway top round to the trackbed at its own radius
        a0, a1 = bore_arc(r)
        for x in (front, back):
            rings[x, r] = [bm.verts.new((x, *circle_point(a0 + (a1 - a0) * i / n, r))) for i in range(n + 1)]
    for i in range(n):  # the face toward the train, the inside of the collar, the far face (materials are two-sided)
        for p, q in (((front, outer), (front, inner)), ((front, inner), (back, inner)), ((back, inner), (back, outer))):
            bm.faces.new((rings[p][i], rings[p][i + 1], rings[q][i + 1], rings[q][i]))
    left, up = circle_point(math.radians(200), inner)  # the placard, low on the right
    sign = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((front - 0.01, left, up + 0.2)) @ Matrix.Diagonal((0.02, 0.35, 0.25, 1)))
    for f in {f for v in sign["verts"] for f in v.link_faces}:
        f.material_index = 1
    return finish_part(kit, bm, "bulkhead", [kit.materials["steel_dark"], kit.materials["sign_yellow"]])


# BART has wayside signal lights at its interlockings (BART podcast, March 2017, https://www.bart.gov/node/26476:
# "500-plus switch machines ... as well as all the wayside signal lights"). [LOOK] the film shows a red light low
# on the left at each crossover (sections.json signals): black case, red lamp over a dark one, on a short post.
SIGNAL = [(-0.06, 0.06, 2.10, 2.22, FLOOR, 1.0, 2), (-0.15, 0.15, 2.0, 2.32, 1.0, 1.75, 0),
          (-0.155, -0.15, 2.07, 2.25, 1.47, 1.65, 1), (-0.155, -0.15, 2.07, 2.25, 1.12, 1.30, 2)]
# BART's switch machines are Alstom (formerly General Railway Signal) G55s (BART Board agenda packet,
# 24 September 2009, https://www.bart.gov/sites/default/files/docs/agendas/09-24-09%2520agenda%2520packet.PDF).
# Its size and the side it stands on are ASSUMED: a low box on the right at the switch points, two throw rods.
SWITCH_MACHINE = [(-0.7, 0.7, -1.95, -1.45, -0.42, -0.12, 0), (-0.65, 0.65, -1.92, -1.48, -0.12, -0.08, 1),
                  *[(x - 0.02, x + 0.02, -1.45, 0.84, -0.25, -0.21, 1) for x in (-0.3, 0.3)]]
