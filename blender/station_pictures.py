"""Pictures of a station model: the cab film's camera set up in Blender, a still at a place along the track,
and the film beside it for comparison.

station_kit.py passes everything here on to the station scripts. Needs Blender.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

try:
    import bpy
except ImportError:  # pragma: no cover  (the film tools import without Blender)
    bpy = None

from station_baking import plan_offset, show_colour_under_light
from station_film import FilmCamera
from station_modelling import ROOT, Station


def cab_camera(st: Station, cam: FilmCamera = FilmCamera()) -> "bpy.types.Object":
    """The film's camera as a Blender camera: same lens, same mount, looking along the track."""
    data = bpy.data.cameras.new(f"{st.key}_cab_camera")
    data.sensor_fit, data.sensor_width = "HORIZONTAL", 36.0
    data.lens = cam.fx / cam.width * 36.0
    data.shift_x, data.shift_y = (cam.width / 2 - cam.cx) / cam.width, (cam.cy - cam.height / 2) / cam.width
    data.clip_start, data.clip_end = 0.1, 600.0
    obj = bpy.data.objects.new(f"{st.key}_cab_camera", data)
    st.coll.objects.link(obj)
    obj.parent = st.root
    obj.rotation_euler = (math.pi / 2, 0.0, -math.pi / 2)
    obj["film_left"], obj["film_up"] = cam.left, cam.up
    return obj


def cab_at(st: Station, cam_obj: "bpy.types.Object", s: float) -> None:
    """The film camera at arclength s; on the real curve once the station has been bent (follow_plan)."""
    x = st.x(s)
    cam_obj.location = (x, cam_obj["film_left"], cam_obj["film_up"] + float(st.rail_drop(x)))
    if getattr(st, "bent", False):
        cam_obj.location.x, cam_obj.location.y = plan_offset(st, np.array([x]), np.array([cam_obj["film_left"]]))[0]
        x1, y1 = plan_offset(st, np.array([x + 1.0]), np.array([cam_obj["film_left"]]))[0]
        cam_obj.rotation_euler.z = -math.pi / 2 + math.atan2(y1 - cam_obj.location.y, x1 - cam_obj.location.x)


class scene_kept:
    """Context manager for renders in someone's open file: puts back the camera, world, engine,
    colour view, resolution and output path, and shows only the collections named in `only`
    (top-level collections whose names start with one of them) while it is open."""

    def __init__(self, only: tuple[str, ...]) -> None:
        self.only = only

    def __enter__(self) -> "bpy.types.Scene":
        sc, r = bpy.context.scene, bpy.context.scene.render
        self.keep = (sc.camera, sc.world, r.engine, sc.view_settings.view_transform, sc.view_settings.look,
                     r.resolution_x, r.resolution_y, r.resolution_percentage, r.filepath, r.image_settings.file_format)
        self.excluded = {c.name: c.exclude for c in bpy.context.view_layer.layer_collection.children}
        for c in bpy.context.view_layer.layer_collection.children:
            c.exclude = not c.name.startswith(self.only)
        return sc

    def __exit__(self, *exc: object) -> None:
        sc, r = bpy.context.scene, bpy.context.scene.render
        (sc.camera, sc.world, r.engine, sc.view_settings.view_transform, sc.view_settings.look,
         r.resolution_x, r.resolution_y, r.resolution_percentage, r.filepath, r.image_settings.file_format) = self.keep
        for c in bpy.context.view_layer.layer_collection.children:
            c.exclude = self.excluded.get(c.name, c.exclude)


def render_still(cam_obj: "bpy.types.Object", path: Path, width: int = 1280, height: int = 720) -> None:
    scene = bpy.context.scene
    scene.camera = cam_obj
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = width, height, 100
    r.image_settings.file_format = "JPEG"
    r.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def side_by_side(pairs: list[tuple[Path, Path, str]], out: Path, width: int = 640) -> None:
    """Contact sheet: film frame on the left, render on the right, one row per moment (needs Pillow)."""
    from PIL import Image, ImageDraw
    h = width * 9 // 16
    sheet = Image.new("RGB", (width * 2, h * len(pairs)), (20, 20, 20))
    for i, (film, render, label) in enumerate(pairs):
        for j, p in enumerate((film, render)):
            sheet.paste(Image.open(p).convert("RGB").resize((width, h)), (j * width, i * h))
        ImageDraw.Draw(sheet).text((8, i * h + 6), label, fill=(255, 255, 0))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=88)


def reference_track(names: tuple[str, ...]) -> None:
    """Bring in the track and tunnel chunks whose names start with one of `names` (for renders
    only, never exported) into a "Reference: track" collection, replacing an earlier one."""
    old = bpy.data.collections.get("Reference: track")
    if old is not None:
        for o in list(old.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old)
    coll = bpy.data.collections.new("Reference: track")
    bpy.context.scene.collection.children.link(coll)
    for glb in (ROOT / "assets" / "sf" / "track.glb", ROOT / "assets" / "sf" / "tunnel.glb"):
        if not glb.exists():
            continue
        before = set(bpy.data.objects)
        stores = (bpy.data.meshes, bpy.data.materials, bpy.data.images)
        held = [set(store) for store in stores]
        bpy.ops.import_scene.gltf(filepath=str(glb))
        for o in set(bpy.data.objects) - before:
            if o.name.startswith(names):
                for c in o.users_collection:
                    c.objects.unlink(o)
                coll.objects.link(o)
            else:
                bpy.data.objects.remove(o, do_unlink=True)
        for store, old_ones in zip(stores, held):  # the rest of the line, or it stays in memory through the bake
            bpy.data.batch_remove([d for d in store if d not in old_ones and not d.users])


def film_shots(st: Station, cam: FilmCamera, film, frames: list[int], stop_frame: int, shots_dir: Path) -> list[tuple]:
    """Render the film's camera at the given film frames as the simulator would show the station
    (only its faint ambient light and a headlight), and return (film frame, render, label) pairs
    for side_by_side. film is a station_film.Film; its ref_dir gets the 4K frames."""
    from station_film import extract_frame
    world = bpy.data.worlds.get(f"{st.key}_world") or bpy.data.worlds.new(f"{st.key}_world")
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value, bg.inputs["Strength"].default_value = (0.5, 0.52, 0.55, 1.0), 0.06
    cam_obj = bpy.data.objects.get(f"{st.key}_cab_camera") or cab_camera(st, cam)
    if bpy.data.objects.get(f"{st.key}_headlight") is None:
        data = bpy.data.lights.new(f"{st.key}_headlight", "SPOT")
        data.energy, data.spot_size, data.color = 300.0, 0.64, (1.0, 0.94, 0.85)
        head = bpy.data.objects.new(f"{st.key}_headlight", data)
        st.coll.objects.link(head)
        head.parent, head.location = cam_obj, (0.0, -0.3, 0.0)
    show_colour_under_light(list(st.coll.all_objects))
    pairs = []
    with scene_kept(only=(st.title, "Reference: track")) as scene:
        scene.world = world
        try:
            scene.render.engine = "BLENDER_EEVEE"
        except TypeError:  # the identifier differs between Blender versions
            scene.render.engine = "BLENDER_EEVEE_NEXT"
        scene.view_settings.view_transform, scene.view_settings.look = "Standard", "None"
        for frame in frames:
            s = film.s_at(min(frame, stop_frame))
            cab_at(st, cam_obj, s)
            out = shots_dir / f"render_{frame:06d}.jpg"
            render_still(cam_obj, out)
            src = extract_frame(frame, film.ref_dir / f"{frame:06d}.jpg")
            pairs.append((src, out, f"film {frame}   s = {s:.1f} m"))
    return pairs


def save_blend(st: Station, path: Path) -> None:
    """The station's collection (and its bake lamps) alone, as a .blend file of its own."""
    blocks = {st.coll, *st.coll.children_recursive, *st.coll.all_objects}
    bpy.data.libraries.write(str(path), blocks, path_remap="ABSOLUTE", fake_user=True)
