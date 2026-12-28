"""Build the footbridge over the line at Richmond, s 40359, north of El Cerrito del Norte.

    /Applications/Blender.app/Contents/MacOS/Blender --background \
        --python blender/build_richmond_footbridge.py -- [--out FOLDER]

A white steel truss with a caged walk crosses both tracks and the Richmond Greenway, and comes down to the ground in a
flight of steps at each end. OpenStreetMap has it as way 24224687 (highway=steps, bridge=yes, 81 m). The street bridges
leave steps out (pipeline/street_bridges.py WALKS), so it is a model of its own here, as the footbridge at Balboa Park is.

Every size marked [LIDAR] was read from the half-metre grids of USGS 3DEP lidar (data/open_air/red_north/lidar_s40000.npz),
[OSM] from OpenStreetMap, [CABCAM] from BART's Cab Cam northbound at 439 s, and [ASSUMED] is a guess.

Places are (s, l, u): metres along the line, left of our track (south here) and over its rail, as
build_balboa_footbridge.py. Frames: x east, y north, z up (NAVD88 metres), as every model of the line.
Writes assets/sf/open_air/richmond_footbridge.glb and its models.d entry.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from above_ground_freeway import sweep_line  # noqa: E402
from build_above_ground import Builder, material  # noqa: E402
from build_balboa_footbridge import CAGE_STRAIGHT, TEX_M, Line, bar, deck, fence  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

ENDS = ((40359.1, 44.6), (40359.5, -35.4))  # [OSM] (s, l) of the way's south and north ends: it crosses the line square
# [LIDAR] the walk's top over the rail, by l: the ground at the south end, the top over both tracks, the ground at the north end
WALK = ((44.6, -0.8), (42.5, -1.1), (14.5, 7.4), (-4.5, 7.4), (-32.5, -1.7), (-35.4, -1.7))
WIDE, DEPTH = 2.6, 0.6  # [LIDAR] two to three cells wide; [ASSUMED] the deck's depth
ROUND_M = 7.0  # [CABCAM] the bends at the top of each flight read as one smooth arch
COLUMNS = ((28.5, -1.4), (15.5, -0.3), (-4.5, -1.1), (-18.0, -1.7))  # l and the ground's u [LIDAR]: under each end of the top, half way down each flight
COLUMN_R, CHORD_R, DIAGONAL_R, PANEL_M = 0.25, 0.08, 0.05, 3.0  # [ASSUMED] sizes; [CABCAM] a panel every few metres
TRAIN_M, CAR_HALF_M = 3.32, 1.68  # the car's height over the rail and its widest half, doors out (intrusions.mjs)
TRACKS_L = (0.0, 4.4)  # [LIDAR] our track and the other


def walk_u(l: np.ndarray) -> np.ndarray:
    """The walk's top over the rail at l: WALK's straight pieces with their corners rounded over ROUND_M, as the Cab Cam
    shows one smooth arch."""
    ls, us = np.array(WALK).T
    grid = np.arange(ls.min(), ls.max() + 0.25, 0.5)
    k = int(ROUND_M / 0.5) | 1
    smooth = np.convolve(np.pad(np.interp(grid, ls[::-1], us[::-1]), k // 2, mode="edge"), np.ones(k) / k, mode="valid")
    return np.interp(np.asarray(l, float), grid, smooth)


def walk_line(track: Line) -> np.ndarray:
    """x, y, z down the middle of the walk's top, a point a metre, from the south end to the north end."""
    (s0, l0), (s1, l1) = ENDS
    l = np.linspace(l0, l1, int(round(l0 - l1)) + 1)
    return track.at(np.column_stack([s0 + (s1 - s0) * (l - l0) / (l1 - l0), l, walk_u(l)]))


def truss(b: Builder, line: np.ndarray, steel) -> None:
    """Each side a Warren truss under the cage: a chord at the deck and one at the cage's straight top, and a diagonal
    across every panel, leaning the other way in the next."""
    h = WIDE / 2 - 0.08  # the cage's foot, as build_balboa_footbridge.arch
    for x in (h, -h):
        for u in (0.0, CAGE_STRAIGHT):
            r = CHORD_R
            sweep_line(b, line, [(x + r, u - r), (x + r, u + r), (x - r, u + r), (x - r, u - r), (x + r, u - r)], steel, TEX_M)
    ahead = np.gradient(line[:, :2], axis=0)
    run = np.r_[0, np.cumsum(np.hypot(*np.diff(line[:, :2], axis=0).T))]
    marks = np.linspace(0, run[-1], int(run[-1] // PANEL_M) + 2)
    points = [np.array([np.interp(at, run, line[:, k]) for k in range(3)]) for at in marks]
    lefts = [np.array([-t[1], t[0], 0]) / np.hypot(*t) for t in ([np.interp(at, run, ahead[:, k]) for k in (0, 1)] for at in marks)]
    for x in (h, -h):
        for k in range(len(marks) - 1):
            low, high = (0.0, CAGE_STRAIGHT) if k % 2 == 0 else (CAGE_STRAIGHT, 0.0)
            bar(b, points[k] + x * lefts[k] + [0, 0, low], points[k + 1] + x * lefts[k + 1] + [0, 0, high], DIAGONAL_R, steel)


def columns(b: Builder, track: Line, steel) -> None:
    (s0, l0), (s1, l1) = ENDS
    for l, ground in COLUMNS:
        s = s0 + (s1 - s0) * (l - l0) / (l1 - l0)
        bar(b, *track.at([(s, l, ground - 0.5), (s, l, float(walk_u(l)) - DEPTH + 0.05)]), COLUMN_R, steel, 12)


def check() -> None:
    """The deck clears the train over both tracks, and no column stands in a car's way."""
    over = np.linspace(min(TRACKS_L) - CAR_HALF_M, max(TRACKS_L) + CAR_HALF_M, 50)
    assert (walk_u(over) - DEPTH).min() > TRAIN_M + 1.0, "the deck hangs too low over a track"
    assert all(abs(l - t) > CAR_HALF_M + COLUMN_R + 0.5 for l, _ in COLUMNS for t in TRACKS_L), "a column stands by a track"


def build() -> bpy.types.Object:
    check()
    track = Line()
    steel = material("footbridge_white", colour=(0.62, 0.63, 0.6), rough=0.5)  # [CABCAM] white paint, the deck's sides and underside too
    mesh = material("footbridge_white_mesh", colour=(0.55, 0.56, 0.54), rough=0.8, alpha=0.25, double=True)
    b = Builder()
    line = walk_line(track)
    deck(b, line, WIDE, DEPTH, steel)
    fence(b, line, WIDE, True, mesh, steel)
    truss(b, line, steel)
    columns(b, track, steel)
    obj = b.to_object("richmond_footbridge")
    obj["s0"], obj["s1"] = 40355.0, 40365.0
    return obj


def main() -> None:
    out = Path(ARGS[ARGS.index("--out") + 1]).resolve() if "--out" in ARGS else None
    glb = (out or SF / "open_air") / "richmond_footbridge.glb"
    entry = (out or SF / "models.d") / "open_air_richmond_footbridge.json"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    obj = build()
    obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                              export_image_format="AUTO", export_jpeg_quality=85, export_animations=False)
    entry.write_text(json.dumps({"url": f"sf/open_air/{glb.name}", "kind": "above_ground", "route": "red",
                                 "name": "Footbridge over the line at Richmond, s 40359", "s0": obj["s0"], "s1": obj["s1"]}, indent=1) + "\n")
    print(f"[footbridge] {len(obj.data.polygons)} faces, {glb} ({glb.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
