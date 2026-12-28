"""What stands out beside the track in Richmond, on the right of a northbound train: an old steel water tank, the former
county health centre, the George D. Carroll Courthouse, a solar roof over a car park, and the end of the long warehouse.

Shapes and colours were read off the northbound Cab Cam, outlines are the map's and heights the lidar's. One film frame is
8.6 m of track near the tank, so how fast a thing slides across the picture gives its distance. Checked on the health
centre's corner: 48 m from the track by the film, 47.6 m by the lidar.

  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \\
      --python blender/landmarks_east.py -- --to FOLDER richmond_water_tank
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_faces import Look, Wall, even, rim, sides  # noqa: E402
from landmark_kit import (CONCRETE, DARK_GLASS, GRAVEL, SINK_M, Model, ellipse, inset, landmark,  # noqa: E402
                          mix, rect, simpler)

CAB_CAM = "https://www.youtube.com/watch?v=yYVpPqd66FA"
MAP = "https://www.openstreetmap.org/way/"

TANK_GREY, RED_OXIDE, STRUT = (0.20, 0.26, 0.265), (0.17, 0.045, 0.035), (0.36, 0.13, 0.07)

# ------------------------------------------------------------------ the water tank

TANK_ACROSS, TANK_LOW, TANK_TOP = 6.9, 28.7, 32.8  # metres; the heights are over the sea, good to about half a metre
LEG_TOP, LEG_FOOT = 4.6, 5.3                        # the side of the square the four legs stand on
STRUT_SHARE = 0.57                                  # how far up the legs the level bars are


@landmark("richmond_water_tank", refs=[CAB_CAM], near_m=450, show_m=3000)
def richmond_water_tank(m: Model) -> None:
    """A grey steel tank on four red legs, 13 m from the middle of the track. It is in neither the map nor the lidar, and
    no page about it was found, so every size is from the film. The turn of its legs and its footings are ASSUMED."""
    low, top = m.site.up(TANK_LOW), m.site.up(TANK_TOP)
    _tank(m, low, top)
    _tower(m, low - 0.35)


def _tank(m: Model, low: float, top: float) -> None:
    n = 28 if m.near else 12
    side, eaves = ellipse(TANK_ACROSS, TANK_ACROSS, n), ellipse(TANK_ACROSS + 0.4, TANK_ACROSS + 0.4, n)
    m.loft([(side, low), (side, top)], TANK_GREY)
    m.flat(side, low, RED_OXIDE, down=True)
    m.loft([(eaves, top), (eaves, top + 0.14)], mix(TANK_GREY, (0, 0, 0), 0.35))      # the roof's rim
    m.flat(eaves, top, mix(TANK_GREY, (0, 0, 0), 0.5), down=True)
    m.loft([(eaves, top + 0.14), (eaves * 0.02, top + 0.6)], mix(TANK_GREY, (1, 1, 1), 0.1))
    if not m.near:
        return
    for share in (0.33, 0.67):                                                        # where its rings of plates meet
        z, ring = low + (top - low) * share, side * 1.004
        m.loft([(ring, z - 0.04), (ring, z + 0.04)], mix(TANK_GREY, (0, 0, 0), 0.25))
    girder = ellipse(TANK_ACROSS - 0.2, TANK_ACROSS - 0.2, n)
    m.loft([(girder, low - 0.35), (girder, low)], RED_OXIDE)
    for x in np.linspace(-2.4, 2.4, 5):                                               # the beams it sits on
        half = float(np.sqrt((TANK_ACROSS / 2 - 0.15) ** 2 - x * x))
        m.beam((x, -half, low - 0.18), (x, half, low - 0.18), 0.18, RED_OXIDE, "matte", h=0.33)


def _tower(m: Model, top: float) -> None:
    heads, feet = rect(LEG_TOP, LEG_TOP), rect(LEG_FOOT, LEG_FOOT)

    def leg(k: int, share: float) -> np.ndarray:
        """A place on leg k, from its foot (0) to its head (1)."""
        return np.append(feet[k % 4] + (heads[k % 4] - feet[k % 4]) * share, 0.3 + (top - 0.3) * share)

    for k in range(4):
        m.beam(leg(k, 0), leg(k, 1), 0.30, RED_OXIDE, "matte")
        m.beam(leg(k, STRUT_SHARE), leg(k + 1, STRUT_SHARE), 0.2, STRUT, "matte")
        m.box((*feet[k], -SINK_M), (0.9, 0.9, SINK_M + 0.3), CONCRETE, under=False)
        for a, b in ((0.0, STRUT_SHARE), (STRUT_SHARE, 1.0)):                         # crossed rods, above and below the bars
            m.beam(leg(k, a), leg(k + 1, b), 0.07, RED_OXIDE, "matte")
            m.beam(leg(k + 1, a), leg(k, b), 0.07, RED_OXIDE, "matte")
    for share in (0.3, 0.7):                                                          # the bars inside, that hold the pipe
        m.beam((leg(0, STRUT_SHARE) + (leg(3, STRUT_SHARE) - leg(0, STRUT_SHARE)) * share),
               (leg(1, STRUT_SHARE) + (leg(2, STRUT_SHARE) - leg(1, STRUT_SHARE)) * share), 0.12, STRUT, "matte")
    m.tube([(0, 0, -SINK_M), (0, 0, top + 0.35)], 0.32, RED_OXIDE, "matte", sides=10 if m.near else 5)


# ------------------------------------------------------------------ the old health centre

CREAM, SHADOW, LOUVRE = (0.66, 0.64, 0.54), (0.09, 0.085, 0.08), (0.47, 0.48, 0.49)
TAN, BROWN = (0.47, 0.37, 0.25), (0.17, 0.095, 0.06)
HEALTH_REFS = ["https://pcad.lib.washington.edu/building/6297", "https://edenhousing.org/properties/100-38th-street-supportive-and-family-apartments/"]
# The two steps of the room on its roof, off the lidar, in the line's own metres.
ROOF_ROOM = [[(8994.7, 21660.7), (8993.6, 21648.5), (9013.6, 21645.7), (9015.4, 21657.1)],
             [(9000.0, 21672.8), (8998.3, 21659.0), (9009.0, 21657.5), (9010.9, 21670.9)]]


# Three small outlines the map has in the car park (ways 481792801, 481793066 and 481792951). The lidar finds nothing over 3 m
# there and the film shows bare asphalt, so they go too.
NOT_THERE = [[(8990.0, 21630.7), (8988.6, 21630.6), (8988.7, 21628.4), (8990.1, 21628.5)],
             [(9000.6, 21630.4), (8995.1, 21631.1), (8994.7, 21628.5), (9000.2, 21627.8)],
             [(8996.9, 21627.0), (8992.2, 21627.9), (8991.6, 21625.0), (8996.3, 21624.1)]]


@landmark("richmond_health_center", refs=[*HEALTH_REFS, MAP + "150123924", CAB_CAM], near_m=500, show_m=3000, hide_more=NOT_THERE)
def richmond_health_center(m: Model) -> None:
    """The county's health centre of the 1960s, empty since it moved out: a cream upper floor, banded by a long grey
    louvred strip, that overhangs a brown ground floor. The film shows the south and east sides; the others are ASSUMED."""
    ring, top = simpler(m.site.outline, 1.0), m.site.up(27.25)
    soffit = 2.7
    _ground_floor(m, inset(ring, 2.2), soffit)
    m.flat(ring, soffit, SHADOW, down=True)
    for p, q in sides(ring):
        _upper_floor(Wall(m, p, q), soffit, top)
    m.flat(ring, top - 0.35, GRAVEL)
    rim(m, ring, top - 0.35, top, CREAM)
    for k, room in enumerate(ROOF_ROOM):
        plan, high = np.array(room) - m.site.at, m.site.up(31.45) - 0.1 * k
        m.skin(plan, top - 0.36, top + 1.6, SHADOW)
        m.block(inset(plan, -0.25), top + 1.6, high, CREAM, top_rgb=GRAVEL, under=True)


def _ground_floor(m: Model, ring: np.ndarray, soffit: float) -> None:
    look = Look(BROWN, glass=DARK_GLASS, frame=SHADOW, depth=0.12, split=1.5, blinds=0.1, lamps=0.0)
    m.skin(ring, -SINK_M, 0.75, TAN)
    for p, q in sides(ring):
        w = Wall(m, p, q)
        bays = int(w.length // 6) if w.length > 40 else 0
        w.draw(0.75, soffit, [(1.0, 2.4, even(w.length, bays, 3.4))] if bays else [], look)


def _upper_floor(w: Wall, soffit: float, top: float) -> None:
    """From the bottom: a sill, the louvred strip between two dark lines, and the tall plain band under the roof."""
    sill, high = soffit + 0.95, top - 1.95
    w.patch(0, w.length, soffit, sill, CREAM)
    w.patch(0, w.length, sill, sill + 0.14, SHADOW)
    w.patch(0, w.length, high - 0.14, high, SHADOW)
    w.patch(0, w.length, high, top, CREAM)
    openings = even(w.length, int(w.length // 9), 2.4)[2:] if w.length > 50 else []  # the long side has some, past its south end
    w.draw(sill + 0.14, high - 0.14, [(sill + 0.5, high - 0.5, openings)] if openings else [],
           Look(LOUVRE, frame=SHADOW, rib=0.8, depth=0.15, blinds=0.1, lamps=0.0))


# ------------------------------------------------------------------ the courthouse

PLASTER, GREY_GLASS, ROOF_BAND = (0.70, 0.70, 0.67), (0.17, 0.20, 0.215), (0.21, 0.175, 0.165)
COURT_REFS = ["https://courts.ca.gov/system/files/solicitation-request-document/fs-2019-11-bd-attachment-m-schedule-court-locations-2019-20.pdf",
              "https://contracosta.courts.ca.gov/location/george-d-carroll-courthouse"]
RAISED = [(8909.7, 21672.8), (8950.0, 21666.0), (8952.6, 21682.8), (8912.4, 21689.8)]  # the top floor, off the lidar
LINK = [(8920.6, 21694.6), (8933.4, 21692.3), (8936.4, 21708.7), (8923.9, 21711.9)]    # the tall part that joins the two wings


@landmark("richmond_courthouse", refs=[*COURT_REFS, MAP + "150123919", CAB_CAM], near_m=500, show_m=3000)
def richmond_courthouse(m: Model) -> None:
    """The courthouse of 1953: two white storeys and a set-back top floor, with a long strip of windows to each storey.
    The film shows the south side and the blank east end; the north wing is ASSUMED to be like them."""
    ring, top = m.site.outline, m.site.up(28.3)
    m.skin(ring, -SINK_M, 0.4, mix(PLASTER, (0, 0, 0), 0.4))
    for p, q in sides(ring):
        _strips(Wall(m, p, q), 0.4, top)
    m.flat(ring, top - 0.4, GRAVEL)
    rim(m, ring, top - 0.4, top, PLASTER)
    m.block(np.array(RAISED) - m.site.at, top - 0.41, m.site.up(30.9), ROOF_BAND, top_rgb=GRAVEL)
    m.block(np.array(LINK) - m.site.at, top - 0.41, m.site.up(32.0), PLASTER, top_rgb=GRAVEL)


def _strips(w: Wall, low: float, top: float) -> None:
    """Windows on the long walls, which stop short of the right-hand end. The short walls are blank."""
    rows = []
    if w.length > 38:
        panes = int((w.length * 0.78 - 2.0) // 3.3)
        gaps = [(2.0 + 3.3 * k, 2.0 + 3.3 * k + 3.12) for k in range(panes)]
        rows = [(2.6, 4.1, gaps), (top - 3.15, top - 1.15, gaps)]
    w.draw(low, top, rows, Look(PLASTER, glass=GREY_GLASS, depth=0.18, split=1.1, blinds=0.45, lamps=0.0))


# ------------------------------------------------------------------ the north end of the Richmond warehouse

PALE_CREAM = (0.66, 0.62, 0.52)


@landmark("richmond_warehouse_end", refs=[MAP + "481788729", CAB_CAM], near_m=350, show_m=1800)
def richmond_warehouse_end(m: Model) -> None:
    """The low cream block that the long warehouse ends in, 4 m from the track: three windows, and a thin roof that reaches
    past the wall. The film shows only the side by the track; the others are ASSUMED to be blank."""
    ring, roof = m.site.outline, m.site.up(18.7)
    by_track = int(np.argmax([np.linalg.norm(q - p) * (Wall(m, p, q).n @ (-0.77, -0.64)) for p, q in sides(ring)]))
    look = Look(PALE_CREAM, glass=(0.12, 0.115, 0.105), frame=mix(PALE_CREAM, (0, 0, 0), 0.35), depth=0.15, bars=0.08, split=1.0, blinds=0.0, lamps=0.0)
    for k, (p, q) in enumerate(sides(ring)):
        w = Wall(m, p, q)
        windows = [(u - 1.0, u + 1.0) for u in (4.5, 10.5, 16.5)] if k == by_track else []
        w.draw(-SINK_M, roof, [(m.site.up(15.65), m.site.up(16.9), windows)] if windows else [], look)
    m.block(inset(ring, -0.25), roof, roof + 0.18, mix(PALE_CREAM, (0, 0, 0), 0.2), top_rgb=GRAVEL, under=True)


# ------------------------------------------------------------------ the solar roof over a car park

SOLAR, EDGE, GALVANISED = (0.13, 0.135, 0.17), (0.62, 0.63, 0.64), (0.34, 0.35, 0.36)
SOLAR_LOW, SOLAR_HIGH = 20.1, 22.3  # metres over the sea, from the lidar: it leans towards the track
SOLAR_ROWS = 6


@landmark("richmond_solar_roof", refs=[MAP + "761477988", CAB_CAM], near_m=450, show_m=2500)
def richmond_solar_roof(m: Model) -> None:
    """A car park roof of solar panels, 105 m long, open underneath. The map has it as a building. The rows of panels are
    counted off the film; the posts and beams below are ASSUMED, as carports of this kind have them."""
    south_west = m.site.outline[int(np.argmin(m.site.outline @ (0.98, 0.18)))]
    ring = np.roll(m.site.outline, -int(np.argmin(np.linalg.norm(m.site.outline - south_west, axis=1))), axis=0)
    if np.linalg.norm(ring[1] - ring[0]) < 50:  # start with the long side by the track
        ring = np.roll(ring, -1, axis=0)
    low, high = m.site.up(SOLAR_LOW), m.site.up(SOLAR_HIGH)

    def spot(along: float, across: float, down: float = 0.0) -> np.ndarray:
        """A place on the roof: shares of its length from the west and of its width from the track."""
        near, far = ring[0] + (ring[1] - ring[0]) * along, ring[3] + (ring[2] - ring[3]) * along
        return np.append(near + (far - near) * across, low + (high - low) * across - down)

    def sheet(across0: float, across1: float, rgb, mat: str, down: float = 0.0) -> None:
        m.quad(mat, [spot(0, across0, down), spot(1, across0, down), spot(1, across1, down), spot(0, across1, down)], rgb)

    gap = 0.008
    for k in range(SOLAR_ROWS):
        sheet(k / SOLAR_ROWS + gap, (k + 1) / SOLAR_ROWS - gap, SOLAR, "glass")
        if k:
            sheet(k / SOLAR_ROWS - gap, k / SOLAR_ROWS + gap, EDGE, "matte")
    sheet(0, gap, EDGE, "matte")
    sheet(1 - gap, 1, EDGE, "matte")
    m.quad("matte", [spot(0, 1, 0.12), spot(1, 1, 0.12), spot(1, 0, 0.12), spot(0, 0, 0.12)], mix(GALVANISED, (0, 0, 0), 0.6))
    corners = [(0, 0), (1, 0), (1, 1), (0, 1)]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        m.quad("matte", [spot(*a, 0.12), spot(*b, 0.12), spot(*b), spot(*a)], EDGE)
    _solar_posts(m, spot)


def _solar_posts(m: Model, spot) -> None:
    for along in np.linspace(0.04, 0.96, 12):
        m.beam(spot(along, 0.06, 0.45), spot(along, 0.94, 0.45), 0.25, GALVANISED, "matte", h=0.4)
        x, y, z = spot(along, 0.5, 0.6)
        m.box((x, y, -SINK_M), (0.35, 0.35, z + SINK_M), GALVANISED, turn_deg=-10.3, under=False)
    if m.near:
        for across in np.linspace(0.1, 0.9, 5):
            m.beam(spot(0.0, across, 0.2), spot(1.0, across, 0.2), 0.12, GALVANISED, "matte")
