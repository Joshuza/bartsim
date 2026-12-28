"""The Oakland wye's tunnels: where the tracks to and from Lake Merritt part from ours and from the southbound track.

Two levels, two switches on each. At a switch the square box widens on its right with the track that leaves, until a wall
begins between the two; past it each track has a tunnel of its own. The four side tunnels go 100 to 150 m on from that
wall (pipeline/oakland_wye.py) and end in a nearly black wall behind the curve.

Everything here is seen looking toward Richmond: the side track is on the right and the walkways are on the left on both
levels. The southbound train sees it the other way round, as it does in the film.

Used by build_red_tunnels.py: ours() and southbound() give the rows of the two main tunnels, build_legs() the side tunnels with
the walls, beams, signals and lamps of the switches. The kit's rings, box, lining and lamps are those of the whole subway.

Sources: pipeline/oakland_wye.py has them. [CABCAM] the BART rides named there, frame by frame; [GUESS] marks what no frame shows.
"""
import functools
import json
from typing import Callable

import bpy
import numpy as np

from tunnel_common import BOX_LEFT, BOX_RIGHT, BOX_TOP, FLOOR, ROOT, Track, WALK_EDGE, WALK_TOP
from tunnel_clearance import CAR_HALF, CLEAR_M, LOWEST_M, frames, walk_setback
from tunnel_geometry import Kit, mesh_co, placed
from tunnel_layout import DEAD_END_TINT, join, opening, plate
from tunnel_materials import flat_material, tinted
from tunnel_parts import box_part

LEGS = ROOT / "data" / "red_line" / "corridor"
OURS, SOUTH = "centerline_red", "centerline_red_toward_millbrae"
# [CABCAM] where the rings begin and end, our s. The southbound ones end at the same wall by 12th Street and [GUESS] begin 5 m past B's wall.
RINGS = {OURS: (21723.0, 22004.0), SOUTH: (21725.0, 22004.0)}
LEAD_M = 25.0  # the fittings before a switch stand up to 21 m ahead of it
LEG_BOX_M = {"a": 33.0, "b": 5.0, "c": 6.0, "d": 6.0}  # [CABCAM] each side tunnel is square for this long before its rings
TWELFTH_ST_S = 22200.0  # inside 12th Street, whose own model stands from s 22069 to 22346
WALK_EASE_M = 8.0  # past the points the walkway's edge comes back to its usual place over this length
DIP_M, DIP_OVER_M = 0.05, 4.0  # the box's floor lies this much lower under a switch, so that it is not in the plane of the side track's slab
ROOF_ROOM_M, ROOF_FROM_M, ROOF_FULL_M = 0.15, 5.6, 5.3  # see low_roof

Shape = Callable[[np.ndarray, np.ndarray, np.ndarray], tuple[np.ndarray, np.ndarray]]


# ------------------------------------------------------------ the lines

@functools.cache
def main_line(name: str) -> Track:
    """A main track toward Richmond, by our s."""
    pts = np.array(json.loads((ROOT / "assets" / "sf" / f"{name}.json").read_text())["points"])
    key = pts[:, 4] if name == SOUTH else pts[:, 0]
    order = np.argsort(key)
    order = order[(key[order] > 21300) & (key[order] < 22400)]
    return Track(key[order], pts[order, 1:4], {"segments": [], "stations": []})


@functools.cache
def leg(name: str) -> tuple[Track, dict]:
    data = json.loads((LEGS / f"track_wye_{name}.json").read_text())
    pts = np.array(data["points"])
    return Track(pts[:, 0], pts[:, 1:4], data), data


def leg_from_ours(name: str) -> Track:
    """The side tunnel's track with the last LEAD_M of the main track before its switch, as the fittings there belong to it."""
    track, data = leg(name)
    main, s_main, step = main_line(leaves(name)), np.array(data["points"])[:, 4], np.arange(1.0, LEAD_M)
    if data["wall_s"] > data["points_s"]:
        return Track(np.r_[track.s[0] - step[::-1], track.s], np.vstack([main.pos(s_main[0] - step[::-1]), track.xyz]), data)
    return Track(np.r_[track.s, track.s[-1] + step], np.vstack([track.xyz, main.pos(s_main[-1] + step)]), data)


def leaves(name: str) -> str:
    """The main track a side track leaves. Its file names the line the rails are built on; the tunnels follow the one the trains drive."""
    return OURS if leg(name)[1]["leaves"] == OURS else SOUTH


@functools.cache
def beside(name: str, left: float) -> tuple[np.ndarray, np.ndarray]:
    """(our s, metres left of the main track) of a line this far left of side track `name`, every half metre through its switch."""
    track, data = leg(name)
    main = main_line(leaves(name))
    side = np.array([track.pos(s) + left * track.frame(float(s))[1] for s in track.s])
    lo, hi = sorted((data["points_s"], data["wall_s"]))
    out = []
    for s in np.arange(lo, hi + 0.01, 0.5):
        ahead, across, _ = main.frame(float(s))
        rel = side - main.pos(s)
        along, order = rel @ ahead, np.argsort(rel @ ahead)
        out.append(float(np.interp(0.0, along[order], (rel @ across)[order])) if along.min() <= 0 <= along.max() else left)
    return np.arange(lo, hi + 0.01, 0.5), np.array(out)


def lateral(name: str, left: float, s: np.ndarray | float) -> np.ndarray | float:
    return np.interp(s, *beside(name, left))


def right_wall(name: str, s: np.ndarray | float) -> np.ndarray | float:
    """The widened box's right wall: it follows the side track."""
    return np.minimum(lateral(name, BOX_RIGHT, s), BOX_RIGHT)


@functools.cache
def walk_room(name: str) -> tuple[np.ndarray, np.ndarray]:
    """(our s, metres) the walkway's edge stands further back beside a switch than the main track alone asks for: cars running onto
    the side track swing out over it. It comes back to its place over WALK_EASE_M past the points."""
    track, data = leg(name)
    main, f, pts = main_line(leaves(name)), frames(track), np.array(data["points"])
    order = np.argsort(pts[:, 4])
    s, centre = beside(name, 0.0)
    swing = np.interp(np.interp(s, pts[order, 4], pts[order, 0]), f["s"], f["swing"])
    car = CAR_HALF[int((WALK_TOP - LOWEST_M) / 0.1)] + CLEAR_M + 0.02
    need = np.maximum(centre + car + swing - WALK_EDGE - walk_setback(main, s), 0.0)
    way, points = np.sign(data["points_s"] - data["wall_s"]), data["points_s"]
    past = points + way * np.arange(0.5, WALK_EASE_M + 0.1, 0.5)
    fade = np.clip(1 - np.abs(past - points) / WALK_EASE_M, 0, 1)
    all_s, room = np.r_[s, past], np.r_[need, need[np.argmin(np.abs(s - points))] * fade * fade * (3 - 2 * fade)]
    order = np.argsort(all_s)
    return all_s[order], room[order]


# ------------------------------------------------------------ the two main tunnels

def widened(name: str) -> Shape:
    """The outline of the box through a switch and the WALK_EASE_M before its points."""
    data = leg(name)[1]
    start, way = data["points_s"], np.sign(data["wall_s"] - data["points_s"])

    def shape(s: np.ndarray, left: np.ndarray, up: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        out = np.where(left <= BOX_RIGHT + 0.15, right_wall(name, s) - BOX_RIGHT, 0.0)
        out = np.where(np.abs(left - WALK_EDGE) < 1e-6, np.interp(s, *walk_room(name)), out)
        return out, np.where(up <= FLOOR + 1e-6, -DIP_M * np.clip((s - start) * way / DIP_OVER_M, 0, 1), 0.0)
    return shape


def before_points(name: str) -> float:
    """Our s where the widened piece begins or ends on the side of its points."""
    data = leg(name)[1]
    return data["points_s"] - np.sign(data["wall_s"] - data["points_s"]) * WALK_EASE_M



def low_roof(s: np.ndarray, left: np.ndarray, up: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The southbound box dives under ours with its roof close below our floor. Where it is not deep enough yet, the roof is lower."""
    ours, south = main_line(OURS), main_line(SOUTH)
    grid = np.arange(21440.0, 21680.0, 2.0)
    drop = ours.pos(grid)[:, 2] - south.pos(grid)[:, 2]
    away = np.hypot(*(south.pos(grid) - ours.pos(grid))[:, :2].T)
    need = np.clip(BOX_TOP - FLOOR + ROOF_ROOM_M - drop, 0, None) * np.clip((ROOF_FROM_M - away) / (ROOF_FROM_M - ROOF_FULL_M), 0, 1)
    return np.zeros(len(s)), np.where(up >= BOX_TOP - 0.3, -np.interp(s, grid, need), 0.0)


def cut(row: dict, pieces: list[tuple[float, dict]], end: float) -> list[dict]:
    """The row cut at each piece's start, our s, each with its own keys."""
    stops = [a for a, _ in pieces[1:]] + [end]
    return [{**row, "s0": a, "s1": b, "landmarks": False, "wye": True, **keys} for (a, keys), b in zip(pieces, stops)]


def ours(row: dict) -> list[dict]:
    """Our tunnel from the piece by the mouth to 12th Street, then the rest of the row as it was."""
    a, c, rings = leg("a")[1], leg("c")[1], RINGS[OURS]
    box = {"kit": "box"}
    pieces = [(row["s0"], box), (before_points("a"), {**box, "shape": widened("a")}), (a["wall_s"], box), (rings[0], {"kit": "steel"}),
              (rings[1], box), (c["wall_s"], {**box, "shape": widened("c")}), (before_points("c"), box)]
    return [*cut(row, pieces, TWELFTH_ST_S), {**row, "s0": TWELFTH_ST_S}]


def southbound(rows: list[dict], to_own: Callable) -> list[dict]:
    """The same for the southbound track, in its own arclength. `rows` are ours. Its walkway is on our left from 12th Street to
    the switch, where trains from Lake Merritt join, and on our right from there to the mouth ("turned" is the first)."""
    b, d, rings = leg("b")[1], leg("d")[1], RINGS[SOUTH]
    box, steel = (next(r for r in rows if r["kit"] == kind) for kind in ("box", "steel"))
    start, end = rows[0]["s0"], max(r["s1"] for r in rows)
    turned = {"kit": "box", "turned": True}
    tuck = {"tuck": [b["points_s"]]}  # where the walkway changes sides, each pipe on either side goes into its wall
    out = cut(box, [(start, {"kit": "box", "shape": low_roof, **tuck}), (b["points_s"], {**turned, "shape": widened("b"), **tuck}), (b["wall_s"], turned),
                    (rings[0], {**turned, "kit": "steel", "tint": steel["tint"]}), (rings[1], turned),
                    (d["wall_s"], {**turned, "shape": widened("d")}), (before_points("d"), turned)], end)
    back = [(sorted(float(v) for v in to_own([r["s0"], r["s1"]])), r) for r in out]
    own_tuck = lambda r: {"tuck": [float(v) for v in to_own(r["tuck"])]} if "tuck" in r else {}  # noqa: E731
    return [{**r, "s0": o0, "s1": o1, **own_tuck(r)} for (o0, o1), r in back]


def open_ends() -> list[float]:
    """Where a tunnel goes on in another piece, or where a wall of this file closes it (our s; tunnel_layout.OPEN_ENDS)."""
    out = [leg("b")[1]["points_s"]]
    for name in LEG_BOX_M:
        data = leg(name)[1]
        out += [data["wall_s"], data["points"][-1 if data["wall_s"] > data["points_s"] else 0][4]]
    return out


# ------------------------------------------------------------ the side tunnels

def leg_rows(name: str, row: dict, steel_tint: tuple) -> list[dict]:
    """The square piece and the rings of one side tunnel, in its own arclength."""
    track, data = leg(name)
    wall, far = data["wall_own_s"], float(track.s[-1]) if data["wall_s"] > data["points_s"] else 0.0
    rings = wall + np.sign(far - wall) * LEG_BOX_M[name]
    base = {**row, "landmarks": False}
    return sorted([{**base, "kit": "box", "s0": min(wall, rings), "s1": max(wall, rings)},
                   {**base, "kit": "steel", "tint": steel_tint, "s0": min(far, rings), "s1": max(far, rings)}], key=lambda r: r["s0"])


def slant(obj: bpy.types.Object, name: str, reach: float = 4.0) -> None:
    """Draws the near end of a side tunnel into the plane where the widened box ends, which is square to the main track."""
    track, data = leg(name)
    wall, main = data["wall_own_s"], main_line(leaves(name))
    away = np.sign(data["wall_s"] - data["points_s"])
    ahead, p0, square = track.frame(wall)[0], track.pos(wall), main.frame(data["wall_s"])[0]
    co = mesh_co(obj.data) + np.array(obj.location)
    along = (co - p0) @ ahead
    move = ((p0 - (co - along[:, None] * ahead)) @ square) / (ahead @ square) * np.clip(1 - np.abs(along) / reach, 0, 1)
    move = np.where(along * away > reach, 0.0, move)
    obj.data.vertices.foreach_set("co", (co + move[:, None] * ahead - np.array(obj.location)).ravel())
    obj.data.update()


class Fittings:
    """Boxes set along a main track at our s, joined with the side tunnel they belong to."""

    def __init__(self, kit: Kit, name: str) -> None:
        self.kit, self.name, self.main = kit, name, main_line(leaves(name))
        self.data = leg(name)[1]
        self.way = float(np.sign(self.data["wall_s"] - self.data["points_s"]))  # from the switch to the wall
        m = kit.materials
        if "green" not in m:
            m["green"] = flat_material("tunnel_green_signal", (0.1, 0.8, 0.35), 0.4, (0.05, 1.0, 0.4), 9.0)
            m["white_paint"] = flat_material("tunnel_white_paint", (0.66, 0.65, 0.61), 0.6, (1.0, 0.97, 0.9), 0.04)
            m["panel"] = flat_material("tunnel_white_panel", (0.62, 0.64, 0.66), 0.5, (0.95, 1.0, 1.0), 0.05)
        self.white = m["white_paint"]
        self.made: list[bpy.types.Object] = []

    def put(self, s: float, boxes: list[tuple], materials: list[bpy.types.Material]) -> None:
        part = box_part(self.kit, f"wye_{self.name}_{len(self.made)}", boxes, materials)
        if not part.uv_layers:
            part.uv_layers.new(name="UVMap")
        self.made.append(placed(self.kit, self.main, part.name, part, [s], s - 4.0, s + 4.0))
        part.use_fake_user = False

    def right(self, s: float) -> float:
        lo, hi = sorted((self.data["points_s"], self.data["wall_s"]))
        return float(right_wall(self.name, s)) if lo <= s <= hi else BOX_RIGHT


def nose(f: Fittings) -> None:
    """[CABCAM] (Red 286.0 s) The end of the dividing wall: a white pillar on a thick white foot, and a thin beam under the roof from wall
    to wall. Beside it the end of the side tunnel's walkway, and a sill where the lower floor under the switch ends."""
    s, w = f.data["wall_s"], -f.way  # w: from the wall toward the switch
    back = float(walk_setback(leg(f.name)[0], f.data["wall_own_s"]))  # as the side tunnel's own walkway on its curve
    inner = lateral(f.name, BOX_LEFT, s)
    walk = max(lateral(f.name, WALK_EDGE + back, at) for at in (s, s + w * 0.5))  # the side track comes nearer toward the switch
    along = lambda a, b: tuple(sorted((a * w, b * w)))  # noqa: E731
    f.put(s, [(*along(0.0, 0.55), inner - 0.02, BOX_RIGHT + 0.02, FLOOR - DIP_M, BOX_TOP, 0),
              (*along(-0.02, 1.3), inner - 0.12, BOX_RIGHT + 0.12, FLOOR - DIP_M, 0.42, 0),
              (*along(0.0, 0.12), walk, inner, FLOOR - DIP_M, WALK_TOP, 0),
              (*along(0.0, 0.12), f.right(s), WALK_EDGE, FLOOR - DIP_M - 0.05, FLOOR - 0.002, 0),
              (*along(0.25, 0.40), f.right(s - f.way * 0.4), BOX_LEFT, 4.08, 4.23, 0)], [f.white])


def blue_lamps(f: Fittings, s: float, walls: str) -> None:
    """[CABCAM] A blue tube high on the wall, on both sides at a switch."""
    for side in walls:
        l, w = (BOX_LEFT, -1) if side == "l" else (f.right(s), 1)
        near, far = l, l + w * 0.12
        f.put(s, [(-0.36, 0.36, min(near, far), max(near, far), 2.72, 2.92, 0),
                  (-0.32, 0.32, min(far, far + w * 0.03), max(far, far + w * 0.03), 2.77, 2.87, 1)],
              [f.kit.materials["housing"], f.kit.materials["blue"]])


def signal(f: Fittings, s: float, wall: str, toward: float, up: float = 2.2) -> None:
    """[CABCAM] A dark case with a green lamp, on the wall at the driver's right. toward: the way its lamp looks along our s."""
    l, w = (BOX_LEFT, -1) if wall == "l" else (f.right(s), 1)
    a, b = sorted((l, l + w * 0.34))
    c, d = sorted((l + w * 0.10, l + w * 0.26))
    face = sorted((toward * 0.12, toward * 0.13))
    f.put(s, [(-0.12, 0.12, a, b, up, up + 0.75, 0), (*face, c, d, up + 0.48, up + 0.64, 1), (*face, c, d, up + 0.12, up + 0.28, 0)],
          [f.kit.materials["housing"], f.kit.materials["green"]])


def switch_machine(f: Fittings) -> None:
    """The kit's switch machine (tunnel_parts.SWITCH_MACHINE) at the points, its rods under the rails. [GUESS] its side."""
    s = f.data["points_s"] + f.way * 3.5
    f.put(s, [(-0.7, 0.7, -2.15, -1.65, -0.44, -0.12, 0), (-0.65, 0.65, -2.12, -1.68, -0.12, -0.08, 1),
              *[(x - 0.02, x + 0.02, -1.65, 0.84, -0.27, -0.23, 1) for x in (-0.3, 0.3)]],
          [f.kit.materials["steel_dark"], f.kit.materials["services"]])


def panels(f: Fittings, places: list[float], material: str) -> None:
    """[CABCAM] Cabinet doors on the walkway's wall: white ones along the box, a yellow one by the wall. [GUESS] 0.9 by 1.5 m."""
    for s in places:
        f.put(s, [(-0.45, 0.45, BOX_LEFT - 0.10, BOX_LEFT, WALK_TOP + 0.35, WALK_TOP + 1.85, 0)], [f.kit.materials[material]])


def louvres(f: Fittings, s: float) -> None:
    """[CABCAM] (Red 292.5 to 292.75 s) A louvred opening over the walkway toward the third track's tunnel, black behind its slats.
    [GUESS] 3 m wide, and the opening is painted on the wall instead of cut into it, as nobody sees through the slats."""
    l, low, high = BOX_LEFT, WALK_TOP + 0.10, 3.0
    slats = np.arange(low + 0.12, high - 0.05, 0.15)
    f.put(s, [(-1.5, 1.5, l - 0.02, l, low, high, 0),
              *[(-1.5, 1.5, l - 0.09, l - 0.03, u, u + 0.035, 1) for u in slats],
              *[(x - 0.04, x + 0.04, l - 0.11, l, low, high, 1) for x in (-1.5, 0.0, 1.5)]],
          [f.kit.materials["steel_dark"], f.kit.materials["services"]])


def walkway_change(f: Fittings, tint: tuple) -> bpy.types.Object:
    """The southbound walkway changes sides at B's switch: a frame where the two square boxes, one turned round, meet."""
    s = f.data["points_s"]
    back = float(walk_setback(f.main, s))  # plate() moves the left walkway's edge by as much
    right = WALK_EDGE + back
    hole = [(WALK_EDGE, FLOOR), (WALK_EDGE, WALK_TOP), (-BOX_RIGHT, WALK_TOP), (-BOX_RIGHT, BOX_TOP), (BOX_RIGHT, BOX_TOP), (BOX_RIGHT, WALK_TOP),
            (-right, WALK_TOP), (-right, FLOOR)]
    edge = [(2.9, FLOOR - 0.2), (2.9, BOX_TOP + 0.1), (-2.9, BOX_TOP + 0.1), (-2.9, FLOOR - 0.2)]
    return plate(f.kit, f.main, s, [edge, hole], tinted(f.kit, f.kit.materials["portal"], tint))


def fit_out(f: Fittings, tint: tuple) -> None:
    """What stands at each switch and at its dividing wall."""
    points, wall, way = f.data["points_s"], f.data["wall_s"], f.way
    nose(f)
    switch_machine(f)
    blue_lamps(f, points - way * 1.0, "lr")
    blue_lamps(f, wall - way * 3.0, "l")
    if f.name == "a":
        signal(f, points - 10.0, "r", -1.0)
        panels(f, [points - 18.0, points - 6.0, points + 8.0, points + 22.0, points + 34.0], "panel")
        panels(f, [wall - 5.0], "sign_yellow")
    if f.name == "b":
        f.made.append(walkway_change(f, tint))
    if f.name == "c":
        signal(f, points + 3.0, "r", -1.0, up=0.45)
        louvres(f, points + 5.5)
        louvres(f, points + 10.5)
    if f.name == "d":
        signal(f, points + 5.0, "l", 1.0)
        louvres(f, points + 12.0)
        panels(f, [points - 8.0, points - 20.0], "panel")


def build_legs(kit: Kit, build_all: Callable, box: dict, steel_tint: tuple, name: str) -> list[bpy.types.Object]:
    """One object for each side tunnel with everything at its switch. `box` is a row of ours for its tint and source."""
    out = []
    for leg_name in LEG_BOX_M:
        track, data = leg(leg_name)
        own, s_main = np.array(data["points"])[:, 0], np.array(data["points"])[:, 4]
        to_main = lambda q, own=own, s_main=s_main: np.interp(q, own, s_main)  # noqa: E731
        chunks = build_all(kit, track, leg_rows(leg_name, box, steel_tint), f"{name}_{leg_name}", to_main)
        assert len(chunks) == 1, f"side tunnel {leg_name} came in {len(chunks)} pieces"
        slant(chunks[0], leg_name)
        away = data["wall_s"] > data["points_s"]
        end = float(track.s[-1]) - 0.05 if away else 0.05
        dark = tinted(kit, kit.materials["portal"], tuple(c * DEAD_END_TINT for c in steel_tint))
        fittings = Fittings(kit, leg_name)
        fit_out(fittings, box["tint"])
        whole = join([chunks[0], plate(kit, track, end, [opening("steel")], dark), *fittings.made], chunks[0].name)
        whole["s0"], whole["s1"] = float(min(s_main.min(), data["points_s"] - 20.0)), float(max(s_main.max(), data["points_s"] + 20.0))
        out.append(whole)
    return out
