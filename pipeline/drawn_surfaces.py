"""The ground as the game draws it beside the Red Line, so that what stands on it can be put on it.

Three layers, each one only where the ones before it draw nothing:
  near   the near tiles (data/red_line/ground): each tile's cells with its mouth pieces (port_mouth_ground.tile_triangles),
         and the asphalt and sidewalks of pipeline/street_surfaces.py laid on them
  far    the far world (data/far_world): its ground (picture_<stretch>.npz) and its streets (streets_<stretch>.npz)
  sf     San Francisco's older models, Balboa Park to Glen Park and the hills around: assets/sf/above_ground.glb (its
         aerial photo ground, the freeway as asphalt), then assets/sf/far_terrain.glb (its ground, not its buildings)
look() reads, at each place: whether it is on asphalt, on a sidewalk, and the height of the topmost surface there (a deck
of a bridge does not count: nothing is stood on one here). It reads one tile or stretch at a time, so its memory stays small.
Footprints.blocked() says what else a place is on: a building, water, a platform, the track's bed, or a road's lanes
(the painted lane areas of data/red_line/lanes/<tile>.json, yellow line to edge line).
"""
from __future__ import annotations

import json
import re
import resource
import sys
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import shapely

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "pipeline")]
import red_line_ground as rg  # noqa: E402
from near_model import Glb  # noqa: E402
from port_mouth_ground import tile_triangles  # noqa: E402
from wall_ground import EMPTY  # noqa: E402

FAR = ROOT / "data" / "far_world"
REACH_M = 60.0  # a tile's surfaces are read for places this far outside its box too
PLATFORM = re.compile(r"platform|pavers|tactile")
BLOCKS = ("building", "water", "platform", "track", "lane")
LANES = ROOT / "data" / "red_line" / "lanes"
LIMIT_GB = 4.0  # look() stops here rather than push the Mac into swap


class Layer:
    """Triangles (n, 3, 3) of one kind of surface in one tile, and a tree over them."""

    def __init__(self, tris: np.ndarray) -> None:
        self.tris = np.asarray(tris, float).reshape(-1, 3, 3)
        self.tree = shapely.STRtree(shapely.polygons(self.tris[:, :, :2])) if len(self.tris) else None

    def top(self, xy: np.ndarray) -> np.ndarray:
        """The height of the highest triangle over each place, NaN where there is none."""
        out = np.full(len(xy), -np.inf)
        if self.tree is not None and len(xy):
            places, which = self.tree.query(shapely.points(xy), predicate="intersects")
            a, b, c = (self.tris[which, k] for k in range(3))
            u, v, w = b[:, :2] - a[:, :2], c[:, :2] - a[:, :2], xy[places] - a[:, :2]
            area = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
            ok = np.abs(area) > 1e-12
            p = (w[:, 0] * v[:, 1] - w[:, 1] * v[:, 0]) / np.where(ok, area, 1)
            q = (u[:, 0] * w[:, 1] - u[:, 1] * w[:, 0]) / np.where(ok, area, 1)
            np.maximum.at(out, places[ok], (a[:, 2] + p * (b[:, 2] - a[:, 2]) + q * (c[:, 2] - a[:, 2]))[ok])
        return np.where(np.isfinite(out), out, np.nan)


def mesh(v, t) -> np.ndarray:  # noqa: ANN001
    return np.asarray(v, float)[np.asarray(t, int)] if len(t) else np.zeros((0, 3, 3))


def near_tiles() -> Iterator[tuple[np.ndarray, dict[str, np.ndarray]]]:
    """(box, {ground, asphalt, walk}) of each near tile."""
    for t in json.loads((rg.OUT / "tiles.json").read_text())["tiles"]:
        if not t["name"].startswith("near"):
            continue
        with np.load(rg.OUT / f"{t['name']}.npz") as g:
            tile = dict(g)
        mouth = {**EMPTY, **(dict(np.load(p)) if (p := rg.OUT / f"{t['name']}_mouth.npz").exists() else {})}
        streets = dict(np.load(p)) if (p := rg.OUT / f"{t['name']}_streets.npz").exists() else {}
        yield tile["box"][:4], {"ground": tile_triangles(tile, mouth)[0],
                                "asphalt": mesh(streets.get("road_v", []), streets.get("road_t", [])),
                                "walk": mesh(streets.get("walk_v", []), streets.get("walk_t", []))}


def far_stretches() -> Iterator[tuple[np.ndarray, dict[str, np.ndarray]]]:
    """(box, {ground, asphalt, walk}) of each stretch of the far world."""
    for picture in sorted(FAR.glob("picture_*.npz")):
        with np.load(picture) as g:
            ground = mesh(g["verts"], g["faces"])
        streets = dict(np.load(p)) if (p := FAR / picture.name.replace("picture_", "streets_")).exists() else {}
        kinds = {k: np.concatenate([np.zeros((0, 3, 3)), *(mesh(streets[f"{part}_{k}_v"], streets[f"{part}_{k}_f"])
                                                           for part in ("inner", "outer") if f"{part}_{k}_v" in streets)])
                 for k in ("asphalt", "walk")}
        every = np.concatenate([ground, kinds["asphalt"], kinds["walk"]]).reshape(-1, 3)
        if len(every):
            yield np.r_[every[:, :2].min(0), every[:, :2].max(0)], {"ground": ground, **kinds}


SF_GROUND = (("above_ground.glb", re.compile(r"^ag_ortho_"), re.compile(r"^ag_freeway_road")),
             ("far_terrain.glb", re.compile(r"^far_ground"), None))


def sf_pieces() -> Iterator[tuple[np.ndarray, dict[str, np.ndarray]]]:
    """(box, {ground, asphalt, walk}) of San Francisco's older ground models, one model at a time."""
    for name, ground, road in SF_GROUND:
        glb = Glb(ROOT / "assets/sf" / name)
        names = [m["name"] for m in glb.doc["materials"]]
        kinds = {"ground": [], "asphalt": []}
        for node in glb.doc["nodes"]:
            if "mesh" in node:
                for m, tris in glb.parts(node):
                    kind = "ground" if ground.search(names[m]) else "asphalt" if road and road.search(names[m]) else None
                    if kind:
                        kinds[kind].append(tris)
        got = {k: np.concatenate(v) if v else np.zeros((0, 3, 3)) for k, v in kinds.items()} | {"walk": np.zeros((0, 3, 3))}
        every = np.concatenate([got["ground"], got["asphalt"]]).reshape(-1, 3)
        yield np.r_[every[:, :2].min(0), every[:, :2].max(0)], got


def look(xy: np.ndarray) -> dict[str, np.ndarray]:
    """{asphalt, walk, near: bool, height, ground} at each place (n, 2): the near tiles where their ground reaches, else
    the far world, else San Francisco's older models. height is the topmost surface, ground the ground's alone."""
    xy = np.asarray(xy, float).reshape(-1, 2)
    out = {"asphalt": np.zeros(len(xy), bool), "walk": np.zeros(len(xy), bool), "height": np.full(len(xy), np.nan), "near": np.zeros(len(xy), bool),
           "ground": np.full(len(xy), np.nan)}
    for layer, pieces in (("near", near_tiles), ("far", far_stretches), ("sf", sf_pieces)):
        for box, kinds in pieces():
            taken = np.isfinite(out["height"]) if layer == "sf" else out["near"]  # sf: above_ground.glb before far_terrain.glb
            mine = np.flatnonzero((xy >= box[:2] - REACH_M).all(1) & (xy <= box[2:] + REACH_M).all(1) & ~taken)
            if not len(mine):
                continue
            if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > LIMIT_GB * 1e9:  # bytes on macOS
                raise SystemExit(f"drawn_surfaces.look: past {LIMIT_GB} GB of memory, stopped")
            ground, asphalt, walk = (Layer(kinds[k]).top(xy[mine]) for k in ("ground", "asphalt", "walk"))
            here = np.isfinite(ground) | np.isfinite(asphalt) | np.isfinite(walk)
            k = mine[here]
            out["asphalt"][k] |= np.isfinite(asphalt[here])
            out["walk"][k] |= np.isfinite(walk[here])
            out["height"][k] = np.fmax(out["height"][k], np.fmax(ground[here], np.fmax(asphalt[here], walk[here])))
            out["ground"][k] = np.fmax(out["ground"][k], ground[here])
            if layer == "near":
                out["near"][k] = True
    return out


def station_floors() -> list[shapely.Polygon]:
    """The platforms of every station, as the upward triangles of their models."""
    out = []
    listed = json.loads((ROOT / "assets/sf/models.json").read_text())["models"]
    for url in sorted({m["url"] for m in listed if "/stations/" in m["url"]}):
        glb = Glb(ROOT / "assets" / url)
        names = [m["name"] for m in glb.doc.get("materials", [])]
        for node in glb.doc["nodes"]:
            if "mesh" not in node or "matrix" in node:
                continue
            for m, tris in glb.parts(node):
                if PLATFORM.search(names[m]):
                    up = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])[:, 2] > 1e-9
                    out += list(shapely.polygons(tris[up, :, :2]))
    return out


def houses() -> list[shapely.Polygon]:
    """Every building's footprint: the near tiles' outlines and the far world's rectangles."""
    out = []
    for t in json.loads((rg.OUT / "tiles.json").read_text())["tiles"]:
        if (p := rg.OUT / f"{t['name']}.json").exists():
            out += [shapely.Polygon(b["outline"]) for b in json.loads(p.read_text()).get("buildings", []) if len(b["outline"]) > 2]
    corners = np.array([(1, 1), (-1, 1), (-1, -1), (1, -1)], float)
    for town in sorted(FAR.glob("town_*.npz")):
        with np.load(town) as h:
            c, s = np.cos(h["house_yaw"])[:, None], np.sin(h["house_yaw"])[:, None]
            local = corners[None] * np.stack([h["house_w"] / 2, h["house_d"] / 2], 1)[:, None]
            turned = np.stack([local[..., 0] * c - local[..., 1] * s, local[..., 0] * s + local[..., 1] * c], 2)
            out += list(shapely.polygons(turned + np.stack([h["house_x"], h["house_y"]], 1)[:, None]))
    return out


def lanes() -> list[shapely.Polygon]:
    """Every painted lane area of the near tiles."""
    rings = [r for p in sorted(LANES.glob("near_*.json")) for r in json.loads(p.read_text())["lanes"] if len(r) > 3]
    assert rings, f"no lane areas in {LANES}"
    return [shapely.Polygon(r) for r in rings]


class Footprints:
    """What a thing must not stand on, other than the asphalt: buildings, water, platforms, the track's bed and lanes."""

    def __init__(self, line: rg.Line, track_clear: float) -> None:
        import shoreline  # its lakes come from a file in data/, fetched once
        shapes = {"building": houses(), "water": shoreline.sea(line) + shoreline.inland(line), "platform": station_floors(), "lane": lanes()}
        self.kind = np.concatenate([np.full(len(v), BLOCKS.index(k)) for k, v in shapes.items()])
        self.tree = shapely.STRtree([shapely.make_valid(p) for v in shapes.values() for p in v])
        self.line, self.track_clear = line, track_clear

    def blocked(self, xy: np.ndarray) -> np.ndarray:
        """The number in BLOCKS of what each place stands on, -1 for nothing."""
        xy = np.asarray(xy, float).reshape(-1, 2)
        out = np.full(len(xy), -1)
        places, which = self.tree.query(shapely.points(xy), predicate="intersects")
        out[places] = self.kind[which]
        out[self.line.measure(xy)[2] <= self.track_clear] = BLOCKS.index("track")
        return out


def check() -> None:
    sq = np.array([[[0, 0, 1], [10, 0, 1], [10, 10, 1]], [[0, 0, 1], [10, 10, 1], [0, 10, 1]]], float)
    got = Layer(np.concatenate([sq, sq[:1] + [0, 0, 2]])).top(np.array([[8, 2], [2, 8], [20, 20]]))
    assert np.allclose(got[:2], [3, 1]) and np.isnan(got[2]), "the highest triangle over each place, none off them"


if __name__ == "__main__":
    check()
    print("drawn_surfaces checks pass")
