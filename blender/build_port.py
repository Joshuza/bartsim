"""Headless Blender: the Port of Oakland beside the line, from the Transbay Tube's mouth to West Oakland, and
the cut where the Oakland tunnel ends by MacArthur, and the fill between walls north of it.

  blender -b --python blender/build_port.py -- mouth macarthur macarthur_north
Reads  data/port/<part>.json, and <part>_ground.jpg where the plan has ground (pipeline/port_mouth.py, pipeline/macarthur_cut.py,
       pipeline/macarthur_fill.py),
       and data/open_air/tex/wall_panel.jpg, the panelled face of the line's walls.
Writes assets/sf/port/<part>.glb and assets/sf/models.d/port_<part>.json.
After macarthur_north run pipeline/bank_paint.py, which lays the picture of the ground on its earth.
Frames: x east, y north, z up (NAVD88 metres), as every model of the line.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_above_ground import Builder, material  # noqa: E402
import build_open_air_walls as walls  # noqa: E402
from above_ground_bridges import box_up  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DATA, OUT, MODELS_D = ROOT / "data" / "port", ROOT / "assets" / "sf" / "port", ROOT / "assets" / "sf" / "models.d"
if "--trial" in ARGS:  # a folder with the plans, which also takes the models: nothing live is touched
    DATA = Path(ARGS.pop(ARGS.index("--trial") + 1)).resolve()
    ARGS.remove("--trial")
    OUT, MODELS_D = DATA / "port", DATA / "models.d"
MIDDLE_RAIL = 0.5  # [FILM] a second rail half way up the fence
PIPE_M = 0.11  # [FILM] the pale pipe on the wall, under the fence
FRONT_M = 0.02  # the rail and the pipe stand this far in front of the fence's mesh, not in its plane (it flickered)
GRAVEL_TEX_M = 1.0  # what one repeat of ballast.jpg covers (blender/build_track.py TEX_TILE_M)
EARTH_TEX_M, STEEP_M = 12.0, 2.2  # what one repeat of freeway_bank.jpg covers; the embankment's grid is 2 m wide: steeper than earth stands
WALL_CELLS = 4  # so many steep cells that touch are a wall; fewer are rough earth
NEAR_M = 3.0  # a steep patch this near a track or a wall is the cut's face or a wing wall; farther out it is the hill, earth
TRACKS = ROOT / "data" / "red_line" / "corridor"
WIRES_M, WIRE_M, POST_STEP, POST_W = (0.55, 1.07), 0.03, 2, 0.05  # [CABCAM] two wires on thin posts (macarthur_fill.py); a post at every second point
PARAPET_M, DECK_FENCE_M = 0.85, 1.6  # Northgate Avenue's edge: a solid parapet and the mesh on it [FILM]; sizes ASSUMED


def strip(b: Builder, p: np.ndarray, z: np.ndarray, height: float, mat, side: str) -> None:
    """A thin upright strip along a run of points, its foot at z, FRONT_M toward the track from them."""
    t = np.gradient(p[:, :2], axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    xy = p[:, :2] - FRONT_M * np.column_stack([t[:, 1], -t[:, 0]]) * (1 if side == "right" else -1)  # away as walls.wall has it, negated
    first = b.add_verts(np.vstack([np.column_stack([xy, z]), np.column_stack([xy, z + height])]))
    for i in range(len(p) - 1):
        b.face([first + i, first + i + 1, first + len(p) + i + 1, first + len(p) + i], mat, [(0, 0), (1, 0), (1, 1), (0, 1)])


def swept(b: Builder, rings: np.ndarray, mat) -> None:
    """A solid through a row of four-sided rings, closed at both ends."""
    n = len(rings)
    first = b.add_verts(rings.reshape(-1, 3))
    run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(rings[:, 0, :2], axis=0), axis=1))] / walls.TEX_M
    round_it = np.r_[0, np.cumsum(np.linalg.norm(np.diff(rings[0], axis=0, append=rings[0][:1]), axis=1))] / walls.TEX_M
    for i in range(n - 1):
        for k in range(4):
            a, c = first + 4 * i + k, first + 4 * i + (k + 1) % 4
            b.face([a, a + 4, c + 4, c], mat, [(run[i], round_it[k]), (run[i + 1], round_it[k]), (run[i + 1], round_it[k + 1]), (run[i], round_it[k + 1])])
    for i, order in ((0, (0, 1, 2, 3)), (n - 1, (3, 2, 1, 0))):
        flat = [(np.linalg.norm(rings[i, k, :2] - rings[i, 0, :2]) / walls.TEX_M, rings[i, k, 2] / walls.TEX_M) for k in order]
        b.face([first + 4 * i + k for k in order], mat, flat)


def slab(b: Builder, part: dict, concrete, panel, mesh, steel) -> None:
    """A piece of a bridge's deck: its top, its underside, and a parapet with a mesh fence wherever it ends over the cut."""
    p, free, m = np.array(part["outline"]), part["free"], len(part["outline"])
    for z, turn in ((0.0, 1), (-part["deep"], -1)):
        first = b.add_verts(p + (0, 0, z))
        b.face([first + i for i in range(m)][::turn], concrete, [tuple(q / walls.TEX_M) for q in p[::turn, :2]])
    start = next((i for i in range(m) if free[i] and not free[i - 1]), None)
    if start is None:
        return
    run = [(start + k) % m for k in range(next(k for k in range(m) if not free[(start + k) % m]) + 1)]
    edge = p[run]
    points = np.column_stack([edge, edge[:, 2] + PARAPET_M - walls.COPING_M, np.full(len(run), DECK_FENCE_M)])
    points[:, 2] -= part["deep"]
    walls.wall(b, {"side": "left", "points": points}, panel, mesh, steel)  # the outline runs anticlockwise: the deck is on its left


def beside(plan: dict) -> np.ndarray:
    """The plan points (east, north) of the walls and of every track: what a concrete face on an embankment must touch."""
    tracks = [np.array(json.loads(p.read_text())["points"], float)[:, 1:3] for p in sorted(TRACKS.glob("track_*.json"))]
    return np.vstack([*(np.array(w["points"])[:, :2] for w in plan["walls"]), *tracks])


def faced(rows: np.ndarray, near: np.ndarray) -> np.ndarray:
    """Which cells of an embankment get a concrete face: those that drop more than STEEP_M, where WALL_CELLS or more of them touch
    and one of them lies within NEAR_M of a point of near. One steep cell alone was a grey square in the grass; a steep
    patch out on the hill was a pale slab in the grass beside the SR-24 ramp."""
    corners = np.stack([rows[:-1, :-1, 2], rows[:-1, 1:, 2], rows[1:, 1:, 2], rows[1:, :-1, 2]])
    middle = (rows[:-1, :-1, :2] + rows[1:, 1:, :2]) / 2
    box = np.r_[middle.reshape(-1, 2).min(axis=0) - NEAR_M, middle.reshape(-1, 2).max(axis=0) + NEAR_M]
    near = near[((near >= box[:2]) & (near <= box[2:])).all(axis=1)]
    wall = np.zeros(corners.shape[1:], bool)
    left = {(int(i), int(k)) for i, k in np.argwhere(np.ptp(corners, axis=0) > STEEP_M)}
    while left:
        patch = [left.pop()]
        for i, k in patch:  # grows while it is walked
            touching = left & {(i + di, k + dk) for di in (-1, 0, 1) for dk in (-1, 0, 1)}
            left -= touching
            patch += touching
        at = middle[tuple(np.transpose(patch))]
        if len(patch) >= WALL_CELLS and len(near) and (np.linalg.norm(at[:, None] - near[None], axis=2) < NEAR_M).any():
            wall[tuple(np.transpose(patch))] = True
    return wall


def fill(b: Builder, part: dict, top, tex_m: float, concrete, near: np.ndarray) -> None:
    """A bank of gravel or earth through rows of points across the track, with a concrete face down to its foot at both ends.
    Where an embankment stands upright by a track or a wall it is a concrete face too (faced). Cells marked hidden lie under the ground."""
    rows = np.array(part["rows"])
    n, m = rows.shape[:2]
    first, wall = b.add_verts(rows.reshape(-1, 3)), faced(rows, near)
    for i in range(n - 1):
        for k in range(m - 1):
            if "hidden" in part and part["hidden"][i][k]:
                continue
            quad = [first + i * m + k, first + i * m + k + 1, first + (i + 1) * m + k + 1, first + (i + 1) * m + k]
            at = (rows[i, k], rows[i, k + 1], rows[i + 1, k + 1], rows[i + 1, k])
            steep = "hidden" in part and wall[i, k]
            b.face(quad[::-1], concrete if steep else top, [((q[0] + q[1]) / walls.TEX_M, q[2] / walls.TEX_M) if steep else tuple(q[:2] / tex_m) for q in at[::-1]])
    for row in (rows[0], rows[-1]):
        foot = np.column_stack([row[:, :2], np.minimum(row[:, 2], part["foot"])])
        across = np.r_[0, np.cumsum(np.linalg.norm(np.diff(row[:, :2], axis=0), axis=1))]
        low = b.add_verts(np.vstack([foot, row]))
        for k in range(m - 1):
            b.face([low + k, low + k + 1, low + m + k + 1, low + m + k], concrete,
                   [(across[j] / walls.TEX_M, z / walls.TEX_M) for j, z in ((k, foot[k, 2]), (k + 1, foot[k + 1, 2]), (k + 1, row[k + 1, 2]), (k, row[k, 2]))])


def railing(b: Builder, p: np.ndarray, steel) -> None:
    """Two wires on thin posts along a wall's top."""
    for up in WIRES_M:
        strip(b, p, p[:, 2] + up, WIRE_M, steel, "right")
    along = np.gradient(p[:, :2], axis=0)
    along /= np.maximum(np.linalg.norm(along, axis=1, keepdims=True), 1e-9)
    for q, t in zip(p[::POST_STEP], along[::POST_STEP]):
        for d in (t, np.array([-t[1], t[0]])):  # a cross of two strips, so it has a width from every side
            a, c = q[:2] - d * POST_W / 2, q[:2] + d * POST_W / 2
            k = b.add_verts(np.array([[*a, q[2]], [*c, q[2]], [*c, q[2] + WIRES_M[-1]], [*a, q[2] + WIRES_M[-1]]]))
            b.face([k, k + 1, k + 2, k + 3], steel, [(0, 0), (1, 0), (1, 1), (0, 1)])


def cut(name: str) -> tuple[list[bpy.types.Object], float, float]:
    plan = json.loads((DATA / f"{name}.json").read_text())
    panel = material("oa_wall_concrete", image=ROOT / "data/open_air/tex/wall_panel.jpg", rough=0.9, double=True)  # as the line's walls
    concrete = material("oa_port_concrete", image=ROOT / "data/open_air/tex/wall_concrete.jpg", rough=0.9, double=True)
    # The columns are the same concrete under their own name, so the web weathers them as columns and the paint rolled over
    # the walls' writing (sim/src/wallPaint.js) stops at the walls: its top edge ran halfway up a pier.
    column = material("oa_port_column", image=ROOT / "data/open_air/tex/wall_concrete.jpg", rough=0.9, double=True)
    mesh = material("oa_wall_fence", image=ROOT / "data/above_ground/tex/chainlink.png", rough=0.6, metal=0.5, alpha_clip=True, double=True)
    steel = material("oa_wall_rail", (0.55, 0.56, 0.56), rough=0.4, metal=0.6, double=True)
    b = Builder()
    for run in plan["walls"]:
        walls.wall(b, run, panel, mesh, steel)
        p = np.array(run["points"])
        if p[:, 4].max() <= 0:
            continue
        top = p[:, 3] + walls.COPING_M
        strip(b, p, top + MIDDLE_RAIL * p[:, 4], walls.RAIL_M, steel, run["side"])
        strip(b, p, top, PIPE_M, steel, run["side"])
    for run in plan.get("walks", []):
        walls.walk(b, run, plan["walk_up"], panel, steel)
    for piece in plan.get("bars", []):
        swept(b, np.array(piece["rings"]), concrete)
    for x, y, foot, top, size in plan.get("columns", []):
        square = np.array([(x - size / 2, y - size / 2), (x + size / 2, y - size / 2), (x + size / 2, y + size / 2), (x - size / 2, y + size / 2)])
        box_up(b, square, foot, top, column)
    for part in plan.get("slabs", []):
        slab(b, part, concrete, panel, mesh, steel)
    if plan.get("fills"):
        gravel = material("oa_fill_ballast", image=ROOT / "data/above_ground/tex/ballast.jpg", rough=1.0)
        earth = material("oa_bank", image=ROOT / "data/open_air/tex/freeway_bank.jpg", rough=0.95)
        near = beside(plan)
        for part in plan["fills"]:
            fill(b, part, *((earth, EARTH_TEX_M) if "hidden" in part else (gravel, GRAVEL_TEX_M)), concrete, near)
    for run in plan.get("railings", []):
        railing(b, np.array(run), steel)
    ground = [land(name, plan["ground"])] if "ground" in plan else []
    made = b.to_object(f"port_{name}_walls")
    if plan.get("slabs"):
        beauty(made)
    return [made, *ground], plan.get("s0", plan["walls"][0]["s0"]), plan.get("s1", plan["walls"][0]["s1"])


def beauty(made: bpy.types.Object) -> None:
    """A deck's top and underside are one face each. Blender's own fill cut them into needles 25 to 32 m long and 6 to 17 cm
    wide over the track (strayTriangles.test.js); the beauty fill gives the same faces broad triangles."""
    import bmesh  # noqa: PLC0415
    bm = bmesh.new()
    bm.from_mesh(made.data)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4], quad_method="BEAUTY", ngon_method="BEAUTY")
    bm.to_mesh(made.data)
    bm.free()


def land(name: str, ground: dict) -> bpy.types.Object:
    """The ground behind the walls. Its material's name gives it the sim's close-up of the ground (sim/src/groundDetail.js)."""
    x0, y0, x1, y1 = ground["box"]
    earth, g, points = material(f"red_ground_near_port_{name}", image=DATA / f"{name}_ground.jpg", rough=0.95), Builder(), np.array(ground["points"])
    g.add_verts(points)
    uv = (points[:, :2] - (x0, y0)) / (x1 - x0, y1 - y0)
    for quad in ground["quads"]:
        g.face(quad, earth, [tuple(uv[i]) for i in quad])
    made = g.to_object(f"port_{name}_ground")
    for face in made.data.polygons:
        face.use_smooth = True
    return made


PARTS = {"mouth": "The cut at the Transbay Tube's Oakland mouth", "macarthur": "The cut where the Oakland tunnel ends by MacArthur",
         "macarthur_north": "The fill and walls under the tracks that climb away north of MacArthur"}


def export(name: str, objects: list[bpy.types.Object], s0: float, s1: float, title: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    MODELS_D.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.glb"
    bpy.ops.object.select_all(action="DESELECT")
    for o in objects:
        o["s0"], o["s1"] = s0, s1
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_image_format="AUTO",
                              export_jpeg_quality=85, export_extras=True, export_cameras=False, export_lights=False, export_animations=False)
    entry = {"url": f"sf/port/{path.name}", "kind": "above_ground", "name": title, "s0": s0, "s1": s1}
    (MODELS_D / f"port_{name}.json").write_text(json.dumps(entry, indent=1) + "\n")
    print(f"[port] wrote {path} ({path.stat().st_size / 1e6:.2f} MB), {sum(len(o.data.polygons) for o in objects)} faces", flush=True)


def main() -> None:
    for name in ARGS:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        export(name, *cut(name), PARTS[name])


if __name__ == "__main__":
    main()
