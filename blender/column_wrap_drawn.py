"""The purple advert wraps on Montgomery's southern columns, drawn as one picture with three texts.

[CABCAM] BART Cab Cam, southbound stop at Montgomery, 2025 (red-south s 32625 at 223.2 s, and s 32728): each wrap is
purple and darker at the top, with a thin pale line at head and foot and pale letters that run up the shaft. The film
shows a real bank's advert in three texts. Here the brand and the words are our own: Ledgerwick, from the platform
posters (station_posters_drawn.py). The colours are the film's, beside the same floor as ours.

The picture holds the three texts one above the other. Each is one of three repeats around a column, 0.88 m wide and
3.08 m high, so a rider sees whole words from any side. Column k uses text k % 3 (uv()).

    python3 blender/column_wrap_drawn.py    writes data/stations/montgomery/tex/wrap_ledgerwick.png and checks it
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data/stations/montgomery/tex/wrap_ledgerwick.png"
FONT = ROOT / "data/fonts/OpenSans-w630-100.ttf"
W, H = 292, 1024  # px of one text: 3 mm a pixel on the column
TEXTS, AROUND = ("Clear accounts.", None, "Simpler books."), 3  # None: the brand's mark and name
# linear light. The game's grade strengthens a tint, so these are duller than the film's purple: (0.045, 0.037, 0.085) at the
# middle read (63, 50, 112) on screen, where the film has (57, 55, 83). Head darker and foot lighter, as on the film
HEAD, MID, FOOT = np.array((0.035, 0.030, 0.050)), np.array((0.046, 0.041, 0.063)), np.array((0.064, 0.060, 0.092))
LETTERS, LINE = np.array((0.42, 0.43, 0.52)), np.array((0.13, 0.13, 0.21))
FOOT_OF_WORDS, WORDS_RUN, NAME_RUN = 0.18, 0.65, 0.42  # parts of the column's height
MARK = 90  # px the three bars take before the name


def to_srgb(lin: np.ndarray) -> np.ndarray:
    lin = np.clip(lin, 0.0, 1.0)
    return np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * lin ** (1 / 2.4) - 0.055)


def letters(text: str | None) -> np.ndarray:
    """The words as a 0 to 1 cover, running up the panel."""
    from PIL import Image, ImageDraw, ImageFont  # Blender's Python has no PIL, and the builder needs only OUT and uv()
    words, room = (text, WORDS_RUN * H) if text else ("LEDGERWICK", NAME_RUN * H - MARK)
    size = 200
    while (font := ImageFont.truetype(str(FONT), size)).getlength(words) > room:
        size -= 1
    lying = Image.new("L", (H, W))
    pen, x, middle = ImageDraw.Draw(lying), round(FOOT_OF_WORDS * H), W // 2
    if text is None:  # the brand's three rising bars, then its name
        for k, high in enumerate((0.45, 0.75, 1.0)):
            pen.rounded_rectangle((x + 25 * k, middle + 37 - 74 * high, x + 25 * k + 17, middle + 37), radius=4, fill=255)
        x += MARK
    pen.text((x, middle), words, font=font, fill=255, anchor="lm")
    return np.asarray(lying.transpose(Image.Transpose.ROTATE_90), float) / 255


def panel(text: str | None) -> np.ndarray:
    down = np.linspace(0, 1, H)[:, None]
    ground = np.where(down < 0.5, HEAD + (MID - HEAD) * down * 2, MID + (FOOT - MID) * (down * 2 - 1))
    img = np.repeat(ground[:, None], W, axis=1)
    for y in (round(0.012 * H), round(0.965 * H)):
        img[y:y + 5] = LINE
    cover = letters(text)[..., None]
    return img * (1 - cover) + LETTERS * cover


def picture() -> np.ndarray:
    """All three texts in linear light, text 0 on top."""
    return np.concatenate([panel(t) for t in TEXTS])


def uv(u: float, up: float, k: int) -> tuple[float, float]:
    """Where column k reads the picture: u once around the column, up from 0 at the foot to 1 at the head (Blender's v, up)."""
    return u * AROUND, (len(TEXTS) - 1 - k % len(TEXTS) + up) / len(TEXTS)


if __name__ == "__main__":
    from PIL import Image
    img = picture()
    assert img.shape == (3 * H, W, 3)
    assert uv(1, 0, 2) == (3, 0) and uv(0, 1, 0) == (0, 1), "text 0 is the picture's top part, text 2 its lowest"
    for t in TEXTS:
        c = letters(t)
        assert c[:, :20].max() == 0 and c[:, -20:].max() == 0 and c.max() == 1, f"{t} must fit its panel"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((to_srgb(img) * 255 + 0.5).astype(np.uint8)).save(OUT)
    print("wrote", OUT)
