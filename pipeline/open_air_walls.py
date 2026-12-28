"""Retaining walls beside the open track, found in the USGS 3DEP lidar's bare-earth model (
the tall wall on the right from Colma toward Daly City, Cab Cam yYVpPqd66FA at 100 to 105 s).

Run with the lidar environment after pipeline/open_air_lidar.py and open_air_plan.py:
  tools/lidar/.venv/bin/python pipeline/open_air_walls.py --stretch red_south [--check]
then build it: ... blender/build_open_air_walls.py -- --stretch red_south

Every SAMPLE_M along the track that is neither in a tunnel nor on an aerial, on each side, the
ground is read outward from CLEAR_M past the outer track's centre. The walls stand inside the edge
of the drawn track bed (at s -4300 the lidar puts the face 4.5 m from the centre, the bed reaches 5). A wall is where the ground climbs STEP_M
within RISE_RUN_M, steeper than any cut slope; its face stands there and its top is the ground just
behind it. Runs shorter than MIN_RUN_M are dropped (a kerb, a ramp, a noisy cell), and the face's
line and top are smoothed along the run. OpenStreetMap's barrier=wall and barrier=retaining_wall
ways are matched to each run (osm_ways, within OSM_MATCH_M) as a check on what the lidar found:
OSM draws the wall at the side of the track bed, a few metres from where the lidar shows it.
Walls the lidar cannot find are set by hand in PARAPETS: barriers standing free of the ground, a wall hidden by trees,
low walls under STEP_M by the subway mouths, and walls on a bridge. PANELS puts a chain-link fence
on a wall's top, and walks() lays the walkways and ledges beside the track (WALKS, LEDGES).

Reads  data/open_air/<stretch>/lidar_s*.npz, the OSM cache of open_air_plan.py.
Writes data/open_air/<stretch>/walls.json and data/open_air/tex/wall_concrete.jpg.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from scipy.ndimage import median_filter, uniform_filter1d

import build_centerline as bc
import open_air_data as oa
import red_line_ground as rg
from open_air_freeway import s_range, sample
from open_air_plan import Tile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "blender"))
from fresh import loaded_hash, stamp  # noqa: E402  (each output's stamp, read by the builds)
loaded_hash(Path(__file__))  # the code that runs is the code the stamps name
import procedural_textures as pt  # noqa: E402

SAMPLE_M = 2.0
CLEAR_M = 2.0  # a BART car is 126 in (3.2 m) wide at the body (bart.gov System Facts), so no wall stands closer to a track's centre
SEARCH_M, STEP_DX = 17.0, 0.5  # read the ground this far out from there, every STEP_DX
# The Colma yard's left wall swings away from us as the yard widens, 23 m to 43 m out, and stands to the street 8 m up (lidar; the
# film shows it pale behind the yard at s -4920 and -4740): (side, from s, to s, metres out)
FAR_SEARCH = (("left", -4814.0, -4730.0, 46.0),)
STEP_M, RISE_RUN_M = 2.0, 1.0  # a wall: the ground climbs 2 m within 1 m (a cut slope is 1.5 to 1 or flatter)
MIN_RUN_M = 20.0
GAP_M = 10.0  # a wall's gaps up to this long are filled (a missed sample, a drain); none across a tunnel or aerial
SMOOTH_SAMPLES = 9  # 18 m running median, then mean, of the face's offset and top
OSM_MATCH_M = 10.0
# Sampled every SAMPLE_M, a wall that runs into a tunnel stopped up to 2 m short of the headwall, and the sky showed
# between them from the air (17 wall ends, 0.27 to 2.13 m short). A run with a mouth this near its end is
# carried on along the track to the mouth.
MOUTH_REACH_M = 1.5 * SAMPLE_M
# Colour: the wall in the Cab Cam is in full sun and reads (205, 208, 209), which the sim's overcast light
# could only show from an albedo above 1 (pipeline/grade_model.py's inverse(); the sky is set elsewhere).
# So it takes new concrete's albedo, 0.35 to 0.40 (US EPA, Reducing Urban Heat Islands: Compendium of
# Strategies, "Cool Pavements", 2008, table 1), at the half that fits daylit concrete
# in the sim: about 0.19, neutral grey as the film shows it.
WALL = (121, 121, 118)
# A chain-link fence stands on the concrete on the right from Daly City Yard toward the portal at s -3984 (the sharp
# film, Tunnel Vision, 749 to 771 s; in the blurred Cab Cam it looks like clear
# panels). Its height is the common 6 ft, ASSUMED. Before the Oakland subway's south mouth both cut walls carry a
# tall one (Cab Cam north 278.25 and 279.25 s, south 158.75 and 160.75 s): over the walls' tops from s 21340
# to 21420 the lidar's highest returns stand 2.7 to 3.2 m on the right and 3.2 to 3.4 m on the left. On the right the
# same fence starts at s 21180, on a low wall at the fill's top edge (Cab Cam north 277.25 to 278.25 s).
# (side, s0, s1, height over the cap)
PANEL_M = 1.83
SCREEN_M = 2.5
PANELS = (("right", -4560.0, -4032.0, PANEL_M), ("right", -3628.0, -3480.0, PANEL_M),  # both by the film every 50 m, 749 to 818 s
          ("right", -2130.0, -1842.0, PANEL_M), ("right", -5194.0, -5124.0, PANEL_M),
          ("right", 21180.0, 21440.0, 2.9), ("left", 21280.0, 21440.0, 3.3),
          # The Berkeley subway's mouths: a brown metal screen tops both cut walls (Cab Cam north
          # 356.4 s at Adeline, 397.5 s at Westbrae). Its height by eye off a photo from the path beside it (Commons
          # File:Ohlone_Greenway_in_North_Berkeley_2786_02.JPG, CC0).
          ("right", 27420.0, 27474.0, SCREEN_M), ("left", 27430.0, 27474.0, SCREEN_M),
          ("right", 32402.0, 32600.0, SCREEN_M), ("left", 32402.0, 32600.0, SCREEN_M))
# Barriers that stand free beside the track, so the bare-earth model does not show them. Read from the
# lidar's surface model: a crest 2.9 m outside the far track's centre, 4.3 m over the track bed at s -3640, 2.4 m at
# -3560 and 1.4 to 1.6 m from -3540 to -3360, with the freeway's bank falling away behind. Heights here are over the
# rail (0.3 m over the bed). Distance is from the track because our centreline lies about 2.3 m left of the lidar's there.
# The second: a pale block wall under a row of trees past the underpass at s 39340 to 39380 (Cab Cam yYVpPqd66FA at
# 436.4 to 437.1 s). The trees hid its face from the lidar, whose bare earth draws a bank there from 7 to
# 12 m out; where they thin (s 39560 to 39700) it has a crest 10 to 12.5 m out, 1.2 to 2.6 m over the rail.
PARAPETS = (# From the SFO viaduct to the San Bruno tunnel. Offsets and tops are the crests of the lidar's surface model every
            # 20 m; the film (Tunnel Vision, 166 to 187 s) has the same walls. On the right a low one at the edge of the fill, which
            # ends at the way in for BART's road vehicles; on the left the far wall, beyond the southbound track's ramp.
            ("right", ((-14376.0, 0.4, 3.6, 3.0), (-14350.0, 1.0, 4.9, 3.0), (-14300.0, 1.4, 5.3, 3.0), (-14240.0, 1.2, 5.2, 3.0), (-14180.0, 1.5, 5.0, 3.0))),
            ("left", ((-14300.0, 1.6, 6.8, 2.2), (-14280.0, 1.7, 6.4, 2.2), (-14240.0, 1.7, 6.7, 2.0), (-14200.0, 1.9, 6.4, 1.9), (-14140.0, 2.1, 6.7, 1.6),
                      (-14100.0, 2.6, 7.0, 1.4), (-14068.0, 3.0, 7.1, 1.4))),
            ("left", ((-3640.0, 4.0, 2.9), (-3560.0, 2.1, 2.9), (-3540.0, 1.2, 2.9), (-3360.0, 1.2, 2.9))),  # s, top over the rail, metres out[, foot under it]
            # Either side of the box at s -3984 to -3953 the film (Tunnel Vision, 776 to 782 s) has the trench's left wall
            # beyond the third track, where the lidar's step is under STEP_M. Heights read off the film.
            ("left", ((-4062.0, 2.2, 2.9), (-3988.0, 2.6, 2.9))), ("left", ((-3950.0, 3.2, 2.9), (-3922.0, 3.5, 2.9))),
            # The tall wall on the left into Balboa Park's box (film, 1082 to 1088 s) runs on past the runs found: the
            # lidar's ground is already up 2 m outside the far track, inside CLEAR_M, and stands 5.6 to 6.5 m over the rail
            # behind it from s -232 to -166 (a gap there showed the bank). And the low one on the right down to
            # the viaduct at s -1616 (1006 s), where the step falls under STEP_M.
            ("left", ((-266.0, 5.4, 2.5), (-230.0, 5.8, 2.5), (-172.0, 6.4, 2.5), (-140.0, 7.0, 2.4), (-110.0, 7.5, 2.3), (-72.0, 7.9, 2.3))),
            # From the box south of Colma over the bridge to Colma. Offsets and tops are the crests of the
            # lidar's surface model, 2.9 to 3.3 m over the rail all the way: on the right 7 m out by the mouth, where a
            # slab lies beside the track, then about 4 m, and low under its fence from s -5195 (film, 652 s); on the left
            # drawing away from the far track up to s -5158. On the bridge their feet reach the girders' undersides.
            ("right", ((-5446.0, 2.9, 7.5, 1.2), (-5412.0, 2.9, 7.0, 2.1), (-5402.0, 3.0, 4.3, 2.1), (-5370.0, 3.2, 4.1, 2.1),
                       (-5330.0, 3.1, 4.3, 2.1), (-5300.0, 2.9, 4.0, 2.1), (-5262.0, 2.9, 4.0, 2.1), (-5236.0, 2.7, 3.7, 2.1),
                       (-5210.0, 2.3, 3.5, 2.1), (-5194.0, 1.3, 3.4, 2.1), (-5124.0, 1.3, 3.4, 1.2))),
            # Between the two walls the lidar finds on the right by the Colma yard (OSM's retaining wall to s -4786, 9.2 m over
            # the rail, and the next from -4768, 6.35 m), the ground stands up to 9.2 m 2.8 m out with no wall in front, so its
            # cut edge showed. Tops and offsets are those two walls' ends.
            ("right", ((-4786.0, 9.2, 2.77), (-4768.0, 6.35, 2.67))),
            ("left", ((-5446.0, 3.0, 2.1, 1.2), (-5412.0, 3.1, 2.1, 2.1), (-5400.0, 3.1, 2.4, 2.1), (-5380.0, 3.1, 2.8, 2.1),
                      (-5360.0, 3.2, 3.6, 2.1), (-5340.0, 3.2, 4.6, 2.1), (-5320.0, 3.1, 5.5, 2.1), (-5300.0, 2.9, 6.4, 2.1),
                      (-5260.0, 2.9, 6.1, 1.2), (-5230.0, 2.9, 5.8, 1.2), (-5200.0, 2.9, 6.1, 1.2), (-5158.0, 2.9, 7.0, 1.2))),
            ("right", ((-1734.0, 2.7, 4.8), (-1700.0, 2.5, 4.6), (-1660.0, 1.6, 4.4), (-1630.0, 1.1, 4.2))),
            ("right", ((39384.0, 3.0, 7.0), (39440.0, 3.0, 7.5), (39500.0, 2.8, 9.0), (39560.0, 2.6, 11.5), (39640.0, 2.4, 10.0), (39700.0, 1.4, 9.3))),
            # North of Daly City a low kerb holds the foot of the bank on the right, with the line's chain-link fence on it
            # (film, Tunnel Vision, at s -2000). The lidar's ground starts to climb 5.6 to 8 m out; its height is read off the film.
            ("right", ((-2130.0, 0.6, 6.8), (-2050.0, 0.6, 7.5), (-2000.0, 0.7, 7.8), (-1900.0, 0.7, 7.3), (-1842.0, 1.0, 5.5))),
            # Before the Oakland subway's south mouth the two cut walls begin low, under STEP_M, and carry the tall fence:
            # on the left from s 21280, on the right from s 21180. There a low wall at the fill's top edge,
            # right beside the ballast, carries it into the cut on the cut wall's line, 3 m out (Cab Cam north 277.25 to
            # 278.25 s). Up to s 21276 its top stands 0.5 m under the rail, over our near ground (near_s21000), and its foot
            # goes under the lowest of that ground. From s 21280 the tops are the lidar's ground behind the walls plus the
            # coping, out to where its fence stands.
            ("right", ((21180.0, -0.5, 3.0, 1.2), (21188.0, -0.5, 3.0, 1.2), (21192.0, -0.5, 3.0, 1.5), (21196.0, -0.5, 3.0, 1.7),
                       (21200.0, -0.5, 3.0, 1.5), (21204.0, -0.5, 3.0, 1.2), (21208.0, -0.5, 3.0, 1.5), (21212.0, -0.5, 3.0, 1.5),
                       (21216.0, -0.5, 3.0, 1.2), (21228.0, -0.5, 3.0, 1.5), (21232.0, -0.5, 3.0, 1.6), (21236.0, -0.5, 3.0, 1.5),
                       (21240.0, -0.5, 3.0, 1.2), (21276.0, -0.5, 3.0, 1.2),
                       (21280.0, 0.4, 3.0, 1.2), (21300.0, 1.2, 3.0, 1.2), (21326.0, 2.2, 3.0, 1.2))),
            ("left", ((21280.0, 0.6, 2.5), (21300.0, 1.5, 2.5), (21324.0, 2.2, 2.5))),
            # The last 50 m before the Berkeley subway's Adeline mouth: the lidar's street stands only
            # 0.7 to 1.7 m over the rail, under STEP_M, from 3 m out on the right and 2 to 3 m past the other track on
            # the left. And the left wall out of the Westbrae mouth, whose face 2 to 3 m past the other
            # track climbs too gently for RISE_RUN_M; the right one is found.
            ("right", ((27420.0, 0.3, 3.0), (27440.0, 0.7, 3.0), (27460.0, 1.3, 3.0), (27474.0, 1.6, 3.0))),
            ("left", ((27430.0, 0.4, 2.5), (27460.0, 0.8, 2.5), (27474.0, 1.5, 2.5))),
            ("left", ((32402.0, 3.2, 2.5), (32420.0, 2.5, 2.5), (32440.0, 2.1, 2.5), (32460.0, 1.2, 2.5), (32480.0, 0.5, 2.5),
                      (32600.0, 0.5, 2.5))),
            # Past the found right wall a low wall carries the fence on toward the aerial at s 32610 (Cab Cam north 397.4 s:
            # about a metre of pale concrete with a tall brown fence on it; the lidar's surface has a crest 2.6 m over the
            # rail 3 m out at s 32480 to 32500, while its ground falls away under the rail from s 32510).
            ("right", ((32450.0, 2.0, 3.0), (32470.0, 1.4, 3.0), (32490.0, 1.0, 3.0), (32600.0, 1.0, 3.0))))
# Beside a tunnel mouth a wall starts at the top of the mouth's face and runs down to its own height: at Adeline the
# walls reach the tunnel's roof, and at Westbrae they are lower than the cab's camera a few metres out (Cab Cam north 356.4 and
# 397.5 s). How long it stays up and how steeply it falls is ASSUMED. The faces' tops over the rail are blender/tunnel_layout.py's.
FACE_TOP_M, FACE_TOPS = 6.45, {-3984: 12.1, -3953: 12.1, -3779: 9.0, 25639: 5.1}
WING_UNDER_M = 0.02  # that much under the coping's top, which reaches over the wall: in one plane the two flicker
WING_FLAT_M, WING_FALL, WING_NEAR_M = 1.5, 0.5, 3.0  # an end within WING_NEAR_M of a mouth stands beside it
WING_MOST_M = 5.5  # a wall further under the top than this is no wing: it holds the trench below a road's box (s -3984 and -3953)
WINGS_NOT = (-5451, -14065)  # the lidar's crests beside the first stay low right up to it (PARAPETS); by the second the wall stands
# 3 m clear of the face, where a raised end would be a lone spike
PANEL_LEAST_M = 0.3
# The trench from Colma to the viaduct by Daly City, in the same film at 734 to 818 s: a concrete walk with a railing
# between our track and the next one, and a ledge along the foot of the right wall. Widths and the walk's height ASSUMED from
# the film against the 1.676 m gauge. The ledge is lower than the walk: at s -4080 and -3430 the film's camera, 1.93 m over the
# rail, sees its near edge 1.7 times as far out as down, so with that edge clear of the cars it is 0.1 to 0.2 m over the rail.
# Where each railed walk starts and stops is read off the same film, good to about 2 m.
WALKS = ((-4526.0, -4094.0), (-4024.0, -3986.0), (-3950.0, -3782.0), (-3584.0, -3252.0))
LEDGES = ((-4768.0, -4670.0), (-4560.0, -3986.0), (-3950.0, -3782.0), (-3628.0, -3318.0))
# Along both walls on the bridge south of Colma a wide ledge at the height of a car's floor: the lidar's
# surface is flat 1.2 to 1.4 m over the rail there, up to 1.9 m wide, and the film shows its edge (640 to 648 s). The left one
# stops where the side track (data/red_line/corridor/track_08.json), whose switch lies at s -5356, comes beside it.
HIGH_LEDGES = (("right", -5400.0, -5240.0), ("left", -5392.0, -5340.0))
HIGH_LEDGE_UP_M, HIGH_LEDGE_W_M, TRACK_CLEAR_M = 1.35, 1.9, 2.15
# The floor of that bridge from wall to wall (film, 640 to 648 s; the lidar's surface is closed there too). It lies just
# under the girders' own floor, 0.45 m under the rail (blender/build_red_aerial.py FLOOR), and shows between them.
DECKS = ((-5444.0, -5262.0),)
DECK_UNDER_M = 0.47
WALK_IN_M, WALK_W_M, WALK_UP_M, LEDGE_UP_M, NEXT_TRACK_M = 1.95, 0.9, 0.45, 0.15, (4.35, 8.0)  # the last: how far off the next track may be
# From the short tunnel's north mouth to the viaduct the lidar's face stands 5 to 6.7 m right of our track. In the film
# (every 60 m from s -3620 to -3340) a ledge about 1 m wide lies between the
# track bed and the wall, so there the wall stands this far from the track's centre instead. The strip between
# it and the lidar's face is closed at the height of the wall's top. (side, a place inside the run, metres out)
PULLED_IN = (("right", -3500.0, 3.2),)
# North of Colma's road bridge the street on the left reaches out over the yard's outer tracks (data/red_line/corridor's track_29
# and track_36), so the lidar's face there is the edge of a slab. The wall under it stands further back, behind those tracks
# (film, Tunnel Vision, at s -4708). The slab's underside is measured in that picture: 5.1 m over the rail. The
# wall clears the tracks' middles by 2.4 m or more and meets the left edge of the yard's mouth (mouth_ground.YARD_MOUTHS). From
# s -4680 on the lidar reads the edge of the tunnel's roof, and in the film the slab ends and the wall stands up to the street.
# (side, a place inside the run, where the slab ends, the lower wall's (s, metres out) up to the mouth)
RECESSES = (("left", -4700.0, -4680.0, ((-4814.0, 43.0), (-4800.0, 35.8), (-4790.0, 33.2), (-4780.0, 30.4),
                                          (-4770.0, 28.3), (-4760.0, 26.4), (-4750.0, 24.6), (-4738.0, 23.4), (-4722.0, 22.2), (-4704.0, 22.2), (-4680.0, 22.8), (-4668.36, 23.3))),)
SOFFIT_M = 5.1
FILL_UNDER_M = 0.05  # the strip lies this far under the wall's cap, so that the two are not in one plane
PARAPET_FOOT_M = 1.2  # its foot this far under the rail, unless a point gives its own: out there the ground is lower than the track bed
COPING_M = 0.3  # blender/build_open_air_walls.py adds this to every top
TEX = oa.OUT / "tex" / "wall_concrete.jpg"


def find_face(rel: np.ndarray) -> tuple[int, float, float] | None:
    """In a profile of ground heights over the rail, read outward every STEP_DX: (index of the
    face, ground at its foot, ground on top) for the first climb of STEP_M within RISE_RUN_M."""
    k = round(RISE_RUN_M / STEP_DX)
    for i in range(len(rel) - k - 2):
        if np.isfinite(rel[i]) and np.isfinite(rel[i + k]) and rel[i + k] - rel[i] >= STEP_M:
            top = np.nanmedian(rel[i + k:i + k + 3])
            return i + k // 2, float(rel[i]), float(top)
    return None


def runs(found: np.ndarray, breaks: np.ndarray | None = None) -> list[slice]:
    """Slices of consecutive True of at least MIN_RUN_M, after filling gaps of up to GAP_M; a run
    never crosses a break (breaks[j]: sample j does not follow sample j - 1 along the open track)."""
    found = found.copy()
    breaks = np.zeros(len(found), bool) if breaks is None else breaks
    edges = np.flatnonzero(np.diff(np.r_[1, found.astype(int), 1]))
    for a, b in zip(edges[::2], edges[1::2]):  # each gap [a, b)
        if 0 < a and b < len(found) and (b - a) * SAMPLE_M <= GAP_M and not breaks[a:b + 1].any():
            found[a:b] = True
    starts = np.flatnonzero(found & (np.r_[True, ~found[:-1]] | breaks))
    out = []
    for a in starts:
        b = a + 1
        while b < len(found) and found[b] and not breaks[b]:
            b += 1
        if (b - a) * SAMPLE_M >= MIN_RUN_M:
            out.append(slice(int(a), int(b)))
    return out


def panels(side: str, s: np.ndarray) -> np.ndarray:
    """The fence's height over the concrete at each s on one side (0 where there are none)."""
    out = np.zeros(len(s))
    for sd, a, b, height in PANELS:
        if sd == side:
            out[(s >= a) & (s <= b)] = height
    return out


def parapets(line: rg.Line, span: tuple[float, float], mouths: np.ndarray = np.empty(0)) -> list[dict]:
    """PARAPETS inside the span, as runs like those walls() finds, each carried to a tunnel mouth (mouths_of) next to an end."""
    out = []
    for side, tops in PARAPETS:
        at, height, out_m, *under = np.array(tops).T
        if not span[0] <= at[0] < span[1]:
            continue
        s = np.arange(at[0], at[-1] + SAMPLE_M / 2, SAMPLE_M)
        i = np.abs(line.s[:, None] - s).argmin(axis=0)
        sign = 1 if side == "left" else -1
        off = np.maximum(0, sign * line.off[i]) + np.interp(s, at, out_m)
        xy = line.xy[i] + (sign * off)[:, None] * np.column_stack([-line.t[i, 1], line.t[i, 0]])
        top = line.u[i] + np.interp(s, at, height) - COPING_M
        foot = line.u[i] - (np.interp(s, at, under[0]) if under else PARAPET_FOOT_M)
        run = {"side": side, "s0": float(at[0]), "s1": float(at[-1]), "osm_ways": [],
               "points": [[round(float(x), 2), round(float(y), 2), round(float(b), 2), round(float(z), 2), float(f)]
                          for (x, y), b, z, f in zip(xy, foot, top, panels(side, s))]}
        out.append(to_mouths(run, s, line.t[i], line.u[i], mouths))
    return out


def next_track(line: rg.Line, i: np.ndarray) -> np.ndarray:
    """How far left of ours the next track runs at samples i: the other Red track or a pocket track (OSM's,
    data/red_line/corridor), infinity where there is none."""
    rows = json.loads((bc.DATA / "red_line" / "corridor" / "tracks.json").read_text())["tracks"]
    pts = np.vstack([json.loads((bc.DATA / "red_line" / "corridor" / f"{r['name']}.json").read_text())["points"] for r in rows])[:, 1:3]
    left = np.where(line.off[i] > 2, line.off[i], np.inf)
    for j, k in enumerate(i):
        rel = pts - line.xy[k]
        across = line.t[k, 0] * rel[:, 1] - line.t[k, 1] * rel[:, 0]
        beside = (np.abs(rel @ line.t[k]) < 3) & (across > 2) & (across < left[j])
        left[j] = across[beside].min(initial=left[j])
    return left


def walks(line: rg.Line, span: tuple[float, float], found: list[dict]) -> list[dict]:
    """WALKS and LEDGES inside the span: [{s0, s1, rail, points: [x, y of the edge by our track, x, y of the far edge, rail height]}]."""
    out = []
    for a, b, rail in [(*w, ws is WALKS) for ws in (WALKS, LEDGES) for w in ws if span[0] <= w[0] < span[1]]:
        i = np.abs(line.s[:, None] - np.arange(a, b + SAMPLE_M / 2, SAMPLE_M)).argmin(axis=0)
        normal = np.column_stack([-line.t[i, 1], line.t[i, 0]])
        if rail:
            off = next_track(line, i)
            ok, near, far = (off > NEXT_TRACK_M[0]) & (off < NEXT_TRACK_M[1]), np.full(len(i), WALK_IN_M), np.full(len(i), WALK_IN_M + WALK_W_M)
        else:
            face = np.array([p[:2] for w in found if w["side"] == "right" for p in w["points"]])
            away = np.hypot(*(face[:, None] - line.xy[i][None]).T).min(axis=1)
            ok, near, far = (away > WALK_IN_M + 0.3) & (away < 8.0), np.full(len(i), -WALK_IN_M - 0.2), -away
        for r in runs(ok):
            ok_r = ok[r]
            near_r, far_r = (np.interp(np.arange(len(ok_r)), np.flatnonzero(ok_r), v[r][ok_r])[:, None] for v in (near, far))
            xy, n = line.xy[i[r]], normal[r]
            out.append({"s0": float(line.s[i[r]][0]), "s1": float(line.s[i[r]][-1]), "rail": rail, **({} if rail else {"up": LEDGE_UP_M, "handrail": True}),  # blender/wall_fittings.py
                        "points": np.column_stack([xy + near_r * n, xy + far_r * n, line.u[i[r]]]).round(2).tolist()})
    return out


def along(line: rg.Line, a: float, b: float) -> tuple[np.ndarray, np.ndarray]:
    """The line's samples every SAMPLE_M from a to b, and the direction to the left of the track at each."""
    i = np.abs(line.s[:, None] - np.arange(a, b + SAMPLE_M / 2, SAMPLE_M)).argmin(axis=0)
    return i, np.column_stack([-line.t[i, 1], line.t[i, 0]])


def face_offset(line: rg.Line, i: np.ndarray, normal: np.ndarray, found: list[dict], side: str) -> np.ndarray:
    """How far left of our track (right is negative) the nearest wall of that side stands at samples i."""
    face = np.array([p[:2] for w in found if w["side"] == side for p in w["points"]])
    rel = face[None] - line.xy[i][:, None]
    beside = np.abs(np.einsum("ijk,ik->ij", rel, line.t[i])).argmin(axis=1)
    return np.einsum("ik,ik->i", rel[np.arange(len(i)), beside], normal)


def high_ledges(line: rg.Line, span: tuple[float, float], found: list[dict]) -> list[dict]:
    """HIGH_LEDGES inside the span, as walks() gives its own, each with its height over the rail ("up")."""
    out = []
    for side, a, b in HIGH_LEDGES:
        if not span[0] <= a < span[1]:
            continue
        i, normal = along(line, a, b)
        sign = 1 if side == "left" else -1
        wall = sign * face_offset(line, i, normal, found, side)
        track = np.maximum(0, sign * line.off[i])
        near = np.maximum(track + TRACK_CLEAR_M, wall - HIGH_LEDGE_W_M)
        near, wall = (sign * v[:, None] * normal + line.xy[i] for v in (near, wall))
        out.append({"s0": a, "s1": b, "rail": False, "up": HIGH_LEDGE_UP_M, "points": np.column_stack([near, wall, line.u[i]]).round(2).tolist()})
    return out


def decks(line: rg.Line, span: tuple[float, float], found: list[dict]) -> list[dict]:
    """DECKS inside the span: [{s0, s1, points: [x, y at the right wall, x, y at the left wall, height]}]."""
    out = []
    for a, b in DECKS:
        if not span[0] <= a < span[1]:
            continue
        i, normal = along(line, a, b)
        right, left = (line.xy[i] + face_offset(line, i, normal, found, side)[:, None] * normal for side in ("right", "left"))
        out.append({"s0": a, "s1": b, "points": np.column_stack([right, left, line.u[i] - DECK_UNDER_M]).round(2).tolist()})
    return out


def mouths_of(line: rg.Line) -> np.ndarray:
    """The places where the track goes between a tunnel and the open (underpasses count as open, as in rg.Line)."""
    bore = line.seg_kind == "tunnel"
    return line.seg_s0[1:][bore[1:] != bore[:-1]]


def to_mouths(wall: dict, s: np.ndarray, t: np.ndarray, u: np.ndarray, mouths: np.ndarray) -> dict:
    """The wall with a point added at a tunnel mouth within MOUTH_REACH_M past either end, carried along the track's
    direction there (t, the tangents at its samples s) and rising with the rail (u). Points: x, y, foot, top, panel."""
    pts = [list(q) for q in wall["points"]]
    s0, s1 = wall["s0"], wall["s1"]
    for end, k, way in ((s1, -1, 1), (s0, 0, -1)):
        near = mouths[(way * (mouths - end) > 0) & (way * (mouths - end) <= MOUTH_REACH_M)]
        if not len(near):
            continue
        to = float(near.min() if way > 0 else near.max())
        grade = (u[-1] - u[-2]) / (s[-1] - s[-2]) if k == -1 and len(s) > 1 else (u[1] - u[0]) / (s[1] - s[0]) if len(s) > 1 else 0.0
        d, q = to - end, pts[k]
        rise = float(grade * d)
        new = [round(q[0] + d * float(t[k][0]), 2), round(q[1] + d * float(t[k][1]), 2), round(q[2] + rise, 2), round(q[3] + rise, 2), q[4]]
        pts = pts + [new] if k == -1 else [new] + pts
        s0, s1 = (s0, to) if k == -1 else (to, s1)
    return {**wall, "s0": s0, "s1": s1, "points": pts}


def walls(line: rg.Line, tiles: list[Tile], span: tuple[float, float], osm_walls: list[tuple[int, np.ndarray]]) -> list[dict]:
    m = (line.s >= span[0]) & (line.s < span[1])
    idx = np.flatnonzero(m)[::max(1, round(SAMPLE_M / float(np.median(np.diff(line.s)))))]
    kinds = line.measure(line.xy[idx])[3]
    idx = idx[(kinds != "tunnel") & (kinds != "bridge")]
    out = []
    for side in (1, -1):  # left, right of the direction of increasing s
        normal = side * np.column_stack([-line.t[idx, 1], line.t[idx, 0]])
        edge = np.where(side > 0, np.maximum(0, line.off[idx]), -np.minimum(0, line.off[idx])) + CLEAR_M
        offs = np.arange(0, max(SEARCH_M, *(far for *_, far in FAR_SEARCH)), STEP_DX)
        face = np.full((len(idx), 3), np.nan)
        for j, i in enumerate(idx):
            pts = line.xy[i] + (edge[j] + offs)[:, None] * normal[j]
            dsm, dtm = sample(tiles, pts)
            reach = max([SEARCH_M] + [far for name, a, b, far in FAR_SEARCH if (name == "left") == (side > 0) and a <= line.s[i] <= b])
            got = find_face(np.where(offs < reach, dtm - line.u[i], np.nan))
            if got is not None and got[2] >= STEP_M:  # it holds ground up above the track, not a bank below it
                face[j] = (edge[j] + offs[got[0]], got[1], got[2])
        found = np.isfinite(face[:, 0])
        breaks = np.r_[True, np.diff(line.s[idx]) > 1.5 * SAMPLE_M]
        for r in runs(found, breaks):
            ii, f = idx[r], face[r].copy()
            ok = np.isfinite(f[:, 0])
            for c in range(3):  # the filled gaps take their neighbours' face
                f[:, c] = np.interp(np.arange(len(f)), np.flatnonzero(ok), f[ok, c])
            off, top = (uniform_filter1d(median_filter(f[:, c], SMOOTH_SAMPLES, mode="nearest"), SMOOTH_SAMPLES, mode="nearest") for c in (0, 2))
            top += line.u[ii]  # the mean after the median: the half-metre steps of STEP_DX caught the sun as stripes (s 39300)
            xy = line.xy[ii] + off[:, None] * normal[r]
            near = [w for w, g in osm_walls if np.hypot(*(g[:, None] - xy[None]).T).min() < OSM_MATCH_M]
            name = "left" if side > 0 else "right"
            panel = panels(name, line.s[ii])
            wall = {"side": name, "s0": float(line.s[ii[0]]), "s1": float(line.s[ii[-1]]), "osm_ways": near,
                    "points": [[round(float(x), 2), round(float(y), 2), round(float(u - 0.5), 2), round(float(z), 2), float(pm)]
                               for (x, y), u, z, pm in zip(xy, line.u[ii], top, panel)]}
            out.append(to_mouths(wall, line.s[ii], line.t[ii], line.u[ii], mouths_of(line)))
    return out


def pulled_in(line: rg.Line, found: list[dict]) -> tuple[list[dict], list[dict]]:
    """The walls with those of PULLED_IN moved toward the track, and the strips that close the ground behind them."""
    out, fills = [], []
    for w in found:
        near = next((m for side, at, m in PULLED_IN if side == w["side"] and w["s0"] <= at <= w["s1"]), None)
        if near is None:
            out.append(w)
            continue
        old = np.array(w["points"], float)
        i = np.argmin(np.hypot(*(line.xy[:, None] - old[None, :, :2]).transpose(2, 0, 1)), axis=0)
        rel = old[:, :2] - line.xy[i]
        away = np.hypot(*rel.T)
        assert (away > near).all(), "a wall is only ever moved toward the track"
        new = old.copy()
        new[:, :2] -= (1 - near / away)[:, None] * rel
        out.append({**w, "points": new.round(2).tolist()})
        fills.append({"s0": w["s0"], "s1": w["s1"], "feet": [old[0, 2], old[-1, 2]], "points": np.column_stack([new[:, :2], old[:, :2], old[:, 3] + COPING_M - FILL_UNDER_M]).round(2).tolist()})
    return out, fills


def recessed(line: rg.Line, found: list[dict]) -> tuple[list[dict], list[dict]]:
    """The walls with those of RECESSES cut off at the slab's underside, and what lies under each slab:
    {s0, s1, points: [x, y of the slab's edge, x, y of the wall behind, that wall's foot, the slab's underside]}."""
    out, under = [], []
    for w in found:
        row = next((r for r in RECESSES if r[0] == w["side"] and w["s0"] <= r[1] <= w["s1"]), None)
        if row is None:
            out.append(w)
            continue
        side, _, ends, back = row
        sign, old, s = 1 if side == "left" else -1, np.array(w["points"], float), np.linspace(w["s0"], w["s1"], len(w["points"]))
        at, t, rail = (np.column_stack([np.interp(s, line.s, v[:, k]) for k in range(v.shape[1])]) for v in (line.xy, line.t, line.u[:, None]))
        normal = sign * np.column_stack([-t[:, 1], t[:, 0]])
        edge = np.einsum("ij,ij->i", old[:, :2] - at, normal)
        lower = np.maximum(np.interp(s, *np.array(back).T), edge)
        edge = np.where(s > ends, lower, edge)
        edge_xy, lower_xy = (at + d[:, None] * normal for d in (edge, lower))
        soffit = rail[:, 0] + SOFFIT_M
        out.append({**w, "points": np.column_stack([edge_xy, soffit, old[:, 3:]]).round(2).tolist()})
        under.append({"s0": w["s0"], "s1": w["s1"], "side": side, "points": np.column_stack([edge_xy, lower_xy, old[:, 2], soffit]).round(2).tolist()})
    return out, under


def wings(line: rg.Line, found: list[dict], mouths: np.ndarray) -> list[dict]:
    """The walls with those that end beside a tunnel mouth raised there to the top of its face, and their fence lower by as much."""
    out = []
    for w in found:
        p = np.array(w["points"], float)
        along = np.r_[0.0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]
        for end, far in (("s0", along), ("s1", along[-1] - along)):
            m = mouths[np.abs(mouths - w[end]).argmin()] if len(mouths) else np.inf
            i = 0 if end == "s0" else -1
            top = FACE_TOPS.get(round(m), FACE_TOP_M) + np.interp(m, line.s, line.u) - WING_UNDER_M if np.isfinite(m) else -np.inf
            if abs(m - w[end]) > WING_NEAR_M or round(m) in WINGS_NOT or not 0 < top - p[i, 3] <= WING_MOST_M:
                continue
            up = np.maximum(p[:, 3], top - WING_FALL * np.maximum(far + abs(m - w[end]) - WING_FLAT_M, 0))
            fence = np.where(p[:, 4] > 0, p[:, 3] + p[:, 4] - up, 0.0)
            p[:, 3], p[:, 4] = up, np.where(fence > PANEL_LEAST_M, fence, 0.0)
        out.append({**w, "points": p.round(2).tolist()})
    return out


def check() -> None:
    """A wall 3 m out climbing 4 m is found at its face; a 1 in 2 slope is not a wall."""
    offs = np.arange(0, SEARCH_M, STEP_DX)
    rel = np.where(offs < 3.0, 0.0, 4.0)
    i, foot, top = find_face(rel)
    assert abs(offs[i] - 3.0) <= STEP_DX and foot == 0.0 and top == 4.0, (offs[i], foot, top)
    assert find_face(offs * 0.5) is None
    assert [(r.start, r.stop) for r in runs(np.array([1] * 5 + [0] * 3 + [1] * 8, bool))] == [(0, 16)], "a short gap is filled"
    brk = np.zeros(16, bool)
    brk[6] = True
    assert [(r.start, r.stop) for r in runs(np.array([1] * 16, bool), brk)] == [(6, 16)], "no run across a tunnel"
    assert list(panels("right", np.array([-4600.0, -4300.0]))) == [0.0, PANEL_M] and not panels("left", np.array([-4300.0])).any()
    s = np.arange(0.0, 21.0, SAMPLE_M)  # a wall from s 0 to 20 on a straight 1 % climb, mouths 1.3 m past its end and 5 m before its start
    wall = {"s0": 0.0, "s1": 20.0, "points": [[x, 3.0, x / 100 - 0.5, x / 100 + 4, 0.0] for x in s]}
    got = to_mouths(wall, s, np.tile([1.0, 0.0], (len(s), 1)), s / 100, np.array([-5.0, 21.3]))
    assert got["s0"] == 0.0 and got["s1"] == 21.3 and len(got["points"]) == len(s) + 1, (got["s0"], got["s1"])
    assert np.allclose(got["points"][-1][:4], [21.3, 3.0, -0.29, 4.21]), got["points"][-1]
    s = np.arange(21170.0, 21340.0)  # a straight level track by the Oakland mouth: a point's own foot, else the usual
    flat = SimpleNamespace(s=s, off=np.zeros(len(s)), xy=np.column_stack([s, 0 * s]), t=np.tile([1.0, 0.0], (len(s), 1)), u=0 * s)
    right = next(p["points"] for p in parapets(flat, (s[0], s[-1])) if p["side"] == "right")
    s = np.arange(-5460.0, -5100.0)  # south of Colma, the other track 4.7 m left: ledges clear both tracks, the deck meets both walls
    flat = SimpleNamespace(s=s, off=np.full(len(s), 4.7), xy=np.column_stack([s, 0 * s]), t=np.tile([1.0, 0.0], (len(s), 1)), u=0 * s)
    stand = parapets(flat, (s[0], s[-1]))
    for ledge, track in zip(high_ledges(flat, (s[0], s[-1]), stand), (0.0, 4.7)):
        assert all(abs(p[k] - track) >= TRACK_CLEAR_M - 0.01 for p in ledge["points"] for k in (1, 3)), ledge["points"][0]
    (deck,) = decks(flat, (s[0], s[-1]), stand)
    assert deck["points"][0][1] < -7 and deck["points"][0][3] > 6.7, deck["points"][0]
    assert right[8][2] == -1.7 and right[0][4] == 2.9 and right[-1][2] == -PARAPET_FOOT_M, (right[8], right[0], right[-1])
    s = np.arange(32400.0, 32430.0, 2.0)  # a wall 3 m tall with a fence, from a mouth on: up to its face's top, then down 1 in 2
    flat = SimpleNamespace(s=s, u=0 * s)
    (wing,) = wings(flat, [{"side": "right", "s0": s[0], "s1": s[-1], "points": [[x, -3.0, -0.5, 3.0, 2.5] for x in s]}], np.array([32400.0]))
    top = np.array(wing["points"])[:, 3:]
    level = round(FACE_TOP_M - WING_UNDER_M, 2)
    assert top[0].tolist() == [level, 0.0] and top[2, 0] == round(level - 1.25, 2) and top[-1].tolist() == [3.0, 2.5], top
    s = np.arange(-3600.0, -3400.0)  # a wall 6 m right of a straight track comes in to 3.2 m, with a strip 2.8 m wide behind it
    flat = SimpleNamespace(s=s, xy=np.column_stack([s, 0 * s]))
    (moved,), (fill,) = pulled_in(flat, [{"side": "right", "s0": s[0], "s1": s[-1], "points": [[x, -6.0, 0.0, 5.0, 0.0] for x in s]}])
    assert moved["points"][0][:2] == [-3600.0, -3.2] and fill["points"][0] == [-3600.0, -3.2, -3600.0, -6.0, 5.25], (moved["points"][0], fill["points"][0])
    s = np.arange(-4740.0, -4660.0)  # a wall 18 m left of a straight track: its foot comes up to the slab, and the wall behind clears the tracks
    flat = SimpleNamespace(s=s, xy=np.column_stack([s, 0 * s]), t=np.tile([1.0, 0.0], (len(s), 1)), u=0 * s)
    (slab,), (below,) = recessed(flat, [{"side": "left", "s0": -4738.0, "s1": -4668.0, "points": [[x, 18.0, -0.5, 7.0, 0.0] for x in np.arange(-4738.0, -4667.0, 2.0)]}])
    assert slab["points"][5][1:4] == [18.0, SOFFIT_M, 7.0] and slab["points"][-1][1] == 23.3, (slab["points"][5], slab["points"][-1])
    assert all(p[3] >= 22.2 and p[4:] == [-0.5, SOFFIT_M] for p in below["points"]) and below["points"][-1][1] == below["points"][-1][3], below["points"][-1]
    s = np.arange(32390.0, 32610.0)  # the left parapet out of the Westbrae mouth starts 1.17 m past it: carried back to it
    flat = SimpleNamespace(s=s, off=np.zeros(len(s)), xy=np.column_stack([s, 0 * s]), t=np.tile([1.0, 0.0], (len(s), 1)), u=0 * s)
    (left,) = [p for p in parapets(flat, (s[0], s[-1]), np.array([32400.83])) if p["side"] == "left"]
    assert left["s0"] == 32400.83 and left["points"][0][0] == 32400.83, (left["s0"], left["points"][0])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stretch", choices=sorted(oa.STRETCHES))
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        check()
        print("open_air_walls checks pass")
        return
    if args.stretch is None:
        ap.error("--stretch is required")
    st = oa.STRETCHES[args.stretch]
    line = rg.Line()
    out = oa.stretch_dir(st)
    tiles = [Tile(p) for p in sorted(out.glob("lidar_s*.npz"))]
    osm_walls = [(e["id"], oa.way_xy(line, e["geometry"])) for e in oa.osm(line, st)["elements"]
                 if e["type"] == "way" and e.get("tags", {}).get("barrier") in ("wall", "retaining_wall")]
    found, fills = pulled_in(line, walls(line, tiles, s_range(st), osm_walls) + parapets(line, s_range(st), mouths_of(line)))
    found, under = recessed(line, wings(line, found, mouths_of(line)))
    beside = walks(line, s_range(st), found) + high_ledges(line, s_range(st), found)
    for w in beside:
        bc.log(f"  {'walk' if w['rail'] else 'ledge'} s {w['s0']:.0f} to {w['s1']:.0f}")
    (out / "walls.json").write_text(json.dumps({"stretch": st.name, "route": st.route, "walls": found, "walks": beside, "walk_up": WALK_UP_M, "decks": decks(line, s_range(st), found) + fills, **({"recesses": under} if under else {})}) + "\n")
    stamp(out / "walls.json", Path(__file__), st.s0, st.s1)
    pt.save(pt.concrete((4.0, 4.0), 128, pt.linear(WALL), seed=173, streaks=0.05), TEX)
    for w in found:
        heights = [p[3] - p[2] for p in w["points"]]
        bc.log(f"  {w['side']:5s} s {w['s0']:.0f} to {w['s1']:.0f}: {len(w['points']) * SAMPLE_M:.0f} m, "
               f"{min(heights):.1f} to {max(heights):.1f} m tall, OSM {w['osm_ways'] or 'none'}")


if __name__ == "__main__":
    main()
