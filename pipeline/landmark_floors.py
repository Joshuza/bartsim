"""How high the floors of each landmark are, so that at night its glass is lit floor by floor (sim/src/landmarkGlass.js).

  tools/lidar/.venv/bin/python pipeline/landmark_floors.py
Reads each landmark's model and writes "floors": [height of a floor, height over the foot where one starts], in metres, into
assets/landmarks/landmarks.d and landmarks.json. The feet of the windows of one building stand a whole number of floors apart: the height
where they agree best is the floor's. Run it again after a landmark's model has changed.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "blender"), str(ROOT / "pipeline")]
from near_model import Glb  # noqa: E402

INDEX = ROOT / "assets/landmarks/landmarks.json"
FLOOR_M = np.arange(2.7, 5.01, 0.01)
USUAL_M = 3.9  # where the windows' feet agree on no height
AGREE = 0.5  # 0 is no agreement at all, 1 is every window on a floor
SILL_M = 0.3  # a floor starts this far under the feet of its windows


def window_feet(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """The height of the foot of every upright triangle of glass, and its area."""
    glb = Glb(path)
    feet, areas = [np.zeros(0)], [np.zeros(0)]
    for node in glb.doc["nodes"]:
        for part in glb.doc["meshes"][node["mesh"]]["primitives"] if "mesh" in node else []:
            if glb.doc["materials"][part["material"]]["name"] != "lm_glass":
                continue
            points = glb.read(part["attributes"]["POSITION"]).astype(float) * node.get("scale", (1, 1, 1)) + node.get("translation", (0, 0, 0))
            corners = points[glb.read(part["indices"]).reshape(-1, 3).astype(int)]
            across = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
            area = np.linalg.norm(across, axis=1) / 2
            upright = np.abs(across[:, 1]) < area
            feet.append(corners[upright, :, 1].min(1))
            areas.append(area[upright])
    return np.concatenate(feet), np.concatenate(areas)


def floors(feet: np.ndarray, area: np.ndarray) -> list[float] | None:
    if not len(feet):
        return None
    turns = (area[None] * np.exp(2j * np.pi * feet[None] / FLOOR_M[:, None])).sum(1) / area.sum()
    best = int(np.argmax(np.abs(turns)))
    if abs(turns[best]) < AGREE or np.ptp(feet) < USUAL_M:
        return [USUAL_M, round(float(feet.min()) - SILL_M, 2)]
    height = float(FLOOR_M[best])
    return [round(height, 2), round(float(np.angle(turns[best]) / (2 * np.pi) * height) - SILL_M, 2)]


def main() -> None:
    listed = json.loads(INDEX.read_text())
    for landmark in listed["landmarks"]:
        found = floors(*window_feet(ROOT / "assets" / (landmark["near"] or landmark["far"])))
        landmark.pop("floors", None)
        if found:
            landmark["floors"] = found
            print(landmark["id"], *found)
        (INDEX.parent / "landmarks.d" / f"{landmark['id']}.json").write_text(json.dumps(landmark, indent=1) + "\n")
    INDEX.write_text(json.dumps(listed, indent=1) + "\n")


if __name__ == "__main__":
    main()
