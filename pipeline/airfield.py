"""Plans San Francisco airport's airfield: paving, runways and their paint, from the terminals to the bay.

  ground   the far world's (pipeline/far_world_ground.py), which meets the near tiles at their edge. These cells are
           taken out of the older far ground (blender/build_red_ground.py), so nothing lies there twice. At their
           outer corners they have the older ground's height, and past the airport's edge its colours
  paving   everything but the islands of dry grass between the runways. An island is where the aerial is warmer than
           GRASS_WARM. On the near tiles the aprons and taxiways are paved over too, and what is neither warm nor
           green in the aerial, up to the streets
  paint    runways as FAA AC 150/5340-1M, Standards for Airport Markings, has them for a precision runway 200 ft wide:
           https://www.faa.gov/documentLibrary/media/Advisory_Circular/150-5340-1M-Chg-1-Airport-Markings.pdf
           (chapter 2 and figure A-1). Taxiways have their yellow middle line
  picture  drawn, PX_M to the pixel: runways, taxiways, worn asphalt and concrete in a plain grey each, with drawn grain.
           Nothing of the aerial itself is in the picture

Runways, taxiways and aprons: Overture Maps (pipeline/fetch_overture.py, ODbL). Aerial: USDA NAIP, public domain.
Reads  data/open_air/<stretch>/freeway.json (the roads on low decks), data/far_world/ground.npz, map/infrastructure.parquet and map/roads.parquet, data/red_line/ground (near tiles, older far ground)
Writes data/airfield/plan.npz, paving.png, grass.png and verge.png for blender/build_airfield.py
"""
from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path

import contourpy
import numpy as np
import pyarrow.parquet as pq
import shapely
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.spatial import cKDTree
from shapely import affinity

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]
import build_centerline as bc  # noqa: E402
import far_world_ground as fg  # noqa: E402
import red_line_ground as rg  # noqa: E402
from fresh import loaded_hash, stamp  # noqa: E402
from ground_under import near_ground  # noqa: E402
from on_ground import laid  # noqa: E402
from shoreline import polygons  # noqa: E402

loaded_hash(Path(__file__))

OUT = ROOT / "data" / "airfield"
OLDER = ("far_south", "far_millbrae")  # the older far ground round the airfield
FT = 0.3048
# The airport from US 101 to the bay, in the track's metres. Roughly on the freeway, whose east edge is the true one (site()).
SITE = shapely.Polygon([(2850, -10900), (2850, -11700), (2900, -12180), (3133, -12946), (3297, -13416), (3483, -13798), (3833, -14121), (4207, -14356),
                        (4533, -14621), (4673, -14724), (5000, -14533), (5400, -14533), (7300, -14533), (7300, -10900)])
FREEWAY_M, RAMP_M, RAMP_NEAR_M, VERGE_M = 14.0, 5.0, 45.0, 30.0  # half widths of 101's two roads and its ramps, which ramps, and gaps closed
PX_M = 2.5
VERGE_PX_M = 12.0  # the older far ground's own pixels
GRASS_WARM, GRASS_LEAST_M2 = 6.0, 900.0   # red less blue in the aerial; no smaller islands
PLANTS_GREEN, PLANTS_LEAST_M2 = 2.5, 60.0  # green over the mean of red and blue: the planted beds between the ramps
PAVING_M, PAINT_M = 0.07, 0.11            # over the ground; the streets of the near tiles lie higher
CLOSE_M = 40.0                            # gaps this wide between aprons and taxiways are paved too
DECK_LOW_M = 0.6                          # a road deck this low over the ground has no paving under it
LINES_M = 330.0                           # this near the track pipeline/sfo_apron.py paints the taxiways' lines
TAXIWAY_M, SHOULDER_M = 22.9, 10.0        # 75 ft (FAA AC 150/5300-13B, design group V), shoulders ASSUMED
# The paving's greys (sRGB before config.js paintGain, which is warm), ASSUMED, by eye: runways, taxiways, worn asphalt, concrete.
GREYS = ((48, 49, 51), (58, 59, 61), (67, 68, 70), (75, 76, 78))
CONCRETE_LIGHT = 115.0  # the aerial is lighter than this where the paving is concrete
STRAW = ((62, 57, 48), (71, 66, 55), (80, 73, 57), (66, 62, 46))  # dry grass, as open_air_ground.py PATCHES
# Each runway's two names with the side its thresholds lie on, and its ends in the track's metres (to find it on the map).
RUNWAYS = (("10L", "28R", (3685, -12005), (6797, -13649)), ("10R", "28L", (3711, -12278), (6693, -13853)),
           ("1R", "19L", (4854, -14341), (5999, -12162)), ("1L", "19R", (4697, -14145), (5693, -12253)))
RUNWAY_M = 200 * FT
# The numbers and letters as strokes on a grid 2 wide and 4 high. ASSUMED: plainer than figure A-6's, at its height.
GLYPHS = {"0": [[(0, 0), (2, 0), (2, 4), (0, 4), (0, 0)]], "1": [[(1, 0), (1, 4), (0.3, 3.3)]], "2": [[(0, 3), (0, 4), (2, 4), (2, 2.2), (0, 0), (2, 0)]],
          "8": [[(0, 0), (2, 0), (2, 4), (0, 4), (0, 0)], [(0, 2), (2, 2)]], "9": [[(2, 2), (0, 2), (0, 4), (2, 4), (2, 0), (0, 0)]],
          "L": [[(0, 4), (0, 0), (2, 0)]], "R": [[(0, 0), (0, 4), (2, 4), (2, 2), (0, 2)], [(0.9, 2), (2, 0)]]}
GLYPH_HIGH_FT, GLYPH_WIDE_FT, STROKE_FT = 60, 20, 5
NAME_FT = 20 + 150 + 40  # the name begins this far from the threshold, past its stripes


def mapped(line: rg.Line) -> dict[str, list]:
    """The map's airport shapes by class, in the track's metres."""
    out: dict[str, list] = {}
    for r in pq.read_table(fg.OUT / "map" / "infrastructure.parquet").to_pylist():
        if r["subtype"] == "airport":
            g = shapely.transform(shapely.from_wkb(r["wkb"]), lambda p: line.frame.en(p[:, ::-1]))
            if g.intersects(SITE):
                out.setdefault(r["class"], []).append(g)
    return out


def site(line: rg.Line) -> shapely.Polygon:
    """The airport up to US 101's east edge: what is left of SITE without the freeway and the ramps beside it."""
    main, ramps = [], []
    for r in pq.read_table(fg.OUT / "map" / "roads.parquet", filters=[("class", "=", "motorway")]).to_pylist():
        g = shapely.transform(shapely.from_wkb(r["wkb"]), lambda p: line.frame.en(p[:, ::-1]))
        if g.distance(SITE) < 200:
            (ramps if "is_link" in str(r["road_flags"]) else main).append(g)
    main = shapely.union_all(main)
    beside = shapely.union_all(ramps).intersection(main.buffer(RAMP_NEAR_M))
    freeway = shapely.union_all([main.buffer(FREEWAY_M), beside.buffer(RAMP_M)]).buffer(VERGE_M).buffer(-VERGE_M)
    return max(polygons(SITE.difference(freeway)), key=lambda p: p.area)


def older_ground(ground: fg.Ground, mine: np.ndarray) -> Image.Image:
    """Sets the outer corners of the cells to the older far ground's height, so that no step is left between the two.
    Gives that ground's colours over the cells' box, VERGE_PX_M to the pixel."""
    tiles = [(d["verts"], d["box"], np.asarray(Image.open(rg.OUT / f"{n}_shore.jpg").convert("RGB"))) for n in OLDER for d in [np.load(rg.OUT / f"{n}_shore.npz")]]
    cells = ground.cells[mine]
    others = {tuple(c) for c in (cells[:, None] + [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1)]).reshape(-1, 2).tolist()} - {tuple(c) for c in cells.tolist()}
    outer = {(i + a, j + b) for i, j in others for a in (0, 1) for b in (0, 1)}
    theirs: dict[tuple[int, int], float] = {}
    for verts, _, _ in tiles:
        at = verts[np.abs(verts[:, :2] / fg.CELL_M - np.round(verts[:, :2] / fg.CELL_M)).max(1) < 0.001]
        for c, z in zip(np.round(at[:, :2] / fg.CELL_M).astype(int).tolist(), at[:, 2].tolist()):
            theirs[tuple(c)] = max(z, theirs.get(tuple(c), -np.inf))
    corner = np.round(ground.verts[:, :2] / fg.CELL_M).astype(int)
    used = np.unique(ground.quads[mine])
    for k in used[[tuple(c) in outer and tuple(c) in theirs for c in corner[used].tolist()]]:
        ground.verts[k, 2] = ground.surface.z[tuple(corner[k] - ground.surface.low)] = theirs[tuple(corner[k].tolist())]
    x0, y0, x1, y1 = verge_box(cells)
    x, y = np.meshgrid(np.arange(x0, x1, VERGE_PX_M) + VERGE_PX_M / 2, np.arange(y1, y0, -VERGE_PX_M) - VERGE_PX_M / 2)
    far = np.array([cKDTree(verts[:, :2]).query(np.column_stack([x.ravel(), y.ravel()]))[0] for verts, _, _ in tiles])
    out = np.zeros((x.size, 3), np.uint8)
    for k, (_, box, photo) in enumerate(tiles):
        on = far.argmin(0) == k
        col = ((x.ravel()[on] - box[0]) / (box[2] - box[0]) * photo.shape[1]).astype(int).clip(0, photo.shape[1] - 1)
        row = ((box[3] - y.ravel()[on]) / (box[3] - box[1]) * photo.shape[0]).astype(int).clip(0, photo.shape[0] - 1)
        out[on] = photo[row, col]
    return Image.fromarray(out.reshape(*x.shape, 3))


# ------------------------------------------------------------------ paint, in feet from a threshold: along the runway, and across it
def bar(along: float, across: float, long: float, wide: float) -> shapely.Polygon:
    return shapely.box(along, across, along + long, across + wide)


def name_marks(name: str) -> list[shapely.Geometry]:
    """The number, and the letter under it, read by a pilot coming in: they stand upright looking along the runway."""
    out = []
    rows = [(name[-1], NAME_FT), (name[:-1], NAME_FT + 60 + 20)]
    for text, along in rows:
        step = GLYPH_WIDE_FT + 15
        for k, c in enumerate(text):
            middle = (k - (len(text) - 1) / 2) * step
            for stroke in GLYPHS[c]:
                p = [(along + y * GLYPH_HIGH_FT / 4, -(middle + (x - 1) * GLYPH_WIDE_FT / 2)) for x, y in stroke]
                out.append(shapely.LineString(p).buffer(STROKE_FT / 2, cap_style="square", join_style="mitre"))
    return out


def end_marks(name: str, half: float) -> list[shapely.Geometry]:
    """What is painted at one end: threshold stripes, name, touchdown zone and aiming point. half: to the runway's middle."""
    out = name_marks(name)
    for side in (1, -1):
        for k in range(8):  # sixteen stripes on 200 ft, the two at the middle twice as far apart
            out.append(stripe(side, 20, 150, 5.75 + k * 11.5, 5.75))
        out.append(stripe(side, 1020, 150, 36, 30))
        for start, count in ((500, 3), (1500, 2), (2000, 2), (2500, 1), (3000, 1)):
            if start + 75 < half - 900:
                out += [stripe(side, start, 75, 36 + k * 11, 6) for k in range(count)]
    return out


def stripe(side: int, along: float, long: float, inner: float, wide: float) -> shapely.Polygon:
    """One stripe on the left (1) or the right (-1) of the runway's middle, its near edge inner ft from it."""
    return bar(along, inner if side > 0 else -inner - wide, long, wide)


def runway_marks(a: np.ndarray, b: np.ndarray, names: tuple[str, str]) -> shapely.Geometry:
    """All white paint between two thresholds, in the track's metres."""
    long = float(np.hypot(*(b - a))) / FT
    marks = [bar(0, side * 100 - (3 if side > 0 else 0), long, 3) for side in (1, -1)]
    first = NAME_FT + 60 + 20 + 60 + 40  # after the name
    n = int((long - 2 * first + 80) // 200)
    gap = (long - 2 * first - n * 120) / max(n - 1, 1)
    marks += [bar(first + k * (120 + gap), -1.5, 120, 3) for k in range(n)]
    marks += end_marks(names[0], long / 2)
    marks += [affinity.rotate(m, 180, origin=(long / 2, 0)) for m in end_marks(names[1], long / 2)]
    way = (b - a) / np.hypot(*(b - a)) * FT
    return affinity.affine_transform(shapely.union_all(marks), [way[0], -way[1], way[1], way[0], *a])


def chevrons(a: np.ndarray, b: np.ndarray) -> shapely.Geometry:
    """Yellow chevrons on a stopway from the runway's end a to b, pointing at the runway, 100 ft apart and 3 ft wide."""
    long = float(np.hypot(*(b - a)))
    way = (b - a) / long
    left = np.array([-way[1], way[0]])
    half = RUNWAY_M / 2 - 3
    out = [shapely.LineString([a + way * (d + half) + left * half, a + way * d, a + way * (d + half) - left * half]).buffer(1.5 * FT, cap_style="flat", join_style="mitre")
           for d in np.arange(3, long, 100 * FT)]
    strip = shapely.LineString([a, b]).buffer(RUNWAY_M / 2, cap_style="flat")
    return shapely.union_all(out).intersection(strip)


class Field:
    """The airfield's surfaces as shapes: runways, all paving, the islands of grass, white and yellow paint."""

    def __init__(self, shapes: dict[str, list], warm: np.ndarray, box: tuple[float, ...]) -> None:
        lines = shapes["runway"]
        self.white, strips = [], []
        for west, east, *ends in RUNWAYS:
            names, (a, b) = (west, east), np.array(ends, float)
            main = min(lines, key=lambda g: abs(g.length - np.hypot(*(b - a))) + g.distance(shapely.Point(a)) + g.distance(shapely.Point(b)))
            p, q = np.array(main.coords[0]), np.array(main.coords[-1])
            p, q = (p, q) if np.hypot(*(p - a)) < np.hypot(*(q - a)) else (q, p)
            assert np.hypot(*(p - a)) < 150 and np.hypot(*(q - b)) < 150, f"runway {names} is not where it was"
            self.white.append(runway_marks(p, q, names))
            strips.append(shapely.LineString([p, q]).buffer(RUNWAY_M / 2, cap_style="flat"))
        before = [shapely.LineString(g.coords).buffer(RUNWAY_M / 2, cap_style="flat") for g in (*lines, *shapes.get("stopway", []))]
        main_two = shapely.union_all(strips[:2])  # the longer pair's paint runs on where they cross
        self.white = shapely.union_all([*self.white[:2], *(shapely.difference(w, main_two) for w in self.white[2:])])
        self.runways = shapely.union_all([*strips, *before])
        taxi = [g for g in shapes["taxiway"] if g.geom_type == "LineString"]
        aprons = [g for g in shapes["apron"] if g.geom_type == "Polygon"]
        self.taxiways = shapely.union_all([g.buffer(TAXIWAY_M / 2 + SHOULDER_M) for g in taxi])
        self.lanes = shapely.union_all([g.buffer(TAXIWAY_M / 2) for g in taxi])
        self.yellow = shapely.union_all([g.buffer(0.15, cap_style="flat") for g in taxi]).difference(self.runways)
        self.yellow = shapely.union_all([self.yellow, *(self.stopway(g, strips) for g in shapes.get("stopway", []))])
        self.aprons = shapely.union_all([*aprons, self.taxiways]).buffer(CLOSE_M).buffer(-CLOSE_M)
        self.grass = islands(warm - GRASS_WARM, box).difference(shapely.union_all([self.runways.buffer(5), self.lanes, *aprons]))
        self.grass = shapely.union_all([p for p in polygons(self.grass.buffer(-3).buffer(3), GRASS_LEAST_M2)]).simplify(0.5)

    @staticmethod
    def stopway(g: shapely.LineString, strips: list) -> shapely.Geometry:
        p = np.array([g.coords[0], g.coords[-1]])
        runways = shapely.union_all(strips)
        near = [runways.distance(shapely.Point(q)) for q in p]
        return chevrons(*(p if near[0] < near[1] else p[::-1]))


def islands(more: np.ndarray, box: tuple[float, ...]) -> shapely.Geometry:
    """Where a picture is more than 0, as shapes. Row 0 in the north."""
    h, w = more.shape
    x, y = box[0] + (np.arange(w) + 0.5) * PX_M, box[3] - (np.arange(h) + 0.5) * PX_M
    made = contourpy.contour_generator(x, y[::-1], more[::-1], fill_type="OuterOffset").filled(0, 1e9)
    return shapely.union_all([shapely.Polygon(p[o[0]:o[1]], [p[a:b] for a, b in zip(o[1:], o[2:]) if b - a > 3]).buffer(0) for p, o in zip(*made) if o[1] > 3])


def aerial(line: rg.Line, box: tuple[float, ...]) -> np.ndarray:
    """The public aerial over the box at PX_M, row 0 in the north: a guide only, never drawn."""
    path = OUT / "naip.jpg"
    rg.photo(line, box, PX_M, path)
    size = (round((box[2] - box[0]) / PX_M), round((box[3] - box[1]) / PX_M))
    return np.asarray(Image.open(path).convert("RGB").resize(size, Image.BILINEAR)).astype(np.float32)


def paving_picture(photo: np.ndarray, field: Field, box: tuple[float, ...]) -> Image.Image:
    """Areas of plain grey with drawn grain: runways and taxiways from the map. The aerial only says where the rest is concrete."""
    light = ndimage.gaussian_filter(ndimage.median_filter(photo.mean(-1), 11), 5)
    drawn = Image.fromarray(np.where(light > CONCRETE_LIGHT, 3, 2).astype(np.uint8))
    for shape, grey in ((field.lanes, 1), (field.runways, 0)):
        for p in polygons(shape):
            rings = [[((x - box[0]) / PX_M, (box[3] - y) / PX_M) for x, y in ring.coords] for ring in (p.exterior, *p.interiors)]
            mask = Image.new("1", drawn.size)
            for k, ring in enumerate(rings):
                ImageDraw.Draw(mask).polygon(ring, fill=k == 0)
            drawn.paste(grey, mask=mask)
    rng = np.random.default_rng(1235)
    grain = 1 + 0.03 * rng.standard_normal(light.shape) + 0.4 * ndimage.gaussian_filter(rng.standard_normal(light.shape), 5)
    img = np.array(GREYS, float)[np.asarray(drawn)] * grain[..., None]
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))


def verge_box(cells: np.ndarray) -> np.ndarray:
    return np.r_[cells.min(0), cells.max(0) + 1] * fg.CELL_M


def grass_picture(shape: tuple[int, int]) -> Image.Image:
    """Dry grass in patches. The land that is no paving has nothing else, down to the bay."""
    rng = np.random.default_rng(1236)
    cloud = sum(a * ndimage.gaussian_filter(rng.standard_normal(shape), s, mode="wrap") * s for a, s in ((0.6, 2), (0.4, 8)))
    k = np.clip(np.searchsorted(np.quantile(cloud, [0.3, 0.62, 0.85]), cloud), 0, 3)
    img = np.array(STRAW, float)[k] * (1 + 0.06 * rng.standard_normal(shape))[..., None]
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))


def near_surface() -> Callable[[np.ndarray], np.ndarray]:
    """The height of the near tiles' own ground at any point, read in its small cells; NaN where they have none."""
    p = near_ground()
    k = np.round(p[:, :2] / fg.FINE_M).astype(int)
    on = (np.abs(p[:, :2] / fg.FINE_M - k).max(1) < 0.01) & shapely.contains_xy(SITE.buffer(100), *p[:, :2].T)
    low = k[on].min(0)
    z = np.full(k[on].max(0) - low + 2, np.nan)
    z[tuple((k[on] - low).T)] = p[on, 2]
    return lambda xy: fg.Surface.read(z, low, fg.FINE_M, xy)


def buried(paving: tuple[np.ndarray, np.ndarray], close: Callable[[np.ndarray], np.ndarray]) -> float:
    """The share of the paving's triangles on the near tiles that lies under their ground, where it would not be seen."""
    middle = paving[0][paving[1]].mean(1)
    over = middle[:, 2] - close(middle[:, :2])
    return float((over[np.isfinite(over)] < 0.02).mean())


def near_streets() -> shapely.Geometry:
    """The streets and sidewalks the near tiles draw, which lie a little higher and stay as they are."""
    out = []
    for path in rg.OUT.glob("near_s*_streets.npz"):
        d = np.load(path)
        for part in ("road", "walk"):
            tri = d[f"{part}_v"][d[f"{part}_t"]][..., :2] if len(d[f"{part}_t"]) else np.zeros((0, 3, 2))
            out.append(tri[shapely.contains_xy(SITE, *tri.mean(1).T)] if len(tri) else tri)
    return shapely.union_all([shapely.union_all(shapely.polygons(np.concatenate(out))), low_decks()]).buffer(0.3)


def low_decks() -> shapely.Geometry:
    """The freeway model's roads where they lie on the ground: the airport's own road is mapped as a bridge, and the paving hid it."""
    out = []
    for stretch in ("red_south", "red_millbrae"):
        for way in json.loads((ROOT / "data" / "open_air" / stretch / "freeway.json").read_text())["carriageways"]:
            x, y, z, under = np.array([p[:4] for p in way["points"]], float).T
            low = z - under < DECK_LOW_M
            out += [shapely.LineString([(x[k], y[k]), (x[k + 1], y[k + 1])]).buffer(way["width"] / 2) for k in np.flatnonzero(low[:-1] | low[1:])]
    return shapely.union_all(out).intersection(SITE)


def make() -> None:
    line, ground = rg.Line(), fg.load()
    centre = (ground.cells + 0.5) * fg.CELL_M
    roughly = ground.cells[shapely.contains_xy(SITE, *centre.T)]
    box = tuple(float(v) for v in (*(roughly.min(0) * fg.CELL_M), *((roughly.max(0) + 1) * fg.CELL_M)))
    airport = site(line)
    mine = shapely.intersects(shapely.box(*(ground.cells * fg.CELL_M).T, *((ground.cells + 1) * fg.CELL_M).T), airport.buffer(-0.5))
    verge = older_ground(ground, mine)
    photo = aerial(line, box)
    smooth = [ndimage.gaussian_filter(photo[..., k], 1.2) for k in range(3)]
    field = Field(mapped(line), smooth[0] - smooth[2], box)
    cells = shapely.union_all(shapely.box(*(ground.cells[mine] * fg.CELL_M).T, *((ground.cells[mine] + 1) * fg.CELL_M).T))
    land = cells.difference(shapely.union_all([p for p in ground.shore.pieces if p.intersects(cells)]))
    on = np.argwhere(ground.near.on) + ground.near.low
    on = on[shapely.contains_xy(SITE.buffer(100), *((on + 0.5) * fg.FINE_M).T)] * fg.FINE_M
    near = shapely.union_all(shapely.box(*on.T, *(on + fg.FINE_M).T))
    beyond = land.difference(near).intersection(airport)
    streets = near_streets()
    green = smooth[1] - (smooth[0] + smooth[2]) / 2
    planted = shapely.union_all(polygons(islands(np.maximum(green - PLANTS_GREEN, smooth[0] - smooth[2] - GRASS_WARM), box).buffer(1), PLANTS_LEAST_M2))
    bare = planted.difference(field.aprons).simplify(0.5)
    paved = shapely.union_all([beyond.difference(field.grass), near.intersection(airport).intersection(land).difference(shapely.union_all([streets, bare]))])
    close = near_surface()

    def height(xy: np.ndarray) -> np.ndarray:
        z = close(xy)
        return np.where(ground.near(xy) & ~np.isnan(z), z, ground.surface(xy))

    edge = near.buffer(fg.APRON_M + 1)
    cell_at = lambda square: fg.FINE_M if square.intersects(edge) else fg.CELL_M  # noqa: E731
    paint = shapely.union_all([near.difference(streets), beyond]).intersection(land).intersection(airport)
    verts, faces = fg.drawn(ground, mine)
    inside = shapely.contains(airport.buffer(0.5), shapely.polygons(verts[faces][..., :2]))
    parts = {"ground": (verts, faces[inside]), "verge": (verts, faces[~inside]), "paving": laid(paved, height, cell_at, PAVING_M),
             "white": laid(field.white.intersection(paint), height, cell_at, PAINT_M), "yellow": laid(field.yellow.intersection(paint).difference(shapely.LineString(line.xy).buffer(LINES_M)), height, cell_at, PAINT_M)}
    hidden = buried(parts["paving"], close)
    assert hidden < 0.02, f"{hidden:.0%} of the paving lies under the near tiles' ground"
    paving_picture(photo, field, box).save(OUT / "paving.png")
    grass_picture((512, 512)).save(OUT / "grass.png")
    verge.save(OUT / "verge.png")
    np.savez_compressed(OUT / "plan.npz", box=np.array(box), cells=ground.cells[mine], verge_box=verge_box(ground.cells[mine]), **{f"{k}_{n}": v for k, (v_, f_) in parts.items() for n, v in (("v", v_), ("f", f_))})
    stamp(OUT / "plan.npz", Path(__file__), float(line.s[0]), -10000.0)
    bc.log(f"  airfield: {mine.sum()} cells, paving {paved.area / 1e4:.0f} ha, grass {field.grass.intersection(land).area / 1e4:.0f} ha, triangles " + ", ".join(f"{k} {len(f)}" for k, (_, f) in parts.items()))


def check() -> None:
    marks = runway_marks(np.array([0.0, 0.0]), np.array([0.0, 3000.0]), ("1R", "19L"))
    x0, y0, x1, y1 = marks.bounds
    assert abs(x1 - x0 - RUNWAY_M) < 0.1 and abs(y1 - y0 - 3000) < 0.1, "the edge lines frame the runway"
    stripes = marks.intersection(shapely.box(-29, 20 * FT + 5, 29, 20 * FT + 6))
    assert len(polygons(stripes)) == 16, "sixteen threshold stripes on 200 ft"


if __name__ == "__main__":
    check()
    if "--check" not in sys.argv:
        OUT.mkdir(parents=True, exist_ok=True)
        make()
