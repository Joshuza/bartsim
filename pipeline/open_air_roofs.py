"""Roofs from the lidar: which shape a footprint's roof has, at what heights, and its triangles.

Pure geometry and fitting, no downloads; pipeline/open_air_plan.py calls fit() and mesh() for every
building near the track. The approach follows berkeley-campus (pipeline/bake/buildings.py and
roofs.py): fit each roof model to the lidar's highest returns by consensus (the share of cells
within a tolerance of the model), and build a hipped roof from the straight skeleton, whose level
sets are the footprint's inward mitred offsets. The code here is our own.

Roof classes (heights y in metres, d = distance from the footprint's edge):
  flat      y = eave
  hipped    y = min(eave + slope * d, cap); a hipped roof that rises to a point is a pyramid
  gabled    y = eave + slope * (half width - distance from the ridge line), ridge along the long
            or the short axis of the footprint's smallest enclosing rectangle
  skillion  one tilted plane
A flat roof with parts at several levels takes the lowest level that covers a quarter of it or
more as its main roof. Every part standing UNIT_MIN_M or more over the fitted roof (an upper
storey, a lift room, an air handler, a stair tower, a dormer) is raised as a block of its own
outline, squared to the building's own walls (squared(): the cells' outline is a staircase wherever a
building stands at an angle to north, and drew as torn edges). A raised
part a storey or more tall keeps only its roof here: its walls get the building's own facade.

Mesh parts (the Blender script gives each its material): ROOF, INFILL (wall above the eave: gable
ends and the high side of a skillion), UNIT (raised parts).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import shapely
import shapely.affinity
from scipy import ndimage
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

ROOF, INFILL, UNIT = 1, 2, 3
TOL_M = 0.6  # a lidar cell this close to a roof model agrees with it
FAR_M = 0.8  # a cell's miss counts no more than this: trees, chimneys and wings do not pull the model
FLAT_KEEPS = 0.85  # a pitched model must miss the lidar by this share of what a flat one does, or less,
FLAT_KEEPS_M = 0.05  # ...and by this much less. On average, in metres (counting cells within TOL_M drew low gables flat)
LEAN_M = 0.05  # one tilted plane must miss by this much less than the best gable or hip: few houses have one
MIN_RISE_M = 0.6  # a pitched roof rises at least this much (a 2/12 pitch over 3.6 m)
SLOPES = np.arange(0.1, 1.21, 0.05)  # rise per metre tried: 1.2/12 to 14.4/12 pitches
UNIT_MIN_M, UNIT_MIN_M2, UNITS_MAX = 1.0, 3.0, 12
STEP_M = 2.0  # the smallest step in an outline read from the lidar's cells
RECT_SHARE, RECT_OFF_M2 = 0.8, 12.0  # a part filling this much of its rectangle, or leaving this little of it, is that rectangle
STOREY_PART_M = 2.0  # a big raised part lower than this is a roof deck or plant: grey like the roof, not a pale wall
UPPER_MIN_M = 2.6  # a raised part a storey tall or more gets facade walls (at 5.0 single storeys stood blank)
# The pitched roofs tried: past these the model has bridged a low wing and a tall one, or a tree, and drew
# a wedge (36 "skillions" steeper than 0.6, one of 1.05 on a garden shed). ASSUMED limits.
SKILLION_MAX, PITCHED_MAX_RISE_M = 0.6, 5.5
LEVEL_MIN_SHARE = 0.25  # a flat roof's main level covers at least this share of it
LOWER_SHARE = 0.6  # ...and may leave this much of its own area lying lower (low wings), if that is more
RIDGE_SHIFTS = (-0.4, -0.2, 0.2, 0.4)  # ridges off the middle of a gable, as shares of its half width
WELL_FITTED_M = 0.15  # a roof missed by no more than this needs no off-centre ridge tried
SHIFT_GAIN_M = 0.03  # an off-centre ridge must miss by this much less than a centred one
EDGE_M = 1.0  # roofs are read this far in from the footprint's edge (open_air_plan.SHRINK_M)
BIG_PART_M2 = 40.0  # raised parts this big are storeys (their median height); smaller ones are plant (85th percentile)
PYRAMID_ASPECT = 1.35  # a hipped roof on a footprint this square that rises to a point is a pyramid


@dataclass
class Roof:
    kind: str  # flat | hipped | pyramid | gabled | skillion
    eave: float  # walls go up to here everywhere
    top: float
    slope: float = 0.0
    axis: tuple = ()  # gabled: (cx, cy, ux, uy, half width) with u along the ridge
    plane: tuple = ()  # skillion: (a, b, c) for y = a x + b z + c
    units: list = field(default_factory=list)  # raised parts: (polygon, bottom, top)
    agree: float = 0.0  # share of cells within TOL_M of the chosen model

    def height(self, xy: np.ndarray, poly: Polygon) -> np.ndarray:
        """The model's roof height at points (n, 2)."""
        xy = np.asarray(xy, float).reshape(-1, 2)
        if self.kind == "flat":
            return np.full(len(xy), self.eave)
        if self.kind in ("hipped", "pyramid"):
            d = shapely.distance(shapely.points(xy), poly.exterior)
            return np.minimum(self.eave + self.slope * d, self.top)
        if self.kind == "gabled":
            cx, cy, ux, uy, w = self.axis
            across = np.abs((xy[:, 0] - cx) * -uy + (xy[:, 1] - cy) * ux)
            return self.eave + self.slope * np.clip(w - across, 0, None)
        a, b, c = self.plane
        return a * xy[:, 0] + b * xy[:, 1] + c


def _mode(v: np.ndarray, bin_m: float = 0.2) -> float:
    """The densest height (the main roof plane), robust to wings, parapets and branches over it."""
    if v.max() - v.min() < bin_m:
        return float(np.median(v))
    n = int(np.ceil((v.max() - v.min()) / bin_m)) + 1
    h, edges = np.histogram(v, bins=n, range=(v.min(), v.min() + n * bin_m))
    k = int(np.argmax(np.convolve(h, [1, 2, 3, 2, 1], mode="same")))
    near = (v >= edges[max(0, k - 1)]) & (v <= edges[min(n, k + 2)])
    return float(np.median(v[near]))


def _agree(res: np.ndarray) -> float:
    return float((np.abs(res) < TOL_M).mean())


def _miss(res: np.ndarray) -> float:
    """How far a model lies from the lidar on average, in metres."""
    return float(np.minimum(np.abs(res), FAR_M).mean())


def envelope(geom) -> np.ndarray:
    """The four corners of the smallest rectangle round geom."""
    with np.errstate(all="ignore"):  # shapely's wrapper warns on edges along an axis; the result is right
        return np.asarray(shapely.oriented_envelope(geom).exterior.coords)[:4]


def axes(poly: Polygon) -> list[tuple]:
    """(cx, cy, ux, uy, half width) for a ridge along the long and along the short side of the
    footprint's smallest enclosing rectangle."""
    r = envelope(poly)
    c = r.mean(0)
    out = []
    for e, f in ((r[1] - r[0], r[2] - r[1]), (r[2] - r[1], r[1] - r[0])):
        u = e / max(np.hypot(*e), 1e-9)
        out.append((float(c[0]), float(c[1]), float(u[0]), float(u[1]), float(np.hypot(*f) / 2)))
    return sorted(out, key=lambda a: a[4])  # the ridge along the long side first


def squared(cells, like=None) -> Polygon | None:
    """The outline of a patch of lidar cells redrawn with square corners along the walls of like (the
    building; the patch itself when None): its rectangle when it nearly fills one, else the STEP_M
    squares of a grid along those walls that it covers by half, the biggest piece. None when
    nothing is left."""
    r = envelope(cells if like is None else like)
    u = (r[1] - r[0]) / max(float(np.hypot(*(r[1] - r[0]))), 1e-9)
    c = r.mean(0)
    turn = [u[0], u[1], -u[1], u[0], -(u @ c), u[1] * c[0] - u[0] * c[1]]  # into the walls' frame
    back = [u[0], -u[1], u[1], u[0], c[0], c[1]]
    p = shapely.affinity.affine_transform(cells, turn)
    x0, y0, x1, y1 = p.bounds
    full = (x1 - x0) * (y1 - y0)
    if p.area >= min(RECT_SHARE * full, max(full - RECT_OFF_M2, 0.5 * full)):
        return orient(shapely.affinity.affine_transform(shapely.box(x0, y0, x1, y1), back), 1.0)
    nx, ny = max(1, round((x1 - x0) / STEP_M)), max(1, round((y1 - y0) / STEP_M))
    ex, ey = np.linspace(x0, x1, nx + 1), np.linspace(y0, y1, ny + 1)
    boxes = shapely.box(*(g.ravel() for g in np.meshgrid(ex[:-1], ey[:-1])), *(g.ravel() for g in np.meshgrid(ex[1:], ey[1:])))
    shapely.prepare(p)
    kept = boxes[shapely.area(shapely.intersection(boxes, p)) >= 0.5 * shapely.area(boxes)]
    if not len(kept):
        return None
    whole = shapely.union_all(kept, grid_size=1e-4)
    notch = 0.55 * max(ex[1] - ex[0], ey[1] - ey[0])  # one-square teeth and bites go
    smooth = whole.buffer(notch, join_style="mitre").buffer(-2 * notch, join_style="mitre").buffer(notch, join_style="mitre").simplify(1e-3)
    whole = smooth if not smooth.is_empty else whole.simplify(1e-3)
    best = max(getattr(whole, "geoms", [whole]), key=lambda g: g.area)
    return orient(shapely.affinity.affine_transform(Polygon(best.exterior), back), 1.0)


def inradius(poly: Polygon) -> float:
    return float(shapely.maximum_inscribed_circle(poly, 0.05).length)


def fit(poly: Polygon, xy: np.ndarray, y: np.ndarray) -> Roof:
    """The roof model that best fits lidar heights y at points xy (1 m inside the footprint)."""
    d = shapely.distance(shapely.points(xy), poly.exterior)
    eave = _mode(y)
    flat = Roof("flat", eave, eave, agree=_agree(y - eave))
    level = _miss(y - eave)
    best, least = flat, min(FLAT_KEEPS * level, level - FLAT_KEEPS_M)
    cap = float(np.percentile(y, 97))
    rmax = inradius(poly)
    for s in SLOPES:
        e = _mode(y - s * d)
        top = min(cap, e + s * rmax)
        miss = _miss(y - np.minimum(e + s * d, top))
        if miss < least and MIN_RISE_M <= top - e <= PITCHED_MAX_RISE_M:
            best, least = Roof("hipped", e, top, float(s)), miss
    centred = axes(poly)
    # A ridge off the middle (a warehouse with a lean-to) reaches the same lowest eave from further
    # away. Drawn as one tilted plane it ended in a blank wall 5 m tall (w484701421).
    shifted = [(cx - uy * k * w, cy + ux * k * w, ux, uy, (1 + abs(k)) * w) for cx, cy, ux, uy, w in centred for k in RIDGE_SHIFTS]
    for i, ax in enumerate(centred + shifted):
        cx, cy, ux, uy, w = ax
        if i == len(centred) and least <= WELL_FITTED_M:
            break
        dg = np.clip(w - np.abs((xy[:, 0] - cx) * -uy + (xy[:, 1] - cy) * ux), 0, None)
        for s in SLOPES:
            e = _mode(y - s * dg)
            miss = _miss(y - (e + s * dg)) + (SHIFT_GAIN_M if i >= len(centred) else 0.0)
            if miss < least and MIN_RISE_M <= s * w <= PITCHED_MAX_RISE_M:
                best, least = Roof("gabled", e, e + s * w, float(s), axis=ax), miss
    plane = _plane(xy, y)
    if plane is not None:
        a, b, c = plane
        h = a * xy[:, 0] + b * xy[:, 1] + c
        miss = _miss(y - h) + LEAN_M
        hb = a * np.asarray(poly.exterior.coords)[:, 0] + b * np.asarray(poly.exterior.coords)[:, 1] + c
        if miss < least and MIN_RISE_M <= hb.max() - hb.min() <= PITCHED_MAX_RISE_M and np.hypot(a, b) <= SKILLION_MAX:
            best, least = Roof("skillion", float(hb.min()), float(hb.max()), float(np.hypot(a, b)), plane=plane), miss
    low = main_level(y)  # a house with an upper storey on one end: two levels, the higher one drawn by raised_parts
    high = y > low + UNIT_MIN_M
    if 0.1 < high.mean() < 0.8 and _miss(y - np.where(high, np.median(y[high]), low)) < least - LEAN_M:
        best = Roof("flat", low, low)
    if best.kind == "hipped" and best.top >= best.eave + best.slope * rmax - 0.3:
        r = envelope(poly)
        sides = sorted([np.hypot(*(r[1] - r[0])), np.hypot(*(r[2] - r[1]))])
        if sides[1] / max(sides[0], 1e-6) < PYRAMID_ASPECT:
            best.kind = "pyramid"
    best.agree = _agree(y - best.height(xy, poly))
    if best.kind == "flat" and best.agree < 0.6:
        # Several levels: the lowest one with a fair share of the roof is the main roof; the parts
        # above it are raised on it (raised_parts).
        best.eave = best.top = main_level(y)
        best.agree = _agree(y - best.eave)
    return best


def main_level(y: np.ndarray, bin_m: float = 0.25) -> float:
    """The lowest histogram peak holding LEVEL_MIN_SHARE of the heights (within TOL_M of it).

    If more than LEVEL_MIN_SHARE of the roof lies under that peak, the lower roof is spread over a few
    metres (sloped sections, plant decks) so no band of it holds a quarter. The peak found was then the
    upper level, with much of the building floating under it (red_south w43676146), so the main level
    becomes the lowest peak holding half that share."""
    n = int(np.ceil((y.max() - y.min()) / bin_m)) + 1
    h, edges = np.histogram(y, bins=n, range=(y.min(), y.min() + n * bin_m))
    sm = np.convolve(h, [1, 2, 3, 2, 1], mode="same")
    peaks = [(edges[k] + edges[k + 1]) / 2 for k in range(n) if sm[k] > 0 and sm[k] >= sm[max(0, k - 2):k + 3].max()]
    for share in (LEVEL_MIN_SHARE, LEVEL_MIN_SHARE / 2):
        for level in peaks:
            near = np.abs(y - level) < TOL_M
            if near.mean() >= share:
                if share < LEVEL_MIN_SHARE or (y < level - TOL_M).mean() <= max(LEVEL_MIN_SHARE, LOWER_SHARE * near.mean()):
                    return float(np.median(y[near]))
                break
    return _mode(y)


def _plane(xy: np.ndarray, y: np.ndarray) -> tuple | None:
    """A tilted plane through the heights, refitted twice on the cells near it (outliers dropped)."""
    if len(y) < 20:
        return None
    A = np.column_stack([xy, np.ones(len(y))])
    keep = np.ones(len(y), bool)
    for _ in range(3):
        coef, *_ = np.linalg.lstsq(A[keep], y[keep], rcond=None)
        keep = np.abs(A @ coef - y) < TOL_M
        if keep.sum() < 20:
            return None
    a, b, c = coef
    return (float(a), float(b), float(c)) if 0.1 <= math.hypot(a, b) <= 1.2 else None


def raised_parts(poly: Polygon, roof: Roof, xy: np.ndarray, y: np.ndarray, cell: float) -> list[tuple]:
    """Parts standing UNIT_MIN_M or more over the fitted roof: connected groups of cells of
    UNIT_MIN_M2 or more, each its cells' outline (simplified) from the roof up to its height."""
    over = y - roof.height(xy, poly)
    hi = over > UNIT_MIN_M
    if hi.sum() * cell * cell < UNIT_MIN_M2:
        return []
    ij = np.round((xy - xy.min(0)) / cell).astype(int)
    grid = np.zeros(ij.max(0) + 1, bool)
    grid[ij[hi, 0], ij[hi, 1]] = True
    grid = ndimage.binary_opening(grid, np.ones((2, 2), bool))  # single cells are branches and wires
    lab, n = ndimage.label(grid)
    labels = lab[ij[:, 0], ij[:, 1]]
    out = []
    for k in range(1, n + 1):
        m = hi & (labels == k)
        area = m.sum() * cell * cell
        if area < UNIT_MIN_M2 or area > 0.8 * poly.area:
            continue
        cells = shapely.union_all(shapely.box(xy[m, 0] - cell / 2, xy[m, 1] - cell / 2, xy[m, 0] + cell / 2, xy[m, 1] + cell / 2))
        part = squared(cells, poly)
        if part is None:
            continue
        # The cells were read EDGE_M in from the walls: a part that reaches that far runs on to the wall.
        rim = poly.difference(poly.buffer(-EDGE_M - 0.3, join_style="mitre"))
        part = part.union(part.buffer(EDGE_M + 0.3, join_style="mitre").intersection(rim)).intersection(poly)
        part = part.buffer(-0.3, join_style="mitre").buffer(0.3, join_style="mitre")  # no slivers where the two meet
        part = max(getattr(part, "geoms", [part]), key=lambda g: g.area) if not part.is_empty else part
        if part.is_empty or part.geom_type != "Polygon" or part.area < UNIT_MIN_M2:
            continue
        bottom = float(np.min(roof.height(xy[m], poly)))
        rise = np.median(over[m]) if area > BIG_PART_M2 else np.percentile(over[m], 85)
        out.append((part, bottom, float(np.max(roof.height(xy[m], poly)) + rise)))
    out.sort(key=lambda u: -u[0].area)
    return out[:UNITS_MAX]


# ------------------------------------------------------------------ meshes

class Mesh:
    """Triangles with a part per triangle; vertices are not shared (flat shading)."""

    def __init__(self) -> None:
        self.tris: list[np.ndarray] = []  # (3, 3) x, y (north), z (up)
        self.parts: list[int] = []

    def tri(self, a, b, c, part: int, up: bool = True) -> None:
        t = np.array([a, b, c], float)
        n = np.cross(t[1] - t[0], t[2] - t[0])
        if np.linalg.norm(n) < 1e-9:
            return
        if (n[2] < 0) == up and abs(n[2]) > 1e-9:
            t = t[[0, 2, 1]]
        self.tris.append(t)
        self.parts.append(part)

    def facing(self, pts, part: int, out: np.ndarray) -> None:
        """A planar polygon (fan from its first point) wound to face direction out."""
        pts = np.asarray(pts, float)
        for k in range(1, len(pts) - 1):
            t = pts[[0, k, k + 1]]
            n = np.cross(t[1] - t[0], t[2] - t[0])
            if np.linalg.norm(n) < 1e-9:
                continue
            self.tris.append(t if n @ out >= 0 else t[[0, 2, 1]])
            self.parts.append(part)

    def surface(self, poly, height, part: int) -> None:
        """A polygon (with holes) triangulated, each corner lifted to height(xy)."""
        for p in getattr(poly, "geoms", [poly]):
            if p.is_empty or p.area < 1e-4:
                continue
            for t in shapely.constrained_delaunay_triangles(p).geoms:
                c = np.asarray(t.exterior.coords)[:3]
                z = height(c)
                self.tri(*np.column_stack([c, z]), part)

    def arrays(self) -> tuple[np.ndarray, np.ndarray]:
        return (np.array(self.tris).reshape(-1, 3, 3).astype(np.float32), np.array(self.parts, np.uint8))


def _rings(p: Polygon) -> list[np.ndarray]:
    p = orient(p, 1.0)  # exterior counter-clockwise: the interior on the left
    return [np.asarray(r.coords)[:-1] for r in (p.exterior, *p.interiors)]


def _speed(ring: np.ndarray) -> np.ndarray:
    """How each corner moves per metre of inward offset (along its bisector, mitred)."""
    e1 = ring - np.roll(ring, 1, 0)
    e2 = np.roll(ring, -1, 0) - ring
    e1 /= np.maximum(np.linalg.norm(e1, axis=1, keepdims=True), 1e-12)
    e2 /= np.maximum(np.linalg.norm(e2, axis=1, keepdims=True), 1e-12)
    n1, n2 = np.column_stack([-e1[:, 1], e1[:, 0]]), np.column_stack([-e2[:, 1], e2[:, 0]])
    return (n1 + n2) / np.maximum(1 + np.sum(n1 * n2, 1, keepdims=True), 1e-9)


def _inset(poly: Polygon, d: float):
    return poly if d <= 0 else poly.buffer(-d, join_style="mitre", mitre_limit=1e4)


def _pairs(pa, da: float, pb, db: float, tol: float = 0.03) -> list | None:
    """The rings of offset pb as the rings of pa moved on without any corner vanishing, as
    (ring at da, same corners at db); None when the shape changed between the two."""
    A = [r for p in getattr(pa, "geoms", [pa]) for r in _rings(p)]
    B = [r for p in getattr(pb, "geoms", [pb]) if not p.is_empty for r in _rings(p)]
    if len(A) != len(B):
        return None
    out, used = [], set()
    for r in A:
        want = r + (db - da) * _speed(r)
        for j, q in enumerate(B):
            if j in used or len(q) != len(r):
                continue
            k = int(np.argmin(np.linalg.norm(q - want[0], axis=1)))
            q = np.roll(q, -k, 0)
            if np.linalg.norm(q - want, axis=1).max() <= tol:
                out.append((r, q))
                used.add(j)
                break
        else:
            return None
    return out


def hipped(m: Mesh, poly: Polygon, eave: float, slope: float, top: float) -> None:
    """A hipped roof: the footprint's inset rings stitched level by level, one planar band per
    edge between changes of shape; a thin triangulated band across each change; flat over the cap."""
    h = lambda d: eave + slope * d  # noqa: E731
    dcap = min(inradius(poly) - 0.01, (top - eave) / slope if slope > 0 else 0.0)
    da, pa = 0.0, poly
    for _ in range(300):
        if da >= dcap - 1e-4 or pa.is_empty:
            break
        db = dcap
        pairs = _pairs(pa, da, _inset(poly, db), db)
        if pairs is None:
            lo, hi = da, dcap
            for _ in range(18):
                mid = (lo + hi) / 2
                if _pairs(pa, da, _inset(poly, mid), mid) is not None:
                    lo = mid
                else:
                    hi = mid
            db = lo
            pairs = _pairs(pa, da, _inset(poly, db), db) if db > da + 1e-4 else None
        if pairs is not None:
            for ra, rb in pairs:
                n = len(ra)
                for i in range(n):
                    j = (i + 1) % n
                    a0, a1 = (*ra[i], h(da)), (*ra[j], h(da))
                    b0, b1 = (*rb[i], h(db)), (*rb[j], h(db))
                    m.tri(a0, a1, b1, ROOF)
                    m.tri(a0, b1, b0, ROOF)
            da, pa = db, _inset(poly, db)
            continue
        # The shape changes right after da: a band a few millimetres wide carries over.
        db = min(da + max(0.003, 0.002 * dcap), dcap)
        pb = _inset(poly, db)
        inner = {tuple(np.round(p, 6)) for g in getattr(pb, "geoms", [pb]) if not g.is_empty for r in _rings(g) for p in r}
        band = pa.difference(pb) if not pb.is_empty else pa
        m.surface(band, lambda c: np.array([h(db) if tuple(np.round(p, 6)) in inner else h(da) for p in c]), ROOF)
        da, pa = db, pb
    if not pa.is_empty:
        m.surface(pa, lambda c: np.full(len(c), h(da)), ROOF)


def gabled(m: Mesh, poly: Polygon, roof: Roof) -> None:
    """Two planes meeting at the ridge: each half of the footprint triangulated on its own plane."""
    cx, cy, ux, uy, _ = roof.axis
    big = 1e4
    c, u, v = np.array([cx, cy]), np.array([ux, uy]), np.array([-uy, ux])
    for side in (1.0, -1.0):
        half = Polygon([c - u * big, c + u * big, c + u * big + side * v * big, c - u * big + side * v * big])
        m.surface(poly.intersection(half), lambda q: roof.height(q, poly), ROOF)


def infill(m: Mesh, poly: Polygon, roof: Roof) -> None:
    """Wall from the eave up to the roof along every edge where the roof is higher than its eave
    (gable ends, a skillion's high side), split where a gable's ridge crosses the edge."""
    for ring in _rings(poly):
        n = len(ring)
        for i in range(n):
            a, b = ring[i], ring[(i + 1) % n]
            d = b - a
            ln = float(np.hypot(*d))
            if ln < 1e-3:
                continue
            pts = [a, b]
            if roof.kind == "gabled":
                cx, cy, ux, uy, _ = roof.axis
                sa, sb = ((a - [cx, cy]) @ [-uy, ux]), ((b - [cx, cy]) @ [-uy, ux])
                if sa * sb < 0:
                    pts = [a, a + d * sa / (sa - sb), b]
            pts = np.array(pts)
            hy = roof.height(pts, poly)
            if hy.max() - roof.eave < 0.05:
                continue
            out = np.array([d[1], -d[0], 0.0]) / ln  # the interior is on the left
            poly3 = [(*a, roof.eave), (*b, roof.eave)] + [(*p, z) for p, z in zip(pts[::-1], hy[::-1])]
            m.facing(poly3, INFILL, out)


def has_facade(unit: tuple) -> bool:
    """A raised part big and tall enough to be storeys of its own: the build gives it the building's facade."""
    part, z0, z1 = unit
    return part.area > BIG_PART_M2 and z1 - z0 >= UPPER_MIN_M


def prism(m: Mesh, unit: tuple) -> None:
    """A raised part: its outline's walls from bottom to top (unless has_facade) and a flat top."""
    part, z0, z1 = unit
    storey = part.area > BIG_PART_M2 and z1 - z0 >= STOREY_PART_M  # an upper storey: walls and roof like the building's own
    for ring in _rings(part) if not has_facade(unit) else ():
        for p, q in zip(ring, np.roll(ring, -1, 0)):
            out = np.array([q[1] - p[1], p[0] - q[0], 0.0])  # the interior is on the left
            m.facing([(*p, z0), (*q, z0), (*q, z1), (*p, z1)], INFILL if storey else UNIT, out)
    m.surface(part, lambda c: np.full(len(c), z1), ROOF if storey else UNIT)


def mesh(poly: Polygon, roof: Roof) -> Mesh:
    """The roof, its infill and its units for one footprint."""
    m = Mesh()
    if roof.kind == "flat":
        m.surface(poly, lambda c: np.full(len(c), roof.eave), ROOF)
    elif roof.kind in ("hipped", "pyramid"):
        hipped(m, poly, roof.eave, roof.slope, roof.top)
    elif roof.kind == "gabled":
        gabled(m, poly, roof)
    else:
        m.surface(poly, lambda q: roof.height(q, poly), ROOF)
    if roof.kind in ("gabled", "skillion"):
        infill(m, poly, roof)
    for u in roof.units:
        prism(m, u)
    return m


def _plan_area(tris: np.ndarray) -> float:
    a, b = tris[:, 1, :2] - tris[:, 0, :2], tris[:, 2, :2] - tris[:, 0, :2]
    return float(np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum() / 2)


def _check() -> None:
    """Synthetic roofs are found again, and a hipped mesh has the right ridge and plan area."""
    rng = np.random.default_rng(1)
    poly = Polygon([(0, 0), (12, 0), (12, 8), (0, 8)])
    g = np.mgrid[1:11.01:0.5, 1:7.01:0.5].reshape(2, -1).T
    d = shapely.distance(shapely.points(g), poly.exterior)
    for kind, y in (("flat", np.full(len(g), 30.0)), ("hipped", np.minimum(20 + 0.5 * d, 40)),
                    ("gabled", 20 + 0.6 * (4 - np.abs(g[:, 1] - 4))), ("skillion", 20 + 0.3 * g[:, 0])):
        r = fit(poly, g, y + rng.normal(0, 0.1, len(y)))
        assert r.kind == kind, f"{kind} roof fitted as {r.kind}"
    wide = Polygon([(0, 0), (20, 0), (20, 10), (0, 10)])
    w = np.mgrid[1:19.01:0.5, 1:9.01:0.5].reshape(2, -1).T
    wy = np.where(w[:, 0] < 12, 20.0, 24.0) + rng.normal(0, 0.1, len(w))
    r = fit(wide, w, wy)
    r.units = raised_parts(wide, r, w, wy, 0.5)
    assert r.kind == "flat" and abs(r.eave - 20) < 0.2, f"two-level roof's main level at {r.eave:.1f}"
    assert len(r.units) == 1 and abs(r.units[0][2] - 24) < 0.2 and abs(r.units[0][0].area - 8 * 10) < 12, "the upper level is one raised part"
    # w43676146 on the Red Line south: the lower roof spreads over 9.5 to 14 m, so no band of it holds a quarter,
    # and the upper level at 19.5 m (45 %) once became the main roof with half the building far under it.
    spread = np.where(w[:, 0] < 11, 9.5 + 4.5 * rng.random(len(w)), 19.5) + rng.normal(0, 0.1, len(w))
    r = fit(wide, w, spread)
    assert r.kind == "flat" and r.eave < 12.0, f"spread lower roof: main level at {r.eave:.1f}"
    # a warehouse whose ridge stands off the middle was one tilted plane ending in a blank wall, and
    # a main roof over 30 % of low wings lost to the wings.
    shed = 24 - 0.25 * np.abs(w[:, 1] - 7) * 2 + rng.normal(0, 0.1, len(w))
    r = fit(wide, w, shed)
    assert r.kind == "gabled" and abs(r.top - 24) < 0.4 and r.agree > 0.9, f"off-centre ridge: {r.kind} to {r.top:.1f}, agreeing {r.agree:.2f}"
    wings = np.where(w[:, 0] < 6.5, 28.0 + 2 * rng.random(len(w)) * (w[:, 1] > 5), 31.0) + rng.normal(0, 0.1, len(w))
    assert abs(main_level(wings) - 31.0) < 0.2, f"main roof beside low wings at {main_level(wings):.1f}"
    turn = lambda g: shapely.affinity.rotate(g, 30, origin=(0, 0))  # noqa: E731
    grid = np.mgrid[-15:30:0.5, -5:30:0.5].reshape(2, -1).T
    for shape, corners in ((wide, 4), (Polygon([(0, 0), (18, 0), (18, 9), (9, 9), (9, 18), (0, 18)]), 8)):
        on = grid[shapely.contains_xy(turn(shape), *(grid + 0.25).T)]
        stairs = shapely.union_all(shapely.box(on[:, 0], on[:, 1], on[:, 0] + 0.5, on[:, 1] + 0.5))
        clean = squared(stairs, turn(shape))
        assert len(stairs.exterior.coords) > 60 and len(clean.exterior.coords) - 1 <= corners, "a turned building's cells come out square"
        assert clean.symmetric_difference(turn(shape)).area < 0.15 * shape.area
    tower = Roof("flat", 20.0, 20.0, units=[(Polygon([(0, 0), (8, 0), (8, 8), (0, 8)]), 20.0, 50.0)])
    assert (mesh(poly, tower).arrays()[1] == INFILL).sum() == 0, "a tower's walls are the build's, with windows"
    r = Roof("hipped", 20.0, 22.0, 0.5)
    tris, _ = mesh(poly, r).arrays()
    assert abs(tris[:, :, 2].max() - 22.0) < 0.01, "ridge height"
    plan = _plan_area(tris)
    assert abs(plan - poly.area) < 0.05, f"hipped roof covers {plan:.2f} m2 of {poly.area}"
    ell = Polygon([(0, 0), (10, 0), (10, 4), (4, 4), (4, 10), (0, 10)])
    tris, _ = mesh(ell, Roof("hipped", 10.0, 99.0, 0.5)).arrays()
    plan = _plan_area(tris)
    assert abs(plan - ell.area) < 0.05 and abs(tris[:, :, 2].max() - 11.0) < 0.02, "L-shaped hipped roof"
    gt, gp = mesh(poly, Roof("gabled", 20.0, 22.4, 0.6, axis=axes(poly)[0])).arrays()
    assert abs(gt[:, :, 2].max() - 22.4) < 1e-6 and (gp == INFILL).sum() >= 2, "gabled roof and its gable ends"
    up = np.cross(gt[:, 1] - gt[:, 0], gt[:, 2] - gt[:, 0])[:, 2]
    assert (up[gp == ROOF] > 0).all(), "roof triangles face up"


if __name__ == "__main__":
    _check()
    print("open_air_roofs checks pass")
