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


def even(points: np.ndarray, ripple_m: float = RIPPLE_M, spacing_m: float = 2.0, weight: np.ndarray | None = None) -> np.ndarray:
    """The smooth line through points spacing_m apart. Ripples shorter than ripple_m go, longer bends stay.
    weight (1 for an ordinary point) holds the line onto the points where it is large, as at a joint."""
    n = len(points)
    w = diags(np.ones(n) if weight is None else weight)
    d3 = diags([-1.0, 3.0, -3.0, 1.0], [0, 1, 2, 3], shape=(n - 3, n))
    stiff = (ripple_m / (2 * np.pi * spacing_m)) ** 6
    return splu((w + stiff * d3.T @ d3).tocsc()).solve(w @ points)


def even_track(s: np.ndarray, en: np.ndarray, stations: list[dict], held: list[tuple[float, float]],
               ripple_m: float = RIPPLE_M) -> np.ndarray:
    """A whole track evened out, except where it has to stay: along the platforms, whose edges stand 5 cm from
    the cars, and in the held stretches, where it lies on another track."""
    stay = np.zeros(len(s), bool)
    for a, b in [(st["s_platform_start"] - PLATFORM_PAST_M, st["s_platform_end"] + PLATFORM_PAST_M) for st in stations] + held:
        stay |= (s >= a) & (s <= b)
    return np.where(stay[:, None], en, even(en, ripple_m, weight=np.where(stay, 1e6, 1.0)))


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
    held = even(raw, weight=np.where(s < 40, 1e6, 1.0))
    assert np.hypot(*(held - raw)[:20].T).max() < 0.01, "a held stretch stays put"


if __name__ == "__main__":
    check()
    print("alignment: ok")
