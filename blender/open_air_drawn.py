"""Which OSM footprints the open-air tiles answer for (pipeline/open_air_plan.py writes them into
data/open_air/<stretch>/plan_s<a>.json): the ones they draw, near band and mid band alike, and the
ones they leave out on purpose ("left_out": the lidar shows nothing standing there, or the outline
reaches onto the track bed). The older ground builds that also draw buildings as blocks,
blender/build_far_terrain.py and blender/build_red_ground.py, skip all of these, so no building is
drawn twice and none the lidar found gone comes back.

The landmark models (blender/landmarks_east.py, landmarks_west.py) stand on some of the same footprints: the tiles
leave those out (without_landmarks), and with them the trucks and trees in mid-street that the lidar took for
buildings (data/open_air/street_things.json, found by pipeline/check_buildings.py, and 14 more on streets and car parks
picked by eye over the aerial photo), and the patches no map knows
that are green from above: trees and hedges (107 of 508, looked at one by one over the aerial photo). GONE lists the
buildings a later film shows to be no longer there.

  python3 blender/open_air_drawn.py      prints how many footprints each stretch draws
"""
import json
from pathlib import Path

import numpy as np

from house_places import inside

ROOT = Path(__file__).resolve().parent.parent
PLANS, LANDMARKS = ROOT / "data" / "open_air", ROOT / "assets" / "landmarks" / "landmarks.json"
STREET_THINGS = PLANS / "street_things.json"


def drawn_by_open_air() -> set[int]:
    """OSM way ids of every footprint the open-air plans draw or leave out (relations, "r...", are not
    blocks elsewhere)."""
    ids = set()
    for path in PLANS.glob("*/plan_s*.json"):
        plan = json.loads(path.read_text())
        names = [b["id"] for b in plan["buildings"]] + plan.get("left_out", [])
        ids |= {int(n[1:]) for n in names if n.startswith("w")}
    return ids


# On the map and in the lidar, but not there when BART filmed its Cab Cam (youtube yYVpPqd66FA). At 439.9 s, s 40400 before
# Richmond, the film shows bare ground where the map has two round buildings 7 m wide beside the track.
GONE = {"w481792199", "w481792268"}

LEAFY = 6  # how much greener than grey a roof is: below this the aerial shows sheds and trailers, above it crowns


def leafy(row: dict) -> bool:
    """Known to the lidar alone, and green in the aerial photo: a tree."""
    r, g, b = row.get("roof_rgb") or (0, 0, 0)
    return row["id"].startswith("l") and 2 * g - r - b >= LEAFY


def middle(row: dict) -> tuple[int, int] | None:
    """Where a building stands, to the metre. A patch no map names is known by this: its number changes with every new plan."""
    return tuple(int(round(v)) for v in np.mean(row["outline"], 0)) if "outline" in row else None


def landmark_grounds() -> list[np.ndarray]:
    """The outlines the landmark models stand on ("hide" in their list)."""
    if not LANDMARKS.exists():
        raise SystemExit(f"open_air_drawn: {LANDMARKS} is missing, so landmarks would stand inside plain buildings")
    return [np.array(ring, float) for mark in json.loads(LANDMARKS.read_text())["landmarks"] for ring in mark.get("hide", [])]


def without_landmarks(plan: dict, geo: dict, grounds: list | None = None) -> dict:
    """The plan's arrays (tris, part, owner, rgb) without the buildings a landmark model replaces, which are also
    taken out of plan["buildings"]. A building goes when most of it lies on a landmark's ground."""
    grounds = landmark_grounds() if grounds is None else grounds
    rows, owner = plan["buildings"], geo["owner"]
    if not STREET_THINGS.exists():
        raise SystemExit(f"open_air_drawn: {STREET_THINGS} is missing: put [] in it and run pipeline/check_buildings.py --planned, which fills it")
    things = {tuple(at) for at in json.loads(STREET_THINGS.read_text())}
    keep = np.ones(len(rows), bool)
    for i, row in enumerate(rows):
        if row["id"] in GONE or leafy(row) or row["id"].startswith("l") and middle(row) in things:
            keep[i] = False
            continue
        mine = geo["tris"][owner == i][:, :, :2].reshape(-1, 2) if grounds else np.zeros((0, 2))
        points = np.array(row["outline"], float) if "outline" in row else mine
        if not len(points):
            continue
        centre = points.mean(0)
        points = np.vstack([centre + 0.9 * (points - centre)])  # a shared wall's corners lie on the edge itself
        near = [g for g in grounds if (g.min(0) < points.max(0)).all() and (g.max(0) > points.min(0)).all()]
        keep[i] = not any(inside(points, g).mean() > 0.5 for g in near)
    plan["buildings"] = [row for row, k in zip(rows, keep) if k]
    new = np.cumsum(keep) - 1
    stays = keep[owner]
    return {**{k: v[stays] for k, v in geo.items()}, "owner": new[owner[stays]].astype(owner.dtype)}


def check() -> None:
    box = lambda x: [[x, 0], [x + 8, 0], [x + 8, 9], [x, 9]]  # noqa: E731
    plan = {"buildings": [{"id": "a", "outline": box(0)}, {"id": "b", "outline": box(8)}, {"id": "l3", "outline": box(16)}]}
    geo = {"tris": np.zeros((3, 3, 3)), "part": np.arange(3), "owner": np.array([0, 1, 2])}
    assert leafy({"id": "l1", "roof_rgb": [60, 72, 70]}) and not leafy({"id": "l1", "roof_rgb": [110, 112, 110]}) and not leafy({"id": "w1", "roof_rgb": [60, 72, 60]})
    gone = {"buildings": [{"id": min(GONE), "outline": box(0)}, {"id": "b", "outline": box(8)}]}
    assert without_landmarks(gone, {"owner": np.array([0, 1])}, [])["owner"].tolist() == [0] and gone["buildings"][0]["id"] == "b"
    out = without_landmarks(plan, geo, [np.array(box(8), float)])
    assert [b["id"] for b in plan["buildings"]] == ["a", "l3"] and out["part"].tolist() == [0, 2] and out["owner"].tolist() == [0, 1]


if __name__ == "__main__":
    check()
    for stretch in sorted(p for p in PLANS.iterdir() if any(p.glob("plan_s*.json"))):
        n = sum(len(json.loads(f.read_text())["buildings"]) for f in stretch.glob("plan_s*.json"))
        print(f"{stretch.name}: {n} footprints")
    print(f"{len(drawn_by_open_air())} way ids in all")
