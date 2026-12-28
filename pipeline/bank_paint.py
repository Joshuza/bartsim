"""Gives the freeway's earth north of MacArthur (s 25874 to 25903) the painted ground of the tiles beside it, and rounds its edges.

blender/build_port.py builds that earth with flat faces and one freeway grass picture, so beside our textured ground it stood as smooth
dark green facets. Run this on assets/sf/port/macarthur_north.glb after every build of it:

  tools/lidar/.venv/bin/python pipeline/bank_paint.py IN.glb OUT.glb
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

import numpy as np

from gltf_patch import Patch
from ground_paint import MATERIAL, painted

OLD = "oa_bank"
TILES = ["near_s26000", "near_s25500"]
PX_M = 0.3
CREASE = 0.35  # faces that turn by more than about 70 degrees keep their edge (the earth's cut sides)


def smooth(points: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """One normal per corner of every face: the mean of the faces round that place that lie roughly the same way."""
    corner = points[faces]
    cross = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
    unit = cross / np.maximum(np.linalg.norm(cross, axis=1), 1e-9)[:, None]
    place = np.unique(np.round(points, 2), axis=0, return_inverse=True)[1].ravel()[faces]
    around: dict[int, list[int]] = {}
    for f, row in enumerate(place):
        for p in row:
            around.setdefault(int(p), []).append(f)
    out = np.empty((len(faces), 3, 3))
    for f, row in enumerate(place):
        for k, p in enumerate(row):
            near = np.array(around[int(p)])
            total = cross[near[unit[near] @ unit[f] > CREASE]].sum(0)
            size = np.linalg.norm(total)
            out[f, k] = total / size if size > 1e-9 else (0, 1, 0)
    return out


def main(source: Path, target: Path) -> None:
    patch = Patch(source)
    old = [i for i, m in enumerate(patch.g["materials"]) if m["name"] == OLD]
    assert len(old) == 1, f"{source} has {len(old)} materials named {OLD}: was it painted before?"
    assert not any({"translation", "rotation", "scale", "matrix"} & set(n) for n in patch.g["nodes"] if "mesh" in n)
    found = [(m, i) for m in patch.g["meshes"] for i, p in enumerate(m["primitives"]) if p["material"] == old[0]]
    assert len(found) == 1
    mesh, at = found[0]
    part = mesh["primitives"][at]
    points = patch.array(part["attributes"]["POSITION"]).astype(float)
    faces = patch.array(part["indices"]).astype(int).reshape(-1, 3)
    east, north = points[:, 0], -points[:, 2]
    box = (east.min() - 1, north.min() - 1, east.max() + 1, north.max() + 1)
    normals = smooth(points, faces).reshape(-1, 3)
    where = points[faces].reshape(-1, 3)
    uv = np.column_stack([(where[:, 0] - box[0]) / (box[2] - box[0]), (box[3] + where[:, 2]) / (box[3] - box[1])])
    rows, index = np.unique(np.round(np.hstack([where, normals, uv]), 5), axis=0, return_inverse=True)
    mesh["primitives"][at] = patch.primitive(old[0], {"POSITION": rows[:, :3], "NORMAL": rows[:, 3:6], "TEXCOORD_0": rows[:, 6:]}, index.reshape(-1, 3))
    data = io.BytesIO()
    painted(box, TILES, PX_M).save(data, "JPEG", quality=88)
    material = patch.g["materials"][old[0]]
    material["name"] = MATERIAL
    material["pbrMetallicRoughness"] = {"baseColorTexture": {"index": len(patch.g["textures"])}, "metallicFactor": 0, "roughnessFactor": 0.95}
    patch.g["textures"].append({"source": len(patch.g["images"]), "sampler": 0})
    patch.g["images"].append({"name": "macarthur_bank_paint", "mimeType": "image/jpeg", "bufferView": patch.view(data.getvalue())})
    patch.write(target)
    print(f"[bank_paint] {len(faces)} faces, {len(points)} corners before, {len(rows)} now, {target.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
