"""Fronts for the two kinds of big building a window pattern cannot draw: parking garages with open
levels and glazed terminals (SFO's garages and terminals stood as blank slabs beside the
station). Used by blender/build_open_air.py for every building whose plan says face "deck" or "glass"
(pipeline/open_air_plan.py big_front).

  deck   a dark opening at every level behind a concrete parapet, with square columns. Garage G and
         Garage A at SFO, and the BART garages, are open like this on all sides.
  glass  a curtain wall: reflecting glass between light metal bands at each floor, with upright
         mullions. The International Terminal and its boarding areas are glazed this way.

Sizes are ASSUMED from common practice: a garage's parapet is 42 in high (the guard height of the
International Building Code, section 1015.3) and its columns stand about 9 m apart; a curtain wall's
mullions are about 1.5 m apart, drawn every 3 m. Beyond FINE_M from the track only the bands are drawn.

  Blender --background --python blender/open_air_fronts.py   runs the check
"""
import numpy as np

PARAPET_M, PARAPET_OUT_M = 1.07, 0.30
COLUMN_EVERY_M, COLUMN_W_M, COLUMN_OUT_M = 9.0, 0.6, 0.2
BAND_M, BAND_OUT_M = 0.9, 0.12
MULLION_EVERY_M, MULLION_W_M, MULLION_OUT_M = 3.0, 0.09, 0.15
FINE_M = 330.0
LEAST_STOREY_M = 2.6
TEX_M = 3.0  # the plaster picture repeats every 3 m
UNDER_ROOF_M = 0.06  # a terminal's top band ends this far under the roof, so their level faces never share a plane


def bar(b, a: np.ndarray, c: np.ndarray, out: np.ndarray, z0: float, z1: float, mat, level: bool) -> None:
    """A bar standing `out` from the wall line a to c: its face, and the two sides one sees from
    below and above (level) or from along the wall (upright)."""
    fa, fc = a + out, c + out
    w, h = float(np.hypot(*(c - a))) / TEX_M, (z1 - z0) / TEX_M
    quads = [[(*fa, z0), (*fc, z0), (*fc, z1), (*fa, z1)]]
    if level:
        quads += [[(*a, z0), (*c, z0), (*fc, z0), (*fa, z0)], [(*fa, z1), (*fc, z1), (*c, z1), (*a, z1)]]
    else:
        quads += [[(*a, z0), (*fa, z0), (*fa, z1), (*a, z1)], [(*fc, z0), (*c, z0), (*c, z1), (*fc, z1)]]
    for q in quads:
        first = b.add_verts(np.array(q))
        b.face([first, first + 1, first + 2, first + 3], mat, [(0, 0), (w, 0), (w, h), (0, h)])


def front(b, p: np.ndarray, q: np.ndarray, z0: float, top: float, storeys: int, kind: str, mats, fine: bool) -> None:
    """One wall from p to q, its outside to the right of p to q seen from above."""
    d = q - p
    length = float(np.hypot(*d))
    if length < 0.2:
        return
    along, out = d / length, np.array([d[1], -d[0]]) / length
    deck = kind == "deck"
    first = b.add_verts(np.array([[*p, z0], [*q, z0], [*q, top], [*p, top]]))
    b.face([first, first + 1, first + 2, first + 3], mats.opening if deck else mats.glass, [(0, 0), (1, 0), (1, 1), (0, 1)])
    storeys = min(storeys, max(1, int((top - z0) / LEAST_STOREY_M)))  # SFO's Domestic Garage: 6 levels in 10.7 m, some sunk
    storey = (top - z0) / storeys
    tall, reach, solid = (PARAPET_M, PARAPET_OUT_M, mats.deck) if deck else (BAND_M, BAND_OUT_M, mats.panel)
    for k in range(1, storeys + 1):
        z = z0 + k * storey
        if deck:  # the slab's edge and the parapet on it; the roof level's parapet stands over the walls
            bar(b, p, q, out * reach, z - 0.3, z + tall, solid, True)
        else:
            bar(b, p, q, out * reach, z - tall, z - (UNDER_ROOF_M if k == storeys else 0), solid, True)
    every, wide, stand = (COLUMN_EVERY_M, COLUMN_W_M, COLUMN_OUT_M) if deck else (MULLION_EVERY_M, MULLION_W_M, MULLION_OUT_M)
    if not fine and not deck:
        return
    n = max(1, int(round(length / every)))
    for k in range(n + 1):
        at = np.clip(k / n * length, wide / 2, max(length - wide / 2, wide / 2))
        mid = p + along * at
        bar(b, mid - along * wide / 2, mid + along * wide / 2, out * stand, z0, top, solid, False)


def check() -> None:
    class Count:
        def __init__(self): self.co, self.n = [], 0
        def add_verts(self, co): self.co.append(co); self.n += len(co); return self.n - len(co)
        def face(self, idx, mat, uv): pass

    class Mats: opening = glass = deck = panel = None
    for kind in ("deck", "glass"):
        b = Count()
        front(b, np.array([0.0, 0.0]), np.array([18.0, 0.0]), 0.0, 9.0, 3, kind, Mats, True)
        co = np.vstack(b.co)
        assert co[:, 1].min() < 0 and co[:, 1].max() <= 1e-9, "the bars stand outside the wall, to the right of p to q"
        if kind == "glass":
            level = [q[0, 2] for q in b.co if np.ptp(q[:, 2]) < 1e-9 and len(q) == 4]
            assert all(abs(z - 9.0) > 0.05 for z in level), "no level face in the roof's plane"
        for quad in b.co[:2]:
            n = np.cross(quad[1] - quad[0], quad[2] - quad[0])
            assert n[1] < 0, "faces look outward"
    print("open_air_fronts checks pass")


if __name__ == "__main__":
    check()
