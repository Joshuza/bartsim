"""Procedural surfaces for El Cerrito Plaza and El Cerrito del Norte stations, which share
one design. Run `python3 blender/procedural_textures.py el_cerrito`; build_station_el_cerrito.py reads
data/stations/el_cerrito/tex_proc/.

[CABCAM] BART's 2025 Red Line ride (yYVpPqd66FA), stopped at El Cerrito Plaza 410 to 413 s and at El
Cerrito del Norte 428 to 430 s: low grey concrete parapets, grey concrete beams on posts along each platform, the
yellow strip. [PHOTO] the Commons photos named in blender/el_cerrito_roof.py: salmon concrete slabs
with a strip of small grey bricks on the open ends, glossy red-brown brick under the roof.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procedural_textures as P  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "data" / "stations" / "el_cerrito" / "tex_proc"
SLAB_M = (5.35, 3.8)  # [PHOTO] one repeat of the open floor: along the platform, across it
STRIP_M, JOINT_M = 0.28, 0.012


def slabs(px_m: float) -> np.ndarray:
    """Six salmon concrete slabs with sawn joints, then a strip of small grey bricks across the platform."""
    img = P.concrete(SLAB_M, px_m, P.albedo((186, 147, 133), 0.235), 121, patch=0.07, holes=30, grain=0.02)
    h, w = img.shape[:2]
    x, y = (np.arange(w) + 0.5) / px_m, (np.arange(h) + 0.5) / px_m
    open_m = SLAB_M[0] - STRIP_M
    joint = np.minimum(abs(x - open_m / 3), abs(x - open_m * 2 / 3))[None, :] < JOINT_M / 2
    joint = joint | (abs(y - SLAB_M[1] / 2) < JOINT_M / 2)[:, None]
    img = np.where(joint[..., None], img * 0.45, img)
    bricks = P.tiles((2, 38), (STRIP_M / 2, 0.10), px_m, P.albedo((132, 126, 118), 0.17), P.albedo((90, 86, 80), 0.08), 0.010, 0.0, 0.06, 129)
    n = bricks.shape[1]
    img[:, w - n:] = bricks[:h]
    return img


def images() -> dict[str, np.ndarray]:
    return {
        "floor": slabs(100),
        # [PHOTO] Plaza platform, 2026 (data/stations/el_cerrito_plaza/refs_1218): one brick to the next differs by 0.136 in shade
        # (median of 120 px blocks, spread by MAD, away from the shine), so each brick takes 0.13, not 0.05
        "brick": P.tiles((10, 20), (0.20, 0.10), 256, P.albedo((154, 91, 64), 0.11), P.albedo((92, 74, 64), 0.06), 0.008, 0.5, 0.13, 130) * np.array((0.87, 1.27, 1.65)),  # fitted in the game to the photos in sun, del Norte March 2018 and a Plaza video of the platform (fz8qhpuF6YE): the film look makes reds stronger
        "parapet": P.concrete((3.0, 1.5), 128, P.albedo((192, 185, 170), 0.36), 122, patch=0.06, holes=80, streaks=0.2, grain=0.02),
        "concrete": P.concrete((3.0, 3.0), 128, P.albedo((172, 170, 162), 0.27), 123, patch=0.06, holes=60, grain=0.02),
        "coping": P.concrete((0.6, 0.15), 512, P.albedo((206, 198, 184), 0.42), 125, patch=0.05, holes=40),
        "edge": P.concrete((3.0, 1.5), 128, P.albedo((150, 142, 128), 0.16), 301, patch=0.15, holes=80, streaks=0.35),  # [CABCAM] the platforms' side faces are grimy, about half as bright as their tops
        "tactile": P.tactile(700, P.albedo((224, 186, 96), 0.42), 126),
        "door_tile": P.door_tile(700, P.albedo((60, 60, 62), 0.05), 127),
        "map": system_map(),
        # the street halls, [PHOTO] Commons "Fare lobby at El Cerrito Plaza station, July 2018" and "Northbound
        # elevator faregate ... October 2025": grey rooms of cast concrete run with grime, tan brick on the climbs' sides,
        # grey square pavers outside. The colours are the ones el_cerrito_plaza_hall.py had as flat paint.
        "ribbed": P.concrete((2.0, 2.0), 128, np.array([0.44, 0.45, 0.44]), 141, patch=0.09, holes=150, streaks=0.3, grain=0.03),
        "mosaic": P.tiles((10, 20), (0.20, 0.10), 128, np.array([0.50, 0.38, 0.22]), np.array([0.24, 0.21, 0.17]), 0.008, 0.5, 0.07, 142),
        "paving": P.tiles((4, 4), (0.50, 0.50), 128, np.array([0.50, 0.49, 0.46]), np.array([0.26, 0.25, 0.24]), 0.012, 0.0, 0.05, 143, dirt=0.1),
    }


def schedules(w: int, h: int) -> np.ndarray:
    """[DRAWN] the "Public Schedules" panel: a navy title bar over cards of timetables, each headed in its line's colour.
    Grey bars stand for the times; no real timetable is copied. sRGB 0..1."""
    from PIL import Image, ImageDraw, ImageFont
    import station_map_drawn as M
    img = Image.new("RGB", (w, h), M.PAPER)
    d = ImageDraw.Draw(img)
    bar = round(h * 0.11)
    d.rectangle((0, 0, w, bar), fill=M.NAVY)
    d.text((round(w * 0.05), bar // 2), "Public Schedules", fill="white", anchor="lm", font=ImageFont.truetype(str(M.FONT), round(bar * 0.5)))
    lines = ("red", "orange", "yellow", "red", "orange", "yellow")
    cols, rows, pad = 3, 2, max(4, w // 60)
    cw, ch = (w - pad * (cols + 1)) // cols, (h - bar - pad * (rows + 1)) // rows
    rng = np.random.default_rng(7)
    for k, line in enumerate(lines):
        x, y = pad + (k % cols) * (cw + pad), bar + pad + (k // cols) * (ch + pad)
        d.rectangle((x, y, x + cw, y + ch), fill="white", outline=(170, 170, 170))
        d.rectangle((x, y, x + cw, y + ch // 9), fill=M.COLOURS[line])
        for r in range(int((ch * 8 / 9 - 8) // 7)):
            yy = y + ch // 9 + 6 + r * 7
            for c in range(3):
                xx = x + 5 + c * (cw - 10) // 3
                d.line((xx, yy, xx + rng.integers(cw // 6, cw // 4), yy), fill=(120, 120, 120), width=2)
    return np.asarray(img, np.float64) / 255


def system_map() -> np.ndarray:
    """[PHOTO] Commons, "Fare lobby at El Cerrito Plaza station, July 2018": the street hall's lit case holds two panels,
    "Public Schedules" and "BART System Map". Drawn here (station_map_drawn.py)."""
    import station_map_drawn
    return P.linear(np.hstack([schedules(300, 380), station_map_drawn.system_map(340, 380)]) * 255)
