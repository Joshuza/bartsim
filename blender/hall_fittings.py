"""What stands in a fare hall over the platforms, beside the gates, booths and ticket machines of station_down.py: a lift
with real doors, doors to the street, and San Bruno's lamp posts. Used by san_bruno_hall.py, south_san_francisco_hall.py,
ashby_mezzanine.py, colma_hall.py and millbrae_concourse.py.

Sources:
  [PHOTO]   Commons, data/stations/red_survey/*/photos. "Platform elevator at South San Francisco station, December 2020": a
            steel frame about 1.45 m wide, two leaves with a tall dark pane each, the call plate on the right, blue
            "Elevator" boards. "Elevators at Ashby station, March 2018": a steel lift with the same doors at the upper
            floor. "Platforms of San Bruno BART station 20260813": a post with four saucer lamps at two heights.

Self-check, no Blender needed: python3 blender/hall_fittings.py
"""
from __future__ import annotations

import functools
import math
from types import SimpleNamespace

import station_down as D
import station_kit as K
import station_open as O

DOOR_W, DOOR_H, FRAME = 1.2, 2.13, 0.12  # [PHOTO]
GLOBES = ((0.55, 3.05), (0.55, 2.55))  # [PHOTO] (reach, height) of the two pairs


@functools.lru_cache(maxsize=1)
def finishes() -> SimpleNamespace:
    """station_down.py's hall finishes and the three it lacks. A builder makes one station, so one set is enough."""
    H = D.materials()
    H.board = K.material("hall_board", (0.02, 0.17, 0.48), 0.5, emit=0.5)
    H.globe = K.material("hall_globe", (1.0, 0.80, 0.58), 0.5, emit=2.5)
    H.letters = K.material("hall_letters", (0.92, 0.94, 0.96), 0.5, emit=0.8)
    return H


def _letters(st, H, name: str, words: str, cap: float, s: float, l: float, u: float, facing: tuple[int, int]) -> None:
    """Words on an upright board, read from the side that facing (along s, along l) points to."""
    t = K.text(st, name, words, cap, H.letters, font=O.FONT, crisp=True)
    turn = {(0, -1): 0.0, (0, 1): math.pi, (1, 0): math.pi / 2, (-1, 0): -math.pi / 2}[facing]
    t.location, t.rotation_euler = (st.x(s) + 0.006 * facing[0], l + 0.006 * facing[1], u), (math.pi / 2, 0.0, turn)


def lift_door(st, M, H, name: str, s: float, facing: int, mid: float, floor: float, words: bool = True) -> None:
    """[PHOTO] a steel frame on the shaft's face at s with two leaves, a tall dark pane in each, and the call plate."""
    out = lambda a, b: tuple(sorted((s + facing * a, s + facing * b)))  # noqa: E731
    half, top = DOOR_W / 2, floor + DOOR_H
    for k, side in enumerate((-1, 1)):
        K.box(st, f"{name}_jamb_{k}", out(-0.01, 0.06), tuple(sorted((mid + side * half, mid + side * (half + FRAME)))), (floor, top + FRAME), M.steel, drop="z-")
        K.box(st, f"{name}_leaf_{k}", out(-0.01, 0.02), tuple(sorted((mid + side * 0.006, mid + side * half))), (floor, top), M.steel, (1.0, 2.0), drop="z- z+")
        K.box(st, f"{name}_pane_{k}", out(0.02, 0.026), (mid + side * half / 2 - 0.11, mid + side * half / 2 + 0.11), (floor + 0.45, floor + 1.95), M.trim)
    K.box(st, f"{name}_head", out(-0.01, 0.06), (mid - half, mid + half), (top, top + FRAME), M.steel)
    K.box(st, f"{name}_seam", out(-0.01, 0.005), (mid - 0.006, mid + 0.006), (floor, top), M.trim, drop="z- z+")
    call = mid + facing * (half + FRAME + 0.22)  # on the right of somebody who faces the door
    K.box(st, f"{name}_call", out(0.0, 0.02), (call - 0.09, call + 0.09), (floor + 0.95, floor + 1.25), M.steel)
    K.box(st, f"{name}_button", out(0.02, 0.03), (call - 0.025, call + 0.025), (floor + 1.08, floor + 1.13), M.lamp, crisp=True)
    if words:
        K.box(st, f"{name}_board", out(0.0, 0.05), (mid - 0.62, mid + 0.62), (top + 0.22, top + 0.50), H.board, crisp=True)
        _letters(st, H, f"{name}_words", "Elevator", 0.20, s + facing * 0.05, mid, top + 0.26, (facing, 0))


def shaft(st, M, H, name: str, s: tuple[float, float], l: tuple[float, float], top: float, doors: list[tuple[float, int]], skin,
          tile: tuple[float, float] = (2.0, 2.0), seams: bool = False) -> None:
    """A lift's shaft from the platform up to top, with a door at each (floor, facing)."""
    K.box(st, f"{name}_shaft", s, l, (O.PLAT, top), skin, tile, drop="z-")
    mid = (l[0] + l[1]) / 2
    for k, (floor, facing) in enumerate(doors):
        lift_door(st, M, H, f"{name}_door_{k}", s[1] if facing > 0 else s[0], facing, mid, floor)
    if not seams:
        return
    for k, (face, side) in enumerate(((l[0], -1), (l[1], 1))):  # the joints of the sheet steel
        ll = tuple(sorted((face, face + side * 0.004)))
        for j in (1, 2):
            x = s[0] + (s[1] - s[0]) * j / 3
            K.box(st, f"{name}_seam_{k}_{j}", (x - 0.008, x + 0.008), ll, (O.PLAT, top), M.trim, drop="z- z+")
        for j, u in enumerate((O.PLAT + 0.15, O.PLAT + DOOR_H + FRAME)):
            K.box(st, f"{name}_band_{k}_{j}", s, ll, (u - 0.008, u + 0.008), M.trim)


def street_doors(st, M, name: str, s: float, l: float, side: int, floor: float, count: int, pane) -> None:
    """Glass doors to the street in the wall at l, seen from inside; side: the way the wall's face looks along l."""
    wide, high = 1.05, 2.3
    a, b = s - count * wide / 2, s + count * wide / 2
    out = lambda x, y: tuple(sorted((l + side * x, l + side * y)))  # noqa: E731
    K.box(st, f"{name}_panes", (a, b), out(0.05, 0.07), (floor + 0.1, floor + high), pane, crisp=True)
    K.box(st, f"{name}_foot", (a, b), out(0.05, 0.10), (floor, floor + 0.12), M.steel, drop="z-")
    K.box(st, f"{name}_head", (a - 0.06, b + 0.06), out(0.0, 0.14), (floor + high, floor + high + 0.14), M.steel)
    for k in range(count + 1):
        K.box(st, f"{name}_post_{k}", (a + k * wide - 0.04, a + k * wide + 0.04), out(0.0, 0.11), (floor, floor + high), M.steel, drop="z- z+")
        if k < count:
            K.box(st, f"{name}_bar_{k}", (a + k * wide + 0.12, a + (k + 1) * wide - 0.12), out(0.09, 0.13), (floor + 1.0, floor + 1.06), M.steel)


def globe_post(st, M, H, name: str, s: float, l: float, floor: float) -> None:
    """[PHOTO, San Bruno] a slim post with two pairs of saucer lamps, one pair along the track and a lower one across it."""
    top = floor + max(h for _, h in GLOBES)
    K.cylinder(st, f"{name}_post", s, l, (floor, top + 0.15), 0.05, M.post, 12, caps=True)
    K.cylinder(st, f"{name}_foot", s, l, (floor, floor + 0.12), 0.11, M.post, 12, caps=True)
    for k, (reach, high) in enumerate(GLOBES):
        arm = (reach, 0.0) if k == 0 else (0.0, reach)
        K.pipe(st, f"{name}_arm_{k}", [(st.x(s - arm[0]), l - arm[1], floor + high + 0.16), (st.x(s + arm[0]), l + arm[1], floor + high + 0.16)], 0.02, M.post)
        for side in (-1, 1):
            x, y, u = s + side * arm[0], l + side * arm[1], floor + high
            K.lathe(st, f"{name}_shade_{k}_{side}", [(0.0, 0.16), (0.06, 0.14), (0.20, 0.03), (0.20, 0.0)], x, y, u, M.post, 16)
            K.lathe(st, f"{name}_globe_{k}_{side}", [(0.19, 0.0), (0.14, -0.08), (0.06, -0.13), (0.0, -0.14)], x, y, u, H.globe, 16, crisp=True)


def self_check() -> None:
    assert 2.0 < DOOR_H < 2.3 and DOOR_W >= 1.07, "a lift door takes a wheelchair: 42 in"  # ADA 407.3.6, centre opening
    assert GLOBES[0][1] - GLOBES[1][1] > 0.4, "the two pairs of globes touch"
    print("hall_fittings: self-check passed")


if __name__ == "__main__":
    self_check()
