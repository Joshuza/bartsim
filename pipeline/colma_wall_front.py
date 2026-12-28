"""The building front in the retaining wall just north of the Colma tunnel, drawn as one picture.

Run:    tools/lidar/.venv/bin/python pipeline/colma_wall_front.py [--out FILE]
Writes  data/open_air/tex/colma_wall_front.png, which blender/build_open_air_walls.py lays on the wall.

Seen from the track, left to right going back toward Colma: a door with an open transom, a tall recess, a small vent, a roll-up
shutter and a louvred vent. Sizes and places are measured on two stills of the 2160p cab film (Tunnel Vision, 13:14 to 13:16) at
s -3608 and -3604, good to about 0.3 m, and stand in blender/wall_fittings.py, which adds the lintels and the recess's railing as
real pieces. The colours are chosen by eye. No part of a film frame is in the picture. A lamp, a sign and two niches with boxes
are left out: the film does not show them well enough. Everything between the openings is see-through, so the wall shows there.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "blender"))
from wall_fittings import FRONT_OPENINGS, FRONT_S, FRONT_TALL_M  # noqa: E402

OUT = ROOT / "data" / "open_air" / "tex" / "colma_wall_front.png"
WIDTH, HEIGHT, FINE = 1400, 600, 2  # drawn FINE times larger, then made smaller, for clean edges
PX = WIDTH * FINE / (FRONT_S[1] - FRONT_S[0])  # pixels to a metre
JAMB_M = 0.16  # how much of an opening's far side shows
LINTEL_SHADE_M = 0.45  # how far the lintel's soft shadow reaches down
REVEAL, SHADED, DARK, TRANSOM = (168, 160, 148), (128, 127, 123), (52, 52, 52), (88, 87, 84)
SHUTTER, DOOR, BLADE = (156, 170, 163), (198, 200, 178), (188, 185, 178)
SLAT_M, BLADE_M = 0.1, 0.14


def area(name: str) -> tuple[slice, slice]:
    """The rows and columns of an opening of FRONT_OPENINGS: the picture's left side is the one toward Daly City."""
    s0, s1, low, high = FRONT_OPENINGS[name]
    return slice(round((FRONT_TALL_M - high) * PX), round((FRONT_TALL_M - low) * PX)), slice(round((FRONT_S[1] - s1) * PX), round((FRONT_S[1] - s0) * PX))


def fill(im: np.ndarray, where: tuple[slice, slice], colour: tuple, shade=1.0) -> None:
    part = im[where]
    part[..., :3] = np.array(colour, float) * np.broadcast_to(np.asarray(shade, float), part.shape[:2])[..., None]
    part[..., 3] = 255


def ridges(tall: int, wide: int, every_m: float, dark: float) -> np.ndarray:
    """The shade of rounded slats, light on their upper half and turning under to a dark joint."""
    at = (np.arange(tall) / PX / every_m) % 1
    return np.repeat((1.05 - (1.05 - dark) * at ** 3)[:, None], wide, axis=1)


def opening(im: np.ndarray, name: str, colour: tuple, ridge: tuple | None = None) -> tuple[slice, slice]:
    """An opening: its lit side, what fills it, and the soft shadow of its lintel. Returns the place of what fills it."""
    rows, cols = area(name)
    jamb = round(JAMB_M * PX)
    fill(im, (rows, slice(cols.start, cols.start + jamb)), REVEAL)
    inside = (rows, slice(cols.start + jamb, cols.stop))
    tall, wide = rows.stop - rows.start, inside[1].stop - inside[1].start
    fill(im, inside, colour, ridges(tall, wide, *ridge) if ridge else 1.0)
    down = np.arange(tall) / PX
    im[rows, cols, :3] *= (1 - 0.5 * np.exp(-((down / LINTEL_SHADE_M) ** 2) * 2.5))[:, None, None]
    left = np.arange(wide) / PX
    im[inside[0], inside[1], :3] *= (1 - 0.22 * np.exp(-left / 0.12))[None, :, None]  # the corner beside the jamb
    return inside


def draw() -> Image.Image:
    im = np.zeros((HEIGHT * FINE, WIDTH * FINE, 4))
    im[..., :3] = REVEAL
    rows, cols = opening(im, "door", DOOR)
    transom = rows.start + round(0.42 * PX)
    fill(im, (slice(rows.start, transom), cols), TRANSOM, np.linspace(0.75, 1.25, transom - rows.start)[:, None])  # a deep opening, darkest under the lintel
    middle, seam = (cols.start + cols.stop) // 2, round(0.012 * PX)
    im[transom:rows.stop, middle - seam:middle + seam, :3] *= 0.6
    im[transom:transom + round(0.03 * PX), cols, :3] *= 0.75

    opening(im, "recess", SHADED)
    opening(im, "shutter", SHUTTER, (SLAT_M, 0.66))
    for name in ("vent", "small_vent"):
        rows, cols = area(name)
        tall, wide = rows.stop - rows.start, cols.stop - cols.start
        at = (np.arange(tall) / PX / (BLADE_M if name == "vent" else BLADE_M * 0.7)) % 1
        blade = np.clip((0.55 - at) / 0.06, 0, 1)[:, None, None]
        im[rows, cols, :3] = blade * np.array(BLADE, float) * (1 - 0.25 * at[:, None, None]) + (1 - blade) * np.array(DARK, float)
        im[rows, cols, 3] = 255
    alpha = im[..., 3].copy()
    im[..., :3] *= dirt()[..., None]
    im[..., 3] = alpha
    return Image.fromarray(np.clip(im, 0, 255).astype("uint8"), "RGBA").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)


def dirt() -> np.ndarray:
    """Light dirt over all of it: broad and faint, a few thin runs, and darker for the last half metre."""
    high, wide = HEIGHT * FINE, WIDTH * FINE
    rng = np.random.default_rng(1561)
    def soft(rows: int, cols: int) -> np.ndarray:
        return np.asarray(Image.fromarray(rng.normal(size=(rows, cols)).astype("float32")).resize((wide, high), Image.Resampling.BICUBIC), float)
    up = np.arange(high)[::-1, None] / PX
    return (1 + 0.025 * soft(5, 12) - 0.03 * np.clip(soft(3, 110), 0, 2)) * (1 - 0.20 * np.exp(-up / 0.3))


if __name__ == "__main__":
    out = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else OUT
    picture = draw()
    assert picture.getpixel((round((FRONT_S[1] + 3602.8) * PX / FINE), 400))[3] == 0, "bare wall between the shutter and the vent"
    picture.save(out, optimize=True)
    print(f"wrote {out} ({out.stat().st_size / 1000:.0f} kB)")
