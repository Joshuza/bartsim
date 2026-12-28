# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""The timetables of the trains on the other track, the whole Red Line in both directions: every
weekday train of every line that uses our two tracks, from BART's GTFS feed, for
sim/src/otherTrains.js.

Run:  uv run pipeline/build_other_trains.py
Reads the GTFS feed build_centerline.py caches (data/gtfs/google_transit.zip, fetched from
bart.gov's developer page if it is not there) and the two tracks, assets/sf/centerline_red.json
(toward Richmond) and centerline_red_toward_millbrae.json, for their stations in order and the
GTFS stop id of the platform each one passes. Writes assets/sf/other_trains_northbound.json and
assets/sf/other_trains_southbound.json:
  stations  the station names along the track, as its centerline file has them
  ends      where a train that does not run the whole track joins or leaves it, in metres of
            centerline_red.json's arclength (ENDS below)
  trips     one per train: GTFS trip id, line name, destination (its last stop), number of cars,
            first (index of its first station here), times ([arrival, departure] at each station
            from there on, in seconds after midnight; GTFS runs past 24:00 for trains after
            midnight), enter and leave (a name in ends, or null where it begins or ends its run
            standing at the platform), and stand_before_s or stand_after_s at such a platform;
            siding is true for a train that stops on the siding
  siding    southbound only, the track beside ours that some trains end on (siding() below): its station, the
            platform's side, and how far left of our track it lies every step_m from from_s, in metres of our
            track's own arclength; 0 at both ends, where the two are one track

A train is on our track where it stops at our platform, so the stop ids sort out the lines by
themselves: the Yellow Line's own platforms at MacArthur (3 and 4) and, northbound, at 12th and
19th Street (3) are not on our tracks. One exception, see SIDING_STOPS.

Train length: GTFS does not publish it. Since July 20, 2026 (BART news, July 9, 2026,
https://bart.gov/news/articles/2026/news20260709) Red Line trains run 10 cars at the peaks and 5
otherwise, the Yellow Line 9 (its busiest peak trains 10), the Green and Blue Lines 6 (a few peak
trains 8) and the Orange Line 6 (four trains 5). BART's real-time departures give each running
train's length: the trains seen there on the morning of 18 December 2026 keep theirs
(pipeline/etd_train_lengths.json: each departure listed at a station matched to the GTFS trip of its line
and destination leaving there within 2 minutes, at its sighting nearest to leaving).
Ends with an assert-based self-check before writing.
"""
import csv
import io
import json
import zipfile
from collections import Counter

import numpy as np

import build_centerline as bc

SF = bc.ROOT / "assets" / "sf"
TRACKS = {"northbound": "centerline_red.json", "southbound": "centerline_red_toward_millbrae.json"}
WEEKDAY = "Weekday"  # calendar_attributes.txt service_description of the typical weekday
LINE_CARS = {"Yellow": 9, "Green": 6, "Blue": 6, "Orange": 6}  # BART news, July 9, 2026 (see above)
RED_PEAK_CARS, RED_CARS = 10, 5  # the same
# The Red Line's 10-car trains. Every Red train from Richmond reaches Millbrae's platform 3 and the next Red train
# toward Richmond leaves that platform 3 minutes later (GTFS v05, all 45 weekday turns): as a rule the same train,
# so a train from Millbrae is as long as the one that left Richmond 80 minutes before. Lengths change at Richmond,
# where trains arrive at platform 1 and leave from platform 2 six minutes later, and now and then at the airport
# end. BART's departures on 18 December: from Richmond 10 cars from 06:11; from Millbrae 5 until 07:51 and 10 from
# 08:11. The 07:31 was such a change: a 5-car train left SFO's third platform for Millbrae in its place. BART
# measures its peak loads "typically" 7:00 to 10:00 toward San Francisco and 16:00 to 19:00 toward the East Bay,
# timed at West Oakland (2025 Title VI Triennial Program Update, dated January 8, 2026, p. 29). Which trains run
# 10 cars BART does not publish. ASSUMED: 10 cars leaving Richmond 6:00-9:30, as seen, and 14:00-17:00, so that
# the trains back from Millbrae pass West Oakland in the evening peak; the trains in SEEN go by what was seen.
RED_LONG_FROM_RICHMOND_S = ((6 * 3600, 9 * 3600 + 1800), (14 * 3600, 17 * 3600))
RED_ROUND_S = 80 * 60  # Richmond to Millbrae, 77 min in GTFS v05, and the 3 min turn at Millbrae's platform 3
SEEN = bc.ROOT / "pipeline" / "etd_train_lengths.json"  # the trains BART's real-time departures showed (see above)
# Shorter names for the destination sign; the rest are used as GTFS writes them.
SHORT_NAMES = {"San Francisco International Airport": "SFO Airport", "Millbrae (Caltrain Transfer Platform)": "Millbrae"}

# Trains join and leave our tracks only inside tunnels. The first three places are where the two
# tracks run on different levels (12th and 19th Street), so no one on the other one can see it.
# The junction has two, further apart than a train is long: one turning off there can then never
# be in the way of one turning in.
ENDS = {
    "oakland_west": 21600,  # the junction under downtown Oakland, for trains that use West Oakland: the Blue and Green Lines, and the Yellow Line to its own platform at 12th Street
    "oakland_east": 21950,  # the same junction, for the Orange Line, between Lake Merritt and 12th Street
    "uptown": 23050,  # north of 19th Street: the Yellow Line comes in from its own platform at MacArthur
    "daly_city": -3705,  # the covered box 1.2 km south of Daly City, toward the yard where the Blue and Green Lines turn
    # The tunnel between San Bruno and SFO. Red and Yellow Line trains really run on to SFO and
    # Millbrae, but there our two tracks share one line of rails, so they end here.
    "airport": -13500,
}
SFO = "San Francisco International Airport"  # past "airport", so no train calls there
# The end a train comes from when this is the first of our stations it calls at, and goes to from the last.
COMES_FROM = {"Richmond": None, "19th Street Oakland": "uptown", "12th Street / Oakland City Center": "oakland_east", "West Oakland": "oakland_west", "Daly City": "daly_city", "San Bruno": "airport"}
GOES_TO = {name: end for name, end in COMES_FROM.items() if name != "19th Street Oakland"}
# Since August 10, 2026 Blue and Green Line trains end at Daly City's platform 3, on the west track, and the others stop
# at platform 1 on the middle one (BART news, July 9, 2026, above). Our southbound track is the middle one; the older
# centerline_red_other.json still runs along the west one and is the same track north and south of the station.
SIDING_STOPS = {"M90-3": "M90-1"}  # a siding's platform: the platform of ours beside it
SIDING = {"station": "Daly City", "track": "centerline_red_other.json", "platform_side": "right"}  # platform 3 is the west side
SIDING_STEP_M, SIDING_REACH_M, SAME_TRACK_M = 5, 600, 0.02

# At Richmond a train stands at its platform from CLEAR_S after the one before it has left until it
# leaves, at most TURNBACK_S; an arriving one stands until CLEAR_S before the next. ASSUMED.
CLEAR_S, TURNBACK_S, SHORTEST_STAND_S = 120, 600, 60


def seconds(hms: str) -> int:
    h, m, s = (int(x) for x in hms.split(":"))
    return 3600 * h + 60 * m + s


def read_feed() -> dict:
    """The weekday trips of the feed: {trip id: {line, last stop's name, stops: [(stop id, arrival, departure)]}}, and its details."""
    path = bc.fetch(bc.GTFS_URL, bc.DATA / "gtfs" / "google_transit.zip")
    z = zipfile.ZipFile(path)
    rows = lambda name: csv.DictReader(io.TextIOWrapper(z.open(name), "utf-8-sig"))  # noqa: E731
    stops = {r["stop_id"]: r for r in rows("stops.txt")}
    lines = {r["route_id"]: r["route_short_name"] for r in rows("routes.txt")}
    weekday = {r["service_id"] for r in rows("calendar_attributes.txt") if r["service_description"] == WEEKDAY}
    trips = {r["trip_id"]: {"line": lines[r["route_id"]], "rows": []} for r in rows("trips.txt") if r["service_id"] in weekday}
    for r in rows("stop_times.txt"):
        if r["trip_id"] in trips:
            trips[r["trip_id"]]["rows"].append(r)
    for trip in trips.values():
        calls = sorted(trip.pop("rows"), key=lambda r: int(r["stop_sequence"]))
        last = stops[calls[-1]["stop_id"]]
        name = stops[last["parent_station"]]["stop_name"] if last["parent_station"] else last["stop_name"]
        trip["destination"] = SHORT_NAMES.get(name, name)
        trip["stops"] = [(r["stop_id"], seconds(r["arrival_time"]), seconds(r["departure_time"])) for r in calls]
    meta = bc.fetch_meta(path)
    source = {"gtfs_url": bc.GTFS_URL, "gtfs_resolved_url": meta["resolved_url"], "gtfs_fetched": meta["fetched"],
              "gtfs_feed_version": next(rows("feed_info.txt"))["feed_version"], "service": WEEKDAY, "service_ids": sorted(weekday)}
    return {"trips": trips, "source": source}


def read_seen() -> dict[str, int]:
    """GTFS trip id -> the cars BART's real-time departures showed for it (SEEN)."""
    return {t["trip"]: t["cars"] for t in json.loads(SEEN.read_text())["trips"]}


def cars_for(trip_id: str, route: str, starts_s: int, seen: dict[str, int]) -> int:
    """A train's length: as BART's real-time departures showed it, else its line's (LINE_CARS, RED_LONG_FROM_RICHMOND_S).
    route is the feed's, with its direction: "Red-N"; starts_s is when the trip leaves its first station."""
    if trip_id in seen:
        return seen[trip_id]
    line = route.split("-")[0]
    if line != "Red":
        return LINE_CARS[line]
    from_richmond = (starts_s - (RED_ROUND_S if route == "Red-N" else 0)) % 86400
    return RED_PEAK_CARS if any(a <= from_richmond < b for a, b in RED_LONG_FROM_RICHMOND_S) else RED_CARS


def on_track(trips: dict, stations: list[dict], seen: dict[str, int]) -> list[dict]:
    """The trains that call at two or more of this track's platforms in its own order, with where they come from and go to."""
    index = {st["gtfs_stop_id"]: i for i, st in enumerate(stations) if st["name"] != SFO}
    out = []
    for tid, trip in trips.items():
        calls = [(index.get(SIDING_STOPS.get(stop, stop)), arrive, leave) for stop, arrive, leave in trip["stops"]]
        calls = [c for c in calls if c[0] is not None]
        order = [i for i, _, _ in calls]
        if len(calls) < 2 or order != sorted(order):
            continue  # the other way, or not on this track
        assert order == list(range(order[0], order[-1] + 1)), f"trip {tid} leaves our track and comes back"
        out.append({
            "id": tid, "line": trip["line"], "destination": trip["destination"],
            "cars": cars_for(tid, trip["line"], trip["stops"][0][2], seen),
            "first": order[0], "times": [[arrive, leave] for _, arrive, leave in calls],
            "enter": COMES_FROM[stations[order[0]]["name"]], "leave": GOES_TO[stations[order[-1]]["name"]],
            **({"siding": True} if any(stop in SIDING_STOPS for stop, _, _ in trip["stops"]) else {}),
        })
    return sorted(out, key=lambda t: t["times"][0][1])


def add_turnbacks(trips: list[dict]) -> list[dict]:
    """How long each train stands at Richmond before it leaves, or after it has come in."""
    departs = sorted(t["times"][0][1] for t in trips if t["enter"] is None)
    arrives = sorted(t["times"][-1][0] for t in trips if t["leave"] is None)
    limit = lambda gap: max(SHORTEST_STAND_S, min(TURNBACK_S, gap - CLEAR_S))  # noqa: E731
    out = []
    for t in trips:
        extra = {}
        if t["enter"] is None:
            at = t["times"][0][1]
            extra["stand_before_s"] = limit(at - max((d for d in departs if d < at), default=-86400))
        if t["leave"] is None:
            at = t["times"][-1][0]
            extra["stand_after_s"] = limit(min((a for a in arrives if a > at), default=2 * 86400) - at)
        out.append({**t, **extra})
    return out


def siding(centerline: dict) -> dict:
    """The siding beside our southbound track, as metres left of it (the file's `siding`)."""
    ours = np.array(centerline["points"])[:, :3]
    theirs = np.array(json.loads((SF / SIDING["track"]).read_text())["points"])[:, 1:3]
    centre = next(st["s_center"] for st in centerline["stations"] if st["name"] == SIDING["station"])
    at = np.arange(centre - SIDING_REACH_M, centre + SIDING_REACH_M + 1, SIDING_STEP_M)
    east, north = (np.interp(at, ours[:, 0], ours[:, k]) for k in (1, 2))
    ahead = np.c_[np.interp(at + 1, ours[:, 0], ours[:, 1]) - east, np.interp(at + 1, ours[:, 0], ours[:, 2]) - north]
    left = []
    for here, (te, tn) in zip(np.c_[east, north], ahead / np.linalg.norm(ahead, axis=1)[:, None]):
        off = theirs - here
        along, aside = off @ (te, tn), off @ (-tn, te)
        near = np.flatnonzero((np.abs(along) < 5) & (np.abs(aside) < 30))
        order = near[np.argsort(along[near])]
        left.append(float(np.interp(0, along[order], aside[order])))
    apart = np.flatnonzero(np.abs(left) > SAME_TRACK_M)
    a, b = apart[0] - 1, apart[-1] + 1
    assert a >= 0 and b < len(left), f"the siding at {SIDING['station']} does not come back to our track"
    assert np.abs(np.diff(left[a:b + 1])).max() < 0.1 * SIDING_STEP_M, "a siding leaves by a switch, not a jump"
    return {"station": SIDING["station"], "platform_side": SIDING["platform_side"], "from_s": float(at[a]), "step_m": SIDING_STEP_M,
            "left_m": [0.0, *(round(x, 3) for x in left[a + 1:b]), 0.0]}


def self_check(way: str, trips: list[dict], names: list[str]) -> None:
    print(f"self-check, {way}")
    assert len(names) == len(set(names)) == 23, "the Red Line from SFO to Richmond has 23 stations"
    for t in trips:
        flat = [x for pair in t["times"] for x in pair]
        assert flat == sorted(flat), f"trip {t['id']} goes back in time"
    lines = Counter(t["line"].split("-")[0] for t in trips)
    assert set(lines) == {"Red", "Orange", "Yellow", "Green", "Blue"}, lines
    assert lines["Red"] == 45 and lines["Orange"] == 60, f"{lines}: the feed of 2026-08-10 has 45 Red and 60 Orange Line trains each way"
    assert [cars_for("-", r, h * 3600, {}) for r in ("Red-S", "Red-N") for h in (7, 12, 17)] == [10, 5, 5, 5, 5, 10], \
        "the Red Line's long trains leave Richmond in the morning and come back from Millbrae in the evening"
    assert cars_for("-", "Red-N", 8 * 3600 + 11 * 60, {}) == cars_for("-", "Red-S", 6 * 3600 + 51 * 60, {}) == 10, \
        "the 06:51 from Richmond comes back from Millbrae at 08:11, both 10 cars on 18 December"
    assert cars_for("-", "Yellow-S", 7 * 3600, {}) == 9 and cars_for("t", "Yellow-S", 7 * 3600, {"t": 10}) == 10, "a seen length wins"
    lengths = Counter((t["line"].split("-")[0], t["cars"]) for t in trips)
    print("  cars: " + ", ".join(f"{line} {cars} x{n}" for (line, cars), n in sorted(lengths.items())))
    assert {cars for _, cars in lengths} <= {5, 6, 8, 9, 10}, "BART runs trains of 5, 6, 8, 9 and 10 cars (BART news, July 9, 2026)"
    spans = Counter((t["line"], names[t["first"]], names[t["first"] + len(t["times"]) - 1], t["enter"], t["leave"]) for t in trips)
    for (line, a, b, enter, leave), n in sorted(spans.items()):
        print(f"  {n:4d} {line:9s} {a} to {b}, from {enter or 'the platform'} to {leave or 'the platform'}")
    for name in ("Embarcadero", "MacArthur", "Colma"):
        i = names.index(name)
        hours = Counter(t["times"][i - t["first"]][1] // 3600 % 24 for t in trips if 0 <= i - t["first"] < len(t["times"]))
        print(f"  trains an hour at {name}: " + " ".join(f"{h:02d}h {hours[h]}" for h in range(24) if hours[h]))
        assert max(hours.values()) <= 20, "more than 20 trains an hour on one track is implausible"
    ending = {t["line"]: t.get("siding", False) for t in trips if t["destination"] == SIDING["station"]}
    assert ending == ({"Green-S": True, "Blue-S": True} if way == "southbound" else {}), f"{ending}: who ends at Daly City's platform 3"
    assert sum(t.get("siding", False) for t in trips) == (103 if way == "southbound" else 0), "58 Blue and 45 Green trains a weekday"
    print("  all checks passed")


def main() -> None:
    feed = read_feed()
    seen = read_seen()
    for way, centerline in TRACKS.items():
        track = json.loads((SF / centerline).read_text())
        stations = track["stations"]
        names = [st["name"] for st in stations]
        trips = add_turnbacks(on_track(feed["trips"], stations, seen))
        self_check(way, trips, names)
        out = {
            "what": f"Weekday trains {way} on {centerline}, from BART GTFS; see pipeline/build_other_trains.py for the fields. "
                    "cars as BART runs them since July 20, 2026, or as its real-time departures showed them on 18 December 2026; "
                    "the Red Line's peak hours are ASSUMED",
            "stations": names, "ends": ENDS, "sources": feed["source"], "trips": trips,
            **({"siding": siding(track)} if any(t.get("siding") for t in trips) else {}),
        }
        path = SF / f"other_trains_{way}.json"
        path.write_text(json.dumps(out, separators=(",", ":")))
        print(f"wrote {path} ({path.stat().st_size / 1e3:.0f} kB)")


if __name__ == "__main__":
    main()
