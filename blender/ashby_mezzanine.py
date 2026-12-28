"""The mezzanine at Ashby: the decks over the platform and the tracks, the two climbs up to them, the windows over the
Millbrae-bound track, and the fare hall behind the other wall (build_station_ashby.py).

Places are metres north of the platform's southern end (SOUTH). They were read off slit scans of both Cab Cam passes, with the
door pads on the platform edge, 10.67 m apart, as the ruler (data/stations/climbs_1215/ashby/plan.md); about 2 m either way.

Sources:
  [CABCAM]  BART's 2025 Cab Cam, yYVpPqd66FA from 359.4 s (northbound) and 75uZBphGvhE from 85.4 s (southbound): a deck from wall
            to wall at 62 to 82 m, then both tracks open, a bridge from wall to wall at 95 to 102 m, then a deck over the
            island only, as far as the northern climb. The southern climb's foot is its southern end.
  [PHOTO]   Commons, data/reference/stations/ashby/SOURCES.md. "Ashby station October 2012", looking south from the bridge: a stair
            between two escalators goes down toward the first deck, whose edge is a deep concrete beam under a light rail; on
            the right the windows, on the left openings between concrete piers into the fare hall, with a rail where the track
            is open below. "Walkways to platform ... March 2018": two walkways beside a hole over the island's middle.
            "Walkway to fare mezzanine", "Fare mezzanine": the hall's slatted ceiling, columns and gates.
            "Elevators": a steel lift shaft, and a concrete shaft with a large dark pane.
            "Southbound train", "December 2010": the climb's sides, upright tan bricks under a wide steel parapet; windows of
            four lights with one cross bar, deep in pale frames, above a wide dark ledge.
  [MAP]     BART's station map (https://www.bart.gov/sites/default/files/documents/station/Ashby.pdf): the climbs are 42 m apart
            and the elevator is 66 m from the southern end.
  [TEXT]    https://subwaynut.com/california/bart/ashby/index.php: windows on the Millbrae side, the fare gates beside the
            Richmond-bound track and parallel to it.
  [SRC]     station_fittings.py, station_concourse.py: steps, escalator slope, guard height.
  [GUESS]   the fare hall's depth and what stands in it, the columns' places, the concrete shaft's place.

Self-check, no Blender needed: python3 blender/ashby_mezzanine.py
"""
from __future__ import annotations

import math
from types import SimpleNamespace

import ashby_ends as E
import ashby_signs as AS
import hall_fittings as H
import station_concourse as C
import station_down as D
import station_fittings as F
import station_kit as K
from north_berkeley_climbs import balusters

PLAT = 1.07  # [SRC]
SOUTH = 27892.70  # the platform's southern end
MIDDLE = SOUTH + 114.15
RISERS = 20
DECK_U = PLAT + RISERS * F.RISER  # 3.56 m over the platform: one flight by the code, and the height the photos' eye gives
THICK = 0.5  # its underside clears the trains: 4.13 m over the rail
SLAB = 0.16  # the floor itself; the rest of THICK is the long beams under it
BEAM = 0.1  # the edge beams hang this far under it, 4.03 m over the rail (station_open.check_clear wants 4.0)
KERB, KERB_W = 0.25, 0.25  # [PHOTO]
ESC_OFF, ESC_W, STAIR_W = 1.5, 1.3, 1.6  # the southern climb: a stair between two escalators [PHOTO]
CLIMB_HALF = ESC_OFF + ESC_W / 2
# [PHOTO] "Ashby station platform from escalator, March 2018", from the top of the northern climb: one escalator alone in the
# middle of the island, nothing beside it
ESCALATORS = {"south": (-ESC_OFF, ESC_OFF), "north": (0.0,)}
HALF = {"south": CLIMB_HALF, "north": ESC_W / 2}  # each climb's half width, to the outside of its tiled sides
ESC_RUN = F.ESC_LANDING + (DECK_U - PLAT) / F.ESC_SLOPE
MAIN, BRIDGE = (SOUTH + 62.0, SOUTH + 82.0), (SOUTH + 95.0, SOUTH + 102.5)  # [CABCAM] the two decks from wall to wall
LANDING = (SOUTH + 127.0, SOUTH + 130.2)  # [CABCAM] where the northern climb arrives
TOPS = {"south": BRIDGE[0], "north": LANDING[1]}
RISES = {"south": 1, "north": -1}  # [CABCAM] both feet point away from the middle: +1 climbs toward Richmond
FEET = {name: TOPS[name] - RISES[name] * ESC_RUN for name in TOPS}
WALKWAY = (1.6, 4.0)  # [PHOTO] the two walkways, metres either side of the island's middle
COLUMNS = tuple(SOUTH + x for x in (80.5, 99.0, 109.0, 119.0, 128.6))  # [PHOTO] broad piers under the decks, [GUESS] places
ELEVATOR = (SOUTH + 64.5, SOUTH + 67.5)  # [MAP]
PANE_SHAFT = (SOUTH + 72.5, SOUTH + 75.5)  # [PHOTO] the concrete shaft with the dark pane
BAY, FIRST_BAY, BAYS = 6.17, SOUTH + 63.0, 15  # [CABCAM, PHOTO] the piers stand about 20 ft apart
BAY_W = 4.5  # the opening between two piers
DOOR_BAY = 5  # [PHOTO] the sixth is glass doors at the bridge's end
SILL, HEAD, APRON = PLAT + 3.72, PLAT + 5.85, PLAT + 3.22  # [PHOTO] the window, and the sunk panel under it
PANE_W, WINDOW_DEEP = 3.9, 0.8  # [PHOTO] the panes are narrower than the opening: the sides splay
HALL_BAYS = 6  # [PHOTO] the openings to the fare hall are in the same bays of the other wall
HALL, HALL_DEEP, PIER = (SOUTH + 61.0, SOUTH + 103.0), 12.0, 0.45
GATE_LINE = 5.2  # the fare gates stand this far into the hall
DAYLIGHT = (0.42, 0.66, 1.0)  # [PHOTO] October 2012, March 2018: the sky through the windows is blue beside the lamps
# [PHOTO] "Walkways to platform", March 2018: the Exit boards over the walkway read up arrow, exit symbol, word, and by the bridge
# left arrow, exit symbol, word, each set from its arrow's end with about a third of the board empty. The way into the hall is
# the glass doors at the bridge's end (DOOR_BAY): on the right at the southern climb's top, straight on from the northern one.
EXIT_ARROWS = {"south": ("right", "right"), "north": ("up", "left")}  # (arrow, the end the row starts from)
EXIT_WIDE = C.EXIT_WIDE + 12 * 0.0254  # the arrow adds one pitch to the row (way_boards.PITCH, 8.2 in); the board keeps its third

Rect = tuple[float, float, float, float]  # s0, s1, l0, l1


def bays(count: int = BAYS) -> list[tuple[float, float]]:
    return [(FIRST_BAY + k * BAY, FIRST_BAY + k * BAY + BAY_W) for k in range(count)]


def decks(L) -> list[Rect]:
    """L is the builder's layout(). Pieces that touch make one floor."""
    near, far = WALKWAY
    return [(*MAIN, L.up_r, L.up_l), (*BRIDGE, L.up_r, L.up_l),
            (BRIDGE[1], LANDING[0], L.mid - far, L.mid - near), (BRIDGE[1], LANDING[0], L.mid + near, L.mid + far),
            (*LANDING, L.mid - far, L.mid + far)]


def _minus(span: tuple[float, float], gaps: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out, at = [], span[0]
    for a, b in sorted(gaps):
        if a > at + 1e-6:
            out.append((at, min(a, span[1])))
        at = max(at, b)
    return [*out, (at, span[1])] if at < span[1] - 1e-6 else out


def open_edges(L) -> list[tuple[tuple[float, float], tuple[float, float], int, int]]:
    """The decks' edges that need a kerb and a rail: (s, s), (l, l), and which way is in (along s, along l).
    An edge against another deck, a wall or the top of a climb is left open."""
    rects, out = decks(L), []
    for k, (s0, s1, l0, l1) in enumerate(rects):
        rest = rects[:k] + rects[k + 1:]
        for s, inward in ((s0, 1), (s1, -1)):
            gaps = [(r[2], r[3]) for r in rest if abs((r[1] if inward > 0 else r[0]) - s) < 1e-6]
            gaps += [(L.mid - HALF[c], L.mid + HALF[c]) for c in TOPS if abs(TOPS[c] - s) < 1e-6 and RISES[c] == inward]
            out += [((s, s), span, inward, 0) for span in _minus((l0, l1), gaps)]
        for l, inward in ((l0, 1), (l1, -1)):
            if min(abs(l - L.up_r), abs(l - L.up_l)) < 1e-6:
                continue
            gaps = [(r[0], r[1]) for r in rest if abs((r[3] if inward > 0 else r[2]) - l) < 1e-6]
            out += [(span, (l, l), 0, inward) for span in _minus((s0, s1), gaps)]
    return out


def open_hall() -> list[tuple[float, float]]:
    """The parts of the hall's openings with no deck before them: they have a kerb and a rail."""
    return [(max(a, MAIN[1]), min(b, BRIDGE[0])) for a, b in bays(HALL_BAYS) if b > MAIN[1] and a < BRIDGE[0]]


def obstacles(L) -> list[tuple[float, float, float, float]]:
    """What stands on the platform, for the people."""
    out = [(*sorted((TOPS[c], FEET[c])), L.mid - HALF[c], L.mid + HALF[c]) for c in FEET]
    out += [(s - 0.3, s + 0.3, L.mid - 0.75, L.mid + 0.75) for s in COLUMNS]
    return [*out, (*ELEVATOR, L.mid - 1.2, L.mid + 1.2), (*PANE_SHAFT, L.mid - 1.4, L.mid + 1.4)]


def lamp_free() -> tuple[float, float]:
    """The lamp posts are as tall as the decks: none from the main deck to the northern climb."""
    return MAIN[0] - 1.0, FEET["north"] + 4.0


def benches() -> list[float]:
    """[PHOTO] December 2010: people sit round a column under the walkways."""
    return [s + d for s in COLUMNS[2:4] for d in (-1.2, 1.2)]


# ================================================================ Blender

def _decks(st: K.Station, M, L) -> None:
    under = DECK_U - THICK
    for k, (s0, s1, l0, l1) in enumerate(decks(L)):
        wide = k < 2
        K.box(st, f"deck_{k}", (s0, s1), (l0, l1), (DECK_U - SLAB if wide else under, DECK_U - 0.01), M.fascia, (3.0, 1.5), drop="z-" if wide else "")
        C.sheet(st, f"deck_{k}_tiles", [(s0, l0, DECK_U), (s1, l0, DECK_U), (s1, l1, DECK_U), (s0, l1, DECK_U)], ((s0 + s1) / 2, (l0 + l1) / 2, 99.0), M.floor, tile=L.tile)
        if wide:  # [CABCAM] pale and bright underneath: long beams, with the lamps lying across between them
            inner = (s0 + KERB_W, s1 - KERB_W)
            E.beamed(st, M, f"deck_{k}_under", inner, (l0, l1), (under, DECK_U - SLAB), M.reveal, inner, rows=4, power=20.0, beam=M.reveal)
    for k, (s, l, along, across) in enumerate(open_edges(L)):
        beam_s = s if s[1] - s[0] > 1e-6 else tuple(sorted((s[0], s[0] + along * KERB_W)))
        beam_l = l if l[1] - l[0] > 1e-6 else tuple(sorted((l[0], l[0] + across * KERB_W)))
        K.box(st, f"deck_kerb_{k}", beam_s, beam_l, (under - BEAM, DECK_U + KERB), M.fascia, (3.0, 1.5))
        a, b = (s[0] + along * KERB_W / 2, l[0] + across * KERB_W / 2), (s[1] + along * KERB_W / 2, l[1] + across * KERB_W / 2)
        balusters(st, M.handrail, f"deck_rail_{k}", [(*a, DECK_U + KERB), (*b, DECK_U + KERB)], C.GUARD - KERB, crisp=True)
    for k, s in enumerate(COLUMNS):
        K.box(st, f"deck_column_{k}", (s - 0.3, s + 0.3), (L.mid - 0.75, L.mid + 0.75), (PLAT, under - BEAM), M.fascia, (3.0, 1.5), drop="z- z+")
        K.box(st, f"deck_crossbeam_{k}", (s - 0.3, s + 0.3), (L.mid - WALKWAY[1], L.mid + WALKWAY[1]), (under - 0.45, under + 0.01), M.fascia, (3.0, 1.5))


def _climb(st: K.Station, M, L, name: str) -> None:
    import way_boards as Way
    foot, end, d = FEET[name], TOPS[name], RISES[name]
    xs = (0.0, F.ESC_LANDING, (ESC_RUN + F.ESC_LANDING) / 2, ESC_RUN)
    line = F._incline(foot, d, PLAT, F.ESC_SLOPE, F.ESC_LANDING)
    brown = SimpleNamespace(**{**vars(M), "steel": M.parapet_steel})  # [PHOTO] October 2012: its sides are the same dull steel
    for k, off in enumerate(ESCALATORS[name]):
        F.escalator(st, brown, f"escalator_{name}_{k}", foot, d, (L.mid + off - ESC_W / 2, L.mid + off + ESC_W / 2), DECK_U, base=True, glass=False)
    half = HALF[name]
    for k, side in enumerate((-1, 1)):  # [PHOTO] "Southbound train": the outer sides are bricked up to the steps, with smooth steel over them
        skin = tuple(sorted((L.mid + side * half, L.mid + side * (half + 0.03))))
        F._band(st, f"tiled_side_{name}_{k}", foot, d, line, xs, -20.0, 0.0, skin, M.tiles, floor=PLAT - 0.01)
        parapet = tuple(sorted((L.mid + side * (half - 0.11), L.mid + side * (half + 0.045))))
        F._band(st, f"steel_side_{name}_{k}", foot, d, line, xs, -0.05, F.ESC_RAIL - 0.05, parapet, M.parapet_steel)
    if len(ESCALATORS[name]) > 1:  # the stair between the two
        F.stair(st, M, f"stair_{name}", end - d * RISERS * F.TREAD, d, (L.mid - STAIR_W / 2, L.mid + STAIR_W / 2), DECK_U - 1e-4, cheek=M.parapet_steel, base=True)
    _sign_frame(st, M, L, name, foot - d * 1.6)
    arrow, start = EXIT_ARROWS[name]
    exit_row = Way.Row(Way.GREEN, "Exit", ("exit",), arrow, start, boxed=True)  # read by those coming up
    Way.board(st, M, f"exit_{name}", {-d: (exit_row,)}, end + d * 2.0, L.mid, DECK_U + 2.2, wide=EXIT_WIDE, hang=lambda _s, _l: DECK_U + 2.95)


def _sign_frame(st: K.Station, M, L, name: str, s: float) -> None:
    """[PHOTO] "Platform from fare mezzanine": a brown steel frame across the island before the climb. It carries the board for
    both tracks, read on the way down, and a departure board on each side."""
    import station_open as O
    u = PLAT + 2.55
    for k, off in enumerate((-1.1, 1.1)):
        K.box(st, f"frame_{name}_post_{k}", (s - 0.06, s + 0.06), (L.mid + off - 0.06, L.mid + off + 0.06), (PLAT, u + 0.42), M.frame, drop="z-")
        O.led_board(st, M, f"frame_{name}_led_{k}", s, tuple(sorted((L.mid + off * 1.2, L.mid + off * 2.9))), u + 0.02, u + 0.42)
    K.box(st, f"frame_{name}_beam", (s - 0.07, s + 0.07), (L.mid - 3.3, L.mid + 3.3), (u + 0.42, u + 0.54), M.frame)
    AS.frame_boards(st, M, f"frame_{name}", s, L.mid, u, RISES[name], (L.mid - 1.1, L.mid + 1.1))


def wall_pieces(side: str, a: float, b: float, foot: float, top: float) -> list[tuple[float, float, float, float]]:
    """(s from, s to, u from, u to) of the concrete round the openings in one upper wall, from a to b and foot to top: the
    windows in the left wall ("l"), the way to the gates in the right."""
    holes = bays() if side == "l" else bays(HALL_BAYS)
    sills = [DECK_U if side == "r" or k == DOOR_BAY else SILL for k in range(len(holes))]
    edges = [a, *[x for hole in holes for x in hole], b]
    return [(a, b, HEAD, top), *[(x, y, foot, HEAD) for x, y in zip(edges[::2], edges[1::2])],
            *[(*hole, foot, sill) for hole, sill in zip(holes, sills)]]


def _windows(st: K.Station, M, L) -> None:
    """[PHOTO] daylight over the Millbrae-bound track: panes far back between splayed concrete sides, piers between the bays."""
    w, back = L.up_l, L.up_l + WINDOW_DEEP
    for k, (s0, s1) in enumerate(bays()):
        u0 = DECK_U if k == DOOR_BAY else SILL
        mid, in_ = (s0 + s1) / 2, (BAY_W - PANE_W) / 2
        a, b, inside = s0 + in_, s1 - in_, (mid, w + 0.3, (u0 + HEAD) / 2)
        C.sheet(st, f"window_{k}", [(a, back, u0), (b, back, u0), (b, back, HEAD), (a, back, HEAD)], inside, M.window, crisp=True)
        for j, (p, q) in enumerate((((s0, a, u0), (s1, b, u0)), ((s0, a, HEAD), (s1, b, HEAD)), ((s0, a, u0), (s0, a, HEAD)), ((s1, b, u0), (s1, b, HEAD)))):
            C.sheet(st, f"window_{k}_side_{j}", [(p[0], w, p[2]), (q[0], w, q[2]), (q[1], back, q[2]), (p[1], back, p[2])], inside, M.reveal)
        for j in range(5):  # four lights; at the doors, four leaves
            x = a + PANE_W * j / 4
            K.box(st, f"window_{k}_bar_{j}", (x - 0.035, x + 0.035), (back - 0.08, back), (u0, HEAD), M.bar, drop="z- z+")
        for j, u in enumerate((u0, u0 + (HEAD - u0) * 0.38, HEAD - 0.07)):
            K.box(st, f"window_{k}_rail_{j}", (a, b), (back - 0.07, back), (u, u + 0.07), M.bar)
        sky = K.bake_lamp(st, f"L_window_{k}", "AREA", (st.x(mid), back - 0.12, (u0 + HEAD) / 2), 280.0, DAYLIGHT, shape="RECTANGLE", size=PANE_W, size_y=HEAD - u0)
        sky.rotation_euler = (-math.pi / 2, 0.0, 0.0)  # faces the tracks
    _frames(st, M, w)


def _frames(st: K.Station, M, w: float) -> None:
    """The raised concrete round every bay of the window wall: a pier on each side from the ledge to the vault, a sill bar."""
    proud, half = 0.14, (BAY - BAY_W) / 4 - 0.008
    for k, (s0, s1) in enumerate(bays()):
        for j, x in enumerate((s0 - half, s1 + half)):
            K.box(st, f"pier_{k}_{j}", (x - half, x + half), (w - proud, w), (APRON, HEAD + 0.45), M.reveal, (3.0, 1.5), drop="y+ z- z+")
        if k != DOOR_BAY:
            K.box(st, f"sill_{k}", (s0, s1), (w - proud, w), (APRON, APRON + 0.10), M.reveal, (3.0, 1.5), drop="y+")
            K.box(st, f"lip_{k}", (s0, s1), (w - 0.06, w), (SILL - 0.08, SILL), M.reveal, (3.0, 1.5), drop="y+")


def _hall(st: K.Station, M, L) -> None:
    """[PHOTO] the fare hall behind the wall beside our track: tiled, with a slatted, beamed ceiling full of lamps."""
    (s0, s1), w, back, top = HALL, L.up_r, L.up_r - HALL_DEEP, HEAD + 0.45
    inside = ((s0 + s1) / 2, w - HALL_DEEP / 2, DECK_U + 1.0)
    C.sheet(st, "hall_floor", [(s0, w, DECK_U), (s1, w, DECK_U), (s1, back, DECK_U), (s0, back, DECK_U)], inside, M.floor, tile=L.tile)
    for tag, quad in (("back", [(s0, back, DECK_U), (s1, back, DECK_U), (s1, back, top), (s0, back, top)]),
                      ("south", [(s0, w, DECK_U), (s0, back, DECK_U), (s0, back, top), (s0, w, top)]),
                      ("north", [(s1, w, DECK_U), (s1, back, DECK_U), (s1, back, top), (s1, w, top)])):
        C.sheet(st, f"hall_{tag}", quad, inside, M.tiles if tag == "back" else M.corrugated)
    E.beamed(st, M, "hall_ceiling", (s0, s1), (back, w - PIER), (HEAD + 0.05, top), M.slats, (s0, s1), power=34.0)
    edges = [s0, *[x for bay in bays(HALL_BAYS) for x in bay], s1]
    for k, (a, b) in enumerate(zip(edges[::2], edges[1::2])):  # the piers between the openings; the wall is their face on the track side
        K.box(st, f"hall_pier_{k}", (a, b), (w - PIER, w), (DECK_U, HEAD), M.fascia, (3.0, 1.5), drop="y+ z- z+")
    K.box(st, "hall_lintel", (s0, s1), (w - PIER, w), (HEAD, top), M.fascia, (3.0, 1.5), drop="y+ z+")
    for k, (a, b) in enumerate(open_hall()):
        K.box(st, f"hall_kerb_{k}", (a, b), (w - KERB_W, w + 0.002), (DECK_U - 0.01, DECK_U + KERB), M.fascia, (3.0, 1.5), drop="z-")
        balusters(st, M.handrail, f"hall_rail_{k}", [(a, w - KERB_W / 2, DECK_U + KERB), (b, w - KERB_W / 2, DECK_U + KERB)], C.GUARD - KERB, crisp=True)
    _fare_line(st, M, w - GATE_LINE, back, top)


def _fare_line(st: K.Station, M, line: float, back: float, top: float) -> None:
    h = SimpleNamespace(**{**vars(H.finishes()), "steel": M.steel})  # [PHOTO] the gates are bright brushed steel
    columns = [FIRST_BAY + BAY_W + (BAY - BAY_W) / 2 + BAY * k for k in (0, 2, 4)]  # in line with every second pier
    for k, s in enumerate(columns):
        K.box(st, f"hall_column_{k}", (s - 0.45, s + 0.45), (line - 0.45, line + 0.45), (DECK_U, top), M.corrugated, (2.0, 2.0), drop="z- z+")
    D.fare_gates(st, h, "fare", line, (columns[0] + 0.8, columns[1] - 0.6), DECK_U, along_s=False)
    for k, (a, b) in enumerate(((HALL[0], columns[0] - 0.45), (columns[1] + 0.45, columns[2] - 0.45), (columns[2] + 0.45, HALL[1]))):
        balusters(st, M.handrail, f"hall_fence_{k}", [(a, line, DECK_U), (b, line, DECK_U)], C.GUARD, crisp=True)
    D.ticket_machines(st, h, "tickets", (columns[1] + 1.0, columns[1] + 6.4), back + 0.05, 1, DECK_U)
    H.street_doors(st, M, "street", columns[0] + 5.0, back, 1, DECK_U, 5, M.window)
    sky = K.bake_lamp(st, "L_street", "AREA", (st.x(columns[0] + 5.0), back + 0.15, DECK_U + 1.2), 200.0, DAYLIGHT, shape="RECTANGLE", size=5.0, size_y=2.2)
    sky.rotation_euler = (math.pi / 2, 0.0, 0.0)


def _pane_shaft(st: K.Station, M, L) -> None:
    """[PHOTO] "Elevators": a rough concrete shaft up to the vault, a large dark pane in the faces people pass on the deck."""
    (a, b), l0, l1 = PANE_SHAFT, L.mid - 1.4, L.mid + 1.4
    K.box(st, "pane_shaft", (a, b), (l0, l1), (PLAT, HEAD + 0.75), M.fascia, (3.0, 1.5), drop="z- z+")
    K.box(st, "pane_shaft_cap", (a - 0.2, b + 0.2), (l0 - 0.2, l1 + 0.2), (HEAD + 0.1, HEAD + 0.5), M.fascia, (3.0, 1.5))
    for k, (l, out) in enumerate(((l0, -1), (l1, 1))):
        K.box(st, f"pane_shaft_pane_{k}", (a + 0.35, b - 0.35), tuple(sorted((l, l + out * 0.02))), (DECK_U + 0.45, HEAD - 0.1), M.dark_glass, crisp=True)
        K.box(st, f"pane_shaft_sill_{k}", (a, b), tuple(sorted((l, l + out * 0.12))), (DECK_U, DECK_U + 0.4), M.fascia, (3.0, 1.5), drop="z-")


def build(st: K.Station, M, L) -> None:
    """After the walls and the vault."""
    _windows(st, M, L)
    _hall(st, M, L)
    _decks(st, M, L)
    for name in FEET:
        _climb(st, M, L, name)
    H.shaft(st, M, H.finishes(), "elevator", ELEVATOR, (L.mid - 1.2, L.mid + 1.2), DECK_U + 2.75, [(PLAT, 1), (DECK_U, 1)], M.steel, seams=True)
    _pane_shaft(st, M, L)
    AS.deck_boards(st, M, "deck_exit", MAIN[0] + 0.6, L.mid, DECK_U - THICK - BEAM, -1)


def self_check() -> None:
    L = SimpleNamespace(right=1.66, left=10.16, mid=5.91, up_r=-2.7, up_l=14.52)
    assert DECK_U - THICK - BEAM > 4.0, "a train would touch the decks"
    assert _minus((0.0, 10.0), [(2.0, 3.0), (2.5, 4.0), (9.0, 12.0)]) == [(0.0, 2.0), (4.0, 9.0)] and _minus((0.0, 1.0), [(0.0, 1.0)]) == []
    edges = open_edges(L)
    for c in FEET:  # nothing across the top of a climb
        assert not any(abs(s[0] - TOPS[c]) < 1e-6 and s[0] == s[1] and l[0] < L.mid < l[1] for s, l, _, _ in edges), c
    rects = decks(L)
    for s, l, _, _ in edges:  # and no rail between two decks
        sides = []
        for d in (-0.01, 0.01):
            s_mid, l_mid = (s[0] + s[1]) / 2 + (d if s[0] == s[1] else 0), (l[0] + l[1]) / 2 + (d if l[0] == l[1] else 0)
            sides.append(sum(r[0] < s_mid < r[1] and r[2] < l_mid < r[3] for r in rects))
        assert sorted(sides) == [0, 1], (s, l)
    assert FEET["south"] < TOPS["south"] < TOPS["north"] < FEET["north"], "both climbs go up toward the middle"
    blocks = sorted(obstacles(L))
    assert all(a[1] < b[0] for a, b in zip(blocks, blocks[1:])), "things on the platform stand apart"
    assert all(min(abs(s - x) for x in COLUMNS) > 0.3 + 0.46 for s in benches())
    assert abs(bays()[-1][1] - (SOUTH + 153.9)) < 0.1 and MAIN[0] < bays()[0][0] and len(open_hall()) == 3
    print(f"ashby_mezzanine: self-check passed, {len(edges)} open edges; feet " + ", ".join(f"{c} {FEET[c] - SOUTH:.1f}" for c in FEET))


if __name__ == "__main__":
    self_check()
