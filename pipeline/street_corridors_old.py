"""The road layout as it stood before, kept only as the second candidate street_markings.paint() weighs for each
road against street_corridors.py: a road keeps this layout where the new one has more paint faults on it.

The lines on a road, laid out once for the whole road rather than way by way.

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
from scipy.spatial import cKDTree
from shapely.geometry import LineString
from shapely.ops import unary_union

import open_air_data as oa
import street_markings as sm
from open_air_ground import STREET_W, as_it_lies, lifted
from street_corridors import held

SAMPLE_M = 1.0
REACH_M = 20.0                     # drawn kerbs are looked for this far either side
SHORT_M = 30.0                     # a chain shorter than this lies in a junction: no lines
APPROACH_M = 20.0                  # a stop line only where a direction has come this far outside the junction
PAIR_M = 40.0                      # carriageways of one road lie no farther apart than this
JOIN_M = 1.5                       # ways whose ends are this close run on into each other
THROUGH_M = 60.0                   # pieces shorter than this, at junctions, carry turn pockets in their lane count
TAPER_M = 55.0
POCKET_TAPER_M = 30.0              # a turn pocket opens over this: 8:1 for a 3.6 m lane, the low end of the 8:1 to 15:1
                                   # bay tapers in NCHRP Report 745 (nap.edu/read/22607/chapter/5)
SPLIT_FILL_M = 25.0                # a carriageway's gap to the other runs on this far past where the other ends
MIN_PIECE_M = 1.0                  # a dash cut shorter than this at a junction is left out
MIN_SOLID_M = 3.05                 # and a solid line cut shorter than a dash
TURN_LEFT, TURN_RIGHT = {"left", "sharp_left"}, {"right", "sharp_right"}
JUNCTION_JOIN_M = 6.0              # junction boxes this close are one junction (a divided road's medians are narrower)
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
        xy, lanes, piece, half, dirs, centre = [], [], [], [], {1: [], -1: []}, []
        for w in ways:
            p = w["axis"]
            at = np.linspace(0, p.length, max(int(round(p.length / SAMPLE_M)), 1) + 1)
            pts = shapely.get_coordinates(shapely.line_interpolate_point(p, at))
            if xy:
                pts = pts[1:]
            xy.append(pts)
            lanes.append(np.full(len(pts), w["lanes"]))
            piece.append(np.full(len(pts), p.length))
            half.append(np.full(len(pts), STREET_W[w["highway"]] / 2))
            for side in (1, -1):
                dirs[side].append(np.tile(w["dirs"][side], (len(pts), 1)))
            centre.append(np.full(len(pts), w["centre"]))
        self.xy, self.half = np.vstack(xy), np.concatenate(half)
        self.lanes, self.piece = np.concatenate(lanes).astype(float), np.concatenate(piece)
        self.dirs = {side: np.vstack(v).astype(float) for side, v in dirs.items()}  # (lanes, left pockets, right pockets)
        self.centre = np.concatenate(centre)
        t = np.gradient(ndimage.uniform_filter1d(self.xy, 5, axis=0, mode="nearest"), axis=0)
        t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
        self.ahead, self.right = t, np.column_stack([t[:, 1], -t[:, 0]])
        self.line = LineString(self.xy) if len(self.xy) > 1 else None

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
        out.append({"id": ident, "name": tags.get("name") or tags.get("ref") or f"#{ident}", "highway": kind,
                    "kind": kind.replace("_link", ""), "slip": kind.endswith("_link"), "one_way": one_way, "lanes": lanes,
                    "dirs": directions(tags, one_way, lanes),
                    "centre": tags.get("centre_turn_lane") == "yes" or count(tags, "lanes:both_ways") > 0 or "turn:lanes:both_ways" in tags,
                    "axis": axis, "area": axis.buffer(STREET_W[kind] / 2, cap_style="flat")})
    return out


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
                        ways[j] = {**ways[j], "axis": ways[j]["axis"].reverse(), "dirs": {1: ways[j]["dirs"][-1], -1: ways[j]["dirs"][1]}}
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


def partner_gap(c: Chain, others: list[Chain]) -> np.ndarray:
    """For a one-way chain, the distance to its other carriageway on its left at each sample; NaN where there is none."""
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
    gap[ok] = lateral[ok]
    if ok.any():
        # where the road splits round an island the other carriageway's samples end before this one's: the gap
        # runs on from the nearest sample that has one, so the two yellow lines close into the double yellow
        # near the split the two meet at its node: the gap there is the distance to the other carriageway's line
        dist = ndimage.distance_transform_edt(~ok)
        fill = ~ok & (dist <= SPLIT_FILL_M / SAMPLE_M)
        if fill.any():
            other = unary_union([o.line for o in mates])
            gap[fill] = shapely.distance(shapely.points(c.xy[fill]), other)
    return gap


def side_lanes(c: Chain, side: int) -> float:
    """A two-way road's lanes one way, as mapped (lanes:forward or lanes:backward) on its long pieces; 0 when not."""
    n = c.dirs[side][:, 0]
    for pick in ((n > 0) & (c.piece >= THROUGH_M), n > 0):
        if pick.any():
            return float(np.median(n[pick]))
    return 0.0


def ramp(raw: np.ndarray, order: np.ndarray) -> np.ndarray:
    """raw eased in over POCKET_TAPER_M in the order of travel, and ended at once."""
    out, prev = np.zeros(len(raw)), 0.0
    for i in order:
        prev = min(raw[i], prev + SAMPLE_M / POCKET_TAPER_M) if raw[i] > prev else raw[i]
        out[i] = prev
    return out


def pockets(c: Chain, side: int, through: np.ndarray, fits: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Turn pockets beside the through lanes, left and right, where a piece is mapped with more lanes than the road's
    through lanes and turn:lanes names left-only or right-only ones, as far as the room holds them."""
    lanes, left, right = c.dirs[side].T
    spare = np.clip(np.minimum(lanes, fits) - through, 0, None)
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
    for _ in range(8):
        over = (counts[1] + counts[-1] > fits) & ((counts[1] > 1) | (counts[-1] > 1))
        if not over.any():
            break
        bigger = np.where(counts[1] >= counts[-1], 1, -1)
        for side in (1, -1):
            counts[side] = np.where(over & (bigger == side) & (counts[side] > 1), counts[side] - 1, counts[side])
    return counts


def smooth(v: np.ndarray) -> np.ndarray:
    return ndimage.uniform_filter1d(np.asarray(v, float), max(int(TAPER_M / SAMPLE_M), 1), mode="nearest")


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
    return np.fmin(room, drawn[:, 0]), np.fmin(room, drawn[:, 1])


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
        left = np.where(np.isnan(gap), left, np.fmin(left, np.nan_to_num(gap) / 2 - YELLOW_HALF_M))
        total = np.maximum(left + right, LANE_MIN_M)
        fits = np.floor(held(total) / LANE_MIN_M + 1e-6)  # held: see street_corridors.layout
        n = np.maximum(np.minimum(n, fits), 1)
        pl, pr = pockets(c, 1, n, fits)
        through = smooth(n)
        n = through + pl + pr
        width = lane_width(smooth(total), n)
        span = n * width
        # a carriageway of a divided road: the lanes from its left kerb, or from halfway to the other where the asphalt
        # runs on, and what is left over at the right kerb; a lone one-way street: the lanes about its middle
        yellow = np.where(np.isnan(gap), np.minimum(np.maximum(span / 2, span - right), left), left)
        # smoothed, but never past halfway to the other carriageway, where the two meet at a split
        yellow = np.where(np.isnan(gap), smooth(yellow), np.fmin(smooth(yellow), np.nan_to_num(gap) / 2 - YELLOW_HALF_M))
        return [{"side": 1, "yellow": yellow, "n": n, "through": through, "left": pl, "width": width, "turn": np.zeros(len(n), bool),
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
    width = np.maximum(lane_width(smooth(room), n_all[1] + n_all[-1]), LANE_MIN_M)
    # the lanes stand centred on the road; with more lanes one way, the yellow line stands off its middle
    shift = (n_all[-1] - n_all[1]) * width / 2
    return [{"side": side, "yellow": smooth(middle) + side * shift, "n": n_all[side], "through": dirs[side][0],
             "left": dirs[side][1], "width": width, "turn": turn, "left_line": True} for side in (1, -1)]


def junctions(c: Chain, ways: list[dict], walks: list) -> tuple[shapely.Geometry | None, list[shapely.Geometry], list]:
    """Where the chain's lines stop: the asphalt of other streets crossing it at CROSSING_DEG or more, and mapped
    crossings; the junction boxes of those that are major roads too; and the mapped crossings over the chain."""
    own = {w["id"] for w in c.ways}
    boxes, major = [], []
    area = c.line.buffer(float(c.half.max()) + 2)
    for w in ways:
        if w["id"] in own or (w["name"] == c.name and w["kind"] == c.kind) or not w["area"].intersects(area):
            continue
        near = shapely.ops.nearest_points(c.line, w["axis"])
        k = int(np.clip(round(c.line.project(near[0]) / SAMPLE_M), 0, len(c.xy) - 1))
        cos = abs(float(c.ahead[k] @ sm.heading(w["axis"], near[1])))
        if (c.slip and not w["slip"]) or cos < np.cos(np.radians(sm.CROSSING_DEG)):
            boxes.append(w["area"])
            if w["kind"] in MAJOR and c.kind in MAJOR and not c.slip and not w["slip"]:
                major.append(w["area"].intersection(area))  # the junction box: where the two roads' asphalt overlaps
    crossings = [p for p, _ in walks if p.intersects(area)]
    stops = [p.buffer(sm.WALK_M / 2 + sm.STOP_SHORT_M) for p in crossings]
    cut = unary_union(boxes + stops) if boxes or stops else None
    return cut, major, crossings


def frame(c: Chain, d: dict) -> tuple[np.ndarray, int]:
    """Direction d's yellow line, in metres right of the chain, and which way its lanes lie from it (1: right)."""
    if c.one_way:
        return -d["yellow"], 1
    return d["side"] * d["yellow"], d["side"]


def bounds(c: Chain, d: dict, k: int) -> tuple[float, float]:
    """Offsets right of the chain of direction d's yellow line and edge line at sample k."""
    y, s = frame(c, d)
    return float(y[k]), float(y[k] + s * (sm.LINE_M / 2 + d["n"][k] * d["width"][k]))


def entries(c: Chain, d: dict, box: shapely.Geometry) -> list[int]:
    """Samples where direction d's lanes enter the junction box, in its direction of travel."""
    y, s = frame(c, d)
    pts = c.xy + c.right * (y + s * (sm.LINE_M / 2 + d["n"] * d["width"] / 2))[:, None]
    inside = shapely.contains_xy(box, *pts.T)
    order = np.arange(len(pts)) if d["side"] == 1 else np.arange(len(pts))[::-1]
    return [int(order[i]) for i in range(1, len(order)) if inside[order[i]] and not inside[order[i - 1]]]


def across(c: Chain, k: int, a: float, b: float) -> LineString:
    return LineString([c.xy[k] + c.right[k] * a, c.xy[k] + c.right[k] * b])


def lines(line, data: dict, walks: list, asphalt: shapely.Geometry | None = None) -> list[tuple[LineString, float, bool, str]]:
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
    spans = {id(c): span(c, plans[id(c)]) for c in painted if not c.slip}
    for c in painted:
        owners += [None] * (len(out) - len(owners))
        cut, majors, crossings = junctions(c, ways, walks)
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
                        for m in (1, 1 + int(round(WALK_LINE_GAP_M / SAMPLE_M))):
                            j = int(np.clip(k + back * m, 0, len(c.xy) - 1))
                            # kerb to kerb: the crosswalk is the whole road's, cut at the asphalt's edge
                            reach_j = float(2 * c.half[j])
                            walk_line = across(c, j, -reach_j, reach_j).intersection(c.line.buffer(float(c.half[j]), cap_style="flat"))
                            out += [(q, sm.WALK_LINE_M, False, "walk") for q in sm.pieces(walk_line)]
        # the whole junction, the gap between a divided road's halves with it: one hull over boxes this close together
        hulls = [g.convex_hull.buffer(-JUNCTION_JOIN_M) for g in shapely.get_parts(unary_union([b.buffer(JUNCTION_JOIN_M) for b in boxes]))] if boxes else []
        zone = unary_union(([cut] if cut is not None else []) + approach + hulls) if (cut is not None or approach or hulls) else None
        for d in dirs:
            y, s = frame(c, d)
            every = np.ones(len(c.xy), bool)
            if d["left_line"]:
                add(out, c.offset(y, every), zone, True, False, "yellow")
            if d["turn"].any():
                add(out, c.offset(y - s * 0.25, d["turn"]), zone, True, True, "yellow")
            first = y + s * sm.LINE_M / 2
            left, through = np.floor(d["left"] + 1e-3), np.floor(d["through"] + 1e-3)
            for k in range(1, int(np.ceil(d["n"].max() - 1e-3))):
                keep = d["n"] >= k + 1 - 1e-3
                pocket = (k <= left) | (k >= left + through)  # beside a turn pocket: solid (California MUTCD 3B.04)
                add(out, c.offset(first + s * k * d["width"], keep & pocket), zone, False, False, "lane")
                add(out, c.offset(first + s * k * d["width"], keep & ~pocket), zone, False, True, "lane")
            if c.kind in sm.EDGE_ON:
                add(out, c.offset(first + s * d["n"] * d["width"], every), zone, False, False, "edge")
        owners += [c] * (len(out) - len(owners))
    return finish(out, owners, asphalt)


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
                delta = -float((at - c.xy[e]) @ c.right[e]) - float(d["yellow"][e])
                along = np.abs(np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(c.xy, axis=0).T))]) - (0.0 if e == 0 else c.line.length))
                ease = np.clip(1 - along / TAPER_M, 0, 1)
                ease = ease * ease * (3 - 2 * ease)
                width = d["width"]
                if abs(float(d_o["n"][ko]) - float(d["n"][e])) < 0.5:
                    width = width + (float(d_o["width"][ko]) - float(width[e])) * ease
                out[id(c)] = [{**d, "yellow": d["yellow"] + delta * ease, "width": width}]
    return out


def span(c: Chain, dirs: list[dict]) -> shapely.Geometry:
    """The asphalt the chain's lanes cover, yellow line to edge line."""
    parts = []
    for d in dirs:
        y, s = frame(c, d)
        a, b = c.xy + c.right * y[:, None], c.xy + c.right * (y + s * d["n"] * d["width"])[:, None]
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


def add(out: list, runs: list[LineString], cut, yellow: bool, dashes: bool, what: str) -> None:
    for run in runs:
        for p in sm.pieces(run.difference(cut) if cut is not None else run):
            if p.length < (MIN_PIECE_M if dashes else MIN_SOLID_M):
                continue
            if not dashes:
                out.append((p, sm.LINE_M, yellow, what))
                continue
            for a, b in sm.dash_spans(p):
                if b - a < MIN_PIECE_M:
                    continue
                out.append((shapely.ops.substring(p, a, b), sm.LINE_M, yellow, what))


def car_lanes(line, data: dict, asphalt: shapely.Geometry | None = None, step: float = 4.0) -> list[tuple[str, np.ndarray, bool]]:
    """(kind, points step metres apart in the order cars pass them, inner) for the cars of the major roads, in the
    middles of the lanes lines() paints: one lane each way of a two-way road, the one beside the yellow line (the outer
    one is where cars park), and the two lanes about the middle of a one-way road, inner the left one of the two.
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
            picks = range(first, min(first + 2, whole)) if c.one_way else range(min(1, whole))
            for k in picks:
                at = c.xy + c.right * (y + s * (sm.LINE_M / 2 + (d["left"] + k + 0.5) * d["width"]))[:, None]
                for run in runs_of(at, d["through"] >= k + 1 - 1e-3):
                    run = run if d["side"] == 1 else run[::-1]
                    length = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(run, axis=0).T))])
                    if length[-1] < step:
                        continue
                    along = np.linspace(0, length[-1], max(int(round(length[-1] / step)), 1) + 1)
                    pts = np.column_stack([np.interp(along, length, run[:, 0]), np.interp(along, length, run[:, 1])])
                    out.append((c.kind, pts, c.one_way and len(picks) == 2 and k == first))
    return out


def runs_of(pts: np.ndarray, keep: np.ndarray) -> list[np.ndarray]:
    """The runs of pts where keep holds, two points or more."""
    edges = np.flatnonzero(np.diff(np.r_[False, keep, False].astype(int)))
    return [pts[a:b] for a, b in zip(edges[::2], edges[1::2]) if b - a >= 2]
