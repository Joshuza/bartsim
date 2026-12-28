"""Paint the coping at the platform edge of 24th St and 16th St Mission the floor's red tile. No bake.

It was painted dark grey, which read as a black line beside the yellow. The Cab Cam (2Kqd at 143.5 s) and a walk-through still
(24th_mission_2M6BTylrOeY_t0303.5) both show red tile there like the floor's. blender/proc_24th_mission.py has the same colour
for a new build.

  python3 pipeline/red_coping.py IN.glb OUT.glb       python3 pipeline/red_coping.py --check MODEL.glb ...
"""
import io
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "data/stations/signs_1215"))
from gltf_patch import Patch  # noqa: E402

NEAR = 8  # the coping's mean colour may differ this much from the floor's, of 255


def picture(patch: Patch, name: str) -> tuple[dict, np.ndarray]:
    (image,) = [image for image in patch.g["images"] if image.get("name") == name]
    return image, np.asarray(Image.open(io.BytesIO(patch.views[image["bufferView"]])).convert("RGB")).astype(float)


def mean(pixels: np.ndarray) -> np.ndarray:
    return pixels.reshape(-1, 3).mean(0)


def check(path: Path) -> None:
    patch = Patch(path)
    floor, coping = (mean(picture(patch, name)[1]) for name in ("quarry_tile", "coping"))
    assert np.abs(floor - coping).max() < NEAR, f"{path}: the coping is {coping.round()}, the floor {floor.round()}"


def paint(source: Path, target: Path) -> None:
    patch = Patch(source)
    image, coping = picture(patch, "coping")
    red = coping / mean(coping) * mean(picture(patch, "quarry_tile")[1])
    out = io.BytesIO()
    Image.fromarray(np.clip(red, 0, 255).round().astype(np.uint8)).save(out, "JPEG", quality=92)
    image["bufferView"] = patch.view(out.getvalue())
    patch.write(target)
    check(target)


if __name__ == "__main__":
    if sys.argv[1] == "--check":
        for name in sys.argv[2:]:
            check(Path(name))
    else:
        paint(Path(sys.argv[1]), Path(sys.argv[2]))
