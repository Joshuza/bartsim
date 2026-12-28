"""Ashby's upright wall tile as the photos show it, on the finished station model, without a bake.

In "Southbound train at Ashby station, March 2018" and the walk-through c3cFy6JTY1A the sides and the tall end of each climb are
upright tan tile in unbroken columns, each half a tile over. The model had the floor's picture on them, 2.4 times too small and
lying down, in rust brown, and the tall ends were plain steel. pipeline/after_bake.sh runs this after every bake of Ashby.

    tools/lidar/.venv/bin/python pipeline/ashby_wall_tiles.py IN.glb OUT.glb      twice changes nothing"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from door_bars import world
from lay_signs import Glb

ROOT = Path(__file__).resolve().parent.parent
PICTURE, PICTURE_M = ROOT / "data/stations/ashby/tex_proc/wall_tiles.jpg", 2.0  # blender/proc_ashby.py: metres it covers, tiles upright
COLOUR = [1.0, 0.94, 0.86, 1.0]  # [PHOTO] March 2018: the floor's tan, a little greyer
STEEL = dict(baseColorFactor=[0.42, 0.42, 0.42, 1.0], metallicFactor=0.5, roughnessFactor=0.32)  # [PHOTO] the same: a smooth grey band along the slope
PLAT = 27.05
FROM = 28000.0  # texture places count from here, whole pictures away, to stay small; never wrapped by the corner, which would tear a triangle
ENDS = ((27987.759, 1, "s27974_s27996"), (28022.843, -1, "s27996_s28025"))  # s of each climb's tall end, the way it faces, its stretch
SPAN, TOP = (-8.07, -3.75), 30.70  # across the island; the steel over this height is the parapet's
SEAMS = ((-6.76, -6.71), (-5.11, -5.06))  # open joints between the escalators' boxes and the stair's
DONE = "wall_tiles_upright"
LINE = ROOT / "assets/sf/centerline_red.json"


def straight():
    """Start of the station's straight track (s, x, y) and its direction: the platform leaves it by under a millimetre."""
    line = np.array(json.loads(LINE.read_text())["points"], float)
    line = line[(line[:, 0] > 27985) & (line[:, 0] < 28030)]
    way = line[-1, 1:3] - line[0, 1:3]
    return line[0], way / np.hypot(*way)


def places(points, line):
    """Points as (s along the track, u across it, height)."""
    start, way = line
    flat = np.stack([points[..., 0] - start[1], -points[..., 2] - start[2]], -1)
    return np.stack([start[0] + flat @ way, flat[..., 0] * way[1] - flat[..., 1] * way[0], points[..., 1]], -1)


def upright(place, facing):
    """Texture places that stand the tiles on end: the picture's height runs up the wall."""
    along = np.where(np.abs(facing[:, 0]) > 0.7, place[:, 1], place[:, 0] - FROM)
    level = np.abs(facing[:, 2]) > 0.7
    up = np.where(level, place[:, 1], place[:, 2] - PLAT)
    return (np.stack([np.where(level, place[:, 0] - FROM, along), up], 1) / PICTURE_M).astype("f4")


def end_faces(place, triangles, s, sign):
    """Which triangles are the outer face of a climb's tall end. (s, u, height) is left-handed, so a face's normal comes out reversed."""
    t = place[triangles]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    n /= np.linalg.norm(n, axis=1)[:, None] + 1e-12
    inside = (t[..., 1] > SPAN[0]).all(1) & (t[..., 1] < SPAN[1]).all(1) & (t[..., 2] < TOP).all(1)
    return inside & (n[:, 0] * sign < -0.9) & (np.abs(t[..., 0] - s) < 0.012).all(1)


def seam(place, light, span, s):
    """A strip over an open joint, 4 corners: places and light, the light of the box beside it."""
    edge = np.flatnonzero(np.abs(place[:, 1] - span[0]) < 0.004)
    low, high = edge[place[edge, 2].argmin()], edge[place[edge, 2].argmax()]
    rows = [(low, span[0]), (low, span[1]), (high, span[1]), (high, span[0])]
    return np.array([(s, u, place[i, 2]) for i, u in rows]), np.array([light[i] for i, _ in rows])


def unplace(place, line):
    start, way = line
    flat = np.outer(place[:, 0] - start[0], way) + np.outer(place[:, 1], [way[1], -way[0]]) + start[1:3]
    return np.stack([flat[:, 0], place[:, 2], -flat[:, 1]], 1)


def swap(glb, primitive, name, data, target=34962):
    primitive["attributes"][name] = glb.add(primitive["attributes"][name], np.ascontiguousarray(data), target)


def tile_ends(glb, line):
    """The tall ends' triangles go from the steel to the tile of the same stretch, which shares its baked light."""
    parts = {p.material: p for p in glb.parts()}
    for s, sign, stretch in ENDS:
        steel, tiles = parts[f"stn_as_parapet_steel.{stretch}"], parts[f"stn_as_wall_tiles.{stretch}"]
        assert np.allclose(steel.place, tiles.place), "the two pieces hang on different nodes"
        place = places(world(glb, steel), line)
        take = end_faces(place, steel.triangles, s, sign)
        area = np.linalg.norm(np.cross(*(np.diff(place[steel.triangles[take]], axis=1).transpose(1, 0, 2))), axis=1).sum() / 2
        assert 11 < area < 16, f"{area:.1f} m2 of end face at {s}: about 4.3 by 3.6 m less the joints"
        used, index = np.unique(steel.triangles[take], return_inverse=True)
        old = {k: glb.read(v)[used] for k, v in steel.primitive["attributes"].items()}
        count, faces = len(glb.read(tiles.primitive["attributes"]["POSITION"])), [index.reshape(-1, 3)]
        strips = [seam(place[used], old["TEXCOORD_1"], span, s) for span in SEAMS]
        inverse = np.linalg.inv(steel.place)
        for k, (corners, light) in enumerate(strips):
            at = unplace(corners, line) @ inverse[:3, :3].T + inverse[:3, 3]
            extra = {"POSITION": at, "NORMAL": np.repeat(old["NORMAL"][:1], 4, 0), "TEXCOORD_1": light,
                     "TEXCOORD_0": np.zeros((4, 2)), "COLOR_0": np.repeat(old["COLOR_0"][:1], 4, 0)}
            old = {n: np.concatenate([a, extra[n].astype(a.dtype)]) for n, a in old.items()}
            quad = np.array([[0, 1, 2], [0, 2, 3]]) if sign < 0 else np.array([[0, 2, 1], [0, 3, 2]])
            faces.append(quad + len(used) + 4 * k)
        for n, a in old.items():
            swap(glb, tiles.primitive, n, np.concatenate([glb.read(tiles.primitive["attributes"][n]), a.astype(glb.read(tiles.primitive["attributes"][n]).dtype)]))
        everything = np.concatenate([tiles.triangles, np.concatenate(faces) + count])
        tiles.primitive["indices"] = glb.add(tiles.primitive["indices"], everything.reshape(-1, 1).astype("u2"), 34963)
        steel.primitive["indices"] = glb.add(steel.primitive["indices"], steel.triangles[~take].reshape(-1, 1).astype("u2"), 34963)
        print(f"end at {s}: {area:.1f} m2, {take.sum()} triangles")


def paint(glb, picture):
    """The wall tile's own picture in place of the floor's, and the steel band's grey."""
    index = next(i for i, image in enumerate(glb.json["images"]) if image.get("name") == "wall_tiles")
    data = Path(picture).read_bytes()
    glb.json["bufferViews"].append({"buffer": 0, "byteOffset": len(glb.body), "byteLength": len(data)})
    glb.body = glb.body + data + b"\0" * (-len(data) % 4)
    glb.json["images"][index]["bufferView"] = len(glb.json["bufferViews"]) - 1
    texture = next(i for i, t in enumerate(glb.json["textures"]) if t["source"] == index)
    for material in glb.json["materials"]:
        if material["name"].startswith("stn_as_wall_tiles"):
            material["pbrMetallicRoughness"].update(baseColorFactor=COLOUR, baseColorTexture={"index": texture})
        elif material["name"].startswith("stn_as_parapet_steel"):
            material["pbrMetallicRoughness"].update(STEEL)


def main(source: str, target: str, picture: str = str(PICTURE)) -> None:
    glb = Glb(Path(source))
    marks = glb.json["asset"].setdefault("extras", {})
    if marks.get(DONE):
        print("already upright")
    else:
        line = straight()
        tile_ends(glb, line)
        for part in glb.parts():
            if not part.material.startswith("stn_as_wall_tiles"):
                continue
            flat = part.primitive["attributes"]
            place = places(world(glb, part), line)
            normal = glb.read(flat["NORMAL"]).astype(float) @ part.place[:3, :3].T
            facing = places(normal + [line[0][1], 0, -line[0][2]], line) - [line[0][0], 0, 0]
            swap(glb, part.primitive, "TEXCOORD_0", upright(place, facing))
        paint(glb, picture)
        marks[DONE] = True
    glb.write(Path(target))


if __name__ == "__main__":
    main(*sys.argv[1:4])
