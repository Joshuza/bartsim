"""The plain colours of two billboards that stand on roofs beside the line, as flat rectangles.

The buildings along the line are coloured by vertex, with no pictures. So these are only the blocks of colour a board has
from far away. The advert itself is a picture (billboard_art.py) that build_freeway_signs.py hangs 12 cm in front.

  face("jefferson", 13.9, 3.6)   [(x0, x1, z0, z1, (r, g, b)), ...] in metres from the lower left, sRGB 0 to 255;
                                 the first is the ground, the rest lie on it and never overlap one another
"""
from __future__ import annotations

# (x0, x1, z0, z1) as shares of the board's width and height
FACES = {
    "jefferson": (((0, 1, 0, 1), (238, 194, 36)), ((0, 0.47, 0, 1), (22, 20, 26))),
    "west_oakland": (((0, 1, 0, 1), (34, 92, 168)), ((0, 0.4, 0, 0.22), (244, 204, 60)), ((0.4, 1, 0, 0.22), (244, 244, 240))),
}


def face(name: str, wide_m: float, high_m: float) -> list[tuple]:
    return [(x0 * wide_m, x1 * wide_m, z0 * high_m, z1 * high_m, rgb) for (x0, x1, z0, z1), rgb in FACES[name]]
