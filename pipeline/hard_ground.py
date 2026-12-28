"""The hard ground near the line that no street file holds, as triangles in the track's metres: car parks, freeways out
to their barriers, the paving round El Cerrito del Norte and West Oakland stations, and Glen Park's streets, which are
only part of the ground's picture there. blender/build_open_air.py
sets no bush on it; the other streets it reads from data/red_line/ground/near_s*_streets.npz.

Sources: Overture infrastructure (transit/parking mapped as areas); the freeways as modelled, data/open_air/*/freeway.json
and data/above_ground/plan.json; the station grounds as modelled, data/open_air/station_grounds/*.json; OpenStreetMap, data/above_ground/osm/corridor.json, at the widths the ground is painted with.
Writes data/open_air/hard_ground.npz.

  uv run --no-project --with pyarrow --with shapely==2.2.0 --with numpy==2.5.5 --with scipy --with pillow --with certifi \\
      python pipeline/hard_ground.py [OUT]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import shapely
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]
NEAR_M = 250.0  # the open-air tiles reach 150 m from the track
OUT = ROOT / "data/open_air/hard_ground.npz"
OSM = ROOT / "data/above_ground/osm/corridor.json"
BARRIER_M = 0.3  # half a freeway barrier (blender/above_ground_freeway.py BARRIER)


def triangles(areas: np.ndarray) -> np.ndarray:
    """(n, 3, 2): the areas cut into triangles, holes left open."""
    cut = shapely.get_parts(shapely.constrained_delaunay_triangles(shapely.make_valid(areas)))
    return shapely.get_coordinates(cut).reshape(-1, 4, 2)[:, :3]


def band(points: list, half: float) -> shapely.Geometry:
    """The ground within half a width of a road's centreline."""
    return shapely.buffer(shapely.LineString(np.array(points)[:, :2]), half, cap_style="flat")


def car_parks(en) -> list:
    import far_world_ground as fg
    rows = pq.read_table(fg.OUT / "map/infrastructure.parquet", columns=["subtype", "class", "wkb"]).to_pylist()
    shapes = shapely.from_wkb([r["wkb"] for r in rows if r["subtype"] == "transit" and r["class"] == "parking"])
    return list(shapely.transform(shapes[shapely.get_dimensions(shapes) == 2], lambda p: en(p[:, ::-1])))


def freeways() -> list:
    inch = 0.0254
    lane, shoulder = 144 * inch, 120 * inch  # blender/above_ground_freeway.py, whose barrier stands 0.3 m past the shoulder
    glen = json.loads((ROOT / "data/above_ground/plan.json").read_text())["freeway"]
    out = [band(c["points"], c["lanes"] * lane / 2 + shoulder + 0.3 + BARRIER_M) for c in glen if len(c["points"]) > 1]
    for plan in sorted((ROOT / "data/open_air").glob("*/freeway.json")):
        out += [band(c["points"], c["width"] / 2 + BARRIER_M) for c in json.loads(plan.read_text())["carriageways"] if len(c["points"]) > 1]
    return out


def station_paving() -> list:
    """The car parks, bus plazas and bus lanes round a station, less the planted islands in them (pipeline/station_grounds.py)."""
    area = lambda g: shapely.make_valid(shapely.Polygon(g["outer"], g.get("holes") or None))  # noqa: E731
    out = []
    for path in sorted((ROOT / "data/open_air/station_grounds").glob("*.json")):
        site = json.loads(path.read_text())
        beds = shapely.union_all([area(g) for g in site["islands"]])
        out += [area(g).difference(beds) for kind in ("lots", "plazas", "pads") for g in site[kind]]
    return out


def glen_park_streets(en) -> list:
    from open_air_ground import FOOTWAY_M, SIDEWALK_M, SIDEWALK_ON, STREET_W
    parts = json.loads(OSM.read_text())["elements"]
    at = {e["id"]: (e["lat"], e["lon"]) for e in parts if e["type"] == "node" and "lon" in e}
    out = []
    for way in (e for e in parts if e["type"] == "way"):
        tags, points = way.get("tags", {}), [at[n] for n in way["nodes"] if n in at]
        kind = tags.get("highway")
        if len(points) < 2 or tags.get("tunnel", "no") != "no" or tags.get("area") == "yes":
            continue
        if kind in STREET_W:
            out.append(band(en(np.array(points)), STREET_W[kind] / 2 + SIDEWALK_M * (kind in SIDEWALK_ON)))
        elif kind in ("footway", "path", "cycleway", "pedestrian", "steps"):
            out.append(band(en(np.array(points)), FOOTWAY_M / 2))
    return out


def main(out: Path) -> None:
    import red_line_ground

    en = red_line_ground.Line().frame.en
    track = np.concatenate([np.array(json.loads(f.read_text())["points"], float)[:, 1:3] for f in sorted((ROOT / "assets/sf").glob("centerline*.json"))])
    tree, keep = cKDTree(track), []
    for name, areas in (("car parks", car_parks(en)), ("freeways", freeways()), ("station paving", station_paving()), ("Glen Park streets", glen_park_streets(en))):
        near = [a for a in areas if tree.query(shapely.get_coordinates(shapely.segmentize(a, 20.0)))[0].min() < NEAR_M]
        assert near, f"no {name} near the line"
        print(f"{name}: {len(near)} of {len(areas)} near the line, {shapely.area(shapely.union_all(near)):.0f} m2")
        keep += near
    tris = triangles(np.array([shapely.union_all(keep)]))
    np.savez_compressed(out, tris=np.round(tris, 2))
    print(len(tris), "triangles")


if __name__ == "__main__":
    square = shapely.box(0, 0, 4, 4).difference(shapely.box(1, 1, 2, 2))
    assert abs(shapely.area(shapely.polygons(triangles(np.array([square])))).sum() - 15) < 1e-9, "a hole stays open"
    assert abs(band([[0, 0], [10, 0]], 2.0).area - 40) < 1e-9, "as wide as the road, no longer"
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT)
