"""Build the retaining walls beside an open-air stretch from pipeline/open_air_walls.py's runs and
export them as one glTF file (the tall wall on the right from Colma toward Daly City).

Run headless, one Blender at a time:
  /Applications/Blender.app/Contents/MacOS/Blender --background \
      --python blender/build_open_air_walls.py -- --stretch red_south --install

Reads  data/open_air/<stretch>/walls.json and freeway.json, and data/open_air/tex/wall_panel.jpg (pipeline/open_air_wall_panel.py).
Writes assets/sf/open_air/walls_<stretch>.glb and assets/sf/models.d/open_air_walls_<stretch>.json.

Each run is a concrete face standing where the lidar's ground climbs, from half a metre under the
rail (so the ground tiles, whose cells only roughly follow the lidar, never show a gap under it) to
COPING_M over the ground on top, with a cap WALL_T thick going back from the face. Under a road bridge it stops at the
bridge's underside: the lidar's ground there is the road, and the wall stood out of it. A back and two
ends close it, so it has its thickness wherever the land behind it falls away.
Frames: x east, y north, z up (NAVD88 metres), as every model of the line.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_above_ground import Builder, material, principled  # noqa: E402
from out_folder import out_folder  # noqa: E402
import colma_wall_bays  # noqa: E402
import wall_fittings  # noqa: E402
import wall_ivy  # noqa: E402
import yard_barrier  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "open_air"
OUT = ROOT / "assets" / "sf" / "open_air"
MODELS_D = ROOT / "assets" / "sf" / "models.d"
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
WALL_T = 0.4  # ASSUMED: a cantilevered retaining wall's stem, about 16 in at the top
FOOT_M = 0.5  # how far under the rail pipeline/open_air_walls.py puts the foot of a wall it found
SKIRT_M = 0.4  # such a wall goes this much deeper: the ground beside the bed is drawn 0.8 m under the rail, and it hung 0.3 m over it
COPING_M = 0.3  # ASSUMED: the stem stands this far over the ground it holds back
TEX_M = 4.0  # the old concrete texture's repeat (the fence's mesh still counts in it)
PALE_S = (-4780.0, 0.0)  # the walls between these are pale (pipeline/open_air_wall_panel.py PALE); their walkways stay grey, as in the film
# [FILM] The right wall of the Colma cut, from the short tunnel to our mouth, is run-off stained rust brown over its lower
# part and pale above (Tunnel Vision 13:03 to 13:07; its lower half at s -3818 reads (146, 116, 102), where the pale walls
# further south read about 170 grey). Walls starting in STAINED_S take wall_panel_stained.jpg.
STAINED_S = (-3960.0, -3940.0)
STAINED_IMAGE = DATA / "tex" / "wall_panel_stained.jpg"
GREY_TINT = (0.427, 0.440, 0.428)  # on the pale picture, linear: the mean of wall_panel.jpg over that of wall_panel_pale.jpg
PANEL_M, PANELS, DOWN_M = 24 * 0.3048, 3, 14.0  # wall_panel.jpg: three 24 ft panels across, joint at its edges (Caltrans BDS 11.6.1.6), 14 m down from the top
RAIL_M = 0.06  # ASSUMED: the fence's top rail
MESH_M = 0.1016  # what one repeat of chainlink.png covers, as blender/build_open_air_rail.py
WALK_FOOT, HANDRAILS, BAR_M = 1.0, (0.35, 0.7, 1.07), 0.05  # the walk's depth under the rail; its bars over the walk (42 in, OSHA 1910.29)
DECK_IMAGE, DECK_TEX_M = ROOT / "data" / "above_ground" / "tex" / "ballast.jpg", 1.0  # the picture covers 1 m
SCREEN_S = ((27400.0, 27480.0), (32400.0, 32610.0))  # here the fence is a brown metal screen (pipeline/rust_screen.py)
SCREEN_M = 0.4  # what one repeat of rust_screen.jpg covers
POST_W = 0.06  # ASSUMED: a post at every wall point (SAMPLE_M, 2 m apart); the film shows thin regular uprights
HANDRAIL_CLEAR_M = 1.0  # no handrail across a recess that starts lower than this
SOFFIT_IN_M = 0.05  # the wall under a slab runs this far up into it
JOIN_M = 2.5  # two walls on one side whose ends are no farther apart are one wall that the lidar run broke at a sample
FACE_NEAR_M, FACE_FRONT_M, FACE_REACH_M, FACE_LAP_M, FACE_DOWN_M = 0.35, 0.03, 1.6, 0.7, 0.55  # ends(): how near a wall's end the land's face starts, how far before it the closing piece stands, how far along it looks, how far the two lap: seen along the track, less left a sliver between them; the face has come down to the ground this near the wall's foot (0.31 to 0.52 at a dozen ends)
POST_FRONT_M = 0.02  # each post this far in front of the mesh, toward the track: in its plane the two flickered


def log(*a: object) -> None:
    print("[walls]", *a, flush=True)


def skirt(b: Builder, p: np.ndarray, u: np.ndarray, down: np.ndarray, mat) -> None:
    """The face from its foot SKIRT_M further down, where the foot is FOOT_M under the rail. Walls entered by hand have
    their own foot and are left alone. It is a strip of its own, so nothing measured from the foot moves."""
    line = np.array(json.loads((ROOT / "assets" / "sf" / "centerline_red.json").read_text())["points"])
    rail = np.array([line[np.hypot(*(line[:, 1:3] - q[:2]).T).argmin(), 3] for q in p])
    found = np.abs(rail - p[:, 2] - FOOT_M) < 0.05
    if not found.any():
        return
    first = b.add_verts(np.vstack([p[:, :3], p[:, :3] - [0, 0, SKIRT_M]]))
    for i in np.flatnonzero(found[:-1] & found[1:]):
        low = down[i] - SKIRT_M / DOWN_M, down[i + 1] - SKIRT_M / DOWN_M
        b.face([first + len(p) + i, first + len(p) + i + 1, first + i + 1, first + i], mat, [(u[i], low[0]), (u[i + 1], low[1]), (u[i + 1], down[i + 1]), (u[i], down[i])])


def stem(b: Builder, p: np.ndarray, top: np.ndarray, away: np.ndarray, u: np.ndarray, down: np.ndarray, mat, side: str) -> None:
    """The wall's back, from the cap's back edge down to SKIRT_M under its foot, and its two ends. Without them a wall was
    one sheet: where the land behind it falls away, as at its ends, it stood as a paper-thin fin with open edges.
    Its faces look out of the wall, whichever side of the track it stands on."""
    m, back = len(p), p[:, :2] + WALL_T * away
    foot = p[:, 2] - SKIRT_M
    first = b.add_verts(np.vstack([np.column_stack([back, top]), np.column_stack([back, foot])]))
    low = 1 - (top - foot) / DOWN_M
    across, out = WALL_T / (PANELS * PANEL_M), -1 if side == "right" else 1  # away lies right of the run there
    for i in range(m - 1):
        b.face([first + i, first + i + 1, first + m + i + 1, first + m + i][::out], mat, [(u[i], down[i]), (u[i + 1], down[i + 1]), (u[i + 1], low[i + 1]), (u[i], low[i])][::out])
    for i, turn in ((0, 1), (m - 1, -1)):  # face foot, face top, back top, back foot
        k = b.add_verts(np.array([[*p[i, :2], foot[i]], [*p[i, :2], top[i]], [*back[i], top[i]], [*back[i], foot[i]]]))
        b.face([k, k + 1, k + 2, k + 3][::turn * out], mat, [(0, low[i]), (0, down[i]), (across, down[i]), (across, low[i])][::turn * out])


def wall(b: Builder, w: dict, mat, mesh=None, rail=None, leaves=None, front=None, pipe=None, bays=None, repeat: float = MESH_M) -> None:
    """The face and its cap along one run; away is the side away from the track. Where a point has a
    fence height (its fifth value), a chain-link fence stands on the cap with a thin rail along its top.
    The right wall from Colma to Daly City carries wall_fittings.py's band and lamps as well."""
    p = np.array(w["points"], float)
    t = np.gradient(p[:, :2], axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    away = np.column_stack([t[:, 1], -t[:, 0]]) * (1 if w["side"] == "right" else -1)
    top = p[:, 3] + COPING_M
    rows = [np.column_stack([p[:, :2], p[:, 2]]), np.column_stack([p[:, :2], top]),
            np.column_stack([p[:, :2] + WALL_T * away, top])]
    m = len(p)
    first = b.add_verts(np.vstack(rows))
    run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1))]
    u, down = run / (PANELS * PANEL_M), 1 - (top - p[:, 2]) / DOWN_M  # the image's top row along the wall's top, stains run down from it
    s = np.linspace(w["s0"], w["s1"], m) if bays and w["side"] == "right" and "s0" in w else None
    for i in range(m - 1):
        q, at = [i, i + 1, m + i + 1, m + i], [(u[i], down[i]), (u[i + 1], down[i + 1]), (u[i + 1], 1.0), (u[i], 1.0)]
        if s is None or not colma_wall_bays.wall_openings(b, s[i:i + 2], np.vstack(rows)[q], np.array(at), p[i:i + 2, 2] + FOOT_M, mat):
            b.face([first + k for k in q], mat, at)
        b.face([first + m + i, first + m + i + 1, first + 2 * m + i + 1, first + 2 * m + i], mat,
               [(u[i], 1.0), (u[i + 1], 1.0), (u[i + 1], 1 - WALL_T / DOWN_M), (u[i], 1 - WALL_T / DOWN_M)])
    stem(b, p, top, away, u, down, mat, w["side"])
    skirt(b, p, u, down, mat)
    if w["side"] == "right" and "s0" in w:
        wall_fittings.band_and_lamps(b, np.linspace(w["s0"], w["s1"], m), p[:, :2], p[:, 2] + FOOT_M + wall_fittings.JOINT_M, top, away, u, DOWN_M, mat, rail)
    if front and w["side"] == "right" and "s0" in w:
        wall_fittings.front(b, np.linspace(w["s0"], w["s1"], m), p[:, :2], p[:, 2] + FOOT_M, away, front, rail)
    if s is not None:
        colma_wall_bays.fill(b, s, p[:, :2], p[:, 2] + FOOT_M, away, bays, pipe)
    if pipe and w["side"] == "right" and "s0" in w:
        wall_fittings.pipes(b, np.linspace(w["s0"], w["s1"], m), p[:, :2], p[:, 2] + FOOT_M, top, away, pipe)
    if leaves and "s0" in w:
        wall_ivy.ivy(b, w["side"], np.linspace(w["s0"], w["s1"], m), p[:, :2], top, away, leaves)
    if repeat == SCREEN_M:  # a whole panel is just 2 m of the picture and starts at a post: each has its own rust (sim/src/builtWear.js)
        steps = np.diff(run)
        run = np.r_[0, np.cumsum(np.where(steps > 1.9, 2.0, steps))]
        run = run - run[1]
    run = run / TEX_M  # the fence below counts in the old repeat
    panel = p[:, 4] if p.shape[1] > 4 else np.zeros(m)
    for i in range(m - 1):
        if panel[i] <= 0 or panel[i + 1] <= 0:
            continue
        for lo, hi, m_ in ((0.0, 1.0, mesh), (1.0, 1.0 + RAIL_M / panel[i], rail)):
            z0, z1 = top[i:i + 2] + lo * panel[i:i + 2], top[i:i + 2] + hi * panel[i:i + 2]
            k = b.add_verts(np.array([[*p[i, :2], z0[0]], [*p[i + 1, :2], z0[1]], [*p[i + 1, :2], z1[1]], [*p[i, :2], z1[0]]]))
            b.face([k, k + 1, k + 2, k + 3], m_, [(u * TEX_M / repeat, h * panel[i] / repeat) for u, h in ((run[i], 0), (run[i + 1], 0), (run[i + 1], 1), (run[i], 1))])
        foot = p[i, :2] - away[i] * POST_FRONT_M
        a, c = foot - t[i] * POST_W / 2, foot + t[i] * POST_W / 2  # the post at the segment's start
        k = b.add_verts(np.array([[*a, top[i]], [*c, top[i]], [*c, top[i] + panel[i]], [*a, top[i] + panel[i]]]))
        b.face([k, k + 1, k + 2, k + 3], rail, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])


def joined(walls: list[dict]) -> list[dict]:
    """The walls with each one carried on to the next on its side where that starts within JOIN_M: a 2 m slot stood open there."""
    out = []
    for w in walls:
        after = [v for v in walls if v["side"] == w["side"] and 0 < v["s0"] - w["s1"] <= JOIN_M]
        out.append({**w, "s1": after[0]["s0"], "points": [*w["points"], after[0]["points"][0]]} if after else w)
    return out


def land_faces(stretch: str) -> np.ndarray:
    """The ground tiles' upright concrete faces (pipeline/wall_ground.py), (n, 4, 3): two low corners, then two high ones."""
    both = [np.load(f)["face_v"].reshape(-1, 4, 3) for f in sorted((ROOT / "data" / "red_line" / "ground").glob("near_s*_mouth.npz"))]
    return np.concatenate(both).astype(float)


def ends(b: Builder, w: dict, faces: np.ndarray, mat, met: tuple[bool, bool] = (False, False)) -> int:
    """Closes the slot past a wall's ends. The land's face starts there at the wall's top and comes down to the ground
    over the next metre, so a three-cornered hole lay under it, and one looked into the dark behind the wall. The wall now
    bends back to that face over FACE_LAP_M and covers the hole. Turned back squarely, it showed a black strip in the shade.
    An end that meets another wall is left alone. How many ends."""
    p, made = np.array(w["points"], float)[:, :4], 0
    for i, k in ((0, 1), (-1, -2)):
        if met[i]:
            continue
        way = p[i, :2] - p[k, :2]
        way /= np.linalg.norm(way)
        back = np.array([way[1], -way[0]]) * (1 if (w["side"] == "right") == (i == -1) else -1)
        rel = faces[:, :2, :2] - p[i, :2]
        past, out = rel @ way, rel @ back
        near = (np.abs(out) < FACE_NEAR_M).all(1) & (past > -0.1).all(1) & (past < FACE_REACH_M).all(1)
        if not near.any() or past[near].min() > FACE_NEAR_M:
            continue
        low = sorted((a, o, z) for q, a2, o2 in zip(faces[near], past[near], out[near]) for z, a, o in zip(q[:2, 2], a2, o2))
        foot, top = p[i, 2] - SKIRT_M, p[i, 3] + COPING_M
        chain = [(0.0, 0.0, top), (FACE_LAP_M, low[0][1] - FACE_FRONT_M, min(low[0][2], top))]
        for a, o, z in low:
            if a > 0.1:
                chain.append((a + FACE_LAP_M, o - FACE_FRONT_M, min(z, chain[-1][2])))
            if z < p[i, 2] + FACE_DOWN_M:  # it has come down to the ground
                break
        if len(chain) < 2 or chain[-1][2] > p[i, 2] + FACE_DOWN_M:
            continue
        at = [(0.0, 0.0, foot), *chain, (chain[-1][0], chain[-1][1], foot)]
        first = b.add_verts(np.array([[*(p[i, :2] + a * way + o * back), z] for a, o, z in at]))
        uv = [(a / (PANELS * PANEL_M), 1 - (top - z) / DOWN_M) for a, _, z in at]
        for j in range(1, len(at) - 1):
            b.face([first, first + j, first + j + 1], mat, [uv[0], uv[j], uv[j + 1]])
        lid = b.add_verts(np.array([[*(p[i, :2] + a * way + o * back), z] for a, o, z in (chain[0], chain[1], (0.0, chain[1][1] + FACE_FRONT_M, chain[1][2]))]))
        b.face([lid, lid + 1, lid + 2], mat, [uv[1], uv[2], uv[1]])  # the little corner between the bend and the land's face, seen from above
        made += 1
    return made


def under_bridges(w: dict, roads: list[dict]) -> dict:
    """The wall with its top no higher than the underside of any road bridge over it, and no fence there."""
    p = np.array(w["points"], float)
    for c in roads:
        q = np.array([r[:3] for r in c["points"]], float)
        a, d = q[:-1], np.diff(q, axis=0)
        t = np.clip(((p[:, None, :2] - a[:, :2]) * d[:, :2]).sum(2) / np.maximum((d[:, :2] ** 2).sum(1), 1e-9), 0, 1)
        near = a + t[:, :, None] * d  # on every piece of the road's middle, the place next to each point of the wall
        away = np.hypot(*np.moveaxis(near[:, :, :2] - p[:, None, :2], 2, 0))
        k = away.argmin(1)
        below = near[np.arange(len(p)), k, 2] - c["depth"] - COPING_M
        hit = (away.min(1) < c["width"] / 2) & (p[:, 2] < below) & (p[:, 3] > below)
        p[hit, 3] = below[hit]
        p[hit, 4:] = 0
    return {**w, "points": p.tolist()}

WALK_STEPS = {-4526.0: (0.9, 0.24)}  # [FILM] a walk that starts with a lower block of concrete: how long it is, and its top over the rail


def walk(b: Builder, w: dict, up: float, mat, rail) -> None:
    """A concrete walk beside the track, its top `up` over the rail and its sides and ends run down to the ground,
    with a railing along the edge by our track when the film shows one."""
    p = np.array(w["points"], float)
    near, far, z = p[:, :2], p[:, 2:4], p[:, 4]
    m = len(p)
    first = b.add_verts(np.vstack([np.column_stack(q) for q in ((near, z - WALK_FOOT), (near, z + up), (far, z + up), (far, z - WALK_FOOT))]))
    run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(near, axis=0), axis=1))] / (PANELS * PANEL_M)  # a joint every panel, as the walls
    v = np.cumsum([0.0, up + WALK_FOOT, 1.0, up + WALK_FOOT]) / TEX_M
    for i in range(m - 1):
        for k in range(3):
            lo, hi = first + k * m + i, first + (k + 1) * m + i
            b.face([lo, lo + 1, hi + 1, hi], mat, [(run[i], v[k]), (run[i + 1], v[k]), (run[i + 1], v[k + 1]), (run[i], v[k + 1])])
    for i in (0, m - 1):  # closed at both ends, or the track's bed shows through the open end
        b.face([first + k * m + i for k in range(4)], mat, [(0.0, 0.0), (0.0, v[1]), (v[2] - v[1], v[1]), (v[2] - v[1], 0.0)])
    if w.get("s0") in WALK_STEPS:
        long, high = WALK_STEPS[w["s0"]]
        ahead = (near[1] - near[0]) / np.linalg.norm(near[1] - near[0])
        across = (far[0] - near[0]) / np.linalg.norm(far[0] - near[0])
        middle = np.append((near[0] + far[0]) / 2 - (long / 2 - 0.01) * ahead, z[0] + (high - WALK_FOOT) / 2)
        wall_fittings.box(b, middle, ahead, across, (long, np.linalg.norm(far[0] - near[0]) - 0.02, high + WALK_FOOT), mat)
    if not w["rail"]:
        if w.get("handrail"):
            wall_fittings.handrail(b, w, up, rail, [bay[:2] for bay in colma_wall_bays.BAYS if bay[2] < HANDRAIL_CLEAR_M])
        return
    out = (far - near) / np.maximum(np.linalg.norm(far - near, axis=1, keepdims=True), 1e-9)
    edge = near + 0.05 * out
    along = np.gradient(near, axis=0) / np.maximum(np.linalg.norm(np.gradient(near, axis=0), axis=1, keepdims=True), 1e-9)
    for h in HANDRAILS:
        wall_fittings.tube(b, np.column_stack([edge, z + up + h]), out, BAR_M, rail)
    for i in range(m):
        wall_fittings.box(b, np.r_[edge[i], z[i] + up + HANDRAILS[-1] / 2], along[i], out[i], (BAR_M, BAR_M, HANDRAILS[-1]), rail)


def deck(b: Builder, w: dict, mat, wall_mat) -> None:
    """A bridge's floor from the right wall to the left one, or the strip behind a wall that stands nearer the track
    than the land does. The strip has "feet", the heights where a wall under each of its two ends starts."""
    p = np.array(w["points"], float)
    m = len(p)
    first = b.add_verts(np.vstack([np.column_stack([p[:, :2], p[:, 4]]), np.column_stack([p[:, 2:4], p[:, 4]])]))
    run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1))] / DECK_TEX_M
    wide = np.linalg.norm(p[:, 2:4] - p[:, :2], axis=1) / DECK_TEX_M
    for i in range(m - 1):
        b.face([first + i, first + i + 1, first + m + i + 1, first + m + i], mat, [(run[i], 0.0), (run[i + 1], 0.0), (run[i + 1], wide[i + 1]), (run[i], wide[i])])
    for i, foot in zip((0, -1), w.get("feet", ())):
        x0, y0, x1, y1, top = p[i]
        k = b.add_verts(np.array([[x0, y0, foot], [x1, y1, foot], [x1, y1, top], [x0, y0, top]]))
        across, down = np.hypot(x1 - x0, y1 - y0) / (PANELS * PANEL_M), 1 - (top - foot) / DOWN_M
        b.face([k, k + 1, k + 2, k + 3], wall_mat, [(0.0, down), (across, down), (across, 1.0), (0.0, 1.0)])


def recess(b: Builder, w: dict, floor, wall_mat) -> None:
    """What lies under a street's slab that reaches out over the outer tracks (pipeline/open_air_walls.py RECESSES): the wall
    behind them, the slab's underside, and the floor between."""
    p = np.array(w["points"], float)
    edge, back, foot, soffit = p[:, :2], p[:, 2:4], p[:, 4], p[:, 5]
    wall(b, {"side": w["side"], "points": np.column_stack([back, foot, soffit - COPING_M + SOFFIT_IN_M]).tolist()}, wall_mat)
    run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(edge, axis=0), axis=1))]
    wide = np.linalg.norm(back - edge, axis=1)
    for z, mat, along, across in ((soffit, wall_mat, PANELS * PANEL_M, DOWN_M), (foot, floor, DECK_TEX_M, DECK_TEX_M)):
        first, m = b.add_verts(np.vstack([np.column_stack([edge, z]), np.column_stack([back, z])])), len(p)
        for i in range(m - 1):
            if wide[i:i + 2].max() > 0:
                b.face([first + i, first + i + 1, first + m + i + 1, first + m + i], mat,
                       [(run[i] / along, 0.0), (run[i + 1] / along, 0.0), (run[i + 1] / along, wide[i + 1] / across), (run[i] / along, wide[i] / across)])


def tinted(mat: bpy.types.Material, colour: tuple) -> bpy.types.Material:
    """The material with its picture multiplied by a colour, which glTF keeps as a factor: two shades of wall from one picture."""
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    into = principled(mat).inputs["Base Color"]
    mix = nodes.new("ShaderNodeMix")
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    mix.inputs[0].default_value = 1.0
    links.new(into.links[0].from_socket, mix.inputs[6])
    mix.inputs[7].default_value = (*colour, 1.0)
    links.new(mix.outputs[2], into)
    return mat


def build(stretch: str) -> tuple[bpy.types.Object, float, float, str | None]:
    plan = json.loads((DATA / stretch / "walls.json").read_text())
    any_pale = any(PALE_S[0] < w["s0"] < PALE_S[1] for w in plan["walls"])
    mat = material("oa_wall_concrete", image=DATA / "tex" / ("wall_panel_pale.jpg" if any_pale else "wall_panel.jpg"), rough=0.9, double=True)
    pale = material("oa_wall_concrete_pale", image=DATA / "tex" / "wall_panel_pale.jpg", rough=0.9, double=True) if any_pale else mat
    if any_pale:
        tinted(mat, GREY_TINT)
    stained = material("oa_wall_concrete_stained", image=STAINED_IMAGE, rough=0.9, double=True) if stretch == "red_south" else pale
    face = lambda w: stained if STAINED_S[0] < w["s0"] < STAINED_S[1] and w["side"] == "right" else pale if PALE_S[0] < w["s0"] < PALE_S[1] else mat  # noqa: E731
    mesh = material("oa_wall_fence", image=ROOT / "data" / "above_ground" / "tex" / "chainlink.png", rough=0.6, metal=0.5, alpha_clip=True, double=True)
    rail = material("oa_wall_rail", (0.38, 0.375, 0.36), rough=0.75, double=True)  # old galvanized pipe, dull grey (the film, s -4430 to -4130); as metal it came out blue
    leaves = material("oa_wall_ivy", image=ROOT / "data" / "above_ground" / "tex" / "ivy.png", rough=0.8, alpha_clip=True, double=True) if stretch == "red_south" else None  # wall_ivy.RUNS are on this stretch
    front = material("oa_wall_front", image=DATA / "tex" / "colma_wall_front.png", rough=0.8, alpha_clip=True, double=True) if stretch == "red_south" else None
    pipe = material("oa_wall_pipe", wall_fittings.PIPE_GREY, rough=0.6) if stretch == "red_south" else None
    bays = material("oa_wall_bays", image=DATA / "tex" / "colma_wall_bays.jpg", rough=0.8, double=True) if stretch == "red_south" else None
    screen = material("oa_wall_screen", image=DATA / "tex" / "rust_screen.jpg", rough=0.85, double=True) if stretch == "red_north" else None  # SCREEN_S are there
    b = Builder()
    freeway = DATA / stretch / "freeway.json"
    roads = [c for c in json.loads(freeway.read_text())["carriageways"] if c["bridge"] and len(c["points"]) > 1] if freeway.exists() else []
    faces, closed = land_faces(stretch), 0
    plan["walls"] = joined(plan["walls"])
    for w in plan["walls"]:
        brown = screen and any(lo < w["s0"] < hi for lo, hi in SCREEN_S)
        wall(b, under_bridges(w, roads), face(w), *((screen, screen) if brown else (mesh, rail)),
             leaves, front, pipe, bays, SCREEN_M if brown else MESH_M)
        beside = [v for v in plan["walls"] if v["side"] == w["side"] and v is not w]
        met = any(v["s1"] == w["s0"] for v in beside), any(v["s0"] == w["s1"] for v in beside)
        closed += ends(b, w, faces, face(w), met)
    log(f"{closed} wall ends closed against the land's face")
    for w in plan.get("walks", []):
        walk(b, w, w.get("up", plan["walk_up"]), mat, rail)
    if stretch == "red_south":
        log(yard_barrier.barriers(b, material("oa_yard_barrier", image=DATA / "tex" / "yard_barrier.jpg", rough=0.8, double=True)), "traffic barriers")
    if plan.get("decks") or plan.get("recesses"):
        floor = material("oa_wall_deck", image=DECK_IMAGE, rough=0.95, double=True)
        for draw, rows in ((deck, plan["decks"]), (recess, plan.get("recesses", []))):
            for w in rows:
                draw(b, w, floor, pale if PALE_S[0] < w["s0"] < PALE_S[1] else mat)
    obj = b.to_object(f"open_air_walls_{stretch}")
    s0, s1 = min(w["s0"] for w in plan["walls"]), max(w["s1"] for w in plan["walls"])
    obj["s0"], obj["s1"] = s0, s1
    log(f"{stretch}: {len(plan['walls'])} walls")
    return obj, s0, s1, plan["route"]


def export(stretch: str, obj: bpy.types.Object, s0: float, s1: float, route: str | None) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    path = out_folder(ARGS, OUT) / f"walls_{stretch}.glb"
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    wanted = dict(filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_texcoords=True,
                  export_normals=True, export_materials="EXPORT", export_image_format="AUTO", export_jpeg_quality=85,
                  export_extras=True, export_apply=False, export_cameras=False, export_lights=False, export_animations=False)
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})
    # A walk's far side lies on the wall behind it: one of the two goes, or they flicker where the wall is pale.
    subprocess.run([ROOT / "tools/lidar/.venv/bin/python", ROOT / "pipeline/cut_overlaps.py", "--any", "--write", path, path], check=True)
    if "--install" not in ARGS:
        return log(f"wrote {path}, a trial")
    entry = {"url": f"sf/open_air/{path.name}", "kind": "above_ground", **({"route": route} if route else {}),
             "name": f"Retaining walls beside the track, s {s0:.0f} to {s1:.0f}", "s0": s0, "s1": s1}
    (MODELS_D / f"open_air_walls_{stretch}.json").write_text(json.dumps(entry, indent=1) + "\n")
    log(f"wrote {path} ({path.stat().st_size / 1e6:.2f} MB)")


def check() -> None:
    """A straight 10 m run 4 m tall makes two quads per segment, the face from base to coping."""
    b = Builder()
    wall(b, {"side": "right", "points": [[0, 0, -0.5, 4.0], [5, 0, -0.5, 4.0], [10, 0, -0.5, 4.0]]}, None)
    assert b.count == 9 + 6 + 8 and len(b.faces) == 4 + 2 + 2
    v = np.vstack(b.verts)
    assert v[3, 2] == 4.0 + COPING_M and v[6, 1] == -WALL_T, v  # the cap goes back away from a track on the left
    for x in (0, 10):  # each end is closed from the face to the back, from under the foot to the top
        assert any(np.ptp(v[q], 0)[0] == 0 and v[q][0, 0] == x and np.isclose(np.ptp(v[q][:, 1]), WALL_T)
                   and np.isclose(v[q][:, 2].min(), -0.5 - SKIRT_M) and np.isclose(v[q][:, 2].max(), 4.0 + COPING_M) for q in b.faces), x
    assert sum(np.allclose(v[q][:, 1], -WALL_T) for q in b.faces) == 2, "a back face behind each segment"
    out = [np.cross(v[q[1]] - v[q[0]], v[q[2]] - v[q[1]]) @ (v[list(q)].mean(0) - [5, -WALL_T / 2, 2]) for q in b.faces[4:]]
    assert all(o > 0 for o in out), out  # the back and the ends face out of the wall
    c = Builder()
    wall(c, {"side": "left", "points": [[0, 0, -0.5, 4.0], [5, 0, -0.5, 4.0], [10, 0, -0.5, 4.0]]}, None)
    v = np.vstack(c.verts)
    assert all(np.cross(v[q[1]] - v[q[0]], v[q[2]] - v[q[1]]) @ (v[list(q)].mean(0) - [5, WALL_T / 2, 2]) > 0 for q in c.faces[4:]), "on the left as well"
    b = Builder()
    wall(b, {"side": "right", "points": [[0, 0, -0.5, 4.0, 2.5], [5, 0, -0.5, 4.0, 2.5], [10, 0, -0.5, 4.0, 0.0]]}, None)
    assert len(b.faces) == 4 + 4 + 3, "one panel, its rail and a post on the one segment with panels at both ends"
    low = under_bridges({"points": [[x, 0, -0.5, 9.0, 2.0] for x in (0, 5, 10)]}, [{"points": [[5, -20, 8], [5, 20, 8]], "width": 6.0, "depth": 1.0}])
    assert np.allclose([q[3:] for q in low["points"]], [[9, 2], [7 - COPING_M, 0], [9, 2]]), "only the point under the bridge is lowered"
    two = joined([{"side": "right", "s0": 0, "s1": 8, "points": [[0, 0], [8, 0]]}, {"side": "right", "s0": 10, "s1": 20, "points": [[10, 1], [20, 1]]}, {"side": "left", "s0": 9, "s1": 20, "points": [[9, 5], [20, 5]]}])
    assert [len(w["points"]) for w in two] == [3, 2, 2] and two[0]["s1"] == 10, "only the two on one side are joined"
    n = Builder()
    land = np.array([[[10, -0.2, 3.9], [11, -0.2, -0.8], [11, -0.2, 2.0], [10, -0.2, 3.95]], [[11, -0.2, -0.8], [12, -0.2, -0.8], [12, -0.2, 1.0], [11, -0.2, 2.0]]], float)
    run = {"side": "right", "points": [[0, 0, -0.5, 4.0], [5, 0, -0.5, 4.0], [10, 0, -0.5, 4.0]]}
    assert ends(n, run, land, None) == 1 and np.allclose(np.vstack(n.verts), [[10, 0, -0.9], [10, 0, 4.3], [10.7, -0.17, 3.9], [11.7, -0.17, -0.8], [11.7, -0.17, -0.9], [10, 0, 4.3], [10.7, -0.17, 3.9], [10, -0.2, 3.9]]), np.vstack(n.verts)
    high = land + np.where(land[..., 2:] == -0.8, [0, 0, 0.66], 0)
    assert ends(n, run, high, None) == 1, "ground a little over the wall's foot is ground"
    assert ends(n, run, land + [0, 5, 0], None) == 0, "a face somewhere else is left alone"
    assert ends(n, run, land, None, (False, True)) == 0, "an end that meets another wall is left alone"
    c = Builder()
    walk(c, {"rail": True, "points": [[0, 2, 0, 3, 10], [2, 2, 2, 3, 10]]}, 0.45, None, None)
    assert len(c.faces) == 3 + 2 + 3 * 6 + 2 * 5 and np.isclose(np.vstack(c.verts)[:, 2].max(), 10.45 + 1.07 + BAR_M / 2 * np.sin(np.pi / 3))
    e = Builder()
    wall_fittings.box(e, np.zeros(3), np.array([1.0, 0.0]), np.array([0.0, 1.0]), (1, 1, 1), None)
    wall_fittings.box(e, np.zeros(3), np.array([-1.0, 0.0]), np.array([0.0, 1.0]), (1, 1, 1), None)
    corners = np.vstack(e.verts)
    assert all(np.cross(corners[q[1]] - corners[q[0]], corners[q[2]] - corners[q[1]]) @ corners[list(q)].mean(0) > 0 for q in e.faces), "a box is seen from outside whichever way the wall runs"
    f = Builder()
    s = np.linspace(-3600.0, -3580.0, 11)
    xy, away = np.column_stack([s, np.zeros(11)]), np.tile([0.0, -1.0], (11, 1))
    wall_fittings.band_and_lamps(f, s, xy, np.full(11, 4.0), np.full(11, 6.0), away, s / 22, DOWN_M, None, None)
    v = np.vstack(f.verts)
    assert v[:, 2].max() == 6.0 and np.isclose(v[:, 1].max(), wall_fittings.LAMP[1]) and v[:, 1].min() >= 0.0, "all of it stands on the track's side of the wall"
    assert len(f.faces) == 6 * 4 + 3 * 4 + 5, "the band from s -3593, the conduit to s -3585 and one lamp"
    d = Builder()
    deck(d, {"points": [[0, -4, 0, 6, 9.5], [2, -4, 2, 6, 9.5], [4, -4, 4, 6, 9.5]]}, None, None)
    assert len(d.faces) == 2 and np.ptp(np.vstack(d.verts)[:, 1]) == 10
    r = Builder()
    recess(r, {"side": "left", "points": [[x, 4, x, 9, 9.5, 15.0] for x in (0, 2, 4)]}, None, None)
    v = np.vstack(r.verts)
    assert len(r.faces) == 2 * 4 + 4 and np.isclose(v[:, 2].max(), 15 + SOFFIT_IN_M) and v[:, 1].min() == 4, "wall and cap, underside and floor, the wall's back and ends"
    assert np.isclose(np.vstack(b.verts)[-6, 2], 4.0 + COPING_M + 2.5 + RAIL_M), "the rail on top of the panel"


def main() -> None:
    if "--check" in ARGS:
        check()
        log("checks pass")
        return
    out_folder(ARGS, OUT)  # before the build
    bpy.ops.wm.read_factory_settings(use_empty=True)
    stretch = ARGS[ARGS.index("--stretch") + 1]
    from fresh import require_fresh  # noqa: PLC0415
    require_fresh([DATA / stretch / "walls.json"], ROOT / "pipeline" / "open_air_walls.py",
                  f"pipeline/open_air_walls.py --stretch {stretch}")
    export(stretch, *build(stretch))


if __name__ == "__main__":
    main()
