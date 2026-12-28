"""Lays out SFO's aprons beside the BART station: the concrete's joints, the painted lines, the bridges to
the aircraft and the aircraft themselves, for blender/landmarks_west_sfo_apron.py.

  nice -n 15 uv run --no-project --with duckdb --with numpy --with scipy --with shapely --with pillow python pipeline/sfo_apron.py
Reads  data/open_air/cache/osm_sfo.json (OpenStreetMap: aprons, taxiways, stands with their lead-in lines, jet bridges and
       terminals), the airfield's paving (data/airfield/plan.npz, pipeline/airfield.py), the ground the sim draws beside it
       (data/red_line/ground/*.npz) and assets/sf/centerline_red.json.
Writes data/landmarks/sites_apron.json, in the layout of landmark_sites.py: sfo_apron with "strips" ([four corners (x, y, z)], paint)
       and "bridges" ([[x, y], ...], ground z), and sfo_aircraft with "aircraft" (nose x, y, ground z between the
       main wheels, heading in degrees, kind, paint, and how the ground rises there: to the nose and to the left, in metres per metre).
Which stands are taken, by what and in which colours is ASSUMED: the aerial shows about two in three taken.
"""
import json
import math

import numpy as np
import shapely
from scipy.interpolate import LinearNDInterpolator
from shapely.geometry import LineString, Point, Polygon

import landmark_sites as sites

NEAR_TILES = ("near_s-15648", "near_s-15500", "near_s-15000")
LINES_M, STANDS_M = 330.0, 560.0  # how far from the track the paint and the aircraft go
SLAB_M = 6.1  # between joints, 20 ft (ASSUMED; the aerial shows panels of about this size)
STEP_M = 10.0  # the ground's own cells, so a line follows them
WIDTH = {"joint": 0.14, "taxi": 0.3, "stand": 0.3}  # the yellow lines are 12 in wide, easier to see than the usual 6 (ASSUMED)
TAKEN = 0.68
# Length and wingspan in metres: Boeing's 777-300ER and Airbus's A320 pages.
KINDS = {"wide": (73.9, 64.8), "narrow": (37.6, 35.8)}
# The left side's boarding doors: how far behind the nose, how high the sill is, and half the body's width (ASSUMED from
# the two makers' drawings: the door behind the cockpit, and on the long one a second before the wing).
DOORS = {"wide": ((6.2, 17.6), 4.7, 3.1), "narrow": ((5.0,), 3.4, 1.975)}
CAB_OUT = 1.6  # from the hull to the middle of the bridge's cab, which is 4.2 m square and touches the door
REACH_M = 18.0  # a bridge swings and stretches this far from where the map has its end (ASSUMED)
WHEELS = (0.08, 0.53, 1.7)  # the nose wheel and the main wheels, in lengths behind the nose, and how far out, in half bodies (airliner() in the builder)
CLEAR_M = 3.5  # between a wingtip and the next aircraft


def local_ways(kind: str) -> list[tuple[dict, np.ndarray]]:
    elements = json.loads((sites.ROOT / "data/open_air/cache/osm_sfo.json").read_text())["elements"]
    return [(e["tags"], np.array([sites.local(g["lat"], g["lon"]) for g in e["geometry"]])) for e in elements
            if e.get("tags", {}).get("aeroway") == kind and len(e.get("geometry") or []) > 1]


def ground():
    """Height of the drawn ground at points: the airfield's paving, and the near tiles where it has none."""
    tiles = []
    for path, part in (("airfield/plan", "paving_v"), *((f"red_line/ground/{name}", "verts") for name in NEAR_TILES)):
        verts = np.load(sites.ROOT / f"data/{path}.npz")[part]
        verts = verts[(verts[:, 0] > 2500) & (verts[:, 0] < 5200) & (verts[:, 1] > -14500) & (verts[:, 1] < -12000)]
        tiles.append(LinearNDInterpolator(verts[:, :2], verts[:, 2]))

    def at(p) -> np.ndarray:
        p = np.atleast_2d(p)
        z = np.full(len(p), np.nan)
        for tile in tiles:
            z = np.where(np.isnan(z), tile(p), z)
        return z
    return at


def strips(line: LineString, width: float, paint: str, height) -> list:
    """A painted line cut into short flat pieces that follow the ground."""
    out = []
    for part in getattr(line, "geoms", [line]):
        if part.geom_type != "LineString" or part.length < 1:
            continue
        steps = np.unique(np.r_[np.linspace(0, part.length, max(2, math.ceil(part.length / STEP_M) + 1)), [part.project(Point(c)) for c in part.coords]])
        p = shapely.get_coordinates(shapely.line_interpolate_point(part, steps))
        keep = np.r_[True, np.linalg.norm(np.diff(p, axis=0), axis=1) > 0.2]
        p = p[keep]
        if len(p) < 2:
            continue
        along = np.gradient(p, axis=0)
        along /= np.linalg.norm(along, axis=1)[:, None]
        side = np.column_stack([-along[:, 1], along[:, 0]]) * width / 2
        left, right = p + side, p - side
        zl, zr = height(left), height(right)
        for k in range(len(p) - 1):
            corners = [(*right[k], zr[k]), (*right[k + 1], zr[k + 1]), (*left[k + 1], zl[k + 1]), (*left[k], zl[k])]
            if np.isfinite(corners).all():
                out.append([np.round(corners, 2).tolist(), paint])
    return out


def joints(apron: Polygon) -> shapely.Geometry:
    """The grid of joints between an apron's slabs, square to its longest side."""
    ring = np.array(apron.minimum_rotated_rectangle.exterior.coords)
    d = max((b - a for a, b in zip(ring, ring[1:])), key=np.linalg.norm)
    turn, middle = math.degrees(math.atan2(d[1], d[0])), apron.centroid
    flat = shapely.affinity.rotate(apron, -turn, middle)
    x0, y0, x1, y1 = flat.bounds
    grid = [LineString([(x, y0), (x, y1)]) for x in np.arange(x0 + SLAB_M, x1, SLAB_M)] + [LineString([(x0, y), (x1, y)]) for y in np.arange(y0 + SLAB_M, y1, SLAB_M)]
    return shapely.affinity.rotate(shapely.MultiLineString(grid).intersection(flat), turn, middle)


def shadow(nose: np.ndarray, d: np.ndarray, kind: str) -> Polygon:
    """An aircraft's outline from above, with room to spare round it."""
    long, span = KINDS[kind]
    n = np.array([-d[1], d[0]])
    wing = [nose - d * long * a + n * b * span / 2 for a, b in ((0.0, 0.05), (0.34, 0.05), (0.56, 1.0), (0.62, 1.0), (0.60, 0.1), (0.9, 0.35), (1.0, 0.35), (1.0, -0.35), (0.9, -0.35), (0.60, -0.1),
                                                                    (0.62, -1.0), (0.56, -1.0), (0.34, -0.05), (0.0, -0.05))]
    return Polygon(wing).buffer(0).buffer(CLEAR_M)


def to_the_building(xy: np.ndarray, walls) -> np.ndarray:
    """A line turned so that its end nearest the terminals comes last. The map has them both ways round."""
    return xy[::-1] if walls.distance(Point(xy[0])) < walls.distance(Point(xy[-1])) else xy


def halls() -> list[tuple[dict, Polygon]]:
    return [(tags, Polygon(xy).buffer(0)) for tags, xy in local_ways("terminal") if len(xy) > 3]


def standing(nose: np.ndarray, d: np.ndarray, kind: str, height) -> tuple[float, float, float]:
    """(the ground between the main wheels, its rise to the nose, its rise to the left), so that all three wheels stand on it."""
    front, main, out = WHEELS[0] * KINDS[kind][0], WHEELS[1] * KINDS[kind][0], WHEELS[2] * DOORS[kind][2]
    left = np.array([-d[1], d[0]])
    z_nose, z_left, z_right = height(np.array([nose - d * front, nose - d * main + left * out, nose - d * main - left * out]))
    z = (z_left + z_right) / 2
    return round(float(z), 2), round(float((z_nose - z) / (main - front)), 4), round(float((z_left - z_right) / (2 * out)), 4)


def aircraft(track: LineString, height, rng: np.random.Generator) -> list[list]:
    """An airliner on some of the stands, nose to the terminal, where it has room."""
    terminals = halls()
    walls = shapely.union_all([h for _, h in terminals])
    shapely.prepare(walls)
    stands = []
    for _, xy in local_ways("parking_position"):
        xy = to_the_building(xy, walls)
        line = LineString(xy)
        if line.distance(track) > STANDS_M:
            continue
        back = np.array(line.interpolate(max(line.length - 18, 0)).coords[0])
        stands.append((line.length, xy[-1], (xy[-1] - back) / max(np.linalg.norm(xy[-1] - back), 1e-6)))
    placed, out = [], []
    for long, stop, d in sorted(stands, key=lambda s: -s[0]):
        if rng.random() > TAKEN:
            continue
        abroad = min(terminals, key=lambda h: h[1].distance(Point(stop)))[0].get("name", "").startswith("International")
        for kind in ("wide", "narrow") if abroad else ("narrow",):  # long flights leave from the international piers
            nose = stop + d * (5.5 if kind == "wide" else 4.5)  # the nose wheel stands on the line's end
            shape = shadow(nose, d, kind)
            if long > KINDS[kind][0] * 0.8 and shape.distance(track) > 25 and not walls.intersects(shape) and not any(shape.intersects(p) for p in placed):
                placed.append(shape)
                z, *rise = standing(nose, d, kind, height)
                out.append([*np.round(nose, 2).tolist(), z, round(math.degrees(math.atan2(d[1], d[0])), 1), kind, int(rng.integers(0, 6)), *rise])
                break
    return out


def dock(bridges: list[list], planes: list[list]) -> None:
    """Swing the bridges that end beside an aircraft to its doors, as they stand while it is loaded. The map has them
    drawn back. Each bridge is [line, ground, floor height] and is changed in place."""
    free = set(range(len(bridges)))
    for x, y, _, heading, kind, *_ in planes:
        d = np.array([math.cos(math.radians(heading)), math.sin(math.radians(heading))])
        left, (backs, sill, half) = np.array([-d[1], d[0]]), DOORS[kind]
        spots = [np.array([x, y]) - d * back + left * (half + CAB_OUT) for back in backs]
        beside = [b for b in free if (np.array(bridges[b][0][-1]) - (x, y)) @ left > half]
        near = {(b, k): float(np.linalg.norm(np.array(bridges[b][0][-1]) - s)) for b in beside for k, s in enumerate(spots)}
        near = {pair: far for pair, far in near.items() if far < REACH_M}
        taken = {}
        if len({b for b, _ in near}) > 1 and len(spots) > 1:  # two bridges: the one nearer the nose takes the front door
            two = sorted({b for b, _ in near}, key=lambda b: min(near.get((b, k), 99) for k in range(2)))[:2]
            front, rear = sorted(two, key=lambda b: -(np.array(bridges[b][0][-1]) @ d))
            taken = {front: 0, rear: 1}
        elif near:
            taken = dict([min(near, key=near.get)])
        for b, k in taken.items():
            bridges[b] = [[*bridges[b][0][:-1], np.round(spots[k], 2).tolist()], bridges[b][1], sill]
            free.discard(b)


def at_door(bridge: list, plane: list) -> bool:
    d = np.array([math.cos(math.radians(plane[3])), math.sin(math.radians(plane[3]))])
    return any(np.linalg.norm(np.array(plane[:2]) - d * back + np.array([-d[1], d[0]]) * (DOORS[plane[4]][2] + CAB_OUT) - bridge[0][-1]) < 0.1 for back in DOORS[plane[4]][0])


def cut(plane: list, bridges: list[list]) -> bool:
    """Whether a bridge that serves another stand runs through this aircraft."""
    d = np.array([math.cos(math.radians(plane[3])), math.sin(math.radians(plane[3]))])
    shape = shadow(np.array(plane[:2]), d, plane[4]).buffer(0.5 - CLEAR_M)
    return any(LineString(line).buffer(1.5).intersects(shape) for line, _, _ in bridges)


def main() -> None:
    line = json.loads((sites.ROOT / "assets/sf/centerline_red.json").read_text())["points"]
    track, height = LineString([p[1:3] for p in line if p[0] < -14900]), ground()
    near = track.buffer(LINES_M)
    aprons = [Polygon(xy).buffer(0) for _, xy in local_ways("apron") if len(xy) > 3]
    station_side = shapely.union_all([a for a in aprons if a.distance(track) < LINES_M])
    out = []
    for apron in aprons:
        if apron.intersects(near):
            out += strips(joints(apron).intersection(near), WIDTH["joint"], "joint", height)
    for kind, paint in (("taxiway", "taxi"), ("parking_position", "stand")):
        for _, xy in local_ways(kind):
            out += strips(LineString(xy).intersection(near), WIDTH[paint], paint, height)
    walls = shapely.union_all([h for _, h in halls()])
    ways = [to_the_building(xy, walls)[::-1] for _, xy in local_ways("jet_bridge") if LineString(xy).distance(track) < STANDS_M]
    bridges = [[np.round(xy, 2).tolist(), round(float(height(xy[-1])[0]), 2), 4.2] for xy in ways]  # the aircraft's end comes last
    planes = aircraft(track, height, np.random.default_rng(512))
    dock(bridges, planes)
    planes = [p for p in planes if not cut(p, [b for b in bridges if not at_door(b, p)])]
    docked = sum(any(at_door(b, p) for p in planes) for b in bridges)
    at = np.round(station_side.centroid.coords[0], 2).tolist()
    common = {"slope": None, "at": at, "ground": round(float(height(at)[0]), 2), "parts": []}
    result = {"sfo_apron": {"name": "SFO's aprons by the BART station", **common, "strips": out, "bridges": bridges},
              "sfo_aircraft": {"name": "Airliners at SFO's gates", **common, "aircraft": planes}}
    (sites.OUT / "sites_apron.json").write_text(json.dumps(result) + "\n")
    print(f"{len(out)} pieces of line {({k: sum(s[1] == k for s in out) for k in WIDTH})}, {len(bridges)} bridges, {docked} of them at an aircraft's door, {len(planes)} aircraft ({sum(p[4] == 'wide' for p in planes)} wide), ground {common['ground']}")


if __name__ == "__main__":
    main()
