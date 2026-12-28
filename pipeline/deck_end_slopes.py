"""Lays the ground under a road deck's end on planes.

Behind a retaining wall wall_ground.py lays the land on the lidar's bare ground, and under a bridge that ground runs on at
the abutments' height, so at Northgate Avenue by MacArthur the raised sheet folded down under both decks in crumpled facets,
the car park and sidewalk pieces street_surfaces.py draped on it folded with it, and at the deck's west end the sheet stood
half a metre up into its soffit. Real abutments there have one paved slope. Here, in each listed place, the tunnel-mouth
sheet (where the raised land lies) goes onto three planes fitted to it: the slope, the land at its foot and the land at its
top, whichever of foot and slope is higher and never higher than the top, nor nearer a deck's soffit than UNDER_M. The
planes meet in straight lines, the foot and the crest. The change fades out over FADE_M to the place's edges and to the
sheet's own edges, where it meets the tile's cells. Street pieces on the slope itself are left out, whether the ground
under them moved or not, and so are those in front of a deck's walled end whose ground moved: what was left of car park and
sidewalk lay on the old sheet where it already sloped, a white arrow from the southbound cab. The others, on the top
or at the foot, move with the ground.

  tools/lidar/.venv/bin/python pipeline/deck_end_slopes.py           every place in SLOPES
  tools/lidar/.venv/bin/python pipeline/deck_end_slopes.py --check   the self-check
Run it after wall_ground.py and before bed_hold.py (pipeline/ground_chain.sh).
Reads    data/open_air/<stretch>/freeway.json (the decks' soffits)
Changes  data/red_line/ground/<tile>_mouth.npz (ground_v, ground_t) and <tile>_streets.npz for each place
"""
from __future__ import annotations

import json
import sys

import numpy as np
import shapely
from scipy.spatial import cKDTree

import red_line_ground as rg
from port_mouth_ground import drape

UNDER_M = 0.5   # the ground keeps this far under a deck's soffit
FADE_M = 4.0    # the planes fade into the ground as it was over this far, at a place's edges and the sheet's
GRID_M = 1.0    # the sheet's triangles in a place are split to this, so the foot and the crest come out nearly straight
SIDE_M = 2.5    # past a carriageway's side the deck goes on: sidewalks, and the median between two (pipeline/macarthur_cut.py slabs)
BAND_M = 0.5    # the slope's plane is fitted to the points this far from its foot and its top, where it bends
# Each place: its tile and stretch, the decks over it (OSM ways), a box of s and metres left of our track, and the heights over
# the rail that part foot, slope and top, for fitting the three planes.
SLOPES = [
    {"tile": "near_s23000", "stretch": "red_north", "ways": (36931705, 36982348), "s": (23460.0, 23502.0), "left": (15.0, 34.0),
     "foot": 0.3, "top": 4.6},  # Northgate Avenue's west abutment over the MacArthur cut
]


def box_polygon(line: rg.Line, s: tuple[float, float], left: tuple[float, float]) -> shapely.Polygon:
    """The place's outline: its box of s and left, along the track's curve every metre."""
    ss = np.arange(s[0], s[1] + 1e-9, 1.0)
    at = np.column_stack([np.interp(ss, line.s, line.xy[:, k]) for k in (0, 1)])
    t = np.column_stack([np.interp(ss, line.s, line.t[:, k]) for k in (0, 1)])
    side = np.column_stack([-t[:, 1], t[:, 0]]) / np.hypot(*t.T)[:, None]
    return shapely.Polygon(np.vstack([at + left[0] * side, (at + left[1] * side)[::-1]]))


def soffits(stretch: str, ways: tuple[int, ...]) -> list[dict]:
    """The bridge decks of these ways: points every 0.5 m (n, 2), their soffit heights, across-direction and half width."""
    out = []
    for c in json.loads((rg.bc.DATA / "open_air" / stretch / "freeway.json").read_text())["carriageways"]:
        if c["osm_way"] not in ways or not c["bridge"] or len(c["points"]) < 2:
            continue
        p = np.array([q[:3] for q in c["points"]], float)
        u = np.r_[0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]
        t = np.arange(0, u[-1] + 1e-9, 0.5)
        xy = np.column_stack([np.interp(t, u, p[:, k]) for k in (0, 1)])
        d = np.gradient(xy, axis=0)
        out.append({"xy": xy, "soffit": np.interp(t, u, p[:, 2]) - c["depth"], "half": c["width"] / 2,
                    "left": np.column_stack([-d[:, 1], d[:, 0]]) / np.maximum(np.hypot(*d.T), 1e-9)[:, None]})
    return out


def abutments(stretch: str, ways: tuple[int, ...]) -> list[tuple[np.ndarray, np.ndarray]]:
    """Each walled end of these ways' decks: the end point, and the unit direction from it into the deck."""
    out = []
    for c in json.loads((rg.bc.DATA / "open_air" / stretch / "freeway.json").read_text())["carriageways"]:
        if c["osm_way"] not in ways or not c["bridge"] or len(c["points"]) < 2:
            continue
        p = np.array([q[:2] for q in c["points"]], float)
        for walled, end, next_ in zip(c.get("walls", [False, False]), (p[0], p[-1]), (p[1], p[-2])):
            if walled:
                out.append((end, (next_ - end) / np.hypot(*(next_ - end))))
    return out


def in_front(xy: np.ndarray, ends: list[tuple[np.ndarray, np.ndarray]]) -> np.ndarray:
    """How far each place lies in front of the abutment line, toward the decks (behind it, negative): measured from the
    nearest walled end, across its deck's end."""
    if not ends:
        return np.full(len(xy), np.inf)
    at = np.array([e for e, _ in ends])
    near = cKDTree(at).query(xy)[1]
    return np.einsum("ij,ij->i", xy - at[near], np.array([d for _, d in ends])[near])


def ceiling(xy: np.ndarray, decks: list[dict]) -> np.ndarray:
    """The highest the ground may stand under any of the decks at each place, UNDER_M under its soffit; inf where no deck is over it."""
    out = np.full(len(xy), np.inf)
    for d in decks:
        _, i = cKDTree(d["xy"]).query(xy)
        rel = xy - d["xy"][i]
        off = np.einsum("ij,ij->i", rel, d["left"][i])
        along = np.abs(np.einsum("ij,ij->i", rel, d["left"][i][:, ::-1] * [1, -1]))
        over = (np.abs(off) <= d["half"] + SIDE_M) & (along <= 0.5)
        out = np.where(over, np.minimum(out, d["soffit"][i] - UNDER_M), out)
    return out


def plane(xyz: np.ndarray):
    """The least-squares plane through the points (n, 3), as a function of places (n, 2)."""
    o = xyz[:, :2].mean(0)
    (a, b, c), *_ = np.linalg.lstsq(np.column_stack([xyz[:, :2] - o, np.ones(len(xyz))]), xyz[:, 2], rcond=None)
    return lambda xy: (xy - o) @ [a, b] + c


def target(xy: np.ndarray, z: np.ndarray, rail: np.ndarray, foot: float, top: float, roof: np.ndarray) -> np.ndarray:
    """The planes' height at each place: foot, slope and top fitted to the points z (heights over the rail decide which)."""
    over = z - rail
    parts = (over <= foot, (over > foot + BAND_M) & (over < top - BAND_M), over >= top)
    low, mid, high = (plane(np.column_stack([xy[k], z[k]])) for k in parts)
    return np.minimum(np.minimum(high(xy), roof), np.maximum(mid(xy), low(xy)))


def split(v: np.ndarray, t: np.ndarray, there: shapely.Polygon) -> tuple[np.ndarray, np.ndarray]:
    """The triangles that reach into the place split in two at their longest side until none is longer than GRID_M
    (port_mouth_ground.finer, with this place's size)."""
    tris = v[t].astype(float)
    while True:
        side = np.linalg.norm(tris - np.roll(tris, -1, 1), axis=2)
        side[~shapely.intersects(shapely.polygons(tris[:, :, :2]), there)] = 0
        k, long = side.argmax(1), side.max(1) > GRID_M
        if not long.any():
            break
        a, b, c = (tris[long, (k[long] + n) % 3] for n in range(3))
        tris = np.concatenate([tris[~long], np.stack([a, (a + b) / 2, c], 1), np.stack([(a + b) / 2, b, c], 1)])
    both, at = np.unique(tris.reshape(-1, 3).round(4), axis=0, return_inverse=True)
    return both, at.reshape(-1, 3)


def sheet_edge(t: np.ndarray) -> np.ndarray:
    """The corners on the sheet's own edge: on a side only one triangle has."""
    sides = np.sort(np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), 1)
    once, count = np.unique(sides, axis=0, return_counts=True)
    return np.unique(once[count == 1])


def fade(xy: np.ndarray, place: shapely.Polygon, edge_xy: np.ndarray) -> np.ndarray:
    """How much of the change each corner takes: 1 FADE_M inside the place and the sheet, 0 at their edges and outside."""
    inside = shapely.contains_xy(place, *xy.T)
    to_edge = shapely.distance(place.exterior, shapely.points(xy))
    if len(edge_xy):
        to_edge = np.minimum(to_edge, cKDTree(edge_xy).query(xy)[0])
    return np.where(inside, np.clip(to_edge / FADE_M, 0, 1), 0.0)


def lay(mouth: dict, streets: dict, place: shapely.Polygon, line: rg.Line, spec: dict, decks: list[dict],
        ends: list[tuple[np.ndarray, np.ndarray]]) -> tuple[dict, dict, int, float]:
    """The mouth sheet laid on the planes in the place, and the streets on it; the number of street triangles left out, and
    the most a corner moved. Only the walled ends at the place count: the decks' far abutments lie across the track."""
    ends = [(e, d) for e, d in ends if shapely.distance(place, shapely.Point(e)) < FADE_M]
    assert ends, "a walled deck end at the place"
    v, t = split(mouth["ground_v"], mouth["ground_t"], place)
    w = fade(v[:, :2], place, v[sheet_edge(t), :2])
    rail = line.measure(v[:, :2])[4]
    inside = shapely.contains_xy(place, *v[:, :2].T)
    roof = ceiling(v[:, :2], decks)
    want = target(v[inside, :2], v[inside, 2], rail[inside], spec["foot"], spec["top"], roof[inside])
    z = v[:, 2].copy()
    z[inside] += w[inside] * (want - z[inside])
    held = inside & (w > 0)
    z[held] = np.minimum(z[held], roof[held])
    before, after = v[t], np.column_stack([v[:, :2], z])[t]
    new_mouth = {**mouth, "ground_v": np.column_stack([v[:, :2], z]).astype(np.float32), "ground_t": t.astype(np.int32), "sloped": np.array(1)}
    new_streets, dropped = dict(streets), 0
    for kind in (k for k in ("road", "walk", "kerb", "bed") if f"{k}_v" in streets):
        sv, st = streets[f"{kind}_v"].astype(float), streets[f"{kind}_t"]
        centre = sv[st, :2].mean(1)
        was, now = drape(before, centre), drape(after, centre)
        crail = line.measure(centre)[4]
        moved, slope = np.nan_to_num(np.abs(now - was)) > 0.05, (now - crail > spec["foot"]) & (now - crail < spec["top"])
        on_slope = shapely.contains_xy(place, *centre.T) & (slope | (moved & (in_front(centre, ends) > 0)))
        dropped += int(on_slope.sum())
        under_was, under_now = drape(before, sv[:, :2]), drape(after, sv[:, :2])
        moved = np.where(np.isfinite(under_was) & np.isfinite(under_now), under_now - under_was, 0.0)
        new_streets[f"{kind}_v"] = np.column_stack([sv[:, :2], sv[:, 2] + moved]).astype(np.float32)
        new_streets[f"{kind}_t"] = st[~on_slope].astype(np.int32)
    return new_mouth, new_streets, dropped, float(np.abs(z - v[:, 2]).max())


def check() -> None:
    xy = np.array(np.meshgrid(np.arange(0, 40.0, 1), np.arange(0, 20.0, 1))).reshape(2, -1).T
    flat_top, foot_z = 5.0, 0.0
    slope = (25 - xy[:, 0]) / 2.0  # a 1 in 2 slope from x 15 (top) to x 25 (foot)
    folds = np.where((xy[:, 0] > 17) & (xy[:, 0] < 23), 0.6 * np.sin(xy[:, 1]), 0)
    z = np.clip(slope, foot_z, flat_top) + folds
    rail = np.zeros(len(xy))
    want = target(xy, z, rail, 0.3, 4.6, np.full(len(xy), np.inf))
    assert np.abs(want - np.clip(slope, foot_z, flat_top)).max() < 0.5, "the planes find the slope, its foot and its top"
    ends = [(np.array([15.0, 0.0]), np.array([1.0, 0.0]))]
    assert np.allclose(in_front(np.array([[10.0, 3.0], [18.0, -2.0]]), ends), [-5.0, 3.0]), "in front of the line, toward the deck"
    assert want.max() <= flat_top + 0.05 and want.min() >= foot_z - 0.05, "never over the top nor under the foot"
    roof = np.where(xy[:, 0] < 12, 3.0, np.inf)
    assert target(xy, z, rail, 0.3, 4.6, roof)[xy[:, 0] < 12].max() <= 3.0, "under a deck the top stays under its soffit"
    place = shapely.box(5, 5, 35, 15)
    w = fade(xy, place, np.zeros((0, 2)))
    assert w[(xy[:, 0] == 20) & (xy[:, 1] == 10)][0] == 1 and (w[~shapely.contains_xy(place, *xy.T)] == 0).all(), "full inside, none outside"
    tri = np.array([[0, 1, 2], [0, 2, 3]])
    assert set(sheet_edge(tri).tolist()) == {0, 1, 2, 3}, "a square's corners are all on its edge"
    v, t = split(np.array([[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0]], float), tri, shapely.box(0, 0, 10, 10))
    assert np.linalg.norm(v[t] - np.roll(v[t], -1, 1), axis=2).max() <= GRID_M + 1e-9, "split to the grid"
    print("deck_end_slopes checks pass")


def main() -> None:
    if "--check" in sys.argv:
        check()
        return
    unknown = [a for a in sys.argv[1:] if a.startswith("-")]
    if unknown:
        raise SystemExit(f"unknown option {unknown[0]}\n{__doc__}")
    line = rg.Line()
    for spec in SLOPES:
        mpath, spath = rg.OUT / f"{spec['tile']}_mouth.npz", rg.OUT / f"{spec['tile']}_streets.npz"
        mouth, streets = dict(np.load(mpath)), dict(np.load(spath))
        assert "sloped" not in mouth, f"{mpath.name} was laid already: run the ground chain from mouth_ground.py again"
        place = box_polygon(line, spec["s"], spec["left"])
        new_mouth, new_streets, dropped, most = lay(mouth, streets, place, line, spec, soffits(spec["stretch"], spec["ways"]),
                                                    abutments(spec["stretch"], spec["ways"]))
        np.savez_compressed(mpath, **new_mouth)
        np.savez_compressed(spath, **new_streets)
        rg.bc.log(f"  {spec['tile']}: sheet laid on planes at s {spec['s'][0]:.0f} to {spec['s'][1]:.0f}, "
                  f"corners moved up to {most:.2f} m, {dropped} street triangles left out")


if __name__ == "__main__":
    main()
