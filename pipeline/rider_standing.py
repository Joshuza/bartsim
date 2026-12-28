"""Where riders stand in a Fleet of the Future car when every seat is taken, for sim/src/riders.js.

From the car's floor plan (blender/fotf_saloon_plan.py, read off BART's own plan of both cars), in the order a car
fills up: round the three-way pole at each outer doorway, under the two strap bars at the middle doorway, in the
bicycle and wheelchair spaces ("The bike area will accommodate more standing passengers, luggage, and strollers when
not used by bikes", https://www.bart.gov/about/projects/cars/new-features), down the aisle between the rows, and last
at the plain ends. Every place is checked against the seats the car model really has.

Reads  assets/train/fotf_d_car.glb and fotf_e_car.glb: only the seats on their "saloon" node (extras "riders",
       written by blender/fotf_saloon_seats.py rider_places: x, height, z, turn of each seat; z is minus the plan's y,
       turn 0 faces +z, the car's front)
Writes assets/people/standing.json: {cars: {seat count: {places: [x, height, z, turn, ...], holds: ['pole', 'up' or ''],
       grips: [[x, height or null, z] or [] for each]}}},
       in that frame and fill order; holds: what each one's right hand holds (blender/build_riders.py HOLDS).
       A car is known by its seat count (43 in the D car, 52 in the E car), which riders.js reads off the same node.

Run from the repo root with plain Python 3:  python3 pipeline/rider_standing.py
"""
from __future__ import annotations

import json
import math
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "blender"))
from fotf_layout import DOOR_PITCH_D, DOOR_PITCH_E, FLOOR_Z, LENGTH_OVER_COUPLERS  # noqa: E402
from fotf_saloon_plan import BACK_GAP, END_ROWS, RAIL_X, RAIL_Z, plan, wall  # noqa: E402

OUT = ROOT / "assets" / "people" / "standing.json"
# The doors of each car, front to rear, as blender/build_fotf_car.py and build_fotf_e_car.py place them (those need Blender).
CARS = {
    "fotf_d_car.glb": (tuple(5.24 + k * DOOR_PITCH_D for k in range(3)), True),
    "fotf_e_car.glb": (tuple(LENGTH_OVER_COUPLERS / 2 + k * DOOR_PITCH_E for k in (-1, 0, 1)), False),
}
BAR_FROM_DOOR = 0.45  # the strap bars across the middle doorway, as blender/fotf_saloon_seats.py
POLE_TUBES_X = (-0.085, 0.0, 0.085)  # the three-way pole's tubes at chest height (blender/fotf_saloon_walls.py build_pole)
POLE_ROUND_M = 0.42  # riders round a three-way pole stand about this far from it, a hand on it
BAR_GRIP_X = 0.26  # where the two riders at a strap bar hold it, either side of the car's middle
RAIL_HEIGHT = RAIL_Z - FLOOR_Z  # the overhead rails and the strap bars over the floor
# Where a rider's right hand holds on, from between their feet: (to their right, ahead). The rider is placed so that
# this is on a tube of the pole, the strap bar or the overhead rail; blender/build_riders.py HOLDS puts the wrist a
# few centimetres short of it, the hand round the tube. Before, the hand was 10 cm off the pole, and the bar
# riders stood under a strap with the bar ahead of them.
GRIPS = {"pole": (0.08, 0.41), "up": (0.31, 0.05)}
AISLE_X = 0.12  # standers in the aisle keep a little to one side or the other
SPACE_ALONG_M = 0.25  # two stand in a bicycle or wheelchair space, this far either side of its middle
FOOT_M = 0.12  # half a standing rider's footprint
SEAT_REACH_M = 0.6  # a seated rider's knees and feet reach this far ahead of the foot of the seat's back
SEAT_HALF_M = 0.23  # half a seat's width (SEAT_W 0.46 in blender/fotf_saloon_seats.py)
APART_M = 0.5  # between two standers' middles


def seats_of(glb: Path) -> list[float]:
    """The saloon's seat row from a .glb's JSON chunk."""
    data = glb.read_bytes()
    size = struct.unpack("<I", data[12:16])[0]
    nodes = json.loads(data[20:20 + size])["nodes"]
    return next(n["extras"]["riders"] for n in nodes if n.get("name") == "saloon")


def facing(x: float, y: float, to_x: float, to_y: float) -> float:
    """The turn of someone at (x, y) in the plan looking at (to_x, to_y)."""
    return math.atan2(to_x - x, -(to_y - y))


def along(y: float, toward: float) -> float:
    """The turn of someone at y facing along the car toward y = toward."""
    return 0.0 if toward < y else math.pi


def rail_side(x: float) -> float:
    """The turn, along the car, of someone in the aisle who holds the nearer overhead rail with their right hand. A
    rider's right is minus x facing forward (turn 0), so on the car's left (x > 0) they face the rear."""
    return math.pi if x > 0 else 0.0


def ahead_of(turn: float) -> tuple[float, float]:
    """In the plan (x left, y toward the rear): the way someone with this turn faces, and their right."""
    return (math.sin(turn), -math.cos(turn)), (-math.cos(turn), -math.sin(turn))


def holding(grip: tuple[float, float], turn: float, hold: str) -> tuple[float, float]:
    """Where someone facing `turn` stands for their right hand to hold at `grip` (GRIPS)."""
    (fx, fy), (rx, ry) = ahead_of(turn)
    right, ahead = GRIPS[hold]
    return grip[0] - ahead * fx - right * rx, grip[1] - ahead * fy - right * ry


def grip_of(x: float, y: float, turn: float, hold: str) -> tuple[float, float] | None:
    """Where the right hand of someone at (x, y) facing `turn` holds on, or None for hands free."""
    if not hold:
        return None
    (fx, fy), (rx, ry) = ahead_of(turn)
    right, ahead = GRIPS[hold]
    return x + ahead * fx + right * rx, y + ahead * fy + right * ry


def places(doors: tuple[float, ...], cab: bool) -> list[tuple[float, float, float, str]]:
    """(x, y, turn, what the right hand holds) in the plan's frame (x left, y toward the rear), in the order a car fills
    up. The holds are blender/build_riders.py HOLDS: pole, up (a strap or the overhead rail), or '' (hands free)."""
    p = plan(doors, cab)
    diagonal = POLE_ROUND_M * math.sqrt(0.5)
    out = []
    for door in (doors[0], doors[-1]):  # round the three-way poles, facing them, a hand on the nearer outer tube
        for x, dy in ((1, -1), (-1, 1), (-1, -1), (1, 1)):
            tube = (x * POLE_TUBES_X[-1], door)
            turn = facing(x * diagonal, door + dy * diagonal, *tube)
            out.append((*holding(tube, turn, "pole"), turn, "pole"))
    middle = doors[len(doors) // 2]
    for bar in (middle - BAR_FROM_DOOR, middle + BAR_FROM_DOOR):  # by a strap bar, facing across the car, the bar on their right
        turn = -math.pi / 2 if bar < middle else math.pi / 2  # their back to the doorway's side of the bar
        out += [(*holding((x, bar), turn, "up"), turn, "up") for x in (-BAR_GRIP_X, BAR_GRIP_X)]
    for y, side in p.bike + p.wheelchair:  # in the open spaces by the wall, facing the aisle
        x = side * (wall(1.2) - 0.3)
        out += [(x, y + d, -side * math.pi / 2, "") for d in (-SPACE_ALONG_M, SPACE_ALONG_M)]
    for a, b in zip(doors[:-1], doors[1:]):  # down the aisle between two doors, a hand on the rail
        between = (a + b) / 2
        for d, x in ((0.45, AISLE_X), (-0.45, -AISLE_X), (1.15, -AISLE_X), (-1.15, AISLE_X)):
            out.append((x, between + d, rail_side(x), "up"))
    for door, end in [(doors[-1], 1)] + ([] if cab else [(doors[0], -1)]):  # the aisle at a plain end, the same
        for back, x in zip(END_ROWS[1:], (AISLE_X, -AISLE_X)):
            out.append((x, door + end * (back - BACK_GAP), rail_side(x), "up"))
    return out


def clear_of_seats(x: float, z: float, seats: list[float]) -> bool:
    """Whether a stander's feet at (x, z) in the game frame keep out of every seated rider's room."""
    for i in range(0, len(seats), 4):
        sx, sz, turn = seats[i], seats[i + 2], seats[i + 3]
        ahead_x, ahead_z = math.sin(turn), math.cos(turn)
        dx, dz = x - sx, z - sz
        ahead = dx * ahead_x + dz * ahead_z
        across = abs(dx * ahead_z - dz * ahead_x)
        gap = math.hypot(max(-ahead, ahead - SEAT_REACH_M, 0.0), max(across - SEAT_HALF_M, 0.0))
        if gap < FOOT_M:
            return False
    return True


def stand_row(name: str, doors: tuple[float, ...], cab: bool, seats: list[float]) -> dict:
    """The car's standing places as one row of numbers, each checked against the seats, the wall and the others, and
    what each one's right hand holds."""
    row: list[float] = []
    holds = []
    grips = []
    bars = (doors[len(doors) // 2] - BAR_FROM_DOOR, doors[len(doors) // 2] + BAR_FROM_DOOR)
    for x, y, turn, hold in places(doors, cab):
        holds.append(hold)
        grip = grip_of(x, y, turn, hold)
        if grip:
            gx, gy = grip
            on_pole = hold == "pole" and min(abs(gx - t) for t in POLE_TUBES_X) < 0.01 and any(abs(gy - d) < 0.01 for d in doors)
            on_rail = hold == "up" and (abs(abs(gx) - RAIL_X) < 0.01 or (min(abs(gy - b) for b in bars) < 0.01 and abs(gx) < RAIL_X))
            assert on_pole or on_rail, f"{name}: a {hold} rider at x {x:.2f}, y {y:.2f} holds nothing at {gx:.2f}, {gy:.2f}"
        # the grip in the game frame: x, height (None for the pole, which is upright), z
        grips.append([round(grip[0], 3), None if hold == "pole" else round(FLOOR_Z + RAIL_HEIGHT, 3), round(-grip[1], 3)] if grip else [])
        z = -y
        assert clear_of_seats(x, z, seats), f"{name}: a stander at x {x:.2f}, y {y:.2f} is in a seat"
        assert abs(x) < wall(1.2) - FOOT_M, f"{name}: a stander at x {x:.2f} is in the wall"
        assert all(math.hypot(x - row[i], z - row[i + 2]) >= APART_M for i in range(0, len(row), 4)), f"{name}: two standers at y {y:.2f}"
        row += [round(x, 3), FLOOR_Z, round(z, 3), round(turn, 4)]
    return {"places": row, "holds": holds, "grips": grips}


def main() -> None:
    cars = {}
    for name, (doors, cab) in CARS.items():
        seats = seats_of(ROOT / "assets" / "train" / name)
        key = str(len(seats) // 4)
        assert key not in cars, f"{name}: two cars with {key} seats, riders.js could not tell them apart"
        cars[key] = stand_row(name, doors, cab, seats)
        print(f"{name}: {key} seats, {len(cars[key]['holds'])} standing places")
    OUT.write_text(json.dumps({"source": "pipeline/rider_standing.py, from blender/fotf_saloon_plan.py and the car models' seats", "cars": cars}, separators=(",", ":")))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
