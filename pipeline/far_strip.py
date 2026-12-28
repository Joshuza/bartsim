"""The plain strips beside the track: a simple stand-in for each near model, seen while that model is not drawn.

Streets, houses, trees, track, viaducts and stations near the train are detailed and load a stretch at a time. Further
along the line the strip stands in their place, in the same shape, height and mean colour, read from the near models
themselves. Each mesh names the model it stands for ("standsFor"), and the sim hides it while that one is drawn.

  python pipeline/far_strip.py [17000 27500] [--out FOLDER]      a few minutes, without Blender

Reads   assets/sf/models.json and the near models in it, data/open_air/<part>/plan_*, data/red_line/ground/*_streets.npz
Writes  assets/sf/far_world/far_strip_<where it begins>.glb (or into FOLDER, to look at first). Afterwards make the web
        copies (sim/scripts/optimize-models.mjs) and run pipeline/build_models_index.py.
Needs the Python with numpy, scipy, shapely and Pillow (tools/lidar/.venv), and node for the sim's paint gains.
Self check:  python pipeline/far_strip.py --check
"""
from __future__ import annotations

import argparse
import io
import json
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator
from functools import cache
from pathlib import Path

import numpy as np
import shapely
from PIL import Image
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]
import near_model  # noqa: E402
import red_line_ground as rg  # noqa: E402
from near_model import normals  # noqa: E402
from plain_glb import Glb, to_gltf  # noqa: E402

SF = ROOT / "assets" / "sf"
STRETCHES = {17000: 27500, 27500: 42400}  # Oakland, and Ashby to the end of the line

STREET_PAINT = "red_ground_near_street_far_strip"  # sim/src/groundDetail.js darkens it with the distance, as the near ground
OTHER_PAINT = "far_city_strip"
ROAD_RGB, WALK_RGB = (52, 54, 55), (76, 78, 77)
TREE_RGB = (40, 58, 30)  # the far world's crowns
ROOF_RGB = (102, 98, 86)  # the near tiles' roofs as they look when lit
NEAR_TILE, HOUSE_TILES = "near_s", ("red_north_s", "west_oakland_s")
TRACKS, AERIALS = ("track_red", "track_west_oakland"), ("aerial_red",)
BEDS = ("ballast", "concrete_open")
ON_THE_BED = ("ties", "steel_rust_open", "steel_running_open", "fiberglass_open")

STEP_M, CELL_M, EDGE_M = 12.5, 1.0, 1.6  # a deck's strips: how long, how finely it is felt across, how deep its sides hang
UNDER_BED_M = 0.35  # a viaduct's top, level steps, is put this far down: the sloping track bed on it lay up to 0.3 m under them, and the two flickered
SAMPLES_M2 = 4.0
LEVEL_M = 0.6  # a bigger step than this between two cells across a deck starts another strip
MIN_TREE_M = 2.5
CLEAR_M, OVER_RAIL_M = 2.4, 0.2  # nothing stands this near a track, higher than this over its rail
WAY_UNDER_M = 0.15  # over the trackway itself nothing higher than this under the rail (pipeline/check_track.py)

Shape = tuple[np.ndarray, np.ndarray]  # triangles (n, 3, 3) and the linear colour of each (n, 3)
Part = tuple[str, np.ndarray, np.ndarray]  # a material's name, its colour, its triangles
NOTHING: Shape = (np.zeros((0, 3, 3)), np.zeros((0, 3)))


def linear(srgb: object) -> np.ndarray:
    c = np.asarray(srgb, float) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


@cache
def paint_gains() -> list[tuple[str, str, list[float]]]:
    """sim/src/config.js MODELS.paintGain: (pattern, its flags, gain), first match wins."""
    script = f"import {{ MODELS }} from {json.dumps((ROOT / 'sim/src/config.js').as_uri())};" \
             "console.log(JSON.stringify(MODELS.paintGain.map(([re, gain]) => [re.source, re.flags, gain])))"
    return json.loads(subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, check=True, text=True).stdout)


@cache
def gain(material: str) -> np.ndarray:
    """How much the sim brightens a material of this name."""
    for pattern, flags, value in paint_gains():
        if re.search(pattern, material, re.IGNORECASE if "i" in flags else 0):
            return np.array(value, float)
    return np.ones(3)


def together(shapes: list[Shape]) -> Shape:
    return tuple(np.concatenate(x) for x in zip(*shapes)) if shapes else NOTHING


def solid(tris: np.ndarray, colour: np.ndarray) -> Shape:
    return tris, np.broadcast_to(colour, (len(tris), 3))


class NearModel(near_model.Glb):
    """A near model with its materials' mean colours, as the sim lights them."""

    def __init__(self, path: Path) -> None:
        super().__init__(path)
        self.colours: dict[int, np.ndarray] = {}

    def name(self, material: int) -> str:
        return self.doc["materials"][material]["name"]

    def colour(self, material: int) -> np.ndarray:
        """Picture, tint and paint gain together, linear."""
        if material not in self.colours:
            surface = self.doc["materials"][material].get("pbrMetallicRoughness", {})
            colour = np.array(surface.get("baseColorFactor", (1, 1, 1, 1))[:3], float)
            if "baseColorTexture" in surface:
                picture = self.doc["images"][self.doc["textures"][surface["baseColorTexture"]["index"]]["source"]]
                view = self.doc["bufferViews"][picture["bufferView"]]
                start = view.get("byteOffset", 0)
                pixels = Image.open(io.BytesIO(self.body[start:start + view["byteLength"]])).convert("RGB")
                colour = colour * linear(np.asarray(pixels)).mean((0, 1))
            self.colours[material] = colour * gain(self.name(material))
        return self.colours[material]

    def painted(self, node: dict) -> list[Part]:
        return [(self.name(m), self.colour(m), tris) for m, tris in self.parts(node)]

    def lit_colour(self, end: str) -> np.ndarray:
        """Mean lit colour, by area, of the pieces whose name ends so: the corners' colours on top of the paint."""
        total, area = np.zeros(3), 0.0
        for node in (n for n in self.pieces() if n["name"].endswith(end)):
            for p in self.doc["meshes"][node["mesh"]]["primitives"]:
                faces, key = self.read(p["indices"]).reshape(-1, 3), p["attributes"]["COLOR_0"]
                corners = self.read(key)
                corners = corners / {np.uint8: 255, np.uint16: 65535}.get(corners.dtype.type, 1)
                size = normals(self.read(p["attributes"]["POSITION"]).astype(float)[faces])[1]
                total += (corners[faces].mean(1)[:, :3] * size[:, None]).sum(0) * self.colour(p["material"])
                area += size.sum()
        return total / area


# ---------------------------------------------------------------------------- the stand-ins


def beside(line: rg.Line, s: np.ndarray, left: float) -> np.ndarray:
    """The place this far left of the track at each s."""
    def at(where: np.ndarray) -> np.ndarray:
        return np.column_stack([np.interp(where, line.s, line.xy[:, k]) for k in (0, 1)])
    ahead = at(s + 1) - at(s - 1)
    ahead /= np.hypot(*ahead.T)[:, None]
    return at(s) + np.column_stack([-ahead[:, 1], ahead[:, 0]]) * left


def scattered(parts: list[Part]) -> tuple[np.ndarray, np.ndarray]:
    """Points spread evenly over everything that faces up, with their colours."""
    rng = np.random.default_rng(1207)
    points, colours = [], []
    for _, colour, tris in parts:
        unit, area = normals(tris)
        tris, area = tris[unit[:, 2] > 0.6], area[unit[:, 2] > 0.6]
        k = np.repeat(np.arange(len(tris)), rng.poisson(area * SAMPLES_M2))
        u, v = rng.random((2, len(k)))
        over = u + v > 1
        u[over], v[over] = 1 - u[over], 1 - v[over]
        points.append(tris[k, 0] + (tris[k, 1] - tris[k, 0]) * u[:, None] + (tris[k, 2] - tris[k, 0]) * v[:, None])
        colours.append(np.broadcast_to(colour, (len(k), 3)))
    return np.concatenate(points), np.concatenate(colours)


def deck(line: rg.Line, parts: list[Part], s0: float, s1: float) -> Shape:
    """The top of a viaduct or a station as level strips STEP_M long, each with a side to the left and the right."""
    points, colours = scattered(parts)
    if not len(points):  # only upright parts, such as a row of posts
        return NOTHING
    s, left = line.measure(points[:, :2])[:2]
    steps = max(1, round((s1 - s0) / STEP_M))
    row = np.clip(((s - s0) / (s1 - s0) * steps).astype(int), 0, steps - 1)
    first = np.floor(left.min())
    col = ((left - first) / CELL_M).astype(int)
    shape = (steps, col.max() + 2)
    top = np.full(shape, -np.inf)
    np.maximum.at(top, (row, col), points[:, 2])
    on_top = points[:, 2] > top[row, col] - 0.15
    sums, counts = np.zeros((*shape, 3)), np.zeros(shape)
    np.add.at(sums, (row[on_top], col[on_top]), colours[on_top])
    np.add.at(counts, (row[on_top], col[on_top]), 1)

    tris, rgb = [], []
    for r in range(steps):
        ends = s0 + np.array([r, r + 1]) / steps * (s1 - s0)
        for a, b in level_runs(top[r]):
            up, colour = np.median(top[r, a:b]), sums[r, a:b].sum(0) / counts[r, a:b].sum()
            left_edge, right_edge = (beside(line, ends, first + c * CELL_M) for c in (b, a))
            corner = [np.column_stack([edge, np.full(2, z)]) for z in (up, up - EDGE_M) for edge in (left_edge, right_edge)]
            for one, other in ((corner[0], corner[1]), (corner[2], corner[0]), (corner[1], corner[3])):  # top, left side, right side
                tris += [(one[0], other[0], other[1]), (one[0], other[1], one[1])]
                rgb += [colour, colour]
    return np.array(tris).reshape(-1, 3, 3), np.array(rgb).reshape(-1, 3)


def level_runs(top: np.ndarray) -> Iterator[tuple[int, int]]:
    """Each run of cells across a deck that lie level with their neighbours."""
    start = 0
    for c in range(1, len(top) + 1):
        if c < len(top) and np.isfinite(top[c]) and np.isfinite(top[start]) and abs(top[c] - top[c - 1]) < LEVEL_M:
            continue
        if np.isfinite(top[start]):
            yield start, c
        start = c


def house_blocks(tile: str, near: NearModel) -> Shape:
    """Every building of an open air tile as one block: its roof's rectangle, from its foot to the roof's middle height."""
    part = tile[:tile.rindex("_s")]
    plan = ROOT / "data/open_air" / part / f"plan_s{tile[tile.rindex('_s') + 2:]}"
    shapes, rows = np.load(plan.with_suffix(".npz")), json.loads(plan.with_suffix(".json").read_text())["buildings"]
    tris, rgb = [], []
    for k, row in enumerate(rows):
        mine = shapes["owner"] == k
        body = mine & (shapes["part"] != 2)
        faces = shapes["tris"][body if body.any() else mine].astype(float)
        corners, top = roof_rectangle(faces, row["top"]) if len(faces) else (None, 0)
        if corners is None:
            continue
        high, low = (np.column_stack([corners, np.full(4, z)]) for z in (top, row["base"] - 1.0))
        roof, wall = linear(row["roof_rgb"]), linear(row["wall_rgb"])
        tris += [(high[0], high[1], high[2]), (high[0], high[2], high[3])]
        rgb += [roof, roof]
        for a, b in ((0, 1), (1, 2), (2, 3), (3, 0)):
            tris += [(low[a], low[b], high[b]), (low[a], high[b], high[a])]
            rgb += [wall, wall]
    tris, rgb = np.array(tris), np.array(rgb)
    size, roofs = normals(tris)[1], np.arange(len(tris)) % 10 < 2
    for mine, end in ((roofs, "_roofs"), (~roofs, "_houses")):  # over the whole tile as light as the near model
        rgb[mine] *= near.lit_colour(end) / np.average(rgb[mine], weights=size[mine], axis=0)
    return tris, rgb


def roof_rectangle(faces: np.ndarray, known_top: float) -> tuple[np.ndarray | None, float]:
    """(its four corners, its height) of the block that stands for a building; no corners when it has no area."""
    unit, area = normals(faces)
    flat = np.abs(unit[:, 2]) > 0.2
    if flat.any():
        faces, area = faces[flat], area[flat]
    box = shapely.minimum_rotated_rectangle(shapely.MultiPoint(faces.reshape(-1, 3)[:, :2]))
    if box.geom_type != "Polygon":
        return None, 0
    corners = np.asarray(shapely.geometry.polygon.orient(box).exterior.coords)[:4]
    full = shapely.union_all(shapely.polygons(faces[..., :2])).area
    corners = corners.mean(0) + (corners - corners.mean(0)) * np.sqrt(np.clip(full / max(box.area, 1), 0.35, 1))
    return corners, np.average(faces[..., 2].mean(1), weights=area) if area.sum() else known_top


def crowns(near: NearModel) -> Shape:
    """The tile's trees, eight triangles each, where the near model stands them."""
    feet, sizes = [], []
    for node in near.doc["nodes"]:
        copies = node.get("extensions", {}).get("EXT_mesh_gpu_instancing")
        if not copies or "_trees" not in node["name"]:
            continue
        shape = near.doc["accessors"][near.doc["meshes"][node["mesh"]]["primitives"][0]["attributes"]["POSITION"]]
        at, scale = (near.read(copies["attributes"][k]).astype(float) for k in ("TRANSLATION", "SCALE"))
        width = max(shape["max"][k] - shape["min"][k] for k in (0, 2)) / 2
        feet.append(np.column_stack([at[:, 0], -at[:, 2], at[:, 1]]))
        sizes.append(np.column_stack([width * scale[:, 0], shape["max"][1] * scale[:, 1]]))
    if not feet:
        return NOTHING
    feet, sizes = np.concatenate(feet), np.concatenate(sizes)
    once = np.unique(np.round(feet[:, :2], 1), axis=0, return_index=True)[1]
    once = once[sizes[once, 1] > MIN_TREE_M]
    feet, width, height = feet[once], sizes[once, :1], sizes[once, 1:]
    up, ring = np.array([[0, 0, 1.0]]), np.array([(1, 0, 0), (0, 1, 0), (-1, 0, 0), (0, -1, 0)], float)
    waist = [feet + ring[k] * width * 0.9 + up * height * 0.5 for k in range(4)]
    tris = []
    for k in range(4):
        one, other = waist[k], waist[(k + 1) % 4]
        tris += [np.stack([one, other, feet + up * height], 1), np.stack([other, one, feet + up * height * 0.12], 1)]
    return solid(np.concatenate(tris), linear(TREE_RGB) * gain("far_tree"))


def streets(tile: str) -> Shape:
    d = np.load(rg.OUT / f"{tile}_streets.npz")
    return together([solid(d[f"{k}_v"][d[f"{k}_t"]].astype(float), linear(rgb) * gain(STREET_PAINT))
                     for k, rgb in (("road", ROAD_RGB), ("walk", WALK_RGB))])


def track_bed(parts: list[Part]) -> tuple[Shape, bool]:
    """(the bed alone, tinted by what lies on it; whether it is mostly concrete, which the sim lights as ground)."""
    tops = [(name, colour, tris[normals(tris)[0][:, 2] > 0.3]) for name, colour, tris in parts]
    area = {name: normals(tris)[1].sum() for name, _, tris in tops}
    whole = sum(area.get(name, 0) for name in BEDS) or 1
    lying = [(area[name], colour) for name, colour, _ in tops if name in ON_THE_BED]
    covered = sum(a for a, _ in lying)
    share = min(0.8, covered / whole)
    tint = sum(a * colour for a, colour in lying) / max(covered, 1e-6) if lying else np.zeros(3)
    beds = [solid(tris, colour * (1 - share) + tint * share) for name, colour, tris in tops if name in BEDS and len(tris)]
    return together(beds), area.get("concrete_open", 0) > whole / 2


# ---------------------------------------------------------------------------- clear of the tracks


class Trackway:
    """Some tracks as points: x east, y north, rail height."""

    def __init__(self, rails: list[np.ndarray]) -> None:
        self.rail = np.vstack(rails)
        self.near = cKDTree(self.rail[:, :2])
        across = np.gradient(self.rail[:, :2], axis=0)[:, ::-1] * (1, -1)
        across /= np.maximum(np.hypot(*across.T), 1e-9)[:, None]
        self.way = np.vstack([np.column_stack([self.rail[:, :2] + across * k * CLEAR_M, self.rail[:, 2]]) for k in (-1, -0.5, 0, 0.5, 1)])

    def clear(self, shape: Shape) -> Shape:
        """The shape without what stands by one of the tracks over its rail. The real station or
        house is there wherever a train can come that close."""
        tris, rgb = shape
        if not len(tris):
            return shape
        corners = tris.reshape(-1, 3)
        far, i = self.near.query(corners[:, :2])
        over = corners[:, 2] - self.rail[i, 2]
        bad = ((far < CLEAR_M) & (over > OVER_RAIL_M)) | ((far < CLEAR_M / 2) & (over > -WAY_UNDER_M))
        keep = ~(bad.reshape(-1, 3).any(1) | self.spanned(tris) | self.crossed(tris))
        return tris[keep], np.asarray(rgb)[keep]

    def spanned(self, tris: np.ndarray) -> np.ndarray:
        """Which triangles lie over a point of the trackway: a roof over it with every corner well away."""
        a, middle = tris[:, 0], tris.mean(1)
        reach = np.linalg.norm(tris[:, :, :2] - middle[:, None, :2], axis=2).max(1)
        low, high = tris[:, :, :2].min((0, 1)), tris[:, :, :2].max((0, 1))
        way = self.way[((self.way[:, :2] >= low) & (self.way[:, :2] <= high)).all(1)]
        hit = np.zeros(len(tris), bool)
        if not len(way):
            return hit
        for p, close in zip(way, cKDTree(middle[:, :2]).query_ball_point(way[:, :2], reach.max())):
            k = np.array(close, int)
            one, other, to = tris[k, 1, :2] - a[k, :2], tris[k, 2, :2] - a[k, :2], p[:2] - a[k, :2]
            size = one[:, 0] * other[:, 1] - one[:, 1] * other[:, 0]
            size = np.where(np.abs(size) > 1e-9, size, np.nan)
            u, v = (to[:, 0] * other[:, 1] - to[:, 1] * other[:, 0]) / size, (one[:, 0] * to[:, 1] - one[:, 1] * to[:, 0]) / size
            hit[k[(u >= 0) & (v >= 0) & (u + v <= 1) & (tris[k, :, 2].min(1) > p[2] - WAY_UNDER_M)]] = True
        return hit

    def crossed(self, tris: np.ndarray) -> np.ndarray:
        """Which triangles have a point inside them over a rail: a wall across the track, which covers no ground."""
        middle = tris.mean(1)
        reach = np.linalg.norm(tris[:, :, :2] - middle[:, None, :2], axis=2).max(1)
        close = np.flatnonzero(self.near.query(middle[:, :2])[0] < reach + CLEAR_M)
        inside = np.array([(i, j, 8 - i - j) for i in range(9) for j in range(9 - i)], float) / 8
        hit = np.zeros(len(tris), bool)
        for k in close:
            points = inside @ tris[k]
            far, i = self.near.query(points[:, :2])
            hit[k] = ((far < CLEAR_M / 2) & (points[:, 2] > self.rail[i, 2] + OVER_RAIL_M)).any()
        return hit


def every_track() -> Trackway:
    """The tracks the player drives (sim/scripts/intrusions.mjs LINES) and the sidings and yard leads beside them."""
    driven = [SF / f"{n}.json" for n in ("centerline_red", "centerline_red_other", "centerline_red_toward_millbrae")]
    beside_them = sorted((ROOT / "data/red_line/corridor").glob("track_*.json"))
    files = [json.loads(p.read_text()) for p in driven + beside_them]
    return Trackway([np.array(d["points"] if "points" in d else d["points_columns"])[:, 1:4] for d in files])


# ---------------------------------------------------------------------------- one strip


def stand_ins(line: rg.Line, url: str, kind: str) -> Iterator[tuple[dict, str, Shape, bool]]:
    """(near piece, what it is, its stand-in, whether it is painted as ground) for each piece of a near model that has one."""
    near, stem = NearModel(SF.parent / url), Path(url).stem
    for node in near.pieces():
        s0, s1, name = node["extras"]["s0"], node["extras"]["s1"], node["name"]
        if stem.startswith(NEAR_TILE):
            if name == stem:
                yield node, "streets", streets(stem), True
            if name.endswith("_buildings"):
                roof = linear(ROOF_RGB)
                yield node, "buildings", together([solid(t, roof if n.startswith("red_ground_near") else c) for n, c, t in near.painted(node)]), False
        elif stem.startswith(HOUSE_TILES):
            if name.endswith("_houses"):
                yield node, "houses", together([house_blocks(stem, near), crowns(near)]), False
        elif kind == "track":
            bed, concrete = track_bed(near.painted(node))
            yield node, "track", bed, concrete
        else:
            parts = near.painted(node)
            posts = [solid(tris, colour) for material, colour, tris in parts if "column" in material]
            tops = [p for p in parts if "column" not in p[0]]
            raised = stem.startswith(AERIALS) or stem == "west_oakland"
            top, colour = deck(line, tops, s0, s1)
            if raised:
                top = top - (0, 0, UNDER_BED_M)
            yield node, "viaduct" if raised else "station", together([(top, colour), *posts]), False


def near_models(start: float, end: float) -> Iterator[tuple[str, str]]:
    """(url, kind) of the models this strip stands for."""
    for m in json.loads((SF / "models.json").read_text())["models"]:
        if m.get("route") not in (None, "red") or m["kind"] not in ("track", "above_ground"):
            continue
        if not (start <= (m["s0"] + m["s1"]) / 2 and m["s0"] < end + 500):
            continue
        stem = Path(m["url"]).stem
        if stem.startswith((NEAR_TILE, *HOUSE_TILES, *TRACKS, *AERIALS)) or "/stations/" in m["url"] or stem == "west_oakland":
            yield m["url"], m["kind"]
        else:
            print("no stand-in:", m["url"])


def add_mesh(glb: Glb, name: str, shape: Shape, paint: int, extras: dict) -> None:
    """One mesh painted by its corners' colours; corners alike in place and colour are kept once."""
    tris, rgb = shape
    corners = np.column_stack([np.round(tris.reshape(-1, 3), 2), np.round(np.repeat(rgb, 3, 0), 4)])
    once, index = np.unique(corners, axis=0, return_inverse=True)
    faces = index.reshape(-1, 3)
    faces = faces[(faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])]
    attributes = {"POSITION": glb.accessor(to_gltf(once[:, :3]), bounds=True), "COLOR_0": glb.accessor(once[:, 3:])}
    glb.gltf["meshes"].append({"name": name, "primitives": [
        {"attributes": attributes, "indices": glb.accessor(faces.astype(np.uint32).ravel()), "material": paint}]})
    glb.gltf["nodes"].append({"name": name, "mesh": len(glb.gltf["meshes"]) - 1, "extras": extras})


def build(start: int, out: Path) -> None:
    line, tracks, glb, count = rg.Line(), every_track(), Glb(), Counter()
    for paint in (OTHER_PAINT, STREET_PAINT):
        glb.material(paint, (1, 1, 1), 0.0, 0.9, two_sided=True)
    for url, kind in near_models(start, STRETCHES[start]):
        for node, what, shape, ground in stand_ins(line, url, kind):
            tris, rgb = shape if ground else tracks.clear(shape)
            if not len(tris):
                continue
            # the sim multiplies the strip by its own paint gain, so that is taken out here
            rgb = rgb / gain(STREET_PAINT if ground else "far_city")
            extras = {"s0": node["extras"]["s0"], "s1": node["extras"]["s1"], "standsFor": url}
            add_mesh(glb, f"strip_{node['name']}_{what}", (tris, rgb), int(ground), extras)
            count[what] += len(tris)
    out.mkdir(parents=True, exist_ok=True)
    print(glb.write(out / f"far_strip_{start}.glb"), dict(count))


def check() -> None:
    """A straight track along y at height 0: what stands over it goes, what lies under it or beside it stays."""
    rail = np.column_stack([np.zeros(101), np.arange(101.0), np.zeros(101)])
    tracks = Trackway([rail])

    def kept(*corners: tuple) -> bool:
        return len(tracks.clear(solid(np.array([corners], float), np.ones(3)))[0]) == 1

    assert kept((9, 10, 3), (9, 20, 3), (14, 15, 3)), "a roof 9 m away stays"
    assert not kept((1, 10, 3), (1, 20, 3), (14, 15, 3)), "a corner by the track goes"
    assert not kept((-30, 50, 3), (30, 30, 3), (30, 70, 3)), "a roof across the track goes"
    assert not kept((-30, 50.4, -1), (30, 50.4, -1), (0, 50.4, 9)), "a wall across the track goes"
    assert kept((-3, 10, -1), (3, 10, -1), (0, 20, -1)), "ground under the track stays"
    upright = np.array([[(0, 0, 0), (0, 9, 0), (0, 0, 9)]], float)
    assert not len(deck(None, [("wall", np.ones(3), upright)], 0, 9)[0]), "a piece with nothing facing up has no deck"
    assert list(level_runs(np.array([-np.inf, 1, 1.1, 5, 5, -np.inf]))) == [(1, 3), (3, 5)]
    assert np.allclose(gain(OTHER_PAINT), gain("far_city")), "the strip's paint gain is not the one taken out"
    print("far_strip ok")


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("start", type=int, nargs="*", help="where the strip begins; both when none is named")
    ask.add_argument("--out", type=Path, default=SF / "far_world")
    ask.add_argument("--check", action="store_true")
    args = ask.parse_args()
    if args.check:
        check()
        return
    if unknown := set(args.start) - set(STRETCHES):
        ask.error(f"no strip begins at {sorted(unknown)}; they begin at {list(STRETCHES)}")
    for start in args.start or STRETCHES:
        build(start, args.out)


if __name__ == "__main__":
    main()
