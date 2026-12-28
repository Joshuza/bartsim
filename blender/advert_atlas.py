"""Where each poster sits in a station's advert atlas (2048 by 1024 px). The texture scripts draw the atlas and
the builders map the posters from it; this file has no imports so Blender's own Python can read it."""
from __future__ import annotations

WIDE, HIGH = 2048, 1024
NORTH_BERKELEY = (510, 340, 4, 3)  # slot w, h in px, columns, rows: a case of two posters ([YOUTUBE] OdRCbAlknHc still 012)
RICHMOND = (460, 500, 4, 2)  # one shelter poster each


def slot(n: int, layout: tuple[int, int, int, int]) -> tuple[int, int]:
    """Top left pixel of poster n; n wraps round the atlas."""
    w, h, cols, rows = layout
    n %= cols * rows
    return (n % cols) * w, (n // cols) * h


def uv(n: int, layout: tuple[int, int, int, int]) -> tuple[float, float, float, float]:
    """(u0, v0, u1, v1) of poster n, half a pixel inside its slot so neighbours never bleed in."""
    (x, y), (w, h) = slot(n, layout), layout[:2]
    return ((x + 0.5) / WIDE, 1 - (y + h - 0.5) / HIGH, (x + w - 0.5) / WIDE, 1 - (y + 0.5) / HIGH)


if __name__ == "__main__":
    assert slot(5, RICHMOND) == (460, 500) and slot(8, RICHMOND) == (0, 0)
    u0, v0, u1, v1 = uv(0, NORTH_BERKELEY)
    assert 0 < u0 < u1 < 0.25 and 1 - 340 / 1024 < v0 < v1 < 1
    print("advert_atlas self-check passed")
