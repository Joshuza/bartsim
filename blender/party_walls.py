"""Party walls: where two buildings of a near tile share a wall line, as Daly City's row houses do.

Each footprint gets its own walls, so where two houses stand back to back both walls stand in one plane, drawn from
both sides, and the picture can flicker between them. No camera sees that stretch below the lower roof, so it can go.
covered() gives, for each wall, the stretches that another building covers and up to which height; blocks() in
build_red_ground.py draws those stretches only above it. Plain numpy, no Blender: python3 blender/party_walls.py checks itself.
"""
import numpy as np

NEAR_M = 0.05  # a wall end this near another's line lies on it (OSM traces party walls from one way's nodes)
MIN_M = 0.3  # shorter shared stretches are a corner touching a corner
BASE_M = 0.5  # a neighbour standing higher than this up the hill leaves the foot of the wall in sight


def counter_clockwise(xy: np.ndarray) -> np.ndarray:
    area = 0.5 * np.sum(xy[:, 0] * np.roll(xy[:, 1], -1) - np.roll(xy[:, 0], -1) * xy[:, 1])
    return xy[::-1] if area < 0 else xy


def edges(xy: np.ndarray) -> np.ndarray:
    """(n, 2, 2): each wall's two ends."""
    return np.stack([xy, np.roll(xy, -1, axis=0)], 1)


def covered(rows: list[dict], tops: list[float] | None = None) -> dict[tuple[int, int], list[tuple[float, float, float]]]:
    """{(building, wall): [(t0, t1, top)]}: the part t0..t1 (0 at the wall's first end, 1 at its second) lies on a wall of
    another building whose roof is at top. rows: dicts with outline [[x, y], ...], base and height, as blocks() reads them;
    tops, if given, each building's roof as blocks() draws it."""
    walls = [edges(counter_clockwise(np.array(b["outline"], float))) for b in rows]
    tops = tops if tops is not None else [b["base"] + 0.3 + b["height"] for b in rows]
    lo = np.array([w.reshape(-1, 2).min(0) for w in walls])
    hi = np.array([w.reshape(-1, 2).max(0) for w in walls])
    out: dict[tuple[int, int], list[tuple[float, float, float]]] = {}
    for i, wi in enumerate(walls):
        near = np.flatnonzero((lo <= hi[i] + NEAR_M).all(1) & (hi >= lo[i] - NEAR_M).all(1))
        for k, (p, q) in enumerate(wi):
            d = q - p
            length = float(np.linalg.norm(d))
            if length < MIN_M:
                continue
            u, n = d / length, np.array([-d[1], d[0]]) / length
            for j in near:
                if j == i or rows[j]["base"] > rows[i]["base"] + BASE_M:
                    continue
                ends = walls[j] - p  # (m, 2, 2)
                off, along = ends @ n, ends @ u / length
                on = (np.abs(off) < NEAR_M).all(1)
                for a, b in along[on]:
                    t0, t1 = max(0.0, min(a, b)), min(1.0, max(a, b))
                    if (t1 - t0) * length >= MIN_M:
                        out.setdefault((i, k), []).append((t0, t1, tops[j]))
    return out


def pieces(spans: list[tuple[float, float, float]], z0: float) -> list[tuple[float, float, float]]:
    """A wall cut along its length into (t0, t1, bottom): bottom is z0 where nothing covers it, else the highest roof
    that covers it."""
    cuts = sorted({0.0, 1.0, *[t for a, b, _ in spans for t in (a, b)]})
    out = []
    for a, b in zip(cuts, cuts[1:]):
        mid = (a + b) / 2
        roof = max([top for s0, s1, top in spans if s0 <= mid <= s1], default=z0)
        out.append((a, b, max(z0, roof)))
    return out


def _check() -> None:
    # two row houses, 6 m wide, back to back along x = 6; the left one 9 m tall, the right one 6 m
    left = {"outline": [[0, 0], [6, 0], [6, 10], [0, 10]], "base": 0.0, "height": 9.0}
    right = {"outline": [[6, 10], [6, 0], [12, 0], [12, 10]], "base": 0.0, "height": 6.0}  # clockwise on purpose
    lone = {"outline": [[30, 0], [36, 0], [36, 6], [30, 6]], "base": 0.0, "height": 6.0}
    half = {"outline": [[6, 5], [6, 15], [12, 15], [12, 5]][::-1], "base": 0.0, "height": 12.0}
    got = covered([left, right, lone])
    assert set(got) == {(0, 1), (1, 0)}, got  # the left house's east wall, the right one's west wall; the lone house none
    (t0, t1, top), = got[(0, 1)]
    assert (t0, t1) == (0.0, 1.0) and abs(top - 6.3) < 1e-9, got[(0, 1)]
    assert pieces(got[(0, 1)], 0.0) == [(0.0, 1.0, 6.3)]  # the taller wall shows only above the lower roof
    assert pieces(got[(1, 0)], 0.0) == [(0.0, 1.0, 9.3)]  # the lower one is covered to its top: drawn as nothing
    part = covered([left, half])[(0, 1)]  # a neighbour on half the wall
    assert len(part) == 1 and abs(part[0][0] - 0.5) < 1e-9 and part[0][1] == 1.0, part
    assert pieces(part, 0.0) == [(0.0, 0.5, 0.0), (0.5, 1.0, 12.3)], pieces(part, 0.0)
    uphill = {**right, "base": 2.0}
    assert (0, 1) not in covered([left, uphill]), "a house up the hill does not hide the foot of its neighbour's wall"
    print("party_walls: ok")


if __name__ == "__main__":
    _check()
