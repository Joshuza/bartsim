"""Finds the containers and trailers standing in the Port of Oakland's yards beside the line.

Every yard the train passes between the Tube and West Oakland is full of them, and no map has them. The lidar sees them as
low blocks with square edges; the aerial picture has their colours. For each block this script works out which way its
containers lie, lays them out one by one, and keeps a spot only where the lidar found something standing on it.

  nice -n 15 uv run --no-project --with duckdb --with numpy --with scipy --with shapely --with pillow python pipeline/port_yards.py OUT.json [plan.png]
Reads  data/open_air/west_oakland/lidar_s*.npz (USGS 3DEP, 1 m cells) and aerial_s*.jpg (USDA NAIP), the building outlines
       of pipeline/landmark_sites.py, assets/sf/centerline_red.json, data/open_air/west_oakland/rail.json (OpenStreetMap's tracks).
Writes OUT.json: {"units": [[x, y, ground z, degrees from east, metres long, tiers, on a trailer 0 or 1, paint], ...], "masts": [[x, y, ground z, height], ...]}
A container is 8 ft wide and 8.5 or 9.5 ft tall, and 20 or 40 ft long (ISO 668).
"""
import json
import math
import sys
from collections import Counter

import numpy as np
import shapely
from PIL import Image
from scipy import ndimage
from shapely.geometry import LineString, Polygon

import landmark_sites as sites

BOX = (9250.0, 6560.0, 12250.0, 8700.0)  # metres: the Tube's mouth to the freeway
# West of the Nimitz Freeway (I-880), off the quays, where the cranes stand, and off the shoreline park's trees. Read off the aerial.
YARDS = Polygon([(9860, 6560), (12250, 6560), (12250, 6830), (12120, 6980), (11950, 7170), (11620, 7360), (11440, 7690), (11400, 7960), (11450, 8190),
                 (11620, 8390), (11800, 8600), (11850, 8700), (10370, 8700), (9960, 8170), (9880, 8135), (9250, 8190), (9250, 7860), (9860, 7790),
                 (9930, 7700), (9900, 7480)])
WIDE, FORTY, TWENTY, TIER = 2.44, 12.19, 6.06, 2.75  # metres; a tier is the mean of the two usual heights
TRAILER = (3.2, 5.0)  # the height of a container on a road trailer: 1.2 to 1.4 m of trailer and one container
LOW, HIGH = 2.2, 17.5  # lower is cars and fences, higher is buildings, cranes and ships
TRACK_M = 11.0  # the viaduct itself
WIRE = (5.0, 6.8)  # a strip narrower than the first and taller than the second is a power line; two containers on a train are 6.2 m
RAIL_M = 1.8  # a train's containers stand within this of a track the sim draws
UNEVEN_M = 1.3  # a top that varies more than this is a tree or a heap
LEAST_M2 = 22.0  # a block smaller than this is a car, a bush or a lamp
MAST = (11370.0, 7770.0)  # the radio mast beside the line (the East Bay's landmarks)


ROADS, ROAD_M = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential"}, 7.0  # to each side of the middle line
COMPANY_M, COMPANY = 16.0, {2: 2, 3: 5}  # a stack of 2 has at least 2 neighbours this near that lie the same way, a higher one 5
MAST_LOW, MAST_WIDE, MAST_ROOM = 15.0, 4, 9  # a lamp mast or a pylon: this tall, at most so many cells wide, nothing as tall within 9 m




def rasters() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Height above ground, ground height and aerial colour on one grid of 1 m cells. Row 0 is the south edge."""
    x0, y0, x1, y1 = BOX
    shape = int(y1 - y0), int(x1 - x0)
    top, low, rgb = np.full(shape, np.nan, np.float32), np.full(shape, np.nan, np.float32), np.zeros((*shape, 3), np.uint8)
    gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
    for g in sites.grids():
        if g["path"].parent.name != "west_oakland":
            continue
        a, b, c, d = g["box"]
        dsm, dtm = sites.grid(g["path"])
        on = (gx > a) & (gx < c - 1) & (gy > b) & (gy < d - 1)
        i, j = ((gy[on] - b) / g["cell"]).astype(int), ((gx[on] - a) / g["cell"]).astype(int)
        i, j = np.minimum(i, dsm.shape[0] - 1), np.minimum(j, dsm.shape[1] - 1)
        top[on], low[on] = np.fmax(top[on], dsm[i, j]), np.fmin(low[on], dtm[i, j])
        picture = np.asarray(Image.open(g["path"].with_name(g["path"].name.replace("lidar_", "aerial_").replace(".npz", ".jpg"))).convert("RGB"))
        h, w = picture.shape[:2]
        row, col = ((d - gy[on]) / (d - b) * h).astype(int), ((gx[on] - a) / (c - a) * w).astype(int)
        new = rgb[on].sum(1) == 0
        rgb[on] = np.where(new[:, None], picture[np.clip(row, 0, h - 1), np.clip(col, 0, w - 1)], rgb[on])
    return top - low, low, rgb


def standing(height: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Cells where something as tall as a container stands, with the lidar's empty cells filled from their neighbours."""
    size = 3
    filled = np.where(np.isnan(height), ndimage.generic_filter(np.nan_to_num(height, nan=-1), np.max, size=size), height)
    mask = (filled > LOW) & (filled < HIGH)
    return ndimage.binary_opening(mask, np.ones((2, 2))), filled


def masts(height: np.ndarray, low: np.ndarray) -> list[list[float]]:
    """Lamp masts and pylons: thin things that stand alone, taller than any stack beside them."""
    z = np.nan_to_num(height)
    names, _ = ndimage.label(z > MAST_LOW, np.ones((3, 3)))
    out = []
    for k, (a, b) in enumerate(ndimage.find_objects(names), 1):
        if max(a.stop - a.start, b.stop - b.start) > MAST_WIDE:
            continue
        i, j = (a.start + a.stop) // 2, (b.start + b.stop) // 2
        x, y = (b.start + b.stop) / 2 + BOX[0], (a.start + a.stop) / 2 + BOX[1]
        room = slice(max(i - MAST_ROOM, 0), i + MAST_ROOM + 1), slice(max(j - MAST_ROOM, 0), j + MAST_ROOM + 1)
        if z[room][names[room] != k].max(initial=0) < 0.8 * MAST_LOW and YARDS.contains(shapely.Point(x, y)) and shapely.Point(x, y).distance(shapely.Point(MAST)) > 8:
            out.append([round(x, 1), round(y, 1), round(float(low[i, j]), 2), round(float(z[a, b].max()), 1)])
    return out


def roads() -> list[shapely.Geometry]:
    """The public roads, where the sim's own traffic drives."""
    ways = {}
    for path in sorted((sites.LIDAR / "cache").glob("ground_near_s1[789]*.json")):
        if not path.name.endswith(".meta.json"):
            ways |= {e["id"]: e for e in json.loads(path.read_text())["elements"] if e.get("tags", {}).get("highway") in ROADS and len(e.get("geometry", [])) > 1}
    return [LineString([sites.local(g["lat"], g["lon"]) for g in e["geometry"]]).buffer(ROAD_M) for e in ways.values()]


def keep_clear() -> shapely.Geometry:
    """Where no container may stand: buildings, public roads, the viaduct and the mast."""
    f = sites.footprints()
    near = f["tree"].query(shapely.box(*BOX))
    line = json.loads((sites.fc.ROOT / "assets/sf/centerline_red.json").read_text())["points"]
    viaduct = LineString([p[1:3] for p in line if 17300 < p[0] < 20200]).buffer(TRACK_M)
    return shapely.union_all([g.buffer(1.5) for g in f["geo"][near]] + roads() + [viaduct, shapely.Point(MAST).buffer(6)])


def rails() -> shapely.Geometry:
    """The freight tracks the sim draws, as the strip a wagon covers."""
    tracks = json.loads((sites.LIDAR / "west_oakland/rail.json").read_text())["tracks"]
    return shapely.union_all([LineString([p[:2] for p in t["points"]]).buffer(RAIL_M) for t in tracks if len(t["points"]) > 1])


def blocks(cells: np.ndarray, depth: int = 0) -> list[tuple[np.ndarray, np.ndarray, float, float]]:
    """Cuts a patch of cells into rectangles that it fills well: (middle, direction of the long side, length, width)."""
    hull = shapely.MultiPoint(cells).convex_hull
    if hull.geom_type != "Polygon":
        return []
    ring = np.array(hull.minimum_rotated_rectangle.exterior.coords)
    u, v = ring[1] - ring[0], ring[2] - ring[1]
    if np.hypot(*u) < np.hypot(*v):
        u, v = v, u
    long, wide = np.hypot(*u) + 1, np.hypot(*v) + 1
    along = u / np.hypot(*u)
    if len(cells) / (long * wide) < 0.62 and depth < 7 and long > 14:
        t = cells @ along
        half = t < (t.min() + t.max()) / 2
        return blocks(cells[half], depth + 1) + blocks(cells[~half], depth + 1)
    if len(cells) / (long * wide) < 0.4:
        return []
    return [(ring[:4].mean(0), along, long, wide)]


def paint(colour: np.ndarray, ground: np.ndarray, rng: np.random.Generator) -> str:
    """The container paint (blender/landmarks_west_port.py PAINTS) nearest to what the aerial shows. Where it shows bare ground (it was taken on another day than the
    lidar) or a plain grey, the paint is drawn from the mix that stands in the same yards. That draw is ASSUMED."""
    r, g, b = (float(c) for c in colour)
    light, spread = max(r, g, b), max(r, g, b) - min(r, g, b)
    if light > 168 and spread < 24:
        return "white"
    if spread < 15 or np.abs(colour - ground).max() < 8:
        return str(rng.choice(["rust", "maroon", "orange", "green", "teal", "blue", "navy", "grey", "white"], p=[.2, .1, .08, .07, .05, .17, .08, .1, .15]))
    if r == light:
        hue = (g - b) / spread
        return ("maroon" if light < 95 else "rust") if hue < 0.45 else "orange" if hue < 0.85 else "yellow" if light > 130 else "rust"
    if g == light:
        return "teal" if b > r + 0.5 * spread else "green"
    return "teal" if g > r + 0.75 * spread else "navy" if light < 92 else "blue"


def lies_across(at, along, long, wide, grey: np.ndarray) -> bool:
    """Whether a block's containers lie across it. Side by side, their edges make the aerial change quickest along the block."""
    if wide < 9:
        return False
    across = np.array([-along[1], along[0]])
    s, t = np.meshgrid(np.arange(-long / 2, long / 2, 1.0), np.arange(-wide / 2 + 1, wide / 2 - 1, 1.0))
    x, y = (at[k] + s * along[k] + t * across[k] - BOX[k] for k in (0, 1))
    seen = ndimage.map_coordinates(grey, [y, x], order=1, mode="nearest")
    return np.abs(np.diff(seen, axis=1)).mean() > np.abs(np.diff(seen, axis=0)).mean()


def near_line(at, along, long, shape) -> np.ndarray:
    """The cells along the middle of a narrow block."""
    out = np.zeros(shape, bool)
    s = np.arange(-long / 2, long / 2, 0.7)
    i, j = ((at[k] + s * along[k] - BOX[k]).astype(int) for k in (1, 0))
    out[np.clip(i, 0, shape[0] - 1), np.clip(j, 0, shape[1] - 1)] = True
    return out


def lay_out(block, mask, height, low, rgb, grey, rng, chain: bool, on_rails) -> list[list]:
    """The containers of one block, each on a spot that the lidar shows taken."""
    at, along, long, wide = block
    across = np.array([-along[1], along[0]])
    if lies_across(at, along, long, wide, grey):
        along, across, long, wide = across, -along, wide, long
    elif wide < WIRE[0] and np.nanmedian(height[mask & near_line(at, along, long, mask.shape)]) > WIRE[1]:
        return []
    if chain and wide < WIRE[0] and not on_rails.intersects(shapely.Point(at)):
        return []  # a fence, a hedge or a line of cars beside a road
    i, j = np.clip((np.array([at[1] - BOX[1], at[0] - BOX[0]])).astype(int), 0, np.array(mask.shape) - 1)
    tall = np.nanmedian(height[max(i - 6, 0):i + 7, max(j - 6, 0):j + 7])
    parked = TRAILER[0] <= tall <= TRAILER[1]
    step = 3.35 if parked else WIDE + 0.12  # trailers need room for a driver's door
    size = FORTY if long > 9.5 else TWENTY
    rows, deep = max(1, round(wide / step)), max(1, round(long / (size + 0.6)))
    out = []
    for r in range(rows):
        for k in range(deep):
            p = at + along * ((k + 0.5) / deep - 0.5) * max(long, deep * (size + 0.3)) + across * ((r + 0.5) / rows - 0.5) * max(wide, rows * step)
            if (unit := one(p, along, across, size, mask, height, low, rgb, rng)):
                out.append(unit)
    if len(out) < 6:  # a lone tower of containers is a tree, a mast or a piece of power line
        out = [u for u in out if u[5] <= 3]
    return out


def one(p, along, across, size, mask, height, low, rgb, rng) -> list | None:
    """One container at p, or None where the lidar found the spot empty."""
    s, t = np.meshgrid(np.arange(-size / 2 + 0.7, size / 2, 1.0), (-0.8, 0.0, 0.8))
    x, y = (p[k] + s * along[k] + t * across[k] - BOX[k] for k in (0, 1))
    i, j = y.astype(int).ravel(), x.astype(int).ravel()
    if i.min() < 0 or j.min() < 0 or i.max() >= mask.shape[0] or j.max() >= mask.shape[1]:
        return None
    if mask[i, j].mean() < 0.55:
        return None
    tall = float(np.nanmedian(height[i, j]))
    if np.ptp(np.nanpercentile(height[i, j], (45, 90))) > UNEVEN_M:
        return None
    parked = TRAILER[0] <= tall <= TRAILER[1]
    tiers = 1 if parked else int(np.clip(round(tall / TIER), 1, 6))
    a, b = slice(max(i.min() - 15, 0), i.max() + 15), slice(max(j.min() - 15, 0), j.max() + 15)
    bare = ~mask[a, b]
    colour = paint(np.median(rgb[i, j], axis=0), np.median(rgb[a, b][bare], axis=0) if bare.any() else np.zeros(3), rng)
    return [round(float(p[0]), 1), round(float(p[1]), 1), round(float(np.nanmedian(low[i, j])), 2), round(math.degrees(math.atan2(along[1], along[0])) % 180, 1),
            size, tiers, int(parked), colour]


def in_company(units: list[list], on_rails) -> list[list]:
    """Leaves out high stacks that stand alone: they are trees, or pieces of a power line. A wagon may carry two tiers alone."""
    at, turn = np.array([u[:2] for u in units]), np.radians([u[3] for u in units])
    tiers = np.array([0 if u[6] else u[5] for u in units])
    out = []
    for k, u in enumerate(units):
        wanted = 0 if tiers[k] < 2 else COMPANY[min(tiers[k], 3)]
        if wanted and not (tiers[k] == 2 and on_rails.intersects(shapely.Point(at[k]))):
            alike = (np.hypot(*(at - at[k]).T) < COMPANY_M) & (np.abs(np.sin(turn - turn[k])) < 0.06) & (tiers >= tiers[k] - 1) & (tiers > 0)
            if alike.sum() - 1 < wanted:
                continue
        out.append(u)
    return out if len(out) == len(units) else in_company(out, on_rails)  # again, until every stack left has its neighbours


def not_twice(units: list[list[float]]) -> list[list[float]]:
    """Leaves out a container that stands half inside one already kept."""
    boxes = [shapely.affinity.rotate(shapely.box(u[0] - u[4] / 2, u[1] - WIDE / 2, u[0] + u[4] / 2, u[1] + WIDE / 2), u[3], (u[0], u[1])) for u in units]
    tree, gone = shapely.STRtree(boxes), set()
    for k, b in enumerate(boxes):
        if k in gone:
            continue
        gone |= {int(n) for n in tree.query(b, predicate="intersects") if n > k and n not in gone and b.intersection(boxes[n]).area > 0.15 * boxes[n].area}
    return [u for k, u in enumerate(units) if k not in gone]


def picture(path: str, units: list, rgb: np.ndarray) -> None:
    """The aerial with the found containers drawn over it, coloured by how high they are stacked."""
    from PIL import ImageDraw
    im = Image.fromarray(rgb[::-1]).resize((rgb.shape[1] * 2, rgb.shape[0] * 2))
    d = ImageDraw.Draw(im)
    for x, y, _, deg, size, tiers, parked, *_ in units:
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        at = [((x + a * c - b * s - BOX[0]) * 2, (BOX[3] - y - a * s - b * c) * 2) for a, b in ((-size / 2, -1.2), (size / 2, -1.2), (size / 2, 1.2), (-size / 2, 1.2))]
        d.polygon(at, outline=(0, 255, 255) if parked else [(255, 255, 0), (255, 160, 0), (255, 60, 60), (255, 0, 255), (255, 255, 255), (255, 255, 255)][tiers - 1])
    im.save(path)


def main() -> None:
    height, low, rgb = rasters()
    tall = masts(height, low)
    mask, height = standing(height)
    gx, gy = np.meshgrid(np.arange(BOX[0], BOX[2]) + 0.5, np.arange(BOX[1], BOX[3]) + 0.5)
    clear = keep_clear()
    shapely.prepare(clear)
    mask &= shapely.contains_xy(YARDS, gx, gy) & ~shapely.contains_xy(clear, gx, gy)
    names, n = ndimage.label(mask, np.ones((3, 3)))
    sizes = ndimage.sum_labels(mask, names, range(1, n + 1))
    grey = rgb.mean(2)
    on_rails = rails()
    shapely.prepare(on_rails)
    units, rng = [], np.random.default_rng(713)
    for k, place in enumerate(ndimage.find_objects(names), 1):
        if sizes[k - 1] < LEAST_M2:
            continue
        i, j = np.nonzero(names[place] == k)
        cells = np.column_stack([j + place[1].start + BOX[0] + 0.5, i + place[0].start + BOX[1] + 0.5])
        parts = blocks(cells)
        chain = sum(p[2] for p in parts) > 2 * FORTY  # longer than two containers
        for block in parts:
            units += lay_out(block, mask, height, low, rgb, grey, rng, chain, on_rails)
    units = in_company(not_twice(units), on_rails)
    with open(sys.argv[1], "w") as f:
        json.dump({"units": units, "masts": tall}, f)
    print(f"{len(tall)} masts and pylons; {len(units)} containers, {sum(u[6] for u in units)} on trailers; stacked {np.bincount([u[5] for u in units]).tolist()}; {Counter(u[7] for u in units)}")
    if len(sys.argv) > 2:
        picture(sys.argv[2], units, rgb)


if __name__ == "__main__":
    main()
