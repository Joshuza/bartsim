"""The open cut between the Oakland tunnel and MacArthur, s 23417 to 23530: its side walls with a fence on the
right one, the two walls between the three tracks whose tops run down to the bed, the level ground behind the side walls,
and the one wide deck of Northgate Avenue.

Every height and place below is read from the lidar's single returns (USGS 3DEP, CA_AlamedaCo_2_2021), which show each
wall as an upright line of points. Heights are NAVD88 metres, places metres left of our track. The real track lies 0.5 to
0.8 m further left here than the drawn one, so walls beside a track keep their distance from the TRACK, and meet the
openings of the tunnel's face.

  tools/lidar/.venv/bin/python pipeline/macarthur_cut.py [OUT_DIR]
Reads  data/open_air/red_north/lidar_s23000.npz, data/open_air/red_north/freeway.json, data/red_line/ground/near_s23000.npz and .jpg.
Writes data/port/macarthur.json and macarthur_ground.jpg (blender/build_port.py builds both cuts).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import shapely
from PIL import Image
from scipy.interpolate import LinearNDInterpolator

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]
import red_line_ground as rg  # noqa: E402

OUT, STEP_M = ROOT / "data" / "port", 2.0
FACE_S, FOOT_M = 23417.4, 1.1  # just outside the tunnel's end face; how far a wall goes down under the rail
COPING_M, WALL_T = 0.3, 0.4  # blender/build_open_air_walls.py
# Side walls: s, face, top of the concrete, top of the fence (0: none).
RIGHT = np.array([(23417.4, -2.25, 8.95, 10.67), (23434, -2.25, 8.75, 10.46), (23440, -2.28, 8.4, 9.9), (23443, -2.28, 8.1, 9.6), (23446, -2.3, 7.0, 8.75),
                  (23452, -2.35, 6.1, 7.95), (23458, -2.4, 5.65, 7.45), (23474, -2.45, 5.95, 7.8)])
# Every wall's top runs down to the ground at its north end, as the lidar shows: the last rows are where its
# highest returns meet the ground behind it or the track bed.
# The left wall did that at s 23458, but there Northgate Avenue's deck starts over it and the lidar sees nothing under it:
# the drop was the deck's shadow, and the wall ended as a blade over a pit with the land standing as an earth cliff beside
# it. It runs on under the deck now, in front of that land's foot, its top COPING_M over the land behind it (the
# mouth sheet's, 1.5 m behind the cliff) and never nearer the deck's soffit than 0.4 m, and comes down past the deck's south
# carriageway, where the land does. From s 23466 it stands 0.4 m under the soffit: the land it holds there is the abutment's,
# and the mouth sheet's thin upright face at s 23470 (from the land's old end, l 14.46 to 14.94) stays inside it and under its cap.
# It runs on so to the deck's north edge (it stopped at s 23474, its square end beside the land falling away under the
# deck), and comes down there to the floor of the cut, which the lidar sees at track level just north of the deck.
# [ASSUMED] from s 23456 on; the southbound Cab Cam under the deck shows a tall pale wall on that side all the way under it.
LEFT = np.array([(23417.7, 13.9, 9.95, 0), (23434, 13.95, 9.95, 0), (23441, 14.1, 9.45, 0), (23446, 14.6, 8.7, 0), (23450, 15.0, 8.4, 0), (23456, 15.0, 8.35, 0),
                 (23458, 15.0, 8.35, 0), (23461, 15.0, 9.57, 0), (23464, 15.0, 9.74, 0), (23466, 14.7, 9.82, 0), (23468, 14.4, 9.89, 0), (23470, 14.4, 9.87, 0),
                 (23472, 14.4, 9.88, 0), (23474, 14.4, 10.04, 0), (23498, 14.4, 11.0, 0), (23505, 14.4, 6.9, 0)])
# Walls between tracks: s, right face, left face, top.
OURS_THIRD = np.array([(23417.4, 2.75, 3.1, 11.1), (23420, 2.75, 3.1, 10.85), (23449, 2.8, 3.15, 8.95), (23452, 2.8, 3.15, 7.32), (23454, 2.8, 3.15, 5.1)])
THIRD_SOUTH = np.array([(23417.4, 8.3, 8.7, 10.1), (23426, 8.3, 8.7, 9.25), (23455, 8.35, 8.75, 5.75), (23458, 8.35, 8.75, 5.36), (23460, 8.35, 8.75, 5.18)])
LIP_OUT, LIP_DROP, LIP_T, LIP_END_S = 1.1, 1.12, 0.15, 23444.0  # the ledge along the top of the first wall, over our track: reach, underside under the top, thickness; it ends where it would come under 3.4 m over the rail
THIRD_WALK = (3.1, 3.7, 0.5)  # a walk along the same wall for the third track: edges, over the rail
# Northgate Avenue's deck: s at its south and north edge for places across the track, and its abutment beside our track.
SOUTH_EDGE = np.array([(23480, -5.3), (23476, -1.94), (23472, 2.0), (23468, 6.1), (23464, 10.7), (23460, 15.4), (23454.5, 21.5)])
NORTH_EDGE = np.array([(23495, 21.5), (23496, 20.8), (23500, 17.35), (23504, 14.3), (23508, 11.4), (23512, 8.45), (23516, 6.1), (23520, 3.7), (23524, 1.5), (23528, -0.6), (23531.5, -2.5), (23536, -5.3)])
ABUTMENT = ((23475.5, 23531.0), -2.5)
COLUMNS = (np.arange(23466.0, 23511.0, 7.0), 8.4, 0.6)  # [FILM] a row between the third and the southbound track; spacing and size ASSUMED
DECK_T, KERB_M = 0.9, 0.15  # the depth pipeline/street_bridges.py gives Northgate Avenue's roads; sidewalks and median stand a kerb over them
OUTWARD = (0.0, 1.5, 4.0, 7.0, 11.0, 16.0, 22.0)
SINK_M = 0.4
HOLD_M = 5.0  # this near a side wall's back the land is never lower than the wall holds it: the lidar sagged 2 m there under the deck's edge
LEFT_LAND_END_S = 23474.0  # the land the left wall holds ends here; past it the ground tile's own slope under the deck (deck_end_slopes.py) lies behind the wall


class Frame:
    """Our track's line, with the rail heights of a trial when BARTSIM_RAILS names its file."""

    def __init__(self) -> None:
        self.line, self.rails = rg.Line(), None
        if "BARTSIM_RAILS" in os.environ:
            rows = json.loads(Path(os.environ["BARTSIM_RAILS"]).read_text())
            self.rails = [r["s"] for r in rows], [r["ours"] for r in rows]

    def rail(self, s: np.ndarray) -> np.ndarray:
        return np.interp(s, *self.rails) if self.rails else np.interp(s, self.line.s, self.line.u)

    def xy(self, s: np.ndarray, left: np.ndarray) -> np.ndarray:
        s = np.asarray(s, float)
        at, along = (np.column_stack([np.interp(s, self.line.s, v[:, k]) for k in (0, 1)]) for v in (self.line.xy, self.line.t))
        along /= np.hypot(*along.T)[:, None]
        return at + np.broadcast_to(left, s.shape)[:, None] * np.column_stack([-along[:, 1], along[:, 0]])


def along(table: np.ndarray, end: float | None = None) -> tuple[np.ndarray, np.ndarray]:
    """The table's columns every STEP_M, its first and last row kept."""
    last = end or table[-1, 0]
    s = np.r_[np.arange(table[0, 0], last - 0.5, STEP_M), last]
    return s, np.column_stack([np.interp(s, table[:, 0], table[:, k]) for k in range(1, table.shape[1])])


def side_wall(f: Frame, side: str, table: np.ndarray) -> dict:
    s, (face, top, fence) = (lambda s, v: (s, v.T))(*along(table))
    points = np.column_stack([f.xy(s, face), f.rail(s) - FOOT_M, top - COPING_M, np.maximum(fence - top, 0) * (fence > 0)])
    return {"side": side, "s0": s[0], "s1": s[-1], "points": points.round(3).tolist()}


def bar(f: Frame, s: np.ndarray, right, left, low, high) -> dict:
    """A box swept along the track: its four edges at every s."""
    a, b = f.xy(s, right), f.xy(s, left)
    low, high = (np.broadcast_to(v, s.shape) for v in (low, high))
    return {"rings": np.stack([np.column_stack(q) for q in ((a, low), (a, high), (b, high), (b, low))], 1).round(3).tolist()}


def between(f: Frame) -> list[dict]:
    """The two walls between the tracks, the ledge over our track with its lip, and the third track's walk."""
    out = []
    for table in (OURS_THIRD, THIRD_SOUTH):
        s, v = along(table)
        out.append(bar(f, s, v[:, 0], v[:, 1], f.rail(s) - FOOT_M, v[:, 2]))
    s, v = along(OURS_THIRD, LIP_END_S)
    under, edge = v[:, 2] - LIP_DROP, v[:, 0] - LIP_OUT
    assert (under - LIP_T - f.rail(s)).min() > 3.4, "the ledge comes down to a train's roof"
    out += [bar(f, s, edge, v[:, 0], under - LIP_T, under), bar(f, s, edge, edge + LIP_T, under, v[:, 2])]
    s, v = along(OURS_THIRD)
    out.append(bar(f, s, THIRD_WALK[0], THIRD_WALK[1], f.rail(s) - FOOT_M, f.rail(s) + THIRD_WALK[2]))
    return out


def cover(f: Frame) -> tuple[np.ndarray, list[dict], shapely.Geometry]:
    """Northgate Avenue's deck: the ring of its edges, its two roads (freeway.json), and the strips those roads cover."""
    ring = np.vstack([f.xy(e[:, 0], e[:, 1]) for e in (SOUTH_EDGE, NORTH_EDGE)])
    roads = [r for r in json.loads((ROOT / "data/open_air/red_north/freeway.json").read_text())["carriageways"] if r["osm_way"] in (36931705, 36982348)]
    strips = shapely.union_all([shapely.LineString(np.array(r["points"], float)[:, :2]).buffer(r["width"] / 2, cap_style="flat") for r in roads])
    return ring, roads, strips


def deck(f: Frame) -> tuple[list[dict], list[dict], list[list]]:
    """What the two roads of Northgate Avenue leave open of its deck (sidewalks and median), its abutment and its columns."""
    ring, roads, strips = cover(f)
    whole = shapely.Polygon(ring)
    edges = shapely.MultiLineString([ring[:len(SOUTH_EDGE)], ring[len(SOUTH_EDGE):]])
    points = np.vstack([np.array(r["points"], float)[:, :3] for r in roads])
    parts = []
    for piece in shapely.get_parts(whole.difference(strips.buffer(0.02)).buffer(-0.4).buffer(0.4, join_style="mitre")):
        if piece.area < 3:
            continue
        outline = np.array(shapely.segmentize(shapely.geometry.polygon.orient(piece.simplify(0.1)), 4.0).exterior.coords)[:-1]
        d = np.linalg.norm(outline[:, None] - points[None, :, :2], axis=2)
        w = 1 / np.sort(d, 1)[:, :3].clip(0.5)
        z = (w * points[np.argsort(d, 1)[:, :3], 2]).sum(1) / w.sum(1) + KERB_M
        middles = shapely.points((outline + np.roll(outline, -1, 0)) / 2)
        outside = shapely.distance(middles, edges) < 0.3  # sides where the deck ends over the cut: a parapet with a mesh fence
        parts.append({"outline": np.column_stack([outline, z]).round(3).tolist(), "free": outside.tolist(), "deep": DECK_T + KERB_M})
    under = lambda xy: points[np.linalg.norm(xy[:, None] - points[None, :, :2], axis=2).argmin(1), 2] - DECK_T  # noqa: E731
    (a, b), face = ABUTMENT
    s = np.r_[np.arange(a, b - 0.5, STEP_M), b]
    wall = bar(f, s, face - 0.6, face, f.rail(s) - FOOT_M, under(f.xy(s, face)) + 0.05)
    at, left, size = COLUMNS
    xy = f.xy(at, left)
    columns = [[*p, g, t, size] for p, g, t in zip(xy.round(3).tolist(), (f.rail(at) - FOOT_M).round(3).tolist(), (under(xy) + 0.05).round(3).tolist())]
    return parts, [wall], columns


def ground_behind(f: Frame, table: np.ndarray, out: int, drawn: LinearNDInterpolator) -> tuple[np.ndarray, np.ndarray]:
    """Points and quads of the level ground from the back of a side wall out to where the drawn ground is as high.
    Under Northgate Avenue's deck the lidar saw only the deck's top: the left wall's land there is held at the wall's top."""
    tile = np.load(ROOT / "data/open_air/red_north/lidar_s23000.npz")
    s, v = along(table, LEFT_LAND_END_S if out > 0 else None)
    ring, _, strips = cover(f)
    under_deck = shapely.union_all([shapely.Polygon(ring), strips])
    columns = []
    for o in OUTWARD:
        places = f.xy(s, v[:, 0] + out * (WALL_T + o))
        near = []
        for shift in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            cell = np.floor((places + shift - tile["near_box"][:2]) / tile["cells"][0]).astype(int)
            near.append(tile["dtm"][cell[:, 1], cell[:, 0]])
        z = np.nanmedian(near, axis=0)
        if o < 2:
            z = v[:, 1] - COPING_M
        elif o < HOLD_M and out > 0:  # the left wall; the right one's land behind is the freeway's, as measured
            z = np.fmax(z, v[:, 1] - COPING_M)
        if out > 0:
            z = np.where(shapely.contains_xy(under_deck, *places.T), np.fmin(z, v[:, 1] - COPING_M), z)
        meets = drawn(places) if o else np.full(len(s), -np.inf)
        z = np.where(meets > z - 0.1, np.minimum(z, meets) - SINK_M, z)
        columns.append(np.column_stack([places, z]))
    points = np.stack(columns, 1)
    n, m = points.shape[:2]
    i, j = (k.ravel() for k in np.meshgrid(np.arange(n - 1), np.arange(m - 1), indexing="ij"))
    quads = np.column_stack([i * m + j, i * m + j + 1, (i + 1) * m + j + 1, (i + 1) * m + j])
    return points.reshape(-1, 3), quads if out < 0 else quads[:, ::-1]


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT
    out.mkdir(parents=True, exist_ok=True)
    f, tile = Frame(), np.load(rg.OUT / "near_s23000.npz")
    drawn = LinearNDInterpolator(tile["verts"][:, :2], tile["verts"][:, 2])
    walls = [side_wall(f, "right", RIGHT), side_wall(f, "left", LEFT)]
    right, quads = ground_behind(f, RIGHT, -1, drawn)
    left, more = ground_behind(f, LEFT, 1, drawn)
    points, quads = np.vstack([right, left]), np.vstack([quads, more + len(right)])
    assert np.isfinite(points).all(), "ground outside the tile"
    parts, abutments, columns = deck(f)
    low, high = points[:, :2].min(0) - 2, points[:, :2].max(0) + 2
    box, picture = tile["box"], Image.open(rg.OUT / "near_s23000.jpg")
    px = picture.width / (box[2] - box[0])
    picture.crop(tuple(int(v) for v in ((low[0] - box[0]) * px, (box[3] - high[1]) * px, (high[0] - box[0]) * px, (box[3] - low[1]) * px))).save(out / "macarthur_ground.jpg", quality=90)
    plan = {"s0": FACE_S, "s1": ABUTMENT[0][1], "walls": walls, "walks": [], "walk_up": 0.0, "bars": between(f) + abutments, "columns": columns, "slabs": parts,
            "ground": {"points": points.round(3).tolist(), "quads": quads.tolist(), "box": [*low.tolist(), *high.tolist()]}}
    (out / "macarthur.json").write_text(json.dumps(plan))
    print(len(points), "ground points,", len(plan["bars"]), "bars,", len(columns), "columns,", len(parts), "slabs of", [round(shapely.Polygon([p[:2] for p in q["outline"]]).area) for q in parts], "m2")


if __name__ == "__main__":
    main()
