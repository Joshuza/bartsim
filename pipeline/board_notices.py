"""Hangs a printed sheet on every board that is plain white in the station models: MacArthur's cream blocks and hall maps,
the maps and end rooms of South San Francisco, San Bruno's end rooms, and the two wide boards in North Berkeley's stairwell. They are things of assets/sf/dressing.json like the rest
(pipeline/place_dressing.py), so they add no draw call. board_places.json says where the boards are.

Run from the repo root after pipeline/place_dressing.py, which lays a station again without them; running it twice changes nothing:
  tools/lidar/.venv/bin/python pipeline/board_notices.py [FILE of the things, when not the live one]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from place_dressing import OUT, UP, WITH_VERSIONS, kind_boxes, quaternion

BOARDS = Path(__file__).with_name("board_places.json")
BANNER = 3  # a board this many times as wide as high takes the wide advert
LARGE_M = 0.9  # a board this wide takes a framed poster, a smaller one a notice
SAME_M = 0.02


def sheet(number: int, row: list, boxes: dict) -> tuple[str, np.ndarray, list]:
    """The kind for one board, where it hangs, and its turn, size and height, which cover the board to its edges."""
    _, x, y, z, *out, wide, high = row
    family = "case" if wide > LARGE_M else "notice"
    kind = "advert_wide" if wide > BANNER * high else f"{family}_{number % WITH_VERSIONS[family]}"
    out = np.array(out) / np.linalg.norm(out)
    low, top = boxes[kind]
    size = wide / float(top[0] - low[0])
    tall = high / (float(top[1] - low[1]) * size)
    return kind, np.array([x, y, z]), [*quaternion(np.cross(UP, out), UP, out), round(size, 3), round(tall, 3)]


def hang(told: dict, places: dict, boxes: dict) -> int:
    """Adds the sheets that are not there yet, at the end of each list: pigeons.json counts the things by their order."""
    added = 0
    for key, rows in places["stations"].items():
        station = told["stations"][key]
        at = np.array(station["at"])
        there = np.array([thing[1:4] for thing in station["things"]])
        for number, row in enumerate(rows):
            kind, point, rest = sheet(number, row, boxes)
            where = np.round(point - at, 4)
            if np.linalg.norm(there - where, axis=1).min() < SAME_M:
                continue
            if kind not in told["kinds"]:
                told["kinds"].append(kind)
            station["things"].append([told["kinds"].index(kind), *where.tolist(), *rest])
            added += 1
    return added


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT
    told = json.loads(path.read_text())
    added = hang(told, json.loads(BOARDS.read_text()), kind_boxes())
    rows = [f" {json.dumps(key)}: {json.dumps(station, separators=(',', ':'))}" for key, station in told["stations"].items()]
    path.write_text(f'{{"what": {json.dumps(told["what"])}, "kinds": {json.dumps(told["kinds"])}, "stations": {{\n' + ",\n".join(rows) + "\n}}\n")
    print(added, "sheets hung")


if __name__ == "__main__":
    main()
