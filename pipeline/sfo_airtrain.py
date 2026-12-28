"""Where SFO's AirTrain guideway runs and what it is made of, for blender/build_sfo_airtrain.py.

The AirTrain is the airport's people mover. It has two lanes on one concrete deck, and for 300 m it runs right
over BART's tracks, so it fills the top of the cab's window on the way out of SFO.

Sources:
  [OSM]    OpenStreetMap's railway=monorail ways, one per lane (data/open_air/cache/osm_sfo.json, see
           pipeline/sfo_airport.py): where each lane runs.
  [LIDAR]  the USGS 3DEP tiles in data/open_air/red_south and red_millbrae: every height, the deck's width,
           and each cap beam over BART, which stick out past the deck and can be read off the surface.
  [FILM]   BART's "Tunnel Vision", 118 to 134 s: the flat underside, the two-legged frames with round ends.
           Sizes scaled from a frame's width in the lidar (21.5 m).
  [PHOTO]  looked at only, none is used as a texture:
             "BART and SFO AirTrain viaduct, July 2018.jpg" (the frames, the sloping sides, the tower)
             "SFO AirTrain track and viaduct, July 2018.jpg" (running pads, guide beam, parapet)
             "Crossover on SFO Airtrain.jpg" (the raised walkway between the lanes)
             "SFO AirTrain under construction, March 2020.jpg" (the girder from below, round columns)
           all on Wikimedia Commons, File:<name>.
  [ASSUMED] not measured; chosen to look right.

How: the lanes are widened to their edges and joined into decks, so a pair is one deck and a junction closes by
itself. Each lane's running surface follows PROFILE, read off the lidar; the height anywhere on a deck is an
average of the lane points near it.

  tools/lidar/.venv/bin/python pipeline/sfo_airtrain.py
Writes data/open_air/sfo/airtrain.json (stamped).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import shapely
from scipy.ndimage import uniform_filter1d
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point, Polygon

import build_centerline as bc
import open_air_data as oa
import red_line_ground as rg
import sfo_airport as sfo
from open_air_plan import in_station

sys.path.insert(0, str(bc.ROOT / "blender"))
from fresh import loaded_hash, stamp  # noqa: E402
loaded_hash(Path(__file__))

OUT = sfo.OUT / "airtrain.json"
STEP_M = sfo.STEP_M
EDGE_M, WALK_EDGE_M = 2.25, 3.75  # [LIDAR] a lane's centre to the parapet, and to the edge on its walkway's side
WALK_M = (1.9, 3.7)  # [LIDAR] the raised walkway on a lane's left in the way's direction, from its centre
WALK_MIN_M = 0.4  # no narrower strip of walkway is built
PAIR_M = 7.5  # [OSM] the two lanes of one deck lie 4.8 or 6.6 m apart
BLEND_M, NEAR_M = 4.0, 14.0  # how far the lane points around a spot count toward its height
SOFFIT_IN_M, PARAPET_T = 1.1, 0.25  # [FILM] the underside is 9.2 m wide under an 11.5 m deck; [ASSUMED]
GIRDER_DEPTH_M = 1.9  # [FILM] the running surface to the underside
RING_STEP_M = 4.0

# [LIDAR] The running surface along each main lane: (metres along the OSM way, height). Medians of the returns
# within 1.5 m of the lane over every 50 m, less those on trains and on the roofs, garages and terminals over it.
# The deck climbs from 11 m to 25 m to pass over the freeway ramps and BART, and dips to 20 m at the terminals.
PROFILE = {
    93671417: ((0, 22.8), (75, 23.2), (125, 23.6), (175, 24.0), (225, 24.3), (275, 24.7), (325, 24.4), (375, 23.0), (425, 21.1),
               (475, 19.4), (525, 17.6), (575, 16.0), (625, 14.1), (675, 12.6), (725, 11.3), (775, 11.1), (850, 12.1), (1436, 12.1)),
    427295091: ((0, 12.2), (800, 12.1), (930, 11.1), (980, 11.2), (1025, 12.6), (1075, 14.0), (1125, 15.6), (1175, 17.2), (1225, 18.9),
                (1275, 20.7), (1325, 22.6), (1375, 24.3), (1425, 24.9), (1475, 24.5), (1525, 24.1), (1575, 23.8), (1625, 23.2), (1661, 22.9)),
    700618563: ((0, 22.9), (250, 22.6), (555, 22.5)),
    700618564: ((0, 22.4), (250, 22.6), (813, 22.9)),
    700618565: ((0, 22.8), (63, 22.7)),
    1090178811: ((0, 22.7), (271, 22.4)),
    93670218: ((0, 22.6), (130, 22.2), (225, 21.8), (275, 21.1), (325, 20.3), (375, 19.8), (1025, 19.8), (1075, 20.4), (1125, 22.0),
               (1250, 22.3), (1400, 22.6), (1600, 22.8)),
    93671426: ((0, 22.4), (75, 21.6), (125, 20.5), (175, 19.8), (750, 19.8), (825, 20.3), (875, 21.1), (925, 21.9), (1000, 22.4), (1092, 22.4)),
}
SMOOTH_M = 30.0  # takes the corners off the profile

# our BART rail runs 7 to 9 m under the real one near SFO, so at its true height the AirTrain would
# hang far over the cab. Until that is fixed it comes down with the rail. BART_RAIL is the real deck in the lidar
# (our arclength, height), read beside the guideway; what our rail lacks of it is taken off the guideway over
# BART, and eased out toward the station, the freeway ramps and the far end, which stand at their true heights.
# Once our rail is right the difference is nothing and this whole block can go.
BART_RAIL = ((-15400, 16.1), (-15304, 16.5), (-15264, 16.8), (-15150, 17.5), (-15064, 18.2), (-15004, 18.7))
KEEP_UP_M = 0.7  # [ASSUMED] held this much higher, so the caps clear our train outline (sim/test/intrusions.test.js)
EASE_STATION = (-15408.0, -15285.0)  # at its true height at the station's end, all the way down from here on
EASE_FROM_M, EASE_NORTH_M, EASE_SOUTH_M = 14.0, 400.0, 140.0  # metres from our track: where it starts, and how long it takes

# [LIDAR] Cap beams over BART's tracks: x, south and north end (y), top, and the two legs' y. A leg stands a
# cap's half width inside its end. The first is the odd one at the bend, a short cap on the track's north side.
CAPS = (
    (3347.5, -13454.0, -13434.5, 24.6, (-13452.5, -13436.0)),
    (3388.0, -13472.5, -13450.0, 24.3, None),
    (3418.3, -13472.5, -13451.5, 24.1, None),
    (3448.7, -13473.0, -13451.0, 23.9, None),
    (3485.0, -13472.3, -13451.2, 23.5, None),
    (3517.3, -13480.0, -13451.2, 23.3, (-13470.8, -13452.7)),  # [FILM, 122 s] its south end reaches past the leg
    (3552.2, -13472.2, -13450.8, 23.0, None),
    (3585.7, -13472.2, -13450.3, 22.8, None),
    (3620.5, -13480.0, -13439.7, 22.6, None),
    (3656.0, -13473.5, -13437.7, 22.6, None),
)
CAP_HALF_M = 1.5  # [LIDAR] 3 to 3.5 m along the track, with half a cell's blur on each side
LEG_NEARER_M = 0.6  # the real legs stand this much nearer BART's tracks than pipeline/sfo_airport.py lets a guessed column
CAP_ZONE = (3335.0, -13484.0, 3690.0, -13425.0)  # the caps carry the decks in here, so no other columns
# [LIDAR] The concrete tower beside the last frame (stairs or a lift, ASSUMED): x0, y0, x1, y1, top.
TOWER = (3377.0, -13474.0, 3383.0, -13470.5, 26.0)
COLUMN_EVERY_M, COLUMN_MERGE_M = 32.0, 14.0  # [LIDAR] the caps stand 30 to 35 m apart
COLUMN_SLIDE_M = (0, 4, -4, 8, -8, 12, -12)  # tried in turn where a column would stand on a road or a track
LANE_ROAD_M = 3.6
PATHS = ("footway", "path", "steps", "cycleway", "pedestrian", "service")
FLAT_GROUND_M = 2.5  # [ASSUMED] past the tiles; the airfield is within a metre of it

# Standing trains: the OSM way, metres along it to the first car, cars. CX-100 cars run in twos and threes here
# (en.wikipedia.org/wiki/AirTrain_(San_Francisco_International_Airport)).
TRAINS = ((93671417, 8.0, 2), (286832374, 120.0, 2), (411477433, 40.0, 1))
CAR_PITCH_M = 13.4  # a CX-100 is 12.8 m long (en.wikipedia.org/wiki/Innovia_APM_100); the gap is ASSUMED


def normals(xy: np.ndarray) -> np.ndarray:
    """The unit vector to the left at every point of a path."""
    t = np.gradient(xy, axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1), 1e-9)[:, None]
    return np.column_stack([-t[:, 1], t[:, 0]])


def sunk(xy: np.ndarray) -> np.ndarray:
    """How far the guideway comes down with our rail at each point."""
    red = np.array(json.loads((bc.ROOT / "assets" / "sf" / "centerline_red.json").read_text())["points"])
    red = red[red[:, 0] < -14000]
    d, i = cKDTree(red[:, 1:3]).query(xy)
    s, rail = red[i, 0], red[i, 3]
    short = np.maximum(np.interp(s, *np.array(BART_RAIL).T) - rail - KEEP_UP_M, 0)
    side = np.where(xy[:, 1] > red[i, 2], EASE_NORTH_M, EASE_SOUTH_M)
    return short * np.interp(s, EASE_STATION, (0, 1)) * np.clip(1 - (d - EASE_FROM_M) / side, 0, 1)


def lanes(line: rg.Line, data: dict) -> list[dict]:
    """Every lane on a bridge as points STEP_M apart; main lanes come with their height."""
    out = []
    for e in data["elements"]:
        if e["type"] != "way" or e["tags"].get("railway") != "monorail" or e["tags"].get("bridge") != "yes":
            continue
        xy = sfo.resample(oa.way_xy(line, e["geometry"]), STEP_M)
        if len(xy) < 3:
            continue
        way = {"id": e["id"], "main": e["id"] in PROFILE, "xy": xy}
        if way["main"]:
            z = np.interp(np.arange(len(xy)) * STEP_M, *np.array(PROFILE[e["id"]]).T) - sunk(xy)
            way["z"] = uniform_filter1d(z, int(SMOOTH_M / STEP_M), mode="nearest")
        out.append(way)
    return out


class Heights:
    """The decks' running surface anywhere near a lane: the lane points within NEAR_M, the near ones counting most."""

    def __init__(self, ways: list[dict]) -> None:
        known = [w for w in ways if w["main"]]
        self.tree = cKDTree(np.vstack([w["xy"] for w in known]))
        self.z = np.concatenate([w["z"] for w in known])

    def at(self, xy: np.ndarray) -> np.ndarray:
        d, i = self.tree.query(xy, k=24, distance_upper_bound=NEAR_M)
        hit = np.isfinite(d)
        w = np.where(hit, np.exp(-(np.where(hit, d, 0) / BLEND_M) ** 2), 0)
        z = np.append(self.z, 0.0)[i]
        near = self.z[self.tree.query(xy)[1]]
        return np.where(hit.any(axis=1), (w * z).sum(axis=1) / np.maximum(w.sum(axis=1), 1e-12), near)


def partner_m(way: dict, ways: list[dict]) -> np.ndarray:
    """Metres from every point of a main lane to the other main lane on its left (inf without one)."""
    others = [w["xy"] for w in ways if w["main"] and w["id"] != way["id"]]
    xy, n = way["xy"], normals(way["xy"])
    pts = np.vstack(others)
    d, i = cKDTree(pts).query(xy)
    across = ((pts[i] - xy) * n).sum(axis=1)
    return np.where((d < PAIR_M) & (across > 0.8 * d) & (d > 3.0), d, np.inf)


def fittings(way: dict, ways: list[dict]) -> dict:
    """The walkway's two edges at each point, or none where another lane crosses it, and where it has a railing."""
    if not way["main"]:
        return {"walk": [None] * len(way["xy"]), "rail": [False] * len(way["xy"])}
    d = partner_m(way, ways)
    outer = np.minimum(WALK_M[1], d / 2)
    middle = way["xy"] + normals(way["xy"]) * 0.5 * (WALK_M[0] + outer)[:, None]
    rest = np.vstack([w["xy"] for w in ways if w["id"] != way["id"]])
    clear = (cKDTree(rest).query(middle)[0] > 2.0) & (outer - WALK_M[0] >= WALK_MIN_M)
    walk = [[WALK_M[0], round(float(o), 2)] if c else None for o, c in zip(outer, clear)]
    return {"walk": walk, "rail": (clear & ~np.isfinite(d)).tolist()}


def deck_shapes(ways: list[dict]) -> list[Polygon]:
    """The decks seen from above: every lane widened to its edges, then joined."""
    parts = []
    for w in ways:
        path = LineString(w["xy"])
        wide = WALK_EDGE_M if w["main"] else EDGE_M
        parts += [path.buffer(wide, single_sided=True), path.buffer(-EDGE_M, single_sided=True)]
    joined = shapely.union_all(parts).buffer(1.0, join_style="mitre").buffer(-1.0, join_style="mitre")
    shapes = joined.geoms if joined.geom_type == "MultiPolygon" else [joined]
    return [Polygon(s.exterior, [h for h in s.interiors if Polygon(h).area > 8.0]).simplify(0.04) for s in shapes if s.area > 20]


def rings(shape: shapely.Geometry, heights: Heights) -> list[list]:
    """Every outline of a shape as [x, y, running surface], a point at least each RING_STEP_M."""
    out = []
    for part in (shape.geoms if hasattr(shape, "geoms") else [shape]):
        for ring in [part.exterior, *part.interiors] if not part.is_empty else []:
            xy = np.array(ring.segmentize(RING_STEP_M).coords)[:-1]
            out.append(np.round(np.column_stack([xy, heights.at(xy)]), 3).tolist())
    return out


def roads(line: rg.Line, reach: shapely.Geometry) -> shapely.Geometry:
    """The streets and freeway decks near the guideway, a column's width wider on each side."""
    found = {}
    for source in (sfo.CACHE, *(oa.CACHE / f"osm_{stretch}.json" for stretch in sfo.STRETCHES)):
        for e in json.loads(source.read_text())["elements"]:
            kind = e.get("tags", {}).get("highway")
            if e["type"] == "way" and kind and kind not in PATHS and len(e.get("geometry") or []) >= 2:
                found[e["id"]] = e
    out = []
    for e in found.values():
        way, lanes = LineString(oa.way_xy(line, e["geometry"])), e["tags"].get("lanes", "")
        if way.intersects(reach):
            out.append(way.buffer((int(lanes) if lanes.isdigit() else 2) * LANE_ROAD_M / 2 + 1.5))
    return shapely.union_all(out)


def columns(line: rg.Line, ways: list[dict], heights: Heights, lidar: sfo.Lidar, covers: shapely.Geometry, keep_out: shapely.Geometry) -> list[list[float]]:
    """x, y, ground and running surface of the single columns away from BART, one under the middle of the deck."""
    out: list[list[float]] = []
    reach = int(COLUMN_EVERY_M / STEP_M)
    for w in (w for w in ways if w["main"]):
        xy, n, d = w["xy"], normals(w["xy"]), partner_m(w, ways)
        mid = xy + n * np.where(np.isfinite(d), d / 2, 0.5 * (WALK_EDGE_M - EDGE_M))[:, None]
        for k in range(reach // 2, len(xy), reach):
            for slide in COLUMN_SLIDE_M:
                j = k + int(slide / STEP_M)
                if not 0 <= j < len(xy):
                    continue
                p = mid[j]
                zone = CAP_ZONE[0] < p[0] < CAP_ZONE[2] and CAP_ZONE[1] < p[1] < CAP_ZONE[3]
                if zone or in_station(line, p[None]).any() or any(np.hypot(*(p - c[:2])) < COLUMN_MERGE_M for c in out):
                    break
                if covers.contains(Point(p)) or keep_out.contains(Point(p)):
                    continue
                g = lidar.at(p[None], ground=True)[0]
                out.append([*np.round(p, 2).tolist(), round(float(g if np.isfinite(g) else FLAT_GROUND_M), 2), round(float(heights.at(p[None])[0]), 2)])
                break
    return out


def frames(lidar: sfo.Lidar, beds: shapely.Geometry) -> list[dict]:
    """The caps over BART with their legs, and the ground each leg stands on."""
    out = []
    for x, y0, y1, top, legs in CAPS:
        top = round(top - float(sunk(np.array([[x, 0.5 * (y0 + y1)]]))[0]), 2)
        feet = []
        for y in legs or (y0 + CAP_HALF_M, y1 - CAP_HALF_M):
            assert not beds.contains(Point(x, y)), f"the leg at x {x:.0f}, y {y:.0f} stands in the way of BART's trains"
            g = lidar.at(np.array([[x, y]]), ground=True)[0]
            feet.append([y, round(float(g if np.isfinite(g) else FLAT_GROUND_M), 2)])
        out.append({"x": x, "y0": y0, "y1": y1, "top": top, "legs": feet})
    return out


def trains(ways: list[dict]) -> list[list[float]]:
    """x, y, running surface, heading (radians from east) and climb of every standing car."""
    by_id, out = {w["id"]: w for w in ways}, []
    for way, at, cars in TRAINS:
        w = by_id[way]
        path = LineString(np.column_stack([w["xy"], w["z"]]))
        for k in range(cars):
            a, b, c = (np.array(path.interpolate(at + CAR_PITCH_M * k + d).coords[0]) for d in (2.0, 6.4, 10.8))
            out.append([*np.round(b, 3).tolist(), round(float(np.arctan2(c[1] - a[1], c[0] - a[0])), 4),
                        round(float((c[2] - a[2]) / np.hypot(*(c - a)[:2])), 4)])
    return out


def plan(line: rg.Line, data: dict) -> dict:
    c, r = sfo.centre(line), sfo.REACH_M + 700
    lidar = sfo.Lidar((c[0] - r, c[1] - r, c[0] + r, c[1] + r))
    blocks = [Polygon(oa.way_xy(line, e["geometry"])).buffer(0) for e in data["elements"]
              if e["type"] == "way" and "building" in e["tags"] and len(e.get("geometry", [])) >= 4]
    covers, beds = shapely.union_all(blocks), sfo.track_beds(line)
    ways = lanes(line, data)
    heights = Heights(ways)
    ways = [{**w, "z": heights.at(w["xy"])} for w in ways]
    shapes = deck_shapes(ways)
    decks = [{"outline": rings(p, heights), "inner": rings(p.buffer(-PARAPET_T, join_style="mitre"), heights),
              "soffit": rings(p.buffer(-SOFFIT_IN_M, join_style="mitre"), heights)} for p in shapes]
    posts = columns(line, ways, heights, lidar, covers, shapely.union_all([beds, roads(line, shapely.union_all(shapes).buffer(20))]))
    x0, y0, x1, y1, top = TOWER
    top -= float(sunk(np.array([[x0, y1]]))[0])
    foot = lidar.at(np.array([[x0 - 3, y0 - 3]]), ground=True)[0]
    s = line.measure(np.vstack([w["xy"] for w in ways]))[0]
    bc.log(f"  airtrain: {len(ways)} lanes, {sum(len(w['xy']) for w in ways) * STEP_M / 1000:.1f} km, {len(decks)} decks, "
           f"{len(posts)} single columns, {len(CAPS)} caps")
    return {"decks": decks, "columns": posts, "frames": frames(lidar, beds.buffer(-LEG_NEARER_M)), "tower": [x0, y0, x1, y1, round(float(foot), 2), round(top, 2)],
            "lanes": [{"id": w["id"], "xyz": np.round(np.column_stack([w["xy"], w["z"]]), 3).tolist(), **fittings(w, ways)} for w in ways],
            "trains": trains(ways), "girder_depth": GIRDER_DEPTH_M, "cap_half": CAP_HALF_M,
            "s0": round(float(s.min()), 1), "s1": round(float(s.max()), 1)}


def check() -> None:
    east = np.column_stack([np.arange(0, 60, 2.0), np.zeros(30)])
    a = {"id": 1, "main": True, "xy": east, "z": np.full(30, 20.0)}
    b = {"id": 2, "main": True, "xy": east[::-1] + [0, 6.6], "z": np.full(30, 20.2)}
    assert np.allclose(partner_m(a, [a, b]), 6.6) and np.allclose(partner_m(b, [a, b]), 6.6), "each lane finds the other on its left"
    (deck,) = deck_shapes([a, b])
    assert abs((deck.bounds[3] - deck.bounds[1]) - (6.6 + 2 * EDGE_M)) < 0.1, "two lanes make one deck, 11.1 m wide"
    assert np.isinf(partner_m({**a, "xy": east[::-1]}, [a, b])).all(), "a lane with nothing on its left is alone"
    for way, profile in PROFILE.items():
        at, z = np.array(profile).T
        assert np.abs(np.diff(z) / np.diff(at)).max() < 0.05, f"way {way} climbs no steeper than 1 in 20"
    assert 20.0 < Heights([a, b]).at(np.array([[30.0, 3.3]]))[0] < 20.2, "the middle lies between the lanes"


def main() -> None:
    check()
    line = rg.Line()
    result = plan(line, json.loads(sfo.CACHE.read_text()))
    OUT.write_text(json.dumps(result) + "\n")
    stamp(OUT, Path(__file__), result["s0"], result["s1"])
    bc.log(f"  wrote {OUT} (s {result['s0']:.0f} to {result['s1']:.0f})")


if __name__ == "__main__":
    main()
