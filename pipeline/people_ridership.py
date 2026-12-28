"""How many people board at each San Francisco station, hour by hour, on an average weekday.

The simulator's crowds (sim/src/people.js) follow these numbers: the time of day in Settings picks
the hour, and the share heading for the East Bay says how many wait on the player's side of the
island platform and how many on the other track's side.

Source: BART's hourly origin-destination ridership (https://www.bart.gov/about/reports/ridership,
files at https://afcweb.bart.gov/ridership/origin-destination/): for every date and hour, the trips
between each pair of stations, counted at the exit gates. A trip's hour is when it left: "For hourly
data, trips are bucketed in the hour of the exit timestamp" (Data_Description.xlsx there). Riders are
put on the platform they entered by in the hour they entered, moved back by their ride (pipeline/ridership_hours.py);
those stepping off stay in the hour they left.

Reads  data/people/ridership/date-hour-soo-dest-2025.csv.gz (downloaded here if missing, 34 MB)
       data/gtfs/google_transit.zip (BART's timetable, fetched by pipeline/build_centerline.py), for trains per hour
Writes assets/people/ridership.json: per station, 24 hourly averages of
  toward_east_bay, southbound          riders entering, by the direction they go
  east_bay_on_red, east_bay_on_yellow  of those toward the East Bay, the ones a Red line train to
                                       Richmond or a Yellow line train to Antioch takes all the way
  southbound_by_daly_city              of those southbound, the ones going no further than Daly City,
                                       which every southbound train serves (the rest need a train to SFO or Millbrae)
  arriving_from_south, arriving_from_east_bay   riders leaving the station, by where they came from:
                                       they step off East Bay-bound and southbound trains
  trains_per_hour                      southbound trains stopping there (the timetable is assumed the
                                       same both ways, which holds from 7:00 to 18:59)

Run from the repo root with plain Python 3:  python3 pipeline/people_ridership.py
It checks itself (station totals against BART's own published monthly average) before writing.
"""
from __future__ import annotations

import csv
import datetime as dt
import gzip
import io
import json
import subprocess
import zipfile
from pathlib import Path

from ridership_hours import entry_hours, ride_minutes, riding_hours

ROOT = Path(__file__).resolve().parent.parent
YEAR = 2025
URL = f"https://afcweb.bart.gov/ridership/origin-destination/date-hour-soo-dest-{YEAR}.csv.gz"
RAW = ROOT / "data" / "people" / "ridership" / f"date-hour-soo-dest-{YEAR}.csv.gz"
OUT = ROOT / "assets" / "people" / "ridership.json"

# The SF stations in the order the train passes them (Balboa Park to Embarcadero), with the
# station codes of the hourly files and the names in assets/sf/centerline.json.
SF = [("BALB", "Balboa Park"), ("GLEN", "Glen Park"), ("24TH", "24th Street / Mission"), ("16TH", "16th Street / Mission"),
      ("CIVC", "Civic Center / UN Plaza"), ("POWL", "Powell Street"), ("MONT", "Montgomery Street"), ("EMBR", "Embarcadero")]
# Stations reached by riding south from Balboa Park (toward Daly City, SFO and Millbrae).
SOUTH_OF_SF = {"DALY", "COLM", "SSAN", "SBRN", "SFIA", "MLBR"}
# East Bay stations of the Yellow line to Antioch (BART system map, https://www.bart.gov/system-map).
YELLOW_EAST_BAY = {"WOAK", "12TH", "19TH", "MCAR", "ROCK", "ORIN", "LAFY", "WCRK", "PHIL", "CONC", "NCON", "PITT", "PCTR", "ANTC"}
# East Bay stations of the Red line to Richmond (the same map).
RED_EAST_BAY = {"WOAK", "12TH", "19TH", "MCAR", "ASHB", "DBRK", "NBRK", "PLZA", "DELN", "RICH"}
# The Red line's other stations, Millbrae to Richmond in the order a Richmond-bound train passes them,
# with the names in assets/sf/centerline_red.json. Their crowds use the same series: "toward_east_bay"
# there means riders going on toward Richmond (the player's Red north train), "southbound" everyone else.
RED = [("MLBR", "Millbrae"), ("SFIA", "San Francisco International Airport"), ("SBRN", "San Bruno"),
       ("SSAN", "South San Francisco"), ("COLM", "Colma"), ("DALY", "Daly City"), *SF,
       ("WOAK", "West Oakland"), ("12TH", "12th Street / Oakland City Center"), ("19TH", "19th Street Oakland"),
       ("MCAR", "MacArthur"), ("ASHB", "Ashby"), ("DBRK", "Downtown Berkeley"), ("NBRK", "North Berkeley"),
       ("PLZA", "El Cerrito Plaza"), ("DELN", "El Cerrito Del Norte"), ("RICH", "Richmond")]
RED_OTHERS = [(code, name) for code, name in RED if (code, name) not in SF]
TIMETABLE = ROOT / "data" / "gtfs" / "google_transit.zip"
SERIES = ("toward_east_bay", "southbound", "east_bay_on_red", "east_bay_on_yellow", "southbound_by_daly_city", "arriving_from_south", "arriving_from_east_bay")


def fetch() -> Path:
    if not RAW.exists():
        RAW.parent.mkdir(parents=True, exist_ok=True)
        print("downloading", URL)
        # curl, since the python.org build of Python on macOS has no certificates until they are installed
        part = RAW.with_suffix(".part")  # a download that stops half way must not pass for the file
        subprocess.run(["curl", "-sfL", "-A", "Mozilla/5.0", "-o", str(part), URL], check=True)
        part.replace(RAW)
    return RAW


LAST_TRAIN_HOUR = 2  # trips in hours 0 to 2 ride the night before's last trains (which end about 1:30)


def service_day(date: str, hour: int) -> dt.date:
    """The day whose service a trip belongs to: one entering up to LAST_TRAIN_HOUR rides the evening before's
    last trains. Counted by calendar date, the weekdays held Sunday night and lost Friday night, 19 percent too few after midnight."""
    day = dt.date.fromisoformat(date)
    return day - dt.timedelta(days=1) if hour <= LAST_TRAIN_HOUR else day


def southbound_destinations(index: int) -> set[str]:
    """Destinations a rider entering at SF[index] reaches on the southbound (other) track."""
    return {code for code, _ in SF[:index]} | SOUTH_OF_SF


def hourly_entries(path: Path, rides: dict[str, dict[str, float]]) -> tuple[dict, int]:
    """{code: {series: [24]}} averaged over weekdays (see SERIES), and how many weekdays.
    rides: ride_minutes(), {origin: {destination: minutes}}, to find each trip's entry hour from its exit hour."""
    totals = {code: {name: [0.0] * 24 for name in SERIES} for code, _ in SF}
    south = {code: southbound_destinations(i) for i, (code, _) in enumerate(SF)}
    ahead = {code: {c for c, _ in SF[i + 1:]} for i, (code, _) in enumerate(SF)}
    by_daly_city = {code: (south[code] - SOUTH_OF_SF) | {"DALY"} for code in south}
    weekdays = set()
    with gzip.open(path, "rt", newline="") as f:
        for date, hour, origin, destination, trips in csv.reader(f):
            if origin == destination or (origin not in totals and destination not in totals):
                continue
            day = service_day(date, int(hour))
            if day.weekday() >= 5 or day.year != YEAR:  # 1 January's first hours belong to a day the file does not hold
                continue
            weekdays.add(day)
            left, n = int(hour) % 24, int(trips)
            if origin in totals:
                for h, share in entry_hours(left, rides[origin][destination]):
                    if destination in south[origin]:
                        totals[origin]["southbound"][h] += n * share
                        totals[origin]["southbound_by_daly_city"][h] += n * share * (destination in by_daly_city[origin])
                    else:
                        totals[origin]["toward_east_bay"][h] += n * share
                        totals[origin]["east_bay_on_red"][h] += n * share * (destination in RED_EAST_BAY | ahead[origin])
                        totals[origin]["east_bay_on_yellow"][h] += n * share * (destination in YELLOW_EAST_BAY | ahead[origin])
            if destination in totals:
                # a rider who came from south of this station stepped off an East Bay-bound train
                for h, share in riding_hours(left, 0):
                    totals[destination]["arriving_from_south" if origin in south[destination] else "arriving_from_east_bay"][h] += n * share
    n = len(weekdays)
    return {code: {side: [round(v / n, 1) for v in hours] for side, hours in sides.items()} for code, sides in totals.items()}, n


def red_entries(path: Path, rides: dict[str, dict[str, float]]) -> dict:
    """The same series for RED_OTHERS, by the simpler rule above: riders whose destination lies
    further along the Red line toward Richmond wait on the player's side, all others on the far side."""
    order = [code for code, _ in RED]
    ahead = {code: set(order[i + 1:]) for i, code in enumerate(order)}
    totals = {code: {name: [0.0] * 24 for name in SERIES} for code, _ in RED_OTHERS}
    weekdays = set()
    with gzip.open(path, "rt", newline="") as f:
        for date, hour, origin, destination, trips in csv.reader(f):
            if origin == destination or (origin not in totals and destination not in totals):
                continue
            day = service_day(date, int(hour))
            if day.weekday() >= 5 or day.year != YEAR:  # 1 January's first hours belong to a day the file does not hold
                continue
            weekdays.add(day)
            left, n = int(hour) % 24, int(trips)
            if origin in totals:
                side = "toward_east_bay" if destination in ahead[origin] else "southbound"
                for h, share in entry_hours(left, rides[origin][destination]):
                    totals[origin][side][h] += n * share
                    for taken in ("east_bay_on_red", "east_bay_on_yellow") if side == "toward_east_bay" else ("southbound_by_daly_city",):
                        totals[origin][taken][h] += n * share  # every train that way takes them: no split by line off the SF stations
            if destination in totals:
                behind = origin not in ahead[destination] and origin in order
                for h, share in riding_hours(left, 0):
                    totals[destination]["arriving_from_south" if behind else "arriving_from_east_bay"][h] += n * share
    n = len(weekdays)
    return {code: {side: [round(v / n, 1) for v in hours] for side, hours in sides.items()} for code, sides in totals.items()}


def count_trains(trips: list[list[tuple[str, int]]]) -> dict[str, list[int]]:
    """{code: [24]}: southbound trains at each Red line station in each hour. A trip is its stops in order,
    each (station code, hour); it runs south if its last stop on the Red line comes before its first in RED."""
    order = {code: i for i, (code, _) in enumerate(RED)}
    counts = {code: [0] * 24 for code in order}
    for trip in trips:
        stops = [(code, hour) for code, hour in trip if code in order]
        if len(stops) < 2 or order[stops[-1][0]] > order[stops[0][0]]:
            continue
        for code, hour in stops:
            counts[code][hour % 24] += 1  # the timetable calls 1:00 after midnight 25:00
    return counts


def weekday_trips(path: Path) -> list[list[tuple[str, int]]]:
    """Every weekday train of BART's timetable (GTFS), for count_trains. All lines: riders at a shared
    station have all of them. The airport shuttle is in other services, on stations that are not on the Red line."""
    with zipfile.ZipFile(path) as z:
        def rows(name: str) -> csv.DictReader:
            return csv.DictReader(io.TextIOWrapper(z.open(name), "utf-8-sig"))
        services = {r["service_id"] for r in rows("calendar.txt") if all(r[day] == "1" for day in ("monday", "tuesday", "wednesday", "thursday", "friday"))}
        stops = {r["trip_id"]: [] for r in rows("trips.txt") if r["service_id"] in services}
        station = {r["stop_id"]: r["parent_station"] for r in rows("stops.txt")}
        for r in rows("stop_times.txt"):
            if r["trip_id"] in stops:
                stops[r["trip_id"]].append((int(r["stop_sequence"]), station[r["stop_id"]], int(r["departure_time"].split(":")[0])))
    return [[(code, hour) for _, code, hour in sorted(trip)] for trip in stops.values()]


def check(stations: dict) -> None:
    """Daily totals land near BART's November 2026 average weekday entries (Ridership_202611.xlsx), which
    were 3,643 at Glen Park and 18,203 at Embarcadero; 2025 was a little lower, so allow a wide band."""
    def daily(name: str) -> float:
        return sum(sum(stations[name][side]) for side in ("toward_east_bay", "southbound"))
    assert 2500 < daily("Glen Park") < 4500, daily("Glen Park")
    assert 13000 < daily("Embarcadero") < 22000, daily("Embarcadero")
    assert daily("Embarcadero") > daily("Montgomery Street") * 0.9 > daily("Glen Park"), "downtown is busier"
    peak = max(range(24), key=lambda h: stations["Embarcadero"]["toward_east_bay"][h])
    assert 16 <= peak <= 18, f"Embarcadero's East Bay riders peak in the evening, not at {peak}:00"
    for name, s in stations.items():
        for line in ("east_bay_on_red", "east_bay_on_yellow"):
            assert all(a <= b + 1e-6 for a, b in zip(s[line], s["toward_east_bay"])), (name, line)
        assert 3 <= s["trains_per_hour"][17] <= 15, (name, s["trains_per_hour"][17])  # one line at Millbrae, all four through SF
    assert sum(stations["Richmond"]["toward_east_bay"]) == 0, "nobody rides on past the end of the line"
    assert sum(stations["Millbrae"]["southbound"]) < 0.2 * sum(stations["Millbrae"]["toward_east_bay"]), "Millbrae is the south end"
    assert 1500 < daily("MacArthur") < 9000, daily("MacArthur")


def main() -> None:
    rides = ride_minutes(TIMETABLE)
    by_code, weekdays = hourly_entries(fetch(), rides)
    trains = count_trains(weekday_trips(TIMETABLE))
    stations = {name: {**by_code[code], "trains_per_hour": trains[code]} for code, name in SF}
    red = red_entries(RAW, rides)
    stations |= {name: {**red[code], "trains_per_hour": trains[code]} for code, name in RED_OTHERS}
    check(stations)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "source": "BART hourly origin-destination ridership, https://afcweb.bart.gov/ridership/origin-destination/ "
                  "(listed at https://www.bart.gov/about/reports/ridership)",
        "year": YEAR, "weekdays": weekdays,
        "what": "average weekday trips in each hour (0 to 23) at each station; see pipeline/people_ridership.py for each series",
        "timetable": "trains_per_hour from data/gtfs/google_transit.zip (BART's GTFS weekday timetable, southbound, assumed the same northbound)",
        "stations": stations,
    }, indent=1))
    for name, sides in stations.items():
        print(f"{name:26s} {sum(sides['toward_east_bay']):7.0f} toward the East Bay, {sum(sides['southbound']):6.0f} southbound a day")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
