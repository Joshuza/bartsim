"""The ordinary street and foot bridges beside open track, and the ends of the streets that reach them.

The freeway script (open_air_freeway.py) drew only motorways, so every other street OpenStreetMap tags
as a bridge had no deck: about 100 of them along the Red Line, among them Millbrae Avenue, Northgate
Avenue and SFO's ramps. The ground tiles leave a bridge out, as they should, so the street
stopped at the gap, or ran down the ground's slope to the rails.

open_air_freeway.py calls this for four things:
  section()     how wide a bridge is, which road picture it takes and how deep its girders are
  approaches()  the street on each side of a bridge, from its abutment to where the drawn ground comes
                up to it. Beside open track the ground tiles slope the ground down to the track bed
                (red_line_ground.Line.shape), so the last few metres of street before a bridge stood
                in the air. The build puts walls under them.
  street_texture()  one square of a street bridge's road
  textures()    all the pictures of the roads, the freeways' lanes among them, saved under data/open_air/tex

Sources: street widths are open_air_ground.STREET_W, so a deck meets the street painted on the ground.
Girder depths are ASSUMED typical sizes: about a twentieth of a 25 m span for streets.

Imported by open_air_freeway.py, freeway_in_sight.py and far_world_streets.py. Its checks:
tools/lidar/.venv/bin/python pipeline/street_bridges.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import shapely

import open_air_data as oa
from open_air_ground import SIDEWALK_ON, STREET_W

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "blender"))
import procedural_textures as pt  # noqa: E402

WALKS = {"footway", "path", "cycleway", "pedestrian"}
FOOT_W_M = 3.0  # ASSUMED: a 10 ft path between its railings
LANE_M, KERB_M = 3.6576, 0.6  # a 12 ft lane; what a one-way bridge has outside its lanes on each side (ASSUMED)
DECK_SIDEWALK_M = 1.8  # ASSUMED: 6 ft
STREET_DEPTH_M, FOOT_DEPTH_M = 1.3, 0.6
LAYER_UP_M = 8.0  # ASSUMED: a street deck stands at most this far over its ends' ground per OSM layer
LANDED_M, APPROACH_M = 0.3, 400.0  # an approach ends where the drawn ground is this close under it, or after this far
STRAIGHT_COS = 0.5  # the street goes on from its bridge within 60 degrees
CONCRETE, ASPHALT = (158, 157, 152), (58, 59, 58)  # open_air_ground.CABCAM's asphalt
WHITE, YELLOW = (190, 188, 180), (196, 158, 52)  # ASSUMED: worn traffic paint
# Caltrans Highway Design Manual (as blender/above_ground_freeway.py): 10 ft outside and 5 ft inside shoulders.
# Lines 6 in wide and lane line dashes 10 ft long (MUTCD section 3A.06: normal lines 4 to 6 in, broken lines
# 10 ft segments with 30 ft gaps).
OUTSIDE_M, INSIDE_M, LINE_M, DASH_M = 3.048, 1.524, 0.1524, 3.048
TEX, BANK = oa.OUT / "tex" / "freeway_concrete.jpg", oa.OUT / "tex" / "freeway_bank.jpg"
# The planted banks beside a road (blender/build_open_air_freeway.py side_walls): linear albedos of scrub and of
# the dry soil between, as the near ground's green and dry come out in the sim (open_air_ground.CABCAM). ASSUMED.
SCRUB, SOIL, BANK_TEX_M = (0.055, 0.075, 0.032), (0.20, 0.16, 0.10), 8.0


def raised(way: dict, ways: list[dict]) -> bool:
    """A street that OpenStreetMap puts on a layer over the ground without calling it a bridge, at a bridge's end (22nd Street by Richmond)."""
    tags = way["tags"]
    if tags["highway"] not in STREET_W or tags["highway"] == "service" or tags.get("layer", "0") not in ("1", "2", "3") or {"bridge", "tunnel", "covered"} & set(tags):
        return False
    ends = {(way["geometry"][k]["lat"], way["geometry"][k]["lon"]) for k in (0, -1)}
    return any(bridged(w["tags"]) and (p["lat"], p["lon"]) in ends for w in ways for p in (w["geometry"][0], w["geometry"][-1]))


def bridged(tags: dict) -> bool:
    """A street or a path on a bridge (motorways are open_air_freeway.py's own)."""
    kind = tags.get("highway", "")
    return (tags.get("bridge", "no") != "no" and not kind.startswith("motorway") and (kind in STREET_W or kind in WALKS)
            and tags.get("indoor", "no") == "no" and tags.get("covered", "no") == "no")


def section(tags: dict) -> dict:
    """{lanes, width, road, depth}: road names the picture (freeway_road_<road>.jpg)."""
    kind = tags["highway"]
    if kind in WALKS:
        return {"lanes": 1, "width": FOOT_W_M, "road": "foot", "depth": FOOT_DEPTH_M}
    one_way = tags.get("oneway", "no") in ("yes", "1", "-1")
    tagged = int(tags["lanes"]) if str(tags.get("lanes", "")).isdigit() else 0
    kerbs = max(tagged * LANE_M + 2 * KERB_M, 0 if tagged and one_way else STREET_W[kind])
    lanes = tagged or max(1, round(kerbs / 5.0))
    walk = DECK_SIDEWALK_M if kind in SIDEWALK_ON and not one_way else 0.0
    width = kerbs + 2 * walk
    return {"lanes": lanes, "width": round(width, 2), "depth": STREET_DEPTH_M,
            "road": f"street_{lanes}_{'one' if one_way else 'two'}_{round(width * 10)}_{round(walk * 10)}"}


def next_way(end: tuple[float, float], heading: np.ndarray, ways: list[dict], node_xy, least: float = STRAIGHT_COS) -> tuple[list, np.ndarray] | None:
    """The street that goes straight on from a bridge's end, starting there: its nodes and their points."""
    best, found = least, None
    for w in ways:
        g = [(p["lat"], p["lon"]) for p in w["geometry"]]
        if end not in g:
            continue
        k = g.index(end)
        for run in (g[k:], g[k::-1]):
            if len(run) < 2:
                continue
            xy = node_xy(run)
            v = xy[1] - xy[0]
            cos = float(v @ heading) / max(float(np.hypot(*v)), 1e-9)
            if cos > best:
                best, found = cos, (run, xy)
    return found


def approach_line(way: dict, at_end: bool, ways: list[dict], node_xy) -> np.ndarray | None:
    """The street from one end of a bridge way outwards, up to APPROACH_M long, through as many ways as it takes."""
    g = [(p["lat"], p["lon"]) for p in way["geometry"]]
    g = g if at_end else g[::-1]
    xy = node_xy(g[-2:])
    end, heading = g[-1], (xy[1] - xy[0]) / max(float(np.hypot(*(xy[1] - xy[0]))), 1e-9)
    out, length = [xy[1]], 0.0
    while length < APPROACH_M:
        step = next_way(end, heading, ways, node_xy, STRAIGHT_COS if length == 0 else 0.0)  # later corners may be up to square
        if step is None:
            break
        run, pts = step
        out += list(pts[1:])
        length += float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())
        v = pts[-1] - pts[-2]
        end, heading = run[-1], v / max(float(np.hypot(*v)), 1e-9)
    return np.array(out) if len(out) > 1 else None


def landed(road: np.ndarray, drawn: np.ndarray) -> int:
    """How many samples of an approach stand over the drawn ground, with the one where it lands (0: it needs none)."""
    low = np.flatnonzero(road - drawn <= LANDED_M)
    n = int(low[0]) if len(low) else len(road)
    return 0 if n == 0 else min(n + 1, len(road))


def split(over: np.ndarray) -> list[tuple[int, int, bool]]:
    """[(first, end, over the bed)] of an approach's runs. A deck takes one sample of the ground on each
    side, so no gap opens and no wall stands on the bed."""
    cuts = np.r_[0, np.flatnonzero(np.diff(over.astype(int))) + 1, len(over)]
    runs = [(max(int(a) - int(over[a]), 0), min(int(b) + int(over[a]), len(over)), bool(over[a])) for a, b in zip(cuts[:-1], cuts[1:]) if b > a]
    return [r for r in runs if r[1] - r[0] >= 2]


def loose(way: dict, ways: list[dict]) -> bool:
    """A bridge that would hang alone: a service road or a path with an end that meets no other way (a garage's
    own decks by Colma), or a path between two floors of a terminal. A sidewalk drawn as a bridge of its own is
    left out too, since the street's deck beside it has its sidewalks."""
    tags = way["tags"]
    if tags["highway"] in WALKS and tags.get("footway") in ("sidewalk", "crossing"):
        return True
    if tags["highway"] not in {"service", *WALKS}:
        return False
    inside = lambda t: t.get("footway") == "sidewalk" or (t.get("bridge", "no") == "no" and t.get("layer", "0") not in ("0", ""))  # noqa: E731
    others = {(p["lat"], p["lon"]) for w in ways if w["id"] != way["id"] and not (tags["highway"] in WALKS and inside(w["tags"])) for p in w["geometry"]}
    return any((way["geometry"][k]["lat"], way["geometry"][k]["lon"]) not in others for k in (0, -1))


def sidewalk(path: np.ndarray, half: float, decks: list[tuple[np.ndarray, float]]) -> bool:
    """Whether a path's bridge, half wide to each side, lies along street bridges (centre line, half width) all the way. It is
    the street's sidewalk then, mapped as a path of its own, and the street's deck has it already (by Richmond, s 41230)."""
    wide = shapely.union_all([shapely.buffer(shapely.LineString(xy), w + half) for xy, w in decks])
    return bool(shapely.contains(wide, shapely.points(path)).all())


def street_texture(road: str, px_m: int = 32) -> np.ndarray:
    """One square of a street bridge's road, as wide as the bridge (rows from its left edge to its right, as
    open_air_freeway.road_texture): asphalt between concrete sidewalks, a double yellow line in the middle
    of a two-way street, dashed white lines between lanes. A footbridge is all concrete."""
    if road == "foot":
        n = round(FOOT_W_M * px_m)
        return np.ones((n, n, 3)) * pt.linear(CONCRETE) * (1 + 0.05 * pt.mottle(n, n, px_m, 5, scales_m=(1.5, 0.4, 0.1)))[..., None]
    _, lanes, ways, width, walk = road.split("_")
    lanes, width, walk = int(lanes), int(width) / 10, int(walk) / 10
    n = round(width * px_m)
    img = np.ones((n, n, 3)) * pt.linear(ASPHALT)
    img[:round(walk * px_m)] = pt.linear(CONCRETE)
    img[n - round(walk * px_m):] = pt.linear(CONCRETE)
    img *= (1 + 0.06 * pt.mottle(n, n, px_m, 11 + lanes, scales_m=(4.0, 0.8, 0.1)))[..., None]
    lane, px = (width - 2 * walk) / lanes, max(1, round(0.1 * px_m))
    for k in range(1, lanes):
        r = round((walk + k * lane) * px_m)
        if ways == "two" and k == lanes // 2:
            img[r - 2 * px:r - px] = img[r + px:r + 2 * px] = pt.linear(YELLOW)
        else:
            img[r:r + px, :round(3.05 * px_m)] = pt.linear(WHITE)
    return img


def road_texture(lanes: int, px_m: int = 32, colour: tuple = ASPHALT) -> np.ndarray:
    """One square of a carriageway's road, as wide as the road and as long: asphalt with grain, a
    solid white edge line on the right, a solid yellow one on the left, and a dashed white line
    between lanes, one dash per square (the Caltrans cycle is 40 ft; the square is about 15 m).
    Rows run from the left edge (top) to the right edge (bottom), so the builder's sweep, whose
    texture v grows from the right edge leftwards, lays it the right way round."""
    w = lanes * LANE_M + OUTSIDE_M + INSIDE_M
    n = round(w * px_m)
    img = np.ones((n, n, 3)) * pt.linear(colour)  # concrete for I-280 beside Glen Park (above_ground_textures.py)
    img *= (1 + 0.06 * pt.mottle(n, n, px_m, 7 + lanes, scales_m=(4.0, 0.8, 0.1)))[..., None]
    row = lambda m: n - 1 - int(m * px_m)  # noqa: E731  (metres from the right edge to an image row)
    line_px = max(1, round(LINE_M * px_m))
    img[row(OUTSIDE_M):row(OUTSIDE_M) + line_px] = pt.linear(WHITE)
    img[row(w - INSIDE_M):row(w - INSIDE_M) + line_px] = pt.linear(YELLOW)
    for k in range(1, lanes):
        r = row(OUTSIDE_M + k * LANE_M)
        img[r:r + line_px, :round(DASH_M * px_m)] = pt.linear(WHITE)
    return img


def textures(roads: set[str]) -> None:
    """The freeway's concrete (a 4 m square, repeating) and one road square per kind of road."""
    pt.save(pt.concrete((4.0, 4.0), 128, pt.linear(CONCRETE), seed=880, streaks=0.05), TEX)
    n = round(BANK_TEX_M * 64)
    plants = np.clip(0.75 + 0.45 * pt.mottle(n, n, 64, 881, scales_m=(0.9, 0.3, 0.1)), 0, 1)[..., None]
    grain = 1 + 0.25 * pt.mottle(n, n, 64, 882, scales_m=(0.25, 0.08, 0.03))[..., None]
    pt.save(np.clip((np.array(SOIL) * (1 - plants) + np.array(SCRUB) * plants) * grain, 0.005, 1), BANK)
    for road in sorted(roads):
        pt.save(road_texture(int(road)) if road.isdigit() else street_texture(road), TEX.parent / f"freeway_road_{road}.jpg")


def check() -> None:
    """A bridge's street goes straight on, not round the corner, and its approach ends where the ground meets it."""
    node_xy = lambda g: np.array([(lon, lat) for lat, lon in g], float)  # noqa: E731
    way = lambda *p: {"geometry": [{"lat": y, "lon": x} for x, y in p]}  # noqa: E731
    bridge, ahead, side = way((0, 0), (30, 0)), way((90, 5), (60, 0), (30, 0)), way((30, 0), (30, 50))
    line = approach_line(bridge, True, [side, ahead], node_xy)
    assert line[0].tolist() == [30, 0] and line[-1].tolist() == [90, 5], line
    assert approach_line(bridge, False, [side, ahead], node_xy) is None, "nothing goes on from the other end"
    assert landed(np.full(5, 10.0), np.array([4.0, 6.0, 8.0, 9.9, 10.0])) == 4 and landed(np.full(3, 10.0), np.full(3, 10.0)) == 0
    assert split(np.array([True, True, False, False])) == [(0, 3, True), (2, 4, False)] and split(np.zeros(0, bool)) == []
    east = np.column_stack([np.arange(0, 60, 5.0), np.zeros(12)])
    assert sidewalk(east[2:-2] + (0, 6.5), 1.5, [(east, 6.0)]) and not sidewalk(east[:, ::-1], 1.5, [(east, 6.0)]), "a path along a street bridge, and one across it"
    assert bridged({"highway": "residential", "bridge": "yes"}) and not bridged({"highway": "motorway_link", "bridge": "yes"})
    assert section({"highway": "primary", "lanes": "3", "oneway": "yes"})["width"] == round(3 * LANE_M + 2 * KERB_M, 2)
    road = section({"highway": "residential", "bridge": "yes"})
    for name in (road["road"], "foot"):
        img = street_texture(name)
        assert img.shape[0] == img.shape[1] and np.isfinite(img).all()
    image = road_texture(3)
    assert image.shape[0] == round(15.54 * 32) and image[-1 - int(OUTSIDE_M * 32), 0].mean() > image[0, 0].mean() * 2, "edge line"


if __name__ == "__main__":
    check()
    print("street_bridges checks pass")
