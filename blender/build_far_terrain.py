"""Build the far view around the open stretch: the ground of a 12 km square from the USGS 3DEP
elevation model, draped with the aerial photo, and the buildings within reach as simple blocks,
so the free camera and the cab both see the real hills on the horizon and never the edge of
the world. The detailed corridor (blender/build_above_ground.py, 150 m either side of the track)
lies on top of it: the far ground runs on under the corridor a few metres lower, so where the sim
hides the corridor's chunks away from the train (sim/src/models.js) the ground is still there.

Run headless after pipeline/fetch_far_terrain.py, through the heavy-job slot:
  nice -n 10 /Applications/Blender.app/Contents/MacOS/Blender --background \
      --python blender/build_far_terrain.py
With -- --red-line it also sinks the ground along the Red Line's new track south of Balboa Park
(Daly City and Colma lie in the square), where that line's own near ground lies on top.

Reads  data/above_ground/far/dem.npz, far.json (pipeline/fetch_far_terrain.py),
       shore.npz and ortho_shore.jpg (pipeline/shoreline.py: the cells the Bay and the ocean take, and
       the photo without its water), and ortho_streets.jpg in its place when it is there (pipeline/far_square_streets.py:
       the same photo with the streets near the Red Line painted in),
       data/above_ground/plan.json (where the open cut and the tunnels are), assets/sf/centerline.json
       and data/open_air/*/plan_s*.json (footprints the open-air tiles draw, which get no block here)
Writes assets/sf/far_terrain.glb (chunks far_r0_c0 ... far_r2_c2) and assets/sf/models.d/far_terrain.json,
       which gives the range of track inside the square that is open to the sky (the Red Line from
       Colma to Balboa Park, then the open stretch), so the sim fetches it only near there.

Levels of detail: the middle chunk keeps every DEM sample (about 19 by 24 m), the eight around it
every second one. The aerial photo (4 m a pixel) is kept whole only over the middle chunk, where the
open stretch is; the eight around it, at least 1.1 km from the track, use it at half that (8 m a
pixel), as the cab cannot tell the two apart from there (download size). Chunks meet with a skirt hanging 15 m down from each edge, so a finer edge never
shows a crack against a coarser one. Where the track runs in a tunnel or box under the far ground,
the ground is held at least COVER_U above the rail, so no tunnel roof ever shows through.
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ground_under import lowered, near_ground  # noqa: E402
from open_air_drawn import drawn_by_open_air  # noqa: E402
FAR = ROOT / "data" / "above_ground" / "far"
GLB = ROOT / "assets" / "sf" / "far_terrain.glb"
MODELS_D = ROOT / "assets" / "sf" / "models.d" / "far_terrain.json"
GRID = 3  # chunks a side
OUTER_PHOTO_SCALE = 2  # the outer chunks' photo is this many times coarser
SKIRT_M = 15.0
SKIRT_LEAN = 0.998  # a skirt's foot stands this share of the way out from its chunk's middle to the edge
CORRIDOR_L = 140.0  # the corridor's own ground reaches about this far from the track
CORRIDOR_S = (0.0, 1560.0)  # the corridor's rows (plan_above_ground.py S_RANGE)
SINK_L, SINK_M = 220.0, 3.0  # under the corridor the far ground sinks this much, easing to none at SINK_L
TRACK_BAND = 70.0  # either side of both tracks: wider than a coarse cell's diagonal (38 by 48 m, 61 m)
CUT_BELOW = 2.0  # where a track is open, the far ground in the band stays this far under its rail
OPEN_TYPES = {"open_cut", "at_grade", "portal_transition", "aerial"}  # sections.json types open to the sky
COVER_U = 5.0  # where a track is covered, the far ground stays this far above its rail (box roof 4.45 m + 0.5 m outline)
# The corridor facades' wall colours (pipeline/open_air_textures.py WALL_COLOURS, from film frames
# 28660 and 28615, halfway to neutral) as plain linear albedo, in the same order.
WALL_COLOURS = {"cream": (0.533, 0.482, 0.395), "pale": (0.498, 0.481, 0.432), "stone": (0.504, 0.479, 0.427),
                "white": (0.483, 0.475, 0.453), "blue": (0.414, 0.495, 0.501)}
OWN_GROUND = 3
NEAR_CELL_M = 10.0  # between the near ground's points (pipeline/red_line_ground.py CELL_M)
BOXY = 0.6  # footprints filling at least this much of their bounding rectangle are drawn as it
BUILDINGS_FROM, BUILDINGS_TO = 140.0, 1200.0  # blocks this far from the corridor's track (closer ones are the corridor's)
# --red-line: also shape the ground along the Red Line's new track (assets/sf/centerline_red.json,
# s below 0 and past 20068), whose own near ground (pipeline/red_line_ground.py, NEAR_M 300 m)
# lies on top of this one: sunk RED_SINK_M within RED_SINK_FULL of it, easing to none at RED_SINK_TO.
RED_NEW = (0.0, 20068.0)  # the Red Line's s outside this range is its new track
RED_SINK_M, RED_SINK_FULL, RED_SINK_TO = 3.0, 320.0, 500.0
RED_OPEN = ("at_grade", "cut", "bridge")  # its segment kinds open to the sky
RED_CLEAR_M = 25.0  # no block within this of it: both tracks (up to 16 m apart) and a margin


def log(*a: object) -> None:
    print("[far]", *a, flush=True)


def material(name: str, image: Path | None, colour=(0.5, 0.5, 0.5)) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree if mat.node_tree and mat.node_tree.nodes else (setattr(mat, "use_nodes", True) or mat.node_tree)
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*colour, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.95
    if image is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(image))
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def photo(name: str, ext: dict, box: tuple[float, float, float, float], scale: int) -> tuple[bpy.types.Material, dict]:
    """The aerial photo over box (x0, x1, y0, y1 inside the square ext) at 1/scale of its pixels,
    saved next to it and made a material, with the extent its pixels really cover (for the UVs)."""
    painted = FAR / "ortho_streets.jpg"  # with the streets of Daly City and Colma (pipeline/far_square_streets.py)
    src = bpy.data.images.load(str(painted if painted.exists() else FAR / "ortho_shore.jpg"))
    w, h = src.size
    px = np.array(src.pixels[:], np.float32).reshape(h, w, 4)  # rows from the bottom, as v
    fx = lambda x: (x - ext["x0"]) / (ext["x1"] - ext["x0"]) * w  # noqa: E731
    fy = lambda y: (y - ext["y0"]) / (ext["y1"] - ext["y0"]) * h  # noqa: E731
    c0, c1, r0, r1 = int(fx(box[0])), int(np.ceil(fx(box[1]))), int(fy(box[2])), int(np.ceil(fy(box[3])))
    crop = px[r0:r1, c0:c1]
    out = bpy.data.images.new(name, c1 - c0, r1 - r0)
    out.pixels.foreach_set(crop.ravel())
    out.scale((c1 - c0) // scale, (r1 - r0) // scale)
    out.filepath_raw, out.file_format = str(FAR / f"{name}.jpg"), "JPEG"
    bpy.context.scene.render.image_settings.quality = 86
    out.save()
    bpy.data.images.remove(src)
    bpy.data.images.remove(out)
    covers = {"x0": ext["x0"] + c0 / w * (ext["x1"] - ext["x0"]), "x1": ext["x0"] + c1 / w * (ext["x1"] - ext["x0"]),
              "y0": ext["y0"] + r0 / h * (ext["y1"] - ext["y0"]), "y1": ext["y0"] + r1 / h * (ext["y1"] - ext["y0"])}
    log(f"photo {name}: {(c1 - c0) // scale} x {(r1 - r0) // scale} pixels")
    return material(name, FAR / f"{name}.jpg"), covers


class Track:
    """A centerline in plan, for (s, l) of many points at once (nearest point, then its tangent).
    The other track's file gives each point the main track's s beside it (s_main), and its rail
    height is the main track's there."""

    def __init__(self, name: str = "centerline.json") -> None:
        from mathutils.kdtree import KDTree  # noqa: PLC0415
        p = np.array(json.loads((ROOT / "assets" / "sf" / name).read_text())["points"])
        self.s, self.xyz = p[:, 0], p[:, 1:4]
        self.s_main = p[:, 4] if p.shape[1] > 4 else p[:, 0]
        self.kd = KDTree(len(self.s))
        for k, (x, y, _) in enumerate(self.xyz):
            self.kd.insert((x, y, 0.0), k)
        self.kd.balance()
        d = np.gradient(self.xyz[:, :2], axis=0)
        self.t = d / np.linalg.norm(d, axis=1, keepdims=True)

    def sl(self, xy: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(s, l, rail z) for each point."""
        s, l, rail, _ = self.near(xy)
        return s, l, rail

    def near(self, xy: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """(s, l, rail z, main track's s) for each point; s is NaN past either end of the line."""
        idx = np.array([self.kd.find((x, y, 0.0))[1] for x, y in xy])
        d = xy - self.xyz[idx, :2]
        t = self.t[idx]
        along = np.sum(d * t, axis=1)
        ends = ((idx == 0) & (along < 0)) | ((idx == len(self.s) - 1) & (along > 0))
        return np.where(ends, np.nan, self.s[idx] + along), d[:, 1] * t[:, 0] - d[:, 0] * t[:, 1], self.xyz[idx, 2], self.s_main[idx]


def open_air(s_main: np.ndarray) -> np.ndarray:
    """True where the main track at s_main runs open to the sky (assets/sf/sections.json): open
    cuts, at grade, portal mouths, aerial, and Balboa Park's open-cut platform."""
    sections = json.loads((ROOT / "assets" / "sf" / "sections.json").read_text())["sections"]
    out = np.zeros(s_main.shape, bool)
    for sec in sections:
        if sec["type"] in OPEN_TYPES or (sec["type"] == "station_platform" and "Open-cut station" in sec.get("notes", "")):
            out |= (s_main >= sec["s0"]) & (s_main <= sec["s1"])
    return out


def hidden(z: np.ndarray, corner: tuple[float, float], cell: tuple[float, float], near: np.ndarray) -> np.ndarray:
    """True for each cell [row, column] that still stands over the near ground though the near ground covers all of it: such a
    cell need not be drawn. Beside a tunnel's mouth the far ground is held over the track and cannot be let down."""
    near = near[np.unique(np.round(near[:, :2], 1), axis=0, return_index=True)[1]]  # tiles share the points along their edges
    u, v = ((near[:, :2] - corner) / cell).T
    c, r = np.floor(u).astype(int), np.floor(v).astype(int)
    on = (c >= 0) & (r >= 0) & (c < z.shape[1] - 1) & (r < z.shape[0] - 1)
    c, r, u, v, top = c[on], r[on], (u - np.floor(u))[on], (v - np.floor(v))[on], near[on, 2]
    far = z[r, c] * (1 - u) * (1 - v) + z[r, c + 1] * u * (1 - v) + z[r + 1, c] * (1 - u) * v + z[r + 1, c + 1] * u * v
    over, count = np.zeros(z.shape, bool), np.zeros(z.shape, int)
    high = far > top
    over[r[high], c[high]] = True
    np.add.at(count, (r, c), 1)
    return over & (count >= int(cell[0] // NEAR_CELL_M) * int(cell[1] // NEAR_CELL_M))


def check_hidden() -> None:
    """A far cell held over a road cut in the near ground is left out, but not where the near ground ends inside it."""
    x, y = (a.ravel() for a in np.meshgrid(np.arange(0, 400, 10.0), np.arange(0, 400, 10.0)))
    near = np.column_stack([x, y, 0.2 * x - np.where(np.abs(x - 225) < 12, 8.0, 0.0)])
    far = np.tile(0.2 * np.arange(0, 1000, 50.0) - 3, (20, 1))
    over = hidden(far, (0.0, 0.0), (50.0, 50.0), near)
    assert over[:7, 4].all() and over.sum() == over[:, 4].sum(), "the cells over the road are hidden"
    assert not hidden(far, (0.0, 0.0), (50.0, 50.0), near[y < 120])[2:].any(), "but not where the near ground ends inside the cell"


def ground(dem: dict, tracks: list[Track], red: Track | None = None) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, dict[int, set]]:
    """(x, y, z, near, unseen) on the DEM's grid. unseen: the cells left out by hidden(), for every point and every second one. z is sunk under the corridor; near is 1 at grid points
    within TRACK_BAND of either track where the track is open to the sky (held CUT_BELOW under the
    rail), 2 where it is covered (held at least COVER_U over it), OWN_GROUND where the corridor's
    own ground covers it (no cell drawn), 0 elsewhere. A cell is drawn only
    when its corners agree (no 1 beside a 2: that is a portal mouth), so the far ground never
    crosses the space the trains run in. The band is wider than the coarsest cell's diagonal, so
    every cell over a track has all its corners in the band."""
    z = np.load(FAR / "shore.npz")["z"].astype(float)  # the DEM, held up by the shore; south row first, so row index grows with y
    rows, cols = z.shape
    xs = np.linspace(dem["x0"], dem["x1"], cols)
    ys = np.linspace(dem["y0"], dem["y1"], rows)
    X, Y = np.meshgrid(xs, ys)
    xy = np.column_stack([X.ravel(), Y.ravel()])
    s, l, _ = (a.reshape(z.shape) for a in tracks[0].sl(xy))
    beside = (s >= CORRIDOR_S[0]) & (s <= CORRIDOR_S[1])
    z = z - SINK_M * np.clip((SINK_L - np.abs(l)) / (SINK_L - CORRIDOR_L), 0, 1) * beside
    near = np.zeros(z.shape, np.int8)
    for track in tracks:
        s, l, rail, s_main = (a.reshape(z.shape) for a in track.near(xy))
        band = np.isfinite(s) & (np.abs(l) < TRACK_BAND)
        is_open = band & open_air(s_main)
        # Over the corridor's covered track its own ground is there: this one, held over the rail, hid it.
        own = band & ~is_open & (s_main >= CORRIDOR_S[0]) & (s_main <= CORRIDOR_S[1])
        near = np.where(own, OWN_GROUND, near)
        covered = band & ~is_open & ~own
        z = np.where(is_open, np.minimum(z, rail - CUT_BELOW), z)
        z = np.where(covered, np.maximum(z, rail + COVER_U), z)
        near = np.where(is_open, 1, np.where(covered & (near == 0), 2, near))
    unseen: dict[int, set] = {1: set(), 2: set()}
    if red is not None:
        z, near = red_line(red, xy, z, near)
        under, corner, cell = near_ground(), (xs[0], ys[0]), (xs[1] - xs[0], ys[1] - ys[0])
        land = near != 2  # over covered track the ground is held above the roof instead
        for step in (2, 1):  # the coarse chunks draw every second point
            grid = z[::step, ::step]
            z[::step, ::step] = np.where(land[::step, ::step], lowered(grid, corner, (cell[0] * step, cell[1] * step), under), grid)
        for step in (2, 1):
            over = hidden(z[::step, ::step], corner, (cell[0] * step, cell[1] * step), under)
            unseen[step] = {(int(r) * step, int(c) * step) for r, c in np.argwhere(over)}
        log(f"left out under the near ground, where it would stand over it: {len(unseen[1])} small cells, {len(unseen[2])} large ones")
    log(f"far ground near the tracks: {int((near == 1).sum())} grid points held under open track, {int((near == 2).sum())} over covered track")
    return X, Y, z, near, unseen


def on_red_line(red: Track, outline: np.ndarray) -> bool:
    """--red-line: a footprint reaching within RED_CLEAR_M of the Red Line's new track (OSM maps
    some structures under its aerial), which would stand in the trains' space."""
    s, l, _, _ = red.near(outline)
    return bool(np.any(np.isfinite(s) & ((s < RED_NEW[0]) | (s > RED_NEW[1])) & (np.abs(l) < RED_CLEAR_M)))


def red_line(red: Track, xy: np.ndarray, z: np.ndarray, near: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """--red-line: sink the ground along the Red Line's new track and keep it off the track, as
    ground() does for San Francisco's, with the open or covered kind from the Red Line's segments."""
    s, l, rail, _ = (a.reshape(z.shape) for a in red.near(xy))
    new = np.isfinite(s) & ((s < RED_NEW[0]) | (s > RED_NEW[1]))
    k = np.clip((RED_SINK_TO - np.abs(l)) / (RED_SINK_TO - RED_SINK_FULL), 0, 1)
    z = z - RED_SINK_M * k * k * (3 - 2 * k) * new
    segments = json.loads((ROOT / "assets" / "sf" / "centerline_red.json").read_text())["segments"]
    starts = np.array([g["s0"] for g in segments])
    kind = np.array([g["kind"] for g in segments])[np.clip(np.searchsorted(starts, np.nan_to_num(s), side="right") - 1, 0, len(segments) - 1)]
    band = new & (np.abs(l) < TRACK_BAND) & (near == 0)  # where San Francisco's band applies, its kind wins
    is_open = band & np.isin(kind, RED_OPEN)
    covered = band & ~is_open
    z = np.where(is_open, np.minimum(z, rail - CUT_BELOW), z)
    z = np.where(covered, np.maximum(z, rail + COVER_U), z)
    near = np.where(is_open, 1, np.where(covered & (near == 0), 2, near))
    return z, near


def chunk_mesh(name: str, X, Y, Z, near, r0: int, r1: int, c0: int, c1: int, step: int, ext: dict, mat, unseen: dict[int, set]) -> bpy.types.Object:
    """One chunk of the grid at every step-th sample, with UVs on the aerial photo and a skirt."""
    rr = list(range(r0, r1, step)) + [r1]
    cc = list(range(c0, c1, step)) + [c1]
    nr, nc = len(rr), len(cc)
    P = np.dstack([X[np.ix_(rr, cc)], Y[np.ix_(rr, cc)], Z[np.ix_(rr, cc)]])
    N = near[np.ix_(rr, cc)]
    verts = P.reshape(-1, 3).tolist()
    faces = []
    shore = np.load(FAR / "shore.npz")
    gone = set(map(tuple, shore[f"drop_{step}"].tolist())) | unseen[step]
    vid = lambda i, j: i * nc + j  # noqa: E731
    for i in range(nr - 1):
        for j in range(nc - 1):
            corners = {N[i, j], N[i, j + 1], N[i + 1, j + 1], N[i + 1, j]}
            if (rr[i], cc[j]) not in gone and not {1, 2} <= corners and OWN_GROUND not in corners:  # open beside covered: a portal mouth, left to the corridor's model
                faces.append((vid(i, j), vid(i, j + 1), vid(i + 1, j + 1), vid(i + 1, j)))
    border = [(0, j) for j in range(nc)] + [(i, nc - 1) for i in range(1, nr)] + [(nr - 1, j) for j in range(nc - 2, -1, -1)] + [(i, 0) for i in range(nr - 2, 0, -1)]
    first = len(verts)
    # It leans in under its own chunk: hung straight down, the skirts of two chunks lay in one plane.
    centre = P[[0, -1], [0, -1], :2].mean(0)
    verts += [[*(centre + (P[i, j, :2] - centre) * SKIRT_LEAN), P[i, j, 2] - SKIRT_M] for i, j in border]
    # The skirt's top edge is a copy of the ground's border, not the same vertices: shared, smooth shading bent the
    # border's normals toward the vertical skirt and drew a dark band along every chunk's edge.
    top = len(verts)
    verts += [P[i, j].tolist() for i, j in border]
    for k in range(len(border)):
        a, b = border[k], border[(k + 1) % len(border)]
        if not (N[a] or N[b]):  # no skirt hangs into a track's space
            faces.append((top + k, first + k, first + (k + 1) % len(border), top + (k + 1) % len(border)))
    cut_v, cut_t = shore[f"verts_{step}"].astype(float), shore[f"tris_{step}"]  # the land of the cells across the shore
    middle = cut_v[cut_t].mean(1)
    here = (middle[:, 0] > X[0, c0]) & (middle[:, 0] < X[0, c1]) & (middle[:, 1] > Y[r0, 0]) & (middle[:, 1] < Y[r1, 0])
    if here.any():
        used, tris = np.unique(cut_t[here], return_inverse=True)
        faces += [tuple(len(verts) + k for k in t) for t in tris.reshape(-1, 3).tolist()]
        verts += cut_v[used].tolist()
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(mat)
    co = np.array(verts)
    uv = np.column_stack([(co[:, 0] - ext["x0"]) / (ext["x1"] - ext["x0"]), (co[:, 1] - ext["y0"]) / (ext["y1"] - ext["y0"])])
    layer = mesh.uv_layers.new(name="UVMap")
    loops = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", loops)
    layer.data.foreach_set("uv", uv[loops].astype(np.float32).ravel())
    mesh.validate()
    mesh.shade_smooth()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def blocks(buildings: list[dict], track: Track, roofs: list[tuple], wall_mats: list, red: Track | None = None) -> bpy.types.Object | None:
    """Every footprint in reach as a box on its oriented bounding rectangle (or on its own outline
    when that fills less than BOXY of the rectangle): walls in one of the
    film's wall colours, the flat roof coloured from the aerial photo (the lidar finds flat roofs on
    all but 19 of the corridor's 528 footprints), from the first of roofs [(material, extent)]
    whose extent holds it. Ten triangles a box."""
    near_xy = track.xyz[(track.s >= CORRIDOR_S[0] - 60) & (track.s <= CORRIDOR_S[1] + 60), :2]  # the corridor models its own
    theirs = drawn_by_open_air()
    verts, faces, mats, uvs = [], [], [], []
    for b in buildings:
        xy = np.array(b["outline"])
        c = xy.mean(0)
        d = float(np.hypot(*(near_xy - c).T).min())
        if not BUILDINGS_FROM < d < BUILDINGS_TO:
            continue
        if b["osm_way"] in theirs:
            continue
        if red is not None and on_red_line(red, xy):
            continue
        axes = np.linalg.svd(xy - c, full_matrices=False)[2]
        local = (xy - c) @ axes.T
        lo, hi = local.min(0), local.max(0)
        area = 0.5 * np.sum(xy[:, 0] * np.roll(xy[:, 1], -1) - np.roll(xy[:, 0], -1) * xy[:, 1])
        if abs(area) >= BOXY * np.prod(hi - lo):
            rect = np.array([[lo[0], lo[1]], [hi[0], lo[1]], [hi[0], hi[1]], [lo[0], hi[1]]]) @ axes + c
            if (rect[1, 0] - rect[0, 0]) * (rect[2, 1] - rect[0, 1]) - (rect[1, 1] - rect[0, 1]) * (rect[2, 0] - rect[0, 0]) < 0:
                rect = rect[::-1]  # counter-clockwise, so walls face out
        else:  # an L, a ring or a long thin stand: its own outline, as its box would cover a block
            rect = xy if area > 0 else xy[::-1]
        n = len(rect)
        z0, z1 = b["base"] - 1.0, b["base"] + b["height"]
        first = len(verts)
        verts += [[*p, z0] for p in rect] + [[*p, z1] for p in rect]
        for k in range(n):
            k2 = (k + 1) % n
            faces.append((first + k, first + k2, first + n + k2, first + n + k))
            mats.append(int(b["osm_way"]) // 3 % len(wall_mats))  # as the corridor's facades pick theirs
            uvs += [(0, 0)] * 4
        faces.append(tuple(first + n + k for k in range(n)))
        k, ext = next((k, e) for k, (_, e) in enumerate(roofs) if e["x0"] < c[0] < e["x1"] and e["y0"] < c[1] < e["y1"] or k == len(roofs) - 1)
        mats.append(len(wall_mats) + k)
        uvs += [((p[0] - ext["x0"]) / (ext["x1"] - ext["x0"]), (p[1] - ext["y0"]) / (ext["y1"] - ext["y0"])) for p in rect]
    if not faces:
        return None
    mesh = bpy.data.meshes.new("far_buildings")
    mesh.from_pydata(verts, [], faces)
    for mat in [*wall_mats, *(m for m, _ in roofs)]:
        mesh.materials.append(mat)
    mesh.polygons.foreach_set("material_index", np.array(mats, np.int32))
    layer = mesh.uv_layers.new(name="UVMap")
    layer.data.foreach_set("uv", np.array(uvs, np.float32).ravel())
    mesh.validate()
    obj = bpy.data.objects.new("far_buildings", mesh)
    bpy.context.scene.collection.objects.link(obj)
    log(f"{sum(1 for m in mats if m >= len(wall_mats)):,} buildings as blocks")
    return obj


def clear_of_tracks(objects: list, tracks: list[Track]) -> list[tuple]:
    """blender/track_casts.py along the whole of both tracks against every triangle given."""
    import track_casts  # noqa: PLC0415
    found = track_casts.hits(track_casts.bvh_trees(objects), [(n, t.xyz, t.s) for n, t in zip(("main", "other", "red"), tracks)])
    log(f"check: segments along {sum(len(t.s) for t in tracks)} track points, {len(found)} hits")
    for line in track_casts.runs(found):
        log(f"  hit: {line}")
    return found


def check_file() -> None:
    """Run clear_of_tracks on the exported files as they are, the far view and the corridor's
    ground, walls and buildings (assets/sf/above_ground.glb, its chunks, not its trees):
    ... -- --check"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for path in (GLB, GLB.parent / "above_ground.glb"):
        bpy.ops.import_scene.gltf(filepath=str(path))
    objects = [o for o in bpy.context.scene.objects if o.type == "MESH" and (o.name.startswith("far_") or o.name.startswith("above_s"))]
    log(f"casting against {sum(o.name.startswith('far_') for o in objects)} far and {sum(o.name.startswith('above_s') for o in objects)} corridor meshes")
    clear_of_tracks(objects, [Track(), Track("centerline_other.json")])


def in_view(ext: dict, red: Track | None) -> tuple[float, float]:
    """The player's s range from which the square can be seen: from the first Red Line point inside
    it south of Balboa Park (s 0) to the open stretch's end. Without --red-line, the open stretch."""
    if red is None:
        return CORRIDOR_S
    inside = (red.xyz[:, 0] > ext["x0"]) & (red.xyz[:, 0] < ext["x1"]) & (red.xyz[:, 1] > ext["y0"]) & (red.xyz[:, 1] < ext["y1"])
    return round(float(min(red.s[inside & (red.s < 0)], default=0.0)), 1), CORRIDOR_S[1]


def export(objects: list, s_range: tuple[float, float]) -> dict:
    wanted = dict(filepath=str(GLB), export_format="GLB", use_selection=False, export_yup=True, export_texcoords=True,
                  export_normals=True, export_materials="EXPORT", export_image_format="AUTO", export_jpeg_quality=85,
                  export_extras=True, export_apply=False, export_cameras=False, export_lights=False, export_animations=False)
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})
    raw = GLB.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    tris = sum(gltf["accessors"][p["indices"]]["count"] // 3 for m in gltf["meshes"] for p in m["primitives"])
    info = {"mb": round(len(raw) / 1e6, 2), "triangles": tris, "meshes": len(gltf["meshes"])}
    assert info["mb"] < 22 and tris < 440_000, f"over the far view's browser budget: {info}"
    MODELS_D.write_text(json.dumps({"url": "sf/far_terrain.glb", "kind": "terrain", "name": "Far view, 12 km around the open stretch",
                                    "s0": s_range[0], "s1": s_range[1]}, indent=1) + "\n")
    log(f"wrote {GLB}: {info}")
    return info


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    dem = dict(np.load(FAR / "dem.npz"))
    ext = {k: float(dem[k]) for k in ("x0", "x1", "y0", "y1")}
    far = json.loads((FAR / "far.json").read_text())
    track = Track()
    tracks = [track, Track("centerline_other.json")]
    red = Track("centerline_red.json") if "--red-line" in sys.argv else None
    check_hidden()
    X, Y, Z, near, unseen = ground(dem, tracks, red)
    rows, cols = Z.shape
    redges = np.linspace(0, rows - 1, GRID + 1).astype(int)
    cedges = np.linspace(0, cols - 1, GRID + 1).astype(int)
    redges, cedges = redges - redges % 2, cedges - cedges % 2  # chunk edges on even samples, shared by both detail levels
    redges[-1], cedges[-1] = rows - 1, cols - 1
    m = GRID // 2
    middle = (X[0, cedges[m]], X[0, cedges[m + 1]], Y[redges[m], 0], Y[redges[m + 1], 0])
    near_photo = photo("far_ground_middle", ext, (min(middle[:2]), max(middle[:2]), min(middle[2:]), max(middle[2:])), 1)
    far_photo = photo("far_ground", ext, (ext["x0"], ext["x1"], ext["y0"], ext["y1"]), OUTER_PHOTO_SCALE)
    objects = []
    for i in range(GRID):
        for j in range(GRID):
            mat, uv_ext = near_photo if (i, j) == (m, m) else far_photo
            objects.append(chunk_mesh(f"far_r{i}_c{j}", X, Y, Z, near, redges[i], redges[i + 1], cedges[j], cedges[j + 1], 1 if (i, j) == (m, m) else 2, uv_ext, mat, unseen))
    wall_mats = [material(f"far_walls_{name}", None, colour=rgb) for name, rgb in WALL_COLOURS.items()]
    b = blocks(far["buildings"], track, [near_photo, far_photo], wall_mats, red)
    if b is not None:
        objects.append(b)
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objects)
    log(f"{len(objects)} objects, {tris:,} triangles")
    hits = clear_of_tracks(objects, tracks + ([red] if red is not None else []))
    assert not hits, f"the far view crosses the trains' space at {len(hits)} track points"
    export(objects, in_view(ext, red))
    log("done")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    check_file() if "--check" in sys.argv else main()
