"""Steps and treads that reach below the panel under their escalator or stair, and the mend for a finished model.

blender/station_fittings._band drew each sloped panel through a few points only: the floor at the landing, then straight to
half way up. Below the landing end that straight line runs up to half a metre above the true incline, so the step boxes poke
out under the panel wherever it runs above the incline (seen at Embarcadero). The builder now bends each panel where its edge comes out of the floor
(_floor_bends). A model baked before that keeps the old panels; this script finds them and moves the panel's bend from the
landing out to where the true incline meets the floor, which is what the builder now does. Only vertex positions and normals
change, so the light map and the texture coordinates stay.

  check_step_soffits.py MODEL.glb...           lists the step panels that run above their incline at the foot; exit 1 if any
  check_step_soffits.py --mend IN.glb OUT.glb  writes the mended model
  check_step_soffits.py --audit BEFORE.glb AFTER.glb       lists every corner a mend moved that is not part of a step panel; exit 1 if any
  check_step_soffits.py --put-back UNDO.glb MENDED.glb LIVE.glb OUT.glb   puts such corners in LIVE back where UNDO had them
  check_step_soffits.py --restore UNDO.glb MENDED.glb LIVE.glb OUT.glb    puts every corner the mend moved back, panel or not
  check_step_soffits.py --test                 checks itself on a made-up escalator

Needs numpy and scipy (tools/lidar/.venv). Up is glTF +y."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from lay_signs import Glb, to_car

DOWN = -0.5  # a face whose normal's up part is below this is an underside
SLOPES = (np.tan(np.radians(30)), 7 / 11)  # escalators (ASME A17.1) and stairs (7 in risers, 11 in treads)
SLOPE_TOL = 0.03  # the track's grade tilts a panel by about this much
SMALLEST_MOVE = 0.02  # metres; a bend nearer its place than this is fine
MOST_MOVE = 1.6  # metres; a longer move is not this fault
WELD = 1e-3  # positions closer than this are one point
CORNER = 5e-3  # the side and top faces' copies of a moved corner lie this close to it
BAND = 0.02  # metres: a panel's own faces lie within its strip's footprint, give or take this
BAND_UP = 2.0  # metres: and no higher than this over the strip's top (a stair's cheeks stand about 1.5 m)


def load(path: Path):
    """The model, its parts and each part's corners in world space."""
    glb = Glb(path)
    parts = glb.parts()
    world = [to_car(glb.read(p.primitive["attributes"]["POSITION"]).astype(float), p.place) for p in parts]
    return glb, parts, world


def all_triangles(parts, world) -> np.ndarray:
    return np.concatenate([w[p.triangles] for p, w in zip(parts, world)])


def normals(tri: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area = np.linalg.norm(n, axis=1)
    return n / np.maximum(area, 1e-12)[:, None], area / 2


def undersides(tris: np.ndarray) -> list[np.ndarray]:
    """Each underside strip: the welded positions of the down-facing faces that touch one another."""
    n, area = normals(tris)
    down = tris[(n[:, 1] < DOWN) & (area > 1e-4)]
    if not len(down):
        return []
    keys, inverse = np.unique(np.round(down.reshape(-1, 3) / WELD).astype(np.int64), axis=0, return_inverse=True)
    corner = inverse.reshape(-1, 3)
    pairs = np.r_[corner[:, [0, 1]], corner[:, [1, 2]]]
    graph = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(len(keys),) * 2)
    _, label = connected_components(graph, directed=False)
    points = keys * WELD
    return [points[label == k] for k in range(label.max() + 1)]


def footprint(strip: np.ndarray):
    """Where a step panel is: its top, run and side axes in plan, and how far its strip reaches down the run, to the sides and up."""
    top, way, t, _, _ = incline(strip)
    side = np.array([-way[1], way[0]])
    lat = (strip[:, [0, 2]] - top[[0, 2]]) @ side
    return top, way, side, t.min(), t.max(), lat.min(), lat.max(), strip[:, 1].max()


def in_band(corners: np.ndarray, foot) -> np.ndarray:
    """Which faces (n, 3, 3) lie wholly within a panel's footprint: its own bottom, sides and ends do, a floor running on past the
    landing or a wall taller or longer than the panel does not."""
    top, way, side, t0, t1, l0, l1, high = foot
    p = corners[..., [0, 2]] - top[[0, 2]]
    t, lat = p @ way, p @ side
    return ((t >= t0 - BAND) & (t <= t1 + BAND) & (lat >= l0 - BAND) & (lat <= l1 + BAND) & (corners[..., 1] <= high + BAND_UP)).all(1)


def off_panel(faces: np.ndarray, w: np.ndarray, near: np.ndarray, plan: np.ndarray, feet) -> np.ndarray:
    """Of a part's corners near a panel corner (near; plan says whose), those that also belong to a face that is no part of that
    panel, one that reaches outside its footprint (a floor runs on past the landing or behind the top, a wall stands higher). Those stay where they are (the first mend moved floor,
    wall and cladding corners that only shared a place with a panel corner)."""
    bad = np.zeros(len(w), bool)
    touch = np.flatnonzero(near[faces].any(1))
    if not len(touch):
        return bad
    f = faces[touch]
    first = np.where(near[f[:, 0]], f[:, 0], np.where(near[f[:, 1]], f[:, 1], f[:, 2]))
    whose = plan[first]
    out = np.zeros(len(f), bool)
    for j in np.unique(whose):
        mine = whose == j
        out[mine] |= ~in_band(w[f[mine]], feet[j])
    bad[f[out].ravel()] = True
    return bad


def incline(strip: np.ndarray):
    """A strip's top point, downhill way in plan, distances down the run, slope and floor, or None when it is not an
    escalator's or stair's panel (its straight upper part must climb at one of SLOPES)."""
    if len(strip) < 4 or np.ptp(strip[:, 1]) < 0.5 or np.ptp(strip[:, [0, 2]], axis=0).max() > 40:
        return None
    top = strip[strip[:, 1] > strip[:, 1].max() - 0.002].mean(0)  # the middle of the top edge, so the way down is square to it
    floor = strip[:, 1].min()
    way = strip[strip[:, 1] < floor + 0.002][:, [0, 2]].mean(0) - top[[0, 2]]  # downhill, in plan
    if np.linalg.norm(way) < 0.5:
        return None
    way /= np.linalg.norm(way)
    t = (strip[:, [0, 2]] - top[[0, 2]]) @ way  # how far down the run, in plan
    far = t > 0.3
    if not far.any():
        return None
    slope = ((top[1] - strip[far, 1]) / t[far]).max()  # the true incline: the panel's straight upper part is on it
    if not any(abs(slope - s) < SLOPE_TOL for s in SLOPES):
        return None
    return top, way, t, slope, floor


def plan_for(strip: np.ndarray):
    """The mend one strip needs, as (old positions, new positions), or None when it is not a step panel or needs none."""
    found = incline(strip)
    if found is None:
        return None
    top, way, t, slope, floor = found
    at_floor = strip[:, 1] < floor + 0.002
    t_floor = (top[1] - floor) / slope  # where the true underside comes out of the floor
    bend_t = t[at_floor].min()  # the landing end of the old straight line
    if bend_t - t_floor < SMALLEST_MOVE or bend_t - t_floor > MOST_MOVE:
        return None
    true = top[1] - slope * t
    high = (t < bend_t + 0.05) & (strip[:, 1] > true + 0.003)  # the old straight stretch and its bend
    new = strip[high].copy()
    slide = true[high] < floor  # below the floor a corner slides up the run to where incline and floor meet
    new[:, 1] = np.where(slide, floor, true[high])  # above it, the corner drops onto the incline
    shift = np.outer(t[high][slide] - t_floor, way)
    new[slide, 0] -= shift[:, 0]
    new[slide, 2] -= shift[:, 1]
    return strip[high], new


def mend(path: Path, out: Path, passes: int = 3) -> int:
    """Move every bent step panel's landing bend to where the true underside meets the floor, again while a pass still finds
    some (the slope is measured from the corners, so a long run can be a few cm off after one). Returns the panels of the first pass."""
    glb = Glb(path)
    first = None
    for _ in range(passes):
        parts = glb.parts()
        world = [to_car(glb.read(p.primitive["attributes"]["POSITION"]).astype(float), p.place) for p in parts]
        plans = [(p, footprint(s)) for s in undersides(all_triangles(parts, world)) if (p := plan_for(s))]
        first = len(plans) if first is None else first
        if not plans:
            break
        tree = cKDTree(np.concatenate([o for (o, _), _ in plans]))
        new = np.concatenate([n for (_, n), _ in plans])
        whose = np.concatenate([np.full(len(o), j) for j, ((o, _), _) in enumerate(plans)])
        feet = [f for _, f in plans]
        seen = set()
        for part, w in zip(parts, world):
            if id(part.primitive) in seen:  # a mesh drawn twice would be moved twice
                continue
            seen.add(id(part.primitive))
            d, k = tree.query(w, distance_upper_bound=CORNER)
            near = np.isfinite(d)
            if not near.any():
                continue
            plan = np.zeros(len(w), int)
            plan[near] = whose[k[near]]
            moved = near & ~off_panel(part.triangles, w, near, plan, feet)
            if moved.any():
                after = w.copy()
                after[moved] = new[k[moved]]
                move_corners(glb, part, moved, after[moved])
                fill_lost(glb, part, w, after)
    glb.write(out)
    return first


def move_corners(glb: Glb, part, moved: np.ndarray, to_world: np.ndarray) -> None:
    """Put a part's moved corners at their new world positions; each touched flat face takes its new normal."""
    attr = part.primitive["attributes"]
    pos = glb.read(attr["POSITION"])
    pos[moved] = (np.linalg.inv(part.place) @ np.c_[to_world, np.ones(len(to_world))].T).T[:, :3]
    glb.note_range(attr["POSITION"], pos)
    if "NORMAL" not in attr:
        return
    nor = glb.read(attr["NORMAL"])
    for f in part.triangles[moved[part.triangles].any(1)]:
        p = pos[f].astype(float)
        fn = np.cross(p[1] - p[0], p[2] - p[0])
        if np.linalg.norm(fn) > 1e-9:
            nor[f] = fn / np.linalg.norm(fn)


UPRIGHT = 0.2  # a face whose normal's up part is smaller than this is seen from the side
PLANE = 0.02  # metres: upright faces this close to one plane are drawn together


def seen_as(tri: np.ndarray, origin: np.ndarray):
    """How each face (n, 3, 3) is seen: (group keys, 2D outline of each face in that view, the view's two axes, and for an
    upright face its plane's distance from ORIGIN, else nan)."""
    return _seen_as(tri, origin)


def _seen_as(tri: np.ndarray, origin: np.ndarray):
    """seen_as, worked out.
    An upright face is drawn in its own plane, any other from above (up) or below (down). Places are measured from ORIGIN,
    a point near the faces: a thin face's normal is a little off, and so is its plane's distance from a far origin."""
    tri = tri - origin
    n, _ = normals(tri)
    keys, flat2d, axes, offs = [], [], [], []
    for q, m in zip(tri, n):
        if abs(m[1]) < UPRIGHT and np.hypot(m[0], m[2]) > 1e-9:
            flat = np.array([m[0], 0, m[2]]) / np.hypot(m[0], m[2])
            if flat[0] < -1e-9 or (abs(flat[0]) < 1e-9 and flat[2] < 0):
                flat = -flat  # both faces of a wall are one plane
            turn = round(float(np.degrees(np.arctan2(flat[2], flat[0]))))  # one axis for the whole group, so outlines agree
            a = np.radians(turn)
            ax = np.array([[-np.sin(a), 0, np.cos(a)], [0, 1, 0]])
            offs.append(float(q.mean(0) @ flat))
            keys.append(("side", turn, round(offs[-1] / PLANE)))
        else:
            ax = np.array([[1, 0, 0], [0, 0, 1.0]])
            keys.append(("up" if m[1] > 0 else "down",))
            offs.append(np.nan)
        axes.append(ax)
        flat2d.append(q @ ax.T)
    return keys, flat2d, axes, offs


def outline(q: np.ndarray):
    """A face's 2D outline, its corners on a 0.01 mm grid: GEOS's union drops a triangle whose corners differ from its
    neighbour's only in the last digits (seen at 12th Street)."""
    from shapely import set_precision
    from shapely.geometry import Polygon
    return set_precision(Polygon(q).buffer(0), 1e-5)


LOOSE = 0.1  # metres: plane distances from one origin are this far off over a long part; the corners decide (in_plane)


def in_plane(ref: np.ndarray, tris: np.ndarray, within: float) -> np.ndarray:
    """Which of TRIS have all three corners within WITHIN metres of the plane of triangle REF."""
    n = np.cross(ref[1] - ref[0], ref[2] - ref[0])
    size = np.linalg.norm(n)
    if size < 1e-12 or not len(tris):
        return np.zeros(len(tris), bool)
    return (np.abs((tris - ref[0]) @ (n / size)) <= within).all(1)


def cover(seen: dict, key: tuple, at: float, within: float, ref: np.ndarray) -> list:
    """The outlines in SEEN that cover face REF (its corners), seen as KEY says: those whose corners all lie within WITHIN
    metres of REF's plane. SEEN holds (outline, plane distance, corners) by key. Upright faces are looked for in KEY's turn
    and the next ones (a moved face may lean a degree), drawn on KEY's axis; faces seen from above or below in KEY itself,
    so a step tread over a moved deck face does not count as that face (seen at Embarcadero)."""
    side = len(key) >= 3 and key[-3] == "side"  # the plane's number is last: (..., "side", turn, plane)
    if not side:
        rows = [r + (True,) for r in seen.get(key, [])]
    else:
        reach = int(np.ceil(LOOSE / PLANE)) + 1
        rows = [r + (t == key[-2],) for t in (key[-2] - 1, key[-2], key[-2] + 1) for d in range(-reach, reach + 1)
                for r in seen.get(key[:-2] + (t, key[-1] + d), []) if abs(r[1] - at) <= LOOSE]
    if not rows:
        return []
    ok = in_plane(ref, np.array([r[2] for r in rows]), within)
    a = np.radians(key[-2]) if side else 0.0
    ax = np.array([[-np.sin(a), 0, np.cos(a)], [0, 1, 0]])
    return [r[0] if r[3] else outline(r[2] @ ax.T) for r, keep in zip(rows, ok) if keep]  # a next turn's face, on this axis


def uncovered(q, others: list):
    """What of outline Q no outline in OTHERS covers; only those touching Q are joined, so a face costs what lies near it."""
    import shapely
    from shapely.ops import unary_union
    if not others:
        return q
    others = np.fromiter(others, dtype=object, count=len(others))
    return q.difference(unary_union(others[shapely.intersects(others, q)]))


def fill_lost(glb: Glb, part, before: np.ndarray, after: np.ndarray) -> int:
    """Where moving a part's corners (world positions BEFORE to AFTER) took surface away, as seen from the side or from above,
    put that piece of the old face back, in its old place with its old texture and light (sliding a panel's foot up the
    run cut half out of the level side panels at SFO's escalators). Faces seen from below are left: at a panel's foot they lie
    on the floor. Returns the triangles added."""
    from shapely import constrained_delaunay_triangles
    faces = part.triangles
    moved = np.linalg.norm(before - after, axis=1) > 1e-5
    hit = np.flatnonzero(moved[faces].any(1))
    if not len(hit):
        return 0
    lo, hi = before[faces[hit]].reshape(-1, 3).min(0) - 0.05, before[faces[hit]].reshape(-1, 3).max(0) + 0.05
    close = np.flatnonzero(((after[faces] >= lo) & (after[faces] <= hi)).all(2).any(1) | moved[faces].any(1))
    origin = np.round(before[faces[hit[0], 0]])  # its first corner
    old_keys, old_2d, old_axes, old_offs = seen_as(before[faces[hit]], origin)
    new_keys, new_2d, _, new_offs = seen_as(after[faces[close]], origin)
    now = {}
    for key, q, off, c in zip(new_keys, new_2d, new_offs, after[faces[close]] - origin):
        now.setdefault(key, []).append((outline(q), off, c))
    old_3d = before[faces[hit]] - origin
    was = {}
    for j, (key, q) in enumerate(zip(old_keys, old_2d)):
        if key[0] != "down":
            was.setdefault(key, []).append(j)
    named = part.primitive["attributes"]
    columns = {name: glb.read(index).astype(float) for name, index in named.items()}
    added_cols = {name: [] for name in columns}
    added_faces = []
    first = len(columns["POSITION"])
    for key, js in was.items():
        for j in js:  # each face against what now lies within 1.2 cm of its own plane
            q2, f = old_2d[j], faces[hit[j]]
            piece = uncovered(outline(q2), cover(now, key, old_offs[j], 0.012, old_3d[j]))
            if piece.area < 1e-7:
                continue
            m = np.c_[q2, np.ones(3)].T  # barycentric weights from the face's 2D outline
            for t in constrained_delaunay_triangles(piece).geoms:
                corners = np.array(t.exterior.coords)[:3]
                lam = np.linalg.solve(m, np.c_[corners, np.ones(3)].T).T.clip(0, 1)
                lam /= lam.sum(1, keepdims=True)
                tri = lam @ before[f]  # world: the 2D outlines are from ORIGIN, the weights are not
                fn = np.cross(before[f][1] - before[f][0], before[f][2] - before[f][0])
                order = [0, 1, 2] if np.cross(tri[1] - tri[0], tri[2] - tri[0]) @ fn >= 0 else [0, 2, 1]
                for name, col in columns.items():
                    value = tri if name == "POSITION" else lam @ col[f]
                    if name == "NORMAL":
                        value = np.tile(fn / np.linalg.norm(fn), (3, 1))
                    added_cols[name].append(value[order])
                added_faces.append(first + 3 * len(added_faces) + np.arange(3))
    if not added_faces:
        return 0
    for name, index in named.items():
        old_col = glb.read(index)
        extra = np.concatenate(added_cols[name])
        if name == "POSITION":
            extra = (np.linalg.inv(part.place) @ np.c_[extra, np.ones(len(extra))].T).T[:, :3]
        named[name] = glb.add(index, np.concatenate([old_col, extra.astype(old_col.dtype)]), 34962)
    tri = np.concatenate([faces, np.array(added_faces)]).astype("u4").reshape(-1, 1)
    part.primitive["indices"] = glb.add(part.primitive["indices"], tri, 34963)
    return len(added_faces)


def wrongly_moved(before: Path, after: Path):
    """For each part of two copies of one model (BEFORE a mend and AFTER it): its material, its corners before and after, and
    which of them moved although they are no part of a step panel (see off_panel), judged on BEFORE's panels."""
    _, pb, wb = load(before)
    _, pa, wa = load(after)
    if [p.material for p in pb] != [p.material for p in pa] or any(len(x) > len(y) for x, y in zip(wb, wa)):
        raise SystemExit(f"{after.name} is not {before.name} with moved corners")
    wa = [a[:len(b)] for b, a in zip(wb, wa)]  # corners a mend added (fill_lost) come after the old ones
    panels = step_panels(pb, wb)
    return [(p.material, b, a, off_step_panel(p.triangles, b, np.linalg.norm(b - a, axis=1) > 1e-4, panels))
            for p, b, a in zip(pb, wb, wa)]


def step_panels(parts, world):
    """The step-slope strips of a model as (tree of their corners, strip of each corner, footprints), or None."""
    strips = [s for s in undersides(all_triangles(parts, world)) if incline(s) is not None]
    if not strips:
        return None
    return cKDTree(np.concatenate(strips)), np.concatenate([np.full(len(s), j) for j, s in enumerate(strips)]), [footprint(s) for s in strips]


def off_step_panel(faces, w, which, panels):
    """Which of the corners WHICH (at positions W) are no part of a step panel, judged against the nearest strip."""
    if panels is None or not which.any():
        return np.zeros(len(w), bool) if panels is not None else which.copy()
    tree, whose, feet = panels
    plan = np.zeros(len(w), int)
    plan[which] = whose[tree.query(w[which])[1]]
    return which & off_panel(faces, w, which, plan, feet)


def audit(before: Path, after: Path) -> int:
    """Lists every corner that moved between BEFORE and AFTER although it is no part of a step panel. Returns how many."""
    rows = {}
    for material, b, a, moved in wrongly_moved(before, after):
        if moved.any():
            d = np.linalg.norm(b[moved] - a[moved], axis=1)
            n, far, at = rows.get(material, (0, 0.0, None))
            rows[material] = (n + int(moved.sum()), max(far, d.max()), b[moved][d.argmax()] if d.max() >= far else at)
    for material, (n, far, at) in sorted(rows.items()):
        print(f"{after.name}: {material}: {n} corners moved, up to {far * 1000:.0f} mm, at {np.round(at, 2).tolist()}")
    total = sum(n for n, _, _ in rows.values())
    print(f"{after.name}: {total} corners moved that are no part of a step panel")
    return total


def put_back(undo: Path, mended: Path, live: Path, out: Path, everything: bool = False) -> tuple[int, int]:
    """Puts every corner a mend moved although it is no part of a step panel back where UNDO had it, in the LIVE file as it is now,
    so whatever else was changed since stays. A live part still exactly as the mend left it is mended by corner number; any other
    is matched by material and the place the mend left the corner. Returns (corners put back, wrong places not found in LIVE)."""
    if everything:  # every corner the mend moved, panel or not: back to the clean base, before mending once more
        _, pb, wb = load(undo)
        _, pa, wa = load(mended)
        found = [(p.material, b, a, np.linalg.norm(b - a, axis=1) > 1e-4) for p, b, a in zip(pb, wb, wa)]
    else:
        found = wrongly_moved(undo, mended)
    parts = [(m, b, a, mv) for m, b, a, mv in found if mv.any()]
    _, pu, wu = load(undo)
    panels = step_panels(pu, wu)
    glb = Glb(live)
    found = [np.zeros(len(mv), bool) for *_, mv in parts]
    count = 0
    for part in glb.parts():
        w = to_car(glb.read(part.primitive["attributes"]["POSITION"]).astype(float), part.place)
        same = [n for n, (m, _, a, _) in enumerate(parts) if m == part.material and len(a) == len(w) and np.abs(a - w).max() < 1e-4]
        if same:
            n = same[0]
            hit, was = parts[n][3], parts[n][1]
            found[n] |= hit
        else:  # changed since: by place. A step panel's own corner can sit where a wall corner of its material was moved to: it stays
            mine = [n for n, (m, *_) in enumerate(parts) if m == part.material]
            if not mine:
                continue
            was = np.concatenate([parts[n][1][parts[n][3]] for n in mine])
            now = np.concatenate([parts[n][2][parts[n][3]] for n in mine])
            d, k = cKDTree(now).query(w, distance_upper_bound=5e-4)
            hit = np.isfinite(d)
            if not hit.any():
                continue
            back = w.copy()
            back[hit] = was[k[hit]]
            if not everything:
                hit = off_step_panel(part.triangles, back, hit, panels)
            was = back
            if hit.any():
                got = np.isfinite(cKDTree(w[hit]).query(now, distance_upper_bound=5e-4)[0])
                for n in mine:
                    c = int(parts[n][3].sum())
                    found[n][np.flatnonzero(parts[n][3])] |= got[:c]
                    got = got[c:]
        if hit.any():
            move_corners(glb, part, hit, was[hit])
            count += int(hit.sum())
    glb.write(out)
    missing = sum(int((mv & ~f).sum()) for (*_, mv), f in zip(parts, found))
    return count, missing


def report(path: Path) -> int:
    _, parts, world = load(path)
    plans = [p for p in map(plan_for, undersides(all_triangles(parts, world))) if p]
    for o, n in plans:
        print(f"{path.name}: panel bend at {np.round(o[0], 2).tolist()} needs moving {np.linalg.norm(n[0] - o[0]):.2f} m")
    print(f"{path.name}: {len(plans)} step panels run above their incline at the foot")
    return int(bool(plans))


def made_up(fixed: bool, folder: Path) -> Path:
    """An escalator's soffit as the old builder drew it (or the new one), 1 m wide, with one step riser over it, as a small glb."""
    import json
    import struct
    sl, f = SLOPES[0], -0.02
    line = lambda x: max(0.0, x - 1.6) * sl
    run = 1.6 + 6.0 / sl
    xs = [0.0, 1.6, (run + 1.6) / 2, run]
    if fixed:
        xs.insert(2, 1.6 + 0.73 / sl)
    under = [(x, max(line(x) - 0.75, f)) for x in xs]
    over = [(x, max(line(x) - 0.65, u)) for x, (_, u) in zip(xs, under)]
    tris = []
    for (x0, u0), (x1, u1) in zip(under, under[1:]):  # the bottom, facing down
        tris += [[(x0, u0, 0), (x1, u1, 0), (x0, u0, 1)], [(x1, u1, 0), (x1, u1, 1), (x0, u0, 1)]]
    for (x0, u0), (x1, u1) in zip(over, over[1:]):  # the top, facing up
        tris += [[(x0, u0, 0), (x0, u0, 1), (x1, u1, 0)], [(x1, u1, 0), (x0, u0, 1), (x1, u1, 1)]]
    x = 2.0  # a step riser standing from line - 0.1, across the lane: its foot is 2.4 cm under the old panel
    tris += [[(x, line(x) - 0.1, 0.2), (x, line(x) + 0.23, 0.2), (x, line(x) - 0.1, 0.8)],
             [(x, line(x) + 0.23, 0.2), (x, line(x) + 0.23, 0.8), (x, line(x) - 0.1, 0.8)]]
    pos = np.array(tris, np.float32).reshape(-1, 3)
    idx = np.arange(len(pos), dtype=np.uint32)
    body = pos.tobytes() + idx.tobytes()
    doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
           "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]}], "materials": [{"name": "side"}],
           "buffers": [{"byteLength": len(body)}],
           "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": pos.nbytes}, {"buffer": 0, "byteOffset": pos.nbytes, "byteLength": idx.nbytes}],
           "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(pos), "type": "VEC3", "min": pos.min(0).tolist(), "max": pos.max(0).tolist()},
                         {"bufferView": 1, "componentType": 5125, "count": len(idx), "type": "SCALAR"}]}
    text = json.dumps(doc).encode()
    text += b" " * (-len(text) % 4)
    out = folder / f"made_up_{fixed}.glb"
    out.write_bytes(struct.pack("<IIIII", 0x46546C67, 2, 28 + len(text) + len(body), len(text), 0x4E4F534A) + text
                    + struct.pack("<II", len(body), 0x004E4942) + body)
    return out


def needs_mend(path: Path) -> bool:
    _, parts, world = load(path)
    return any(map(plan_for, undersides(all_triangles(parts, world))))


def self_test() -> None:
    import tempfile
    folder = Path(tempfile.mkdtemp())
    old, new = made_up(False, folder), made_up(True, folder)
    assert needs_mend(old), "the old panel, which a step shows under, was not found"
    assert not needs_mend(new), "the builder's new panel was found"
    mended = folder / "mended.glb"
    assert mend(old, mended) == 1
    assert not needs_mend(mended), "the mend left the panel above its incline"
    _, parts, world = load(mended)
    step = all_triangles(parts, world)[-2:]
    panel = [p for p in undersides(all_triangles(parts, world)) if incline(p)][0]
    top, way, _, slope, _ = incline(panel)
    t = (step[..., [0, 2]] - top[[0, 2]]) @ way
    assert (step[..., 1] >= top[1] - slope * t - 0.75 - 1e-3).all(), "the step still reaches below the mended panel"
    print("check_step_soffits: self test passed")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--test"]:
        self_test()
    elif args[:1] == ["--audit"] and len(args) == 3:
        sys.exit(int(bool(audit(Path(args[1]), Path(args[2])))))
    elif args[:1] in (["--put-back"], ["--restore"]) and len(args) == 5:
        back, lost = put_back(*map(Path, args[1:]), everything=args[0] == "--restore")
        print(f"{back} corners put back into {Path(args[4]).name}; {lost} wrongly moved places not found in the live file")
    elif args[:1] == ["--mend"] and len(args) == 3:
        print(f"{mend(Path(args[1]), Path(args[2]))} panels mended into {args[2]}")
    elif args and not any(a.startswith("--") for a in args):
        sys.exit(max(report(Path(a)) for a in args))
    else:
        sys.exit(__doc__)
