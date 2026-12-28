"""trim_rods.py IN.glb OUT.glb : the rods of the hanging boards end under the first beam or lamp over them.
The Oakland builder sends every rod up to the ceiling's height, so some went through a cross beam or a lamp. Where
something hangs lower than a rod's end, the rod gets shorter and its round plate comes down with it.
tools/lidar/.venv/bin/python, from the repo root. Never writes into the game. --test checks the ray."""
import sys
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R / "pipeline")]
from check_sign_clash import kind  # noqa: E402
from mend_way_boards import Station  # noqa: E402

CLEAR, PLATE = 0.005, 0.095  # way_boards.py: ROD_CLEAR, ROD_PLATE
ROD_WIDE, SAME_AXIS = 0.09, 0.02  # the platform fit moves the sides of some rods and plates by up to 2.4 cm
LEAST_ROD = 0.05


def first_over(tris: np.ndarray, x: float, z: float, low: float) -> tuple[float, int]:
    """Height of the lowest surface over the round plate's place that is higher than low, and its triangle."""
    turn = np.arange(72) * np.pi / 36  # every 8 mm of the rim
    spots = np.array([(x, z)] + [(x + r * np.cos(t), z + r * np.sin(t)) for r in (0.03, 0.06, PLATE + 0.003) for t in turn])
    flat, up = tris[:, :, [0, 2]], tris[:, :, 1]
    near = np.flatnonzero((flat.min(1) < [x + 0.1, z + 0.1]).all(1) & (flat.max(1) > [x - 0.1, z - 0.1]).all(1) & (up.max(1) > low))
    a, e1, e2 = flat[near, 0], flat[near, 1] - flat[near, 0], flat[near, 2] - flat[near, 0]
    det = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
    ok = np.abs(det) > 1e-9
    near, a, e1, e2, det = near[ok], a[ok], e1[ok], e2[ok], det[ok]
    d = spots[:, None] - a
    v = (d[..., 0] * e2[:, 1] - d[..., 1] * e2[:, 0]) / det
    w = (e1[:, 0] * d[..., 1] - e1[:, 1] * d[..., 0]) / det
    high = up[near, 0] + v * (up[near, 1] - up[near, 0]) + w * (up[near, 2] - up[near, 0])
    high = np.where((v >= -1e-6) & (w >= -1e-6) & (v + w <= 1 + 1e-6) & (high > low), high, np.inf)
    if not high.size or not np.isfinite(high.min()):
        return np.inf, -1
    return float(high.min()), int(near[high.min(0).argmin()])


def bodies(at: np.ndarray, faces: np.ndarray) -> list[np.ndarray]:
    """The points of each closed piece of a part."""
    weld = np.unique(np.round(at / 0.001).astype(int), axis=0, return_inverse=True)[1].ravel()
    f = weld[faces]
    n = weld.max() + 1
    ends = np.r_[f[:, [0, 1]], f[:, [1, 2]]]
    label = connected_components(coo_matrix((np.ones(len(ends)), ends.T), (n, n)), directed=False)[1][weld]
    order = np.argsort(label, kind="stable")
    return np.split(order, np.flatnonzero(np.diff(label[order])) + 1)


def main(src: str, out: str) -> int:
    st = Station(Path(src))
    walls = [(p.material, st.points[k][p.faces]) for k, p in enumerate(st.parts) if kind(p.material) != "sign"]
    tris = np.concatenate([t for _, t in walls])
    names = np.repeat([m for m, _ in walls], [len(t) for _, t in walls])
    cut = 0
    for k, p in enumerate(st.parts):
        if not p.material.startswith("stn_way_case"):
            continue
        at = st.points[k]
        found = [(own, at[own].min(0), at[own].max(0)) for own in bodies(at, p.faces)]
        rods = [f for f in found if max((f[2] - f[1])[[0, 2]]) < ROD_WIDE and (f[2] - f[1])[1] > ROD_WIDE]
        plates = [f for f in found if 0.15 < (f[2] - f[1])[0] < 0.21 and 0.15 < (f[2] - f[1])[2] < 0.21 and (f[2] - f[1])[1] < 0.05]
        for own, lo, hi in rods:
            mid = (lo + hi) / 2
            over, which = first_over(tris, mid[0], mid[2], lo[1] + 0.01)
            down = hi[1] - (over - CLEAR)
            if down < 0.001:
                continue
            if hi[1] - lo[1] - down < LEAST_ROD:
                sys.exit(f"rod at {mid.round(2)}: only {hi[1] - lo[1] - down:.3f} m left under {names[which]}")
            tops = [own[at[own, 1] > mid[1]]] + [q for q, a, b in plates if np.hypot(*((a + b) / 2 - mid)[[0, 2]]) < SAME_AXIS and abs(b[1] - hi[1]) < 0.02]
            if len(tops) < 2:
                sys.exit(f"rod at {mid.round(2)} has no plate")
            for which_points in tops:
                st.shift(k, which_points, np.array([0.0, -down, 0.0]))
            cut += 1
            print(f"  {mid.round(2)}  {down:.3f} m shorter, {hi[1] - lo[1] - down:.2f} m left, under {names[which]}")
    st.write(Path(out))
    print(f"{Path(src).name}: {cut} rods shorter")
    return cut


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        sheet = np.array([[[-1, 2, -1], [1, 2, -1], [1, 2, 1]], [[-1, 1.5, -1], [-.05, 1.5, -1], [-.05, 1.5, 1.]]])
        assert first_over(sheet, 0, 0, 1)[0] == 1.5 and first_over(sheet, .5, 0, 1)[0] == 2 and first_over(sheet, 0, 0, 1.6)[0] == 2
        assert first_over(sheet, 5, 5, 1)[0] == np.inf
        print("ok")
    else:
        main(*sys.argv[1:])
