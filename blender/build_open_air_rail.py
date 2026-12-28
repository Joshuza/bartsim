"""Build the railroads beside BART from pipeline/open_air_rail.py's plan: at Richmond the Union Pacific
Martinez Subdivision's tracks, the Amtrak island platform with its canopy, lift tower and lamp posts,
the chain-link fences and BART's Richmond Yard at a lower detail; at West Oakland the Niles
Subdivision's main and the yard and spur tracks. One glTF file per CELL_M of BART's track, each with its
own model entry, so the sim loads only those near the train.

Run headless, one Blender at a time:
  /Applications/Blender.app/Contents/MacOS/Blender --background \
      --python blender/build_open_air_rail.py -- --stretch red_north [--check]

Reads  data/open_air/<stretch>/rail.json and the trackbed texture data/above_ground/tex/ballast.jpg.
Writes assets/sf/open_air/rail_<stretch>_s<s0>.glb and assets/sf/models.d/open_air_rail_<stretch>_s<s0>.json.
       With --fences: OpenStreetMap's fences of any stretch (data/open_air/<stretch>/fences.json, pipeline/osm_fences.py)
       as fence_<stretch>_s<s0>.glb and open_air_fence_<stretch>_s<s0>.json.

Track near BART (within NEAR_M) is drawn as blender/build_track.py lays BART's: a ballast prism of its
section, a tie every TIE_PITCH and two rails swept along the bed. Farther out, and in the yard, it is
the ballast, the rail heads and flat ties (pipeline/tie_tops.py). Dimensions:
  Rail: Union Pacific lays 136 lb rail on its main lines; the AREMA 136RE section is 7 5/16 in tall
    with a 6 in base and a 2 15/16 in head (AREMA Manual for Railway Engineering, chapter 4).
  Ties: 7 in by 9 in by 8 ft 6 in wood ties at 19.5 in centres, the Class I standard (Railway Tie
    Association, "Tie Guide"). The photos of 2013 at subwaynut.com/california/amtrak/richmond (1, 4
    and 13) show dark wood ties on grey ballast.
  Gauge: OSM's gauge tag, 1435 mm on the Martinez Subdivision and 1676 mm in BART's yard.
  Platform: its outline and top from OSM and the lidar; a 24 in yellow detectable warning along the
    edges (ADA Standards 705 and 810.5.2). The lidar's top lies 0.18 m over the rails beside it, the
    8 in that California's PUC Code section 99319 and the Capitol Corridor's station policy give.
  Canopy: its plan and height from the lidar (48 m by 5.9 m, 4.3 m over the platform in the middle
    and 4.5 m at the edges, gently concave). Teal trusses and fascia over cream slats on square cream
    columns, from the photos; the columns' spacing is COLUMN_EVERY, as blender/build_red_stations.py.
Colours are the photos' halved in linear light, as the sim's daylight is about twice the film's
(pipeline/open_air_ground.py's header).
Frames: x east, y north, z up (NAVD88 metres), as every model of the line.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / "pipeline")]
import tie_tops  # noqa: E402
from build_above_ground import Builder, material, prism  # noqa: E402
from clear_of_tracks import ground_at  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OPEN_TEX = ROOT / "data" / "above_ground" / "tex"
# RAIL_STAGE: write the files and their models.d entries into this folder instead, to look at them before installing.
STAGE = Path(os.environ["RAIL_STAGE"]) if os.environ.get("RAIL_STAGE") else None
OUT = STAGE or ROOT / "assets" / "sf" / "open_air"
MODELS_D = STAGE or ROOT / "assets" / "sf" / "models.d"
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
IN = 0.0254

RAIL_H, RAIL_BASE, RAIL_HEAD, RAIL_WEB = 7.3125 * IN, 6 * IN, 2.9375 * IN, 0.6875 * IN  # 136RE
HEAD_DEPTH, BASE_DEPTH = 1.6875 * IN, 1.0 * IN  # 136RE
PLATE_M = 0.02  # ASSUMED tie plate under the rail
TIE_PITCH, TIE_LENGTH, TIE_WIDTH, TIE_DEPTH = 19.5 * IN, 102 * IN, 9 * IN, 7 * IN
# build_track.py's ballast section (ASSUMED there), measured from the tie top here
BALLAST = [(2.60, -0.75), (1.75, -0.05), (-1.75, -0.05), (-2.60, -0.75)]
LOW_BALLAST = [(1.9, -0.45), (1.5, -0.05), (-1.5, -0.05), (-1.9, -0.45)]
# The fill's shoulders carried on down at the ballast's own slope: the ground tiles' 10 m cells sit up to
# about a metre under the lidar's bare earth the bed was measured on, and without them the yard tracks at
# West Oakland stood on the ground as ballast boxes (seen at s 17790).
SKIRT = {False: ([(4.10, -2.00), (2.60, -0.75)], [(-2.60, -0.75), (-4.10, -2.00)]),
         True: ([(3.40, -1.70), (1.90, -0.45)], [(-1.90, -0.45), (-3.40, -1.70)])}
# ASSUMED: a 1 m concrete deck under a bridge's ballast, with a curb each side that holds it, 1 cm under the ballast's top
DECK = [(2.35, -0.6), (2.35, -0.06), (2.6, -0.06), (2.6, -1.8), (-2.6, -1.8), (-2.6, -0.06), (-2.35, -0.06), (-2.35, -0.6)]
AIR_M = 1.7  # a bed this far over the drawn ground hangs in the air: the skirt below reaches down 1.7 to 2 m
DECK_ON_M = 40.0  # a bridge's deck runs on this far past OpenStreetMap's bridge at most, while the bed hangs in the air
FENCE_M = 1.83  # ASSUMED: the common 6 ft chain-link right-of-way fence
COLUMN_EVERY = 9.0  # ASSUMED, as build_red_stations.py
COLUMN_W, COLUMN_ROW = 0.6, 1.6  # ASSUMED from photo 1: a column each side of the stairs
ROOF_T, FASCIA_M = 0.25, 0.5  # ASSUMED
SHELTER = (2.4, 12.0, 2.6)  # ASSUMED from photos 1 and 4: the glazed stairs and waiting room, width, length, height
LAMP_W = 0.15
CELL_M = 250.0  # see build()
CHUNK_PTS = 40  # a track is cut into pieces of 100 m, each in the cell of its first point


def log(*a: object) -> None:
    print("[rail]", *a, flush=True)


def frame(p: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Arclength, unit tangent and left normal at each point of a polyline (n, 2+)."""
    t = np.gradient(p[:, :2], axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1))]
    return run, t, np.column_stack([-t[:, 1], t[:, 0]])


def sweep(b: Builder, p: np.ndarray, z: np.ndarray, profile: list[tuple[float, float]], mat, tex_m: float = 1.0) -> None:
    """A strip of quads along the polyline p for each edge of the profile ((left, up) points)."""
    run, _, n = frame(p)
    prof = np.array(profile, float)
    rows = [np.column_stack([p[:, :2] + lat * n, z + up]) for lat, up in prof]
    first = b.add_verts(np.vstack(rows))
    m = len(p)
    across = np.r_[0, np.cumsum(np.hypot(*np.diff(prof, axis=0).T))]
    for j in range(len(prof) - 1):
        for i in range(m - 1):
            a, c = first + j * m + i, first + (j + 1) * m + i
            b.face([a, c, c + 1, a + 1], mat, [(run[i] / tex_m, across[j] / tex_m), (run[i] / tex_m, across[j + 1] / tex_m),
                                              (run[i + 1] / tex_m, across[j + 1] / tex_m), (run[i + 1] / tex_m, across[j] / tex_m)])


def rail_profiles(x: float, low: bool) -> tuple[list, list]:
    """(body, head) polylines of one rail centred x left of the track, from the tie top."""
    top = RAIL_H + PLATE_M
    hw, bw, ww = RAIL_HEAD / 2, RAIL_BASE / 2, RAIL_WEB / 2
    if low:
        return [(x + hw, top - HEAD_DEPTH), (x + hw, top)], [(x + hw, top), (x - hw, top), (x - hw, top - HEAD_DEPTH)]
    side = [(bw, PLATE_M), (bw, PLATE_M + 0.01), (ww, PLATE_M + BASE_DEPTH), (ww, top - HEAD_DEPTH), (hw, top - HEAD_DEPTH), (hw, top)]
    left = [(x + a, h) for a, h in side]
    right = [(x - a, h) for a, h in reversed(side)]
    return left + [None] + right, [(x + hw, top), (x - hw, top)]


def ties(b: Builder, p: np.ndarray, z: np.ndarray, mat) -> None:
    run, t, n = frame(p)
    for at in np.arange(TIE_PITCH / 2, run[-1], TIE_PITCH):
        c = np.array([np.interp(at, run, p[:, 0]), np.interp(at, run, p[:, 1])])
        k = min(np.searchsorted(run, at), len(p) - 1)
        h = np.interp(at, run, z)
        u, v = t[k] * TIE_WIDTH / 2, n[k] * TIE_LENGTH / 2
        outline = np.array([c - u - v, c + u - v, c + u + v, c - u + v])
        prism(b, outline, np.full(4, h - TIE_DEPTH), np.full(4, h), mat, mat, lambda q: (q[0], q[1]))


def decked(tracks: list[dict], ground=ground_at) -> list[list[bool]]:
    """For each track, at which of its points it lies on a bridge's deck: OpenStreetMap's bridges, and past their ends as far as
    the bed hangs over the street's dip."""
    ends = [np.array(t["points"], float)[:, :2] for t in tracks if t["bridge"]]
    bridges = np.vstack(ends) if ends else np.zeros((0, 2))
    out = []
    for t in tracks:
        on = []
        for x, y, z, *_ in t["points"]:
            near = not t["bridge"] and len(bridges) and np.hypot(*(bridges - (x, y)).T).min() < DECK_ON_M
            under = ground(x, y) if near else None
            on.append(bool(t["bridge"] or under is not None and z - under > AIR_M))
        out.append(on)
    return out


def deck_ends(b: Builder, p: np.ndarray, z: np.ndarray, mat) -> None:
    """The deck's two closed ends, so nobody looks into it."""
    _, t, n = frame(p)
    for k, way in ((0, -1), (len(p) - 1, 1)):
        c = np.array([[*(p[k, :2] + lat * n[k]), z[k] + up] for lat, up in ((-2.6, -1.8), (2.6, -1.8), (2.6, -0.76), (-2.6, -0.76))])
        out = np.cross(c[1] - c[0], c[2] - c[0])[:2] @ t[k] * way > 0
        i = b.add_verts(c if out else c[::-1])
        b.face([i, i + 1, i + 2, i + 3], mat, [(0, 0), (1.3, 0), (1.3, 0.26), (0, 0.26)])


def track(b: Builder, t: dict, mats: dict) -> None:
    """One track: full detail where it is near BART and not in the yard, the low one elsewhere."""
    p = np.array(t["points"], float)
    full = (p[:, 4] > 0) & (t["kind"] != "yard")
    x = t["gauge"] / 2000 + RAIL_HEAD / 2
    deck = np.array(t.get("deck", [t["bridge"]] * len(p)))
    cuts = np.flatnonzero(np.diff(full.astype(int)) | np.diff(deck.astype(int))) + 1
    for a, c in zip(np.r_[0, cuts], np.r_[cuts, len(p)]):
        lo, hi = max(a - 1, 0), c  # runs share their end point so the track has no gap
        q, z, low = p[lo:hi], p[lo:hi, 2], not full[a]
        if len(q) < 2:
            continue
        sweep(b, q, z, LOW_BALLAST if low and not deck[a] else BALLAST, mats["ballast"])
        if not deck[a]:
            for shoulder in SKIRT[low]:
                sweep(b, q, z, shoulder, mats["ballast"])
        if deck[a]:
            sweep(b, q, z, DECK, mats["deck"], 4.0)
            deck_ends(b, q, z, mats["deck"])
        if not low:
            ties(b, q, z, mats["tie"])
        for side in (1, -1):
            body, head = rail_profiles(side * x, low)
            for part in (body[: body.index(None)], body[body.index(None) + 1:]) if None in body else (body,):
                sweep(b, q, z, part, mats["rust"])
            sweep(b, q, z, head, mats["head"])


def box(b: Builder, c: np.ndarray, u: np.ndarray, v: np.ndarray, z0: float, z1: float, mat) -> None:
    """An upright box centred c with half-axes u and v."""
    prism(b, np.array([c - u - v, c + u - v, c + u + v, c - u + v]), np.full(4, z0), np.full(4, z1), mat, mat, lambda q: (q[0], q[1]))


def canopy(b: Builder, plat: dict, mats: dict) -> None:
    """The concave roof on its columns and the glazed shelter under it (see the header)."""
    c = np.array(plat["canopy"]["corners"], float)
    e01, e12 = c[1] - c[0], c[2] - c[1]
    along, across = (e12, e01) if np.linalg.norm(e12) > np.linalg.norm(e01) else (e01, e12)
    length, width = np.linalg.norm(along), np.linalg.norm(across)
    ua, uw = along / length, across / width
    mid = c.mean(axis=0)
    edge, low, top = plat["canopy"]["edge"], plat["canopy"]["mid"], plat["top"]
    xs = np.linspace(-width / 2, width / 2, 7)
    roof_z = low + (edge - low) * (2 * xs / width) ** 2
    spine = np.array([mid - ua * length / 2, mid + ua * length / 2])
    # the sweep's left normal of the spine is +uw or -uw; build the profile in the spine's own frame
    n = frame(spine)[2][0]
    sgn = 1.0 if n @ uw > 0 else -1.0
    zero = np.zeros(2)
    sweep(b, spine, zero, [(sgn * x, z) for x, z in zip(xs, roof_z)], mats["teal"], 2.0)
    sweep(b, spine, zero, [(sgn * x, z - ROOF_T) for x, z in zip(xs[::-1], roof_z[::-1])], mats["cream"], 2.0)
    for x in (xs[0], xs[-1]):  # the fascia along each long edge
        sweep(b, spine, zero, [(sgn * x, edge), (sgn * x, edge - FASCIA_M)][:: 1 if x > 0 else -1], mats["teal"], 2.0)
    for k in np.arange(-length / 2 + 2.0, length / 2 - 1.0, COLUMN_EVERY):
        for side in (-1, 1):
            h = low + (edge - low) * (2 * COLUMN_ROW / width) ** 2 - ROOF_T
            box(b, mid + ua * k + uw * side * COLUMN_ROW, ua * COLUMN_W / 2, uw * COLUMN_W / 2, top, h, mats["cream"])
    w, l_, h = SHELTER
    box(b, mid, ua * l_ / 2, uw * w / 2, top, top + h, mats["glass"])


def platform(b: Builder, plat: dict, mats: dict) -> None:
    ring, top = np.array(plat["ring"], float), plat["top"]
    prism(b, ring, np.full(len(ring), top - 1.2), np.full(len(ring), top), mats["concrete"], mats["concrete"], lambda q: (q[0] / 2, q[1] / 2))
    for quad in plat["tactile"]:
        q = np.array(quad, float)
        k = b.add_verts(np.column_stack([q, np.full(4, top + 0.01)]))
        b.face([k, k + 1, k + 2, k + 3], mats["tactile"], [(0, 0), (1, 0), (1, 1), (0, 1)])
    canopy(b, plat, mats)
    if plat["tower"]:
        t = np.array(plat["tower"]["corners"], float)
        prism(b, t, np.full(4, top), np.full(4, plat["tower"]["top"]), mats["cream"], mats["teal"], lambda q: (q[0], q[1]))
    for x, y in plat["lamps"]:
        c = np.array([x, y])
        box(b, c, np.array([LAMP_W / 2, 0]), np.array([0, LAMP_W / 2]), top, plat["lamp_top"] - 0.3, mats["lamp"])
        box(b, c, np.array([0.2, 0]), np.array([0, 0.2]), plat["lamp_top"] - 0.3, plat["lamp_top"], mats["lamp"])


# Chain link (Cab Cam 451 s at Richmond: wire mesh on posts with a top rail): 2 in diamonds of 9 gauge
# galvanized wire (Chain Link Fence Manufacturers Institute, product manual), drawn into an alpha mask so
# it reads as mesh, not as the flat grey screen a uniform 30% alpha gave (line audit, Richmond).
MESH_M, WIRE_M, MESH_PX = 0.0508, 0.0038, 64


def chainlink_image() -> bpy.types.Image:
    """One 2 in diamond, tiling, as an RGBA image: grey wire, clear between."""
    u, v = np.meshgrid(np.arange(MESH_PX) + 0.5, np.arange(MESH_PX) + 0.5)
    a, c = (u + v) / MESH_PX % 1.0, (u - v) / MESH_PX % 1.0
    half = WIRE_M / MESH_M / 2 * 1.41  # the diagonal wires' width across the tile
    wire = (np.minimum(a, 1 - a) < half) | (np.minimum(c, 1 - c) < half)
    img = bpy.data.images.new("oa_rail_chainlink", MESH_PX, MESH_PX, alpha=True)
    px = np.zeros((MESH_PX, MESH_PX, 4), np.float32)
    px[..., :3] = 0.55
    px[..., 3] = wire.astype(np.float32)
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = str(OPEN_TEX / "chainlink.png")
    img.file_format = "PNG"
    img.save()
    return img


def fence(b: Builder, f: dict, mats: dict) -> None:
    """Posts at every point, a top rail, and the chain-link mesh between them (MESH_M a tile)."""
    p = np.array(f["points"], float)
    run = 0.0
    for i in range(len(p) - 1):
        a, c = p[i], p[i + 1]
        n = float(np.linalg.norm((c - a)[:2]))
        # the mesh stops under the top rail, not inside it: its faces 2 cm from the rail's would flicker
        top = FENCE_M - 0.04
        k = b.add_verts(np.array([a, c, c + [0, 0, top], a + [0, 0, top]]))
        u0, u1, v1 = run / (2 * MESH_M), (run + n) / (2 * MESH_M), top / (2 * MESH_M)
        b.face([k, k + 1, k + 2, k + 3], mats["chainlink"], [(u0, 0), (u1, 0), (u1, v1), (u0, v1)])
        run += n
        # the rail climbs with the mesh: a level one lay across it on every slope
        d = (c - a)[:2] / max(n, 1e-6)
        side, foot = np.array([-d[1], d[0]]) * 0.02, np.array([a[2], c[2], c[2], a[2]])
        prism(b, np.array([a[:2] - side, c[:2] - side, c[:2] + side, a[:2] + side]), foot + FENCE_M - 0.04, foot + FENCE_M, mats["post"], mats["post"], lambda q: (q[0], q[1]))
    for a in p:
        box(b, a[:2], np.array([0.03, 0]), np.array([0, 0.03]), a[2], a[2] + FENCE_M + 0.05, mats["post"])


def chainlink_material() -> bpy.types.Material:
    mat = material("oa_rail_chainlink", (1.0, 1.0, 1.0), rough=0.6, metal=0.5, alpha_clip=True, double=True)
    nt = mat.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = chainlink_image()
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    return mat


TIES = {"wood": (0.045, 0.038, 0.032),  # creosoted, photos 4 and 13
        "concrete": (0.42, 0.40, 0.37)}  # Caltrain's, as the Millbrae model's own beside its platform


def materials(tie: str = "wood") -> dict:
    return {
        "ballast": material("oa_rail_ballast", image=OPEN_TEX / "ballast.jpg", rough=1.0),
        "tie": material("oa_rail_tie" if tie == "wood" else f"oa_rail_tie_{tie}", TIES[tie], rough=0.9),
        "head": material("oa_rail_head", (0.36, 0.27, 0.21), rough=0.55, metal=0.5),  # build_track steel_running_open
        "rust": material("oa_rail_rust", (0.12, 0.088, 0.062), rough=0.85),  # build_track steel_rust_open
        "deck": material("oa_rail_deck", (0.15, 0.145, 0.13), rough=0.9),  # open_air_freeway's concrete albedo
        "concrete": material("oa_rail_platform", (0.29, 0.29, 0.27), rough=0.9),
        "tactile": material("oa_rail_tactile", (0.36, 0.20, 0.01), rough=0.7),
        "teal": material("oa_rail_teal", (0.03, 0.13, 0.10), rough=0.5, metal=0.3, double=True),
        "cream": material("oa_rail_cream", (0.34, 0.30, 0.23), rough=0.8, double=True),
        "glass": material("oa_rail_glass", (0.62, 0.68, 0.70), rough=0.1, double=True, alpha=0.4),  # as the walls' panels
        "lamp": material("oa_rail_lamp", (0.36, 0.36, 0.35), rough=0.6),
        "chainlink": chainlink_material(),
        "post": material("oa_rail_post", (0.30, 0.30, 0.30), rough=0.5, metal=0.6),
    }


def build(plan: dict) -> dict[int, list[bpy.types.Object]]:
    """Objects by CELL_M of BART's track (each piece goes by the s of its start, as rail.json measures
    it), so each file streams on its own and the optimizer's quantization (1/65535 of a mesh's largest
    side, sim/scripts/optimize-models.mjs) stays at a few millimetres on the rails."""
    mats = materials(plan.get("tie", "wood"))
    cells: dict[int, Builder] = {}

    def at(s: float) -> Builder:
        return cells.setdefault(int(s // CELL_M), Builder())

    for t, on in zip(plan["tracks"], decked(plan["tracks"])):
        pts, ss = t["points"], t["s"]
        for a in range(0, len(pts) - 1, CHUNK_PTS):
            part = pts[a:a + CHUNK_PTS + 1]  # chunks share their end point
            track(at(ss[a]), {**t, "points": part, "deck": on[a:a + CHUNK_PTS + 1]}, mats)
    for cell, boards in tie_tops.rail_plan(plan, CELL_M, CHUNK_PTS).items():  # under the low tracks
        b = cells[cell]
        for corners in boards:
            i = b.add_verts(corners)
            b.face([i, i + 1, i + 2, i + 3], mats["tie"], [tuple(c[:2]) for c in corners])
    if plan.get("platform"):
        platform(at(plan["platform"].get("s", plan["s0"])), plan["platform"], mats)
    for f in plan["fences"]:
        fence(at(f.get("s", plan["s0"])), f, mats)
    out = {}
    for k, b in sorted(cells.items()):
        obj = b.to_object(f"open_air_{plan.get('kind', 'rail')}_{plan['stretch']}_s{k * CELL_M:.0f}")
        if obj is not None:
            obj["s0"], obj["s1"] = k * CELL_M, (k + 1) * CELL_M
            out[k] = [obj]
    log(f"{len(plan['tracks'])} tracks, {len(plan['fences'])} fences, {len(out)} files, {sum(len(b.faces) for b in cells.values())} faces")
    return out


def export(plan: dict, cells: dict[int, list[bpy.types.Object]]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    stretch, kind = plan["stretch"], plan.get("kind", "rail")
    for old in [*OUT.glob(f"{kind}_{stretch}_s*.glb"), *MODELS_D.glob(f"open_air_{kind}_{stretch}_s*.json")]:
        old.unlink()  # this stretch's files from an earlier build: one whole file, or other cells
    known = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    total = 0.0
    for k, objs in cells.items():
        s0, s1 = k * CELL_M, (k + 1) * CELL_M
        path = OUT / f"{kind}_{stretch}_s{s0:.0f}.glb"
        bpy.ops.object.select_all(action="DESELECT")
        for obj in objs:
            obj.select_set(True)
        wanted = dict(filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_texcoords=True,
                      export_normals=True, export_materials="EXPORT", export_image_format="AUTO", export_jpeg_quality=85,
                      export_extras=True, export_apply=False, export_cameras=False, export_lights=False, export_animations=False)
        bpy.ops.export_scene.gltf(**{k_: v for k_, v in wanted.items() if k_ in known})
        route = {"route": plan["route"]} if plan.get("route") else {}
        entry = {"url": f"sf/open_air/{path.name}", "kind": "above_ground", **route,
                 "name": f"{'Fences' if kind == 'fence' else 'Railroad'} beside BART ({stretch}), s {s0:.0f} to {s1:.0f}", "s0": s0, "s1": s1}
        (MODELS_D / f"open_air_{kind}_{stretch}_s{s0:.0f}.json").write_text(json.dumps(entry, indent=1) + "\n")
        total += path.stat().st_size / 1e6
    log(f"wrote {len(cells)} files for {stretch}, {total:.2f} MB")


def check() -> None:
    """A straight 10 m track near BART: rails at the gauge, tie tops at the bed, ties every 19.5 in."""
    mats = {k: None for k in ("ballast", "tie", "head", "rust", "deck")}
    b = Builder()
    pts = [[x, 0.0, 5.0, 4.0, True] for x in np.linspace(0, 10, 5)]
    track(b, {"points": pts, "kind": "main", "gauge": 1435, "bridge": False}, mats)
    v = np.vstack(b.verts)
    heads = v[np.isclose(v[:, 2], 5.0 + RAIL_H + PLATE_M)]
    assert np.isclose(np.ptp(heads[:, 1]), 1.435 + 2 * RAIL_HEAD), "the gauge is between the heads' inner faces"
    assert np.isclose(v[:, 2].max(), 5.0 + RAIL_H + PLATE_M)
    assert np.isclose(v[:, 2], 5.0 - TIE_DEPTH).sum() == 4 * 20, "20 ties on 10 m at 19.5 in"
    b = Builder()
    track(b, {"points": [p[:4] + [False] for p in pts], "kind": "yard", "gauge": 1676, "bridge": True}, mats)
    v = np.vstack(b.verts)
    assert np.isclose(v[:, 2].min(), 5.0 - 1.8), "a bridge has its deck"
    side = v[np.isclose(np.abs(v[:, 1]), 2.6)]
    assert np.isclose(side[:, 2].max(), 5.0 - 0.06), "and its side hides the gravel"
    line = lambda x0, x1, bridge: {"points": [[float(x), 0.0, 5.0, 4.0, True] for x in range(x0, x1 + 1, 2)], "bridge": bridge}  # noqa: E731
    dip = lambda x, y: 0.0 if abs(x) < 20 else 4.5  # noqa: E731  a street's dip twice as wide as the bridge over it
    before, over, after = decked([line(-60, -10, False), line(-10, 10, True), line(10, 60, False)], dip)
    assert all(over) and sum(before) == sum(after) == 5 and before[-1] and after[0], "the deck reaches across the dip and no farther"
    assert not any(decked([line(-60, 60, False)], dip)[0]), "without a bridge there is no deck"
    b = Builder()
    fence(b, {"points": [[0.0, 0.0, 5.0], [3.0, 0.0, 6.0]]}, {"chainlink": None, "post": None})
    mesh, rail = b.verts[0], b.verts[1]
    assert np.isclose(max(mesh[mesh[:, 0] > 2.9][:, 2]), min(rail[rail[:, 0] > 2.9][:, 2])), "the top rail lies on the mesh's edge up a slope"


def main() -> None:
    if "--check" in ARGS:
        check()
        log("checks pass")
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    stretch = ARGS[ARGS.index("--stretch") + 1] if "--stretch" in ARGS else "red_north"
    # --fences: OpenStreetMap's fences along the rest of the line (pipeline/osm_fences.py), as fence_<stretch>_s*.glb.
    fences = "--fences" in ARGS
    plan_path = ROOT / "data" / "open_air" / stretch / ("fences.json" if fences else "rail.json")
    script = "osm_fences.py" if fences else "open_air_rail.py"
    from fresh import require_fresh  # noqa: PLC0415
    require_fresh([plan_path], ROOT / "pipeline" / script, f"pipeline/{script} --stretch {stretch}")
    plan = {**json.loads(plan_path.read_text()), "kind": "fence" if fences else "rail"}
    export(plan, build(plan))


if __name__ == "__main__":
    main()
