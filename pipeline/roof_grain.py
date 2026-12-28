"""Draw the roofing every roof beside the Red Line wears: courses of shingles with their joints, stains and wear,
near white, so that blender/build_open_air.py can multiply in each roof's own colour. The roofs were one flat
colour each, and from the aerial decks, where half the picture is roofs, they read as paper.

  tools/lidar/.venv/bin/python pipeline/roof_grain.py      writes data/above_ground/tex/roof_grain.jpg

The picture is 3 m square and repeats both ways: 20 courses of 15 cm, about the 5 to 6 in an asphalt shingle shows.
On a flat roof it lies 5 times larger (house_fronts.ROLL), so a course becomes a 75 cm lap of roll roofing (sold in
rolls 3 ft, 91 cm, wide). Drawn, with no photo in it; tones are ASSUMED.
"""
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "data" / "above_ground" / "tex" / "roof_grain.jpg"
PX, COURSES, TABS = 512, 20, 10


def smooth(rng: np.random.Generator, cells: int) -> np.ndarray:
    """Noise that repeats at the picture's edges, about 1 high, `cells` blots across."""
    f = np.fft.fftfreq(PX, 1 / PX)
    a = np.fft.ifft2(np.fft.fft2(rng.normal(0, 1, (PX, PX))) * np.exp(-(f[:, None] ** 2 + f[None] ** 2) / cells ** 2)).real
    return a / a.std()


def grain() -> np.ndarray:
    rng = np.random.default_rng(7)
    y, x = np.mgrid[0:PX, 0:PX] / PX
    course, within = np.divmod(y * COURSES, 1.0)
    shift = rng.uniform(0, 1, COURSES)[course.astype(int)]
    tab, side = np.divmod((x * TABS + shift) % TABS, 1.0)
    tone = rng.normal(0, 0.03, (COURSES, TABS))[course.astype(int), tab.astype(int)]
    a = 0.86 + tone + 0.035 * smooth(rng, 3) + 0.02 * smooth(rng, 14) + 0.03 * rng.normal(0, 1, (PX, PX))
    a *= np.where(within > 0.88, 0.80, 1.0) * np.where(side < 0.035, 0.93, 1.0)
    return np.clip(a, 0.3, 1.0)  # as sRGB values; their mean is house_fronts.GRAIN_TONE


if __name__ == "__main__":
    a = grain()
    assert abs(a[:, 0].mean() - a[:, -1].mean()) < 0.05 and abs(a.mean() - 0.83) < 0.02, "it repeats, and stays near white"
    Image.fromarray(np.repeat((255 * a[:, :, None]).astype(np.uint8), 3, 2)).save(OUT, quality=88)
    print(f"{OUT.name}: {OUT.stat().st_size / 1e3:.0f} KB")
