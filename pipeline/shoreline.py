"""The edge between land and water in the view from the Red Line: the Bay, the ocean and the lakes.

The far ground was the aerial photo draped over the elevation model, and the Bay was only blue-grey
pixels in that photo, 12 to 20 m each, so land and water ran into each other. Here the water
is a surface of its own, flat, and every far ground mesh is cut along the shore:
  water   the Bay and the ocean out of OpenStreetMap's coastline (as pipeline/build_geo_map.py reads
          it: land on the line's left), at mean high water, the line that coastline is drawn at; lakes
          and lagoons from natural=water, each at the level the elevation model gives its surface
  land    cells in the water are dropped, cells across the shore are cut on it, and the cut edge stands
          SHORE_UP_M over the water with a bank down into it
  photo   pixels in the water take the colour of the nearest land, so none shows on the land side

No near tile reaches the sea (the Bay comes within 370 m of the open track, at s 21000), so this works on
the far grounds: far_<part>, the skirt under them, and San Francisco's 12 km square (far_terrain).

Run after red_line_ground.py and open_air_ground.py, with the lidar environment:
  tools/lidar/.venv/bin/python pipeline/shoreline.py [--check]
then blender/build_red_ground.py (far tiles and the water) and blender/build_far_terrain.py -- --red-line.

Reads  data/osm/bay_coastline.json, data/osm/inland_water.json (fetched when missing),
       data/red_line/ground/far_*.npz and .jpg, data/above_ground/far/dem.npz and ortho.jpg
Writes data/red_line/ground/water.npz         verts, tris: the water
       data/red_line/ground/far_*_shore.npz   verts, tris, box: the land, cut
       data/red_line/ground/far_*_shore.jpg   its photo
       data/above_ground/far/shore.npz        z: the square's heights, held up by the shore; drop_<step>, verts_<step>, tris_<step>: the cells of the
                                              square's two grids to leave out, and what stands there instead
       data/above_ground/far/ortho_shore.jpg  its photo
       data/red_line/ground/water_normal.png  the waves, WAVE_TILE_M square, wrapping
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.spatial import cKDTree
from shapely.geometry import Polygon, box as rectangle
from shapely.strtree import STRtree

import build_centerline as bc
import build_geo_map as gm
import red_line_ground as rg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "blender"))
from ground_under import GAP_M, lowered, near_ground  # noqa: E402
from procedural_textures import noise  # noqa: E402

# Mean high water over NAVD88 at San Francisco, NOAA tide station 9414290
# (https://tidesandcurrents.noaa.gov/datums.html?id=9414290). OpenStreetMap's coastline is the high water line
# (https://wiki.openstreetmap.org/wiki/Tag:natural%3Dcoastline).
SEA_LEVEL_M = 1.61
SHORE_UP_M, BANK_DOWN_M = 0.6, 1.0  # ASSUMED: the land's edge over the water, and how far its bank goes down into it
SHORE_BAND_M = 120.0   # land this near the sea is never under it (a far cell's diagonal is 71 m)
HELD_MOST_M = 3.0      # ...but is lifted no more than this: ground further down is the hillside under a hill's lake
TOLERANCE_M = 4.0      # the shore is simplified this far
LEAST_M2 = 5000.0      # ponds and islets smaller than this are left out
LAKE_FALL_M = 1.0      # a "lake" whose surface falls more than this is a stream, and has no one level
LAKES_WITHIN_M = 3000.0  # as red_line_ground.FAR_M
NOT_LAKES = {"wastewater", "fountain", "stream", "river", "stream_pool", "reflecting_pool"}
WATER_TILE_M = 3840.0  # the water is cut in squares this size (60 wave pictures), so those out of view are skipped
PHOTO_BLEED_M = 30.0   # photo pixels this near the water on the land side may hold its colour
WAVE_TILE_M, WAVE_PX, WAVE_SLOPE = 64.0, 512, 0.07  # ASSUMED: a light wind on the Bay
INLAND = bc.DATA / "osm" / "inland_water.json"
SF = bc.DATA / "above_ground" / "far"


def polygons(geometry: shapely.Geometry, least: float = 0.0) -> list[Polygon]:
    return [g for g in shapely.get_parts(geometry) if g.geom_type == "Polygon" and g.area > least]


def triangles(p: Polygon) -> np.ndarray:
    """(n, 3, 2): the polygon in triangles, counter-clockwise."""
    tri = np.array([np.asarray(t.exterior.coords)[:3, :2] for t in shapely.constrained_delaunay_triangles(p).geoms])
    e, f = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    flip = e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0] < 0
    tri[flip] = tri[flip][:, ::-1]
    return tri


def sea(line: rg.Line) -> list[Polygon]:
    """The Bay and the ocean within the skirt's box."""
    frame = gm.Frame(line.data["origin"]["lat"], line.data["origin"]["lon"])
    gm.WATER_TOLERANCE_M, gm.MIN_WATER_M2 = TOLERANCE_M, LEAST_M2
    water = gm.water_polygons(json.loads(gm.COAST.read_text()), frame)
    view = rectangle(*(line.xy.min(0) - rg.SKIRT_M), *(line.xy.max(0) + rg.SKIRT_M))
    return polygons(shapely.make_valid(water.intersection(view)), LEAST_M2)


def inland(line: rg.Line) -> list[Polygon]:
    """OpenStreetMap's lakes and lagoons within LAKES_WITHIN_M of the line."""
    lo, hi = line.xy.min(0) - LAKES_WITHIN_M - 200, line.xy.max(0) + LAKES_WITHIN_M + 200
    lon0, lat0, lon1, lat1 = rg.lonlat_box(line, *lo, *hi)
    bb = f"{lat0:.5f},{lon0:.5f},{lat1:.5f},{lon1:.5f}"
    query = f'[out:json][timeout:300];(way["natural"="water"]({bb});relation["natural"="water"]({bb}););out geom;'
    if not INLAND.exists():
        rg.retry(lambda: bc.fetch(bc.OVERPASS_URL, INLAND, post=urllib.parse.urlencode({"data": query}).encode(), timeout=400))
    xy = lambda g: line.frame.en([(p["lat"], p["lon"]) for p in g])  # noqa: E731
    out = []
    for e in json.loads(INLAND.read_text())["elements"]:
        if e["tags"].get("water") in NOT_LAKES or "yes" in (e["tags"].get("intermittent"), e["tags"].get("covered")):
            continue
        if e["type"] == "way":
            shape = shapely.make_valid(Polygon(xy(e["geometry"]))) if len(e.get("geometry", [])) > 3 else Polygon()
        else:
            lines = {r: [shapely.LineString(xy(m["geometry"])) for m in e["members"] if m.get("role") == r and len(m.get("geometry", [])) > 1]
                     for r in ("outer", "inner")}
            areas = {r: shapely.union_all(polygons(shapely.polygonize(v))) if v else Polygon() for r, v in lines.items()}
            shape = areas["outer"].difference(areas["inner"])
        out += polygons(shape.simplify(TOLERANCE_M), LEAST_M2)
    track = shapely.MultiPoint(line.xy[::25])
    return [p for p in out if p.distance(track) < LAKES_WITHIN_M]


def surfaces(line: rg.Line, grounds: list[np.ndarray]) -> list[tuple[Polygon, float]]:
    """Every body of water as (outline, level): the sea at high water, each lake at its surface in the
    elevation model under the far ground it lies on."""
    salt = sea(line)
    out = [(p, SEA_LEVEL_M) for p in salt]
    whole = shapely.union_all(salt).buffer(1.0)
    heights = np.concatenate(grounds).astype(float)
    tree = cKDTree(heights[:, :2])
    left_out = 0
    for p in inland(line):
        p = max(polygons(p.difference(whole)) or [Polygon()], key=lambda g: g.area)
        if p.area < LEAST_M2:
            continue
        x0, y0, x1, y1 = p.bounds
        j = tree.query_ball_point([(x0 + x1) / 2, (y0 + y1) / 2], np.hypot(x1 - x0, y1 - y0) / 2 + 60)
        z = heights[j][shapely.contains_xy(p, *heights[j][:, :2].T), 2] if j else np.zeros(0)
        if len(z) < 3 or np.ptp(np.percentile(z, [10, 90])) > LAKE_FALL_M:
            left_out += 1
            continue
        out.append((p, max(float(np.median(z)), SEA_LEVEL_M)))
    bc.log(f"  {len(salt)} bodies of salt water, {len(out) - len(salt)} lakes ({left_out} with no flat surface in the far ground left out)")
    return out


class Shore:
    """The water, cut in squares for quick tests against many small cells."""

    def __init__(self, bodies: list[tuple[Polygon, float]]) -> None:
        self.pieces, levels = [], []
        for p, level in bodies:
            x0, y0, x1, y1 = np.array(p.bounds) // WATER_TILE_M
            for i in np.arange(x0, x1 + 1):
                for j in np.arange(y0, y1 + 1):
                    got = polygons(p.intersection(rectangle(i * WATER_TILE_M, j * WATER_TILE_M, (i + 1) * WATER_TILE_M, (j + 1) * WATER_TILE_M)), 1.0)
                    self.pieces += got
                    levels += [level] * len(got)
        self.levels = np.array(levels)
        self.tree = STRtree(self.pieces)
        self.edge_levels = np.array([level for _, level in bodies])
        self.edge_tree = STRtree([p.boundary for p, _ in bodies])

    def cells(self, cells: np.ndarray) -> tuple[np.ndarray, dict[int, list[int]]]:
        """For cell polygons: which lie wholly in the water, and those across a shore with the pieces they touch."""
        touched: dict[int, list[int]] = {}
        for a, b in zip(*(k.tolist() for k in self.tree.query(cells, predicate="intersects"))):
            touched.setdefault(a, []).append(b)
        wet = np.zeros(len(cells), bool)
        for a in list(touched):
            left = cells[a].difference(shapely.union_all([self.pieces[b] for b in touched[a]])).area
            wet[a] = left < 0.5
            if wet[a] or left > cells[a].area - 0.5:
                del touched[a]
        return wet, touched

    def edge(self, xy: np.ndarray, reach: float) -> np.ndarray:
        """The level of the water whose edge lies within reach of each point; NaN where there is none."""
        out = np.full(len(xy), np.nan)
        i, j = self.edge_tree.query(shapely.points(xy), predicate="dwithin", distance=reach)
        order = np.argsort(self.edge_levels[j])  # beside two, the higher counts
        out[i[order]] = self.edge_levels[j][order]
        return out


def over_water(z: np.ndarray, level: np.ndarray | float) -> np.ndarray:
    """Land heights kept SHORE_UP_M over the water beside them, unless they lie far below it."""
    top = level + SHORE_UP_M
    return np.where((z < top) & (top - z < HELD_MOST_M), top, z)


def bilinear(corners: np.ndarray, xy: np.ndarray) -> np.ndarray:
    """Heights at xy in an upright rectangular cell with corners (4, 3) in any order."""
    lo, hi = corners[:, :2].min(0), corners[:, :2].max(0)
    t = np.clip((xy - lo) / (hi - lo), 0, 1)
    return sum(c[2] * np.prod(np.where(c[:2] > (lo + hi) / 2, t, 1 - t), axis=1) for c in corners)


def bank(piece: Polygon, water: shapely.Geometry, level: float) -> np.ndarray:
    """(n, 4, 3): the land's edge down into the water, its face to the water."""
    out = []
    for ring in (piece.exterior, *piece.interiors):
        r = np.asarray(ring.coords)[:, :2]
        land_left = ring.is_ccw == (ring is piece.exterior or ring.equals(piece.exterior))
        for p, q in zip(r, r[1:]):
            if shapely.Point((p + q) / 2).distance(water) < 0.01:
                p, q = (p, q) if land_left else (q, p)
                out.append([[*p, level - BANK_DOWN_M], [*q, level - BANK_DOWN_M], [*q, level + SHORE_UP_M], [*p, level + SHORE_UP_M]])
    return np.array(out, float).reshape(-1, 4, 3)


def cut(verts: np.ndarray, quads: np.ndarray, shore: Shore, seen: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The land of a ground of upright rectangular cells: (triangles (n, 3, 3) of the cells across the shore,
    the indices of those cells, the indices of the cells in the water). seen: per cell, whether its edge on the
    shore is raised over the water with a bank, or only cut (a ground that lies under another)."""
    corners = verts[quads].astype(float)
    cells = shapely.box(*corners[..., :2].min(1).T, *corners[..., :2].max(1).T)
    wet, touched = shore.cells(cells)
    out = [np.zeros((0, 3, 3))]
    for k, pieces in touched.items():
        water = shapely.union_all([shore.pieces[b] for b in pieces])
        level = float(shore.levels[pieces].max())
        for piece in polygons(shapely.set_precision(cells[k].difference(water), 1e-3), 0.5):
            xy = triangles(piece).reshape(-1, 2)
            z = bilinear(corners[k], xy)
            if seen[k]:
                on_shore = shapely.distance(shapely.points(xy), water) < 0.01
                z = np.where(on_shore, level + SHORE_UP_M, over_water(z, level))
                wall = bank(piece, water, level)
                out += [wall[:, [0, 1, 2]], wall[:, [0, 2, 3]]]
            out.append(np.column_stack([xy, z]).reshape(-1, 3, 3))
    return np.concatenate(out), np.array(sorted(touched), int), np.flatnonzero(wet)


def held_up(verts: np.ndarray, shore: Shore, seen: np.ndarray) -> np.ndarray:
    """The ground's corners by the shore kept over the water beside them, where the ground is seen."""
    level = shore.edge(verts[:, :2].astype(float), SHORE_BAND_M)
    level[shore.tree.query(shapely.points(verts[:, :2]), predicate="within")[0]] = np.nan  # the bed stays down
    z = np.where(seen & ~np.isnan(level), over_water(verts[:, 2], level), verts[:, 2])
    return np.column_stack([verts[:, :2], z])


def joined(tri: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Triangles (n, 3, 3) as one mesh with equal corners shared: (verts, tris)."""
    _, first, same = np.unique(np.round(tri.reshape(-1, 3), 2), axis=0, return_index=True, return_inverse=True)
    tris = same.reshape(-1, 3)
    tris = tris[(tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])]
    return tri.reshape(-1, 3)[first].astype(np.float32), tris.astype(np.int32)


def dry_photo(path: Path, box: tuple[float, ...], pieces: list[Polygon], out: Path) -> None:
    """The photo with every pixel in the water, or PHOTO_BLEED_M from it, in the colour of the nearest dry one."""
    img = np.asarray(Image.open(path).convert("RGB"))
    h, w = img.shape[:2]
    px, py = (box[2] - box[0]) / w, (box[3] - box[1]) / h
    mask = Image.new("1", (w, h))
    draw = ImageDraw.Draw(mask)
    to_px = lambda ring: [((x - box[0]) / px, (box[3] - y) / py) for x, y in np.asarray(ring.coords)[:, :2]]  # noqa: E731
    for p in pieces:
        draw.polygon(to_px(p.exterior), fill=1)
        for hole in p.interiors:
            draw.polygon(to_px(hole), fill=0)
    wet = np.asarray(mask)
    if wet.any():
        wet = ndimage.distance_transform_edt(~wet, sampling=(py, px)) < PHOTO_BLEED_M
        img = img[tuple(ndimage.distance_transform_edt(wet, return_distances=False, return_indices=True))]
    Image.fromarray(img).save(out, quality=85)


def water_mesh(shore: Shore) -> tuple[np.ndarray, np.ndarray]:
    return joined(np.concatenate([np.dstack([t := triangles(p), np.full(t.shape[:2], level)]) for p, level in zip(shore.pieces, shore.levels)]))


def waves() -> Image.Image:
    """A normal map of short crossing waves: wrapping noise at three sizes, longer along the crests."""
    px = WAVE_TILE_M / WAVE_PX
    height = sum(k * noise(WAVE_PX, WAVE_PX, (k / px / 4, k / px / 1.6), seed) for seed, k in enumerate((6.0, 2.5, 1.0)))
    dy, dx = ((np.roll(height, -1, a) - np.roll(height, 1, a)) / (2 * px) for a in (0, 1))
    k = WAVE_SLOPE / np.sqrt((dx ** 2 + dy ** 2).mean())
    n = np.dstack([-k * dx, k * dy, np.ones_like(dx)])  # the green channel up the picture, as glTF has it
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return Image.fromarray(np.round((n + 1) * 127.5).astype(np.uint8))


def sf_grid() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """San Francisco's square as (column x, row y, heights), the south row first (build_far_terrain.ground)."""
    dem = np.load(SF / "dem.npz")
    z = dem["z"][::-1].astype(float)
    return np.linspace(dem["x0"], dem["x1"], z.shape[1]), np.linspace(dem["y0"], dem["y1"], z.shape[0]), z


def square(shore: Shore) -> None:
    """San Francisco's square (blender/build_far_terrain.py): its cells at both levels of detail."""
    xs, ys, z = sf_grid()
    rows, cols = z.shape
    X, Y = np.meshgrid(xs, ys)
    z = held_up(np.column_stack([X.ravel(), Y.ravel(), z.ravel()]), shore, np.ones(z.size, bool))[:, 2].reshape(z.shape)
    out = {"z": z.astype(np.float32)}
    for step in (1, 2):
        rr, cc = (np.unique(np.r_[np.arange(0, n, step), n - 1]) for n in (rows, cols))
        X, Y = np.meshgrid(xs[cc], ys[rr])
        nc = len(cc)
        i, j = (a.ravel() for a in np.meshgrid(np.arange(len(rr) - 1), np.arange(nc - 1), indexing="ij"))
        quads = np.column_stack([i * nc + j, i * nc + j + 1, (i + 1) * nc + j + 1, (i + 1) * nc + j])
        verts = np.column_stack([X.ravel(), Y.ravel(), z[np.ix_(rr, cc)].ravel()])
        tri, across, wet = cut(verts, quads, shore, np.ones(len(quads), bool))
        gone = np.r_[across, wet]
        out[f"drop_{step}"] = np.column_stack([rr[i[gone]], cc[j[gone]]]).astype(np.int32)  # the cell's south-west grid point
        out[f"verts_{step}"], out[f"tris_{step}"] = joined(tri)
        bc.log(f"  far_terrain, every {step}: {len(wet)} cells in the water, {len(across)} across the shore, {len(tri)} triangles there")
    np.savez_compressed(SF / "shore.npz", **out)
    dry_photo(SF / "ortho.jpg", (xs[0], ys[0], xs[-1], ys[-1]), shore.pieces, SF / "ortho_shore.jpg")


def skirt_under_near(verts: np.ndarray, near: np.ndarray) -> np.ndarray:
    """The skirt's corner heights with each cell that rises through the near ground (near: points, metres east, north and up)
    let down by as much as it does, as the far ground is. Its corners lie 6 m under the elevation model, but a
    250 m cell spans a valley too narrow for them: before the Daly City mouth it stood up to 5.3 m over the near tiles and
    2.3 m over I-280, and hid the freeway's last 80 m."""
    corner = verts[:, :2].min(0)
    column, row = np.round((verts[:, :2] - corner) / rg.SKIRT_CELL_M).astype(int).T
    z = np.full((row.max() + 1, column.max() + 1), np.nan)
    z[row, column] = verts[:, 2]
    return lowered(z, corner, (rg.SKIRT_CELL_M, rg.SKIRT_CELL_M), near)[row, column]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    if ap.parse_args().check:
        check()
        print("shoreline checks pass")
        return
    line = rg.Line()
    names = [t["name"] for t in json.loads((rg.OUT / "tiles.json").read_text())["tiles"] if t["name"].startswith("far_")]
    grounds = {n: dict(np.load(rg.OUT / f"{n}.npz")) for n in names}
    X, Y = np.meshgrid(*(sf := sf_grid())[:2])
    shore = Shore(surfaces(line, [*(g["verts"] for n, g in grounds.items() if n != "far_skirt"), np.column_stack([X.ravel(), Y.ravel(), sf[2].ravel()])]))
    verts, tris = water_mesh(shore)
    np.savez_compressed(rg.OUT / "water.npz", verts=verts, tris=tris)
    waves().save(rg.OUT / "water_normal.png")
    bc.log(f"  water: {len(tris)} triangles in {len(shore.pieces)} squares, {sum(p.area for p in shore.pieces) / 1e6:.0f} km2")
    for n, g in grounds.items():
        v, q = g["verts"].astype(float), g["faces"]
        # The skirt lies 6 m under the other grounds: it is only seen, and only held up, where they end.
        under = np.zeros(len(v), bool) if n != "far_skirt" else (line.tree.query(v[:, :2])[0] < rg.FAR_M + rg.SKIRT_CELL_M) | rg.in_sf_square(v[:, :2])
        if n == "far_skirt":
            v[:, 2] = skirt_under_near(v, np.concatenate([near_ground(), rg.road_points()]))
        v = held_up(v, shore, ~under)
        tri, across, wet = cut(v, q, shore, ~under[q].any(1))
        dry = np.delete(q, np.r_[across, wet], axis=0)
        verts, tris = joined(np.concatenate([v[dry[:, [0, 1, 2]]], v[dry[:, [0, 2, 3]]], tri]))
        np.savez_compressed(rg.OUT / f"{n}_shore.npz", verts=verts, tris=tris, box=g["box"])
        dry_photo(rg.OUT / f"{n}.jpg", tuple(map(float, g["box"])), shore.pieces, rg.OUT / f"{n}_shore.jpg")
        bc.log(f"  {n}: {len(wet)} of {len(q)} cells in the water, {len(across)} across the shore; {2 * len(q)} triangles before, {len(tris)} after")
    square(shore)


def check() -> None:
    """A lagoon in a sloping field of 10 m cells: the land ends on its outline, over the water, with a bank."""
    n = 11
    X, Y = np.meshgrid(np.arange(n) * 10.0, np.arange(n) * 10.0)
    verts = np.column_stack([X.ravel(), Y.ravel(), 0.02 * X.ravel()])
    i, j = (a.ravel() for a in np.meshgrid(np.arange(n - 1), np.arange(n - 1), indexing="ij"))
    quads = np.column_stack([i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j])
    lagoon = Polygon([(23, 23), (77, 31), (71, 74), (33, 66)])
    shore = Shore([(lagoon, SEA_LEVEL_M)])
    v = held_up(verts, shore, np.ones(len(verts), bool))
    tri, across, wet = cut(v, quads, shore, np.ones(len(quads), bool))
    assert over_water(np.array([0.0, -20.0, 9.0]), 1.0).tolist() == [1.0 + SHORE_UP_M, -20.0, 9.0], "a hillside under a lake stays down"
    assert len(wet) and len(across), "cells in the water and cells across the shore"
    dry = np.delete(quads, np.r_[across, wet], axis=0)
    out_v, out_t = joined(np.concatenate([v[dry[:, [0, 1, 2]]], v[dry[:, [0, 2, 3]]], tri]))
    t = out_v[out_t].astype(float)
    up = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    flat = np.abs(up[:, 2]) / 2 > 1e-3
    plan = up[flat, 2].sum() / 2
    assert abs(plan - (100 * 100 - lagoon.area)) < 1.0, f"the land covers what the water does not: {plan:.0f} m2"
    assert (up[flat, 2] > 0).all(), "the ground faces up"
    assert not shapely.contains_xy(lagoon.buffer(-0.05), *t[flat].mean(1)[:, :2].T).any(), "no land in the water"
    tops = out_v[shapely.distance(shapely.points(out_v[:, :2]), lagoon.exterior) < 0.02, 2]
    assert np.all(np.isclose(tops, SEA_LEVEL_M + SHORE_UP_M, atol=0.02) | np.isclose(tops, SEA_LEVEL_M - BANK_DOWN_M, atol=0.02)), "the shore at one height"
    middle, face = t[~flat].mean(1)[:, :2], up[~flat, :2]
    ahead = middle + 0.5 * face / np.linalg.norm(face, axis=1, keepdims=True)
    assert len(middle) and shapely.contains_xy(lagoon, *ahead.T).all(), "the bank faces the water"
    normals = np.asarray(waves(), float) / 127.5 - 1
    assert normals[..., 2].min() > 0.8 and np.abs(normals[..., :2].mean((0, 1))).max() < 0.01, "small waves, level on the whole"
    wv, wt = water_mesh(shore)
    w = wv[wt].astype(float)
    assert abs(np.cross(w[:, 1] - w[:, 0], w[:, 2] - w[:, 0])[:, 2].sum() / 2 - lagoon.area) < 0.5 and np.ptp(wv[:, 2]) == 0, "flat water over the lagoon, facing up"
    skirt = np.array([[x, y, 10.0] for y in (0.0, 250.0, 500.0) for x in (0.0, 250.0, 500.0)])
    low = skirt_under_near(skirt, np.array([[125.0, 125.0, 9.0]]))  # a cut 1 m under the skirt in its south-west cell
    assert np.allclose(low[[0, 1, 3, 4]], 9.0 - GAP_M) and np.allclose(low[[2, 5, 6, 7, 8]], 10.0), "only the skirt's cell over the cut goes down, under it"


if __name__ == "__main__":
    main()
