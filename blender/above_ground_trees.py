"""Trees of the open stretch south of Glen Park: a few tree models per kind, built here from a
trunk, limbs, twigs and clusters of leaf cards, and placed as instances at every crown the lidar
found.

Imported by blender/build_above_ground.py (needs Blender); it calls place_trees() once per chunk.

Reads data/above_ground/plan.json's trees (each crown's points, ground and height, from
       pipeline/plan_above_ground.py) through the caller; data/above_ground/street_trees.json (the
       city's street tree inventory, pipeline/fetch_street_trees.py); and the leaf and bark
       pictures from pipeline/open_air_textures.py: data/above_ground/tex/leaf_<kind>.png.
Makes one Empty per chunk (named above_trees_s00750_s01000, with s0 and s1) whose children are
       linked copies of the tree models, so the glTF exporter writes them as GPU instances
       (EXT_mesh_gpu_instancing): a dozen or so small meshes in the file, drawn hundreds of times.

The kinds, as the film shows them beside the line (s 820 to 1450) and as these sources describe
them (all in data/above_ground/sources.csv):
  Monterey cypress: short trunk forking low into a few heavy spreading limbs; an irregular,
    flat-topped crown of dense level foliage sprays (Wikipedia, Hesperocyparis macrocarpa).
  Monterey pine: one straight trunk, upward-pointing branches in tiers, a rounded top, tufts of
    needles at the branch ends (Wikipedia, Pinus radiata).
  Blue gum: a tall, straight, smooth pale trunk; a narrow, irregular, open crown with drooping
    leaves (Little and Skolmen, Common Forest Trees of Hawaii).
  Street trees: the inventory's commonest here are swamp myrtle, strawberry tree, flowering cherry
    and New Zealand Christmas tree, small (5 to 9 m), multi-branched, with a compact rounded crown.
  Shrubs and low growth on the slopes.
A lidar crown with a listed street tree inside it is a street tree; otherwise its kind comes from
its shape (kind_of, ASSUMED: the lidar does not tell species apart). Each kind has models of a few
crown shapes (height over radius, ASPECTS); a crown takes the model nearest its own shape, scaled
to its height and radius. The shapes themselves, and how they are shaded, are in blender/tree_shapes.py.
"""
from __future__ import annotations

import functools
import json
import math
from pathlib import Path

import bpy
import numpy as np

from tree_shapes import ASPECTS, KINDS, MODEL_H, Shape, palm, speck, tree, weeds

AG = Path(__file__).resolve().parent.parent / "data" / "above_ground"
TEX = AG / "tex"
TREE_REACH_L = 145.0  # the corridor's terrain reaches 150 m either side of the track
SCALE_SLACK = 1.25  # a crown's radius may differ this much either way from its model's, scaled
STREET_TREE_M = 3.0  # a listed street tree this close to a crown's middle makes it a street tree
LEAF = {"groundcover": "shrub"}  # leaf picture of a kind, where it borrows another's


def kind_of(height: float, radius: float) -> str:
    """KIND_RULES (ASSUMED): low crowns are shrubs; tall, narrow crowns with height to spare are
    the blue gums; wide crowns for their height are cypresses; the rest pines."""
    if height < 4.5:
        return "shrub"
    if height >= 17.0 and height / radius >= 2.2:
        return "eucalyptus"
    if height / radius < 1.8:
        return "cypress"
    return "pine"


@functools.cache
def street_trees() -> np.ndarray:
    """(x, y) of every listed street tree near the line, or none when the file is missing."""
    path = AG / "street_trees.json"
    if not path.exists():
        return np.zeros((0, 2))
    return np.array([[t["x"], t["y"]] for t in json.loads(path.read_text())]).reshape(-1, 2)


# ------------------------------------------------------------ materials

def tree_materials() -> dict[str, bpy.types.Material]:
    """One material a kind, for its leaves and its bark, as cut-outs (a Round node on the alpha, which the glTF
    exporter writes as alphaMode MASK at 0.5, so the browser draws them without sorting), the picture
    multiplied by the model's vertex colour."""
    out = {}
    for kind in (*(k for k in KINDS if k not in LEAF), "palm", "weeds"):
        mat = bpy.data.materials.new(f"ag_leaf_{kind}")
        nt = mat.node_tree if mat.node_tree and mat.node_tree.nodes else (setattr(mat, "use_nodes", True) or mat.node_tree)
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(TEX / f"leaf_{kind}.png"), check_existing=True)
        clip = nt.nodes.new("ShaderNodeMath")
        clip.operation = "ROUND"
        shade = nt.nodes.new("ShaderNodeVertexColor")  # the depth shading, exported as COLOR_0
        shade.layer_name = "Col"
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        nt.links.new(tex.outputs["Color"], mix.inputs[6])
        nt.links.new(shade.outputs["Color"], mix.inputs[7])
        nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
        nt.links.new(tex.outputs["Alpha"], clip.inputs[0])
        nt.links.new(clip.outputs[0], bsdf.inputs["Alpha"])
        bsdf.inputs["Roughness"].default_value = 0.85
        mat.use_backface_culling = False  # a spray is seen from both sides
        out[kind] = mat
    return out


# ------------------------------------------------------------ the models as meshes

def to_mesh(name: str, shape: Shape, mat: bpy.types.Material, level: tuple[str, float, int] | None = None) -> bpy.types.Mesh:
    """level: the tree, its crown shape and its weight (0 near, 1 far, 2 speck), written into the file for the sim."""
    mesh = bpy.data.meshes.new(name)
    if level:
        mesh["tree"], mesh["aspect"], mesh["level"] = level
    mesh.from_pydata(shape.verts.tolist(), [], shape.tris.tolist())
    corners = shape.tris.ravel()
    mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", shape.uvs[corners].astype(np.float32).ravel())
    col = mesh.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    col.data.foreach_set("color", np.column_stack([np.repeat(shape.shade[:, None], 3, axis=1), np.ones(len(shape.shade))]).astype(np.float32).ravel())
    mesh.materials.append(mat)
    mesh.shade_smooth()
    mesh.normals_split_custom_set_from_vertices(shape.normals.tolist())
    return mesh


def build_shapes() -> dict[tuple[str, float], Shape]:
    """Every kind at every crown shape, and again as <kind>_far (tree_shapes.FAR_M)."""
    shapes = {}
    for k, kind in enumerate((*KINDS, "palm")):
        for j, aspect in enumerate({"shrub": (1.0,), "groundcover": (0.7,)}.get(kind, ASPECTS)):
            for far in (False, True):
                seed = 100 * k + 10 * far + j
                shapes[(kind + "_far" * far, aspect)] = palm(aspect, seed, far) if kind == "palm" else tree(kind, aspect, seed, far)
    shapes[("weeds", 1.0)] = weeds(1215)
    return shapes


def build_levels(mats: dict, wanted: set[tuple[str, float]]) -> list[bpy.types.Mesh]:
    """The lighter models that stand in for the wanted ones far down the line (tree_shapes.py speck, and the far
    model for a near one), which no tree in the tile may use itself: sim/src/treeLevels.js swaps them in."""
    shapes = build_shapes()
    out = []
    for kind, aspect in sorted({(k.removesuffix("_far"), a) for k, a in wanted if k.removesuffix("_far") in (*KINDS, "palm") and k != "groundcover"}):
        seed = 1000 + 10 * [*KINDS, "palm"].index(kind) + int(aspect * 10)
        out.append(to_mesh(f"tree_{kind}_speck_{aspect:.1f}", speck(kind, aspect, seed), mats[LEAF.get(kind, kind)], (kind, aspect, 2)))
        if (kind, aspect) in wanted and (kind + "_far", aspect) not in wanted:
            out.append(to_mesh(f"tree_{kind}_far_{aspect:.1f}", shapes[(kind + "_far", aspect)], mats[LEAF.get(kind, kind)], (kind, aspect, 1)))
    return out


def build_models(mats: dict) -> dict[tuple[str, float], tuple]:
    """The shapes as small meshes, one a model."""
    out = {}
    for (name, aspect), shape in build_shapes().items():
        kind = name.removesuffix("_far")
        out[(name, aspect)] = (to_mesh(f"tree_{name}_{aspect:.1f}", shape, mats[LEAF.get(kind, kind)], (kind, aspect, int(name.endswith("_far"))) if kind != "weeds" else None),)
    return out


# ------------------------------------------------------------ placing the lidar's crowns

def crown(tr: dict) -> tuple[np.ndarray, float, float, float]:
    """(centre xy, radius, ground, height) of a lidar crown: the radius takes in 90 % of its points."""
    pts = np.array(tr["points"])
    c = pts[:, :2].mean(0)
    r = float(np.percentile(np.hypot(*(pts[:, :2] - c).T), 90))
    return c, max(r, 0.8), float(tr["ground"]), float(tr["height"])


def fit_clear(c: np.ndarray, r: float, ground: float, height: float, kind: str, s: float, track, clear_space) -> tuple[float, float] | None:
    """BART keeps the trains' clear space free of growth: the crown radius shrinks so the crown
    stops at the space's edge when its foliage hangs low enough to reach it; a crown standing in
    the space is left out. Returns (radius, ground) or None."""
    lo, hi, up, rail = clear_space(s)
    if lo is None:
        return r, ground
    pos, _, n = track.frame(np.array([s]))
    lat = float((c - pos[0, :2]) @ n[0])
    if lo - 0.3 < lat < hi + 0.3:
        return None
    crown_bottom = ground + KINDS[kind]["base"] * height - 0.5  # cards reach a little below the crown base
    if crown_bottom < rail + up:
        r = min(r, (lo - lat) if lat < lo else (lat - hi))
    return (r, ground) if r >= 0.8 else None


def place_trees(parent_name: str, s0: float, s1: float, plan: dict, track, models: dict, clear_space, seed: int) -> tuple[bpy.types.Object, int]:
    """An Empty holding one instance per crown whose s is in [s0, s1)."""
    parent = bpy.data.objects.new(parent_name, None)
    bpy.context.scene.collection.objects.link(parent)
    rng = np.random.default_rng(seed)
    count = 0
    for tr in plan["trees"]:
        if not s0 <= tr["s"] < s1:
            continue
        if not (plan["s"][0] <= tr["s"] <= plan["s"][-1] and abs(tr["l"]) <= TREE_REACH_L):
            continue  # only where the corridor's own ground is: beyond it a crown would float over the far view
        c, r, ground, height = crown(tr)
        listed = street_trees()
        on_street = len(listed) and float(np.hypot(*(listed - c).T).min()) < max(STREET_TREE_M, 0.5 * r)
        kind = "street" if on_street and height < 14.0 else kind_of(height, r)
        fitted = fit_clear(c, r, ground, height, kind, tr["s"], track, clear_space)
        if fitted is None:
            continue
        r, ground = fitted
        top = float(tr["ground"]) + height
        height = top - ground
        if height < 1.5:
            continue
        aspects = [a for k, a in models if k == kind]  # groundcover is never a lidar crown
        aspect = min(aspects, key=lambda a: abs(math.log(height / r / a)))
        sz = height / MODEL_H
        sxy = float(np.clip(r / (MODEL_H / aspect), sz / SCALE_SLACK, sz * SCALE_SLACK))
        turn = rng.uniform(0, 2 * math.pi)
        for mesh in models[(kind, aspect)]:
            obj = bpy.data.objects.new(f"{mesh.name}.{count}", mesh)
            obj.location = (float(c[0]), float(c[1]), ground)
            obj.rotation_euler = (0.0, 0.0, turn)
            obj.scale = (sxy, sxy, sz)
            obj.parent = parent
            bpy.context.scene.collection.objects.link(obj)
        count += 1
    parent["s0"], parent["s1"] = float(s0), float(s1)
    return parent, count


COVER_LEAST = 0.35  # a patch that would have to shrink under this share of its size is left out


def cover_shrink(reach: float, room: float) -> float:
    """The share of its size a patch keeps so that it reaches no farther than room: 1 where it fits, 0
    where it is left out (COVER_LEAST). Patches were kept off the track by their middle only,
    and grew 2 to 4.5 m out from it, into the trains."""
    share = min(1.0, room / reach)
    return share if share >= COVER_LEAST else 0.0


def place_cover(parent: bpy.types.Object, spots: list[tuple[float, float, float, float]], models: dict, seed: int) -> int:
    """Ground cover at the given (x, y, z, room) spots, each turned and sized at random, and no wider
    than its room: the metres from the spot to the trains' clear space."""
    rng = np.random.default_rng(seed)
    (mesh,) = models[("groundcover", 0.7)]
    spread = max(math.hypot(v.co.x, v.co.y) for v in mesh.vertices)
    placed = 0
    for i, (x, y, z, room) in enumerate(spots):
        size, turn = rng.uniform(0.6, 1.8), rng.uniform(0, 2 * math.pi)
        wide = (size * rng.uniform(0.8, 1.3), size * rng.uniform(0.8, 1.3))
        share = cover_shrink(spread * max(wide), room)
        if not share:
            continue
        obj = bpy.data.objects.new(f"{mesh.name}.{parent.name}.{i}", mesh)
        obj.location = (x, y, z - 0.1)
        obj.rotation_euler = (0.0, 0.0, turn)
        obj.scale = (wide[0] * share, wide[1] * share, size * share)
        obj.parent = parent
        bpy.context.scene.collection.objects.link(obj)
        placed += 1
    return placed
