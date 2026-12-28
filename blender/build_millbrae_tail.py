"""Build the tail tracks past Millbrae station, where the Red Line ends.

Run inside Blender, headless and alone:
    /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \\
        --python blender/build_millbrae_tail.py
The self-check needs only plain Python: python3 blender/build_millbrae_tail.py

What it makes: the three BART tracks that go on south of the platforms, under East Millbrae Avenue, with
their third rails, ties and ballast, the crossovers between them, the fourth track that starts among them, and
a buffer where each track stops about 380 m on. The overpass itself is the open-air freeway model's. Daylight lights all of
this in the game, so nothing is baked.

Station frame: the one of build_station_millbrae.py. s runs along assets/sf/centerline_red_millbrae.json,
continued straight past its start; l is metres left of the cab's track; u is metres above its rail.

Facts, and where they come from:
  [OSM]     OpenStreetMap (data/open_air/cache/ground_near_s-18580.json): the yard tracks' ways 23746899
            (ours), 210856120 (the next), 210856118 (the far one) and the crossovers 210856125, 210856121,
            363194179 and 210856123; the fourth track 613932334, going on as 363194168. The points are measured in the station frame and then moved by
            (-3.7, -4.0) m, which puts the tracks at the platforms on l 0, -4.4 and -16.4 as the station has them.
  [LIDAR]   USGS 3DEP (data/open_air/red_millbrae/lidar_s-18580.npz): the ground beside the tracks is 0 to 0.4 m over the rail.
  [ASSUMED] tie spacing, ballast shape, the buffer (a steel bumping post with a red lamp) and the dwarf signals.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / "pipeline")]
import build_station_millbrae as MB  # noqa: E402
import tie_tops  # noqa: E402
from crossover_shapes import RAMP_DROP, RAMP_M  # noqa: E402
from track_open_air import COVER_DOME  # noqa: E402

KEY, NAME, GLB_NAME = "millbrae_tail", "Millbrae tail tracks", "millbrae_tail"
START, END = -18579.8, -18961.7  # the track model's last rail, and the end of way 23746899
STATION_END = -18584.88  # build_station_millbrae.gap(): its two other tracks and its bed stop here
# [OSM] (s, l) along each track, from the platform outward
OURS = ((START, 0.0), (-18628.6, 0.1), (-18653.8, 0.9), (-18717.1, 3.7), (-18756.8, 6.1), (-18883.5, 11.5), (-18946.7, 9.4), (END, 8.9))
NEXT = ((STATION_END, -4.4), (-18628.3, -4.1), (-18644.1, -3.9), (-18716.6, -1.1), (-18758.4, 0.2), (-18780.4, 0.2), (-18832.6, 2.4), (-18899.3, 3.7), (-18949.9, 1.8), (END, 0.7))
FAR = ((STATION_END, -16.4), (-18627.8, -15.6), (-18705.0, -13.4), (-18774.3, -11.3), (-18783.8, -11.0), (-18880.9, -7.8), (-18920.1, -7.9), (END, -10.1))
CROSSOVERS = (((-18653.8, 0.9), (-18716.6, -1.1)), ((-18644.1, -3.9), (-18701.8, -6.8), (-18774.3, -11.3)),
              ((-18627.8, -15.6), (-18701.8, -6.8), (-18758.4, 0.2)), ((-18783.8, -11.0), (-18870.3, -1.4)))
FOURTH = ((-18780.4, 0.2), (-18870.3, -1.4), (-18882.6, -1.0), (-18934.1, -1.9), (END, -4.2))  # starts from NEXT
TRACKS = {"ours": (OURS, -1), "next": (NEXT, 1), "far": (FAR, -1)}  # the side of each third rail, as in the station
GAUGE_HALF, RAIL_H = 0.873, 0.17  # 1676 mm gauge to the rail centres, as station_open.laid_track
BED, TIE_TOP = MB.DECK, -0.17
TIE_EVERY, TIE_W = 0.76, 0.25  # [ASSUMED] 30 in
THIRD_OFF, THIRD_TOP = 1.35, 0.16  # station_open.laid_track
THIRD_LEAST_M = 30.0  # [ASSUMED] a shorter piece between two crossovers is left out (as blender/third_rail.py)
STEP = 6.0  # metres between the cross sections of a track
SIGNALS = ((-18600.0, 2.1), (-18600.0, -6.4), (-18600.0, -14.3))  # [ASSUMED] dwarf signals right of where a train would pass


def smooth(path: tuple, step: float = STEP) -> np.ndarray:
    """(s, l) every `step` metres from the platform outward, the corners eased over about 30 m."""
    p = np.array(path, float)
    n = max(2, round(abs(p[-1, 0] - p[0, 0]) / step) + 1)
    s = np.linspace(p[0, 0], p[-1, 0], n)
    at = lambda x: np.interp(-x, -p[:, 0], p[:, 1])  # noqa: E731
    l = np.mean([at(np.clip(s + d, p[-1, 0], p[0, 0])) for d in np.linspace(-15, 15, 11)], axis=0)  # the ends keep their place: the paths are near straight there
    return np.column_stack([s, l])


def ribbon(st, name: str, path: np.ndarray, profile: list, mat, tile: tuple[float, float], up: bool = True,
           low: np.ndarray | None = None):
    """A profile of (offset, u) points carried along a path of (s, l) points, facing up (or outward), `low` metres lower at each."""
    import bmesh
    import station_kit as K
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    across = np.r_[0.0, np.cumsum(np.hypot(*np.diff(np.array(profile), axis=0).T))]
    low = np.zeros(len(path)) if low is None else low
    rows = [[bm.verts.new((st.x(s), l + d, u - down)) for d, u in profile] for (s, l), down in zip(path, low)]
    for i in range(len(rows) - 1):
        for j in range(len(profile) - 1):
            # s falls along the path and the profile runs toward +l, so this order faces up
            f = bm.faces.new((rows[i][j], rows[i][j + 1], rows[i + 1][j + 1], rows[i + 1][j]))
            for lp, (a, b) in zip(f.loops, ((i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j))):
                lp[uvl].uv = (-path[a, 0] / tile[0], across[b] / tile[1])
    bm.normal_update()
    if up and sum(f.normal.z * f.calc_area() for f in bm.faces) < 0:
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    return K.mesh_object(st, name, bm, [mat])


def ties(st, name: str, path: np.ndarray, mat):
    """Concrete ties square to the track: the top and the two long sides of each, no hidden faces."""
    import bmesh
    import station_kit as K
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    for s in np.arange(path[0, 0] - 0.4, path[-1, 0], -TIE_EVERY):
        l, x = float(np.interp(-s, -path[:, 0], path[:, 1])), st.x(s)
        a, b, lo, hi = x - TIE_W / 2, x + TIE_W / 2, l - 1.3, l + 1.3
        for quad in (((a, lo, TIE_TOP), (b, lo, TIE_TOP), (b, hi, TIE_TOP), (a, hi, TIE_TOP)),
                     ((b, lo, TIE_TOP - 0.1), (b, hi, TIE_TOP - 0.1), (b, hi, TIE_TOP), (b, lo, TIE_TOP)),
                     ((a, hi, TIE_TOP - 0.1), (a, lo, TIE_TOP - 0.1), (a, lo, TIE_TOP), (a, hi, TIE_TOP))):
            f = bm.faces.new([bm.verts.new(p) for p in quad])
            for lp, uv in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
                lp[uvl].uv = uv
    return K.mesh_object(st, name, bm, [mat])


def boards(paths: list[tuple]) -> list[np.ndarray]:
    """The corners (s, l, u) of the crossovers' ties, that end where a track's own ties lie (pipeline/tie_tops.py)."""
    up = lambda path: np.column_stack([smooth(path, 2.0), np.full(len(smooth(path, 2.0)), TIE_TOP)])  # noqa: E731
    laid = tie_tops.lay([*((up(p), False) for p, _ in TRACKS.values()), *((up(p), True) for p in paths)], (TIE_EVERY, 2.6, TIE_W))
    return laid[len(TRACKS):]


def flat_ties(st, name: str, corners: np.ndarray, mat):
    import bmesh
    import station_kit as K
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    for quad in corners:
        f = bm.faces.new([bm.verts.new((st.x(s), l, u)) for s, l, u in quad])
        for lp, uv in zip(f.loops, ((0, 0), (0, 1), (1, 1), (1, 0))):
            lp[uvl].uv = uv
    bm.normal_update()
    assert all(f.normal.z > 0.9 for f in bm.faces), "a tie faces down"
    return K.mesh_object(st, name, bm, [mat])


def rails(st, M, name: str, path: np.ndarray) -> None:
    for k, d in enumerate((-GAUGE_HALF, GAUGE_HALF)):
        ribbon(st, f"{name}_rail_{k}", path, [(d - 0.035, -RAIL_H), (d - 0.035, 0.0), (d + 0.035, 0.0), (d + 0.035, -RAIL_H)], M.rail, (2.0, 0.5))


def near_crossover(s: float, l: float) -> bool:
    """Whether a third rail at (s, l) would lie across a crossover's rails."""
    return any(c[-1][0] - 6 < s < c[0][0] + 6 and abs(l - np.interp(-s, [-p[0] for p in c], [p[1] for p in c])) < 1.9 for c in CROSSOVERS)


def third_runs(path: np.ndarray, side: int) -> list[np.ndarray]:
    """Where the third rail lies: left out where a crossover passes through, and no short piece between two of them."""
    runs: list = [[]]
    for p in path + (0.0, side * THIRD_OFF):
        if near_crossover(*p):
            runs = [*runs, []]
        else:
            runs[-1] = [*runs[-1], p]
    return [np.array(r) for r in runs if len(r) and abs(r[-1][0] - r[0][0]) >= THIRD_LEAST_M]


def third_rail(st, M, name: str, path: np.ndarray, side: int) -> None:
    """The third rail and its cover board. An end slopes down, but for the one at the platforms, where the station's goes on."""
    for k, r in enumerate(third_runs(path, side)):
        first, last = r[0, 0], r[-1, 0]
        sloped = [first - RAMP_M] if first < STATION_END - 1 else []
        s = -np.unique(-np.r_[r[:, 0], sloped, last + RAMP_M])
        line = np.column_stack([s, np.interp(-s, -r[:, 0], r[:, 1])])
        low = RAMP_DROP * np.clip(1 - (s - last) / RAMP_M, 0, 1)
        if sloped:
            low = np.maximum(low, RAMP_DROP * np.clip(1 - (first - s) / RAMP_M, 0, 1))
        dome = sorted((side * out, THIRD_TOP + up) for out, up in COVER_DOME)  # the line's round cover
        cover = ribbon(st, f"{name}_cover_{k}", line, dome, M.cover, (2.0, 0.4), low=low)
        cover.data.polygons.foreach_set("use_smooth", [True] * len(cover.data.polygons))
        ribbon(st, f"{name}_third_{k}", line, [(-0.05, -0.10), (-0.05, THIRD_TOP), (0.05, THIRD_TOP), (0.05, -0.10)], M.rail, (2.0, 0.4), low=low)


def buffer(st, M, name: str, s: float, l: float) -> None:
    """[ASSUMED] a steel bumping post across the rails: two raked legs, a beam with a striker plate, a red lamp."""
    import station_kit as K
    for k, d in enumerate((-GAUGE_HALF, GAUGE_HALF)):
        K.pipe(st, f"{name}_buffer_leg_{k}", [(st.x(s - 1.9), l + d, -0.1), (st.x(s), l + d, 1.0)], 0.07, M.yellow_steel)
        K.box(st, f"{name}_buffer_post_{k}", (s - 0.1, s + 0.1), (l + d - 0.1, l + d + 0.1), (-0.17, 1.15), M.yellow_steel)
    K.box(st, f"{name}_buffer_beam", (s - 0.05, s + 0.2), (l - 1.15, l + 1.15), (0.75, 1.1), M.yellow_steel)
    K.box(st, f"{name}_buffer_striker", (s + 0.2, s + 0.3), (l - 0.35, l + 0.35), (0.7, 1.15), M.trim)
    K.box(st, f"{name}_buffer_lamp", (s - 0.02, s + 0.14), (l - 0.1, l + 0.1), (1.1, 1.32), M.red, crisp=True)


def signals(st, M) -> None:
    """[ASSUMED] a dwarf signal at red beside each track's way out."""
    import station_kit as K
    for k, (s, l) in enumerate(SIGNALS):
        K.box(st, f"signal_{k}", (s - 0.12, s + 0.12), (l - 0.16, l + 0.16), (BED, 0.75), M.trim)
        K.box(st, f"signal_{k}_lamp", (s + 0.12, s + 0.14), (l - 0.07, l + 0.07), (0.52, 0.66), M.red, crisp=True)


def run() -> None:
    import bpy
    import station_details as D
    import station_kit as K
    bpy.ops.wm.read_factory_settings(use_empty=True)
    K.reset_datablocks(KEY, NAME)
    st = K.Station(KEY, NAME, END - 8.0, START, centerline=MB.CENTERLINE)
    M = MB.materials()
    M.yellow_steel = K.material("mb_yellow_steel", (0.62, 0.45, 0.06), 0.6, 0.3)
    M.red = K.material("mb_signal_red", (1.0, 0.04, 0.02), 0.5, emit=3.0)
    edge = smooth(((STATION_END + 0.1, 0.0), (END - 8.0, 0.0)))
    ribbon(st, "bed", edge, [(-21.0, BED - 0.02), (14.5, BED - 0.02)], M.bed, (3.0, 3.0))
    for name, (path, side) in {**TRACKS, "fourth": (FOURTH, -1)}.items():
        p = smooth(path)
        ribbon(st, f"{name}_ballast", p, [(-1.9, BED), (-1.45, TIE_TOP - 0.05), (1.45, TIE_TOP - 0.05), (1.9, BED)], M.ballast, (1.0, 1.0))
        if name in TRACKS:
            ties(st, f"{name}_ties", p, M.tie)
        rails(st, M, name, p)
        third_rail(st, M, name, p, side)
        buffer(st, M, name, path[-1][0] + 1.0, path[-1][1])
    for k, path in enumerate(CROSSOVERS):
        rails(st, M, f"crossover_{k}", smooth(path))
        ribbon(st, f"crossover_{k}_ballast", smooth(path), [(-1.9, BED), (-1.45, TIE_TOP - 0.05), (1.45, TIE_TOP - 0.05), (1.9, BED)], M.ballast, (1.0, 1.0))
    for k, corners in enumerate(boards([FOURTH, *CROSSOVERS])):
        flat_ties(st, f"side_ties_{k}", corners, M.tie)
    signals(st, M)
    chunks = K.bake_chunks(st, [END - 8.0, *range(-18900, -18600, 100), START + 0.01], MB.ROOT / "data" / "stations" / "millbrae" / "bake_tail",
                           bake=False, bend=True, merge=True)
    for c in chunks:
        c.name = c.name.replace("station_", "tail_", 1)
    import station_open as O
    live = MB.ROOT / "assets" / "sf" / "open_air" / f"{GLB_NAME}.glb"
    glb = O.model_path(live)
    res = K.export_glb(chunks, glb, D.JPEG_QUALITY)
    if glb != live:  # a trial build stays out of the game's model list
        print("trial build in", glb, json.dumps(res))
        return
    assert res["triangles"] < 60_000 and res["mb"] < 6, res
    # s0 and s1 are where the game looks for it: it stands past the line's end, so it goes with the platforms
    (MB.ROOT / "assets" / "sf" / "models.d" / "open_air_millbrae_tail.json").write_text(json.dumps(
        {"url": f"sf/open_air/{GLB_NAME}.glb", "kind": "above_ground", "route": "red", "name": NAME, "s0": -18579.88, "s1": -18560.0}, indent=1) + "\n")
    print(json.dumps(res))


def check() -> None:
    """Plain Python: the tracks start where the station's end, keep clear of each other and reach the buffer."""
    assert abs(MB.gap()[0] - STATION_END) < 0.1
    starts = sorted(p[0][1] for p, _ in TRACKS.values())
    assert all(abs(smooth(p)[0, 1] - p[0][1]) < 0.1 for p, _ in TRACKS.values()), "a step at the platform end"
    assert starts == sorted((0.0, *MB.BART_TRACKS)), starts
    s = np.arange(END + 1, STATION_END, 2.0)
    at = {k: np.interp(-s, -smooth(p)[:, 0], smooth(p)[:, 1]) for k, (p, _) in TRACKS.items()}
    assert (at["ours"] - at["next"]).min() > 3.6 and (at["next"] - at["far"]).min() > 3.6, "two tracks too close"
    assert max(np.abs(np.diff(v) / 2.0).max() for v in at.values()) < 0.08, "a kink in a track"
    for s0, l in SIGNALS:
        assert all(abs(l - np.interp(-s0, -smooth(p)[:, 0], smooth(p)[:, 1])) > 1.75 for p, _ in TRACKS.values())
    assert smooth(FOURTH)[-1, 1] < at["next"][0] - 3.6 and smooth(FOURTH)[-1, 1] > at["far"][0] + 3.6, "the fourth track ends between two others"
    fourth, *crossed = boards([FOURTH, *CROSSOVERS])
    assert len(fourth) > 150 and all(len(b) > 20 for b in crossed), "a crossover without ties"
    print(f"build_millbrae_tail self-check passed: {START - END:.0f} m of track")


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        check()
    else:
        run()
