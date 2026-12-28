"""Checks of the scripts that say where passengers stand and how many trains they have.

Reads no file of the repo and writes none:  python3 pipeline/test_people.py
"""
import gzip
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import people_platforms as platforms  # noqa: E402
import people_ridership as ridership  # noqa: E402
import rider_load  # noqa: E402

SFO = "San Francisco International Airport"


class People(unittest.TestCase):
    def test_sfo_is_where_the_main_line_has_it(self) -> None:
        leg = [{"name": "Millbrae", "s_center": -18474.7}, {"name": SFO, "s_center": -15754.9}]
        main = [{"name": SFO, "s_center": -15541.1}, {"name": "San Bruno", "s_center": -11979.9}]
        centres = {st["name"]: st["s_center"] for st in platforms.red_stations(leg, main)}
        self.assertEqual(centres, {"Millbrae": -18474.7, SFO: -15541.1, "San Bruno": -11979.9})

    def test_a_platform_fitted_to_barts_height_stays_fitted_when_gathered_again(self) -> None:
        drawn = {"kind": "island", "edge": 1.66, "strip": 2.27, "centre": 4.5, "inner": 0.9, "top": 1.07}
        fitted = {**drawn, "edge": 1.622, "strip": 2.232, "top": 0.991, "down": 0.079}  # Colma's curve
        self.assertEqual(platforms.kept_fit(drawn, fitted), fitted)
        self.assertEqual(platforms.kept_fit(drawn, None), drawn)  # never fitted: as its builder draws it
        self.assertEqual(platforms.kept_fit({**drawn, "strip": 2.36}, fitted)["strip"], 2.322)  # the strip as wide as drawn

    def test_a_way_down_ends_as_far_below_a_fitted_platform_as_it_is_built(self) -> None:
        tower = {"s": 38086.6, "l": 7.3, "dir": -1, "rise": -32.5, "kind": "stair", "deep": 3.55, "foot": 7.27}
        up = {"s": 0.0, "l": 3.0, "dir": 1, "rise": 32.5, "kind": "stair", "deep": 2.13}
        fitted = {"top": 0.991, "down": 0.079}  # Del Norte's landing and street stay where they are built
        self.assertEqual(platforms.below_fit([tower, up], fitted), [{**tower, "deep": 3.471, "foot": 7.191}, up])
        self.assertEqual(platforms.below_fit([tower], {"top": 1.07}), [tower])  # never fitted

    def test_a_station_whose_exits_are_elsewhere_stops_the_script(self) -> None:
        sfo = {"name": SFO, "exits": [[-15445.0, 4.4, 1, 5.0, "stair"]]}
        platforms.check_on_platform(sfo, -15541.1)
        with self.assertRaises(SystemExit):
            platforms.check_on_platform(sfo, -15754.9)

    def test_only_southbound_trains_are_counted_at_every_stop(self) -> None:
        trips = [[("DBRK", 14), ("MCAR", 15)], [("MCAR", 15), ("DBRK", 15)],  # one each way
                 [("ROCK", 15), ("MCAR", 15), ("12TH", 15)],  # joins the Red line at MacArthur
                 [("MCAR", 25), ("LAKE", 25)], [("EMBR", 24), ("DALY", 25)]]
        counts = ridership.count_trains(trips)
        self.assertEqual((counts["DBRK"][14], counts["DBRK"][15]), (1, 0))
        self.assertEqual((counts["MCAR"][15], counts["12TH"][15]), (2, 1))
        self.assertEqual((counts["MCAR"][1], counts["EMBR"][0], counts["DALY"][1]), (0, 1, 1))

    def test_riders_after_midnight_count_for_the_evening_before(self) -> None:
        # Friday night's last trains run on Saturday's date, and Monday 00:30 is still Sunday night
        self.assertEqual(ridership.service_day("2025-12-13", 0), ridership.dt.date(2025, 12, 12))
        self.assertEqual(ridership.service_day("2025-12-15", 2).weekday(), 6)
        self.assertEqual(ridership.service_day("2025-12-15", 5), ridership.dt.date(2025, 12, 15))


    def _one_trip(self, row: str) -> Path:
        """A one-line copy of BART's hourly file: date, hour (of the exit), origin, destination, trips."""
        folder = Path(tempfile.mkdtemp())
        path = folder / "trips.csv.gz"
        with gzip.open(path, "wt") as f:
            f.write(row + "\n")
        return path

    def test_a_trip_counts_in_the_hour_its_rider_entered_not_the_hour_they_left(self) -> None:
        # Ten riders leave Richmond's gates in the 18:00 hour after a 37 minute ride from Montgomery St. With the
        # walks and the wait (8 minutes) they went in 45 minutes earlier: three quarters of them in the 17:00 hour.
        path = self._one_trip("2025-03-04,18,MONT,RICH,10")  # a Tuesday
        entries, weekdays = ridership.hourly_entries(path, {"MONT": {"RICH": 37.0}})
        toward = entries["MONT"]["toward_east_bay"]
        self.assertEqual(weekdays, 1)
        self.assertAlmostEqual(toward[17], 7.5, places=1)
        self.assertAlmostEqual(toward[18], 2.5, places=1)
        self.assertEqual(sum(toward), 10)

    def test_a_trip_rides_each_leg_in_the_hour_the_train_set_off_along_it(self) -> None:
        # The same file's hour is the exit: a trip from Embarcadero to Richmond leaving in the 18:00 hour, 3 minutes a leg,
        # left Embarcadero 32 minutes before its exit (30 riding, 2 walking up) and the last station 5 minutes before.
        path = self._one_trip("2025-03-04,18,EMBR,RICH,60")
        codes = [code for code, _ in ridership.RED]
        rides = {code: {"RICH": 3.0 * (len(codes) - 1 - i)} for i, code in enumerate(codes)}
        on, _ = rider_load.leg_riders(path, rides)
        north = on["north"]
        embarcadero, last = codes.index("EMBR"), len(codes) - 2
        self.assertAlmostEqual(north[17][embarcadero], 32, places=6)
        self.assertAlmostEqual(north[18][embarcadero], 28, places=6)
        self.assertAlmostEqual(north[17][last], 5, places=6)
        self.assertAlmostEqual(north[18][last], 55, places=6)


if __name__ == "__main__":
    unittest.main()
