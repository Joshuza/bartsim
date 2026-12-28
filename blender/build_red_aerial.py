"""Build the Red Line's new aerial structures (south of Balboa Park and north of West Oakland) and
export glTF for the sim: one concrete girder under each track, carried on single-column piers.

What BART's aerials are made of:
  [OPAC]   OPAC Consulting Engineers, BART "R" Line seismic studies (opacengineers.com/projects/
           BARTretrofit): the viaducts in Oakland, Berkeley, El Cerrito and Richmond are "2 parallel
           precast concrete girders carrying one BART track per girder".
  [STRUCT] "Seismic retrofit analysis approach of BART A-Line North aerial structures" (Structurae):
           about 90 % are twin precast prestressed girders, simply supported on single-column
           hammerhead piers.
  [FLOR]   BART Fremont Line Operability Retrofit Draft IS/MND: columns "primarily hexagonal" with
           hammerhead pier caps on top.
  [CABCAM] BART's 2025 Cab Cam ride "Red Line from Millbrae to Richmond" (video yYVpPqd66FA,
           frames in data/reference/frames/red/north): each track on its own girder with open air past the
           third rail's cover, no wall at the edge, and a gap between the two girders through which the
           ground shows (s 26500, 36000, 39000). Only the SFO extension's are troughs with walls (s -14500).
  [PHOTO]  El Cerrito Plaza on Wikimedia Commons, both CC0, looked at and not shipped: "El Cerrito Plaza Station 2774 05.JPG" (the girder from the side: a thin top
           slab on a deeper box, the third rail's cover along the edge) and "El Cerrito Plaza Station 2784
           15.JPG" (from below: the slab's wings slope in to a narrow box; the pier cap tapers to its ends;
           six-sided columns).
  ASSUMED  sizes no public source gives (BART keeps them on contract drawings), chosen to match
           the Cab Cam frames; the pier spacing is the one build_west_oakland.py uses.

Reads  assets/sf/centerline_red.json, assets/sf/centerline_red_other.json and
       data/red_line/aerial_piers.json (all from pipeline/red_line_open.py and build_red_line.py),
       the other lines' tracks beside ours, data/red_line/corridor/tracks.json (pipeline/red_corridor_tracks.py),
       and the procedural concrete of the West Oakland aerial (data/stations/west_oakland/tex_proc),
       so both aerials share the same images.
Writes assets/sf/aerial_red_s<s0>.glb, one per group of nearby aerial stretches, each with its
       assets/sf/models.d/ entry (kind above_ground: lit by the sim's sky and sun).

Run headless (modelling only, no bake or render), through the heavy slot like every Blender job:
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \
      --python blender/build_red_aerial.py
  ... --python blender/build_red_aerial.py -- --part millbrae     (Millbrae to SFO only)
  ... --python blender/build_red_aerial.py -- --out <folder>      (a trial: written there, nothing live removed)
"""
import json
import math
import struct
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))  # Blender does not put the script's folder on the path
from tunnel_common import Track  # noqa: E402
from build_west_oakland import Builder, material  # noqa: E402
from aerial_shared_deck import right_railing, shared_deck  # noqa: E402
from aerial_edge_posts import KIT, POSTS_FROM, POSTS_TO, edge_posts, kit_material  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
# -- --out DIR writes the files (and their models.d entries) there to be looked at before they are installed
OUT = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else SF
RED, OTHER = SF / "centerline_red.json", SF / "centerline_red_other.json"
PIERS = ROOT / "data" / "red_line" / "aerial_piers.json"
# Where the station models have their own columns: Daly City (ours stood in its stairwells), El Cerrito Plaza and El Cerrito
# del Norte (ours stood in the lobbies; el_cerrito_plaza_hall.py and el_cerrito_del_norte_hall.py PIERS)
OWN_PIERS = ((-2586.3, -2369.2), (35140.0, 35215.0), (38090.0, 38190.0))
CORRIDOR = ROOT / "data" / "red_line" / "corridor"  # The other lines' tracks, a girder under each on bridges
CORRIDOR_CLEAR_M = 0.9  # nearer a Red track than this, both rails of such a track lie on that girder (1.78 m to its edge). Farther off
# it needs its own: with 4.2 m here nothing lay under a crossover at Daly City nor under 520 m of side tracks.
BESIDE_DOWN = 0.004  # where two girders overlap the side track's lies this much lower, so no two surfaces share a plane
CORRIDOR_MIN_M = 4.0  # shorter clear runs get no girder of their own
# Millbrae to SFO (--part millbrae): the wye's south leg up to where it joins the Red Line's own aerial
# (pipeline/build_red_millbrae.py writes both files). Its two tracks share one deck (aerial_shared_deck.py).
LEG, LEG_PIERS = SF / "centerline_red_millbrae.json", ROOT / "data" / "red_line" / "aerial_piers_millbrae.json"
LEG_SECOND = CORRIDOR / "track_leg2.json"  # the leg's second track (pipeline/millbrae_second_track.py)
OLD_START, OLD_END = 0.0, 20068.0  # the West Oakland route's stretch, whose aerial build_west_oakland.py makes
BANK_M = 14.0  # a ground cell's diagonal (pipeline/red_line_ground.py CELL_M)
CHUNK_M = 250.0
FILE_GAP_M = 1000.0  # aerial stretches closer than this go in one file
FILE_MAX_M = 1000.0  # and no file longer than this, so a start downloads only what is near

# The girder, per track: (metres left of that track's centre, metres above its top of rail).
FLOOR = -0.45                               # just under track.glb's direct fixation slab (invert -0.42)
SOFFIT = -2.1                               # ASSUMED girder about 1.7 m deep
# The SFO extension's troughs (south of RAILED_TO_S).
EDGE_IN, EDGE_T, EDGE_UP = 2.0, 0.22, 0.45  # [CABCAM] s -14500: raised edges either side of the rails; ASSUMED sizes
SOFFIT_HALF, WEB_KNEE = 1.5, -0.9           # half the width underneath; where the sloping web starts
TROUGH = [(-EDGE_IN, FLOOR), (-EDGE_IN, EDGE_UP), (-EDGE_IN - EDGE_T, EDGE_UP), (-EDGE_IN - EDGE_T, WEB_KNEE),
          (-SOFFIT_HALF, SOFFIT), (SOFFIT_HALF, SOFFIT), (EDGE_IN + EDGE_T, WEB_KNEE), (EDGE_IN + EDGE_T, EDGE_UP),
          (EDGE_IN, EDGE_UP), (EDGE_IN, FLOOR), (-EDGE_IN, FLOOR)]
# Everywhere else: a top slab with a low kerb, its wings sloping in to a narrower box [PHOTO]. The half
# width is read off the Cab Cam against the 1.676 m gauge; the rest is in proportion to the photos.
SLAB_IN, KERB_T, KERB_UP = 1.66, 0.12, -0.32
WING_UNDER, BOX_TOP, BOX_FOOT = -0.66, (1.15, -0.88), 0.85
_half = [(BOX_FOOT, SOFFIT), BOX_TOP, (SLAB_IN + KERB_T, WING_UNDER), (SLAB_IN + KERB_T, KERB_UP), (SLAB_IN, KERB_UP), (SLAB_IN, FLOOR)]
GIRDER = [(-l, u) for l, u in _half[::-1]] + _half + [(-SLAB_IN, FLOOR)]
# Where two tracks part at a switch their girders overlap, and each one's raised edge stood in the
# other's trains (the SFO wye where the Millbrae leg leaves our track). There both girders
# drop the raised edges: one wide flat deck, as a turnout's deck is.
TROUGH_FLAT = [(-EDGE_IN - EDGE_T, FLOOR), (-EDGE_IN - EDGE_T, WEB_KNEE), (-SOFFIT_HALF, SOFFIT), (SOFFIT_HALF, SOFFIT),
               (EDGE_IN + EDGE_T, WEB_KNEE), (EDGE_IN + EDGE_T, FLOOR), (-EDGE_IN - EDGE_T, FLOOR)]
GIRDER_FLAT = [(l, u) for l, u in GIRDER if u != KERB_UP and abs(l) != SLAB_IN]
GIRDER_FLAT = [(-SLAB_IN - KERB_T, FLOOR), *GIRDER_FLAT, (SLAB_IN + KERB_T, FLOOR), (-SLAB_IN - KERB_T, FLOOR)]
PART_M = 2 * (EDGE_IN + EDGE_T)  # tracks nearer than this share the flat deck
# Where our two tracks part south of SFO (s -15040 to -14960, the tail where they run as one) the
# other track's girder is left out (clear_of_ours) and ours carries its trains, so ours drops its
# raised edges too until the other track is this far off: its trains reach EDGE_IN + 1.65 m.
OTHER_FLAT_M = 4.0
# The narrow wedge between two parting decks is closed by a slab until it is this wide, and the raised
# edges start only there (they ran to a sharp white point over the switch).
WEDGE_M, WEDGE_T = 1.0, 0.45  # ASSUMED: the room two raised edges and a gap need; the slab's depth, the wing's
HAIR_M = 0.004  # a slab between two kerbs lies this much under their tops
LAP_M = 0.02   # each piece of girder runs this far into the next, so no light shows between
SAME_M = 0.3   # nearer than this the other track is ours drawn again (SFO's tail)
LEVEL_M = 2.0  # a track this far above or below flies over
# [CABCAM] s -1000, -500, 20500, 26000, 27000, 33000 and 36000: a ribbed walkway along the left edge of our
# girder closes most of the gap to the other one and leaves a dark slit; widths read off the same frames. At
# s 21000, by the crossover before Oakland's tunnel, one deck joins the two tracks. On the bridge south of Colma
# (s -5435 to -5260) the video (88.7 to 90.2 s) shows one trough
# between two high walls with nothing open between the tracks, though they spread to 8 m for the station.
WALK_SLIT, WALK_MAX, WALK_T, WALK_OFF = 0.3, 1.2, 0.06, (3.9, 6.6)  # the last: how far off the other track may be
SHY_M = 0.02  # how far one face stands back from another it would otherwise lie in: more than the web copy rounds a deck chunk to
PLANK_W, PLANK_GAP, PLANK_T = 0.3, 0.035, 0.03  # ASSUMED from the ribs the film shows, about four across a walk
# At s 21000 the lidar, too, has a surface at deck height between the tracks. The Colma range takes in the bank
# the deck runs onto (over_banks), so the grass between the tracks ends on the deck and not on a hole.
# Each: from, to, the length of a piece of deck. Colma's tracks spread 0.65 m in 10 m, so its pieces are short.
JOINED = ((20868.0, 21131.0, 10.0), (-5450.0, -5246.0, 2.0))
JOINED_OFF_MAX = 8.6  # a joined deck spans tracks this far apart (Colma's bank end: 8.2 m)
# [FILM] Tunnel Vision 13:43 to 13:47: south of Daly City two crossovers run from our track over the pocket track to the
# southbound one, and the concrete between the tracks is closed under them. Lidar: the joints close from s -3120 to -3040.
# The slab starts and ends about 30 m outside OSM's crossover ways (s -3139 to -3033). ASSUMED: its ends and its depth (WEDGE_T).
CROSSED, CROSSED_STEP_M, CROSSED_OFF_MAX = ((-3170.0, -3000.0),), 10.0, 12.0
CAP_D, CAP_TIP, CAP_ALONG, CAP_OVER = 1.4, 0.6, 2.0, 0.35  # [PHOTO] hammerhead cap: depth at the column and at its tips,
# length along the track, overhang past the girders' boxes; ASSUMED sizes in the photo's proportions
# Bents on two columns: their places left of our track. [PHOTO] Commons, "South plaza under El Cerrito del Norte station, March 2021":
# P-308 before the south doors stands on R1 and R2 under a cap that reaches past them, as the hall's own bents do
TWIN, TWIN_REACH = {38079.51: (-1.0, 5.7)}, 2.6
COLUMN_R = 0.8                              # ASSUMED hexagonal column [FLOR], 1.6 m across as build_west_oakland.py
# [CABCAM] on the wye (video 38 to 41 s, s -14900 to -14450) the flyover crosses our track on frames that
# straddle it: a column either side and a beam across at the girder's own height; sizes ASSUMED.
STRADDLE_BELOW_M = 4.0  # the flyover stands on these where it is nearer ours than its own column may be (red_line_open.py FLY_PIER_CLEAR_M)
STRADDLE_OUT_M, STRADDLE_D = 3.8, 1.4  # column centres at least this far from each track's centre; the beam's depth
# [CABCAM] same frames: the decks of the SFO extension carry a four-bar railing along the left edge of
# each track, none on the older aerials. Bar heights and sizes ASSUMED by eye.
RAILED_TO_S = -14000.0
BARS_UP, BAR, POST_EVERY = (0.70, 0.95, 1.20, 1.45), 0.05, 2.5
RAIL_FREE_M = 6.5  # no railing where a track on our level runs this near on that side: the decks join
# [CABCAM] same video, 43 s: past its last column the southbound track comes down to the tunnel on a
# solid ramp with concrete sides.
RAMP_DOWN_TO = -6.5  # the sides run this far under the rail; ASSUMED, the ground there is 1 to 5 m under it
FOOTING_DOWN = 0.5                          # the column runs this far into the ground
CLEARANCE_HALF_W, CLEARANCE_UP = 1.62, 4.0  # nothing may stand inside this box around our track (car 3.2 m wide)


def log(*a: object) -> None:
    print("[red_aerial]", *a, flush=True)


def materials() -> dict:
    # The West Oakland aerial's procedural concrete (data/stations/west_oakland/tex_proc), so both aerials match
    return {"board": material("board_formed_concrete", (1, 1, 1), image="girder.jpg"),
            "column": material("column_concrete", (1, 1, 1), image="pier.jpg"),
            "bar": material("deck_railing", (0.45, 0.46, 0.47), 0.5), KIT: kit_material(material)}


def other_ranges(other: Track, a: float, c: float) -> list[tuple[float, float]]:
    """The other track's own arclength beside our a..c, less the stretches it is not drawn on."""
    sm, own = other.xyz_main, other.s
    lo, hi = sorted(np.interp([-c, -a], -sm, own))  # s_main falls along its own s
    out = [(lo, hi)]
    for r in other.data["rails_elsewhere"]:
        x, y = sorted(np.interp([-r["s_main1"], -r["s_main0"]], -sm, own))
        out = [p for u, v in out for p in ((u, min(v, x)), (max(u, y), v)) if p[1] - p[0] > 1.0]
    return out


def column(b: Builder, pier: dict, top_u: float) -> None:
    """A hexagonal column from below the ground up to top_u (above our top of rail at the pier)."""
    t, left, _ = b.track.frame(pier["s"])
    centre = b.track.pos(pier["s"]) + pier["l"] * left
    z0, z1 = pier["ground_u"] - FOOTING_DOWN, centre[2] + top_u
    ring = [centre[:2] + COLUMN_R * np.array([math.cos(k * math.pi / 3), math.sin(k * math.pi / 3)]) for k in range(7)]
    verts, faces, uvs = [], [], []
    for k in range(6):
        n0 = len(verts)
        verts += [(*ring[k], z0), (*ring[k + 1], z0), (*ring[k + 1], z1), (*ring[k], z1)]
        uvs += [(0, 0), (COLUMN_R / 3, 0), (COLUMN_R / 3, (z1 - z0) / 3), (0, (z1 - z0) / 3)]
        faces.append((n0, n0 + 1, n0 + 2, n0 + 3))
    b.add("column", np.array(verts), faces, np.array(uvs))


def pier(b: Builder, p: dict, off: float) -> None:
    """[STRUCT][FLOR][PHOTO] A hammerhead cap under both girders, tapering to its tips, on one column
    halfway between the tracks, or on two (TWIN)."""
    lo, hi = sorted((0.0, off))
    reach, neck = (SOFFIT_HALF if p["s"] < RAILED_TO_S else BOX_FOOT) + CAP_OVER, COLUMN_R + 0.1
    feet = TWIN.get(p["s"], (p["l"],))
    first, last = lo - reach, hi + reach
    if len(feet) > 1:
        first, last = min(first, feet[0] - TWIN_REACH), max(last, feet[-1] + TWIN_REACH)
    foot = SOFFIT - CAP_D
    outline = [(first, SOFFIT), (first, SOFFIT - CAP_TIP), (feet[0] - neck, foot), (feet[-1] + neck, foot),
               (last, SOFFIT - CAP_TIP), (last, SOFFIT), (first, SOFFIT)]
    b.sweep("board", p["s"] - CAP_ALONG / 2, p["s"] + CAP_ALONG / 2, outline, (3.0, 3.0))
    cap_ends(b, p["s"] - CAP_ALONG / 2, p["s"] + CAP_ALONG / 2, outline[:-1])
    for l in feet:
        column(b, {**p, "l": l}, foot + 0.05)


def cap_ends(b: Builder, s0: float, s1: float, outline: list[tuple[float, float]]) -> None:
    """The two faces across the track that close a piece swept from s0 to s1."""
    for s, order in ((s0, 1), (s1, -1)):
        _, left, _ = b.track.frame(s)
        here = b.track.pos(s)
        verts = [here + l * np.array([left[0], left[1], 0.0]) + np.array([0, 0, u]) for l, u in outline][::order]
        b.add("board", np.array(verts), [tuple(range(len(verts)))], np.array(outline[::order]) / 3.0)


def straddle(b: Builder, p: dict, off: float, rise: float) -> None:
    """[CABCAM] The frame that carries the flyover (off metres left of our track, rise metres above it)
    over our track beside pier p."""
    lo, hi = min(0.0, off) - STRADDLE_OUT_M, max(0.0, off) + STRADDLE_OUT_M
    base = max(rise + SOFFIT, CLEARANCE_UP + 0.1)
    b.block("board", p["s"], (lo - COLUMN_R, hi + COLUMN_R), (base, base + STRADDLE_D), CAP_ALONG, 3.0)
    for l in (lo, hi):
        column(b, {**p, "l": l}, base + 0.05)


def flyover_at(red: Track, other: Track, s: float) -> tuple[float, float] | None:
    """(metres left, metres up) of the other track where it passes over ours at s, None elsewhere."""
    rel = other.pos(float(np.interp(-s, -other.xyz_main, other.s))) - red.pos(s)
    off = float(rel @ red.frame(s)[1])
    return (off, float(rel[2])) if rel[2] > LEVEL_M and abs(off) < STRADDLE_BELOW_M + 0.2 else None


def railing_runs(track: Track, neighbours: list[tuple], a: float, c: float) -> list[tuple[float, float]]:
    """The parts of track's a..c with no track on our level within RAIL_FREE_M on the left, and no platform."""
    own = np.arange(a, c + 0.5, 1.0)
    free = np.ones(len(own), bool)
    for st in track.data.get("stations", []):
        free &= (own < st["s_platform_start"] - 2) | (own > st["s_platform_end"] + 2)
    for beside, end, *_ in neighbours:
        pts = beside.pos(beside.s if end is None else beside.s[beside.s < end])
        for i, (q, x) in enumerate(zip(track.pos(own), own)):
            t, left, _ = track.frame(x)
            rel = pts - q
            near = (np.abs(rel @ t) < 3.0) & (np.abs(rel[:, 2]) < LEVEL_M) & (rel @ left > SAME_M) & (rel @ left < RAIL_FREE_M)
            free[i] &= not near.any()
    edges = np.flatnonzero(np.diff(np.r_[0, free.astype(int), 0]))
    return [(float(own[i]), float(min(c, own[j - 1]))) for i, j in zip(edges[::2], edges[1::2]) if own[j - 1] - own[i] > POST_EVERY]


def railing(b: Builder, a: float, c: float) -> None:
    """[CABCAM] Four bars on posts along the girder's left edge."""
    l, h = EDGE_IN + EDGE_T / 2, BAR / 2
    for u in BARS_UP:
        b.sweep("bar", a, c, [(l - h, u - h), (l - h, u + h), (l + h, u + h), (l + h, u - h)], (2.0, 0.1))
    for s in np.arange(math.ceil(a / POST_EVERY) * POST_EVERY, c, POST_EVERY):
        b.block("bar", s, (l - h, l + h), (FLOOR, BARS_UP[-1] + h), 0.06)


def walk_outline(off: float, joined: bool = False) -> list[tuple[float, float]] | None:
    """The walkway's outline between our girder and one `off` metres left of it, None where it has no room."""
    l0 = SLAB_IN + KERB_T
    l1 = off - l0 if joined else min(off - l0 - WALK_SLIT, l0 + WALK_MAX)
    u0 = KERB_UP - WALK_T
    return [(l0, u0), (l1, u0), (l1, KERB_UP), (l0, KERB_UP), (l0, u0)] if l1 - l0 > 0.2 else None


def walkway(b: Builder, red: Track, other: Track, a: float, c: float) -> None:
    """[CABCAM] The walkway beside our girder from a to c, in short pieces as the tracks draw apart."""
    def beside(s: float) -> tuple[float, float]:
        rel = other.pos(float(np.interp(-s, -other.xyz_main, other.s))) - red.pos(s)
        return float(rel @ red.frame(s)[1]), abs(float(rel[2]))

    step = min([10.0, *(d for j0, j1, d in JOINED if j0 < c and a < j1)])
    edges = np.unique(np.r_[np.arange(a, c, step), c])
    for x, y in zip(edges, edges[1:]):
        ends = [beside(x), beside(y)]
        off = min(e[0] for e in ends)
        joined = any(j0 <= (x + y) / 2 <= j1 for j0, j1, _ in JOINED)
        if any(not WALK_OFF[0] < e[0] < (JOINED_OFF_MAX if joined else WALK_OFF[1]) or e[1] > 0.3 for e in ends):
            continue
        walk_deck(b, x, y, off, max(e[0] for e in ends) if joined else None)


def walk_deck(b: Builder, x: float, y: float, off: float, joined_to: float | None = None) -> None:
    """One piece of walkway from x to y beside a girder `off` metres left; joined_to: that distance at the
    piece's wider end, where one deck joins the two."""
    joined = joined_to is not None
    if outline := walk_outline(off, joined):
        (l0, u0), (l1, _), (_, u1) = outline[0], outline[1], outline[2]
        # a joined deck's slab runs to the far end's width, under the other girder's kerb, so the planks' taper
        # leaves a dark slit and not a hole
        far = joined_to - l0 if joined else l1
        # the dark under the planks stops a little short of their undersides and of the kerb, so no two faces share a plane
        g0, top = l0 + SHY_M, u1 - PLANK_T - SHY_M
        b.sweep("gap", x, y, [(g0, u0), (far, u0), (far, top), (g0, top), (g0, u0)], (3.0, 1.0))
        n = max(1, round((l1 - l0) / PLANK_W))
        for k in range(n):
            p0, p1 = l0 + (l1 - l0) * k / n + PLANK_GAP / 2, l0 + (l1 - l0) * (k + 1) / n - PLANK_GAP / 2
            b.sweep("plank", x, y, [(p0, u1 - PLANK_T), (p1, u1 - PLANK_T), (p1, u1), (p0, u1), (p0, u1 - PLANK_T)], (3.0, 1.0))


def clear_of_ours(red: Track, other: Track, x: float, y: float) -> list[tuple[float, float]]:
    """The parts of the other track's x..y (its own s) whose girder stands clear of ours: where it
    joins our track (the SFO wye's crossover) the two girders would overlap, and ours carries it.
    Where it passes LEVEL_M or more over ours it keeps its own (the wye's flyover had rails and no
    deck from s -14612 to -14745)."""
    own = np.arange(x, y + 0.5, 1.0)
    sm = np.interp(own, other.s, other.xyz_main)
    apart = other.pos(own) - red.pos(sm)
    lat = np.einsum("ij,ij->i", apart[:, :2], np.array([red.frame(v)[1][:2] for v in sm]))
    both = 2 * np.where(sm < RAILED_TO_S, EDGE_IN + EDGE_T, SLAB_IN + KERB_T)  # the two girders side by side
    ok = (np.abs(lat) >= both) | (np.abs(apart[:, 2]) >= LEVEL_M)
    edges = np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0]))
    return [(float(own[i]), float(own[j - 1])) for i, j in zip(edges[::2], edges[1::2]) if own[j - 1] - own[i] > 1.0]


def near_runs(track: Track, beside: Track, end: float | None, within: float, apart: float,
              a: float, c: float) -> list[tuple[float, float]]:
    """The parts of track's a..c (its own s) where beside (up to its s end) runs on our level more than
    `apart` and less than `within` off (a flyover above or below does not count), each a metre longer
    either end."""
    own = np.arange(a, c + 0.5, 1.0)
    ours = track.pos(own)
    lo, hi = ours[:, :2].min(axis=0) - within, ours[:, :2].max(axis=0) + within
    raw = beside.s if end is None else beside.s[beside.s < end]
    raw = raw[np.all((beside.pos(raw)[:, :2] > lo - 5) & (beside.pos(raw)[:, :2] < hi + 5), axis=1)]  # its points are 2 m apart
    if not len(raw):
        return []
    bp = beside.pos(np.arange(raw.min() - 2, raw.max() + 2, 0.25))  # fine enough that one drawn twice reads under `apart`

    def near(q: np.ndarray) -> bool:
        d = np.hypot(*(bp[:, :2] - q[:2]).T)
        k = int(d.argmin())
        return apart < d[k] < within and abs(bp[k, 2] - q[2]) < LEVEL_M

    near = np.array([near(q) for q in ours])
    edges = np.flatnonzero(np.diff(np.r_[0, near.astype(int), 0]))
    return [(max(a, float(own[i]) - 1.0), min(c, float(own[j - 1]) + 1.0)) for i, j in zip(edges[::2], edges[1::2])]


def sweep_parting(b: Builder, a: float, c: float, flat: list[tuple[float, float]], trough: bool) -> None:
    """The girder from a to c, flat-topped over the flat runs."""
    edged, plain = (TROUGH, TROUGH_FLAT) if trough else (GIRDER, GIRDER_FLAT)
    cuts = sorted({a, c, *[x for r in flat for x in r if a < x < c]})
    for u, v in zip(cuts, cuts[1:]):
        outline = plain if any(x <= (u + v) / 2 <= y for x, y in flat) else edged
        b.sweep("board", u - LAP_M, v + LAP_M, outline, (3.0, 1.0))
        cap_ends(b, u - LAP_M, v + LAP_M, outline[:-1])


def flat_runs(track: Track, neighbours: list[tuple], a: float, c: float, trough: bool) -> list[tuple[float, float]]:
    """Where track's girder drops its raised edges for the tracks beside it. On the troughs that lasts
    until the wedge between the two decks is WEDGE_M wide."""
    return [r for beside, end, within, apart in neighbours
            for r in near_runs(track, beside, end, PART_M + WEDGE_M if trough else within, apart, a, c)]


def beside_red(track: Track, reds: list[Track], a: float, c: float, girder_w: float) -> list[tuple[float, float, int]]:
    """The parts of a side track's a..c (its own s) whose girder would overlap a Red track's, with the side that one is on (1: left)."""
    own = np.arange(a, c, 1.0)
    own = np.r_[own[own < c - 1e-6], c]  # each metre, then the end once: without it a stub short of c kept both raised edges
    side = np.zeros(len(own), int)
    for red in reds:
        pts = red.pos(red.s)
        for i, x in enumerate(own):
            rel = pts - track.pos(x)
            k = int(np.hypot(rel[:, 0], rel[:, 1]).argmin())
            off = float(rel[k] @ track.frame(x)[1])
            if np.hypot(*rel[k, :2]) < 2 * girder_w and abs(off) < girder_w and abs(rel[k, 2]) < LEVEL_M:
                side[i] = 1 if off > 0 else -1
    cuts = np.r_[0, np.flatnonzero(np.diff(side)) + 1, len(own)]
    return [(float(own[i]), float(min(c, own[min(j, len(own) - 1)])), int(side[i])) for i, j in zip(cuts, cuts[1:]) if side[i]]


def sweep_side_track(b: Builder, a: float, c: float, flat: list[tuple[float, float]], beside: list[tuple[float, float, int]], trough: bool) -> None:
    """A side track's girder from a to c: whole where it stands clear; beside a Red girder without its raised edge on that side."""
    edged, plain = (TROUGH, TROUGH_FLAT) if trough else (GIRDER, GIRDER_FLAT)
    cuts = sorted({a, c, *[x for u, v, _ in beside for x in (u, v) if a < x < c]})
    for u, v in zip(cuts, cuts[1:]):
        side = next((k for x, y, k in beside if x <= (u + v) / 2 <= y), 0)
        if not side:
            sweep_parting(b, u, v, flat, trough)
            continue
        outer = plain if any(x <= (u + v) / 2 <= y for x, y in flat) else edged
        right, left = (outer, plain) if side > 0 else (plain, outer)
        ring = [(l, h - BESIDE_DOWN) for l, h in [p for p in right[:-1] if p[0] < 0] + [p for p in left[:-1] if p[0] > 0]]
        b.sweep("board", u - LAP_M, v + LAP_M, [*ring, ring[0]], (3.0, 1.0))
        cap_ends(b, u - LAP_M, v + LAP_M, ring)


def wedge(b: Builder, beside: Track, end: float | None, a: float, c: float, own_deck_from: float) -> None:
    """A slab from our trough's edge to the deck of the track beside it, from a to c (our s), where the
    two part. Nearer than own_deck_from that track has no girder of its own, so the slab carries it."""
    pts = beside.pos(np.arange(beside.s[0], beside.s[-1] if end is None else end, 0.5))
    half, rows = EDGE_IN + EDGE_T, []
    for s in np.r_[np.arange(a, c, 1.0), c]:
        t, left, _ = b.track.frame(s)
        rel = pts - b.track.pos(s)
        near = np.flatnonzero((np.abs(rel @ t) < 1.0) & (np.abs(rel[:, 2]) < LEVEL_M) & (np.abs(rel @ left) < 2 * PART_M))
        if not len(near):
            continue
        k = near[np.abs(rel[near] @ t).argmin()]
        off, rise = float(rel[k] @ left), float(rel[k, 2])
        side, far = math.copysign(1.0, off), abs(off) + (half if abs(off) < own_deck_from else -half)
        # both edges run LAP_M under the decks beside them, a hair below their tops
        top = [(side * (half - LAP_M), FLOOR - 0.004), (side * (far + LAP_M), FLOOR - 0.004 + rise)]
        rows.append((float(s), top if side > 0 else top[::-1]))
    for (s0, e0), (s1, e1) in zip(rows, rows[1:]):
        if s1 - s0 <= 1.01:
            wedge_piece(b, s0, e0, s1, e1)


def wedge_piece(b: Builder, s0: float, e0: list[tuple], s1: float, e1: list[tuple]) -> None:
    """One box of the wedge's slab; e0 and e1 are its top's right and left edge at each end."""
    ring = []
    for s, edge in ((s0, e0), (s1, e1)):
        _, left, _ = b.track.frame(s)
        ring += [b.track.pos(s) + l * left + np.array([0, 0, u - down]) for down in (0.0, WEDGE_T) for l, u in edge]
    # 0, 1 top right and left at s0; 2, 3 underneath; 4 to 7 the same at s1
    faces = [(0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3), (0, 1, 3, 2), (4, 6, 7, 5)]
    uvs = [(s / 3.0, l) for s, edge in ((s0, e0), (s1, e1)) for _ in range(2) for l, _u in edge]
    b.add("board", np.array(ring), faces, np.array(uvs))


def crossed_deck(b: Builder, tracks: list[Track], a: float, c: float) -> None:
    """Slabs that close the gaps between our girder and those of the tracks left of it, over CROSSED, just under the kerbs' tops."""
    half = SLAB_IN + KERB_T
    for x, y in ((max(a, x), min(c, y)) for x, y in CROSSED if x < c and y > a):
        rows = []
        for s in np.r_[np.arange(x, y - 0.5, CROSSED_STEP_M), y]:
            t, left, _ = b.track.frame(s)
            found = [(0.0, 0.0)]
            for track in tracks:
                rel = track.pos(track.s) - b.track.pos(s)
                k = int(np.abs(rel @ t).argmin() if np.hypot(*rel[:, :2].T).min() > CROSSED_OFF_MAX else np.hypot(*rel[:, :2].T).argmin())
                off, rise = float(rel[k] @ left), float(rel[k, 2])
                if abs(rel[k] @ t) < 1.6 and 2 * half < off < CROSSED_OFF_MAX and abs(rise) < 0.3:
                    found.append((off, rise))
            found.sort()
            rows.append((float(s), [[(l0 + half - LAP_M, KERB_UP - HAIR_M + u0), (l1 - half + LAP_M, KERB_UP - HAIR_M + u1)]
                                    for (l0, u0), (l1, u1) in zip(found, found[1:])]))
        assert all(len(r[1]) == 2 for r in rows), f"a track is missing beside ours: {[(r[0], len(r[1])) for r in rows]}"
        for (s0, gaps0), (s1, gaps1) in zip(rows, rows[1:]):
            for e0, e1 in zip(gaps0, gaps1):
                wedge_piece(b, s0, e0, s1, e1)


def chunk(red: Track, other: Track, mats: dict, a: float, c: float, piers: list[dict], beside: dict) -> bpy.types.Object | None:
    """Our girder from a to c with its piers, and the other track's beside it. beside["ours"] and
    beside["theirs"]: (track, end, within, apart) of the tracks that part from that girder's track,
    which drops its raised edges where they run near (near_runs). beside["wedges"]: (track, end, how
    far off it starts to have a deck of its own) of the tracks to close the wedge to."""
    ours, theirs = Builder(red, mats), Builder(other, mats)
    trough = a < RAILED_TO_S
    if shared := beside.get("shared"):  # (the track that shares our deck, the main line it runs into)
        shared_deck(ours, *shared, a, c, {"floor": FLOOR, "knee": WEB_KNEE, "soffit": SOFFIT, "half": SOFFIT_HALF})
        right_railing(ours, a, c)
    else:
        sweep_parting(ours, a, c, flat_runs(red, beside["ours"], a, c, trough), trough)
    for track, end, own_deck_from in beside["wedges"] if trough else []:
        for x, y in near_runs(red, track, end, PART_M + WEDGE_M, SAME_M if own_deck_from else PART_M, a, c):
            wedge(ours, track, end, x, y, own_deck_from)
    for x, y in other_ranges(other, a, c) if other else []:
        for u, v in clear_of_ours(red, other, x, y):
            sweep_parting(theirs, u, v, flat_runs(other, beside["theirs"], u, v, trough), trough)
            if trough:
                for run in railing_runs(other, beside["theirs"], u, v):
                    railing(theirs, *run)
    if trough and not shared:
        for run in railing_runs(red, beside["ours"], a, c):
            railing(ours, *run)
    elif other:
        walkway(ours, red, other, a, c)
        crossed_deck(ours, [other, *[n[0] for n in beside["ours"] if getattr(n[0], "name", "") == "track_20"]], a, c)
    if other and POSTS_FROM < c and a < POSTS_TO:
        p0, p1 = max(a, POSTS_FROM), min(c, POSTS_TO)
        edge_posts(ours, p0, p1, -(SLAB_IN + KERB_T))
        for x, y in other_ranges(other, p0, p1):  # it runs the other way, so its outer edge is on its right too
            edge_posts(theirs, x, y, -(SLAB_IN + KERB_T))
    for p in piers:
        if not a <= p["s"] < c:
            continue
        if p.get("on") == "other":  # the SFO wye's flyover: its own column under its own girder (pipeline/red_line_open.py)
            pier(theirs, {**p, "s": own_s(other, p["s"]), "l": 0.0}, 0.0)
        else:
            pier(ours, p, 2 * p["l"])
            if other and (over := flyover_at(red, other, p["s"])):
                straddle(ours, p, *over)
    name = f"aerial_red_s{round(a):06d}_s{round(c):06d}"
    objs = [o for o in (ours.finish(name), theirs.finish(name + "_other")) if o]
    if not objs:
        return None
    if len(objs) == 2:
        with bpy.context.temp_override(active_object=objs[0], selected_editable_objects=objs, selected_objects=objs):
            bpy.ops.object.join()
    obj = objs[0]
    obj["s0"], obj["s1"] = float(a), float(c)
    return obj


def own_s(other: Track, s_main: float) -> float:
    """The other track's own arclength beside our s_main (its s runs the other way)."""
    return float(np.interp(-s_main, -other.xyz_main, other.s))


def alone_chunks(red: Track, other: Track, mats: dict, spans: list[tuple[float, float]], piers: list[dict]) -> list:
    """The other track's deck where it is a bridge and ours is not: the SFO wye's flyover stays up 250 m
    further toward the tunnel than our track does, on columns and then on a solid ramp."""
    out = []
    for g in other.data["segments"]:
        if g["kind"] != "bridge":
            continue
        s0, s1 = sorted(float(np.interp(g[k], other.s, other.xyz_main)) for k in ("s0", "s1"))
        ours_to = max((c for a, c in spans if a <= s0 + BANK_M and c > s0), default=s0)
        if s1 >= RAILED_TO_S or s1 - ours_to < CORRIDOR_MIN_M:
            continue
        b = Builder(other, mats)
        x, y = own_s(other, s1), own_s(other, ours_to)
        sweep_parting(b, x, y, [], True)
        for run in railing_runs(other, [(red, None)], x, y):
            railing(b, *run)
        mine = [p for p in piers if p.get("on") == "other" and ours_to <= p["s"] < s1]
        for p in mine:
            pier(b, {**p, "s": own_s(other, p["s"]), "l": 0.0}, 0.0)
        half, foot = EDGE_IN + EDGE_T, own_s(other, max([p["s"] for p in mine], default=ours_to))
        sides = [(-half, WEB_KNEE), (-half, RAMP_DOWN_TO), (half, RAMP_DOWN_TO), (half, WEB_KNEE)]
        b.sweep("board", x, foot, sides, (3.0, 3.0))
        cap_ends(b, x, foot, sides)
        obj = b.finish(f"aerial_red_other_s{round(ours_to):06d}_s{round(s1):06d}")
        obj["s0"], obj["s1"] = float(ours_to), float(s1)
        log(f"the other track alone on its deck from s {ours_to:.0f} to {s1:.0f}, the ramp from {s1 - (foot - x):.0f}")
        out.append(obj)
    return out


def corridor_neighbours() -> list[tuple]:
    """The other lines' tracks as near_runs neighbours: a crossover among them (track_xo40 at Daly
    City) runs over our girders' raised edges."""
    listing = CORRIDOR / "tracks.json"
    out = []
    for e in json.loads(listing.read_text())["tracks"]:
        track = Track.load(CORRIDOR / f"{e['name']}.json")
        track.name = e["name"]
        out.append((track, None, OTHER_FLAT_M, SAME_M))
    return out


def corridor_chunks(red: Track, other: Track, mats: dict) -> list:
    """A girder under each of the other lines' tracks where OSM has it on a bridge."""
    listing = CORRIDOR / "tracks.json"
    o = np.array(other.data["points"])  # the other Red track's offset left of ours, by our s
    o = o[np.argsort(o[:, 4])]
    o_left = np.einsum("ij,ij->i", o[:, 1:3] - red.pos(o[:, 4])[:, :2], np.array([red.frame(x)[1][:2] for x in o[:, 4]]))
    out = []
    neighbours = corridor_neighbours()
    for e in json.loads(listing.read_text())["tracks"]:
        track = next(n[0] for n in neighbours if n[0].name == e["name"])
        pts = np.array(track.data["points"])
        # They run on over the banks at their ends as ours do: up to 8 m of rails hung in the air there.
        for s0, s1 in over_banks([(g["s0"], g["s1"]) for g in e["bridges"]], track.data["segments"]):
            inside = (pts[:, 0] >= s0) & (pts[:, 0] <= s1)
            m = pts[inside, 4]
            if not len(m):
                continue
            ours = np.einsum("ij,ij->i", pts[inside, 1:3] - red.pos(m)[:, :2], np.array([red.frame(x)[1][:2] for x in m]))
            theirs = np.interp(m, o[:, 4], o_left)
            # Where it flies LEVEL_M or more over or under ours it keeps its own girder: north of MacArthur
            # tracks 01 and 10 cross 6.9 m over our cut and had rails with nothing under them.
            flies = np.abs(pts[inside, 3] - red.pos(m)[:, 2]) >= LEVEL_M
            clear = flies | ((np.abs(ours) >= CORRIDOR_CLEAR_M) & (np.abs(ours - theirs) >= CORRIDOR_CLEAR_M))
            own = pts[inside, 0]
            on_bridge = np.any([(own >= g["s0"]) & (own <= g["s1"]) for g in e["bridges"]], axis=0)
            clear &= on_bridge | ~flies  # past the bridge it would come through the roof of our tunnel by MacArthur
            # Not where both its rails are over a Red girder: a crossover (track_xo*) leaves one and joins
            # the other, and there it rides on them.
            for i, j in zip(*[np.flatnonzero(np.diff(np.r_[0, clear.astype(int), 0]) == v) for v in (1, -1)]):
                if own[j - 1] - own[i] < CORRIDOR_MIN_M:
                    continue
                b = Builder(track, mats)
                u, v = float(own[i]), float(own[j - 1])
                trough = float(m.max()) < RAILED_TO_S
                girder_w = 2 * (EDGE_IN + EDGE_T if trough else SLAB_IN + KERB_T)
                flat = flat_runs(track, [n for n in neighbours if n[0] is not track], u, v, trough)
                sweep_side_track(b, u, v, flat, beside_red(track, [red, other], u, v, girder_w), trough)
                if obj := b.finish(f"aerial_red_{e['name']}_s{round(m[i]):06d}"):
                    obj["s0"], obj["s1"] = float(min(m[i], m[j - 1])), float(max(m[i], m[j - 1]))
                    out.append(obj)
            if not clear.all():
                log(f"{e['name']}: no girder where it runs within {CORRIDOR_CLEAR_M} m of a Red track near s {m.min():.0f} to {m.max():.0f}")
    log(f"{len(out)} girders under the other lines' tracks")
    return out


def check(red: Track, chunks: list) -> None:
    """Nothing stands inside our train's clearance."""
    for obj in chunks:
        co = np.array([v.co for v in obj.data.vertices])
        for s in np.arange(obj["s0"], obj["s1"], 10.0):
            t, left, _ = red.frame(s)
            rel = co - red.pos(s)
            near = np.abs(rel @ t) < 2.0
            lat, up = rel[near] @ left, rel[near][:, 2]
            inside = (np.abs(lat) < CLEARANCE_HALF_W) & (up > 0.05) & (up < CLEARANCE_UP)
            assert not inside.any(), f"{inside.sum()} vertices inside the clearance at s {s:.0f} ({obj.name})"
    tris = sum(sum(len(p.vertices) - 2 for p in c.data.polygons) for c in chunks)
    log(f"{len(chunks)} chunks, {tris:,} triangles, clearance clear")


def over_banks(spans: list[tuple[float, float]], segments: list[dict]) -> list[tuple[float, float]]:
    """The aerial spans run on BANK_M over the banks at their ends (at most half way along the open stretch).
    The ground is made of 10 m cells, so a bank cannot end square against the deck: without the overlap
    the first metres of ballast past each deck hung in the air."""
    def room(end: float, side: str, other: str) -> float:
        beside = next((g for g in segments if abs(g[side] - end) < 0.01 and g["kind"] in ("at_grade", "cut")), None)
        return min(BANK_M, abs(beside[other] - end) / 2) if beside else 0.0

    return [(a - room(a, "s1", "s0"), c + room(c, "s0", "s1")) for a, c in spans]


def export(group: list, name: str) -> None:
    glb = OUT / f"{name}.glb"
    for o in bpy.context.scene.objects:
        o.select_set(o in group)
    bpy.context.view_layer.objects.active = group[0]
    wanted = dict(filepath=str(glb), export_format="GLB", use_selection=True, export_yup=True, export_texcoords=True,
                  export_normals=True, export_materials="EXPORT", export_image_format="JPEG", export_image_quality=88,
                  export_extras=True, export_apply=False, export_cameras=False, export_lights=False,
                  export_animations=False, export_draco_mesh_compression_enable=False)
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})
    raw = glb.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    assert all("s0" in n.get("extras", {}) for n in gltf["nodes"]), "chunks lost their s0/s1 extras"
    s0, s1 = float(group[0]["s0"]), float(group[-1]["s1"])
    (OUT / "models.d" / f"{name}.json").write_text(json.dumps(
        {"url": f"sf/{name}.glb", "kind": "above_ground", "route": "red", "name": f"Red Line aerial, s {s0:.0f} to {s1:.0f}",
         "s0": s0, "s1": s1}, indent=1) + "\n")
    log(f"wrote {glb.name}: {len(raw) / 1e6:.2f} MB, {len(gltf['nodes'])} chunks")


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    leg = "--part" in sys.argv and sys.argv[sys.argv.index("--part") + 1] == "millbrae"
    if leg:
        red, other = Track.load(LEG), None
        piers = json.loads(LEG_PIERS.read_text())["piers"]
        end = red.data["continues"]["shared_from_s"]
        spans = [(g["s0"], min(g["s1"], end)) for g in red.data["segments"] if g["kind"] == "bridge" and g["s0"] < end]
        beside = {"ours": [], "theirs": [], "wedges": [], "shared": (Track.load(LEG_SECOND), Track.load(RED))}
    else:
        red, other = Track.load(RED), Track.load(OTHER)
        millbrae, second = Track.load(LEG), Track.load(LEG_SECOND)
        corridor = corridor_neighbours()
        beside = {"ours": [(millbrae, millbrae.data["continues"]["shared_from_s"], PART_M, 0.0), (second, None, PART_M, 0.0),
                           (other, None, OTHER_FLAT_M, SAME_M), *corridor],
                  "theirs": [(red, None, OTHER_FLAT_M, SAME_M), *corridor],
                  "wedges": [(other, None, PART_M)]}  # the leg's shared deck closes its own wedge to ours
        other.xyz_main = np.array(other.data["points"])[:, 4]
        piers = [p for p in json.loads(PIERS.read_text())["piers"] if not any(a < p["s"] < b for a, b in OWN_PIERS)]
        # one OSM bridge may run past the old route's end (s 17906 to 21131 does): the part beyond is ours
        spans = [r for g in red.data["segments"] if g["kind"] == "bridge"
                 for r in ((g["s0"], min(g["s1"], OLD_START)), (max(g["s0"], OLD_END), g["s1"])) if r[1] - r[0] > 0.5]
    spans = over_banks(spans, red.data["segments"])
    mats = materials()
    chunks = []
    for s0, s1 in spans:
        edges = np.arange(math.floor(s0 / CHUNK_M) * CHUNK_M, s1 + CHUNK_M, CHUNK_M)
        for c0, c1 in zip(edges, edges[1:]):
            a, c = max(c0, s0), min(c1, s1)
            if c - a > 0.5 and (obj := chunk(red, other, mats, a, c, piers, beside)):
                chunks.append(obj)
    if not leg:
        chunks = sorted(chunks + alone_chunks(red, other, mats, spans, piers) + corridor_chunks(red, other, mats), key=lambda o: o["s0"])
    check(red, chunks)
    groups = [[chunks[0]]]
    for obj in chunks[1:]:
        if obj["s0"] - groups[-1][-1]["s1"] <= FILE_GAP_M and obj["s1"] - groups[-1][0]["s0"] <= FILE_MAX_M:
            groups[-1].append(obj)
        else:
            groups.append([obj])
    names = ["aerial_red_millbrae" if leg else f"aerial_red_s{round(g[0]['s0'])}" for g in groups]
    (OUT / "models.d").mkdir(parents=True, exist_ok=True)
    if not leg and OUT == SF:  # the files are cut afresh each run: none of the last run's may stay behind
        # A file written again keeps its .web.glb copy: optimize-models.mjs replaces it when the size
        # changed, and the sim loads it only while the size matches (deleting the copy of
        # a file rebuilt to the same size left optimized.json pointing at nothing, a 404).
        for old in {*SF.glob("aerial_red_s*.glb*"), *(SF / "models.d").glob("aerial_red_s*.json")}:
            if old.name.split(".")[0] not in names:
                old.unlink(missing_ok=True)
    for g, name in zip(groups, names):
        export(g, name)
    log("done")


if __name__ == "__main__":
    main()
