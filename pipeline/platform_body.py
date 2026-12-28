"""platform_body.py : a solid concrete body under every platform floor, down to the trackbed.

Platform floors were thin slabs over open space: a camera at floor height looked under them, at the ground, the halls and the
lamps below. Real platforms are solid to the trackbed. This adds one node,
"platform_body", to a finished station model: boxes under the floor's own footprint (stair wells stay open), from just under the
floor down to the trackbed, or down to the top of a hall's ceiling where one lies under the platform. Every face is there both ways
round, so the body is solid whether it is seen from outside or from a camera that got inside it.

The track side has the finish cab rides show: a concrete lip under the edge, and under that the face set back
into a dark recess, BART's crawl space under the platform edge (bart.gov/node/11494: "a crawl area underneath the train
platform"; CPUC General Order 143-B asks light rail for a refuge 30 in high and 30 in deep). The faces carry
data/stations/shared/tex_proc/platform_face.jpg (blender/proc_shared.py): cast concrete in bays, runs from the coping,
grime and brake dust toward the ballast. The recess and the lip's underside are shaded darker through the points' colours.

Run it after a station is built and fitted, before place_dressing.py and people_floors.py (they read the same model):
    tools/lidar/.venv/bin/python pipeline/platform_body.py NAME [IN.glb OUT.glb]
With one argument it rewrites the live model. A body the model has already is taken out and built again.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.ndimage import binary_closing, label

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT / "data/stations/platform_fit"))
from glb import Model, turned  # noqa: E402
from people_benches import PEOPLE, line_points, model_of, to_track, triangles  # noqa: E402
from people_floors import CELL, LOWER, LOWER_EDGE, LOWER_REACH, LOWER_TOP, listed, samples, surfaces  # noqa: E402

import platform_core  # noqa: E402

NODE, MATERIAL, IMAGE = "platform_body", "stn_platform_body", "platform_face"
FACE = ROOT / "data/stations/shared/tex_proc/platform_face.jpg"
CORE_NODE, CORE_MATERIAL, CORE_IMAGE = "platform_core", "stn_platform_core", "end_core"  # Past an underground island's ends
CORE = ROOT / "data/stations/shared/tex_proc/end_core.jpg"
CORE_M = 4.0  # the core's picture covers 4 m square, wrapping both ways (blender/proc_shared.py)
CORE_SHADE = ((-0.45, 0.45), (3.0, 0.85))  # the core's points' colours, darker toward the trackbed: (height over the rail, shade)
FACE_M, FACE_TOP_U = (4.0, 2.0), 1.3  # what the picture covers: blender/proc_shared.py
LIP_M = 0.30  # the lip under the platform edge reaches this far under the floor's top (ASSUMED, from the cab stills)
RECESS_M = 0.60  # and the face under it is set back this far: the crawl space (CPUC GO 143-B's 30 in, rounded down)
RECESS_FLOOR_M = 0.3  # the recess has a floor this thick at the body's foot: on an aerial deck nothing else closes it
MIN_RECESS_HIGH_M = 0.3  # a recess lower than this is left out: the body is solid to the lip there
SHADE = {"face": 1.0, "soffit": 0.22, "recess": 0.30}  # the points' colours: the recess sees little of the station's light
SLICE_M = 2.0  # boxes this long along the track, so that they follow a curve to within about a centimetre
UNDER_TOP_M = 0.12  # the body's top lies this far under the floor, inside the slab, so it never shows through it
INSET_M = 0.05  # and this far back from the platform edge, behind the edge's own face, clear of the trains
TRACKBED_U = -0.45  # the body's foot over the rail's top: where the builders' platform faces end, at the ballast's foot
FOOT_CLEAR_M = 0.01  # the foot stands this far over the trackbed, whose top lies at TRACKBED_U: the two in one plane flicker
DEEPEST_U = -3.5  # a hall's ceiling under the floor (Richmond), no deeper than this, is where the body stops instead
FLOOR_BAND = (-0.2, 0.2)  # heights over the floor that count as the floor itself (people_floors.walkable)
MIN_WIDTH_M = 0.4
UNLISTED = (1.66, 16.0)  # edge and reach for a station platforms_red.json has no platform for: BART's 1.66 m edge (station_open.py)
TOP_GUESS = 0.8  # and the floor's height is read off the model then, between this and this plus 1.9 m over the rail


def model_name(name: str) -> str:
    return name[: -len(LOWER)] if name.endswith(LOWER) else name


def track_of(name: str) -> tuple[dict, np.ndarray, float | None, float, float]:
    """The station's centreline row, its line, and its platform's floor top (None: read it off the model), edge and far side."""
    if name.endswith(LOWER):
        route = "centerline_red_toward_millbrae"
        st = next(s for s in json.loads((ROOT / f"assets/sf/{route}.json").read_text())["stations"] if s["name"] == model_name(name))
        return st, line_points(route), LOWER_TOP, LOWER_EDGE, LOWER_REACH
    st = listed()[name]
    line = line_points("centerline_red_millbrae" if name == "Millbrae" else "centerline_red")
    p = json.loads((PEOPLE / "platforms_red.json").read_text())["stations"][name].get("platform")
    if not p:
        return st, line, None, *UNLISTED
    far = 2 * p["centre"] - p["edge"] if p["kind"] == "island" else p["centre"] + 3
    return st, line, p["top"], p["edge"], far


def footprint(name: str, st: dict, line: np.ndarray, top: float | None, edge: float, far: float) -> tuple[np.ndarray, np.ndarray, float]:
    """10 cm cells (s, l) of the floor that reaches the platform edge, out to the far side; the corner of the first one; the floor's top."""
    guess = TOP_GUESS if top is None else top
    grid, low, _ = surfaces(model_name(name), st, line, guess, far)  # heights in grid and low[2] are over `guess`
    l = low[1] + (np.arange(grid.shape[1]) + 0.5) * CELL
    if top is None:  # the height with the most surface just behind the edge
        near = (l > edge + 0.2) & (l < edge + 1.5)
        top = guess + low[2] + (int(np.argmax(grid[:, near].sum((0, 1)))) + 0.5) * CELL
    at = lambda h: int(round((h + top - guess - low[2]) / CELL))  # noqa: E731  (h over the floor's top)
    floor = binary_closing(grid[..., max(0, at(FLOOR_BAND[0])):at(FLOOR_BAND[1])].any(2), np.ones((3, 3)))
    floor &= (l > edge + INSET_M) & (l < far - INSET_M)
    parts, _ = label(floor)
    edge_row = (l > edge + INSET_M) & (l < edge + 0.6)
    touching = np.unique(parts[:, edge_row][parts[:, edge_row] > 0])
    return np.isin(parts, touching), low[:2], top


def ceilings(name: str, st: dict, line: np.ndarray, low: np.ndarray, shape: tuple) -> np.ndarray:
    """For each 10 cm cell, the highest surface under the trackbed's level and over DEEPEST_U (over the rail), or -inf."""
    tris = triangles(model_of(model_name(name)))
    flat = tris[..., [0, 2]]
    close = ((line[:, [1, 3]] > flat.min((0, 1)) - 50) & (line[:, [1, 3]] < flat.max((0, 1)) + 50)).all(1)
    here = to_track(tris.reshape(-1, 3), line[close]).reshape(-1, 3, 3)
    if st.get("platform_side") == "right":
        here[..., 1] *= -1
    high = low + np.array(shape) * CELL
    keep = (here[..., 2].min(1) < TRACKBED_U) & (here[..., 2].max(1) > DEEPEST_U)
    keep &= (here[..., :2].max(1) > low).all(1) & (here[..., :2].min(1) < high).all(1)
    best = np.full(shape, -np.inf)
    for points in samples(here[keep]):
        points = points[(points[:, 2] < TRACKBED_U) & (points[:, 2] > DEEPEST_U)]
        cell = np.floor((points[:, :2] - low) / CELL).astype(int)
        ok = ((cell >= 0) & (cell < shape)).all(1)
        np.maximum.at(best, tuple(cell[ok].T), points[ok, 2])
    return best


def boxes(floor: np.ndarray, low: np.ndarray, below: np.ndarray, top: float) -> list[tuple]:
    """(s0, s1, l0, l1, u0, u1) boxes: in each slice along s, every run of l that is floor all along the slice."""
    step, found = int(round(SLICE_M / CELL)), []
    for i in range(0, floor.shape[0], step):
        full = floor[i:i + step].all(0)
        edges = np.flatnonzero(np.diff(np.r_[0, full.astype(int), 0]))
        for a, b in zip(edges[::2], edges[1::2]):
            if (b - a) * CELL < MIN_WIDTH_M:
                continue
            deep = below[i:i + step, a:b]
            # a hall's ceiling under all of it: down to the top of that, never past it into the room below (the lowest
            # surface found under 12th Street's upper platform was the lower level's fittings, and the body hung into it)
            foot = deep.max() + 0.02 if np.isfinite(deep).all() else TRACKBED_U + FOOT_CLEAR_M
            s0, s1 = low[0] + i * CELL, low[0] + min(i + step, floor.shape[0]) * CELL
            found.append((s0, s1, low[1] + a * CELL, low[1] + b * CELL, foot, top - UNDER_TOP_M))
    return found


def recessed(found: list[tuple], top: float, edge: float, far: float) -> list[tuple]:
    """Each box that reaches a platform edge as a lip under the floor and, under that, a body set back by RECESS_M: (box, shades),
    shades for the box's six sides in solid()'s order (s low, s high, l low, l high, u low, u high)."""
    lip_foot, out = top - LIP_M, []
    for s0, s1, l0, l1, u0, u1 in found:
        # the 10 cm cells' outer sides can reach the edges' own planes: kept INSET_M back, or the two faces flicker (as at
        # North Berkeley's far edge at l 10.204 and Colma's at 9.0, both under the body's last cell side). A side away from the
        # edges borders an opening such as a stairwell, whose wall marks the cell in front of it as floor: a cell and 2 cm back
        # from it (38 m2 of MacArthur's stucco well walls)
        l0 = max(l0, edge + INSET_M) if l0 < edge + 0.3 else l0 + CELL + 0.02
        l1 = min(l1, far - INSET_M) if l1 > far - 0.3 else l1 - CELL - 0.02
        if l1 - l0 < CELL:
            continue
        near, back = l0 < edge + 0.3, l1 > far - 0.3  # the edge itself, and an island's other edge
        if not (near or back) or lip_foot - u0 < MIN_RECESS_HIGH_M or l1 - l0 < 2 * RECESS_M + MIN_WIDTH_M:
            out.append(((s0, s1, l0, l1, u0, u1), ("face",) * 6))
            continue
        soffit = ("face",) * 4 + ("soffit", "face")
        out.append(((s0, s1, l0, l1, lip_foot, u1), soffit))
        inner = (l0 + RECESS_M * near, l1 - RECESS_M * back)
        out.append(((s0, s1, *inner, u0, lip_foot), ("recess",) * 6))
        for a, b in [(l0, inner[0])] * int(near) + [(inner[1], l1)] * int(back):  # the recess's floor, under the lip
            out.append(((s0, s1, a, b, u0 - RECESS_FLOOR_M, u0), ("recess",) * 6))
    return out


def island(name: str) -> bool:
    """Whether the platform has a track on both sides (platforms_red.json); a lower level is taken as one-sided."""
    if name.endswith(LOWER):
        return False
    p = json.loads((PEOPLE / "platforms_red.json").read_text())["stations"][name].get("platform") or {}
    return p.get("kind") == "island"


def open_recess(m: Model, name: str, st: dict, line: np.ndarray, top: float, edges: list[tuple[float, int]]) -> int:
    """Cuts the builders' own platform faces back to the lip, so that the recess under it shows: their faces that look at a track
    within 15 cm of an edge lose the triangles wholly under the lip, and the points of the rest that lie under it rise to it.
    edges: (l, +1 when the face looks toward larger l). Says how many triangles were taken out."""
    lip, sign, cut = top - LIP_M, -1 if st.get("platform_side") == "right" else 1, 0
    cx, cz = (np.interp(st["s_center"], line[:, 0], line[:, k]) for k in (1, 3))
    for part in m.parts:
        if part.node == NODE:
            continue
        w = m.world(part)
        if not ((np.abs(w[:, 0] - cx) < 400) & (np.abs(w[:, 2] - cz) < 400)).any():
            continue
        t = to_track(w, line)
        ahead = to_track(w + m.normals(part) * 0.01, line)
        t[:, 1] *= sign
        looks = (ahead[:, 1] * sign - t[:, 1]) / 0.01
        inside = (t[:, 0] > st["s_platform_start"] - 2) & (t[:, 0] < st["s_platform_end"] + 2) & (t[:, 2] < top + 0.05)  # up to the floor: tops and the coping look up, not at the track
        face = np.zeros(len(t), bool)
        for l, way in edges:
            face |= inside & (way * looks > 0.7) & (np.abs(t[:, 1] - l - 0.05) < 0.10)
        tris = part.faces
        whole = face[tris].all(1)
        if not whole.any():
            continue
        under = t[:, 2] < lip - 0.005
        drop = whole & under[tris].all(1)
        # a point rises only when every triangle it is in is part of such a face
        others = np.zeros(len(t), bool)
        others[tris[~whole].ravel()] = True
        rise = under & face & ~others
        if rise.any():
            moved = w.copy()
            moved[rise, 1] += lip - t[rise, 2]
            m.put(part.position, m.back(part, moved))
        if drop.any():
            m.put(part.corners, tris[~drop].reshape(-1, 1))
            cut += int(drop.sum())
    m.parts = [m.part(n, q) for n in m.json["nodes"] if "mesh" in n for q in m.json["meshes"][n["mesh"]]["primitives"]]  # new faces
    return cut


def slid(values: np.ndarray, tris: np.ndarray, before: np.ndarray, after: np.ndarray, move: np.ndarray) -> np.ndarray:
    """What the points' numbers (the place in a picture, say) are where the points move to: read off the flat triangles they had, so a
    picture stays where it was on the floor. before and after: the points in plan.: without this the floor before an end wall showed
    the light, black, of the floor under the room behind it."""
    out = values.astype(float).copy()
    for v in np.flatnonzero(move):
        mine = tris[(tris == v).any(1)]
        a, b, c = (before[mine[:, k]] for k in range(3))
        area = (b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]
        k = np.abs(area).argmax() if len(mine) else 0
        if not len(mine) or abs(area[k]) < 1e-6:
            continue
        shares = np.linalg.solve(np.c_[before[mine[k]], np.ones(3)].T, np.r_[after[v], 1.0])
        out[v] = shares @ values[mine[k]].astype(float)
    return out


def trim_floor(m: Model, name: str, path: Path) -> int:
    """Cuts the platform floor back to each end wall (the brick floor reached through the wall at the island's end):
    floor points within platform_core.TRIM_BEHIND_M behind a wall's face, where across the island the wall stands, move
    back onto the face, and triangles wholly behind it go. Only points whose triangles all lie in the floor band move, so
    the foot of a wall or a pillar there stays. Says how many points moved."""
    found, top = platform_core.walls(name, path)
    if not found:
        return 0
    line = line_points(platform_core.LINE)
    reach = (min(s for s, _, _ in found) - 50, max(s for s, _, _ in found) + 50)
    line = line[(line[:, 0] > reach[0] - 300) & (line[:, 0] < reach[1] + 300)]
    centre = np.array([np.interp(sum(reach) / 2, line[:, 0], line[:, k]) for k in (1, 3)])
    moved_count = 0
    for part in m.parts:
        if part.node in (NODE, CORE_NODE):
            continue
        w = m.world(part)
        if not (np.hypot(w[:, 0] - centre[0], w[:, 2] - centre[1]) < 300).any():
            continue
        t = to_track(w, line)
        floor = np.abs(t[:, 2] - top) < 0.06
        if not floor.any():
            continue
        move = np.zeros(len(t), bool)
        to_s = t[:, 0].copy()
        for wall, way, runs in found:
            behind = floor & (way * (t[:, 0] - wall) > 0.02) & (way * (t[:, 0] - wall) < platform_core.TRIM_BEHIND_M)
            under = np.any([(t[:, 1] >= a) & (t[:, 1] <= b) for a, b in runs], axis=0) if runs else False
            lip = way * (t[:, 0] - wall) < platform_core.LIP_M  # a lip just past the wall's plane goes across the island
            behind &= under | lip
            move |= behind
            to_s[behind] = wall
        tris = part.faces
        thin = floor[tris].all(1)  # the floor's own triangles, a sill tile's thin edges among them, lie wholly in the floor band
        others = np.zeros(len(t), bool)
        others[tris[~thin].ravel()] = True
        move &= ~others  # a wall's or a pillar's foot stays where it is
        if not move.any():
            continue
        gone = move[tris].all(1)
        moved = w.copy()
        moved[move] = world(line, to_s[move], t[move, 1], t[move, 2], None)
        for field, i in part.fields.items():
            if field.startswith("TEXCOORD"):
                m.put(i, slid(m.read(i), tris, w[:, [0, 2]], moved[:, [0, 2]], move))
        m.put(part.position, m.back(part, moved))
        if gone.any():
            m.put(part.corners, tris[~gone].reshape(-1, 1))
        moved_count += int(move.sum())
    m.parts = [m.part(n, q) for n in m.json["nodes"] if "mesh" in n for q in m.json["meshes"][n["mesh"]]["primitives"]]
    return moved_count


def world(line: np.ndarray, s: np.ndarray, l: np.ndarray, u: np.ndarray, side: str | None) -> np.ndarray:
    """Track frame (s, l, u) back to the world: the inverse of people_benches.to_track."""
    l = -l if side == "right" else l
    x, y, z = (np.interp(s, line[:, 0], line[:, k]) for k in (1, 2, 3))
    j = np.clip(np.searchsorted(line[:, 0], s), 1, len(line) - 1)
    ahead = line[j][:, [1, 3]] - line[j - 1][:, [1, 3]]
    ahead /= np.linalg.norm(ahead, axis=1)[:, None]
    return np.stack([x + l * ahead[:, 1], y + u, z - l * ahead[:, 0]], 1)


def solid(found: list[tuple], line: np.ndarray, side: str | None) -> dict[str, np.ndarray]:
    """Every box's six sides as quads, each both ways round: points, normals, picture coordinates, colours and triangles."""
    b = np.array([box for box, _ in found])
    corner = np.array([[i, j, k] for i in (0, 1) for j in (0, 1) for k in (0, 1)])  # s, l, u: low or high
    s, l, u = b[:, [0, 1]][:, corner[:, 0]], b[:, [2, 3]][:, corner[:, 1]], b[:, [4, 5]][:, corner[:, 2]]
    points = world(line, s.ravel(), l.ravel(), u.ravel(), side).reshape(len(b), 8, 3)
    sides = np.array([[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]])
    s = s - np.floor(s.min() / FACE_M[0]) * FACE_M[0]  # small numbers, so the picture lines up to the texel in 32-bit floats
    down = (FACE_TOP_U - u) / FACE_M[1]
    uv = np.empty((len(b), 6, 4, 2))
    for k, quad in enumerate(sides):
        along = l[:, quad] if k < 2 else s[:, quad]  # the ends run across the track, the sides along it
        uv[:, k] = np.stack([along / FACE_M[0], down[:, quad] if k < 4 else np.full((len(b), 4), 0.3)], -1)
    shade = np.array([[SHADE[x] for x in shades] for _, shades in found])  # (boxes, 6)
    quads = points[:, sides].reshape(-1, 4, 3)
    quads = np.concatenate([quads, quads[:, ::-1]])
    uv = np.concatenate([uv.reshape(-1, 4, 2), uv.reshape(-1, 4, 2)[:, ::-1]])
    shade = np.tile(shade.ravel(), 2)
    normal = np.cross(quads[:, 1] - quads[:, 0], quads[:, 3] - quads[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-9)[:, None]
    tris = (np.arange(len(quads))[:, None] * 4 + np.array([0, 1, 2, 0, 2, 3])).reshape(-1, 3)
    return {"points": quads.reshape(-1, 3), "normals": np.repeat(normal, 4, axis=0), "uv": uv.reshape(-1, 2),
            "colours": np.repeat(shade, 4)[:, None].repeat(3, 1), "tris": tris}


def core_solid(found: list[tuple], line: np.ndarray) -> dict[str, np.ndarray]:
    """The core's boxes (platform_core.cores(), in the northbound track's frame) as solid()'s arrays: every side both ways
    round, the picture in metres over CORE_M on each, and the points shaded darker toward the trackbed."""
    b = np.array(found)
    corner = np.array([[i, j, k] for i in (0, 1) for j in (0, 1) for k in (0, 1)])
    s, l, u = b[:, [0, 1]][:, corner[:, 0]], b[:, [2, 3]][:, corner[:, 1]], b[:, [4, 5]][:, corner[:, 2]]
    points = world(line, s.ravel(), l.ravel(), u.ravel(), None).reshape(len(b), 8, 3)
    sides = np.array([[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]])
    s = s - np.floor(s.min() / CORE_M) * CORE_M  # small numbers, as solid()
    uv = np.empty((len(b), 6, 4, 2))
    for k, quad in enumerate(sides):  # ends across the track, sides along it, top and foot flat
        across, up = (l, u) if k < 2 else (s, u) if k < 4 else (s, l)
        uv[:, k] = np.stack([across[:, quad], up[:, quad]], -1) / CORE_M
    (u0, c0), (u1, c1) = CORE_SHADE
    shade = np.interp(u[:, sides].reshape(-1, 4), [u0, u1], [c0, c1])
    quads = points[:, sides].reshape(-1, 4, 3)
    quads = np.concatenate([quads, quads[:, ::-1]])
    uv = np.concatenate([uv.reshape(-1, 4, 2), uv.reshape(-1, 4, 2)[:, ::-1]])
    shade = np.concatenate([shade, shade[:, ::-1]])
    normal = np.cross(quads[:, 1] - quads[:, 0], quads[:, 3] - quads[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-9)[:, None]
    tris = (np.arange(len(quads))[:, None] * 4 + np.array([0, 1, 2, 0, 2, 3])).reshape(-1, 3)
    return {"points": quads.reshape(-1, 3), "normals": np.repeat(normal, 4, axis=0), "uv": uv.reshape(-1, 2),
            "colours": shade.reshape(-1, 1).repeat(3, 1), "tris": tris}


def add_material(m: Model, picture: Path = FACE, image: str = IMAGE, material: str = MATERIAL, wrap_t: int = 33071) -> int:
    """A material of ours, with its picture stored in the model: its index in the materials. The face's picture repeats
    along the track and stops at its top and foot (wrap_t 33071); the core's repeats both ways (10497)."""
    js = m.json
    js["bufferViews"].append({"buffer": 0, "byteLength": 0})
    m.blocks.append(picture.read_bytes())
    js.setdefault("samplers", []).append({"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": wrap_t})
    js.setdefault("images", []).append({"name": image, "bufferView": len(js["bufferViews"]) - 1, "mimeType": "image/jpeg"})
    js.setdefault("textures", []).append({"sampler": len(js["samplers"]) - 1, "source": len(js["images"]) - 1})
    js["materials"].append({"name": material, "pbrMetallicRoughness": {
        "baseColorTexture": {"index": len(js["textures"]) - 1}, "metallicFactor": 0, "roughnessFactor": 0.95}})
    return len(js["materials"]) - 1


def strip(m: Model, which: tuple[str, ...] = (NODE, CORE_NODE)) -> bool:
    """Takes out a body and a core this script added before (or only the one named), so that they can be built again. Other
    scripts may have added pieces after them since, so whatever comes later is numbered down to close the gaps."""
    js = m.json
    ours = {NODE: (MATERIAL, IMAGE), CORE_NODE: (CORE_MATERIAL, CORE_IMAGE)}
    nodes = [i for i, n in enumerate(js["nodes"]) if n.get("name") in which]
    if not nodes:
        return False
    meshes = [js["nodes"][i]["mesh"] for i in nodes]
    accessors = {a for k in meshes for p in js["meshes"][k]["primitives"] for a in [*p["attributes"].values(), p["indices"]]}
    images = {i for i, x in enumerate(js.get("images", [])) if x.get("name") in {ours[w][1] for w in which}}
    views = {js["accessors"][a]["bufferView"] for a in accessors} | {js["images"][i]["bufferView"] for i in images}
    materials = {i for i, x in enumerate(js["materials"]) if x["name"] in {ours[w][0] for w in which}}
    textures = {k for k, x in enumerate(js.get("textures", [])) if x["source"] in images}
    samplers = {js["textures"][k]["sampler"] for k in textures} - {x["sampler"] for k, x in enumerate(js.get("textures", [])) if k not in textures}
    gone = {"nodes": set(nodes), "meshes": set(meshes), "accessors": accessors, "bufferViews": views, "materials": materials,
            "images": images, "textures": textures, "samplers": samplers}
    new = {key: {i: i - sum(g < i for g in found) for i in range(len(js.get(key, []))) if i not in found} for key, found in gone.items()}

    def to(key: str, i: int) -> int:
        assert i in new[key], f"{m.name}: {key} {i} is ours but something else still uses it"
        return new[key][i]

    def textures_in(x: object) -> None:  # a material's pictures sit at any depth: baseColorTexture, normalTexture, extensions
        for k, v in (x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list) else ()):
            if isinstance(k, str) and k.endswith("Texture") and isinstance(v, dict):
                v["index"] = to("textures", v["index"])
            textures_in(v)

    m.blocks = [b for i, b in enumerate(m.blocks) if i not in views]
    for key, found in gone.items():
        if key in js:
            js[key] = [x for i, x in enumerate(js[key]) if i not in found]
    for scene in js["scenes"]:
        scene["nodes"] = [to("nodes", n) for n in scene["nodes"] if n not in gone["nodes"]]
    for n in js["nodes"]:
        if "mesh" in n:
            n["mesh"] = to("meshes", n["mesh"])
    for mesh in js["meshes"]:
        for p in mesh["primitives"]:
            p["attributes"] = {k: to("accessors", a) for k, a in p["attributes"].items()}
            p["indices"], p["material"] = to("accessors", p["indices"]), to("materials", p["material"])
    for a in js["accessors"]:
        a["bufferView"] = to("bufferViews", a["bufferView"])
    for x in js.get("images", []):
        x["bufferView"] = to("bufferViews", x["bufferView"])
    for x in js.get("textures", []):
        x["source"], x["sampler"] = to("images", x["source"]), to("samplers", x["sampler"])
    textures_in(js["materials"])
    m.parts = [m.part(n, p) for n in js["nodes"] if "mesh" in n for p in js["meshes"][n["mesh"]]["primitives"]]
    return True


def add_node(m: Model, made: dict[str, np.ndarray], material: int, s0: float | None, s1: float, name: str = NODE) -> None:
    """The body as a node of its own, placed like the model's first node so that its numbers stay small."""
    js = m.json
    first = next(n for n in js["nodes"] if "mesh" in n)
    shift, turn = first.get("translation", [0, 0, 0]), first.get("rotation", [0, 0, 0, 1])
    back = [-turn[0], -turn[1], -turn[2], turn[3]]

    def accessor(values: np.ndarray, kind: str, component: int, target: int) -> int:
        js["bufferViews"].append({"buffer": 0, "byteLength": 0, "target": target})
        m.blocks.append(b"")
        js["accessors"].append({"bufferView": len(js["bufferViews"]) - 1, "componentType": component, "count": 0, "type": kind})
        m.put(len(js["accessors"]) - 1, values)
        return len(js["accessors"]) - 1

    attributes = {"POSITION": accessor(turned(made["points"] - np.array(shift), back), "VEC3", 5126, 34962),
                  "NORMAL": accessor(turned(made["normals"], back), "VEC3", 5126, 34962),
                  "TEXCOORD_0": accessor(made["uv"], "VEC2", 5126, 34962),
                  "COLOR_0": accessor(made["colours"], "VEC3", 5126, 34962)}
    corners = accessor(made["tris"].reshape(-1, 1), "SCALAR", 5125, 34963)
    js["meshes"].append({"name": name, "primitives": [{"attributes": attributes, "indices": corners, "material": material}]})
    node = {"name": name, "mesh": len(js["meshes"]) - 1, "translation": shift, "rotation": turn}
    if s0 is not None:  # shown near the train like the model's other pieces (sim/src/models.js)
        node["extras"] = {"s0": round(float(s0), 3), "s1": round(float(s1), 3)}
    js["nodes"].append(node)
    js["scenes"][js.get("scene", 0)]["nodes"].append(len(js["nodes"]) - 1)
    m.parts.append(m.part(js["nodes"][-1], js["meshes"][-1]["primitives"][0]))


def body(name: str, m: Model | None = None) -> tuple[dict[str, np.ndarray], float, float, int]:
    """The body under one platform (solid()'s arrays), its stretch along the track and how many boxes it has."""
    st, line, top, edge, far = track_of(name)
    floor, low, top = footprint(name, st, line, top, edge, far)
    found = recessed(boxes(floor, low, ceilings(name, st, line, low, floor.shape), top), top, edge, far)
    if m is not None:
        cut = open_recess(m, name, st, line, top, [(edge, -1)] + ([(far, 1)] if island(name) else []))
        print(f"{name}: {cut} triangles of the builders' platform faces under the lip taken out")
    if not found:
        raise SystemExit(f"{name}: no floor found between l {edge:.2f} and {far:.2f}")
    made = solid(found, line, st.get("platform_side"))
    check = to_track(made["points"], line)
    if st.get("platform_side") == "right":
        check[:, 1] *= -1
    assert (check[:, 1] > edge).all(), f"{name}: the body reaches past the platform edge"
    return made, min(b[0] for b, _ in found), max(b[1] for b, _ in found), len(found)


def read_from(name: str, m: Model, scratch: str) -> None:
    """For a trial file: the floor and the ceilings under it are read off that file, without its old body, in place of the live
    one (Daly City's trial took the live file's old body for a ceiling, and its new foot lay on the trackbed)."""
    global model_of
    import people_floors
    live = model_of(name)
    bare = Path(scratch) / live.name
    bare.write_bytes(m.file())
    # Known limit: SFO's concourse annex is still read live next to the trial; copy it into scratch if a trial ever needs it
    people_floors.model_of = model_of = lambda n, f=model_of: bare if f(n) == live else f(n)


def main() -> None:
    name = sys.argv[1]
    names = [name] + ([name + LOWER] if name.startswith(("12th", "19th")) else [])
    src = Path(sys.argv[2]) if len(sys.argv) > 2 else model_of(name)
    out = Path(sys.argv[3]) if len(sys.argv) > 3 else src
    m = Model(src)
    stripped = None
    if strip(m):
        stripped = m.file()
        print(f"{src}: the {NODE} it had is taken out and built again")
        if src.resolve() == model_of(name).resolve():  # the floor and ceilings are read off the live file: without the old body
            src.write_bytes(m.file())
            m = Model(src)
    scratch = tempfile.TemporaryDirectory()
    if src.resolve() != model_of(name).resolve():
        read_from(name, m, scratch.name)
    material = add_material(m)
    for each in names:
        made, s0, s1, count = body(each, m)
        main_line = not each.endswith(LOWER)  # the lower level's s is along its own track, not the line the pieces are shown by
        add_node(m, made, material, s0 if main_line else None, s1)
        print(f"{each}: {count} boxes, {len(made['tris'])} triangles, s {s0:.0f} to {s1:.0f}")
    with tempfile.TemporaryDirectory() as scratch:  # the core is found in the model as it is now, without one of ours
        bare = Path(scratch) / src.name
        bare.write_bytes(stripped or src.read_bytes())
        found, notes = platform_core.cores(name, bare)
        trimmed = trim_floor(m, name, bare)
    print("\n".join(notes))
    if trimmed:
        print(f"{name}: {trimmed} floor points behind an end wall moved back onto it")
    if found:
        add_node(m, core_solid(found, line_points(platform_core.LINE)), add_material(m, CORE, CORE_IMAGE, CORE_MATERIAL, 10497),
                 min(b[0] for b in found), max(b[1] for b in found), CORE_NODE)
        print(f"{name}: a core of {len(found)} boxes past the island's ends")
    out.write_bytes(m.file())
    print("wrote", out)


if __name__ == "__main__":
    main()
