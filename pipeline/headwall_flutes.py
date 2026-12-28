"""The fluted concrete over the openings of the short tunnel's south mouth, between Colma and Daly City: headwall_pale.jpg
with upright flutes, as sim/src/builtWear.js draws them on the wall beside it. In the ride film (s -3790, -3775, -3750)
they are narrow and reach down to a plain band over the opening. -> data/open_air/tex/headwall_fluted.jpg"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

TEX = Path(__file__).resolve().parents[1] / "data" / "open_air" / "tex"
TILE_M = 8.0  # blender/tunnel_materials.py HEADWALL_TILE_M
FLUTES = 60  # in one tile, 0.133 m apart: 0.12 to 0.15 m by eye in the film, as blender/wall_fittings.py
SHADE = 0.34  # how much darker the grooves are, as builtWear.js
SIZE = (1024, 512)


def fluted(plain: Image.Image) -> Image.Image:
    a = (np.asarray(plain.convert("RGB").resize(SIZE, Image.BICUBIC)) / 255) ** 2.2
    x = (np.arange(4 * SIZE[0]) + 0.5) / (4 * SIZE[0]) * FLUTES
    t = np.clip((np.abs(x % 1 - 0.5) * 2 - 0.35) / 0.4, 0, 1)
    groove = (t * t * (3 - 2 * t)).reshape(-1, 4).mean(1)  # four samples a pixel
    return Image.fromarray(((a * (1 - SHADE * groove)[None, :, None]) ** (1 / 2.2) * 255 + 0.5).astype(np.uint8))


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else TEX / "headwall_fluted.jpg"
    fluted(Image.open(TEX / "headwall_pale.jpg")).save(out, quality=90)
    print(out, out.stat().st_size)
