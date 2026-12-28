"""Build everything above ground on the first stretch (Balboa Park to the Glen Park portal) and
export it as glTF: terrain, the open cut's retaining walls and ivy, the other track, bridges,
low growth and the I-280 freeway, all from lidar and OpenStreetMap measurements. Buildings, tree
crowns and poles are the open-air scenery model's (blender/build_open_air.py). The pieces with
their own files in this folder: above_ground_bridges.py (bridges as deck, girders, bents and
abutments), above_ground_trees.py (the low growth, placed as GPU instances), above_ground_freeway.py
(barriers and the exit sign).

Run headless (one Blender at a time, low priority), after the pipeline steps that measure it:
  tools/lidar/.venv/bin/python pipeline/fetch_lidar.py
  tools/lidar/.venv/bin/python pipeline/lidar_grids.py
  tools/lidar/.venv/bin/python pipeline/plan_above_ground.py
  tools/lidar/.venv/bin/python pipeline/fetch_ortho.py
  tools/lidar/.venv/bin/python pipeline/above_ground_textures.py
  tools/lidar/.venv/bin/python pipeline/open_air_textures.py
  nice -n 10 /Applications/Blender.app/Contents/MacOS/Blender --background \
      --python blender/build_above_ground.py -- [--no-render] [--shots 820,1100] [--to FOLDER]

Reads  data/above_ground/plan.npz and plan.json, data/above_ground/tex/, assets/sf/centerline.json.
Writes assets/sky/mud_road_puresky_2k.hdr (the simulator's sky, see sky_for_the_sim),
       assets/sf/above_ground.glb (chunks named above_s00750_s01000 with s0 and s1 in their
       extras, as the tunnel kit), assets/sf/models.d/above_ground.json, and cab renders beside
       film frames in data/above_ground/shots/ (above_ground_shots.py makes the comparison sheet).

Frames: Blender x east, y north, z up (NAVD88 metres, as track.glb); the glTF exporter's +Y up
makes it x east, y up, z = -north. Lateral offsets l are metres left of our track's centre.

Sources (see data/above_ground/sources.csv): USGS 3DEP lidar (terrain, walls, decks, crowns,
building heights), USGS/USDA orthoimagery (ground, roof and crown colour), OpenStreetMap
(footprints, the other track, I-280), Poly Haven CC0 textures and tree models' leaf scans, and
openly licensed Wikimedia Commons photos of cypress, pine and eucalyptus foliage and of San
Francisco house facades, one CC BY-SA ivy photo, and the film (colours, the exit sign's legend).
Before every export self_check proves nothing stands where the trains run, over the whole model.
ASSUMED marks what none of them gives.
"""
from __future__ import annotations

import json
import math
import struct
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))  # this folder's modules
from above_ground_bridges import MESH_M, bridge  # noqa: E402
from above_ground_freeway import freeway  # noqa: E402
import above_ground_growth  # noqa: E402
import above_ground_right_wall  # noqa: E402
import track_open_air  # noqa: E402  the contact rail cover's dome, as build_track.py's
from above_ground_trees import build_models, place_cover, place_trees, tree_materials  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
AG = ROOT / "data" / "above_ground"
TEX = AG / "tex"
GLB = ROOT / "assets" / "sf" / "above_ground.glb"
MODELS_D = ROOT / "assets" / "sf" / "models.d" / "above_ground.json"
SKY_SOURCE = AG / "sky" / "mud_road_puresky_2k.hdr"  # Poly Haven, CC0
SKY_SIM = ROOT / "assets" / "sky" / "mud_road_puresky_2k.hdr"  # what the simulator loads (DAYLIGHT.skyUrl)
GROUND_ALBEDO = 0.2
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if "--to" in ARGS:  # a trial build: the model and its models.d entry go to that folder, and the live sky is left alone
    GLB = Path(ARGS[ARGS.index("--to") + 1]).resolve() / GLB.name
    MODELS_D = GLB.parent / MODELS_D.name

IN = 0.0254
# The other track, as build_track.py builds ours: 119RE rail [AREMA], 5 ft 6 in gauge [FACTS],
# concrete ties every 30 in [BFS 34 11 93], third rail 26 in outside the gauge line (ASSUMED there).
GAUGE = 66 * IN
RAIL_H, RAIL_BASE, RAIL_HEAD, RAIL_WEB = 6.8125 * IN, 5.5 * IN, 2.65625 * IN, 0.625 * IN
RAIL_X = GAUGE / 2 + RAIL_HEAD / 2
TIE_PITCH, TIE_L, TIE_W, TIE_D = 30 * IN, 2.82, 0.28, 0.20
RAIL_SEAT = -RAIL_H - 0.010
BALLAST_TOP, BALLAST_HALF, BALLAST_TOE_HALF, BALLAST_TOE = RAIL_SEAT - 0.03, 1.75, 2.60, -0.75
CONTACT_X, CONTACT_TOP, CONTACT_W, CONTACT_H = GAUGE / 2 + 26 * IN, 6 * IN, 0.09, 0.11
STEEP_DEG = 60.0  # ground faces steeper than this get concrete instead of the aerial photo (see steep)
STATION_STREET = (262.0, 300.0)  # s from the hill's edge to where the station's own street begins
STATION_RIM = (-8.4, 16.4)  # l of the sound ground either side of the pits
SAME_COLUMNS_M = 0.5  # rows whose points lie further apart than this have another layout
STEEP_RISE_M = 1.0
PIER_W = 1.0  # piers stand at least this far outside the cut's walls
COVER_REACH_M = 60.0  # low growth is placed this far either side of the track
COVER_ALONG_M = 4.0  # a patch is set up to 1.5 m along the track from its row and is up to 2.5 m wide to each side
FENCE_POST_M = 3.0  # ASSUMED post spacing of the chain-link fences
FENCE_RAIL_M = 0.06  # ASSUMED: the rail along a fence's top
CLEARANCE_U = 6.0  # ASSUMED: no branches lower than this above the rail over the cut floor (kept clear for trains)
# The tunnel kit's box around our track (blender/tunnel_common.py BOX_RIGHT, BOX_LEFT, BOX_TOP; the other
# track runs in its own tunnel there): nothing of this model may reach into it. Its headwall outline
# (blender/tunnel_layout.py outline) reaches 0.9 m right, 0.6 m left and 0.5 m above the box.
BOX_RIGHT, BOX_LEFT, BOX_TOP = -2.25, 2.75, 4.45
CUT_END_MARGIN = 2.0  # see clear_space_rows
PATH_HALF_M = 2.2  # nothing stands this close to either track's centre (self_check): a car is 1.64 m to a side
OTHER_MOUTH_HALF_M = 2.6  # the cut's end face stays open this far either side of the other track's centre
OTHER_TRACK_OUT_S = 790.0  # the other track leaves its own tunnel here (OpenStreetMap, plan_above_ground.py other_track)
BOX_OUT_RIGHT, BOX_OUT_LEFT, BOX_CLEAR_U = BOX_RIGHT - 0.9, BOX_LEFT + 0.6, BOX_TOP + 0.5
# The face across the cut's end at each portal (headwall): its top above the rail, a little over the
# ground on the boxes (5.0 m) as a coping, read from film frame 29074; how far it stands in front of the
# kit's headwall; and the thickness of its top band.
HEADWALL_U, HEADWALL_IN, HEADWALL_DEPTH = 5.4, 0.03, 0.4
SHOT_DEFAULTS = (440.0, 820.0, 905.0, 960.0, 1010.0, 1100.0, 1150.0, 1240.0, 1320.0, 1430.0)


def log(*a: object) -> None:
    print("[above]", *a, flush=True)


def arg(name: str, default: str | None = None) -> str | None:
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


# ------------------------------------------------------------ data

class Track:
    def __init__(self) -> None:
        p = np.array(json.loads((ROOT / "assets" / "sf" / "centerline.json").read_text())["points"])
        self.s, self.xyz = p[:, 0], p[:, 1:4]

    def frame(self, s: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(x, y, z) of the rail centre, tangent and left normal in plan, for each s."""
        s = np.atleast_1d(np.asarray(s, float))
        pos = np.column_stack([np.interp(s, self.s, self.xyz[:, k]) for k in range(3)])
        d = np.column_stack([np.interp(s + 1, self.s, self.xyz[:, k]) - np.interp(s - 1, self.s, self.xyz[:, k]) for k in (0, 1)])
        t = d / np.linalg.norm(d, axis=1, keepdims=True)
        return pos, t, np.column_stack([-t[:, 1], t[:, 0]])

    def sl(self, xy: np.ndarray) -> tuple[float, float]:
        i = int(np.hypot(*(self.xyz[:, :2] - xy).T).argmin())
        _, t, n = self.frame(self.s[i])
        v = xy - self.xyz[i, :2]
        return float(self.s[i] + v @ t[0]), float(v @ n[0])


# ------------------------------------------------------------ materials

def principled(mat: bpy.types.Material) -> bpy.types.ShaderNode:
    if mat.node_tree is None or not mat.node_tree.nodes:
        mat.use_nodes = True
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def material(name: str, colour: tuple = (0.8, 0.8, 0.8), image: Path | None = None, rough: float = 0.9,
             metal: float = 0.0, alpha_clip: bool = False, double: bool = False, alpha: float = 1.0) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    b = principled(mat)
    b.inputs["Base Color"].default_value = (*colour, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if image is not None:
        nt = mat.node_tree
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(image), check_existing=True)
        nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
        if alpha_clip:
            nt.links.new(tex.outputs["Alpha"], b.inputs["Alpha"])
            methods = [i.identifier for i in bpy.types.Material.bl_rna.properties["surface_render_method"].enum_items]
            mat.surface_render_method = "DITHERED" if "DITHERED" in methods else methods[0]
            if hasattr(mat, "blend_method"):
                mat.blend_method = "CLIP"
    if alpha < 1.0:  # see-through (exported as glTF alpha blend)
        b.inputs["Alpha"].default_value = alpha
        methods = [i.identifier for i in bpy.types.Material.bl_rna.properties["surface_render_method"].enum_items]
        mat.surface_render_method = "BLENDED" if "BLENDED" in methods else methods[-1]
    mat.use_backface_culling = not double
    return mat


class Materials:
    def __init__(self, textures: dict) -> None:
        self.tex = textures
        self.ortho = {name: material(f"ag_{Path(name).stem}", image=TEX / name, rough=0.95) for name in textures["ortho"]}
        self.wall = material("ag_wall", image=TEX / "wall.jpg", rough=0.9)
        # the cut's walls and the steep banks beside it, streaked and mottled (wall_grime.jpg hangs from the wall top)
        self.wall_grime = material("ag_wall_grime", image=TEX / "wall_grime.jpg", rough=0.9)
        self.soffit = material("ag_soffit", image=TEX / "soffit.jpg", rough=0.95)  # deck undersides and girders, in shade
        # The cut's floor beside the tracks is old stone and dirt, greyer than the ballast (film s 1010).
        self.floor = material("ag_floor", image=TEX / "cut_floor.jpg", rough=1.0)
        self.plaster = material("ag_plaster", image=TEX / "plaster.jpg", rough=0.9)
        self.ivy = material("ag_ivy", image=TEX / "ivy.png", rough=0.8, alpha_clip=True, double=True)
        # The other track looks as build_track.py makes ours in the open: weathered rails, rust-brown
        # ballast and ties (textures from pipeline/open_air_textures.py, 1 m repeats).
        self.steel = material("ag_steel_running", colour=(0.36, 0.27, 0.21), rough=0.55, metal=0.5)
        self.rust = material("ag_steel_rust", colour=(0.12, 0.088, 0.062), rough=0.85)  # build_track.py steel_rust_open
        self.concrete = material("ag_ties", image=TEX / "ties.jpg", rough=0.92)
        self.ballast = material("ag_ballast", image=TEX / "ballast.jpg", rough=1.0)
        self.fiberglass = material("fiberglass_open", colour=(0.57, 0.54, 0.44), rough=0.65, double=True)
        self.barrier = self.wall
        self.conduit = material("ag_conduit", colour=(0.05, 0.05, 0.05), rough=0.5, metal=0.3, double=True)
        self.sign = material("ag_sign_bosworth", image=TEX / "sign_bosworth.png", rough=0.5)
        self.sign_back = material("ag_sign_back", colour=(0.32, 0.33, 0.34), rough=0.5, metal=0.6)
        # I-280's road squares: the Red Line freeways' road in concrete (above_ground_textures.road_squares)
        self.road = {n: material(f"ag_freeway_road_{n}", image=TEX / f"freeway_road_{n}.jpg", rough=0.95)
                     for n in sorted({c["lanes"] for c in json.loads((AG / "plan.json").read_text()).get("freeway", [])})}
        # The wire and the galvanised posts are the line's other fences' (build_open_air_walls.py); a flat see-through sheet
        # was lost against the sky and only its posts showed.
        self.chainlink = material("ag_chainlink", image=TEX / "chainlink.png", rough=0.6, metal=0.5, alpha_clip=True, double=True)
        self.fence_steel = material("ag_fence_steel", colour=(0.55, 0.56, 0.56), rough=0.4, metal=0.6, double=True)

    def ortho_for(self, s: float) -> tuple[bpy.types.Material, dict]:
        name = next((n for n, e in self.tex["ortho"].items() if e["s0"] <= s <= e["s1"]), None)
        name = name or min(self.tex["ortho"], key=lambda n: abs((self.tex["ortho"][n]["s0"] + self.tex["ortho"][n]["s1"]) / 2 - s))
        return self.ortho[name], self.tex["ortho"][name]


# ------------------------------------------------------------ mesh building

class Builder:
    """Collects vertices, faces, per-face materials and per-loop UVs for one chunk."""

    def __init__(self) -> None:
        self.verts: list[np.ndarray] = []
        self.faces: list[list[int]] = []
        self.mats: list[bpy.types.Material] = []
        self.face_mat: list[int] = []
        self.uvs: list[list[tuple[float, float]]] = []
        self.count = 0
        # (first vertex, count, centre, horizontal): vertex runs whose normals point away from a centre
        self.radial: list[tuple[int, int, np.ndarray, bool]] = []

    def add_verts(self, co: np.ndarray) -> int:
        first = self.count
        self.verts.append(np.asarray(co, float).reshape(-1, 3))
        self.count += len(self.verts[-1])
        return first

    def face(self, idx: list[int], mat: bpy.types.Material, uv: list[tuple[float, float]]) -> None:
        if mat not in self.mats:
            self.mats.append(mat)
        self.faces.append(idx)
        self.face_mat.append(self.mats.index(mat))
        self.uvs.append(uv)

    def to_object(self, name: str) -> bpy.types.Object | None:
        if not self.faces:
            return None
        mesh = bpy.data.meshes.new(name)
        co = np.vstack(self.verts)
        mesh.from_pydata(co.tolist(), [], self.faces)
        for m in self.mats:
            mesh.materials.append(m)
        mesh.polygons.foreach_set("material_index", np.array(self.face_mat, np.int32))
        uv = mesh.uv_layers.new(name="UVMap")
        uv.data.foreach_set("uv", np.array([c for f in self.uvs for p in f for c in p], np.float32))
        mesh.validate(clean_customdata=False)
        mesh.update()
        if self.radial and len(mesh.vertices) == len(co):
            normals = np.zeros_like(co)
            normals[:, 2] = 1.0
            for start, count, centre, flat in self.radial:
                d = co[start:start + count] - centre
                if flat:
                    d[:, 2] = 0.0
                normals[start:start + count] = d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6)
            mesh.normals_split_custom_set_from_vertices(normals.tolist())
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        return obj


def ortho_uv(p: np.ndarray, e: dict) -> tuple[float, float]:
    return (float((p[0] - e["x0"]) / (e["x1"] - e["x0"])), float((p[1] - e["y0"]) / (e["y1"] - e["y0"])))


# ------------------------------------------------------------ terrain and walls

def terrain(b: Builder, plan: dict, track: Track, mats: Materials, rows: np.ndarray) -> None:
    """The ground as a grid of cross-sections: terrain draped with the aerial photo, the cut's
    walls (vertical faces) in concrete and its floor in gravel. Station hole faces are left out."""
    s = plan["s"][rows]
    pos, _, n = track.frame(s)
    L, Z, kind, hole, in_cut = plan["l"][rows], plan["z"][rows], plan["kind"][rows], plan["hole"][rows], plan["in_cut"][rows]
    l_other = plan["l_other"][rows]
    X = pos[:, :1] + L * n[:, :1]
    Y = pos[:, 1:2] + L * n[:, 1:2]
    co = np.dstack([X, Y, Z])
    first = b.add_verts(co.reshape(-1, 3))
    ncol = L.shape[1]
    vid = lambda i, j: first + i * ncol + j  # noqa: E731
    ortho, extent = mats.ortho_for(float(s.mean()))
    grime_tile, floor_tile = mats.tex["tiles_m"]["wall_grime.jpg"], (1.0, 1.0)  # cut_floor.jpg covers 1 m, as ballast.jpg (open_air.json)
    # each wall's top in every row, so the grime sheet's top row (v = 1) sits on the coping
    tops = np.flatnonzero(kind[0] == 1)
    top_z = np.where(np.arange(ncol)[None, :] <= (tops[0] + tops[-1]) // 2, Z[:, tops[0]][:, None], Z[:, tops[-1]][:, None])
    for i in range(len(s) - 1):
        cut_row = in_cut[i] or in_cut[i + 1]
        closing = in_cut[i] != in_cut[i + 1]
        ahead, ahead_co = first + (i + 1) * ncol, co[i + 1]
        if not cut_row and np.abs(L[i + 1] - L[i]).max() > SAME_COLUMNS_M:
            # the next row has its points at other places across the track: joined point to point, the strip between them
            # cuts through every wall and kerb as long spikes, so it ends on this row's places at the next row's heights
            ahead_co = np.column_stack([pos[i + 1, 0] + L[i] * n[i + 1, 0], pos[i + 1, 1] + L[i] * n[i + 1, 1], np.interp(L[i], L[i + 1], Z[i + 1])])
            ahead = b.add_verts(ahead_co)
        for j in range(ncol - 1):
            if hole[i, j] or hole[i + 1, j]:
                continue
            if hole[i:i + 2, j + 1].any() and (Z[i:i + 2, j] - Z[i:i + 2, j + 1]).max() > STEEP_RISE_M:
                continue  # from the station's wall top down into its hole: the station builds that wall itself
            if closing and kind[i, j] >= 2 and kind[i, j + 1] >= 2:
                continue  # the cut's end between its walls stays open: the tunnel kit's portal closes the ground there
            if closing and L[i:i + 2, j:j + 2].min() < l_other[i] + OTHER_MOUTH_HALF_M and L[i:i + 2, j:j + 2].max() > l_other[i] - OTHER_MOUTH_HALF_M:
                continue  # ...and so does the other track's way into its own tunnel at either end (tunnel_other models)
            # forward then leftward, so the ground faces up and each wall faces the track
            quad = [vid(i, j), ahead + j, ahead + j + 1, vid(i, j + 1)]
            pts = [co[i, j], ahead_co[j], ahead_co[j + 1], co[i, j + 1]]
            if np.linalg.norm(pts[3] - pts[0]) < 1e-4 and np.linalg.norm(pts[2] - pts[1]) < 1e-4:
                continue  # zero-width column (the wall foot meets the floor edge)
            k0, k1 = kind[i, j], kind[i, j + 1]
            rows_ij = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            if cut_row and (closing or {k0, k1} <= {1, 2} or {k0, k1} == {0, 1}):
                # wall faces and copings: u along the track, v down from the wall's top
                uv = [(s[r] / grime_tile[0], 1 + (p[2] - top_z[r, c]) / grime_tile[1]) for (r, c), p in zip(rows_ij, pts)]
                b.face(quad, mats.wall_grime, uv)
            elif cut_row and k0 >= 2 and k1 >= 2:
                b.face(quad, mats.floor, [(p[0] / floor_tile[0], p[1] / floor_tile[1]) for p in pts])
            elif steep(pts):
                b.face(quad, ortho, [ortho_uv(p, extent) for p in folded_back(pts)])
            else:
                b.face(quad, ortho, [ortho_uv(p, extent) for p in pts])


def folded_back(pts: list[np.ndarray]) -> list[np.ndarray]:
    """Where a steep bank's corners take the aerial photo from: as far in from its top edge as they lie under it. The photo
    itself would be smeared down the face, and as concrete the hill at Balboa Park had pale walls round it."""
    p = np.array(pts, float)
    normal = np.cross(p[2] - p[0], p[3] - p[1])
    inward = -normal[:2] / max(np.linalg.norm(normal[:2]), 1e-9) * np.sign(normal[2] or 1.0)  # the ground climbs this way
    along = p[:, :2] @ inward
    back = (along.max() - along) + (p[:, 2].max() - p[:, 2])
    return list(np.column_stack([p[:, :2] + back[:, None] * inward, p[:, 2]]))


def steep(pts: list[np.ndarray]) -> bool:
    """Whether a ground quad is a face the aerial photo cannot cover: steeper than STEEP_DEG and
    at least STEEP_RISE_M tall. Seen from above, the photo has next to no pixels for it."""
    normal = np.cross(pts[2] - pts[0], pts[3] - pts[1])
    length = np.linalg.norm(normal)
    rise = max(p[2] for p in pts) - min(p[2] for p in pts)
    return length > 0 and abs(normal[2]) / length < math.cos(math.radians(STEEP_DEG)) and rise >= STEEP_RISE_M


def fences(b: Builder, plan: dict, track: Track, mats: Materials, rows: np.ndarray) -> None:
    """Chain-link fences on the wall tops where the lidar sees them: posts every FENCE_POST_M
    wire mesh between them and a rail along the top."""
    s = plan["s"][rows]
    pos, _, n = track.frame(s)
    rail = plan["rail"][rows]
    for side, lk, tk, fk in ((-1, "wall_lR", "wall_topR", "fence_right"), (1, "wall_lL", "wall_topL", "fence_left")):
        l = plan[lk][rows] + side * 0.15  # on the coping, just behind the face
        h = plan[fk][rows]
        foot = np.column_stack([pos[:, 0] + l * n[:, 0], pos[:, 1] + l * n[:, 1], rail + plan[tk][rows]])
        for i in range(len(s) - 1):
            if h[i] <= 0 or h[i + 1] <= 0:
                continue
            first = b.add_verts(np.vstack([foot[i], foot[i + 1], foot[i + 1] + [0, 0, h[i + 1]], foot[i] + [0, 0, h[i]]]))
            u0, u1 = (s[i] - s[0]) / MESH_M, (s[i + 1] - s[0]) / MESH_M
            b.face([first, first + 1, first + 2, first + 3], mats.chainlink, [(u0, 0), (u1, 0), (u1, h[i + 1] / MESH_M), (u0, h[i] / MESH_M)])
            low, high = [0, 0, h[i]], [0, 0, h[i + 1]]
            first = b.add_verts(np.vstack([foot[i] + low, foot[i + 1] + high, foot[i + 1] + high + [0, 0, FENCE_RAIL_M], foot[i] + low + [0, 0, FENCE_RAIL_M]]))
            b.face([first, first + 1, first + 2, first + 3], mats.fence_steel, [(0, 0), (1, 0), (1, 1), (0, 1)])
            for post in np.arange(math.ceil(s[i] / FENCE_POST_M) * FENCE_POST_M, s[i + 1], FENCE_POST_M):
                k = (post - s[i]) / (s[i + 1] - s[i])
                p = foot[i] + k * (foot[i + 1] - foot[i])
                sq = np.array([p[:2] + np.array(o) * 0.03 for o in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
                prism(b, sq, np.full(4, p[2]), np.full(4, p[2] + h[i] + FENCE_RAIL_M), mats.fence_steel, mats.fence_steel, lambda q: (0, 0))


def headwall(b: Builder, plan: dict, track: Track, mats: Materials, s_end: float, toward_cut: float) -> None:
    """The concrete face across the cut's end at a portal, from the floor up to HEADWALL_U above
    the rail and from wall to wall, with the two tunnel mouths left open: the tunnel kit's headwall
    round our box (its outline, which the kit fills) and the other track's box (the same box about
    l_other). terrain() leaves this face open, so before it was there the sky showed above and
    beside the mouths. The film shows the Glen Park portal (frames 29059 and 29074) as
    one flat lid flush with the cut's wall tops, over both mouths. It stands HEADWALL_IN in front
    of the kit's headwall, toward the cut (toward_cut is -1 at Glen Park, +1 at Balboa Park), so the
    two do not fight over the same plane; the top band is a closed block, as it shows from behind."""
    i = int(np.argmin(np.abs(plan["s"] - s_end)))
    s = s_end + toward_cut * HEADWALL_IN
    pos, t, n = track.frame(np.array([s]))
    rail = float(np.interp(s, plan["s"], plan["rail"]))
    lr, ll, lo = float(plan["wall_lR"][i]), float(plan["wall_lL"][i]), float(plan["l_other"][i])
    floor = float(plan["z"][i][plan["kind"][i] >= 2].min()) - rail - 0.1
    kit_r, kit_l, kit_top = BOX_RIGHT - 0.9, BOX_LEFT + 0.6, BOX_TOP + 0.5  # the kit's outline
    twin_r, twin_l = lo + BOX_RIGHT, lo + BOX_LEFT
    rects = [(kit_top, HEADWALL_U, lr, ll),  # (u0, u1, l0, l1): the band over both mouths
             (BOX_TOP, kit_top, max(kit_l, lr), ll),  # over the twin mouth, left of the kit's outline
             (floor, kit_top, lr, min(kit_r, ll)),  # between the right wall and the kit's outline
             (floor, BOX_TOP, max(twin_l, kit_l, lr), ll),  # between the twin mouth and the left wall
             (floor, BOX_TOP, kit_l, min(twin_r, ll))]  # a centre wall where the two mouths stand apart
    face_n = np.array([*(toward_cut * t[0]), 0.0])

    def point(l: float, u: float, back: float = 0.0) -> np.ndarray:
        xy = pos[0, :2] + l * n[0] - toward_cut * back * t[0]
        return np.array([xy[0], xy[1], rail + u])

    def quad(pts: list[np.ndarray], facing: np.ndarray) -> None:
        if np.cross(pts[1] - pts[0], pts[2] - pts[0]) @ facing < 0:
            pts = pts[::-1]
        first = b.add_verts(np.array(pts))
        uv = [(float(p @ np.array([n[0, 0], n[0, 1], 0.0])) / 3, float(p[2]) / 3) for p in pts]
        b.face([first, first + 1, first + 2, first + 3], mats.wall, uv)

    for k, (u0, u1, l0, l1) in enumerate(rects):
        if u1 - u0 < 0.01 or l1 - l0 < 0.01:
            continue
        quad([point(l0, u0), point(l1, u0), point(l1, u1), point(l0, u1)], face_n)
        if k == 0:  # the band as a block: back, top and ends
            d = HEADWALL_DEPTH
            quad([point(l0, u0, d), point(l1, u0, d), point(l1, u1, d), point(l0, u1, d)], -face_n)
            quad([point(l0, u1), point(l1, u1), point(l1, u1, d), point(l0, u1, d)], np.array([0, 0, 1.0]))
            for l, side in ((l0, -1), (l1, 1)):
                quad([point(l, u0), point(l, u1), point(l, u1, d), point(l, u0, d)], np.array([*(side * n[0]), 0.0]))


# ------------------------------------------------------------ the other track

def rail_outline() -> list[list[tuple[float, float]]]:
    """One 119RE rail section about the top centre of its head, without the top of the head, which
    is swept apart in running steel (two faces in one place flicker): the right side from the
    foot up to the head, and the left side down to its foot (right to left in l, so swept faces point outward)."""
    hw, bw, ww = RAIL_HEAD / 2, RAIL_BASE / 2, RAIL_WEB / 2
    side = [(bw, -RAIL_H), (bw, -RAIL_H + 0.011), (ww, -RAIL_H + 1.125 * IN), (ww, -1.875 * IN), (hw, -0.038), (hw, -0.008)]
    return [[(-x, y) for x, y in side], list(reversed(side))]


def sweep(b: Builder, track: Track, s: np.ndarray, l_centre: np.ndarray, rail: np.ndarray,
          profile: list[tuple[float, float]], mat: bpy.types.Material, closed: bool = False) -> None:
    """Sweep an (l, u) polyline, given about a track centre at l_centre(s), along the rows s."""
    pos, _, n = track.frame(s)
    prof = np.array(profile)
    m = len(prof)
    co = np.empty((len(s), m, 3))
    for k, (pl, pu) in enumerate(prof):
        co[:, k, 0] = pos[:, 0] + (l_centre + pl) * n[:, 0]
        co[:, k, 1] = pos[:, 1] + (l_centre + pl) * n[:, 1]
        co[:, k, 2] = rail + pu
    first = b.add_verts(co.reshape(-1, 3))
    along = np.r_[0, np.cumsum(np.hypot(*np.diff(prof, axis=0).T))]
    edges = list(zip(range(m - 1), range(1, m))) + ([(m - 1, 0)] if closed else [])
    for i in range(len(s) - 1):
        for a, c in edges:
            quad = [first + i * m + a, first + (i + 1) * m + a, first + (i + 1) * m + c, first + i * m + c]
            b.face(quad, mat, [(s[i], along[a]), (s[i + 1], along[a]), (s[i + 1], along[c]), (s[i], along[c])])


def other_track(b: Builder, plan: dict, track: Track, mats: Materials, rows: np.ndarray) -> None:
    """Rails, ballast, ties and third rail of the southbound track through the open cut, on the
    OSM offset. Its third rail is on its far side (left of ours), away from the island platform
    at Balboa Park, as General Order 95 rule 79.3 puts it opposite platforms."""
    keep = rows[plan["in_cut"][rows]]
    if len(keep) < 2:
        return
    s, lo, rail = plan["s"][keep], plan["l_other"][keep], plan["rail"][keep]
    head = [(-RAIL_HEAD / 2, -0.008), (0.0, 0.0), (RAIL_HEAD / 2, -0.008)]
    for side in (1, -1):
        for part in rail_outline():
            sweep(b, track, s, lo + side * RAIL_X, rail, part, mats.rust)
        sweep(b, track, s, lo + side * RAIL_X, rail, head, mats.steel)
    sweep(b, track, s, lo, rail, [(BALLAST_TOE_HALF, BALLAST_TOE), (BALLAST_HALF, BALLAST_TOP), (-BALLAST_HALF, BALLAST_TOP),
                                  (-BALLAST_TOE_HALF, BALLAST_TOE)][::-1], mats.ballast)
    xc = CONTACT_X
    sweep(b, track, s, lo, rail, [(xc - CONTACT_W / 2, CONTACT_TOP - CONTACT_H), (xc - CONTACT_W / 2, CONTACT_TOP),
                                  (xc + CONTACT_W / 2, CONTACT_TOP), (xc + CONTACT_W / 2, CONTACT_TOP - CONTACT_H)], mats.rust)
    sweep(b, track, s, lo, rail, [(xc + o, CONTACT_TOP + u) for o, u in track_open_air.COVER_DOME], mats.fiberglass)  # the dome
    ties = np.arange(math.ceil(s[0] / TIE_PITCH) * TIE_PITCH, s[-1], TIE_PITCH)
    pos, t, n = track.frame(ties)
    lt = np.interp(ties, s, lo)
    rt = np.interp(ties, s, rail)
    for p, tt, nn, l0, r0 in zip(pos, t, n, lt, rt):
        c = p[:2] + l0 * nn
        corners = [c + a * tt * TIE_W / 2 + d * nn * TIE_L / 2 for a, d in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        top, bottom = r0 + RAIL_SEAT, r0 + RAIL_SEAT - TIE_D
        first = b.add_verts(np.array([[*q, z] for z in (bottom, top) for q in corners]))
        for quad in ([4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]):
            b.face([first + q for q in quad], mats.concrete, [(0, 0), (1, 0), (1, 1), (0, 1)])


# ------------------------------------------------------------ structures and trees

def prism(b: Builder, outline: np.ndarray, z_bottom: np.ndarray, z_top: np.ndarray, side_mat, top_mat, top_uv, bottom_mat=None) -> None:
    """A vertical prism over a plan outline (counter-clockwise), heights per outline point."""
    m = len(outline)
    area = 0.5 * np.sum(outline[:, 0] * np.roll(outline[:, 1], -1) - np.roll(outline[:, 0], -1) * outline[:, 1])
    if area < 0:
        outline, z_bottom, z_top = outline[::-1], z_bottom[::-1], z_top[::-1]
    first = b.add_verts(np.vstack([np.column_stack([outline, z_bottom]), np.column_stack([outline, z_top])]))
    run = np.r_[0, np.cumsum(np.hypot(*np.diff(np.vstack([outline, outline[:1]]), axis=0).T))]
    for k in range(m):
        k2 = (k + 1) % m
        quad = [first + k, first + k2, first + m + k2, first + m + k]
        u0, u1 = run[k] / 3.0, run[k + 1] / 3.0
        b.face(quad, side_mat, [(u0, z_bottom[k] / 3), (u1, z_bottom[k2] / 3), (u1, z_top[k2] / 3), (u0, z_top[k] / 3)])
    b.face([first + m + k for k in range(m)], top_mat, [top_uv(np.r_[outline[k], z_top[k]]) for k in range(m)])
    if bottom_mat is not None:
        b.face([first + k for k in reversed(range(m))], bottom_mat, [(outline[k][0] / 3, outline[k][1] / 3) for k in reversed(range(m))])


def box_room(clear_space, si: float, l: float) -> float:
    """How far a spot stands from the tunnel box's outline, where the box runs within COVER_ALONG_M of it along the
    track (the growth reaches that far), else no limit. Beside the portal the patches stood in the cut and reached
    into the box."""
    spaces = [clear_space(si + d) for d in (-COVER_ALONG_M, 0.0, COVER_ALONG_M)]
    return min([max(lo - l, l - hi) for lo, hi, up, _ in spaces if up == BOX_CLEAR_U and lo is not None], default=math.inf)


def cover_spots(plan: dict, track: Track, mats: Materials, rows: np.ndarray, clear_space, seed: int) -> list[tuple]:
    """Where low growth stands: terrain within COVER_REACH_M of the track whose aerial photo is
    green (leaves, not roofs, roads or bare ground), every other row and column, jittered so it
    does not line up, and never in the trains' clear space. Each is (x, y, z, room), room being how far it
    stands from where a train on either track would touch it (PATH_HALF_M), or from a street, sidewalk or freeway:
    the patches by I-280 grew through its barrier."""
    from build_open_air import off_paved, paved  # noqa: PLC0415  (that file imports this one)
    rng = np.random.default_rng(seed)
    _, extent = mats.ortho_for(float(plan["s"][rows].mean()))
    name = next(n for n, e in mats.tex["ortho"].items() if e is extent)
    img = bpy.data.images[name]
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)
    spots = []
    for i in rows[::2]:
        si = float(plan["s"][i])
        lo, hi, _, _ = clear_space(si)
        pos, _, n = track.frame(np.array([si]))
        for j in np.nonzero(plan["kind"][i] == 0)[0]:
            for _ in range(2):
                l = float(plan["l"][i, j]) + rng.uniform(-1.5, 1.5)
                if abs(l) > COVER_REACH_M or (lo is not None and lo - 0.8 < l < hi + 0.8) or plan["hole"][i, j]:
                    continue
                xy = pos[0, :2] + l * n[0] + rng.uniform(-1.5, 1.5) * np.array([n[0, 1], -n[0, 0]])
                u, v = ortho_uv(xy, extent)
                if not (0 <= u < 1 and 0 <= v < 1):
                    continue
                r, g, b_ = px[int(v * h), int(u * w), :3]
                if g > 1.04 * r and g > 1.10 * b_:
                    room = min(abs(l), abs(l - float(plan["l_other"][i]))) - PATH_HALF_M
                    room = min(room, box_room(clear_space, si, l))
                    spots.append((float(xy[0]), float(xy[1]), float(np.interp(l, plan["l"][i], plan["z"][i])), room))
    streets = paved(np.array(spots).reshape(-1, 4))
    return [(x, y, z, min(room, off_paved(streets, x, y))) for x, y, z, room in spots]


def decks(b: Builder, plan: dict, mats: Materials, s0: float, s1: float, ground_at, clear_of_tracks) -> None:
    """Bridge decks from the lidar's bridge class, built as bridges (above_ground_bridges.py)."""
    for d in plan["decks"]:
        if s0 <= (d["s0"] + d["s1"]) / 2 < s1:
            bridge(b, d, mats, ground_at, clear_of_tracks)


# ------------------------------------------------------------ chunks, checks, export

def load_plan() -> dict:
    plan = dict(np.load(AG / "plan.npz"))
    plan.update(json.loads((AG / "plan.json").read_text()))
    return over_the_station_end(above_ground_right_wall.straighten(plan))


def over_the_station_end(plan: dict) -> dict:
    """The ground closed over the tunnels between the hill and Balboa Park's stair court. The lidar saw building pits
    there and the station's own street only starts at STATION_STREET[1], so 20 m of tunnel roof lay open to the sky."""
    s0, s1 = STATION_STREET
    z, hole = plan["z"].copy(), plan["hole"].copy()
    for i in np.flatnonzero((plan["s"] >= s0) & (plan["s"] <= s1)):
        l = plan["l"][i]
        low, high = np.interp(STATION_RIM, l, z[i])
        inside = (l > STATION_RIM[0]) & (l < STATION_RIM[1])
        level = np.interp(l, STATION_RIM, (low, high))
        z[i] = np.where(inside & (z[i] < level - 0.4), level, z[i])
        hole[i] &= ~inside
    return {**plan, "z": z, "hole": hole}


def chunk_edges(textures: dict) -> list[tuple[float, float]]:
    return sorted((e["s0"], e["s1"]) for e in textures["ortho"].values())


def build(plan: dict, track: Track, mats: Materials) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    s = plan["s"]
    ground_rows = plan["z"]

    def walls_at(si: float) -> tuple[float | None, float | None]:
        i = int(np.argmin(np.abs(s - si)))
        if not plan["in_cut"][i]:
            return None, None
        return float(plan["wall_lR"][i]), float(plan["wall_lL"][i])

    def ground_at(p: np.ndarray) -> float | None:
        si, li = track.sl(p)
        i = int(np.argmin(np.abs(s - si)))
        if abs(s[i] - si) > 3 or abs(li) > 150:
            return None
        return float(np.interp(li, plan["l"][i], ground_rows[i]))

    def clear_of_tracks(p: np.ndarray) -> bool:
        """True where a pier may stand: outside the cut, and well clear of both tracks elsewhere."""
        si, li = track.sl(p)
        lo, hi = walls_at(si)
        if lo is not None:
            return not lo - PIER_W < li < hi + PIER_W
        return abs(li) > 4.0 and abs(li - 5.3) > 4.0

    def clear_space(si: float) -> tuple:
        """(lo, hi, up, rail): the lateral range and height above the rail kept clear for the
        trains at s, as clear_space_rows does, or Nones where the station model owns the space."""
        lo, hi, up, rail = clear_space_rows(plan, np.array([si]))
        return (None, None, None, None) if np.isnan(lo[0]) else (float(lo[0]), float(hi[0]), float(up[0]), float(rail[0]))

    tree_models = build_models(tree_materials())
    chunks, groves = [], []
    for a, b_ in chunk_edges(mats.tex):
        rows = np.nonzero((s >= a - 1e-6) & (s <= b_ + 1e-6))[0]
        b = Builder()
        terrain(b, plan, track, mats, rows)
        above_ground_growth.ivy(b, plan, track, a, b_, HEADWALL_U, mats.ivy)
        above_ground_right_wall.pipes(b, plan, track, sweep, a, b_, mats.conduit, mats.sign_back)
        fences(b, plan, track, mats, rows)
        other_track(b, plan, track, mats, rows)
        for s_end, toward_cut in ((plan["cut"][0], 1.0), (plan["cut"][1], -1.0)):
            if a <= s_end < b_:
                headwall(b, plan, track, mats, s_end, toward_cut)
        decks(b, plan, mats, a, b_ if b_ < s[-1] else b_ + 100, ground_at, clear_of_tracks)
        # buildings, tree crowns and poles come from the open-air scenery model (assets/sf/open_air/glen_park_s*.glb)
        freeway(b, plan, track, mats, a if a > 0 else -100, b_ if b_ < s[-1] else b_ + 100)
        obj = b.to_object(f"above_s{round(a):05d}_s{round(b_):05d}")
        obj["s0"], obj["s1"] = float(a), float(b_)
        log(f"{obj.name}: {sum(len(p.vertices) - 2 for p in obj.data.polygons):,} triangles")
        chunks.append(obj)
        grove, n_trees = place_trees(f"above_trees_s{round(a):05d}_s{round(b_):05d}", a if a > 0 else -100,
                                     b_ if b_ < s[-1] else b_ + 100, {**plan, "trees": []}, track, tree_models, clear_space, seed=round(a))
        grove["s0"], grove["s1"] = float(a), float(b_)
        n_cover = place_cover(grove, cover_spots(plan, track, mats, rows, clear_space, seed=round(a)), tree_models, seed=round(a) + 1)
        n_weeds = above_ground_growth.weeds(grove, plan, track, tree_models, a, b_, (BALLAST_HALF, BALLAST_TOP, BALLAST_TOE_HALF, BALLAST_TOE), seed=round(a) + 2)
        log(f"{grove.name}: {n_trees} trees, {n_cover} patches of low growth, {n_weeds} tufts of weeds")
        groves.append(grove)
    return chunks, groves


def clear_space_rows(plan: dict, s: np.ndarray) -> tuple[np.ndarray, ...]:
    """For each s: (lo, hi, up, rail), the l range and the height above the rail the trains need
    clear. In the open cut that is between the walls up to CLEARANCE_U; over the tunnel kit's
    box it is the box with its outline, up to BOX_CLEAR_U. NaN in the station
    model's range and beyond this model's ends, where other models own the space."""
    rows = plan["s"]
    rail = np.interp(s, rows, plan["rail"])
    # The cut's rule reaches CUT_END_MARGIN past each end, so a point right at a portal is judged
    # by the wider of the two spaces.
    cut = (s >= plan["cut"][0] - CUT_END_MARGIN) & (s <= plan["cut"][1] + CUT_END_MARGIN)
    inside = plan["in_cut"]
    lo = np.where(cut, np.interp(s, rows[inside], plan["wall_lR"][inside]), BOX_OUT_RIGHT)
    hi = np.where(cut, np.interp(s, rows[inside], plan["wall_lL"][inside]), BOX_OUT_LEFT)
    up = np.where(cut, CLEARANCE_U, BOX_CLEAR_U)
    station = (s >= plan["station"][0]) & (s <= plan["station"][1])
    outside = (s < rows[0]) | (s > rows[-1])
    lo = np.where(station | outside, np.nan, lo)
    return lo, hi, up, rail


def world_points(obj: bpy.types.Object) -> np.ndarray:
    """An object's vertices and face centres in world space (instances included)."""
    co = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", co)
    centres = np.empty(len(obj.data.polygons) * 3)
    obj.data.polygons.foreach_get("center", centres)
    local = np.vstack([co.reshape(-1, 3), centres.reshape(-1, 3)])
    m = np.array(obj.matrix_world)
    return local @ m[:3, :3].T + m[:3, 3]


def cast_check(plan: dict, track: Track, chunks: list[bpy.types.Object]) -> list[tuple]:
    """blender/track_casts.py along both tracks where this model reaches, against every triangle
    of the chunks (ground, walls, buildings, bridges, the freeway). It catches faces that span the
    track without a vertex in it, which self_check cannot."""
    import track_casts  # noqa: PLC0415
    other = np.array(json.loads((ROOT / "assets" / "sf" / "centerline_other.json").read_text())["points"])
    s0, s1 = float(plan["s"][0]), float(plan["s"][-1])
    mine, theirs = (track.s >= s0) & (track.s <= s1), (other[:, 4] >= s0) & (other[:, 4] <= s1)
    found = track_casts.hits(track_casts.bvh_trees(chunks), [("main", track.xyz[mine], track.s[mine]), ("other", other[theirs, 1:4], other[theirs, 4])])
    log(f"cast check: {len(found)} hits along both tracks" + "".join(f"\n  hit: {line}" for line in track_casts.runs(found)))
    return found


def self_check(plan: dict, track: Track, objects: list[bpy.types.Object]) -> int:
    """Triangles under budget, and nothing of this model inside the space the trains run in, over
    the whole model, tree instances included: no vertex or face centre within 2.2 m of either track
    centre between 0.3 and 4.5 m above the rail in the open cut (the other track's from where it
    leaves its own tunnel to the Glen Park portal, where the cut's end face still closes its tunnel
    mouth: not modelled yet), and none inside the tunnel kit's box (BOX_RIGHT to BOX_LEFT, up to
    BOX_TOP) where it runs. Each point is placed on the track by its nearest centerline point."""
    from mathutils.kdtree import KDTree  # noqa: PLC0415

    bpy.context.view_layer.update()  # new objects' matrix_world is the identity until this: the plants went unchecked
    meshes = {o.data for o in objects}
    tris = sum(sum(len(p.vertices) - 2 for p in m.polygons) for m in meshes)
    drawn = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objects)
    kd = KDTree(len(track.s))
    for k, (x, y, _) in enumerate(track.xyz):
        kd.insert((x, y, 0.0), k)
    kd.balance()
    for c in objects:
        pts = world_points(c)
        idx = np.array([kd.find((x, y, 0.0))[1] for x, y in pts[:, :2]])
        _, t, n = track.frame(track.s[idx])
        d = pts[:, :2] - track.xyz[idx, :2]
        s, lat = track.s[idx] + np.sum(d * t, axis=1), np.sum(d * n, axis=1)
        lo, _, _, rail = clear_space_rows(plan, s)
        l_other = np.interp(s, plan["s"], plan["l_other"])
        up = pts[:, 2] - rail
        cut = (s >= plan["cut"][0] - CUT_END_MARGIN) & (s <= plan["cut"][1] + CUT_END_MARGIN)
        known = ~np.isnan(lo)
        other_open = (s > OTHER_TRACK_OUT_S) & (s < plan["cut"][1] - 0.5)
        in_path = cut & (up > 0.3) & (up < 4.5) & ((np.abs(lat) < PATH_HALF_M) | ((np.abs(lat - l_other) < PATH_HALF_M) & other_open))
        in_box = ~cut & (up > 0.3) & (up < BOX_TOP) & (lat > BOX_RIGHT) & (lat < BOX_LEFT)
        bad = known & (in_path | in_box)
        if bad.any():
            k = int(np.argmax(bad))
            raise AssertionError(f"{c.name} has geometry where the trains run, e.g. at s {s[k]:.1f}, l {lat[k]:+.2f}, "
                                 f"{up[k]:.2f} m above the rail ({'open cut' if cut[k] else 'box tunnel'})")
    log(f"check: {tris:,} triangles in the file, {drawn:,} drawn, in {len(objects)} objects; "
        "the trains' clear space is empty over the whole model")
    assert tris < 1_000_000 and drawn < 1_500_000, "over the browser budget of 1 million triangles in the file"
    return tris


def export(chunks: list[bpy.types.Object]) -> dict:
    """The whole scene to GLB. The trees' linked copies under each grove's Empty go out as GPU
    instances (EXT_mesh_gpu_instancing), which three.js draws as one InstancedMesh per model."""
    GLB.parent.mkdir(parents=True, exist_ok=True)
    wanted = dict(filepath=str(GLB), export_format="GLB", use_selection=False, export_yup=True, export_texcoords=True,
                  export_gpu_instances=True,
                  export_normals=True, export_materials="EXPORT", export_image_format="AUTO", export_jpeg_quality=85,
                  export_extras=True, export_apply=False, export_cameras=False, export_lights=False, export_animations=False)
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})
    raw = GLB.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    tris = sum(gltf["accessors"][p["indices"]]["count"] // 3 for m in gltf["meshes"] for p in m["primitives"])
    info = {"mb": round(len(raw) / 1e6, 2), "triangles": tris, "meshes": len(gltf["meshes"]), "images": len(gltf.get("images", []))}
    assert info["mb"] < 40, "over the 40 MB browser budget"
    MODELS_D.write_text(json.dumps({"url": "sf/above_ground.glb", "kind": "above_ground", "name": "Open air, Balboa Park to Glen Park portal",
                                    "s0": float(chunks[0]["s0"]), "s1": float(chunks[-1]["s1"])}, indent=1) + "\n")
    log(f"wrote {GLB}: {info}")
    return info


def smooth_shading(chunks: list[bpy.types.Object]) -> None:
    for c in chunks:
        c.data.shade_smooth()
        c.data.set_sharp_from_angle(angle=math.radians(35))  # walls and copings stay crisp, terrain smooth


def sky_for_the_sim() -> None:
    """The simulator's sky: Poly Haven's pure-sky HDRI with the part below the horizon dimmed to
    the light that comes back off the ground. A pure-sky image continues the sky below the
    horizon, so used as image-based light it lights the undersides of bridges and tree crowns
    as brightly as their tops; real ground returns about a fifth of the sky's light (albedo 0.2)."""
    img = bpy.data.images.load(str(SKY_SOURCE))
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)  # bottom row first
    below = slice(0, h // 2)
    px[below, :, :3] = px[below, :, :3].mean(axis=(0, 1)) * GROUND_ALBEDO
    img.pixels.foreach_set(px.ravel())
    SKY_SIM.parent.mkdir(parents=True, exist_ok=True)
    img.filepath_raw, img.file_format = str(SKY_SIM), "HDR"
    img.save()
    log(f"wrote {SKY_SIM} ({w} x {h}), ground below the horizon at albedo {GROUND_ALBEDO}")


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if "--to" not in ARGS:
        sky_for_the_sim()
    plan, track = load_plan(), Track()
    textures = json.loads((TEX / "textures.json").read_text())
    mats = Materials(textures)
    chunks, groves = build(plan, track, mats)
    smooth_shading(chunks)
    self_check(plan, track, chunks + [o for g in groves for o in g.children])
    hits = cast_check(plan, track, chunks)
    assert not hits, f"the model crosses the trains' space at {len(hits)} places along the tracks"
    export(chunks)
    if "--no-render" not in ARGS:
        import above_ground_shots  # noqa: PLC0415  (blender/ is on the path when run as a script)
        shots = [float(v) for v in arg("--shots", ",".join(str(v) for v in SHOT_DEFAULTS)).split(",")]
        above_ground_shots.render(track, shots)
    log("done")


if __name__ == "__main__":
    main()
