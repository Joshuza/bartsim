"""How many riders are in each car of a Red line train as it leaves each station, hour by hour, on an average weekday.

The simulator fills the seats of the player's train with these numbers and puts the rest on their feet
(sim/src/riders.js and riderChoice.js), so a rush-hour train through the Transbay Tube has people standing
and a midday train at Richmond is nearly empty.

Two sources, one for the shape along the line and one for the size:
  Shape: BART's hourly origin-destination ridership for 2025 (https://www.bart.gov/about/reports/ridership, files at
         https://afcweb.bart.gov/ridership/origin-destination/), the same file as pipeline/people_ridership.py. Every
         weekday trip between two Red line stations rides each leg between them; summed by hour and direction.
         The file counts a trip in the hour it left the exit gate, so each leg is put in the hour the train set off
         along it: earlier by the ride still to go from there (pipeline/ridership_hours.py).
         Trips that start or end off the Red line (Fremont, Antioch, Dublin) are left out, so this is the shape
         of the Red line's own riders.
  Size:  BART, Quarterly Service Performance Review, fourth quarter of fiscal year 2024, page 6, "Average Hourly
         Weekday Passenger Load per Car by Line", the Red line read off the chart (RED_LOAD_PER_CAR below),
         https://bart.gov/sites/default/files/2024-08/Quarterly%20Service%20Performance%20Review%20-%20Fourth%20Quarter%20Fiscal%20Year%202024%20-%20Presentation.pdf
         The legs' average in each hour is set to that figure. The same page puts the median of the five most
         crowded Red line trains at about 77 riders a car, which the busiest legs here should come near.

Reads  data/people/ridership/date-hour-soo-dest-2025.csv.gz (downloaded by pipeline/people_ridership.py if missing)
Writes assets/people/rider_load.json: {stations: Red line names Millbrae to Richmond, north: {name: [24]}, south: {name: [24]}},
       riders per car on a train leaving that station toward Richmond (north) or Millbrae (south), in each hour.

Run from the repo root with plain Python 3:  python3 pipeline/rider_load.py
"""
from __future__ import annotations

import csv
import gzip
import json
from pathlib import Path

from people_ridership import RED, TIMETABLE, YEAR, fetch, service_day
from ridership_hours import ride_minutes, riding_hours

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "people" / "rider_load.json"

# Riders per car on the Red line, read off the chart named above (hours 5 to 21). The Red line stops before 22:00
# on the chart; at night the other lines there carry about 16, 11 and 5 riders a car at 22, 23 and 0, and the sim's
# trains still run then, so those hours borrow them (GUESS for 1 to 4, when no trains run).
RED_LOAD_PER_CAR = [5, 3, 3, 3, 3, 17, 23.5, 39, 43, 27.5, 21, 18, 18.5, 19.5, 20, 28.5, 39, 45.5, 31.5, 18.5, 16, 18, 16, 11]
BUSIEST_MEDIAN = 77  # page 6: the median of the five most crowded Red line trains, riders per car


def leg_riders(path: Path, rides: dict[str, dict[str, float]]) -> tuple[dict, int]:
    """{'north'|'south': [24][legs]} weekday trips riding each leg between two neighbouring Red line stations, in the
    hour they set off along it. rides: ride_minutes(), {origin: {destination: minutes}}."""
    codes = [code for code, _ in RED]
    order = {code: i for i, (code, _) in enumerate(RED)}
    legs = len(RED) - 1
    on = {way: [[0.0] * legs for _ in range(24)] for way in ("north", "south")}
    weekdays = set()
    with gzip.open(path, "rt", newline="") as f:
        for date, hour, origin, destination, trips in csv.reader(f):
            if origin not in order or destination not in order or origin == destination:
                continue
            day = service_day(date, int(hour))
            if day.weekday() >= 5 or day.year != YEAR:
                continue
            weekdays.add(day)
            a, b = order[origin], order[destination]
            way = on["north" if b > a else "south"]
            for leg in range(min(a, b), max(a, b)):
                start = codes[leg] if b > a else codes[leg + 1]  # the station the train leaves onto this leg
                for h, share in riding_hours(int(hour) % 24, rides[start][destination]):
                    way[h][leg] += int(trips) * share
    return on, len(weekdays)


def per_car(on: dict) -> dict:
    """Riders per car leaving each station, the legs' average in each hour set to RED_LOAD_PER_CAR."""
    names = [name for _, name in RED]
    out = {way: {name: [0.0] * 24 for name in names} for way in on}
    for h in range(24):
        both = on["north"][h] + on["south"][h]
        mean = sum(both) / len(both)
        for way, legs in on.items():
            for leg, riders in enumerate(legs[h]):
                leaving = names[leg] if way == "north" else names[leg + 1]  # the station the train leaves onto this leg
                out[way][leaving][h] = round(RED_LOAD_PER_CAR[h] * riders / mean, 1) if mean else 0.0
    return out


def check(load: dict) -> None:
    busiest = max(max(hours) for way in load.values() for hours in way.values())
    print(f"busiest leg: {busiest:.0f} riders a car (BART's five most crowded Red trains: median {BUSIEST_MEDIAN})")
    assert 0.6 * BUSIEST_MEDIAN < busiest < 1.6 * BUSIEST_MEDIAN, "the busiest leg is far from BART's own crowded trains"
    assert load["north"]["Richmond"] == [0.0] * 24 and load["south"]["Millbrae"] == [0.0] * 24, "nobody rides past the ends"


def main() -> None:
    on, weekdays = leg_riders(fetch(), ride_minutes(TIMETABLE))
    load = per_car(on)
    check(load)
    for way in ("north", "south"):
        print(way, "17:00", {name[:10]: hours[17] for name, hours in load[way].items()})
        print(way, " 8:00", {name[:10]: hours[8] for name, hours in load[way].items()})
    OUT.write_text(json.dumps({
        "source": "shape: BART hourly origin-destination ridership (Red line to Red line trips); size: BART Quarterly Service "
                  "Performance Review Q4 FY2024 page 6, Red line average load per car by hour; see pipeline/rider_load.py",
        "year": YEAR, "weekdays": weekdays, "stations": [name for _, name in RED], **load}, separators=(",", ":")))
    print(f"wrote {OUT} ({OUT.stat().st_size / 1e3:.0f} kB) from {weekdays} weekdays")


if __name__ == "__main__":
    main()
