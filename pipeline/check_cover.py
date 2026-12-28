# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy"]
# ///
"""What lies on the ground in the shipped models, against the ground drawn under it (with check_fences.py).

  buried    a tie of any track (a station's side tracks, Caltrain's, a yard's) whose top lies under the drawn ground
  floating  a tie more than FLOAT_M over the ground with nothing drawn under it (no ballast, bed or deck)
  cut       a paving sheet (a trackbed, a lot, asphalt drawn by a model; SHEET) that the ground comes up through:
            square metres where the ground lies over its top, which is what draws its jagged edges
  through   a weed or grass tuft standing under paving, a platform, a bed or a floor: some surface other than the
            ground lies between its foot and WEED_H over it
  hanging   a weed whose foot is more than HANG_M over the ground, with no other surface under it
The ground is every model's ground mesh (GROUND). Counts come per model file. The ties of the line's own track
(track_*.glb) are checked by check_track.py and left out here.

Run:  uv run pipeline/check_cover.py                  every model of assets/sf/models.d
      uv run pipeline/check_cover.py --near X Y R     only within R metres of (X east, Y north)
      uv run pipeline/check_cover.py --json FILE      also write every fault found, with its place
      uv run pipeline/check_cover.py --self-check
Exits 1 when any fault is found.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_track import accessor, read_glb, world_matrices  # noqa: E402
from drawn_surface import FENCE, GROUND, NOT_SURFACE, SF, heights_at, parts  # noqa: E402

TIE = re.compile(r"(^|_)ties?($|_)|sleeper", re.I)
SHEET = re.compile(r"_bed$|asphalt|paving|^oa_lot|(?<!el_cerrito_)plaza|apron", re.I)  # not the parts of El Cerrito Plaza station
WEED = re.compile(r"weed|grass_tuft|straw", re.I)
OWN_TRACK = re.compile(r"^sf/track_")  # check_track.py's
CELL_M = 0.5      # ties and sheet samples this close are one
BURY_M = 0.05     # the ground may reach this far over a tie's top before it shows
FLOAT_M = 0.6     # a tie this far over the ground needs ballast, a bed or a deck under it
SHEET_STEP_M = 1.0
CUT_M = 0.05
WEED_LOW_M, WEED_H = 0.05, 0.6
HANG_M = 1.0      # a weed this far over whatever is drawn under it hangs in the air; less is a slope between two samples
DEEP_M = 3.0      # deeper under the ground than this, a tie or sheet is in a tunnel or an underground station
KINDS = ("ties", "buried", "floating", "sheet_m2", "cut", "weeds", "through", "hanging")
FAULTS = ("buried", "floating", "cut", "through", "hanging")


def flat(t: np.ndarray) -> np.ndarray:
    """The triangles that face up or down (not walls)."""
    if not len(t):
        return t
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    return t[np.abs(n[:, 2]) / np.maximum(np.linalg.norm(n, axis=1), 1e-12) > 0.3]


def upward(t: np.ndarray) -> np.ndarray:
    """The triangles that face up. The hidden underside of a paved floor was taken for a bed, and drawn_bed_ground.py let the
    ground down a metre under it at both El Cerrito stations."""
    t = flat(t)
    return t[np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 2] > 0] if len(t) else t


def thin(points: np.ndarray) -> np.ndarray:
    """One point per CELL_M cell in plan, the highest."""
    if not len(points):
        return points
    cell = np.round(points[:, :2] / CELL_M).astype(np.int64)
    order = np.lexsort((-points[:, 2], cell[:, 1], cell[:, 0]))
    first = np.r_[True, np.any(np.diff(cell[order], axis=0) != 0, axis=1)]
    return points[order[first]]


def sheet_samples(t: np.ndarray) -> np.ndarray:
    """Points about SHEET_STEP_M apart over triangles, with the height there."""
    out = [t.mean(1)] if len(t) else [np.zeros((0, 3))]
    for a, b, c in t:
        n = int(max(np.linalg.norm(b[:2] - a[:2]), np.linalg.norm(c[:2] - a[:2])) // SHEET_STEP_M)
        if n < 2:
            continue
        u, v = np.meshgrid(np.linspace(0, 1, n + 1), np.linspace(0, 1, n + 1))
        k = u + v <= 1
        out.append(a + u[k, None] * (b - a) + v[k, None] * (c - a))
    return np.concatenate(out)


def weeds_of(path: Path) -> np.ndarray:
    """(x, y, foot) of every instanced weed or tuft."""
    doc, blob = read_glb(path)
    mats = dict(world_matrices(doc))
    out = [np.zeros((0, 3))]
    for n in doc["nodes"]:
        ext = n.get("extensions", {}).get("EXT_mesh_gpu_instancing")
        if not ext or "mesh" not in n or "TRANSLATION" not in ext["attributes"]:
            continue
        names = [doc["materials"][q["material"]]["name"] for q in doc["meshes"][n["mesh"]]["primitives"] if "material" in q]
        if not any(WEED.search(m) for m in names):
            continue
        t = accessor(doc, blob, ext["attributes"]["TRANSLATION"]).astype(float)
        m = mats.get(n["mesh"])
        if m is not None:
            t = t @ m[:3, :3].T + m[:3, 3]
        out.append(np.column_stack([t[:, 0], -t[:, 2], t[:, 1]]))
    return np.concatenate(out)


def gather(models: list[dict], assets: Path, skip_ties: re.Pattern = OWN_TRACK) -> tuple[np.ndarray, list[str]]:
    """Ties, sheet samples and weeds of every model, as rows (owner, kind, x, y, z): kind 0 tie, 1 sheet, 2 weed.
    The ties of models whose url skip_ties finds are left out."""
    rows, urls = [np.zeros((0, 5))], []
    for e in models:
        path = assets / e["url"].removeprefix("sf/")
        if path.suffix != ".glb" or not path.exists():
            continue
        o = len(urls)
        urls.append(e["url"])
        ties, sheets = [np.zeros((0, 3))], [np.zeros((0, 3))]
        for name, t in parts(path):
            if TIE.search(name) and not skip_ties.search(e["url"]):
                f = flat(t)
                ties.append(np.column_stack([f[:, :, :2].mean(1), f[:, :, 2].max(1)]))
            elif SHEET.search(name) and not GROUND.search(name):
                sheets.append(sheet_samples(upward(t)))
        for kind, pts in enumerate((thin(np.concatenate(ties)), thin(np.concatenate(sheets)), weeds_of(path))):
            rows.append(np.column_stack([np.full(len(pts), o), np.full(len(pts), kind), pts]))
    return np.concatenate(rows), urls


def heights(models: list[dict], P: np.ndarray, assets: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """For each row of P: the highest ground over its place, the highest other surface under a tie's top or a weed's foot, and
    what other surface lies over a weed's foot ("" for none)."""
    ground, support, cover = np.full(len(P), -np.inf), np.full(len(P), -np.inf), np.full(len(P), "", object)
    if not len(P):
        return ground, support, cover
    tree = cKDTree(P[:, 2:4])
    lo, hi = P[:, 2:4].min(0) - 5, P[:, 2:4].max(0) + 5
    kind, z0 = P[:, 1], P[:, 4]
    for e in models:
        path = assets / e["url"].removeprefix("sf/")
        if path.suffix != ".glb" or not path.exists():
            continue
        for name, t in parts(path):
            if FENCE.search(name) or NOT_SURFACE.search(name) or not len(t):
                continue
            keep = (t[..., 0].max(1) >= lo[0]) & (t[..., 1].max(1) >= lo[1]) & (t[..., 0].min(1) <= hi[0]) & (t[..., 1].min(1) <= hi[1])
            is_ground = bool(GROUND.search(name))
            for i, z, _ in heights_at(flat(t[keep]), P[:, 2:4], tree):
                if is_ground:
                    ground[i] = max(ground[i], z)
                elif kind[i] != 1 and z < z0[i] + (WEED_LOW_M if kind[i] == 2 else -0.02):
                    support[i] = max(support[i], z)
                elif kind[i] == 2 and z0[i] + WEED_LOW_M < z <= z0[i] + WEED_H:
                    cover[i] = name
    return ground, support, cover


def faults_of(P: np.ndarray, ground: np.ndarray, support: np.ndarray, cover: np.ndarray) -> dict[str, np.ndarray]:
    kind, z0 = P[:, 1], P[:, 4]
    has = ground > -np.inf
    shallow = ground < z0 + DEEP_M
    return {"buried": (kind == 0) & has & (ground > z0 + BURY_M) & shallow,
            "floating": (kind == 0) & (z0 - np.maximum(ground, support) > FLOAT_M),
            "cut": (kind == 1) & has & (ground > z0 + CUT_M) & shallow,
            "through": (kind == 2) & (cover != ""),
            "hanging": (kind == 2) & has & (z0 - np.maximum(ground, support) > HANG_M)}


def check(models: list[dict], near: tuple[float, float, float] | None = None, assets: Path = SF) -> dict:
    P, urls = gather(models, assets)
    if near:
        P = P[np.hypot(P[:, 2] - near[0], P[:, 3] - near[1]) < near[2]]
    ground, support, cover = heights(models, P, assets)
    bad = faults_of(P, ground, support, cover)
    table: dict[int, dict] = defaultdict(lambda: defaultdict(float))
    for o, k in P[:, :2].astype(int):
        table[o][("ties", "sheet_m2", "weeds")[k]] += CELL_M ** 2 if k == 1 else 1
    faults = []
    for name, m in bad.items():
        for i in np.flatnonzero(m):
            o = int(P[i, 0])
            table[o][name] += CELL_M ** 2 if name == "cut" else 1
            faults.append({"kind": name, "model": urls[o], "xy": P[i, 2:4].round(1).tolist(), "z": round(float(P[i, 4]), 2),
                           "ground": None if ground[i] == -np.inf else round(float(ground[i]), 2), "under": cover[i] or None})
    rows = [{"model": urls[o], **{k: round(v, 1) for k, v in r.items()}} for o, r in sorted(table.items())]
    return {"all": rows, "table": [r for r in rows if any(r.get(k) for k in FAULTS)], "faults": faults}


def print_table(result: dict) -> int:
    print(f"{'model':58s}" + "".join(f"{k:>10s}" for k in KINDS))
    total = {k: sum(r.get(k, 0) for r in result["all"]) for k in KINDS}
    for r in result["table"]:
        print(f"{r['model']:58s}" + "".join(f"{r.get(k, 0):10.0f}" for k in KINDS))
    print(f"{'all ' + str(len(result['all'])) + ' models':58s}" + "".join(f"{total[k]:10.0f}" for k in KINDS))
    return int(any(total[k] for k in FAULTS))


def self_check() -> None:
    """Made-up ties, a bed and weeds against a made-up ground."""
    assert TIE.search("stn_mb_tie") and TIE.search("oa_mouth_ties") and not TIE.search("tied_wall")
    assert SHEET.search("oa_plaza") and not SHEET.search("stn_plain_3.station_el_cerrito_plaza_s35142_s35179"), "a station's name is no bed"
    assert SHEET.search("stn_mb_bed") and GROUND.search("red_ground_near_street_asphalt") and not GROUND.search("red_ground_far_skirt")
    pts = thin(np.array([[0.1, 0.1, 1.0], [0.2, 0.1, 2.0], [5.0, 5.0, 0.0]]))
    assert len(pts) == 2 and pts[:, 2].max() == 2.0, pts
    sq = np.array([[[0, 0, 1], [4, 0, 1], [4, 4, 1]], [[0, 0, 1], [4, 4, 1], [0, 4, 1]]], float)
    s = sheet_samples(sq)
    assert len(s) > 8 and np.allclose(s[:, 2], 1.0)
    assert len(flat(np.r_[sq, np.array([[[0, 0, 0], [1, 0, 0], [1, 0, 1]]], float)])) == 2, "a wall is not flat"
    assert len(upward(np.r_[sq, sq[:, ::-1] - [0, 0, 1]])) == 2, "the underside of a slab is not a bed"
    # rows (owner, kind, x, y, z): a tie under a hill, one over a gap, one on ballast; a bed under the ground; a weed under a floor,
    # one on the ground, one in the air, one on a bank over the ground
    P = np.array([[0, 0, 0, 0, 1.0], [0, 0, 1, 0, 3.0], [0, 0, 2, 0, 3.0], [0, 1, 3, 0, 1.0], [0, 2, 4, 0, 1.0], [0, 2, 5, 0, 1.0], [0, 2, 6, 0, 4.0], [0, 2, 7, 0, 4.0]])
    ground = np.array([1.5, 1.0, 1.0, 1.2, 1.0, 1.0, 1.0, 1.0])
    support = np.array([-np.inf, -np.inf, 2.8, -np.inf, -np.inf, -np.inf, -np.inf, 3.9])
    cover = np.array(["", "", "", "", "stn_floor", "", "", ""], object)
    got = {k: np.flatnonzero(v).tolist() for k, v in faults_of(P, ground, support, cover).items()}
    deep = faults_of(P[:1], np.array([9.0]), np.array([-np.inf]), np.array([""], object))
    assert not deep["buried"].any(), "a tie 8 m under the ground is in a tunnel"
    assert got == {"buried": [0], "floating": [1], "cut": [3], "through": [4], "hanging": [6]}, got
    print("self-check passed")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--near", nargs=3, type=float, metavar=("X", "Y", "R"))
    ap.add_argument("--json")
    ap.add_argument("--assets", default=str(SF), help="a staged copy of assets/sf")
    ap.add_argument("--self-check", action="store_true")
    args = ap.parse_args()
    self_check()
    if args.self_check:
        return 0
    assets = Path(args.assets)
    models = [json.loads(f.read_text()) for f in sorted((assets / "models.d").glob("*.json"))]
    result = check(models, tuple(args.near) if args.near else None, assets)
    if args.json:
        Path(args.json).write_text(json.dumps(result) + "\n")
    return print_table(result)


if __name__ == "__main__":
    sys.exit(main())
