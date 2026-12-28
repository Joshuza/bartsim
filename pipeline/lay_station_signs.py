"""Lay a station's posters, maps, boards and their print flat on what is behind them.

The station builders keep each sheet 5 to 12 mm off its wall, and its edge shows a slit. This closes the gap in the finished
file. Run it on a station after building or baking it and before `npm run optimize`; sim/test/stationSigns.test.js fails until
that is done.

  tools/lidar/.venv/bin/python pipeline/lay_station_signs.py built.glb laid.glb
  tools/lidar/.venv/bin/python pipeline/lay_station_signs.py --check station.glb...   fails if a sign there does not lie flat yet
  tools/lidar/.venv/bin/python pipeline/lay_station_signs.py --test

Print lies on a board and the board on a wall, so it goes round until nothing moves. These stay where they are: what hangs free or
stands further off than MOST_M, what has a frame round it on three sides, and a sheet with the back of another sheet behind it,
which is a hanging sign seen from one side.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from check_flicker import FULL_M, GAP_M, grid_most, grids
from check_signs import IS_SIGN, NOT_SIGN, SIDES, first_hit
from lay_signs import GRID, Card, Glb, Part, closed_sides, find_cards, to_car

REACH_M = 0.08
SIGNS = re.compile(f"^(?!.*(?:{NOT_SIGN.pattern})).*(?:{IS_SIGN.pattern})", re.I)
REST_M = 0.0024  # as in the trains: under 2 mm a web copy's rounding makes sign and wall flicker
MOST_M = 0.050  # what stands off further is meant to; MacArthur's posters hung 47 mm off the glass with nothing round them
LEAST_MOVE_M = 0.0002
ROUNDS = 6
BLOCK_M = 6.0
SLIVER_M = 0.03  # a piece shorter than this has no direction of its own: the rounding of its corners tilts it
EDGE_M = 0.002  # what touches only this much of a sheet's edge is its frame


def room_behind(card: Card, corners: np.ndarray) -> tuple[float, float] | None:
    """The least and the usual gap behind a sheet, or None if it hangs free or has another sheet's back behind it."""
    n, middle = card.normal, corners.reshape(-1, 3).mean(0)
    places = middle + (np.einsum("kj,ijl->ikl", GRID, corners).reshape(-1, 3) - middle) * 0.98 - n * 1e-5
    facing = np.cross(card.near[:, 1] - card.near[:, 0], card.near[:, 2] - card.near[:, 0]) @ n
    gaps = first_hit(places, -n, card.near[facing > 0], REACH_M)
    backs = first_hit(places, -n, card.near[facing < 0], REACH_M)
    met = gaps < REACH_M - 1e-6
    if met.mean() < 0.5 or (backs < gaps - 1e-4).any():
        return None
    least, usual = float(gaps[met].min()), float(np.median(gaps[met]))
    # A small thing between the places measured from, such as a rivet, must not come through the sheet either.
    u = np.cross(n, [0, 1, 0] if abs(n[1]) < 0.9 else [1, 0, 0])
    u /= np.linalg.norm(u)
    across, own, points = np.stack([u, np.cross(n, u)], 1), corners.reshape(-1, 3), card.near.reshape(-1, 3)
    depth, flat = (middle - points) @ n, points @ across
    inside = ((flat > (own @ across).min(0) + EDGE_M) & (flat < (own @ across).max(0) - EDGE_M)).all(1)
    between = depth[inside & (depth > 1e-4)]
    return min([least, *between]), usual


def whole_sheets(cards: list[tuple[Card, np.ndarray]]) -> list[Card]:
    """The cards, those joined that share a corner and face one way or of which one is a sliver: find_cards rounds heights, which now
    and then splits a sheet in two, and then the corners they share would move twice."""
    joined, at_corner = list(range(len(cards))), {}
    long = [np.ptp(corners.reshape(-1, 3), axis=0).max() for _, corners in cards]

    def top(k: int) -> int:
        while joined[k] != k:
            k = joined[k]
        return k

    for k, (card, corners) in enumerate(cards):
        for corner in {tuple(c) for c in corners.reshape(-1, 3).tolist()}:
            others = at_corner.setdefault((card.part, corner), [])
            for other in others:
                if cards[other][0].normal @ card.normal > 0.999 or min(long[k], long[other]) < SLIVER_M:
                    joined[top(k)] = top(other)
            others.append(k)
    groups: dict[int, list[Card]] = {}
    for k in np.argsort(-np.array(long), kind="stable"):  # the longest piece first: it gives the sheet its direction
        groups.setdefault(top(k), []).append(cards[k][0])
    return [g[0]._replace(triangles=np.concatenate([c.triangles for c in g])) for g in groups.values()]


def neighbours(model: np.ndarray, sheets: list[np.ndarray]) -> list[np.ndarray]:
    """For each sheet's triangles, the others within REACH_M of its box. Looked up by BLOCK_M blocks: a station has thousands of sheets."""
    low, high, found = model.min(1) - REACH_M, model.max(1) + REACH_M, []
    block: dict[tuple, np.ndarray] = {}
    for of in sheets:
        least, most = model[of].min((0, 1)), model[of].max((0, 1))
        key = tuple(np.floor(least / BLOCK_M).astype(int))
        if key not in block:
            start = np.array(key) * BLOCK_M
            block[key] = np.flatnonzero(((low <= start + 2 * BLOCK_M) & (high >= start)).all(1))
        some = block[key] if (most <= (np.array(key) + 2) * BLOCK_M).all() else np.arange(len(model))
        some = some[((low[some] <= most) & (high[some] >= least)).all(1)]
        found.append(some[~np.isin(some, of)])
    return found


def rest_for(path: Path, glb: Glb) -> float:
    """How far off its wall a sheet rests: further where the web copy rounds its points in coarser steps."""
    step = max(grids(glb.json, grid_most(path)))
    return REST_M if step <= FULL_M else GAP_M + 2 * step + 0.0003


def lay(path: Path, out: Path | None) -> dict[str, int]:
    """Lay the signs of `path` and write `out`. Without `out` only the first round is done, to count what does not lie flat."""
    glb = Glb(path)
    rest = rest_for(path, glb)
    parts, moves = glb.parts(), 0
    first = np.cumsum([0, *(len(p.triangles) for p in parts)])
    sheets = whole_sheets(find_cards(glb, parts, SIGNS))  # settled once: a sheet must not fall apart on the way
    close: list[np.ndarray] = []  # for each sheet, the triangles round it: the same ones in every round
    stirred = np.ones(first[-1], bool)  # the triangles that moved in the round before; at first any may matter
    for _ in range(ROUNDS):
        moved, seen, stirs = 0, set(), np.zeros(first[-1], bool)
        model = np.concatenate([to_car(glb.read(p.primitive["attributes"]["POSITION"]), p.place)[p.triangles] for p in parts]).astype(float)
        close = close or neighbours(model, [first[c.part] + c.triangles for c in sheets])
        for card, near in zip(sheets, close):
            of = first[card.part] + card.triangles
            if not stirred[near].any() and not stirred[of].any():
                continue
            corners, card = model[of], card._replace(near=model[near])
            room = room_behind(card, corners)
            if room is None or room[1] > MOST_M or room[0] - rest < LEAST_MOVE_M or closed_sides(card, corners, room[1]) >= SIDES:
                continue
            part = parts[card.part]
            index = part.primitive["attributes"]["POSITION"]
            corner = np.unique(part.triangles[card.triangles])
            if (index, corner[0]) in seen:  # the same mesh, drawn twice
                continue
            seen.update((index, c) for c in corner)
            position = glb.read(index)
            position[corner] -= (np.linalg.inv(part.place[:3, :3]) @ card.normal * (room[0] - rest)).astype("f4")
            glb.note_range(index, position)
            stirs[of] = True
            moved += 1
        moves, stirred = moves + moved, stirs
        if not moved or not out:
            break
    if out:
        glb.write(out)
    return {"moves": moves, "still moving in the last round": moved}


def test() -> None:
    def sheet(z: float, back: bool = False) -> np.ndarray:
        a, b, c, d = (0, 0, z), (.3, 0, z), (.3, .2, z), (0, .2, z)
        return np.array([[a, c, b], [a, d, c]] if back else [[a, b, c], [a, c, d]], float)

    def room(z: float, *behind: np.ndarray) -> tuple[float, float] | None:
        return room_behind(Card(0, np.arange(2), np.array([0, 0, 1.0]), np.concatenate(behind)), sheet(z))

    wall, rivet = sheet(0) * 3 - [.3, .2, 0], np.array([[[.05, .031, 0], [.053, .031, 0], [.051, .033, .003]]])
    assert np.allclose(room(.006, wall), .006, atol=2e-5)
    assert np.allclose(room(.006, wall, rivet), [.003, .006], atol=2e-5), "a rivet holds the sheet off"
    assert room(.03, sheet(0, back=True), wall - [0, 0, .02]) is None, "the back of a hanging sign is no wall"
    assert room(.03, wall - [0, 0, 1]) is None, "it hangs free"
    halves = [(Card(0, np.array([k]), np.array([0, 0, 1.0]), wall), sheet(.0045)[k:k + 1]) for k in (0, 1)]
    side = (Card(0, np.array([2]), np.array([1.0, 0, 0]), wall), sheet(.0045)[:1])
    assert [len(c.triangles) for c in whole_sheets([*halves, side])] == [2, 1], "a sheet split by rounding is one, a side is another"
    crumb = (Card(0, np.array([3]), np.array([0.6, 0, 0.8]), wall), sheet(.0045)[:1] * [0.05, 0.05, 1])
    joined = whole_sheets([crumb, *halves])
    assert len(joined) == 1 and joined[0].normal[2] == 1, "a sliver goes with the sheet it touches, whichever way it seems to face"
    corners = sheet(.0045).astype("f4")
    two = [Part({"attributes": {"POSITION": k}}, np.eye(4), np.arange(3).reshape(1, 3), "stn_posters") for k in (0, 1)]
    cards = find_cards(SimpleNamespace(read=lambda k: corners[k]), two, SIGNS)
    assert sorted(card.part for card, _ in cards) == [0, 1], "a sheet over two parts is a card in each: triangles are numbered per part"
    assert SIGNS.search("stn_posters") and not SIGNS.search("stn_board_formed.s02205")
    print("lay_station_signs: ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        test()
    elif sys.argv[1:2] == ["--check"]:
        found = {path: lay(Path(path), None)["moves"] for path in sys.argv[2:]}
        raise SystemExit("\n".join(f"{Path(p).stem}: {n} signs stand off their wall" for p, n in found.items() if n) or 0)
    elif len(sys.argv) == 3:
        print(Path(sys.argv[2]).name, lay(Path(sys.argv[1]), Path(sys.argv[2])))
    else:
        raise SystemExit(__doc__)
