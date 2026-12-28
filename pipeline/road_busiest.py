"""The busiest roads in road_traffic.json files: cars an hour across each named road, both ways, in each file.
A lane carries the cars it starts with (3600 / (LEAST_S + gapS)), a share of those of the lane it turns off from, and,
from where they join, the cars of the lanes that run into it. Each lane is named by the nearest OpenStreetMap way
running the same way; the cars of every lane are summed in 100 m pieces along the road, and the road's figure is the
middle piece's. Run from pipeline/: python road_busiest.py label=file.json ...  (the first file ranks the roads);
with no files it runs its check."""
import json
import sys
from collections import defaultdict

import numpy as np
import shapely

import red_line_ground as rg
import street_surfaces as ss

LEAST_S, EXIT_SHARE = 1.1, 0.3   # sim/src/trafficFlow.js
EVERY_M, PIECE_M, NEAR_M = 25.0, 100.0, 12.0
FAST = {"motorway", "motorway_link", "trunk", "trunk_link"}
TOP = 10


def carried(lanes: list[dict]) -> list[tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Each lane's points, metres along it, and cars an hour at each point, as sim/src/trafficFlow.js drives them: a lane's own
    cars (3600 / (LEAST_S + gapS), none on a lane that turns off another), the share of its parent's cars that turn onto it, and
    the cars of lanes that run into it. Each way out takes its share of the cars that pass it (settleOn), so a turner is counted
    once, on the lane it turns onto. Not followed: a car that came on less than 30 m before a way out keeps on."""
    geo = []
    for l in lanes:
        p = np.array(l["points"]).reshape(-1, 4)[:, :2]
        geo.append((p, np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]))
    events: dict[int, list] = defaultdict(list)  # (at, +cars of a lane that joins | a way out's share, the lane)
    for k, l in enumerate(lanes):
        if "from" in l:
            events[l["from"][0]].append((l["from"][1], "out", l["from"][2] if len(l["from"]) > 2 else EXIT_SHARE, k))
        if "into" in l:
            events[l["into"][0]].append((l["into"][1], "in", 0.0, k))
    end, turned = np.zeros(len(lanes)), np.zeros(len(lanes))
    out = []
    for _ in range(60):  # far enough for the cars to come through every lane of a chain
        out, new_end, new_turned = [], np.zeros(len(lanes)), np.zeros(len(lanes))
        for k, l in enumerate(lanes):
            p, along = geo[k]
            here = np.full(len(p), turned[k] if "from" in l else 3600 / (LEAST_S + l["gapS"]))
            for at, kind, share, j in sorted(events[k], key=lambda e: e[0]):
                past = along >= at
                if kind == "in":
                    here[past] += end[j]
                elif past.any():
                    new_turned[j] += here[past][0] * share
                    here[past] *= 1 - share
            new_end[k] = here[-1]
            out.append((p, along, here))
        end, turned = new_end, new_turned
    return out


FREEWAYS: set[str] = set()


def named(line: rg.Line) -> tuple[np.ndarray, list[str], shapely.STRtree]:
    """Every named street or freeway as straight pieces, their names, and a tree of them."""
    ways, _ = ss.all_ways(line)
    segs, names = [], []
    for tags, xy in ways:
        name = tags.get("name") or tags.get("ref")
        if name and (tags.get("highway") in ss.STREET_W or tags.get("highway") in FAST):
            segs += [(a, b) for a, b in zip(xy[:-1, :2], xy[1:, :2])]
            names += [name] * (len(xy) - 1)
            if tags.get("highway") in FAST:
                FREEWAYS.add(name)
    segs = np.array(segs, float)
    return segs, names, shapely.STRtree(shapely.linestrings(segs))


def flows(path: str, segs: np.ndarray, names: list[str], tree: shapely.STRtree) -> dict[str, dict[tuple, float]]:
    """Road name: {100 m piece: cars an hour across it, every lane summed}."""
    lanes = json.loads(open(path).read())["lanes"]
    pieces = defaultdict(lambda: defaultdict(list))  # name -> (piece, lane) -> cars at each sample
    for k, (p, along, here) in enumerate(carried(lanes)):
        at = np.arange(0, along[-1], EVERY_M)
        if len(at) < 2:
            continue
        xy = np.column_stack([np.interp(at, along, p[:, 0]), np.interp(at, along, p[:, 1])])
        way = np.gradient(xy, axis=0)
        way /= np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-9)
        for q, w, c in zip(xy, way, np.interp(at, along, here)):
            near = tree.query(shapely.Point(q), predicate="dwithin", distance=NEAR_M)
            if not len(near):
                continue
            d = segs[near, 1] - segs[near, 0]
            d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
            ok = near[np.abs(d @ w) > 0.8]
            if len(ok):
                name = names[ok[np.argmin(shapely.distance(shapely.linestrings(segs[ok]), shapely.Point(q)))]]
                pieces[name][(tuple(np.floor(q / PIECE_M).astype(int)), k)].append(c)
    out = {}
    for name, by in pieces.items():
        across = defaultdict(float)
        for (piece, _), cs in by.items():
            across[piece] += float(np.mean(cs))
        out[name] = dict(across)
    return out


def main() -> None:
    files = [a.split("=", 1) for a in sys.argv[1:]]
    line = rg.Line()
    segs, names, tree = named(line)
    got = {label: flows(path, segs, names, tree) for label, path in files}
    first = got[files[0][0]]
    middle = lambda by: float(np.median(list(by.values()))) if by else 0.0  # noqa: E731
    for fast in (False, True):
        rank = sorted((n for n in first if len(first[n]) >= 5 and (n in FREEWAYS) == fast), key=lambda n: -middle(first[n]))[:TOP]
        print("FREEWAYS" if fast else "STREETS", "cars an hour across the road, both ways: the middle 100 m piece (pieces counted); busiest piece and its Red s")
        show(rank, files, got, first, middle, line)


def show(rank, files, got, first, middle, line) -> None:
    for n in rank:
        row = " | ".join(f"{label} {middle(got[label].get(n, {})):,.0f} ({len(got[label].get(n, {}))})" for label, _ in files)
        piece, most = max(first[n].items(), key=lambda kv: kv[1])
        centre = (np.array(piece) + 0.5) * PIECE_M
        s = float(line.measure(centre[None])[0][0])
        print(f"  {n}: {row} | busiest {most:,.0f} at ({centre[0]:.0f}, {centre[1]:.0f}) Red s {s:.0f}")


def check() -> None:
    """A way out takes its share off the lane it leaves, so each car is counted once; a lane that joins adds its cars."""
    road = lambda y: [v for x in range(0, 101, 10) for v in (x, y, 0, 10)]  # noqa: E731
    lanes = [{"gapS": 0.9, "points": road(0)},                                 # 1,800 an hour
             {"gapS": 0.9, "points": road(50), "from": [0, 50.0]},             # turns off at 50 m
             {"gapS": 2.9, "points": road(-50), "into": [0, 80.0]}]            # 900 an hour, joins at 80 m
    (_, along, main_road), (_, _, turned), _ = carried(lanes)
    assert np.isclose(main_road[along < 50], 1800).all() and np.isclose(turned, 1800 * EXIT_SHARE).all()
    assert np.isclose(main_road[(along >= 50) & (along < 80)], 1800 * (1 - EXIT_SHARE)).all(), "the turners leave the road"
    assert np.isclose(main_road[along >= 80], 1800 * (1 - EXIT_SHARE) + 900).all(), "a joining lane adds its cars"


if __name__ == "__main__":
    check()
    if len(sys.argv) > 1:
        main()
