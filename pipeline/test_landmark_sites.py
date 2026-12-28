"""Checks of pipeline/landmark_sites.py that need no network:  uv run --with numpy --with scipy --with shapely --with pillow python pipeline/test_landmark_sites.py"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landmark_sites as sites  # noqa: E402


class BareGround(unittest.TestCase):
    def test_a_point_without_a_height_is_named_and_the_rest_are_kept(self) -> None:
        def service(command, **_):
            good = "x=-122.40000" in command[-1]
            return subprocess.CompletedProcess(command, 0, b'{"value": "12.34"}' if good else b"<html>busy</html>")

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(sites, "GROUND", Path(folder) / "ground.json"), \
                mock.patch.object(sites.subprocess, "run", service), mock.patch.object(sites.time, "sleep"), \
                mock.patch.object(sites, "scale", lambda: (1.0, 1.0)), mock.patch.object(sites.fc, "ORIGIN", (37.0, -122.0)):
            with self.assertRaises(SystemExit) as stop:
                sites.bare_ground([(-0.4, 0.0), (-0.5, 0.0)])
            self.assertIn("37.00000,-122.50000", str(stop.exception))
            self.assertEqual(json.loads(sites.GROUND.read_text()), {"37.00000,-122.40000": 12.3})


if __name__ == "__main__":
    unittest.main()
