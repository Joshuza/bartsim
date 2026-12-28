"""Closes the ground round every tunnel mouth of the Red Line.

The near ground is a grid of 10 m cells. A cell that straddles a mouth would hang across the opening, so
red_line_ground.at_portal leaves it out, and nothing filled the space: beside 45 of the line's 58 mouths one
looked in under the hill. Here each left-out cell is cut along the plane of the mouth instead:
  floor   outside the mouth, at the ballast's foot by the track and rising to the ground beside it
  hill    inside, over the tunnel's roof, meeting the ground round it
  face    a concrete wall from the floor to the hill in the plane of the mouth, with the openings left out.
          It stands just behind the headwall of the tunnel kit, which covers its edges
Floor and hill are each a smooth sheet pinned to the cells round them, so away from the track the two meet
and the wall runs out, as a portal's wing walls do.

  tools/lidar/.venv/bin/python pipeline/mouth_ground.py            all mouths
  tools/lidar/.venv/bin/python pipeline/mouth_ground.py --check    the self-check
Where the Millbrae leg has its second track, the ground beside the rails is also widened for it: those
cells are drawn anew in the same file, and the tile's own ground stays as it is.
Run it after red_line_ground.py and before blender/build_red_ground.py. `node sim/scripts/mouth-gaps.mjs` checks the models.

Reads  data/red_line/ground/tiles.json and near_s*.npz, data/red_line/corridor (the third tracks, and SECOND),
       assets/sf/centerline_red_toward_millbrae.json (the other track, as its trains run)
Writes data/red_line/ground/<near tile>_mouth.npz for each tile with a mouth: ground_v, ground_t (the photo's
       ground), face_v, face_t, face_uv (metres along and up the wall), and gone (the tile's own faces not to draw).
       mouths.json: the names of those tiles
Run pipeline/wall_ground.py after it: that raises the ground and the streets behind the retaining walls.
"""
from __future__ import annotations

import argparse
import copy
import json

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon

import build_centerline as bc
import red_line_ground as rg
from san_bruno_street import STATION_S
from shoreline import triangles

FINE_M = 2.0           # the sheets' own cells; five to a ground cell
SWEEPS, SETTLED_M = 20000, 1e-5  # a sheet is settled when a whole sweep moves no node by more than this
REACH_M = 45.0         # left-out cells this near a mouth are its own
BEHIND_M = 0.35        # the wall stands this far behind the headwall, which leans with the track's grade (4 percent of its 6 m)
PLAIN_S, PLAIN_IN_M = (0.0, 20068.0), 0.3  # these tunnels have no headwall (blender/build_tunnels.py): there the wall stands in front and laps the opening's edge
OPEN_RIGHT, OPEN_LEFT, OPEN_TOP = -2.25, 2.75, 4.45  # the box's inside, from its track (blender/tunnel_common.py BOX_RIGHT, BOX_LEFT, BOX_TOP)
BOX_MOST_M = 200.0     # a longer tunnel north of s 0 is two round bores (SHORT_TUNNEL_M)
SILL_M = -0.8          # where the ground falls away under the headwall, concrete goes on down from here (its foot is at -1.23)
WALK = (1.67, 2.75, 0.73)  # a box's walkway, left of our track: from, to, height (WALK_EDGE, WALK_TOP); its end is capped here
SQUARE_S = (21437.53, 23417.28)  # a long tunnel that begins with a piece of box for our track and the one between (blender/build_red_tunnels.py SQUARE_MOUTHS), and the MacArthur box's mouth (LEVEL_BOXES)
# By MacArthur the plan's third tracks need help: the box's mouth has the
# third track's opening 3.1 to 8.1 m left, measured in the finished box, and no third track goes into the
# false box north of it, as they all pass over. (our s: (left, step)) and our s.
THIRD_TRACK_AT = {23417.28: (-5.35, 0.0)}
TWO_TRACKS_S = (25638.97, 25701.95)
SHARED_WALL_M = 0.3    # between that box and the other track's own (blender/tunnel_layout.py)
TWIN_FROM_M = 4.53     # a track nearer than this shares our opening (blender/tunnel_clearance.py)
BORE_MORE_M = 0.15     # a round bore's inside reaches this much past the box's
TRACK_NEAR_M = 13.0    # a third track this near ours has an opening too (blender/build_red_tunnels.py YARD_REACH_M)
TRACK_END_M = 35.0     # OSM ends such tracks up to this far short of the mouth (YARD_END_M)
# The Colma yard box's two narrow mouths beside the wide hall, metres left of ours toward Richmond (blender/tunnel_layout.py
# yard_mouths with build_red_tunnels.YARD_HALLS): the face walled them over
# Millbrae station's north mouth: its second track runs on into our box 4.4 m to our right, and the kit's box is widened
# over it to l -6.65 there (blender/build_red_tunnels.py station_switch)
YARD_MOUTHS = {-4668.36: ((13.95, 18.14), (18.64, 23.32)), -4562.68: ((13.25, 20.73), (21.23, 26.00)), -18334.2: ((-6.65, -2.25), (-18.7, -14.0))}  # and the recess behind its far opening (build_peninsula_landmarks.RECESS_M)
# the hill stands ROOF_M over the rail over these mouths' extra openings as over our track: Millbrae's second track runs
# on into the widened box behind its hole (the hill sagged to 1 m over its rail at the face)
HOLE_ROOFS = (-18334.2,)
HOLE_ROOF_PAST_M = 2.0  # and this far past the opening's sides, to the hill's first node beyond the box's outer wall
ROOF_M = 6.1           # the hill over the track clears the tunnel kit's roof (red_line_ground.FAR_OVER_TUNNEL)
RIDES_M = 3.0          # a corridor track this far over our rail rides over the tunnel (MacArthur's 01, 10, 12: 4.65 m and more; one beside a mouth stays within 2 m)
# Boxes that come out ahead of our mouth (Colma: the other main's and the pocket track's, blender/tunnel_layout.py).
# Their outline in the mouth's own frame, (metres in, metres left), from our face round the boxes' outer walls and across
# their faces back to our face, each run marked a wall or a face; heights over our rail at the mouth, which falls GRADE
# per metre outward. The hill lies ROOF_OVER_M over the roofs, rises SLOPE across from the walls and reaches the top of
# each face and of the other box's parapet toward the pocket, BERM_M deep: the boxes' own walls, headwalls and parapet stand
# below those, and nothing of ours does.
BOX_MOUTHS = {-3778.54: {
    "outline": [(0.35, 2.40, "wall"), (-10.0, 2.52, "wall"), (-20.0, 2.75, "wall"), (-28.0, 3.13, "wall"),  # the pocket's right
                (-29.6, 3.13, "face"), (-29.6, 7.19, "parapet"), (-35.0, 7.57, "parapet"), (-40.0, 7.86, "parapet"),  # its face, the
                (-45.0, 8.51, "parapet"), (-50.0, 8.91, "parapet"), (-53.9, 8.91, "face"), (-53.9, 17.98, "wall"),  # other's parapet, face
                (-53.0, 17.98, "wall"), (-50.0, 15.84, "wall"), (-45.0, 15.38, "wall"), (-40.0, 14.66, "wall"),  # its left
                (-35.0, 14.34, "wall"), (-28.0, 14.06, "wall"), (-20.0, 13.47, "wall"), (-10.0, 13.10, "wall"),
                (0.35, 12.95, None)],
    "roof": 5.0, "face": 7.8, "grade": 0.0195}}
ROOF_OVER_M = 0.05     # the hill this far over a box's roof, so the two never lie in one plane
SLOPE = 0.6            # how fast the hill over a box may rise from its side walls, metres per metre
HEADWALL_M = 1.0       # a box's headwall reaches this far back along its side walls, up to the face's top
BERM_M = 3.0           # the hill stays at a face's or a parapet's top this far behind it, then falls at SLOPE to the roof
FOOT_M = 2.8           # the second track's ballast ends this far from its middle
# A drawn cell inside a mouth whose ground lies over a corridor track's ties becomes the hill's too, and the hill keeps under
# that track's ballast there (north of MacArthur the 10 m cells held on our bed covered tracks 01 and 12 by up to 0.4 m
# and track 11 beside the box by up to 1.35 m; the 2 m sheet can fall from our roof to them). Ground within COVERS_M of a
# rail's top lies over its ties (data/legacy/rail1245/cover.py); more than COVER_MOST_M over it, the track is in a tunnel or
# goes into an opening under the hill and keeps it.
COVERS_M, COVER_MOST_M, TIES_M = 0.25, 3.0, 1.2
MOVED_M = 0.01         # a ground corner the second track moves by less stays as it is
STEP_LEAST_M = 1.5     # the other track's mouth this near the plane of ours shares it
TOWARD = bc.ROOT / "assets" / "sf" / "centerline_red_toward_millbrae.json"  # the other track as its trains run (pipeline/build_reverse_lines.py): s, east, north, up, our s
SECOND = bc.DATA / "red_line" / "corridor" / "track_leg2.json"  # the Millbrae leg's second track (pipeline/millbrae_second_track.py): s, east, north, up, our s
BESIDE = {(-1, 0): ((0, 0), (0, 1)), (1, 0): ((1, 0), (1, 1)), (0, -1): ((0, 0), (1, 0)), (0, 1): ((0, 1), (1, 1))}  # the cell on each side, and the corners of the edge shared with it


def second_track(line: rg.Line) -> rg.Line:
    """The line with the Millbrae leg's second track beside it, as the main line has its other one."""
    p = np.array(json.loads(SECOND.read_text())["points"])
    p = p[np.argsort(p[:, 4])]
    k = np.flatnonzero((line.s >= p[0, 4]) & (line.s <= p[-1, 4]))
    rel = np.column_stack([np.interp(line.s[k], p[:, 4], p[:, c]) for c in (1, 2)]) - line.xy[k]
    both = copy.copy(line)
    both.off, both.other_u = line.off.copy(), line.other_u.copy()
    both.off[k] = line.t[k, 0] * rel[:, 1] - line.t[k, 1] * rel[:, 0]
    both.other_u[k] = np.interp(line.s[k], p[:, 4], p[:, 3])
    return both


def under_ballast(line: rg.Line) -> dict[tuple[int, int], float]:
    """The least height of each ground corner whose cells reach under the second track's ballast, where it lies in the open.
    rg.shape banks the ground down from half a cell past the bed, and a cell with one corner there left the ballast's foot in the air."""
    track, least = json.loads(SECOND.read_text()), {}
    p = np.array(track["points"])
    way = np.gradient(p[:, 1:3], axis=0)
    out = np.column_stack([-way[:, 1], way[:, 0]]) / np.linalg.norm(way, axis=1)[:, None] * FOOT_M
    up = np.minimum(p[:, 3], np.interp(p[:, 4], line.s, line.u)) - rg.UNDER_BALLAST
    open_ = np.any([(p[:, 0] >= g["s0"]) & (p[:, 0] <= g["s1"]) for g in track["segments"] if g["kind"] == "at_grade"], axis=0)
    cells = np.unique(np.floor(np.vstack([p[open_, 1:3] + side[open_] for side in (out, -out)]) / rg.CELL_M).astype(int), axis=0)
    for c in np.unique(np.concatenate([cells + d for d in ((0, 0), (1, 0), (0, 1), (1, 1))]), axis=0).tolist():
        least[tuple(c)] = float(up[np.hypot(*(p[:, 1:3] - np.array(c) * rg.CELL_M).T).argmin()])  # beside it, so the ground falls as the track does
    return least


def widened(line: rg.Line, both: rg.Line, tiles: dict[str, dict]) -> dict[str, dict]:
    """The tiles with the ground shaped for the second track too. A corner moves by as much as that track changes what
    red_line_ground.shape makes of the lidar there, so what was let down under the roads stays down."""
    out, by, least = {}, {}, under_ballast(line) if both is not line else {}  # by: each corner's move, so two tiles move the corners they share alike
    for name, t in tiles.items():
        v, d = t["verts"].astype(float), 0.0
        if line.leg[0] <= np.median(line.measure(v[:, :2])[0]) < line.leg[1]:
            lidar = rg.sample(*rg.dem(line, tuple(t["box"]), rg.CELL_M / 2, name), v[:, :2])
            d = both.shape(v[:, :2], lidar) - line.shape(v[:, :2], lidar)
            corners = list(map(tuple, np.round(v[:, :2] / rg.CELL_M).astype(int).tolist()))
            d = np.maximum(d, np.array([least.get(c, -np.inf) for c in corners]) - v[:, 2])
            d = np.array([by.setdefault(c, e) for c, e in zip(corners, d.tolist())])
        out[name] = {**t, "verts": np.column_stack([v[:, :2], v[:, 2] + d])} if np.abs(d).max() > MOVED_M else t
    return out


def drawn_anew(tiles: dict[str, dict], wide: dict[str, dict], made: dict[str, list[dict]]) -> None:
    """Adds to what is made for the mouths the cells with a moved corner that no mouth has taken."""
    for name, t in wide.items():
        if t is tiles[name]:
            continue
        taken = {c for p in made.get(name, []) for c in p["again"]}
        cell = np.round(t["verts"][t["faces"]].min(1)[:, :2] / rg.CELL_M).astype(int)
        moved = np.abs(t["verts"][:, 2] - tiles[name]["verts"][:, 2]) > MOVED_M
        here = [k for k in np.flatnonzero(moved[t["faces"]].any(1)) if tuple(cell[k].tolist()) not in taken]
        used, quad = np.unique(t["faces"][here], return_inverse=True)
        quad = quad.reshape(-1, 4)
        none = {"face_v": np.zeros((0, 3)), "face_t": np.zeros((0, 3), int), "face_uv": np.zeros((0, 2))}
        made.setdefault(name, []).append({**none, "again": [tuple(cell[k].tolist()) for k in here], "ground_v": t["verts"][used], "ground_t": np.vstack([quad[:, [0, 1, 2]], quad[:, [0, 2, 3]]])})
        bc.log(f"  {name}: {len(here)} cells drawn anew for the second track, corners moved {(t['verts'] - tiles[name]['verts'])[moved, 2].min():.1f} to {(t['verts'] - tiles[name]['verts'])[moved, 2].max():.1f} m")


class Mouth:
    """One mouth: its place, which way the tunnel lies, and the tracks that go through."""

    def __init__(self, line: rg.Line, s: float, into: int) -> None:
        k = int(np.argmin(np.abs(line.s - s)))
        self.s, self.rail = float(s), float(np.interp(s, line.s, line.u))
        self.at = np.array([np.interp(s, line.s, line.xy[:, c]) for c in (0, 1)])
        self.ahead = line.t[k] * into
        self.left = np.array([-self.ahead[1], self.ahead[0]])
        self.into, self.box, self.plain = into, False, PLAIN_S[0] < s < PLAIN_S[1]
        self.behind = -0.05 if self.plain else BEHIND_M
        self.step: np.ndarray | None = None  # the wall between our mouth and the other track's where that lies elsewhere: its two ends
        self.tracks = [(0.0, 0.0)]  # (metres left of ours as one goes in, how much farther in its own mouth is)
        self.holes: list[tuple[float, float]] = []  # more openings in the face, with no track of its own here: from, to, metres left as one goes in
        self.boxes: dict | None = None  # BOX_MOUTHS' entry where boxes come out ahead of this mouth

    def local(self, xy: np.ndarray) -> np.ndarray:
        rel = np.asarray(xy, float).reshape(-1, 2) - self.at
        return np.column_stack([rel @ self.ahead, rel @ self.left])

    def world(self, al: np.ndarray) -> np.ndarray:
        return self.at + np.asarray(al)[:, :1] * self.ahead + np.asarray(al)[:, 1:] * self.left

    def plane(self) -> np.ndarray:
        """The line of the face in the mouth's own frame, from right to left, stepped where the other track's mouth lies
        elsewhere, or round the boxes ahead of it (BOX_MOUTHS)."""
        if self.boxes is not None:
            return np.array([[self.behind, -200.0], *[(a, l) for a, l, _ in self.boxes["outline"]], [self.behind, 200.0]])
        if self.step is not None:  # the other track is on our left (s 21400 to 21438)
            ours, theirs = self.step
            return np.array([[0.0, -200.0], [0.0, ours[1]], [theirs[0], theirs[1]], [theirs[0], 200.0]]) + [self.behind, 0]
        rows = sorted(self.tracks, key=lambda t: t[0])
        out = [(rows[0][1], -200.0)]
        for (la, a), (lb, b) in zip(rows, rows[1:]):
            if abs(a - b) > 1e-6:
                out += [(a, (la + lb) / 2), (b, (la + lb) / 2)]
        out.append((rows[-1][1], 200.0))
        return np.array(out) + [self.behind, 0]


def mouths(line: rg.Line) -> list[Mouth]:
    """Every place where the line goes into or out of a tunnel, with the tracks beside ours."""
    other = np.array(json.loads(TOWARD.read_text())["points"])  # the other track where its trains run
    other = other[np.argsort(other[:, 4])]
    segs, out = line.data["segments"], []
    for a, b in zip(segs, segs[1:]):
        if (a["kind"] == "tunnel") == (b["kind"] == "tunnel") or STATION_S[0] < b["s0"] < STATION_S[1]:  # the street closes over San Bruno (san_bruno_ground.py)
            continue
        m = Mouth(line, b["s0"], 1 if b["kind"] == "tunnel" else -1)
        if b["s0"] > line.red_s0:
            own = other_mouth_s(line, b["s0"])
            far, side = m.local([[np.interp(own, other[:, 4], other[:, c]) for c in (1, 2)]])[0]
            m.tracks.append((float(side), float(far) if abs(far) > STEP_LEAST_M else 0.0))
            if own != b["s0"]:
                pair = [m.local([[np.interp(s, x, p[:, c]) for c in (0, 1)] for x, p in ((line.s, line.xy), (other[:, 4], other[:, 1:3]))]) for s in (b["s0"], own)]
                m.step = np.array([ours + rg.OWN_WALL * (theirs - ours) for ours, theirs in pair])
                m.step[1, 0] = m.tracks[-1][1]
                assert m.step[0, 1] > 0, f"s {m.s:.0f}: a mouth of its own on our right is not written yet"
        elif (off := line.off[int(np.argmin(np.abs(line.s - b["s0"])))]):  # the Millbrae leg's second track, its mouth in the plane of ours
            m.tracks.append((float(-off if m.into < 0 else off), 0.0))
        out.append(m)
    third_tracks(segs, out)
    for m in out:
        if any(abs(m.s - s) < 1 for s in TWO_TRACKS_S):
            m.tracks = m.tracks[:2]
        for s, opening in THIRD_TRACK_AT.items():
            if abs(m.s - s) < 1:
                m.tracks[2] = opening
        for s, holes in YARD_MOUTHS.items():
            if abs(m.s - s) < 1:
                m.holes = [tuple(sorted((a * m.into, b * m.into))) for a, b in holes]
        m.boxes = next((b for s, b in BOX_MOUTHS.items() if abs(m.s - s) < 1), None)
    return out


def box_kinds(m: Mouth) -> list:
    """For each run of m.plane(): "wall" or "face" where it goes round a box ahead of the mouth, else None."""
    if m.boxes is None:
        return [None] * (len(m.plane()) - 1)
    return [None, *[k for _, _, k in m.boxes["outline"][:-1]], None]


def box_faces(m: Mouth) -> shapely.Geometry:
    """The boxes' faces in the mouth's own frame, as lines."""
    runs = zip(m.boxes["outline"], m.boxes["outline"][1:])
    return shapely.union_all([LineString([p[:2], q[:2]]) for p, q in runs if p[2] in ("face", "parapet")])


def box_ground(m: Mouth) -> Polygon | None:
    """The ground over the boxes ahead of the mouth, in the world: between the outline and the plane of our face."""
    if m.boxes is None:
        return None
    return Polygon(m.world(np.array([(a, l) for a, l, _ in m.boxes["outline"]])))


def over_boxes(m: Mouth, xy: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """At points over the boxes, the least and most heights of the hill (NaN elsewhere): ROOF_OVER_M over the roofs, at
    least a face's top next to it, rising no faster than SLOPE from the side walls."""
    b, al = m.boxes, m.local(xy)
    least, most = np.full(len(xy), np.nan), np.full(len(xy), np.nan)
    if b is None:
        return least, most
    inside = shapely.contains_xy(box_ground(m), *np.asarray(xy, float).T)
    pts = shapely.points(al)
    runs = list(zip(b["outline"], b["outline"][1:]))
    walls = shapely.union_all([LineString([p[:2], q[:2]]) for p, q in runs if p[2] == "wall"])
    faces = box_faces(m)
    roof = m.rail + b["roof"] + b["grade"] * al[:, 0] + ROOF_OVER_M
    top = m.rail + b["face"] + b["grade"] * al[:, 0]
    least[inside] = np.maximum(roof, top - SLOPE * np.maximum(0.0, shapely.distance(pts, faces) - BERM_M))[inside]
    most[inside] = np.maximum(least, roof + SLOPE * shapely.distance(pts, walls))[inside]
    return least, most


def third_tracks(segs: list[dict], every: list[Mouth]) -> None:
    """Adds the track that shares the box beside ours, as the tunnel kit does (build_red_tunnels.yard_boxes): boxes
    only, the first track to our left that is not the other Red one; a box with one at one end has it at both."""
    folder, ends = bc.DATA / "red_line" / "corridor", []
    for row in json.loads((folder / "tracks.json").read_text())["tracks"]:
        pts = np.array(json.loads((folder / f"{row['name']}.json").read_text())["points"])
        ends += [(row["s_main0"], pts[0, 1:3]), (row["s_main1"], pts[-1, 1:3])]
    for g in segs:
        box = g["kind"] == "tunnel" and (g["s0"] < 0 or g["s1"] - g["s0"] < BOX_MOST_M)
        pair = [(m, into) for s, into in ((g["s0"], 1), (g["s1"], -1)) for m in every if m.into == into and abs(m.s - s) < 1]
        if g["kind"] != "tunnel":
            continue
        for m, _ in pair:
            m.box = box or any(abs(m.s - s) < 1 for s in SQUARE_S)
        pair = [(m, into) for m, into in pair if len(m.tracks) > 1 and m.box]
        if not pair:
            continue
        lefts = []
        for m, into in pair:
            other = m.tracks[1][0] * into
            here = sorted(float(m.local(xy)[0, 1]) * into for s, xy in ends if abs(s - m.s) < TRACK_END_M)
            lefts.append(next((v for v in here if TWIN_FROM_M <= v < TRACK_NEAR_M and abs(v - other) > 2.0), None) if other >= TWIN_FROM_M else None)
        found = [v for v in lefts if v is not None]
        for (m, into), v in zip(pair, lefts):
            if found:
                v = found[0] if v is None else v
                if m.step is not None:  # drawn in as the kit does, to leave room for the wall it shares with the other track's box
                    v = min(v, m.step[0, 1] / rg.OWN_WALL - 2 * OPEN_LEFT - SHARED_WALL_M)
                m.tracks.append((v * into, 0.0))


class Drawn:
    """The near tiles as one grid: which cells are drawn, by which tile, and their corners' heights."""

    def __init__(self, tiles: dict[str, dict]) -> None:
        self.cell, self.z = {}, {}
        for name, t in tiles.items():
            ij = np.round(t["verts"][:, :2] / rg.CELL_M).astype(int)
            self.z.update(zip(map(tuple, ij.tolist()), t["verts"][:, 2].astype(float).tolist()))
            self.cell.update(dict.fromkeys(map(tuple, ij[t["faces"]].min(1).tolist()), name))


def left_out(line: rg.Line, drawn: Drawn, m: Mouth, others: list[Mouth]) -> np.ndarray:
    """The cells at this mouth, and nearer to it than to the others, that red_line_ground did not draw, and those it
    drew across a third track's opening, which at_portal does not know, or that the wall runs through, though both
    lie on one side of the place where the plan's nearest point of track changes to a tunnel."""
    reach = REACH_M + max(abs(far) for _, far in m.tracks) + (0.0 if m.boxes is None else max(abs(a) for a, _, _ in m.boxes["outline"]))
    ij, centre = rg.grid_cells((*(m.at - reach), *(m.at + reach)), rg.CELL_M)
    gone = np.array([tuple(c) not in drawn.cell for c in ij.tolist()])
    corner = np.stack([m.local((ij + d) * rg.CELL_M) for d in ((0, 0), (1, 0), (1, 1), (0, 1))])
    astride = (corner[..., 0] > min(0, m.behind)).any(0) & (corner[..., 0] < max(0, m.behind)).any(0)
    across = astride & (line.measure(centre)[2] < rg.CELL_M / 2)
    for side, _ in m.tracks[2:]:
        across |= astride & (corner[..., 1].min(0) < side + OPEN_LEFT) & (corner[..., 1].max(0) > side - OPEN_LEFT)
    for a, b in m.holes:
        across |= astride & (corner[..., 1].min(0) < b) & (corner[..., 1].max(0) > a)
    if m.boxes is not None:  # the ground over the boxes ahead, and the cells their outline runs through
        across |= shapely.intersects(shapely.box(*(ij * rg.CELL_M).T, *((ij + 1) * rg.CELL_M).T), box_ground(m))
    apart = np.array([np.hypot(*(centre - o.at).T) for o in [m, *others]])
    return ij[(apart.argmin(0) == 0) & (across | gone & rg.at_portal(line, ij, centre))]


def over_tracks(drawn: Drawn, m: Mouth, others: list[Mouth], cells: np.ndarray, beds: tuple[rg.cKDTree, np.ndarray]) -> np.ndarray:
    """The drawn cells inside this mouth, and nearer to it than to the others, whose ground lies over a corridor track's ties
    (COVERS_M) but not so deep that the track is under the hill (COVER_MOST_M)."""
    tree, rail = beds
    reach = REACH_M + max(abs(far) for _, far in m.tracks)
    ij, centre = rg.grid_cells((*(m.at - reach), *(m.at + reach)), rg.CELL_M)
    own = set(map(tuple, cells.tolist()))
    apart = np.array([np.hypot(*(centre - o.at).T) for o in [m, *others]])
    keep = (apart.argmin(0) == 0) & (m.local(centre)[:, 0] > max(0.0, m.behind) + rg.CELL_M / 2)
    out = []
    for c in ij[keep].tolist():
        c = tuple(c)
        if c in own or c not in drawn.cell or any((c[0] + a, c[1] + b) not in drawn.z for a in (0, 1) for b in (0, 1)):
            continue
        lo = np.array(c, float) * rg.CELL_M
        near = tree.query_ball_point(lo + rg.CELL_M / 2, rg.CELL_M / 2 * np.sqrt(2) + TIES_M)
        if not near:
            continue
        xy = np.asarray(tree.data)[near]
        u, v = (np.clip((xy - lo) / rg.CELL_M, 0, 1)).T
        z = (drawn.z[c] * (1 - u) * (1 - v) + drawn.z[c[0] + 1, c[1]] * u * (1 - v) + drawn.z[c[0], c[1] + 1] * (1 - u) * v
             + drawn.z[c[0] + 1, c[1] + 1] * u * v)
        inner = (np.abs(xy - (lo + rg.CELL_M / 2)) <= rg.CELL_M / 2 + TIES_M).all(1)
        over = z - rail[near]
        if (inner & (over > -COVERS_M) & (over < COVER_MOST_M)).any():
            out.append(c)
    return np.array(out, int).reshape(-1, 2)


def pinned(cells: np.ndarray, drawn: Drawn, under: set) -> tuple[dict, dict[str, dict]]:
    """Over the cells' fine grid: every node, and for each sheet the heights of those on an edge shared with a drawn
    cell. under holds the ground corners over the tunnel: an edge between two of them is the hill's, between two
    in the open the floor's, and one that goes from one to the other is both sheets'."""
    n = round(rg.CELL_M / FINE_M)
    own, nodes, fixed = set(map(tuple, cells.tolist())), {}, {"floor": {}, "hill": {}}
    for i, j in own:
        for a in range(n + 1):
            for b in range(n + 1):
                nodes[i * n + a, j * n + b] = None
        for (di, dj), (p, q) in BESIDE.items():
            if (i + di, j + dj) not in drawn.cell or (i + di, j + dj) in own:
                continue
            (pi, pj), (qi, qj) = (i + p[0], j + p[1]), (i + q[0], j + q[1])
            ends = {(pi, pj) in under, (qi, qj) in under}
            for side, k in ((side, k) for side, end in (("floor", False), ("hill", True)) if end in ends for k in range(n + 1)):
                fixed[side][pi * n + (qi - pi) * k, pj * n + (qj - pj) * k] = drawn.z[pi, pj] * (1 - k / n) + drawn.z[qi, qj] * k / n
    return nodes, fixed


def sheet(nodes: dict, fixed: dict, here: dict, most: dict, least: dict) -> dict:
    """The smooth sheet over the nodes of one side (here), through the fixed heights, no higher than most and no
    lower than least. Nodes on the other side take the heights next to them, so the sheet reaches the face."""
    # A fixed height on the far side of the face counts only where its edge crosses the face, next to one on this side.
    fixed = {k: v for k, v in fixed.items() if here[k] or any(here.get(b) and b in fixed for b in ((k[0] + 1, k[1]), (k[0] - 1, k[1]), (k[0], k[1] + 1), (k[0], k[1] - 1)))} or fixed
    z = {k: fixed.get(k) for k in nodes}
    start = float(np.mean(list(fixed.values())))
    free = [k for k in nodes if here[k] and k not in fixed]
    beside = {k: [b for b in ((k[0] + 1, k[1]), (k[0] - 1, k[1]), (k[0], k[1] + 1), (k[0], k[1] - 1)) if b in nodes and (here[b] or b in fixed)] for k in free}
    z.update(dict.fromkeys(free, start))
    for _ in range(SWEEPS):
        moved = 0.0
        for k in free:
            if beside[k]:
                new = min(max(sum(z[b] for b in beside[k]) / len(beside[k]), least.get(k, -np.inf)), most.get(k, np.inf))
                moved, z[k] = max(moved, abs(new - z[k])), new
        if moved < SETTLED_M:
            break
    else:
        raise SystemExit(f"a sheet still moved {moved:.4f} m after {SWEEPS} sweeps")
    for _ in range(3):
        late = {}
        for k in nodes:
            near = [z[b] for b in ((k[0] + a, k[1] + c) for a in (-1, 0, 1) for c in (-1, 0, 1)) if z.get(b) is not None]
            if z[k] is None and near:
                late[k] = min(max(float(np.mean(near)), least.get(k, -np.inf)), most.get(k, np.inf))
        z.update(late)
    return {k: start if v is None else v for k, v in z.items()}


def lifted(z: dict, xy: np.ndarray) -> np.ndarray:
    """The sheet's height at points: straight between its nodes."""
    f = np.round(np.asarray(xy, float) / FINE_M, 6)
    k = np.floor(f).astype(int)
    out = []
    for (u, v), (i, j) in zip(f - k, k.tolist()):
        parts = [((1 - u) * (1 - v), (i, j)), (u * (1 - v), (i + 1, j)), ((1 - u) * v, (i, j + 1)), (u * v, (i + 1, j + 1))]
        out.append(sum(w * z[c] for w, c in parts if w > 1e-5) / sum(w for w, _ in parts if w > 1e-5))
    return np.array(out)


def cut_sheets(m: Mouth, cells: np.ndarray, z: dict[str, dict]) -> tuple[np.ndarray, np.ndarray]:
    """Floor and hill as (vertices, triangles): each fine cell whole, or cut along the face."""
    plane = m.plane()
    inside = Polygon(m.world(np.vstack([plane, [[400, 200], [400, -200]]])))
    shapely.prepare(inside)
    n, corners = round(rg.CELL_M / FINE_M), []
    for i, j in cells.tolist():
        for a in range(n):
            for b in range(n):
                x, y = (i * n + a) * FINE_M, (j * n + b) * FINE_M
                square = shapely.box(x, y, x + FINE_M, y + FINE_M)
                for side, shape in (("hill", square.intersection(inside)), ("floor", square.difference(inside))):
                    if shape.area < 1e-6:
                        continue
                    xy = triangles(shape).reshape(-1, 2)
                    corners.append(np.column_stack([xy, lifted(z[side], xy)]))
    verts, tris = np.unique(np.round(np.concatenate(corners), 4), axis=0, return_inverse=True)
    return verts, tris.reshape(-1, 3)


def openings(m: Mouth) -> list[tuple[float, float, float]]:
    """(plane's distance in, from, to), metres left, of every track's opening in the face. The other track's round
    bore is ours mirrored, and so is the far side of a plain tunnel's one wide box; its own box is ours moved over
    (blender/tunnel_layout.py twin_opening)."""
    out = []
    for k, (side, far) in enumerate(m.tracks):
        right, left = (OPEN_RIGHT, OPEN_LEFT) if m.box or m.plain else (OPEN_RIGHT - BORE_MORE_M, OPEN_LEFT + BORE_MORE_M)
        if m.into * (-1 if k == 1 and (m.plain or not m.box or m.step is not None) else 1) < 0:
            right, left = -left, -right
        lap = PLAIN_IN_M if m.plain else 0.0
        out.append((far + m.behind, side + right + lap, side + left - lap))
    return out + [(m.behind, a, b) for a, b in m.holes]


def edges(m: Mouth, cells: np.ndarray, drawn: Drawn, z: dict[str, dict]) -> list[tuple]:
    """Upright panels where a sheet's edge lies off the drawn ground beside it: a cell at hill level beside the
    floor, where the mouth comes out through its side. (two points, metres along, low, high) each."""
    own, out, plane = set(map(tuple, cells.tolist())), [], LineString(m.world(m.plane()))
    inside = Polygon(m.world(np.vstack([m.plane(), [[400, 200], [400, -200]]])))
    for i, j in own:
        for (di, dj), (p, q) in BESIDE.items():
            if (i + di, j + dj) not in drawn.cell or (i + di, j + dj) in own:
                continue
            a, b = np.array([i + p[0], j + p[1]], float), np.array([i + q[0], j + q[1]], float)
            ends = [drawn.z[tuple(c.astype(int).tolist())] for c in (a, b)]
            cross = shapely.get_coordinates(plane.intersection(LineString([a * rg.CELL_M, b * rg.CELL_M])))
            at = np.unique(np.round(np.r_[np.arange(0, rg.CELL_M + 0.1, FINE_M), np.abs(cross - a * rg.CELL_M).sum(1)], 4)) / rg.CELL_M
            for u in zip(at, at[1:]):
                xy = np.array([(a + (b - a) * v) * rg.CELL_M for v in u])
                side = "hill" if shapely.contains_xy(inside, *xy.mean(0)) else "floor"
                ours, theirs = lifted(z[side], xy), np.array([ends[0] * (1 - v) + ends[1] * v for v in u])
                if np.abs(ours - theirs).max() > 0.01:
                    out.append((xy, np.array(u) * rg.CELL_M, np.minimum(ours, theirs), np.maximum(ours, theirs)))
    return out


def face(line: rg.Line, m: Mouth, cells: np.ndarray, drawn: Drawn, z: dict[str, dict]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The wall between the two sheets along the plane of the mouth: (vertices, triangles, metres along and up)."""
    region = shapely.union_all([shapely.box(*(c * rg.CELL_M), *((c + 1) * rg.CELL_M)) for c in cells])
    shapely.prepare(region)
    top = OPEN_TOP - (PLAIN_IN_M if m.plain else 0.0)
    panels, run = [], 0.0
    plane = m.plane()
    holes = openings(m)
    for p, q, kind in zip(plane, plane[1:], box_kinds(m)):
        ahead = np.linalg.norm(q - p)
        cuts = [0.0, ahead]
        across = abs(p[0] - q[0]) < 1e-6  # not the short return between two planes
        if across:
            cuts += [l - p[1] for into, a, b in holes if abs(into - p[0]) < 1e-6 for l in (a, b) if p[1] < l < q[1]]
        ends = m.world(np.array([p, q]))
        for axis in (0, 1):  # where it crosses the fine grid's lines, so it meets the sheets' corners
            lo, hi = sorted(ends[:, axis])
            lines = np.arange(np.ceil(lo / FINE_M), np.floor(hi / FINE_M) + 1) * FINE_M
            if hi - lo > 1e-6:
                cuts += ((lines - ends[0, axis]) / (ends[1, axis] - ends[0, axis]) * ahead).tolist()
        cuts = np.unique(np.round(cuts, 5))
        at = p + (q - p) * (cuts / ahead)[:, None]
        xy = m.world(at)
        for k in range(len(cuts) - 1):
            if cuts[k + 1] - cuts[k] < 1e-4 or not shapely.contains_xy(region, *xy[k:k + 2].mean(0)):
                continue
            mid = (at[k, 1] + at[k + 1, 1]) / 2
            low, high = lifted(z["floor"], xy[k:k + 2]), lifted(z["hill"], xy[k:k + 2])
            if kind is not None:  # a box's own wall or headwall stands below its roof or its face's top
                b = m.boxes
                by_face = shapely.distance(shapely.points(at[k:k + 2]), box_faces(m)) <= HEADWALL_M
                low = np.maximum(low, m.rail + np.where((kind in ("face", "parapet")) | by_face, b["face"], b["roof"]) + b["grade"] * at[k:k + 2, 0])
            open_ = across and any(abs(into - p[0]) < 1e-6 and a < mid < b for into, a, b in holes)
            other = np.argmin([abs(mid - side) for side, _ in m.tracks]) == 1
            rail = float(line.beside(xy[k:k + 2].mean(0)[None])[1][0]) if other else m.rail
            for low, high in ((low, np.full(2, rail + SILL_M)), (np.maximum(low, rail + top), high)) if open_ else ((low, high),):
                if (high - low).max() > 1e-3:
                    panels.append((xy[k:k + 2], run + cuts[k:k + 2], low, np.maximum(high, low)))
        run += ahead
    panels += edges(m, cells, drawn, z)
    if m.box:
        near = np.array([[0.02, l * m.into] for l in WALK[:2]])  # just outside the box, on the left as our trains toward Richmond see it
        panels.append((m.world(near), near[:, 1], np.full(2, m.rail + SILL_M), np.full(2, m.rail + WALK[2])))
    if not panels:
        return np.zeros((0, 3)), np.zeros((0, 3), int), np.zeros((0, 2))
    verts = [[[*xy[0], low[0]], [*xy[1], low[1]], [*xy[1], high[1]], [*xy[0], high[0]]] for xy, _, low, high in panels]
    uv = [[[u[0], low[0] - m.rail], [u[1], low[1] - m.rail], [u[1], high[1] - m.rail], [u[0], high[0] - m.rail]] for _, u, low, high in panels]
    tris = np.array([[0, 1, 2], [0, 2, 3]]) + 4 * np.arange(len(panels))[:, None, None]
    return np.array(verts).reshape(-1, 3), tris.reshape(-1, 3), np.array(uv).reshape(-1, 2)


def corridor_beds() -> tuple[rg.cKDTree, np.ndarray]:
    """Every corridor track's middle (data/red_line/corridor): a tree of its points' places, and their rail heights."""
    folder = bc.DATA / "red_line" / "corridor"
    rows = json.loads((folder / "tracks.json").read_text())["tracks"]
    pts = np.concatenate([np.array(json.loads((folder / f"{r['name']}.json").read_text())["points"])[:, 1:4] for r in rows])
    return rg.cKDTree(pts[:, :2]), pts[:, 2]


def close(line: rg.Line, drawn: Drawn, m: Mouth, others: list[Mouth], beds: tuple[rg.cKDTree, np.ndarray] | None = None) -> dict | None:
    """The floor, hill and face of one mouth, or None where no cell was left out. beds (corridor_beds): the floor and the
    hill stay under the ballast of every track there, not only ours (the yard tracks at the Colma box were
    buried, and the hill over the mouth north of MacArthur stood up to 0.4 m over corridor track 12's rail)."""
    cells = left_out(line, drawn, m, others)
    if not len(cells):
        return None
    extra = over_tracks(drawn, m, others, cells, beds) if beds is not None else np.zeros((0, 2), int)
    if len(extra):  # only the tile that has this mouth's cells: gone names that tile's faces
        near = [drawn.cell[c] for i, j in cells.tolist() for c in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)) if c in drawn.cell]
        extra = extra[[drawn.cell[tuple(c)] == max(set(near), key=near.count) for c in extra.tolist()]] if near else extra[:0]
        cells = np.concatenate([cells, extra])
    n = round(rg.CELL_M / FINE_M)
    capped = {(i * n + a, j * n + b) for i, j in extra.tolist() for a in range(n + 1) for b in range(n + 1)}
    corners = np.unique(np.concatenate([cells + d for d in ((0, 0), (1, 0), (1, 1), (0, 1))]), axis=0)
    under = {tuple(c) for c, kind in zip(corners.tolist(), line.beside(corners * rg.CELL_M)[0]) if kind == "tunnel"}
    nodes, fixed = pinned(cells, drawn, under)
    if not fixed["hill"] and not fixed["floor"]:  # no drawn ground beside it to meet
        return None
    keys = list(nodes)
    xy = np.array(keys) * FINE_M
    inside = shapely.contains_xy(Polygon(m.world(np.vstack([m.plane(), [[400, 200], [400, -200]]]))), xy)
    s, _, outside, _, ours = line.measure(xy)
    bed, low = outside <= 0, line.beside(xy)[1]
    if m.holes and any(abs(m.s - s) < 1 for s in HOLE_ROOFS):
        al = m.local(xy)
        bed |= inside & (al[:, 0] > m.behind) & np.logical_or.reduce([(al[:, 1] > a - HOLE_ROOF_PAST_M) & (al[:, 1] < b + HOLE_ROOF_PAST_M) for a, b in m.holes])
    high = low.copy()
    for s0, s1, _ in line.own:  # between the two mouths the floor is our track's and the hill lies on the other's tunnel
        here = (s >= s0) & (s < s1 + FINE_M)
        low[here], high[here] = ours[here], np.interp(s[here], line.s, line.other_u)
    floor = {k: r - rg.UNDER_BALLAST for k, r, b in zip(keys, low, bed) if b}
    ballast = {}  # under every corridor track's ballast: the floor always, and the hill where that track rides over our roof
    if beds is not None:
        tree, rail = beds
        ballast = {k: float(rail[near].min()) - rg.UNDER_BALLAST for k, near in zip(keys, tree.query_ball_point(xy, FOOT_M)) if near}
        floor = {k: min(floor.get(k, np.inf), ballast.get(k, np.inf)) for k in floor.keys() | ballast.keys()}
        # only a track riding over our tunnel caps the hill: one beside the mouth in the cut (track_14 at s 21436, 1.8 m
        # up) or entering an opening under the hill keeps the hill over it
        rides = dict(zip(keys, high + RIDES_M))
        ballast = {k: b for k, b in ballast.items() if b + rg.UNDER_BALLAST > rides[k] or k in capped}
    roof ={k: r + ROOF_M for k, r, b in zip(keys, high, bed) if b}
    box_least, box_most = over_boxes(m, xy)
    over = {k: (lo, hi) for k, lo, hi in zip(keys, box_least, box_most) if np.isfinite(lo)}
    roof.update({k: max(lo, roof.get(k, -np.inf)) for k, (lo, _) in over.items()})
    cap = {k: max(hi, roof[k]) for k, (_, hi) in over.items()}
    cap = {k: min(cap.get(k, np.inf), ballast.get(k, np.inf)) for k in cap.keys() | ballast.keys()}
    z = {"floor": sheet(nodes, fixed["floor"] or fixed["hill"], dict(zip(keys, ~inside)), floor, {}), "hill": sheet(nodes, fixed["hill"] or fixed["floor"], dict(zip(keys, inside)), cap, roof)}
    ground_v, ground_t = cut_sheets(m, cells, z)
    face_v, face_t, face_uv = face(line, m, cells, drawn, z)
    near = [drawn.cell[c] for i, j in cells.tolist() for c in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)) if c in drawn.cell]
    again = [c for c in map(tuple, cells.tolist()) if c in drawn.cell]
    return {"tile": max(set(near), key=near.count), "again": again, "cells": len(cells), "ground_v": ground_v, "ground_t": ground_t, "face_v": face_v, "face_t": face_t, "face_uv": face_uv}


def other_mouth_s(line: rg.Line, s: float) -> float:
    """Where the other track goes in or comes out at the mouth of ours at s: its own mouth, or the same s."""
    return next((e for s0, s1, _ in line.own for e, ours in ((s0, s1), (s1, s0)) if ours == s), s)


def check_live() -> None:
    """On the live line: every mouth's opening for the other track stands where the trains on it run (at the Tube's
    Oakland mouth it stood 0.36 m off, and the headwall came inside the southbound train's outline)."""
    line = rg.Line()
    runs = np.array(json.loads(TOWARD.read_text())["points"])
    runs = runs[np.argsort(runs[:, 4])]
    for m in mouths(line):
        if len(m.tracks) > 1 and m.s > line.red_s0:
            side = float(m.local([[np.interp(other_mouth_s(line, m.s), runs[:, 4], runs[:, c]) for c in (1, 2)]])[0][1])
            assert abs(m.tracks[1][0] - side) < 0.05, f"s {m.s:.0f}: the other track's opening is {m.tracks[1][0]:.2f} m over, its trains run {side:.2f} m over"


def check() -> None:
    """A mouth in a flat cut with a level hill over it: the sheets meet the cells round them, the openings stay open."""
    line = rg.Line.__new__(rg.Line)
    x = np.arange(-200.0, 201.0)
    line.s, line.xy, line.u = x + 21000, np.column_stack([x, np.zeros_like(x)]), np.zeros_like(x)
    line.t, line.off = np.tile([1.0, 0.0], (len(x), 1)), np.zeros_like(x)
    line.tree, line.other_u, line.own = rg.cKDTree(line.xy), line.u, []
    for s in (21003.0, 21009.7, 21000.3):  # in a cell, and a hair from its edge on either side
        check_at(line, s)
    line.off, line.other_u = np.full_like(x, 10.0), np.full_like(x, -0.6)  # a second track on the left, 0.6 m lower
    m, made = check_at(line, 21003.0, (10.0, 0.0))
    g, f = made["ground_v"], made["face_v"][made["face_t"]].reshape(-1, 3)
    floor = g[(np.abs(g[:, 1] - 10) < 2) & (g[:, 0] > 0.5) & (g[:, 0] < 3.0), 2]  # not its edge on the ground beside it
    over = f[(np.abs(f[:, 1] - 10) < 2) & (f[:, 2] > 2), 2]
    assert floor.max() < -0.6 - 0.7 and np.isclose(over.min(), OPEN_TOP - 0.6), "the lower track has its own floor and opening"
    line.off, line.other_u = np.zeros_like(x), line.u
    yard = np.column_stack([np.arange(-60.0, 3.0, 2.0), np.full(32, 14.0)])  # a yard track 14 m left, its rail 0.5 m up, ending at the mouth
    m, made = check_at(line, 21003.0, holes=[(12.0, 16.0)], beds=(rg.cKDTree(yard), np.full(len(yard), 0.5)))
    f = made["face_v"][made["face_t"]].mean(1)
    assert not ((f[:, 1] > 12.2) & (f[:, 1] < 15.8) & (f[:, 2] > SILL_M) & (f[:, 2] < OPEN_TOP)).any(), "nothing stands in a yard opening"
    assert ((f[:, 1] > 12.2) & (f[:, 1] < 15.8) & (f[:, 2] > OPEN_TOP)).any(), "a lintel stands over it"
    g = made["ground_v"]
    under = (np.abs(g[:, 1] - 14) < 1.1) & (g[:, 0] > 0.5) & (g[:, 0] < 2.5)  # not the edge pinned to the cell beside
    assert under.any() and g[under, 2].max() <= 0.5 - rg.UNDER_BALLAST + 1e-6, "the floor stays under a yard track's ballast"
    high = np.column_stack([np.arange(4.0, 70.0, 2.0), np.full(33, 8.0)])  # a track 8 m left riding over the hill, its rail 6.3 m up
    m, made = check_at(line, 21003.0, beds=(rg.cKDTree(high), np.full(len(high), 6.3)))
    g = made["ground_v"]
    by = (np.abs(g[:, 1] - 8) < 1.0) & (g[:, 0] > 3.5) & (g[:, 0] < 9.5)  # not the edge pinned to the cell beside
    assert by.any() and g[by, 2].max() <= 6.3 - rg.UNDER_BALLAST + 1e-6, "the hill stays under a track riding over it"
    low = np.column_stack([np.arange(-40.0, 8.0, 2.0), np.full(24, 6.0)])  # a track 6 m left in the cut, 1.8 m up, ending inside the hill
    _, alone = check_at(line, 21003.0)
    _, made = check_at(line, 21003.0, beds=(rg.cKDTree(low), np.full(len(low), 1.8)))
    hill = lambda v: v[(v[:, 0] > 3.5) & (np.abs(v[:, 1]) > 3)]
    assert hill(made["ground_v"])[:, 2].min() >= hill(alone["ground_v"])[:, 2].min() - 1e-6, "a track beside the mouth leaves the hill alone"


def check_at(line: rg.Line, s: float, beside: tuple[float, float] | None = None, holes: list[tuple[float, float]] | None = None,
             beds: tuple[rg.cKDTree, np.ndarray] | None = None) -> tuple[Mouth, dict]:
    line.seg_s0, line.seg_kind = np.array([20800.0, s]), np.array(["at_grade", "tunnel"])
    x = s - 21000
    ij, centre = rg.grid_cells((-80, -60, 80, 60), rg.CELL_M)
    keep = ~rg.at_portal(line, ij, centre)
    verts, faces = rg.mesh(ij[keep], rg.CELL_M, lambda xy: np.where(xy[:, 0] > x, 8.0, np.minimum(-0.8 + 0.5 * np.maximum(np.abs(xy[:, 1]) - 10, 0), 8)))
    drawn = Drawn({"near": {"verts": verts, "faces": faces}})
    m = Mouth(line, s, 1)
    if beside:
        m.tracks = [*m.tracks, beside]
    m.holes = holes or []
    made = close(line, drawn, m, [], beds)
    assert made["cells"] - len(made["again"]) == (~keep).sum() > 0
    flat = made["ground_v"][made["ground_t"]][:, :, :2]
    area = 0.5 * np.abs((flat[:, 1, 0] - flat[:, 0, 0]) * (flat[:, 2, 1] - flat[:, 0, 1]) - (flat[:, 1, 1] - flat[:, 0, 1]) * (flat[:, 2, 0] - flat[:, 0, 0])).sum()
    assert np.isclose(area, made["cells"] * rg.CELL_M ** 2), "the whole of every left-out cell is covered"
    g = made["ground_v"]
    by_track = np.abs(g[:, 1]) < 4
    assert g[by_track & (g[:, 0] < x + BEHIND_M - 0.01), 2].max() < -0.7 and g[by_track & (g[:, 0] > x + BEHIND_M + 0.01), 2].min() >= ROOF_M - 1e-6
    f = made["face_v"][made["face_t"]].mean(1)
    stands = (np.abs(f[:, 1]) < 2.2) & (f[:, 2] > SILL_M)  # below the sill is the wall's foot
    assert f[stands, 2].min() > OPEN_TOP, "nothing stands in the opening"
    assert ((np.abs(f[:, 1]) > 3) & (f[:, 2] < 4)).any(), "a wall stands beside it"
    return m, made


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    if ap.parse_args().check:
        check()
        check_live()
        print("mouth_ground checks pass")
        return
    line = rg.Line()
    both = second_track(line) if SECOND.exists() else line
    names = [t["name"] for t in json.loads((rg.OUT / "tiles.json").read_text())["tiles"] if t["name"].startswith("near")]
    tiles = {n: dict(np.load(rg.OUT / f"{n}.npz")) for n in names}
    wide = widened(line, both, tiles)
    line, drawn = both, Drawn(wide)
    made: dict[str, list[dict]] = {}
    every, beds = mouths(line), corridor_beds()
    for m in every:
        if part := close(line, drawn, m, [o for o in every if o is not m], beds):
            made.setdefault(part["tile"], []).append(part)
            assert all(np.isfinite(part[k]).all() for k in ("ground_v", "face_v", "face_uv")), f"s {m.s:.0f}: a height is missing"
            bc.log(f"  s {m.s:.0f}: {part['cells']} cells in {part['tile']}, {len(part['ground_t'])} triangles of ground, {len(part['face_t'])} of wall, tracks {[tuple(np.round(t, 1).tolist()) for t in m.tracks]}")
        else:
            bc.log(f"  s {m.s:.0f}: nothing left out")
    drawn_anew(tiles, wide, made)
    for name, parts in made.items():
        out = {}
        for kind in ("ground", "face"):
            first = np.cumsum([0, *(len(p[f"{kind}_v"]) for p in parts)])
            out[f"{kind}_v"] = np.concatenate([p[f"{kind}_v"] for p in parts]).astype(np.float32)
            out[f"{kind}_t"] = np.concatenate([p[f"{kind}_t"] + a for p, a in zip(parts, first)]).astype(np.int32)
        out["face_uv"] = np.concatenate([p["face_uv"] for p in parts]).astype(np.float32)
        first = np.round(tiles[name]["verts"][tiles[name]["faces"]].min(1)[:, :2] / rg.CELL_M).astype(int)
        again = {c for p in parts for c in p["again"]}
        out["gone"] = np.array([k for k, c in enumerate(map(tuple, first.tolist())) if c in again], np.int32)
        assert len(out["gone"]) == len(again), f"{name}: a cell across a third track's opening belongs to another tile"
        np.savez_compressed(rg.OUT / f"{name}_mouth.npz", **out)
    for old in rg.OUT.glob("near_s*_mouth.npz"):
        if old.stem.removesuffix("_mouth") not in made:
            old.unlink()
    (rg.OUT / "mouths.json").write_text(json.dumps(sorted(made)) + "\n")  # last: the build takes its time as the whole run's
    bc.log(f"wrote {len(made)} tiles' mouths to {rg.OUT.relative_to(bc.ROOT)}")


if __name__ == "__main__":
    main()
