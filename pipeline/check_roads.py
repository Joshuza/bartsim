"""Finds roads and bridges that are torn, wavy, hanging or doubled, along the whole Red Line.

  tools/lidar/.venv/bin/python pipeline/check_roads.py            the plans and the built models; exit 1 if anything is wrong
  tools/lidar/.venv/bin/python pipeline/check_roads.py --plans DIR --models DIR    the same for copies elsewhere
  tools/lidar/.venv/bin/python pipeline/check_roads.py --check    the self-check

Run it after blender/build_open_air_freeway.py and after `npm run optimize`. Each fault is listed with its place
along the line (s), so it can be looked at from both directions.

On the plans (data/open_air/<stretch>/freeway.json), for each carriageway:
  end     a deck that stops in the air: no road goes on from it within a step of STEP_UP_M, and it has no abutment
  wave    the height leaves a smooth curve by more than WAVE_M within 20 m
  bend    the grade changes by more than BEND_MOST in a metre
  steep   a grade over STEEP (Caltrans's most for a ramp, 9 percent downhill on, index 204.3 and 504.2; streets 15)
  kink    the direction jumps by more than KINK_DEG between two points and not round a curve
  double  two carriageways less than DOUBLE_M apart in height over each other, which flicker
  clear   a deck less than CLEAR_M over another road it crosses, or cutting into it (below 0)
  buried  a road under the ground the near tiles draw (data/red_line/ground/near_s*.npz), within the tiles
On the models (assets/sf/open_air/freeway_*.glb and the copies the sim loads):
  stretched  a triangle with a side longer than its road's width could give it (on concrete, the widest road's)
  lean       a road surface that leans more than LEAN
  hole       a place on a deck of the plan, or where the next road goes on from its end, with no road surface within
             HOLE_M of its height
  grid       a copy whose points were rounded to steps over GRID_M (sim/scripts/optimize-models.mjs)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import shapely
from scipy.spatial import cKDTree

from street_surfaces import Ground
from glb_file import accessor, read_glb

ROOT = Path(__file__).resolve().parent.parent
PLANS, MODELS, GROUND = ROOT / "data" / "open_air", ROOT / "assets" / "sf" / "open_air", ROOT / "data" / "red_line" / "ground"
STEP_UP_M, ELEVATED_M = 0.15, 1.5
WAVE_M, BEND_MOST, KINK_DEG = 0.05, 1 / 200, 2.5  # this bend leaves a straight line by 1.5 cm in 10 m
STEEP, STEEP_STREET = 0.09, 0.15
DOUBLE_M, CLEAR_M = 0.03, 4.5
CROSSES_M = 1.0  # roads that cross and differ by less than this in height meet there, as at a junction
DOUBLE_LEAST = 3  # points in a row: a ramp that climbs through another road's level shares it at one place only
LEAN, GRID_M = 0.25, 0.025
POINT_M = 7.6  # the points of a plan are at most this far apart, so a sound triangle is no longer than this and its road's width give
TAPER_M = 45.0  # this near a joint a road may widen to the widest road that ends there (blender/build_open_air_freeway.py, flares)
HOLE_M, BURIED_M, UNDER_HILL_M = 0.3, 0.02, 3.0  # ground higher than UNDER_HILL_M over a road is a hill it passes under
JOINT_M, STRAIGHT_ON, PAST_M = 1.0, 0.85, (0.05, 0.15, 0.25)  # a road that starts this near a deck's end and runs this straight on; tried so far past the end
OFFS = (-0.8, -0.4, 0.0, 0.4, 0.8)  # where across a road it is tried, in half widths
WINDOW_M = 20.0
SEAM_M = 0.02  # the plans are rounded to centimetres, so two decks on one edge can leave a seam of a few millimetres


class Track:
    """Where along the line a point is: the three Red centre lines."""

    def __init__(self) -> None:
        lines = [np.array(json.loads((ROOT / "assets" / "sf" / f"centerline_{n}.json").read_text())["points"]) for n in ("red", "red_other", "red_millbrae")]
        self.s = np.concatenate([p[:, 4] if n == 1 else p[:, 0] for n, p in enumerate(lines)])
        self.xyz = np.vstack([p[:, 1:4] for p in lines])
        self.tree = cKDTree(self.xyz[:, :2])

    def place(self, xy: np.ndarray) -> tuple[int, int]:
        far, i = self.tree.query(xy)
        return int(round(self.s[i])), int(round(far))


def load(folder: Path) -> list[dict]:
    return [{**c, "plan": p.parent.name, "xyz": np.array([q[:3] for q in c["points"]], float), "over": np.array([q[2] - q[3] for q in c["points"]]), "near": [bool(q[4]) for q in c["points"]]}
            for p in sorted(folder.glob("*/freeway.json")) for c in json.loads(p.read_text())["carriageways"]]


def along(p: np.ndarray) -> np.ndarray:
    return np.r_[0.0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]


def wave(p: np.ndarray) -> tuple[float, int]:
    """How far the height leaves the nearest smooth curve (a parabola) within any WINDOW_M, and at which point."""
    run = along(p)
    if run[-1] < WINDOW_M:
        return 0.0, 0
    at = np.arange(0, run[-1], 1.0)
    z = np.interp(at, run, p[:, 2])
    n = int(WINDOW_M) + 1
    if len(z) < n:
        return 0.0, 0
    x = np.linspace(-1, 1, n)
    basis = np.linalg.qr(np.column_stack([np.ones(n), x, x * x]))[0]
    w = np.lib.stride_tricks.sliding_window_view(z, n)
    off = np.abs(w - (w @ basis) @ basis.T).max(1)
    k = int(off.argmax())
    return float(off[k]), int(np.searchsorted(run, at[k] + WINDOW_M / 2).clip(0, len(p) - 1))


def bend(p: np.ndarray) -> tuple[float, int]:
    """The fastest change of grade, per metre."""
    run = along(p)
    grade, mid = np.diff(p[:, 2]) / np.maximum(np.diff(run), 1.0), (run[1:] + run[:-1]) / 2
    if len(grade) < 2:
        return 0.0, 0
    rate = np.abs(np.diff(grade)) / np.maximum(np.diff(mid), 2.5)
    return float(rate.max()), int(rate.argmax()) + 1


def kink(p: np.ndarray) -> tuple[float, int]:
    """The largest turn at one point over those at the points beside it, in degrees; street corners (over 35) are meant."""
    d = np.diff(p[:, :2], axis=0)
    turn = np.degrees((np.diff(np.arctan2(d[:, 1], d[:, 0])) + np.pi) % (2 * np.pi) - np.pi)
    if len(turn) < 3:
        return 0.0, 0
    turn = np.where(np.abs(turn) > 35, 0, turn)
    lone = np.abs(turn[1:-1] - (turn[:-2] + turn[2:]) / 2)
    return float(lone.max()), int(lone.argmax()) + 2


def shape_faults(c: dict) -> list[tuple[str, int, float]]:
    """(fault, point, how much) for one carriageway by itself."""
    p, out = c["xyz"], []
    for name, (much, k), most in (("wave", wave(p), WAVE_M), ("bend", bend(p), BEND_MOST), ("kink", kink(p), KINK_DEG)):
        if much > most:
            out.append((name, k, much))
    grade = np.abs(np.diff(p[:, 2])) / np.maximum(np.diff(along(p)), 1.0)
    if grade.max() > (STEEP if c["road"].isdigit() else STEEP_STREET):
        out.append(("steep", int(grade.argmax()), float(grade.max())))
    return out


def between_faults(ways: list[dict]) -> list[tuple[int, str, int, float, int]]:
    """(carriageway, fault, point, how much, the other carriageway or -1) for ends in the air and decks that double or foul each other."""
    xyz = np.vstack([c["xyz"] for c in ways])
    way = np.concatenate([np.full(len(c["xyz"]), k) for k, c in enumerate(ways)])
    half = np.array([c["width"] / 2 for c in ways])
    bridge, depth = np.array([c["bridge"] for c in ways]), np.array([c["depth"] for c in ways])
    ahead = np.vstack([np.gradient(c["xyz"][:, :2], axis=0) for c in ways])
    ahead /= np.maximum(np.hypot(*ahead.T), 1e-9)[:, None]
    climb = np.concatenate([np.gradient(c["xyz"][:, 2]) / np.maximum(np.hypot(*np.gradient(c["xyz"][:, :2], axis=0).T), 1.0) for c in ways])
    tree, out = cKDTree(xyz[:, :2]), []
    for k, c in enumerate(ways):
        for e in (0, -1):
            q = c["xyz"][e]
            if not c["bridge"] or c["over"][e] < ELEVATED_M or c.get("walls", [False, False])[e]:
                continue
            near = [j for j in tree.query_ball_point(q[:2], 14) if way[j] != k and np.hypot(*(xyz[j, :2] - q[:2])) < half[way[j]] + 3]
            step = min((abs(xyz[j, 2] - q[2]) for j in near), default=99.0)
            if step > STEP_UP_M:
                out.append((k, "end", e % len(c["xyz"]), float(step), -1))
    worst: dict[tuple[int, int, str], tuple[float, int]] = {}
    shared: dict[tuple[int, int], set[int]] = {}
    for i, j in tree.query_pairs(8.0):
        for a, b in ((i, j), (j, i)):
            wa, wb = way[a], way[b]
            if wa == wb:
                continue
            side = abs(ahead[b][0] * (xyz[a] - xyz[b])[1] - ahead[b][1] * (xyz[a] - xyz[b])[0])
            gap, beside = float(xyz[a, 2] - xyz[b, 2] - climb[b] * (ahead[b] @ (xyz[a] - xyz[b])[:2])), abs(float(ahead[a] @ ahead[b])) > 0.9
            if side > half[wa] + half[wb] - 0.5:
                continue
            if beside and wa < wb and abs(gap) < DOUBLE_M and min(end_distance(ways[w], i) for w, i in ((wa, xyz[a]), (wb, xyz[b]))) > 12:
                shared.setdefault((wa, wb), set()).add(int(a))
                key, much = (wa, wb, "double"), abs(gap)
            elif not beside and bridge[wa] and gap > CROSSES_M and gap - depth[wa] < CLEAR_M - 1.0:
                key, much = (wa, wb, "clear"), gap - depth[wa]
            else:
                continue
            at = a - int(np.flatnonzero(way == wa)[0])
            worst[key] = min(worst.get(key, (99.0, 0)), (much, at))
    return out + [(k, name, at, much, on) for (k, on, name), (much, at) in worst.items() if name != "double" or len(shared[k, on]) >= DOUBLE_LEAST]


def end_distance(c: dict, q: np.ndarray) -> float:
    return float(min(np.hypot(*(c["xyz"][e, :2] - q[:2])) for e in (0, -1)))


def across(c: dict, off: float) -> np.ndarray:
    """The middles between a carriageway's points, off half widths to its left, with their height."""
    p = c["xyz"]
    d = np.diff(p[:, :2], axis=0)
    left = np.column_stack([-d[:, 1], d[:, 0]]) / np.maximum(np.hypot(*d.T), 1e-9)[:, None]
    return np.column_stack([(p[1:, :2] + p[:-1, :2]) / 2 + off * c["width"] / 2 * left, (p[1:, 2] + p[:-1, 2]) / 2])


def joints(ways: list[dict]) -> np.ndarray:
    """Places just past the end of each deck from which another road goes straight on: a crack there shows the sky."""
    ends = [(k, c["xyz"][e], c["xyz"][e, :2] - c["xyz"][1 if e == 0 else -2, :2], c["width"]) for k, c in enumerate(ways) if len(c["xyz"]) > 1
            for e in (0, -1) if c["bridge"] or all(c["near"][:2] if e == 0 else c["near"][-2:])]  # a road on the ground is only drawn near the track
    ends = [(k, q, d / max(float(np.hypot(*d)), 1e-9), w) for k, q, d, w in ends]  # d points out of the road
    out = [np.empty((0, 3))]
    for k, q, d, w in ends:
        on = [other for j, p, back, other in ends if j != k and np.hypot(*(p[:2] - q[:2])) < JOINT_M and abs(p[2] - q[2]) < HOLE_M / 2 and d @ back < -STRAIGHT_ON]
        if ways[k]["bridge"] and on:
            half = min(w, max(on)) / 2
            out.append(np.array([[*(q[:2] + past * d + off * half * np.array([-d[1], d[0]])), q[2]] for past in PAST_M for off in OFFS]))
    return np.vstack(out)


def holes(road: np.ndarray, ways: list[dict]) -> list[tuple[str, np.ndarray, float]]:
    """The places on the decks of a plan with no road there. road: (n, 3, 3) its model's triangles, east, north and up."""
    out, ok = [], shapely.STRtree(shapely.polygons(road[:, :, :2]))
    for spots in [joints(ways)] + [np.vstack([across(c, o) for o in OFFS]) for c in ways if c["bridge"] and len(c["xyz"]) > 1]:
        at, tri = ok.query(shapely.points(spots[:, :2]), predicate="dwithin", distance=SEAM_M)
        a, b, d = road[tri].transpose(1, 0, 2)
        n = np.cross(b - a, d - a)
        flat = np.abs(n[:, 2]) < 1e-9
        z = a[:, 2] - ((spots[at, 0] - a[:, 0]) * n[:, 0] + (spots[at, 1] - a[:, 1]) * n[:, 1]) / np.where(flat, 1.0, n[:, 2])
        there = np.zeros(len(spots), bool)
        there[at[~flat & (np.abs(z - spots[at, 2]) < HOLE_M)]] = True
        out += [("hole", q[:2], 0.0) for q in spots[~there]]
    return out


def buried_faults(ways: list[dict], tiles: list[Ground]) -> list[tuple[int, str, int, float, int]]:
    """Where the drawn ground lies over a road."""
    out = []
    for k, c in enumerate(ways):
        if len(c["xyz"]) < 2:
            continue
        spots = np.stack([across(c, o) for o in OFFS])
        ground = np.full(spots.shape[:2], np.nan).ravel()
        for g in tiles:
            none = np.flatnonzero(np.isnan(ground))
            ground[none] = g.height(spots.reshape(-1, 3)[none, :2])
        over = ground.reshape(spots.shape[:2]) - spots[:, :, 2]
        over = np.where((over > BURIED_M) & (over < UNDER_HILL_M), over, 0).max(0)
        if over.any():
            out.append((k, "buried", int(over.argmax()), float(over.max()), -1))
    return out


def widths(own: float, mid: np.ndarray, ways: list[dict]) -> np.ndarray:
    """How wide a road may be at each of the places mid: its own width, or near a joint that of the widest road there."""
    ends = [(c["xyz"][e, :2], c["width"]) for c in ways if len(c["xyz"]) > 1 for e in (0, -1)]
    out = np.full(len(mid), float(own))
    at, wide = np.array([q for q, _ in ends]).reshape(-1, 2), np.array([w for _, w in ends])
    tree = cKDTree(at) if len(at) else None
    joint = np.array([wide[tree.query_ball_point(q, JOINT_M)].max() for q in at])
    for k in np.flatnonzero(joint > own):
        out[np.hypot(*(mid - at[k]).T) < TAPER_M] = np.maximum(out[np.hypot(*(mid - at[k]).T) < TAPER_M], joint[k])
    return out


def model_faults(path: Path, ways: list[dict]) -> list[tuple[str, np.ndarray, float]]:
    """(fault, place east and north, how much) in one built model, y up and north to -z as glTF has it. ways: its plan."""
    doc, blob = read_glb(path)
    out, roads = [], []
    widest = {f"oa_freeway_road_{c['road']}": c["width"] for c in ways}  # a road's picture says how wide it is
    for mesh in doc["meshes"]:
        for prim in mesh["primitives"]:
            v = accessor(doc, blob, prim["attributes"]["POSITION"]).astype(float)
            t = v[accessor(doc, blob, prim["indices"]).reshape(-1, 3)]
            name = doc["materials"][prim["material"]]["name"] if "material" in prim else ""
            side = np.linalg.norm(t - np.roll(t, 1, axis=1), axis=2)
            normal = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
            level = normal[:, 1] / np.maximum(np.linalg.norm(normal, axis=1), 1e-9)
            road, middle = "road" in name, t.mean(1)[:, [0, 2]] * (1, -1)
            longest = np.hypot(widths(widest.get(name, max(widest.values(), default=0.0)), middle, ways), POINT_M)
            if road:
                roads.append(np.stack([t[:, :, 0], -t[:, :, 2], t[:, :, 1]], axis=2))
            for fault, much, bad in (("stretched", side.max(1), side.max(1) > longest), ("lean", np.sqrt(np.maximum(1 - level ** 2, 0)), road & (np.abs(level) < np.sqrt(1 - LEAN ** 2)) & (np.linalg.norm(normal, axis=1) > 0.05))):
                for k in np.flatnonzero(bad):
                    mid = t[k].mean(0)
                    out.append((fault, np.array([mid[0], -mid[2]]), float(much[k])))
    if not roads:
        return out
    drawn = np.vstack(roads)
    south, north = drawn[:, :, 1].min() - POINT_M, drawn[:, :, 1].max() + POINT_M  # a long plan's model is in two parts (blender/cut_freeway.py)
    return out + holes(drawn, [c for c in ways if south <= c["xyz"][0, 1] <= north])


def grid(path: Path) -> float:
    """The steps a copy's points were rounded to, in metres; 0 where they are full numbers."""
    doc, _ = read_glb(path)
    steps = [0.0]
    for node in doc["nodes"]:
        for prim in doc["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ():
            a = doc["accessors"][prim["attributes"]["POSITION"]]
            if a["componentType"] != 5126:
                steps.append(max(node.get("scale", [1])) / (32767 if a.get("normalized") else 1))
    return max(steps)


def report(plans: Path, models: Path) -> int:
    track, ways, rows = Track(), load(plans), []
    for k, c in enumerate(ways):
        rows += [(k, *f, -1) for f in shape_faults(c)]
    tiles = [Ground(g["verts"], g["faces"]) for g in (np.load(p) for p in sorted(GROUND.glob("near_s*.npz")) if p.stem.count("_") == 1)]
    rows += between_faults(ways) + buried_faults(ways, tiles)
    count: dict[str, int] = {}
    lines = []
    for k, fault, at, much, on in rows:
        c = ways[k]
        s, far = track.place(c["xyz"][at, :2])
        count[fault] = count.get(fault, 0) + 1
        lines.append((s, f"s {s:6d}  {far:4d} m off  {fault:6s} {much:8.4f}  way {c['osm_way']} {c['road']} {c['plan']} point {at} of {len(c['xyz'])}{'' if c['bridge'] else ' on the ground'}{f" with way {ways[on]['osm_way']}" if on >= 0 else ''}"))
    for path in sorted(models.glob("freeway_*.glb")):
        if path.name.endswith(".web.glb"):
            if (step := grid(path)) > GRID_M:
                count["grid"] = count.get("grid", 0) + 1
                lines.append((-10 ** 6, f"{path.name}: its points are rounded to steps of {step * 100:.1f} cm"))
            continue
        for fault, xy, much in model_faults(path, [c for c in ways if path.stem.startswith(f"freeway_{c['plan']}")]):
            s, far = track.place(xy)
            count[fault] = count.get(fault, 0) + 1
            lines.append((s, f"s {s:6d}  {far:4d} m off  {fault} {much:.2f}  {path.name}"))
    print("\n".join(line for _, line in sorted(lines)))
    print(f"{len(ways)} carriageways; faults: {count or 'none'}")
    return len(lines)


def check() -> None:
    """A straight road passes; a step, a wave, a corner, a deck end in the air and two sheets in one plane do not."""
    def way(z, x0=0.0, y=0.0, **more) -> dict:
        x = np.arange(len(z)) * 5.0
        return {"xyz": np.column_stack([x0 + x, np.full(len(z), y), z]), "over": np.full(len(z), 8.0), "road": "2", "width": 12.0, "depth": 2.0, "bridge": True, "walls": [True, True], **more}
    flat = np.full(30, 10.0)
    assert shape_faults(way(flat + 0.04 * np.arange(30))) == [] and between_faults([way(flat)]) == []
    assert {f[0] for f in shape_faults(way(flat + 0.2 * (np.arange(30) % 2)))} == {"wave", "bend"}
    assert "steep" in {f[0] for f in shape_faults(way(np.r_[flat[:15], flat[15:] + 2]))}
    bent = way(flat)
    bent["xyz"][15:, 1] += np.arange(15) * 0.9
    assert [f[0] for f in shape_faults(bent)] == ["kink"]
    assert [f[1] for f in between_faults([way(flat, walls=[True, False])])] == ["end"]
    assert between_faults([way(flat, walls=[True, False]), way(flat, 145.0)]) == [], "the next deck goes on from it"
    assert [f[1] for f in between_faults([way(flat), way(flat + 0.01, y=6.0)])] == ["double"]
    under = way(np.full(30, 8.5))
    under["xyz"] = under["xyz"][:, [1, 0, 2]] + (72.0, -72.0, 0.0)
    assert [(f[1], f[3] < 0) for f in between_faults([way(flat), under])] == [("clear", True)], "a deck that cuts into the road it crosses"
    under["xyz"][:, 2] = 2.0
    assert between_faults([way(flat), under]) == [], "a deck high over a road"
    deck, quads = way(flat), []
    for x in range(0, 145, 5):
        a, b, c, d = ([x, -6.0, 10.0], [x + 5, -6.0, 10.0], [x + 5, 6.0, 10.0], [x, 6.0, 10.0])
        quads += [[a, b, c], [a, c, d]]
    assert holes(np.array(quads), [deck]) == [] and len(holes(np.array(quads[:20] + quads[22:]), [deck])) == len(OFFS), "a deck with one piece missing"
    both = lambda gap: holes(np.vstack([quads, np.array(quads) + (145.0 + gap, 0.0, 0.0)]), [deck, way(flat, 145.0 + gap)])  # noqa: E731
    assert both(0.0) == [] and len(both(0.4)) == 2 * len(OFFS) * len(PAST_M), "a crack where the next road goes on, seen from both"
    assert widths(12.0, np.array([[140.0, 0.0], [50.0, 0.0]]), [way(flat), way(flat, 145.0, width=15.0)]).tolist() == [15.0, 12.0], "a road widens to the next one only beside it"
    ground = SimpleNamespace(height=lambda xy: np.full(len(xy), 9.9))
    assert buried_faults([way(flat)], [ground]) == [] and buried_faults([way(flat - 0.2)], [ground])[0][1] == "buried"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plans", type=Path, default=PLANS)
    ap.add_argument("--models", type=Path, default=MODELS)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        check()
        print("check_roads checks pass")
        return
    for folder in (args.plans, args.models):
        if not folder.is_dir():  # an empty list of models would pass as a sound one
            ap.error(f"there is no folder {folder}")
    sys.exit(1 if report(args.plans, args.models) else 0)


if __name__ == "__main__":
    main()
