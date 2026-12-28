"""William Mitchell's circle reliefs on Embarcadero's two track walls: the picture of the wall, and where it lies.

[PHOTO] Circle_reliefs_on_BART_platform_at_Embarcadero_station_September_2019 (Pi.1415926535, photo CC BY-SA 3.0,
artwork without copyright; measured, nothing copied), laid flat:
upright concrete panels, each as wide as a circle's radius, 1.75 m. Eight panels make the piece that repeats here: two cut
crescents, two whole circles, two crescents the other way round, one whole circle. The real wall varies more: the July 2020
photo shows four crescents in a row.
[PHOTO] The circles stand out from the wall a few centimetres, and what reads as a dark line is the side of the slab. The
picture draws those sides as dark lines. Modelled edges broke into flickering dashes beyond about 35 m, so there are none.

No bake is needed: the wall keeps its shape and its baked light.

    python3 embarcadero_reliefs.py IN.glb OUT.glb PICTURE.jpg     put the reliefs on an exported model
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from glb_file import accessor, read_glb  # noqa: E402

R = 1.75  # the radius and a panel's width: the circles fill the wall from its base to the ceiling
PANELS = 8
PERIOD = PANELS * R
EDGE = 0.62  # how dark the picture draws the edges
# (from, to, centre) in panels along the wall: the part of a circle that shows
SHAPES = ((0, .5, 1), (.5, 1, 1.5), (1, 3, 2), (3, 5, 4), (5, 5.5, 4.5), (5.5, 6, 5), (6, 8, 7))
S_MODEL = 10108.9  # build_station_embarcadero.py S_BEGIN
# where a repeat begins on each wall. [CABCAM f0437] a joint runs behind our wall's plate at 10303.2 and the crescents begin a
# panel beyond it; [PHOTO] on the far wall two whole circles meet behind the plate at 10194.2
S_NEAR, S_FAR = 10303.2 - 7 * R, 10194.2 - 3 * R


def picture(size: tuple[float, float], colour: np.ndarray, seed: int, px: int) -> np.ndarray:
    """One repeat of the wall in linear light: concrete panels that differ a little, joints, and soft shade round each slab."""
    import procedural_textures as P
    img = P.concrete(size, px, colour, seed, patch=0.045, holes=5, streaks=0.10, grain=0.008)
    h, w = img.shape[:2]
    y, x = (np.mgrid[0:h, 0:w] + 0.5) / px
    up = size[1] - y
    tone = np.random.default_rng(seed).uniform(0.95, 1.05, PANELS)
    shade = tone[np.minimum((x / R).astype(int), PANELS - 1)]
    for a, b, c in SHAPES:
        for turn in (-PERIOD, 0, PERIOD):
            left, right, mid = a * R + turn, b * R + turn, c * R + turn
            out = np.maximum(np.hypot(x - mid, up - R) - R, np.maximum(left - x, x - right))  # metres outside the slab
            shade *= 1 - 0.30 * np.exp(-np.maximum(out, 0) / 0.035) * (out > 0) * (out < 0.25)
            shade *= 1 - EDGE * np.exp(-(out / 0.007) ** 2)  # the edge itself
    joint = np.abs((x + R / 2) % R - R / 2)
    shade *= 1 - 0.60 * np.exp(-(joint / 0.007) ** 2)
    shade *= 1 - 0.22 * np.exp(-up / 0.10)  # dirt at the foot
    return img * shade[..., None]


def put_on(source: Path, out: Path, image: Path) -> None:
    """Rewrite an exported station with the wall's picture, laid so that each circle is where the photos show it."""
    gltf, blob = read_glb(source)
    data = bytearray(blob)

    def add(raw: bytes, **view: int) -> int:
        data.extend(b"\0" * (-len(data) % 4))
        gltf["bufferViews"].append({"buffer": 0, "byteOffset": len(data), "byteLength": len(raw), **view})
        data.extend(raw)
        return len(gltf["bufferViews"]) - 1

    pictures = [i for i in gltf["images"] if i["name"] == "relief_wall"]
    assert len(pictures) == 1
    pictures[0]["bufferView"] = add(image.read_bytes())
    for mesh in gltf["meshes"]:
        for part in mesh["primitives"]:
            name = gltf["materials"][part["material"]]["name"]
            if not name.startswith("stn_relief_wall"):
                continue
            at = part["attributes"]
            p, uv = (accessor(gltf, blob, at[k]).astype(float) for k in ("POSITION", "TEXCOORD_0"))
            start = np.where(p[:, 2] > 0, S_NEAR, S_FAR) - S_MODEL
            place = np.c_[(p[:, 0] - start) / PERIOD + 10, uv[:, 1]].astype("<f4")
            gltf["accessors"].append({"bufferView": add(place.tobytes(), target=34962), "componentType": 5126,
                                      "count": len(place), "type": "VEC2"})
            at["TEXCOORD_0"] = len(gltf["accessors"]) - 1
    data.extend(b"\0" * (-len(data) % 4))
    gltf["buffers"][0]["byteLength"] = len(data)
    head = json.dumps(gltf, separators=(",", ":")).encode()
    head += b" " * (-len(head) % 4)
    raw = struct.pack("<4sII", b"glTF", 2, 28 + len(head) + len(data)) + struct.pack("<I4s", len(head), b"JSON") + head
    out.write_bytes(raw + struct.pack("<I4s", len(data), b"BIN\0") + bytes(data))


if __name__ == "__main__":
    put_on(*(Path(a) for a in sys.argv[1:4]))
