"""Station staff for the platforms, from the Microsoft Rocketbox avatar library (MIT), as the riders are made
(build_people_rocketbox.py, whose pieces this reuses): a pair of police, a cleaner with a cart and a busker with a
classical guitar. sim/src/peopleStaff.js says when and where they appear.

Who, and why:
  Police_Male_03, Security_Female_01   BART police wear dark blue, like SFPD (en.wikipedia.org/wiki/BART_Police), and
                                       walk platforms in pairs (bart.gov/news/articles/2020/news20200210-0). Their caps
                                       come off.
  Construction_Male_08                 a cleaner (BART's System Service Workers) in blue coveralls and a yellow hi-vis
                                       vest, without the hard hat. [GUESS] BART publishes no uniform.
  Male_Adult_01                        a busker on a stool with a classical guitar (platform_life.md places buskers on
                                       the Market Street stations). The guitar matches the one recording we may play
                                       (CC0). Rocketbox has no guitar clip, so his arms are put on the guitar
                                       by IK over its sitting clip (hold_guitar).
What it makes in OUT:
  staff.glb    staffNN nodes (armature and skinned staffNN_body), clips staffNN_<clip>, and the props as plain nodes:
               staff_cart (held by the cleaner), staff_guitar, staff_stool, staff_case (the busker's).
  staff.json   the staff, their role, heights, clips and walking speeds, and where the props sit.
Run from the repo root:
  /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \\
      --python blender/build_staff_rocketbox.py -- SOURCE OUT [--lineup]
SOURCE as for build_people_rocketbox.py, with the staff avatars added.

Before the model goes live, sim/scripts/people-pictures.mjs puts OUT/people_atlas.png into it as AVIF: nearer to the PNG
than the WebP written here and a quarter smaller.
"""
from __future__ import annotations

import difflib
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_people_rocketbox as P  # noqa: E402
import people_rocketbox_motion as motion  # noqa: E402
import staff_props as props  # noqa: E402

TRIANGLES = 3200  # a body: the police belt and the vest add a little to a rider's 2800
CELL = (1024, 1024)
ATLAS = (2 * CELL[0], 2 * CELL[1])
# Each: avatar, sex, role, its clips (a file, or a walk's file and the file its arms come from), what to take off
STAFF = [
    ("Police_Male_03", "m", "police",
     {"walk": "xy/m_walk_slow_01", "idle": "static/m_idle_neutral_01", "look": "static/m_idle_look_around_01"}, ("cap",)),
    ("Security_Female_01", "f", "police",
     {"walk": "xy/f_walk_slow_01", "idle": "static/f_idle_neutral_01", "look": "static/f_idle_look_around_01"}, ("hat",)),
    ("Construction_Male_08", "m", "cleaner",
     {"walk": ("xy/m_walk_slow_01", "static/m_trolley_idle"), "idle": "static/m_trolley_idle"}, ("helmet",)),
    ("Male_Adult_01", "m", "busker",
     {"walk": "xy/m_walk_neutral_01", "idle": "static/m_idle_neutral_01", "play": "static/m_sit_table_idle_neutral_01"}, ()),
]
# The parts of a picture's cell (x, y from the bottom, w, h); pictures beyond head, body and opacity take the free ones
REGIONS = {"head": (0, 512, 512, 512), "body": (512, 512, 512, 512), "opacity": (0, 0, 512, 512)}
EXTRA = ((512, 256, 512, 256), (512, 0, 256, 256), (768, 0, 256, 256))
SWATCH_CELL, SWATCH_PX = 3, 64  # the props' colours, as squares in the busker's last free part (he needs no extras)
REDRAWN = Path(__file__).resolve().parent.parent / "data/people/staff_tex"  # <avatar>/<picture>.png, from staff_badges.py
ARMS = ("Clavicle", "UpperArm", "Forearm", "Hand", "Finger", "Twist")  # what a cart-pusher takes from the trolley clip
SEAT_UNDER_HIPS_M = 0.09
# The guitar on the busker's lap: its waist's lower edge on the right thigh, this share of the way from hip to knee
# (and P.LAP's height over the bones), its back this far in front of the hips, the neck raised NECK_UP_DEG toward his
# left and the top tipped TOP_UP_DEG up so he can see the strings. [GUESS] from how a seated player holds one.
ON_THIGH = 0.55
BACK_FROM_HIPS_M = 0.16
NECK_UP_DEG = 25
TOP_UP_DEG = 10


def staff_name(i: int) -> str:
    return f"staff{i + 1:02d}"


def cell_of(i: int) -> tuple:
    return (i % 2) * CELL[0], (1 - i // 2) * CELL[1]


def picture_of(material, folder: Path) -> str:
    """The file name of the colour picture a material shows, among the avatar's pictures in `folder`. The FBX files
    name their pictures by Windows paths that Blender 5.2 does not always load, so where no picture came in the
    material's own name says it (m172_body -> m172_body_color.tga), or the nearest file name: Police_Male_03 calls
    its m172_equipment_color.tga m172_equpiment."""
    files = sorted(p.name for p in folder.glob("*_color.tga"))
    for n in material.node_tree.nodes if material.node_tree else []:
        if n.type == "TEX_IMAGE" and n.image and Path(n.image.filepath or n.image.name).name in files:
            return Path(n.image.filepath or n.image.name).name
    near = difflib.get_close_matches(material.name.split(".")[0] + "_color.tga", files, n=1, cutoff=0.9)
    if not near:
        raise RuntimeError(f"no colour picture for {material.name} among {files}")
    return near[0]


def kind_of(picture: str) -> str:
    """m156_equipment_color.tga -> equipment."""
    return picture.lower().rsplit("_color", 1)[0].split("_", 1)[1]


def move_uvs(mesh, faces, rect: tuple) -> None:
    x, y, w, h = rect
    uv = mesh.uv_layers.active.data
    for poly in faces:
        for li in poly.loop_indices:
            u, v = uv[li].uv
            uv[li].uv = ((x + min(max(u, 0.0), 1.0) * w) / ATLAS[0], (y + min(max(v, 0.0), 1.0) * h) / ATLAS[1])


def body_mesh(i: int, meshes: list, folder: Path, atlas: np.ndarray):
    """The avatar's meshes as one, each picture pasted into person i's cell and its faces' UVs moved there."""
    body = P.join(meshes)
    pictures = [picture_of(m, folder) for m in body.data.materials]
    cx, cy = cell_of(i)
    extra = iter(EXTRA)
    rects = {}
    for picture in dict.fromkeys(pictures):
        kind = kind_of(picture)
        x, y, w, h = REGIONS.get(kind) or next(extra)
        rects[picture] = (cx + x, cy + y, w, h)
        redrawn = REDRAWN / folder.name / Path(picture).with_suffix(".png").name
        image = bpy.data.images.load(str(redrawn if redrawn.exists() else folder / picture))
        px = P.pixels_of(image, (w, h))
        bpy.data.images.remove(image)
        if kind != "opacity":
            px[..., 3] = 1.0
        atlas[cy + y:cy + y + h, cx + x:cx + x + w] = px
    for picture, rect in rects.items():
        move_uvs(body.data, [p for p in body.data.polygons if pictures[p.material_index] == picture], rect)
    P.one_uv_map(body, "UVMap")
    print(f"[staff] {staff_name(i)} pictures {rects}")
    return body


def take_off(meshes: list, parts: tuple, folder: Path) -> list:
    """Remove the meshes, or the faces of the materials, whose names hold one of `parts` (a cap, a hard hat)."""
    kept = []
    for mesh in meshes:
        if any(p in mesh.name.lower() for p in parts):
            print(f"[staff] took off mesh {mesh.name}")
            bpy.data.objects.remove(mesh)
            continue
        drop = {k for k, m in enumerate(mesh.data.materials) if any(p in (m.name + picture_of(m, folder)).lower() for p in parts)}
        if drop:
            print(f"[staff] took off {mesh.name} faces of", [mesh.data.materials[k].name for k in drop])
            bm = bmesh.new()
            bm.from_mesh(mesh.data)
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in drop], context="FACES")
            bm.to_mesh(mesh.data)
            bm.free()
        kept.append(mesh)
    return kept


def load_clip(source: Path, file: str, cache: dict) -> dict:
    """One Rocketbox clip as local frames, with its hips' height (as build_people_rocketbox.load_clips)."""
    if file not in cache:
        rig, meshes = motion.import_rig(str(source / "clips" / f"{file}.max.fbx"), anim=True)
        turn = P.turn_of(rig)
        world = [{n: turn @ m for n, m in f.items()} for f in motion.sample(rig)]
        pelvis = next(b for b in rig.data.bones if b.name.endswith("Pelvis"))
        cache[file] = {"frames": [motion.locals_of(rig, f) for f in world], "world": world,
                       "hips": (rig.matrix_world @ pelvis.head_local).z,
                       "root": next(b.name for b in rig.data.bones if b.parent is None), "file": file.split("/")[1]}
        for obj in [rig, *meshes]:
            bpy.data.objects.remove(obj)
    return cache[file]


def world_of(rig, bone: str) -> Vector:
    return rig.matrix_world @ rig.pose.bones[bone].head


def posed_at(rig, action: str, bones: tuple) -> list:
    """Where some bones are at a clip's first frame."""
    motion.play(rig, action, 1)
    bpy.context.view_layer.update()
    at = [world_of(rig, b) for b in bones]
    rig.animation_data.action = None
    return at


def build_one(i: int, source: Path, cache: dict, atlas: np.ndarray, windows: dict) -> dict:
    avatar, sex, role, clips, off = STAFF[i]
    name, prefix = staff_name(i), staff_name(i) + "_"
    folder = source / "avatars" / avatar
    rig, meshes = motion.import_rig(str(folder / f"{avatar}.fbx"), anim=False)
    turn = P.turn_of(rig)
    for obj in [rig, *meshes]:
        obj.matrix_world = turn @ obj.matrix_world
    P.apply_transforms([rig, *meshes])
    biped = {b.name: P.our_name(b.name, prefix) for b in rig.data.bones}
    for b in list(rig.data.bones):
        b.name = biped[b.name]
    meshes = take_off(meshes, off, folder)
    P.drop_face_bones(rig, meshes, prefix)
    names = {ours: theirs for theirs, ours in biped.items()}
    body = body_mesh(i, meshes, folder, atlas)
    before = sum(len(p.vertices) - 2 for p in body.data.polygons)
    P.one_sided_hair(body, list(body.data.polygons))
    P.thin(body, TRIANGLES)
    body.name = body.data.name = f"{name}_body"
    rig.name = name
    hips_rest = (rig.matrix_world @ rig.data.bones[prefix + "Hips"].head_local).z
    info = {"name": name, "rocketbox": avatar, "sex": sex, "role": role, "took_off": list(off),
            "triangles": sum(len(p.vertices) - 2 for p in body.data.polygons), "triangles_before": before, "clips": {}}
    # staff hold no phone: put_on's scale key falls on the root bone, at its own size. Not always prefix + "Root":
    # some FBX 7400 files import without their Bip01 bone
    held = (next(b.name for b in rig.data.bones if b.parent is None), 1.0)
    for key, spec in clips.items():
        file, arms_from = (spec, None) if isinstance(spec, str) else spec
        clip = load_clip(source, file, cache)
        scale = hips_rest / clip["hips"]
        frames = P.clip_frames(key, clip, windows)
        if arms_from:
            arms = P.clip_frames("idle", load_clip(source, arms_from, cache), windows)
            frames = motion.mixed(frames, arms, {n for n in frames[0] if any(p in n for p in ARMS)})
        entry = info["clips"][key] = {"duration_s": round((len(frames) - 1) / motion.FPS, 3), "from": clip["file"]}
        if arms_from:
            entry["arms_from"] = Path(arms_from).name
        move = Vector()
        if key == "walk":
            frames, travel = motion.in_place(frames, clip["root"])
            entry.update(speed_mps=round(travel * scale / entry["duration_s"], 3), period_s=entry["duration_s"])
        action = f"{name}_{key}"
        if key == "play":
            play_length = len(frames)  # seated: the origin on the floor under the hips, the feet on the floor
            hips = [m[clip["root"]].to_translation() * scale for m in frames]
            move = -sum(hips, Vector()) / len(hips)
            move.z = 0
            motion.put_on(rig, frames, names, scale, move, action, held)
            move.z = -min(P.extent(rig, body, action, k)[0] for k in (1, len(frames) // 2, len(frames)))
            P.drop(rig, action)
        motion.put_on(rig, frames, names, scale, move, action, held)
    if role == "busker":
        info["guitar"] = hold_guitar(rig, prefix, f"{name}_play", play_length)
    hands = (prefix + "LeftHand", prefix + "RightHand")
    if role == "cleaner":
        left, right = posed_at(rig, f"{name}_walk", hands)
        info["handle"] = {"y": round((left.y + right.y) / 2, 3), "z": round((left.z + right.z) / 2, 3)}
    if role == "busker":
        (hips,) = posed_at(rig, f"{name}_play", (prefix + "Hips",))
        info["seat_z"] = round(hips.z - SEAT_UNDER_HIPS_M, 3)
    motion.rest_pose(rig)
    info["height_m"] = round(max((body.matrix_world @ v.co).z for v in body.data.vertices), 2)
    print(f"[staff] {name} {avatar}: {before} -> {info['triangles']} triangles, {info['height_m']} m, clips {info['clips']}")
    return info


def guitar_place(hip: Vector, knee: Vector, hips: Vector) -> Matrix:
    """Where the guitar's own frame (staff_props.GUITAR) goes on a seated busker, from his right hip, right knee and
    hips: the neck toward his left (+x) and up, the top facing out (-y) and a little up."""
    lap = hip.lerp(knee, ON_THIGH) + Vector((0, 0, P.LAP[1]))
    up = math.radians(NECK_UP_DEG)
    along = Vector((math.cos(up), 0, math.sin(up)))
    top = Vector((0, -1, math.tan(math.radians(TOP_UP_DEG))))
    top = (top - top.dot(along) * along).normalized()
    side = top.cross(along)
    place = Matrix((along, side, top)).transposed().to_4x4()
    place.translation = (lap.x, hips.y - BACK_FROM_HIPS_M - props.GUITAR["depth"] / 2, lap.z + props.GUITAR["waist"] / 2)
    return place


def hold_guitar(rig, prefix: str, action: str, length: int) -> dict:
    """Put the busker's hands on the guitar in every frame of his sitting clip: the right over the strings, the left
    round the neck (staff_props.STRUM, FRET; IK takes each hand bone's end there). Each arm goes by IK from the shoulder, its elbow left in the bend the
    clip gives it, and the turns are keyed over the clip's own, as build_people_rocketbox.drawn_in does for a hand
    drawn in to the lap. Returns where the guitar goes, for make_props and staff.json."""
    (hip, knee, hips) = posed_at(rig, action, tuple(prefix + b for b in ("RightUpLeg", "RightLeg", "Hips")))
    place = guitar_place(hip, knee, hips)
    motion.play(rig, action, 1)
    held, bones = [], []
    cycles = max(1, round(length / motion.FPS * props.STRUMS_PER_S))

    def strum(k: int) -> Vector:  # where the picking hand's knuckles are at frame k: across the strings and back
        swing = props.STRUM_SWING_M * math.sin(2 * math.pi * cycles * (k - 1) / length)
        return place @ (Vector(props.STRUM) + Vector((0, swing, 0)))
    fret = rig.pose.bones[prefix + "LeftHand"]  # the left arm is solved by wrist_to, each frame, not by IK
    bones += P.chain_to(rig, fret.name, prefix + "LeftArm")
    for side, point in (("Right", props.STRUM),):
        bone = rig.pose.bones[prefix + side + "Hand"]
        target = bpy.data.objects.new("ik_target", None)
        bpy.context.collection.objects.link(target)
        target.location = place @ Vector(point)
        chain = P.chain_to(rig, bone.name, prefix + side + "Arm")
        constraint = bone.constraints.new("IK")
        constraint.target, constraint.chain_count = target, len(chain)
        held.append((bone, constraint, target))
        bones += chain
    poses = []
    for k in range(1, length + 1):
        held[0][2].location = strum(k)
        bpy.context.scene.frame_set(k)
        fret_missed = wrist_to(rig, prefix + "Left", place @ Vector(props.FRET), place.to_3x3() @ Vector(props.ELBOW_POLE))
        aim_hand(rig, fret, place)
        poses.append([b.matrix.copy() for b in bones])
    missed = max([fret_missed] + [(rig.matrix_world @ bone.tail - target.location).length for bone, _, target in held])
    for bone, constraint, target in held:
        bone.constraints.remove(constraint)
        bpy.data.objects.remove(target)
    previous = {}
    for k, matrices in enumerate(poses, start=1):
        bpy.context.scene.frame_set(k)
        for b, m in zip(bones, matrices):  # parents first, each placed before its children are worked out
            b.matrix = m
            bpy.context.view_layer.update()
            if b.name in previous and previous[b.name].dot(b.rotation_quaternion) < 0:
                b.rotation_quaternion = -b.rotation_quaternion  # neighbouring keys turn the short way
            previous[b.name] = b.rotation_quaternion.copy()
            b.keyframe_insert("rotation_quaternion", frame=k)
    curl_fingers(rig, prefix, place, length)
    rig.animation_data.action = None
    motion.rest_pose(rig)
    print(f"[staff] {action}: hands on the guitar, the farthest {missed:.3f} m off its mark in the last frame")
    return {"matrix": [[round(v, 4) for v in row] for row in place], "hand_off_m": round(missed, 3)}


def wrist_to(rig, arm: str, goal: Vector, pole: Vector = None) -> float:
    """Put an arm's wrist (the head of its hand bone) at goal by turning the upper arm and forearm: a two-bone
    solve, the elbow kept on its side of the plane the clip bends it in (as build_riders.reach_out). Blender's IK
    pulls a bone's tail, and the forearm's tail is not at the wrist, so IK on the wrist missed it by 0.38 m.
    arm: the bones' prefix and side, as "staff04_Left". pole, if given, is the world direction the elbow bends toward. Returns how far the wrist ends from goal."""
    upper, fore, hand = (rig.pose.bones[arm + n] for n in ("Arm", "ForeArm", "Hand"))
    world = lambda b: rig.matrix_world @ b.head  # noqa: E731
    shoulder, elbow, wrist = world(upper), world(fore), world(hand)
    a, b = (elbow - shoulder).length, (wrist - elbow).length
    along = (goal - shoulder).normalized()
    d = min((goal - shoulder).length, a + b - 1e-4)
    bend = (elbow - shoulder).cross(wrist - shoulder)
    if bend.length < 1e-6:
        bend = Vector((0, 0, 1)).cross(along)
    out = bend.normalized().cross(along).normalized()
    if out.dot(elbow - shoulder) < 0:
        out = -out
    if pole is not None:
        out = (pole - pole.dot(along) * along).normalized()
    x = (a * a - b * b + d * d) / (2 * d)
    turn_about(rig, upper, shoulder, elbow - shoulder, along * x + out * math.sqrt(max(0.0, a * a - x * x)))
    elbow, wrist = world(fore), world(hand)
    turn_about(rig, fore, elbow, wrist - elbow, goal - elbow)
    return (world(hand) - goal).length


def turn_about(rig, bone, pivot: Vector, was: Vector, now: Vector) -> None:
    """Turn a pose bone about a world point so the world direction was becomes now."""
    spin = Matrix.Translation(pivot) @ was.rotation_difference(now).to_matrix().to_4x4() @ Matrix.Translation(-pivot)
    bone.matrix = rig.matrix_world.inverted() @ spin @ rig.matrix_world @ bone.matrix
    bpy.context.view_layer.update()


def hand_frame(along: Vector, across: Vector) -> Matrix:
    """A turn matrix whose columns are along, across (made square to along) and their cross."""
    a = along.normalized()
    c = (across - across.dot(a) * a).normalized()
    return Matrix((a, c, a.cross(c))).transposed()


def aim_hand(rig, hand, place: Matrix) -> None:
    """Turn the fretting hand about its wrist so it points from FRET toward FRET_KNUCKLES with its index finger
    toward the guitar's head (staff_props): the palm then faces the neck and the fingers bend over onto the board."""
    world = rig.matrix_world
    wrist = world @ hand.head
    knuckle = lambda n: world @ rig.pose.bones[hand.name.replace("Hand", f"Finger{n}")].head  # noqa: E731
    turn_of = place.to_3x3().normalized()
    want = hand_frame(turn_of @ (Vector(props.FRET_KNUCKLES) - Vector(props.FRET)), turn_of @ Vector((1, 0, 0)))
    turn = want @ hand_frame((knuckle(2) + knuckle(3)) / 2 - wrist, knuckle(1) - knuckle(4)).transposed()
    spin = Matrix.Translation(wrist) @ turn.to_4x4() @ Matrix.Translation(-wrist)
    hand.matrix = world.inverted() @ spin @ world @ hand.matrix
    bpy.context.view_layer.update()


def finger_bones(rig, prefix: str, side: str, finger: int) -> list:
    """A finger's three bones, from the knuckle out: Finger1, Finger11, Finger12 (Finger0 is the thumb)."""
    return [rig.pose.bones[prefix + side + f"Finger{finger}{seg}"] for seg in ("", "1", "2")]


def curl_fingers(rig, prefix: str, place: Matrix, length: int) -> None:
    """Bend the busker's fingers over the guitar in every frame of the clip (staff_props.FINGER_CURL_DEG): the left
    onto the fingerboard at FRET, the right toward the strings under STRUM. Each joint turns about the line across the
    knuckles (index to little finger), taken afresh each frame; which way round is found, not assumed: the way that
    brings the last knuckles nearer the guitar. Keyed on top of the clip's own finger turns, all read before any is keyed."""
    top = props.GUITAR["depth"] / 2
    aims = {"Left": place @ Vector((props.FRET[0], 0, top + 0.006)), "Right": place @ Vector((props.STRUM[0], 0, top))}
    chains = {side: [finger_bones(rig, prefix, side, f) for f in range(5)] for side in aims}
    names = [b.name for side in chains for chain in chains[side] for b in chain]
    clip = []  # each frame's finger turns from the clip
    for k in range(1, length + 1):
        bpy.context.scene.frame_set(k)
        clip.append({n: rig.pose.bones[n].rotation_quaternion.copy() for n in names})
    world = lambda b: rig.matrix_world @ b.head  # noqa: E731

    def bend(side: str, way: float, base: dict, share: float = 1.0) -> None:
        across = (world(chains[side][1][0]) - world(chains[side][4][0])).normalized() * way
        for f, chain in enumerate(chains[side]):
            for b, deg in zip(chain, (props.THUMB_CURL_DEG if f == 0 else props.FINGER_CURL_DEG)[side]):
                b.rotation_quaternion = base[b.name]
                bpy.context.view_layer.update()
                axis = ((rig.matrix_world @ b.matrix).to_3x3().inverted() @ across).normalized()
                b.rotation_quaternion = base[b.name] @ Quaternion(axis, math.radians(deg * share))
        bpy.context.view_layer.update()

    def knuckles(side: str) -> float:
        return sum((world(chain[-1]) - aims[side]).length for chain in chains[side][1:]) / 4

    ways = {}
    bpy.context.scene.frame_set(1)
    for side in aims:
        straight, tried = knuckles(side), []
        for way in (1.0, -1.0):
            bend(side, way, clip[0])
            tried.append((knuckles(side), way))
        best, ways[side] = min(tried)
        print(f"[staff] {side} last knuckles {straight:.3f} m from the guitar straight, {best:.3f} m curled")
    strums = max(1, round(length / motion.FPS * props.STRUMS_PER_S))
    swells = {"Left": max(1, strums // 4), "Right": strums}  # whole cycles in the clip, so it loops smoothly
    for k in range(1, length + 1):
        bpy.context.scene.frame_set(k)
        for side, way in ways.items():
            bend(side, way, clip[k - 1], 1 + props.FINGER_MOVE * math.sin(2 * math.pi * swells[side] * (k - 1) / length))
        for n in names:
            rig.pose.bones[n].keyframe_insert("rotation_quaternion", frame=k)


def paint(prop, kind: str, atlas: np.ndarray, next_swatch: list) -> None:
    """Each part of a prop (staff_props.PARTS) a plain square of colour, its faces' UVs all at the square's middle."""
    cx, cy = cell_of(SWATCH_CELL)
    x0, y0, w, _ = EXTRA[-1]
    per_row = w // SWATCH_PX
    uv = prop.data.uv_layers.new(name="UVMap").data
    for k, colour in enumerate(props.COLOURS[kind]):
        n = next_swatch[0]
        next_swatch[0] += 1
        x, y = cx + x0 + (n % per_row) * SWATCH_PX, cy + y0 + (n // per_row) * SWATCH_PX
        atlas[y:y + SWATCH_PX, x:x + SWATCH_PX] = (*colour, 1.0)
        for poly in (q for q in prop.data.polygons if q.material_index == k):
            for li in poly.loop_indices:
                uv[li].uv = ((x + SWATCH_PX / 2) / ATLAS[0], (y + SWATCH_PX / 2) / ATLAS[1])
    for poly in prop.data.polygons:
        poly.material_index = 0


def make_props(staff: list, atlas: np.ndarray) -> dict:
    """The cleaner's cart and the busker's guitar, stool and case, made to fit them (staff_props.py)."""
    cleaner = next(s for s in staff if s["role"] == "cleaner")
    busker = next(s for s in staff if s["role"] == "busker")
    made = {
        "cart": props.cart("staff_cart", cleaner["handle"]["y"], cleaner["handle"]["z"]),
        "guitar": props.guitar("staff_guitar", Matrix(busker["guitar"]["matrix"])),
        "stool": props.stool("staff_stool", busker["seat_z"]),
        "case": props.case("staff_case"),
    }
    swatch = [0]
    for kind, obj in made.items():
        paint(obj, kind, atlas, swatch)
    return {kind: {"node": obj.name, "triangles": sum(len(p.vertices) - 2 for p in obj.data.polygons)} for kind, obj in made.items()}


def build(source: Path, out: Path) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = motion.FPS
    out.mkdir(parents=True, exist_ok=True)
    atlas = np.zeros((ATLAS[1], ATLAS[0], 4), dtype=np.float32)
    cache, windows = {}, {}
    staff = [build_one(i, source, cache, atlas, windows) for i in range(len(STAFF))]
    made = make_props(staff, atlas)
    P.ATLAS = ATLAS  # shared_material sizes its picture by it, and saves it as people_atlas.png in OUT
    material = P.shared_material(out, atlas)
    keep = {bpy.data.objects[p["node"]] for p in made.values()}
    for info in staff:
        keep |= {bpy.data.objects[f"{info['name']}_body"], bpy.data.objects[info["name"]]}
    for obj in keep:
        if obj.type == "MESH":
            obj.data.materials.clear()
            obj.data.materials.append(material)
    for o in list(bpy.data.objects):
        if o not in keep:
            bpy.data.objects.remove(o)
    bpy.ops.export_scene.gltf(filepath=str(out / "staff.glb"), export_format="GLB", export_yup=True, export_skins=True,
                              export_animations=True, export_animation_mode="NLA_TRACKS", export_force_sampling=True,
                              export_optimize_animation_size=True, export_vertex_color="NONE", export_image_format="WEBP",
                              export_image_quality=88, export_influence_nb=4, export_materials="EXPORT",
                              export_reset_pose_bones=True, export_optimize_animation_keep_anim_armature=False)
    meta = {
        "about": "Platform staff, built by blender/build_staff_rocketbox.py from the Microsoft Rocketbox avatar library "
                 "(MIT): nodes staffNN with the skinned mesh staffNN_body and clips staffNN_<clip>, and their props "
                 "as plain nodes. Each one's role says what sim/src/peopleStaff.js uses them for.",
        "fps": motion.FPS,
        "people": staff,
        "props": made,
        "sources": "docs/sources.md",
    }
    (out / "staff.json").write_text(json.dumps(meta, indent=1))
    print(f"[done] wrote {out / 'staff.glb'} ({(out / 'staff.glb').stat().st_size / 1e6:.2f} MB)")


def lineup(out: Path) -> None:
    """A Workbench picture of the staff and their props in a row, each in their own clip, front and side."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = motion.FPS
    bpy.ops.import_scene.gltf(filepath=str(out / "staff.glb"))
    meta = json.loads((out / "staff.json").read_text())
    scene = bpy.context.scene
    for k, info in enumerate(meta["people"]):
        x = (k - 1.5) * 1.6
        rig = bpy.data.objects[info["name"]]
        rig.location.x = x
        clip = {"cleaner": "walk", "busker": "play", "police": "look"}[info["role"]]
        rig.animation_data_create()
        rig.animation_data.action = bpy.data.actions.get(f"{info['name']}_{clip}")
        if rig.animation_data.action and rig.animation_data.action.slots:
            rig.animation_data.action_slot = rig.animation_data.action.slots[0]
        for kind in {"cleaner": ("cart",), "busker": ("guitar", "stool", "case")}.get(info["role"], ()):
            bpy.data.objects[meta["props"][kind]["node"]].location.x += x
    scene.frame_set(12)
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    scene.collection.objects.link(camera)
    camera.data.lens = 35
    scene.camera = camera
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.color_type = "TEXTURE"
    scene.display.shading.light = "STUDIO"
    scene.render.resolution_x, scene.render.resolution_y = 1600, 900
    busker = next(((k - 1.5) * 1.6 for k, info in enumerate(meta["people"]) if info["role"] == "busker"), 0.0)
    views = {"front": ((0, -8.0, 1.2), (85, 0, 0)), "side": ((8.0, 0, 1.2), (85, 0, 90)),
             "busker": ((busker - 1.2, -2.6, 1.3), (80, 0, -25))}  # close, from his right front, to judge the hands
    for view, (loc, rot) in views.items():
        camera.location, camera.rotation_euler = loc, tuple(math.radians(a) for a in rot)
        scene.render.filepath = str(out / f"lineup_{view}.png")
        bpy.ops.render.render(write_still=True)


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1:]
    source, out = Path(args[0]), Path(args[1])
    if "--lineup" in args:
        lineup(out)
        return
    build(source, out)


if __name__ == "__main__":
    main()
