"""What stands in the recesses of the wall by Colma, as one small picture for blender/colma_wall_bays.py.

Run:    tools/lidar/.venv/bin/python pipeline/colma_bays_paint.py [--out FILE]
Writes  data/open_air/tex/colma_wall_bays.jpg. The parts and their places are that script's PARTS. [FILM] the colours by eye (Tunnel
Vision, s -4545 to -4518): pale green cabinets, one rusted brown down its side, brown planks, grey-blue steel. Drawn, not copied.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

SIZE = 512
OUT = Path(__file__).resolve().parent.parent / "data" / "open_air" / "tex" / "colma_wall_bays.jpg"
# Left, bottom, right, top as shares of the picture: blender/colma_wall_bays.py keeps the same table.
PARTS = {"shade": (0.0, 0.5, 0.5, 1.0), "teal": (0.5, 0.5, 1.0, 1.0), "boards": (0.0, 0.0, 0.25, 0.5), "cabinet": (0.25, 0.0, 0.5, 0.5), "rust": (0.5, 0.0, 0.75, 0.5),
         "wood": (0.75, 0.25, 0.875, 0.5), "steel": (0.875, 0.25, 1.0, 0.5), "mint": (0.75, 0.0, 0.875, 0.25), "pale": (0.875, 0.125, 1.0, 0.25), "dark": (0.875, 0.0, 1.0, 0.125)}
COLOUR = {"shade": (120, 104, 92), "teal": (30, 52, 62), "boards": (116, 98, 80), "cabinet": (186, 204, 198), "rust": (150, 178, 164),
          "wood": (92, 58, 40), "steel": (104, 120, 136), "mint": (140, 184, 160), "pale": (182, 176, 166), "dark": (34, 30, 28)}
RUST = (150, 96, 26)


def draw() -> Image.Image:
    rng = np.random.default_rng(2176)
    im = np.zeros((SIZE, SIZE, 3))
    for name, (x0, y0, x1, y1) in PARTS.items():
        rows, cols = slice(round((1 - y1) * SIZE), round((1 - y0) * SIZE)), slice(round(x0 * SIZE), round(x1 * SIZE))
        tall, wide = rows.stop - rows.start, cols.stop - cols.start
        def soft(down: int, across: int) -> np.ndarray:
            return np.asarray(Image.fromarray(rng.normal(size=(down, across)).astype("float32")).resize((wide, tall), Image.Resampling.BICUBIC), float)[..., None]
        up, over = np.linspace(1, 0, tall)[:, None, None], np.linspace(0, 1, wide)[None, :, None]
        part = np.array(COLOUR[name], float) * (1 + 0.04 * soft(5, 5) - 0.05 * np.clip(soft(3, 16), 0, 2))
        if name in ("shade", "teal", "boards"):  # deep in a recess: dark under its ceiling, dirty at its foot
            part = part * (0.32 + 0.68 * np.clip((1 - up) / 0.55, 0, 1)) * (1 - 0.25 * np.exp(-up / 0.08))
        if name == "boards":  # the lines the formwork left
            part = part * np.where((up * 9) % 1 < 0.06, 0.72, 1.0) * (1 + 0.05 * rng.normal(size=9)[np.minimum((up * 9).astype(int), 8)])
        if name == "cabinet":  # a dark plinth, a rusted top edge, a door's seam, a label and air slots
            part = part * np.where(np.abs(over - 0.5) < 0.012, 0.6, 1.0) * np.where(up < 0.05, 0.5, 1.0) * (1 - 0.35 * ((np.abs(over - 0.75) < 0.16) & (np.abs(up - 0.82) < 0.05) & ((up * 60) % 1 < 0.5)))
            part = np.where((np.abs(over - 0.27) < 0.12) & (np.abs(up - 0.86) < 0.012), (90, 100, 104), part)
            part = np.where(up > 0.955, np.array(RUST, float) * (0.9 + 0.1 * soft(2, 9)), part)
        if name == "rust":  # rust down from the top, thinning out above the foot
            on = np.clip((up - 0.30 + 0.14 * soft(4, 9)) / 0.35, 0, 1) * np.clip(1.25 - 0.6 * over, 0, 1)
            part = part * (1 - on) + np.array(RUST, float) * (1 - 0.5 * over) * on
        im[rows, cols] = part
    return Image.fromarray(np.clip(im, 0, 255).astype("uint8"))


if __name__ == "__main__":
    out = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else OUT
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "blender"))
    from colma_wall_bays import PARTS as USED  # noqa: E402
    assert USED == PARTS, "the builder reads the parts where they are drawn"
    draw().save(out, quality=92)
    print(f"wrote {out} ({out.stat().st_size / 1000:.0f} kB)")
