"""What the untagged buildings beside the line are used for: shops and workshops among them.

Most buildings on the map carry no use (building=yes), so the low shops of San Pablo Avenue were drawn as flats. Three
things on the same map tell, in this order:
  1. a shop, a restaurant, an office or a workshop mapped as a point inside the outline or up to AT_DOOR_M from it
  2. the land it stands on: industrial, or retail and commercial
  3. San Pablo Avenue itself, north of Berkeley: a low building right on the avenue is a shop. ASSUMED of any one
     building; of the 17 with a mapped use there 14 are shops. In West Oakland most of them are houses, so not there.
Two more override what the plan guessed from the size alone:
  4. the grounds of a hospital, a school, a court, a library or a town hall: a large building there has office windows,
     and none of the workshops' roll-up doors (civic_*.json)
  5. BY_HAND: what the map does not say, such as roofs on posts that the lidar saw as closed blocks
A tall one (over LOW_STOREYS) stays what its height says, and so does every building the map or the plan has a use for.

  tools/lidar/.venv/bin/python pipeline/building_uses.py [DIR]      writes blender/building_uses.json {id: "shop", "works", "office" or "canopy"}; DIR holds uses_*.json and civic_*.json
  tools/lidar/.venv/bin/python pipeline/building_uses.py --check

Source: OpenStreetMap (ODbL) by the Overpass API, data/open_air/cache/uses_*.json and civic_*.json."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import shapely

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / "blender")]
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "blender" / "building_uses.json"
POINTS = ROOT / "data" / "open_air" / "cache"
AT_DOOR_M, LOW_STOREYS, LEAST_M2 = 2.0, 2, 60.0
WORKS_M2 = 150.0  # a craft in a smaller one is done at home, and the house looks like a house
AVENUE, AVENUE_ON, ON_AVENUE_M = "San Pablo Avenue", "red_north", 24.0  # the avenue is about 22 m between its kerbs, with 3 m of pavement; from its middle line
CIVIC_M2, CIVIC_HIGH_M = 150.0, 3.0  # a smaller or lower one on such grounds is a shed
BY_HAND = {  # read off the aerial photo (USDA NAIP) and the addresses on the map
    **dict.fromkeys(("l-3331_-4707_30", "l-3331_-4707_31", "l-3331_-4707_43"), "canopy"),  # solar roofs over a car park at Daly City
    **dict.fromkeys(("w150123919", "w150123924"), "office"),  # the George D. Carroll Courthouse in Richmond and the block beside it
    **dict.fromkeys(("l14542_10144_113", "l14394_10640_45"), "office"),  # Children's Hospital, 747 52nd Street, Oakland
    **dict.fromkeys(("w394485429", "w473072861"), "works"),  # one hall with the workshop beside them, at Fifth and Union in West Oakland
    "w338402053": "works",  # Temescal Brewing, 621 4th Street, Oakland (craft=brewery on the map): one bay of a block of warehouses
}
WORKSHOPS = {"car_repair", "car_parts", "tyres", "storage_rental", "trade", "car_wash", "glaziery", "motorcycle_repair"}


def use_of(tags: dict) -> str | None:
    """What a mapped point or area says of the building it is in."""
    if "craft" in tags or tags.get("shop") in WORKSHOPS or tags.get("amenity") == "car_wash" or tags.get("landuse") == "industrial":
        return "works"
    if {"shop", "amenity", "office"} & tags.keys() or tags.get("landuse") in ("retail", "commercial"):
        return "shop"
    return None


def used(shape: shapely.Geometry, storeys: int, points: shapely.STRtree, said: list[str], land: shapely.STRtree, land_use: list[str], avenue: shapely.Geometry) -> tuple[str, str] | None:
    """(use, what tells it) of an untagged building."""
    if storeys > LOW_STOREYS or shape.area < LEAST_M2:
        return None
    inside = [said[k] for k in points.query(shape, predicate="dwithin", distance=AT_DOOR_M)]
    if inside:
        use = Counter(inside).most_common(1)[0][0]
        return (use, "point") if use == "shop" or shape.area >= WORKS_M2 else None
    on = [land_use[k] for k in land.query(shape.centroid, predicate="within")]
    if on:
        return on[0], "land"
    return ("shop", "avenue") if avenue.distance(shape) < ON_AVENUE_M else None


def read(line, points_in: Path) -> tuple:  # noqa: ANN001
    """The mapped points and their uses, the land and its uses, and the avenue, in the game's metres."""
    import open_air_data as oa
    import street_surfaces as streets
    points, said, land, land_use = [], [], [], []
    for e in (e for f in sorted(points_in.glob("uses_*.json")) for e in json.loads(f.read_text())["elements"]):
        use = use_of(e["tags"])
        if use is None:
            continue
        xy = oa.way_xy(line, e["geometry"] if e["type"] == "way" else [{"lat": e["lat"], "lon": e["lon"]}])
        if "landuse" in e["tags"]:
            if len(xy) > 3:
                land.append(shapely.make_valid(shapely.Polygon(xy)))
                land_use.append(use)
        else:
            points.append(shapely.Point(xy.mean(0)))
            said.append(use)
    avenue = shapely.union_all([shapely.LineString(xy) for tags, xy in streets.all_ways(line)[0] if tags.get("name") == AVENUE])
    return shapely.STRtree(points), said, shapely.STRtree(land), land_use, avenue


def civic(line, points_in: Path) -> shapely.Geometry:  # noqa: ANN001
    """The grounds of the public buildings. A relation's outer ways are joined into rings."""
    import open_air_data as oa
    rings, loose = [], []
    for e in (e for f in sorted(points_in.glob("civic_*.json")) for e in json.loads(f.read_text())["elements"]):
        if e["type"] == "way":
            rings.append(oa.way_xy(line, e["geometry"]))
        else:
            loose += [shapely.LineString(oa.way_xy(line, m["geometry"])) for m in e.get("members", ()) if m.get("geometry") and m["role"] == "outer"]
    grounds = [shapely.make_valid(shapely.Polygon(r)) for r in rings if len(r) > 3] + list(shapely.polygonize(loose).geoms)
    return shapely.union_all(grounds)


def check() -> None:
    square = lambda x, d=12: shapely.box(x, 0, x + d, d)  # noqa: E731
    world = shapely.STRtree([shapely.Point(5, 5)]), ["works"], shapely.STRtree([shapely.box(90, -10, 130, 40)]), ["shop"], shapely.LineString([(200, -50), (200, 50)])
    assert used(square(0, 13), 1, *world) == ("works", "point") and used(square(0), 1, *world) is None and used(square(100), 2, *world) == ("shop", "land")
    assert used(square(180), 2, *world) == ("shop", "avenue") and used(square(180), 4, *world) is None and used(square(50), 1, *world) is None
    assert use_of({"shop": "tyres"}) == "works" and use_of({"amenity": "cafe"}) == "shop" and use_of({"landuse": "residential"}) is None
    print("building_uses: ok")


def main(points_in: Path = POINTS) -> None:
    import red_line_ground as rg
    line = rg.Line()
    world, grounds, out, how = read(line, points_in), civic(line, points_in), dict(BY_HAND), Counter()
    shapely.prepare(grounds)
    if not world[1]:
        raise SystemExit(f"no mapped uses in {points_in}/uses_*.json")
    for f in sorted((ROOT / "data" / "open_air").glob("*/plan_s*.json")):
        avenue = world[4] if f.parent.name == AVENUE_ON else shapely.Point(1e9, 1e9)
        for b in json.loads(f.read_text())["buildings"]:
            if "outline" not in b or b.get("face") or b["id"] in BY_HAND:
                continue
            shape = shapely.make_valid(shapely.Polygon(b["outline"]))
            if b["type"] == "yes" and not b["shop"] and shape.area > CIVIC_M2 and b["eave"] - b["base"] > CIVIC_HIGH_M and grounds.contains(shape.centroid):
                out[b["id"]] = "office"
                how["office", "grounds"] += 1
                continue
            if b["id"][0] == "l":
                continue
            if b["type"] != "yes" or b["shop"] or b["works"]:
                continue
            if found := used(shape, b["storeys"], *world[:4], avenue):
                out[b["id"]] = found[0]
                how[found] += 1
    OUT.write_text(json.dumps(dict(sorted(out.items())), indent=0) + "\n")
    print(f"{len(out)} buildings: {dict(how)}")


if __name__ == "__main__":
    check()
    if "--check" not in sys.argv:
        main(*map(Path, sys.argv[1:]))
