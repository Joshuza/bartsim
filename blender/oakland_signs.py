"""The signs of 12th St Oakland and 19th St Oakland: the name plates on the track walls, the lit name
boards, the old dark names on the edge beams, the green boards to the street, the black boards with the trains, and the
elevators' boards.

Both stations have the same set. blender/build_station_red_oakland.py calls upper() and lower(), blender/oakland_climbs.py
calls elevator(). The boards themselves are drawn by the shared modules named below.

Sources:
  [CABCAM] the stops at n 296.3 s (12th St) and n 306.8 s (19th St) of "Red Line from Millbrae to Richmond", and a scan of the
           wall frame by frame as the train runs in (data/stations/signs_1215/slit_12_19.py).
  [PHOTO]  Wikimedia Commons, data/reference/stations/12th_st and 19th_st, by their number in that folder.
  [GUESS]  nothing shows it.

Self-check, no Blender needed: python3 blender/oakland_signs.py
"""
from __future__ import annotations

import dark_boards
import lit_boards
import oakland_climbs as W
import wall_names
import way_boards as B
from way_boards import BLACK, GREEN, Row

STATION = {"12th": "12th_st", "19th": "19th_st"}  # in wall_names.PLATES
LIT = {"12th": "12th St/Oakland", "19th": "19th St/Oakland"}
OLD = {"12th": "OAKLAND CITY CENTER - 12 ST", "19th": "19 STREET OAKLAND"}  # [PHOTO] 12th 11, 19th 18

PLATE_TOP = {"12th": 2.93, "19th": 2.865}  # [CABCAM] its upper edge, measured against the wall's height
PLATE_FIRST = {"12th": 4.6, "19th": 1.0}  # [CABCAM] f0594, f0614: the plate beside the stopped train, metres past the cab, laid over our own picture
PLATE_PITCH = {"12th": 20.0, "19th": 11.6}  # [CABCAM] from one to the next, stretched like the platform (oakland_climbs.py)
PLATE_CLEAR = 3.5  # from a plate's middle to a poster's: where a poster hangs there is no plate, as in the film

BOARD_U = 3.74  # the middle of everything that hangs [CABCAM]
LIT_X = -5.7  # [CABCAM] the lit board ends 4.2 m before a bank, over the island's middle
TRAINS_AFTER = 6.0  # [PHOTO] 19th 3: the black board stands behind the red one, farther in the photo [GUESS]
EDGE_L = 3.3  # the middle of a platform's board, beside its edge beam
GREEN_WIDE = BLACK_WIDE = 100 * B.INCH  # [FIT] 12th 10 and 11, 19th 10 and 14: the words against the board (data/stations/signs_1215/sign_pairs.py)
LOWER_GREEN, LOWER_TWO = 68 * B.INCH, 100 * B.INCH  # [FIT] 19th 16; 19th 20 shows the left end of the board with two rows
GAP = 0.04  # half the gap between the green and the black board over a zigzag stair
PLATFORM_LONG, SOUTH_LONG = 60 * B.INCH, 90 * B.INCH  # [PHOTO] 19th 17 and 7, 12th 7: length against height
SOUTH = "Berryessa, Millbrae"  # [PHOTO] 12th 7, 10 and 11, 19th 20
PLAZA_WIDE = 2.86  # [PHOTO] 12th 13: it fills the lower platform from the beam to the wall
LOWER_LIT_U = 3.95  # [CABCAM red_south f0285]


# ================================================================ plain numbers

def plate_places(key: str, cam: float, plat: tuple[float, float], posters: list[float]) -> list[float]:
    """s of the name plates along a wall: an even row through the one beside the stopped train, without those where a
    poster hangs."""
    first, pitch = cam + PLATE_FIRST[key], PLATE_PITCH[key]
    row = [first + k * pitch for k in range(-40, 40)]
    return [s for s in row if plat[0] + 2 < s < plat[1] - 2 and all(abs(s - p) > PLATE_CLEAR for p in posters)]


def open_above(L: W.Climbs, s: float, half: float) -> bool:
    """Is there no ceiling to hang a board from?"""
    return any(a < s + half and s - half < b for a, b in L.voids)


def lit_places(L: W.Climbs) -> list[float]:
    """s of the lit name boards: before every bank, and where the film shows one between banks; one that would meet the sign
    over a climb's foot stands as far before that climb as before a bank. None hangs under an opening."""
    half, climbs = 5 * 0.3048, (*L.banks, *L.zigzags)
    out = [W.at(b, LIT_X) for b in L.banks]
    for s in L.names:
        met = next((k for k in climbs if abs(W.at(k, W.SIGN_X) - s) < half + 0.3), None)
        s = W.at(met, LIT_X) if met else s
        if all(abs(s - o) > 8.0 for o in out):
            out.append(s)
    return sorted(s for s in out if not open_above(L, s, half))


def up_kind(climb) -> str:
    return "escalator" if isinstance(climb, W.Bank) and climb.kind == "short" else "stairs"


def arrow_end(l: float, c: float, facing: int) -> str:
    """The end of a board over the island where its arrow stands: the one toward the island's middle. facing: the s direction
    it looks, so its reader's right is the same direction of l [PHOTO] 12th 10 and 11, 19th 10 and 14, both film stops."""
    return "right" if (c - l) * facing > 0 else "left"


def lower_signs(L: W.Climbs) -> list[tuple]:
    """Before each way up from the lower platform: (climb, s, the direction people walk in, its rows)."""
    out = []
    for b in L.banks:
        r = W.rider(b)
        if b.kind == "down":  # this one ends on our platform
            rows = (Row(BLACK, "Richmond, Antioch", ("escalator",), "up"),)
        else:
            plaza = b.exit == "14th St" and b.kind == "stair"  # [PHOTO] 12th 13
            rows = (Row(GREEN, "Exit", ("exit",) if plaza else ("escalator", "exit"), "up", boxed=True, then="14th St, Frank Ogawa Plaza" if plaza else b.exit),)
            if plaza:
                rows += (Row(BLACK, "Richmond, Antioch"),)
        out.append((b, W.at(r, -14.6), r.d, rows))
    for z in L.zigzags:  # these pass our platform on their way to the street
        out.append((z, W.at(z, -3.8), z.d, (Row(GREEN, "Exit", ("stairs", "exit"), "up", boxed=True, then=z.exit), Row(BLACK, "Richmond, Antioch"))))
    return out


def lower_trains(L: W.Climbs, plat: tuple[float, float]) -> list[float]:
    """s of the black boards with the trains over the lower platform, clear of the signs at the ways up."""
    out, taken = [], [s for _, s, _, _ in lower_signs(L)]
    for s in range(int(plat[0] + 30), int(plat[1] - 20), 60):
        while any(abs(s - t) < 3.0 for t in taken):
            s += 3.0
        out.append(s)
    return out


def lower_arrivals(L: W.Climbs, plat: tuple[float, float]) -> list[float]:
    """s of the red arrival boards over the lower platform: each before a black board for someone who looks the way the trains
    run [PHOTO] 12th 8 (August 2025), 19th 22; how far before is the upper platform's TRAINS_AFTER, clear of the other signs."""
    taken = [s for _, s, _, _ in lower_signs(L)]
    out = []
    for s in lower_trains(L, plat):
        s += TRAINS_AFTER
        while any(abs(s - t) < 2.0 for t in taken):
            s += 1.0
        out.append(s)
    return out


def ended(rows: tuple[Row, ...], end: str, arrow: bool = True) -> tuple[Row, ...]:
    return tuple(r._replace(end=end, arrow=r.arrow if arrow else None) for r in rows)


# ================================================================ the pieces

def materials(m) -> dict:
    """The colours of these signs, for the builder's own namespace; m makes a material."""
    return dict(
        plate=m("name_plate.new", (0.80, 0.81, 0.80), 0.5, emit=0.30),  # not stn_name_plate: sim/src/wallPlates.js would light that one tan
        dark_board=m("beam_name", (0.022, 0.020, 0.018), 0.5),  # [PHOTO] 12th 11, 19th 18: as dark as the beam
        dark_letters=m("beam_letters", (0.74, 0.72, 0.68), 0.5, emit=0.10),
    )


def plates(st, M, key: str, name: str, places: list[float], l: float, facing: int) -> None:
    for i, s in enumerate(places):
        wall_names.plate(st, STATION[key], f"{name}_{i}", s, l, PLATE_TOP[key], facing, M)


def lit(st, M, L: W.Climbs, key: str, name: str, s: float, l: float, u: float, faces: tuple[int, ...], hang, upper: bool) -> None:
    """One lit name board. Its symbols for the elevator stand at the low end of the platform, where it is; 19th St has another
    one at the high end [PHOTO] 19th 12 and 18, and 12th St shows there what climbs on that side [CABCAM], 12th 10."""
    on = [b for b in L.banks if b.w > s and b.d > 0]
    back = ("elevator", "stairs") if key == "19th" and upper else ("escalator", "stairs") if upper and any(b.kind == "short" for b in on) else ("stairs",)
    lit_boards.board(st, M, name, LIT[key], s, l, u, to=-1, down=False, faces=faces, escalator=True, back=back, hang=hang)


def climb_signs(st, M, L: W.Climbs, c: float, hang) -> None:
    """Over the foot of each climb the green board to the street, and over a way down the black board with its trains."""
    for k in (*L.banks, *L.zigzags):
        bank, f = isinstance(k, W.Bank), -k.d
        side = 1 if bank else -1  # the lane up: the far one of a bank, the near one of a zigzag stair
        s, l = W.at(k, W.SIGN_X), c + side * (GAP + GREEN_WIDE / 2)
        rows = ended((Row(GREEN, "Exit", (up_kind(k), "exit"), "up", boxed=True, then=k.exit),), arrow_end(l, c, f))
        B.board(st, M, f"way_{k.name}", {f: rows, -f: ended(rows, arrow_end(l, c, -f), False)}, s, l, BOARD_U, wide=GREEN_WIDE, row=B.ROW, hang=hang)  # its back: [GUESS]
        if bank and k.kind != "down":
            continue
        l = c - side * (GAP + BLACK_WIDE / 2)
        down = "escalator_down" if bank else "stairs_down"
        rows = ended((Row(BLACK, SOUTH, (down, "train", "2", "plane"), "down"),), arrow_end(l, c, f))
        B.board(st, M, f"trains_{k.name}", {f: rows}, s, l, BOARD_U, wide=BLACK_WIDE, row=B.ROW, hang=hang)


def upper(st, M, L: W.Climbs, key: str, c: float, wall: float, beam_in: float, beam: tuple[float, float], places: list[float]) -> None:
    """Our platform. wall: the track wall's l; beam_in and beam: the edge beam's inner face, its l and its height."""
    hang = lambda s, l: W.CEIL  # noqa: E731
    for tag, l, f in (("near", wall, 1), ("far", 2 * c - wall, -1)):
        plates(st, M, key, f"plate_{tag}", places, l, f)
    old = dark_boards.BOARDS[OLD[key]]
    for i, s in enumerate(lit_places(L)):
        lit(st, M, L, key, f"name_{i}", s, c, BOARD_U, (-1, 1), hang, True)
        for tag, l, f in (("near", beam_in - 0.05, 1), ("far", 2 * c - beam_in + 0.05, -1)):  # 2 cm proud of the beam
            dark_boards.board(st, M, OLD[key], f"old_{tag}_{i}", s + 2.0, l, sum(beam) / 2 + old.high * dark_boards.INCH / 2, (f,))  # how many there are: [GUESS]
    for i, s in enumerate(L.boards):
        for number, words, l, toward in (("1", "Richmond", EDGE_L, -1), ("3", "Antioch", 2 * c - EDGE_L, 1)):  # [PHOTO] 12th 12, 19th 3 and 17
            B.trains(st, M, f"platform_{number}_{i}", number, (words,), s + TRAINS_AFTER, l, BOARD_U, toward=toward, hang=hang, long=PLATFORM_LONG)
    climb_signs(st, M, L, c, hang)


def lower(st, M, L: W.Climbs, key: str, wall: float, brick: float, walls: list[tuple[float, float]], plat: tuple[float, float], places: list[float]) -> None:
    """The lower platform, in its own track's frame. brick: l of its front wall; walls: the s ranges of that wall between two ways up."""
    hang = lambda s, l: W.CEIL  # noqa: E731
    plates(st, M, key, "plate_c2", places, wall, 1)
    for i, (s0, s1) in enumerate(walls):  # [PHOTO] 12th 6 and 7
        lit(st, M, L, key, f"name_c2_{i}", (s0 + s1) / 2, brick - lit_boards.CASE_HALF, LOWER_LIT_U, (-1,), None, False)
    for k, s, d, rows in lower_signs(L):
        wide = PLAZA_WIDE if any("Plaza" in r.then for r in rows) else LOWER_TWO if len(rows) == 2 else LOWER_GREEN if rows[0].ground == GREEN else B.LONG
        l, toward_wall = brick - 0.05 - wide / 2, "right" if d < 0 else "left"  # [PHOTO] 12th 13, 19th 16: the arrow stands beside the wall
        back = "left" if d < 0 else "right"
        B.board(st, M, f"way_c2_{k.name}", {-d: ended(rows, toward_wall), d: ended(rows, back, False)}, s, l, BOARD_U, wide=wide, row=B.ROW, hang=hang)
    for i, s in enumerate(lower_trains(L, plat)):
        B.trains(st, M, f"platform_2_{i}", "2", (SOUTH,), s, EDGE_L + 0.3, BOARD_U, toward=-1, plane=True, hang=hang, long=SOUTH_LONG, beside=True)  # [PHOTO] 12th 7, 19th 20


def elevator(st, M, name: str, s: float, l: float, u: float, way: int) -> None:
    """The board over an elevator's door, on a wall that faces way [GUESS]: the green kind of Civic Center, photo 1."""
    B.board(st, M, name, {way: (Row(GREEN, "Elevator", ("elevator", "wheelchair"), None, "left"),)}, s, l, u, wide=B.SHORT, row=B.ROW)


def self_check() -> None:
    """Boards hang from a ceiling, clear of each other and of the columns; the arrows stand as in the photos."""
    for key, L in W.CLIMBS.items():
        half = 5 * 0.3048 + lit_boards.CASE_RIM
        names = lit_places(L)
        assert len(names) >= 4 and all(b - a > 2 * half for a, b in zip(names, names[1:])), (key, names)
        fronts = [W.at(k, W.SIGN_X) for k in (*L.banks, *L.zigzags)]
        assert all(abs(s - f) > half + B.CASE_HALF for s in names for f in fronts), (key, "a name board touches a climb's sign")
        assert not any(open_above(L, s + TRAINS_AFTER, 0.1) for s in L.boards), key
        assert not any(a - half < s < b + half for s in names for a, b in L.voids), key
    assert arrow_end(5.0, 6.0, -1) == "left" and arrow_end(7.0, 6.0, -1) == "right"  # [PHOTO] 12th 10; [CABCAM] n 296.3
    assert arrow_end(5.0, 6.0, 1) == "right"  # [PHOTO] 19th 14
    assert plate_places("12th", 100.0, (80.0, 160.0), [127.0]) == [84.6, 104.6, 144.6]
    print("oakland_signs: self-check passed")


if __name__ == "__main__":
    self_check()
