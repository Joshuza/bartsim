"""Preview pictures of a built track, for blender/build_track.py: the cab's view, close-ups and a map."""
from __future__ import annotations

import math
from pathlib import Path

from mathutils import Vector
import bpy
import numpy as np

from track_blender import link, log, path_object, principled


def look(cam: bpy.types.Object, eye: np.ndarray, target: np.ndarray) -> None:
    cam.location = eye
    cam.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()


def render(path: Path) -> None:
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    log(f"rendered {path}")


def emission(name: str, colour: tuple[float, float, float]) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    bsdf = principled(mat)
    bsdf.inputs["Base Color"].default_value = (0, 0, 0, 1)
    bsdf.inputs["Emission Color"].default_value = (*colour, 1)
    bsdf.inputs["Emission Strength"].default_value = 1.0
    return mat


def previews(track, out_dir: Path) -> None:
    scene = bpy.context.scene
    try:
        scene.render.engine = "BLENDER_EEVEE"
    except TypeError:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 1280, 720, 100
    scene.eevee.taa_render_samples = 16
    scene.render.image_settings.file_format = "PNG"
    world = bpy.data.worlds.new("sky")
    if world.node_tree is None or not world.node_tree.nodes:
        world.use_nodes = True
    background = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs[0].default_value = (0.55, 0.62, 0.72, 1)
    scene.world = world
    sun = link(bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")))
    sun.data.energy = 4.0
    sun.rotation_euler = (math.radians(50), 0, math.radians(135))
    cam = link(bpy.data.objects.new("camera", bpy.data.cameras.new("camera")))
    cam.data.clip_start, cam.data.clip_end = 0.1, 30000
    scene.camera = cam
    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in out_dir.glob("*.png"):  # view names carry their arclength, which moves when the data does
        stale.unlink()
    up = np.array([0, 0, 1.0])

    def cab(name: str, s: float) -> None:  # driver's eye about 2.2 m above the rail, looking 60 m ahead
        s = max(s, 0.0)
        cam.data.type, cam.data.lens = "PERSP", 24
        look(cam, track.pos(s) + 2.2 * up, track.pos(min(s + 60, track.length)) + 0.8 * up)
        render(out_dir / f"{name}_s{round(s):05d}.png")

    def close(name: str, s: float) -> None:  # low three-quarter view of the cross-section
        t = track.tangent(s)
        left = np.array([-t[1], t[0], 0])
        cam.data.type, cam.data.lens = "PERSP", 35
        look(cam, track.pos(s) - 5.5 * t + 2.8 * left + 1.7 * up, track.pos(s + 2) - 0.1 * up)
        render(out_dir / f"{name}_s{round(s):05d}.png")

    bends = [np.linalg.norm(track.tangent(s + 10) - track.tangent(s - 10)) for s in np.arange(20, track.length - 80, 10.0)]
    tight = 20 + 10.0 * int(np.argmax(bends))
    runs = [max(bends[i:i + 60]) for i in range(len(bends) - 60)]
    straight = 20 + 10.0 * int(np.argmin(runs))  # start of the straightest 600 m
    open_s = [g for g in track.data["segments"] if g["kind"] in ("at_grade", "cut")]
    open_mid = max(open_s, key=lambda g: g["s1"] - g["s0"]) if open_s else None
    cab("cab_curve_subway", tight - 40)
    cab("cab_straight_subway", straight)
    close("closeup_slab", straight)
    if open_mid:
        mid = (open_mid["s0"] + open_mid["s1"]) / 2
        cab("cab_curve_open", mid - 60)
        close("closeup_ballast", mid)
        close("closeup_bed_change", open_mid["s1"] - 2)

    # Overview from above. The track is far thinner than a pixel at this scale, so a
    # preview-only ribbon is swept along the same path, coloured by segment kind.
    colours = {"tunnel": (0.05, 0.25, 0.9), "cut": (0.9, 0.45, 0.0), "at_grade": (0.0, 0.6, 0.15), "bridge": (0.8, 0.0, 0.1)}
    for g in track.data["segments"]:
        ribbon = path_object("ribbon", track.path(g["s0"], g["s1"], np.zeros(3)))
        ribbon.data.bevel_depth = 28.0
        ribbon.location.z = 200
        ribbon.data.materials.append(emission("ribbon_" + g["kind"], colours[g["kind"]]))
    white, dark = emission("label", (1, 1, 1)), emission("dot", (0.02, 0.02, 0.02))
    for st in track.data["stations"]:
        p = track.pos(st["s_center"])
        font = bpy.data.curves.new("label", "FONT")
        font.body, font.size = f"{st['name']}  s={st['s_center']:.0f} m", 150
        label = link(bpy.data.objects.new("label", font))
        west = p[0] < (track.xyz[:, 0].min() + track.xyz[:, 0].max()) / 2
        font.align_x = "LEFT" if west else "RIGHT"  # label on the side the route is not on
        label.location = (p[0] + (150 if west else -150), p[1] - 50, 320)
        label.data.materials.append(white)
        dot = path_object("dot", track.path(st["s_platform_start"], st["s_platform_end"], np.zeros(3)))
        dot.data.bevel_depth = 60.0
        dot.location.z = 260
        dot.data.materials.append(dark)
    lo, hi = track.xyz.min(0), track.xyz.max(0)
    for row, (kind, colour) in enumerate(colours.items()):
        font = bpy.data.curves.new("legend", "FONT")
        font.body, font.size = kind.replace("_", " "), 150
        legend = link(bpy.data.objects.new("legend", font))
        legend.location = (hi[0] - 900, lo[1] + 700 - 220 * row, 320)
        legend.data.materials.append(emission("legend_" + kind, colour))
    cam.data.type = "ORTHO"
    scene.render.resolution_x, scene.render.resolution_y = 720, 1280  # the route runs south to north
    cam.data.ortho_scale = 1.15 * max(hi[1] - lo[1], (hi[0] - lo[0]) * 1280 / 720)  # ortho_scale spans the longer side
    cam.location = ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, 5000)
    cam.rotation_euler = (0, 0, 0)
    sun.data.energy = 0.0
    background.inputs[0].default_value = (0.16, 0.17, 0.19, 1)
    render(out_dir / "overview.png")
