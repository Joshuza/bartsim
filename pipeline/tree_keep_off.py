"""Where no tree may stand: a trunk on a track, on a road's carriageway, on a roof, in water, on a station
platform, in a car park or on an airfield. The tree sources that plant beside the near tiles drop their crowns here, and
the check below counts every source of the line against it.

  zones    track     within TRACK_M of any track's centre line (assets/sf/centerline*.json)
           road      on the carriageway of a drivable road (Overture roads, the class's usual width, DRIVE)
           roof      inside a building: Overture's footprints (data/far_city/buildings.parquet) and the near tiles' own
           water     in the water the far ground leaves out (data/far_world/ground.npz)
           platform  on a transit platform (Overture infrastructure transit/platform, PLATFORM_M round lines)
           parking   in a car park (Overture infrastructure transit/parking, those mapped as areas)
           airfield  pipeline/no_tree_areas.py's areas
  sources  no_tree_areas.crown_files(): far trees, far world towns, open-air plans, verges, street trees

  uv run --no-project --with pyarrow --with shapely==2.2.0 --with numpy==2.5.5 --with scipy --with pillow --with certifi \\
      python pipeline/tree_keep_off.py [--json out.json]     (heavy: it reads every building of the map)
  ... pipeline/tree_keep_off.py --check                       the unit check alone
"""
from __future__ import annotations

import functools
import json
import sys
from pathlib import Path

import numpy as np
import shapely
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]

TRACK_M, PLATFORM_M = 4.0, 3.0
# Carriageway widths in metres by Overture class, ASSUMED from typical Bay Area lanes (3.6 m) and lane counts.
DRIVE = {"motorway": 18.0, "motorway_link": 8.0, "trunk": 15.0, "trunk_link": 8.0, "primary": 15.0, "primary_link": 8.0,
         "secondary": 13.0, "secondary_link": 8.0, "tertiary": 12.0, "tertiary_link": 7.0, "residential": 10.0,
         "unclassified": 9.0, "living_street": 7.0, "service": 5.0}
KINDS = ("track", "road", "roof", "water", "platform", "parking", "airfield")


def hits(xy: np.ndarray, shapes: np.ndarray) -> np.ndarray:
    """Which points lie in any of the shapes."""
    shapes = shapes[~shapely.is_empty(shapes)]
    out = np.zeros(len(xy), bool)
    if len(xy) and len(shapes):
        out[np.unique(shapely.STRtree(shapes).query(shapely.points(xy), predicate="within")[0])] = True
    return out


class Zones:
    """The keep-off zones in the track's metres. en(latlon array) gives metres (red_line_ground.Line().frame.en)."""

    def __init__(self, en) -> None:
        import pyarrow.parquet as pq
        import far_world_ground as fg
        import no_tree_areas

        def metres(wkb: list) -> np.ndarray:
            return shapely.transform(shapely.from_wkb(wkb), lambda p: en(p[:, ::-1]))

        roads = [r for r in pq.read_table(fg.OUT / "map/roads.parquet", columns=["class", "wkb"]).to_pylist() if r["class"] in DRIVE]
        infra = pq.read_table(fg.OUT / "map/infrastructure.parquet", columns=["subtype", "class", "wkb"]).to_pylist()
        platforms = metres([r["wkb"] for r in infra if r["subtype"] == "transit" and r["class"] == "platform"])
        parking = metres([r["wkb"] for r in infra if r["subtype"] == "transit" and r["class"] == "parking"])
        near = [shapely.Polygon(b["outline"]) for p in sorted((ROOT / "data/red_line/ground").glob("near_s*.json"))
                for b in json.loads(p.read_text()).get("buildings", [])]
        self.track = cKDTree(np.concatenate([np.array(json.loads(f.read_text())["points"], float)[:, 1:3]
                                             for f in sorted((ROOT / "assets/sf").glob("centerline*.json"))]))
        self.zone = {
            "road": shapely.buffer(metres([r["wkb"] for r in roads]), [DRIVE[r["class"]] / 2 for r in roads], cap_style="flat"),
            "roof": np.concatenate([metres(pq.read_table(ROOT / "data/far_city/buildings.parquet", columns=["wkb"]).column("wkb").to_pylist()),
                                    np.array(near, dtype=object)]),
            "water": shapely.from_wkb(np.load(fg.OUT / "ground.npz", allow_pickle=True)["water"]),
            "platform": shapely.buffer(platforms, np.where(shapely.get_type_id(platforms) == 3, 0.0, PLATFORM_M)),
            "parking": parking[shapely.get_type_id(parking) >= 3],  # a car park mapped as a point says nothing of its size
            "airfield": np.array([no_tree_areas.areas()]),
        }

    def which(self, xy: np.ndarray) -> dict[str, np.ndarray]:
        """For each kind, which points stand in it."""
        out = {"track": self.track.query(xy)[0] < TRACK_M if len(xy) else np.zeros(0, bool)}
        out.update({k: hits(xy, np.atleast_1d(z)) for k, z in self.zone.items()})
        return out

    def clear(self, xy: np.ndarray) -> np.ndarray:
        """Which points stand in none of the zones."""
        return ~np.any(list(self.which(xy).values()), axis=0) if len(xy) else np.zeros(0, bool)


@functools.cache
def line_zones() -> Zones:
    import red_line_ground as rg
    return Zones(rg.Line().frame.en)


def count(sources: dict[str, np.ndarray], zones: Zones) -> dict[str, dict[str, int]]:
    return {name: {"crowns": len(xy), **{k: int(v.sum()) for k, v in zones.which(xy).items()}} for name, xy in sources.items() if len(xy)}


def main() -> None:
    import no_tree_areas
    table = count(no_tree_areas.crown_files(), line_zones())
    total = {k: sum(r[k] for r in table.values()) for k in ("crowns",) + KINDS}
    for name, r in table.items():
        if any(r[k] for k in KINDS):
            print(f"{name:40s} {r['crowns']:7d}  " + "  ".join(f"{k} {r[k]}" for k in KINDS if r[k]))
    print("all sources", total)
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json") + 1]).write_text(json.dumps({"total": total, "files": table}, indent=1))


def check() -> None:
    square = np.array([shapely.Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])])
    xy = np.array([[5.0, 5], [15.0, 5], [30.0, 0]])
    assert hits(xy, square).tolist() == [True, False, False], "a trunk in a shape and one outside"
    z = Zones.__new__(Zones)
    z.track, z.zone = cKDTree(np.array([[30.0, 3], [30, 4]])), {"roof": square}
    assert z.clear(xy).tolist() == [False, True, False], "off a roof and off the track"
    assert count({"a": xy}, z) == {"a": {"crowns": 3, "track": 1, "roof": 1}}


if __name__ == "__main__":
    check()
    if "--check" not in sys.argv:
        main()
