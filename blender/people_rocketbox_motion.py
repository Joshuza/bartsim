"""Motion for the Rocketbox people (blender/build_people_rocketbox.py): Rocketbox's own clips put on each body.

The clips and the bodies share one skeleton, 3ds Max's Biped (Bip01), but each body has its own length of bone and
its own rest pose. So the clip is not played as it is: at every frame each bone takes the clip's turn against its
parent, and keeps its own body's distance from that parent. Only the root moves, scaled by the height of the hips.

Every clip is resampled at FPS. Standing and sitting clips blend their last LOOP_BLEND_S into their first frame, so
they loop without a jump. Walks and runs keep one cycle: the stretch from a frame to the frame most like it again.
"""
from __future__ import annotations

import bpy
from mathutils import Matrix, Quaternion, Vector

FPS = 24
LOOP_BLEND_S = 0.5
CYCLE_S = {"walk": (0.85, 1.5), "run": (0.5, 0.95)}  # how long two steps may take
LEG_PARTS = ("Thigh", "Calf", "Foot")


def import_rig(path: str, anim: bool):
    """Import an FBX and return its armature and meshes."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path, use_anim=anim, automatic_bone_orientation=False, ignore_leaf_bones=False)
    new = [o for o in bpy.data.objects if o not in before]
    rig = next(o for o in new if o.type == "ARMATURE")
    return rig, [o for o in new if o.type == "MESH"]


def world_poses(rig) -> dict:
    """Every bone's pose as a world matrix (metres), by name."""
    return {pb.name: rig.matrix_world @ pb.matrix for pb in rig.pose.bones}


def sample(rig) -> list:
    """The clip on `rig` resampled at FPS, the whole of its action: a list of {bone: world matrix}."""
    action = rig.animation_data.action
    start, end = action.frame_range
    source_fps = bpy.context.scene.render.fps / bpy.context.scene.render.fps_base
    frames = []
    for k in range(int((end - start) / source_fps * FPS) + 1):
        f = start + k / FPS * source_fps
        bpy.context.scene.frame_set(int(f), subframe=f - int(f))
        frames.append(world_poses(rig))
    return frames


def locals_of(rig, frame: dict) -> dict:
    """Each bone's pose against its parent's (only its turn is used), and the root's own world matrix."""
    return {b.name: frame[b.parent.name].inverted() @ frame[b.name] if b.parent else frame[b.name] for b in rig.data.bones}


def rotation_of(m: Matrix) -> Quaternion:
    return m.to_3x3().normalized().to_quaternion()


def pose_distance(a: dict, b: dict, names: list) -> float:
    return sum(rotation_of(a[n]).rotation_difference(rotation_of(b[n])).angle for n in names)


def one_cycle(local_frames: list, key: str) -> list:
    """The frames of one gait cycle: from frame 0 to the frame within CYCLE_S most like it, which closes the loop."""
    names = [n for n in local_frames[0] if any(p in n for p in LEG_PARTS)]
    low, high = (int(s * FPS) for s in CYCLE_S[key])
    high = min(high, len(local_frames) - 1)
    end = min(range(low, high + 1), key=lambda k: pose_distance(local_frames[0], local_frames[k], names))
    return local_frames[:end + 1]


WINDOW_S = 5.0  # the stretch of a long standing or sitting clip that is kept
STEP = 6  # frames between the starts tried
NEAR_HEAD_M = 0.22  # a hand this near the head holds a phone to the ear
LOOP_BONES = ("Spine", "Neck", "Head", "Clavicle", "UpperArm", "Forearm", "Hand", "Thigh", "Calf")


def bone(frame: dict, ending: str):
    return next(m for n, m in frame.items() if n.endswith(ending)).to_translation()


def holds_phone(world: dict, key: str, side: str) -> bool:
    """Whether a frame of the source rig shows what the clip is for: the hand up in front for texting, at the head
    for a call. They face -y."""
    hand, head, hips = bone(world, f"{side} Hand"), bone(world, " Head"), bone(world, " Pelvis")
    if key == "call":
        return (hand - head).length < NEAR_HEAD_M
    return hand.z > hips.z + 0.12 and hips.y - hand.y > 0.15


def motion_of(local_frames: list, k: int, names: list) -> float:
    return pose_distance(local_frames[k], local_frames[k + 1], names)


def window(clip: dict, key: str) -> tuple:
    """The start and end frame of the WINDOW_S kept of a long clip. For texting and calls, a stretch with the phone up
    the whole time (in the right hand, which holds it, or the left); otherwise the stillest stretch. Of those, the one
    whose ends are most alike, so the loop's blend is small. Returns (start, end, share of frames that fit)."""
    local, world = clip["frames"], clip["world"]
    n = int(WINDOW_S * FPS)
    if len(local) <= n + 1:
        return 0, len(local) - 1, 1.0
    names = [b for b in local[0] if any(p in b for p in LOOP_BONES)]
    starts = range(0, len(local) - n - 1, STEP)
    if key in ("phone", "call"):
        fits = [holds_phone(w, key, "R") for w in world]
        share = {a: sum(fits[a:a + n + 1]) / (n + 1) for a in starts}
        best = max(share.values())
        good = [a for a in starts if share[a] >= best - 0.02]
    else:
        moving = [motion_of(local, k, names) for k in range(len(local) - 1)]
        still = {a: sum(moving[a:a + n]) for a in starts}
        least = min(still.values())
        good = [a for a in starts if still[a] <= least * 1.3]
        share = {a: 1.0 for a in starts}
    a = min(good, key=lambda a: pose_distance(local[a], local[a + n], names))
    return a, a + n, share[a]


def in_place(local_frames: list, root: str) -> tuple:
    """A walk or run with its travel over the ground taken out: the root's flat path from first to last frame is
    removed in even steps. Returns (frames, metres travelled in the source's own size)."""
    first, last = local_frames[0][root].to_translation(), local_frames[-1][root].to_translation()
    travel = last - first
    travel.z = 0
    out = []
    for k, frame in enumerate(local_frames):
        m = frame[root].copy()
        m.translation = m.to_translation() - travel * (k / (len(local_frames) - 1))
        out.append({**frame, root: m})
    return out, travel.length


def blend(a: Matrix, b: Matrix, share: float) -> Matrix:
    q = rotation_of(a).slerp(rotation_of(b), share)
    return Matrix.LocRotScale(a.to_translation().lerp(b.to_translation(), share), q, None)


def loop_blend(local_frames: list) -> list:
    """Blend the last LOOP_BLEND_S of a clip into its first frame, so it loops."""
    n = min(len(local_frames) - 1, int(LOOP_BLEND_S * FPS))
    first = local_frames[0]
    out = list(local_frames)
    for i in range(n):
        k = len(out) - n + i
        out[k] = {name: blend(m, first[name], (i + 1) / (n + 1)) for name, m in out[k].items()}
    return out


def mixed(lower: list, upper: list, upper_bones: set) -> list:
    """Frames whose upper body (the bones in upper_bones) comes from another clip, as long as `lower`."""
    return [{n: (upper[i % len(upper)][n] if n in upper_bones else m) for n, m in frame.items()} for i, frame in enumerate(lower)]


def put_on(target, local_frames: list, names: dict, hips_scale: float, move: Vector, action_name: str, phone: tuple) -> None:
    """Key the frames onto the target armature as a new action, stashed in an NLA track of its own (the glTF exporter
    writes each track as an animation). names: the clip's bone name for each of the target's; move: added to the
    root's place, in metres; phone: (bone, its size in this clip)."""
    rest = {b.name: b.matrix_local for b in target.data.bones}
    to_arm = target.matrix_world.inverted()
    action = bpy.data.actions.new(action_name)
    target.animation_data_create()
    target.animation_data.action = action
    previous = {}
    for frame_no, frame in enumerate(local_frames, start=1):
        pose = {}
        for bone in target.data.bones:  # parents come before their children
            name, source = bone.name, names.get(bone.name)
            if source not in frame:
                continue
            if bone.parent is None:
                world = frame[source]
                t = world.to_translation() * hips_scale + move
                pose[name] = to_arm @ Matrix.LocRotScale(t, rotation_of(world), None)
                basis = rest[name].inverted() @ pose[name]
            else:
                offset = rest[bone.parent.name].inverted() @ rest[name]
                local = Matrix.LocRotScale(offset.to_translation(), rotation_of(frame[source]), None)
                pose[name] = pose[bone.parent.name] @ local
                basis = offset.inverted() @ local
            pb = target.pose.bones[name]
            q = basis.to_quaternion()
            if name in previous and previous[name].dot(q) < 0:
                q.negate()  # neighbouring keys on the same side, so they turn the short way
            previous[name] = pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=frame_no)
            if bone.parent is None:
                pb.location = basis.to_translation()
                pb.keyframe_insert("location", frame=frame_no)
    held_name, size = phone
    held = target.pose.bones[held_name]
    held.scale = (size, size, size)
    for f in (1, len(local_frames)):
        held.keyframe_insert("scale", frame=f)
    track = target.animation_data.nla_tracks.new()
    track.name = action_name
    track.strips.new(action_name, 1, action)
    target.animation_data.action = None
    rest_pose(target)


def rest_pose(target) -> None:
    for pb in target.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
        pb.scale = (1, 1, 1)


def play(target, action_name: str, frame: int) -> None:
    """Pose the target at one frame of one of its stashed actions."""
    action = bpy.data.actions[action_name]
    target.animation_data.action = action
    if action.slots:
        target.animation_data.action_slot = action.slots[0]
    bpy.context.scene.frame_set(frame)
