"""Houses and apartment buildings beside the open stretch: walls with windows, storey by storey,
a garage and front stairs on the side facing the street, bay windows on the side that faces the
track, and a flat roof with a parapet or a gabled roof, from OpenStreetMap footprints and lidar.

Imported by blender/build_above_ground.py (needs Blender); it calls building() for each footprint
with the chunk's Builder.

Reads each footprint's outline, base, height, roof (flat, or gabled with its ridge's direction,
       eave and ridge heights, fitted to the lidar's highest returns) and front (the outline edge
       facing the nearest street, OpenStreetMap) from data/above_ground/plan.json, all through the
       caller; and the facade atlases from pipeline/open_air_textures.py:
       data/above_ground/tex/facade_<look>_<colour>.jpg. Each atlas holds one bay of an upper
       storey (top half) and the same bay at street level with its garage door (bottom half),
       FACADE_BAY_M wide and STOREY_M tall, in one of the wall colours measured from the film.

The film's buildings along the line (s 1010 to 1150) are three- and four-storey stucco and sided
apartment blocks with bay windows and balconies facing the track, and two-storey houses beyond.
Most roofs here are flat (the lidar finds a pitched roof on 19 of 528 footprints), as on the city's
rows of houses with garages under them. Which atlas and colour a building gets is chosen from its
OpenStreetMap way id (ASSUMED: neither OSM nor the lidar says).
"""
from __future__ import annotations

import numpy as np

STOREY_M, FACADE_BAY_M = 3.0, 6.5  # one storey and one bay of the atlases (open_air.json)
BAY_W, BAY_DEPTH = 2.8, 0.6  # ASSUMED: a San Francisco bay window, about 9 ft wide, 2 ft out
BAY_NEAR_M = 90.0  # bay windows on buildings this close to the track (seen from the cab and the chase camera)
BAY_MIN_WALL_M = 5.0  # only walls this long get bay windows
APARTMENT_STOREYS = 4  # blocks this tall have flat sided fronts, not stacked bays (the s 1100 block, film frame 28686)
PARAPET_H, PARAPET_OUT = 0.45, 0.12  # ASSUMED: a low parapet and cornice band round the flat roofs
EAVE_OUT = 0.35  # ASSUMED: how far a gabled roof overhangs its walls
STAIR_W, STAIR_RISE, STAIR_RUN = 1.2, 0.18, 0.28  # ASSUMED: a front stair 4 ft wide, 7 in risers, 11 in treads
COLOURS = ("cream", "pale", "stone", "white", "blue")  # pipeline/open_air_textures.py WALL_COLOURS


def wall(b, p: np.ndarray, q: np.ndarray, z0: float, z1: float, storeys: int, mat, u0: float = 0.0, bays: float | None = None,
         street: bool = True) -> None:
    """A wall from p to q (outward normal to the right of p->q seen from above), one quad per
    storey: the ground storey (when street) samples the atlas's bottom half, the others its top half."""
    length = float(np.hypot(*(q - p)))
    n_bays = bays if bays is not None else max(1.0, round(length / FACADE_BAY_M))
    h = (z1 - z0) / storeys
    for k in range(storeys):
        a, c = z0 + k * h, z0 + (k + 1) * h
        v0, v1 = (0.0, 0.5) if k == 0 and street else (0.5, 1.0)
        first = b.add_verts(np.array([[*p, a], [*q, a], [*q, c], [*p, c]]))
        b.face([first, first + 1, first + 2, first + 3], mat, [(u0, v0), (u0 + n_bays, v0), (u0 + n_bays, v1), (u0, v1)])


def bay_window(b, p: np.ndarray, q: np.ndarray, out: np.ndarray, z0: float, z1: float, storeys: int, mat, roof_mat) -> None:
    """A three-sided bay standing BAY_DEPTH out from the wall between p and q, over the upper
    storeys; its front shows the window of the atlas's upper bay, its sides the wall beside it."""
    fp, fq = p + out * BAY_DEPTH, q + out * BAY_DEPTH
    width = float(np.hypot(*(q - p)))
    centre_u = 0.5 - width / FACADE_BAY_M / 2  # the window sits mid-bay in the atlas
    wall(b, fp, fq, z0, z1, storeys, mat, u0=centre_u, bays=width / FACADE_BAY_M, street=False)
    side = BAY_DEPTH / FACADE_BAY_M
    wall(b, p, fp, z0, z1, storeys, mat, u0=0.02, bays=side, street=False)
    wall(b, fq, q, z0, z1, storeys, mat, u0=0.02, bays=side, street=False)
    for z, order in ((z1, (3, 2, 1, 0)), (z0, (0, 1, 2, 3))):  # lid (facing up) and underside
        first = b.add_verts(np.array([[*p, z], [*q, z], [*fq, z], [*fp, z]]))
        b.face([first + i for i in order], roof_mat, [(0, 0), (1, 0), (1, 1), (0, 1)])


def oriented(b, pts: np.ndarray, mat, uv: list, facing: np.ndarray) -> None:
    """One face through pts, wound so its normal points along facing."""
    n = np.cross(pts[1] - pts[0], pts[2] - pts[0])
    order = list(range(len(pts))) if n @ facing >= 0 else list(range(len(pts)))[::-1]
    first = b.add_verts(pts[order])
    b.face([first + k for k in range(len(pts))], mat, [uv[k] for k in order])


def gable(b, roof: dict, outline: np.ndarray, base: float, mat, roof_mat, roof_uv) -> None:
    """Two roof slopes from the eaves (EAVE_OUT beyond the walls) up to the ridge, and the two
    gable ends filling the walls' tops up to it."""
    ax = np.array(roof["axis"])
    across = np.array([-ax[1], ax[0]])
    c = np.array(roof["centre"])
    a = (outline - c) @ ax
    w = float(np.abs((outline - c) @ across).max())
    eave, ridge = base + roof["eave"], base + roof["ridge"]
    drop = (ridge - eave) / max(w, 1e-3)
    a0, a1, wo = float(a.min()), float(a.max()), w + EAVE_OUT
    at = lambda u, v, z: np.array([*(c + u * ax + v * across), z])  # noqa: E731
    for side in (1.0, -1.0):
        pts = np.array([at(a0 - EAVE_OUT, side * wo, eave - drop * EAVE_OUT), at(a1 + EAVE_OUT, side * wo, eave - drop * EAVE_OUT),
                        at(a1 + EAVE_OUT, 0.0, ridge), at(a0 - EAVE_OUT, 0.0, ridge)])
        oriented(b, pts, roof_mat, [roof_uv(q) for q in pts], np.array([*(side * across), 1.0]))
    for end, out in ((a0, -1.0), (a1, 1.0)):
        pts = np.array([at(end, -w, eave), at(end, w, eave), at(end, 0.0, ridge)])
        uv = [(0.0, 0.5), (2 * w / FACADE_BAY_M, 0.5), (w / FACADE_BAY_M, 0.5 + 0.5 * min(1.0, (ridge - eave) / STOREY_M))]
        oriented(b, pts, mat, uv, np.array([*(out * ax), 0.0]))


def stair(b, p: np.ndarray, q: np.ndarray, out: np.ndarray, z0: float, z1: float, mat) -> None:
    """A straight front stair against the wall from p toward q, from the ground up to the first
    floor (z1), its treads stepping up STAIR_RISE each, closed on both sides."""
    along = (q - p) / np.hypot(*(q - p))
    steps = max(2, int((z1 - z0) / STAIR_RISE))
    run = steps * STAIR_RUN
    if run > float(np.hypot(*(q - p))) - 0.5:
        return
    for k in range(steps):
        a, c = p + along * (run - (k + 1) * STAIR_RUN), p + along * (run - k * STAIR_RUN)
        z = z0 + (k + 1) * (z1 - z0) / steps
        lo, hi = a + out * 0.05, a + out * (STAIR_W + 0.05)
        lo2, hi2 = c + out * 0.05, c + out * (STAIR_W + 0.05)
        oriented(b, np.array([[*lo, z], [*hi, z], [*hi2, z], [*lo2, z]]), mat, [(0, 0), (0.4, 0), (0.4, 0.1), (0, 0.1)], np.array([0, 0, 1.0]))
        oriented(b, np.array([[*lo, z0], [*hi, z0], [*hi, z], [*lo, z]]), mat, [(0, 0), (0.4, 0), (0.4, 0.1), (0, 0.1)], np.array([*(-along), 0.0]))
        for e0, e1 in ((lo, lo2), (hi, hi2)):  # the stair's closed sides
            facing = -out if e0 is lo else out
            oriented(b, np.array([[*e0, z0], [*e1, z0], [*e1, z], [*e0, z]]), mat, [(0, 0), (0.1, 0), (0.1, 0.1), (0, 0.1)], np.array([*facing, 0.0]))


def building(b, bl: dict, outline: np.ndarray, bottom: float, track_xy: np.ndarray, mats, roof_mat, roof_uv) -> None:
    """One footprint (counter-clockwise outline) from bottom up to its lidar height."""
    way = int(bl["osm_way"])
    pitched = bl.get("roof", {}).get("shape") == "gable"
    top = bl["base"] + (bl["roof"]["eave"] if pitched else bl["height"])
    storeys = max(1, int(round((top - bl["base"]) / STOREY_M)))
    # Apartment blocks of APARTMENT_STOREYS or more are sided in the film (s 1040 to 1100, frames
    # 28615 to 28686), with flat fronts; houses are about one in three sided, the rest stucco.
    block = storeys >= APARTMENT_STOREYS
    look = "siding" if block or way % 3 == 0 else "stucco"
    mat = mats.facades[(look, COLOURS[(way // 3) % len(COLOURS)])]
    centre = outline.mean(0)
    near = float(np.hypot(*(track_xy - centre).T).min()) < BAY_NEAR_M
    front = bl.get("front")
    m = len(outline)
    for k in range(m):
        p, q = outline[k], outline[(k + 1) % m]
        d = q - p
        length = float(np.hypot(*d))
        if length < 0.2:
            continue
        out = np.array([d[1], -d[0]]) / length
        # Walls start at the footprint's ground (base), or above the trains' clear space (bottom);
        # below the ground storey a plain plinth fills down to bottom.
        z0 = max(bl["base"], bottom)
        if bottom < z0:
            first = b.add_verts(np.array([[*p, bottom], [*q, bottom], [*q, z0], [*p, z0]]))
            b.face([first, first + 1, first + 2, first + 3], mats.plaster, [(0, 0), (length / 3, 0), (length / 3, (z0 - bottom) / 3), (0, (z0 - bottom) / 3)])
        # The garage door and the street door only on the front; the other sides have windows.
        street = k == front
        if street and storeys >= 2 and z0 == bl["base"]:
            stair(b, p, q, out, z0, z0 + STOREY_M, mats.plaster)
        to_track = track_xy[np.hypot(*(track_xy - (p + q) / 2).T).argmin()] - (p + q) / 2
        faces_track = out @ to_track / max(float(np.hypot(*to_track)), 1e-6) > 0.5
        if near and faces_track and length >= BAY_MIN_WALL_M and storeys >= 2 and not street and not block:
            # Bays one per FACADE_BAY_M of wall, the wall between them plain.
            n = max(1, int(length // FACADE_BAY_M))
            edges = np.linspace(0, 1, n + 1)
            for i in range(n):
                a_, c_ = p + d * edges[i], p + d * edges[i + 1]
                mid = (a_ + c_) / 2
                half = d / length * min(BAY_W, float(np.hypot(*(c_ - a_))) - 0.4) / 2
                wall(b, a_, mid - half, z0, top, storeys, mat, u0=0.0, bays=float(np.hypot(*(mid - half - a_))) / FACADE_BAY_M, street=False)
                wall(b, mid + half, c_, z0, top, storeys, mat, u0=0.8, bays=float(np.hypot(*(c_ - mid - half))) / FACADE_BAY_M, street=False)
                wall(b, mid - half, mid + half, z0, z0 + (top - z0) / storeys, 1, mat, u0=0.3, street=False)  # under the bay
                bay_window(b, mid - half, mid + half, out, z0 + (top - z0) / storeys, top - 0.2, storeys - 1, mat, roof_mat)
        else:
            wall(b, p, q, z0, top, storeys, mat, street=street)
        if pitched:
            continue
        # parapet band: a thin cornice standing a little proud of the wall
        pp, qq = p + out * PARAPET_OUT, q + out * PARAPET_OUT
        first = b.add_verts(np.array([[*pp, top - 0.15], [*qq, top - 0.15], [*qq, top + PARAPET_H], [*pp, top + PARAPET_H]]))
        b.face([first, first + 1, first + 2, first + 3], mats.plaster, [(0, 0), (length / 3, 0), (length / 3, 0.2), (0, 0.2)])
    if pitched:
        gable(b, bl["roof"], outline, bl["base"], mat, roof_mat, roof_uv)
        return
    first = b.add_verts(np.column_stack([outline, np.full(m, top)]))
    b.face([first + k for k in range(m)], roof_mat, [roof_uv(np.r_[outline[k], top]) for k in range(m)])


def _check() -> None:
    """A 10 by 6 m house with a gable along its length: the slopes face up and out, the ridge is at
    base + ridge, and the eaves overhang the walls."""
    class Stub:
        def __init__(self) -> None:
            self.pts, self.faces = [], []

        def add_verts(self, co: np.ndarray) -> int:
            self.pts.extend(np.asarray(co, float).reshape(-1, 3))
            return len(self.pts) - len(np.asarray(co).reshape(-1, 3))

        def face(self, idx: list, mat, uv: list) -> None:
            self.faces.append((np.array([self.pts[i] for i in idx]), mat))

    b = Stub()
    outline = np.array([[0.0, 0.0], [10.0, 0.0], [10.0, 6.0], [0.0, 6.0]])
    gable(b, {"axis": [1.0, 0.0], "centre": [5.0, 3.0], "eave": 5.0, "ridge": 7.0}, outline, 20.0, "wall", "roof", lambda p: (0, 0))
    slopes = [f for f, m in b.faces if m == "roof"]
    assert len(slopes) == 2 and max(f[:, 2].max() for f in slopes) == 27.0
    for f in slopes:
        n = np.cross(f[1] - f[0], f[2] - f[0])
        assert n[2] > 0 and n[1] * (f[:, 1].mean() - 3.0) > 0, "a roof slope faces down or in"
    assert min(f[:, 1].min() for f in slopes) < 0 and min(f[:, 2].min() for f in slopes) < 25.0


if __name__ == "__main__":
    _check()
    print("above_ground_facades checks pass")
