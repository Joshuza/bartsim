"""Where each station pigeon may walk: a strip of level floor along the wall, pier or bench it was put by.

pipeline/place_dressing.py puts the pigeons; sim/src/pigeons.js walks them up and down this strip, pecking and looking round, and
has them flutter along it when a train or a person comes near. From its place the strip runs both ways along the wall, as far as
  - the floor under the bird is level and at the same height (as place_dressing's footing asks),
  - nothing of the station's model is within a bird's length (0.21 m) of it, from the toes to the top of its head,
  - it stays as far from the track, the doors, the stairs and the cameras as anything that stands (place_dressing's may_stand),
  - and it keeps a bird's length from every other thing that stands on the floor,
up to WALK_M each way.

Writes assets/sf/pigeons.json: stations {key: [[thing, tx, tz, back, ahead], ...]}, where thing is the pigeon's number in that
key's things in dressing.json, (tx, tz) the way along the wall, and back and ahead how far it may walk against and along it.
Run from the repo root after pipeline/place_dressing.py:
  nice -n 15 python3 pipeline/pigeon_walks.py [part of a station name]
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from place_dressing import OUT as PLACES, UP, Dresser, kind_boxes  # noqa: E402

OUT = ROOT / "assets" / "sf" / "pigeons.json"
WALK_M = 0.6  # each way: a few steps, as a pigeon pecking its way along a wall
STEP_M = 0.05
BIRD_M = 0.21  # from its feet to the tip of its bill or its tail (blender/build_pigeon.py)
HEIGHTS_M = (0.03, 0.12, 0.25)  # its toes, its belly, the top of its head
LEVEL_M = 0.02
AROUND = [np.array([math.cos(a), 0.0, math.sin(a)]) for a in np.linspace(0, math.tau, 16, endpoint=False)]


def reach_of(boxes: dict, kind: str, size: float) -> float:
    low, high = boxes[kind]
    return float(math.hypot(max(-low[0], high[0]), max(-low[2], high[2]))) * size


class Walks:
    def __init__(self, key: str, boxes: dict, clear: dict, station: dict, kinds: list[str]) -> None:
        self.dresser = Dresser(key, boxes, clear)
        self.hall = self.dresser.hall
        at = np.array(station["at"])
        self.things = [(at + t[1:4], reach_of(boxes, kinds[t[0]], t[8])) for t in station["things"] if not kinds[t[0]].startswith("mark_")]
        self.birds = [(k, at + t[1:4], np.array(t[4:8])) for k, t in enumerate(station["things"]) if kinds[t[0]].startswith("pigeon")]

    def clear_round(self, point: np.ndarray) -> bool:
        """Nothing of the station within a bird's length all round, at its toes, belly and head."""
        for h in HEIGHTS_M:
            start = (point + UP * h)[None]
            for way in AROUND:
                if np.isfinite(self.hall.cast(start, way, BIRD_M)[0][0]):
                    return False
        return True

    def floor_under(self, point: np.ndarray) -> float | None:
        far, which = self.hall.cast((point + UP * 0.4)[None], -UP, 0.6)
        if which[0] < 0 or self.hall.normal[which[0]][1] ** 2 < 0.99:
            return None
        return float(point[1] + 0.4 - far[0])

    def may_be(self, point: np.ndarray, home: np.ndarray) -> bool:
        floor = self.floor_under(point)
        if floor is None or abs(floor - home[1]) > LEVEL_M:
            return False
        s, l, _ = self.hall.track(point)
        if not self.dresser.may_stand(self.dresser.to_line(s), l, BIRD_M):
            return False
        for at, reach in self.things:
            itself = np.linalg.norm((at - home)[[0, 2]]) < 1e-3
            if not itself and abs(at[1] - home[1]) < 0.3 and np.linalg.norm((at - point)[[0, 2]]) < reach + BIRD_M:
                return False
        return self.clear_round(point)

    def along_wall(self, home: np.ndarray, turn: np.ndarray) -> np.ndarray:
        """The way along the nearest wall; a bird with no wall in reach walks the way it looks."""
        start = (home + UP * 0.12)[None]
        far, way = min(((self.hall.cast(start, way, 1.0)[0][0], way) for way in AROUND), key=lambda hit: hit[0])
        if not np.isfinite(far):
            x, y, z, w = turn
            way = np.array([2 * (x * z + w * y), 0.0, 1 - 2 * (x * x + y * y)])  # the bird's own +z
        along = np.cross(UP, way)
        return along / np.linalg.norm(along)

    def walk(self, home: np.ndarray, turn: np.ndarray) -> tuple[np.ndarray, float, float]:
        along = self.along_wall(home, turn)
        if not self.clear_round(home):  # no room to turn round where it was put: it stays as it is
            return along, 0.0, 0.0
        ends = []
        for sign in (-1, 1):
            far = 0.0
            while far + STEP_M <= WALK_M + 1e-9 and self.may_be(home + along * sign * (far + STEP_M), home):
                far += STEP_M
            ends.append(round(far, 2))
        return along, ends[0], ends[1]

    def all(self) -> list[list]:
        found = []
        for k, home, turn in self.birds:
            along, back, ahead = self.walk(home, turn)
            found.append([k, round(float(along[0]), 4), round(float(along[2]), 4), back, ahead])
        return found


def walked(args: tuple) -> tuple[str, list]:
    found = Walks(*args).all()
    print(f"{args[0]:48s} {len(found)} pigeons, walks {[round(b + a, 2) for *_, b, a in found]} m", flush=True)
    return args[0], found


def main() -> None:
    wanted = sys.argv[1] if len(sys.argv) > 1 else ""
    places = json.loads(PLACES.read_text())
    boxes = kind_boxes()
    clear = json.loads(subprocess.run(["node", "scripts/platform-keep-clear.mjs"], cwd=ROOT / "sim", check=True, capture_output=True, text=True).stdout)
    old = json.loads(OUT.read_text())["stations"] if OUT.exists() else {}
    keys = [key for key, station in places["stations"].items() if wanted in key and any(places["kinds"][t[0]].startswith("pigeon") for t in station["things"])]
    with ProcessPoolExecutor(3) as pool:
        found = dict(pool.map(walked, [(key, boxes, clear, places["stations"][key], places["kinds"]) for key in keys]))
    stations = {key: found[key] if key in found else old[key] for key in places["stations"] if key in found or key in old}
    rows = [f" {json.dumps(key)}: {json.dumps(walks, separators=(',', ':'))}" for key, walks in stations.items()]
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else OUT
    out.write_text('{"what": "Where the station pigeons walk; see pipeline/pigeon_walks.py", "stations": {\n' + ",\n".join(rows) + "\n}}\n")
    print("wrote", out)


if __name__ == "__main__":
    main()
