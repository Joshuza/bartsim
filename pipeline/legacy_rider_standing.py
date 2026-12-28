"""Where riders stand in BART's legacy A and B cars when the seats are taken, for sim/src/riders.js.

The places come from blender/legacy_saloon_plan.py (standing_places), in the order a car fills, and are checked against the
seats, the poles and each other. Both cars have 60 seats, so they are filed under the model's name, not the seat count.

Reads   assets/people/standing.json (the current cars' places, by pipeline/rider_standing.py)
Writes  the same file with cars.legacy_a_car and cars.legacy_b_car added or renewed, everything else as it was.
Run from the repo root:  lockf -k data/.install.lock python3 pipeline/legacy_rider_standing.py [--check]
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "blender"), str(ROOT / "pipeline")]
from legacy_layout import FLOOR_Z  # noqa: E402
from legacy_saloon_plan import CARS, SEAT_AISLE, check, rider_places, standing_places, wall  # noqa: E402
from rider_standing import APART_M, FOOT_M, OUT, clear_of_seats  # noqa: E402

BODY_M = 0.17  # from a standing rider's middle to the nearest pole


def stand_row(name: str) -> dict:
    p = check(name)
    seats, row, holds = rider_places(p), [], []
    poles = [(s * (SEAT_AISLE - 0.052), -y) for y, s in p.poles]
    for x, y, turn, hold in standing_places(*CARS[name]):
        z, at = -y, f"{name}: the stander at x {x:.2f}, y {y:.2f}"
        assert clear_of_seats(x, z, seats), f"{at} is in a seat"
        assert abs(x) < wall(1.2) - FOOT_M, f"{at} is in the wall"
        assert all(math.hypot(x - a, z - b) > BODY_M for a, b in poles), f"{at} is in a pole"
        assert all(math.hypot(x - row[i], z - row[i + 2]) >= APART_M for i in range(0, len(row), 4)), f"{at} is in another"
        row += [round(x, 3), round(FLOOR_Z, 3), round(z, 3), round(turn, 4)]
        holds.append(hold)
    return {"places": row, "holds": holds}


if __name__ == "__main__":
    found = {name: stand_row(name) for name in CARS}
    print({name: len(car["holds"]) for name, car in found.items()}, "standing places")
    if "--check" not in sys.argv:
        doc = json.loads(OUT.read_text())
        doc["cars"].update(found)
        OUT.write_text(json.dumps(doc, separators=(",", ":")))
        print(f"wrote {OUT}")
