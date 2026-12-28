"""What stands over San Bruno's street level: the hall's red steel roof and its windows, the three openings to the sky with
their parapets, and the corrugated canopies at both mouths of the hall. The hall's inside is in san_bruno_hall.py.

Sources:
  [LIDAR]   data/stations/signs_1215/san_bruno_cross_sections.png: the roof is an arch with its crown over the platform's middle, high
            over the Richmond-bound side and low over the other; a taller piece stands over the middle of the hall; the
            openings lie over the platform and the Millbrae-bound track, the street covers the other one.
  [PHOTO]   "BART-sanbruno.jpg" (from outside: both roofs, the glazed gable, the parapet of glass blocks round the opening),
            "Fare lobby June 2018" (double red columns, frosted panes over a red band over glass blocks), "San Bruno BART station
            interior" (coloured panes in the north gable), "South end ... June 2018" and "platform April 2017" (the canopies).
  [GUESS]   the spacing of the bars in the windows.

Self-check, no Blender needed: python3 blender/san_bruno_roof.py
"""
from __future__ import annotations

import math

import san_bruno_curves as V
import san_bruno_hall as W
import station_concourse as C
import station_kit as K

OPENINGS = ((-12049.0, W.arch(1)), (W.arch(11), W.arch(12)), (W.arch(14), W.arch(15)))  # [LIDAR] from the building on the street (san_bruno_south.py) to the hall, then one bay and one
COVE = (2.1, 1.0)  # [LIDAR] how far the opening widens over the Millbrae-bound track's wall, and how much it rises there
SKY_U, SKY_OUT = 17.8, (18.0, 10.0)  # the sheet of sky over each opening, how far it reaches past it along and across the track
LIP_U, PARAPET_U = 9.5, 11.4  # [LIDAR] the parapet's concrete foot and its top
CROWN_L = 5.8  # [LIDAR] the roofs' highest line
LOW, HIGH = (16.9, 0.0235, (0.2, 16.4)), (19.5, 0.0205, (-4.1, 15.4))  # [LIDAR] crown, how fast it falls, its eaves
SHEET = 0.15
PORCH = (-11967.0, -11936.0), (-7.2, W.HIGH_WALL_L)  # [LIDAR] toward Huntington Avenue the low roof goes on outside the hall, down to 13.2 m
HIGH_OUT = (0.9, 0.22)  # [LIDAR, sb_overhang.py] how far the taller roof reaches past the middle part's south and north end; the real north wall stands about a metre further in than ours
ROOF_OUT = (2.0, 2.8)  # [LIDAR] how far the roof reaches past the south and the north end wall
TRUSS_EVERY, TRUSS_AT = W.BAY / 3, W.arch(4) - 0.83  # [PHOTO 2026, camera solved] a truss on every pair of columns, 3.556 m apart, and where one stands
END_GLASS, END_TRUSS, EDGE_STRIP = 1.34, 0.2, 0.33  # [PHOTO street, camera solved] an end wall's glass stops this far under the roof, its truss fills the gap this far out, and the grey strip round the roof's end is this high
PANELS, DEEP, TWIN = 18, 1.0, 0.23  # [PHOTO 2026] the zigzag's strokes from wall to wall, the lower chord under the upper one, the upper chord's two pipes
WINDOW = ((0.0, 1.05, "fascia"), (1.05, 2.56, "blocks"), (2.56, 3.0, "fascia"), (3.0, 3.42, "red_band"))  # [PHOTO 2026] over the floor: sill, glass blocks, concrete, red panes; frosted panes above
PORTAL_U, PORTAL_HALF, SLIT = (W.PORTAL_FOOT, 15.9), W.PORTAL_HALF, 1.0  # [PHOTO 2018, the interior] the white beam at both ends of the taller middle part, half its width, and the glass left over the panel on it
LONG_BEAM, LONG_BEAM_U, COLUMN = (12.1, 12.8), (W.PORTAL_FOOT, 14.8), 0.47  # [PHOTO, the interior] the white beam along the middle part on its round columns, their radius
PIER_L = 3.5  # [PHOTO 2026, gates] the portals' striped end reaches this far in from the Huntington Avenue side
PANES, BLOCKS = (1.86, 1.82), (1.2, 1.2)  # how much wall their pictures cover, proc_san_bruno.py
EAST_STRIPES = (12.0, 16.2)  # [PHOTO, the interior] the striped wall over the gates toward Huntington Avenue
EAST_TOP = 17.75  # [PHOTO gates] the metal over those stripes ends where the trusses' lower chords come down on it; over it one sees the roof go on
RAIL_TOP = W.FLOOR_U + 4.1  # the lamp rail on the long curved wall, san_bruno_inside.py
CANOPY_OUT = 4.3  # [LIDAR, PHOTO 2017, 2018] from the end wall to the canopy's lip
CANOPY_WALL, CANOPY_LIP = (8.2, 4.9, 7.15), (6.6, 4.7, 5.08)  # [PHOTO 2018] half its width, its sides' height and its crown's, at the end wall and at the lip


def steel(st: K.Station, name: str, points: list[tuple[float, float, float]], radius: float, mat) -> None:
    """A red pipe without a light picture: hundreds of thin ones take the room of whole walls in it."""
    K.pipe(st, name, points, radius, mat)["crisp"] = 1


def from_outside(M, mat):
    """Glass as the street sees it: without the daylight behind it."""
    return M.panes_out if mat is M.panes else M.blocks_out if mat is M.blocks else mat


def height(which: tuple, l: float) -> float:
    crown, fall, _ = which
    return crown - fall * (l - CROWN_L) ** 2


def arch(which: tuple, l: tuple[float, float] | None = None, n: int = 14) -> list[tuple[float, float]]:
    a, b = l or which[2]
    at = [round(a + (b - a) * k / n, 3) for k in range(n + 1)]
    return [(x, round(height(which, x), 3)) for x in at]  # whole millimetres: K.sweep finds its points again by their rounded place


def opening(st: K.Station, M, L, k: int, s: tuple[float, float]) -> None:
    """One opening to the sky: the street deck's edge at one side, the sloped cove over the far wall at the other, parapets
    all round and the sky itself, because the simulator counts this stretch as tunnel and draws none."""
    (x0, x1), left = s, L.wall_l + COVE[0]
    inner = x0 + 0.005, x1 - 0.005  # the concrete ends just behind the blue parapet, or the two flicker
    K.box(st, f"open_{k}_deck", s, (L.wall_r, W.DECK_EDGE), (W.DECK_UNDER, W.FLOOR_U), M.fascia, (3.0, 3.0))
    K.box(st, f"open_{k}_lip", inner, (W.DECK_EDGE - 0.3, W.DECK_EDGE), (W.FLOOR_U, LIP_U), M.fascia, (3.0, 3.0))
    K.sweep(st, f"open_{k}_cove", [(L.wall_l, W.FLOOR_U), (left, W.FLOOR_U + COVE[1])], x0, x1, M.fascia, (L.mid, 30.0), tile=(3.0, 3.0))
    K.box(st, f"open_{k}_foot", inner, (left, left + 0.25), (W.FLOOR_U, LIP_U + 0.1), M.fascia, (3.0, 3.0))
    for j, x in enumerate(s):
        if min(abs(x - h) for h in W.HALL) < 0.1:
            continue  # the hall's gable stands here
        # under the pavement: any higher and it shows as a black strip before the blue wall's foot
        K.box(st, f"open_{k}_end_{j}", (x - 0.15, x + 0.15), (W.DECK_EDGE, L.wall_l), (W.DECK_UNDER, W.FLOOR_U + 0.05), M.fascia, (3.0, 3.0))
    # above the hall's roof, so that roof and gable show against it, and wide enough for a look up from the far edge of the platform
    u, ends = SKY_U + 0.1 * k, (x0 - SKY_OUT[0], x1 + SKY_OUT[0])  # over the hall too: it is only seen from below
    K.sweep(st, f"open_{k}_sky", [(W.DECK_EDGE - SKY_OUT[1], u), (left + SKY_OUT[1], u)], *ends, M.sky, (L.mid, 0.0), crisp=True)


def shed(st: K.Station, M, name: str, which: tuple, s: tuple[float, float], l: tuple[float, float] | None = None, bare: bool = False, walls: tuple[float, float] | None = None) -> None:
    """A stretch of arched roof and, unless it is bare, its trusses: [PHOTO] two red chords with a zigzag between them.
    walls: where the trusses begin and end, if the roof reaches past its end walls."""
    under, look = arch(which, l), (CROWN_L, W.FLOOR_U)
    K.sweep(st, f"{name}_under", under, *s, M.hall_roof, look, tile=(1.0, 1.0))
    K.sweep(st, f"{name}_out", [(l, u + SHEET) for l, u in under], *s, M.hall_roof, (CROWN_L, 80.0), crisp=True)
    if not bare:
        trusses(st, M, name, which, columns(walls or s), (max(which[2][0], W.WING_L if which is HIGH else W.WALLS[0]), LONG_BEAM[0] if which is HIGH else W.WALLS[1]))


def columns(s: tuple[float, float]) -> list[float]:
    """Where the pairs of red columns and the trusses on them stand between two walls."""
    first = math.ceil((s[0] + 0.5 - TRUSS_AT) / TRUSS_EVERY)
    return [TRUSS_AT + k * TRUSS_EVERY for k in range(first, first + 60) if TRUSS_AT + k * TRUSS_EVERY < s[1] - 0.5]


def trusses(st: K.Station, M, name: str, which: tuple, places: list[float], l: tuple[float, float], paint=None) -> None:
    """[PHOTO 2026] an upper chord of two pipes, a lower one a metre under it, and a zigzag of thinner pipes between them."""
    n = max(2, 2 * round(PANELS * (l[1] - l[0]) / (W.WALLS[1] - W.WALLS[0]) / 2))
    top = [(a, u - 0.12) for a, u in arch(which, l, n)]
    low = [(a, u - DEEP) for a, u in top]
    paint = paint or M.red
    for k, at in enumerate(places):
        for j in (-TWIN / 2, TWIN / 2):
            steel(st, f"{name}_truss_{k}_top_{j > 0}", [(st.x(at + j), a, u) for a, u in top], 0.075, paint)
        steel(st, f"{name}_truss_{k}_low", [(st.x(at), a, u) for a, u in low], 0.085, paint)
        steel(st, f"{name}_truss_{k}_web", [(st.x(at), *(low[j] if j % 2 == 0 else top[j])) for j in range(n + 1)], 0.05, paint)


def entrance_trusses(st: K.Station, M, s: tuple[float, float]) -> None:
    """[PHOTO gates] the short trusses between the long beam and the lamp rail: the lower chord bends up to the beam's top at one end
    and stands on the rail with a small triangle at the other, where the upper chord goes on to the windows."""
    beam, edge = LONG_BEAM[1], W.WALLS[1] - 0.1
    top = lambda l: (l, height(LOW, l) - 0.12)  # noqa: E731
    low = lambda l: (l, height(LOW, l) - 0.12 - DEEP)  # noqa: E731
    for k, at in enumerate(columns(s)):
        bend, rail = beam + 0.5, V.wall(at) - 0.05
        def run(tag: str, points: list[tuple[float, float]], radius: float, along: float = 0.0) -> None:
            steel(st, f"entrance_truss_{k}_{tag}", [(st.x(at + along), l, u) for l, u in points], radius, M.red)
        for j in (-TWIN / 2, TWIN / 2):
            run(f"top_{j > 0}", [top(beam + (edge - beam) * i / 4) for i in range(5)], 0.075, j)
        run("low", [top(beam), low(bend), low((bend + rail) / 2), low(rail)], 0.085)
        run("web", [low(bend), top((bend + rail) / 2), low(rail), top(min(rail + 0.8, edge))], 0.05)
        run("foot", [low(rail - 0.6), (rail, RAIL_TOP), low(rail)], 0.06)


def window_wall(st: K.Station, M, name: str, s: tuple[float, float], l: float, inward: int, top: float) -> None:
    """[PHOTO 2026] a concrete sill, glass blocks, concrete, a band of red panes, frosted panes up to the roof, and pairs of red columns before them.
    [PHOTO street] From outside the beams under and over the blocks are grey-blue and the panes start right on them; the red is only seen from the hall."""
    F = W.FLOOR_U
    for part, (u0, u1), mat in [(str(k), (F + a, F + b), getattr(M, m)) for k, (a, b, m) in enumerate(WINDOW)] + [("panes", (F + WINDOW[-1][1], top), M.panes)]:
        glass = mat is not M.fascia
        for way, to in (("in", inward), ("out", -inward)):
            paint, beam = mat, way == "out" and mat is M.fascia
            if way == "out":
                paint = M.parapet_blue if beam else M.panes_out if mat is M.red_band else from_outside(M, mat)
            tile = PANES if mat in (M.panes, M.red_band) else BLOCKS if glass else (3.0, 3.0)
            K.sweep(st, f"{name}_{part}_{way}", [(l + to * (0.02 if glass else 0.09), u0), (l + to * (0.02 if glass else 0.09), u1)], *s, paint, (l + to * 40.0, (u0 + u1) / 2), tile=tile, s_origin=s[0], v_origin=0.0, crisp=glass or beam)
        if not glass:
            K.sweep(st, f"{name}_{part}_ledge", [(l - 0.09, u1), (l + 0.09, u1)], *s, M.fascia, (l, 90.0), tile=(3.0, 3.0))
    at = columns(s)
    sill, (b0, b1) = F + WINDOW[0][1], (F + WINDOW[1][0], F + WINDOW[1][1])
    out = lambda a, b: tuple(sorted((l + inward * a, l + inward * b)))  # noqa: E731
    for k, x in enumerate(at):
        K.box(st, f"{name}_mullion_{k}", (x + TRUSS_EVERY / 2 - 0.05, x + TRUSS_EVERY / 2 + 0.05), out(-0.05, 0.07), (b0, b1), M.parapet_frame, crisp=True, drop="z- z+")
        K.box(st, f"{name}_foot_{k}", (x - 0.34, x + 0.34), out(0.09, 0.42), (sill - 0.15, sill + 0.06), M.red, crisp=True)
        for j in (-0.16, 0.16):
            K.cylinder(st, f"{name}_column_{k}_{j > 0}", x + j, l + inward * 0.25, (sill, top - 0.15), 0.11, M.red, 10, crisp=True)
        if round((x - TRUSS_AT) / TRUSS_EVERY) % 3 == 0:  # [PHOTO 2026] from the foot of every third pair a brace to the heads of both its neighbours
            for j, y in enumerate((x - TRUSS_EVERY, x + TRUSS_EVERY)):
                if s[0] < y < s[1]:
                    steel(st, f"{name}_brace_{k}_{j}", [(st.x(x), l + inward * 0.30, sill + 0.1), (st.x(y), l + inward * 0.30, top - 1.1)], 0.085, M.red)


def gable(st: K.Station, M, name: str, s: float, way: int, which: tuple, l: tuple[float, float], foot, outside=None, under: float = 0.0) -> None:
    """A glazed end wall at s, way: the direction of outside. foot: the height it starts from, at each l. under: how far below the
    roof the glass stops; a light bar closes it there and the place above it is open for a truss."""
    top = [(a, u - under) for a, u in arch(which, l)]
    outline = [(s, a, foot(a)) for a, _ in top] + [(s, a, u) for a, u in top[::-1]]
    for tag, to in (("in", -way), ("out", way)):
        C.sheet(st, f"{name}_{tag}", [(x + to * 0.03, a, u) for x, a, u in outline], (s + to * 50.0, CROWN_L, 12.0), (outside or M.panes_out) if tag == "out" else M.panes, PANES, crisp=True)
    for k in range(1, int((l[1] - l[0]) / 1.6)):
        a = l[0] + 1.6 * k
        for tag, to in (("in", -way), ("out", way)):
            K.box(st, f"{name}_bar_{k}_{tag}", tuple(sorted((s, s + to * 0.07))), (a - 0.07, a + 0.07), (foot(a), height(which, a) - under), M.hall_panel, crisp=True, drop=f"z- z+ x{'-' if to > 0 else '+'}")
    if under:
        steel(st, f"{name}_bar_top", [(st.x(s), a, u) for a, u in top], 0.075, M.hall_panel)
        gap = [(s + way * 0.05, a, u) for a, u in top] + [(s + way * 0.05, a, u + under - 0.02) for a, u in top[::-1]]
        C.sheet(st, f"{name}_gap", gap, (s + way * 50.0, CROWN_L, 12.0), M.dark_pane, (1.0, 1.0), crisp=True)  # [PHOTO street] dark behind the truss; one side only, so from the hall it stays open
    else:
        steel(st, f"{name}_edge", [(st.x(s + way * 0.1), a, u - 0.1) for a, u in top], 0.10, M.red)


def edge_strip(st: K.Station, M, name: str, s: float, way: int, which: tuple = LOW) -> None:
    """[PHOTO street] the grey-blue strip round the end of a roof; it also closes the end of the sheet."""
    line = arch(which, n=28)
    for (a, u), (b, v) in zip(line, line[1:]):
        top, foot = SHEET + 0.03, SHEET + 0.03 - EDGE_STRIP
        for tag, to in (("out", way), ("in", -way)):
            x = s + way * 0.02 + to * 0.02
            C.sheet(st, f"{name}_{tag}_{a:.1f}", [(x, a, u + foot), (x, b, v + foot), (x, b, v + top), (x, a, u + top)], (s + to * 50.0, CROWN_L, 12.0), M.roof_edge, (1.0, 1.0), crisp=True)


def middle(st: K.Station, M) -> None:
    """[PHOTO 2018, the interior] what carries the taller middle part: a white beam along it on round columns, a white portal at each end
    with a panel up to a slit of glass under the roof, and a striped wall over the gates on the east side."""
    (m0, m1), west = W.MIDDLE, W.WALLS[1]
    K.long_box(st, "long_beam", (m0, m1), LONG_BEAM, LONG_BEAM_U, M.hall_panel, (3.0, 1.0))
    for k, (s, way) in enumerate(((m0, -1), (m1, 1))):
        K.box(st, f"portal_{k}", (s - PORTAL_HALF, s + PORTAL_HALF), (PIER_L, LONG_BEAM[1]), PORTAL_U, M.hall_panel, (2.4, 1.2))
        under = [(l, min(PORTAL_U[1], u - 0.1)) for l, u in arch(LOW, (LONG_BEAM[1], west), 4)]  # past the long beam it stays under the lower roof
        K.prism(st, f"portal_{k}_west", [(LONG_BEAM[1], PORTAL_U[0]), (west, PORTAL_U[0]), *under[::-1]], (s - PORTAL_HALF, s + PORTAL_HALF), M.hall_panel, drop_top=False, tile=(2.4, 1.2))
        pier(st, M, k, s)
        K.cylinder(st, f"portal_column_{k}", s, sum(LONG_BEAM) / 2, (W.FLOOR_U, PORTAL_U[0]), COLUMN, M.hall_panel, 24)
        top = [(l, u - SLIT) for l, u in arch(HIGH, (W.WING_L, LONG_BEAM[1]))]
        foot = lambda _l: PORTAL_U[1]  # noqa: E731
        outline = [(s, l, foot(l)) for l, _ in top] + [(s, l, u) for l, u in top[::-1]]
        for tag, to in (("in", -way), ("out", way)):
            C.sheet(st, f"portal_panel_{k}_{tag}", [(x + to * 0.03, l, u) for x, l, u in outline], (s + to * 50.0, CROWN_L, 12.0), M.parapet_white if tag == "out" else M.rib_panel, (1.0, 1.0), crisp=tag == "out")  # [PHOTO street] flat pale panels outside
        gable(st, M, f"portal_slit_{k}", s, way, HIGH, (W.WING_L, LONG_BEAM[1]), lambda l: height(HIGH, l) - SLIT, M.dark_pane)  # [PHOTO street] a dark slot from outside
    K.long_box(st, "east_metal", (m0, m1), (W.HIGH_WALL_L - 0.09, W.HIGH_WALL_L + 0.09), (EAST_STRIPES[1], EAST_TOP), M.curb_steel, (2.4, 1.2))
    (u0, u1), n = EAST_STRIPES, 7
    for k in range(n):
        band = (u0 + (u1 - u0) * k / n, u0 + (u1 - u0) * (k + 1) / n)
        K.long_box(st, f"east_stripe_{k}", (m0, m1), (W.HIGH_WALL_L - 0.1, W.HIGH_WALL_L + 0.1), band, M.tile_white if k % 2 else M.tile_blue, (2.0, 2.0))
        K.sweep(st, f"middle_east_{k}_out", [(W.HIGH_WALL_L - 0.12, v) for v in band], m0, m1, M.band_silver if k % 2 else M.band_grey, (-50.0, band[0]), crisp=True)
    K.sweep(st, "middle_metal_out", [(W.HIGH_WALL_L - 0.12, v) for v in (u1, EAST_TOP)], m0, m1, M.band_silver, (-50.0, u1), crisp=True)
    side, beam = sum(LONG_BEAM) / 2, LONG_BEAM_U[1]
    for part, l, (a, b), mat in (("step", side, (beam, height(HIGH, side)), M.rib_panel), ("eave", west, (W.FLOOR_U + W.V_TOP, height(LOW, west)), M.panes)):
        for way, to in (("in", -1 if l > CROWN_L else 1), ("out", 1 if l > CROWN_L else -1)):  # the step between the two roofs, and the glass over the entrance
            K.sweep(st, f"middle_{part}_{way}", [(l + to * 0.02, a), (l + to * 0.02, b)], m0, m1, from_outside(M, mat) if way == "out" else mat, (l + to * 40.0, (a + b) / 2), tile=PANES if mat is M.panes else (1.0, 1.0), crisp=mat is M.panes or way == "out")


def pier(st: K.Station, M, k: int, s: float) -> None:
    """[PHOTO 2026, gates] the striped end of a portal, from the floor to the top of its beam."""
    n, top = 14, PORTAL_U[1]
    for j in range(n):
        u = tuple(W.FLOOR_U + (top - W.FLOOR_U) * (j + i) / n for i in (0, 1))
        K.box(st, f"pier_{k}_{j}", (s - PORTAL_HALF - 0.02, s + PORTAL_HALF + 0.02), (W.HIGH_WALL_L, PIER_L), u, M.tile_white if j % 2 else M.tile_blue, (2.4, 1.0), drop="z- z+")


def canopy(st: K.Station, M, L, name: str, s: float, way: int) -> None:
    """[PHOTO 2017, 2018] the corrugated roof over the hall's mouth: it slopes down from the end wall and gets flatter and narrower
    toward its lip, and a thin pipe leads the rain from each corner of the lip back to the wall."""
    rows, across = 6, 16
    face = W.ARCH_T / 2 - 0.05
    line = lambda t: [a + (b - a) * t for a, b in zip(CANOPY_WALL, CANOPY_LIP)]  # noqa: E731
    at = lambda t: s + way * (face + (CANOPY_OUT - face) * t)  # noqa: E731
    def row(t: float) -> list[tuple[float, float, float]]:
        half, side, crown = line(t)
        return [(at(t), L.mid + half * (2 * j / across - 1), side + (crown - side) * math.sin(math.pi * j / across)) for j in range(across + 1)]
    grid = [row(i / rows) for i in range(rows + 1)]
    for i, (near, far) in enumerate(zip(grid, grid[1:])):
        for j in range(across):
            C.sheet(st, f"{name}_{i}_{j}", [near[j], near[j + 1], far[j + 1], far[j]], (at(0.5), L.mid, 0.0), M.canopy)
    K.pipe(st, f"{name}_lip", [(st.x(x), l, u) for x, l, u in grid[-1]], 0.09, M.post)
    for i in range(0, rows, 2):
        K.pipe(st, f"{name}_rib_{i}", [(st.x(x), l, u - 0.05) for x, l, u in grid[i][::2]], 0.05, M.post)
    for k, (j, wall) in enumerate(((0, L.wall_r + 0.12), (across, L.wall_l - 0.12))):
        _, l, u = grid[-1][j]
        K.pipe(st, f"{name}_pipe_{k}", [(st.x(at(1.0)), l, u - 0.05), (st.x(s + way * 0.7), wall, u - 0.35), (st.x(s + way * 0.7), wall, 0.6)], 0.05, M.post)


def build(st: K.Station, M, L) -> None:
    (s0, s1), (m0, m1) = W.HALL, W.MIDDLE
    for k, s in enumerate(OPENINGS):
        opening(st, M, L, k, s)
    for name, which, s in (("roof_south", LOW, (s0 - ROOF_OUT[0], m0)), ("roof_middle", HIGH, (m0 - HIGH_OUT[0], m1 + HIGH_OUT[1])), ("roof_north", LOW, (m1, s1 + ROOF_OUT[1]))):
        shed(st, M, name, which, s, walls=W.MIDDLE if which is HIGH else None)
    shed(st, M, "roof_entrance", LOW, (m0, m1), (sum(LONG_BEAM) / 2, LOW[2][1]), bare=True)  # [PHOTO gates] the low roof goes on beside the taller one
    entrance_trusses(st, M, (m0, m1))
    east, west = W.WALLS
    for name, s, l, which in (("south", (s0, m0), east, LOW), ("north", (m1, s1), east, LOW)):
        window_wall(st, M, f"windows_east_{name}", s, l, 1, height(which, l))
    for name, s, which in (("south", (s0, m0), LOW), ("north", (m1, s1), LOW)):
        window_wall(st, M, f"windows_west_{name}", s, west, -1, height(which, west))
    gable(st, M, "gable_south", s0, -1, LOW, W.WALLS, lambda _l: W.FLOOR_U, under=END_GLASS)
    gable(st, M, "gable_north", s1, 1, LOW, W.WALLS, lambda _l: W.FLOOR_U, M.panes_shade, END_GLASS)
    trusses(st, M, "eaves_south", LOW, [s0 - END_TRUSS], W.WALLS)
    trusses(st, M, "eaves_north", LOW, [s1 + END_TRUSS], W.WALLS, M.eaves_dark)  # [PHOTO street] between the glass and the roof; dark as in the 2018 photo
    edge_strip(st, M, "edge_south", s0 - ROOF_OUT[0], -1)
    edge_strip(st, M, "edge_north", s1 + ROOF_OUT[1], 1)
    edge_strip(st, M, "edge_high_south", m0 - HIGH_OUT[0], -1, HIGH)
    edge_strip(st, M, "edge_high_north", m1 + HIGH_OUT[1], 1, HIGH)
    for name, s, way, paint in (("south", s0, -1, M.red), ("north", s1, 1, M.red_shade)):  # [PHOTO, the street, 2018] red columns at both corners, two with a zigzag on the entrance's side
        a, b = west - 1.2, west - 0.1
        for j, l in enumerate((east + 0.1, a, b)):
            steel(st, f"corner_{name}_{j}", [(st.x(s + way * 0.16), l, W.FLOOR_U), (st.x(s + way * 0.16), l, height(LOW, l) - 0.1)], 0.10, paint)
        steel(st, f"corner_{name}_web", [(st.x(s + way * 0.16), b if j % 2 else a, W.FLOOR_U + 0.3 + 0.62 * j) for j in range(9)], 0.05, paint)
    middle(st, M)
    K.sweep(st, "porch_under", arch(LOW, PORCH[1]), *PORCH[0], M.hall_roof, (CROWN_L, W.FLOOR_U), crisp=True)
    K.sweep(st, "porch_out", [(l, u + SHEET) for l, u in arch(LOW, PORCH[1])], *PORCH[0], M.hall_roof, (CROWN_L, 80.0), crisp=True)
    canopy(st, M, L, "canopy_south", s0, -1)
    canopy(st, M, L, "canopy_north", s1, 1)


def bake_lamps(st: K.Station, M, L) -> None:
    """The daylight that the windows give the hall, as broad lamps: one row shines down, one up at the roof.
    [PHOTO 2026] the roof's underside is two to three times as light as the floor below it, and a lamp that only shines down leaves it dark.
    The upper row starts above the long beam's foot, so that the beam's underside stays darker than the roof."""
    s0, s1 = W.HALL
    n = 8
    for k in range(n):
        K.bake_lamp(st, f"L_hall_{k}", "AREA", (st.x(s0 + (s1 - s0) * (k + 0.5) / n), 9.0, 14.5), 1300.0, (0.92, 0.96, 1.0), shape="RECTANGLE", size=12.0, size_y=10.0)
        up = K.bake_lamp(st, f"L_hall_up_{k}", "AREA", (st.x(s0 + (s1 - s0) * (k + 0.5) / n), 7.7, LONG_BEAM_U[0] + 0.1), 800.0, (0.92, 0.96, 1.0), shape="RECTANGLE", size=12.0, size_y=13.0)
        up.rotation_euler.x = math.pi


def self_check() -> None:
    assert abs(height(LOW, 0.2) - 16.2) < 0.2 and abs(height(LOW, 16.4) - 14.2) < 0.2 and abs(height(LOW, 13.7) - 15.5) < 0.2  # [LIDAR]
    assert abs(height(HIGH, -3.8) - 17.6) < 0.2 and abs(height(HIGH, 14.2) - 17.9) < 0.2  # [LIDAR]
    assert all(height(LOW, l) < height(HIGH, l) for l in W.WALLS)
    assert all(a[1] <= b[0] for a, b in zip(OPENINGS, OPENINGS[1:])) and W.DECK_EDGE > 1.66
    assert 0.12 + DEEP + 0.085 < END_GLASS - 0.075, "the end wall's truss hangs before its glass"
    print("san_bruno_roof: self-check passed")


if __name__ == "__main__":
    self_check()
