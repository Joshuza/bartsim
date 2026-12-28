"""No track piece may lie in the planes of another: side tracks, crossovers and the main tracks are separate
models, so pipeline/flicker_guard.py, which looks at one model at a time, passes a side track lying in a main one.

Holds every track model the game loads against all the others at once, with check_flicker.py's own rule for two surfaces in one
plane. Gravel on gravel counts too. Only triangles that share a NEAR_M cell with another piece are compared, and pairs inside
one piece are left to the guard, which is why the whole line takes two minutes and 2 GB.

  python pipeline/flicker_tracks.py                      every pair of pieces over MOST_M2 or SAME_M2, exit 1 if there is one
  python pipeline/flicker_tracks.py --all                every pair of pieces with any overlap, with the places
  python pipeline/flicker_tracks.py --stage DIR ...      a trial's models from DIR in place of the live ones
  python pipeline/flicker_tracks.py --kept               the first again, from its last report while no track piece has changed
  python pipeline/flicker_tracks.py --write              after a fix: sets the fixture to today's areas; then write the reason for each new pair in it
  python pipeline/flicker_tracks.py --test               checks itself
sim/fixtures/flicker_tracks.json lists the pairs that may be over the limits, each with its area, which may only come down, and
the reason it may stay. A pair without a reason fails. To part two pieces: pipeline/shared_beds.py (their heights), then
pipeline/clear_shared_faces.py (one of them gives way).
Needs the Python with numpy and shapely (tools/lidar/.venv).
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import io
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import check_flicker as flicker  # noqa: E402
import flicker_guard  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "assets/sf"
MOST_M2 = 0.5  # of two materials, between two pieces: a few end faces of rails and ties where one piece meets the next
SAME_M2 = 1.5  # of one material on itself, where a swap hardly shows: two gravel shoulders crossing at a grazing angle
FIXTURE = ROOT / "sim/fixtures/flicker_tracks.json"
SLACK_M2 = 0.1  # a rebuild moves a few triangles; less than this is no change
NEAR_M = np.array([1.0, 0.1, 1.0])  # flat in height: beds, ties and rails side by side at one level mostly fall apart by this
BLOCK_M = 500.0  # the pieces are sifted this much of the line at a time, to bound the memory
REACH_M = 0.005  # past the gap check_flicker.py allows, so two faces either side of a cell's border still meet


def pieces(stages: list[Path]) -> list[Path]:
    """The track models of the game, each from the first stage folder that has it."""
    listed = {m["url"] for m in json.loads((MODELS / "models.json").read_text())["models"] if m["url"].startswith("sf/track_")}
    live = [MODELS.parent / url for url in sorted(listed)]
    return [next((s / p.name for s in stages if (s / p.name).exists()), p) for p in live]


def shared_cells(corners: np.ndarray, piece: np.ndarray) -> np.ndarray:
    """Which triangles have a triangle of another piece in one of the NEAR_M cells their box reaches."""
    low, high = np.floor((corners.min(1) - REACH_M) / NEAR_M).astype(np.int64), np.floor((corners.max(1) + REACH_M) / NEAR_M).astype(np.int64)
    low, high = low - low.min(0), high - low.min(0)
    span = high.max(0) + 1
    wide = high - low + 1
    count = wide.prod(1)
    owner = np.repeat(np.arange(len(corners)), count)
    k = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
    w = wide[owner]
    cell = low[owner] + np.column_stack([k // (w[:, 1] * w[:, 2]), k // w[:, 2] % w[:, 1], k % w[:, 2]])
    key = (cell[:, 0] * span[1] + cell[:, 1]) * span[2] + cell[:, 2]
    _, place = np.unique(key, return_inverse=True)
    first, last = np.full(place.max() + 1, len(piece)), np.full(place.max() + 1, -1)
    np.minimum.at(first, place, piece[owner])
    np.maximum.at(last, place, piece[owner])
    near = np.zeros(len(corners), bool)
    near[owner[(first != last)[place]]] = True
    return near


def beside_another(corners: np.ndarray, piece: np.ndarray) -> np.ndarray:
    """Which triangles shared_cells() keeps, worked out a block of BLOCK_M at a time."""
    low, high = (np.floor(f(1)[:, [0, 2]] / BLOCK_M).astype(int) for f in (corners.min, corners.max))
    near = np.zeros(len(corners), bool)
    blocks = np.unique(np.concatenate([low, high, np.column_stack([low[:, 0], high[:, 1]]), np.column_stack([high[:, 0], low[:, 1]])]), axis=0)
    for block in blocks:
        here = np.flatnonzero((low <= block).all(1) & (high >= block).all(1))
        if (piece[here] != piece[here[0]]).any():
            near[here] |= shared_cells(corners[here], piece[here])
    return near


def between(parts: list[tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]]) -> list[tuple[int, int, float, np.ndarray]]:
    """(triangle, triangle, area, place), numbered through all parts, of each pair from two parts that lies in one plane.
    A part is its triangles, their materials, whether each is drawn from both sides, and its web copy's steps."""
    corners, which, both, grid = (np.concatenate([p[i] for p in parts]) for i in range(4))
    piece = np.repeat(np.arange(len(parts)), [len(p[0]) for p in parts])
    kept = np.flatnonzero(beside_another(corners, piece))
    cross = np.cross(corners[kept, 1] - corners[kept, 0], corners[kept, 2] - corners[kept, 0])
    size = np.linalg.norm(cross, axis=1)
    solid = size > 2 * flicker.AREA_M2 * 0.25
    kept, cross, size = kept[solid], cross[solid], size[solid]
    if not len(kept):
        return []
    corners, piece, both, grid = corners[kept], piece[kept], both[kept], grid[kept]
    normal = cross / size[:, None]
    flip = np.sign(normal[np.arange(len(normal)), np.abs(normal).argmax(1)])
    gap, one, found = flicker.GAP_M + 2 * grid.max(), np.arange(len(kept)), set()
    out = []
    for lo, members, _ in flicker.tiles(corners):
        if (piece[members] == piece[members[0]]).all():
            continue
        pairs = members[flicker.candidates(corners[members], normal[members], flip[members], gap, lo, lo + flicker.TILE_CELLS - 1)]
        for i, j in pairs[piece[pairs[:, 0]] != piece[pairs[:, 1]]]:
            if (i, j) not in found:
                found.add((i, j))
                out += flicker.overlap(i, j, corners, normal, one, both, True, grid, kept)
    return out


def load(path: Path) -> tuple[tuple, list[str]]:
    corners, which, materials, grid = flicker.read(path)
    return (corners, which, np.array([sides for _, sides in materials])[which], grid), [name for name, _ in materials]


def survey(paths: list[Path]) -> dict[tuple[str, str], list[tuple[float, str, str, np.ndarray]]]:
    """Every pair of pieces that share planes: (area, material, material, place) of each overlap."""
    parts, names = zip(*[load(p) for p in paths])
    starts = np.cumsum([0] + [len(p[0]) for p in parts])
    out = defaultdict(list)
    for a, b, area, at in between(list(parts)):
        i, j = (int(np.searchsorted(starts, t, side="right")) - 1 for t in (a, b))
        out[paths[i].stem, paths[j].stem].append((area, names[i][parts[i][1][a - starts[i]]], names[j][parts[j][1][b - starts[j]]], at))
    return out


def test() -> None:
    def bed(at: float, up: float, length: float = 30.0) -> tuple:
        p = np.array([[at, up, 0], [at, up, length], [at + 4, up, length], [at + 4, up, 0]], float)
        return np.array([p[[0, 1, 2]], p[[0, 2, 3]]]), np.zeros(2, int), np.zeros(2, bool), np.zeros(2)

    def area(*parts: tuple) -> float:
        return sum(x[2] for x in between(list(parts)))

    assert abs(area(bed(0, 0), bed(3, 0)) - 30) < 1e-6, "a metre of each bed lies in the other"
    assert area(bed(0, 0), bed(3, -0.02)) == 0, "2 cm lower is clear"
    assert area(bed(0, 0), bed(4, 0)) == 0, "side by side is clear"
    twice = tuple(np.concatenate([x, x]) for x in bed(0, 0))
    assert area(twice, bed(50, 0)) == 0, "a piece lying in itself is the guard's"
    assert abs(area(bed(0, 0, 300), bed(3, 0, 300)) - 300) < 1e-6, "across tiles each pair counts once"

    at = np.zeros(3)
    found = {"known": [(9.0, "ballast", "ballast", at)], "new": [(0.6, "ties", "ballast", at)], "small": [(1.4, "ties", "ties", at)]}
    assert worse(found, {"known": {"m2": 9.0, "why": "x"}}) == ["new"], "a known pair passes, a new one fails, a small one is let be"
    assert worse(found, {"known": {"m2": 8.0, "why": "x"}, "new": {"m2": 0.6, "why": ""}}) == ["known", "new"], "no growth, and no pair without a reason"
    print("ok")


def over_limit(rows: list[tuple]) -> bool:
    mixed = sum(area for area, m, n, _ in rows if m != n)
    return mixed > MOST_M2 or sum(row[0] for row in rows) - mixed > SAME_M2


def worse(found: dict[str, list[tuple]], known: dict[str, dict]) -> list[str]:
    """The pairs over the limits that the fixture does not have with a reason, or that are larger than it says."""
    allowed = {name: k["m2"] + SLACK_M2 for name, k in known.items() if k["why"]}
    return [name for name, rows in found.items() if over_limit(rows) and sum(row[0] for row in rows) > allowed.get(name, 0.0)]


def line(name: str, rows: list[tuple]) -> str:
    by = defaultdict(float)
    for area, m, n, _ in rows:
        by[f"{m} on {n}"] += area
    most = ", ".join(f"{k} {v:.2f}" for k, v in sorted(by.items(), key=lambda k: -k[1])[:4])
    return f"{sum(row[0] for row in rows):8.2f} m2  {name}: {most}  largest at {max(rows, key=lambda row: row[0])[3].round(1).tolist()}"


def report(paths: list[Path], everything: bool, write: bool = False) -> bool:
    """Prints the pairs, and says whether none is new or worse than the fixture allows."""
    found = {f"{a} with {b}": rows for (a, b), rows in survey(paths).items()}
    found = dict(sorted(found.items(), key=lambda f: -sum(row[0] for row in f[1])))
    over = {name: round(sum(row[0] for row in rows), 2) for name, rows in found.items() if over_limit(rows)}
    known = json.loads(FIXTURE.read_text()) if FIXTURE.exists() else {}
    if write:
        known = {name: {"m2": m2, "why": known.get(name, {}).get("why", "")} for name, m2 in over.items()}
        FIXTURE.write_text(json.dumps(known, indent=1) + "\n")
    bad = worse(found, known)
    print(f"{len(paths)} track pieces, {len(over)} pairs over the limits, {sum(over.values()):.1f} m2 in all, {len(bad)} of them new, worse or without a reason")
    for name in found if everything else bad:
        print(line(name, found[name]))
    return not bad


def kept_report(paths: list[Path]) -> bool:
    """report(), read back from the guard's cache when neither a track piece nor the check has changed."""
    code = [Path(__file__), Path(flicker.__file__)] + ([FIXTURE] if FIXTURE.exists() else [])
    key = hashlib.sha1("".join(f"{p.name} {flicker_guard.sha1(p)}\n" for p in code + paths).encode()).hexdigest()
    kept = flicker_guard.CACHE / f"tracks_{key}.txt"
    kept.parent.mkdir(parents=True, exist_ok=True)
    with (kept.parent / "tracks.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # a second run at the same time waits for the first one's report
        if not kept.exists():
            said = io.StringIO()
            with contextlib.redirect_stdout(said):
                clear = report(paths, False)
            for old in kept.parent.glob("tracks_*.txt"):
                old.unlink()
            kept.write_text(f"{'clear' if clear else 'over'}\n{said.getvalue()}")
    verdict, _, text = kept.read_text().partition("\n")
    print(text, end="")
    return verdict == "clear"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--stage", type=Path, nargs="*", default=[])
    p.add_argument("--all", action="store_true")
    p.add_argument("--kept", action="store_true")
    p.add_argument("--write", action="store_true")
    p.add_argument("--test", action="store_true")
    o = p.parse_args()
    if o.test:
        test()
        return 0
    paths = pieces(o.stage)
    return 0 if (kept_report(paths) if o.kept else report(paths, o.all, o.write)) else 1


if __name__ == "__main__":
    sys.exit(main())
