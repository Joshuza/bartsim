"""Build the SF track along the real centerline in Blender and export glTF.

Run headless (one instance at a time, low priority):
  nice -n 10 /Applications/Blender.app/Contents/MacOS/Blender --background \
      --python blender/build_track.py -- [--no-render] [centerline.json] [out_dir]

Reads assets/sf/centerline.json (from pipeline/build_centerline.py) and the open-air trackbed
textures data/above_ground/tex/ballast.jpg and ties.jpg (from pipeline/open_air_textures.py), and
writes assets/sf/track.glb plus preview PNGs in assets/sf/preview/.
With --pieces 2000 (how the SF track and the other track are built) it also writes the same chunks
as track_s00000.glb, track_s02000.glb and so on, about 2 km each, and registers those in
assets/sf/models.d/ instead of the whole file, so the sim fetches only the track near the train.

A longer route is built as a second file holding only the track past the first one:
  ... --python blender/build_track.py -- --no-render --from 10642 --name track_west_oakland.glb \
      assets/sf/centerline_west_oakland.json
writes assets/sf/track_west_oakland.glb (chunks from s 10642 on, named by arclength as in
track.glb) and assets/sf/models.d/track_west_oakland.json, so the sim fetches it only near there.

The Red Line (assets/sf/centerline_red.json from pipeline/build_red_line.py) adds track before
s 0 and past the West Oakland route; it is built in pieces of about 5 km so each streams on its own:
  ... --python blender/build_track.py -- --no-render --from -15648 --to -10000 --name track_red_s-15648.glb \
      assets/sf/centerline_red.json
(blender/build_red_line_track.sh builds every piece, one at a time).

The other track (assets/sf/centerline_other.json from build_centerline.py --track other) is
built the same way:
  ... --python blender/build_track.py -- --no-render --name track_other.glb --prefix track_other \
      --pieces 2000 assets/sf/centerline_other.json
Its points carry s_main, the player's arclength beside them, so each chunk's s0 and s1 extras
are the player's arclength range it sits beside (the sim shows pieces near the player), and its
own range is kept as track_s0 and track_s1. Stretches its centerline lists in rails_elsewhere
(where a station or the open-air model already lays the other track's rails) are left out.
It registers its pieces as assets/sf/models.d/track_other_s00000.json and so on.

Everything is swept or arrayed along Blender curve objects made from the
centerline: rails, third rail, cover board and trackbed are bevel profiles on
the path curve, and ties, fasteners and insulators are Array + Curve modifiers.
Only the track is built. Tunnels (blender/build_tunnels.py), stations
(blender/build_station_*.py) and scenery (blender/build_above_ground.py) are
separate models that sit on top of it.

Frames: Blender x = east, y = north, z = up. The glTF exporter's +Y up turns
that into x = east, y = up, z = -north, the frame centerline.json promises.
Cross-section coordinates below are (left of travel, up), in metres, with
(0, 0) on the track centerline at top of rail.

Sources for the dimensions:
  [FACTS]  BART System Facts, bart.gov/about/history/facts: gauge 5 ft 6 in,
           1000 V DC third rail.
  [BFS]    BART Facilities Standards, Standard Specifications R3.2.3 (May 2025),
           bart.gov/about/business/specifications. Section and article given
           at each use.
  [AREMA]  AREMA Manual for Railway Engineering, chapter 4, 119RE rail section.
  [GO95]   California PUC General Order 95, Rule 79 (Decision 72681, 1967,
           made for BART): 79.3 puts the third rail on the side of the running
           rail farthest from station platforms, 79.2 requires the insulating cover.
  ASSUMED  marks a dimension with no public figure. BART keeps those on contract
           drawings ([BFS] 34 24 13 refers to drawings for the contact rail
           position and section), so typical values are used and should be
           corrected from footage or drawings later.
"""
import json
import math
import struct
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))  # Blender does not put the script's folder on the path
import closure_rails  # noqa: E402
import third_rail  # noqa: E402
import track_open_air as open_air  # noqa: E402
import track_switch  # noqa: E402
from track_sections import (  # noqa: E402
    BALLAST_HALF_W, BALLAST_TOP, CLIP_L, CLIP_W, CONTACT_FROM_GAUGE, CONTACT_H, CONTACT_TOP, CONTACT_W, FASTENER_L, FASTENER_PITCH, FASTENER_W, GAUGE,
    INSULATOR_PITCH, INVERT, OPEN_SLAB_HALF_W, PLINTH_TOP, PLINTH_W, RAIL_HEAD, RAIL_HEIGHT, RAIL_SEAT, RAIL_X, Sections, TIE_DEPTH,
    TIE_LENGTH, TIE_PITCH, TIE_WIDTH, TUNNEL_FASTENER_PITCH, ballast_section, running_rail_sections, slab_section, third_rail_sections,
)
from crossover_shapes import COVER_SHORT_M, RAMP_DROP, RAMP_M  # noqa: E402
from track_looks import (  # noqa: E402
    BERKELEY_LOOK, BERKELEY_S, MATERIALS, MATERIALS_BY_INDEX, MAT_INDEX, OPEN_AIR_LOOK, SUBWAY_GLOW, SUBWAY_GLOW_COLOUR, SUBWAY_LOOK,
    TEXTURED, TEX_TILE_M, TILE_M,
)
from track_blender import arrayed, boxes_mesh, calibrate, evaluated_mesh, link, log, path_object, principled, profile_object, strap_mesh  # noqa: E402
from track_previews import previews  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
RENDER = "--no-render" not in ARGS
VALUED = ("--from", "--to", "--name", "--prefix", "--route", "--pieces", "--tail-m")  # options that take a value
# --from and --to build only that stretch (a route's arclength can be negative: the Red Line's
# starts at s -15648 south of Balboa Park). Without them the whole centerline is built.
FROM_S = float(ARGS[ARGS.index("--from") + 1]) if "--from" in ARGS else None
TO_S = float(ARGS[ARGS.index("--to") + 1]) if "--to" in ARGS else None
GLB_NAME = ARGS[ARGS.index("--name") + 1] if "--name" in ARGS else "track.glb"
ROUTE = ARGS[ARGS.index("--route") + 1] if "--route" in ARGS else None  # models.d "route": the sim loads it on that route only
PREFIX = ARGS[ARGS.index("--prefix") + 1] if "--prefix" in ARGS else "track"  # chunk names: PREFIX_s00500_s00750
# --pieces M also writes the chunks as files of about M metres of the player's arclength each
# (NAME_s02000.glb), registered with their range so the sim streams them; the whole file is
# still written for the Blender scripts that import it, but no longer registered.
PIECE_M = float(ARGS[ARGS.index("--pieces") + 1]) if "--pieces" in ARGS else None
PATHS = [a for i, a in enumerate(ARGS) if not a.startswith("--") and (i == 0 or ARGS[i - 1] not in VALUED)]
CENTERLINE = Path(PATHS[0]) if PATHS else ROOT / "assets" / "sf" / "centerline.json"
OUT_DIR = Path(PATHS[1]) if len(PATHS) > 1 else ROOT / "assets" / "sf"

CHUNK_M = 250.0
# --tail-m M: a last stretch shorter than M joins the chunk before it (0 keeps the Millbrae leg's 44 m end a chunk
# of its own, so its web copy rounds as finely as the rest)
TAIL_M = float(ARGS[ARGS.index("--tail-m") + 1]) if "--tail-m" in ARGS else CHUNK_M / 4
TRI_BUDGET = 1_500_000
PATH_TOLERANCE_M = 0.004  # path points are dropped while the rail stays within 4 mm
PATH_MAX_CHORD = 10  # in centerline steps, so at most 20 m between path points

# Where the other track's bed is this close (centre to centre), the trench between the two toes is
# filled with ballast flush with the shoulders, each track filling up to the middle (at
# s -150 on the Red Line the beds are 6 m apart and the ground's 10 m cells left a 1 m trench). At both mouths
# of the Berkeley tunnel the tracks spread to 7.2 m for the two bores.
FILL_MAX_M = 7.5
FILL_STEP_M = 2.0
FILL_LEAST_M = 1.0  # a shorter run is left out: where the tracks spread it lay alone across the walkway boards at Colma's south end
# Where a floor lies beside the other track's raised deck (San Bruno's south mouth, main s -14140 to -14131, where the
# track to SFO is still on its structure 1.15 m higher) the fill runs up to the deck's edge, its top this much
# inside and under the edge, so that no slot opens between the two and the fill never lies in the deck's plane.
DECK_TUCK_M = 0.03
DECK_FILL_SPANS = [(-14141.0, -14129.0)]  # main s; nowhere else does a floor lie beside a raised deck yet
DECK_FILL_STEP_M = 0.1  # finer samples there, so the fill leaves the deck's edge within a step of where the deck ends
# Where a second track parts from the first its bed starts inside the first one's, in the same plane, and the two can
# flicker (77.7 m2 at the SFO wye, main s -15045 to -14960). The second track's bed sits this much lower where
# the two overlap, more than the web copy's 3.5 mm rounding, easing to none over the last metre of overlap.
BED_UNDER_M = 0.02
LOWER_BED = {"centerline_other.json", "centerline_red_other.json", "track_leg2.json", "track_mb_station.json"}  # the second track of each PARTNER pair
# Each centerline and the one beside it.
PARTNER = {"centerline.json": "centerline_other.json", "centerline_other.json": "centerline.json",
           "centerline_red.json": "centerline_red_other.json", "centerline_red_other.json": "centerline_red.json",
           "centerline_red_millbrae.json": "../../data/red_line/corridor/track_leg2.json",
           "track_leg2.json": "../../../assets/sf/centerline_red_millbrae.json",
           "track_mb_station.json": "../../../assets/sf/centerline_red_millbrae.json"}  # Millbrae station's second track to its switch

CORRIDOR = ROOT / "data" / "red_line" / "corridor"


# ------------------------------------------------------------ track data

class Track:
    def __init__(self, path: Path) -> None:
        data = json.loads(Path(path).read_text())
        pts = np.array(data["points"])
        self.s, self.xyz = pts[:, 0], pts[:, 1:4]
        self.length = float(self.s[-1])
        self.data = data
        # The other track's points carry the player's arclength beside them as a fifth column.
        self.s_main = pts[:, 4] if pts.shape[1] > 4 else None

    def main_range(self, a: float, b: float) -> tuple[float, float]:
        """The player's arclength range beside a..b of this track (a..b itself on the player's track)."""
        if self.s_main is None:
            return a, b
        inside = self.s_main[(self.s >= a) & (self.s <= b)]
        ends = np.interp([a, b], self.s, self.s_main)
        return float(min(inside.min(initial=ends.min()), ends.min())), float(max(inside.max(initial=ends.max()), ends.max()))

    def open_spans(self, a: float, b: float) -> list[tuple[float, float]]:
        """a..b cut where it goes in or out of a tunnel."""
        ends = [m for g in self.data["segments"] for m in (g["s0"], g["s1"]) if a < m < b]
        cuts = sorted({a, b, *ends})
        return list(zip(cuts, cuts[1:]))

    def kept(self, a: float, b: float) -> list[tuple[float, float]]:
        """a..b less the stretches whose rails another model already lays (rails_elsewhere, in s_main)."""
        return without(a, b, [tuple(sorted(np.interp([r["s_main0"], r["s_main1"]], self.s_main[::-1], self.s[::-1])))  # s_main falls along s
                               for r in self.data.get("rails_elsewhere", [])])

    def pos(self, s: float) -> np.ndarray:
        return np.array([np.interp(s, self.s, self.xyz[:, k]) for k in range(3)])

    def tangent(self, s: float) -> np.ndarray:
        d = self.pos(min(s + 1, self.length)) - self.pos(max(s - 1, self.s[0]))
        return d / np.linalg.norm(d)

    def bed(self, s: float) -> str:
        kind = next(g["kind"] for g in self.data["segments"] if g["s0"] <= s <= g["s1"])
        # Direct fixation slab in the subway (and on structures), ballast and ties in the open.
        # A platform in an open cut is on slab too: the 2025 Cab Cam stopped at Balboa Park's north
        # end shows plain concrete and fasteners, no ties (data/cabcam/frames/stops/east_balboa_park_112.0s.jpg).
        at_platform = any(st["s_platform_start"] <= s <= st["s_platform_end"] for st in self.data["stations"])
        if kind not in ("tunnel", "bridge") and open_air.on_floor(s if self.s_main is None else float(np.interp(s, self.s, self.s_main)), self.s_main is not None):
            return "floor"
        return "slab" if kind in ("tunnel", "bridge") or (kind == "cut" and at_platform) else "ballast"

    def open_air(self, s: float) -> bool:
        return next(g["kind"] for g in self.data["segments"] if g["s0"] <= s <= g["s1"]) != "tunnel"

    def in_berkeley(self, s: float) -> bool:
        """Whether s of this track lies in the Berkeley subway."""
        main = s if self.s_main is None else float(np.interp(s, self.s, self.s_main))
        return ROUTE == "red" and BERKELEY_S[0] <= main <= BERKELEY_S[1]

    def third_rail_side(self, s: float) -> int:
        """+1 left, -1 right: opposite the platform of the nearest station [GO95 79.3].

        Between stations open data does not say, so in the subway the nearest station's side is kept
        and in the open the Cab Cam shows it (track_open_air.py). A track
        with no stations (pipeline/red_corridor_tracks.py) gives its side as third_rail_side.
        """
        if not self.data["stations"]:
            return self.data.get("third_rail_side", 1)
        if self.open_air(s):  # surveyed from the Cab Cam
            platforms = [(t["s_platform_start"], t["s_platform_end"], t["platform_side"]) for t in self.data["stations"]]
            beside = s if self.s_main is None else float(np.interp(s, self.s, self.s_main))
            return open_air.third_side(beside, platforms, s)
        if self.s_main is None and any(a <= s <= b for a, b in open_air.THIRD_LEFT_UNDER):
            return 1
        st = min(self.data["stations"], key=lambda t: max(t["s_platform_start"] - s, s - t["s_platform_end"], 0))
        return 1 if st["platform_side"] == "right" else -1

    def pieces(self, s0: float, s1: float) -> list[tuple[float, float, str, int]]:
        """Split s0..s1 where the trackbed or the third rail side changes: [(a, b, bed, side)]."""
        cuts = {s0, s1}
        cuts |= {g["s0"] for g in self.data["segments"] if s0 < g["s0"] < s1}
        st = self.data["stations"]
        cuts |= {m for a, b in zip(st, st[1:]) if s0 < (m := (a["s_platform_end"] + b["s_platform_start"]) / 2) < s1}
        pad = open_air.PLATFORM_PAD_M
        cuts |= {m for t in st for m in (t["s_platform_start"] - pad, t["s_platform_end"] + pad) if s0 < m < s1}
        floors = open_air.FLOOR_SPANS if self.s_main is None else open_air.OTHER_FLOOR_SPANS
        ends = [m for run in [*open_air.THIRD_LEFT, *floors] for m in run]
        if self.s_main is not None:  # it falls along this track's own arclength, or climbs on some side tracks
            order = np.argsort(self.s_main)
            ends = np.interp(ends, self.s_main[order], self.s[order], left=np.nan, right=np.nan)
        cuts |= {float(m) for m in ends if s0 < m < s1}
        cuts = sorted(cuts)
        raw = [(a, b, self.bed((a + b) / 2), self.third_rail_side((a + b) / 2)) for a, b in zip(cuts, cuts[1:])]
        out = []
        for p in raw:
            if out and out[-1][2:] == p[2:]:
                out[-1] = (out[-1][0], p[1], *p[2:])
            else:
                out.append(p)
        return out

    def lit(self, a: float, b: float) -> list[tuple[float, float, float | None]]:
        """a..b split where it goes in or out of a tunnel and every SHADE_STEP_M in the open:
        [(from, to, shadow length per metre of height, None in a tunnel)].
        None too where a side track lies sunk in a Red track's bed at a switch ("sunk"): its shadow
        sheet would lie on the other track's ties."""
        step = open_air.SHADE_STEP_M
        sunk = self.data.get("sunk", [])
        cuts = {a, b} | {g["s0"] for g in self.data["segments"] if a < g["s0"] < b} | {m for run in sunk for m in run if a < m < b}
        cuts = sorted(cuts | {float(m) for m in np.arange(math.ceil(a / step) * step, b, step)})
        out = []
        for p, q in zip(cuts, cuts[1:]):
            mid = (p + q) / 2
            shaded = self.open_air(mid) and not any(lo <= mid <= hi for lo, hi in sunk)
            k = 0.0 if shaded else None  # the slab is the same whichever way the sun falls
            if out and out[-1][2] == k:
                out[-1] = (out[-1][0], q, k)
            else:
                out.append((p, q, k))
        return out

    def path(self, a: float, b: float, origin: np.ndarray) -> list[tuple[float, float, float]]:
        """Path points from a to b relative to origin, thinned where the track is straight."""
        inside = (self.s > a + 1e-6) & (self.s < b - 1e-6)
        pts = np.vstack([self.pos(a), self.xyz[inside], self.pos(b)]) - origin
        keep = set(range(0, len(pts), PATH_MAX_CHORD)) | {len(pts) - 1}
        stack = list(zip(sorted(keep), sorted(keep)[1:]))
        while stack:  # Ramer-Douglas-Peucker inside each span
            i, j = stack.pop()
            if j - i < 2:
                continue
            chord = pts[j] - pts[i]
            rel = pts[i + 1:j] - pts[i]
            off = np.linalg.norm(rel - np.outer(rel @ chord / (chord @ chord), chord), axis=1)
            k = int(off.argmax())
            if off[k] > PATH_TOLERANCE_M:
                keep.add(i + 1 + k)
                stack += [(i, i + 1 + k), (i + 1 + k, j)]
        return [tuple(pts[i]) for i in sorted(keep)]


# ------------------------------------------------------------ build

def partner_track(track_path: Path) -> tuple["Track", KDTree] | None:
    """The track beside this one and a 2D index of its points, or None where there is none."""
    name = PARTNER.get(track_path.name)
    if name is None or not (track_path.parent / name).exists():
        return None
    other = Track(track_path.parent / name)
    index = KDTree(len(other.s))
    for k, (x, y, _) in enumerate(other.xyz):
        index.insert((x, y, 0.0), k)
    index.balance()
    return other, index


def under_partner(pts: list[tuple[float, float, float]], origin: np.ndarray, partner: tuple["Track", KDTree] | None,
                  bed: str) -> list[tuple[float, float, float]]:
    """A bed's path points, BED_UNDER_M lower where the bed lies inside its partner's (second tracks only)."""
    if partner is None or CENTERLINE.name not in LOWER_BED:
        return pts
    half = {"ballast": BALLAST_HALF_W, "floor": open_air.FLOOR_HALF_W}.get(bed, OPEN_SLAB_HALF_W)
    out = []
    for x, y, z in pts:
        _, _, apart = partner[1].find((x + origin[0], y + origin[1], 0.0))
        out.append((x, y, z - BED_UNDER_M * float(np.clip(2 * half - apart, 0.0, 1.0))))
    return out


def without(a: float, b: float, cuts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """a..b less the cuts, dropping slivers under 0.5 m."""
    out = [(a, b)]
    for lo, hi in cuts:
        out = [piece for x, y in out for piece in ((x, min(y, lo)), (max(x, hi), y)) if piece[1] - piece[0] > 0.5]
    return out


def floor_fill(bed: str) -> tuple[float, float, str]:
    """(half width, height, material) of a bed's shoulder, where the fill to the next track starts."""
    if bed == "ballast":
        return BALLAST_HALF_W, BALLAST_TOP, "ballast"
    return open_air.FLOOR_HALF_W, INVERT, "concrete_floor" if bed == "floor" else "concrete"


def abreast(line: np.ndarray, k: int, p: np.ndarray, ahead: np.ndarray) -> np.ndarray:
    """The point of a track's line square beside p, between the points next to its nearest one, k. Taking point k itself left
    a slit between the two halves of the ballast, as each half had its own idea of the middle."""
    near = line[max(k - 1, 0):k + 2]
    along = (near - p) @ ahead
    order = np.argsort(along)
    return np.array([np.interp(0.0, along[order], near[order, axis]) for axis in range(3)])


def short_runs(samples: list, filled: list) -> set:
    """The places, by their first sample, of the runs of fill that are shorter than FILL_LEAST_M.

    >>> sorted(short_runs([0, 2, 4, 4.4], [True, False, True, True])), sorted(short_runs([0, 2, 2.4], [True, True, True]))
    ([0, 2, 3], [])
    """
    out, k = set(), 0
    while k < len(samples):
        end = k
        while filled[k] and end + 1 < len(samples) and filled[end + 1]:
            end += 1
        if filled[k] and samples[end] - samples[k] < FILL_LEAST_M:
            out |= set(range(k, end + 1))
        k = end + 1
    return out


def ballast_fill(bm: bmesh.types.BMesh, track: Track, partner: tuple["Track", KDTree], a: float, b: float, origin: np.ndarray, bed: str = "ballast") -> int:
    """Faces filling the trench toward the other track from this bed's shoulder to the middle
    between the two, flush with the shoulders, wherever the other bed is of the same kind within FILL_MAX_M.
    Returns the number of faces added."""
    other, index = partner
    half_w, height, material = floor_fill(bed)
    rows = []  # per sample: (inner vertex, outer vertex) or None
    main_of = (lambda x: x) if track.s_main is None else (lambda x: float(np.interp(x, track.s, track.s_main)))
    fine = [x for x in np.arange(a, b, DECK_FILL_STEP_M) if any(a0 <= main_of(x) <= b0 for a0, b0 in DECK_FILL_SPANS)]
    samples = sorted({*np.arange(a, b - 0.05, FILL_STEP_M), b, *fine})
    for s in samples:  # b too: a mouth is seldom a whole step from a
        p, tan = track.pos(s), track.tangent(s)
        left = np.array([-tan[1], tan[0], 0.0]) / max(np.hypot(tan[0], tan[1]), 1e-9)
        _, k, _ = index.find((p[0], p[1], 0.0))
        q = abreast(other.xyz, k, p, tan)
        d = float((q - p) @ left)
        in_deck_span = any(a0 <= main_of(s) <= b0 for a0, b0 in DECK_FILL_SPANS)
        # in the deck span the other's bed is read square beside p, not at its nearest point, which turns 1 m early
        near = slice(max(k - 1, 0), k + 2)
        along = (other.xyz[near] - p) @ tan
        order = np.argsort(along)
        other_bed = other.bed(float(np.interp(0.0, along[order], other.s[near][order])) if in_deck_span else float(other.s[k]))
        to_deck = bed == "floor" and other_bed == "slab" and in_deck_span
        if not (GAUGE < abs(d) < FILL_MAX_M) or (other_bed != bed and not to_deck):
            rows.append(None)
            continue
        side = math.copysign(1.0, d)
        inner = p + side * half_w * left
        if to_deck:
            outer = q - side * (OPEN_SLAB_HALF_W - DECK_TUCK_M) * left
            top = q[2] + INVERT - DECK_TUCK_M
        else:
            outer = p + d / 2 * left
            top = (p[2] + q[2]) / 2 + height
        rows.append((bm.verts.new(Vector(inner[:2].tolist() + [p[2] + height]) - Vector(origin)),
                     bm.verts.new(Vector(outer[:2].tolist() + [top]) - Vector(origin))))
    made = 0
    alone = short_runs(samples, [r is not None for r in rows]) if b - a >= FILL_LEAST_M else set()
    for i, (r0, r1) in enumerate(zip(rows, rows[1:])):
        if r0 is None or r1 is None or i in alone:
            continue
        f = bm.faces.new((r0[0], r0[1], r1[1], r1[0]))
        f.normal_update()
        if f.normal.z < 0:
            f.normal_flip()
        f.material_index, f.smooth = MAT_INDEX[material], True
        made += 1
    for r in rows:  # samples with no face on either side
        if r is not None and not r[0].link_faces:
            bm.verts.remove(r[0])
            bm.verts.remove(r[1])
    return made


def build_chunks(track: Track) -> list[bpy.types.Object]:
    to_profile, flip, lateral = calibrate()
    order = (lambda p: p[::-1]) if flip else (lambda p: p)

    def profiles(sections: Sections, tag: str) -> dict[str, bpy.types.Object]:
        return {mat: profile_object(f"profile_{tag}_{mat}", [order(p) for p in lines], to_profile) for mat, lines in sections.items()}

    prof = {
        "rails": profiles(running_rail_sections(), "rails"),
        "rail_left": profiles(running_rail_sections((1,)), "rail_left"),  # one rail, from a frog to the points
        "rail_right": profiles(running_rail_sections((-1,)), "rail_right"),
        "slab": profiles(slab_section(), "slab"),
        "ballast": profiles(ballast_section(), "ballast"),
        1: profiles(third_rail_sections(1), "third_left"),
        -1: profiles(third_rail_sections(-1), "third_right"),
    }

    def bed_profiles(bed: str, k: float | None) -> dict[str, bpy.types.Object]:
        """The trackbed's profiles, in the open with the rails' shadow drawn in (made once per shadow length)."""
        if k is None or bed == "ballast":  # over ties and ballast the sun shadow maps draw the rails' shadow
            return prof[bed]
        if (bed, k) not in prof:
            half_w = open_air.FLOOR_HALF_W if bed == "floor" else OPEN_SLAB_HALF_W
            sections = open_air.slab_sections(k, RAIL_X, RAIL_HEAD, PLINTH_W, PLINTH_TOP, INVERT, half_w)
            sections = open_air.floor_sections(sections, INVERT) if bed == "floor" else sections
            prof[bed, k] = profiles(sections, f"{bed}_{k:+.1f}")
        return prof[bed, k]

    y = lambda left: lateral * left  # object y that lands at this offset to the left
    tie = boxes_mesh("tie", [(-TIE_WIDTH / 2, TIE_WIDTH / 2, -TIE_LENGTH / 2, TIE_LENGTH / 2, RAIL_SEAT - TIE_DEPTH, RAIL_SEAT)], "ties")
    plates = lambda name, long, wide: boxes_mesh(name, [(-long / 2, long / 2, y(c) - wide / 2, y(c) + wide / 2, PLINTH_TOP, -RAIL_HEIGHT)  # noqa: E731
                                                        for c in (RAIL_X, -RAIL_X)], "fastener")
    fasteners, clips = plates("fasteners", FASTENER_L, FASTENER_W), plates("clips", CLIP_L, CLIP_W)
    supports, clamps, third_ends = {}, {}, {}
    for side in (1, -1):
        xc = side * (GAUGE / 2 + CONTACT_FROM_GAUGE)
        xb = xc + side * 0.13
        supports[side] = boxes_mesh(f"support_{side}", [
            (-0.06, 0.06, y(xc) - 0.06, y(xc) + 0.06, INVERT, CONTACT_TOP - CONTACT_H),  # insulator under the contact rail
            (-0.025, 0.025, y(xb) - 0.025, y(xb) + 0.025, INVERT, CONTACT_TOP + 0.03),  # the cover's bracket post, its top inside the dome (a top in the cover's surface flickered)
        ], "support")
        third_ends[side] = boxes_mesh(f"third_end_{side}", [(-0.004, 0.004, y(xc) - CONTACT_W / 2, y(xc) + CONTACT_W / 2, CONTACT_TOP - RAMP_DROP - CONTACT_H, CONTACT_TOP - RAMP_DROP)], "steel_rust")
        half, l0, l1, u0, u1 = open_air.COVER_CLAMP
        clamps[side] = strap_mesh(f"clamp_{side}", half, y(xc + side * l0), y(xc + side * l1), CONTACT_TOP + u0, CONTACT_TOP + u1, "fiberglass")
    machines = {side: [boxes_mesh(name, boxes, mat) for name, boxes, mat in track_switch.machine_boxes(side, y, BALLAST_TOP, RAIL_SEAT)]
                for side in (1, -1)}  # beside a side track's points

    materials = []
    for name, (colour, metallic, roughness, texture) in MATERIALS.items():
        mat = bpy.data.materials.new(name)
        bsdf = principled(mat)
        bsdf.inputs["Base Color"].default_value = (*colour, 1.0)
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        if texture is not None:
            image = mat.node_tree.nodes.new("ShaderNodeTexImage")
            image.image = bpy.data.images.load(str(texture), check_existing=True)
            mat.node_tree.links.new(image.outputs["Color"], bsdf.inputs["Base Color"])
        if name in SUBWAY_GLOW:
            if texture is not None:
                mat.node_tree.links.new(image.outputs["Color"], bsdf.inputs["Emission Color"])
            else:
                bsdf.inputs["Emission Color"].default_value = (*colour, 1.0)
            bsdf.inputs["Emission Strength"].default_value = SUBWAY_GLOW[name]
        if name in SUBWAY_GLOW_COLOUR:
            bsdf.inputs["Emission Color"].default_value = (*SUBWAY_GLOW_COLOUR[name], 1.0)
            bsdf.inputs["Emission Strength"].default_value = 1.0
        mat.use_backface_culling = not name.startswith("fiberglass")  # the cover board is a thin sheet seen from both sides
        materials.append(mat)
    centre_index = KDTree(len(track.s))
    for k, (x, y, _) in enumerate(track.xyz):
        centre_index.insert((x, y, 0.0), k)
    centre_index.balance()

    partner = partner_track(CENTERLINE)
    line = np.column_stack([track.s, track.xyz])
    others = third_rail.beside(CENTERLINE, ROOT / "assets" / "sf", ROOT / "data" / "red_line" / "corridor")
    first, last = built_range(track)
    is_side_track = CENTERLINE.stem.startswith("track_")
    contact = third_rail.laid_runs(line, [(a, b, side) for a, b, _, side in track.pieces(first, last)], others, track.open_air, joins=is_side_track)
    track.contact = contact
    track.third_gaps = third_rail.less(first, last, [(a, b) for a, b, *_ in contact])
    log(f"  contact rail: {[(round(a), round(b), 'left' if side > 0 else 'right') for a, b, side, _, _ in contact]}")
    chunks, start = [], first
    while start < last - 1e-6:
        end = min((math.floor(start / CHUNK_M + 1e-9) + 1) * CHUNK_M, last)  # chunk ends on the 250 m grid
        if last - end < TAIL_M:  # no sliver at the end
            end = last
        origin = track.pos(start)
        temp = []  # (object, material or None to read it from the mesh)

        def sweep(a: float, b: float, profile_set: dict[str, bpy.types.Object], tag: str, bed: str | None = None, drop: float = 0.0, fall: tuple[float, float] = (0.0, 0.0)) -> None:
            pts = track.path(a, b, origin)
            if drop or any(fall):  # drop: all of it lies lower; fall: its first and last point do
                pts = [(px, py, pz - drop - fall[0] * (i == 0) - fall[1] * (i == len(pts) - 1)) for i, (px, py, pz) in enumerate(pts)]
            if bed is not None:
                pts = under_partner(pts, origin, partner, bed)
            temp.extend((path_object(f"{tag}_{mat}", pts, p), mat) for mat, p in profile_set.items())

        def array(a: float, b: float, mesh: bpy.types.Mesh, pitch: float, tag: str) -> None:
            k0 = math.ceil(a / pitch - 1e-9)
            count = math.ceil(b / pitch - 1e-9) - k0  # copies at absolute k * pitch, so chunks join in phase
            if count > 0:
                pts = np.array(track.path(a, b, origin))
                # The Curve modifier measures length along the 3D path, s is horizontal: stretch by their ratio on grades.
                scale = float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum()) / (b - a)
                path = path_object(f"{tag}_path", pts)
                temp.append((arrayed(tag, mesh, path, (k0 * pitch - a) * scale, pitch * scale, count), mesh["material"]))
                temp.append((path, None))

        def lay_contact_rail(a: float, b: float, side: int, slopes: tuple[bool, bool]) -> None:
            """The contact rail, its cover and supports from a to b, sloping down at the ends that end there [BFS 34 24 13 1.03 H]."""
            steel, cover = ({m: p for m, p in prof[side].items() if (m == "steel_rust") == is_steel} for is_steel in (True, False))
            lo, hi = a + RAMP_M * slopes[0], b - RAMP_M * slopes[1]
            sweep(lo, hi, steel, "third")
            for is_sloped, p, q, fall, end in ((slopes[0], a, lo, (RAMP_DROP, 0.0), a), (slopes[1], hi, b, (0.0, RAMP_DROP), b)):
                if is_sloped:
                    sweep(p, q, steel, "third", fall=fall)
                    path = path_object("third_end_path", track.path(max(end - 1.0, float(track.s[0])), min(end + 1.0, track.length), origin))
                    temp.append((path, None))
                    temp.append((arrayed("third_end", third_ends[side], path, end - max(end - 1.0, float(track.s[0])), 1.0, 1), "steel_rust"))
            sweep(a + COVER_SHORT_M * slopes[0], b - COVER_SHORT_M * slopes[1], cover, "third")
            for p, q in track.open_spans(lo, hi):
                array(p, q, supports[side], INSULATOR_PITCH, "supports")
                if track.open_air((p + q) / 2):  # the films show the clamps in the open; in the subway they are not seen
                    array(p, q, clamps[side], INSULATOR_PITCH, "clamps")

        kept = track.kept(start, end)
        one_rail = [(*sw["one_rail_own_s"], sw["outer"]) for sw in track.data.get("switches", []) if "one_rail_own_s" in sw]
        for x, y in kept:
            for p, q in without(x, y, [(lo, hi) for lo, hi, _ in one_rail]):
                sweep(p, q, prof["rails"], "rails")
            for lo, hi, outer in one_rail:  # from the frog to the points the inner rail would lie across the Red track's
                if max(x, lo) < min(y, hi):
                    sweep(max(x, lo), min(y, hi), prof["rail_left" if outer > 0 else "rail_right"], "rails")
                for p, q in closure_rails.spans(line, (lo, hi), -outer, others):  # it runs on between them, clear of theirs
                    if max(x, p) < min(y, q):
                        sweep(max(x, p), min(y, q), prof["rail_right" if outer > 0 else "rail_left"], "rails", drop=closure_rails.LOWER_M)
            for a, b, side, slopes in ((max(a, x), min(b, y), side, (start and a >= x, end and b <= y)) for a, b, side, start, end in contact if min(b, y) - max(a, x) > 0.05):
                lay_contact_rail(a, b, side, slopes)
            for a, b, bed, _ in track.pieces(x, y):
                for p, q, k in track.lit(a, b):
                    sweep(p, q, bed_profiles(bed, k), bed, bed)
                if bed == "ballast":
                    array(a, b, tie, TIE_PITCH, "ties")
                else:
                    middle = (a + b) / 2
                    in_open = track.open_air(middle)
                    array(a, b, clips if track.in_berkeley(middle) and not in_open else fasteners,
                          FASTENER_PITCH if in_open else TUNNEL_FASTENER_PITCH, "fasteners")
        for sw in track.data.get("switches", []):  # the switch machine at a side track's points (track_switch.py)
            m = sw["machine_own_s"]
            if start <= m < end:
                a, b = max(m - 1.0, float(track.s[0])), min(m + 1.0, track.length)
                path = path_object("machine_path", track.path(a, b, origin))
                temp.append((path, None))
                side = -track.third_rail_side(m)  # away from the track's own third rail, whose cover reaches 1.69 m
                temp.extend((arrayed(part.name, part, path, m - a, 1.0, 1), part["material"]) for part in machines[side])
        if not kept:  # another model lays all of this chunk's rails
            start = end
            continue

        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        bm = bmesh.new()
        for obj, mat in temp:
            if mat is None:
                continue
            part = evaluated_mesh(obj, dg)
            before = len(bm.faces)
            bm.from_mesh(part)
            bm.faces.ensure_lookup_table()
            for f in bm.faces[before:]:
                f.material_index = MAT_INDEX[mat]
                f.smooth = True
            bpy.data.meshes.remove(part)
        if partner is not None:
            filled = sum(ballast_fill(bm, track, partner, a, b, origin, bed)
                         for x, y in kept for a, b, bed, _ in track.pieces(x, y) if bed in ("ballast", "floor"))
            if filled:
                log(f"  ballast fill toward the other track: {filled} faces in s {start:.0f} to {end:.0f}")
        open_air_look(bm, origin, track, centre_index)
        name = f"{PREFIX}_s{round(start):05d}_s{round(end):05d}"
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        for mat in materials:
            mesh.materials.append(mat)
        mesh.set_sharp_from_angle(angle=math.radians(40))  # crisp rail and box edges, smooth along the track
        obj = link(bpy.data.objects.new(name, mesh))
        obj.location = origin
        obj["s0"], obj["s1"] = track.main_range(start, end)
        if track.s_main is not None:
            obj["track_s0"], obj["track_s1"] = float(start), float(end)
        obj["beds"] = ",".join(sorted({p[2] for p in track.pieces(start, end)}))
        for o, _ in temp:
            data = o.data
            bpy.data.objects.remove(o)
            (bpy.data.curves if isinstance(data, bpy.types.Curve) else bpy.data.meshes).remove(data)
        chunks.append(obj)
        start = end
    log(f"built {len(chunks)} chunks")
    return chunks


def deck_floor(f: bmesh.types.BMFace, origin: np.ndarray, rail: np.ndarray) -> bool:
    """Whether a slab face is the floor (at INVERT under the rails' top) and not a plinth's top or side: its height over
    the rail measured along its own normal, so the deck's tilt on a curve does not matter."""
    if f.normal.z < 0.9:
        return False
    return float(np.dot(np.array(f.calc_center_median()) + origin - rail, np.array(f.normal))) < (INVERT + PLINTH_TOP) / 2


def open_air_look(bm: bmesh.types.BMesh, origin: np.ndarray, track: Track, centre_index: KDTree) -> None:
    """Weather the track out of the tunnels: its rails take the rusted materials and a slab the
    stained concrete. The ballast, ties and the subway slab get texture coordinates (a top-down
    projection for the ballast, a box projection for the others, TEX_TILE_M or TILE_M per repeat,
    in the chunk's own frame). Chunks with none of them get no texture coordinates at all."""
    for layer in list(bm.loops.layers.uv.values()):  # curves bring generated coordinates nobody uses
        bm.loops.layers.uv.remove(layer)
    for f in bm.faces:
        name = MATERIALS_BY_INDEX[f.material_index]
        if name in OPEN_AIR_LOOK or name in BERKELEY_LOOK:
            c = f.calc_center_median()
            s = float(track.s[centre_index.find((c.x + origin[0], c.y + origin[1], 0.0))[1]])
            if track.open_air(s):
                s_main = s if track.s_main is None else float(np.interp(s, track.s, track.s_main))
                grey = name == "concrete_floor" and open_air.grey_floor(s_main)
                deck = name == "concrete" and track.s_main is not None and open_air.grey_deck(s_main) and deck_floor(f, origin, track.pos(s))
                f.material_index = MAT_INDEX["concrete_open_floor" if grey else "concrete_open_deck" if deck else OPEN_AIR_LOOK[name]]
            elif name in BERKELEY_LOOK and track.in_berkeley(s):
                f.material_index = MAT_INDEX[BERKELEY_LOOK[name]]
            elif name in SUBWAY_LOOK:
                f.material_index = MAT_INDEX[SUBWAY_LOOK[name]]
    open_faces = [f for f in bm.faces if MATERIALS_BY_INDEX[f.material_index] in TEXTURED]
    if not open_faces:
        return
    uv = bm.loops.layers.uv.new("UVMap")
    for f in open_faces:
        if MATERIALS_BY_INDEX[f.material_index] in TILE_M:
            along_the_track(f, uv, origin, track, centre_index)
            continue
        n = f.normal
        if MATERIALS_BY_INDEX[f.material_index] == "ballast" or abs(n.z) >= max(abs(n.x), abs(n.y)):
            axes = (0, 1)
        else:
            axes = (1, 2) if abs(n.x) >= abs(n.y) else (0, 2)
        for loop in f.loops:
            co = loop.vert.co
            loop[uv].uv = (co[axes[0]] / TEX_TILE_M, co[axes[1]] / TEX_TILE_M)


def along_the_track(f: bmesh.types.BMFace, uv: bmesh.types.BMLayerItem, origin: np.ndarray, track: Track, centre_index: KDTree) -> None:
    """Lays the subway floor's picture across the track, its middle on the track's, so that the drain line and the dirt
    along the rails that proc_track.py paints lie where they belong."""
    tile = TILE_M[MATERIALS_BY_INDEX[f.material_index]]
    c = f.calc_center_median()
    i = centre_index.find((c.x + origin[0], c.y + origin[1], 0.0))[1]
    s = float(track.s[i])
    p, t = track.pos(s), track.tangent(s)
    t = t[:2] / math.hypot(t[0], t[1])
    turn = math.floor(s / tile) * tile  # small numbers, as the file keeps them in single precision
    for loop in f.loops:
        v = np.array(loop.vert.co[:2]) + origin[:2] - p[:2]
        loop[uv].uv = ((t[0] * v[1] - t[1] * v[0]) / tile + 0.5, (s - turn + float(v @ t)) / tile)


# ------------------------------------------------------------ checks and export

def cross_section(track: Track, obj: bpy.types.Object, s: float, material: str) -> np.ndarray:
    """(left, up) of the chunk's vertices of one material lying in the cross-section at s."""
    p, t = track.pos(s), track.tangent(s)
    left = np.array([-t[1], t[0], 0.0]) / math.hypot(t[0], t[1])
    mesh = obj.data
    wanted = {MAT_INDEX[material], MAT_INDEX.get(OPEN_AIR_LOOK.get(material), -1)}  # either look of the same part
    used = {v for f in mesh.polygons if f.material_index in wanted for v in f.vertices}
    co = np.array([mesh.vertices[i].co for i in sorted(used)]) + np.array(obj.location) - p
    near = np.abs(co @ t) < 0.02
    return np.column_stack([co[near] @ left, co[near, 2]])


def built_range(track: Track) -> tuple[float, float]:
    """The arclength range this run builds: --from and --to, or the whole centerline."""
    return (float(track.s[0]) if FROM_S is None else FROM_S, track.length if TO_S is None else TO_S)


def self_check(track: Track, chunks: list[bpy.types.Object]) -> int:
    first, last = built_range(track)
    # Check only where rails were laid: the other track leaves out its rails_elsewhere stretches.
    inset = min(20.0, (last - first) / 4)  # clear of the ends, also on the 34 m through the box at s -3984
    laid = [(a + inset, b - inset) for x, y in [(first, last)] for a, b in (track.kept(x, y) if track.s_main is not None else [(x, y)])]
    on_rails = lambda s: any(a <= s <= b for a, b in laid)  # noqa: E731
    built = [st for st in track.data["stations"] if first < st["s_center"] < last and on_rails(st["s_center"])]
    kappa_s = max((s for a, b in laid for s in np.arange(a, b, 10.0)), key=lambda s: np.linalg.norm(track.tangent(s + 10) - track.tangent(s - 10)))
    for label, s in (("tightest curve", kappa_s), *([("first station", built[0]["s_center"])] if built else [])):
        s = float(track.s[np.abs(track.s - s).argmin()])
        obj = next(c for c in chunks if c.get("track_s0", c["s0"]) <= s <= c.get("track_s1", c["s1"]))
        def ring(material: str, least: int) -> tuple[float, np.ndarray]:
            for near in sorted(track.s[np.abs(track.s - s) <= 10.5], key=lambda x: abs(x - s)):  # path points are thinned on straights; the other track's points are not 2 m apart
                found = cross_section(track, obj, near, material)
                if len(found) >= least:
                    return near, found
            raise AssertionError(f"no {material} cross-section found near s = {s}")

        near, head = ring("steel_running", 10)
        l, r = head[head[:, 0] > 0], head[head[:, 0] < 0]
        gauge = l[:, 0].min() - r[:, 0].max()
        tilt = l[:, 1].max() - r[:, 1].max()
        log(f"check at the {label} (s = {near:.0f} m): gauge {gauge * 1000:.1f} mm, left minus right rail top {tilt * 1000:+.1f} mm, "
            f"rail top {max(l[:, 1].max(), r[:, 1].max()) * 1000:+.1f} mm from the centerline height")
        assert abs(gauge - GAUGE) < 0.003, "rails are not at gauge"
        assert abs(tilt) < 0.003 and abs(l[:, 1].max()) < 0.003, "rails are twisted or off the centerline height"
        if any(a - 11 <= near <= b + 11 for a, b in getattr(track, "third_gaps", [])):
            log(f"  third rail gapped at s {near:.0f}: another track runs close")
            continue
        third_s, third = ring("fiberglass", 2)  # swept on its own piece path, so it may sit at another point
        want = {side for a, b, side, *_ in track.contact if a - 1 <= third_s <= b + 1}  # both where two runs overlap at a change of side
        assert set(np.sign(third[:, 0])) <= want, "third rail is on the wrong side"
        log(f"  third rail cover on the {' and '.join('left' if side > 0 else 'right' for side in sorted(want))}, {abs(third[:, 0]).min():.2f}..{abs(third[:, 0]).max():.2f} m from the centerline")
    tris = sum(len(f.vertices) - 2 for c in chunks for f in c.data.polygons)
    log(f"triangles: {tris:,} in {len(chunks)} chunks (budget {TRI_BUDGET:,})")
    assert tris < TRI_BUDGET, "triangle budget exceeded"
    return tris


def export_glb(chunks: list[bpy.types.Object], path: Path) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    for c in chunks:
        c.select_set(True)
    bpy.context.view_layer.objects.active = chunks[0]
    wanted = dict(
        filepath=str(path), export_format="GLB", use_selection=True, export_yup=True,
        export_draco_mesh_compression_enable=False, export_texcoords=True, export_normals=True,
        export_materials="EXPORT", export_extras=True, export_apply=False, export_cameras=False,
        export_lights=False, export_animations=False,
    )
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})
    raw = path.read_bytes()
    json_len = struct.unpack_from("<I", raw, 12)[0]
    gltf = json.loads(raw[20:20 + json_len])
    tris = sum(gltf["accessors"][p["indices"]]["count"] // 3 for m in gltf["meshes"] for p in m["primitives"])
    names = [n["name"] for n in gltf["nodes"]]
    assert len(names) == len(chunks) and all(n.startswith(PREFIX + "_s") for n in names), "unexpected nodes in the glb"
    first = next(n for n in gltf["nodes"] if n["name"] == chunks[0].name)
    loc = chunks[0].location
    assert np.allclose(first["translation"], [loc.x, loc.z, -loc.y], atol=1e-3), "glb is not x east, y up, z -north"
    log(f"wrote {path}: {len(raw) / 1e6:.1f} MB, {len(names)} nodes, {tris:,} triangles, "
        f"{len(gltf['materials'])} materials, first node at {np.round(first['translation'], 2).tolist()}")


def export_pieces(chunks: list[bpy.types.Object], label: str) -> None:
    """Export the chunks again in files of about PIECE_M metres, grouped by the player's s0, and register each."""
    groups: dict[int, list[bpy.types.Object]] = {}
    for c in sorted(chunks, key=lambda c: c["s0"]):
        groups.setdefault(int(c["s0"] // PIECE_M), []).append(c)
    for n, group in groups.items():
        name = f"{Path(GLB_NAME).stem}_s{round(n * PIECE_M):05d}.glb"
        export_glb(group, OUT_DIR / name)
        s0, s1 = round(min(c["s0"] for c in group), 1), round(max(c["s1"] for c in group), 1)
        entry = {"url": (OUT_DIR / name).relative_to(ROOT / "assets").as_posix(), "kind": "track",
                 "name": f"{label} from {round(s0)} to {round(s1)}", "s0": s0, "s1": s1}
        (OUT_DIR / "models.d" / (Path(name).stem + ".json")).write_text(json.dumps(entry, indent=1) + "\n")


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    track = Track(CENTERLINE)
    log(f"centerline {CENTERLINE}: {track.length:.0f} m, {len(track.s)} points")
    chunks = build_chunks(track)
    self_check(track, chunks)
    export_glb(chunks, OUT_DIR / GLB_NAME)
    url = (OUT_DIR / GLB_NAME).relative_to(ROOT / "assets").as_posix()
    first, last = built_range(track)
    partial = FROM_S is not None or TO_S is not None
    entry = None
    if track.s_main is not None:  # the other track: its chunks shown by the player's arclength
        entry = {"url": url, "kind": "track", "name": "Other track"}
        if partial:  # a piece: its range in the player's arclength, so the sim loads it only near there
            s0, s1 = sorted(float(x) for x in np.interp([first, last], track.s, track.s_main))
            entry |= {"s0": round(s0, 1), "s1": round(s1, 1)}
    elif partial:  # a partial track: register it with its range, so the sim loads it only near there
        name = f"Track past {round(first)}" if TO_S is None else f"Track from {round(first)} to {round(last)}"
        entry = {"url": url, "kind": "track", "name": name, "s0": first, "s1": last}
    if PIECE_M:
        entry = None
        (OUT_DIR / "models.d" / (Path(GLB_NAME).stem + ".json")).unlink(missing_ok=True)
        export_pieces(chunks, "Other track" if track.s_main is not None else "Track")
    if entry:
        entry |= {"route": ROUTE} if ROUTE else {}
        (OUT_DIR / "models.d" / (Path(GLB_NAME).stem + ".json")).write_text(json.dumps(entry, indent=1) + "\n")
    if RENDER:
        previews(track, OUT_DIR / "preview")
    log("done")


main()
