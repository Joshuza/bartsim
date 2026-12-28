"""Find the wooden power poles beside the open track and the wires between them in the lidar.

    tools/lidar/.venv/bin/python pipeline/street_wires.py [--only PLACE] [--out FILE] [--check]
    $PWD/tools/lidar/.venv/bin/python $PWD/pipeline/street_wires.py --stand [--out FILE]   (then this)

BART's Cab Cam shows tall poles with crossarms where the streets pass under the line, south of El Cerrito Plaza and before
Richmond. No map has them. The lidar does: a pole is a thin upright column of returns, a wire a row of returns hanging in
the air [LIDAR]. Raw points come from the surveys pipeline/open_air_data.py lists and are not kept.

Writes data/open_air/street_wires.json: poles {x, y, ground, height, levels} (levels: heights of its wires over the ground,
top first) and spans [pole, pole]. --stand moves the poles that stand on asphalt, as our streets are drawn wider than the real
ones, to the nearest sidewalk or yard, and puts every foot on the drawn ground with its top and wires left where they are. blender/build_street_wires.py builds them.
"""
from __future__ import annotations

import argparse
import json
import math
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import laspy
import numpy as np
import shapely
from scipy import ndimage
from scipy.spatial import cKDTree

import drawn_surfaces as ds
import fetch_lidar
import open_air_data as oa
import red_line_ground as rg

PLAN = oa.OUT / "street_wires.json"
# The share of a shaft's metres that hold a return: the 2018 survey has a tenth of the points, so a pole there is a dotted line.
DENSE, SPARSE = 0.55, 0.36
# Each route is a street's row of poles, traced by eye on pictures of the returns more than 10 m up: (s, metres left) of its
# corners. The poles on it, their heights and their wires are measured. A third number is the height of a pole that stands at
# that corner with its foot in a bush or with too few returns, read off a side view of the row. North of El Cerrito Plaza the
# 2018 survey is too thin for the finder, so there every pole was read off such a side view and moved to its own returns.
PLACES = {  # name: (survey, s from, s to, share, routes)
    "el_cerrito": ("CA_AlamedaCo_3_2021", 34050.0, 35250.0, DENSE, [
        [(34193, 195), (34193, 43, 20.0), (34193, -28), (34193, -145)],
        [(34053, 177), (34193, 179)],
        [(34574, 195), (34566, 40), (34558, -27), (34546, -67), (34534, -103), (34515, -163)],
        [(34300, -30), (34344, -44), (34388, -56), (34432, -69)],
        [(34260, -88), (34296, -98), (34385, -125), (34472, -150), (34515, -163), (34600, -192), (34726, -193)],
        [(34222, 90), (34394, 90), (34524, 90), (34568, 87), (34714, 75)],
        [(34440, 177), (34570, 177)],
        [(34750, 195), (34748, 126), (34740, 64, 15.0), (34735, 12, 15.0)],
        [(35066, -50), (35056, -117), (35044, -170), (35038, -195)]]),
    "richmond": ("USGS_LPC_CA_NoCAL_Wildfires_B5b_2018", 39300.0, 40300.0, SPARSE, [
        [(39603, 195), (39606, 50)],
        [(39676, 135), (39676, 20)],
        [(39862, 195), (39862, 55)],
        [(40032, 190, 11.0), (40032, 152, 11.5), (40032, 87, 12.0), (40032, 30, 11.5), (40032, -54, 23.0)],
        [(39600, 55), (39862, 55), (40195, 55)],
        [(39604, 135), (39862, 135), (40195, 132)]]),
    "el_cerrito_north": ("USGS_LPC_CA_NoCAL_Wildfires_B5b_2018", 35200.0, 38060.0, SPARSE, [
        [(35292, 188.7, 13.1), (35308, 185.6, 14.5), (35342, 178, 13.2), (35378, 170.7, 13.1), (35416, 162.3, 13.1),
         (35448, 155.4, 13.9), (35492, 146.4, 11.9), (35532, 137.6, 13.3), (35572, 128.6, 13.3),
         (35610, 120.8, 13.2), (35658, 110, 11.9), (35698, 101.5, 13.2), (35742, 91.5, 16.4), (35762, 84.4, 22.1),
         (35796, 79.7, 16.4)],
        [(35778, 161.3, 18.2), (35810, 169.1, 13.4), (35870, 156.4, 15), (35916, 152.5, 12.1), (35954, 149.8, 14.7),
         (35984, 147.1, 14), (36024, 144.5, 13.7), (36064, 141.5, 13.6), (36108, 138.2, 13.3), (36140, 135.7, 15.2),
         (36186, 132.2, 14.6), (36216, 130.3, 17.6), (36250, 127.7, 15.9), (36296, 124.1, 13.5),
         (36342, 119.6, 14.7), (36386, 117.6, 15.2), (36422, 114.8, 13), (36446, 115, 15.5)],
        [(35956, -38, 17.2), (36004, -42, 15.2), (36048, -45.4, 15.1), (36094, -48.9, 13.6), (36140, -51.9, 13.9),
         (36204, -53, 14.5), (36222, -57.4, 13.4)],
        [(36448, 115.3, 16), (36444, 69.4, 16.3), (36442, 15, 18.7), (36438, -37.1, 21.3), (36436, -72.4, 19),
         (36434, -106.3, 15.8)],
        [(36434, -106.4, 15.8), (36452, -105.5, 13), (36494, -107.7, 13.2), (36534, -111, 13.3),
         (36580, -114.1, 13.4), (36608, -118.3, 17.6), (36628, -117, 13.2), (36666, -118.4, 11.8), (36716, -121, 11),
         (36762, -123.1, 10.9), (36786, -123.9, 18.6)],
        [(36798, -82.3, 13.2), (36840, -85, 13.3), (36876, -86.3, 11.9), (36916, -88.5, 12.1), (36940, -89.9, 12),
         (36976, -93.2, 13.1), (37018, -92.7, 13.3), (37050, -94.6, 11.7), (37088, -96.6, 12), (37134, -98.4, 11.6),
         (37172, -100.6, 12.6), (37204, -101.7, 13.8), (37250, -103.7, 13), (37296, -105.6, 12),
         (37326, -106.1, 11.7), (37374, -108.9, 13.6), (37410, -110.1, 12.5), (37444, -112, 12),
         (37490, -114.1, 11.5), (37520, -115.2, 11.6), (37566, -117.7, 13.3), (37606, -119.1, 15.7),
         (37644, -120.7, 13.1), (37676, -122, 12.9), (37712, -122.9, 14)],
        [(35250, -77.9, 12.5), (35294, -85.7, 13.1), (35338, -95.1, 13.3), (35374, -103, 12.9),
         (35440, -104.3, 13.2), (35484, -113.4, 13.2), (35518, -120.3, 13.4), (35554, -128.7, 13.5),
         (35600, -138.4, 13.1), (35644, -148.2, 13.1), (35692, -158.2, 13.4), (35736, -167.9, 13.2),
         (35766, -174.6, 12.2)],
        [(37410, -31.1, 15.8), (37440, -31, 14), (37486, -30.8, 14.5), (37528, -30.3, 12), (37576, -31.9, 14.1),
         (37612, -30.6, 14.5), (37656, -30.7, 16), (37686, -31.4, 15), (37724, -31, 17.5)],
        [(37736, -33.6, 17), (37758, -38.9, 17.1), (37800, -41.6, 15.8), (37842, -43.1, 14), (37872, -45.6, 14.4),
         (37908, -46.7, 14.1), (37950, -48.8, 13.8), (37982, -49.7, 15.9)],
        [(37996, -15.8, 14.5), (37994, -47.8, 14.4), (37992, -99.5, 16.2), (37990, -130.9, 15.9),
         (37990, -174.6, 12.5)],
        [(35988, 171.3, 17.3), (35984, 131.1, 17.3), (35982, 94.8, 16.8), (35980, 52.9, 17.6), (35978, 23.6, 19.2),
         (35972, -34.5, 18.5), (35972, -57.3, 17.4)],
        [(36202, -89.3, 14.8), (36200, -123.3, 17.9), (36196, -169.3, 16.9)],
        [(36788, -68.5, 17.4), (36786, -123.8, 20.7), (36786, -166, 18.7)],
        [(36786, -166.1, 17.3), (36800, -163.5, 11.7), (36836, -164.5, 13.4), (36866, -166, 12.1),
         (36912, -168.1, 13.3), (36966, -171, 11.7), (36984, -175.5, 14.2), (37016, -172.8, 14.8),
         (37054, -174.6, 14.7), (37092, -176.2, 14.4), (37138, -178.5, 14.2), (37168, -179.5, 14.6),
         (37202, -181.2, 14.5)],
        [(37736, -33.8, 17), (37734, -79.9, 12.6), (37732, -128.4, 19.1), (37730, -159.2, 17.3), (37728, -195, 15)],
        [(37732, -128.6, 19.1), (37758, -131.4, 16), (37792, -133.2, 14.8), (37834, -134, 14.4), (37878, -136.1, 15),
         (37926, -137.9, 15)],
        [(35234, -153.9, 14.4), (35282, -163.1, 14.4), (35326, -172.8, 14.7), (35366, -181.3, 13)],
        [(35250, -78, 12.5), (35242, -132, 11.5), (35236, -153.5, 14.4)],
        [(35304, 151, 12), (35304, 101.1, 14.7)],
        [(35736, -26.8, 19.1), (35764, -25.5, 14.7), (35862, -30.8, 11.8)],
        [(35778, 161.5, 19.9), (35768, 114.5, 21.7), (35762, 84.2, 22.1)]]),
    "del_norte": ("USGS_LPC_CA_NoCAL_Wildfires_B5b_2018", 38200.0, 38960.0, SPARSE, [
        # the 2018 row at l 34 to 29, s 38262 to 38360, is left out: Mayfair Station stands there now, and Cab Cam's still at 38250 shows no poles
        [(38384, -64.6, 15), (38402, -58.5, 14.8), (38440, -53.8, 13.8), (38484, -47, 14.5), (38536, -48.2, 14.5),
         (38582, -51.7, 14.5), (38638, -55.9, 14.4), (38688, -64.1, 14.5), (38734, -76.5, 14.6),
         (38790, -85.2, 13.1), (38838, -109, 13.3), (38878, -131.7, 13.2), (38924, -161.9, 16.1), (38946, -182.9, 17)]]),
}
STRIP_M = 6.0  # returns this near a route are read
OFF_ROUTE_M = 3.0  # and its poles stand this near it
REACH_M = 200.0  # from the track
DEPTH = 10  # the octree level with every point
GROUND, WATER_AND_NOISE = 2, (7, 9, 18)
CELL_M = 0.5
HEIGHTS_M = (9.5, 27.0)
SHAFT_R, RING_R = 0.7, 2.2  # returns this near the middle are the pole; the ring round it must be nearly empty
SHAFT_FROM_M = 2.5
RING_SHARE = 0.6  # returns in the ring for each return on the shaft, between 3 m and 3 m under the top
SPAN_M = (14.0, 85.0)
READ_SPAN_M = 105.0  # the longest span of a row read by eye: its wire shows in the side view
WIRE_ABOVE_M = 5.5
PHONE_M = 7.0  # the telephone cable under the power wires, where too few returns show it [ASSUMED]
LEVEL_GAP_M = 0.7
MOST_LEVELS = 4
STEP_M, FARTHEST_M, FOOT_CLEAR_M = 0.4, 6.0, 0.3  # looking outward for open ground, with this much round the foot
TRACK_CLEAR_M = 4.0
BESIDE_POLE_M = 0.7  # from a pole the tiles draw
EAVE_M = 0.6  # a roof hangs out past its walls: a foot and the clear space round it keep this far from them


def fetch(line: rg.Line, survey: str, a: float, b: float) -> np.ndarray:
    """The survey's points within REACH_M of the track from a to b: x, y, z, class."""
    fetch_lidar.EPT = f"{oa.EPT_BASE}/{survey}"
    xy = line.xy[(line.s >= a) & (line.s <= b)][::10]
    root = json.loads(fetch_lidar.get(f"{fetch_lidar.EPT}/ept.json"))["bounds"]
    keys = fetch_lidar.nodes_touching(root, oa.local_to_merc(line, xy), REACH_M / math.cos(math.radians(37.9)), DEPTH)
    parts = []
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(8) as pool:
        fetch_lidar.CACHE = Path(folder)
        for path in pool.map(fetch_lidar.fetch_node, keys):
            las = laspy.read(path)
            here = oa.merc_to_local(line, np.asarray(las.x), np.asarray(las.y))
            s, left, *_ = line.measure(here)
            keep = (np.abs(left) < REACH_M) & (s > a) & (s < b) & ~np.isin(las.classification, WATER_AND_NOISE)
            parts.append(np.column_stack([here, np.asarray(las.z), np.asarray(las.classification)])[keep])
    return np.vstack(parts)


def over_ground(p: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(height over the ground, ground) of every point; the ground from the survey's own ground returns, 2 m cells."""
    cell = ((p[:, :2] - p[:, :2].min(0)) / 2.0).astype(int)
    ground = np.full(cell.max(0) + 1, np.inf)
    low = p[:, 3] == GROUND
    np.minimum.at(ground, tuple(cell[low].T), p[low, 2])
    near = ndimage.distance_transform_edt(np.isinf(ground), return_distances=False, return_indices=True)
    g = ndimage.median_filter(ground[tuple(near)], 3)[tuple(cell.T)]
    return p[:, 2] - g, g


def poles(p: np.ndarray, h: np.ndarray, g: np.ndarray, least: float) -> list[dict]:
    """Thin columns of returns from the ground to a top with nothing round them."""
    up = (h > SHAFT_FROM_M) & (h < HEIGHTS_M[1] + 1) & (p[:, 3] != GROUND)
    q, qh, qg = p[up, :2], h[up], g[up]
    cell = np.floor((q - q.min(0)) / CELL_M).astype(int)
    bands = np.zeros((*(cell.max(0) + 1), 12), bool)  # which 1 m bands from 3 to 9 m, and 2 m bands above, hold returns
    band = np.where(qh < 9, qh - 3, 6 + (qh - 9) / 2).astype(int)
    ok = (qh >= 3) & (band < 12)
    bands[cell[ok, 0], cell[ok, 1], band[ok]] = True
    wide = ndimage.maximum_filter(bands, size=(2, 2, 1))
    lit = wide[..., :6].sum(-1)
    best = lit == ndimage.maximum_filter(lit, size=3)
    seeds = np.argwhere((lit >= 3) & best) * CELL_M + q.min(0)
    tree, found = cKDTree(q), []
    for seed in seeds:
        around = np.array(tree.query_ball_point(seed, 1.2), int)
        shaft = around[(qh[around] > 3) & (qh[around] < 9)]
        if len(shaft) < 3:
            continue
        mid = np.median(q[shaft], 0)
        near = np.array(tree.query_ball_point(mid, RING_R), int)
        r, hh = np.hypot(*(q[near] - mid).T), qh[near]
        on = r < SHAFT_R
        rungs = np.unique(hh[on].astype(int))
        top = float(hh[on].max()) if on.any() else 0.0
        if not HEIGHTS_M[0] <= top <= HEIGHTS_M[1]:
            continue
        filled = len(rungs) / max(1.0, top - SHAFT_FROM_M)
        body = (hh > 3) & (hh < 6.5)
        if filled < least or (body & ~on).sum() > RING_SHARE * max(1, (body & on).sum()):
            continue
        found.append({"x": float(mid[0]), "y": float(mid[1]), "ground": float(np.median(qg[near])), "height": top, "score": filled})
    out = []
    for f in sorted(found, key=lambda f: -f["score"]):
        if all(math.hypot(f["x"] - o["x"], f["y"] - o["y"]) > 3.0 for o in out):
            out.append(f)
    return out


def along(route: np.ndarray, xy: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """How far along a route of corners each point is, and how far off it."""
    best, at, before = np.full(len(xy), np.inf), np.zeros(len(xy)), 0.0
    for a, b in zip(route, route[1:]):
        long = float(np.hypot(*(b - a)))
        t = np.clip((xy - a) @ (b - a) / long, 0, long)
        off = np.hypot(*(xy - a - np.outer(t / long, b - a)).T)
        nearer = off < best
        best[nearer], at[nearer] = off[nearer], before + t[nearer]
        before += long
    return at, best


def levels(pole: dict, xy: np.ndarray, h: np.ndarray) -> list[float]:
    """Heights of the wires at a pole, top first: clusters of the returns 1.5 to 4 m from it."""
    r = np.hypot(xy[:, 0] - pole["x"], xy[:, 1] - pole["y"])
    near = np.sort(h[(r > 1.5) & (r < 4.0) & (h > WIRE_ABOVE_M) & (h < pole["height"] + 0.5)])
    groups = np.split(near, np.where(np.diff(near) > LEVEL_GAP_M)[0] + 1) if len(near) else []
    top = pole["height"] - 0.4
    seen = [float(np.median(g)) for g in groups if 3 <= len(g) and np.ptp(g) < 1.5]  # a crown spreads over more
    kept = [top] + sorted((v for v in seen if v < top - 1.0), reverse=True)
    if len(kept) == 1 and top > PHONE_M + 1.5:
        kept.append(PHONE_M)
    return [round(v, 2) for v in kept[:MOST_LEVELS]]


def plan(line: rg.Line, p: np.ndarray, least: float, routes: list[np.ndarray], heights: list[dict[int, float]]) -> dict:
    h, g = over_ground(p)
    stood, spans = [], []
    for route, known in zip(routes, heights):
        _, off = along(route, p[:, :2])
        strip = off < STRIP_M
        read = len(known) == len(route)  # every pole of the row was read by eye
        nearest, longest = (0.0, READ_SPAN_M) if read else SPAN_M
        found = [] if read else poles(p[strip], h[strip], g[strip], least)
        for corner, tall in known.items():
            foot = np.hypot(*(p[:, :2] - route[corner]).T) < 4.0
            found.append({"x": float(route[corner][0]), "y": float(route[corner][1]), "ground": float(np.median(g[foot])), "height": tall, "score": 9.0})
        if not found:
            continue
        t, off = along(route, np.array([(f["x"], f["y"]) for f in found]))
        row = []
        for k in sorted(range(len(found)), key=lambda k: -found[k]["score"]):
            if off[k] < OFF_ROUTE_M and all(abs(t[k] - t[o]) >= nearest for o in row):
                row.append(k)
        before = None
        for k in sorted(row, key=lambda k: t[k]):
            pole = found[k]
            n = next((n for n, o in enumerate(stood) if math.hypot(o["x"] - pole["x"], o["y"] - pole["y"]) < 3.0), None)
            if n is None:  # a pole at a corner belongs to both streets
                n = len(stood)
                s, left, *_ = line.measure(np.array([[pole["x"], pole["y"]]]))
                stood.append({**{key: round(pole[key], 2) for key in ("x", "y", "ground", "height")},
                              "levels": levels(pole, p[strip, :2], h[strip]), "s": round(float(s[0]), 1), "l": round(float(left[0]), 1)})
            if before and n != before[0] and t[k] - before[1] <= longest:
                spans.append([before[0], n])
            before = (n, t[k])
    used = sorted({k for pair in spans for k in pair})  # a pole with no neighbour has no wires to show
    return {"poles": [stood[k] for k in used], "spans": [[used.index(a), used.index(b)] for a, b in spans]}


def known(corners: list[tuple]) -> dict[int, float]:
    """The corners a pole of a given height stands at."""
    return {k: c[2] for k, c in enumerate(corners) if len(c) > 2}


def on_map(line: rg.Line, corners: list[tuple]) -> np.ndarray:
    """(s, metres left) to x, y."""
    c = np.array([c[:2] for c in corners], float)
    x, y = (np.interp(c[:, 0], line.s, line.xy[:, k]) for k in (0, 1))
    ahead = [np.interp(c[:, 0] + 1, line.s, line.xy[:, k]) - np.interp(c[:, 0] - 1, line.s, line.xy[:, k]) for k in (0, 1)]
    size = np.hypot(*ahead)
    return np.column_stack([x - ahead[1] / size * c[:, 1], y + ahead[0] / size * c[:, 1]])


def on_drawn_ground(poles: list[dict], look, blocked) -> tuple[list[dict], list[float]]:  # noqa: ANN001
    """The poles with their feet on open drawn ground, and how far each was moved (infinite: no room, it stays). look and
    blocked are drawn_surfaces.look and Footprints.blocked."""
    turn = np.linspace(0, 2 * math.pi, 16, endpoint=False)
    ring = np.column_stack([np.cos(turn), np.sin(turn)])
    steps = np.vstack([[0.0, 0.0], *(ring * r for r in np.arange(STEP_M, FARTHEST_M + 0.01, STEP_M))])
    foot = np.vstack([[0.0, 0.0], ring[::4] * FOOT_CLEAR_M])
    out, by = [], []
    at = np.array([(p["x"], p["y"]) for p in poles])
    for tries in (steps[:1], steps):  # most stand well already
        todo = [k for k in range(len(poles)) if tries is not steps or math.isinf(by[k])]
        if not todo:
            break
        xy = (at[todo][:, None, None] + tries[:, None] + foot).reshape(-1, 2)
        seen = look(xy)
        shape = (len(todo), len(tries), len(foot))
        free = (~seen["asphalt"] & np.isfinite(seen["height"]) & (blocked(xy) < 0)).reshape(shape).all(2)
        height = seen["height"].reshape(shape)[:, :, 0]
        for n, k in enumerate(todo):
            first = int(np.argmax(free[n]))  # the steps go outward, so the first free one is the nearest
            p, off = poles[k], math.inf
            if free[n, first]:
                up, off = float(height[n, first]) - p["ground"], float(np.hypot(*tries[first]))
                p = {**p, "x": round(p["x"] + float(tries[first][0]), 2), "y": round(p["y"] + float(tries[first][1]), 2),
                     "ground": round(p["ground"] + up, 2), "height": round(p["height"] - up, 2), "levels": [round(v - up, 2) for v in p["levels"]]}
            if tries is steps:
                out[k], by[k] = p, off
            else:
                out.append(p)
                by.append(off)
    return out, by


def tile_poles() -> cKDTree:
    """The poles the open-air tiles draw themselves: the lidar's of their plans and the yards' rows."""
    rows = [p for f in oa.OUT.glob("red_north/plan_s*.json") for p in json.loads(f.read_text())["poles"]]
    yards = json.loads((oa.OUT / "red_north" / "yard_things.json").read_text())
    rows += [t for tile in (yards.values() if isinstance(yards, dict) else [yards]) for t in tile if t.get("k") == "pole"]
    return cKDTree([(p["x"], p["y"]) for p in rows])


def stand(path: Path) -> None:
    made = json.loads(path.read_text())
    prints, theirs = ds.Footprints(rg.Line(), TRACK_CLEAR_M), tile_poles()

    def blocked(xy: np.ndarray) -> np.ndarray:
        on = np.where(theirs.query(xy)[0] < BESIDE_POLE_M, 0, prints.blocked(xy))
        near, which = prints.tree.query(shapely.points(xy), predicate="dwithin", distance=EAVE_M)
        on[near[prints.kind[which] == ds.BLOCKS.index("building")]] = ds.BLOCKS.index("building")
        return on

    for name, row in made.items():
        row["poles"], off = on_drawn_ground(row["poles"], ds.look, blocked)
        by = np.array(off)
        print(f"{name}: {len(by)} poles, {(by > 0).sum()} moved, by {np.round(np.sort(by[by > 0]), 1).tolist()} m; no room for",
              [(p["s"], p["l"]) for p, b in zip(row["poles"], by) if math.isinf(b)], flush=True)
    path.write_text(json.dumps(made, indent=1) + "\n")


def check() -> None:
    """Three poles 40 m apart with wires, a tree and a lamp post off the route: the poles and both spans are found, nothing else."""
    rng = np.random.default_rng(1)
    ground = np.column_stack([rng.uniform(-10, 100, 20000), rng.uniform(-20, 20, 20000), np.zeros(20000), np.full(20000, 2.0)])
    parts = [ground]
    for x in (0, 40, 80):
        z = np.arange(0.5, 15.1, 0.4)
        parts.append(np.column_stack([np.full(len(z), x), np.zeros(len(z)), z, np.ones(len(z))]))
    for x0 in (0, 40):
        t = np.arange(0, 40, 0.7)
        for top in (14.6, 9.0):
            parts.append(np.column_stack([x0 + t, np.zeros(len(t)), top - 4 * 0.8 * (t / 40) * (1 - t / 40), np.ones(len(t))]))
    parts.append(np.column_stack([rng.normal(20, 1.5, 800), rng.normal(10, 1.5, 800), rng.uniform(2, 14, 800), np.ones(800)]))
    z = np.arange(0.5, 11, 0.4)
    parts.append(np.column_stack([np.full(len(z), 60.0), np.full(len(z), 9.0), z, np.ones(len(z))]))

    class Flat:
        measure = staticmethod(lambda xy: (xy[:, 0], xy[:, 1]))
    made = plan(Flat, np.vstack(parts), DENSE, [np.array([(0.0, 0.0), (85.0, 0.0)])], [{}])
    assert len(made["poles"]) == 3 and len(made["spans"]) == 2, made
    assert all(len(o["levels"]) == 2 for o in made["poles"]), made
    street = lambda xy: {"asphalt": np.abs(xy[:, 0]) < 1, "height": np.where(np.abs(xy[:, 0]) < 1, 0.1, 0.0)}  # noqa: E731
    (moved,), (by,) = on_drawn_ground([{"x": 0.8, "y": 0.0, "ground": -0.5, "height": 12.0, "levels": [11.6]}], street, lambda xy: np.full(len(xy), -1))
    assert 1.2 < moved["x"] < 1.8 and by < 1.0 and (moved["ground"], moved["height"], moved["levels"]) == (0, 11.5, [11.1]), (moved, by)
    print("street_wires check passes")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=PLACES)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--stand", action="store_true")
    ap.add_argument("--out", type=Path, default=PLAN)
    args = ap.parse_args()
    check()
    if args.check:
        return
    if args.stand:
        return stand(args.out)
    line = rg.Line()
    made = json.loads(args.out.read_text()) if args.out.exists() else {}
    for name, (survey, a, b, least, corners) in PLACES.items():
        if args.only in (None, name):
            made[name] = plan(line, fetch(line, survey, a, b), least, [on_map(line, c) for c in corners], [known(c) for c in corners])
            print(f"{name}: {len(made[name]['poles'])} poles, {len(made[name]['spans'])} spans", flush=True)
    args.out.write_text(json.dumps(made, indent=1) + "\n")
    print("wrote", args.out)


if __name__ == "__main__":
    main()
