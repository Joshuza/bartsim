"""The top of Montgomery's round terrazzo benches, drawn as one picture for the seat's flat top (montgomery_climbs.bench).

[PHOTO] data/reference/stations/montgomery/BART_train_at_Montgomery_station_October_2017.jpg (Pi.1415926535, CC BY-SA 3.0):
speckled grey terrazzo with concentric pale rings. Measured along the seat's width in that photo, as parts of its radius: a darker
speckled middle to 0.24, a thin pale ring to 0.34, the grey field, a broad pale ring from 0.72 to 0.82, the field again, and a pale
rim from 0.92 out. On the photo the pale parts read about 250, the field 185 and the middle 130 (sRGB), which is 1.0, 0.49 and 0.22
in linear light. The picture keeps those steps with white as the pale stone. The material multiplies it by the bench colour
(build_station_montgomery bench_top, tint), so the pale rings stay as bright as the seat's side.

  python3 blender/bench_top_drawn.py    writes data/stations/montgomery/tex/bench_top.png and checks it
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent.parent / "data/stations/montgomery/tex/bench_top.png"
SIZE = 512  # px over the seat's diameter: 4.7 mm a pixel on a 2.4 m seat
PALE, FIELD, MIDDLE = 1.0, 0.49, 0.22  # linear light, from the photo (see above)
RINGS = ((0.0, 0.24, MIDDLE), (0.24, 0.34, PALE), (0.72, 0.82, PALE), (0.92, 1.5, PALE))  # (from, to, value) as parts of the radius
SPECKLE = 0.18  # the stone chips: each pixel's linear value times 1 plus or minus this much
SOFT = 0.006  # the ring edges blur over this much of the radius, about 1.5 px


def to_srgb(lin: np.ndarray) -> np.ndarray:
    lin = np.clip(lin, 0.0, 1.0)
    return np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * lin ** (1 / 2.4) - 0.055)


def draw(seed: int = 1423) -> np.ndarray:
    """The picture as sRGB bytes, (SIZE, SIZE, 3)."""
    c = (np.arange(SIZE) + 0.5) / SIZE * 2 - 1
    r = np.hypot(*np.meshgrid(c, c))
    value = np.full(r.shape, FIELD)
    for a, b, v in RINGS:
        inside = np.clip((r - a) / SOFT + 0.5, 0, 1) * np.clip((b - r) / SOFT + 0.5, 0, 1)
        value = value * (1 - inside) + v * inside
    chips = 1 + SPECKLE * (2 * np.random.default_rng(seed).random(r.shape) - 1)
    grey = to_srgb(value * chips)
    tone = np.stack([grey, grey, grey * 0.985], axis=-1)  # the photo's stone is a shade warm of neutral
    return np.round(tone * 255).astype(np.uint8)


def check(img: np.ndarray) -> None:
    """The rings sit where the photo has them, and the steps between them are the photo's."""
    row = img[SIZE // 2, SIZE // 2:, 1].astype(float)  # centre to edge along one radius

    def band(a: float, b: float) -> float:
        return float(row[int(a * SIZE / 2):int(b * SIZE / 2)].mean())

    middle, field, rings = band(0.02, 0.22), band(0.40, 0.70), band(0.74, 0.80)
    assert middle < field < rings, (middle, field, rings)
    assert band(0.26, 0.32) > 230 and band(0.94, 1.0) > 230, (band(0.26, 0.32), band(0.94, 1.0))
    assert 165 < field < 205 and 110 < middle < 150, (field, middle)
    print(f"bench_top: middle {middle:.0f}, field {field:.0f}, rings {rings:.0f} (photo 130, 185, 250)")


if __name__ == "__main__":
    from PIL import Image

    picture = draw()
    check(picture)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(picture).save(OUT)
    print("wrote", OUT)
