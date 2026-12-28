"""The lanes of moving traffic on the main streets beside the open-air Red Line, for road_traffic.py.

Cars drive on the streets OpenStreetMap calls primary, secondary or tertiary (https://wiki.openstreetmap.org/wiki/Key:highway)
within NEAR_M of the open track, wherever the near tiles draw asphalt. A street has up to two lanes
of cars each way, as many as are painted. They run in the middle of the
lanes street_markings.py paints: the main streets' lanes are street_corridors.car_lanes, laid out a whole road at a
time as the paint is, and the side streets' are each way's own. lane_network.py joins the lanes to each other, and street_crossings.py says which take turns where they cross.

Reads the near tiles in data/red_line/ground/ (tiles.json, <tile>.npz and <tile>_streets.npz).

  tools/lidar/.venv/bin/python pipeline/street_traffic.py   checks this file
"""
from __future__ import annotations

import collections
import json
import math
import urllib.parse

import numpy as np
import shapely
from scipy.spatial import cKDTree

import build_centerline as bc
import red_line_ground as rg
import street_corridors
import wall_ground
import open_air_data as oa
from fetch_road_signals import MAIN_STREETS, SIGNALS
from open_air_ground import STREET_W, as_it_lies, lifted
from street_markings import marked_lanes
from street_surfaces import LIFT_M, Ground, all_buildings, all_ways, columns, near_tiles, on_asphalt

MPH = {"primary": 30.0, "secondary": 30.0, "tertiary": 25.0}  # ASSUMED; 25 is California's limit in towns unless posted (Vehicle Code 22352)
SIDE_MPH = {"residential": 25.0, "unclassified": 25.0, "living_street": 15.0}
NEAR_M, DRAWN_M, FAR_M = 180.0, 140.0, 500.0  # streets are drawn to 150 m or more from the track; at 500 m a car is 8 pixels long
SEAM = 0.6             # past the drawn streets the two grounds meet with a step, which the lane is smoothed over
STEP_M = 4.0
OPEN_ROOFS = {"l-3331_-4707_30", "l-3331_-4707_31", "l-3331_-4707_43"}  # solar roofs over the car park at Daly City: cars stand below
BOTH_WAYS_M = 2.3      # a lane's middle from the street's: clear of the cars at the kerb, which reach to 3.85 m on the narrowest
STEEPEST = 0.18        # ground steeper than this along a street has a wall or a step in it (a guess)
GAP_M, EVEN, HOLE_M = 48.0, 0.1, 0.25  # a lane goes on over a hole in the asphalt this long, if the road past it is this nearly level with it
# a few main streets come into the reach right beside a junction, so a car that came on there would be in
# sight, and none comes while it is. Their lanes towards the track begin up to PAST_REACH_M farther out, out of sight.
# (x, y) of where each crosses FAR_M: Cutting Boulevard west of San Pablo Avenue, South 23rd Street in Richmond.
FARTHER_OUT = np.array([[9823.0, 20927.0], [7716.0, 21131.0]])
PAST_REACH_M, PLACE_M = 300.0, 20.0
MORE_STREETS = oa.CACHE / "main_streets_farther.json"  # the main streets out there, past what fetch_road_signals.py asks for
COLUMN_CLEAR_M = 2.2   # no lane's middle this near a column of the aerial track


def lane_middles(tags: dict) -> tuple[float, ...]:
    """How far right of the street's middle its cars drive, one way: the two lanes about the middle of a one-way street, and
    the lane beside the yellow line of a street with several lanes each way (the outer one is where cars park)."""
    one_way, lanes, marked = marked_lanes({**tags, "oneway": "yes"} if tags.get("junction") == "roundabout" else tags)
    if not one_way:
        return (marked / (lanes // 2) / 2,) if lanes >= 4 else (BOTH_WAYS_M,)
    lanes = lanes or 2
    first = (lanes - 1) // 2
    return tuple(marked * ((2 * k + 1) / lanes - 1) for k in range(first, min(first + 2, lanes)))


def directed(tags: dict, xy: np.ndarray) -> list[np.ndarray]:
    """The middle of each lane of a street, its points in the order the cars pass them: on the right, as in the US.
    Of a one-way street's two, the left one comes first."""
    line = shapely.LineString(xy)
    if line.length < 1.0:
        return []
    at = np.linspace(0, line.length, max(round(line.length / STEP_M), 1) + 1)
    middle = shapely.get_coordinates(shapely.line_interpolate_point(line, at))
    ways = {"yes": [1], "-1": [-1]}.get(tags.get("oneway"), [1] if tags.get("junction") == "roundabout" else [1, -1])
    out = []
    for way in ways:
        pts = middle[::way]
        t = np.gradient(pts, axis=0)
        t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
        right = np.column_stack([t[:, 1], -t[:, 0]])
        out += [pts + off * right for off in lane_middles(tags)]
    return out


def two_abreast(tags: dict, xy: np.ndarray) -> tuple[list[np.ndarray], bool]:
    """A street's lanes, and whether they are two that go the same way."""
    lanes = directed(tags, xy)
    return lanes, len(lanes) == 2 and float((lanes[0][-1] - lanes[0][0]) @ (lanes[1][-1] - lanes[1][0])) > 0


def under_asphalt(tile: dict, streets: dict) -> Ground:
    """What a near tile's asphalt lies on, LIFT_M below it: the streets' own graded surface where
    street_surfaces.py has made one, as it can stand well over the tile's ground, or else that ground."""
    if "grade_at" in streets:
        return Ground.of(streets["grade_at"], streets["grade_z"])
    ground = Ground(tile["verts"], tile["faces"])
    own = ground.height
    ground.height = lambda xy: own(xy) + wall_ground.height(xy)  # behind the retaining walls
    return ground


def drawn_height(xyh: np.ndarray, beyond: np.ndarray | None = None) -> np.ndarray:
    """The height of the asphalt the sim draws under each car (x, y, heading), NaN where it draws none. For the ones
    `beyond` the part where streets are drawn, the height of the bare ground: there a street is only in its picture."""
    z = np.full(len(xyh), np.nan)
    for name in near_tiles():
        made = rg.OUT / f"{name}_streets.npz"
        if not made.exists():
            continue
        g = np.load(rg.OUT / f"{name}.npz")
        low, high = g["verts"][:, :2].min(0), g["verts"][:, :2].max(0)
        here = np.flatnonzero(np.isnan(z) & ((xyh[:, :2] > low) & (xyh[:, :2] < high)).all(1))
        if len(here):
            streets = dict(np.load(made))
            here = here[on_asphalt(streets, xyh[here])]
            z[here] = under_asphalt(g, streets).height(xyh[here, :2]) + LIFT_M
    if beyond is None or not beyond.any():
        return z
    names = [t["name"] for t in json.loads((rg.OUT / "tiles.json").read_text())["tiles"]]
    for name in sorted((n for n in names if n != "far_skirt"), key=lambda n: n.startswith("far")):  # the finer ground first
        g = np.load(rg.OUT / f"{name}.npz")
        here = np.flatnonzero(np.isnan(z) & beyond)
        z[here] = Ground(g["verts"], g["faces"], rg.FAR_CELL_M if name.startswith("far") else rg.CELL_M).height(xyh[here, :2]) + LIFT_M
    return z


def buildings() -> shapely.STRtree:
    """Every building the sim draws near the line: OpenStreetMap's, and those only the laser survey has."""
    plans = (json.loads(p.read_text())["buildings"] for st in oa.STRETCHES.values() for p in sorted(oa.stretch_dir(st).glob("plan_s*.json")))
    surveyed = [shapely.make_valid(shapely.Polygon(b["outline"])) for plan in plans for b in plan if "outline" in b and b.get("face") is None and b["id"] not in OPEN_ROOFS]
    return shapely.STRtree([*all_buildings().geometries, *surveyed])


def filled(z: np.ndarray, drawn: np.ndarray) -> np.ndarray:
    """A lane's heights, STEP_M apart, with its short gaps (NaN) bridged evenly: a manhole, a seam between two tiles or a
    freeway overhead leaves a hole in the asphalt. Not where the road that is drawn there (`drawn`) lies at another height."""
    good = np.flatnonzero(np.isfinite(z))
    if len(good) < 2:
        return z
    out, even = z.copy(), np.interp(np.arange(len(z)), good, z[good])
    for a, b in zip(good[:-1], good[1:]):
        gap = slice(a + 1, b)
        if 1 < b - a <= GAP_M / STEP_M and abs(z[b] - z[a]) < EVEN * (b - a) * STEP_M and not np.any(np.abs(drawn[gap] - even[gap]) > HOLE_M):
            out[gap] = even[gap]
    return out


def main_data() -> dict:
    """The main streets out to FAR_M (fetch_road_signals.py), as OpenStreetMap gives them. The near tiles' own data stops at NEAR_M."""
    found = {e["id"]: as_it_lies(e) for path in (MAIN_STREETS, more_streets()) for e in json.loads(path.read_text())["elements"]}
    return {"elements": [e for e in found.values() if e.get("type") == "way" and len(e.get("geometry", [])) >= 2]}


def more_streets() -> Path:
    """The main streets within PAST_REACH_M of the FARTHER_OUT places, from OpenStreetMap."""
    places = ",".join(f"{lat:.5f},{lon:.5f}" for lon, lat in rg.Line().frame.lonlat(FARTHER_OUT))
    query = f'[out:json][timeout:180];way[highway~"^(primary|secondary|tertiary)$"](around:{PAST_REACH_M + PLACE_M:.0f},{places});out geom;'
    return bc.fetch(bc.OVERPASS_URL, MORE_STREETS, post=urllib.parse.urlencode({"data": query}).encode(), timeout=300)


def farther_out(lane: np.ndarray) -> np.ndarray:
    """Which points of a lane may lie past the reach: those up to PAST_REACH_M before it passes a FARTHER_OUT place."""
    out = np.zeros(len(lane), bool)
    along = np.r_[0.0, np.cumsum(np.hypot(*np.diff(lane, axis=0).T))]
    for place in FARTHER_OUT:
        off = np.hypot(*(lane - place).T)
        i = int(np.argmin(off))
        if off[i] < PLACE_M:
            out[: i + 1] |= along[i] - along[: i + 1] <= PAST_REACH_M
    return out


def all_asphalt() -> shapely.Geometry:
    """Every near tile's drawn asphalt, which the main streets' lanes fill as the paint's do."""
    tiles = []
    for name in near_tiles():
        made = rg.OUT / f"{name}_streets.npz"
        if made.exists():
            st = np.load(made)
            tiles.append(shapely.union_all(shapely.polygons(st["road_v"][st["road_t"]][..., :2].astype(float))))
    return shapely.union_all(tiles)


def street_lanes(line: rg.Line, mphs: dict[str, float] = MPH) -> list[dict]:
    """The lanes of the streets of some kinds near the open track, in the form road_traffic.lanes_of gives a
    freeway's, broken wherever no road is drawn. Main streets run on to FAR_M from the track, where a car is a few pixels."""
    open_track = cKDTree(line.xy[line.measure(line.xy)[3] != "tunnel"])
    if mphs is MPH:
        reach_m = FAR_M
        found = [(mphs[kind], lane, inner) for kind, lane, inner in street_corridors.car_lanes(line, main_data(), all_asphalt(), STEP_M)
                 if kind in mphs and open_track.query(lane)[0].min() < reach_m * 2]
    else:
        reach_m = NEAR_M
        found = [(mphs[tags["highway"]], lane, pair and k == 0) for tags, xy in all_ways(line)[0] if tags.get("highway") in mphs and not lifted(tags)
                 and open_track.query(xy)[0].min() < reach_m * 2 for lanes, pair in [two_abreast(tags, xy)] for k, lane in enumerate(lanes)]
    every = np.vstack([lane for _, lane, _ in found])
    heading = np.concatenate([np.arctan2(*np.gradient(lane, axis=0).T[::-1]) for _, lane, _ in found])
    off = open_track.query(every)[0]
    beyond = (off > DRAWN_M) & (mphs is MPH)
    z = drawn_height(np.column_stack([every, heading]), beyond)
    past = np.concatenate([farther_out(lane) if mphs is MPH else np.zeros(len(lane), bool) for _, lane, _ in found])
    barred = ((off > reach_m) & ~(past & (off < reach_m + PAST_REACH_M))) | (cKDTree(columns()).query(every)[0] < COLUMN_CLEAR_M)
    z[barred] = np.nan
    out, first = [], 0
    for mph, lane, inner in found:
        here = z[first:first + len(lane)]
        steep = np.abs(np.gradient(here)) > np.where(beyond[first:first + len(lane)], SEAM, STEEPEST) * np.hypot(*np.gradient(lane, axis=0).T)
        here = np.where(barred[first:first + len(lane)], np.nan, filled(np.where(steep, np.nan, here), here))
        first += len(lane)
        there = np.r_[False, np.isfinite(here), False]
        for a, b in zip(np.flatnonzero(~there[:-1] & there[1:]), np.flatnonzero(there[:-1] & ~there[1:])):
            if b - a > 1:
                out.append({"mph": mph, "trucks": False, "inner": inner, "points": np.column_stack([lane[a:b], here[a:b]]).ravel().tolist()})
    return out


def signs(line: rg.Line) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(x, y) of the corners where streets meet, of the traffic signals and of the stop signs, from OpenStreetMap
    (fetch_road_signals.py)."""
    met: collections.Counter = collections.Counter()
    for tags, xy in all_ways(line)[0]:
        if tags.get("highway") in STREET_W and tags.get("service") is None and not lifted(tags):
            for i, p in enumerate(np.round(xy, 1).tolist()):
                met[tuple(p)] += 1 if i in (0, len(xy) - 1) else 2
    corners = np.array([p for p, n in met.items() if n > 2]).reshape(-1, 2)
    nodes = json.loads(SIGNALS.read_text())["elements"]
    found = [np.array(oa.way_xy(line, [n for n in nodes if n["tags"].get("highway") == kind])).reshape(-1, 2) for kind in ("traffic_signals", "stop")]
    return corners, *found


def check() -> None:
    east = np.array([[0.0, 0.0], [40.0, 0.0]])
    there, back = directed({"highway": "primary"}, east)
    assert there[0, 0] == 0 and np.allclose(there[:, 1], -BOTH_WAYS_M), "eastbound cars keep to the south side"
    assert back[0, 0] == 40 and np.allclose(back[:, 1], BOTH_WAYS_M), "westbound ones to the north side"
    pair = directed({"highway": "primary", "oneway": "yes"}, east)
    assert len(pair) == 2 and all(lane[0, 0] == 0 for lane in pair), "both lanes of a one-way street go its way"
    assert directed({"highway": "primary", "oneway": "-1"}, east)[0][0, 0] == 40, "and some are drawn backwards"
    assert len(directed({"highway": "primary", "junction": "roundabout"}, east)) == 2, "a roundabout goes one way"
    assert math.isclose(np.hypot(*(there[1] - there[0])), STEP_M)
    for lanes, oneway in ((1, "yes"), (2, "yes"), (3, "yes"), (4, "yes"), (5, "yes"), (4, "no"), (6, "no")):
        tags = {"highway": "secondary", "lanes": str(lanes), "oneway": oneway}
        one_way, _, marked = marked_lanes(tags)
        painted = np.linspace(-marked, marked, lanes + 1)
        assert all(np.isclose(np.abs(painted - at).min(), marked / lanes) for at in lane_middles(tags)), f"a car keeps to the middle of its lane: {tags}"
    z = np.array([5.0, 5.0, np.nan, np.nan, 5.2, 5.2, np.nan, 9.0])
    assert np.allclose(filled(z, z)[2:4], [5.0667, 5.1333], atol=1e-3) and np.isnan(filled(z, z)[6]), "a hole is bridged, a step is not"
    hump = np.where(np.isnan(z), 8.0, z)
    assert np.isnan(filled(z, hump)[2]), "nor does a car drive through a hump that is drawn"
    # on the main streets the cars keep to the middles of the lanes street_corridors.py paints
    frame = rg.Line().frame
    road = {"type": "way", "tags": {"highway": "primary", "lanes": "4", "name": "Test Ave"},
            "geometry": [{"lat": float(a), "lon": float(o)} for o, a in frame.lonlat(np.array([[0.0, 0.0], [200.0, 0.0]]))]}
    fake = type("FakeLine", (), {"frame": frame})
    cars = street_corridors.car_lanes(fake, {"elements": [road]}, None, STEP_M)
    assert len(cars) == 4, "two lanes each way"
    for kind, lane, inner in cars:
        east = lane[-1, 0] > lane[0, 0]
        low, high = (1.5, 2.5) if inner else (4.5, 6.0)
        assert kind == "primary" and np.allclose(lane[:, 1], lane[0, 1], atol=0.01), "along its lane"
        assert (lane[0, 1] < 0) == east and low < abs(lane[0, 1]) < high, f"on the right, the inner one beside the yellow line: {lane[0, 1]:.2f}"
    # a lane comes in from farther out only before it passes a FARTHER_OUT place, so cars going away keep to the reach
    place = FARTHER_OUT[0]
    towards = place + np.outer(np.linspace(-400, 100, 126), [1.0, 0.0])
    early = farther_out(towards)
    assert early[0] is np.False_ and early[np.argmin(np.hypot(*(towards - place).T))] and early.sum() == 76, early.sum()
    away = towards[::-1]
    assert not farther_out(away)[np.argmin(np.hypot(*(away - place).T)) + 1:].any(), "going away, nothing past the place"
    assert not farther_out(towards + [0.0, 50.0]).any(), "and a street that does not pass it is left alone"
    print("street_traffic checks pass")


if __name__ == "__main__":
    check()
