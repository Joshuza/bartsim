"""Build the BART Fleet of the Future D car (the cab car) and export it for the simulator.

What it makes
  assets/train/fotf_d_car.glb           the car: exterior and an operator's cab
  assets/train/fotf_d_car.sources.json  photo credits, the operator eye point, size stats
  data/train/fotf_d_car.blend           the Blender scene, for looking at by hand
  data/train/tex/                       the textures it draws
  data/train/shots/                     renders to check the work against the photos

Run headless (one Blender at a time, low priority, under 2 GB of memory):
  nice -n 10 /Applications/Blender.app/Contents/MacOS/Blender --background \
      --python blender/build_fotf_car.py -- [--no-render] [--no-tunnel] [--no-bake]
  --no-render skips all renders; --no-tunnel skips only the cab view inside the SF tunnel
  model, which loads assets/sf/tunnel.glb and track.glb and takes longest; --no-bake skips
  baking the saloon's light (quick look only: the saloon then has no light of its own).
  The bake runs Cycles on the CPU; the whole build peaks at about 2.4 GB (measured).
The E car (no cab) is built by blender/build_fotf_e_car.py from the same parts.

Where the code is
  fotf_layout.py    the dimensions: cross-section, roof fairing, where doors and windows are
  fotf_parts.py     materials, Blender helpers, the openings cut into the shell, export
  fotf_paint.py     the paint, all drawn: flanks, logo, flag, numbers, nose front, roof sheets
  fotf_side.py      window frames, the roof fairing, the door rails
  fotf_door_leaves.py  the doors and their lamps; fotf_doors.py how they move
  fotf_underframe.py   trucks and underfloor equipment
  fotf_fittings.py  couplers, the fittings of a plain car end, roof fittings, car numbers
  fotf_d_nose.py    the hull, the nose moulding, glazing, lamps
  fotf_d_cab.py     the operator's cab interior: shell, windows, ceiling, back wall, light
                    bake and the cab renders; fotf_d_cab_console.py the console and seat;
                    fotf_d_cab_parts.py its layout, texture atlas and helpers
  fotf_saloon.py    the passenger saloon behind the cab (the node "saloon" in the exterior)
                    (its own header lists the files it is made of)
  fotf_doors.py     the passenger doors' open and close animations
  this file         puts the car together, checks it, writes the files and the renders

AXES AND ORIGIN
  Blender: x = the car's left, y = toward the rear, z = up. The car faces -Y, which is
  Blender's own "front". Origin: track centreline, top of rail, under the front face of the
  nose (the foremost point of the centre facet). The coupler sticks out to y = -0.40.
  glTF (+Y up): x = left, y = up, z = FORWARD. The car extends toward -Z, its nose face is
  at z = 0 and its coupler face at z = +0.40.
  Root node "fotf_d_car" has two children, "exterior" and "cab_interior". The simulator shows
  only cab_interior in the cab view, so all glass is in the exterior. The passenger saloon is
  the node "saloon" inside the exterior; the door leaves door_<left|right>_<1..3><a|b> carry
  the animations door_open_left, door_close_left, door_open_right, door_close_right.
  Operator eye, glTF: (-0.86, 2.24, -0.84), on the car's right (fotf_d_cab.EYE).

DIMENSIONS AND WHERE THEY COME FROM (the tag after each constant)
  [PUB]    bart.gov/about/history/facts, read 2026-12-03 and again 2026-12-04: one set of
           figures for the D and E cars: 70 ft over coupler faces, 126 in wide, floor 39 in
           above the rail, gauge 5 ft 6 in. bart.gov "New Features" page: three doors per
           side (two near the ends where the old cars had them, one in the middle).
  [PHOTO]  Measured on the photos in data/car_images/fotf/ (file given at each constant).
           The head-on photo commons_63270197 (Dublin/Pleasanton, October 2016) was scaled
           three ways that agree: nose width = 3.20 m; the platform edge 0.99 m above the
           rail; the right running rail 0.84 m off the centreline. That gives 293 px/m.
  [CLOUD]  The Spotter registration in data/car_trial/spotter_fotf/ (nose plan bow and
           windshield rake, scaled to the 3.20 m width).
  [RECALL] From memory of the legacy cars, not confirmed for this car: 50 ft truck centres,
           7 ft wheelbase, 30 in wheels.
  INVENTED No source: shape made up to be plausible. Most sizes inside the cab are in this
           class; fotf_d_cab.py says which of its parts are photographed.

  The published height is NOT used. bart.gov (read 2026-12-04) says "Nominal height from
  top of rail to rooftop 12ft 8-1/8 in" (3.864 m) and gives no qualifier: nothing about roof
  equipment or antennas. The roof photos (commons_186689883 from straight above,
  commons_184118505 and commons_150154461 from overpasses) show nothing standing on the
  roof but a fin about 0.1 m tall: the air conditioning is inside the roof line. So roof
  equipment cannot explain the figure. On every photo the nose is 0.84 as tall as it is
  wide (Spotter measures the same 0.839), and the head-on photo, scaled by the rail gauge,
  puts the top of the nose at 3.15 m. The roof is therefore at 3.17 to 3.20 m, the height
  BART publishes for the old cars (10 ft 6 in); 3.864 m would make the nose a fifth taller
  than every photo shows. One guess, not confirmed: "10 ft 8-1/8 in" (3.254 m) would fit
  the photos within 6 cm, so the 12 may be a misprint. ROOF_Z is one constant in
  fotf_parts.py if that turns out wrong.

TEXTURES, all drawn (fotf_paint.py); photos are only measured, none of their pixels are used
  nose_front.jpg   the front of the nose, seen square on
  livery.jpg       both flanks: metal, paint, belt line, flag, logo plate, grilles
  car_number_d.png, roof_number_d.png  the car number, on the panels car_number_panels and
                   roof_number_panel (UVs 0..1, the roof's 0..0.784 across; u to the viewer's
                   right, v up), so the simulator
                   can draw each car's own number
  roof.jpg         the joints between the roof sheets
  destination_sign.png  "Antioch" and the Yellow line square; the sign is the flat mesh
                   destination_sign_panel with 0..1 UVs, so the sim can draw another
  The two cab screens carry no texture: the simulator draws the live picture on them.

To rebuild inside a live Blender instead (keeps the open scene, adds one collection):
  import sys; sys.path.insert(0, ".../blender"); import build_fotf_car as m
  m.build_d_car(origin=(-1400.0, 0.0, 0.0))
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))  # Blender does not put the script's folder on the path

import bmesh  # noqa: E402

from fotf_d_cab import CAB_BACK, EYE, build_cab, render_cab_shots  # noqa: E402
from fotf_d_nose import (BODY_LEN, COUPLER_REACH, HULL_SLOTS, build_glazing, build_hull, build_lights,  # noqa: E402
                         build_nose_parts, marker_texture, nose_texture, sign_texture)
from fotf_door_leaves import build_door_leaves  # noqa: E402
from fotf_fittings import build_couplers, build_number_panels, build_plain_end, build_roof_fittings  # noqa: E402
from fotf_layout import DOOR_PITCH_D, LENGTH_OVER_COUPLERS, SHELL, WINDOWS_TO_END_D, window_frames  # noqa: E402
from fotf_paint import SEAM_Y, livery_atlas, roof_texture  # noqa: E402
from fotf_parts import (OUT, PHOTOS, ROOT, SHOT_TARGET, SHOTS, WORK, Car, aim, check_body, credit, export_glb,  # noqa: E402
                        end_window_cutters, flank_cutters, log, read_image, render, resize, setup_render, write_image)
from fotf_saloon import add_saloon_materials, build_saloon, build_saloon_floor, interior_credits  # noqa: E402
from fotf_side import build_door_rails, build_fairing, build_windows  # noqa: E402
from fotf_side_detail import build_side_plates, side_detail_pictures  # noqa: E402
from fotf_underframe import build_running_gear  # noqa: E402

COLLECTION = "Train: Fleet of the Future D car"
DOOR_CENTRES = (5.24, 5.24 + DOOR_PITCH_D, 5.24 + 2 * DOOR_PITCH_D)  # [PHOTO] distances behind the nose face
CAB_END_WINDOW = (2.68, 3.62)  # [PHOTO] commons_80644044: the frame of the one window between the cab and the first door
ROOF_NUMBER_Y = 1.05  # [PHOTO] the roof number's middle, behind the nose (commons_184118505)
ROOF_NUMBER_IN = 0.70  # [PHOTO] commons_133850500: at a plain end, the number's middle this far in from the end wall
# [PHOTO] commons_63270197 and commons_67894880 solved together: the coupler face stands 0.20 m ahead of the nose, not
# COUPLER_REACH. The car keeps its length over couplers for now: the game draws a coupler that meets nothing this
# much further back (sim/src/car.js poseCar), and two noses coupled in a joined train keep the full reach.
FREE_COUPLER_SET_BACK = 0.20
LIGHTS = ("headlight_left", "headlight_right", "taillight_left", "taillight_right", "marker_bar", "destination_sign_panel",
          "car_number_panels", "roof_number_panel")

# The simulator's cab camera aims at the track this far ahead (sim/src/config.js, CAB.lookAheadM),
# at eye height; the tunnel render uses the same aim and an 86 degree horizontal view.
LOOK_AHEAD_M, CAB_HFOV_DEG = 25.0, 86.0
TUNNEL_S = 9400.0  # arclength (m) on assets/sf/centerline.json for the tunnel cab render

REFERENCE_ONLY = [  # read for shape and layout, never used as textures
    "fotf/commons_154179477_Delivered_BART_car_4502_at_Hayward_yard.jpg",
    "fotf/commons_186689883_BART_train_at_Millbrae_from_overhead_January_202.jpg",
    "fotf/commons_150154461_Northbound_Green_Line_train_in_Hayward_1_May_202.jpg",
    "fotf/commons_187944673_BART_train_at_Lake_Merritt_January_2026.jpg",
    "fotf/commons_194890618_BART_car_4760_at_Civic_Center_station_June_2026.jpg",
    "fotf/commons_64377225_New_BART_train_in_Hayward_Yard_October_2017.jpg",
    "fotf/commons_63270451_Operator_s_cab_of_BART_D_car_mockup_April_2014.jpg",
    "fotf/flickr_14183787532_Swiveling_chair_in_new_BART_car_operators_cab.jpg",
    "fotf/flickr_30323745672_A_peek_into_the_cab.jpg",
]


def eye_gltf() -> list[float]:
    """The operator eye in the glTF frame: Blender (x, y, z) -> glTF (x, z, -y)."""
    return [EYE[0], EYE[2], -EYE[1]]


def build_d_car(origin: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> Car:
    frames = [CAB_END_WINDOW] + window_frames(DOOR_CENTRES, WINDOWS_TO_END_D, plain_front=False)
    livery = livery_atlas(BODY_LEN, True, DOOR_CENTRES, frames, WORK / "tex" / "livery.jpg")
    textures = {"nose_paint": nose_texture(), **livery, "roof_white": roof_texture(WORK / "tex" / "roof.jpg"),
                "destination_sign": sign_texture(), "emit_marker": marker_texture(), **side_detail_pictures(WORK / "tex")}
    car = Car("fotf_d_car", COLLECTION, origin, textures, cab=True)
    bm = bmesh.new()
    flank_cutters(bm, DOOR_CENTRES, frames, HULL_SLOTS.index("black_trim"))
    end_window_cutters(bm, BODY_LEN, HULL_SLOTS.index("black_trim"))  # the end door's windows
    build_hull(car, car.add("flank_cutters", bm, HULL_SLOTS))
    build_glazing(car)
    build_lights(car)
    build_nose_parts(car)
    build_windows(car, frames)
    build_fairing(car, SEAM_Y, BODY_LEN, (False, True), (0.0, BODY_LEN), DOOR_CENTRES)
    add_saloon_materials(car)
    build_door_leaves(car, DOOR_CENTRES, frames, (0.0, BODY_LEN), BODY_LEN)
    build_door_rails(car, DOOR_CENTRES)
    build_side_plates(car, DOOR_CENTRES, frames, (0.0, BODY_LEN))
    build_saloon_floor(car, CAB_BACK + 0.05, BODY_LEN)
    build_saloon(car, CAB_BACK + 0.06, BODY_LEN - SHELL - 0.02, DOOR_CENTRES, frames, (False, True), "--no-bake" not in sys.argv)
    build_plain_end(car, BODY_LEN, +1, "X")
    build_couplers(car, -COUPLER_REACH, LENGTH_OVER_COUPLERS - COUPLER_REACH)
    bpy.data.objects["coupler_front"]["free_set_back_m"] = FREE_COUPLER_SET_BACK  # a glTF extra (sim/src/car.js)
    build_roof_fittings(car, (2.26, BODY_LEN - 0.52), BODY_LEN - 2.2)
    build_number_panels(car, True, 0.0, BODY_LEN, ((ROOF_NUMBER_Y, 1), (BODY_LEN - ROOF_NUMBER_IN, -1)))
    trucks = build_running_gear(car, LENGTH_OVER_COUPLERS / 2 - COUPLER_REACH)
    build_cab(car, "--no-bake" not in sys.argv)
    check_body(car, trucks, -COUPLER_REACH)
    return car


def write_sources(stats: dict) -> None:
    doc = {
        "asset": "assets/train/fotf_d_car.glb",
        "built_by": "blender/build_fotf_car.py (with fotf_parts.py, fotf_d_nose.py, fotf_d_cab.py)",
        "axes": "glTF: +Y up, +Z forward, +X the car's left. Origin on the track centreline at top of rail under the nose face.",
        "operator_eye_gltf": eye_gltf(),
        "operator_eye_note": "Seated operator on the car's right, behind the right-hand windshield. Sim: CAR.eye in sim/src/config.js.",
        "length_over_couplers_m": LENGTH_OVER_COUPLERS,
        "length_source": "https://www.bart.gov/about/history/facts: 'length over coupler faces - 70ft' (one figure for D and E cars)",
        "stats": stats,
        "textures_from_photos": [],
        "textures_drawn": ["nose_front.jpg: the front of the nose", "livery.jpg: both flanks, with the flag and the logo plate",
                           "roof.jpg: the roof sheet joints", "car_number_d.png, roof_number_d.png: the car number",
                           "cab.png and cab_fabric.png: the cab's colours, signs, grilles and seat fabric"],
        "car_numbers": "car_number_panels (cream digits, 4 quads: each flank, both ends) and roof_number_panel (black "
                       "digits) carry 3021 until the simulator draws each car's own; u to the viewer's right, v up, on the "
                       "flanks the X end's number in the lower half, the Y end's (the cab) in the upper. D cars are numbered 3001 to 3310 (Wikipedia, Bay Area Rapid Transit rolling stock)",
        "cab_displays": "cab_display_main and cab_display_side are blank screens; the simulator draws on them",
        "cab": "cab_interior: cab_body (one mesh; atlas cab.png on UV 1, baked light on UV 2 as emission), the two "
               "screens, sun_visor, cab_wiper (a copy of the exterior wiper for the cab view). See blender/fotf_d_cab.py",
        "saloon": "the node 'saloon' (child of exterior): the passenger interior, see blender/fotf_saloon.py. "
                  "saloon_body carries a baked lightmap (UV 2) as emission; seats, seat poles and straps are "
                  "EXT_mesh_gpu_instancing nodes",
        "door_animations": "door_open_left, door_close_left, door_open_right, door_close_right (3 s each, "
                           "an assumption); left and right are the car's own sides; see blender/fotf_doors.py",
        "interior_photos": interior_credits(),
        "destination_sign": "destination_sign_panel: a flat quad, UVs 0..1 (u to the viewer's right, v up), "
                            "material fotf_destination_sign, default picture 'Antioch' (drawn)",
        "photos_used_as_shape_reference_only": [credit(f, "shape reference") for f in [s[1] for s in SHOTS] + REFERENCE_ONLY],
    }
    (OUT / "fotf_d_car.sources.json").write_text(json.dumps(doc, indent=2) + "\n")
    log(f"wrote {OUT / 'fotf_d_car.sources.json'}")


# ---------------------------------------------------------------- renders

def render_compare(cam: bpy.types.Object, shots_dir: Path) -> None:
    """Render from the angle of each comparison photo, then pair them up in fotf_compare.jpg."""
    target = Vector(SHOT_TARGET)
    rows = []
    for name, file, az, el, dist, px_per_m, (tx, ty) in SHOTS:
        photo = read_image(PHOTOS / file)
        ph, pw, _ = photo.shape
        focal_px = dist * px_per_m
        a, e = math.radians(az), math.radians(el)
        cam.location = target + dist * Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
        cam.data.sensor_fit, cam.data.sensor_width = "HORIZONTAL", 36.0
        cam.data.lens = 36.0 * focal_px / pw
        toward = (target - cam.location).to_track_quat("-Z", "Y").to_matrix().to_4x4()
        # turn the camera so the target lands on the pixel it has in the photo
        yaw = Matrix.Rotation(math.atan((tx - pw / 2) / focal_px), 4, "Y")
        pitch = Matrix.Rotation(-math.atan((ph / 2 - ty) / focal_px), 4, "X")
        cam.matrix_world = Matrix.Translation(cam.location) @ toward @ yaw @ pitch
        render(shots_dir / f"{name}.png")
        crop_h = pw * 9 // 16  # the render shows the photo's full width and its middle rows
        top = max(0, (ph - crop_h) // 2)
        rows.append(np.concatenate([resize(photo[top:top + crop_h], 640, 360), resize(read_image(shots_dir / f"{name}.png"), 640, 360)], axis=1))
    write_image(np.concatenate(rows, axis=0), shots_dir / "fotf_compare.jpg", quality=88)
    log(f"wrote {shots_dir / 'fotf_compare.jpg'} (left: photo, right: render)")


def import_chunks(path: Path, s0: float, s1: float) -> None:
    """Import a chunked SF model and keep only the chunks (named kind_sAAAAA_sBBBBB) overlapping s0..s1."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    for o in set(bpy.data.objects) - before:
        parts = o.name.split("_s")
        keep = len(parts) == 3 and float(parts[1]) <= s1 and float(parts[2].split(".")[0]) >= s0
        if not keep and o.type == "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.orphans_purge(do_recursive=True)


def render_tunnel_view(shots_dir: Path) -> None:
    """The cab view at TUNNEL_S, lit like the simulator: the exported glb's cab_interior only,
    inside the tunnel and track models, with the sim's headlight, cab lamp, ambient light,
    tunnel emissive scale and exposure (sim/src/config.js LOOK and MODELS)."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cam = setup_render()
    for name in ("preview_track", "sun"):
        bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)
    pts = np.array(json.loads((ROOT / "assets" / "sf" / "centerline.json").read_text())["points"])
    at = lambda s: Vector([float(np.interp(s, pts[:, 0], pts[:, k])) for k in (1, 2, 3)])  # noqa: E731
    nose, fwd = at(TUNNEL_S), (at(TUNNEL_S) - at(TUNNEL_S - 2.0)).normalized()  # sim: 2 m heading chord
    left = Vector((0, 0, 1)).cross(fwd).normalized()
    up = fwd.cross(left)
    frame = Matrix((
        (left.x, -fwd.x, up.x, nose.x), (left.y, -fwd.y, up.y, nose.y), (left.z, -fwd.z, up.z, nose.z), (0, 0, 0, 1)))

    import_chunks(ROOT / "assets" / "sf" / "tunnel.glb", TUNNEL_S - 100, TUNNEL_S + 300)
    for mat in bpy.data.materials:  # sim MODELS.emissiveScale.tunnel
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if mat.node_tree else None
        if bsdf is not None:
            bsdf.inputs["Emission Strength"].default_value *= 0.12
    import_chunks(ROOT / "assets" / "sf" / "track.glb", TUNNEL_S - 100, TUNNEL_S + 300)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(OUT / "fotf_d_car.glb"))
    car = {o.name: o for o in set(bpy.data.objects) - before}
    car["fotf_d_car"].matrix_world = frame
    for o in car.values():
        if o.parent is not None and o.parent.name == "exterior":
            o.hide_render = True

    world = bpy.context.scene.world  # three.js ambient 0.3 -> background radiance 0.3 / pi
    background = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs[0].default_value, background.inputs[1].default_value = (1, 1, 1, 1), 0.3 / math.pi
    lamp = bpy.data.objects.new("cab_lamp", bpy.data.lights.new("cab_lamp", "POINT"))
    lamp.data.energy, lamp.data.shadow_soft_size = 0.5 * 4 * math.pi, 0.05  # 0.5 cd; Blender W = cd * 4 pi
    lamp.location = frame @ Vector((EYE[0], 0.6, 2.85))
    head = bpy.data.objects.new("headlight", bpy.data.lights.new("headlight", "SPOT"))
    head.data.energy, head.data.spot_size, head.data.spot_blend = 200 * 4 * math.pi, 0.64, 0.3
    head.location = frame @ Vector((0, -0.05, 1.4))
    head.rotation_euler = (at(TUNNEL_S + 40) - head.location).to_track_quat("-Z", "Y").to_euler()
    for o in (lamp, head):
        bpy.context.scene.collection.objects.link(o)
    try:
        bpy.context.scene.view_settings.view_transform = "Khronos PBR Neutral"  # the sim's Neutral tone mapping
    except TypeError:
        log("no Khronos PBR Neutral view transform here, rendering with Standard")
    bpy.context.scene.view_settings.exposure = math.log2(1.15)
    eye = frame @ Vector(EYE)  # sim: aim at the track 25 m ahead of the eye, raised to the eye's offset
    ahead = at(TUNNEL_S - EYE[1] + LOOK_AHEAD_M) + left * EYE[0] + up * EYE[2]
    aim(cam, eye, ahead, CAB_HFOV_DEG)
    render(shots_dir / "operator_eye_tunnel_s9400.png")


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    bpy.ops.wm.read_factory_settings(use_empty=True)
    car = build_d_car()
    write_sources(export_glb(car, OUT / "fotf_d_car.glb", ["cab_interior", "exterior"], LIGHTS, COUPLER_REACH))
    shots = WORK / "shots"
    if "--no-render" not in args:
        cam = setup_render()
        render_compare(cam, shots)
        render_cab_shots(car, cam, shots)
    for img in bpy.data.images:  # keep the .blend small and pointing at the texture files
        if img.filepath:
            img.filepath = bpy.path.relpath(img.filepath, start=str(WORK))
    bpy.ops.wm.save_as_mainfile(filepath=str(WORK / "fotf_d_car.blend"), compress=True)
    log(f"saved {WORK / 'fotf_d_car.blend'}")
    if "--no-render" not in args and "--no-tunnel" not in args:
        render_tunnel_view(shots)


if __name__ == "__main__":
    main()
