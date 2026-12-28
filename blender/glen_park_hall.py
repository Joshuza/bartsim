"""The tall middle of Glen Park: three concrete arches carrying the concourse floor, the well where the
stair and an escalator come down, the part that is open to the skylight, and what can be seen of the
concourse through it. build_station_glen_park.py calls hall() and climbs(); its header explains the tags
and the frame (s along the track, l metres left of it, u metres over the rails).

Where the sizes come from:
  [RESECT] the openly licensed photos of 2018 and 2026 (data/stations/glen_park/sources.csv), each placed by
           its platform edges, door tiles and floor bands, then measured. Two photos agree within 0.2 m on the
           planters, the cross wall and the base of the escalator. Scripts: data/stations/climbs_1215/glen/.
  [FILM]   the cab film at s 2184 to 2237, over which the measured lines were drawn and corrected.
The steps of the first escalator were counted in the 2026 photo: 43 of 8 in and the last rise make 30 ft.

Assumed, no source found (16 December 2026; the numbers below carry [GUESS] where they stand in this file):
  - the concourse roof: eaves 5.2 m over the floor, the glass 6 to 7 m
  - the place of the mural wall (about s 2205.6), the height of the windows and wall panels, the concourse's side walls
  - the lid over s 2258 to 2263, and the thickness of the arches
  - the strength of the lamps and of the daylight (build_station_glen_park.bake_lights)
  - the exit boards, right to about 0.3 m, and the boards outside the hall
  - the depth of the gap under the platform edge, 0.6 m
  - slits in the south-east wall, seen in one photo, are left out

Run `python3 blender/glen_park_hall.py` to check that the stair, the escalators and the arches fit together.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import station_escalator as E  # noqa: E402
import station_fittings as S  # noqa: E402
import station_kit as K  # noqa: E402
from station_kit import FT, IN  # noqa: E402

PLAT = 1.07  # [FILM] platform top (floor mosaics at two distances)
WALL = -2.05  # [FILM] slate face of the trackway wall (advert faces at -2.00, mosaics at two distances)
CENTRE = 1.52 + (27 * FT + 4 * IN) / 2  # [NRHP] 27 ft 4 in platform from the filmed edge (1.52); the other face mirrors about here,
# and the other track (pipeline/other_track.py) runs at twice this, so it stays where it was when the edge moved out
FAR_WALL = 2 * CENTRE - WALL
BOARD_TILE = (4.5, 1.5)  # proc_glen_park board, in metres

# ---------------------------------------------------------------- the hall along the track
HALL = (2205.6, 2263.0)  # [RESECT] [FILM] where the low painted ceilings stop and start again
ARCHES = tuple(2217.8 + 40 * FT * k for k in range(3))  # [RESECT] 12.2 m apart; [FILM] the first at 2218 to 2219
ARCH_SPRING, ARCH_CROWN, ARCH_RING, ARCH_THICK = 5.7, 8.3, 0.35, 0.6  # [RESECT] but the thickness [GUESS]
CROSS_WALL = (2258.3, 6.4)  # [RESECT] the board-formed wall that closes the open part: face, lower edge
NORTH_WALL_FOOT = 4.1  # [RESECT] lower edge of the wall behind it, at HALL[1]

# ---------------------------------------------------------------- the concourse
FLOOR_U = PLAT + 30 * FT  # [RESECT] 43 steps of 8 in counted, and the line of the escalator
DECK_U = FLOOR_U - 0.25  # [RESECT] the ribbed metal between the joists
JOIST_U, JOIST_W = 9.3, 0.30  # [RESECT] their underside; the width by eye
JOISTS = (-1.29, 0.58, 2.45, 7.10, 8.97, 10.84, 12.71)  # [RESECT] the four right of the escalator; the others mirror their pitch
OPEN_AT = ARCHES[2] + ARCH_THICK / 2  # [RESECT] the floor ends over the third arch; north of it all is open to the roof
PLANTER_IN, PLANTER_U, PLANTER_TOP = 1.70, 8.17, 9.75  # [RESECT] face toward the platform, underside, top
END_WALL = 2252.0  # [RESECT] the concourse's end wall, over a slot; behind it the shaft over the escalator's foot
SLOT_TOP = 11.8  # [RESECT] the slot's upper edge, 1.6 m over the concourse floor [PHOTO 2026: the black slot]
EAVES, GLASS_EDGE, GLASS_MID = FLOOR_U + 5.2, FLOOR_U + 7.0, FLOOR_U + 6.0  # [GUESS] from the concourse photos, by the height of a person
SILL_U, HEAD_U = FLOOR_U + 0.45, FLOOR_U + 2.2  # [PHOTO 2026] the clear windows; corrugated panels over them up to the eaves
BAY = 20 * FT  # [PHOTO 2026] two window bays to each roof beam, which stand over the arches

PROUD = 0.006  # what lies on another surface stands this far out of it, or the two flicker in each other

# ---------------------------------------------------------------- the ways up
ESC_MID, ESC_HALF = CENTRE + 0.1, 0.508 + E.SIDE  # [RESECT] both escalators; a 40 inch step between two balustrades makes 1.74 m
ESCALATOR_TOPS = (2220.9, OPEN_AT)  # [RESECT] [FILM] feet at 2238.3 and 2259.9, within 0.4 m; both climb south [NRHP]
ESCALATOR_BACKS = (2229.9, 2251.1)  # [RESECT] [FILM] the back of each closed base, which carries a map case
SHEET_RUN = 2.1  # the length along the platform of one sheet under an escalator [PHOTO 2026]
TRUSS_DEEP = 1.2  # [RESECT] from the steps down to the white underside
STAIR_FOOT, RUNS, RUN_STEPS, TREAD = 2208.6, 4, 13, 0.28  # [FILM] the foot; [RESECT] the landings' heights give four equal runs
RISER = (FLOOR_U - PLAT) / (RUNS * RUN_STEPS)
LOW_L, HIGH_L = (4.86, 7.00), (2.65, 4.70)  # [FILM] the two lower runs; [RESECT] the two upper ones, beside the escalator
LANDINGS = (2213.6, 2220.6, 2225.5)  # [FILM] [RESECT] where the run after each landing starts; the second landing is under the first arch
WELL_ESC, WELL_STAIR = (ESCALATOR_TOPS[0], 2229.6), (2219.2, 2229.2)  # [RESECT] the openings in the concourse floor
WELL_L = (2.60, 4.78, 6.95)  # stair side, between the two, escalator side


def escalator_foot(top: float) -> float:
    """s of the foot of an escalator that climbs south to `top`."""
    return top + S.ESC_LANDING + (FLOOR_U - PLAT) / S.ESC_SLOPE


def stair_runs() -> list[tuple[float, float, float, tuple[float, float]]]:
    """(s of the foot, s of the top, height of the foot, l from and to) of the stair's four runs."""
    feet = (STAIR_FOOT, *LANDINGS)
    return [(s, s + RUN_STEPS * TREAD, PLAT + k * RUN_STEPS * RISER, LOW_L if k < 2 else HIGH_L) for k, s in enumerate(feet)]


def wall_top(s: float) -> float:
    """Top of the slate and its pilasters on the trackway walls inside the hall [RESECT]."""
    if s < OPEN_AT:
        return DECK_U
    return PLANTER_U if s < CROSS_WALL[0] else CROSS_WALL[1] + 0.5


def zones() -> tuple[tuple[str, float, float], ...]:
    """The stretches of trackway wall with one height."""
    return ("hall_deck", HALL[0], OPEN_AT), ("hall_open", OPEN_AT, CROSS_WALL[0]), ("hall_end", CROSS_WALL[0], HALL[1])


# ================================================================ the hall

def arch_wall(st: K.Station, M: SimpleNamespace, name: str, s: float, top: float) -> None:
    """One arch: the ring, and the board-formed wall it carries up to the concourse floor [PHOTO 2026]."""
    span = (WALL, FAR_WALL)
    K.segmental_arch(st, f"{name}_ring", s, span, ARCH_SPRING, ARCH_CROWN, ARCH_RING, ARCH_THICK + 0.12, M.conc)
    steps = 24
    under = [(l, K.arch_height(l, span, ARCH_SPRING, ARCH_CROWN) + ARCH_RING / 2) for l in (WALL + (FAR_WALL - WALL) * i / steps for i in range(steps + 1))]
    K.prism(st, f"{name}_wall", [*under, (FAR_WALL, top), (WALL, top)], (s - ARCH_THICK / 2, s + ARCH_THICK / 2), M.board, tile=BOARD_TILE)


def deck(st: K.Station, M: SimpleNamespace) -> None:
    """The concourse floor with its joists and ribbed metal underside, round the well."""
    a, b = HALL[0], OPEN_AT
    esc, stairs = WELL_ESC, WELL_STAIR
    strips = [((WALL, WELL_L[0]), ((a, b),)), ((WELL_L[2], FAR_WALL), ((a, b),)),
              ((WELL_L[0], WELL_L[1]), ((a, stairs[0]), (stairs[1], b))), ((WELL_L[1], WELL_L[2]), ((a, esc[0]), (esc[1], b)))]
    for i, (l, runs) in enumerate(strips):
        for k, (s0, s1) in enumerate(runs):
            K.sweep(st, f"deck_{i}_{k}", [(l[0], DECK_U), (l[1], DECK_U)], s0, s1, M.ribbed, (CENTRE, PLAT), tile=(1.0, 1.0))
            K.sweep(st, f"concourse_floor_{i}_{k}", [(l[0], FLOOR_U), (l[1], FLOOR_U)], s0, s1, M.brick, (CENTRE, FLOOR_U + 5), tile=(1.0, 1.0))
    for i, l in enumerate(JOISTS):
        K.long_box(st, f"joist_{i}", (a, b), (l - JOIST_W / 2, l + JOIST_W / 2), (JOIST_U, DECK_U), M.conc, drop="z+")
    for i, l in enumerate((CENTRE - 0.3, )):  # between the well and the two ends, where the well has no edge to frame
        for k, (s0, s1) in enumerate(((a, stairs[0] - 0.3), (esc[1] + 0.6, b))):
            K.long_box(st, f"joist_mid_{i}_{k}", (s0, s1), (l - JOIST_W / 2, l + JOIST_W / 2), (JOIST_U, DECK_U), M.conc, drop="z+")
    well_edges(st, M)


def well_edges(st: K.Station, M: SimpleNamespace) -> None:
    """The sides of the well from the joists up to the parapets round it on the concourse [PHOTO 2018, 2026]."""
    top, thick = FLOOR_U + 1.07, 0.3
    (e0, e1), (s0, s1), (l0, lm, l1) = WELL_ESC, WELL_STAIR, WELL_L
    for tag, s, l in (("stair_side", (s0 - thick, s1), (l0 - thick, l0)), ("escalator_side", (e0, e1 + thick), (l1, l1 + thick)),
                      ("south", (s0 - thick, s0), (l0, lm)), ("north", (e1, e1 + thick), (lm, l1)),
                      ("middle_south", (s0 - thick, e0), (lm, lm + 0.2)), ("middle_north", (s1, e1 + thick), (lm - 0.2, lm))):
        K.box(st, f"well_{tag}", s, (l[0] - PROUD, l[1] + PROUD), (JOIST_U - PROUD, top), M.aggregate, (2.0, 2.0))  # round the joists under it
        K.box(st, f"well_{tag}_cap", (s[0] - 0.03, s[1] + 0.03), (l[0] - 0.03, l[1] + 0.03), (top, top + 0.06), M.conc, drop="z-")


def open_end(st: K.Station, M: SimpleNamespace) -> None:
    """North of the third arch: the two planters over the tracks, the tall wall across the station, the lower
    one behind it, and the shaft that brings the daylight down."""
    face, foot = CROSS_WALL
    K.mirrored(st, K.sweep(st, "planter_under", [(WALL, PLANTER_U), (PLANTER_IN, PLANTER_U)], OPEN_AT, face, M.cheek, (CENTRE, PLAT), tile=(4.0, 2.0)))  # [PHOTO 2018] smooth
    K.mirrored(st, K.sweep(st, "planter_face", [(PLANTER_IN, PLANTER_U), (PLANTER_IN, PLANTER_TOP), (PLANTER_IN - 0.25, PLANTER_TOP), (PLANTER_IN - 0.25, PLANTER_TOP - 0.45), (WALL, PLANTER_TOP - 0.45)],
                           OPEN_AT, END_WALL, M.board, (CENTRE, 20.0), tile=BOARD_TILE))
    roof = GLASS_EDGE
    K.mirrored(st, K.sweep(st, "shaft_side", [(PLANTER_IN, PLANTER_U), (PLANTER_IN, roof)], END_WALL, face, M.board, (CENTRE, 10.0), tile=BOARD_TILE))
    K.box(st, "cross_wall_low", (face, face + 0.4), (WALL, FAR_WALL), (foot, PLANTER_U), M.board, BOARD_TILE, drop="z+")
    K.box(st, "cross_wall_high", (face, face + 0.4), (PLANTER_IN - 0.05, 2 * CENTRE - PLANTER_IN + 0.05), (PLANTER_U, roof), M.board, BOARD_TILE)
    K.sweep(st, "shaft_glass", [(PLANTER_IN, roof), (2 * CENTRE - PLANTER_IN, roof)], END_WALL, face, M.skylight, (CENTRE, 10.0), tile=(4.0, 4.0), crisp=True)
    # behind the cross wall: a lid on joists, and the wall down to the strips [RESECT; the lid's height GUESS]
    K.sweep(st, "end_lid", [(WALL, foot + 0.5), (FAR_WALL, foot + 0.5)], face + 0.4, HALL[1], M.cheek, (CENTRE, PLAT), tile=(4.0, 2.0))
    for i, l in enumerate((0.0, 3.7, 2 * CENTRE - 3.7, 2 * CENTRE)):
        K.box(st, f"end_joist_{i}", (face + 0.4, HALL[1]), (l - JOIST_W / 2, l + JOIST_W / 2), (foot, foot + 0.5), M.conc, drop="z+ x- x+")
    K.box(st, "north_wall", (HALL[1], HALL[1] + 0.4), (WALL, FAR_WALL), (NORTH_WALL_FOOT, 7.2), M.board, BOARD_TILE)
    # the guards on the concourse's edge: blue rails on the planters [PHOTO 2018], white pickets on the floor's end
    rail = lambda u: [(st.x(OPEN_AT), PLANTER_IN - 0.12, u), (st.x(END_WALL), PLANTER_IN - 0.12, u)]
    for i, u in enumerate((PLANTER_TOP + 0.45, PLANTER_TOP + 0.95)):
        K.mirrored(st, K.pipe(st, f"planter_rail_{i}", rail(u), 0.03, M.window_blue))
    post = K.box(st, "planter_post", (OPEN_AT + 0.3, OPEN_AT + 0.37), (PLANTER_IN - 0.16, PLANTER_IN - 0.08), (PLANTER_TOP, PLANTER_TOP + 0.98), M.window_blue, drop="z-")
    K.mirrored(st, K.array(post, 6, 1.8))
    K.box(st, "floor_edge", (OPEN_AT - 0.02, OPEN_AT + 0.05 + PROUD), (WALL, FAR_WALL), (FLOOR_U - 0.35, FLOOR_U + 0.08), M.conc)
    gap = ESC_HALF + 0.1
    for i, l in enumerate(((PLANTER_IN, ESC_MID - gap), (ESC_MID + gap, 2 * CENTRE - PLANTER_IN))):
        S.well_fence(st, M.paint, f"edge_fence_{i}", [(OPEN_AT - 0.1, l[0]), (OPEN_AT - 0.1, l[1])], FLOOR_U + 0.05, high=1.0)


# ================================================================ the concourse, as far as it shows from below

def concourse(st: K.Station, M: SimpleNamespace) -> None:
    """Walls, windows, mural and roof of the concourse over the hall. Nobody gets up there in the game: this is
    what the platform sees through the well and the open end."""
    a, b = HALL[0], END_WALL
    span = (WALL, FAR_WALL)
    K.mirrored(st, K.sweep(st, "window_sill", [(WALL + PROUD, FLOOR_U - 0.5), (WALL + PROUD, SILL_U)], a, b, M.conc, (CENTRE, 12.0)))
    K.mirrored(st, K.sweep(st, "windows", [(WALL, SILL_U), (WALL, HEAD_U)], a, b, M.window, (CENTRE, 12.0), tile=(BAY, HEAD_U - SILL_U), crisp=True))
    K.mirrored(st, K.sweep(st, "corrugated", [(WALL, HEAD_U), (WALL, EAVES)], a, b, M.fibre, (CENTRE, 12.0), tile=(2.4, 2.4), crisp=True))
    K.mirrored(st, K.sweep(st, "window_beam", [(WALL + 0.15, HEAD_U - 0.12), (WALL + 0.15, HEAD_U + 0.22)], a, b, M.window_blue, (CENTRE, 12.0)))
    n = round((b - a) / BAY)
    post = K.box(st, "window_post", (a - 0.25, a + 0.25), (WALL, WALL + 0.35), (FLOOR_U, EAVES), M.conc, drop="z- z+ y-")
    K.mirrored(st, K.array(post, n + 1, (b - a) / n))
    side, far = PLANTER_IN, 2 * CENTRE - PLANTER_IN
    K.mirrored(st, K.sweep(st, "eaves", [(WALL, EAVES), (side, EAVES), (side, GLASS_EDGE)], a, b, M.board, (CENTRE, 12.0), tile=BOARD_TILE))
    # [PHOTO 2018, 2026] glazing on both sides of a double beam, falling toward it: the butterfly roof [NRHP]
    K.mirrored(st, K.sweep(st, "roof_glass", [(side, GLASS_EDGE), (CENTRE - 0.45, GLASS_MID)], a, b, M.skylight, (CENTRE, 10.0), tile=(4.0, 4.0), crisp=True))
    K.long_box(st, "roof_beam", (a, b), (CENTRE - 0.45, CENTRE + 0.45), (EAVES - 0.1, GLASS_MID + 0.1), M.conc)
    for i, s in enumerate(ARCHES):  # [PHOTO 2018] the cross beams
        K.box(st, f"roof_cross_{i}", (s - 0.2, s + 0.2), span, (EAVES - 0.5, EAVES + 0.5), M.board, BOARD_TILE)
    K.box(st, "end_wall_top", (END_WALL, END_WALL + 0.3), span, (SLOT_TOP, GLASS_EDGE), M.board, BOARD_TILE)
    for i, l in enumerate(((WALL, side), (far, FAR_WALL))):
        K.box(st, f"end_wall_{i}", (END_WALL, END_WALL + 0.3), l, (PLANTER_U, SLOT_TOP), M.board, BOARD_TILE, drop="z+ z-")
    K.box(st, "mural_wall", (a - 0.3, a), span, (FLOOR_U, GLASS_EDGE), M.board, BOARD_TILE)
    K.picture(st, "mural", (st.x(a + 0.01), WALL + 0.1, EAVES), (0, FAR_WALL - WALL - 0.2, 0), (0, 0, -(EAVES - FLOOR_U)), M.mural, crisp=False)


# ================================================================ the ways up

def stair(st: K.Station, M: SimpleNamespace) -> None:
    """Four runs of 13 steps with concrete cheeks [NRHP]: two straight up from the platform, then the landing
    under the first arch steps aside, and two more climb beside the escalator."""
    runs = stair_runs()
    for k, (s0, _, u, l) in enumerate(runs):
        S.stair(st, M, f"stair_{k}", s0, 1, l, u + RUN_STEPS * RISER - 1e-4, u0=u, cheek=M.conc, cheek_up=0.95, base=k == 0, step=(RISER, TREAD))
    for k, ((_, end, _, l), (begin, _, u, _)) in enumerate(zip(runs, runs[1:])):
        wide = (l[0] + 0.05, l[1] - 0.05) if k != 1 else (HIGH_L[0], LOW_L[1])  # into the middle of the cheeks
        K.box(st, f"stair_landing_{k}", (end + 0.005, begin + 0.005 if k != 1 else end + 1.4), wide, (u - 0.25, u), M.stair, (1.0, 1.0))
        if k != 1:
            for j, side in enumerate(((l[0], l[0] + 0.1), (l[1] - 0.1, l[1]))):
                K.box(st, f"stair_landing_{k}_cheek_{j}", (end, begin), side, (u - 0.35, u + 0.95 + RISER), M.conc)
    _, end, _, _ = runs[1]
    u = runs[2][2]
    K.box(st, "stair_landing_1_aside", (end + 1.4, runs[2][0] + 0.005), HIGH_L, (u - 0.25, u), M.stair, (1.0, 1.0))
    S.well_fence(st, M.paint, "landing_fence", [(end, LOW_L[0]), (end, HIGH_L[0]), (runs[2][0], HIGH_L[0])], u, high=1.0)  # [PHOTO 2026] white pickets
    S.well_fence(st, M.paint, "landing_fence_far", [(end, LOW_L[1]), (end + 1.4, LOW_L[1]), (end + 1.4, HIGH_L[1]), (runs[2][0], HIGH_L[1])], u, high=1.0)
    # [FILM] the closed room under the first landing and the start of the second run
    s0, s1, over = runs[0][1] + S.STAIR_BACK, 2216.0, runs[1]  # from behind the climb's closed back: inside it, the two sides shared a plane and a strip of another shade showed
    low = lambda s: over[2] + (s - over[0]) * RISER / TREAD - 0.35
    # the second run's cheeks begin 1 cm under the landing, so the room goes up to them there: a three-cornered hole was left
    foot = over[2] - 0.01
    meets = over[0] + (foot - low(over[0])) * TREAD / RISER
    K.cross_prism(st, "stair_room", [(s0, PLAT), (s1, PLAT), (s1, low(s1)), (meets, foot), (over[0], foot), (over[0], low(over[0])), (s0, low(over[0]))], (LOW_L[0], LOW_L[1]), M.conc)


def truss_edge(meets: float, s: float) -> float:
    """The lower edge of the side E.steel_escalator makes: straight from the platform up to the middle of the slope, 0.75 m under the steps from there."""
    middle = meets - (FLOOR_U - PLAT) / S.ESC_SLOPE / 2
    under = lambda x: PLAT + (meets - x) * S.ESC_SLOPE - 0.75
    return under(s) if s <= middle else PLAT + (under(middle) - PLAT) * (meets - s) / (meets - middle)


def sheet_outlines(meets: float, back: float, top: float) -> list[list[tuple[float, float]]]:
    """What is left open under that edge: down to the platform beside the closed base, to the white underside above it."""
    under = lambda s: PLAT + (meets - s) * S.ESC_SLOPE - TRUSS_DEEP - PROUD
    middle = meets - (FLOOR_U - PLAT) / S.ESC_SLOPE / 2
    stops = sorted({meets, back, max(middle, top), top}, reverse=True)
    out = []
    for a, b in zip(stops, stops[1:]):
        low = (lambda s: PLAT) if b >= back else under
        corners = [(a, truss_edge(meets, a)), (b, truss_edge(meets, b)), (b, low(b)), (a, low(a))]
        out.append([p for k, p in enumerate(corners) if math.dist(p, corners[k - 1]) > 1e-4])
    return out


def steel_sheets(st: K.Station, M: SimpleNamespace, name: str, meets: float, back: float, top: float, across: tuple[float, float]) -> None:
    """[PHOTO 2018] Under the balustrade the side goes on in the same dark sheets: down to the platform beside the closed base, to the
    off-white underside above it. Upright seams, one to each sheet of the underside (their pitch +- 0.4 m)."""
    line = lambda s: PLAT + (meets - s) * S.ESC_SLOPE
    low = lambda s: PLAT if s >= back else line(s) - TRUSS_DEEP
    outlines = sheet_outlines(meets, back, top)
    for tag, outer, way in (("l0", across[0], 1), ("l1", across[1], -1)):
        skin = tuple(sorted((outer, outer + way * 0.03)))
        for k, outline in enumerate(outlines):
            K.cross_prism(st, f"{name}_sheet_{tag}_{k}", outline, skin, M.esc_side)
        for k in range(-math.floor((meets - back) / SHEET_RUN), math.floor((back - top) / SHEET_RUN) + 1):
            s = back - k * SHEET_RUN
            if k == 0:  # the corner of the base
                continue
            K.box(st, f"{name}_side_seam_{tag}_{k}", (s - 0.012, s), tuple(sorted((outer - way * 0.003, outer + way * 0.01))), (low(s), line(s) + E.DECK_U - E.DECK_THICK), M.trim, drop="z- z+")


def escalator(st: K.Station, M: SimpleNamespace, name: str, top: float, back: float, map_uv: tuple) -> None:
    """One escalator climbing south: dark steps between dark steel sides, white underneath, and a closed
    base with a map case on its back [FILM] [PHOTO]."""
    import station_details as D
    foot, across = escalator_foot(top), (ESC_MID - ESC_HALF, ESC_MID + ESC_HALF)
    # [PHOTO Sep 2015] the inner balustrade panels are brushed stainless like the deck, not black
    E.steel_escalator(st, E.look(side=M.esc_side, bright=M.esc_steel, box=M.esc_end, panel=M.esc_steel), name, foot, -1, across, FLOOR_U, PLAT)
    line = lambda s: PLAT + (foot - S.ESC_LANDING - s) * S.ESC_SLOPE
    inner = (across[0] + 0.02, across[1] - 0.02)
    K.cross_prism(st, f"{name}_underside", [(back, line(back) - 0.74), (top, line(top) - 0.74), (top, line(top) - TRUSS_DEEP), (back, line(back) - TRUSS_DEEP)], inner, M.clad)
    for k in range(1, math.floor((back - top) / SHEET_RUN) + 1):  # [PHOTO 2018, 2026] seams between the sheets; their length +- 0.4 m
        s = back - k * SHEET_RUN
        K.cross_prism(st, f"{name}_seam_{k}", [(s, line(s) - 0.76), (s - 0.014, line(s - 0.014) - 0.76), (s - 0.014, line(s - 0.014) - TRUSS_DEEP - 0.004), (s, line(s) - TRUSS_DEEP - 0.004)],
                      (inner[0] - 0.004, inner[1] + 0.004), M.trim)
    meets = foot - S.ESC_LANDING
    K.cross_prism(st, f"{name}_base", [(meets, PLAT), (back, line(back) - 0.74), (back, PLAT)], inner, M.clad)
    steel_sheets(st, M, name, meets, back, top, across)
    K.box(st, f"{name}_plinth", (back - 0.02, meets - 0.01), (across[0] - 0.01, across[1] + 0.01), (PLAT, PLAT + 0.10), M.stone_base, drop="z-")
    K.box(st, f"{name}_map_frame", (back - 0.06, back), (ESC_MID - 0.53, ESC_MID + 0.53), (PLAT + 0.62, PLAT + 2.05), M.frame)
    K.picture(st, f"{name}_map", (st.x(back - 0.065), ESC_MID + 0.475, PLAT + 1.98), (0, -0.95, 0), (0, 0, -1.284), M.ads, uv=map_uv)
    D.map_case(st, f"{name}_side_case", back + 0.65, across[0], (PLAT + 0.75, PLAT + 1.55), 0.62, M.frame, M.ads, uv=map_uv, proud=PROUD)  # [FILM 30138] the smaller case on the base's side; size +- 0.1 m
    for k, s in enumerate((back - 1.2, back - 8.3)):  # [PHOTO 2018] two caged lamps under the slope
        K.cylinder(st, f"{name}_lamp_{k}", s, ESC_MID, (line(s) - TRUSS_DEEP - 0.42, line(s) - TRUSS_DEEP + 0.1), 0.15, M.grey, 12, caps=True)
        K.cylinder(st, f"{name}_lamp_{k}_glass", s, ESC_MID, (line(s) - TRUSS_DEEP - 0.56, line(s) - TRUSS_DEEP - 0.42), 0.14, M.lamp, 12, caps=True, crisp=True)


def hall(st: K.Station, M: SimpleNamespace) -> None:
    for i, s in enumerate(ARCHES):
        arch_wall(st, M, f"arch_{i}", s, DECK_U if i < 2 else FLOOR_U)
    K.box(st, "south_wall", (HALL[0] - 0.4, HALL[0]), (WALL, FAR_WALL), (4.85 + PROUD, DECK_U), M.board, BOARD_TILE)  # [FILM] over the last painted beam
    deck(st, M)
    open_end(st, M)
    concourse(st, M)


def climbs(st: K.Station, M: SimpleNamespace, map_uv: tuple) -> None:
    """The stair and the pair of escalators [NRHP]."""
    stair(st, M)
    for i, (top, back) in enumerate(zip(ESCALATOR_TOPS, ESCALATOR_BACKS)):
        escalator(st, M, f"escalator_{i}", top, back, map_uv)


def check() -> None:
    """The measured parts have to fit each other: they came from different pictures."""
    runs = stair_runs()
    assert abs(runs[-1][2] + RUN_STEPS * RISER - FLOOR_U) < 1e-9 and abs(runs[-1][1] - WELL_STAIR[1]) < 0.15, runs
    assert 0.16 < RISER < 0.19 and all(b[0] - a[1] > 1.2 for a, b in zip(runs, runs[1:])), "steps and landings as the code asks"
    assert runs[1][1] < ARCHES[0] < runs[2][0] and ARCH_CROWN - 0.7 - runs[2][2] > 1.9, "the second landing passes under the first arch"
    feet = [escalator_foot(t) for t in ESCALATOR_TOPS]
    assert abs(feet[0] - 2238.3) < 0.5 and abs(feet[1] - 2259.5) < 0.6, feet  # the photo's comb plate and the base's back
    at = PLAT + (feet[0] - S.ESC_LANDING - ARCHES[1]) * S.ESC_SLOPE  # the first escalator's steps under the second arch
    assert ARCH_CROWN - at > 2.1, "a rider's head clears the arch"
    for s in (WELL_ESC[0] + x for x in range(8)):
        assert FLOOR_U + 5 > PLAT + (feet[0] - S.ESC_LANDING - s) * S.ESC_SLOPE + 2.1
    assert JOIST_U - (PLAT + (feet[0] - S.ESC_LANDING - WELL_ESC[1]) * S.ESC_SLOPE) > 2.1, "and the well's north end"
    for foot, back, top in zip(feet, ESCALATOR_BACKS, ESCALATOR_TOPS):
        outlines = sheet_outlines(foot - S.ESC_LANDING, back, top)
        assert all(len(o) >= 3 for o in outlines) and any(math.dist(p, (foot - S.ESC_LANDING, PLAT)) < 1e-6 for p in outlines[0]), "the sheets begin where the slope meets the platform"
        assert all(truss_edge(foot - S.ESC_LANDING, s) >= max(p[1] for p in o if abs(p[0] - s) < 1e-9) - 1e-9 for o in outlines for s, _ in o), "no gap over the sheets"
    assert all(b[1] == c[0] or math.isclose(b[2], c[1]) for b, c in zip(zones(), zones()[1:]))
    print(f"glen_park_hall: checks passed; riser {RISER * 1000:.0f} mm, feet {feet[0]:.1f} and {feet[1]:.1f}")


if __name__ == "__main__":
    check()
