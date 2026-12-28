"""Build the open-air end of the West Oakland route and export glTF: the ramp out of the Oakland
portal, the aerial structure and the ground and buildings around them. West Oakland station itself
(platforms, canopies, signs) is blender/build_station_west_oakland.py's.

Run headless (modelling only, no bake or render, so no heavy slot is needed):
  python3 blender/procedural_textures.py west_oakland  (the concrete and tactile textures, blender/proc_west_oakland.py)
  uv run --with numpy pipeline/west_oakland_surroundings.py   (3DEP ground and OSM buildings)
  nice -n 10 /Applications/Blender.app/Contents/MacOS/Blender --background --python blender/build_west_oakland.py

Reads  assets/sf/centerline_west_oakland.json, centerline_yellow_toward_balboa_park.json (where the other track runs),
       data/stations/west_oakland/surroundings.json,
       data/stations/west_oakland/tex_proc/ (procedural concrete and tactile tiles). The
       Commons photos looked at are listed in data/stations/west_oakland/sources.csv.
Writes assets/sf/west_oakland.glb (chunks west_oakland_s17750_s18000, ... with s0 and s1 extras)
       and assets/sf/models.d/west_oakland.json (kind above_ground: lit by the sim's sky and sun).

The ground and buildings come from pipeline/red_line_ground.py (part west_oakland: the aerial photo
on lidar ground, OSM buildings, the Port of Oakland's cranes) once its far_west_oakland.npz
is there; the plain grey ground and blocks here are only drawn without it.

Everything is swept or placed along the real centerline, so it follows the curves and grades.
Cross-sections are (l, u): metres left of our track's centre and above our top of rail.
Sources:
  [OSM]    OpenStreetMap: the other track 4.1 to 4.5 m left of ours (relation 2827683), platforms,
           the portal (where the tunnel way ends) and the aerial (bridge) ways. ODbL.
  [3DEP]   USGS 3DEP bare-earth elevation (public domain), sampled every 20 m.
  [PHOTO]  the Commons photos in sources.csv: columns, deck.
  [CABCAM] BART's 2025 Cab Cam ride "Red Line from Millbrae to Richmond" (video yYVpPqd66FA).
  [FILM]   the film from 37:14 to 39:09: low curbs and fences on the ramp.
  [SRC]    BART's train envelope: 1.66 m from the track centre to the platform edge (as Montgomery St).
  [EA]     BART Seismic Retrofit EA (2005): the aerial transition structure 22 ft above ground.
  ASSUMED  no source; chosen to look right in the photos and the film.
"""
import json
import math
import struct
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import track_open_air as open_air  # noqa: E402
import tunnel_common as tc  # noqa: E402
from tunnel_common import Track  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CENTERLINE = ROOT / "assets" / "sf" / "centerline_west_oakland.json"
DATA = ROOT / "data" / "stations" / "west_oakland"
PROC = DATA / "tex_proc"  # blender/proc_west_oakland.py
# -- --out DIR writes the file and its models.d entry there, to be looked at before it is installed
OUT = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else ROOT / "assets" / "sf"
GLB = OUT / "west_oakland.glb"
MODELS_D = OUT / "models.d" / "west_oakland.json"
CHUNK_M = 250.0
PHOTO_GROUND = Path(__file__).resolve().parent.parent / "data" / "red_line" / "ground" / "far_west_oakland.npz"
STEP_M = 4.0  # sweeps follow the track with a section every 4 m
WALK_STEP_M = 10.0  # the walkway is cut to the gap between the tracks this often

OTHER = 4.3                     # [OSM] the other track's centre, left of ours; at the portal it is wider, as OTHER_LINE runs
OTHER_LINE = ROOT / "assets" / "sf" / "centerline_yellow_toward_balboa_park.json"  # pipeline/build_reverse_lines.py
GAUGE, RAIL_W, RAIL_H = 1.676, 0.07, 0.17
RAIL_HEAD_H = 0.035             # ASSUMED: the part of the rail the wheels keep bright
FASTENER_M, FASTENER_L, FASTENER_W, FASTENER_T = 0.762, 0.18, 0.36, 0.04  # build_track.py FASTENER_*
PLINTH_W, SLAB_HALF_W, THIRD_POST_M = 0.70, 1.66, 3.048  # build_track.py PLINTH_W, OPEN_SLAB_HALF_W, INSULATOR_PITCH
DECK_TOP, DECK_UNDER = -0.42, -2.3   # slab top as track.glb; [PHOTO] girder about 1.9 m deep
DECK_DROP = 0.03                 # the deck between the slabs, just under them so it never fights track.glb's slab
DECK_R, DECK_L = -2.35, OTHER + 2.35  # [PHOTO] deck edges where it joins the platforms
# [CABCAM] (data/reference/frames/red/north, s 18500, 19500, 20000) past the platforms no wall stands at the
# deck's edge: each track has its own girder with a low kerb, as on the Red Line's other aerials
# (build_red_aerial.py GIRDER), and at the crossover (s 19000) one flat deck joins them. The walls drawn
# here before were the platforms' own back walls in the photos.
CROSSOVER = (18880.0, 19120.0)
STATION_COLUMNS = (19593.0, 19743.0)  # the station's model has its own pairs of columns here (west_oakland_street.py)
SPAN_M = 25.0                    # ASSUMED column spacing of the aerial structure ([PHOTO] single columns)
# [LIDAR] 2021, 0.5 m cells (data/open_air/west_oakland/lidar_s18500.npz): over the I-880 ramps and the street beside them a
# wide concrete beam runs along each side of the aerial, its flat top level with the rail. The film and the Cab Cam show both
# at s 18750 to 18850. (from s, to s, near side, far side, k): metres left of our track, k as in Builder. The ends are skewed.
SIDE_BEAMS = ((18744.0, 18850.0, -2.45, -5.5, 0), (18738.0, 18845.0, OTHER + 2.3, OTHER + 5.1, 1))
BEAM_TINT = (1.0, 0.96, 0.86)  # [FILM] the same frames: warmer than the girders beside them
# The underside is level with the girders' (build_red_aerial.py SOFFIT), ASSUMED. The caps under it end at that height too, so
# the beams rest 5 cm deep in them (the beams follow the grade, the caps are level), and the caps stand a little proud of the beams' sides.
SIDE_BEAM_TOP, SIDE_BEAM_UNDER = 0.0, -2.15
CAP_PROUD_M = 0.05
# Columns that hold them, in place of the even spacing, clear of the lanes underneath ([OSM] the roads cross at s 18757, 18791
# and 18830). ASSUMED: no picture from the road was found.
SIDE_BEAM_COLUMNS = (18742.0, 18775.0, 18810.0, 18846.0)
COLUMN_W = 1.6                   # [PHOTO] square columns, about this wide
RAMP_CURB = 0.3                  # [FILM] low curbs either side of the ramp's slab
EDGE = 1.66                      # [SRC] the clearance check's half width
BUILDING_COLOURS = [(0.62, 0.58, 0.52), (0.55, 0.55, 0.53), (0.70, 0.66, 0.58), (0.46, 0.42, 0.38), (0.66, 0.62, 0.60)]  # ASSUMED


def log(*a: object) -> None:
    print("[west_oakland]", *a, flush=True)


# ------------------------------------------------------------ materials

def material(name: str, colour: tuple, rough: float = 0.85, image: str | None = None, alpha: float = 1.0) -> bpy.types.Material:
    mat = bpy.data.materials.new(name if name.endswith(("_open", "_shade")) else f"wo_{name}")
    if mat.node_tree is None or not mat.node_tree.nodes:
        mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*colour, 1)
    bsdf.inputs["Roughness"].default_value = rough
    if image:
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(PROC / image), check_existing=True)
        mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    if alpha < 1:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.surface_render_method = "BLENDED"
        mat.use_backface_culling = False
    return mat


def tinted(mat: bpy.types.Material, colour: tuple) -> bpy.types.Material:
    """The material with its picture multiplied by a colour, which glTF keeps as a factor: a second shade from one picture."""
    links = mat.node_tree.links
    into = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"]
    mix = mat.node_tree.nodes.new("ShaderNodeMix")
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    mix.inputs[0].default_value = 1.0
    links.new(into.links[0].from_socket, mix.inputs[6])
    mix.inputs[7].default_value = (*colour, 1.0)
    links.new(mix.outputs[2], into)
    return mat


def materials() -> dict[str, bpy.types.Material]:
    white = (1, 1, 1)
    # Concrete and tactile from proc_west_oakland.py; the photo crops smeared into wood grain
    return {"board": material("board_formed_concrete", white, image="girder.jpg"),
            "beam": tinted(material("board_formed_concrete_beam", white, image="girder.jpg"), BEAM_TINT),
            # The other track is built of build_track.py's own open-air materials, under their names there
            # (OPEN_AIR_LOOK), so the sim gives both tracks the same colour gains and stains (
            # 131 and 509). [CABCAM] West Oakland 236.9 s: a rust-stained deck.
            "slab": material("concrete_open", (0.176, 0.108, 0.070), 0.95),
            "shade": material("concrete_shade", (0.012, 0.013, 0.016), 1.0),
            "cover": material("fiberglass_open", (0.57, 0.54, 0.44), 0.65),
            "fastener": material("fastener_open", (0.09, 0.065, 0.05), 0.8),
            "head": material("steel_running_open", (0.36, 0.27, 0.21), 0.55),
            "column": material("column_concrete", white, image="pier.jpg"),
            "rail": material("steel_rust_open", (0.12, 0.088, 0.062), 0.85),  # build_track.py's steel_rust_open
            "ground": material("ground", (0.42, 0.40, 0.37), 0.95), "roof": material("roof", (0.22, 0.22, 0.23), 0.9),
            **{f"wall{i}": material(f"building_{i}", c, 0.9) for i, c in enumerate(BUILDING_COLOURS)}}


# ------------------------------------------------------------ geometry along the track

class Builder:
    """Collects faces per material for one chunk and turns them into one mesh object."""

    def __init__(self, track: Track, mats: dict) -> None:
        self.track, self.mats = track, mats
        self.parts: dict[str, list] = {}
        # How much farther left than OTHER the other track lies at s. An outline point (l, u, k) moves left by k times it,
        # and so does a block's side l[i] by k[i]: 1 for what stands on the other track, 0 (the default) for ours.
        self.beside = lambda s: 0.0

    def add(self, mat: str, verts: np.ndarray, faces: list[tuple], uvs: np.ndarray) -> None:
        self.parts.setdefault(mat, []).append((np.asarray(verts, float), faces, np.asarray(uvs, float)))

    def sweep(self, mat: str, a: float, b: float, outline: list[tuple], tile: tuple = (2.0, 2.0)) -> None:
        """outline (l, u) or (l, u, k) swept from s a to b; faces on the side the outline's left-to-right turns to."""
        if b - a < 0.2:
            return
        s = np.unique(np.r_[np.arange(a, b, STEP_M), b])
        out = np.array([(*p[:2], p[2] if len(p) > 2 else 0.0) for p in outline], float)
        rings, uvs = [], []
        cum = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(out[:, :2], axis=0), axis=1))]
        for x in s:
            _, left, up = self.track.frame(x)
            left = np.array([left[0], left[1], 0.0])
            lat = out[:, :1] + out[:, 2:] * self.beside(x)
            rings.append(self.track.pos(x) + lat * left + out[:, 1:2] * np.array([0, 0, 1.0]))
            uvs.append(np.column_stack([np.full(len(out), x / tile[0]), cum / tile[1]]))
        k = len(out)
        faces = [(i * k + j, i * k + j + 1, (i + 1) * k + j + 1, (i + 1) * k + j) for i in range(len(s) - 1) for j in range(k - 1)]
        self.add(mat, np.vstack(rings), faces, np.vstack(uvs))

    def block(self, mat: str, s: float, l: tuple, u: tuple, along: float, tile: float = 1.0, ground: float | None = None,
              moves: tuple = (0.0, 0.0)) -> None:
        """A box centred at s, from l[0] to l[1] and u[0] to u[1] (u[0] = None: down to the ground); moves: the k of each side, as in __init__."""
        _, left, _ = self.track.frame(s)
        left = np.array([left[0], left[1], 0.0]) / np.linalg.norm(left[:2])
        fwd = np.array([left[1], -left[0], 0.0])
        base = self.track.pos(s)
        l = tuple(dl + kl * self.beside(s) for dl, kl in zip(l, moves))
        corners = []
        for da in (-along / 2, along / 2):
            for dl in l:
                for k, du in enumerate(u):
                    p = base + da * fwd + dl * left + np.array([0, 0, du])
                    if k == 0 and ground is not None:
                        p[2] = ground
                    corners.append(p)
        quads = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (1, 3, 7, 5), (0, 4, 6, 2)]
        verts, faces, uvs = [], [], []
        for q in quads:
            n0 = len(verts)
            pts = [corners[i] for i in q]
            verts += pts
            e1, e2 = pts[1] - pts[0], pts[3] - pts[0]
            uvs += [(0, 0), (np.linalg.norm(e1) / tile, 0), (np.linalg.norm(e1) / tile, np.linalg.norm(e2) / tile), (0, np.linalg.norm(e2) / tile)]
            faces.append((n0, n0 + 1, n0 + 2, n0 + 3))
        self.add(mat, np.array(verts), faces, np.array(uvs))

    def finish(self, name: str) -> bpy.types.Object | None:
        if not self.parts:
            return None
        bm = bmesh.new()
        uv = bm.loops.layers.uv.new("UVMap")
        from aerial_edge_posts import into_kit
        parts = into_kit(self.parts)
        names = list(parts)
        for mi, mat in enumerate(names):
            for verts, faces, uvs in parts[mat]:
                vs = [bm.verts.new(v) for v in verts]
                for f in faces:
                    try:
                        face = bm.faces.new([vs[i] for i in f])
                    except ValueError:  # a degenerate quad on a sharp bend
                        continue
                    face.material_index = mi
                    for loop, i in zip(face.loops, f):
                        loop[uv].uv = uvs[i]
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        for mat in names:
            mesh.materials.append(self.mats[mat])
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        return obj


# ------------------------------------------------------------ the pieces

class Ground:
    """Bare-earth height from the 3DEP grid in surroundings.json (bilinear)."""

    def __init__(self, grid: dict) -> None:
        self.g = grid
        z = np.array([np.nan if v is None else v for v in grid["z"]], float).reshape(grid["ny"], grid["nx"])
        self.z = np.where(np.isnan(z), np.nanmedian(z), z)

    def at(self, x: float, y: float) -> float:
        fx, fy = (x - self.g["x0"]) / self.g["step"], (y - self.g["y0"]) / self.g["step"]
        i, j = int(np.clip(fy, 0, self.g["ny"] - 2)), int(np.clip(fx, 0, self.g["nx"] - 2))
        ty, tx = np.clip(fy - i, 0, 1), np.clip(fx - j, 0, 1)
        z = self.z
        return float((z[i, j] * (1 - tx) + z[i, j + 1] * tx) * (1 - ty) + (z[i + 1, j] * (1 - tx) + z[i + 1, j + 1] * tx) * ty)


def rails(b: Builder, a: float, c: float, station: dict) -> None:
    """The other track: its slab with the rails' shadow on it, two rails and its third rail (our track is in
    track_west_oakland.glb, from build_track.py, whose sections these are)."""
    step = open_air.SHADE_STEP_M
    cuts = sorted({a, c, *np.arange(math.ceil(a / step) * step, c, step)})
    for x, y in zip(cuts, cuts[1:]):
        forward = b.track.pos(y) - b.track.pos(x)
        sections = open_air.slab_sections(open_air.shade_per_height(forward[:2]), GAUGE / 2 + RAIL_W / 2, RAIL_W, PLINTH_W, -RAIL_H - 0.04, DECK_TOP, SLAB_HALF_W)
        for name, mat in (("concrete", "slab"), ("concrete_shade", "shade")):
            for line in sections.get(name, []):
                b.sweep(mat, x, y, [(OTHER + l, u, 1) for l, u in line], (1.2, 2.0))
    for x in (OTHER + GAUGE / 2 + 0.035, OTHER - GAUGE / 2 - 0.035):
        l, r, neck = x + RAIL_W / 2, x - RAIL_W / 2, -RAIL_HEAD_H
        b.sweep("rail", a, c, [(l, -RAIL_H, 1), (l, neck, 1)], (2.0, 0.5))
        b.sweep("head", a, c, [(l, neck, 1), (l, 0, 1), (r, 0, 1), (r, neck, 1)], (2.0, 0.5))
        b.sweep("rail", a, c, [(r, neck, 1), (r, -RAIL_H, 1)], (2.0, 0.5))
        for s in np.arange(math.ceil(a / FASTENER_M) * FASTENER_M, c, FASTENER_M):
            b.block("fastener", s, (x - FASTENER_W / 2, x + FASTENER_W / 2), (-RAIL_H - FASTENER_T, -RAIL_H), FASTENER_L, moves=(1, 1))
    lo, hi = station["s_platform_start"] - open_air.PLATFORM_PAD_M, station["s_platform_end"] + open_air.PLATFORM_PAD_M
    for x, y, side in ((a, min(c, lo), 1), (max(a, lo), min(c, hi), -1), (max(a, hi), c, 1)):  # outer side but at the platforms
        if y - x > 1.0:
            third_rail(b, x, y, side)


def third_rail(b: Builder, a: float, c: float, side: int) -> None:
    """Contact rail, cover board and the posts under it, to build_track.py's section."""
    l = OTHER + side * (GAUGE / 2 + 0.66)
    b.sweep("rail", a, c, [(l + 0.045, 0.04, 1), (l + 0.045, 0.15, 1), (l - 0.045, 0.15, 1), (l - 0.045, 0.04, 1)], (2.0, 0.5))
    top = [(l + side * 0.19, 0.06, 1), (l + side * 0.19, 0.24, 1), (l - side * 0.11, 0.24, 1)]
    under = [(x, u - 0.01, k) for x, u, k in top]
    b.sweep("cover", a, c, top[::side], (2.0, 0.5))
    b.sweep("cover", a, c, under[::-side], (2.0, 0.5))
    for s in np.arange(math.ceil(a / THIRD_POST_M) * THIRD_POST_M, c, THIRD_POST_M):
        b.block("cover", s, (l - 0.06, l + 0.06), (DECK_TOP, 0.04), 0.12, moves=(1, 1))


def ramp(b: Builder, a: float, c: float) -> None:
    """[FILM][PHOTO] The open ramp from the portal: slab between low curbs. The walls and fences beside it are build_port.py's."""
    b.sweep("slab", a, c, [(1.9, DECK_TOP), (-1.9, DECK_TOP)], (1.2, 2.0))  # between our slab and the other track
    for l, side, k in ((DECK_L, 1, 1), (DECK_R, -1, 0)):  # the left curb goes with the other track
        b.sweep("board", a, c, [(l, DECK_TOP, k), (l, RAMP_CURB, k), (l + side * 0.25, RAMP_CURB, k), (l + side * 0.25, DECK_TOP - 0.6, k)][::side], (3.0, 1.0))


def aerial(b: Builder, a: float, c: float, ground: Ground, track: Track, station: dict) -> None:
    """The aerial structure: deck, girder, parapets and columns on the 3DEP ground."""
    from aerial_edge_posts import POSTS_FROM, edge_posts
    from build_red_aerial import GIRDER, KERB_T, SLAB_IN, SOFFIT, WALK_OFF, walk_deck  # here, not at the top: that file uses this one's Builder
    # One flat deck joins the girders at the platforms and the crossover.
    joined = [(station["s_platform_start"] - 2, station["s_platform_end"] + 2), CROSSOVER]
    cuts = sorted({a, c, *[min(max(x, a), c) for run in joined for x in run]})
    for x, y in zip(cuts, cuts[1:]):
        one = any(lo <= (x + y) / 2 <= hi for lo, hi in joined)
        if one:
            # Our slab is track_west_oakland.glb's at the same height (the two fought)
            b.sweep("slab", x, y, [(DECK_L, DECK_TOP - DECK_DROP, 1), (DECK_R, DECK_TOP - DECK_DROP)], (1.2, 2.0))
            b.sweep("board", x, y, [(DECK_R, DECK_TOP), (DECK_R + 0.6, DECK_UNDER), (DECK_L - 0.6, DECK_UNDER, 1), (DECK_L, DECK_TOP, 1)], (3.0, 1.0))
        for l, k in () if one else ((0.0, 0), (OTHER, 1)):
            b.sweep("board", x, y, [(l + p, u, k) for p, u in GIRDER], (3.0, 1.0))
        if not one:
            steps = np.unique(np.r_[np.arange(x, y, WALK_STEP_M), y])
            for p, q in zip(steps, steps[1:]):
                off = OTHER + min(b.beside(p), b.beside(q))
                if WALK_OFF[0] < off < WALK_OFF[1]:
                    walk_deck(b, p, q, off)
        # No posts beside the platforms (joined[0]); at the crossover they stand at the wide deck's edge.
        if not joined[0][0] <= (x + y) / 2 <= joined[0][1]:
            edge = (DECK_R, DECK_L) if one else (-(SLAB_IN + KERB_T), OTHER + SLAB_IN + KERB_T)
            edge_posts(b, max(x, POSTS_FROM), y, edge[0])
            edge_posts(b, max(x, POSTS_FROM), y, edge[1], 1.0)
    side_beams(b, a, c)
    beams_from, beams_to = SIDE_BEAM_COLUMNS[0], SIDE_BEAM_COLUMNS[-1]
    even = [s for s in np.arange(math.ceil(a / SPAN_M) * SPAN_M, c, SPAN_M) if not beams_from <= s <= beams_to]
    for s in sorted([*even, *(s for s in SIDE_BEAM_COLUMNS if a <= s < c)]):
        if STATION_COLUMNS[0] <= s <= STATION_COLUMNS[1]:
            continue
        p = track.pos(s)
        g = ground.at(p[0], p[1]) - p[2]
        if g < DECK_UNDER - 0.5:  # only where the deck stands clear of the ground
            b.block("column", s, (OTHER / 2 - COLUMN_W / 2, OTHER / 2 + COLUMN_W / 2), (g, DECK_UNDER - 0.5), COLUMN_W, 3.0, moves=(0.5, 0.5))  # ends inside the cap, clear of the wide deck's underside
            cap = (SIDE_BEAMS[0][3] - CAP_PROUD_M, SIDE_BEAMS[1][3] + CAP_PROUD_M) if s in SIDE_BEAM_COLUMNS else (DECK_R + 0.6, DECK_L - 0.6)
            b.block("board", s, cap, (DECK_UNDER - 1.0, SOFFIT), 1.8, 3.0, moves=(0, 1))  # pier cap, up to the girders


def side_beams(b: Builder, a: float, c: float) -> None:
    """The parts from a to c of the beams along the aerial over the I-880 ramps: top, both sides, underside and ends."""
    for start, end, near, far, k in SIDE_BEAMS:
        x, y = max(a, start), min(c, end)
        if y <= x:
            continue
        right, left = sorted((near, far))
        ring = [(right, SIDE_BEAM_UNDER, k), (left, SIDE_BEAM_UNDER, k), (left, SIDE_BEAM_TOP, k), (right, SIDE_BEAM_TOP, k), (right, SIDE_BEAM_UNDER, k)]
        b.sweep("beam", x, y, ring, (3.0, 1.0))
        for s, order in ((start, (3, 2, 1, 0)), (end, (0, 1, 2, 3))):
            if a <= s < c or (s == end and s == y):
                _, across, _ = b.track.frame(s)
                across = np.array([across[0], across[1], 0.0])
                corners = [b.track.pos(s) + (l + m * b.beside(s)) * across + np.array([0, 0, u]) for l, u, m in ring[:4]]
                b.add("beam", np.array(corners), [order], np.array([(l / 3.0, u) for l, u, _ in ring[:4]]))


def terrain_and_buildings(b: Builder, ground: Ground, track: Track, a: float, c: float, surr: dict) -> None:
    """Ground cells and OSM buildings whose nearest track point falls in [a, c)."""
    g = surr["ground"]
    xs = g["x0"] + g["step"] * np.arange(g["nx"])
    ys = g["y0"] + g["step"] * np.arange(g["ny"])
    pts = track.xyz[::5]
    s_pts = track.s[::5]
    nearest = lambda x, y: (float(s_pts[np.argmin((pts[:, 0] - x) ** 2 + (pts[:, 1] - y) ** 2)]),  # noqa: E731
                            float(np.min(np.hypot(pts[:, 0] - x, pts[:, 1] - y))))
    verts, faces, uvs = [], [], []
    for i in range(g["ny"] - 1):
        for j in range(g["nx"] - 1):
            if g["z"][i * g["nx"] + j] is None:
                continue
            s_here, d = nearest(xs[j] + g["step"] / 2, ys[i] + g["step"] / 2)
            if not a <= s_here < c or d > surr["reach_m"] or d < 6.0:
                continue
            n0 = len(verts)
            for di, dj in ((0, 0), (0, 1), (1, 1), (1, 0)):
                verts.append((xs[j + dj], ys[i + di], ground.z[i + di, j + dj] - 0.05))
                uvs.append(((j + dj) * g["step"] / 8, (i + di) * g["step"] / 8))
            faces.append((n0, n0 + 1, n0 + 2, n0 + 3))
    if faces:
        b.add("ground", np.array(verts), faces, np.array(uvs))
    for k, bld in enumerate(surr["buildings"]):
        fp = np.array(bld["footprint"])
        s_here, d = nearest(*fp.mean(0))
        if not a <= s_here < c or d < 6.0:  # never over the track
            continue
        z0 = min(ground.at(x, y) for x, y in fp) - 0.2
        z1 = z0 + 0.2 + bld["height_m"]
        n = len(fp)
        walls_v = [(x, y, z) for x, y in fp for z in (z0, z1)]
        walls_f = [(2 * m, 2 * ((m + 1) % n), 2 * ((m + 1) % n) + 1, 2 * m + 1) for m in range(n)]
        perim = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(np.vstack([fp, fp[:1]]), axis=0), axis=1))]
        walls_uv = [(perim[m] / 4, zz / 4) for m in range(n) for zz in (0.0, z1 - z0)]
        b.add(f"wall{bld['osm_id'] % len(BUILDING_COLOURS)}", np.array(walls_v), walls_f, np.array(walls_uv))
        b.add("roof", np.array([(x, y, z1) for x, y in fp]), [tuple(range(n))], fp / 4)


# ------------------------------------------------------------ build, check, export

def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    track = Track.load(CENTERLINE)
    tc.set_other_track(track, OTHER_LINE)
    data = track.data
    station = next(st for st in data["stations"] if st["name"] == "West Oakland")
    s_portal = next(g["s1"] for g in data["segments"] if g["kind"] == "tunnel" and g["s1"] > 10642)
    s_aerial = next(g["s0"] for g in data["segments"] if g["kind"] == "bridge")
    end = float(track.s[-1])
    surr = json.loads((DATA / "surroundings.json").read_text())
    ground = Ground(surr["ground"])
    from aerial_edge_posts import KIT, kit_material
    mats = {**materials(), KIT: kit_material(material)}
    chunks = []
    edges = np.arange(math.floor(s_portal / CHUNK_M) * CHUNK_M, end + CHUNK_M, CHUNK_M)
    for c0, c1 in zip(edges, edges[1:]):
        a, c = max(c0, s_portal), min(c1, end)
        if c <= a:
            continue
        b = Builder(track, mats)
        b.beside = lambda s: float(tc.other_track_left(s)) - OTHER  # wider at the portal
        rails(b, a, c, station)
        ramp(b, a, min(c, s_aerial))
        if c > s_aerial:
            aerial(b, max(a, s_aerial), c, ground, track, station)
        if not PHOTO_GROUND.exists():
            terrain_and_buildings(b, ground, track, a if c0 > s_portal else s_portal - 300.0, c, surr)
        obj = b.finish(f"west_oakland_s{round(c0):05d}_s{round(c1):05d}")
        obj["s0"], obj["s1"] = float(c0 if c0 > s_portal else s_portal - 300.0), float(c1)
        chunks.append(obj)
    check(track, chunks, station)
    export(chunks)


def check(track: Track, chunks: list, station: dict) -> None:
    """Nothing crosses our track's clearance (the platforms are build_station_west_oakland.py's)."""
    tris = sum(sum(len(p.vertices) - 2 for p in c.data.polygons) for c in chunks)
    s = station["s_center"]
    obj = next(c for c in chunks if c["s0"] <= s < c["s1"])
    co = np.array([v.co for v in obj.data.vertices])
    t, left, _ = track.frame(s)
    rel = co - track.pos(s)
    near = np.abs(rel @ t) < 3.0
    lat, up = rel[near] @ np.array([left[0], left[1], 0]) / np.linalg.norm(left[:2]), rel[near][:, 2]
    inside = (np.abs(lat) < EDGE - 0.02) & (up > 0.05) & (up < 4.0)
    assert not inside.any(), f"{inside.sum()} vertices inside our train's clearance at West Oakland"
    log(f"{len(chunks)} chunks, {tris:,} triangles; clearance clear")


def export(chunks: list) -> None:
    for o in bpy.context.scene.objects:
        o.select_set(o in chunks)
    bpy.context.view_layer.objects.active = chunks[0]
    wanted = dict(filepath=str(GLB), export_format="GLB", use_selection=True, export_yup=True, export_texcoords=True, export_normals=True,
                  export_materials="EXPORT", export_image_format="JPEG", export_image_quality=88, export_extras=True, export_apply=False,
                  export_cameras=False, export_lights=False, export_animations=False, export_draco_mesh_compression_enable=False)
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})
    raw = GLB.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    assert all("s0" in n.get("extras", {}) for n in gltf["nodes"]), "chunks lost their s0/s1 extras"
    MODELS_D.write_text(json.dumps({"url": "sf/west_oakland.glb", "kind": "above_ground", "name": "Oakland portal to West Oakland",
                                    "s0": float(chunks[0]["s0"]), "s1": float(chunks[-1]["s1"])}, indent=1) + "\n")
    log(f"wrote {GLB}: {len(raw) / 1e6:.1f} MB, {len(gltf['nodes'])} chunks")


if __name__ == "__main__":
    main()
