"""the "Middle Door" floor signs on the lower platforms at 12th and 19th Street Oakland, on the finished station model.

BART's Cab Cam (Orange Line, southbound) shows a dark sign beside the yellow strip at each middle door of both lower platforms.
The builder had put them on the upper platforms only. Each sign here is a copy of one from the upper platform, set where a
stopped train's middle doors open on the lower one, with the baked light of the floor under it. The builder makes them itself
since (blender/build_station_red_oakland.py lower_level), so this is for a model built before that.

    tools/lidar/.venv/bin/python pipeline/lower_door_signs.py IN.glb OUT.glb        run twice, it changes nothing
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

from door_bars import DOOR
from lay_signs import Glb

DONE = "lower_door_signs"
LOWER_M = 3.0  # the lower platform is about 5.5 m under the upper one
IN_CAR = (9.9, 10.5)  # metres between a car's first and third doors; between two cars it is more
LONG, DEEP, HIGH = 1.3, 1.1, 0.02  # room for the sign: along the platform, across it, over the floor


def corners(glb: Glb, node: dict):
    """(primitive, points, triangles, material) for each part of a node, in the station's own frame: x along, y up."""
    for part in glb.json["meshes"][node["mesh"]]["primitives"]:
        yield (part, glb.read(part["attributes"]["POSITION"]).astype(float), glb.read(part["indices"]).reshape(-1, 3),
               glb.json["materials"][part["material"]]["name"])


def middle_doors(tiles: np.ndarray) -> list[np.ndarray]:
    """Where a car's middle door opens, halfway between the tiles (x, y, z of their middles) of its first and third doors."""
    tiles = tiles[np.argsort(tiles[:, 0])]
    return [(a + b) / 2 for a, b in zip(tiles, tiles[1:]) if IN_CAR[0] < b[0] - a[0] < IN_CAR[1]]


def tile_rows(points: list[np.ndarray]) -> list[np.ndarray]:
    """Door tiles by their triangles, as middles, one row for each platform edge."""
    tris = np.concatenate(points)
    rows = []
    boxes = []
    for low, high in sorted(((t.min(0), t.max(0)) for t in tris), key=lambda b: b[0][0]):  # triangles that touch are one tile
        for box in boxes:
            if (low <= box[1] + 0.02).all() and (high >= box[0] - 0.02).all():
                box[0], box[1] = np.minimum(low, box[0]), np.maximum(high, box[1])
                break
        else:
            boxes.append([low, high])
    for middle in sorted(((a + b) / 2 for a, b in boxes if b[0] - a[0] > 0.9), key=lambda m: m[0]):
        row = next((r for r in rows if abs(r[-1][1] - middle[1]) < 1 and abs(r[-1][2] - middle[2]) < 1), None)
        if row is None:
            rows.append([middle])
        else:
            row.append(middle)
    return [np.array(r) for r in rows]


class Floors:
    """The floors' level triangles, to find the one under a spot and its place in the baked light."""

    def __init__(self, glb: Glb):
        self.rows = []
        for number, node in enumerate(glb.json["nodes"]):
            if "mesh" not in node:
                continue
            for part, points, triangles, material in corners(glb, node):
                if "floor" not in material or "TEXCOORD_1" not in part["attributes"]:
                    continue
                light = glb.read(part["attributes"]["TEXCOORD_1"]).astype(float)
                for t in triangles:
                    if np.ptp(points[t][:, 1]) < 0.3 and abs(np.linalg.det((points[t][1:] - points[t][0])[:, [0, 2]])) > 1e-4:
                        self.rows.append((number, points[t], light[t]))

    def under(self, x: float, y: float, z: float):
        """(node, a function giving height and light at any spot, by that triangle's slope), or None off the floor."""
        for number, tri, light in self.rows:
            m = np.column_stack((tri[:, [0, 2]], np.ones(3)))
            weights = np.linalg.solve(m.T, (x, z, 1))
            if (weights > -1e-6).all() and abs(weights @ tri[:, 1] - y) < 0.3:
                fit = np.linalg.solve(m, np.column_stack((tri[:, 1], light)))
                return number, lambda xz: np.column_stack((xz, np.ones(len(xz)))) @ fit
        return None


def take_sign(glb: Glb, floors: Floors, door: np.ndarray, side: int) -> list[tuple]:
    """The triangles of an upper sign: (material, attributes by name) with places relative to the door, x along, y over the floor."""
    lo = np.array([door[0] - LONG / 2, door[1] - 0.05, min(door[2] + side * 0.25, door[2] + side * (0.31 + DEEP))])
    hi = np.array([door[0] + LONG / 2, door[1] + 0.05, max(door[2] + side * 0.25, door[2] + side * (0.31 + DEEP))])
    _, floor = floors.under(door[0], door[1], door[2] + side * 0.8)
    found = []
    for node in glb.json["nodes"]:
        if "mesh" not in node:
            continue
        for part, points, triangles, material in corners(glb, node):
            if "plain" not in material:
                continue
            here = ((points[triangles] >= lo) & (points[triangles] <= hi)).all((1, 2))
            if not here.any():
                continue
            used = triangles[here].ravel()
            data = {k: np.array(glb.read(a))[used] for k, a in part["attributes"].items()}
            over = points[used] - (door[0], 0, door[2])
            over[:, 1] = points[used][:, 1] - floor(points[used][:, [0, 2]])[:, 0]
            if over[:, 1].max() < HIGH:
                found.append((material.split(".")[0], data, over))
    return found


def add(glb: Glb, node: dict, material: str, data: dict, spots: np.ndarray, turned: bool, light: np.ndarray) -> None:
    """Put a copied piece into a node's part of the same material."""
    part = next(p for p, _, _, name in corners(glb, node) if name.split(".")[0] == material)
    at = part["attributes"]
    old_count = glb.json["accessors"][at["POSITION"]]["count"]
    for key, index in list(at.items()):
        old = np.array(glb.read(index))
        new = {"POSITION": spots, "TEXCOORD_1": light}.get(key, data[key])
        if key == "NORMAL" and turned:
            new = new * np.array([-1, 1, -1], new.dtype)
        at[key] = glb.add(index, np.concatenate((old, new.astype(old.dtype))), 34962)
    old = np.array(glb.read(part["indices"])).ravel()
    kind = np.uint32 if old_count + len(spots) > 65535 else old.dtype
    part["indices"] = glb.add(part["indices"], np.concatenate((old, old_count + np.arange(len(spots)))).astype(kind)[:, None], 34963)


def main() -> None:
    source, out = Path(sys.argv[1]), Path(sys.argv[2])
    glb = Glb(source)
    if glb.json.get("extras", {}).get(DONE):
        sys.exit("already done")
    tiles = [points[triangles] for node in glb.json["nodes"] if "mesh" in node
             for _, points, triangles, name in corners(glb, node) if DOOR.match(name)]
    rows = sorted(tile_rows(tiles), key=lambda r: r[:, 1].mean())
    lower, upper = rows[0], rows[-1]
    assert len(lower) >= 18 and upper[:, 1].mean() - lower[:, 1].mean() > LOWER_M, [len(r) for r in rows]
    floors = Floors(glb)

    def inward(door: np.ndarray) -> int:
        """Which way along z the platform lies from its edge."""
        sides = [k for k in (1, -1) if floors.under(door[0], door[1], door[2] + k * 0.8)]
        assert len(sides) == 1, (door, sides)
        return sides[0]

    doors = middle_doors(upper)
    model = max((take_sign(glb, floors, d, inward(d)) for d in doors[1:-1]), key=lambda s: sum(len(v) for _, _, v in s))
    side = inward(doors[1])
    assert len(model) == 2 and all(np.ptp(v[:, 2]) > 0.9 for _, _, v in model), "no whole sign, board and words, on the upper platform"
    count = 0
    for door in middle_doors(lower):
        way = inward(door)
        turned = way != side
        number, floor = floors.under(door[0], door[1], door[2] + way * 0.8)
        for material, data, over in model:
            spots = over * (-1 if turned else 1, 1, -1 if turned else 1) + (door[0], 0, door[2])
            under = floor(spots[:, [0, 2]])
            spots[:, 1] += under[:, 0]
            add(glb, glb.json["nodes"][number], material, data, spots, turned, under[:, 1:])
        count += 1
    glb.json["extras"] = {**glb.json.get("extras", {}), DONE: count}
    glb.write(out)
    print(f"{out.name}: {count} signs on the lower platform, each of {sum(len(v) for _, _, v in model) // 3} triangles in {len(model)} materials")


if __name__ == "__main__":
    main()
