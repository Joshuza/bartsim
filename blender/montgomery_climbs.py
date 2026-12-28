"""What stands between the column rows of Montgomery St: the three banks of escalators and stairs, the lift's
fence and fare gates, the benches and the hanging signs. market_street_climbs.py builds the climbs
themselves; this file says where they are and adds what only this station has.

Sources:
  [FILM]   cab film, frames 44150 to 44822. A point is found from two or more frames with the film's camera
           (station_film.py) and the arclength of each frame: +- 0.5 m along the track, 0.3 m across.
  [CABCAM] BART's 2025 Cab Cam: data/cabcam red f0413 to f0421, red_south f0442 to f0450.
  [PLAN]   "Montgomery Street Station, Mezzanine & Platform Plans and Longitudinal Section", 1 December 1966,
           SOM and PBTB, scan by Erica Fischer, CC BY 2.0 (flickr.com/photos/walkingsf/6074881686). Its column
           rows, 35 ft apart, give the scale: 1 m is 3.05 px of the 1024 px scan.
  [MAP]    511 SF Bay (MTC) station map, revised 11 May 2022: banks climbing north, south and north, past the
           Muni level to the concourse, and the lift at the north end.
  [SRC]    bart.gov/about/planning/sf-escalators: five escalators between platform and concourse.
  [GUESS]  not visible in any of these.

Self-check, no Blender needed: python3 blender/montgomery_climbs.py
"""
from __future__ import annotations

import math

import market_signs as MS
import market_street_climbs as MC
import station_kit as K
from station_kit import FT

COL_0, BAY = 9564.56, 35 * FT  # [FILM] the first column, and from one to the next (as in build_station_montgomery.py)
PLAT_ENDS, END_FACE = (9555.2, 9766.5), 9766.6  # [FILM]
# [PLAN] the concourse is 10.8 m (north bank) to 12.6 m (middle bank) above the platform, and each stair has two
# landings. 61 steps of 7 in make 10.8 m, the most that two landings allow.
STEPS_UP = 61
# [FILM] the two escalators of bank c: the ends of their handrails stand at l 10.3, 8.7 and 6.4 to 7.0 (frames
# 44535 and 44544), so each takes about 1.75 m, on the far side from the arriving train. The stair has the rest.
ESC_PITCH = 1.75
# foot, the way it climbs, the closed end of its walls, escalators, the open end of its walls counted from the foot
BANKS = (
    # [FILM] handrail ends at 9594 (frames 44188 to 44205), opening of the ceiling at 9596.5, walls 9588.4 to 9607.2.
    # In the film a white hoarding closes the stair and in 2025 a grey one closes two lanes of bank c: both are
    # building work, left out here.
    MC.Bank("a", 9593.5, 1, 9607.2, 2, 9588.4 - 9593.5),
    # [FILM] closed end 9650.4, walls to 9668.3. [PLAN] the foot is 13 m from the closed end. [SRC] one escalator is
    # left for this bank when a and c have two; which side it is on is a [GUESS].
    MC.Bank("b", 9663.5, -1, 9650.4, 1, 9663.5 - 9668.3),
    # [FILM] handrail ends at 9732.8 (frame 44544), opening of the ceiling at 9736.4 (44535), walls 9731.3 to 9746.2
    MC.Bank("c", 9733.0, 1, 9746.2, 2, 9731.3 - 9733.0),
)
CASES = {"a": 9593.0, "b": 9655.3, "c": 9736.3}  # [FILM 44205, 44369, 44563; CABCAM red_south f0446] map cases, 1.2 m wide; c 0.4 m past the film's 9735.9, clear of the column at 9735.25
MID_BAY = [COL_0 + BAY * (k + 0.5) for k in range(19)]  # halfway between two columns
BENCHES = (0, 1, 5, 6, 11, 12)  # [FILM 44166, 44190, 44286, 44298, 44434, 44446] the bays with a round bench
BENCH_R, BENCH_HIGH = 1.2, 0.48  # [FILM 44190, 44286]
# [FILM] lit name signs along the middle of the platform, between two ribs of the ceiling, 2.5 m long
NAME_SIGNS = (*(MID_BAY[k] for k in (1, 4, 5, 6, 7, 10, 11)), 9722.8, 9754.8)
SIGN_U = 3.90  # the middle of a hanging board: it clears the ceiling's ribs, and 2.6 m stay free under it
EXIT_PAIR = 9574.2  # [FILM 44160, 44166] two wide green signs across the platform
DEST_SIGNS = (9629.5, 9698.5)  # [FILM 44286, 44306, 44452] black signs with the lines' last stations
LED_SIGNS = (9596.3, 9639.0, 9681.6, 9724.3)  # [FILM] arrival signs every four bays, over both platform edges (44286)
GATES, FENCE_L = (9762.0, 9763.5), (6.30, 9.00)  # [FILM 44650, 44662] fare gates, and the fences from them to the end rooms


def layout(plat: float, soffit: float, slab: float, centre: float, enc: tuple[float, float]) -> MC.Layout:
    return MC.Layout(plat, soffit, slab, centre, enc, BANKS, STEPS_UP, ESC_PITCH, stair_near=True, panel=0.0,
                     wall=0.25)  # thick enough to hide the columns that stand in the walls


def led_board(st: K.Station, M, name: str, s: float, l: tuple[float, float], u: tuple[float, float], top: float, font, lines: list) -> None:
    """A red arrival board across the platform on two rods; the game sets its words. lines: (words, height)."""
    K.box(st, f"{name}_body", (s - 0.08, s + 0.08), l, u, M.trim)
    for k, rod_l in enumerate((l[0] + 0.15, l[1] - 0.15)):
        K.cylinder(st, f"{name}_rod_{k}", s, rod_l, (u[1], top), 0.012, M.trim, 6)
    gap = (u[1] - u[0] - sum(h for _, h in lines)) / (len(lines) + 1)
    base = u[1]
    for i, (words, high) in enumerate(lines):
        base -= gap + high
        for side in (-1, 1):
            t = K.text(st, f"{name}_text{i}_{side}", words, high, M.led, font=font, crisp=True)
            t.location, t.rotation_euler = (st.x(s) + side * 0.085, sum(l) / 2, base), (math.pi / 2, 0, side * math.pi / 2)


def signs(st: K.Station, M, y: MC.Layout, font, ceiling=None) -> None:
    """Every hanging sign of the platform but the Elevator sign (market_signs.py). ceiling(s, l): the underside of the
    ceiling over a stem, the slab when not given."""
    sides = (5.85, 2 * y.centre - 5.85)  # clear of the columns
    wells, reach = MC.openings(y), MC.C.RIM_WIDE + MS.W.ROD_PLATE

    def over(s: float, l: float) -> float:  # by a well the stems end under its rim beams, which come down 0.68 m from the slab
        near = [u[0] for (s0, s1), (l0, l1), u in wells if s0 - reach <= s <= s1 + reach and l0 - reach <= l <= l1 + reach]
        return min(near, default=ceiling(s, l) if ceiling else y.slab)
    plain, station = MS.ways(), "montgomery"
    # [PHOTO] July 2019: the far one has one row that starts at its right end, the near one has the elevator's row too
    near = (MS.W.Row(MS.W.GREEN, "Exit", MS.WAY_OUT, "up", "left", True), MS.W.Row(MS.W.GREEN, "Elevator", MS.TO_LIFT, "up", "right"))
    MS.way_up(st, M, station, "exit_pair_0", near, EXIT_PAIR, sides[0], SIGN_U, 1, over, wide=MS.W.LONG)
    MS.way_up(st, M, station, "exit_pair_1", (MS.W.Row(MS.W.GREEN, "Exit", MS.WAY_OUT, "up", "right", True),), EXIT_PAIR, sides[1], SIGN_U, 1, over, wide=MS.W.LONG)
    for k, number in enumerate("21"):  # [FILM] July 2023: from the climb their backs name the trains of the platform beside them
        MS.train_back(st, M, station, f"exit_pair_{k}", number, EXIT_PAIR, sides[k], SIGN_U, 1)
    for i, s in enumerate(DEST_SIGNS):
        MS.train_boards(st, M, station, f"trains_{i}", s, dict(zip("21", sides)), SIGN_U, over)
    for b in y.banks:
        mouth = b.foot + b.d * b.mouth  # [FILM 44188, 44535] a sign just inside the mouth, and one at each corner of the closed end
        MS.way_up(st, M, station, f"exit_{b.tag}", (plain[0]._replace(far=None),), mouth + b.d * 0.8, y.centre, SIGN_U, b.d, over)
        for k, l in enumerate(sides):  # for someone who comes to the closed end and walks on past it, at either side
            row = MS.W.Row(MS.W.GREEN, "Exit", MS.WAY_OUT, "up", "right" if (l - y.centre) * b.d > 0 else "left", True)
            MS.way_up(st, M, station, f"exit_{b.tag}_end_{k}", (row,), b.back + b.d * 0.35, l, SIGN_U, -b.d, over)
    for i, s in enumerate(LED_SIGNS):  # [FILM 0:30:54] the words on the near side; [CABCAM red_south f0446] on the far side
        for k, (l, words) in enumerate((((2.2, 4.0), ("ANTIOCH", "10 CAR, 3 DOOR")), (y.turned((2.2, 4.0)), ("SFO AIRPORT", "MILLBRAE, RD LINE")))):
            led_board(st, M, f"led_{i}_{k}", s, l, (3.45, 4.09), y.slab, font, [(words[0], 0.15), (words[1], 0.085)])
    for i, s in enumerate(NAME_SIGNS):  # the elevator is at the north end
        MS.name_board(st, M, station, f"name_sign_{i}", s, y.centre, SIGN_U, over, lift=1, stairs=MS.nearest(s, [b.foot for b in y.banks]))


def closed_end(st: K.Station, M, y: MC.Layout, b: MC.Bank) -> None:
    """[FILM 44340, 44348; CABCAM red_south f0444] two steel notice plates on the blank end. Each has a yellow label
    with a dark mark at the reader's right and a white one at the top left; places read off the plates in 44340 and 44348."""
    at = lambda a, c: tuple(sorted((b.back + b.d * a, b.back + b.d * c)))  # noqa: E731
    for k, l in enumerate((5.60, 2 * y.centre - 5.60)):
        K.box(st, f"bank_{b.tag}_plate_{k}", at(0.0, 0.03), (l - 0.28, l + 0.28), (2.26, 2.84), M.grey)
        mark, white = l + b.d * 0.155, l - b.d * 0.125
        K.box(st, f"bank_{b.tag}_label_{k}", at(0.03, 0.035), (mark - 0.10, mark + 0.10), (2.45, 2.66), M.gate_yellow)
        K.prism(st, f"bank_{b.tag}_mark_{k}", [(mark + 0.055, 2.555), (mark, 2.61), (mark - 0.055, 2.555), (mark, 2.50)], at(0.035, 0.041), M.label_mark)
        K.box(st, f"bank_{b.tag}_label_white_{k}", at(0.03, 0.035), (white - 0.135, white + 0.135), (2.685, 2.76), M.label_white)


def bank_lamps(st: K.Station, y: MC.Layout, b: MC.Bank) -> None:
    """Bake lamps only. [FILM 44188, 44535] the walls inside a bank are the brightest of the platform, in a cooler
    white than the pendants; where that light comes from is out of sight, so these places are a [GUESS]."""
    p = MC.plan(y, b)
    for k, (x, u, watts) in enumerate(((0.5, y.soffit - 0.25, 110.0), (p.open_at + 1.5, y.slab + 0.6, 220.0), (p.hall_at + 2.0, p.line(p.hall_at + 2.0) + 2.6, 160.0))):
        K.bake_lamp(st, f"L_bank_{b.tag}_{k}", "POINT", (st.x(p.s(x)), y.centre, u), watts, (0.90, 0.98, 1.0), shadow_soft_size=0.4)


def mouth_band(st: K.Station, M, y: MC.Layout, b: MC.Bank) -> None:
    """[FILM 44192, 44535] the dark band runs on along the inside of the walls up to the opening in the ceiling."""
    s = MC.plan(y, b).span(b.mouth, MC.plan(y, b).open_at)
    for k, (l, out) in enumerate(zip(y.well, (1, -1))):
        K.box(st, f"bank_{b.tag}_inside_band_{k}", s, tuple(sorted((l, l + out * 0.02))), (4.03, 4.17), M.trim, drop="x- x+")


def bench(st: K.Station, M, name: str, s: float, l: float, plat: float) -> None:
    """[FILM 44190, 44286] a round white bench on a dark foot that stands back under it. [PHOTO 2017] its top is terrazzo
    with concentric pale rings: the top face takes M.bench_top."""
    K.cylinder(st, f"{name}_foot", s, l, (plat, plat + 0.12), BENCH_R - 0.10, M.trim, 32)
    seat = K.cylinder(st, f"{name}_seat", s, l, (plat + 0.10, plat + BENCH_HIGH), BENCH_R, M.bench, 40, caps=True)
    ring_top(seat, M.bench_top, st.x(s), l, plat + BENCH_HIGH)
    K.bevelled(seat, 0.03, 2)


def ring_top(seat, mat, x: float, l: float, top: float) -> None:
    """The seat's flat top face on mat, with the picture laid flat over the seat's width (bench_top_drawn.py)."""
    mesh = seat.data
    mesh.materials.append(mat)
    uv = mesh.uv_layers["UVMap"].data
    tops = [p for p in mesh.polygons if p.normal.z > 0.999 and abs(p.center.z - top) < 1e-4]
    assert len(tops) == 1, f"{seat.name}: {len(tops)} top faces"
    tops[0].material_index = len(mesh.materials) - 1
    for i in tops[0].loop_indices:
        co = mesh.vertices[mesh.loops[i].vertex_index].co
        uv[i].uv = (0.5 + (co.x - x) / (2 * BENCH_R), 0.5 + (co.y - l) / (2 * BENCH_R))


def lift_fence(st: K.Station, M, y: MC.Layout, side: int) -> None:
    """[FILM 44650, 44665] one fence from the fare gates to the end room: steel plates to 1.55 m, upright bars
    above them to 2.4 m, broad posts at its ends. side: 0 toward the near track, 1 toward the far one."""
    l, (a, b), name = FENCE_L[side], (GATES[1], END_FACE), f"lift_fence_{side}"
    K.box(st, f"{name}_plinth", (a, b), (l - 0.05, l + 0.05), (y.plat + 0.06, y.plat + 0.20), M.grey)
    K.box(st, f"{name}_plate", (a, b), (l - 0.02, l + 0.02), (y.plat + 0.20, y.plat + 1.55), M.plain_steel)
    for k, u in enumerate((1.55, 2.36)):
        K.box(st, f"{name}_rail_{k}", (a, b), (l - 0.03, l + 0.03), (y.plat + u, y.plat + u + 0.05), M.plain_steel)
    bars = round((b - a) / 0.13)
    bar = K.box(st, f"{name}_bar", (a + 0.06, a + 0.085), (l - 0.012, l + 0.012), (y.plat + 1.60, y.plat + 2.36), M.plain_steel, drop="z- z+")
    K.array(bar, bars, (b - a - 0.15) / (bars - 1))
    for k, (s, wide) in enumerate(((a, 0.30), ((a + b) / 2, 0.08), (b - 0.08, 0.08))):
        K.box(st, f"{name}_post_{k}", (s, s + wide), (l - 0.04, l + 0.04), (y.plat, y.plat + 2.45), M.plain_steel, drop="z-")


def lift_gates(st: K.Station, M, y: MC.Layout, font) -> None:
    """[FILM 44642 to 44665] one wide fare gate between two steel cabinets: glass doors, a red plate over each
    cabinet, its ticket reader's light. Behind it, the fences and the green Elevator sign (44600, 44677)."""
    (a, b), p = GATES, y.plat
    for k, l in enumerate(FENCE_L):
        name, inward = f"lift_gate_{k}", 1 if k == 0 else -1
        K.bevelled(K.box(st, f"{name}_cabinet", (a, b), (l - 0.15, l + 0.15), (p + 0.12, p + 0.95), M.plain_steel), 0.03)
        K.box(st, f"{name}_foot", (a + 0.04, b), (l - 0.12, l + 0.12), (p, p + 0.13), M.trim, drop="z-")
        K.box(st, f"{name}_light", (a - 0.006, a), (l - 0.05, l + 0.05), (p + 0.70, p + 0.80), M.gate_yellow, drop="x+")
        K.box(st, f"{name}_red", (b - 0.35, b - 0.32), (l - 0.17, l + 0.17), (p + 1.0, p + 1.58), M.red)
        K.box(st, f"{name}_red_post", (b - 0.32, b - 0.26), (l - 0.17, l - 0.12), (p + 0.95, p + 1.62), M.plain_steel)
        door = tuple(sorted((l + inward * 0.16, y.centre - inward * 0.03)))
        K.box(st, f"{name}_door", (b - 0.31, b - 0.29), door, (p + 0.15, p + 1.50), M.glass, crisp=True)
        for j, u in enumerate((0.15, 0.95, 1.47)):
            K.box(st, f"{name}_door_rail_{j}", (b - 0.32, b - 0.28), door, (p + u, p + u + 0.04), M.plain_steel)
        lift_fence(st, M, y, k)
    MS.elevator(st, M, "montgomery", "elevator_sign", END_FACE - 0.25, y.centre, 3.60, hang=lambda _s, _l: y.slab)


def build(st: K.Station, M, y: MC.Layout, font, map_uv: tuple[float, float, float, float], recess: tuple[float, float],
          ceiling=None) -> None:
    """Everything between the column rows. The ceiling must be open already (C.cut_openings). recess: the gap
    between the two end rooms, where the lift is. ceiling: as signs()."""
    hall = MC.hall_look(M)
    for b in y.banks:
        MC.bank(st, M, hall, y, b, font)
        MC.map_cases(st, M, y, b, map_uv, CASES[b.tag])
        closed_end(st, M, y, b)
        mouth_band(st, M, y, b)
        bank_lamps(st, y, b)
    MC.lift_lobby(st, M, hall, y, (END_FACE + 0.4, END_FACE + 3.4), recess, font, gates=False)
    lift_gates(st, M, y, font)
    signs(st, M, y, font, ceiling)
    for k in BENCHES:
        bench(st, M, f"bench_{k}", MID_BAY[k], y.centre, y.plat)


def self_check() -> None:
    y = layout(1.07, 4.17, 4.85, 7.65, (4.75, 10.55))
    MC.check(y, PLAT_ENDS)
    boxes = [(round(s[0], 1), round(s[1], 1)) for s, _, _ in MC.openings(y)]
    assert abs(boxes[0][0] - 9596.5) < 0.7 and abs(boxes[2][0] - 9736.4) < 0.7, boxes  # as the film shows them
    walls = [tuple(sorted((b.back, b.foot + b.d * b.mouth))) for b in y.banks]
    clear = lambda s, r: all(s + r < a or s - r > b for a, b in walls)  # noqa: E731
    assert all(clear(MID_BAY[k], BENCH_R + 1.0) for k in BENCHES), "a bench stands in a bank"
    assert all(clear(s, MS.lit_boards.WIDE / 2) for s in NAME_SIGNS), "a name sign runs into a bank"
    print("montgomery_climbs: self-check passed; openings", boxes)


if __name__ == "__main__":
    self_check()
