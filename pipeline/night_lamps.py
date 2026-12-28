"""Where the lamps stand that light the line at night: the lamps of the open-air stations, read from their
models, and the street lamps within FAR_M of the open track.

Street lamps that OpenStreetMap has (Overture Maps, pipeline/fetch_overture.py) stand where they are. Along a street where it
has none, ASSUMED ones stand every SPACING_M, on alternating sides.

  tools/lidar/.venv/bin/python with pyarrow: pipeline/night_lamps.py [OUT]
Reads  data/far_world/map (streets and lamps), data/far_world/dem.npy, data/red_line/ground (the near ground),
       assets/sf/models.json and the stations it lists.
Writes assets/sf/lamps.bin, which sim/src/streetLamps.js and lampLight.js read: little-endian float32 rows of
       x, y, z (metres east, up, south: the light itself), the ground under it, its kind, and the way its arm points (radians
       from east toward north).
Kinds: 0 a side street's lamp, 1 a main road's, 2 a mast, 3 a station tube or lamp under a roof, 4 a station globe,
       5 a station lamp on a post, 6 a lamp under the aerial over the Ohlone Greenway.
"""
from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import shapely
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]
import far_world_ground as fw  # noqa: E402
import red_line_ground as rg  # noqa: E402
import drawn_surfaces as ds  # noqa: E402
from near_model import Glb  # noqa: E402

OUT = ROOT / "assets" / "sf" / "lamps.bin"
FAR_M = 2200.0
SPACING_M = {"residential": 48.0, "unclassified": 48.0, "living_street": 48.0, "tertiary": 42.0, "secondary": 38.0, "primary": 38.0, "trunk": 40.0}
SIDE_M = {"residential": 5.6, "unclassified": 5.6, "living_street": 4.5, "tertiary": 6.8, "secondary": 8.5, "primary": 9.5, "trunk": 10.0}
SIDE_STREETS = ("residential", "unclassified", "living_street", "service")
# The roads round the airport's terminals and its freeway interchange are lit all along, unlike the service roads and freeways
# elsewhere: the stretch of the line beside them, how far from it, and the lamps' spacing and distance from the middle (ASSUMED).
AIRPORT_S, AIRPORT_M = (-17_000.0, -13_900.0), 900.0
AIRPORT_SPACING_M, AIRPORT_SIDE_M = {"service": 55.0, "motorway": 60.0}, {"service": 5.0, "motorway": 9.0}
MAPPED_NEAR_M = 45.0  # no assumed lamp this near one the map has
APART_M = 14.0  # nor two assumed ones this near each other, where streets meet
HEAD_M = np.array([8.5, 10.5, 18.0])  # the light over the ground, by kind
ARM_M = 2.2  # the light over the road, out from its post (blender/street_lamp.py BASE)
KERB_REACH_M, STEP_M = 40.0, 0.25  # how far out from a street's middle its kerb is looked for, in steps this long
MIDDLE_M = 3.0  # drawn asphalt this near a street's middle line is that street's
CLEAR_M = 1.25  # off the asphalt this far across: past the kerb, not a painted island
KERB_BACK_M = 0.6  # a post stands this far behind the kerb
MOVE_M = 6.0  # a mapped lamp on the asphalt moves to a free place this near, else it goes
ARM_LOOK_M = 12.0  # a mapped lamp's arm points to the nearest asphalt this near
FOOT_M = 0.05  # the check: a foot this near the drawn ground
SPACING_KINDS = (0, 1, 2)  # the kinds in lamps.bin that are street lamps on posts
FREEWAY_CLEAR_M = 0.5  # a post stands this far past the edge of a freeway
ON_GROUND_M = 1.5  # a freeway no higher than this over the ground lies on it, else it is a deck
UNDER_DECK_M = 0.5  # from a lamp's light up to a deck
TRACK_CLEAR_M = 3.0  # outside the track's bed
STATION_LAMP = re.compile(r"_(lamp|tube|globe)(\.|$)")
LIT_HALLS = ("red_san_francisco_international_airport", "red_san_francisco_international_airport_concourse", "red_san_bruno")  # closed halls: their baked light has these lamps already
LAMP_CELL_M = (3.0, 1.5, 3.0)  # points of a station's lamps in one such cell are one lamp
POST_M = 6.5  # a station lamp this far over the rail is on a post at the open end of a platform, not under the roof
PLATFORM_M = 1.0  # the platform over the rail
# Lamps hang between the two girders over the Ohlone Greenway in Albany and El Cerrito, seen from column P-121 (MP 7.5) to P-171
# (MP 8.27) in Wikimedia Commons photos of May 2018 and July 2020 (Pi.1415926535, CC BY-SA 3.0); the stills north
# of El Cerrito Plaza show none. P-180 (MP 8.40) stands at the Plaza, s 35180, which places the others.
PATH_LAMP_S = (33_830.0, 34_970.0)
PATH_LAMP_DOWN_M = 1.7  # under the rail, just inside the girders' foot; ASSUMED one in the middle of each span
HANGS_M = 3.2  # a lamp under a station roof over what it lights


def east_north(points: np.ndarray) -> np.ndarray:
    return np.column_stack([points[:, 0], -points[:, 2]])


def lamp_parts(glb: Glb, number: int, outer: np.ndarray) -> Iterator[tuple[str, np.ndarray]]:
    """(material, points) of every lamp in a node and the nodes below it, in the model's own frame."""
    node = glb.doc["nodes"][number]
    inner = np.eye(4)
    if "matrix" in node:
        inner = np.array(node["matrix"]).reshape(4, 4).T
    else:
        inner[:3, :3] = Rotation.from_quat(node.get("rotation", (0, 0, 0, 1))).as_matrix() * np.array(node.get("scale", (1, 1, 1)))
        inner[:3, 3] = node.get("translation", (0, 0, 0))
    place = outer @ inner
    if "mesh" in node:
        for part in glb.doc["meshes"][node["mesh"]]["primitives"]:
            name = glb.doc["materials"][part["material"]]["name"]
            if STATION_LAMP.search(name):
                yield name, glb.read(part["attributes"]["POSITION"]).astype(float) @ place[:3, :3].T + place[:3, 3]
    for child in node.get("children", []):
        yield from lamp_parts(glb, child, place)


def station_lamps(line: rg.Line) -> np.ndarray:
    """The rows of the lamps of every station that stands in the open."""
    out = []
    listed = json.loads((ROOT / "assets/sf/models.json").read_text())["models"]
    for url in sorted({m["url"] for m in listed if "/stations/" in m["url"]}):
        if Path(url).stem in LIT_HALLS:
            continue
        glb = Glb(ROOT / "assets" / url)
        found = [part for node in glb.doc["scenes"][0]["nodes"] for part in lamp_parts(glb, node, np.eye(4))]
        for name in sorted({n for n, _ in found}):
            points = np.concatenate([p for n, p in found if n == name])
            _, lamp = np.unique(np.round(points / LAMP_CELL_M).astype(int), axis=0, return_inverse=True)
            lamp = lamp.ravel()
            middle = np.array([points[lamp == k].mean(0) for k in range(lamp.max() + 1)])
            middle = middle[line.measure(east_north(middle))[3] != "tunnel"]  # lamp by lamp: Balboa Park's open end keeps its own
            if not len(middle):
                continue
            up = middle[:, 1] - line.measure(east_north(middle))[4]
            middle, up = middle[up > PLATFORM_M], up[up > PLATFORM_M]  # the halls under the platforms are lit in the bake
            post = up > POST_M
            lit = middle[:, 1] - np.where(post, up - PLATFORM_M, HANGS_M)
            out.append(np.column_stack([middle, lit, np.where(post, 5.0, 4.0 if "globe" in name else 3.0), np.zeros(len(middle))]))
            print(f"{Path(url).stem} {name}: {len(middle)} lamps, {int(post.sum())} on posts")
    return np.concatenate(out)


def path_lamps() -> np.ndarray:
    """The rows of the lamps under the aerial, one between each two columns that stand in PATH_LAMP_S."""
    piers = json.loads((ROOT / "data/red_line/aerial_piers.json").read_text())["piers"]
    at = np.array([[p["east"], p["rail_u"] - PATH_LAMP_DOWN_M, -p["north"], p["ground_u"]] for p in piers if PATH_LAMP_S[0] <= p["s"] <= PATH_LAMP_S[1]])
    middle = (at[1:] + at[:-1]) / 2
    return np.column_stack([middle, np.full(len(middle), 6.0), np.zeros(len(middle))])


def along(street: shapely.LineString, metres: np.ndarray) -> np.ndarray:
    return shapely.get_coordinates(shapely.line_interpolate_point(street, np.clip(metres, 0, street.length)))


def assumed_lamps(streets: list[tuple[str, shapely.LineString]]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(x, y, kind, metres out) of a lamp every SPACING_M along the streets SIDE_M out on alternating sides, the places on their
    middle lines they stand by, and the way out to them from there (unit vectors)."""
    spacing, side = SPACING_M | AIRPORT_SPACING_M, SIDE_M | AIRPORT_SIDE_M
    lamps, middles, outs = [], [], []
    for kind, street in streets:
        at = np.arange(spacing[kind] / 2, street.length, spacing[kind])
        at = at if len(at) else np.array([street.length / 2])
        way = along(street, at + 1) - along(street, at - 1)
        way /= np.maximum(np.hypot(*way.T), 1e-6)[:, None]
        out = np.where(np.arange(len(at)) % 2, 1, -1)[:, None] * np.column_stack([-way[:, 1], way[:, 0]])
        middle = along(street, at)
        middles.append(middle)
        outs.append(out)
        lamps.append(np.column_stack([middle + side[kind] * out, np.full(len(at), float(kind not in SIDE_STREETS)), np.full(len(at), side[kind])]))
    return np.concatenate(lamps), np.concatenate(middles), np.concatenate(outs)


def to_kerb(middle: np.ndarray, out: np.ndarray, side: np.ndarray, ground: ds.Footprints) -> np.ndarray:
    """Where an assumed lamp's post stands: out from its street's middle over the drawn asphalt to the first place past it
    that stays off the asphalt for CLEAR_M (not a painted island between two halves), KERB_BACK_M on. A street whose
    middle has no drawn asphalt keeps its lamp SIDE_M out. NaN where that place is taken (building, water, platform, track)."""
    steps = np.arange(0, KERB_REACH_M, STEP_M)
    seen = ds.look((middle[:, None] + steps[None, :, None] * out[:, None]).reshape(-1, 2))["asphalt"].reshape(len(middle), -1)
    run = int(round(CLEAR_M / STEP_M))
    clear = np.lib.stride_tricks.sliding_window_view(~seen, run, axis=1).all(-1)
    paved = seen[:, :int(round(MIDDLE_M / STEP_M))].any(1)
    start = np.argmax(seen, axis=1)
    clear[np.arange(clear.shape[1])[None] < start[:, None]] = False
    found = paved & clear.any(1)
    metres = np.where(found, steps[np.argmax(clear, axis=1)] + KERB_BACK_M, side)
    feet = middle + metres[:, None] * out
    looked = ds.look(feet)
    bad = (paved & ~found) | looked["asphalt"] | (ground.blocked(feet) >= 0)
    return np.where(bad[:, None], np.nan, feet)


def off_asphalt(xy: np.ndarray, ground: ds.Footprints) -> np.ndarray:
    """A mapped lamp where the map has it, or, where that is on the asphalt or taken, the nearest free place within MOVE_M;
    NaN where there is none."""
    def free(p: np.ndarray) -> np.ndarray:
        return ~ds.look(p)["asphalt"] & (ground.blocked(p) < 0)
    out = xy.copy()
    bad = np.flatnonzero(~free(xy))
    grid = np.stack(np.meshgrid(*[np.arange(-MOVE_M, MOVE_M + 0.01, 0.5)] * 2), -1).reshape(-1, 2)
    grid = grid[np.argsort(np.hypot(*grid.T))][1:]
    grid = grid[np.hypot(*grid.T) <= MOVE_M]
    if len(bad):
        ok = free((xy[bad, None] + grid[None]).reshape(-1, 2)).reshape(len(bad), -1)
        out[bad] = np.where(ok.any(1)[:, None], xy[bad] + grid[np.argmax(ok, axis=1)], np.nan)
    return out


def toward_asphalt(feet: np.ndarray, fallback: np.ndarray) -> np.ndarray:
    """The way (radians from east toward north) from each foot to the nearest drawn asphalt within ARM_LOOK_M, else fallback."""
    turns = np.linspace(0, 2 * np.pi, 24, endpoint=False)
    rings = np.arange(1.0, ARM_LOOK_M + 0.1, 1.0)
    ways = np.column_stack([np.cos(turns), np.sin(turns)])
    spots = feet[:, None, None] + rings[None, :, None, None] * ways[None, None]
    paved = ds.look(spots.reshape(-1, 2))["asphalt"].reshape(len(feet), len(rings), len(turns))
    first = paved.any(2)
    ring = np.argmax(first, axis=1)
    turn = np.argmax(paved[np.arange(len(feet)), ring], axis=1)
    return np.where(first.any(1), turns[turn], fallback)


def freeways() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The planned freeways' carriageways piece by piece: their middle lines, half their widths, and the height of the road."""
    lines, half, height = [], [], []
    for path in sorted((ROOT / "data/open_air").glob("*/freeway.json")):
        for way in json.loads(path.read_text())["carriageways"]:
            p = np.array([q[:3] for q in way["points"]], float)
            lines += [shapely.LineString(ab) for ab in zip(p[:-1, :2], p[1:, :2])]
            half += [way["width"] / 2] * (len(p) - 1)
            height += list((p[:-1, 2] + p[1:, 2]) / 2)
    return np.array(lines), np.array(half), np.array(height)


def off_freeways(rows: np.ndarray, line: rg.Line, ground: ds.Footprints, ways: tuple[np.ndarray, np.ndarray, np.ndarray]) -> np.ndarray:
    """The lamps without those that would stand in a freeway's lanes: the ones under a deck lower than the lamp go, and the ones
    in a freeway on the ground move out past its edge."""
    lines, half, height = ways
    lamp, way = shapely.STRtree(lines).query(shapely.points(rows[:, :2]), predicate="dwithin", distance=float(half.max()))
    inside = shapely.distance(shapely.points(rows[lamp, :2]), lines[way]) < half[way] + FREEWAY_CLEAR_M
    lamp, way = lamp[inside], way[inside]
    drawn = ds.look(rows[lamp, :2])["height"]
    over = height[way] - np.where(np.isfinite(drawn), drawn, far_ground(line, rows[lamp, :2]))
    gone = np.zeros(len(rows), bool)
    gone[lamp[(over > ON_GROUND_M) & (over < HEAD_M[rows[lamp, 2].astype(int)] + UNDER_DECK_M)]] = True
    out = rows.copy()
    for i, w in zip(*(a[(np.abs(over) <= ON_GROUND_M)] for a in (lamp, way))):
        foot = shapely.Point(out[i, :2])
        middle = shapely.get_coordinates(lines[w].interpolate(lines[w].project(foot)))[0]
        away = out[i, :2] - middle
        if (far := np.hypot(*away)) < half[w] + FREEWAY_CLEAR_M:
            out[i, :2] = middle + away / max(far, 1e-6) * (half[w] + FREEWAY_CLEAR_M)
    moved = np.flatnonzero((out[:, :2] != rows[:, :2]).any(1))
    if len(moved):  # moved out of one carriageway into the next, or onto something else: it goes
        near = shapely.STRtree(lines).query(shapely.points(out[moved, :2]), predicate="dwithin", distance=float(half.max()))
        again = shapely.distance(shapely.points(out[moved[near[0]], :2]), lines[near[1]]) < half[near[1]] + FREEWAY_CLEAR_M - 0.05
        gone[moved[near[0][again]]] = True
        gone[moved[ds.look(out[moved, :2])["asphalt"] | (ground.blocked(out[moved, :2]) >= 0)]] = True
    print(f"  freeways: {int(gone.sum())} lamps dropped from their lanes, {int((~gone[moved]).sum())} moved past their edge")
    return out[~gone]


def street_lamps(line: rg.Line, near_open: cKDTree, ground: ds.Footprints, within: shapely.Geometry | None = None) -> np.ndarray:
    """(x, y of each post's foot, kind, the way its arm points) of every street lamp, the map's first; only those within
    an area, for a trial."""
    def local(wkb) -> np.ndarray:  # noqa: ANN001
        return shapely.transform(shapely.from_wkb(wkb), lambda p: line.frame.en(p[:, ::-1]))

    things = pq.read_table(ROOT / "data/far_world/map/infrastructure.parquet", columns=["class", "wkb"]).to_pylist()
    mapped = shapely.get_coordinates(shapely.centroid(local(np.array([t["wkb"] for t in things if t["class"] == "street_lamp"], object))))
    s = line.measure(line.xy)[0]
    airport = shapely.LineString(line.xy[(s > AIRPORT_S[0]) & (s < AIRPORT_S[1])][::20]).buffer(AIRPORT_M)
    streets = []
    for row in pq.read_table(ROOT / "data/far_world/map/roads.parquet").to_pylist():
        if row["subtype"] != "road" or row["class"] not in SPACING_M | AIRPORT_SPACING_M or any(v in str(row["road_flags"]) for v in ("is_bridge", "is_tunnel")):
            continue
        street = local(row["wkb"])
        if row["class"] not in SPACING_M and not airport.intersects(street):
            continue
        if street.length >= 15 and near_open.query([street.centroid.x, street.centroid.y])[0] <= FAR_M + 400 and (within is None or within.intersects(street)):
            streets.append((row["class"], street))
    assumed, middles, outs = assumed_lamps(streets)
    keep = cKDTree(mapped).query(assumed[:, :2])[0] > MAPPED_NEAR_M
    left = np.flatnonzero(keep)
    keep[left[sorted({max(pair) for pair in cKDTree(assumed[left, :2]).query_pairs(APART_M)})]] = False
    keep &= near_open.query(assumed[:, :2])[0] < FAR_M
    mapped = mapped[(near_open.query(mapped)[0] < FAR_M) & (within is None or shapely.intersects_xy(within, *mapped.T))]
    assumed, middles, outs = assumed[keep], middles[keep], outs[keep]
    feet_a = to_kerb(middles, outs, assumed[:, 3], ground)
    nearest = middles[cKDTree(middles).query(mapped)[1]] - mapped if len(mapped) else np.zeros((0, 2))
    feet_m = off_asphalt(mapped, ground)
    arms = np.r_[toward_asphalt(feet_m, np.arctan2(nearest[:, 1], nearest[:, 0])), np.arctan2(-outs[:, 1], -outs[:, 0])]
    rows = np.column_stack([np.r_[feet_m, feet_a], np.r_[np.zeros(len(mapped)), assumed[:, 2]], arms])
    print(f"  {len(mapped)} mapped lamps, {int(np.isnan(feet_m[:, 0]).sum())} of them dropped (on the asphalt, no kerb near);"
          f" {len(assumed)} assumed, {int(np.isnan(feet_a[:, 0]).sum())} dropped (their kerb taken)")
    return off_freeways(rows[np.isfinite(rows[:, 0])], line, ground, freeways())


def far_ground(line: rg.Line, places: np.ndarray) -> np.ndarray:
    """The far world's ground from the elevation model, for places no drawn ground reaches."""
    low = np.floor((line.xy.min(0) - fw.REACH_M) / fw.CELL_M - 2) * fw.CELL_M
    return line.shape(places, fw.Surface.read(np.load(fw.OUT / "dem.npy"), low / fw.DEM_PX_M, fw.DEM_PX_M, places).astype(float))


def rows_of(line: rg.Line, streets: np.ndarray) -> np.ndarray:
    """lamps.bin rows of street lamps from (foot x, y, kind, arm): the light ARM_M out along the arm, HEAD_M over the foot."""
    feet, kind, arm = streets[:, :2], streets[:, 2].astype(int), streets[:, 3]
    light = feet + ARM_M * np.column_stack([np.cos(arm), np.sin(arm)])
    drawn = ds.look(np.r_[feet, light])["height"]
    foot_z, under = np.split(np.where(np.isfinite(drawn), drawn, far_ground(line, np.r_[feet, light])), 2)
    return np.column_stack([light[:, 0], foot_z + HEAD_M[kind], -light[:, 1], under, kind, arm])


def faults(rows: np.ndarray, ground: ds.Footprints, hang: np.ndarray = HEAD_M) -> dict[str, int]:
    """How many posts stand on what they must not, and how many feet are off the drawn ground by more than FOOT_M, as the
    game draws them: the foot ARM_M back from the light along its arm, hang[kind] under it (sim/src/streetLamps.js)."""
    rows = rows[rows[:, 4] < len(SPACING_KINDS)]
    kind, arm = rows[:, 4].astype(int), rows[:, 5]
    feet = np.column_stack([rows[:, 0], -rows[:, 2]]) - ARM_M * np.column_stack([np.cos(arm), np.sin(arm)])
    seen = ds.look(feet)
    on = ground.blocked(feet)
    off = np.abs(rows[:, 1] - hang[kind] - seen["height"])
    out = {"lamps": len(rows), "asphalt": int(seen["asphalt"].sum())}
    out |= {name: int((on == k).sum()) for k, name in enumerate(ds.BLOCKS)}
    out |= {"floating": int((rows[:, 1] - hang[kind] - seen["height"] > FOOT_M).sum()), "sunk": int((seen["height"] - rows[:, 1] + hang[kind] > FOOT_M).sum()),
            "no drawn ground": int(np.isnan(seen["height"]).sum())}
    return out | {"off by most (m)": float(np.nanmax(off)) if np.isfinite(off).any() else 0.0}


def faults_found(found: dict[str, int]) -> dict[str, int]:
    """The faults in a faults() count: every class but the totals and the drawn ground's gaps."""
    return {k: v for k, v in found.items() if k not in ("lamps", "no drawn ground", "off by most (m)") and v}


def main() -> None:
    line = rg.Line()
    ground = ds.Footprints(line, TRACK_CLEAR_M)
    if "--audit" in sys.argv:  # the check alone, on a lamps.bin as it is; --old: as the game drew posts before, all 8.5 m
        rows = np.fromfile(sys.argv[sys.argv.index("--audit") + 1], "<f4").reshape(-1, 6).astype(float)
        found = faults(rows, ground, np.full(3, HEAD_M[0]) if "--old" in sys.argv else HEAD_M)
        print(found)
        if faults_found(found):  # a ground install that leaves lamps off the ground fails here: run this file again
            sys.exit(1)
        return
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT
    near_open = cKDTree(line.xy[line.measure(line.xy)[3] != "tunnel"])
    stations, streets = station_lamps(line), street_lamps(line, near_open, ground)
    lamps = np.concatenate([rows_of(line, streets), stations, path_lamps()]).astype("<f4")
    assert np.isfinite(lamps).all() and len(stations) > 1000, "every lamp has a place, and the stations have theirs"
    found = faults(lamps.astype(float), ground)
    print(f"  check: {found}")
    bad = faults_found(found)
    assert not bad, f"street lamps stand where they must not: {bad}"
    out.write_bytes(lamps.tobytes())
    print(f"{out}: {len(streets)} street lamps, {len(stations)} station lamps, {lamps.nbytes / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
