"""Where everything stands at Balboa Park: the station's measurements, shared by the scripts that build it
(build_station_balboa_park.py, balboa_climbs.py, balboa_concourse.py, balboa_fittings.py).

Frame: s metres along the northbound track (grows toward the East Bay), l metres left of its centre, u metres
above the top of its rail. Riding north the platform is on the left.

Where each number comes from is marked next to it:
  [FILM]   the cab film (Tunnel Vision, frames 26716 to 27801) with the film camera (fx 1022 px, 1.13 m left of
           and 2.0 m above the rail): a point's row on a known surface gives its distance, its column its offset.
           Good to about a metre. The climbs and fixtures were measured again on frames 26743 (s 315.0),
           26759 (324.9), 26776 (335.2), 26792 (345.1), 26816 (360.1), 26840 (375.0), 26864 (390.0), 26888 (404.9),
           26915 (420.2), 26944 (435.1), 26988 (455.1), 27040 (475.0) and 27110 (495.0).
  [PLAN]   "Station Map, Balboa Park", 511 SF Bay (MTC), 8 October 2019, https://511.org/media/512/show: plan and
           section. Its platform is drawn at 0.147 m a pixel between the deck's two ends, and agrees with the film
           within 2 m. It shows two stairs, two escalators and a lift from the platform to a concourse.
  [LIDAR]  USGS 3DEP lidar, CA_SanFrancisco_B23 (2023), gridded at 0.5 m in the track's frame.
  [OSM]    OpenStreetMap: the other track's way (769483924) about 9.2 m left of ours.
  [PHOTO]  Wikimedia Commons photos in data/stations/balboa_park/sources.csv.
  [CABCAM] BART's 2025 Cab Cam rides both ways.
  [SRC]    published: BART System Facts (70 ft cars), ADA 705 (24 in tactile strip), CPUC GO 95 rule 79.3
           (third rail on the side away from the platform), California Building Code 1011.5 (7 in risers).
  [KIT]    the tunnel kit (blender/build_tunnels.py): the box section both ends meet.
  [GUESS]  not measurable in any of these; chosen to look right.
"""
from __future__ import annotations

import station_kit as K
from station_kit import FT, IN

TK = K.tunnel_kit()

# ---------------------------------------------------------------- along the track (arclength, m)
S_BEGIN, S_END = K.station_gap("Balboa", TK["STATION_BOX_M"])  # [KIT] 280.0 to 533.17
PORTAL_S = 299.0  # [FILM] the box opens onto the station as the platform comes into view (frame 26716)
PLAT_0, PLAT_1 = 300.0, 514.5  # [FILM] platform ends; the north gate stands 1.3 m ahead of the stopped camera
PORTAL_N = 515.5  # [FILM] box mouth: 23 m ahead in frame 27110, its sides at the kit's box walls
DECK_END = 440.0  # [OSM][LIDAR] the deck ends and the open cut begins (OSM cut from 439.6)
# [WIKI] "The northern third of the platform, plus a small section at the southern end, is in an open
# trench; the remainder is under Geneva Avenue and the headhouse structure" (Wikipedia, "Balboa Park
# station", https://en.wikipedia.org/wiki/Balboa_Park_station). [FILM] frame 26716 at the portal is
# washed out by daylight; [PHOTO] the 2018 photo of the south end shows daylight falling between the
# deck's end and the headwall. [LIDAR] the plaza's surface (12.6 m over the rail) starts at s 314.5, with open cut
# from the headwall at 298.5; [CABCAM] the 2025 southbound ride (red_south f0588) stops under the deck with about
# 18 m of it ahead, then sky, open beams and the portal.
DECK_START = 314.5
LOW_FROM = 336.0  # [CABCAM] red_south f0588: the low ceiling's beams end about 9 m ahead of a camera some 46 m from the portal
# (the box mouth's size in the frame); from there to the plaza's edge the trench is open to the plaza's own underside
S_STOP = 513.17  # the simulator's stop (centerline.json platform end)
STONE = (319.7, 431.0)  # [FILM] the pale stone floor; red pavers south of it [PHOTO south end, 2018] and north of it [PHOTO platform 2], [CABCAM]
DOOR_PITCH, DOOR_TILE = 35 * FT, 1.10  # [SRC] a door tile every 35 ft; [FILM, Montgomery] 1.10 m long
# [LIDAR] cross beams over the open cut, 5.5 m over the rail: six in the north (449.5 to 502.5, 10.6 m apart);
# [CABCAM] four more south of the low ceiling, the nearest two about 10 and 20 m ahead of the same camera
BEAMS_OPEN = [449.2 + 10.6 * k for k in range(6)] + [302.7 + 10.6 * k for k in range(4)]
BEAM_PITCH_DECK = 3.6  # [FILM] the deck's ceiling beams (frames 26743 to 26888)
POLES = (455.0, 470.0, 485.0, 500.0)  # [FILM] lamp poles on the platform centre line (one at 500, frame 27110)
# Middles of the poster cases on the trackway walls. [FILM] the group at 326.3, on both walls, to its sheets' joints; the others
# about where the film has posters, moved so that a case of its real length clears the name signs. [PHOTO February 2019] on our
# side the case at 498.7 begins 0.7 m south of the sign at 504.5.
CASES_FAR, CASES_NEAR = (326.33, 391.2, 425.25, 488.0), (326.33, 343.0, 391.2, 448.0, 498.7)
NAME_SIGNS = (309.0, 332.6, 397.0, 482.2, 504.5)  # [FILM] "Balboa Park" signs on the trackway wall (centres)
BOX_LAMP = 523.0  # [FILM] a fluorescent on the north box's left wall, seen from the stopped train
SOUTH_LAMP = 295.0  # [CABCAM] a lit fitting on the south box's ceiling a few metres inside its mouth (A0pzxLuFbIs 514.5 s)
CHUNKS = [S_BEGIN, 310.0, 340.0, 370.0, 400.0, 430.0, 460.0, 490.0, S_END]

# ---------------------------------------------------------------- cross-section (l left, u up, m)
CENTRE = 4.6  # [OSM][LIDAR] halfway to the other track (9.2 m); the lidar's canopies and walls are symmetric about it
FLOOR = TK["FLOOR"]  # [KIT] 1 cm under the track model's slab
EDGE, PLAT, TACTILE = 1.69, 1.07, 24 * IN  # [SRC] platform height as at Montgomery; edge 1.69 m from the track centre at every station: the Fleet of the Future is 126 in (3.20 m) wide at the carbody (bart.gov System Facts) and its open doors reach 1.64 m; 49 CFR 38.53(d)(1) allows at most 3 in between door and platform
FACE_BOT, RECESS = 0.75, 2.30  # [GUESS] edge face depth and the refuge under the platform, as at Montgomery
WALL = -2.35  # [FILM][LIDAR] back face of the trackway wall between the pilasters
PIER_OUT = 0.30  # [PHOTO] pilasters stand 0.3 m proud of the wall
PLINTH_TOE, PLINTH_TOP = -1.95, 0.55  # [FILM] the sloped concrete foot of the wall (frame 27110)
UPPER = -1.90  # [LIDAR] the upper wall's face; the lidar sees the wall top reach l -2.0
SOFFIT = 5.40  # [FILM] underside of the upper wall's overhang (frame 27110)
WALL_TOP = 8.90  # [LIDAR] top of the cut wall in the open half (8.9 m over the rail from l -2.6 to -1.8, s 444 to 512)
SLOPE_TOP = -2.00  # [LIDAR] the upper wall stands upright: its top is at l -2.0 and the ground behind is already 2 m lower
TOP_BACK = -2.70  # [LIDAR] back of the wall top, then the ground begins
CAP_OUT = -6.70  # the ground strip carried past the wall top, so the terrain model can meet it
CEIL, CEIL_BEAM = 6.40, 5.50  # [FILM] the deck's ceiling and its beams' underside [GUESS heights]
DECK_TOP, DECK_UNDER = 13.30, 11.80  # [GUESS] the plaza slab is 1.5 m deep with its beams; [LIDAR] the plaza is 13.6 m above the rail
CONCOURSE = PLAT + 36 * 7 * IN  # [LIDAR] 7.47: the plaza and walkway it opens onto lie at 7.5 to 7.6 on both sides of the cut (s 430 to 460); [SRC] whole 7 in risers
HALL_END = 425.0  # [LIDAR] the headhouse roof ends and the glass canopy over the cross walkway begins; [PLAN] exits A2 and B4
CAN_IN, CAN_OUT, CAN_BOT, CAN_TOP = 2.15, 3.45, 3.85, 4.25  # [CABCAM] canopy over the platform, its front edge about 0.4 m
# behind the platform edge: in the 2025 stop frame (112.0 s) its fascia converges at 1.09 times the slope of the platform
# edge, and at l 0.9 (the lidar's 0.7 to 1.7) the sim drew it at 0.51 times, a lit roof over the track where the Cab Cam
# has open sky. Width [LIDAR] 1.3 m and height, a top about 4.1 m over the rail.
BEAM_BOT, BEAM_TOP = 4.70, 5.40  # [FILM] open-half cross beams (frame 27110)
BOX_L, BOX_R, BOX_TOP = TK["BOX_LEFT"], TK["BOX_RIGHT"], TK["BOX_TOP"]  # [KIT]
WALK_EDGE, WALK = TK["WALK_EDGE"], TK["WALK_TOP"]  # [KIT]
OTHER = 2 * CENTRE  # [OSM] the other track
GAUGE = 1.676  # [SRC] 5 ft 6 in
THIRD = GAUGE / 2 + 26 * IN  # as blender/build_track.py: gauge line to contact rail centre
CAST_TILE = (3.0, 3.0)  # cast.jpg: smooth concrete for beams, ceilings and the foot of the wall
OUT_TILE = (10.0, 10.0)  # the same picture on the outer walls, where every 3 m it showed as clouds in rows; sim/src/builtWear.js evens out its blotches and has the same size
CONCRETE_TILE = (0.60, 1.43)  # metres covered by one copy of concrete.jpg (proc_balboa_park.py, 480 px/m)
PAVER_TILE = (8 * 4 * IN, 4 * 8 * IN)  # pavers.jpg: 8 rows along the track by 4 bricks across
BAND_EVERY, BAND_WIDE = 6, 0.40  # [PHOTO September 2017] a pale band across the concourse every six pictures of the pavers, 4.9 m
STONE_TILE = (4 * 24 * IN, 4 * 24 * IN)

WALL_POSTERS, WALL_ACROSS = 16, 4  # the trackway walls' posters, in rows of four
WALL_PX = (400, 308)  # one of them, 60 by 46 inches


def wall_poster_uv(k: int) -> tuple[float, float, float, float]:
    """Poster k's place in wall_posters.jpg, half a pixel in from its neighbours."""
    rows, (dx, dy) = WALL_POSTERS // WALL_ACROSS, (0.5 / (WALL_ACROSS * WALL_PX[0]), 0.5 * WALL_ACROSS / (WALL_POSTERS * WALL_PX[1]))
    c, r = k % WALL_ACROSS, k // WALL_ACROSS
    return c / WALL_ACROSS + dx, 1 - (r + 1) / rows + dy, (c + 1) / WALL_ACROSS - dx, 1 - r / rows - dy
