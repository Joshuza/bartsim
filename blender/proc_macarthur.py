"""Procedural surfaces for MacArthur station. Run `python3 blender/procedural_textures.py
macarthur`; build_station_macarthur.py reads data/stations/macarthur/tex_proc/.

[CABCAM] BART's 2025 Red Line ride (yYVpPqd66FA) stopped at 335.5 s: a dark brown slatted ceiling
(median (53, 44, 29) in shade), grey concrete floor, the 24 in yellow strip (185, 161, 105).
[PHOTO] Commons "Platforms 2 and 4 of MacArthur station (July 2026)" and "MacArthur station,
September 2017", "Antioch bound train at MacArthur station, June 2018": plain grey concrete ruled into squares by red tile lines: one along each warning strip, two along the platform at a
third and two thirds of its width, and one straight across at every square. The walls round
the stairs are small square white tiles (wall_tiles).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procedural_textures as P  # noqa: E402
import station_posters_drawn as drawn  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "data" / "stations" / "macarthur" / "tex_proc"
HALF = 3.73  # the floor's sweep: from the island's middle to the strip (build_station_macarthur FLOOR_HALF)
BAY = 2 * HALF / 3  # [PHOTO] the squares: a third of the floor's width, read off the lines' crossings
LINE_M = 0.20  # [PHOTO] the red lines, one tile wide
TILE_M, JOINT_M = 0.31, 0.012  # [PHOTO] the tiles along a line and the pale joint between them
PX = 128  # pixels a metre
FONT = Path(__file__).resolve().parent.parent / "data" / "fonts" / "Arimo-w700.ttf"
SAFETY_FONT = FONT.with_name("OpenSans-w700-100.ttf")  # safety and warning signs


def floor() -> np.ndarray:
    """Width: along the track, three squares. Height: the strip's edge at the top row (v = 1) down to
    the island's middle (v = 0), so each half of the island holds one long line and half the middle square."""
    w, h = round(3 * BAY * PX), round(HALF * PX)
    # [PHOTO] June 2018, July 2023 and July 2026, all in the sun: warm grey, (172, 157, 141) in the middle of the three, red over blue 1.2;
    # (136, 118, 98) read pink tan in the sun and (130, 127, 120) cold. [CABCAM] 335.5 s darker than the strip under the canopy, [ASSUMED] albedo
    grey = P.albedo((134, 123, 109), 0.15)
    # [PHOTO] the tiles, a muted brick red; worn pale: from the cab they barely show (red_south f0221)
    red = P.albedo((140, 82, 68), 0.11)
    img = P.concrete((3 * BAY, HALF), PX, grey, 51, patch=0.06, holes=20, grain=0.03)
    y, x = (np.mgrid[0:h * P.SS, 0:w * P.SS] + 0.5) / (P.SS * PX)
    along = (y < LINE_M) | (np.abs(y - (HALF - BAY / 2)) < LINE_M / 2)  # beside the strip, and the long line
    across = np.abs(x % BAY - BAY / 2) < LINE_M / 2
    joint = np.where(along, x, y) % TILE_M < JOINT_M
    share = lambda m: m.reshape(h, P.SS, w, P.SS).mean((1, 3))[..., None]
    line, gap = share((along | across) & ~joint), share((along | across) & joint)
    tiles = P.concrete((3 * BAY, HALF), PX, red, 52, patch=0.10, holes=0, grain=0.05)
    return img * (1 - line - gap) + tiles * line + 1.5 * grey * gap


def roofing() -> np.ndarray:
    """[LIDAR] shows the roofs flat and bare; [PHOTO] from the flyover they are dark. Tar sheets 1 m wide with a
    darker lap between them, dust, and stains where water stands, over 8 x 4 m."""
    px = 64
    img = P.concrete((8.0, 4.0), px, P.albedo((92, 84, 76), 0.09), 61, patch=0.30, holes=0, grain=0.06)
    h, w = img.shape[:2]
    y, x = (np.mgrid[0:h, 0:w] + 0.5) / px
    lap = np.abs(y % 1.0 - 0.5) > 0.47
    joint = np.abs((x + 2.0 * np.floor(y)) % 4.0 - 2.0) > 1.97
    return img * np.where(lap | joint, 0.6, 1.0)[..., None]


def posters() -> np.ndarray:
    """One picture for everything printed, 12 columns of 256 x 384 pixels, so that it all costs one draw call: eight invented
    posters (macarthur_platform.poster), the system map over two columns, and small panels (macarthur_ends.PANELS)."""
    from station_map_drawn import system_map
    small = np.hstack([np.vstack([danger(), need_help()]), np.vstack([schedule(), bart_words(), exit_words()])])
    return P.linear(np.hstack([drawn.poster(k, 256, 384) for k in range(8)] + [system_map(512, 384), small]) * 255)


def _sheet(w: int, h: int, back: tuple, bands: list, lines: list, face: Path = FONT) -> np.ndarray:
    """A small printed panel, 0 to 1: bands (x0, y0, x1, y1, colour) and lines (words, middle x, middle y, size, colour), in pixels."""
    from PIL import Image, ImageDraw, ImageFont
    fine = 4
    img = Image.new("RGB", (w * fine, h * fine), back)
    d = ImageDraw.Draw(img)
    for x0, y0, x1, y1, colour in bands:
        d.rectangle([v * fine for v in (x0, y0, x1, y1)], fill=colour)
    for words, x, y, size, colour in lines:
        d.text((x * fine, y * fine), words, fill=colour, font=ImageFont.truetype(str(face), size * fine), anchor="mm")
    return np.asarray(img.resize((w, h), Image.LANCZOS)) / 255


def danger() -> np.ndarray:
    """[PHOTO] YouTube 7wOTtEzvqhg, 40 s: the sheet on the gate at the platform's end."""
    ink = (30, 30, 32)
    return _sheet(256, 192, (238, 238, 234), [(10, 10, 246, 74, (190, 28, 44))],
                  [("DANGER", 128, 42, 46, (245, 245, 242)), ("ELECTRIC THIRD RAIL", 128, 104, 21, ink), ("DO NOT ENTER", 128, 150, 30, ink)], SAFETY_FONT)


def need_help() -> np.ndarray:
    """[PHOTO] YouTube YXDxyeiZ1Mc, 0 s: a white sheet with red numbers on the south wall. Its words cannot be read; 988 is the national line."""
    ink, red = (40, 40, 44), (196, 30, 40)
    return _sheet(256, 192, (240, 240, 238), [], [("In a crisis?", 128, 34, 28, ink), ("Call or text", 128, 74, 24, ink), ("988", 128, 124, 54, red), ("Any hour, free", 128, 170, 20, ink)], SAFETY_FONT)


def schedule() -> np.ndarray:
    """[PHOTO] August 2019 and YouTube nJKT_cIuk-Q: a sheet of train times under a dull green bar, too small to read from the platform."""
    rows = [(18 + 58 * c, 38 + 11 * r, 58 + 58 * c - 6 * ((r + c) % 3), 42 + 11 * r, (120, 124, 126)) for r in range(7) for c in range(4)]
    return _sheet(256, 128, (226, 230, 226), [(0, 0, 256, 26, (70, 104, 100)), *rows], [("Train Schedules", 78, 13, 16, (240, 242, 240))])


def bart_words() -> np.ndarray:
    """BART in plain letters on cream. The real panel carries BART's logo, which the game leaves out."""
    from PIL import Image
    hung = _sheet(192, 128, (229, 224, 204), [], [("BART", 96, 64, 58, (16, 17, 19))], SAFETY_FONT)  # hung 1.5 times as wide as high
    return np.asarray(Image.fromarray((hung * 255).astype(np.uint8)).resize((256, 128), Image.LANCZOS)) / 255


def exit_words() -> np.ndarray:
    """[PHOTO] YouTube 7wOTtEzvqhg, 40 s: white EXIT on red."""
    from PIL import Image
    wide = _sheet(420, 128, (176, 26, 40), [], [("EXIT", 210, 66, 92, (240, 238, 234))])  # hung 3.3 times as wide as high
    return np.asarray(Image.fromarray((wide * 255).astype(np.uint8)).resize((256, 128), Image.LANCZOS)) / 255


def wall_tiles() -> np.ndarray:
    """[PHOTO] Commons "Southbound trains at MacArthur station": the walls round the stairs and the blocks are small square white tiles
    with grey joints, about 9 rows to the 1 m parapet, so 18 across the texture's 2 m. Kept under the name stucco, which the
    builder and its material use."""
    n = 18
    return P.tiles((n, n), (2.0 / n, 2.0 / n), 256, P.albedo((232, 228, 214), 0.62), P.albedo((150, 146, 138), 0.24), 0.004, 0.0, 0.03, 58, dirt=0.03)


def hall_tiles() -> np.ndarray:
    """[PHOTO] Commons "Concourse of MacArthur station", July 2026: red-brown quarry tiles in a stretcher bond, twice as long as
    wide, with joints a little lighter than the tiles. The hall's other colours are the shared ones (proc_shared.py)."""
    return P.tiles((10, 20), (0.20, 0.10), 128, P.linear((115, 79, 64)), P.linear((140, 116, 102)), 0.008, 0.5, 0.10, 59, dirt=0.08)


def images() -> dict[str, np.ndarray]:
    slats = P.linear((53, 44, 29)) * 1.8  # [CABCAM] out of shade to the slats' own colour, [ASSUMED] 1.8
    x = (np.arange(128) + 0.5) / 128 * 1.0 % 0.15 / 0.15
    ceiling = P.concrete((1.0, 1.0), 128, slats, 53, patch=0.05, holes=0, grain=0.02) * np.where(x < 0.35, 0.45, 1.0)[:, None, None]
    return {
        "floor": floor(),
        "ceiling": ceiling,  # rows vary: across the sweep, so the slats run along the track
        "concrete": P.concrete((3.0, 1.5), 128, P.albedo((140, 138, 132), 0.30), 54, patch=0.08, holes=60, streaks=0.1),
        "coping": P.concrete((0.6, 0.15), 512, P.albedo((150, 148, 140), 0.32), 55, patch=0.05, holes=40),
        "edge": P.concrete((3.0, 1.5), 128, P.albedo((150, 142, 128), 0.16), 305, patch=0.15, holes=80, streaks=0.35),  # [CABCAM] the platforms' side faces are grimy, about half as bright as their tops
        "tactile": P.tactile(700, P.albedo((185, 161, 105), 0.45), 56),
        "door_tile": P.door_tile(700, P.albedo((60, 60, 62), 0.05), 57),
        "roofing": roofing(),
        "posters": posters(),
        "stucco": wall_tiles(),
        "hall_floor": hall_tiles(),
    }
