"""Ties for the tracks that are drawn plainly: one flat board each.

The freight yards beside West Oakland and Richmond and the far part of the Colma yard were drawn as gravel and rails only,
to save triangles, and from Outside those rails lay on nothing. A tie seen from ten metres and more is its top: two
triangles. The game already lets every tie sink into its gravel far away (sim/src/models.js TIE_SINK_M).

lay() works out where the boards go, for blender/build_open_air_rail.py and pipeline/far_yard.py. Run as a script it puts them
into models built before:
  tools/lidar/.venv/bin/python pipeline/tie_tops.py OUTDIR      patched copies of the live models that lack them, to look at first
  tools/lidar/.venv/bin/python pipeline/tie_tops.py --test
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
IN = 0.0254
WOOD = (19.5 * IN, 102 * IN, 9 * IN)  # pitch, length, width: blender/build_open_air_rail.py's
BART = (30 * IN, 2.82, 0.28)  # blender/track_sections.py's
APART_M = 0.01  # between the ends of two tracks' ties where the tracks part
WOOD_COLOUR = (0.045, 0.038, 0.032)  # blender/build_open_air_rail.py TIES
SEEN_M = 250.0  # farther than this from the line a tie is thinner than a pixel (0.23 m at 250 m), and most freight track lies there
SHORTEST_M = 0.35  # a shorter rest of a tie is left out


def lay(tracks: list[tuple[np.ndarray, bool]], size: tuple[float, float, float]) -> list[np.ndarray]:
    """For each track, given as (points (east, north, top of the ties), whether it needs boards): their corners (n, 4, 3),
    anticlockwise from above. Where two tracks run into one another the later one's ties end at the earlier one's,
    so that no two lie in one plane. Tracks that have ties already count as laid first."""
    pitch, length, width = size
    out: list[np.ndarray] = [np.zeros((0, 4, 3))] * len(tracks)
    laid: dict[tuple[int, int], list[np.ndarray]] = {}  # the ties so far by the square of cell_m they lie in
    cell_m = length + 1.0
    for k in sorted(range(len(tracks)), key=lambda i: tracks[i][1]):
        p, wanted = tracks[k]
        step = np.hypot(*np.diff(p[:, :2], axis=0).T)
        p = p[np.r_[True, step > 1e-6]]
        run = np.r_[0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]
        at = np.arange(pitch / 2, run[-1], pitch)
        c = np.column_stack([np.interp(at, run, p[:, a]) for a in range(3)])
        if not len(c):
            continue
        ahead = np.column_stack([np.interp(at + 0.5, run, p[:, a]) - np.interp(at - 0.5, run, p[:, a]) for a in range(3)])
        ahead /= np.linalg.norm(ahead[:, :2], axis=1)[:, None]
        left = np.column_stack([-ahead[:, 1], ahead[:, 0]])
        ends = np.tile([-length / 2, length / 2], (len(c), 1))  # metres left
        squares = np.floor(c[:, :2] / cell_m).astype(int)
        for i, (x, y) in enumerate(squares) if wanted else ():
            near = [t for dx in (-1, 0, 1) for dy in (-1, 0, 1) for t in laid.get((x + dx, y + dy), ())]
            if not near:
                continue
            rel = np.array(near) - c[i]
            rel = rel[(np.hypot(rel[:, 0], rel[:, 1]) < cell_m) & (np.abs(rel[:, :2] @ ahead[i, :2]) < pitch) & (np.abs(rel[:, 2]) < 0.6)]
            for over in rel[:, :2] @ left[i]:
                if over >= 0:
                    ends[i, 1] = min(ends[i, 1], over - length / 2 - APART_M)
                else:
                    ends[i, 0] = max(ends[i, 0], over + length / 2 + APART_M)
        for (x, y), centre in zip(squares, c):
            laid.setdefault((x, y), []).append(centre)
        if not wanted:
            continue
        keep = ends[:, 1] - ends[:, 0] > SHORTEST_M
        c, ahead, left, ends = c[keep], ahead[keep], left[keep], ends[keep]
        corner = [c + ahead * a * width / 2 + np.column_stack([left * ends[:, [b]], np.zeros(len(c))]) for a, b in ((-1, 0), (1, 0), (1, 1), (-1, 1))]
        out[k] = np.stack(corner, axis=1)
    return out


def rail_plan(plan: dict, cell_m: float, chunk: int) -> dict[int, np.ndarray]:
    """The boards of a stretch's rail.json by the file they go in: as blender/build_open_air_rail.py build() shares out its track."""
    parts, cells = [], []
    for t in plan["tracks"]:
        points = np.array(t["points"], float)
        full = (points[:, 4] > 0) & (t["kind"] != "yard")
        for a in range(0, len(points) - 1, chunk):
            part, here = points[a:a + chunk + 1], full[a:a + chunk + 1]
            cuts = np.flatnonzero(np.diff(here)) + 1
            for lo, hi in zip(np.r_[0, cuts], np.r_[cuts, len(part)]):
                if hi - max(lo - 1, 0) >= 2:
                    parts.append((part[max(lo - 1, 0):hi, :3], not here[lo]))
                    cells.append(int(t["s"][a] // cell_m))
    line = np.array(json.loads((ROOT / "assets" / "sf" / "centerline_red.json").read_text())["points"], float)[::10, 1:3]  # every 20 m
    out: dict[int, list[np.ndarray]] = {}
    for cell, boards in zip(cells, lay(parts, WOOD)):
        middle = boards.mean(1)[:, :2]
        away = [np.hypot(*(line - m).T).min() for m in middle]
        boards = boards[np.array(away, float) < SEEN_M]
        if len(boards):
            out.setdefault(cell, []).append(boards)
    return {cell: np.concatenate(b) for cell, b in out.items()}


def flat_part(boards: np.ndarray, at: np.ndarray) -> tuple[np.ndarray, ...]:
    """Points, normals, uv (metres) and order of a model part, for a node that stands at `at` (y up)."""
    flat = boards.reshape(-1, 3)
    points = flat[:, [0, 2, 1]] * (1, 1, -1) - at
    order = (np.arange(len(boards))[:, None] * 4 + [0, 1, 2, 0, 2, 3]).ravel()
    return points, np.tile([0.0, 1.0, 0.0], (len(points), 1)), flat[:, :2] - np.floor(flat[:, :2].min(0)), order


def patch(source: Path, out: Path, boards: np.ndarray, name: str, colour: tuple[float, float, float] = WOOD_COLOUR) -> str:
    """A copy of a model with the boards added to its one mesh, under its own material of this name or a new one."""
    from clear_shared_faces import Model  # here: Blender, which imports lay(), has no shapely
    model = Model(source)
    looks = model.doc["materials"]
    index = next((i for i, m in enumerate(looks) if m["name"] == name), len(looks))
    if index == len(looks):
        looks.append({"name": name, "pbrMetallicRoughness": {"baseColorFactor": [*colour, 1.0], "metallicFactor": 0.0, "roughnessFactor": 0.9}})
    (node,) = [n for n in model.doc["nodes"] if "mesh" in n]
    assert set(node) <= {"mesh", "name", "translation", "extras"}, node
    model.add(node["mesh"], index, *flat_part(boards, np.array(node.get("translation", (0, 0, 0)))))
    out.parent.mkdir(parents=True, exist_ok=True)
    model.path = out
    model.write()
    return f"{source.name}: {len(boards)} ties, {source.stat().st_size / 1e6:.2f} to {out.stat().st_size / 1e6:.2f} MB"


def test() -> None:
    straight = np.array([[0, 0, 5.0], [100, 0, 5.0]])
    (one,) = lay([(straight, True)], WOOD)
    assert len(one) == len(np.arange(WOOD[0] / 2, 100, WOOD[0])) and np.allclose(one[..., 2], 5)
    turn = np.cross(one[:, 1] - one[:, 0], one[:, 2] - one[:, 0])
    assert (turn[:, 2] > 0).all(), "a tie faces down"
    parting = np.column_stack([np.linspace(0, 100, 51), np.linspace(0, 10, 51), np.full(51, 5.0)])
    a, b = lay([(straight, True), (parting, True)], WOOD)
    assert len(a) == len(one) and 0 < len(b) < len(a), "the second track lays ties in the first one's"
    inner = b[:, :, 1].min(1)
    assert (inner >= WOOD[1] / 2 - 0.12).all(), inner.min()
    a, b = lay([(straight, True), (parting, False)], WOOD)
    assert len(a) < len(one) and not len(b), "a track with ties of its own comes first"
    print("tie_tops: ok")


if __name__ == "__main__":
    if "--test" in sys.argv:
        test()
        sys.exit()
    folder, live = Path(sys.argv[1]), ROOT / "assets" / "sf"
    for stretch in ("west_oakland", "red_north"):
        plan = json.loads((ROOT / "data" / "open_air" / stretch / "rail.json").read_text())
        for cell, boards in sorted(rail_plan(plan, 250, 40).items()):
            name = f"open_air/rail_{stretch}_s{cell * 250}.glb"
            print(patch(live / name, folder / name, boards, "oa_rail_tie"))
