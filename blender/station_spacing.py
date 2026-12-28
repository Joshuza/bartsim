"""Places at even steps along a platform: the posts, lamps and boards of the station builders (build_station_*.py).

  python3 blender/station_spacing.py    runs its check
"""


def spaced(a: float, b: float, step: float) -> list[float]:
    """a, a + step, a + 2 step and so on, as long as they are less than b."""
    out, s = [], a
    while s < b:
        out.append(s)
        s += step
    return out


if __name__ == "__main__":
    assert spaced(1.0, 4.0, 1.5) == [1.0, 2.5], "the end itself is left out"
    assert spaced(2.0, 2.0, 1.0) == [], "no room, no places"
    print("station_spacing checks pass")
