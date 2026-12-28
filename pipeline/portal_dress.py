"""The details a tunnel mouth shows from outside, planned from the faces the tunnel models already have.

Each daylight mouth's face (headwall) is a flat plate with square holes (blender/tunnel_layout.py portal_rings), which
looks too square on its own. Real cut-and-cover portals show their concrete's depth: a coping along the top, a cast surround
round each opening with its upper corners cut off, a pipe railing over the drop, and a drain pipe down the face. The runs,
pour lines and stains come from the game's shader (sim/src/builtWear.js, kind HEADWALL).

Input: plates.json (each face's outline and holes in (left, up) about our
track at the mouth). Output: data/red_line/portal_dress.json, triangles and tubes per mouth in metres about each face, which
blender/build_portal_dress.py turns into models. Run with the lidar venv's python (shapely 2.1 or later).

    portal_dress.py PLATES_JSON [OUT_JSON]
    portal_dress.py --test
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "red_line" / "portal_dress.json"

# ASSUMED, from the usual cast-in-place portal: sizes are not measured at any BART mouth.
SURROUND_W = 0.40  # how far the cast surround reaches out round an opening, on the face
SURROUND_D = 0.30  # how far it stands proud of the face
INSET_M = 0.01  # its inner sides stand this far inside the opening
SINK_M = 0.10  # its sides and fills start this far behind the fitted plane: two plates of one mouth can stand 7 cm apart
CHAMFER_M = 0.45  # the cut across each upper corner of an opening (a haunch's face)
SQUARE_FOOT_M = 1.2  # the lowest part of an opening keeps its square corners
COPING_UP, COPING_DOWN = 0.30, 0.22  # the coping's top over the face's top, and its foot under it
COPING_OUT, COPING_BACK = 0.25, 0.40  # in front of the face (its overhang throws a shadow line), and back into the ground
# Ivy hanging over the coping, as the open-air walls' (blender/wall_ivy.py): share of the face from each end, how far it
# hangs below the coping's top at most, how far it stands out, how high it piles up. It stops IVY_CLEAR_M over the surround.
# A sheet shorter than about 2 m shows only the ivy picture's ragged foot, so each hangs at least that long with its pile.
IVY = ((0.0, 0.4, 1.7, 0.45, 0.8), (0.5, 0.68, 1.3, 0.3, 0.6), (0.78, 1.0, 1.6, 0.4, 0.7))
IVY_CLEAR_M = 0.15
RAIL_HIGH, RAIL_MID, POST_EVERY = 1.07, 0.55, 2.0  # a 42 in. pipe railing (guardrail height), posts 2 m apart
RAIL_R, POST_R = 0.021, 0.024
DRAIN_R, DRAIN_OUT = 0.075, 0.11  # a 6 in. downpipe, held this far off the face
# North of MacArthur other lines' tracks run over our tunnel's first metres and cross the face's top. There the coping,
# railing and ivy leave a gap this far either side of the track's middle: ties 1.3 m, gravel and a train's side beyond them.
GAP_M = 2.2
CROSS_UP = (-1.0, 1.4)  # a track counts whose rail runs this far over the coping's top: lower, it is in the tunnel; higher, clear
# Two of those faces also reach under Highway 24, whose lanes run level with the coping. What a face keeps clear of the road and
# its barrier, in metres left of our track (surfaces of open_air/freeway_red_north.glb 1.2 m in front and behind, every 0.5 m).
CLEAR_OF_ROAD = {25752.91: (-np.inf, 9.2), 25869.87: (-0.4, np.inf)}
MIN_RUN_M = 1.0  # a shorter piece of coping between two gaps is left out
OPENING_M2 = 4.0  # holes smaller than this are not openings a train runs through
# San Bruno's south mouth and the short tunnel between Colma and Daly City are skipped: their faces get
# no details here.
SKIP = {-14065.0, -3778.5, -3630.8}
# The ride films show these mouths' openings square to the top, with no ivy hanging over the coping and no downpipe.
# They get the surround and coping only.
PLAIN = {-68.76, 21437.53, 23417.28, 25638.97, 25752.91, 25869.87, 27474.46, 32400.83}


def chamfered(hole: Polygon) -> Polygon:
    """The opening with its upper corners cut off; the lowest SQUARE_FOOT_M keeps its corners."""
    foot = hole.bounds[1]
    cut = hole.buffer(-CHAMFER_M, join_style="mitre").buffer(CHAMFER_M, join_style="bevel")
    if cut.is_empty:
        return hole
    keep = hole.intersection(box(-1e4, foot - 1.0, 1e4, foot + SQUARE_FOOT_M))
    return unary_union([cut.intersection(hole), keep]).buffer(0)


def tris_2d(poly) -> list[list[list[float]]]:
    """Triangles filling a polygon (with holes) in its own plane."""
    if poly.is_empty:
        return []
    found = shapely.constrained_delaunay_triangles(poly)
    return [[list(c) for c in t.exterior.coords[:3]] for t in getattr(found, "geoms", []) if t.area > 1e-6]


def on_plane(tris: list, a: float) -> list:
    """2D triangles (left, up) set at depth a in front of the face: (left, up, out)."""
    return [[[x, y, a] for x, y in t] for t in tris]


def walls_along(ring, a0: float, a1: float, skip_y: float | None = None) -> list:
    """Quads standing out of the face along a 2D polyline, from depth a0 to a1, as two triangles each.
    Edges lying along u = skip_y (the foot of an opening) are left out."""
    out = []
    pts = list(ring.coords)
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if skip_y is not None and abs(y0 - skip_y) < 1e-3 and abs(y1 - skip_y) < 1e-3:
            continue
        p = [[x0, y0, a0], [x1, y1, a0], [x1, y1, a1], [x0, y0, a1]]
        out += [[p[0], p[1], p[2]], [p[0], p[2], p[3]]]
    return out


def inset(hole: Polygon, foot: float) -> Polygon:
    """The opening INSET_M smaller at its sides and top, still down to the foot: the surround's inner sides then stand
    just inside the tunnel's walls rather than in their planes, where they flickered."""
    small = hole.buffer(-INSET_M, join_style="mitre")
    x0, y0, x1, _ = small.bounds
    return small.union(box(x0, foot - 1.0, x1, y0 + 1e-3))


def surround(face: Polygon, holes: list[Polygon], square: bool = False) -> list:
    """The cast surround round the openings: its front, its sides and the haunch faces in the cut-off corners."""
    foot = min(h.bounds[1] for h in holes)
    cut = [inset(h if square else chamfered(h), foot) for h in holes]
    reach = unary_union([h.buffer(SURROUND_W, join_style="mitre") for h in holes]).intersection(face.buffer(-0.05))
    reach = reach.intersection(box(-1e4, foot, 1e4, 1e4))
    front = reach.difference(unary_union(cut)).buffer(0)
    out = on_plane(tris_2d(front), SURROUND_D)
    for g in getattr(front, "geoms", [front]):
        for ring in [g.exterior, *g.interiors]:
            out += walls_along(ring, -SINK_M, SURROUND_D, skip_y=foot)
    corners = unary_union(holes).difference(unary_union(cut)).buffer(0)  # what the haunches fill, just inside the face
    return out + on_plane(tris_2d(corners), -SINK_M)


def top_edge(face: Polygon) -> tuple[float, float, float]:
    """The ends of the face's top and the height of the coping's top over it."""
    top = face.bounds[3]
    l0, _, l1, _ = face.exterior.intersection(box(-1e4, top - 0.02, 1e4, top + 1.0)).bounds
    return l0, l1, top + COPING_UP


def runs_between(l0: float, l1: float, crossings: list[float]) -> list[tuple[float, float]]:
    """What is left of l0 to l1 with a gap of GAP_M either side of every crossing track."""
    out, at = [], l0
    for x in sorted(crossings):
        if x - GAP_M - at >= MIN_RUN_M:
            out.append((at, x - GAP_M))
        at = max(at, x + GAP_M)
    return [*out, (at, l1)] if l1 - at >= MIN_RUN_M else out


def coping(l0: float, l1: float, hi: float) -> list:
    """A cap along the face's top: from COPING_OUT in front to COPING_BACK behind, its top at hi."""
    lo = hi - COPING_UP - COPING_DOWN
    v = np.array([[l0, lo, -COPING_BACK], [l1, lo, -COPING_BACK], [l1, hi, -COPING_BACK], [l0, hi, -COPING_BACK],
                  [l0, lo, COPING_OUT], [l1, lo, COPING_OUT], [l1, hi, COPING_OUT], [l0, hi, COPING_OUT]])
    quads = [(4, 5, 6, 7), (3, 2, 6, 7), (0, 1, 5, 4), (0, 3, 7, 4), (1, 2, 6, 5)]  # front, top, foot, the two ends
    return [[v[q[0]].tolist(), v[q[1]].tolist(), v[q[2]].tolist()] for q in quads] + \
           [[v[q[0]].tolist(), v[q[2]].tolist(), v[q[3]].tolist()] for q in quads]


def railing(l0: float, l1: float, top: float) -> list[dict]:
    """Posts and two rails along the coping, a little back from its front."""
    a = -0.15
    n = max(1, int(round((l1 - l0 - 0.6) / POST_EVERY)))
    posts = np.linspace(l0 + 0.3, l1 - 0.3, n + 1)
    tubes = [{"a": [float(x), top, a], "b": [float(x), top + RAIL_HIGH, a], "r": POST_R} for x in posts]
    return tubes + [{"a": [l0 + 0.3, top + h, a], "b": [l1 - 0.3, top + h, a], "r": RAIL_R} for h in (RAIL_HIGH, RAIL_MID)]


def drain(face: Polygon, holes: list[Polygon], top: float) -> list[dict]:
    """A downpipe from under the coping to the foot of the face, right of the rightmost opening, where it fits."""
    foot = min(h.bounds[1] for h in holes)
    x = min(h.bounds[0] for h in holes) - SURROUND_W - 0.35
    if not face.buffer(-0.2).contains(LineString([(x, foot + 0.3), (x, top - 0.3)])):
        return []
    elbow = top - COPING_DOWN - 0.12
    return [{"a": [x, top - COPING_DOWN, DRAIN_OUT], "b": [x, foot, DRAIN_OUT], "r": DRAIN_R},
            {"a": [x, elbow, DRAIN_OUT], "b": [x, elbow, -0.05], "r": DRAIN_R}]


def walk_ends(holes: list[Polygon], walks: list) -> list:
    """The ends of the walkways in an opening, on the face's plane: where the opening runs down past a walkway's edge, the
    hollow under the walk showed the sky through it (Westbrae, s 32401: it looked like a dark plate between the tracks)."""
    if not holes or not walks:
        return []
    foot = min(h.bounds[1] for h in holes)
    shut = unary_union([box(lo, foot - 0.1, hi, top) for lo, hi, top in walks]).intersection(unary_union(holes))
    return on_plane(tris_2d(shut.buffer(0)), -SINK_M)


def ivy(l0: float, l1: float, hi: float, holes: list[Polygon]) -> list[list]:
    """Runs for blender/wall_ivy.py along the coping's front, in the face's across, kept off the openings' surrounds."""
    room = hi - max((h.bounds[3] for h in holes), default=hi - 3.0) - SURROUND_W - IVY_CLEAR_M
    width = l1 - l0
    return [["left", l0 + a * width, l0 + b * width, min(hang, room), out, pile]
            for a, b, hang, out, pile in IVY if room > 0.3 and (b - a) * width > 2.0]


def crossings(plate: dict, s: float, line: np.ndarray, tracks: list[np.ndarray]) -> list[float]:
    """Where other tracks (rows of x, y, z) cross the plane of a face at our s, near the height of its coping: how far left of ours."""
    i = int(np.clip(np.searchsorted(line[:, 0], s), 3, len(line) - 4))  # as blender/build_portal_dress.py mouth_frame
    at = line[i - 1, 1:4] + (s - line[i - 1, 0]) / (line[i, 0] - line[i - 1, 0]) * (line[i, 1:4] - line[i - 1, 1:4])
    t = (line[i + 3, 1:3] - line[i - 3, 1:3]) / np.linalg.norm(line[i + 3, 1:3] - line[i - 3, 1:3])
    l0, l1, hi = top_edge(Polygon(plate["outer"]))
    found = []
    for track in tracks:
        off = track - at
        left, along = off[:, 0] * -t[1] + off[:, 1] * t[0], off[:, 0] * t[0] + off[:, 1] * t[1]
        out = along - plate["along"] - plate.get("tilt", 0.0) * left
        for k in np.nonzero(out[:-1] * out[1:] < 0)[0]:
            f = out[k] / (out[k] - out[k + 1])
            x, up = left[k] + f * (left[k + 1] - left[k]), off[k, 2] + f * (off[k + 1, 2] - off[k, 2])
            if l0 - GAP_M < x < l1 + GAP_M and CROSS_UP[0] < up - hi < CROSS_UP[1]:
                found.append(float(x))
    return sorted(found)


def plan_plate(plate: dict, crossed: list[float] = (), clear: tuple[float, float] = (-np.inf, np.inf), plain: bool = False) -> dict:
    """Everything one face gets, in (left, up, out) about its own plane; out is toward the open air. crossed: crossings();
    clear: the part of the top that may carry a coping and railing, as CLEAR_OF_ROAD."""
    outer = Polygon(plate["outer"])
    holes = [Polygon(h) for h in plate["holes"] if Polygon(h).area > OPENING_M2]
    l0, l1, top = top_edge(outer)
    free = runs_between(max(l0, clear[0]), min(l1, clear[1]), crossed)
    cap = [tri for a, b in free for tri in coping(a, b, top)]
    parts = {"concrete": (surround(outer, holes, plain) if holes else []) + walk_ends(holes, plate.get("walks", [])), "coping": cap}
    tubes = {"rail": [pipe for a, b in free for pipe in railing(a, b, top)], "drain": drain(outer.difference(unary_union(holes)), holes, outer.bounds[3]) if holes and not plain else []}
    return {"along": plate["along"], "tilt": plate.get("tilt", 0.0), "lean": plate.get("lean", 0.0), "out": plate["out"], "parts": parts, "tubes": tubes,
            "ivy": {"runs": [] if plain else [run for a, b in free for run in ivy(a, b, top, holes)], "front": COPING_OUT, "top": top}}


def track_rows(path: Path) -> np.ndarray:
    return np.array([p[:4] for p in json.loads(path.read_text())["points"]], float)


def plan(plates: dict) -> dict:
    line = track_rows(ROOT / "assets" / "sf" / "centerline_red.json")
    tracks = [track_rows(p)[:, 1:4] for p in sorted((ROOT / "data" / "red_line" / "corridor").glob("track_*.json"))]
    return {key: [plan_plate(p, crossings(p, float(key), line, tracks), CLEAR_OF_ROAD.get(float(key), (-np.inf, np.inf)), float(key) in PLAIN) for p in faces] for key, faces in plates.items()
            if faces and not any(abs(float(key) - s) < 2.0 for s in SKIP)}


def test() -> None:
    """A box mouth 12 m wide with one opening: the surround stays out of the opening's lower part and its bottom corners,
    the haunches fill only the upper corners, the coping spans the face's top, the downpipe stands right of the opening."""
    face = {"outer": [[-6, -1], [6, -1], [6, 6.45], [-6, 6.45]], "holes": [[[-2.25, -0.5], [2.75, -0.5], [2.75, 4.45], [-2.25, 4.45]]],
            "along": 0.0, "out": 1}
    hole = Polygon(face["holes"][0])
    cut = chamfered(hole)
    assert abs(hole.area - cut.area - 2 * 0.5 * CHAMFER_M ** 2) < 0.05, (hole.area, cut.area)
    assert cut.contains(box(-2.2, -0.45, 2.7, -0.5 + SQUARE_FOOT_M - 0.05)), "the lower part of the opening stays square"
    got = plan_plate(face)
    pts = np.array([p for t in got["parts"]["concrete"] for p in t])
    edge = INSET_M + 1e-3  # the surround's inner sides stand INSET_M inside the opening, off the tunnel walls' planes
    inside = (pts[:, 0] > -2.25 + edge) & (pts[:, 0] < 2.75 - edge) & (pts[:, 1] < 4.45 - CHAMFER_M - edge)
    assert not inside.any(), "nothing of the surround stands in the opening where a train runs"
    assert pts[:, 2].max() <= SURROUND_D + 1e-9 and pts[:, 2].min() >= -SINK_M - 1e-9
    cop = np.array([p for t in got["parts"]["coping"] for p in t])
    assert abs(cop[:, 0].min() + 6) < 1e-6 and abs(cop[:, 0].max() - 6) < 1e-6 and abs(cop[:, 1].max() - 6.75) < 1e-6
    assert got["tubes"]["drain"] and got["tubes"]["drain"][0]["a"][0] < -2.25 - SURROUND_W
    shut = walk_ends([hole], [[1.67, 2.75, 0.73]])
    area = sum(Polygon([q[:2] for q in tri]).area for tri in shut)
    assert abs(area - (2.75 - 1.67) * (0.73 + 0.5)) < 0.01, area
    runs = got["ivy"]["runs"]
    assert runs and all(top - hang >= 4.45 + SURROUND_W + IVY_CLEAR_M - 1e-9 for _, _, _, hang, _, _ in runs for top in [got["ivy"]["top"]]), runs
    assert all(-6 <= a < b <= 6 for _, a, b, *_ in runs)
    line = np.array([[s, 0.0, s, 10.0] for s in range(0, 100, 5)], float)  # due north; left is west
    over = np.array([[-2.0, y, 16.9] for y in range(0, 100, 5)], float)  # 2 m left, its rail 0.15 m over the coping's top
    inside = over + [3.0, 0.0, -6.9]  # the same in the tunnel
    assert crossings(face, 50.0 + 1e-6, line, [over, inside]) == [2.0]
    split = plan_plate(face, [2.0])
    ends = [sorted((p["a"][0], p["b"][0])) for p in split["tubes"]["rail"]] + [r[1:3] for r in split["ivy"]["runs"]]
    ends += [[min(q[0] for q in tri), max(q[0] for q in tri)] for tri in split["parts"]["coping"]]
    assert ends and all(b <= 2.0 - GAP_M + 1e-9 or a >= 2.0 + GAP_M - 1e-9 for a, b in ends), "nothing stands where the track crosses"
    assert plan_plate(face, [])["tubes"] == got["tubes"]
    beside_road = plan_plate(face, clear=(-np.inf, 1.0))
    assert max(q[0] for tri in beside_road["parts"]["coping"] for q in tri) <= 1.0, "nothing stands in the lanes"
    assert max(p["b"][0] for p in beside_road["tubes"]["rail"]) < 1.0
    print("portal_dress test ok")


def main() -> None:
    if "--test" in sys.argv:
        test()
        return
    planned = plan(json.loads(Path(sys.argv[1]).read_text()))
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else OUT
    out.write_text(json.dumps(planned))
    for key, faces in planned.items():
        print(key, [(f["along"], {k: len(v) for k, v in f["parts"].items()}, {k: len(v) for k, v in f["tubes"].items()}) for f in faces])


if __name__ == "__main__":
    main()
