"""fit.py : brings the platforms of a finished station model to BART's own height and edge by moving its points. Nothing is built or
baked again: every other byte of the model, its light too, stays. From the repo root:
  python3 pipeline/platform_fit.py NAME ...      writes out/NAME.glb for each station that needs it

Platform top 3.250 ft over the rail and edge 5.303 ft from the track's centre: BART Facilities Standards R2.1, figure 13.
Today's top and edge are read from the model, so a second run changes nothing.

Height, on the platform's side of its edge only: from the rail to the platform top everything is pressed together in proportion, from there up to
LOW_M everything goes down by the same amount, and between LOW_M and HIGH_M that is made up again. At every station this last stretch holds only
columns, walls, stairs and escalators (inventory.py). What hangs from the ceiling (signs, lamps, clocks) starts above it and stays.
Sideways: the edge and the floor up to the back of the yellow strip move toward the track, fading out over the next FADE_M. What stands on the
floor there (end gates, rails) does not: at chest height a train is wider than at the floor.
Known limit: normals stay as they are. Slopes change by 10 % at most, which turns a 30 degree face by under 3 degrees."""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
from glb import ROOT, Model, Part, lines_of, to_track
from people_benches import model_of
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

TOP_M, EDGE_M, SAME_M = 0.991, 1.616, 0.002
LOW_M, HIGH_M = 2.2, 3.2  # over the rail
CAR_M = 1.62  # no point nearer to the track than this is the platform's
STRIP_M, FADE_M = 0.80, 0.6  # the yellow strip's back from the edge, with a nosing; and the fade behind it
UNDER_M = (-0.6, -1.2)  # the face under the edge moves with it down to the first, nothing below the second
END_M, BEYOND_M, LEAST_M = 8.0, 1.0, 2.5  # this far past the platform's ends the change begins to fade, over so much; where the model ends sooner there is nothing to meet
# Islands whose floor runs on past each end of the platform, at its height, to the rooms across the ends: the change holds that much
# farther (blender/ashby_ends.py PANELS_OUT, build_station_north_berkeley.py ROOM_BACK), so the floor there meets the platform.
END_FLOORS = {"Ashby": 3.0, "North Berkeley": 3.0}
EVERY_M = 5.0
STANDS_M = (0.3, 0.1)  # a piece that begins less than this under the floor and ends more than this above it stands on it
ENDS_M = 0.6  # past a track's end the floor over it lowers too, fading in over this length
SKIN_M = 0.05  # what lies on the floor up to this height moves whole with it
RISE_M = 0.3  # above that the sideways move fades out over this height: what rises at the edge stays clear of the car
# Where the track curves, a train swings out further than BART's straight-track figure allows for. There the edge
# stays 5 cm clear of the sweep (sim/scripts/clearance.mjs CLEAR_M) instead: these are the least edges the sweep passes, in metres.
# 19th Street keeps 2.1 cm, over the 1 cm a platform's own edge needs (EDGE_CLEAR_M), so its shut door gap stays under 7.62 cm.
CURVES = {"19th Street Oakland red": 1.625, "Colma red": 1.622, "Colma red_toward_millbrae": 1.620, "North Berkeley red_toward_millbrae": 1.622,
          "Glen Park red": 1.620}
BEND_M = 0.003  # triangles that would stand off by more than this are cut where the change bends
OUT = ROOT / "data/stations/platform_fit/out"
names = dict.fromkeys(s["name"] for f in ("centerline_red", "centerline_red_millbrae") for s in json.loads((ROOT / f"assets/sf/{f}.json").read_text())["stations"])
NAMES = {model_of(n).stem: n for n in names}


@dataclass(frozen=True)
class Edge:
    """One platform edge: the track it belongs to, or for tracks without a line of their own the Red Line's track and how far off they are."""
    name: str
    line: np.ndarray
    way: int  # +1 when the platform is on the left of `line`
    shift: float  # from `line` to this edge's own track, measured toward the platform
    start: float
    end: float

    def across(self, points: np.ndarray) -> tuple:
        """(metres from this edge's track toward the platform, height over the rail)."""
        t = to_track(points, self.line)
        return t[:, 1] * self.way - self.shift, t[:, 2]


# Tracks at these platforms that no Red Line train uses, read from the finished models (tracks.py): on which side of that track its platform
# is (+1 left), and where the track lies, metres left of the Red Line's. Each stands 1.66 m from its edge today, as the builders have it.
OTHERS = {
    "San Francisco International Airport": [(-1, 8.86), (1, -9.01)], "Colma": [(1, 15.2)], "Daly City": [(1, 15.3)],
    "12th Street / Oakland City Center": [(-1, 12.16)], "19th Street Oakland": [(-1, 11.758)], "MacArthur": [(-1, 12.3), (1, 16.5)], "Millbrae": [(-1, -4.4), (1, -16.4)],
}


# Edges whose track no train of the game uses and whose real track curves away from the stand-in copy of the Red line: they keep their place
# sideways and only follow the platform down (pushed toward the copy, 19th Street's north end opened a 4 cm seam).
KEEP_EDGE = ("19th Street Oakland track at",)


def target(edge: Edge) -> float:
    """Where this edge belongs, metres from its track."""
    return next((v for k, v in CURVES.items() if edge.name.startswith(k + " ")), EDGE_M)


def middle(edge: Edge) -> np.ndarray:
    """The edge's own track beside the middle of the platform, one point of the world."""
    i = np.array([np.abs(edge.line[:, 0] - (edge.start + edge.end) / 2).argmin()])
    return edge.line[i, 1:] + along(edge.line, edge.line[i, 0]) * edge.way * edge.shift


def edges_of(name: str) -> list:
    """Every platform edge of a station, each once: two lines may share a track."""
    red = lines_of(name)
    found = [Edge(f"{name} {f[11:]} {way:+d}", line, way, 0.0, a, b) for f, line, way, a, b in red]
    found += [Edge(f"{name} track at {at:+.1f}", red[0][1], way, way * at, red[0][3], red[0][4]) for way, at in OTHERS.get(name, [])]
    once = []
    for e in found:
        side = e.way * along(e.line, np.array([(e.start + e.end) / 2]))[0]
        if not any(abs(o.across(middle(e))[0][0]) < 0.3 and side @ (o.way * along(o.line, np.array([(o.start + o.end) / 2]))[0]) > 0 for o in once):
            once.append(e)
    return once


def measure(model: Model, edge: Edge) -> tuple:
    """(s, top, edge) every few metres along a platform, from its level faces next to the track."""
    rows = []
    for p in model.parts:
        w = model.world(p)
        t = to_track(w, edge.line) * [1, edge.way, 1] - [0, edge.shift, 0]
        c, e = t[p.faces], w[p.faces]
        near = (np.ptp(c[..., 2], axis=1) < 0.03) & (c[..., 2].min(1) > 0.85) & (c[..., 2].max(1) < 1.2) & (c[..., 1].min(1) > 1.5) & (c[..., 1].min(1) < 1.85)
        near &= np.cross(e[:, 1] - e[:, 0], e[:, 2] - e[:, 0])[:, 1] > 1e-4
        rows.append(np.c_[c[near][..., 0].min(1), c[near][..., 0].max(1), c[near][..., 1].min(1), c[near][..., 2].max(1)])
    s0, s1, x, h = np.concatenate(rows).T
    found = []
    for s in np.arange(edge.start + 2, edge.end - 1, EVERY_M):
        k = np.flatnonzero((s0 <= s) & (s1 >= s))
        if len(k) and h[k].max() > 0.95:
            found.append((s, h[k].max(), x[k].min()))
    return tuple(np.array(found).T)


def ramp(v: np.ndarray, zero: float, one: float) -> np.ndarray:
    return np.clip((v - zero) / (one - zero), 0, 1)


def lowered(h: np.ndarray, top: float) -> np.ndarray:
    """How far a point goes down, by its height over the rail."""
    down = top - TOP_M
    return np.interp(h, [0, top, LOW_M, HIGH_M], [0, down, down, 0])


def along(line: np.ndarray, s: np.ndarray) -> np.ndarray:
    """The direction to the left of the track, level, at each s."""
    k = np.clip(np.searchsorted(line[:, 0], s) - 1, 0, len(line) - 2)
    step = line[k + 1][:, [1, 3]] - line[k][:, [1, 3]]
    step /= np.linalg.norm(step, axis=1)[:, None]
    return np.c_[step[:, 1], np.zeros(len(s)), -step[:, 0]]


def fades(edge: Edge, reach: tuple) -> list:
    """Past each end of a platform: where along the track the change begins to fade and where it is gone. None where the model stops with the platform."""
    beyond = BEYOND_M + next((v for k, v in END_FLOORS.items() if edge.name.startswith(k + " ")), 0.0)
    ends = [(edge.start - beyond, max(edge.start - beyond - END_M, reach[0])), (edge.end + beyond, min(edge.end + beyond + END_M, reach[1]))]
    return [e if abs(e[0] - e[1]) > LEAST_M - BEYOND_M else None for e in ends]


def standing(model: Model, part: Part, todo: list) -> np.ndarray:
    """Which points of a part belong to something that stands on a platform: pieces that begin at its floor and rise above it."""
    points = model.world(part)
    place = np.unique(model.read(part.position).round(4), axis=0, return_inverse=True)[1].reshape(-1)
    f, n = place[part.faces], place.max() + 1
    piece = connected_components(coo_matrix((np.ones(2 * len(f)), (np.r_[f[:, 0], f[:, 0]], np.r_[f[:, 1], f[:, 2]])), (n, n)), directed=False)[1][place]
    found = np.zeros(len(points), bool)
    for group, sizes, _ in todo:
        over = group[0].across(points)[1] - float(np.median(sizes[0][1]))
        low, high = np.full(piece.max() + 1, np.inf), np.full(piece.max() + 1, -np.inf)
        np.minimum.at(low, piece, over)
        np.maximum.at(high, piece, over)
        found |= ((low > -STANDS_M[0]) & (low < STANDS_M[1]) & (high > STANDS_M[1]))[piece]
    return found


def step(points: np.ndarray, todo: list, still: np.ndarray) -> np.ndarray:
    """How every point of the world moves for all platforms of the station: each one's sideways moves, and the deepest of their lowerings."""
    parts = [moves(points, *t, still) for t in todo]
    out = sum((side for side, _ in parts), np.zeros_like(points))
    out[:, 1] -= np.max([down for _, down in parts], axis=0) if parts else 0
    return out


def moves(points: np.ndarray, edges: list, sizes: list, reach: tuple, still: np.ndarray) -> tuple:
    """(sideways move, how far down) for the edges of one platform (one, or an island's two); `still` points move only up or down."""
    seen = [to_track(points, e.line) * [1, e.way, 1] - [0, e.shift, 0] for e in edges]
    mine = np.all([t[:, 1] > CAR_M for t in seen], axis=0)
    ends = np.prod([ramp(seen[0][:, 0], gone, full) for full, gone in filter(None, fades(edges[0], reach))], axis=0)
    fade = mine * ends
    past = [np.maximum(ramp(-t[:, 0], -e.line[0, 0], ENDS_M - e.line[0, 0]), ramp(t[:, 0], e.line[-1, 0], e.line[-1, 0] + ENDS_M)) for e, t in zip(edges, seen)]
    low = ends * np.prod([np.maximum(t[:, 1] > CAR_M, p) for t, p in zip(seen, past)], axis=0)
    share = [1 / np.maximum(t[:, 1], 0.1) for t in seen]  # on an island the nearer track counts more
    out, down = np.zeros_like(points), np.zeros(len(points))
    for e, (at, top, rim), t, w, p in zip(edges, sizes, seen, share, past):
        down += lowered(t[:, 2], float(np.median(top))) * low * w / sum(share)
        toward = np.zeros(len(t)) if e.name.startswith(KEEP_EDGE) else np.interp(t[:, 0], at, rim - target(e))
        x = 1 - ramp(t[:, 1], np.interp(t[:, 0], at, rim) + STRIP_M, np.interp(t[:, 0], at, rim) + STRIP_M + FADE_M)
        floor = float(np.median(top))
        h = np.minimum(ramp(t[:, 2], *UNDER_M[::-1]), 1 - ramp(t[:, 2], floor + SKIN_M, floor + SKIN_M + RISE_M))
        out -= along(e.line, t[:, 0]) * (e.way * toward * x * h * fade * (1 - p) * ~still)[:, None]
    return out, down


def platforms(edges: list) -> list:
    """The edges, grouped by platform: two edges that face each other across one are an island."""
    def sees(a: Edge, b: Edge) -> float:
        x, h = a.across(middle(b))
        return x[0] if x[0] > 5 and abs(h[0]) < 1 else np.inf

    left, found = list(edges), []
    while left:
        e = left.pop(0)
        facing = min((o for o in left if sees(o, e) < 18), key=lambda o: sees(e, o), default=None)
        if facing is not None and sees(e, facing) < 18:
            left = [o for o in left if o is not facing]
            found.append([e, facing])
        else:
            found.append([e])
    return found


def split(faces: np.ndarray, h: np.ndarray, level: float, wanted: np.ndarray, first: int) -> tuple:
    """The triangles in `wanted` cut along a height: (all triangles, which two points each new point lies between, how far along).
    New points are numbered from `first`. A corner within a millimetre of the height counts as on it."""
    side = np.where(np.abs(h - level) < 1e-3, 0, np.sign(h - level))[faces]
    cut = wanted & (side.min(1) < 0) & (side.max(1) > 0)
    fresh, pairs = [faces[~cut]], []

    def between(u: int, v: int) -> int:
        pairs.append((min(u, v), max(u, v)))
        return first + len(pairs) - 1

    for f, s in zip(faces[cut], side[cut]):
        lone = int(np.flatnonzero(s == 0)[0]) if (s == 0).any() else int(np.flatnonzero(s == -np.sign(s.sum()))[0])
        a, b, c = np.roll(f, -lone)
        if (s == 0).any():
            m = between(b, c)
            fresh.append([(a, b, m), (a, m, c)])
        else:
            m, n = between(a, b), between(a, c)
            fresh.append([(a, m, n), (m, b, c), (m, c, n)])
    pairs = np.array(pairs, int).reshape(-1, 2)
    return np.concatenate(fresh), pairs, (level - h[pairs[:, 0]]) / (h[pairs[:, 1]] - h[pairs[:, 0]])


def off_line(p: np.ndarray, faces: np.ndarray, h: np.ndarray, level: float, todo: list, still: np.ndarray) -> np.ndarray:
    """For each triangle: how far one of its edges would stand off from the points beside it at this height, if only its ends were moved."""
    worst = np.zeros(len(faces))
    for i, j in ((0, 1), (1, 2), (2, 0)):
        u, v = faces[:, i], faces[:, j]
        k = np.flatnonzero((np.minimum(h[u], h[v]) < level - 1e-3) & (np.maximum(h[u], h[v]) > level + 1e-3))
        if not len(k):
            continue
        u, v = u[k], v[k]
        t = ((level - h[u]) / (h[v] - h[u]))[:, None]
        gap = step(p[u] * (1 - t) + p[v] * t, todo, still[u]) - step(p[u], todo, still[u]) * (1 - t) - step(p[v], todo, still[v]) * t
        way = (p[v] - p[u]) / np.linalg.norm(p[v] - p[u], axis=1)[:, None]
        worst[k] = np.maximum(worst[k], np.linalg.norm(gap - (gap * way).sum(1)[:, None] * way, axis=1))
    return worst


def cut(model: Model, todo: list) -> Model:
    """The model with its long triangles cut where the change bends, so that slopes stay together. Nothing has moved yet."""
    for n in range(len(model.parts)):
        for group, sizes, reach in todo:
            line = group[0].line
            top = float(np.median(sizes[0][1]))
            levels = [(line, 2, v) for v in (*UNDER_M, 0.0, top, top + SKIN_M, top + SKIN_M + RISE_M, LOW_M, HIGH_M)]
            levels += [(e.line, 0, v) for e in group for v in (e.line[0, 0], e.line[0, 0] - ENDS_M, e.line[-1, 0], e.line[-1, 0] + ENDS_M)]
            levels += [(line, 0, v) for full, gone in filter(None, fades(group[0], reach)) for v in np.linspace(full, gone, 5)]
            for on, axis, level in levels * 2:  # a cut at one height can leave an edge that bends at another
                p = model.parts[n]
                w = model.world(p)
                at = to_track(w, on)[:, axis]
                wanted = off_line(w, p.faces, at, level, todo, standing(model, p, todo)) > BEND_M
                if not wanted.any():
                    continue
                faces, pairs, shares = split(p.faces, at, level, wanted, len(w))
                model.longer(p, faces, pairs, shares)
                model.parts[n] = replace(p, faces=faces)
    return model


def plan(model: Model, name: str) -> list:
    """What has to move: for each platform that is not right yet its edges, what was measured there, and how far the model reaches."""
    todo = []
    for group in platforms(edges_of(name)):
        sizes = [measure(model, e) for e in group]
        if all(abs(np.median(t) - TOP_M) < SAME_M and (e.name.startswith(KEEP_EDGE) or np.abs(r - target(e)).max() < SAME_M) for e, (_, t, r) in zip(group, sizes)):
            continue
        s = np.concatenate([to_track(model.world(p), group[0].line)[:, 0] for p in model.parts])
        todo.append((group, sizes, (s.min(), s.max())))
    return todo


def fitted(model: Model, name: str) -> bytes | None:
    """The station's file with its platforms in place, or None when they already are."""
    todo = plan(model, name)
    if not todo:
        return None
    for p in cut(model, todo).parts:
        w = model.world(p)
        change = step(w, todo, standing(model, p, todo))
        hit = np.abs(change).max(1) > 1e-6
        fresh = model.read(p.position)
        fresh[hit] = model.back(p, w + change)[hit]
        model.put(p.position, fresh)
    return model.file()


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for arg in sys.argv[1:]:
        data = fitted(Model(ROOT / f"assets/sf/stations/{arg}.glb"), NAMES[arg])
        print(arg, "already right" if data is None else "written")
        if data is not None:
            (OUT / f"{arg}.glb").write_bytes(data)
