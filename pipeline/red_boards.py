"""Puts BART's red train board (blender/led_case.py), with its PLATFORM number, in place of the plain boxes in a finished
station model.

    red_boards.py MODEL.glb ... [--write] [--out FOLDER]

Many station builders still hang a flat box on two thin rods (station_open.led_board and its like). This finds each lit face,
takes out the box, the rods and any label round it, and puts in the shared board from data/stations/led_case.glb
(blender/build_led_case.py): the same middle and foot, on two square posts up to the first surface over them. A board that would go through
a sign or a loudspeaker beside the old, thinner box steps clear of it along the platform. A model whose boards
have the case already is left alone, so it can run again after every export. Without --write or --out it only lists.

The numbers are BART's: platform_code in its GTFS feed (data/gtfs), which says which way each platform's trains go. The first photo
that shows the case with its number at each kind of station: Embarcadero, October 2017; Ashby, November 2026; West Oakland, December
2017; 12th Street, July 2017 (data/reference/stations)."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import NamedTuple

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hang_boards import LED, board_boxes, pieces  # noqa: E402
from lay_signs import Glb  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "data" / "stations" / "led_case.glb"
APART = 10.0  # build_led_case.py: board n stands at x = 10 n
HIGH, HANG = 0.594, 0.10  # led_case.py
CLAMP_AT, POST_HALF = 0.27 * 1.68, 0.03
REACH = 0.60  # how far past its lit faces, along its length, a box may go
DEEP = 0.25  # and to either side of its middle
LONGEST_ROD = 5.0
OVER = 1.5  # a surface this far over the old rods' ends still holds the posts
SHORT = 0.005  # of the surface above a post, more than the 2 mm a model rounds to out here
WIDE, HALF_DEEP = 1.70, 0.18  # led_case.py, with a little air to either side
STEPS = sorted((k * 0.05 for k in range(-16, 17)), key=abs)  # how far a board may step along the platform
OTHER_FLOOR = 4.0  # boards this much lower hang over the lower platform
# station model: the platforms' numbers in the order their boards hang, from right to left of the Richmond-bound track
OAKLAND = {"upper": (1, 3), "lower": (2,)}
NUMBERS = {
    "civic_center": (2, 1), "embarcadero": (2, 1), "powell": (2, 1), "montgomery": (2, 1), "west_oakland": (2, 1),
    "red_12th_street_oakland_city_center": OAKLAND, "red_19th_street_oakland": OAKLAND, "red_macarthur": (1, 3, 4, 2),
    "red_ashby": (1, 2), "red_el_cerrito_plaza": (1, 2), "red_el_cerrito_del_norte": (1, 2), "red_richmond": (1, 2),
    "red_san_francisco_international_airport": (1, 2, 4),  # build_station_sfo.py: the outer right one, ours, and Platform 4 over the left island
}


class Board(NamedTuple):
    middle: np.ndarray  # x and z
    along: np.ndarray  # the unit vector of its length, in plan
    foot: float
    ceiling: float  # where its rods end
    posts: tuple[float, ...]  # where its two posts end
    old: np.ndarray  # the triangles that go
    lit: np.ndarray  # its lit faces' triangles
    number: int


class Tris(NamedTuple):
    corners: np.ndarray  # (n, 3, 3) in the world
    part: np.ndarray
    row: np.ndarray


def triangles(glb: Glb, parts: list, wanted) -> Tris:
    out = []
    for i, p in enumerate(parts):
        if wanted(p.material):
            pos = glb.read(p.primitive["attributes"]["POSITION"]).astype(float) @ p.place[:3, :3].T + p.place[:3, 3]
            t = pos[p.triangles.astype(int)]
            out.append((t, np.full(len(t), i), np.arange(len(t))))
    return Tris(*(np.concatenate(x) for x in zip(*out)))


def left_of_track(points: np.ndarray, station: str) -> np.ndarray:
    """How far left of the Richmond-bound track each (x, z) lies. SFO's stub runs along z, its left toward +x."""
    if station == "red_san_francisco_international_airport":
        return points[:, 0] * 3.0  # its boards lie along the stub too, about 3 m apart across it for each metre of x
    best, left = np.full(len(points), np.inf), np.zeros(len(points))
    for name in ("centerline.json", "centerline_red.json"):
        pts = np.array(json.loads((ROOT / "assets" / "sf" / name).read_text())["points"], float)[:, 1:3]
        ahead = np.gradient(pts, axis=0)
        for i, (x, z) in enumerate(points):
            d = np.array([x, -z]) - pts
            k = int(np.argmin((d ** 2).sum(1)))
            if (far := float(np.hypot(*d[k]))) < best[i]:
                best[i], left[i] = far, float(ahead[k, 0] * d[k, 1] - ahead[k, 1] * d[k, 0]) / float(np.hypot(*ahead[k]))
    return left


def number_them(middles: np.ndarray, heights: np.ndarray, station: str) -> list[int]:
    rule, out = NUMBERS[station], [0] * len(middles)
    left = left_of_track(middles, station)
    floors = {"upper": heights > heights.max() - OTHER_FLOOR, "lower": heights <= heights.max() - OTHER_FLOOR} if isinstance(rule, dict) else {"": heights > -np.inf}
    for floor, here in floors.items():
        numbers, idx = rule[floor] if floor else rule, np.flatnonzero(here)
        idx = idx[np.argsort(left[idx])]
        group = np.concatenate([[0], np.cumsum(np.diff(left[idx]) > 1.5)])
        assert group[-1] + 1 == len(numbers), (station, floor, np.round(left[idx], 1), numbers)
        for i, g in zip(idx, group):
            out[i] = numbers[g]
    return out


def straight(plan: np.ndarray, guess: np.ndarray) -> np.ndarray:
    """The direction of a box's long sides: of the edges between its corners in plan, the one that has another corner's edge at a
    right angle to it (the longest edge of all may be the top's diagonal)."""
    c = np.unique(np.round(plan, 3), axis=0)
    d = c - c[np.argmin(c @ guess)]
    near = d[np.argsort(np.abs(d @ guess))]
    long = [v for v in near if np.hypot(*v) > 1.0]
    square = [v / np.hypot(*v) for v in long if any(0.05 < np.hypot(*w) < 0.4 and abs(w @ v) < 0.01 * np.hypot(*w) * np.hypot(*v) for w in d)]
    assert square, ("not a box in plan", c)
    return square[0] * (1 if square[0] @ guess > 0 else -1)


def part_inside(tri: np.ndarray, half: np.ndarray) -> list[np.ndarray]:
    """The corners of what a triangle (3, 3) has inside the box from -half to half: it is cut to the box one side at a time."""
    poly = list(tri)
    for k in range(3):
        for sign in (1, -1):
            kept = []
            for p, q in zip(poly, poly[1:] + poly[:1]):
                a, b = half[k] - sign * p[k], half[k] - sign * q[k]
                if a > 0:
                    kept.append(p)
                if a * b < 0:
                    kept.append(p + (q - p) * a / (a - b))
            poly = kept
            if not poly:
                return []
    return poly


def inside(corners: np.ndarray, middle: np.ndarray, along: np.ndarray, half: np.ndarray) -> list[np.ndarray]:
    """The corners of all that triangles have inside a box round `middle` (x, y, z), from its middle: along it, up, across it."""
    q = corners - middle
    local = np.stack([q[..., 0] * along[0] + q[..., 2] * along[1], q[..., 1], q[..., 0] * along[1] - q[..., 2] * along[0]], -1)
    near = np.flatnonzero(np.all(local.max(1) > -half, 1) & np.all(local.min(1) < half, 1))
    return [p for i in near for p in part_inside(local[i], half)]


def step_clear(middle: np.ndarray, along: np.ndarray, foot: float, others: np.ndarray) -> np.ndarray:
    """The middle of the nearest place along the platform where the case goes through nothing."""
    across, half = np.array([along[1], -along[0]]), np.array([WIDE / 2, HIGH / 2 + 0.02, HALF_DEEP])
    for step in STEPS:
        x, z = middle + step * across
        if not inside(others, np.array([x, foot + HIGH / 2, z]), along, half):
            return np.array([x, z])
    raise AssertionError(("no clear place for the board at", middle.round(1), foot))


def first_over(at: np.ndarray, along: np.ndarray, low: float, ceiling: float, others: np.ndarray) -> float:
    """The height of the lowest surface over a post's foot at `at`, or where the old rods ended when nothing is near."""
    high = ceiling + OVER
    found = inside(others, np.array([at[0], (low + high) / 2, at[1]]), along, np.array([POST_HALF, (high - low) / 2, POST_HALF]))
    return min((p[1] for p in found), default=ceiling + SHORT - (low + high) / 2) + (low + high) / 2 - SHORT


def find(led: Tris, rest: Tris, station: str, way_signs: list[int]) -> list[Board]:
    """Every old board. way_signs: the parts that belong to green way signs, which stay even where one hangs against a board."""
    boxes = board_boxes(led.corners)
    low, high, found = rest.corners.min(1), rest.corners.max(1), []
    for a, b in boxes:
        lit = np.flatnonzero(np.all((led.corners >= a - 1e-6) & (led.corners <= b + 1e-6), axis=(1, 2)))
        flat = led.corners[lit].reshape(-1, 3)[:, [0, 2]]
        middle = (flat.min(0) + flat.max(0)) / 2
        along = np.linalg.svd(flat - middle, full_matrices=False)[2][0]
        across = np.array([along[1], -along[0]])
        half = np.abs((flat - middle) @ along).max()
        near = np.flatnonzero(np.all(high >= a - (1.2, 0.5, 1.2), 1) & np.all(low <= b + (1.2, LONGEST_ROD, 1.2), 1))
        lab = pieces(rest.corners[near])
        case, inside = None, {}
        for k in range(lab.max() + 1):
            c = rest.corners[near][lab == k].reshape(-1, 3)
            q = c[:, [0, 2]] - middle
            x, d = q @ along, q @ across
            inside[k] = (x.min(), x.max(), np.abs(d).max(), c[:, 1].min(), c[:, 1].max(), np.ptp(x), np.ptp(d))
            if np.abs(x).max() < half + REACH and np.abs(d).max() < DEEP and c[:, 1].min() < a[1] and c[:, 1].max() > b[1] and np.ptp(x) > 1.0:
                assert case is None, (station, "two cases round one board")
                case = k
        assert case is not None, (station, "no case round the board at", np.round((a + b) / 2, 1))
        x0, x1, deep, foot, top, *_ = inside[case]
        rods = [k for k, (p, q, d, lo, hi, w, t) in inside.items() if w < 0.06 and t < 0.06 and d < DEEP and x0 < p and q < x1 and abs(lo - top) < 0.03 and hi > top + 0.04]
        print_on = [k for k, (p, q, d, lo, hi, *_) in inside.items() if p > x0 - 0.01 and q < x1 + 0.01 and d < deep + 0.03 and lo > foot - 0.01 and hi < top + 0.01 and rest.part[near[lab == k][0]] not in way_signs]
        ceiling = max((inside[k][4] for k in rods), default=top)
        body = rest.corners[near][lab == case]
        edge = max(((q - p)[[0, 2]] for t in body for p, q in zip(t, np.roll(t, 1, 0)) if abs(q[1] - p[1]) < 1e-3), key=lambda e: float(np.hypot(*e)) if abs(e @ along) > 0.99 * np.hypot(*e) else 0.0)
        plan = body.reshape(-1, 3)[:, [0, 2]]
        middle, along = (plan.min(0) + plan.max(0)) / 2, straight(plan, edge / np.hypot(*edge))
        old = near[np.isin(lab, [case, *rods, *print_on])]
        others = np.delete(rest.corners, old, axis=0)
        middle = step_clear(middle, along, foot, others)
        ends = tuple(first_over(middle + w * along, along, foot + HIGH, ceiling, others) for w in (-CLAMP_AT, CLAMP_AT))
        found.append(Board(middle, along, foot, ceiling, ends, old, lit, 0))
    numbers = number_them(np.array([f.middle for f in found]), np.array([f.foot for f in found]), station)
    return [f._replace(number=n) for f, n in zip(found, numbers)]


def template() -> dict[int, list[tuple[dict, np.ndarray, np.ndarray]]]:
    """For each number the shared board's parts: (material, corners (n, 3, 3), normals), the board's middle at x = 0."""
    glb = Glb(TEMPLATE)
    out: dict[int, list] = {}
    for p in glb.parts():
        a, tri = p.primitive["attributes"], p.triangles.astype(int)
        pos = (glb.read(a["POSITION"]).astype(float) @ p.place[:3, :3].T + p.place[:3, 3])[tri]
        nrm = (glb.read(a["NORMAL"]).astype(float) @ p.place[:3, :3].T)[tri]
        n = round(float(pos[..., 0].mean()) / APART)
        out.setdefault(n, []).append((glb.json["materials"][p.primitive["material"]], pos - (APART * n, 0, 0), nrm))
    return out


def post(at: float, high: float) -> tuple[np.ndarray, np.ndarray]:
    """The four sides of a square post from 0 up, at z = at."""
    pos, nrm, h = [], [], POST_HALF
    for k in range(4):
        c, s = round(math.cos(k * math.pi / 2)), round(math.sin(k * math.pi / 2))
        turn = lambda x, y, z: (c * x + s * z, y, at - s * x + c * z)  # noqa: B023, E731
        a, b, d, e = turn(h, 0, h), turn(h, 0, -h), turn(h, high, -h), turn(h, high, h)
        pos += [(a, b, d), (a, d, e)]
        nrm += [((c, 0, -s),) * 3] * 2
    return np.array(pos, float), np.array(nrm, float)


def put_in(b: Board, shared: dict, clamp: dict) -> list[tuple[dict, np.ndarray, np.ndarray]]:
    top = min(b.foot + HIGH + HANG, max(min(b.posts), b.foot + 0.5))  # the foot stays where it was, unless the ceiling is too low
    parts = list(shared[b.number])
    parts += [(clamp, *post(w, end - top)) for w, end in zip((-CLAMP_AT, CLAMP_AT), b.posts) if end > top + 0.02]
    dx, dz = b.along
    turn = np.array([[dz, 0.0, dx], [0.0, 1.0, 0.0], [-dx, 0.0, dz]])  # the board's x across it, its z along it
    return [(m, pos @ turn.T + (b.middle[0], top, b.middle[1]), nrm @ turn.T) for m, pos, nrm in parts]


def keep_rows(glb: Glb, part, rows: np.ndarray) -> None:
    """Takes the triangles in rows out of a primitive."""
    tri = np.delete(part.triangles, np.unique(rows), axis=0)
    tri = tri if len(tri) else np.zeros((1, 3), part.triangles.dtype)  # one with no area, so that the primitive stays valid
    part.primitive["indices"] = glb.add(part.primitive["indices"], np.ascontiguousarray(tri.reshape(-1, 1)), 34963)


def add_part(glb: Glb, like, material: int, pos: np.ndarray, nrm: np.ndarray) -> None:
    """A new primitive beside `like`, in the same mesh, with the attributes that one has."""
    inv, a = np.linalg.inv(like.place), like.primitive["attributes"]
    p, n = pos.reshape(-1, 3), nrm.reshape(-1, 3)
    data = {"POSITION": p @ inv[:3, :3].T + inv[:3, 3], "NORMAL": n @ inv[:3, :3].T}
    for name in a:
        if name not in data:
            width = glb.read(a[name]).shape[1]
            data[name] = np.ones((len(p), width)) if name.startswith("COLOR") else np.zeros((len(p), width))
    attributes = {}
    for name, d in data.items():
        old = glb.json["accessors"][a[name]]
        d = np.ascontiguousarray(d.astype(np.float32))
        attributes[name] = i = glb.add(a[name], d, 34962)
        glb.json["accessors"][i].pop("normalized", None)
        assert old["componentType"] == 5126 or name.startswith("COLOR"), (name, old)
    index = glb.add(like.primitive["indices"], np.arange(len(p), dtype=np.uint32).reshape(-1, 1), 34963)
    for m in glb.json["meshes"]:
        if any(q is like.primitive for q in m["primitives"]):
            m["primitives"].append({"attributes": attributes, "indices": index, "material": material})
            return
    raise AssertionError("the primitive's mesh")


def swap(path: Path, out: Path | None) -> int:
    station = path.name.split(".")[0]
    glb = Glb(path)
    names = [m["name"] for m in glb.json["materials"]]
    if station not in NUMBERS or any(n.startswith("stn_led_case") for n in names):
        return 0
    parts = glb.parts()
    led, rest = triangles(glb, parts, LED.match), triangles(glb, parts, lambda n: not LED.match(n))
    boards = find(led, rest, station, [i for i, p in enumerate(parts) if p.material.startswith("stn_way_")])
    for b in boards:
        print(f"  {station}: platform {b.number} at {b.middle.round(1)}, foot {b.foot:.2f}, rods end {b.ceiling - b.foot:.2f} over it, posts {' and '.join(f'{e - b.foot:.2f}' for e in b.posts)}, {len(b.old)} triangles out")
    if out is None:
        return len(boards)
    shared = template()
    clamp = next(m for m, *_ in shared[1] if m["name"].startswith("stn_led_clamp"))
    made: dict[str, int] = {}
    fresh: dict[tuple, list] = {}
    for b in boards:
        home = parts[led.part[b.lit[0]]]
        for m, pos, nrm in put_in(b, shared, clamp):
            if LED.match(m["name"]):
                index = home.primitive["material"]
            elif m["name"] not in made:
                index = made[m["name"]] = len(glb.json["materials"])
                glb.json["materials"].append(dict(m))
            else:
                index = made[m["name"]]
            fresh.setdefault((led.part[b.lit[0]], index), []).append((pos, nrm))
    for t, rows in ((led, np.concatenate([b.lit for b in boards])), (rest, np.concatenate([b.old for b in boards]))):
        for i in np.unique(t.part[rows]):
            keep_rows(glb, parts[i], t.row[rows[t.part[rows] == i]])
    for (i, material), v in fresh.items():
        add_part(glb, parts[i], material, np.concatenate([p for p, _ in v]), np.concatenate([n for _, n in v]))
    glb.write(out)
    return len(boards)


def main() -> None:
    args = sys.argv[1:]
    folder = Path(args[args.index("--out") + 1]) if "--out" in args else None
    for a in args:
        if a.endswith(".glb"):
            path = Path(a)
            n = swap(path, folder / path.name if folder else path if "--write" in args else None)
            print(f"{path.stem}: {n} boards {'now have the shared case' if folder or '--write' in args else 'without the shared case'}")


if __name__ == "__main__":
    main()
