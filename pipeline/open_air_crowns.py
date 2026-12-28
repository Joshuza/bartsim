"""How wide a tree's crown may be beside the track and under other people's decks, and the extra crowns
that fill a hedge. open_air_plan.py trees() finds the trees in the lidar and uses these rules.
  tools/lidar/.venv/bin/python pipeline/open_air_crowns.py     runs its checks
The plans' stamps (blender/fresh.py) follow open_air_plan.py only, so run the plans again after a change here.
"""
from __future__ import annotations

import json
import math

import numpy as np
import shapely
from scipy import ndimage
from scipy.spatial import cKDTree

import open_air_data as oa
import red_line_ground as rg

TUNNEL_ROOF_M = 4.5  # ground under this over the rail stands beside a tunnel's mouth, not on its roof (the kit's roof is 6.06 m)
CROWN_CLEAR_M = 0.3  # crowns stop this short of the track bed (red_line_ground.BAND_M past either track)
AERIAL_CLEAR_M = 2.5  # and this short beside an aerial whose deck they reach: the lidar's returns off the
                      # deck's edge and its lamp posts read as crowns (one stood dead ahead of the West
                      # Oakland stop, where the Cab Cam at 236.9 s shows open sky)
# One disc per treetop cannot fill a hedge, so within SHRUB_TO_M of the track the canopy the crowns leave
# bare is filled with more of them (the Ohlone Greenway's trees run right up to the viaduct in
# the Cab Cam, and 58% of their canopy was planted). A fill crown is FILL_OVER times the widest circle
# that fits in the bare canopy, so neighbours overlap, between FILL_R's bounds.
FILL_R, FILL_OVER = (1.0, 4.0), 1.3
# Decks overhead that are not BART's: the AirTrain's guideway (pipeline/sfo_airport.py) and elevated roads
# (open_air_freeway.py). A crown that reaches a deck's underside stops DECK_CLEAR_M short of its edge, and
# one whose top lies on the deck is the deck's own edge, lamps or cars read as leaves (41
# "trees" up through the guideway at s -15300, their tops 1 to 4 m over its parapet).
DECK_CLEAR_M, DECK_MIN_UP_M = 0.5, 3.0
BEHIND_KERB_M, MOVE_MOST_M = 0.6, 6.0  # a trunk that stood in a street goes this far behind its kerb


def decks(stretch_dir, airport=oa.OUT / "sfo" / "airport.json") -> tuple[cKDTree, np.ndarray] | None:
    """A point every metre along each deck overhead (see DECK_CLEAR_M), with its underside's height
    and its half width; None where there are none."""
    ways = []
    if airport.exists():
        d = json.loads(airport.read_text())
        down = d["parapet_up"] + 1.8  # sfo_airport.py GIRDER_DEPTH_M (that script imports this one)
        ways += [(np.column_stack([w["xy"], w["top"]]) - (0, 0, down), np.ones(len(w["xy"]), bool), d["lane_w"] / 2) for w in d["ways"]]
    freeway = stretch_dir / "freeway.json"
    for c in json.loads(freeway.read_text())["carriageways"] if freeway.exists() else []:
        p = np.array([q[:4] for q in c["points"]], float)
        ways.append((p[:, :3] - (0, 0, 2.0), p[:, 2] - p[:, 3] > DECK_MIN_UP_M, c["lanes"] * 1.83 + 1.5))  # build_open_air_freeway.py DECK_DEPTH_M
    out = []
    for p, up, half in ways:
        for q0, q1 in zip(p[:-1][up[:-1] & up[1:]], p[1:][up[:-1] & up[1:]]):
            f = np.linspace(0, 1, max(2, math.ceil(np.hypot(*(q1 - q0)[:2])) + 1))[:, None]
            out.append(np.column_stack([q0 + f * (q1 - q0), np.full(len(f), half)]))
    if not out:
        return None
    pts = np.vstack(out)
    return cKDTree(pts[:, :2]), pts


def under_deck(overhead: tuple[cKDTree, np.ndarray] | None, xy: tuple[float, float], top_xy: tuple[float, float], top: float, radius: float) -> float:
    """The radius a crown at xy may keep beside the decks its top reaches: 0 if it is a deck itself."""
    if overhead is None:
        return radius
    tree, pts = overhead
    reach = radius + float(pts[:, 3].max()) + DECK_CLEAR_M
    near = pts[tree.query_ball_point(xy, reach)]
    near = near[near[:, 2] < top]
    if not len(near):
        return radius
    if np.any(np.hypot(*(near[:, :2] - top_xy).T) < near[:, 3] + DECK_CLEAR_M):
        return 0.0
    return min(radius, float((np.hypot(*(near[:, :2] - xy).T) - near[:, 3]).min()) - DECK_CLEAR_M)


def clear_of_track(outside: np.ndarray, kind: np.ndarray, rail: np.ndarray, ground, top) -> np.ndarray:
    """The widest a crown may be at each place to stay off the track. Over a tunnel a crown may stand on
    its roof, but not at track level: at a portal the nearest track point can still read "tunnel" while
    the tree stands in the open cut (a 19 m eucalyptus between the tracks at s 788, where the
    Balboa Park box ends at 789)."""
    on_roof = (kind == "tunnel") & (ground >= rail + TUNNEL_ROOF_M)
    at_deck = (kind == "bridge") & (top > rail - rg.UNDER_GIRDER)
    return np.where(on_roof, np.inf, outside - np.where(at_deck, AERIAL_CLEAR_M, CROWN_CLEAR_M))


def off_the_street(things: list[dict], street: shapely.Geometry) -> list[dict]:
    """The trees and posts with those that stand in a roadway moved to BEHIND_KERB_M past its nearest kerb, or
    left out if that is more than MOVE_MOST_M away. A crown over a street leans out from a trunk
    on the sidewalk, and the lidar only sees the crown; streets here are drawn at one width a kind."""
    shapely.prepare(street)
    out, edge = [], street.boundary
    for t in things:
        p = shapely.Point(t["x"], t["y"])
        if not street.contains(p):
            out.append(t)
            continue
        at = edge.interpolate(edge.project(p))
        away = p.distance(at)
        if away > MOVE_MOST_M:
            continue
        x, y = (np.array(at.coords[0]) + (np.array(at.coords[0]) - p.coords[0]) / max(away, 1e-6) * BEHIND_KERB_M)
        if not street.contains(shapely.Point(x, y)):
            out.append({**t, "x": round(float(x), 2), "y": round(float(y), 2)})
    return out


def fill_circles(bare: np.ndarray, room: np.ndarray, cell: float) -> list[tuple[int, int, float]]:
    """(row, column, radius) of circles that cover the True cells of bare, widest first, none wider than
    room (metres, per cell) at its middle."""
    bare, most = bare.copy(), FILL_R[1] / FILL_OVER
    reach = math.ceil((FILL_R[1] + most) / cell) + 1

    def widths(window: tuple[slice, slice]) -> np.ndarray:
        fits = np.minimum(ndimage.distance_transform_edt(np.pad(bare[window], 1))[1:-1, 1:-1] * cell, most)
        return np.where(bare[window], np.minimum(fits * FILL_OVER, room[window]), 0)

    size, out = widths((slice(None), slice(None))), []
    row_best = size.max(axis=1)  # each row's widest, so the next circle is found without reading the whole grid
    while row_best.max() >= FILL_R[0]:
        r = int(row_best.argmax())
        c = int(size[r].argmax())
        radius = float(size[r, c])
        out.append((r, c, radius))
        r0, c0 = max(0, r - reach), max(0, c - reach)
        near = (slice(r0, r + reach + 1), slice(c0, c + reach + 1))
        rr, cc = np.ogrid[near[0].start:near[0].start + bare[near].shape[0], near[1].start:near[1].start + bare[near].shape[1]]
        bare[near] &= np.hypot(rr - r, cc - c) * cell > radius
        # a cell's width only depends on bare cells within `most` of it, so the window's rim keeps its old widths
        rim = math.ceil(most / cell) + 1
        fresh = widths(near)
        inner = (np.abs(rr - r) <= reach - rim) & (np.abs(cc - c) <= reach - rim)
        size[near] = np.where(inner, fresh, size[near])
        row_best[near[0]] = size[near[0]].max(axis=1)
    return out


def check() -> None:
    """The rules on a made-up deck and a made-up hedge."""
    deck = np.array([[float(x), 0.0, 8.0, 2.0] for x in range(50)])  # a deck 4 m wide, its underside at 8 m
    over = (cKDTree(deck[:, :2]), deck)
    assert under_deck(over, (20, 1), (20, 1), 12.0, 3.0) == 0.0, "the deck's own edge is no tree"
    assert under_deck(over, (20, 6), (20, 6), 12.0, 5.0) == 3.5, "a tall crown stops short of the deck"
    assert under_deck(over, (20, 1), (20, 1), 7.0, 3.0) == 3.0, "a low one stands under it"
    hedge = np.zeros((40, 200), bool)  # 100 m of hedge, 6 m thick, in 0.5 m cells
    hedge[14:26] = True
    circles = fill_circles(hedge, np.full(hedge.shape, np.inf), 0.5)
    rr, cc = np.mgrid[0:40, 0:200]
    covered = np.any([np.hypot(rr - i, cc - j) * 0.5 <= q for i, j, q in circles], axis=0)
    assert (covered & hedge).sum() > 0.85 * hedge.sum() and len(circles) < 80, "the fill covers a hedge"
    assert all(q <= 2.0 for *_, q in fill_circles(hedge, np.full(hedge.shape, 2.0), 0.5)), "and keeps to the room it has"
    street = shapely.LineString([(0, 0), (100, 0)]).buffer(8.0)
    moved = off_the_street([{"x": 50.0, "y": 6.0}, {"x": 50.0, "y": 1.0}, {"x": 50.0, "y": 9.0}], street)
    assert moved == [{"x": 50.0, "y": 8.6}, {"x": 50.0, "y": 9.0}], "a trunk goes behind the kerb, one mid-street goes"


if __name__ == "__main__":
    check()
    print("open_air_crowns checks pass")
