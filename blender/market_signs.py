"""The signs of BART's four stations under Market Street: Embarcadero, Montgomery, Powell and Civic Center. All of them are crisp parts that light themselves, so they can change without a new bake. The plates and
boards themselves are drawn in wall_names.py, lit_boards.py and way_boards.py; here is what each says and where it hangs.

[PHOTO] Wikimedia Commons, by station in data/reference/stations (SOURCES.md there names the authors):
  Powell      "Millbrae bound train, June 2019": the lit name board with the elevator at one end and the stairs at the other,
              platform 2's black board. "BART platform, November 2015": the pair of black boards before the bench, the green
              board "Exit Market, Powell, 5th St" over the bank that climbs south. "BART platform, September 2017": the two green
              rows at the bank that climbs north from the south end. "BART trains, December 2023": the rows at the north bank.
  Montgomery  "Daly City bound train, July 2019": the pair of green boards, one with the elevator's row. "BART train, October
              2017": platform 2's black board, and the white name on the upper wall between the pipes.
              Walking tour of July 2023 (youtu.be/CjfJ58YJx1M, 5:19 to 5:27): the backs of the green pair, black boards with the
              trains of either platform.
  Civic       "BART Yellow Line train approaching, January 2026": the Elevator board and the lit name board. "BART Blue Line
              train, January 2026": platform 2's board and the white name in the blue band.
  Embarcadero "BART platform, October 2017": the lit name board. "SFO/Millbrae train, July 2020": platform 1's black board.
[GUESS] the same boards on the sides and at the places that no photo shows.

Imported by the four Market Street station scripts and their *_climbs.py. Its checks run without Blender:
python3 blender/market_signs.py
"""
from __future__ import annotations

import lit_boards
import sign_lettering as T
import wall_names
import way_boards as W

INCH = 0.0254
NAMES = {"powell": "Powell", "montgomery": "Montgomery", "civic_center": "Civic Center", "embarcadero": "Embarcadero"}
TRAINS = {"2": ("Richmond, Antioch,", "Dublin/Pleasanton, Berryessa"), "1": ("Daly City, Millbrae",)}  # [PHOTO] the words of Civic Center 2026
BAND_CAP = 6 * INCH  # [PHOTO] the white name on the upper wall: three quarters of the space between the pipes
BAND_PLATE = (1.15, 1.7)  # its plate, wider than the name and higher than a capital by these
PLATE_TONE = {"embarcadero": ((0.84, 0.80, 0.73), 0.18)}  # [PHOTO] September 2019: brighter than the wall. The plates have no baked light, and in this dark
# station they came out blue-grey, so they glow a little
CLAMP_ROOM = 0.75  # from the middle of a name to the nearest clamp of the pipes beside it: half of "Montgomery" and a hand
WAY_OUT = ("escalator", "stairs", "exit")  # [PHOTO] the squares after the arrow, from the row's end
TO_LIFT = ("elevator", "exit", "wheelchair")
FOOT = 12 * INCH


def _materials(M, station: str) -> None:
    """Colours that the four builders do not have."""
    import station_kit as K
    W._materials(M)
    if not hasattr(M, "plate"):
        colour, glow = PLATE_TONE.get(station, ((0.80, 0.81, 0.80), 0.0))
        M.plate = K.material("name_plate", colour, 0.4, emit=glow)
        M.plate_ink = K.material("name_plate_ink", wall_names.ink(station), 0.5)
        M.band_white = K.material("band_white", (0.90, 0.90, 0.88), 0.5, emit=0.45)  # [PHOTO] Montgomery, October 2017: the brightest thing on the dark band
        M.sign = K.material("name_sign", (0.80, 0.82, 0.82), 0.5, emit=1.0)


def wall_plates(st, M, station: str, places, walls: tuple[float, float], top: float) -> None:
    """The white name plates on both walls. walls: the l of our track's wall and of the other track's."""
    _materials(M, station)
    for k, s in enumerate(places):
        for wall, facing in zip(walls, (1, -1)):
            wall_names.plate(st, station, f"plate_{'r' if facing > 0 else 'l'}_{k}", s, wall, top, facing, M)


def between(s: float, first: float, pitch: float, room: float = CLAMP_ROOM) -> float:
    """The place nearest to s that keeps room to every pipe clamp. first: one clamp's place, the others follow every pitch metres."""
    away = (s - first + pitch / 2) % pitch - pitch / 2
    return s if abs(away) >= room else s - away + (room if away >= 0 else -room)


def band_names(st, M, station: str, places, wall: float, base: float, ground=None, cap: float = BAND_CAP) -> None:
    """The station's name in white on the upper wall by our track. ground: the colour of the thin plate under it at Civic
    Center; at Montgomery and Powell the letters stand straight on the concrete [PHOTO]."""
    import bpy
    import station_kit as K
    _materials(M, station)
    for k, s in enumerate(places):
        t = T.line(st, f"band_name_{k}", NAMES[station], cap, (s, wall + 0.018, base), 1, M.band_white)
        if ground is None:
            continue
        bpy.context.view_layer.update()
        half, high = BAND_PLATE[0] * t.dimensions.x / 2, BAND_PLATE[1] * cap
        K.box(st, f"band_plate_{k}", (s - half, s + half), (wall, wall + 0.012), (base + cap / 2 - high / 2, base + cap / 2 + high / 2), ground, crisp=True)


def name_board(st, M, station: str, name: str, s: float, l: float, u: float, hang, *, lift: int, stairs: int) -> None:
    """The lit name board along the platform. lift, stairs: which way (+1 or -1 of s) the elevator and the nearest way up are."""
    _materials(M, station)
    same = lift == stairs
    lit_boards.board(st, M, name, NAMES[station], s, l, u, to=lift, down=False, stairs=same, escalator=same, hang=hang,
                     back=() if same or station == "powell" else ("escalator", "stairs"), apart=not same and station == "powell",
                     face=None if same else lit_boards.WIDE)


def train_boards(st, M, station: str, name: str, s: float, middles: dict[str, float], u: float, hang) -> None:
    """The black boards across the platform, read from both ways. middles: the platform's number and its board's l."""
    _materials(M, station)
    for number, l in middles.items():
        W.trains(st, M, f"{name}_{number}", number, TRAINS[number], s, l, u, toward=-1 if number == "2" else 1, plane=number == "1", hang=hang)


def train_back(st, M, station: str, name: str, number: str, s: float, l: float, u: float, facing: int) -> None:
    """The black face with a platform's trains on the back of a green board 8 ft long [FILM] Montgomery, July 2023."""
    _materials(M, station)
    lines = TRAINS[number]
    W.trains(st, M, f"{name}_back", number, lines, s, l, u, toward=-1 if number == "2" else 1, plane=number == "1", faces=(facing,), long=W.LONG,
             shape=W.LONG_ONE if len(lines) == 1 else W.LONG_TWO, between=number == "1", case=False)


def ways(*streets: str, lift: bool = False) -> tuple[W.Row, ...]:
    """The green rows over a way up: one for each list of streets, and one for the elevator."""
    rows = [W.Row(W.GREEN, "Exit", WAY_OUT, "up", "left", True, words, far="up" if k == 0 else "bent_up") for k, words in enumerate(streets or ("",))]
    return (*rows, *((W.Row(W.GREEN, "Elevator to Concourse", TO_LIFT, "up", "left"),) if lift else ()))


def long_enough(row: W.Row) -> float:
    """The shortest board in whole feet that takes the row."""
    import math
    begin = W.layout(row)[-1][2] + W.length(row.words, W.CAPITAL, T.BOLD_FONT)
    if row.then:
        begin += W.BOX_PAD + W.WORD_GAP + W.length(row.then, W.CAPITAL, T.BOLD_FONT)
    return math.ceil((begin + (W.FIRST + W.TILE if row.far else 0.1)) / FOOT) * FOOT


def way_up(st, M, station: str, name: str, rows: tuple[W.Row, ...], s: float, l: float, u: float, climbs: int, hang, *, wide: float | None = None) -> None:
    """A green board across the platform before a climb that goes toward climbs (+1 or -1 of s). A single board at the foot of a
    climb has a plain black back [FILM]: Powell, July 2026 (youtu.be/X_ys53VjPd0, 4:41), and Montgomery, July 2023. Boards in
    pairs out on the platform name the trains [FILM]: Powell, January 2023 (youtu.be/NxtVuiCDhaA, 3:26); train_boards() draws
    those, and train_back() puts them on the back of Montgomery's green pair."""
    _materials(M, station)
    W.board(st, M, name, {-climbs: rows}, s, l, u, wide=wide or max(W.SHORT, *(long_enough(r) for r in rows)), row=W.ROW, hang=hang)


def elevator(st, M, station: str, name: str, s: float, l: float, u: float, reader: int = -1, hang=None) -> None:
    """[PHOTO] Civic Center 1: the short green board over the way to the elevator, without an arrow."""
    _materials(M, station)
    W.board(st, M, name, {reader: (W.Row(W.GREEN, "Elevator", TO_LIFT, None, "left"),)}, s, l, u, wide=W.SHORT, row=W.ROW, hang=hang)


def nearest(s: float, feet) -> int:
    """Which way the nearest way up is."""
    return 1 if min(feet, key=lambda f: abs(f - s)) > s else -1


def check() -> None:
    assert set(NAMES) <= set(wall_names.PLATES)
    assert nearest(5.0, (2.0, 9.0)) == -1 and nearest(6.0, (2.0, 9.0)) == 1
    for s, want in ((6.0, 6.0), (4.2, 4.75), (3.9, 3.25)):
        assert abs(between(s, 0.0, 4.0) - want) < 1e-9
    assert [r.far for r in ways("a", "b", lift=True)] == ["up", "bent_up", None]


if __name__ == "__main__":
    check()
    print("market_signs: checks passed")
