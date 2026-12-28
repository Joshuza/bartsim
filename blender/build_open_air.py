"""Build the buildings, trees and poles beside an open-air stretch from its plan, and export one
glTF file per tile of track. The ground, the cut's walls, fences and low growth stay with the
models that already draw them (build_above_ground.py, build_red_ground.py, build_west_oakland.py).

Run headless, one Blender at a time, after pipeline/open_air_lidar.py and open_air_plan.py:
  /Applications/Blender.app/Contents/MacOS/Blender --background \
      --python blender/build_open_air.py -- --stretch glen_park [--tile 500]

Reads  data/open_air/<stretch>/plan_s<a>.json and .npz (see pipeline/open_air_plan.py).
Writes assets/sf/open_air/<stretch>_s<a>.glb and assets/sf/models.d/open_air_<stretch>_s<a>.json
       (with "route" when the stretch is one route's only), one per tile. Inside each file the
       objects carry s0 and s1 in their extras, so the sim shows them only near the train.

What is drawn, by band (pipeline/open_air_data.py):
  near  row houses, houses, apartments and shops of house_fronts.py, a front per storey from one atlas
        (pipeline/house_atlas.py) in each house's own paint; warehouses in plain metal or concrete; the lidar
        roofs and rooftop units in one vertex-coloured mesh (roof colour from the aerial); trees as
        instances of above_ground_trees.py's models; lamp posts and utility poles.
  mid   the same houses on the footprint alone, under a flat or a made-up pitched roof.
        Garages and terminals, near and mid, get open_air_fronts.py's.
Frames: x east, y north, z up (NAVD88 metres), as every model of the line.
"""
from __future__ import annotations

import functools
import json
import math
import os
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import kdtree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import house_fronts as houses  # noqa: E402
import house_yards  # noqa: E402
from house_districts import district  # noqa: E402
import open_air_fronts as fronts  # noqa: E402
import clear_of_tracks as side  # noqa: E402
from crowns_by_walls import LEAVES_UP, Walls, building_walls, landmark_walls, thinned  # noqa: E402
from above_ground_trees import MODEL_H, SCALE_SLACK, build_levels, build_models, kind_of, tree_materials  # noqa: E402
from open_air_drawn import without_landmarks  # noqa: E402
from tree_shapes import FAR_M, REACH, one_each  # noqa: E402
from build_above_ground import TEX, Builder, material, principled  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "open_air"
# Hedges behind the tunnel mouths' railings and trees over the Colma boxes (placed from the
# portal photos in data/reference/portals): x, y, height, radius, species, the mouth they belong to. They stand on the ground as drawn.
MOUTH_BUSHES = DATA / "mouth_bushes.json"
# OPEN_AIR_STAGE=<folder> writes the tiles and their models.d entries there instead, to look at before installing.
STAGE = Path(os.environ["OPEN_AIR_STAGE"]) if os.environ.get("OPEN_AIR_STAGE") else None
OUT = STAGE or ROOT / "assets" / "sf" / "open_air"
MODELS_D = STAGE or ROOT / "assets" / "sf" / "models.d"
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
STREET_TREE_MAX_H = 14.0  # a listed street tree taller than this is a park tree the list happens to touch
# Crown type by species, for crowns the city's street tree list names (first match wins, lower case,
# on San Francisco's common names and Oakland's scientific ones). "street" is the broad rounded crown
# most listed trees have (crape myrtle, magnolia, pear, plane, maple); fern pine is a broadleaf.
CROWN_BY_SPECIES = (
    ("fern pine", "street"), ("podocarpus", "street"), ("round bush", "oak"),
    ("palm", "palm"), ("phoenix", "palm"), ("washingtonia", "palm"), ("syagrus", "palm"),
    ("trachycarpus", "palm"), ("cordyline", "palm"), ("dracaena", "palm"),
    ("eucalyptus", "eucalyptus"), ("corymbia", "eucalyptus"), ("flowering gum", "eucalyptus"), ("blue gum", "eucalyptus"),
    ("cypress", "cypress"), ("cupressus", "cypress"), ("juniper", "cypress"), ("yew", "cypress"), ("taxus", "cypress"),
    ("pine", "pine"), ("pinus", "pine"), ("cedar", "pine"), ("cedrus", "pine"), ("redwood", "pine"),
    ("sequoia", "pine"), ("fir", "pine"), ("pseudotsuga", "pine"), ("spruce", "pine"),
)
# A crown no list names takes its kind from its shape. Beside the Glen Park cut (within FILM_BAND_M
# of the track) that is above_ground_trees.kind_of, set against the film's cypresses, pines and blue
# gums on the verges. Elsewhere the lists near the track are almost all broad street trees (San
# Francisco's near Glen Park: swamp myrtle, strawberry tree, flowering cherry, New Zealand Christmas
# tree; Oakland's within 200 m of the West Oakland track: 80 crape
# myrtle, 30 southern magnolia, 22 pepper tree, 21 callery pear, 16 maple, 13 plane, no pine or
# palm), so a crown is broad unless it is a tall, narrow blue gum or low.
# Low crowns and bushes are small oaks. The lidar's low crowns are 2.6 m wide at the median, and the one shrub model is twice
# as wide as it is high with leaves twice the oak's, so it drew them as round balls of huge leaves.
LOW = "oak"
SHAPE_FROM_FILM = {"glen_park"}
FILM_BAND_M = 40.0  # the verges the film shows either side of the cut
# Which trees stand where no list names them. One kind fills a grove: every GROVE_M square of ground takes one,
# drawn from its stretch's mix, so neighbours match as planted rows and windrows do. ASSUMED from the Cab Cam
# (data/reference): Monterey pine and cypress over round bushes round Daly City and Colma (s -2000, -1500,
# -500); blue gum windrows by the airport (s -14800); oaks and street trees with some pine and
# blue gum along the East Bay (s 33000 to 36500).
GROVE_M = 45.0
TALL_M = 13.0  # crowns this high take the tall mix, the rest the low one
MIXES = {"sfo_roads": ({"pine": 1.0}, {"pine": 1.0}),
         "daly_city": ({"pine": 0.45, "cypress": 0.4, "eucalyptus": 0.15}, {"cypress": 0.3, "pine": 0.15, "oak": 0.35, "street": 0.2}),
         "peninsula": ({"eucalyptus": 0.8, "pine": 0.2}, {"oak": 0.35, "street": 0.45, "pine": 0.1, "cypress": 0.1}),
         "el_cerrito": ({"eucalyptus": 0.8, "oak": 0.1, "pine": 0.1}, {"oak": 0.4, "street": 0.5, "eucalyptus": 0.1}),
         "east_bay": ({"eucalyptus": 0.4, "pine": 0.35, "cypress": 0.05, "oak": 0.2}, {"oak": 0.4, "street": 0.5, "pine": 0.1})}
# Pointed conifers in rows between the airport's roads, over the ramp from the platform (Wikimedia Commons, Milbrae-bound train at SFO
# station, October 2021, Pi.1415926535, CC BY-SA 4.0: looked at, not used). No list names them; the pine is the nearest crown.
SFO_ROADS_S = -15500.0  # tiles that start here or farther south
DALY_CITY_S = (-6000.0, 800.0)
EL_CERRITO_S = (36500.0, 38500.0)  # grey-green gums over the right rail in the Cab Cam at s 36500, 37000, 38000, 38500 and 39000
# Where crowns stand close together the Cab Cam shows no bare trunks: bushes fill the ground under them. A crown
# at least UNDER_MIN_H tall with UNDER_MATES others within UNDER_NEAR_M gets one at its foot, if it is UNDER_CLEAR_M
# clear of the track. ASSUMED: street trees named on a city's list stand in pavement and get none.
UNDER_MIN_H, UNDER_MATES, UNDER_NEAR_M, UNDER_TRACK_M, UNDER_CLEAR_M = 6.0, 2, 9.0, 60.0, 4.0
# The bush stands beside the trunk, and some trees have none: one on every trunk looked like trees in pots. ASSUMED: the
# share without, and how far out it stands in its own radii past the trunk.
UNDER_NONE, UNDER_OUT, UNDER_TRUNK_M, UNDER_TRIES = 0.35, (0.8, 1.5), 0.4, 8
UNDER_REACH = 0.6  # its leaves reach this share of its height to each side, and none hangs over a street, sidewalk or freeway
STREET_LEAST_M = 4.4  # ASSUMED: tall enough that its leaves clear the paving
STREET_SLIM = 0.4  # ASSUMED: a small tree in a sidewalk is kept this narrow for its height, so people can pass
KERB_M, KERB_LOOK_M, KERB_CLEAR_M, KERB_LEAST_M = 0.6, 4.0, 15.0, 5.0  # ASSUMED: its trunk this far behind the kerb, when a road is this near; nearer a track only beyond the third, and never within the last
ROADS = ("road", "traced_road")
HARD_GROUND = DATA / "hard_ground.npz"
STREET_PARTS = ("road", "walk", "kerb", "traced_road", "traced_walk", "traced_kerb")  # traced: San Bruno's, from the aerial
UNDER_AGAIN = ((4062.8, -14984.1), (12261.7, 17986.4))  # drawn again: these laid their leaves in the plane of a street tree's, which flickers
RED_LINES = ("centerline_red.json", "centerline_red_toward_millbrae.json", "centerline_red_millbrae.json")
UNDER_ROOF_M = 1.5  # covered_track has a point every 2 m, so a rail point this near one is under a roof
TRAIN_HALF_M = 2.3  # half the trains' width and some room, from the track's centre
LOW_SPRIGS_M = 1.0  # a round bush's lowest twigs hang this far below where its leaves start
BANK_BUSH, OVER_BUSH_M = "round bush", 0.6  # one on the bank over a wall may lean out over the trains, to this near the track's middle
HANGS_M, ON_ROOF_M = 0.6, 2.0  # a wide pine's branches hang up to 0.45 m below its foot; the crown a tree this near a tunnel's roof may have
CARRIED = 0.001  # the size of a model that only rides along for the sim to use far off
WEED_CLEAR_M = 2.6  # weeds stand at least this far from the middle of any track
UNDER_FAR_M = 12.0  # bushes farther out than this take the far model: they stand in the trees' shade
# Poles: a galvanised steel street light with a davit arm (San Francisco and Peninsula cobra heads)
# and a wooden utility pole with a crossarm; both ASSUMED in their details, measured in height by the lidar.
LAMP_H, POLE_H = 9.0, 12.0
LAMP_ARM_M, CROSSARM_M = 1.8, 2.4
# Over covered track nothing may go lower than the box's roof: the ground there is 0.1 to 1 m thick, and a
# tall tree's root came out of the ceiling over the cab (s 735). Within BOX_HALF_M of a covered
# track's centre a tree or pole is lifted until its foot rests BOX_ROOF_UP_M over the rail.
BOX_HALF_M, BOX_ROOF_UP_M = 3.5, 4.55  # the kit's box: 2.75 m to its far wall, ceiling 4.45 m up (tunnel_common.BOX_LEFT, BOX_TOP)
# Glen Park's portal stands at s 768.1 in the film, and the tunnel kit and the cut are built to it
# (tunnel_layout.TWIN_BOX). OpenStreetMap's tunnel runs on to 789.4, so the plan grew trees on a roof that is not
# there: nothing is planted in the cut between, from its right wall to 9 m left (the far track and its wall).
# Millbrae's platforms and tracks are bare too: the lidar's crowns there are the station's lamps.
# North of Daly City station both films (the Cab Cam at 118 s, Tunnel Vision at 967 s) look across an open verge at the
# houses, where the lidar of 2018 has 20 m crowns. At SFO they show no tree, and the crowns there are the lidar's
# reading of lamps, canopies and the AirTrain.
BARE = (("centerline_red.json", (768.1, 789.44), (-2.5, 9.0)), ("centerline_red.json", (-2220.0, -2000.0), (-25.0, -2.5)),
        ("centerline_red.json", (-15500.0, -14850.0), (-60.0, 60.0)), ("centerline_red.json", (-15648.0, -15500.0), (-60.0, 35.0)), ("centerline_red.json", (-14850.0, -14550.0), (-20.0, 20.0)),
        ("centerline_red_millbrae.json", (-18585.0, -18365.0), (-20.5, 10.0)),
        ("centerline_red.json", (-2405.0, -2311.0), (-42.0, -4.0)),  # Daly City's bus loop, planted by hand below
        ("centerline_red.json", (-876.0, -762.0), (-37.0, -4.0)))  # the roofs of build_lineside_west.py
# The trees round that loop, and Colma's bushes: (s, metres left, height, radius, species). Places and sizes from the lidar's surface; the Cab Cam
# and the film show single trees on bare trunks, with the car park and the houses in view between them, and one conifer.
PLANTED = ("centerline_red.json", (
    (-2352.0, -20.5, 4.4, 2.5, "street tree"), (-2341.5, -22.0, 6.4, 2.7, "street tree"), (-2338.0, -16.2, 6.4, 2.2, "street tree"),
    (-2330.0, -15.6, 7.2, 2.8, "street tree"), (-2319.0, -11.5, 5.4, 2.9, "street tree"), (-2386.5, -27.0, 7.0, 2.6, "street tree"),
    (-2382.5, -33.0, 9.2, 3.0, "pine"),
    # Dense round bushes along the bus shelter behind the wall beside our track at Colma. Tops and widths from the lidar's surface;
    # the photo of the station's emergency stairs of July 2023 (Commons) and the Cab Cam show them leaning over the wall.
    # A sixth number is the foot over our rail, just under the wall's coping: the ground as drawn sags behind the wall.
    (-5129.3, -3.9, 4.8, 2.6, "round bush", 3.1), (-5118.8, -3.9, 4.4, 2.2, "round bush", 3.5), (-5109.7, -3.9, 4.7, 3.0, "round bush", 3.8),
    (-5098.1, -3.8, 5.2, 2.9, "round bush", 4.1), (-5087.1, -3.6, 3.4, 2.1, "round bush", 4.6), (-5076.4, -3.6, 5.5, 2.9, "round bush", 5.1),
    (-5064.6, -3.7, 5.7, 2.8, "round bush", 5.7), (-5060.0, -3.7, 6.1, 3.4, "round bush", 5.9), (-5009.3, -3.8, 4.1, 2.3, "round bush", 7.3),
    (-5001.7, -3.8, 4.6, 2.0, "round bush", 7.5), (-4991.9, -3.8, 3.9, 2.1, "round bush", 7.9), (-4980.5, -3.9, 3.3, 2.0, "round bush", 8.3),
    (-4969.8, -3.9, 3.4, 1.9, "round bush", 8.7), (-4960.0, -3.9, 2.9, 1.6, "round bush", 8.9), (-4949.3, -3.9, 3.4, 2.1, "round bush", 9.2),
    (-4937.6, -3.9, 3.9, 2.2, "round bush", 9.5), (-4927.4, -5.0, 6.0, 2.7, "round bush"),
    (-5093.5, -9.2, 4.6, 2.0, "round bush"), (-4996.7, -9.2, 5.3, 2.6, "round bush"), (-4968.6, -9.1, 4.6, 2.0, "round bush")))
# Beside the viaduct before Daly City one tall tree, and a wire over the road, lent their height to the low crowns round them.
# The lidar inside those crowns is 4 to 11 m over the ground, and the Cab Cam shows them low: (line, s, metres left, tallest).
LOW_CROWNS = (("centerline_red.json", (-3045.0, -3023.0), (-10.0, -7.0), 7.0), ("centerline_red.json", (-3021.4, -2955.0), (-10.0, -7.0), 7.0),
              ("centerline_red.json", (-3045.0, -2955.0), (-45.0, -30.0), 11.0))


def log(*a: object) -> None:
    print("[open_air]", *a, flush=True)


def arg(name: str, default: str | None = None) -> str | None:
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


# Roof colours come from the aerial photo, which is lit already; as albedo they came out about as bright as
# the sky from the aerial deck, and El Cerrito Plaza's 8,300 m2 roof beside the line read as a pale void
# (sweep 2, southbound s 4492). They take the gain the painted ground takes off the same NAIP photos
# (pipeline/open_air_ground.py FAR_GAIN: the painted ground's mean over the aerial's, 65 red tiles).
ROOF_GAIN = np.array([0.647, 0.647, 0.623], np.float32)


# ------------------------------------------------------------------ materials

def painted(name: str, image: Path, rough: float) -> bpy.types.Material:
    """A picture drawn near white (the house atlas, the roofing), multiplied by the corner colours."""
    mat = material(name, image=image, rough=rough)
    nt = mat.node_tree
    tex = next(n for n in nt.nodes if n.type == "TEX_IMAGE")
    shade, mix = nt.nodes.new("ShaderNodeVertexColor"), nt.nodes.new("ShaderNodeMix")
    shade.layer_name = "Col"
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    nt.links.new(tex.outputs["Color"], mix.inputs[6])
    nt.links.new(shade.outputs["Color"], mix.inputs[7])
    nt.links.new(mix.outputs[2], principled(mat).inputs["Base Color"])
    return mat


class Mats:
    def __init__(self) -> None:
        self.plaster = material("oa_plaster", image=TEX / "plaster.jpg", rough=0.9)
        self.coloured = painted("oa_coloured", TEX / "roof_grain.jpg", 0.9)
        self.houses = painted("oa_facade_house", TEX / "house_atlas.jpg", 0.88)
        # Garages and terminals (open_air_fronts.py). Glass takes most of its look from the sky it reflects.
        self.opening = material("oa_deck_opening", colour=(0.035, 0.035, 0.035), rough=1.0)
        self.deck = material("oa_plaster_deck", image=TEX / "plaster.jpg", rough=0.9)
        self.glass = material("oa_glass", colour=(0.06, 0.09, 0.105), rough=0.12)
        self.panel = material("oa_facade_panel", colour=(0.5, 0.51, 0.52), rough=0.5)
        self.steel = material("oa_pole_steel", colour=(0.42, 0.43, 0.42), rough=0.55, metal=0.6)
        self.wood = material("oa_pole_wood", colour=(0.20, 0.14, 0.09), rough=0.9)
        self.lamp_glass = material("oa_lamp_glass", colour=(0.75, 0.74, 0.68), rough=0.3)


# ------------------------------------------------------------------ buildings

def set_in(ring: np.ndarray) -> np.ndarray:
    """A ring drawn half of houses.UNIT_IN_M in from its outline. A garage often shares a wall line with the house beside
    it, and its rooftop storeys have plain walls UNIT_IN_M in: two walls in one plane flicker."""
    way = np.roll(ring, -1, axis=0) - ring
    out = np.column_stack([way[:, 1], -way[:, 0]]) / np.maximum(np.hypot(*way.T), 1e-6)[:, None]  # the side fronts.front faces
    last = np.roll(out, 1, axis=0)
    return ring - houses.UNIT_IN_M / 2 * (out + last) / np.maximum(1 + (out * last).sum(1), 0.5)[:, None]


def walls(b: Builder, bl: dict, mats: Mats) -> None:
    """The near walls house_fronts.py leaves out: garages and terminals."""
    if bl.get("face") not in ("deck", "glass"):
        return
    for ring in [np.array(bl["outline"])] + [np.array(h) for h in bl["holes"]]:
        ring = set_in(ring)
        for p, q in zip(ring, np.roll(ring, -1, axis=0)):
            if float(np.hypot(*(q - p))) >= 0.2:
                fronts.front(b, p, q, bl["base"], bl["eave"], bl["storeys"], bl["face"], mats, bl["d_track"] < fronts.FINE_M)


def big_fronts(b: Builder, tris: np.ndarray, owner: np.ndarray, rows: list[dict], mats: Mats) -> None:
    """Draw the mid garages' and terminals' walls on the outlines of their plain ones (tris)."""
    for k in np.unique(owner):
        bl = rows[k]
        if bl["band"] != "mid" or bl.get("face") not in ("deck", "glass"):
            continue
        for ring in houses.wall_rings(tris[owner == k]):
            ring = set_in(ring)
            for p, q in zip(ring, np.roll(ring, -1, axis=0)):
                fronts.front(b, p, q, bl["base"], bl["top"], bl["storeys"], bl["face"], mats, bl["d_track"] < fronts.FINE_M)


def painted_mesh(name: str, faces: list, rgb: np.ndarray, mat: bpy.types.Material, uv: list | None = None) -> bpy.types.Object | None:
    """Faces (each an (n, 3) of corners) with one sRGB colour each, as one mesh with a corner colour attribute."""
    if not len(faces):
        return None
    mesh = bpy.data.meshes.new(name)
    sizes = np.array([len(f) for f in faces])
    ends = np.cumsum(sizes)
    mesh.from_pydata(np.concatenate(faces).tolist(), [], [list(range(e - n, e)) for e, n in zip(ends.tolist(), sizes.tolist())])
    mesh.materials.append(mat)
    if uv is not None:
        mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", np.concatenate(uv).astype(np.float32).ravel())
    col = mesh.color_attributes.new("Col", "BYTE_COLOR", "CORNER")
    lin = (np.asarray(rgb, np.float32) / 255.0) ** 2.2  # the attribute holds linear values; glTF COLOR_0 is linear
    col.data.foreach_set("color", np.repeat(np.column_stack([lin, np.ones(len(lin), np.float32)]), sizes, axis=0).ravel())
    mesh.validate(clean_customdata=False)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


# ------------------------------------------------------------------ trees and poles

def crown_of_species(species: str) -> str:
    name = species.lower()
    return next((kind for word, kind in CROWN_BY_SPECIES if word in name), "street")


def stretch_mix(stretch: str, s0: float) -> str:
    if stretch == "glen_park" or (stretch == "red_south" and DALY_CITY_S[0] <= s0 <= DALY_CITY_S[1]):
        return "daly_city"
    if stretch == "red_north" and EL_CERRITO_S[0] <= s0 <= EL_CERRITO_S[1]:
        return "el_cerrito"
    if stretch == "red_south" and s0 <= SFO_ROADS_S:
        return "sfo_roads"
    return "peninsula" if stretch in ("red_south", "red_millbrae") else "east_bay"


def tree_kind(t: dict, stretch: str, s0: float = 0.0) -> str:
    """The crown type: from the listed species where there is one (a broad street tree only below
    STREET_TREE_MAX_H), else from the crown's shape beside the Glen Park cut (SHAPE_FROM_FILM), else from its
    grove (MIXES)."""
    if t["species"] and t["species"] != "hedge":  # what grew along the track by itself (verge_growth.py) is a mix, as a grove is
        kind = crown_of_species(t["species"])
        if kind != "street" or t["height"] < STREET_TREE_MAX_H:
            return kind
    shaped = kind_of(t["height"], t["radius"])
    if shaped == "shrub":
        return LOW
    if stretch in SHAPE_FROM_FILM and t.get("d_track", 0.0) <= FILM_BAND_M:
        return shaped
    mix = MIXES[stretch_mix(stretch, s0)][t["height"] < TALL_M]
    grove = np.random.default_rng([int(v // GROVE_M) + 100_000 for v in (t["x"], t["y"])])
    return str(grove.choice(list(mix), p=list(mix.values())))


def place(parent: bpy.types.Object, meshes, xyz, yaw: float, scale) -> None:
    for mesh in meshes:
        obj = bpy.data.objects.new(f"{mesh.name}.{parent.name}.{len(parent.children)}", mesh)
        obj.location, obj.rotation_euler, obj.scale = xyz, (0.0, 0.0, yaw), scale
        obj.parent = parent
        bpy.context.scene.collection.objects.link(obj)


def covered_track() -> np.ndarray:
    """(x, y, rail height) every 2 m of the Red Line's covered track: ours, the other one and the Millbrae leg."""
    out, covers = [], []
    for n, s_col in (("red", 0), ("red_other", 4), ("red_millbrae", 0)):  # the other track carries our s in column 4
        d = json.loads((ROOT / "assets" / "sf" / f"centerline_{n}.json").read_text())
        pts = np.array(d["points"], float)
        if n != "red_other":
            covers = [(g["s0"], g["s1"]) for g in d["segments"] if g["kind"] == "tunnel"]
        s = pts[:, s_col]
        out.append(pts[np.any([(s >= a) & (s <= b) for a, b in covers], axis=0), 1:4])
    return np.vstack(out)


def along(name: str, x: float, y: float) -> tuple[float, float]:
    """Where a point lies by a line: s, and metres left of it."""
    pts = line_points(name)
    i = int(np.clip(np.hypot(pts[:, 1] - x, pts[:, 2] - y).argmin(), 1, len(pts) - 2))
    tx, ty = pts[i + 1, 1:3] - pts[i - 1, 1:3]
    return float(pts[i, 0]), (tx * (y - pts[i, 2]) - ty * (x - pts[i, 1])) / math.hypot(tx, ty)


def on_bare(x: float, y: float) -> bool:
    """Whether a point lies where nothing grows though the plan has crowns there (BARE)."""
    for name, (s0, s1), (l0, l1) in BARE:
        s, left = along(name, x, y)
        if s0 <= s <= s1 and l0 < left < l1:
            return True
    return False


def lowered(t: dict) -> dict:
    """A tree no taller than what the lidar has inside its crown (LOW_CROWNS)."""
    for name, (s0, s1), (l0, l1), tallest in LOW_CROWNS:
        s, left = along(name, t["x"], t["y"])
        if t["height"] > tallest and s0 <= s <= s1 and l0 < left < l1:
            return {**t, "height": tallest}
    return t


def planted(s0: float, s1: float) -> list[dict]:
    """The trees placed by hand (PLANTED) that stand between s0 and s1, on the ground as it is drawn."""
    name, rows = PLANTED
    pts, out = line_points(name), []
    for s, left, height, radius, species, *foot in rows:
        if not s0 <= s < s1:
            continue
        x, y = (np.interp(s, pts[:, 0], pts[:, k]) for k in (1, 2))
        tx, ty = (np.interp(s + 1, pts[:, 0], pts[:, k]) - np.interp(s - 1, pts[:, 0], pts[:, k]) for k in (1, 2))
        n = math.hypot(tx, ty)
        x, y = float(x - left * ty / n), float(y + left * tx / n)
        out.append({"x": x, "y": y, "ground": rail_by(x, y) + foot[0] if foot else side.ground_at(x, y), "height": height, "radius": radius, "species": species,
                    "d_track": to_rails(x, y)})
    return out


def rail_by(x: float, y: float) -> float:
    """The rail's height on the Red track nearest a point."""
    rails = np.vstack([line_points(n)[:, 1:4] for n in RED_LINES])
    return float(rails[np.hypot(rails[:, 0] - x, rails[:, 1] - y).argmin(), 2])


def mouth_bushes(route: str, s0: float, s1: float) -> list[dict]:
    """The hedges and trees of MOUTH_BUSHES that stand between s0 and s1 along the main line, on the ground as it is drawn."""
    if route != "red" or not MOUTH_BUSHES.exists():
        return []
    pts, out = line_points("centerline_red.json"), []
    for r in json.loads(MOUTH_BUSHES.read_text()):
        s = float(pts[np.argmin(np.hypot(pts[:, 1] - r["x"], pts[:, 2] - r["y"])), 0])
        z = side.ground_at(r["x"], r["y"]) if s0 <= s < s1 else None
        if z is not None:
            out.append({"x": r["x"], "y": r["y"], "ground": z, "height": r["height"], "radius": r["radius"], "species": r["species"],
                        "d_track": to_rails(r["x"], r["y"])})
    return out


def to_rails(x: float, y: float) -> float:
    """How far a point is from the nearest Red track, either way."""
    return min(side.distance(line_points(n)[:, 1:3], x, y) for n in RED_LINES)


@functools.cache
def rails_and_roofs() -> np.ndarray:
    """(x, y, what a tree's foot must stand over to be clear of the trains) along the Red tracks: the box's roof, or nothing at all in the open."""
    rails = np.vstack([line_points(n)[:, 1:4] for n in RED_LINES])
    roofed = kdtree.KDTree(len(covered_track()))
    for i, p in enumerate(covered_track()):
        roofed.insert((p[0], p[1], 0.0), i)
    roofed.balance()
    under = np.array([roofed.find((x, y, 0.0))[2] <= UNDER_ROOF_M for x, y, _ in rails])
    return np.column_stack([rails[:, :2], np.where(under, rails[:, 2] + BOX_ROOF_UP_M, np.inf)])


@functools.cache
def line_points(name: str) -> np.ndarray:
    return np.array(json.loads((ROOT / "assets" / "sf" / name).read_text())["points"], float)


BRIDGE_M = 4.0


def foot_height(covered: np.ndarray, x: float, y: float, ground: float, root: float) -> float:
    """The height something with a root this deep stands at: ground, or higher over a box (BOX_HALF_M)."""
    over = covered[np.hypot(covered[:, 0] - x, covered[:, 1] - y) < BOX_HALF_M]
    return max(ground, float(over[:, 2].max()) + BOX_ROOF_UP_M + root) if len(over) else ground


def off_the_roads(trees: list[dict], moved: dict) -> list[dict]:
    """The planned trees on the ground as it is drawn, and off the roads (pipeline/verge_growth.py)."""
    out = []
    for t in trees:
        to = moved.get(f"{t['x']} {t['y']}", (t["x"], t["y"], t["ground"]))
        if to is not None:  # a fourth number is a new height: a tree lifted onto a wall keeps its top where it was
            out.append({**t, "x": to[0], "y": to[1], "ground": to[2], "height": to[3] if len(to) > 3 else t["height"]})
    return out


def growth(stretch: str, a: float) -> dict:
    """The weeds, shrubs and trees the lidar's crowns leave out on the tile's verges, and the crowns that stood on roads (pipeline/verge_growth.py)."""
    path = DATA / "ground" / f"{'glen_park' if stretch == 'glen_park' else 'near'}_s{a:.0f}_growth.json"
    if not path.exists():
        raise SystemExit(f"{path.name} is missing: run pipeline/verge_growth.py first")
    streets = ROOT / "data" / "red_line" / "ground" / f"near_s{a:.0f}_streets.npz"  # growth keeps off them
    if stretch != "glen_park" and streets.exists() and path.stat().st_mtime < streets.stat().st_mtime:
        raise SystemExit(f"{path.name} is older than {streets.name}: run sh pipeline/ground_chain.sh first")
    return json.loads(path.read_text())


def on_ground(t: dict) -> dict:
    """A tree set out from a wall (crowns_by_walls.py) stands on the ground where it is now."""
    z = side.ground_at(t["x"], t["y"]) if t.pop("moved", False) else None
    return t if z is None else {**t, "ground": z}


# Tiles whose first draw of turns laid two crowns' leaves in one plane, which flickers: another seed.
RESEED = {26000: 1_000_000, 31500: 1_000_000, 35000: 3_000_000, -4500: 1_000_000}


@functools.cache
def deck_points() -> np.ndarray:
    """(x, y, z, half width) every metre or two along the middle of every raised road (pipeline/open_air_freeway.py)."""
    out = []
    for p in sorted(DATA.glob("*/freeway.json")):
        for c in json.loads(p.read_text())["carriageways"]:
            q = np.array([k[:3] for k in c["points"]], float)
            if c["bridge"] and len(q) > 1:
                far = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(q[:, :2], axis=0).T))])
                at = np.linspace(0, far[-1], max(2, math.ceil(far[-1] / 1.5)))
                out.append(np.column_stack([*(np.interp(at, far, q[:, k]) for k in range(3)), np.full(len(at), c["width"] / 2)]))
    return np.vstack(out)


def beside_deck(x: float, y: float, foot: float, top: float, decks: np.ndarray) -> float:
    """How far a trunk is from the nearest road deck its crown stands as high as: no crown grows through one."""
    same = decks[(decks[:, 2] > foot - 1.5) & (decks[:, 2] < top - 0.5)]
    return float((np.hypot(same[:, 0] - x, same[:, 1] - y) - same[:, 3]).min()) if len(same) else math.inf


def crowns(plan: dict, aspects: dict[str, list[float]], roots: dict, seed: int, covered: np.ndarray) -> list[tuple]:
    """(model key, place, yaw, scale) of every tree in a tile: the model nearest a crown's shape scaled to it, and
    bushes under the groves (UNDER_MIN_H). Trees past FAR_M take the far models."""
    rng = np.random.default_rng(seed)
    out = []
    grown = growth(plan["stretch"], plan["tile"])
    standing = [t for t in off_the_roads(plan["trees"], grown["moved"]) + [{**b, "ours": True} for b in grown["shrubs"] + house_yards.bushes(DATA / plan["stretch"], plan["tile"], side.ground_at)] if not on_bare(t["x"], t["y"])]
    standing += planted(plan["s0"], plan["s1"]) if plan["stretch"] == "red_south" else []
    standing += mouth_bushes(plan["route"], plan["s0"], plan["s1"])
    walls = Walls(building_walls() + landmark_walls())

    def beside(t: dict) -> dict | None:
        """Kept out of the walls with its branches' whole reach."""
        c = thinned({**t, "radius": t["radius"] * REACH}, walls)
        return c and on_ground({**c, "radius": c["radius"] / REACH})

    set_out = [c for t in standing if (c := beside(t))]
    standing = [lowered(c) for t in set_out if (c := side.cleared(t, side.TRUNK_M))]
    standing = one_each([c for t in standing if (c := beside(t))], SCALE_SLACK)  # again: what clears the track may bring one back to a wall
    at = np.array([(t["x"], t["y"]) for t in standing]).reshape(-1, 2)
    streets, walks, roads = paved(at), paved(at, street_paving()), paved(at, street_paving(ROADS))
    feet = np.array([(t["x"], t["y"], t["ground"]) for t in standing]).reshape(-1, 3)

    def add(kind: str, t: dict, height: float, radius: float, near_m: float = FAR_M) -> None:
        kind += "_far" * (t.get("d_track", 0.0) > near_m)
        aspect = min(aspects[kind], key=lambda a: abs(math.log(height / radius / a)))
        sz = height / MODEL_H
        sxy = float(np.clip(radius / (MODEL_H / aspect), sz / SCALE_SLACK, sz * SCALE_SLACK))
        # A thin crown is widened to its model's shape, but no crown reaches into the trains of any of the lines.
        # A tree that stands on a tunnel's roof has no trains to keep clear of: those were squeezed as thin as pencils.
        foot = foot_height(covered, t["x"], t["y"], t["ground"], roots[(kind, aspect)] * sz)
        rails = rails_and_roofs()
        away = np.hypot(*(rails[:, :2] - (t["x"], t["y"])).T)
        leaves, half = foot, TRAIN_HALF_M
        if t["species"] == BANK_BUSH:
            leaves = foot + LEAVES_UP * height
            half = OVER_BUSH_M if leaves > rail_by(t["x"], t["y"]) + side.OVER_TRAIN_M + LOW_SPRIGS_M else TRAIN_HALF_M
        room = max(float(away[rails[:, 2] > foot].min()) - half, 0.5) / REACH
        if len(low := away[(rails[:, 2] <= foot) & (rails[:, 2] > foot - HANGS_M)]):  # branches hang below its foot, through the ceiling
            room = min(room, max(float(low.min()) - TRAIN_HALF_M, ON_ROOF_M) / REACH)
        room = min(room, max(side.distance(side.in_the_way(side.side_rails(), leaves, foot + height), t["x"], t["y"]) - TRAIN_HALF_M - side.WALK_M, 0.5) / REACH)
        room = min(room, t.get("room", np.inf) / REACH)  # and none grows through a wall
        room = min(room, max(beside_deck(t["x"], t["y"], foot, foot + height, deck_points()), 0.5) / REACH)
        sxy = min(sxy, room / (MODEL_H / aspect))
        out.append(((kind, aspect), (t["x"], t["y"], foot), rng.uniform(0, 2 * math.pi), (sxy, sxy, sz)))

    for t, xy in zip(standing, at):
        kind, height, radius = tree_kind(t, plan["stretch"], plan["s0"]), t["height"], t["radius"]
        if kind == LOW and height < STREET_LEAST_M and off_paved(walks, *xy) == 0.0:  # leaves down to the paving filled the sidewalks
            to = kerbside(*xy, roads)
            if t.get("ours") or to is None or to_rails(*to) < max(min(to_rails(*xy), KERB_CLEAR_M), KERB_LEAST_M):  # never nearer a track than it was
                rng.uniform(size=2)  # its two turns, so the trees after it keep theirs
                continue
            kind, height, radius = "street", STREET_LEAST_M, STREET_SLIM * STREET_LEAST_M
            t = beside(on_ground({**t, "x": to[0], "y": to[1], "moved": True})) or t
        add(kind, t, height, radius)
        away = t.get("d_track", 0.0)
        bush = rng.uniform(1.6, 3.2)  # its height; half as wide again as high
        if (t["height"] >= UNDER_MIN_H and not t["species"] and bush + UNDER_CLEAR_M < away < UNDER_TRACK_M
                and (np.hypot(*(at - xy).T) < UNDER_NEAR_M).sum() > UNDER_MATES):
            low = beside_trunk(t, bush, feet, streets)
            room = walls.room(np.array([low["x"], low["y"]]), bush, low["ground"])[0] if low else 0.0  # its own: the tree over it may stand clear of a low roof
            if room > 0.5:
                add(LOW, {**low, "room": room}, bush, 0.75 * bush, UNDER_FAR_M)
            elif walls.room(xy, bush, t["ground"])[0] > 0.5:
                rng.uniform()  # the turn a bush on the trunk took, so the trees after it keep theirs
    for x, y, z, tall in grown["weeds"]:
        if to_rails(x, y) > WEED_CLEAR_M and side.distance(side.in_the_way(side.side_rails(), z, z + tall), x, y) > WEED_CLEAR_M and not on_bare(x, y):
            wide = tall * rng.uniform(0.9, 1.6)
            weed = (("weeds", 1.0), (x, y, z), rng.uniform(0, 2 * math.pi), (wide, wide, tall))
            if walls.room(np.array([x, y]), 2 * wide, z)[0] > 0.5 * wide:  # none grows in a building
                out.append(weed)
    return out


@functools.cache
def all_paved() -> np.ndarray:
    """The corners, seen from above, of every street and sidewalk drawn along the line, and of the car parks, freeways and Glen Park's streets."""
    return np.concatenate([np.load(HARD_GROUND)["tris"], street_paving()]).astype(float)  # pipeline/hard_ground.py


@functools.cache
def street_paving(parts: tuple = STREET_PARTS) -> np.ndarray:
    """The streets and sidewalks alone, which lie on the ground: a freeway among the rest may be a deck with shrubs under it."""
    out = []
    for path in sorted((ROOT / "data" / "red_line" / "ground").glob("near_s*_streets.npz")):
        d = np.load(path)
        out += [d[f"{k}_v"][d[f"{k}_t"]][..., :2] for k in parts if f"{k}_t" in d and len(d[f"{k}_t"])]
    return np.concatenate(out).astype(float)


def kerbside(x: float, y: float, roads: np.ndarray) -> tuple[float, float] | None:
    """Where a small tree in a sidewalk stands: KERB_M behind the edge of the road, out of the way of people. None in the
    road itself; where no road is near, as on a path, it stays."""
    here, best = np.array([x, y]), None
    for side_from, side_to in ((roads[:, k], roads[:, (k + 1) % 3]) for k in range(3)):
        along = side_to - side_from
        part = np.clip(((here - side_from) * along).sum(1) / np.maximum((along * along).sum(1), 1e-12), 0.0, 1.0)
        near = side_from + part[:, None] * along
        k = int(np.hypot(*(near - here).T).argmin()) if len(near) else None
        if k is not None and (best is None or math.dist(near[k], here) < math.dist(best, here)):
            best = near[k]
    gap = off_paved(roads, x, y)
    if gap == 0.0:
        return None
    if best is None or gap > KERB_LOOK_M:
        return x, y
    return tuple(float(v) for v in best + (here - best) * (KERB_M / gap))


def paved(at: np.ndarray, tris: np.ndarray | None = None) -> np.ndarray:
    """The hard ground near these points. A street may be in the next tile's file, so the points say where, not the tile."""
    if not len(at):
        return np.zeros((0, 3, 2))
    tris = all_paved() if tris is None else tris
    return tris[((tris.max(1) > at[:, :2].min(0) - UNDER_NEAR_M) & (tris.min(1) < at[:, :2].max(0) + UNDER_NEAR_M)).all(1)]


def off_paved(tris: np.ndarray, x: float, y: float) -> float:
    """How far a point is from the nearest of the triangles, 0 inside one."""
    if not len(tris):
        return math.inf
    d = (x, y) - tris
    along = np.roll(tris, -1, axis=1) - tris
    turn = along[..., 0] * d[..., 1] - along[..., 1] * d[..., 0]
    if ((turn >= 0).all(1) | (turn <= 0).all(1)).any():
        return 0.0
    part = np.clip((along * d).sum(2) / np.maximum((along * along).sum(2), 1e-12), 0.0, 1.0)
    return float(np.linalg.norm(d - part[..., None] * along, axis=2).min())


def slope_at(feet: np.ndarray, x: float, y: float) -> float:
    """The ground's height off the near ground's grid (Glen Park's canyon): the plane through the nearest trees' feet, within their heights."""
    near = feet[np.argsort(np.hypot(*(feet[:, :2] - (x, y)).T))[:6]]
    plane = np.linalg.lstsq(np.c_[near[:, :2] - (x, y), np.ones(len(near))], near[:, 2], rcond=None)[0]
    return float(np.clip(plane[2], near[:, 2].min(), near[:, 2].max()))


def beside_trunk(t: dict, bush: float, at: np.ndarray, streets: np.ndarray) -> dict | None:
    """Where the bush under a tree stands, or None. Its own dice, so that the other trees of the tile stay as they were."""
    rng = np.random.default_rng([abs(round(t["x"] * 100)), abs(round(t["y"] * 100)), sum(math.dist((t["x"], t["y"]), p) < 6 for p in UNDER_AGAIN)])
    if rng.random() < UNDER_NONE:
        return None
    for _ in range(UNDER_TRIES):
        turn, out = rng.uniform(0, 2 * math.pi), UNDER_TRUNK_M + 0.75 * bush * rng.uniform(*UNDER_OUT)
        x, y = t["x"] + out * math.cos(turn), t["y"] + out * math.sin(turn)
        z = side.ground_at(x, y)
        z = slope_at(at, x, y) if z is None else z
        if (t.get("d_track", 0.0) - out > bush + UNDER_CLEAR_M and not on_bare(x, y) and off_paved(streets, x, y) > UNDER_REACH * bush
                and np.hypot(*(at[:, :2] - (x, y)).T).min() > UNDER_TRUNK_M + 0.5 * bush):
            return {**t, "x": x, "y": y, "ground": z}
    return None


def trees(name: str, plan: dict, models: dict, mats: dict, seed: int, covered: np.ndarray) -> bpy.types.Object:
    """One instance per crown (crowns)."""
    parent = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(parent)
    aspects = {}
    for kind, aspect in models:
        aspects.setdefault(kind, []).append(aspect)
    roots = {key: -min(v.co.z for v in meshes[0].vertices) for key, meshes in models.items()}
    placed = crowns(plan, aspects, roots, seed, covered)
    for key, xyz, yaw, scale in placed:
        place(parent, models[key], xyz, yaw, scale)
    if placed:  # each lighter model once, too small to see: the file must use a model to hold it (treeLevels.js hides these)
        for mesh in build_levels(mats, {key for key, *_ in placed}):
            place(parent, (mesh,), placed[0][1], 0.0, (CARRIED,) * 3)
    return parent


def tube(bm, a, b, r: float, sides: int = 8) -> None:
    a, b = np.asarray(a, float), np.asarray(b, float)
    axis = (b - a) / np.linalg.norm(b - a)
    u = np.cross(axis, [0, 0, 1.0] if abs(axis[2]) < 0.9 else [1.0, 0, 0])
    u /= np.linalg.norm(u)
    v = np.cross(axis, u)
    rings = [[bm.verts.new(c + r * (math.cos(t) * u + math.sin(t) * v)) for t in np.linspace(0, 2 * math.pi, sides, endpoint=False)] for c in (a, b)]
    for i in range(sides):
        j = (i + 1) % sides
        bm.faces.new([rings[0][i], rings[0][j], rings[1][j], rings[1][i]])
    bm.faces.new(rings[1])


def pole_models(mats: Mats) -> dict:
    """A street light (pole, arm toward +x, head) LAMP_H tall and a utility pole with its
    crossarm POLE_H tall; placed with the arm turned toward the street."""
    out = {}
    for kind in ("lamp", "pole"):
        bm = bmesh.new()
        if kind == "lamp":
            tube(bm, (0, 0, 0), (0, 0, LAMP_H), 0.09)
            tube(bm, (0, 0, LAMP_H - 0.3), (LAMP_ARM_M, 0, LAMP_H), 0.04, 6)
            head = bmesh.ops.create_cube(bm, size=1.0)["verts"]
            bmesh.ops.scale(bm, vec=(0.7, 0.3, 0.15), verts=head)
            bmesh.ops.translate(bm, vec=(LAMP_ARM_M + 0.2, 0, LAMP_H - 0.05), verts=head)
            mat = mats.steel
        else:
            tube(bm, (0, 0, 0), (0, 0, POLE_H), 0.14)
            arm = bmesh.ops.create_cube(bm, size=1.0)["verts"]
            bmesh.ops.scale(bm, vec=(0.1, CROSSARM_M, 0.1), verts=arm)
            bmesh.ops.translate(bm, vec=(0, 0, POLE_H - 0.5), verts=arm)
            mat = mats.wood
        mesh = bpy.data.meshes.new(f"oa_{kind}")
        bm.normal_update()
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(mat)
        out[kind] = (mesh, LAMP_H if kind == "lamp" else POLE_H)
    return out


def footed(p: dict) -> dict:
    """A pole reaching down to the ground as it is drawn, its top where it was; one that stands higher than a bank is on a bridge."""
    low = side.ground_at(p["x"], p["y"])
    gap = 0.0 if low is None else p["ground"] - low
    return {**p, "ground": low, "height": p["height"] + gap} if 0.0 < gap < BRIDGE_M else p


def poles(name: str, plan: dict, models: dict, covered: np.ndarray) -> bpy.types.Object:
    parent = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(parent)
    for p in filter(None, (side.cleared(footed(p), side.POLE_M) for p in plan["poles"] + growth(plan["stretch"], plan["tile"]).get("poles", []) + house_yards.poles(DATA / plan["stretch"], plan["tile"], side.ground_at))):
        mesh, h = models[p["kind"]]
        z = p["height"] / h
        root = -min(v.co.z for v in mesh.vertices) * z
        place(parent, [mesh], (p["x"], p["y"], foot_height(covered, p["x"], p["y"], p["ground"], root)), math.radians(p.get("heading", 0.0)), (1.0, 1.0, z))
    return parent


# ------------------------------------------------------------------ tiles

def left_out(plan: dict, stretch: str, a: float) -> dict:
    """The plan without the lidar's trees and lamps that stand on something the game does not draw (left_out.json, picked by hand) and
    its trees that are wires, roof edges or containers (false_trees.json, pipeline/false_trees.py), by their places in the plan."""
    lists = [json.loads(Path(__file__).resolve().with_name(f).read_text()) for f in ("left_out.json", "false_trees.json")]
    by_hand, false_trees = (d.get(f"{stretch} {a:.0f}") for d in lists)
    gone = {**(by_hand or {})}
    gone["trees"] = gone.get("trees", []) + (false_trees or [])
    for k, spots in gone.items():
        there = {(t["x"], t["y"]) for t in plan[k]}
        assert all(tuple(p) in there for p in spots), f"left_out.json or false_trees.json names {k} that {stretch} {a:.0f} no longer has"
    return {**plan, **{k: [t for t in plan[k] if [t["x"], t["y"]] not in spots] for k, spots in gone.items()}}


# Buildings known from the lidar alone whose outline reaches into something that is drawn now, and how far they stand off it, metres east and
# north, by hand: the block on the north wall of 7th Street's underpass.
MOVED = {"l10406_7686_240": (0.57, 2.12)}


def moved(plan: dict, geo: dict) -> tuple[dict, dict]:
    """The plan and its triangles with the buildings of MOVED in their right places."""
    shift = [MOVED.get(b["id"], (0.0, 0.0)) for b in plan["buildings"]]
    if not np.any(shift):
        return plan, geo
    outline = lambda b, by: {**b, "outline": [[x + by[0], y + by[1]] for x, y in b["outline"]]}  # noqa: E731
    by = np.array([(*v, 0.0) for v in shift] + [(0.0, 0.0, 0.0)])  # the last for owner -1
    return ({**plan, "buildings": [outline(b, v) if any(v) else b for b, v in zip(plan["buildings"], shift)]},
            {**geo, "tris": geo["tris"] + by[geo["owner"]][:, None].astype(geo["tris"].dtype)})


AIRPORT_TILES = (-15000.0, -15500.0, -15648.0)  # red_south: the posts by San Francisco International are steel light masts


def build_tile(stretch: str, a: float, mats: Mats, tree_models: dict, tree_mats: dict, pole_mods: dict, covered: np.ndarray) -> list[bpy.types.Object]:
    plan = left_out({**json.loads((DATA / stretch / f"plan_s{a:.0f}.json").read_text()), "tile": a}, stretch, a)
    geo = without_landmarks(plan, dict(np.load(DATA / stretch / f"plan_s{a:.0f}.npz")))
    plan, geo = moved(plan, geo)
    tag = f"open_air_{stretch}_s{a:.0f}"
    b = Builder()
    for bl in plan["buildings"]:
        if bl["band"] == "near":
            walls(b, bl, mats)
            for part in bl["upper"] if bl.get("face") else []:  # a tower on its podium
                walls(b, {**bl, **part, "holes": [], "shop": False, "roof": "flat"}, mats)
    tris, part, owner = geo["tris"], geo["part"], geo["owner"]
    plane = part == houses.INFILL
    big_fronts(b, tris[plane], owner[plane], plan["buildings"], mats)
    quads, roofs, roof_rgb = houses.tile(plan["buildings"], tris, part, owner, geo["rgb"], houses.row_city(stretch, a), fronts.FINE_M, district(stretch, a))
    house_yards.yards(quads, DATA / stretch, a, side.ground_at, houses.BOARDS, houses.PLAIN)
    objs = [o for o in (b.to_object(f"{tag}_walls"), painted_mesh(f"{tag}_roofs", list(roofs), np.clip(roof_rgb * ROOF_GAIN / houses.GRAIN_TONE, 0, 255), mats.coloured, list(houses.roof_uv(roofs))),
                        painted_mesh(f"{tag}_houses", quads.co, quads.rgb, mats.houses, quads.uv))
            if o is not None]
    objs.append(trees(f"{tag}_trees", plan, tree_models, tree_mats, seed=abs(int(a)) + RESEED.get(int(a), 0), covered=covered))  # the Red Line south has negative s
    pole_mods["pole"][0].materials[0] = mats.steel if stretch == "red_south" and a in AIRPORT_TILES else mats.wood
    objs.append(poles(f"{tag}_poles", plan, pole_mods, covered))
    for o in objs:
        o["s0"], o["s1"] = float(plan["s0"]), float(plan["s1"])
    log(f"{tag}: {len(plan['buildings'])} buildings, {len(plan['trees'])} trees, {len(plan['poles'])} poles")
    return objs


def export(stretch: str, a: float, objs: list[bpy.types.Object], route: str | None, s0: float, s1: float) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{stretch}_s{a:.0f}.glb"
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
        for c in o.children_recursive:
            c.select_set(True)
    new = path.with_name(f"new_{path.name}")  # a build that stops half way must not leave half a model in the game
    wanted = dict(filepath=str(new), export_format="GLB", use_selection=True, export_yup=True, export_texcoords=True, export_normals=True,
                  export_gpu_instances=True, export_materials="EXPORT", export_vertex_color="MATERIAL", export_image_format="AUTO",
                  export_jpeg_quality=85, export_extras=True, export_apply=False, export_cameras=False, export_lights=False,
                  export_animations=False)
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})
    new.replace(path)
    entry = {"url": f"sf/open_air/{path.name}", "kind": "above_ground", **({"route": route} if route else {}),
             "name": f"Buildings and trees, s {s0:.0f} to {s1:.0f}", "s0": s0, "s1": s1}
    (MODELS_D / f"open_air_{stretch}_s{a:.0f}.json").write_text(json.dumps(entry, indent=1) + "\n")
    log(f"wrote {path} ({path.stat().st_size / 1e6:.1f} MB)")


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    stretch = arg("--stretch")
    only = arg("--tile")
    from fresh import require_fresh  # noqa: PLC0415
    require_fresh(sorted((DATA / stretch).glob("plan_s*.json")), ROOT / "pipeline" / "open_air_plan.py",
                  f"pipeline/open_air_plan.py --stretch {stretch}")
    summary = json.loads((DATA / stretch / "plan.json").read_text())
    mats = Mats()
    tree_mats = tree_materials()
    tree_models, pole_mods = build_models(tree_mats), pole_models(mats)
    covered = covered_track()
    deck = np.array([[0.0, 0.0, 10.0]])
    assert foot_height(deck, 1.0, 1.0, 14.6, 0.8) == 10.0 + BOX_ROOF_UP_M + 0.8 and foot_height(deck, 9.0, 0.0, 14.6, 0.8) == 14.6
    assert abs(slope_at(np.array([[x, y, 0.5 * x] for x in range(4) for y in range(4)], float), 1.4, 1.6) - 0.7) < 1e-6, "halfway up a slope"
    corner = np.array([[[0.0, 0.0], [4.0, 0.0], [0.0, 4.0]]])
    assert off_paved(corner, 1.0, 1.0) == off_paved(corner[:, ::-1], 1.0, 1.0) == 0.0, "in a corner of the street"
    assert abs(off_paved(corner, -3.0, 1.0) - 3.0) < 1e-9 and abs(off_paved(corner, 4.0, 4.0) - 8 ** 0.5) < 1e-9, "beside it and past its long side"
    assert np.allclose(kerbside(-3.0, 1.0, corner), (-KERB_M, 1.0)) and kerbside(1.0, 1.0, corner) is None and kerbside(-9.0, 1.0, corner) == (-9.0, 1.0), "to the kerb, not in the road, and not from afar"
    assert on_bare(-984.69, -1315.38) and not on_bare(-983.41, -1324.57), "the cut's middle at s 788, and its right bank"
    for key in sorted(summary["tiles"], key=float):
        a = float(key)
        if only is not None and all(abs(a - float(k)) > 1 for k in only.split(",")):  # --tile 500 or --tile 500,1000
            continue
        plan = json.loads((DATA / stretch / f"plan_s{a:.0f}.json").read_text())
        objs = build_tile(stretch, a, mats, tree_models, tree_mats, pole_mods, covered)
        export(stretch, a, objs, plan["route"], plan["s0"], plan["s1"])
    log("done")


if __name__ == "__main__":
    main()
