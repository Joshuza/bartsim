"""Lets the legacy cars use the Fleet of the Future helpers (fotf_parts, fotf_paint, fotf_fittings, fotf_underframe).

Those files read the body's shape from fotf_layout. Importing this file first puts the legacy figures there, so a sheet
laid "on the car's side" lies on a legacy side. It must be imported before any other fotf_ file, and never in the same
Blender run as a Fleet of the Future build.

Materials are made as fotf_<name>, as the helpers expect, and renamed legacy_<name> by finish_materials() just before the
export, which is what the game looks for (data/legacy/CONTRACT.md).
"""
from __future__ import annotations

import sys

import bmesh
import bpy

import fotf_layout
import legacy_layout as L

assert "fotf_parts" not in sys.modules, "import legacy_parts before any other fotf_ file"

for name, value in {
    "SILL_Z": L.SILL_Z, "ROOF_Z": L.ROOF_Z, "ROOF_LINE": L.ROOF_LINE[:-1], "CANTRAIL_Z": L.SIDE_Z[-1], "LIV_Z": (0.47, 3.07),
    "SIDE_Z": L.SIDE_Z, "SIDE_IN": L.SIDE_IN, "half_width": L.half_width, "section_loop": L.section_loop, "roof_z": L.roof_z,
    "WINDOW_Z": (L.WINDOW_Z[0] + L.FRAME_LAP, L.WINDOW_Z[1] - L.FRAME_LAP), "WINDOW_R": L.WINDOW_R, "opening": L.opening,
    "END_DOOR_WINDOW": L.END_DOOR_WINDOW, "END_DOOR_WINDOW_R": 0.05,
}.items():
    setattr(fotf_layout, name, value)

import fotf_parts  # noqa: E402

fotf_parts.WORK = fotf_parts.ROOT / "data" / "train" / "legacy"  # its textures and scenes, apart from the other cars'
fotf_parts.MATERIALS.update({
    "livery": ((255, 255, 255), 0.25, 0.42),  # its picture is legacy_paint.livery: satin aluminium
    "livery_detail": ((255, 255, 255), 0.1, 0.45),  # its picture is legacy_paint.detail_picture: stripes, joints, plates, mark and signs on the side
    "nose_paint": ((255, 255, 255), 0.0, 0.74),  # white paint on glass fibre, kept clean; at 0.50 the low sun washed out the bs mark
    "paint_white": ((202, 202, 199), 0.0, 0.50),  # the nose's small parts, as white as the nose
    "lamp_box": ((134, 135, 137), 0.1, 0.6),  # painted steel: the C car's amber box, the top of the A car's bumper
    "glass_side": ((24, 23, 17), 0.0, 0.05),  # [SCAN] a brown-green tint
    "glass_door": ((24, 23, 17), 0.0, 0.05),
    "rubber": ((44, 44, 46), 0.0, 0.6),  # [PHOTO] doors/yt_kD9Wks3bZSM_0315: worn dark grey with a soft sheen, never black
    "cast_iron": ((122, 122, 128), 0.25, 0.6),
    "lamp_ring": ((82, 81, 80), 0.25, 0.7),  # [PHOTO] the C car 372: dark metal
    "lamp_ring_a": ((150, 149, 146), 0.25, 0.7),  # [PHOTO] cars 1212, 1223, 1229 and 1265: grey metal, 0.2 to 0.7 of the shell beside it
    "coupler_hood": ((40, 40, 42), 0.0, 0.7),
    "lens_off_red": ((44, 20, 20), 0.0, 0.2),  # [PHOTO] car 1212: an unlit red lens is a dark maroon
    "lens_off": ((186, 182, 170), 0.0, 0.22),  # [PHOTO] car 1208: an unlit sealed beam is pale frosted glass
    "roof_white": ((255, 255, 255), 0.1, 0.6),
    "end_metal": ((70, 71, 73), 0.1, 0.7),  # [PHOTO] yt_kD9Wks3bZSM_0235: the gap between two cars is nearly black
    "paddle": ((178, 178, 175), 0.0, 0.6),  # [PHOTO] the Millbrae C train, as they are when clean
    "anticlimber": ((42, 42, 44), 0.0, 0.75),
    "bellows": ((44, 44, 46), 0.0, 0.8),  # black rubber
    "windshield_frame": ((46, 46, 48), 0.0, 0.6),  # dark rubber
    "rain_rail": ((202, 202, 199), 0.0, 0.50),  # [SCAN] the rail round the cab's side window wears the nose's paint
    "door_inside": ((176, 174, 168), 0.1, 0.45),
    "doorway_rim": ((176, 174, 168), 0.1, 0.45),  # the same steel without its own glow: outside, it lined every shut door after dark
    "emit_headlight": ((255, 236, 200), 0.0, 0.2),  # sealed beam filament lamps: warm [PHOTO] commons_28132746
    "door_lamp_left": ((124, 84, 8), 0.0, 0.25),  # [PHOTO] unlit in the 1272 line scan: 144, 79, 2 on screen
    "door_lamp_right": ((124, 84, 8), 0.0, 0.25),  # [PHOTO] unlit in the 1272 line scan: 144, 79, 2 on screen
    "underframe": ((38, 38, 39), 0.2, 0.75),
})
fotf_parts.EMISSION["emit_headlight"] = 2.8  # its picture is legacy_paint.headlight; at 6 it was a flat white disc by day
fotf_parts.EMISSION["emit_taillight"] = 1.4  # still red on the screen; at 4 the lit lens was pink
fotf_parts.SELF_LIT["door_inside"] = 0.35
fotf_parts.ALPHA["glass_side"] = 0.74  # [PHOTO] commons_85416008: at night the lit saloon shows clearly
fotf_parts.ALPHA["glass_clear"] = 0.28  # [PHOTO] 65691481: the console shows through the windshield


def finish_materials() -> None:
    for mat in bpy.data.materials:
        if mat.name.startswith("fotf_"):
            mat.name = "legacy_" + mat.name[len("fotf_"):]


def dark_below_floor(mesh, slots: list[str], dark: str) -> None:
    """The shell's lining lights itself, for the saloon's sake. Under the floor no lamp reaches it, and through the slot below the
    A car's front beam the far wall showed as a white strip, brightest at night. Faces that run on up past the floor, as on
    the end walls, are cut there first."""
    lining, to = slots.index("shell_inner"), slots.index(dark)
    top = L.FLOOR_Z + 0.012
    bm = bmesh.new()
    bm.from_mesh(mesh)
    across = [f for f in bm.faces if f.material_index == lining and min(v.co.z for v in f.verts) < top < max(v.co.z for v in f.verts)]
    around = {e for f in across for e in f.edges} | {v for f in across for v in f.verts}
    bmesh.ops.bisect_plane(bm, geom=[*across, *around], dist=1e-5, plane_co=(0, 0, top), plane_no=(0, 0, 1))
    for f in bm.faces:
        if f.material_index == lining and f.calc_center_median().z < top:
            f.material_index = to
    bm.to_mesh(mesh)
    bm.free()
