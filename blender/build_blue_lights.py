"""Build the blue light stations beside the track: a caged blue lamp over a grey cabinet with an emergency phone and the
button that cuts the third rail's power.

  tools/lidar/.venv/bin/python blender/build_blue_lights.py [--out FOLDER] [--redraw]     about two minutes, without Blender

Writes assets/sf/blue_lights/*.glb, their entries in assets/sf/models.d/ and blue_lights.json, the list of where each one
stands and how we know (or all of it into FOLDER, to look at before installing); then run pipeline/build_models_index.py.
One lamp and one cabinet are modelled (blender/blue_light_parts.py) and every station is a copy of them; the
conduit between the two, the glow on the wall and the Tube's exit signs follow each place's own wall. From NEAR_M on a
few flat faces stand in for the lamp and the cabinet (sim/src/models.js, nearM and farM). The Peninsula tunnels' stations stand
beside the cross passage doors (blender/build_cross_passages.py), on the side without a strip light; those and the ones past five stations' platforms are at the
places in blue_lights_flat_walls.json.

Sources
[FILM] a northbound cab ride in real time, watched and measured only. Every blue lamp it passes from Balboa Park to Civic Center
  and in the Transbay Tube was timed off the picture, good to about 10 m in
  the city. A lamp stands 10 to 20 m before every platform there, about 3.05 m over the rail.
[CABCAM] BART's 2025 ride Millbrae to Richmond (yYVpPqd66FA), ten times faster than real time: Oakland, good to about 30 m.
[MANUAL] BART Fire Manual, September 2016, page 16 (data/reference/mileposts/fire_manual.pdf): "within line of sight and
  not more than 1,000 feet apart". It fills the stretches where no ride shows them: Market Street past Civic Center, the
  Berkeley subway, and gaps in the two rides.
[BFS] BART Facilities Standards 34 21 35, D.1: beside the exit doors "in both trainways", so the track toward Millbrae
  has its own at the same places. 26 50 00, 2.06 B: grey polyester housing, blue glass globe, metal guard.
[NTSB] the Tube's gallery doors, 330 ft apart (blender/build_transbay_tube.py). The film's lamps there are 660 ft apart
  and fall on every second door counted from door 56, within 3 m at both ends of the bore.
[TUBE] the exit sign beside the cabinet (blender/blue_light_parts.py): the doors' numbers and the feet to each are counted from
  door 56 [NTSB] and rounded to 5 ft, as on the real signs. No ride shows a sign beside a cabinet outside the Tube, so none hangs there.
"""
import argparse
import json
import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import place_mileposts as posts  # noqa: E402

import blue_light_parts as parts  # noqa: E402
import blue_light_room as room  # noqa: E402
from plain_glb import Glb, to_gltf, turn_of  # noqa: E402

SF = ROOT / "assets" / "sf"
FLAT_WALLS = SF / "blue_lights_flat_walls.json"  # "halo": the share of the halo's width that a train leaves room for
SPACING_M = 304.8  # [MANUAL] 1,000 ft at most
BEFORE_PLATFORM_M, PAST_PLATFORM_M = 14.0, 16.0  # [FILM] the lamps beside Glen Park, 24th, 16th, Civic Center and Powell
LAMP_UP, CASE_UP, SIGN_UP, CUT_LAMP_UP = 3.05, 2.06, 1.9, 2.4  # [FILM] their middles over the rail; the cabinet's foot clears the handrail (1.73 m)
LAMP_SIZE, CASE_SIZE = (0.18, 0.38), (0.18, 0.50)  # out from the wall, tall
MOST_ASIDE_M = 0.45  # the lamp may stand this far to one side of the cabinet in the first, rough place
WORKERS = 4
BENDS = (0.30, 0.12)  # where the conduit first bends out, as a share of its height: lower down where a rail runs close over the cabinet
SLIDE_M, SLIDE_STEP_M = 12.0, 0.04  # from there along the wall until nothing is in the way: the rings are 0.76 m apart, a cabinet 0.54 m wide
SLIDE_BY_DOOR_M = 6.0  # past the door's other side
CASE_UP_IN_RINGS = 2.35  # in a steel bore, between the ledge of the lining at 1.99 m and the next at 2.79 m
NEAR_M = 120.0  # ahead of the train
GROUP_M = 500.0  # of the Peninsula's, one every 85 m, drawn together
WALK_UP = (0.60, 0.70)  # just under the walkway's top, over the third rail's cover: which side the walkway is on
WALK_EDGE_M = 2.0
TRY_M = (0, 3, -3, 6, -6, 10, -10, 15, -15, 22, -22, 30, -30)  # along the track, when something is in the way

# Where a ride shows one, in metres along the line toward Richmond.
FILM_S = (621, 681, 1488, 1712, 1860, 2138, 2591, 2820, 3045, 3190, 3340, 3504, 3662, 3958, 4253, 4360, 4466, 4568, 4674,
          4808, 5192, 5478, 5781, 6084, 6235, 6781, 8020, 8256, 8548, 8825)
CABCAM_S = (21591, 21658, 21711, 21821, 21885, 21933, 22027, 22072, 22364, 22561)  # the last before 12th Street moved off its platform
CUT_S = -4522.0  # [FILM] 12:25: on the end of the walk between the two tracks, north of the covered cut past Colma
STATION_HAS_ONE = (5040.4, 27893.0, 28121.0, 31536.0, 31750.0)  # 24th St, Ashby and North Berkeley model theirs at the platform's end
TUBE_S = (11000.0, 17757.0)
DOOR_56_S, DOOR_EVERY_M = 17757.0 - (3.44 - 2.67) * 1609.344, 330 * 0.3048  # [NTSB]
LAST_DOOR = 56  # [NTSB] 56 doors, counted from San Francisco
BESIDE_DOOR_M = 0.9  # [BFS] the middle of the cabinet from the middle of the door, which is 1.03 m wide with its frame
SIGN_X_RIGHT = 1.0  # farther off, or the cabinet hides its edge from a train that comes from the door's side
SIGN_X = -0.80  # the middle of the sign, left of the cabinet's, or SIGN_X_RIGHT where the door is on the left
PIPE_UP = np.arange(CASE_UP + parts.CASE_Z[1], LAMP_UP + parts.OUTLET_Z[0] + 0.03, 0.06)  # heights where the wall behind the conduit is measured
GLOW_X, GLOW_UP = np.linspace(-0.6, 0.6, 5), np.linspace(LAMP_UP - 0.62, LAMP_UP + 0.74, 12)
GLOW_OFF_M = 0.018  # off whatever is on the wall
STRETCHES = [(-69.0, 440.0), (513.0, 789.0), (1468.0, TUBE_S[0]), (21438.0, 23417.0), (27474.0, 32401.0)]


def stations_wanted() -> dict[float, str]:
    """Metres along the line to how we know it."""
    doors = np.arange(-40, 80) * 2 * DOOR_EVERY_M + DOOR_56_S
    found = {float(s): "tube door" for s in doors if TUBE_S[0] < s < TUBE_S[1]}
    seen = {float(s): "film" for s in FILM_S} | {float(s): "cab cam" for s in CABCAM_S}
    for start, end in STRETCHES:
        inside = [(a, b) for a, b in posts.PLATFORMS if a < end and b > start]
        edges = [start - PAST_PLATFORM_M, *(v for p in inside for v in p), end + BEFORE_PLATFORM_M]
        for a, b in zip(edges[::2], edges[1::2]):  # each run of tunnel between two platforms
            here = {s: how for s, how in seen.items() if a < s < b}
            for s, near in ((a + PAST_PLATFORM_M, a), (b - BEFORE_PLATFORM_M, b)):
                taken = any(abs(near - v) < 60 for v in (*here, *STATION_HAS_ONE))
                if start + 1 < s < end - 1 and not taken:
                    here[s] = "spacing"
            ends = sorted([a, *here, b])
            for lo, hi in zip(ends, ends[1:]):
                n = math.ceil((hi - lo) / SPACING_M)
                here |= {lo + (hi - lo) * k / n: "spacing" for k in range(1, n)}
            found |= here
    return dict(sorted(found.items()))


def aside(lamp: dict, case: dict) -> float:
    """How far right of the cabinet the lamp stands, facing the wall."""
    return float((np.array(lamp["at"]) - case["at"]) @ np.array(case["ahead"]))


class NearWalls(posts.Walls):
    """The same walls, cut out once around each place: a tunnel model has up to a million triangles, a place some thousands."""

    REACH_M = 60.0
    middle, near, measured = None, None, None

    def cut(self, line: posts.Line, own_s: float, main_s: float) -> np.ndarray:
        at, ahead = line.pos(own_s), line.ahead(own_s)
        if self.middle is None or np.linalg.norm(at - self.middle) > 25.0:
            paths = [p for a, b, p in self.models if a - self.REACH_M <= main_s <= b + self.REACH_M]
            self.middle = at
            self.near = np.concatenate([t[(np.abs(t - at).max(2) < self.REACH_M).all(1)] for t in (self.read(p)[0] for p in paths)])
        if self.near is not self.measured:  # each triangle's middle and reach, level: a quick no to nearly all of them
            self.measured, level = self.near, self.near[..., :2]
            self.centre = level.mean(1).astype(np.float32)
            self.reach = np.linalg.norm(level - level.mean(1)[:, None], axis=2).max(1).astype(np.float32) + 0.01
        near = np.abs((self.centre - at[:2].astype(np.float32)) @ ahead[:2].astype(np.float32)) <= self.reach
        tri = self.near[near] - at
        depth = tri @ ahead
        mine = (depth.min(1) < 0) & (depth.max(1) >= 0)
        tri, depth, left = tri[mine], depth[mine], np.array([-ahead[1], ahead[0], 0])
        ends = []
        for corners, d in zip(tri, depth):
            pair = [corners[i] + (corners[j] - corners[i]) * d[i] / (d[i] - d[j]) for i, j in ((0, 1), (1, 2), (2, 0)) if (d[i] < 0) != (d[j] < 0)]
            ends.append([(e @ left, e[2]) for e in pair])
        return np.array(ends).reshape(-1, 2, 2)


class Placer:
    """Finds the walkway's wall beside each place, with the milepost plates' own rules (pipeline/place_mileposts.py)."""

    def __init__(self) -> None:
        # plates and signs already hung count as walls that stick out, so nothing is hung on them
        self.walls = NearWalls(None, skip="blue_lights")
        self.room = room.Room(self.walls.models)
        self.walls.read = self.room.model

    def walkway_side(self, track: posts.Track, s: float) -> int:
        cut = self.walls.cut(track.line, track.line.own(s), s)
        left, right = (posts.nearest(cut, side, *WALK_UP) for side in (1, -1))
        return 1 if left <= max(right, 0) or left < WALK_EDGE_M else -1

    def on_wall(self, track: posts.Track, s: float, side: int, up: float, size: tuple[float, float]) -> dict | None:
        posts.WIDE, tall = size
        made = posts.hang(track, self.walls, s, side, up, tall)
        if not made:
            return None
        own = track.line.own(s) + made["shift"]
        ahead = track.line.ahead(own)
        left = np.array([-ahead[1], ahead[0], 0.0])
        at = track.line.pos(own) + left * side * made["wall"] + np.array([0, 0, up])
        return {"at": [round(float(v), 3) for v in at], "ahead": [round(float(v) * side, 5) for v in ahead], "wall": made["wall"]}

    def profile(self, track: posts.Track, s: float, side: int, own: float, heights: np.ndarray) -> list[float]:
        """How far the wall is from the middle of the track at each height, whatever hangs on it counted in."""
        cut = self.walls.cut(track.line, own, s)
        return [posts.nearest(cut, side, z - 0.02, z + 0.02) for z in heights]

    def station(self, track: posts.Track, s: float, how: str) -> dict | None:
        if how.startswith("tube door"):  # beside the door, with the yellow plate on the far side of the phone from it
            s -= BESIDE_DOOR_M * self.walkway_side(track, s) * (1 if track.key == "north" else -1)
        for shift in TRY_M:
            side = self.walkway_side(track, s + shift)
            lamp = self.on_wall(track, s + shift, side, LAMP_UP, LAMP_SIZE)
            case = lamp and self.on_wall(track, s + shift, side, CASE_UP, CASE_SIZE)
            if case and abs(aside(lamp, case)) <= MOST_ASIDE_M:
                return self.settle(track, s + shift, side, case, how)
        return None

    def settle(self, track: posts.Track, s: float, side: int, case: dict, how: str) -> dict:
        """The nearest place from here where the station has room, its lamp right over its cabinet."""
        start = track.line.own(s)
        start += float((np.array(case["at"]) - track.line.pos(start)) @ track.line.ahead(start))
        most, main_way = SLIDE_BY_DOOR_M if how.startswith("tube door") else SLIDE_M, 1 if track.key == "north" else -1
        self.walls.cut(track.line, start, s)
        whole = self.walls.near
        self.walls.near = whole[(np.abs(whole - track.line.pos(start)).min(1) < most + 3).all(1)]  # the tries need no more than this
        try:
            return self.slide(track, s, side, start, most, main_way, how)
        finally:
            self.walls.near = whole

    def slide(self, track: posts.Track, s: float, side: int, start: float, most: float, main_way: int, how: str) -> dict:
        reasons = {}
        for step in sorted(range(-round(most / SLIDE_STEP_M), round(most / SLIDE_STEP_M) + 1), key=abs):
            own = start + step * SLIDE_STEP_M
            at_s = s + step * SLIDE_STEP_M * main_way
            for case_up in (CASE_UP, CASE_UP_IN_RINGS):
                made, wrong = self.try_at(track, own, at_s, side, case_up, how)
                if made:
                    return made
                for w in set(wrong):
                    reasons[w] = reasons.get(w, 0) + 1
        raise ValueError(f"no room for the {track.key} station at {s:.0f}: {reasons}")

    def try_at(self, track: posts.Track, own: float, at_s: float, side: int, case_up: float, how: str) -> tuple[dict | None, list[str]]:
        cut, ahead = self.walls.cut(track.line, own, at_s), track.line.ahead(own)
        left, hung = np.array([-ahead[1], ahead[0], 0.0]) * side, {}
        for key, up, (_, tall) in (("lamp", LAMP_UP, LAMP_SIZE), ("case", case_up, CASE_SIZE)):
            wall = posts.nearest(cut, side, up - tall / 2, up + tall / 2)
            hung[key] = {"at": [round(float(v), 3) for v in track.line.pos(own) + left * min(wall, 9) + (0, 0, up)], "ahead": [round(float(v) * side, 5) for v in ahead], "wall": round(wall, 3)}
        lamp_wall, case_wall = hung["lamp"]["wall"], hung["case"]["wall"]
        if not (posts.TRAIN_CLEAR_M < min(lamp_wall, case_wall) - 0.2 and max(lamp_wall, case_wall) < 9):
            return None, ["no wall, or too near the train"]
        for x in (-0.25, 0.25):
            foot_and_top = self.profile(track, at_s, side, own + x, np.array([case_up - 0.22, case_up + 0.22]))
            if max(foot_and_top) > case_wall + room.BACK_M or min(foot_and_top) > case_wall + 0.045 or min(foot_and_top) < case_wall - 0.03:
                return None, ["the wall is not close behind it, or a ledge is"]
        made = {"track": track.key, "s": round(at_s, 2), "how": how, "side": side, "rise": round(LAMP_UP - case_up, 3), **hung}
        for sign_x in (SIGN_X, SIGN_X_RIGHT) if how.startswith("tube door") else (SIGN_X,):
            full = made | {"sign_x": sign_x}
            full |= self.beside(track, at_s, side, hung["lamp"], hung["case"], how, sign_x)
            for bend in BENDS:
                wrong = self.wrong(full | {"bend": bend})
                if not wrong:
                    return full | {"bend": bend}, []
                if any(not w.startswith("conduit") for w in wrong):
                    break
            if not any(w.startswith("sign") for w in wrong):
                break
        return None, wrong

    def wrong(self, p: dict) -> list[str]:
        case_at, path, _ = conduit_path(p)
        return self.room.wrong(p, case_at, path, sign_place(p, case_at))

    def beside(self, track: posts.Track, s: float, side: int, lamp: dict, case: dict, how: str, sign_x: float) -> dict:
        """The wall where the conduit, the glow and the sign go, in metres out from the wall behind the lamp (in from it is negative)."""
        mid = track.line.own(s)
        mid += float((np.array(case["at"]) - track.line.pos(mid)) @ track.line.ahead(mid))
        right = side  # facing the wall, travel runs to the right on the left wall and to the left on the right one
        off, out = aside(lamp, case), lambda own, zs: [round(lamp["wall"] - w, 3) if abs(w - lamp["wall"]) < 0.9 else None for w in self.profile(track, s, side, own, np.asarray(zs))]
        made = {"pipe": out(mid, PIPE_UP), "glow": [out(mid + right * (off + x), GLOW_UP) for x in GLOW_X]}
        if how.startswith("tube door"):
            made["sign_out"] = [out(mid + right * (sign_x + x), (SIGN_UP - 0.17, SIGN_UP + 0.17)) for x in (-0.4, 0, 0.4)]
            main = s + float((np.array(case["at"]) - track.line.pos(track.line.own(s))) @ track.line.ahead(track.line.own(s))) * (1 if track.key == "north" else -1)
            north = right if track.key == "north" else -right  # whether the right end of the sign points toward Richmond
            at = (main + north * sign_x - DOOR_56_S) / DOOR_EVERY_M
            below, above = [(56 + k, max(5, 5 * round(abs(at - k) * 330 / 5))) for k in (math.floor(at), math.ceil(at))]
            if above[0] <= LAST_DOOR:  # past it no source numbers a door, so no sign hangs there
                made["doors"] = [below, above] if north > 0 else [above, below]
        return made


# ---------------------------------------------------------------------------- one station's own pieces: right, out and up from the wall behind the lamp


FLAT_RISE = 0.62  # [BFS] the lamp no higher than 6 ft 6 in over the walkway there, clear of the wall lamps at 3.05 m


def flat_wall_spots() -> dict[str, list[dict]]:
    """The stations on flat walls: beside the Peninsula's cross passage doors, and past the ends of five stations' platforms.
    Name of the model file to its places (assets/sf/blue_lights_flat_walls.json, read once off the plain boxes that stood
    there in earlier tunnel and station models)."""
    found: dict[str, list[dict]] = {}
    for q in json.loads(FLAT_WALLS.read_text()):
        case, ahead = np.array(q["case"]), q["ahead"]
        sunk = q.get("sunk", 0.0)  # in a narrow place the cabinet is let into the wall; the lamp, where the train is slimmer, is not
        lamp = case + np.array((ahead[1], -ahead[0], 0)) * sunk + (0, 0, FLAT_RISE)
        at = {"ahead": ahead}
        found.setdefault(q["file"], []).append({"track": q.get("track", "north"), "s": q["s"], "place": q["s"], "how": "past the platform" if q.get("end") else "beside its door", "rise": FLAT_RISE, "halo": q.get("halo", 1.0),
                                                "lamp": at | {"wall": 0.0, "at": lamp.tolist()}, "case": at | {"wall": sunk, "sunk": sunk, "at": case.tolist()}, "pipe": [0.0] * len(PIPE_UP), "glow": [[0.0] * len(GLOW_UP)] * len(GLOW_X)})
    return {name: sorted(places, key=lambda p: p["s"]) for name, places in found.items()}


def conduit_path(p: dict) -> tuple[tuple, list, list]:
    """Where the cabinet is, the conduit's bends from its top to the lamp's box, and its clamps on the wall."""
    off, case_out = aside(p["lamp"], p["case"]), round(p["lamp"]["wall"] - p["case"]["wall"], 3)
    walls, bend = [w if w is not None else case_out for w in p["pipe"]], p.get("bend", BENDS[0])
    case_at, lamp_foot = (-off, case_out, -p.get("rise", LAMP_UP - CASE_UP)), parts.OUTLET_Z[0]
    ends = [case_out + p["case"].get("sunk", 0.0) + parts.PIPE_OUT, parts.LAMP_OUT]  # out of the cabinet's top and into the outlet box
    top = case_at[2] + parts.CASE_Z[1]
    path, clamps = [(case_at[0], ends[0], top - 0.01), (case_at[0], ends[0], top + min(0.05, bend * 0.13))], []
    inner, reach = PIPE_UP - LAMP_UP, 0.07 if bend == BENDS[0] else 0.17
    for share in (bend, 0.72) if lamp_foot - top > 0.3 else ():
        z = top + share * (lamp_foot - top)
        wall = max(w for w, h in zip(walls, inner) if abs(h - z) < reach)
        path.append((case_at[0] + off * min(1, max(0, (share - 0.25) / 0.5)), wall + parts.PIPE_OUT, z))
        clamps.append((path[-1][0], wall, z))
    return case_at, path + [(0.0, ends[1], lamp_foot - 0.04), (0.0, ends[1], lamp_foot + 0.01)], clamps


def sign_place(p: dict, case_at: tuple) -> tuple | None:
    if "doors" not in p:
        return None
    return case_at[0] + p.get("sign_x", SIGN_X), max((w for row in p["sign_out"] for w in row if w is not None), default=case_at[1]), SIGN_UP - LAMP_UP


def pieces(p: dict) -> dict[str, parts.Part]:
    """The conduit with the sign, the glow (corners and their places on its picture) and the far shape."""
    case_at, path, clamps = conduit_path(p)
    fixed = parts.conduit(path, clamps)
    behind = [p["glow"][len(GLOW_X) // 2][k] for k in range(len(GLOW_UP)) if abs(GLOW_UP[k] - LAMP_UP - sum(parts.OUTLET_Z) / 2) < 0.13]
    fixed += parts.arm(max(w if w is not None else 0.0 for w in behind))
    sign_at = sign_place(p, case_at)
    if sign_at:
        fixed += parts.exit_sign(*p["doors"]).moved(sign_at)
    glow = parts.Part()
    grid = [[0.0 if w is None else w for w in column] for column in p["glow"]]
    spot = lambda i, k: (GLOW_X[i], grid[i][k] + GLOW_OFF_M, GLOW_UP[k] - LAMP_UP)  # noqa: E731
    place = lambda i, k: (i / (len(GLOW_X) - 1), 1 - k / (len(GLOW_UP) - 1))  # noqa: E731
    for i in range(len(GLOW_X) - 1):
        for k in range(len(GLOW_UP) - 1):
            at = [(i, k), (i + 1, k), (i + 1, k + 1), (i, k + 1)]
            glow.face([spot(*q) for q in at], [place(*q) for q in at], (GLOW_X[i], -9, GLOW_UP[k] - LAMP_UP))
    wall = lambda x, z: float(np.interp(x, GLOW_X, [np.interp(z, GLOW_UP - LAMP_UP, column) for column in grid]))  # noqa: E731
    return {"fixed": fixed, "glow": glow, "halo": parts.halo(wall), "far": parts.far((0, 0, 0), case_at, sign_at)}


def cut_shape() -> parts.Part:
    """The one on the open cut's walk: the lamp on a thin pole over the cabinet, all on one post [FILM]."""
    part = parts.Part()
    parts.globe(part, (0, 0))
    foot, middle = -CUT_LAMP_UP, 1.10 - CUT_LAMP_UP
    parts.tube(part, [(0, 0, middle + 0.2), (0, 0, -0.10)], 0.017, 10, parts.swatch("collar"), ends=False)
    part += parts.case().moved((0, -0.06, middle))
    parts.slab(part, (-0.29, 0.29), (-0.21, 0.125), (middle + 0.247, middle + 0.262), 0.01, 0.0, parts.swatch("edge"))  # its lid [FILM]
    parts.slab(part, (-0.27, 0.27), (-0.18, -0.17), (middle - 0.245, middle + 0.245), 0.018, 0.0, parts.painted)
    parts.tube(part, [(0, -0.03, foot - 0.45), (0, -0.03, middle - 0.2)], 0.045, 12, parts.swatch("dark"), ends=False)
    return part


# ---------------------------------------------------------------------------- files

SOLID, WALL_GLOW, HALO = "blue_light_station", "tunnel_lamp_glow_blue", "tunnel_lamp_glow_blue_halo"  # models.js draws a tunnel_lamp... material a little in front of what it lies on


def materials(glb: Glb, open_air: bool = False) -> None:
    glb.material(SOLID + ("_open" if open_air else ""), (1, 1, 1), 0.0, 0.55, glb.picture(parts.png(parts.draw_picture()), "image/png"),
                 (1, 1, 1), 0.25 if open_air else parts.GLOW_STRENGTH, glow_picture=glb.picture(parts.png(parts.draw_glow()), "image/png"))
    if not open_air:
        glb.material(WALL_GLOW, (0, 0, 0), 0.0, 1.0, glb.picture(parts.png(parts.draw_wall_glow()), "image/png"), (1, 1, 1), 0.9, see_through=True)
        glb.material(HALO, (0, 0, 0), 0.0, 1.0, glb.picture(parts.png(parts.draw_halo()), "image/png"), (1, 1, 1), 1.5, see_through=True)


def mesh(part: parts.Part, material: str = SOLID) -> dict:
    return {material: (part.faces, part.uvs)}


def in_world(part: parts.Part, place: dict, origin: np.ndarray, material: str = SOLID) -> tuple[list, list]:
    ahead = np.array(place["ahead"])
    left = np.array([-ahead[1], ahead[0], 0.0])
    turn = np.array([ahead, left, (0, 0, 1.0)])
    return [f @ turn + np.array(place["at"]) - origin for f in part.faces], part.uvs


def add_stations(glb: Glb, spots: list[dict]) -> None:
    """Each place on the line is a piece of its own, both tracks' together."""
    shared, groups = {}, {}
    for p in spots:
        groups.setdefault(p["place"], []).append(p)
    for s, mine in sorted(groups.items()):
        origin = np.round(np.array(mine[0]["lamp"]["at"]), 1)
        span = {"s0": min(p["s"] for p in mine) - 5, "s1": max(p["s"] for p in mine) + 5}
        made = [pieces(p) for p in mine]
        for key, material, only in (("fixed", SOLID, {"nearM": NEAR_M}), ("far", SOLID, {"farM": NEAR_M}), ("glow", WALL_GLOW, {}), ("halo", HALO, {})):
            each = [in_world(m[key], p["lamp"], origin) for m, p in zip(made, mine)]
            glb.node(f"blue_light_{key}_{s:.0f}", origin, {material: ([f for e in each for f in e[0]], [u for e in each for u in e[1]])}, span | only)
        for key, shape in (("lamp", parts.lamp), ("case", parts.case)):
            name, extras = f"blue_light_{key}_{s:.0f}", span | {"nearM": NEAR_M}
            node = glb.again(name, origin, shared[key], extras) if key in shared else shared.setdefault(key, glb.node(name, origin, mesh(shape()), extras))
            glb.copies(node, to_gltf(np.array([p[key]["at"] for p in mine]) - origin), np.array([turn_of(np.array(p[key]["ahead"])) for p in mine]), np.ones((len(mine), 3)))


def add_alike(glb: Glb, spots: list[dict]) -> None:
    """The stations on flat walls are all the same, so each GROUP_M of line draws them as copies of one."""
    one, first = pieces(spots[0]), {}
    whole = one["fixed"]
    whole += parts.lamp()
    whole += parts.case().moved((0, 0, -spots[0]["rise"]))
    for group in sorted({p["s"] // GROUP_M for p in spots}):
        mine = [p for p in spots if p["s"] // GROUP_M == group]
        origin, span = np.round(np.array(mine[0]["lamp"]["at"]), 1), {"s0": mine[0]["s"] - 5, "s1": mine[-1]["s"] + 5}
        for key, part, material, only in (("near", whole, SOLID, {"nearM": NEAR_M}), ("far", one["far"], SOLID, {"farM": NEAR_M}), ("glow", one["glow"], WALL_GLOW, {}), ("halo", one["halo"], HALO, {})):
            name, extras = f"blue_light_{key}_{group * GROUP_M:.0f}", span | only
            node = glb.again(name, origin, first[key], extras) if key in first else first.setdefault(key, glb.node(name, origin, mesh(part, material), extras))
            glb.copies(node, to_gltf(np.array([p["lamp"]["at"] for p in mine]) - origin), np.array([turn_of(np.array(p["lamp"]["ahead"])) for p in mine]),
                       np.array([(1.0, 1.0, p["halo"] if key == "halo" else 1.0) for p in mine]))  # squeezed toward the wall where a train needs the room


def write(spots: list[dict], cut: dict, out: Path) -> None:
    (out / "blue_lights").mkdir(parents=True, exist_ok=True)
    (out / "models.d").mkdir(exist_ok=True)
    (out / "blue_lights.json").write_text(json.dumps({"tunnel": spots, "cut": cut}, indent=1) + "\n")

    def save(glb: Glb, name: str, kind: str, s0: float, s1: float) -> None:
        print(glb.write(out / "blue_lights" / f"blue_lights_{name}.glb"))
        entry = {"url": f"sf/blue_lights/blue_lights_{name}.glb", "kind": kind, "name": "Blue light stations", "s0": s0, "s1": s1, "route": "red"}
        if name == "west":
            del entry["route"]  # the Yellow Line runs there too
        (out / "models.d" / f"blue_lights_{name}.json").write_text(json.dumps(entry, indent=1) + "\n")

    flat = flat_wall_spots()
    for name, lo, hi in (("west", -100.0, 21438.0), ("east", 21438.0, 33000.0)):
        glb, here = Glb(), [p for p in spots if lo <= p["s"] < hi]
        materials(glb)
        add_stations(glb, here)
        add_alike(glb, flat.pop(name))
        save(glb, name, "tunnel", min(p["s"] for p in here) - 5, max(p["s"] for p in here) + 5)
    for name, here in flat.items():
        glb = Glb()
        materials(glb)
        add_alike(glb, here)
        save(glb, name, "tunnel", min(p["s"] for p in here) - 5, max(p["s"] for p in here) + 5)
    glb = Glb()
    materials(glb, open_air=True)
    origin = np.round(np.array(cut["at"]), 1)
    faces, places = in_world(cut_shape(), cut, origin)
    glb.node("blue_light_cut", origin, {f"{SOLID}_open": (faces, places)}, {"s0": CUT_S - 5, "s1": CUT_S + 5})
    save(glb, "cut", "track", CUT_S - 5, CUT_S + 5)


def cut_place(tracks: dict) -> dict:
    """Midway between the two tracks at CUT_S, over the walk."""
    line, other = tracks["north"].line, tracks["south"].line.xyz[:, :2]
    own = line.own(CUT_S)
    at, ahead = line.pos(own), line.ahead(own)
    left = np.array([-ahead[1], ahead[0], 0.0])
    room = {k: min(k, posts.track_distance(other, (at + left * k)[:2]), posts.beside_track((at + left * k)[:2])) for k in np.arange(1.9, 4.0, 0.05)}
    best = max(room, key=room.get)
    print(f"open cut: {best:.2f} m left of our track, {room[best]:.2f} m from the nearest track")
    assert room[best] > posts.TRAIN_CLEAR_M + 0.17, "no room between the tracks for the post"
    return {"at": [round(float(v), 3) for v in at + left * best + np.array([0, 0, CUT_LAMP_UP])], "ahead": [round(float(v), 5) for v in ahead], "s": CUT_S}


def check(wanted: dict[float, str]) -> None:
    for s in FILM_S + CABCAM_S:
        assert s in wanted, f"the ride's lamp at {s} is missing"
    for start, end in STRETCHES:
        marks = sorted([start, end, *(s for s in (*wanted, *STATION_HAS_ONE) if start < s < end)])
        for a, b in zip(marks, marks[1:]):
            platform = sum(max(0, min(b, q) - max(a, p)) for p, q in posts.PLATFORMS)
            assert b - a - platform <= SPACING_M + PAST_PLATFORM_M, f"{b - a:.0f} m without a blue light after {a:.0f}"

    parts.check()
    room.check()


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--out", type=Path, default=SF)
    ask.add_argument("--list", action="store_true", help="only say where they are wanted")
    ask.add_argument("--redraw", action="store_true", help="keep the places in the folder's blue_lights.json and only draw the shapes again: seconds")
    args = ask.parse_args()
    wanted = stations_wanted()
    check(wanted)
    if args.list:
        print(len(wanted), "wanted:", " ".join(f"{s:.0f}{'' if how == 'spacing' else '*'}" for s, how in wanted.items()))
        return
    if args.redraw:
        known = json.loads((args.out / "blue_lights.json").read_text())
        write(known["tunnel"], known["cut"], args.out)
        return
    here = list(wanted.items())
    with Pool(WORKERS) as pool:  # each takes its own piece of the line, so that each tunnel model is read once
        spots = [p for found in pool.map(place_all, [here[k * len(here) // WORKERS:(k + 1) * len(here) // WORKERS] for k in range(WORKERS)]) for p in found]
    placer = Placer()
    for name, alike in flat_wall_spots().items():
        for p in alike:
            assert not (wrong := placer.wrong(p)), f"the {name} station at {p['s']:.0f}: {wrong}"
    write(spots, cut_place({t.key: t for t in posts.tracks()}), args.out)


def place_all(wanted: list[tuple[float, str]]) -> list[dict]:
    placer, tracks, spots = Placer(), {t.key: t for t in posts.tracks()}, []
    for s, how in wanted:
        for key in ("north", "south"):
            made = placer.station(tracks[key], s, how if key == "north" else f"{how}, other track")
            print(f"{key:5} {s:7.0f} {how:9}", f"at {made['s']:.0f}, {'left' if made['side'] > 0 else 'right'} wall {made['lamp']['wall']:.2f} and {made['case']['wall']:.2f} m" if made else "NO ROOM", flush=True)
            spots += [made | {"place": s}] if made else []
    return spots


if __name__ == "__main__":
    main()
