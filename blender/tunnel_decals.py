"""Stains, water streaks, rust runs and soot on the tunnel lining, as see-through patches laid a
few centimetres inside it, so long stretches of the repeating kit stop looking stamped.

decal_atlas draws the patches procedurally (smoothed random noise, no photographs or generated
images): eight cells of 256 x 512 px in one 1024 x 1024 RGBA texture, top of each cell = higher up
the wall. decal_material is a blended glTF material that darkens what is behind it (its own
light is a small fraction of the lining's). decals lays patches along one stretch of one kit at
random but repeatable places (the random generator is seeded by the stretch's start), each cell
only where it belongs: streaks and stains on the walls, soot on the crown and ceiling, splash low
down, rust only on the steel lining. [LOOK] density and darkness set by eye against the film.

Imported by tunnel_layout.py. Writes data/tunnel_kit/tex/decals.png.
"""
import math

import bpy
import numpy as np

from tunnel_common import (
    BORE_LEFT, BORE_R, BORE_UP, BOX_LEFT, BOX_RIGHT, BOX_TOP, EMIT_MEDIAN, FLOOR, PIER_LEFT, TEX_DIR, Track, WALK_TOP,
    WIDE_LEFT,
)
from tunnel_geometry import link

CELL_W, CELL_H, COLS, ROWS = 256, 512, 4, 2
INSET = 0.035  # metres inside the lining (inside the steel flange tips), clear of depth fighting at range
# [FILM] the boxes are the most stained; the bores were raised from 24 and 30
# (the film's concrete bore past Glen Park, ref/t1298.5.jpg, is dark-streaked all along)
PER_100M = {"steel": 36, "concrete": 55, "box": 70, "wide": 60}
# cell index: (name, colour, where it goes, along-the-tunnel length range m, up-the-wall height range m)
CELLS = [("water streak", (0.10, 0.09, 0.08), "wall", (0.4, 1.0), (1.2, 2.6)),
         ("wide water streak", (0.12, 0.11, 0.09), "wall", (0.8, 1.8), (1.5, 2.8)),
         ("rust run", (0.26, 0.12, 0.05), "rust", (0.4, 1.0), (1.0, 2.2)),
         ("soot", (0.05, 0.05, 0.05), "crown", (2.0, 5.0), (1.2, 2.4)),
         ("stain", (0.12, 0.11, 0.09), "wall", (0.8, 2.0), (0.6, 1.4)),
         ("stain", (0.10, 0.09, 0.07), "wall", (1.0, 2.5), (0.8, 1.6)),
         ("splash", (0.07, 0.06, 0.05), "low", (1.5, 4.0), (0.6, 1.0)),
         ("leak", (0.09, 0.08, 0.07), "wall", (0.6, 1.4), (1.0, 2.0))]


def smooth_noise(rng: np.random.Generator, h: int, w: int, r: int) -> np.ndarray:
    """Uniform noise box-blurred three times (close to a Gaussian of radius r), scaled to 0..1."""
    a = rng.random((h + 6 * r, w + 6 * r))
    for _ in range(3):
        for axis in (0, 1):
            c = np.cumsum(a, axis=axis)
            a = (np.take(c, range(2 * r, a.shape[axis]), axis=axis) - np.take(c, range(0, a.shape[axis] - 2 * r), axis=axis)) / (2 * r)
    a = a[:h, :w]
    return (a - a.min()) / max(a.max() - a.min(), 1e-6)


def streaks(rng: np.random.Generator, count: int, width: tuple[float, float]) -> np.ndarray:
    """Runs of water down a cell: thin vertical lines from near the top, fading to random lengths."""
    y = np.linspace(0, 1, CELL_H)[:, None]
    x = np.arange(CELL_W)[None, :]
    out = np.zeros((CELL_H, CELL_W))
    for _ in range(count):
        cx, wd, length, start = rng.uniform(40, CELL_W - 40), rng.uniform(*width), rng.uniform(0.4, 1.0), rng.uniform(0.0, 0.15)
        fade = np.clip((y - start) / 0.05, 0, 1) * np.clip(1 - (y - start) / length, 0, 1) ** 0.7
        out = np.maximum(out, np.exp(-((x - cx) / wd) ** 2) * fade * rng.uniform(0.5, 1.0))
    return out


def decal_atlas() -> np.ndarray:
    """The eight cells, [1024, 1024, 4] RGBA rows top down; alpha is how much a cell darkens."""
    rng = np.random.default_rng(7)
    yy, xx = np.mgrid[0:CELL_H, 0:CELL_W]
    u, v = (xx + 0.5) / CELL_W * 2 - 1, (yy + 0.5) / CELL_H * 2 - 1  # -1..1 across and down the cell
    edge = np.clip((1 - np.abs(u)) / 0.25, 0, 1) * np.clip((1 - np.abs(v)) / 0.1, 0, 1)
    texture = smooth_noise(rng, CELL_H, CELL_W, 6)
    alphas = [streaks(rng, 5, (2, 6)) * (0.5 + 0.5 * texture),
              np.clip(streaks(rng, 9, (5, 16)) * 1.2, 0, 1) * (0.4 + 0.6 * texture),
              streaks(rng, 6, (2, 7)) * (0.6 + 0.4 * texture),
              np.clip(smooth_noise(rng, CELL_H, CELL_W, 30) * 1.6 - 0.4, 0, 1) * np.clip(1 - u ** 2 - v ** 2, 0, 1),
              np.clip(smooth_noise(rng, CELL_H, CELL_W, 24) * 2.2 - 1.0, 0, 1) * np.clip(1.2 - u ** 2 - v ** 2, 0, 1),
              np.clip(smooth_noise(rng, CELL_H, CELL_W, 40) * 2.0 - 0.8, 0, 1) * np.clip(1.2 - u ** 2 - v ** 2, 0, 1),
              np.clip((v + 0.2 * smooth_noise(rng, CELL_H, CELL_W, 20) - 0.1) * 1.8, 0, 1),
              np.maximum(np.clip(1 - (u ** 2 + (v + 0.6) ** 2 * 4), 0, 1) * texture, streaks(rng, 4, (2, 5)) * (v > -0.5))]
    atlas = np.zeros((ROWS * CELL_H, COLS * CELL_W, 4))
    for i, ((_, colour, *_), alpha) in enumerate(zip(CELLS, alphas)):
        r, c = divmod(i, COLS)
        cell = atlas[r * CELL_H:(r + 1) * CELL_H, c * CELL_W:(c + 1) * CELL_W]
        cell[..., :3] = np.array(colour) * (0.8 + 0.4 * texture[..., None])
        cell[..., 3] = np.clip(alpha * edge, 0, 1) * 0.9
    return atlas


def decal_material() -> bpy.types.Material:
    """Blended material over the atlas: base colour and alpha from it, and a little of the lining's
    light so a rust run reads brown on the lit wall (the section tint scales it later)."""
    path = TEX_DIR / "decals.png"
    atlas = decal_atlas()
    img = bpy.data.images.new("tunnel_decals", atlas.shape[1], atlas.shape[0], alpha=True)
    img.pixels.foreach_set(atlas[::-1].astype(np.float32).ravel())
    img.filepath_raw, img.file_format = str(path), "PNG"
    img.save()
    mat = bpy.data.materials.new("tunnel_decals")
    mat.use_nodes = True
    t = mat.node_tree
    bsdf = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")
    tex = t.nodes.new("ShaderNodeTexImage")
    tex.image = img
    t.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    t.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    t.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = EMIT_MEDIAN  # the lining's typical light, not its pools
    bsdf.inputs["Roughness"].default_value = 0.8
    mat.surface_render_method = "BLENDED"
    mat.use_backface_culling = False
    return mat


def surface(kind: str) -> list[tuple[np.ndarray, str]]:
    """Where decals may go in a kit's section, as (polyline in (left, up) already moved INSET
    inside the lining, zone) pieces; zones: wall, crown, low."""
    if kind in ("steel", "concrete"):
        r = BORE_R - INSET

        def arc(d0: float, d1: float) -> np.ndarray:
            return np.array([(BORE_LEFT + r * math.cos(math.radians(d)), BORE_UP + r * math.sin(math.radians(d)))
                             for d in np.linspace(d0, d1, max(2, int(abs(d1 - d0) / 6)))])
        low_left = math.degrees(math.asin((WALK_TOP + 0.15 - BORE_UP) / r))
        return [(arc(low_left, 62), "wall"), (arc(62, 118), "crown"), (arc(118, 200), "wall"), (arc(200, 228), "low")]
    left = BOX_LEFT if kind == "box" else WIDE_LEFT
    i = INSET
    return [(np.array([(left - i, WALK_TOP + 0.15 if kind == "box" else FLOOR + 0.9), (left - i, BOX_TOP - 0.3)]), "wall"),
            (np.array([(min(left, PIER_LEFT) - i - 0.3, BOX_TOP - i), (BOX_RIGHT + i + 0.3, BOX_TOP - i)]), "crown"),
            (np.array([(BOX_RIGHT + i, BOX_TOP - 0.3), (BOX_RIGHT + i, FLOOR + 0.9)]), "wall"),
            (np.array([(BOX_RIGHT + i, FLOOR + 0.9), (BOX_RIGHT + i, FLOOR + 0.05)]), "low")]


def along_polyline(line: np.ndarray, d: np.ndarray) -> np.ndarray:
    """Points at distances d along a polyline."""
    cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
    return np.column_stack([np.interp(d, cum, line[:, k]) for k in range(2)])


def decals(track: Track, kind: str, a: float, b: float, material: bpy.types.Material, name: str,
           far_shift=None, shape=None) -> bpy.types.Object | None:
    """Decal patches along [a, b] of one kit, as one mesh object (None when the stretch is too
    short). far_shift(s) moves the wide kit's far wall out and shape the whole outline, as in tunnel_geometry.sweep."""
    rng = np.random.default_rng(int(a * 10) % 2**32)
    count = rng.poisson(PER_100M[kind] * (b - a) / 100)
    pieces = surface(kind)
    lengths = [float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum()) for p, _ in pieces]
    allowed = [i for i, c in enumerate(CELLS) if c[2] != "rust" or kind == "steel"]
    verts, faces, uvs = [], [], []
    for _ in range(count):
        cell = int(rng.choice(allowed))
        _, _, zone, long_range, high_range = CELLS[cell]
        zone = "wall" if zone == "rust" else zone
        choices = [k for k, (_, z) in enumerate(pieces) if z == zone]
        k = int(rng.choice(choices))
        line, length = pieces[k][0], lengths[k]
        along, high = rng.uniform(*long_range), min(rng.uniform(*high_range), length)
        s0 = rng.uniform(a + 0.5, max(a + 0.6, b - along - 0.5))
        if s0 + along > b - 0.2:
            continue
        top_first = line[0, 1] > line[-1, 1] or zone == "crown"  # where along the piece the wall is higher
        from_top = CELLS[cell][0] in ("water streak", "wide water streak", "rust run", "leak")  # runs start up high
        if from_top or zone == "low":  # streaks hang from the top of their wall, splash sits at the foot
            d0 = 0.0 if top_first == from_top else length - high
        else:
            d0 = rng.uniform(0, length - high)
        d = np.linspace(d0, d0 + high, max(2, int(high / 0.25) + 1))
        lu = along_polyline(line, d)
        ss = np.linspace(s0, s0 + along, max(2, int(along / 1.5) + 1))
        r, c = divmod(cell, COLS)
        base = len(verts)
        for i, s in enumerate(ss):
            _, lft, up = track.frame(float(s))
            p = track.pos(float(s))
            out = far_shift(float(s)) if far_shift is not None else 0.0
            moved = lu if shape is None else lu + np.column_stack(shape(np.full(len(lu), float(s)), lu[:, 0], lu[:, 1]))
            for j, (l_, u_) in enumerate(moved):
                verts.append(p + (l_ + (out if l_ > WIDE_LEFT - 0.5 else 0.0)) * lft + u_ * up)
                fu = i / (len(ss) - 1)
                fv = j / (len(lu) - 1)
                fv = 1 - fv if top_first else fv  # v = 1 at the top of the cell, which goes highest
                uvs.append(((c + 0.02 + 0.96 * fu) / COLS, 1 - (r + 1) / ROWS + (0.02 + 0.96 * fv) / ROWS))
        n = len(lu)
        faces += [(base + i * n + j, base + (i + 1) * n + j, base + (i + 1) * n + j + 1, base + i * n + j + 1)
                  for i in range(len(ss) - 1) for j in range(n - 1)]
    if not faces:
        return None
    origin = track.pos(a)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v - origin) for v in verts], [], faces)
    loop_vert = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", loop_vert)
    mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", np.array(uvs)[loop_vert].ravel())
    mesh.materials.append(material)
    obj = link(bpy.data.objects.new(name, mesh))
    obj.location = origin
    return obj
