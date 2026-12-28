"""The ground picture of the far world: what each 6 m of it is made of, drawn, for each stretch of track.

  kinds    parks, woods, marsh, sand, parking and so on from the map, the rest by what kind of surface the aerial
           shows there: grass, dry ground, and five steps of paving (open_air_ground.py LOT_STEPS)
  paints   the same dark ones as the near tiles', with grain; sim/src/config.js paintGain lifts both
The aerial is read once for the whole line and balanced in one go, so no stretch differs from its neighbour in tone. It
says what lies where, and no pixel of it is in a picture.

Aerial: USGS National Map NAIP Plus, public domain (pipeline/fetch_ortho.py). Map: Overture Maps (ODbL).
Reads  data/far_world/ground.npz and map/
Writes data/far_world/aerial.png (guide only, never shipped), picture_<where the stretch begins>.png, and beside it
       picture_<...>.npz: its box, and the stretch's ground as vertices and triangles
Run    uv run --no-project --with numpy --with shapely --with pyarrow --with pillow --with scipy --with certifi
           python pipeline/far_world_picture.py [STRETCH_START ...]
       every stretch when none is named; --check runs only the self-check
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import shapely
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]
import build_centerline as bc  # noqa: E402
import far_world_ground as fg  # noqa: E402
import fetch_ortho  # noqa: E402
import open_air_ground as og  # noqa: E402
import red_line_ground as rg  # noqa: E402
import shoreline as sh  # noqa: E402
import yard_paving  # noqa: E402
from above_ground_textures import ORTHO_ALBEDO  # noqa: E402
from far_world_roads import lines_of  # noqa: E402
from fresh import loaded_hash, stamp  # noqa: E402

loaded_hash(Path(__file__))

Image.MAX_IMAGE_PIXELS = None
PX_M, TILE_PX = 6.0, 2400
# Past the line's end at Richmond the far ground lies right against the last near tile's. Its picture there is the near
# tile's own, which reaches past the end: whole for the first metres, then fading out, and from SIDE_M inside its other edges.
END_START, END_TILE = 39000.0, rg.OUT / "near_s42000"
END_FULL_M, END_FADED_M, END_SIDE_M, END_BEFORE_M = 90.0, 230.0, 60.0, 20.0
AERIAL = fg.OUT / "aerial.png"
GREEN, WARM, WOOD_LIGHT = 5.0, 7.0, 80.0  # 2g - r - b, r - b, and how dark a green thing is a tree
SOFT_PX = 1.0
PLANTED_PX = 2            # in the port green narrower than twice this each way is a container
SHORE_PX = 2              # the water's own colour reaches this far over the shore in the aerial
LAWN, STRAW = ((33, 42, 27), (40, 49, 33), (56, 58, 40)), ((62, 57, 48), (71, 66, 55), (80, 73, 57), (55, 59, 41))
WOOD, SCRUB = ((24, 32, 21), (30, 38, 25), (36, 44, 29)), ((40, 46, 31), (55, 56, 41), (62, 58, 46))
# (the map's classes, their paints, whether dry ground in the aerial stays dry there), the later ones over the earlier
MAPPED = (
    (("grassland", "meadow", "farmland"), STRAW, False),
    (("scrub", "shrubbery"), SCRUB, False),
    (("wetland",), ((44, 48, 36), (52, 53, 42), (60, 57, 47)), False),
    (("sand", "beach"), ((106, 100, 84), (98, 92, 78)), False),
    (("park", "grass", "golf_course", "cemetery", "fairway", "village_green", "recreation_ground"), LAWN, True),
    (("pitch", "green", "tee"), ((37, 50, 31), (42, 54, 34)), False),
    (("wood", "forest"), WOOD, False),
    (("bunker",), ((110, 104, 88),), False),
    (("parking",), ((54, 55, 54), (58, 59, 58), (62, 62, 60)), False),
)
SEED = 1184


def size_of(box: tuple[float, ...]) -> tuple[int, int]:
    return round((box[2] - box[0]) / PX_M), round((box[3] - box[1]) / PX_M)


def balance(img: np.ndarray, ours: np.ndarray) -> np.ndarray:
    """The aerial as ground colour, as above_ground_textures.as_albedo() does it, measured on our own ground only."""
    lin = (img[ours][::7].astype(np.float32) / 255) ** 2.2
    spread = lin.max(1) - lin.min(1)
    grey = lin[spread <= np.median(spread)].mean(0)
    gain = grey.mean() / grey
    gain = gain * ORTHO_ALBEDO / np.median((lin * gain).mean(1))
    table = np.clip((np.arange(256)[:, None] / 255) ** 2.2 * gain, 0, 1) ** (1 / 2.2) * 255
    return np.stack([table[:, k].astype(np.uint8)[img[..., k]] for k in range(3)], -1)


def aerial(line: rg.Line, ground: fg.Ground) -> Image.Image:
    """The whole line's, PX_M to the pixel, north up."""
    if AERIAL.exists():
        return Image.open(AERIAL).convert("RGB")
    w, h = size_of(ground.box)
    out = Image.new("RGB", (w, h))
    for x in range(0, w, TILE_PX):
        for y in range(0, h, TILE_PX):
            tw, th = min(TILE_PX, w - x), min(TILE_PX, h - y)
            west, north = ground.box[0] + x * PX_M, ground.box[3] - y * PX_M
            lon0, lat0, lon1, lat1 = rg.lonlat_box(line, west, north - th * PX_M, west + tw * PX_M, north)
            got = rg.retry(fetch_ortho.export, lon0, lat0, lon1, lat1, tw, round(tw * (lat1 - lat0) / (lon1 - lon0)))
            out.paste(got.resize((tw, th), Image.BILINEAR), (x, y))
    img = np.asarray(out)
    made = Image.fromarray(balance(img, ours(ground)))
    made.save(AERIAL)
    return made


def ours(ground: fg.Ground) -> np.ndarray:
    """Which pixels of the whole line's box lie on our ground."""
    w, h = size_of(ground.box)
    x, y = ground.box[0] + (np.arange(w) + 0.5) * PX_M, ground.box[3] - (np.arange(h) + 0.5) * PX_M
    c, r = (np.floor(v / fg.CELL_M).astype(int) - low for v, low in zip((x, y), ground.surface.low))
    of = np.pad(ground._of, 1, constant_values=-1)  # a pixel past the last cell lies on no ground
    return (of >= 0)[np.ix_(np.clip(c + 1, 0, of.shape[0] - 1), np.clip(r + 1, 0, of.shape[1] - 1))].T


class Canvas:
    """One stretch's picture while it is being painted. at: its first column and row in the whole line's."""

    def __init__(self, box: tuple[float, ...], at: tuple[int, int], whole: tuple[int, int]) -> None:
        self.box, (self.w, self.h) = box, size_of(box)
        self.grain = 0.6 * self.noise(whole, at, 3) + 0.4 * self.noise(whole, at, 12)
        self.img = np.zeros((self.h, self.w, 3), np.float32)

    def noise(self, whole: tuple[int, int], at: tuple[int, int], px: int) -> np.ndarray:
        """Soft noise px wide, cut from one sheet for the whole line so that it runs on over a stretch's edge."""
        sheet = np.random.default_rng(SEED + px).random((whole[1] // px + 2, whole[0] // px + 2), np.float32)
        y, x = (np.arange(a, a + n, dtype=np.float32) / px for a, n in ((at[1], self.h), (at[0], self.w)))
        return ndimage.map_coordinates(sheet, np.meshgrid(y, x, indexing="ij"), order=1)

    def paint(self, where: np.ndarray, colours: tuple) -> None:
        k = np.clip(((self.grain - 0.2) / 0.6 * len(colours)).astype(int), 0, len(colours) - 1)
        self.img[where] = np.array(colours, np.float32)[k[where]]

    def mask(self, shapes: list) -> np.ndarray:
        im = Image.new("1", (self.w, self.h))
        draw = ImageDraw.Draw(im)
        ring = lambda r: [((x - self.box[0]) / PX_M, (self.box[3] - y) / PX_M) for x, y in np.asarray(r.coords)[:, :2]]  # noqa: E731
        for p in (p for s in shapes for p in sh.polygons(s)):
            draw.polygon(ring(p.exterior), fill=1)
            for hole in p.interiors:
                draw.polygon(ring(hole), fill=0)
        return np.asarray(im)


def mapped(line: rg.Line) -> dict[str, np.ndarray]:
    """The map's areas by class, in the track's metres."""
    out: dict[str, list] = {}
    for name in ("land", "land_use", "infrastructure"):
        rows = pq.read_table(fg.OUT / "map" / f"{name}.parquet", columns=["class", "wkb"]).to_pylist()
        for r, g in zip(rows, lines_of(line.frame, [r["wkb"] for r in rows])):
            if g.geom_type.endswith("Polygon"):
                out.setdefault(r["class"], []).append(g)
    return {k: np.array(v) for k, v in out.items()}


def picture(photo: np.ndarray, canvas: Canvas, areas: dict[str, np.ndarray], water: np.ndarray) -> Image.Image:
    soft = np.stack([ndimage.gaussian_filter(photo[..., k].astype(np.float32) * og.FAR_PHOTO[k], SOFT_PX) for k in range(3)], -1)
    r, g, b = np.moveaxis(soft, -1, 0)
    light = soft.mean(-1)
    green, dry = 2 * g - r - b > GREEN, (r - b > WARM) & (light < og.DRY_MAX_LUM)
    steps = np.clip(np.searchsorted([t for t, _ in og.LOT_STEPS], light, side="right") - 1, 0, len(og.LOT_STEPS) - 1)
    canvas.img[:] = np.array([c for _, c in og.LOT_STEPS], np.float32)[steps]
    canvas.paint(dry, STRAW)
    canvas.paint(green, LAWN)
    canvas.paint(green & (light < WOOD_LIGHT), WOOD)
    sheet = shapely.box(*canvas.box)
    for classes, colours, keep_dry in MAPPED:
        here = [g[shapely.intersects(g, sheet)] for g in (areas[c] for c in classes if c in areas)]
        on = canvas.mask([s for g in here for s in g])
        canvas.paint(on & ~dry if keep_dry else on, colours)
    # The port is paved: grey as the near tiles paint it, but for planting too wide to be a container.
    if (yard := canvas.mask([shapely.Polygon(yard_paving.FAR_LAND)])).any():
        planted = ndimage.binary_opening(green, iterations=PLANTED_PX)
        share = ndimage.gaussian_filter((yard & ~planted).astype(np.float32), yard_paving.FAR_SOFT_M / PX_M / 2)[..., None]
        paint = np.stack([np.interp(light, yard_paving.FAR_LEVELS, [c[k] for c in yard_paving.FAR_PAINT]) for k in range(3)], -1)
        canvas.img = canvas.img * (1 - share) + paint * (0.92 + 0.16 * canvas.grain[..., None]) * share
    speckle = np.random.default_rng(SEED).random((canvas.h, canvas.w), np.float32)
    img = canvas.img * (0.93 + 0.14 * speckle)[..., None]
    wet = ndimage.binary_dilation(canvas.mask(water[shapely.intersects(water, sheet)]), iterations=SHORE_PX)
    if wet.any() and not wet.all():
        img = img[tuple(ndimage.distance_transform_edt(wet, return_distances=False, return_indices=True))]
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))


def ease(v: np.ndarray) -> np.ndarray:
    """0 to 1 without a kink at either end."""
    v = np.clip(v, 0, 1)
    return v * v * (3 - 2 * v)


def past_the_end(img: np.ndarray, box: tuple[float, ...], near: Image.Image, near_box: np.ndarray, end: np.ndarray, way: np.ndarray) -> np.ndarray:
    """A far picture with the near picture's colours of the same places past the line's end (a point, and where the line heads there)."""
    row, col = int(np.ceil((box[3] - near_box[3]) / PX_M)), int(np.ceil((near_box[0] - box[0]) / PX_M))
    west, north = box[0] + col * PX_M, box[3] - row * PX_M
    w, h = int((near_box[2] - west) // PX_M), int((north - near_box[1]) // PX_M)
    sx, sy = near.width / (near_box[2] - near_box[0]), near.height / (near_box[3] - near_box[1])
    cut = ((west - near_box[0]) * sx, (near_box[3] - north) * sy, (west - near_box[0] + w * PX_M) * sx, (near_box[3] - north + h * PX_M) * sy)
    colours = np.asarray(near.resize((w, h), Image.BOX, cut), float)
    x, y = np.meshgrid(west + (np.arange(w) + 0.5) * PX_M, north - (np.arange(h) + 0.5) * PX_M)
    past = (x - end[0]) * way[0] + (y - end[1]) * way[1]
    inside = np.minimum.reduce([x - near_box[0], near_box[2] - x, y - near_box[1], near_box[3] - y])
    share = (ease((END_FADED_M - past) / (END_FADED_M - END_FULL_M)) * ease(inside / END_SIDE_M) * (past > -END_BEFORE_M))[..., None]
    out = img.copy()
    part = out[row:row + h, col:col + w]
    out[row:row + h, col:col + w] = (part * (1 - share) + colours * share).round().astype(np.uint8)
    return out


def at_the_end(img: Image.Image, box: tuple[float, ...]) -> Image.Image:
    """past_the_end() for Richmond's stretch."""
    line = np.array(json.loads((ROOT / "assets" / "sf" / "centerline_red.json").read_text())["points"])[:, 1:3]
    way = line[-1] - line[-12]
    near = Image.open(END_TILE.with_suffix(".jpg")).convert("RGB")
    return Image.fromarray(past_the_end(np.asarray(img), box, near, np.load(END_TILE.with_suffix(".npz"))["box"], line[-1], way / np.hypot(*way)))


def make(wanted: list[float]) -> None:
    line, ground = rg.Line(), fg.load()
    photo, whole = aerial(line, ground), size_of(ground.box)
    areas, water = mapped(line), np.array(ground.shore.pieces)
    for start in wanted or np.unique(ground.stretch):
        cells = ground.cells[ground.stretch == start] * fg.CELL_M
        # whole pixels of the line's sheet, at least a cell round the stretch
        first = np.floor(((cells[:, 0].min() - fg.CELL_M - ground.box[0]) / PX_M, (ground.box[3] - cells[:, 1].max() - 2 * fg.CELL_M) / PX_M)).astype(int)
        last = np.ceil(((cells[:, 0].max() + 2 * fg.CELL_M - ground.box[0]) / PX_M, (ground.box[3] - cells[:, 1].min() + fg.CELL_M) / PX_M)).astype(int)
        first, last = np.maximum(first, 0), np.minimum(last, whole)
        box = (ground.box[0] + first[0] * PX_M, ground.box[3] - last[1] * PX_M, ground.box[0] + last[0] * PX_M, ground.box[3] - first[1] * PX_M)
        path = fg.OUT / f"picture_{start:.0f}.npz"
        img = picture(np.asarray(photo.crop((*first, *last))), Canvas(box, tuple(first), whole), areas, water)
        img = at_the_end(img, box) if start == END_START else img
        img.save(path.with_suffix(".png"))
        verts, faces = fg.drawn(ground, ground.stretch == start)
        np.savez_compressed(path, box=np.array(box), verts=verts, faces=faces)
        stamp(path, Path(__file__), float(start), float(start + fg.STRETCH_M))
        bc.log(f"  {path.stem}: {img.width} x {img.height}, {len(faces)} triangles of ground")


def check() -> None:
    a = Canvas((0, 0, 60, 60), (0, 0), (20, 20))
    b = Canvas((60, 0, 120, 60), (10, 0), (20, 20))
    both = Canvas((0, 0, 120, 60), (0, 0), (20, 20))
    assert np.allclose(np.hstack([a.grain, b.grain]), both.grain, atol=1e-5), "the grain runs on from stretch to stretch"
    grey, red = np.full((100, 100, 3), 100, np.uint8), Image.new("RGB", (400, 400), (200, 0, 0))
    far = past_the_end(grey, (0, 0, 600, 600), red, np.array([100.0, 100, 500, 500]), np.array([300.0, 200]), np.array([0.0, 1]))
    at = lambda x, y: far[int((600 - y) / PX_M), int(x / PX_M)].tolist()  # noqa: E731
    assert at(300, 250) == [200, 0, 0] and at(300, 150) == at(300, 550) == at(50, 250) == [100] * 3, "the near colours past the end, and only there"
    on = a.mask([shapely.box(0, 0, 30, 60)])
    assert on[:, :4].all() and not on[:, 6:].any(), "east is right"


if __name__ == "__main__":
    check()
    if "--check" not in sys.argv:
        make([float(a) for a in sys.argv[1:]])
