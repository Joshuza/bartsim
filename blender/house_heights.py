"""Puts right the heights the lidar got wrong. From above, a tree over a shed reads as a shed as tall as the tree, a
tree over a roof as a tower on the house, and one gable fitted over a block with dozens of corners tears along its
edges. house_fronts.py asks here before it builds anything.

All limits are ASSUMED, chosen from the 12,345 near footprints so that what they change stands apart from the rest:
about 70 small buildings, 130 roof parts and a dozen towers. What is too tall for its width gets a common height.

  tools/lidar/.venv/bin/python blender/house_heights.py      runs the check
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from house_outlines import area  # noqa: E402

SMALL_M2, SLENDER, LOW_M, SHED_M = 65.0, 1.2, 4.0, 2.8  # a lone part no larger than this, taller than 1.2 times its width
SURE, SURE_M2 = 0.95, 30.0  # a stair tower really is slender: the lidar points agree on its flat top
UNIT_SLENDER, UNIT_LEAST_M, UNIT_M = 0.8, 3.0, 1.2  # plant and stair heads on a roof
HOUSE_M2, HOUSE_PART_M, DORMER_M2, VENT_M, DORMER_DOWN_M = 260.0, 1.2, 18.0, 0.5, 0.3  # a house has no plant: a small part this high on one is a tree
TOWER_LEAST_M, TOWER_MOST_M, PODIUM_M2, TOWER_M = 4.0, 20.0, 600.0, 3.0  # "upper" parts; a real tower stands on more, or is taller
CORNERS, TORN_M2 = 20, 400.0
BURIED_M, STOREY_LEFT_M = 1.0, 2.6


def shed_eave(bl: dict, ring: np.ndarray) -> float:
    """The top of the walls: a storey where the lidar's height is a tree's."""
    size, high = abs(area(ring)), bl["eave"] - bl["base"]
    if size < SMALL_M2 and high > max(LOW_M, SLENDER * size ** 0.5) and not (size > SURE_M2 and bl.get("agree", 0) >= SURE):
        return bl["base"] + SHED_M
    return bl["eave"]


def on_ground(bl: dict, ground: float | None) -> dict:
    """A building whose foot lies deep under the ground as it is drawn (a 10 m grid, so a bank reaches too far) starts at
    that ground instead. Its roof keeps the height the lidar gave it, unless hardly a storey is left: then the whole
    building stands higher."""
    if ground is None or ground - bl["base"] < BURIED_M:
        return bl
    least = min(bl["eave"] - bl["base"], STOREY_LEFT_M)
    up = max(0.0, ground + least - bl["eave"])
    return {**bl, "base": ground, "eave": bl["eave"] + up, "top": bl["top"] + up, "upper": [{**u, "eave": u["eave"] + up} for u in bl.get("upper", [])]}


def torn(bl: dict, ring: np.ndarray) -> bool:
    """One gable or one slope laid over a large block with many corners: better flat."""
    return bl["roof"] in ("gabled", "skillion") and len(ring) >= CORNERS and abs(area(ring)) > TORN_M2


def lowered(tris: np.ndarray, old: float, new: float) -> None:
    """Brings the corners at one height down to another, in place (the tile's own copy)."""
    z = tris[:, :, 2]
    z[np.abs(z - old) < 0.03] = new


def low_units(tris: np.ndarray, roof_top: float, size: float, pitched: bool = False) -> np.ndarray:
    """A building's roof parts with those too tall for their width brought down. Each part has one flat top;
    size: the building's ground area; pitched: roof_top is a ridge, which no dormer stands above."""
    tris = tris.copy()
    rise = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])[:, 2] / 2
    tops = tris[:, :, 2].max(1)
    for top in np.unique(tops[rise > 1e-3].round(2)):
        wide = rise[(np.abs(tops - top) < 0.03) & (rise > 1e-3)].sum() ** 0.5
        if pitched and top > roof_top:
            lowered(tris, top, roof_top - DORMER_DOWN_M)
            continue
        if size < HOUSE_M2 and wide ** 2 < DORMER_M2 and top - roof_top > HOUSE_PART_M:
            lowered(tris, top, roof_top + VENT_M)
            continue
        if top - roof_top > max(UNIT_LEAST_M, UNIT_SLENDER * wide):
            lowered(tris, top, roof_top + UNIT_M)
    return tris


def low_towers(bl: dict, ring: np.ndarray, roof: np.ndarray) -> tuple[list[dict], np.ndarray]:
    """(the building's upper parts, its roof triangles) with each slender "tower" on a small building brought down."""
    roof, uppers = roof.copy(), []
    for upper in bl["upper"]:
        wide, rise = abs(area(np.array(upper["outline"], float))) ** 0.5, upper["eave"] - upper["base"]
        if abs(area(ring)) < PODIUM_M2 and TOWER_LEAST_M < rise < TOWER_MOST_M and rise > wide:
            lowered(roof, upper["eave"], upper["base"] + TOWER_M)
            upper = {**upper, "eave": upper["base"] + TOWER_M}
        uppers.append(upper)
    return uppers, roof


def check() -> None:
    box = lambda w, d: np.array([[0, 0], [w, 0], [w, d], [0, d]], float)  # noqa: E731
    row = {"base": 10.0, "eave": 16.8, "agree": 0.6, "roof": "flat", "top": 16.8}
    assert shed_eave(row, box(2.6, 2.7)) == 12.8, "the tower beside the line at s 40756 is a shed"
    assert shed_eave(row, box(7.6, 12)) == 16.8, "a two-storey house keeps its height"
    assert shed_eave({**row, "eave": 28.0, "agree": 1.0}, box(6, 6.5)) == 28.0, "a stair tower keeps its height"
    assert on_ground(row, 10.5) is row and on_ground(row, None) is row
    dug, shed = on_ground(row, 12.5), on_ground({**row, "eave": 12.2, "top": 12.2}, 12.0)
    assert (dug["base"], dug["eave"]) == (12.5, 16.8), "a house in a bank starts higher and keeps its roof"
    assert shed["base"] == 12.0 and abs(shed["eave"] - 14.2) < 1e-9, "a shed stands on the bank, as tall as it was"
    top = np.array([[[0, 0, 24], [4, 0, 24], [4, 4, 24]], [[0, 0, 24], [4, 4, 24], [0, 4, 24]], [[0, 0, 14], [4, 0, 14], [4, 0, 24]]], float)
    assert low_units(top, 14.0, 900)[:, :, 2].max() == 15.2 and low_units(top, 22.0, 900)[:, :, 2].max() == 24.0
    assert low_units(top, 22.0, 120)[:, :, 2].max() == 22.5, "a house has no plant on its roof"
    assert low_units(top, 23.0, 120, True)[:, :, 2].max() == 22.7, "a dormer stays under the ridge"
    tall = {"outline": box(7, 7).tolist(), "base": 14.0, "eave": 23.5}
    uppers, roof = low_towers({"upper": [tall]}, box(12, 12), np.full((1, 3, 3), 23.5))
    assert uppers[0]["eave"] == 17.0 and roof[0, 0, 2] == 17.0 and tall["eave"] == 23.5
    assert low_towers({"upper": [tall]}, box(60, 60), np.zeros((0, 3, 3)))[0] == [tall], "a tower on a hotel stays"
    many = np.array([[np.cos(a) * 20, np.sin(a) * 20] for a in np.linspace(0, 6.1, 24)])
    assert torn({"roof": "gabled"}, many) and not torn({"roof": "gabled"}, box(30, 30)) and not torn({"roof": "hipped"}, many)
    print("house_heights: ok")


if __name__ == "__main__":
    check()
