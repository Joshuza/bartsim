"""12th St Oakland City Center and 19th St Oakland, the two downtown Oakland subway stations of the
Red Line, as seen from the cab of a Richmond-bound train, built in Blender.

Both stations were built to one design (Gerald McCue & Associates, opened 1972; Wikipedia, "12th
Street Oakland City Center station" and "19th Street Oakland station"): an upper level with an
island platform between our track (C1) and the third track (CX), and a lower level under it with
the southbound track (C2). Over both is the concourse. 12th St is finished in red brick, 19th St in
blue tile. Each trackway has a white wall with a dark foot, a coloured band leaning in from the
wall top to the ceiling, and a louvred ceiling of white slats on white cross beams; a dark edge
beam with a lamp strip on its track side runs along each platform edge. The stairs, escalators, openings to the
concourse, benches, map cases and elevators are in oakland_climbs.py, the signs in oakland_signs.py.

What it makes, per station: the platform level from 20 m before the platform to 20 m past it,
with its lighting baked in, exported as assets/sf/stations/red_<name>.glb in chunks named
station_red_<key>_sNNNNN_sNNNNN (s0 and s1 in their extras) and registered in
assets/sf/models.d/station_red_<name>.json (route red). These replace the plain boxes that
blender/build_red_stations.py made for the two stations.

How to run it, through the heavy slot like every Blender job:
  python3 blender/procedural_textures.py red_12th        # and red_19th: the procedural surfaces
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \\
      --python blender/build_station_red_oakland.py -- 12th [--no-bake] [out.glb]
      # with a path, the model goes there and nothing in assets/ changes
  python3 blender/build_station_red_oakland.py           # self-check, plain Python
BAKE_ONLY=<group> and EXPORT_DIR=<dir> work as in station_kit_mission.py.

After the bake the file goes through these, in this order, each IN.glb OUT.glb with tools/lidar/.venv/bin/python:
  data/stations/platform_fit/fit.py's fitted() and pipeline/platform_body.py   the platform at BART's height, and solid
  pipeline/mend_way_boards.py
  pipeline/trim_rods.py                    rods of hanging boards end under the first beam or lamp
  pipeline/close_wall_ends.py 12th|19th    the track walls turn outward at the end walls
  pipeline/lay_oakland_third_track.py      rails on CX's bed; they go into track_red_s22000.glb
  pipeline/lay_station_signs.py, light_floor_words.py --fix, light_platform_edges.py --fix

Station frame: s along the Red Line's track (assets/sf/centerline_red.json), l metres left of the
track centre, u metres above top of rail. The platform is on the left; CX's trackway is its mirror.

Where the numbers come from:
  [CABCAM] BART's 2025 Cab Cam ride "Red Line from Millbrae to Richmond" (video yYVpPqd66FA, two
           frames a second in data/cabcam/red; 12th St stopped at f0593 to f0595, 19th St at
           f0613 to f0615). Measured with the ratio of image slopes from the vanishing point, which
           for a line at (l, u) is l / (h - u) whatever the focal length: the running rails put the
           camera on the track centre 2.75 m above the rail, then the yellow strip's outer edge
           (1.81 m) checks it. The rest of the section follows from those slopes.
  [COMMONS] Wikimedia Commons, Category:12th Street Oakland City Center station: "Richmond-bound
           train at 12th Street Oakland station, July 2018", "Red Line train at 12th Street Oakland
           City Center, May 2024", "12th Street station island platform from mezzanine, October
           2017": brick columns with a brick bench round their foot, rectangular stone floor tiles,
           openings in the island with railings, escalators between brick walls.
  [WIKI]   the Wikipedia articles above (levels, tracks, architect, materials).
  [OSM]    pipeline/red_line_stations.py: the island's far edge and the CX track.
  [SRC]    as station_kit_mission.py: ADA 705 (24 in warning strip), BART's platform edge.
  [GUESS]  not visible from the cab or in the photos; chosen to look plausible.
"""
from __future__ import annotations

import json
import math
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

import numpy as np


sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import oakland_climbs as W  # noqa: E402  the ways up and down
import oakland_signs as S  # noqa: E402
import red_line_stations as rls  # noqa: E402
import wall_names  # noqa: E402
from oakland_climbs import BEAM_BOTTOM, BRICK_TILE, C2_L, C2_U, CEIL, PLAT  # noqa: E402

try:
    import bpy  # noqa: F401
    import station_concourse as C  # noqa: E402
    import station_details as D  # noqa: E402
    import station_kit as K  # noqa: E402
except ImportError:  # the self-check runs in plain Python
    bpy = None

ROOT = Path(__file__).resolve().parent.parent
CENTERLINE = ROOT / "assets" / "sf" / "centerline_red.json"
BOX_M = 20.0  # [KIT] the tunnel kit leaves the platform plus 20 m each end (tunnel_common.STATION_BOX_M)
FT = 0.3048

# ---------------------------------------------------------------- cross-section, both stations [CABCAM f0594, f0614]
FLOOR = -0.43  # [KIT] 1 cm under the track model's slab top, as every station
WALL = -1.89  # [CABCAM] slopes fit any wall on the same lines of sight; the 8 in capitals of its name plates put it here
BASE_U = 0.77  # top of the dark foot of the wall (slope 0.954)
WALL_TOP = 3.25  # white wall meets the band (slopes 3.6 to 4.3); the white is 2.5 m high, 2.4 against the plates' capitals
# CEIL 4.70, the louvre's slats: [GUESS] from the cross beams' ends meeting the edge beam; BEAM_BOTTOM 4.40, the beams' underside
BAND_TOP_L = -1.27  # the band's top edge, slope 0.65 at the ceiling's height: the band leans in about 23 degrees
BEAM_PITCH = 4.6  # [GUESS] cross beams; their rows in the frame could not be told apart well enough to fit
BEAM_W = 0.30  # [GUESS]
EDGE_BEAM_L, EDGE_BEAM_U = rls.EDGE_M, 3.67  # edge beam's face over the platform edge, its foot (slope 1.81)
EDGE_BEAM_IN = 2.25  # [GUESS] its depth into the platform
# PLAT 1.07, the platform's top: [SRC] as west_oakland_hall.PLAT
EDGE, COPING, TACTILE_IN = rls.EDGE_M, 1.81, 1.81 + 24 * 0.0254  # [OSM] edge; [CABCAM] strip's outer edge; [SRC] ADA 705
FACE_BOT, RECESS = 0.75, 2.30  # [GUESS] platform edge face and the refuge under it, as the Mission stations
DOOR_TILE = 1.07  # [SRC] as station_kit_mission
FLOOR_TILE = (0.30, 0.60)  # [COMMONS] stone tiles twice as long across the platform as along it
LOUVRE_TILE = (1.2, 1.2)  # proc_red_oakland: eight slats of 0.15 m
STRIP_L, STRIP_U = (1.51, 1.63), (4.07, 4.13)  # [CABCAM f0594, f0614] the lamp strip on the edge beam's track side: the line at (1.57, 4.10) lies on it in both
STRIP_POINTS = 5  # bake lamps of the strip in each run between two cross beams
STRIP_OFF = 0.30  # its bake lamps stand this far off the beam: nearer, they burn a white stripe into its face
TROFFER_L = (2.60, 3.0)  # [CABCAM f0614] transverse lamps over the platform, from l 2.6 inward; [GUESS] each run's ends


BOX_AFTER = ("19th",)  # the tunnel past the north end is a square box [CABCAM, 308.5 to 313.5 s]
LIP = 0.01  # the openings are this much smaller than the box all round and hide its edges
C2_BEND = ((22883.0, 0.0), (22898.0, -0.04), (22914.0, -0.17), (22929.0, -0.47))  # (s, metres off C2_L), from assets/sf/centerline_red_other.json
C2_DRIFT = -0.47  # the lower track bends this far off C2_L by the north headwall (climbs_1215/oak_offset.py)


def box_opening(tk: dict, lower: bool = False) -> tuple[float, float, float]:
    """(l from, l to, top) of the opening to the tunnel kit's box, on the lower level in C2's frame: its walkway is on the platform's
    side too. Toward the trackway wall the opening ends at the wall: past it a train would look in behind it."""
    off = C2_DRIFT if lower else 0.0
    return max(off + tk["BOX_RIGHT"] + LIP, off + WALL + 0.05), off + tk["BOX_LEFT"] - LIP, tk["BOX_TOP"] - LIP


def follow_c2(st, objects) -> None:
    """Moves the lower trackway's wall, and what hangs on it, out with the track north of 19th Street."""
    for o in objects:
        if o.type != "MESH" or "headwall" in o.name:
            continue
        back = o.matrix_basis.inverted()
        for v in o.data.vertices:
            at = o.matrix_basis @ v.co
            if at.y < WALL + 0.12 and at.x > st.x(C2_BEND[0][0]):
                at.y += float(np.interp(at.x + st.s0, *zip(*C2_BEND)))
                v.co = back @ at


def slanted(walk, by: float):
    """The walkway box with its track side moved over by `by` at its far end, to meet the tunnel's walkway."""
    far, near = max(v.co.x for v in walk.data.vertices), min(v.co.y for v in walk.data.vertices)
    for v in walk.data.vertices:
        if v.co.x > far - 0.01 and v.co.y < near + 0.01:
            v.co.y += by
    return walk


def island_centre(name: str) -> float:
    """[OSM] the island's middle: CX mirrors our track about it."""
    l0, l1 = rls.STATIONS[name]["platforms"][0]
    return (l0 + l1) / 2


@dataclass(frozen=True)
class Layout:
    key: str  # data/stations/<key>/ (tex_proc, bake), blender/proc_<key>.py
    name: str  # as in centerline_red.json and the simulator
    glb: str  # assets/sf/stations/<glb>.glb, models.d/station_<glb>.json (the names build_red_stations.py used)
    brick: bool  # 12th St: red brick and dark bars; 19th St: blue tile and glass
    posters: tuple  # the groups of advert cases on each trackway wall: (middle, metres past the stopped camera; how many cases)
    extras: dict = field(default_factory=dict)

    @property
    def station(self) -> dict:
        data = json.loads(CENTERLINE.read_text())
        return next(st for st in data["stations"] if st["name"] == self.name)

    @property
    def plat(self) -> tuple[float, float]:
        st = self.station
        return st["s_platform_start"], st["s_platform_end"]

    @property
    def gap(self) -> tuple[float, float]:
        p0, p1 = self.plat
        return p0 - BOX_M, p1 + BOX_M

    @property
    def centre(self) -> float:
        return island_centre(self.name)

    @property
    def short(self) -> str:
        return "12th" if self.brick else "19th"

    @property
    def climbs(self) -> "W.Climbs":
        return W.CLIMBS[self.short]

    @property
    def cam_s(self) -> float:
        """[CABCAM] where the Cab Cam stops: 5.5 m before the railing of the last bank's well (its foot is 75 px
        under the vanishing point at both stations)."""
        return W.at(self.climbs.banks[-1], W.WELL_X) - 5.5

    @property
    def lower_back(self) -> float:
        """The lower platform's wall behind its climbs, in C2's frame: under the island's middle, where the long
        escalators come down."""
        return self.centre - C2_L

    @property
    def data(self) -> Path:
        return ROOT / "data" / "stations" / self.key

    def chunks(self) -> list[float]:
        a, b = self.gap
        n = 6
        return [a + (b - a) * k / n for k in range(n + 1)]


# the lower level: track C2, southbound trains, a side platform on their right (Wikipedia; [COMMONS] "Lower
# platform at 12th Street - Oakland City Center, July 2017": the same white wall, band and louvre as upstairs,
# a brick back wall with stairs coming down it). Its cross-section is the upper level's moved by (C2_L, C2_U).
# C2_L -3.07: [OSM] C2's centre line right of ours at both stations (assets/sf/centerline_red_other.json). C2_U -5.5: [GUESS] one
# level down, the line's own estimate of 5.5 m a level (centerline_red.json elevation_source)
# [CABCAM red_south f0285, f0267] the brick wall beside the stopped train is 5.2 m from the track's middle (its foot falls
# 0.32 as fast as it runs out from the vanishing point); 9 m ahead it steps back, where a stair comes down
LOWER_NEAR = 5.20
# [CABCAM f0590, f0607] black-framed advert cases of two posters on the trackway wall, blurred as the train passes. Counted frame by
# frame as the train brakes (data/stations/signs_1215/slit_12_19.py): three groups at each station, with bare wall and the name
# plates between them, and each group where one plate or more is missing from the even row
AD_W, AD_U, AD_PITCH = 3.63, (1.43, 2.915), 5.2  # size read against the wall's height; from one case to the next in a group
AD_SLOTS, AD_PX = 4, round(1024 * (AD_U[1] - AD_U[0]) / AD_W)  # proc_red_oakland: pairs of posters stacked in ads.jpg

LAYOUTS = {
    "12th": Layout("red_12th", "12th Street / Oakland City Center", "red_12th_street_oakland_city_center", True, ((-54.4, 4), (-24.4, 3), (-4.4, 2)),
                   # [CABCAM f0594] fitted in scene light together with proc_red_12th.PAINT. The strip on the edge beam
                   # is dark there and in every Commons photo from 2018 to 2025; its bake lamps stand for the light that reaches
                   # the trackway from elsewhere [GUESS]: without them the wall would have to be painted whiter than white
                   extras={"troffer_w": 102.0, "strip_w": 40.0, "end_w": 60.0, "strip_dark": True}),
    "19th": Layout("red_19th", "19th Street Oakland", "red_19th_street_oakland", False, ((-114.8, 3), (-91.6, 3), (-56.8, 3)),
                   # [CABCAM f0614] fitted in scene light together with proc_red_19th.PAINT
                   extras={"troffer_w": 78.0, "strip_w": 67.0, "end_w": 54.0}),
}


def log(*a: object) -> None:
    print("[red_oakland]", *a, flush=True)


# ================================================================ materials

def materials(L: Layout) -> SimpleNamespace:
    """Every material; the colours come from the procedural images (blender/proc_<key>.py)."""
    t = L.data / "tex_proc"
    m = K.material
    return SimpleNamespace(
        wall=m("wall_white", (0.62, 0.64, 0.66), 0.8, tex=t / "wall.jpg"),  # [CABCAM] pale grey-white painted concrete
        base=m("wall_foot", (0.10, 0.10, 0.10), 0.9, tex=t / "base.jpg"),  # [CABCAM] the dark foot of the wall
        band=m("band", (0.35, 0.12, 0.08), 0.7, tex=t / "band.jpg"),  # [CABCAM] red-brown at 12th, blue at 19th
        louvre=m("louvre", (0.6, 0.6, 0.58), 0.7, tex=t / "louvre.jpg"),  # [CABCAM] white slats, dark between
        beam=m("cross_beam", (0.7, 0.7, 0.68), 0.7, tex=t / "beam.jpg"),
        edge_beam=m("edge_beam", (0.05, 0.04, 0.04), 0.6, tex=t / "edge_beam.jpg"),  # [CABCAM] near black
        # [PHOTO] the beam's underside and platform side are dark metal: brown at 12th St (July 2018, August 2025), grey at 19th St (March
        # 2018, April 2024). In the Cab Cam they look tan, in the light of the platform
        soffit=m("beam_soffit", {"12th": (0.075, 0.060, 0.050), "19th": (0.080, 0.081, 0.085)}[L.short], 0.35),
        floor=m("stone_floor", (0.6, 0.58, 0.5), 0.06, tex=t / "floor.jpg", ior=1.6),  # [CABCAM][COMMONS] stone, polished: the rider photos show the lamps in it
        coping=m("coping", (0.6, 0.58, 0.48), 0.5, tex=t / "coping.jpg"),
        yellow=m("tactile_yellow", (0.85, 0.65, 0.05), 0.5, tex=t / "tactile.jpg"),
        door=m("door_tile", (0.2, 0.2, 0.2), 0.5, tex=t / "door_tile.jpg"),
        edge=m("platform_edge", (0.4, 0.4, 0.38), 0.8, tex=t / "concrete.jpg"),
        trackbed=m("trackbed", (0.4, 0.4, 0.36), 0.9, tex=D.bed_picture({"12th": 166, "19th": 115}[L.short])),  # [CABCAM] the subway's brown bed
        concrete=m("concrete", (0.4, 0.4, 0.38), 0.9, tex=t / "concrete.jpg"),
        # [WIKI][COMMONS] brick at 12th St. At 19th St glazed blue tile: a little gloss, but at 0.3 a lamp showed as a
        # white blotch on the stair wall
        enclosure=m("enclosure", (0.4, 0.2, 0.12), {"12th": 0.8, "19th": 0.5}[L.short], tex=t / "enclosure.jpg",
                    ior=1.5 if L.short == "19th" else None),
        dark=m("dark", (0.05, 0.05, 0.05), 0.95),
        steel=m("steel", (0.55, 0.56, 0.57), 0.35, 0.8),
        stair=m("stair", (0.42, 0.40, 0.37), 0.8),
        glass=m("esc_glass", (0.6, 0.7, 0.7), 0.05, alpha=0.25, double=True),
        blue=m("sign_blue", (0.01, 0.10, 0.36), 0.5, emit=0.4),
        rail=m("railing", (0.20, 0.18, 0.15), 0.5, 0.6) if L.brick else m("glass", (0.6, 0.7, 0.7), 0.05, alpha=0.25, double=True),
        handrail=m("handrail", (0.55, 0.56, 0.58), 0.35, 0.8),
        strut=m("strut_galvanised", (0.50, 0.50, 0.48), 0.6, 0.5),
        conduit=m("conduit", (0.33, 0.35, 0.38), 0.5),
        lamp=m("lamp", (1.0, 0.97, 0.92), 0.5, emit=2.0),
        sign=m("sign_white", (0.92, 0.93, 0.94), 0.5, emit=0.8),
        ink=m("sign_ink", (0.02, 0.02, 0.03), 0.95),  # [PHOTO] 12th_st 10: near black
        plate_ink=m("plate_ink", wall_names.ink(S.STATION[L.short]), 0.95),
        **S.materials(m),
        led=m("led_red", (1.0, 0.08, 0.03), 0.5, emit=2.0),
        trim=m("black_trim", (0.03, 0.03, 0.03), 0.5),
        ads=m("adverts", (1, 1, 1), 0.4, tex=t / "ads.jpg", emit=0.35),  # [DRAWN] station_posters_drawn.py
        cases=m("map_cases", (1, 1, 1), 0.4, tex=t / "cases.jpg", emit=0.35),  # [DRAWN] station_map_drawn.py and posters
        # [FILM] the concourse's balcony edges: bare concrete at 12th St, yellow paint at 19th St
        # [PHOTO 2018 to 2024] the rims of the openings, the stair cheeks and the landings are pale concrete at both stations; at
        # 19th St only the stair nosings are yellow
        void=m("balcony_edge", (0.62, 0.60, 0.54), 0.7, tex=t / "beam.jpg"),
    )


# ================================================================ geometry

def trackway(st, M, L: Layout, both=None, c: float | None = None, tag: str = "") -> None:
    """Both trackways, a to b: wall, foot, band, louvre and cross beams, conduits, bed, platform edge.
    both: what to do with each piece (by default mirror it to CX's side); c: where the louvre and
    beams end (by default the island's middle); tag: added to the names (the lower level's)."""
    both = both or (lambda o: K.mirrored(st, o))
    a, b = L.gap
    cab, c = (0.0, 2.0), L.centre if c is None else c
    both(K.sweep(st, f"wall_foot{tag}", [(WALL, FLOOR), (WALL, BASE_U)], a, b, M.base, cab, tile=(4.0, 1.0)))
    both(K.sweep(st, f"wall{tag}", [(WALL, BASE_U), (WALL, WALL_TOP)], a, b, M.wall, cab, tile=({"12th": 4.0, "19th": 2.44}[L.short], 3.0)))  # proc_red_oakland PANEL_M
    both(K.sweep(st, f"band{tag}", [(WALL, WALL_TOP), (BAND_TOP_L, CEIL)], a, b, M.band, cab, tile=(2.44, 1.58)))
    both(K.sweep(st, f"louvre{tag}", [(BAND_TOP_L, CEIL), (c, CEIL)], a, b, M.louvre, cab, tile=LOUVRE_TILE))
    first = a + BEAM_PITCH / 2
    beam = K.prism(st, f"cross_beams{tag}", [(BAND_TOP_L, BEAM_BOTTOM), (c, BEAM_BOTTOM), (c, CEIL), (BAND_TOP_L, CEIL)],
                   (first - BEAM_W / 2, first + BEAM_W / 2), M.beam, tile=(1.0, 1.0))
    both(K.array(beam, int((b - first) / BEAM_PITCH) + 1, BEAM_PITCH))
    # [CABCAM f0594, f0614] conduits along the band's top, on trapeze hangers from the ceiling
    for piece in D.trapeze_conduits(st, f"track_conduit{tag}", (a, b), (BAND_TOP_L + 0.05, BAND_TOP_L + 0.65), CEIL, 4.30,
                                    (BAND_TOP_L + 0.2, BAND_TOP_L + 0.35, BAND_TOP_L + 0.5), M.conduit, M.strut, pitch=BEAM_PITCH):
        both(piece)
    both(D.trackbed(st, f"track_floor{tag}", (a, b), (WALL, RECESS), FLOOR, M.trackbed, picture=True))
    p0, p1 = L.plat
    both(D.coping(st, f"edge_face{tag}", (p0, p1), EDGE, PLAT, FACE_BOT, M.edge, cab))
    both(K.sweep(st, f"edge_underside{tag}", [(EDGE + 0.03, FACE_BOT), (RECESS, FACE_BOT)], p0, p1, M.dark, (1.9, 0.0)))
    both(K.sweep(st, f"refuge_wall{tag}", [(RECESS, FACE_BOT), (RECESS, FLOOR)], p0, p1, M.dark, cab))


def edge_beam(st, M, L: Layout, both=None, tag: str = "") -> None:
    """The edge beam over each platform edge, with the lamp strip on its track side."""
    both = both or (lambda o: K.mirrored(st, o))
    p0, p1 = L.plat
    both(K.sweep(st, f"edge_beam{tag}", [(EDGE_BEAM_L, CEIL), (EDGE_BEAM_L, EDGE_BEAM_U)], p0 - 0.3, p1 + 0.3, M.edge_beam, (0.0, 2.0), tile=(3.0, 1.0)))
    both(K.sweep(st, f"edge_soffit{tag}", [(EDGE_BEAM_L, EDGE_BEAM_U), (EDGE_BEAM_IN, EDGE_BEAM_U), (EDGE_BEAM_IN, BEAM_BOTTOM)], p0 - 0.3, p1 + 0.3, M.soffit, (2.5, 2.0)))
    dark = L.extras.get("strip_dark", False)
    (l0, l1), (u0, u1) = STRIP_L, STRIP_U  # a sweep, since one box this long would be drawn straight through the curve
    both(K.sweep(st, f"edge_strip{tag}", [(l1, u1), (l0, u1), (l0, u0), (l1, u0)], p0, p1, M.dark if dark else M.lamp, (0.0, 2.0), crisp=not dark))
    for end, s0, s1 in (("in", p0 - 0.3, p0), ("out", p1, p1 + 0.3)):  # close the beam's ends
        both(K.box(st, f"edge_beam_end{tag}_{end}", (s0, s1), (EDGE_BEAM_L, EDGE_BEAM_IN), (EDGE_BEAM_U, CEIL), M.edge_beam))


def platform(st, M, L: Layout) -> None:
    """Floor, coping, warning strip with the door marks; the openings are cut later (oakland_climbs.cut_boxes)."""
    both = lambda o: K.mirrored(st, o)
    p0, p1 = L.plat
    c, hall = L.centre, (L.centre, 2.5)
    both(K.sweep(st, "floor", [(c, PLAT), (TACTILE_IN, PLAT)], p0, p1, M.floor, hall, tile=FLOOR_TILE))
    both(K.sweep(st, "coping", [(COPING, PLAT), (EDGE, PLAT)], p0, p1, M.coping, hall, tile=(0.6, 0.15)))
    stop = st_stop(L)
    for piece in D.boarding_marks(st, "tactile", L.name, (p0, p1), DOOR_TILE, TACTILE_IN, COPING, PLAT, M.yellow, M.door, hall,
                                  stop=stop):
        both(piece)


def st_stop(L: Layout) -> float:
    """Where the door marks are laid out from: a 10-car train's nose at the platform end, as D.door_marks."""
    return L.plat[1]


def troffer_rows(L: Layout) -> list[float]:
    """s of each run of lamps across the platform: midway between cross beams."""
    p0, p1 = L.plat
    a = L.gap[0] + BEAM_PITCH
    first = a + math.ceil((p0 + 1.0 - a) / BEAM_PITCH) * BEAM_PITCH
    return [first + k * BEAM_PITCH for k in range(int((p1 - 1.0 - first) / BEAM_PITCH) + 1)]


def ceiling_lamps(st, M, L: Layout, both=None, far: float | None = None, tag: str = "") -> None:
    """[CABCAM f0594, f0614; COMMONS] the platform's louvre and beams are the trackway's (one sweep spans
    both); between each pair of cross beams a run of lamps across the platform, to far."""
    both = both or (lambda o: K.mirrored(st, o))
    far = L.centre if far is None else far
    rows = troffer_rows(L)
    lamp = K.box(st, f"troffer{tag}", (rows[0] - 0.08, rows[0] + 0.08), (TROFFER_L[0], far - 0.3), (CEIL - 0.12, CEIL - 0.04), M.lamp, crisp=True)
    both(K.array(lamp, len(rows), BEAM_PITCH))


def advert_s(L: Layout) -> list[float]:
    """Middles of the advert cases along each trackway wall, group by group."""
    return [L.cam_s + middle + (k - (n - 1) / 2) * AD_PITCH for middle, n in L.posters for k in range(n)]


def plate_s(L: Layout, posters: bool = True) -> list[float]:
    """Middles of the name plates along a trackway wall, with the posters or without (the lower level's)."""
    return S.plate_places(L.short, L.cam_s, L.plat, advert_s(L) if posters else [])


def adverts(st, M, L: Layout) -> None:
    half, (u0, u1) = AD_W / 2, AD_U
    for i, s in enumerate(advert_s(L)):
        K.mirrored(st, K.box(st, f"ad_case_{i}", (s - half - 0.12, s + half + 0.12), (WALL, WALL + 0.07), (u0 - 0.12, u1 + 0.12), M.trim, drop="y-"))
        for side, (l, d) in enumerate(((WALL + 0.075, -1), (2 * L.centre - WALL - 0.075, 1))):
            k = (i + 2 * side) % AD_SLOTS
            K.picture(st, f"ad_{i}_{side}", (st.x(s - d * half), l, u1), (d * AD_W, 0, 0), (0, 0, u0 - u1), M.ads,
                      uv=(0.0, 1 - (k + 1) / AD_SLOTS, 1.0, 1 - k / AD_SLOTS))


def arrival_board(st, M, name: str, s: float, l: tuple[float, float], top: float) -> None:
    """One red arrival board, its lit face l[0] to l[1], on two rods from top."""
    K.box(st, f"{name}_body", (s - 0.09, s + 0.09), (l[0] - 0.1, l[1] + 0.1), (3.45, 3.95), M.trim)
    K.box(st, f"{name}_face", (s - 0.10, s - 0.09), l, (3.55, 3.85), M.led, crisp=True)
    for k, at in enumerate((l[0] + 0.2, l[1] - 0.2)):
        K.cylinder(st, f"{name}_rod_{k}", s, at, (3.95, top), 0.014, M.trim, 6)


def arrival_boards(st, M, L: Layout) -> None:
    """[FILM][COMMONS May 2024] the red arrival boards over the upper platform."""
    c = L.centre
    for i, s in enumerate(L.climbs.boards):
        for side, l in enumerate(((2.75, 4.25), (2 * c - 4.25, 2 * c - 2.75))):
            arrival_board(st, M, f"led_{i}_{side}", s, l, BEAM_BOTTOM)


def lower_arrival_boards(st, M, L: Layout) -> None:
    """[COMMONS] the same boards in a row over the lower platform (12th St July 2017, July 2018 and August 2025; 19th St
    December 2017, July 2018 and April 2024), in C2's frame."""
    for i, s in enumerate(S.lower_arrivals(L.climbs, L.plat)):
        arrival_board(st, M, f"led_c2_{i}", s, (2.75, 4.25), CEIL)


def front_walls(L: Layout) -> list[tuple[float, float]]:
    """The s ranges of the lower platform's front wall, from one way up to the next and to both ends."""
    a, b = L.gap
    marks = [a] + [x for r0, r1, _ in W.recesses(L.climbs) for x in (r0, r1)] + [b]
    return list(zip(marks[::2], marks[1::2]))


def recesses(st, M, L: Layout) -> None:
    """The lower platform's brick front wall, with an opening before each way up, and the walls inside those.
    A zigzag stair goes on through the back wall at its half landing."""
    a, b = L.gap
    back, landing = L.lower_back, PLAT + 16 * -C2_U / W.DOWN_RISERS  # in C2's frame
    rooms = W.recesses(L.climbs)
    for i, (s0, s1) in enumerate(front_walls(L)):  # sweeps, cut every 10 m for the chunks
        K.sweep(st, f"back_wall_c2_{i}", [(LOWER_NEAR, FLOOR), (LOWER_NEAR, CEIL)], s0, s1, M.enclosure, (TACTILE_IN, 2.5), tile=BRICK_TILE, s_origin=a)
    for i, (r0, r1, way) in enumerate(rooms):
        parts = [(r0, r1, CEIL)] if way is None else [(r0, way[0], CEIL), (*way, landing), (way[1], r1, CEIL)]
        for j, (s0, s1, top) in enumerate(p for p in parts if p[1] - p[0] > 0.01):
            K.sweep(st, f"recess_c2_{i}_{j}", [(back, FLOOR), (back, top)], s0, s1, M.enclosure, (back - 1.0, 2.5), tile=BRICK_TILE, s_origin=a)
        for j, (s0, s1) in enumerate(((r0 - 0.3, r0), (r1, r1 + 0.3))):
            K.box(st, f"recess_c2_{i}_side_{j}", (s0, s1), (LOWER_NEAR, back), (PLAT, CEIL), M.enclosure, BRICK_TILE, drop="z-")


def lower_level(st, M, L: Layout) -> None:
    """Track C2's trackway, side platform and back wall, modelled in the upper level's frame and then
    moved down and across by (C2_L, C2_U). Southbound trains stop with their nose at the platform's
    low-s end, so the door marks are the upper level's turned end for end."""
    before = set(st.coll.objects)
    keep = lambda o: o
    p0, p1 = L.plat
    a, b = L.gap
    back = L.lower_back
    hall = (back - 1.0, 2.5)
    trackway(st, M, L, keep, c=back, tag="_c2")
    edge_beam(st, M, L, keep, tag="_c2")
    ceiling_lamps(st, M, L, keep, far=LOWER_NEAR + 0.2, tag="_c2")
    K.sweep(st, "floor_c2", [(back, PLAT), (TACTILE_IN, PLAT)], p0, p1, M.floor, hall, tile=FLOOR_TILE)
    K.sweep(st, "coping_c2", [(COPING, PLAT), (EDGE, PLAT)], p0, p1, M.coping, hall, tile=(0.6, 0.15))
    ends_, mids = D.door_marks(p1, p0, p1)
    D.middle_marks(st, "tactile_c2", [p0 + p1 - m for m in mids], TACTILE_IN, PLAT)  # [CABCAM south film stops 7 and 8]
    D.tactile_strip(st, "tactile_c2", (p0, p1), sorted(p0 + p1 - m for m in ends_), DOOR_TILE, TACTILE_IN, COPING, PLAT,
                    M.yellow, M.door, hall, TACTILE_IN - COPING)
    recesses(st, M, L)
    tk = K.tunnel_kit()
    walk_top, walk_edge = tk["WALK_TOP"], tk["WALK_EDGE"]
    for end, s0, s1, wall_s in (("in", a, p0, p0), ("out", p1, b, p1)):
        walk = K.box(st, f"walk_c2_{end}", (s0, s1), (walk_edge, back), (FLOOR, walk_top), M.concrete, (3.0, 3.0), drop="z-")
        if end == "out" and L.short in BOX_AFTER:
            slanted(walk, C2_DRIFT)
        # [CABCAM south film stops 7 and 8] an opening at the track-side corner, with the barred gate (end_gates)
        K.box(st, f"end_wall_c2_{end}", (wall_s - 0.15, wall_s + 0.15), (LOWER_GATE_SIDE, back), (walk_top, CEIL), M.concrete, (3.0, 3.0))
        K.box(st, f"end_step_c2_{end}", (wall_s - 0.15, wall_s + 0.15), (walk_edge, LOWER_GATE_SIDE), (walk_top, PLAT), M.concrete, (3.0, 3.0))
        # A dark end room behind the opening, so nothing pale shows through it (19th's north box opening)
        away = -1 if end == "in" else 1
        back_s = sorted((wall_s + away * (0.15 + END_ROOM_DEEP), wall_s + away * (0.15 + END_ROOM_DEEP + 0.05)))
        K.box(st, f"end_room_c2_{end}", tuple(back_s), (GATE_L0, LOWER_GATE_SIDE + 1.0), (walk_top - 0.01, CEIL + 0.05), M.dark)
    end_gates(st, M, L, LOWER_GATE_SIDE, ("in", "out"), tag="_c2", mirror=False)
    for end, s in (("in", a + 0.25), ("out", b - 0.25)):  # C2's bore: the kit's, on a southbound train's left
        K.headwall(st, tk, f"headwall_c2_{end}", s, (WALL - 0.9, back + 0.3), (FLOOR - 0.2, CEIL + 0.3), M.concrete,
                   centre=(-tk["BORE_LEFT"], tk["BORE_UP"]), square=box_opening(tk, True) if end == "out" and L.short in BOX_AFTER else None)
    walls = [w for w in front_walls(L)[2:-1:2] if w[1] - w[0] > 4.0]  # [CABCAM red_south f0285]
    S.lower(st, M, L.climbs, L.short, WALL, LOWER_NEAR, walls, L.plat, plate_s(L, posters=False))
    lower_arrival_boards(st, M, L)
    if L.short in BOX_AFTER:
        follow_c2(st, set(st.coll.objects) - before)
    for o in set(st.coll.objects) - before:
        if o.type in ("MESH", "CURVE", "FONT") or o.get("helper"):
            o.location = (o.location[0], o.location[1] + C2_L, o.location[2] + C2_U)


def ends(st, M, L: Layout) -> None:
    """From each platform end to the headwall: the walkway at the bore's height, a side wall, the
    platform's end wall, and the headwall with our bore (and CX's) through it."""
    both = lambda o: K.mirrored(st, o)
    tk = K.tunnel_kit()
    a, b = L.gap
    p0, p1 = L.plat
    walk_top, walk_edge = tk["WALK_TOP"], tk["WALK_EDGE"]
    side = 3.0  # [GUESS] the box narrows to the bore's width past the platform
    for tag, s0, s1, wall_s in (("in", a, p0, p0), ("out", p1, b, p1)):
        both(K.box(st, f"walk_{tag}", (s0, s1), (walk_edge, side), (FLOOR, walk_top), M.concrete, (3.0, 3.0), drop="z-"))
        both(K.box(st, f"side_{tag}", (s0, s1), (side, side + 0.3), (walk_top, CEIL), M.concrete, (3.0, 3.0)))
        # [CABCAM] the end wall stops 2 cm short of the box's side wall (not in its plane, which flickered); the opening between it and the platform edge has a barred gate
        both(K.box(st, f"end_wall_{tag}", (wall_s - 0.15, wall_s + 0.15), (side - 0.02, L.centre), (PLAT, CEIL), M.enclosure, BRICK_TILE))  # [FILM]
        both(K.box(st, f"end_step_{tag}", (wall_s - 0.15, wall_s + 0.15), (walk_edge, side), (walk_top, PLAT), M.concrete, (3.0, 3.0)))
    end_gates(st, M, L, side, GATE_PLATE[L.short])
    for tag, s, sign in (("in", a + 0.25, 1), ("out", b - 0.25, -1)):
        both(K.headwall(st, tk, f"headwall_{tag}", s, (WALL - 0.9, L.centre), (FLOOR - 0.2, CEIL + 0.3), M.concrete,
                        square=box_opening(tk) if tag == "out" and L.short in BOX_AFTER else None))
        # CX runs on in a bore the line's model does not have: a dark plate behind its opening
        plate = sorted((s - sign * 0.22, s - sign * 0.24))  # just outside the headwall (0.4 m thick about s)
        K.box(st, f"cx_dark_{tag}", tuple(plate), (L.centre, 2 * L.centre - WALL + 0.9), (FLOOR - 0.2, CEIL + 0.3), M.dark)


GATE_L0 = COPING  # The gate's track-side tube on the coping line; 7.5 cm in from this edge (1.66) it stood 3 cm from the cars at 12th and touched them on 19th's north curve (limit 5)
GATE_PLATE = {"12th": (), "19th": ("in", "out")}  # [CABCAM north film stops 15 and 16] upper ends whose gate carries a white DANGER plate; 12th's has none
END_ROOM_DEEP = 1.2  # how far behind the lower end wall the dark end room's back stands
LOWER_GATE_SIDE = 3.0  # the lower end wall starts here; the upper level's opening reaches its side wall at 3.0 too. Both lower gates carry the plate (south film stops 7 and 8)
SAFETY_FONT = Path(__file__).resolve().parents[1] / "data" / "fonts" / "OpenSans-w700-100.ttf"  # safety and warning signs: Open Sans


def end_gates(st, M, L: Layout, side: float, plated: tuple, tag: str = "", mirror: bool = True) -> None:
    """[CABCAM] the barred gate with its track-side corner cut at both ends of a platform, 1.1 m high as the downtown ones,
    with the Powell gate's plate and words at the plated ends. Upper level (north film stops 15 and 16): both tracks, mirrored.
    Lower level (south film stops 7 and 8): tag "_c2", one track, moved down with the rest of lower_level."""
    import platform_end_exits as X
    gate = K.material("end_gate", (0.80, 0.80, 0.78), 0.5)  # [CABCAM] white paint
    red = K.material("end_gate_red", (0.60, 0.04, 0.03), 0.6)
    p0, p1 = L.plat
    for end, s, sign in (("in", p0, 1), ("out", p1, -1)):
        at = s + sign * 0.2  # just in front of the end wall's platform face
        for o in X.bar_gate(st, f"gate{tag}_{end}", at, GATE_L0, side - 0.05, PLAT, PLAT + 1.1, gate):
            if mirror:
                K.mirrored(st, o)
        if end not in plated:
            continue
        plate = K.box(st, f"gate_sign{tag}_{end}", (at - 0.01, at + 0.01), (GATE_L0 + 0.26, side - 0.33), (PLAT + 0.66, PLAT + 0.92), M.sign)
        if mirror:
            K.mirrored(st, plate)
        mid = (GATE_L0 + side) / 2
        for j, (line, h) in enumerate((("DANGER", 0.065), ("ELECTRIC 3RD RAIL", 0.03), ("DO NOT ENTER", 0.03))):  # worded as the Embarcadero gate
            for l in (mid, 2 * L.centre - mid) if mirror else (mid,):
                t = K.text(st, f"gate_sign_text{j}{tag}_{end}_{l:.0f}", line, h, red, font=SAFETY_FONT, crisp=True)
                t.location, t.rotation_euler = (st.x(at + sign * 0.015), l, PLAT + 0.83 - j * 0.065), (math.pi / 2, 0, sign * math.pi / 2)


# ================================================================ lights for the bake

def bake_lights(st, L: Layout) -> None:
    """Real lamps for the Cycles bake (never exported). BAKE_ONLY=<group> as station_kit_mission."""
    only = os.environ.get("BAKE_ONLY")
    on = lambda g, w: w if only in (None, g) else 0.0
    troffer_w, strip_w, end_w = on("troffers", L.extras["troffer_w"]), on("strip", L.extras["strip_w"]), on("ends", L.extras["end_w"])
    white = (1.0, 0.975, 0.94)  # [CABCAM] near-neutral fluorescent light; warmer turned the floor and walls yellow
    p0, p1 = L.plat
    c = L.centre
    lower = (C2_L + TROFFER_L[0], C2_L + LOWER_NEAR - 0.1, C2_U)  # (l from, l to, u offset) of a run of lamps
    # the strips along the edge beams light the trackway on every side (lamps that shine every way: with
    # tilted area lamps the wall was lit 1.7 times the Cab Cam and the louvre and bed half of it)
    strip = EDGE_BEAM_L - STRIP_OFF
    strips = ((strip, 0.0), (2 * c - strip, 0.0), (C2_L + strip, C2_U))
    for s in troffer_rows(L):
        reach = W.lamp_reach(L.climbs, c, s)  # upstairs the lamps stop at the climbs' walls, and there are none under an opening
        upper = () if reach is None else ((TROFFER_L[0], reach, 0.0), (2 * c - reach, 2 * c - TROFFER_L[0], 0.0))
        for k, (l0, l1, du) in enumerate((*upper, lower)):
            K.bake_lamp(st, f"L_troffer_{s:.0f}_{k}", "AREA", (st.x(s), (l0 + l1) / 2, du + CEIL - 0.14), troffer_w, white,
                        shape="RECTANGLE", size=0.16, size_y=l1 - l0)
        for k, (l, du) in enumerate(strips):
            for j in range(STRIP_POINTS):  # an even line of light: one point a run burnt a row of spots into the beam
                K.bake_lamp(st, f"L_strip_{s:.0f}_{k}_{j}", "POINT", (st.x(s + (j / STRIP_POINTS - 0.4) * BEAM_PITCH), l, du + STRIP_U[0] - 0.08),
                            strip_w / STRIP_POINTS, white, shadow_soft_size=0.15)
    a, b = L.gap
    for tag, s in (("in", (a + p0) / 2), ("out", (p1 + b) / 2)):  # [CABCAM f0597] the ends are lit, dimly
        for k, (l, u) in enumerate(((0.0, 0.0), (2 * c, 0.0), (C2_L, C2_U))):
            K.bake_lamp(st, f"L_end_{tag}_{k}", "POINT", (st.x(s), l, u + CEIL - 0.6), end_w, white, shadow_soft_size=0.5)


# ================================================================ stages

def build(L: Layout):
    K.reset_datablocks(L.key, L.name)
    a, b = L.gap
    st = K.Station(L.key, L.name, a, b, centerline=CENTERLINE)
    st.mirror.location = (0.0, L.centre, 0.0)
    M = materials(L)
    trackway(st, M, L)
    edge_beam(st, M, L)
    platform(st, M, L)
    ceiling_lamps(st, M, L)
    lower_level(st, M, L)
    W.hall(st, M, L.plat, L.centre, L.climbs.hall_u)
    log(f"openings cut from {C.cut_openings(st, W.cut_boxes(L.climbs, L.centre))} objects")
    W.build(st, M, L.climbs, L.centre, L.plat, bars=L.brick)
    arrival_boards(st, M, L)
    S.upper(st, M, L.climbs, L.short, L.centre, WALL, EDGE_BEAM_IN, (EDGE_BEAM_U, BEAM_BOTTOM), plate_s(L))
    adverts(st, M, L)
    ends(st, M, L)
    bake_lights(st, L)
    log(f"{L.key}: modelled {len(st.coll.objects)} objects")
    return st


def texel_share(st, centre: float):
    """Lightmap texels per square metre: less for the concourse, seen only through the openings, and little for its
    floor, which nobody below can see, but for its pieces at the head of the climbs."""
    def share(c) -> float:
        u = c.z - float(st.rail_drop(c.x))
        return 1.0 if u < CEIL + 0.1 else 0.06 if abs(u - W.FLOOR_U) < 0.02 and abs(c.y - centre) > W.HALF else 0.25
    return share


def export(L: Layout, chunks: list, path: Path | None = None) -> dict:
    """path, or the folder EXPORT_DIR (a trial build with BAKE_ONLY): there instead of into the game's assets."""
    out = path or os.environ.get("EXPORT_DIR")
    glb = path or (Path(out) / f"{L.glb}.glb") if out else ROOT / "assets" / "sf" / "stations" / f"{L.glb}.glb"
    res = K.export_glb(chunks, glb, D.JPEG_QUALITY)
    K.check_built(glb)
    if not out:
        a, b = L.gap
        (ROOT / "assets" / "sf" / "models.d" / f"station_{L.glb}.json").write_text(json.dumps(
            {"url": f"sf/stations/{L.glb}.glb", "kind": "station", "route": "red", "name": L.name, "s0": round(a, 2), "s1": round(b, 2)}, indent=1) + "\n")
        assert res["triangles"] < 300_000 and res["mb"] < 40, res
    log(f"wrote {glb}: {json.dumps(res)}")
    return res


def preview(st, L: Layout) -> None:
    """EEVEE stills of the baked station for a look before the simulator has it: the upper level from
    where the Cab Cam stops, and the lower level from a southbound cab (no simulator line runs on C2 yet).
    The camera is the Cab Cam's as measured here: on the track centre, 2.75 m up, 72 degrees high."""
    from station_film import FilmCamera
    cam = K.cab_camera(st, FilmCamera(fx=540 / math.tan(math.radians(36)), cx=960.0, cy=540.0, left=0.0, up=2.75))
    show = [o for o in st.coll.all_objects]
    K.show_colour_under_light(show)
    out = L.data / "preview"
    out.mkdir(parents=True, exist_ok=True)
    with K.scene_kept(only=(L.name,)) as scene:
        try:
            scene.render.engine = "BLENDER_EEVEE"
        except TypeError:
            scene.render.engine = "BLENDER_EEVEE_NEXT"
        scene.view_settings.view_transform, scene.view_settings.look = "Standard", "None"
        K.cab_at(st, cam, L.cam_s)
        K.render_still(cam, out / "upper_stop.jpg")
        cam["film_left"], cam["film_up"] = C2_L, C2_U + 2.75
        K.cab_at(st, cam, L.plat[0] + 40.0)
        cam.rotation_euler.z += math.pi
        K.render_still(cam, out / "lower_southbound.jpg")
    log("previews in", out)


def run(argv: list[str]) -> None:
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    L = LAYOUTS[next(a for a in args if not a.startswith("--") and not a.endswith(".glb"))]
    path = next((Path(a).resolve() for a in args if a.endswith(".glb")), None)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    st = build(L)
    if "--gpu" in argv:
        from cycles_gpu import use_gpu
        use_gpu(bpy.context.scene)
    chunks = K.bake_chunks(st, L.chunks(), L.data / "bake", bake="--no-bake" not in argv, weight=texel_share(st, L.centre), min_used=0.2,
                           size=2048, samples=64, blur=3, bend=True, light_only=True, merge=True,  # the station lighting standard
                           rotate=False)  # turned islands came out 16 times squashed, so the floor went dark at every join
    export(L, chunks, path)
    if "--preview" in argv:
        preview(st, L)
    if "--save" in argv:
        K.save_blend(st, L.data / f"{L.key}.blend")


def people(L: Layout) -> None:
    """data/stations/<key>/people.json for the people on the upper island."""
    import station_open as O
    c = L.centre
    O.write_people(L.key, L.name, "island", "left", EDGE, centre=c, obstacles=W.obstacles(L.climbs, c),
                   exits=[(s, l, d, "up", kind) for s, l, d, kind in W.exits(L.climbs, c)])


def check() -> None:
    """Plain Python: the pieces fit the platform and clear the train."""
    for key, L in LAYOUTS.items():
        p0, p1 = L.plat
        stands = W.obstacles(L.climbs, L.centre)
        assert p0 + 5 < min(b[0] for b in stands) and max(b[1] for b in stands) < p1 - 5, (key, L.plat)
        assert abs(2 * L.centre - rls.STATIONS[L.name]["tracks"][0]) < 0.01, key  # CX mirrors our track
        assert L.chunks()[0] == L.gap[0] and abs(L.chunks()[-1] - L.gap[1]) < 1e-9
        print(f"{key}: platform {p0:.1f} to {p1:.1f}, island centre {L.centre:.2f}")
        people(L)
        rec = W.recesses(L.climbs)
        assert p0 + 5 < rec[0][0] and rec[-1][1] < p1 - 5, (key, rec)
        assert L.lower_back + C2_L <= L.centre + 1e-6 and CEIL + C2_U < FLOOR, key  # the lower level stays under the island
        names = plate_s(L)
        assert len(names) >= 8, (key, names)
        print(f"  {len(names)} name plates a wall, lit boards at {[round(s) for s in S.lit_places(L.climbs)]}")
        ads = advert_s(L)
        assert len(ads) == 9 and min(ads) - AD_W / 2 > p0 and max(ads) + AD_W / 2 < L.cam_s + 2.0, (key, ads)  # the stop frames show bare wall from about 4 m ahead
    # the car (3.2 m wide, 4.0 m clearance box as build_red_stations.py) clears everything over the track
    assert -WALL > 1.62 and BEAM_BOTTOM > 4.0 and EDGE_BEAM_L >= 1.62 and STRIP_U[0] - 0.02 > 4.0
    W.self_check()
    S.self_check()
    print("build_station_red_oakland self-check passed")


if __name__ == "__main__":
    if bpy is None:
        check()
    else:
        run(sys.argv)
