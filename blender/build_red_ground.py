"""Build the ground along the Red Line's new track and export glTF for the sim: the near tiles
(lidar ground under the aerial photo, buildings as blocks) and the far ground beyond them.

Everything here was measured by pipeline/red_line_ground.py, which explains the sources and the
shaping; this script only turns its grids and footprints into meshes.

Reads  data/red_line/ground/tiles.json and, per tile, <name>.npz (ground vertices and quads),
       <name>.jpg (the aerial photo over the tile's box) and near tiles' <name>.json (buildings)
       <name>_paint.npz (street lines and crosswalks, pipeline/street_markings.py) and
       <name>_streets.npz (asphalt, sidewalks and kerbs, pipeline/street_surfaces.py), <name>_mouth.npz
       and mouths.json (the ground and walls round tunnel mouths, pipeline/mouth_ground.py); the far
       tiles cut along the shore (<name>_shore.npz and .jpg) and water.npz (pipeline/shoreline.py).
Writes assets/sf/ground_red/near_s<a>.glb per near tile (kind above_ground, shown near its own
       stretch: the object carries s0 and s1) and assets/sf/ground_red/far_<part>.glb (no s0 and
       s1 on the object, so it is always shown once loaded), each with its models.d entry, and
       assets/sf/ground_red/water.glb, the Bay, the ocean and the lakes (part skirt). Entries
       carry "route": "red", except the west_oakland part's, which the Yellow route shares.
The west_oakland far ground also carries the Port of Oakland's container cranes (crane()).
Over San Bruno station the ground is cut out where blender/san_bruno_street.py puts the station's model, and
blender/san_bruno_railing.py adds the railing and lamps of data/red_line/ground/san_bruno_trace.json.

Run headless (no bake or render), through the heavy slot like every Blender job:
  /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background \
      --python blender/build_red_ground.py [-- --part west_oakland | --tile near_s35000]
"""
import json
import os
import math
import struct
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from open_air_drawn import drawn_by_open_air  # noqa: E402
import track_huts  # noqa: E402
import house_details  # noqa: E402
import party_walls  # noqa: E402
from san_bruno_street import CUTS, TILES as SAN_BRUNO  # noqa: E402
import san_bruno_railing  # noqa: E402
from tunnel_materials import HEADWALL_TILE_M, headwall_material  # noqa: E402
DATA = ROOT / "data" / "red_line" / "ground"
# RED_GROUND_STAGE: write the files and their models.d entries into this folder instead, to look at them before installing.
STAGE = Path(os.environ["RED_GROUND_STAGE"]) if os.environ.get("RED_GROUND_STAGE") else None
OUT = STAGE or ROOT / "assets" / "sf" / "ground_red"
MODELS_D = STAGE or ROOT / "assets" / "sf" / "models.d"
WATER_TILE_M = 3840.0  # pipeline/shoreline.py WATER_TILE_M
NEAR_M = 150.0  # pipeline/red_line_ground.py NEAR_M


def stub_alias() -> tuple[float, float]:
    """Southbound Red reverses at SFO and runs back down red's own stub before it turns onto the
    Millbrae leg (assets/sf/centerline_red_millbrae.json's shared_from_s). That run carries model s
    counting on down from the fold, so the south ground beside the stub, placed by red's s, was out of
    the model window there: no ground either side at southbound s 58492. Returns the
    fold (red's first s) and the s up to which red's ground stands within NEAR_M of the stub."""
    red0 = json.loads((ROOT / "assets" / "sf" / "centerline_red.json").read_text())["points"][0][0]
    cut = json.loads((ROOT / "assets" / "sf" / "centerline_red_millbrae.json").read_text())["continues"]["shared_from_s"]
    return float(red0), float(red0 + (red0 - cut) + NEAR_M)


def model_range(part: str, s0: float, s1: float, alias: tuple[float, float]) -> tuple[float, float]:
    """A south tile beside the stub also counts at the stub's mirrored s (see stub_alias)."""
    fold, reach = alias
    if part == "south" and s0 < reach:
        s0 = min(s0, 2 * fold - min(s1, reach))
    return s0, s1
# A ship-to-shore container crane, metres, in its own frame: x toward the water, y along the wharf, z up.
# Sources: Port of Oakland, "Done! Four cranes raised to soar 393 feet" (2018: 120 m with the boom up,
# lift height up to 142 ft) and "Biggest container cranes ever on the way" (2017: lift height 174 ft,
# 53 m; boom stowed 372 ft); the Port calls them "huge, white" container cranes. Gauge and leg spacing
# are ASSUMED (the usual 100 ft rail gauge of a post-Panamax crane).
CRANE_LIFT_M = 50.0                  # top of the portal frame, between the 43 m and 53 m lift heights above
CRANE_GAUGE_M, CRANE_LEGS_M = 30.5, 18.0
CRANE_BOOM_M, CRANE_BOOM_DEG = 70.0, 80.0  # raised boom: 50 + 70 sin 80 = 119 m, the Port's 393 ft
# Bay water from above, linear albedo (ASSUMED: the colour under its reflection, a dark grey-green), and how
# smooth it is under the waves of water_normal.png, one picture WAVE_TILE_M wide (shoreline.WAVE_TILE_M).
WATER, WATER_ROUGH, WAVE_TILE_M = (0.022, 0.042, 0.045), 0.18, 64.0
CRANE_WHITE = (0.82, 0.82, 0.80)
# Street paint, worn, linear albedo (ASSUMED: new white paint is about 0.8, new yellow 0.45), and its
# height over the ground: the ground is cut every 10 m or so and the strips every 4, so they bridge it.
PAINT_WHITE, PAINT_YELLOW, PAINT_LIFT_M = (0.55, 0.55, 0.52), (0.52, 0.34, 0.06), 0.12  # 5 cm over the asphalt (street_surfaces.LIFT_M)
STREET_TEX_M = 6.0  # pipeline/street_surfaces.TEX_M
PAINT_RED = (0.30, 0.030, 0.026)
# Walls: San Francisco's facade atlases (pipeline/open_air_textures.py; one bay FACADE_BAY_M wide, the
# street-level storey in the bottom half and an upper storey in the top), picked by OSM way id (ASSUMED,
# as above_ground_facades.py). The same files as San Francisco's, so the sim shares the images.
# The ground tiles' simple blocks take the two plain house looks only (blender/bake_facades.py), one
# material each, not every look: there are 70 atlases now.
FACADES = sorted(f for f in (ROOT / "data" / "above_ground" / "tex").glob("facade_*.jpg")
                 if f.stem.split("_", 2)[1] in ("siding", "stucco") and f.stem.count("_") == 2)
# Their flat roofs wear the open-air houses' drawn roofing (pipeline/roof_grain.py), each in its colour on the public
# aerial (pipeline/roof_tones.py). Gain and mean as there (build_open_air.ROOF_GAIN, house_fronts.GRAIN_TONE).
ROOFING, ROOFING_M = ROOT / "data" / "above_ground" / "tex" / "roof_grain.jpg", 15.0
ROOF_TONES, ROOF_GAIN = DATA / "roof_tones.json", np.array([0.647, 0.647, 0.623]) / 0.83
OPEN_ROOFS = DATA / "open_roofs.json"
ROOF_PLAIN = (102, 101, 101)  # the middle of them all, for a roof the photo does not show
# OSM gives a small building with no height the default 7.0 m; a footprint under 40 m2 is a shed, a kiosk or a bus shelter, which
# the lidar reads 2 to 4 m tall (34 of them beside the track).
SHED_M2, SHED_TALL_M, OSM_DEFAULT_M = 40.0, 2.6, 7.0
POST_SUNK_M = 0.3  # the posts of an open roof start this far under its ground, which may slope
NOT_ON_THE_GROUND = {1295095139}  # SFO's bus shelter on level 3, drawn at the ground under the decks

FACADE_BAY_M, FACADE_STOREY_M = 6.5, 3.0  # data/above_ground/tex/open_air.json tiles_m


def roofing() -> bpy.types.Material:
    """The roofing picture times the corner colours, which blocks() gives each roof."""
    return tinted(material("red_ground_wall_roofing", (1, 1, 1), ROOFING, repeat=True))  # named so export() keeps it between tiles


def tinted(mat: bpy.types.Material) -> bpy.types.Material:
    """The material with its picture multiplied by the mesh's corner colours, "Col"."""
    nt = mat.node_tree
    tex, bsdf = (next(n for n in nt.nodes if n.type == t) for t in ("TEX_IMAGE", "BSDF_PRINCIPLED"))
    shade, mix = nt.nodes.new("ShaderNodeVertexColor"), nt.nodes.new("ShaderNodeMix")
    shade.layer_name, mix.data_type, mix.blend_type = "Col", "RGBA", "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    nt.links.new(tex.outputs["Color"], mix.inputs[6])
    nt.links.new(shade.outputs["Color"], mix.inputs[7])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    return mat


def log(*a: object) -> None:
    print("[red_ground]", *a, flush=True)


def material(name: str, colour: tuple, image: Path | None = None, repeat: bool = False) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None or not mat.node_tree.nodes:
        mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*colour, 1)
    bsdf.inputs["Roughness"].default_value = 0.95
    if image is not None:
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(image))
        tex.extension = "REPEAT" if repeat else "EXTEND"
        mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def ground_object(name: str, verts: np.ndarray, faces: np.ndarray, box: np.ndarray, *mats, kinds: np.ndarray | None = None, uv: np.ndarray | None = None) -> bpy.types.Object:
    """The faces with texture coordinates on the photo, which spans the box (x0, y0, x1, y1); kinds: each face's material."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts.tolist(), [], faces.tolist())
    for mat in mats:
        mesh.materials.append(mat)
    if uv is None:
        uv = np.column_stack([(verts[:, 0] - box[0]) / (box[2] - box[0]), (verts[:, 1] - box[1]) / (box[3] - box[1])])
    loops = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", loops)
    mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", uv[loops].astype(np.float32).ravel())
    if kinds is not None:
        mesh.polygons.foreach_set("material_index", kinds)
    mesh.validate()
    mesh.shade_smooth()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def cut_at_shore(name: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, Path]:
    """A far ground cut along the water (pipeline/shoreline.py): (vertices, triangles, box, photo)."""
    mesh, picture = DATA / f"{name}_shore.npz", DATA / f"{name}_shore.jpg"
    for made, source in ((mesh, DATA / f"{name}.npz"), (picture, DATA / f"{name}.jpg")):
        if not made.exists() or made.stat().st_mtime < source.stat().st_mtime:
            raise SystemExit(f"{made.name} is missing or older than {source.name}: run pipeline/shoreline.py first")
    g = np.load(mesh)
    verts, tris = g["verts"].astype(float), g["tris"]
    return verts, tris[~on_airfield(verts[tris].mean(1))], g["box"], picture


def on_airfield(at: np.ndarray) -> np.ndarray:
    """Which places SFO's airfield draws itself, in the same 50 m cells (pipeline/airfield.py, build_airfield.py)."""
    cells = np.load(ROOT / "data" / "airfield" / "plan.npz")["cells"]
    key = lambda c: c[:, 0] * 100_000 + c[:, 1]  # noqa: E731
    return np.isin(key(np.floor(at[:, :2] / 50.0).astype(int)), key(cells))


def water_objects() -> list[bpy.types.Object]:
    """The water, one object per WATER_TILE_M square, so the squares out of view are skipped."""
    g = np.load(DATA / "water.npz")
    verts, tris = g["verts"].astype(float), g["tris"]
    mat = material("bay_water", WATER)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Roughness"].default_value = WATER_ROUGH
    tex, bump = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeNormalMap")
    tex.image = bpy.data.images.load(str(DATA / "water_normal.png"))
    tex.image.colorspace_settings.name = "Non-Color"
    links.new(tex.outputs["Color"], bump.inputs["Color"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    square = np.floor(verts[tris].mean(1)[:, :2] / WATER_TILE_M).astype(int)
    out = []
    for k in np.unique(square, axis=0):
        used, faces = np.unique(tris[(square == k).all(1)], return_inverse=True)
        corner = k * WATER_TILE_M
        box = np.array([*corner, *(corner + WAVE_TILE_M)])  # one picture per WAVE_TILE_M, counted from the square's corner
        out.append(ground_object(f"water_{k[0]}_{k[1]}", verts[used], faces.reshape(-1, 3), box, mat))
    return out


# The street lies over San Bruno station (pipeline/san_bruno_ground.py), and its model has the hall and the openings to the sky:
# the ground and the streets are cut out there. Cut in straight pieces no longer than this, each a
# little into the next so that the turn between them leaves no sliver.
PIECE_M, LAP_M = 32.0, 0.1


# The ways down from these platforms go through the ground mesh, which lies just under the platform floor
# there, so the stairs ended on it. Each is (station, s from, s to, l right edge, l left
# edge) on assets/sf/centerline_red.json. The station's own model closes every hole again, with its platform or
# the floor of its hall, so a cut here and the station's model go live together.
STATION_WELLS: tuple[tuple[str, float, float, float, float], ...] = (
    # The hall under the tracks, and the sunken plaza before its gates (blender/macarthur_hall.py)
    ("MacArthur", 25204.0, 25281.3, -3.4, 31.0),
    ("MacArthur's plaza", 25232.0, 25276.0, -20.0, -3.4),
    # Under the canopy, where the stair, escalator and lift go down to the passage at s 41872 to 41896, the
    # dip in this same ground. Wide on purpose: the platform covers all of it, l 1.66 to 13.6.
    ("Richmond", 41845.0, 41930.0, 3.5, 11.7),
)
WELL_REACH_M = 5.0  # a tile's mesh can run a little past its own s0 and s1
FAR_WELL_WIDER_M = 2.0  # Richmond's hall reaches a metre past the cut in the near ground on both sides


def hall_rectangles() -> list[tuple[np.ndarray, np.ndarray, float, float]]:
    """(corner, unit vector along the track, length, width) of each piece cut out at San Bruno; the width runs to the
    left of travel."""
    pts = np.array(json.loads((ROOT / "assets" / "sf" / "centerline_red.json").read_text())["points"], float)
    out = []
    for s0, s1, l0, l1 in CUTS:
        places = np.linspace(s0, s1, int(np.ceil((s1 - s0) / PIECE_M)) + 1)
        ends = np.column_stack([np.interp(places, pts[:, 0], pts[:, c]) for c in (1, 2)])
        for k, (a, b) in enumerate(zip(ends, ends[1:])):
            length = float(np.linalg.norm(b - a))
            along = (b - a) / length
            lap = 0.0 if k == len(ends) - 2 else LAP_M
            out.append((a + l0 * np.array([-along[1], along[0]]), along, length + lap, l1 - l0))
    return out


def cut_rectangle(obj: bpy.types.Object, corner: np.ndarray, along: np.ndarray, length: float, width: float) -> float:
    """Cuts a rectangle, seen from above, out of a mesh. Returns the square metres taken out."""
    left = np.array([-along[1], along[0]])

    def place(p) -> np.ndarray:
        return np.array([(np.array(p)[:2] - corner) @ along, (np.array(p)[:2] - corner) @ left])

    bm = bmesh.new()
    bm.from_mesh(obj.data)

    def near_faces() -> list:
        return [f for f in bm.faces if np.all(np.max([place(v.co) for v in f.verts], 0) > 0) and np.all(np.min([place(v.co) for v in f.verts], 0) < (length, width))]

    # A cell that gets cut, or gets a fifth corner from the cut beside it, could fold along its other diagonal and come up
    # through the street, which lies on the usual one (street_surfaces.Ground). So they are folded first, from the first corner.
    around = {f for hit in near_faces() for v in hit.verts for f in v.link_faces if len(f.verts) == 4}
    bmesh.ops.triangulate(bm, faces=list(around), quad_method="FIXED")
    for axis, at in ((along, 0.0), (along, length), (left, 0.0), (left, width)):
        near = near_faces()
        geom = [*near, *{e for f in near for e in f.edges}, *{v for f in near for v in f.verts}]
        at_xy = corner + axis * at
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(*at_xy, 0.0), plane_no=(*axis, 0.0))
    inside = [f for f in bm.faces if np.all(place(f.calc_center_median()) > 0) and np.all(place(f.calc_center_median()) < (length, width))]
    area = sum(f.calc_area() for f in inside)
    bmesh.ops.delete(bm, geom=inside, context="FACES")
    if area:
        bm.to_mesh(obj.data)
    bm.free()
    return area


def open_over_hall(ground: bpy.types.Object) -> None:
    """Cuts the hall's floor plan out of the ground mesh, or out of the streets on it (see CUTS)."""
    area = sum(cut_rectangle(ground, *piece) for piece in hall_rectangles())
    if area:
        log(f"{ground.name}: {area:.0f} m2 of ground taken out over San Bruno's hall")


def open_over_wells(objs: list, s0: float, s1: float, wider: float = 0.0) -> None:
    """Cuts STATION_WELLS, made wider all round, out of everything that lies on the ground in the tile from s0 to s1."""
    pts = np.array([p[:3] for p in json.loads((ROOT / "assets" / "sf" / "centerline_red.json").read_text())["points"]], float)
    for name, a, b, right, left in STATION_WELLS:
        if a >= s1 + WELL_REACH_M or b <= s0 - WELL_REACH_M:
            continue
        p, q = (np.array([np.interp(s, pts[:, 0], pts[:, c]) for c in (1, 2)]) for s in (a - wider, b + wider))
        length = float(np.linalg.norm(q - p))
        along = (q - p) / length
        corner = p + (right - wider) * np.array([-along[1], along[0]])
        for o in objs:
            area = cut_rectangle(o, corner, along, length, left - right + 2 * wider)
            if area:
                log(f"{o.name}: {area:.1f} m2 taken out over a way down at {name}")


def street_paint(name: str, ground: bpy.types.Object, mats: list) -> bpy.types.Object | None:
    """The tile's street lines and crosswalks laid on its ground mesh; strips off its edge are dropped."""
    p = np.load(DATA / f"{name}_paint.npz")
    tree = BVHTree.FromObject(ground, bpy.context.evaluated_depsgraph_get())
    down, top = (0, 0, -1), max(v.co.z for v in ground.data.vertices) + 10
    z = [hit.z if (hit := tree.ray_cast((x, y, top), down)[0]) else np.nan for x, y in p["verts"]]
    over = p["up"] if "up" in p else 0.0
    verts = np.column_stack([p["verts"], np.array(z, float).reshape(-1) + PAINT_LIFT_M + over])
    colour = p["colour"] if "colour" in p else p["yellow"]
    on = ~np.isnan(verts[p["faces"], 2]).any(axis=1)
    if not on.any():
        return None
    used, faces = np.unique(p["faces"][on], return_inverse=True)
    mesh = bpy.data.meshes.new(f"{name}_paint")
    mesh.from_pydata(verts[used].tolist(), [], faces.reshape(-1, 4).tolist())
    for m in mats:
        mesh.materials.append(m)
    mesh.polygons.foreach_set("material_index", colour[on].astype(np.int32))
    if mesh.polygons[0].normal.z < 0:
        mesh.flip_normals()
    obj = bpy.data.objects.new(f"{name}_paint", mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def streets(name: str, mats: list, photo: bpy.types.Material | None = None, box: np.ndarray | None = None) -> bpy.types.Object | None:
    """The tile's asphalt, and its sidewalks with their kerbs (pipeline/street_surfaces.py), as one object. A planted median
    wears the tile's ground photo (photo, over box), so it shows the same grass and dry soil as the verges beside it."""
    path = DATA / f"{name}_streets.npz"
    if not path.exists() or path.stat().st_mtime < (DATA / f"{name}.npz").stat().st_mtime:
        raise SystemExit(f"{path.name} is missing or older than its ground: run pipeline/street_surfaces.py first")
    g = np.load(path)
    parts, before = ("road", "walk", "kerb"), 0
    if "bed_v" in g and len(g["bed_t"]) and photo is not None:  # a divided road's planted median
        parts += ("bed",)
        mats = [*mats, photo]  # the ground's own material: no picture of its own, and the sim gives it the verges' tufts
    verts, tris, kinds = [], [], []
    for part, mat in zip(parts, (0, 1, 1, 2)):
        verts.append(g[f"{part}_v"].astype(float))
        tris.append(g[f"{part}_t"] + before)
        kinds.append(np.full(len(tris[-1]), mat, np.int32))
        before += len(verts[-1])
    verts, tris, kinds = np.concatenate(verts), np.concatenate(tris), np.concatenate(kinds)
    if not len(tris):
        return None
    corner = np.floor(verts[:, :2].min(0) / STREET_TEX_M) * STREET_TEX_M  # so the picture runs on from tile to tile
    shade = np.ones(len(verts))
    if "road_shade" in g:  # beside San Bruno's traced street the asphalt gets darker (pipeline/san_bruno_huntington.py)
        shade[:len(g["road_shade"])] = g["road_shade"]
        kinds[(shade[tris] < 0.999).any(1)] = len(mats)
        mats = [*mats, tinted(material("red_ground_near_street_fading", (1, 1, 1), DATA / "street_asphalt.png", repeat=True))]
    uv = (verts[:, :2] - corner) / STREET_TEX_M
    if "bed" in parts:
        bed = slice(before - len(g["bed_v"]), before)
        uv[bed] = (verts[bed, :2] - box[:2]) / (box[2:] - box[:2])
    obj = ground_object(f"{name}_streets", verts, tris, np.array([*corner, *(corner + STREET_TEX_M)]), *mats, kinds=kinds, uv=uv)
    if "road_shade" in g:
        loops = np.empty(len(obj.data.loops), np.int32)
        obj.data.loops.foreach_get("vertex_index", loops)
        colour = np.column_stack([np.repeat(shade[loops, None], 3, 1), np.ones(len(loops))])
        obj.data.color_attributes.new("Col", "FLOAT_COLOR", "CORNER").data.foreach_set("color", colour.astype(np.float32).ravel())
    return obj


def linear(srgb) -> np.ndarray:
    """sRGB colours in 0..255, one or many, as Blender's linear ones."""
    c = np.asarray(srgb, float) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


# The traced street wears the street pictures every tile shares, so that it adds no texture of its own (its own three
# pictures cost 0.7 ms at Balanced). The asphalt is darkened to the traced one's mean (pipeline/san_bruno_huntington.py ASPHALT)
# through the corner colours, the concrete is the shared one (within 3 levels of the traced one), the planted beds are one colour.
TRACED_ASPHALT, SHARED_ASPHALT, TRACED_BED = (38.9, 39.9, 40.9), (52.0, 54.0, 55.0), (38.5, 41.5, 26.5)  # the pictures' means, sRGB
ASPHALT_TINT = tuple(a / b for a, b in zip(linear(TRACED_ASPHALT), linear(SHARED_ASPHALT)))


def traced_street(name: str, street_mats: list) -> bpy.types.Object | None:
    """The street before San Bruno station, traced from the aerial (pipeline/san_bruno_huntington.py): asphalt, concrete with its
    kerbs, planted beds. Its pictures run with the street. street_mats: the shared asphalt and concrete (main)."""
    g = np.load(DATA / f"{name}_streets.npz")
    parts = [(k, pic) for k, pic in (("road", "asphalt"), ("walk", "concrete"), ("kerb", "concrete"), ("bed", "bed")) if len(g[f"traced_{k}_t"])]
    if not parts:
        return None
    pictures = ("asphalt", "concrete", "bed")
    asphalt = tinted(material("red_ground_near_street_san_bruno_asphalt", (1, 1, 1), DATA / "street_asphalt.png", repeat=True))
    mats = [asphalt, street_mats[1], material("red_ground_near_street_san_bruno_bed", linear(TRACED_BED))]
    before = np.cumsum([0] + [len(g[f"traced_{k}_v"]) for k, _ in parts])
    tris = np.concatenate([g[f"traced_{k}_t"] + n for (k, _), n in zip(parts, before)])
    kinds = np.concatenate([np.full(len(g[f"traced_{k}_t"]), pictures.index(pic), np.int32) for k, pic in parts])
    uv = np.concatenate([g[f"traced_{k}_uv"] / STREET_TEX_M for k, _ in parts])
    obj = ground_object(f"{name}_huntington", np.concatenate([g[f"traced_{k}_v"] for k, _ in parts]).astype(float), tris, None, *mats, kinds=kinds, uv=uv)
    colour = np.tile([*ASPHALT_TINT, 1.0], len(obj.data.loops)).astype(np.float32)
    obj.data.color_attributes.new("Col", "FLOAT_COLOR", "CORNER").data.foreach_set("color", colour)
    return obj


def chained(name: str) -> None:
    """Refuses a near tile whose ground data changed after pipeline/ground_chain.sh last ran to its end: a step
    run alone undoes the ones after it, as when bed_hold.py was left out and the bed beside I-280 went missing."""
    done = DATA / "chain.done"
    late = [p.name for p in (DATA / f"{name}_mouth.npz", DATA / f"{name}_streets.npz")
            if p.exists() and (not done.exists() or p.stat().st_mtime > done.stat().st_mtime)]
    if late:
        raise SystemExit(f"{' '.join(late)} changed after the ground chain last ran to its end: run sh pipeline/ground_chain.sh first")


def with_mouths(name: str, verts: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict | None]:
    """The tile's ground with the pieces round its tunnel mouths welded in, and those mouths' walls (pipeline/mouth_ground.py)."""
    index = DATA / "mouths.json"
    if not index.exists() or index.stat().st_mtime < (DATA / f"{name}.npz").stat().st_mtime:
        raise SystemExit(f"mouths.json is missing or older than {name}'s ground: run pipeline/mouth_ground.py first")
    if name not in json.loads(index.read_text()):
        return verts, faces, None
    m = np.load(DATA / f"{name}_mouth.npz")
    both, at = np.unique(np.vstack([verts, m["ground_v"]]).round(3), axis=0, return_inverse=True)
    at = at.ravel()
    quads, tris = at[np.delete(faces, m["gone"], axis=0)], at[m["ground_t"] + len(verts)]
    return both, np.array([*quads.tolist(), *tris.tolist()], object), m


def mouth_walls(name: str, m: dict) -> bpy.types.Object:
    """The concrete round a tile's tunnel mouths, in the headwalls' own material so the two read as one wall."""
    mat = bpy.data.materials.get("tunnel_headwall") or headwall_material()
    obj = ground_object(f"{name}_mouth", m["face_v"].astype(float), m["face_t"], np.array([0, 0, 1, 1]), mat)
    obj.data.uv_layers[0].data.foreach_set("uv", (m["face_uv"] / HEADWALL_TILE_M)[m["face_t"]].ravel())
    obj.data.shade_flat()
    return obj


def storeys(b: dict) -> float:
    """How tall blocks() draws a building's walls: a small one without a height of its own is a shed."""
    xy = np.array(b["outline"])
    area = 0.5 * np.sum(xy[:, 0] * np.roll(xy[:, 1], -1) - np.roll(xy[:, 0], -1) * xy[:, 1])
    return SHED_TALL_M if abs(area) < SHED_M2 and b["height"] == OSM_DEFAULT_M else b["height"]


class Canopies:
    """Takes house_details.canopy()'s faces into the lists blocks() makes its mesh of, in the roofing's material."""

    def __init__(self, verts: list, faces: list, mats: list, uvs: list, tones: list, mat: int) -> None:
        self.lists, self.mat = (verts, faces, mats, uvs, tones), mat

    def add(self, points: list, uv: list, rgb) -> None:  # noqa: ANN001
        verts, faces, mats, uvs, tones = self.lists
        faces.append(tuple(range(len(verts), len(verts) + len(points))))
        verts += [list(map(float, p)) for p in points]
        mats.append(self.mat)
        uvs += uv
        tones += [np.array(rgb, float)] * len(points)


def blocks(name: str, rows: list[dict], wall_mats: list, roof_mat) -> bpy.types.Object | None:
    """Each footprint as walls from its base to its height and a flat roof in its own colour,
    except those the open-air tiles draw with their lidar roofs (open_air_drawn.py). A roof on posts
    (pipeline/open_roofs.py) gets posts and no walls, and one that is only on the map is left out."""
    verts, faces, mats, uvs, tones = [], [], [], [], []
    seen = json.loads(ROOF_TONES.read_text())
    theirs = drawn_by_open_air()
    rows = [b for b in rows if b["osm_way"] not in theirs and b["osm_way"] not in NOT_ON_THE_GROUND]
    on_posts = {int(way): high for way, high in json.loads(OPEN_ROOFS.read_text()).items()}
    huts = [b for b in rows if b["osm_way"] in track_huts.HUTS]
    canopies = [b for b in rows if on_posts.get(b["osm_way"]) and b not in huts]
    rows = [b for b in rows if b["osm_way"] not in on_posts]
    shared = party_walls.covered(rows, [b["base"] + 0.3 + storeys(b) for b in rows])  # walls back to back: only above the neighbour's roof
    for i, b in enumerate(rows):
        xy = np.array(b["outline"])
        area = 0.5 * np.sum(xy[:, 0] * np.roll(xy[:, 1], -1) - np.roll(xy[:, 0], -1) * xy[:, 1])
        if area < 0:
            xy = xy[::-1]  # counter-clockwise, so the walls face out
        tall = storeys(b)
        n, z0, z1 = len(xy), b["base"], b["base"] + 0.3 + tall
        perim = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(np.vstack([xy, xy[:1]]), axis=0), axis=1))] / FACADE_BAY_M
        for k in range(n):  # one quad per storey: street level from the atlas's bottom half, the rest from its top
            for t0, t1, bottom in party_walls.pieces(shared.get((i, k), []), z0):
                p, q = xy[k] + (xy[(k + 1) % n] - xy[k]) * t0, xy[k] + (xy[(k + 1) % n] - xy[k]) * t1
                u0, u1 = perim[k] + (perim[k + 1] - perim[k]) * t0, perim[k] + (perim[k + 1] - perim[k]) * t1
                for j in range(math.ceil((z1 - z0) / FACADE_STOREY_M)):
                    za, zb = max(z0 + j * FACADE_STOREY_M, bottom), min(z0 + (j + 1) * FACADE_STOREY_M, z1)
                    if zb - za < 0.01:
                        continue
                    v0 = (0.0 if j == 0 else 0.5) + 0.5 * (za - z0 - j * FACADE_STOREY_M) / FACADE_STOREY_M
                    v1 = v0 + 0.5 * (zb - za) / FACADE_STOREY_M
                    first = len(verts)
                    verts += [[*p, za], [*q, za], [*q, zb], [*p, zb]]
                    faces.append((first, first + 1, first + 2, first + 3))
                    mats.append(b["osm_way"] % len(wall_mats))
                    uvs += [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
                    tones += [(255, 255, 255)] * 4
        first = len(verts)
        verts += [[*p, z1] for p in xy]
        faces.append(tuple(first + k for k in range(n)))
        mats.append(len(wall_mats))
        uvs += [tuple((p - xy[0]) / ROOFING_M) for p in xy]
        tones += [np.array(seen.get(str(b["osm_way"]), ROOF_PLAIN)) * ROOF_GAIN] * n
    out = Canopies(verts, faces, mats, uvs, tones, len(wall_mats))
    for b in canopies:
        ring = np.array(b["outline"])
        if np.sum(ring[:, 0] * np.roll(ring[:, 1], -1) - np.roll(ring[:, 0], -1) * ring[:, 1]) < 0:
            ring = ring[::-1]
        top, tone = b["base"] + on_posts[b["osm_way"]], np.array(seen.get(str(b["osm_way"]), ROOF_PLAIN)) * ROOF_GAIN
        house_details.canopy(out, ring, b["base"] - POST_SUNK_M, top, tone, [(0.0, 0.0)] * 4)
        out.add([(*p, top) for p in ring], [tuple((p - ring[0]) / ROOFING_M) for p in ring], tone)
    for b in huts:
        ring = np.array(b["outline"])
        if np.sum(ring[:, 0] * np.roll(ring[:, 1], -1) - np.roll(ring[:, 0], -1) * ring[:, 1]) < 0:
            ring = ring[::-1]
        line = np.array(json.loads((ROOT / "assets" / "sf" / "centerline_red.json").read_text())["points"], float)[:, 1:3]
        track_huts.draw(out, ring, b["base"], track_huts.HUTS[b["osm_way"]], line[np.hypot(*(line - ring.mean(0)).T).argmin()])
    if not faces:
        return None
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    for m in [*wall_mats, roof_mat]:
        mesh.materials.append(m)
    mesh.polygons.foreach_set("material_index", np.array(mats, np.int32))
    mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", np.array(uvs, np.float32).ravel())
    colours = np.column_stack([linear(tones), np.ones(len(tones))]).astype(np.float32)
    mesh.color_attributes.new("Col", "BYTE_COLOR", "CORNER").data.foreach_set("color", colours.ravel())
    mesh.validate(clean_customdata=False)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def beam(p0: tuple, p1: tuple, w: float) -> tuple[list, list]:
    """A square beam w wide from p0 to p1: 8 corners and 6 quads."""
    a, b = np.array(p0, float), np.array(p1, float)
    d = (b - a) / np.linalg.norm(b - a)
    u = np.cross(d, [0, 0, 1.0]) if abs(d[2]) < 0.99 else np.array([1.0, 0, 0])
    u = u / np.linalg.norm(u) * w / 2
    v = np.cross(d, u)
    ring = [u + v, -u + v, -u - v, u - v]
    verts = [a + r for r in ring] + [b + r for r in ring]
    faces = [(k, (k + 1) % 4, 4 + (k + 1) % 4, 4 + k) for k in range(4)] + [(3, 2, 1, 0), (4, 5, 6, 7)]
    return verts, faces


def crane_beams() -> list[tuple]:
    """(p0, p1, width) for one crane in its own frame (see CRANE_ above): legs, portal girders reaching
    back over the land, the A-frame, the raised boom and the machinery house."""
    g, h, top = CRANE_GAUGE_M / 2, CRANE_LEGS_M / 2, CRANE_LIFT_M
    reach = math.cos(math.radians(CRANE_BOOM_DEG)) * CRANE_BOOM_M, math.sin(math.radians(CRANE_BOOM_DEG)) * CRANE_BOOM_M
    out = []
    for y in (-h, h):
        out += [((x, y, 0), (x, y, top), 1.6) for x in (-g, g)]                     # legs
        out += [((-g, y, 12), (g, y, 12), 1.2), ((-g - 25, y, top + 1.5), (g, y, top + 1.5), 3.0)]  # sill, girder
        out += [((g, y, top + 3), (g - 4, y, top + 28), 1.2), ((-g, y, top + 3), (g - 4, y, top + 28), 1.2)]  # A-frame
        out += [((g, y * 0.5, top + 1.5), (g + reach[0], y * 0.5, top + 1.5 + reach[1]), 2.2)]  # boom
    out += [((x, -h, top), (x, h, top), 1.4) for x in (-g, g)]                       # portal cross beams
    out += [((-g - 18, 0, top + 3), (-g - 4, 0, top + 3), 9.0)]                      # machinery house
    return out


def cranes(rows: list[dict], mat) -> bpy.types.Object | None:
    """Every crane: crane_beams() turned to its heading (boom toward the water) on its wharf."""
    parts = crane_beams()
    verts, faces = [], []
    for c in rows:
        h = math.radians(c["heading"])
        rot = np.array([[math.cos(h), -math.sin(h), 0], [math.sin(h), math.cos(h), 0], [0, 0, 1]])
        base = np.array([c["x"], c["y"], c["z"]])
        for p0, p1, w in parts:
            v, f = beam(p0, p1, w)
            n = len(verts)
            verts += [rot @ x + base for x in v]
            faces += [tuple(n + i for i in q) for q in f]
    if not faces:
        return None
    mesh = bpy.data.meshes.new("port_cranes")
    mesh.from_pydata([tuple(x) for x in verts], [], faces)
    mesh.materials.append(mat)
    mesh.validate()
    obj = bpy.data.objects.new("port_cranes", mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def export(objects: list, name: str, entry: dict) -> float:
    for o in bpy.context.scene.objects:
        o.select_set(o in objects)
    bpy.context.view_layer.objects.active = objects[0]
    path = OUT / f"{name}.glb"
    wanted = dict(filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_texcoords=True,
                  export_normals=True, export_materials="EXPORT", export_image_format="JPEG", export_image_quality=82,
                  export_extras=True, export_apply=False, export_cameras=False, export_lights=False, export_animations=False)
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})
    raw = path.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    assert len(gltf["nodes"]) == len(objects), f"{name}: unexpected nodes"
    (MODELS_D / f"ground_red_{name}.json").write_text(json.dumps({"url": f"sf/ground_red/{name}.glb", **entry}, indent=1) + "\n")
    for o in objects:  # free the tile before the next, so memory stays flat
        data, mats = o.data, list(o.data.materials)
        bpy.data.objects.remove(o)
        bpy.data.meshes.remove(data)
        for m in mats:
            if m and m.users == 0 and not m.name.startswith(("red_ground_wall", "street_paint", "red_ground_near_street", "tunnel_headwall")):  # these serve every tile
                for n in m.node_tree.nodes:
                    if n.type == "TEX_IMAGE" and n.image:
                        bpy.data.images.remove(n.image)
                bpy.data.materials.remove(m)
    return len(raw) / 1e6


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    OUT.mkdir(parents=True, exist_ok=True)
    tiles = json.loads((DATA / "tiles.json").read_text())["tiles"]
    # The far world draws the far ground now (blender/build_far_world.py). Of the older far tiles only the skirt beyond it is built.
    tiles = [t for t in tiles if t["name"].startswith("near") or t["name"] == "far_skirt"]
    only = sys.argv[sys.argv.index("--part") + 1] if "--part" in sys.argv else None
    if "--tile" in sys.argv:
        tiles = [t for t in tiles if t["name"] in sys.argv[sys.argv.index("--tile") + 1].split(",")]  # one name, or a comma list
    wall_mats = [material(f"red_ground_wall_{k}", (1, 1, 1), f, repeat=True) for k, f in enumerate(FACADES)]
    paint_mats = [material("street_paint_white", PAINT_WHITE), material("street_paint_yellow", PAINT_YELLOW), material("street_paint_red", PAINT_RED)]
    street_mats = [material(f"red_ground_near_street_{k}", (1, 1, 1), DATA / f"street_{k}.png", repeat=True) for k in ("asphalt", "concrete")]
    roof_mat = roofing()
    crane_mat = material("red_ground_wall_crane", CRANE_WHITE)  # named so export() keeps it between tiles
    from fresh import ground_inputs, require_fresh  # noqa: PLC0415
    for part in [only] if only else sorted({t.get("part") or t["name"][4:] for t in tiles}):
        require_fresh(ground_inputs(part), ROOT / "pipeline" / "red_line_ground.py",
                      f"pipeline/red_line_ground.py --part {part}")
    for t in tiles:
        if t["name"].startswith("near"):
            chained(t["name"])
    total, tris, built = 0.0, 0, 0
    alias = stub_alias()
    for t in tiles:
        near = t["name"].startswith("near")
        part = t.get("part") or (json.loads((DATA / f"{t['name']}.json").read_text())["part"] if near else t["name"][4:])
        if only and part != only:
            continue
        route = {} if part == "west_oakland" else {"route": "red"}  # the Yellow route shares West Oakland
        g = np.load(DATA / f"{t['name']}.npz")
        if t["name"] in SAN_BRUNO and "san_bruno" not in g:
            raise SystemExit(f"{t['name']} has lost the street over San Bruno station: run pipeline/san_bruno_ground.py, then pipeline/ground_chain.sh")
        verts, faces, box, picture = (g["verts"].astype(float), g["faces"], g["box"], DATA / f"{t['name']}.jpg") if near else cut_at_shore(t["name"])
        verts, faces, mouth = with_mouths(t["name"], verts, faces) if near else (verts, faces, None)
        photo = material(f"red_ground_{t['name']}", (1, 1, 1), picture)
        objs = [ground_object(t["name"], verts, faces, box, photo)]
        if near:
            info = json.loads((DATA / f"{t['name']}.json").read_text())
            over_hall = t["name"] in SAN_BRUNO
            if over_hall:
                open_over_hall(objs[0])  # before the street lines, which are dropped where no ground lies under them
            b = blocks(f"{t['name']}_buildings", info["buildings"], wall_mats, roof_mat)
            lines = street_paint(t["name"], objs[0], paint_mats)
            roads = streets(t["name"], street_mats, photo, np.asarray(box, float))
            traced = traced_street(t["name"], street_mats) if over_hall else None
            for o in (roads, traced) if over_hall else ():
                if o:
                    open_over_hall(o)  # they lie on the ground and ran through both end walls
            objs += [o for o in (b, lines, roads, traced, over_hall and san_bruno_railing.build(t["name"], objs[0]), mouth and len(mouth["face_t"]) and mouth_walls(t["name"], mouth)) if o]
            open_over_wells(objs, float(t["s0"]), float(t["s1"]))
            s0, s1 = model_range(part, float(t["s0"]), float(t["s1"]), alias)
            for o in objs:
                o["s0"], o["s1"] = s0, s1
            entry = {"kind": "above_ground", **route, "name": f"Ground, s {t['s0']:.0f} to {t['s1']:.0f}", "s0": s0, "s1": s1}
        else:
            extra = DATA / f"{t['name']}.json"
            c = cranes(json.loads(extra.read_text())["cranes"], crane_mat) if extra.exists() else None
            objs += [c] if c else []
            # This coarse sheet, hidden under the near tiles, rises over the floors of the halls below them.
            open_over_wells(objs[:1], float(t["s0"]), float(t["s1"]), FAR_WELL_WIDER_M)
            s0, s1 = model_range(part, float(t["s0"]), float(t["s1"]), alias)
            entry = {"kind": "terrain", **route, "name": f"Far ground ({part})", "s0": s0, "s1": s1}
        tris += sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs)
        mb = export(objs, t["name"], entry)
        total, built = total + mb, built + 1
        log(f"{t['name']}: {mb:.2f} MB")
        if part == "skirt":
            shared = {k: v for k, v in entry.items() if k != "route"}  # the Yellow route sees the Bay from West Oakland too
            mb = export(water_objects(), "water", {**shared, "name": "The Bay, the ocean and the lakes"})
            total, built = total + mb, built + 1
            log(f"water: {mb:.2f} MB")
    log(f"{built} files, {total:.1f} MB, {tris:,} triangles")


if __name__ == "__main__":
    main()
