"""Build one of BART's legacy cars and export it: A (a cab in a slanted nose), B (no cab) or C (a cab in a flat end).

  nice -n 10 /Applications/Blender.app/Contents/MacOS/Blender --background \
      --python blender/build_legacy_car.py -- --car a|b|c [--out data/legacy/trial] [--no-bake] [--stand-in] [--render]
  Without --out it writes assets/train/legacy_<a|b|c>_car.glb and .sources.json.
  --no-bake   skips baking the light inside; --stand-in uses an empty saloon and cab even if the real ones exist;
  --render    pictures into data/train/legacy/shots.

Where the code is
  legacy_layout.py      all measurements, with their sources
  legacy_parts.py       points the shared fotf_ helpers at those measurements; the materials
  legacy_paint.py       the livery, roof, nose and number pictures, all drawn
  legacy_body.py        the shell, windows, roof, numbers and plain ends
  legacy_livery.py      the stripes, joints, plates, mark and stickers on the side; legacy_shapes.py bars and smooth shading
  legacy_nose.py, legacy_c_nose.py   the A and C cars' fronts
  legacy_doors.py       the doors; legacy_underframe.py trucks and cases
  legacy_saloon.py      the passenger saloon; legacy_cab.py, legacy_c_cab.py the A and C cars' cabs
What the simulator reads from the file is in data/legacy/CONTRACT.md.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import NamedTuple

import bmesh
import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

import legacy_parts  # noqa: E402  (first: it points the fotf_ files at the legacy layout)
import legacy_layout as L  # noqa: E402
import legacy_paint as paint  # noqa: E402
from fotf_parts import OUT, WORK, Car, add_box, aim, export_glb, log, render, setup_render, world_bounds  # noqa: E402
import legacy_c_nose  # noqa: E402
from legacy_livery import build_side_details  # noqa: E402
from legacy_body import (build_door_lamps, build_numbers, build_plain_end, build_roof, build_shell, build_side_fittings, build_windows,  # noqa: E402
                         paint_shell)
from legacy_doors import build_doors  # noqa: E402
from legacy_nose import build_nose  # noqa: E402
from legacy_underframe import build_couplers, build_running_gear  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
NUMBERS = {"a": "1272", "b": "1853", "c": "315"}  # real cars, on the photos
STOWED_COUPLER_Y = 0.42  # the nose's drawbar folds away under the anticlimber in service (BARTCHIVES, Rohr's description)
# Triangles allowed outside the cab of an A or C car, over fotf_parts.TRI_BUDGET for a rounder nose. The game's train has
# two A cars, seven B cars and one C car (sim/src/trains.js), 749,000 in all, under the 800,000 that TRI_BUDGET allows ten cars.
CAB_CAR_TRI_BUDGET = 94_000
CABS = {"a": "legacy_cab", "c": "legacy_c_cab"}  # the modules with build_cab, EYE and sources
EYE_STAND_IN = (-0.72, 1.55, 2.20)  # the operator's eye when there is no cab module


class Spec(NamedTuple):
    body: tuple[float, float]  # the front of the nose or wall, and the rear wall (y)
    start: float  # where the aluminium side begins
    length: float  # over the couplers
    front: float  # the foremost part
    doors: tuple[float, ...]
    windows: tuple
    trucks: tuple[float, float]
    saloon_from: float
    cab: bool


SPECS = {
    "a": Spec(L.A_BODY, L.SEAM_Y, L.A_LENGTH, L.BUMPER_FRONT_Y, L.A_DOORS, L.A_WINDOWS, L.A_TRUCKS, L.CAB_WALL_A + 0.01, True),
    "b": Spec(L.B_BODY, L.B_BODY[0], L.B_LENGTH, 0.0, L.B_DOORS, L.B_WINDOWS, L.B_TRUCKS, L.B_BODY[0] + L.SHELL + 0.02, False),
    "c": Spec(L.C_BODY, L.C_SEAM_Y, L.C_LENGTH, legacy_c_nose.PIN_TIP_Y, L.C_DOORS, L.C_WINDOWS, L.C_TRUCKS, L.C_CAB_BACK + L.CAB_WALL, True),
}


def optional(module: str):
    """The saloon or a cab, or None while its file is not there or with --stand-in. A file that is there but broken stops the build."""
    if "--stand-in" in ARGS or not (Path(__file__).parent / f"{module}.py").exists():
        log(f"{module}: using a stand-in")
        return None
    return __import__(module)


def stand_in_saloon(car: Car, y0: float, y1: float) -> None:
    bm = bmesh.new()
    add_box(bm, (-1.35, y0, L.FLOOR_Z - 0.03), (1.35, y1, L.FLOOR_Z), 0)
    add_box(bm, (-1.2, y0, L.CEILING_Z), (1.2, y1, L.CEILING_Z + 0.02), 1)
    saloon = car.empty("saloon", car.exterior)
    car.add("saloon_floor", bm, ["saloon_floor", "shell_inner"], saloon)
    saloon["riders"] = [0.9, 1.43, -8.0, 0.0]


def stand_in_cab(car: Car, back: float) -> None:
    bm = bmesh.new()
    add_box(bm, (-1.3, 0.6, 1.5), (0.0, 1.1, 1.72), 0)
    add_box(bm, (-1.35, back, L.FLOOR_Z), (1.35, back + L.CAB_WALL, L.CEILING_Z), 1)
    car.add("cab_body", bm, ["black_trim", "shell_inner"], car.cab)


def build(kind: str) -> tuple[Car, tuple[float, ...]]:
    spec = SPECS[kind]
    y0, y1 = spec.body
    span = (0.0, y1) if kind == "c" else (y0, y1 - y0)  # where the livery picture starts, and its length
    textures = {"livery": paint.livery(span[1], kind), "livery_detail": paint.detail_picture(), "roof_white": paint.roof(span[1], kind)}
    if spec.cab:
        textures |= {"nose_paint": paint.nose_front() if kind == "a" else paint.c_front(), "emit_marker": paint.lamp_dots(kind), "emit_headlight": paint.headlight(), "lens_off": paint.headlight_off(),
                     "destination_sign": paint.sign()}
    if kind == "c":  # [PHOTO] Millbrae, 372: its moulding still has a gloss
        legacy_parts.fotf_parts.MATERIALS["nose_paint"] = ((255, 255, 255), 0.0, 0.42)
    car = Car(f"legacy_{kind}_car", f"Train: legacy {kind.upper()} car", (0.0, 0.0, 0.0), textures, spec.cab)
    saloon = optional("legacy_saloon")
    if saloon:
        saloon.add_saloon_materials(car)  # the door leaves wear one of its signs
    build_shell(car, spec.start + (0.004 if spec.cab else 0.0), y1, not spec.cab, spec.doors, spec.windows)
    paint_shell(car, *span)
    build_windows(car, spec.windows, 2 if kind == "c" else 0)
    build_doors(car, spec.doors, span)
    build_side_fittings(car, spec.doors, spec.start, y1, spec.cab)
    build_side_details(car, kind, spec.doors, spec.windows, spec.start, y1)
    build_door_lamps(car, y1)
    build_roof(car, spec.start, y1, kind == "a")
    build_numbers(car, NUMBERS[kind], kind, spec.start, y1)
    build_plain_end(car, y1, 1)
    if kind == "a":
        build_nose(car)
    elif kind == "c":
        legacy_c_nose.build_nose(car)
    else:
        build_plain_end(car, y0, -1)
    build_couplers(car, STOWED_COUPLER_Y if kind == "a" else 0.0, spec.length)
    objs = build_running_gear(car, spec.trucks, y1, kind)

    bake = "--no-bake" not in ARGS
    s0, s1 = spec.saloon_from, y1 - L.SHELL - 0.02
    if saloon:
        saloon.build_saloon(car, s0, s1, spec.doors, spec.windows, (not spec.cab, True), bake)
    else:
        stand_in_saloon(car, s0, s1)
    if spec.cab:
        cabin = optional(CABS[kind])
        cabin.build_cab(car, bake) if cabin else stand_in_cab(car, spec.saloon_from - L.CAB_WALL)
    check(car, objs, spec)
    return car, spec.doors


def check(car: Car, trucks: list[bpy.types.Object], spec: Spec) -> None:
    bpy.context.view_layer.update()
    lo, hi = world_bounds([o for o in car.objects() if o.parent is car.exterior], Vector())
    log(f"{car.root.name}: x {lo[0]:.3f}..{hi[0]:.3f}, y {lo[1]:.3f}..{hi[1]:.3f}, z {lo[2]:.3f}..{hi[2]:.3f}")
    assert abs(hi[1] - spec.length) < 0.1 and abs(lo[1] - spec.front) < 0.01, "the length is off"
    assert hi[0] < L.HW + 0.05 and -lo[0] < L.HW + 0.05, "something sticks out of the side"
    assert -0.03 < lo[2] < 0 and hi[2] < L.ROOF_Z + 0.19
    for truck, centre in zip(trucks, spec.trucks):  # the game takes a truck's centre from its bounds
        ys = [v.co.y for v in truck.data.vertices]
        assert abs((min(ys) + max(ys)) / 2 - centre) < 0.01, f"{truck.name} is not centred on its pivot"
    wheels = np.array([v.co for v in trucks[0].data.vertices])
    tread = wheels[np.abs(wheels[:, 2]) < 0.002]
    assert len(tread) and abs(np.abs(tread[:, 0]).min() * 2 - L.GAUGE) < 0.002, "the wheels are not on the rails"


def write_sources(kind: str, stats: dict, doors: tuple[float, ...]) -> None:
    spec = SPECS[kind]
    cabin = optional(CABS[kind]) if spec.cab else None
    doc = {
        "asset": f"assets/train/legacy_{kind}_car.glb",
        "built_by": "blender/build_legacy_car.py",
        "axes": "glTF: +Y up, +Z forward, +X the car's left. Origin on the track centreline at top of rail, under the "
                + ("nose tip." if kind == "a" else "front coupler face."),
        "length_over_couplers_m": spec.length,
        "nose_overhang_m": 0.0,
        "door_centres_m": [round(d, 3) for d in doors],
        "door_clear_width_m": round(L.DOOR_OPENING, 3),
        "door_lintel_over_floor_m": round(L.DOOR_HEAD_Z - L.FLOOR_Z, 3),
        "floor_m": round(L.FLOOR_Z, 3),
        "headlight_height_m": L.HEADLIGHT[1],
        "number_panel": {"digits": "white, sim/src/legacyDigits.js, in the current cars' layout: 4 digits and the end's letter",
                         "rows": "the Y end's (cab end's) row is the upper half of the picture, the X end's the lower half",
                         "default": NUMBERS[kind], "note": "the A car's nose panels show u 0 to 0.775, without the letter; nose_number_panel is the small one over the headlight"},
        "signs": {"destination_sign_panel": {"width_m": round(L.SIGN_PANEL[1] - L.SIGN_PANEL[0], 3), "height_m": round(L.SIGN_PANEL[3] - L.SIGN_PANEL[2], 3),
                                             "colour": "#dee24a" if kind == "c" else "#9fd84a", "default": "RICHMOND"}} if spec.cab else {},
        "stats": stats,
        "textures_from_photos": [],
        "measured_from": "blender/legacy_layout.py and data/legacy/REFERENCES.md: BART Book 86; the line scan of car 1272 by Daniel Lu, "
                         "CC BY-SA 4.0 (measured only); photos in docs/car-sources.csv (shape reference only)",
    }
    if spec.cab:
        x, y, z = cabin.EYE if cabin else EYE_STAND_IN
        doc["operator_eye_gltf"] = [x, z, -y]
    for module in (optional("legacy_saloon"), cabin):
        if module and hasattr(module, "sources"):
            doc |= module.sources(kind)
    (OUT / f"legacy_{kind}_car.sources.json").write_text(json.dumps(doc, indent=2) + "\n")


SHOTS = {  # eye, target, horizontal view in degrees (Blender frame); a: after commons_67073193, 28132746, 68330892 and the scan
    "a": {"front": ((-1.6, -19.0, 3.2), (0.1, 0.0, 1.75), 19), "platform": ((3.1, -2.6, 2.0), (0.6, 1.1, 1.75), 72),
          "above": ((14.0, -7.0, 8.5), (0.0, 7.0, 1.7), 52), "side": ((-60.0, 11.3, 1.6), (0.0, 11.3, 1.6), 21.5), "nose_side": ((-20.0, 0.9, 1.7), (0.0, 0.9, 1.7), 11)},
    "c": {"front": ((-3.4, -10.0, 2.6), (0.1, 0.3, 1.75), 32), "platform": ((3.1, -3.6, 2.0), (0.4, 0.6, 1.75), 66), "side": ((-60.0, 10.7, 1.6), (0.0, 10.7, 1.6), 21.5)},
    "b": {"side": ((-60.0, 10.7, 1.6), (0.0, 10.7, 1.6), 21.5), "end": ((-4.6, 25.5, 2.2), (-0.4, 21.0, 1.75), 45), "above": ((9.0, -4.0, 6.5), (0.0, 5.0, 1.9), 55)},
}


def render_shots(kind: str) -> None:
    cam = setup_render()
    for name in ("taillight_left", "taillight_right"):  # a train running forward
        if name in bpy.data.objects:
            bpy.data.objects[name].hide_render = True
    if "cab_interior" in bpy.data.objects:  # the game hides the full cab in outside views
        for part in bpy.data.objects["cab_interior"].children_recursive:
            part.hide_render = True
    for name, (eye, target, view) in SHOTS[kind].items():
        aim(cam, Vector(eye), Vector(target), view)
        render(WORK / "shots" / f"{kind}_{name}.png")


def main() -> None:
    kind = ARGS[ARGS.index("--car") + 1]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if SPECS[kind].cab:
        legacy_parts.fotf_parts.TRI_BUDGET = CAB_CAR_TRI_BUDGET
    car, doors = build(kind)
    legacy_parts.finish_materials()
    OUT.mkdir(parents=True, exist_ok=True)
    lights = ("headlight_left", "headlight_right", "taillight_left", "taillight_right", "marker_bar", "destination_sign_panel") if kind != "b" else ()
    kids = ["cab_interior", "exterior"] if SPECS[kind].cab else ["exterior"]
    stats = export_glb(car, OUT / f"legacy_{kind}_car.glb", kids, (*lights, "car_number_panels", *(["roof_number_panel"] if kind != "c" else [])), -STOWED_COUPLER_Y if kind == "a" else 0.0)
    write_sources(kind, stats, doors)
    if "--render" in ARGS:
        render_shots(kind)


if __name__ == "__main__":
    main()
