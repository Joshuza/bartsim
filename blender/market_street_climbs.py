"""The ways up at Powell St and Montgomery St: banks of escalators beside a stair, walled in white panels
under the concourse they climb to, and the lift's lobby past the fare gates at the platform's end.
Both stations share one cross-section, so one module serves both; a station gives its Layout.

Sources:
  [FILM]   cab film, frames 41940 to 42586 (Powell) and 44150 to 44822 (Montgomery), measured on the
           platform floor with station_film.py: +- 1 m along the track, 0.3 m across.
  [MAP]    the 511 SF Bay (MTC) station maps of both stations: three banks climbing north, south and
           north, with the Muni level between the platform and the concourse, and a lift at the north end.
  [SRC]    bart.gov/about/planning/sf-escalators: five platform escalators at each station.
  [CABCAM] BART's 2025 Cab Cam.
  [GUESS]  not visible in any of these.

Imported by build_station_montgomery.py, build_station_powell.py, montgomery_climbs.py and civic_center_climbs.py.
Its check runs without Blender: python3 blender/market_street_climbs.py
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

import numpy as np

import market_signs
import station_concourse as C
import station_film as F
import station_fittings as S
import station_kit as K

STEPS_UP = 56  # 7 in risers to the concourse, as at Embarcadero: the same three levels under the same street [GUESS]
WALLS_FROM = 5.2  # [CABCAM] f0399: the white walls start beside the escalators' upper half, about 5 m past their foot
WALL_THICK = 0.17  # clear of the columns; the beams round the opening stay inside it (FLUSH)
FLUSH = 0.005  # two faces in one plane flicker, so one of them stands back by this much
PANEL = 1.22  # [GUESS] 4 ft panels
GATE_HIGH = 1.05
HALL_DIM = 0.5  # 1 once a station is baked with station_concourse's lower lamps
HALL_PANEL = Path(__file__).resolve().parents[1] / "data/stations/montgomery/tex/hall_panel.png"
HALL_TILE = (0.11, 0.19)  # [COMMONS] two rows of round bumps, close together, each about 11 cm wide


class Bank(NamedTuple):
    tag: str
    foot: float
    d: int
    back: float  # s of the closed end of its walls
    escalators: int
    mouth: float = WALLS_FROM  # where its walls begin, metres past the foot (less than 0: before it)


class Layout(NamedTuple):
    plat: float
    soffit: float  # underside of the ceiling's ribs
    slab: float
    centre: float
    enc: tuple[float, float]  # outer faces of the white walls
    banks: tuple[Bank, ...]
    steps: int = STEPS_UP
    esc_pitch: float = 1.45  # from one escalator to the next
    stair_near: bool = False  # the stair, and not the escalators, on the train's side of a bank that climbs north
    panel: float = PANEL  # width of the walls' panels, or 0 for walls without joints
    wall: float = WALL_THICK

    @property
    def concourse(self) -> float:
        return self.plat + self.steps * S.RISER

    @property
    def well(self) -> tuple[float, float]:
        return self.enc[0] + self.wall, self.enc[1] - self.wall

    def turned(self, l: tuple[float, float]) -> tuple[float, float]:
        return 2 * self.centre - l[1], 2 * self.centre - l[0]


def plan(y: Layout, b: Bank) -> C.Plan:
    return C.climb_plan(b.foot, b.d, y.plat, y.soffit, y.slab, y.concourse, stair=y.steps)


def openings(y: Layout) -> list[C.Box]:
    return [C.opening_box(plan(y, b), y.well) for b in y.banks]


def lanes(y: Layout, b: Bank) -> tuple[list[tuple[float, float]], tuple[float, float]]:
    """The escalators [FILM: at Powell on the train's left as it arrives], and the stair in the width that is left."""
    l0, l1 = y.well[0] + 0.05, y.well[1] - 0.05
    esc = [(l0 + y.esc_pitch * k, l0 + y.esc_pitch * (k + 1) - 0.05) for k in range(b.escalators)]
    stair = (l0 + y.esc_pitch * b.escalators, l1)
    return (esc, stair) if (b.d > 0) != y.stair_near else ([y.turned(e) for e in esc], y.turned(stair))


def walls(st: K.Station, M, y: Layout, b: Bank, p: C.Plan) -> None:
    """White panels on a dark base with a dark band at the top, from beside the escalators to the closed end."""
    front = p.s(b.mouth)
    span, name = tuple(sorted((front, b.back))), f"bank_{b.tag}"
    open_end = "x-" if b.d > 0 else "x+"
    (e0, e1), (w0, w1) = y.enc, y.well
    K.box(st, name, span, y.enc, (y.plat, y.slab), M.enclosure, (0.2, 0.2), drop=f"z- z+ {open_end}")
    wide = (span[0] - 0.015, span[1] + 0.015)
    lifts = S.ESC_LANDING + 1.7 / S.ESC_SLOPE  # how far past the foot the escalators' undersides leave the floor
    seen = b.mouth < lifts  # the floor between the walls shows, so the base may not cover it
    K.box(st, f"{name}_base", wide, (e0 - 0.015, e1 + 0.015), (y.plat, y.plat + 0.12), M.trim, drop=f"z- {open_end}{' z+' if seen else ''}")
    K.box(st, f"{name}_top", wide, (e0 - 0.015, e1 + 0.015), (3.95, 4.10), M.trim, drop=f"z- z+ {open_end}")
    if y.panel:
        joint = K.box(st, f"{name}_joints", (span[0] + y.panel, span[0] + y.panel + 0.012), (e0 - 0.003, e1 + 0.003), (y.plat + 0.12, 3.95), M.grey, drop="x- x+ z- z+")
        K.array(joint, int((span[1] - span[0]) / y.panel - 0.1), y.panel)
    for k, l in enumerate(((e0 - 0.06, w0 + 0.02), (w1 - 0.02, e1 + 0.06))):  # the black frame round the mouth
        K.box(st, f"{name}_jamb_{k}", (front - 0.07, front + 0.07), l, (y.plat, y.slab), M.trim, drop="z- z+")
    low = lambda x: max(y.plat, p.line(x) - 1.7)  # noqa: E731  below this the flights hide the wall
    bend = [(lifts, y.plat)] if seen else []
    inner = [(b.mouth, low(b.mouth)), *bend, (p.shut_at, low(p.shut_at)), (p.shut_at, y.slab), (b.mouth, y.slab)]
    lining = getattr(M, "enclosure_inner", M.enclosure)
    for k, l in enumerate((w0 + FLUSH, w1 - FLUSH)):
        C.sheet(st, f"{name}_inner_{k}", [(p.s(x), l, u) for x, u in inner], (p.s(7.0), y.centre, 3.0), lining)


def bank(st: K.Station, M, hall: dict, y: Layout, b: Bank, font) -> None:
    p, (escs, stair) = plan(y, b), lanes(y, b)
    walls(st, M, y, b, p)
    # [PHOTO Powell September 2017] the comb plates and step noses are grey metal, not the columns' polished
    # steel, which mirrors the lit ceiling and shows near white
    plates = SimpleNamespace(**{**vars(M), "steel": M.grey})
    for k, l in enumerate(escs):  # [FILM] glass balustrades over solid stainless sides
        S.escalator(st, plates, f"bank_{b.tag}_esc_{k}", b.foot, b.d, l, y.concourse, u0=y.plat, side=M.plain_steel)
    start = b.foot + b.d * C.stair_start(p, y.steps)  # so that both reach the top together
    C.flights(st, M, f"bank_{b.tag}_stair", start, b.d, stair, y.plat, y.steps, cheek=M.plain_steel, cheek_up=0.6, rail=M.grey,
              landing_in=0.05)  # the landing's edge 5 cm into the 0.1 m cheeks, in neither of their faces, as at Glen Park
    C.climb_well(st, M, hall, f"well_{b.tag}", p, y.well, rim_mat=M.white, font=font, rim_wide=min(C.RIM_WIDE, y.wall - FLUSH))


def closed_end(st: K.Station, M, y: Layout, b: Bank) -> None:
    """[FILM, Powell 42150] the blank end of a bank that climbs toward the arriving train: steel posts at its
    corners, a yellow telephone and two notices."""
    out, name = b.d, f"bank_{b.tag}_end"
    at = lambda a, c: tuple(sorted((b.back + out * a, b.back + out * c)))  # noqa: E731
    for k, l in enumerate(y.enc):
        K.cylinder(st, f"{name}_post_{k}", b.back, l, (y.plat, y.soffit), 0.16, M.plain_steel, 16)
    K.box(st, f"{name}_phone", at(0.0, 0.16), (y.centre - 0.9, y.centre - 0.55), (y.plat + 0.95, y.plat + 1.55), M.yellow)
    for k, l in enumerate((y.centre + 0.2, y.centre + 1.0)):
        K.box(st, f"{name}_notice_{k}", at(0.0, 0.03), (l, l + 0.55), (y.plat + 1.10, y.plat + 1.85), M.trim)
        K.box(st, f"{name}_paper_{k}", at(0.03, 0.035), (l + 0.04, l + 0.51), (y.plat + 1.14, y.plat + 1.81), M.paint)
        notice_print(st, M, f"{name}_print_{k}", b, 0.039, (l + 0.04, l + 0.51), (y.plat + 1.14, y.plat + 1.81), k)


def notice_print(st: K.Station, M, name: str, b: Bank, out: float, l: tuple[float, float], u: tuple[float, float], k: int) -> None:
    """[FILM 42150] the print on a notice sheet, so that it reads as a notice and not as an empty frame: BART's Title VI
    notice, which it posts in every station, in English on the first sheet and in Spanish on the second (bart_notices.py draws
    them.py lays the same on the live model). OUT metres in front of the wall, facing
    away from it; the picture's top left is at the reader's left."""
    mat = getattr(M, ("notice_en", "notice_es")[k % 2], None)
    if mat is None:
        return
    x = st.x(b.back + b.d * out)
    left, right = (l[0], l[1]) if b.d > 0 else (l[1], l[0])
    K.picture(st, name, (x, left, u[1]), (0, right - left, 0), (0, 0, u[0] - u[1]), mat)


def map_cases(st: K.Station, M, y: Layout, b: Bank, map_uv: tuple[float, float, float, float], s: float | None = None) -> None:
    """[FILM] a lit case on each long wall of a bank, for whoever waits beside it: at s, or halfway along the wall."""
    s = (b.back + b.foot + b.d * b.mouth) / 2 if s is None else s
    for k, (l, out) in enumerate(zip(y.enc, (-1, 1))):
        face = l + out * 0.07
        K.box(st, f"bank_{b.tag}_case_{k}", (s - 0.62, s + 0.62), tuple(sorted((l, face))), (y.plat + 0.62, y.plat + 2.15), M.trim)
        K.picture(st, f"bank_{b.tag}_map_{k}", (st.x(s + out * 0.52), face + out * 0.005, y.plat + 2.08), (-out * 1.04, 0, 0), (0, 0, -1.41), M.ads, uv=map_uv)


def lift_gates(st: K.Station, M, y: Layout, a: float, l: tuple[float, float], font) -> None:
    """The fare gates in front of the lift, and the sign over them."""
    (l0, l1), mid, top = l, y.centre, y.plat + 2.9
    for k, c in enumerate((l0 + 0.14, mid, l1 - 0.14)):
        K.bevelled(K.box(st, f"gate_{k}", (a, a + 1.6), (c - 0.13, c + 0.13), (y.plat, y.plat + GATE_HIGH), M.plain_steel, drop="z-"), 0.02)
        K.box(st, f"gate_{k}_top", (a + 0.1, a + 0.45), (c - 0.09, c + 0.09), (y.plat + GATE_HIGH, y.plat + GATE_HIGH + 0.02), M.trim, drop="z-")
        K.box(st, f"gate_{k}_light", (a - 0.01, a), (c - 0.06, c + 0.06), (y.plat + 0.78, y.plat + 0.90), M.green, crisp=True)
    for k, (c0, c1) in enumerate(((l0 + 0.28, mid - 0.14), (mid + 0.14, l1 - 0.28))):
        K.box(st, f"gate_flap_{k}", (a + 0.79, a + 0.81), (c0, c1), (y.plat + 0.15, y.plat + 1.75), M.glass, crisp=True)
    market_signs.elevator(st, M, "powell", "lobby_sign", a - 0.41 - market_signs.W.CASE_HALF, mid, top + 0.29)


def lift_lobby(st: K.Station, M, hall: dict, y: Layout, s: tuple[float, float], l: tuple[float, float], font, gates: bool = True) -> None:
    """[FILM, MAP] past the platform's north end: fare gates across the gap between the end rooms (s[0]) and
    the lift's doors in the steel wall behind them (s[1]). The sizes are a [GUESS] from BART's new gates.
    gates: False where the station puts its gates and the Elevator sign somewhere else."""
    if gates:
        lift_gates(st, M, y, s[0], l, font)
    (a, b), (l0, l1), mid = s, l, y.centre
    K.box(st, "lift_wall", (b, b + 0.3), l, (y.plat, y.slab), M.plain_steel, (1.0, 1.0), drop="x+")
    K.box(st, "lift_frame", (b - 0.05, b), (mid - 0.75, mid + 0.75), (y.plat, y.plat + 2.35), M.trim, drop="x+ z-")
    for k, (c0, c1) in enumerate(((mid - 0.60, mid - 0.006), (mid + 0.006, mid + 0.60))):
        K.box(st, f"lift_door_{k}", (b - 0.07, b - 0.05), (c0, c1), (y.plat + 0.02, y.plat + 2.15), M.plain_steel, drop="x+ z-")
    K.box(st, "lift_call", (b - 0.03, b), (mid - 1.05, mid - 0.90), (y.plat + 0.95, y.plat + 1.25), M.grey, drop="x+")
    K.box(st, "lift_call_light", (b - 0.035, b - 0.03), (mid - 1.0, mid - 0.95), (y.plat + 1.08, y.plat + 1.13), M.lightbox, crisp=True)
    top = y.plat + 2.9
    C.sheet(st, "lobby_ceiling", [(a - 0.4, l0, top), (b, l0, top), (b, l1, top), (a - 0.4, l1, top)], (a, mid, 0.0), hall["ceiling"])
    C.sheet(st, "lobby_front", [(a - 0.4, l0, top), (a - 0.4, l1, top), (a - 0.4, l1, y.slab), (a - 0.4, l0, y.slab)], (a - 9.0, mid, top), getattr(M, "enclosure_inner", M.enclosure))
    K.box(st, "lobby_lamp", (a + 0.6, a + 1.8), (mid - 0.15, mid + 0.15), (top - 0.05, top - 0.01), M.tube, crisp=True)
    K.bake_lamp(st, "L_lobby", "AREA", (st.x(a + 1.2), mid, top - 0.12), 70.0, (1.0, 0.95, 0.88), size=0.8)


def hall_look(M) -> dict:
    """[COMMONS: Montgomery BART escalator.JPG; BART paid area at Montgomery station, June 2019; Corridor next to BART paid area at
    Powell station, June 2019] white panels of small round bumps on a black foot, grey concrete over the opening, a pale stone floor.
    The colours are HALL_DIM of the real ones, because the baked light there is twice too strong."""
    dim = lambda *c: tuple(v * HALL_DIM for v in c)  # noqa: E731
    return {**C.materials(), "wall": K.material("hall_panel", dim(0.8, 0.78, 0.73), 0.45, tex=HALL_PANEL), "wall_tile": HALL_TILE,
            "slope": K.material("hall_concrete", dim(0.50, 0.50, 0.49), 0.85), "ceiling": K.material("hall_ceiling", dim(0.78, 0.76, 0.71), 0.8),
            "floor": K.material("hall_floor", dim(0.62, 0.58, 0.50), 0.4), "foot": M.trim}


def hall_panel() -> None:
    """Draws HALL_PANEL [DRAWN after the photos above]: rows of round bumps, lit from above."""
    n, (w, h) = 128, HALL_TILE
    y, x = np.mgrid[0:n, 0:n] / n
    shade = np.full((n, n), 0.80)
    for cx, cy in ((0, 0), (1, 0), (0, 1), (1, 1), (0.5, 0.5)):
        dx, dy = (x - cx) * w, (y - cy) * h
        r = np.hypot(dx, dy) / (w / 2)
        lit = 1.02 - 0.24 * np.clip(dy / (w / 2), -0.35, 1) - 0.14 * np.clip(r, 0, 1) ** 4  # row 0 is the top of the picture
        shade = np.where(r < 1, lit, shade)
    light = shade[..., None] * np.array([0.80, 0.78, 0.73]) * HALL_DIM
    F.write_image(np.clip(1.055 * light ** (1 / 2.4) - 0.055, 0, 1).astype(np.float32), HALL_PANEL)  # a picture holds sRGB


def build(st: K.Station, M, y: Layout, font, map_uv: tuple[float, float, float, float], cases: dict[str, float] | None = None) -> dict:
    """Every bank. The openings must have been cut already (C.cut_openings with openings()). cases: s of a bank's map
    cases by its tag, where halfway along its walls a column stands."""
    hall = hall_look(M)
    for b in y.banks:
        bank(st, M, hall, y, b, font)
        closed_end(st, M, y, b)
        map_cases(st, M, y, b, map_uv, (cases or {}).get(b.tag))
    return hall


def check(y: Layout, plat: tuple[float, float]) -> None:
    """The walls reach past where each climb goes through the ceiling, and no bank stands in another's way."""
    spans = []
    for b in y.banks:
        p = plan(y, b)
        assert p.top >= C.flights_run(y.steps), "the stair would start before the escalator's foot"
        assert b.d * (b.back - p.s(p.shut_at)) > 0.2, (b, p)
        spans.append(tuple(sorted((b.foot, b.back))))
        for side in lanes(y, b)[0] + [lanes(y, b)[1]]:
            assert y.well[0] < side[0] < side[1] < y.well[1] and side[1] - side[0] > 1.3, side
    assert all(a[1] < b[0] for a, b in zip(spans, spans[1:])) and plat[0] < spans[0][0] and spans[-1][1] < plat[1], spans
    rooms = sorted(plan(y, b).span(plan(y, b).hall_at - C.ROOM_BEHIND, plan(y, b).top + C.ROOM_PAST) for b in y.banks)
    assert all(a[1] < b[0] for a, b in zip(rooms, rooms[1:])), rooms


if __name__ == "__main__":
    hall_panel()
    check(Layout(1.07, 4.17, 4.85, 7.65, (4.75, 10.55), (Bank("a", 8874.0, 1, 8896.0, 2), Bank("b", 8952.0, -1, 8938.5, 1),
                                                         Bank("c", 9011.5, 1, 9031.0, 2))), (8844.5, 9054.6))
    print("market_street_climbs: self-check passed")
