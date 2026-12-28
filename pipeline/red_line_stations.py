"""The layout of each new Red Line station as seen from the cab, shared by
pipeline/red_line_open.py (which moves the other track onto it) and
blender/build_red_stations.py (which builds the stations). Plain data, no imports, so
Blender's own Python can read it too.

Frame: l = metres left of the Richmond-bound track the player drives, u = metres above its
top of rail. A platform is (l_from, l_to) across the track; its edges stand EDGE_M from a
track's centre (BART's 1.66 m, as the San Francisco stations in this repo).

Sources, tagged per number:
  [OSM]     OpenStreetMap platform edges and tracks, measured sideways from the player's track:
            each platform way's nearest and farthest point within 150 m of the platform centre
            (measured once from the cached OSM of pipeline/build_red_line.py)
  [WIKI]    the station's Wikipedia article (layout: island or side, number of tracks)
  [CABCAM]  BART's 2025 Cab Cam ride "Red Line from Millbrae to Richmond" (video yYVpPqd66FA,
            frames in data/cabcam/red): which side the platform is on, ceilings, walls and
            canopies, and their colours, read by eye
  ASSUMED   no public figure: chosen to look like the Cab Cam frames
"""

EDGE_M = 1.66        # platform edge from track centre (build_west_oakland.py EDGE, [SRC] there)
ISLAND_M = 8.5       # ASSUMED island width where OSM does not draw both edges
NORTH_BERKELEY_ISLAND_M = 33 * 0.3048 - 2 * EDGE_M  # its tracks lie 33 ft apart, 10.06 m, as the station model and the line have them
SIDE_M = 4.6         # ASSUMED side platform width (build_west_oakland.py PLAT_W)
SUBWAY_CEILING = 5.6  # ASSUMED ceiling above top of rail in the subway stations (about 4.5 m over the platform)


def island(width: float) -> tuple[float, float]:
    """An island platform on the player's left, width metres wide."""
    return (EDGE_M, EDGE_M + width)


def far_track(width: float) -> float:
    """The track on the island's far side."""
    return EDGE_M + width + EDGE_M


# family: subway (a box with a ceiling), open_island (canopy over an island), aerial_side (side
# platforms with canopy frames), hall (SFO's enclosed hall). tracks: centres of the other tracks
# the station model lays itself (the other Red Line track is laid by build_track.py on open track
# and by the station in the subway). other_m: where the other Red Line track runs past the
# platform, for red_line_open.py (None: leave it where OSM has it).
STATIONS = {
    "Millbrae": {  # on centerline_red_millbrae.json (the leg to SFO), not centerline_red.json
        "family": "open_island", "platforms": [island(9.0), (-14.7, -7.0)],  # [CABCAM] video s 1 to 6: the platform on the left;
        # its far side serves Caltrain's northbound track [WIKI], width ASSUMED. [OSM] the island right of the storage tracks
        "tracks": [-4.4, -16.4], "other_m": None,  # [OSM] BART's two storage tracks [WIKI]: only the western track carries trains
        "canopy": (0.0, 0.75), "roof_u": 5.0,  # [CABCAM] f0001 to f0004: a long canopy over the left platform only, glass walls
        # with green frames under it; the right island is open with green lamp posts. Roof height ASSUMED
        "roof": (0.78, 0.78, 0.76), "underside": (0.84, 0.84, 0.82), "floor": (0.62, 0.61, 0.58), "frames": (0.30, 0.48, 0.42),
    },
    "San Francisco International Airport": {
        "family": "hall", "platforms": [(-7.1, -EDGE_M), (EDGE_M, 6.6)],  # [OSM] the hall's platform area -7.1 to 6.6
        "tracks": [-7.1 - EDGE_M, 6.6 + EDGE_M], "other_m": None, "other_left_out": True,  # [WIKI] 3 tracks, 2 islands
        "ceiling": 7.0, "covered": (0.0, 1.0),  # ASSUMED; [CABCAM] video s 19 to 34: white ceiling, glass walls
        "wall": (0.80, 0.82, 0.84), "band": (0.55, 0.60, 0.64), "ceiling_colour": (0.92, 0.92, 0.90), "floor": (0.72, 0.72, 0.70),
    },
    "San Bruno": {
        "family": "subway", "platforms": [island(ISLAND_M)], "tracks": [far_track(ISLAND_M)], "other_m": None,
        "ceiling": 7.5, "vault": True,  # [CABCAM] video s 51 to 58: a curved concrete vault over an open cut
        "wall": (0.62, 0.63, 0.64), "band": (0.50, 0.52, 0.54), "ceiling_colour": (0.70, 0.69, 0.66), "floor": (0.66, 0.65, 0.62),
        "daylight": True,
    },
    "South San Francisco": {
        "family": "subway", "platforms": [island(9.6 - EDGE_M)], "tracks": [far_track(9.6 - EDGE_M)], "other_m": None,  # [OSM] far edge 9.6
        "ceiling": SUBWAY_CEILING,  # [CABCAM] video s 73 to 77: ribbed metal wall, red-brown band, low white ceiling
        "wall": (0.62, 0.62, 0.60), "band": (0.42, 0.22, 0.16), "ceiling_colour": (0.86, 0.86, 0.84), "floor": (0.66, 0.65, 0.62),
    },
    "Colma": {
        "family": "open_island", "platforms": [island(9.0 - EDGE_M), (16.8, 16.8 + SIDE_M)],  # [OSM] island far edge 9.0, side platform from 16.8
        "tracks": [16.8 - EDGE_M], "other_m": far_track(9.0 - EDGE_M),  # [WIKI] 3 tracks; [OSM] the other Red track 11.0 m
        "canopy": (0.0, 0.6), "roof_u": 6.0,  # [CABCAM] video s 89 to 95: under the garage, then open sky
        "roof": (0.80, 0.80, 0.78), "underside": (0.86, 0.86, 0.84), "floor": (0.66, 0.65, 0.62), "wall_right": 6.0,  # a tall wall on the right
    },
    "Daly City": {
        "family": "open_island", "platforms": [island(8.94 - EDGE_M), (17.0, 17.0 + SIDE_M)],  # [OSM] the middle track 10.5 to 10.9 m over (10.6 in blender/build_station_daly_city.py, which lays it), the island up to its edge; side platform from 17.4
        "tracks": [far_track(8.94 - EDGE_M)], "other_m": 15.3,  # [WIKI] 3 tracks; the other Red track is the west one, 15.3 m [OSM],
        # held there along platform 3, whose edge the lidar finds parallel to our track (OSM's way drifts 15 cm)
        "canopy": (0.2, 0.8), "roof_u": 4.8,  # ASSUMED
        "roof": (0.35, 0.33, 0.30), "underside": (0.55, 0.52, 0.47), "floor": (0.62, 0.61, 0.58),
    },
    "12th Street / Oakland City Center": {
        "family": "subway", "platforms": [island(10.5 - EDGE_M)], "tracks": [far_track(10.5 - EDGE_M)], "other_m": None,  # [OSM] far edge 10.5; track CX beyond [WIKI]
        "ceiling": SUBWAY_CEILING,  # [CABCAM] video s 293 to 298: red tile band, ribbed beige ceiling
        "wall": (0.80, 0.78, 0.72), "band": (0.50, 0.16, 0.12), "ceiling_colour": (0.72, 0.66, 0.56), "floor": (0.62, 0.60, 0.56),
    },
    "19th Street Oakland": {
        "family": "subway", "platforms": [island(10.1 - EDGE_M)], "tracks": [far_track(10.1 - EDGE_M)], "other_m": None,  # [OSM] far edge 10.1
        "ceiling": SUBWAY_CEILING,  # [CABCAM] video s 299 to 308: blue band, white ribbed ceiling
        "wall": (0.82, 0.82, 0.80), "band": (0.16, 0.26, 0.45), "ceiling_colour": (0.84, 0.84, 0.82), "floor": (0.62, 0.60, 0.56),
    },
    "MacArthur": {
        "family": "open_island", "platforms": [island(10.6 - EDGE_M), (18.1, 27.2)],  # [OSM] both islands
        # [WIKI] 4 tracks, 2 islands, timed for cross-platform transfers between the southbound lines.
        # [OSM] route relations: Red and Orange use the outer tracks (ours and 28.8 m, the Richmond to
        # Millbrae relation 2851612), Yellow the inner pair (12.3 m north, 16.5 m south). 
        "tracks": [far_track(10.6 - EDGE_M), 18.1 - EDGE_M], "other_m": 27.2 + EDGE_M,
        "canopy": (0.1, 0.9), "roof_u": 4.9,  # [CABCAM] video s 316 to 341: slatted dark roof, red steel bracing beside
        "roof": (0.25, 0.22, 0.20), "underside": (0.40, 0.32, 0.24), "floor": (0.55, 0.50, 0.46), "bracing": (0.55, 0.22, 0.16),
    },
    "Ashby": {
        "family": "subway", "platforms": [island(ISLAND_M)], "tracks": [far_track(ISLAND_M)], "other_m": None,
        "ceiling": 6.2, "vault": True,  # [CABCAM] video s 357 to 393: white ribbed barrel ceiling, light panelled walls
        "wall": (0.84, 0.84, 0.82), "band": (0.70, 0.70, 0.68), "ceiling_colour": (0.88, 0.88, 0.86), "floor": (0.60, 0.55, 0.50),
    },
    "Downtown Berkeley": {
        "family": "subway", "platforms": [island(ISLAND_M)], "tracks": [far_track(ISLAND_M)], "other_m": None,
        "ceiling": SUBWAY_CEILING,  # [CABCAM]: brick walls
        "wall": (0.50, 0.30, 0.22), "band": (0.42, 0.25, 0.18), "ceiling_colour": (0.55, 0.52, 0.48), "floor": (0.60, 0.55, 0.50),
    },
    "North Berkeley": {
        "family": "subway", "platforms": [island(NORTH_BERKELEY_ISLAND_M)], "tracks": [far_track(NORTH_BERKELEY_ISLAND_M)], "other_m": None,
        "ceiling": SUBWAY_CEILING,  # [CABCAM]: dark coffered ceiling, light panels
        "wall": (0.78, 0.77, 0.74), "band": (0.66, 0.65, 0.62), "ceiling_colour": (0.30, 0.29, 0.28), "floor": (0.60, 0.55, 0.50),
    },
    "El Cerrito Plaza": {
        "family": "aerial_side", "platforms": [(-EDGE_M - SIDE_M, -EDGE_M)], "other_platform": True,  # [CABCAM] video s 409 to 413, [WIKI] 2 side platforms
        "tracks": [], "other_m": None, "canopy": (0.1, 0.9), "roof_u": 4.4,  # ASSUMED from frame f0822: concrete frames over part of each platform
        "roof": (0.72, 0.70, 0.66), "underside": (0.72, 0.70, 0.66), "floor": (0.56, 0.42, 0.36),
    },
    "El Cerrito Del Norte": {
        "family": "aerial_side", "platforms": [(-EDGE_M - SIDE_M, -EDGE_M)], "other_platform": True,
        "tracks": [], "other_m": None, "canopy": (0.15, 0.85), "roof_u": 4.4,  # [CABCAM] video s 414 to 431
        "roof": (0.72, 0.70, 0.66), "underside": (0.72, 0.70, 0.66), "floor": (0.56, 0.42, 0.36),
    },
    "Richmond": {
        "family": "open_island", "platforms": [island(13.6 - EDGE_M)], "tracks": [], "other_m": far_track(13.6 - EDGE_M),  # [OSM] island 1.6 to 13.6, other track 15.2
        "canopy": (0.05, 0.55), "roof_u": 5.2,  # [CABCAM] video s 432 to 453 (f0898): dark flat roof, orange-red underside
        "roof": (0.20, 0.20, 0.21), "underside": (0.62, 0.22, 0.12), "floor": (0.60, 0.58, 0.55),
    },
}
