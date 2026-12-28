"""Build the freeway beside an open-air stretch from pipeline/open_air_freeway.py's carriageways
and export it as one glTF file (I-880 beside the West Oakland aerial).

Run headless, one Blender at a time:
  /Applications/Blender.app/Contents/MacOS/Blender --background \
      --python blender/build_open_air_freeway.py -- --stretch west_oakland --install
With --out FOLDER in place of --install it is a trial, written there and nowhere else. With neither, nothing is written.

Where pipeline/freeway_in_sight.py lists a road further off (US 101 beside the airport) it is laid there too.

Reads  data/open_air/<stretch>/freeway.json, freeway_in_sight.json where there is one, and data/open_air/tex/freeway_*.jpg.
Writes assets/sf/open_air/freeway_<stretch>.glb and assets/sf/models.d/open_air_freeway_<stretch>.json; the two longest
stretches in two parts each (blender/cut_freeway.py).

After an install run pipeline/kerb_banks.py: it turns the strips of bank that show less than 1.2 m over the paving to concrete.

What is drawn: every motorway, street and path OSM tags as a bridge gets a deck, an asphalt top on a
concrete slab over girders as deep as the plan says, as wide as its lanes and shoulders or sidewalks, on
round columns from the ground at the planner's span, and a street bridge a wall under each end. The plan gives
each point its height and its direction, so pieces that meet share one edge, and every deck and barrier has
flat ends. Where a
road stands over the drawn ground (the ground slopes down to the track bed) it gets side walls, so it
reads as a bank held by walls and not as a sheet in the air. On the ground the near tiles already paint the road (open_air_ground.py),
so near the track, and wherever freeway_in_sight.json lists it over a near tile, the road is laid again
just over it with its lane lines (pipeline/open_air_freeway.py's textures), and the main
carriageways' median barrier on it. Every freeway deck gets a concrete barrier on both edges (Caltrans type 60, as
above_ground_freeway.py), and so has a freeway on a high fill (FALL_M). Within NEAR_M of the track the columns are smooth; past it they are square.
Frames: x east, y north, z up (NAVD88 metres), as every model of the line.
"""
from __future__ import annotations

import functools
import json
import math
import os
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils.kdtree import KDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cut_freeway  # noqa: E402
from above_ground_freeway import BARRIER, SHOULDER_M, cap, leftward, offset_line, runs, sweep_line  # noqa: E402
from build_above_ground import Builder, material  # noqa: E402
from drawn_ground import drawn_everywhere, drawn_height, far_ground, lowest_beside, tri_height  # noqa: E402
from ground_under import near_ground  # noqa: E402
from out_folder import out_folder  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "open_air"
# FREEWAY_STAGE=<folder> writes the model and its models.d entry there instead, to look at before installing.
STAGE = Path(os.environ["FREEWAY_STAGE"]) if os.environ.get("FREEWAY_STAGE") else None
OUT = STAGE or ROOT / "assets" / "sf" / "open_air"
MODELS_D = STAGE or ROOT / "assets" / "sf" / "models.d"
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
# The deck's edge is a thin slab reaching out past the girder, as on Highway 24's ramps before
# MacArthur (Cab Cam yYVpPqd66FA at 321 to 323 s). ASSUMED sizes, read off those frames.
SLAB_M, OVERHANG_M, HAUNCH_M = 0.35, 1.5, 0.6
SKIRT_M = 1.5  # the barrier beside the trackway reaches this far down, as BART's bed lies lower than the road
COLUMN_R = 0.9  # ASSUMED: 6 ft round columns
# A freeway on a fill has a barrier along its edge where the ground FALL_OUT_M past it lies more than FALL_M lower: 10 ft at
# 1 in 2 or steeper, where a barrier is the lesser hazard (the states' guidelines in Caltrans's "Equal Severity Curve Update",
# 31 July 2009). Only bridges had one, so I-80's wall stopped at the end of the box before Richmond (s 39250).
FALL_OUT_M, FALL_M, FALL_GAP = 6.0, 3.0, 4  # a gap of up to FALL_GAP points between two such places is closed too
CARS_CLEAR_M, CARS_STEP_M = 3.0, 2.0  # none where the game's cars cross the edge, onto a ramp or a street; their lanes looked at this finely
BARRIER_LEAST = 4  # points: a shorter piece of barrier between two merging roads reads as a scrap
BARE_TEX_M, BARE_DRIFT = 48.0, 0.37  # a bank kilometres long shows the planted picture's repeat: quiet earth there, and each repeat shows another strip of it
FILL_M = 0.15  # a road this far over the drawn ground gets its sides closed
# A side is a planted bank where there is room for one: BANK_RUN m out for each metre up (about 35 degrees, a usual
# fill), no steeper than BANK_LEAST (about 63), and clear of other roads and TRACK_CLEAR_M from a track's centre.
# With no room it is a concrete wall. Before, every side was, and the hill by s -1000 read as a blue-grey wall.
# Beside these stretches of the main line the freeway ends in a concrete face, with no planted bank down to the track:
# the public cab films show it south of MacArthur's yard and north of its platforms,
# and the wall by Colma's yard goes down to the track. At s 24700 they show grass.
WALLED_S, WALLED_M = ((-4720.0, -4650.0), (23850.0, 24450.0), (25300.0, 25600.0)), 9.5  # and the road's edge is this near a track
BANK_RUN, BANK_LEAST, BANK_MAX_M, TRACK_CLEAR_M, BANK_TEX_M = 1.4, 0.5, 9.0, 2.4, 8.0
# A bank also stops behind the railway's own retaining walls (data/open_air/*/walls.json, their faces): the wall's stem is 0.4 m
# (blender/build_open_air_walls.py WALL_T) and the bank keeps 0.1 m more. At Colma one reached 2.5 m from the track through a face 3 m out.
WALL_BACK_M, WALL_STEP_M = 0.5, 0.5
MEET_OPPOSITE = 0.95  # two roads whose directions differ by more than this, less than nothing, are the two directions of one freeway
MEET_M, MEET_COS, MEET_OVER = 1.0, 0.85, 4  # an approach this near a deck's end, and this straight on from it, joins it over so many points
SIDE_M = 0.5  # two pieces of one road whose ends lie up to this far beside each other are brought together (s -1082)
JOINT_M, STEP_M, STRAIGHT_COS, STEP_OVER = 0.1, 0.12, 0.98, 8  # two deck ends this near, with a step up to this and this straight on, run level over so many points
GROUND_STEP_M = 0.16  # and where one of the two is on the ground, the lower comes up a step of up to this (s -1082)
# A road ends in a lip this long that dips this far, under the next road. Where roads meet the plan keeps them 5 or 10 cm
# apart, and one looked in under the open edge of the upper one: a dark dashed line across Highway 24 (s 24514).
LIP_M, LIP_DOWN_M = 0.6, 0.12
# Where a road runs on into a wider one, its sides widen to meet it over TAPER_M (ASSUMED). They stepped out by 1.8 m at once
# (s 20772). Near a track (TAPER_CLEAR_M) they come no nearer to it than the wider road does at the joint.
TAPER_M, TAPER_CLEAR_M, STRIPS = 40.0, 6.0, 8
# OpenStreetMap may call a street a bridge right down to the street it runs into. Less than this over the ground it has no
# barriers: those of a slip road stood right across the lanes it joins (s 41190).
RAISED_M = 0.5
# Northgate Avenue's two roads by MacArthur lie on one wide deck: pipeline/macarthur_cut.py has its sidewalks, median and parapets.
ON_A_WIDER_DECK = {36931705, 36982348}
# Two directions of a freeway may be mapped so near each other that their inside shoulders share a strip: I-80 over our
# track by 3 m (s 39092 to 39244). The real road has one median there (USDA NAIP aerial picture), in the middle
# of that strip. So each road ends at the middle, with its yellow line EDGE_LINE_M before it, and one of the two draws the barrier.
HALF_BARRIER_M, SHARED_MOST_M, EDGE_LINE_M, LINE_IN_M, LANE_MID_M = 0.3, 3.0, 0.45, 1.75, 3.35  # LINE_IN_M: the yellow line is nearer to the edge than this, and the left lane's middle at LANE_MID_M
LEVEL_M = 1.0  # two decks less than this apart in height are one surface
# A ramp that merges into a freeway, or splits from it, lies over that freeway's lanes for the last stretch before the
# joint: both surfaces at one height drew both sets of lane lines across each other (on Highway 24 north of 27th Street).
# There the ramp, or of two ramps the narrower one, lies SINK_M under the other, whose lines run on unbroken.
# Roads going one way (MEET_SAME) whose lanes overlap by more than OVERLAP_M are such a pair.
# Two roads that run on into each other end to end are no such pair: counted as one, one of them dropped SINK_M at the joint,
# and the sunlit end of the lower deck stood out as a bright line across the underside (s 24750 and 34 more joints).
# A ramp that comes down from higher up counts as such a pair only once it is LEVEL_M over the freeway, and the metre left fell
# within 5 m: a step in the road 23 m from the track at s -4344. It takes that drop at SINK_GRADE on top of its own.
SINK_M, MEET_SAME, OVERLAP_M, SINK_GRADE = 0.1, 0.8, 0.3, 0.05
ON_STREET_M = 0.03  # a ramp's end lies this far over the street it runs onto (onto_streets), so that the two do not flicker
STREET_NEAR_M = 2.0  # and it may stop this far short of the street
JOINT_COLOUR = (0.02, 0.02, 0.02)  # where a step between two decks has to stay, the end that shows is as dark as a real joint
# Where ramps split south of 27th Street the upper ramp's edge line still ran across the lanes of the one under it.
# Wherever an edge lies on another road's lanes and not under them (Room.on_lanes), a plain shoulder HIDE_W_M wide
# lies HIDE_UP_M over that edge strip and covers its line. It shows the first HIDE_TEX_M of the picture's right shoulder, which has no line.
HIDE_UP_M, HIDE_W_M, HIDE_TEX_M = 0.08, 3.4, 2.6
# A tunnel's mouth (tunnel_mouth). [LIDAR] The ground steps up 4.4 m at the south mouth and 5 m at the north one, which leaves the opening
# 4.5 m; the lintel, the jambs and the room beside the lanes are ASSUMED. The roof reaches back into the hill.
MOUTH_CLEAR_M, MOUTH_LINTEL_M, MOUTH_JAMB_M, MOUTH_SPARE_M, MOUTH_DOWN_M = 4.5, 0.8, 1.0, 0.4, 0.6
MOUTH_DARK_M, MOUTH_DEEP_M = 2.5, 20.0
WALL_DOWN_M = 0.5  # walls reach this far into the ground
END_WALL_M = 0.8  # an abutment's thickness, ASSUMED
TEX_M = 4.0  # the concrete texture's repeat
# A footbridge's railing: a thin panel 1.1 m tall (42 in, the usual guard height), standing on the edge.
RAILING = [(-0.04, 0.0), (-0.04, 1.1), (0.04, 1.1), (0.04, 0.0)]


def log(*a: object) -> None:
    print("[freeway]", *a, flush=True)


def road(b: Builder, c: dict, pts: np.ndarray, ahead: np.ndarray, roads: dict, wider: np.ndarray, give: np.ndarray) -> None:
    """The road surface with its lane lines: one texture square across, repeating along. Both ends dip in a lip (LIP_M).
    Where it widens it is laid in strips: stretched over one wide piece, the lines ran in steps (s 25354)."""
    w = c["width"] / 2
    inner = max(w - SHOULDER_M, 0.1)
    across = np.array([-w, *np.linspace(-inner, inner, STRIPS + 1), w] if wider.any() else [-w, w])
    moves = wider[:, None] * np.clip(across / inner, -1, 1)
    if give.any():  # the left edge comes in by give; the yellow line with it, and the left lane's middle stays
        across = np.array([-w, w - LANE_MID_M, w - LINE_IN_M, w])
        moves = wider[:, None] * np.clip(across / inner, -1, 1) - np.column_stack([0 * give, 0 * give, np.maximum(give + EDGE_LINE_M - LINE_IN_M, 0), give])
    out = pts[[0, -1], :2] - pts[[1, -2], :2]
    lips = np.column_stack([pts[[0, -1], :2] + out / np.maximum(np.hypot(*out.T), 1e-9)[:, None] * LIP_M, pts[[0, -1], 2] - LIP_DOWN_M])
    sweep_line(b, np.vstack([lips[0], pts, lips[1]]), [(float(x), 0.0) for x in across], roads[c["road"]], 2 * w,
               np.vstack([ahead[0], ahead, ahead[-1]]), wider=np.vstack([moves[0], moves, moves[-1]]))


def edges_on_lanes(room: Room, way: int, c: dict, pts: np.ndarray, ahead: np.ndarray, wider: np.ndarray, give: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(right, left): where each edge of this road lies on another road's lanes and over them (Room.on_lanes)."""
    w = c["width"] / 2
    return tuple(room.on_lanes(way, offset_line(pts, side * (w + wider - give * (side > 0)), ahead), ahead) for side in (-1, 1))


def hide_edge_lines(b: Builder, c: dict, pts: np.ndarray, ahead: np.ndarray, roads: dict, wider: np.ndarray, give: np.ndarray, over: tuple) -> None:
    """A plain shoulder over the road's edge strip where over says that edge lies on another road's lanes (see HIDE_W_M)."""
    if not c["road"].isdigit():
        return
    w = c["width"] / 2
    for mask, (x0, x1), move in ((over[0], (-w, -w + HIDE_W_M), -wider), (over[1], (w - HIDE_W_M, w), wider - give)):
        for r in runs(mask):
            if r.stop - r.start >= 2:
                sweep_line(b, pts[r], [(x0, HIDE_UP_M), (x1, HIDE_UP_M)], roads[c["road"]], 2 * w * HIDE_W_M / HIDE_TEX_M, ahead[r],
                           wider=np.column_stack([move[r], move[r]]))


def deck(b: Builder, c: dict, pts: np.ndarray, ahead: np.ndarray, near: np.ndarray, concrete, roads: dict, wider: np.ndarray, outer=None, shared=None, joint=None) -> None:
    """Girder sides and soffit in concrete, the road on top, barriers on both edges where near (fenced()). outer(edge): where
    the edge does not lie on another road's lanes, as it does where ramps merge. shared: Room.shared's.
    joint: a dark material for each end that meets another deck, or None at an end that does not."""
    give, ours = shared or (np.zeros(len(pts)), np.ones(len(pts), bool))
    w, foot = c["width"] / 2, c["road"] == "foot"
    over = min(OVERHANG_M, w / 3)
    left = [(w, 0.0), (w, -c["depth"])] if foot else [(w, 0.0), (w, -SLAB_M), (w - over, -SLAB_M - 0.2), (w - over - HAUNCH_M, -c["depth"])]
    sides = np.repeat([1, -1], len(left))
    profile, moves = left + [(-x, z) for x, z in reversed(left)], wider[:, None] * sides - give[:, None] * (sides > 0)
    for k, mat in zip((0, -1), joint or (None, None)):
        cap(b, pts[k], leftward(pts, ahead)[k], [(x + more, z) for more, (x, z) in zip(moves[k], profile)], mat or concrete, TEX_M, k == 0)
    sweep_line(b, pts, profile, concrete, TEX_M, ahead, wider=moves)
    road(b, c, pts, ahead, roads, wider, give)
    for side in (-1, 1):
        edge = offset_line(pts, side * (w + wider - (0.05 if foot else np.maximum(HALF_BARRIER_M, give * (side > 0)))), ahead)
        shown = near & (ours | (side < 0))
        for r in runs(shown & outer(edge) if outer else shown):
            if r.stop - r.start >= min(BARRIER_LEAST, len(pts)):
                sweep_line(b, edge[r], RAILING if foot else BARRIER, concrete, TEX_M, ahead[r], closed=True)


def end_wall(b: Builder, c: dict, pts: np.ndarray, ground: float, concrete) -> None:
    """The abutment under a street bridge's first point: a wall across it from its soffit into the ground."""
    top, foot = float(pts[0, 2]) - c["depth"] + 0.05, ground - WALL_DOWN_M
    if top - ground < FILL_M:
        return
    along = (pts[1] - pts[0])[:2]
    along = along / max(float(np.hypot(*along)), 1e-9) * END_WALL_M
    across = np.array([-along[1], along[0]]) / END_WALL_M * (c["width"] / 2 - 0.05)
    a = pts[0, :2]
    ring = [a - across, a - across + along, a + across + along, a + across]
    first = b.add_verts(np.array([[x, y, z] for z in (foot, top) for x, y in ring]))
    for k in range(4):
        k2, run = (k + 1) % 4, float(np.hypot(*(ring[(k + 1) % 4] - ring[k]))) / TEX_M
        b.face([first + k, first + k2, first + 4 + k2, first + 4 + k], concrete, [(0, 0), (run, 0), (run, (top - foot) / TEX_M), (0, (top - foot) / TEX_M)])


def meet(p: np.ndarray, end: int, to: np.ndarray, over: int) -> None:
    """Moves the end (0 or -1) of a road's points onto another road's end, place, height and direction. The next
    points take up the difference, over so many of them."""
    part = p if end == 0 else p[::-1]  # a view: part[0] is the end that meets the other road
    fade = np.clip(1 - np.arange(len(part)) / min(over, len(part) - 1), 0, 1)[:, None]
    part[:, :3] += fade * (to[:3] - part[0, :3])
    part[0, 5:7] = to[5:7] * np.sign(to[5:7] @ part[0, 5:7])


def level_joints(decks: list[np.ndarray], up: bool = False, most: float = STEP_M) -> None:
    """Where one deck runs straight on into just one other, the higher comes down to the lower. The plan holds
    every deck 5 cm from the next so that decks side by side do not flicker, and at such a joint that showed as a
    bright line across the underside (s 24814). Down, so that no column ends short of its deck. up: the lower comes up to
    the higher, for roads on the ground, which must not go into it."""
    ends = [(p, e) for p in decks for e in (0, -1)]
    at = np.array([p[e, :2] for p, e in ends]).reshape(-1, 2)
    for k in range(len(ends)):
        pair = np.flatnonzero(np.hypot(*(at - at[k]).T) < JOINT_M)
        if len(pair) != 2:
            continue
        (p, e), (q, f) = ends[k], ends[pair.sum() - k]
        step = p[e, 2] - q[f, 2]
        if p is not q and 0 < (-step if up else step) < most and abs(p[e, 5:7] @ q[f, 5:7]) > STRAIGHT_COS:
            meet(p, e, q[f].copy(), STEP_OVER)


def side_joints(carriageways: list[dict], places: list[np.ndarray]) -> None:
    """Where a road runs on into just one other of its width, but that one starts up to SIDE_M beside its end, it is led
    onto it: the lane lines jumped sideways there."""
    ends = [(k, e) for k, c in enumerate(carriageways) if c.get("road", "").isdigit() and not c.get("approach") and len(places[k]) > 1 for e in (0, -1)]
    at = np.array([places[k][e, :2] for k, e in ends]).reshape(-1, 2)
    for i, (k, e) in enumerate(ends):
        pair = np.flatnonzero(np.hypot(*(at - at[i]).T) < SIDE_M)
        if len(pair) != 2 or (j := int(pair.sum()) - i) < i:
            continue
        m, f = ends[j]
        p, q = places[k][e], places[m][f]
        if m != k and e != f and carriageways[k].get("width") == carriageways[m].get("width") and p[5:7] @ q[5:7] > STRAIGHT_COS and abs(p[2] - q[2]) < GROUND_STEP_M:
            meet(places[k], e, q.copy(), STEP_OVER)


def joined(carriageways: list[dict]) -> list[dict]:
    """The carriageways without steps where decks run on into each other, and with each street approach starting on
    the very edge its deck ends on. The plan draws the last two from separate lines, which left them up to 0.8 m and
    18 degrees apart, and the sky showed through the bridge between them (s 23476)."""
    places = [np.array(c["points"], float) for c in carriageways]
    side_joints(carriageways, places)
    decks = [p for c, p in zip(carriageways, places) if c["bridge"] and not c.get("approach") and len(p) > 1]
    level_joints(decks)
    level_joints([p for c, p in zip(carriageways, places) if c.get("road", "").isdigit() and len(p) > 1], up=True, most=GROUND_STEP_M)
    ends = [p[e].copy() for p in decks for e in (0, -1)]
    for c, p in zip(carriageways, places):
        for e in (0, -1) if c.get("approach") else ():
            to = min(ends, key=lambda q: float(np.hypot(*(q[:2] - p[e, :2]))), default=p[e])
            if np.hypot(*(to[:2] - p[e, :2])) <= MEET_M and abs(to[2] - p[e, 2]) <= FILL_M and abs(to[5:7] @ p[e, 5:7]) >= MEET_COS:
                meet(p, e, to, MEET_OVER)
    return [{**c, "points": [[*q[:4], bool(q[4]), *q[5:]] for q in p.tolist()]} for c, p in zip(carriageways, places)]


def street_tris() -> np.ndarray:
    """The near tiles' street asphalt as triangles."""
    tiles = [np.load(p) for p in sorted((ROOT / "data" / "red_line" / "ground").glob("near_s*_streets.npz"))]
    return np.vstack([g["road_v"][g["road_t"]] for g in tiles])


def raised_tris() -> np.ndarray:
    """The land held up behind retaining walls and the ground cut down to a track, as triangles: both are drawn in place of the near tiles there."""
    lands = [np.load(p) for p in sorted((ROOT / "data" / "red_line" / "ground").glob("near_s*_mouth.npz"))]
    return np.vstack([g["ground_v"][g["ground_t"]] for g in lands]).astype(float)


def onto_streets(carriageways: list[dict], street_at, ground_at) -> list[dict]:
    """The carriageways with each ramp that ends on a street brought down onto it: the plan holds a ramp over the
    terrain, and its end stood up to 0.96 m over the street like a slab. street_at, ground_at: heights at points, nan where there is none."""
    ends = np.array([[*c["points"][e][:2], *(np.array(c["points"][e][5:7]) * (1 if e else -1))] for c in carriageways for e in (0, -1)], float)  # place, and the way out
    out = []
    for c in carriageways:
        p = np.array(c["points"], float)
        ramp = c.get("highway", "").endswith("_link") and not c["bridge"] and len(p) > 1
        run = np.r_[0.0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]
        edges = [offset_line(p[:, :3], d * c["width"] / 2, p[:, 5:7]) for d in (-1, -0.5, 0, 0.5, 1)]
        for e in (0, -1) if ramp else ():
            past = np.r_[p[e, 5:7] * (1 if e else -1) * STREET_NEAR_M, 0.0]
            street = np.array([street_at(q[[e]] + f * past)[0] for q in edges for f in (0, 1)])
            on = ends[np.hypot(*(ends[:, :2] - p[e, :2]).T) < JOINT_M, 2:] @ p[e, 5:7] * (1 if e else -1)
            if np.isnan(street).all() or on.min() < -MEET_SAME:  # off every street, or another road runs on from here
                continue
            drop = p[e, 2] - np.nanmax(street) - ON_STREET_M
            if 0 < drop < LEVEL_M:
                away = run if e == 0 else run[-1] - run
                floor = np.fmax.reduce([ground_at(q) for q in edges]) + ON_STREET_M
                lower = p[:, 2] - np.maximum(drop - max(SINK_GRADE, drop / run[-1]) * away, 0)
                p[:, 2] = np.minimum(p[:, 2], np.fmax(lower, floor))
        out.append({**c, "points": [[*q[:4], bool(q[4]), *q[5:]] for q in p.tolist()]} if ramp else c)
    return out


def fenced(c: dict) -> np.ndarray:
    """Where a bridge has its barriers or railings: a freeway's all along, a street's where it stands over the ground.
    They stopped NEAR_M from the track to save triangles, and the outside camera saw the decks past it bare.
    Caltrans puts a concrete barrier on every freeway structure, Type 836 or 842 now, 36 or 42 inches
    (dot.ca.gov/-/media/dot-media/programs/safety-programs/documents/mash/201907-mashinterimbridgerailingmemo.pdf)."""
    up = np.array([q[2] - q[3] > RAISED_M and c.get("osm_way") not in ON_A_WIDER_DECK for q in c["points"]], bool)
    return np.ones(len(up), bool) if c["road"].isdigit() else up


def flares(carriageways: list[dict], track=None) -> list[np.ndarray]:
    """How much further out each side of a road lies at each of its points, so that it meets a wider road at the wider one's
    width (TAPER_M). Where a road forks, its widest branch widens to meet it. track(points): the distance to the nearest track."""
    places = [np.array([q[:2] for q in c["points"]], float) for c in carriageways]
    out = [np.zeros(len(p)) for p in places]
    ends = [(k, e) for k, c in enumerate(carriageways) if c["road"] != "foot" and not c.get("approach") and len(places[k]) > 1 for e in (0, -1)]
    at = np.array([places[k][e] for k, e in ends]).reshape(-1, 2)
    for i, (k, e) in enumerate(ends):
        out_of = np.array(carriageways[k]["points"][e][5:7], float) * (1 if e else -1)  # the way this end points
        across, beside = [], []  # widths of the roads that run on from this end, and of those that end here with it
        for j in np.flatnonzero(np.hypot(*(at - at[i]).T) < JOINT_M):
            m, f = ends[j]
            turn = float(out_of @ np.array(carriageways[m]["points"][f][5:7], float)) * (1 if f else -1)
            if abs(turn) >= STRAIGHT_COS and abs(carriageways[m]["points"][f][2] - carriageways[k]["points"][e][2]) < LEVEL_M:
                (beside if turn > 0 else across).append(carriageways[m]["width"])
        half, step = carriageways[k]["width"] / 2, (max(across, default=0.0) - carriageways[k]["width"]) / 2
        if step <= 0 or carriageways[k]["width"] < max(beside, default=0.0):  # a ramp that joins here lies inside the wider road's edges
            continue
        run = np.r_[0.0, np.cumsum(np.hypot(*np.diff(places[k], axis=0).T))]
        run = run if e == 0 else run[-1] - run
        more = step * np.clip(1 - run / min(TAPER_M, run.max()), 0, 1)
        if track:
            far = track(places[k])
            more = np.clip(np.minimum(more, np.maximum(far - half - TAPER_CLEAR_M, far - far[e] + step)), 0, None)
        out[k] = np.maximum(out[k], more)
    return out


def dense(line: np.ndarray, step: float) -> np.ndarray:
    """The points of a polyline with more put in, so that none lies more than step from the next."""
    out = [line[:1]]
    for a, b in zip(line[:-1], line[1:]):
        n = max(1, int(np.ceil(np.hypot(*(b - a)) / step)))
        out.append(a + (b - a) * (np.arange(1, n + 1)[:, None] / n))
    return np.vstack(out)


def near_index(points: np.ndarray) -> KDTree:
    tree = KDTree(len(points))
    for k, (x, y, *z) in enumerate(points):
        tree.insert((x, y, *(z or [0.0])), k)
    tree.balance()
    return tree


class Room:
    """How far a point is from the nearest track and from the other roads' edges."""

    def __init__(self, carriageways: list[dict]) -> None:
        lines = [np.array(json.loads((ROOT / "assets" / "sf" / f"centerline_{n}.json").read_text())["points"])[:, 1:3] for n in ("red", "red_other", "red_millbrae")]
        self.tracks = near_index(np.vstack(lines))
        side_tracks = [np.array(json.loads(p.read_text())["points"])[:, 1:3] for p in sorted((ROOT / "data" / "red_line" / "corridor").glob("track_*.json"))]
        self.every_track = near_index(np.vstack([*lines, *side_tracks]))  # a bank came down over the Colma yard's
        faces = [np.array(w["points"], float)[:, :2] for f in sorted(DATA.glob("*/walls.json")) for w in json.loads(f.read_text()).get("walls", [])]
        self.walls = near_index(np.vstack([dense(face, WALL_STEP_M) for face in faces if len(face) > 1]))
        main = np.array(json.loads((ROOT / "assets" / "sf" / "centerline_red.json").read_text())["points"])
        self.line, self.line_s = near_index(main[:, 1:3]), main[:, 0]
        self.points = np.array([q[:2] for c in carriageways for q in c["points"]])
        self.z = np.array([q[2] for c in carriageways for q in c["points"]])
        self.half = np.array([c["width"] / 2 for c in carriageways for _ in c["points"]])
        self.way = np.array([k for k, c in enumerate(carriageways) for _ in c["points"]])
        self.apart = np.concatenate([np.max([np.r_[0.0, g], np.r_[g, 0.0]], axis=0) for g in (np.hypot(*np.diff(np.array([q[:2] for q in c["points"]], float), axis=0).T) for c in carriageways)])  # to the further of a point's two neighbours
        self.roads = near_index(self.points)
        self.ahead = np.array([q[5:7] for c in carriageways for q in c["points"]], float)
        ends = [(way, e, np.array(c["points"][e], float)) for way, c in enumerate(carriageways) for e in (0, -1)]
        near_ends = near_index(np.array([p[:2] for _, _, p in ends]))
        self.runs_on, self.met = set(), set()  # pairs of roads that follow each other end to end; ends (way, 0 or -1) of bridges that meet another's
        for way, e, p in ends:
            for _, i, _ in near_ends.find_range((p[0], p[1], 0.0), JOINT_M):
                other, f, q = ends[i]
                if other == way or abs(q[2] - p[2]) >= LEVEL_M:
                    continue
                if (e != f) == (p[5:7] @ q[5:7] > 0) and abs(p[5:7] @ q[5:7]) > MEET_SAME:
                    self.runs_on.add((way, other))
                if carriageways[way].get("bridge") and carriageways[other].get("bridge"):
                    self.met.add((way, e))
        self.freeway = [c.get("highway") == "motorway" for c in carriageways]
        for way in sorted(set(self.way.tolist()), key=self.ranks, reverse=True):  # from the top down, so a ramp under a sunk one lies under it too
            m = self.way == way
            self.z[m] = self.sunk(way, np.column_stack([self.points[m], self.z[m]]), self.ahead[m])

    def track(self, points: np.ndarray) -> np.ndarray:
        return np.array([self.tracks.find((x, y, 0.0))[2] for x, y in points])

    def beside(self, way: int, edge: np.ndarray) -> np.ndarray:
        free = []
        for x, y in edge:
            track = self.tracks.find((x, y, 0.0))[2]
            s = self.line_s[self.line.find((x, y, 0.0))[1]]
            if self.freeway[way] and track < WALLED_M and any(a <= s <= b for a, b in WALLED_S):
                free.append(0.0)
                continue
            roads = [far - self.half[i] for _, i, far in self.roads.find_range((x, y, 0.0), BANK_MAX_M + self.half.max()) if self.way[i] != way]
            free.append(min([self.every_track.find((x, y, 0.0))[2] - TRACK_CLEAR_M, self.walls.find((x, y, 0.0))[2] - WALL_BACK_M, *roads]))
        return np.array(free)

    def shared(self, way: int, pts: np.ndarray, ahead: np.ndarray, reach: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """How far each point's left edge gives way to the other direction of the freeway beside it (HALF_BARRIER_M), and whether
        this road draws the barrier there: of the two, the one that runs north. reach: how far every road's edges lie from its middle."""
        give, half = np.zeros(len(pts)), reach[self.way == way]
        if not self.freeway[way]:
            return give, np.ones(len(pts), bool)
        for k, ((x, y, z), t) in enumerate(zip(pts, ahead)):
            for _, i, _ in self.roads.find_range((x, y, 0.0), half[k] + reach.max() + self.apart.max() / 2):
                step, u = self.points[i] - (x, y), self.ahead[i]
                if u @ t >= -MEET_OPPOSITE or abs(step @ t) >= max(3.0, 0.6 * self.apart[i]):  # past the plan's ends the points are 20 m apart
                    continue
                step = step - u * (step @ t) / (u @ t)  # where the other road's line passes this point
                left = t[0] * step[1] - t[1] * step[0]
                if self.freeway[self.way[i]] and left > 0 and abs(self.z[i] - z) < LEVEL_M:
                    give[k] = max(give[k], (half[k] + reach[i] - left) / 2)
        give = np.where(give < SHARED_MOST_M, give, 0.0)  # deeper in it than this it is no median strip
        return give, (give <= HALF_BARRIER_M) | (ahead[:, 1] > 0)

    def ranks(self, way: int) -> tuple[bool, float, int]:
        """Which of two roads lies on top where they overlap: a freeway over a ramp, then the wider, then the first."""
        return self.freeway[way], float(self.half[self.way == way][0]), -way

    def sunk(self, way: int, pts: np.ndarray, ahead: np.ndarray) -> np.ndarray:
        """The height each point may have at most: SINK_M under the lanes of another road going its way that ranks over it
        and lies on its lanes there (see SINK_M); its own height elsewhere."""
        half, mine = self.half[self.way == way][0], self.ranks(way)
        out = pts[:, 2].copy()
        for k, ((x, y, z), t) in enumerate(zip(pts, ahead)):
            for _, i, _ in self.roads.find_range((x, y, 0.0), half + self.half.max()):
                other = int(self.way[i])
                if other == way or (way, other) in self.runs_on or self.ahead[i] @ t < MEET_SAME or abs(self.z[i] - z) >= LEVEL_M or self.ranks(other) < mine:
                    continue
                step = self.points[i] - (x, y)
                if abs(step @ t) < 3.0 and abs(t[0] * step[1] - t[1] * step[0]) < half + self.half[i] - OVERLAP_M:
                    out[k] = min(out[k], self.z[i] - SINK_M)
        drop, run = pts[:, 2] - out, np.r_[0.0, np.cumsum(np.hypot(*np.diff(pts[:, :2], axis=0).T))]
        spread = (drop - SINK_GRADE * np.abs(run[:, None] - run)).max(axis=1)
        ends = np.minimum(drop[0] + SINK_GRADE * run, drop[-1] + SINK_GRADE * (run[-1] - run))  # the ends stay on the roads they meet
        return pts[:, 2] - np.maximum(drop, np.minimum(spread, ends))

    def on_lanes(self, way: int, edge: np.ndarray, ahead: np.ndarray) -> np.ndarray:
        """Where an edge lies across another road's lanes, measured square to that road, and not under them (sunk() puts the
        lower of two such roads SINK_M down): its line would run over those lanes. The other direction beside it does not count."""
        out = np.zeros(len(edge), bool)
        for k, ((x, y, z), t) in enumerate(zip(edge, ahead)):
            for _, i, _ in self.roads.find_range((x, y, 0.0), self.half.max() + 3.0):
                other, u, step = int(self.way[i]), self.ahead[i], np.array([x, y]) - self.points[i]
                if other == way or (self.freeway[way] and self.freeway[other] and u @ t < -MEET_OPPOSITE) or abs(self.z[i] - z) >= LEVEL_M or z < self.z[i] - SINK_M / 2:
                    continue
                if abs(step @ u) < 3.0 and abs(u[0] * step[1] - u[1] * step[0]) < self.half[i] - 0.5:
                    out[k] = True
                    break
        return out

    def outer(self, way: int, edge: np.ndarray, ahead: np.ndarray) -> np.ndarray:
        """Where an edge lies on no other road's lanes. The other direction beside it does not count: see shared()."""
        return np.array([not any(self.way[i] != way and not (self.freeway[way] and self.freeway[self.way[i]] and self.ahead[i] @ t < -MEET_OPPOSITE) and far < self.half[i] - 0.5 and abs(self.z[i] - z) < LEVEL_M
                                 for _, i, far in self.roads.find_range((x, y, 0.0), self.half.max())) for (x, y, z), t in zip(edge, ahead)], bool)


def falls(p: np.ndarray, ahead: np.ndarray, reach: np.ndarray, height) -> tuple[np.ndarray, np.ndarray]:
    """(right, left): where the ground falls away beside a road (FALL_M). reach: how far its edges lie from its middle."""
    out = []
    for side in (-1, 1):
        low = p[:, 2] - height(offset_line(p, side * (reach + FALL_OUT_M), ahead)[:, :2]) > FALL_M
        at = np.flatnonzero(low)
        for i, j in zip(at, at[1:]):
            low[i:j] |= j - i <= FALL_GAP
        out.append(low)
    return tuple(out)


def side_walls(b: Builder, c: dict, pts: np.ndarray, ground: np.ndarray, concrete, earth=None, room=None, ahead=None, wider=0.0, give=0.0) -> None:
    """The sides of a road on the ground wherever it stands FILL_M or more over it: planted banks, or walls
    where there is no room (BANK_RUN). room(edge) is the free distance beyond each point of the road's edge.
    Each end is closed by a concrete abutment, or the last piece of bank stands as a blade where a bridge takes over."""
    high = pts[:, 2] - ground > FILL_M
    run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts[:, :2], axis=0), axis=1))] / TEX_M
    ends: dict[int, list] = {0: [], len(pts) - 1: []}  # the cross section at each end: the foot and the edge of both sides
    for side in (-1, 1):
        edge = offset_line(pts, side * (c["width"] / 2 + wider - give * (side > 0)), ahead)
        up = np.maximum(edge[:, 2] - ground, 0)
        lean = np.clip(np.minimum(BANK_RUN * up, room(edge[:, :2]) if room else 0.0), 0, BANK_MAX_M)
        lean = np.where(lean >= BANK_LEAST * up, lean, 0.0)
        out = edge[:, :2] - pts[:, :2]
        foot = edge[:, :2] + out / np.maximum(np.hypot(*out.T), 1e-9)[:, None] * lean[:, None]
        for i in np.flatnonzero(high[:-1] | high[1:]):
            lo = np.minimum(ground[i:i + 2], edge[i:i + 2, 2]) - WALL_DOWN_M
            bank = lean[i:i + 2].max() > 0
            quad = np.array([[*foot[i], lo[0]], [*foot[i + 1], lo[1]], edge[i + 1], edge[i]])
            v = [np.hypot(lean[i + k], edge[i + k, 2] - lo[k]) / TEX_M for k in (0, 1)] if bank else (edge[i:i + 2, 2] - lo) / TEX_M
            uv = np.array([(run[i], 0.0), (run[i + 1], 0.0), (run[i + 1], v[1]), (run[i], v[0])]) * (TEX_M / (BARE_TEX_M if c.get("bare") else BANK_TEX_M) if bank else 1.0)
            if bank and c.get("bare"):
                uv[:, 1] += BARE_DRIFT * uv[:, 0]
            first, order = b.add_verts(quad), (0, 1, 2, 3) if side < 0 else (1, 0, 3, 2)
            b.face([first + k for k in order], earth if bank else concrete, [tuple(uv[k]) for k in order])
        for i, section in ends.items():
            section += [np.r_[foot[i], min(ground[i], edge[i, 2]) - WALL_DOWN_M], edge[i]]
    for i, (foot_r, edge_r, foot_l, edge_l) in ends.items():
        if high[i]:
            quad = np.array([foot_r, foot_l, edge_l, edge_r])
            first, order = b.add_verts(quad), (0, 1, 2, 3) if i else (1, 0, 3, 2)  # facing away from the road
            across = np.hypot(*(quad[:, :2] - quad[0, :2]).T) / TEX_M
            b.face([first + k for k in order], concrete, [(float(across[k]), float(quad[k, 2] - quad[0, 2]) / TEX_M) for k in order])


def without_cars(low: tuple[np.ndarray, np.ndarray], p: np.ndarray, ahead: np.ndarray, reach: np.ndarray, cars) -> tuple[np.ndarray, np.ndarray]:
    """falls()'s masks less the places where a car lane comes within CARS_CLEAR_M of the barrier. cars: car_lanes()'s."""
    return tuple(m & [cars.find(q)[2] > CARS_CLEAR_M for q in offset_line(p, side * (reach - HALF_BARRIER_M), ahead)] for side, m in zip((-1, 1), low))


def car_lanes(lanes: list[dict]):
    """The middles of the lanes the game's cars drive in, every CARS_STEP_M (pipeline/road_traffic.py)."""
    points = []
    for lane in lanes:
        q = np.array(lane["points"], float).reshape(-1, 4)[:, :3]
        at = np.r_[0, np.cumsum(np.hypot(*np.diff(q[:, :2], axis=0).T))]
        fine = np.arange(0, at[-1], CARS_STEP_M)
        points.append(np.column_stack([np.interp(fine, at, q[:, k]) for k in range(3)]))
    return near_index(np.vstack(points))


def on_ground(b: Builder, c: dict, pts: np.ndarray, ahead: np.ndarray, ground: np.ndarray, near: np.ndarray, concrete, roads: dict, earth, room, wider: np.ndarray, outer, shared=None, fall=None) -> None:
    """Near the track: the road and its lines just over the painted ground (the plan holds it there), and on the
    main carriageways the median barrier. outer(edge): as in deck(). Where Highway 1 joins I-280 at Daly City the two
    medians stood across the lanes; the real road has one, between the two directions. shared: Room.shared's. fall: falls()'s, where the outer edge gets a barrier too."""
    give, ours = shared or (np.zeros(len(pts)), np.ones(len(pts), bool))
    for r in runs(near):
        if r.stop - r.start < 2:
            continue
        road(b, c, pts[r], ahead[r], roads, wider[r], give[r])
        side_walls(b, c, pts[r], ground[r], concrete, earth, room, ahead[r], wider[r], give[r])
        if c["highway"] == "motorway":  # ramps on the ground have no median
            edge = offset_line(pts[r], c["width"] / 2 + wider[r] - np.maximum(HALF_BARRIER_M, give[r]), ahead[r])
            clear = outer(edge, ahead[r])
            for k in runs(ours[r] & clear & np.r_[True, clear[:-1]] & np.r_[clear[1:], True]):  # runs() adds a point at each end
                if k.stop - k.start >= min(BARRIER_LEAST, len(edge)):
                    sweep_line(b, edge[k], BARRIER + [(BARRIER[-1][0], -SKIRT_M)], concrete, TEX_M, ahead[r][k], closed=True)
        for side, low in zip((-1, 1), fall or ()):
            if side > 0 and c["highway"] == "motorway":
                continue  # the median's
            edge = offset_line(pts[r], side * (c["width"] / 2 + wider[r] - HALF_BARRIER_M), ahead[r])
            clear = outer(edge, ahead[r])
            for k in runs(low[r] & clear & np.r_[True, clear[:-1]] & np.r_[clear[1:], True]):
                if k.stop - k.start >= BARRIER_LEAST:
                    sweep_line(b, edge[k], BARRIER, concrete, TEX_M, ahead[r][k], closed=True)


def column(b: Builder, foot: list, depth: float, concrete, sides: int) -> None:
    """A prism from just under the ground to the deck's soffit."""
    x, y, z0, top = foot
    z1 = top - depth
    if z1 - z0 < 1.0:
        return
    ang = np.arange(sides) * 2 * math.pi / sides + math.pi / sides
    ring = np.column_stack([x + COLUMN_R * np.cos(ang), y + COLUMN_R * np.sin(ang)])
    first = b.add_verts(np.vstack([np.column_stack([ring, np.full(sides, z0 - 0.5)]), np.column_stack([ring, np.full(sides, z1)])]))
    around = 2 * math.pi * COLUMN_R / sides / TEX_M
    for k in range(sides):
        k2 = (k + 1) % sides
        b.face([first + k, first + k2, first + sides + k2, first + sides + k], concrete,
               [(k * around, 0), ((k + 1) * around, 0), ((k + 1) * around, (z1 - z0) / TEX_M), (k * around, (z1 - z0) / TEX_M)])


# OSM ways that a model of their own draws, so they are left out here: the Richmond Greenway crosses the line on a
# concrete box, not the 3 m bridge OSM has (blender/build_greenway_underpass.py).
MODELLED = {35553237: "the Greenway over the line", 1077365896: "its landing beside the box"}


def tunnel_mouth(b: Builder, c: dict, pts: np.ndarray, concrete, dark) -> None:
    """The concrete mouth where a freeway runs into a tunnel (I-280 under CA 1 by Daly City): jambs, a lintel and a
    roof that reach back into the hill, and the dark MOUTH_DARK_M behind the road's end. The cars' lanes end with the road."""
    e = c["mouth"]
    end, before = pts[e], pts[1 if e == 0 else -2]
    into = (end - before)[:2] / np.hypot(*(end - before)[:2])
    side, half = np.array([-into[1], into[0]]), c["width"] / 2 + MOUTH_SPARE_M
    foot, soffit, top = (float(end[2]) + z for z in (-MOUTH_DOWN_M, MOUTH_CLEAR_M, MOUTH_CLEAR_M + MOUTH_LINTEL_M))
    at = lambda along, across, z: [*(end[:2] + along * into + across * side), z]  # noqa: E731

    def panel(mat, faces: tuple, *corners: tuple) -> None:
        """Four corners in turn, each (along the road, across it, z), seen from the way faces points."""
        q = np.array([at(*k) for k in corners])
        if np.cross(q[1] - q[0], q[3] - q[0]) @ np.array([*(faces[0] * into + faces[1] * side), faces[2]]) < 0:
            q = q[::-1]
        size = [np.linalg.norm(q[k] - q[0]) / TEX_M for k in (1, 3)]
        first = b.add_verts(q)
        b.face([first + k for k in range(4)], mat, [(0, 0), (size[0], 0), tuple(size), (0, size[1])])

    front, back, out = -MOUTH_DARK_M, MOUTH_DEEP_M, half + MOUTH_JAMB_M
    for s in (-1, 1):
        panel(concrete, (-1, 0, 0), (front, s * out, foot), (front, s * half, foot), (front, s * half, soffit), (front, s * out, soffit))
        panel(concrete, (0, -s, 0), (front, s * half, foot), (MOUTH_DARK_M, s * half, foot), (MOUTH_DARK_M, s * half, soffit), (front, s * half, soffit))
        panel(concrete, (0, s, 0), (front, s * out, foot), (back, s * out, foot), (back, s * out, top), (front, s * out, top))
    panel(concrete, (-1, 0, 0), (front, -out, soffit), (front, out, soffit), (front, out, top), (front, -out, top))
    panel(concrete, (0, 0, 1), (front, -out, top), (front, out, top), (back, out, top), (back, -out, top))
    panel(concrete, (1, 0, 0), (back, -out, foot), (back, out, foot), (back, out, top), (back, -out, top))
    panel(concrete, (0, 0, -1), (front, -half, soffit), (front, half, soffit), (MOUTH_DARK_M, half, soffit), (MOUTH_DARK_M, -half, soffit))
    panel(dark, (-1, 0, 0), (MOUTH_DARK_M, -half, foot), (MOUTH_DARK_M, half, foot), (MOUTH_DARK_M, half, soffit), (MOUTH_DARK_M, -half, soffit))


def build(stretch: str) -> tuple[bpy.types.Object, float, float, str | None]:
    plan = json.loads((DATA / stretch / "freeway.json").read_text())
    plan["carriageways"] = [c for c in plan["carriageways"] if c.get("osm_way") not in MODELLED]
    listed = DATA / stretch / "freeway_in_sight.json"
    more = json.loads(listed.read_text()) if listed.exists() else {"under": {}, "further": []}
    in_sight, laid = more["under"], 0
    plan["carriageways"] = joined(plan["carriageways"] + more["further"])
    concrete = material("oa_freeway_concrete", image=DATA / "tex" / "freeway_concrete.jpg", rough=0.9)
    roads = {n: material(f"oa_freeway_road_{n}", image=DATA / "tex" / f"freeway_road_{n}.jpg", rough=0.95)
             for n in {c["road"] for c in plan["carriageways"]}}
    dark = material("oa_freeway_joint", JOINT_COLOUR, rough=0.95)
    earth = material("oa_bank", image=DATA / "tex" / "freeway_bank.jpg", rough=0.95)
    bare = material("oa_bank_bare", image=DATA / "tex" / "freeway_earth.jpg", rough=0.95)
    near_at = drawn_height(near_ground())
    plan["carriageways"] = onto_streets(plan["carriageways"], tri_height(street_tris()), near_at)
    room = Room(plan["carriageways"])
    drawn_at = drawn_everywhere(tri_height(raised_tris()), drawn_everywhere(near_at, tri_height(far_ground())))
    cars = car_lanes(json.loads((ROOT / "assets" / "sf" / "road_traffic.json").read_text())["lanes"])
    b = Builder()
    flare = flares(plan["carriageways"], room.track)
    reach = room.half + np.concatenate(flare)
    for way, (c, wider) in enumerate(zip(plan["carriageways"], flare)):
        p, ahead = np.array([q[:3] for q in c["points"]], float), np.array([q[5:7] for q in c["points"]], float)
        p[:, 2] = room.sunk(way, p, ahead)
        near = np.array([q[4] for q in c["points"]], bool)
        shared, outer = room.shared(way, p, ahead, reach), functools.partial(room.outer, way)
        further = np.array([in_sight.get(f"{x:.2f},{y:.2f}", np.nan) for x, y in p[:, :2]])
        seen = np.isfinite(further)
        laid_on = np.ones(len(p), bool) if c["bridge"] else np.zeros(len(p), bool)  # where the road itself is drawn
        for r in [] if c["bridge"] else runs(near | seen):
            if r.stop - r.start >= 2:
                laid_on[r] = True
        # only there: off it the strips lay alone in the air, 900 m from the track at s 22000
        over = edges_on_lanes(room, way, c, p, ahead, wider, shared[0])
        hide_edge_lines(b, c, p, ahead, roads, wider, shared[0], tuple(o & laid_on for o in over))
        # The plan's ground is the terrain model's; the near tiles drawn in the game may lie metres lower (let down under
        # roads, or made from other data). Beside I-80 at s 38000 to 39100 a road 2.8 m over them had no sides, and one saw
        # under it. So walls, banks, columns and abutments reach the lower of the two (past the tiles, the far ground).
        drawn = np.fmin.reduce([lowest_beside(drawn_at, offset_line(p, d, ahead)) for d in (0.0, c["width"] / 2 + wider, -c["width"] / 2 - wider)])
        if c["bridge"]:
            deck(b, c, p, ahead, fenced(c), concrete, roads, wider, functools.partial(outer, ahead=ahead), shared, [dark if (way, e) in room.met else None for e in (0, -1)])
            for foot in c["columns"]:
                close = bool(near[int(np.hypot(*(p[:, :2] - foot[:2]).T).argmin())])
                under = drawn_at(np.array([foot[:2]]))[0]
                column(b, [foot[0], foot[1], float(np.fmin(foot[2], under)), foot[3]], c["depth"], concrete, 8 if close else 4)
            ground = np.fmin([q[3] for q in c["points"]], drawn)
            for walled, q, g in zip(c["walls"], (p, p[::-1]), (ground[0], ground[-1])):
                if walled:
                    end_wall(b, c, q, g, concrete)
        else:
            laid += int(seen.sum())
            planned = np.where(seen, further, [q[3] for q in c["points"]])
            ground = np.where(drawn > planned + RAISED_M, drawn, np.fmin(planned, drawn))  # else a bank went down through raised land and out over the tracks
            c = {**c, "bare": bool(seen.any())}
            on_ground(b, c, p, ahead, ground, near | seen, concrete, roads, bare if c["bare"] else earth, functools.partial(room.beside, way), wider, outer, shared,
                      without_cars(falls(p, ahead, c["width"] / 2 + wider, drawn_at), p, ahead, c["width"] / 2 + wider, cars) if c["road"].isdigit() else None)
            if "mouth" in c:
                tunnel_mouth(b, c, p, concrete, dark)
    obj = b.to_object(f"open_air_freeway_{stretch}")
    s0 = min(c["s0"] for c in plan["carriageways"])
    s1 = max(c["s1"] for c in plan["carriageways"])
    obj["s0"], obj["s1"] = s0, s1
    assert laid >= 0.95 * len(in_sight), f"only {laid} of {len(in_sight)} listed points are on a road: run pipeline/freeway_in_sight.py again"
    log(f"{stretch}: {len(plan['carriageways'])} carriageways, {laid} points laid further off, {sum(len(c['columns']) for c in plan['carriageways'])} columns")
    return obj, s0, s1, plan["route"]


def export(stretch: str, obj: bpy.types.Object, s0: float, s1: float, route: str | None) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    path = out_folder(ARGS, OUT) / f"freeway_{stretch}.glb"
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    wanted = dict(filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_texcoords=True,
                  export_normals=True, export_materials="EXPORT", export_image_format="AUTO", export_jpeg_quality=85,
                  export_extras=True, export_apply=False, export_cameras=False, export_lights=False, export_animations=False)
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})
    parts = cut_freeway.cut(path, path.parent, stretch) if stretch in cut_freeway.CUTS else [(path, s0, s1)]
    if "--install" in ARGS:
        cut_freeway.register(parts, route, MODELS_D)
    for part, _, _ in parts:
        log(f"wrote {part} ({part.stat().st_size / 1e6:.1f} MB){'' if '--install' in ARGS else ', a trial'}")


def check() -> None:
    """A column under a deck too low for it is skipped; a road level with the ground has no walls, one over it has."""
    b, east = Builder(), np.tile([1.0, 0.0], (3, 1))
    flat = np.array([[0.0, 0.0, 10.0], [5.0, 0.0, 10.0], [10.0, 0.0, 10.0]])
    deck(b, {"width": 8.0, "depth": 2.0, "road": "2"}, flat, east, np.zeros(3, bool), "concrete", {"2": "road"}, np.array([0.0, 0.5, 1.0]))
    xyz = np.vstack(b.verts)
    turn = [np.cross(xyz[f[1]] - xyz[f[0]], xyz[f[2]] - xyz[f[1]]) for f in b.faces]
    assert [t[0] < 0 for t in turn[:1]] == [True] and turn[1][0] > 0, "both ends of a deck are closed and face outwards"
    ends = xyz[xyz[:, 0] >= 10]
    assert np.isclose(np.abs(ends[:, 1]).max(), 5) and np.isclose(xyz[xyz[:, 0] < 0][:, 2], 10 - LIP_DOWN_M).all(), "a deck widens to the next one, and its road dips under it"
    b = Builder()
    road(b, {"width": 12.0, "road": "2"}, flat, east, {"2": "road"}, np.array([0.0, 1.0, 2.0]), np.zeros(3))
    y = np.vstack(b.verts).reshape(5, -1, 3)[1:4, :, 1]
    assert np.allclose(np.ptp(y, axis=1), [12, 14, 16]) and np.allclose(y[:, 1] - y[:, 0], SHOULDER_M), "a road that widens keeps its shoulders"
    b = Builder()
    column(b, [0.0, 0.0, 5.0, 7.5], 2.0, None, 8)
    pts = np.array([[0.0, 0.0, 10.0], [5.0, 0.0, 10.0], [10.0, 0.0, 10.0]])
    side_walls(b, {"width": 8.0}, pts, np.full(3, 9.9), None)
    end_wall(b, {"width": 8.0, "depth": 1.3}, pts, 9.0, None)
    assert b.count == 0
    side_walls(b, {"width": 8.0}, pts, np.array([5.0, 9.0, 9.9]), None)
    assert b.count == 20, "two pieces of wall a side and the abutment at the high end"
    b = Builder()
    side_walls(b, {"width": 8.0}, pts, np.full(3, 6.0), "wall", "earth", lambda e: np.where(e[:, 1] > 0, 20.0, 1.0))
    y = np.vstack(b.verts)[:, 1]
    assert np.isclose(y.max(), 4 + 4 * BANK_RUN) and np.isclose(y.min(), -4), "a bank where there is room, a wall where there is not"
    assert {b.mats[m] for m in b.face_mat} == {"wall", "earth"}
    beside = lambda y: {"width": 8.0, "points": [[x, y, 10.0, 0.0, True, 1.0, 0.0] for x in range(0, 20, 2)]}  # noqa: E731
    main = np.array(json.loads((ROOT / "assets" / "sf" / "centerline_red.json").read_text())["points"])
    spot = [main[np.abs(main[:, 0] - s).argmin(), 1:3] + (7.0, 0.0) for s in (24000.0, 24700.0)]
    free = Room([{**beside(5000.0), "highway": "motorway"}]).beside(0, np.array(spot))
    assert free[0] == 0 and free[1] > 0, "a concrete face where the film has one, a bank may stay elsewhere"
    side = Room([beside(5000.0), beside(5005.0)]).outer(0, np.array([[8.0, 5003.7, 10.0], [8.0, 4996.3, 10.0], [8.0, 5003.7, 16.0]]), np.tile([1.0, 0.0], (3, 1)))
    assert side.tolist() == [False, True, True], "no barrier across the lanes of the road beside"
    b = Builder()
    ahead = np.tile([1.0, 0.0], (12, 1))
    ramp = np.array([[5.0 * k, 0.0, 10.0] for k in range(12)])
    on_ground(b, {"width": 8.0, "road": "2", "highway": "motorway"}, ramp, ahead, np.full(12, 10.0), np.ones(12, bool), "wall", {"2": "road"}, "earth", None, np.zeros(12), lambda e, a: e[:, 0] < 28)
    far = [np.vstack(b.verts)[list(f), 0].max() for f, m in zip(b.faces, b.face_mat) if b.mats[m] == "wall"]
    assert far and np.isclose(max(far), 25), "a median ends where its road comes onto another road's lanes"
    b = Builder()
    fall = falls(ramp, ahead, np.full(12, 4.0), lambda xy: np.where((xy[:, 1] < 0) & (xy[:, 0] != 25), 5.0, 9.0))
    on_ground(b, {"width": 8.0, "road": "2", "highway": "motorway_link"}, ramp, ahead, np.full(12, 10.0), np.ones(12, bool), "wall", {"2": "road"}, "earth", None, np.zeros(12), lambda e, a: np.ones(len(e), bool), fall=fall)
    wall = np.vstack(b.verts)[sorted({k for f, m in zip(b.faces, b.face_mat) if b.mats[m] == "wall" for k in f})]
    crossed = without_cars((np.ones(12, bool), np.ones(12, bool)), ramp, ahead, np.full(12, 4.0), car_lanes([{"points": [27, -20, 10, 30, 27, 0, 10, 30]}]))
    assert not crossed[0].all() and crossed[1].all(), "no barrier where cars cross the edge, and it stands on the side they do not cross"
    assert np.isclose(np.ptp(wall[:, 0]), 55) and wall[:, 1].min() > -4.01 and wall[:, 1].max() < -3.3, "one barrier all along the edge of a fill, and none on the level side"
    north = {"width": 12.0, "road": "2", "highway": "motorway", "depth": 2.0, "points": [[9000.0, y, 10.0, 10.0, True, 0.0, 1.0] for y in range(0, 60, 5)]}
    south = {**north, "points": [[8991.0, y, 10.0, 10.0, True, 0.0, -1.0] for y in range(55, -5, -5)]}
    for built in (on_ground, deck):  # 9 m apart and 12 m wide: they share 3 m
        pair, both = Room([north, south]), []
        for way, c in enumerate((north, south)):
            b, q = Builder(), np.array(c["points"], float)
            more = (pair.shared(way, q[:, :3], q[:, 5:7], pair.half), )
            outer = functools.partial(pair.outer, way)
            if built is deck:
                deck(b, c, q[:, :3], q[:, 5:7], np.ones(12, bool), "wall", {"2": "road"}, np.zeros(12), functools.partial(outer, ahead=q[:, 5:7]), *more)
            else:
                on_ground(b, c, q[:, :3], q[:, 5:7], q[:, 3], np.ones(12, bool), "wall", {"2": "road"}, "earth", None, np.zeros(12), outer, *more)
            xyz = np.vstack(b.verts)
            both.append(xyz[xyz[:, 2] > 10.5][:, 0])
            lane = xyz[np.unique([f for f, m in zip(b.faces, b.face_mat) if b.mats[m] == "road"])]
            assert np.isclose(lane[:, 0].min() if way == 0 else lane[:, 0].max(), 8995.5), "each road ends in the middle of the strip"
        middle = [x[np.abs(x - 8995.5) < 3] for x in both]
        assert len(middle[0]) and np.isclose(middle[0].mean(), 8995.5) and not len(middle[1]), "one median in the middle, drawn once"
    far = [{**north, "points": [[9000.0, y, 10.0, 10.0, True, 0.0, 1.0] for y in range(0, 200, 20)]},
           {**south, "points": [[8991.0, y, 10.0, 10.0, True, 0.0, -1.0] for y in range(189, 0, -20)]}]
    give = Room(far).shared(0, *(np.array(far[0]["points"], float)[:, a] for a in (slice(3), slice(5, 7))), np.full(20, 6.0))[0]
    assert np.allclose(give, 1.5), "past the plan's ends, where the points lie 20 m apart, two directions share their strip too"
    row = lambda xy, a: [[x, y, 10.0, 0.0, True, math.cos(a), math.sin(a)] for x, y in xy]  # noqa: E731
    bridge = {"bridge": True, "points": row([(0, 0), (5, 0), (10, 0)], 0.0)}
    first, then = ({"bridge": False, "road": "1", "width": w, "points": row([(x, y) for x in xs], 0.0)} for w, xs, y in ((8.0, range(0, 65, 5), 0.0), (8.0, range(60, 125, 5), 0.2)))
    led = np.array(joined([first, then])[0]["points"], float)
    assert np.allclose(led[-1, :2], (60, 0.2)) and led[0, 1] == 0 and np.abs(np.diff(led[:, 1])).max() < 0.05, "a road is led onto the next piece of it, without a jump of its lines"
    assert np.allclose(np.array(joined([first, {**then, "width": 12.0}])[0]["points"], float)[:, 1], 0), "but not onto a road of another width"
    street = {"bridge": True, "approach": True, "points": row([(-0.3, 0.4), (-5, 1), (-10, 2), (-15, 3), (-20, 4)], math.pi - 0.1)}
    met = joined([bridge, street])[1]["points"]
    assert np.allclose(met[0][:3], [0, 0, 10]) and np.allclose(met[0][5:], [-1, 0]) and met[4] == street["points"][4], "the approach starts on the deck's own edge"
    high = {"bridge": True, "points": [[x, 0.0, 10.05, 0.0, True, 1.0, 0.0] for x in range(10, 70, 5)]}
    low_end = np.array(joined([bridge, high])[1]["points"], float)
    assert np.allclose(low_end[0, :3], [10, 0, 10]) and np.allclose(low_end[-1, 2], 10.05) and np.abs(np.diff(low_end[:, 2])).max() < 0.01, "a step between two decks is eased out"
    earth = [{"bridge": False, "road": "2", "points": [[x, 0.0, z, 9.9, True, 1.0, 0.0] for x in range(x0, x0 + 60, 5)]} for x0, z in ((0, 10.0), (55, 10.1))]
    first, then = (np.array(c["points"], float)[:, 2] for c in joined(earth))
    assert np.isclose(first[-1], 10.1) and np.isclose(first[0], 10.0) and np.allclose(then, 10.1), "on the ground the lower road comes up"
    slip = {"road": "street_1_one_49_0", "points": [[0.0, 0.0, z, 5.0] for z in (9.0, 5.6, 5.2, 4.9)]}
    assert fenced(slip).tolist() == [True, True, False, False] and fenced({**slip, "road": "2"}).all(), "no barriers across the street, a freeway's all along"
    lane = lambda x0, width: {"width": width, "road": "2", "points": [[x, 0.0, 10.0, 0.0, True, 1.0, 0.0] for x in range(x0, x0 + 65, 5)]}  # noqa: E731
    narrow, broad = flares([lane(0, 8.0), lane(60, 12.0)])
    assert np.isclose(narrow[-1], 2) and np.isclose(narrow[-5], 1) and not narrow[:4].any() and not broad.any(), "the narrower road widens"
    stem, branch, ramp = flares([lane(0, 16.0), lane(60, 12.0), lane(60, 9.0)])
    assert np.isclose(branch[0], 2) and not stem.any() and not ramp.any(), "where a road forks its widest branch meets its width, and a ramp stays as it is"
    assert not flares([lane(0, 8.0), lane(0, 16.0), lane(60, 16.0)])[0].any(), "a ramp that joins a freeway end to end keeps its width"
    slab = {**lane(0, 8.0), "highway": "motorway_link", "bridge": False}
    slab["points"] = [[*q[:2], 10.5, *q[3:]] for q in slab["points"]]
    far_end = slab["points"][-1][0]
    street_at, bare_at = (lambda q: np.where(q[:, 0] > far_end - 2, 10.0, np.nan)), (lambda q: np.full(len(q), 9.0))
    (down,), (hill,) = onto_streets([slab], street_at, bare_at), onto_streets([slab], street_at, lambda q: np.full(len(q), 10.3))
    z, z_hill = np.array(down["points"])[:, 2], np.array(hill["points"])[:, 2]
    assert np.isclose(z[-1], 10 + ON_STREET_M) and np.isclose(z[0], 10.5) and (np.diff(z) <= 0).all(), "a ramp comes down onto its street"
    assert np.isclose(z_hill.min(), 10.3 + ON_STREET_M), "but not into the ground"
    assert onto_streets([slab, lane(far_end, 8.0)], street_at, bare_at)[0]["points"][-1][2] == 10.5, "a ramp that runs on into another road stays"
    along = lambda y, width, kind: {"width": width, "highway": kind, "points": [[x, y, 10.0, 0.0, True, 1.0, 0.0] for x in range(0, 60, 5)]}  # noqa: E731
    roads = [along(0.0, 15.5, "motorway"), {**along(8.0, 11.9, "motorway_link"), "points": [[x, 8.0, 10.05, 0.0, True, 1.0, 0.0] for x in range(0, 60, 5)]},
             along(30.0, 11.9, "motorway_link")]
    merge = Room(roads)
    got = [merge.sunk(k, np.array(c["points"], float)[:, :3], np.tile([1.0, 0.0], (12, 1))) for k, c in enumerate(roads)]
    assert np.allclose(got[1], 10.0 - SINK_M) and np.allclose(got[0], 10.0) and np.allclose(got[2], 10.0), \
        "a ramp on a freeway's lanes lies under them, even one mapped a little higher; the freeway and a ramp clear of it stay"
    east, flat0 = np.tile([1.0, 0.0], (12, 1)), np.zeros(12)
    hid = []
    for k, c in enumerate(roads[:2]):
        q = np.array(c["points"], float)[:, :3]
        q[:, 2] = got[k]
        hid.append(edges_on_lanes(merge, k, c, q, east, flat0, flat0))
    assert hid[0][1].all() and not hid[0][0].any() and not (hid[1][0].any() or hid[1][1].any()), \
        "the freeway's edge on the ramp's lanes is covered, its other edge is not, and the ramp under it covers nothing"
    plain = Builder()
    hide_edge_lines(plain, {**roads[0], "road": "3"}, np.array(roads[0]["points"], float)[:, :3], east, {"3": "road"}, flat0, flat0, hid[0])
    lay = np.vstack(plain.verts)
    assert np.allclose(lay[:, 2], 10.0 + HIDE_UP_M) and lay[:, 1].min() > 7.75 - HIDE_W_M - 0.01 and lay[:, 1].max() < 7.76, "a plain strip on the left edge only"
    first, then = along(0.0, 15.5, "motorway_link"), {**along(0.0, 11.9, "motorway_link"), "points": [[x, 0.0, 10.0, 0.0, True, 1.0, 0.0] for x in range(55, 120, 5)]}
    line = Room([{**c, "bridge": True} for c in (first, then)])
    assert np.allclose(line.z, 10.0) and line.met == {(0, -1), (1, 0)}, "a road that runs on into the next does not drop at the joint"
    chain = Room([*roads[:2], {**along(14.0, 8.0, "motorway_link"), "points": [[x, 14.0, 10.05, 0.0, True, 1.0, 0.0] for x in range(0, 60, 5)]}])
    assert np.allclose(chain.z[chain.way == 2], 10.0 - 2 * SINK_M), "a ramp on a sunk ramp's lanes lies under that one too, not level with it"
    left = chain.on_lanes(1, np.array([[x, 13.95, 10.0 - SINK_M] for x in range(0, 60, 5)], float), east)
    assert left.all(), "the sunk ramp's edge over the lower ramp's lanes is covered"
    ramp = np.array([[x, 6.0, 10.0 + 0.04 * max(150 - x, 0)] for x in range(0, 200, 5)], float)
    down = Room([{"width": 26.0, "highway": "motorway", "points": [[x, 0.0, 10.0, 0, True, 1.0, 0.0] for x in range(0, 200, 5)]},
                 {"width": 8.0, "highway": "motorway_link", "points": [[*q, 0, True, 1.0, 0.0] for q in ramp]}]).sunk(1, ramp, np.tile([1.0, 0.0], (40, 1)))
    assert np.abs(np.diff(down)).max() < 5 * (0.04 + SINK_GRADE) + 1e-6 and np.allclose(down[-10:], 10.0 - SINK_M) and down[0] == 16.0, "a ramp comes down onto a freeway without a step"
    back = Room([along(0.0, 15.5, "motorway"),{**along(8.0, 11.9, "motorway_link"), "points": [[x, 8.0, 10.0, 0.0, True, -1.0, 0.0] for x in range(0, 60, 5)]}])
    assert np.allclose(back.sunk(1, np.array([[x, 8.0, 10.0] for x in range(0, 60, 5)], float), np.tile([-1.0, 0.0], (12, 1))), 10.0), "not under the other direction"


def main() -> None:
    if "--check" in ARGS:
        check()
        log("checks pass")
        return
    out_folder(ARGS, OUT)  # before the long build
    bpy.ops.wm.read_factory_settings(use_empty=True)
    stretch = ARGS[ARGS.index("--stretch") + 1]
    from fresh import require_fresh  # noqa: PLC0415
    require_fresh([DATA / stretch / "freeway.json"], ROOT / "pipeline" / "open_air_freeway.py",
                  f"pipeline/open_air_freeway.py --stretch {stretch}")
    export(stretch, *build(stretch))


if __name__ == "__main__":
    main()
