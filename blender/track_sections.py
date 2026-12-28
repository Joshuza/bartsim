"""The track's sizes and cross-sections, in metres from the middle of the track and the top of the rail, with their sources.

Plain Python, for blender/build_track.py; the source tags in brackets are explained there.
"""
from __future__ import annotations

import math

import track_open_air as open_air

XY = tuple[float, float]  # (left of travel, up) in metres
Sections = dict[str, list[list[XY]]]  # material name -> cross-section polylines
IN = 0.0254
GAUGE = 66 * IN  # [FACTS] 5 ft 6 in; [BFS] 34 11 93 2.10 B "track gage (66 inches)"
# Running rail: [BFS] 34 11 25 1.06 A "Only 119RE rail ... shall be used". Section per [AREMA].
RAIL_HEIGHT = 6.8125 * IN
RAIL_BASE = 5.5 * IN
RAIL_HEAD = 2.65625 * IN
RAIL_WEB = 0.625 * IN
RAIL_HEAD_DEPTH = 1.875 * IN
RAIL_BASE_DEPTH = 1.125 * IN
RAIL_CANT = math.atan(1 / 40)  # [BFS] 34 11 31 table 4, standard concrete tie rail seat cant 1 in 40
RAIL_X = GAUGE / 2 + RAIL_HEAD / 2  # gauge is measured between the inner faces of the heads
# [BFS] 34 11 93 2.10 B: "Ballasted track: Concrete Cross Ties at 30 inches spacing.
# Resilient ties or DF track: fastener spacing varies; 24 inch-30 inch".
TIE_PITCH = 30 * IN
FASTENER_PITCH = 30 * IN  # slab track in the open
# In the tunnels the film shows 11.5 to 12 fastenings between two black door tiles at Civic Center, Powell, 12th St and
# 19th St. Those tiles are half a car apart (35 ft), so one fastening is 35 to 37 inches from the next.
TUNNEL_FASTENER_PITCH = 36 * IN
# ASSUMED tie size: [BFS] 34 11 31 2.03 A says prestressed monoblock "as shown in the
# contract drawings". A standard gauge monoblock (2.59 m) widened by the extra gauge.
TIE_LENGTH, TIE_WIDTH, TIE_DEPTH = 2.82, 0.28, 0.20
RAIL_SEAT = -RAIL_HEIGHT - 0.010  # tie top, under a 10 mm pad (ASSUMED pad)
# ASSUMED direct fixation fastener plate and plinth sizes ([BFS] 34 11 37 gives tests, not sizes).
FASTENER_L, FASTENER_W, FASTENER_T = 0.18, 0.36, 0.04
CLIP_L, CLIP_W = 0.11, 0.30  # Berkeley: the clips show about 8 cm to each side of the rail's foot [CABCAM] 378.5 s
PLINTH_TOP = -RAIL_HEIGHT - FASTENER_T
PLINTH_W, INVERT = 0.70, -0.42
SLAB_HALF_W = 1.90
# [CABCAM] in the open the slab ends about where the third rail's cover does, a hand's width inside the
# aerial's own edge (build_red_aerial.py EDGE_IN); measured against the gauge at s 26500 and 36000.
OPEN_SLAB_HALF_W = 1.66
BALLAST_TOP = RAIL_SEAT - 0.03
BALLAST_HALF_W, BALLAST_TOE_HALF_W, BALLAST_TOE = 1.75, 2.60, -0.75  # ASSUMED section
# Third rail. [FACTS] 1000 V DC. [BFS] 34 24 13 2.02 A.1: steel I beam contact rail of at
# most 75 lb/yd with aluminium bolted to the web. 3.x.5: "Install insulators on ten foot
# centers". 2.06 A.1: cover board of reinforced polyester-resin fiberglass on brackets.
# ASSUMED position and size (on drawings only): typical top-contact values.
CONTACT_FROM_GAUGE = 26 * IN  # gauge line to contact rail centre
CONTACT_TOP = 6 * IN  # above top of running rail
CONTACT_W, CONTACT_H = 0.09, 0.11
INSULATOR_PITCH = 10 * 12 * IN


# Every polyline runs from the left side, over the top, to the right side, so the
# outward face normal is the clockwise turn of its direction (see calibrate()).


def rot(points: list[XY], angle: float) -> list[XY]:
    c, s = math.cos(angle), math.sin(angle)
    return [(x * c - y * s, x * s + y * c) for x, y in points]


def rail_polylines() -> tuple[list[XY], list[XY], list[XY]]:
    """One 119RE rail about the top centre of its head: (left body, head, right body)."""
    hw, bw, ww = RAIL_HEAD / 2, RAIL_BASE / 2, RAIL_WEB / 2
    left = [(bw, -RAIL_HEIGHT), (bw, -RAIL_HEIGHT + 0.011), (ww, -RAIL_HEIGHT + RAIL_BASE_DEPTH),
            (ww, -RAIL_HEAD_DEPTH), (hw, -0.038), (hw, -0.008)]
    head = [(hw, -0.008), (hw - 0.009, -0.001), (0.0, 0.0), (-hw + 0.009, -0.001), (-hw, -0.008)]
    right = [(-x, y) for x, y in reversed(left)]
    return left, head, right


def running_rail_sections(sides: tuple[int, ...] = (1, -1)) -> Sections:
    """{material: polylines} for the canted rails on these sides (+1 left)."""
    out = {"steel_running": [], "steel_rust": []}
    for side in sides:
        left, head, right = (rot(p, side * RAIL_CANT) for p in rail_polylines())
        shift = lambda pts: [(x + side * RAIL_X, y) for x, y in pts]
        out["steel_running"].append(shift(head))
        out["steel_rust"] += [shift(left), shift(right)]
    return out


def third_rail_sections(side: int) -> Sections:
    """{material: polylines} for the contact rail and its cover board on one side (+1 left)."""
    xc = side * (GAUGE / 2 + CONTACT_FROM_GAUGE)
    top = CONTACT_TOP
    rail = [(xc + CONTACT_W / 2, top - CONTACT_H), (xc + CONTACT_W / 2, top),
            (xc - CONTACT_W / 2, top), (xc - CONTACT_W / 2, top - CONTACT_H)]
    dome = [(xc + side * out, top + up) for out, up in open_air.COVER_DOME]  # from the field side over to the track's
    if side < 0:
        dome = dome[::-1]  # the faces' way round as the flat board's were
    return {"steel_rust": [rail], "fiberglass": [dome]}


def slab_section() -> Sections:
    """Direct fixation concrete: invert with a plinth under each rail."""
    a, b = RAIL_X + PLINTH_W / 2, RAIL_X - PLINTH_W / 2
    xs = [SLAB_HALF_W, a, a, b, b, -b, -b, -a, -a, -SLAB_HALF_W]
    ys = [INVERT, INVERT, PLINTH_TOP, PLINTH_TOP, INVERT, INVERT, PLINTH_TOP, PLINTH_TOP, INVERT, INVERT]
    return {"concrete": [list(zip(xs, ys))]}


def ballast_section() -> Sections:
    return {"ballast": [[(BALLAST_TOE_HALF_W, BALLAST_TOE), (BALLAST_HALF_W, BALLAST_TOP),
                         (-BALLAST_HALF_W, BALLAST_TOP), (-BALLAST_TOE_HALF_W, BALLAST_TOE)]]}
