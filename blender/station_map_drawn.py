"""The BART system map for the stations' map cases, drawn from the game's own map data, so no scan of
BART's printed map ships.

Lines, stations and shoreline come from assets/map/bart_map.json (BART's GTFS feed; shoreline (c)
OpenStreetMap contributors, ODbL, credited on the sheet itself). The layout is ours: a white sheet with
a navy title bar, as the cases show in the 2025 Cab Cam (Embarcadero and Montgomery stops).
Run `python3 blender/station_map_drawn.py out.jpg` to see it (it also checks itself).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

MAP = Path(__file__).resolve().parents[1] / "assets" / "map" / "bart_map.json"
FONT = Path("/System/Library/Fonts/Helvetica.ttc")
SS = 2  # drawn this many times larger, then scaled down
NAVY, WATER, PAPER = (0, 60, 113), (196, 222, 236), (247, 247, 243)
COLOURS = {"red": (237, 28, 36), "orange": (250, 166, 26), "yellow": (255, 221, 0), "green": (80, 184, 72), "blue": (0, 174, 239),
           "beige": (213, 207, 163)}
OTHER = (150, 150, 150)
MARGIN_M = 6000.0  # country shown round the outermost stations


def _offset(points: list, d: float) -> list:
    """The line moved d pixels to its side, so that lines sharing a track run next to each other."""
    out = []
    for k, (x, y) in enumerate(points):
        (ax, ay), (bx, by) = points[max(0, k - 1)], points[min(len(points) - 1, k + 1)]
        long = math.hypot(bx - ax, by - ay) or 1.0
        out.append((x - (by - ay) / long * d, y + (bx - ax) / long * d))
    return out


def _area(data: dict, w: int, h: int, bar: int):
    """Map metres to pixels: every station in view, north up, in the sheet under the title bar."""
    xs, ys = zip(*((s["x"], s["y"]) for s in data["stations"].values()))
    x0, x1, y0, y1 = min(xs) - MARGIN_M, max(xs) + MARGIN_M, min(ys) - MARGIN_M, max(ys) + MARGIN_M
    k = min(w / (x1 - x0), (h - bar) / (y1 - y0))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return lambda p: (w / 2 + (p[0] - cx) * k, bar + (h - bar) / 2 - (p[1] - cy) * k)


def system_map(w: int, h: int) -> np.ndarray:
    """The map sheet at w x h pixels, sRGB 0 to 1."""
    data = json.loads(MAP.read_text())
    W, H = w * SS, h * SS
    bar = H // 9
    img = Image.new("RGB", (W, H), PAPER)
    draw = ImageDraw.Draw(img)
    at = _area(data, W, H, bar)
    for rings in data["water"]:
        for k, ring in enumerate(rings):  # the first ring is the water, the rest are islands in it
            if len(ring) > 2:
                draw.polygon([at(p) for p in ring], fill=PAPER if k else WATER)
    wide = max(3, W // 150)
    for leg in data["legs"]:
        points = [at(p) for p in leg["points"]]
        n = len(leg["lines"])
        for k, line in enumerate(sorted(leg["lines"])):
            draw.line(_offset(points, (k - (n - 1) / 2) * wide), fill=COLOURS.get(line, OTHER), width=wide, joint="curve")
    r = wide * 0.9
    for s in data["stations"].values():
        x, y = at((s["x"], s["y"]))
        draw.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255), outline=(30, 30, 30), width=max(1, wide // 4))
    draw.rectangle((0, 0, W, bar), fill=NAVY)
    type_at = lambda size: ImageFont.truetype(str(FONT), size, index=1)  # noqa: E731
    draw.text((W * 0.05, bar / 2), "System Map", fill=(255, 255, 255), font=type_at(bar // 2), anchor="lm")
    draw.text((W * 0.97, H - W * 0.02), "© OpenStreetMap contributors", fill=(90, 90, 90), font=type_at(W // 48), anchor="rs")
    return np.asarray(img.resize((w, h), Image.LANCZOS), np.float32) / 255


if __name__ == "__main__":
    sheet = system_map(368, 500)
    assert sheet.shape == (500, 368, 3) and 0.0 <= sheet.min() and sheet.max() <= 1.0
    assert (np.abs(sheet - np.array(COLOURS["red"]) / 255).sum(axis=2) < 0.1).sum() > 100, "the Red Line is on it"
    if len(sys.argv) > 1:
        Image.fromarray((system_map(736, 1000) * 255).astype(np.uint8)).save(sys.argv[1], quality=92)
    print("station_map_drawn self-check passed")
