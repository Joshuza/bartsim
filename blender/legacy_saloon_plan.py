"""Where everything stands in the saloon of BART's legacy A, B and C cars as they were from 2015 to 2023: the seats, the open
spaces, the poles, the lamps, and where riders sit and stand. Numbers only, no Blender objects.

Imported by the other legacy_saloon*.py files and pipeline/legacy_rider_standing.py. Frame: x = the car's left, y = toward the
rear, z = up, metres (legacy_layout.py).

WHAT WAS IN THE CARS, AND WHEN
  Vinyl seats replaced wool from March 2012 (bart.gov/news/articles/2012/news20120403) to 30 December 2014
  (bart.gov/node/19966). The last carpeted car left service in June 2015; A and B cars got sheet vinyl
  (masstransitmag.com, 11 August 2015; Wikipedia, "Bay Area Rapid Transit rolling stock": grey or blue).
  60 seats in an A and in a B car, aisle 30 in (bart.gov/about/history/cars). [B] Seats about 21 in wide, 34 in apart,
  four groups that face each other (BARTchives, quoted in data/legacy/REFERENCES.md).

THE PLAN [PHOTO] flickr_51443900896 (SFO, 2021), commons_49273470 (SFO, 2016), commons_4415884 (car 1807), commons_55080505
  At every doorway one side has a pair of seats against the wall and the other an open space; across the car it is the other
  way round. Between the doors the rows stand back to back near the middle, each facing the door it is nearest to: four
  behind the pair, three toward the open space, where a fourth was taken out. Beyond a door one row faces the car's end and
  two face it. 8 + 28 + 24 = 60 seats, the published number.
  [SCAN] the line scan of car 1272 looks through its windows: grab handles 2.67 to 2.84 and 4.38 to 4.43 m from a doorway's
  middle between the doors and 3.74 to 3.81 m beyond them, poles only at 4.34 to 4.51 m and 3.75 m, seat backs up to 0.94 m
  over the floor (data/legacy/REFERENCES.md, section 13). A handle stands 0.13 m behind the foot of its seat's back.
  From photos, so good to about 10 cm: the other distances along the car. Not every car was the same in the end: some had single
  seats beside the bicycle space (flickr_51443900896).
  The C car has its cab in the way and 56 seats. Its rows beyond the doors all face the middle of the car, three at the rear
  [PHOTO] Interior_of_BART_C_train (car 2514, 2015); two at the cab, which is what makes 56.
"""
from __future__ import annotations

import math
from typing import NamedTuple

import numpy as np

from legacy_layout import (C_BODY, C_CAB_BACK, C_DOORS, CAB_WALL, CAB_WALL_A, CEILING_Z, DOOR_CENTRES_A, DOOR_CENTRES_B, DOOR_HALF, END_WALL_FRONT_B, END_WALL_REAR_A,
                           END_WALL_REAR_B, FLOOR_Z, inner_half)

SLOTS = ["saloon_lit", "saloon_glow_led", "saloon_steel", "saloon_signs"]  # the materials of the parts built once
LIT, LED, STEEL, SIGNS = range(4)

SEAT_W, SEAT_H = 0.515, 0.46  # one place on a double seat; top of its cushion over the floor
SEAT_WALL = 1.43  # |x| of the window end of a row's cushions
SEAT_AISLE = SEAT_WALL - 2 * SEAT_W  # and of the aisle end: with its side panel the aisle is 0.73 m, 29 in
BACK_DEEP = 0.21  # how far the top of a seat's back reaches behind the foot of it
KNEES = 0.52  # and its cushion ahead of it
PAIR_FROM_DOOR = 1.34  # the middle of the pair against the wall
FIRST_ROW, ROW_PITCH = 2.52, 34 * 0.0254  # from a door's middle to the foot of the first back; from row to row [B] below
OUTWARD_ROW = 2.12  # beyond a door: the row that faces the car's end
INWARD_ROW = 3.64  # and the first of the two that face it [SCAN]; the other is a pitch further, or as far as the end wall lets it
SPACE_FROM_DOOR = 1.40  # the middle of an open space by the wall

RAIL_X, RAIL_Z = 0.43, 2.90  # the two overhead rails
SLEEVE_HALF = 0.66  # the orange sleeves on them at each doorway
VESTIBULE = 1.02  # within this of a door's middle the lamps lie along the car, elsewhere across it
CEILING = ((0.0, CEILING_Z), (0.45, CEILING_Z - 0.006), (0.80, CEILING_Z - 0.024), (1.08, CEILING_Z - 0.048), (1.20, CEILING_Z - 0.068),
           (1.27, CEILING_Z - 0.088), (1.30, CEILING_Z - 0.110))  # the shallow arch, and the small cove over the windows


def wall(z: float) -> float:
    """Half width of the lining at height z."""
    return float(inner_half(z))


def ceiling(x: float) -> float:
    xs, zs = zip(*CEILING)
    return float(np.interp(abs(x), xs, zs))


class Row(NamedTuple):
    """Two seats across the car: the foot of their backs, which way they face (+1: the rear), their side."""
    back: float
    facing: int
    side: int


class Plan(NamedTuple):
    rows: list[Row]
    pairs: list[tuple[float, int]]  # against the wall: their middle, their side
    spaces: list[tuple[float, int, str]]  # the open spaces: their middle, their side, "wheelchair" or "bike"
    poles: list[tuple[float, int]]  # from a row's aisle corner up to the rail

    def seats(self) -> int:
        return 2 * (len(self.rows) + len(self.pairs))


def pair_way(side: int) -> int:
    """Which way along the car the pair is from a doorway on this side (+1: the rear); the open space is the other way.
    Looking along the car either way, the pair on the reader's right comes before the doorway and the open space after it [PHOTO]
    commons_49273470, flickr_51443900896."""
    return -side


def plan(doors: tuple[float, float], y0: float, y1: float, all_inward: bool = False) -> Plan:
    """Everything between the end walls y0 and y1. all_inward: every row beyond a door faces mid-car, as on the C car."""
    out = Plan([], [], [], [])
    for s in (1, -1):
        way = pair_way(s)
        for c in doors:
            out.pairs.append((c + way * PAIR_FROM_DOOR, s))
            out.spaces.append((c - way * SPACE_FROM_DOOR, s, "wheelchair" if s > 0 else "bike"))
        start, stop = (doors[0], doors[1]) if way > 0 else (doors[1], doors[0])  # from the door with the pair
        pitch = min(ROW_PITCH, ((doors[1] - doors[0]) / 2 - FIRST_ROW - BACK_DEEP) / 3)  # the C car's doors are 4 cm nearer each other
        middle = [Row(start + way * (FIRST_ROW + k * pitch), -way, s) for k in range(4)]
        middle += [Row(stop - way * (FIRST_ROW + k * pitch), way, s) for k in (1, 2, 3)]
        out.rows.extend(middle)
        out.poles.extend((r.back - r.facing * 0.11, s) for r in (middle[2], middle[5]))
        for door, end, e in ((doors[0], y0, -1), (doors[1], y1, 1)):
            last = abs(end - door) - BACK_DEEP - 0.01  # its back touches the end wall
            if all_inward:
                backs = [d for d in (last - k * ROW_PITCH for k in (2, 1, 0)) if d > PAIR_FROM_DOOR + SEAT_W + 0.04 + KNEES]
                out.rows.extend(Row(door + e * d, -e, s) for d in backs)
                out.poles.append((door + e * (backs[0] + 0.11), s))
                continue
            out.rows.append(Row(door + e * OUTWARD_ROW, e, s))
            if pair_way(s) != e:  # beside the open space this row has a pole too [PHOTO] flickr_51443900896; a window post hides it in the scan
                out.poles.append((door + e * (OUTWARD_ROW - 0.11), s))
            out.rows.extend(Row(door + e * d, -e, s) for d in (INWARD_ROW, min(INWARD_ROW + ROW_PITCH, last)))
            out.poles.append((door + e * (INWARD_ROW + 0.11), s))
    return out


def rider_places(places: Plan) -> list[float]:
    """Where a rider can sit, for sim/src/riders.js: x, height, z and turn of the foot of each seat's back in the game's axes
    (z forward, so minus this file's y; turn 0 faces forward), as blender/fotf_saloon_seats.py rider_places writes them."""
    out = []
    for row in places.rows:
        for k in (0.5, 1.5):
            nudge = 0.03 if k < 1 else 0.0  # by the window a little off the wall: elbows
            out += [row.side * (SEAT_WALL - nudge - SEAT_W * k), FLOOR_Z, -row.back, math.pi if row.facing > 0 else 0.0]
    for y, s in places.pairs:
        for k in (-0.5, 0.5):
            out += [s * PAIR_BACK_X, FLOOR_Z, -(y + k * SEAT_W), -s * math.pi / 2]
    return [round(v, 3) for v in out]


PAIR_BACK_X = min(wall(FLOOR_Z + 1.0), wall(FLOOR_Z + 0.46)) - BACK_DEEP - 0.01  # the foot of a pair's back, so its top clears the wall


def standing_places(doors: tuple[float, float], y0: float, y1: float, all_inward: bool = False) -> list[tuple[float, float, float, str]]:
    """(x, y, turn, what the right hand holds) of the standing riders in the order a car fills: at the doorways under the
    sleeves of the rails, facing across the car, in the open spaces, down the aisle. holds: 'up' the rail, '' hands free. A
    rider's right is minus x when they face forward (turn 0), so on the left of the aisle they face the rear to reach the rail."""
    p = plan(doors, y0, y1, all_inward)
    rail_side = lambda x: math.pi if x > 0 else 0.0  # noqa: E731
    out = []
    for dx, dy in ((0.48, -0.35), (-0.48, 0.35), (0.48, 0.45), (-0.48, -0.45)):  # the rail over their right shoulder
        out += [(dx, c + dy, math.copysign(math.pi / 2, -dx), "up") for c in doors]
    for d in (-0.27, 0.27):
        out += [(s * (wall(1.2) - 0.42), y + d, -s * math.pi / 2, "") for y, s, _ in p.spaces]
    middle = sum(doors) / 2
    for d in (2.6, -2.6, 1.6, -1.6, 0.55, -0.55):
        x = 0.10 if d > 0 else -0.10
        out.append((x, middle + d, rail_side(x), "up"))
    return out


def passenger_places(name: str) -> list[dict]:
    """Six good places to ride in, in the game's axes: a seat by the window facing forward and the one across from it, one on the
    aisle, one by the window facing back, one against the wall, and standing in a doorway."""
    doors, *_ = CARS[name]
    p = plan(*CARS[name])
    seats = rider_places(p)
    seat = lambda n: {"seat": [seats[4 * n], seats[4 * n + 2], round(seats[4 * n + 3], 3)]}  # noqa: E731
    row = lambda side, facing: 2 * next(i for i, r in enumerate(p.rows) if r.side == side and r.facing == facing and doors[0] < r.back < doors[1])  # noqa: E731
    pair = 2 * len(p.rows) + 2 * next(i for i, (y, s) in enumerate(p.pairs) if doors[0] < y < doors[1])
    x, y = 0.25, doors[1] - 0.25
    return [seat(row(1, -1)), seat(row(-1, -1)), seat(row(-1, -1) + 3), seat(row(1, 1)), seat(pair), {"eye": [x, round(FLOOR_Z + 1.60, 3), round(-y, 3)], "turn": round(math.pi / 2, 3), "up": True}]


CARS = {"legacy_a_car": (DOOR_CENTRES_A, CAB_WALL_A, END_WALL_REAR_A - 0.06, False),
        "legacy_b_car": (DOOR_CENTRES_B, END_WALL_FRONT_B + 0.06, END_WALL_REAR_B - 0.06, False),
        "legacy_c_car": (C_DOORS, C_CAB_BACK + CAB_WALL, C_BODY[1] - 0.06, True)}  # doors, the two end walls, all_inward
SEATS = {"legacy_a_car": 60, "legacy_b_car": 60, "legacy_c_car": 56}


def check(name: str) -> Plan:
    """The published number of seats, and no two things in one place."""
    doors, y0, y1, _ = CARS[name]
    p = plan(*CARS[name])
    assert p.seats() == SEATS[name], f"{name}: {p.seats()} seats"
    for side in (1, -1):
        spans = [(*sorted((r.back - BACK_DEEP * r.facing, r.back + KNEES * r.facing)), "row") for r in p.rows if r.side == side]
        spans += [(y - SEAT_W - 0.04 * (pair_way(s) > 0), y + SEAT_W + 0.04 * (pair_way(s) < 0), "pair") for y, s in p.pairs if s == side] + [(c - DOOR_HALF, c + DOOR_HALF, "door") for c in doors]
        spans.sort()
        assert spans[0][0] > y0 and spans[-1][1] < y1, f"{name}: a seat is in an end wall"
        for (_, end, a), (start, _, b) in zip(spans, spans[1:]):
            assert start > end - 0.001, f"{name}, side {side}: {a} meets {b} at y {end:.2f} ({(end - start) * 100:.0f} cm)"
    return p


if __name__ == "__main__":  # python3 blender/legacy_saloon_plan.py
    for car in CARS:
        check(car)
    print("legacy saloon plan ok")
