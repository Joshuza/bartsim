"""southbound.py : which file says where the Red Line's southbound track is.

Two files describe it, in the same format ([s, x, y, z, s_main] rows):

    TRAINS  assets/sf/centerline_red_toward_millbrae.json, where southbound trains run: the sim drives
            them on it (pipeline/build_reverse_lines.py makes it).
    LAID    assets/sf/centerline_red_other.json, the older line most builders were written against,
            and the one track_red_other*.glb is laid on (blender/build_red_line_track.sh).

They agree within 5 cm everywhere except the stretches in APART (measured from the finished
models). There LAID is not where trains run: in the Transbay
Tube and through West Oakland nothing lies on it (the trains' rails, third rail and platform edges follow
TRAINS), and south of Daly City it is where track_red_other_s-3000.glb draws a track beside theirs.
A script that reads LAID over those stretches has to say which it means; check() raises unless it does.

    python3 pipeline/southbound.py      self-check
"""
from __future__ import annotations

from pathlib import Path

SF = Path(__file__).resolve().parents[1] / "assets" / "sf"
TRAINS = SF / "centerline_red_toward_millbrae.json"
LAID = SF / "centerline_red_other.json"
APART = ((-2744.0, -2213.0, 4.85), (10658.0, 17865.0, 2.65), (17887.0, 19909.0, 0.65))  # s_main from, to, most metres apart


def check(path: Path, s0: float, s1: float, laid: bool = False) -> None:
    """Raise if path is LAID and s0 to s1 (the Red Line's own s) reaches a stretch where LAID is not where
    trains run, unless the caller means the laid model (laid=True)."""
    if laid or Path(path).resolve() != LAID.resolve():
        return
    for a, b, apart in APART:
        if min(s0, s1) <= b and max(s0, s1) >= a:
            raise ValueError(
                f"{LAID.name} runs up to {apart} m from where southbound trains run over s {a:.0f} to {b:.0f}. "
                f"Read {TRAINS.name} for the trains' track, or pass laid=True if you mean the track_red_other model.")


def self_check() -> None:
    check(LAID, 0.0, 10000.0)  # the SF subway: the two agree
    check(TRAINS, -2500.0, -2400.0)  # the right file never raises
    check(LAID, -2500.0, -2400.0, laid=True)
    for s in (-2477.0, 12000.0, 19659.0):
        try:
            check(LAID, s, s)
        except ValueError as e:
            assert TRAINS.name in str(e)
        else:
            raise AssertionError(f"{LAID.name} at s {s} should raise")
    print("southbound self-check passed")


if __name__ == "__main__":
    self_check()
