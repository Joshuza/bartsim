"""Plates that close the larger holes where two tunnel models, or a tunnel and a station, have different shapes.

    python3 pipeline/tunnel_plates.py      # checks the list

Where a round bore meets a station with a flat wall, or a walkway starts, nothing closes the space between the two
outlines, and the sky shows through. pipeline/tunnel_seams.py finds the thin seams by measuring;
these are few and each is different, so they are listed by hand. It adds them to its list, and
blender/build_tunnel_seams.py builds both.

A plate is a strip: a row of pairs of points, inner edge and outer edge. The inner edge is the wall of the narrower
piece. The outer edge goes well past the wider piece, whose wall hides the rest. A point is (metres along the track
from the plate's place, metres to the left of the track's middle, metres over the rail).
"""
import math

import numpy as np

from tunnel_sections import Line

LINES = {"north": "centerline_red", "south": "centerline_red_toward_millbrae"}
FLOOR = -0.46  # a little under the trackway
OFF = 0.01  # a plate stands this far inside the hollow it closes: in the plane of the next wall's end the two would flicker,
# and the web copy of a tunnel rounds its points to 4 mm
WALKWAY = (1.66, 0.74)  # the side and the top of the walkway in all the tunnels
TUBE = (0.21, 1.61, 2.57)  # the Transbay Tube's bore: its middle and its radius
CONCRETE = (0.31, 1.59, 2.595)  # the bore of concrete rings beyond Glen Park; the bore of steel after it is 15 cm wider all round


def wall(points: list, out: float, x: float = 0.0) -> list:
    """From the wall through points (l, u) to l = out."""
    return [[(x, l, u), (x, out, u)] for l, u in points]


def step(out: float, low: float = FLOOR, x: float = 0.0) -> list:
    """The end of a walkway."""
    side, top = WALKWAY
    return wall([(side, low), (side, top)], out, x)


def crescent(bore: tuple, first: int, last: int, out_m: float, lean: float, x: float = 0.0) -> list:
    """The space outside a round bore from one angle to another (0 is left, 90 is up). lean: the joint stands square to a track that
    climbs or falls, so it moves this much along for each metre up."""
    l0, u0, r = bore
    turn = [(math.cos(math.radians(a)), math.sin(math.radians(a))) for a in range(first, last + 1, 5)]
    ring = [[(l0 + c * k, u0 + s * k) for k in (r, r + out_m)] for c, s in turn]
    return [[(x + lean * u, l, u) for l, u in pair] for pair in ring]


def under(low: float, right: float, left: float) -> list:
    """A strip just below a floor that ends at a plate: what shows in the crack between the two."""
    return [[(-0.2, l, low), (0.2, l, low)] for l in (right, left)]


def sleeve(section: list, length: float) -> list:
    """A short piece of tunnel: the corners of its section, all round, from the plate's place to length further on."""
    return [[(0.0, l, u), (length, l, u)] for l, u in section + section[:1]]


PLATFORM_END = wall([(1.69, 0.73), (1.69, 1.07)], 4.95, 0.01)
LEDGE_END = wall([(-2.0, FLOOR), (-2.0, 0.93), (-1.89, 0.93), (-1.89, 1.11)], -2.6)
# 16th St, where the train leaves: past the flat walls and the roof stands a wider round hole, open behind them
MISSION_END = [wall([(-2.25, FLOOR), (-2.25, 4.45)], -3.0), wall([(2.75, 0.73), (2.75, 4.45)], 3.6),
               [[(0.0, l, 4.45), (0.0, l, 4.9)] for l in (-3.0, 3.6)]]
# the station's box at Balboa Park, a centimetre larger all round so that its end lies over the station's
BALBOA_BOX = [(-2.26, FLOOR), (-2.26, 4.46), (2.76, 4.46), (2.76, 0.72), (1.68, 0.72), (1.68, FLOOR)]
# (track, metres along that track, the strips there)
LIT = {("north", 6464.49), ("north", 2148.06)}  # these stand beside a lit station wall
PLATES = (
    # San Bruno and South San Francisco: the walkway starts where the station ends
    ("north", -11852.14, [step(2.82, x=OFF)]),
    ("north", -7946.30, [step(2.82)]),
    # San Bruno, the other way: the tunnel is wider than the station on the right
    ("south", 54164.82, [wall([(-2.35, FLOOR), (-2.35, 4.5)], -3.0)]),
    # Glen Park: the station's right wall stands inside the bore; on the left the walkway goes on to the platform's end
    ("north", 2148.06, [
        wall([(-1.83, FLOOR), (-1.83, 0.3), (-2.05, 0.55), (-2.05, 4.0)], -2.64),
        [[(-0.08, 1.66, FLOOR), (0.94, 1.66, FLOOR)], [(-0.08, 1.66, 0.74), (0.94, 1.66, 0.74)], [(-0.08, 3.3, 0.74), (0.94, 3.3, 0.74)]],
        wall([(1.70, 0.74), (1.70, 0.97)], 3.3, 0.94 + OFF),  # ends just under the platform, or it shows as a black kerb behind the gate
    ]),
    # Glen Park, the other way: here the bore reaches a little into the station, and its walkway with it
    ("south", 39928.49, [wall([(-1.82, FLOOR), (-1.82, 0.3), (-2.04, 0.55), (-2.04, 4.0)], -2.6), wall([(1.70, 0.74), (1.70, 1.07)], 3.3)]),
    # Between Glen Park and 24th St: from concrete rings to a wider bore of steel, open all round
    ("north", 3397.60, [crescent(CONCRETE, -25, 235, 0.5, 0.0, OFF)]),
    ("south", 38896.44, [crescent(CONCRETE, -25, 235, 0.5, 0.0, -OFF)]),
    # 24th St, the other track: the walkway starts where the two tracks part
    ("south", 37245.66, [step(2.82)]),
    # 24th St and 16th St: the end of the platform, where the train comes in
    ("north", 4822.40, [PLATFORM_END]),
    ("south", 37264.54, [PLATFORM_END]),
    ("north", 6247.90, [PLATFORM_END]),
    ("south", 35842.33, [PLATFORM_END]),
    # The ledge on the right begins there too
    ("north", 4818.61, [LEDGE_END]),
    ("north", 6242.07, [LEDGE_END]),
    # The Transbay Tube's first bore is a little narrower than the steel bore before it, and its walkway is narrower too
    ("north", 10760.77, [crescent(TUBE, -20, 215, 0.5, 0.04), wall([(1.66, FLOOR), (1.66, 0.73)], 2.95)]),
    # The tube's Oakland end: from the round bore into a square box
    ("north", 16717.31, [step(2.82), wall([(-2.24, FLOOR), (-2.24, 3.2)], -2.7)]),
    # 12th St and 19th St, the other track: the station's flat wall stands inside the round bore. At 12th St the tunnel's end
    # wall leans with the grade, from a centimetre ahead at the floor to 5 behind at the roof; the plate stands clear of it.
    ("south", 19940.64, [wall([(2.29, FLOOR), (2.29, 3.35), (1.28, 4.7)], 3.35, 0.025)]),
    ("south", 19358.25, [wall([(1.82, FLOOR), (1.82, 3.35), (0.82, 4.7)], 3.35)]),
    # The rest shows when one looks back the way the train came, or over from the platform.
    # San Bruno and South San Francisco: the walkway ends where the station begins
    ("north", -12107.60, [step(2.82, x=-OFF)]),
    ("north", -8201.71, [step(2.82, x=-OFF)]),
    # San Bruno, the other track: the tunnel is wider than the station on the right, and its floor lies a centimetre higher,
    # out to the far wall of the second track
    ("south", 54420.36, [
        wall([(-2.35, FLOOR), (-2.35, 4.5)], -3.0),
        *[[[(0.0, l, -0.48), (0.0, l, -0.439)] for l in ends] for ends in ((-2.82, -1.66), (1.66, 9.1))],
        [[(OFF, l, 4.445), (OFF, l, 4.6)] for l in (-2.82, 9.1)],
        under(-0.495, -2.82, 9.1),
    ]),
    # Between Balboa Park and Daly City: the walkway ends where the two tracks come together
    ("south", 42297.48, [step(2.82)]),
    # Before Embarcadero, the Millbrae-bound track: the walkway stops where the double box begins and goes on
    # where it ends
    ("south", 32187.45, [step(2.82, x=-OFF)]),
    ("south", 32294.49, [step(2.82, x=OFF)]),
    # 16th St: the end of the platform, where the train leaves
    ("south", 36052.73, [PLATFORM_END]),
    ("north", 6464.49, MISSION_END),
    # 24th St and 16th St: the ledge on the far side ends there too
    ("south", 37482.02, [LEDGE_END]),
    ("south", 36058.60, [LEDGE_END]),
    # Balboa Park, the Millbrae-bound track: the station's box ends 2.7 m before the tunnel begins, open to the sky. The station's
    # builder now closes it; take this out when the station model is built again.
    # The tunnel is wider than that box on both sides.
    ("south", 41763.06, [
        sleeve(BALBOA_BOX, 2.72),
        wall([(-2.26, FLOOR), (-2.26, 4.46)], -3.0, OFF),
        wall([(1.68, FLOOR), (1.68, 0.72), (2.76, 0.72), (2.76, 4.46)], 6.6, OFF),
        [[(OFF, l, 4.44), (OFF, l, 4.6)] for l in (-3.0, 6.6)],  # the centimetre between the two roofs
        under(-0.475, -3.0, 6.6),
    ]),
    # 12th St and 19th St, where the train leaves: the same flat wall inside the round bore
    ("south", 20217.59, [wall([(2.31, FLOOR), (2.31, 3.35), (1.29, 4.7)], 3.35)]),
    ("south", 19636.23, [wall([(2.29, FLOOR), (2.29, 3.35), (1.27, 4.7)], 3.35)]),
)


def world(line: Line, own: float, point: tuple) -> list[float]:
    x, l, u = point
    ahead = line.ahead(own)
    flat = np.array([ahead[0], ahead[1], 0.0]) / math.hypot(ahead[0], ahead[1])
    at = line.pos(own + x) + np.array([-flat[1], flat[0], 0.0]) * l + [0.0, 0.0, u]
    return [round(float(v), 4) for v in at]


def rows() -> list[dict]:
    """The plates as rows of the seam list, with s along the main track."""
    lines = {track: Line(name) for track, name in LINES.items()}
    return [{"track": track, "s": round(float(np.interp(own, lines[track].s, lines[track].main)), 2), "plate": True, **({"lit": True} if (track, own) in LIT else {}),
             "strips": [[[world(lines[track], own, p) for p in pair] for pair in strip] for strip in strips]}
            for track, own, strips in PLATES]


def check() -> None:
    for track, own, strips in PLATES:
        for strip in strips:
            assert len(strip) > 1 and all(len(pair) == 2 for pair in strip), (track, own)
            for pair in strip:
                for _, l, u in pair:  # beside the train, or further from its middle than its roof's corners (1.6 m out, 3.2 m up)
                    assert abs(l) >= 1.65 or math.hypot(l, u - 1.6) > 2.35, (track, own, l, u)
    print(len(rows()), "plates")


if __name__ == "__main__":
    check()
