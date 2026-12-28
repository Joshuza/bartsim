"""Reusable pieces for modelling BART stations in Blender and exporting them to the simulator.

Imported by blender/build_station_<name>.py; needs Blender (bpy). The measuring and
texture-cutting tools that run without Blender are in blender/station_film.py.

The scripts write `import station_kit as K` and find everything there. The code itself is in three files,
named here in the order a station is built:

station_modelling.py
  Station      the station's collection and root empty, and the track's height under it.
  material, sweep, box, cylinder, prism, lathe, text, picture, pipe, array, mirrored
               the modelling vocabulary: a cross-section swept along the track, boxes, signs.
  bore_profile, bore_stub, headwall
               the first metres of tunnel beyond the platform, and the wall it comes out of.
station_baking.py
  realize, follow_track, split_chunks
               turn modifiers into plain meshes, lay them on the track's slope, cut by arclength.
  lightmap_uv, bake_lighting, lit_materials, show_colour_under_light
               bake the station's lights in Cycles into one lightmap per chunk (UV channel 2).
  export_glb   write the chunks to one .glb in the simulator's frame.
  bake_lamp, bake_chunks
               the lamps that light the bake, and all the steps above in one call.
station_pictures.py
  cab_camera, scene_kept, render_still, side_by_side
               render the film's camera and put it beside the film for comparison.
  reference_track, film_shots, save_blend
               the track and tunnel round the station, a set of film comparisons, and the station as a .blend.

Station frame used everywhere: s = arclength along the track in metres (centerline.json),
l = metres left of the track centre, u = metres above top of rail. Inside Blender a station
lives under one root empty at (S0, 0, 0) pointing along the track, so local x = s - S0,
y = l, z = u.
"""
from __future__ import annotations

from station_baking import (  # noqa: F401
    END_SLACK_M, LIGHT_RANGE, MERGE_COLOUR, MERGE_STEP, bake_chunks, bake_lamp, bake_lighting, bake_pass,
    compose_lightmap, drop_unused_slots, export_glb, follow_plan, follow_track, join, lightmap_uv,
    lit_materials, merge_plain_materials, merge_self_check, mesh_digest, plain_key, plan_offset, read_exr,
    realize, show_colour_under_light, split_chunks, station_objects, uv_coverage,
)
from station_film import FilmCamera, log  # noqa: F401
from station_ground import check_built, check_under_ground  # noqa: F401  (underground stations stay under the street)
from station_modelling import (  # noqa: F401
    FT, IN, LU, PIECE_M, PREFIX, ROOT, arch_circle, arch_height, array, bevelled, bore_profile, bore_stub, box,
    cross_prism, cylinder, extend_line, face_toward, headwall, image, lathe, long_box, material, mesh_object,
    mirrored, picture, pipe, principled, prism, reset_datablocks, segmental_arch, smooth_bore_stub, Station,
    station_gap, sweep, text, tunnel_kit, uv_box,
)
from station_pictures import (  # noqa: F401
    cab_at, cab_camera, film_shots, reference_track, render_still, save_blend, scene_kept, side_by_side,
)
