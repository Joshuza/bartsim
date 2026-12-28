"""What the open-air track has that the subway's does not: which side the third rail is on, and the
shadow the low sun draws beside each rail. Used by build_track.py. Plain Python, so it checks itself
without Blender:  python3 blender/track_open_air.py

  [CABCAM] BART's 2025 Cab Cam ride "Red Line from Millbrae to Richmond" (video yYVpPqd66FA), one
           frame every 500 m in data/reference/frames/red/north.

Third rail. GO 95 rule 79.3 only puts it opposite a platform. Between stations the frames show it on
the outer side of both tracks (the right of travel) nearly everywhere, and on the inner side along a
few stretches at grade (THIRD_LEFT).

Shadow. In sunny frames a black band lies on the concrete to the right of each rail: the rail's shadow from
the sun 29 degrees up in the west-southwest (sim/src/config.js DAYLIGHT.sunDirection). It is not
painted into the track, over ties and ballast or on slab: the sun shadow maps draw the rails' shadow, and a
painted band would stay black under a cloudy sky,
where the ride film at Daly City (s -3910, -3510) shows one even dusty brown bed. shade_per_height is kept
for the pieces of track it splits.
"""
import math

XY = tuple[float, float]  # (left of travel, up) in metres

# The cover over the third rail: a fibreglass dome, round like half a pipe, open on the track's side, held
# by a bracket every ten feet (BART Fire Manual, rev. 2016, p. 18: "supported every ten feet by a plastic/aluminum
# bracket"). Ride films: Tunnel Vision at Daly City and
# s 23750 to 25000 (near_world/refs/s24250_film.jpg). No drawing gives its size; against the 1.676 m gauge in those
# frames it is about 0.3 m wide, as the flat board was. Points (out from the contact rail's centre toward the field,
# up from its top) round an ellipse 0.145 by 0.13 m, apex 9 cm over the rail (the board's height), from 7 cm under its
# top on the field side to 6 cm over it on the track side, where the collector shoe runs in under it. Four faces,
# each turning under 40 degrees, so build_track.py's sharp-edge angle leaves the dome smooth.
COVER_DOME = tuple((round(0.04 + 0.145 * math.cos(math.radians(t)), 4), round(-0.04 + 0.13 * math.sin(math.radians(t)), 4))
                   for t in (-15.0, 20.0, 55.0, 90.0, 128.0))
COVER_CLAMP = (0.02, -0.06, 0.19, 0.05, 0.10)  # half its length along the track, out from, out to, up from, up to (as COVER_DOME)

# Where our third rail is on the left away from platforms, as the player's arclength. The ends are
# between two frames 500 m apart, put at the nearest station, portal or bridge.
THIRD_LEFT = ((-4850.0, -2650.0), (39150.0, 40850.0))
# [FILM] Our tunnels with the third rail on the left too, as in the open on both sides (player's arclength): the short box
# between Colma and Daly City, whose walkway is on the right (4K film 13:04 to 13:12). It runs on from the open
# track's rail on that side, without a gap or a step.
THIRD_LEFT_UNDER = ((-3778.54, -3630.81),)
PLATFORM_PAD_M = 20.0  # past a platform's end the third rail is still opposite it

SUN = (-0.8, 0.5, 0.4)  # sim/src/config.js DAYLIGHT.sunDirection: x east, y up, z south
SHADE_STEP_M = 50.0  # one strip width per this much track
SHADE_ROUND = 0.1  # widths are rounded to this (metres of shadow per metre of height), so few profiles are made


def third_side(s_main: float, platforms: list[tuple[float, float, str]], s: float) -> int:
    """+1 left, -1 right, of a track in the open at its own arclength s (s_main: the player's beside it).
    platforms: (start, end, side) in its own arclength."""
    for a, b, side in platforms:
        if a - PLATFORM_PAD_M <= s <= b + PLATFORM_PAD_M:
            return 1 if side == "right" else -1
    return 1 if any(a <= s_main <= b for a, b in THIRD_LEFT) else -1


def shade_per_height(tangent: XY) -> float:
    """How far to the left of a track heading along tangent (east, north) the sun throws the shadow
    of a point one metre up (negative: to the right)."""
    n = math.hypot(*tangent)
    left = (-tangent[1] / n, tangent[0] / n)
    east, north = -SUN[0] / SUN[1], SUN[2] / SUN[1]
    return round((east * left[0] + north * left[1]) / SHADE_ROUND) * SHADE_ROUND


def slab_sections(k: float, rail_x: float, head: float, plinth: float, plinth_top: float, invert: float,
                  half_w: float) -> dict[str, list[list[XY]]]:
    """The slab with a plinth under each rail, from left to right, as {"concrete": polylines}. k and head are
    unused (no painted shadow); the callers still pass them."""
    a, b = rail_x + plinth / 2, rail_x - plinth / 2
    line = [(half_w, invert), (a, invert), (a, plinth_top), (b, plinth_top), (b, invert),
            (-b, invert), (-b, plinth_top), (-a, plinth_top), (-a, invert), (-half_w, invert)]
    return {"concrete": [[p, q] for p, q in zip(line, line[1:])]}


# Track fixed to a concrete floor on the ground, by the Red Line's arclength. The sharp film (footage, Tunnel Vision,
# 776 s to 820 s) shows ties up to here, then rails on plinths in one floor across all the tracks up to the viaduct.
# [CABCAM] MacArthur's platform, both ways: plinths on concrete, no ties (red at 335.5 s of the video, red_south frame f0221).
# Daly City: the ride film (Tunnel Vision, frames every 50 m) shows
# ties on our track at s -4180 and slab from -4130; the other track keeps its ties at -4080 and -4030, up to its short tunnel.
# San Bruno's south mouth: the ride film (2KqdAlQvj1A, 10.6 to 11.3 s)
# shows both tracks on a plain concrete slab from about 75 m out up to the face at -14065.
FLOOR_SPANS = [(-14140.0, -14065.0), (-4155.0, -3248.9), (25104.2, 25269.62)]  # the last runs up to the bridge over 40th Street, which is slab anyway
OTHER_FLOOR_SPANS = [FLOOR_SPANS[0], (-3980.0, -3248.9), FLOOR_SPANS[2]]
# The floor's colour between the plinths. San Bruno's film (2KqdAlQvj1A, 11.0 s) reads a pale grey (163, 154, 141) and
# MacArthur's platform (red_south f0221) a warm grey (142, 126, 112), with rust only on the plinths and fasteners. Daly City's
# film (slab_start.jpg above) shows the floor rust brown, (95, 45, 31) between the rails, so it keeps the aerial deck's rust.
GREY_FLOOR_SPANS = [FLOOR_SPANS[0], FLOOR_SPANS[2]]
# The SFO track's aerial, from the San Bruno floor south to the wye (its whole bridge, by the Red Line's s): the Yellow Line's
# ride film from the airport (2KqdAlQvj1A, 1 to 10 s) shows its deck floor a
# pale warm grey the length of the aerial, with rust on the plinths and rails; at San Bruno's mouth (157, 145, 124).
OTHER_GREY_DECK_SPANS = [(-15648.0, -14131.0)]
FLOOR_HALF_W, FLOOR_FOOT = 2.3, (2.6, -0.9)  # ASSUMED: floors of tracks 4.6 m apart meet; the edge runs down to the ground


def on_floor(s_main: float, other: bool = False) -> bool:
    return any(a <= s_main <= b for a, b in (OTHER_FLOOR_SPANS if other else FLOOR_SPANS))


def grey_floor(s_main: float) -> bool:
    return any(a <= s_main <= b for a, b in GREY_FLOOR_SPANS)


def grey_deck(s_main: float) -> bool:
    """On the other track: whether its slab's floor is grey here (OTHER_GREY_DECK_SPANS)."""
    return any(a <= s_main <= b for a, b in OTHER_GREY_DECK_SPANS)


def floor_sections(slab: dict[str, list[list[XY]]], invert: float) -> dict[str, list[list[XY]]]:
    """slab_sections drawn FLOOR_HALF_W wide, with its edges run down to the ground. The plinths stay "concrete"; the flat
    floor and its edges are "concrete_floor", which build_track colours by GREY_FLOOR_SPANS."""
    x, u = FLOOR_FOOT
    edges = [[(x, u), (FLOOR_HALF_W, invert)], [(-FLOOR_HALF_W, invert), (-x, u)]]
    flat = [line for line in slab["concrete"] if line[0][1] == line[1][1] == invert]
    plinths = [line for line in slab["concrete"] if line not in flat]
    return {**slab, "concrete": plinths, "concrete_floor": [*flat, *edges]}


def check() -> None:
    north = shade_per_height((0.0, 1.0))
    assert north < 0, "heading north, a sun in the west throws shadows to the right"
    assert shade_per_height((0.0, -1.0)) == -north
    dims = dict(rail_x=0.87, head=0.067, plinth=0.70, plinth_top=-0.213, invert=-0.42, half_w=1.72)
    for k in (north, -north, 0.3, -0.3, 3.0):
        s = slab_sections(k, **dims)
        flat = sum(p[0] - q[0] for lines in s.values() for p, q in lines)
        assert abs(flat - 2 * dims["half_w"]) < 1e-6, f"the slab is not covered once at k {k}: {flat}"
        assert list(s) == ["concrete"], "a painted rail shadow on the slab"
    turns = [math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) for p, q in zip(COVER_DOME, COVER_DOME[1:])]
    assert all(0 < (b - a) % 360 < 40 for a, b in zip(turns, turns[1:])), f"the dome would shade in facets: {turns}"
    assert max(u for _, u in COVER_DOME) <= 0.09 + 1e-9 and COVER_DOME[-1][1] >= 0.05, "the dome's apex or the shoe's room"
    floor = floor_sections(slab_sections(0.3, **dims), dims["invert"])
    assert len(floor["concrete"]) == 6 and len(floor["concrete_floor"]) == 5, "plinths rust, the flat floor and edges by the span"
    assert grey_floor(-14100) and grey_floor(25200) and not grey_floor(-4000), "#2529"
    assert on_floor(-4140) and not on_floor(-4170) and not on_floor(-4030, other=True) and on_floor(-3900, other=True), "#2083"
    platforms = [(35073.0, 35287.0, "right"), (-5139.0, -4925.0, "left")]
    assert third_side(36000, platforms, 36000) == -1 and third_side(35180, platforms, 35180) == 1
    assert third_side(-5000, platforms, -5000) == -1 and third_side(-4000, platforms, -4000) == 1
    assert third_side(40000, platforms, 40000) == 1 and third_side(26500, platforms, 26500) == -1
    print("track_open_air: ok")


if __name__ == "__main__":
    check()
