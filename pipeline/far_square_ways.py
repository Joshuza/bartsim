"""The streets of San Francisco's far square beside the Red Line, from Colma to Balboa Park, as meshes.

The far world's streets (pipeline/far_world_streets.py) leave this square out, because it has its own far ground
(blender/build_far_terrain.py). Every street stopped where the near tiles end, at a ledge 1 to 6 m high: this ground lies
that far under the near tiles. This adds one model and leaves the far ground as it is:
  apron    a strip APRON_M wide around the near tiles that comes down from their edge to the far ground, with the same photo
  streets  asphalt, sidewalks, paint and bridges to REACH_M from the open track, made by far_world_streets.py's own rules
           and in its materials, laid on the apron and on the far ground's own triangles

  uv run --no-project --with pyarrow --with shapely==2.2.0 --with numpy==2.5.5 --with scipy --with pillow --with certifi \\
      python pipeline/far_square_ways.py [--check] [OUT.glb]
Reads  assets/sf/far_terrain.glb, the near tiles, data/above_ground/far/ortho_streets.jpg, data/far_world/map/roads.parquet
Writes assets/sf/far_world/roads_inner_sf.glb, or OUT.glb. Its entry is assets/sf/models.d/far_world_roads_inner_sf.json
"""
from __future__ import annotations

import heapq
import io
import json
import resource
import struct
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import shapely
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]
import far_world_ground as fg  # noqa: E402
import far_world_roads as fr  # noqa: E402
import far_world_streets as fs  # noqa: E402
import red_line_ground as rg  # noqa: E402
import shoreline as sh  # noqa: E402
from ground_under import near_ground  # noqa: E402
from near_model import Glb, normals  # noqa: E402
from on_ground import BLOCK_M, SLIVER_M2, laid  # noqa: E402

FAR = ROOT / "data" / "above_ground" / "far"
OUT = ROOT / "assets" / "sf" / "far_world" / "roads_inner_sf.glb"
SQUARE_S = (-6968.0, 0.0)  # the Red Line inside the square, to where it goes under the city for good
REACH_M = 900.0
APRON_CLEAR_M = 0.02
LOW_M = 1.5                # a ramp lower than this has no parapets
EDGE_RAMP = 0.1            # a ramp reaches a near tile's street at its height, this steep at most
TRACK_M = 20.0             # the near tiles' holes this near the track are the track's and the stations' own
GLEN_PARK = (-60.0, 160.0) # from this s on, blender/build_above_ground.py draws the ground this far to either side
OVER_FAR_M = 0.05          # the apron over the far ground at its outer rim
# As blender/build_far_world.py SURFACES, in the numbers its files hold
PAINT = {"asphalt": ("red_ground_near_street_far", (0.0343, 0.0369, 0.0382)), "walk": ("red_ground_near_street_far_walk", (0.0723, 0.0762, 0.0742)),
         "deck": ("far_deck", (0.4179, 0.4072, 0.3813)), "white": ("street_paint_white_far", (0.55, 0.55, 0.52)),
         "yellow": ("street_paint_yellow_far", (0.52, 0.34, 0.06))}


def plan_z(tri: np.ndarray, xy: np.ndarray) -> np.ndarray:
    """The height of each triangle's plane (n, 3, 3) at its own points (n, m, 2)."""
    a, u, v = tri[:, :1], tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    d, det = xy - a[..., :2], (u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0])[:, None]
    s = (d[..., 0] * v[:, 1:2] - d[..., 1] * v[:, :1]) / det
    t = (d[..., 1] * u[:, :1] - d[..., 0] * u[:, 1:2]) / det
    return a[..., 2] + s * u[:, 2:] + t * v[:, 2:]


class FarGround:
    """The far ground's drawn triangles near the track."""

    def __init__(self, box: tuple[float, ...]) -> None:
        glb = Glb(ROOT / "assets" / "sf" / "far_terrain.glb")
        tris = np.concatenate([t for n in glb.doc["nodes"] if n["name"].startswith("far_r") for _, t in glb.parts(n)])
        inside = ((tris[..., :2].max(1) > box[:2]) & (tris[..., :2].min(1) < box[2:])).all(1)
        self.tris = tris[inside & (normals(tris)[0][:, 2] > 0.05)]
        self.shapes = shapely.polygons(self.tris[..., :2])
        self.tree = shapely.STRtree(self.shapes)

    def __call__(self, xy: np.ndarray) -> np.ndarray:
        xy = np.asarray(xy, float)
        i, k = self.tree.query(shapely.points(xy), predicate="intersects")
        out = np.full(len(xy), -np.inf)
        np.maximum.at(out, i, plan_z(self.tris[k], xy[i][:, None])[:, 0])
        return np.where(np.isfinite(out), out, np.nan)


class Surface:
    """What a street lies on: the near tiles' ground, the apron around them, and past it the far ground."""

    def __init__(self, line: rg.Line, far: FarGround, tiles: fg.Raster, near: np.ndarray) -> None:
        self.far, self.tiles, self.low = far, tiles, tiles.low
        covered, fine = fg.apron(tiles, near, far)
        self.middle = (np.stack(np.meshgrid(*map(np.arange, tiles.on.shape), indexing="ij"), -1) + self.low + 0.5) * fg.FINE_M
        s, left = line.measure(self.middle.reshape(-1, 2))[:2]
        left = np.abs(left)
        kept_off = ((left < TRACK_M) | ((s > GLEN_PARK[0]) & (left < GLEN_PARK[1]))).reshape(tiles.on.shape)
        self.ours = ~tiles.on & ~kept_off & rg.in_sf_square(self.middle.reshape(-1, 2)).reshape(tiles.on.shape)
        self.apron = fg.Raster(self.low, covered & self.ours)
        k = np.round(near[:, :2] / fg.FINE_M).astype(int) - self.low
        ok = (np.abs(near[:, :2] / fg.FINE_M - np.round(near[:, :2] / fg.FINE_M)).max(1) < 0.01) & (k >= 0).all(1) & (k < fine.shape).all(1)
        top = np.full(fine.shape, -np.inf)
        np.maximum.at(top, tuple(k[ok].T), near[ok, 2])
        self.fine = np.where(np.isfinite(fine), fine + OVER_FAR_M, np.where(np.isfinite(top), top, np.nan))
        edge = np.isfinite(top) & np.isfinite(fine)
        self.fine[edge] = top[edge]  # where the two meet, exactly the near tiles' own height
        self.lift_over_far(~edge)

    def lift_over_far(self, free: np.ndarray) -> None:
        """The far ground bends between the apron's corners, so it came through: the free corners there go up by as much."""
        c = np.argwhere(self.apron.on)
        share = np.stack(np.meshgrid(*[np.linspace(0.01, 0.99, 5)] * 2), -1).reshape(-1, 2)
        points = ((c[:, None] + self.low + share) * fg.FINE_M).reshape(-1, 2)
        far = self.far(points)
        for _ in range(4):
            under = np.nan_to_num(far + APRON_CLEAR_M - fg.Surface.read(self.fine, self.low, fg.FINE_M, points)).reshape(len(c), -1).max(1)
            up = np.zeros(self.fine.shape)
            for d in ((0, 0), (1, 0), (1, 1), (0, 1)):
                np.maximum.at(up, tuple((c + d).T), under)
            self.fine += np.where(free, np.maximum(up, 0), 0)

    def __call__(self, xy: np.ndarray) -> np.ndarray:
        xy = np.asarray(xy, float)
        fine = fg.Surface.read(self.fine, self.low, fg.FINE_M, xy)
        near = (self.tiles(xy) | self.apron(xy)) & np.isfinite(fine)
        out = fine.copy()
        out[~near] = self.far(xy[~near])
        return out


class Ground:
    """What far_world_streets.Net and far_world_roads.held_up ask of a ground."""

    def __init__(self, surface: Surface, shore: object) -> None:
        self.surface, self.near, self.shore = surface, surface.tiles, shore
        self.away = ndimage.distance_transform_edt(~surface.tiles.on, sampling=fg.FINE_M)

    def from_near(self, xy: np.ndarray) -> np.ndarray:
        """How far each point is from the near tiles, to a cell."""
        c = np.clip(np.floor(xy / fg.FINE_M).astype(int) - self.surface.low, 0, np.array(self.away.shape) - 1)
        return np.maximum(self.away[tuple(c.T)] - fg.FINE_M, 0)


def table_near(line: rg.Line, way: cKDTree) -> pa.Table:
    """The map's rows that come near the square's open track."""
    table = pq.read_table(fg.OUT / "map" / "roads.parquet")
    shapes = fr.lines_of(line.frame, table["wkb"].to_pylist())
    reach = shapely.MultiPoint(way.data[::20]).buffer(REACH_M + 400)
    shapely.prepare(reach)
    return table.filter(pa.array(shapely.intersects(reach, shapes)))


def raised(r: fr.Roads, z: np.ndarray, start: list[tuple[float, int]], joined: dict[int, np.ndarray]) -> np.ndarray:
    """As far_world_roads.raised(), but a ramp that meets rising ground comes down on it sooner. There a ramp keeps its height
    over a hill it climbs: here, where streets climb faster than a ramp, a loop of a bridge and a hill rose without end."""
    lift = np.zeros(len(z))
    queue = [(-h, i) for h, i in start if np.isfinite(h)]
    heapq.heapify(queue)
    while queue:
        h, i = heapq.heappop(queue)
        if not -h > lift[i] + 0.05:
            continue
        lift[i] = -h
        for j in ([i - 1] if i and r.next[i - 1] else []) + ([i + 1] if r.next[i] else []):
            if np.isfinite(z[j]):
                hill = z[j] - z[i] if r.up[i] and r.up[j] else max(z[j] - z[i], 0.0)
                heapq.heappush(queue, (h + fr.RAMP * abs(r.run[j] - r.run[i]) + hill, j))
        for j in joined.get(i, ()):
            if np.isfinite(z[j]):
                heapq.heappush(queue, (h + z[j] - z[i], int(j)))
    return lift


def carry_over(r: fr.Roads, z: np.ndarray, lift: np.ndarray, near: np.ndarray, drawn: np.ndarray, joined: dict[int, np.ndarray]) -> np.ndarray:
    """The points over near tiles of a bridge that leaves them, down to where it lands. The near tiles leave bridges like San
    Pedro Road's over Interstate 280 (s -4746) to the freeway's model, which has none there. Their lift is raised in place
    so that such a bridge starts at its street's height."""
    out, seen = np.zeros(len(z), bool), np.zeros(len(z), bool)
    for first in np.flatnonzero(r.up & r.next & near & np.r_[~near[1:], False] & ~drawn & (lift > fs.HIGH_M)):
        if seen[first]:
            continue
        group, lands, queue = [], [], [int(first)]
        while queue:
            i = queue.pop()
            if seen[i] or not near[i]:
                continue
            if not lift[i] > 0.05:
                lands.append(i)
                continue
            seen[i] = True
            group.append(i)
            queue += [i - 1] * bool(i and r.next[i - 1]) + [i + 1] * bool(r.next[i]) + [int(j) for j in joined.get(i, ())]
        beyond = [i + d for i in lands for d in (-1, 1) if 0 <= i + d < len(z) and r.road[i + d] == r.road[i] and near[i + d]]
        out[group + lands + beyond] = True  # its last step lies on the street, so no corner of its end hangs over the cut
        if lands:
            lift[group] = np.maximum(lift[group], z[lands].min() + 0.2 - z[group])
            lift[lands] = fs.HIGH_M + 0.01  # still a bridge there, with sides
    return out


def roads_here(line: rg.Line, ground: Ground, way: cKDTree) -> dict[str, np.ndarray]:
    """The roads of the square as far_world_roads.make() saves the rest: where each point lies, its height and whether it is ours."""
    small = table_near(line, way)
    fr.pq = SimpleNamespace(read_table=lambda _: small)
    rows, rails = fr.read(line)
    modelled = fr.Modelled()
    r = fr.Roads(rows, modelled)
    z = ground.surface(r.xy)
    deck, wide, drawn = modelled.beside(r.xy, r.ways())
    joined = fr.joints(r)
    lift = raised(r, z, fr.held_up(r, rails, ground, z, deck), joined)
    known = np.zeros(len(rows), bool)
    known[r.road[np.isfinite(deck)]] = True
    meets = ~r.up & ~known[r.road] & ~ground.near(r.xy)  # a ramp down to a near tile's street, not to a modelled freeway at its own height
    lift[meets] = np.minimum(lift[meets], EDGE_RAMP * ground.from_near(r.xy[meets]))
    near = ground.near(r.xy)
    carried = carry_over(r, z, lift, near, drawn, joined)
    lift[near & ~r.up & ~known[r.road] & ~carried] = 0  # the near tiles draw those streets on the ground
    away = way.query(r.xy)[0]
    drawn &= np.r_[True, drawn[:-1] | ~r.next[:-1]] & np.r_[drawn[1:] | ~r.next[:-1], True]
    foot = np.isin(r.kind[r.road], [fr.KINDS.index(k) for k in fr.FOOT])
    show = ~r.under & ~drawn & (away < REACH_M) & np.isfinite(z) & rg.in_sf_square(r.xy) & ~(foot & (lift > fr.FOOTBRIDGE_M))
    wide = fr.widths(r.road, np.array([fr.WIDTH[k] for k in fr.KINDS])[r.kind[r.road]], wide)
    return dict(first=r.first, kind=r.kind, one_way=r.one_way, wide=wide, xy=r.xy, run=r.run, z=z, lift=lift, up=r.up, show=show, away=away, carried=carried)


def on_far(shape: shapely.Geometry, far: FarGround, over: float) -> np.ndarray:
    """A flat shape on the far ground, cut along its triangles: (n, 3, 3)."""
    k = far.tree.query(shape, predicate="intersects")
    out = [np.zeros((0, 3, 3))]
    for i, piece in zip(k, shapely.intersection(far.shapes[k], shape)):
        for p in sh.polygons(piece, SLIVER_M2):
            tri = sh.triangles(p)
            out.append(np.dstack([tri, plan_z(np.broadcast_to(far.tris[i], (len(tri), 3, 3)), tri) + over]))
    return np.concatenate(out)


def cells(on: np.ndarray, low: np.ndarray, square: shapely.Polygon) -> shapely.Geometry:
    """The marked 10 m cells in a block as one shape."""
    i, j = (np.array(square.bounds[:2]) / fg.FINE_M).astype(int) - low
    n = int(BLOCK_M / fg.FINE_M)
    c = np.argwhere(on[i:i + n, j:j + n]) + (i, j) + low
    return shapely.union_all(shapely.box(*(c * fg.FINE_M).T, *((c + 1) * fg.FINE_M).T))


def clear_decks(strips: dict[str, tuple[np.ndarray, np.ndarray]]) -> tuple[tuple[np.ndarray, np.ndarray], tuple[np.ndarray, np.ndarray]]:
    """(walks, sides) of the strips without what stands on another road's deck: a footway mapped beside a road and drawn
    inside its width, and the parapets of two decks across each other where they join."""
    road = strips["asphalt"][1].reshape(-1, 3, 3)
    flat = shapely.buffer(shapely.polygons(road[..., :2]), -0.3)
    tree = shapely.STRtree(flat)

    def on_deck(tris: np.ndarray, whole: bool) -> np.ndarray:
        middle = tris.reshape(-1, 3, 3).mean(1)
        i, k = tree.query(shapely.points(middle[:, :2]), predicate="intersects")
        hit = np.zeros(len(middle), bool)
        hit[i[np.abs(plan_z(road[k], middle[i, None, :2])[:, 0] - middle[i, 2]) < 2.0]] = True
        hit = hit.reshape(tris.shape[:2])
        return hit.all(1) if whole else hit

    at, walk = strips["walk"]
    keep = ~on_deck(walk, True) if len(walk) else np.zeros(0, bool)
    place, side = strips["deck"]
    return (at[keep], walk[keep]), sides_left(place, side, on_deck(side, False))


def without_parapets(net: fs.Net, place: np.ndarray, side: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The strips' sides with no parapet beside a ramp's low end: four low walls stood across a junction at D Street (s -4560)."""
    k = net.steps(np.ones(len(net.xy), bool))
    k = k[cKDTree((net.xy[k] + net.xy[k + 1]) / 2).query(place)[1]]
    low = ~(net.up[k] | net.up[k + 1]) & (np.maximum(net.lift[k], net.lift[k + 1]) < LOW_M)
    outer = side[:, [0, 1, 4, 5]].copy()  # far_world_streets.side(): two outer triangles and two inner ones for each edge
    for first in (0, 2):
        quad = outer[:, first:first + 2].reshape(len(outer), 6, 3)
        same = (np.abs(quad[:, :, None, :2] - quad[:, None, :, :2]) < 1e-6).all(-1)
        top = np.where(same, quad[:, None, :, 2], -np.inf).max(-1)
        quad[..., 2] -= np.where(quad[..., 2] > top - 1e-6, fs.PARAPET_M - fr.LIFT_M / 2, 0)
        outer[:, first:first + 2] = quad.reshape(-1, 2, 3, 3)
    out = side.copy()
    out[low] = np.concatenate([outer, outer], 1)[low]
    keep = np.ones(side.shape[:2], bool)
    keep[low, 4:] = False
    return np.repeat(place, side.shape[1], 0)[keep.ravel()], out.reshape(-1, 1, 3, 3)[keep.ravel()]


def sides_left(place: np.ndarray, side: np.ndarray, hit: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The parapets' triangles that are not hit, each with its step's place."""
    return np.repeat(place, side.shape[1], 0)[~hit.ravel()], side.reshape(-1, 1, 3, 3)[~hit.ravel()]


def streets(ground: Ground, way: cKDTree) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Every surface as one mesh."""
    net, surface = fs.Net(ground), ground.surface
    carried, beside = fr.load()["carried"], net.beside
    net.covered = net.covered & ~carried
    net.beside = lambda edge: np.where(carried, net.z, beside(edge))  # level from side to side, though the ground falls away there
    flat, tris = fs.Flat(net), {name: [] for name in fs.SURFACES}
    k = net.steps(net.freeway[net.road] & ~net.up)
    lanes, half = shapely.linestrings(np.stack([net.xy[k], net.xy[k + 1]], 1)), net.wide[k] / 2 + 1
    motorways = shapely.STRtree(lanes)
    strips = fs.strips(net)
    strips["deck"] = without_parapets(net, *strips["deck"])
    strips["walk"], strips["deck"] = clear_decks(strips)
    for name, (at, t) in strips.items():
        ours = (fg.Raster(surface.low, surface.ours)(at) | surface.tiles(at)) & (way.query(at)[0] < REACH_M)
        if name == "piers":  # none on a freeway's lanes
            i, j = motorways.query(shapely.points(at), predicate="dwithin", distance=half.max())
            ours[i[shapely.distance(shapely.points(at[i]), lanes[j]) < half[j]]] = False
        tris["deck" if name == "piers" else name].append(t[ours].reshape(-1, 3, 3))
    ours = surface.ours & (way.query(surface.middle.reshape(-1, 2))[0].reshape(surface.ours.shape) < REACH_M)
    rim, rest = ours & surface.apron.on, ours & ~surface.apron.on
    for block in np.unique((np.argwhere(ours) + surface.low) // int(BLOCK_M / fg.FINE_M), axis=0):
        square = shapely.box(*(block * BLOCK_M), *((block + 1) * BLOCK_M))
        shapes = flat.shapes(square)
        for on, lay in ((rim, None), (rest, on_far)):
            area = cells(on, surface.low, square)
            if area.is_empty:
                continue
            for name, shape in shapes.items():
                paint = name in ("yellow", "white")
                over = fr.LIFT_M + (fs.PAINT_M if paint else 0.0)
                part = shape.intersection(area).simplify(0.02 if paint else 0.15)
                if part.is_empty:
                    continue
                if lay:
                    tris[name].append(lay(part, surface.far, over))
                else:
                    v, f = laid(part, surface, lambda _: fg.FINE_M, over)
                    tris[name].append(v[f])
    return {name: fs.joined(t) for name, t in tris.items()}


def apron_mesh(surface: Surface) -> tuple[np.ndarray, np.ndarray]:
    """The strip's triangles, each cell split from its south-west corner as Surface reads it."""
    c = np.argwhere(surface.apron.on)
    sw, se, ne, nw = (np.column_stack([(c + d + surface.low) * fg.FINE_M, surface.fine[tuple((c + d).T)]]) for d in ((0, 0), (1, 0), (1, 1), (0, 1)))
    tris = np.concatenate([np.stack([sw, se, ne], 1), np.stack([sw, ne, nw], 1)])
    return fs.joined([tris[np.isfinite(tris).all((1, 2))]])


def picture(verts: np.ndarray) -> tuple[bytes, np.ndarray]:
    """(the far ground's photo over these points as a JPEG, each point's place in it)."""
    e = json.loads((FAR / "far.json").read_text())["extent"]
    with Image.open(FAR / "ortho_streets.jpg") as whole:
        px = np.column_stack([(verts[:, 0] - e["x0"]) / (e["x1"] - e["x0"]) * whole.width, (e["y1"] - verts[:, 1]) / (e["y1"] - e["y0"]) * whole.height])
        low, high = np.floor(px.min(0)).astype(int) - 2, np.ceil(px.max(0)).astype(int) + 2
        data = io.BytesIO()
        whole.crop((*low.tolist(), *high.tolist())).save(data, "JPEG", quality=85)
    return data.getvalue(), (px - low) / (high - low)


def write(path: Path, apron: tuple[np.ndarray, np.ndarray], meshes: dict[str, tuple[np.ndarray, np.ndarray]]) -> None:
    """One .glb, y up, as the other far roads: a node for each surface."""
    blob, views, accessors, nodes, shapes, materials = bytearray(), [], [], [], [], []

    def view(data: bytes, **more: int) -> int:
        blob.extend(b"\0" * (-len(blob) % 4))
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), **more})
        blob.extend(data)
        return len(views) - 1

    def numbers(a: np.ndarray, kind: str, **more: object) -> int:
        a = np.ascontiguousarray(a)
        target = 34963 if kind == "SCALAR" else 34962
        accessors.append({"bufferView": view(a.tobytes(), target=target), "componentType": 5125 if a.dtype == np.uint32 else 5126, "count": len(a), "type": kind, **more})
        return len(accessors) - 1

    def add(name: str, mesh: tuple[np.ndarray, np.ndarray], look: dict, **attributes: int) -> None:
        v, f = mesh
        up = np.column_stack([v[:, 0], v[:, 2], -v[:, 1]]).astype("<f4")
        place = numbers(up, "VEC3", min=up.min(0).tolist(), max=up.max(0).tolist())
        materials.append({"doubleSided": True, **look})
        shapes.append({"name": name, "primitives": [{"attributes": {"POSITION": place, **attributes}, "indices": numbers(f.astype("<u4").ravel(), "SCALAR"), "material": len(materials) - 1}]})
        nodes.append({"mesh": len(shapes) - 1, "name": name})

    image, uv = picture(apron[0])
    add("far_apron", apron, {"name": "far_ground_apron", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicFactor": 0, "roughnessFactor": 1}},
        TEXCOORD_0=numbers(uv.astype("<f4"), "VEC2"))
    for name, mesh in meshes.items():
        if len(mesh[1]):
            add(f"far_{name}", mesh, {"name": PAINT[name][0], "pbrMetallicRoughness": {"baseColorFactor": [*PAINT[name][1], 1], "metallicFactor": 0, "roughnessFactor": 0.95}})
    images = [{"bufferView": view(image), "mimeType": "image/jpeg", "name": "far_ground_apron"}]
    blob.extend(b"\0" * (-len(blob) % 4))
    text = json.dumps({"asset": {"version": "2.0", "generator": "far_square_ways.py"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": shapes,
                       "materials": materials, "textures": [{"source": 0, "sampler": 0}], "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}],
                       "images": images, "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    path.write_bytes(struct.pack("<4sIIII", b"glTF", 2, 28 + len(text) + len(blob), len(text), 0x4E4F534A) + text + struct.pack("<II", len(blob), 0x004E4942) + blob)


def square_ground(line: rg.Line) -> tuple[Ground, cKDTree]:
    """(the ground of the square, the open track in it)."""
    kind, _ = line.beside(line.xy)
    way = line.xy[(line.s > SQUARE_S[0]) & (line.s < SQUARE_S[1]) & (kind != "tunnel")]
    low = np.floor((way.min(0) - REACH_M - 500) / BLOCK_M) * BLOCK_M
    high = np.ceil((way.max(0) + REACH_M + 500) / BLOCK_M) * BLOCK_M
    tiles = near_raster(line, low, high)
    near = near_ground()
    near = near[((near[:, :2] > low) & (near[:, :2] < high)).all(1)]
    water = np.load(fg.OUT / "ground.npz")
    shore = sh.Shore(list(zip(shapely.from_wkb(water["water"]), water["levels"])))
    return Ground(Surface(line, FarGround((*low, *high)), tiles, near), shore), cKDTree(way)


def near_raster(line: rg.Line, low: np.ndarray, high: np.ndarray) -> fg.Raster:
    """fg.near_tiles for a box: that one asks for room for the whole line."""
    first = np.floor((line.xy.min(0) - fg.REACH_M) / fg.FINE_M).astype(int)
    whole = fg.near_tiles(first, np.ceil((line.xy.max(0) + fg.REACH_M) / fg.FINE_M).astype(int) - first)
    a, b = (np.round(p / fg.FINE_M).astype(int) - first for p in (low, high))
    return fg.Raster(a + first, whole.on[a[0]:b[0], a[1]:b[1]])


def log(what: str) -> None:
    used = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e9  # bytes on a Mac
    print(f"  {time.process_time():.0f} s, {used:.1f} GB: {what}", flush=True)


def make(path: Path) -> None:
    line = rg.Line()
    ground, way = square_ground(line)
    log("ground")
    roads = roads_here(line, ground, way)
    log(f"{len(roads['kind'])} roads")
    fr.load = lambda: roads  # far_world_streets.Net reads its roads there
    apron, meshes = apron_mesh(ground.surface), streets(ground, way)
    write(path, apron, meshes)
    print(f"{path.name}: {path.stat().st_size / 1e6:.2f} MB, apron {len(apron[1])}, " + ", ".join(f"{k} {len(f)}" for k, (_, f) in meshes.items()))


def check() -> None:
    tri = np.array([[[0.0, 0, 1], [10, 0, 2], [0, 10, 4]]])
    assert np.allclose(plan_z(tri, np.array([[[10.0, 0], [0, 10], [5, 5]]])), [[2, 4, 3]]), "on the triangle's plane"


if __name__ == "__main__":
    check()
    if "--check" not in sys.argv:
        make(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT)
