"""What stands behind the houses beside the Red Line: the fences on the lot lines, and the sheds, patios, decks, lawns, bins,
planters, tables and trampolines in the yards, where pipeline/yard_fences.py put them. All of it goes into the houses' mesh and wears
their picture, so it costs triangles and no draw call. The bushes are returned for the tile's trees.

Heights and finishes are ASSUMED from common practice: 6 ft (1.83 m) where a yard backs on the line, some lower between
neighbours; wood left to weather, stained, or painted; a works' yard has 8 ft of wire on steel posts, drawn as its posts, rails
and a few strands. The Ohlone Greenway walk (PDRET-3v-PE) shows board fences of several ages.

  tools/lidar/.venv/bin/python blender/house_yards.py      runs the check
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from house_details import block

PANEL_M = 2.4  # posts stand 8 ft apart; the picture's boards are this wide in all
HIGHS = (1.83, 1.83, 1.83, 1.5, 2.1, 1.7, 1.2)
WOODS = ((150, 142, 132), (122, 112, 102), (176, 160, 140), (150, 114, 92), (104, 92, 82), (168, 130, 104), (214, 210, 200), (88, 82, 78), (134, 138, 126), (124, 84, 66))
OLD_ROWS, GONE = 3, 23  # one fence in three is old: it sags, leans on its neighbours' height and has lost one panel in twenty-three
WIRE_LOTS, WIRE_LOW_M, WIRE_HIGH_M, STRAND_M = 9, 1.2, 2.4, 0.025  # one house in nine has wire too
SINK_M, CAP_M = 0.15, 0.09
STEEL = (150, 154, 156)
LAWNS, EARTHS = ((104, 112, 72), (116, 120, 78), (134, 128, 88), (108, 108, 76)), ((132, 118, 98), (144, 130, 108), (120, 108, 92))
CONCRETE, PAVERS = (178, 174, 166), (164, 138, 120)
SHEDS = ((206, 200, 188), (146, 112, 90), (118, 134, 124), (168, 172, 174), (134, 122, 108))
BINS = ((58, 60, 62), (52, 84, 120), (58, 100, 62))  # landfill, recycling and compost carts, 64 gallons
SHADES = ((186, 74, 60), (74, 106, 134), (222, 214, 196), (92, 120, 92))
LIFT_M = 0.07  # a lawn lies this far over the drawn ground


def rail(out, p, q, z0: float, z1: float, thick: float, rgb, plain: list) -> None:  # noqa: ANN001
    """A thin level strip between two places, both faces."""
    a, b, up = (*p, z0), (*q, z1), np.array([0, 0, thick])
    lower, upper = np.array([a, b], float), np.array([a, b], float) + up
    out.add([lower[0], lower[1], upper[1], upper[0]], plain, rgb)
    out.add([lower[1], lower[0], upper[0], upper[1]], plain, rgb)


def wire(out, ends: list, low: list, high: float, plain: list) -> None:  # noqa: ANN001
    for k, e in enumerate(ends):
        if low[k] is not None:
            block(out, *e, low[k] - SINK_M, low[k] + high, 0.07, 0.07, np.array([1.0, 0.0]), STEEL, plain)
    for (a, za), (b, zb) in zip(zip(ends, low), zip(ends[1:], low[1:])):
        if za is not None and zb is not None:
            for share in (0.06, 0.37, 0.68, 1.0):
                rail(out, a, b, za + share * high, zb + share * high, STRAND_M * (2 if share == 1.0 else 1), STEEL, plain)


def fence(out, p: np.ndarray, q: np.ndarray, seed: int, ground, boards: list, plain: list, works: bool = False) -> None:  # noqa: ANN001
    """One straight run from p to q: panels with both faces and a cap. ground(x, y): the drawn ground's height, or None."""
    length = float(np.hypot(*(q - p)))
    n = max(1, round(length / PANEL_M))
    high, wood = HIGHS[seed % len(HIGHS)], WOODS[seed // 7 % len(WOODS)]
    ends = [p + (q - p) * k / n for k in range(n + 1)]
    low = [ground(*e) for e in ends]
    if works or seed % WIRE_LOTS == 4:
        return wire(out, ends, low, WIRE_HIGH_M if works else WIRE_LOW_M, plain)
    old = seed // 3 % OLD_ROWS == 0
    along = (q - p) / length
    across = np.array([-along[1], along[0]]) * CAP_M / 2
    share = min(1.0, length / n / PANEL_M)
    face = [boards[0], (boards[0][0] + (boards[1][0] - boards[0][0]) * share, boards[1][1]), (boards[0][0] + (boards[1][0] - boards[0][0]) * share, boards[2][1]), boards[3]]
    for k, (a, b) in enumerate(zip(ends, ends[1:])):
        if low[k] is None or low[k + 1] is None or old and (seed + 5 * k) % GONE == 0:
            continue
        roll = (seed * 7 + k * 5) % 11 / 10
        top = max(low[k], low[k + 1]) + high
        tops = (top - 0.10 * roll, top - 0.10 * (1 - roll)) if old else (top, top)
        tone = 0.80 + 0.32 * roll if old else 0.94 + 0.12 * roll
        rgb = tuple(min(255.0, tone * v) for v in wood)
        out.add([(*a, low[k] - SINK_M), (*b, low[k + 1] - SINK_M), (*b, tops[1]), (*a, tops[0])], face, rgb)
        out.add([(*b, low[k + 1] - SINK_M), (*a, low[k] - SINK_M), (*a, tops[0]), (*b, tops[1])], face, rgb)
        if not old:
            out.add([(*(a - across), top + 0.01), (*(a + across), top + 0.01), (*(b + across), top + 0.01), (*(b - across), top + 0.01)][::-1], plain, tuple(0.8 * v for v in rgb))


def disc(out, x: float, y: float, z: float, r: float, peak: float, rgb, plain: list) -> None:  # noqa: ANN001
    """An eight-sided cloth or shade seen from above and from below."""
    t = np.arange(8) * np.pi / 4
    ring = np.column_stack([x + r * np.cos(t), y + r * np.sin(t), np.full(8, z)])
    for a, b in zip(ring, np.roll(ring, -1, axis=0)):
        out.add([a, b, (x, y, z + peak)], plain[:3], rgb)
        out.add([b, a, (x, y, z + peak)], plain[:3], tuple(0.6 * v for v in rgb))


def shed(out, x: float, y: float, z: float, w: float, d: float, turn: np.ndarray, seed: int, boards: list, plain: list) -> None:  # noqa: ANN001
    paint, side = SHEDS[seed % len(SHEDS)], np.array([-turn[1], turn[0]])
    at = lambda u, v, h: (*(np.array([x, y]) + turn * u + side * v), z + h)  # noqa: E731
    w, d, high, peak = w / 2, d / 2, 1.95, 2.5
    block(out, x, y, z - SINK_M, z + high, 2 * w, 2 * d, turn, paint, plain, boards)
    e, dark = 0.12, (96, 92, 88) if seed % 2 else (124, 96, 80)
    out.add([at(-w - e, -d - e, high - 0.05), at(w + e, -d - e, high - 0.05), at(w + e, 0, peak), at(-w - e, 0, peak)], plain, dark)
    out.add([at(w + e, d + e, high - 0.05), at(-w - e, d + e, high - 0.05), at(-w - e, 0, peak), at(w + e, 0, peak)], plain, dark)
    out.add([at(w, -d, high), at(w, d, high), at(w, 0, peak)], plain[:3], paint)
    out.add([at(-w, d, high), at(-w, -d, high), at(-w, 0, peak)], plain[:3], paint)


WIRES = False  # by day a wire under two pixels thick breaks up into dashes against the bright sky; on again once that is solved
SEEN_RAD = 0.0013  # a pixel and a half of the outside view on a full screen


def wires(out, t: dict, ground, plain: list) -> None:  # noqa: ANN001
    """The span between two poles: three wires on the crossarms and a thicker cable below, in a slight curve. Far from the track they
    are drawn thicker than they are, about a pixel wide, or they would break up into dashes."""
    least = SEEN_RAD * t.get("away", 0.0)
    ends = [np.array([t[k]["x"], t[k]["y"]]) for k in "ab"]
    low = [ground(*e) for e in ends]
    if None in low:
        return
    way = (ends[1] - ends[0]) / np.hypot(*(ends[1] - ends[0]))
    across = np.array([-way[1], way[0]])
    tops = [z + t[k]["height"] for z, k in zip(low, "ab")]
    for off, drop, thick, sag in ((-0.8, 0.42, 0.022, 0.55), (0.0, 0.42, 0.022, 0.6), (0.8, 0.42, 0.022, 0.5), (0.1, 2.6, 0.045, 0.8)):
        share = np.linspace(0, 1, 5)
        path = [(*(ends[0] + (ends[1] - ends[0]) * s + across * off), tops[0] + (tops[1] - tops[0]) * s - drop - sag * 4 * s * (1 - s)) for s in share]
        for p, q in zip(path, path[1:]):
            rail(out, p[:2], q[:2], p[2], q[2], max(thick, least), (34, 34, 36), plain)


def poles(folder: Path, tile: float, ground) -> list[dict]:  # noqa: ANN001
    """The streets' wooden poles, as the tile's lidar poles are written; their arms lie across the street."""
    found = [(t, ground(t["x"], t["y"])) for t in rows_of(folder / "yard_things.json", tile) if t["k"] == "pole"]
    return [{"x": t["x"], "y": t["y"], "ground": z, "height": t["height"], "heading": float(np.degrees(t["turn"])), "kind": "pole"} for t, z in found if z is not None]


def thing(out, t: dict, ground, boards: list, plain: list) -> None:  # noqa: ANN001
    kind, seed = t["k"], t["seed"]
    if kind in ("lawn", "earth"):
        paint = (LAWNS if kind == "lawn" else EARTHS)[seed % (4 if kind == "lawn" else 3)]
        for n, tri in enumerate(t["tris"]):
            z = [ground(*c) for c in tri]
            if None not in z:
                (ax, ay), (bx, by), (cx, cy) = tri
                order = (0, 1, 2) if (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) > 0 else (0, 2, 1)
                out.add([(*tri[k], z[k] + LIFT_M) for k in order], plain[:3], tuple((0.98 + 0.04 * ((seed + 3 * n) % 7) / 6) * v for v in paint))
        return
    x, y, w, d = t["x"], t["y"], t["w"], t["d"]
    turn = np.array([np.cos(t["turn"]), np.sin(t["turn"])])
    side = np.array([-turn[1], turn[0]])
    corners = [ground(*(np.array([x, y]) + turn * u * w / 2 + side * v * d / 2)) for u in (-1, 1) for v in (-1, 1)]
    if None in corners:
        return
    low, z = min(corners) - SINK_M, max(corners)
    if z - low > 1.6:
        return  # too steep a bank to stand on
    if kind == "patio":
        block(out, x, y, low, z + 0.1, w, d, turn, CONCRETE if seed % 3 else PAVERS, plain)
    elif kind == "deck":
        block(out, x, y, low, z + 0.45, w, d, turn, WOODS[seed % 4], plain)
        block(out, *(np.array([x, y]) + turn * (w / 2 + 0.2)), low, z + 0.22, 0.4, min(d, 1.4), turn, WOODS[seed % 4], plain)
    elif kind == "shed":
        shed(out, x, y, low + SINK_M, w, d, turn, seed, boards, plain)
    elif kind == "bins":
        wide = max(w, d)
        way = turn if w >= d else side
        for k in range(3):
            at = np.array([x, y]) + way * (k - 1) * wide / 3
            block(out, *at, low, z + 1.0, 0.55, 0.6, turn, BINS[k], plain)
    elif kind == "planter":
        block(out, x, y, low, z + 0.4, w, d, turn, WOODS[seed % len(WOODS)], plain)
        block(out, x, y, z + 0.4, z + 0.4 + 0.15 + 0.3 * (seed % 3) / 2, 0.85 * w, 0.8 * d, turn, LAWNS[seed % 4], plain)
    elif kind == "pile":
        block(out, x, y, low, z + 0.7, w, d, turn, WOODS[seed % 4], plain)
    elif kind == "table":
        block(out, x, y, z + 0.68, z + 0.74, 0.9, 0.9, turn, WOODS[seed % len(WOODS)], plain)
        block(out, x, y, low, z + 2.3, 0.05, 0.05, turn, STEEL, plain)
        if seed % 2:
            disc(out, x, y, z + 2.1, 1.25, 0.35, SHADES[seed // 2 % 4], plain)
        for u in (-0.75, 0.75):
            block(out, *(np.array([x, y]) + turn * u), low, z + 0.45, 0.42, 0.42, turn, SHADES[seed // 2 % 4], plain)
    elif kind == "trampoline":
        r = min(w, d) / 2
        disc(out, x, y, z + 0.8, r, 0.01, (40, 42, 46), plain)
        for t_ in np.arange(6) * np.pi / 3:
            block(out, x + r * np.cos(t_), y + r * np.sin(t_), low, z + 2.4, 0.05, 0.05, turn, STEEL, plain)


def rows_of(path: Path, tile: float) -> list[dict]:
    return json.loads(path.read_text()).get(f"{tile:.0f}", []) if path.exists() else []


def yards(out, folder: Path, tile: float, ground, boards: list, plain: list) -> int:  # noqa: ANN001
    """Every fence of a tile and what stands behind it; how many there were."""
    rows, stuff = rows_of(folder / "yard_fences.json", tile), rows_of(folder / "yard_things.json", tile)
    for row in rows:
        fence(out, np.array(row["p"], float), np.array(row["q"], float), row["seed"], ground, boards, plain, bool(row.get("wire")))
    for t in stuff:
        if t["k"] == "wires":
            if WIRES:
                wires(out, t, ground, plain)
        elif t["k"] not in ("bush", "pole"):
            thing(out, t, ground, boards, plain)
    return len(rows) + len(stuff)


def bushes(folder: Path, tile: float, ground) -> list[dict]:  # noqa: ANN001
    """The yards' bushes, as the tile's trees are written, and the trees pipeline/aerial_trees.py read off the photo."""
    found = [(t, ground(t["x"], t["y"])) for t in rows_of(folder / "yard_things.json", tile) if t["k"] == "bush"]
    return [{"x": t["x"], "y": t["y"], "ground": z, "height": t["height"], "radius": t["radius"], "species": "hedge", "d_track": t["away"]} for t, z in found if z is not None] + rows_of(folder / "aerial_trees.json", tile)


def check() -> None:
    class Out:
        def __init__(self) -> None:
            self.co = []

        def add(self, co, uv, rgb) -> None:  # noqa: ANN001
            assert len(co) == len(uv) in (3, 4) and max(rgb) <= 255
            self.co.append(np.asarray(co, float))

    boards = plain = [(0.0, 0.0), (0.1, 0.0), (0.1, 0.1), (0.0, 0.1)]
    out, slope = Out(), lambda x, y: 0.1 * x
    fence(out, np.array([0.0, 0.0]), np.array([12.0, 0.0]), 3, slope, boards, plain)
    assert len(out.co) == 15, "five panels of two faces and a cap"
    normal = lambda c: np.cross(c[1] - c[0], c[2] - c[0])  # noqa: E731
    assert all(normal(c)[2] > 0 for c in out.co[2::3]), "the caps face up"
    assert all((normal(a) @ normal(b)) < 0 for a, b in zip(out.co[::3], out.co[1::3])), "a face on each side"
    assert all(abs(c[:2, 2] - 0.1 * c[:2, 0] + SINK_M).max() < 1e-9 for c in out.co[::3]), "its foot follows the ground"
    fence(out, np.array([0.0, 0.0]), np.array([5.0, 0.0]), 3, lambda x, y: None, boards, plain)
    assert len(out.co) == 15, "none where the ground is not drawn"
    looks = set()
    for seed in range(90):
        one = Out()
        fence(one, np.array([0.0, 0.0]), np.array([12.0, 0.0]), seed, lambda x, y: 0.0, boards, plain)
        looks.add((len(one.co), round(max(c[:, 2].max() for c in one.co), 1)))
    assert len(looks) > 8, "fences differ in height, age and kind"
    for kind in ("patio", "deck", "shed", "bins", "planter", "pile", "table", "trampoline"):
        one = Out()
        thing(one, {"k": kind, "seed": 5, "x": 3.0, "y": 4.0, "w": 2.4, "d": 2.0, "turn": 0.4}, slope, boards, plain)
        reach = max(np.hypot(c[:, 0] - 3, c[:, 1] - 4).max() for c in one.co)
        assert one.co and reach < 2.4 and min(c[:, 2].min() for c in one.co) > -0.2, kind
    lawn = Out()
    thing(lawn, {"k": "lawn", "seed": 1, "tris": [[[0, 0], [0, 4], [4, 0]]]}, slope, boards, plain)
    assert normal(lawn.co[0])[2] > 0 and abs(lawn.co[0][:, 2] - 0.1 * lawn.co[0][:, 0] - LIFT_M).max() < 1e-9, "a lawn faces up and follows the ground"
    span = Out()
    wires(span, {"a": {"x": 0.0, "y": 0.0, "height": 10.0}, "b": {"x": 40.0, "y": 0.0, "height": 10.0}}, lambda x, y: 0.0, plain)
    assert len(span.co) == 32 and 6.5 < min(c[:, 2].min() for c in span.co) and max(c[:, 2].max() for c in span.co) < 9.7, "the wires hang under the poles' tops and over the street"
    far = Out()
    wires(far, {"a": {"x": 0.0, "y": 0.0, "height": 10.0}, "b": {"x": 40.0, "y": 0.0, "height": 10.0}, "away": 80.0}, lambda x, y: 0.0, plain)
    assert abs(np.ptp(far.co[0][[0, 3], 2]) - 80 * SEEN_RAD) < 1e-9 < np.ptp(span.co[0][[0, 3], 2]) < 0.03, "far wires are drawn thicker"
    print("house_yards: ok")


if __name__ == "__main__":
    check()
