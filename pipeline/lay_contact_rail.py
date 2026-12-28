"""Lay the contact rail of the built track models anew where it starts and stops for no reason.

blender/build_track.py used to cut the rail wherever another track came near, on whichever side, and to end it square, so
every switch left 50 to 150 m without it and short scraps between. blender/third_rail.py laid_runs() now says where it lies.
Between a switch's frog and its points it adds the side track's inner rail, which was left out (blender/closure_rails.py).
The models were edited by hand after they were built, so this changes only their contact rail, its cover, posts and clamps,
and only in a piece of track where a run starts, stops or moves.

Run:  tools/lidar/.venv/bin/python pipeline/check_rails.py --json RUNS.json     where it lies now, and on which side
      tools/lidar/.venv/bin/python pipeline/lay_contact_rail.py RUNS.json OUTDIR [--only FILE ...]    changed copies of the live models
      tools/lidar/.venv/bin/python pipeline/lay_contact_rail.py --test
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "blender")]
import check_rails  # noqa: E402
import closure_rails  # noqa: E402
import third_rail  # noqa: E402
import track_open_air as open_air  # noqa: E402
from clear_shared_faces import Model  # noqa: E402
from track_sections import CONTACT_FROM_GAUGE, CONTACT_H, CONTACT_TOP, CONTACT_W, GAUGE, INSULATOR_PITCH, INVERT, RAIL_X, running_rail_sections  # noqa: E402

SF = ROOT / "assets" / "sf"
MIDDLE = GAUGE / 2 + CONTACT_FROM_GAUGE
ZONE = (1.25, 1.80)  # metres out from the track's middle: the contact rail with all that holds it, and nothing else of the track's
LOWEST_M, HIGHEST_M = -0.8, 0.5
PARTS = ("steel_rust", "fiberglass", "fastener")
CHORD_M, OFF_M = 32.0, 0.004  # a straight stretch is one piece this long at most, and strays no further than this (build_track.py path())
JOIN_M = 1.5  # a station model's contact rail this close carries ours on
PLATFORM_PAD_M = 8.0


class Line:
    """A track's middle, to go between places on it and points of the world."""

    def __init__(self, path: np.ndarray) -> None:
        self.path = path
        self.s, self.at = path[:, 0], path[:, 1:4]
        self.tree = cKDTree(self.at[:, :2])
        way = np.gradient(self.at[:, :2], axis=0)
        self.way = way / np.linalg.norm(way, axis=1)[:, None]

    def measure(self, points: np.ndarray) -> np.ndarray:
        """(s, metres left, metres over the rails' tops) of points."""
        near = self.tree.query(points[:, :2])[1]
        best = np.full((len(points), 4), np.inf)
        for first in (np.maximum(near - 1, 0), np.minimum(near, len(self.s) - 2)):
            a, b = self.at[first], self.at[first + 1]
            step = b[:, :2] - a[:, :2]
            long = np.hypot(*step.T)
            t = ((points[:, :2] - a[:, :2]) * step).sum(1) / long**2
            t = np.where(first == 0, np.minimum(t, 1), np.where(first == len(self.s) - 2, np.maximum(t, 0), np.clip(t, 0, 1)))
            off = points[:, :2] - a[:, :2] - t[:, None] * step
            left = (step[:, 0] * off[:, 1] - step[:, 1] * off[:, 0]) / long
            got = np.column_stack([self.s[first] + t * (self.s[first + 1] - self.s[first]), left, points[:, 2] - a[:, 2] - t * (b[:, 2] - a[:, 2]), np.hypot(*off.T)])
            better = got[:, 3] < best[:, 3]
            best[better] = got[better]
        return best[:, :3]

    def bends(self, a: float, b: float) -> np.ndarray:
        """The places between a and b that a run of straight pieces needs."""
        inside = np.flatnonzero((self.s > a + 0.05) & (self.s < b - 0.05))
        if not len(inside):
            return np.zeros(0)
        keep = set(inside[::int(CHORD_M / 2)]) | {inside[-1]}
        stack = list(zip(sorted(keep), sorted(keep)[1:]))
        while stack:
            i, j = stack.pop()
            if j - i < 2:
                continue
            chord, rel = self.at[j] - self.at[i], self.at[i + 1:j] - self.at[i]
            off = np.linalg.norm(rel - np.outer(rel @ chord / (chord @ chord), chord), axis=1)
            if off.max() > OFF_M:
                k = i + 1 + int(off.argmax())
                keep.add(k)
                stack += [(i, k), (k, j)]
        return self.s[sorted(keep)]

    def place(self, s: np.ndarray, left: np.ndarray, up: np.ndarray) -> np.ndarray:
        s = np.asarray(s, float)
        x, y, z = (np.interp(s, self.s, self.at[:, k]) for k in range(3))
        u, v = (np.interp(s, self.s, self.way[:, k]) for k in range(2))
        size = np.hypot(u, v)
        return np.column_stack([x - v / size * left, y + u / size * left, z + up])


class Shapes:
    """Faces by part, each with its own corners: (s, left, up) triangles and normals (along, left, up)."""

    def __init__(self) -> None:
        self.points: dict[str, list[np.ndarray]] = {}
        self.normals: dict[str, list[np.ndarray]] = {}

    def quads(self, part: str, corners: np.ndarray, normals: np.ndarray) -> None:
        """(n, 4, 3) corners and normals; both sides of a sheet are drawn, solid parts are turned to face their normals."""
        turn = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        wrong = (turn * normals.mean(1)).sum(1) < 0  # (s, left, up) is right handed
        corners, normals = corners.copy(), normals.copy()
        corners[wrong], normals[wrong] = corners[wrong][:, ::-1], normals[wrong][:, ::-1]
        order = [0, 1, 2, 0, 2, 3]
        self.points.setdefault(part, []).append(corners[:, order].reshape(-1, 3))
        self.normals.setdefault(part, []).append(normals[:, order].reshape(-1, 3))

    def sweep(self, part: str, rows: np.ndarray, normals: np.ndarray) -> None:
        """rows (stations, corners across, 3); normals (corners across - 1, 2, 3): of each strip at its two edges."""
        for j in range(rows.shape[1] - 1):
            quad = np.stack([rows[:-1, j], rows[1:, j], rows[1:, j + 1], rows[:-1, j + 1]], axis=1)
            n = normals[j]
            self.quads(part, quad, np.tile(np.stack([n[0], n[0], n[1], n[1]]), (len(quad), 1, 1)))

    def boxes(self, part: str, s: np.ndarray, half_long: float, l0: float, l1: float, low: float, top: float) -> None:
        """Posts at each s, open below."""
        if not len(s):
            return
        a, b, l0, l1 = -half_long, half_long, min(l0, l1), max(l0, l1)
        faces = [([(a, l0, low), (b, l0, low), (b, l0, top), (a, l0, top)], (0, -1, 0)), ([(a, l1, low), (b, l1, low), (b, l1, top), (a, l1, top)], (0, 1, 0)),
                 ([(a, l0, low), (a, l1, low), (a, l1, top), (a, l0, top)], (-1, 0, 0)), ([(b, l0, low), (b, l1, low), (b, l1, top), (b, l0, top)], (1, 0, 0)),
                 ([(a, l0, top), (b, l0, top), (b, l1, top), (a, l1, top)], (0, 0, 1))]
        for corners, normal in faces:
            quad = np.array(corners)[None] + np.column_stack([s, 0 * s, 0 * s])[:, None]
            self.quads(part, quad, np.tile(np.array(normal, float), (len(s), 4, 1)))


def looks_change(open_at, a: float, b: float) -> list[float]:
    """Where a tunnel begins or ends between a and b, to 2 m."""
    at = np.linspace(a, b, max(int((b - a) / 2), 1) + 1)
    seen = [open_at(s) for s in at]
    return [float(s) for s, was, now in zip(at[1:], seen, seen[1:]) if was != now]


def contact_rail(out: Shapes, line: Line, a: float, b: float, side: int, slopes: tuple[bool, bool], open_at) -> None:
    """The rail, its cover and what holds them from a to b, as blender/build_track.py lays them; a sloped end as crossover_shapes.py's."""
    from crossover_shapes import COVER_SHORT_M, RAMP_DROP, RAMP_M
    dome = np.array([(side * (MIDDLE + o), CONTACT_TOP + u) for o, u in open_air.COVER_DOME])
    across = np.diff(dome, axis=0)
    flat = np.column_stack([np.zeros(len(across)), across[:, 1] * side, -across[:, 0] * side]) / np.hypot(*across.T)[:, None]  # out of each facet
    flat *= np.sign(flat[len(flat) // 2, 2])
    edge = np.vstack([flat[:1], flat[:-1] + flat[1:], flat[-1:]])
    edge /= np.linalg.norm(edge, axis=1)[:, None]
    shade = np.stack([edge[:-1], edge[1:]], axis=1)
    x, w = side * MIDDLE, CONTACT_W / 2
    box = np.array([(x + w, -CONTACT_H), (x + w, 0), (x - w, 0), (x - w, -CONTACT_H)])
    faces = np.repeat(np.array([(0, 1, 0), (0, 0, 1), (0, -1, 0)], float)[:, None], 2, axis=1)
    kinks = [a + RAMP_M] * slopes[0] + [b - RAMP_M] * slopes[1]
    ss = np.unique(np.r_[a, line.bends(a, b), kinks, looks_change(open_at, a, b), b])
    fall = np.zeros(len(ss))
    for is_sloped, end in zip(slopes, (a, b)):
        if is_sloped:
            fall = np.maximum(fall, np.clip(1 - np.abs(ss - end) / RAMP_M, 0, 1) * RAMP_DROP)
    middle = lambda p, q: "_open" if open_at((p + q) / 2) else ""  # noqa: E731
    looks = np.array([middle(p, q) for p, q in zip(ss, ss[1:])])
    for look in np.unique(looks):
        for run in np.split(np.flatnonzero(looks == look), np.flatnonzero(np.diff(np.flatnonzero(looks == look)) > 1) + 1):
            k = np.r_[run, run[-1] + 1]
            rows = np.stack([np.column_stack([ss[k], np.full(len(k), l), CONTACT_TOP - fall[k] + u]) for l, u in box], axis=1)
            out.sweep("steel_rust" + look, rows, faces)
            for sloped, end, i, way in ((slopes[0], a, 0, -1), (slopes[1], b, -1, 1)):
                if sloped and abs(ss[k][i] - end) < 1e-6:
                    out.quads("steel_rust" + look, rows[i][None], np.tile([[float(way), 0, 0]], (1, 4, 1)))
            lo, hi = a + COVER_SHORT_M * slopes[0], b - COVER_SHORT_M * slopes[1]
            cover = np.unique(np.clip(ss[k], lo, hi))
            if len(cover) > 1:
                rows = np.stack([np.column_stack([cover, np.full(len(cover), l), np.full(len(cover), u)]) for l, u in dome], axis=1)
                out.sweep("fiberglass" + look, rows, shade)
    posts = np.arange(np.ceil(a / INSULATOR_PITCH - 1e-9), np.ceil(b / INSULATOR_PITCH - 1e-9)) * INSULATOR_PITCH
    posts = posts[(posts > a + RAMP_M * slopes[0]) & (posts < b - RAMP_M * slopes[1])]
    is_open = np.array([bool(open_at(s)) for s in posts], bool)
    post = side * (MIDDLE + 0.13)
    half, l0, l1, u0, u1 = open_air.COVER_CLAMP
    for some, held in ((posts[is_open], "fiberglass_open"), (posts[~is_open], "fastener")):
        out.boxes(held, some, 0.06, x - 0.06, x + 0.06, INVERT, CONTACT_TOP - CONTACT_H)
        out.boxes(held, some, 0.025, post - 0.025, post + 0.025, INVERT, CONTACT_TOP + 0.03)
    if is_open.any():
        s = posts[is_open]
        strap = [(l0, u0), (l0, u1), (l1, u1), (l1, u0)]
        for (la, ua), (lb, ub), normal in zip(strap, strap[1:], ((0, -side, 0), (0, 0, 1), (0, side, 0))):
            quad = np.stack([np.column_stack([s + ds, np.full(len(s), side * (MIDDLE + l)), np.full(len(s), CONTACT_TOP + u)]) for ds, l, u in ((-half, la, ua), (half, la, ua), (half, lb, ub), (-half, lb, ub))], axis=1)
            out.quads("fiberglass_open", quad, np.tile(np.array(normal, float), (len(s), 4, 1)))


def switch_rail(out: Shapes, line: Line, a: float, b: float, side: int, open_at) -> None:
    """One running rail from a to b (blender/closure_rails.py)."""
    ss = np.unique(np.r_[a, line.bends(a, b), b])
    look = "_open" if open_at((a + b) / 2) else ""
    middle = np.array([side * RAIL_X, -0.1])
    for part, sections in running_rail_sections((side,)).items():
        for section in sections:
            corners = np.array(section, float)
            along = np.diff(corners, axis=0)
            keep = np.hypot(*along.T) > 1e-6
            flat = np.column_stack([np.zeros(len(along)), along[:, 1], -along[:, 0]])
            flat /= np.maximum(np.linalg.norm(flat, axis=1), 1e-9)[:, None]
            away = (corners[:-1] + corners[1:]) / 2 - middle
            flat *= np.where((flat[:, 1:] * away).sum(1) < 0, -1, 1)[:, None]
            rows = np.stack([np.column_stack([ss, np.full(len(ss), l), np.full(len(ss), u - closure_rails.LOWER_M)]) for l, u in corners], axis=1)
            for j in np.flatnonzero(keep):
                out.sweep(part + look, rows[:, j:j + 2], np.repeat(flat[j][None, None], 2, axis=1))
    left, right = (np.array(p, float) for p in running_rail_sections((side,))["steel_rust"])
    for s, way in ((a, -1.0), (b, 1.0)):  # its two ends, closed
        n = min(len(left), len(right))
        l, q = left[np.argsort(-left[:, 1])][:n], right[np.argsort(-right[:, 1])][:n]
        quad = np.stack([np.column_stack([np.full(n - 1, s), p[:, 0], p[:, 1] - closure_rails.LOWER_M]) for p in (l[:-1], l[1:], q[1:], q[:-1])], axis=1)
        out.quads("steel_rust" + look, quad, np.tile([[way, 0.0, 0.0]], (n - 1, 4, 1)))


def spans(lo: np.ndarray, hi: np.ndarray, join: float = 0.3) -> list[tuple[float, float]]:
    """The stretches that these pieces cover."""
    out: list[list[float]] = []
    for a, b in sorted(zip(lo, hi)):
        if out and a - out[-1][1] < join:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(float(a), float(b)) for a, b in out]


class Piece:
    """One piece of track in a model file: which stretches of rail it draws, and its present contact rail."""

    def __init__(self, model: Model, node: dict, lines: dict[str, Line]) -> None:
        self.model, self.node, doc = model, node, model.doc
        self.at = np.array(self.node.get("translation", (0, 0, 0)), float)
        self.parts = doc["meshes"][self.node["mesh"]]["primitives"]
        self.names = [m["name"] for m in doc["materials"]]
        head = [(p, self.names[p["material"]]) for p in self.parts if self.names[p["material"]].startswith("steel_running")]
        self.line, self.fit = "", 0.0
        if not head:
            return
        world = {id(p): self.world(p) for p, _ in head}
        some = np.vstack([w[::97] for w in world.values()])
        fits = {}
        own = model.path.stem.removeprefix("track_red_corridor_")
        for name, line in ({own: lines[own]} if own in lines else lines).items():
            if line.tree.query(some[::max(len(some) // 40, 1), :2])[0].max() < 6:
                fits[name] = np.mean(np.abs(np.abs(line.measure(some)[:, 1]) - RAIL_X) < 0.09)
        self.line = max(fits, key=fits.get) if fits else ""
        self.fit = fits.get(self.line, 0.0)
        if self.fit < 0.5:
            return
        lo, hi, look, left = [], [], [], []
        for p, name in head:
            sl = lines[self.line].measure(world[id(p)])
            tri = self.model.values(p["indices"]).reshape(-1, 3).astype(int)
            on = (np.abs(np.abs(sl[tri, 1]) - RAIL_X) < 0.12).all(1)
            lo.append(sl[tri, 0].min(1)[on]); hi.append(sl[tri, 0].max(1)[on]); look.append(np.full(on.sum(), name.endswith("_open"))); left.append(np.sign(sl[tri[on, 0], 1]))
        lo, hi, look, left = map(np.concatenate, (lo, hi, look, left))
        self.by_side = {side: spans(lo[left == side], hi[left == side]) for side in (1, -1)}
        self.rails = spans(lo, hi)
        if not self.rails:
            self.fit = 0.0
            return
        if self.rails[-1][1] > lines[self.line].s[-1] + 0.5 or self.rails[0][0] < lines[self.line].s[0] - 0.5:
            self.fit = 0.0  # a piece that carries a track on past where its line ends
            return
        order = np.argsort(lo + hi)
        self.look_s, self.look = (lo + hi)[order] / 2, look[order]
        self.old = {}
        for i, p in enumerate(self.parts):
            if self.names[p["material"]].startswith(PARTS):
                sl = lines[self.line].measure(self.world(p))
                ok = (np.abs(sl[:, 1]) > ZONE[0]) & (np.abs(sl[:, 1]) < ZONE[1]) & (sl[:, 2] > LOWEST_M) & (sl[:, 2] < HIGHEST_M)
                tri = self.model.values(p["indices"]).reshape(-1, 3).astype(int)
                gone = ok[tri].all(1)
                self.old[i] = (gone, sl, tri)

    def world(self, part: dict) -> np.ndarray:
        return (self.model.values(part["attributes"]["POSITION"]) + self.at)[:, [0, 2, 1]] * (1, -1, 1)

    def open_at(self, s: float) -> bool:
        i = np.clip(np.searchsorted(self.look_s, s), 0, len(self.look) - 1)
        return bool(self.look[i])

    def runs(self) -> list[tuple[float, float, int]]:
        """The present contact rail, by its cover."""
        out = []
        for side in (1, -1):
            lo, hi = [], []
            for i, (gone, sl, tri) in self.old.items():
                if self.names[self.parts[i]["material"]].startswith("fiberglass"):
                    mine = tri[gone & (np.sign(sl[tri[:, 0], 1]) == side)]
                    lo.append(sl[mine, 0].min(1)); hi.append(sl[mine, 0].max(1))
            if lo:
                out += [(a, b, side) for a, b in spans(np.concatenate(lo), np.concatenate(hi)) if b - a > 0.5]
        return sorted(out)

    def lay(self, line: Line, laid: list[third_rail.Run], blades: list[tuple[float, float, int]], looks: dict[str, dict]) -> tuple[int, int]:
        """Take the old contact rail out and put these runs in. Gives the triangles before and after."""
        shapes = Shapes()
        for a, b, side in blades:
            switch_rail(shapes, line, a, b, side, self.open_at)
        for a, b, side, start, end in laid:
            contact_rail(shapes, line, a, b, side, (start, end), self.open_at)
        m, was, now = self.model, 0, 0
        new = {}
        for part, points in shapes.points.items():
            sl, n = np.vstack(points), np.vstack(shapes.normals[part])
            at = line.place(sl[:, 0], sl[:, 1], sl[:, 2])
            ahead = np.column_stack([np.interp(sl[:, 0], line.s, line.way[:, k]) for k in (0, 1)])
            ahead /= np.linalg.norm(ahead, axis=1)[:, None]
            turned = np.column_stack([ahead[:, 0] * n[:, 0] - ahead[:, 1] * n[:, 1], ahead[:, 1] * n[:, 0] + ahead[:, 0] * n[:, 1], n[:, 2]])
            new[part] = (at[:, [0, 2, 1]] * (1, 1, -1) - self.at, turned[:, [0, 2, 1]] * (1, 1, -1))
        left = []
        for i, p in enumerate(self.parts):
            name = self.names[p["material"]]
            order = m.values(p["indices"]).reshape(-1, 3).astype(int)
            was += len(order)
            gone = self.old[i][0] if i in self.old else np.zeros(len(order), bool)
            points, normals = new.pop(name, (np.zeros((0, 3)), np.zeros((0, 3))))
            if gone.any() or len(points):
                assert set(p["attributes"]) <= {"POSITION", "NORMAL", "TEXCOORD_0"}, p
                used, order = np.unique(order[~gone], return_inverse=True)
                extra = {"POSITION": points, "NORMAL": normals, "TEXCOORD_0": np.zeros((len(points), 2))}
                rows = np.hstack([extra[k] for k in p["attributes"]]).astype("<f4")
                rows, which = np.unique(rows, axis=0, return_inverse=True) if len(rows) else (rows, np.zeros(0, int))
                order = np.r_[order.ravel(), which.ravel() + len(used)]
                if not len(order):
                    continue
                at = 0
                for k, a in list(p["attributes"].items()):
                    old = m.values(a)
                    p["attributes"][k] = m.replace(a, np.vstack([old[used], rows[:, at:at + old.shape[1]]]))
                    at += old.shape[1]
                p["indices"] = m.replace(p["indices"], order.reshape(-1, 1))
                now += len(order) // 3
            else:
                now += len(order)
            left.append(p)
        self.parts[:] = left
        for name, (points, normals) in new.items():
            if name not in self.names:
                m.doc["materials"].append(looks[name])
                self.names.append(name)
            at, which = np.unique(np.hstack([points, normals]).astype("<f4"), axis=0, return_inverse=True)
            m.add(self.node["mesh"], self.names.index(name), at[:, :3], at[:, 3:], np.zeros((len(at), 2)), which)
            now += len(points) // 3
        return was, now


def sides_of(length: tuple[float, float], runs: list[tuple[float, float, int]], fallback: int) -> list[tuple[float, float, int]]:
    """Which side the rail is on along a whole track, from where it lies now: a hole is shared between the runs beside it."""
    runs = sorted((r for r in runs if r[1] - r[0] >= third_rail.SHORTEST_M), key=lambda r: r[0] - r[1])
    seen: list[tuple[float, float, int]] = []
    for a, b, side in runs:  # the long ones first; a short one beside them is an extra piece between two tracks
        if not any(min(b, q) - max(a, p) > 0.4 * (b - a) for p, q, _ in seen):
            seen.append((a, b, side))
    seen.sort()
    if not seen:
        return [(*length, fallback)]
    cuts = [length[0], *[(p[1] + q[0]) / 2 for p, q in zip(seen, seen[1:])], length[1]]
    return [(a, b, r[2]) for a, b, r in zip(cuts, cuts[1:], seen)]


def plan(pieces: list[Piece], lines: dict[str, Line], found: dict[str, list[dict]]) -> list[tuple[Piece, list[third_rail.Run]]]:
    """The new runs of every piece."""
    out = []
    for name in sorted({p.line for p in pieces if p.fit >= 0.5}):
        line, mine = lines[name], [p for p in pieces if p.line == name and p.fit >= 0.5]
        now = [(f["own0"] + line.s[0], f["own1"] + line.s[0], f["side"]) for f in found[name] if f["what"] == "third" and f["cover"] >= 0.5]
        data = check_rails.CORRIDOR / f"track_{name}.json"
        fallback = json.loads(data.read_text()).get("third_rail_side", 1) if data.exists() else 1
        first, last = min(p.rails[0][0] for p in mine), max(p.rails[-1][1] for p in mine)
        sides = sides_of((max(first, line.s[0]), min(last, line.s[-1])), now, fallback)
        others = [l.path[:, :4] for k, l in lines.items() if k != name]
        look = lambda s: next((p.open_at(s) for p in mine if p.rails[0][0] <= s <= p.rails[-1][1]), False)  # noqa: E731, B023
        laid = third_rail.laid_runs(line.path[:, :4], sides, others, look, joins=data.exists())
        kept = spans(*np.array([r for p in mine for r in p.rails]).T, join=1.0)
        for p in mine:
            got = []
            for a, b, side, start, end in laid:
                for lo, hi in p.rails:
                    x, y = max(a, lo), min(b, hi)
                    if y - x < 0.05:
                        continue
                    hole = [any(abs(e - k[w]) < 0.05 for k in kept) and not any(f[2] == side and min(abs(f[0] - e), abs(f[1] - e)) < JOIN_M or f[2] == side and f[0] < e - 1 and f[1] > e + 1 for f in now)
                            for w, e in ((0, x), (1, y))]  # where a station model lays the rails and no contact rail
                    got.append((x, y, side, start if x == a else hole[0], end if y == b else hole[1]))
            out.append((p, got))
    return out


# The Millbrae leg's model began where the leg already lay 21 cm beside the main track, so both its rails started square and in
# the open. Its blades run on to where they lie inside the main track's rails (own s of the leg).
MILLBRAE_BLADES = (-16206.0, -16190.0)


def missing_rails(piece: Piece, lines: dict[str, Line]) -> list[tuple[float, float, int]]:
    """The inner rails its switches lack, as (from, to, side)."""
    data = check_rails.CORRIDOR / f"track_{piece.line}.json"
    switches = json.loads(data.read_text()).get("switches", []) if data.exists() else []
    out = [(*MILLBRAE_BLADES, side) for side in (1, -1)] if piece.line == "millbrae" and abs(piece.rails[-1][1] - MILLBRAE_BLADES[0]) < 1 else []
    for sw in switches:
        if "one_rail_own_s" not in sw:
            continue
        inner = -sw["outer"]
        for a, b in closure_rails.spans(lines[piece.line].path[:, :4], sw["one_rail_own_s"], inner, [l.path[:, :4] for k, l in lines.items() if k != piece.line]):
            lo, hi = max(a, piece.rails[0][0]), min(b, piece.rails[-1][1])
            there = sum(max(min(hi, q) - max(lo, p), 0) for p, q in piece.by_side[inner])
            if hi - lo > 1 and there < 0.5 * (hi - lo):
                out.append((lo, hi, inner))
    return out


def settled(old: list[tuple[float, float, int]], new: list[third_rail.Run]) -> bool:
    """Whether the contact rail already lies like this, with no end that should slope."""
    return len(old) == len(new) and not any(r[3] or r[4] for r in new) and all(o[2] == n[2] and abs(o[0] - n[0]) < 0.3 and abs(o[1] - n[1]) < 0.3 for o, n in zip(old, sorted(new)))


def test() -> None:
    way = np.linspace(0, 1, 301)
    line = Line(np.column_stack([way * 600, 500 * np.sin(way * 1.2), 500 * (1 - np.cos(way * 1.2)), 10 + 5 * way]))
    sl = np.column_stack([np.linspace(1, 599, 50), np.linspace(-2, 2, 50), np.linspace(-1, 1, 50)])
    assert np.abs(line.measure(line.place(*sl.T)) - sl).max() < 0.02
    out = Shapes()
    contact_rail(out, line, 100.0, 140.0, -1, (True, False), lambda s: s < 120)
    assert set(out.points) == {"steel_rust", "steel_rust_open", "fiberglass", "fiberglass_open", "fastener"}, set(out.points)
    points = np.vstack([p for ps in out.points.values() for p in ps])
    assert (points[:, 1] < -ZONE[0]).all() and (points[:, 1] > -ZONE[1]).all() and points[:, 0].min() == 100 and points[:, 0].max() == 140
    rust = np.vstack(out.points["steel_rust_open"])
    assert abs(rust[np.abs(rust[:, 0] - 100) < 1e-6][:, 2].max() - (CONTACT_TOP - 0.08)) < 1e-9, "the end does not slope"
    for part in out.points:
        p, n = np.vstack(out.points[part]).reshape(-1, 3, 3), np.vstack(out.normals[part]).reshape(-1, 3, 3)
        assert ((np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) * n.mean(1)).sum(1) > 0).all(), part
    assert sides_of((0, 100), [(5, 40, 1), (60, 95, -1), (10, 26, -1)], 1) == [(0, 50.0, 1), (50.0, 100, -1)]
    print("lay_contact_rail: ok")


def main() -> None:
    if "--test" in sys.argv:
        return test()
    found = {r["track"]: r["faults"] for r in json.loads(Path(sys.argv[1]).read_text())}
    folder, only = Path(sys.argv[2]), sys.argv[4:] if "--only" in sys.argv else []
    folder.mkdir(parents=True, exist_ok=True)
    lines = {name: Line(path) for name, path in check_rails.paths().items()}
    files = [ROOT / "assets" / m["url"] for m in json.loads((SF / "models.json").read_text())["models"] if Path(m["url"]).name.startswith("track_") and not Path(m["url"]).name.startswith(("track_signal", "track_crossover"))]
    models = [Model(f) for f in files]
    pieces = [Piece(m, n, lines) for m in models for n in m.doc["nodes"] if "mesh" in n]
    for p in pieces:
        if p.fit < 0.5:
            print(f"{p.model.path.name} {p.node['name']}: no one track fits ({p.line} {p.fit:.2f}); left as it is")
    looks = {m["name"]: m for model in models for m in model.doc["materials"] if m["name"].startswith((*PARTS, "steel_running"))}
    total, changed = Counter(), {}
    length = lambda runs: sum(r[1] - r[0] for r in runs)  # noqa: E731
    for piece, laid in plan(pieces, lines, found):
        old, path = piece.runs(), piece.model.path
        blades = missing_rails(piece, lines)
        if settled(old, laid) and not blades:
            total["settled"] += 1
            continue
        if only and path.stem not in only:
            continue
        was, now = piece.lay(lines[piece.line], laid, blades, looks)
        changed[path.name] = piece.model
        total.update(pieces=1, triangles=now - was)
        print(f"{path.name:36}{piece.line:12}{piece.rails[0][0]:8.0f} {len(old):3} runs {length(old):6.0f} m -> {len(laid):3} runs {length(laid):6.0f} m of {length(piece.rails):6.0f}  {now - was:+6d} triangles" + "".join(f", switch rail {a:.0f} to {b:.0f}" for a, b, _ in blades))
    for name, model in changed.items():
        size = model.path.stat().st_size
        model.path = folder / name
        model.write()
        total.update(files=1, bytes=model.path.stat().st_size - size)
    print(dict(total))


if __name__ == "__main__":
    main()
