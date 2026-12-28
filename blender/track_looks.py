"""The track's materials: their colours and pictures, in the tunnels and in the open, with their sources.

Plain Python, for blender/build_track.py; the source tags in brackets are explained there.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# In the open the track weathers: the film (frames 28580 and 28686, s 1010 and 1100) shows rust-brown
# ballast, rust-stained concrete ties and rails rusted all over except a dull band on the head. The
# ballast and tie textures are photos recoloured to the film by pipeline/open_air_textures.py.
OPEN_TEX = ROOT / "data" / "above_ground" / "tex"
TEX_TILE_M = 1.0  # both textures cover 1 m square (open_air.json)
# The subway slab's dirty concrete, drawn by blender/proc_track.py (python3
# blender/procedural_textures.py track): 2 m square. It is not baked, so it glows a little to read
# in the cab view where only the headlight reaches it, and its albedo is low so the outside view's
# brighter fill light does not wash it near white. The baked lining beside it has an
# albedo of 0.11 to 0.18, so the slab matches it at a similar albedo with the rest as glow. Fitted at
# s 4700 so the bed reads like the walkway in both views (proc_track.py has the table).
TRACK_TEX = ROOT / "data" / "tunnel_kit" / "tex" / "track"
TILE_M = {"concrete": 4.0, "concrete_berkeley": 4.0}  # texture repeat per material where it is not TEX_TILE_M
SUBWAY_GLOW = {"concrete": 0.66, "fiberglass": 0.66, "fiberglass_skirt": 0.66,  # emission strength on the texture's colour, fitted with proc_track.ALBEDO
               "concrete_berkeley": 0.66, "fastener": 1.0,
               # The rail head is bare metal, so it shows only what it mirrors, and underground the track is given nothing to
               # mirror: it read black. [CABCAM] at Ashby and Downtown Berkeley a dull head is 0.9 to 1.2 times as
               # bright as the bed beside it and one with a lamp in it 1.5 to 2.0 times; this glow gives about 1.2 in Berkeley.
               "steel_running": 0.22}
# The rail web and contact rail read near black underground (62, 48, 33) where the film shows a dull grey brown, (90, 82, 77)
# at Civic Center and (96, 92, 71) at Montgomery. A glow of the base colour turned them warm, so it is a cooler colour of its
# own, at strength 1: (92, 84, 75) and (91, 83, 75) in the cab view.
SUBWAY_GLOW_COLOUR = {"steel_rust": (0.075, 0.079, 0.087)}
# The Berkeley subway has a cleaner floor than San Francisco's: smooth pale grey concrete, with rail plates
# in the same dusty colour and only the clips standing out beside the rail. [CABCAM] yYVpPqd66FA
# 357 to 396 s shows it in all three stations and in every bore between the two mouths.
BERKELEY_S = (27474.0, 32401.0)  # the Red Line's arclength from mouth to mouth (centerline_red.json segments)
BERKELEY_LOOK = {"concrete": "concrete_berkeley"}
# The contact rail's insulators and posts face the headlight square on, like the clips, and the cover board's colour turned
# cream on them; in the film they are hardly seen. So underground they are as dark as the clips.
SUBWAY_LOOK = {"support": "fastener"}
MATERIALS = {  # name: (base colour, metallic, roughness, texture or None)
    # wheel-polished rail head underground: the film shows it in nearly the bed's own warm grey (a neutral grey read blue there)
    "steel_running": ((0.655, 0.612, 0.515), 1.0, 0.28, None),
    "steel_rust": ((0.195, 0.175, 0.15), 0.6, 0.75, None),  # rail web and base, contact rail: a dull grey brown [CABCAM] Ashby
    "concrete": ((1.0, 1.0, 1.0), 0.0, 0.90, TRACK_TEX / "trackbed.jpg"),  # slab and plinths in the subway
    "ballast": ((1.0, 1.0, 1.0), 0.0, 1.00, OPEN_TEX / "ballast.jpg"),
    # cover board, brackets, insulators. In the subway the board is grimed to the trackbed's level
    # (proc_track.ALBEDO) and glows like it, or the outside view's fill shows a clean cream strip
    # beside the dirty bed; in the open it keeps the plain fibreglass tan.
    "fiberglass": ((0.11, 0.10, 0.08), 0.0, 0.65, None),
    "fiberglass_skirt": ((0.11, 0.10, 0.08), 0.0, 0.65, None),  # the board's side, which faces the field
    "support": ((0.0, 0.0, 0.0), 0.0, 1.0, None),  # never shown: SUBWAY_LOOK or OPEN_AIR_LOOK replaces it on every face
    "ties": ((1.0, 1.0, 1.0), 0.0, 0.92, OPEN_TEX / "ties.jpg"),
    "steel_running_open": ((0.36, 0.27, 0.21), 0.5, 0.55, None),  # weathered head in the open, read from the film
    # rusted web, base and contact rail in the open. [CABCAM] West Oakland 236.9 s: a muted rust brown,
    # median (97, 67, 48); (0.20, 0.08, 0.035) from the film rendered a saturated orange (95, 43, 17).
    # (0.20, 0.12, 0.08) still read (168, 115, 78) on the web there against the film's (107, 81, 70) and a daylight photo's
    # (125, 98, 73) of the rail at San Bruno; this reads (117, 95, 74)
    "steel_rust_open": ((0.12, 0.088, 0.062), 0.0, 0.85, None),
    # [CABCAM] direct fixation slab in the open air: the 2025 Cab Cam stopped at West Oakland
    # (data/cabcam/frames/stops/east_west_oakland_236.9s.jpg) shows a rust-stained brown-grey deck,
    # median sRGB (93, 79, 60) between the rails. The subway's concrete rendered it (200, 201, 195)
    # under the sky light. That frame is in the canopy's shade: between stations, in the sun,
    # the same deck is rust brown, median (132, 107, 91) at s 26500, 36000, 37000 and 20500 where
    # (0.123, 0.100, 0.064) rendered (112, 103, 87), so it is scaled by the ratio in linear light.
    "concrete_open": ((0.176, 0.108, 0.070), 0.0, 0.95, None),
    # fasteners in the subway: dusty dark clips [CABCAM]. Their front faces meet the headlight square on while the floor only
    # gets it at a low angle, so the rail's rust rendered them bright orange: dark, and read by their glow.
    # West Oakland 236.9 s shows black clips on pale plates in the open, which read dark grey together.
    "fastener": ((0.022, 0.021, 0.019), 0.0, 0.95, None),
    "fastener_open": ((0.09, 0.065, 0.05), 0.0, 0.8, None),  # clips and plate, rusted like the rail's foot [CABCAM] s 36000
    "concrete_berkeley": ((1.0, 1.0, 1.0), 0.0, 0.90, TRACK_TEX / "trackbed_berkeley.jpg"),
    "fiberglass_open": ((0.57, 0.54, 0.44), 0.0, 0.65, None),  # [CABCAM] (215, 210, 197) in the sun, s 26500 to 37000
    # The board's side in the open: grimed by the spray off the wheels and chalked where its gel coat has worn (TRB Transit
    # IDEA report 59, onlinepubs.trb.org/onlinepubs/IDEA/FinalReports/Transit/Transit59.pdf: a BART board's "deteriorated
    # gel coat", 2006). [CABCAM] s 1000 (film frame): a grey side under a pale top.
    # One colour for the whole board read as a flat white bar. ASSUMED share: about half the top's.
    "fiberglass_skirt_open": ((0.30, 0.285, 0.24), 0.0, 0.8, None),
}
# The concrete floor between the plinths (track_open_air.floor_sections), added last so the others keep their indices. Outside
# GREY_FLOOR_SPANS it takes concrete_open: the films read (163, 154, 141) at San Bruno and (142, 126, 112) at MacArthur,
# where concrete_open rendered (163, 122, 86); scaled from that by the ratio in linear light (web multiplier included, as its
# name starts concrete_open).
MATERIALS["concrete_floor"] = MATERIALS["concrete_open"]  # never shown: every floor is in the open, where it is replaced
MATERIALS["concrete_open_floor"] = ((0.176, 0.135, 0.115), 0.0, 0.95, None)  # the web multiplies ^concrete_open by [0.95, 1.15, 1.35] (sim/src/config.js): (0.147, 0.140, 0.150) drew blue; fitted to San Bruno's film (163, 154, 141) from two renders
# The SFO track's aerial deck floor (track_open_air.OTHER_GREY_DECK_SPANS), its plinths left in rust. The ride film at San Bruno's
# mouth (t2270b/m14065/frames/f11.00.jpg, midday) shows it pale warm grey; concrete_open_floor drew blue-grey on it, so its blue is less.
MATERIALS["concrete_open_deck"] = ((0.172, 0.132, 0.095), 0.0, 0.95, None)  # renders (162, 147, 120) in sun; the film (157, 145, 124)
MAT_INDEX = {name: i for i, name in enumerate(MATERIALS)}
MATERIALS_BY_INDEX = list(MATERIALS)
OPEN_AIR_LOOK = {"steel_running": "steel_running_open", "steel_rust": "steel_rust_open", "concrete": "concrete_open", "concrete_floor": "concrete_open",
                 "fastener": "fastener_open", "fiberglass": "fiberglass_open",
                 "fiberglass_skirt": "fiberglass_skirt_open", "support": "fiberglass_open"}  # out of the tunnels
TEXTURED = ("ballast", "ties", "concrete", "concrete_berkeley")
