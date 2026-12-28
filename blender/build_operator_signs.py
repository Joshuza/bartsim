"""Build the yellow plates and diamonds beside the track that tell the operator where they are.

  tools/lidar/.venv/bin/python blender/build_operator_signs.py [--out FOLDER]     a few minutes, without Blender

Writes assets/sf/operator_signs/*.glb, their entries in assets/sf/models.d/ and operator_signs.json, the list of what
stands where (or all of it into FOLDER, to look at before installing); then run pipeline/build_models_index.py.

A gate plate names the interlocking in small letters and the gate in it with one large letter. The names follow the
station numbers of BART's GTFS stop ids: M87 lies between Balboa Park (M80) and Daly City (M90).

Sources
[COMMONS] the plate's shape, colours and lettering, M87 B, and the black P: "BART Yellow Line train approaching Daly City
  January 2026" by 4300streetcar, CC BY 4.0, https://commons.wikimedia.org/wiki/File:BART_Yellow_Line_train_approaching_Daly_City_January_2026.jpg
[FILM] a northbound cab ride, watched and measured only: M15 C, M87 C, W25 C, M93 with M, P, W and V, a B south of Colma, and all
  of FILMED below: amber diamonds and ENTER and END plates with black letters among them.
[CPUC] resolution ST-115, attachment A (docs.cpuc.ca.gov/PUBLISHED/FINAL_RESOLUTION/125775.htm): M03, M17 at milepost 7.47,
  M55 at 10.57, K35, Y05 near SFO, R45 Gate B. The two mileposts fall on our crossovers at s 10032 and 5043.
[BART] the K-Line interlocking slides of May 2024 name K23 and K25. [D83339] CPUC decision 83339 (1974): Oakland Wye (A05).
[OSM] the switches' places.
[FORUM] railroad.net/bart-signs-markers-t1954.html (2004): yellow diamonds G, CS and S, and one
  with a number. G stands a train's length before a gate; past CS the train has cleared it; S starts the slower stretch.
[ASSUMED] every gate letter not named above; the height and side of the diamonds outside the film's range, and the number's distance before its S.
"""
import argparse
import io
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import place_mileposts as posts  # noqa: E402

import plate_lettering  # noqa: E402
from plain_glb import Glb  # noqa: E402

SF = ROOT / "assets" / "sf"
TRAIN_M = 213.0  # ten cars
BEFORE_SWITCH_M = 15.0  # [ASSUMED] a gate stands this far before its first switch
WAY_IN_M = 1000.0  # a slower stretch that starts this near a gate, or inside it, is on the way in
KMH_PER_MPH = 1.609344
GATE, SMALL, DIAMOND, WORDS = "gate", "small", "diamond", "words"
SIZE = {GATE: (0.36, 0.50), SMALL: (0.24, 0.31), DIAMOND: (0.36, 0.36), WORDS: (0.36, 0.46)}  # wide, tall: [FILM] the C plate and the wye's diamond; the P from its picture beside it
UP = {GATE: 2.25, DIAMOND: 2.0, WORDS: 2.25}  # [FILM] the C plate at San Bruno, over the rail
UP_OPEN = 1.6  # [COMMONS] some four plates over the post's foot
TRY_M = (0, -4, 4, -8, 8, -12, 12, -20, 20, -30, 30)  # along the track, when something is in the way
POST_DOWN_M = 0.45  # under the rail, as build_mileposts.py
APART_M = 2.5  # from a milepost or from another sign
OFF_TRACK_M = 1.75 + 0.18  # the middle of a plate between two tracks, from either


@dataclass(frozen=True)
class Interlocking:
    """first and last: the ends of its switches, south to north. A gate: (s or None for BEFORE_SWITCH_M, letter, side, -1 for right)."""
    name: str
    first: float
    last: float
    north: tuple[tuple[float | None, str, int], ...] = ((None, "C", -1),)  # [FILM] C on our own track at M15, M87 and W25
    south: tuple[tuple[float | None, str, int], ...] = ((None, "A", -1),)  # [ASSUMED]
    main: bool = True  # gets the diamonds


INTERLOCKINGS = (
    # [CPUC] the name. None for a northbound driver: the walk at the head (s -15180) is 3.8 m between two tracks, too narrow for a plate.
    Interlocking("Y05", -15165.0, -14949.0, (), main=False),
    Interlocking("W25", -11841.0, -11120.0, ((-11856.0, "C", -1),)),  # [FILM]
    # [FILM] a B between the tracks; its small line is not sharp. W15 lies between Colma (W10) and South San Francisco (W20): [ASSUMED]
    Interlocking("W15", -5370.0, -5275.0, ((-5396.5, "B", 1),), main=False),
    Interlocking("M93", -3139.0, -3033.0, ((-3400.0, "M", -1), (-3152.0, "P", 1), (-3148.0, "W", -1), (-3020.0, "V", 1)), ((-2948.0, "A", -1),)),
    Interlocking("M87", -2326.0, -2153.0, ((-2345.0, "C", -1),)),  # [FILM]
    Interlocking("M55", 5055.0, 5078.0),
    Interlocking("M17", 9960.0, 10085.0),
    Interlocking("M15", 18900.0, 19064.0),
    Interlocking("A05", 22048.0, 22048.0, (), ((22054.0, "A", 1),), main=False),  # beside its signal on the left wall
    Interlocking("K23", 23955.0, 24358.0),
    Interlocking("K25", 24722.0, 24906.0),
    Interlocking("K35", 25376.0, 25565.0, main=False),  # from the first switch of the side tracks beside it
    Interlocking("R25", 30788.0, 30890.0),
    Interlocking("R45", 37864.0, 37983.0),
)
# [FILM] The black P under a signal's head: (s, metres ahead, left, up). blender/build_wayside_signals.py has the heads.
# The first stands 0.2 m off the hall's right wall, 2.75 m right since that box was turned round inside.
MAST_PLATES = ((-3643.0, -6.0, -2.55, 2.25), (-2345.0, -0.10, -3.2, 3.66))
# No plate: the switch of the Oakland Wye at s 21661 (M03), where the film shows a diamond and no gate plate; the crossovers
# at -13899 to -13703 (the airport's wye), whose name no source gives; and 6513 to 6632, which the film does not show.


@dataclass(frozen=True)
class Sign:
    track: str
    s: float
    kind: str
    text: tuple[str, str]  # small line, large
    side: int = -1
    left: float | None = None  # given: hang it exactly there
    up: float | None = None
    may_shift: float = 30.0  # how far along the track it may move to find room


# [FILM] What else the ride shows: the places, heights and letters are read off it. Side 1 stands on a post
# between the tracks. The film's range holds no other diamond for our track, so none is assumed there.
FILM_S = (-15434.0, 25319.0)
FILMED = (
    Sign("north", -15414.5, GATE, ("Y05", "B"), up=1.0, may_shift=6.0),
    Sign("north", -5396.5, WORDS, ("END", "TM1"), left=2.38, up=2.15),  # over the B, on its post; [ASSUMED] the 1: not sharp
    Sign("north", -5362.4, GATE, ("W15", "C"), left=-3.95, up=2.6),
    Sign("north", -4722.0, GATE, ("W05", "B"), 1, may_shift=8.0),  # [ASSUMED] W05, W07: their small lines are not sharp
    Sign("north", -4706.0, GATE, ("W05", "C"), left=-3.72, up=2.8),
    Sign("north", -4485.0, WORDS, ("ENTER", "TM1"), 1, up=2.9, may_shift=8.0),  # [ASSUMED] the 1
    Sign("north", -4447.0, DIAMOND, ("", "G"), 1, up=2.66, may_shift=8.0),
    Sign("north", -4248.0, DIAMOND, ("", "CS"), 1, up=2.75, may_shift=8.0),
    Sign("north", -4101.6, GATE, ("W07", "C"), left=-4.22, up=2.6),
    Sign("north", -3910.0, WORDS, ("ENTER", "TM5"), 1, up=2.9, may_shift=8.0),
    Sign("north", -3876.0, DIAMOND, ("", "G"), 1, up=2.9, may_shift=8.0),
    Sign("north", -3416.0, DIAMOND, ("", "G"), 1, up=2.7, may_shift=8.0),
    Sign("north", -2345.1, WORDS, ("END", "TM2"), left=-3.2, up=3.1),  # on the signal's mast, under its P
    Sign("north", -713.0, GATE, ("M85", "B"), 1, may_shift=8.0),
    Sign("north", -698.0, GATE, ("M85", "C"), may_shift=8.0),
    Sign("north", 9782.6, DIAMOND, ("", "G"), up=1.72, may_shift=8.0),
    # [ASSUMED] the letters of these six, too bright in the train's lights to read
    Sign("north", -13957.6, DIAMOND, ("", "S"), up=2.65, may_shift=8.0),
    Sign("north", -13487.0, DIAMOND, ("", "CS"), up=2.65, may_shift=8.0),
    Sign("north", -12993.5, DIAMOND, ("", "S"), up=2.65, may_shift=8.0),
    Sign("north", -11571.4, DIAMOND, ("", "S"), up=2.65, may_shift=8.0),
    Sign("north", -11165.0, DIAMOND, ("", "CS"), up=2.65, may_shift=8.0),
    Sign("north", 21662.0, DIAMOND, ("", "S"), up=2.65, may_shift=4.0),
)

# ---------------------------------------------------------------------------- what stands where


def interlocking_signs() -> list[Sign]:
    out = []
    for lock in INTERLOCKINGS:
        for track, gates, enter, leave, way in (("north", lock.north, lock.first, lock.last, 1), ("south", lock.south, lock.last, lock.first, -1)):
            gates = [(enter - way * BEFORE_SWITCH_M if s is None else s, letter, side) for s, letter, side in gates]
            out += [Sign(track, s, GATE, (lock.name, letter), side) for s, letter, side in gates]
            if lock.main and gates:
                out.append(Sign(track, gates[0][0] - way * TRAIN_M, DIAMOND, ("", "G")))
                out.append(Sign(track, leave + way * TRAIN_M, DIAMOND, ("", "CS")))
    return [sign for sign in out if not filmed_away(sign)]


def filmed_away(sign: Sign) -> bool:
    """An assumed diamond of our track where the film would show it."""
    return sign.kind == DIAMOND and sign.track == "north" and FILM_S[0] <= sign.s <= FILM_S[1]


def speed_signs(track: posts.Track) -> list[tuple[Sign, Sign]]:
    """A number a train's length before each slower stretch on the way into a main interlocking, and S where it starts."""
    plan = json.loads((SF / f"{posts.CENTERLINES[track.key]}.json").read_text())
    way, out = (1 if track.key == "north" else -1), []
    for before, after in zip(plan["speed_limits"], plan["speed_limits"][1:]):
        s = main_s(track, after["s0"])
        near = any(lock.main and (lock.first - WAY_IN_M <= s <= lock.last if way > 0 else lock.first <= s <= lock.last + WAY_IN_M)
                   for lock in INTERLOCKINGS)
        if after["kmh"] < before["kmh"] and near:
            out.append((Sign(track.key, s - way * TRAIN_M, DIAMOND, ("", str(round(after["kmh"] / KMH_PER_MPH))), may_shift=12.0),
                        Sign(track.key, s, DIAMOND, ("", "S"), may_shift=12.0)))
    return [pair for pair in out if not any(map(filmed_away, pair))]


def main_s(track: posts.Track, own: float) -> float:
    return float(np.interp(own, track.line.s, track.line.main))


def on_platform(track: posts.Track, s: float) -> bool:
    plan = json.loads((SF / f"{posts.CENTERLINES[track.key]}.json").read_text())
    ends = [sorted(main_s(track, st[k]) for k in ("s_platform_start", "s_platform_end")) for st in plan["stations"]]
    return any(a - 2 <= s <= b + 2 for a, b in ends)


class Placer:
    """Finds a free spot for each sign, with the milepost plates' own rules (pipeline/place_mileposts.py)."""

    def __init__(self) -> None:
        self.tracks = {t.key: t for t in posts.tracks()}
        self.tunnel, self.open = posts.Walls(None, skip="mileposts|operator_signs"), posts.Walls(None, ("track", "above_ground"), "mileposts|operator_signs|ground_|terrain")
        self.taken = [np.array(p["at"][:2]) for p in json.loads(posts.OUT.read_text())["plates"]]
        plan = json.loads((SF / "centerline_red.json").read_text())
        self.roofs = [(g["s0"], g["s1"]) for g in plan["segments"] if g["kind"] == "tunnel"]

    def spot(self, sign: Sign) -> dict | None:
        track = self.tracks[sign.track]
        for shift in TRY_M if sign.left is None else (0,):
            if abs(shift) > sign.may_shift:
                continue
            s = sign.s + shift
            if on_platform(track, s):
                continue
            roofed = any(a <= s <= b for a, b in self.roofs)
            found = self.given(sign) if sign.left is not None else self.between(track, sign, s) if sign.side > 0 and not roofed else self.beside(track, sign, s, roofed)
            if not found:
                continue
            own = track.line.own(s) + found.pop("shift", 0.0)
            at = track.line.pos(own)
            if sign.left is None and any(np.linalg.norm(at[:2] - t) < APART_M for t in self.taken):
                continue
            self.taken.append(at[:2])
            return {"track": sign.track, "s": round(main_s(track, own), 1), "kind": sign.kind, "text": list(sign.text), "roofed": roofed,
                    "at": [round(float(v), 3) for v in at], "ahead": [round(float(v), 5) for v in track.line.ahead(own)[:2]], **found}
        return None

    @staticmethod
    def given(sign: Sign) -> dict:
        return {"left": sign.left, "up": sign.up, "post": False}

    def beside(self, track: posts.Track, sign: Sign, s: float, roofed: bool) -> dict | None:
        wide, tall = SIZE[sign.kind]
        posts.WIDE, posts.TALL = wide, tall
        posts.OPEN_UP = posts.OPEN_UP_AERIAL = UP_OPEN
        if not roofed:
            made = posts.open_plate(track, self.open, s, "M", 0.0)
            return made and {"left": round(-(made["edge"] - wide / 2), 3), "up": made["up"], "post": made["post"]}
        for side in (sign.side, -sign.side):
            for up in (sign.up or UP[sign.kind], 1.6, 2.6):
                if made := posts.hang(track, self.tunnel, s, side, up, tall):
                    return {"left": round(side * (made["edge"] - wide / 2), 3), "up": up, "post": False, "shift": made["shift"]}
        return None

    def between(self, track: posts.Track, sign: Sign, s: float) -> dict | None:
        """On a post left of our track, as far from it as from the next one."""
        own = track.line.own(s)
        at, ahead = track.line.pos(own)[:2], track.line.ahead(own)
        other = self.tracks["south" if track.key == "north" else "north"].line.xyz[:, :2]
        room = {}
        for left in np.arange(OFF_TRACK_M, 3.2, 0.05):
            xy = at + left * np.array([-ahead[1], ahead[0]])
            room[round(float(left), 2)] = min(left, posts.beside_track(xy), posts.track_distance(other, xy))
        left = max(room, key=room.get)
        return {"left": left, "up": sign.up or UP_OPEN, "post": True} if room[left] >= OFF_TRACK_M else None


# ---------------------------------------------------------------------------- the picture

CELL_W, CELL_H, SHEET_W, SHEET_H = 128, 170, 1024, 1020  # pixels: one plate to a cell
YELLOW, AMBER, BLUE, BLACK, STEEL = (250, 226, 60), (250, 192, 40), (22, 74, 172), (18, 18, 18), (112, 114, 114)  # sRGB
CORNER = 0.12  # of the plate's width
STRAIGHT = {"A": [[(-1, -1), (0, 1), (1, -1)], [(-.62, -.35), (.62, -.35)]],
            "B": [[(-.9, -1), (-.9, 1), (.2, 1)] + plate_lettering.arc(.2, .5, .7, .5, 90, -90) + [(-.9, 0)],
                  [(.2, 0)] + plate_lettering.arc(.2, -.5, .85, .5, 90, -90) + [(-.9, -1)]],
            "G": [plate_lettering.arc(0, .4, 1, .6, 25, 180) + plate_lettering.arc(0, -.4, 1, .6, 180, 360) + [(1, -.1), (.2, -.1)]],
            "K": [[(-.9, 1), (-.9, -1)], [(.95, 1), (-.9, -.15)], [(-.3, .25), (1, -1)]],
            "S": [plate_lettering.arc(0, .5, .95, .5, 30, 270) + plate_lettering.arc(0, -.5, 1, .5, 90, -150)],
            "D": [[(-.9, -1), (-.9, 1), (0, 1)] + plate_lettering.arc(0, 0, 1, 1, 90, -90) + [(-.9, -1)]],
            "E": [[(.8, 1), (-.8, 1), (-.8, -1), (.8, -1)], [(-.8, 0), (.5, 0)]], "N": [[(-.9, -1), (-.9, 1), (.9, -1), (.9, 1)]], "T": [[(-1, 1), (1, 1)], [(0, 1), (0, -1)]],
            "V": [[(-1, 1), (0, -1), (1, 1)]], "Y": [[(-1, 1), (0, 0), (1, 1)], [(0, 0), (0, -1)]]}


def glyph(letter: str, wide: float, tall: float) -> np.ndarray:
    known = plate_lettering.strokes()
    lines = STRAIGHT.get(letter) or (known["R"][:1] if letter == "P" else known[letter])
    ink = Image.fromarray(np.uint8(plate_lettering.draw_glyph(lines) * 255))
    return np.asarray(ink.resize((round(ink.width * wide), round(ink.height * tall)), Image.LANCZOS), float) / 255


def face_picture(kind: str, small: str, large: str) -> np.ndarray:
    """One plate's cell, 0 to 255: small letters across the top, the large one under them, or the text of a diamond."""
    ground, ink = (YELLOW, BLUE) if kind == GATE else (AMBER, BLACK)
    cell = np.ones((CELL_H, CELL_W, 1)) * np.array(ground, float)

    def line(text: str, wide: float, tall: float, middle: float, step: float) -> None:
        for k, letter in enumerate(text):
            g = glyph(letter, wide, tall)
            top, left = round(middle - g.shape[0] / 2), round(CELL_W / 2 + (k - (len(text) - 1) / 2) * step - g.shape[1] / 2)
            cell[top:top + g.shape[0], left:left + g.shape[1]] += g[..., None] * (np.array(ink, float) - cell[top:top + g.shape[0], left:left + g.shape[1]])

    if kind == WORDS:
        line(small, 0.42, 0.55, 46, 23)
        line(large, 0.62, 0.95, 114, 37)
        return cell
    if small:
        line(small, 0.50, 0.55, 36, 33)
    line(large, *((1.35, 1.05, 114, 0) if small else (1.4, 1.35, 85, 0) if kind == SMALL else (0.95, 0.95, 85, 0) if len(large) == 1 else (0.72, 0.72, 85, 42)))  # [COMMONS] twice the small line's height
    return cell


def sheet(faces: list[tuple[str, str, str]]) -> np.ndarray:
    columns = SHEET_W // CELL_W
    assert len(faces) < columns * (SHEET_H // CELL_H), f"{len(faces)} faces do not fit the picture"
    out = np.ones((SHEET_H, SHEET_W, 1)) * np.array(STEEL, float)  # the last cell stays plain: posts and backs
    for k, face in enumerate(faces):
        top, left = k // columns * CELL_H, k % columns * CELL_W
        out[top:top + CELL_H, left:left + CELL_W] = face_picture(*face)
    return np.uint8(np.clip(out + 0.5, 0, 255))


# ---------------------------------------------------------------------------- the shapes


def outline(kind: str) -> np.ndarray:
    """The plate's edge from the driver's view, anticlockwise, x to their right and y up, in metres from its middle."""
    wide, tall = SIZE[kind]
    if kind == DIAMOND:
        return np.array([(wide / 2, 0), (0, tall / 2), (-wide / 2, 0), (0, -tall / 2)])
    r, turns = CORNER * wide, np.radians([0, 45, 90])
    return np.array([(sx * (wide / 2 - r) + r * np.cos(t + q), sy * (tall / 2 - r) + r * np.sin(t + q))
                     for sx, sy, q in ((1, 1, 0), (-1, 1, np.pi / 2), (-1, -1, np.pi), (1, -1, 3 * np.pi / 2)) for t in turns])


def shapes(spot: dict, cell: int) -> tuple[list[np.ndarray], list[np.ndarray]]:
    """Faces in the world (east, north, up) and their places in the picture, for one sign."""
    ahead = np.array([*spot["ahead"], 0.0])
    right, up = np.array([ahead[1], -ahead[0], 0.0]), np.array([0.0, 0.0, 1.0])
    middle = np.array(spot["at"]) - right * spot["left"] + up * spot["up"]
    edge, size = outline(spot["kind"]), np.array(SIZE[spot["kind"]])
    columns = SHEET_W // CELL_W
    corner = np.array([cell % columns * CELL_W, cell // columns * CELL_H], float)
    share = np.stack([edge[:, 0] / size[0] + 0.5, 0.5 - edge[:, 1] / size[1]], 1)
    front = [middle + right * x + up * y for x, y in edge]
    uv = (corner + 2 + share * (np.array([CELL_W, CELL_H]) - 4)) / (SHEET_W, SHEET_H)
    plain = np.array([(SHEET_W - CELL_W / 2) / SHEET_W, (SHEET_H - CELL_H / 2) / SHEET_H])
    faces, places = [np.array(front)], [uv]
    back = middle + ahead * 0.008
    faces.append(np.array([back + right * x + up * y for x, y in edge[::-1]]))
    if spot["post"]:
        half, foot = 0.025, -POST_DOWN_M
        axis = np.array(spot["at"]) - right * spot["left"] + ahead * 0.036
        ring = [axis + right * a * half + ahead * b * half for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        top = spot["up"] + size[1] / 2 - 0.04
        faces += [np.array([ring[k] + up * foot, ring[(k + 1) % 4] + up * foot, ring[(k + 1) % 4] + up * top, ring[k] + up * top]) for k in range(4)]
        faces.append(np.array([p + up * top for p in ring]))
    places += [np.tile(plain, (len(f), 1)) for f in faces[1:]]
    return faces, places


# file, s from, s to, whether only the Red Line runs there: as the milepost plates' parts
PARTS = (("south", -18600.0, -2450.0, True), ("middle", -2450.0, 21438.0, False), ("east", 21438.0, 43000.0, True))


def write(spots: list[dict], out: Path) -> None:
    keys = sorted({(p["kind"], *p["text"]) for p in spots})
    picture = io.BytesIO()
    Image.fromarray(sheet(keys)).save(picture, "PNG")
    (out / "operator_signs").mkdir(parents=True, exist_ok=True)
    (out / "models.d").mkdir(exist_ok=True)
    for part, s0, s1, red in PARTS:
        for roofed in (True, False):
            here = [p for p in spots if s0 <= p["s"] < s1 and p["roofed"] == roofed]
            if not here:
                continue
            glb, name = Glb(), f"{part}_{'tunnel' if roofed else 'open'}"
            look = "operator_sign" if roofed else "operator_sign_open"
            # In the tunnels the paint throws a train's lights back, which the game's lamps do not do (build_mileposts.py GLOW)
            glb.material(look, (1, 1, 1), 0.0, 0.5, glb.picture(picture.getvalue(), "image/png"), (1, 1, 1) if roofed else None, 0.8)
            for group in sorted({round(p["s"] // 250) for p in here}):
                mine = [p for p in here if round(p["s"] // 250) == group]
                origin = np.round(np.array(mine[0]["at"]), 2)
                made = [shapes(p, keys.index((p["kind"], *p["text"]))) for p in mine]
                spans = [p["s"] for p in mine]
                glb.node(f"operator_signs_{group * 250}", origin, {look: ([f - origin for fs, _ in made for f in fs], [u for _, us in made for u in us])},
                         {"s0": min(spans) - 5, "s1": max(spans) + 5})
            print(glb.write(out / "operator_signs" / f"operator_signs_{name}.glb"))
            entry = {"url": f"sf/operator_signs/operator_signs_{name}.glb", "kind": "tunnel" if roofed else "track", "name": "Operator signs",
                     "s0": min(p["s"] for p in here) - 5, "s1": max(p["s"] for p in here) + 5} | ({"route": "red"} if red else {})
            (out / "models.d" / f"operator_signs_{name}.json").write_text(json.dumps(entry, indent=1) + "\n")
    (out / "operator_signs.json").write_text(json.dumps(spots, indent=1) + "\n")


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--out", type=Path, default=SF)
    out, placer = ask.parse_args().out, Placer()
    signs = [(sign,) for sign in interlocking_signs()] + [pair for key in ("north", "south") for pair in speed_signs(placer.tracks[key])]
    signs += [(sign,) for sign in FILMED] + [(Sign("north", s + ahead, SMALL, ("", "P"), left=left, up=up),) for s, ahead, left, up in MAST_PLATES]
    spots = []
    for group in signs:  # a number and its S go up together or not at all
        found = [placer.spot(sign) for sign in group]
        for sign, spot in zip(group, found):
            print(f"{sign.track:5} {sign.s:9.0f} {' '.join(sign.text).strip():6}", f"at {spot['s']:.0f}, {spot['left']:+.2f} m left, {spot['up']:.2f} up{', post' if spot['post'] else ''}{', tunnel' if spot['roofed'] else ''}" if spot else "NO ROOM", flush=True)
        if all(found):
            spots += found
        else:
            print("      left out:", *(" ".join(sign.text).strip() for sign in group), flush=True)
    write(spots, out)


if __name__ == "__main__":
    main()
