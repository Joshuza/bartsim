"""The policewoman's uniform as BART Police wear it.

Her Rocketbox avatar (Security_Female_01) has white SECURITY labels on her back and on her right chest pocket. This
script turns the back label into POLICE like her partner's, paints the pocket label out, and puts a plain dark patch on
the outside of each upper sleeve, where officers wear one.
The sleeve places come from her posed mesh: the outermost point of each upper arm, 4 to 6 cm below the shoulder joint,
lies at about (1755, 1030) and (300 to 350, 1030) in the picture, at 13 to 14 px per cm.

Run `python3 blender/staff_badges.py <rocketbox folder>` (plain Python with Pillow). It writes
data/people/staff_tex/Security_Female_01/f170_body_color.png, which build_staff_rocketbox.py loads in place of the source picture.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
AVATAR = "Security_Female_01"
PICTURE = "f170_body_color.tga"
OUT = ROOT / "data/people/staff_tex" / AVATAR / "f170_body_color.png"
FONT = ROOT / "data/fonts/Arimo-w700.ttf"
# Where each label lies in the 2048 picture (left, top, right, bottom; y from the top)
BACK = (870, 465, 1175, 565)
POCKET = (775, 955, 890, 1022)
ARMS = ((1755, 1045), (300, 1045))  # the middle of each shoulder patch, left arm then right
BRIGHT = 150  # a label's white is above this in every channel; the black cloth stays well under it
GRAIN = 20  # the weave copied into a filled place, at most this far from its blur, so a seam there adds no line
PATCH_W, PATCH_H = 128, 150  # px in the 2048 picture: about 9.5 x 11 cm on her sleeve, as large as the real patch
SS = 8  # drawn this many times larger, then shrunk, for smooth edges
NAVY = (20, 25, 44)


def label_parts(img: np.ndarray, box: tuple) -> tuple:
    """The label's frame and its letters as two masks over the whole picture, and the frame's tilt in degrees."""
    x0, y0, x1, y1 = box
    bright = (img[y0:y1, x0:x1].min(axis=2) > BRIGHT).astype(np.uint8) * 255
    mask = Image.fromarray(bright).copy()  # a copy: fromarray shares the array, and floodfill would not write
    ys, xs = np.nonzero(bright)
    left = int(xs.argmin())
    ImageDraw.floodfill(mask, (int(xs[left]), int(ys[left])), 128)  # the frame is one line round the letters
    m = np.asarray(mask)
    frame, letters = np.zeros(img.shape[:2], bool), np.zeros(img.shape[:2], bool)
    frame[y0:y1, x0:x1], letters[y0:y1, x0:x1] = m == 128, m == 255
    cols = np.nonzero(frame.any(axis=0))[0]
    mid = cols[len(cols) // 5:-len(cols) // 5]
    tops = np.array([np.nonzero(frame[:, c])[0].min() for c in mid])
    tilt = math.degrees(math.atan(np.polyfit(mid, tops, 1)[0]))  # + when the frame falls to the right
    return frame, letters, tilt


def grow(mask: np.ndarray, px: int) -> np.ndarray:
    img = Image.fromarray(mask.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(2 * px + 1))
    return np.asarray(img) > 0


def enclosed(mask: np.ndarray) -> np.ndarray:
    """`mask` with everything it closes round, such as a frame's inside."""
    ys, xs = np.nonzero(mask)
    y0, y1, x0, x1 = ys.min() - 1, ys.max() + 2, xs.min() - 1, xs.max() + 2
    crop = Image.fromarray(mask[y0:y1, x0:x1].astype(np.uint8) * 255).copy()
    ImageDraw.floodfill(crop, (0, 0), 100)  # the outside, reached from a corner
    out = mask.copy()
    out[y0:y1, x0:x1] = np.asarray(crop) != 100
    return out


def blur(a: np.ndarray, r: int) -> np.ndarray:
    """A box blur of radius r along both axes, twice."""
    for _ in range(2):
        for axis in (0, 1):
            pad = [(r + 1, r) if k == axis else (0, 0) for k in range(a.ndim)]
            c = np.cumsum(np.pad(a, pad, mode="edge"), axis=axis)
            n = c.shape[axis]
            a = (np.take(c, range(2 * r + 1, n), axis=axis) - np.take(c, range(0, n - 2 * r - 1), axis=axis)) / (2 * r + 1)
    return a


def erase(img: np.ndarray, mask: np.ndarray, grain_dy: int) -> np.ndarray:
    """The picture with `mask` filled with the tone of the dark cloth just round it, and the cloth's weave copied from
    plain cloth `grain_dy` px below (above when negative)."""
    ring = grow(mask, 8) & ~mask & (img.max(axis=2) < BRIGHT / 2)
    fill = np.median(img[ring], axis=0)
    weave = np.roll((img - blur(img, 2)).clip(-GRAIN, GRAIN), -grain_dy, axis=0)
    out = img.copy()
    out[mask] = fill + weave[mask]
    return out


def stamp(img: np.ndarray, art: Image.Image, centre: tuple, turn: float) -> np.ndarray:
    """`art` (RGBA) laid on the picture centred at `centre`, turned `turn` degrees clockwise."""
    art = art.rotate(-turn, resample=Image.BICUBIC, expand=True)
    base = Image.fromarray(img.clip(0, 255).astype(np.uint8))
    base.paste(art, (round(centre[0] - art.width / 2), round(centre[1] - art.height / 2)), art)
    return np.asarray(base).astype(np.float32)


def patch() -> Image.Image:
    """A plain dark patch with round corners. The real one carries the department's shield, which the game leaves out."""
    art = Image.new("RGBA", (PATCH_W * SS, PATCH_H * SS), (0, 0, 0, 0))
    ImageDraw.Draw(art).rounded_rectangle((0, 0, PATCH_W * SS - 1, PATCH_H * SS - 1), 10 * SS, fill=NAVY)
    return art.resize((PATCH_W, PATCH_H), Image.LANCZOS)


def word(text: str, height: int, width: int) -> Image.Image:
    """White capitals `height` px tall and `width` px wide, like the label's own block letters."""
    font = ImageFont.truetype(str(FONT), 200)
    x0, y0, x1, y1 = font.getbbox(text)
    art = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
    white = (236, 236, 236, 255)
    ImageDraw.Draw(art).text((-x0, -y0), text, font=font, fill=white, stroke_width=6, stroke_fill=white)  # heavier
    return art.resize((width, height), Image.LANCZOS)


def repaint(img: np.ndarray) -> np.ndarray:
    """The back label's SECURITY becomes POLICE (it lies upside down in the picture); the pocket label goes; the patches
    go on the sleeves."""
    _, letters, tilt = label_parts(img, BACK)
    ys, xs = np.nonzero(letters)
    img = erase(img, grow(letters, 3), -85)  # plain back above the label
    height = int(ys.max() - ys.min() + 1)
    img = stamp(img, word("POLICE", height, round(height * 5)), ((xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2), 180 + tilt)
    frame, letters, _ = label_parts(img, POCKET)
    img = erase(img, enclosed(grow(frame | letters, 3)), 70)  # plain cloth below the pocket
    for place in ARMS:
        img = stamp(img, patch(), place, 0)  # each sleeve island runs from shoulder (top) to cuff (bottom)
    return img


def check() -> None:
    """The erase fills a hole from around it."""
    img = np.full((40, 40, 3), 40.0)
    hole = np.zeros((40, 40), bool)
    hole[15:25, 15:25] = True
    img[hole] = 250
    assert abs(erase(img, hole, 0)[20, 20] - 40).max() < 1


def main() -> None:
    check()
    source = Path(sys.argv[1]) / "avatars" / AVATAR / PICTURE
    img = np.asarray(Image.open(source).convert("RGB")).astype(np.float32)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(repaint(img).clip(0, 255).astype(np.uint8)).save(OUT)
    print("staff_badges: wrote", OUT)


if __name__ == "__main__":
    main()
