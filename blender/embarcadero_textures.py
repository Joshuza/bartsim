"""Textures for the Embarcadero station model (blender/build_station_embarcadero.py).

Run in plain Python 3 with numpy and Pillow (no Blender needed):
    python3 blender/embarcadero_textures.py
It writes images to data/stations/embarcadero/tex/ and the photo credits to
data/stations/embarcadero/sources.csv, which the simulator's credits panel lists.

Where each texture comes from (the method is in docs/station-modelling.md):
  [PHOTO]  openly licensed Wikimedia Commons photos of Embarcadero station, listed in PHOTOS and
           downloaded once into data/stations/embarcadero/photos/ (only ever decoded as images).
           Sharp and not colour graded, so they give the true colours and surfaces.
  [DRAWN]  patterns and lettering whose layout the photos show, in colours sampled from them.
  [SHARED] the ceiling slats and bore lining made for Montgomery St.
  The relief wall, floor, granite, tactile strip and headwall are drawn by proc_market_street.py instead.

Colours are kept as photographed. The film's teal and orange grade is not copied into the
textures: the simulator applies it to the whole frame as a colour lookup table.
"""
from __future__ import annotations

import csv
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_station_embarcadero as B  # noqa: E402  (layout constants and film timing)
import station_film as F  # noqa: E402
from station_film import noise  # noqa: E402
import station_map_drawn  # noqa: E402
import station_posters_drawn as P  # noqa: E402

PHOTO_DIR = B.DATA / "photos"
SOURCES = B.DATA / "sources.csv"
MONTGOMERY_TEX = B.ROOT / "data" / "stations" / "montgomery" / "tex"
HELVETICA = Path("/System/Library/Fonts/Helvetica.ttc")
SAFETY_FONT = Path(__file__).resolve().parents[1] / "data" / "fonts" / "OpenSans-w700-100.ttf"  # safety and warning signs


def log(*a: object) -> None:
    print("[embarcadero textures]", *a, flush=True)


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
    "relief": Photo("Circle_reliefs_on_BART_platform_at_Embarcadero_station,_September_2019.JPG",
                    COMMONS + "Circle_reliefs_on_BART_platform_at_Embarcadero_station,_September_2019.JPG",
                    UPLOAD + "e/e0/Circle_reliefs_on_BART_platform_at_Embarcadero_station%2C_September_2019.JPG",
                    "Pi.1415926535 (photo); William Mitchell (artwork)", "Public domain",
                    "the circle relief wall, its colour, the station name signs, ceiling and base colours"),
    "pigeon": Photo("APigeonWaitingForATrainAtEmbarcaderoStation.jpg", COMMONS + "APigeonWaitingForATrainAtEmbarcaderoStation.jpg",
                    UPLOAD + "d/d4/APigeonWaitingForATrainAtEmbarcaderoStation.jpg", "Goodshoped35110s", "Public domain",
                    "white marble floor, black grille band beside the tactile strip"),
    "april": Photo("BART_platform_at_Embarcadero_station,_April_2016.jpg", COMMONS + "BART_platform_at_Embarcadero_station,_April_2016.jpg",
                   UPLOAD + "b/b7/BART_platform_at_Embarcadero_station%2C_April_2016.jpg", "Kace Rodriguez", "CC0",
                   "marble floor squares (brightness detail), the kiosk bench, island beams"),
    "platform": Photo("SFO_Millbrae_train_at_Embarcadero_station,_July_2020.JPG",
                      COMMONS + "SFO_Millbrae_train_at_Embarcadero_station,_July_2020.JPG",
                      UPLOAD + "7/7b/SFO_Millbrae_train_at_Embarcadero_station%2C_July_2020.JPG", "Pi.1415926535", "CC BY-SA 3.0",
                      "island layout: marble squares, kiosk with round bench, ceiling beams and their colour, signs"),
    "tube": Photo("Transbay_tube_east_tube_from_Embarcadero_station.jpg", COMMONS + "Transbay_tube_east_tube_from_Embarcadero_station.jpg",
                  UPLOAD + "c/cf/Transbay_tube_east_tube_from_Embarcadero_station.jpg", "Evan0512", "CC BY 4.0",
                  "granite end wall, the wording of its DANGER and WARNING signs, cast-iron rings and orange headwall colours"),
    "montgomery": Photo("Montgomery_BART_station_platform_1.JPG", COMMONS + "Montgomery_BART_station_platform_1.JPG",
                        UPLOAD + "5/51/Montgomery_BART_station_platform_1.JPG", "BrokenSphere", "CC BY-SA 3.0",
                        "tactile strip and door tile (shared with Montgomery St)"),
}


def photo(key: str) -> np.ndarray:
    """A photo from PHOTOS as float RGB, downloaded on first use (the Montgomery one lives there)."""
    p = PHOTOS[key]
    path = (B.ROOT / "data" / "stations" / "montgomery" / "photos" if key == "montgomery" else PHOTO_DIR) / p.file
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        # curl rather than urllib: python.org builds on macOS often lack the root certificates
        subprocess.run(["curl", "-sSfL", "-A", "station-texture-study/1.0 (non-commercial)", "-o", str(path), p.image_url],
                       check=True, timeout=120)
        log("downloaded", p.file)
    return F.read_image(path)


def write_sources() -> None:
    with SOURCES.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "page_url", "image_url", "author", "license", "used_for"])
        for p in PHOTOS.values():
            w.writerow([p.file, p.page_url, p.image_url, p.author, p.license, p.used_for])


def colour_at(key: str, box: tuple[float, float, float, float], scale: float = 1.0) -> np.ndarray:
    """Median colour of a pixel box (x0, y0, x1, y1), given at 1/scale of the photo's size."""
    x0, y0, x1, y1 = (round(v * scale) for v in box)
    return np.median(photo(key)[y0:y1, x0:x1].reshape(-1, 3), 0)


# ================================================================ photo textures


RELIEF_SCALE = 3.24  # the 1600 px copy the colour boxes were read on, against the original


TUBE_SCALE = 2.52  # the 1600 px copy of the Transbay photo its colour boxes were read on
SIGN_RED, SIGN_NAVY, SIGN_CREAM = (196, 40, 30), (28, 30, 58), (232, 232, 216)  # as the Transbay photo shows them


def sign_textures() -> None:
    """[DRAWN] the DANGER and WARNING signs on the granite end wall, worded and laid out as in the Transbay
    photo. Each line is (text, left to right width, centre height), both as a share of the sign."""
    from PIL import Image, ImageDraw
    danger = Image.new("RGB", (800, 600), SIGN_CREAM)
    draw = ImageDraw.Draw(danger)
    draw.rectangle((16, 40, 784, 280), fill=SIGN_NAVY)
    draw.rounded_rectangle((30, 46, 770, 274), 114, fill=SIGN_CREAM)
    draw.rounded_rectangle((46, 62, 754, 258), 98, fill=SIGN_RED)
    sign_lines(danger, [("DANGER", 0.66, 0.265, SIGN_CREAM, 0.27), ("ELECTRIC", 0.75, 0.57, SIGN_RED, 0.17),
                        ("3RD RAIL", 0.75, 0.75, SIGN_RED, 0.16), ("DO NOT ENTER", 0.92, 0.92, SIGN_RED, 0.12)])
    danger.save(B.TEX / "danger_sign.jpg", quality=92)
    warning = Image.new("RGB", (400, 540), SIGN_CREAM)
    ImageDraw.Draw(warning).rounded_rectangle((6, 6, 394, 534), 40, outline=SIGN_RED, width=8)
    body = [("INTRUSION ALARMS", 0.47), ("AND CCTV CAMERAS", 0.54), ("ARE INSTALLED", 0.61), ("BEYOND THIS POINT", 0.68),
            ("DO NOT ENTER", 0.78), ("WITHOUT", 0.84), ("AUTHORIZATION", 0.90)]
    sign_lines(warning, [("BART", 0.30, 0.16, SIGN_NAVY, 0.09), ("WARNING", 0.74, 0.32, SIGN_RED, 0.08)]
               + [(text, 0.044 * len(text), at, SIGN_RED, 0.04) for text, at in body])
    warning.save(B.TEX / "warning_sign.jpg", quality=92)


def sign_lines(img, lines) -> None:
    """Centre each (text, width, centre height, colour, capital height) on img, sizes as shares of it."""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(str(SAFETY_FONT), 200)
    for text, wide, at, colour, tall in lines:
        x0, y0, x1, y1 = font.getbbox(text)
        mask = Image.new("L", (x1 - x0, y1 - y0))
        ImageDraw.Draw(mask).text((-x0, -y0), text, fill=255, font=font)
        mask = mask.resize((round(wide * img.width), round(tall * img.height)), Image.LANCZOS)
        img.paste(colour, ((img.width - mask.width) // 2, round(at * img.height - mask.height / 2)), mask)


# ================================================================ film textures


MAP_DIM = np.array([0.196, 0.193, 0.205])  # the system map's share of its drawn brightness in the ads atlas, judged in the game


def advert_atlas() -> None:
    """[DRAWN] every invented poster in its own atlas slot (B.poster_uv; station_posters_drawn.py)."""
    atlas = np.zeros((B.ATLAS, B.ATLAS, 3), np.float32)
    w, h = B.POSTER_PX
    for i, _ in enumerate(B.posters()):
        x, y = (i % 8) * B.SLOT_W, (i // 8) * B.SLOT_H
        atlas[y:y + h, x:x + w] = P.poster(i, w, h)
    x, y, w, h = B.MAP_PX
    # [FILM] inSEIb5rKSc 49.5 s: the map case is a pale sheet about as bright as the wall (0.67 of it in scene light), ours read
    # 3.4 times the wall and pulled the eye from the train: its picture is darkened in linear light, then back to sRGB
    lin = F.srgb_to_linear(station_map_drawn.system_map(w, h)) * MAP_DIM
    atlas[y:y + h, x:x + w] = np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * lin ** (1 / 2.4) - 0.055)
    F.write_image(atlas, B.TEX / "ads.jpg", 90)


# ================================================================ drawn textures

def notice_texture() -> None:
    """[DRAWN] the white notice on the end wall, a 0.67 by 0.78 m sheet: a red "988" (the crisis line, legible
    in frame 46520). The smaller wording is not legible there, so the other three lines are ours."""
    from PIL import Image, ImageDraw, ImageFont
    ink, red, scale = (34, 36, 40), (190, 30, 30), 4
    img = Image.new("RGB", (300 * scale, 349 * scale), (238, 238, 234))
    draw = ImageDraw.Draw(img)
    for words, y, size, colour in (("In a crisis?", 56, 42, ink), ("Call or text", 116, 36, ink),
                                   ("988", 206, 96, red), ("Any hour, free", 298, 33, ink)):
        font = ImageFont.truetype(str(SAFETY_FONT), size * scale)
        draw.text((150 * scale, y * scale), words, fill=colour, font=font, anchor="mm")
    img.resize((600, 698), Image.LANCZOS).save(B.TEX / "notice_988.png")


def concrete_textures() -> None:
    """[DRAWN] tiling concrete-like noise in each colour of B.CONCRETES (the colours are sourced there)."""
    n = 256
    grain = 0.75 + 0.4 * noise(n, n, 6, 4) * noise(n, n, 17, 5) + 0.1 * noise(n, n, 40, 6)
    for key, colour in B.CONCRETES.items():
        F.write_image(grain[..., None] * np.asarray(colour, np.float32), B.TEX / f"concrete_{key}.png")


def shared_textures() -> None:
    """[SHARED] the slats and bore lining made for Montgomery St."""
    for name in ("slats.png", "liner.png"):
        shutil.copyfile(MONTGOMERY_TEX / name, B.TEX / name)


def photo_colours() -> dict[str, tuple[float, float, float]]:
    """Colours the build uses for plain materials, measured in the photos (printed, to check against B)."""
    return {"wall": tuple(colour_at("relief", (400, 600, 600, 800), RELIEF_SCALE).round(3)),
            "ribs": tuple(colour_at("relief", (700, 250, 900, 300), RELIEF_SCALE).round(3)),
            "base": tuple(colour_at("relief", (400, 1080, 700, 1100), RELIEF_SCALE).round(3)),
            "floor": tuple(colour_at("platform", (700, 900, 1000, 1000), 3.24).round(3)),
            "island": tuple(colour_at("platform", (400, 100, 1200, 130), 3.24).round(3)),
            "iron": tuple(colour_at("tube", (930, 250, 1000, 330), TUBE_SCALE).round(3)),
            "orange": tuple(colour_at("tube", (790, 380, 840, 500), TUBE_SCALE).round(3))}


def main() -> None:
    B.TEX.mkdir(parents=True, exist_ok=True)
    log("photo colours:", photo_colours())
    shared_textures()
    concrete_textures()
    sign_textures()
    notice_texture()
    advert_atlas()
    write_sources()
    log("textures in", B.TEX, "credits in", SOURCES)


if __name__ == "__main__":
    main()
