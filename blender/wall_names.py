"""The station names on the walls across the tracks.

Today's plates are one family: a thin white board, dark Frutiger letters with capitals 8 inches high, small dark screws.
The stations differ in the plate's size, in the number of lines and in how dark the letters are: those of Market Street
and 12th St are a mid grey. Every row below is measured on a photo of that station or on a frame of BART's Cab Cam films
where the train stands still, flattened by the plate's four corners (data/stations/signs_1215/: flat_plates.py,
mission_flat.py, market_flat.py, film_flat.py); the sizes are the whole inches that fit. The photo numbers are those of
data/stations/signs_1215/wall_names.md.

plate(st, station, name, s, l, top, facing, M) puts one on a wall; M needs plate, plate_ink and trim, and the station
paints plate_ink with ink(station). on_posts(...) is the same plate in a steel frame on two posts, beside the open tracks.
Its check runs without Blender: python3 blender/wall_names.py
"""
from __future__ import annotations

from typing import NamedTuple

INCH = 0.0254
CAPITAL = 8 * INCH
THICK = 0.012
DARK = 0.054  # how much light the letters throw back, where the plate throws back 0.8 [VISIT]
POST, RAIL = 4 * INCH, 3 * INCH  # [FILM] the frame on two posts at Richmond and MacArthur
EDGE = 0.027  # from a screw to the plate's edge: 27 mm at Downtown Berkeley, 30 at 19th St, 26 at Civic Center
SCREW = 0.0045  # half of a head 9 mm across: Commons, San Francisco Civic Center BART with new electrical insulators, at full size
INNER = 0.1545  # of four screws, the middle two stand this part of the width off the middle
WORD_GAP = 1.3  # wider between words than the font's own space, as at San Bruno, Balboa Park and 19th St


class Line(NamedTuple):
    words: str
    down: float  # where the baseline is, from the plate's top, as a part of its height
    long: float  # the length of the line, as a part of the plate's width
    mid: float = 0.5  # where its middle is, from the plate's left, as a part of the width


class Plate(NamedTuple):
    wide: float  # inches
    high: float
    lines: tuple[Line, ...]
    screws: int  # along the top edge, and again along the bottom: 3 or 4
    side_screws: bool  # one more halfway up each side
    ink: float = DARK  # [PHOTO] the letters against their plate, in linear light. On Market Street a little lighter than DARK,
    # read in sharp close frames: Montgomery CjfJ58YJx1M 326.5 s 0.089, Powell
    # 2RMPH4v-b78 521.5 s 0.112, Civic Center "BART Yellow Line train approaching, January 2026" 0.123. The far cab-film
    # frames read 0.30 to 0.33 because their haze lifts the letters. On Market Street the letters are baked while the
    # plate is lit live, and the bake gives them 2 to 4.5 times the plate's light, so their values there are those readings
    # scaled until the game's screen shows them. Unbake the letters and the
    # readings themselves apply
    slim: bool = False  # letters a little narrower, with the photo's air between them
    words: float = 1.0  # how large the words are about the plate's middle, against the 8 inches and the lines above


PLATES = {
    "downtown_berkeley": Plate(72, 30, (Line("Downtown", 0.431, 0.815), Line("Berkeley", 0.817, 0.618)), 4, True),  # IMG_4250
    "19th_st": Plate(60, 30, (Line("19th St/", 0.427, 0.682), Line("Oakland", 0.820, 0.718)), 3, True),  # 3, 10, 12
    "12th_st": Plate(72, 36, (Line("12th Street /", 0.285, 0.896), Line("Oakland", 0.600, 0.609), Line("City Center", 0.915, 0.817)), 4, True, 0.13, words=0.96),  # film n 296.3 s; words: the free 3.3 percent under the y there
    "16th_mission": Plate(60, 30, (Line("16th St", 0.430, 0.603, 0.478), Line("Mission", 0.820, 0.658)), 3, True),  # film A0pz 466.6 s
    "24th_mission": Plate(60, 30, (Line("24th St", 0.435, 0.622), Line("Mission", 0.825, 0.660)), 3, True),  # film A0pz 478.5 s
    "embarcadero": Plate(72, 18, (Line("Embarcadero", 0.695, 0.947),), 4, False),  # 7
    "balboa_park": Plate(72, 18, (Line("Balboa Park", 0.700, 0.850),), 4, False),  # 15, 17
    "san_bruno": Plate(60, 18, (Line("San Bruno", 0.710, 0.891),), 3, False),  # 4, 11, 13
    "civic_center": Plate(48, 36, (Line("Civic", 0.281, 0.499), Line("Center", 0.605, 0.727), Line("Station", 0.936, 0.777)), 3, True, 0.022),  # film A0pz 452.5 s
    "powell": Plate(48, 36, (Line("Powell", 0.275, 0.722), Line("Street", 0.611, 0.661), Line("Station", 0.941, 0.786)), 3, True, 0.048),  # film A0pz 442 s
    "montgomery": Plate(72, 36, (Line("Montgomery", 0.258, 0.955), Line("Street", 0.609, 0.445), Line("Station", 0.938, 0.522)), 4, True, 0.035),  # film 2Kqd 186 s, A0pz 432 s
    "ashby": Plate(54, 18, (Line("Ashby", 0.685, 0.595),), 3, False),  # film n 363 s; no screws to be seen, so [GUESS]
    "macarthur": Plate(60, 18, (Line("MacArthur", 0.685, 0.891),), 3, False, slim=True),  # film s 111 s, in a frame
    "richmond": Plate(72, 30, (Line("Richmond", 0.624, 0.710),), 4, True, slim=True),  # film s 2.2 s, in a frame
}


def size(station: str) -> tuple[float, float]:
    """Width and height in metres."""
    return PLATES[station].wide * INCH, PLATES[station].high * INCH


def ink(station: str) -> tuple[float, float, float]:
    return (PLATES[station].ink,) * 3


def holes(station: str) -> list[tuple[float, float]]:
    """The screws: along the plate from its middle, and down from its top, in metres."""
    p, (wide, high) = PLATES[station], size(station)
    end = wide / 2 - EDGE
    along = (-end, 0.0, end) if p.screws == 3 else (-end, -INNER * wide, INNER * wide, end)
    rows = [(x, u) for u in (EDGE, high - EDGE) for x in along]
    return rows + [(x, high / 2) for x in (-end, end) if p.side_screws]


def plate(st, station: str, name: str, s: float, l: float, top: float, facing: int, M, scale: float = 1.0) -> None:
    """One name plate: s its middle along the track, l the wall's face, top its upper edge over the rail, facing the l
    direction it looks. scale: larger than the real one, where the wall stands farther away than the real one."""
    import sign_lettering as T
    import station_kit as K
    (wide, high), front = (v * scale for v in size(station)), l + facing * THICK
    K.box(st, f"{name}_board", (s - wide / 2, s + wide / 2), tuple(sorted((l, front))), (top - high, top), M.plate, crisp=True)
    w = PLATES[station].words
    for k, line in enumerate(PLATES[station].lines):
        T.line(st, f"{name}_line_{k}", line.words, CAPITAL * scale * w, (s - facing * (line.mid - 0.5) * wide * w, front + facing * 0.003, top - (0.5 + (line.down - 0.5) * w) * high), facing, M.plate_ink, long=line.long * wide * w, word_gap=WORD_GAP,
               font=T.SLIM_FONT if PLATES[station].slim else T.PLATE_FONT)
    T.screws(st, f"{name}_screws", [(s + x * scale, top - u * scale) for x, u in holes(station)], front + facing * 0.004, facing, SCREW * scale, M.trim)


def on_posts(st, station: str, name: str, s: float, l: float, foot: float, top: float, facing: int, M) -> None:
    """The plate in a frame of square steel tube on two posts: l the frame's middle, foot the ground, top the plate's upper
    edge. Needs M.steel too."""
    import station_kit as K
    wide, high = size(station)
    plate(st, station, name, s, l + facing * (POST / 2 - 0.03), top, facing, M)
    deep = (l - POST / 2, l + POST / 2)
    for k, w in enumerate((-wide / 2 - POST / 2, wide / 2 + POST / 2)):
        K.box(st, f"{name}_post_{k}", (s + w - POST / 2, s + w + POST / 2), deep, (foot, top + RAIL), M.steel)
    for part, u in (("head", top), ("sill", top - high - RAIL)):
        K.box(st, f"{name}_{part}", (s - wide / 2, s + wide / 2), deep, (u, u + RAIL), M.steel)
    K.box(st, f"{name}_back", (s - wide / 2, s + wide / 2), tuple(sorted((l - facing * 0.02, l + facing * 0.01))), (top - high, top), M.steel)


def check() -> None:
    """Every line fits inside its plate, and no two lines overlap."""
    for station, p in PLATES.items():
        downs = [line.down for line in p.lines]
        assert downs == sorted(downs) and downs[-1] < 0.97, station
        assert all(abs(line.mid - 0.5) + line.long / 2 < 0.485 for line in p.lines), station
        for over, under in zip([0.0, *downs], downs):
            assert (under - over) * p.high > 8.0, (station, "the capitals reach into the line above")


if __name__ == "__main__":
    check()
    print(len(PLATES), "plates fit")
