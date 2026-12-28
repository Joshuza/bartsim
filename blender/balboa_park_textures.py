"""Textures for the Balboa Park station model (blender/build_station_balboa_park.py).

Run in plain Python 3 with numpy and Pillow (no Blender needed):
    python3 blender/balboa_park_textures.py
It writes images to data/stations/balboa_park/tex/ and the photo credits to
data/stations/balboa_park/sources.csv, which the simulator's credits panel lists.

Where each texture comes from (the method is in docs/station-modelling.md):
  [PHOTO]  openly licensed Wikimedia Commons photos of Balboa Park station, listed in PHOTOS,
           downloaded once into data/stations/balboa_park/photos/. Sharp and not colour graded.
  [FILM]   the cab film, read for the signs' wording and the LED boards' colour; nothing is cut from it.
  [DRAWN]  tiling patterns whose layout the photos show (brick pavers, stone floor tiles) with
           colours sampled from the photos, sign lettering set in Helvetica, and the adverts
           (station_posters_drawn.py).
  [SHARED] the tactile strip and door tile from the Montgomery textures (the same BART standard
           strip), credited to their photo.
"""
from __future__ import annotations

import csv
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import station_film as F  # noqa: E402
from balboa_dims import WALL_ACROSS, WALL_POSTERS, WALL_PX  # noqa: E402
import station_posters_drawn as P  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "stations" / "balboa_park"
TEX, PHOTO_DIR, REF = DATA / "tex", DATA / "photos", DATA / "ref"
SOURCES = DATA / "sources.csv"
HELVETICA = Path("/System/Library/Fonts/Helvetica.ttc")
IN = 0.0254


def log(*a: object) -> None:
    print("[balboa park textures]", *a, flush=True)


@dataclass(frozen=True)
class Photo:
    file: str
    page_url: str
    image_url: str
    author: str
    license: str
    used_for: str


COMMONS = "https://commons.wikimedia.org/wiki/File:"
THUMB = "https://upload.wikimedia.org/wikipedia/commons/thumb/"
PHOTOS = {
    "wall": Photo("Concrete_wall_detail_at_Balboa_Park_station,_March_2018.jpg",
                  COMMONS + "Concrete_wall_detail_at_Balboa_Park_station,_March_2018.JPG",
                  THUMB + "8/8f/Concrete_wall_detail_at_Balboa_Park_station%2C_March_2018.JPG/3840px-Concrete_wall_detail_at_Balboa_Park_station%2C_March_2018.JPG",
                  "Pi.1415926535", "CC BY-SA 3.0", "board-formed concrete of the trackway walls and pilasters"),
    "north": Photo("North_end_of_Balboa_Park_station_platform,_March_2018.jpg",
                   COMMONS + "North_end_of_Balboa_Park_station_platform,_March_2018.JPG",
                   THUMB + "9/9d/North_end_of_Balboa_Park_station_platform%2C_March_2018.JPG/3840px-North_end_of_Balboa_Park_station_platform%2C_March_2018.JPG",
                   "Pi.1415926535", "CC BY-SA 3.0", "red brick paver colours, layout of the open half (canopies, beams, upper walls)"),
    "bench": Photo("Balboa_Park_station_platform_with_bench,_March_2018.jpg",
                   COMMONS + "Balboa_Park_station_platform_with_bench,_March_2018.JPG",
                   THUMB + "b/ba/Balboa_Park_station_platform_with_bench%2C_March_2018.JPG/3840px-Balboa_Park_station_platform_with_bench%2C_March_2018.JPG",
                   "Pi.1415926535", "CC BY-SA 3.0", "stone floor colour under the deck, bench and column form"),
    "platform1": Photo("Balboa_Park_BART_station_platform_1.jpg", COMMONS + "Balboa_Park_BART_station_platform_1.JPG",
                       THUMB + "2/23/Balboa_Park_BART_station_platform_1.JPG/3840px-Balboa_Park_BART_station_platform_1.JPG",
                       "BrokenSphere", "CC BY 3.0", "symmetry of the island platform, ledges and sign positions (reference only)"),
    "platform2": Photo("Balboa_Park_BART_station_platform_2.jpg", COMMONS + "Balboa_Park_BART_station_platform_2.JPG",
                       THUMB + "1/11/Balboa_Park_BART_station_platform_2.JPG/3840px-Balboa_Park_BART_station_platform_2.JPG",
                       "BrokenSphere", "CC BY 3.0", "escalator and ceiling under the deck (reference only)"),
    "montgomery": Photo("Montgomery_BART_station_platform_1.JPG", COMMONS + "Montgomery_BART_station_platform_1.JPG",
                        "https://upload.wikimedia.org/wikipedia/commons/5/51/Montgomery_BART_station_platform_1.JPG",
                        "BrokenSphere", "CC BY-SA 3.0", "tactile strip and door tile (shared with the Montgomery model)"),
}


def photo(key: str) -> np.ndarray:
    """A photo from PHOTOS as float RGB, downloaded on first use. Downloads are only decoded as images."""
    p = PHOTOS[key]
    path = PHOTO_DIR / p.file
    if not path.exists():
        PHOTO_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.run(["curl", "-sSfL", "-A", "station-texture-study/1.0 (non-commercial)", "-o", str(path), p.image_url],
                       check=True, timeout=120)
    return F.read_image(path)


def write_sources() -> None:
    with SOURCES.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "page_url", "image_url", "author", "license", "used_for"])
        for p in PHOTOS.values():
            w.writerow([p.file, p.page_url, p.image_url, p.author, p.license, p.used_for])
        w.writerow(["tunnel_vision_full_2160p.mkv", "https://www.youtube.com/watch?v=3-Jrp6it9Ss", "", "Vincent Woo",
                    "used as reference (positions; sign wording); nothing cut from it", "Tunnel Vision cab film, frames 26716 to 27801"])


def median_colour(key: str, box: tuple[int, int, int, int]) -> np.ndarray:
    x0, y0, x1, y1 = box
    return np.median(photo(key)[y0:y1, x0:x1].reshape(-1, 3), 0)


# [PHOTO] sample boxes, in pixels of the 3840 px wide Commons copies
WALL_BOX = (20, 700, 380, 1560)  # plain wall left of the pilasters, seen square on: 0.75 m by 1.8 m at 480 px/m
BRICK_BOX = (1400, 2350, 2600, 2800)  # red pavers in the foreground of the north end photo
STONE_BOX = (500, 2300, 1300, 2800)  # pale stone floor beside the bench
CONCRETE_ALBEDO = 0.45  # [GUESS] weathered grey concrete; the photo's exposure gives no absolute value


def concrete_texture() -> None:
    """[PHOTO] board-formed concrete: the plain wall at the left of the wall photo, where the camera
    looks at it square on (its pitting and board lines keep their shape), its slow lighting divided
    out (delight) and its edges cross-faded so it wraps (tileable). The build script lays it
    CONCRETE_TILE metres across; the pilasters' width in the photo gives the 480 px/m scale."""
    crop = photo("wall")[WALL_BOX[1]:WALL_BOX[3], WALL_BOX[0]:WALL_BOX[2]]
    # [CABCAM] 2025 eastbound at Balboa Park (113.5 s): the trackway wall reads 1 : 1.05 : 1.09 under the
    # overcast sky, cool grey, where the photo's warm hue (1 : 0.96 : 0.87) rendered tan.
    # The sky adds its own blue, so the texture is neutral grey: only the photo's pattern is kept.
    colour = np.full(3, CONCRETE_ALBEDO)
    flat = F.delight(crop, 60, tuple(colour), clip=(0.75, 1.3))
    F.write_image(F.tileable(flat, 0.2), TEX / "concrete.jpg", 90)
    log("concrete colour", colour.round(3))


def pavers(px_per_m: int = 400) -> np.ndarray:
    """[DRAWN] the red brick pavers of the open half: 8 x 4 in bricks [GUESS, the standard paver]
    in running bond with the long side across the track, as the slow frames show (027110), in the
    colours of the north end photo. The tile is 4 bricks across the track by 8 rows along it."""
    from PIL import Image, ImageDraw
    px = photo("north")[BRICK_BOX[1]:BRICK_BOX[3], BRICK_BOX[0]:BRICK_BOX[2]].reshape(-1, 3)
    brick, joint = np.median(px, 0), np.percentile(px, 10, axis=0) * 0.85
    bw, bh = 8 * IN, 4 * IN
    w, h = round(4 * bw * px_per_m), round(8 * bh * px_per_m)  # image x along the track, y across it
    img = Image.new("RGB", (h, w), tuple(int(c * 255) for c in joint))
    draw = ImageDraw.Draw(img)
    rng = np.random.default_rng(11)
    for row in range(8):  # a row runs across the track; rows follow each other along it
        for k in range(-1, 5):
            off = (row % 2) * 0.5
            y0, y1 = (k + off) * bw * px_per_m, (k + off + 1) * bw * px_per_m
            x0, x1 = row * bh * px_per_m, (row + 1) * bh * px_per_m
            col = np.clip(brick * rng.normal(1.0, 0.06), 0, 1)
            for dy in (-w, 0, w):
                draw.rectangle([x0 + 2, y0 + 2 + dy, x1 - 2, y1 - 2 + dy], fill=tuple(int(c * 255) for c in col))
    return np.asarray(img, np.float32) / 255


def stone_floor(px_per_m: int = 256) -> np.ndarray:
    """[DRAWN] the pale stone floor under the deck: 2 ft square tiles [GUESS from the photo] with
    the photo's colour and a soft mottle."""
    colour = median_colour("bench", STONE_BOX)
    colour = colour / colour.mean() * 0.62  # [GUESS] pale stone; the photo is lit by warm lamps, so its hue is softened
    colour = 0.5 * colour + 0.5 * colour.mean()
    n = round(4 * 24 * IN * px_per_m)
    rng = np.random.default_rng(5)
    g = rng.random((8, 8))
    mottle = np.kron(g, np.ones((n // 8 + 1, n // 8 + 1)))[:n, :n]
    mottle = F.box_blur(mottle, 12)
    img = np.ones((n, n, 3), np.float32) * colour * (0.93 + 0.12 * mottle)[..., None]
    step = n // 4
    img[::step] *= 0.75
    img[:, ::step] *= 0.75
    return img


def text_panel(lines: list[tuple[str, int, tuple[int, int, int]]], size: tuple[int, int], bg: tuple[int, int, int],
               band: tuple[int, int, tuple[int, int, int]] | None = None) -> np.ndarray:
    """[DRAWN] a sign: centred lines of (text, pixel height, colour) on a coloured panel."""
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", size, bg)
    draw = ImageDraw.Draw(img)
    if band:
        draw.rectangle([0, band[0], size[0], band[1]], fill=band[2])
    y = 0
    total = sum(h * 1.3 for _, h, _ in lines)
    y = (size[1] - total) / 2
    for text, h, col in lines:
        font = ImageFont.truetype(str(HELVETICA), h)
        draw.text((size[0] / 2, y + h * 0.65), text, fill=col, font=font, anchor="mm")
        y += h * 1.3
    return np.asarray(img, np.float32) / 255


def sign_textures() -> None:
    """[DRAWN] wording read in the film: "Balboa Park" on the trackway wall (0:18:47), the red
    emergency exit sign over the end stair (frame 27110), the gate sign (frame 27300)."""
    F.write_image(text_panel([("Balboa Park", 120, (20, 30, 40))], (760, 180), (240, 240, 236)), TEX / "name_sign.png")
    F.write_image(text_panel([("EXIT   Emergency Exit Only", 56, (250, 250, 250))], (700, 100), (190, 20, 30)), TEX / "exit_sign.png")
    danger = text_panel([("ELECTRIC THIRD RAIL", 34, (200, 20, 20)), ("DO NOT ENTER", 34, (200, 20, 20))], (420, 200), (244, 244, 240))
    F.write_image(np.concatenate([text_panel([("DANGER", 70, (255, 255, 255))], (420, 100), (200, 20, 25)), danger]), TEX / "danger.png")
    led = np.zeros((64, 512, 3), np.float32)
    led[16:30, 40:300] = (1.0, 0.12, 0.05)  # [FILM] red LED lines too small to read: drawn as bars, not invented words
    led[38:48, 40:420] = (1.0, 0.12, 0.05)
    F.write_image(led, TEX / "led.png")


def advert_texture() -> None:
    """[DRAWN] invented posters (station_posters_drawn.py): four upright ones for the concourse's cases, sixteen for the trackway walls."""
    F.write_image(P.row(0, 4, 1020, 306, gap=10), TEX / "ads.jpg", 90)
    wall = [P.poster(k, *WALL_PX) for k in range(WALL_POSTERS)]
    F.write_image(np.vstack([np.hstack(wall[k:k + WALL_ACROSS]) for k in range(0, WALL_POSTERS, WALL_ACROSS)]), TEX / "wall_posters.jpg", 88)


def notices_texture() -> None:
    """The notices on the slate blue sheets of the trackway walls: a yellow picture notice, two that say NO beside a crossed
    circle, and below them a page in a blue holder. The films do not show the small print, so it is drawn as grey bars."""
    from PIL import Image, ImageDraw, ImageFont
    w, h = 1024, 640
    img = Image.new("RGB", (w, h), (56, 72, 98))
    d = ImageDraw.Draw(img)
    row = int(h * 0.45)
    font = ImageFont.truetype(str(HELVETICA), 100)
    for (c0, c1), paper, ink in (((0.0, 0.29), (226, 206, 92), (38, 38, 30)), ((0.355, 0.645), (236, 170, 88), (186, 44, 26)),
                                 ((0.71, 1.0), (226, 186, 176), (170, 40, 40))):
        a, b = round(c0 * w), round(c1 * w)
        d.rectangle((a, 0, b, row), fill=(232, 230, 220))
        d.rectangle((a + 10, 10, b - 10, row - 10), fill=paper)
        if c0 == 0.0:  # dark figures and a bag over a strip of orange
            d.ellipse((a + 52, 26, a + 102, 78), fill=ink)
            d.rounded_rectangle((a + 32, 84, a + 122, 156), 26, fill=ink)
            d.rectangle((a + 150, 30, a + 164, 214), fill=(120, 120, 60))
            d.ellipse((a + 86, 164, a + 104, 182), fill=ink)
            d.rectangle((a + 84, 184, a + 106, 222), fill=ink)
            d.rounded_rectangle((a + 184, 160, a + 246, 222), 10, fill=ink)
            d.rectangle((a + 10, 232, b - 10, row - 10), fill=(214, 128, 56))
            continue
        d.text((a + 22, 80), "NO", font=font, fill=ink, anchor="lm")
        d.ellipse((a + 176, 34, a + 268, 126), outline=ink, width=12)
        d.line((a + 192, 50, a + 252, 110), fill=ink, width=11)
        d.rectangle((a + 26, 156, b - 26, 176), fill=ink)
        for y in (196, 218, 240):
            d.rectangle((a + 26, y, b - (26 if y < 240 else 90), y + 8), fill=(110, 92, 70))
    top = h // 2
    d.rectangle((0, top, w - 1, h - 1), outline=(30, 40, 58), width=8)
    d.rectangle((350, top + 30, 660, h - 12), fill=(236, 236, 230))
    for y in range(top + 60, h - 40, 26):
        d.rectangle((384, y, 626 if (y // 26) % 4 else 540, y + 7), fill=(120, 120, 120))
    img.save(TEX / "wall_notices.png")


def main() -> None:
    TEX.mkdir(parents=True, exist_ok=True)
    concrete_texture()
    notices_texture()
    F.write_image(pavers(), TEX / "pavers.jpg", 90)
    F.write_image(stone_floor(), TEX / "stone.jpg", 90)
    sign_textures()
    advert_texture()
    write_sources()
    log("textures in", TEX, "credits in", SOURCES)


if __name__ == "__main__":
    main()
