"""The recesses in the tall wall on the right just north of Colma station's yard, with the cabinets in them.

[FILM] Tunnel Vision's cab film at s -4545 to -4518, laid flat on the wall (its joint then falls at 3.95 m, where it stands):
places along the track are good to about 0.3 m and heights to 0.1 m. How deep everything is, is ASSUMED by eye.
wall_openings cuts the wall's face and fill sets the rest behind and before it. All of it but the railing and the pipes is drawn
from one small picture, data/open_air/tex/colma_wall_bays.jpg (pipeline/colma_bays_paint.py), in one draw call.
"""
import numpy as np

import wall_fittings as wf

# From s, to s, from and to what height over the rail, how deep, and the part of the picture on its back.
BAYS = ((-4538.3, -4534.0, 0.15, 3.0, 1.4, "teal"), (-4532.4, -4531.2, 0.3, 2.2, 0.3, "shade"), (-4523.0, -4518.5, 0.15, 2.85, 1.3, "shade"),
        (-4514.9, -4512.4, 0.15, 2.65, 0.9, "boards"), (-4507.6, -4506.3, 1.65, 2.25, 0.3, "boards"))
# A block: from s, to s, from and to what height, from and to how far behind the wall's face, and the picture's part on its front and sides.
BLOCKS = (
    (-4538.0, -4535.9, 0.15, 2.4, 0.3, 1.2, "cabinet", "mint"), (-4532.3, -4531.5, 1.5, 2.1, 0.05, 0.3, "pale", "pale"), (-4531.45, -4531.25, 0.3, 2.1, 0.05, 0.3, "steel", "steel"),
    (-4520.3, -4519.3, 0.15, 2.25, 0.1, 1.1, "cabinet", "rust"),
    (-4523.0, -4521.4, 1.72, 1.88, 0.15, 0.8, "wood", "wood"), (-4522.9, -4521.7, 1.15, 1.72, 0.35, 0.8, "dark", "dark"),
    (-4523.0, -4520.8, 0.95, 1.05, 0.1, 0.8, "wood", "wood"), (-4523.0, -4520.8, 0.5, 0.6, 0.1, 0.8, "wood", "wood"),
    (-4518.4, -4517.95, 2.75, 3.9, -0.2, 0.0, "steel", "steel"), (-4516.3, -4515.9, 2.75, 3.9, -0.2, 0.0, "steel", "steel"), (-4515.9, -4515.2, 2.8, 3.45, -0.12, 0.0, "steel", "steel"),
    (-4516.9, -4516.5, 0.5, 1.1, -0.14, 0.0, "steel", "steel"), (-4508.4, -4507.9, 0.4, 1.0, -0.14, 0.0, "steel", "steel"))
BARS = ((-4535.9, -4534.0, 1.0, 0.1, 0.05), (-4535.9, -4534.0, 1.5, 0.1, 0.05),  # from s, to s, height, how far behind the face, thickness
        (-4517.95, -4516.3, 3.05, -0.12, 0.14), (-4517.95, -4516.3, 3.38, -0.12, 0.14), (-4517.95, -4516.3, 3.71, -0.12, 0.14))
RISER_S, RISER_T, RISER_OFF_M, RISER_TOP_M, RISER_BRACKETS = -4523.35, 0.22, 0.2, 6.4, (1.1, 3.0, 4.7)  # the thick pipe up the wall and over its top

# The picture's parts: left, bottom, right, top, as shares of it.
PARTS = {"shade": (0.0, 0.5, 0.5, 1.0), "teal": (0.5, 0.5, 1.0, 1.0), "boards": (0.0, 0.0, 0.25, 0.5), "cabinet": (0.25, 0.0, 0.5, 0.5), "rust": (0.5, 0.0, 0.75, 0.5),
         "wood": (0.75, 0.25, 0.875, 0.5), "steel": (0.875, 0.25, 1.0, 0.5), "mint": (0.75, 0.0, 0.875, 0.25), "pale": (0.875, 0.125, 1.0, 0.25), "dark": (0.875, 0.0, 1.0, 0.125)}
INSET = 0.004  # keeps a face off its neighbour's part of the picture


def spans(s0: float, s1: float) -> list[tuple[float, float, tuple | None]]:
    """The wall between two points, cut where a recess starts or ends: from s, to s, and the recess there."""
    cuts = sorted({s0, s1, *(v for bay in BAYS for v in bay[:2] if s0 < v < s1)})
    return [(a, c, next((bay for bay in BAYS if bay[0] < (a + c) / 2 < bay[1]), None)) for a, c in zip(cuts, cuts[1:])]


def wall_openings(b, s: np.ndarray, corners: np.ndarray, uv: np.ndarray, rail: np.ndarray, mat) -> bool:
    """One piece of the wall's face (its foot's two ends, then its top's far and near end) without what the recesses take out.
    False where none does, and nothing is drawn."""
    parts = spans(*s)
    if len(parts) == 1 and parts[0][2] is None:
        return False

    def at(mark: float, z: float) -> tuple[np.ndarray, np.ndarray]:
        """The point and its place in the picture at s `mark` and height z, over the rail."""
        k = (mark - s[0]) / (s[1] - s[0])
        low, high = corners[0] + k * (corners[1] - corners[0]), corners[3] + k * (corners[2] - corners[3])
        up = np.clip((z + rail[0] + k * (rail[1] - rail[0]) - low[2]) / (high[2] - low[2]), 0, 1)
        uv_low, uv_high = uv[0] + k * (uv[1] - uv[0]), uv[3] + k * (uv[2] - uv[3])
        return low + up * (high - low), uv_low + up * (uv_high - uv_low)

    for a, c, bay in parts:
        for low, high in ((-9.0, bay[2]), (bay[3], 99.0)) if bay else ((-9.0, 99.0),):
            points, places = zip(at(a, low), at(c, low), at(c, high), at(a, high))
            first = b.add_verts(np.array(points))
            b.face([first, first + 1, first + 2, first + 3], mat, [tuple(p) for p in places])
    return True


def face(b, points: list, seen_from: np.ndarray, part: str, mat) -> None:
    """Four points (low, low, high, high) with a part of the picture on them, facing `seen_from`."""
    p, (x0, y0, x1, y1) = np.array(points), PARTS[part]
    uv = [(x0 + INSET, y0 + INSET), (x1 - INSET, y0 + INSET), (x1 - INSET, y1 - INSET), (x0 + INSET, y1 - INSET)]
    order = [0, 1, 2, 3] if np.cross(p[1] - p[0], p[2] - p[1]) @ (seen_from - p.mean(0)) > 0 else [3, 2, 1, 0]
    first = b.add_verts(p)
    b.face([first + k for k in order], mat, [uv[k] for k in order])


def fill(b, s: np.ndarray, xy: np.ndarray, rail: np.ndarray, away: np.ndarray, mat, bar) -> None:
    """The recesses' insides, the blocks in and on the wall, the railings and the pipe up the wall."""
    if not s[0] < BAYS[0][0] < BAYS[-1][1] < s[-1]:
        return

    def at(mark: float, up: float, deep: float) -> np.ndarray:
        """The point at s `mark`, `up` over the rail and `deep` behind the wall's face."""
        out = np.array([np.interp(mark, s, away[:, k]) for k in (0, 1)])
        return np.r_[[np.interp(mark, s, xy[:, k]) for k in (0, 1)] + deep * out, np.interp(mark, s, rail) + up]

    for a, c, low, high, deep, back in BAYS:
        eye = at((a + c) / 2, (low + high) / 2, 0.01)
        face(b, [at(c, low, deep), at(a, low, deep), at(a, high, deep), at(c, high, deep)], eye, back, mat)
        for mark in (a, c):
            face(b, [at(mark, low, 0), at(mark, low, deep), at(mark, high, deep), at(mark, high, 0)], eye, "boards" if back == "boards" else "shade", mat)
        face(b, [at(a, low, 0), at(c, low, 0), at(c, low, deep), at(a, low, deep)], eye, "pale", mat)
        face(b, [at(a, high, 0), at(c, high, 0), at(c, high, deep), at(a, high, deep)], eye, "dark", mat)
    for a, c, low, high, near, far, front, side in BLOCKS:
        middle = (a + c) / 2
        face(b, [at(c, low, near), at(a, low, near), at(a, high, near), at(c, high, near)], at(middle, (low + high) / 2, near - 1), front, mat)
        for mark, beside in ((a, a - 1), (c, c + 1)):
            face(b, [at(mark, low, near), at(mark, low, far), at(mark, high, far), at(mark, high, near)], at(beside, (low + high) / 2, (near + far) / 2), side, mat)
        for z, beyond in ((low, low - 1), (high, high + 1)):
            if z > 0.3:  # none under what stands on the ledge
                face(b, [at(a, z, near), at(c, z, near), at(c, z, far), at(a, z, far)], at(middle, beyond, (near + far) / 2), "dark" if beyond < z else side, mat)
    out = away[int(np.abs(s - BAYS[2][0]).argmin())]
    for a, c, up, deep, thick in BARS:
        wf.tube(b, np.array([at(a, up, deep), at(c, up, deep)]), np.array([out, out]), thick, bar)
    riser(b, at, out, mat)


def riser(b, at, out: np.ndarray, mat) -> None:
    """The thick pipe from the ledge up the wall and bent back over its top."""
    x0, y0, x1, y1 = PARTS["steel"]
    place = [((x0 + x1) / 2, (y0 + y1) / 2)] * 4
    path = [(0.15, -RISER_OFF_M), (RISER_TOP_M - 0.4, -RISER_OFF_M), (RISER_TOP_M - 0.1, -RISER_OFF_M + 0.12), (RISER_TOP_M, -RISER_OFF_M + 0.4), (RISER_TOP_M, 0.7)]
    along = np.array([-out[1], out[0], 0.0])
    rings, sides = [], 8
    for i, (up, deep) in enumerate(path):
        (u0, d0), (u1, d1) = path[max(i - 1, 0)], path[min(i + 1, len(path) - 1)]
        length = np.hypot(u1 - u0, d1 - d0)
        across = np.array([*(out * (u1 - u0) / length), -(d1 - d0) / length])  # square to the pipe, in the plane it bends in
        middle = at(RISER_S, up, deep)
        rings.append([middle + RISER_T / 2 * (np.cos(t) * along + np.sin(t) * across) for t in 2 * np.pi * np.arange(sides) / sides])
    p = np.array(rings).reshape(-1, 3)
    first = b.add_verts(p)
    for i in range(len(path) - 1):
        for k in range(sides):
            q = (i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k)
            middle = p[i * sides:(i + 2) * sides].mean(0)
            if np.cross(p[q[1]] - p[q[0]], p[q[2]] - p[q[1]]) @ (p[list(q)].mean(0) - middle) < 0:
                q = q[::-1]
            b.face([first + j for j in q], mat, place)
    for up in RISER_BRACKETS:
        corners = lambda deep: [at(RISER_S + d, z, deep) for d, z in ((0.2, up), (-0.2, up), (-0.2, up + 0.09), (0.2, up + 0.09))]
        face(b, corners(-RISER_OFF_M - RISER_T / 2 - 0.01), at(RISER_S, up, -2), "dark", mat)


if __name__ == "__main__":
    assert [bay is not None for *_, bay in spans(-4535.0, -4531.0)] == [True, False, True, False], "cut at each side of a recess"
    assert spans(-4560.0, -4558.0) == [(-4560.0, -4558.0, None)]
    assert all(low < high and near < far for _, _, low, high, near, far, _, _ in BLOCKS)
    print("ok")
