"""One smooth line through a track as the map draws it.

A map draws a curve as short straight pieces between hand-placed points, 20 to 30 m apart and a few decimetres
off. A railway's curve has no such corners: its bend (one over the radius) grows and falls evenly, because a
train thrown from straight to curved in one step would lurch. So the line here is the one that stays nearest the
map's points while the bend changes as evenly as it can along the way (least squares on the points, with a
penalty on the third difference, which is the rate the bend changes at).

Run the check:  uv run --with numpy,scipy pipeline/alignment.py
"""
import numpy as np
from scipy.sparse import diags
from scipy.sparse.linalg import splu

RIPPLE_M = 100.0  # mapped points lie up to 30 m apart, and their errors repeat every 50 to 80 m
HEIGHT_RIPPLE_M = 60.0  # the same for the heights: it rounds a break in the slope and moves the rail 5 cm at most
PLATFORM_PAST_M = 20.0  # a platform's track stays put this far past its ends


def even(points: np.ndarray, ripple_m: float = RIPPLE_M, spacing_m: float = 2.0, fixed: np.ndarray | None = None) -> np.ndarray:
    """The smooth line through points spacing_m apart. Ripples shorter than ripple_m go, longer bends stay.
    Fixed samples are kept exactly, and the bend penalty includes both sides of their boundaries."""
    n = len(points)
    d3 = diags([-1.0, 3.0, -3.0, 1.0], [0, 1, 2, 3], shape=(n - 3, n))
    stiff = (ripple_m / (2 * np.pi * spacing_m)) ** 6
    system = (diags(np.ones(n)) + stiff * d3.T @ d3).tocsc()
    if fixed is None or not fixed.any():
        return splu(system).solve(points)
    free = ~fixed
    if not free.any():
        return points.copy()
    # Solve for just the movable points. The old fit snapped the platform points
    # back after smoothing, which could reintroduce a kink at a held boundary.
    fitted = points.copy()
    rhs = points[free] - system[free][:, fixed] @ points[fixed]
    fitted[free] = splu(system[free][:, free].tocsc()).solve(rhs)
    return fitted


def even_track(s: np.ndarray, en: np.ndarray, stations: list[dict], held: list[tuple[float, float]],
               ripple_m: float = RIPPLE_M) -> np.ndarray:
    """A whole track evened out, except where it has to stay: along the platforms, whose edges stand 5 cm from
    the cars, and in the held stretches, where it lies on another track."""
    stay = np.zeros(len(s), bool)
    for a, b in [(st["s_platform_start"] - PLATFORM_PAST_M, st["s_platform_end"] + PLATFORM_PAST_M) for st in stations] + held:
        stay |= (s >= a) & (s <= b)
    return even(en, ripple_m, fixed=stay)


def even_heights(s: np.ndarray, u: np.ndarray, stations: list[dict], held: list[tuple[float, float]]) -> np.ndarray:
    """The track's heights evened out in the same way, so its slope has no breaks."""
    return even_track(s, u[:, None], stations, held, HEIGHT_RIPPLE_M)[:, 0]


def bend(en: np.ndarray, s: np.ndarray) -> np.ndarray:
    """One over the radius at each point of a line, positive to the left."""
    heading = np.unwrap(np.arctan2(*np.gradient(en, axis=0).T[::-1]))
    return np.gradient(heading, s)


def check() -> None:
    s = np.arange(0.0, 600.0, 2.0)
    # a curve of radius 150 m with eased ends
    heading = np.cumsum(np.interp(s, [150, 210, 400, 460], [0, 1 / 150, 1 / 150, 0])) * 2.0
    true = np.cumsum(np.column_stack([np.cos(heading), np.sin(heading)]), axis=0) * 2.0
    knots = np.arange(0, 300, 12)
    drawn = true[knots] + np.random.default_rng(1).normal(0, 0.1, (len(knots), 2))  # a mapper's points, 24 m apart, 0.1 m off
    raw = np.column_stack([np.interp(s, s[knots], drawn[:, k]) for k in (0, 1)])
    line = even(raw)
    inside = slice(20, -35)
    jerk = lambda en: np.abs(np.diff(bend(en, s)))[inside].max()  # noqa: E731
    assert jerk(raw) > 0.01 and jerk(line) < 0.0005, "the corners are gone"
    assert np.hypot(*(line - true)[inside].T).max() < 0.75, "and the line is still where the track is (a 24 m chord stands 0.48 m inside this curve)"
    assert abs(np.abs(bend(line, s)).max() - 1 / 150) < 0.0008, "with the same radius"
    fixed = s < 40
    held = even(raw, fixed=fixed)
    assert np.array_equal(held[fixed], raw[fixed]), "a held stretch stays put"
    # A straight platform and its buffers remain pinned while an off-line
    # survey point on the approach is smoothed out.
    platform = {"s_platform_start": 200, "s_platform_end": 400}
    en = np.column_stack((s, np.zeros(len(s))))
    en[s == 164, 1] = 0.5
    fitted = even_track(s, en, [platform], [])
    assert np.array_equal(fitted[(s >= 180) & (s <= 420)], en[(s >= 180) & (s <= 420)])
    assert abs(fitted[s == 164, 1].item()) < 0.1
    assert np.max(np.abs(bend(fitted, s))) < 0.002


if __name__ == "__main__":
    check()
    print("alignment: ok")
