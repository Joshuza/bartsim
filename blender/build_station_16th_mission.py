"""16th St Mission station, as seen from the cab of an East Bay-bound train, built in Blender.

What it makes: the platform level from 20 m before the platform to 20 m past it (the trackway
with its pier wall and lit bays, the island platform and its ceiling, the bore stub and headwall
at the near end, and past the far end a short box, a headwall with a collared bore mouth and the
bore up to where the tunnel kit takes over), with its lighting baked in, exported as
assets/sf/stations/16th_mission.glb in chunks named station_16th_mission_s06225_s06255 (s0 and s1
in their extras), and registered in assets/sf/models.d/station_16th_mission.json. The shared design
is in blender/station_kit_mission.py, the textures come from blender/mission_textures.py, the
method is in docs/station-modelling.md.

How to run it (one Blender at a time, low priority):
  python3 blender/mission_textures.py 16th_mission          # textures and photo credits
  nice -n 10 /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_16th_mission.py -- all  # model, bake, export, film renders
  python3 blender/build_station_16th_mission.py sheet         # film beside render, shots/16th_mission_compare.jpg
  python3 pipeline/build_models_index.py
Stages: model, export, shots, save, sheet (or all); --no-bake skips the lighting bake, --gpu bakes on the GPU.

Where each number comes from (tags as in station_kit_mission.py):
  [FILM] the cab film, Tunnel Vision frames 36800 to 38046 (entry 36870, stop 37436, departure
  38046), measured on the 960 px proxy with blender/station_film.py and on 4K stills. The film
  has a hidden cut 4 s after the departure (frame 38152), so nothing past the stop is placed from
  frames after it.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mission_climbs as MC  # noqa: E402
import station_film as F  # noqa: E402
import station_kit as K  # noqa: E402
import station_kit_mission as MS  # noqa: E402

TK = MS.TK
HEADWALL = 6464.5  # [FILM] the bore mouth fills 740 px of the 4K dwell frame (37700): 7.4 m ahead of the stopped camera
COLLAR = 0.45  # [PHOTO] the concrete ring round the bore mouth (Tunnel north of 16th Street Mission station, 2021)
WALL_S = (6458.8, HEADWALL - 0.2)
# Box walls with a picture of their own (proc_24th_mission.py): side -> (l, s range, u range). None here:
# the 2023 film's 660 px crop of the left wall smeared olive from the outside view a metre away,
# and the 2025 Cab Cam (155.3 s) shows plain grey concrete there, so the box's own concrete shows.
END_WALLS = {}

LAYOUT = MS.Layout(
    key="16th_mission", title="Station: 16th St Mission", name="16th St Mission", centerline_name="16th Street",
    words="16 STREET MISSION",
    cam=F.FilmCamera(),  # the tactile strip gave no clean vanishing point; the values found by hand
    film_first=36800, film_stop=37436, film_dwell=37700,
    # [FILM] the 20 door tiles in the alignment's timing (floor mosaic); the alignment runs 1 % long here
    door_marks=(6250.77, 6261.50, 6271.99, 6282.65, 6293.65, 6305.06, 6316.11, 6326.91, 6338.20, 6349.64,
                6361.21, 6371.91, 6382.38, 6393.15, 6403.45, 6412.52, 6423.01, 6432.94, 6444.70, 6455.54),
    s_stop=6457.15,  # the alignment pins the stopped camera to the platform end (centerline.json)
    portal_in=6242.0,  # [FILM] the ring lining ends at 6241 to 6243 (wall mosaic)
    plat=(6247.9, 6458.3),  # [FILM] start of the yellow strip (floor mosaic); the end gate stands 1.1 m
    # past the stopped camera, as in the dwell frame (the mosaic says 6459.7, where the timing is weakest)
    # [FILM] bay openings every 17.5 ft from 6249.14 (fit to 65 bay edges); w warm, c cool, - unlit;
    # [CABCAM] f0354: the one beside the north stop is dark
    bays=(6249.14, "wwcccwwwwwwwcwwwcwwwcwcccwwcwwwc-wwwwcw"),
    # [FILM] the south end of the first tiled wall on the floor mosaic; the white room at the far end is in the 4K
    # frame 37280. All that stands between them is the same at both stations (blender/mission_climbs.py)
    climbs=MC.Layout(origin=6259.6, room=(6456.0, 6458.2, 2.5), olive_lift=True, strips=True),
    shot_frames=(36850, 36880, 36920, 36980, 37040, 37120, 37200, 37280, 37320, 37700),
    chunks=(6225.23, 6255.0, 6285.0, 6315.0, 6345.0, 6375.0, 6405.0, 6435.0, 6460.0, 6477.15),
    # the station lighting standard: 2048 px lightmaps, the fittings at emissive 4.
    # Surfaces and lamp powers are 24th St's (proc_16th_mission): the photo crops made the vault orange-brown
    # where the Cab Cam (2Kqd 155.3 s) shows grey concrete
    # Fitted again in scene light against f0330 (24th) and f0354 (16th) of the 2025 Cab Cam, after the spill
    # lamp moved over the track: the spill 208 to 75 W, the bays 72 to 14 W, the fixtures 41 to 42 W
    # Then the bays 14 to 30 W: at 14 the foot of a bay matched the southbound frame (110 of 255) while its head, 250 there,
    # and the piers' sides stayed grey
    extras={"procedural": True, "ceiling_pipes": True, "fixture_lamp_w": 42.0, "bay_lamp_w": 30.0, "edge_lamp_w": 75.0,
            "wall_signs": (6261.5, 6304.2), "posters_before": 6392.0,  # [CABCAM] 466.6 s and 155.3 s
            "lightmap_size": 2048, "lightmap_samples": 64, "lightmap_blur": 2, "tube_emit": 4.0},
)


def far_end(st: K.Station, M) -> None:
    """Past the platform: steps down to the walkway, a few metres of box [KIT section, FILM walls],
    the headwall with its collared bore mouth, and the bore up to the tunnel kit."""
    L = LAYOUT
    p1 = L.plat[1]
    walk, edge = TK["WALK_TOP"], TK["WALK_EDGE"]
    left, right, top = TK["BOX_LEFT"], TK["BOX_RIGHT"], TK["BOX_TOP"]
    a = WALL_S[0]
    MS.end_wall(st, M, L, a, HEADWALL)
    rise = (MS.PLAT - walk) / 4  # [FILM] four steps down to the walkway, beside the gate
    for k in range(4):
        K.box(st, f"steps_{k}", (p1, p1 + 0.3 * (4 - k)), (MS.EDGE, left), (walk + rise * k, walk + rise * (k + 1)), M.concrete, (3.0, 3.0))
    MS.gate(st, M, p1, -1)
    box = [(edge, MS.FLOOR), (edge, walk), (left, walk), (left, top), (right, top), (right, MS.FLOOR)]
    K.sweep(st, "box", box, a, HEADWALL, M.concrete, (0.5, 2.0), tile=(3.0, 3.0))
    for side, (l, (s0, s1), (u0, u1)) in END_WALLS.items():  # [FILM] the stopped train's view, graffiti and all
        K.sweep(st, f"box_wall_{side}", [(l, u0), (l, u1)], s0, s1, getattr(M, f"end_{side}"), (0.5, 2.0), tile=(s1 - s0, u1 - u0), s_origin=s0)
    K.mirrored(st, K.headwall(st, TK, "headwall_out", HEADWALL, (right - 0.6, MS.CENTRE), (MS.FLOOR, MS.CEIL_TRACK + 0.4), M.concrete,
               radius=TK["BORE_R"] + TK["FLANGE"] + COLLAR))
    collar = K.bore_profile(TK, TK["BORE_R"] + TK["FLANGE"] + COLLAR, MS.FLOOR)
    K.sweep(st, "bore_collar", collar, HEADWALL - 0.2, HEADWALL + 0.6, M.concrete, (TK["BORE_LEFT"], TK["BORE_UP"]), tile=(3.0, 3.0))
    # The tunnel kit's bore starts at the collar's end (6465.1), so no stub and no stub lamp past it
    K.box(st, "box_lamp", (p1 + 1.5, p1 + 2.7), (left - 0.12, left), (2.3, 2.42), M.cool_lamp, crisp=True)  # [PHOTO] the lamp on the left wall
    K.bake_lamp(st, "L_box", "POINT", (st.x(p1 + 2.1), left - 0.4, 2.3), 60.0, (0.85, 1.0, 0.8), shadow_soft_size=0.3)


if __name__ == "__main__":
    MS.run(LAYOUT, far_end, ("track_s06000", "track_s06250", "tunnel_s06000", "tunnel_s06250"), sys.argv)
