"""The soft shadows where a bench meets its floor and its wall, for build_station_dressing.py.

Every bench has a shadow of its own shape, mark_under_<bench>, that goes where the bench goes. Each is made of the one round shadow
of dressing_sheet.py, cut along its middle: its dark centre lies along the bench's foot, and it fades to nothing at the outer edge.
"""
import math
from collections.abc import Callable

LIFT = 0.003  # over the floor, and off the wall
TURNS = 5  # pieces in the round of a corner
SHADOW = "shadow"
Point = tuple[float, float]


def on_floor(a: float, b: float) -> tuple[float, float, float]:
    return a, LIFT, b


def on_wall(back: float) -> Callable[[float, float], tuple[float, float, float]]:
    return lambda a, b: (a, b, back + LIFT)


def fade(kind, corners: list[tuple[Point, float, float]], inner: float, wide: float, pale: float, place: Callable, fill: bool = False) -> None:
    """A band `wide` metres broad outside a line of corners, each a point and the first and last way (degrees) the band looks there.
    inner: how far from the corners it begins. pale: 0 begins at the shadow's darkest, 1 at nothing. fill: also dark inside the line."""
    rays = [(point, math.radians(first + (last - first) * k / TURNS)) for point, first, last in corners for k in range(TURNS + 1 if last != first else 1)]
    line = [[(x + reach * math.cos(way), y + reach * math.sin(way)) for (x, y), way in rays] for reach in (inner, inner + wide)]
    dark, none = (0.5 + 0.5 * pale, 0.5), (1.0, 0.5)
    for k in range(len(rays) - 1):
        near, after, out, beyond = line[0][k], line[0][k + 1], line[1][k], line[1][k + 1]
        if math.dist(near, after) < 1e-6:
            facing(kind, [near, out, beyond], [dark, none, none], place)
        else:
            facing(kind, [near, out, beyond, after], [dark, none, none, dark], place)
    if fill:
        facing(kind, [p for k, p in enumerate(line[0]) if k == 0 or math.dist(p, line[0][k - 1]) > 1e-6][:-1], None, place, dark)


def facing(kind, points: list[Point], shares: list[Point] | None, place: Callable, share: Point = (0.5, 0.5)) -> None:
    """One face, turned to look up from the floor or out from the wall."""
    shares = shares or [share] * len(points)
    turn = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]))
    flipped = place is on_floor  # x and z turn the other way round, seen from above
    if (turn > 0) == flipped:
        points, shares = points[::-1], shares[::-1]
    kind.face([place(*p) for p in points], SHADOW, shares)


def standing(kind, half_long: float, half_deep: float, wide: float, pale: float = 0.0, inner: float = 0.0):
    """Under a bench that stands free."""
    x, z = half_long, half_deep
    around = [((x, z), 0, 90), ((-x, z), 90, 180), ((-x, -z), 180, 270), ((x, -z), 270, 360), ((x, z), 360, 360)]
    fade(kind, around, inner, wide, pale, on_floor, fill=True)
    return kind


def against_wall(kind, half_long: float, front: float, back: float, low: float, seat: float, floor_pale: float = 0.0):
    """Round a bench with its back to a wall: on the floor before and beside it, on the wall over and beside it, and along the back
    of its seat. low: the lowest part that touches the wall."""
    x = half_long
    fade(kind, [((x, back), 0, 0), ((x, front), 0, 90), ((-x, front), 90, 180), ((-x, back), 180, 180)], 0.0, 0.36, floor_pale, on_floor)
    fade(kind, [((x, low), 0, 0), ((x, seat), 0, 90), ((-x, seat), 90, 180), ((-x, low), 180, 180)], 0.0, 0.20, 0.15, on_wall(back))
    if low > 0:  # it hangs: the wall under it is darkest of all, and so is the floor
        fade(kind, [((-x, low), 270, 270), ((x, low), 270, 270)], 0.0, low, 0.0, on_wall(back))
        facing(kind, [(-x, back), (x, back), (x, front), (-x, front)], None, on_floor, (0.5 + 0.5 * floor_pale, 0.5))
    seat_line = lambda a, b: (a, seat + LIFT, b)  # noqa: E731
    kind.face([seat_line(-x, back + 0.12), seat_line(x, back + 0.12), seat_line(x, back), seat_line(-x, back)], SHADOW, [(1.0, 0.5), (1.0, 0.5), (0.55, 0.5), (0.55, 0.5)])
    return kind
