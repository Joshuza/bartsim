"""Balboa Park's mezzanine as the photos show it: deep concrete beams with skylights between them, tall windows on
the street side, a low panelled wall with doors and maps on the other, picket railings round the ways down, hanging
lamps, bicycle racks and concrete bins. Called by balboa_concourse.py and balboa_climbs.py.

[PHOTO 2017] Paid mezzanine area, September 2017 (looking south from stair 2), [PHOTO 2018] Fare mezzanine and Fare
mezzanine with skylights, March 2018, [PHOTO 2026] Concourse north, October 2026 (looking north from escalator 1): all
Wikimedia Commons, in data/reference/stations/balboa_park. Heights are read off the 2.65 m panelled wall and the people.
Frame and measurements as in balboa_dims.py. Self-check, no Blender needed: python3 blender/balboa_hall.py
"""
from __future__ import annotations

import numpy as np

import balboa_dims as B
from balboa_dims import CENTRE, CONCOURSE, DECK_TOP, HALL_END, LOW_FROM, TOP_BACK, UPPER

FAR = 2 * CENTRE - UPPER
CEILING = B.DECK_UNDER  # over the southern part, which has no skylights [PHOTO 2018]
NORTH = 366.0  # [PHOTO 2017, 2018] the skylights and windows begin at the fare gates [PLAN s 364.5]
BAYS = 6  # [PHOTO 2017, 2026] a deep beam at every second pale band of the floor, 9.8 m
EDGES = np.linspace(NORTH, HALL_END - 0.4, BAYS + 1)
BEAM_WIDE, BEAM_UNDER = 0.5, 11.0  # [PHOTO 2017] 3.5 m over the floor
SIDE_CEILING = 11.55  # the metal ceiling beside the wells
WELL_FOOT, WELL_HEAD = (1.40, 11.10), (2.25, DECK_TOP + 0.02)  # [PHOTO 2017] the wells' sides lean in towards the glass
WELL_LIP = 0.30
GLASS_RIDGE = 13.95
RIBS = 5  # [PHOTO 2017] concrete ribs across each skylight
SLATS = 4  # white bars under each slope of the glass
SILL, HEAD, TRANSOM = CONCOURSE + 0.35, 10.70, CONCOURSE + 2.15  # [PHOTO 2026]
PIER = 0.15  # a window pier stands this much wider than its beam on both sides
PANES = 3
BAR_PITCH = 0.18  # [PHOTO 2017] the white upright bars before the windows
PANEL_L, PANEL_S, PANEL_TOP = 8.60, (352.0, 404.0), CONCOURSE + 2.65  # [PHOTO 2017, 2018]
PANEL_DOORS = (356.5, 379.0, 390.0)
KERB, RAIL_HIGH, PICKET = 0.15, 1.10, 0.14  # [PHOTO 2017, 2026] the railings' concrete kerb, height and spacing
SOUTH_BEAMS = np.arange(LOW_FROM + 2.4, NORTH - 1.5, 2.4)  # [PHOTO 2018, Fare mezzanine] close beams over the southern part
BINS = ((371.0, 0.9), (392.5, 1.4), (411.8, 2.4))  # [PHOTO 2017, 2026]; the exact places a [GUESS]
RACKS = (377.0, 27, 1.0)  # [PHOTO 2017, 2026] first hoop, how many, pitch
RACK_L = -0.95


def piers() -> list[tuple[float, float]]:
    """Where the wall stands between the windows, s from and to."""
    return [(max(s - PIER, NORTH - PIER), min(s + BEAM_WIDE + PIER, HALL_END)) for s in EDGES]


def bays() -> list[tuple[float, float]]:
    """The clear stretches between the deep beams."""
    return [(a + BEAM_WIDE, b) for a, b in zip(EDGES, EDGES[1:])]


def roof(st, M) -> None:
    """Beams, wells, ribs and glass, and the close beams of the southern part."""
    import station_concourse as C
    import station_kit as K
    both = lambda o: K.mirrored(st, o)  # noqa: E731
    for k, s in enumerate(SOUTH_BEAMS):
        K.box(st, f"hall_south_beam_{k}", (s, s + 0.3), (UPPER, FAR), (CEILING - 0.62, CEILING), M.concrete, B.CONCRETE_TILE, drop="z+")
    both(K.sweep(st, "hall_ceiling", [(UPPER, CEILING), (CENTRE, CEILING)], LOW_FROM, NORTH, M.cast, (CENTRE, 0.0), tile=B.CAST_TILE))
    for k, s in enumerate(EDGES[:-1]):
        K.box(st, f"hall_beam_{k}", (s, s + BEAM_WIDE), (UPPER, FAR), (BEAM_UNDER, DECK_TOP - 0.02), M.concrete, B.CONCRETE_TILE)
    (foot, low), (head, top) = WELL_FOOT, WELL_HEAD
    lip = foot - WELL_LIP
    for k, (a, b) in enumerate(bays()):
        both(K.sweep(st, f"hall_side_ceiling_{k}", [(UPPER, SIDE_CEILING), (lip, SIDE_CEILING)], a, b, M.housing, (0.0, 0.0)))
        both(K.sweep(st, f"hall_well_back_{k}", [(lip, SIDE_CEILING), (lip, low)], a, b, M.concrete, (UPPER, low), tile=B.CONCRETE_TILE))
        both(K.sweep(st, f"hall_well_{k}", [(lip, low), (foot, low), (head, top)], a, b, M.concrete, (CENTRE, 0.0), tile=B.CONCRETE_TILE))
        for j, s in enumerate(np.linspace(a, b, RIBS + 2)[1:-1]):
            K.box(st, f"hall_rib_{k}_{j}", (s - 0.09, s + 0.09), (head - 0.25, 2 * CENTRE - head + 0.25), (12.75, 13.12), M.concrete, B.CONCRETE_TILE)
        K.box(st, f"hall_ridge_{k}", (a, b), (CENTRE - 0.16, CENTRE + 0.16), (12.71, 13.20), M.concrete, B.CONCRETE_TILE, drop="x- x+")
        for side, l in enumerate((head, 2 * CENTRE - head)):
            C.sheet(st, f"hall_skylight_{k}_{side}", [(a - BEAM_WIDE, l, top), (b, l, top), (b, CENTRE, GLASS_RIDGE), (a - BEAM_WIDE, CENTRE, GLASS_RIDGE)],
                    ((a + b) / 2, CENTRE, 40.0), M.skylight, crisp=True)
            for j in range(SLATS):
                t = (j + 0.5) / SLATS
                x, u = l + (CENTRE - l) * t, top + (GLASS_RIDGE - top) * t
                K.box(st, f"hall_slat_{k}_{side}_{j}", (a, b), (x - 0.03, x + 0.03), (u - 0.12, u - 0.04), M.paint, drop="x- x+")
    for tag, s, out in (("south", NORTH, -1), ("north", EDGES[-1], 1)):  # the glass house's two ends
        C.sheet(st, f"hall_glass_end_{tag}", [(s, head, top), (s, 2 * CENTRE - head, top), (s, CENTRE, GLASS_RIDGE)], (s + 30 * out, CENTRE, 13.5), M.skylight, crisp=True)


def walls(st, M) -> None:
    """The two long walls: windows and piers to the street from the gates on, plain concrete elsewhere."""
    import station_concourse as C
    import station_kit as K
    wall = lambda name, l, u, a, b: K.sweep(st, name, [(l, u[0]), (l, u[1])], a, b, M.concrete, (CENTRE, 9.0), tile=B.CONCRETE_TILE)  # noqa: E731
    wall("hall_wall_far", FAR, (CONCOURSE, CEILING), LOW_FROM, HALL_END)
    wall("hall_wall_near", UPPER, (CONCOURSE, CEILING), LOW_FROM, NORTH)
    wall("hall_wall_low", UPPER, (CONCOURSE, SILL - 0.10), NORTH, HALL_END)
    wall("hall_wall_high", UPPER, (HEAD + 0.10, SIDE_CEILING), NORTH, HALL_END)
    back = TOP_BACK + 0.02
    stand = piers()
    for k, s in enumerate(stand):
        K.box(st, f"hall_pier_{k}", s, (back, UPPER + 0.35), (CONCOURSE, BEAM_UNDER + 0.02), M.cast, B.CAST_TILE, drop="z- z+ y-")
    for k, ((_, a), (b, _)) in enumerate(zip(stand, stand[1:])):
        K.box(st, f"hall_sill_{k}", (a, b), (back, UPPER + 0.03), (SILL - 0.10, SILL), M.cast, B.CAST_TILE, drop="x- x+ y-")
        K.box(st, f"hall_head_{k}", (a, b), (back, UPPER + 0.03), (HEAD, HEAD + 0.10), M.cast, B.CAST_TILE, drop="x- x+ y-")
        l = UPPER - 0.50
        C.sheet(st, f"hall_window_{k}", [(a, l, SILL), (b, l, SILL), (b, l, HEAD), (a, l, HEAD)], ((a + b) / 2, CENTRE, 9.0), M.window, crisp=True)
        for j, s in enumerate(np.linspace(a + 0.04, b - 0.04, PANES + 1)):
            K.box(st, f"hall_mullion_{k}_{j}", (s - 0.04, s + 0.04), (l - 0.05, l + 0.05), (SILL, HEAD), M.grey, drop="z- z+")
        K.box(st, f"hall_transom_{k}", (a, b), (l - 0.04, l + 0.04), (TRANSOM - 0.04, TRANSOM + 0.04), M.grey, drop="x- x+")
        n = int((b - a - 0.1) / BAR_PITCH)
        bar = K.box(st, f"hall_bar_{k}", (a + 0.1, a + 0.13), (back + 0.02, back + 0.05), (SILL, HEAD), M.paint, drop="z- z+")
        K.array(bar, n, BAR_PITCH)


def panel(st, M) -> None:
    """The low wall before the rooms on the far side, with its steel doors. Its maps are balboa_concourse.CASES."""
    import station_concourse as C
    import station_doors as Doors
    import station_kit as K
    a, b = PANEL_S
    K.sweep(st, "hall_panel", [(PANEL_L, CONCOURSE), (PANEL_L, PANEL_TOP), (FAR, PANEL_TOP)], a, b, M.panel, (CENTRE, 30.0), tile=B.CONCRETE_TILE)
    for k, (s, away) in enumerate(((a, -10.0), (b, 10.0))):
        C.sheet(st, f"hall_panel_end_{k}", [(s, PANEL_L, CONCOURSE), (s, FAR, CONCOURSE), (s, FAR, PANEL_TOP), (s, PANEL_L, PANEL_TOP)], (s + away, CENTRE, 9.0), M.panel, B.CONCRETE_TILE)
    K.sweep(st, "hall_panel_foot", [(PANEL_L - 0.02, CONCOURSE), (PANEL_L - 0.02, CONCOURSE + 0.12), (PANEL_L, CONCOURSE + 0.12)], a, b, M.cast, (CENTRE, 30.0), tile=B.CAST_TILE)
    for k, s in enumerate(PANEL_DOORS):
        Doors.door(st, M, f"hall_room_{k}", (s, PANEL_L - 0.022, CONCOURSE), -1, M.grey, Doors.PLAIN)


def lamps(st, M) -> None:
    """[PHOTO 2017, 2018] round lamps on rods: beside the wells, under the skylights' ridge and between the southern beams."""
    import station_kit as K

    def pendant(name: str, s: float, l: float, u: float, hang: float) -> None:
        K.cylinder(st, f"{name}_case", s, l, (u, u + 0.34), 0.15, M.housing, 12, caps=True)
        K.cylinder(st, f"{name}_rod", s, l, (u + 0.34, hang), 0.012, M.trim, 6)
        K.box(st, f"{name}_lit", (s - 0.09, s + 0.09), (l - 0.09, l + 0.09), (u - 0.012, u - 0.002), M.tube, crisp=True)

    warm = (1.0, 0.94, 0.84)
    for k, (a, b) in enumerate(bays()):
        mid = (a + b) / 2
        for j, l in enumerate((-0.2, 2 * CENTRE + 0.2)):
            pendant(f"hall_lamp_{k}_{j}", mid, l, 10.75, SIDE_CEILING)
            K.bake_lamp(st, f"L_hall_{k}_{j}", "AREA", (st.x(mid), l, 10.7), 110.0, warm, size=0.5)
        K.bake_lamp(st, f"L_sky_{k}", "AREA", (st.x(mid), CENTRE, 13.3), 380.0, (0.92, 0.96, 1.0), size=4.0)  # the daylight the skylight's panes scatter
        rib = np.linspace(a, b, RIBS + 2)[1:-1]
        for j, s in enumerate(((rib[0] + rib[1]) / 2, (rib[3] + rib[4]) / 2)):
            pendant(f"hall_lamp_ridge_{k}_{j}", s, CENTRE, 12.0, 12.71)
    for k, s in enumerate(SOUTH_BEAMS[:-1:2]):
        for j, l in enumerate((0.9, CENTRE, 2 * CENTRE - 0.9)):
            if j == 1 and 347.0 < s < 353.5:  # the lift's shaft
                continue
            pendant(f"hall_lamp_south_{k}_{j}", s + 1.35, l, 10.95, CEILING)
            K.bake_lamp(st, f"L_south_{k}_{j}", "AREA", (st.x(s + 1.35), l, 10.9), 130.0, warm, size=0.5)


def floor_things(st, M) -> None:
    """[PHOTO 2017, 2026] three concrete bins with steel hoods, and the row of bicycle hoops along the windows."""
    import station_kit as K
    for k, (s, l) in enumerate(BINS):
        K.bevelled(K.box(st, f"hall_bin_{k}", (s - 0.32, s + 0.32), (l - 0.32, l + 0.32), (CONCOURSE, CONCOURSE + 0.88), M.cast, B.CAST_TILE, drop="z-"), 0.03)
        K.box(st, f"hall_bin_hood_{k}", (s - 0.24, s + 0.24), (l - 0.24, l + 0.24), (CONCOURSE + 0.88, CONCOURSE + 1.02), M.grey, drop="z-")
    s0, n, pitch = RACKS
    r, top = 0.30, CONCOURSE + 0.85
    arc = [(RACK_L - r * np.cos(t), top - r + r * np.sin(t)) for t in np.linspace(0, np.pi, 7)]
    line = [(st.x(s0), l, u) for l, u in ((RACK_L - r, CONCOURSE), *arc, (RACK_L + r, CONCOURSE))]
    K.array(K.pipe(st, "hall_rack", line, 0.028, M.galv), n, pitch)


def railing(st, M, name: str, s: tuple[float, float], l: float, inward: int) -> None:
    """[PHOTO 2017, 2026] along an opening: upright pickets whose tips lean over the opening, on two round rails."""
    import station_kit as K
    foot, knee, tip = CONCOURSE + KERB, CONCOURSE + RAIL_HIGH - 0.13, CONCOURSE + RAIL_HIGH
    lean, w = 0.10 * inward, 0.024
    bar = K.prism(st, f"{name}_pickets", [(l, foot), (l + w, foot), (l + w, knee), (l + w + lean, tip), (l + lean, tip), (l, knee)], (s[0] + 0.03, s[0] + 0.054), M.galv, drop_top=False)
    K.array(bar, int((s[1] - s[0] - 0.06) / PICKET) + 1, PICKET)
    for k, u in enumerate((CONCOURSE + 0.62, knee)):
        x = l + w / 2 - 0.04 * (inward if k == 0 else 0)
        K.pipe(st, f"{name}_rail_{k}", [(st.x(s[0]), x, u), (st.x(s[1]), x, u)], 0.022, M.galv)


def railing_across(st, M, name: str, s: float, l: tuple[float, float]) -> None:
    """The same across an opening's closed end, upright."""
    import station_kit as K
    bar = K.box(st, f"{name}_pickets", (s - 0.012, s + 0.012), (l[0] + 0.03, l[0] + 0.054), (CONCOURSE + KERB, CONCOURSE + RAIL_HIGH), M.galv, drop="z-")
    K.array(bar, int((l[1] - l[0] - 0.06) / PICKET) + 1, PICKET, axis=1)
    for k, u in enumerate((CONCOURSE + 0.62, CONCOURSE + RAIL_HIGH - 0.13)):
        K.pipe(st, f"{name}_rail_{k}", [(st.x(s), l[0], u), (st.x(s), l[1], u)], 0.022, M.galv)


def build(st, M) -> None:
    for part in (roof, walls, panel, lamps, floor_things):
        part(st, M)


def self_check() -> None:
    """The openings, gates and rooms leave each other room."""
    import balboa_climbs as W
    assert all(b - a > 8.5 for a, b in bays()) and len(piers()) == BAYS + 1
    assert SILL < TRANSOM < HEAD < BEAM_UNDER < SIDE_CEILING < WELL_HEAD[1] < GLASS_RIDGE
    assert PANEL_L - (W.WELL_L[1] + 0.22) > 2.0, "people pass between the railings and the panelled wall"
    for _, (l0, _), _ in W.openings().values():
        assert l0 - 0.22 - (RACK_L + 0.3) > 2.0, "people pass between the hoops and the railings"
    for s, l in BINS:
        assert not any(a - 0.6 < s < b + 0.6 and l0 - 0.6 < l < l1 + 0.6 for (a, b), (l0, l1), _ in W.openings().values()), (s, l)
    assert abs(HALL_END - 0.4 - EDGES[-1]) < 1e-9
    print("balboa_hall: self-check passed")


if __name__ == "__main__":
    self_check()
