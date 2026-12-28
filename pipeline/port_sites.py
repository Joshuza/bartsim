"""Sorts what pipeline/port_yards.py found in the Port of Oakland's yards into models for blender/landmarks_west_port.py,
and measures the big sheds that stand among the containers.

  nice -n 15 uv run --no-project --with duckdb --with numpy --with scipy --with shapely --with pillow python pipeline/port_sites.py UNITS.json
Reads  UNITS.json (port_yards.py), the building outlines and lidar of pipeline/landmark_sites.py, the plain buildings
       of data/open_air/west_oakland/plan_s*.json, and the landmarks already in assets/landmarks/landmarks.d.
Writes data/landmarks/sites_port.json, in the layout of landmark_sites.py. A yard carries its containers as "units"
       (middle x and y, height of the ground, degrees from east, length, tiers, carrier, paint, close to the track), where
       carrier is "" on the ground, "chassis" behind a truck or "wagon" on a track. "hide" lists the plain buildings to leave out,
       and "masts" the lamp masts and pylons (x, y, ground, height).
"""
import json
import sys

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon

import landmark_sites as sites
import port_yards as yards

YARD_UNITS = 650  # containers in one model
CLOSE_M = 130.0  # containers this near the track get their ribs and doors
UNDERPASS_Z = 2.0  # anything on ground lower than this is a lorry in the Seventh Street underpass, and is left out
UNDER = 0.25  # a plain block with this share of it under containers is one of them, as the lidar saw it
# The sheds by their OpenStreetMap way. The lidar is from before the warehouse of 2021 (way 1019902402).
SHEDS = {"port_centerpoint": ("CenterPoint Landing warehouse", [1019902402]), "port_cool": ("Cool Port Oakland", [1007227557]),
         "port_sheds": ("Sheds of the Union Pacific yard, West Oakland", [307039380, 307039381, 307039379, 307039386, 307039378, 307039387, 307039382]),
         "port_sheds_east": ("Sheds by the Nimitz Freeway, West Oakland yard", [250958275, 473066793, 473066690, 307039383]),
         "port_sheds_north": ("Sheds on Seventh Street, Port of Oakland", [471268304, 471268303, 473066698])}


def parts_of(units: list, most: int) -> list[list]:
    """Halves the yard across its longer side until no part holds more than `most`."""
    if len(units) <= most:
        return [units]
    xy = np.array([u[:2] for u in units])
    axis = int(np.argmax(np.ptp(xy, axis=0)))
    order = np.argsort(xy[:, axis])
    half = len(order) // 2
    return parts_of([units[k] for k in order[:half]], most) + parts_of([units[k] for k in order[half:]], most)


def plain_blocks() -> list[Polygon]:
    """The plain buildings the open-air tiles drew from the lidar alone: in these yards, mostly containers."""
    out = []
    for path in sorted((sites.LIDAR / "west_oakland").glob("plan_s*.json")):
        out += [Polygon(b["outline"]).buffer(0) for b in json.loads(path.read_text())["buildings"] if b.get("source") == "lidar_only"]
    return out


def outline_of(u: list) -> Polygon:
    box = shapely.box(u[0] - u[4] / 2, u[1] - 1.22, u[0] + u[4] / 2, u[1] + 1.22)
    return shapely.affinity.rotate(box, u[3], (u[0], u[1]))


def yard_sites(units: list, masts: list) -> dict:
    line = json.loads((sites.ROOT / "assets/sf/centerline_red.json").read_text())["points"]
    track, rails = LineString([p[1:3] for p in line if 17300 < p[0] < 20200]), yards.rails()
    for geometry in (track, rails):
        shapely.prepare(geometry)
    rows = []
    for u in units:
        if u[2] < UNDERPASS_Z:
            continue
        here = Point(u[:2])
        carrier = "wagon" if rails.contains(here) else "chassis" if u[6] else ""
        rows.append([*u[:6], carrier, u[7], int(track.dwithin(here, CLOSE_M))])
    out, blocks = {}, [b for b in plain_blocks() if yards.YARDS.intersects(b)]
    standing = [outline_of(u) for u in rows]
    tree = shapely.STRtree(standing)
    covered = [b for b in blocks if sum(b.intersection(standing[k]).area for k in tree.query(b)) > UNDER * b.area]
    for n, part in enumerate(parts_of(rows, YARD_UNITS), 1):
        xy = np.array([u[:2] for u in part])
        lo, hi = xy.min(0), xy.max(0)
        mine = [b for b in covered if shapely.box(*lo, *hi).contains(b.centroid)]
        covered = [b for b in covered if b not in mine]
        out[f"port_yard_{n:02d}"] = {
            "name": f"Port of Oakland container yard {n}", "slope": None, "at": np.round((lo + hi) / 2, 2).tolist(), "parts": [], "units": part,
            "ground": round(float(np.median([u[2] for u in part])), 2), "hide": [np.round(shapely.get_coordinates(b)[:-1], 2).tolist() for b in mine], "masts": []}
    for mast in masts:  # with the yard that has a container nearest to it
        nearest = min(out.values(), key=lambda s: min(np.hypot(u[0] - mast[0], u[1] - mast[1]) for u in s["units"]))
        nearest["masts"].append(mast)
    print(f"{len(out)} yards; {sum(len(s['hide']) for s in out.values())} of {len(blocks)} plain blocks stand under containers, {len(covered)} of them between yards")
    return out


def roof_heights(ring: list, ground: float) -> dict | None:
    """Height above the ground of the roof along its edge and along its middle, from the lidar."""
    shape = Polygon(ring)
    gx, gy = np.meshgrid(np.arange(shape.bounds[0], shape.bounds[2]), np.arange(shape.bounds[1], shape.bounds[3]))
    edge = min(6.0, shape.area / shape.length)
    for g in sites.grids():
        a, b, c, d = g["box"]
        if not (a <= shape.bounds[0] and b <= shape.bounds[1] and c >= shape.bounds[2] and d >= shape.bounds[3]):
            continue
        top = sites.grid(g["path"])[0]
        z = top[sites.rows_of(gy, g), ((gx - a) / g["cell"]).astype(int)] - ground
        from_wall = shapely.distance(shapely.points(gx, gy), shape.exterior)
        inside = shapely.contains_xy(shape, gx, gy) & np.isfinite(z) & (z > 2)
        rim, middle = inside & (from_wall > 1) & (from_wall < 0.45 * edge + 1), inside & (from_wall > 0.75 * from_wall[inside].max())
        return {"eave": round(float(np.median(z[rim])), 1), "ridge": round(float(np.median(z[middle])), 1)}
    return None


def main() -> None:
    with open(sys.argv[1]) as f:
        found = json.load(f)
    out = yard_sites(found["units"], found["masts"])
    for key, (name, ways) in SHEDS.items():
        out[key] = sites.site(key, {"name": name, "osm": ways})
        for p in out[key]["parts"]:
            p["roof"] = roof_heights(p["outline"], p["ground"])
            print(key, p["osm"], p["area"], p["ground"], p["roof"], p["lidar"] and p["lidar"]["top"])
    # yards traced by eye from the aerial, where the lidar was flown over an empty lot; one tier each is assumed
    out |= json.loads((sites.OUT / "traced_yards.json").read_text())
    (sites.OUT / "sites_port.json").write_text(json.dumps(out) + "\n")


if __name__ == "__main__":
    main()
