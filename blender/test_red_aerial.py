"""A side track's girder beside a Red one (blender/build_red_aerial.py beside_red), without Blender.   python3 -m unittest test_red_aerial"""
import sys
import types
import unittest

import numpy as np


class Stub(types.ModuleType):
    """Blender's modules, enough to import the builder: any name in them is another stub."""

    def __getattr__(self, name):
        return Stub(name)

    def __call__(self, *args, **kwargs):
        return self

    def __or__(self, other):
        return self

    __ror__ = __or__


for name in ("bpy", "bmesh", "mathutils"):
    sys.modules.setdefault(name, Stub(name))
from build_red_aerial import beside_red  # noqa: E402


class Straight:
    """A track going north, `left` metres to the west of x = 0."""

    def __init__(self, s0, s1, left=0.0):
        self.s, self.left = np.arange(s0, s1 + 0.5, 0.5), left

    def pos(self, s):
        s = np.asarray(s, float)
        return np.stack([np.full(s.shape, -self.left), s, np.zeros(s.shape)], -1)

    def frame(self, s):
        return np.array([0.0, 1.0, 0.0]), np.array([-1.0, 0.0, 0.0]), np.array([0.0, 0.0, 1.0])


class BesideRed(unittest.TestCase):
    WIDE = 3.0

    def test_reaches_the_girders_end_wherever_that_lies_between_two_metres(self):
        """Read every metre only, the last stub short of the end kept its raised edges and stood in a passing train's way."""
        for end in (404.2, 438.23, 61.999, 62.0, 62.001):
            with self.subTest(end=end):
                (a, c, side), = beside_red(Straight(-10, 500, left=2.0), [Straight(-10, 500)], 0.0, end, self.WIDE)
                self.assertEqual((a, c, side), (0.0, end, -1))

    def test_only_the_part_beside_the_red_track(self):
        (a, c, side), = beside_red(Straight(-10, 500), [Straight(100, 200, left=2.0)], 0.0, 400.0, self.WIDE)
        self.assertAlmostEqual(a, 100, delta=7)
        self.assertAlmostEqual(c, 200, delta=7)
        self.assertEqual(side, 1)

    def test_nothing_beside_a_track_that_is_clear(self):
        self.assertEqual(beside_red(Straight(-10, 500, left=9.0), [Straight(-10, 500)], 0.0, 100.0, self.WIDE), [])
