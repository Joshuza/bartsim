"""16th St's elevator doorway: three brushed steel leaves at the back of a deep steel frame.

[PHOTO] Commons, "Elevator on 16th Street Mission platform, December 2020": three upright leaves side by side, polished
steel sides about a forearm deep, a small black plate with a P (platform) on the right side, and the lamps and the red
floor showing as soft bands in the steel. Everything here is drawn, no photo is used.
One picture holds all of it. Run `tools/lidar/.venv/bin/python blender/mission_lift_door.py` to draw it again.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

DEEP = 0.28  # m from the tile to the leaves' backs
PX = (1024, 1024)
# each part's columns in the picture, left to right as seen from the platform; soffit: its far edge first
PARTS = {"leaves": (0, 640), "left": (640, 768), "right": (768, 896), "soffit": (896, 1024)}
SEAMS = (0.36, 0.69)  # where the leaves meet, of the doorway's width
FONT = Path(__file__).resolve().parents[1] / "data/fonts/OpenSans-w700-100.ttf"  # as station_kit_mission.SAFETY_FONT
OUT = Path(__file__).resolve().parents[1] / "data/stations/16th_mission/tex_proc/lift_steel.jpg"


def part_uv(part: str) -> tuple[float, float, float, float]:
    """u0, v0, u1, v1 of a part with v from the bottom, half a pixel inside so that neighbours do not show."""
    a, b = PARTS[part]
    return (a + 2) / PX[0], 0.002, (b - 2) / PX[0], 0.998


def brushed(wide: int, seed: int) -> np.ndarray:
    """Upright brushing: fine streaks that change slowly along their length."""
    rng = np.random.default_rng(seed)
    fine = rng.normal(0, 1, (9, wide))
    rows = np.linspace(0, 8, PX[1])
    low = np.clip(rows.astype(int), 0, 7)
    t = (rows - low)[:, None]
    return 1 + 0.035 * (fine[low] * (1 - t) + fine[low + 1] * t)


def reflections(v: np.ndarray) -> np.ndarray:
    """Colour up the steel, 0 at the foot: a dim red floor, a warm band, grey, a pale band from the lamps, shade at the head."""
    at = (0.0, 0.06, 0.20, 0.33, 0.50, 0.75, 0.90, 1.0)
    colours = np.array([(.10, .085, .08), (.16, .14, .13), (.25, .23, .215), (.34, .30, .25), (.25, .25, .25), (.31, .32, .325), (.37, .385, .39), (.17, .175, .18)])
    return np.stack([np.interp(v, at, colours[:, k]) for k in range(3)], -1)


def paint():
    """The picture as a PIL image; colours are worked out in linear light."""
    from PIL import Image, ImageDraw, ImageFont
    v = 1 - (np.arange(PX[1]) + .5) / PX[1]
    out = np.zeros((PX[1], PX[0], 3))
    steel = reflections(v)[:, None, :]
    a, b = PARTS["leaves"]
    u = (np.arange(b - a) + .5) / (b - a)
    edges = (0, *SEAMS, 1)
    tone = np.ones(b - a)
    for k, (e0, e1) in enumerate(zip(edges, edges[1:])):
        inside = (u >= e0) & (u < e1)
        across = (u[inside] - e0) / (e1 - e0)
        tone[inside] = (0.86, 1.04, 0.92)[k] * (1 + 0.16 * np.sin(np.pi * across) - 0.08 * across)  # each leaf leans a little
    for e in SEAMS:
        far = np.abs(u - e) * (b - a)
        tone *= np.where(far < 1.6, 0.10, np.where((u > e) & (far < 7), 0.62, 1))
    tone *= 1 - 0.45 * np.exp(-u / .035) - 0.45 * np.exp(-(1 - u) / .035)  # the corners with the frame
    out[:, a:b] = steel * tone[None, :, None] * brushed(b - a, 16)[..., None]
    for part, level, back_first in (("left", 0.80, False), ("right", 0.52, True)):  # the right side mirrors the dark platform
        a, b = PARTS[part]
        back = np.linspace(1, 0, b - a) if back_first else np.linspace(0, 1, b - a)
        out[:, a:b] = steel * level * (1 - 0.40 * back)[None, :, None] * brushed(b - a, 17 + a)[..., None]
    a, b = PARTS["soffit"]
    out[:, a:b] = np.array((.13, .13, .13)) * np.linspace(0.55, 1, b - a)[None, :, None]
    srgb = np.where(out <= .0031308, out * 12.92, 1.055 * np.clip(out, 0, 1) ** (1 / 2.4) - .055)
    image = Image.fromarray((np.clip(srgb, 0, 1) * 255 + .5).astype(np.uint8))
    # the plate: 6 by 10 cm, its middle 1.5 m over the floor, near the front edge
    x, y = PARTS["right"][0] + 70, round(PX[1] * (1 - 1.50 / 2.2))
    draw = ImageDraw.Draw(image)
    draw.rectangle((x - 14, y - 23, x + 14, y + 23), fill=(16, 16, 17))
    draw.text((x, y), "P", fill=(225, 225, 220), anchor="mm", font=ImageFont.truetype(str(FONT), 26))
    return image


if __name__ == "__main__":
    assert SEAMS[0] < SEAMS[1] and [p[0] for p in PARTS.values()][1:] == [p[1] for p in PARTS.values()][:-1]
    paint().save(OUT, quality=92)
    print("drawn", OUT)
