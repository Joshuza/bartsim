"""Where people can sit on the Red line's platforms, for sim/src/people.js.

The stations' builders merge each station into a few big meshes, so a bench has no name in the finished model. This
finds them again: level faces at seat height above a platform's floor, joined into patches the size of a bench: a slab,
a round drum, or a wide seat round a column. It writes assets/people/seats.json, in the Red north frame (see
people_platforms.py):

  stations -> name -> [[s, l, turn], ...]
  s, l  the point under the sitter's hips: along the track, and metres from it toward the platform
  turn  where the sitter faces, degrees from the way s grows toward the platform

Seats on the two sides of a narrow bench are back to back and cannot both be used: the simulator keeps sitters apart.
Run it from the repo root after a station was built again:  python3 pipeline/people_benches.py
"""
from __future__ import annotations

import json
import math
import os
import subprocess
from pathlib import Path

import numpy as np

from glb_file import accessor, read_glb

ROOT = Path(__file__).resolve().parent.parent
SF, PEOPLE = ROOT / "assets" / "sf", ROOT / "assets" / "people"
OUT = Path(os.environ.get("SEATS_OUT", PEOPLE / "seats.json"))
CELL_M = 0.05
CHUNK_CELLS = 2_000_000  # to_track: points x line segments compared in one pass, about 32 MB per array
SEAT_M = (0.42, 0.50)  # seat tops over the floor; the sitting clip is made for 0.46 (blender/build_people_rocketbox.py SEAT_M)
LONG_M, DEEP_M = (0.85, 10.0), (0.44, 3.10)  # the sizes a bench can have; the steps of stairs and escalators are narrower
FULL = 0.60  # a bench's top fills at least this share of its rectangle, with a column through it or without
APART_M = 0.62  # from one sitter to the next
# The hips from the front edge, and at least this far from the far edge or a backrest. The sitting clips have the back
# of the shins 0.27 to 0.32 m in front of the hips (measured on all 13 who sit), so further in the legs go into the bench.
HIPS_IN_M, HIPS_BACK_M = 0.27, 0.14
FOOT_M = 1.0  # nearer than this to the foot of a stair or escalator it is a step, not a bench (Glen Park)
BACK_M = (0.15, 0.60)  # a backrest stands this high over the seat


def line_points(name: str) -> np.ndarray:
    """A centre line as rows of s, x, y (up), z in the simulator's axes."""
    p = np.array([row[:4] for row in json.loads((SF / f"{name}.json").read_text())["points"]])
    return np.c_[p[:, 0], p[:, 1], p[:, 3], -p[:, 2]]


def to_track(points: np.ndarray, line: np.ndarray) -> np.ndarray:
    """Points of the world as s along the track, metres left of it, and height over the rail."""
    steps = line[1:, 1:] - line[:-1, 1:]
    flat = steps[:, [0, 2]]
    length = np.linalg.norm(flat, axis=1)
    middle = (line[1:, [1, 3]] + line[:-1, [1, 3]]) / 2
    out = np.empty((len(points), 3))
    step = max(1, CHUNK_CELLS // len(middle))  # points per pass: against the whole Red Line, 4000 at once held 3.7 GB
    for a in range(0, len(points), step):
        part = points[a:a + step]
        k = ((part[:, None, [0, 2]] - middle[None]) ** 2).sum(2).argmin(1)
        ahead, off = flat[k] / length[k, None], part[:, [0, 2]] - line[k][:, [1, 3]]
        along = (off * ahead).sum(1)
        share = along / length[k]
        out[a:a + step] = np.c_[line[k, 0] + share * (line[k + 1, 0] - line[k, 0]),
                                off[:, 0] * ahead[:, 1] - off[:, 1] * ahead[:, 0], part[:, 1] - (line[k, 2] + share * steps[k, 1])]
    return out


def turned(points: np.ndarray, q: list) -> np.ndarray:
    """Points turned by a quaternion (x, y, z, w)."""
    u, w = np.array(q[:3]), q[3]
    return points + 2 * np.cross(u, np.cross(u, points) + w * points)


def triangles(path: Path) -> np.ndarray:
    """Every triangle of a station model, as three corners in the world. Each piece of a station is one top node."""
    gltf, binary = read_glb(path)

    found = []
    for node in gltf["nodes"]:
        assert "matrix" not in node and "scale" not in node and "children" not in node, (path, node.get("name"))
        for part in gltf["meshes"][node["mesh"]]["primitives"] if "mesh" in node else []:
            corners = turned(accessor(gltf, binary, part["attributes"]["POSITION"]), node.get("rotation", [0, 0, 0, 1])) + node.get("translation", [0, 0, 0])
            found.append(corners[accessor(gltf, binary, part["indices"])[:, 0].astype(int)].reshape(-1, 3, 3))
    return np.concatenate(found)


def cover(flat: np.ndarray) -> dict:
    """The cells of a grid that level triangles cover, each with the height it is covered at."""
    cells = {}
    for t in flat:
        low, high = np.floor(t[:, :2].min(0) / CELL_M).astype(int), np.ceil(t[:, :2].max(0) / CELL_M).astype(int)
        if (high - low).max() > 400:
            continue  # a floor
        x, y = np.meshgrid(np.arange(low[0], high[0]), np.arange(low[1], high[1]), indexing="ij")
        p = np.stack([(x + 0.5) * CELL_M, (y + 0.5) * CELL_M], -1)
        a, b, c = t[:, :2]
        side = lambda u, v: (v[0] - u[0]) * (p[..., 1] - u[1]) - (v[1] - u[1]) * (p[..., 0] - u[0])  # noqa: E731
        s = np.stack([side(a, b), side(b, c), side(c, a)])
        inside = (s >= -1e-9).all(0) | (s <= 1e-9).all(0)
        for i, j in zip(x[inside], y[inside]):
            cells[(int(i), int(j))] = float(t[:, 2].mean())
    return cells


def patches(cells: dict) -> list:
    """Cells that touch each other, as (low s, low l, high s, high l, share filled, share of the corners filled, height)."""
    left, found = set(cells), []
    while left:
        stack, group = [left.pop()], []
        while stack:
            i, j = stack.pop()
            group.append((i, j))
            for n in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if n in left:
                    left.remove(n)
                    stack.append(n)
        g = np.array(group)
        low, high = g.min(0), g.max(0) + 1
        near = np.minimum(g - low, high - 1 - g) < 0.1 * (high - low)  # in the outer tenth, both ways
        found.append((*(low * CELL_M), *(high * CELL_M), len(g) / np.prod(high - low), near.all(1).mean() * len(g) / (0.04 * np.prod(high - low)),
                      float(np.median([cells[c] for c in group]))))
    return found


def back_at(here: np.ndarray, box: tuple, seat: float, across: int) -> float | None:
    """How far across a bench its backrest stands, from its low edge, or None for a bench without one."""
    middle = here.mean(1)
    low, high = np.array(box[:2]), np.array(box[2:])
    over = (middle[:, 2] > seat + BACK_M[0]) & (middle[:, 2] < seat + BACK_M[1]) & (middle[:, :2] > low - 0.15).all(1) & (middle[:, :2] < high + 0.15).all(1)
    along = 1 - across
    if not over.any() or np.ptp(here[over][..., along]) < 0.6 * (high - low)[along]:
        return None  # nothing, or only a column
    return float(middle[over, across].mean() - low[across])


def round_seats(low: np.ndarray, high: np.ndarray) -> list:
    """Sitters round the edge of a drum, facing out."""
    middle, radius = (low + high) / 2, (high - low).mean() / 2 - HIPS_IN_M
    count = max(3, int(2 * math.pi * max(radius, 0.35) / APART_M))
    turns = [2 * math.pi * (k + 0.5) / count for k in range(count)]
    return [(middle[0] + radius * math.cos(a), middle[1] + radius * math.sin(a), math.degrees(a)) for a in turns]


def slab_seats(low: np.ndarray, high: np.ndarray, back: float | None, across: int) -> list:
    """Sitters along both long sides of a slab, facing out, but none where a backrest is in front of them."""
    deep, long = (high - low)[across], (high - low)[1 - across]
    count = int((long - 0.1) // APART_M)
    places = [low[1 - across] + long / 2 + (k - (count - 1) / 2) * APART_M for k in range(count)]
    found = []
    for way in (-1, 1):
        room = deep if back is None else back if way < 0 else deep - back  # from this side's edge to the far edge or the backrest
        if room < DEEP_M[0] - 0.10:
            continue
        hips = min(HIPS_IN_M, room - HIPS_BACK_M)
        at = low[across] + hips if way < 0 else high[across] - hips
        turn = (90 if across else 0) * way + (180 if way < 0 and not across else 0)
        found += [(p, at, turn) if across else (at, p, turn) for p in places]
    return found


def seats(path: Path, line: np.ndarray, top: float, more: np.ndarray) -> tuple:
    """Every seat of a station, and how many benches they are on. more: the benches that are not in its model."""
    tris = np.concatenate([triangles(path), more])
    flat = tris[..., [0, 2]]
    close = ((line[:, [1, 3]] > flat.min((0, 1)) - 50) & (line[:, [1, 3]] < flat.max((0, 1)) + 50)).all(1)
    here = to_track(tris.reshape(-1, 3), line[close]).reshape(-1, 3, 3)
    height = here[..., 2] - top
    level = (np.ptp(height, axis=1) < 0.02) & (height.mean(1) > SEAT_M[0]) & (height.mean(1) < SEAT_M[1])
    up = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])[:, 1] > 0
    found, count = [], 0
    for s0, l0, s1, l1, full, corners, seat in patches(cover(here[level & up])):
        low, high = np.array([s0, l0]), np.array([s1, l1])
        long, deep = (high - low).max(), (high - low).min()
        if not (LONG_M[0] <= long <= LONG_M[1] and DEEP_M[0] <= deep <= DEEP_M[1] and full >= FULL):
            continue
        count += 1
        across = int((high - low).argmin()) if long >= 1.0 else 1  # on Ashby's small square slabs people face the tracks
        if corners < 0.5 and long < 1.1 * deep:
            found += round_seats(low, high)
        else:
            found += slab_seats(low, high, back_at(here, (*low, *high), seat, across), across)
    return found, count


# the San Francisco models and West Oakland's keep the short names they were first built under
SHORT = {"16th Street / Mission": "16th_mission", "24th Street / Mission": "24th_mission", "Balboa Park": "balboa_park",
         "Civic Center / UN Plaza": "civic_center", "Embarcadero": "embarcadero", "Glen Park": "glen_park",
         "Montgomery Street": "montgomery", "Powell Street": "powell", "West Oakland": "west_oakland"}
# Platform top over the rail: BART's 3.250 ft (Facilities Standards R2.1, figure 13), for a station whose own is not in platforms_red.json
TOP_M = 0.991


def model_of(name: str) -> Path:
    slug = SHORT.get(name) or "red_" + "_".join("".join(c if c.isalnum() else " " for c in name.lower()).split())
    return SF / "stations" / f"{slug}.glb"


def lower_levels(names: dict) -> dict:
    """The seats of 12th and 19th St's lower platforms, found along their own track and turned so that s runs as on the island
    (people_floors.py lower_levels)."""
    from place_dressing import LOWER, SOUTH, bench_triangles
    line, found = line_points(SOUTH), {}
    for st in json.loads((SF / f"{SOUTH}.json").read_text())["stations"]:
        name = st["name"]
        if name not in names or not name.startswith(("12th", "19th")):
            continue
        all_seats, count = seats(model_of(name), line, TOP_M, bench_triangles(name))
        way = -1 if st.get("platform_side") == "right" else 1
        found[name + LOWER] = sorted([round(float(st["s_main_center"] - (s - st["s_center"])), 2), round(float(way * l), 2),
                                      round(math.degrees(math.atan2(way * math.sin(math.radians(turn)), -math.cos(math.radians(turn)))))] for s, l, turn in all_seats)
        print(f"{name + LOWER:50s} {count:3d} benches {len(found[name + LOWER]):4d} seats")
    return found


def main() -> None:
    from place_dressing import bench_triangles  # here, because that file reads this one
    names = json.loads((PEOPLE / "platforms_red.json").read_text())["stations"]
    lines = {"Millbrae": line_points("centerline_red_millbrae"), None: line_points("centerline_red")}
    listed = [st for f in ("centerline_red", "centerline_red_millbrae") for st in json.loads((SF / f"{f}.json").read_text())["stations"]]
    sides = {st["name"]: st.get("platform_side") for st in listed}
    clear = json.loads(subprocess.run(["node", "scripts/platform-keep-clear.mjs"], cwd=ROOT / "sim", check=True, capture_output=True, text=True).stdout)
    found = {}
    for name in names:
        all_seats, count = seats(model_of(name), lines.get(name, lines[None]), names[name].get("platform", {}).get("top", TOP_M), bench_triangles(name))
        way = -1 if sides[name] == "right" else 1  # as in platforms_red.json, l grows toward the platform
        feet = [(foot["s"], foot["l"]) for foot in clear[name]["exits"]]
        found[name] = sorted([round(float(s), 2), round(float(way * l), 2), round(float(way * turn))] for s, l, turn in all_seats
                             if all(math.dist((s, way * l), foot) > FOOT_M for foot in feet))
        print(f"{name:34s} {count:3d} benches {len(found[name]):4d} seats")
    found |= lower_levels(names)
    rows = [f" {json.dumps(k)}: {json.dumps(v)}" for k, v in found.items() if v]
    what = "Seats on the platforms (pipeline/people_benches.py), in the Red north frame: [s, metres from the track toward the platform, degrees the sitter faces]."
    OUT.write_text(f'{{"what": {json.dumps(what)}, "stations": {{\n' + ",\n".join(rows) + "\n}}\n")


if __name__ == "__main__":
    main()
