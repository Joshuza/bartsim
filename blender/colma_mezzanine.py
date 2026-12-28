"""What Colma's fare mezzanine has round its gates: the floor's bands, the columns under the high roofs, the lamps, the
coffers' second set of ribs, map cases and exit signs (build_station_colma.py).

Sources:
  [PHOTO]  Commons, data/reference/stations/colma: "Fare mezzanine at Colma station, March 2018" (grey concrete slabs, a dark
           tile band along the hall with another across it, pink tiles along the edges, red columns with cream ringed
           capitals, lamps end to end beside them) and "Fare gates at Colma station, March 2018" (pink tiles before the
           gates, the coffers about as long as they are wide).
  [GUESS]  where across the hall the dark band runs, the widths of the bands, and where the map cases and signs stand.

Self-check, no Blender needed: python3 blender/colma_mezzanine.py
"""
from __future__ import annotations

import colma_hall as W

DARK_L, DARK_S, DARK_WIDE = 12.4, (W.GATES[0] + W.GATES[1]) / 2, 0.6
EDGE_WIDE = 0.45  # the pink tiles along the edges
GATE_FIELD = 3.0  # and how far they reach before and behind a row of gates
COLUMN_SIDE = 0.75  # the lamps' line from the columns' middle
RIBS_ALONG = 5  # on each side of the gable's ridge
CASES = ((-5053.5, 10.6, -1), (-5017.5, 10.6, 1))  # s, l, and which way the map looks
JOINT = 3.0  # the slabs' size


def zone(s: float, l: float, ends: tuple[float, float], sides: tuple[float, float], ways: tuple[float, float], out: float) -> str:
    """Which floor lies at (s, l). out: where the way over our track ends."""
    if abs(s - DARK_S) < DARK_WIDE / 2 or (abs(l - DARK_L) < DARK_WIDE / 2 and l > sides[0]):
        return "dark"
    if any(abs(l - line) < GATE_FIELD for line in (W.EAST_LINE, W.WEST_LINE)) and ways[0] < s < ways[1]:
        return "pink"
    wing = l < sides[0]
    a, b = ways if wing else ends
    if min(s - a, b - s) < EDGE_WIDE or (not wing and (sides[1] - l < EDGE_WIDE or (l - sides[0] < EDGE_WIDE and not ways[0] < s < ways[1]))):
        return "pink"
    return "slab"


def floor_cells(ends: tuple[float, float], sides: tuple[float, float], ways: tuple[float, float], out: float) -> list[tuple[str, tuple[float, float], tuple[float, float]]]:
    """The floor cut into (zone, s, l) pieces that share their corners and cover it once."""
    ls = sorted({out, sides[0], sides[0] + EDGE_WIDE, DARK_L - DARK_WIDE / 2, DARK_L + DARK_WIDE / 2, sides[1] - EDGE_WIDE, sides[1],
                 *[x for line in (W.EAST_LINE, W.WEST_LINE) for x in (line - GATE_FIELD, line + GATE_FIELD) if out < x < sides[1]]})
    ss = sorted({*ends, *ways, *[e + d * EDGE_WIDE for pair in (ends, ways) for e, d in zip(pair, (1, -1))], DARK_S - DARK_WIDE / 2, DARK_S + DARK_WIDE / 2})
    cells = []
    for l0, l1 in zip(ls, ls[1:]):
        a, b = ways if l1 <= sides[0] else ends
        cells += [(zone((s0 + s1) / 2, (l0 + l1) / 2, ends, sides, ways, out), (s0, s1), (l0, l1)) for s0, s1 in zip(ss, ss[1:]) if a <= s0 and s1 <= b]
    return cells


def materials(tex):
    from types import SimpleNamespace

    import station_kit as K
    m = K.material
    return SimpleNamespace(slab=m("co_hall_slab", (1, 1, 1), 0.6, tex=tex / "hall_slab.jpg"), dark=m("co_hall_band", (1, 1, 1), 0.5, tex=tex / "hall_band.jpg"),
                           pink=m("co_hall_pink", (1, 1, 1), 0.6, tex=tex / "pavers.jpg"), boards=m("co_boards", (1, 1, 1), 0.6, tex=tex.parents[1] / "daly_city/tex_proc/boards.jpg"))


def floor(st, H, ends, sides, ways, out: float, u: float) -> None:
    import station_concourse as C
    tile = {"slab": (JOINT, JOINT), "dark": (1.2, 1.2), "pink": (2.0, 2.0)}
    for k, (kind, (a, b), (l0, l1)) in enumerate(floor_cells(ends, sides, ways, out)):
        C.sheet(st, f"mezz_floor_{k}", [(a, l0, u), (b, l0, u), (b, l1, u), (a, l1, u)], ((a + b) / 2, l0, u + 5), getattr(H, kind), tile[kind])


def upper_columns(rows: list[float], lines: tuple[float, ...]) -> list[tuple[float, float]]:
    """The columns that go on up from the mezzanine, without the one the west booth stands at."""
    return [(s, l) for s in rows for l in lines if not (W.BOOTH[0] - 0.7 < s < W.BOOTH[1] + 0.7 and abs(l - W.WEST_LINE) < 1.9)]


def coffer_ribs(st, M, gable: tuple[float, float], parts: list[tuple[tuple[float, float], float, float]]) -> None:
    """The ribs along the gable, a little shallower than those across. parts: (s from and to, the eaves, the ridge's underside)."""
    import station_kit as K
    ridge = sum(gable) / 2
    for p, ((s0, s1), low, high) in enumerate(parts):
        for side, edge in enumerate(gable):
            for j in range(1, RIBS_ALONG + 1):
                l = edge + (ridge - edge) * j / (RIBS_ALONG + 1)
                at = lambda x: low + (high - low) * abs(x - edge) / abs(ridge - edge)  # noqa: B023, E731
                K.prism(st, f"gable_{p}_along_{side}_{j}", [(l - 0.1, at(l - 0.1) - 0.27), (l + 0.1, at(l + 0.1) - 0.27), (l + 0.1, at(l + 0.1) + 0.02), (l - 0.1, at(l - 0.1) + 0.02)], (s0 + 0.03, s1 - 0.03), M.coffer)  # not flush with the gable's ends


def build(st, M, tex, *, ends, sides, ways, out: float, u: float, roof: float, rows: list[float], lines: tuple[float, ...], column, gable, parts) -> None:
    """ends, sides, ways, u: the deck, as colma_hall.build. roof: the high plates' underside. column(name, s, l, foot, top)."""
    import amber_boards
    import daly_city_fittings as F
    import station_down as D
    from types import SimpleNamespace
    H = materials(tex)
    floor(st, H, ends, sides, ways, out, u)
    for k, (s, l) in enumerate(upper_columns(rows, lines)):
        column(f"upper_column_{k}", s, l, u, roof)
    for k, (l, d) in enumerate(zip(lines, (-1, 1, -1, 1))):
        D.lamp_row(st, M, f"upper_lamps_{k}", (ends[0] + 1.0, ends[1] - 1.0), l + d * COLUMN_SIDE, roof, every=2.5)
    coffer_ribs(st, M, gable, parts)
    cased = SimpleNamespace(**{**vars(M), "rubber": M.trim, "boards": H.boards})
    for k, (s, l, face) in enumerate(CASES):
        F.map_case(st, cased, f"map_{k}", s, l, face, floor=u)
    for tag, line in (("east", W.EAST_LINE + 2.2), ("west", W.WEST_LINE - 2.2)):  # read on the way to the gates
        away = -1 if tag == "west" else 1
        amber_boards.board(st, M, f"gates_exit_{tag}", DARK_S, line, u + 2.75, {away: amber_boards.Face("up")}, along=True, hang=roof)


def self_check() -> None:
    ends, sides, ways, out = (-5072.0, -4996.0), (1.0, 25.0), (-5045.0, -5021.0), -7.0
    cells = floor_cells(ends, sides, ways, out)
    area = sum((b - a) * (d - c) for _, (a, b), (c, d) in cells)
    assert abs(area - (76 * 24 + 24 * 8)) < 1e-6, area  # the floor is covered once
    assert {k for k, _, _ in cells} == {"slab", "dark", "pink"}
    placed = upper_columns([-5040.0, -5031.0], (3.4, 7.2, 18.3, 20.0))
    assert (-5031.0, 20.0) not in placed and (-5040.0, 20.0) in placed
    print(f"colma_mezzanine: self-check passed, {len(cells)} floor pieces")


if __name__ == "__main__":
    self_check()
