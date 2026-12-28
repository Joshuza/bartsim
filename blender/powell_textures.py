"""Textures for the Powell St station model (blender/build_station_powell.py).

Run in plain Python 3 with numpy and Pillow (no Blender needed):
    python3 blender/powell_textures.py
It writes images to data/stations/powell/tex/ and the photo credits to
data/stations/powell/sources.csv. The build script loads the images from there.

Where each texture comes from (the same order of preference as Montgomery St):
  [PHOTO]  openly licensed photos of the station from Wikimedia Commons, listed in PHOTOS,
           downloaded once into data/stations/powell/photos/. The December 2023 photo has a
           neutral white balance (its white wall measures grey), so plain colours come from it.
  [DRAWN]  the adverts: invented posters (station_posters_drawn.py), since no photo pixels ship.
  [DRAWN]  patterns whose layout is known (hexagonal tile, slats) in colours
           from the photos.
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
import build_station_powell as B  # noqa: E402  (layout constants and film timing)
import station_film as F  # noqa: E402
import station_map_drawn  # noqa: E402
import station_posters_drawn as P  # noqa: E402

PHOTO_DIR = B.DATA / "photos"
SOURCES = B.DATA / "sources.csv"


def log(*a: object) -> None:
    print("[powell textures]", *a, flush=True)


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
    "2023": Photo("BART_trains_at_Powell_Street_station,_December_2023.jpg",
                  COMMONS + "BART_trains_at_Powell_Street_station,_December_2023.jpg",
                  UPLOAD + "f/f1/BART_trains_at_Powell_Street_station%2C_December_2023.jpg", "Taavi Väänänen", "CC BY-SA 4.0",
                  "colours of the wall, orange band, dado, track ceiling, coffers, brick floor and round benches; column and bench form"),
    "2017": Photo("BART_platform_at_Powell_Street_station,_September_2017.JPG",
                  COMMONS + "BART_platform_at_Powell_Street_station,_September_2017.JPG",
                  UPLOAD + "0/08/BART_platform_at_Powell_Street_station%2C_September_2017.JPG", "Pi.1415926535", "CC BY-SA 3.0",
                  "tactile strip and door tile; two pairs of conduits along the orange band; escalators beside a stair"),
    "2010": Photo("Powell_St._Station_BART_platform_1.JPG", COMMONS + "Powell_St._Station_BART_platform_1.JPG",
                  UPLOAD + "0/0f/Powell_St._Station_BART_platform_1.JPG", "BrokenSphere", "CC BY 3.0",
                  "advert frames, wall panel joints and dado height (reference only, before the orange band)"),
    "plan": Photo("Powell Street Station, Mezzanine and Platform Plans and Longitudinal Section (1967)",
                  "https://www.flickr.com/photos/24431382@N03/6074340931",
                  "https://live.staticflickr.com/6205/6074340931_7a05c1ca88_b.jpg", "Eric Fischer (scan of the 1966 BART drawing)",
                  "CC BY 2.0", "order of stairs and escalators on the platform (reference only)"),
}


def photo(key: str) -> np.ndarray:
    """A photo from PHOTOS as float RGB, downloaded on first use. Downloads are only decoded as images."""
    p = PHOTOS[key]
    path = PHOTO_DIR / p.file
    if not path.exists():
        PHOTO_DIR.mkdir(parents=True, exist_ok=True)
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


def median(key: str, box: tuple[int, int, int, int]) -> np.ndarray:
    x0, y0, x1, y1 = box
    return np.median(photo(key)[y0:y1, x0:x1].reshape(-1, 3), 0)


# [PHOTO] sample boxes (x0, y0, x1, y1) in the full-size photos, away from reflections and signs
SLAT_COOL = np.array([0.814, 0.856, 0.945], np.float32)  # the slats' colour after: cooler and darker, judged in the game
BOXES_2023 = {"wall": (7, 497, 66, 878), "band": (219, 439, 366, 476), "slats": (73, 73, 439, 293),
              "brick": (878, 1097, 1755, 1536), "dado": (0, 922, 146, 1024), "bench": (1850, 950, 2040, 1050)}
BRICK_2017 = (300, 2700, 1500, 3200)


def photo_colours() -> dict[str, np.ndarray]:
    """Plain colours (sRGB) measured in the neutral 2023 photo, and the 2017 photo's correction."""
    out = {k: median("2023", b) for k, b in BOXES_2023.items()}
    out["warm_2017"] = out["brick"] / median("2017", BRICK_2017)
    return out


def advert_atlas() -> None:
    """[DRAWN] every advert pair and screen in its own slot (B.ad_uv): invented posters
    (station_posters_drawn.py), two to a case and one on a screen."""
    atlas = np.zeros((B.ATLAS, B.ATLAS, 3), np.float32)
    for n in range(16):
        _, _, _, _, w, h = B.ad_rect(n)
        x, y = (n % 3) * B.SLOT_W, (n // 3) * B.SLOT_H
        atlas[y:y + h, x:x + w] = P.poster(2 * n, w, h) if n in B.AD_SCREENS else P.row(2 * n, 2, w, h)
    x, y, w, h = B.MAP_PX
    atlas[y:y + h, x:x + w] = station_map_drawn.system_map(w, h)
    F.write_image(atlas, B.TEX / "ads.jpg", 90)


def drawn_textures(c: dict) -> None:
    """[DRAWN] column wraps, the end room's hexagonal tile and the tiling detail
    of plain surfaces, in the photos' colours."""
    from PIL import Image, ImageDraw
    for name, body, band in (("dark", (0.07, 0.07, 0.08), (0.70, 0.06, 0.06)), ("blue", (0.08, 0.22, 0.62), (0.04, 0.10, 0.35)),
                             ("orange", (0.85, 0.45, 0.10), (0.55, 0.20, 0.05))):
        wrap = np.ones((256, 64, 3), np.float32) * np.asarray(body, np.float32)  # [FILM-ROWS] advert wraps on the columns
        wrap[:14], wrap[-10:] = band, band  # bands at the top and the foot
        F.write_image(wrap, B.TEX / f"wrap_{name}.png")
    # [FILM] hexagonal tile, 2 in across its corners [GUESS]. The image holds whole periods (4 hexagons
    # across, 2 pairs of rows down) so it repeats without a seam; B.HEX_TILE gives its size in metres.
    r = 40
    hexes = Image.new("RGB", (round(4 * 2 * 0.866 * r), 6 * r), (205, 204, 198))
    d = ImageDraw.Draw(hexes)
    for row in range(-1, 6):
        for col in range(-1, 6):
            cx, cy = col * 2 * 0.866 * r + (row % 2) * 0.866 * r, row * 1.5 * r
            pts = [(cx + r * np.sin(a), cy + r * np.cos(a)) for a in np.linspace(0, 2 * np.pi, 7)[:-1]]
            d.polygon(pts, fill=(236, 235, 230), outline=(190, 189, 183))
    hexes.save(B.TEX / "hex_tile.png")
    n = 256
    # [CABCAM] 2025, 177.4 s: the ribbed ceiling reads light grey-beige; the 0.6 that matched the 2023 film left it near
    # black. The 2025 Red ride's stop still (data/reference, red-north s 9058) puts the slats, gaps and all,
    # at 0.8 of the wall below them (128, 126, 114 against 157, 165, 164): so the wall's colour, a little warmer,
    # where the photo's colour still baked brown under the warm tubes
    slat = np.ones((8, 64, 3), np.float32) * c["wall"] * np.array([1.0, 0.97, 0.90], np.float32)
    slat[:, :10] *= 0.45  # [PHOTO] gaps between the slats, which run across the track
    # [CABCAM] t0118.5 against the game after a rebake: over the yellow strip the slats read cream and too bright; in scene
    # light the video's are (0.636, 0.711, 0.884) of ours, taken here as this much of the picture's colour
    F.write_image(slat * SLAT_COOL, B.TEX / "slats.png")
    F.write_image(slat * 1.1, B.TEX / "deck.png")
    tile = np.ones((64, 64, 3), np.float32)
    tile[[0, 32]] *= 0.86
    tile[:, [0, 32]] *= 0.86
    F.write_image(tile, B.TEX / "white_tile.png")
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    streak = 0.42 + 0.3 * np.cos(ang - 2.4) ** 8 + 0.2 * np.cos(ang - 4.0) ** 20  # brushed steel catching two lamps
    F.write_image(np.repeat(streak[None, :, None] * np.ones(3), 8, 0), B.TEX / "steel.png")
    liner = np.ones((64, 64, 3), np.float32) * (0.8 + 0.3 * F.noise(64, 64, 9, 8))[..., None]
    liner[:, :5] *= 1.6
    F.write_image(np.clip(liner * 0.52, 0, 1), B.TEX / "liner.png")  # the kit's lining is a dark grey, about 0.2
    import bart_notices
    bart_notices.write(B.TEX)  # [DRAWN] BART's Title VI notice for the notice sheets on the bank ends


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
