"""Mend the hanging way boards of a finished station without building or baking it again.

Older boards have three faults that blender/way_boards.py no longer makes:
  - the coloured ground lies in the plane of its black case, so the case shows through it: it goes PROUD_M in front, and
    what is on it as far in front of the ground as before, STEP_M at least;
  - words run over the end of the board: that end is moved out until MARGIN_M is bare;
  - the round plates the rods end in are open below, and riders look up into them: they get an underside.
Every other number in the file stays as it is. A file with nothing to mend is written unchanged.

  tools/lidar/.venv/bin/python pipeline/mend_way_boards.py station.glb out.glb
Then pipeline/check_sign_text.py out.glb should list nothing, and the web copy has to be made again (npm run optimize).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data/stations/platform_fit"))
from check_sign_text import GROUND, STEP_M as FLICKER_M, normals  # noqa: E402
from check_signs import pieces  # noqa: E402
from glb import Model  # noqa: E402

PROUD_M, STEP_M = 0.005, 0.0055
FOOT_M = 0.0015  # a ground's lower edge goes up this much, or it cuts into the row below on a grade
MARGIN_M = 0.14  # of a 1.7 m board: the bare end in YouTube c36XY7X89Zs t1177 (12th St, "13th St")
LEAST_PANEL_M2 = 0.1
ON_BOARD = re.compile(r"way_|sign_white|board_|letter|ink|plane|symbol", re.I)
CASE = re.compile(r"plain|trim|way_case", re.I)
PLATE_WIDE_M, PLATE_HIGH_M, PLATE_SIDES = (0.17, 0.20), (0.004, 0.045), 16


def frame(way: np.ndarray) -> np.ndarray:
    """Along the board, up, and out of its face, as rows."""
    along = np.cross([0, 1, 0], way)
    return np.array([along / np.linalg.norm(along), [0, 1, 0], way])


class Station:
    def __init__(self, path: Path) -> None:
        self.model = Model(path)
        self.parts = self.model.parts
        self.points = [self.model.world(p) for p in self.parts]
        self.moved: set[int] = set()

    def panels(self) -> list[tuple[np.ndarray, np.ndarray]]:
        """The faces of the coloured grounds: corners and direction."""
        found = []
        for p, at in zip(self.parts, self.points):
            if not GROUND.search(p.material):
                continue
            tris = at[p.faces]
            normal = normals(tris)
            keep = np.abs(normal[:, 1]) < 0.05
            tris, normal = tris[keep], normal[keep]
            piece = pieces(tris, normal)
            area = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1) / 2
            found += [(tris[piece == k].reshape(-1, 3), normal[piece == k][0]) for k in np.unique(piece) if area[piece == k].sum() > LEAST_PANEL_M2]
        return found

    def near(self, wanted: re.Pattern, middle: np.ndarray, reach: float):
        for k, p in enumerate(self.parts):
            if wanted.search(p.material):
                close = np.flatnonzero(np.linalg.norm(self.points[k] - middle, axis=1) < reach)
                if len(close):
                    yield k, close

    def shift(self, k: int, which: np.ndarray, by: np.ndarray) -> None:
        self.points[k][which] += by
        self.moved.add(k)

    def widen(self, corners: np.ndarray, way: np.ndarray) -> float:
        """Moves out the end of a board that its words run over."""
        axes = frame(way)
        middle = corners.mean(0)
        half = np.abs((corners - middle) @ axes.T).max(0)
        low, high = 0.0, 0.0
        for k, close in self.near(ON_BOARD, middle, half[0] + 0.4):
            if GROUND.search(self.parts[k].material):
                continue
            a, u, d = ((self.points[k][close] - middle) @ axes.T).T
            on = (np.abs(u) < half[1]) & (d > 0.001) & (d < 0.02) & (np.abs(a) < half[0] + 0.10)  # the board beside it begins 13 cm on
            if on.any():
                low, high = min(low, a[on].min()), max(high, a[on].max())
        over = max(high, -low) - half[0]
        if over <= 0:
            return 0.0
        side, by = (1 if high > -low else -1), over + MARGIN_M
        for k, close in self.near(CASE, middle, half[0] + 0.4):
            self.end_out(k, close, middle, axes, half, side, by)
        for k, close in self.near(GROUND, middle, half[0] + 0.4):
            self.end_out(k, close, middle, axes, half, side, by)
        return by

    def end_out(self, k: int, close: np.ndarray, middle: np.ndarray, axes: np.ndarray, half: np.ndarray, side: int, by: float) -> None:
        a, u, d = ((self.points[k][close] - middle) @ axes.T).T
        end = (np.abs(a * side - half[0]) < 0.03) & (np.abs(u) < half[1] + 0.03) & (d > -0.2) & (d < 0.01)
        if end.any():
            self.shift(k, close[end], side * by * axes[0])

    def lift(self, corners: np.ndarray, way: np.ndarray) -> bool:
        """Brings a ground out of the plane of its case, with what is on it."""
        axes = frame(way)
        middle = corners.mean(0)
        half = np.abs((corners - middle) @ axes.T).max(0)
        depths = []
        for k, _ in self.near(CASE, middle, half[0] + 0.1):
            p, at = self.parts[k], self.points[k]
            tris = at[p.faces]
            tris = tris[np.linalg.norm(tris.mean(1) - middle, axis=1) < half[0] + 0.3]
            if len(tris):
                local = (tris - middle) @ axes.T
                flat = (normals(tris) @ way > 0.999) & (np.abs(local[..., 2]).max(1) < FLICKER_M) & (np.ptp(local[..., 0], axis=1) > half[0])
                depths += local[flat][..., 2].max(1).tolist()
        if not depths:
            return False
        case = max(depths)
        for k, close in self.near(ON_BOARD, middle, half[0] + 0.4):
            a, u, d = ((self.points[k][close] - middle) @ axes.T).T
            on = (np.abs(a) < half[0] + 0.02) & (np.abs(u) < half[1] + 0.001) & (d > -0.0005) & (d < 0.02)
            level = d[on] < 0.001
            want = case + PROUD_M + np.where(level, 0.0, np.maximum(d[on], STEP_M))
            if on.any():
                foot = GROUND.search(self.parts[k].material) and u[on] < 0.002 - half[1]
                self.shift(k, close[on], (want - d[on])[:, None] * way + np.where(foot, FOOT_M, 0.0)[..., None] * [0, 1, 0])
        return True

    def close_plates(self) -> int:
        """An underside for every open round plate."""
        count = 0
        for k, p in enumerate(self.parts):
            if not CASE.search(p.material):
                continue
            at = self.points[k]
            corners = at[p.faces]
            small = np.flatnonzero(np.ptp(corners, axis=1).max(1) < 0.05)
            if not len(small):
                continue
            # one plate has 32 small upright triangles round one middle: found from the walls' inward directions
            tris = corners[small]
            n = normals(tris)
            side = np.abs(n[:, 1]) < 0.01
            small, tris, n = small[side], tris[side], n[side]
            if len(small) < 2 * PLATE_SIDES:
                continue
            centre = tris.reshape(-1, 3, 3).mean(1)
            centre = centre - n * 0.0932  # a side's middle lies cos(11.25 degrees) of the radius from the axis
            rings, done = cKDTree(centre[:, [0, 2]]), np.zeros(len(small), bool)
            pairs, new_faces, first = [], [], len(at)
            for i in range(len(small)):
                if done[i]:
                    continue
                ring = np.array([j for j in rings.query_ball_point(centre[i, [0, 2]], 0.0135) if abs(centre[j, 1] - centre[i, 1]) < 0.045])
                done[ring] = True
                if len(ring) != 2 * PLATE_SIDES:
                    continue
                own = np.unique(p.faces[small[ring]])
                box = np.ptp(at[own], axis=0)
                if not (PLATE_WIDE_M[0] < box[0] < PLATE_WIDE_M[1] and PLATE_WIDE_M[0] < box[2] < PLATE_WIDE_M[1] and PLATE_HIGH_M[0] < box[1] < PLATE_HIGH_M[1]):
                    continue
                low = own[at[own, 1] < at[own, 1].min() + 0.002]
                middle = at[low].mean(0)
                turn = np.arctan2(at[low, 2] - middle[2], at[low, 0] - middle[0])
                _, one = np.unique(np.round((turn - turn[0]) * PLATE_SIDES / (2 * np.pi)).astype(int) % PLATE_SIDES, return_index=True)
                low = low[one]
                if len(low) != PLATE_SIDES:
                    continue
                start = first + len(pairs)
                pairs += low.tolist()
                new_faces += [(start, start + j, start + j + 1) for j in range(1, PLATE_SIDES - 1)]
                count += 1
            if pairs:
                same = np.repeat(np.array(pairs)[:, None], 2, 1)
                self.put_points(k)
                self.model.longer(p, np.r_[p.faces, np.array(new_faces)], same, np.zeros(len(pairs)))
                n_all = self.model.read(p.fields["NORMAL"])
                n_all[first:] = self.model.back(p, np.tile([0.0, -1.0, 0.0], (len(pairs), 1)), shift=False)
                self.model.put(p.fields["NORMAL"], n_all)
        return count

    def put_points(self, k: int) -> None:
        if k in self.moved:
            self.model.put(self.parts[k].position, self.model.back(self.parts[k], self.points[k]))
            self.moved.discard(k)

    def write(self, path: Path) -> None:
        for k in list(self.moved):
            self.put_points(k)
        path.write_bytes(self.model.file())


def main(src: str, out: str) -> None:
    station = Station(Path(src))
    wide = []
    while grown := next((w for w in (station.widen(*panel) for panel in station.panels()) if w), 0.0):  # read again after each: a board has two faces
        wide.append(grown)
    lifted = sum(station.lift(*panel) for panel in station.panels())
    plates = station.close_plates()
    if wide or lifted or plates:
        station.write(Path(out))
    else:
        Path(out).write_bytes(Path(src).read_bytes())
    print(f"{Path(src).name}: {len(wide)} boards made wider by {', '.join(f'{w * 100:.0f}' for w in wide)} cm, {lifted} grounds brought forward, {plates} plates closed")


if __name__ == "__main__":
    main(*sys.argv[1:])
