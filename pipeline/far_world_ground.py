"""The ground of the far world: one height model from the near tiles' edge out to REACH_M from the track.

It is made once for the whole line and only then cut into stretches (stretch_of below; far_world_picture.py,
far_world_streets.py and far_world_town.py write one file per stretch), so two
neighbouring stretches always share the same corners. San Francisco's square has its own far ground
(pipeline/fetch_far_terrain.py) and is left out.
  heights   3DEP every CELL_M, shaped round the track as the near tiles are (red_line_ground.Line.shape),
            let down under the near tiles, the planned roads, 7th Street's underpass and the railroad tracks by only as much as they need
  tunnels   over a tunnel the ground is the street, and never lower than the tunnel's roof
  shore     kept over the water beside it and cut along it (pipeline/shoreline.py)
  apron     APRON_M of ground round the near tiles in their own 10 m cells, from the height of their edge
            down to this ground. Without it the ground dropped 0.5 to 2 m there and the streets broke off.
Every 50 m cell belongs to one stretch, the one its nearest track is in, and to one part by its distance.

Reads  assets/sf/centerline_red*.json, data/red_line/ground (near tiles), data/open_air/*/freeway.json and rail.json, 3DEP,
       the underground stations and tunnels in assets/sf/models.json (in_boxes)
Writes data/far_world/ground.npz, read by the other far_world scripts
Run    tools/lidar/.venv/bin/python pipeline/far_world_ground.py [--check]     --check runs only the self-check
"""
from __future__ import annotations

import io
import json
import sys
import urllib.parse
from pathlib import Path

import numpy as np
import shapely
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]
import build_centerline as bc  # noqa: E402
import red_line_ground as rg  # noqa: E402
import shoreline as sh  # noqa: E402
import underpass_ground  # noqa: E402
from fresh import loaded_hash, stamp, why_stale  # noqa: E402
from ground_under import lowered, near_ground  # noqa: E402
from san_bruno_street import CUTS as SAN_BRUNO_CUTS  # noqa: E402

loaded_hash(Path(__file__))

OUT = ROOT / "data" / "far_world"
REACH_M, CELL_M, FINE_M, APRON_M = 5000.0, 50.0, rg.CELL_M, 40.0
STRETCH_M, FIRST, LAST = 3000.0, -18000.0, 39000.0  # the first and the last stretch run on to the line's ends
INNER_M = 2000.0      # cells nearer the track than this are the part "inner", the others "outer"
UNDER_NEAR_M = 1.0    # this ground lies at least so far under a near tile
APRON_RISE_M = 12.0   # ASSUMED: more than this between a near tile's edge and this ground is a wall, and stays one
APRON_OVER_M = 0.02   # so that the apron covers the ground under it
DEM_PX_M = 25.0
PIECE_M = 5.0         # bad_cells looks for open rails under a cell in pieces this big


def stretch_of(s: np.ndarray) -> np.ndarray:
    """Where the stretch of track begins that holds s."""
    return np.clip(np.floor(s / STRETCH_M) * STRETCH_M, FIRST, LAST)


def heights(line: rg.Line, box: tuple[float, ...]) -> np.ndarray:
    """3DEP over box every DEM_PX_M, a value on each lattice point, [column, row] from the south-west."""
    path = OUT / "dem.npy"
    if not path.exists():
        half = DEM_PX_M / 2
        lon0, lat0, lon1, lat1 = rg.lonlat_box(line, box[0] - half, box[1] - half, box[2] + half, box[3] + half)
        size = [int(round((box[k + 2] - box[k]) / DEM_PX_M)) + 1 for k in (0, 1)]
        query = urllib.parse.urlencode({"bbox": f"{lon0},{lat0},{lon1},{lat1}", "bboxSR": 4326, "imageSR": 4326, "size": f"{size[0]},{size[1]}",
                                        "format": "tiff", "pixelType": "F32", "interpolation": "RSP_BilinearInterpolation", "f": "json",
                                        "adjustAspectRatio": "false"})  # or the service widens the box to the shape of the picture
        reply = rg.retry(lambda: json.loads(rg.get(f"{rg.DEM_SERVICE}/exportImage?{query}")))
        z = np.asarray(Image.open(io.BytesIO(rg.retry(rg.get, reply["href"]))), np.float32)
        assert z.shape == (size[1], size[0]), f"asked for {size}, got {z.shape[::-1]}"
        np.save(path, np.where((z > -20) & (z < 1000), z, 0.0)[::-1].T)  # the Bay has no land: sea level
    return np.load(path)


class Raster:
    """A yes or no for every FINE_M cell of a box: which of them the near tiles cover."""

    def __init__(self, low: np.ndarray, on: np.ndarray) -> None:
        self.low, self.on = low, on

    def __call__(self, xy: np.ndarray) -> np.ndarray:
        c = np.floor(np.asarray(xy) / FINE_M).astype(int) - self.low
        inside = ((c >= 0) & (c < self.on.shape)).all(-1)
        c = np.clip(c, 0, np.array(self.on.shape) - 1)
        return inside & self.on[c[..., 0], c[..., 1]]


def near_tiles(low: np.ndarray, size: np.ndarray) -> Raster:
    """The 10 m cells the near tiles draw."""
    on = np.zeros(size, bool)
    for path in rg.OUT.glob("near_s*.npz"):
        if path.stem.count("_") == 1:  # not their streets or trees
            tile = np.load(path)
            c = np.round(tile["verts"][tile["faces"]][..., :2].min(1) / FINE_M).astype(int) - low
            on[tuple(c.T)] = True
    return Raster(low, on)


def corner_heights(line: rg.Line, xy: np.ndarray, z: np.ndarray, near: np.ndarray) -> np.ndarray:
    """The lattice's heights, before they are let down under the near tiles. near: which corners those cover."""
    _, _, outside, kind, rail = line.measure(xy)
    out = line.shape(xy, z) - np.where(near, UNDER_NEAR_M, 0.0)
    flat = np.where(near, 0.0, rg.FAR_TUNNEL_SHELF_M)  # as red_line_ground.far(): no 50 m cell may dip into a tunnel
    roof = rail + rg.FAR_OVER_TUNNEL - rg.SLOPE * np.maximum(outside - flat, 0)
    return np.where(kind == "tunnel", np.maximum(out, roof), out)


def let_down(line: rg.Line, ij: np.ndarray, z: np.ndarray, under: np.ndarray) -> np.ndarray:
    """The corners under the near tiles, roads and railroad tracks lowered, but not over a tunnel, whose roof it must clear."""
    low = ij.min(0)
    c, r = (ij - low).T
    grid = np.full((r.max() + 1, c.max() + 1), np.nan)
    grid[r, c] = z
    _, _, outside, kind, _ = line.measure(ij * CELL_M)
    free = (kind != "tunnel") | (outside > 2 * CELL_M)
    return np.where(free, lowered(grid, low * CELL_M, (CELL_M, CELL_M), under)[r, c], z)


def apron(tiles: Raster, near: np.ndarray, ground: "Surface") -> tuple[np.ndarray, np.ndarray]:
    """(which fine cells it covers, the height of every fine corner it uses, NaN elsewhere)."""
    n = int(APRON_M / FINE_M)
    cells = ndimage.binary_dilation(tiles.on, np.ones((3, 3)), n) & ~tiles.on
    corners = lambda m: np.pad(m, ((0, 1), (0, 1))) | np.pad(m, ((1, 0), (0, 1))) | np.pad(m, ((0, 1), (1, 0))) | np.pad(m, ((1, 0), (1, 0)))  # noqa: E731
    ours = corners(cells)
    top = np.full(ours.shape, -np.inf)
    k = np.round(near[:, :2] / FINE_M).astype(int) - tiles.low
    on_lattice = np.abs(near[:, :2] / FINE_M - np.round(near[:, :2] / FINE_M)).max(1) < 0.01
    np.maximum.at(top, tuple(k[on_lattice].T), near[on_lattice, 2])
    known = corners(tiles.on) & np.isfinite(top)
    distance, at = ndimage.distance_transform_edt(~known, sampling=FINE_M, return_indices=True)
    ij = np.argwhere(ours)
    z = ground((ij + tiles.low) * FINE_M)
    edge = at[:, ours].T
    rise = top[tuple(edge.T)] - ground((edge + tiles.low) * FINE_M)
    weight = np.clip(1 - distance[ours] / APRON_M, 0, 1)
    fine = np.full(ours.shape, np.nan, np.float32)
    fine[ours] = z + np.nan_to_num(np.clip(rise, 0, APRON_RISE_M)) * weight
    return cells, fine


class Surface:
    """The height of this ground at any point, on the very triangles that are drawn: each cell is split from its
    south-west corner. NaN where there is none."""

    def __init__(self, low: np.ndarray, z: np.ndarray) -> None:
        self.low, self.z, self.fine, self.fine_low, self.on_apron = low, z, None, None, None

    def add_apron(self, low: np.ndarray, cells: np.ndarray, fine: np.ndarray) -> "Surface":
        self.fine_low, self.on_apron, self.fine = low, Raster(low, cells), fine
        return self

    @staticmethod
    def read(z: np.ndarray, low: np.ndarray, cell: float, xy: np.ndarray) -> np.ndarray:
        f = xy / cell - low
        c = np.floor(f).astype(int)
        inside = ((c >= 0) & (c < np.array(z.shape) - 1)).all(1)
        c = np.clip(c, 0, np.array(z.shape) - 2)
        (u, v), (i, j) = np.clip(f - c, 0, 1).T, c.T
        sw, se, ne, nw = z[i, j], z[i + 1, j], z[i + 1, j + 1], z[i, j + 1]
        # a missing corner may not spoil the triangle beside it, so each is worked out from its own three
        return np.where(inside, np.where(u >= v, sw + u * (se - sw) + v * (ne - se), sw + v * (nw - sw) + u * (ne - nw)), np.nan)

    def __call__(self, xy: np.ndarray) -> np.ndarray:
        xy = np.asarray(xy, float)
        z = self.read(self.z, self.low, CELL_M, xy)
        if self.fine is None:
            return z
        on = self.on_apron(xy)
        return np.where(on, self.read(self.fine, self.fine_low, FINE_M, xy), z) if on.any() else z


class Ground:
    """What ground.npz holds: the surface, the cells with their stretch and part, the near tiles and the water."""

    def __init__(self) -> None:
        d = dict(np.load(OUT / "ground.npz", allow_pickle=False))
        self.surface = Surface(d["low"], d["z"]).add_apron(d["fine_low"], d["apron"], d["fine"])
        self.near = Raster(d["fine_low"], d["near"])
        self.cells, self.verts, self.quads = d["cells"], d["verts"], d["quads"]
        self.stretch, self.inner, self.distance = d["stretch"], d["inner"], d["distance"]
        self.box = tuple(d["box"])
        self.shore = sh.Shore([(p, level) for p, level in zip(shapely.from_wkb(d["water"]), d["levels"])])
        self._of = np.full(d["z"].shape, -1)
        self._of[tuple((self.cells - d["low"]).T)] = np.arange(len(self.cells))

    def cell_at(self, xy: np.ndarray) -> np.ndarray:
        """The index of the 50 m cell at each point, -1 where there is none."""
        c = np.floor(np.asarray(xy) / CELL_M).astype(int) - self.surface.low
        inside = ((c >= 0) & (c < self._of.shape)).all(-1)
        c = np.clip(c, 0, np.array(self._of.shape) - 1)
        return np.where(inside, self._of[c[..., 0], c[..., 1]], -1)

    def owner(self, xy: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(the stretch, whether it is the inner part) of each point; NaN where there is no ground of ours."""
        k = self.cell_at(xy)
        return np.where(k < 0, np.nan, self.stretch[k]), self.inner[k] & (k >= 0)


def pieces(verts: np.ndarray, quad: np.ndarray, n: int = int(CELL_M / PIECE_M)) -> tuple[np.ndarray, np.ndarray]:
    """One quad cut into n x n bilinear pieces: (vertices, quads)."""
    q = verts[quad]
    u = np.linspace(0, 1, n + 1)
    a, b = (g.ravel()[:, None] for g in np.meshgrid(u, u, indexing="ij"))
    v = (1 - a) * (1 - b) * q[0] + a * (1 - b) * q[1] + a * b * q[2] + (1 - a) * b * q[3]
    k = (np.arange(n)[:, None] * (n + 1) + np.arange(n)[None]).ravel()
    return v, np.stack([k, k + n + 1, k + n + 2, k + 1], 1)


def over_cuts(line: rg.Line, xyz: np.ndarray) -> bool:
    """Whether any of the points lies in one of San Bruno's cuts, (s0, s1, l0, l1) beside centerline_red.json."""
    s, left = line.measure(xyz[:, :2])[:2]
    return any(((s > s0) & (s < s1) & (left > l0) & (left < l1)).any() for s0, s1, l0, l1 in SAN_BRUNO_CUTS)


def bad_cells(line: rg.Line, verts: np.ndarray, quads: np.ndarray, tiles: Raster) -> np.ndarray:
    """Which cells reach into a tunnel, stand over open rails, or lie over San Bruno station's openings to the sky and
    its hall, which the near tiles leave open for the station's own model (san_bruno_street.CUTS). Only cells hidden
    under near tiles may, and those are left out. Rails are looked for in PIECE_M pieces of each cell beside open track (a cell over
    the 11 m cut between two tunnels at s -11883 to -11872 had its corners and middle all over tunnel, so
    rg.bed_covers never sampled it, and it hung 8 m over the rail)."""
    middle = verts[quads].mean(1)[:, :2]
    by_tunnel = np.flatnonzero((line.measure(middle)[2] < 2 * CELL_M))
    bad = [k for k in by_tunnel if len(rg.bore_cuts(line, verts, quads[k:k + 1]))]
    kind, _ = line.beside(line.xy)
    by_open = cKDTree(line.xy[np.isin(kind, ["at_grade", "cut"])]).query(middle, distance_upper_bound=CELL_M)[0] < np.inf
    bad += [k for k in np.flatnonzero(by_open) if k not in bad and len(rg.bed_covers(line, *pieces(verts, quads[k])))]
    bad += [k for k in np.flatnonzero(line.measure(middle)[2] < CELL_M) if k not in bad and over_cuts(line, pieces(verts, quads[k])[0])]
    middle = verts[quads[bad]].mean(1)[:, :2] if bad else np.zeros((0, 2))
    bare = ~tiles(middle)
    assert not bare.any(), f"the far ground reaches into a tunnel at s {np.round(line.measure(middle[bare])[0])}"
    return np.array(bad, int)


NEAR_OVER_M = 0.02  # over a near tile's ground by more than this is in sight


def standing_over(points: np.ndarray, verts: np.ndarray, quads: np.ndarray, tiles: Raster) -> np.ndarray:
    """Which cells stand over one of the points, which must stay in sight, and lie wholly under near tiles, which draw the ground
    there. Over a tunnel the far ground is held up and cannot be let down: it covered a railroad track at Millbrae (s -17120 to
    -17100), and streets with their parked cars at some 100 cells more."""
    corner = np.floor(verts[quads][..., :2].min(1) / CELL_M + 0.5).astype(int)
    cell = {tuple(c): k for k, c in enumerate(corner)}
    at = np.array([cell.get(tuple(c), -1) for c in np.floor(points[:, :2] / CELL_M).astype(int)])
    points, at = points[at >= 0], at[at >= 0]
    u, v = ((points[:, :2] - corner[at] * CELL_M) / CELL_M).T
    z = verts[quads[at]]  # the cell's corners, in whichever order: by their place in it
    place = np.round((z[..., :2] - (corner[at] * CELL_M)[:, None]) / CELL_M)
    weight = np.prod(np.where(place > 0, np.stack([u, v], -1)[:, None], 1 - np.stack([u, v], -1)[:, None]), -1)
    over = (weight * z[..., 2]).sum(1) > points[:, 2]
    inside = (np.arange(int(CELL_M / FINE_M)) + 0.5) * FINE_M
    grid = np.stack(np.meshgrid(inside, inside), -1).reshape(-1, 2)
    return np.array([k for k in np.unique(at[over]) if tiles(corner[k] * CELL_M + grid).all()], int)


BOX_TALL_M = 20.0  # a box surface further over the far ground than this is a street or a building, not the box's roof
BOX_GAP_M = 0.05   # box surfaces nearer the far ground than this are a seam with it, not under or over it
BOX_STEP_M = 1.0   # in_boxes reads each cell's ground every so many metres
BOX_CHUNK = 500    # in_boxes compares so many box triangles at once with a cell's 2500 points


def plan_heights(tris: np.ndarray, points: np.ndarray) -> np.ndarray:
    """(points, triangles): each triangle's height over each plan point, nan where the point is not under it."""
    a, b, c = (tris[None, :, i] for i in range(3))
    v0, v1, v2 = (b - a)[..., :2], (c - a)[..., :2], points[:, None] - a[..., :2]
    den = v0[..., 0] * v1[..., 1] - v0[..., 1] * v1[..., 0]
    with np.errstate(all="ignore"):  # flat-on-edge triangles divide by 0 and are left out below
        u = (v2[..., 0] * v1[..., 1] - v2[..., 1] * v1[..., 0]) / den
        w = (v0[..., 0] * v2[..., 1] - v0[..., 1] * v2[..., 0]) / den
        under = (np.abs(den) > 1e-9) & (u >= -1e-6) & (w >= -1e-6) & (u + w <= 1 + 1e-6)
        return np.where(under, a[..., 2] + u * (b[..., 2] - a[..., 2]) + w * (c[..., 2] - a[..., 2]), np.nan)


def in_boxes(line: rg.Line, verts: np.ndarray, quads: np.ndarray, tiles: Raster) -> np.ndarray:
    """Which cells wholly under near tiles run through an underground station's or tunnel's box: somewhere their ground has a
    surface of the box under it and another one over it, less than BOX_TALL_M up. At San Bruno (s -12106 to -12054
    and s -11894) the far ground ran through the platform room just under its roof. The near tiles draw the ground there."""
    from check_flicker import read
    models = json.loads((ROOT / "assets" / "sf" / "models.json").read_text())
    boxes = [m for m in (models["models"] if isinstance(models, dict) else models)
             if m["kind"] in ("station", "tunnel") and m["url"].startswith(("sf/stations/", "sf/tunnels/"))
             and m.get("route", "red") in ("red", None) and m["url"] != "sf/tunnels/tunnel_seams.glb"
             and (ROOT / "assets" / m["url"]).exists()]
    s, across = line.measure(verts[quads].mean(1)[:, :2])[:2]
    step = np.arange(BOX_STEP_M / 2, CELL_M, BOX_STEP_M)
    grid = np.stack(np.meshgrid(step, step), -1).reshape(-1, 2)
    bad = set()
    for m in boxes:
        near = [k for k in np.flatnonzero((s > m["s0"] - CELL_M) & (s < m["s1"] + CELL_M) & (np.abs(across) < 2 * CELL_M))
                if k not in bad and tiles(verts[quads[k]][:, :2].min(0) + grid).all()]
        if not near:
            continue
        t, _, _, _ = read(ROOT / "assets" / m["url"])
        box = np.stack([t[..., 0], -t[..., 2], t[..., 1]], -1)  # the model's x, y up, z as east, north, up
        for k in near:
            points = verts[quads[k]][:, :2].min(0) + grid
            mine = box[((box[..., :2].max(1) >= points.min(0)) & (box[..., :2].min(1) <= points.max(0))).all(1)]
            if not len(mine):
                continue
            ground = np.nanmax(plan_heights(verts[quads[k]][[[0, 1, 2], [0, 2, 3]]], points), 1)[:, None]
            under = over = np.zeros(len(points), bool)
            for i in range(0, len(mine), BOX_CHUNK):  # in chunks: a station has some 10^5 triangles over one cell
                up = plan_heights(mine[i:i + BOX_CHUNK], points) - ground
                under, over = under | (up < -BOX_GAP_M).any(1), over | ((up > BOX_GAP_M) & (up < BOX_TALL_M)).any(1)
            if (under & over).any():
                bad.add(k)
    return np.array(sorted(bad), int)


def make() -> None:
    line = rg.Line()
    box = (*(np.floor((line.xy.min(0) - REACH_M) / CELL_M - 2) * CELL_M), *(np.ceil((line.xy.max(0) + REACH_M) / CELL_M + 2) * CELL_M))
    ij, centre = rg.grid_cells(box, CELL_M)
    distance = line.tree.query(centre)[0]
    own = (distance <= REACH_M) & ~rg.in_sf_square(centre) & ~rg.at_portal(line, ij, centre, CELL_M)
    ij, centre, distance = ij[own], centre[own], distance[own]
    fine_low = np.array(box[:2]) / FINE_M
    tiles = near_tiles(fine_low.astype(int), ((np.array(box[2:]) - box[:2]) / FINE_M).astype(int))
    dem = heights(line, box)
    step = int(CELL_M / DEM_PX_M)

    def height(xy: np.ndarray) -> np.ndarray:
        c = np.round((xy - box[:2]) / DEM_PX_M).astype(int)
        half = FINE_M / 2
        covered = np.any([tiles(xy + (a, b)) for a in (-half, half) for b in (-half, half)], axis=0)
        return corner_heights(line, xy, dem[c[:, 0], c[:, 1]].astype(float), covered)

    assert step * DEM_PX_M == CELL_M
    verts, quads = rg.mesh(ij, CELL_M, height)
    corner = np.round(verts[:, :2] / CELL_M).astype(int)
    near = near_ground()
    verts[:, 2] = let_down(line, corner, verts[:, 2], np.concatenate([near, rg.road_points(), rg.freight_points(), underpass_ground.floor_points()]))
    bc.log(f"  far world: {len(quads)} cells, {int(tiles.on.sum())} near cells")
    bodies = sh.surfaces(line, [verts])
    verts = sh.held_up(verts, sh.Shore(bodies), np.ones(len(verts), bool))
    drop = np.union1d(bad_cells(line, verts, quads, tiles), standing_over(np.concatenate([rg.freight_points(), near + (0, 0, NEAR_OVER_M)]), verts, quads, tiles))
    drop = np.union1d(drop, in_boxes(line, verts, quads, tiles)).astype(int)
    bc.log(f"  {len(drop)} cells under near tiles left out, where they would reach into a tunnel or a station's box, cover open rails, a railroad track or San Bruno's openings")
    keep = np.setdiff1d(np.arange(len(quads)), drop)
    low = corner.min(0)
    z = np.full(corner.max(0) - low + 2, np.nan)
    z[tuple((corner - low).T)] = verts[:, 2]
    covered, fine = apron(tiles, near, Surface(low, z))
    np.savez_compressed(OUT / "ground.npz", low=low, z=z, fine_low=tiles.low, near=tiles.on, apron=covered, fine=fine, cells=ij[keep],
                        verts=verts, quads=quads[keep], distance=distance[keep], inner=distance[keep] < INNER_M,
                        stretch=stretch_of(line.measure(centre[keep])[0]), box=np.array(box),
                        water=np.array([shapely.to_wkb(p) for p, _ in bodies]), levels=np.array([v for _, v in bodies]))
    stamp(OUT / "ground.npz", Path(__file__), float(line.s[0]), float(line.s[-1]))


def load() -> Ground:
    reason = why_stale(OUT / "ground.npz", Path(__file__))
    if reason:
        raise SystemExit(f"data/far_world/ground.npz: {reason}. Run pipeline/far_world_ground.py")
    return Ground()


def drawn(ground: Ground, mine: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(vertices, triangles) of the cells mine (a yes or no per cell), cut along the water, with their apron."""
    quads = ground.quads[mine]
    tri, across, wet = sh.cut(ground.verts, quads, ground.shore, np.ones(len(quads), bool))
    dry = np.delete(quads, np.r_[across, wet], axis=0)
    parts = [ground.verts[dry[:, [0, 1, 2]]], ground.verts[dry[:, [0, 2, 3]]], tri]
    s = ground.surface
    n = int(CELL_M / FINE_M)
    c = (ground.cells[mine][:, None] * n + np.stack(np.meshgrid(range(n), range(n), indexing="ij"), -1).reshape(-1, 2)).reshape(-1, 2) - s.fine_low
    c = c[s.on_apron.on[tuple(c.T)]]
    corner = [np.column_stack([(c + d + s.fine_low) * FINE_M, s.fine[tuple((c + d).T)] + APRON_OVER_M]) for d in ((0, 0), (1, 0), (1, 1), (0, 1))]
    parts += [np.stack([corner[0], corner[1], corner[2]], 1), np.stack([corner[0], corner[2], corner[3]], 1)]
    tris = np.concatenate(parts)
    return sh.joined(tris[~np.isnan(tris).any((1, 2))])


def check() -> None:
    z = np.array([[0.0, 1.0, 2.0], [1.0, 3.0, 4.0], [2.0, 4.0, np.nan]])
    s = Surface(np.array([0, 0]), z)
    assert np.allclose(s(np.array([[50.0, 25.0], [25.0, 25.0], [40.0, 10.0]])), [2.0, 1.5, 0.8 + 0.2 * 2]), "on the split triangles"
    assert np.isnan(s(np.array([[90.0, 60.0], [-5.0, 10.0]]))).all(), "nothing where a corner is missing"
    assert stretch_of(np.array([-18579.0, -15001.0, 0.0, 42282.0])).tolist() == [-18000.0, -18000.0, 0.0, 39000.0]


if __name__ == "__main__":
    check()
    if "--check" not in sys.argv:
        OUT.mkdir(parents=True, exist_ok=True)
        make()
