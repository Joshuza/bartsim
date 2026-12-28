"""Build the Red Line's new tunnels (south of Balboa Park and north of West Oakland) from the
tunnel kit and export glTF for the sim.

The kit itself (cross-sections, baked tiling textures, lights, decals, headwalls) is the San
Francisco one in blender/tunnel_*.py, used unchanged; only which kit goes where is decided here.
Its baked textures come from the cache in data/tunnel_kit/tex/, so nothing is baked and the
images are byte for byte the San Francisco ones, which the model optimizer stores once.

Which kit, from BART's 2025 Cab Cam ride "Red Line from Millbrae to Richmond" (video yYVpPqd66FA,
read one frame per video second; docs/red-line.md has the timeline):
  Peninsula (s < 0)        box: the airport extension's subway is cut-and-cover (Tutor Perini's
                           project page; the Cab Cam shows a flat roof and straight walls,
                           video s 43 to 50 and 59 to 88)
  Oakland subway           steel: ring-lined bored tunnel like San Francisco's (video s 286.5 to 291.3
                           and 299 to 301.5 show the radial ring flanges: the Oakland Wye to 12th St, and
                           12th St to 19th St). From 19th St to the mouth by MacArthur (video s 308.5 to
                           313.5) the walls and roof are flat, so it is a box there. From the
                           south mouth to s 21723 (video s 281.3 to 286.5) and for the last 65 m before
                           12th St they are flat too: that is the Oakland wye (oakland_wye.py)
  Berkeley subway          concrete: smooth pale concrete with no ring flanges in either Red Line Cab
  (Adeline portal to the   Cam (yYVpPqd66FA video s 357 to 396; 75uZBphGvhE s 55 to 87), and the
  Westbrae portal)         trainway past Downtown Berkeley's platform is a cast concrete vault (75uZBphGvhE
                           s 76). Built cut-and-cover: Berkeley Historical Society photo "BART
                           construction", Hearst St at Grove, c. 1966 to 1969, "cut and cover process"
                           (hub.catalogit.app/berkeley-historical-society-museum). The shape is
                           ASSUMED: the kit's concrete bore, the closest section it has to the
                           arched roof the Cab Cam shows
  short underpasses        box: under the freeway near MacArthur and under I-80 near Richmond
                           (shorter than SHORT_TUNNEL_M; seen at video s 345 and 436)
Tunnels come from the route's own segments (OpenStreetMap tunnel=yes). Station boxes (platform
plus 20 m each end) are left empty for the station models, as in San Francisco; the kit puts a
headwall wherever a section meets nothing. Lights go on the kit's even grid (the film's light
positions exist only in San Francisco) and the tint is the kit's typical film colour. The boxes from SFO
to just past Colma (s up to LIT_BOXES_TO_S) have a row of fittings every few metres, as the film shows.

Run headless, one part at a time (each part writes its own files):
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \
      --python blender/build_red_tunnels.py -- --part eastbay
  ... -- --part peninsula
  ... -- --part millbrae     (Millbrae to SFO, from centerline_red_millbrae.json)
  ... -- --part eastbay --track other     (the other track's bores, after the part itself)
  ... -- --part peninsula --track other   (the boxes the other and pocket tracks reach before our Colma mouth)
  ... -- --part eastbay --track wye       (the four side tunnels of the Oakland wye, oakland_wye.py)
Reads assets/sf/centerline_red.json (pipeline/build_red_line.py) and data/tunnel_kit/tex/.
Writes assets/sf/tunnels/tunnel_<part>_s<s0>_s<s1>.glb, one per stretch between stations, each
with its assets/sf/models.d/ entry, then rebuilds assets/sf/models.json.
"""
import json
import subprocess
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))  # Blender does not put the script's folder on the path
import numpy as np  # noqa: E402

import oakland_wye  # noqa: E402
import tunnel_clearance  # noqa: E402
import tunnel_layout  # noqa: E402
from tunnel_common import PIER_RIGHT, WALK_EDGE, WALK_TOP  # noqa: E402  the hall's walkway
from tunnel_common import BORE_LEFT, BORE_R, BORE_UP, BOX_LEFT, BOX_RIGHT, BOX_TOP, CHUNK_M, FLOOR, KIT_TINT, MODELS_D, ROOT, STATION_BOX_M, Track, arg, film_colour, BESIDE, type_fit, log, other_track_left, set_other_track  # noqa: E402
from tunnel_geometry import Kit, discard, mesh_co  # noqa: E402
from tunnel_parts import make_parts  # noqa: E402
from tunnel_decals import decal_material  # noqa: E402
from tunnel_materials import base_materials, flat_material, headwall_material, kit_textures, sim_material, skin_materials  # noqa: E402
from tunnel_clearance import TWIN_FROM_M  # noqa: E402
from tunnel_layout import build_all  # noqa: E402
from build_tunnels import clear_check, export_for_sim, self_check  # noqa: E402

CENTERLINE = ROOT / "assets" / "sf" / "centerline_red.json"
OLD_ROUTE_END = 20068.0  # s 0 to here is the West Oakland route, whose tunnels build_tunnels.py makes
PARTS = {"peninsula": (-1e9, 0.0), "eastbay": (OLD_ROUTE_END, 1e9), "millbrae": (-1e9, 0.0)}
# Millbrae to SFO is its own centerline in the Red Line's arclength (pipeline/build_red_millbrae.py).
# Its tunnel is cut-and-cover like the rest of the airport extension: flat roof, straight walls
# (the 2025 Cab Cam, video s 7 to 18), so kit_at gives it the box kit.
PART_CENTERLINE = {"millbrae": ROOT / "assets" / "sf" / "centerline_red_millbrae.json"}
BERKELEY_FROM_S = 27000.0  # between the last Oakland tunnel (ends s 25870) and the Adeline portal (s 27474)
# [FILM] The boxes of the airport extension (opened 2003, SFO to Colma) and of the Colma extension (1996, the three
# short boxes from s -4668 to -3631) are lit by a row of fittings every few metres (tunnel_common.LAMPS_PER_TILE):
# film 3:08 to 10:36, and 12:19 to 12:21 and 13:10 to 13:12 for the Colma boxes. In the last Colma box
# the film's lamps hang on the right wall, and that box is turned round inside (TURNED_INSIDE). Daly City's tunnel (from s -69) keeps the
# kit's lights.
LIT_BOXES_TO_S = -3500.0
SHORT_TUNNEL_M = 200.0  # covered stretches shorter than this are road underpasses, built as box
# Underpasses where the other track runs too close for a box of its own (under TWIN_FROM_M left of
# ours), so one wide box spans both tracks: under I-80 near Richmond the tracks are 4.2 to 4.6 m
# apart (centerline_red_toward_millbrae.json), and a twin box's wall would cut through its cars.
WIDE_UNDERPASSES = [(39100.0, 39250.0)]
# [FILM] Where the airport extension holds our track and the other one in one wide box, with a walkway between them
# and no wall, built with the wide kit, whose bay follows the other track out. Measured on the
# 4 fps proxy: from the San Bruno portal (3:07.5) the box is wide to 3:15, where a wall starts between the tracks
# (s -13890 at 23.5 m/s); north of San Bruno the departure (stop 5:20.5, s -11872; s -11600 at 5:42.5, so about
# 1.1 m/s2) shows the other track's bay open beside ours at 5:30 and 5:34 and single boxes from 5:38 (s -11700),
# where the other track has closed in to 5 m. The other track runs 5.0 m left of ours at the portal
# (centerline_red_toward_millbrae.json) and 11.8 to 5.5 m left north of San Bruno.
WIDE_BOXES = [(-14065.0, -13890.0), (-11840.0, -11715.0)]
# [FILM] The first box north of Colma (s -4668 to -4563; 4K film 12:19.5 to 12:21.5) is one hall over three tracks:
# ours, the other one 5 m left and the third one (yard_boxes found it 10.2 to 9.5 m left), with no walls between, no
# railing and a row of lamps on the far left wall. Built with the wide kit, the bay carried on to the third track
# (tunnel_layout.BAY_REACH): (s0, s1, the third track's metres left of ours at each end).
# The north end of the short tunnel before Daly City is such a hall too: from about s -3662 the film (frames at
# s -3655 and -3640) shows a flat roof over ours, the pocket track and the other
# one, 9.9 to 9.84 m left. Up to there the box is ours alone, with sloped top corners.
NORTH_HALL_FROM_S = -3662.0
WIDE_HALLS = [(-4668.36, -4562.68, 10.2, 9.5), (NORTH_HALL_FROM_S, -3630.0, 9.92, 9.84)]
HAUNCHED_BOXES = [(-3780.0, NORTH_HALL_FROM_S)]
# [FILM] In that box and in the hall after it our walkway, the lamps and the handrail are on the right wall and the contact
# rail is on the left (4K film 13:08 to 13:12, s -3790 to -3640), as in the open
# cut before it; the kit has them the other way round. tunnel_layout.turned_shape turns both round inside; the
# other track's box beside ours stays as it was. The contact rail: track_open_air.THIRD_LEFT_UNDER.
TURNED_INSIDE = [(-3780.0, -3630.0)]
# [FILM] and [OSM] Beside that hall the film shows two more, narrow mouths split
# by piers, for the yard tracks OSM ways 550787371 and 550787366 lay through the same box.
# Each gets a mouth in a box of its own behind the hall's left wall (tunnel_layout.YARD_HALLS): (s0, s1,
# the nearer track's metres left of ours at each end, the farther one's at each end).
YARD_HALLS = [(-4668.36, -4562.68, 16.22, 18.71, 20.57, 23.25)]
# The other track, the one the Red Line toward Millbrae drives (pipeline/build_reverse_lines.py).
# In the round bores (steel and concrete) it has its own bore (--track other), the tracks held 7.32 m apart there
# (pipeline/red_line_open.py) or, in downtown Oakland, the other one level down; in the boxes it runs in a box of its own beside ours, built
# with ours as at San Francisco's portals (tunnel_layout.TWIN_BOX: a shared wall just behind our
# left wall), wherever it is far enough over for a car to clear that wall.
OTHER_LINE = ROOT / "assets" / "sf" / "centerline_red_toward_millbrae.json"
LEG_SECOND = ROOT / "data" / "red_line" / "corridor" / "track_leg2.json"  # the leg's second track, up to a little way into its tunnel
# [CABCAM] Oakland's south mouth (video s 279 to 281) is square, with a pocket track's mouth beside ours in the same
# face and the other track's own mouth further left. So the bores start this far in, behind a piece of box that holds
# all three. The film has the other track's mouth some 25 m nearer; here all three share one face. The
# piece ends before that track starts down to its lower level (pipeline/build_reverse_lines.py level_drop).
SQUARE_MOUTHS = {21437.53: 10.0}
# Where the other track goes underground before ours does: our mouth -> the other's (our s). [LIDAR] At Oakland's south
# mouth its bed falls 3.7 percent in the open to s 21398 and is roofed from s 21402, while ours and the track between
# stay in the cut. It gets a box and a headwall of its own from there to its bore.
OWN_MOUTHS = {21437.53: 21400.0}
# [LIDAR] and [FILM] At Colma the other track is roofed before ours too: 3DEP bare earth at 0.5 m puts its cover from
# s -3833 and ours from -3778, and the ride film passes its
# mouth 1.6 s before ours. Only the piece before our mouth is its own: from there it runs in the box beside ours (TWIN_BOX).
OWN_PIECES = {-3778.54: -3833.0}
# The street over the box by Colma lies 11.2 m over the rail (USGS lidar, s -3980 to -3965), and the film shows the
# portal's concrete going up to it as one face: the road and a 0.9 m parapet.
HIGH_HEADWALLS = [(-3990.0, -3945.0, 12.1), (25630.0, 25650.0, 5.1)]
# [FILM] The face over that short box's south mouth and the other track's beside it stands about 4.5 m over the openings,
# with trees on top (4K film 13:04 to 13:08, measured against the 4.45 m openings).
HIGH_HEADWALLS += [(-3790.0, -3770.0, 9.0)]
HIGH_HEADWALLS += [(-3840.0, -3826.0, 7.8)]  # the other track's own face at -3833.1, as high as the pocket's (POCKET_FACE_TOP)
# There the hill on our right rises to the street 10 m out, and the face stopping 3 m past the box left a gap to the sky
# between it and the hill (mouth-gaps). The other track is on our left.
WIDE_HEADWALLS = [(-3990.0, -3945.0, -11.5)]
# North of MacArthur the Yellow Line's flyover tracks cross over our box's mouth with their rails about 5.75 m over ours
# (intrusions.mjs beside, side tracks 01 and 12), so that headwall stops at the box's roof, 4.45 + 0.65 m.
YARD_TRACKS = ROOT / "data" / "red_line" / "corridor" / "tracks.json"
YARD_END_M, YARD_REACH_M = 35.0, 13.0
BRIDGE_GAP_M = 60.0  # see other_sections
# From 19th Street to the mouth by MacArthur each track has a square box on its own level: (from, to), our s.
# [CABCAM] Flat walls and roof in both rides (yYVpPqd66FA video s 308.5 to 313.5, 75uZBphGvhE 125.8 to 130).
# Where the other track climbs to our level comes from pipeline/build_reverse_lines.py level_drop, [GUESS] between
# 19th Street's two levels and the mouth. [GUESS] too: the kit's sizes and its lamps 15 m apart. The walkway is on the
# left toward Richmond and on the right toward Millbrae, as at 19th Street's lower platform.
LEVEL_BOXES = [(22900.0, 23417.28)]  # the MacArthur box
# The last piece before the mouth also holds the third track beside ours (data/red_line/corridor/track_13.json). [CABCAM]
# It has a mouth of its own between the other two (75uZBphGvhE video s 125). In life it runs on to 19th Street.
THIRD_TRACK_M = 40.0

# The Berkeley subway is a cut-and-cover box, one per track. [CABCAM] Both rides (yYVpPqd66FA video s 357 to
# 396, 75uZBphGvhE s 55 to 87) show flat walls and roof from the Adeline portal to Downtown Berkeley and from about s 30690
# to the Westbrae portal, the round bore only between (docs/red-line.md, "The Berkeley subway's shape"). The kit's box has
# the walls and roof measured there. The sloped top corners are not built yet. Stations are cut out as everywhere.
BERKELEY_BOXES = [(27000.0, 29838.2), (30690.0, 32500.0)]
# [CABCAM] and [OSM] Halfway to North Berkeley the two boxes become one: in all four 2025 Cab Cam rides through it
# (Red yYVpPqd66FA video s 383.8 to 384.9 and 75uZBphGvhE about 66 s, Orange hwVf3bIWm2Q and a6C6z0BRYEM) the wall
# between the tracks drops away for about a second of the 10x film, some 200 m, and the roof runs on flat over both
# tracks, with no columns and the far wall dark. OSM lays a crossover each way there
# (ways 654069776 and 654069777, s 30788 to 30890, 'location approximate'), drawn 90 m long for our 7.32 m spacing. The hall holds both, 6 m past their ends: ASSUMED.
BERKELEY_HALLS = [(30730.0, 30950.0)]
# A car on either crossover swings through the walkway between the tracks from s 30791 to 30831 and from 30846 to 30887
# (its 1.6 m half width against the walkway's 1.67 to 2.35 m left), so there the walkway is down at the floor, stepping
# down over HALL_STEP_M at each end: ASSUMED, as BART's walkways stop at crossovers.
HALL_WALK_DOWN = (30785.0, 30893.0)
HALL_STEP_M = 2.0


def hall_walk(s: np.ndarray, left: np.ndarray, up: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """tunnel_layout's per-section shape for the hall: the walkway's top drops to the floor over HALL_WALK_DOWN."""
    a, b = HALL_WALK_DOWN
    down = np.clip(np.minimum(s - (a - HALL_STEP_M), (b + HALL_STEP_M) - s) / HALL_STEP_M, 0.0, 1.0)
    top = (np.abs(up - WALK_TOP) < 1e-6) & (left > WALK_EDGE - 1e-6) & (left < PIER_RIGHT + 1e-6)
    return np.zeros_like(s, dtype=float), np.where(top, -(WALK_TOP - FLOOR) * down, 0.0)
FACE_STEP_M = 0.3  # [GUESS] the other track's face stands this far out of ours, so that the two do not lie in one plane
BORED = ("steel", "concrete")  # one track per round bore
NO_TRACK_M = 99.0  # other_track_left where no second track is laid: further off than any wall
BORE_OUTER_R = 2.79  # pipeline/other_track.py BORE_OUTER_R: the steel bore's outside


def kit_at(s0: float, s1: float) -> str:
    """The kit for one OpenStreetMap tunnel stretch (see the header for the Cab Cam evidence)."""
    if any(a <= s0 and s1 <= b for a, b in WIDE_UNDERPASSES):
        return "wide"
    if s1 <= 0 or s1 - s0 < SHORT_TUNNEL_M:
        return "box"
    return "concrete" if s0 >= BERKELEY_FROM_S else "steel"


def red_sections(track: Track, lo: float, hi: float) -> list[dict]:
    """[{s0, s1, kit, tint, landmarks, source}] for the tunnels between lo and hi, station boxes cut out."""
    rows = [{"s0": max(g["s0"], lo), "s1": min(g["s1"], hi)} for g in track.data["segments"]
            if g["kind"] == "tunnel" and g["s1"] > lo and g["s0"] < hi]
    rows = [{**r, "kit": kit_at(r["s0"], r["s1"])} for r in rows]  # on the clipped stretch: Balboa Park's box ends at s 0
    for mouth, deep in SQUARE_MOUTHS.items():
        rows = [p for r in rows for p in ([{**r, "s1": mouth + deep, "kit": "box"}, {**r, "s0": mouth + deep}]
                                          if abs(r["s0"] - mouth) < 1.0 else [r])]
    for a, b in LEVEL_BOXES:
        rows = [p for r in rows for p in ([{**r, "s1": a}, {**r, "s0": a, "s1": b - THIRD_TRACK_M, "kit": "box", "level": True},
                                           {**r, "s0": b - THIRD_TRACK_M, "kit": "box", "level": True, "third": True}]
                                          if r["s0"] < a and abs(r["s1"] - b) < 1.0 else [r])]
    for a, b in WIDE_BOXES:
        rows = split_rows(rows, a, b, kit="wide")
    for a, b, *_ in WIDE_HALLS:
        rows = split_rows(rows, a, b, kit="wide", railing=False)
    for a, b in BERKELEY_BOXES:  # a box of its own for each track, as a bore
        rows = split_rows(rows, a, b, kit="box", own=True)
    for a, b in BERKELEY_HALLS:  # one wide box over both tracks, built with ours only (other_sections skips it)
        rows = split_rows(rows, a, b, kit="wide", own=False, hall=True, shape=hall_walk)
    rows = [p for r in rows for p in (oakland_wye.ours(r) if any(abs(r["s0"] - m - deep) < 1.0 for m, deep in SQUARE_MOUTHS.items()) else [r])]
    gaps = [(st["s_platform_start"] - STATION_BOX_M, st["s_platform_end"] + STATION_BOX_M) for st in track.data["stations"]]
    out = []
    for r in rows:
        cuts = sorted({r["s0"], r["s1"], *[v for g in gaps for v in g if r["s0"] < v < r["s1"]]})
        for a, b in zip(cuts, cuts[1:]):
            if b - a > 1.0 and not any(g0 <= (a + b) / 2 <= g1 for g0, g1 in gaps):
                fit = {("steel", True): "oakland steel", ("concrete", True): "berkeley concrete", ("box", False): "peninsula box",
                       ("wide", False): "peninsula box"}.get((r["kit"], a > 0), "east bay box" if r.get("own") or r.get("level") or r.get("hall") else "sf box" if r.get("wye") else "")
                lit = {"box": "peninsula", "wide": "peninsula_wide"}.get(r["kit"]) if fit == "peninsula box" and b <= LIT_BOXES_TO_S else None
                fit = "airport box" if lit else fit
                out.append({"s0": a, "s1": b, "kit": r["kit"], "tint": type_fit(film_colour(KIT_TINT[r["kit"]], r["kit"]), fit), "landmarks": False,
                            **{k: r[k] for k in ("level", "third", "wye", "shape", "own") if r.get(k)},
                            **({"railing": False} if r.get("railing") is False else {}),
                            **({"skin": "berkeley"} if fit == "berkeley concrete" else {}),  # its own lamp light
                            **({"skin": lit} if lit else {}),  # lamps every few metres
                            "source": f"OSM tunnel, {r['kit']} kit from the 2025 Cab Cam (build_red_tunnels.py)"})
    return out


# Millbrae station's second track leaves ours at a switch about 90 m inside the station mouth and runs out of it 4.4 m to
# our right. One box holds both, widened on its right over that track as the Oakland wye's is (oakland_wye.widened),
# with no wall between them. [CABCAM] red-south_s+060583; [OSM] way 210856124 (t2629/station_second_track.py).
STATION_SECOND = ROOT / "data" / "red_line" / "corridor" / "track_mb_station.json"


def station_switch(track: Track, sections: list[dict]) -> list[dict]:
    """The rows with the stretch over the station's second track widened on its right, and RIGHT_WALLS set for its faces."""
    pts = np.array(json.loads(STATION_SECOND.read_text())["points"])
    pts = pts[np.argsort(pts[:, 4])]
    beside = np.array([float((p[1:4] - track.pos(m)) @ track.frame(m)[1]) for p, m in zip(pts, pts[:, 4])])
    wall = lambda q: np.minimum(np.interp(q, pts[:, 4], beside) + BOX_RIGHT, BOX_RIGHT)  # noqa: E731  as far right of it as ours is of ours

    def shape(q: np.ndarray, left: np.ndarray, up: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        return np.where(left <= BOX_RIGHT + 0.15, wall(q) - BOX_RIGHT, 0.0), np.zeros_like(up)
    tunnel_layout.RIGHT_WALLS = [(float(pts[0, 4]), float(pts[-1, 4]), wall)]
    return split_rows(sections, float(pts[0, 4]) - 1.0, float(pts[-1, 4]), shape=shape)


def split_rows(rows: list[dict], a: float, b: float, **inside: object) -> list[dict]:
    """rows cut at a and b, with `inside` set on the pieces between them."""
    out = []
    for r in rows:
        cuts = sorted({r["s0"], r["s1"], *[v for v in (a, b) if r["s0"] < v < r["s1"]]})
        out += [{**r, "s0": p, "s1": q, **(inside if a <= (p + q) / 2 <= b else {})} for p, q in zip(cuts, cuts[1:])]
    return out


def cut_out(span: tuple[float, float], gaps: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """span less the gaps."""
    out = [span]
    for g0, g1 in gaps:
        out = [piece for a, b in out for piece in ((a, min(b, g0)), (max(a, g1), b)) if piece[1] - piece[0] > 0.5]
    return out


def every_metre(s0: float, s1: float) -> np.ndarray:
    """Places a metre apart from s0, and s1 itself: ending on a whole metre left a slit of up to half a metre before the
    station or the next piece."""
    return np.append(np.arange(s0, s1 - 0.01, 1.0), s1)


def stretches(s: np.ndarray, ok: np.ndarray, min_m: float = 10.0) -> list[tuple[float, float]]:
    """The runs of s (every_metre) where ok holds, at least min_m long."""
    edges = np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0]))
    return [(float(s[a]), float(s[b - 1])) for a, b in zip(edges[::2], edges[1::2]) if s[b - 1] - s[a] >= min_m]


def twin_boxes(sections: list[dict]) -> list[tuple[float, float]]:
    """Where the other track gets a box of its own beside ours: along our boxes, wherever it runs
    at least TWIN_FROM_M to the left (not where it crosses ours, at the SFO wye and in Oakland)."""
    out = []
    for r in sections:
        if r["kit"] == "box" and (r.get("third") or not r.get("level")) and not r.get("wye") and not r.get("own"):
            s = every_metre(r["s0"], r["s1"])
            out += stretches(s, other_track_left(s) >= TWIN_FROM_M)
    return out


def own_boxes(boxes: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """tunnel_layout.OWN_BOX: the boxes beside ours that hold only the third track, as the other track has its own."""
    return [(a, b) for a, b in boxes if any(abs(a - mouth) < 1.0 for mouth in OWN_MOUTHS) or any(abs(b - end) < 1.0 for _, end in LEVEL_BOXES)]


def boxes_apart(s: np.ndarray, line: Track, main: Track) -> bool:
    """Whether the other track's box stays outside ours all along s: beside it, or with its roof under our floor."""
    pts = np.array(line.data["points"])
    order = np.argsort(pts[:, 4])
    drop = main.pos(s)[:, 2] - np.interp(s, pts[order, 4], pts[order, 3])
    left = other_track_left(s)
    beside = (left + BOX_RIGHT >= BOX_LEFT) | (left + BOX_LEFT <= BOX_RIGHT)  # it is turned round (turned), so it lies as ours does
    return bool(np.all(beside | (BOX_TOP - drop <= FLOOR)))


# [LIDAR], [OSM] and [FILM] Colma's pocket track, 4.6 m left of ours, is roofed from s -3808.11 (OSM way of corridor
# track_box0; 3DEP bare earth reads cover there from about -3805), 30 m before our mouth, and from our cab the film shows
# its face and then its side wall right beside us, with an opening in it (4K film 13:07.0 to 13:08.5). The kit's box is
# too wide for the 4.5 m between the two tracks, so this box is drawn here: a thin wall on our side, a flat roof over
# to the other track's own box (OWN_PIECES), a face at its mouth, all in the portals' pale concrete.
# (s0, s1) in our arclength; its walls and roof in metres left of and over our rail.
POCKET_BOX = (-3808.11, -3778.70)  # ends on the face of our mouth, short of the box beside ours (its ceiling is level with this one)
POCKET_WALL = (2.40, 2.70)  # outside, inside: 0.7 m past our widest car (1.68 m, doors out), 0.1 m past the pocket track's
POCKET_TO = 6.96  # the other track's box (its right wall's outside)
# [FILM] Both new faces stand about 3.4 m over the 4.45 m openings, measured against the pocket face's 4.56 m width in the
# same frame (4K film 13:06.4), fluted like ours.
POCKET_CEIL, POCKET_ROOF, POCKET_FACE_TOP = BOX_TOP, BOX_TOP + 0.55, 7.8
POCKET_OPENINGS = [(-3790.0, -3788.8, 1.2, 2.5)]  # (s0, s1, bottom, top) in the wall, the one the film shows
# [FILM] The other track's box shows the pocket track a wall that goes up to the faces' tops, with a row of dark openings
# 0.9 m wide from 2.8 to 4.2 m over our rail, about 1.7 m apart, from just past its face to 3 m short of the pocket's
# (4K film 13:05.6 and 13:06.4, the camera 1 m left of our track; t2250/film4k). Its outside there is redrawn in our
# frame (side_wall): the openings are 0.3 m niches in the 0.6 m cover, dark at the back.
SIDE_WALL = (-3833.10, -3808.11)  # our s: from the other track's face to the pocket box's
SIDE_WINDOWS = (-3830.0, -3811.5, 12)  # first and last centre, how many
SIDE_WINDOW = (0.9, 2.8, 4.2, 0.3)  # wide, bottom and top over our rail, deep
SIDE_THICK_M = 0.3  # the wall over the roof, up to the faces' tops
SIDE_FIND = (6.25, 6.50)  # where (l) the cover's outside stands now, to be taken out and redrawn
SIDE_DARK = (0.035, 0.035, 0.035)  # the niches' backs (linear): the film shows them near black


def pocket_box(kit: Kit, main: Track, tint: tuple) -> list:
    """The pocket track's box (POCKET_BOX), as parts in our track's frame."""
    a, b = POCKET_BOX
    out_l, in_l = POCKET_WALL
    pale = kit.materials["headwall_pale"]
    inside = tunnel_layout.tinted(kit, kit.materials["portal"], tint)
    cuts = sorted({a, b, *[v for o in POCKET_OPENINGS for v in o[:2]]})
    parts = []
    for x, y in zip(cuts, cuts[1:]):
        ring = main.path_s(x, y)
        hole = next((o for o in POCKET_OPENINGS if o[0] <= (x + y) / 2 <= o[1]), None)
        outer = [(POCKET_TO, POCKET_ROOF), (out_l, POCKET_ROOF), (out_l, FLOOR - 0.07)]
        inner = [(in_l, FLOOR), (in_l, POCKET_CEIL), (POCKET_TO, POCKET_CEIL)]
        if hole:  # the wall above and below the opening, and its reveals
            _, _, lo, hi = hole
            outs = [[(POCKET_TO, POCKET_ROOF), (out_l, POCKET_ROOF), (out_l, hi)], [(out_l, lo), (out_l, FLOOR - 0.07)]]
            ins = [[(in_l, FLOOR), (in_l, lo)], [(in_l, hi), (in_l, POCKET_CEIL), (POCKET_TO, POCKET_CEIL)]]
            parts.append(tunnel_layout.strips(main, f"pocket_sill_{x:.0f}", ring, lambda s: [[(in_l, lo), (out_l, lo)], [(out_l, hi), (in_l, hi)]], pale, False))
            parts.append(tunnel_layout.strips(main, f"pocket_out_{x:.0f}", ring, lambda s: outs, pale, False))
            parts.append(tunnel_layout.strips(main, f"pocket_in_{x:.0f}", ring, lambda s: ins, inside, False))
        else:
            parts.append(tunnel_layout.strips(main, f"pocket_out_{x:.0f}", ring, lambda s: [outer], pale, False))
            parts.append(tunnel_layout.strips(main, f"pocket_in_{x:.0f}", ring, lambda s: [inner], inside, False))
    for s0, s1, lo, hi in POCKET_OPENINGS:  # the jambs, facing into the opening
        for s, line in ((s0, [(out_l, hi), (out_l, lo), (in_l, lo), (in_l, hi)]), (s1, [(in_l, hi), (in_l, lo), (out_l, lo), (out_l, hi)])):
            parts.append(tunnel_layout.plate(kit, main, s, [line], pale))
    face = [[(out_l, FLOOR - 0.07), (POCKET_TO, FLOOR - 0.07), (POCKET_TO, POCKET_FACE_TOP), (out_l, POCKET_FACE_TOP)],
            [(in_l, FLOOR), (POCKET_TO - 0.06, FLOOR), (POCKET_TO - 0.06, POCKET_CEIL), (in_l, POCKET_CEIL)]]
    parts.append(tunnel_layout.plate(kit, main, a, face, pale, fluted=True))
    return parts


def side_wall(kit: Kit, main: Track, obj: bpy.types.Object) -> list:
    """The other track's box's outside toward the pocket track (SIDE_WALL): takes the cover's wall out of obj and returns
    it redrawn in our track's frame with the openings (SIDE_WINDOWS) and on up to the faces' tops."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    grid = np.arange(SIDE_WALL[0] - 20.0, SIDE_WALL[1] + 20.0, 0.05)
    at = main.pos(grid)
    to_world = np.array(obj.matrix_world)

    def ours(co) -> tuple[float, float, float]:
        p = to_world[:3, :3] @ np.array(co) + to_world[:3, 3]
        i = int(np.argmin(((at[:, :2] - p[:2]) ** 2).sum(1)))
        t, left, up = main.frame(float(grid[i]))
        d = p - at[i]
        return float(grid[i] + d @ t), float(d @ left), float(d @ up)

    gone, seen = [], []
    for f in bm.faces:
        q = [ours(v.co) for v in f.verts]
        s, l, z = (np.array(c) for c in zip(*q))
        if SIDE_FIND[0] < l.min() and l.max() < SIDE_FIND[1] and s.max() - s.min() > 0.5 and np.ptp(z) > 1.0 \
                and SIDE_WALL[0] - 0.05 < s.min() < SIDE_WALL[1]:
            gone.append(f)
            seen += q
    assert gone, "no cover wall found beside the pocket track"
    s, l, z = (np.array(c) for c in zip(*seen))
    end, bottom, top = float(s.max()), float(z.min()), float(z.max())
    order = np.argsort(s)
    wall_l = lambda x: float(np.interp(x, s[order], l[order]))  # noqa: E731
    bmesh.ops.delete(bm, geom=gone, context="FACES")
    bm.to_mesh(obj.data)
    bm.free()
    pale = kit.materials["headwall_pale"]
    # the opening's back is named as a headwall, so the game lights it by day like the wall round it (sim/src/models.js DAYLIT);
    # a tunnel_* name took the lining's light and read pale from the cab
    dark = kit.materials.get("opening_dark") or kit.materials.setdefault("opening_dark", flat_material("tunnel_headwall_opening", SIDE_DARK, 0.95))
    wide, lo, hi, deep = SIDE_WINDOW
    first, last, count = SIDE_WINDOWS
    holes = [(c - wide / 2, c + wide / 2) for c in np.linspace(first, last, count)]
    cuts = sorted({SIDE_WALL[0], SIDE_WALL[1], end, *[v for h in holes for v in h]})
    parts = []
    for x, y in zip(cuts, cuts[1:]):
        ring, mid = main.path_s(x, y), (x + y) / 2
        if mid > SIDE_WALL[1]:  # inside the pocket box, under its roof: the wall as it was
            lines = lambda q: [[(wall_l(q), top), (wall_l(q), bottom)]]  # noqa: E731
        elif any(a <= mid <= b for a, b in holes):
            lines = lambda q: [[(wall_l(q) + SIDE_THICK_M, top - 0.05), (wall_l(q) + SIDE_THICK_M, POCKET_FACE_TOP), (wall_l(q), POCKET_FACE_TOP),  # noqa: E731
                                (wall_l(q), hi), (wall_l(q) + deep, hi)], [(wall_l(q) + deep, lo), (wall_l(q), lo), (wall_l(q), bottom)]]
            parts.append(tunnel_layout.strips(main, f"side_back_{x:.0f}", ring, lambda q: [[(wall_l(q) + deep, hi), (wall_l(q) + deep, lo)]], dark, False))
        else:
            lines = lambda q: [[(wall_l(q) + SIDE_THICK_M, top - 0.05), (wall_l(q) + SIDE_THICK_M, POCKET_FACE_TOP), (wall_l(q), POCKET_FACE_TOP), (wall_l(q), bottom)]]  # noqa: E731
        parts.append(tunnel_layout.strips(main, f"side_{x:.0f}", ring, lines, pale, False))
    for a, b in holes:  # the jambs, facing into the opening
        for q, line in ((a, [(0.0, hi), (0.0, lo), (deep, lo), (deep, hi)]), (b, [(deep, hi), (deep, lo), (0.0, lo), (0.0, hi)])):
            parts.append(tunnel_layout.plate(kit, main, q, [[(wall_l(q) + dl, u) for dl, u in line]], pale))
    return parts


def own_mouth_rows(sections: list[dict], to_own) -> list[dict]:
    """The other track's own box at each of OWN_MOUTHS, in its arclength, up to where its bore starts beside ours. Cut
    at our mouth: up to there it stands beside an open cut and needs an outside (tunnel_layout.cover), beyond it the
    wall it shares with the box beside ours."""
    rows = []
    for r in sections:
        for mouth, start, whole in [(m, a, True) for m, a in OWN_MOUTHS.items()] + [(m, a, False) for m, a in OWN_PIECES.items()]:
            if r["kit"] == "box" and abs(r["s0"] - mouth) < 1.0:
                for ends in ((start, r["s0"]), (r["s0"], r["s1"]))[:2 if whole else 1]:
                    o0, o1 = sorted(float(v) for v in to_own(ends))
                    rows.append({**r, "s0": o0, "s1": o1, "landmarks": False, "source": f"other track's own mouth beside {r['source']}"})
    return rows


def yard_boxes(boxes: list[tuple[float, float]]) -> list[tuple[float, float, float, float]]:
    """tunnel_layout.YARD_BOX: the boxes beside ours that a third track runs into, at either end. The sharp
    film shows three mouths in the Colma and Daly City headwalls. OSM's tracks
    (data/red_line/corridor) stop at the mouths, up to YARD_END_M short."""
    ends = []  # (our s, metres left) of both ends of every extra track
    for row in json.loads(YARD_TRACKS.read_text())["tracks"]:
        pts = np.array(json.loads((YARD_TRACKS.parent / f"{row['name']}.json").read_text())["points"])
        for s, p in ((row["s_main0"], pts[0]), (row["s_main1"], pts[-1])):
            ends.append((s, p[1:3]))
    main = Track.load(CENTERLINE)
    out = []
    for a, b in boxes:
        lefts = []
        for mouth in (a, b):
            here = [float((p - main.pos(s)[:2]) @ main.frame(s)[1][:2]) for s, p in ends if abs(s - mouth) < YARD_END_M]
            lefts.append(next((v for v in sorted(here) if TWIN_FROM_M <= v < YARD_REACH_M and abs(v - other_track_left(mouth)) > 2.0), None))
        if any(v is not None for v in lefts):
            out.append((a, b, *(v if v is not None else next(w for w in lefts if w is not None) for v in lefts)))
    return out


def apart(s: np.ndarray, line: Track, main: Track) -> np.ndarray:
    """Where the other track's bore does not show inside ours at our arclength s: no point of its
    outside (pipeline/other_track.py BORE_OUTER_R) inside our bore where it could be seen
    (tunnel_clearance.shows: under our slab is fine, which is how downtown Oakland's lower level,
    pipeline/build_reverse_lines.py level_drop, passes under ours). Each bore's centre is BORE_LEFT
    to its own track's left, which for the other track is toward ours."""
    pts = np.array(line.data["points"])
    order = np.argsort(pts[:, 4])
    drop = main.pos(s)[:, 2] - np.interp(s, pts[order, 4], pts[order, 3])
    ang = np.linspace(0, 2 * np.pi, 96, endpoint=False)
    left = (other_track_left(s) - BORE_LEFT)[:, None] + BORE_OUTER_R * np.cos(ang)
    up = (BORE_UP - drop)[:, None] + BORE_OUTER_R * np.sin(ang)
    inside = (np.hypot(left - BORE_LEFT, up - BORE_UP) < BORE_R + 0.15) & tunnel_clearance.shows(left, up)  # to our skin
    return ~inside.any(axis=1)


def other_sections(sections: list[dict], line: Track, track: Track) -> tuple[list[dict], list[tuple[float, float]]]:
    """Our bored (steel and concrete) sections carried onto the other track in its own arclength, wherever the tracks
    are far enough apart for two bores (apart; pipeline/red_line_open.py holds them apart), with its own
    mouths' boxes (own_mouth_rows), and the
    gaps (our s) bridged anyway: shorter than BRIDGE_GAP_M within one section, where the bores
    touch as the lower level dives under ours (downtown Oakland, s 21528 to 21568). There the
    other bore's skin passes just under our slab and walkway, and its lining faces away from us."""
    pts = np.array(line.data["points"])
    to_own = lambda x: np.interp(-np.asarray(x), -pts[:, 4], pts[:, 0])  # noqa: E731  s_main falls along own s
    rows, gaps = own_mouth_rows(sections, to_own), []
    wye = [r for r in sections if r.get("wye")]
    rows += oakland_wye.southbound(wye, to_own) if wye else []
    for r in sections:
        if r.get("wye"):
            continue
        if r.get("level"):
            assert boxes_apart(every_metre(r["s0"], r["s1"]), line, track), "the other track's box reaches into ours"
            o0, o1 = sorted(float(v) for v in to_own([r["s0"], r["s1"]]))
            if any(abs(r["s1"] - end) < 1.0 for _, end in LEVEL_BOXES):
                o0 -= FACE_STEP_M
            rows.append({**r, "s0": o0, "s1": o1, "landmarks": False, "source": f"other track's own box beside {r['source']}"})
        if r["kit"] not in BORED and not r.get("own"):  # Berkeley's boxes stand apart, as the bores
            continue
        s = every_metre(r["s0"], r["s1"])
        runs = stretches(s, apart(s, line, track), 20.0)
        merged = runs[:1]
        for a, b in runs[1:]:
            if a - merged[-1][1] < BRIDGE_GAP_M:
                gaps.append((merged[-1][1], a))
                merged[-1] = (merged[-1][0], b)
            else:
                merged.append((a, b))
        for a, b in merged:
            o0, o1 = sorted(float(v) for v in to_own([a, b]))
            rows.append({**r, "s0": o0, "s1": o1, "landmarks": False, "source": f"other track beside {r['source']}"})
    return sorted(rows, key=lambda r: r["s0"]), gaps


def turned(line: Track) -> tuple[Track, float]:
    """The line read from its far end, and the length its arclength is counted back from: s there is that length less s
    here. The kit's walkway is on the left, so a tunnel built along this has it on the right of the line's own trains.
    A whole number of chunks, so that the chunks are cut at the same places."""
    length = float(np.ceil(line.s[-1] / CHUNK_M) * CHUNK_M)
    back = lambda row, a, b: {**row, a: length - row[b], b: length - row[a]}  # noqa: E731
    data = {"stations": [back(r, "s_platform_start", "s_platform_end") for r in reversed(line.data["stations"])],
            "segments": [back(r, "s0", "s1") for r in reversed(line.data["segments"])]}
    return Track(length - line.s[::-1], line.xyz[::-1], data), length


def build_turned(kit: Kit, line: Track, rows: list[dict], name: str, s_main) -> list:
    """The other track's boxes with the walkway on its right."""
    if not rows:
        return []
    track, length = turned(line)
    back = [{**r, "s0": length - r["s1"], "s1": length - r["s0"]} for r in reversed(rows)]
    tunnel_layout.CUT_ON_RIGHT = True
    chunks = build_all(kit, track, back, name, lambda q: s_main(length - np.asarray(q)))
    tunnel_layout.CUT_ON_RIGHT = False
    return chunks


def wye_clear(chunks: list) -> None:
    """No part of these tunnels in the way of a train on either main track or on the four side tracks of the Oakland wye."""
    meshes = [(c.name, mesh_co(c.data) + np.array(c.location)) for c in chunks]
    lines = {**{f"side track {n}": oakland_wye.leg(n)[0] for n in oakland_wye.LEG_BOX_M},
             "our track": Track.load(CENTERLINE), "the southbound track": Track.load(OTHER_LINE)}
    found = [f"{title}: {line}" for title, t in lines.items() for line in tunnel_clearance.check(meshes, t)]
    log(f"clearance through the wye: {len(found)} problems" + "".join(f"\n  {line}" for line in found))
    assert not found, "a tunnel part stands in a train's way (see the log)"


def main() -> None:
    part = arg("--part")
    assert part in PARTS, f"--part must be one of {', '.join(PARTS)}"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    track = Track.load(PART_CENTERLINE.get(part, CENTERLINE))
    sections = red_sections(track, *PARTS[part])
    stops = [st["s_platform_start"] for st in track.data["stations"]]
    name, s_main, far = f"tunnel_{part}", None, None
    if part == "millbrae":  # its second track has a box beside ours at the mouth, dark at the end of what is modelled
        set_other_track(track, LEG_SECOND)
        deep = json.loads(LEG_SECOND.read_text())["points"][-1][4]
        BESIDE[:] = [np.concatenate([[deep - 0.01], BESIDE[0]]), np.concatenate([[NO_TRACK_M], BESIDE[1]])]  # none laid further in
        tunnel_layout.TWIN_BOX = [(deep, sections[-1]["s1"])]
        tunnel_layout.DEAD_ENDS = [deep]
        sections = station_switch(track, sections)
    else:
        set_other_track(track, OTHER_LINE)
        tunnel_layout.TWIN_BOX = twin_boxes(sections)
        tunnel_layout.YARD_BOX = yard_boxes(tunnel_layout.TWIN_BOX)
        tunnel_layout.BAY_REACH = WIDE_HALLS
        tunnel_layout.YARD_HALLS = YARD_HALLS
        tunnel_layout.HAUNCHED_BOXES = HAUNCHED_BOXES
        tunnel_layout.TURNED_INSIDE = TURNED_INSIDE if arg("--track") is None else []  # in our arclength
        tunnel_layout.OWN_BOX = own_boxes(tunnel_layout.TWIN_BOX)
        log("third tracks in the box beside ours: " + str([tuple(round(v, 1) for v in y) for y in tunnel_layout.YARD_BOX]))
        log(f"the other track's box beside ours over {sum(b - a for a, b in tunnel_layout.TWIN_BOX):.0f} m")
    tunnel_layout.HEADWALL_PORTALS = True
    tunnel_layout.OPEN_ENDS = oakland_wye.open_ends() if part == "eastbay" else []
    # The other track's own Berkeley box ends where the hall begins; our track's plate there already closes it round
    # the other track's mouth (tunnel_layout.portal_rings), so it gets no face of its own in the same plane.
    tunnel_layout.OPEN_ENDS += [v for ends in BERKELEY_HALLS for v in ends] if part == "eastbay" else []
    tunnel_layout.HIGH_HEADWALLS = HIGH_HEADWALLS
    tunnel_layout.WIDE_HEADWALLS = WIDE_HEADWALLS if arg("--track") is None else []  # our track's face only
    tunnel_layout.STACKED_RIM_M = 0.5 if part == "eastbay" else None  # the 0.6 m slab between 19th Street's levels
    if arg("--track") == "other":
        line = Track.load(OTHER_LINE)
        pts = np.array(line.data["points"])
        s_main = lambda q: np.interp(q, pts[:, 0], pts[:, 4])  # noqa: E731
        to_own = lambda q: float(np.interp(-q, -pts[:, 4], pts[:, 0]))  # noqa: E731
        for mouth, start in OWN_PIECES.items():  # its tunnel starts there, and the piece runs on into the box beside ours
            for g in line.data["segments"]:
                if abs(g["s1"] - to_own(mouth)) < 1.0:
                    g["s1"] = to_own(start)
                elif abs(g["s0"] - to_own(mouth)) < 1.0:
                    g["s0"] = to_own(start)
            tunnel_layout.OPEN_ENDS.append(mouth)
        other_rows, gaps = other_sections(sections, line, track)
        log("bridged where the bores touch: " + ", ".join(f"s {a:.0f} to {b:.0f}" for a, b in gaps))
        bored = [(x, y) for a, b in tunnel_clearance.bored_spans(sections) for x, y in cut_out((a, b), gaps)]
        far = (track, bored)
        track, sections, name = line, other_rows, f"tunnel_{part}_other"
    for kind in ("steel", "concrete", "box", "wide"):
        log(f"{kind}: {sum(r['s1'] - r['s0'] for r in sections if r['kit'] == kind):.0f} m in {sum(r['kit'] == kind for r in sections)} stretches")
    # The kit setup, as build_tunnels.main() does it.
    kit = Kit()
    base_materials(kit)
    kit.materials["fins"] = flat_material("placeholder_fins", (0.4, 0.4, 0.4), 0.6)
    make_parts(kit)
    kinds = sorted({r["kit"] for r in sections} | {r["skin"] for r in sections if "skin" in r} | {"box"})  # box also textures the headwalls
    tex = kit_textures(kit, kinds)
    for kind in kinds:
        kit.skins[kind] = skin_materials(kit, kind, tex)
    box = tex["box"]["skin"]
    kit.materials["portal"] = sim_material("tunnel_portal", box["baseao"][0], box["normal"], box["orm"], box["emitflat"][0], double_sided=True)
    kit.materials["headwall"] = headwall_material()
    # Colma to Daly City: the walls are pale concrete, and in the ride film the face at
    # s -3984 is too, a little darker and browner than the wall beside it
    # (luma 157 against 181). Plain, no panel joints.
    kit.materials["headwall_pale"] = headwall_material("tunnel_headwall_pale", "headwall_pale.jpg")
    kit.materials["headwall_fluted"] = headwall_material("tunnel_headwall_fluted", "headwall_fluted.jpg")  # pipeline/headwall_flutes.py
    tunnel_layout.PALE_HEADWALLS = [(-4780.0, 0.0)]
    kit.materials["decals"] = decal_material()
    if "steel" in kinds:
        fins = tex["steel"]["fins"]
        kit.parts["fin"].materials[0] = sim_material("tunnel_steel_fins", fins["baseao"][0], fins["normal"], fins["orm"], fins["emitao"][0], double_sided=True)
    if arg("--track") == "wye":
        box, steel = (next(r for r in sections if r.get("wye") and r["kit"] == k) for k in ("box", "steel"))
        name = f"tunnel_{part}_wye"
        chunks = oakland_wye.build_legs(kit, build_all, box, steel["tint"], name)
    else:
        turn = [r for r in sections if s_main and (r.get("level") or r.get("turned"))]
        chunks = build_all(kit, track, [r for r in sections if not any(r is q for q in turn)], name, s_main)
        chunks += build_turned(kit, track, turn, name, s_main)
        if far and part == "peninsula":  # the pocket track's box goes in with the other track's piece (POCKET_BOX)
            keep = dict(chunks[0].items())
            chunks[0] = tunnel_layout.join([chunks[0], *side_wall(kit, far[0], chunks[0]), *pocket_box(kit, far[0], sections[0]["tint"])], chunks[0].name)
            for k, v in keep.items():
                chunks[0][k] = v
    discard(*kit.profiles.values())
    if arg("--track") == "wye":  # a side tunnel leads away from ours, so each is held against its own track
        for leg_name, chunk in zip(oakland_wye.LEG_BOX_M, chunks, strict=True):
            self_check(oakland_wye.leg_from_ours(leg_name), [chunk])
    else:
        self_check(track, chunks)
    if far:
        clear_check(chunks, track, *far)
    if part == "eastbay":
        wye_clear(chunks)
    export_for_sim(track, chunks, name, stops=stops)
    tag_route(f"{name}_s*.json")
    log("done")


def tag_route(pattern: str) -> None:
    """Mark this part's models.d entries as the Red Line's, so the sim fetches them on that route only."""
    for path in MODELS_D.glob(pattern):
        entry = json.loads(path.read_text())
        path.write_text(json.dumps({**entry, "route": "red"}) + "\n")
    subprocess.run(["python3", str(ROOT / "pipeline" / "build_models_index.py")], check=True)


if __name__ == "__main__":
    main()
