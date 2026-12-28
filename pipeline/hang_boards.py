"""Carries the rods of the red platform boards up to the ceiling that is really over them.

    hang_boards.py MODEL.glb ... [--write]

The station builders give each board's rods one height for the ceiling, but over many boards the real surface is higher: between
beams, in a waffle, over a slat. Those rods ended in the air. This looks straight up from each rod's top and moves the top there.
Without --write it only lists them."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lay_signs import Glb  # noqa: E402

LED = re.compile(r"^stn_(?:[a-z0-9]+_)?led(?:_red|_sign)?(?:\.\d+)?$")  # platformSigns.js LED_MATERIAL
LETTERING = re.compile(r"_(?:ink|letters|words|white|symbols)")  # a slim letter beside a board is no rod: "El Cerrito" was drawn out to 30 cm
ROD_WIDE, PLATE_WIDE = 0.09, 0.22  # what is a rod, and what may be the plate at its top
SIDE, OVER = 0.35, 0.45  # a rod stands this near its board's faces in plan, and starts this near over them
TOUCHES, FURTHEST = 0.03, 1.6  # a gap smaller than this is none; no rod is made longer than this


def board_boxes(led: np.ndarray) -> list[list[np.ndarray]]:
    """The boxes round the lit faces, the two faces of a board (or its letters) as one."""
    boxes: list[list[np.ndarray]] = []
    for t in led:
        lo, hi = t.min(0), t.max(0)
        near = [b for b in boxes if np.all(lo - 0.3 <= b[1]) and np.all(b[0] - 0.3 <= hi)]
        boxes = [b for b in boxes if not any(b is n for n in near)]
        boxes.append([np.min([lo, *(b[0] for b in near)], 0), np.max([hi, *(b[1] for b in near)], 0)])
    return boxes


def pieces(corners: np.ndarray) -> np.ndarray:
    """Which connected piece each triangle (n, 3, 3) belongs to; corners closer than 2 mm are one."""
    _, v = np.unique(np.round(corners.reshape(-1, 3) * 500).astype(np.int64), axis=0, return_inverse=True)
    v = v.reshape(-1, 3)
    joins = coo_matrix((np.ones(2 * len(v)), (np.r_[v[:, 0], v[:, 1]], np.r_[v[:, 1], v[:, 2]])), (v.max() + 1,) * 2)
    return connected_components(joins, False)[1][v[:, 0]]


def heights_over(x: float, z: float, tris: np.ndarray) -> np.ndarray:
    """The heights at which an upright line through (x, z) meets the triangles."""
    a, b, c = (tris[:, i][:, [0, 2]] - (x, z) for i in range(3))
    cross = lambda p, q: p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]  # noqa: E731
    wa, wb, wc = cross(b, c), cross(c, a), cross(a, b)
    total = wa + wb + wc
    hit = (np.abs(total) > 1e-9) & (((wa >= 0) & (wb >= 0) & (wc >= 0)) | ((wa <= 0) & (wb <= 0) & (wc <= 0)))
    w = np.stack([wa, wb, wc], 1)[hit] / total[hit][:, None]
    return (w * tris[hit][:, :, 1]).sum(1)


def rods(led: np.ndarray, tris: np.ndarray) -> list[tuple[np.ndarray, float, float]]:
    """(the triangles that move, where the rod's top is, how far up the surface over it lies) for every rod that ends in the air."""
    found = []
    low, high = tris.min(1), tris.max(1)
    for lo, hi in board_boxes(led):
        near = np.flatnonzero(np.all(low <= hi + (SIDE, 3.0, SIDE), 1) & np.all(high >= lo - (SIDE, 0.0, SIDE), 1))
        lab = pieces(tris[near])
        box = [(tris[near][lab == k].min((0, 1)), tris[near][lab == k].max((0, 1))) for k in range(lab.max() + 1)]
        slim = [k for k, (p, q) in enumerate(box) if max(q[0] - p[0], q[2] - p[2]) < ROD_WIDE and q[1] - p[1] > 0.04 and p[1] < hi[1] + OVER and q[1] > hi[1] + 0.05
                and p[0] > lo[0] - SIDE and q[0] < hi[0] + SIDE and p[2] > lo[2] - SIDE and q[2] < hi[2] + SIDE]
        for k in slim:
            p, q = box[k]
            x, z, top = (p[0] + q[0]) / 2, (p[2] + q[2]) / 2, q[1]
            plate = [j for j, (a, b) in enumerate(box) if j != k and max(b[0] - a[0], b[2] - a[2]) < PLATE_WIDE and b[1] - a[1] < 0.12 and abs(b[1] - top) < 0.05
                     and a[0] < x < b[0] and a[2] < z < b[2]]
            top = max([top, *(box[j][1][1] for j in plate)])
            rest = tris[near][~np.isin(lab, [k, *plate])]
            y = heights_over(x, z, rest)
            if ((y > max(p[1], hi[1]) + 0.08) & (y < top + TOUCHES)).any():
                continue  # it reaches a surface, or goes through one
            y = y[y >= top + TOUCHES]
            if len(y) and y.min() - top < FURTHEST:
                found.append((near[np.isin(lab, [k, *plate])], float(top), float(y.min() - top)))
    return found


def raise_rods(path: Path, write: bool) -> list[float]:
    glb = Glb(path)
    parts = glb.parts()
    places = [glb.read(p.primitive["attributes"]["POSITION"]).astype(float) @ p.place[:3, :3].T + p.place[:3, 3] for p in parts]
    is_led = [bool(LED.match(p.material)) for p in parts]
    tris = [w[p.triangles.astype(int)] for w, p in zip(places, parts)]
    if not any(is_led):
        return []
    led = np.concatenate([t for t, flag in zip(tris, is_led) if flag])
    solid = [i for i, flag in enumerate(is_led) if not flag and not LETTERING.search(parts[i].material)]
    owner = np.concatenate([np.full(len(tris[i]), i) for i in solid])
    row = np.concatenate([np.arange(len(tris[i])) for i in solid])
    gaps = []
    for which, top, gap in rods(led, np.concatenate([tris[i] for i in solid])):
        if all(parts[i].material.startswith("stn_led_clamp") for i in np.unique(owner[which])):
            continue  # red_boards.py ends its posts at the first thing they meet, which may be off their middle
        gaps.append(gap)
        for i in np.unique(owner[which]) if write else ():
            corners = np.unique(parts[i].triangles[row[which[owner[which] == i]]].astype(int))
            corners = corners[places[i][corners, 1] > top - 0.05]
            index = parts[i].primitive["attributes"]["POSITION"]
            data = glb.read(index)  # a view of the file: what is written here is in it
            data[corners] += (np.linalg.inv(parts[i].place[:3, :3]) @ (0.0, gap, 0.0)).astype(data.dtype)
            glb.note_range(index, data)
    if write and gaps:
        glb.write(path)
    return gaps


def main() -> None:
    write = "--write" in sys.argv
    for path in (Path(a) for a in sys.argv[1:] if a != "--write"):
        gaps = raise_rods(path, write)
        if gaps:
            print(f"{path.stem}: {len(gaps)} rods {'raised' if write else 'end in the air'}, by {min(gaps):.2f} to {max(gaps):.2f} m")


if __name__ == "__main__":
    main()
