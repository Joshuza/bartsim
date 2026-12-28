"""How wide each street is drawn, kerb to kerb. Until now every street took its class's width
(open_air_ground.STREET_W, ASSUMED), so Junipero Serra Boulevard, four lanes and about 24 m on the aerial, was drawn
13 m, and a John Daly Boulevard carriageway, two lanes, 15 m.

The width, in this order:
  1. the aerial's, where street_measured.MEASURED counted one for the road there (the map is short of it)
  2. the map's width tag
  3. for trunk to tertiary roads with a lane count: lanes times LANE_M, a bike lane where one is tagged, and a kerb
     strip on each kerb side: none where the map says no parking, else KERB_STRIP_M (the map rarely tags parking, and
     the aerials of these roads show a strip at the kerb: John Daly Boulevard, 14th Street)
  4. else the class's width, as before.
A divided road's halves are each one carriageway: a kerb strip on the right only.
street_surfaces caps the width where widening would reach a building, the track or a fence (capped below)."""
from __future__ import annotations

import re

import numpy as np
import shapely
from shapely.geometry import LineString

from open_air_ground import STREET_W

LANE_M = 3.6           # 12 ft (Caltrans Highway Design Manual 301.1)
BIKE_LANE_M = 1.5      # 5 ft, a class II bike lane (Caltrans Highway Design Manual 301.2)
KERB_STRIP_M = 2.4     # 8 ft, a parking lane (Caltrans Highway Design Manual 301.1, NACTO Urban Street Design Guide)
LANE_KINDS = ("trunk", "primary", "secondary", "tertiary")
NO_PARKING = ("no", "no_parking", "no_stopping", "separate", "fire_lane")
WIDTH_RANGE_M = (3.0, 40.0)   # a width tag outside this is a typo or a whole road's corridor, left out
CAP_STEP_M = 5.0              # the way is checked against what stands beside it this often
CAP_SHARE = 0.05              # the clearance a way keeps: this share of its samples may stand nearer (a corner house)
# The roads drawn at these widths so far: the rest keep their class's width until their batch is measured on the aerial
# (every street that would change by more than 2 m is measured first: 230 roads, 104 km).
# None: every road. San Pablo Avenue and John Daly Boulevard are measured but wait: drawn at their own
# widths, their pieces' mapped lane counts (2 to 5 along one road) left more paint faults than at their class's width.
BATCH: frozenset[str] | None = frozenset({"Junipero Serra Boulevard", "14th Street"})


# Roads of the batch drawn at their own widths only where divided, the carriageways the aerial measured round their
# median: Junipero Serra Boulevard's two-way pieces south of it, mapped 4 and 5 lanes, left white lines
# doubled at s -5000 and a step in the kerb at s -4000 where a capped piece met a wide one
DIVIDED_ONLY = frozenset({"Junipero Serra Boulevard"})


def in_batch(tags: dict) -> bool:
    return BATCH is None or tags.get("name") in BATCH


def one_way(tags: dict) -> bool:
    return tags.get("oneway") in ("yes", "1", "-1")


def tagged_width(tags: dict) -> float | None:
    """The map's width tag in metres ('12', '12 m', "40'", '40 ft'), or None."""
    raw = str(tags.get("width", "")).strip().lower()
    m = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*(m|ft|'|)", raw)
    if not m:
        return None
    w = float(m.group(1)) * (0.3048 if m.group(2) in ("ft", "'") else 1.0)
    return w if WIDTH_RANGE_M[0] <= w <= WIDTH_RANGE_M[1] else None


def strips(tags: dict, one_way: bool) -> float:
    """The kerb strips: one each kerb side, the right only on a one-way half, none where the map says no parking."""
    sides = ("right",) if one_way else ("left", "right")
    both = tags.get("parking:both") or tags.get("parking:lane:both")
    total = 0.0
    for side in sides:
        said = tags.get(f"parking:{side}") or tags.get(f"parking:lane:{side}") or both
        total += 0.0 if said in NO_PARKING else KERB_STRIP_M
    return total


def bikes(tags: dict, one_way: bool) -> float:
    """The bike lanes on the carriageway (a track is beside it, not on it)."""
    sides = ("right",) if one_way else ("left", "right")
    return sum(BIKE_LANE_M for side in sides
               if (tags.get(f"cycleway:{side}") or tags.get("cycleway:both") or tags.get("cycleway")) == "lane")


def width(tags: dict, measured: float | None = None) -> float:
    """Kerb to kerb, metres, of a street with these tags; measured: the aerial's (street_measured), if counted."""
    kind = tags.get("highway")
    if measured:
        return float(measured)
    if (w := tagged_width(tags)) is not None:
        return w
    lanes = str(tags.get("lanes", ""))
    if kind not in LANE_KINDS or not lanes.isdigit() or int(lanes) < 1:
        return STREET_W[kind]
    single = one_way(tags)
    return int(lanes) * LANE_M + bikes(tags, single) + strips(tags, single)


def capped(want: float, before: float, xy: np.ndarray, beside: shapely.Geometry, walk: float) -> float:
    """want, cut where it would reach beside (buildings, the track, fences) with a sidewalk of walk between; never below
    before, the width drawn until now, so a capped street is drawn as it was. One width for the whole way, so no
    step along it."""
    if want <= before or beside is None or beside.is_empty:
        return want
    axis = LineString(xy)
    at = np.linspace(0, axis.length, max(int(axis.length // CAP_STEP_M), 1) + 1)
    clear = shapely.distance(shapely.line_interpolate_point(axis, at), beside)
    room = 2 * (float(np.quantile(clear, CAP_SHARE)) - walk)
    return float(np.clip(room, before, want))


if __name__ == "__main__":
    jd = {"highway": "primary", "oneway": "yes", "lanes": "2", "cycleway:right": "lane"}
    assert abs(width(jd) - (2 * LANE_M + BIKE_LANE_M + KERB_STRIP_M)) < 1e-9
    assert width({"highway": "secondary", "lanes": "4"}) == 4 * LANE_M + 2 * KERB_STRIP_M
    assert width({"highway": "secondary", "lanes": "4", "parking:both": "no"}) == 4 * LANE_M
    assert width({"highway": "residential", "lanes": "2"}) == STREET_W["residential"]
    assert width({"highway": "primary", "width": "40 ft"}) == 40 * 0.3048
    assert width({"highway": "primary", "width": "120"}) == STREET_W["primary"]  # a corridor, not a carriageway
    assert width(jd, measured=12.0) == 12.0
    xy = np.array([[0.0, 0.0], [100.0, 0.0]])
    house = shapely.box(0, 9, 100, 20)  # 9 m from the axis: room for 2 * (9 - 3) = 12 m
    assert capped(20.0, 10.0, xy, house, 3.0) == 12.0
    assert capped(20.0, 15.0, xy, house, 3.0) == 15.0  # never narrower than before
    assert capped(10.0, 13.0, xy, house, 3.0) == 10.0  # narrowing is never capped
    print("ok")
