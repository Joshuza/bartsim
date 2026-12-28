# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""The map on the Play screen: BART's own system map, redrawn in the game's style, for sim/src/ui/playMap.js.

Run:  python3 pipeline/build_play_map.py
Reads assets/map/bart_shape.json (BART's system map traced: each line's middle, each station's marks and the water, in
that map's pixels; the source and the date it was traced are in the file) and assets/map/bart_map.json (the names).
Writes assets/map/play_schematic.json:
  unit        one unit is the least distance between two stations on BART's map; the screen draws the whole map at one
              scale, so a unit is how far apart the closest two stations are, in px
  stations    code -> {x, y, name, side}: a place in units (x right, y down); the name the map writes; and the side of
              its mark the name stands on (left, right, above-left, below-right, or above or below it, level)
  corridors   [{codes, lines, path, at}]: track that lines share, its stations in order, the lines on it from left to
              right looking along the run (in BART's order), the middle of their bands ([x, y] in units) and where on it
              each station is (an index into path)
  ends        code -> {lines, along}: the letter badges at the end of each line, beside the name, or along the line
              past its end where `along` is given
  water       the bay and the ocean as BART's map draws them, simplified
  credit, sources

How:
  - The shape is BART's everyday system map, https://www.bart.gov/system-map
    (https://www.bart.gov/sites/default/files/2026-10/BART-system-map-everyday-until-9pm.png), traced for positions and
    outlines only. None of its drawing is used: the game draws the
    lines, marks, names and water in its own colours, font and style.
  - A corridor's middle is the middle of BART's own lines on it: one of them moved sideways by the mean of the others'
    distances from it, so the bands and the round corners fall where BART puts them.
  - A station is where its marks cross the lines that stop there, the mean of those points. At a junction a corridor
    with fewer lines runs to one side of that middle, where BART draws its lines.
  - One scale for everything, no bending: the screen fits the whole map into its room (ui/playSchematic.js fitView).
  - Spread where it is crowded so the map is easy to read:
    where two stations next to each other would be closer than LEAST_PX at 1440 x 900, the straight run
    between them grows to that, and everything past it moves out along that run, away from the Oakland core. No line
    bends and no corner is added; the water nearby moves with the stations near it.
  - The lines on each run are BART's service until 9 pm in the timetables in effect from 2026-08-10
    (https://www.bart.gov/schedules/pdf): Red Richmond to SFO and Millbrae, Orange Richmond to Berryessa by 12th St,
    Yellow Antioch to SFO, Green Berryessa to Daly City and Blue Dublin/Pleasanton to Daly City by West Oakland.
Ends with an assert-based check.
"""
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SHAPE = ROOT / "assets" / "map" / "bart_shape.json"
NAMES = ROOT / "assets" / "map" / "bart_map.json"
OUT = ROOT / "assets" / "map" / "play_schematic.json"

RED = ["R60", "R50", "R40", "R30", "R20", "R10", "K30", "K20", "K10", "M10", "M16", "M20", "M30", "M40", "M50",
       "M60", "M70", "M80", "M90", "W10", "W20", "W30", "Y10", "W40"]
CORRIDORS = [  # the lines on each are put in BART's order by corridors()
    (["R60", "R50", "R40", "R30", "R20", "R10", "K30"], ["orange", "red"]),
    (["E30", "E20", "C80", "C70", "C60", "C50", "C40", "C30", "C20", "C10", "K30"], ["yellow"]),
    (["K30", "K20", "K10"], ["orange", "yellow", "red"]),
    (["K10", "M10"], ["yellow", "red"]),
    (["K10", "A10"], ["orange"]),
    (["A10", "M10"], ["blue", "green"]),
    (["M10", "M16", "M20", "M30", "M40", "M50", "M60", "M70", "M80", "M90"], ["blue", "green", "yellow", "red"]),
    (["M90", "W10", "W20", "W30", "Y10"], ["yellow", "red"]),
    (["Y10", "W40"], ["red"]),
    (["A10", "A20", "H10", "A40", "A50"], ["orange", "green", "blue"]),
    (["A50", "A60", "A70", "A80", "A90", "S20", "S40", "S50"], ["orange", "green"]),
    (["A50", "L10", "L20", "L30"], ["blue"]),
    (["H10", "H40"], ["grey"]),  # the Oakland Airport connector
]
ENDS = {"R60": ["red", "orange"], "Y10": ["yellow"], "W40": ["red"], "E30": ["yellow"], "S50": ["orange", "green"],
        "M90": ["green", "blue"], "L30": ["blue"]}
DRAWN = ["grey", "green", "blue", "yellow", "red", "orange"]  # drawn in this order: Orange over Yellow and Blue at Oakland, as on BART's map
ALONG = {"L30"}  # its letters go along the line past the end, so the name does not grow wider. Berryessa's did too,
# down into the key of the lines along the foot of the map: there is room beside its name.
# The names as BART's own map writes them (the everyday map, bart.gov/system-map, read 2026-12-17). SFO and the
# stations off the Red Line keep the first part of a long name, so they leave the room to the line that runs.
SHORT = {"M40": "Civic Center/UN Plaza", "K10": "12th St/Oakland City Center", "K20": "19th St/Oakland", "Y10": "SFO Airport",
         "M50": "16th St Mission", "M60": "24th St Mission", "M20": "Montgomery St", "M30": "Powell St",
         "R50": "El Cerrito del Norte", "H40": "Oakland Airport", "C80": "Pittsburg/Bay Point", "C50": "Pleasant Hill",
         "C70": "North Concord", "L20": "West Dublin", "L30": "Dublin/Pleasanton", "S20": "Warm Springs",
         "S50": "Berryessa"}
# The side of the line each name stands on first, as BART's everyday map sets them: west of the line north of Oakland
# and in San Francisco and down the Peninsula, east of it through Oakland and the East Bay, and up from the level runs
# to Dublin and Antioch. pick_sides() moves a name only where it would cover another name, a station, a line or the
# letters set along a line past its end.
LEFT = {"R60", "R50", "R40", "R30", "R20", "R10", "M10", "M16", "M20", "M30", "M40", "M50", "M60", "M70", "M80", "M90",
        "W10", "W20", "W30", "Y10", "W40", "H40"}
ABOVE = {"L10", "L20", "C70", "E20"}  # level runs: the names stand over or under them, by turns, as BART's map sets them
BELOW = {"C80"}
# The names' sizes on the screen, to keep them apart here, as sim/src/ui/play.css and playMap.js set them: Open Sans at
# 16 px (the Red Line's) or 12.5 px (the others'), 1.2 lines high, set this far from the bands. A letter of Open Sans
# is about 0.57 of its size wide on average (measured on these names in the game).
UNITS_PX = (22.0, 46.0)  # the sizes a unit is drawn at: set by layout() to the fits at 1440 x 900 and 1920 x 1080
NAME_PX = {"pick": 16.0, "other": 12.5}
LETTER_EM = 0.57
CLEAR_PX = {"pick": 10, "other": 7}
BADGE_PX, BADGE_STEP_PX, BADGE_GAP_PX = 16, 19, 10  # a line's letter at its end, as ui/playMap.js draws it
SIMPLIFY = 0.6  # px of BART's map: the tracing's wobble left out of a line
MARK_PX = 6  # px from a station's outer mark to the edge of its circle or tick (ui/playMap.js)
MARK_REACH = 34  # px of BART's map: a line further than this from a station's marks does not reach it there
ROOM_PX = (1440 - 400 - 36, 900 - 36)  # the map's room in a 1440 x 900 window: the panel takes 400 px, 18 px margins
WIDE_ROOM_PX = (1920 - 400 - 36, 1080 - 36)  # and in 1920 x 1080
MOST_UNIT_PX = 60  # ui/playMap.js: the map no larger than this in a large window
LEAST_PX = 32  # the closest two stations at 1440 x 900: easy to click with a mouse
CORE = {"K10", "M10", "A10"}  # 12th St, West Oakland and Lake Merritt hold still; the map grows out from them


def nearest(line: np.ndarray, point: np.ndarray) -> tuple[float, np.ndarray]:
    """How far along a polyline (in its own length) its point nearest the given one is, and that point."""
    best, total = (math.inf, 0.0, line[0]), 0.0
    for a, b in zip(line, line[1:]):
        d = b - a
        length = float(np.linalg.norm(d)) or 1e-9
        f = float(np.clip((point - a) @ d / length ** 2, 0, 1))
        q = a + d * f
        gap = float(np.linalg.norm(q - point))
        if gap < best[0]:
            best = (gap, total + f * length, q)
        total += length
    return best[1], best[2]


def arcs(line: np.ndarray) -> np.ndarray:
    return np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])


def serving() -> dict[str, list[str]]:
    """The stations each line stops at, from CORRIDORS (the airport's connector: Coliseum and the airport)."""
    out: dict[str, list[str]] = {}
    for codes, on in CORRIDORS:
        for l in on:
            out.setdefault(l, [])
            out[l] += [c for c in codes if c not in out[l]]
    return out


def places_of(shape: dict) -> dict[str, np.ndarray]:
    """Each station where its marks cross the lines that stop there: the mean of the nearest points on those lines."""
    lines = {k: np.array(v) for k, v in shape["lines"].items()}
    out = {}
    for code, st in shape["stations"].items():
        mark = np.array(st["mark"])
        points = [nearest(lines[l], mark)[1] for l, codes in serving().items() if code in codes]
        near = [q for q in points if np.linalg.norm(q - mark) < MARK_REACH]  # Blue and Green end short of Daly City
        out[code] = np.mean(near or points, axis=0)
    return out


def simplified(points: np.ndarray, tolerance: float) -> np.ndarray:
    """The polyline with the points that bend it less than tolerance left out (Ramer-Douglas-Peucker)."""
    if len(points) < 3:
        return points
    a, b = points[0], points[-1]
    d = b - a
    length = float(np.linalg.norm(d)) or 1e-9
    off = np.abs(d[0] * (points[:, 1] - a[1]) - d[1] * (points[:, 0] - a[0])) / length
    k = int(np.argmax(off))
    if off[k] <= tolerance:
        return np.array([a, b])
    return np.vstack([simplified(points[:k + 1], tolerance)[:-1], simplified(points[k:], tolerance)])


def tidied(shape: dict) -> dict:
    """BART's lines as traced, with the tracing's wobble taken out, a line that BART ends a little short of its last
    station (Blue and Green at Daly City) run on straight to beside it, and the airport's connector run on to the line
    at Coliseum."""
    lines = {}
    for l, raw in shape["lines"].items():
        line = simplified(np.array(raw, float), SIMPLIFY)
        for code in ENDS:
            if l not in ENDS[code]:
                continue
            mark = np.array(shape["stations"][code]["mark"])
            for end, inner in ((0, 1), (-1, -2)):
                if np.linalg.norm(line[end] - mark) > 3 * MARK_REACH or nearest(line, mark)[0] not in (0.0, arcs(line)[-1]):
                    continue
                own = line[end] - line[inner]
                d = course_by(shape, l, mark)  # the way the other lines run past the station, BART's 45 degrees
                d = d if d @ own > 0 else -d
                t = float((mark - line[end]) @ d)
                if t > 0.5:  # beside the station, on the line's own course
                    line = np.vstack([line, line[end] + d * t]) if end == -1 else np.vstack([line[end] + d * t, line])
        lines[l] = line.round(2).tolist()
    green, grey = np.array(lines["green"]), np.array(lines["grey"])  # the airport's connector leaves Coliseum's mark
    lines["grey"] = np.vstack([nearest(green, grey[0])[1], grey]).round(2).tolist()
    return {**shape, "lines": lines}


def course_by(shape: dict, own: str, point: np.ndarray) -> np.ndarray:
    """The way the nearest piece of another line runs past a point (a unit vector)."""
    best = (math.inf, None)
    for l, raw in shape["lines"].items():
        line = np.array(raw, float)
        for a, b in zip(line, line[1:]):
            if l == own or np.linalg.norm(b - a) < 1:
                continue
            gap = nearest(np.array([a, b]), point)[1]
            if np.linalg.norm(gap - point) < best[0]:
                best = (float(np.linalg.norm(gap - point)), (b - a) / np.linalg.norm(b - a))
    return best[1]


def with_stops(line: np.ndarray, codes: list[str], places: dict) -> tuple[np.ndarray, dict[str, int]]:
    """The line cut to its first and last stations, with a point at each of its stations (the nearest on it), and where
    each is."""
    ds = {c: nearest(line, places[c])[0] for c in codes}
    cum = arcs(line)
    lo, hi = min(ds.values()), max(ds.values())
    at_d = lambda d: np.array([np.interp(d, cum, line[:, 0]), np.interp(d, cum, line[:, 1])])
    marks = sorted([(d, 0, c) for c, d in ds.items()] + [(float(d), 1, k) for k, d in enumerate(cum) if lo < d < hi])
    points, at = [], {}
    for d, kind, key in marks:
        if kind == 0:
            at[key] = len(points)
            points.append(at_d(d))
        elif all(abs(d - ds[c]) > 0.3 for c in codes):
            points.append(line[key])
    return np.array(points), at


def stops_of(shape: dict, places: dict) -> dict[str, dict]:
    """Each line as one path through its stations: {path, at}. One path a line, so it never breaks where it leaves one
    stretch of shared track for another; beside each other the lines keep the spacing BART's map gives them."""
    out = {}
    for l in DRAWN:
        path, at = with_stops(np.array(shape["lines"][l]), serving()[l], places)
        out[l] = {"path": path, "at": at}
    return out


def marks_of(lines: dict, places: dict, reach: float) -> dict[str, list]:
    """Where each station's mark crosses each line that stops there, in order across the lines: the transfer marks."""
    out = {}
    for code, place in places.items():
        points = [line["path"][line["at"][code]] for l, line in lines.items() if code in line["at"] and l != "grey"]
        points = [p for p in points if np.linalg.norm(p - place) < reach] or [place]
        if len(points) > 1:
            u = max(((b - a) for a in points for b in points), key=np.linalg.norm)
            u = u / (np.linalg.norm(u) or 1)
            points = sorted(points, key=lambda p: float(p @ u))
        out[code] = points
    return out


def in_ring(point: np.ndarray, ring: np.ndarray) -> bool:
    x, y = point
    xs, ys = ring[:, 0], ring[:, 1]
    xs2, ys2 = np.roll(xs, -1), np.roll(ys, -1)
    crosses = ((ys > y) != (ys2 > y)) & (x < (xs2 - xs) * (y - ys) / np.where(ys2 == ys, 1e-12, ys2 - ys) + xs)
    return bool(crosses.sum() % 2)


def outline(side: str, at: np.ndarray, size: tuple[float, float], clear: float) -> np.ndarray:
    """A name's four corners in pixels, as ui/playSchematic.js nameBox and nameCorners place it."""
    (x, y), (w, h) = at, size
    if side == "right":
        return np.array([[x + clear, y - h / 2], [x + clear + w, y - h / 2], [x + clear + w, y + h / 2], [x + clear, y + h / 2]])
    if side == "left":
        return np.array([[x - clear - w, y - h / 2], [x - clear, y - h / 2], [x - clear, y + h / 2], [x - clear - w, y + h / 2]])
    if side == "above-left":
        return np.array([[x - clear - w, y - clear - h], [x - clear, y - clear - h], [x - clear, y - clear], [x - clear - w, y - clear]])
    if side == "below-right":
        return np.array([[x + clear, y + clear], [x + clear + w, y + clear], [x + clear + w, y + clear + h], [x + clear, y + clear + h]])
    top = y - clear - h if side == "above" else y + clear  # above or below, level and centred on the station
    return np.array([[x - w / 2, top], [x + w / 2, top], [x + w / 2, top + h], [x - w / 2, top + h]])


def meet(a: np.ndarray, b: np.ndarray, slack: float = 2) -> bool:
    """Two outlines cover each other (the separating axis test for rectangles)."""
    for corners in (a, b):
        for k in range(2):
            edge = corners[k + 1] - corners[k]
            normal = np.array([edge[1], -edge[0]]) / np.linalg.norm(edge)
            pa, pb = a @ normal, b @ normal
            if pa.max() - slack <= pb.min() or pb.max() - slack <= pa.min():
                return False
    return True


def corners_of(box: np.ndarray) -> np.ndarray:
    """A box given by its two opposite corners, as the four corners meet() takes."""
    (x0, y0), (x1, y1) = box
    return np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]])


def covers(corners: np.ndarray, points: np.ndarray, reach: float) -> int:
    """How many of the points lie within reach of the outline's inside."""
    centre = corners.mean(0)
    u, v = corners[1] - corners[0], corners[3] - corners[0]
    lu, lv = np.linalg.norm(u), np.linalg.norm(v)
    rel = points - centre
    with np.errstate(all="ignore"):  # Accelerate's matmul warns on these sizes without cause
        return int(((np.abs(rel @ (u / lu)) < lu / 2 + reach) & (np.abs(rel @ (v / lv)) < lv / 2 + reach)).sum())


def halves(stations: dict) -> dict[str, float]:
    """How far each station's marks reach from its middle, in units: half the width of the lines through it."""
    return {code: max(math.dist((st["x"], st["y"]), m) for m in st["marks"]) for code, st in stations.items()}


def anchor(side: str, marks: list) -> np.ndarray:
    """The end of a station's marks its name stands by: the outermost mark on that side, so on a slanted run the name
    lines up with the end of the marks, as on BART's map, and clears the lines running on below it."""
    m = np.array(marks)
    key = {"left": -m[:, 0], "right": m[:, 0], "above": -m[:, 1], "below": m[:, 1],
           "above-left": -m[:, 0] - m[:, 1], "below-right": m[:, 0] + m[:, 1]}[side]
    return m[int(np.argmax(key))]


def name_outline(code: str, side: str, station: dict, unit: float) -> np.ndarray:
    kind = "pick" if code in RED else "other"
    size = (len(station["name"]) * NAME_PX[kind] * LETTER_EM, NAME_PX[kind] * 1.2)
    return outline(side, anchor(side, station["marks"]) * unit, size, MARK_PX + CLEAR_PX[kind])


def densified(path: np.ndarray, gap: float) -> np.ndarray:
    """The path with points no more than gap apart, so a name laid across a long straight run is seen to cover it."""
    out = [path[0]]
    for a, b in zip(path, path[1:]):
        n = max(1, math.ceil(float(np.linalg.norm(b - a)) / gap))
        out += [a + (b - a) * (k / n) for k in range(1, n + 1)]
    return np.array(out)


def pick_sides(stations: dict, lines: dict) -> dict[str, str]:
    """The side of each name: its first choice, unless another side covers fewer names, stations and lines at the sizes
    the map is drawn. The Red Line's names are placed first, as they are the ones picked."""
    path = np.array([p for line in lines.values() for p in densified(np.array(line["path"]), 0.1)])  # long runs too
    places = {code: (st["x"], st["y"]) for code, st in stations.items()}
    marks = np.array(list(places.values()))
    order = RED + [c for c in places if c not in RED]
    sides: dict[str, str] = {}
    shapes: dict[str, list[np.ndarray]] = {}
    half = halves(stations)
    # The letters set along the line past its end stand where they are whatever side the name takes: a name there
    # would lie under them (Dublin/Pleasanton).
    letters = {code: [corners_of(badge_outline(code, stations[code], None, half, lines, unit)) for unit in UNITS_PX]
               for code in ALONG}
    for _ in range(3):  # then again with every other name in place, so an early name can make room for a later one
        for code in order:
            first = "above" if code in ABOVE else "below" if code in BELOW else "left" if code in LEFT else "right"
            others = [shape for other, shape in shapes.items() if other != code]
            best = None
            for rank, side in enumerate(dict.fromkeys([first, "left", "right", "above-left", "below-right", "above", "below"])):
                outlines = [name_outline(code, side, stations[code], unit) for unit in UNITS_PX]
                cost = 4 * rank
                for k, (unit, shape) in enumerate(zip(UNITS_PX, outlines)):
                    cost += (1000 * sum(meet(shape, other[k]) for other in others) + 300 * covers(shape, marks * unit, 6)
                             + 20 * covers(shape, path * unit, 3) + 1000 * (code in letters and meet(shape, letters[code][k])))
                if best is None or cost < best[0]:
                    best = (cost, side, outlines)
            sides[code], shapes[code] = best[1], best[2]
    return sides


def names_meeting(stations: dict, unit: float) -> list[tuple[str, str]]:
    """The pairs of names that would cover each other at this unit."""
    shapes = {code: name_outline(code, st["side"], st, unit) for code, st in stations.items()}
    codes = list(shapes)
    return [(a, b) for i, a in enumerate(codes) for b in codes[i + 1:] if meet(shapes[a], shapes[b])]


def along(code: str, lines: dict) -> list[float]:
    """The way a line runs out past its end, for the letters set along it past the end."""
    line = lines[ENDS[code][0]]
    path, k = np.array(line["path"]), line["at"][code]
    d = path[k] - path[k - 1] if k == len(path) - 1 else path[k] - path[k + 1]
    d = d / np.linalg.norm(d)
    return [round(float(d[0]), 4), round(float(d[1]), 4)]


def badge_outline(code: str, station: dict, name_box: np.ndarray, half: dict, lines: dict, unit: float) -> np.ndarray:
    """The letters at the end of a line, as ui/playMap.js badgeBoxes sets them: beside the name, or along the line."""
    count = len(ENDS[code])
    width = count * BADGE_STEP_PX - (BADGE_STEP_PX - BADGE_PX)
    if code in ALONG:
        reach = half.get(code, 0) * unit + MARK_PX + BADGE_GAP_PX + BADGE_PX / 2
        centre = np.array([station["x"], station["y"]]) * unit + np.array(along(code, lines)) * reach
    else:
        left = station["side"] in ("left", "above-left")
        x0 = name_box[:, 0].min() - BADGE_GAP_PX - width if left else name_box[:, 0].max() + BADGE_GAP_PX
        centre = np.array([x0 + width / 2, name_box[:, 1].mean()])
    return np.array([centre - [width / 2, BADGE_PX / 2], centre + [width / 2, BADGE_PX / 2]])


def fitted_unit(stations: dict, lines: dict, room: tuple[float, float]) -> float:
    """The px a unit takes when the whole map with its names and end letters fits the room, as ui/playSchematic.js
    fitView finds it."""
    half = halves(stations)
    low, high = 1.0, 200.0
    for _ in range(40):
        unit = (low + high) / 2
        boxes = [name_outline(c, s["side"], s, unit) for c, s in stations.items()]
        boxes += [badge_outline(c, stations[c], boxes[list(stations).index(c)], half, lines, unit) for c in ENDS]
        marks = np.array([[s["x"], s["y"]] for s in stations.values()]) * unit
        every = np.vstack(boxes + [marks - 8, marks + 8])
        size = every.max(0) - every.min(0)
        low, high = (unit, high) if size[0] <= room[0] and size[1] <= room[1] else (low, unit)
    return low


def links() -> dict[str, set]:
    """The stations next to each station along the track."""
    out: dict[str, set] = {}
    for codes, _ in CORRIDORS:
        for a, b in zip(codes, codes[1:]):
            out.setdefault(a, set()).add(b)
            out.setdefault(b, set()).add(a)
    return out


def spread(shape: dict, gap: float) -> tuple[dict, dict[str, np.ndarray]]:
    """BART's map with every run between two stations next to each other at least gap long (in BART's pixels), and how
    far each station moved from BART's place. A station only slides along its own lines, so every line, bend and coast stays exactly where BART
    draws it. Both stations of a short run slide apart (only the far one where the other is 12th St, West Oakland or
    Lake Merritt), again and again until every run is long enough; a run with room to spare is left alone, so the rest
    of the map stays where BART puts it."""
    lines = {l: np.array(v, float) for l, v in shape["lines"].items()}
    start = places_of(shape)
    serves = serving()
    ref = {c: next(l for l in ("red", "orange", "yellow", "green", "blue") if c in serves.get(l, [])) for c in start if c != "H40"}
    cums = {l: arcs(line) for l, line in lines.items()}
    point = lambda l, d: np.array([np.interp(d, cums[l], lines[l][:, 0]), np.interp(d, cums[l], lines[l][:, 1])])
    arc = {c: nearest(lines[ref[c]], start[c])[0] for c in ref}
    offset = {c: start[c] - point(ref[c], arc[c]) for c in ref}  # from its line to the middle of its lines

    def settled(c: str) -> np.ndarray:
        q = point(ref[c], arc[c]) + offset[c]
        found = [nearest(lines[l], q)[1] for l, codes in serves.items() if c in codes and l != "grey"]
        return np.mean([f for f in found if np.linalg.norm(f - q) < MARK_REACH] or found, axis=0)

    places = {c: p.copy() for c, p in start.items()}
    runs = [(a, b) for codes, on in CORRIDORS if "grey" not in on for a, b in zip(codes, codes[1:])]
    for _ in range(3000):
        worst = 0.0
        for a, b in runs:
            d = places[b] - places[a]
            length = float(np.linalg.norm(d))
            if length >= gap - 1e-6:
                continue
            assert not {a, b} <= CORE, f"{a} to {b} would have to grow inside the core"
            worst = max(worst, gap - length)
            share = 1.0 if {a, b} & CORE else 0.5
            for c, away in ((a, -d / length), (b, d / length)):
                if c in CORE:
                    continue
                tangent = point(ref[c], arc[c] + 0.5) - point(ref[c], arc[c] - 0.5)
                way = 1.0 if tangent @ away > 0 else -1.0
                arc[c] = float(np.clip(arc[c] + way * share * (gap - length) * 0.6, 0, cums[ref[c]][-1]))
                places[c] = settled(c)
        if worst < 1e-3:
            break
    else:
        raise AssertionError(f"the runs do not reach {gap:.2f} px")
    moves = {c: places[c] - start[c] for c in places}
    stations = {c: {**st, "mark": places[c].round(3).tolist()} for c, st in shape["stations"].items()}
    return {**shape, "stations": stations}, moves


def crossings(ring: np.ndarray) -> int:
    """How many pairs of the outline's sides cross: none, or the water has folded."""
    a, b = ring, np.roll(ring, -1, axis=0)
    turn = lambda p, q, r: np.sign((q[..., 0] - p[..., 0]) * (r[..., 1] - p[..., 1]) - (q[..., 1] - p[..., 1]) * (r[..., 0] - p[..., 0]))
    n, count = len(ring), 0
    for k in range(n):
        others = np.arange(k + 2, n if k else n - 1)  # not itself, nor the sides that share its ends
        p, q = a[k], b[k]
        r, s = a[others], b[others]
        count += int(((turn(p, q, r) * turn(p, q, s) < 0) & (turn(r, s, p) * turn(r, s, q) < 0)).sum())
    return count


def check(stations: dict, lines: dict, rings: list) -> None:
    places = {code: np.array([st["x"], st["y"]]) for code, st in stations.items()}
    codes = list(places)
    closest = min(math.dist(places[a], places[b]) for i, a in enumerate(codes) for b in codes[i + 1:])
    assert abs(closest - 1) < 1e-3, closest  # a unit is the closest two stations
    assert list(lines["red"]["at"]) == RED or list(lines["red"]["at"]) == RED[::-1], "the Red Line, station by station"
    for l, line in lines.items():  # each line one path through its stations, in their order along the track
        order = sorted(line["at"], key=line["at"].get)
        assert all(b in links()[a] for a, b in zip(order, order[1:])), f"{l}: {order}"
    for code, st in stations.items():
        assert all(math.dist(m, places[code]) < 1 for m in st["marks"]), code
    sea = [np.array(r) for r in rings]
    for code, place in places.items():  # every station on land, as on BART's map
        assert sum(in_ring(place, r) for r in sea) % 2 == 0, f"{code} is in the water"
    middle = (places["M16"] + places["M10"]) / 2
    assert sum(in_ring(middle, r) for r in sea) % 2 == 1, "between Embarcadero and West Oakland is the bay"
    assert not any(crossings(r) for r in sea), "the water has folded"


def layout(shape: dict, bart: dict) -> dict:
    """The map from a shape: stations and lines in units, the water, and the sizes a unit is drawn at."""
    global UNITS_PX
    px = places_of(shape)  # in BART's pixels
    codes = list(px)
    step = min(float(np.linalg.norm(px[a] - px[b])) for i, a in enumerate(codes) for b in codes[i + 1:])
    origin = np.min(list(px.values()), axis=0)
    to_units = lambda p: ((np.asarray(p, float) - origin) / step).round(4)
    raw = stops_of(shape, px)
    lines = {l: {"path": to_units(v["path"]).tolist(), "at": v["at"]} for l, v in raw.items()}
    marks = marks_of({l: {"path": np.array(v["path"]), "at": v["at"]} for l, v in lines.items()},
                     {c: to_units(p) for c, p in px.items()}, MARK_REACH / step)
    names = {code: SHORT.get(code, bart["stations"][code]["name"].split(" / ")[0]) for code in px}
    stations = {code: {"x": float(to_units(p)[0]), "y": float(to_units(p)[1]), "name": names[code], "side": "left",
                       "marks": [[round(float(v), 4) for v in m] for m in marks[code]]} for code, p in px.items()}
    rings = [to_units(r).tolist() for r in shape["water"]]
    check(stations, lines, rings)
    fits = lambda: (fitted_unit(stations, lines, ROOM_PX), min(MOST_UNIT_PX, fitted_unit(stations, lines, WIDE_ROOM_PX)))
    UNITS_PX = fits()
    for _ in range(2):  # the sides at the sizes the first sides give, then again at the sizes those give
        sides = pick_sides(stations, lines)
        stations = {code: {**st, "side": sides[code]} for code, st in stations.items()}
        UNITS_PX = fits()
    return {"stations": stations, "lines": lines, "water": rings, "step": step, "units": UNITS_PX}


def main() -> None:
    bart_shape, bart = tidied(json.loads(SHAPE.read_text())), json.loads(NAMES.read_text())
    shape, moves, gap = bart_shape, {}, None
    for _ in range(12):  # each spread makes the map larger and so a little smaller on the screen: spread again
        built = layout(shape, bart)
        print(f"  runs at least {built['step']:.2f} px of BART's map: {built['units'][0]:.2f} px at 1440 x 900", flush=True)
        if built["units"][0] >= LEAST_PX:
            break
        gap = built["step"] * LEAST_PX / built["units"][0] * 1.002
        shape, moves = spread(bart_shape, gap)
    else:
        raise AssertionError(f"the map does not settle with its closest stations {LEAST_PX} px apart")
    stations, lines = built["stations"], built["lines"]
    meeting = names_meeting(stations, UNITS_PX[0])
    assert not meeting, f"names meet at 1440 x 900, so the map would not be shown whole: {meeting}"

    out = {"unit": "the least distance between two stations, BART's system map spread where it is crowded",
           "stations": stations, "lines": lines,
           "ends": {code: {"lines": ends, **({"along": along(code, lines)} if code in ALONG else {})} for code, ends in ENDS.items()},
           "water": built["water"], "credit": "Shape after BART's system map (bart.gov/system-map). Lines and stations: BART GTFS.",
           "sources": {"shape": bart_shape["source"], "traced": bart_shape["traced"]}}
    OUT.write_text(json.dumps(out, separators=(",", ":")))
    per_px = UNITS_PX[0] / built["step"]  # screen px at 1440 x 900 for a px of BART's map
    away = {code: round(float(np.linalg.norm(m)) * per_px, 1) for code, m in moves.items() if np.linalg.norm(m) > 0.05}
    print(f"{OUT.relative_to(ROOT)}: {len(stations)} stations, {len(built['water'])} water rings, {OUT.stat().st_size // 1024} KB;"
          f" runs spread to {gap or built['step']:.1f} px of BART's map;"
          f" a unit is {UNITS_PX[0]:.1f} px at 1440 x 900 and {UNITS_PX[1]:.1f} px at 1920 x 1080;"
          f" moved from BART's place, in px at 1440 x 900: {away}")


if __name__ == "__main__":
    main()
