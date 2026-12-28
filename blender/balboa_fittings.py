"""What stands and hangs on Balboa Park's platform: adverts, signs, train times, benches, bins, the map case, the
two kiosks, the lamp poles, the emergency stair and the gate at the north end. Called by build_station_balboa_park.py.

Places were measured again on the cab film; the sources are listed in balboa_dims.py. The signs are
one image, drawn by balboa_signs.py.

Imported by build_station_balboa_park.py. Its check runs without Blender: python3 blender/balboa_fittings.py
"""
from __future__ import annotations

from types import SimpleNamespace

import balboa_dims as B
import amber_boards as A
import balboa_climbs as W
import balboa_signs as G
import dark_boards
import led_case
import lit_boards
import station_details as D
import station_fittings as S
import station_doors as Doors
import station_kit as K
import wall_names
import way_boards as Y
from san_bruno_signs import shrink
from balboa_dims import CENTRE, PLAT

# [FILM][PHOTO platform 3] train times, one board on each side of the island. The third hangs at 427.3 in the film, where our
# escalator's side would run through it, so it is 4.2 m nearer the escalator's foot.
LED_SIGNS = (341.5, 384.5, 431.5, 468.0)
# [PHOTO platform 3, 2018] Commons "Balboa Park BART station platform 3": the case is led_case.py's, close under the canopy and past
# its inner edge. The other side's is its mirror image. LED_L is its middle, clear of the lamps; an arm under the canopy holds it.
LED_L, LED_ARM, LED_UNDER = 3.60, (2.80, 4.15), 3.79
WAY_SIGNS = (331.7, 368.3, 394.3)  # [FILM] direction boards just before the climbs that face a northbound rider
EXIT_SCALE = 66 / 96  # [FIT] the first pair: Montgomery's boards of two rows drawn this much smaller (film frame 26728; bart.gov's video of 1 September 2025)
LIFT_SIGN = (354.2, 3.3)  # [FILM] frames 26745 to 26759: a small green board just past the lift, its arrow to the reader's left
LIFT_SCALE = 2 / 3  # [FIT] 1.2 m wide there, as at San Bruno
WAY_L = (3.55, 5.65)  # [FILM] middles of the two boards
WAY_TOP = 3.78  # [FILM] frame 26759 shows both boards whole from the cab, so they hang under the canopies (3.85); their top reads higher, at 4.17
PAIR_S, PAIR_TOP, ROW_S, ROW_TOP = 438.0, 5.05, 435.6, 4.62  # [PHOTO platform 2] two boards EXIT and a row of three, read by people who come from the north
OLD_WIDE, OLD_HIGH = 60 * A.INCH, 10 * A.INCH  # [FIT] each of those boards: both rows agree on it
LIT_LEDGE = (309.0, 321.0, 458.0, 480.0, 505.0)  # [FILM] today's lit boards on the canopies' inner edges, where the cut is open; 309 [CABCAM] s 1:53
DARK_LEDGE = (358.0, 412.0)  # [FILM] under the deck [PHOTO October 2026, bench 2018] the boards from before
HUNG_LIT = 417.5  # [PHOTO October 2026] a lit board on rods before each canopy; the one on our side a [GUESS]
BENCHES = ((319.8, 3.4), (342.2, 2.4), (385.6, 3.2), (402.0, 2.4), (407.2, 3.4), (420.5, 3.2), (449.7, 3.4), (481.0, 3.2))  # [FILM] middle, length
BINS = (330.2, 391.5, 446.6)  # [FILM] a low dark round thing left of stair 1 in frame 26759; the other two a [GUESS]
MAP_CASE = (455.8, 5.00)  # [FILM] frames 26965 and 26988: a lit case on a post
KIOSK_STONE = (460.8, 463.3, 3.90, 5.30, 3.25)  # [FILM] frame 26988: a stone block with steel doors, and its top
KIOSK = (501.5, 503.0, 3.90, 5.40)  # [FILM] the painted cabinet near the north end (frame 27110)

# [FILM] frames 27110 and 27500: the emergency stair doubles back twice to the top of the headwall. Its lines across
# the platform read l 2.9 to 6.2, which would put it through both canopies; here it keeps between them.
STAIR_E, STAIR_W = (4.62, 5.67), (3.52, 4.57)
STAIR_FOOT, LANDING = 508.4, (512.9, 514.1)
UPPER_S = (508.1, 509.4)  # the upper landing, where the last flight starts
STEPS = (16, 7, 21)  # 7 in risers: to u 3.9, 5.2 and 8.9 (the headwall's top)


def rod_end(l: float, top: float, ceiling: float) -> float:
    """How high a sign's rod goes: to just under the canopy if one is right above it, else to the ceiling."""
    under_canopy = top < B.CAN_BOT and CENTRE - B.CAN_OUT < abs(l - CENTRE) < CENTRE - B.CAN_IN
    return B.CAN_BOT - 0.002 if under_canopy else ceiling


# The poster cases on the trackway walls: two posters, a slate blue strip with small notices, two posters.
# [PHOTO] Commons, "Southbound train at Balboa Park station, February 2019" (one from close by), "Balboa Park station platform with
#         bench, March 2018", "Balboa Park BART station platform 3" and "Platform of Balboa Park station, October 2026": charcoal
#         metal, landscape posters in thin black frames, slate rails along the top and the foot.
# [YOUTUBE LivN715TXgQ 1:17, 4UM4ajHRuYE 0:51 to 1:01][CABCAM frames 26715 to 26732] the group at the south end with its posters
#         taken down, so its seven sheets of 4 ft show their joints: the size. Here it has posters like the others.
# [SRC] a two-sheet poster is 60 by 46 inches.
CASE_U, SHEET, STRIP = (2.20, 3.90), 8.54 / 7, 0.03  # STRIP: how far the notices' sheet lies behind the posters' ones
POSTER, POSTER_GAP = (60 * 0.0254, 46 * 0.0254), 0.12
NOTICES_WIDE, NOTICES_U, HOLDER_U = 1.05, (3.35, 3.63), (2.93, 3.29)
NOTICES_TEX = K.ROOT / "data/stations/balboa_park/tex/wall_notices.png"  # drawn by balboa_park_textures.py
NOTICE_CELLS = ((0.0, 0.29), (0.355, 0.645), (0.71, 1.0))  # each notice's part of the row's width


def poster_case(st: K.Station, M, name: str, middle: float, wall: float, face: float, out: int, first: int) -> None:
    """One case. wall, face: l of the wall's back and of the posters' sheets; out: from the wall toward the platform; first: its
    first poster in the picture. Its pictures are placed for a reader on the platform, whose right is at -out * s."""
    depth = lambda a, b: tuple(sorted((a, b)))  # noqa: E731
    at = lambda w: middle - out * w  # w metres to the reader's right  # noqa: E731
    span = lambda a, b: depth(at(a), at(b))  # noqa: E731
    half, (u0, u1) = 3.5 * SHEET, CASE_U
    K.box(st, f"{name}_strip", span(-SHEET / 2, SHEET / 2), depth(wall - out * 0.01, face - out * STRIP), CASE_U, M.slate)
    for k, u in enumerate((u0 - 0.05, u1)):
        K.box(st, f"{name}_rail_{k}", span(-half, half), depth(wall - out * 0.01, face - out * 0.012), (u, u + 0.05), M.slate)
    wide, high = POSTER
    mid_u = (u0 + u1) / 2 + 0.03
    for k, side in enumerate((-1, 1)):
        K.box(st, f"{name}_sheet_{k}", span(side * SHEET / 2, side * half), depth(wall - out * 0.01, face), CASE_U, M.poster_case)
        for j, way in enumerate((-1, 1)):
            w, cell = side * 2 * SHEET + way * (wide + POSTER_GAP) / 2, (first + 2 * k + j) % B.WALL_POSTERS
            K.box(st, f"{name}_frame_{k}{j}", span(w - wide / 2 - 0.02, w + wide / 2 + 0.02), depth(face - out * 0.005, face + out * 0.015), (mid_u - high / 2 - 0.02, mid_u + high / 2 + 0.02), M.trim, crisp=True)
            K.picture(st, f"{name}_poster_{k}{j}", (st.x(at(w - wide / 2)), face + out * 0.022, mid_u + high / 2), (-out * wide, 0, 0), (0, 0, -high), M.wall_posters, uv=B.wall_poster_uv(cell))
    front = face - out * (STRIP - 0.008)
    parts = [(c0, c1, NOTICES_U, (c0, 0.55, c1, 1.0)) for c0, c1 in NOTICE_CELLS] + [(0.0, 1.0, HOLDER_U, (0.0, 0.0, 1.0, 0.5))]
    for i, (c0, c1, (n0, n1), uv) in enumerate(parts):
        K.picture(st, f"{name}_notice_{i}", (st.x(at((c0 - 0.5) * NOTICES_WIDE)), front, n1), (-out * (c1 - c0) * NOTICES_WIDE, 0, 0), (0, 0, n0 - n1), M.wall_notices, uv=uv)


def adverts(st: K.Station, M) -> None:
    """Poster cases and name signs on the trackway walls."""
    face = B.WALL + B.PIER_OUT + 0.09  # clear of the deepest rib (PIER_OUT + 0.05): the ribs cut through the old panels
    far = 2 * CENTRE - face
    M.slate = K.material("slate_sheet", (0.060, 0.082, 0.120), 0.45)
    M.poster_case = K.material("poster_case", (0.050, 0.050, 0.053), 0.5, 0.2)
    M.wall_notices = K.material("wall_notices", (1, 1, 1), 0.5, tex=NOTICES_TEX)
    for side, cases, wall, l, out, skip in (("near", B.CASES_NEAR, B.WALL, face, 1, 0), ("far", B.CASES_FAR, 2 * CENTRE - B.WALL, far, -1, 6)):
        for i, middle in enumerate(cases):
            poster_case(st, M, f"ad_{side}_{i}", middle, wall, l, out, skip + 4 * i)
    for i, c in enumerate(B.NAME_SIGNS):
        for side, l, facing in (("near", face, 1), ("far", far, -1)):
            wall_names.plate(st, "balboa_park", f"name_{side}_{i}", c, l - facing * wall_names.THICK, 2.85, facing, M)


def ledge_signs(st: K.Station, M) -> None:
    """The name boards along the canopies' inner edges, read from the platform: today's lit ones and the dark ones from before."""
    for side, edge, f in (("near", B.CAN_OUT, 1), ("far", 2 * CENTRE - B.CAN_OUT, -1)):
        for i, s in enumerate(LIT_LEDGE):
            lit_boards.board(st, M, f"lit_{side}_{i}", "Balboa Park", s, edge + f * (lit_boards.CASE_HALF + 0.01), (B.CAN_BOT + B.CAN_TOP) / 2 + 0.12,
                             to=1 if s < W.LIFT[0][0] else -1, down=False, escalator=True, faces=(f,), wires=True)
        for i, s in enumerate(DARK_LEDGE):
            dark_boards.board(st, M, "BALBOA PARK", f"dark_{side}_{i}", s, edge + f * 0.02, (B.CAN_BOT + B.CAN_TOP) / 2 + 0.12, (f,))
        lit_boards.board(st, M, f"hung_{side}", "Balboa Park", HUNG_LIT, edge + f * 0.27, 3.98, to=-1, down=False, escalator=True, back=("stairs",),
                         hang=lambda s, _l: ceiling_at(s))


def ceiling_at(s: float) -> float:
    """What a sign's rods reach at s: the deck's beams, the open cut's, or the plaza high over the south end."""
    if s >= B.DECK_END:
        return B.BEAM_BOT
    return B.CEIL_BEAM if s > B.LOW_FROM else B.DECK_UNDER - 0.7


def small_board(st, M, name: str, faces: dict, s: float, l: float, wide: float, size: float) -> None:
    """A board of way_boards made smaller, its top at WAY_TOP."""
    high = size * (max(len(rows) for rows in faces.values()) * Y.ROW / 2 + Y.CASE_RIM)
    at, before = (s, l, WAY_TOP - high), set(st.coll.objects)
    Y.board(st, M, name, faces, *at, wide=wide, row=Y.ROW)
    shrink(st, [o for o in st.coll.objects if o not in before], at, size)
    Y.rods(st, M, name, [(s, l + w * size * wide) for w in (-0.27, 0.27)], WAY_TOP, lambda s_, l_: rod_end(l_, WAY_TOP, ceiling_at(s_)))


def exit_board(st, M, name: str, s: float, l: float) -> None:
    """The way out to Geneva Avenue over platform 1's trains, the same words on both sides."""
    to_street = Y.Row(Y.GREEN, "Exit", ("stairs", "exit"), "up", "right", True, "Geneva Ave")
    trains = "Daly City, Millbrae"
    faces = {-1: (to_street, Y.Row(Y.BLACK, trains, ("1",), None, "left", plane=True)),
             1: (to_street._replace(end="left"), Y.Row(Y.BLACK, trains, ("1", "plane"), None, "right"))}
    small_board(st, M, name, faces, s, l, Y.LONG, EXIT_SCALE)


def hanging(st: K.Station, M) -> None:
    """[FILM][PHOTO platforms 2 and 3] train times and direction boards over the platform."""
    for i, s in enumerate(LED_SIGNS):
        for j, (l, arm) in enumerate(((LED_L, LED_ARM), (2 * CENTRE - LED_L, (2 * CENTRE - LED_ARM[1], 2 * CENTRE - LED_ARM[0])))):
            K.box(st, f"led_{i}_{j}_arm", (s - 0.05, s + 0.05), arm, (LED_UNDER, B.CAN_BOT - 0.002), M.trim, crisp=True)
            led_case.board(st, M, f"led_{i}_{j}", s, l, LED_UNDER, 2 - j)
    for i, s in enumerate(WAY_SIGNS):  # people who walk north read them
        over = {"hang": lambda s_, l: rod_end(l, WAY_TOP, ceiling_at(s_))}
        u = WAY_TOP - 0.17
        # [VIDEO] youtu.be/75uZBphGvhE 4:53 and youtu.be/58RSrMWl6Q8 7:56 (2025): the first pair has words on its backs too; no source shows the others'
        faces = (-1, 1) if i == 0 else (-1,)
        Y.trains(st, M, f"way_{i}_2", "2", ("Richmond, Antioch,", "Dublin/Pleasanton, Berryessa"), s, WAY_L[0], u, toward=-1, faces=faces, **over)
        if i == 0:
            exit_board(st, M, f"way_{i}_exit", s, WAY_L[1])
        else:
            Y.trains(st, M, f"way_{i}_1", "1", ("Daly City, Millbrae",), s, WAY_L[1], u, toward=1, plane=True, faces=(-1,), **over)
    lift = Y.Row(Y.GREEN, "Elevator", ("elevator", "exit", "wheelchair"), "left", "left")
    small_board(st, M, "lift_sign", {-1: (lift,)}, *LIFT_SIGN, Y.SHORT, LIFT_SCALE)
    old = {"wide": OLD_WIDE, "high": OLD_HIGH}
    for k, side in enumerate((1, -1)):  # [PHOTO platform 2] EXIT twice, each arrow at the outer end; the reader's left is at smaller l
        A.board(st, M, f"exit_pair_{k}", PAIR_S, CENTRE + side * OLD_WIDE / 2, PAIR_TOP - OLD_HIGH / 2, {1: A.Face("up", end=side, apart=True, tall=1.15, broad=0.78)}, color=A.PALE, hang=ceiling_at(PAIR_S), **old)
    row = (A.Face("down_left", "East Bay"), A.Face("up", "Geneva Ave", both=True), A.Face("right", "Millbrae", plane=True, spread=1.45, plane_size=1.3))  # [FIT] signs_1215/sign_pairs.py
    for k, face in enumerate(row):
        A.board(st, M, f"row_{k}", ROW_S, CENTRE + (k - 1) * OLD_WIDE, ROW_TOP - OLD_HIGH / 2, {1: face}, hang=ceiling_at(ROW_S), **old)
    pier = 426.5  # [FILM] frame 26915: the system map and a lit EXIT over it on the pier under escalator 2
    (w, h), top = G.SIZE["map"], 3.25
    K.box(st, "pier_map", (pier - 0.07, pier), (CENTRE - w / 2 - 0.05, CENTRE + w / 2 + 0.05), (top - h - 0.04, top + 0.04), M.trim)
    K.picture(st, "pier_map_face", (st.x(pier) - 0.075, CENTRE + w / 2, top), (0, -w, 0), (0, 0, -h), M.boards, uv=G.uv("map"))
    A.board(st, M, "pier_exit", pier - 0.04, CENTRE, 3.49, {-1: A.Face("up", end=1, apart=True)}, half=0.04, wide=1.0, high=0.26)  # [PHOTO platform 3]


def seats_and_cases(st: K.Station, M) -> None:
    """Benches, bins, the free-standing map case and the two kiosks."""
    for i, (s, long) in enumerate(BENCHES):  # [PHOTO bench, 2018] a granite slab on two set-back concrete plinths
        D.slab_bench(st, f"bench_{i}", s, CENTRE, PLAT, long, M.stone, M.concrete, depth=0.64 if long > 3 else 0.50, seat=0.48)
    for i, s in enumerate(BINS):
        K.cylinder(st, f"bin_{i}", s, 6.35, (PLAT, PLAT + 0.85), 0.27, M.trim, 12)
        K.cylinder(st, f"bin_{i}_lid", s, 6.35, (PLAT + 0.85, PLAT + 0.95), 0.29, M.galv, 12, caps=True)
    s, l = MAP_CASE
    w, h = G.SIZE["map"]
    K.box(st, "case_frame", (s - 0.08, s + 0.08), (l - w / 2 - 0.06, l + w / 2 + 0.06), (2.10 - 0.06, 2.10 + h + 0.06), M.trim)
    for k, x in enumerate((l - w / 2, l + w / 2)):
        K.box(st, f"case_leg_{k}", (s - 0.04, s + 0.04), (x - 0.04, x + 0.04), (PLAT, 2.06), M.trim, drop="z- z+")
    for f in (-1, 1):
        K.picture(st, f"case_map_{f}", (st.x(s) + f * 0.085, l - f * w / 2, 2.10 + h), (0, f * w, 0), (0, 0, -h), M.boards, uv=G.uv("map"))
    s0, s1, l0, l1, top = KIOSK_STONE
    K.box(st, "kiosk_stone", (s0, s1), (l0, l1), (PLAT, top - 0.12), M.kiosk, drop="z-")  # [FILM] frame 26965: pale beige stone, not the floor's marble
    K.box(st, "kiosk_foot", (s0 - 0.06, s1 + 0.06), (l0 - 0.06, l1 + 0.06), (PLAT, PLAT + 0.20), M.kiosk, drop="z-")  # [FILM] frame 26965: a wider foot course
    K.box(st, "kiosk_cap", (s0 - 0.05, s1 + 0.05), (l0 - 0.05, l1 + 0.05), (top - 0.12, top), M.kiosk)
    for k, l in enumerate((l0 - 0.02, l1)):
        Doors.door(st, M, f"kiosk_doors_{k}", (s0 + 1.5, l0 if k == 0 else l1, PLAT + 0.25), (-1, 1)[k], M.beige, Doors.CABINET, wide=1.10, high=1.55)
        K.box(st, f"kiosk_phone_{k}", (s0 + 0.3, s0 + 0.65), (l - 0.03, l + 0.05), (PLAT + 1.0, PLAT + 1.6), M.trim)
    s0, s1, l0, l1 = KIOSK
    K.box(st, "booth", (s0, s1), (l0, l1), (PLAT, PLAT + 2.5), M.beige, drop="z-")
    Doors.door(st, M, "booth_door", (s0 - 0.004, l0 + 0.75, PLAT + 0.05), -1, M.grey, Doors.PLAIN, across=True, wide=0.82, high=2.02)


def poles(st: K.Station, M) -> None:
    """[FILM][PHOTO north end] steel poles on the island's middle, each with two flat lamps on a cross arm."""
    for s in B.POLES:
        K.cylinder(st, f"pole_{s:.0f}", s, CENTRE, (PLAT, PLAT + 6.0), 0.07, M.galv, 12)
        K.box(st, f"pole_base_{s:.0f}", (s - 0.15, s + 0.15), (CENTRE - 0.15, CENTRE + 0.15), (PLAT, PLAT + 0.05), M.galv, drop="z-")
        K.box(st, f"pole_arm_{s:.0f}", (s - 0.03, s + 0.03), (CENTRE - 0.55, CENTRE + 0.55), (PLAT + 5.96, PLAT + 6.02), M.galv)
        for k, l in enumerate((CENTRE - 0.50, CENTRE + 0.50)):
            K.box(st, f"pole_head_{s:.0f}_{k}", (s - 0.16, s + 0.16), (l - 0.28, l + 0.28), (PLAT + 5.86, PLAT + 5.96), M.housing)
            K.box(st, f"pole_lamp_{s:.0f}_{k}", (s - 0.12, s + 0.12), (l - 0.24, l + 0.24), (PLAT + 5.85, PLAT + 5.86), M.tube, crisp=True)


def emergency_stair(st: K.Station, M) -> None:
    """[FILM] the open steel stair at the north end: up to a landing at the headwall, back over itself to a second
    one, then up to the street, with its red sign facing the platform."""
    steel = M.galv
    parts = SimpleNamespace(**{**vars(M), "stair": steel, "fascia": steel, "handrail": steel})
    up = [PLAT + sum(STEPS[:k + 1]) * S.RISER for k in range(3)]
    flights = ((STAIR_FOOT, 1, STAIR_E, PLAT, up[0]), (LANDING[0], -1, STAIR_W, up[0], up[1]), (UPPER_S[1], 1, STAIR_E, up[1], up[2]))
    ends = [S.stair(st, parts, f"exit_{k}", foot, d, l, top - 1e-4, u0=u0, cheek=steel, rail=steel) for k, (foot, d, l, u0, top) in enumerate(flights)]
    wide = (STAIR_W[0], STAIR_E[1])
    K.box(st, "exit_landing_0", LANDING, wide, (up[0] - 0.18, up[0]), steel)
    K.box(st, "exit_landing_1", UPPER_S, wide, (up[1] - 0.18, up[1]), steel)
    K.box(st, "exit_landing_1b", (UPPER_S[1], ends[1]), STAIR_W, (up[1] - 0.18, up[1]), steel)
    for k, (s, l, top) in enumerate([(s, l, up[0]) for s in LANDING for l in wide] + [(UPPER_S[0], l, up[1]) for l in wide] + [(ends[1], STAIR_W[0], up[1])]):
        K.box(st, f"exit_post_{k}", (s - 0.06, s + 0.06), (l - 0.06, l + 0.06), (PLAT, top + 1.0), steel, drop="z-")
    for k, (a, b, u) in enumerate((((LANDING[0], wide[0]), (LANDING[1], wide[0]), up[0]), ((LANDING[1], wide[0]), (LANDING[1], wide[1]), up[0]),
                                   ((LANDING[0], wide[1]), (LANDING[1], wide[1]), up[0]), ((UPPER_S[0], wide[0]), (ends[1], wide[0]), up[1]),
                                   ((UPPER_S[0], wide[0]), (UPPER_S[0], wide[1]), up[1]), ((UPPER_S[0], wide[1]), (UPPER_S[1], wide[1]), up[1]))):
        for j, high in enumerate((0.5, 1.0)):
            K.pipe(st, f"exit_rail_{k}_{j}", [(st.x(a[0]), a[1], u + high), (st.x(b[0]), b[1], u + high)], 0.022, steel)
    Y.emergency(st, M, "exit_sign", UPPER_S[0] - 0.01, CENTRE, up[1] - 0.20, -1)


def south_box_lamp(st: K.Station, M) -> None:
    """[CABCAM] the lit fitting on the south box's ceiling, over our track, just inside the mouth."""
    mid = (B.BOX_L + B.BOX_R) / 2
    K.box(st, "box_tube_south", (B.SOUTH_LAMP - 0.6, B.SOUTH_LAMP + 0.6), (mid - 0.15, mid + 0.15), (B.BOX_TOP - 0.08, B.BOX_TOP - 0.02), M.tube, crisp=True)


def north_gate(st: K.Station, M) -> None:
    """[FILM] the white gate and danger sign at the platform's end, and the lamp in the tunnel beyond."""
    K.box(st, "box_tube", (B.BOX_LAMP - 0.6, B.BOX_LAMP + 0.6), (B.BOX_L - 0.10, B.BOX_L - 0.04), (3.05, 3.11), M.tube, crisp=True)  # frame 27500
    x = st.x(B.PLAT_1 + 0.15)
    a, b, walk = B.EDGE + 0.05, B.BOX_L - 0.05, B.WALK
    K.pipe(st, "gate", [(x, a, walk), (x, a, walk + 1.1), (x, b, walk + 1.1), (x, b, walk)], 0.025, M.paint)
    w, h = G.SIZE["danger"]
    K.picture(st, "danger_sign", (x - 0.03, B.BOX_L - 0.15, walk + 1.05), (0, -w, 0), (0, 0, -h), M.boards, uv=G.uv("danger"))
    # its back, plain white, 2 mm behind it: seen through the gate by trains coming in from Glen Park. It stops 4 cm short
    # of the sheet's track-side edge, where the cars pass 1.7 cm from it and the sweep wants 5 (clearance.test.js)
    K.picture(st, "danger_sign_back", (x - 0.028, B.BOX_L - 0.15 - w + 0.04, walk + 1.05), (0, w - 0.04, 0), (0, 0, -h), M.paint)


def build(st: K.Station, M) -> None:
    for part in (adverts, ledge_signs, hanging, seats_and_cases, poles, emergency_stair, north_gate, south_box_lamp):
        part(st, M)


if __name__ == "__main__":  # no Blender needed: nothing that stands on the floor is inside anything else
    stands = [(s - n / 2, s + n / 2) for s, n in BENCHES if n > 3] + [KIOSK_STONE[:2], KIOSK[:2], (MAP_CASE[0] - 0.1, MAP_CASE[0] + 0.1), (STAIR_FOOT, LANDING[1])]
    stands += [(s - 0.15, s + 0.15) for s in B.POLES] + [(c.foot, W.stair_top(c)) for c in W.STAIRS[:1]] + [(W.LIFT[0][0], W.LIFT_CABINET[0][1])]
    stands += [tuple(sorted((c.foot - c.d * 2.0, c.wall_to))) for c in (*W.STAIRS, *W.ESCALATORS)][1:]
    stands.sort()
    assert all(a[1] < b[0] for a, b in zip(stands, stands[1:])), [p for p in zip(stands, stands[1:]) if p[0][1] >= p[1][0]]
    assert abs(PLAT + sum(STEPS) * S.RISER - B.WALL_TOP) < 0.1 and B.CAN_OUT < STAIR_W[0] and STAIR_E[1] < 2 * CENTRE - B.CAN_OUT
    assert WAY_TOP + 0.03 < B.CAN_BOT and WAY_TOP - 2 * Y.ROW - PLAT > 2.1, "a direction board runs into the canopies or hangs too low to walk under"
    assert min(PAIR_TOP, ROW_TOP) - OLD_HIGH > B.CAN_TOP, "a canopy hides an exit board"
    assert DARK_LEDGE[-1] + dark_boards.BOARDS["BALBOA PARK"].wide * A.INCH / 2 < HUNG_LIT - lit_boards.WIDE / 2, "the hung board hides a dark one"
    assert rod_end(2.9, 3.8, 5.5) < 4 and rod_end(6.3, 3.8, 5.5) < 4 and rod_end(4.2, 3.8, 5.5) == rod_end(2.9, 4.6, 5.5) == 5.5
    assert UPPER_S[1] + STEPS[2] * S.TREAD <= B.PORTAL_N
    print("balboa_fittings: self-check passed")
