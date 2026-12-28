"""The freeways beside an open-air stretch: where each carriageway runs and how high, from
OpenStreetMap and the USGS 3DEP lidar (I-880 beside the West Oakland aerial).

Run with the lidar environment after pipeline/open_air_lidar.py and open_air_plan.py (whose OSM
request, cached in data/open_air/cache/osm_<stretch>.json, already holds the streets within
NEAR_M + 30 m of the track; Overpass returns each way whole). The motorways out to MID_M are one more
request, cached as freeways_<stretch>.json:
  tools/lidar/.venv/bin/python pipeline/open_air_freeway.py --stretch west_oakland [--check]
(without --stretch it writes every stretch, which takes about as long)
then build it: ... blender/build_open_air_freeway.py -- --stretch west_oakland

All the motorways, ramps, street bridges and footbridges of the line are fitted together (road_profile.py),
in plan and in height, as one net of smooth roads that share a point wherever they meet. A bridge is fitted
to the lidar's highest returns across its lanes, a road on the ground to the bare earth. Where a road runs
over or under BART it is kept clear of the trains (bounds). What lies within MID_M of the open track is
written, each road with its direction at every point, so that two pieces that meet end on one line.
Columns stand about every SPAN_M along each elevated run, from the ground to the deck, clear of the BART
track bed and, where they can be, of the roads below.

The street on both sides of a street bridge is carried to where the drawn ground meets it
(street_bridges.py).

Sources: the deck spans are the mean of the I-880 viaduct over the rail yards west of the station
(National Bridge Inventory 33-0611L, built 1998: 51 spans in 6,368.1 ft, so 124.9 ft or 38.1 m;
read on the PEER LION inventory, lion.peer.berkeley.edu/inventory/33-0611L). The connector ramps where Highway 24,
I-580 and I-980 meet by MacArthur (1970) have shorter ones: NBI 33-0302H, 0303H, 0304G and 0305F are 173 spans in
4,603 m, 26.6 m on average (read on the Bureau of Transportation Statistics' NBI layer, Dec 2026). Lane and shoulder
widths and the barrier are Caltrans's (blender/above_ground_freeway.py). Colours: the freeway's
asphalt in the Cab Cam at 228 s is (58, 64, 69) sRGB, the same as the streets
(open_air_ground.CABCAM). Its concrete is weathered concrete's real albedo, about 0.34, with the
near-neutral hue of the decks and columns in the Cab Cam's Red Line ride (yYVpPqd66FA at 320 to
323 s, Highway 24 before MacArthur). The first value, 0.15, was set under the sim's old overcast
light and went dark brown under the clear sun.

Reads  data/open_air/<stretch>/lidar_s*.npz, the OSM cache above.
Writes data/open_air/<stretch>/freeway.json, data/open_air/tex/freeway_concrete.jpg and
       freeway_road_<road>.jpg.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
import sys
import urllib.parse
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import shapely
from scipy.ndimage import gaussian_filter1d, maximum_filter1d
from scipy.sparse import csgraph
from scipy.spatial import cKDTree

import build_centerline as bc
import open_air_data as oa
import red_line_ground as rg
import road_profile as rp
import street_bridges as sb
from lidar_shelf import Shelf, drawn_height, highest_across, sample  # sample: the other scripts of the line take it from here
from open_air_ground import lifted
from road_profile import resample, road_height  # noqa: F401  other scripts take them from here
from open_air_plan import in_station
from street_bridges import CONCRETE, INSIDE_M, LANE_M, OUTSIDE_M, road_texture, textures  # noqa: F401  other scripts take them from here
from street_surfaces import LIFT_M as STREET_LIFT_M

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "blender"))
from fresh import loaded_hash, stamp  # noqa: E402  (each output's stamp, read by the builds)
loaded_hash(Path(__file__))  # the code that runs is the code the stamps name

SAMPLE_M = 5.0
SPAN_M = 38.1  # mean span of NBI 33-0611L (see the header)
ELEVATED_M = 2.5  # a deck this far over the ground stands on columns
CONNECTORS_AT, CONNECTORS_M, CONNECTORS_WIDE_M, CONNECTOR_SPAN_M = (14695.0, 9601.0), 400.0, 15.0, 26.6  # the ramps by MacArthur (see the header): their middle, how far they reach, narrower than this
CONNECTOR_SKIPS = 2  # spans a ramp may step over a road, so its longest stay near the 85 m the old spacing already left
CAR_LANES, CAR_REACH_M = Path(__file__).resolve().parents[1] / "assets/sf/road_traffic.json", 6.0  # the lines cars drive along (road_traffic.py), and how far from a column they still matter
MOUTH_BACK, MOUTH_REACH_M = 2, 3.0  # points a freeway stops short of its tunnel, and how near its end lies to the tunnel's
CAR_OFF_M = 1.9  # half a car and half a column: nearer than this, a car drives through the column
COLUMN_CLEAR_M = 2.0  # no column this close to the BART track bed
COLUMN_HALF_M = 0.9  # a column's half width (blender/build_open_air_freeway.py COLUMN_R)
# A column over a tunnel stands on its roof only this far inside the mouths of both tracks; nearer, its foot came down in the
# open trench before a mouth, and the train's clearance cut it off in the air (Colma, s -3777)
INSIDE_MOUTH_M = COLUMN_CLEAR_M + COLUMN_HALF_M
TOWARD = bc.ROOT / "assets" / "sf" / "centerline_red_toward_millbrae.json"  # the other track as its trains run, with its own mouths
COLUMN_OFF_ROAD_M, SLIDE = 1.5, 3  # nor this close to a road below, if it can slide that many samples to clear it
SLIDE_FAR = 7  # and if not, this many: a ramp that runs on under the deck took the column into its lanes (MacArthur maze)
TWO_COLUMNS_M = 15.0  # ASSUMED: a deck wider than this, three lanes or more, stands on two columns in a row
# A deck reaching over the open track bed with its underside lower than this over the rail is not drawn there
# (at s 24814 the lidar gave OSM's ramp 126733924 the trackway's height, so the train ran on asphalt).
UNDERSIDE_M = 4.6  # over the trains' envelope, about 4.4 m, and over a box's ceiling, 4.45 m (at 4.3 m a deck hung in the tunnel)
BOX_PAST_M = 6.0  # held up this far past the box as well, or the deck dips into it at an angle
# A deck over the BART aerial is only cut where it would pass through the guideway, not where it runs under it.
UNDER_AERIAL_M = 3.0
EDGE_M = 100.0  # a deck comes down to the ground this far before the edge of what is drawn, so no end hangs in the air there
CURVE = 1 / 800  # and how soon it gets there without a kink: this much over the distance squared, a grade change of 1/200 in a metre
FORCED_M = 0.05  # a height forced by less than this needs no room to get to
CLIMB = 0.05  # the grade at which a road goes up to a clearance the lidar does not show (BART's rail is drawn too low at SFO)
ROAD_LIFT_M = 0.2  # a freeway on the ground lies this far over the lidar's ground, so the drawn ground stays under it
OVER_DRAWN_M, LIFT_MOST_M = 0.05, 0.6  # it is lifted over the drawn ground where that takes no more than this

OWN_DECK_M = 1.5  # a reading this near BART's rail, over our track, is BART's own deck and not the road's
COVER_M = 1.5  # a deck on a higher layer hides a lower one this far past its edge
# Where two carriageways run into each other they lie on one plane. Drawn as two sheets at one height they
# flickered, so the narrower one lies UNDER_M under the wider from where their edges cross.
# Only where the lidar has the two this close: a ramp that climbs past another road keeps its own height.
UNDER_M, SAME_PLANE_M, NODE_CLEAR_M = 0.05, 0.3, 9.0
LEAST_DEPTH_M, LEAST_FOOT_M = 0.9, 0.35  # ASSUMED: the thinnest deck; a thicker one would stand higher than the lidar has it
READING_REACH_M = 150.0  # a bridge the lidar missed is as high as the nearest bridge it saw within this far along the road
BEYOND_M = (4.0, 8.0, 12.0)  # the bank at the end of a creek's bridge is read this far past it
DECK_STEP_M = 0.6  # a raised road's highest returns change by less than this in SAMPLE_M; a tree or another deck by more
BESIDE_M = 8.0  # a raised ramp's height at its crossing is read this far beside the bed, where the lidar has no BART
ON_DECK = 4  # points over which a footbridge comes to the height of the street's deck it ends on
SURE_M = 0.5  # a reading this near the first fit is the road's own, and others may be guessed from it
STEEPEST_APPROACH = 0.15  # a bridge whose street would have to drop faster ends in a wall (a garage's upper floor by San Bruno)
LANDING = 4  # samples over which an approach comes down to the street it runs into
OVER_SEEN_M = 4.0  # a lidar reading this far over BART's rail, over a crossing, is a road flying over it
UNDERPASS_OVER_M = 3.0  # a road this far over the rail above a short "tunnel" makes it an underpass
SHOULDER_M = 2.4  # Caltrans Highway Design Manual: an 8 ft shoulder (as the build)
# Highway 24's inside shoulder before MacArthur is narrower than the one drawn. It was taken for a road lying on BART's bed and left out.
LANES_OVER_M = 1.0  # OSM's centre line may put the lanes' edge this far over the bed's edge
BED_GAP_M = 0.15
BRUSH_M = 1.5  # a road this little over the bed's edge only brushes it, and can be moved off it
WAYS = {"motorway", "motorway_link"}
# The footbridge over I-280 by Balboa Park and its ramp: blender/build_balboa_footbridge.py builds them from measurements.
# Here the bridge ended in the air at s -590: its ramp turns back under itself, which a plan seen from above cannot hold.
BUILT_APART = {400104482, 68854102}
CHASE_ROUNDS = 4  # bridges carried on past the requests are followed this many ways out


def s_range(st: oa.Stretch) -> tuple[float, float]:
    """The track this stretch's freeways may sit beside: from its start to the start of the next
    stretch already planned (the Red Line south stops where Glen Park, whose I-280 the above-ground
    model draws, begins; West Oakland runs on while the Red Line north is unplanned)."""
    built = [o.s0 for o in oa.STRETCHES.values() if o.s0 >= st.s1 and (oa.OUT / o.name / "plan.json").exists()]
    return st.s0, min(built, default=float("inf"))


def section(tags: dict) -> dict:
    """The lanes, width, road picture and girder depth of a way."""
    if not tags["highway"].startswith("motorway"):
        return sb.section(tags)
    lanes = int(tags["lanes"]) if tags.get("lanes", "").isdigit() else (2 if tags["highway"] == "motorway_link" else 3)
    return {"lanes": lanes, "width": round(lanes * LANE_M + OUTSIDE_M + INSIDE_M, 2), "road": str(lanes), "depth": 2.0}


def drawn_ground(line: rg.Line, xy: np.ndarray, dtm: np.ndarray, width: float = 0.0) -> np.ndarray:
    """The ground as the near tiles draw it (they slope it down to the track bed), the lowest across width.
    Over a short box it is the tiles' own: the national ground model there has no road on the box, and the
    lidar has (the street over the box by Colma, s -3968)."""
    t = np.gradient(xy, axis=0)
    left = np.column_stack([-t[:, 1], t[:, 0]]) / np.maximum(np.hypot(*t.T), 1e-9)[:, None]
    low = np.min([line.shape(xy + d * left, dtm) for d in (-width / 2, 0.0, width / 2)], axis=0)
    if not np.any(over := line.measure(xy)[3] == "tunnel"):
        return low
    near = drawn_height(xy)
    return np.where(over & np.isfinite(near), np.fmin(low, near), low)


def bounds(road: np.ndarray, tops: np.ndarray, outside: np.ndarray, kind: np.ndarray, rail: np.ndarray, half: float, depth: float) -> tuple[np.ndarray, np.ndarray]:
    """The heights a bridge has to stay over and under to keep clear of BART. Each crossing of the
    open track bed is a flyover when the lidar's highest reading there (tops) stands OVER_SEEN_M over the rail: the
    deck's underside is kept UNDERSIDE_M over the rail. Over the aerial with no such reading the road passes
    under it. Over covered track a deck depth thick keeps its underside UNDERSIDE_M over the rail."""
    floor, ceiling = np.full(len(road), -np.inf), np.full(len(road), np.inf)
    box = (kind == "tunnel") & (outside < half + BOX_PAST_M)
    floor[box] = rail[box] + UNDERSIDE_M + depth
    for a, b in bed_runs(bed_mask(outside, kind, half)):
        top, r = np.nanmax(np.r_[tops[a:b], -np.inf]), float(rail[a:b].max())
        if top > r + OVER_SEEN_M or (kind[a:b] != "bridge").any() and np.median(road[a:b]) > r + UNDERPASS_OVER_M:
            floor[a:b] = rail[a:b] + UNDERSIDE_M + depth + 2.5 * UNDER_M  # not the reading: over the wye it may be the AirTrain's guideway
        elif np.all(kind[a:b] == "bridge"):
            ceiling[a:b] = rail[a:b] - UNDER_AERIAL_M - 0.1
    return floor, ceiling


class Roads:
    """Every freeway and bridge of the line, fitted together. way[k] is OpenStreetMap's, runs[k] its points."""

    def __init__(self, line: rg.Line, ways: list[dict]) -> None:
        self.line, self.ways = line, ways
        self.part = [section(w["tags"]) for w in ways]
        self.street = [not w["tags"]["highway"].startswith("motorway") for w in ways]
        self.bridge = [w["tags"].get("bridge", "no") != "no" for w in ways]
        self.tagged = tuple(self.bridge)  # more are added as their heights show them to be bridges
        tag = [w["tags"].get("layer", "") for w in ways]
        self.layer = [int(v) if v.lstrip("-").isdigit() else int(b) for v, b in zip(tag, self.bridge)]
        self.net = rp.Network([([(g["lat"], g["lon"]) for g in w["geometry"]], oa.way_xy(line, w["geometry"])) for w in ways], SAMPLE_M)
        self.runs = self.net.runs
        self.owner, self.half = np.zeros(len(self.net.xy), int), np.zeros(len(self.net.xy))
        for k in sorted(range(len(ways)), key=lambda k: (self.bridge[k], self.part[k]["width"])):  # a shared point is the bridge's, or the wider way's
            self.owner[self.runs[k]], self.half[self.runs[k]] = k, self.part[k]["width"] / 2
        self.lay_out()

    def give_way(self) -> None:
        for k, run in enumerate(self.runs):
            if not self.street[k]:
                self.net.xy[run] = beside_bed(self.line, self.net.xy[run], self.part[k]["lanes"] * LANE_M / 2 + SHOULDER_M, SHOULDER_M + LANES_OVER_M)

    def lay_out(self) -> None:
        """The lines in plan: smooth, off the track bed, and side by side where they merge. places[k]: way k's points."""
        self.give_way()
        self.net.xy = rp.plan(self.net)
        self.give_way()
        self.net.xy = rp.plan(self.net, BED_GAP_M)  # each way gave way by itself, and left a kink where two meet
        drawn = rp.side_by_side([{**p, "points": self.net.xy[r].tolist()} for p, r in zip(self.part, self.runs)])
        self.places = [np.array(d["points"]) for d in drawn]
        for k, p in enumerate(self.part):  # side by side, the one nearest BART came to lie on its bed again: Highway 24 had a hole of 46 m
            if not self.street[k]:
                self.places[k] = beside_bed(self.line, self.places[k], p["width"] / 2, BRUSH_M, slowly=False)
        self.heading = self.headings()

    def headings(self) -> list[np.ndarray]:
        """The direction at each point of each way; the ways that run on into each other share one at the point where they meet."""
        out = [unit(np.gradient(xy, axis=0)) for xy in self.places]
        on, best = self.net.next_to(), {}
        for (k, end), arm in on.items():
            at, back = self.runs[k][end], self.runs[k][1 if end == 0 else -2]
            if at not in best or self.part[k]["width"] > best[at][0]:
                best[at] = (self.part[k]["width"], unit(self.net.xy[arm[1]] - self.net.xy[back]))
        for k, end in on:
            t = best[self.runs[k][end]][1]
            turn = float(out[k][end] @ t)
            if abs(turn) > rp.THROUGH_COS:
                out[k][end] = t * np.sign(turn)
        return out

    def survey(self, shelf: Shelf) -> None:
        """Reads the lidar at every point, as the middle of the heights across the lanes: tops, its highest returns; earth,
        the ground under them; filled, the ground with its gaps closed. Then works out what those say about each road."""
        xy, t = self.net.xy.copy(), np.zeros((len(self.net.xy), 2))
        for run, at, ahead in zip(self.runs, self.places, self.heading):
            xy[run[1:-1]] = at[1:-1]  # where the lanes really run beside a merge; a shared point stays on the line
            t[run] = ahead
        places = rp.around(xy, t, 2 * self.half)
        past = np.array([[self.net.xy[a] + np.array(BEYOND_M)[:, None] * unit(self.net.xy[a] - self.net.xy[b])
                          for a, b in ((run[0], run[1]), (run[-1], run[-2]))] for run in self.runs])
        n = places.size // 2  # the banks past the bridges' ends are read along, so that each tile is opened once
        dsm, dtm = sample(shelf.over(xy), np.vstack([places.reshape(-1, 2), past.reshape(-1, 2)]))
        beyond, dsm, dtm = dtm[n:].reshape(len(self.runs), 2, -1), dsm[:n], dtm[:n]
        take = lambda z: rp.readings(lambda _: z, places)  # noqa: E731
        self.tops, self.earth = take(dsm), take(np.where(np.isfinite(dsm), dtm, np.nan))
        self.filled = take(dtm)  # the ground with its gaps filled: for what is under a bridge
        self.s, _, self.outside, self.kind, self.rail = self.line.measure(xy)
        self.away = self.line.tree.query(xy)[0]
        self.banks = [self.bank(run, beyond[k]) if self.street[k] and self.bridge[k] else (0.0, 0.0) for k, run in enumerate(self.runs)]
        decks = [(self.places[k], self.part[k]["width"] / 2) for k in range(len(self.runs)) if self.street[k] and self.bridge[k] and self.part[k]["road"] != "foot"]
        self.not_there = [p["road"] == "foot" and (self.bare_rail(run) or sb.sidewalk(at, p["width"] / 2, decks)) for p, run, at in zip(self.part, self.runs, self.places)]
        self.raise_ramps()
        self.fit_depths()

    def bank(self, run: np.ndarray, beyond: np.ndarray) -> tuple[float, ...]:
        """The highest ground at each end of a bridge and just past it: OpenStreetMap's bridge may stop short of the bank."""
        return tuple(float(np.nanmax(np.r_[self.filled[a], past, -np.inf])) for a, past in zip((run[0], run[-1]), beyond))

    def bare_rail(self, run: np.ndarray) -> bool:
        """Whether the lidar sees the bare rail where this footbridge would go over the open track: the path is somewhere else (s -592)."""
        over = self.tops[run][bed_mask(self.outside[run], self.kind[run], sb.FOOT_W_M / 2)] - self.rail[run][bed_mask(self.outside[run], self.kind[run], sb.FOOT_W_M / 2)]
        return bool(np.any(over > OVER_SEEN_M) and np.any(np.abs(over) < 1.0))

    def raise_ramps(self) -> None:
        """A freeway with no bridge tag that runs on from a bridge, with its road still far over the earth, is a bridge too (the ramp at s -16336)."""
        decks = {int(run[e]) for run, b in zip(self.runs, self.bridge) if b for e in (0, -1)}
        for k, run in enumerate(self.runs):
            ends = [r for r in (run, run[::-1]) if int(r[0]) in decks]
            beside = (self.outside[run] > self.half[run]) & (self.outside[run] < self.half[run] + BESIDE_M)
            if np.any(beside & (np.abs(self.tops[run] - self.rail[run]) < UNDER_AERIAL_M)):
                continue  # at that height it would run through BART's trains: the rail is drawn too low here (SFO)
            if not self.street[k] and not self.bridge[k] and any(goes_on(self.tops[r[1:]], self.earth[r[1:]]) >= 3 for r in ends):
                self.bridge[k] = True

    def fit_depths(self) -> None:
        """Girders no deeper than there is room for between BART's clearance and the road the lidar saw over it."""
        for k, run in enumerate(self.runs):
            over = (self.outside[run] < self.half[run]) & (self.tops[run] > self.rail[run] + OVER_SEEN_M)
            if over.any():
                room = float(np.min((self.tops - self.rail)[run[over]])) - UNDERSIDE_M - 2.5 * UNDER_M
                least = LEAST_FOOT_M if self.part[k]["road"] == "foot" else LEAST_DEPTH_M
                self.part[k] = {**self.part[k], "depth": round(min(max(room, least), self.part[k]["depth"]), 2)}

    def seen(self) -> np.ndarray:
        """The reading each point is fitted to; NaN where the lidar saw something else than this road."""
        out = np.where(np.array(self.bridge)[self.owner], self.tops, self.earth + ROAD_LIFT_M)
        over = np.array(self.bridge)[self.owner]
        ours = over & (self.kind != "tunnel") & (self.outside < self.half) & (np.abs(self.tops - self.rail) < OWN_DECK_M)
        out[ours] = np.nan
        for k, run in enumerate(self.runs):
            if self.street[k] and self.bridge[k]:  # the lidar reads a roof over SFO's terminal roads and Colma's garage
                ends = self.filled[run[[0, -1]]]
                top = np.nanmax(np.r_[ends, -np.inf]) + sb.LAYER_UP_M * max(self.layer[k], 1)
                out[run[out[run] > top]] = np.nan
        out[self.covered()] = np.nan
        for k in np.flatnonzero(self.not_there):
            out[self.runs[k][self.owner[self.runs[k]] == k]] = np.nan
        drawn = (self.away <= oa.MID_M) & np.isfinite(self.filled)
        edge = cKDTree(self.net.xy[~drawn]).query(self.net.xy)[0] < EDGE_M
        return np.where(edge, self.filled + ROAD_LIFT_M, out)

    def guess(self, seen: np.ndarray) -> np.ndarray:
        """A height for the street and foot bridges where the lidar saw nothing, NaN elsewhere: as high as the nearest
        bridge it did see along the road. Where there is none: level with the bank at an end where no other bridge goes
        on (a creek's), else as high as OpenStreetMap's layer makes it."""
        out = np.full(len(self.net.xy), np.nan)
        decks = np.bincount(np.concatenate([np.unique(r) for r, b in zip(self.runs, self.bridge) if b]), minlength=len(out))
        for k, run in enumerate(self.runs):
            if self.street[k] and self.bridge[k] and not self.not_there[k]:
                ends = [bank if decks[e] < 2 and self.layer[k] < 2 else self.filled[e] + sb.LAYER_UP_M * max(self.layer[k], 1) for e, bank in zip(run[[0, -1]], self.banks[k])]
                ends = [z for z in ends if np.isfinite(z)]
                out[run] = np.linspace(ends[0], ends[-1], len(run)) if ends else np.nan  # one end's ground does for both
        known = np.flatnonzero(np.isfinite(seen) & np.array(self.bridge)[self.owner])
        if not len(known):
            return out
        far, _, near = csgraph.dijkstra(self.net.along(), directed=False, indices=known, return_predecessors=True, min_only=True, limit=READING_REACH_M)
        return np.where(np.isfinite(out) & np.isfinite(far), seen[np.maximum(near, 0)], out)

    def climbing(self, seen: np.ndarray, free: np.ndarray, floor: np.ndarray, ceiling: np.ndarray) -> np.ndarray:
        """The readings without those so near a forced height that the road would have to jump to it. free: the
        heights the road has when nothing is in its way. A reading the road can reach at an easy grade stays."""
        up, down = np.maximum(floor - free, 0), np.maximum(free - ceiling, 0)
        short, at = np.maximum(up, down), np.flatnonzero(np.maximum(up, down) > FORCED_M)
        if not len(at):
            return seen
        far, _, source = csgraph.dijkstra(self.net.along(), directed=False, indices=at, return_predecessors=True, min_only=True)
        there = source >= 0  # it can be reached along the roads; elsewhere source is no point at all
        source = np.where(there, source, 0)
        jump = np.where(up[source] > 0, floor[source] - seen, seen - ceiling[source])
        return np.where(there & (far < np.maximum(short[source] / CLIMB, np.sqrt(short[source] / CURVE))) & (jump > np.minimum(CLIMB * far, CURVE * far ** 2)), np.nan, seen)

    def covered(self) -> np.ndarray:
        """The points over which another bridge of a higher OpenStreetMap layer passes: the lidar sees that one there."""
        layer = np.array(self.layer)[self.owner]
        lines = {k: shapely.LineString(self.places[k]).buffer(self.part[k]["width"] / 2 + COVER_M, cap_style="flat") for k in range(len(self.ways)) if self.bridge[k] and not self.not_there[k]}
        points, out = shapely.STRtree(shapely.points(self.net.xy)), np.zeros(len(self.net.xy), bool)
        for k, area in lines.items():
            i = np.setdiff1d(points.query(area, predicate="contains"), self.runs[k])
            out[i[layer[i] < self.layer[k]]] = True
        return out

    def onto_decks(self, seen: np.ndarray, z: np.ndarray) -> tuple[np.ndarray, dict[int, float]]:
        """The ends of the footbridges that run out onto a street's deck, held at that deck's height, and the readings
        without those near them: the lidar has the path on its kerb, and it ended in a step (s 41210). A
        reading at the end alone did not do, as the rest of the path pulled it up again. z: the first heights."""
        out, held, street = seen.copy(), {}, np.concatenate([run for k, run in enumerate(self.runs) if self.bridge[k] and self.part[k]["road"] != "foot"])
        tree = cKDTree(self.net.xy[street])
        for k, run in enumerate(self.runs):
            for r in (run, run[::-1]) if self.bridge[k] and self.part[k]["road"] == "foot" and len(run) > ON_DECK else ():
                far, i = tree.query(self.net.xy[r[0]])
                if far < self.half[street[i]] + SAMPLE_M and 0 < abs(z[street[i]] - z[r[0]]) < DECK_STEP_M:
                    held[int(r[0])], out[r[:ON_DECK]] = float(z[street[i]]), np.nan
        return out, held

    def mark_flyovers(self, z: np.ndarray) -> None:
        """Roads that go over BART with no bridge tag (the ramps over the Colma box's mouth, s -3800, and Highway 24's over the
        MacArthur underpass, s 25836). Cut as roads lying on the bed, they ended in the air on both sides of the track."""
        for k, run in enumerate(self.runs):
            if np.any(bed_mask(self.outside[run], self.kind[run], self.half[run]) & (z[run] > self.rail[run] + UNDERPASS_OVER_M)):
                self.bridge[k] = True

    def lifted(self, ground: np.ndarray) -> np.ndarray:
        """How far each point is raised so that the drawn ground does not lie over a road on it: ground, its highest under
        the road. It is part of the readings. As a floor for each point by itself the road copied every bump of the ground."""
        low, lift = ground + OVER_DRAWN_M, np.zeros(len(ground))
        wanted = np.where((low > self.free) & (low < np.fmax(self.free, self.earth) + LIFT_MOST_M), low - self.free, 0.0)
        for k, run in enumerate(self.runs):
            if not self.tagged[k] and not self.not_there[k]:
                lift[run] = wanted[run]
        return rp.eased(lift, self.net.along() > 0)

    def limits(self) -> tuple[np.ndarray, np.ndarray]:
        """The floor and ceiling at each point of the bridges: clear of BART. What passes over it and what under is told
        from the heights the lidar gives (free). From a lifted road it once came out the other way (s 25644)."""
        floor, ceiling = np.full(len(self.net.xy), -np.inf), np.full(len(self.net.xy), np.inf)
        for k, run in enumerate(self.runs):
            if self.bridge[k] and not self.not_there[k]:
                low, high = bounds(self.free[run], self.tops[run], self.outside[run], self.kind[run], self.rail[run], self.part[k]["width"] / 2, self.part[k]["depth"])
                floor[run], ceiling[run] = np.maximum(floor[run], low), np.minimum(ceiling[run], high)
        return floor, ceiling

    def tucked(self, z: np.ndarray) -> np.ndarray:
        """The height of each point that lies on a wider carriageway's plane: UNDER_M under that. NaN elsewhere."""
        out = np.full(len(z), np.nan)
        for k, under in self.overlaps([z[run] for run in self.runs], [self.free[run] for run in self.runs], NODE_CLEAR_M).items():
            out[self.runs[k]] = np.where(np.isfinite(under), under, out[self.runs[k]])
        return out

    def drawn(self, z: np.ndarray) -> list[np.ndarray]:
        """Each way's own heights. Where two leave one point side by side they share it, and the first metres of
        both: there the narrower is drawn UNDER_M lower."""
        out = [z[run] for run in self.runs]
        for _ in range(3):  # the third of three roads goes under the second, which goes under the first
            for k, under in self.overlaps(out, out, 0.0).items():
                down = np.where(np.abs(out[k] - under) < 2 * UNDER_M, np.maximum(out[k] - under, 0), 0)
                out[k] = out[k] - gaussian_filter1d(maximum_filter1d(down, 7), 1.5, mode="nearest")
        return out

    def overlaps(self, heights: list[np.ndarray], planes: list[np.ndarray], node_clear: float) -> dict[int, np.ndarray]:
        """For each carriageway, UNDER_M under the wider one on whose plane a point lies, NaN where there is none.
        heights: each way's own. planes: those that say which lie on one plane. Points within node_clear of a way's end are left out."""
        own = [k for k in range(len(self.ways)) if self.part[k]["road"] != "foot"]
        if not own:
            return {}
        xy = np.vstack([self.places[k] for k in own])
        way = np.concatenate([np.full(len(self.runs[k]), k) for k in own])
        z, plane = (np.concatenate([h[k] for k in own]) for h in (heights, planes))
        t, half = np.vstack([self.heading[k] for k in own]), np.array([self.part[k]["width"] / 2 for k in range(len(self.ways))])
        first = np.concatenate([np.minimum(d := np.r_[0, np.cumsum(np.hypot(*np.diff(self.places[k], axis=0).T))], d[-1] - d) for k in own])
        order = np.array([(p["width"], -k) for k, p in enumerate(self.part)], float)
        climb = np.concatenate([np.gradient(heights[k]) / np.maximum(np.hypot(*np.gradient(self.places[k], axis=0).T), 1.0) for k in own])
        out = np.full(len(xy), np.nan)
        tree = cKDTree(xy)
        for i, near in enumerate(tree.query_ball_point(xy, 2 * half.max())):
            if first[i] < node_clear:
                continue
            found = []
            for j in near:
                a, b = way[i], way[j]
                if a == b or tuple(order[b]) < tuple(order[a]) or not abs(plane[i] - plane[j]) <= SAME_PLANE_M or abs(t[i] @ t[j]) < 0.9:
                    continue
                along, across = (xy[i] - xy[j]) @ t[j], abs(t[j][0] * (xy[i] - xy[j])[1] - t[j][1] * (xy[i] - xy[j])[0])
                if abs(along) <= SAMPLE_M and across < half[a] + half[b]:
                    found.append((abs(along), z[j] + climb[j] * along))  # its height beside this point, not at its own
            if found:  # the nearest, or one that itself lies just under that
                first_z = min(found)[1]
                out[i] = min(h for _, h in found if h > first_z - 3 * UNDER_M) - UNDER_M
        return dict(zip(own, np.split(out, np.cumsum([len(self.runs[k]) for k in own])[:-1])))

    def fit(self, ground: np.ndarray) -> np.ndarray:
        """Every point's height: ground is the drawn ground's highest under the road, NaN off the near tiles."""
        seen = self.seen()
        first = rp.fit(self.net, seen, guess=self.guess(seen))
        seen, held = self.onto_decks(seen, first)
        guess = self.guess(np.where(np.abs(seen - first) < SURE_M, seen, np.nan))
        self.free = rp.fit(self.net, seen, guess=guess, held=held)
        self.mark_flyovers(self.free)
        lift = self.lifted(ground)
        z = free = self.free + lift
        seen, guess = seen + lift, guess + lift
        low, high = self.limits()
        for _ in range(3):
            floor, ceiling = low, high
            near = self.climbing(seen, free, floor, ceiling)
            under = self.tucked(z)
            flat = np.isfinite(under) & (under > floor) & (under < ceiling)
            floor, ceiling = np.where(flat, under, floor), np.where(flat, under, ceiling)
            z = rp.fit(self.net, near, floor, ceiling, guess=guess, held=held)
        return z


def goes_on(tops: np.ndarray, earth: np.ndarray, over: float = ELEVATED_M) -> int:
    """How many points from a deck's end on its road still runs in the air: the highest returns go on smoothly, over the earth."""
    up = (tops - earth > over) & np.r_[True, np.abs(np.diff(tops)) < DECK_STEP_M]
    return len(up) if up.all() else int(np.argmin(up))


def unit(v: np.ndarray) -> np.ndarray:
    return v / np.maximum(np.hypot(*v.T), 1e-9)[..., None] if v.ndim > 1 else v / max(float(np.hypot(*v)), 1e-9)


def highest_under(roads: Roads) -> np.ndarray:
    """The highest drawn ground under each point's road, across its whole width."""
    out = np.full(len(roads.net.xy), np.nan)
    for k, run in enumerate(roads.runs):
        if not roads.bridge[k]:
            out[run] = np.fmax(out[run], highest_across(roads.places[k], roads.heading[k], roads.part[k]["width"] / 2))
    return out


def piece(way: dict, part: dict, bridge: bool, s: np.ndarray, rows: list[np.ndarray], **more) -> dict:
    """One written carriageway. rows: x and y, height, ground under it, whether it is near, its direction."""
    xy, z, ground, near, ahead = rows
    return {"osm_way": way["id"], "highway": way["tags"]["highway"], **part, "bridge": bool(bridge), "s0": float(s.min()), "s1": float(s.max()), **more,
            "points": [[round(float(x), 3), round(float(y), 3), round(float(h), 3), round(float(g), 2), bool(n), round(float(a), 4), round(float(b), 4)]
                       for (x, y), h, g, n, (a, b) in zip(xy, z, ground, near, ahead)]}


def carriageway(roads: Roads, k: int, road: np.ndarray, feet: "Feet") -> list[dict]:
    """Way k within reach of the track, split where it would lie on the open track bed (lies_on_bed)."""
    line, way, part, run = roads.line, roads.ways[k], roads.part[k], roads.runs[k]
    xy, ahead, bridge, street = roads.places[k], roads.heading[k], roads.bridge[k], roads.street[k]
    reach = (roads.away[run] <= oa.MID_M) & np.isfinite(roads.filled[run] + road)
    if reach.sum() < 2 or roads.not_there[k]:
        return []
    first, last = np.flatnonzero(reach)[[0, -1]]
    dtm = np.interp(np.arange(len(xy)), np.flatnonzero(reach), roads.filled[run][reach])
    ground = drawn_ground(line, xy, dtm, 0.0 if bridge else part["width"])
    half = part["width"] / 2
    s, _, outside, kind, rail = line.measure(xy)
    clear = ~lies_on_bed(outside, kind, rail, road, part)
    clear[:first], clear[last + 1:] = False, False
    near = roads.away[run] <= oa.NEAR_M
    deck = np.full(len(xy), bridge)
    if bridge and not roads.tagged[k]:  # only where it stands in the air or over the track: the ground is let down under the rest
        deck = maximum_filter1d(((outside < half + BOX_PAST_M) & (road > rail) | (road - dtm > ELEVATED_M)).astype(int), 5) > 0
    out = []
    for a, b in bed_runs(clear):
        for i, j, over in sb.split(deck[a:b]):
            i, j = a + i, a + j
            c = piece(way, part, over, s[i:j], [xy[i:j], road[i:j], ground[i:j], near[i:j], ahead[i:j]])
            out.append({**c, "columns": feet.under(c, street) if over and part["road"] != "foot" else []})
    return out


def mouths(line: rg.Line) -> np.ndarray:
    """Every mouth of our track and of the other track, in our s: where a segment goes into a tunnel or out of one."""
    def edges(seg: list[dict]) -> list[float]:
        return [b["s0"] for a, b in zip(seg, seg[1:]) if (a["kind"] == "tunnel") != (b["kind"] == "tunnel")]
    ours = edges([{"s0": s0, "kind": k} for s0, k in zip(line.seg_s0, line.seg_kind)])
    toward = json.loads(TOWARD.read_text())
    p = np.array(toward["points"])
    theirs = np.interp(edges(toward["segments"]), p[:, 0], p[:, 4]).tolist()
    return np.array(ours + theirs)


class Feet:
    """Where a deck's columns can stand: off BART's bed and, if there is room, off the roads below."""

    def __init__(self, line: rg.Line, roads: Roads, z: np.ndarray, streets: list[dict]) -> None:
        self.line = line
        lanes = [(shapely.LineString(p).buffer(part["width"] / 2 + COLUMN_OFF_ROAD_M), z[run], p) for p, part, run in zip(roads.places, roads.part, roads.runs)]
        self.areas = [a for a, _, _ in lanes] + [shapely.LineString(oa.way_xy(line, w["geometry"])).buffer(sb.STREET_W[w["tags"]["highway"]] / 2 + COLUMN_OFF_ROAD_M) for w in streets]
        self.low = [(h, p) for _, h, p in lanes] + [None] * len(streets)
        self.tree = shapely.STRtree(self.areas)
        self.cars = None  # the car lanes, read when a column needs them
        self.mouths = mouths(line)

    def free(self, xy: np.ndarray, z: float) -> tuple[bool, bool]:
        """(clear of BART, clear of the roads that pass under a deck at height z)"""
        s, _, outside, kind, _ = self.line.measure(xy[None])
        rail = outside[0] >= COLUMN_CLEAR_M or (kind[0] == "tunnel" and np.abs(self.mouths - s[0]).min() >= INSIDE_MOUTH_M)
        for j in self.tree.query(shapely.Point(xy), predicate="intersects"):
            low = self.low[j]
            if low is None or low[0][np.hypot(*(low[1] - xy).T).argmin()] < z - ELEVATED_M:
                return rail, False
        return rail, True

    def off_cars(self, xy: np.ndarray, z: float) -> float:
        """How far a spot lies from the nearest line cars drive along under a deck at height z."""
        if self.cars is None:
            lanes = [np.array(lane["points"]).reshape(-1, 4) for lane in json.loads(CAR_LANES.read_text())["lanes"]]
            a, b = np.vstack([p[:-1, :3] for p in lanes]), np.vstack([p[1:, :3] for p in lanes])
            self.cars = shapely.STRtree(shapely.linestrings(np.stack([a[:, :2], b[:, :2]], axis=1))), (a[:, 2] + b[:, 2]) / 2
        tree, heights = self.cars
        spot = shapely.Point(xy)
        under = [k for k in tree.query(spot, predicate="dwithin", distance=CAR_REACH_M) if heights[k] < z - ELEVATED_M]
        return float(shapely.distance(tree.geometries[under], spot).min()) if under else CAR_REACH_M

    def under(self, c: dict, street: bool) -> list[list[float]]:
        """Column feet and deck heights about every SPAN_M (CONNECTOR_SPAN_M on the ramps by MacArthur) along the elevated parts. A wide deck stands on two in a
        row. A street bridge stands on its abutment at its first point. Each place slides up to SLIDE samples along
        to keep off a road; where the road runs along under the deck it stays. A ramp by MacArthur steps
        over the road instead for up to CONNECTOR_SKIPS spans, and past that stands as far from the cars' lines as it can."""
        p = np.array([q[:4] for q in c["points"]])
        t = np.array([q[5:7] for q in c["points"]])
        offs = (-c["width"] / 4, c["width"] / 4) if c["width"] > TWO_COLUMNS_M else (0.0,)
        spots = lambda k: [p[k, :2] + o * np.array([-t[k, 1], t[k, 0]]) for o in offs]  # noqa: E731
        connector = not street and c["width"] < CONNECTORS_WIDE_M and np.hypot(*(p[:, :2].mean(axis=0) - CONNECTORS_AT)) < CONNECTORS_M
        every, out = CONNECTOR_SPAN_M / SAMPLE_M if connector else round(SPAN_M / SAMPLE_M), []
        last = 0  # the sample of the last column
        for k in np.arange(every if street else 0, len(p), every).round().astype(int):
            tries = [j for d in range(SLIDE_FAR + 1) for j in ((k + d, k - d) if d else (k,)) if 0 <= j < len(p) and p[j, 2] - p[j, 3] > ELEVATED_M]
            ok = {j: [self.free(xy, p[j, 2]) for xy in spots(j)] for j in tries}
            near = [j for j in tries if abs(j - k) <= SLIDE]
            good = [j for j in tries if all(a and b for a, b in ok[j]) and all(self.off_cars(xy, p[j, 2]) >= CAR_OFF_M for xy in spots(j))]
            if not good and connector:
                off_bart = [j for j in tries if ok[j][0][0]] if k - last > CONNECTOR_SKIPS * every else []
                good = sorted(off_bart, key=lambda j: -self.off_cars(spots(j)[0], p[j, 2]))
            elif not good:
                good = [j for j in near if all(a for a, _ in ok[j])]
            if good and connector and out and good[0] - last < every / 2:
                continue  # it slid onto the column before it
            if good:
                j = last = good[0]
                out += [[round(float(x), 2), round(float(y), 2), round(float(p[j, 3]), 2), round(float(p[j, 2]), 2)] for x, y in spots(j)]
        return out


def approaches(line: rg.Line, shelf: Shelf, way: dict, ways: list[dict], deck: list[dict]) -> list[dict]:
    """The street either side of a street bridge, from its abutment to where the drawn ground meets it. It starts on the
    deck's own grade and follows the ground. Parts over the track bed are decks too (OSM ends Northgate Avenue's
    bridge between BART's two tracks, s 23510)."""
    part, out = {**section(way["tags"]), "depth": deck[0]["depth"]}, []
    for at_end in (False, True):
        pts = sb.approach_line(way, at_end, ways, lambda g: line.frame.en(np.array(g)))
        deck_end = np.array([q[:3] for q in deck[-1 if at_end else 0]["points"]])
        back = deck_end[::-1][:rp.ARM] if at_end else deck_end[:rp.ARM]
        if pts is None or np.hypot(*(pts[0] - back[0, :2])) > 2.0:
            continue
        pts[0] = back[0, :2]
        net = rp.Network([(list(range(len(pts))), pts), ([0, *range(-len(back) + 1, 0)], back[:, :2])], SAMPLE_M)
        net.xy = rp.plan(net)
        run, (dsm, dtm) = net.runs[0], sample(shelf.over(net.xy), net.xy)
        run = run[:len(run) if np.isfinite(dtm[run]).all() else int(np.argmin(np.isfinite(dtm[run])))]
        if len(run) < 2:
            continue
        xy = net.xy[run]
        ahead, low = unit(np.gradient(xy, axis=0)), drawn_ground(line, xy, dtm[run], part["width"])
        tiles = highest_across(xy, ahead, part["width"] / 2)
        painted = np.where(np.abs(tiles - low) < 1.0, np.fmax(tiles, low), low)
        street = np.where(dtm[run] - low > sb.LANDED_M, np.fmax(dtm[run], painted), painted) + STREET_LIFT_M
        if abs(dsm[run[0]] - back[0, 2]) < DECK_STEP_M:  # the deck runs on past OpenStreetMap's bridge (Junipero Serra Boulevard, s -4494)
            still = goes_on(dsm[run], dtm[run])
            street[:still] = dsm[run[:still]]
        road, bed = approach_heights(line, net, run, street, back, part)
        n = come_down(road, low, painted, lies_on_bed(*line.measure(xy)[2:], road, part))
        if n > 1 and (np.abs(np.diff(road[:n])) / np.hypot(*np.diff(xy[:n], axis=0).T)).max() > STEEPEST_APPROACH:
            continue
        s = line.measure(xy)[0]
        for a, b, over in sb.split(bed[:n]):
            out.append({**piece(way, part, over, s[a:b], [xy[a:b], road[a:b], low[a:b], np.ones(b - a, bool), ahead[a:b]]), "approach": True, "columns": []})
    return out


def approach_heights(line: rg.Line, net: rp.Network, run: np.ndarray, street: np.ndarray, back: np.ndarray, part: dict) -> tuple[np.ndarray, np.ndarray]:
    """An approach's heights along run, and where it is over the track bed. street: the heights it follows. back: the
    deck's last points, which it runs on from."""
    seen, half = np.full(len(net.xy), np.nan), part["width"] / 2
    seen[run] = street
    held = {int(i): float(back[np.hypot(*(back[:, :2] - net.xy[i]).T).argmin(), 2]) for i in net.runs[1]}
    z = rp.fit(net, seen, held=held, all_good=True)
    _, _, outside, kind, rail = line.measure(net.xy[run])
    bed = bed_mask(outside, kind, half) & (z[run] > rail + UNDERPASS_OVER_M)
    if bed.any():
        floor = np.full(len(net.xy), -np.inf)
        floor[run[bed]] = rail[bed] + UNDERSIDE_M + part["depth"] + 2.5 * UNDER_M
        floor[run[0]] = -np.inf  # the deck's own end
        z = rp.fit(net, seen, floor, held=held, all_good=True)
    return z[run], bed


def come_down(road: np.ndarray, low: np.ndarray, painted: np.ndarray, on_bed: np.ndarray) -> int:
    """How many points of an approach are drawn: to where it meets the ground, and LANDING more over which road is
    changed here to come down level with the street painted there. It stops short of a track bed it would lie on."""
    n = sb.landed(road, low)
    if on_bed.any():
        return min(n, int(np.argmax(on_bed)))
    if not 0 < n < len(road) - LANDING:
        return n
    share = np.linspace(0, 1, LANDING + 1)[1:]
    share = share * share * (3 - 2 * share)
    road[n:n + LANDING] = road[n:n + LANDING] * (1 - share) + (painted[n:n + LANDING] + STREET_LIFT_M + 0.02) * share
    return n + LANDING


def freeway_ways(line: rg.Line, st: oa.Stretch) -> list[dict]:
    """Every motorway and ramp within MID_M of the stretch's open track: the stretch's own request stops
    at NEAR_M, and decks ended in the air where the next way was missing."""
    pts = np.vstack([line.xy[(line.s >= a) & (line.s <= b)][::50] for a, b in oa.open_ranges(line, st)])
    path_ll = ",".join(f"{la:.6f},{lo:.6f}" for lo, la in line.frame.lonlat(pts))
    query = f'[out:json][timeout:600];way["highway"~"^motorway(_link)?$"](around:{oa.MID_M:.0f},{path_ll});out geom;'
    path = rg.retry(lambda: bc.fetch(bc.OVERPASS_URL, oa.CACHE / f"freeways_{st.name}.json",
                                     post=urllib.parse.urlencode({"data": query}).encode(), timeout=900))
    return json.loads(path.read_text())["elements"]


def owned(line: rg.Line, found: list[dict], span: tuple[float, float]) -> list[dict]:
    """The parts of the carriageways nearest this stretch's track. Each part runs on to the next stretch's
    first sample, so no gap opens at the seam (the ramp at s -15046 had a hole over our track)."""
    out = []
    for c in found:
        s = line.measure(np.array([q[:2] for q in c["points"]]))[0]
        for a, b in bed_runs((s >= span[0]) & (s < span[1])):
            e = min(b + 1, len(s))
            if e - a < 2:
                continue
            stands = [int(np.hypot(*(np.array([q[:2] for q in c["points"]]) - f[:2]).T).argmin()) for f in c["columns"]]  # at which point, as a wide deck's stand to its sides
            feet = [f for f, i in zip(c["columns"], stands) if a <= i < b]
            out.append({**c, "points": c["points"][a:e], "columns": feet, "s0": float(s[a:e].min()), "s1": float(s[a:e].max()),
                        "walls": [bool(c["walls"][0] and a == 0), bool(c["walls"][1] and e == len(s))]})
    return out


def beside_bed(line: rg.Line, xy: np.ndarray, half: float, over: float, slowly: bool = True) -> np.ndarray:
    """The centre line of a road half metres to each side moved away from BART's bed where it runs beside it and lies over
    its edge by less than over: a road on the bed is not drawn. One that lies further over it, or crosses it, is left. A
    road that goes on under the viaduct is left there, and gives way only where the track is on the ground."""
    _, _, outside, kind, _ = line.measure(xy)
    far = (kind != "tunnel") & (outside < half - over)
    low = maximum_filter1d((~np.isin(kind, ["tunnel", "bridge"])).astype(int), 5) > 0  # no road fits under a viaduct's first 10 m
    if np.any(far & low):
        return xy
    beside = low if far.any() else kind != "tunnel"
    short = np.where(beside, np.maximum(half + BED_GAP_M - outside, 0), 0)
    # over a longer way, so the road does not kink; or by no more than it needs, so it still meets the next road's edge
    short = gaussian_filter1d(maximum_filter1d(short, 13), 3.0) if slowly else gaussian_filter1d(short, 1.0)
    away = xy - line.xy[line.tree.query(xy)[1]]
    return xy + away / np.maximum(np.hypot(*away.T), 1e-9)[:, None] * short[:, None]


def bed_mask(outside: np.ndarray, kind: np.ndarray, half: float) -> np.ndarray:
    """Samples whose carriageway reaches over BART's open or aerial track bed."""
    return (kind != "tunnel") & (outside < half)


def lies_on_bed(outside: np.ndarray, kind: np.ndarray, rail: np.ndarray, road: np.ndarray, part: dict) -> np.ndarray:
    """Samples where the road would run through BART's trains: over the bed and neither a flyover
    (its underside UNDERSIDE_M over the rail) nor under the aerial's girder (UNDER_AERIAL_M under it)."""
    under = (kind == "bridge") & (road < rail - UNDER_AERIAL_M)
    return bed_mask(outside, kind, part["width"] / 2) & (road < rail + UNDERSIDE_M + part["depth"] - UNDER_M) & ~under


def bed_runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """[(first, end)] of each run of True samples, end exclusive."""
    d = np.diff(np.r_[0, mask.astype(int), 0])
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def indoors(line: rg.Line, way: dict, buildings: shapely.Geometry) -> bool:
    """A footbridge in a station, whose own model has it, or mostly inside buildings (SFO's terminals)."""
    xy = oa.way_xy(line, way["geometry"])
    if way["tags"]["highway"] not in sb.WALKS:
        return False
    path = shapely.LineString(xy)
    return bool(in_station(line, xy).any()) or path.intersection(buildings).length > path.length / 2


def airport_roads() -> list[dict]:
    """The bridges round SFO that pipeline/sfo_airport.py asked OpenStreetMap for: its terminal roads run
    further from the track than the stretch's own request reaches, and would stop in the air."""
    path = oa.CACHE / "osm_sfo.json"
    if not path.exists():
        raise SystemExit(f"{path} is missing: run pipeline/sfo_airport.py first")
    return json.loads(path.read_text())["elements"]


def abutments(found: list[dict]) -> list[dict]:
    """Each bridge with the ends that need a wall under them ("walls", first and last): those that run into no
    other deck, at its end or anywhere along it, and for a freeway into no other road."""
    decks = [(k, np.array([q[:2] for q in c["points"]]), c["width"] / 2 + SAMPLE_M, c["bridge"]) for k, c in enumerate(found)]

    def meets(k: int, q: list) -> bool:
        return any(j != k and (deck or found[k]["road"].isdigit()) and np.hypot(*(p - q[:2]).T).min() < reach for j, p, reach, deck in decks)

    return [{**c, "walls": [bool(c["bridge"] and not meets(k, c["points"][e])) for e in (0, -1)]} for k, c in enumerate(found)]


def underpasses(line: rg.Line, found: list[dict]) -> list[list[float]]:
    """The centerline's short "tunnel" segments that a freeway in found crosses over (its deck within its
    own half width of the track bed, UNDERPASS_OVER_M or more over the rail; OSM tags I-80 over the
    El Cerrito underpass as a road on the ground, not a bridge): underpasses, open to the sky beside the
    road (see red_line_ground.UNDERPASSES)."""
    spans = []
    for g in line.raw_segments:
        if g["kind"] != "tunnel" or g["s1"] - g["s0"] > rg.UNDERPASS_MAX_M:
            continue
        for c in found:
            p = np.array([q[:3] for q in c["points"]])
            s, _, outside, _, rail = line.measure(p[:, :2])
            if np.any((s >= g["s0"]) & (s <= g["s1"]) & (outside < c["width"] / 2) & (p[:, 2] > rail + UNDERPASS_OVER_M)):
                spans.append([g["s0"], g["s1"]])
                break
    return spans


def write_underpasses(line: rg.Line, st: oa.Stretch, spans: list[list[float]]) -> None:
    """Replace this stretch's underpasses in the shared file, keeping the other stretches' ones."""
    lo, hi = s_range(st)
    old = json.loads(rg.UNDERPASSES.read_text()) if rg.UNDERPASSES.exists() else []
    rg.UNDERPASSES.write_text(json.dumps(sorted([g for g in old if not lo <= g[0] < hi] + spans)) + "\n")


def check() -> None:
    """The lidar readings, BART's clearances, roads beside and beneath it, and the pieces of two stretches."""
    assert underground({"tunnel": "yes", "layer": "-1"}) and not underground({"tunnel": "building_passage"}) and not underground({})
    run = {"highway": "motorway", "points": [[x, 0.0] for x in np.arange(0, 50, 5.0)]}
    (short, same) = (to_mouths([run], np.array([[x, 0.0], [99.0, 0.0]]))[0] for x in (46.0, 60.0))
    assert short["mouth"] == -1 and len(short["points"]) == 8 and same is run, "a freeway stops short of its tunnel, and only there"
    east = np.column_stack([np.arange(0, 45, 5.0), np.zeros(9)])
    track = SimpleNamespace(xy=east, tree=cKDTree(east), measure=lambda q: (q[:, 0], q[:, 1], np.maximum(np.abs(q[:, 1]) - 5, 0), np.array(["cut"] * len(q)), np.zeros(len(q))))
    for slowly in (True, False):
        assert np.allclose(beside_bed(track, east - (0, 12.0), 8.0, 1.5, slowly)[:, 1], -(5 + 8.0 + BED_GAP_M)), "a road beside the bed gives way"
        assert np.allclose(beside_bed(track, east - (0, 11.0), 8.0, 1.5, slowly), east - (0, 11.0)), "a road over the bed is left alone"
    long = np.column_stack([np.arange(0, 150, 5.0), np.zeros(30)])
    rises = SimpleNamespace(xy=long, tree=cKDTree(long), measure=lambda q: (q[:, 0], q[:, 1], np.maximum(np.abs(q[:, 1]) - 5, 0), np.where(q[:, 0] < 60, "cut", "bridge"), np.zeros(len(q))))
    ramp = np.column_stack([long[:, 0], np.interp(long[:, 0], [0, 80, 110, 145], [-12.0, -12.0, -5.0, -5.0])])
    gave = beside_bed(rises, ramp, 8.0, 1.5)
    assert (gave[:12, 1] < -13).all() and np.abs(gave[-6:] - ramp[-6:]).max() < 0.1, "a ramp beside the bed gives way there, and stays where it goes on under the viaduct"
    rail, kind, outside = np.full(9, 10.0), np.array(["bridge"] * 9), np.abs(np.arange(9) - 4) * 5.0
    tops = np.r_[np.full(4, 8.0), 19.0, np.full(4, 8.0)]
    low, high = bounds(np.full(9, 8.0), tops, outside, kind, rail, 4.0, 2.0)
    assert np.isclose(low[4], 10 + UNDERSIDE_M + 2 + 2.5 * UNDER_M) and np.isinf(np.delete(low, 4)).all() and np.isinf(high).all(), "a flyover is held over the rail"
    low, high = bounds(np.full(9, 8.0), np.full(9, 8.0), outside, kind, rail, 4.0, 2.0)
    assert high[4] == 10 - UNDER_AERIAL_M - 0.1 and np.isinf(low).all(), "with no high reading it passes under the aerial"
    low, _ = bounds(np.full(9, 12.0), np.full(9, 12.0), outside, np.array(["tunnel"] * 9), rail, 4.0, 2.0)
    assert low[4] == 10 + UNDERSIDE_M + 2 and np.isinf(low[0]), "a deck's underside stays out of the box"
    assert goes_on(np.array([8.0, 7.8, 7.5, 12.0, 7.0]), np.zeros(5)) == 3 and goes_on(np.array([8.0, 2.0]), np.zeros(2)) == 1, "a ramp in the air up to the tree"
    c = {"points": [[x, 20.0, 5.0, 0.0, True] for x in np.arange(0, 45, 5.0)], "columns": [[10.0, 20.0, 0.0, 5.0], [30.0, 20.0, 0.0, 5.0]], "walls": [True, True]}
    wide = {**c, "width": 20.0, "columns": [[10.0, 15.0, 0.0, 5.0], [10.0, 25.0, 0.0, 5.0], [20.0, 15.0, 0.0, 5.0]]}
    assert [len(q["columns"]) for span in ((0.0, 20.0), (20.0, 99.0)) for q in owned(track, [wide], span)] == [2, 1], "a wide deck keeps both its columns"
    (west,), (east_,) = owned(track, [c], (0.0, 20.0)), owned(track, [c], (20.0, 99.0))
    assert west["points"][-1] == east_["points"][0] and len(west["columns"]) == len(east_["columns"]) == 1 and west["walls"] == [True, False]
    # a bridge's loose end is followed into the next bridge and the street it lands on; a motorway on the
    # ground off it is left to the freeways' own request.
    way = lambda i, nodes, **tags: {"type": "way", "id": i, "nodes": nodes, "tags": {"highway": "trunk_link", **tags}, "geometry": [{}] * len(nodes)}  # noqa: E731
    net = {1: [way(3, [1, 4], bridge="yes")], 4: [way(3, [1, 4], bridge="yes"), way(5, [4, 6]), way(7, [4, 8], highway="motorway")]}
    asked = []
    got = carried_on([way(1, [1, 2], bridge="yes"), way(2, [2, 9])], lambda nodes, r: asked.append(nodes) or [w for n in nodes for w in net.get(n, [])])
    assert [w["id"] for w in got] == [3, 5] and asked == [[1], [4]], (got, asked)


def all_roads(line: rg.Line) -> list[dict]:
    """Every street, path and freeway OpenStreetMap has beside the line, each once, and the ways its bridges carry on into."""
    mapped = [e for st in oa.STRETCHES.values() for e in oa.osm(line, st)["elements"] + freeway_ways(line, st)]
    roads = list({e["id"]: e for e in mapped + airport_roads() if is_road(e)}.values())
    return roads + carried_on(roads, ways_on)


def is_road(e: dict) -> bool:
    return e["type"] == "way" and "highway" in e.get("tags", {}) and len(e.get("geometry", [])) > 1


def ways_on(nodes: list[int], round_: int) -> list[dict]:
    """The roads through these OpenStreetMap nodes (cached)."""
    query = f'[out:json][timeout:300];node(id:{",".join(map(str, nodes))});way(bn)["highway"];out geom;'
    path = rg.retry(lambda: bc.fetch(bc.OVERPASS_URL, oa.CACHE / f"bridge_ends_{round_}.json",
                                     post=urllib.parse.urlencode({"data": query}).encode(), timeout=600))
    return json.loads(path.read_text())["elements"]


def carried_on(roads: list[dict], fetch) -> list[dict]:
    """The ways a bridge's loose end runs into, past the stretches' requests: the Junipero Serra ramp off I-280
    (way 513674633) carries on as bridge 513674634 just out of reach, and its deck ended in a wall 7 m up. A bridge found is followed on; a street off it is kept as the street it lands on. A motorway off one is
    not built: the freeways' own request (freeway_ways) sets how far they reach."""
    out, have = [], {w["id"] for w in roads}
    for round_ in range(CHASE_ROUNDS):
        every = roads + out
        used = Counter(n for w in every for n in w.get("nodes", []))
        loose = sorted({w["nodes"][k] for w in every if w.get("nodes") and w["tags"].get("bridge", "no") != "no"
                        for k in (0, -1) if used[w["nodes"][k]] == 1})
        new = [e for e in fetch(loose, round_) if is_road(e) and e["id"] not in have] if loose else []
        new = [e for e in new if e["tags"].get("bridge", "no") != "no" or e["tags"]["highway"] not in WAYS]
        if not new:
            break
        have |= {e["id"] for e in new}
        out += new
    return out


def underground(tags: dict) -> bool:
    """A road OpenStreetMap maps in a tunnel. I-280's way 23995546 by Daly City runs under CA 1 (tunnel=yes,
    layer -1): laid at the street's height it crossed CA 1 flat, a crossing no freeway has."""
    return tags.get("tunnel", "no") not in ("no", "building_passage")


def wanted(line: rg.Line, roads: list[dict]) -> list[dict]:
    """The freeways, and the street and foot bridges that are not inside a building."""
    feet = [f for st in oa.STRETCHES.values() for f in oa.footprints(line, oa.osm(line, st))]
    inside = shapely.union_all([shapely.make_valid(shapely.Polygon(f["ring"])) for f in feet if len(f["ring"]) > 2])
    roads = [{**w, "tags": {**w["tags"], "bridge": "yes"}} if sb.raised(w, roads) else w for w in roads]
    roads = [w for w in roads if w["id"] not in BUILT_APART and not underground(w["tags"])]
    return [w for w in roads if w["tags"]["highway"] in WAYS or (sb.bridged(w["tags"]) and not indoors(line, w, inside) and not sb.loose(w, roads))]


def to_mouths(carriageways: list[dict], ends: np.ndarray) -> list[dict]:
    """A freeway that runs into a tunnel stops MOUTH_BACK points short of ends, the tunnel's own: its last metres lay under the
    slope over the mouth. "mouth" says at which end (0 or -1) the builder sets the concrete mouth."""
    out = []
    for c in carriageways:
        meets = [e for e in (0, -1) if len(c["points"]) > MOUTH_BACK + 2 and c["highway"] == "motorway" and len(ends)
                 and np.hypot(*(ends - c["points"][e][:2]).T).min() < MOUTH_REACH_M]
        out.append({**c, "points": c["points"][MOUTH_BACK:] if meets[0] == 0 else c["points"][:-MOUTH_BACK], "mouth": meets[0]} if meets else c)
    return out


def lay(line: rg.Line) -> list[dict]:
    """Every carriageway of the line, fitted as one net."""
    every = all_roads(line)
    streets = [w for w in every if w["tags"]["highway"] in sb.STREET_W and w["tags"]["highway"] not in WAYS and not lifted(w["tags"])]
    shelf = Shelf([p for st in oa.STRETCHES.values() for p in sorted(oa.stretch_dir(st).glob("lidar_s*.npz"))])
    roads = Roads(line, wanted(line, every))
    bc.log(f"  {len(roads.ways)} ways, {len(roads.net.xy)} points")
    roads.survey(shelf)
    z = roads.fit(highest_under(roads))
    feet = Feet(line, roads, z, streets)
    decks = [carriageway(roads, k, road, feet) for k, road in enumerate(roads.drawn(z))]
    by_place = sorted(zip(roads.ways, decks), key=lambda q: q[1][0]["points"][0][1] if q[1] else 0)  # from south to north, so that the next ramp finds its lidar still open
    ramps = [c for w, cs in by_place if cs and cs[0]["bridge"] and cs[0]["road"] != "foot" and not cs[0]["road"].isdigit()
             for c in approaches(line, shelf, w, streets, cs)]
    found = abutments([c for cs in decks for c in cs] + ramps)
    for c in found:  # no deck lies on the open track bed
        p = np.array([q[:3] for q in c["points"]])
        _, _, outside, kind, rail = line.measure(p[:, :2])
        low = lies_on_bed(outside, kind, rail, p[:, 2], c)
        assert not low.any(), f"way {c['osm_way']} lies on the track bed at s {line.measure(p[low][:1, :2])[0][0]:.0f}"
    tunnels = [oa.way_xy(line, w["geometry"])[[0, -1]] for w in every if w["tags"]["highway"] == "motorway" and underground(w["tags"])]
    return to_mouths(found, np.concatenate(tunnels) if tunnels else np.zeros((0, 2)))


def write(line: rg.Line, st: oa.Stretch, found: list[dict], out: Path | None) -> None:
    mine = owned(line, found, s_range(st))
    if out is None:
        spans = underpasses(line, [c for c in mine if c["highway"] in WAYS])  # a street over a short box leaves it a box
        write_underpasses(line, st, spans)  # the ground and every later download read this file
        bc.log(f"  underpasses: {spans}")
    path = (out or oa.OUT) / st.name / "freeway.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"stretch": st.name, "route": st.route, "carriageways": mine}) + "\n")
    lo, hi = s_range(st)
    stamp(path, Path(__file__), lo - oa.MID_M, min(hi, st.s1) + oa.MID_M)
    up = sum(sum(p[2] - p[3] > ELEVATED_M for p in c["points"]) for c in mine) * SAMPLE_M
    bc.log(f"  {st.name}: {len(mine)} carriageways, {up / 1000:.1f} km on columns, {sum(len(c['columns']) for c in mine)} columns")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stretch", choices=sorted(oa.STRETCHES), help="write only this one")
    ap.add_argument("--out", type=Path, help="write the plans under this folder instead, to look at them first")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        check()
        print("open_air_freeway checks pass")
        return
    line = rg.Line()
    found = lay(line)
    for st in oa.STRETCHES.values():
        if args.stretch == st.name or (args.stretch is None and (oa.OUT / st.name / "freeway.json").exists()):
            write(line, st, found, args.out)
        elif args.stretch is None:
            bc.log(f"  {st.name}: left out, as it has no freeway.json yet; --stretch {st.name} writes its first one")
    if args.out is None:
        textures({c["road"] for c in found})


if __name__ == "__main__":
    main()
