"""Where the pictures of SFO's terminal end lie: shared by proc_sfo_concourse.py, which draws them in plain Python, and
build_station_sfo_concourse.py, which runs in Blender, where the drawing library is missing."""
from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

OUT = Path(__file__).resolve().parent.parent / "data" / "stations" / "sfo_concourse" / "tex_proc"
JOINT_M = 3.0  # between the floor's joints
PAGE = 2048  # the page of signs, in pixels each way


class Spot(NamedTuple):
    """Where a sign lies on the page, in pixels: left, top, width, height."""
    x: int
    y: int
    w: int
    h: int

    def uv(self) -> tuple[float, float, float, float]:
        """As a picture's uv, bottom left to top right, half a pixel in so that no neighbour shows at the rim."""
        return ((self.x + 0.5) / PAGE, 1 - (self.y + self.h - 0.5) / PAGE, (self.x + self.w - 0.5) / PAGE, 1 - (self.y + 0.5) / PAGE)


SPOTS = {
    "welcome": Spot(0, 0, 1024, 120), "city": Spot(1024, 0, 1024, 120),
    "airport": Spot(0, 130, 1500, 130), "exit_green": Spot(1510, 130, 260, 130),
    "way_out": Spot(0, 270, 1024, 136), "to_trains": Spot(1024, 270, 1024, 136),
    "tickets": Spot(0, 416, 760, 96), "information": Spot(770, 416, 400, 96), "agent": Spot(1180, 416, 500, 96),
    "machine": Spot(0, 520, 360, 740), "change": Spot(370, 520, 360, 740), "map": Spot(740, 520, 500, 740),
    "screen": Spot(1250, 520, 790, 470), "hours": Spot(1250, 1000, 330, 260), "wet": Spot(1590, 1000, 190, 260),
    "stand": Spot(0, 1270, 400, 660), "picture_0": Spot(410, 1270, 540, 380), "picture_1": Spot(960, 1270, 540, 380), "picture_2": Spot(1508, 1270, 540, 380),
    "poster": Spot(410, 1660, 260, 380), "trains": Spot(680, 1660, 440, 380), "manners": Spot(1130, 1660, 440, 380), "terminals": Spot(1580, 1660, 440, 380),
}
