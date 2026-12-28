# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy"]
# ///
"""Walk the track the train drives and report every place where the drawn track breaks.

For both directions of the Red Line this lays every rail, tie, trackbed and third rail of the shipped
models out beside the train's path (how far along, how far to the side, how far up) and reports:
  gap        a stretch with no rail (or ties, bed, third rail) under the train
  off        the drawn rail lies more than OFF_M to the side of, or above or below, where the wheels run
  step       the rail jumps by more than STEP_M within one STEP_AT_M, such as where two models meet
  double     two copies of the same rail that do not lie on each other, away from switches
  hangs      nothing carries the trackbed: the deck, floor or ground is more than HANG_M under the rails
  over       something other than track lies over the rails, such as ground the rails are buried in

Run:  uv run pipeline/check_track.py                    both directions, the whole line
      uv run pipeline/check_track.py --s -3000 -2000    only there (the player's arclength, as in models.json)
      uv run pipeline/check_track.py --beside           only "hangs" and "buried", for every drawn track beside the Red Line
      uv run pipeline/check_track.py --assets DIR       the models of another folder laid out like assets/sf
      uv run pipeline/check_track.py --json FILE        also write what was found
      uv run pipeline/check_track.py --self-check       check this script on track made up for it
Exits 1 when something is broken. Gaps in the third rail are listed only: some are meant to be there.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import maximum_filter1d
from scipy.spatial import cKDTree

from glb_file import accessor, node_matrix, read_glb

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
# Each way over the Red Line: its centerlines in the order driven.
PATHS = {"north": ("centerline_red_millbrae.json", "centerline_red.json"),
         "south": ("centerline_red_toward_millbrae.json", "centerline_red_millbrae_toward_millbrae.json")}

RAIL_X = (66 * 0.0254 + 2.65625 * 0.0254) / 2  # centre of a rail head beside the track's centre (blender/build_track.py)
HEAD_W = 2.65625 * 0.0254
BIN_M = 0.5  # the line is looked at in steps of this length
SAMPLE_M = 0.2  # long edges are sampled this close, so a bin is never empty between two vertices
OFF_M = 0.03  # a wheel that runs further than this off its rail can be seen
STEP_M, STEP_AT_M = 0.012, 1.0
GAP_M = {"rail": 0.5, "ties": 1.6, "bed": 0.5, "third": 3.0}  # the shortest hole worth a report
SAME_M = 0.12  # a centerline this close to ours is our own track
SWITCH_M = 3.5  # another track's centre this near is a switch or a crossing: its rails beside ours belong there
# What a part is made of in the models: name starts, and where it lies beside the track (|side| from, to; up from, to).
# stn_lt_ is the track a station lays itself (blender/station_open.py laid_track). Inside a station its fasteners can share
# one plain colour with other small parts, named stn_plain_<n>.
PARTS = {
    "rail": (("steel_running", "ag_steel_running", "stn_rail_steel", "stn_sfo_rail", "stn_mb_rail", "stn_lt_head", "oa_rail_head"), (RAIL_X - 0.5, RAIL_X + 0.5), (-0.4, 0.4)),
    "ties": (("ties", "fastener", "ag_tie", "ag_fastener", "stn_lt_tie", "stn_lt_fastener", "stn_plain_"), (0.0, 1.6), (-0.6, -0.12)),
    "bed": (("ballast", "concrete", "ag_ballast", "ag_", "stn_", "wo_", "tn_"), (0.0, 2.7), (-1.1, -0.12)),
    "third": (("fiberglass", "steel_rust", "stn_lt_cover", "stn_fiberglass", "stn_sfo_fiberglass"), (1.2, 2.0), (0.02, 0.6)),
}
# A station's own far track (blender/build_station_balboa_park.py other_track) draws its fasteners in the rust of its
# rail webs. Under the webs, at the fasteners' depth (0.173 to 0.213 m under the rail top), that rust is ties.
FASTENER_RUST = ("stn_steel_rust", (0.0, 1.6), (-0.25, -0.185))
# From every model but the track's own: what could lie over the rails, and what carries the track.
OVER = (0.0, 1.0), (-0.10, 0.45)
HANG_M = 1.2  # ballast, ties and rail are about 0.7 m deep, and the ground beside them a little lower
LID_M = 3.0  # drawn ground less than this over the rails buries them; higher up it is a bridge's
HANG_LENGTH_M = 2.0
DEEPEST_M = 40.0
STAND_IN = "far_city_strip"  # the flat picture of the track for views from far off: it lies under every rail and carries none
TRACK_KINDS = ("steel_", "ties", "fastener", "fiberglass", "ballast", "concrete", "stn_lt_", "stn_rail", "stn_steel", "stn_fiberglass", "stn_sfo_rail",
               "stn_mb_rail", "ag_steel", "ag_tie", "ag_fiberglass", "oa_rail_head", "oa_rail_rust", "oa_rail_tie")
# Third rail is left out on purpose where another track runs close (build_track.py third_rail_gaps), so its
# holes are listed but do not fail the check.
LISTED_ONLY = ("third",)


def world_matrices(gltf: dict) -> list[tuple[int, np.ndarray]]:
    """(mesh, 4x4 world matrix) of every node that draws one."""
    out, stack = [], [(i, np.eye(4)) for i in gltf["scenes"][gltf.get("scene", 0)]["nodes"]]
    while stack:
        i, parent = stack.pop()
        node = gltf["nodes"][i]
        m = parent @ node_matrix(node)
        if "mesh" in node:
            out.append((node["mesh"], m))
        stack += [(c, m) for c in node.get("children", [])]
    return out


def edge_points(xyz: np.ndarray, tri: np.ndarray) -> np.ndarray:
    """The vertices of the triangles and points every SAMPLE_M along their longer edges."""
    e = np.sort(np.vstack([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), axis=1)
    e = np.unique(e[:, 0].astype(np.int64) << 32 | e[:, 1])
    a, b = xyz[e >> 32], xyz[e & 0xFFFFFFFF]
    n = np.maximum(np.ceil(np.linalg.norm(b - a, axis=1) / SAMPLE_M).astype(int), 1)
    rep = np.repeat(np.arange(len(n)), n)
    t = (np.arange(len(rep)) - np.repeat(np.cumsum(n) - n, n)) / n[rep]
    return np.vstack([a[rep] + (b - a)[rep] * t[:, None], xyz[np.unique(tri)]])


class Path3:
    """One way over the line, as the sim drives it: straight between the centerline's points."""

    def __init__(self, files: tuple[str, ...], folder: Path) -> None:
        legs = []
        for f in files:
            d = json.loads((folder / f).read_text())
            p = np.array(d["points"], float)
            main = p[:, 4] if p.shape[1] > 4 else p[:, 0]
            legs.append(np.column_stack([main, p[:, 1:4]]))
        self.legs = legs


def unroll(points: np.ndarray, leg: np.ndarray, tree: cKDTree, along: np.ndarray) -> np.ndarray:
    """[along, side (left +), up] of points (east, north, up) beside a leg; nan where they lie beyond its ends."""
    d, k = tree.query(points[:, :2], distance_upper_bound=6.0)
    ok = np.isfinite(d)
    out = np.full((len(points), 3), np.nan)
    p, k = points[ok], k[ok]
    best = np.full((len(p), 4), np.nan)
    best[:, 3] = np.inf
    for j in (k - 1, k):
        inside = (j >= 0) & (j < len(leg) - 1)
        a, b = leg[np.clip(j, 0, len(leg) - 2)], leg[np.clip(j, 0, len(leg) - 2) + 1]
        ab = b[:, 1:3] - a[:, 1:3]
        n = np.hypot(*ab.T)
        rel = p[:, :2] - a[:, 1:3]
        t = (rel * ab).sum(1) / n ** 2
        side = (ab[:, 0] * rel[:, 1] - ab[:, 1] * rel[:, 0]) / n
        tc = np.clip(t, 0, 1)
        dist = np.hypot(*(rel - ab * tc[:, None]).T)
        use = inside & (dist < best[:, 3])
        row = np.column_stack([along[np.clip(j, 0, len(leg) - 2)] + tc * n, side, p[:, 2] - (a[:, 3] + (b[:, 3] - a[:, 3]) * tc), dist])
        row[(t < -0.01) & (j == 0) | (t > 1.01) & (j == len(leg) - 2)] = np.nan
        best[use] = row[use]
    out[ok] = best[:, :3]
    return out


def zones(name: str, kind: str) -> list[tuple[str, tuple, tuple]]:
    """The parts a material can belong to, each with where it has to lie."""
    out = [(p, side, up) for p, (starts, side, up) in PARTS.items() if name.startswith(starts)]
    if name.startswith(FASTENER_RUST[0]):
        out.append(("ties", *FASTENER_RUST[1:]))
    if kind != "track" and not name.startswith(TRACK_KINDS):
        out.append(("over", *OVER))
    return out


def near_path(xyz: np.ndarray, tri: np.ndarray, trees: list[cKDTree]) -> np.ndarray:
    """The triangles that can reach within 3 m of a path, so a city tile costs little."""
    p = xyz[tri]
    middle = p.mean(1)
    reach = np.linalg.norm(p - middle[:, None], axis=2).max(1)
    keep = np.zeros(len(tri), bool)
    for tree in trees:
        rest = np.flatnonzero(~keep)
        keep[rest] = tree.query(middle[rest][:, :2], distance_upper_bound=300.0)[0] < reach[rest] + 4.5
    return tri[keep]


def carried(enu: np.ndarray, tri: np.ndarray, at: np.ndarray, tree: cKDTree, top: np.ndarray, lid: np.ndarray) -> None:
    """Raise top to the highest face of these triangles under each point of at (east, north, up), where that is higher.
    lid is true where one of them lies over the point and no more than LID_M up: there the track is buried."""
    p = enu[tri]
    middle = p.mean(1)
    reach = np.linalg.norm((p - middle[:, None])[:, :, :2], axis=2).max(1)
    near = tree.query_ball_point(middle[:, :2], reach)
    count = np.array([len(k) for k in near])
    if not count.sum():
        return
    k = np.concatenate([np.array(x, int) for x in near if x])
    a, b, c = np.repeat(p, count, axis=0).transpose(1, 0, 2)
    q = at[k]
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    ok = np.abs(area) > 1e-9  # an upright face carries nothing
    a, b, c, q, k, area = a[ok], b[ok], c[ok], q[ok], k[ok], area[ok]
    v = ((q[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (q[:, 1] - a[:, 1])) / area
    w = ((b[:, 0] - a[:, 0]) * (q[:, 1] - a[:, 1]) - (q[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])) / area
    up = a[:, 2] + v * (b[:, 2] - a[:, 2]) + w * (c[:, 2] - a[:, 2]) - q[:, 2]
    on = (v >= -1e-6) & (w >= -1e-6) & (v + w <= 1 + 1e-6)
    hit = on & (up < -0.15) & (up > -DEEPEST_M)
    np.maximum.at(top, k[hit], up[hit])
    lid[k[on & (up >= -0.15) & (up < LID_M)]] = True


def gather(legs: list[np.ndarray], folder: Path, models: list[dict], window: tuple[float, float] | None) -> list[dict]:
    """Per leg and part: rows of [along, side, up, model] of everything the models draw near the path."""
    trees = [cKDTree(l[:, 1:3]) for l in legs]
    alongs = [np.concatenate([[0], np.cumsum(np.hypot(*np.diff(l[:, 1:3], axis=0).T))]) for l in legs]
    found = [{p: [] for p in (*PARTS, "over")} for _ in legs]
    centre = [np.column_stack([np.interp((np.arange(int(x[-1] / BIN_M)) + 0.5) * BIN_M, x, l[:, k]) for k in (1, 2, 3)]) for l, x in zip(legs, alongs)]
    centre_trees = [cKDTree(c[:, :2]) for c in centre]
    looked, elsewhere = 0, []
    tops, lids = [np.full(len(c), -DEEPEST_M) for c in centre], [np.zeros(len(c), bool) for c in centre]
    for m, entry in enumerate(models):
        if not entry["url"].endswith(".glb"):
            continue
        if window and (entry.get("s1", np.inf) < window[0] - 50 or entry.get("s0", -np.inf) > window[1] + 50):
            continue
        path = folder.parent / entry["url"]
        if not path.exists():  # a folder with only some of the models: the rest come from assets/, and that is said
            path = ROOT / "assets" / entry["url"]
            elsewhere.append(path.name)
        looked += 1
        gltf, blob = read_glb(path)
        names = [x["name"] for x in gltf.get("materials", [])]
        for mesh, matrix in world_matrices(gltf):
            for prim in gltf["meshes"][mesh]["primitives"]:
                name = names[prim["material"]] if "material" in prim else ""
                wanted = zones(name, entry["kind"])
                if not wanted and entry["kind"] == "track":
                    continue
                v = accessor(gltf, blob, prim["attributes"]["POSITION"]).astype(float) @ matrix[:3, :3].T + matrix[:3, 3]
                enu = np.column_stack([v[:, 0], -v[:, 2], v[:, 1]])  # the models are x east, y up, z south
                tri = accessor(gltf, blob, prim["indices"]).reshape(-1, 3).astype(np.int64)
                tri = near_path(enu, tri, trees)
                if not len(tri):
                    continue
                if entry["kind"] != "track" and not name.startswith(STAND_IN):
                    for at, at_tree, top, lid in zip(centre, centre_trees, tops, lids):
                        carried(enu, tri, at, at_tree, top, lid)
                pts = edge_points(enu, tri)
                for leg, tree, along, out in zip(legs, trees, alongs, found):
                    rel = unroll(pts, leg, tree, along)
                    for part, (s0, s1), (u0, u1) in wanted:
                        keep = (np.abs(rel[:, 1]) >= s0) & (np.abs(rel[:, 1]) <= s1) & (rel[:, 2] >= u0) & (rel[:, 2] <= u1)
                        if keep.any():
                            out[part].append(np.column_stack([rel[keep], np.full(keep.sum(), m)]))
    if not looked:
        raise SystemExit("No model lies in that stretch, so nothing was checked. Is --s in the player's arclength?")
    if elsewhere:
        print(f"{len(elsewhere)} of {looked} models are not in {folder} and were read from assets/: {', '.join(sorted(elsewhere)[:12])}")
    return [{p: np.vstack(r) if r else np.zeros((0, 4)) for p, r in f.items()} | {"carried": top, "lid": lid} for f, top, lid in zip(found, tops, lids)]


def stretches(bad: np.ndarray, join: int = 2) -> list[tuple[int, int]]:
    """[first, last] of each run of True, runs closer than join bins made one."""
    at = np.flatnonzero(bad)
    if not len(at):
        return []
    cuts = np.flatnonzero(np.diff(at) > join)
    return [(int(at[a]), int(at[b])) for a, b in zip(np.r_[0, cuts + 1], np.r_[cuts, len(at) - 1])]


def rail_line(rows: np.ndarray, n: int, side: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per bin, of one rail: how far it is to the side of where the wheel runs, its top, and the spread of its sides."""
    r = rows[np.sign(rows[:, 1]) == side]
    k = (r[:, 0] / BIN_M).astype(int).clip(0, n - 1)
    lo, hi, top = np.full(n, np.inf), np.full(n, -np.inf), np.full(n, -np.inf)
    np.minimum.at(lo, k, r[:, 1])
    np.maximum.at(hi, k, r[:, 1])
    np.maximum.at(top, k, r[:, 2])
    have = np.isfinite(lo)
    lo, hi = np.where(have, lo, np.nan), np.where(have, hi, np.nan)
    return np.where(have, (lo + hi) / 2 - side * RAIL_X, np.nan), np.where(have, top, np.nan), np.where(have, hi - lo, np.nan)


def look(leg: np.ndarray, parts: dict[str, np.ndarray], models: list[dict], way: str, others: np.ndarray | None = None) -> list[dict]:
    """Everything wrong along one leg. others: points (east, north) of the other tracks' centres."""
    along = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(leg[:, 1:3], axis=0).T))])
    n = int(along[-1] / BIN_M)
    main = lambda k: float(np.interp((k + 0.5) * BIN_M, along, leg[:, 0]))  # noqa: E731
    out = []

    def report(what: str, part: str, a: int, b: int, size: float | None = None) -> None:
        rows = parts["rail"] if part == "rail" else parts[part]
        near = rows[(rows[:, 0] > a * BIN_M - 8) & (rows[:, 0] < (b + 1) * BIN_M + 8)]
        out.append({"way": way, "what": what, "part": part, "s0": round(main(a), 1), "s1": round(main(b), 1),
                    "length_m": round((b - a + 1) * BIN_M, 1), **({"size_m": round(size, 3)} if size is not None else {}),
                    "models": sorted({models[int(m)]["url"].removeprefix("sf/") for m in near[:, 3]})})

    over = np.zeros(n, bool)
    over[(parts["over"][:, 0] / BIN_M).astype(int).clip(0, n - 1)] = True
    for a, b in stretches(over, join=8):
        rows = parts["over"]
        here = rows[(rows[:, 0] >= a * BIN_M) & (rows[:, 0] < (b + 1) * BIN_M)]
        report("over", "over", a, b, float(here[:, 2].max()))
    for a, b in stretches(parts["carried"] < -HANG_M, join=4):
        if (b - a + 1) * BIN_M >= HANG_LENGTH_M:
            report("hangs", "bed", a, b, -float(parts["carried"][a:b + 1].min()))
    for part in PARTS:
        rows = parts[part]
        sides = (1, -1) if part == "rail" else (0,)
        for side in sides:
            r = rows[np.sign(rows[:, 1]) == side] if side else rows
            have = np.zeros(n, bool)
            have[(r[:, 0] / BIN_M).astype(int).clip(0, n - 1)] = True
            for a, b in stretches(~have, join=1):
                if (b - a + 1) * BIN_M > GAP_M[part]:
                    report("gap", part, a, b)
    for side in (1, -1):
        off, top, wide = rail_line(parts["rail"], n, side)
        double = wide > HEAD_W + 0.02
        at_switch = np.zeros(n, bool)
        if others is not None and len(others):
            mid = (np.arange(n) + 0.5) * BIN_M
            d = cKDTree(others).query(np.column_stack([np.interp(mid, along, leg[:, k]) for k in (1, 2)]))[0]
            at_switch = maximum_filter1d(d < SWITCH_M, int(6 / BIN_M))
        for a, b in stretches(double & ~(at_switch & (wide > HEAD_W + 2 * SAME_M)), join=8):
            report("double", "rail", a, b, float(np.nanmax(wide[a:b + 1]) - HEAD_W))
        worst = np.where(double, np.nan, np.maximum(np.abs(off), np.abs(top)))
        for a, b in stretches(np.nan_to_num(worst) > OFF_M, join=8):
            report("off", "rail", a, b, float(np.nanmax(worst[a:b + 1])))
        gap = int(STEP_AT_M / BIN_M)
        jump = np.maximum(np.abs(off[gap:] - off[:-gap]), np.abs(top[gap:] - top[:-gap]))
        jump[double[gap:] | double[:-gap]] = np.nan
        for a, b in stretches(np.nan_to_num(jump) > STEP_M, join=8):
            report("step", "rail", a, b + gap, float(np.nanmax(jump[a:b + 1])))
    return out


def merged(found: list[dict]) -> list[dict]:
    """The two rails of one place as one line."""
    out = []
    for f in sorted(found, key=lambda f: (f["way"], f["what"], f["part"], min(f["s0"], f["s1"]))):
        g = out[-1] if out else None
        if g and all(g[k] == f[k] for k in ("way", "what", "part")) and abs(g["s0"] - f["s0"]) < 6 and abs(g["s1"] - f["s1"]) < 6:
            g["size_m"] = max(g.get("size_m", 0), f.get("size_m", 0))
            g["models"] = sorted({*g["models"], *f["models"]})
        else:
            out.append(dict(f))
    return out


def check(folder: Path, window: tuple[float, float] | None, centerlines: Path) -> list[dict]:
    index = folder / "models.json"
    models = json.loads((index if index.exists() else SF / "models.json").read_text())["models"]
    legs, ways = [], []
    for way, files in PATHS.items():
        for leg in Path3(files, centerlines).legs:
            if window:
                leg = leg[(leg[:, 0] >= window[0]) & (leg[:, 0] <= window[1])]
            if len(leg) > 1:
                legs.append(leg)
                ways.append(way)
    parts = gather(legs, folder, models, window)
    tracks = other_centres(centerlines)
    return merged([f for leg, p, way in zip(legs, parts, ways) for f in look(leg, p, models, way, off_path(tracks, leg))])


def check_beside(folder: Path, window: tuple[float, float] | None) -> list[dict]:
    """Where a track beside the Red Line (data/red_line/corridor) is drawn and nothing carries it: no deck, fill or ground."""
    index = folder / "models.json"
    models = json.loads((index if index.exists() else SF / "models.json").read_text())["models"]
    legs, names = [], []
    for f in sorted((ROOT / "data" / "red_line" / "corridor").glob("track_*.json")):
        p = np.array(json.loads(f.read_text())["points"], float)
        leg = p[:, [4, 1, 2, 3]]
        if window:
            leg = leg[(leg[:, 0] >= window[0]) & (leg[:, 0] <= window[1])]
        if len(leg) > 1:
            legs.append(leg)
            names.append(f.stem)
    return merged([f for leg, p, name in zip(legs, gather(legs, folder, models, window), names) for f in hanging(leg, p, name)])


def hanging(leg: np.ndarray, parts: dict[str, np.ndarray], name: str) -> list[dict]:
    """The "hangs" of one side track, only where its rails are drawn. Where our ground lies over the rails it says "buried"."""
    along = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(leg[:, 1:3], axis=0).T))])
    n = len(parts["carried"])
    drawn = np.zeros(n, bool)
    drawn[(parts["rail"][:, 0] / BIN_M).astype(int).clip(0, n - 1)] = True
    main = lambda k: round(float(np.interp((k + 0.5) * BIN_M, along, leg[:, 0])), 1)  # noqa: E731
    bare = drawn & (parts["carried"] < -HANG_M)
    return [{"way": name, "what": what, "part": "bed", "s0": main(a), "s1": main(b), "length_m": round((b - a + 1) * BIN_M, 1),
             "size_m": round(-float(parts["carried"][a:b + 1].min()), 3), "models": []}
            for what, where in (("hangs", bare & ~parts["lid"]), ("buried", bare & parts["lid"])) for a, b in stretches(where, join=4) if (b - a + 1) * BIN_M >= HANG_LENGTH_M]


def other_centres(centerlines: Path) -> np.ndarray:
    """Points (east, north) every 2 m along every track that is drawn."""
    files = [*centerlines.glob("centerline*.json"), *(ROOT / "data" / "red_line" / "corridor").glob("track_*.json")]
    return np.vstack([np.array(json.loads(f.read_text())["points"], float)[:, 1:3] for f in files])


def off_path(tracks: np.ndarray, leg: np.ndarray) -> np.ndarray:
    """The points that are not the leg itself."""
    fine = np.arange(0, len(leg) - 1, 0.1)
    line = np.column_stack([np.interp(fine, np.arange(len(leg)), leg[:, k]) for k in (1, 2)])
    d = cKDTree(line).query(tracks, distance_upper_bound=SWITCH_M + 2)[0]
    return tracks[(d > SAME_M) & np.isfinite(d)]


def self_check() -> None:
    s = np.arange(0, 200.1, 2)
    leg = np.column_stack([s, s, np.zeros_like(s), np.zeros_like(s)])
    def rail(a: float, b: float, side: float, up: float = 0.0) -> np.ndarray:
        x = np.arange(a, b, 0.2)
        return np.vstack([np.column_stack([x, np.full_like(x, side + w), np.full_like(x, up), np.zeros_like(x)]) for w in (-HEAD_W / 2, HEAD_W / 2)])
    whole = {p: np.vstack([rail(0, 200, 1.0), rail(0, 200, -1.0)]) for p in PARTS} | {"over": np.zeros((0, 4)), "carried": np.full(400, -0.6)}
    good = {**whole, "rail": np.vstack([rail(0, 200, RAIL_X), rail(0, 200, -RAIL_X)])}
    models = [{"url": "sf/a.glb"}]
    assert look(leg, good, models, "t") == [], look(leg, good, models, "t")
    top = np.full(400, -DEEPEST_M)
    floor = np.array([[0, -5, -0.6], [90, -5, -0.6], [90, 5, -0.6], [0, 5, -0.6]], float)  # a floor under the first 90 m
    middle = np.column_stack([(np.arange(400) + 0.5) * BIN_M, np.zeros(400), np.zeros(400)])
    lid = np.zeros(400, bool)
    carried(floor, np.array([[0, 1, 2], [0, 2, 3]]), middle, cKDTree(middle[:, :2]), top, lid)
    assert np.allclose(top[:180], -0.6) and (top[180:] == -DEEPEST_M).all(), top
    broken = {**good, "carried": top, "over": rail(50, 60, 0.0, 0.1), "rail": np.vstack([rail(0, 80, RAIL_X), rail(83, 200, RAIL_X), rail(0, 120, -RAIL_X), rail(120, 200, -RAIL_X, 0.05)])}
    kinds = {(f["what"], round(f["s0"])) for f in look(leg, broken, models, "t")}
    assert ("gap", 80) in kinds and any(w == "step" and abs(x - 120) < 2 for w, x in kinds) and ("off", 120) in kinds and ("over", 50) in kinds and ("hangs", 90) in kinds, kinds
    assert not lid.any()
    carried(floor + (120, 0, 1.6), np.array([[0, 1, 2], [0, 2, 3]]), middle, cKDTree(middle[:, :2]), top, lid)  # ground over the rails from 120 m on
    assert (top[240:] == -DEEPEST_M).all() and lid[242:].all() and not lid[:238].any(), lid
    buried = hanging(leg, {"carried": top, "lid": lid, "rail": rail(0, 150, RAIL_X)}, "track_x")
    assert [(f["what"], round(f["s0"]), round(f["s1"])) for f in buried] == [("hangs", 90, 120), ("buried", 120, 150)], buried
    half = {"carried": top, "lid": np.zeros(400, bool), "rail": rail(0, 150, RAIL_X)}
    (found,) = hanging(leg, half, "track_x")
    assert abs(found["s0"] - 90) < 1 and abs(found["s1"] - 150) < 1, found  # nothing under it from 90 m on, and no rails after 150
    pts = np.array([[10.0, 1.0, 2.0], [11.0, -1.0, 0.0]])
    got = unroll(pts, leg, cKDTree(leg[:, 1:3]), s)
    assert np.allclose(got, [[10, 1, 2], [11, -1, 0]]), got
    print("check_track: self-check ok")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--s", nargs=2, type=float)
    ap.add_argument("--assets", type=Path, default=SF)
    ap.add_argument("--centerlines", type=Path, help="folder of the centerlines, when it is not --assets")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--beside", action="store_true")
    ap.add_argument("--self-check", action="store_true")
    args = ap.parse_args()
    if args.self_check:
        self_check()
        return 0
    window = tuple(args.s) if args.s else None
    found = check_beside(args.assets.resolve(), window) if args.beside else check(args.assets.resolve(), window, args.centerlines or args.assets)
    for f in found:
        size = f"{f['size_m'] * 100:6.1f} cm" if f.get("size_m") else " " * 9
        print(f"{f['way']:6} {f['what']:7}{f['part']:6} s {f['s0']:9.1f} to {f['s1']:9.1f} {f['length_m']:7.1f} m {size}  {', '.join(f['models'])}")
    if args.json:
        args.json.write_text(json.dumps(found, indent=1) + "\n")
    failed = [f for f in found if f["part"] not in LISTED_ONLY]
    print(f"{len(failed)} faults, {len(found) - len(failed)} third rail gaps listed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
