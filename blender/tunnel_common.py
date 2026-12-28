"""Shared by the tunnel build: file paths, the measured dimensions of the tunnels, the
command line, and Track, the real centerline as arclength -> position.

Imported by the other tunnel_*.py modules; build_tunnels.py is the script to run.
Every dimension says where it comes from:
  [ROGERS]  J. David Rogers and Ralph B. Peck, "Engineering Geology of the Bay Area Rapid
            Transit (BART) System, 1964-75", Geolith Consultants, 2000; the original site is gone,
            a mirror is at http://sonic.net/~mly/www.geolith.com/bart/ . "The twin tunnels were
            lined with 30 inch wide steel ring liners, using 6 circular segments and one smaller
            'key' segment ... 18-feet diameter shield driven tunnels". The Fairmont Hills tunnels
            from Glen Park toward Randall St were mined as 20 ft bores and lined with concrete
            (the smooth bore here). The alignment work counted rings against the Powell to
            Montgomery distance (1.5 % off), which confirms the 30 in ring.
  [BIRKMYER] J. Birkmyer (Bechtel), "Rapid Transit Subways: Maintenance and Engineering Report",
            UMTA-MA-06-0025-78-1, 1978, https://archive.org/details/rapidtransitsubw00birk_1 :
            BART's steel-lined tunnels are bolted through the segment flange faces.
  [PHOTO]   "Tunnel north of 16th Street Mission station, April 2021", Pi.1415926535, CC BY-SA 4.0,
            https://commons.wikimedia.org/wiki/File:Tunnel_north_of_16th_Street_Mission_station,_April_2021.jpg :
            a concrete box opening into the ribbed steel lining, a raised walkway on one side, a
            wall light in the box.
  [FILM]    Measured in the film by fitting projected lines to frames: camera 1.13 m left
            of track centre and 2.0 m above the rail (rails, gauge as scale), and 0.82 m left
            of and 0.39 m above the bore centre (ring joints). Walkway edge and top likewise.
  [LOOK]    Read off sharp frames by eye (data/tunnel_kit/ref/), not measured.
  ASSUMED   No source and not measurable in the footage.
Cross-section coordinates are (left of travel, up) in metres from the track centerline at top
of rail, as in build_track.py.
"""
import functools
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
CENTERLINE = ROOT / "assets" / "sf" / "centerline.json"
OTHER_CENTERLINE = ROOT / "assets" / "sf" / "centerline_other.json"  # the opposite track, s_main beside each point
SECTIONS = ROOT / "assets" / "sf" / "sections.json"
TRACK_GLB = ROOT / "assets" / "sf" / "track.glb"
GLB = ROOT / "assets" / "sf" / "tunnel.glb"
TUNNELS_DIR = ROOT / "assets" / "sf" / "tunnels"  # the files the sim loads, one per stretch between stations
MODELS_D = ROOT / "assets" / "sf" / "models.d"
KIT_DIR = ROOT / "data" / "tunnel_kit"
TEX_DIR, SHOTS_DIR = KIT_DIR / "tex", KIT_DIR / "shots"

FT, IN = 0.3048, 0.0254
RING = 30 * IN  # [ROGERS] liner ring width
# One texture tile is one light period: sections.json measures the bore lights 15.3 m apart,
# which is 20 rings (15.24 m). 20 different rings pass before anything repeats.
TILE_RINGS = 20
TILE = TILE_RINGS * RING
BORE_R = 17 * FT / 2  # inside radius to the flange tips: [ROGERS] 18 ft over the skin, less two flanges
FLANGE = 0.15  # 6 in: what makes [ROGERS]'s 18 ft bore 17 ft between flange tips; no published flange depth found
RIB_COUNT = 20  # [LOOK] longitudinal ribs around the full circle (pockets about 0.8 m)
RIB_HALF = 0.03  # ASSUMED half thickness at the skin; the film shows the ribs about as bold as the ring flanges
BORE_LEFT, BORE_UP = 1.13 - 0.82, 2.0 - 0.39  # [FILM] bore centre from the two camera fits
WALK_EDGE, WALK_TOP = 1.67, 0.73  # [FILM] walkway edge from track centre, top above rail
FLOOR = -0.43  # 1 cm under the track model's slab top (build_track.py INVERT = -0.42)
# Box section: ASSUMED, sized by eye from the frames at the Montgomery and 24th St station ends.
BOX_LEFT, BOX_RIGHT, BOX_TOP = 2.75, -2.25, 4.45
# Double box and crossover ("wide"): the other track's bay opens to the left behind a centre
# wall and piers. The kit's profile and baked tile have the other track one box width over
# (OTHER_TRACK); where it is built, the bay's far wall is moved out to where the other track
# really is (other_track_left: OSM, via assets/sf/centerline_other.json), 9.9 m over at the 24th
# St crossover and 13.5 to 11.3 m over in the double box before Embarcadero.
OTHER_TRACK = BOX_LEFT - BOX_RIGHT
WIDE_LEFT = OTHER_TRACK + BOX_LEFT
PIER_LEFT, PIER_RIGHT = 2.85, 2.35  # the centre wall's faces (tunnel_layout.CENTRE_WALL)
LIGHT_ANGLE = math.radians(45)  # bore lights sit high on the left, "10 to 11 o'clock" (sections.json)
LIGHT_PHASE = TILE / 2 + RING / 2  # lights sit mid-tile, between two ring joints
BRACKET_EVERY = 4 * RING  # [LOOK] white hangers of the crown cable run, about every fourth ring
CHUNK_M, STATION_BOX_M = 250.0, 20.0
# Where the ring lining meets the station's near headwall, main-track s, for the stations whose
# rings run right up to it [FILM: the wall mosaics, the Layout's portal_in in
# build_station_24th_mission.py and build_station_16th_mission.py]. The kit's bore runs on to it,
# so the station builds no stub there: its stub had a plainer lining and baked darker.
# Civic Center's and Montgomery's box begins where it did before their platforms got their full length.
RINGS_TO_HEADWALL = {"24th Street": 4818.6, "16th Street": 6242.0, "Civic Center": 8015.6, "Montgomery": 9542.39}
# The same at the far headwall, where the bore leaves the station: the stations' own
# bore_out stubs baked a blocky, greenish lining. The values are the station scripts' far headwall
# faces (PORTAL_OUT, TUBE_HEAD + 0.15, 16th St's collar end); at Montgomery the film's box
# section runs on to 9779.3 (sections.json), so the station's stub covers 9778.0 to there.
RINGS_FROM_HEADWALL = {"16th Street": 6465.1, "Civic Center": 8244.5, "Powell": 9067.9, "Montgomery": 9779.3,
                       "Embarcadero": 10352.65}
PATH_TOLERANCE_M, PATH_MAX_CHORD = 0.01, 10  # as build_track.py: thin the path on straights
# Sides of each ring joint: the joints are 60 % of all tunnel triangles, and 32 sides keep each
# within 1.3 cm of a true circle (sagitta of an 11.25 degree chord at the 2.6 m flange radius).
FIN_SEGMENTS = 32
TEX_W, TEX_H = 1024, 2048  # skin tile: along the tunnel x around the section
FIN_W, FIN_H = 2048, 512  # fin atlas: around the ring x 20 rows, one per ring of the tile
AO_FLOOR, AO_FLOOR_EMIT = 0.15, 0.35  # base colour and emission in full occlusion keep these fractions
# Occlusion exponent per baked skin: the steel pockets get the occlusion squared so they read
# dark between the bright flanges, as in the film.
OCCLUSION_GAMMA = {"steel_skin": 2.0}
# Linear baked light of the typical lining texel before the section's tint. Low, so the soft
# shoulder in tunnel_materials.emission does not flatten the pools at the fixtures; the sim sets the
# tunnel's brightness with MODELS.emissiveScale.tunnel (sim/src/config.js).
EMIT_MEDIAN = 0.10
VARIANTS = 3  # versions of each kit's lining with the dirt in different places
# [CABCAM] [FILM] The fixtures' power per kit and their light's share on each surface, fitted
# together by bounded least squares in log scene light
# (pipeline/grade_model.py inverse, mean of each sector so motion blur in the film and Cab Cam
# does not bias it): every lining surface at 10 spots against the 2025 Cab Cam for level and,
# centred per spot, against the film for the ratios between surfaces. Surfaces are sectors around
# the vanishing point, so a texel's gain follows the angle at which the cab sees it (SURFACE_DEG,
# counter-clockwise from the right, from SURFACE_EYE), eased between sector centres. Before the fit
# the lining read 0.84 to 6.2 times the Cab Cam's mean light (geometric mean over surfaces) and
# the far wall and right floor about twice the film's share; bounds 1/4 to 4. Scales the baked
# light only, before the soft shoulder; base colour is untouched. The headlight and the shoulder
# make the sim answer less than in proportion, so a second fit on the rebuilt tunnel was multiplied
# in (first step box 0.50, concrete 0.25, steel 0.40, wide 0.41, tube 0.65; crown 1.61, walls 1.47 and
# 0.68, lows 1.43 and 0.43). Concrete is held at 0.20: one spot (s 2800) carries it, and the step
# asked for 0.11. A third, smaller step: box and twin 0.94, steel 0.86, crown 1.19.
LAMP_GAIN = {"box": 0.42, "twin": 0.42, "concrete": 0.20, "steel": 0.25, "wide": 0.33, "tube": 0.46}
SURFACE_GAIN = {"crown": 2.70, "wall_L": 1.60, "wall_R": 0.67, "low_L": 1.27, "low_R": 0.32}
SURFACE_DEG = {"crown": 90.0, "wall_L": 175.0, "wall_R": 5.0, "low_L": 222.5, "low_R": 317.5}
SURFACE_EYE = (0.0, 2.0)  # (left, up) of rail: between the operator's eye and the Cab Cam's lens
# The film's colour and brightness per section, as a factor on the baked light and base colour
# (keyed by the section's s0 in sections.json). Measured by pipeline/tunnel_film_colour.py: the
# kit is rendered with the sim's lighting and grade at views spread over each section and the
# factor is what brings the render's mean colour onto the mean of the film's moving frames
# there (iterated: each run multiplies the factor by the gain the script reports; these are
# the third run's, when the kit's median gain was within 6 % of 1).
FILM_TINT = {513: (0.52, 0.52, 0.58), 1461: (0.33, 0.32, 0.38), 1478: (0.33, 0.30, 0.30),
             1616: (0.56, 0.54, 0.57), 2363: (0.43, 0.40, 0.44), 3398: (0.49, 0.45, 0.46),
             5045: (0.59, 0.59, 0.62), 5078: (0.42, 0.42, 0.49), 5163: (0.31, 0.31, 0.34),
             5178: (0.67, 0.63, 0.70), 6463: (0.70, 0.69, 0.81), 8243: (0.67, 0.65, 0.76),
             9066: (0.53, 0.52, 0.60), 9779: (0.74, 0.74, 0.89), 9977: (0.55, 0.55, 0.69),
             9996: (0.28, 0.28, 0.29), 10052: (0.24, 0.24, 0.27), 10349: (0.71, 0.70, 0.83)}
# Sections the film does not show or the views missed: the kit's typical factor.
KIT_TINT = {"steel": (0.60, 0.58, 0.63), "concrete": (0.43, 0.40, 0.41), "box": (0.45, 0.43, 0.46),
            "wide": (0.29, 0.29, 0.32)}
# [CABCAM] The film's camera lifted the dark tunnel about four times above what the 2025 BART Cab
# Cam shows (display luma mean 0.26 to 0.48 in the film against 0.06 to 0.11 in the Cab Cam at
# s 2800, 4450, 8500 and 9400, centre of the frame), and the Cab Cam's legs differ far less than the
# film's sections (0.07 to 0.10). So the film sets each section's colour cast but not its
# brightness: film_colour scales every tint to this luma.
TINT_LUMA = 0.5
# [FILM] FILM_TINT was fitted on display means, and the film grade bends hue, so in scene light the
# sim still read redder and yellower than the film. Measured in scene light
# (pipeline/grade_model.py inverse) on the crown and both walls, sim from the film's camera against
# the film frame at the same arclength (tunnel_kit/shots/film_s*.jpg): the film's red share over
# the sim's, and its blue share, at s 4450, 8500, 9400 (steel) 0.95 and 1.12; s 2800 (concrete)
# 0.96 and 1.02; s 600, 5152 (box) 0.93 and 1.12; s 10012 (wide) 0.92 and 1.16; s 10843, 13346
# (Transbay Tube) 0.97 and 1.12; s 16040 (the tube's yellow-lit stretch) 0.84 with green 0.93 and
# blue 2.2 (its amber had too little blue). That stretch's bright amber is bent by the bake's soft
# shoulder, so one step got only part way (blue share 0.43 of the film's, then 0.56): the second
# step's factor is the first times the shares still missing. A factor on the tint per kit;
# film_colour keeps the luma.
FILM_HUE = {"steel": (0.95, 1.0, 1.12), "concrete": (0.96, 1.0, 1.02), "box": (0.935, 1.0, 1.12),
            "wide": (0.92, 1.0, 1.16), "tube": (0.97, 1.0, 1.12), "yellow": (0.76, 0.93, 3.9)}
CAM_LEFT, CAM_UP, CAM_HFOV = 1.13, 2.0, 86.0  # [FILM] cab camera

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


# [CABCAM] One gain and hue per tunnel type, fitted against the 2025 Red Line Cab
# Cam's walls (yYVpPqd66FA in-bore frames; the SF and tube spots of data/cabcam/work/lining): the
# sim's cab view with the grade off and the cab hidden, shot at five emissive scales, gives the
# scale at which its wall light (sectors round the vanishing point, display-linear, geometric mean
# over each type's frames) meets the Cab Cam's, and the hue factor is the Cab Cam's r/g and b/g
# over the sim's. Applied to each section's film_colour tint; a channel stops at 1.
# Measured scale and hue (r, b): Peninsula box 0.65 (1.15, 0.63), Oakland steel 1.44 (0.86, 0.98),
# Berkeley concrete about 5.6 (0.59, 3.2), SF box 1.54 (1.30, 0.95), SF steel 0.95 (1.13, 1.09),
# tube 1.53 (0.83, 0.74). Berkeley's asks more than a tint can give (its baked lamp light is
# orange where the Cab Cam's walls are a pale neutral): the most the tint allows is used here.
# A reshoot with those hue factors overshot (the tone curve bends hue more than in proportion:
# the tube went from b/g 0.66 to 0.30 against the Cab Cam's 0.49), so for now only the gains are
# applied and the hues are left as they were; the gains brought the wall light to 0.85 to 1.26 of
# the Cab Cam's (Oakland 0.85, SF box 0.88, SF steel 1.05, tube 1.26; Berkeley still 5.5 dimmer).
# The Peninsula box went from 0.65 to 0.75 once its lamps' pools had a lower top (tunnel_materials.POOL_TOP).
# The airport extension's boxes are set to the film instead of the Cab Cam: the film reads them about three
# times as bright on the walls (display 90 to 98 against the Cab Cam's 40 to 44, film 3:30 to 3:40 and yYVpPqd66FA
# s 44 to 85), and a regular rider finds the game's darker look wrong. Fitted on cab views from the film's
# camera: at gain 2.0 the walls read 121 and 104 and the ceiling
# 128 against the film's 90, 98 and 147, and b/g 0.65 to 0.71 against the film's 0.80 to 0.89 (r/g already matched).
# The blue comes in here only: in SKIN_VARIANTS as well it read lavender.
# Under the sim's present light the walls read mauve, display 171, 166, 168 (blue factor 1.25), where the film's median
# is a warm 121, 87, 58. The factors now give 168, 158, 146.
# The tube's hue: our cab pictures read r/g 1.13 to 1.16 and b/g 0.91 to 0.95 on screen, a pink tan, where BART's
# two Cab Cams read a grey olive, r/g 1.01 to 1.04 and b/g 0.81 to 0.92. Fitted through the tone curve and the film grade
# (pipeline/grade_model.py), so it does not overshoot as the plain ratios did; the gain keeps the brightness.
TYPE_FIT = {"peninsula box": (0.75, (1.0, 1.0, 1.0)), "airport box": (1.6, (0.95, 0.925, 0.89)), "oakland steel": (1.44, (1.0, 1.0, 1.0)),
            "berkeley concrete": (2.0, (1.0, 1.0, 1.0)), "sf box": (1.54, (1.0, 1.0, 1.0)),
            "sf steel": (0.95, (1.0, 1.0, 1.0)), "tube": (1.55, (0.90, 1.0, 0.94)),
            "east bay box": (1.54, (0.87, 1.0, 1.0))}
# [CABCAM] "east bay box", the Berkeley subway's box per track (build_red_tunnels.BERKELEY_BOXES) and the box from
# 19th Street to MacArthur (LEVEL_BOXES; the ride there reads r/g 1.14 to 1.20, b/g 0.48 to 0.59): "sf box"'s gain,
# with the hue the 2025 Cab Cam's walls ask for. Measured on frames at
# s 28300, 28800, 29300, 29800: the ride's walls r/g 0.99 to 1.12, b/g 0.52 to 0.63; the sim's under "sf box" r/g 1.27 to
# 1.41, b/g 0.71 to 0.75, at about the same brightness. Red: 0.75, between the ride's mean over the sim's (1.08/1.37) and
# SKIN_VARIANTS' Berkeley measure (r/g 0.97, so 0.97/1.37). Blue stays 1.0: these crops say lower (0.59/0.73), that measure higher (0.81).
# The tint reaches the picture twice (base colour and baked light), so the factor is the square root: 0.75 gave r/g 0.69 to 0.76,
# teal walls (eastbay/t992/sheet3.jpg). 0.87 squared is 0.76.


# [CABCAM] Linings that reuse another kit's bake (its geometry, base colour and stored light) with
# their own fixture light: name -> (kit, gain on LAMP_GAIN, hue on the light). The bake is linear
# in the lamp's colour, so the hue is the same as a rebake under a lamp of that colour, and the
# kit's own files stay as they are. Berkeley: the 2025 Cab Cam's walls (yYVpPqd66FA 366 to
# 396 s) read pale neutral at Y 0.044, r/g 0.97, b/g 0.81 display-linear, while the gains-only fit
# left the sim's 4.8 times dimmer (Y 0.0091, r/g 1.38, b/g 0.34, much of it the warm headlight).
# The hue is the Cab Cam's r/g and b/g over the concrete emit map's (1.12, 0.74). The gain is
# ASSUMED (4.8 plus some for the soft shoulder in tunnel_materials.emission), pending a reshoot.
# A gain of 5.5 and hue (0.87, 1, 1.09), fitted when the concrete's stored light
# was far dimmer, gave walls under the present light and grade at sRGB (149, 144, 116) at s 31000, where the Cab Cam's
# frame averages (57, 63, 58) with its dark corners and about 110 to 125 on the lit wall. These give (89, 86, 75).
SKIN_VARIANTS = {"berkeley": ("concrete", 1.2, (0.78, 1.0, 1.4)), "peninsula": ("box", 2.0, (1.0, 1.0, 1.0)),
                 "peninsula_wide": ("wide", 2.0, (1.0, 1.0, 1.0))}
# A SKIN_VARIANTS lining baked with services of its own (a tunnel_geometry.service_profiles kind) in place of its
# kit's: the lit Peninsula boxes have no conduit bank, and the shared box bake showed its shading there.
# Nor have their wide ones.
VARIANT_SERVICES = {"peninsula": "litbox", "peninsula_wide": "litwide"}
# [FILM] Fixtures per kit tile (TILE, 15.24 m) for a lining whose lamps hang closer than the bake's one per tile.
# The airport extension's boxes (s -14065 to -5451) are lit along their whole length by a row of fluorescent
# fittings high on the left wall. Lamp pitch measured on the film at 3:30 to 3:40, s about
# -13500: the brightness on the lamp row repeats every 5.3 frames at 24.6 m/s (24 fps), so 5.4 m; the 4K frame at
# 3:36.5 gives 5 to 6 m by perspective. Three per tile is 5.08 m. The baked light is linear in its sources, so
# the tile's light shifted by a third and summed is the light of three fittings (tunnel_materials.tone_emission).
LAMPS_PER_TILE = {"peninsula": 3, "peninsula_wide": 3}


def type_fit(tint: tuple[float, float, float], key: str) -> tuple[float, float, float]:
    """A section's tint with its tunnel type's TYPE_FIT applied (unchanged for types not listed)."""
    gain, hue = TYPE_FIT.get(key, (1.0, (1.0, 1.0, 1.0)))
    return tuple(round(min(1.0, c * gain * h), 3) for c, h in zip(tint, hue))


def film_colour(tint: tuple[float, float, float], kit: str | None = None) -> tuple[float, float, float]:
    """A FILM_TINT or KIT_TINT factor with the film's colour cast kept (corrected by FILM_HUE for
    `kit`) and its luma set to TINT_LUMA."""
    tint = tuple(c * h for c, h in zip(tint, FILM_HUE.get(kit, (1.0, 1.0, 1.0))))
    luma = 0.2126 * tint[0] + 0.7152 * tint[1] + 0.0722 * tint[2]
    return tuple(round(min(1.0, c * TINT_LUMA / luma), 3) for c in tint)


def arg(name: str, default: str | None = None) -> str | None:
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


def log(*a: object) -> None:
    print("[tunnels]", *a, flush=True)


# ------------------------------------------------------------ track

class Track:
    def __init__(self, s: np.ndarray, xyz: np.ndarray, data: dict | None = None) -> None:
        self.s, self.xyz, self.data = s, xyz, data or {}

    @classmethod
    def load(cls, path: Path = CENTERLINE) -> "Track":
        data = json.loads(path.read_text())
        pts = np.array(data["points"])
        return cls(pts[:, 0], pts[:, 1:4], data)

    @classmethod
    def straight(cls, length: float) -> "Track":
        """A level track heading north from the origin, for baking a kit tile."""
        s = np.arange(0.0, length + 1e-6, 1.0)
        return cls(s, np.column_stack([np.zeros_like(s), s, np.zeros_like(s)]))

    def pos(self, s: np.ndarray | float) -> np.ndarray:
        return np.stack([np.interp(s, self.s, self.xyz[:, k]) for k in range(3)], axis=-1)

    def frame(self, s: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(tangent, left, up) at s; left is horizontal, as the Z-up sweep keeps it."""
        t = self.pos(min(s + 1, self.s[-1])) - self.pos(max(s - 1, self.s[0]))
        t /= np.linalg.norm(t)
        left = np.array([-t[1], t[0], 0.0])
        left /= np.linalg.norm(left)
        return t, left, np.cross(t, left)

    def path_s(self, a: float, b: float) -> np.ndarray:
        """Arclengths of path points from a to b, thinned where the track is straight
        (Ramer-Douglas-Peucker within PATH_TOLERANCE_M, as build_track.py does)."""
        ends = [a + 0.5, b - 0.5] if b - a > 2 else []  # short end chords: the section starts square to the track
        s = np.unique(np.concatenate([[a, b], ends, self.s[(self.s > a + 1e-6) & (self.s < b - 1e-6)]]))
        pts = self.pos(s)
        keep = set(range(0, len(pts), PATH_MAX_CHORD)) | {len(pts) - 1} | ({1, len(pts) - 2} if ends else set())
        stack = list(zip(sorted(keep), sorted(keep)[1:]))
        while stack:
            i, j = stack.pop()
            if j - i < 2:
                continue
            chord, rel = pts[j] - pts[i], pts[i + 1:j] - pts[i]
            off = np.linalg.norm(rel - np.outer(rel @ chord / (chord @ chord), chord), axis=1)
            k = int(off.argmax())
            if off[k] > PATH_TOLERANCE_M:
                keep.add(i + 1 + k)
                stack += [(i, i + 1 + k), (i + 1 + k, j)]
        return s[sorted(keep)]


@functools.cache
def other_track_offsets() -> tuple[np.ndarray, np.ndarray]:
    """(arclength on this track, how far left of it the other track's centre is), from
    centerline_other.json, whose points carry s_main, this track's arclength beside them. Empty
    when that file is not there, and the kit then keeps the other track at OTHER_TRACK."""
    if not OTHER_CENTERLINE.exists():
        return np.zeros(0), np.zeros(0)
    pts = np.array(json.loads(OTHER_CENTERLINE.read_text())["points"])  # s, east, north, up, s_main
    pts = pts[np.argsort(pts[:, 4])]
    track = Track.load()
    lefts = np.array([track.frame(float(s))[1][:2] for s in pts[:, 4]])
    return pts[:, 4], np.einsum("ij,ij->i", pts[:, 1:3] - track.pos(pts[:, 4])[:, :2], lefts)


BESIDE: list[np.ndarray] = []  # (s_main, left) from set_other_track, used instead of centerline_other.json


def set_other_track(main: "Track", path: Path) -> None:
    """Measure other_track_left against `main` from `path` (points [s, east, north, up, s_main],
    s_main on `main`), for a line other than San Francisco's (the Red Line, the Transbay Tube)."""
    pts = np.array(json.loads(path.read_text())["points"])
    pts = pts[np.argsort(pts[:, 4])]
    pts = pts[(pts[:, 4] >= main.s[0]) & (pts[:, 4] <= main.s[-1])]
    t = main.pos(np.minimum(pts[:, 4] + 1, main.s[-1])) - main.pos(np.maximum(pts[:, 4] - 1, main.s[0]))
    lefts = np.column_stack([-t[:, 1], t[:, 0]]) / np.hypot(t[:, 0], t[:, 1])[:, None]  # as Track.frame
    BESIDE[:] = [pts[:, 4], np.einsum("ij,ij->i", pts[:, 1:3] - main.pos(pts[:, 4])[:, :2], lefts)]


def other_track_left(s: np.ndarray | float) -> np.ndarray | float:
    """How far left of this track the other track runs at arclength s (metres)."""
    s_main, left = BESIDE or other_track_offsets()
    return np.interp(s, s_main, left) if len(s_main) else np.full_like(np.asarray(s, float), OTHER_TRACK)
