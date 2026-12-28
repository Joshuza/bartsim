"""Cab renders of the above-ground stretch, for checking the model against the film by eye.

Imported by blender/build_above_ground.py after it exports (needs Blender). Renders the
film's camera at a list of arclengths with the track, tunnel, station and above-ground models
loaded, under the same sky as the simulator, into data/above_ground/shots/render_s<s>.jpg, then
calls pipeline/above_ground_compare.py, which pairs each with its film frame in
data/above_ground/shots/above_ground_compare.jpg.
"""
from __future__ import annotations

import math
import subprocess
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "data" / "above_ground" / "shots"
SKY = ROOT / "assets" / "sky" / "mud_road_puresky_2k.hdr"
MODELS = [ROOT / "assets" / "sf" / p for p in ("track.glb", "tunnel.glb", "stations/balboa_park.glb", "above_ground.glb")]
CAM_LEFT, CAM_UP, FX, WIDTH = 1.13, 2.0, 1022.0, 1920.0  # the film camera (docs/station-modelling.md)
RENDER_W, RENDER_H = 960, 540


def setup_scene() -> bpy.types.Object:
    for path in MODELS:
        if path.exists():
            bpy.ops.import_scene.gltf(filepath=str(path))
    scene = bpy.context.scene
    try:
        scene.render.engine = "BLENDER_EEVEE"
    except TypeError:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.eevee.taa_render_samples = 16
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = RENDER_W, RENDER_H, 100
    scene.render.image_settings.file_format = "JPEG"
    scene.view_settings.view_transform = "Standard"
    world = bpy.data.worlds.new("sky")
    world.use_nodes = True
    nt = world.node_tree
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(SKY))
    nt.links.new(env.outputs["Color"], next(n for n in nt.nodes if n.type == "BACKGROUND").inputs["Color"])
    scene.world = world
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 1.5  # weak, overcast (as DAYLIGHT.sunIntensity in the sim)
    sun.rotation_euler = (math.radians(65), 0, math.radians(-115))
    scene.collection.objects.link(sun)
    cam = bpy.data.objects.new("cab", bpy.data.cameras.new("cab"))
    cam.data.sensor_fit, cam.data.sensor_width = "HORIZONTAL", 36.0
    cam.data.lens = FX / WIDTH * 36.0
    cam.data.clip_start, cam.data.clip_end = 0.1, 3000
    scene.collection.objects.link(cam)
    scene.camera = cam
    return cam


def place(cam: bpy.types.Object, track, s: float) -> None:
    pos, t, n = track.frame(np.array([s]))
    eye = pos[0] + np.r_[n[0] * CAM_LEFT, CAM_UP]
    ahead = track.frame(np.array([s + 60.0]))[0][0] + np.r_[n[0] * CAM_LEFT, CAM_UP]
    direction = Vector(ahead - eye)
    direction.z = 0.0  # the film camera is level
    cam.matrix_world = Matrix.Translation(Vector(eye)) @ direction.to_track_quat("-Z", "Y").to_matrix().to_4x4()


def render(track, shots: list[float]) -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    for old in SHOTS.glob("render_s*.jpg"):
        old.unlink()
    cam = setup_scene()
    for s in shots:
        place(cam, track, s)
        bpy.context.scene.render.filepath = str(SHOTS / f"render_s{round(s):05d}.jpg")
        bpy.ops.render.render(write_still=True)
    subprocess.run([str(ROOT / "tools" / "lidar" / ".venv" / "bin" / "python"), str(ROOT / "pipeline" / "above_ground_compare.py")], check=True)
