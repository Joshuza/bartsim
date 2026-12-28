"""Build the Richmond Greenway's crossing over the line at s 39375, north of the I-80 tunnel.

    /Applications/Blender.app/Contents/MacOS/Blender --background \
        --python blender/build_greenway_underpass.py -- [--out FOLDER]

The Greenway (OSM way 35553237, a path for bikes and walkers) crosses both tracks on a concrete box: a flat roof about
9.5 m wide that meets the line at about 21 degrees, a wall on each bank, a wall between the tracks, and a tall
chain-link cage along the path on top. Banks carry the path up to it from both sides (pipeline/greenway_bank.py). From the cab it is a dark box about 27 m long. OSM draws the path as a 3 m bridge
and its line runs a few degrees off the box, so the box is taken from the lidar and the freeway model leaves the path out
(blender/build_open_air_freeway.py MODELLED).

Every size marked [LIDAR] was read from the half-metre grids of USGS 3DEP lidar (data/open_air/red_north/lidar_s39000.npz), [CABCAM] from BART's Cab Cam northbound,
and [ASSUMED] is a guess.

Places are (s, l, u): metres along the line, left of our track (south here) and over its rail, as
build_balboa_footbridge.py. Frames: x east, y north, z up (NAVD88 metres), as every model of the line.
Writes assets/sf/open_air/greenway_underpass.glb and its models.d entry.
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from above_ground_freeway import sweep_line  # noqa: E402
from build_above_ground import Builder, material  # noqa: E402
from build_balboa_footbridge import Line, bar  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
TEX_M = 4.0
BANKS = ROOT / "data" / "open_air" / "red_north" / "greenway_bank.json"  # and the picture of their ground beside it, by pipeline/greenway_bank.py
TOWARD_UP = 0.75  # how far the light sees the banks' slopes turned up: grass and loose earth do not go black facing away from a low sun (sim/src/lawns.js does it too)
MESH_M = 0.1016  # one repeat of chainlink.png, as build_open_air_walls.py

# The box's middle line: where it crosses our track, and how far along the line it moves for a metre to the left.
# [LIDAR] the roof's middle is at s 39367.5 three metres right and at s 39388.5 five metres left.
MID_S, ALONG_PER_LEFT = 39375.4, 2.625  # about 21 degrees to the line
HALF_ALONG = 13.3  # [LIDAR] half the roof, measured along the line: 27 m, so 9.5 m across the box
LEFT_END, RIGHT_END = 12.0, -10.0  # [LIDAR] where the roof meets the banks' tops, 3 to 4.5 m over the rail
ROOF_U = (4.15, 4.75)  # [LIDAR] top 4.4 to 4.8 over the rail; the slab's depth [ASSUMED]
FOOT_U = -1.0  # [LIDAR] the trackbed is 0.7 to 0.9 under the rail, our ground 0.8: every wall goes a little into it
WALL_T = 0.4  # [ASSUMED]
# The walls under the roof, by l: the banks' [LIDAR] (the cut walls of walls.json go on from them: the left one at
# s 39400 and l 6.9, the right one under the roof's corner at l -2.5 to -5), and the one between the tracks, which are
# 4.42 m apart here, in the middle [LIDAR]. Each runs the roof's length at its l.
BANK_LEFT, BANK_RIGHT, MIDDLE_L, MIDDLE_T = 7.0, -6.0, 2.21, 0.3
LEFT_WALL_TO = 39400.0  # where walls.json's left cut wall starts, at the same l: this one stops there
CAGE_HALF, CAGE_H, POST_STEP = 1.5, 3.4, 3.0  # [LIDAR] two fences 3 m apart along the path, their tops 8 to 8.5 m over the rail


def mid_s(l: float) -> float:
    return MID_S + ALONG_PER_LEFT * l


def slab(b: Builder, track: Line, corners: list[tuple[float, float]], u0: float, u1: float, mat) -> None:
    """A block between two heights over a quadrilateral of (s, l) corners, anticlockwise from above, with its top and bottom."""
    low, high = (track.at([(s, l, u) for s, l in corners]) for u in (u0, u1))
    first = b.add_verts(np.vstack([low, high]))
    for k in range(4):
        j = (k + 1) % 4
        w, h = np.linalg.norm(low[j] - low[k]) / TEX_M, (u1 - u0) / TEX_M
        b.face([first + k, first + j, first + 4 + j, first + 4 + k], mat, [(0, 0), (w, 0), (w, h), (0, h)])
    uv = [(p[0] / TEX_M, p[1] / TEX_M) for p in high[:, :2]]
    b.face([first + 4, first + 5, first + 6, first + 7], mat, uv)
    b.face([first + 3, first + 2, first + 1, first], mat, uv[::-1])


def box(s0: float, s1: float, l0: float, l1: float) -> list[tuple[float, float]]:
    """The four (s, l) corners of a box beside the track, anticlockwise from above (s runs west here, l south)."""
    return [(s0, l1), (s0, l0), (s1, l0), (s1, l1)]


def cage(b: Builder, track: Line, mesh, steel) -> None:
    """The two fences along the path on the roof, with a post every POST_STEP and a rail along each top."""
    for side in (-1, 1):
        # A line along the path side * CAGE_HALF from the roof's middle: measured along the line, that is further.
        shift = side * CAGE_HALF * math.hypot(ALONG_PER_LEFT, 1)
        line = track.at([(mid_s(l) + shift, l, ROOF_U[1]) for l in np.linspace(RIGHT_END, LEFT_END, 23)])
        sweep_line(b, line, [(0, 0), (0, CAGE_H)], mesh, MESH_M)
        r = 0.03
        sweep_line(b, line, [(r, CAGE_H - r), (r, CAGE_H + r), (-r, CAGE_H + r), (-r, CAGE_H - r), (r, CAGE_H - r)], steel, TEX_M)
        run = np.r_[0, np.cumsum(np.hypot(*np.diff(line[:, :2], axis=0).T))]
        for at in np.linspace(0, run[-1], int(run[-1] // POST_STEP) + 2):
            p = np.array([np.interp(at, run, line[:, k]) for k in range(3)])
            bar(b, p, p + [0, 0, CAGE_H], 0.035, steel)


def banks(b: Builder, mat) -> None:
    """The earth on both sides, as greenway_bank.py worked it out: a grid of places for each, of which only the cells marked seen are built."""
    data = json.loads(BANKS.read_text())
    west, south, east, north = data["box"]
    for bank in data["banks"]:
        points = np.array(bank["rows"])
        across = points.shape[1]
        first = b.add_verts(points)
        uv = [((x - west) / (east - west), (y - south) / (north - south)) for x, y, _ in points.reshape(-1, 3)]
        for i, k in zip(*np.nonzero(bank["seen"])):
            cell = [int(v) for v in (i * across + k, i * across + k + 1, (i + 1) * across + k + 1, (i + 1) * across + k)]
            (ax, ay), (bx, by) = (points.reshape(-1, 3)[cell[j], :2] - points.reshape(-1, 3)[cell[0], :2] for j in (1, 2))
            cell = cell if ax * by - ay * bx > 0 else cell[::-1]  # facing up
            for three in (cell[:3], [cell[0], *cell[2:]]):
                b.face([first + v for v in three], mat, [uv[v] for v in three])


def build() -> bpy.types.Object:
    track = Line()
    concrete = material("oa_freeway_concrete", image=ROOT / "data" / "open_air" / "tex" / "freeway_concrete.jpg", rough=0.9)  # this name keeps cars off it: pipeline/traffic_clear.py SOLID
    mesh = material("oa_wall_fence", image=ROOT / "data" / "above_ground" / "tex" / "chainlink.png", rough=0.6, metal=0.5, alpha_clip=True, double=True)
    steel = material("oa_wall_rail", (0.55, 0.56, 0.56), rough=0.4, metal=0.6, double=True)  # as build_open_air_walls.py's fences
    b = Builder()
    roof = [(mid_s(l) + d, l) for l, d in ((RIGHT_END, -HALF_ALONG), (RIGHT_END, HALF_ALONG), (LEFT_END, HALF_ALONG), (LEFT_END, -HALF_ALONG))]  # anticlockwise, as box()
    slab(b, track, roof, *ROOF_U, concrete)
    # The right end stands on a wall in the bank. The whole piece on the left, from the wall beside the
    # other track to the roof's end is solid: [CABCAM] shows no daylight there.
    slab(b, track, box(mid_s(RIGHT_END) - HALF_ALONG, mid_s(RIGHT_END) + HALF_ALONG, RIGHT_END, RIGHT_END + WALL_T), FOOT_U, ROOF_U[0], concrete)
    inner = BANK_LEFT + WALL_T
    slab(b, track, [(mid_s(l) + d, l) for l, d in ((inner, -HALF_ALONG), (inner, HALF_ALONG), (LEFT_END, HALF_ALONG), (LEFT_END, -HALF_ALONG))],
         FOOT_U, ROOF_U[0], concrete)
    walls = ((BANK_RIGHT - WALL_T, BANK_RIGHT, mid_s(BANK_RIGHT) + HALF_ALONG),
             (BANK_LEFT, BANK_LEFT + WALL_T, min(mid_s(BANK_LEFT) + HALF_ALONG, LEFT_WALL_TO)),
             (MIDDLE_L - MIDDLE_T / 2, MIDDLE_L + MIDDLE_T / 2, mid_s(MIDDLE_L) + HALF_ALONG))
    for l0, l1, s1 in walls:
        slab(b, track, box(mid_s((l0 + l1) / 2) - HALF_ALONG, s1, l0, l1), FOOT_U, ROOF_U[0], concrete)
    cage(b, track, mesh, steel)
    earth = material("oa_bank_ground", image=BANKS.with_suffix(".jpg"), rough=0.95)  # pipeline/ground_paint.py MATERIAL
    banks(b, earth)
    obj = b.to_object("greenway_underpass")
    for face in obj.data.polygons:
        face.use_smooth = obj.data.materials[face.material_index] == earth
    light_banks(obj.data, earth)
    reach = json.loads(BANKS.read_text())
    obj["s0"], obj["s1"] = reach["s0"], reach["s1"]
    return obj


def light_banks(mesh, earth) -> None:
    """Turn the banks' normals toward up by TOWARD_UP, and all the way at their edges, where the ground beside them is level.
    With their own, the slope away from the sun was nearly black at 15:00, with a hard line at its foot."""
    faces = [f for f in mesh.polygons if mesh.materials[f.material_index] == earth]
    uses = Counter(key for f in faces for key in f.edge_keys)
    edge = {v for key, times in uses.items() if times == 1 for v in key}
    own = {}
    for f in faces:
        for v in f.vertices:
            own[v] = own.get(v, Vector()) + f.normal * f.area
    up = Vector((0.0, 0.0, 1.0))
    lit = {v: up if v in edge else n.normalized().lerp(up, TOWARD_UP).normalized() for v, n in own.items()}
    normals = [(0.0, 0.0, 0.0)] * len(mesh.loops)  # zero leaves a corner's normal as it is
    for f in faces:
        for corner, v in zip(f.loop_indices, f.vertices):
            normals[corner] = lit[v]
    mesh.normals_split_custom_set(normals)


def main() -> None:
    out = Path(ARGS[ARGS.index("--out") + 1]).resolve() if "--out" in ARGS else None
    glb = (out / "sf/open_air" if out else SF / "open_air") / "greenway_underpass.glb"
    entry = (out / "models.d" if out else SF / "models.d") / "open_air_greenway_underpass.json"
    glb.parent.mkdir(parents=True, exist_ok=True)
    entry.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    obj = build()
    obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                              export_image_format="AUTO", export_jpeg_quality=85, export_animations=False)
    s0, s1 = round(obj["s0"], 1), round(obj["s1"], 1)
    entry.write_text(json.dumps({"url": f"sf/open_air/{glb.name}", "kind": "above_ground", "route": "red",
                                 "name": f"Richmond Greenway's box over the line and its banks, s {s0:.0f} to {s1:.0f}", "s0": s0, "s1": s1}, indent=1) + "\n")
    print(f"[greenway] {len(obj.data.polygons)} faces, {glb} ({glb.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
