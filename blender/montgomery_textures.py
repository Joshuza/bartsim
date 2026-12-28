"""Textures for the Montgomery St station model (blender/build_station_montgomery.py).

Run in plain Python 3 with numpy and Pillow (no Blender needed):
    python3 blender/montgomery_textures.py
It writes PNG and JPEG files to data/stations/montgomery/tex/ and the photo credits to
data/stations/montgomery/sources.csv. The build script loads the images from there.

Where each texture comes from, in order of preference:
  [PHOTO]  openly licensed photos of the station from Wikimedia Commons. They are sharp and not
           colour graded, so they give true colours and real detail. Each photo is listed in
           PHOTOS with its author and licence, downloaded once into data/stations/montgomery/photos/,
           and flattened onto the surface with a four-point perspective correction (homography).
  [DRAWN]  the adverts: invented posters (station_posters_drawn.py), since no photo pixels ship.
  [DRAWN]  drawn here: tiling patterns whose layout is known (ceiling slats, white tile)
           with colours sampled from the photos.
  Walls, floors, concrete and the tactile strip are drawn by proc_market_street.py instead.

Colours are kept as photographed. The film's teal and orange grade is not copied into the
textures: the simulator applies it to the whole frame as a colour lookup table.
"""
from __future__ import annotations

import csv
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_station_montgomery as B  # noqa: E402  (station layout constants and film timing)
import station_film as F  # noqa: E402
from station_film import noise  # noqa: E402
import station_map_drawn  # noqa: E402
import station_posters_drawn as P  # noqa: E402

PHOTO_DIR = B.DATA / "photos"
SOURCES = B.DATA / "sources.csv"


def log(*a: object) -> None:
    print("[montgomery textures]", *a, flush=True)


# ================================================================ photos and their credits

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
    "platform": Photo("Montgomery_BART_station_platform_1.JPG", COMMONS + "Montgomery_BART_station_platform_1.JPG",
                      UPLOAD + "5/51/Montgomery_BART_station_platform_1.JPG", "BrokenSphere", "CC BY-SA 3.0",
                      "tactile strip, door tile, floor brick colours, wall, dado and ceiling colours"),
    "tracks": Photo("Montgomery_BART_southbound_tracks.JPG", COMMONS + "Montgomery_BART_southbound_tracks.JPG",
                    UPLOAD + "8/8a/Montgomery_BART_southbound_tracks.JPG", "BrokenSphere", "CC BY-SA 3.0",
                    "painted boarding marks beside the doors"),
}


def photo(key: str) -> np.ndarray:
    """A photo from PHOTOS as float RGB, downloaded on first use. Downloads are only decoded as images."""
    p = PHOTOS[key]
    path = PHOTO_DIR / p.file
    if not path.exists():
        PHOTO_DIR.mkdir(parents=True, exist_ok=True)
        # curl rather than urllib: python.org builds on macOS often lack the root certificates
        subprocess.run(["curl", "-sSfL", "-A", "station-texture-study/1.0 (non-commercial)", "-o", str(path), p.image_url],
                       check=True, timeout=120)
        log("downloaded", p.file)
    return F.read_image(path)


def write_sources() -> None:
    """data/stations/montgomery/sources.csv: every photo used, for the simulator's credits panel."""
    with SOURCES.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "page_url", "image_url", "author", "license", "used_for"])
        for p in PHOTOS.values():
            w.writerow([p.file, p.page_url, p.image_url, p.author, p.license, p.used_for])


def colour_at(key: str, box: tuple[int, int, int, int]) -> np.ndarray:
    """Median colour of a pixel box (x0, y0, x1, y1) in a photo."""
    x0, y0, x1, y1 = box
    return np.median(photo(key)[y0:y1, x0:x1].reshape(-1, 3), 0)


# [PHOTO] colour sample boxes in the platform photo, away from reflections and adverts
WALL_BOX, DADO_BOX, SLATS_BOX = (100, 1150, 380, 1900), (100, 2150, 600, 2300), (1000, 350, 1400, 500)


def photo_colours() -> dict[str, tuple[float, float, float]]:
    """Colours for plain materials, measured in the photos (printed so the build can use them)."""
    return {"wall": tuple(colour_at("platform", WALL_BOX).round(3)), "dado": tuple(colour_at("platform", DADO_BOX).round(3)),
            "slats": tuple(colour_at("platform", SLATS_BOX).round(3))}


# ================================================================ textures from photos


# ================================================================ textures from the film


def advert_atlas() -> None:
    """[DRAWN] every advert pair and screen in its own slot (B.ad_uv): invented posters
    (station_posters_drawn.py), two to a case and one on a screen; and the system map for the map cases."""
    atlas = np.zeros((B.ATLAS, B.ATLAS, 3), np.float32)
    for n in range(16):
        _, _, _, _, w, h = B.ad_rect(n)
        x, y = (n % 3) * B.SLOT_W, (n // 3) * B.SLOT_H
        atlas[y:y + h, x:x + w] = P.poster(2 * n, w, h) if n in B.AD_SCREENS else P.row(2 * n, 2, w, h)
    x, y, w, h = B.MAP_PX
    atlas[y:y + h, x:x + w] = station_map_drawn.system_map(w, h)
    F.write_image(atlas, B.TEX / "ads.jpg", 90)


# ================================================================ drawn textures


def small_textures(colours: dict) -> None:
    """[DRAWN] tiling detail for plain materials (ceiling slats, concrete, white tile, steel,
    liner), in the colours the photos show. A material with a texture takes its colour from it."""
    n = 256
    # [CABCAM 2025] as at Powell (powell_textures.py): the photo's slats box read the ribbed ceiling near black
    # (0.38 sRGB) and left the ceiling over the track at 0.09 of the yellow strip against 0.90 in the route video; the
    # wall's colour, a little warmer, is what the 2025 ride shows, and in-page trials put it near 0.65 to 0.80
    slat = np.ones((8, 64, 3), np.float32) * np.asarray(colours["wall"], np.float32) * np.array([1.0, 0.97, 0.90], np.float32)
    slat[:, :10] *= 0.45  # gaps between the slats, which run across the track [PHOTO]
    F.write_image(slat, B.TEX / "slats.png")
    F.write_image(slat * 1.1, B.TEX / "deck.png")  # [FILM] the same ribbed ceiling over the box sections
    tile = np.ones((64, 64, 3), np.float32)
    tile[[0, 32]] *= 0.86
    tile[:, [0, 32]] *= 0.86
    F.write_image(tile, B.TEX / "white_tile.png")
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    streak = 0.42 + 0.3 * np.cos(ang - 2.4) ** 8 + 0.2 * np.cos(ang - 4.0) ** 20  # brushed steel catching two lamps
    F.write_image(np.repeat(streak[None, :, None] * np.ones(3), 8, 0), B.TEX / "steel.png")
    liner = np.ones((64, 64, 3), np.float32) * (0.8 + 0.3 * noise(64, 64, 9, 8))[..., None]
    liner[:, :5] *= 1.6  # ring flanges catch the light
    F.write_image(np.clip(liner * 0.52, 0, 1), B.TEX / "liner.png")  # the kit's lining is a dark grey, about 0.2


def bank_panel() -> None:
    """[DRAWN] the white walls of the escalator banks: a tile 0.2 m wide with three small diamonds each way, the
    lines between them a little darker [CABCAM red_south f0446; their size is a GUESS]."""
    n = 96
    y, x = np.mgrid[0:n, 0:n] * 3 / n
    line = np.minimum(*(np.abs((v + 0.5) % 1.0 - 0.5) for v in (x + y, x - y)))  # distance to the nearest line
    shade = 1.0 - 0.12 * np.clip(1.0 - line / 0.13, 0, 1)
    F.write_image((shade[..., None] * np.array([0.86, 0.86, 0.84])).astype(np.float32), B.TEX / "bank_panel.png")


def main() -> None:
    B.TEX.mkdir(parents=True, exist_ok=True)
    colours = photo_colours()
    log("photo colours:", colours)
    small_textures(colours)
    bank_panel()
    advert_atlas()
    write_sources()
    log("textures in", B.TEX, "credits in", SOURCES)


if __name__ == "__main__":
    main()
