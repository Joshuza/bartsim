"""The worn paving of the Port of Oakland's yards by West Oakland, painted into the near ground's picture.

The port is paved from edge to edge, in old asphalt and concrete. open_air_ground.py painted what no map names there as a bare
lot, whose grey the sim's daylight gain (config.js paintGain) turned into sand with dry grass on it. This paints that ground
again: how light and how dusty it is comes from the aerial, read past the containers and cars and smoothed, so the real yards,
pads and lanes keep their edges and no pixel of the photo is shown. On top lie patches of newer and older paving, slab joints,
tyre marks, oil under the parked trailers and faded lines between them. Streets, rail beds, water and wide planting stay.

ASSUMED: where each patch, stain and tyre mark lies (drawn from fixed random numbers over the whole port, so that tiles meet).
The trailers' places are data/landmarks/sites_port.json's.

  tools/lidar/.venv/bin/python pipeline/yard_paving.py      its check
"""
from __future__ import annotations

import functools
import json
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.spatial import cKDTree

from procedural_textures import mottle

ROOT = Path(__file__).resolve().parents[1]
SITES = ROOT / "data" / "landmarks" / "sites_port.json"
LINE = ROOT / "assets" / "sf" / "centerline_red.json"
PORT = (9900.0, 6500.0, 12300.0, 8700.0)  # metres: from the Tube's mouth to the freeway
# West of the Nimitz Freeway and off the shoreline park, read off the aerial (as port_yards.py YARDS), and the post office's truck yard east of it.
LAND = [(9860, 6560), (12250, 6560), (12250, 6830), (12120, 6980), (11950, 7170), (11639, 7460), (11567, 7569), (11513, 7637), (11465, 7750),
        (11438, 7856), (11435, 7916), (11432, 8007), (11438, 8083), (11453, 8196), (11620, 8390), (11800, 8600), (11850, 8700), (9900, 8700)]
POST = [(11573, 7836), (11698, 7764), (11858, 7700), (12002, 7676), (12058, 7657), (11898, 7412), (11778, 7484), (11666, 7612), (11594, 7724)]
# The same port as the far ground shows it (far_world_picture.py): on past the near tiles, north along the freeway and south to the water.
FAR_LAND = [(9860, 5900), (12250, 5900), *LAND[1:-2], (11850, 8700), (12312, 9312), (9900, 9312)]
FAR_SOFT_M = 24.0  # its edge fades out over this
# How light the far world's aerial is there, and the paint (sRGB) that looks the same as the near tiles' where the two overlap.
FAR_LEVELS, FAR_PAINT = (112.0, 124.0, 130.0, 138.0), ((50.0, 50.6, 51.0), (53.5, 54.1, 54.8), (55.7, 56.3, 57.1), (57.2, 57.9, 58.7))
CELL_M = 0.6
SEEN_S = (17600.0, 19300.0)  # metres along the line
GAIN = np.array([3.5, 3.2, 2.75])  # config.js paintGain for the red ground: the paints below are what comes out of it
# Linear albedo after the gain, by how light the aerial's ground is: worn asphalt up to old concrete, both about half as light as real
# ones, as the streets beside them are in the sim's strong daylight. ASSUMED. groundDetail.js draws grit and cracks where red is under
# 0.14 to 0.17, and gravel, tinted blue, where it is lighter.
LEVELS = (60.0, 80.0, 92.0, 102.0, 116.0)
ALBEDO = np.array([(0.062, 0.0587, 0.053), (0.086, 0.0813, 0.073), (0.112, 0.106, 0.095), (0.138, 0.131, 0.116), (0.165, 0.1565, 0.139)])
DUST = np.array([1.03, 1.0, 0.94])  # earth blown and driven over the paving, where the aerial is warm
DUST_WARM = (4.0, 22.0)  # red less blue in the aerial: none, and all of it
COLOURED = 22.0  # a pixel with this much between its channels is a container, not the ground
BRIGHT = 122.0  # and one this light a roof
READ_M = 2.2  # ground that is hidden takes the light of the ground this near, or a few times as far
WEAVE_PX = 50  # the aerial comes with a faint pattern of its own that repeats at this step, and showed as dots all over the port
EVEN_M = 4.0  # marks smaller than this are cars and their shade: the median over it drops them and keeps every edge of a yard

# JPEG tables for these tiles: lightness as at quality 85, colour in the finest steps, up to the detail a yard's paint has.
FINE_COLOUR = [[5, 3, 3, 5, 7, 12, 15, 18, 4, 4, 4, 6, 8, 17, 18, 17,
               4, 4, 5, 7, 12, 17, 21, 17, 4, 5, 7, 9, 15, 26, 24, 19,
               5, 7, 11, 17, 20, 33, 31, 23, 7, 11, 17, 19, 24, 31, 34, 28,
               15, 19, 23, 26, 31, 36, 36, 30, 22, 28, 29, 29, 34, 30, 31, 30],
               [1] * 10 + [4] * 54]


@functools.cache
def grid() -> tuple[int, int]:
    return round((PORT[3] - PORT[1]) / CELL_M), round((PORT[2] - PORT[0]) / CELL_M)


@functools.cache
def units() -> np.ndarray:
    """Middle, heading, length and whether on a chassis of every container and trailer."""
    sites = json.loads(SITES.read_text())
    rows = [(u[0], u[1], u[3], u[4], u[6] == "chassis", u[6] == "wagon") for s in sites.values() for u in s.get("units", [])]
    return np.array(rows, float)


def spot(xy: np.ndarray) -> np.ndarray:
    """Metres to pixels of the port's map, north row first."""
    xy = np.asarray(xy, float)
    return np.stack([(xy[..., 0] - PORT[0]) / CELL_M, (PORT[3] - xy[..., 1]) / CELL_M], -1)


@functools.cache
def wear() -> tuple[np.ndarray, np.ndarray]:
    """Over the whole port: what the paving is multiplied by, and how much of a faded white line lies on each cell."""
    h, w = grid()
    rng = np.random.default_rng(1771)
    big = 2  # drawn at twice the size and brought down, for thin soft marks
    patch, tyre, oil, line = (Image.new("L", (w * big, h * big), v) for v in (128, 0, 0, 0))
    pen = [ImageDraw.Draw(i) for i in (patch, tyre, oil, line)]
    u = units()
    u = u[(u[:, 0] > PORT[0]) & (u[:, 0] < PORT[2]) & (u[:, 1] > PORT[1]) & (u[:, 1] < PORT[3])]
    px = lambda xy: [tuple(p) for p in spot(xy) * big]  # noqa: E731
    way = lambda a: np.array([np.cos(a), np.sin(a)])  # noqa: E731

    def bar(at, a: float, long: float, wide: float) -> list:
        d, n = way(a) * long / 2, np.array([-np.sin(a), np.cos(a)]) * wide / 2
        return px(np.array([at - d - n, at + d - n, at + d + n, at - d + n]))

    near = np.radians(u[:, 2])
    s_xy = np.array([p[:3] for p in json.loads(LINE.read_text())["points"]], float)
    s_xy = s_xy[(s_xy[:, 0] > SEEN_S[0]) & (s_xy[:, 0] < SEEN_S[1]), 1:]
    # Half of the marks lie among the containers, and as many again along the track, where the train looks down on them.
    beside = lambda: s_xy[rng.integers(len(s_xy))] + rng.normal(0, 90, 2)  # noqa: E731
    rows = cKDTree(u[:, :2])
    for i in range(4600):  # repairs, square with the nearest row
        at = beside() if i % 4 == 0 else u[rng.integers(len(u)), :2] + rng.normal(0, 38, 2)
        k = rows.query(at)[1]
        long, wide = rng.uniform(3, 26), rng.uniform(2, 9)
        pen[0].polygon(bar(at, near[k] + (np.pi / 2) * rng.integers(2), long, wide), fill=int(128 + rng.choice((-1, -1, 1)) * rng.uniform(12, 46)))
    for i in range(5200):  # a truck's two wheel tracks, on a bend out of a row
        at = beside() if i % 2 else u[rng.integers(len(u)), :2] + rng.normal(0, 14, 2)
        a, turn = near[rows.query(at)[1]] + rng.normal(0, 0.12), rng.normal(0, 0.035)
        path = [at]
        for _ in range(int(rng.uniform(8, 26))):
            path.append(path[-1] + way(a) * 2.0)
            a += turn
        path = np.array(path)
        side = np.gradient(path, axis=0) @ np.array([[0, 1], [-1, 0]]) / 2.0
        for s in (-1.0, 1.0):
            pen[1].line(px(path + s * side), fill=int(rng.uniform(60, 170)), width=2)
    for x, y, turn, long, chassis, wagon in u:
        if wagon:
            continue
        a, at = np.radians(turn), np.array([x, y])
        for _ in range(rng.integers(0, 4)):  # drips where the tractor stands and by the wheels
            p = spot(at + way(a) * rng.choice((1, -1)) * (long / 2 + rng.uniform(-1.5, 4)) + rng.normal(0, 0.7, 2)) * big
            r = rng.uniform(0.35, 1.3) / CELL_M * big
            pen[2].ellipse((*(p - r), *(p + r * rng.uniform(0.7, 1.6))), fill=int(rng.uniform(70, 210)))
        if chassis:  # the two lines of its bay
            for s in (-1.75, 1.75):
                n = np.array([-np.sin(a), np.cos(a)]) * s
                if rng.random() < 0.8:
                    pen[3].line(px(np.array([at + n - way(a) * long * 0.55, at + n + way(a) * long * rng.uniform(0.3, 0.55)])), fill=int(rng.uniform(70, 200)), width=1)
    for _ in range(3000):
        p, r = spot(beside()) * big, rng.uniform(0.3, 1.1) / CELL_M * big
        pen[2].ellipse((*(p - r), *(p + r * rng.uniform(0.7, 1.6))), fill=int(rng.uniform(60, 190)))
    small = lambda i: np.asarray(i.resize((w, h), Image.BOX), np.float32)  # noqa: E731
    out = 1 + (small(patch) - 128) / 128 * 0.52
    cloud = mottle(h, w, 1 / CELL_M, 1771, scales_m=(9.0, 2.5))
    streak = mottle(h, w, 1 / CELL_M, 1772, scales_m=(5.0, 1.4))
    out *= np.clip(1 + 0.035 * cloud + 0.05 * streak, 0.6, 1.4)
    row, col = np.mgrid[0:h, 0:w].astype(np.float32) * CELL_M  # slabs, turned with the line
    a, slab = np.radians(-7.0), mottle(h, w, 1 / CELL_M, 1773, scales_m=(60.0, 22.0)) * 1.6 - 0.5  # only some of it is cast in slabs
    for c, step in ((col * np.cos(a) + row * np.sin(a), 7.6), (row * np.cos(a) - col * np.sin(a), 9.1)):
        out *= 1 - 0.10 * np.clip(slab, 0, 1) * (np.mod(c + 0.35 * streak, step) < CELL_M)
    out *= 1 - 0.34 * small(tyre) / 255
    out *= 1 - 0.55 * ndimage.gaussian_filter(small(oil), 0.7) / 255
    return out.astype(np.float32), small(line) / 255


@functools.cache
def stood_on() -> np.ndarray:
    """Over the port: 1 where a container or trailer stands, or its shadow lies."""
    h, w = grid()
    img = Image.new("L", (w, h))
    for x, y, turn, long, *_ in units():
        a = np.radians(turn)
        d, n = np.array([np.cos(a), np.sin(a)]) * (long / 2 + 0.8), np.array([-np.sin(a), np.cos(a)]) * 2.2
        ImageDraw.Draw(img).polygon([tuple(p) for p in spot(np.array([x, y]) + np.array([d + n, d - n, -d - n, n - d]))], fill=1)
    return np.asarray(img, np.float32)


def over(field: np.ndarray, box: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """The port's map read at each pixel of a tile's picture (north row first)."""
    h, w = shape
    x = box[0] + (np.arange(w) + 0.5) * (box[2] - box[0]) / w
    y = box[3] - (np.arange(h) + 0.5) * (box[3] - box[1]) / h
    col, row = (x - PORT[0]) / CELL_M - 0.5, (PORT[3] - y) / CELL_M - 0.5
    return ndimage.map_coordinates(field, np.meshgrid(row, col, indexing="ij"), order=1, mode="nearest")


def unwoven(img: np.ndarray) -> np.ndarray:
    """The aerial without the pattern it was exported with: what is alike in every square of WEAVE_PX, taken off."""
    h, w = img.shape[:2]
    fine = np.clip(img - ndimage.gaussian_filter(img, (12, 12, 0)), -12, 12)
    high, wide = h // WEAVE_PX, w // WEAVE_PX
    squares = fine[:high * WEAVE_PX, :wide * WEAVE_PX].reshape(high, WEAVE_PX, wide, WEAVE_PX, -1)
    weave = np.median(squares, axis=(0, 2))
    return img - np.tile(weave, (high + 1, wide + 1, 1))[:h, :w]


def read_past(naip: np.ndarray, px_m: float, boxes: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """How light the ground is and how warm, from the aerial's grey pixels alone, with the ground
    under containers, cars and roofs filled in from what lies round them. boxes: where the containers of sites_port.json stand."""
    img = unwoven(naip.astype(np.float32))
    light, warm = img.mean(-1), img[..., 0] - img[..., 2]
    ground = (np.ptp(img, axis=-1) < COLOURED) & (light > 40) & (light < BRIGHT)
    if boxes is not None:
        ground &= ~boxes
    ground = ndimage.binary_erosion(ground).astype(np.float32)
    done, got = ground.copy(), [light * ground, warm * ground]
    for reach in (READ_M, 4 * READ_M, 60 * READ_M):
        weight = ndimage.gaussian_filter(ground, reach / px_m)
        share = (1 - done) * (np.clip(weight / 0.15, 0, 1) if reach < 60 * READ_M else 1)
        for k, v in enumerate((light, warm)):
            got[k] += share * ndimage.gaussian_filter(v * ground, reach / px_m) / np.maximum(weight, 1e-6)
        done += share
    size = 2 * round(EVEN_M / px_m / 2) + 1
    return ndimage.median_filter(got[0], size), ndimage.gaussian_filter(got[1], 2 * READ_M / px_m)


def paving(naip: np.ndarray, box: np.ndarray, px_m: float) -> np.ndarray:
    """sRGB picture of the paving over a tile."""
    light, warm = read_past(naip, px_m, over(stood_on(), box, naip.shape[:2]) > 0.2)
    base = np.stack([np.interp(light, LEVELS, ALBEDO[:, k]) for k in range(3)], -1)
    dust = np.clip((warm - DUST_WARM[0]) / (DUST_WARM[1] - DUST_WARM[0]), 0, 1)[..., None]
    base *= 1 + dust * (DUST - 1)
    marks, lines = (over(f, box, light.shape)[..., None] for f in wear())
    base = base * marks
    base += 0.6 * lines * (np.array([0.42, 0.42, 0.40]) - base)
    linear = np.clip(base / GAIN, 0, 1)
    return 255 * np.where(linear <= 0.0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - 0.055)


def paved(xy: np.ndarray) -> np.ndarray:
    """Whether each place lies in the port's yards."""
    land = shapely.MultiPolygon([shapely.Polygon(LAND), shapely.Polygon(POST)])
    return shapely.contains_xy(land, *np.asarray(xy, float)[:, :2].T)


def check() -> None:
    naip = np.full((120, 200, 3), 120, np.uint8)
    naip[40:60, 50:90] = (30, 60, 160)  # a blue container
    light, _ = read_past(naip, 0.6)
    assert np.abs(light - 120).max() < 1, "the ground's light goes on under a container"
    assert (np.diff(ALBEDO, axis=0) > 0).all(), "lighter ground is painted lighter"
    print("yard paving check passes")


if __name__ == "__main__":
    check()
