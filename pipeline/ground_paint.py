"""The painted ground of the near tiles as one picture for any box, so that earth built on top of the ground wears the ground's own
colours and meets it without an edge. The material that carries it is called oa_bank_ground: the sim gives that name the
ground's close-up (sim/src/groundDetail.js), the outside camera stays over it, and cars keep off it (pipeline/traffic_clear.py)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

GROUND = Path(__file__).resolve().parents[1] / "data" / "red_line" / "ground"
MATERIAL = "oa_bank_ground"


def painted(box: tuple[float, float, float, float], tiles: list[str], px_m: float = 0.6) -> Image.Image:
    """box: west, south, east, north in metres. Of tiles that overlap, the first that holds a place gives its colour."""
    x0, y0, x1, y1 = box
    w, h = round((x1 - x0) / px_m), round((y1 - y0) / px_m)
    x, y = np.meshgrid(x0 + (np.arange(w) + 0.5) * px_m, y1 - (np.arange(h) + 0.5) * px_m)
    out, empty = np.zeros((h, w, 3), np.uint8), np.ones((h, w), bool)
    for name in tiles:
        tx0, ty0, tx1, ty1 = json.loads((GROUND / f"{name}.json").read_text())["box"]
        picture = np.asarray(Image.open(GROUND / f"{name}.jpg").convert("RGB"))
        u = ((x - tx0) / (tx1 - tx0) * picture.shape[1]).astype(int)
        v = ((ty1 - y) / (ty1 - ty0) * picture.shape[0]).astype(int)
        here = empty & (x > tx0) & (x < tx1) & (y > ty0) & (y < ty1) & (u < picture.shape[1]) & (v < picture.shape[0])
        out[here] = picture[v[here], u[here]]
        empty &= ~here
    assert not empty.any(), f"{empty.mean():.0%} of the box lies on none of {tiles}"
    return Image.fromarray(out)
