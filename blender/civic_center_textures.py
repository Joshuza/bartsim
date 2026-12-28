"""Textures for the Civic Center / UN Plaza station model (blender/build_station_civic_center.py).

Run in plain Python 3 with numpy and Pillow (no Blender needed):
    python3 blender/civic_center_textures.py
It writes images to data/stations/civic_center/tex/ and the photo credits to
data/stations/civic_center/sources.csv.

Where each texture comes from (the same order of preference as Montgomery St):
  [PHOTO]  openly licensed photos from Wikimedia Commons, listed in PHOTOS. The January 2026 photo
           (8129 px wide, neutral white balance) gives the plain colours.
  [DRAWN]  the adverts: invented posters (station_posters_drawn.py), since no photo pixels ship.
  [DRAWN]  slatted ceiling, grey brick, sign faces, tiling detail, in the photos' colours.
  Walls, floors, concrete and the tactile strip are drawn by proc_market_street.py instead.

Colours are kept as photographed; the simulator applies the film's grade to the whole frame.
"""
from __future__ import annotations

import csv
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_station_civic_center as B  # noqa: E402
import station_film as F  # noqa: E402
import station_map_drawn  # noqa: E402
import station_posters_drawn as P  # noqa: E402

PHOTO_DIR = B.DATA / "photos"
SOURCES = B.DATA / "sources.csv"


def log(*a: object) -> None:
    print("[civic center textures]", *a, flush=True)


@dataclass(frozen=True)
class Photo:
    file: str
    page_url: str
    image_url: str
    author: str
    license: str
    used_for: str


COMMONS = "https://commons.wikimedia.org/wiki/File:"
UPLOAD = "https://upload.wikimedia.org/wikipedia/commons/"
PHOTOS = {
    "2026": Photo("BART_Yellow_Line_train_approaching_Civic_Center_January_2026.jpg",
                  COMMONS + "BART_Yellow_Line_train_approaching_Civic_Center_January_2026.jpg",
                  UPLOAD + "3/36/BART_Yellow_Line_train_approaching_Civic_Center_January_2026.jpg", "4300streetcar", "CC BY 4.0",
                  "marble floor; colours of the wall, band, beams, brick and columns; beams over the track, conduits, end room, bore portal"),
    "2017": Photo("Civic_Center_-_UN_Plaza_Station_1_2017-04-03.jpg", COMMONS + "Civic_Center_-_UN_Plaza_Station_1_2017-04-03.jpg",
                  UPLOAD + "1/1f/Civic_Center_-_UN_Plaza_Station_1_2017-04-03.jpg", "FASTILY", "CC BY-SA 4.0",
                  "tactile strip and door tile; the slatted ceiling and its lights; marble slab joints"),
    "2018": Photo("San_Francisco_Civic_Center_BART_with_new_electrical_insulators.jpg",
                  COMMONS + "San_Francisco_Civic_Center_BART_with_new_electrical_insulators.jpg",
                  UPLOAD + "f/f5/San_Francisco_Civic_Center_BART_with_new_electrical_insulators.jpg", "Dreamyshade", "CC BY-SA 4.0",
                  "wall panels, raised station lettering and the band (reference)"),
    "2018b": Photo("BART_train_at_Civic_Center_station,_May_2018.jpg", COMMONS + "BART_train_at_Civic_Center_station,_May_2018.jpg",
                   UPLOAD + "4/45/BART_train_at_Civic_Center_station%2C_May_2018.jpg", "Pi.1415926535", "CC BY-SA 3.0",
                   "one row of black square columns down the middle of the platform (reference)"),
    "plan": Photo("Civic Center Station, Platform Plans and Longitudinal Section (1967)",
                  "https://www.flickr.com/photos/24431382@N03/6074341081",
                  "https://live.staticflickr.com/6082/6074341081_08829c0f74_b.jpg", "Eric Fischer (scan of the 1966 BART drawing)",
                  "CC BY 2.0", "stairs and escalators down the middle of the platform (reference only)"),
}


def photo(key: str, reduce: int = 1) -> np.ndarray:
    """A photo from PHOTOS as float RGB (optionally shrunk by an integer factor), downloaded on
    first use. Downloads are only decoded as images; EXIF rotation is not applied, so pixel
    positions below are in the file's stored orientation."""
    p = PHOTOS[key]
    path = PHOTO_DIR / p.file
    if not path.exists():
        PHOTO_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.run(["curl", "-sSfL", "-A", "station-texture-study/1.0 (non-commercial)", "-o", str(path), p.image_url],
                       check=True, timeout=300)
        log("downloaded", p.file)
    if reduce == 1:
        return F.read_image(path)
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None  # the 2026 photo is 44 megapixels, from a known source
    return np.asarray(Image.open(path).convert("RGB").reduce(reduce), np.float32) / 255


def write_sources() -> None:
    with SOURCES.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "page_url", "image_url", "author", "license", "used_for"])
        for p in PHOTOS.values():
            w.writerow([p.file, p.page_url, p.image_url, p.author, p.license, p.used_for])


# [CABCAM] the panels, measured against the 2025 eastbound stopped frame (168.6 s) through the
# sim's film grade. A neutral grey 15% darker than the photo still read 212 against the film's 168, and
# cream, because the grade's highlight shoulder squeezes a bright wall together and the baked lamps are
# warm. WALL_DIMMING brings the wall to the film's brightness relative to the rest of the frame, and
# WALL_WHITE_BALANCE cancels the lamps' warmth, as the Cab Cam's own white balance does.
WALL_DIMMING = 0.67
WALL_WHITE_BALANCE = np.array([0.97, 0.985, 1.04])


def advert_atlas() -> None:
    """[DRAWN] each advert frame's two invented posters in its own slot (B.ad_uv; station_posters_drawn.py), and under
    them the map cases' two sheets: the system map and the blue and white emblem [PHOTO 2026]."""
    atlas = np.zeros((B.ATLAS, B.ATLAS, 3), np.float32)
    w, h = B.SLOT_W - 8, B.SLOT_H - 70
    for n, _ in enumerate(B.ADS):
        x, y = (n % 3) * B.SLOT_W, (n // 3) * B.SLOT_H
        atlas[y:y + h, x:x + w] = P.row(2 * n, 2, w, h, gap=8)
    x, y, w, h = B.MAP_PX
    atlas[y:y + h, x:x + w] = station_map_drawn.system_map(w, h)
    x, y, w, h = B.EMBLEM_PX
    across, down = np.abs(np.linspace(-1, 1, w))[None, :], np.abs(np.linspace(-1, 1, h))[:, None]
    sides = (across > down + 0.12)[..., None]  # a blue triangle at each side, meeting near the middle
    atlas[y:y + h, x:x + w] = np.where(sides, np.float32([0.05, 0.25, 0.60]), np.float32([0.86, 0.88, 0.88]))
    F.write_image(atlas, B.TEX / "ads.jpg", 90)


def slatted_ceiling() -> None:
    """[DRAWN] one panel long and one slot (B.SLOT_PITCH) wide: a pale board with a dark slot along the track that stops
    short of both ends, as in the Cab Cam's stop frame at 189.8 s."""
    slat = np.ones((64, 256, 3), np.float32) * np.float32([0.78, 0.78, 0.75])
    slat[23:41, 12:244] *= 0.10
    F.write_image(slat, B.TEX / "slats.png")


def drawn_textures(c: dict) -> None:
    """[DRAWN] slatted ceiling, grey brick, the small arrow sign and tiling detail."""
    slatted_ceiling()
    from PIL import Image, ImageDraw
    bw, bh, joint = 64, 22, 3  # [PHOTO 2026] glazed grey brick in running bond, 8 x 2.7 in
    brick = Image.new("RGB", (bw * 4, (bh + joint) * 4), tuple(int(v * 255 * 0.7) for v in c["brick"]))
    d = ImageDraw.Draw(brick)
    rng = np.random.default_rng(3)
    for row in range(4):
        for col in range(-1, 5):
            x = col * bw + (row % 2) * bw // 2
            k = rng.normal(1.0, 0.05)  # one shade per brick, the same for all three channels
            shade = tuple(int(np.clip(v * k, 0, 1) * 255) for v in c["brick"])
            d.rectangle([x + joint, row * (bh + joint) + joint, x + bw - 1, (row + 1) * (bh + joint) - 1], fill=shade)
    brick.save(B.TEX / "brick.png")
    sign = np.ones((96, 180, 3), np.float32) * 0.93  # "5 CARS" and an arrow in red [PHOTO 2017]
    sign[20:40, 20:110] = (0.75, 0.10, 0.08)
    sign[52:72, 20:110] = (0.75, 0.10, 0.08)
    for i in range(30):
        sign[48 - i: 48 + i, 125 + i: 127 + i] = 0.1
    F.write_image(sign, B.TEX / "arrow_sign.png")
    n = 256
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    streak = 0.42 + 0.3 * np.cos(ang - 2.4) ** 8 + 0.2 * np.cos(ang - 4.0) ** 20  # brushed stainless catching two lamps
    F.write_image(np.repeat(streak[None, :, None] * np.ones(3), 8, 0), B.TEX / "steel.png")
    liner = np.ones((64, 64, 3), np.float32) * (0.8 + 0.3 * F.noise(64, 64, 9, 8))[..., None]
    liner[:, :5] *= 1.6
    F.write_image(np.clip(liner * 0.52, 0, 1), B.TEX / "liner.png")  # the kit's lining is a dark grey, about 0.2


def photo_colours() -> dict[str, np.ndarray]:
    """Colours (sRGB) measured in the 2026 photo at a quarter size, away from reflections."""
    img = photo("2026", 4)
    boxes = {"panel": (145, 653, 261, 813), "brick": (1225, 475, 1350, 700)}
    return {k: np.median(img[y0:y1, x0:x1].reshape(-1, 3), 0) for k, (x0, y0, x1, y1) in boxes.items()}


def main() -> None:
    B.TEX.mkdir(parents=True, exist_ok=True)
    c = photo_colours()
    log("photo colours (sRGB):", {k: tuple(np.round(v, 3)) for k, v in c.items()})
    drawn_textures(c)
    advert_atlas()
    write_sources()
    log("textures in", B.TEX, "credits in", SOURCES)


if __name__ == "__main__":
    main()
