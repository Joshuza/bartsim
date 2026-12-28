"""Find signs that pass through other signs or fixtures. A hanging Exit board that goes through the
station name board behind it, a board through a lamp, a pipe or a column: the surfaces of the two cross.

Every material of a model falls apart into pieces whose triangles share corners (points nearer than WELD_M are one).
A piece of a sign material is held against every nearby piece of a sign, a fixture or an untextured merged material
(stn_plain_N, which can be anything): where triangles of the two cross for at least CROSS_M, the pair is listed.
Surfaces that only touch or lie in one plane do not count here (pipeline/check_flicker.py lists those). Walls,
floors, ceilings and the other structure are left out, since a sign is fixed to them. A piece whose box lies inside
the other's box is a part of the same sign (letters on a face, a face in its case) and is left out too. Thin rods and
posts that run into a sign are listed apart, since most are the sign's own hangers.

  python3 pipeline/check_sign_clash.py assets/sf/stations/red_downtown_berkeley.glb ...    the models given
  python3 pipeline/check_sign_clash.py --test                                             checks itself
Prints, for each model, every pair with its two materials, the length of the crossing and its middle
(x, y up, z as in the file). A model that cannot be read is named on stdout and stderr, and the run then exits with 2. Needs numpy.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from check_flicker import read  # noqa: E402

WELD_M = 0.001
CROSS_M = 0.02  # shorter crossings are the model's own rounding where two parts meet
INSIDE_M = 0.02  # a box this much bigger still holds the other: the same sign
THIN_M = 0.08  # a piece this thin in two directions is a rod or a post
TOL_M = 1e-5  # a corner this near a plane lies in it
ONE_SIGN_M = 0.03  # sign pieces this near are one sign: letters 6 mm before a face, a face in its case
NEAR_M = 0.5  # two signs this near, side by side at one height, cross each other seen from a little way off
SAME_HEIGHT_M = 0.10  # they share at least this much of their height
PLATE_M = (0.1, 0.05)  # way_boards.py rods() ends each in a plate this wide at least and this high at most
BOARD_M = 0.2  # a sign at least this big in its two larger sizes is a board; cut letters and lone symbols are left out
NEAR = False  # --near lists them too
SIGN = re.compile(r"exit|sign|board|way_|name_|letters|led(?!ge)|_ink|symbols|icon|map|lettering|amber|departures|notice|warning|danger"
                  r"|arrow|lightbox|decal|plate_|_plate$|posters|adverts|prints|hall_go|hall_screen|case")
FIXTURE = re.compile(r"lamp|pipe|tray|steel|tube|handrail|railing|pole|bench|cabinet|column|beam|louvre|slats|downlight|conduit"
                     r"|fitting|housing|strut|galvan|stainless|grille|fire_hose|escalator|truss|mullion|globe|drum|fence|bronze"
                     r"|panel_light|booth|gate")
TRAY = re.compile(r"board_tray")  # holds signs: a fixture, though its name says board
STRUCTURE = re.compile(r"board_formed|edge_plate|rail_steel|lt_|trackbed|ballast|_bed$|_tie$")


def base(material: str) -> str:
    """One name for a material that the merge split by stretch of station."""
    name = re.sub(r"\.station_[\w-]+$", "", re.sub(r"\.new$", "", material))
    return re.sub(r"\.(s-?\d+_s-?\d+|\d+)$", "", name)


def kind(material: str) -> str:
    """sign, fixture, plain or structure, from a material's name."""
    name = base(material)
    if STRUCTURE.search(name):
        return "structure"
    if re.match(r"stn_plain_\d+$", name):
        return "plain"
    if TRAY.search(name):
        return "fixture"
    if SIGN.search(name):
        return "sign"
    return "fixture" if FIXTURE.search(name) else "structure"


def pieces(corners: np.ndarray) -> np.ndarray:
    """The piece of each triangle: triangles that share a corner (after welding) are one piece."""
    keys = np.round(corners.reshape(-1, 3) / WELD_M).astype(np.int64)
    point = np.unique(keys, axis=0, return_inverse=True)[1].reshape(-1, 3)
    parent = np.arange(point.max() + 1)
    while True:  # hook each corner's root under the smallest root of its triangle until nothing moves
        root = parent[parent[point]]
        low = root.min(1)
        moved = False
        for c in range(3):
            change = root[:, c] != low
            if change.any():
                np.minimum.at(parent, root[change, c], low[change])
                moved = True
        while not np.array_equal(parent, parent[parent]):
            parent = parent[parent]
        if not moved:
            break
    return np.unique(parent[point[:, 0]], return_inverse=True)[1]


def unit(v: np.ndarray) -> np.ndarray:
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def cut(tri: np.ndarray, d: np.ndarray, line: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Where a plane cuts each triangle, as an interval along the line (d: its corners' distances to that plane)."""
    t = []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        di, dj = d[:, i], d[:, j]
        crosses = (di * dj < 0) | (np.abs(di) < TOL_M)
        w = np.where(np.abs(di) < TOL_M, 0.0, di / np.where(di != dj, di - dj, 1.0))
        p = tri[:, i] + (tri[:, j] - tri[:, i]) * w[:, None]
        t.append(np.where(crosses, np.einsum("nk,nk->n", p, line), np.nan))
    t = np.stack(t, 1)
    return np.nanmin(t, 1), np.nanmax(t, 1)


def crossings(ta: np.ndarray, tb: np.ndarray) -> np.ndarray:
    """The segments (m, 2, 3) where triangles of ta cross triangles of tb, every pair; triangles in one plane, or that only touch, give none."""
    na = unit(np.cross(ta[:, 1] - ta[:, 0], ta[:, 2] - ta[:, 0]))
    nb = unit(np.cross(tb[:, 1] - tb[:, 0], tb[:, 2] - tb[:, 0]))
    found = []
    for start in range(0, len(ta), 256):
        a, ea = ta[start:start + 256], na[start:start + 256]
        db = np.einsum("ak,bjk->abj", ea, tb) - np.einsum("ak,ak->a", ea, a[:, 0])[:, None, None]
        da = np.einsum("bk,ajk->abj", nb, a) - np.einsum("bk,bk->b", nb, tb[:, 0])[None, :, None]
        keep = ~((db > TOL_M).all(-1) | (db < -TOL_M).all(-1) | (da > TOL_M).all(-1) | (da < -TOL_M).all(-1))
        # one of the two must have corners on both sides of the other's plane: two triangles that are each wholly on one side and
        # share an edge only touch (two rows of one board on a grade share their edges, and their boxes overlap by the slope)
        keep &= (db > TOL_M).any(-1) & (db < -TOL_M).any(-1) | (da > TOL_M).any(-1) & (da < -TOL_M).any(-1)
        keep &= np.linalg.norm(np.cross(ea[:, None], nb[None]), axis=-1) > 1e-3  # not parallel
        ia, ib = np.nonzero(keep)
        if not len(ia):
            continue
        A, B = a[ia], tb[ib]
        line = unit(np.cross(ea[ia], nb[ib]))
        a0, a1 = cut(A, da[ia, ib], line)
        b0, b1 = cut(B, db[ia, ib], line)
        lo, hi = np.fmax(a0, b0), np.fmin(a1, b1)
        good = hi - lo > TOL_M
        if not good.any():
            continue
        A, B, line, lo, hi = A[good], B[good], line[good], lo[good], hi[good]
        rows = np.stack([unit(np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0])), unit(np.cross(B[:, 1] - B[:, 0], B[:, 2] - B[:, 0])), line], 1)
        right = np.stack([np.einsum("nk,nk->n", rows[:, 0], A[:, 0]), np.einsum("nk,nk->n", rows[:, 1], B[:, 0]), lo], 1)
        p0 = np.linalg.solve(rows, right[..., None])[..., 0]
        found.append(np.stack([p0, p0 + line * (hi - lo)[:, None]], 1))
    return np.concatenate(found) if found else np.zeros((0, 2, 3))


def parts_of(corners: np.ndarray, which: np.ndarray, materials: list) -> list[tuple[str, str, np.ndarray]]:
    """The pieces of every material that is not structure: (material, kind, triangles)."""
    groups: dict[str, list[int]] = {}
    for m in np.unique(which):
        groups.setdefault(base(materials[m][0]), []).append(int(m))
    parts = []
    for name, ms in groups.items():
        k = kind(name)
        if k == "structure":
            continue
        tris = corners[np.isin(which, ms)]
        label = pieces(tris)
        parts += [(name, k, tris[label == p]) for p in range(label.max() + 1)]
    return parts


def clashes(corners: np.ndarray, which: np.ndarray, materials: list) -> list[tuple]:
    """Every pair of a sign piece and a sign, fixture or plain piece that cross: (length, middle, a, b, b's kind, thin, both boxes' sizes)."""
    parts = parts_of(corners, which, materials)
    if not parts:
        return []
    low = np.array([t.reshape(-1, 3).min(0) for _, _, t in parts])
    high = np.array([t.reshape(-1, 3).max(0) for _, _, t in parts])
    found = []
    for i, (name_a, kind_a, ta) in enumerate(parts):
        if kind_a != "sign":
            continue
        near = np.nonzero((low < high[i] - WELD_M).all(-1) & (high > low[i] + WELD_M).all(-1))[0]
        for j in near:
            name_b, kind_b, tb = parts[j]
            if j == i or (kind_b == "sign" and j < i):
                continue
            if ((low[j] >= low[i] - INSIDE_M) & (high[j] <= high[i] + INSIDE_M)).all() or ((low[i] >= low[j] - INSIDE_M) & (high[i] <= high[j] + INSIDE_M)).all():
                continue
            lo, hi = np.maximum(low[i], low[j]) - WELD_M, np.minimum(high[i], high[j]) + WELD_M
            sa = ta[((ta.max(1) >= lo) & (ta.min(1) <= hi)).all(-1)]
            sb = tb[((tb.max(1) >= lo) & (tb.min(1) <= hi)).all(-1)]
            seg = crossings(sa, sb) if len(sa) and len(sb) else np.zeros((0, 2, 3))
            length = float(np.linalg.norm(seg[:, 1] - seg[:, 0], axis=-1).sum()) / 2  # a closed shell crosses another on two sides
            if length >= CROSS_M:
                thin = bool((np.sort(high[j] - low[j])[:2] < THIN_M).all())
                if thin and PLATE_M[0] < (high[i] - low[i])[[0, 2]].min() and (high[i] - low[i]).max() < BOARD_M and high[i][1] - low[i][1] < PLATE_M[1]:
                    continue  # a rod in its own round ceiling plate, which may have the board's material
                found.append((length, seg.reshape(-1, 3).mean(0), name_a, name_b, kind_b, thin, high[i] - low[i], high[j] - low[j]))
    return sorted(found, key=lambda f: -f[0])


def gaps(low: np.ndarray, high: np.ndarray, i: int) -> np.ndarray:
    """How far every box is from box i (0 where they touch or overlap)."""
    apart = np.maximum(np.maximum(low - high[i], low[i] - high), 0.0)
    return np.linalg.norm(apart, axis=-1)


def near_signs(corners: np.ndarray, which: np.ndarray, materials: list) -> list[tuple]:
    """Two signs that hang side by side with a hand's width or less between them, at the same height, and so cross each other
    seen from the platform (a green Exit board 0.15 m from El Cerrito del Norte's name boards). Sign pieces that touch
    are one sign (a board's case, face, letters and symbols). Gives (gap, middle, a, b) for pairs of signs NEAR_M or nearer."""
    parts = [(n, t) for n, k, t in parts_of(corners, which, materials) if k == "sign"]
    if len(parts) < 2:
        return []
    low = np.array([t.reshape(-1, 3).min(0) for _, t in parts])
    high = np.array([t.reshape(-1, 3).max(0) for _, t in parts])
    sign = np.arange(len(parts))  # union-find: which sign each piece belongs to

    def root(i: int) -> int:
        while sign[i] != i:
            sign[i] = sign[sign[i]]
            i = sign[i]
        return i
    for i in range(len(parts)):
        for j in np.nonzero(gaps(low, high, i) < ONE_SIGN_M)[0]:
            sign[root(int(j))] = root(i)
    roots = np.array([root(i) for i in range(len(parts))])
    ids = np.unique(roots)
    lo = np.array([low[roots == r].min(0) for r in ids])
    hi = np.array([high[roots == r].max(0) for r in ids])
    names = [sorted({parts[k][0] for k in np.nonzero(roots == r)[0]}) for r in ids]
    board = np.sort(hi - lo, axis=1)[:, 1] >= BOARD_M  # a board, not a cut letter or a symbol on its own
    found = []
    for i in np.nonzero(board)[0]:
        d = gaps(lo, hi, i)
        level = np.minimum(hi[:, 1], hi[i, 1]) - np.maximum(lo[:, 1], lo[i, 1])  # y is up
        for j in np.nonzero(board & (d > ONE_SIGN_M) & (d < NEAR_M) & (level > SAME_HEIGHT_M))[0]:
            if j > i and names[i] != names[j]:  # words beside words of one material are one sign's own layout
                middle = (np.maximum(lo[i], lo[j]) + np.minimum(hi[i], hi[j])) / 2
                found.append((float(d[j]), middle, names[i][0], names[j][0]))
    return sorted(found, key=lambda f: f[0])


def report(path: Path) -> int:
    corners, which, materials, _ = read(path)
    found = clashes(corners, which, materials)
    main = [f for f in found if not f[5]]
    close = near_signs(corners, which, materials) if NEAR else []
    print(f"{path.name}: {len(main)} crossings, {len(found) - len(main)} thin parts into signs"
          + (f", {len(close)} pairs of signs {NEAR_M:.2f} m or nearer" if NEAR else ""), flush=True)
    for gap, (x, y, z), a, b in close:
        print(f"  near {gap:5.2f} m  {a}  beside  {b}  at ({x:.2f} {y:.2f} {z:.2f})")
    for length, (x, y, z), a, b, kind_b, thin, size_a, size_b in found:
        tag = "  thin (hanger or post?)" if thin else ""
        sizes = " x ".join(f"{v:.2f}" for v in size_a) + "  and  " + " x ".join(f"{v:.2f}" for v in size_b)
        print(f"  {length:6.2f} m  {a}  through  {b} ({kind_b})  at ({x:.2f} {y:.2f} {z:.2f})  boxes {sizes} m{tag}")
    return len(main)


def box(low: tuple, high: tuple) -> np.ndarray:
    """A closed box's twelve triangles."""
    (x0, y0, z0), (x1, y1, z1) = low, high
    p = np.array([[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)], float)
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return np.array([[p[a], p[b], p[c]] for a, b, c, d in faces for a, b, c in ((a, b, c), (a, c, d))])


def test() -> None:
    names = [("stn_exit_green", False), ("stn_name_board", False), ("stn_lamp", False), ("stn_name_letters", False), ("stn_ceiling", False)]
    exit_ = box((0, 2, 0), (1.2, 2.3, 0.05))
    name = box((0.5, 2.1, -0.5), (0.55, 2.6, 0.5))  # stands across the exit board
    lamp = box((3, 2, 0), (3.5, 2.1, 0.1))  # far away
    letters = box((0.1, 2.05, 0.04), (0.3, 2.25, 0.06))  # sunk into the exit board's face, inside its box
    ceiling = box((-1, 2.25, -1), (4, 2.5, 1))  # the board's top in the ceiling: structure, left out
    parts = [exit_, name, lamp, letters, ceiling]
    corners = np.concatenate(parts)
    which = np.concatenate([np.full(len(p), i) for i, p in enumerate(parts)])
    found = clashes(corners, which, names)
    assert len(found) == 1 and {found[0][2], found[0][3]} == {"stn_exit_green", "stn_name_board"}, found
    # the name board cuts the exit board's two big faces (0.2 m each, y 2.1 to 2.3) and its top and bottom (0.05 m each)
    assert abs(found[0][0] - 0.5) < 0.02, found[0][0]
    touching = box((1.2, 2, 0), (2, 2.3, 0.05))  # end to end with the exit board: touches, no crossing
    assert not clashes(np.concatenate([exit_, touching]), np.repeat([0, 1], 12), names[:2])
    row = box((0, 1.7, 0), (1.2, 2.0, 0.05))  # a second row under the exit board, its top on the board's bottom
    grade = np.array([[1, -0.02, 0], [0.02, 1, 0], [0, 0, 1]])  # a 2 % grade tilts both: their boxes now overlap, the faces still only touch
    assert not clashes(np.concatenate([exit_ @ grade.T, row @ grade.T]), np.repeat([0, 1], 12), [names[0], ("stn_plain_0.station_x", False)])
    pole = box((0.58, 2.2, 0.01), (0.62, 3.0, 0.04))  # a rod into the board's top
    found = clashes(np.concatenate([exit_, pole]), np.repeat([0, 2], 12), names)
    assert len(found) == 1 and found[0][5], found
    assert kind("stn_db_exit.s29838_s29880") == "sign" and kind("stn_db_lamp") == "fixture" and kind("stn_db_vault") == "structure"
    assert kind("stn_plain_0.station_colma_s-4954_s-4901") == "plain" and kind("stn_db_edge_plate") == "structure"
    assert kind("stn_board_formed") == "structure" and kind("stn_board_tray") == "fixture" and kind("stn_as_ledge") == "structure" and kind("stn_ma_led") == "sign"
    assert kind("stn_co_hall_pink") == "structure" and kind("stn_sign_ink") == kind("stn_sb_ink_light") == "sign"  # Colma's pink floor is no lettering
    assert base("stn_way_green.new") == base("stn_way_green.s29838_s29880") == "stn_way_green"
    assert list(pieces(np.concatenate([exit_, lamp]))) == [0] * 12 + [1] * 12
    beside = box((1.35, 2.05, 0), (3.0, 2.35, 0.05))  # a name board 0.15 m past the exit board's end, at its height
    above = box((1.35, 2.6, 0), (3.0, 2.9, 0.05))  # the same, 0.3 m higher: clear
    close = near_signs(np.concatenate([exit_, letters, beside, above]), np.repeat([0, 3, 1, 1], 12), names)
    assert len(close) == 1 and abs(close[0][0] - 0.15) < 1e-6 and {close[0][2], close[0][3]} == {"stn_exit_green", "stn_name_board"}, close
    assert not near_signs(np.concatenate([exit_, box((1.8, 2.05, 0), (3.0, 2.35, 0.05))]), np.repeat([0, 1], 12), names)  # 0.6 m apart
    print("check_sign_clash: self-check passed")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("models", nargs="*", type=Path)
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--near", action="store_true", help=f"also list signs {NEAR_M} m or nearer each other at one height")
    args = ap.parse_args()
    global NEAR
    NEAR = args.near
    if args.test or not args.models:
        test()
        return
    total, unread = 0, []
    for p in args.models:
        try:
            total += report(p)
        except Exception as e:  # noqa: BLE001  a file being written or broken: say so on both streams, go on, and fail at the end
            unread.append(p.name)
            print(f"{p.name}: COULD NOT BE READ: {type(e).__name__}: {e}", flush=True)
            print(f"{p.name}: COULD NOT BE READ: {type(e).__name__}: {e}", file=sys.stderr)
    print(f"{total} crossings in {len(args.models)} models" + (f", {len(unread)} COULD NOT BE READ: {', '.join(unread)}" if unread else ""))
    if unread:
        sys.exit(2)


if __name__ == "__main__":
    main()
