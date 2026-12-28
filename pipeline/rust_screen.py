"""The brown metal screen on the walls at the Berkeley subway's two mouths: expanded metal, weathered to rust, so
close that it reads as a sheet. Writes data/open_air/tex/rust_screen.jpg, one repeat of SCREEN_M (blender/build_open_air_walls.py).

The mean colour comes from BART's Cab Cam at both mouths (data/reference/portals): in full sun the screen is near (95, 58, 45) on screen
beside concrete at (175, 170, 175), and the game's light and grade brighten it, so the picture is darker than that. The shader adds what differs
from panel to panel, opens the holes up close and evens the mesh out far off (sim/src/builtWear.js SCREEN). Shapes read by eye off BART's Cab Cam (yYVpPqd66FA, 356.4, 397.5 and 397.8 s) and Commons File:Ohlone_Greenway_in_North_Berkeley_2786_02.JPG (CC0).

  python3 pipeline/rust_screen.py [OUT.jpg]
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "data" / "open_air" / "tex" / "rust_screen.jpg"
SIZE, ACROSS, UP = 256, 8, 16  # pixels; diamonds across and up one repeat (0.4 m: 50 by 25 mm each, ASSUMED)
MEAN = np.array([0.0654, 0.0331, 0.0237])  # linear light, fitted to the film in the live game
HOLE = 0.25  # the holes against the metal
BLOTCH = 0.06  # how much lighter or darker the rust gets in patches


def picture() -> np.ndarray:
    y, x = np.mgrid[0:SIZE, 0:SIZE] / SIZE
    diamond = np.abs((x * ACROSS) % 1 - 0.5) + np.abs((y * UP) % 1 - 0.5)
    shifted = np.abs((x * ACROSS + 0.5) % 1 - 0.5) + np.abs((y * UP + 0.5) % 1 - 0.5)
    metal = np.clip((np.minimum(diamond, shifted) - 0.27) / 0.08, 0, 1)[..., None]
    rng, patches = np.random.default_rng(2270), np.zeros((SIZE, SIZE))
    for k in range(1, 5):  # waves that repeat with the picture
        for _ in range(3):
            a, b, turn = rng.integers(-k, k + 1), rng.integers(-k, k + 1), rng.random()
            patches += np.sin(2 * np.pi * (a * x + b * y + turn)) / k
    patches = 1 + BLOTCH * (patches / np.abs(patches).max())[..., None]
    light = (HOLE + (1 - HOLE) * metal) * patches
    light = light / light.mean() * MEAN
    srgb = np.where(light <= 0.0031308, 12.92 * light, 1.055 * light ** (1 / 2.4) - 0.055)
    return np.clip(srgb * 255 + 0.5, 0, 255).astype("uint8")


if __name__ == "__main__":
    made = picture()
    assert np.abs(made[:, 0].astype(int) - made[:, -1]).mean() < 25 and np.abs(made[0].astype(int) - made[-1]).mean() < 25, "it has to repeat"
    Image.fromarray(made).save(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT, quality=88)
