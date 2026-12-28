"""Build the BART Fleet of the Future E car (the car without a cab) and export it for the simulator.

The E car is the D car's body with a plain end at both ends: the same cross-section, windows,
doors, roof fairing, couplers and trucks (the files are listed in build_fotf_car.py), the end
paint with the logo plate and the car number at both ends, and no nose, cab or lamps.

What it makes
  assets/train/fotf_e_car.glb           the car, root "fotf_e_car" with one child "exterior"
  assets/train/fotf_e_car.sources.json  dimensions, sources, size stats
  data/train/fotf_e_car.blend           the Blender scene
  data/train/tex/livery_e.jpg           its flanks, all drawn
  data/train/shots/interior_compare.jpg the saloon from inside beside two interior photos
  data/train/shots/e_car_doors_open.png the E car from the platform side with its left doors open

The passenger saloon (fotf_saloon.py) is the node "saloon" in the exterior; the door leaves
carry the animations door_open_left, door_close_left, door_open_right, door_close_right
(fotf_doors.py).

Run headless (blender/compare_fotf_cars.py then shows both cars beside the photos):
  nice -n 10 /Applications/Blender.app/Contents/MacOS/Blender --background \
      --python blender/build_fotf_e_car.py -- [--no-render] [--no-bake]
  (--no-bake: as for build_fotf_car.py; the whole build peaks at about 2.4 GB, measured)

AXES AND ORIGIN (same axes as the D car; the origin differs because there is no nose)
  Blender: x = the car's left, y = toward the rear, z = up. Origin on the track centreline at
  top of rail, at the FRONT COUPLER FACE. The car runs from y = 0 (front coupler face) to
  y = 21.336 (rear coupler face); the body end walls are at y = 0.19 and 21.146.
  glTF (+Y up): x = left, y = up, z = forward. The front coupler face is at z = 0 and the car
  extends toward -Z, to the rear coupler face at z = -21.336.
  To couple it behind a car whose rear coupler face is at some point on the track, put the
  E car's origin on that point, facing the same way.

LENGTH
  70 ft (21.336 m) over coupler faces. bart.gov/about/history/facts (read 2026-12-04) gives one
  set of Fleet of the Future figures for both car types, "length over coupler faces - 70ft",
  and lists no separate E car length. Each plain end keeps the D car's rear coupler reach of
  0.19 m, so the body is 20.956 m between end walls.

LAYOUT
  Three double doors per side, the middle one at mid-car, the others one door pitch (5.42 m)
  either side; a pair of windows between doors and a wider pair outside them. Solved from
  commons_194890618, commons_154179477 and commons_80644044 together (fotf_layout.py,
  docs/car-differences.md).

ENDS
  The model's front is the car's Y end and its rear the X end. What the photos show and what is INVENTED is in fotf_fittings.py.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))  # Blender does not put the script's folder on the path

from fotf_door_leaves import build_door_leaves  # noqa: E402
from fotf_doors import OPEN_S, pose  # noqa: E402
from fotf_fittings import build_couplers, build_number_panels, build_plain_end, build_roof_fittings  # noqa: E402
from fotf_layout import (DOOR_PITCH_E, END_R, LENGTH_OVER_COUPLERS, PLAIN_END_REACH, SHELL, WINDOWS_TO_END_E,  # noqa: E402
                         window_frames)
from fotf_paint import livery_atlas, roof_texture  # noqa: E402
from fotf_parts import (OUT, WORK, Car, apply_modifiers, body_slot, boolean_cut, check_body, credit, end_rounding,  # noqa: E402
                        end_window_cutters, export_glb, extrude_section, flank_cutters, livery_uvs, log, render, roof_uvs, section_face,
                        setup_render, shade_smooth)
from fotf_saloon import add_saloon_materials, build_saloon, build_saloon_floor, interior_credits, render_interior_compare  # noqa: E402
from fotf_side import build_door_rails, build_fairing, build_windows  # noqa: E402
from fotf_side_detail import build_side_plates, side_detail_pictures  # noqa: E402
from fotf_underframe import build_running_gear  # noqa: E402

COLLECTION = "Train: Fleet of the Future E car"
END_WALL_FRONT, END_WALL_REAR = PLAIN_END_REACH, LENGTH_OVER_COUPLERS - PLAIN_END_REACH
BODY_LEN = END_WALL_REAR - END_WALL_FRONT
MID = LENGTH_OVER_COUPLERS / 2
DOOR_CENTRES = (MID - DOOR_PITCH_E, MID, MID + DOOR_PITCH_E)
FRAMES = window_frames(DOOR_CENTRES, WINDOWS_TO_END_E, plain_front=True)
SLOTS = ["livery", "roof_white", "underframe", "black_trim", "end_blue", "shell_inner"]  # shell_inner last for Solidify


def build_body(car: Car) -> None:
    """The shell: the shared cross-section from end wall to end wall, its vertical corners
    rounded at both ends, Solidified, with the windows and doors cut through."""
    bm = bmesh.new()
    rings = end_rounding(END_R)  # (distance in from the wall, side scale), full section first
    inward = rings[::-1]
    face = section_face(bm, END_WALL_FRONT, inward[0][1])
    for i, ((d, s), (_, p)) in enumerate(zip(inward[1:], inward[:-1])):
        face = extrude_section(bm, face, END_WALL_FRONT + d, s / p, keep=i == 0)  # the first face is the front wall
    face = extrude_section(bm, face, END_WALL_REAR - END_R)
    for (d, s), (_, p) in zip(rings[1:], rings[:-1]):
        face = extrude_section(bm, face, END_WALL_REAR - d, s / p)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    assert all(e.is_manifold for e in bm.edges), "the body is not a closed solid"
    for f in bm.faces:
        wall = abs(f.normal.y) > 0.9 and not END_WALL_FRONT + 0.01 < f.calc_center_median().y < END_WALL_REAR - 0.01
        f.material_index = SLOTS.index("end_blue") if wall else body_slot(SLOTS, f.normal)
    hull = car.add("body_shell", bm, SLOTS)
    solid = hull.modifiers.new("shell thickness", "SOLIDIFY")
    solid.thickness, solid.offset, solid.material_offset = SHELL, -1.0, len(SLOTS)
    apply_modifiers(hull)

    bm = bmesh.new()
    flank_cutters(bm, DOOR_CENTRES, FRAMES, SLOTS.index("black_trim"))
    for y_wall in (END_WALL_FRONT, END_WALL_REAR):  # the end doors' windows
        end_window_cutters(bm, y_wall, SLOTS.index("black_trim"))
    cutters = car.add("flank_cutters", bm, SLOTS)
    boolean_cut(hull, cutters)
    bpy.data.objects.remove(cutters, do_unlink=True)
    livery_uvs(hull.data, SLOTS.index("livery"), END_WALL_FRONT, BODY_LEN)
    roof_uvs(hull.data, SLOTS.index("roof_white"), END_WALL_FRONT, BODY_LEN)
    shade_smooth(hull.data, 40)


def build_e_car(origin: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> Car:
    along = [tuple(y - END_WALL_FRONT for y in DOOR_CENTRES), [(a - END_WALL_FRONT, b - END_WALL_FRONT) for a, b in FRAMES]]
    textures = {**livery_atlas(BODY_LEN, False, *along, WORK / "tex" / "livery_e.jpg"),
                "roof_white": roof_texture(WORK / "tex" / "roof.jpg"), **side_detail_pictures(WORK / "tex")}
    car = Car("fotf_e_car", COLLECTION, origin, textures, cab=False)
    build_body(car)
    span = (END_WALL_FRONT, BODY_LEN)
    build_windows(car, FRAMES)
    build_fairing(car, END_WALL_FRONT, END_WALL_REAR, (True, True), span, DOOR_CENTRES)
    add_saloon_materials(car)
    build_door_leaves(car, DOOR_CENTRES, FRAMES, span, END_WALL_REAR)
    build_door_rails(car, DOOR_CENTRES)
    build_side_plates(car, *along, span)
    build_saloon_floor(car, END_WALL_FRONT + 0.05, END_WALL_REAR - 0.05)
    build_saloon(car, END_WALL_FRONT + SHELL + 0.02, END_WALL_REAR - SHELL - 0.02, DOOR_CENTRES, FRAMES, (True, True),
                 "--no-bake" not in sys.argv)
    build_plain_end(car, END_WALL_FRONT, -1, "Y")
    build_plain_end(car, END_WALL_REAR, +1, "X")
    build_couplers(car, 0.0, LENGTH_OVER_COUPLERS)
    build_roof_fittings(car, (END_WALL_REAR - 0.52,))
    build_number_panels(car, False, END_WALL_FRONT, BODY_LEN, ((END_WALL_FRONT + 0.70, 1), (END_WALL_FRONT + BODY_LEN - 0.70, -1)))  # [PHOTO] commons_133850500
    trucks = build_running_gear(car, MID)
    check_body(car, trucks, 0.0)
    return car


def write_sources(stats: dict) -> None:
    doc = {
        "asset": "assets/train/fotf_e_car.glb",
        "built_by": "blender/build_fotf_e_car.py (the files it uses are listed in blender/build_fotf_car.py)",
        "axes": "glTF: +Y up, +Z forward, +X the car's left. Origin on the track centreline at top of rail at the "
                "FRONT COUPLER FACE; the car extends toward -Z to the rear coupler face at z = -21.336.",
        "root_children": ["exterior"],
        "length_over_couplers_m": LENGTH_OVER_COUPLERS,
        "body_between_end_walls_m": round(BODY_LEN, 3),
        "length_source": "https://www.bart.gov/about/history/facts (read 2026-12-04): 'length over coupler faces - 70ft', "
                         "one figure for the D and E cars; no separate E car length is published there",
        "coupling_with_d_car": "The D car's rear coupler face is at glTF z = -20.936 in the D car's frame "
                               "(21.336 m behind its front coupler face at +0.40). Put an E car's origin there.",
        "stats": stats,
        "car_numbers": "car_number_panels (cream digits, 4 quads: each flank, both ends) and roof_number_panel (black "
                       "digits) carry 4760 until the simulator draws each car's own; u to the viewer's right, v up, on the "
                       "flanks the X end's number in the lower half, the Y end's (the front) in the upper. E cars are numbered 4001 to 4819 (Wikipedia, Bay Area Rapid Transit rolling stock)",
        "saloon": "the node 'saloon' (child of exterior): the passenger interior, see blender/fotf_saloon.py. "
                  "saloon_body carries a baked lightmap (UV 2) as emission; seats, seat poles and straps are "
                  "EXT_mesh_gpu_instancing nodes",
        "door_animations": "door_open_left, door_close_left, door_open_right, door_close_right (3 s each, "
                           "an assumption); left and right are the car's own sides; see blender/fotf_doors.py",
        "interior_photos": interior_credits(),
        "textures_from_photos": [],
        "textures_drawn": ["livery_e.jpg: both flanks, with the logo plates", "roof.jpg: the roof sheet joints",
                           "car_number_e.png, roof_number_e.png: the car number"],
        "photos_used_as_shape_reference_only": [
            credit("fotf/commons_154179477_Delivered_BART_car_4502_at_Hayward_yard.jpg",
                   "E car door and window layout, logo plate size"),
            credit("fotf/commons_194890618_BART_car_4760_at_Civic_Center_station_June_2026.jpg",
                   "door and window layout, window frames, roof fairing, paint edges, the gap between cars"),
            credit("fotf/commons_187944673_BART_train_at_Lake_Merritt_January_2026.jpg", "the body's cross-section, the doors"),
            credit("fotf/commons_186689883_BART_train_at_Millbrae_from_overhead_January_202.jpg",
                   "roof sheets, roof number"),
        ],
    }
    (OUT / "fotf_e_car.sources.json").write_text(json.dumps(doc, indent=2) + "\n")
    log(f"wrote {OUT / 'fotf_e_car.sources.json'}")


def render_inside_and_doors(car: Car, cam: bpy.types.Object, shots_dir: Path) -> None:
    """The saloon beside the interior photos, then the left side from a platform with the left
    doors open, in daylight and in the dark (the windows should glow)."""
    sun = bpy.data.objects["sun"]
    energy, sun.data.energy = sun.data.energy, 0.0  # the photos are lit by the saloon's own lights
    render_interior_compare(cam, MID, shots_dir)
    sun.data.energy = energy
    pose(car.objects(), "door_open_left", OPEN_S)
    eye, target = Vector((7.5, MID - 4.0, 2.3)), Vector((0.0, MID, 1.8))
    cam.data.sensor_fit, cam.data.sensor_width = "HORIZONTAL", 36.0
    cam.data.lens = 18.0 / math.tan(math.radians(70) / 2)
    cam.matrix_world = Matrix.Translation(eye) @ (target - eye).to_track_quat("-Z", "Y").to_matrix().to_4x4()
    render(shots_dir / "e_car_doors_open.png")
    world = next(n for n in bpy.context.scene.world.node_tree.nodes if n.type == "BACKGROUND")
    strength, energy = world.inputs[1].default_value, sun.data.energy
    world.inputs[1].default_value, sun.data.energy = 0.01, 0.0  # a dark tunnel
    render(shots_dir / "e_car_doors_open_dark.png")
    world.inputs[1].default_value, sun.data.energy = strength, energy
    pose(car.objects(), None)


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    bpy.ops.wm.read_factory_settings(use_empty=True)
    car = build_e_car()
    write_sources(export_glb(car, OUT / "fotf_e_car.glb", ["exterior"], ("car_number_panels", "roof_number_panel"), 0.0))
    for img in bpy.data.images:  # keep the .blend small and pointing at the texture files
        if img.filepath:
            img.filepath = bpy.path.relpath(img.filepath, start=str(WORK))
    bpy.ops.wm.save_as_mainfile(filepath=str(WORK / "fotf_e_car.blend"), compress=True)
    log(f"saved {WORK / 'fotf_e_car.blend'}")
    if "--no-render" not in args:
        cam = setup_render()
        render_inside_and_doors(car, cam, WORK / "shots")


if __name__ == "__main__":
    main()
