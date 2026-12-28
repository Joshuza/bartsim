"""Lay the rails of track CX on its bed across the island platform at 12th and 19th Street, upper level.

The two station models hold that track's concrete bed and nothing on it. BART's Cab Cam (blender/build_station_red_oakland.py,
[CABCAM]) shows a track there like ours, and the stations are built as the mirror of our side about the island's middle. So the
running rails, fastenings, contact rail and cover are laid as on our own track, turned round the same middle. They go into the
model of our track beside them, which draws them with the same materials and light.

Run:  tools/lidar/.venv/bin/python pipeline/lay_oakland_third_track.py OUT.glb [MODEL.glb]     a changed copy of the live model
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

import lay_contact_rail as rail
import red_line_stations as stations
from clear_shared_faces import Model

MODEL = rail.SF / "track_red_s22000.glb"
STATIONS = ("12th Street / Oakland City Center", "19th Street Oakland")
BOX_M = 20.0  # a station's bed runs this far past its platform (blender/build_station_red_oakland.py)
SHORT_M = 0.15  # the rails stop this far before the dark plates at the bed's ends


def corners(model: Model, node: dict, part: dict) -> np.ndarray:
    return (model.values(part["attributes"]["POSITION"]) + np.array(node["translation"], float))[:, [0, 2, 1]] * (1, -1, 1)


def laid(line: rail.Line, a: float, b: float, middle: float, fastenings: np.ndarray, normals: np.ndarray) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """The track's parts from a to b in metres (along ours, left of ours, over the rails) as triangles, with normals."""
    shapes = rail.Shapes()
    in_tunnel = lambda s: False  # noqa: E731
    rail.closure_rails.LOWER_M = 0.0  # no other rail lies beside these
    for side in (-1, 1):
        rail.switch_rail(shapes, line, a, b, side, in_tunnel)
    rail.contact_rail(shapes, line, a, b, 1, (False, False), in_tunnel)  # ours is on the right, away from the platform
    del shapes.points["fastener"], shapes.normals["fastener"]  # copied below with the rest
    out = {part: (np.vstack(points) + (0, middle, 0), np.vstack(shapes.normals[part])) for part, points in shapes.points.items()}
    inside = ((fastenings[..., 0] > a) & (fastenings[..., 0] < b)).all(1)
    turn = np.array([1, -1, 1])  # a mirror also turns the faces round
    out["fastener"] = ((fastenings[inside] * turn + (0, middle, 0))[:, ::-1].reshape(-1, 3), (normals[inside] * turn)[:, ::-1].reshape(-1, 3))
    return out


def along(line: rail.Line, s: np.ndarray, normals: np.ndarray, back: bool = False) -> np.ndarray:
    """Normals from (along, left, up) to (east, north, up), or back."""
    x, y = (np.interp(s, line.s, line.way[:, k]) for k in (0, 1))
    size = np.hypot(x, y)
    x, y = x / size, y / size * (-1 if back else 1)
    return np.column_stack([x * normals[:, 0] - y * normals[:, 1], y * normals[:, 0] + x * normals[:, 1], normals[:, 2]])


def append(model: Model, part: dict, points: np.ndarray, normals: np.ndarray) -> None:
    rows, which = np.unique(np.hstack([points, normals]).astype("<f4"), axis=0, return_inverse=True)
    new = {"POSITION": rows[:, :3], "NORMAL": rows[:, 3:], "TEXCOORD_0": np.zeros((len(rows), 2))}
    order, count = model.values(part["indices"]).astype(int), 0
    for name, i in list(part["attributes"].items()):
        old = model.values(i)
        count = len(old)
        part["attributes"][name] = model.replace(i, np.vstack([old, new[name]]))
    part["indices"] = model.replace(part["indices"], np.r_[order.ravel(), which.ravel() + count].reshape(-1, 1))


def main() -> None:
    out, source = Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else MODEL
    ours = json.loads((rail.SF / "centerline_red.json").read_text())
    line, model = rail.Line(np.array(ours["points"], float)), Model(source)
    ends = {st["name"]: (st["s_platform_start"] - BOX_M + SHORT_M, st["s_platform_end"] + BOX_M - SHORT_M) for st in ours["stations"] if st["name"] in STATIONS}
    names = [m["name"] for m in model.doc["materials"]]
    for node in [n for n in model.doc["nodes"] if "mesh" in n]:
        parts = {names[p["material"]]: p for p in model.doc["meshes"][node["mesh"]]["primitives"]}
        held = parts["fastener"]
        at = line.measure(corners(model, node, held))
        assert at[:, 1].max() < 3, "the third track is there already"
        faces = model.values(held["indices"]).reshape(-1, 3).astype(int)
        normals = along(line, at[:, 0], model.values(held["attributes"]["NORMAL"])[:, [0, 2, 1]] * (1, -1, 1), back=True)
        for name, (a, b) in ends.items():
            a, b = max(a, node["extras"]["s0"]), min(b, node["extras"]["s1"])
            if a >= b:
                continue
            left = stations.STATIONS[name]["tracks"][0]
            for part, (points, turned) in laid(line, a, b, left, at[faces], normals[faces]).items():
                world = line.place(points[:, 0], points[:, 1], points[:, 2])[:, [0, 2, 1]] * (1, 1, -1) - node["translation"]
                append(model, parts[part], world, along(line, points[:, 0], turned)[:, [0, 2, 1]] * (1, 1, -1))
                print(f"{name}: {part} {len(points) // 3} triangles, s {a:.1f} to {b:.1f}, {points[:, 1].min() - left:.2f} to {points[:, 1].max() - left:.2f} m left of its middle")
    model.path = out
    model.write()


if __name__ == "__main__":
    main()
