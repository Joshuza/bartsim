"""Where the third rail stops for a switch (blender/third_rail.py), on made-up tracks.   python3 -m unittest test_third_rail"""
import unittest

import numpy as np

from third_rail import facing_gaps, laid_runs, third_rail_gaps


def track(s0, s1, left=lambda s: 0 * s, up=lambda s: 0 * s):
    """Rows of s, east, north, up: a track going north, left metres to the west of x = 0."""
    s = np.arange(s0, s1 + 1.0)
    return np.column_stack([s, -left(s), s, up(s)])


class ThirdRailGaps(unittest.TestCase):
    ours = track(0, 400)

    def test_a_switch_gets_a_gap(self):
        parting = track(100, 300, left=lambda s: (s - 100) * 0.05)  # leaves ours at s 100, 3.5 m away at s 170
        (a, b), = third_rail_gaps(self.ours, [parting])
        self.assertAlmostEqual(a, 112 - 12, delta=2)
        self.assertAlmostEqual(b, 170 + 12, delta=2)

    def test_a_track_above_ours_gets_none(self):
        self.assertEqual(third_rail_gaps(self.ours, [track(0, 400, left=lambda s: 3.0 + 0 * s, up=lambda s: 5.5 + 0 * s)]), [])
        self.assertEqual(third_rail_gaps(self.ours, [track(0, 400, left=lambda s: 3.0 + 0 * s, up=lambda s: -5.5 + 0 * s)]), [])

    def test_height_is_compared_where_the_tracks_meet(self):
        """Ours climbs: the same level elsewhere must not hide a switch, nor make one."""
        climbing = track(0, 400, up=lambda s: s * 0.04)
        self.assertEqual(len(third_rail_gaps(climbing, [track(200, 260, left=lambda s: 2.0 + 0 * s, up=lambda s: s * 0.04)])), 1)
        self.assertEqual(third_rail_gaps(climbing, [track(200, 260, left=lambda s: 2.0 + 0 * s)]), [])

    def test_the_next_file_carrying_on_gets_none(self):
        self.assertEqual(third_rail_gaps(self.ours, [track(400, 600), track(-200, 0)]), [])

    def test_the_same_track_in_another_file_and_a_far_one_get_none(self):
        self.assertEqual(third_rail_gaps(self.ours, [track(0, 400, left=lambda s: 0.1 + 0 * s), track(0, 400, left=lambda s: 4.3 + 0 * s)]), [])

    def test_two_switches_close_together_share_a_gap(self):
        both = [track(100, 110, left=lambda s: 2.0 + 0 * s), track(125, 135, left=lambda s: 2.0 + 0 * s)]
        self.assertEqual(len(third_rail_gaps(self.ours, both)), 1)

    def test_a_side_tracks_rail_stops_where_it_faces_the_main_track(self):
        """Ours leaves the main at s 0 and is 3.5 m to its left at s 70: a third rail on our right would cross the main's rails."""
        side, main = track(0, 200, left=lambda s: s * 0.05), track(-100, 300)
        data = {"third_rail_side": -1, "switches": [{"one_rail_own_s": [0.0, 30.0], "outer": 1}]}
        (a, b), = facing_gaps(side, data, [main])
        self.assertLess(a, 5)
        self.assertAlmostEqual(b, 70 + 12, delta=2)
        self.assertEqual(facing_gaps(side, {**data, "third_rail_side": 1}, [main]), [])


class LaidRuns(unittest.TestCase):
    """Where the contact rail lies: runs of (from, to, side, sloped at its start, at its end)."""
    ours = track(0, 400)
    parting = track(100, 300, left=lambda s: (s - 100) * 0.05)  # leaves ours to the left at s 100, 3.5 m away at s 170

    def runs(self, sides, others, **more):
        return laid_runs(self.ours, sides, others, **more)

    def test_it_runs_on_past_a_switch_on_the_other_side(self):
        self.assertEqual(self.runs([(0, 400, -1)], [self.parting]), [(0, 400, -1, True, True)])

    def test_at_a_switch_on_its_own_side_it_moves_across_and_back_with_an_overlap(self):
        a, across, b = self.runs([(0, 400, 1)], [self.parting])
        self.assertEqual((a[2], across[2], b[2]), (1, -1, 1))
        self.assertTrue(a[1] < 105 and b[0] > 170 and across[0] < a[1] and across[1] > b[0], (a, across, b))
        self.assertTrue(all(a[3:] + across[3:] + b[3:]))

    def test_in_a_tunnel_it_stops_instead(self):
        runs = self.runs([(0, 400, 1)], [self.parting], open_air=lambda s: False)
        self.assertEqual([r[2] for r in runs], [1, 1])

    def test_where_the_side_changes_both_run_on_a_little(self):
        a, b = self.runs([(0, 200, 1), (200, 400, -1)], [])
        self.assertGreater(a[1], b[0])

    def test_no_stub_is_left_between_two_switches(self):
        both = [track(100, 170, left=lambda s: (s - 100) * 0.05), track(185, 260, left=lambda s: (s - 185) * 0.047)]
        self.assertTrue(all(b - a >= 12 for a, b, *_ in self.runs([(0, 400, 1)], both)))

    def test_an_end_that_another_track_carries_on_does_not_slope(self):
        (run,) = self.runs([(0, 400, 1)], [track(400, 600)])
        self.assertEqual(run[3:], (True, False))

    def test_a_side_track_has_none_where_it_lies_in_the_one_it_leaves(self):
        side = track(0, 200, left=lambda s: s * 0.05)
        (run,) = laid_runs(side, [(0, 200, 1)], [track(-100, 300)], joins=True)
        self.assertGreater(run[0], 10)


if __name__ == "__main__":
    unittest.main()
