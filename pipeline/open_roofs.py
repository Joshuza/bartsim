"""The roofs on posts among the ground tiles' buildings: petrol stations, bus shelters, bike racks, walkways.

OpenStreetMap calls them building=roof or building=carport and gives no height, so blender/build_red_ground.py drew each
as a closed block 7 m tall. This writes how high each stands over its ground, and the builder puts it on posts.

  height   the middle of the lidar's returns inside the outline, where that is a height such a roof has (LOW_M to HIGH_M)
  or else  ASSUMED: SHELTER_M for a shelter or a bike rack, STATION_M for the others. The lidar misses roofs built after it
           and small ones, and over a few it sees the building they lean on
  null     NOTHING_THERE: the map has an outline, but the lidar, the aerial photo and a photo from the street show no roof

  tools/lidar/.venv/bin/python pipeline/open_roofs.py            writes data/red_line/ground/open_roofs.json {way: height or null}
  tools/lidar/.venv/bin/python pipeline/open_roofs.py --check    says what it would write

Sources: OpenStreetMap (ODbL) and the lidar, both already in data/open_air."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import shapely

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / "blender")]
import landmark_sites as sites  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
GROUND, MAPS = ROOT / "data" / "red_line" / "ground", ROOT / "data"
OUT = GROUND / "open_roofs.json"
OPEN = {"roof", "carport"}
SHELTERS = {"shelter", "bicycle_parking"}
LOW_M, HIGH_M, SHELTER_M, STATION_M = 2.4, 9.0, 2.8, 4.6
LEAST_CELLS = 4
NOTHING_THERE = {
    550236597,   # along the wall of Daly City's east busway: lidar 0.2 m; Commons "East busway at Daly City station, March 2018"
    1390500777,  # a paved court in Oakland, s 22000: lidar 0.2 m, and open paving in the aerial photo
}


def mapped() -> dict[int, dict]:
    """The tags of every open roof on the maps we fetched."""
    found = {}
    for path in sorted([*MAPS.glob("*/cache/*.json"), *GROUND.parent.rglob("*osm*.json")]):
        if path.name.endswith(".meta.json"):
            continue
        d = json.loads(path.read_text())
        for e in d.get("elements", []) if isinstance(d, dict) else []:
            if e["type"] == "way" and e.get("tags", {}).get("building") in OPEN:
                found[e["id"]] = e["tags"]
    return found


def lidar_height(outline: list, base: float) -> float | None:
    """The middle height over the ground of what the lidar saw inside an outline."""
    shape = shapely.Polygon(outline).buffer(-0.5)
    if shape.is_empty:
        return None
    x0, y0, x1, y1 = shape.bounds
    for g in sites.grids():
        a, b, c, d = g["box"]
        if not (a <= x0 and b <= y0 and c >= x1 and d >= y1):
            continue
        x, y = np.meshgrid(np.arange(x0, x1, g["cell"]), np.arange(y0, y1, g["cell"]))
        on = shapely.contains_xy(shape, x, y)
        top = sites.grid(g["path"])[0][sites.rows_of(y[on], g), ((x[on] - a) / g["cell"]).astype(int)]
        top = top[np.isfinite(top)]
        if len(top) >= LEAST_CELLS:
            return float(np.median(top)) - base
    return None


def height(way: int, tags: dict, seen: float | None) -> float | None:
    if way in NOTHING_THERE:
        return None
    if seen is not None and LOW_M <= seen <= HIGH_M:
        return round(seen, 1)
    return SHELTER_M if tags.get("amenity") in SHELTERS else STATION_M


def main() -> None:
    assert height(550236597, {}, 5.0) is None and height(1, {}, 5.04) == 5.0 and height(1, {"amenity": "shelter"}, 12.9) == SHELTER_M and height(1, {}, None) == STATION_M
    tags, out = mapped(), {}
    for f in sorted(GROUND.glob("near_s*.json")):
        tile = json.loads(f.read_text())
        for b in tile.get("buildings", []) if isinstance(tile, dict) else []:
            way = b["osm_way"]
            if way in tags:
                out[way] = height(way, tags[way], lidar_height(b["outline"], b["base"]))
    if not out:
        raise SystemExit("open_roofs: no open roofs among the ground tiles' buildings; are the maps in data/open_air/cache?")
    print(f"open_roofs: {len(out)} roofs, {sum(h is None for h in out.values())} left out")
    if "--check" not in sys.argv:
        OUT.write_text(json.dumps(dict(sorted(out.items())), indent=0) + "\n")


if __name__ == "__main__":
    main()
