"""The emergency way off each end of an island platform in BART's cut-and-cover stations: the floor runs on to a
room across the island's end, and beside the room, between it and each track, a white gate opens onto two steps down to
the tunnel walkway, which runs on beside the track into the tunnel. Used by ashby_ends.py and
build_station_north_berkeley.py and build_station_south_san_francisco.py.

Sources:
  [CABCAM]  BART's 2025 Cab Cam, northbound yYVpPqd66FA. Ashby 364.5 to 365.3 s:
            beside the room by our track a white gate, past it a lit, greenish passage, steps down to
            the walkway that runs on into the tunnel, blue lights along it, a red lamp over the way out. North Berkeley
            392.5 to 393.2 s: a white room across the island's end, the same white gate by our
            track and the same greenish light past it.
  [CABCAM]  North Berkeley, the north end as the train pulls out, 393.2 to 393.57 s:
            the gate is a white tube hoop with a nearly half round top, a white panel that stands almost
            on the floor and short bars above it up to the hoop; past it a green-lit passage with a rail along its inner wall, small green lamps down that wall, a thick conduit
            that runs along the top and bends down at the tunnel's mouth, and no red lamp over the way. The south end the same gate.
  [SRC]     tunnel_common.py: the walkway (WALK_EDGE 1.67 m from the track, WALK_TOP 0.73 m over the rail) the steps reach,
            and the tunnel box (BOX_LEFT) the walkway runs into.
  [GUESS]   the same on the other track's side and at the southern ends, which the Cab Cam passes too fast to read; two
            steps for the 0.34 m drop; the red DANGER plate is BART's, as on 24th St's gates (station_kit_mission.gate).
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import station_kit as K
import tunnel_common as TC
import way_boards as W

EXIT_GREEN = (0.80, 1.0, 0.78)  # [CABCAM] the passage past the gate is lit greener than the platform
GATE_TOP, STEP_RUN = 1.0, 0.32  # [CABCAM] a waist-high gate; [GUESS] a tread
EXIT_LAMP_W = 60.0  # [GUESS] enough to show the steps and the walkway from the cab
# [SRC] sim/scripts/clearance.mjs: past the platform's end a car needs 5 cm (CLEAR_M), and at a gate's height its side reaches
# about 1.69 m from the track, so the gate stands this far back from the platform's edge and a post keeps 15 cm. The floor runs on
# flush with the edge: data/stations/platform_fit/fit.py (END_FLOORS) lowers it to the platform's height and edge with the rest.
GATE_BACK = 0.20
BAR_EVERY, SIGN_M = 0.13, (0.60, 0.45)  # [FILM] the bars a hand apart; the sheet's shape, about as wide as the way
SIGN_TEX = Path(__file__).resolve().parent.parent / "data" / "stations" / "shared" / "tex_proc" / "gate_sign.jpg"


def ways_out(st: K.Station, M, tag: str, E: SimpleNamespace) -> None:
    """Both ways off one end. E: p (the platform's end), out (+1 when the tunnels lie toward +s), right, left, mid, sb (the
    island's edges and middle, the other track's l), room_half, room_front, room_back (the room across the island, from p),
    plat, deck, tile (the floor's), box_end (where the tunnels' boxes start), sign_u (the height of the red lamps' top),
    lettered (optional: a lettered red emergency exit sign in place of the bare lamp), sign (optional: False
    where the films show nothing over the way), panel_gate (optional: the rounded gate with a solid panel), passage
    (optional: the rail, green lamps and conduit past the gate), cut_gate (optional: bar_gate with the sheet under its cut).
    M: floor, gate, danger, fascia, tube, exit_red."""
    span = lambda x, y: tuple(sorted((E.p + E.out * x, E.p + E.out * y)))  # noqa: E731
    box_l, box_top = TC.BOX_LEFT, TC.BOX_TOP
    back = E.room_back
    if back > 0:  # the floor on from the platform's end to the room's back; none where the room stands on the platform (South San Francisco)
        K.box(st, f"end_floor_{tag}", span(0.0, back), (E.right, E.left), (E.deck, E.plat), M.floor, E.tile, drop="z-")
    sides = ((E.right, E.mid - E.room_half, (TC.WALK_EDGE, box_l)), (E.mid + E.room_half, E.left, (E.sb - box_l, E.sb - TC.WALK_EDGE)))
    for k, (edge0, edge1, walk) in enumerate(sides):
        name = f"exit_{tag}_{k}"
        gate_across = (edge0 + GATE_BACK, edge1) if k == 0 else (edge0, edge1 - GATE_BACK)  # back from the track's side
        (cut_gate if getattr(E, "cut_gate", False) else panel_gate if getattr(E, "panel_gate", False) else gate)(st, M, name, E.p + E.out * E.room_front, gate_across, E.plat)
        for j in range(2):  # down from the platform to the walkway
            top = E.plat - (j + 1) * (E.plat - TC.WALK_TOP) / 2
            K.box(st, f"{name}_step_{j}", span(back + j * STEP_RUN, back + (j + 1) * STEP_RUN), walk, (E.deck, top), M.fascia, (1.5, 1.5), drop="z-")
        K.long_box(st, f"{name}_walkway", span(back + 2 * STEP_RUN, abs(E.box_end - E.p)), walk, (E.deck, TC.WALK_TOP), M.fascia, (3.0, 1.5), drop="z-")
        face, sgn = (walk[1], 1) if k == 0 else (walk[0], -1)  # the core's wall the walkway runs along
        lamp_s = span(back + 0.4, back + 1.6)
        K.box(st, f"{name}_lamp", lamp_s, tuple(sorted((face - sgn * 0.02, face - sgn * 0.16))), (box_top - 0.12, box_top - 0.04), M.tube, crisp=True)
        K.bake_lamp(st, f"L_{name}", "POINT", (st.x(sum(lamp_s) / 2), face - sgn * 0.5, box_top - 0.4), EXIT_LAMP_W, EXIT_GREEN, shadow_soft_size=0.3)
        if getattr(E, "passage", False):
            passage(st, name, span, back, abs(E.box_end - E.p), face, sgn, E.plat)
        if not getattr(E, "sign", True):
            continue
        if getattr(E, "lettered", False):  # Where the way is wide enough, BART's lettered emergency exit sign (Ashby)
            W.emergency(st, M, f"{name}_red", E.p + E.out * E.room_front, (edge0 + edge1) / 2, E.sign_u - W.RED_HIGH / 2, -E.out)
        else:
            K.box(st, f"{name}_red", span(E.room_front - 0.10, E.room_front), (edge0 + 0.4, edge1 - 0.4), (E.sign_u - 0.2, E.sign_u), M.exit_red, crisp=True)


def core(st: K.Station, M, tag: str, E: SimpleNamespace, top: float, lamp_w: float, colour: tuple[float, float, float]) -> None:
    """[CABCAM] South San Francisco 78.3 s: past an end room that stands on the platform, the wall between the two walkways from the
    platform's end to the tunnels, up to `top`, with a lamp line along it over each walkway and a baked lamp every 5 m."""
    span = lambda x, y: tuple(sorted((E.p + E.out * x, E.p + E.out * y)))  # noqa: E731
    far = abs(E.box_end - E.p)
    K.box(st, f"core_{tag}", span(0.0, far), (TC.BOX_LEFT, E.sb - TC.BOX_LEFT), (E.deck, top), M.fascia, (3.0, 3.0), drop="z-")
    run = span(3.0, far - 0.5)
    for k, (face, sgn) in enumerate(((TC.BOX_LEFT, 1), (E.sb - TC.BOX_LEFT, -1))):
        K.box(st, f"core_{tag}_lamps_{k}", run, tuple(sorted((face - sgn * 0.02, face - sgn * 0.12))), (TC.BOX_TOP - 0.25, TC.BOX_TOP - 0.17), M.tube, crisp=True)
        s = run[0] + 1.5
        while s < run[1]:
            K.bake_lamp(st, f"L_core_{tag}_{k}_{s:.0f}", "POINT", (st.x(s), face - sgn * 0.4, TC.BOX_TOP - 0.5), lamp_w, colour, shadow_soft_size=0.3)
            s += 5.0


def gate(st: K.Station, M, name: str, s: float, across: tuple[float, float], plat: float) -> None:
    """[CABCAM] a white gate across the way past the room. [FILM] Tunnel Vision 8:12.75 and 4:54: upright bars, and on them, toward
    the platform and toward the tunnel, a white sheet with a red band, DANGER ELECTRIC THIRD RAIL DO NOT ENTER."""
    l0, l1, top, x = across[0] + 0.05, across[1] - 0.05, plat + GATE_TOP, st.x(s)
    K.pipe(st, f"{name}_gate", [(x, l0, plat), (x, l0, top), (x, l1, top), (x, l1, plat)], 0.025, M.gate)
    K.pipe(st, f"{name}_gate_foot", [(x, l0, plat + 0.12), (x, l1, plat + 0.12)], 0.02, M.gate)
    n = max(2, round((l1 - l0) / BAR_EVERY))
    for k in range(1, n):
        l = l0 + (l1 - l0) * k / n
        K.box(st, f"{name}_bar_{k}", (s - 0.01, s + 0.01), (l - 0.01, l + 0.01), (plat + 0.12, top), M.gate, drop="z- z+")
    w, h = min(SIGN_M[0], l1 - l0 - 0.06), SIGN_M[1]
    mid, high = (l0 + l1) / 2, top - 0.06
    K.box(st, f"{name}_plate", (s - 0.02, s + 0.02), (mid - w / 2, mid + w / 2), (high - h, high), M.gate)
    for k, face in enumerate((-1, 1)):  # K.picture faces against `across` x `down`: read from low s, left is at high l
        K.picture(st, f"{name}_danger_{k}", (st.x(s + face * 0.03), mid - face * w / 2, high), (0, face * w, 0), (0, 0, -h), sign_sheet())


CORNER = 0.12  # [CABCAM] North Berkeley: the bar gates' top corners are rounded about a hand's width
MOUTH_LONG, MOUTH_DEEP = 2.4, 0.16  # [CABCAM] the lit frame over the mouth: about a car's width long, a beam's depth [GUESS]
HOOP_R, HOOP_TOP, HOOP_BARS, PANEL_FOOT = 0.32, 1.15, 4, 0.03  # [CABCAM] North Berkeley 393.37 to 393.44 s: a hoop a little taller than the bar gates,
# its top nearly a half round over a way about 0.9 m wide; the panel stands almost on the floor; bars above it, a hand apart [GUESS: four]
RAIL_UP, RAIL_OFF = 0.90, 0.07  # [ASSUMED] a wall rail at the usual stair height, on brackets a hand off the wall
GREEN_EVERY, CONDUIT_R = 1.8, 0.05  # [CABCAM] North Berkeley: the green lamps a few metres apart; a conduit as thick as an arm
GREEN_NEAR = 0.5  # [CABCAM] how far from the lamps the frame shows green


def frame(x: float, l0: float, l1: float, plat: float, top: float, corner: float = CORNER) -> list[tuple[float, float, float]]:
    """The gate's tube from foot to foot, its two top corners rounded by `corner`."""
    import math
    turn = [math.radians(d) for d in range(0, 91, 15)]
    left = [(x, l0 + corner - corner * math.cos(a), top - corner + corner * math.sin(a)) for a in turn]
    right = [(x, l1 - corner + corner * math.cos(a), top - corner + corner * math.sin(a)) for a in reversed(turn)]
    return [(x, l0, plat)] + left + right + [(x, l1, plat)]


def hoop_corner(l0: float, l1: float) -> float:
    """[CABCAM] North Berkeley 393.37 to 393.44 s: the frame's top is nearly a half round."""
    return min(HOOP_R, (l1 - l0) / 2 - 0.03)


def under_hoop(l: float, l0: float, l1: float, top: float, corner: float) -> float:
    """The frame's height over l, inside its rounded corners."""
    import math
    inner = max(0.0, max(l0 + corner - l, l - (l1 - corner)))
    return top - corner + math.sqrt(max(corner * corner - inner * inner, 0.0))


def gate_body(st: K.Station, name: str, s: float, l0: float, l1: float, plat: float, top: float, paint, bars: int = 0) -> list:
    """[CABCAM] North Berkeley: North Berkeley's trackway gate in BART's 2025 Cab Cam, a white tube hoop with a nearly half
    round top; inside it a solid panel from near the floor to where the round begins, and upright bars from the panel up to the
    hoop. With `bars`, that many bars from the floor up and no panel. Returns the objects, for K.mirrored."""
    x, corner = st.x(s), hoop_corner(l0, l1)
    out = [K.pipe(st, name, frame(x, l0, l1, plat, top, corner), 0.025, paint)]
    low = plat + 0.10 if bars else panel_top(plat, top, corner)
    count = bars or HOOP_BARS
    step = (l1 - l0) / (count + 1)
    for k in range(count):
        l = l0 + step * (k + 1)
        out.append(K.pipe(st, f"{name}_bar_{k}", [(x, l, low), (x, l, under_hoop(l, l0, l1, top, corner) - 0.02)], 0.012, paint))
    if bars:
        return out + [K.pipe(st, f"{name}_foot", [(x, l0, plat + 0.10), (x, l1, plat + 0.10)], 0.02, paint)]
    return out + [K.box(st, f"{name}_panel", (s - 0.008, s + 0.008), (l0 + 0.02, l1 - 0.02), (plat + PANEL_FOOT, low), paint)]


CUT, FRAME_R, BAR_R, RAIL_U = 0.26, 0.045, 0.008, 0.12  # [CABCAM] the corner cut about a quarter
# of the gate's width, a thick frame tube that glows in the dark, a rail of the same tube low across it, bars so thin the tunnel shows through


def bar_gate(st: K.Station, name: str, s: float, l0: float, l1: float, plat: float, top: float, paint) -> list:
    """[CABCAM] the trackway gate at the downtown and Mission ends in BART's 2025 Cab Cam (24th, 16th, Civic Center, Powell,
    Montgomery, Embarcadero, Glen Park): a thick white tube, square on the room's side and cut at 45 degrees at its top corner on
    the track's side, round thin upright bars. l0 is the track's side (l counts from the track centre). The builder's own plate
    and words go on it. Returns the objects, for K.mirrored."""
    x = st.x(s)
    rim = [(x, l1, plat), (x, l1, top), (x, l0 + CUT, top), (x, l0, top - CUT), (x, l0, plat)]
    out = [K.pipe(st, name, rim, FRAME_R, paint), K.pipe(st, f"{name}_rail", [(x, l0, plat + RAIL_U), (x, l1, plat + RAIL_U)], FRAME_R, paint)]
    n = max(2, round((l1 - l0) / BAR_EVERY))
    for k in range(1, n):
        l = l0 + (l1 - l0) * k / n
        high = min(top, top - CUT + (l - l0))  # under the cut
        out.append(K.pipe(st, f"{name}_bar_{k}", [(x, l, plat + RAIL_U), (x, l, high - FRAME_R)], BAR_R, paint))
    return out


def cut_gate(st: K.Station, M, name: str, s: float, across: tuple[float, float], plat: float) -> None:
    """[FILM] San Bruno, Tunnel Vision at s -11872: bar_gate a little higher, with the DANGER sheet right under the cut."""
    l0, l1, top = across[0] + 0.03, across[1] - 0.05, plat + 1.13
    if l0 < 4.0:  # our track's side; the other track's gate is its mirror image
        bar_gate(st, f"{name}_gate", s, l0, l1, plat, top, M.gate)
    else:
        for o in bar_gate(st, f"{name}_gate", s, 0.0, l1 - l0, plat, top, M.gate):
            for line in o.data.splines:  # K.pipe makes curves
                for q in line.points or line.bezier_points:
                    q.co.y = l1 - q.co.y
    w, h = min(SIGN_M[0], l1 - l0 - 0.06), SIGN_M[1]
    mid, high = (l0 + l1) / 2, top - CUT - 0.03
    K.box(st, f"{name}_plate", (s - 0.02, s + 0.02), (mid - w / 2, mid + w / 2), (high - h, high), M.gate)
    for k, face in enumerate((-1, 1)):
        K.picture(st, f"{name}_danger_{k}", (st.x(s + face * 0.0225), mid - face * w / 2, high), (0, face * w, 0), (0, 0, -h), sign_sheet())


def panel_top(plat: float, top: float, corner: float) -> float:
    return top - corner - 0.02


def panel_gate(st: K.Station, M, name: str, s: float, across: tuple[float, float], plat: float) -> None:
    """[CABCAM] North Berkeley's hoop gate (gate_body), the DANGER sheet on its panel."""
    l0, l1, top = across[0] + 0.05, across[1] - 0.05, plat + HOOP_TOP
    gate_body(st, f"{name}_gate", s, l0, l1, plat, top, M.gate)
    w, h = min(SIGN_M[0], l1 - l0 - 0.06), SIGN_M[1]
    mid, high = (l0 + l1) / 2, panel_top(plat, top, hoop_corner(l0, l1)) - 0.03
    for k, face in enumerate((-1, 1)):
        K.picture(st, f"{name}_danger_{k}", (st.x(s + face * 0.012), mid - face * w / 2, high), (0, face * w, 0), (0, 0, -h), sign_sheet())


def passage(st: K.Station, name: str, span, back: float, far: float, face: float, sgn: int, plat: float) -> None:
    """[CABCAM] past the gate a rail on the inner wall down the steps and along the walkway, small green lamps down
    that wall and a conduit along its top that bends down at the tunnel's mouth. face: the wall, sgn: +1 where the walkway lies at lower l."""
    import bpy
    steel = bpy.data.materials.get(K.PREFIX + "end_conduit") or K.material("end_conduit", (0.42, 0.43, 0.42), 0.55, metal=0.6)
    green = bpy.data.materials.get(K.PREFIX + "end_green") or K.material("end_green", (0.35, 1.0, 0.45), 0.5, emit=2.0)
    l_rail, s0, s1 = face - sgn * RAIL_OFF, span(back, back)[0], span(far - 0.5, far - 0.5)[0]
    down = back + 2 * STEP_RUN
    rail = [(st.x(span(back - 0.3, back - 0.3)[0]), l_rail, plat + RAIL_UP), (st.x(span(down, down)[0]), l_rail, TC.WALK_TOP + RAIL_UP),
            (st.x(s1), l_rail, TC.WALK_TOP + RAIL_UP)]
    K.pipe(st, f"{name}_rail", rail, 0.02, steel)
    d = back + 0.5
    while d < far - 1.0:  # the rail's brackets, on the core's wall
        u = TC.WALK_TOP + RAIL_UP if d > down else plat + RAIL_UP
        s = span(d, d)[0]
        K.pipe(st, f"{name}_rail_bracket_{d:.0f}", [(st.x(s), face, u), (st.x(s), l_rail, u)], 0.012, steel)
        d += 1.5
    d = back + 0.6
    while d < far - 1.0:  # [CABCAM] 393.37 to 393.57 s: the green lamps run high on the core's wall, just under the box's top
        s = span(d, d)[0]
        K.box(st, f"{name}_green_{d:.0f}", (s - 0.08, s + 0.08), tuple(sorted((face, face - sgn * 0.08))), (TC.BOX_TOP - 0.42, TC.BOX_TOP - 0.28), green, crisp=True)
        d += GREEN_EVERY
    l_c, u_c = face - sgn * (CONDUIT_R + 0.03), TC.BOX_TOP - 0.19  # clear of the portal flange, so that they do not flicker
    K.pipe(st, f"{name}_conduit", [(st.x(s0), l_c, u_c), (st.x(s1), l_c, u_c), (st.x(s1), l_c, TC.WALK_TOP + 0.4)], CONDUIT_R, steel)
    mouth(st, name, span, back, face, sgn, steel)


def mouth(st: K.Station, name: str, span, back: float, face: float, sgn: int, steel) -> None:
    """[CABCAM] North Berkeley 393.20 to 393.57 s: over the track at the tunnel's mouth a frame of dark pipes under the ceiling that
    catches green light on its edges: lit within GREEN_NEAR of its tunnel end, next to the passage's first green lamp, and almost
    black farther off; and on the far wall a pipe that rises and bends over toward the track. Emissive paint, no lamp."""
    import bpy
    near = bpy.data.materials.get(K.PREFIX + "end_glow") or K.material("end_glow", (0.24, 0.48, 0.20), 0.6, emit=0.12)
    far = bpy.data.materials.get(K.PREFIX + "end_glow_far") or K.material("end_glow_far", (0.05, 0.075, 0.045), 0.6, emit=0.02)
    centre = face - sgn * TC.BOX_LEFT  # the track's middle
    wall = centre + sgn * TC.BOX_RIGHT  # the box's wall across the track from the walkway
    l_in, l_out = sorted((face - sgn * 0.20, wall - sgn * 0.20))
    u0, u1 = TC.BOX_TOP - MOUTH_DEEP, TC.BOX_TOP - 0.02
    s_a, s_n, s_b = (span(d, d)[0] for d in (back - MOUTH_LONG, back - GREEN_NEAR, back))
    K.box(st, f"{name}_mouth_beam_0", (s_a - 0.06, s_a + 0.06), (l_in, l_out), (u0, u1), far)  # the two beams across the track
    K.box(st, f"{name}_mouth_beam_1", (s_b - 0.06, s_b + 0.06), (l_in, l_out), (u0, u1), near)
    for k, l in enumerate((l_in, l_out)):  # and the two along it, lit only at their end by the lamps
        K.box(st, f"{name}_mouth_side_{k}", tuple(sorted((s_a, s_n))), (l - 0.06, l + 0.06), (u0, u1), far)
        K.box(st, f"{name}_mouth_side_{k}_lit", tuple(sorted((s_n, s_b))), (l - 0.06, l + 0.06), (u0, u1), near)
    K.pipe(st, f"{name}_mouth_brace", [(st.x(s_a), l_in, u0 + 0.02), (st.x(s_b), l_out, u0 + 0.02)], 0.03, far)
    s_p, l_p = span(back + 0.3, back + 0.3)[0], wall - sgn * 0.18
    K.pipe(st, f"{name}_mouth_pipe", [(st.x(s_p), l_p, TC.WALK_TOP - 0.6), (st.x(s_p), l_p, u0 - 0.35), (st.x(s_p), l_p - sgn * 0.25, u0 - 0.05),
                                      (st.x(s_p), centre + sgn * 0.6, u0 - 0.05)], 0.05, steel)


def sign_sheet():
    """The sheet's material, one for all the gates of a station: a little light of its own, so its words read in the dim box."""
    import bpy
    name = "gate_sign"
    return bpy.data.materials.get(K.PREFIX + name) or K.material(name, (1, 1, 1), 0.5, tex=SIGN_TEX, emit=0.25)


def self_check(E: SimpleNamespace) -> None:
    """Plain Python: the ways fit beside the room and reach the tunnels' walkways."""
    assert E.right + GATE_BACK + 0.6 < E.mid - E.room_half, "a way past the room by our track"
    assert TC.WALK_EDGE < TC.BOX_LEFT < E.mid - E.room_half + 0.6
    assert abs(E.box_end - E.p) > E.room_back + 2 * STEP_RUN + 3.0, "a walkway before the tunnel"
    assert E.plat > TC.WALK_TOP and E.sign_u > E.plat + 2.5, "the red lamps hang over people's heads"
    if getattr(E, "lettered", False):
        for edge0, edge1 in ((E.right, E.mid - E.room_half), (E.mid + E.room_half, E.left)):
            assert W.RED_WIDE < edge1 - edge0, "the lettered sign fits over its way"
        assert E.sign_u - W.RED_HIGH > E.plat + 2.1, "the lettered sign hangs over people's heads"
