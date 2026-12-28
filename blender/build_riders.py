"""Make assets/people/riders.glb: the passengers in the trains, still, seen through the windows: sitting, and standing
once the seats are taken.

  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \\
      --python blender/build_riders.py -- FOLDER_WITH_PEOPLE_GLB OUT_FOLDER

Every person of people.glb is posed at one moment of their sitting clip (blender/build_people_rocketbox.py), with the heels
of the short ones brought down to the floor, and thinned out to TRIANGLES. They keep their place in the people's picture, so the sim draws them in the same material
(sim/src/riders.js) and this file carries no picture of its own.

Every person also stands, still at one moment of their idle, phone or call clip, as "standerNN": the origin
between their feet, facing +z, as pipeline/rider_standing.py gives the standing places. They stand three times over:
hands free, and with the right hand on a pole ("standerpoleNN") or up on a strap or the overhead rail
("standerupNN"), put there by an IK constraint on the arm.

A rider's origin is the foot of the seat's back on the floor, facing +z in the finished file, which is how
rider_places (fotf_saloon_seats.py) gives the seats. How far a person sits from the back of the seat differs
with their size, coat and bag: each one is slid back until they touch it.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_people_rocketbox import FACE_KEEP_M, FACE_SAME_M, torn_face  # noqa: E402
from fotf_saloon_parts import PAD, SPINE  # noqa: E402

TRIANGLES = 1500  # of about 2,940: at 1,100 a seated rider's headphones, hair and collar still broke up from the next seat
# The thinning spares the skin these bones move, and the open edges of clothes (collars, lapels, hems; a seam of the picture is one too): spent evenly,
# it turned fingers into claws, cut faces and tore collars into spikes, seen through open doors.
KEEP_BONES = ("Hand", "Finger", "Head")
FACE_TRIES = 10  # and is run again at most this often until it tears no triangle of the face
BUDGET_TRIES = 8  # thin_out lowers its ratio at most this often to keep to TRIANGLES
KEEP_FACTOR = 1.0  # Decimate's vertex_group_factor: how much dearer a spared edge is to collapse
KEEP_SHARE = 0.8  # an open edge's vertex weight; at 1 it would never collapse and the riders would keep twice their triangles
HAND_HEAD_SHARE = 0.8  # the hands' and head's (1 never collapses: a seated rider kept up to 1,935 triangles)
# A triangle whose picture holds a line this much darker than its corners are (0 to 1) is a crease: the slit between the
# lips, an eyelid, a shoe's stripe. Thinned, a bigger triangle took the line into its picture and drew it across the cheek or
# the toe as a black tear. Their corners never collapse; the budget is spent from the rest of the body.
CREASE_DROP = 0.25
CREASE_SAMPLES = 6  # a side, over each triangle's picture
# Inside the head and the shoes are parts nobody sees: the mouth's inside, the eye sockets, a shoe's inside. Thinned, the
# face or the shoe sank behind them and they showed through as black tears at the mouth's corners and shards in a toe.
# So the triangles there that no ray from outside reaches are sunk HIDDEN_SINK_M deeper first, towards the middle
# of the head or foot: left out, they opened as holes round the eyes once thinned.
HIDDEN_BONES = ("Head", "Foot", "Toe")
HIDDEN_RAYS = 64  # directions tried over the sphere, those within 85 degrees of the triangle's face used
HIDDEN_REACH_M = 0.5  # a ray that meets nothing this far out has got out
HIDDEN_SINK_M = 0.015
BAND_THIN_M, BAND_LONG_M = 0.035, 0.19  # a headphones' band is a hoop 3 cm wide and 20 cm or more across
CUP_M = 0.09  # and its cups are made of round parts up to this wide beside the band's ends
CUP_NEAR_M = 0.04  # so near them
HEAD_TOP_M = 0.4  # both within this of the top of the head
SEAM_M = 1e-5  # the seams of the picture split a vertex in two at one place
PRESS_M = 0.02  # a back sinks this far into the pad
BACK_FROM_M = 0.50  # the part of the seat's back that a sitter leans on starts this far above the floor

KNEE_ROOM_M = 0.76  # from the foot of a seat's back to the back of the seat ahead (SEAT_PITCH less its shell)
KNEES_FROM_M = 0.42  # lower than this the feet may reach under the seat ahead
FEET_M = 0.12  # a standing person's feet are what is lower than this
FEET_UP_M = 0.14  # a sitter's feet are what is lower than this over the floor (data/people/shape977/rider_feet.py)
HEEL_M = 0.05  # the back of a foot, where the heel is
HEEL_DOWN_M = 0.004  # a heel this near the floor stands on it
HEEL_ROUNDS = 4  # turns of a foot toward flat: each takes the heel most of the way down
FOOT_OUT_M = 0.30  # a sitter's foot reaches no further than this to the side of the seat's middle: the wall is 0.35 off
STAND_POSES = ("idle", "phone", "call")  # the clips people.glb has for standing still; the phone is in the left hand
# Where a standing rider's right wrist goes when the hand holds on, from between their feet: (to their right, ahead,
# height: a share of their height when under 1, else metres over the floor). It is a few centimetres short of the grip
# of pipeline/rider_standing.py GRIPS, the hand round the tube. pole: a tube of the three-way pole 0.08 m to the
# right and 0.41 m ahead, at chest height; up: the overhead rail or a strap bar 0.31 m to the right and 1.89 m over the
# floor (blender/fotf_saloon_plan.py RAIL_Z 2.88 less FLOOR_Z 0.99), held from below. riders.glb keeps where each
# wrist ended up ("wrist" in the node's extras), so sim/test-models/riderHolds.test.js can check the hand is on what it holds.
# The operators in the cabs of passing trains (sim/src/passingCab.js): who, and where the right and the left wrist rest at
# the desk of that cab: to their right, ahead of the foot of the seat's back, over the cab's floor. Measured down onto the car
# files: the desk's near edge is 0.62 m up in the Fleet of the Future, 0.89 m in the A car and 0.81 m in the C car. Each
# sits in the plain sitting clip, looking ahead and with no phone.
OPERATORS = {
    "fotf": ("person12", (0.17, 0.46, 0.71), (-0.17, 0.46, 0.71)),
    "legacy": ("person01", (0.04, 0.45, 0.97), (-0.24, 0.43, 0.97)),
    "legacy_c": ("person01", (0.17, 0.52, 0.89), (-0.17, 0.52, 0.89)),
}
ELBOW_DOWN = Vector((0.0, 0.0, -1.0))  # beside the body: held out as in the clip, one went through the C car's wall
HOLDS = {"pole": (0.07, 0.35, 0.75), "up": (0.29, 0.05, 1.83)}


def pad_front(height: np.ndarray) -> np.ndarray:
    """How far in front of the foot of the seat's back its pad is, at heights above the floor."""
    back = [(z, y + thick) for (y, z), thick in list(zip(SPINE, PAD))[6:]]
    return np.interp(height, [z for z, _ in back], [y for _, y in back])


def world_mesh(body) -> bpy.types.Mesh:
    """The body's mesh as its bones pose it now, in world space."""
    seen = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = bpy.data.meshes.new_from_object(seen)
    mesh.transform(body.matrix_world)
    return mesh


def ik(rig, bone: str, at, chain: int = 2) -> tuple[bpy.types.Object, bpy.types.Constraint]:
    """An IK constraint on a bone and the chain above it, pulling its end to a new empty at `at`."""
    target = bpy.data.objects.new("ik_target", None)
    target.location = at
    bpy.context.collection.objects.link(target)
    constraint = rig.pose.bones[bone].constraints.new("IK")
    constraint.target = target
    constraint.chain_count = chain
    return target, constraint


def foot_points(body, floor: float) -> dict:
    """Each foot's heel and ball: the lowest point of the back and of the front 5 cm of the foot (they face -y, so the
    back is +y, and their left is +x)."""
    mesh = world_mesh(body)
    at = np.array([v.co for v in mesh.vertices])
    bpy.data.meshes.remove(mesh)
    low = at[at[:, 2] < floor + FEET_UP_M]
    # each low point goes to the nearer foot bone: a seated person may keep both feet on one side of the middle
    rig = body.find_armature()
    bones = {side: np.array((rig.matrix_world @ rig.pose.bones[f"{body.name[:8]}_{side}Foot"].head)[:2]) for side in ("Left", "Right")}
    nearer_left = np.linalg.norm(low[:, :2] - bones["Left"], axis=1) < np.linalg.norm(low[:, :2] - bones["Right"], axis=1)
    out = {}
    for side, mine in (("Left", nearer_left), ("Right", ~nearer_left)):
        foot = low[mine]
        if not len(foot):
            continue  # this foot is off the floor altogether, as a crossed leg's is
        back, front = foot[foot[:, 1] > foot[:, 1].max() - HEEL_M], foot[foot[:, 1] < foot[:, 1].min() + HEEL_M]
        out[side] = (back[back[:, 2].argmin()], front[front[:, 2].argmin()])
    return out


def feet_in(body, rig, held: dict) -> None:
    """Draw in a foot that reaches past FOOT_OUT_M to the side, by IK on the foot (its turn kept): the men's sitting clip
    spreads the left foot 47 cm out, through the car's wall at a window seat."""
    mesh = world_mesh(body)
    at = np.array([v.co for v in mesh.vertices])
    bpy.data.meshes.remove(mesh)
    low = at[at[:, 2] < at[:, 2].min() + FEET_UP_M]
    for side, sign in (("Left", 1.0), ("Right", -1.0)):  # their left is +x
        out = (sign * low[:, 0]).max() - FOOT_OUT_M
        if out <= 0:
            continue
        bone = rig.pose.bones[f"{body.name[:8]}_{side}Foot"]
        now = rig.matrix_world @ bone.matrix
        now.translation = rig.matrix_world @ bone.tail
        held[side] = ik(rig, bone.name, (0, 0, 0), chain=3)
        held[side][1].use_rotation = True
        held[side][0].matrix_world = Matrix.Translation((-sign * out, 0.0, 0.0)) @ now
        print(f"[riders] {body.name[:8]} {side} foot drawn in {100 * out:.0f} cm")
    bpy.context.view_layer.update()


def heels_down(body, rig) -> list:
    """Bring the heels of a short rider down to the floor: their soles hung up to 45 mm over it, on tiptoe. Each
    foot turns about its ball, as far as its heel is up, and the leg follows by IK on the foot (its turn kept), a few
    rounds over. Returns the targets and constraints, to take away once the mesh is made."""
    mesh = world_mesh(body)
    floor = min(v.co.z for v in mesh.vertices)
    bpy.data.meshes.remove(mesh)
    held = {}
    feet_in(body, rig, held)
    before = {side: heel[2] - floor for side, (heel, _) in foot_points(body, floor).items()}
    for _ in range(HEEL_ROUNDS):
        for side, (heel, ball) in foot_points(body, floor).items():
            gap = heel[2] - floor
            if abs(gap) < HEEL_DOWN_M:
                continue
            bone = rig.pose.bones[f"{body.name[:8]}_{side}Foot"]
            now = rig.matrix_world @ bone.matrix
            now.translation = rig.matrix_world @ bone.tail
            turn = -math.asin(max(-1.0, min(1.0, gap / max(heel[1] - ball[1], 0.05))))
            about = Vector(ball)
            pivot = Matrix.Translation(about) @ Matrix.Rotation(turn, 4, "X") @ Matrix.Translation(-about)
            if side not in held:
                held[side] = ik(rig, bone.name, (0, 0, 0), chain=3)
                held[side][1].use_rotation = True
            held[side][0].matrix_world = pivot @ now
        bpy.context.view_layer.update()
    # A turn that left the heel higher than it was is taken back (one sitter's heel went from 14 to 124 mm up)
    for side, (heel, _) in foot_points(body, floor).items():
        if side in held and heel[2] - floor > before.get(side, 0.0) + HEEL_DOWN_M:
            target, constraint = held.pop(side)
            rig.pose.bones[f"{body.name[:8]}_{side}Foot"].constraints.remove(constraint)
            bpy.data.objects.remove(target)
            bpy.context.view_layer.update()
            print(f"[riders] {body.name[:8]} {side} heel left as it was: turning it down lifted it")
    left = {side: (heel[2] - floor, ball[2] - floor) for side, (heel, ball) in foot_points(body, floor).items()}
    print(f"[riders] {body.name[:8]} heel and ball over the floor: " + ", ".join(f"{k} {1000 * h:.0f} and {1000 * b:.0f} mm" for k, (h, b) in left.items()))
    return list(held.values())


def turn_about(rig, bone, pivot: Vector, was: Vector, now: Vector) -> None:
    """Turn a pose bone about a world point so the world direction `was` becomes `now`."""
    spin = Matrix.Translation(pivot) @ was.rotation_difference(now).to_matrix().to_4x4() @ Matrix.Translation(-pivot)
    bone.matrix = rig.matrix_world.inverted() @ spin @ rig.matrix_world @ bone.matrix
    bpy.context.view_layer.update()


def reach_out(body, rig, hand: tuple[float, float, float]) -> float:
    """Put the right wrist (the head of the hand bone) at a point given from between the feet as HOLDS gives it, by
    turning the upper arm and forearm: a two-bone solve on where the shoulder, elbow and wrist are, the elbow kept in
    the plane the clip bends it in. Blender's IK pulls a bone's tail, and after the glTF import the forearm's tail is
    some 0.38 m from the wrist, so the IK put the hand over or behind the head. Returns how far it missed."""
    mesh = world_mesh(body)
    at = np.array([v.co for v in mesh.vertices])
    bpy.data.meshes.remove(mesh)
    feet = at[at[:, 2] < at[:, 2].min() + FEET_M]
    middle = (feet[:, :2].min(axis=0) + feet[:, :2].max(axis=0)) / 2
    right, ahead, height = hand
    floor, tall = at[:, 2].min(), at[:, 2].max() - at[:, 2].min()
    # they face -y, so their right is -x
    goal = Vector((float(middle[0] - right), float(middle[1] - ahead), float(floor + (height * tall if height < 1 else height))))
    return bend_arm(body, rig, "Right", goal)


def bend_arm(body, rig, side: str, goal: Vector, elbow_to: Vector | None = None) -> float:
    """Put that side's wrist at a point in the world (reach_out). elbow_to: the way the elbow points, else as in the clip.
    Returns how far it missed."""
    p = f"{body.name[:8]}_{side}"
    upper, fore, wrist_bone = rig.pose.bones[p + "Arm"], rig.pose.bones[p + "ForeArm"], rig.pose.bones[p + "Hand"]
    world = lambda b: rig.matrix_world @ b.head  # noqa: E731
    shoulder, elbow, wrist = world(upper), world(fore), world(wrist_bone)
    a, b = (elbow - shoulder).length, (wrist - elbow).length
    to_goal = goal - shoulder
    d = min(to_goal.length, a + b - 1e-4)
    along = to_goal.normalized()
    bend = (elbow - shoulder).cross(wrist - shoulder)  # the plane the clip bends the arm in
    if bend.length < 1e-6:
        bend = Vector((0, 0, 1)).cross(along)
    out = bend.normalized().cross(along).normalized()
    if out.dot(elbow - shoulder) < 0:
        out = -out  # the elbow stays on the side it was
    if elbow_to:
        out = (elbow_to - along * elbow_to.dot(along)).normalized()
    x = (a * a - b * b + d * d) / (2 * d)
    new_elbow = shoulder + along * x + out * math.sqrt(max(0.0, a * a - x * x))
    turn_about(rig, upper, shoulder, elbow - shoulder, new_elbow - shoulder)
    elbow, wrist = world(fore), world(wrist_bone)
    turn_about(rig, fore, elbow, wrist - elbow, goal - elbow)
    miss = (world(wrist_bone) - goal).length
    print(f"[riders] {body.name[:8]} {side.lower()} wrist {miss:.3f} m from where it holds on")
    return miss


def posed(body, clip, name: str, hand: tuple[float, float, float] | None = None) -> bpy.types.Object:
    """The person's mesh as it is in the middle of the clip, without its bones; hand: where the right hand holds on.
    A sitter's heels are brought down to the floor."""
    rig = body.find_armature()
    rig.animation_data_create()
    rig.animation_data.action = clip
    if clip.slots:
        rig.animation_data.action_slot = clip.slots[0]
    bpy.context.scene.frame_set(int(sum(clip.frame_range) / 2))
    held = []
    if hand:
        reach_out(body, rig, hand)
    wrist = rig.matrix_world @ rig.pose.bones[f"{body.name[:8]}_RightHand"].head if hand else None
    if name == "rider":
        held += heels_down(body, rig)
    mesh = world_mesh(body)
    for target, constraint in held:
        for bone in rig.pose.bones:
            if constraint in bone.constraints.values():
                bone.constraints.remove(constraint)
                break
        bpy.data.objects.remove(target)
    bpy.context.view_layer.update()
    still = bpy.data.objects.new(body.name.replace("person", name).replace("_body", ""), mesh)
    bpy.context.collection.objects.link(still)
    if wrist is not None:
        still["wrist"] = list(wrist)  # in this frame until on_their_feet moves them
    spare(still, body)
    print(f"[riders] {still.name}: {sink_hidden(still, body)} hidden triangles sunk")
    return still


def headphones(body, spot: np.ndarray) -> np.ndarray:
    """1 for each vertex of a pair of headphones: the band, a thin loose strip over the head, and the cups at its ends.
    Thinned at all, the band breaks in two and the cups go. spot: each vertex's place, one number for a seam's two."""
    at = np.array([v.co for v in body.data.vertices])
    part = np.arange(spot.max() + 1)[spot]
    edges = np.array([e.vertices[:] for e in body.data.edges])
    while True:  # each loose part takes the lowest number any of its vertices has
        low = np.full(part.max() + 1, part.max())
        np.minimum.at(low, part[edges[:, 0]], part[edges[:, 1]])
        np.minimum.at(low, part[edges[:, 1]], part[edges[:, 0]])
        new = np.minimum(part, low[part])
        if (new == part).all():
            break
        part = new
    sizes = {k: np.ptp(at[part == k], axis=0) for k in np.unique(part)}
    out = np.zeros(len(at))
    head = at[:, 2].max() - HEAD_TOP_M
    for k, size in sizes.items():
        if size.min() < BAND_THIN_M and np.sort(size)[1] > BAND_LONG_M and at[part == k, 2].min() > head:
            out[part == k] = 1.0
    if not out.any():
        return out
    band = at[out > 0]
    low, high = band.min(axis=0) - CUP_NEAR_M, band.max(axis=0) + CUP_NEAR_M
    low[1], high[1], low[2] = low[1] - CUP_M, high[1] + CUP_M, low[2] - CUP_M
    side = np.abs(at[:, 0] - band[:, 0].mean()) > np.ptp(band[:, 0]) / 2 - CUP_NEAR_M
    for k, size in sizes.items():
        mine = part == k
        if CUP_M / 2 < size.max() <= CUP_M and side[mine].all() and (at[mine] > low).all() and (at[mine] < high).all():
            out[mine] = 1.0
    return out


_shades = {}


def shade_of(image) -> np.ndarray:
    """The picture's brightness, 0 to 1, rows from the bottom as Blender keeps them, read once."""
    if image.name not in _shades:
        w, h = image.size
        pixels = np.empty(w * h * 4, np.float32)
        image.pixels.foreach_get(pixels)
        _shades[image.name] = pixels.reshape(h, w, 4)[..., :3].mean(axis=2)
        del pixels
    return _shades[image.name]


def creases(still) -> np.ndarray:
    """1 at the corners of every triangle whose picture holds a dark line (CREASE_DROP), else 0."""
    out = np.zeros(len(still.data.vertices))
    image = next((i for i in bpy.data.images if i.size[0] and i.size[1]), None)
    if image is None or not still.data.uv_layers.active:
        return out
    shade = shade_of(image)
    h, w = shade.shape
    uv = np.empty(len(still.data.loops) * 2)
    still.data.uv_layers.active.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    n = CREASE_SAMPLES
    weights = np.array([(i / n, j / n, 1 - (i + j) / n) for i in range(n + 1) for j in range(n + 1 - i)])
    corners = [k for k, b in enumerate(weights) if b.max() == 1]
    for p in still.data.polygons:
        if p.loop_total != 3:
            continue
        at = (weights @ uv[list(p.loop_indices)]) % 1
        seen = shade[(at[:, 1] * (h - 1)).astype(int), (at[:, 0] * (w - 1)).astype(int)]
        if seen[corners].mean() - seen.min() > CREASE_DROP:
            out[list(p.vertices)] = 1.0
    return out


def sink_hidden(still, body) -> int:
    """Sink the corners that only triangles of HIDDEN_BONES' skin nobody can see have (every ray from them meets the body
    again) HIDDEN_SINK_M towards the middle of their head or foot. Returns how many triangles were hidden."""
    groups = {g.index: g.name for g in body.vertex_groups if any(k in g.name for k in HIDDEN_BONES)}
    part = []  # by vertex: "Head", "Left" or "Right" (a foot), or None
    for v in body.data.vertices:
        weights = [(g.weight, groups[g.group]) for g in v.groups if g.group in groups]
        total = sum(w for w, _ in weights)
        name = max(weights)[1] if weights else ""
        part.append(None if total <= 0.5 else "Head" if "Head" in name else "Left" if "Left" in name else "Right")
    mesh = still.data
    tree = BVHTree.FromPolygons([v.co for v in mesh.vertices], [p.vertices for p in mesh.polygons])
    golden = math.pi * (3 - math.sqrt(5))
    rays = [Vector((math.cos(golden * i) * math.sqrt(1 - z * z), math.sin(golden * i) * math.sqrt(1 - z * z), z))
            for i, z in ((i, 1 - 2 * (i + 0.5) / HIDDEN_RAYS) for i in range(HIDDEN_RAYS))]
    hidden, seen = set(), set()
    count = 0
    for p in mesh.polygons:
        if all(part[i] for i in p.vertices):
            start = p.center + p.normal * 5e-4
            if all(tree.ray_cast(start, ray, HIDDEN_REACH_M)[0] is not None for ray in rays if ray.dot(p.normal) > 0.087):
                hidden.update(p.vertices)
                count += 1
                continue
        seen.update(p.vertices)
    middles = {}
    for key in ("Head", "Left", "Right"):
        mine = [mesh.vertices[i].co for i in range(len(part)) if part[i] == key]
        if mine:
            middles[key] = sum(mine, Vector()) / len(mine)
    for i in hidden - seen:
        v = mesh.vertices[i]
        towards = middles[part[i]] - v.co
        v.co += towards.normalized() * min(HIDDEN_SINK_M, towards.length / 2)
    return count


def spare(still, body) -> None:
    """Put into still's "keep" group what the thinning should leave: the skin of KEEP_BONES (the posed mesh keeps the
    body's vertex order) and every vertex on an open edge."""
    if not KEEP_FACTOR:
        return
    bones = {g.index for g in body.vertex_groups if any(k in g.name for k in KEEP_BONES)}
    keep = np.zeros(len(still.data.vertices))
    for v in body.data.vertices:
        keep[v.index] = min(1.0, sum(g.weight for g in v.groups if g.group in bones))
    at = np.array([v.co for v in body.data.vertices])
    _, spot = np.unique((at / SEAM_M).round(), axis=0, return_inverse=True)
    spot = spot.ravel()
    faces = {}
    for p in still.data.polygons:
        for k in p.edge_keys:
            faces[k] = faces.get(k, 0) + 1
    edges = np.zeros(len(keep))
    for (a, b), n in faces.items():
        if n == 1:
            edges[[a, b]] = 1.0
    phone = body.vertex_groups.get(body.name[:8] + "_Phone")
    held = np.zeros(len(keep))  # the phone, a thin box: thinned at all it falls apart into black slivers
    if phone:
        for v in body.data.vertices:
            held[v.index] = max((g.weight for g in v.groups if g.group == phone.index), default=0.0)
    worn = headphones(body, spot)
    still["worn"] = int(sum(worn[p.vertices[0]] > 0 for p in still.data.polygons))  # their triangles come on top of TRIANGLES
    keep = np.maximum.reduce([keep * HAND_HEAD_SHARE, edges * KEEP_SHARE, (held > 0.5).astype(float), worn, creases(still)])
    group = still.vertex_groups.new(name="keep")
    for i in np.flatnonzero(keep > 0):
        group.add([int(i)], float(keep[i]), "REPLACE")
    print(f"[riders] {still.name}: {int((keep > 0).sum())} of {len(keep)} vertices spared")


def thin_out(obj) -> None:
    """Thin the mesh to about TRIANGLES, again with more corners held until it tears no face triangle that was whole: a
    torn one carries far more of the picture than its size should (build_people_rocketbox.py torn_face)."""
    budget, person = TRIANGLES + obj.pop("worn", 0), int(obj.name[-2:]) - 1
    full = bpy.data.objects.new(obj.name + "_full", obj.data.copy())  # its normals, for normals_from
    bpy.context.collection.objects.link(full)
    full.matrix_world = obj.matrix_world
    before = torn_face(full.data, person)  # the full body's own, as inside the mouth
    held = set()
    for tries in range(1, FACE_TRIES + 1):
        thin_once(obj, budget)
        torn = [c for c in torn_face(obj.data, person) if min(((c - b).length for b in before), default=1.0) > FACE_SAME_M]
        if not torn:
            break
        print(f"[face] {obj.name} try {tries}: {len(torn)} torn triangles")
        reach = FACE_KEEP_M * tries  # wider each time: a large triangle's corners lie far from its middle
        held |= {v.index for v in full.data.vertices if min((v.co - c).length for c in torn) < reach}
        thinned, obj.data = obj.data, full.data.copy()
        bpy.data.meshes.remove(thinned)
        obj.vertex_groups["keep"].add(list(held), 1.0, "REPLACE")
    else:
        raise RuntimeError(f"{obj.name}: the face still tears after {FACE_TRIES} tries")
    normals_from(obj, full)
    bpy.data.meshes.remove(full.data)


def thin_once(obj, budget: int) -> None:
    """Thin the mesh to about `budget` triangles. The "keep" group (spare) goes last, so the ratio is lowered until the
    count holds: Decimate stops short of its ratio when much of the mesh is spared."""
    mod = obj.modifiers.new("thin", "DECIMATE")
    mod.ratio = min(1.0, budget / sum(len(p.vertices) - 2 for p in obj.data.polygons))
    mod.use_collapse_triangulate = True
    if obj.vertex_groups.get("keep"):
        mod.vertex_group = "keep"
        mod.invert_vertex_group = True  # Decimate spares the edges whose vertices weigh least: keep 1 weighs 0
        mod.vertex_group_factor = KEEP_FACTOR
        for _ in range(BUDGET_TRIES):
            made = len(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.polygons)
            if made <= budget * 1.03:
                break
            mod.ratio *= budget / made
    with bpy.context.temp_override(active_object=obj, object=obj, selected_objects=[obj]):
        bpy.ops.object.modifier_apply(modifier=mod.name)


def normals_from(obj, full) -> None:
    """Give the thinned body the normals of its full one at the same place. Thinned, a trouser leg kept some 40 corners whose
    normals leaned down, so under the car's lamps it was darker than the full body that takes its place within 4 m of the
    camera (nearRiders.js), and the swap showed."""
    mod = obj.modifiers.new("normals", "DATA_TRANSFER")
    mod.object = full
    mod.use_loop_data = True
    mod.data_types_loops = {"CUSTOM_NORMAL"}
    mod.loop_mapping = "POLYINTERP_NEAREST"
    with bpy.context.temp_override(active_object=obj, object=obj, selected_objects=[obj]):
        bpy.ops.object.modifier_apply(modifier=mod.name)


def on_the_floor(obj) -> None:
    """Lay whatever of a sitter is under the car's floor (z 0) onto it: thinning out moves the corners of a toe that
    was turned down onto the floor (heels_down) a few millimetres below it."""
    for v in obj.data.vertices:
        v.co.z = max(v.co.z, 0.0)


def slide_back(at: np.ndarray) -> float:
    """How far ahead a sitter must go for their back to press on the seat's pad."""
    leaning = (at[:, 2] > BACK_FROM_M) & (at[:, 2] < SPINE[-1][1])
    ahead = -at[leaning, 1]  # in front of the hips
    return float((pad_front(at[leaning, 2]) - ahead).max() - PRESS_M)


def seat_them(obj) -> float:
    """Slide the person back against the seat (Blender frame: they face -y). Returns how far their knees reach."""
    at = np.array([v.co for v in obj.data.vertices])
    slide = slide_back(at)
    obj.data.transform(Matrix.Translation((0.0, -slide, 0.0)))
    return float((-at[at[:, 2] > KNEES_FROM_M, 1]).max() + slide)


def on_their_feet(obj) -> None:
    """Move a standing person so the middle between their feet is the origin."""
    at = np.array([v.co for v in obj.data.vertices])
    feet = at[at[:, 2] < FEET_M]
    middle = (feet[:, :2].min(axis=0) + feet[:, :2].max(axis=0)) / 2
    obj.data.transform(Matrix.Translation((-middle[0], -middle[1], -at[:, 2].min())))
    if "wrist" in obj:  # moved the same, and written as the file has it: y up, z ahead (export_yup)
        x, y, z = obj["wrist"][0] - middle[0], obj["wrist"][1] - middle[1], obj["wrist"][2] - at[:, 2].min()
        obj["wrist"] = [round(float(x), 4), round(float(z), 4), round(float(-y), 4)]


def standers(bodies: list, plain: bpy.types.Material, hold: str = "") -> list:
    """Every person standing, at one moment of a standing clip, in turn idle, phone and call; hold: what their right
    hand holds on to (HOLDS), named into theirs: standerpole01."""
    out = []
    for i, body in enumerate(bodies):
        pose = STAND_POSES[(i + len(hold)) % len(STAND_POSES)]
        clip = next(a for a in bpy.data.actions if a.name.startswith(f"{body.name[:8]}_{pose}"))
        stander = posed(body, clip, f"stander{hold}", HOLDS.get(hold))
        thin_out(stander)
        on_their_feet(stander)
        stander.data.materials.clear()
        stander.data.materials.append(plain)
        print(f"[riders] {stander.name} {pose}: {len(stander.data.polygons)} triangles")
        out.append(stander)
    return out


def operators(bodies: list, plain: bpy.types.Material) -> list:
    """Whoever sits in the cab of each kind of train (OPERATORS), with every triangle they have: there are few."""
    out = []
    for kind, (person, *wrists) in OPERATORS.items():
        body = next(b for b in bodies if b.name.startswith(person))
        clip = bpy.data.actions[f"{person}_sit"]
        first = posed(body, clip, "rider")
        slide = slide_back(np.array([v.co for v in first.data.vertices]))
        bpy.data.objects.remove(first)
        rig = body.find_armature()
        for side, (right, ahead, height) in zip(("Right", "Left"), wrists):
            bend_arm(body, rig, side, Vector((-right, slide - ahead, height)), ELBOW_DOWN)
        mesh = world_mesh(body)
        mesh.transform(Matrix.Translation((0.0, -slide, 0.0)))
        operator = bpy.data.objects.new(f"operator_{kind}", mesh)
        bpy.context.collection.objects.link(operator)
        on_the_floor(operator)
        mesh.materials.clear()
        mesh.materials.append(plain)
        out.append(operator)
    return out


def main() -> None:
    source, out = (Path(p) for p in sys.argv[sys.argv.index("--") + 1:])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(source / "people.glb"))
    bodies = sorted((o for o in bpy.data.objects if o.type == "MESH" and o.name.endswith("_body")), key=lambda o: o.name)
    plain = bpy.data.materials.new("rider")
    riders = []
    for body in bodies:
        # Rocketbox's sit_chair_idle_neutral_01 rests the left arm out on a chair's arm, 47 cm from the seat's middle: through
        # the car's wall, 35 cm off. A BART seat has no arms, so every rider sits as in sitphone, hands over the lap.
        pose = "sitphone"
        clip = next((a for a in bpy.data.actions if a.name.startswith(f"{body.name[:8]}_{pose}") and ("phone" in a.name) == (pose == "sitphone")), None)
        if not clip:  # they have a backpack on and never sit (build_people_rocketbox.py gives them no sitting clip)
            continue
        rider = posed(body, clip, "rider")
        thin_out(rider)
        on_the_floor(rider)
        reach = seat_them(rider)
        print(f"[riders] {rider.name} {pose}: {len(rider.data.polygons)} triangles, knees {reach:.2f} m ahead of the seat's back")
        if reach > KNEE_ROOM_M:
            print(f"[riders] {rider.name} does not fit behind another seat: left out")
            continue
        rider.data.materials.clear()
        rider.data.materials.append(plain)
        riders.append(rider)
    assert len(riders) > 8, "too few riders to fill a car without twins"
    for hold in ("", *HOLDS):
        riders += standers(bodies, plain, hold)
    riders += operators(bodies, plain)
    bpy.ops.object.select_all(action="DESELECT")
    for rider in riders:
        rider.select_set(True)
    out.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(out / "riders.glb"), export_format="GLB", use_selection=True, export_yup=True,
                              export_animations=False, export_skins=False, export_materials="EXPORT", export_image_format="NONE",
                              export_extras=True)
    print(f"[riders] wrote {out / 'riders.glb'}: {(out / 'riders.glb').stat().st_size / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
