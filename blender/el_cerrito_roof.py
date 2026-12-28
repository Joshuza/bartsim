"""The roofed middle of El Cerrito Plaza and El Cerrito del Norte: the ribbed metal roof on its deep concrete
beams, the concrete back wall with its windows, and the lamps and boards.
build_station_el_cerrito.py calls it and explains the frame (s, l, u), the side P and the materials M.

  [LIDAR]  the roof's top at 5.1 to 5.5 m, a beam across both tracks every 5.35 m (see the builder).
  [PHOTO]  Wikimedia Commons, for reference only (data/stations/north_1215/compare.md): "Under the canopy",
           "Platforms", "West side" and "Middle of El Cerrito Plaza station", July 2018, CC BY-SA 3.0;
           "Northbound train leaving El Cerrito del Norte station", March 2021, CC BY-SA 4.0.
           The roof lies on top of the beams and its ribs run along the tracks. Pairs of upright ribs
           stand on the back wall at each beam; between them a group of windows and a group of concrete
           fins take turns. Warm tube lamps hang across the platform, on the beams.
  [ASSUMED] sizes read off those photos by eye.
"""
from __future__ import annotations

BAY = 3.2  # [LIDAR] the back wall stands this far behind the line of the open platform's parapet
BEAM_FIRST, BEAM_EVERY, BEAM_W = 1.0, 5.35, 1.2  # [PHOTO] from the roof's end to the first beam, [LIDAR] spacing and width
BEAM_FOOT, ROOF_FOOT, ROOF_TOP = 4.10, 4.98, 5.40  # the beams clear the 4.0 m a train needs; the roof lies on them
RIB_EVERY, RIB_W, RIB_DEEP = 0.40, 0.12, 0.10  # [PHOTO] the roof's metal ribs
WALL, WALL_FOOT = 0.25, -1.2  # the back wall's thickness and how far it hangs below the platform
SILL, LINTEL = 2.17, 3.85  # [PHOTO] the windows' foot and head
PIER, FIN_PROUD = 0.6, 0.35  # half the solid wall at each beam, and how far its two upright ribs stand out
FINS, PANES = 7, 4
BENCH_HIGH, BENCH_DEEP = 0.46, 0.50
BOARD_U = 3.50  # the middle of the boards hung across the platform
# How far the green boards hang from the platform's middle, toward the track. Centred, a short board's end came
# within 0.15 m of the name boards along the beam (l 9.50 against 9.65 at del Norte), at their height, and crossed them seen
# from the platform. [CABCAM] YouTube Az7z5Aj7YFo t12.5: the Exit boards hang clear of the edge.
GREEN_IN = 0.35
# [CABCAM] The green boards' paint. Under this roof by day they read teal: 79/166/152 in YouTube Az7z5Aj7YFo t12.5 and
# 104/169/154 in 0n8zQYKnko0 t49.5, where way_boards' usual green came out 38/179/94 in ours.
GREEN_PAINT = (0.05, 0.22, 0.11)  # (0.02, 0.183, 0.168) came out 38/152/175, too blue
PLAT = 1.07


def beams(c0: float, c1: float) -> list[float]:
    """s of every beam under the roof from c0 to c1."""
    return [c0 + BEAM_FIRST + BEAM_EVERY * k for k in range(int((c1 - c0 - 2 * BEAM_FIRST + 0.5) / BEAM_EVERY) + 1)]


def _between(a: float, b: float) -> tuple[float, float]:
    return (a, b) if a < b else (b, a)


def cross_beams(st, M, c0: float, c1: float, l: tuple[float, float]) -> None:
    """The concrete beams, each in one piece from one back wall over both tracks to the other."""
    import station_kit as K
    for k, s in enumerate(beams(c0, c1)):
        K.box(st, f"cross_{k}", (s - BEAM_W / 2, s + BEAM_W / 2), l, (BEAM_FOOT, ROOF_FOOT), M.beam, (3.0, 3.0))


def roof(st, M, tag: str, s: tuple[float, float], front: float, back: float) -> None:
    """One platform's roof from front (over the track) to back: ribbed metal below, a pale edge all round."""
    import station_kit as K
    import station_rooftop as R
    (c0, c1), (l0, l1) = s, _between(front, back)
    path, n = [], int((l1 - l0) / RIB_EVERY)
    for k in range(n):
        x, low, high = round(l0 + (k + 0.5) * (l1 - l0) / n, 3), ROOF_FOOT, ROOF_FOOT + RIB_DEEP
        path += [(x - RIB_W / 2 - 0.02, high), (x - RIB_W / 2, low), (x + RIB_W / 2, low), (x + RIB_W / 2 + 0.02, high)]
    K.sweep(st, f"{tag}_roof_ribs", [(l0, ROOF_FOOT + RIB_DEEP), *path, (l1, ROOF_FOOT + RIB_DEEP)], c0, c1, M.deck, ((l0 + l1) / 2, -50.0), crisp=True)
    for side, l, away in (("front", front, front - back), ("back", back, back - front)):
        K.sweep(st, f"{tag}_roof_edge_{side}", [(l, ROOF_FOOT), (l, ROOF_TOP)], c0, c1, M.fascia_paint, (l + away, ROOF_FOOT), tile=(2.0, 1.0))
    for end, x in (("in", c0), ("out", c1)):
        K.box(st, f"{tag}_roof_edge_{end}", (x - 0.02, x + 0.02), (l0, l1), (ROOF_FOOT, ROOF_TOP), M.fascia_paint, (2.0, 1.0))
    R.covering(st, f"{tag}_rooftop", s, (l0, l1), ROOF_TOP)


def _windows(st, M, name: str, s: tuple[float, float], l: tuple[float, float], u: tuple[float, float], panes: int, frame) -> None:
    """Panes side by side in a frame, between the faces l of a wall."""
    import station_kit as K
    (a, b), mid = s, (l[0] + l[1]) / 2
    K.sweep(st, f"{name}_glass", [(mid, u[0]), (mid, u[1])], a, b, M.glass, (mid + 1.0, 2.0), crisp=True)
    for k in range(panes + 1):
        x = a + (b - a) * k / panes
        K.box(st, f"{name}_post_{k}", (x - 0.04, x + 0.04), (mid - 0.06, mid + 0.06), u, frame, drop="z- z+")
    for k, uu in enumerate((u[0] + 0.04, u[1] - 0.04)):
        K.box(st, f"{name}_rail_{k}", s, (mid - 0.06, mid + 0.06), (uu - 0.04, uu + 0.04), frame, drop="x- x+")


def back_wall(st, M, tag: str, s: tuple[float, float], back: float, sgn: int, taken: list[tuple[float, float]]) -> None:
    """The floor behind the platform, the concrete wall at its back seen from both sides, and the bench along it,
    except at `taken`, where a stair or the elevator stands in front of the wall."""
    import station_kit as K
    (c0, c1), inner = s, back + sgn * BAY
    skin = inner + sgn * WALL
    wall, across = _between(inner, skin), _between(back, skin)
    K.sweep(st, f"{tag}_bay_floor", sorted([(back, PLAT), (inner, PLAT)], key=lambda p: -p[0]), c0, c1, M.brick, (back, 9.0), tile=(2.0, 2.0))
    K.sweep(st, f"{tag}_bay_under", [(back, WALL_FOOT), (skin, WALL_FOOT)], c0, c1, M.fascia, (inner, -50.0), tile=(3.0, 3.0))
    K.long_box(st, f"{tag}_wall_low", s, wall, (WALL_FOOT, SILL), M.fascia, (3.0, 3.0))
    K.long_box(st, f"{tag}_wall_high", s, wall, (LINTEL, ROOF_FOOT), M.fascia, (3.0, 3.0))
    K.long_box(st, f"{tag}_wall_ledge", s, _between(skin, skin + sgn * 0.08), (0.75, 0.95), M.fascia, (3.0, 1.0))
    for end, (a, b) in (("in", (c0, c0 + 0.2)), ("out", (c1 - 0.2, c1))):
        K.box(st, f"{tag}_wall_{end}", (a, b), across, (WALL_FOOT, ROOF_FOOT), M.fascia, (3.0, 3.0))
    at = beams(c0, c1)
    for k, x in enumerate(at):
        K.box(st, f"{tag}_pier_{k}", (x - PIER, x + PIER), wall, (SILL, LINTEL), M.fascia, (3.0, 3.0), drop="z- z+")
        for j, d in enumerate((-0.42, 0.42)):
            K.box(st, f"{tag}_rib_{k}_{j}", (x + d - 0.15, x + d + 0.15), _between(skin, skin + sgn * FIN_PROUD), (-0.35, ROOF_FOOT), M.fascia, (3.0, 3.0))
    for k, (x0, x1) in enumerate(zip(at, at[1:])):
        a, b = x0 + PIER, x1 - PIER
        if k % 2:
            _windows(st, M, f"{tag}_window_{k}", (a, b), wall, (SILL, LINTEL), PANES, M.mullion)
        else:
            _windows(st, M, f"{tag}_window_{k}", (a, b), wall, (SILL, LINTEL), 1, M.mullion)
            for j in range(FINS):
                x = a + (b - a) * (j + 0.5) / FINS
                K.box(st, f"{tag}_fin_{k}_{j}", (x - 0.07, x + 0.07), _between(inner + sgn * 0.02, skin + sgn * 0.12), (SILL, LINTEL), M.fascia, (3.0, 3.0), drop="z- z+")
        if any(a < t1 + 0.4 and t0 - 0.4 < b for t0, t1 in taken):
            continue
        K.box(st, f"{tag}_ledge_{k}", (a, b), _between(inner, inner - sgn * BENCH_DEEP), (PLAT + BENCH_HIGH - 0.12, PLAT + BENCH_HIGH), M.bench, (2.0, 1.0))
        for j, x in enumerate((a + 0.5, b - 0.5)):
            K.box(st, f"{tag}_ledge_{k}_foot_{j}", (x - 0.1, x + 0.1), _between(inner, inner - sgn * 0.35), (PLAT, PLAT + BENCH_HIGH - 0.12), M.bench, drop="z- z+")


def lamps(st, M, tag: str, s: tuple[float, float], mid: float) -> None:
    """Two warm tubes end to end across the platform, low on the side of every beam."""
    import station_kit as K
    for k, x in enumerate(beams(*s)):
        face = x - BEAM_W / 2
        K.box(st, f"{tag}_tube_case_{k}", (face - 0.16, face), (mid - 1.45, mid + 1.45), (BEAM_FOOT + 0.10, BEAM_FOOT + 0.24), M.lamp_case)
        for j, (l0, l1) in enumerate(((-1.40, -0.04), (0.04, 1.40))):
            K.box(st, f"{tag}_tube_{k}_{j}", (face - 0.14, face - 0.02), (mid + l0, mid + l1), (BEAM_FOOT + 0.04, BEAM_FOOT + 0.10), M.tube, crisp=True, drop="z+")


def boards(st, M, tag: str, s: tuple[float, float], mid: float, sgn: int, mouths: list[tuple[float, float]]) -> None:
    """The red train boards, the black direction boards, and green boards at the roof's ends, the stairs and the elevator."""
    import el_cerrito_signs as Signs
    import open_signs as H
    import station_open as O
    if not hasattr(M, "way_green"):  # the first board made sets the colour for the whole station
        M.way_green_paint = GREEN_PAINT
    at = beams(*s)
    nearest = lambda x: min(at, key=lambda q: abs(q - x))  # noqa: E731
    for k, j in enumerate((1, len(at) - 2)):
        O.led_board(st, M, f"{tag}_led_{k}", at[j], (mid - O.LED_W / 2, mid + O.LED_W / 2), BOARD_U, BEAM_FOOT)
    number, lines = Signs.TRAINS[sgn]
    for k, j in enumerate((3, len(at) - 4)):
        H.trains(st, M, f"{tag}_way_{k}", number, lines, at[j], mid, BEAM_FOOT, sgn)
    green = mid - sgn * GREEN_IN  # toward the track, clear of the name boards on the beam behind (sgn points away from the track)
    for k, (j, reader) in enumerate(((0, -1), (-1, 1))):
        H.way_out(st, M, f"{tag}_end_{k}", at[j], green, BEAM_FOOT, sgn, readers=(reader,), ahead=True)
    for k, (a, b) in enumerate(mouths):
        H.way_out(st, M, f"{tag}_exit_{k}", nearest((a + b) / 2), green, BEAM_FOOT, sgn)
    H.elevator(st, M, f"{tag}_lift", nearest(sum(s) / 2), green, BEAM_FOOT, sgn)


def window_wall(st, M, name: str, s: tuple[float, float], back: float, sgn: int) -> None:
    """[PHOTO] del Norte, toward Richmond: thirteen narrow windows over the parapet, just before the roof."""
    import station_kit as K
    wall = _between(back, back + sgn * WALL)
    _windows(st, M, name, s, wall, (SILL, 3.75), 13, M.frame)
    K.box(st, f"{name}_top", s, wall, (3.75, BEAM_FOOT + 0.2), M.fascia, (3.0, 3.0))


def demo() -> None:
    """Plain Python: the beams fit under the roof and clear the train."""
    at = beams(0.0, 91.5)
    assert BEAM_FOOT > 4.0 and 91.5 - at[-1] > BEAM_W / 2 and len(at) == 17, (len(at), at[-1])
    assert SILL < LINTEL < BEAM_FOOT < ROOF_FOOT < ROOF_TOP
    print("el_cerrito_roof self-check passed")


if __name__ == "__main__":
    demo()
