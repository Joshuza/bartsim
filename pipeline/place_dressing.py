"""Finds a place in the finished station models for every small thing dressing_mix.py lists.

Rays against the station's own triangles say where a wall, a ceiling or the floor is, so what hangs touches what it hangs on and
what stands stands on the floor:
  - on a wall: a grid of rays over the thing's whole back has to meet one flat plain face, with nothing in front of it;
  - on the floor: beside a wall, a pier or a bench, behind the yellow strip, out of the ways out of the doors, away from the feet of
    the stairs and from where the cameras stand (sim/scripts/platform-keep-clear.mjs), on level floor with nothing over it;
  - under a ceiling or a canopy: cameras and speakers, where the station's model has none;
  - marks: on level floor behind the strip, and on the walls across the track.
The draws come from a seed made of the station's name, so a station keeps its things until its model or its floor map changes.

Writes assets/sf/dressing.json, which sim/src/stationDressing.js draws and pipeline/people_floors.py reads to lead people round it:
  kinds     the names of the meshes in dressing.glb, in the order the numbers below count them
  stations  name: {at: [x, y, z], things: [[kind, x, y, z, qx, qy, qz, qw, size, tall]]}, metres from `at` in the game's axes; tall
            is the height's own share of size (pipes are one metre long and are drawn out to the length they need)

The benches and bins of dressing_mix.py BENCHES are fixed: each goes to its own spot, or as near it as the floor is free.
They come first. --benches lays only them again and leaves everything else where it was. --more leaves everything where it was too, adds
what the lists ask for beyond that, and finds another place for whatever hangs on a door or on a wall that has changed under it.
After either, run pigeon_walks.py.

Run from the repo root after a station's model has changed, then pipeline/people_floors.py for the same station:
  nice -n 15 python3 pipeline/place_dressing.py [part of a station name]        about 2 and a half minutes for all
"""
from __future__ import annotations

import json
import math
import os
import random
import re
import struct
import subprocess
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from dressing_mix import BENCHES, MIX, OTHER, OTHER_EDGES, OTHER_MIX, SECOND_PLATFORM  # noqa: E402
from glb_file import accessor  # noqa: E402
from people_benches import PEOPLE, SF, line_points, model_of, to_track, turned  # noqa: E402

OUT = Path(os.environ.get("DRESSING_OUT", SF / "dressing.json"))
MODELS = Path(os.environ.get("DRESSING_GLB", SF / "dressing.glb"))
LOWER, ACROSS = " (lower level)", " (toward Millbrae)"
SOUTH = "centerline_red_toward_millbrae"
REACH_M = 125.0  # along the track from a station's middle: a platform is 213 m
# what a thing is never put on: pictures, words, lamps, panes and the yellow strip
TAKEN = re.compile(r"advert|sign|symbol|letter|board(?!_formed)|glass|_led(_|\.|$)|lamp|light|poster|_map|case|window|pane(?!l)|door|plate|exit|tactile|mural|_art|ink|screen|lens|glow|bulb|sky|handrail|decal|yellow|strip|name|prints|cabinet|hose|notice|way_|booth|enclosure|railing|fence|_go$")
FLAT_M = 0.002  # the points behind a thing lie this close to one plane
CLEAR_M = 0.45  # of air before a wall, and the length of the rays to it
STAND_CLEAR_M = 1.6  # from a camera's stand: people.js keeps people 1.5 m off
EXIT_CLEAR_M = 2.2
EDGE_ROOM_M = 1.0  # from the yellow strip to the near side of what stands: a person and a wheelchair pass (ADA 403.5.1: 0.915 m)
DOOR_HALF_M, DOOR_DEEP_M = 1.05, 1.5  # the way out of a door, peoplePlacement.js inDoorPath
STANDING = {"cone", "wet_floor", "bin_square", "bin_round", "bin_stone", "cart", "belt", "bicycle", "pigeon", "pigeon_pecking", "newspaper", "cup"}
WALL_BENCHES = {"bench_slat", "bench_brick", "bench_brick_blue", "bench_ledge"}  # these have their back to a wall
WALL_NEAR_M, WALL_GAP_M = 4.5, 0.03  # how far off that wall may be, and the gap left behind the bench
JOINT_M = 0.003  # ledges and seats on arms are part of the wall: once their place is found free they go back against it, a joint away
BENCH_MOVES_M = 4.0  # along the platform, the farthest a bench goes from its spot to find room
OVER_BENCH_M = 1.25  # what hangs with its middle higher than this may hang over a bench
BENCH_LEVEL_M = 0.009  # the most a floor may bend under one
BENCH_RAYS_M = 0.1  # between two rays round a bench: a fare gate's cabinet is wider
SLOPE = 0.021  # the steepest floor a bench is put on: 1 in 48, the most ADA 810.3 allows a platform
BENCH_CLEAR_M = 0.45  # of plain floor round a bench, so that it is not pushed up against a column or another bench
SHELF_CLEAR_M = 0.3  # and at the ends of a shelf hung in a recess, which is little longer than the shelf
STRIP_CLEAR_M = 0.2  # from the yellow strip to what hangs on a wall across the tracks
LEFT_AS_THEY_LIE = {"pigeon", "cup", "newspaper"}  # --more adds none of these
FIXED = re.compile(r"^(bench_|bin_tall)")
WITH_VERSIONS = {"notice": 4, "case": 4, "gum": 2, "scuff": 2, "streaks": 2}
# the middle of what hangs on a wall, over the floor: the forward reach of ADA 308.2 for what is used, eye height for what is read
HEIGHT_M = {"notice": 1.55, "case": 1.55, "danger": 1.7, "warning": 1.65, "no_smoking": 1.95, "hose_cabinet": 1.1, "extinguisher": 1.05, "call_box": 1.2, "alarm": 1.15,
            "junction_box": 2.0, "outlet": 0.35, "drinking_fountain": 0.95, "horn": 2.5, "speaker": 2.6, "pipe_run": 1.9}
CEILING_M = (2.7, 5.0)  # where a camera hangs, over the floor: out of reach, and near enough to see faces
DOOR_TALL_M, DOOR_WIDE_M, DOOR_RAYS_M = (1.9, 2.5), (0.5, 1.5), 0.04  # a door as on_door knows it, and between two of its rays
RAYS_M = 0.03  # between two rays to the wall behind a thing: closer than the gaps of a ribbed wall
MARK_RAYS_M = 0.07  # and behind a mark, which is larger and lies over a thin joint unseen
LARGE = {"case", "hose_cabinet", "call_box", "cone", "cart", "bin_square", "bin_round", "bin_stone", "bicycle", "wet_floor"}  # seen from a train: on the sides and columns nearest the tracks first
NEAR_STEP_M = 1.5  # places this much farther from the platform's edge come after the nearer ones
CASE_SIZES = (1.6, 1.25, 1.0)  # a framed poster is as large as its wall allows
LEVEL_M, WAY_LEVEL_M = 0.006, 0.04  # the floor under a thing, and round it: open platforms slope a little for the rain
SPOT_M = 4.0  # a thing asked for at a spot goes this near it or nowhere
APART_M = {"camera_dome": 24.0, "camera_box": 24.0, "ceiling_speaker": 12.0, "notice": 3.5, "pigeon": 0.5, "cup": 5.0}  # two of a kind; 9 m for the rest


def glb_json(path: Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    size = struct.unpack("<I", data[12:16])[0]
    return json.loads(data[20:20 + size]), data[28 + size:]


def kind_boxes() -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Each kind's low and high corner, from the file the game draws."""
    gltf, _ = glb_json(MODELS)
    found = {}
    for node in gltf["nodes"]:
        ends = [gltf["accessors"][part["attributes"]["POSITION"]] for part in gltf["meshes"][node["mesh"]]["primitives"]]
        found[node["name"]] = (np.min([a["min"] for a in ends], 0), np.max([a["max"] for a in ends], 0))
    return found


def painted_triangles(path: Path) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """A station model's triangles in the world (people_benches.triangles), each with the number of its material."""
    gltf, binary = glb_json(path)

    found, paint = [], []
    for node in gltf["nodes"]:
        for part in gltf["meshes"][node["mesh"]]["primitives"] if "mesh" in node else []:
            corners = turned(accessor(gltf, binary, part["attributes"]["POSITION"]).astype(float), node.get("rotation", [0, 0, 0, 1])) + node.get("translation", [0, 0, 0])
            found.append(corners[accessor(gltf, binary, part["indices"])[:, 0].astype(int)].reshape(-1, 3, 3))
            paint.append(np.full(len(found[-1]), part.get("material", 0)))
    # the slices of a station have materials of their own, "stn_wall.s0100_s0130": the part before the point tells one from another
    return np.concatenate(found), np.concatenate(paint), [re.sub(r"\.s-?\d+_s-?\d+.*", "", m["name"]) for m in gltf["materials"]]


class Hall:
    """A platform's surroundings as triangles, found by where they are along the track."""

    def __init__(self, name: str, line: np.ndarray, middle: float, side: int, top: float, across: tuple[float, float] = (-4, 18)) -> None:
        tris, paint, names = painted_triangles(model_of(name))
        flat = tris[..., [0, 2]]
        self.line = line[(np.abs(line[:, 0] - middle) < REACH_M + 60)]
        near = ((self.line[:, None, [1, 3]] - flat.mean((0, 1))) ** 2).sum(-1).min() < 1e6
        assert near, (name, "is not on this line")
        here = to_track(tris.reshape(-1, 3), self.line).reshape(-1, 3, 3)
        here[..., 1] *= side
        here[..., 2] -= top
        keep = (here[..., 0].max(1) > middle - REACH_M) & (here[..., 0].min(1) < middle + REACH_M) & (here[..., 1].max(1) > across[0]) & (here[..., 1].min(1) < across[1]) & (here[..., 2].max(1) > -1.5) & (here[..., 2].min(1) < 7)
        names = np.array(names)
        self.tris, self.taken = tris[keep], np.array([bool(TAKEN.search(n)) for n in names])[paint[keep]]
        self.paint = np.unique(names, return_inverse=True)[1][paint[keep]]
        self.glass = np.array(["glass" in n for n in names])[paint[keep]]
        self.low, self.high = here[keep].min(1) - 0.3, here[keep].max(1) + 0.3
        self.side, self.top, self.start = side, top, middle - REACH_M - 2
        first, last = ((np.clip(v[:, 0], middle - REACH_M, middle + REACH_M) - self.start).astype(int) for v in (self.low, self.high))
        count = last - first + 1
        owner = np.repeat(np.arange(len(count)), count)
        cell = np.repeat(first, count) + np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
        order = np.argsort(cell, kind="stable")
        self.owner, self.cells = owner[order], np.searchsorted(cell[order], np.arange(int(2 * REACH_M) + 6))
        edges = self.tris[:, 1] - self.tris[:, 0], self.tris[:, 2] - self.tris[:, 0]
        normal = np.cross(*edges)
        self.normal = normal / np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]

    def frame(self, s: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """The point of the floor's height over the track's middle at s, and the ways along it and toward the platform."""
        k = int(np.clip(np.searchsorted(self.line[:, 0], s) - 1, 0, len(self.line) - 2))
        a, b = self.line[k], self.line[k + 1]
        middle = a[1:] + (s - a[0]) / (b[0] - a[0]) * (b[1:] - a[1:]) + [0, self.top, 0]
        ahead = (b[1:] - a[1:]) * [1, 0, 1]
        ahead /= np.linalg.norm(ahead)
        return middle, ahead, self.side * np.array([ahead[2], 0, -ahead[0]])

    def world(self, s: float, l: float, h: float) -> np.ndarray:
        middle, _, left = self.frame(s)
        return middle + l * left + [0, h, 0]

    def track(self, point: np.ndarray) -> np.ndarray:
        """s, l and height over the floor."""
        s, l, h = to_track(np.atleast_2d(point), self.line)[0]
        return np.array([s, l * self.side, h - self.top])

    def cast(self, starts: np.ndarray, way: np.ndarray, reach: float) -> tuple[np.ndarray, np.ndarray]:
        """How far each ray goes before it meets a triangle (inf if nothing within reach), and which. All rays start near each other."""
        ends = np.array([self.track(p) for p in (starts[0], starts[-1], starts[0] + way * reach, starts[-1] + way * reach)])
        pad = np.linalg.norm(starts - starts.mean(0), axis=1).max()
        low, high = ends.min(0) - pad, ends.max(0) + pad
        a, b = (int(np.clip(v - self.start, 0, len(self.cells) - 2)) for v in (low[0], high[0]))
        near = np.unique(self.owner[self.cells[a]:self.cells[b + 1]])
        near = near[((self.low[near] < high) & (self.high[near] > low)).all(1)]
        far, which = np.full(len(starts), np.inf), np.full(len(starts), -1)
        if not len(near):
            return far, which
        t = self.tris[near]
        e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
        p = np.cross(way, e2)
        det = (e1 * p).sum(1)
        ok = np.abs(det) > 1e-12
        near, t, e1, e2, p, det = near[ok], t[ok], e1[ok], e2[ok], p[ok], det[ok]
        if not len(near):
            return far, which
        off = starts[:, None] - t[None, :, 0]
        u = (off * p).sum(2) / det
        q = np.cross(off, e1)
        v = (q * way).sum(2) / det
        d = (q * e2).sum(2) / det
        d = np.where((u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (d > 0) & (d < reach), d, np.inf)
        best = d.argmin(1)
        far = d[np.arange(len(starts)), best]
        return far, np.where(np.isfinite(far), near[best], -1)


UP = np.array([0.0, 1.0, 0.0])


def patch(hall: Hall, point: np.ndarray, normal: np.ndarray, across: np.ndarray, up: np.ndarray, low: tuple, high: tuple, steps: tuple[int, int] = (4, 4), clear: float = CLEAR_M, flat: float = FLAT_M, one_paint: bool = True) -> tuple[np.ndarray, int] | None:
    """The plane's own point if everything from low to high (across, up) round `point` is one plain face with `clear` of air before it, else None."""
    a, b = (np.linspace(low[k], high[k], steps[k]) for k in (0, 1))
    starts = np.array([point + normal * clear + x * across + y * up for x in a for y in b])
    far, which = hall.cast(starts, -normal, clear + 0.05)
    if (which < 0).any() or np.abs(far - clear).max() > flat or hall.taken[which].any():
        return None
    if one_paint and len(set(hall.paint[which])) > 1:
        return None
    return point - normal * float(np.median(far) - clear), int(which[0])


def rays(low: tuple, high: tuple, apart: float) -> tuple[int, int]:
    """How many rays across and up leave no more than this between two of them."""
    return tuple(min(40, math.ceil((high[k] - low[k]) / apart) + 1) for k in (0, 1))


def quaternion(right: np.ndarray, up: np.ndarray, out: np.ndarray) -> list[float]:
    m = np.column_stack([right, up, out])
    w = math.sqrt(max(0, 1 + m.trace())) / 2
    if w > 0.1:
        q = [(m[2, 1] - m[1, 2]) / (4 * w), (m[0, 2] - m[2, 0]) / (4 * w), (m[1, 0] - m[0, 1]) / (4 * w), w]
    else:
        i = int(np.argmax(np.diag(m)))
        j, k = (i + 1) % 3, (i + 2) % 3
        r = math.sqrt(max(0, 1 + m[i, i] - m[j, j] - m[k, k]))
        q = [0.0] * 4
        q[i], q[j], q[k], q[3] = r / 2, (m[j, i] + m[i, j]) / (2 * r), (m[k, i] + m[i, k]) / (2 * r), (m[k, j] - m[j, k]) / (2 * r)
    return [round(float(v), 5) for v in q]


class Dresser:
    def __init__(self, key: str, boxes: dict, clear: dict) -> None:
        self.name = key.replace(LOWER, "").replace(ACROSS, "").replace(OTHER, "")
        self.key, self.boxes = key, boxes
        self.other = OTHER_EDGES[self.name] if key.endswith(OTHER) else None
        back = key != self.name and not self.other  # this platform is on the track toward Millbrae, whose s runs the other way
        floors = json.loads((PEOPLE / "floors.json").read_text())
        map_ = floors["stations"][self.name + LOWER if key.endswith(LOWER) else self.name]
        self.clear = clear[self.name + LOWER if key.endswith(LOWER) else self.name]
        rows = {f: {st["name"]: st for st in json.loads((SF / f"{f}.json").read_text())["stations"]} for f in ("centerline_red_millbrae", "centerline_red", SOUTH)}
        reference = rows["centerline_red"].get(self.name) or rows["centerline_red_millbrae"][self.name]
        file = SOUTH if back else "centerline_red" if self.name in rows["centerline_red"] else "centerline_red_millbrae"
        station = rows[file][self.name]
        self.to_line = (lambda s: station["s_center"] - (s - reference["s_center"])) if back else (lambda s: s)
        self.sizes = self.clear["platform"]
        self.island = self.sizes.get("kind", "island") == "island"
        self.hall = Hall(self.name, line_points(file), station["s_center"], -1 if station.get("platform_side") == "right" else 1, self.sizes["top"], (self.other[0] - 4, self.other[1] + 4) if self.other else (-4, 18))
        cell, ns = floors["cell"], map_["ns"]
        free = np.zeros(ns * map_["nl"], dtype=bool)
        at = 0
        for k, run in enumerate(map_["runs"]):
            free[at:at + run] = k % 2
            at += run
        row, column = np.nonzero(free.reshape(-1, ns))
        across = 2 * self.sizes["centre"] - self.sizes["edge"] if self.island else math.inf  # an island ends there; SFO's map goes on to the next platform
        self.free = [(map_["s0"] + (c + 0.5) * cell, map_["l0"] + (r + 0.5) * cell) for r, c in zip(row, column) if map_["l0"] + (r + 0.5) * cell < across]
        self.chance = random.Random(zlib.crc32(key.encode()))
        self.ends = (reference["s_platform_start"], reference["s_platform_end"])
        self.free = self.open_floor() if self.other else self.free
        self.placed: list[tuple[str, np.ndarray, float]] = []  # kind, where, how far it reaches
        self.things: list[list] = []
        self.middle = reference["s_center"]
        self.spot: tuple[float, float] | None = None  # where the next thing is asked for: metres along from the middle, and from the track
        self.walls = self.find_walls()

    def open_floor(self) -> list[tuple[float, float]]:
        """The free places of a platform no floor map has: where a ray from over a rider's head comes down on the floor."""
        low, high, _ = self.other
        found = []
        for first in np.arange(self.ends[0] + 2, self.ends[1] - 2, 6.0):
            spots = [(s, l) for s in np.arange(first, first + 6.0, 0.5) for l in np.arange(low + 0.75, high - 0.3, 0.3)]
            far, _ = self.hall.cast(np.array([self.hall.world(self.to_line(s), l, 2.0) for s, l in spots]), -UP, 2.1)
            found += [(float(s), float(l)) for (s, l), way in zip(spots, far) if abs(way - 2.0) < 0.06]
        return found

    def on_door(self, point: np.ndarray, normal: np.ndarray) -> bool:
        """Whether this is a door's leaf: a plain face from the floor to a door's height, no wider than two leaves. The baked models merge the
        paint of doors into that of the walls, so nothing else tells them apart."""
        height = self.hall.track(point)[2]
        middle, right = point - UP * (height - 1.0), np.cross(UP, normal)

        def reach(way: np.ndarray, most: float) -> float:
            along = np.arange(0, most, DOOR_RAYS_M)
            far, _ = self.hall.cast(middle + normal * 0.3 + along[:, None] * way, -normal, 0.6)
            off = np.abs(far - 0.3) > 0.01
            gone = np.flatnonzero(off[1:-1] & off[2:])  # one ray alone may meet the joint between two leaves
            return float(along[gone[0] + 1]) if len(gone) else most

        up, down, wide = 1.0 + reach(UP, 2.0), 1.0 - reach(-UP, 1.2), reach(right, 1.6) + reach(-right, 1.6)
        return down < 0.1 and DOOR_TALL_M[0] < up < DOOR_TALL_M[1] and DOOR_WIDE_M[0] < wide < DOOR_WIDE_M[1]

    def bare(self, point: np.ndarray) -> bool:
        """Whether films show nothing hanging on this piece of wall: "bare" in dressing_mix.py."""
        along, l = self.hall.track(point)[:2]
        spots = [] if self.other or self.key != self.name else MIX[self.name].get("bare", [])
        return any(math.hypot(along - self.middle - ds, l - at) < reach for ds, at, reach in spots)

    def wall_gone(self, kind: str, point: np.ndarray, normal: np.ndarray, size: float) -> bool:
        """Whether what hangs here no longer has a plain face of its own behind it, flush with its back, as hang() asked when it was
        put up: the model changed under it (a band of windows set 3 cm proud of the wall a sign was on)."""
        low, high = self.boxes[kind]
        small, large = low * size - 0.03, high * size + 0.03
        found = patch(self.hall, point, normal, np.cross(UP, normal), UP, tuple(small), tuple(large), rays(small, large, RAYS_M))
        return found is None or float(np.dot(found[0] - point, normal)) ** 2 > FLAT_M ** 2

    def find_walls(self) -> list[tuple[np.ndarray, np.ndarray, float, float]]:
        """Points of the walls, piers and benches that people on the platform stand before: where, which way they face, s and l."""
        found, seen = [], set()
        for s, l in self.chance.sample(self.free, min(len(self.free), 5200)):
            _, ahead, left = self.hall.frame(self.to_line(s))
            start = self.hall.world(self.to_line(s), l, 1.2)[None]
            for way in (ahead, -ahead, left, -left):
                far, which = self.hall.cast(start, way, 0.9)
                if which[0] < 0:
                    continue
                normal = self.hall.normal[which[0]] * (-1 if self.hall.normal[which[0]] @ way > 0 else 1)
                point = start[0] + way * far[0]
                spot = tuple(np.round(point * 4).astype(int))
                if abs(normal[1]) > 0.03 or spot in seen:
                    continue
                seen.add(spot)
                normal = normal * [1, 0, 1] / np.linalg.norm(normal[[0, 2]])
                found.append((point, normal, s, l))
        return found

    def room(self, kind: str, point: np.ndarray, reach: float) -> bool:
        family = re.sub(r"_(\d|pecking|run)$", "", kind)
        for other, at, far in self.placed:
            gap = np.linalg.norm(at - point)
            if gap < reach + far or (re.sub(r"_(\d|pecking|run)$", "", other) == family and gap < APART_M.get(family, 9.0)):
                return False
        return True

    def add(self, kind: str, point: np.ndarray, right: np.ndarray, up: np.ndarray, out: np.ndarray, size: float = 1.0, tall: float = 1.0) -> None:
        self.things.append([kind, point, quaternion(right, up, out), round(size, 3), round(tall, 3)])

    def version(self, kind: str, count: int) -> str:
        return f"{kind}_{count % WITH_VERSIONS[kind]}" if kind in WITH_VERSIONS else kind

    def from_edge(self, l: float) -> float:
        """Metres from the nearer edge's track."""
        if self.other:
            low, high, tracks = self.other
            return self.sizes["edge"] + (min(l - low, high - l) if tracks == "both" else l - low)
        return min(l, 2 * self.sizes["centre"] - l) if self.island else l

    def ordered(self, places: list, near_edge: bool) -> list:
        """Places (which end with s and l) in the order they are tried: those by the asked spot, or those by the tracks first."""
        if self.spot:
            off = lambda place: math.hypot(place[-2] - self.middle - self.spot[0], place[-1] - self.spot[1])
            return sorted((place for place in places if off(place) < SPOT_M), key=off)
        return sorted(places, key=lambda place: self.from_edge(place[-1]) // NEAR_STEP_M) if near_edge else places

    def places_for(self, kind: str) -> list:
        return self.ordered(self.chance.sample(self.walls, len(self.walls)), kind in LARGE)

    def hang(self, kind: str, count: int) -> int:
        """Things on walls, each on a plain face as large as itself."""
        done = 0
        for point, normal, *_ in self.places_for(kind):
            if done == count:
                break
            name = "junction_box" if kind == "pipe_run" else self.version(kind, done + self.chance.randrange(4))
            low, high = self.boxes[name]
            right = np.cross(UP, normal)
            at = point + UP * (HEIGHT_M[kind] - 1.2 + self.chance.uniform(-0.04, 0.04))
            for size in CASE_SIZES if kind == "case" else (1.0,):
                reach = float(max(high[0], high[1])) * size
                small, large = low * size - 0.03, high * size + 0.03
                found = patch(self.hall, at, normal, right, UP, tuple(small), tuple(large), rays(small, large, RAYS_M)) if self.room(name, at, reach + 0.12) else None
                if found is not None:
                    break
            else:
                continue
            at = found[0]
            if self.bare(at) or self.on_door(at, normal) or (self.other and self.from_edge(self.hall.track(at)[1]) < self.sizes["strip"] + STRIP_CLEAR_M):
                continue
            self.add(name, at, right, UP, normal, size)
            self.placed.append((name, at, reach))
            if kind in ("alarm", "junction_box", "pipe_run", "call_box"):
                self.pipe(kind, at + UP * high[1], normal, right)
            done += 1
        return done

    def pipe(self, kind: str, foot: np.ndarray, normal: np.ndarray, right: np.ndarray) -> None:
        """A pipe from a box up the wall to the ceiling, if the wall is plain all the way."""
        start = foot + normal * 0.022
        far, which = self.hall.cast((start + UP * 0.01)[None], UP, 4.5)
        if which[0] < 0 or far[0] < 0.3:
            return
        long = float(far[0]) + 0.01
        stretch = [foot + UP * h for h in np.arange(0.15, long, 0.15)]
        if any(np.linalg.norm(at - point) < far + 0.1 for _, at, far in self.placed[:-1] for point in stretch):
            return  # something hangs in its way
        if patch(self.hall, foot, normal, right, UP, (-0.02, 0.02), (0.02, long - 0.04), (2, max(4, int(long / 0.12))), 0.10, 0.004, False) is not None:
            self.placed += [("run of pipe", point, 0.05) for point in stretch]
            self.add("pipe_red" if kind == "alarm" else "pipe", foot, right, UP, normal, 1.0, long)

    def overhead(self, kind: str, count: int) -> int:
        """Cameras and speakers under the ceiling, the canopy or a beam, looking along the platform."""
        done = 0
        for s, l in self.chance.sample(self.free, min(len(self.free), 900)):
            if done == count:
                break
            if self.from_edge(l) < self.sizes["strip"] or not self.ends[0] + 6 < s < self.ends[1] - 6:
                continue  # over the platform, as may_stand: not over a track or past an end (SFO's camera at its end)
            _, ahead, left = self.hall.frame(self.to_line(s))
            start = self.hall.world(self.to_line(s), l, 2.0)
            far, which = self.hall.cast(start[None], UP, CEILING_M[1])
            if which[0] < 0 or not CEILING_M[0] < 2.0 + far[0] < CEILING_M[1]:
                continue
            at = start + UP * float(far[0])
            found = patch(self.hall, at, -UP, ahead, left, (-0.12, -0.12), (0.12, 0.12), (6, 6))
            if found is None or not self.room(kind, at, 0.4):
                continue
            out = ahead * self.chance.choice((-1, 1))
            self.add(kind, found[0], np.cross(UP, out), UP, out)
            self.placed.append((kind, found[0], 0.15))
            done += 1
        return done

    def may_stand(self, s: float, l: float, reach: float) -> bool:
        """Whether something this wide (half) is out of the way of trains, doors, stairs and cameras."""
        p = self.sizes
        side, from_edge = "near", self.from_edge(l)
        if self.other:  # its doors and stairs are not known, so what stands there keeps out of the whole strip before the doors
            return from_edge - reach > p["strip"] + DOOR_DEEP_M and self.ends[0] + 6 < s < self.ends[1] - 6
        if self.island and 2 * p["centre"] - l < l:
            side = "far"
        if from_edge - reach < p["strip"] + EDGE_ROOM_M or not self.ends[0] + 6 < s < self.ends[1] - 6:
            return False
        if from_edge - reach < p["strip"] + DOOR_DEEP_M and any(abs(door - s) < DOOR_HALF_M + reach for door in self.clear["doors"][side]):
            return False
        return all(math.hypot(c["s"] - s, c["l"] - l) > STAND_CLEAR_M + reach for c in self.clear["stands"]) and all(math.hypot(e["s"] - s, e["l"] - l) > EXIT_CLEAR_M + reach for e in self.clear["exits"])

    def stand(self, kind: str, count: int) -> int:
        """Things on the floor against a wall, a pier or a bench."""
        done = 0
        for point, normal, *_ in self.places_for(kind):
            if done == count:
                break
            name = "pigeon_pecking" if kind == "pigeon" and done % 2 else kind
            low, high = self.boxes[name]
            small = kind in ("pigeon", "cup", "newspaper")
            deep = float(max(abs(low[2]), high[2])) if kind != "bicycle" else 0.0
            reach = float(math.hypot(high[0], max(high[2], -low[2])))
            gap = self.chance.uniform(0.05, 0.35) if kind == "pigeon" else 0.02 if kind == "bicycle" else self.chance.uniform(0.05, 0.12)
            if kind == "bicycle":  # its back wheel and bars touch the wall
                gap = float(-low[2]) + 0.01
            wall_foot = point - UP * 1.2
            at = wall_foot + normal * (deep + gap)
            s, l, _ = self.hall.track(at)
            if not self.room(name, at, reach + 0.1) or not self.may_stand(self.to_line(s), l, reach):  # to_line undoes itself
                continue
            right = np.cross(UP, normal)
            if kind in ("pigeon", "cup", "newspaper", "cone"):
                turn = self.chance.uniform(-math.pi, math.pi) if kind != "newspaper" else self.chance.uniform(-0.5, 0.5)
                right, out = math.cos(turn) * right + math.sin(turn) * normal, math.cos(turn) * normal - math.sin(turn) * right
            else:
                out = normal
            found = self.footing(at, right, out, low, high, small)
            if found is None or (not small and self.on_door(point, normal)):
                continue
            self.add(name, found, right, UP, out)
            self.add("mark_shadow", found + UP * 0.003, right, np.cross(UP, right), UP, float(max(high[0] - low[0], high[2] - low[2])) * 1.45)
            self.placed.append((name, found, reach))
            done += 1
        return done

    def fixed(self) -> list[str]:
        """The benches and bins of dressing_mix.py, each at its spot or as near it as there is room. Says which found none."""
        lost = []
        for kind, along, across in BENCHES.get(self.key, []):
            steps = [(0.3 * a, 0.3 * b) for a in range(-round(BENCH_MOVES_M / 0.3), round(BENCH_MOVES_M / 0.3) + 1) for b in ((0,) if kind in WALL_BENCHES else (0, -1, 1, -2, 2))]
            for ds, dl in sorted(steps, key=lambda step: math.hypot(step[0], 2 * step[1])):
                found = self.bench_at(kind, self.middle + along + ds, across + dl)
                if found is not None:
                    break
            else:
                lost.append(f"{kind} at {along}")
                continue
            at, right, out = found
            if kind in WALL_BENCHES:
                at = at - out * (WALL_GAP_M - JOINT_M)
            low, high = self.boxes[kind]
            long, deep = float(high[0] - low[0]), float(high[2] - low[2])
            up = np.cross(out, right)
            self.add(kind, at, right, up, out)
            self.add(f"mark_under_{kind}", at, right, up, out)  # its own shadow (blender/bench_shadows.py)
            self.placed.append((kind, at, float(math.hypot(long, deep) / 2)))
        return lost

    def bench_at(self, kind: str, s: float, l: float) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
        """Where a bench stands at s and l, its right and its front, if nothing is in its way or in riders' way."""
        low, high = self.boxes[kind]
        long, deep = float(high[0]), float(max(high[2], -low[2]))
        along = self.to_line(s)
        _, ahead, left = self.hall.frame(along)
        out = -left if self.other and self.other[2] == "low" else left  # a bench with a back looks at the track
        if kind in WALL_BENCHES:
            wall = self.wall_behind(along, l, long)
            if wall is None:
                return None
            l, out = wall
            l += float(-low[2]) + WALL_GAP_M if out @ left > 0 else low[2] - WALL_GAP_M
        if not self.bench_may(s, l, long, deep) or not self.in_sight(along, l):
            return None
        at = self.hall.world(along, l, 0.0)
        right = np.cross(UP, out)
        reach = math.hypot(long, deep)
        for other, place, far in self.placed:  # the others lie or hang near: measured to the bench's own rectangle
            off = place - at
            beside = np.array([max(abs(off @ right) - long, 0), max(abs(off @ out) - deep, 0)])
            if off[1] < OVER_BENCH_M and np.linalg.norm(off) < reach + far + 2 and np.linalg.norm(beside) < far + (2.0 if other.startswith("bench") and kind.startswith("bench") and abs(off @ out) > deep else 0.15):
                return None
        found = self.sloped(at, right, out, low, high)
        spare = np.array([SHELF_CLEAR_M if kind == "bench_slat" else BENCH_CLEAR_M, 0, BENCH_CLEAR_M])
        round_it = (low - spare, high + spare) if kind not in WALL_BENCHES else (low - spare * [1, 0, 0], high + spare)
        if found is None or (kind.startswith("bench") and self.footing(at, right, out, *round_it, False, WAY_LEVEL_M) is None):
            return None
        return found if self.empty(at, right, out, *round_it) else None

    def in_sight(self, along: float, l: float) -> bool:
        """Whether somebody at the yellow strip sees what is here, through glass if need be: a wall is hollow behind, and looks as plain from in there."""
        strip = self.sizes["strip"] - self.sizes["edge"] + 0.2
        if self.other:
            edges = [self.other[0] + strip] + ([self.other[1] - strip] if self.other[2] == "both" else [])
        else:
            edges = [self.sizes["edge"] + strip] + ([2 * self.sizes["centre"] - self.sizes["edge"] - strip] if self.island else [])
        edge = min(edges, key=lambda e: abs(e - l))
        start, end = self.hall.world(along, edge, 0.8), self.hall.world(along, l, 0.8)
        reach = float(np.linalg.norm(end - start))
        way = (end - start) / reach
        while reach > 0:
            far, which = self.hall.cast(start[None], way, reach)
            if which[0] < 0:
                return True
            if not self.hall.glass[which[0]]:
                return False
            past = float(far[0]) + 0.001
            start, reach = start + way * past, reach - past
        return True

    def empty(self, at: np.ndarray, right: np.ndarray, out: np.ndarray, low: np.ndarray, high: np.ndarray) -> bool:
        """Whether no fence, gate or pane, which rays from above slip past, stands within these corners."""
        for way, across, a, b in ((right, out, 0, 2), (out, right, 2, 0)):
            wide = np.linspace(low[b], high[b], 1 + math.ceil((high[b] - low[b]) / BENCH_RAYS_M))
            for start, toward in ((low[a], way), (high[a], -way)):
                starts = np.array([at + UP * h + way * start + across * w for h in (0.12, 0.3, 0.6, 1.0) for w in wide])
                if np.isfinite(self.hall.cast(starts, toward, float(high[a] - low[a]))[0]).any():
                    return False
        return True

    def sloped(self, at: np.ndarray, right: np.ndarray, out: np.ndarray, low: np.ndarray, high: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
        """footing for something long, on a floor that falls evenly for the rain or with the track: its place, right and front along that floor."""
        over = float(high[1]) + 0.15
        x, z = (v.ravel() for v in np.meshgrid(np.linspace(low[0], high[0], 1 + math.ceil((high[0] - low[0]) / BENCH_RAYS_M)), np.linspace(low[2], high[2], 7)))
        far, which = self.hall.cast(at + UP * over + x[:, None] * right + z[:, None] * out, -UP, over + 0.2)
        if (which < 0).any() or (self.hall.normal[which][:, 1] ** 2 < 0.99).any():
            return None
        plane, *_ = np.linalg.lstsq(np.c_[x, z, np.ones(len(x))], over - far, rcond=None)
        if np.abs(np.c_[x, z, np.ones(len(x))] @ plane - (over - far)).max() > BENCH_LEVEL_M or np.hypot(*plane[:2]) > SLOPE or abs(plane[2]) > 0.06:
            return None
        right = right + UP * plane[0]
        right /= np.linalg.norm(right)
        out = out + UP * plane[1]
        out = out - right * (out @ right)
        return at + UP * plane[2], right, out / np.linalg.norm(out)

    def wall_behind(self, along: float, l: float, long: float) -> tuple[float, np.ndarray] | None:
        """The nearest plain wall along the track: how far from the track, and which way it faces."""
        _, ahead, left = self.hall.frame(along)
        found = []
        for way in (left, -left):
            starts = np.array([self.hall.world(along, l, h) + ahead * x for x in np.linspace(-long, long, 5) for h in (0.3, 0.75)])
            far, which = self.hall.cast(starts, way, WALL_NEAR_M)
            if (which >= 0).all() and np.ptp(far) < 0.05 and (np.abs(self.hall.normal[which] @ left) > 0.95).all():
                found.append((float(far.min()), l + float(far.min()) * (1 if way is left else -1), -way))
        return min(found, key=lambda wall: wall[0])[1:] if found else None

    def bench_may(self, s: float, l: float, long: float, deep: float) -> bool:
        """may_stand for something long: its depth counts toward the tracks, its length along them."""
        if self.other:
            low, high, tracks = self.other
            near = min(l - low, high - l) if tracks == "both" else l - low
            return near - deep > self.sizes["strip"] - self.sizes["edge"] + EDGE_ROOM_M and self.ends[0] + 6 < s < self.ends[1] - 6
        p, side, from_edge = self.sizes, "near", l
        if self.island and 2 * p["centre"] - l < l:
            side, from_edge = "far", 2 * p["centre"] - l
        if from_edge - deep < p["strip"] + EDGE_ROOM_M or not self.ends[0] + 6 < s < self.ends[1] - 6:
            return False
        if from_edge - deep < p["strip"] + DOOR_DEEP_M and any(abs(door - s) < DOOR_HALF_M + long for door in self.clear["doors"][side]):
            return False
        away = lambda spot: math.hypot(max(abs(spot["s"] - s) - long, 0), max(abs(spot["l"] - l) - deep, 0))  # noqa: E731
        return all(away(c) > STAND_CLEAR_M for c in self.clear["stands"]) and all(away(e) > EXIT_CLEAR_M for e in self.clear["exits"])

    def footing(self, at: np.ndarray, right: np.ndarray, out: np.ndarray, low: np.ndarray, high: np.ndarray, small: bool, level: float = LEVEL_M) -> np.ndarray | None:
        """The floor under a thing, if it is level and nothing stands in the space the thing takes."""
        over = float(high[1]) + 0.15
        a, b = np.linspace(low[0], high[0], 3 if small else 6), np.linspace(low[2], high[2], 3 if small else 5)
        starts = np.array([at + UP * over + x * right + z * out for x in a for z in b])
        far, which = self.hall.cast(starts, -UP, over + 0.2)
        if (which < 0).any() or np.ptp(far) > level or abs(float(np.median(far)) - over) > 0.06 or (self.hall.normal[which][:, 1] ** 2 < 0.99).any():
            return None
        return at + UP * (over - float(np.median(far)))

    def on_benches(self, count: int) -> int:
        """Newspapers left on a bench, where people_benches.py found one."""
        seats = json.loads((PEOPLE / "seats.json").read_text())["stations"].get(self.name, []) if self.key == self.name else []
        low, high = self.boxes["newspaper"]
        done = 0
        for s, l, turn in self.chance.sample(seats, len(seats)):
            if done == count:
                break
            middle = self.hall.world(s, l, 0)
            _, ahead, left = self.hall.frame(s)
            a = math.radians(turn) + self.chance.uniform(-0.4, 0.4)
            out = math.cos(a) * ahead + math.sin(a) * left
            right = np.cross(UP, out)
            starts = np.array([middle + UP * 0.9 + x * right + z * out for x in (low[0], 0, high[0]) for z in (low[2], 0, high[2])])
            far, which = self.hall.cast(starts, -UP, 0.6)
            if (which < 0).any() or np.ptp(far) > 0.004 or not self.room("newspaper", middle, 0.5):
                continue
            at = middle + UP * (0.9 - float(np.median(far)))
            self.add("newspaper", at, right, UP, out)
            self.placed.append(("newspaper", at, 0.3))
            done += 1
        return done

    def floor_marks(self, kind: str, count: int) -> int:
        p, done = self.sizes, 0
        for s, l in self.chance.sample(self.free, min(len(self.free), count * 30)):
            if done == count:
                break
            name = f"mark_{self.version(kind, self.chance.randrange(4))}"
            size = self.chance.uniform(*{"gum": (0.8, 1.3), "scuff": (0.8, 1.7), "worn": (1.4, 2.8), "spill": (0.35, 0.8)}[kind])
            half = np.abs(self.boxes[name][1][:2]) * size
            reach = float(np.hypot(*half))
            if self.from_edge(l) - reach * 0.75 < p["strip"] + 0.05:
                continue
            turn = self.chance.uniform(-math.pi, math.pi) if kind != "scuff" else self.chance.gauss(0, 0.5)
            _, ahead, left = self.hall.frame(self.to_line(s))
            right = math.cos(turn) * ahead + math.sin(turn) * left
            up = np.cross(UP, right)
            found = patch(self.hall, self.hall.world(self.to_line(s), l, 0.0), UP, right, up, tuple(-half), tuple(half), (4, 4), 0.25, 0.05)
            if found is None:
                continue
            normal = self.hall.normal[found[1]] * np.sign(self.hall.normal[found[1]][1])
            right = right - normal * (right @ normal)
            right /= np.linalg.norm(right)
            up = np.cross(normal, right)
            if normal[1] < 0.99 or patch(self.hall, found[0], normal, right, up, tuple(-half), tuple(half), rays(-half, half, MARK_RAYS_M), 0.25, 0.003) is None:
                continue
            self.add(name, found[0] + normal * 0.002, right, up, normal, size)
            done += 1
        return done

    def wall_marks(self, kind: str, count: int) -> int:
        """Water and dirt on the walls across the track, from the platform's edge or edges."""
        p, done = self.sizes, 0
        sides = [(p["edge"], -1)] + ([(2 * p["centre"] - p["edge"], 1)] if self.island else [])
        for _ in range(count * 25):
            if done == count:
                break
            s = self.chance.uniform(self.ends[0] + 4, self.ends[1] - 4)
            edge, toward = self.chance.choice(sides)
            _, _, left = self.hall.frame(self.to_line(s))
            start = self.hall.world(self.to_line(s), edge, self.chance.uniform(1.0, 2.4))
            far, which = self.hall.cast(start[None], left * toward, 5.0)
            if which[0] < 0:
                continue
            normal = self.hall.normal[which[0]]
            normal = normal * (-1 if normal @ (left * toward) > 0 else 1)
            if abs(normal[1]) > 0.35:
                continue
            right = np.cross(UP, normal)
            right /= np.linalg.norm(right)
            up = np.cross(normal, right)
            name = f"mark_{self.version(kind, self.chance.randrange(4))}"
            size = self.chance.uniform(0.9, 1.9)
            half = np.abs(self.boxes[name][1][:2]) * size
            found = patch(self.hall, start + left * toward * float(far[0]), normal, right, up, tuple(-half), tuple(half), rays(-half, half, MARK_RAYS_M), 0.5, 0.004)
            if found is None or not self.room(name, found[0], float(half.max())):
                continue
            self.add(name, found[0] + normal * 0.002, right, up, normal, size)
            self.placed.append((name, found[0], float(half.max())))
            done += 1
        return done

    def put(self, kind: str, count: int) -> int:
        """Places up to this many of a kind, and says how many found room."""
        if kind == "newspaper":
            done = self.on_benches(math.ceil(count * 0.7))
            return done + self.stand(kind, count - done)
        way = self.stand if kind in STANDING else self.overhead if kind.startswith(("camera", "ceiling")) else self.hang
        return way(kind, count)

    def told(self, short: object) -> dict:
        """What was placed, as dressing.json lists it."""
        print(f"{self.key:48s} {len(self.things):4d} things, {len(self.walls)} places on walls; no room for {short or 'nothing'}", flush=True)
        centre = sum(self.other[:2]) / 2 if self.other else self.sizes["centre"]
        at = np.round(self.hall.world(self.to_line(sum(self.ends) / 2), centre, 0), 3)
        return ({"edges": list(self.other)} if self.other else {}) | {"at": at.tolist(), "things": [[kind, *np.round(point - at, 4).tolist(), *turn, size, tall] for kind, point, turn, size, tall in self.things]}

    def rebench(self, old: dict | None) -> dict:
        """Only the benches again: the other things stay, in their order, which pigeons.json counts by."""
        kept = []
        for k, thing in enumerate(old["things"] if old else []):
            if not FIXED.match(thing[0]) and not (thing[0].startswith(("mark_shadow", "mark_under_")) and k and FIXED.match(old["things"][k - 1][0])):
                kept.append(thing)
        at = np.array(old["at"]) if old else np.zeros(3)
        for kind, x, y, z, *_, size, _ in kept:
            if not kind.startswith("mark_"):
                low, high = self.boxes[kind]
                self.placed.append((kind, at + [x, y, z], float(np.hypot(*np.maximum(np.abs(low), np.abs(high))[[0, 2]])) * size))
        lost = self.fixed()
        new = self.told(lost)
        if not old:
            return new
        return self.beside(old, kept, new)

    def beside(self, old: dict, kept: list, new: dict) -> dict:
        """The things that stay and the new ones after them, all measured from the old middle."""
        at = np.array(old["at"])
        shift = np.array(new["at"]) - at
        return ({"edges": list(self.other)} if self.other else {}) | {"at": old["at"], "things": kept + [[kind, *np.round(np.array([x, y, z]) + shift, 4).tolist(), *rest] for kind, x, y, z, *rest in new["things"]]}

    def more(self, old: dict | None) -> dict:
        """What dressing_mix.py asks for beyond what is there already, and another place for whatever hangs on a door."""
        if not old:
            return self.dress()
        kept, at, count = [], np.array(old["at"]), {}
        dropped, boxes_gone = 0, []
        for thing in old["things"]:
            kind, x, y, z, *turn, size, _ = thing
            family = re.sub(r"_\d$", "", kind)
            where, normal = at + [x, y, z], turned(np.array([[0.0, 0, 1]]), turn)[0]
            if family in ("pipe", "pipe_red") and any(math.dist(where[[0, 2]], box[[0, 2]]) < 0.1 and where[1] > box[1] for box in boxes_gone):
                continue  # the pipe of a box that goes elsewhere: it rises straight from the box's top (pipe()); another box's pipe stays
            if family in HEIGHT_M and (self.on_door(where, normal) or self.wall_gone(kind, where, normal, size)):
                dropped += 1
                boxes_gone += [where] if family in ("alarm", "junction_box", "call_box") else []
                continue
            kept.append(thing)
            count[family] = count.get(family, 0) + 1
            if not kind.startswith("mark_"):
                low, high = self.boxes[kind]
                reach = np.maximum(np.abs(low), np.abs(high))
                self.placed.append((kind, where, float(np.hypot(*reach[[0, 1 if family in HEIGHT_M else 2]])) * size))
        short = {}
        for kind, wanted in self.wanted().items():
            left = wanted - count.get("pigeon" if kind == "pigeon" else kind, 0)
            if left > 0 and kind not in LEFT_AS_THEY_LIE and not (kind == "pipe_run" and count.get("pipe")):
                done = self.put(kind, left)
                if done < left:
                    short[kind] = f"{done} of {left} more"
        print(f"{self.key}: {dropped} taken off doors or changed walls, {len(self.things)} new")
        return self.beside(old, kept, self.told(short))

    def wanted(self) -> dict[str, int]:
        """How many of each kind, the largest first, while there is room."""
        mix = OTHER_MIX[self.name] if self.other else MIX[self.name]
        share = 1.0 if self.key == self.name or self.other else SECOND_PLATFORM
        wanted: dict[str, int] = {}
        for kind, count in [*mix["seen"].items(), *mix["usual"].items()]:
            wanted[kind] = wanted.get(kind, 0) + count
        size = lambda kind: float(np.prod(self.boxes[self.version(kind, 0) if kind != "pipe_run" else "junction_box"][1][:2]))  # noqa: E731
        return {kind: max(1, round(wanted[kind] * share)) for kind in sorted(wanted, key=lambda kind: -size(kind))}

    def dress(self) -> dict:
        lost = self.fixed()
        mix = OTHER_MIX[self.name] if self.other else MIX[self.name]
        share = 1.0 if self.key == self.name or self.other else SECOND_PLATFORM
        short = {"benches": lost} if lost else {}
        wanted = self.wanted()
        at_spots = dict.fromkeys(wanted, 0)
        for kind, *self.spot in mix.get("spots", []) if self.key == self.name else []:
            at_spots[kind] += self.put(kind, 1)
        self.spot = None
        for kind, count in wanted.items():
            done = at_spots[kind] + self.put(kind, count - at_spots[kind])
            if done < count:
                short[kind] = f"{done} of {count}"
        for kind, count in mix["marks"].items():
            count = round(count * share)
            done = self.wall_marks(kind, count) if kind in ("streaks", "smear") else self.floor_marks(kind, count)
            if done < count:
                short[kind] = f"{done} of {count}"
        return self.told(short)


def boxes_of(name: str) -> np.ndarray:
    """The boxes round what stands and hangs in a station, as triangles in the world, for pipeline/people_floors.py to lead people round."""
    if not OUT.exists():
        return np.empty((0, 3, 3))
    found, sizes, told = [], kind_boxes(), json.loads(OUT.read_text())
    for station in (told["stations"][key] for key in (name, name + LOWER, name + ACROSS, name + OTHER) if key in told["stations"]):
        for kind, x, y, z, *turn, size, tall in station["things"]:
            if told["kinds"][kind].startswith("mark_"):
                continue
            low, high = sizes[told["kinds"][kind]]
            corners = np.array([[(low, high)[i][0], (low, high)[j][1], (low, high)[k][2]] for i in (0, 1) for j in (0, 1) for k in (0, 1)]) * [size, size * tall, size]
            corners = turned(corners, turn) + [x, y, z] + station["at"]
            faces = [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5)]
            found += [corners[[a, b, c]] for p, q, r, s in faces for a, b, c in ((p, q, r), (p, r, s))]
    return np.array(found).reshape(-1, 3, 3)


def bench_triangles(name: str) -> np.ndarray:
    """The benches of a station as they are drawn, in the world, for pipeline/people_benches.py to seat people on."""
    if not OUT.exists():
        return np.empty((0, 3, 3))
    gltf, binary = glb_json(MODELS)

    shapes = {}
    for node in gltf["nodes"]:
        if node["name"].startswith("bench_"):
            part = gltf["meshes"][node["mesh"]]["primitives"][0]
            shapes[node["name"]] = accessor(gltf, binary, part["attributes"]["POSITION"]).astype(float)[accessor(gltf, binary, part["indices"])[:, 0].astype(int)]
    told = json.loads(OUT.read_text())
    found = [np.empty((0, 3, 3))]
    for station in (told["stations"][key] for key in (name, name + LOWER, name + ACROSS, name + OTHER) if key in told["stations"]):
        for kind, x, y, z, *turn, size, tall in station["things"]:
            if told["kinds"][kind] in shapes:
                found.append((turned(shapes[told["kinds"][kind]] * [size, size * tall, size], turn) + [x, y, z] + station["at"]).reshape(-1, 3, 3))
    return np.concatenate(found)


def dressed(args: tuple) -> tuple[str, dict]:
    key, boxes, clear, old, way = args
    dresser = Dresser(key, boxes, clear)
    return key, dresser.rebench(old) if way == "--benches" else dresser.more(old) if way == "--more" else dresser.dress()


def main() -> None:
    way = next((word for word in sys.argv[1:] if word in ("--benches", "--more")), "")
    wanted = next((word for word in sys.argv[1:] if not word.startswith("--")), "")
    boxes = kind_boxes()
    clear = json.loads(subprocess.run(["node", "scripts/platform-keep-clear.mjs"], cwd=ROOT / "sim", check=True, capture_output=True, text=True).stdout)
    keys = [*MIX, *(name for name in clear if name.endswith(LOWER)), *(f"{name}{ACROSS}" for name in MIX if clear[name]["platform"].get("kind") == "side" and name not in ("Millbrae",)), *(f"{name}{OTHER}" for name in OTHER_EDGES)]
    kinds = list(boxes)
    old = json.loads(OUT.read_text()) if OUT.exists() else {"kinds": kinds, "stations": {}}
    # the kinds are told apart by name, so that a new one in dressing.glb does not undo the stations that are not laid again
    assert set(old["kinds"]) <= set(kinds), f"no longer in {MODELS.name}: {set(old['kinds']) - set(kinds)}"
    named = {key: station | {"things": [[old["kinds"][thing[0]], *thing[1:]] for thing in station["things"]]} for key, station in old["stations"].items()}
    stations = {key: station | {"things": [[kinds.index(thing[0]), *thing[1:]] for thing in station["things"]]} for key, station in named.items()}
    with ProcessPoolExecutor(3) as pool:
        for key, found in pool.map(dressed, [(key, boxes, clear, named.get(key), way) for key in keys if wanted in key and (way != "--benches" or key in BENCHES or any(FIXED.match(thing[0]) for thing in named.get(key, {}).get("things", [])))]):
            stations[key] = found | {"things": [[kinds.index(thing[0]), *thing[1:]] for thing in found["things"]]}
    rows = [f" {json.dumps(key)}: {json.dumps(stations[key], separators=(',', ':'))}" for key in keys if key in stations]
    OUT.write_text(f'{{"what": "Small things in the stations; see pipeline/place_dressing.py", "kinds": {json.dumps(kinds)}, "stations": {{\n' + ",\n".join(rows) + "\n}}\n")
    print("wrote", OUT, f"{OUT.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
