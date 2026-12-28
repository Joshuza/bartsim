"""24th St Mission station, as seen from the cab of an East Bay-bound train, built in Blender.

What it makes: the platform level from 20 m before the platform to 20 m past it (the trackway
with its pier wall and lit bays, the island platform and its ceiling, the bore stub and headwall
at the near end, and past the far end the box section and the start of the crossover where the
tunnel kit takes over), with its lighting baked in, exported as assets/sf/stations/24th_mission.glb
in chunks named station_24th_mission_s04801_s04830 (s0 and s1 in their extras), and registered in
assets/sf/models.d/station_24th_mission.json. The shared design is in blender/station_kit_mission.py,
the textures come from blender/mission_textures.py, the method is in docs/station-modelling.md.

How to run it (one Blender at a time, low priority):
  python3 blender/mission_textures.py 24th_mission          # textures and photo credits
  nice -n 10 /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_24th_mission.py -- all  # model, bake, export, film renders
  python3 blender/build_station_24th_mission.py sheet         # film beside render, shots/24th_mission_compare.jpg
  python3 pipeline/build_models_index.py
Stages: model, export, shots, save, sheet (or all); --no-bake skips the lighting bake, --gpu bakes on the GPU.

Where each number comes from (tags as in station_kit_mission.py):
  [FILM] the cab film, Tunnel Vision frames 33860 to 35205 (entry 33945, stop 34513, departure
  35205), measured on the 960 px proxy with blender/station_film.py and on 4K stills.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mission_climbs as MC  # noqa: E402
import station_film as F  # noqa: E402
import station_kit as K  # noqa: E402
import station_kit_mission as MS  # noqa: E402

try:
    import bpy  # noqa: F401
except ImportError:  # the sheet and the timing run in system Python
    bpy = None

TK = MS.TK
CROSSOVER = 5044.8  # [FILM] sections.json: the box opens to the other track on the left from here
CHAMFER = 0.45  # [FILM] the box's upper corners are chamfered (frame 34800)
WALL_S = (5036.5, CROSSOVER)  # the box walls carry the stopped train's view of them
# the box walls with a picture of their own (proc_24th_mission.py): side -> (l, s range, u range)
END_WALLS = {"left": (TK["BOX_LEFT"] - 0.01, WALL_S, (TK["WALK_TOP"], TK["BOX_TOP"] - CHAMFER)),
             "right": (TK["BOX_RIGHT"] + 0.01, (5040.0, CROSSOVER), (MS.FLOOR, TK["BOX_TOP"] - CHAMFER))}  # nearer is out of frame

LAYOUT = MS.Layout(
    key="24th_mission", title="Station: 24th St Mission", name="24th St Mission", centerline_name="24th Street",
    words="24 STREET MISSION",
    cam=F.FilmCamera(),  # the tactile strip gave no clean vanishing point; the values found by hand
    film_first=33860, film_stop=34513, film_dwell=34800,
    # [FILM] the 20 door tiles, read off a floor mosaic in the alignment's timing; after retiming
    # they are 35 ft apart and the last is 5.0 m short of the stopped camera
    door_marks=(4828.05, 4838.85, 4849.18, 4860.31, 4871.41, 4882.04, 4892.98, 4903.90, 4914.61, 4925.74,
                4937.51, 4948.82, 4958.74, 4969.62, 4980.32, 4990.75, 5001.46, 5011.94, 5021.39, 5030.61),
    s_stop=5035.02,  # the alignment pins the stopped camera to the platform end (centerline.json)
    portal_in=4818.6,  # [FILM] the ring lining ends at 4817 to 4818.5, the station wall starts at 4819.7
    plat=(4822.4, 5036.1),  # [FILM] ends of the yellow strip (floor mosaic, retimed)
    # [FILM] bay openings every 17.5 ft from 4824.09 (fit to 54 bay edges, sd 0.25 m); light of each
    # bay from the wall mosaic: w warm, c cool, - unlit
    bays=(4824.09, "wwwwwwwwwcwwwwwwwwwwwccwwwwwcw-wwwwwwwww"),
    # [FILM] the south end of the first tiled wall and the stainless room on the floor mosaic; the white room at the far
    # end is in the 4K frame 34420. The rest is the same at both stations (blender/mission_climbs.py)
    climbs=MC.Layout(origin=4834.9, room=(5022.0, 5035.9, 2.8), steel_room=(4848.2, 4851.8, 2.4), steel_corner=True),
    shot_frames=(33925, 33960, 34000, 34060, 34120, 34200, 34280, 34340, 34420, 34800),
    chunks=(4801.87, 4830.0, 4860.0, 4890.0, 4920.0, 4950.0, 4980.0, 5010.0, 5035.0, 5055.02),
    # procedural: surfaces from procedural_textures.py
    # [CABCAM] lamp powers from the procedural surfaces' calibration (proc_24th_mission.GAIN, stop frame
    # 2Kqd at 143.5 s, cab at s 5010, fov 72): the floor, tactile strip and platform ceiling all wanted
    # about 0.40 of their brightness, and the tile bays 0.08, so the fixtures and the bay tubes take it;
    # a second pass still found the bays too bright at the gain floor (0.3), so their tubes went to 40 W.
    # Alternate lamp and gain passes then fought each other, so each lamp group was baked alone and the
    # group powers fitted together with the gains (least squares in scene light, pipeline/grade_model.py):
    # fixtures x0.85, bay tubes x1.22, track lamps x1.43, predicted mean error 8.9. Then the flat ceiling over
    # the track got its own material (cream, beside the grey vault), the lamps over the track went (the Cab
    # Cam shows none) and the fit ran twice more on fresh group bakes, the second after the trapeze lamps'
    # own glow had left the bake: fixtures 72 W, bay tubes 72 W, the spill lamp under the edge beam 146 W,
    # with the bay tile's and trackbed's albedos moved off the gain limits (proc_24th_mission). Predicted 4.8.
    # 2048 px lightmaps per 30 m chunk instead of 512, so shadows and
    # pools of light under the fittings survive; more samples and less blur to match. The tubes'
    # emissive goes from 2 to 4, the bloom's input cap (sim/src/config.js POST.bloom.maxInput), so the
    # fittings glow as in the Cab Cam stop frame; the tubes are out of the bake, so the light is unchanged.
    # At 2048 px the fixture-lit floor, strip and ceiling came out a third too bright in scene light and the
    # vault a sixth too dark, so the fixtures went from 72 to 41 W and the spill lamp from 146 to 208 W
    # (fitted with the group shares of the bakes of each lamp group; the per-surface rest is in proc_24th_mission.GAIN).
    # Fitted again in scene light against f0330 (24th) and f0354 (16th) of the 2025 Cab Cam, after the spill
    # lamp moved over the track: the spill 208 to 75 W, the bays 72 to 11 W, the fixtures 41 to 57 W
    extras={"procedural": True, "fixture_lamp_w": 57.0, "bay_lamp_w": 11.0,
            "edge_lamp_w": 75.0, "lightmap_size": 2048, "lightmap_samples": 64, "lightmap_blur": 2, "tube_emit": 4.0,
            "wall_signs": (4836.4, 4879.1), "posters_before": 4970.0},  # [CABCAM] 478.5 s and 143.6 s
)


def far_end(st: K.Station, M) -> None:
    """Past the platform: the steps down to the walkway, a box section with chamfered corners,
    two steel conduit frames and the fittings the stopped train sees (FILM, frame 34800), then
    the start of the crossover, ending on the tunnel kit's 'wide' section [KIT]."""
    L, s_end = LAYOUT, MS.gap(LAYOUT)[1]
    p1 = L.plat[1]
    walk, edge = TK["WALK_TOP"], TK["WALK_EDGE"]
    left, right, top = TK["BOX_LEFT"], TK["BOX_RIGHT"], TK["BOX_TOP"]
    a = WALL_S[0]
    MS.end_wall(st, M, L, a, s_end)
    # [FILM] the platform drops to the walkway by four steps beside the gate
    rise = (MS.PLAT - walk) / 4
    for k in range(4):
        K.box(st, f"steps_{k}", (p1, p1 + 0.3 * (4 - k)), (MS.EDGE, left), (walk + rise * k, walk + rise * (k + 1)), M.concrete, (3.0, 3.0))
    MS.gate(st, M, p1, -1)
    chamfer = CHAMFER
    box = [(edge, MS.FLOOR), (edge, walk), (left, walk), (left, top - chamfer), (left - chamfer, top), (right + chamfer, top), (right, top - chamfer), (right, MS.FLOOR)]
    K.sweep(st, "box", box, a, CROSSOVER, M.concrete, (0.5, 2.0), tile=(3.0, 3.0))
    for side, (l, (s0, s1), (u0, u1)) in END_WALLS.items():  # [FILM] the stopped train's view, stains and all
        K.sweep(st, f"box_wall_{side}", [(l, u0), (l, u1)], s0, s1, getattr(M, f"end_{side}"), (0.5, 2.0), tile=(s1 - s0, u1 - u0), s_origin=s0)
    pier = TK["PIER_RIGHT"]
    K.sweep(st, "crossover_walk", [(edge, MS.FLOOR), (edge, walk), (pier, walk)], CROSSOVER, s_end, M.concrete, (0.5, 2.0), tile=(3.0, 3.0))
    K.sweep(st, "crossover_walk_back", [(pier, walk), (pier, MS.FLOOR)], CROSSOVER, s_end, M.concrete, (MS.CENTRE, 2.0), tile=(3.0, 3.0))  # faces the other track
    wide = [(pier, MS.FLOOR), (TK["WIDE_LEFT"], MS.FLOOR), (TK["WIDE_LEFT"], top), (right, top), (right, MS.FLOOR)]
    K.sweep(st, "crossover", wide, CROSSOVER, s_end, M.concrete, (0.5, 2.0), tile=(3.0, 3.0))
    # the wall that ends the two boxes, where the space between the tracks opens; only its top was here, and the rest
    # looked out of the model (n 5060, December 2026)
    K.box(st, "crossover_wall", (CROSSOVER - 0.3, CROSSOVER), (left, TK["WIDE_LEFT"]), (MS.FLOOR, top), M.concrete, (3.0, 3.0))
    for name, l, foot in (("left", left, left - chamfer), ("right", right, right + chamfer)):  # the corners over the box's chamfers
        K.prism(st, f"crossover_corner_{name}", [(l, top - chamfer), (l, top), (foot, top)], (CROSSOVER - 0.05, CROSSOVER), M.concrete, drop_top=False, tile=(3.0, 3.0))
    # [FILM] one column between the tracks in the opening (frame 34800); its size is a [GUESS]
    K.box(st, "crossover_column", (CROSSOVER + 3.0, CROSSOVER + 3.8), (TK["PIER_RIGHT"], TK["PIER_LEFT"]), (MS.FLOOR, top), M.paint, (3.0, 3.0))
    # [FILM] two portal frames of bundled steel conduit, rounded at the corners
    for s in (5040.6, 5046.0):
        for j in range(4):
            x, r, inset = st.x(s + 0.13 * j), 0.35, 0.18 + 0.02 * j
            lu, ru, cu = left - inset, right + inset, top - 0.55 - 0.02 * j
            pts = [(x, lu, 1.6), (x, lu, cu - r)] + [(x, lu - r + r * math.cos(t), cu - r + r * math.sin(t)) for t in (0.5, 1.0)] + \
                  [(x, lu - r, cu), (x, ru + r, cu)] + [(x, ru + r - r * math.cos(t), cu - r + r * math.sin(t)) for t in (1.0, 0.5)] + \
                  [(x, ru, cu - r), (x, ru, 0.3)]
            K.pipe(st, f"conduit_frame_{s:.0f}_{j}", pts, 0.04, M.steel)
    for j, l in enumerate((-0.8, -0.65, -0.5, 0.2, 0.35)):  # [FILM] conduit bundles along the box ceiling
        K.pipe(st, f"box_conduit_{j}", [(st.x(a), l, top - 0.25), (st.x(s_end), l, top - 0.25)], 0.04, M.steel)
    cabinet = K.material("fire_hose_cabinet", (0.26, 0.15, 0.09), 0.4)  # [FILM] a red-brown cabinet with a glass front
    K.box(st, "fire_hose_cabinet", (p1 + 0.6, p1 + 1.8), (left - 0.30, left), (1.8, 3.4), cabinet)
    glass = K.material("fire_hose_glass", (0.05, 0.055, 0.06), 0.15)
    hose = K.material("fire_hose_reel", (0.50, 0.46, 0.38), 0.9)
    K.box(st, "fire_hose_glass", (p1 + 0.72, p1 + 1.68), (left - 0.31, left - 0.30), (1.95, 3.28), glass, crisp=True, drop="y+")
    K.box(st, "fire_hose_reel", (p1 + 0.95, p1 + 1.45), (left - 0.32, left - 0.31), (2.35, 3.10), hose, crisp=True, drop="y+")  # [ASSUMED] the folded hose seen through it
    K.box(st, "box_lamp", (5038.8, 5040.0), (left - 0.12, left), (3.75, 3.85), M.cool_lamp, crisp=True)  # [FILM]
    # the box lamps stay on in every lamp-group bake (station_kit_mission.bake_lights): they are the baseline
    K.bake_lamp(st, "L_box", "POINT", (st.x(5039.4), left - 0.4, 3.6), 70.0, (0.85, 1.0, 0.8), shadow_soft_size=0.3)
    K.bake_lamp(st, "L_box_far", "POINT", (st.x(5050.0), left - 0.4, 3.6), 50.0, (0.85, 1.0, 0.8), shadow_soft_size=0.3)


if __name__ == "__main__":
    MS.run(LAYOUT, far_end, ("track_s04750", "track_s05000", "tunnel_s04750", "tunnel_s05000"), sys.argv)
