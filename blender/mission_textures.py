"""Textures for the Mission Street stations (blender/build_station_16th_mission.py and
build_station_24th_mission.py, design in blender/station_kit_mission.py).

Run in plain Python 3 with numpy and Pillow (no Blender needed), once per station:
    python3 blender/mission_textures.py 16th_mission
    python3 blender/mission_textures.py 24th_mission
It writes images to data/stations/<key>/tex/ and the photo credits to
data/stations/<key>/sources.csv; photos are downloaded once into data/stations/<key>/photos/.

Where each texture comes from, in order of preference:
  [PHOTO]  openly licensed photos from Wikimedia Commons (listed in PHOTOS with author and
           licence). Both stations were built to one design, so the sharpest photo of either
           serves both, and each station's sources.csv lists what its textures used. Floors and the
           tactile strip are flattened out of the photo with a four-point homography on a door tile
           (24 in wide [ADA 705] by 1.07 m along the track [FILM]).
  [DRAWN]  the posters in the bays, invented (station_posters_drawn.py), since no photo pixels ship.
  [DRAWN]  tiling patterns whose layout the photos show (quarry tile courses, bay tiles, ceiling
           tiles) drawn here in colours sampled from the photos, and lettering set in Helvetica.
The photo crops are not in the game: the surfaces it shows, box walls included, are drawn by proc_24th_mission.py and proc_16th_mission.py.
Colours are kept as photographed; the simulator applies the film's grade to the whole frame.
"""
from __future__ import annotations

import csv
import importlib
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import station_film as F  # noqa: E402
import station_posters_drawn as P  # noqa: E402
import station_kit_mission as MS  # noqa: E402

HELVETICA = Path("/System/Library/Fonts/Helvetica.ttc")


def log(*a: object) -> None:
    print("[mission textures]", *a, flush=True)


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
THUMB = "https://upload.wikimedia.org/wikipedia/commons/thumb/"
UPLOAD = "https://upload.wikimedia.org/wikipedia/commons/"
PLATFORM_2026 = Photo(
    "BART_16th_Street_Mission_platform_January_2026_2.jpg", COMMONS + "BART_16th_Street_Mission_platform_January_2026_2.jpg",
    THUMB + "9/9e/BART_16th_Street_Mission_platform_January_2026_2.jpg/3840px-BART_16th_Street_Mission_platform_January_2026_2.jpg",
    "4300streetcar", "CC BY 4.0",
    "tactile strip and door tile, floor, sill, coping and bay tile colours, pier and cove concrete, name band colour (same design at both stations)")
TILES_16 = Photo(
    "Colored_tiles_at_16th_Street_Mission_station,_December_2020.jpg", COMMONS + "Colored_tiles_at_16th_Street_Mission_station,_December_2020.jpg",
    THUMB + "4/43/Colored_tiles_at_16th_Street_Mission_station%2C_December_2020.jpg/3840px-Colored_tiles_at_16th_Street_Mission_station%2C_December_2020.jpg",
    "Pi.1415926535", "CC BY-SA 4.0", "the blue, green and olive tile walls on the platform")
TUNNEL_16 = Photo(
    "Tunnel_north_of_16th_Street_Mission_station,_April_2021.jpg", COMMONS + "Tunnel_north_of_16th_Street_Mission_station,_April_2021.jpg",
    THUMB + "c/c1/Tunnel_north_of_16th_Street_Mission_station%2C_April_2021.jpg/3840px-Tunnel_north_of_16th_Street_Mission_station%2C_April_2021.jpg",
    "Pi.1415926535", "CC BY-SA 4.0", "colour of the box walls past the platform end")
TILES_24 = Photo(
    "24th_Street_Mission_Station_2975_13.JPG", COMMONS + "24th_Street_Mission_Station_2975_13.JPG",
    UPLOAD + "c/cf/24th_Street_Mission_Station_2975_13.JPG", "Pedro Xing", "CC0",
    "the cream, brown and yellow tile walls of the lift and stairs on the platform; floor colour")
PLATFORM_2017 = Photo(
    "Platform_at_16th_Street_Mission_station,_September_2017.JPG", COMMONS + "Platform_at_16th_Street_Mission_station,_September_2017.JPG",
    THUMB + "2/21/Platform_at_16th_Street_Mission_station%2C_September_2017.JPG/3840px-Platform_at_16th_Street_Mission_station%2C_September_2017.JPG",
    "Pi.1415926535", "CC BY-SA 3.0", "floor colour")
# The photos disagree on the floor's colour (white balance): the 2026 one makes it pink. Its red
# tiles are set from the mean of three others, sampled away from reflections (x0, y0, x1, y1).
FLOOR_SAMPLES = ((PLATFORM_2017, (2400, 2400, 3600, 2800)), (TILES_16, (100, 2300, 1200, 2800)), (TILES_24, (600, 1240, 1400, 1520)))
PHOTOS = {"16th_mission": (PLATFORM_2026, TILES_16, TUNNEL_16, PLATFORM_2017, TILES_24),
          "24th_mission": (PLATFORM_2026, TILES_24, TUNNEL_16, PLATFORM_2017, TILES_16)}


def reference(file: str, path: str, author: str, licence: str) -> Photo:
    """A photo looked at for the layout (piers, bays, ceiling, signs, tile walls); no pixels used."""
    return Photo(file.replace(" ", "_"), COMMONS + file.replace(" ", "_"), UPLOAD + path, author, licence,
                 "reference for the layout only, no pixels used")


# [PHOTO] studied for the design; each station's sources.csv lists these as well
REFERENCE = (
    reference("BART 16th Street Mission platform January 2026.jpg", "c/ca/BART_16th_Street_Mission_platform_January_2026.jpg", "4300streetcar", "CC BY 4.0"),
    reference("BART 16th Street Mission platform January 2026 3.jpg", "3/3c/BART_16th_Street_Mission_platform_January_2026_3.jpg", "4300streetcar", "CC BY 4.0"),
    reference("Platform and Arrival Display at 16th St Mission Station, October 2021.jpg",
              "e/eb/Platform_and_Arrival_Display_at_16th_St_Mission_Station%2C_October_2021.jpg", "Scott Feeney", "CC BY-SA 4.0"),
    reference("Antioch train at 16th Street Mission station, October 2020.jpg",
              "b/b0/Antioch_train_at_16th_Street_Mission_station%2C_October_2020.jpg", "Pi.1415926535", "CC BY-SA 4.0"),
    reference("Dublin Pleasanton train at 16th Street Mission station, October 2020.jpg",
              "5/50/Dublin_Pleasanton_train_at_16th_Street_Mission_station%2C_October_2020.jpg", "Pi.1415926535", "CC BY-SA 4.0"),
    reference("North stairs on 16th Street Mission station platform, December 2020.jpg",
              "3/33/North_stairs_on_16th_Street_Mission_station_platform%2C_December_2020.jpg", "Pi.1415926535", "CC BY-SA 4.0"),
    reference("South stairs on 16th Street Mission station platform, December 2020.jpg",
              "8/88/South_stairs_on_16th_Street_Mission_station_platform%2C_December_2020.jpg", "Pi.1415926535", "CC BY-SA 4.0"),
    reference("24th Street Mission Station 2971 09.JPG", "d/db/24th_Street_Mission_Station_2971_09.JPG", "Pedro Xing", "CC0"),
    reference("24th Street Mission Station 2972 10.JPG", "4/4e/24th_Street_Mission_Station_2972_10.JPG", "Pedro Xing", "CC0"),
    reference("24th Street Mission Station 2973 11.JPG", "c/c4/24th_Street_Mission_Station_2973_11.JPG", "Pedro Xing", "CC0"),
    reference("New trains at 24th Street Mission station, February 2019.jpg",
              "2/2e/New_trains_at_24th_Street_Mission_station%2C_February_2019.jpg", "Vinicius Depizzol", "CC BY 2.0"),
    reference("Northbound train at 24th Street Mission station, February 2019.JPG",
              "e/e6/Northbound_train_at_24th_Street_Mission_station%2C_February_2019.JPG", "Pi.1415926535", "CC BY-SA 3.0"),
)


def photo(L: MS.Layout, p: Photo) -> np.ndarray:
    """A photo as float RGB, downloaded on first use. Downloads are only decoded as images."""
    path = L.data / "photos" / p.file
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        # curl rather than urllib: python.org builds on macOS often lack the root certificates
        subprocess.run(["curl", "-sSfL", "--retry", "5", "--retry-delay", "30", "-A", "station-texture-study/1.0 (non-commercial)",
                        "-o", str(path), p.image_url], check=True, timeout=600)
        log("downloaded", p.file)
    return F.read_image(path)


def write_sources(L: MS.Layout) -> None:
    with (L.data / "sources.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "page_url", "image_url", "author", "license", "used_for"])
        for p in PHOTOS[L.key] + REFERENCE:
            w.writerow([p.file, p.page_url, p.image_url, p.author, p.license, p.used_for])


def crop(img: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    x0, y0, x1, y1 = box
    return img[y0:y1, x0:x1]


def resize(img: np.ndarray, w: int, h: int) -> np.ndarray:
    from PIL import Image
    im = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).resize((w, h), Image.LANCZOS)
    return np.asarray(im, np.float32) / 255


# [PHOTO] the 2026 platform photo: the door tile at the bottom right, as (s along the track from its
# near edge, l in from the strip's outer edge) and pixels in the 3840 px wide copy
DOOR_TILE_2026 = ([(0.0, 0.0), (0.0, 0.61), (MS.DOOR_TILE, 0.0), (MS.DOOR_TILE, 0.61)],
                  [(3710.0, 2477.5), (3322.5, 2444.0), (3597.5, 2306.0), (3286.0, 2282.5)])
# [PHOTO] sample boxes (x0, y0, x1, y1) in the same photo, on the far trackway wall
BOXES_2026 = {"bay": (880, 1500, 970, 1880), "sill": (560, 1945, 980, 1985), "band": (20, 1100, 620, 1240),
              "ceiling": (1600, 120, 2100, 400), "beam": (2040, 780, 2600, 880)}
CROPS_2026 = {"pier": (30, 1470, 490, 1930), "cove": (120, 1260, 1000, 1440), "low_wall": (10, 2180, 500, 2290)}


def floor_patch(L: MS.Layout, s: tuple[float, float], l: tuple[float, float], px: float) -> np.ndarray:
    """Platform floor out of the 2026 photo, laid out as the sweeps expect it: s to the right and
    the platform edge (smaller l, measured from the strip's outer edge) at the top."""
    plane, pixels = DOOR_TILE_2026
    return F.photo_plane(photo(L, PLATFORM_2026), [(a, -b) for a, b in plane], pixels, s, (-l[1], -l[0]), px)


def colours(L: MS.Layout) -> dict[str, np.ndarray]:
    """Median colours of the sample boxes, and floor and coping colours from the flattened floor."""
    img = photo(L, PLATFORM_2026)
    out = {k: np.median(crop(img, b).reshape(-1, 3), 0) for k, b in BOXES_2026.items()}
    def dull(px: np.ndarray) -> np.ndarray:  # the floor is polished: leave out the reflections of the lamps
        px = px.reshape(-1, 3)
        return np.median(px[px.mean(1) < np.percentile(px.mean(1), 50)], 0)
    floor_2026 = dull(floor_patch(L, (0.2, 3.0), (0.75, 2.5), 100))
    out["floor"] = np.mean([dull(crop(photo(L, p), b)) for p, b in FLOOR_SAMPLES], 0)
    k = out["floor"] / floor_2026  # the 2026 photo's white balance, undone for its red tiles
    out["floor_joint"] = out["floor"] * 0.8
    out["coping"] = np.median(floor_patch(L, (1.2, 4.0), (-0.10, -0.03), 200).reshape(-1, 3), 0) * k
    out["sill"] = out["sill"] * k
    out["beam"] = out["ceiling"] * 0.9  # the sampled beam is in shadow; lit, the photos show it the ceiling's colour
    out["ceiling"] = neutral(out["ceiling"][None, None], 0.6)[0, 0]  # off-white tiles under warm lamps
    bay = out["bay"]  # white tile under warm lamps: keep a little of the cream, the bake brings the light
    out["bay"] = 0.5 * bay / bay.mean() * 0.82 + 0.5 * 0.82
    tunnel = photo(L, TUNNEL_16)
    out["box_wall"] = np.median(crop(tunnel, (3150, 450, 3700, 1700)).reshape(-1, 3), 0)  # the headwall beyond 16th St
    log("photo colours:", {k: tuple(np.round(v, 3)) for k, v in out.items()})
    return out


# ================================================================ textures from photos

def photo_textures(L: MS.Layout, c: dict) -> None:
    tex = L.data / "tex"
    img = photo(L, PLATFORM_2026)
    yellow = floor_patch(L, (1.12, 1.12 + 3 * 24 * MS.K.IN), (0.02, 0.59), 400)  # three 24 in yellow tiles past the door tile
    F.write_image(yellow, tex / "tactile.jpg", 92)
    F.write_image(floor_patch(L, (0.02, MS.DOOR_TILE - 0.02), (0.02, 0.59), 400), tex / "door_tile.jpg", 92)
    concrete = {k: neutral(F.tileable(crop(img, CROPS_2026[k])), CONCRETE_GREY) for k in CROPS_2026}  # cut straight from the photo
    F.write_image(resize(concrete["pier"], 512, 512), tex / "pier_concrete.jpg", 90)
    F.write_image(resize(concrete["cove"], 512, 512), tex / "cove_concrete.jpg", 90)
    F.write_image(resize(concrete["low_wall"], 512, 512), tex / "low_wall.jpg", 90)
    F.write_image(resize(concrete["cove"], 512, 512) * 0.95, tex / "concrete.jpg", 90)
    beam = concrete["cove"] / np.maximum(concrete["cove"].mean((0, 1)), 1e-3) * neutral(c["beam"][None, None], CONCRETE_GREY)[0, 0]
    F.write_image(resize(beam, 512, 512), tex / "beam_concrete.jpg", 90)


# Share of a concrete crop's own colour that is kept: the photo's concrete is tinted by the warm
# lamps it was taken under, which the bake adds again. [CABCAM] 2025 stops at 16th (155.0 s) and
# 24th (143.5 s): the vault over the track reads 1 : 1.04 : 0.96, neutral grey, where 0.4 rendered
# it brown under the lamps and the grade. So none of the photo's tint is kept.
CONCRETE_GREY = 0.0


def neutral(img: np.ndarray, keep: float) -> np.ndarray:
    """Pull a crop's colour towards grey of the same brightness, keeping `keep` of its tint."""
    lum = img.mean(2, keepdims=True)
    return lum + (img - lum) * keep


# ================================================================ drawn textures

def tiles(cols: int, rows: int, px: tuple[int, int], colour: np.ndarray, joint: np.ndarray, spread: float,
          bond: float, seed: int, joint_px: int = 2) -> np.ndarray:
    """[DRAWN] a grid of tiles (cols x rows, each px[0] x px[1] pixels), every tile its own shade;
    bond: offset of every other row as a share of a tile (0.5 for running bond)."""
    rng = np.random.default_rng(seed)
    w, h = cols * px[0], rows * px[1]
    out = np.empty((h, w, 3), np.float32)
    for r in range(rows):
        shift = int(round((r % 2) * bond * px[0]))
        shades = rng.normal(1.0, spread, cols)
        for k in range(cols):
            x0 = (k * px[0] + shift) % w
            xs = (np.arange(px[0]) + x0) % w
            out[r * px[1]:(r + 1) * px[1], xs] = colour * shades[k]
            out[r * px[1]:(r + 1) * px[1], xs[:joint_px]] = joint
        out[r * px[1]:r * px[1] + joint_px] = joint
    grain = rng.normal(1.0, 0.03, (h, w, 1)).astype(np.float32)
    return np.clip(out * grain, 0, 1)


def drawn_textures(L: MS.Layout, c: dict) -> None:
    tex = L.data / "tex"
    # [PHOTO] courses of quarry tile along the track, 0.13 m by 0.285 m, joints staggered. The photo
    # sets the brightness. [CABCAM] 2025 stopped frames (24th St 143.6 s, 16th St 155.3 s) set the
    # tint: a muted terracotta, R:G:B about 1 : 0.81 : 0.64 at 24th St and 1 : 0.88 : 0.68 at 16th St,
    # with joints a little lighter than the tiles. The photos' strong red came from warm lamps.
    tint = np.array([1.0, 0.84, 0.66])
    floor = tint * c["floor"].mean() / tint.mean()
    F.write_image(tiles(8, 4, (52, 114), floor, np.clip(floor * 1.1 + 0.02, 0, 1), 0.07, 0.5, 3), tex / "quarry_tile.jpg", 90)
    # [CABCAM] the sill and coping tiles read the same muted terracotta as the floor, not orange
    sill, coping = (tint * c[k].mean() / tint.mean() for k in ("sill", "coping"))
    F.write_image(tiles(8, 4, (40, 40), sill, sill * 0.6, 0.06, 0.5, 4), tex / "sill_tile.jpg", 90)
    F.write_image(tiles(8, 4, (40, 40), coping, coping * 0.6, 0.06, 0.5, 5), tex / "coping.jpg", 90)
    # [PHOTO] white bay tiles, upright, stack bond, a light grey joint
    F.write_image(tiles(8, 4, (40, 80), c["bay"], c["bay"] * 0.78, 0.025, 0.0, 6), tex / "bay_tile.jpg", 90)
    # [PHOTO] square ceiling tiles about 0.6 m, two by two per texture
    F.write_image(tiles(2, 2, (128, 128), c["ceiling"], c["ceiling"] * 0.7, 0.04, 0.0, 7, joint_px=3), tex / "ceiling_tile.jpg", 90)
    end_room(tex / "end_room.jpg")
    n = 64
    liner = np.ones((n, n, 3), np.float32) * 0.8
    liner[:, :5] *= 1.6  # the ring flanges catch the light
    F.write_image(np.clip(liner * np.array([0.33, 0.33, 0.31]), 0, 1), tex / "liner.png")


def end_room(out: Path) -> None:
    """[DRAWN] white panelled wall of the room at the platform end [FILM look]: 1.2 m panels."""
    img = np.ones((256, 256, 3), np.float32) * np.array([0.84, 0.85, 0.84], np.float32)
    img[:, :3] *= 0.75
    img[:3] *= 0.85
    F.write_image(img, out)


# ================================================================ textures from the film

def posters(L: MS.Layout) -> None:
    """[DRAWN] the poster in every bay, slot i of an 8 x 8 grid for bay i (station_kit_mission.poster_uv;
    station_posters_drawn.py)."""
    size = 2048
    slot = size // MS.POSTER_GRID
    atlas = np.zeros((size, size, 3), np.float32)
    for i, _ in enumerate(MS.bay_openings(L)):
        x, y = (i % MS.POSTER_GRID) * slot, (i // MS.POSTER_GRID) * slot
        atlas[y:y + slot, x:x + slot] = P.poster(i, slot, slot)
    F.write_image(atlas, L.data / "tex" / "posters.jpg", 90)


def main() -> None:
    key = sys.argv[1] if len(sys.argv) > 1 else "24th_mission"
    build = importlib.import_module(f"build_station_{key}")
    L = build.LAYOUT
    (L.data / "tex").mkdir(parents=True, exist_ok=True)
    c = colours(L)
    photo_textures(L, c)
    drawn_textures(L, c)
    posters(L)
    write_sources(L)
    log("textures in", L.data / "tex", "credits in", L.data / "sources.csv")


if __name__ == "__main__":
    main()
