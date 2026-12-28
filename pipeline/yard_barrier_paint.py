"""The paint of the red and white traffic barriers between the tracks by Colma, as one small picture.

Run:    tools/lidar/.venv/bin/python pipeline/yard_barrier_paint.py [--out FILE]
Writes  data/open_air/tex/yard_barrier.jpg for blender/yard_barrier.py: the left half is red and the right half white, faded, with
road dirt that thickens toward the foot. [FILM] both colours and the dirt by eye (Tunnel Vision, 733 to 748 s); drawn, not copied.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "data" / "open_air" / "tex" / "yard_barrier.jpg"
SIZE, RED, WHITE, DIRT = 256, (148, 58, 50), (196, 186, 172), (104, 92, 80)


def draw() -> Image.Image:
    rng = np.random.default_rng(2086)
    def soft(rows: int, cols: int) -> np.ndarray:
        return np.asarray(Image.fromarray(rng.normal(size=(rows, cols)).astype("float32")).resize((SIZE, SIZE), Image.Resampling.BICUBIC), float)
    base = np.where((np.arange(SIZE) < SIZE // 2)[None, :, None], np.array(RED, float), np.array(WHITE, float)) * (1 + 0.04 * soft(4, 8))[..., None]
    up = np.linspace(1, 0, SIZE)[:, None]
    dirty = np.clip(0.10 + 0.75 * (1 - up) ** 2.2 + 0.07 * soft(6, 14) + 0.09 * np.clip(soft(3, 60), 0, 2), 0, 0.9)[..., None]
    return Image.fromarray(np.clip(base * (1 - dirty) + np.array(DIRT, float) * dirty, 0, 255).astype("uint8"))


if __name__ == "__main__":
    out = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else OUT
    picture = np.asarray(draw().save(out, quality=92) or Image.open(out), float)
    assert picture[:64, :120, 0].mean() > 1.8 * picture[:64, :120, 1].mean() and picture[:64].mean() > picture[-64:].mean(), "red on the left, dirt at the foot"
    print(f"wrote {out}")
