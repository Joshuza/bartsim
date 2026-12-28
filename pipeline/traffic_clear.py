"""Finds road cars that drive or stand inside something solid: a tunnel, a station, a column of the aerial track or
the concrete of a freeway. road_traffic.py --check fails if there is one.

  tools/lidar/.venv/bin/python pipeline/traffic_clear.py [road_traffic.json]   lists every place

A car is taken as a box HALF_W_M to each side of its lane's middle, from LOW_M to HIGH_M over its road: a small car
from its sill to its roof. The box is run along the lane and tried against the triangles of the models the sim draws
(assets/sf/models.json), by the separating axis test: two convex shapes are apart if there is a line on which their
shadows do not meet (https://en.wikipedia.org/wiki/Hyperplane_separation_theorem).
"""
from __future__ import annotations

import functools
import json
import sys
from collections import Counter
from pathlib import Path
from typing import NamedTuple

import numpy as np
import shapely
from scipy.spatial import cKDTree

from check_track import accessor, read_glb, world_matrices
from lane_network import Mouth

SF = Path(__file__).resolve().parent.parent / "assets" / "sf"
HALF_W_M, LOW_M, HIGH_M = 0.9, 0.45, 1.97  # HIGH_M: a pickup's roof, so no car goes under a deck too low for one
PARKED_HALF_M = 2.9   # ahead of and behind a parked car's middle: the longest are 5.8 m
ROAD = "oa_freeway_road"
# Not solid: leaves hang over streets, and fences, poles and rails are checked elsewhere.
SOLID = ("wo_column", "oa_freeway_", "oa_bank", "stn_")
SEEN_M = 250.0        # further from the track than this a car is a few pixels long, and what it passes through cannot be seen
DARK_DEEP_M, DARK_HIGH_M = 30.0, 2.0  # a car is let off in a tunnel's dark this far past its panel at most, and this near its road's height:
                                      # the portal's concrete reaches 21 m in at Daly City
MOUTH_DARK_M, MOUTH_SPARE_M = 2.5, 0.4  # blender/build_open_air_freeway.py: a tunnel mouth's dark panel stands this far past the
                      # road's end, and its edges this far out of the road's sides
NEAR_M = 8.0          # hits of one lane nearer to each other than this are one place


class Boxes(NamedTuple):
    """The room cars take up: from `start` (east, north and the road's height) `length` metres along `way`, with
    the road's `rise` in a metre. `who` is the lane's number, or -1 - the parked car's; `at` metres along the lane."""
    start: np.ndarray
    way: np.ndarray
    length: np.ndarray
    rise: np.ndarray
    who: np.ndarray
    at: np.ndarray


def lane_boxes(lanes: list[dict]) -> Boxes:
    parts = []
    for n, lane in enumerate(lanes):
        p = np.array(lane["points"], float).reshape(-1, 4)[:, :3]
        if lane.get("ground"):  # the street as drawn, where the cars go (car_ground.py)
            under = np.array(lane["ground"], float).reshape(-1, 3)
            own = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
            along = np.union1d(own, under[(under[:, 0] < own[-1]), 0])  # the street dips and climbs between the lane's own points
            p = np.column_stack([np.interp(along, own, column) for column in p.T])
            p[:, 2] += np.interp(along, under[:, 0], under[:, 1] / 100)
        step = np.diff(p, axis=0)
        flat = np.hypot(step[:, 0], step[:, 1])
        ok = flat > 1e-3
        at = np.r_[0.0, np.cumsum(np.linalg.norm(step, axis=1))][:-1]
        parts.append((p[:-1][ok], step[ok, :2] / flat[ok, None], flat[ok], step[ok, 2] / flat[ok], np.full(ok.sum(), n), at[ok]))
    return Boxes(*(np.concatenate(part) for part in zip(*parts)))


def parked_boxes(parked: list[int], stride: int) -> Boxes:
    car = np.array(parked, float).reshape(-1, stride)
    turn, rise = np.radians(car[:, 3]), car[:, 4] / 1000
    way = np.column_stack([np.cos(turn), np.sin(turn)])
    start = np.column_stack([car[:, :2] / 10 - way * PARKED_HALF_M, car[:, 2] / 100 - rise * PARKED_HALF_M])
    n = len(car)
    return Boxes(start, way, np.full(n, 2 * PARKED_HALF_M), rise, -1 - np.arange(n), np.zeros(n))


def triangles(path: Path) -> list[tuple[str, np.ndarray]]:
    """(material, triangles as metres east, north and up) of a model; its own axes are east, up and south."""
    doc, blob = read_glb(path)
    out = []
    for mesh, m in world_matrices(doc):
        for prim in doc["meshes"][mesh]["primitives"]:
            p = accessor(doc, blob, prim["attributes"]["POSITION"]).astype(float) @ m[:3, :3].T + m[:3, 3]
            order = accessor(doc, blob, prim["indices"]).ravel() if "indices" in prim else np.arange(len(p))
            name = doc["materials"][prim["material"]]["name"] if "material" in prim else ""
            out.append((name, np.column_stack([p[:, 0], -p[:, 2], p[:, 1]])[order].reshape(-1, 3, 3)))
    return out


def meets(tri: np.ndarray, half: np.ndarray) -> np.ndarray:
    """Which triangles (n, 3, 3) reach into the boxes round the origin with these half sizes (n, 3)."""
    edges = np.roll(tri, -1, axis=1) - tri
    sides = np.broadcast_to(np.eye(3), (len(tri), 3, 3))
    crossed = np.cross(edges[:, :, None, :], sides[:, None, :, :]).reshape(-1, 9, 3)
    axes = np.concatenate([sides, np.cross(edges[:, 0], edges[:, 1])[:, None], crossed], axis=1)
    shadow = np.einsum("nak,nvk->nav", axes, tri)
    reach = np.einsum("nak,nk->na", np.abs(axes), half)
    return ((shadow.min(axis=2) <= reach) & (shadow.max(axis=2) >= -reach)).all(axis=1)


def spans(tri: np.ndarray) -> np.ndarray:
    """The ground each triangle spans, east to west and north to south."""
    return shapely.box(*tri[..., :2].min(axis=1).T, *tri[..., :2].max(axis=1).T)


def struck(tri: np.ndarray, cars: Boxes, pairs: np.ndarray, half_w: float = HALF_W_M) -> tuple[np.ndarray, np.ndarray]:
    """The (triangle, car box) pairs that meet, of those whose spans() and plans() do. half_w: half the cars' width."""
    k, c = pairs
    low, high = tri[k, :, 2].min(axis=1), tri[k, :, 2].max(axis=1)
    road = np.sort(np.column_stack([cars.start[c, 2], cars.start[c, 2] + cars.rise[c] * cars.length[c]]), axis=1)
    ok = (high > road[:, 0] + LOW_M) & (low < road[:, 1] + HIGH_M)
    k, c = k[ok], c[ok]
    rel = tri[k] - cars.start[c][:, None]
    way = cars.way[c][:, None]
    ahead = (rel[..., :2] * way).sum(axis=2)
    left = rel[..., 1] * way[..., 0] - rel[..., 0] * way[..., 1]
    up = rel[..., 2] - ahead * cars.rise[c][:, None]
    half = np.column_stack([cars.length[c] / 2, np.full(len(c), half_w), np.full(len(c), (HIGH_M - LOW_M) / 2)])
    inside = meets(np.stack([ahead - half[:, :1], left, up - (LOW_M + HIGH_M) / 2], axis=2), half)
    return k[inside], c[inside]


def plans(cars: Boxes, half_w: float = HALF_W_M) -> np.ndarray:
    """The ground each car box covers."""
    side = np.column_stack([-cars.way[:, 1], cars.way[:, 0]]) * half_w
    a, b = cars.start[:, :2], cars.start[:, :2] + cars.way * cars.length[:, None]
    return shapely.polygons(np.stack([a - side, b - side, b + side, a + side], axis=1))


def models() -> list[tuple[str, Path]]:
    """(kind, file) of the models a car could run into. The ground and its trees are not among them."""
    rows = json.loads((SF / "models.json").read_text())["models"]
    return [(m["kind"], SF.parent / m["url"]) for m in rows
            if m["kind"] in ("tunnel", "station", "above_ground") and not any(w in m["url"] for w in ("ground_red", "trees"))]


def is_solid(kind: str, material: str) -> bool:
    """Whether no car may be in it: anything of a tunnel, a station's structure, aerial columns and freeways."""
    return kind == "tunnel" or material.startswith(SOLID)


def hits(*groups: Boxes) -> list[dict]:
    """Every place where a car meets a model."""
    cars = Boxes(*(np.concatenate(part) for part in zip(*groups)))
    tree, out = shapely.STRtree(plans(cars)), []
    for kind, path in models():
        for material, tri in triangles(path):
            one_each = {int(c): int(k) for k, c in zip(*struck(tri, cars, tree.query(spans(tri))))}  # one triangle for each car
            for c, k in one_each.items():
                low, high = tri[k][:, 2].min() - cars.start[c, 2], tri[k][:, 2].max() - cars.start[c, 2]
                out.append({"who": int(cars.who[c]), "at": float(cars.at[c]), "long": float(cars.length[c]), "xyz": cars.start[c],
                            "what": f"{path.stem}/{material}", "solid": is_solid(kind, material), "low": low, "high": high})
    return sorted(out, key=lambda h: (h["who"], h["at"]))


def all_hits(traffic: dict) -> list[dict]:
    """Every place where a moving or a parked car of road_traffic.json meets a model."""
    return hits(lane_boxes(traffic["lanes"]), parked_boxes(traffic["parked"], traffic["stride"]))


def stands_free(parked: np.ndarray) -> np.ndarray:
    """Which parked cars (rows as in road_traffic.json) are in no model at all, not even a fence or a tree."""
    ok = np.ones(len(parked), bool)
    ok[[-1 - h["who"] for h in hits(parked_boxes(parked, parked.shape[1]))]] = False
    return ok


def places(found: list[dict]) -> list[list[dict]]:
    """The hits of one lane that follow on each other, together."""
    out: list[list[dict]] = []
    for h in found:
        last = out[-1][-1] if out else None
        if last and last["who"] == h["who"] and h["at"] - last["at"] - last["long"] < NEAR_M:
            out[-1].append(h)
        else:
            out.append([h])
    return out


def listed(found: list[dict]) -> list[str]:
    red = np.array(json.loads((SF / "centerline_red.json").read_text())["points"])
    track = cKDTree(red[:, 1:3])
    rows = []
    for g in places(found):
        off, k = track.query(g[0]["xyz"][:2])
        who = f"lane {g[0]['who']}" if g[0]["who"] >= 0 else "parked"
        x, y, z = g[0]["xyz"]
        what = ", ".join(f"{w} {n}" for w, n in Counter(h["what"] for h in g).most_common(4))
        rows.append((red[k, 0], f"s {red[k, 0]:6.0f} off {off:4.0f} {who:8s} {g[0]['at']:5.0f} to {g[-1]['at'] + g[-1]['long']:5.0f} m at {x:.0f} {y:.0f}, road {z:.1f}, rail {red[k, 3]:.1f} | {what}"))
    return [text for _, text in sorted(rows)]


def open_line(name: str) -> np.ndarray:
    """(east, north) of a track's centre line."""
    return np.array(json.loads((SF / f"centerline_{name}.json").read_text())["points"])[:, 1:3]


@functools.cache
def _lines_tree() -> cKDTree:
    return cKDTree(np.vstack([open_line(name) for name in ("red", "red_other", "red_millbrae")]))


def off_lines(xyz: np.ndarray) -> np.ndarray:
    """How far places are from our tracks, the Millbrae leg and the tunnels too. Within SEEN_M a car can be seen from a
    train; lane_room breaks lanes off by this same measure, so a lane it lets be passes check()."""
    return _lines_tree().query(np.asarray(xyz)[..., :2])[0]


def mouth_of(c: dict) -> tuple[np.ndarray, np.ndarray, float, float]:
    """For a carriageway of a freeway.json that runs into a tunnel the models close ("mouth"): the middle of its dark panel,
    the way into the tunnel, the road's height at its end and half the panel's width."""
    e = c["mouth"]
    end, before = np.array(c["points"][e][:3], float), np.array(c["points"][1 if e == 0 else -2][:2], float)
    into = (end[:2] - before) / np.hypot(*(end[:2] - before))
    return end[:2] + MOUTH_DARK_M * into, into, float(end[2]), c["width"] / 2 + MOUTH_SPARE_M


@functools.cache
def freeway_mouths() -> list[tuple[Mouth, int]]:
    """Every tunnel mouth of the freeway plans, with the end of its carriageway it is at (-1: the road goes in, 0: it comes out)."""
    plans = sorted((SF.parent.parent / "data" / "open_air").glob("*/freeway.json"))
    return [(Mouth(*mouth_of(c)), c["mouth"]) for plan in plans for c in json.loads(plan.read_text())["carriageways"] if "mouth" in c]


def in_the_dark(hit: dict) -> bool:
    """Whether a hit is a car that goes through a tunnel's dark panel, inside its edges, at its road's height and no deeper
    than DARK_DEEP_M behind it."""
    for m, _ in freeway_mouths():
        (past,), (left,) = m.place(hit["xyz"])
        if -hit["long"] <= past <= DARK_DEEP_M and abs(left) < m.half - HALF_W_M and abs(hit["xyz"][2] - m.z) < DARK_HIGH_M:
            return True
    return False


def check(traffic: dict) -> None:
    """Fails if a moving or parked car that can be seen from the track is in something solid, but for the dark of a tunnel."""
    found = listed([h for h in all_hits(traffic) if h["solid"] and off_lines(h["xyz"]) < SEEN_M and not in_the_dark(h)])
    assert not found, "\n".join([f"{len(found)} places where cars are inside something solid", *found])


def self_check() -> None:
    road = lane_boxes([{"points": [0, 0, 5, 30, 100, 0, 15, 30]}])  # ten up in a hundred
    wall = lambda x, y, z: np.array([[[x, y - 3, z], [x, y + 3, z], [x, y, z + 2]]], float)  # noqa: E731
    met = lambda t, cars=road: len(struck(t, cars, shapely.STRtree(plans(cars)).query(spans(t)))[0])  # noqa: E731
    assert met(wall(50, 0, 10.0)) == 1, "a wall across the lane"
    assert met(wall(50, 0, 11.6)) > 0, "a deck 1.6 m up is too low for a pickup"
    assert met(wall(50, 0, 12.1)) == 0 and met(wall(50, 0, 8.0)) == 0, "one over the roof, and one that ends below the road"
    assert met(wall(50, 5, 10.0)) == 0 and met(wall(101, 0, 15.0)) == 0, "one beside the lane, and one past its end"
    slab = np.array([[[-500, -500, 10.9], [500, -500, 10.9], [0, 900, 10.9]]], float)
    assert met(slab) == 1, "a wide flat deck that the road climbs through has no corner near the car"
    car = parked_boxes([0, 0, 500, 90, 0, 0, 50], 7)
    assert met(wall(0, 1.5, 5.0), car) == 1 and met(wall(2.0, 5.5, 5.0), car) == 0, "a parked car that faces north"
    print("traffic_clear checks pass")


if __name__ == "__main__":
    self_check()
    for row in listed(all_hits(json.loads(Path(sys.argv[1] if len(sys.argv) > 1 else SF / "road_traffic.json").read_text()))):
        print(row)
