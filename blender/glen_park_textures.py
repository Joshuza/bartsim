"""Textures for the Glen Park station model (blender/build_station_glen_park.py).

Run in plain Python 3 with numpy and Pillow (no Blender needed):
    python3 blender/glen_park_textures.py
It writes the images to data/stations/glen_park/tex/, the plain colours it measured to
tex/colours.json and the photo credits to data/stations/glen_park/sources.csv.

Where each texture comes from:
  [PHOTO]  openly licensed photos of the station on Wikimedia Commons (PHOTOS below), sharp and
           not colour graded. Downloaded once into data/stations/glen_park/photos/ and only ever
           decoded as images. Surfaces are cut out of them, flattened where needed, and made to
           tile by cross-fading their edges (station_film.tileable).
  [FILM]   the cab film, read for the signs' wording (frames 30440 and 30800); nothing is cut from it.
           The walls past the platform end are drawn by proc_glen_park.py.
  [DRAWN]  the adverts (station_posters_drawn.py): invented posters, so no photo pixels ship.
  [DRAWN]  patterns whose layout is known, coloured from the photos: the painted beams, the
           stacked slate, ribbed ceiling panels, stainless steel, and sign lettering.

Colours are kept as photographed; the simulator applies the film's grade to the whole frame.
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_station_glen_park as B  # noqa: E402  (layout constants and film timing)
import station_film as F  # noqa: E402
import station_map_drawn  # noqa: E402
import station_posters_drawn as P  # noqa: E402

PHOTO_DIR = B.DATA / "photos"
SOURCES = B.DATA / "sources.csv"
HELVETICA = Path("/System/Library/Fonts/Helvetica.ttc")
SAFETY_FONT = Path(__file__).resolve().parents[1] / "data" / "fonts" / "OpenSans-w700-100.ttf"  # safety and warning signs


def log(*a: object) -> None:
    print("[glen park textures]", *a, flush=True)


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
THUMB = "https://thumb.wikimedia.org/wikipedia/commons/thumb/"
PHOTOS = {
    "platforms": Photo("Platforms_of_Glen_Park_station_in_2026.jpg", COMMONS + "Platforms_of_Glen_Park_station_in_2026.jpg",
                       THUMB + "8/8e/Platforms_of_Glen_Park_station_in_2026.jpg/3840px-Platforms_of_Glen_Park_station_in_2026.jpg",
                       "Evan0512", "CC BY-SA 4.0",
                       "slate cladding, board-formed concrete, pilaster colour; shape of the arches, utility strip and escalator"),
    "southbound": Photo("Southbound_train_at_Glen_Park_station,_March_2018.JPG", COMMONS + "Southbound_train_at_Glen_Park_station,_March_2018.JPG",
                        THUMB + "3/3f/Southbound_train_at_Glen_Park_station%2C_March_2018.JPG/3840px-Southbound_train_at_Glen_Park_station%2C_March_2018.JPG",
                        "Pi.1415926535", "CC BY-SA 3.0",
                        "marble floor, granite column, floor band colour; shape of the columns, girder and beams"),
    "northbound": Photo("Northbound_train_at_Glen_Park_station,_March_2018.JPG", COMMONS + "Northbound_train_at_Glen_Park_station,_March_2018.JPG",
                        THUMB + "7/77/Northbound_train_at_Glen_Park_station%2C_March_2018.JPG/3840px-Northbound_train_at_Glen_Park_station%2C_March_2018.JPG",
                        "Pi.1415926535", "CC BY-SA 3.0", "paint colours of the transverse beams"),
    "dllu": Photo("Glen_Park_station_with_Bombardier_BART_train_dllu.jpg", COMMONS + "Glen_Park_station_with_Bombardier_BART_train_dllu.jpg",
                  THUMB + "9/94/Glen_Park_station_with_Bombardier_BART_train_dllu.jpg/3840px-Glen_Park_station_with_Bombardier_BART_train_dllu.jpg",
                  "Dllu", "CC BY-SA 4.0", "beam paint colours, ribbed ceiling panels, downlights, column vent grille"),
    "platform_pd": Photo("Glen_Park_Station_platform.jpg", COMMONS + "Glen_Park_Station_platform.jpg",
                         "https://upload.wikimedia.org/wikipedia/commons/0/02/Glen_Park_Station_platform.jpg",
                         "Tom Radulovich (Commons uploader; no machine-readable author)", "Public domain",
                         "station name sign on the utility strip, slate block layout, overhang over the trackway"),
    "natural_light": Photo("Glen_Park_platform_with_natural_light,_March_2018.JPG", COMMONS + "Glen_Park_platform_with_natural_light,_March_2018.JPG",
                           THUMB + "0/0a/Glen_Park_platform_with_natural_light%2C_March_2018.JPG/3840px-Glen_Park_platform_with_natural_light%2C_March_2018.JPG",
                           "Pi.1415926535", "CC BY-SA 3.0", "shape reference: planters and daylight over the hall"),
    "from_escalator": Photo("Glen_Park_station_platform_from_escalator,_March_2018.JPG", COMMONS + "Glen_Park_station_platform_from_escalator,_March_2018.JPG",
                            THUMB + "7/74/Glen_Park_station_platform_from_escalator%2C_March_2018.JPG/3840px-Glen_Park_station_platform_from_escalator%2C_March_2018.JPG",
                            "Pi.1415926535", "CC BY-SA 3.0", "shape reference: arch, planters, escalator soffit"),
    "montgomery": Photo("Montgomery_BART_station_platform_1.JPG", COMMONS + "Montgomery_BART_station_platform_1.JPG",
                        "https://upload.wikimedia.org/wikipedia/commons/5/51/Montgomery_BART_station_platform_1.JPG",
                        "BrokenSphere", "CC BY-SA 3.0", "tactile strip and door tile (the same BART tiles; textures made for Montgomery St)"),
}
DOWNLOADED = {"platforms": "Platforms_of_Glen_Park_station_in_2026_2400.jpg", "southbound": "Southbound_train_at_Glen_Park_station__March_2018_2400.jpg",
              "northbound": "Northbound_train_at_Glen_Park_station__March_2018_2400.jpg", "dllu": "Glen_Park_station_with_Bombardier_BART_train_dllu_2400.jpg"}
REFERENCES = [  # the film and the published sources for facts, listed with the photos for the credits panel
    ("Tunnel Vision (cab-view film of the BART line)", "https://www.youtube.com/@vincentwoo", "Vincent Woo",
     "All rights reserved; watched and measured only, nothing cut from it",
     "positions of everything along the track, the wording of the signs"),
    ("National Register of Historic Places registration form, Glen Park BART Station (draft, 2019)",
     "https://demo2.parks.ca.gov/pages/1067/files/CA_San%20Francisco_Glen%20Park%20BART%20Station_DRAFT.pdf",
     "Christopher VerPlanck, VerPlanck Historic Preservation Consulting", "cited for facts only",
     "platform and trackway widths, slate cladding, granite, marble, painted beams, utility strips, daylight slits"),
    ("Wikipedia: Glen Park station (quoting Architectural Record, November 1974)", "https://en.wikipedia.org/wiki/Glen_Park_station",
     "Wikipedia contributors", "CC BY-SA 4.0 (facts cited)", "60 ft structure height, the two skylights"),
]


def photo(key: str) -> np.ndarray:
    """A photo from PHOTOS as float RGB, downloaded on first use. Downloads are only decoded as images."""
    path = PHOTO_DIR / DOWNLOADED.get(key, PHOTOS[key].file)
    if not path.exists():
        PHOTO_DIR.mkdir(parents=True, exist_ok=True)
        # curl rather than urllib: python.org builds on macOS often lack the root certificates
        subprocess.run(["curl", "-sSfL", "-A", "station-texture-study/1.0 (non-commercial)", "-o", str(path), PHOTOS[key].image_url],
                       check=True, timeout=120)
        log("downloaded", path.name)
    return F.read_image(path)


def write_sources() -> None:
    """data/stations/glen_park/sources.csv: every photo and document used, for the credits panel."""
    with SOURCES.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "page_url", "image_url", "author", "license", "used_for"])
        for p in PHOTOS.values():
            w.writerow([p.file, p.page_url, p.image_url, p.author, p.license, p.used_for])
        for title, url, author, lic, use in REFERENCES:
            w.writerow([title, url, "", author, lic, use])


def crop(key: str, box: tuple[int, int, int, int]) -> np.ndarray:
    x0, y0, x1, y1 = box
    return photo(key)[y0:y1, x0:x1]


def median(key: str, box: tuple[int, int, int, int]) -> tuple[float, float, float]:
    return tuple(float(v) for v in np.median(crop(key, box).reshape(-1, 3), 0).round(3))


def resize(img: np.ndarray, w: int, h: int) -> np.ndarray:
    from PIL import Image
    im = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).resize((w, h), Image.LANCZOS)
    return np.asarray(im, np.float32) / 255


# ================================================================ textures from photos
# Pixel boxes are in the 3840 px wide copies listed in DOWNLOADED, read off by eye.

SLATE_PATCHES = [(3565, 40, 3670, 420), (3690, 500, 3800, 690), (3372, 300, 3436, 560), (3270, 700, 3330, 820)]  # stone, no rods


def slate() -> None:
    """[PHOTO] + [DRAWN] the rough slate cladding as stacked blocks (the public-domain platform
    photo shows blocks about 0.3 m high, two to three across a pilaster bay), each block cut from
    a stone-only patch of the 2026 photo with its own shade, dark joints between. One tile is one
    pilaster bay (1.3245 m) wide and two high (B.SLATE_TILE)."""
    rng = np.random.default_rng(11)
    px = 380  # pixels per metre
    w, h = round(B.SLATE_TILE[0] * px), round(B.SLATE_TILE[1] * px)
    out = np.zeros((h, w, 3), np.float32)
    patches = [crop("platforms", b) for b in SLATE_PATCHES]
    cols = [0, round(w * 0.36), round(w * 0.70), w]
    for c0, c1 in zip(cols, cols[1:]):
        y = -rng.integers(0, 60)
        while y < h:
            bh = int(rng.integers(95, 140))
            src = patches[rng.integers(len(patches))]
            sy, sx = rng.integers(0, max(1, src.shape[0] - 40)), rng.integers(0, max(1, src.shape[1] - 20))
            block = resize(src[sy:sy + 40 + bh // 3, sx:sx + 60], c1 - c0, bh) * rng.normal(1.0, 0.12)
            top = max(y, 0)
            out[top:min(y + bh, h), c0:c1] = block[top - y:min(bh, h - y)]
            out[min(y + bh, h) - 4:min(y + bh, h), c0:c1] *= 0.35  # joint
            y += bh
        out[:, c1 - 5:c1] *= 0.3
    F.write_image(np.clip(out, 0, 1), B.TEX / "slate.jpg", 90)


def board_formed() -> None:
    """[PHOTO] board-formed concrete: the end wall of the hall above the arch, nearly square on
    in the 2026 photo; vertical planks about 0.15 m wide. Covers B.BOARD_TILE (4.5 x 1.5 m)."""
    img = F.tileable(crop("platforms", (100, 0, 1000, 300)), 0.12)
    F.write_image(resize(img, 1536, 512), B.TEX / "board_formed.jpg", 90)


# Floor: a trapezoid of the southbound photo's foreground, flattened by assuming its camera was
# 1.6 m up with a 3000 px focal length (a compact camera at full width). The track direction
# vanishes at about (2229, 1329); rows 2400 and 2880 are 1.39 m apart and 2.09 m wide. [GUESS]
MARBLE_IMAGE = [(1300, 2400), (2700, 2400), (884, 2880), (2911, 2880)]
MARBLE_PLANE = [(0.0, 1.39), (2.09, 1.39), (0.0, 0.0), (2.09, 0.0)]  # (across, along) in metres


def marble() -> None:
    """[PHOTO] the white marble floor, flattened, turned so the track runs left to right, and made
    to tile. Its size after tiling is B.MARBLE_TILE."""
    flat = F.photo_plane(photo("southbound"), MARBLE_PLANE, MARBLE_IMAGE, (0.0, 2.09), (0.0, 1.39), 400)
    flat = np.transpose(flat, (1, 0, 2))[::-1]  # rows across the platform, columns along the track
    F.write_image(F.tileable(flat, 0.15), B.TEX / "marble.jpg", 90)


def granite() -> None:
    """[PHOTO] white Vermont granite [NRHP] from the face of a column in the southbound photo."""
    F.write_image(resize(F.tileable(crop("southbound", (945, 1890, 1157, 2265)), 0.15), 256, 256), B.TEX / "granite.jpg", 90)


def photo_colours() -> dict:
    """Plain colours measured in the photos, saved to tex/colours.json for the build script."""
    return {"band": median("southbound", (1353, 2174, 2863, 2265)),  # grey granite band across the floor
            "nosing": median("southbound", (945, 1890, 1157, 2265)),  # granite, as the columns
            "pilaster": median("platforms", (3495, 100, 3540, 500))}  # concrete ribs between the slate


# [CABCAM] The paint on the transverse beams, from the two 2025 stills stopped under them (data/reference/
# frames/red: south s 40144, north s 2363), as linear colour: each paint's share of the bare concrete's
# brightness beside it on the same soffit, times that concrete's own 0.17. Bright guesses before this
# made the ceiling read as big red, blue and yellow blocks.
# [CABCAM] Under our baked light "pale" at 0.29 read light grey: against the white wall panel beside it the 2025
# stop shows the bands at 0.58 of the panel in linear light, so pale is 2.2 times that. The bands taken for navy are
# white there, so navy is drawn as pale.
PALE = (0.638, 0.66, 0.66)
PAINT = {"concrete": (0.170, 0.168, 0.155), "pale": PALE, "red": (0.190, 0.038, 0.025),
         "ochre": (0.195, 0.155, 0.052), "blue": (0.012, 0.040, 0.130), "navy": PALE}
# [CABCAM] What the eight nearest beams carry over the track, from the wall toward the platform (paint,
# metres; scaled on the 4.3 m from the wall to the utility strip, good to about 15 %). Most of a beam is bare,
# always at the wall, and the bands are 0.2 to 1.5 m long.
BEAM_BANDS = [
    [("concrete", 0.9), ("ochre", 1.5), ("pale", 0.27), ("red", 0.5), ("concrete", 0.21), ("red", 0.88), ("pale", 0.25)],
    [("concrete", 0.36), ("pale", 0.2), ("red", 0.46), ("pale", 0.69), ("concrete", 1.63), ("blue", 1.05), ("pale", 0.2)],
    [("concrete", 2.2), ("navy", 0.44), ("pale", 0.88), ("concrete", 0.9)],
    [("concrete", 1.7), ("blue", 0.86), ("red", 0.22), ("concrete", 0.22), ("blue", 0.43), ("red", 0.22), ("pale", 0.2)],
    [("concrete", 0.9), ("blue", 0.57), ("concrete", 0.55), ("blue", 0.28), ("pale", 0.3), ("blue", 1.5)],
    [("concrete", 3.2), ("ochre", 0.3), ("navy", 1.0), ("ochre", 0.2)],
    [("concrete", 1.6), ("red", 0.3), ("pale", 0.5), ("red", 0.25), ("concrete", 1.2)],
    [("concrete", 0.4), ("navy", 0.8), ("concrete", 0.9), ("blue", 0.4), ("concrete", 0.45), ("blue", 0.6)],
]
BOARD_M = 0.15  # [PHOTO] the forming boards stand upright on the beams' sides, about this wide


def half_beam(bands: list[tuple[str, float]], rng: np.random.Generator) -> list[tuple[str, float]]:
    """One beam's bands from a wall to the middle of the platform: those seen over the track, then
    ASSUMED ones like them over the platform, half of them bare."""
    out, left = list(bands), (B.FAR_WALL - B.WALL) / 2 - sum(m for _, m in bands)
    while left > 0:
        paint = "concrete" if len(out) % 2 else str(rng.choice(["blue", "red", "pale", "ochre", "navy"], p=[0.3, 0.25, 0.2, 0.15, 0.1]))
        out.append((paint, min(left, float(rng.uniform(0.3, 1.4)))))
        left -= out[-1][1]
    return out


def white_edged(bands: list[tuple[str, float]]) -> list[tuple[str, float]]:
    """[CABCAM] Each blue band with white at both ends, a quarter of its length each, as the 2025 stop shows the
    beams over the track: white, blue, white."""
    out = []
    for name, m in bands:
        out += [("pale", 0.25 * m), ("blue", 0.5 * m), ("pale", 0.25 * m)] if name == "blue" else [(name, m)]
    return out


def beam_atlas() -> None:
    """[DRAWN] the 15 paint patterns of the transverse beams [NRHP: two blues, black, red and yellow, with
    the natural concrete, in 15 patterns]. Row i is pattern i, from wall to wall; its upper part is the beam's
    sides, with the marks of the upright forming boards, its lower part the smoother soffit (B.BEAM_SIDE_V,
    B.BEAM_SOFFIT_V)."""
    rng = np.random.default_rng(5)
    w, row = 2048, 64
    span = B.FAR_WALL - B.WALL
    x = (np.arange(w) + 0.5) / w * span
    out = np.zeros((B.PATTERNS * row, w, 3), np.float32)
    for p in range(B.PATTERNS):
        near, far = (white_edged(half_beam(BEAM_BANDS[k % len(BEAM_BANDS)], rng)) for k in (p, 3 * p + 2))
        bands = near + far[::-1]
        ends = np.cumsum([m for _, m in bands])
        paint = np.array([PAINT[name] for name, _ in bands], np.float32)[np.minimum(np.searchsorted(ends, x), len(bands) - 1)]
        boards = np.floor(x / BOARD_M + rng.random()).astype(int)
        tone = rng.normal(1.0, 0.13, boards.max() + 1)[boards]  # each board took the concrete its own way
        joint = np.where(np.diff(boards, prepend=boards[0]) != 0, 0.55, 1.0)
        grain = 0.72 + 0.56 * F.noise(8, w, 900, 11 + p)[0] * (0.7 + 0.6 * F.noise(row, w, 40, 70 + p))  # upright, as the boards
        sides = int(row * B.BEAM_SIDE_V[1]) + 2
        shade = np.ones((row, w)) * (0.94 + 0.12 * F.noise(row, w, 24, 40 + p))
        shade[:sides] = grain[:sides] * tone * joint * 0.85
        out[p * row:(p + 1) * row] = paint[None] * shade[..., None]
    # [PHOTO March 2018, 2026] under the low ceilings the paint reads as strips on dark concrete: keep 0.60 of the colour
    # and 0.55 of the brightness, in linear light. 0.30 left them dark and grey: the May 2026 photo's red
    # reads sRGB (55, 33, 36) and its blue (31, 36, 66), where 0.30 drew (67, 50, 48) and (32, 37, 49)
    grey = (out * np.array([0.2126, 0.7152, 0.0722], np.float32)).sum(-1, keepdims=True)
    out = np.clip((grey + 0.60 * (out - grey)) * 0.55, 0, 1)
    F.write_image(np.where(out <= 0.0031308, out * 12.92, 1.055 * out ** (1 / 2.4) - 0.055), B.TEX / "beams.png")


def advert_atlas() -> None:
    """[DRAWN] every advert frame in its atlas slot (B.ad_uv), two posters each (station_posters_drawn.py)."""
    atlas = np.zeros((B.ATLAS, B.ATLAS, 3), np.float32)
    for n, _ in enumerate(B.AD_FRAMES):
        x, y = (n % 3) * B.SLOT_W, (n // 3) * B.SLOT_H
        atlas[y:y + B.SLOT_H, x:x + B.SLOT_W] = P.row(2 * n, 2, B.SLOT_W, B.SLOT_H, gap=12)
    x, y, w, h = B.MAP_PX  # for the cases on the escalators' bases
    atlas[y:y + h, x:x + w] = station_map_drawn.system_map(w, h)
    F.write_image(atlas, B.TEX / "ads.jpg", 90)


# ================================================================ drawn textures

def font(size: int, face: Path = HELVETICA):
    from PIL import ImageFont
    return ImageFont.truetype(str(face), size)


def signs() -> None:
    """[DRAWN] lettering in Helvetica: the station name on the utility strips (white on black in
    the photos) and the EXIT sign over the end door (yellow on black, film frame 30440); in Open Sans the
    gate's DANGER sign, worded as filmed at the stop (frame 30800)."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (512, 96), (18, 18, 20))
    ImageDraw.Draw(img).text((256, 50), "GLEN PARK", fill=(235, 235, 235), font=font(54), anchor="mm")
    img.save(B.TEX / "name_sign.png")
    img = Image.new("RGB", (512, 80), (12, 12, 12))
    d = ImageDraw.Draw(img)
    d.text((14, 40), "EXIT", fill=(250, 200, 40), font=font(56), anchor="lm")
    d.text((170, 42), "EMERGENCY ONLY", fill=(250, 200, 40), font=font(34), anchor="lm")
    img.save(B.TEX / "exit_sign.png")
    img = Image.new("RGB", (300, 260), (240, 240, 236))
    d = ImageDraw.Draw(img)
    d.rectangle((10, 10, 290, 92), fill=(205, 30, 30))
    d.text((150, 52), "DANGER", fill=(255, 255, 255), font=font(60, SAFETY_FONT), anchor="mm")
    for i, line in enumerate(("ELECTRIC", "THIRD RAIL", "DO NOT ENTER")):
        d.text((150, 125 + i * 46), line, fill=(20, 20, 20), font=font(36, SAFETY_FONT), anchor="mm")
    img.save(B.TEX / "danger_sign.png")


def small_textures() -> None:
    """[DRAWN] concrete, ribbed ceiling panels, brushed steel and the column vent grille, with
    colours from the photos; the tactile strip and door tile are Montgomery St's [PHOTO]."""
    n = 256
    conc = (0.75 + 0.4 * F.noise(n, n, 6, 4) * F.noise(n, n, 17, 5) + 0.1 * F.noise(n, n, 40, 6))[..., None]
    F.write_image(np.ones((n, n, 3), np.float32) * conc * np.array([0.42, 0.41, 0.39]), B.TEX / "concrete.png")
    rib = np.ones((16, 128, 3), np.float32) * np.array(median("dllu", (2000, 400, 2533, 633)), np.float32)
    rib[:, ::16] *= 0.35  # [PHOTO] dark grooves every 1/8 m, running across the track
    rib[:, 1::16] *= 0.7
    F.write_image(rib, B.TEX / "ribbed.png")
    ang = np.linspace(0, 1, n)
    streak = 0.55 + 0.08 * F.noise(8, n, 40, 2)[0] + 0.15 * np.exp(-((ang - 0.3) / 0.08) ** 2)
    F.write_image(np.repeat(streak[None, :, None] * np.ones(3), 32, 0), B.TEX / "stainless.png")
    grille = np.ones((64, 64, 3), np.float32) * 0.62
    grille[4:60, 4:60] = 0.08
    grille[4:60, 4:60][::6] = 0.30  # louvres
    grille[:, 31:33] = 0.62
    F.write_image(grille, B.TEX / "grille.png")


def main() -> None:
    B.TEX.mkdir(parents=True, exist_ok=True)
    colours = photo_colours()
    (B.TEX / "colours.json").write_text(json.dumps(colours, indent=1))
    log("photo colours:", colours)
    small_textures()
    slate()
    board_formed()
    marble()
    granite()
    beam_atlas()
    signs()
    advert_atlas()
    write_sources()
    log("textures in", B.TEX, "credits in", SOURCES)


if __name__ == "__main__":
    main()
