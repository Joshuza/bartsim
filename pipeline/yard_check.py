"""Do the yard fences, the things in the yards and the wooden poles beside the Red Line stand on a street, or off the ground?
Measured against the ground models the game loads, so it also fails when a street moved and the yards were not made again.

  tools/lidar/.venv/bin/python pipeline/yard_check.py [FOLDER]      FOLDER: instead of data/open_air

Reads <stretch>/yard_fences.json and yard_things.json (pipeline/yard_fences.py) and assets/sf/ground_red/near_s*.glb.
Prints what is wrong and ends with 1 if anything is. If a street moved: pipeline/yard_fences.py, then the tiles (blender/build_open_air.py).
"""
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from shapely import STRtree, points, polygons
from shapely.geometry import LineString

from check_flicker import read
from yard_fences import OPEN_AIR, ROOT, STRETCHES, grounded

STEP_M = 0.5
JOBS = 3


def asphalt_drawn(s0: float) -> STRtree:
    """The street asphalt in the near ground models round one tile."""
    found = []
    for name in (f"near_s{s0 + d:.0f}" for d in (-500, 0, 500)):
        path = ROOT / "assets" / "sf" / "ground_red" / f"{name}.glb"
        if path.exists():
            tris, mat, names, _ = read(path)
            mine = tris[np.isin(mat, [k for k, (n, _) in enumerate(names) if n.endswith("street_asphalt")])]
            found += list(polygons(np.stack([mine[..., 0], -mine[..., 2]], -1)))
    return STRtree([f for f in found if f.area > 1e-4])


def spots(fence: dict) -> np.ndarray:
    line = LineString([fence["p"], fence["q"]])
    return np.array([line.interpolate(v, normalized=True).coords[0] for v in np.linspace(0, 1, max(2, int(line.length / STEP_M) + 1))])


def faults(job: tuple[str, list[dict], list[dict]]) -> list[str]:
    s0, fences, yard = job
    named = [("fence", at) for f in fences for at in spots(f)] + [(t["k"], (t["x"], t["y"])) for t in yard if "x" in t]
    if not named:
        return []
    at = np.array([p for _, p in named], float)
    on_street = np.zeros(len(at), bool)
    on_street[asphalt_drawn(float(s0)).query(points(at), predicate="intersects")[0]] = True
    off = ~grounded(float(s0))(at)
    return [f"tile {s0}: a {named[k][0]} {what} at {at[k].round(1).tolist()}" for which, what in ((on_street, "on the asphalt"), (off, "off the drawn ground")) for k in np.flatnonzero(which)]


def main() -> int:
    folder, jobs = Path(sys.argv[1]) if len(sys.argv) > 1 else OPEN_AIR, []
    for stretch in STRETCHES:
        fences, yard = (json.loads((folder / stretch / f"yard_{k}.json").read_text()) for k in ("fences", "things"))
        jobs += [(s0, fences[s0], yard[s0]) for s0 in fences]
    with Pool(JOBS) as pool:
        wrong = [line for part in pool.map(faults, jobs, chunksize=1) for line in part]
    print("\n".join(wrong[:40]))
    print(f"{len(jobs)} tiles, {len(wrong)} places wrong")
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
