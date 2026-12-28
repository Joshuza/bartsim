"""Trees kept out of the buildings beside them. The lidar's crowns are circles and a crown's model is a little wider still, so
one beside a house grew through its wall. A real tree is thinned back there: the crown is made only as wide as the wall leaves room for,
and one whose trunk stands in a building, or closer than TRUNK_M to it, is set out from the wall first. Branches over a lower roof stay.
Used by build_open_air.py. Plain numpy:  python3 blender/crowns_by_walls.py   runs the check
"""
from __future__ import annotations

import functools
import json
import struct
from pathlib import Path

import numpy as np

from house_places import inside

ROOT = Path(__file__).resolve().parent.parent
TRUNK_M = 0.5     # a trunk stands at least this far from a wall
TOUCH_M = 0.25    # leaves may brush a wall
LEAVES_UP = 0.25  # a crown starts about 0.3 of the drawn tree's height up, its buried root counted: a building lower than that is under it
MOST_MOVE_M = 6.0  # a trunk deeper inside a building than this is no tree beside it
WIDEST = 0.8      # no model of a tree is wider to a side than this share of its height
THIN = 0.4        # a crown left with less than this share of its width would be a pole: such a tree is made smaller all round
SLIM = 0.35       # and so is one with room for less than this share of its height: narrower than any model of a tree


def nearest(ring: np.ndarray, at: np.ndarray) -> tuple[float, np.ndarray]:
    """How far an outline is from a point, and its nearest spot."""
    a, d = ring, np.roll(ring, -1, axis=0) - ring
    t = np.clip(((at - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-9), 0, 1)
    spots = a + d * t[:, None]
    off = np.hypot(*(spots - at).T)
    k = int(off.argmin())
    return float(off[k]), spots[k]


class Walls:
    """The outlines of a tile's buildings with the height each stands to."""

    def __init__(self, rows: list[tuple[np.ndarray, float]]) -> None:
        self.rings = [np.asarray(r, float) for r, _ in rows]
        self.tops = np.array([t for _, t in rows], float)
        self.low = np.array([r.min(0) for r in self.rings]).reshape(-1, 2)
        self.high = np.array([r.max(0) for r in self.rings]).reshape(-1, 2)

    def round(self, at: np.ndarray, reach: float, over: float) -> list[np.ndarray]:
        near = ((self.low < at + reach) & (self.high > at - reach)).all(1) & (self.tops > over) if len(self.tops) else []
        return [self.rings[i] for i in np.flatnonzero(near)]

    def room(self, at: np.ndarray, reach: float, over: float) -> tuple[float, np.ndarray | None]:
        """How far the nearest wall that stands higher than `over` is (less than nothing inside a building), and its nearest spot."""
        best, spot = np.inf, None
        for ring in self.round(at, reach, over):
            off, here = nearest(ring, at)
            off = -off if inside(at[None], ring)[0] else off
            if off < best:
                best, spot = off, here
        return best, spot


def thinned(t: dict, walls: Walls) -> dict | None:
    """The tree as it stands beside the walls, or None where there is no room for one. Its "room" is how wide it may be drawn."""
    over = t["ground"] + LEAVES_UP * t["height"]
    at, radius = np.array([t["x"], t["y"]], float), t["radius"]
    reach = max(radius, WIDEST * t["height"]) + 1.0
    room, spot = walls.room(at, reach, over)
    if room < TRUNK_M:
        if room < -MOST_MOVE_M:
            return None
        out = (spot - at if room < 0 else at - spot)
        size = float(np.hypot(*out))
        if size < 1e-6:
            return None
        at = spot + out / size * max(TRUNK_M, min(0.5 * radius, 1.5))
        room, _ = walls.room(at, reach, over)
        if room < TRUNK_M:
            return None
        t = {**t, "x": float(at[0]), "y": float(at[1]), "moved": True}
    room, tall, height = room + TOUCH_M, t["height"], t["height"]
    while True:
        height = min(height, tall * min(1.0, room / radius / THIN) ** 0.5, 2 * room / SLIM)
        low = walls.room(at, reach, t["ground"] + LEAVES_UP * height)[0] + TOUCH_M  # a lower tree has lower roofs beside it
        if low >= room:
            return {**t, "height": height, "radius": min(radius, room), "room": room}
        if low < TRUNK_M + TOUCH_M:
            return None
        room = low


@functools.cache
def building_walls() -> list[tuple[np.ndarray, float]]:
    """Every building of every open-air tile. A tile's own are not enough: a tree at its edge stands beside the next one's houses."""
    plans = [json.loads(p.read_text()) for p in sorted((ROOT / "data" / "open_air").glob("*/plan_s*.json"))]
    return [(np.array(row["outline"], float), row["eave"]) for plan in plans for row in plan["buildings"] if len(row.get("outline", ())) > 2]


@functools.cache
def landmark_walls() -> list[tuple[np.ndarray, float]]:
    """The landmarks' outlines and their models' tops, which the tiles leave out of their own buildings."""
    out = []
    for mark in json.loads((ROOT / "assets" / "landmarks" / "landmarks.json").read_text())["landmarks"]:
        raw = (ROOT / "assets" / mark["near"]).read_bytes()
        gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
        top = max(gltf["accessors"][p["attributes"]["POSITION"]]["max"][1] for m in gltf["meshes"] for p in m["primitives"])
        out += [(np.array(ring, float), mark["at"][2] + top) for ring in mark.get("hide", []) if len(ring) > 2]
    return out


def check() -> None:
    walls = Walls([(np.array([(0, 0), (10, 0), (10, 10), (0, 10)]), 12.0)])
    tree = {"x": 13.0, "y": 5.0, "ground": 0.0, "height": 8.0, "radius": 2.0}
    clear = thinned(tree, walls)
    assert {**clear, "room": 0} == {**tree, "room": 0} and abs(clear["room"] - 3.25) < 1e-9, "clear of the wall, and no model of it may be wider than that"
    beside = thinned({**tree, "radius": 5.0}, walls)
    assert beside["x"] == 13.0 and abs(beside["radius"] - 3.25) < 1e-9 and beside["height"] == 8.0, beside
    assert thinned({**tree, "x": 11.0, "radius": 5.0}, walls)["height"] < 8.0, "a crown with next to no room is a smaller tree"
    slim = thinned({**tree, "x": 11.0, "height": 15.0, "radius": 3.0}, walls)
    assert abs(2 * slim["radius"] / slim["height"] - SLIM) < 1e-9, "what the wall would leave as a column is a smaller tree"
    shed = Walls([(np.array([(0, 0), (10, 0), (10, 10), (0, 10)]), 12.0), (np.array([(11.8, 0), (12, 0), (12, 10), (11.8, 10)]), 3.0)])
    assert abs(thinned({**tree, "height": 13.0, "radius": 9.0, "x": 11.0}, shed)["room"] - 1.05) < 1e-9, "a tree made smaller keeps clear of the low roof it stood over"
    out = thinned({**tree, "x": 9.0}, walls)
    assert out["x"] >= 10.5 and out["y"] == 5.0, "a trunk inside is set out from the nearest wall"
    assert thinned({**tree, "x": 9.0, "height": 60.0}, walls)["x"] == 9.0, "a tall crown over the roof stays"
    big = Walls([(np.array([(0, 0), (40, 0), (40, 40), (0, 40)]), 12.0)])
    assert thinned({**tree, "x": 20.0, "y": 20.0}, big) is None, "in the middle of a building there is no tree"
    lane = Walls([(np.array([(0, 0), (10, 0), (10, 10), (0, 10)]), 12.0), (np.array([(10.8, 0), (20, 0), (20, 10), (10.8, 10)]), 12.0)])
    assert thinned({**tree, "x": 9.9}, lane) is None, "nor in a gap narrower than its trunk needs"
    print("crowns_by_walls checks pass")


if __name__ == "__main__":
    check()
