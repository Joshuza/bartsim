"""People for the platforms and the trains, from the Microsoft Rocketbox avatar library.

Rocketbox (https://github.com/microsoft/Microsoft-Rocketbox, MIT licence) has 40 adults in
everyday clothes, made for games, with their own motion capture.

What it makes, in the folder given as OUT, in the shape sim/src/people.js already reads:
  people.glb    16 people. Each is a node personNN holding an armature and the skinned mesh personNN_body, cut
                down to about TRIANGLES. Clips are animations named personNN_<clip>: idle, wait, phone, call, walk,
                run, and for those who can sit, sit and sitphone. All share one material and one picture (ATLAS).
  people.json   the people, their heights, clip lengths and walking speeds
Then blender/build_riders.py makes riders.glb from it, as before.

What they carry is made in people_props.py. The phone is held by a bone personNN_Phone in the right hand: full size in
the phone clips, shrunk to nothing in the others. In those clips the right hand's fingers lie straight under it, the
hand is moved off the head at a call, and the phone is moved by the least people_phone_fit.py finds until no skin is
inside it and its end is past the sleeve's edge: the clips' own fingers curled into it or over its screen, and its end
went into the sleeve. Some people wear headphones or carry a backpack; a backpack goes
through the back of any seat, so its wearers never sit.

Run from the repo root (Blender 5.2, no render, so no GPU):
  /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \\
      --python blender/build_people_rocketbox.py -- SOURCE OUT [--only 1,2] [--lineup CLIP]
SOURCE holds avatars/<Name>/<Name>.fbx with its *_color.tga pictures, clips/{static,xy}/*.max.fbx, all from the
Rocketbox repository. --lineup renders everyone in Workbench at frame 12 of
CLIP to OUT/lineup_CLIP.png.

Before the model goes live, sim/scripts/people-pictures.mjs puts OUT/people_atlas.png into it as AVIF: nearer to the PNG
than the WebP written here and a quarter smaller.
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
SIM = Path(__file__).resolve().parent.parent / "sim"
import people_props as props  # noqa: E402
import people_rocketbox_motion as motion  # noqa: E402
import people_phone_fit as phone_fit  # noqa: E402

TRIANGLES = 2800  # a body; what they carry comes on top
PROP_TRIANGLES = {"phone": 400, "headphones": 400, "backpack": 1200}  # people_props.py stays under these
# The bones whose skin the pack straps lie on and copy their weights from (not the head or neck, so long hair or the
# neck cannot lift one), and how near that skin must be; farther strap vertices, as at the bag, move with the chest
STRAP_SKIN = ("Spine", "Spine1", "Spine2", "LeftShoulder", "RightShoulder", "LeftArm", "RightArm")
BACK_STRIP_M = 0.08  # the back down the spine a pack lies on: this far either side of the middle, clear of the arms
BACK_STEP_M = 0.02  # its height in steps of this
BACK_SMOOTH = 5  # smoothed over this many steps, a hand's width: a pack bends with the back, not into each fold
STRAP_SKIN_M = 0.06
NO_PHONE = 0.001
PHONE_CLIPS = ("phone", "call", "sitphone")
CELL = (1024, 1024)  # each person's part of the picture, in pixels: body, head, hair and what they carry
ATLAS = (4 * CELL[0], 4 * CELL[1])
# Where each picture goes in a person's cell: (x, y from the bottom, width, height) in pixels. The head and the hair
# have 512 px each: at 256, as before, a seated rider's face across the aisle was a blur.
REGIONS = {"head": (0, 512, 512, 512), "body": (512, 512, 512, 512), "opacity": (0, 0, 512, 512),
           "phone": (512, 0, 256, 256), "headphones": (768, 0, 256, 256), "backpack": (512, 256, 512, 256)}
PHONE_ALONG = 0.8  # the phone's middle, from the wrist (0) to the middle finger's knuckle (1)
PALM_M = 0.012  # from the hand's bones out to the palm's skin
HAIR_ROUND = 0.6  # hair takes its light from this share of the head's roundness, the rest from its own card
FACE_STRETCH, FACE_SHARE = 6.0, 2e-4  # a thinned face triangle with this many times the face's usual picture on it, and
# at least this share of the head's picture, is torn: that place is thinned again with its corners kept
FACE_KEEP_M, FACE_SAME_M, FACE_TRIES = 0.012, 0.001, 6
HELD = "held"  # the group of the corners thin() never merges, taken out again after
SKIN_STEP_M = 0.0025  # the skin near a phone is looked at in points this close: a corner slips between wider ones
PHONE_SAMPLES = 13  # frames of a phone clip whose skin the phone must clear
NEAR_PHONE_M = 0.16  # the skin this near the phone's middle is looked at
# The people: Rocketbox avatar, sex, a rough age, and what they carry beside a phone
PEOPLE = [
    ("Male_Adult_08", "m", 30, ()), ("Female_Adult_01", "f", 27, ()), ("Male_Adult_03", "m", 58, ()),
    ("Female_Adult_04", "f", 35, ("headphones",)), ("Male_Adult_04", "m", 25, ("headphones",)), ("Female_Adult_05", "f", 30, ()),
    ("Male_Adult_06", "m", 28, ("backpack",)), ("Female_Adult_07", "f", 45, ()), ("Male_Adult_12", "m", 35, ()),
    ("Female_Adult_08", "f", 24, ()), ("Male_Adult_17", "m", 22, ("backpack",)), ("Female_Adult_11", "f", 40, ()),
    ("Male_Adult_18", "m", 30, ("headphones",)), ("Female_Adult_12", "f", 20, ("backpack",)), ("Male_Adult_20", "m", 33, ()),
    ("Female_Adult_14", "f", 38, ()),
]
# Each clip: the Rocketbox file for men and for women (folder/name), and what it is
CLIPS = {
    "idle": (("static/m_idle_neutral_01", "static/f_idle_neutral_01"), "standing, shifting weight"),
    "wait": (("static/m_idle_waiting_01", "static/f_idle_waiting_01"), "waiting"),
    "phone": (("static/m_cell_phone_textmessage", "static/f_cell_phone_textmessage"), "texting on a phone"),
    "call": (("static/m_cell_phone_talk_01", "static/m_cell_phone_talk_01"), "talking on a phone"),
    "walk": (("xy/m_walk_neutral_01", "xy/f_walk_neutral_01"), "walking"),
    "run": (("xy/m_run_neutral_01", "xy/f_run_neutral_01"), "running"),
    "sit": (("static/m_sit_chair_idle_neutral_01", "static/f_sit_chair_idle_neutral_01"), "sitting on a chair"),
}
SEAT_M = 0.46  # the sitting clips are posed for a seat this high (pipeline/people_benches.py)
# How far a sitter's hands and feet may reach to either side of the seat's middle: a car's wall is 0.35 m off it
# (sim/test-models/peopleBuilds.test.js WALL_M). Rocketbox's sitting clip rests an arm out as if on a chair's arm, up to 0.47 m
# off, and the men's spreads the left foot as far.
REACH_M = 0.30
LAP = (0.5, 0.09)  # a hand drawn in rests on the thigh: this share of the way from hip to knee, this far over the bones
# Biped's words for the bones people.js and build_riders.py know by name
NAMES = {"Pelvis": "Hips", "Thigh": "UpLeg", "Calf": "Leg", "Toe0": "ToeBase", "Clavicle": "Shoulder",
         "UpperArm": "Arm", "Forearm": "ForeArm"}
# sitphone: these bones from the texting clip, the rest from sitting. The spine stays seated: the women's texting
# clip leans back from the hips, and on a seat that became a 30 degree recline.
UPPER = ("Neck", "Head", "Clavicle", "UpperArm", "Forearm", "Hand", "Finger", "Twist")


def person_name(i: int) -> str:
    return f"person{i + 1:02d}"


def our_name(biped: str, prefix: str) -> str:
    """Bip01 L Forearm -> person01_LeftForeArm; Bip01 -> person01_Root; other words are kept."""
    words = biped.replace("Bip01", "").split()
    if not words:
        return prefix + "Root"
    side = {"L": "Left", "R": "Right"}.get(words[0], "")
    rest = words[1:] if side else words
    return prefix + side + "".join(NAMES.get(w, w) for w in rest)


def selected(objects: list, active) -> dict:
    return {"selected_objects": objects, "selected_editable_objects": objects, "active_object": active, "object": active}


def apply_transforms(objects: list) -> None:
    with bpy.context.temp_override(**selected(objects, objects[0])):
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)


def turn_of(rig) -> Matrix:
    """The turn about z that makes a rig's rest pose face -y (glTF's +z, as the game's people do)."""
    at = {b.name: rig.matrix_world @ b.head_local for b in rig.data.bones}
    foot = next(n for n in at if n.endswith("L Foot"))
    toe = next(n for n in at if n.endswith("L Toe0"))
    ahead = at[toe] - at[foot]
    return Matrix.Rotation(math.atan2(ahead.x, -ahead.y), 4, "Z")


def load_clips(source: Path) -> dict:
    """Every clip for each sex as local frames, with the height of the clip rig's hips."""
    out, by_file = {}, {}
    for key, (files, _) in CLIPS.items():
        for sex, file in zip("mf", files):
            if file not in by_file:
                rig, meshes = motion.import_rig(str(source / "clips" / f"{file}.max.fbx"), anim=True)
                turn = turn_of(rig)
                world = [{n: turn @ m for n, m in f.items()} for f in motion.sample(rig)]
                frames = [motion.locals_of(rig, f) for f in world]
                pelvis = next(b for b in rig.data.bones if b.name.endswith("Pelvis"))
                hips = (rig.matrix_world @ pelvis.head_local).z
                root = next(b.name for b in rig.data.bones if b.parent is None)
                by_file[file] = {"frames": frames, "world": world, "hips": hips, "root": root, "file": file.split("/")[1]}
                print(f"[clip] {file}: {len(frames)} frames at {motion.FPS} fps, hips {hips:.3f} m, rig scale {tuple(round(s, 3) for s in rig.matrix_world.to_scale())}")
                for obj in [rig, *meshes]:
                    bpy.data.objects.remove(obj)
            out[key, sex] = by_file[file]
    return out


# ---------------------------------------------------------------------------------------------
# The picture: every person's colour maps, and the props', in one atlas.

def pixels_of(image, size: tuple) -> np.ndarray:
    image.scale(*size)
    px = np.empty(size[0] * size[1] * 4, dtype=np.float32)
    image.pixels.foreach_get(px)
    return px.reshape(size[1], size[0], 4)


def region_of(i: int, part: str) -> tuple:
    """(x, y, w, h) in the atlas, y from the bottom, for one part of person i's cell."""
    cx, cy = (i % 4) * CELL[0], (3 - i // 4) * CELL[1]
    x, y, w, h = REGIONS[part]
    return cx + x, cy + y, w, h


def move_uvs(mesh, faces, rect: tuple) -> None:
    """Put the UVs of these faces into rect of the atlas (in their own pictures they run 0 to 1)."""
    x, y, w, h = rect
    uv = mesh.uv_layers.active.data
    for poly in faces:
        for li in poly.loop_indices:
            u, v = uv[li].uv
            uv[li].uv = ((x + min(max(u, 0.0), 1.0) * w) / ATLAS[0], (y + min(max(v, 0.0), 1.0) * h) / ATLAS[1])


def kind_of(material) -> str:
    """Which of the avatar's pictures a material shows: body, head or opacity (hair and lashes)."""
    names = [material.name.lower()]
    if material.node_tree:
        names += [n.image.name.lower() for n in material.node_tree.nodes if n.type == "TEX_IMAGE" and n.image]
    for kind in ("opacity", "head", "body"):
        if any(kind in n for n in names):
            return kind
    raise RuntimeError(f"cannot tell what {material.name} shows: {names}")


# ---------------------------------------------------------------------------------------------
# One person.

def join(objects: list):
    if len(objects) == 1:
        return objects[0]
    with bpy.context.temp_override(**selected(objects, objects[0])):
        bpy.ops.object.join()
    return objects[0]


def body_mesh(i: int, meshes: list, folder: Path, atlas: np.ndarray):
    """The avatar's meshes as one, its UVs moved into person i's cell, and its pictures pasted there."""
    body = join(meshes)
    uvs = np.empty(len(body.data.loops) * 2)
    body.data.uv_layers.active.data.foreach_get("uv", uvs)
    print(f"[person] {person_name(i)} uv range {uvs.min():.3f} to {uvs.max():.3f}, materials {[m.name for m in body.data.materials]}")
    kinds = [kind_of(m) for m in body.data.materials]
    for kind in set(kinds):
        picture = next(folder.glob(f"*_{kind}_color.tga"))
        x, y, w, h = region_of(i, kind)
        image = bpy.data.images.load(str(picture))
        px = pixels_of(image, (w, h))
        bpy.data.images.remove(image)
        if kind != "opacity":
            px[..., 3] = 1.0
        atlas[y:y + h, x:x + w] = px
        move_uvs(body.data, [p for p in body.data.polygons if kinds[p.material_index] == kind], (x, y, w, h))
    one_uv_map(body, "UVMap")
    print(f"[hair] {person_name(i)}: {one_sided_hair(body, in_region(body.data, i, 'opacity'))} doubled faces out")
    return body


def one_uv_map(obj, name: str) -> None:
    """Keep only the UV map in use, under one name for all, so joined meshes share it. Rocketbox meshes carry a second
    map for baked light that the sim never reads; it cost 8 bytes a vertex."""
    layers = obj.data.uv_layers
    keep = layers.active.name
    for layer in [l for l in layers if l.name != keep]:
        layers.remove(layer)
    layers[keep].name = name


def one_sided_hair(body, polys: list) -> int:
    """Rocketbox lays every hair card twice in one place, a side each. Our material draws both sides of a card, so the two
    fought over every pixel, each with its own light: hard grey shards on dark hair in the sun. Keeps the one
    that faces away from the head. Returns the faces taken out."""
    import bmesh
    if not polys:
        return 0
    points = {p.index: np.mean([body.data.vertices[v].co for v in p.vertices], axis=0) for p in polys}
    places = {}
    for p in polys:
        corners = tuple(sorted(tuple(round(c, 4) for c in body.data.vertices[v].co) for v in p.vertices))
        places.setdefault(corners, []).append(p)
    doubled = [points[p.index] for same in places.values() if len(same) > 1 for p in same]
    if not doubled:
        return 0
    middle, out = np.mean(doubled, axis=0), set()
    for same in places.values():
        same.sort(key=lambda p: -float(np.dot(points[p.index] - middle, p.normal)))
        out |= {p.index for p in same[1:]}
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.faces[k] for k in out], context="FACES")
    bm.to_mesh(body.data)
    bm.free()
    return len(out)


def in_region(mesh, i: int, kind: str) -> list:
    """The faces that lie on one of person i's pictures."""
    x, y, w, h = region_of(i, kind)
    uv = mesh.uv_layers.active.data

    def on(p) -> bool:
        u, v = np.mean([uv[l].uv for l in p.loop_indices], axis=0)
        return x <= u * ATLAS[0] < x + w and y <= v * ATLAS[1] < y + h
    return [p for p in mesh.polygons if on(p)]


def round_hair(body, i: int) -> None:
    """Hair cards lit mostly as the round head they lie on, so neighbours do not jump from light to dark."""
    mesh = body.data
    hair, head = in_region(mesh, i, "opacity"), in_region(mesh, i, "head")
    if not hair:
        return
    skin = np.array([mesh.vertices[v].co for p in head for v in p.vertices])
    middle = (skin.min(0) + skin.max(0)) / 2
    normals = [tuple(n.vector) for n in mesh.corner_normals]
    for p in hair:
        for l in p.loop_indices:
            at = np.array(mesh.vertices[mesh.loops[l].vertex_index].co)
            out = at - [middle[0], middle[1], min(at[2], middle[2])]  # below the middle of the head, straight out
            n = HAIR_ROUND * out / max(np.linalg.norm(out), 1e-6) + (1 - HAIR_ROUND) * np.array(p.normal)
            normals[l] = tuple(n / max(np.linalg.norm(n), 1e-6))
    mesh.normals_split_custom_set(normals)


def torn_face(mesh, i: int) -> list:
    """Where the middle of each head triangle lies that carries far more of the picture than its size should."""
    polys, uv = in_region(mesh, i, "head"), mesh.uv_layers.active.data
    x, y, w, h = region_of(i, "head")
    shares, areas = [], []
    for p in polys:
        q = np.array([uv[l].uv for l in p.loop_indices]) * ATLAS / (w, h)
        shares.append(0.5 * abs(sum(q[k - 1][0] * q[k][1] - q[k][0] * q[k - 1][1] for k in range(len(q)))))
        areas.append(max(p.area, 1e-12))
    rate = np.array(shares) / areas
    torn = (rate > FACE_STRETCH * np.median(rate)) & (np.array(shares) > FACE_SHARE)
    return [polys[k].center.copy() for k in np.flatnonzero(torn)]


def thin_body(body, i: int) -> int:
    """thin(), again with more corners held until it tears no face triangle that was whole. Returns the tries it took."""
    body.vertex_groups.new(name=HELD)
    whole = body.data.copy()  # a mesh keeps its groups' names, so the copy is made with the group in it
    before = torn_face(whole, i)  # the source's own, as inside the mouth
    for tries in range(1, FACE_TRIES + 1):
        thin(body, TRIANGLES, HELD)
        torn = [c for c in torn_face(body.data, i) if min(((c - b).length for b in before), default=1.0) > FACE_SAME_M]
        if not torn:
            break
        print(f"[face] {person_name(i)} try {tries}: {len(torn)} torn triangles", flush=True)
        thinned, body.data = body.data, whole
        bpy.data.meshes.remove(thinned)
        near = [v.index for v in body.data.vertices if min((v.co - c).length for c in torn) < FACE_KEEP_M]
        body.vertex_groups[HELD].add(near, 1.0, "REPLACE")
        whole = body.data.copy()
    else:
        raise RuntimeError(f"{person_name(i)}: the face still tears after {FACE_TRIES} tries")
    bpy.data.meshes.remove(whole)
    body.vertex_groups.remove(body.vertex_groups[HELD])
    return tries


def thin(obj, triangles: int, held: str = "") -> None:
    now = sum(len(p.vertices) - 2 for p in obj.data.polygons)
    if now <= triangles:
        return
    mod = obj.modifiers.new("thin", "DECIMATE")
    mod.vertex_group, mod.invert_vertex_group = held, bool(held)  # corners in the group are never merged
    mod.ratio = triangles / now
    mod.use_collapse_triangulate = True
    with bpy.context.temp_override(**selected([obj], obj)):
        bpy.ops.object.modifier_move_to_index(modifier=mod.name, index=0)
        bpy.ops.object.modifier_apply(modifier=mod.name)


HAND_BONES = ("Hand", "Finger")  # the skin these move, wrist down
HAND_SMOOTH = (0.5, 3)  # vertices_smooth factor and repeats after the cut


WRIST_RAMP_M = (-0.012, 0.032)  # along the arm from the wrist joint: the forearm hands the wrist over to the hand
WRIST_REACH_M = 0.075  # for every vertex this near the joint, off the arm's line and along it
FINGER_KEEP = 0.3  # a vertex this much on a finger (the thumb's root) keeps its own weights


def even_wrists(obj, rig, prefix: str) -> int:
    """One blend of forearm and hand for everything at the same place along the arm. Rocketbox weights a
    sleeve's end to the hand and folds a lining back from it, inside the sleeve, to the wrist's skin, which follows the
    forearm; as the wrist bent the lining was dragged through the hand, and its dark faces came out through the skin and
    tore a notch in the cuff (person04; r1949c/overlap_raw.log). Cuff, lining and skin at the same distance along the
    arm now share their weights and turn together. Returns the vertices changed."""
    changed = 0
    groups = {g.name: g for g in obj.vertex_groups}
    phone = groups.get(prefix + "Phone")
    lo, hi = WRIST_RAMP_M
    for side in ("Left", "Right"):
        hand, fore = rig.data.bones.get(prefix + side + "Hand"), rig.data.bones.get(prefix + side + "ForeArm")
        to_hand, to_fore = groups.get(prefix + side + "Hand"), groups.get(prefix + side + "ForeArm")
        if not (hand and fore and to_hand and to_fore):
            continue
        wrist = rig.matrix_world @ hand.head_local
        axis = (wrist - rig.matrix_world @ fore.head_local).normalized()
        fingers = {g.index for g in obj.vertex_groups if g.name.startswith(prefix + side + "Finger")}
        for v in obj.data.vertices:
            rel = obj.matrix_world @ v.co - wrist
            t = rel.dot(axis)
            if abs(t) > WRIST_REACH_M or (rel - t * axis).length > WRIST_REACH_M:
                continue
            w = {g.group: g.weight for g in v.groups}
            arm = w.get(to_hand.index, 0.0) + w.get(to_fore.index, 0.0)
            if arm <= 0 or sum(w.get(f, 0.0) for f in fingers) > FINGER_KEEP or (phone and w.get(phone.index, 0) > 0.5):
                continue
            x = min(max((t - lo) / (hi - lo), 0.0), 1.0)
            share = x * x * (3 - 2 * x)  # smoothstep
            to_hand.add([v.index], arm * share, "REPLACE")
            to_fore.add([v.index], arm * (1 - share), "REPLACE")
            changed += 1
    return changed


def smooth_hands(obj) -> int:
    """Round the source's pointed, faceted fingers: the faces of the hands cut once and smoothed, the wrist's
    edge held. Returns the triangles added."""
    import bmesh
    before = sum(len(p.vertices) - 2 for p in obj.data.polygons)
    bones = {g.index for g in obj.vertex_groups if any(k in g.name for k in HAND_BONES)}
    hand = {v.index for v in obj.data.vertices if sum(g.weight for g in v.groups if g.group in bones) > 0.5}
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    faces = [f for f in bm.faces if all(v.index in hand for v in f.verts)]
    edges = list({e for f in faces for e in f.edges})
    bmesh.ops.subdivide_edges(bm, edges=edges, cuts=1, use_grid_fill=True, smooth=1.0)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    deform = bm.verts.layers.deform.verify()
    cut = [v for v in bm.verts if v.is_valid and sum(w for g, w in v[deform].items() if g in bones) > 0.5
           and not any(sum(w for g, w in u[deform].items() if g in bones) <= 0.5 for e in v.link_edges for u in e.verts)]
    for _ in range(HAND_SMOOTH[1]):
        bmesh.ops.smooth_vert(bm, verts=cut, factor=HAND_SMOOTH[0], use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.to_mesh(obj.data)
    bm.free()
    return sum(len(p.vertices) - 2 for p in obj.data.polygons) - before


def weighted_points(body, bones: tuple) -> np.ndarray:
    """The rest positions of the vertices weighted mostly to any of these bones."""
    ids = {body.vertex_groups[b].index for b in bones if b in body.vertex_groups}
    return np.array([body.matrix_world @ v.co for v in body.data.vertices if any(g.group in ids and g.weight > 0.5 for g in v.groups)])


def paint_prop(prop, kind: str, i: int, atlas: np.ndarray) -> None:
    """Each part of a prop (its faces' material_index, people_props.PARTS) a plain colour in a strip of person i's cell;
    the phone's glass gets its screen, laid over the glass as it lies in the phone's own frame (call before moving it),
    and a pack's parts their fabric, seams and zips (people_props.pack_texture), laid over each part as seen from
    behind (in one plain colour a pack read as a flat cut-out)."""
    x, y, w, h = region_of(i, kind)
    paints = props.colours(kind, i)
    shares = props.SHARES.get(kind, (1 / len(paints),) * len(paints))
    uv = prop.data.uv_layers.new(name="UVMap").data
    left = x
    for k, colour in enumerate(paints):
        sw = round(w * shares[k])
        strip = (left, y, sw, h)
        left += sw
        is_screen = kind == "phone" and props.PARTS[kind][k] == "glass"
        is_pack = kind == "backpack"
        if is_screen:
            atlas[y:y + h, strip[0]:strip[0] + sw] = props.screen(sw, h, i)
        elif is_pack:
            atlas[y:y + h, strip[0]:strip[0] + sw] = props.pack_texture(sw, h, colour, k, i)
        else:
            atlas[y:y + h, strip[0]:strip[0] + sw] = (*colour, 1.0)
        faces = [q for q in prop.data.polygons if q.material_index == k]
        if is_pack and faces:  # x across and z up over the part, into the strip, half a pixel in from its edges
            pts = np.array([prop.data.vertices[j].co for q in faces for j in q.vertices])
            lo, span = pts.min(0), np.maximum(pts.max(0) - pts.min(0), 1e-6)
        for poly in (q for q in prop.data.polygons if q.material_index == k):
            for li in poly.loop_indices:
                if is_pack:
                    co = prop.data.vertices[prop.data.loops[li].vertex_index].co
                    u, v = (co.x - lo[0]) / span[0], (co.z - lo[2]) / span[2]
                    uv[li].uv = ((strip[0] + 0.5 + u * (sw - 1)) / ATLAS[0], (y + 0.5 + v * (h - 1)) / ATLAS[1])
                elif is_screen:  # the glass's x and y across the phone, into the strip, half a pixel in from its edges
                    co = prop.data.vertices[prop.data.loops[li].vertex_index].co
                    u = 0.5 + co.x / props.PHONE_M[0]
                    v = 0.5 + co.y / props.PHONE_M[1]
                    uv[li].uv = ((strip[0] + 0.5 + u * (sw - 1)) / ATLAS[0], (y + 0.5 + v * (h - 1)) / ATLAS[1])
                else:
                    uv[li].uv = ((strip[0] + sw / 2) / ATLAS[0], (y + h / 2) / ATLAS[1])
    for poly in prop.data.polygons:
        poly.material_index = 0


def bind_to(prop, bone: str) -> None:
    """Weight the whole prop to one bone."""
    prop.vertex_groups.new(name=bone).add(range(len(prop.data.vertices)), 1.0, "REPLACE")


def palm(rig, prefix: str) -> tuple:
    """The right palm at rest: (middle, along the fingers, across from little finger to index, out of the palm), in
    world space. Which side the palm is: the thumb's tip lies on it."""
    at = lambda n: rig.matrix_world @ rig.data.bones[prefix + n].head_local
    hand, middle = at("RightHand"), at("RightFinger2")
    along = (middle - hand).normalized()
    across = (at("RightFinger1") - at("RightFinger4")).normalized()
    across = (across - along * across.dot(along)).normalized()
    out = along.cross(across)
    thumb = rig.matrix_world @ rig.data.bones[prefix + "RightFinger02"].tail_local
    if (thumb - hand).dot(out) < 0:
        out, across = -out, -across  # keep (across, along, out) right-handed
    return hand.lerp(middle, PHONE_ALONG), along, across, out


def add_phone_bone(rig, prefix: str, centre: Vector, along: Vector, out: Vector) -> str:
    """A bone in the right hand that holds the phone: from the phone's middle along its length. The clips that hold
    no phone shrink it to nothing about its head (people_rocketbox_motion.put_on)."""
    name = prefix + "Phone"
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    bones = rig.data.edit_bones
    bone = bones.new(name)
    to_arm = rig.matrix_world.inverted()
    bone.head = to_arm @ centre
    bone.tail = to_arm @ (centre + along * 0.05)
    bone.align_roll(to_arm.to_3x3() @ out)
    bone.parent = bones[prefix + "RightHand"]
    bpy.ops.object.mode_set(mode="OBJECT")
    return name


def phone_on(rig, prefix: str, i: int, atlas: np.ndarray):
    """The phone lying on the right palm: its long side along the fingers, its back on the palm, its screen facing out
    of the palm as the palm faces the eyes in the texting clips."""
    grip, along, across, out = palm(rig, prefix)
    centre = grip + out * (PALM_M + props.PHONE_M[2] / 2)
    bone = add_phone_bone(rig, prefix, centre, along, out)
    phone = props.phone(prefix + "phone")
    paint_prop(phone, "phone", i, atlas)
    phone.data.transform(Matrix.Translation(centre) @ Matrix((across, along, out)).transposed().to_4x4())
    bind_to(phone, bone)
    return phone, bone


def head_skin(body, i: int, prefix: str) -> np.ndarray:
    """The rest positions of the head's skin: what the head bone moves that is painted from the head's picture, not
    the hair's."""
    head = body.vertex_groups[prefix + "Head"].index
    x, y, w, h = region_of(i, "head")
    lo, hi = np.array((x, y)) / ATLAS, np.array((x + w, y + h)) / ATLAS
    uv = body.data.uv_layers.active.data
    painted = set()
    for poly in body.data.polygons:
        for li in poly.loop_indices:
            if np.all(lo <= uv[li].uv) and np.all(np.array(uv[li].uv) <= hi):
                painted.add(body.data.loops[li].vertex_index)
    return np.array([body.matrix_world @ v.co for v in body.data.vertices
                     if v.index in painted and any(g.group == head and g.weight > 0.5 for g in v.groups)])


def headphones_on(rig, body, prefix: str, i: int, atlas: np.ndarray):
    """On the ears, which are found on the head's skin just over the head bone, the band over the hair."""
    ear_z = (rig.matrix_world @ rig.data.bones[prefix + "Head"].head_local).z + props.EAR_ABOVE_HEAD_BONE_M
    phones = props.headphones(prefix + "headphones", head_skin(body, i, prefix), weighted_points(body, (prefix + "Head",)), ear_z)
    paint_prop(phones, "headphones", i, atlas)
    bind_to(phones, prefix + "Head")
    return phones


def back_line(world: list, cx: float, cy: float):
    """Where the back is at a height z, in the rest pose: how far back (+y) the skin down the spine stands, near the
    back's most at each BACK_STEP_M of height, smoothed over BACK_SMOOTH steps, so a pack can follow it."""
    pts = np.array([tuple(p) for p in world])
    back = pts[(np.abs(pts[:, 0] - cx) < BACK_STRIP_M) & (pts[:, 1] > cy)]
    zs = np.arange(back[:, 2].min(), back[:, 2].max(), BACK_STEP_M)
    near = [back[np.abs(back[:, 2] - z) < BACK_STEP_M][:, 1] for z in zs]
    keep = [k for k, ys in enumerate(near) if len(ys)]
    zs, ys = zs[keep], np.array([np.percentile(near[k], 98) for k in keep])
    ys = np.convolve(np.pad(ys, BACK_SMOOTH // 2, mode="edge"), np.ones(BACK_SMOOTH) / BACK_SMOOTH, mode="valid")
    return lambda z: float(np.interp(z, zs, ys))


def backpack_on(body, prefix: str, i: int, atlas: np.ndarray):
    """On the back of the chest. The bag moves with the chest; each strap vertex takes the weights of the nearest skin
    of the torso and shoulders, so a strap lies on the shoulder as the clip moves it (weighted wholly to a
    clavicle, the straps' tops stood above the shoulders once the arms came down)."""
    chest = weighted_points(body, (prefix + "Spine1", prefix + "Spine2"))
    lo, hi = chest.min(0), chest.max(0)
    cx = (lo[0] + hi[0]) / 2
    middle = chest[np.abs(chest[:, 0] - cx) < 0.08]  # down the spine, away from arms and hair
    torso = {body.vertex_groups[prefix + b].index for b in STRAP_SKIN if prefix + b in body.vertex_groups}
    skin = [v for v in body.data.vertices if v.groups and max(v.groups, key=lambda g: g.weight).group in torso]
    ours = {v.index for v in skin}
    world = [body.matrix_world @ v.co for v in body.data.vertices]
    surface = BVHTree.FromPolygons(world, [list(p.vertices) for p in body.data.polygons
                                           if 2 * sum(k in ours for k in p.vertices) > len(p.vertices)])

    def reach(origin: Vector, direction: Vector):
        """How far a ray from inside runs to that skin, or None. The first layer it meets: a strap presses a hood or a
        collar down rather than riding up over it."""
        return surface.ray_cast(origin, direction, 0.4)[3]

    pack = props.backpack(prefix + "backpack", chest, float(np.percentile(middle[:, 1], 98)), reach,
                          back_line(world, cx, float(np.median(chest[:, 1]))))
    strap = {v for p in pack.data.polygons if p.material_index == 2 for v in p.vertices}
    paint_prop(pack, "backpack", i, atlas)
    names = {g.index: g.name for g in body.vertex_groups}
    tree = KDTree(len(skin))
    for k, v in enumerate(skin):
        tree.insert(body.matrix_world @ v.co, k)
    tree.balance()
    groups = {}

    def group(name: str):
        if name not in groups:
            groups[name] = pack.vertex_groups.new(name=name)
        return groups[name]

    for v in pack.data.vertices:
        _, k, far = tree.find(v.co)
        if v.index in strap and k is not None and far < STRAP_SKIN_M:
            for g in skin[k].groups:
                if g.weight > 0.01:
                    group(names[g.group]).add([v.index], g.weight, "REPLACE")
        else:
            group(prefix + "Spine2").add([v.index], 1.0, "REPLACE")
    return pack


def drop_face_bones(rig, meshes: list, prefix: str) -> None:
    """Fold the 28 bones of the face into the head: their weights go to it and the bones go. Nobody talks or blinks
    here, and each bone is one more matrix to send for every person every frame."""
    head = rig.data.bones[prefix + "Head"]
    face = [b.name for b in head.children_recursive]
    for mesh in meshes:
        into = mesh.vertex_groups.get(head.name) or mesh.vertex_groups.new(name=head.name)
        groups = {mesh.vertex_groups[n].index for n in face if n in mesh.vertex_groups}
        for v in mesh.data.vertices:
            w = sum(g.weight for g in v.groups if g.group in groups)
            if w > 0:
                into.add([v.index], w, "ADD")
        for n in face:
            if n in mesh.vertex_groups:
                mesh.vertex_groups.remove(mesh.vertex_groups[n])
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for n in face:
        rig.data.edit_bones.remove(rig.data.edit_bones[n])
    bpy.ops.object.mode_set(mode="OBJECT")


def drop(rig, action_name: str) -> None:
    """Take a stashed action away again."""
    track = rig.animation_data.nla_tracks[action_name]
    rig.animation_data.nla_tracks.remove(track)
    bpy.data.actions.remove(bpy.data.actions[action_name])


def clip_frames(key: str, clip: dict, windows: dict) -> list:
    """The frames of a clip as kept: one cycle of a walk or run, or the chosen window of a long clip, looped."""
    if key in ("walk", "run"):
        return hold_fingers(motion.one_cycle(clip["frames"], key))
    if clip["file"] not in windows:
        windows[clip["file"]] = motion.window(clip, key)
        a, b, share = windows[clip["file"]]
        print(f"[clip] {clip['file']} for {key}: {a / motion.FPS:.1f} to {b / motion.FPS:.1f} s, {share:.0%} of it as wanted")
    a, b, _ = windows[clip["file"]]
    return hold_fingers(motion.loop_blend(clip["frames"][a:b + 1]))


def hold_fingers(frames: list) -> list:
    """The fingers keep their first pose through a standing or sitting clip. They hardly move in them, and 30 of the
    53 bones are fingers: held still, the exporter keeps one key for each instead of one every frame."""
    fingers = [n for n in frames[0] if "Finger" in n]
    return [{**f, **{n: frames[0][n] for n in fingers}} for f in frames]


def straight_fingers(rig, prefix: str, names: dict, frames: list) -> list:
    """The right hand's fingers at rest, straight, through a clip that holds the phone, so they lie under its back; the
    thumb keeps the clip's pose. The clips' own fingers were made for a hand with no phone in it and curl into the phone
    or over its screen, where its picture showed between them."""
    flat = {}
    for b in rig.data.bones:
        n, source = b.name[len(prefix):], names.get(b.name)
        if n.startswith("RightFinger") and not n.startswith("RightFinger0") and source in frames[0]:
            flat[source] = (b.parent.matrix_local.inverted() @ b.matrix_local).to_3x3().to_4x4()
    return [{**f, **flat} for f in frames]


def bone_parts(body, prefix: str) -> np.ndarray:
    """For each vertex, the part that moves it most: "thumb", "finger" (of the right hand), or its bone's name."""
    groups = {g.index: g.name[len(prefix):] for g in body.vertex_groups}

    def part(v) -> str:
        g = max(v.groups, key=lambda g: g.weight, default=None)
        n = groups.get(g.group, "") if g else ""
        return "thumb" if n.startswith("RightFinger0") else "finger" if n.startswith("RightFinger") else n
    return np.array([part(v) for v in body.data.vertices])


def spread(at: np.ndarray, faces: np.ndarray, parts: np.ndarray) -> tuple:
    """Points over triangles no further apart than SKIN_STEP_M, each with the part of its nearest corner."""
    corner = at[faces]
    longest = np.linalg.norm(corner - np.roll(corner, 1, axis=1), axis=2).max(1)
    points, labels = [], []
    steps = np.ceil(longest / SKIN_STEP_M).astype(int).clip(1)
    for n in np.unique(steps):
        a, b = (g.ravel() for g in np.meshgrid(np.arange(n + 1), np.arange(n + 1)))
        share = np.stack([a, b, n - a - b], axis=1)[a + b <= n] / n
        some = steps == n
        points.append(np.einsum("kc,tcd->tkd", share, corner[some]).reshape(-1, 3))
        labels.append(parts[faces[some]][:, share.argmax(1)].ravel())
    return np.concatenate(points), np.concatenate(labels)


def phone_skin(rig, body, bone: str, action: str, length: int, parts: np.ndarray) -> tuple:
    """The skin near the phone at PHONE_SAMPLES frames of a clip, in the phone's frame (people_phone_fit.py), and the
    part each point belongs to."""
    body.data.calc_loop_triangles()
    faces = np.array([t.vertices[:] for t in body.data.loop_triangles])
    faces = faces[~(parts[faces] == "Phone").any(1)]
    skin, labels = [], []
    for k in np.linspace(1, length, PHONE_SAMPLES).astype(int):
        motion.play(rig, action, int(k))
        at = posed_points(body)
        m = rig.matrix_world @ rig.pose.bones[bone].matrix
        centre = np.array(m.translation)
        x, y, z = np.array(m.to_3x3().normalized()).T  # the bone's axes: x is the phone's width the other way
        near = np.linalg.norm(at - centre, axis=1) < NEAR_PHONE_M
        points, part = spread(at, faces[near[faces].any(1)], parts)
        skin.append((points - centre) @ np.stack([-x, y, z]).T)
        labels.append(part)
    rig.animation_data.action = None
    return np.concatenate(skin), np.concatenate(labels)


def hand_off(rig, prefix: str, bone: str, action: str, length: int, push: float) -> None:
    """Move the right hand, and the phone in it, `push` metres back from the side of its screen in every frame of a
    clip, by IK down the arm with the hand's own turn kept; the turns are keyed over the clip's own."""
    hand = rig.pose.bones[prefix + "RightHand"]
    bones = chain_to(rig, hand.name, prefix + "RightArm")
    target = bpy.data.objects.new("ik_target", None)
    bpy.context.collection.objects.link(target)
    constraint = hand.constraints.new("IK")
    constraint.target, constraint.use_rotation, constraint.chain_count = target, True, len(bones)
    motion.play(rig, action, 1)
    poses = []
    for k in range(1, length + 1):
        constraint.mute = True
        bpy.context.scene.frame_set(k)
        screen = (rig.matrix_world @ rig.pose.bones[bone].matrix).col[2].xyz.normalized()
        target.matrix_world = Matrix.Translation(-screen * push) @ rig.matrix_world @ hand.matrix
        constraint.mute = False
        bpy.context.view_layer.update()
        poses.append([b.matrix.copy() for b in bones])
    hand.constraints.remove(constraint)
    bpy.data.objects.remove(target)
    key_turns(rig, bones, poses)


def hold_phone(rig, body, prefix: str, bone: str, action: str, length: int, parts: np.ndarray) -> dict:
    """Place the phone in a clip that holds it: the hand moved off the head if it is too near for a phone between
    them, then the phone moved by the least that leaves no skin inside it and its end past the sleeve's edge at every
    sampled frame (people_phone_fit.py), keyed on its bone for the whole clip."""
    held = rig.pose.bones[bone]
    motion.play(rig, action, 1)
    held.location, held.rotation_quaternion = (0, 0, 0), (1, 0, 0, 0)
    for k in (1, length):  # first at its place on the palm: else the moves keyed in earlier clips' tracks show through
        held.keyframe_insert("rotation_quaternion", frame=k)
        held.keyframe_insert("location", frame=k)
    pushed = 0.0
    for _ in range(3):
        got = phone_fit.fit_pushed(*phone_skin(rig, body, bone, action, length, parts), props.PHONE_M, props.PHONE_BUMP_M)
        if got is None or got["push"] == 0:
            break
        hand_off(rig, prefix, bone, action, length, got["push"])
        pushed += got["push"]
    if got is None or got["push"] > 0:
        raise RuntimeError(f"{action}: no place for the phone clear of the hand, the head and the sleeve")
    flip = np.diag([-1.0, 1.0, 1.0])  # the phone's frame to the bone's
    motion.play(rig, action, 1)
    held.rotation_quaternion = Matrix((flip @ got["turn"] @ flip).tolist()).to_quaternion()
    held.location = (flip @ got["turn"] @ np.array(got["move"])).tolist()
    for k in (1, length):
        held.keyframe_insert("rotation_quaternion", frame=k)
        held.keyframe_insert("location", frame=k)
    rig.animation_data.action = None
    motion.rest_pose(rig)
    return {"hand_off_mm": round(pushed * 1000), "tilt_deg": got["tilt_deg"],
            "slide_mm": [round(v * 1000, 1) for v in got["move"][:2]], "lift_mm": round(got["move"][2] * 1000, 1)}


def build_person(i: int, source: Path, clips: dict, atlas: np.ndarray, windows: dict) -> dict:
    avatar, sex, age, extras = PEOPLE[i]
    name, prefix = person_name(i), person_name(i) + "_"
    folder = source / "avatars" / avatar
    rig, meshes = motion.import_rig(str(folder / f"{avatar}.fbx"), anim=False)
    turn = turn_of(rig)
    for obj in [rig, *meshes]:
        obj.matrix_world = turn @ obj.matrix_world
    apply_transforms([rig, *meshes])
    biped = {b.name: our_name(b.name, prefix) for b in rig.data.bones}
    for b in list(rig.data.bones):
        b.name = biped[b.name]  # the meshes' vertex groups follow
    drop_face_bones(rig, meshes, prefix)
    names = {ours: theirs for theirs, ours in biped.items()}
    body = body_mesh(i, meshes, folder, atlas)
    before = sum(len(p.vertices) - 2 for p in body.data.polygons)
    thin_body(body, i)
    print(f"[hands] {prefix} wrists: {even_wrists(body, rig, prefix)} vertices given one blend along the arm; "
          f"hands: {smooth_hands(body)} triangles added", flush=True)
    phone, phone_bone = phone_on(rig, prefix, i, atlas)
    carried = {"phone": phone}
    if "headphones" in extras:
        carried["headphones"] = headphones_on(rig, body, prefix, i, atlas)
    if "backpack" in extras:
        carried["backpack"] = backpack_on(body, prefix, i, atlas)
    for kind, prop in carried.items():
        thin(prop, PROP_TRIANGLES[kind])
    carried = list(carried.values())
    for prop in carried:
        one_uv_map(prop, "UVMap")
    body = join([body, *carried])
    round_hair(body, i)
    body.name = body.data.name = f"{name}_body"
    parts = bone_parts(body, prefix)
    rig.name = name
    hips_rest = (rig.matrix_world @ rig.data.bones[prefix + "Hips"].head_local).z
    info = {"name": name, "rocketbox": avatar, "sex": sex, "age": age, "carries": list(extras),
            "triangles": sum(len(p.vertices) - 2 for p in body.data.polygons), "triangles_before": before, "clips": {}}
    for key in [k for k in CLIPS if not (k == "sit" and "backpack" in extras)]:
        clip = clips[key, sex]
        scale = hips_rest / clip["hips"]
        frames = clip_frames(key, clip, windows)
        takes = [(key, frames)]
        if key == "sit":
            upper = {n for n in frames[0] if any(p in n for p in UPPER)}
            takes.append(("sitphone", motion.mixed(frames, clip_frames("phone", clips["phone", sex], windows), upper)))
        for clip_name, f in takes:
            action = f"{name}_{clip_name}"
            if clip_name in PHONE_CLIPS:
                f = straight_fingers(rig, prefix, names, f)
            phone_size = (phone_bone, 1.0 if clip_name in PHONE_CLIPS else NO_PHONE)
            entry = info["clips"][clip_name] = {"duration_s": round((len(f) - 1) / motion.FPS, 3), "from": clip["file"]}
            move = Vector()
            if key in ("walk", "run"):
                f, travel = motion.in_place(f, clip["root"])
                entry.update(speed_mps=round(travel * scale / entry["duration_s"], 3), period_s=entry["duration_s"])
            if key == "sit":  # the origin on the floor under the hips, the feet on the floor
                hips = [m[clip["root"]].to_translation() * scale for m in f]
                move = -sum(hips, Vector()) / len(hips)
                move.z = 0
                motion.put_on(rig, f, names, scale, move, action, phone_size)
                move.z = -min(extent(rig, body, action, k)[0] for k in (1, len(f) // 2, len(f)))
                drop(rig, action)
            motion.put_on(rig, f, names, scale, move, action, phone_size)
            if key == "sit":
                drawn_in(rig, body, prefix, action, len(f), arms=clip_name == "sit")
                entry["reach_m"] = round(max(reach(rig, body, action, k) for k in range(1, len(f) + 1, motion.FPS // 4)), 3)
            if clip_name in PHONE_CLIPS:
                print(f"[phone] {action}: {hold_phone(rig, body, prefix, phone_bone, action, len(f), parts)}", flush=True)
            low, high = zip(*(extent(rig, body, action, k) for k in (range(1, len(f) + 1) if clip_name == "walk" else (1, len(f) // 2))))
            entry["lowest_m"] = round(min(low), 3)
            if clip_name == "walk":
                entry["top_m"] = round(max(high), 3)  # the doorway check (sim/test-models/people.test.js)
    motion.rest_pose(rig)
    info["height_m"] = round(max((body.matrix_world @ v.co).z for v in body.data.vertices), 2)
    print(f"[person] {name} {avatar}: {before} -> {info['triangles']} triangles, {info['height_m']} m, {len(rig.data.bones)} bones, clips {info['clips']}")
    return info


def extent(rig, body, action: str, frame: int) -> tuple:
    """The lowest and highest points of the posed body at one frame of a clip, over the floor."""
    motion.play(rig, action, frame)
    seen = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = seen.to_mesh()
    zs = [(seen.matrix_world @ v.co).z for v in mesh.vertices]
    seen.to_mesh_clear()
    rig.animation_data.action = None
    return min(zs), max(zs)


def posed_points(body) -> np.ndarray:
    """The body's vertices as its bones pose it now, in world space, in the mesh's own order."""
    seen = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = seen.to_mesh()
    at = np.array([seen.matrix_world @ v.co for v in mesh.vertices])
    seen.to_mesh_clear()
    return at


def reach(rig, body, action: str, frame: int) -> float:
    """How far the posed body reaches to either side of its origin, the middle of the seat, at one frame of a clip."""
    motion.play(rig, action, frame)
    far = float(np.abs(posed_points(body)[:, 0]).max())
    rig.animation_data.action = None
    return far


def limb(body, start: str, words: tuple) -> np.ndarray:
    """The vertices weighted mostly to the bones whose names begin with `start` and hold any of `words`."""
    ids = {g.index for g in body.vertex_groups if g.name.startswith(start) and any(w in g.name[len(start):] for w in words)}
    return np.array([sum(g.weight for g in v.groups if g.group in ids) > 0.5 for v in body.data.vertices])


def chain_to(rig, end: str, top: str) -> list:
    """The pose bones from `top` down to `end`, parents first."""
    chain = [rig.pose.bones[end]]
    while chain[-1].name != top:
        chain.append(chain[-1].parent)
    return chain[::-1]


def drawn_in(rig, body, prefix: str, action: str, length: int, arms: bool) -> None:
    """Bring in a hand or a foot that reaches past REACH_M to the side, in every frame of a sitting take:
    the hand to rest on its thigh, the foot straight in. Each goes by IK with its own turn kept, and the turns the IK
    gives are keyed over the take's own. arms: false for sitphone, whose arms hold the phone up in front (a broad
    man's shoulders alone reach 0.3 m)."""
    middle = length // 2 + 1
    motion.play(rig, action, middle)
    at = posed_points(body)
    goals = []  # (end bone, top of its chain, where the end's tail goes)
    for side, sign in (("Left", 1.0), ("Right", -1.0)):  # they face -y, so their left is +x
        start = prefix + side
        arm, leg = limb(body, start, ("Arm", "Hand", "Finger")), limb(body, start, ("Leg", "Thigh", "Calf", "Foot", "Toe"))
        if arms and arm.any() and (sign * at[arm, 0]).max() > REACH_M:
            hip, knee = (rig.matrix_world @ rig.pose.bones[start + b].head for b in ("UpLeg", "Leg"))
            goals.append((start + "Hand", start + "Arm", hip.lerp(knee, LAP[0]) + Vector((0, 0, LAP[1]))))
        out = (sign * at[leg, 0]).max() - REACH_M if leg.any() else 0.0
        if out > 0:
            foot = rig.pose.bones[start + "Foot"]
            goals.append((foot.name, start + "UpLeg", rig.matrix_world @ foot.tail - Vector((sign * out, 0, 0))))
    held, bones = [], []
    for end, top, point in goals:
        bone = rig.pose.bones[end]
        target = bpy.data.objects.new("ik_target", None)
        bpy.context.collection.objects.link(target)
        target.matrix_world = Matrix.LocRotScale(point, (rig.matrix_world @ bone.matrix).to_quaternion(), None)
        chain = chain_to(rig, end, top)
        constraint = bone.constraints.new("IK")
        constraint.target, constraint.use_rotation, constraint.chain_count = target, True, len(chain)
        held.append((bone, constraint, target))
        bones += chain
        print(f"[sit] {action}: {end} drawn in to {tuple(round(c, 2) for c in point)}")
    poses = []
    for k in range(1, length + 1 if goals else 1):
        bpy.context.scene.frame_set(k)
        poses.append([b.matrix.copy() for b in bones])
    for bone, constraint, target in held:
        bone.constraints.remove(constraint)
        bpy.data.objects.remove(target)
    key_turns(rig, bones, poses)


def key_turns(rig, bones: list, poses: list) -> None:
    """Key the bones' turns over the playing clip's own, frame by frame from 1, to give them the poses (their matrices
    in the armature, a list for each frame), then leave the rig at rest."""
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
    rig.animation_data.action = None
    motion.rest_pose(rig)


# ---------------------------------------------------------------------------------------------

def shared_material(out: Path, atlas: np.ndarray):
    image = bpy.data.images.new("people_atlas", ATLAS[0], ATLAS[1], alpha=True)
    image.pixels.foreach_set(atlas.ravel())
    image.filepath_raw = str(out / "people_atlas.png")
    image.file_format = "PNG"
    image.save()
    material = bpy.data.materials.new("person")
    material.use_nodes = True
    tree = material.node_tree
    bsdf = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    clip = tree.nodes.new("ShaderNodeMath")  # Round: the glTF exporter writes alphaMode MASK at 0.5, for hair and lashes
    clip.operation = "ROUND"
    tree.links.new(tex.outputs["Alpha"], clip.inputs[0])
    tree.links.new(clip.outputs[0], bsdf.inputs["Alpha"])
    bsdf.inputs["Metallic"].default_value = 0
    bsdf.inputs["Roughness"].default_value = 0.9
    material.use_backface_culling = False
    return material


def build(source: Path, out: Path, only: list) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = motion.FPS
    out.mkdir(parents=True, exist_ok=True)
    clips = load_clips(source)
    atlas = np.zeros((ATLAS[1], ATLAS[0], 4), dtype=np.float32)
    windows = {}
    people = [build_person(i, source, clips, atlas, windows) for i in only]
    material = shared_material(out, atlas)
    keep = set()
    for info in people:
        body, rig = bpy.data.objects[f"{info['name']}_body"], bpy.data.objects[info["name"]]
        body.data.materials.clear()
        body.data.materials.append(material)
        keep |= {body, rig}
    for o in list(bpy.data.objects):
        if o not in keep:
            bpy.data.objects.remove(o)
    bpy.ops.export_scene.gltf(filepath=str(out / "people.glb"), export_format="GLB", export_yup=True, export_skins=True,
                              export_animations=True, export_animation_mode="NLA_TRACKS", export_force_sampling=True,
                              export_optimize_animation_size=True, export_vertex_color="NONE", export_image_format="WEBP",
                              export_image_quality=88, export_influence_nb=4, export_materials="EXPORT",
                              export_reset_pose_bones=True,
                              # a channel for every bone, also one that never moves: without it a still bone loses its
                              # turn and shows its bind pose, so every held finger was flat
                              export_optimize_animation_keep_anim_armature=True)
    # then drop the channels that only restate the bind pose, which keeps the file near its old size
    subprocess.run(["node", str(SIM / "scripts" / "still-channels.mjs"), str((out / "people.glb").resolve())], cwd=SIM, check=True)
    meta = {
        "about": "Passengers for the platforms, built by blender/build_people_rocketbox.py from the Microsoft Rocketbox "
                 "avatar library (MIT). Each person is a node named personNN holding an armature and the skinned mesh "
                 "personNN_body; the clips are animations named personNN_<clip>. Walking speed is per person.",
        "fps": motion.FPS,
        "clips": {k: f"{what} (Rocketbox {files[0].split('/')[1]}, {files[1].split('/')[1]})" for k, (files, what) in CLIPS.items()}
        | {"sitphone": "sitting, with the upper body of the texting clip"},
        "boarding": "BART platforms are level with the car floor, so boarding uses the walk clip.",
        "people": people,
        "sources": "assets/people/people.sources.csv",
    }
    (out / "people.json").write_text(json.dumps(meta, indent=1))
    print(f"[done] wrote {out / 'people.glb'} ({(out / 'people.glb').stat().st_size / 1e6:.2f} MB)")


def lineup(out: Path, clip: str, frame: int) -> None:
    """A Workbench picture of everyone in the exported glb in a row, front and side."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = motion.FPS
    bpy.ops.import_scene.gltf(filepath=str(out / "people.glb"))
    scene = bpy.context.scene
    rigs = sorted((o for o in bpy.data.objects if o.type == "ARMATURE"), key=lambda o: o.name)
    for k, rig in enumerate(rigs):
        rig.location.x = (k - (len(rigs) - 1) / 2) * 0.8
        action = bpy.data.actions.get(f"{rig.name}_{clip}")
        rig.animation_data_create()
        rig.animation_data.action = action
        if action and action.slots:
            rig.animation_data.action_slot = action.slots[0]
    scene.frame_set(frame)
    if clip.startswith("sit"):  # a bench of the height the clips are made for, behind the hips
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0.1, SEAT_M / 2), scale=(0.8 * len(rigs) + 1, 0.2, SEAT_M))
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    scene.collection.objects.link(camera)
    width = 0.8 * len(rigs) + 1
    distance = max(width * 1.15, 3.0)
    camera.data.lens = 35
    scene.camera = camera
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.color_type = "TEXTURE"
    scene.display.shading.light = "STUDIO"
    scene.render.resolution_x, scene.render.resolution_y = max(300 * len(rigs), 900), 900
    for view, (loc, rot) in {"front": ((0, -distance, 1.0), (88, 0, 0)), "side": ((distance, 0, 1.0), (88, 0, 90))}.items():
        camera.location, camera.rotation_euler = loc, tuple(math.radians(a) for a in rot)
        scene.render.filepath = str(out / f"lineup_{clip}_{view}.png")
        bpy.ops.render.render(write_still=True)


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1:]
    source, out = Path(args[0]), Path(args[1])
    if "--lineup" in args:
        at = args.index("--lineup")
        lineup(out, args[at + 1], int(args[at + 2]) if len(args) > at + 2 and args[at + 2].isdigit() else 12)
        return
    only = [int(n) - 1 for n in args[args.index("--only") + 1].split(",")] if "--only" in args else list(range(len(PEOPLE)))
    build(source, out, only)


if __name__ == "__main__":
    main()
