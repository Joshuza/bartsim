"""The freeways on the ground that the freeway's model left out, along the whole line.

pipeline/open_air_freeway.py plans the freeways out to 600 m from the track, and the cars drive there. On the ground
blender/build_open_air_freeway.py lays their surface only near the track (NEAR_M, 150 m), where a train's cab sees it.
Nothing else drew the rest while it lay on a near tile: the tiles' streets leave freeways to the model
(street_surfaces.py) and the far world stops at the tiles' edge (far_world_streets.py). From the outside camera the
freeways stopped in a straight line and their decks ended in the air, with the cars driving on on bare earth
(MacArthur, s 16300 southbound). This lists the rest of the road over the near tiles, with the height of
the ground that is drawn under it, so the builder can lay it and close its sides.
Beside the airport (IN_SIGHT_S) the line lies open and the outside camera sees the whole of US 101: there the far
tiles count too, and where the plan ends the freeway goes on along the map's lines, as wide as before, to the edge of
the far ground.

Run after open_air_freeway.py and red_line_ground.py, before blender/build_open_air_freeway.py:
  uv run --no-project --with pyarrow --with numpy --with scipy --with shapely --with pillow --with certifi \
    --with contourpy --with pyproj --with laspy --with duckdb python pipeline/freeway_in_sight.py

Reads  data/open_air/<stretch>/freeway.json, data/red_line/ground (near tiles and far ground),
       data/far_world/map/roads.parquet (Overture Maps)
Writes data/open_air/tex/freeway_earth.jpg, the bare bank's picture under that road, and
       data/open_air/<stretch>/freeway_in_sight.json:
  under    {"x,y": lowest drawn ground under the road there}
  further  carriageways past the plan's ends, as in freeway.json
"""
from __future__ import annotations

import json

import numpy as np
import pyarrow.parquet as pq
import shapely
from scipy.ndimage import maximum_filter1d, uniform_filter1d

import far_world_ground as fg
import open_air_data as oa
import red_line_ground as rg
import street_bridges as sb
from street_surfaces import Ground

IN_SIGHT_S = (-18600.0, -13500.0)  # beside the airport
LEAST_OVER_M = 0.05  # the drawn ground stays this far under the road, or it would show through
OVER_M = 0.25        # the road past the plan lies this far over the highest ground near it
STEP_M, SMOOTH_M, BLEND_M = 20.0, 200.0, 300.0  # its points, the length its height is smoothed over, and the length in which it leaves the plan's height
ON_LINE_M, ALONG = 15.0, 0.9  # the map's line for a road that ends: this near its end and this straight on
ALONE_M = 4.0        # an end with no other road of the plan this near is where the plan stops
EARTH_PX_M, EARTH_M = 16, 48  # the bare bank's picture: pixels a metre, and the metres it repeats over
EARTH_BROWN, EARTH_OLIVE = (0.070, 0.061, 0.047), (0.050, 0.051, 0.036)  # about the far ground beside US 101 as it comes out in the sim
MERGE_M = 2.0        # two roads whose edges lap this far have become one
LEAST_M = 200.0      # no shorter piece is worth laying


def grounds(line: rg.Line, near_only: bool = False) -> list[Ground]:
    """The drawn ground beside the airport, or with near_only the near tiles along the whole line."""
    tiles = [t for t in json.loads((rg.OUT / "tiles.json").read_text())["tiles"]
             if (t["name"].startswith("near") if near_only else t["s0"] < IN_SIGHT_S[1] and t["s1"] > IN_SIGHT_S[0] and t["name"] != "far_skirt")]
    return [Ground(g["verts"], g["faces"], rg.CELL_M if t["name"].startswith("near") else rg.FAR_CELL_M)
            for t in tiles for g in [np.load(rg.OUT / f"{t['name']}.npz")]]


def highest_and_lowest(drawn: list[Ground], p: np.ndarray, left: np.ndarray, width: float) -> tuple[np.ndarray, np.ndarray]:
    """The drawn ground under a road at each of its points, from edge to edge."""
    with np.errstate(all="ignore"):
        z = np.array([np.fmax.reduce([g.height(p[:, :2] + share * width * left) for g in drawn]) for share in (-0.5, -0.25, 0.0, 0.25, 0.5)])
    return np.where(np.isnan(z), -np.inf, z).max(0), np.where(np.isnan(z), np.inf, z).min(0)


def map_lines(line: rg.Line) -> list[shapely.LineString]:
    """The map's motorways without their ramps, joined end to end."""
    rows = pq.read_table(fg.OUT / "map" / "roads.parquet", filters=[("class", "=", "motorway")]).to_pylist()
    main = [shapely.transform(shapely.from_wkb(r["wkb"]), lambda p: line.frame.en(p[:, ::-1])) for r in rows if "is_link" not in str(r["road_flags"])]
    return list(shapely.get_parts(shapely.line_merge(shapely.union_all(main))))


def onward(lines: list[shapely.LineString], at: np.ndarray, way: np.ndarray) -> np.ndarray | None:
    """Points every STEP_M along the map's road from a place in a direction, on over the joints of its pieces; None where there is none."""
    left, out = list(lines), [at]
    while left:
        here = shapely.Point(out[-1])
        near = [g for g in left if g.distance(here) < (ON_LINE_M if len(out) == 1 else 1.0)]
        best = None
        for g in near:
            d = g.project(here)
            for sign in (1, -1):
                rest = g.length - d if sign > 0 else d
                if rest < 1.0:
                    continue
                ahead = np.array(g.interpolate(d + sign * min(STEP_M, rest)).coords[0]) - np.array(g.interpolate(d).coords[0])
                straight = float(ahead @ way) / np.hypot(*ahead)
                if straight > ALONG and (best is None or straight > best[0]):
                    best = (straight, g, [np.array(g.interpolate(d + sign * k).coords[0]) for k in [*np.arange(STEP_M, rest, STEP_M), rest]])
        if best is None:
            break
        left = [g for g in left if g is not best[1]]
        out += best[2]
        back = out[-2] if len(out) > 2 else at
        way = (out[-1] - back) / np.hypot(*(out[-1] - back))
    if len(out) < 3:
        return None
    whole = shapely.LineString(out[1:])  # even steps: the pieces' last ones are shorter
    return np.array([whole.interpolate(d).coords[0] for d in np.arange(0.0, whole.length, STEP_M)])


def merged(p: np.ndarray, travel: np.ndarray, width: float, other: shapely.LineString, its_width: float) -> np.ndarray:
    """Where a road runs on the lanes of another one that goes the same way. The two directions of a freeway may lap at the
    median, which the builder shares out between them."""
    at = shapely.line_locate_point(other, shapely.points(p))
    ahead = shapely.get_coordinates(shapely.line_interpolate_point(other, at + 1.0)) - shapely.get_coordinates(shapely.line_interpolate_point(other, at - 1.0))
    near = shapely.distance(shapely.points(p), other) < (width + its_width) / 2 - MERGE_M
    return near & ((ahead * travel).sum(1) > 0)


def further(line: rg.Line, drawn: list[Ground], every: list[dict], stretch_s: tuple[float, float]) -> list[dict]:
    """The freeway past each end of the plan. every: the carriageways of all stretches, so that a road which another one
    takes over counts as no end."""
    lines, out = map_lines(line), []
    places = [np.array([q[:2] for q in c["points"]], float) for c in every]
    laid = [(n, shapely.LineString(xy), c["width"]) for n, (c, xy) in enumerate(zip(every, places)) if len(xy) > 1 and c["highway"].startswith("motorway")]
    for n, c in sorted(enumerate(every), key=lambda row: -row[1]["width"]):  # a narrow road ends where it runs into a wide one
        xy = places[n]
        if c["highway"] != "motorway" or c["bridge"] or not IN_SIGHT_S[0] - 700 < c["s0"] < IN_SIGHT_S[1] or not stretch_s[0] <= c["s0"] <= stretch_s[1]:
            continue
        for end, before in ((0, 1), (-1, -2)):
            if min(np.hypot(*(q - xy[end]).T).min() for k, q in enumerate(places) if k != n) < ALONE_M:
                continue
            way = (xy[end] - xy[before]) / np.hypot(*(xy[end] - xy[before]))
            p = onward(lines, xy[end], way)
            if p is None or len(p) * STEP_M < LEAST_M:
                continue
            p = np.vstack([xy[end], p])
            far = np.r_[0.0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
            side = np.array([-way[1], way[0]])
            p[1:] -= ((p[1] - p[0]) @ side) * side * np.clip(1 - far[1:] / BLEND_M, 0, 1)[:, None]  # the map's line may lie beside the plan's
            t = np.gradient(p, axis=0)
            t /= np.hypot(*t.T)[:, None]
            high, low = highest_and_lowest(drawn, p, np.column_stack([-t[:, 1], t[:, 0]]), c["width"])
            travel = t if end else -t
            gone = ~np.isfinite(high) | np.any([merged(p, travel, c["width"], g, w) for k, g, w in laid if k != n], axis=0)
            gone[:2] = False
            stop = int(np.argmax(gone)) if gone.any() else len(p)
            if stop * STEP_M < LEAST_M:
                continue
            p, t, high, low, far = p[:stop], t[:stop], high[:stop], low[:stop], far[:stop]
            n_smooth = int(SMOOTH_M / STEP_M)
            z = uniform_filter1d(maximum_filter1d(high, n_smooth), n_smooth, mode="nearest") + OVER_M
            z = np.maximum(z + (c["points"][end][2] - z[0]) * np.clip(1 - far / BLEND_M, 0, 1), high + OVER_M)
            rows = [[*map(float, q.round(3)), round(float(u), 3), round(float(g), 2), True, *map(float, d.round(4))] for q, u, g, d in zip(p, z, low, t)]
            rows = rows if end else [[*q[:5], -q[5], -q[6]] for q in rows[::-1]]  # in the direction of travel
            laid.append((n, shapely.LineString(p if end else p[::-1]), c["width"]))
            out.append({**c, "points": rows, "columns": [], "walls": []})
            rg.bc.log(f"    way {c['osm_way']} goes on for {far[-1]:.0f} m, {c['lanes']} lanes, steepest {np.abs(np.diff(z) / np.diff(far)).max():.3f}, {(z - low).max():.1f} m over the ground at most")
    return out


def earth() -> None:
    """Grass gone brown and olive over soil, 48 m that repeat, without strong blotches."""
    pt, n = sb.pt, EARTH_PX_M * EARTH_M
    olive = np.clip(0.45 + 0.35 * pt.mottle(n, n, EARTH_PX_M, 1283, scales_m=(12.0, 5.0, 2.0)), 0, 1)[..., None]
    grain = 1 + 0.14 * pt.mottle(n, n, EARTH_PX_M, 1284, scales_m=(1.5, 0.5, 0.2))[..., None]
    pt.save(np.clip((np.array(EARTH_BROWN) * (1 - olive) + np.array(EARTH_OLIVE) * olive) * grain, 0.005, 1), oa.OUT / "tex" / "freeway_earth.jpg")


def main() -> None:
    earth()
    line = rg.Line()
    drawn, near_tiles = grounds(line), grounds(line, near_only=True)
    plans = {path.parent.name: json.loads(path.read_text())["carriageways"] for path in sorted(oa.OUT.glob("*/freeway.json"))}
    for stretch, plan in plans.items():
        under, over, through = {}, [], 0
        for c in plan:
            p = np.array([q[:7] for q in c["points"]], float)
            if c["bridge"] or not (p[:, 4] < 0.5).any():
                continue
            s = line.measure(p[:, :2])[0]
            airport = (s > IN_SIGHT_S[0]) & (s < IN_SIGHT_S[1])
            left = np.column_stack([-p[:, 6], p[:, 5]])
            high, low = highest_and_lowest(drawn, p, left, c["width"]) if airport.any() else (np.full(len(p), -np.inf), np.full(len(p), np.inf))
            near_high, near_low = highest_and_lowest(near_tiles, p, left, c["width"])
            high, low = np.where(airport, high, near_high), np.where(airport, low, near_low)
            wanted = (p[:, 4] < 0.5) & np.isfinite(high)
            # Elsewhere the plan's height off NEAR_M was fitted to the lidar, and a near tile may stand a little through it there:
            # such points are left to the tile, as before, rather than laid with the ground showing through.
            clear = airport | (p[:, 2] - high > LEAST_OVER_M)
            through += int((wanted & ~clear).sum())
            for k in np.flatnonzero(wanted & clear):
                under[f"{p[k, 0]:.2f},{p[k, 1]:.2f}"] = round(float(low[k]), 2)
                over.append(p[k, 2] - high[k])
        assert not over or min(over) > LEAST_OVER_M, f"{stretch}: the ground shows through the road, {min(over):.2f} m"
        others = [c for name, p in plans.items() if name != stretch for c in p]
        more = further(line, drawn, [*plan, *others], (min(c["s0"] for c in plan), max(c["s1"] for c in plan)))
        more = [c for c in more if any(c["osm_way"] == own["osm_way"] for own in plan)]
        (oa.OUT / stretch / "freeway_in_sight.json").write_text(json.dumps({"under": under, "further": more}) + "\n")
        rg.bc.log(f"  {stretch}: {len(under)} more points of road, {min(over or [0]):.2f} to {max(over or [0]):.2f} m over the ground under them,"
                  f" {through} left to a tile that stands through, and {len(more)} roads past the plan's ends")


if __name__ == "__main__":
    main()
