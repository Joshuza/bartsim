"""platform_core.py : the solid core between the two tracks past each end of an underground island.

BART's underground islands end at a full-height wall across the island, and past it each track runs on in its own box
between concrete walls (BART's 2025 Cab Cam, yYVpPqd66FA: the stops at Ashby, 364.5 s, and Downtown Berkeley, 378.5 s,
and the first second after each). Several station models left the space between the tracks open there: a dark floor
between low walls, reached by the same light as the platform. This finds
each island end of an underground station where a look sideways from a track reaches the middle between the tracks, and
fills that middle with a solid core from the end wall (or the platform's end) out to the model's end: from the trackbed up
to the roof over it (where nothing is over it, the platform's own ceiling), CORE_FROM_M off each track. pipeline/platform_body.py
adds it to the model as the node "platform_core", with data/stations/shared/tex_proc/end_core.jpg (blender/proc_shared.py)
on its sides.

The looks meet the tunnel models too (kind "tunnel" in assets/sf/models.json). Where a track runs on into the tunnel kit's
round bore, that bore lies in a tunnel model. Read alone, the station looked open there, and its core stood inside the
bores past the headwall with the ring flanges through its side, a row of dark teeth along its top.

sim/scripts/platformEnds.mjs is the check, with the same looks; sim/test/platformEnds.test.js runs it on every model.
    python3 pipeline/platform_core.py [NAME ...]      prints what it would build, and writes nothing
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
from people_benches import line_points, model_of, to_track, triangles  # noqa: E402

LINE, OTHER = "centerline_red", "centerline_red_other"  # the northbound track and the southbound one, as the builders lay them
OPEN_AIR = {"Balboa Park"}  # listed with the underground stations for their light, but its platform lies in an open cut
OFF_TRACK_M = 1.75  # a look starts here: past a car's side and the platform's edge (as platformEnds.mjs)
FROM_END_M = 2.0  # the first look past the platform's end
LOOKS_M = (0.5, 1.5)  # over the floor
WALL_HIGH_M = (1.0, 2.4)  # an end wall covers both points at the island's middle (an end gate is 1.1 m high)
WALL_THICK_M = 0.6
WALL_WIDE_M = 1.5  # and stands across at least this much of the island: Civic Center's 0.9 m columns down the middle do not end it
CORE_FROM_M = 2.76  # the core's sides from each track: 1 cm behind the tunnel box's wall on its island side (tunnel_common BOX_LEFT 2.75), so the two never share a plane
MIN_CORE_M = 1.0  # the core is at least this wide
CORE_FOOT_U = -0.45  # the trackbed's foot over the rail, as platform_body.TRACKBED_U
ROOF_OVER_M = 2.0  # the roof is the lowest surface facing down this far over the floor or more
BEHIND_WALL_M = 0.05  # the core starts this far behind the end wall's face when the wall stands at the platform's end, or
WALL_AT_END_M = 1.0  # (within this past it; a wall further out leaves an open stretch in front of it)
PAST_END_M = 0.3  # this far past the platform's end where there is no wall
SLICE_M = 1.0
CEILING_BACK_M = 30.0  # where nothing is over the core, it goes up to the platform's ceiling, looked for this far in from its end
SAME_ROOF_M = 0.05  # slices whose roofs differ by less than this make one box
FOOT_M = 0.3  # where an end wall stands across the island is read this high over the floor
TRIM_BEHIND_M = 3.0  # floor up to this far behind an end wall's face is cut back to it (platformEnds.mjs: BEHIND_M)
LIP_M = 0.5  # floor this little past the wall's plane is cut back to it even beside the wall, where a track edge runs on
EDGE_M = 0.4  # the island's edge reaches this much nearer each track than OFF_TRACK_M; the trim reads the wall out to there
COVER_STEP_M = 0.1
MID_M = 0.02  # a look must reach this far past the middle: a thin wall standing on the middle plane closes it from both tracks

Box = tuple[float, float, float, float, float, float]


def station_rows() -> dict[str, dict]:
    return {st["name"]: st for st in json.loads((ROOT / f"assets/sf/{LINE}.json").read_text())["stations"]}


def model_entry(name: str) -> dict | None:
    url = f"sf/stations/{model_of(name).name}"
    return next((m for m in json.loads((ROOT / "assets/sf/models.json").read_text())["models"] if m["url"] == url), None)


def in_frame(path: Path, line: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The model's triangles in track coordinates (s, l, u per corner) and their unit normals."""
    tris = triangles(path)
    flat = tris[..., [0, 2]]
    close = ((line[:, [1, 3]] > flat.min((0, 1)) - 50) & (line[:, [1, 3]] < flat.max((0, 1)) + 50)).all(1)
    here = to_track(tris.reshape(-1, 3), line[close]).reshape(-1, 3, 3)
    n = np.cross(here[:, 1] - here[:, 0], here[:, 2] - here[:, 0])
    size = np.linalg.norm(n, axis=1)
    keep = size > 1e-9
    return here[keep], n[keep] / size[keep, None]


def tunnels(entry: dict, line: np.ndarray) -> np.ndarray:
    """The tunnel models' triangles beside a station model (track coordinates): the lining its ends lead into."""
    paths = [ROOT / "assets" / m["url"] for m in json.loads((ROOT / "assets/sf/models.json").read_text())["models"]
             if m["kind"] == "tunnel" and m["s0"] < entry["s1"] and m["s1"] > entry["s0"]]
    if not paths:
        return np.zeros((0, 3, 3))
    tris = np.concatenate([triangles(p) for p in paths])
    near = line[(line[:, 0] > entry["s0"] - 30) & (line[:, 0] < entry["s1"] + 30)]
    lo, hi = near[:, [1, 3]].min(0) - 30, near[:, [1, 3]].max(0) + 30
    tris = tris[((tris[..., [0, 2]] > lo) & (tris[..., [0, 2]] < hi)).all((1, 2))]
    return to_track(tris.reshape(-1, 3), near).reshape(-1, 3, 3)


def other_track(line: np.ndarray, p0: float, p1: float) -> float:
    """The southbound track's distance left of the northbound one along the platform (its median)."""
    other = line_points(OTHER)
    north_s = np.array([row[4] for row in json.loads((ROOT / f"assets/sf/{OTHER}.json").read_text())["points"]])  # its fifth column
    near = other[(north_s > p0 - 200) & (north_s < p1 + 200)]
    t = to_track(near[:, 1:], line)
    return float(np.median(t[(t[:, 0] >= p0) & (t[:, 0] <= p1), 1]))


def floor_top(here: np.ndarray, n: np.ndarray, lo: float, hi: float, p0: float, p1: float) -> float | None:
    """The commonest height of the upward faces between the tracks along the platform."""
    c = here.mean(1)
    keep = (n[:, 2] > 0.9) & (c[:, 1] > lo) & (c[:, 1] < hi) & (c[:, 0] > p0) & (c[:, 0] < p1) & (c[:, 2] > 0.8) & (c[:, 2] < 1.4)
    if not keep.any():
        return None
    k, counts = np.unique(np.round(c[keep, 2] * 50), return_counts=True)
    return float(k[counts.argmax()] / 50)


def crossing(here: np.ndarray, axis: int, at: float, h: float) -> tuple[np.ndarray, np.ndarray]:
    """Where triangles cross the line through (axis = at, u = h) along the other of s and l: which ones, and where."""
    other = 1 - axis
    a, b, c = here[:, 0], here[:, 1], here[:, 2]
    det = (b[:, axis] - a[:, axis]) * (c[:, 2] - a[:, 2]) - (c[:, axis] - a[:, axis]) * (b[:, 2] - a[:, 2])
    ok = np.abs(det) > 1e-12
    det = np.where(ok, det, 1)
    u = ((at - a[:, axis]) * (c[:, 2] - a[:, 2]) - (c[:, axis] - a[:, axis]) * (h - a[:, 2])) / det
    v = ((b[:, axis] - a[:, axis]) * (h - a[:, 2]) - (at - a[:, axis]) * (b[:, 2] - a[:, 2])) / det
    hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1)
    return hit, a[:, other] + (b[:, other] - a[:, other]) * u + (c[:, other] - a[:, other]) * v


def is_open(here: np.ndarray, s: float, sb: float, top: float) -> bool:
    """Whether a look sideways from either track, at either height, reaches the middle between the tracks at s."""
    mid, side = sb / 2, np.sign(sb)
    span = here[(here[..., 0].min(1) <= s) & (here[..., 0].max(1) >= s)]
    for rise in LOOKS_M:
        hit, l = crossing(span, 0, s, top + rise)
        for start in (side * OFF_TRACK_M, sb - side * OFF_TRACK_M):
            lo, hi = sorted((start, mid + np.sign(mid - start) * MID_M))
            if not (hit & (l >= lo) & (l <= hi)).any():
                return True
    return False


def end_wall(here: np.ndarray, n: np.ndarray, p_end: float, way: int, last: float, sb: float, top: float) -> float | None:
    """The end wall's face nearest the platform: a surface across the track at the island's middle, high and wide enough."""
    across = here[np.abs(n[:, 0]) > 0.7]
    found = []
    for rise in WALL_HIGH_M:
        hit, s = crossing(across, 1, sb / 2, top + rise)
        s = s[hit]
        found.append(s[(way * (s - p_end) >= -3) & (way * (last - s) >= 0)])
    lo, hi = sorted((np.sign(sb) * OFF_TRACK_M, sb - np.sign(sb) * OFF_TRACK_M))
    for s in sorted(found[0], key=lambda s: way * s):
        if (np.abs(found[1] - s) < WALL_THICK_M).any() and sum(b - a for a, b in covered(here, n, s, lo, hi, top)) >= WALL_WIDE_M:
            return s
    return None


def floor_end(here: np.ndarray, n: np.ndarray, p_end: float, way: int, wall: float | None, sb: float, top: float) -> float:
    """Where the platform ends: at the wall when the floor runs on to it past the line's own figure (Civic Center's south end,
    6 m on), else at that figure."""
    if wall is None or way * (wall - p_end) <= WALL_AT_END_M:
        return p_end
    floor = here[(n[:, 2] > 0.9) & (np.abs(here[..., 2] - top) < 0.06).all(1)]
    beside = np.sign(sb) * (OFF_TRACK_M + 1.0)
    runs_on = all((crossing(floor[..., [0, 2, 1]], 0, s, beside)[0]).any() for s in np.arange(p_end, wall - way * 0.5, way * 0.5))
    return wall if runs_on else p_end


def roof(here: np.ndarray, n: np.ndarray, s: float, mid: float, top: float) -> float | None:
    """The lowest surface facing down over (s, mid), ROOF_OVER_M or more over the floor."""
    span = (n[:, 2] < -0.5) & (here[..., 0].min(1) <= s) & (here[..., 0].max(1) >= s)
    span &= (here[..., 1].min(1) <= mid) & (here[..., 1].max(1) >= mid)
    t = here[span]
    if not len(t):
        return None
    a, b, c = t[:, 0], t[:, 1], t[:, 2]
    det = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    det = np.where(np.abs(det) > 1e-12, det, np.inf)
    u = ((s - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (mid - a[:, 1])) / det
    v = ((b[:, 0] - a[:, 0]) * (mid - a[:, 1]) - (s - a[:, 0]) * (b[:, 1] - a[:, 1])) / det
    h = a[:, 2] + (b[:, 2] - a[:, 2]) * u + (c[:, 2] - a[:, 2]) * v
    h = h[(u >= 0) & (v >= 0) & (u + v <= 1) & (h > top + ROOF_OVER_M)]
    return float(h.min()) if len(h) else None


def one_end(here: np.ndarray, n: np.ndarray, scene: np.ndarray, p_end: float, way: int, last: float, sb: float,
            top: float) -> tuple[list[tuple], str]:
    """The slices (s0, s1, roof) of the core past one end, nearest the platform first, and a line about it. scene: what a
    look from a track meets, the model and the tunnels beside it."""
    end = "north" if way > 0 else "south"
    wall = end_wall(here, n, p_end, way, last, sb, top)
    p_end = floor_end(here, n, p_end, way, wall, sb, top)
    looks = np.arange(p_end + way * FROM_END_M, last, way * SLICE_M)
    if not any(is_open(scene, s, sb, top) for s in looks):
        return [], f"{end}: closed already"
    over = [roof(here, n, p_end - way * d, sb / 2, top) for d in np.arange(FROM_END_M, CEILING_BACK_M, SLICE_M)]
    over = [h for h in over if h is not None]  # the platform's own ceiling, the nearest found to its end
    if not over:
        return [], f"{end}: open, but no ceiling over the platform's last {CEILING_BACK_M:.0f} m to build up to"
    inside = over[0]
    near = wall is not None and way * (wall - p_end) <= WALL_AT_END_M
    s = wall + way * BEHIND_WALL_M if near else p_end + way * PAST_END_M
    start, slices = s, []
    while way * (last - s) > 1e-6:  # up to the roof over each slice, or where nothing is over it, the platform's ceiling
        nxt = s + way * min(SLICE_M, way * (last - s))
        h = roof(here, n, (s + nxt) / 2, sb / 2, top)
        slices.append((s, nxt, inside if h is None else h))
        s = nxt
    roofs = [h for _, _, h in slices] or [0.0]
    return slices, (f"{end}: core from s {start:.1f} ({'behind the end wall' if near else 'no end wall at the end'}) to {s:.1f},"
                    f" roof {min(roofs):.2f} to {max(roofs):.2f} m over the rail")


def merged(slices: list[tuple], l0: float, l1: float) -> list[Box]:
    """One box for each run of slices under the same roof."""
    boxes: list[list[float]] = []
    for a, b, h in slices:
        s0, s1 = sorted((a, b))
        last = boxes[-1] if boxes else None
        if last and abs(last[5] - (h + 0.02)) < SAME_ROOF_M and (abs(last[1] - s0) < 1e-6 or abs(last[0] - s1) < 1e-6):
            last[0], last[1] = min(last[0], s0), max(last[1], s1)
        else:
            boxes.append([s0, s1, l0, l1, CORE_FOOT_U, h + 0.02])
    return [tuple(x) for x in boxes]


def covered(here: np.ndarray, n: np.ndarray, wall: float, lo: float, hi: float, top: float) -> list[tuple[float, float]]:
    """Where across the island the end wall stands (FOOT_M over the floor), as (l0, l1) runs of COVER_STEP_M."""
    faces = here[(np.abs(n[:, 0]) > 0.7) & (here[..., 0].min(1) < wall + WALL_THICK_M) & (here[..., 0].max(1) > wall - WALL_THICK_M)]
    runs: list[list[float]] = []
    for l in np.arange(lo, hi, COVER_STEP_M):
        hit, s = crossing(faces, 1, l + COVER_STEP_M / 2, top + FOOT_M)
        if (hit & (np.abs(s - wall) < WALL_THICK_M)).any():
            if runs and abs(runs[-1][1] - l) < 1e-6:
                runs[-1][1] = l + COVER_STEP_M
            else:
                runs.append([l, l + COVER_STEP_M])
    return [(a, b) for a, b in runs]


def walls(name: str, path: Path | None = None) -> tuple[list[tuple[float, int, list[tuple[float, float]]]], float | None]:
    """Each island end's wall (its face's s, +1 at the north end, and where across it stands) and the floor's height, for
    platform_body.trim_floor: floor behind an end wall is cut back to it."""
    entry, st = model_entry(name), station_rows().get(name)
    if name in OPEN_AIR or not entry or entry.get("kind") != "station" or not st:
        return [], None
    line = line_points(LINE)
    p0, p1 = st["s_platform_start"], st["s_platform_end"]
    sb = other_track(line, p0, p1)
    lo, hi = sorted((np.sign(sb) * OFF_TRACK_M, sb - np.sign(sb) * OFF_TRACK_M))
    if hi - lo < 1.0:
        return [], None
    here, n = in_frame(path or model_of(name), line)
    top = floor_top(here, n, lo, hi, p0, p1)
    if top is None:
        return [], None
    out = []
    for p_end, way, last in ((p0, -1, entry["s0"] + 0.3), (p1, 1, entry["s1"] - 0.3)):
        wall = end_wall(here, n, p_end, way, last, sb, top)
        if wall is not None:
            out.append((wall, way, covered(here, n, wall, lo - EDGE_M, hi + EDGE_M, top)))  # out to the island's edge tiles
    return out, top


def cores(name: str, path: Path | None = None) -> tuple[list[Box], list[str]]:
    """The core's boxes (s0, s1, l0, l1, u0, u1) in the northbound track's frame, and a line about each end. The model is
    read from path, by default the live one."""
    entry, st = model_entry(name), station_rows().get(name)
    if name in OPEN_AIR or not entry or entry.get("kind") != "station" or not st:
        return [], [f"{name}: not an underground station on the Red Line's track"]
    line = line_points(LINE)
    p0, p1 = st["s_platform_start"], st["s_platform_end"]
    sb = other_track(line, p0, p1)
    side = np.sign(sb)
    lo, hi = sorted((side * OFF_TRACK_M, sb - side * OFF_TRACK_M))
    if hi - lo < 1.0:
        return [], [f"{name}: no island between the tracks (the other track {sb:.2f} m left)"]
    here, n = in_frame(path or model_of(name), line)
    top = floor_top(here, n, lo, hi, p0, p1)
    if top is None:
        return [], [f"{name}: no island floor between the tracks"]
    reach = min(CORE_FROM_M, abs(sb) / 2 - MIN_CORE_M / 2)
    l0, l1 = sorted((side * reach, sb - side * reach))
    scene = np.concatenate([here, tunnels(entry, line)])
    boxes, notes = [], []
    for p_end, way, last in ((p0, -1, entry["s0"] + 0.3), (p1, 1, entry["s1"] - 0.3)):
        slices, note = one_end(here, n, scene, p_end, way, last, sb, top)
        boxes += merged(slices, l0, l1)
        notes.append(f"{name} {note}")
    return boxes, notes


if __name__ == "__main__":
    for each in sys.argv[1:] or list(station_rows()):
        found, said = cores(each)
        print("\n".join(said), f"\n  {len(found)} boxes")
