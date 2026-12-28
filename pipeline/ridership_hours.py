"""When a trip in BART's hourly ridership entered, and when it rode each stretch, from the hour it left.

BART counts each trip of its hourly origin-destination files in the hour of its exit: "For hourly data, trips are
bucketed in the hour of the exit timestamp" (Data_Description.xlsx, https://afcweb.bart.gov/ridership/origin-destination/).
Read as the hour each trip entered, a 40-minute evening ride from Montgomery St to Richmond counts in the hour after the
one its rider waited on the platform, and the platform and car peaks land late by the length of the ride.

A trip leaving in hour H left at some moment in that hour; this takes the moments as spread evenly over it, and moves
them back by how long the trip had still to go: the train's scheduled time to the destination (BART's GTFS weekday
timetable), and the walks at either end and the wait on the platform. Each trip then lands in one or two earlier hours.

Used by pipeline/people_ridership.py (who waits on the platforms) and pipeline/rider_load.py (who rides in the cars).
"""
from __future__ import annotations

import csv
import heapq
import io
import math
import zipfile
from pathlib import Path

# GUESS: from the entry gate to a train pulling out, a walk to the platform and a wait for the train (most of a
# station's trains come every 4 to 15 minutes); and from the train to the exit gate, the walk up. Not measured.
GATE_TO_TRAIN_MIN = 6.0
TRAIN_TO_GATE_MIN = 2.0


def ride_minutes(timetable: Path) -> dict[str, dict[str, float]]:
    """{a: {b: minutes}}: the shortest scheduled time on weekday trains from station a to station b, changing trains
    anywhere (no time is added for a change). Each hop between two stops one after the other is its quickest timing."""
    with zipfile.ZipFile(timetable) as z:
        def rows(name: str) -> csv.DictReader:
            return csv.DictReader(io.TextIOWrapper(z.open(name), "utf-8-sig"))
        station = {r["stop_id"]: r["parent_station"] or r["stop_id"] for r in rows("stops.txt")}
        trips: dict[str, list[tuple[int, str, float]]] = {}
        for r in rows("stop_times.txt"):
            h, m, s = (int(x) for x in r["departure_time"].split(":"))
            trips.setdefault(r["trip_id"], []).append((int(r["stop_sequence"]), station[r["stop_id"]], h * 60 + m + s / 60))
    hop: dict[str, dict[str, float]] = {}
    for stops in trips.values():
        stops.sort()
        for (_, a, ta), (_, b, tb) in zip(stops, stops[1:]):
            if a != b:
                hop.setdefault(a, {})[b] = min(hop.get(a, {}).get(b, math.inf), tb - ta)
    return {a: _shortest(hop, a) for a in hop}


def _shortest(hop: dict[str, dict[str, float]], start: str) -> dict[str, float]:
    best = {start: 0.0}
    queue = [(0.0, start)]
    while queue:
        t, a = heapq.heappop(queue)
        if t > best[a]:
            continue
        for b, dt in hop.get(a, {}).items():
            if t + dt < best.get(b, math.inf):
                best[b] = t + dt
                heapq.heappush(queue, (t + dt, b))
    return best


def hours_before(exit_hour: int, minutes: float) -> list[tuple[int, float]]:
    """[(hour, share)]: the hours (0 to 23) a moment `minutes` before an exit in exit_hour falls in, and their shares."""
    back = minutes / 60
    whole = math.floor(back)
    part = back - whole
    spread = [((exit_hour - whole - 1) % 24, part), ((exit_hour - whole) % 24, 1 - part)]
    return [(hour, share) for hour, share in spread if share > 0]


def entry_hours(exit_hour: int, ride_min: float) -> list[tuple[int, float]]:
    """[(hour, share)]: when a trip that left in exit_hour after a ride of ride_min minutes went through the entry gate."""
    return hours_before(exit_hour, ride_min + GATE_TO_TRAIN_MIN + TRAIN_TO_GATE_MIN)


def riding_hours(exit_hour: int, still_to_ride_min: float) -> list[tuple[int, float]]:
    """[(hour, share)]: when a trip that left in exit_hour was on a train with still_to_ride_min minutes to go."""
    return hours_before(exit_hour, still_to_ride_min + TRAIN_TO_GATE_MIN)
