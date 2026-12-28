"""The lines on a road, laid out once for the whole road rather than way by way.

OpenStreetMap draws a road as many ways: a divided road as two one-way carriageways, and each of those in pieces that
start and stop wherever a tag changes, with lane counts of 2, 3, 4 or none from piece to piece. Painted way by way, the
lines jumped at every joint, solid edge lines stood between lanes of one direction where two carriageways' asphalt
met, and nothing marked the change of direction. Here the ways of one road are joined into chains first:
  chain     the ways of one name and class that meet end to end, one-way ones in their direction of travel
  partner   for a one-way chain, the other carriageway: a chain of the same road, PAIR_M or nearer on its left,
            heading the other way
Along each chain, every SAMPLE_M, the cross-section in metres right of the chain (traffic keeps right):
  lanes     the road's through lanes: the mapped count of its pieces of THROUGH_M or more, weighted by length (short
            pieces at junctions count their turn pockets too; unmapped pieces take the road's count), else 2 for a
            one-way street and one each way. Each LANE_MIN_M to LANE_M wide, as the asphalt allows
  yellow    where the directions part. A two-way road: a double yellow line between its directions, or a two-way
            left-turn lane between solid and broken yellow lines where one is mapped (centre_turn_lane,
            lanes:both_ways). Each direction takes its lanes:forward or lanes:backward, else half the road's, so the
            yellow line stands off the middle where one direction has more. A carriageway of a
            divided road: its lanes stand centred on its mapped line, as the map draws a carriageway along its middle,
            and its yellow left edge line (California MUTCD 3B.06) at their left, so the two yellow lines frame the
            median where the carriageways are mapped apart; where they are mapped too close for that, the lanes keep
            off the line halfway between them
  pockets   a piece mapped with more lanes than the road, whose turn:lanes names left-only or right-only lanes,
            has them as turn pockets beside the through lanes, opened over POCKET_TAPER_M, with solid white lines
  lines     broken white between lanes, in the one rhythm of street_markings.dash_spans; a solid white edge line
            on trunk, primary and secondary roads at the lanes' right
A change in the lane count or the lanes' width is eased over TAPER_M (the MUTCD's merging taper, L = W S^2 / 60, for
a 12 ft lane at 30 mph, 180 ft): a lane line only runs where both its lanes are whole, so a lane opens or ends beside
the edge line and no line crosses a lane.
At a junction with another street every line of the chain stops. Where both roads are trunk to tertiary, each
direction entering it has a stop line (MUTCD 3B.16: 12 to 24 in wide, 4 ft before the crosswalk) and, if no crossing
is mapped there, a crosswalk of two transverse lines (3B.18) from the yellow line to the kerb.
car_lanes gives the cars the same lanes.
"""
from __future__ import annotations

from collections import Counter

import numpy as np
import shapely
from scipy import ndimage
from scipy.interpolate import make_smoothing_spline
from scipy.spatial import cKDTree
from shapely.geometry import LineString
from shapely.ops import unary_union

import open_air_data as oa
import street_markings as sm
import red_line_ground as rg
import street_measured
import street_surfaces
from open_air_ground import STREET_W, as_it_lies, lifted

SAMPLE_M = 1.0
REACH_M = 20.0                     # drawn kerbs are looked for this far either side
SHORT_M = 30.0                     # a chain shorter than this lies in a junction: no lines
APPROACH_M = 20.0                  # a stop line only where a direction has come this far outside the junction
PAIR_M = 40.0                      # carriageways of one road lie no farther apart than this
JOIN_M = 1.5                       # ways whose ends are this close run on into each other
THROUGH_M = 60.0                   # pieces shorter than this, at junctions, carry turn pockets in their lane count
TAPER_M = 55.0
BAY_M = 50.0                       # ASSUMED: a turn bay on a long piece, taper and storage: about 165 ft
KERB_LINE_GAP_M = 1.5             # an edge line stands at the lanes' side only where the asphalt beyond is narrower than
                                   # this; past it the strip at the kerb reads as parking, left plain unless the aerial shows a line
POCKET_TAPER_M = 30.0              # a turn pocket opens over this: 8:1 for a 3.6 m lane, the low end of the 8:1 to 15:1
                                   # bay tapers in NCHRP Report 745 (nap.edu/read/22607/chapter/5)
LEAST_SHARE = 0.3                  # a carriageway bent this far off its road (about 70 degrees) moves its yellow no farther for it
MIDDLE_STEPS = 16                  # halvings that find the middle between two carriageways, to 1 mm in 80 m
HALFWAY = True                     # the three Macdonald Avenue changes below; street_markings.picked()
                                   # also draws each road without them and keeps them only where they paint no worse
SPLIT_FILL_M = 25.0                # a carriageway's gap to the other runs on this far past where the other ends
CENTRE_STEADY_M = 40.0            # the chain is a smoothing spline that keeps no bend shorter than this, so lines offset from
                                   # it follow the road's curve and do not kink at the map's nodes
ROOM_STEADY_M = 41.0              # the room the drawn kerbs leave is taken as its median over this: lane widths hold
MEDIAN_NEAR_M = 2.5                # a divided road's yellow line is drawn along its median's kerb this near its lanes' line, and the lanes' own yellow left out as near to that kerb line
NOSE_DEG = 20.0                    # a median's kerb turning more than this off the road is its nose
NOSE_TURN_DEG = 6.0                # and its yellow line ends where its kerb first turns this far toward or away from the lanes'
                                   # line: under NOSE_DEG the first metres of the nose's round hooked it; a tapered
                                   # island narrows far more slowly (Macdonald Avenue at 7230,22065, under 2 degrees)
HOLE_M2 = 20.0                     # holes in the drawn asphalt smaller than this are slivers, not islands
TILE_EDGE_M = 1.5                  # the asphalt's edge this near the tile's is a cut, not a kerb
WALK_SAME = 0.4                    # a crosswalk this much under one drawn already is the same one
WALK_NEAR_M = 4.0                  # a far arm's crosswalk this near a road's own, parallel, is the same one
WALK_TWIN_M = 2.5                  # a road's own crosswalk this near another, parallel: the other one-way way's twin
WALK_SKEW_COS = np.cos(np.radians(8.0))  # a crosswalk's two lines further apart in heading than this are not drawn
WALK_APART_M = 1.0                 # two crosswalks at an angle stay this far apart
WALK_BAND_M = 1.6                  # no road line runs within this of a crosswalk line
STUB_M = 8.0                       # a solid line this short left past a crosswalk is left out
CORNER_END_M = 1.5                 # a kerb return is lined where both its ends come this near an edge or crosswalk line's end
CORNER_LONG_M = 35.0               # and it is no longer than this
WALK_REF_M = 15.0                  # a crosswalk is as wide as the road is this far back from the junction
MIN_PIECE_M = 1.0                  # a dash cut shorter than this at a junction is left out
MIN_SOLID_M = 3.05                 # and a solid line cut shorter than a dash
MIN_YELLOW_M = 6.0                 # and a centre line piece shorter than this: a scrap left between two crosswalks
                                   # inside a junction (40th Street at Walter Miles Way)
TURN_LEFT, TURN_RIGHT = {"left", "sharp_left"}, {"right", "sharp_right"}
JUNCTION_JOIN_M = 6.0              # junction boxes this close are one junction (a divided road's medians are narrower)
NODE_M = 1.0                       # a way's end this near the chain's end meets it at one node
LANE_M, LANE_MIN_M = 3.6, 3.0      # 12 ft lanes, 10 ft at the least (Caltrans Highway Design Manual 301.1)
LANE_WIDE_M = 3.9                  # 12.8 ft: a lane is widened up to this before the kerb strip grows past a parking lane
STOP_M = 0.45                      # 18 in
KERB_STRIP_M = 2.4                 # ASSUMED: a parking or bike strip at the kerb of a divided road, 8 ft
WALK_LINE_GAP_M = 3.0              # the crosswalk's two lines, this far apart between their middles (10 ft)
STOP_BACK_M = 1.2                  # 4 ft from the crosswalk
YELLOW_HALF_M = (sm.DOUBLE_GAP_M + sm.LINE_M) / 2  # from a double yellow's middle to the middle of each of its lines
MAJOR = sm.CENTRE_ON
CLIP_IN_M = 0.3                    # every line keeps this far inside the drawn asphalt
CONFLICT_DEG = 8.0                  # at more than this to each other (the check's across)
CONFLICT_M = 2.5                   # lines of two roads nearer than this at an angle cannot both stand
PATCH_M = 12.0                     # round such a place the asphalt is left bare but for its edge lines
MERGE_M = 40.0                     # a road's end this near another's line merges into it
SAME_WAY_M = 150.0                 # a one-way piece shorter than this on a longer one of its name, the same way, has no lines
SAME_WAY_SHARE = 0.4               # of its length on the longer one
INSIDE_M = 1.0                     # a one-way piece no farther than this past a two-way road's mapped edge lies in it


class Chain:
    """Ways of one road joined end to end: samples xy (n, 2) in order of travel, the lanes mapped on each sample's
    piece (0: none) and that piece's length, the asphalt's half width, and the ways it was made of."""

    def __init__(self, ways: list[dict]) -> None:
        self.ways = ways
        w = ways[0]
        self.name, self.kind, self.slip, self.one_way = w["name"], w["kind"], w["slip"], w["one_way"]
        xy, lanes, piece, along, half, dirs, centre, way_at = [], [], [], [], [], {1: [], -1: []}, [], []
        for i, w in enumerate(ways):
            p = w["axis"]
            at = np.linspace(0, p.length, max(int(round(p.length / SAMPLE_M)), 1) + 1)
            pts = shapely.get_coordinates(shapely.line_interpolate_point(p, at))
            if xy:
                pts, at = pts[1:], at[1:]
            xy.append(pts)
            along.append(at)
            lanes.append(np.full(len(pts), w["lanes"]))
            piece.append(np.full(len(pts), p.length))
            half.append(np.full(len(pts), w["width"] / 2))
            for side in (1, -1):
                dirs[side].append(np.tile(w["dirs"][side], (len(pts), 1)))
            centre.append(np.full(len(pts), w["centre"]))
            way_at.append(np.full(len(pts), i))
        self.way_at = np.concatenate(way_at)
        self.xy, self.half = steady(np.vstack(xy)), np.concatenate(half)
        self.lanes, self.piece, self.along = np.concatenate(lanes).astype(float), np.concatenate(piece), np.concatenate(along)
        self.dirs = {side: np.vstack(v).astype(float) for side, v in dirs.items()}  # (lanes, left pockets, right pockets)
        self.centre = np.concatenate(centre)
        t = np.gradient(ndimage.uniform_filter1d(self.xy, 5, axis=0, mode="nearest"), axis=0)
        t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
        self.ahead, self.right = t, np.column_stack([t[:, 1], -t[:, 0]])
        self.line = LineString(self.xy) if len(self.xy) > 1 else None

    def phase(self, table: dict) -> np.ndarray:
        """Each sample's place in the dashes' rhythm, in metres: from phase_table, the same in every tile, so a road's dashes
        keep their spacing from way to way and tile to tile, and all its lanes are in step. A way the table lacks
        carries on from the sample before it."""
        out = np.zeros(len(self.xy))
        for i, w in enumerate(self.ways):
            k = np.flatnonzero(self.way_at == i)
            along = self.along[k] if not w.get("flipped") else w["axis"].length - self.along[k]  # along the way as ways_of drew it
            if w["id"] in table:
                start, sense = table[w["id"]]
                out[k] = start + sense * along
            else:  # on from the sample before, in the chain's direction
                before = out[k[0] - 1] if k[0] > 0 else 0.0
                out[k] = before + (self.along[k] - (self.along[k[0]] - SAMPLE_M if k[0] > 0 else 0.0))
        return out

    def offset(self, off: np.ndarray, keep: np.ndarray) -> list[LineString]:
        """The runs of the chain moved off metres to the right, where keep holds."""
        pts = self.xy + self.right * np.broadcast_to(off, len(self.xy))[:, None]
        out, k = [], 0
        while k < len(pts):
            if not keep[k]:
                k += 1
                continue
            j = k
            while j < len(pts) and keep[j]:
                j += 1
            if j - k >= 2:
                out.append(LineString(pts[k:j]))
            k = j
        return out


def steady(xy: np.ndarray) -> np.ndarray:
    """The chain's points as a smoothing spline over their length, its ends held: OpenStreetMap bends a road at every node,
    and every line offset from the raw points kinked there. Smoothed over 9 m, lines still bent up to 26 degrees in
    10 m and stood 2.3 m off the road's curve on Martin Luther King Jr Way at 52nd Street. The spline's penalty
    takes out bends shorter than CENTRE_STEADY_M and keeps the road's own curves, which are far longer."""
    if len(xy) < 5:
        return xy
    keep = np.r_[True, np.hypot(*np.diff(xy, axis=0).T) > 1e-6]
    pts = xy[keep]
    if len(pts) < 5:
        return xy
    at = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])
    weight = np.ones(len(pts))
    weight[[0, -1]] = 1e4  # its ends where the map has them, where it meets the next road
    lam = (CENTRE_STEADY_M / (2 * np.pi)) ** 4  # a penalised cubic spline passes half of a bend this long
    out = np.column_stack([make_smoothing_spline(at, pts[:, i], w=weight, lam=lam)(np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(xy, axis=0).T))])) for i in (0, 1)])
    out[[0, -1]] = xy[[0, -1]]
    return out


def held(v: np.ndarray) -> np.ndarray:
    """v's running median over ROOM_STEADY_M, across its gaps; NaN where v is NaN. The drawn kerb's distance jumps at
    every driveway and corner, and lanes sized to it at each metre bent the lines in and out."""
    ok = np.isfinite(v)
    if ok.sum() < 2:
        return v
    filled = np.interp(np.arange(len(v)), np.flatnonzero(ok), v[ok])
    return np.where(ok, ndimage.median_filter(filled, max(int(ROOM_STEADY_M / SAMPLE_M), 1), mode="nearest"), np.nan)


def turns(value: str) -> tuple[int, int, int]:
    """(lanes, left-turn-only lanes, right-turn-only lanes) of a turn:lanes value."""
    if not value:
        return 0, 0, 0
    entries = [set(e.split(";")) - {""} for e in value.split("|")]
    left = sum(1 for e in entries if e & TURN_LEFT and e <= TURN_LEFT | {"slight_left", "reverse"})
    right = sum(1 for e in entries if e & TURN_RIGHT and e <= TURN_RIGHT | {"slight_right"})
    return len(entries), left, right


def count(tags: dict, key: str) -> int:
    return int(tags[key]) if str(tags.get(key, "")).isdigit() else 0


def directions(tags: dict, one_way: bool, lanes: int) -> dict[int, tuple[int, int, int]]:
    """Each direction's mapped (lanes, left-turn pocket lanes, right-turn pocket lanes): 1 along the way, -1 against
    it; 0 where not mapped. OpenStreetMap counts a two-way road's lanes for both directions together."""
    if one_way:
        n, left, right = turns(tags.get("turn:lanes") or tags.get("turn:lanes:forward", ""))
        return {1: (lanes or count(tags, "lanes:forward") or n, left, right), -1: (0, 0, 0)}
    out = {}
    for side, suffix in ((1, "forward"), (-1, "backward")):
        n, left, right = turns(tags.get(f"turn:lanes:{suffix}", ""))
        out[side] = (count(tags, f"lanes:{suffix}") or n, left, right)
    return out


def ways_of(line, data: dict) -> list[dict]:
    # each street as wide as street_surfaces draws it; a test's own line has no table
    widths = street_surfaces.drawn_widths(line) if isinstance(line, rg.Line) else {}
    out = []
    for e in map(as_it_lies, data["elements"]):
        tags = e.get("tags", {})
        kind = tags.get("highway")
        if e["type"] != "way" or kind not in STREET_W or kind == "service" or lifted(tags) or len(e.get("geometry", [])) < 2:
            continue
        xy = oa.way_xy(line, e["geometry"])
        if tags.get("oneway") == "-1":
            xy = xy[::-1]
        axis = LineString(xy)
        if axis.length < 1:
            continue
        one_way, lanes, _ = sm.marked_lanes(tags)
        ident = e.get("id", len(out))
        width = widths.get(ident, STREET_W[kind])
        out.append({"id": ident, "name": tags.get("name") or tags.get("ref") or f"#{ident}", "highway": kind, "width": width,
                    "kind": kind.replace("_link", ""), "slip": kind.endswith("_link"), "one_way": one_way, "lanes": lanes,
                    "dirs": directions(tags, one_way, lanes),
                    "centre": tags.get("centre_turn_lane") == "yes" or count(tags, "lanes:both_ways") > 0 or "turn:lanes:both_ways" in tags,
                    "axis": axis, "area": axis.buffer(width / 2, cap_style="flat"),
                    "reserved": any(tags.get(k) == "designated" for k in ("bus", "hov", "psv"))})
    return [w for w in out if not lane_of(w, out)]


def lane_of(w: dict, ways: list[dict]) -> bool:
    """Whether a one-way way is only a bus or carpool lane of a carriageway beside it, mapped as its own way from the
    same node to the same node: painted as a carriageway of its own it took a yellow line facing traffic going its
    own way (Sacramento Street at 13460,15276)."""
    ends = lambda v: np.array([v["axis"].coords[0], v["axis"].coords[-1]])
    return w["reserved"] and w["one_way"] and any(
        o is not w and o["one_way"] and not o["reserved"] and o["name"] == w["name"] and (np.hypot(*(ends(o) - ends(w)).T) < JOIN_M).all()
        for o in ways)


def runs_on(a: LineString, b: LineString, forward: bool, flip: bool) -> bool:
    """Whether way b carries on from way a's end (forward) or into its start, turning less than a right angle: the two
    carriageways of a divided road meet end to start where it splits, and are not one road turning back."""
    b = b.reverse() if flip else b
    end = (lambda g: np.diff(np.array(g.coords)[-2:], axis=0)[0]) if forward else (lambda g: np.diff(np.array(g.coords)[:2], axis=0)[0])
    start = (lambda g: np.diff(np.array(g.coords)[:2], axis=0)[0]) if forward else (lambda g: np.diff(np.array(g.coords)[-2:], axis=0)[0])
    return float(end(a) @ start(b)) > 0


def chains_of(ways: list[dict]) -> list[Chain]:
    """Join each road's ways end to end; a two-way way is turned round where that lets it join."""
    groups: dict[tuple, list[int]] = {}
    for i, w in enumerate(ways):
        groups.setdefault((w["name"], w["kind"], w["slip"], w["one_way"]), []).append(i)
    ways = list(ways)
    out = []
    for idx in groups.values():
        left = set(idx)
        while left:
            run = [left.pop()]
            for forward in (True, False):
                while True:
                    tip = np.array(ways[run[-1]]["axis"].coords[-1] if forward else ways[run[0]]["axis"].coords[0])
                    found = next(((j, flip) for j in sorted(left) for flip in ((False,) if ways[j]["one_way"] else (False, True))
                                  if np.hypot(*(np.array(ways[j]["axis"].coords[(0 if forward else -1) if not flip else (-1 if forward else 0)]) - tip)) < JOIN_M
                                  and runs_on(ways[run[-1] if forward else run[0]]["axis"], ways[j]["axis"], forward, flip)), None)
                    if found is None:
                        break
                    j, flip = found
                    left.discard(j)
                    if flip:
                        ways[j] = {**ways[j], "axis": ways[j]["axis"].reverse(), "dirs": {1: ways[j]["dirs"][-1], -1: ways[j]["dirs"][1]},
                                   "flipped": not ways[j].get("flipped", False)}
                    run = run + [j] if forward else [j] + run
            out.append(Chain([ways[i] for i in run]))
    return [c for c in out if c.line is not None]


def mapped_lanes(c: Chain) -> tuple[float, float]:
    """(most, typical) of the counts mapped on the chain's pieces of THROUGH_M or more (else on any of its pieces):
    the most, and the length-weighted median with a half rounded up. 0, 0 when none is mapped."""
    for pick in ((c.lanes > 0) & (c.piece >= THROUGH_M), c.lanes > 0):
        if pick.any():
            v = np.sort(c.lanes[pick])
            mid = v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2
            return float(v[-1]), float(np.ceil(mid))
    return 0.0, 0.0


def through_lanes(c: Chain, room: np.ndarray, default: float) -> np.ndarray:
    """The lanes of a carriageway of a divided road, one count for the chain: as many LANE_M lanes as its drawn width
    holds beside a KERB_STRIP_M strip at the kerb, up to the most its long pieces are mapped with. The map gives San
    Pablo Avenue at del Norte 2, 3 or 4 piece by piece; the aerial (NAIP 2022, 0.65 m) has three lanes each way beside a
    planted median, as the drawn 14.6 m gives. Other roads: the typical mapped count, else default."""
    most, typical = mapped_lanes(c)
    if not most:
        return np.full(len(c.xy), default)
    if np.isnan(room).all():
        return np.full(len(c.xy), typical)
    fits = np.floor((np.nanmedian(room) - KERB_STRIP_M) / LANE_M + 1e-6)
    return np.full(len(c.xy), float(np.clip(fits, typical, most)))


def own_lanes(c: Chain, side: int) -> np.ndarray:
    """At each sample, the most through lanes direction side may be painted with: what the tags of the sample's own way
    give that way (its lanes that way, half a two-way road's), so no way is painted with more lanes than its map has.
The chain's count came from all its pieces, and a piece mapped 2 on a road mapped 3 elsewhere got 3 (John
    Daly Boulevard). Its turn lanes count in: on a long piece they are at its end, and the aerial has the lanes the
    whole count gives along it (7th Street at 10241,7956: lanes:backward 2 with a left turn, two lanes each way). Short
    pieces at junctions take the nearest long piece's; an untagged one keeps the chain's count (inf), as a chain with
    none does."""
    n = c.dirs[side][:, 0]
    if c.one_way:
        cap = np.where(n > 0, n, np.inf)
    else:
        whole = np.ceil((c.lanes - c.centre) / 2)  # an odd count with no split: the bigger half
        both = (c.dirs[1][:, 0] > 0) & (c.dirs[-1][:, 0] > 0)
        cap = np.where(both, n, np.where(c.lanes > 0, np.maximum(whole, 1), np.inf))
    known = c.piece >= THROUGH_M  # an untagged one (inf) keeps the chain's count
    if not known.any():
        return np.full(len(cap), np.inf)
    nearest = ndimage.distance_transform_edt(~known, return_distances=False, return_indices=True)[0]
    return cap[nearest]


def through_count(c: Chain, side: int, n: np.ndarray) -> np.ndarray:
    """The through lanes direction side is painted with at each sample: the count the aerial gave where street_measured
    has one, else n, no more than the way's own tags give."""
    measured = street_measured.lanes_at(c.name, c.xy)
    return np.where(np.isnan(measured), np.minimum(n, own_lanes(c, side)), measured)


def partner_gap(c: Chain, others: list[Chain]) -> np.ndarray:
    """For a one-way chain, the distance to its other carriageway on its left at each sample; NaN where there is none.
    It is twice the way out to the middle between the two: the point straight out on the left as far from the other
    carriageway's line as from this one (middle())."""
    mates = [o for o in others if o is not c and o.one_way and o.name == c.name and o.kind == c.kind and not o.slip]
    gap = np.full(len(c.xy), np.nan)
    if not mates:
        return gap
    xy, ahead = np.vstack([o.xy for o in mates]), np.vstack([o.ahead for o in mates])
    d, k = cKDTree(xy).query(c.xy, distance_upper_bound=PAIR_M)
    ok = np.isfinite(d)
    k = np.where(ok, k, 0)
    lateral = -np.einsum("ij,ij->i", xy[k] - c.xy, c.right)  # positive on the left
    ok &= (np.einsum("ij,ij->i", ahead[k], c.ahead) < -0.7) & (lateral > 0.0)
    other = unary_union([o.line for o in mates])
    gap[ok] = lateral[ok]
    if ok.any():
        # where the road splits round an island the other carriageway's samples end before this one's: the gap
        # runs on from the nearest sample that has one, so the two yellow lines close into the double yellow
        # near the split the two meet at its node: the gap there is the distance to the other carriageway's line
        dist = ndimage.distance_transform_edt(~ok)
        fill = ~ok & (dist <= SPLIT_FILL_M / SAMPLE_M)
        if fill.any():
            gap[fill] = shapely.distance(shapely.points(c.xy[fill]), other)
    has = np.isfinite(gap)
    if HALFWAY and has.any():
        out = middle(c.xy[has], -c.right[has], other)
        gap[has] = np.where(np.isfinite(out), 2 * out, gap[has])
    return gap


def middle(xy: np.ndarray, left: np.ndarray, other: shapely.Geometry) -> np.ndarray:
    """How far out along left (unit, n x 2) from each point the middle lies: as far from other as from the point's own
    line; NaN where it never does. Measured to the other line's nearest sample, or straight to it, the middle stood off
    where the carriageways part at a split, each half's yellow on its own side, and the two lines parted in a lens 1.5 m
    wide (Macdonald Avenue at Richmond)."""
    lo, hi = np.zeros(len(xy)), np.full(len(xy), 2 * PAIR_M)
    beyond = lambda y: shapely.distance(shapely.points(xy + left * y[:, None]), other) < y  # past the middle
    found = beyond(hi)
    for _ in range(MIDDLE_STEPS):
        mid = (lo + hi) / 2
        past = beyond(mid)
        hi, lo = np.where(past, mid, hi), np.where(past, lo, mid)
    return np.where(found, (lo + hi) / 2, np.nan)


def side_lanes(c: Chain, side: int) -> float:
    """A two-way road's lanes one way, as mapped (lanes:forward or lanes:backward) on its long pieces; 0 when not.
    Its short pieces count only on a road made of nothing else: at a junction they carry its turn lanes (Masonic
    Avenue at Marin, lanes:backward 2 for its right-turn lane), which once gave the whole road a lane more one way."""
    n = c.dirs[side][:, 0]
    long = c.piece >= THROUGH_M
    pick = (n > 0) & (long if long.any() else True)
    return float(np.median(n[pick])) if pick.any() else 0.0


def ramp(raw: np.ndarray, order: np.ndarray) -> np.ndarray:
    """raw eased in over POCKET_TAPER_M in the order of travel, and ended at once. The ease is a smoothstep, so the
    lines that move aside for a pocket bend into it and out of it: eased at a steady rate, the edge line kinked at both
    ends of the taper (Martin Luther King Jr Way at 52nd Street)."""
    out, prev = np.zeros(len(raw)), 0.0
    for i in order:
        prev = min(raw[i], prev + SAMPLE_M / POCKET_TAPER_M) if raw[i] > prev else raw[i]
        out[i] = prev
    whole = np.floor(out + 1e-9)
    part = out - whole
    return whole + part * part * (3 - 2 * part)


def pockets(c: Chain, side: int, through: np.ndarray, fits: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Turn pockets beside the through lanes, left and right, where a piece is mapped with more lanes than the road's
    through lanes and turn:lanes names left-only or right-only ones, as far as the room holds them."""
    lanes, left, right = c.dirs[side].T
    spare = np.clip(np.minimum(lanes, fits) - through, 0, None)
    # a long piece's turn:lanes are the lanes at its far end: the bay opens BAY_M before it, where it ran the piece's
    # whole length once its through lanes kept to the piece's own count (7th Street at 10241,7956, 677 m)
    to_end = c.piece - c.along if side == 1 else c.along
    spare = np.where((c.piece < THROUGH_M) | (to_end <= BAY_M), spare, 0)
    left = np.minimum(left, spare)
    right = np.minimum(right, spare - left)
    order = np.arange(len(lanes)) if side == 1 else np.arange(len(lanes))[::-1]
    return ramp(left, order), ramp(right, order)


def two_way_counts(c: Chain, total: np.ndarray, turn: np.ndarray, fits: np.ndarray) -> dict[int, np.ndarray]:
    """Each direction's through lanes on a two-way road: its own mapped count, else half the road's; the side with more
    gives lanes up until both fit the room."""
    counts = {}
    for side in (1, -1):
        mapped = side_lanes(c, side)
        counts[side] = np.full(len(c.xy), mapped) if mapped else np.maximum(np.floor((total - turn) / 2), 1)
        counts[side] = through_count(c, side, counts[side])
    for _ in range(8):
        over = (counts[1] + counts[-1] > fits) & ((counts[1] > 1) | (counts[-1] > 1))
        if not over.any():
            break
        bigger = np.where(counts[1] >= counts[-1], 1, -1)
        for side in (1, -1):
            counts[side] = np.where(over & (bigger == side) & (counts[side] > 1), counts[side] - 1, counts[side])
    return counts


def held_count(n: np.ndarray) -> np.ndarray:
    """The lane count the lines are placed for: the most lanes within a bay's taper either way, eased. Where a turn bay
    opens the through lanes and the edge line hold their places and the bay opens beside the yellow, where the lanes
    counted as they stood shifted every line sideways (Telegraph Avenue at 25th Street)."""
    # off for now: held, it doubled the joint faults line-wide (238 against 139). As it stood, lines sit as before
    return np.asarray(n, float)
    # return smooth(ndimage.maximum_filter1d(np.asarray(n, float), max(int(2 * POCKET_TAPER_M / SAMPLE_M), 1), mode="nearest"))


def smooth(v: np.ndarray) -> np.ndarray:
    """v eased over TAPER_M: a raised cosine (Hann) window TAPER_M long, so a change bends in and out where a running mean
    kinked at both ends of it, and is over in the same TAPER_M."""
    n = max(int(TAPER_M / SAMPLE_M), 1)
    window = np.hanning(n + 2)[1:-1]
    return ndimage.convolve1d(np.asarray(v, float), window / window.sum(), mode="nearest")


def reach(c: Chain, asphalt: shapely.Geometry | None) -> None:
    """How far the asphalt as the tile draws it reaches left and right of each sample (NaN where the sample is off it,
    or with no drawing): its kerbs, a median island's among them, bound the lanes."""
    c.reach = np.full((len(c.xy), 2), np.nan)
    if asphalt is None:
        return
    steps = np.arange(0.25, REACH_M, 0.25)
    on = shapely.contains_xy(asphalt, *c.xy.T)
    for j, side in enumerate((-1, 1)):
        pts = c.xy[:, None, :] + side * c.right[:, None, :] * steps[None, :, None]
        inside = shapely.contains_xy(asphalt, pts[..., 0].ravel(), pts[..., 1].ravel()).reshape(len(c.xy), len(steps))
        first_out = np.where((~inside).any(1), np.argmax(~inside, 1), len(steps) - 1)
        c.reach[:, j] = np.where(on, steps[first_out], np.nan)


def beside(chains: list[Chain]) -> None:
    """Each painted chain's .beside (n, 2): left and right, half the way to another road running alongside on the same
    asphalt, as the terminal roads at the airport do, so the two roads' lanes meet between them rather than overlap.
    A carriageway's other half is partner_gap's; where a road meets this one (a slip road's merge), its last
    MERGE_M count for nothing."""
    painted = [c for c in chains if c.kind in MAJOR and c.line.length >= SHORT_M and not within_other(c, chains)]
    for c in chains:
        c.beside = np.full((len(c.xy), 2), np.nan)
    for c in painted:
        for o in painted:
            # a slip road gives way: the road keeps its lanes over it, and the slip's lines start at the gore
            if o is c or (o.slip and not c.slip) or (o.one_way and c.one_way and o.name == c.name) or o.line.distance(c.line) > 2 * REACH_M:
                continue
            along = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(o.xy, axis=0).T))])
            free = np.ones(len(o.xy), bool)
            for end, at in ((0, 0.0), (-1, along[-1])):
                if c.line.distance(shapely.Point(o.xy[end])) < JOIN_M + 1.0:
                    free &= np.abs(along - at) > MERGE_M
            if free.sum() < 2:
                continue
            d, k = cKDTree(o.xy[free]).query(c.xy, distance_upper_bound=2 * REACH_M)
            ok = np.isfinite(d)
            k = np.where(ok, k, 0)
            v = o.xy[free][k] - c.xy
            lat, ahead = np.einsum('ij,ij->i', v, c.right), np.einsum('ij,ij->i', v, c.ahead)
            ok &= (np.abs(np.einsum('ij,ij->i', o.ahead[free][k], c.ahead)) > np.cos(np.radians(sm.CROSSING_DEG))) & (np.abs(ahead) < np.abs(lat))
            for j, sign in ((0, -1), (1, 1)):
                here = ok & (sign * lat > 0)
                c.beside[here, j] = np.fmin(c.beside[here, j], sign * lat[here] / 2)


def rooms(c: Chain) -> tuple[np.ndarray, np.ndarray]:
    """The room for lanes left and right of the chain: half the class's asphalt, less where the drawn kerb is nearer
    or another road runs alongside on the same asphalt."""
    room = c.half - sm.EDGE_IN_M
    drawn = np.fmin(getattr(c, "reach", np.full((len(c.xy), 2), np.nan)), getattr(c, "beside", np.full((len(c.xy), 2), np.nan))) - sm.EDGE_IN_M
    return np.fmin(room, held(drawn[:, 0])), np.fmin(room, held(drawn[:, 1]))


def lane_width(room: np.ndarray, n: np.ndarray) -> np.ndarray:
    """Lanes fill the room up to LANE_M; with more room than that and a parking strip, they widen to LANE_WIDE_M so the
    strip left at the kerb stays a parking strip and never reads as a lane without lines."""
    spare = room - n * LANE_M
    return np.where(spare > KERB_STRIP_M, np.minimum(LANE_WIDE_M, (room - KERB_STRIP_M) / n), np.minimum(LANE_M, room / n))


def layout(c: Chain, others: list[Chain]) -> list[dict]:
    """The chain's directions: side 1 (right of the chain, as it runs) or -1 (left, travelling against it); yellow,
    the distance of the yellow line's middle from the chain; the lanes (smoothed, so fractional in tapers) and their
    width; turn, where a two-way road has a centre turn lane."""
    left, right = rooms(c)
    if c.one_way:
        gap = partner_gap(c, others)
        n = through_lanes(c, left + right if (~np.isnan(gap)).any() else np.full(len(c.xy), np.nan), 2.0)
        n = through_count(c, 1, n)
        half = np.nan_to_num(gap) / 2 - YELLOW_HALF_M
        # no median between the two carriageways, the asphalt running on past halfway: the yellow stands halfway, so
        # the two halves' lines meet in one double yellow, where each stopped at its class's width and the two parted
        # across the lanes (Broadway at 14740,8050)
        open_road = ~np.isnan(gap) & (held(c.reach[:, 0]) - sm.EDGE_IN_M > half + 1.0)
        left = np.where(np.isnan(gap), left, np.where(open_road, half, np.fmin(left, half)))
        total = np.maximum(left + right, LANE_MIN_M)
        # held: where the road leaves the tile the asphalt's drawing ends at a slant, and one sample 3 m wide there took
        # 45 m of 7th Street's lane line at the seam of two tiles
        fits = np.floor(held(total) / LANE_MIN_M + 1e-6)
        n = np.maximum(np.minimum(n, fits), 1)
        pl, pr = pockets(c, 1, n, fits)
        through = smooth(n)
        n = through + pl + pr
        hold = held_count(n)
        width = lane_width(smooth(total), hold)
        # the lanes' span eased, so the edge line bends where they widen to the kerb: lane_width caps them at the room, and the
        # span stopped there a third of the way into a pocket's taper, a kink in the edge line
        width = smooth(hold * width) / np.maximum(hold, 1e-9)
        span = n * width
        # a carriageway of a divided road: the lanes from its left kerb, or from halfway to the other where the asphalt
        # runs on, and what is left over at the right kerb; a lone one-way street: the lanes about its middle
        yellow = np.where(np.isnan(gap), np.minimum(np.maximum(span / 2, span - right), left), left)
        # smoothed, but never past halfway to the other carriageway, where the two meet at a split
        # with no median the gap itself is the line: smoothed, the yellow fell short of halfway where the two meet and
        # each half's line stood apart from the other's
        # into a median the line eases over to its kerb, where it jumped there in one step
        mix = smooth(open_road)
        yellow = np.where(np.isnan(gap), smooth(yellow), mix * half + (1 - mix) * np.fmin(smooth(yellow), half))
        # one cross-section along the road: the gap and the kerbs come from each way's own line and jumped where two
        # ways met, moving the yellow, and every lane line placed from it, 0.3 to 2 m at the joint
        yellow = smooth(np.where(np.isnan(held(yellow)), yellow, held(yellow)))
        # and still never past halfway, where the asphalt runs on exactly halfway: smoothed over TAPER_M, the line lagged
        # the gap closing over 12 m at a split and the two halves' yellows parted in a lens 1.6 m wide, which the taper
        # from the two-way road's yellow then dragged out past the carriageway (Macdonald Avenue at
        # Richmond). The halfway line is held (a running median), which drops the gap's jumps at joints but not its ramp
        if HALFWAY:
            mid = np.maximum(held(half), 0.0)
            yellow = np.where(np.isnan(gap), yellow, mix * mid + (1 - mix) * np.fmin(yellow, mid))
        return [{"side": 1, "yellow": yellow, "n": n, "hold": hold, "through": through, "left": pl, "width": width, "turn": np.zeros(len(n), bool),
                 "left_line": c.kind in sm.EDGE_ON or bool((~np.isnan(gap)).any())}]
    total = through_lanes(c, np.full(len(c.xy), np.nan), 2.0)
    turn = c.centre  # a two-way left-turn lane only where it is mapped: OpenStreetMap's lanes=3 is as often 2 and 1
    middle = np.where(turn, LANE_M / 2, YELLOW_HALF_M)
    room = np.maximum(left + right - 2 * middle, 2 * LANE_MIN_M)
    fits = np.floor(room / LANE_MIN_M + 1e-6)
    counts = two_way_counts(c, total, turn, fits)
    dirs = {}
    for side in (1, -1):
        pl, pr = pockets(c, side, counts[side], fits - counts[-side])
        dirs[side] = (smooth(counts[side]), pl, pr)
    n_all = {side: t + pl + pr for side, (t, pl, pr) in dirs.items()}
    hold = {side: held_count(n_all[side]) for side in (1, -1)}
    width = np.maximum(lane_width(smooth(room), hold[1] + hold[-1]), LANE_MIN_M)
    width = smooth((hold[1] + hold[-1]) * width) / np.maximum(hold[1] + hold[-1], 1e-9)  # eased, as for a carriageway
    # the lanes stand centred on the road; with more lanes one way, the yellow line stands off its middle. Counted
    # with a bay where one opens, so neither the yellow nor the through lanes move as it does
    shift = (hold[-1] - hold[1]) * width / 2
    return [{"side": side, "yellow": smooth(middle) + side * shift, "n": n_all[side], "hold": hold[side], "through": dirs[side][0],
             "left": dirs[side][1], "width": width, "turn": turn, "left_line": True} for side in (1, -1)]


def junctions(c: Chain, ways: list[dict], walks: list) -> tuple[shapely.Geometry | None, list[shapely.Geometry], list[shapely.Geometry], list]:
    """Where the chain's lines stop: the asphalt of other streets crossing it at CROSSING_DEG or more, and mapped
    crossings; the junction boxes of those that are major roads too; the boxes where it meets a major way of its own
    name; and the mapped crossings over the chain."""
    own = {w["id"] for w in c.ways}
    boxes, major, selfs, named = [], [], [], {}
    area = c.line.buffer(float(c.half.max()) + 2)
    for w in ways:
        if w["id"] in own or (w["name"] == c.name and w["kind"] == c.kind) or not w["area"].intersects(area):
            continue
        near = shapely.ops.nearest_points(c.line, w["axis"])
        k = int(np.clip(round(c.line.project(near[0]) / SAMPLE_M), 0, len(c.xy) - 1))
        cos = abs(float(c.ahead[k] @ sm.heading(w["axis"], near[1])))
        if (c.slip and not w["slip"]) or cos < np.cos(np.radians(sm.CROSSING_DEG)):
            boxes.append(w["area"])
            if w["one_way"]:  # a carriageway: its pair is the other one-way way of its name, heading the other way
                named.setdefault(w["name"], []).append((w["area"].intersection(area), sm.heading(w["axis"], near[1])))
            # the junction box: where the two roads' asphalt overlaps. With a way of the road's own name, whatever its
            # class, the box only stops the lines: where a road splits into its one-way pair the map's class can change,
            # and the road met itself there with stop bars and a crosswalk across both halves (Sagamore Street by San
            # Jose Avenue); without the box its edge line ran on across the split (Mission Street by Templeton)
            if w["kind"] in MAJOR and c.kind in MAJOR and not c.slip and not w["slip"]:
                (selfs if w["name"] == c.name else major).append(w["area"].intersection(area))
    # a divided road crossing this one: the opening in its median is junction too, or this road's lines ran on across
    # it and parted there (52nd Street under the track at Martin Luther King Jr Way)
    # (two crossings of one name that are not such a pair, a street meeting this one twice, stay apart: San Pablo
    # Avenue at Madison Street)
    for parts in named.values():
        for i, (g, u) in enumerate(parts):
            for h, v in parts[i + 1:]:
                if float(u @ v) < -0.7 and g.distance(h) <= PAIR_M and not g.is_empty and not h.is_empty:
                    boxes.append(unary_union([g, h]).convex_hull)
    # where a carriageway of a one-way pair ends at a node another street also ends at, crossing it: each street's box
    # stops flat at the node, so neither covered the other's end and the carriageway's yellow ran on to the node where
    # the pair rejoins (Fairmount Avenue at Richmond Street). The node takes a box of the other street's half
    # width. A two-way road's centre line runs on past a side street's end, along the far side of the T
    for k in ((0, len(c.xy) - 1) if c.one_way else ()):
        end = shapely.Point(c.xy[k])
        for w in ways:
            if w["id"] in own or w["name"] == c.name or min(shapely.Point(w["axis"].coords[i]).distance(end) for i in (0, -1)) > NODE_M:
                continue
            if abs(float(c.ahead[k] @ sm.heading(w["axis"], end))) < np.cos(np.radians(sm.CROSSING_DEG)):
                boxes.append(end.buffer(w["width"] / 2))
    crossings = [p for p, _ in walks if p.intersects(area)]
    stops = [p.buffer(sm.WALK_M / 2 + sm.STOP_SHORT_M) for p in crossings]
    cut = unary_union(boxes + stops) if boxes or stops else None
    return cut, major, selfs, crossings


def frame(c: Chain, d: dict) -> tuple[np.ndarray, int]:
    """Direction d's yellow line, in metres right of the chain, and which way its lanes lie from it (1: right)."""
    if c.one_way:
        return -d["yellow"], 1
    return d["side"] * d["yellow"], d["side"]


def bounds(c: Chain, d: dict, k: int) -> tuple[float, float]:
    """Offsets right of the chain of direction d's yellow line and edge line at sample k."""
    y, s = frame(c, d)
    return float(y[k]), float(y[k] + s * (sm.LINE_M / 2 + d["hold"][k] * d["width"][k]))


def entries(c: Chain, d: dict, box: shapely.Geometry) -> list[int]:
    """Samples where direction d's lanes enter the junction box, in its direction of travel."""
    y, s = frame(c, d)
    pts = c.xy + c.right * (y + s * (sm.LINE_M / 2 + d["hold"] * d["width"] / 2))[:, None]
    inside = shapely.contains_xy(box, *pts.T)
    order = np.arange(len(pts)) if d["side"] == 1 else np.arange(len(pts))[::-1]
    return [int(order[i]) for i in range(1, len(order)) if inside[order[i]] and not inside[order[i - 1]]]


def leaves(c: Chain, box: shapely.Geometry) -> list[int]:
    """Samples where a one-way chain leaves the junction box, in its direction of travel."""
    inside = shapely.contains_xy(box, *c.xy.T)
    return [i for i in range(1, len(inside)) if inside[i - 1] and not inside[i]][:1]


def walk_across(c: Chain, j: int, asphalt: shapely.Geometry | None, ref: int | None = None,
                right: np.ndarray | None = None) -> list:
    """A crosswalk line across the chain at sample j (along right, else square to the chain there), kerb to kerb of the
    drawn asphalt: cut to the class's width it stopped in the road where the street is wider."""
    if asphalt is None:
        line = across(c, j, -float(c.half[j]), float(c.half[j]), right)
    else:
        # out to the kerb as the road runs either side of the junction, never on across the open junction
        # the kerbs as they run at ref, back along the road from the junction: at the crosswalk itself the asphalt
        # already opens into the kerb return, and the line ran on round the corner across the next arm's crosswalk
        at = j if ref is None else int(np.clip(ref, 0, len(c.xy) - 1))
        far = [float(np.nan_to_num(held(c.reach[:, i])[at], nan=c.half[j])) for i in (0, 1)]
        cut = sm.pieces(across(c, j, -far[0], far[1], right).intersection(asphalt))
        here = shapely.Point(c.xy[j])
        line = min(cut, key=here.distance) if cut else None
        if line is None or line.distance(here) > 1.0:
            return []
    return [(q, sm.WALK_LINE_M, False, "walk") for q in sm.pieces(line)]


def crosswalk(c: Chain, js: list[int], asphalt: shapely.Geometry | None, ref: int, zebras: list, near: float = 0.0) -> list:
    """A crosswalk's two lines across the chain at samples js, unless one is drawn there already: a road mapped as two
    one-way ways with no median between drew one from each, side by side (Broadway at 7th and 8th Streets). A
    far arm's crosswalk also gives way to one parallel to it within near, a road's own within WALK_TWIN_M."""
    # both lines square to the road at the first: where the road bends at its end they fanned or met in a V
    # (Fairmount Avenue by El Cerrito Plaza), and real crosswalk lines are parallel
    each = [walk_across(c, j, asphalt, ref, c.right[js[0]]) for j in js]
    if not all(each):
        return []   # one line alone is no crosswalk (San Pablo Avenue at Moeser Lane)
    got = [g for e in each for g in e]
    heads = [np.subtract(*np.asarray(g[0].coords)[[-1, 0]]) for g in got]
    heads = [h / np.linalg.norm(h) for h in heads if np.linalg.norm(h) > 0]
    if any(abs(float(a @ b)) < WALK_SKEW_COS for a in heads for b in heads):
        return []   # cut so by the kerbs that they no longer run side by side
    band = shapely.convex_hull(shapely.union_all([g[0] for g in got])).buffer(0.2)
    u = c.right[js[0]]
    for z, v in zebras:
        if z.intersection(band).area > WALK_SAME * band.area or (near and abs(float(u @ v)) > 0.9 and z.distance(band) < near):
            return []
    zebras.append((band, u))
    return got


def across(c: Chain, k: int, a: float, b: float, right: np.ndarray | None = None) -> LineString:
    r = c.right[k] if right is None else right
    return LineString([c.xy[k] + r * a, c.xy[k] + r * b])


def edge_lined(c: Chain, s: float, edge: np.ndarray) -> np.ndarray:
    """Where an edge line at offset edge (right of the chain) is drawn: where the asphalt beyond it to the kerb is
    narrower than KERB_LINE_GAP_M, or the aerial shows a line along the strip. A wider strip, room the lanes leave at
    the kerb, is parking, plain asphalt."""
    left, right = rooms(c)
    gap = right - edge if s > 0 else edge + left
    keep = (gap < KERB_LINE_GAP_M) | street_measured.kerb_lined(c.name, c.xy)
    # one choice for each way, so the line neither comes and goes along a block where the strip is near
    # KERB_LINE_GAP_M (Junipero Serra Boulevard at -3133,-3848) nor changes but at a joint, mostly a junction
    way = np.concatenate([[0], np.cumsum(np.diff(c.along) < 0)])
    share = ndimage.mean(keep.astype(float), way, np.arange(way.max() + 1))
    return np.asarray(share)[way] >= 0.5


def lines(line, data: dict, walks: list, asphalt: shapely.Geometry | None = None,
          tile: shapely.Geometry | None = None) -> list[tuple[LineString, float, bool, str]]:
    """(line, width, yellow, what) of every road's centre, lane and edge lines, stop lines and the crosswalks of its
    junctions; what is one of 'yellow', 'lane', 'edge', 'stop', 'walk'."""
    ways = ways_of(line, data)
    chains = chains_of(ways)
    out = []
    if asphalt is not None:
        shapely.prepare(asphalt)
    for c in chains:
        reach(c, asphalt)
    beside(chains)
    painted = [c for c in chains if c.kind in MAJOR and c.line.length >= SHORT_M and not within_other(c, chains)]
    plans = aligned({id(c): layout(c, chains) for c in painted}, painted)
    owners: list[Chain] = []
    guides, bands, zebras, far_arms = [], [], [], []
    spans = {id(c): span(c, plans[id(c)]) for c in painted if not c.slip}
    for c in painted:
        owners += [None] * (len(out) - len(owners))
        cut, majors, selfs, crossings = junctions(c, ways, walks)
        dirs = plans[id(c)]
        if c.slip:  # a slip road's lines start where it leaves the road's lanes, at the gore
            over = [g for o in painted if (g := spans.get(id(o))) is not None and g.intersects(c.line)]
            if over:
                cut = unary_union(([cut] if cut is not None else []) + over)
        approach = []
        crossing_zones = [p.buffer(sm.WALK_M / 2 + sm.STOP_SHORT_M) for p in crossings]
        region = unary_union(majors + [z for z in crossing_zones if majors and z.distance(unary_union(majors)) < 15.0]) if majors else None
        boxes = list(shapely.get_parts(region)) if region is not None else []
        inside_any = shapely.contains_xy(region, *c.xy.T) if region is not None else np.zeros(len(c.xy), bool)
        for d in dirs:
            s, back = frame(c, d)[1], (-1 if d["side"] == 1 else 1)  # back: samples back against the travel
            for box in boxes:
                for k in entries(c, d, box)[:1]:
                    before = np.arange(k + back, k + back * int(APPROACH_M / SAMPLE_M), back)
                    if before.min() < 0 or before.max() >= len(c.xy) or inside_any[before].any():
                        continue
                    mapped = any(z.intersects(box) for z in crossing_zones)
                    walk = 0 if mapped else int(round((sm.WALK_M + 1.0) / SAMPLE_M))
                    stop = int(np.clip(k + back * (walk + int(round(STOP_BACK_M / SAMPLE_M))), 0, len(c.xy) - 1))
                    out.append((across(c, stop, *bounds(c, d, stop)), STOP_M, False, "stop"))
                    lo, hi = sorted((stop, k))
                    a, b = sorted(bounds(c, d, stop))
                    approach.append(shapely.Polygon(np.vstack([c.xy[lo:hi + 1] + c.right[lo:hi + 1] * (a - 0.5),
                                                               (c.xy[lo:hi + 1] + c.right[lo:hi + 1] * (b + 0.5))[::-1]])).buffer(0.05))
                    if not mapped:
                        js = [int(np.clip(k + back * m, 0, len(c.xy) - 1)) for m in (1, 1 + int(round(WALK_LINE_GAP_M / SAMPLE_M)))]
                        out += crosswalk(c, js, asphalt, k + back * int(WALK_REF_M / SAMPLE_M), zebras, WALK_TWIN_M)
            for box in boxes if c.one_way else []:  # a carriageway's far arm: its partner crosses only its own half
                fwd = -back
                for k in leaves(c, box):
                    after = np.arange(k, k + fwd * int(APPROACH_M / SAMPLE_M), fwd)
                    if after.min() < 0 or after.max() >= len(c.xy) or inside_any[after[2:]].any() \
                            or any(z.intersects(box) for z in crossing_zones):
                        continue
                    js = [int(k + fwd * m) for m in (1, 1 + int(round(WALK_LINE_GAP_M / SAMPLE_M)))]
                    far_arms.append((c, js, k + fwd * int(WALK_REF_M / SAMPLE_M), selfs))
                    lo, hi = sorted((k, int(k + fwd * int(round((sm.WALK_M + 1.0) / SAMPLE_M)))))
                    a, b = sorted(bounds(c, d, lo))
                    approach.append(shapely.Polygon(np.vstack([c.xy[lo:hi + 1] + c.right[lo:hi + 1] * (a - 0.5),
                                                               (c.xy[lo:hi + 1] + c.right[lo:hi + 1] * (b + 0.5))[::-1]])).buffer(0.05))
        # the whole junction, the gap between a divided road's halves with it: one hull over boxes this close together
        joined = boxes + [g for g in selfs if not g.is_empty]
        hulls = [g.convex_hull.buffer(-JUNCTION_JOIN_M) for g in shapely.get_parts(unary_union([b.buffer(JUNCTION_JOIN_M) for b in joined]))] if joined else []
        zone = unary_union(([cut] if cut is not None else []) + approach + hulls) if (cut is not None or approach or hulls) else None
        bands += approach
        for d in dirs:
            y, s = frame(c, d)
            every = np.ones(len(c.xy), bool)
            if c.one_way and d["left_line"]:
                guides += c.offset(y, ~np.isnan(partner_gap(c, painted)))
            if d["left_line"]:
                add(out, c.offset(y, every), zone, True, False, "yellow")
            if d["turn"].any():
                add(out, c.offset(y - s * 0.25, d["turn"]), zone, True, True, "yellow")
            first = y + s * sm.LINE_M / 2
            # every lane line at its own place, a whole number of lanes from the yellow: a bay opens beside the yellow
            # and its line turns solid, and no through line moves. The bay taper tried here (its line leaving the yellow,
            # the through lanes shifting beside it) moved every through line a lane sideways over 30 m, the biggest
            # group of new across and joint faults
            left, through = np.floor(d["left"] + 1e-3), np.floor(d["through"] + 1e-3)
            for k in range(1, int(np.ceil(d["n"].max() - 1e-3))):
                keep = d["n"] >= k + 1 - 1e-3
                pocket = (k <= left) | (k >= left + through)  # beside a turn pocket: solid (California MUTCD 3B.04)
                add(out, c.offset(first + s * k * d["width"], keep & pocket), zone, False, False, "lane")
                add(out, c.offset(first + s * k * d["width"], keep & ~pocket), zone, False, True, "lane")
            if c.kind in sm.EDGE_ON:
                edge = first + s * d["n"] * d["width"]
                add(out, c.offset(edge, edge_lined(c, s, edge)), zone, False, False, "edge")
        owners += [c] * (len(out) - len(owners))
    # the far arms' crosswalks last, once every road's own are drawn: where a road is mapped as two one-way ways, one
    # way's far arm is the other's own approach, and its crosswalk stood a metre or two off the other's and on its
    # stop bar (Moeser Lane at Richmond Street)
    # nor over the road's own other half where it splits into its one-way pair (Sagamore Street at Plymouth Avenue:
    # one crosswalk ran over both halves, where the aerial has none)
    for c, js, ref, selfs in far_arms:
        got = crosswalk(c, js, asphalt, ref, zebras, WALK_NEAR_M)
        if got and any(g[0].intersects(h) for g in got for h in selfs):
            zebras.pop()
            continue
        out += got
        owners += [c] * (len(out) - len(owners))
    return kerbs(finish(out, owners, asphalt), guides, bands, asphalt, tile)


def alongside(rim: shapely.Geometry, guides: list, trim: bool = True) -> list[LineString]:
    """The parts of a median's kerb that run along its road, at no more than NOSE_DEG to the lanes' line: its yellow
    line ends where the nose begins to turn, as on real medians, and does not loop round it."""
    out = []
    tree = shapely.STRtree(guides)
    for q in sm.pieces(rim):
        xy = shapely.get_coordinates(shapely.segmentize(q, SAMPLE_M))
        if len(xy) < 2:
            continue
        mid, seg = (xy[1:] + xy[:-1]) / 2, np.diff(xy, axis=0)
        near = tree.nearest(shapely.points(mid))
        ok = np.array([abs(float(s @ sm.heading(guides[g], shapely.Point(m)))) >= np.cos(np.radians(NOSE_DEG)) * np.hypot(*s)
                       for s, m, g in zip(seg, mid, near)])
        for a, b in zip(*(lambda e: (e[::2], e[1::2]))(np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0])))):
            if trim:  # against the lanes' own smooth line; trim=False against lines that may wobble (median_edges)
                a, b = off_the_nose(xy, a, b, guides, tree)
            run = LineString(xy[a:b + 1]) if b > a else None
            if run is not None and run.length >= MIN_SOLID_M and (not trim or along_its_road(run, guides, tree)):
                out.append(run)
    return out


def along_its_road(run: LineString, guides: list, tree) -> bool:
    """Whether a median's kerb run, end to end, keeps within NOSE_DEG of its lanes' line: the short runs round a pointed
    nose's tip passed segment by segment and curled the yellow line there (12905 7238 in West Oakland)."""
    chord = np.subtract(run.coords[-1], run.coords[0])
    mid = run.interpolate(0.5, normalized=True)
    return abs(float(chord @ sm.heading(guides[int(tree.nearest(mid))], mid))) >= np.cos(np.radians(NOSE_DEG)) * np.hypot(*chord)


NOSE_BRIDGE_M = 10.0                # a median's yellow ending at its nose is run on to a centre line starting this near past it
NOSE_BRIDGE_DEG = 35.0              # along a run at no more than this to the lanes' line
NOSE_STRAIGHT_DEG = 8.0             # and, more than this off it (the paint check's across), along the nose's kerb
NOSE_KERB_M = 1.5                   # this near it all the way
MEDIAN_BREAK_M = 2.0                # two runs of one median's own line this near are one line


def nose_bridges(median: list, yellows: list, guides: list, rim: shapely.Geometry) -> list[tuple]:
    """Straight runs that join a median's yellow line, where it ends at the nose, to the centre line the lanes draw past
    it: the kerb's line stopped where the nose turned in, and the lanes' own began where the asphalt did, so the yellow
    broke and stepped round the nose (7th Street under the West Oakland viaduct, 12150 7649). Each centre line end
    is joined once, forward of the median's end, and never across another yellow line. A join at an angle to the road
    runs along the nose's kerb (rim) all the way; one over open asphalt, at a short opening, would cross a lane.
    Each join is (run, j, tip, ahead, joined): j the median run's index, tip its end and ahead the way out of it, and joined
    (the centre line, 0 or -1 for which of its ends) or None for a break in the median's own line."""
    if not median or not guides:
        return []
    tree = shapely.STRtree(guides)
    others = [g for g in yellows if not any(g.equals(m) for m in median)]
    ends = [np.asarray(g.coords[i]) for g in others for i in (0, -1)]
    # and the next run of the median's own line, past a short break where its kerb bent (-2491,-5987)
    ends += [np.asarray(m.coords[i]) for m in median for i in (0, -1)]
    of_median = len(ends) - 2 * len(median)
    joins = []  # every allowed join, shortest first, so two ends near each other pair up and never cross (an X)
    for j, m in enumerate(median):
        xy = np.asarray(m.coords)
        for side, (tip, back) in enumerate(((xy[-1], xy[-2]), (xy[0], xy[1]))):
            ahead = (tip - back) / max(float(np.hypot(*(tip - back))), 1e-9)
            for k, q in enumerate(ends):
                d = q - tip
                gap = float(np.hypot(*d))
                if not 0.3 < gap <= (NOSE_BRIDGE_M if k < of_median else MEDIAN_BREAK_M) or float(d @ ahead) <= 0:
                    continue
                mid = shapely.Point(*(tip + d / 2))
                if abs(float(d @ sm.heading(guides[int(tree.nearest(mid))], mid))) < np.cos(np.radians(NOSE_BRIDGE_DEG)) * gap:
                    continue
                run = LineString([tip, q])
                slant = abs(float(d @ sm.heading(guides[int(tree.nearest(mid))], mid))) < np.cos(np.radians(NOSE_STRAIGHT_DEG)) * gap
                if slant and k >= of_median:  # a break in a median's own line is joined only straight on (10289,20914)
                    continue
                if slant and not rim.dwithin(shapely.points(shapely.get_coordinates(shapely.segmentize(run, 0.5))), NOSE_KERB_M).all():
                    continue
                if not any(run.crosses(o) for o in others + median):
                    joined = (others[k // 2], -(k % 2)) if k < of_median else None
                    joins.append((gap, (j, side), k, run, tip, ahead, joined))
    used_tip, used_end, out = set(), set(), []
    for gap, tip, k, run, at, ahead, joined in sorted(joins, key=lambda x: x[0]):
        if tip in used_tip or k in used_end or any(run.crosses(o[0]) or run.distance(o[0]) < 0.3 for o in out):
            continue
        used_tip.add(tip)
        used_end.add(k)
        out.append((run, tip[0], at, ahead, joined))
    return out


TAPER_PER_M = 10.0  # a centre line easing out to a median's kerb line takes this long for each metre it moves sideways
TAPER_LEAST_M, TAPER_MOST_M = 4.0, 20.0  # of the centre line, at least and at most
TAPER_SHARE = 0.45  # and no more than this share of it, so a short one between two medians can ease out at both ends
SMOOTH_M = 2.0      # a split centre line's paths smoothed over about this either side: the drawn kerb is a polygon
SMOOTH_STEP_M = 0.5


def rounded(p: LineString, sigma: float = SMOOTH_M) -> LineString:
    """The line with its corners rounded over about sigma either side and its two ends where they were: a gaussian
    over points SMOOTH_STEP_M apart, the line carried on straight past each end (mirrored through it) so the ends keep
    their heading."""
    n = int(np.ceil(p.length / SMOOTH_STEP_M))
    if n < 4:
        return p
    xy = shapely.get_coordinates(shapely.line_interpolate_point(p, np.linspace(0.0, p.length, n + 1)))
    k = sigma / (p.length / n)
    pad = min(int(4 * k) + 1, n)
    long = np.vstack([2 * xy[0] - xy[pad:0:-1], xy, 2 * xy[-1] - xy[-2:-pad - 2:-1]])
    got = ndimage.gaussian_filter1d(long, k, axis=0, mode="nearest")[pad:pad + n + 1]
    got[0], got[-1] = xy[0], xy[-1]
    return LineString(got)


def eased(tip: np.ndarray, ahead: np.ndarray, centre: LineString, end: int) -> tuple[LineString, float] | None:
    """A smooth curve from a median's kerb line at its nose (tip, heading ahead) onto the centre line it joins at
    `end`, and how much of the centre line from that end it takes: the double line parts in one taper ahead of the
    nose, where a straight join met both lines at a corner and stepped across (12150 7649). A cubic with the
    kerb line's heading at one end and the centre line's at the other."""
    c = centre if end == 0 else centre.reverse()
    q = np.asarray(c.coords[0])
    along = sm.heading(c, shapely.Point(q))
    side = abs(float(along[0] * (tip - q)[1] - along[1] * (tip - q)[0]))
    take = min(max(TAPER_PER_M * side, TAPER_LEAST_M), TAPER_MOST_M, TAPER_SHARE * centre.length)
    if take < 1.0:
        return None
    a = c.interpolate(take)
    to = np.asarray(a.coords[0])
    turn = sm.heading(c, a)
    chord = float(np.hypot(*(to - tip)))
    t = np.linspace(0.0, 1.0, max(int(np.ceil(chord / SMOOTH_STEP_M)), 2) + 1)[:, None]
    xy = ((2 * t**3 - 3 * t**2 + 1) * tip + (t**3 - 2 * t**2 + t) * ahead * chord
          + (-2 * t**3 + 3 * t**2) * to + (t**3 - t**2) * turn * chord)
    return LineString(xy), take


def split_paths(median: list, joins: list, yellows: list) -> tuple[list, list, list]:
    """Each side of a split centre line as one path: the centre line, its taper and the median's kerb line, end to end
    and smoothed, so the kerb's corners and the joins' are curves. Returns (paths, the centre lines they took, the
    paths that carry a join), the last for the paint's own record of which lines a median's nose carries on."""
    if not joins:
        return [rounded(m) for m in median], [], []
    cut: dict = {}  # centre line id -> [the line, taken from its start, from its end] by tapers
    pieces_, taken = [], []
    for run, j, tip, ahead, joined in joins:
        if joined is None:
            pieces_.append(run)
            continue
        centre, end = joined
        got = eased(tip, ahead, centre, end)
        if got is not None:
            curve = got[0]
            if any(curve.crosses(o) for o in yellows if o is not centre and o is not median[j]):
                got = None
        if got is None:
            pieces_.append(run)
            cut.setdefault(id(centre), [centre, 0.0, 0.0])
            continue
        curve, take = got
        entry = cut.setdefault(id(centre), [centre, 0.0, 0.0])
        entry[1 if end == 0 else 2] = take
        pieces_.append(curve)
    for centre, lo, hi in cut.values():
        rest = shapely.ops.substring(centre, lo, centre.length - hi) if lo or hi else centre
        taken.append(centre)
        pieces_.append(rest)
    # the tapers end where the trimmed centre lines start: snap them together so the paths join end to end
    joined = shapely.line_merge(shapely.snap(shapely.MultiLineString(list(median) + pieces_), shapely.MultiLineString(list(median) + pieces_), 0.01))
    paths = [rounded(p) for p in sm.pieces(joined)]
    joins_at = [q.interpolate(0.5, normalized=True) for q in pieces_[:len(joins)]]
    return paths, taken, [p for p in paths if any(p.dwithin(q, 0.3) for q in joins_at)]


def check_split() -> None:
    """A double yellow parting round a median whose kerb is a polygon: each side is one path, with no turn over 10
    degrees a metre, from the double line along the median's side."""
    up = LineString([(0, 1.5), (20, 1.8), (40, 1.2), (60, 1.5)])     # the median's kerb lines, with corners
    down = LineString([(0, -1.5), (25, -1.9), (60, -1.5)])
    centre = [LineString([(66, 0.1), (100, 0.1)]), LineString([(66, -0.1), (100, -0.1)])]
    joins = [(LineString([(60, 1.5), (66, 0.1)]), 0, np.array([60.0, 1.5]), np.array([1.0, 0.0]), (centre[0], 0)),
             (LineString([(60, -1.5), (66, -0.1)]), 1, np.array([60.0, -1.5]), np.array([1.0, 0.0]), (centre[1], 0))]
    paths, taken, carried = split_paths([up, down], joins, centre)
    assert len(paths) == 2 and len(taken) == 2 and len(carried) == 2, (len(paths), len(taken), len(carried))
    for p in paths:
        assert p.length > 90, p.length  # kerb line, taper and centre line end to end
        xy = shapely.get_coordinates(shapely.line_interpolate_point(p, np.arange(0, p.length, 1.0)))
        h = np.degrees(np.arctan2(*np.diff(xy, axis=0).T[::-1]))
        assert np.abs((np.diff(h) + 180) % 360 - 180).max() < 10, "no corner"
        assert p.distance(shapely.Point(100, 0)) < 0.15 and min(p.distance(shapely.Point(0, y)) for y in (1.5, -1.5)) < 0.01
    assert paths[0].distance(paths[1]) > 0.1, "the two sides never touch"


def off_the_nose(xy: np.ndarray, a: int, b: int, guides: list, tree) -> tuple[int, int]:
    """The run xy[a..b] of a median's kerb less its ends where they turn more than NOSE_TURN_DEG toward or away from the
    lanes' line: the start of the nose's round, which drew a hook on the yellow line. Measured as the change in distance
    to the lanes' line along the kerb, so a median that narrows evenly keeps its whole line."""
    pts = xy[a:b + 1]
    if len(pts) < 3:
        return a, b
    gap = np.array([guides[int(tree.nearest(shapely.Point(q)))].distance(shapely.Point(q)) for q in pts])
    step = np.maximum(np.hypot(*np.diff(pts, axis=0).T), 1e-9)
    steady = np.abs(np.diff(gap)) / step <= np.tan(np.radians(NOSE_TURN_DEG))  # per segment
    if not steady.any():
        return a, a
    first, last = int(np.argmax(steady)), len(steady) - 1 - int(np.argmax(steady[::-1]))
    return a + first, a + last + 1


def kerbs(kept: list, guides: list, bands: list, asphalt: shapely.Geometry | None, tile: shapely.Geometry | None = None) -> list:
    """Lines that follow the drawn kerb. A divided road's yellow line runs along its median's kerb and round its
    nose, in one piece, where the line offset from the lanes broke up and cut the nose; and a kerb return between two
    edge or crosswalk lines that end at its two ends is lined round the corner."""
    if asphalt is None:
        return kept
    # the kerbs: not round the small holes the drawing leaves, nor along the tile's edge, where the asphalt is only cut
    solid = shapely.union_all([shapely.Polygon(g.exterior, [h for h in g.interiors if shapely.Polygon(h).area >= HOLE_M2])
                               for g in shapely.get_parts(asphalt) if g.geom_type == "Polygon"])
    rim = solid.buffer(-sm.EDGE_IN_M).boundary.difference((tile if tile is not None else asphalt.envelope).boundary.buffer(TILE_EDGE_M))
    # no line runs on across a crosswalk: where the map's skewed ways hid a junction from a road (52nd Street at Martin
    # Luther King Jr Way), its lines ran on past the crosswalk and parted there; and a short solid bit left past
    # one is a stub at the kerb
    # two arms' crosswalks never meet: a later one stops short of one drawn at an angle to it
    walks, trimmed = [], []
    for p, w, y, what in kept:
        if what != "walk":
            trimmed.append((p, w, y, what))
            continue
        u = np.subtract(p.coords[-1], p.coords[0]) / max(p.length, 1e-9)
        other = [g for g in walks if abs(float(u @ (np.subtract(g.coords[-1], g.coords[0]) / max(g.length, 1e-9)))) < np.cos(np.radians(30))]
        for q in sm.pieces(p.difference(unary_union([g.buffer(WALK_APART_M) for g in other])) if other else p):
            if q.length >= MIN_SOLID_M:
                walks.append(q)
                trimmed.append((q, w, y, what))
    kept = trimmed
    cross = unary_union([p.buffer(WALK_BAND_M) for p in walks]) if walks else None
    out = []
    for p, w, y, what in kept:
        if cross is None or what not in ("lane", "yellow", "edge") or not p.intersects(cross):
            out.append((p, w, y, what))
            continue
        dash = p.length <= sm.DASH_M + 0.1
        out += [(q, w, y, what) for q in sm.pieces(p.difference(cross))
                if q.length >= MIN_PIECE_M and (dash or q.length >= STUB_M or not q.buffer(0.1).intersects(cross))]
    by_median = unary_union([g.buffer(MEDIAN_NEAR_M) for g in guides]) if guides else shapely.Polygon()
    if guides:
        median = alongside(rim.intersection(by_median), guides)
        if median:
            taken = unary_union(median).buffer(MEDIAN_NEAR_M)
            # the lanes' own yellow is cut where the kerb's runs, and kept on through a median's openings: as far off as the
            # kerb was taken for the median, so a carriageway's yellow easing out of a split does not run on beside the
            # kerb's and across its lane (Macdonald Avenue at 7218,22065)
            out = [(q, w, y, what) for p, w, y, what in out
                   for q in ([p] if what != "yellow" else sm.pieces(p.difference(taken))) if what != "yellow" or q.length >= MIN_SOLID_M]
            yellows = [p for p, _, y, what in out if what == "yellow" and y]
            paths, taken, carried = split_paths(median, nose_bridges(median, yellows, guides, rim), yellows)
            out = [r for r in out if not any(r[0] is c for c in taken)]
            out += [(q, sm.LINE_M, True, "nose" if any(q is c for c in carried) else "yellow") for q in paths]
    ends = [np.array(p.coords)[[0, -1]] for p, _, y, what in out if (what == "edge" and not y) or what == "walk"]
    if not ends:
        return out
    tree = cKDTree(np.vstack(ends))
    lined = unary_union([p.buffer(CORNER_END_M) for p, _, _, what in out if what in ("edge", "yellow")])
    band = unary_union(bands) if bands else shapely.Polygon()
    # a median's nose is no kerb return: its yellow lines end where it begins to turn, and it stays bare
    for q in sm.pieces(rim.difference(lined).difference(by_median)):
        tips = np.array(q.coords)[[0, -1]]
        if MIN_SOLID_M <= q.length <= CORNER_LONG_M and (tree.query(tips)[0] <= CORNER_END_M).all() \
                and not band.contains(q.interpolate(0.5, normalized=True)):
            out.append((q, sm.LINE_M, False, "edge"))
    return out


def finish(out: list, owners: list, asphalt: shapely.Geometry | None) -> list:
    """The lines kept CLIP_IN_M inside the drawn asphalt, and bare asphalt with only its edge lines PATCH_M round any
    place where two roads' lines cross or run within CONFLICT_M of each other at an angle: at the airport's terminal
    roads the map has lanes of several roads over one another, and bare asphalt looks right where crossed lines cannot."""
    if asphalt is None:
        return out
    inside = asphalt.buffer(-CLIP_IN_M)
    shapely.prepare(inside)
    kept, who = [], []
    for (p, w, y, what), c in zip(out, owners):
        for q in sm.pieces(p.intersection(inside)):
            if q.length >= MIN_PIECE_M:
                kept.append((q, w, y, what))
                who.append(c)
    lines_at = [i for i, (_, _, _, what) in enumerate(kept) if what in ("lane", "yellow", "edge")]
    patch = conflicts([kept[i][0] for i in lines_at], [who[i] for i in lines_at])
    if patch is None:
        return kept
    bare = []
    for p, w, y, what in kept:
        if what not in ("lane", "yellow", "edge"):
            bare.append((p, w, y, what))
            continue
        bare += [(q, w, y, what) for q in sm.pieces(p.difference(patch)) if q.length >= MIN_PIECE_M]
    rim = asphalt.buffer(-sm.EDGE_IN_M).boundary.intersection(patch)
    return bare + [(q, sm.LINE_M, False, "edge") for q in sm.pieces(rim) if q.length >= MIN_SOLID_M]


def conflicts(geoms: list, who: list) -> shapely.Geometry | None:
    """Where lines of differently named roads cross, or come within CONFLICT_M at more than CONFLICT_DEG; the converging
    end of a long solid line (a gore) is not one."""
    if not geoms:
        return None
    tree = shapely.STRtree(geoms)
    a, b = tree.query(geoms, predicate="dwithin", distance=CONFLICT_M)
    keep = (a < b) & np.array([who[i].name != who[j].name for i, j in zip(a, b)], bool) if len(a) else np.zeros(0, bool)
    spots = []
    cos = np.cos(np.radians(CONFLICT_DEG))
    for i, j in zip(a[keep], b[keep]):
        p, q = geoms[i], geoms[j]
        u, v = (np.subtract(g.coords[-1], g.coords[0]) for g in (p, q))
        if abs(float(u @ v)) > cos * np.linalg.norm(u) * np.linalg.norm(v):
            continue
        near = shapely.shortest_line(p, q)
        if not p.intersects(q) and any(g.length >= 2 * sm.DASH_M and min(g.project(shapely.Point(near.coords[k])), g.length - g.project(shapely.Point(near.coords[k]))) < 1.0
                                       for k, g in ((0, p), (1, q))):
            continue
        spots.append(near.centroid)
    return unary_union([pt.buffer(PATCH_M) for pt in spots]) if spots else None


def aligned(plans: dict, chains: list[Chain]) -> dict:
    """Where a two-way road splits into its two carriageways, each carriageway's yellow line and lanes start where the
    road's were and ease into their own over TAPER_M, as a shifting taper does, so nothing jumps at the split."""
    out = dict(plans)
    for c in chains:
        if not c.one_way or id(c) not in out:
            continue
        for e in (0, len(c.xy) - 1):
            for o in chains:
                if o.one_way or o.name != c.name or id(o) not in out:
                    continue
                ko = next((k for k in (0, len(o.xy) - 1) if np.hypot(*(o.xy[k] - c.xy[e])) < JOIN_M + 1.0), None)
                if ko is None:
                    continue
                arriving = ko == len(o.xy) - 1  # o's side 1 runs into the node
                side = (1 if arriving else -1) if e == 0 else (-1 if arriving else 1)
                d_o = next(d for d in out[id(o)] if d["side"] == side)
                y_o = frame(o, d_o)[0][ko]
                at = o.xy[ko] + o.right[ko] * y_o
                d = out[id(c)][0]
                # the step from this carriageway's yellow to the road's, across the road (o's right at the node). It eases
                # out as that much across the road at every sample: taken as one sideways offset of the carriageway's own,
                # it moved the line less where the carriageway bends off the road's line and more past the bend, and the
                # line ran across the lanes there (Macdonald Avenue at Richmond)
                step = float((at - (c.xy[e] - c.right[e] * float(d["yellow"][e]))) @ o.right[ko])
                share = -(c.right @ o.right[ko])  # how far across the road the line moves for each metre of its own offset
                share = np.where(share < 0, np.minimum(share, -LEAST_SHARE), np.maximum(share, LEAST_SHARE))
                along = np.abs(np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(c.xy, axis=0).T))]) - (0.0 if e == 0 else c.line.length))
                ease = np.clip(1 - along / TAPER_M, 0, 1)
                ease = ease * ease * (3 - 2 * ease)
                width = d["width"]
                if abs(float(d_o["n"][ko]) - float(d["n"][e])) < 0.5:
                    width = width + (float(d_o["width"][ko]) - float(width[e])) * ease
                if not HALFWAY:  # as before: one sideways offset of the carriageway's own
                    step, share = -float((at - c.xy[e]) @ c.right[e]) - float(d["yellow"][e]), 1.0
                out[id(c)] = [{**d, "yellow": d["yellow"] + step * ease / share, "width": width}]
    return out


def span(c: Chain, dirs: list[dict]) -> shapely.Geometry:
    """The asphalt the chain's lanes cover, yellow line to edge line."""
    parts = []
    for d in dirs:
        y, s = frame(c, d)
        a, b = c.xy + c.right * y[:, None], c.xy + c.right * (y + s * d["hold"] * d["width"])[:, None]
        parts.append(shapely.make_valid(shapely.Polygon(np.vstack([a, b[::-1]]))))
    return unary_union(parts)


def within_other(c: Chain, chains: list[Chain]) -> bool:
    """A one-way piece mapped inside a two-way road of its name, as a turn lane or a lay-by often is (San Jose Avenue
    at Daly City, 6 m off the road's line): that road's lanes cover it, and it has no lines of its own."""
    if not c.one_way:
        return False
    pts = shapely.points(c.xy)
    if any(shapely.distance(pts, o.line).max() <= o.half.max() + INSIDE_M for o in chains
           if not o.one_way and o.name == c.name and o.kind == c.kind and o.line.length > c.line.length):
        return True
    # a short one-way piece that runs mostly on a longer one of its name the same way, as where a carriageway splits off
    # and the asphalt ends (Martin Luther King Jr Way under the freeway, s 26000): the longer one's lanes cover it
    return c.line.length < SAME_WAY_M and any(
        (shapely.distance(pts, o.line) <= o.half.max() + INSIDE_M).mean() > SAME_WAY_SHARE and same_way(c, o) for o in chains
        if o is not c and o.one_way and o.name == c.name and o.kind == c.kind and o.line.length > c.line.length)


def same_way(c: Chain, o: Chain) -> bool:
    """c runs the way o does where it lies on it."""
    k = o.tree.query(c.xy)[1] if hasattr(o, "tree") else np.argmin(np.hypot(*(o.xy[None] - c.xy[:, None]).transpose(2, 0, 1)), axis=1)
    ahead_c, ahead_o = np.gradient(c.xy, axis=0), np.gradient(o.xy, axis=0)[k]
    return float(np.sum(ahead_c * ahead_o)) > 0


def phase_table(line, caches: list[dict]) -> dict[int, tuple[float, int]]:
    """For every way of a major road on the line, its place in the dashes' rhythm at its first point (as ways_of draws it),
    and whether that place grows along it (1) or against it (-1). The road's ways are joined over all the tiles' maps at
    once, so the rhythm runs on whole across every joint and tile seam."""
    ways = {}
    for data in caches:
        for w in ways_of(line, data):
            ways.setdefault(w["id"], w)
    table = {}
    for c in chains_of([w for w in ways.values() if w["kind"] in MAJOR]):
        at = 0.0
        for w in c.ways:
            length = w["axis"].length
            table[w["id"]] = (at + length, -1) if w.get("flipped") else (at, 1)
            at += length
    return table


def add(out: list, runs: list[LineString], cut, yellow: bool, dashes: bool, what: str) -> None:
    for run in runs:
        for p in sm.pieces(run.difference(cut) if cut is not None else run):
            if p.length < (MIN_PIECE_M if dashes else MIN_YELLOW_M if yellow else MIN_SOLID_M):
                continue
            if not dashes:
                out.append((p, sm.LINE_M, yellow, what))
                continue
            for a, b in sm.dash_spans(p):
                if b - a < MIN_PIECE_M:
                    continue
                out.append((shapely.ops.substring(p, a, b), sm.LINE_M, yellow, what))


CAR_LANES = 2  # each way, of a street's painted lanes, that the moving cars use


def car_lanes(line, data: dict, asphalt: shapely.Geometry | None = None, step: float = 4.0) -> list[tuple[str, np.ndarray, bool]]:
    """(kind, points step metres apart in the order cars pass them, inner) for the cars of the major roads, in the
    middles of the lanes lines() paints: up to CAR_LANES each way. On a two-way road those are the ones from the yellow
    line out (a street of four lanes had all its cars in one line each way), on a one-way road the ones about
    its middle; inner is the left one of the two.
    Turn pockets are left to the lines; slip roads to the freeway traffic."""
    ways = ways_of(line, data)
    chains = chains_of(ways)
    for c in chains:
        reach(c, asphalt)
    beside(chains)
    out = []
    driven = [c for c in chains if c.kind in MAJOR and not c.slip and len(c.xy) >= 3 and not within_other(c, chains)]
    plans = aligned({id(c): layout(c, chains) for c in driven}, driven)
    for c in driven:
        for d in plans[id(c)]:
            y, s = frame(c, d)
            whole = int(np.ceil(d["through"].max() - 1e-3))
            first = (whole - 1) // 2 if c.one_way else 0
            picks = range(first, min(first + CAR_LANES, whole))
            for k in picks:
                at = c.xy + c.right * (y + s * (sm.LINE_M / 2 + (d["hold"] - d["n"] + d["left"] + k + 0.5) * d["width"]))[:, None]
                for run in runs_of(at, d["through"] >= k + 1 - 1e-3):
                    run = run if d["side"] == 1 else run[::-1]
                    length = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(run, axis=0).T))])
                    if length[-1] < step:
                        continue
                    along = np.linspace(0, length[-1], max(int(round(length[-1] / step)), 1) + 1)
                    pts = np.column_stack([np.interp(along, length, run[:, 0]), np.interp(along, length, run[:, 1])])
                    out.append((c.kind, pts, len(picks) == 2 and k == first))
    return out


def runs_of(pts: np.ndarray, keep: np.ndarray) -> list[np.ndarray]:
    """The runs of pts where keep holds, two points or more."""
    edges = np.flatnonzero(np.diff(np.r_[False, keep, False].astype(int)))
    return [pts[a:b] for a, b in zip(edges[::2], edges[1::2]) if b - a >= 2]
