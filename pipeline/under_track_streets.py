"""Lets the near ground down to the street where a street passes under the track at Richmond.

Macdonald and Barrett Avenues go under BART's tracks south and north of Richmond's platform. The near ground's 10 m cells
did not follow them down: where a cell reached the track's bank or the other track's bed it rose with it, so the drawn
streets ran over a hump up to 6 m over the road the lidar shows, and leaned up to 40 degrees across, and the road cars
(which lean no more than car_ground.LEAN_MOST) floated on one side. Here every near-tile corner within FULL_M of such a
street's axis goes down to the street's own height, read from the 0.5 m lidar along the axis, and from there out to
FULL_M + CELL_M no higher than a bank of rg.BANK_SLOPE up from it. Only where the street lies STREET_UNDER_M or more under
the nearer track's rail (the rule open_air_rail.py uses to stop its fences at a street). It only goes down, so a second
run moves nothing. The ballast of track at grade or in a cut keeps its hold within HOLD_M of that track's centre.
  tools/lidar/.venv/bin/python pipeline/under_track_streets.py          after deck_ground.py, before street_surfaces.py
  tools/lidar/.venv/bin/python pipeline/under_track_streets.py --dry    say what would move, write nothing
  tools/lidar/.venv/bin/python pipeline/under_track_streets.py --check  the self-check
In the boxes of LEVELLED every street does so, wherever the track is, and goes up to its height as well as down:
there the lidar's street dips under a freeway or a railroad, and the cells made steps of 1 to 2.5 m across it.
Reads  data/open_air/cache/osm_red_north.json (the streets' axes), data/open_air/red_north/lidar_s*.npz (dtm),
       for LEVELLED the near tiles' own street data (street_surfaces.near_elements) and that stretch's lidar,
       assets/sf/centerline_red.json and centerline_red_other.json, data/red_line/ground/near_s*.npz
Writes the near_s*.npz that change, and their stamps.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter, grey_opening, median_filter, uniform_filter1d
from scipy.spatial import cKDTree

import red_line_ground as rg
from fresh import stamp

STREETS = ("Macdonald Avenue", "Barrett Avenue")  # [OSM] names
LIDAR = ("lidar_s41500", "lidar_s42000")   # data/open_air/red_north
HALF_M = 6.0           # the widest of the four carriageways (Barrett's three lanes, open_air_ground.STREET_W 13 m) ...
FULL_M = HALF_M + 4.0  # ... and its sidewalk: every corner this near the axis is the street's height
STREET_UNDER_M = 2.5   # open_air_rail.STREET_UNDER_M: a street this far under the rail passes under the line
HOLD_M = 4.0           # open_air_ground.BALLAST_M: at grade, the ballast reaches this far from the track's centre
STEP_M, SMOOTH_M, PIER_M = 1.0, 1.0, 9.0  # the axis read every metre on the lidar smoothed this much; a pier or a car on
                                          # the road is shorter than PIER_M along it, so a running median takes it out
LEAST_M = 0.05         # drawn_bed_ground.LEAST_M: a smaller drop is not worth a tile
# (x0, y0, x1, y1 in plan metres, the lidar's stretch and file) where every street takes the lidar's height
LEVELLED = [
    (11345.0, 7825.0, 11640.0, 7925.0, "west_oakland", "lidar_s18500"),   # 7th Street and Frontage Road under I-880
    (3640.0, -13680.0, 3760.0, -13500.0, "red_south", "lidar_s-15500"),   # North McDonnell Road under SFO's ramps
    (-3300.0, -3620.0, -3235.0, -3510.0, "red_south", "lidar_s-3000"),    # Alemany Boulevard and a ramp under John Daly Boulevard
    (-1915.0, -2960.0, -1840.0, -2890.0, "red_south", "lidar_s-1000"),    # San Jose Avenue at Daly City
]
FAR_UNDER_M = 0.15     # the far ground stays this far under the streets of the boxes
SUNK_M, KEEP_M = 0.5, (7.0, 7.0, 7.0, 14.5)  # a street this far under its height is sunk; the corners put back lie this near, the last past a cell's diagonal
OWN_M = 4.5            # this near a street's axis the ground is that street's, whatever passes beside it
APART_M = 1.5          # where streets this far apart in height share a corner, as beside a bridge's end, the ground stays as it is
DECK_M = 25.0          # the lidar's bare ground jumps up to the deck where one crosses a street: a hump shorter than this along it is cut off
ROOT = rg.bc.ROOT


def axes() -> dict[str, list[np.ndarray]]:
    """Each street's carriageways as (n, 2) local points."""
    sf = json.loads((ROOT / "assets/sf/centerline_red.json").read_text())["origin"]
    frame = rg.bc.Frame(sf["lat"], sf["lon"])
    out = {name: [] for name in STREETS}
    for e in json.loads((rg.bc.DATA / "open_air/cache/osm_red_north.json").read_text())["elements"]:
        name = e.get("tags", {}).get("name")
        if e.get("type") == "way" and name in out and "highway" in e["tags"] and "geometry" in e:
            out[name].append(frame.en([(g["lat"], g["lon"]) for g in e["geometry"]]))
    return out


def lidar(stretch: str = "red_north", names: tuple[str, ...] = LIDAR):
    """The bare ground at (n, 2) places, smoothed SMOOTH_M; NaN off the survey."""
    tiles = []
    for name in names:
        d = np.load(rg.bc.DATA / f"open_air/{stretch}/{name}.npz")
        z, cell = d["dtm"].astype(float), float(d["cells"][0])
        known = np.isfinite(z)
        weight = gaussian_filter(known.astype(float), SMOOTH_M / cell)
        smooth = gaussian_filter(np.where(known, z, 0), SMOOTH_M / cell) / np.maximum(weight, 1e-9)
        tiles.append((np.where(weight > 0.3, smooth, np.nan), d["near_box"], cell))

    def at(xy: np.ndarray) -> np.ndarray:
        out = np.full(len(xy), np.nan)
        for z, box, cell in tiles:
            c = np.floor((xy - box[:2]) / cell).astype(int)
            on = (c >= 0).all(1) & (c[:, 1] < z.shape[0]) & (c[:, 0] < z.shape[1]) & np.isnan(out)
            out[on] = z[c[on, 1], c[on, 0]]
        return out
    return at


def levels(axis: np.ndarray, ground, decks: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """The axis every STEP_M and the street's height there: the lidar with piers and cars taken out, and decks if asked."""
    along = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(axis, axis=0).T))])
    m = np.arange(0, along[-1], STEP_M)
    pts = np.column_stack([np.interp(m, along, axis[:, k]) for k in (0, 1)])
    z = ground(pts)
    ok = np.isfinite(z)
    if ok.sum() < 3:
        return pts[:0], z[:0]
    z = median_filter(np.interp(m, m[ok], z[ok]), int(PIER_M / STEP_M) | 1, mode="nearest")
    if decks:
        z = grey_opening(z, int(DECK_M / STEP_M) | 1, mode="nearest")
        pts, z = pts[ok], z[ok]  # and nothing is made up where the survey ends
    return pts, uniform_filter1d(z, 5, mode="nearest")


def tracks() -> list[tuple[cKDTree, np.ndarray, np.ndarray]]:
    """Both tracks: a tree of their points, the rail's height at each and whether it lies on ballast there."""
    out = []
    for name in ("centerline_red.json", "centerline_red_other.json"):
        c = json.loads((ROOT / "assets/sf" / name).read_text())
        p = np.array(c["points"], float)
        ballast = np.zeros(len(p), bool)
        for g in c["segments"]:
            if g["kind"] in ("at_grade", "cut"):
                ballast |= (p[:, 0] >= g["s0"]) & (p[:, 0] < g["s1"])
        out.append((cKDTree(p[:, 1:3]), p[:, 3], ballast))
    return out


def let_down(verts: np.ndarray, streets: list[tuple[np.ndarray, np.ndarray]], rails) -> np.ndarray:
    """The corners' new heights. streets: (axis points (n, 2), heights (n,)) of each carriageway."""
    z = verts[:, 2].copy()
    xy = verts[:, :2]
    held = np.zeros(len(verts), bool)
    rail = np.full(len(verts), np.inf)
    for tree, top, ballast in rails:
        d, i = tree.query(xy)
        held |= ballast[i] & (d < HOLD_M)
        rail = np.minimum(rail, np.where(d < 60, top[i], np.inf))
    for pts, level in streets:
        if not len(pts):
            continue
        d, i = cKDTree(pts).query(xy)
        under = level[i] < rail - STREET_UNDER_M
        cap = level[i] + rg.BANK_SLOPE * np.maximum(d - FULL_M, 0)
        reach = under & (d < FULL_M + rg.CELL_M) & ~held
        z = np.where(reach & (cap < z - LEAST_M), cap, z)
    return z


def levelled(verts: np.ndarray, street: tuple[np.ndarray, np.ndarray], rails, over: np.ndarray) -> np.ndarray:
    """The corners' new heights by the streets of one box, up or down. street: every point (n, 2) of their axes and its height.
    over: (n, 3) places on freeways and railroads that lie on the ground, which the ground is not raised into."""
    z, xy = verts[:, 2].copy(), verts[:, :2]
    pts, level = street
    near, want = np.zeros(len(verts), bool), z.copy()
    for n, close in enumerate(cKDTree(pts).query_ball_point(xy, FULL_M + rg.CELL_M)):
        if close:  # where a street passes beside a higher one, the ground keeps to the lower: it may not stand in its road
            off, close = np.hypot(*(pts[close] - xy[n]).T), np.array(close)
            if off.min() < OWN_M:  # but on a street's own pavement it is that street's, as where one climbs to a bridge
                off, close = off[off < OWN_M], close[off < OWN_M]
            slack = rg.BANK_SLOPE * np.maximum(off - FULL_M, 0)
            near[n], want[n] = True, min(max(z[n], (level[close] - slack).max()), (level[close] + slack).min())
    for tree, _, ballast in rails:
        far, k = tree.query(xy)
        near &= ~(ballast[k] & (far < HOLD_M))
    if len(over):
        for n, close in enumerate(cKDTree(over[:, :2]).query_ball_point(xy, rg.CELL_M)):
            if near[n] and close and want[n] > z[n]:
                want[n] = max(z[n], min(want[n], over[close, 2].min() - rg.GAP_M))
    return np.where(near & (np.abs(want - z) > LEAST_M), want, z)


def keep_ends(old: list[np.ndarray], new: list[np.ndarray], faces: list[np.ndarray], street: tuple[np.ndarray, np.ndarray]) -> list[np.ndarray]:
    """The tiles' new corners, but where they would sink a street under both its own height and today's ground, as at the end of
    a bridge over a lower street, the lowered corners round that place go back to today's. All tiles at once, so that shared corners agree."""
    from street_surfaces import Ground
    pts, level = street
    top = lambda tiles: np.nanmax([Ground(v, f).height(pts) for v, f in zip(tiles, faces)], axis=0)  # noqa: E731
    was = top(old)
    for reach in KEEP_M:
        now = top(new)
        sunk = pts[(now < level - SUNK_M) & (now < was - LEAST_M)]
        if not len(sunk):
            break
        near = cKDTree(sunk)
        new = [np.column_stack([o[:, :2], np.where((near.query(o[:, :2])[0] < reach) & (n[:, 2] < o[:, 2]), o[:, 2], n[:, 2])])
               for o, n in zip(old, new)]
    return new


def far_floor(xy: np.ndarray) -> np.ndarray:
    """The lowest the ground may lie before the far ground (pipeline/far_world_ground.py), which runs on under it, comes through."""
    import far_world_ground as fg  # here, as only the boxes ask
    return np.nan_to_num(fg.Ground().surface(xy) + FAR_UNDER_M, nan=-np.inf)


def boxes() -> list[tuple[np.ndarray, np.ndarray]]:
    """The streets of each box of LEVELLED: the points of their axes and the heights there."""
    import street_surfaces as ss  # here, as it reads every street of the line
    line = rg.Line()
    axes_, out = [ss.oa.way_xy(line, e["geometry"]) for e in ss.near_elements() if ss.is_street(e["tags"])], []
    for x0, y0, x1, y1, stretch, name in LEVELLED:
        ground, rows = lidar(stretch, (name,)), []
        for axis in axes_:
            if ((axis >= [x0 - 60, y0 - 60]) & (axis <= [x1 + 60, y1 + 60])).all(1).any():
                pts, z = levels(axis, ground, decks=True)
                inside = ((pts >= [x0, y0]) & (pts <= [x1, y1])).all(1)
                rows.append(np.column_stack([pts[inside], z[inside]]))
        street = np.concatenate(rows)
        assert len(street), f"no street in the box at {x0:.0f},{y0:.0f}"
        out.append((street[:, :2], street[:, 2]))
    return out


def check() -> None:
    x, y = (a.ravel() for a in np.meshgrid(np.arange(-40, 41, 10.0), np.arange(-40, 41, 10.0)))
    bank = np.clip(8 - np.abs(x) * 0.3, 0, 8)  # a bank along y with its top at x 0
    verts = np.column_stack([x, y, bank])
    street = [(np.column_stack([np.arange(-40, 41, 1.0), np.zeros(81)]), np.zeros(81))]  # at z 0 along x, under it
    rail = (cKDTree(np.column_stack([np.zeros(9), np.arange(-40, 41, 10.0)])), np.full(9, 10.0), np.zeros(9, bool))
    z = let_down(verts, street, [rail])
    near = np.abs(y) < FULL_M
    assert np.allclose(z[near], 0), "by the street the ground is the street's height"
    assert (z <= verts[:, 2]).all(), "it only goes down"
    far = np.abs(y) >= FULL_M + rg.CELL_M
    assert (z[far] == verts[far, 2]).all(), "nothing moves away from it"
    assert np.allclose(let_down(np.column_stack([x, y, z]), street, [rail]), z), "a second run moves nothing"
    on_ballast = (rail[0], rail[1], np.ones(9, bool))
    z = let_down(verts, street, [on_ballast])
    assert (z[np.abs(x) < HOLD_M] == verts[np.abs(x) < HOLD_M, 2]).all(), "ballast at grade keeps its hold"
    high = [(street[0][0], np.full(81, 8.0))]
    assert (let_down(verts, high, [rail]) == verts[:, 2]).all(), "a street near the rail's height does not pass under"
    rough = np.column_stack([x, y, np.where(np.abs(x) < 15, 2.5, -1.5)])  # steps up and down across a street at z 0
    z = levelled(rough, street[0], [], np.zeros((0, 3)))
    assert np.allclose(z[near], 0) and (z[far] == rough[far, 2]).all(), "a street in a box is level from both sides, and only by the street"
    assert np.allclose(levelled(np.column_stack([x, y, z]), street[0], [], np.zeros((0, 3))), z), "a second run moves nothing"
    two = np.concatenate([street[0][0], street[0][0] + [0, 8.0]]), np.repeat([0.0, 5.0], 81)  # and a second one at z 5, 8 m beside it
    assert np.allclose(levelled(rough, two, [], np.zeros((0, 3)))[(y == 0)], 0), "a higher street beside it does not raise its road"
    end = np.concatenate([street[0][0], [[0.0, 10.0]]]), np.append(np.zeros(81), 5.0)  # a street that ends at a bridge, 10 m from it
    assert levelled(rough, end, [], np.zeros((0, 3)))[(x == 0) & (y == 10)][0] == 5, "a higher street keeps its own pavement"
    road = np.array([[-40.0, 0.0, -1.0]])
    z = levelled(rough, street[0], [], road)
    assert z[(x == -40) & (y == 0)][0] <= -1.0, "no ground is raised into a road that lies there"
    dip = lambda p: np.where(np.abs(p[:, 0]) < 8, 4.0, -2.0)  # noqa: E731  a deck 16 m wide over a street at -2
    assert np.allclose(levels(np.array([[-40.0, 0], [40, 0]]), dip, decks=True)[1], -2), "the deck is not the street"


def main() -> None:
    unknown = [a for a in sys.argv[1:] if a not in ("--dry", "--check")]
    if unknown:
        raise SystemExit(f"unknown argument {unknown[0]}\n{__doc__}")
    check()
    if "--check" in sys.argv:
        print("under_track_streets checks pass")
        return
    ground, rails = lidar(), tracks()
    streets = [levels(a, ground) for carriageways in axes().values() for a in carriageways]
    dips, over = boxes(), np.concatenate([rg.road_points(), rg.freight_points()])
    names = [t["name"] for t in json.loads((rg.OUT / "tiles.json").read_text())["tiles"] if t["name"].startswith("near")]
    tiles = {tile: dict(np.load(rg.OUT / f"{tile}.npz")) for tile in names}
    before = {tile: t["verts"].astype(float) for tile, t in tiles.items()}
    after = {tile: np.column_stack([v[:, :2], let_down(v, streets, rails)]) for tile, v in before.items()}
    for street in dips:
        by = [tile for tile, v in before.items() if (cKDTree(v[:, :2]).query(street[0])[0] < rg.CELL_M).any()]
        moved_to = []
        for tile in by:
            v = after[tile]
            low = levelled(v, street, rails, over)
            low = np.where(low < v[:, 2], np.minimum(v[:, 2], np.maximum(low, far_floor(v[:, :2]))), low)
            moved_to.append(np.column_stack([v[:, :2], low]))
        kept = keep_ends([after[tile] for tile in by], moved_to, [tiles[tile]["faces"] for tile in by], street)
        after.update(zip(by, kept))
    for tile, t in tiles.items():  # every tile with a corner by the streets, so that the corners two tiles share move together
        path, verts, new = rg.OUT / f"{tile}.npz", before[tile], after[tile][:, 2]
        moved = np.abs(new - verts[:, 2]) > 1e-3
        if not moved.any():
            continue
        rg.bc.log(f"  {tile}: {moved.sum()} corners moved to the streets, down {float((verts[:, 2] - new).max()):.2f} m, up {float((new - verts[:, 2]).max()):.2f} m at most")
        if "--dry" in sys.argv:
            continue
        np.savez_compressed(path, **{**t, "verts": np.column_stack([t["verts"][:, :2], new]).astype(np.float32)})
        info = json.loads((rg.OUT / f"{tile}.json").read_text())
        stamp(path, Path(rg.__file__), info["s0"] - rg.NEAR_M, info["s1"] + rg.NEAR_M)

if __name__ == "__main__":
    main()
