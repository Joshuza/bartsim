"""Sign plates covered by the dressing: a map, notice, exit or board in a station model with one of the small things of
assets/sf/dressing.json hung or standing in front of it, so that nobody can read it (a "Stay behind the yellow
strip" case over the system map at South San Francisco and MacArthur).

For every sign-like face of the model (check_blank_signs.py's plates and pictures, less its KNOWN blank ones), a dressing thing
covers it when its box reaches more than IN_FRONT_M out of the face, starts less than COVER_M in front of it (or up to BEHIND_M
behind, for a cabinet hung on the wall round a plate that stands proud of the wall), and, seen straight on, overlaps the face by
more than OVERLAP_M2: a fire alarm box on a map counts as well as a case over it. Reads only,
unless --drop is given.

  tools/lidar/.venv/bin/python pipeline/check_dressing_covers.py MODEL.glb [...]          one line per covered plate
  tools/lidar/.venv/bin/python pipeline/check_dressing_covers.py --test MODEL.glb [...]   exit 1 if any is covered
  tools/lidar/.venv/bin/python pipeline/check_dressing_covers.py --drop OUT.json MODEL.glb [...]
      writes dressing.json to OUT.json without the wall notices and cases that cover a plate; every other line stays byte for byte

DRESSING_OUT names another dressing.json to read (pipeline/place_dressing.py)."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_step_soffits as cs  # noqa: E402
from check_blank_signs import NOT_PLATE, PLATE, _face, _known  # noqa: E402
from check_signs import IS_SIGN, NOT_SIGN, pieces  # noqa: E402
from people_benches import model_of, turned  # noqa: E402
from place_dressing import ACROSS, LOWER, OUT, kind_boxes  # noqa: E402
from dressing_mix import OTHER  # noqa: E402

COVER_M, BEHIND_M, IN_FRONT_M, OVERLAP_M2, LEAST_M2 = 0.30, 0.15, 0.005, 0.005, 0.02
READ_M = 4.0  # a face longer than this is a wall finish (Montgomery's bank panels, the tiled art bands), read in passing, not a plate
PICTURE = re.compile(r"picture|mural|_art\b", re.I)  # the framed pictures on station walls
WALL_FINISH = re.compile(r"bank_panel|end_panel|wall_art", re.I)  # wall cladding that cases and cabinets hang on in the real stations
HUNG = re.compile(r"^(notice_|case_|advert|no_smoking|warning|danger)")  # what --drop may take down: notices and cases on walls
FACES = [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5)]


def things_of(model: Path, told: dict, sizes: dict) -> list[tuple[str, int, str, np.ndarray]]:
    """Each dressing thing of the stations drawn in this model: its station key, its place in that station's list, its kind, its
    box as 12 triangles in the world (place_dressing.boxes_of, one thing at a time)."""
    found = []
    for key, station in told["stations"].items():
        name = key
        for tail in (LOWER, ACROSS, OTHER):
            name = name.removesuffix(tail)
        if model_of(name).stem != model.stem:
            continue
        for k, (kind, x, y, z, *turn, size, tall) in enumerate(station["things"]):
            kind = told["kinds"][kind]
            if kind.startswith("mark_"):
                continue
            low, high = sizes[kind]
            corners = np.array([[(low, high)[i][0], (low, high)[j][1], (low, high)[c][2]] for i in (0, 1) for j in (0, 1) for c in (0, 1)]) * [size, size * tall, size]
            corners = turned(corners, turn) + [x, y, z] + station["at"]
            found.append((key, k, kind, np.array([corners[[a, b, c]] for p, q, r, s in FACES for a, b, c in ((p, q, r), (p, r, s))])))
    return found


def _axes(n: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Two directions along a face with normal n: across and up the wall (glTF y is up), or along x and z for a ceiling or floor."""
    across = np.cross([0.0, 1.0, 0.0], n)
    if np.linalg.norm(across) < 0.1:
        return np.array([1.0, 0.0, 0.0]), np.array([0.0, 0.0, 1.0])
    across /= np.linalg.norm(across)
    return across, np.cross(n, across)


def covered(model: Path, things: list) -> list[tuple]:
    """(station key, index, kind, the plate's material, its area, its middle, its normal) for each plate a thing covers."""
    if not things:
        return []
    glb, parts, world = cs.load(model)
    boxes = np.concatenate([t for *_, t in things])
    owner = np.repeat(np.arange(len(things)), 12)
    low, high = boxes.min(1), boxes.max(1)
    found = []
    for part, w in zip(parts, world):
        name = part.material
        sign = (PLATE.search(name) or IS_SIGN.search(name) or PICTURE.search(name)) and not (NOT_PLATE.search(name) or NOT_SIGN.search(name))
        if not sign or WALL_FINISH.search(name):
            continue
        t = w[part.triangles]
        cross = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        size = np.linalg.norm(cross, axis=1)
        t, cross, size = t[size > 1e-9], cross[size > 1e-9], size[size > 1e-9]
        if not len(t):
            continue
        normal = cross / size[:, None]
        ids = pieces(t, normal)
        for piece in np.unique(ids):
            mine = ids == piece
            area = size[mine].sum() / 2
            n = normal[mine][np.argmax(size[mine])]
            shape = _face(n, t[mine].reshape(-1, 3))
            if area < LEAST_M2 or shape is None or max(shape) > READ_M or _known(model.stem, name, shape):  # wall finish, or blank on purpose
                continue
            pts = t[mine].reshape(-1, 3)
            across, up = _axes(n)
            plate = np.stack([pts @ across, pts @ up], 1)
            p_lo, p_hi = plate.min(0), plate.max(0)
            face = float(np.median(pts @ n))
            lo = np.minimum((pts - n * BEHIND_M).min(0), (pts + n * COVER_M).min(0)) - 0.01
            hi = np.maximum((pts - n * BEHIND_M).max(0), (pts + n * COVER_M).max(0)) + 0.01
            near = np.flatnonzero((high >= lo).all(1) & (low <= hi).all(1))
            for who in np.unique(owner[near]):
                corners = boxes[owner == who].reshape(-1, 3)
                deep = corners @ n - face
                if deep.max() < IN_FRONT_M or deep.min() > COVER_M or deep.min() < -BEHIND_M:
                    continue
                flat = np.stack([corners @ across, corners @ up], 1)
                overlap = np.clip(np.minimum(p_hi, flat.max(0)) - np.maximum(p_lo, flat.min(0)), 0, None).prod()
                if overlap > OVERLAP_M2:
                    key, k, kind, _ = things[who]
                    if (key, k, name) not in {(r[0], r[1], r[3]) for r in found}:
                        found.append((key, k, kind, name, round(float(area), 2), pts.mean(0).round(2).tolist(), n.round(3).tolist()))
    return found


def main(args: list[str]) -> int:
    testing, drop = args[:1] == ["--test"], args[1] if args[:1] == ["--drop"] else None
    models = [Path(a) for a in args[(2 if drop else 1 if testing else 0):]]
    told, sizes = json.loads(OUT.read_text()), kind_boxes()
    rows = [row for model in models for row in covered(model, things_of(model, told, sizes))]
    for row in rows:
        print("\t".join(str(x) for x in row), flush=True)
    if drop:
        gone = {(key, k) for key, k, kind, *_ in rows if HUNG.match(kind)}
        lines = OUT.read_text().splitlines(keepends=True)
        for i, line in enumerate(lines):
            if not line.startswith(' "'):
                continue
            key, _, rest = line[1:].partition(": ")
            key = json.loads(key)
            if not any(g[0] == key for g in gone):
                continue
            tail = "," if rest.rstrip("\n").endswith(",") else ""
            station = json.loads(rest.rstrip("\n").removesuffix(","))
            station["things"] = [t for k, t in enumerate(station["things"]) if (key, k) not in gone]
            lines[i] = f" {json.dumps(key)}: {json.dumps(station, separators=(',', ':'))}{tail}\n"
        Path(drop).write_text("".join(lines))
        print(f"wrote {drop} without {len(gone)} notices and cases; {sum(not HUNG.match(r[2]) for r in rows)} other things still cover a plate")
    if testing and rows:
        print(f"{len(rows)} sign plates covered by the dressing: run pipeline/check_dressing_covers.py --drop, or move the thing", file=sys.stderr)
    return 1 if testing and rows else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
