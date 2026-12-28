"""Gives the screws of a finished station's wall name plates their real size, heads 9 mm across instead of 22, without a
build or a bake: each small disc shrinks round its own middle, in the plane of the plate. Later builds take SCREW in
blender/wall_names.py.

    tools/lidar/.venv/bin/python pipeline/small_screws.py IN.glb OUT.glb"""
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = ["data/stations/signs_1215"]
from gltf_patch import Patch

WAS, NOW = 0.011, 0.0045   # half of a head
ROUND = 0.0006             # a corner of a head lies this near its circle
CORNERS = 8                # of a head, sign_lettering.py screws
INK = 0.03                 # its paint; the letters on the gates have small round parts too, in red


def discs(points, tris):
    """The corners of each separate piece of the mesh, joined where corners share a triangle or a place."""
    same = np.unique(np.round(points, 5), axis=0, return_inverse=True)[1].ravel()
    owner = np.arange(same.max() + 1)
    links = same[tris]
    while True:
        low = owner[links].min(1)
        new = owner.copy()
        np.minimum.at(new, links.ravel(), np.repeat(low, 3))
        new = new[new]
        if (new == owner).all():
            break
        owner = new
    used = np.unique(tris)
    piece = owner[same[used]]
    order = np.argsort(piece, kind="stable")
    return np.split(used[order], np.flatnonzero(np.diff(piece[order])) + 1)


def shrink(patch):
    done = 0
    for mesh in patch.g["meshes"]:
        for prim in mesh["primitives"]:
            name = patch.g["materials"][prim["material"]]["name"]
            trim = name.startswith("stn_black_trim")   # dark all over; the plain pieces carry their paint in each corner
            if not trim and not (name.startswith("stn_plain") and "COLOR_0" in prim["attributes"]):
                continue
            paint = None if trim else patch.array(prim["attributes"]["COLOR_0"])
            points = patch.array(prim["attributes"]["POSITION"]).astype(float)
            out, before = points.copy(), done
            for corners in discs(points, patch.array(prim["indices"]).reshape(-1, 3).astype(int)):
                here = points[corners]
                spread = np.unique(np.round(here, 5), axis=0)
                if len(spread) != CORNERS or (not trim and np.abs(paint[corners, :3] - INK).max() > 0.002):
                    continue
                middle = (spread.min(0) + spread.max(0)) / 2
                far = np.linalg.norm(spread - middle, axis=1)
                if np.abs(far - WAS).max() > ROUND:
                    continue
                out[corners] = middle + (here - middle) * NOW / WAS
                done += 1
            if done > before:
                prim["attributes"]["POSITION"] = patch.accessor(out.astype("<f4"))
    return done


if __name__ == "__main__":
    patch = Patch(Path(sys.argv[1]))
    count = shrink(patch)
    print(f"{Path(sys.argv[1]).name}: {count} screws")
    assert count, "no screws found"
    patch.write(Path(sys.argv[2]))
