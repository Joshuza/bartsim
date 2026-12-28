"""Finds station walls that are built inside out, as a driver would meet them.

The game draws each surface from its front only, so a wall facing the wrong way is invisible and the
cab looks through it into the dark. It happened to the ribs at Downtown Berkeley and to the lower
platform's wall at 12th St. This check stands in the cab every 25 m
through each station, in both directions, looks out along a fan of lines, and lists every material
that is met from behind first. A few stray hits are normal (the back of a sign, the underside of an
edge). A wall shows up as a share of several percent.

  python3 pipeline/station_faces.py [part of a station's file name]      # about 10 s a station
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from glb_file import accessor, read_glb

ROOT = Path(__file__).resolve().parent.parent
SF = ROOT / "assets" / "sf"
EYE_U, STEP_M, REACH_M = 2.7, 25.0, 60.0  # the Cab Cam's eye height over the rail; how often to look, and how far
WARN = 0.03  # share of all lines that meet one material from behind before it is called a fault
LINES = ("centerline_red.json", "centerline_red_toward_millbrae.json", "centerline_red_millbrae.json", "centerline_red_millbrae_toward_millbrae.json")  # as driven


def triangles(glb: Path) -> tuple[np.ndarray, list[str], np.ndarray]:
    """Every single-sided triangle in world axes (x east, y up, z south), its material's name, and which material."""
    doc, blob = read_glb(glb)
    names = [m["name"].split(".")[0] for m in doc["materials"]]
    tris, which = [], []
    for node in doc["nodes"]:
        if "mesh" not in node:
            continue
        q = np.array(node.get("rotation", (0, 0, 0, 1)), float)
        move, size = np.array(node.get("translation", (0, 0, 0)), float), np.array(node.get("scale", (1, 1, 1)), float)
        for part in doc["meshes"][node["mesh"]]["primitives"]:
            if doc["materials"][part["material"]].get("doubleSided"):
                continue
            p = accessor(doc, blob, part["attributes"]["POSITION"]).astype(float) * size
            p = p + 2 * np.cross(q[:3], np.cross(q[:3], p) + q[3] * p) + move
            t = p[accessor(doc, blob, part["indices"]).reshape(-1, 3)]
            tris.append(t)
            which.append(np.full(len(t), part["material"]))
    return np.concatenate(tris), names, np.concatenate(which)


def first_hits(eye: np.ndarray, rays: np.ndarray, tris: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """For each line from the eye: the nearest triangle met (-1 for none), and whether from behind (Moller and Trumbore, 1997)."""
    a, e1, e2 = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    normal = np.cross(e1, e2)
    near, behind = np.full(len(rays), -1), np.zeros(len(rays), bool)
    s = eye - a
    q = np.cross(s, e1)
    reach = (e2 * q).sum(1)
    for k, d in enumerate(rays):
        h = np.cross(d, e2)
        det = (e1 * h).sum(1)
        with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
            f = 1 / det
            u, v, t = f * (s * h).sum(1), f * (q @ d), f * reach
        ok = (abs(det) > 1e-9) & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0.3)
        if ok.any():
            near[k] = np.where(ok, t, np.inf).argmin()
            behind[k] = normal[near[k]] @ d > 0
    return near, behind


def fan(forward: np.ndarray) -> np.ndarray:
    """Lines of sight: 75 degrees to each side, from 10 below the horizon to 35 above."""
    side = np.array((-forward[2], 0.0, forward[0]))
    az, up = np.meshgrid(np.radians(np.arange(-75, 76, 10)), np.radians(np.arange(-10, 36, 9)))
    az, up = az.ravel()[:, None], up.ravel()[:, None]
    return np.cos(up) * (np.cos(az) * forward + np.sin(az) * side) + np.sin(up) * np.array((0.0, 1.0, 0.0))


def check(glb: Path, lines: list[np.ndarray]) -> list[tuple[str, float]]:
    tris, names, which = triangles(glb)
    middle = tris.mean(1)
    lo, hi = middle.min(0) - 2, middle.max(0) + 2
    met, total = Counter(), 0
    for line in lines:  # each track's own direction of travel
        at = np.c_[line[:, 1], line[:, 3] + EYE_U, -line[:, 2]]
        inside = np.nonzero(((at > lo) & (at < hi)).all(1))[0]
        spacing = max(1, round(STEP_M / abs(line[1, 0] - line[0, 0])))
        for i in inside[inside < len(at) - 1][::spacing]:
            ahead = (at[i + 1] - at[i]) * (1, 0, 1)
            keep = np.linalg.norm(middle - at[i], axis=1) < REACH_M
            near, behind = first_hits(at[i], fan(ahead / np.linalg.norm(ahead)), tris[keep])
            total += len(near)
            met.update(names[m] for m in which[keep][near[behind]])
    return [(name, n / max(total, 1)) for name, n in met.most_common(4)]


def self_check() -> None:
    """A wall ahead: seen from the front it is met from the front, and turned round it is met from behind."""
    wall = np.array([[(5.0, -9, -9), (5.0, -9, 9), (5.0, 9, 0)]], float)
    ray = np.array([(1.0, 0, 0)])
    (_, one), (_, other) = first_hits(np.zeros(3), ray, wall), first_hits(np.zeros(3), ray, wall[:, ::-1])
    assert one[0] != other[0]


if __name__ == "__main__":
    self_check()
    lines = [np.array([p[:4] for p in json.loads((SF / f).read_text())["points"]], float) for f in LINES]
    want = sys.argv[1] if len(sys.argv) > 1 else ""
    faults = 0
    for glb in sorted((SF / "stations").glob("*.glb")):
        if ".web." in glb.name or want not in glb.name:
            continue
        found = check(glb, lines)
        faults += any(share > WARN for _, share in found)
        print(f"{glb.stem:42s}", ", ".join(f"{name} {share:.1%}{' FAULT' if share > WARN else ''}" for name, share in found) or "every surface faces the cab", flush=True)
    sys.exit(1 if faults else 0)
