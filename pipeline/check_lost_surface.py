"""Surface a change took away around a model's escalators and stairs: the gate before a mended model goes in.

For every step panel of BEFORE, the faces of each material near it are drawn as they are seen: an upright face in its own
plane (from the platform or the stair's side), any other face from above (check_step_soffits.seen_as). What BEFORE covers and AFTER no longer
does is lost. Slivers thinner than 8 mm are not counted (a mend may take away thin overlaps); anything else over 0.005 m2
fails. AFTER may have more corners and faces than BEFORE (a mend adds fillers); it needs no other likeness.

  check_lost_surface.py BEFORE.glb AFTER.glb     lists the lost surface by material and place; exit 1 if any
  check_lost_surface.py --test                   checks itself on a made-up panel

Needs numpy, scipy and shapely (tools/lidar/.venv). Up is glTF +y."""
from __future__ import annotations

import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union

from check_step_soffits import all_triangles, cover, footprint, incline, load, outline, seen_as, uncovered, undersides

NEAR = 1.5  # metres around a panel's footprint that are looked at
SLIVER = 0.004  # metres: half the width of a sliver that does not count
SMALLEST = 0.005  # m2 of lost surface that fails
WORKERS = 4  # processes that share the panels


def panels(parts, world) -> list:
    return [footprint(s) for s in undersides(all_triangles(parts, world)) if incline(s) is not None]


def near_faces(parts, world, foot, also=None, box=None) -> tuple[dict, list]:
    """The faces of each material near one panel, grouped by how they are seen, each as a 2D outline from the panel's top,
    and which faces of each part those are. ALSO (the same list for the model before a change) adds each part's faces of
    those numbers: a moved face stays counted however far it went."""
    top, way, side, t0, t1, l0, l1, high = foot
    seen = defaultdict(list)
    picked = []
    for n, (part, w) in enumerate(zip(parts, world)):
        tri = w[part.triangles]
        p = tri[..., [0, 2]] - top[[0, 2]]
        t, lat = p @ way, p @ side
        y = tri[..., 1]  # a face whose bounds reach the box: a moved face may reach out, a long skirt span across it
        close = ((t.max(1) > t0 - NEAR) & (t.min(1) < t1 + NEAR) & (lat.max(1) > l0 - NEAR) & (lat.min(1) < l1 + NEAR)
                 & (y.min(1) < high + 3) & (y.max(1) > high - 30))
        if box is not None:  # the model after a change: whatever reaches the faces looked at before, however far they run
            close = ((tri.max(1) >= box[0]) & (tri.min(1) <= box[1])).all(1)
        if also is not None and n < len(also):
            close[:len(also[n])] |= also[n][:len(close)]
            close[len(also[n]):] = True  # faces a mend added (fill_lost) count wherever they are
        picked.append(close)
        if not close.any():
            continue
        name = part.material.split(".")[0]
        keys, flat2d, _, offs = seen_as(tri[close], np.round(top))
        for key, q, off, c in zip(keys, flat2d, offs, tri[close] - np.round(top)):
            seen[(name,) + key].append((outline(q), off, c))
    return seen, picked


_models = None  # in a worker process: the parts and world corners of both models


def _open_models(before: Path, after: Path) -> None:
    global _models
    _models = load(before)[1:] + load(after)[1:]


def _lost_at(foot, views) -> dict:
    """The losses near one panel, by material, view and bounds."""
    pb, wb, pa, wa = _models
    out = {}
    a, picked = near_faces(pb, wb, foot)
    looked = np.concatenate([w[p.triangles[k]].reshape(-1, 3) for p, w, k in zip(pb, wb, picked) if k.any()])
    box = (looked.min(0) - 0.05, looked.max(0) + 0.05)
    b, _ = near_faces(pa, wa, foot, picked if [p.material for p in pa] == [p.material for p in pb] else None, box)
    o = np.round(foot[0])
    for key, shapes in a.items():
        if key[1] not in views:
            continue
        # each face against what lies within 3.5 cm of its own plane (looser than the mend's 1.2 cm, so what it filled
        # counts here): a tread above does not stand in for a deck below, nor one skirt layer for the next
        gone = unary_union([uncovered(q, cover(b, key, off, 0.035, c)) for q, off, c in shapes])
        gone = gone.buffer(-SLIVER).buffer(SLIVER)
        if key[1] == "side":
            r = np.radians(key[2])
            shift = np.array([o @ [-np.sin(r), 0, np.cos(r)], o[1]] * 2)
        else:
            shift = np.array([o[0], o[2]] * 2)
        for piece in getattr(gone, "geoms", [gone]):
            if piece.area > SMALLEST:
                bounds = np.round(np.array(piece.bounds) + shift, 1).tolist()
                out[(key[0], key[1], tuple(bounds))] = (key[0], " ".join(map(str, key[1:3])), piece.area, bounds)
    return out


def lost(before: Path, after: Path, views=("side", "up")) -> list[tuple]:
    """(material, view, area lost in m2, bounds) for every loss over SMALLEST near the step panels of BEFORE. Seen from below
    is left out unless asked for: at a panel's foot those faces lie on the floor. Each panel is looked at from its own top
    (seen_as); a loss two panels share is listed once, in world bounds (along the plane and up, or x and z)."""
    _, parts, world = load(before)
    feet = panels(parts, world)
    out = {}
    with ProcessPoolExecutor(WORKERS, get_context("spawn"), _open_models, (before, after)) as pool:
        for found in pool.map(_lost_at, feet, [views] * len(feet)):
            out |= found
    return list(out.values())


def report(before: Path, after: Path) -> int:
    rows = lost(before, after)
    for name, view, area, bounds in rows:
        print(f"{after.name}: {name} seen from {view}: {area:.3f} m2 lost, in {bounds}")
    print(f"{after.name}: {len(rows)} places lost surface near the step panels of {before.name}")
    return int(bool(rows))


def self_test() -> None:
    """The made-up escalator against itself passes; with its far end cut back a metre it must fail."""
    import tempfile
    from check_step_soffits import made_up
    from lay_signs import Glb
    folder = Path(tempfile.mkdtemp())
    before, after = made_up(False, folder), folder / "cut.glb"
    assert not lost(before, before), "an unchanged model lost surface"
    glb = Glb(before)
    part = glb.parts()[0]
    pos = glb.read(part.primitive["attributes"]["POSITION"])
    pos[:, 0] = np.minimum(pos[:, 0], pos[:, 0].max() - 1.0)
    glb.write(after)
    assert lost(before, after), "a metre of panel taken away was not seen"
    print("check_lost_surface: self test passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        self_test()
    elif len(sys.argv) == 3:
        sys.exit(report(Path(sys.argv[1]), Path(sys.argv[2])))
    else:
        sys.exit(__doc__)
