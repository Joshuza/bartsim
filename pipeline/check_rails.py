# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy"]
# ///
"""Walk every drawn track of the Red Line, side tracks too, and list where its rails, ties or contact rail are missing.

check_track.py looks at what the driven tracks look like under the wheels. This one looks at all of them, and at both ends
of every contact rail:
  rail    a hole in a running rail
  ties    running rails with no ties or fastenings under them
  bed     running rails with no ballast or concrete under them
  third   every run of contact rail with its cover: where it starts and stops, on which side, and how long the holes are
  stub    a contact rail shorter than STUB_M
  square  an end of a contact rail that does not slope down

Run:  uv run pipeline/check_rails.py [--trial FOLDER] [--json FILE] [--only NAME ...] [--quiet]
      --trial FOLDER reads a model from there when it has one of the same name
Each model is read once, in three processes. Only points close to a track are kept, in memory; what was found is kept small in data/cache/check_rails.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import struct
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

sys.path.append(str(Path(__file__).resolve().parent.parent / "blender"))
import third_rail  # noqa: E402
from check_track import RAIL_X, edge_points, stretches, unroll
from glb_file import accessor, node_matrix, read_glb  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SF, CORRIDOR = ROOT / "assets" / "sf", ROOT / "data" / "red_line" / "corridor"
CACHE = ROOT / "data" / "cache" / "check_rails"  # what was found in each model, a few kB each; bigger or on a full disk it is not kept
CACHE_MAX_B, DISK_FREE_B = 300_000, 5e9
BIN_M = 0.25
CELL_M = 4.0
REACH_M = 2.4  # what lies further from every track's middle than this is not looked at
CLASSES = {
    "head": ("steel_running", "ag_steel_running", "stn_rail_steel", "stn_sfo_rail", "stn_mb_rail", "stn_lt_head"),
    "tie": ("ties", "fastener", "ag_ties", "ag_fastener", "stn_lt_tie", "stn_lt_fastener", "stn_mb_tie", "stn_plain_", "stn_steel_rust", "oa_mouth_ties"),
    "cover": ("fiberglass", "stn_lt_cover", "stn_fiberglass", "stn_sfo_fiberglass", "ag_fiberglass"),
    "rust": ("steel_rust", "ag_steel_rust", "stn_steel_rust", "stn_lt_rust"),
    "bed": ("ballast", "concrete", "ag_ballast", "stn_lt_", "stn_mb_", "stn_sfo_", "stn_concrete", "stn_plain_", "wo_deck", "oa_mouth"),
}
SIDE_X = 1.4986  # the contact rail's middle from the track's (blender/track_sections.py)
STUB_M = 12.0
RAIL_GAP_M, TIE_GAP_M, BED_GAP_M, THIRD_GAP_M = 0.5, 1.8, 1.0, 0.75
RAMP_FALL_M = 0.03  # a sloping end lies at least this much lower than the rail behind it


def paths() -> dict[str, np.ndarray]:
    """Every drawn track: rows of its own s, east, north, up, and the player's s beside it."""
    return third_rail.drawn_tracks(SF, CORRIDOR)


def drawn(gltf: dict, blob: bytes) -> list[tuple[dict, np.ndarray]]:
    """(a mesh, the matrices it is drawn with), copies included."""
    out, stack = [], [(i, np.eye(4)) for i in gltf["scenes"][gltf.get("scene", 0)]["nodes"]]
    while stack:
        i, parent = stack.pop()
        node = gltf["nodes"][i]
        m = parent @ node_matrix(node)
        stack += [(c, m) for c in node.get("children", [])]
        if "mesh" not in node:
            continue
        copies = node.get("extensions", {}).get("EXT_mesh_gpu_instancing", {}).get("attributes")
        every = m[None]
        if copies:
            read = {k: accessor(gltf, blob, a).astype(float) for k, a in copies.items()}
            n = len(next(iter(read.values())))
            every = np.array([m @ node_matrix({"translation": read["TRANSLATION"][k] if "TRANSLATION" in read else (0, 0, 0),
                                               "rotation": read["ROTATION"][k] if "ROTATION" in read else (0, 0, 0, 1),
                                               "scale": read["SCALE"][k] if "SCALE" in read else (1, 1, 1)}) for k in range(n)])
        out.append((gltf["meshes"][node["mesh"]], every))
    return out


def measure_model(job: tuple[str, str]) -> tuple[str, dict]:
    """What of a model lies beside each track (see binned)."""
    url, path = job
    with open(path, "rb") as f:  # its description says whether it draws any track: the rest is read only then
        f.seek(12)
        size = struct.unpack("<I4x", f.read(8))[0]
        materials = json.loads(f.read(size)).get("materials", [])
    if not any(m["name"].startswith(sum(CLASSES.values(), ())) for m in materials):
        return url, {}
    gltf, blob = read_glb(Path(path))
    names = [m["name"] for m in gltf.get("materials", [])]
    found = {c: [] for c in CLASSES}
    for mesh, matrices in drawn(gltf, blob):
        for prim in mesh["primitives"]:
            name = names[prim["material"]] if "material" in prim else ""
            wanted = [c for c, starts in CLASSES.items() if name.startswith(starts)]
            if not wanted:
                continue
            v = accessor(gltf, blob, prim["attributes"]["POSITION"]).astype(float)
            tri = accessor(gltf, blob, prim["indices"]).reshape(-1, 3).astype(np.int64)
            if len(matrices) > 1:  # copies are small: their corners say where they are
                w = np.einsum("kij,nj->kni", matrices[:, :3, :3], v) + matrices[:, None, :3, 3]
                pts = w.reshape(-1, 3)[:, [0, 2, 1]] * (1, -1, 1)
            else:
                w = v @ matrices[0][:3, :3].T + matrices[0][:3, 3]
                enu = w[:, [0, 2, 1]] * (1, -1, 1)
                if wanted == ["tie"]:
                    pts = enu
                else:
                    p = enu[tri]
                    long = np.ptp(p[..., :2], axis=1).max(1) > CELL_M  # a long face may pass a track that its corners do not touch
                    near = tri[long | by_a_track(p.mean(1))]
                    pts = edge_points(enu, near) if len(near) else enu[:0]
            pts = pts[by_a_track(pts)]
            for c in wanted:
                found[c].append(pts)
    out = {c: np.vstack(p) if p else np.zeros((0, 3)) for c, p in found.items()}
    return url, binned(out)


def read_model(job: tuple[str, str]) -> tuple[str, dict]:
    """measure_model, or what it found the last time if neither the model nor this check has changed since."""
    url, path = job
    stat = Path(path).stat()
    key = CACHE / (hashlib.sha1(f"{path} {stat.st_mtime_ns} {stat.st_size} {RULES}".encode()).hexdigest() + ".npz")
    if key.exists():
        with np.load(key) as z:
            found = {}
            for k in z.files:
                name, zone, n, first = k.split("|")
                found[name, zone] = np.full(int(n), -9.0, np.float32)
                found[name, zone][int(first):int(first) + len(z[k])] = z[k]
            return url, found
    url, found = measure_model(job)
    small = {}
    for (name, zone), top in found.items():
        at = np.flatnonzero(top > -8)
        small[f"{name}|{zone}|{len(top)}|{at[0]}"] = top[at[0]:at[-1] + 1].round(3)
    if shutil.disk_usage(ROOT).free > DISK_FREE_B:
        CACHE.mkdir(parents=True, exist_ok=True)
        half = key.with_name(f"half_{key.name}")
        np.savez_compressed(half, **small)
        half.replace(key) if half.stat().st_size < CACHE_MAX_B else half.unlink()
    return url, found


def zones() -> dict[str, tuple[str, tuple[float, float], tuple[float, float]]]:
    """What is looked for: its class, and where it lies beside a track (left from, to; up from, to)."""
    out = {"ties": ("tie", (-1.5, 1.5), (-0.6, -0.10)), "bed": ("bed", (-2.0, 2.0), (-1.0, -0.12))}
    for side in (1, -1):
        span = lambda a, b: tuple(sorted((side * a, side * b)))  # noqa: E731, B023
        out[f"rail{side}"] = ("head", span(RAIL_X - 0.07, RAIL_X + 0.07), (-0.08, 0.05))
        out[f"cover{side}"] = ("cover", span(SIDE_X - 0.13, SIDE_X + 0.22), (0.10, 0.32))
        out[f"contact{side}"] = ("rust", span(SIDE_X - 0.09, SIDE_X + 0.09), (0.0, 0.19))
    return out


def binned(points: dict[str, np.ndarray]) -> dict[tuple[str, str], np.ndarray]:
    """For each track and each of zones(): the highest point in every BIN_M along it, -9 where there is none. Only what was found."""
    points = {c: p[np.unique((np.floor(p / 0.04).astype(np.int64) * (1, 4_000_037, 16_000_148_000_000)).sum(1), return_index=True)[1]] if len(p) else p for c, p in points.items()}
    out = {}
    for name, (leg, along, tree, low, high) in TRACKS.items():
        for c, p in points.items():
            p = p[((p[:, :2] > low) & (p[:, :2] < high)).all(1)]
            if not len(p):
                continue
            p = p[np.isfinite(tree.query(p[:, :2], distance_upper_bound=REACH_M)[0])]
            rel = unroll(p, leg, tree, along)
            for zone, (of, (l0, l1), (u0, u1)) in zones().items():
                if of != c:
                    continue
                r = rel[(rel[:, 1] >= l0) & (rel[:, 1] <= l1) & (rel[:, 2] >= u0) & (rel[:, 2] <= u1)]
                if len(r):
                    n = int(along[-1] / BIN_M)
                    top = np.full(n, -9.0, np.float32)
                    np.maximum.at(top, (r[:, 0] / BIN_M).astype(int).clip(0, n - 1), r[:, 2])
                    out[name, zone] = top
    return out


def start_worker(tracks: dict[str, np.ndarray]) -> None:
    """A map of the cells of CELL_M that a track passes, and those beside them: asking it costs next to nothing."""
    global MAP, CORNER, TRACKS, RULES
    RULES = hashlib.sha1(repr((zones(), CLASSES, BIN_M, REACH_M, 1)).encode() + b"".join(p.tobytes() for p in tracks.values())).hexdigest()
    TRACKS = {k: (p[:, :4], np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p[:, 1:3], axis=0).T))]), cKDTree(p[:, 1:3]),
                  p[:, 1:3].min(0) - REACH_M, p[:, 1:3].max(0) + REACH_M) for k, p in tracks.items()}
    points = np.vstack([p[:, 1:3] for p in tracks.values()])
    CORNER = points.min(0) - 3 * CELL_M
    cell = ((points - CORNER) / CELL_M).astype(int)
    MAP = np.zeros(cell.max(0) + 4, bool)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            MAP[cell[:, 0] + dx, cell[:, 1] + dy] = True


def by_a_track(points: np.ndarray) -> np.ndarray:
    cell = ((points[:, :2] - CORNER) / CELL_M).astype(int)
    inside = ((cell >= 0) & (cell < MAP.shape)).all(1)
    cell = cell.clip(0, np.array(MAP.shape) - 1)
    return inside & MAP[cell[:, 0], cell[:, 1]]


def filled(have: np.ndarray, gap_m: float) -> np.ndarray:
    """have, with the holes no longer than gap_m closed."""
    at = np.flatnonzero(have)
    small = np.flatnonzero((np.diff(at) - 1) * BIN_M <= gap_m)
    turn = np.zeros(len(have) + 1, int)
    turn[at[small]] += 1
    turn[at[small + 1]] -= 1
    return have | (np.cumsum(turn)[:-1] > 0) if len(at) else have


def look(name: str, path: np.ndarray, tops: dict[str, np.ndarray], others: cKDTree) -> dict:
    leg, path = path[:, :4].copy(order="F"), path.copy(order="F")  # whole columns: np.interp would copy them at every call
    along = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(leg[:, 1:3], axis=0).T))])
    n = int(along[-1] / BIN_M)
    have_at = lambda zone: tops.get(zone, np.full(n, -9.0)) > -8  # noqa: E731
    main = lambda k: round(float(np.interp((k + 0.5) * BIN_M, along, path[:, 4])), 1)  # noqa: E731
    here = lambda k: np.array([np.interp((k + 0.5) * BIN_M, along, leg[:, c]) for c in (1, 2, 3)])  # noqa: E731
    out = []

    def add(what: str, a: int, b: int, **more: object) -> None:
        out.append({"track": name, "what": what, "s0": main(a), "s1": main(b), "own0": round(a * BIN_M, 1), "own1": round((b + 1) * BIN_M, 1),
                    "length_m": round((b - a + 1) * BIN_M, 2), **more})

    rails = {side: filled(have_at(f"rail{side}"), 0.25) for side in (1, -1)}
    for side, have in rails.items():
        for a, b in stretches(~have, join=1):
            if (b - a + 1) * BIN_M > RAIL_GAP_M:
                add("rail", a, b, side=side, end=bool(a == 0 or b == n - 1), both=bool((~rails[-side][a:b + 1]).mean() > 0.5))
    laid = rails[1] | rails[-1]
    ties = filled(have_at("ties"), TIE_GAP_M)
    bed = filled(have_at("bed"), BED_GAP_M)
    for what, have, least in (("ties", ties, TIE_GAP_M), ("bed", bed, BED_GAP_M)):
        for a, b in stretches(laid & ~have, join=1):
            if (b - a + 1) * BIN_M > least:
                add(what, a, b)
    for side in (1, -1):
        cover, contact = (filled(have_at(f"{part}{side}"), THIRD_GAP_M) for part in ("cover", "contact"))
        steel = tops.get(f"contact{side}", np.full(n, -9.0))
        for a, b in stretches(cover | contact, join=1):
            ramps = []
            for end, way in ((a, 1), (b, -1)):
                inner = steel[np.clip(end + way * np.arange(12, 25), 0, n - 1)].max()  # 3 to 6 m in
                ramps.append(bool(steel[end] > -8 and inner - steel[end] > RAMP_FALL_M))
            add("third", a, b, side=side, ramps=ramps, cover=round(float(cover[a:b + 1].mean()), 2), contact=round(float(contact[a:b + 1].mean()), 2),
                near=[round(float(others.query(here(k)[:2])[0]), 2) for k in (a, b)], at_end=[bool(a <= 2), bool(b >= n - 3)])
    return {"track": name, "length_m": round(float(along[-1]), 1), "faults": out}


def main() -> None:
    ask = argparse.ArgumentParser()
    ask.add_argument("--trial", type=Path)
    ask.add_argument("--json", type=Path)
    ask.add_argument("--only", nargs="*")
    ask.add_argument("--quiet", action="store_true")
    args, began = ask.parse_args(), time.time()
    tracks = paths()
    jobs = []
    for m in json.loads((SF / "models.json").read_text())["models"]:
        path = ROOT / "assets" / m["url"]
        if path.suffix != ".glb":
            continue
        if args.trial and (args.trial / path.name).exists():
            path = args.trial / path.name
        jobs.append((path.stat().st_size, m["url"], str(path)))
    jobs = [(u, p) for _, u, p in sorted(jobs, reverse=True)]
    tops: dict[str, dict[str, np.ndarray]] = {name: {} for name in tracks}
    with ProcessPoolExecutor(3, initializer=start_worker, initargs=(tracks,)) as pool:
        for _, got in pool.map(read_model, jobs):
            for (name, zone), top in got.items():
                tops[name][zone] = np.maximum(tops[name][zone], top) if zone in tops[name] else top
    print(f"read in {time.time() - began:.0f} s", file=sys.stderr, flush=True)
    result = []
    for name, path in tracks.items():
        if args.only and name not in args.only:
            continue
        around = cKDTree(path[:, 1:3])
        rest = np.vstack([q[:, 1:3] for other, q in tracks.items() if other != name] or [np.full((1, 2), 1e9)])
        away = rest[around.query(rest)[0] > 0.6]  # not our own track drawn in another file
        result.append(look(name, path, tops[name], cKDTree(away)))
    if args.json:
        args.json.write_text(json.dumps(result, indent=0) + "\n")
    faults = [f for r in result for f in r["faults"]]
    if not args.quiet:
        for f in faults:
            print(f"{f['track']:12}{f['what']:6} s {f['s0']:9.1f} to {f['s1']:9.1f} {f['length_m']:8.1f} m ", {k: v for k, v in f.items() if k not in ("track", "what", "s0", "s1", "length_m", "own0", "own1")})
    for what in ("rail", "ties", "bed"):
        some = [f for f in faults if f["what"] == what]
        print(f"{what}: {len(some)}, {sum(f['length_m'] for f in some):.0f} m")
    third = [f for f in faults if f["what"] == "third"]
    stubs = [f for f in third if f["length_m"] < STUB_M]
    print(f"contact rail: {len(third)} runs, {len(stubs)} shorter than {STUB_M:.0f} m, {sum(not r for f in third for r in f['ramps'])} ends of {2 * len(third)} cut off square")


if __name__ == "__main__":
    main()
