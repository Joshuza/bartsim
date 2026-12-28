"""Where the traffic lights and stop signs stand, for road_traffic.py.

Neither San Francisco, Oakland nor Caltrans publishes where the poles are. OpenStreetMap says which crossings have
lights; here each street that comes to one gets a pole at its far right corner, where California's rules put the
heads a driver must see (California MUTCD 4D.11 to 4D.14,
https://roundabout-tech.github.io/mutcd-docs/ca/part-4d-design-features-of-traffic-control-signals/), on the first
spot beside the lanes that is off the asphalt and clear of buildings and tracks. A stop sign stands at the near
right corner.

Those poles stand where the cars of road_traffic.py stop, on the main streets. The stop signs OpenStreetMap maps on the
side streets (highway=stop, 1219 within 420 m of the open track, against 79 poles placed that way) and the yield
signs (highway=give_way, 59) stood nowhere, so mapped() stands each one the cars' places did not: at the right kerb of its street, facing the
traffic that comes to the corner it guards (or the way its direction tag says).

ASSUMED: San Francisco has short poles at the corners and the other cities arms over the road, but none right beside
or under the track, where an arm would meet the structure.

Reads the near tiles' streets (data/red_line/ground/<tile>_streets.npz).

  tools/lidar/.venv/bin/python pipeline/signal_places.py   checks this file
"""
from __future__ import annotations

from collections.abc import Callable

import numpy as np
import shapely

import json
import sys
from pathlib import Path

import drawn_surfaces as ds
import red_line_ground as rg
import street_traffic
import traffic_clear as tc
from fetch_road_signals import SIGNALS
from open_air_ground import STREET_W, lifted
from street_surfaces import KERB_UP_M, all_ways, near_tiles

KINDS = ("corner", "mast_5", "mast_8", "mast_11", "stop", "yield")  # the models (blender/street_signals.py)
ARMS_M = (5.0, 8.0, 11.0)
ONE_STREET = 0.75         # lanes whose headings have this in common come to a crossing together
BESIDE_M = np.arange(2.2, 16.0, 0.4)  # how far right of the outer lane's middle to look for the kerb
ON_M = (0.0, 2.0, 4.0, 7.0, 10.0)     # and how far on, if the corner has no room
WALL_M = 0.8              # no nearer to a building than this,
TRACK_M = 4.5             # nor to the middle of the track
UNDER_M = 15.0            # this near the track a pole has no arm
SEEN_M = 350.0            # poles further from the open track than this are left out
CITY_S = (0.0, 10700.0)   # where the line is in San Francisco
APART_M = 1.5             # two poles at one corner stand this far from each other
ON_STREET_M = 4.0         # a mapped sign this near a street's middle belongs to that street
CORNER_M = 40.0           # and guards the nearest corner along it within this
COVERED_M = 15.0          # a mapped sign this near a placed stop sign facing its way is that one
FACING_COS = 0.7
DECK_M = 2.0              # a surface this far over a pole is a deck over it (a road bridge leaves 4.3 m or more), not its ground


def place_on(points: np.ndarray, along: np.ndarray, d: float) -> tuple[np.ndarray, np.ndarray]:
    """The point d metres along a lane (n x 4: x, y, z, mph) and the way it heads there."""
    at = lambda m: np.array([np.interp(m, along, points[:, i]) for i in range(2)])  # noqa: E731
    way = at(min(d + 1, along[-1])) - at(max(d - 1, 0))
    return at(d), way / max(np.hypot(*way), 1e-9)


def approaches(lanes: list[dict], crossings: list[dict]) -> list[dict]:
    """The streets that come to each crossing: the lanes side by side, outermost right one first, and their stop."""
    found: list[dict] = []
    for lane in lanes:
        points = np.array(lane["points"]).reshape(-1, 4)
        along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points[:, :3], axis=0), axis=1))]
        for stop in lane.get("stops", []):
            here, way = place_on(points, along, stop["at"])
            lit = crossings[stop["crossing"]]["lights"]
            if not lit and not stop["halt"]:
                continue
            row = {"points": points, "along": along, "here": here, "stop": stop}
            for a in found:
                if a["crossing"] == stop["crossing"] and a["turn"] == stop["turn"] and a["way"] @ way > ONE_STREET:
                    a["lanes"].append(row)
                    break
            else:
                found.append({"crossing": stop["crossing"], "turn": stop["turn"], "lit": lit, "way": way, "lanes": [row]})
    for a in found:
        right = np.array([a["way"][1], -a["way"][0]])
        a["lanes"].sort(key=lambda row: -float(row["here"] @ right))
    return found


def spot(a: dict, free: Callable[[np.ndarray], np.ndarray], drawn: Callable[[np.ndarray], np.ndarray], taken: list[np.ndarray]) -> np.ndarray | None:
    """The first spot for an approach's pole: on from the far corner, or back from the line for a stop sign."""
    outer = a["lanes"][0]
    from_m = outer["stop"]["to"] + 1.0 if a["lit"] else outer["stop"]["at"] - 1.0
    for on in ON_M:
        d = from_m + (on if a["lit"] else -on)
        if not 0 < d < outer["along"][-1]:
            continue
        here, way = place_on(outer["points"], outer["along"], d)
        if not drawn(here[None])[0]:
            continue  # only the ground's picture shows a street here, and poles would stand on bare earth
        spots = here + BESIDE_M[:, None] * np.array([way[1], -way[0]])
        good = free(spots)
        for other in taken:
            good &= np.hypot(*(spots - other).T) > APART_M
        good[:-1] &= good[1:]  # room for the foot
        if good[:-1].any():
            return spots[int(np.argmax(good[:-1]))] + 0.2 * np.array([way[1], -way[0]])
    return None


def arm_for(a: dict, at: np.ndarray) -> str:
    """The pole whose arm ends over the approach's inner lane."""
    reach = abs(float((at - a["lanes"][-1]["here"]) @ np.array([a["way"][1], -a["way"][0]])))
    return f"mast_{min(ARMS_M, key=lambda arm: abs(arm - 0.35 - reach)):.0f}"


def places(lanes: list[dict], crossings: list[dict], free: Callable, drawn: Callable, short: Callable[[np.ndarray], bool]) -> list[dict]:
    """Each pole's x, y, heading, model, crossing and turn. free: which spots have room for a pole; drawn: which are on
    a drawn street; short: whether a pole there has no arm."""
    taken: list[np.ndarray] = []
    out = []
    for a in approaches(lanes, crossings):
        at = spot(a, free, drawn, taken)
        if at is None:
            continue
        taken.append(at)
        kind = "stop" if not a["lit"] else "corner" if short(at) else arm_for(a, at)
        out.append({"at": at, "heading": float(np.degrees(np.arctan2(a["way"][1], a["way"][0]))) % 360, "kind": KINDS.index(kind), "crossing": a["crossing"], "turn": a["turn"]})
    return out


def drawn_tiles(part: str) -> shapely.STRtree:
    """Every triangle the near tiles draw of a part of their streets, the road or the walk, seen from above."""
    tiles = [np.load(p) for n in near_tiles() if (p := rg.OUT / f"{n}_streets.npz").exists()]
    return shapely.STRtree(np.concatenate([np.zeros(0, object), *(shapely.polygons(t[f"{part}_v"][t[f"{part}_t"]][:, :, :2].astype(float)) for t in tiles if len(t[f"{part}_t"]))]))


def on_the_level(roads: np.ndarray, height: Callable[[np.ndarray], np.ndarray]) -> np.ndarray:
    """The road triangles that lie on the ground, not on a deck over it (DECK_M). height: the drawn ground's at n x 2 places."""
    middle = roads.mean(axis=1)
    return roads[np.abs(middle[:, 2] - height(middle[:, :2])) < DECK_M]


def ramp_roads() -> np.ndarray:
    """Every road triangle of the freeway models. A ramp ends on a street, and the lights there stood in its lanes."""
    return np.vstack([np.zeros((0, 3, 3)), *(tri for _, path in tc.models() if Path(path).name.startswith("freeway_")
                                            for material, tri in tc.triangles(path) if material.startswith(tc.ROAD))])


def mapped(signs: np.ndarray, forward: np.ndarray, streets: list[np.ndarray], corners: np.ndarray, placed: list[dict],
           free: Callable[[np.ndarray], np.ndarray], drawn: Callable[[np.ndarray], np.ndarray], kinds: list[str] | None = None) -> list[dict]:
    """A pole for each mapped stop or yield sign (signs, n x 2; kinds, "stop" when not given) that no placed one stands for. forward: +1 or -1 where its
    direction tag says it faces the traffic along or against its street's drawing, 0 where it says nothing; streets:
    the centrelines; corners: where streets meet."""
    if not len(signs) or not streets:
        return []
    lines = [shapely.LineString(xy) for xy in streets]
    tree, corner_tree = shapely.STRtree(lines), shapely.STRtree(shapely.points(corners)) if len(corners) else None
    stops = [(f["at"], np.array([np.cos(np.radians(f["heading"])), np.sin(np.radians(f["heading"]))])) for f in placed if KINDS[f["kind"]] in ("stop", "yield")]
    taken = [f["at"] for f in placed]
    out = []
    for p, sense, kind in zip(signs, forward, kinds or ["stop"] * len(signs)):
        point = shapely.Point(p)
        k = int(tree.nearest(point))
        street = lines[k]
        if street.distance(point) > ON_STREET_M:
            continue
        a = street.project(point)
        tangent = np.array(street.interpolate(min(a + 1, street.length)).coords[0]) - np.array(street.interpolate(max(a - 1, 0)).coords[0])
        tangent /= max(np.hypot(*tangent), 1e-9)
        if sense == 0:
            if corner_tree is None:
                continue
            near = shapely.points(corners[corner_tree.query(point, predicate="dwithin", distance=CORNER_M)])
            ahead = [d for c in near if street.distance(c) < 1.0 and abs(d := street.project(c) - a) > 0.5]  # along the street, to each corner on it
            if not ahead:
                continue
            sense = np.sign(min(ahead, key=abs))
        way = tangent * sense
        if any(np.hypot(*(p - at)) < COVERED_M and way @ toward > FACING_COS for at, toward in stops):
            continue
        if not drawn(p[None])[0]:
            continue  # the street is only in the ground's picture here
        right = np.array([way[1], -way[0]])
        spots = p + BESIDE_M[:, None] * right
        good = free(spots)
        for other in taken:
            good &= np.hypot(*(spots - other).T) > APART_M
        good[:-1] &= good[1:]
        if not good[:-1].any():
            continue
        at = spots[int(np.argmax(good[:-1]))] + 0.2 * right
        taken.append(at)
        stops.append((at, way))
        out.append({"at": at, "heading": float(np.degrees(np.arctan2(way[1], way[0]))) % 360, "kind": KINDS.index(kind), "crossing": -1, "turn": 0})
    return out


MAPPED = {"stop": "stop", "give_way": "yield"}  # OpenStreetMap's highway tag: our model


def mapped_signs(line: rg.Line) -> tuple[np.ndarray, np.ndarray, list[np.ndarray], np.ndarray, list[str]]:
    """OpenStreetMap's stop and yield signs (fetch_road_signals.py) with what their direction tags say, the streets on
    the ground, their corners and each sign's model."""
    nodes = [n for n in json.loads(SIGNALS.read_text())["elements"] if n["tags"].get("highway") in MAPPED]
    xy = np.array(street_traffic.oa.way_xy(line, nodes)).reshape(-1, 2)
    forward = np.array([{"forward": 1, "backward": -1}.get(n["tags"].get("direction", ""), 0) for n in nodes])
    streets = [p for tags, p in all_ways(line)[0] if tags.get("highway") in STREET_W and not tags["highway"].startswith("motorway") and not lifted(tags) and len(p) > 1]
    corners = street_traffic.signs(line)[0]
    return xy, forward, streets, corners, [MAPPED[n["tags"]["highway"]] for n in nodes]


def on_the_ground(line: rg.Line, lanes: list[dict], crossings: list[dict], off_track: Callable[[np.ndarray], np.ndarray]) -> list[list[int]]:
    """The poles near the open track as road_traffic.json has them: x and y in decimetres, z in centimetres, the
    heading in degrees, the model, the crossing and the turn."""
    road, walk, walls = drawn_tiles("road"), drawn_tiles("walk"), street_traffic.buildings()

    def within(tree: shapely.STRtree, p: np.ndarray, reach: float = 0.0) -> np.ndarray:
        hit = np.zeros(len(p), bool)
        hit[tree.query(shapely.points(p), predicate="dwithin", distance=reach)[0]] = True
        return hit

    near = [i for i, c in enumerate(crossings) if off_track(np.array([c["at"][:2]]))[0] < SEEN_M]
    seen = [{**lane, "stops": [s for s in lane.get("stops", []) if s["crossing"] in near]} for lane in lanes]
    ramps = shapely.STRtree(shapely.polygons(on_the_level(ramp_roads(), lambda p: ds.look(p)["height"])[..., :2]))
    free = lambda p: ~within(road, p) & ~within(ramps, p) & ~within(walls, p, WALL_M) & (off_track(p) > TRACK_M)  # noqa: E731
    in_city = lambda p: CITY_S[0] < float(line.measure(p[None])[0][0]) < CITY_S[1]  # noqa: E731
    found = places(seen, crossings, free, lambda p: within(road, p), lambda p: off_track(p[None])[0] < UNDER_M or in_city(p))
    signs, forward, streets, corners, kinds = mapped_signs(line)
    keep = off_track(signs) < SEEN_M if len(signs) else np.zeros(0, bool)
    found += mapped(signs[keep], forward[keep], streets, corners, found, free, lambda p: within(road, p), [k for k, on in zip(kinds, keep) if on])
    if not found:
        return []
    at = np.array([f["at"] for f in found])
    z = street_traffic.drawn_height(np.column_stack([at, np.zeros(len(at))]), np.ones(len(at), bool)) + KERB_UP_M * within(walk, at)
    return settle([[round(f["at"][0] * 10), round(f["at"][1] * 10), round(h * 100), round(f["heading"]), f["kind"], f["crossing"], f["turn"]]
                   for f, h in zip(found, z) if np.isfinite(h)])


def settle(rows: list[list[int]]) -> list[list[int]]:
    """Poles as the game draws them: each foot on the drawn surface under it (drawn_surfaces.look: the
    sidewalk, or the bare ground, not the asphalt's lift), and none on the drawn asphalt. Asphalt or a sidewalk more
    than DECK_M over a pole whose ground is at its foot is a deck over it, and the pole keeps its height there. Ground
    over a foot buries it (a far tile's height where the game draws the far world): that pole goes up onto it."""
    if not rows:
        return rows
    at = np.array(rows, float)
    seen = ds.look(at[:, :2] / 10)
    z = at[:, 2] / 100
    level = (np.abs(seen["height"] - z) < DECK_M) | (seen["ground"] - z > DECK_M)  # NaN: no drawn ground, the height stays
    z = np.where(level, seen["height"], z)
    return [[*r[:2], round(h * 100), *r[3:]] for r, h, road in zip(rows, z, seen["asphalt"] & level) if not road]


def check() -> None:
    def lane(y: float, sign: int) -> dict:
        return {"points": np.array([[-100 * sign, y, 0, 25], [100 * sign, y, 0, 25]], float).ravel().tolist(), "stops": [{"at": 88.0, "to": 108.0, "crossing": 0, "turn": 0, "halt": True}]}

    road = lambda p: np.abs(p[:, 1]) < 6  # noqa: E731
    lanes = [lane(-1.8, 1), lane(-5.0, 1), lane(3.4, -1)]
    got = places(lanes, [{"lights": True}], lambda p: ~road(p), road, lambda p: False)
    assert len(got) == 2, "one pole for the two lanes that come together and one for the other way"
    assert got[0]["at"][0] > 8 and -8 < got[0]["at"][1] < -6, "at the far right corner, just off the asphalt"
    assert KINDS[got[0]["kind"]] == "mast_5" and got[0]["heading"] == 0 and got[1]["heading"] == 180
    signs = places(lanes, [{"lights": False}], lambda p: ~road(p), road, lambda p: False)
    assert KINDS[signs[0]["kind"]] == "stop" and signs[0]["at"][0] < -12, "a stop sign is before the line"
    assert not places(lanes, [{"lights": True}], lambda p: np.zeros(len(p), bool), road, lambda p: False), "no room, no pole"
    east, north = np.array([[-60.0, 0.0], [60.0, 0.0]]), np.array([[50.0, -60.0], [50.0, 60.0]])
    signs = np.array([[40.0, 0.5], [40.0, 0.5], [-30.0, 9.0], [0.0, 0.3]])
    got = mapped(signs, np.array([0, 0, 0, -1]), [east, north], np.array([[50.0, 0.0]]), [], lambda p: ~road(p), road)
    assert len(got) == 2, "the second sign at one place is the first; a sign off every street stands nowhere"
    assert got[0]["heading"] == 0 and -9 < got[0]["at"][1] < -6 and 38 < got[0]["at"][0] < 42, "east toward the corner, at the right kerb"
    assert got[1]["heading"] == 180 and 6 < got[1]["at"][1] < 9, "its direction tag turns it to face the westbound cars"
    assert not mapped(signs[:1], np.zeros(1), [east, north], np.array([[50.0, 0.0]]), [{"at": np.array([40.0, -7.0]), "heading": 0.0, "kind": KINDS.index("stop")}],
                      lambda p: ~road(p), road), "a sign the cars' places already stood is not stood again"
    given = mapped(signs[:1], np.zeros(1), [east, north], np.array([[50.0, 0.0]]), [], lambda p: ~road(p), road, ["yield"])
    assert KINDS[given[0]["kind"]] == "yield", "a give_way node stands a yield sign"
    ramps = np.array([[[0, 0, z], [10, 0, z], [0, 10, z]] for z in (1.0, 6.0)], float)
    assert np.array_equal(on_the_level(ramps, lambda p: np.full(len(p), 0.8)), ramps[:1]), "a ramp's road on the ground keeps poles off, a deck over it does not"
    print("signal_places checks pass")


if __name__ == "__main__":
    if "--settle" in sys.argv:  # settle the poles of a road_traffic.json in place: signal_places.py --settle FILE
        made = Path(sys.argv[sys.argv.index("--settle") + 1])
        traffic = json.loads(made.read_text())
        before = traffic["signals"]
        traffic["signals"] = settle(before)
        was = {tuple(r[:2]): r[2] for r in before}
        moved = sum(was[tuple(r[:2])] != r[2] for r in traffic["signals"])
        made.write_text(json.dumps(traffic, separators=(",", ":")) + "\n")
        print(f"{made}: {len(before)} poles, {len(before) - len(traffic['signals'])} on the asphalt taken out, the heights of {moved} changed")
    else:
        check()
