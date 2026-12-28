"""Evens out the baked light on South San Francisco's platform. The bake burns parts of the floor and the yellow strip
white, so every new bake of this station needs this step. sim/test-models/ssfPlatformLight.test.js fails until it is done.

    tools/lidar/.venv/bin/python pipeline/ssf_platform_light.py IN.glb OUT.glb

Afterwards read the station's floor map again (pipeline/people_floors.py) and make its web copy (npm run optimize), as after any new model.
Only the light pictures and the floor's own picture change. The hall upstairs keeps its light."""
import io
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "data/stations/signs_1215"))
from gltf_patch import Patch
from glb_file import node_matrix

FLOORS = ("_floor", "_coping", "_tactile", "_door_tile")
GAIN, POWER = 0.30, 0.38   # platform floor: GAIN * light ** POWER, picked by eye beside the Cab Cam and the photos
LIFT, KNEE = 1.2, 0.35     # everything else down there: LIFT * light / (1 + light / KNEE)
WARMTH = np.array([1.10, 1.0, 0.90])  # the floor's own colour, warm grey in the photos
HALL_M = 25.0              # height of the hall upstairs
REACH_M = 0.15             # a platform top lies this near the yellow strip's height
BURNT = 250                # of 255
LUMA = (0.2126, 0.7152, 0.0722)


def linear(v):
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def screen(v):
    return np.where(v <= 0.0031308, v * 12.92, 1.055 * v ** (1 / 2.4) - 0.055)


def whole(v):
    return np.clip(screen(np.clip(v, 0, 1)) * 255 + 0.5, 0, 255).astype(np.uint8)


def base(material):
    return material["name"].split(".")[0]


def is_floor(material):
    return base(material).endswith(FLOORS) and "lobby" not in base(material)


def source(patch, texture):
    return patch.g["textures"][texture["index"]]["source"]


def read(patch, image):
    return np.asarray(Image.open(io.BytesIO(bytes(patch.views[patch.g["images"][image]["bufferView"]]))).convert("RGB"))


def replace(patch, image, pixels):
    out, view = io.BytesIO(), patch.g["images"][image]["bufferView"]
    Image.fromarray(pixels).save(out, "JPEG", quality=93, subsampling=0)
    patch.views[view] = out.getvalue()
    patch.g["bufferViews"][view]["byteLength"] = len(out.getvalue())


def lit_faces(patch):
    """(light picture, material, light places, corners in the world) of every baked piece."""
    for node in patch.g["nodes"]:
        if "mesh" not in node:
            continue
        stand = node_matrix(node)
        for prim in patch.g["meshes"][node["mesh"]]["primitives"]:
            material = patch.g["materials"][prim["material"]]
            if "baked_light" not in material.get("extras", {}):
                continue
            tris = patch.array(prim["indices"]).reshape(-1, 3).astype(int)
            points = patch.array(prim["attributes"]["POSITION"]).astype(float) @ stand[:3, :3].T + stand[:3, 3]
            uv = patch.array(prim["attributes"]["TEXCOORD_1"]).astype(float)
            yield source(patch, material["emissiveTexture"]), material, (uv / 65535 if uv.max() > 2 else uv)[tris], points[tris]


def flat_tops(corners):
    across = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    return across[:, 1] > 0.9 * np.linalg.norm(across, axis=1)


def mask(size, triangles):
    out = Image.new("L", size)
    draw = ImageDraw.Draw(out)
    for tri in triangles:
        draw.polygon([tuple(p) for p in tri * size], fill=255, outline=255, width=3)
    return np.asarray(out) > 0


def main(old, new):
    patch = Patch(Path(old))
    faces = list(lit_faces(patch))
    strips = np.concatenate([c[flat_tops(c)][:, :, 1].mean(1) for _, m, _, c in faces if base(m).endswith("_tactile")])
    low, high = strips.min() - REACH_M, strips.max() + REACH_M
    floor, hall = {}, {}
    for image, material, uv, corners in faces:
        height = corners[:, :, 1].mean(1)
        hall.setdefault(image, []).append(uv[height > HALL_M])
        if is_floor(material):
            floor.setdefault(image, []).append(uv[flat_tops(corners) & (height > low) & (height < high)])
    pictures = {i: read(patch, i) for i in sorted(floor)}
    masks = {i: mask(p.shape[1::-1], np.concatenate(floor[i])) for i, p in pictures.items()}
    burnt = np.mean(np.concatenate([p[masks[i]].max(1) >= BURNT for i, p in pictures.items()]))
    print(f"{burnt * 100:.1f} percent of the platform floor is burnt white")
    if burnt < 0.01:
        sys.exit("nothing written: this light is evened out already, and a second time would flatten it")
    for i, picture in pictures.items():
        on, light = masks[i], linear(picture / 255.0)
        bright = light @ LUMA
        out = whole(light * (LIFT / (1 + bright / KNEE))[..., None])
        dim = np.maximum(bright[on], 1e-4)
        out[on] = whole(light[on] * (GAIN * dim ** POWER / dim)[:, None])
        stay = mask(picture.shape[1::-1], np.concatenate(hall[i])) & ~on
        out[stay] = picture[stay]
        replace(patch, i, out)
    for i in {source(patch, m["pbrMetallicRoughness"]["baseColorTexture"]) for m in patch.g["materials"] if is_floor(m) and base(m).endswith("_floor")}:
        replace(patch, i, whole(linear(read(patch, i) / 255.0) * WARMTH))
    patch.write(Path(new))
    print("wrote", new)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
