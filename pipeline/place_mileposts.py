"""Where BART's blue milepost plates stand, in the tunnels and in the open, and what each one says: assets/sf/mileposts.json.

    python3 pipeline/place_mileposts.py            # works every plate out again (about six minutes)
    python3 pipeline/place_mileposts.py --check    # the numbers at the places they were read in the films

A plate has three rows: whole miles, hundredths (tenths in the open), and the track. BART Fire Manual 2016, page 4, "Milepost Markers"
(data/reference/mileposts/p-08.png). Films read: [FILM] the 4K ride SFO to Pittsburg, [CABCAM] the Cab Cam rides
yYVpPqd66FA (north) and 75uZBphGvhE (south).

blender/build_mileposts.py makes the model from the list.
"""
import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import southbound
from tunnel_sections import SF, Line, nearest, section

OUT = SF / "mileposts.json"
MILE_M = 1609.344
STEP_MILES = 0.02  # [FILM] 105 ft apart in every tunnel, south of Colma too, where the manual says 1/100

# Miles against s, metres along the Red Line. The M and W Lines count from the Oakland Wye southwards: [FILM] read at
# San Bruno (21.22), Glen Park (12.22), 24th St (10.56), 16th St (9.68), Powell (8.06) and Montgomery (7.62). The C
# Line counts northwards and starts at 0.25 on the same post as the M Line's 0.00, just before 12th St; [FILM] 0.44
# and 0.46 past the platform and [CABCAM] 0.40 stand about 22 m further on than that start gives. The R Line goes
# on from the C Line (ASSUMED: no plate in Berkeley is sharp enough to read).
M_ZERO_S = 22054.0
C_S, C_MILES = (22054.0, 22350.0, 22350.0 + 20 * MILE_M), (0.25, 0.42, 20.42)  # on past Richmond
COLMA_S, MACARTHUR_S = -5030.0, 25210.0  # where W becomes M, and C becomes R (manual page 4)
# Millbrae's leg leaves the line at SFO; the W Line runs straight past the airport, so its miles there are worked out
# from the map (ASSUMED, not read).
LEG_S, LEG_W_S = -16700.0, -15107.0

# Every stretch under a roof of 200 m or more, and the platforms, which carry no plates (a film shows four under
# platform edges; they are left out). In metres of s.
TUNNELS = [(-14065, -12048), (-12023, -11883), (-11872, -5451), (-69, 440), (513, 789), (1468, 17757), (21438, 23417),
           (27474, 32401)]
# [FILM] The short box between Colma and Daly City has plates too, under 200 m as it is: a small blue one high on the
# right wall at about s -3675 (4K film 13:04 to 13:12).
TUNNELS += [(-3779, -3631)]
HIGH_RIGHT_NORTH = [(-3779, -3631)]  # our track's walkway there is on the right (blender/build_red_tunnels.py TURNED_INSIDE)
LEG_TUNNELS = [(-18334, -17009)]
PLATFORMS = [(-12088, -11872), (-8182, -7966), (300, 513), (2149, 2363), (4822, 5035), (6245, 6457), (8036, 8240),
             (8845, 9058), (9562, 9768), (10129, 10342), (22089, 22326), (22670, 22908), (27893, 28121), (29858, 30071),
             (31536, 31750)]
CLEAR_OF_MOUTH_M = 6.0
# [FILM] The row runs right up to the platforms, Glen Park to Montgomery: 142 plates found in the 4K film from 1090 to 2000 s
# keep the 0.02 mile step, the last ones 25 m or so before the platform.

# The plate: 26 x 10 in (the manual gives the height; the width is measured on a daylight frame, [FILM] "0 40 MX").
TALL, WIDE = 0.660, 0.254
OFF_WALL_M = 0.05  # the little brackets that hold it
BRACKET_UP = (0.15, -0.15)  # their heights from the plate's middle, as blender/build_mileposts.py STRAP_UP
BRACKET_MORE_M = 0.35  # a round bore curves away from the plate, so each bracket may be this much longer
# [FILM] The last plate before Civic Center hangs low on the right wall of the round bore. Our bore ends at 8016, just short of
# its place, and the station's wall past that is too near the train, so it is looked for from here.
LOOK_FROM = {8020.5: 8014.5}
TRAIN_CLEAR_M = 1.75  # half a car across its open doors is 1.68
LOW_UP, MID_UP, HIGH_UP = 1.55, 2.45, 3.10  # middle of the plate over the rail, as seen in three rides
PENINSULA_END_S = -5400.0
LOW_BOXES = [(9900, 10150), (16700, 17757), (21438, 22070)]  # square tunnels whose plates hang as in the round ones
# [CABCAM] Both rides show the plates high on the left wall here. The tunnel is square, here and in ours (blender/build_red_tunnels.py BERKELEY_BOXES).
HIGH_LEFT = [(27474, 29858), (31750, 32401)]
# [CABCAM] Toward Millbrae the walkway is on the right here, and the plates hang high over it (75uZBphGvhE, video s 126 to 130).
HIGH_RIGHT_SOUTH = [(22928, 23418)]  # the MacArthur box
# [CABCAM] Toward Millbrae they hang on the left from 12th Street to the switch in the Oakland wye, as the walkway is on the right (75uZBphGvhE, 146 to 150 s).
LOW_LEFT_SOUTH = [(21676, 22070)]
FAR_WALL_M = 2.95  # past this a left wall belongs to a wider room
REACH_M = 4.0  # past this it is the far wall of a station, 14 m off: try the next place
SHIFTS_M = sorted(np.arange(-2.4, 2.41, 0.2), key=abs)  # along the wall, to get clear of a lamp or a door
LAMP_STEP_M = 0.2
POSTER_M = 0.07  # what stands this far out of the wall beside it is a poster, which a plate does not cover
# In the open: [MANUAL] page 4, "Markers on aerial or at grade track give distances every one-tenth of a mile".
# [FILM] 3073 and 3086 s, on the C Line toward Rockridge: the
# same plate on a short post past the third rail, on the track's right, its middle about a metre over the rail.
OPEN_STEP_MILES = 0.1
OPEN_UP = 1.0
# [FILM] 2276.6 and 2283.1 s, on the aerial into West Oakland (ref1789/crop_2276.jpg, crop_2283.jpg): 2 1 M1 and 2 0 M2
# on posts by the railing, the plate's foot about level with the railing's top. One figure for the tenth.
OPEN_UP_AERIAL = 1.3
OPEN_EDGE_M = 2.35  # the plate's far edge from the middle of the track, past the third rail's cover
POST_M = 0.06  # blender/build_mileposts.py POST_M, the post's width
ON_WALL_M = 2.7  # a wall or parapet nearer than this takes the plate on its brackets, as in the tunnels
OPEN_CLEAR_M = 5.0  # of a platform's ends
MOVE_OUT_M, MOVE_STEP_M = 6.0, 0.05  # a post in a track's way moves out past it, this far at most
CENTERLINES = {"north": "centerline_red", "south": "centerline_red_toward_millbrae", "millbrae": "centerline_red_millbrae"}
SEEN_FROM_M = 15.0  # a driver this far before the plate must see it past any pier
LOOK_BACK_M = (0.4, 0.8, 1.2, 1.6, 2.0, 2.4)  # where a pier just before it could stand
SHAPE_AT_M = (-8, -4, 0, 4, 8)  # round or square is settled by most of these cuts, so a door or a fan does not count


@dataclass
class Track:
    """One track's plates: its centreline, the number that ends its name, and where it is under a roof."""
    line: Line
    key: str
    number: dict[str, str]
    tunnels: list[tuple[float, float]]
    both_faces: bool = False


def miles(s: float, letter: str, leg: bool = False) -> float:
    if letter in "CR":
        return float(np.interp(s, C_S, C_MILES))
    return (M_ZERO_S - (LEG_W_S + s - LEG_S if leg else s)) / MILE_M


def place_of(mile: float, letter: str, leg: bool = False) -> float:
    if letter in "CR":
        return float(np.interp(mile, C_MILES, C_S))
    s = M_ZERO_S - mile * MILE_M
    return s - LEG_W_S + LEG_S if leg else s


def letter_at(s: float) -> str:
    return "W" if s < COLMA_S else "M" if s <= M_ZERO_S else "C" if s < MACARTHUR_S else "R"


def wanted(track: Track) -> list[tuple[float, str, float]]:
    """(s, letter, mile) of every plate this track should have."""
    leg, out = track.both_faces, []
    for a, b in track.tunnels:
        for letter in "WMCR":
            ends = sorted(miles(v, letter, leg) for v in (a, b))
            for k in range(int(np.ceil(ends[0] / STEP_MILES - 1e-6)), int(ends[1] / STEP_MILES + 1e-6) + 1):
                s = place_of(k * STEP_MILES, letter, leg)
                if a + CLEAR_OF_MOUTH_M < s < b - CLEAR_OF_MOUTH_M and letter_at(s - 0.01) == letter and k >= 0:
                    out.append((s, letter, round(k * STEP_MILES, 2)))
    if not leg:  # the post where the two counts meet has a plate of each (0.25 is no even hundredth)
        out.append((M_ZERO_S, "C", 0.25))
    return [w for w in out if not any(a - 1 <= w[0] <= b + 1 for a, b in PLATFORMS)]


class Walls:
    """The models of some kinds standing at a place: the tunnels and stations, or the open air's track and walls."""

    def __init__(self, cleaned: Path | None, kinds: tuple[str, ...] = ("tunnel", "station"), skip: str = "mileposts") -> None:
        self.models = []
        for f in sorted((SF / "models.d").glob("*.json")):
            d = json.loads(f.read_text())
            if d.get("kind") in kinds and not re.search(skip, d["url"]):
                path = SF.parent / d["url"]
                trial = cleaned / path.name if cleaned else path
                self.models.append((d["s0"], d["s1"], trial if trial.is_file() else path))

    def cut(self, line: Line, own_s: float, main_s: float) -> np.ndarray:
        return section([p for a, b, p in self.models if a - 3 <= main_s <= b + 3], line, own_s)


def hang(track: Track, walls: Walls, s: float, side: int, up: float, tall: float = TALL) -> dict | None:
    """The plate on one wall at one height, moved along a little where something is in its way."""
    own = track.line.own(s)
    low, high = up - tall / 2 - 0.03, up + tall / 2 + 0.03
    reach = {}

    def wall(shift: float) -> float:
        key = round(shift / LAMP_STEP_M)
        if key not in reach:
            reach[key] = nearest(walls.cut(track.line, own + key * LAMP_STEP_M, s), side, low, high)
        return reach[key]

    def seen(shift: float, edge: float) -> bool:
        """From the middle of the track, with nothing standing between the driver and the middle of the plate."""
        middle = edge - WIDE / 2
        return all(wall(shift - back) > middle * (1 - back / SEEN_FROM_M) for back in LOOK_BACK_M)

    def on_poster(shift: float) -> bool:
        beside = [wall(shift + d) for d in (-1.0, -0.6, 0.6, 1.0)]
        return any(wall(shift) + POSTER_M < w < REACH_M for w in beside)

    usual = float(np.median([wall(d) for d in np.arange(-4, 4.01, 0.8)]))
    if usual > REACH_M:  # also when there is no wall at all
        return None
    second_best = None
    for shift in SHIFTS_M:
        near = [wall(shift + d) for d in (-LAMP_STEP_M, 0, LAMP_STEP_M)]
        edge = min(near) - OFF_WALL_M
        if max(near) < np.inf and abs(near[1] - usual) < 0.12 and min(near) > near[1] - 0.08 and edge - WIDE >= TRAIN_CLEAR_M:
            at, ahead = track.line.pos(own + shift), track.line.ahead(own + shift)
            if on_side_track(at + np.array([-ahead[1], ahead[0], 0]) * side * (edge - WIDE / 2) + np.array([0, 0, up])):
                continue
            spot = {"side": side, "up": up, "wall": round(near[1], 3), "edge": round(edge, 3), "shift": round(float(shift), 1)}
            if not on_poster(shift) and seen(shift, edge):
                return spot
            second_best = second_best or spot
    return second_best  # better there than nowhere


def choices(walls: Walls, track: Track, s: float) -> list[tuple[int, float]]:
    """(side, height) to try, best first: what three rides show for a tunnel of this shape."""
    if s < PENINSULA_END_S:
        return [(-1, MID_UP), (1, HIGH_UP)]
    if any(a <= s <= b for a, b in HIGH_LEFT):
        return [(1, HIGH_UP), (1, MID_UP), (-1, LOW_UP)]
    if track.key == "north" and any(a <= s <= b for a, b in HIGH_RIGHT_NORTH):
        return [(-1, HIGH_UP), (1, HIGH_UP)]
    if track.key == "south" and any(a <= s <= b for a, b in HIGH_RIGHT_SOUTH):
        return [(-1, HIGH_UP), (1, HIGH_UP)]
    if track.key == "south" and any(a <= s <= b for a, b in LOW_LEFT_SOUTH):
        return [(1, LOW_UP), (1, MID_UP), (-1, HIGH_UP)]
    own = track.line.own(s)
    cuts = [walls.cut(track.line, own + d, s) for d in SHAPE_AT_M]
    lean = [nearest(cut, -1, 1.5, 1.52) - nearest(cut, -1, 2.9, 2.92) for cut in cuts]
    round_bore = np.median([v for v in lean if np.isfinite(v)] or [0]) > 0.25
    if round_bore or any(a <= s <= b for a, b in LOW_BOXES):
        return [(-1, LOW_UP), (-1, MID_UP), (1, HIGH_UP)]
    if np.median([nearest(cut, 1, HIGH_UP - 0.35, HIGH_UP + 0.35) for cut in cuts]) < FAR_WALL_M:
        return [(1, HIGH_UP), (-1, MID_UP)]
    return [(-1, MID_UP), (1, HIGH_UP)]


def brackets(track: Track, walls: Walls, s: float, own: float, spot: dict) -> list[float]:
    """How far from the track's middle each bracket meets the wall at its own height, the upper one first."""
    cut = walls.cut(track.line, own, s)
    met = [nearest(cut, spot["side"], spot["up"] + y - 0.02, spot["up"] + y + 0.02) for y in BRACKET_UP]
    return [round(float(m), 3) if spot["wall"] < m < spot["wall"] + BRACKET_MORE_M else spot["wall"] for m in met]


def plate(track: Track, walls: Walls, s: float, letter: str, mile: float) -> dict | None:
    at = LOOK_FROM.get(round(s, 1), s)
    ways = choices(walls, track, at)
    if s == M_ZERO_S:  # two plates on one post, the M Line's above
        ways = [(ways[0][0], LOW_UP + (TALL + 0.04 if letter == "M" else 0))]
    for side, up in ways:
        if spot := hang(track, walls, at, side, up):
            own = track.line.own(at) + spot["shift"]
            whole, part = divmod(round(mile * 100), 100)
            return {"track": track.key, "s": round(s, 1), "rows": [str(whole), f"{part:02d}", letter + track.number[letter]],
                    "at": [round(float(v), 3) for v in track.line.pos(own)], "ahead": [round(float(v), 5) for v in track.line.ahead(own)[:2]],
                    "both_faces": track.both_faces, **spot, "brackets": brackets(track, walls, at, own, spot)}
    return None


def open_wanted(track: Track) -> list[tuple[float, str, float]]:
    """(s, letter, mile) of every plate this track should have in the open: each tenth of a mile off its platforms."""
    plan = json.loads((SF / f"{CENTERLINES[track.key]}.json").read_text())
    leg, line = track.both_faces, track.line

    def span(a: float, b: float) -> tuple[float, float]:
        ends = sorted(float(np.interp(v, line.s, line.main)) for v in (a, b))
        return ends[0], ends[1]

    platforms = [span(st["s_platform_start"], st["s_platform_end"]) for st in plan["stations"]]
    found = {}
    for a, b in (span(g["s0"], g["s1"]) for g in plan["segments"] if g["kind"] != "tunnel"):
        for letter in "WMCR":
            ends = sorted(miles(v, letter, leg) for v in (a, b))
            for k in range(int(np.ceil(ends[0] / OPEN_STEP_MILES - 1e-6)), int(ends[1] / OPEN_STEP_MILES + 1e-6) + 1):
                mile = round(k * OPEN_STEP_MILES, 1)
                s = place_of(mile, letter, leg)
                under_roof = any(t0 - CLEAR_OF_MOUTH_M <= s <= t1 + CLEAR_OF_MOUTH_M for t0, t1 in track.tunnels)
                on_platform = any(p0 - OPEN_CLEAR_M <= s <= p1 + OPEN_CLEAR_M for p0, p1 in platforms)
                # Into SFO the main tracks are the Y Line, counted from the airport (manual page 4): not read, left bare.
                spur = not leg and s < LEG_W_S
                if a <= s <= b and k >= 0 and letter_at(s - 0.01) == letter and not (under_roof or on_platform or spur):
                    found[(letter, mile)] = s
    return sorted((s, letter, mile) for (letter, mile), s in found.items())


# Where the line runs on an aerial: blender/build_red_aerial.py registers each in models.d with its s range, and
# west_oakland.json holds the aerial from the Oakland portal into West Oakland (its first metres at grade take the same).
AERIALS = [(e["s0"], e["s1"]) for e in (json.loads(f.read_text()) for f in
                                        sorted((SF / "models.d").glob("aerial_*.json")) + [SF / "models.d" / "west_oakland.json"])]


# The sidings, yard leads and tail tracks laid beside the line (sim/scripts/intrusions.mjs tracksBeside reads the same).
SIDINGS_3D = [np.array(json.loads(f.read_text())["points"])[:, 1:4]
              for f in sorted((SF.parent.parent / "data" / "red_line" / "corridor").glob("track_*.json"))]
SIDINGS = [points[:, :2] for points in SIDINGS_3D]
# South of Daly City the line toward Millbrae crosses over twice beside the west track, which track_red_other lays there
# (pipeline/southbound.py APART): a plate on the crossover's right would stand in that track's way.
_LAID = np.array(json.loads(southbound.LAID.read_text())["points"])
LAID_BESIDE = _LAID[(_LAID[:, 4] >= southbound.APART[0][0]) & (_LAID[:, 4] <= southbound.APART[0][1])][:, 1:3]


def track_distance(points: np.ndarray, xy: np.ndarray) -> float:
    a, b = points[:-1], points[1:]
    along = np.clip(np.einsum("ij,ij->i", xy - a, b - a) / np.maximum(np.einsum("ij,ij->i", b - a, b - a), 1e-9), 0, 1)
    return float(np.min(np.linalg.norm(a + (b - a) * along[:, None] - xy, axis=1)))


def beside_track(xy: np.ndarray) -> float:
    """How near the middle of any track beside the line comes to a point, in metres."""
    return min(track_distance(points, xy) for points in SIDINGS)


def on_side_track(middle: np.ndarray) -> bool:
    """Whether a plate with its middle here (x, y, z) hangs in the way of a train on a siding or a crossover."""
    near = [p[np.abs(p[:, :2] - middle[:2]).max(axis=1) < 20] for p in SIDINGS_3D]  # so that another level's track does not count
    return any(len(p) > 1 and -1 < middle[2] - np.median(p[:, 2]) < 5 and track_distance(p[:, :2], middle[:2]) < TRAIN_CLEAR_M + WIDE / 2
               for p in near)


def deck_edge(cut: np.ndarray) -> float:
    """How far right of the track the deck or trackbed goes: the outermost point of the cut near rail level."""
    out = -cut[..., 0][(cut[..., 1] > -1.0) & (cut[..., 1] < 0.3)]
    out = out[(out > 1.2) & (out < 3.0)]
    return float(out.max()) if len(out) else np.inf


def open_plate(track: Track, walls: Walls, s: float, letter: str, mile: float) -> dict | None:
    """A plate in the open: on a post on the track's right, or on the wall there if one stands close."""
    own = track.line.own(s)
    up = OPEN_UP_AERIAL if any(s0 <= s <= s1 for s0, s1 in AERIALS) else OPEN_UP
    low, high = up - TALL / 2 - 0.03, up + TALL / 2 + 0.03
    cut = walls.cut(track.line, own, s)
    wall = nearest(cut, -1, low, high, start=1.2)
    if wall < ON_WALL_M:
        edge, post = wall - OFF_WALL_M, False
        if edge - WIDE < TRAIN_CLEAR_M:
            return None
    else:
        edge, wall, post = OPEN_EDGE_M, OPEN_EDGE_M, True
        deck = deck_edge(cut) if up == OPEN_UP_AERIAL else np.inf
        if edge - WIDE / 2 + POST_M / 2 > deck:
            # The aerial's deck ends before the post: the post goes down the deck's outer face, the plate clear of the
            # train's outline (sim/scripts/intrusions.mjs sweeps it).
            edge = wall = max(deck + WIDE / 2 + POST_M / 2, TRAIN_CLEAR_M + WIDE)
    ahead = track.line.ahead(own)
    at, right = track.line.pos(own)[:2], np.array([ahead[1], -ahead[0]])
    while track.key == "south" and track_distance(LAID_BESIDE, at + right * (edge - WIDE / 2)) < TRAIN_CLEAR_M + WIDE / 2:
        if not post or edge > MOVE_OUT_M:
            return None
        edge = wall = edge + MOVE_STEP_M  # out past the west track
    if beside_track(at + right * (edge - WIDE / 2)) < TRAIN_CLEAR_M + WIDE / 2:
        return None  # it would stand on a siding or a yard lead that runs beside the line here
    whole, tenth = divmod(round(mile * 10), 10)
    return {"track": track.key, "s": round(s, 1), "rows": [str(whole), str(tenth), letter + track.number[letter]],
            "at": [round(float(v), 3) for v in track.line.pos(own)], "ahead": [round(float(v), 5) for v in track.line.ahead(own)[:2]],
            "both_faces": track.both_faces, "side": -1, "up": up, "wall": round(float(wall), 3), "edge": round(float(edge), 3),
            "shift": 0.0, "open": True, "post": post}


def tracks() -> list[Track]:
    """Odd numbers run away from the Wye (manual page 4): the Richmond-bound track is M2 and W2, then C1 and R1."""
    north = {"W": "2", "M": "2", "C": "1", "R": "1"}
    south = {"W": "1", "M": "1", "C": "2", "R": "2"}
    return [Track(Line("centerline_red"), "north", north, TUNNELS),
            Track(Line("centerline_red_toward_millbrae"), "south", south, TUNNELS),
            # One track carries both directions to Millbrae, so its plates are lettered on both faces (ASSUMED).
            Track(Line("centerline_red_millbrae"), "millbrae", south, LEG_TUNNELS, both_faces=True)]


def check() -> None:
    """The plates read in the films, against the count. The films' own places are good to about 10 m."""
    read = [(-11839, "W", 21.06), (2379, "M", 12.22), (17757, "M", 2.67), (22378, "C", 0.44), (22322, "C", 0.40)]
    for s, letter, mile in read:
        off = abs(place_of(mile, letter) - s)
        assert off < 12, f"{mile} {letter} is {off:.0f} m from where the film shows it"
    assert [letter_at(s) for s in (-12000, 0, 22100, 30000)] == list("WMCR")
    a, b = SIDINGS[0][5], SIDINGS[0][6]  # a point 3 m square off a siding is 3 m from it (or nearer, from another)
    square = np.array([b[1] - a[1], a[0] - b[0]]) / np.linalg.norm(b - a)
    assert beside_track((a + b) / 2) < 1e-6 and 2.9 < max(beside_track((a + b) / 2 + k * square) for k in (3, -3)) <= 3.0 + 1e-6
    print(f"{len(read)} plates read in the films are within 12 m of the count")


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--check", action="store_true")
    ask.add_argument("--cleaned", type=Path, help="a folder of tunnel models to use in place of the live ones")
    ask.add_argument("--out", type=Path, default=OUT)
    args = ask.parse_args()
    check()
    if args.check:
        return
    walls, plates, missing = Walls(args.cleaned), [], []
    for track in tracks():
        for s, letter, mile in wanted(track):
            made = plate(track, walls, s, letter, mile)
            if made:
                plates.append(made)
            else:
                missing.append((track.key, round(s), letter, mile))
        print(track.key, len(plates), "plates so far", flush=True)
    open_walls = Walls(None, ("track", "above_ground"), "mileposts|ground_|terrain")
    for track in tracks():
        for s, letter, mile in open_wanted(track):
            made = open_plate(track, open_walls, s, letter, mile)
            if made:
                plates.append(made)
            else:
                missing.append((track.key, round(s), letter, mile))
        print(track.key, "in the open:", len(plates), "plates so far", flush=True)
    args.out.write_text(json.dumps({"tall": TALL, "wide": WIDE, "off_wall": OFF_WALL_M, "plates": plates}, separators=(",", ":")))
    print(len(plates), "plates;", len(missing), "with no wall free for them:", missing)


if __name__ == "__main__":
    main()
