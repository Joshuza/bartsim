"""Where a person can walk on every Red line platform, read from the finished station models.

The game's passengers used to go round boxes typed by hand. Where the models had moved on, they walked into
walls. Here the model itself says where the floor is and what stands on it:

  1. every surface near the platform is sorted into cells of 10 cm (s along the track, l metres from the
     track toward the platform, height over the platform floor);
  2. a spot is free if it has floor, and nothing solid between knee and head within a body's half width;
  3. of the free spots only those that can be reached on foot from the platform edge are kept, so nobody
     is sent into a closed room.

Written to assets/people/floors.json: for each station the corner (s0, l0), the size (ns, nl) and `runs`, the
lengths of the stretches blocked, free, blocked ... along s, one row of l after another, in cells of 20 cm.
`solid` says the same way which cells something stands in: the game uses no stair whose foot is closed off.
`roof` says the same way where something wider than a lamp post or a hanging sign stands overhead, so the game
lets only the people under open sky cast the sun's shadow.
`own` holds the platforms across the tracks where only other trains stop (Daly City's platform 3), in the same frame.
`model` is the model read and its size in bytes, so that sim/test-models/peopleFloor.test.js can tell when it has changed.
Run from the repo root after a station's model has changed, and pipeline/place_dressing.py for the same station before it:
  nice -n 15 python3 pipeline/people_floors.py [part of a station name]        about 20 s a station
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import binary_closing, binary_opening, distance_transform_edt, label

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "assets" / "people").is_dir())
sys.path.insert(0, str(ROOT / "pipeline"))
from people_benches import PEOPLE, SF, line_points, model_of, to_track, triangles  # noqa: E402
from place_dressing import boxes_of  # noqa: E402
from floors_stale import model_record  # noqa: E402

OUT = Path(os.environ.get("FLOORS_OUT", PEOPLE / "floors.json"))
CELL = 0.10
LOW, HIGH = -0.3, 1.9  # heights kept, over the platform floor
KNEE, HEAD = 0.25, 1.75  # what stands between these is in a walker's way
HIP = 0.55  # what reaches this high closes a stair's foot; the stair's own first steps are lower
BODY_M = 0.27  # from the middle of a walker to the nearest wall: half of 0.5 m shoulders, and a finger's width
EDGE_M = 0.35  # and to where the floor ends
# Ropes on posts stand 0.74 m from the edge beside SFO's stairs. Somebody in the middle of that gap clears them by BODY_M, but no
# whole cell does, and the south end of the platform would have no way out. So beside the edge there cells need only this much.
ROPED, ROPED_BODY_M, ROPED_M = "San Francisco International Airport", 0.17, 0.75
ROOF = (2.1, 20.0)  # anything between these heights over the floor keeps the sun off whoever stands under it
LOWER = " (lower level)"  # 12th and 19th St have a second floor for the trains toward Millbrae: sim/src/peoplePlacement.js LOWER_LEVEL
LOWER_TOP, LOWER_EDGE, LOWER_REACH = 0.991, 1.616, 9.2  # its floor over its own rail, its edge and the back of its stair openings
# Daly City's platform 3 across the tracks, where trains end: sim/src/peoplePlacement.js OWN_PLATFORMS. Its edge, the back of its ways down, and
# where its map starts, between the middle and the west track.
OWN = {"Daly City": {"edge": 16.966, "reach": 18.6, "from": 15.0}}
SIGN = np.ones((9, 9), dtype=bool)  # narrower than 90 cm it is a lamp, a post or a sign: someone passing under it would lose and regain a shadow
KEEP = 2  # cells of the result are this many of the fine ones wide


def listed() -> dict:
    """Every Red station's row of the centre line files; SFO is in both, and its model is on the main line."""
    rows = [st for f in ("centerline_red_millbrae", "centerline_red") for st in json.loads((SF / f"{f}.json").read_text())["stations"]]
    return {st["name"]: st for st in rows}


def samples(tris: np.ndarray):
    """Points spread over triangles at most 7 cm apart, in lots that fit in memory."""
    sides = np.linalg.norm(tris - np.roll(tris, 1, axis=1), axis=2).max(1)
    steps = np.maximum(1, np.ceil(sides / 0.07)).astype(int)
    steps = np.where(steps > 8, (2 ** np.ceil(np.log2(steps))).astype(int), steps)  # fewer different sizes
    for n in np.unique(steps):
        i, j = np.meshgrid(np.arange(n + 1), np.arange(n + 1), indexing="ij")
        keep = i + j <= n
        a, b = i[keep] / n, j[keep] / n
        weights = np.stack([1 - a - b, a, b], 1)
        lot = tris[steps == n]
        size = max(1, 3_000_000 // len(weights))
        for k in range(0, len(lot), size):
            yield np.einsum("pc,tcx->tpx", weights, lot[k:k + size]).reshape(-1, 3)


def surfaces(name: str, st: dict, line: np.ndarray, top: float, reach: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The 10 cm cells the model has a surface in, the corner of the first one (s, l, height), and the columns with a roof."""
    annex = model_of(name).with_name(model_of(name).stem + "_concourse.glb")  # SFO's terminal end is a model of its own
    parts = [triangles(model_of(name)), boxes_of(name), *([triangles(annex)] if annex.is_file() else [])]  # and the cones, cabinets and the like that stand in it
    tris = np.concatenate(parts)
    flat = tris[..., [0, 2]]
    close = ((line[:, [1, 3]] > flat.min((0, 1)) - 50) & (line[:, [1, 3]] < flat.max((0, 1)) + 50)).all(1)
    here = to_track(tris.reshape(-1, 3), line[close]).reshape(-1, 3, 3)
    if st.get("platform_side") == "right":
        here[..., 1] *= -1
    here[..., 2] -= top
    low = np.array([st["s_platform_start"] - 12, -2.0, LOW])
    size = np.array([int((st["s_platform_end"] + 12 - low[0]) / CELL), int((reach + 4 - low[1]) / CELL), int(round((HIGH - LOW) / CELL))])
    inside = (here.max(1) > low).all(1) & (here.min(1) < low + size * CELL).all(1)
    grid = np.zeros(size, dtype=bool)
    for points in samples(here[inside]):
        cell = np.floor((points - low) / CELL).astype(int)
        ok = ((cell >= 0) & (cell < size)).all(1)
        grid[tuple(cell[ok].T)] = True
    over = np.zeros(size[:2], dtype=bool)
    plan = (here[..., :2].max(1) > low[:2]).all(1) & (here[..., :2].min(1) < low[:2] + size[:2] * CELL).all(1)
    for points in samples(here[plan & (here[..., 2].max(1) > ROOF[0]) & (here[..., 2].min(1) < ROOF[1])]):
        points = points[(points[:, 2] > ROOF[0]) & (points[:, 2] < ROOF[1])]
        cell = np.floor((points[:, :2] - low[:2]) / CELL).astype(int)
        ok = ((cell >= 0) & (cell < size[:2])).all(1)
        over[tuple(cell[ok].T)] = True
    return grid, low, over


def roofed(over: np.ndarray) -> np.ndarray:
    """Cells of 20 cm under a roof: the gaps between samples closed, then posts and signs left out."""
    return coarse(binary_opening(binary_closing(over), SIGN)).any((1, 3))


def coarse(cells: np.ndarray) -> np.ndarray:
    """The fine cells in fours, to be joined with .all or .any over the axes 1 and 3."""
    ns, nl = (n // KEEP for n in cells.shape)
    return cells[:ns * KEEP, :nl * KEEP].reshape(ns, KEEP, nl, KEEP)


def walkable(grid: np.ndarray, low: np.ndarray, edge: float, roped_to: float | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Cells of 20 cm a walker's middle can be in, reached on foot from along the platform edge, and those with something solid.
    roped_to: l of an island's far edge, if ropes narrow the way along both its edges (ROPED)."""
    at = lambda h: int(round((h - low[2]) / CELL))  # noqa: E731
    solid = grid[..., at(KNEE):at(HEAD)].any(2)
    floor = grid[..., at(-0.2):at(0.2)].any(2)
    floor |= ~np.isfinite(distance_transform_edt(~floor)) | (distance_transform_edt(~floor) <= 1.5)  # single cells missed between two samples
    floor = distance_transform_edt(floor) * CELL > EDGE_M + 0.15
    room = distance_transform_edt(~solid) * CELL
    free = floor & (room > BODY_M)
    if roped_to is not None:
        l = low[1] + (np.arange(grid.shape[1]) + 0.5) * CELL
        free |= floor & (room > ROPED_BODY_M) & ((l < edge + ROPED_M) | (l > roped_to - ROPED_M))
    free = coarse(free).all((1, 3))
    regions, _ = label(free)
    row = int((edge + 0.75 - low[1]) / (CELL * KEEP))  # just behind the edge, where the doors are
    found, count = np.unique(regions[:, row][regions[:, row] > 0], return_counts=True)
    return np.isin(regions, found[count > 5 / (CELL * KEEP)]), coarse(grid[..., at(HIP):at(HEAD)].any(2)).any((1, 3))


def runs(free: np.ndarray) -> list[int]:
    """Lengths of the stretches blocked, free, blocked ... along s, row after row of l."""
    flat = np.concatenate([[False], free.T.ravel(), [False]])
    turns = np.flatnonzero(flat[1:] != flat[:-1])
    return np.diff(np.concatenate([[0], turns, [free.size]])).astype(int).tolist()


def lower_levels(wanted: str) -> dict:
    """The lower platforms, read along their own track (toward Millbrae) and turned so that s runs as on the island."""
    route, found = "centerline_red_toward_millbrae", {}
    for st in json.loads((SF / f"{route}.json").read_text())["stations"]:
        name = st["name"]
        if not name.startswith(("12th", "19th")) or wanted not in name:
            continue
        grid, low, _ = surfaces(name, st, line_points(route), LOWER_TOP, LOWER_REACH)
        free, solid = walkable(grid, low, LOWER_EDGE)
        s0 = st["s_main_center"] - (low[0] + free.shape[0] * CELL * KEEP - st["s_center"])
        found[name + LOWER] = {"s0": round(float(s0), 3), "l0": round(float(low[1]), 3), "ns": free.shape[0], "nl": free.shape[1],
                               "runs": runs(free[::-1]), "solid": runs(solid[::-1]), "model": model_record(model_of(name))}
        print(f"{name + LOWER:50s} {free.mean() * 100:4.0f} % free", flush=True)
    return found


def own_platforms(wanted: str) -> dict:
    """The platforms across the tracks (OWN), in the island's frame."""
    found, line = {}, line_points("centerline_red")
    for name, own in OWN.items():
        if wanted not in name:
            continue
        grid, low, over = surfaces(name, listed()[name], line, LOWER_TOP, own["reach"])
        skip = int((own["from"] - low[1]) / CELL)
        grid, over = grid[:, skip:], over[:, skip:]
        low = low + [0, skip * CELL, 0]
        free, solid = walkable(grid, low, own["edge"])
        found[name] = {"s0": round(float(low[0]), 3), "l0": round(float(low[1]), 3), "ns": free.shape[0], "nl": free.shape[1], "runs": runs(free), "solid": runs(solid),
                       "roof": runs(roofed(over)), "model": model_record(model_of(name))}
        print(f"{name + ', platform across':50s} {free.mean() * 100:4.0f} % free", flush=True)
    return found


def main() -> None:
    wanted = sys.argv[1] if len(sys.argv) > 1 else ""
    platforms = json.loads((PEOPLE / "platforms_red.json").read_text())["stations"]
    before = json.loads(OUT.read_text()) if OUT.exists() else {}
    stations, own = before.get("stations", {}), before.get("own", {})
    lines = {"Millbrae": line_points("centerline_red_millbrae"), None: line_points("centerline_red")}
    cache = os.environ.get("SOLID")  # tests of this file: grids made before, in place of the models
    for name, st in listed().items():
        if wanted not in name or name not in platforms:
            continue
        p = platforms[name].get("platform")
        reach = 2 * p["centre"] - p["edge"] if p and p["kind"] == "island" else (p["centre"] + 3 if p else 14.0)
        top, edge = (p["top"], p["edge"]) if p else (1.07, 1.66)
        if cache:
            d = np.load(Path(cache) / f"{name.replace('/', '_')}.npz")
            k = int(round((LOW - d["low"][2]) / CELL))
            grid = np.unpackbits(d["grid"], axis=2, count=int(d["size"][2])).astype(bool)[..., k:k + int(round((HIGH - LOW) / CELL))]
            low = np.array([*d["low"][:2], LOW])
            over = np.zeros(grid.shape[:2], dtype=bool)  # the grids made before stop under the roofs
        else:
            grid, low, over = surfaces(name, st, lines.get(name, lines[None]), top, reach)
        free, solid = walkable(grid, low, edge, reach if name == ROPED else None)
        stations[name] = {"s0": round(float(low[0]), 3), "l0": round(float(low[1]), 3), "ns": free.shape[0], "nl": free.shape[1], "runs": runs(free), "solid": runs(solid), "roof": runs(roofed(over)),
                          "model": model_record(model_of(name))}
        print(f"{name:36s} {free.mean() * 100:4.0f} % free, {len(stations[name]['runs'])} runs", flush=True)
    if not cache:
        stations |= lower_levels(wanted)
        own |= own_platforms(wanted)
    text = {**before, "what": "Where people can walk; see pipeline/people_floors.py", "cell": CELL * KEEP, "stations": stations, "own": own}  # and the lists others keep in the file
    part = OUT.with_name(OUT.name + ".part")  # swapped in whole, so a page never reads half of it
    part.write_text(json.dumps(text, separators=(",", ":")))
    os.replace(part, OUT)
    print("wrote", OUT, f"{OUT.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
