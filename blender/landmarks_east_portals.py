"""The tall buildings a rider sees at the two ends of the tunnel under downtown Oakland: Northgate
Terrace where the line comes out at 24th Street, and the turquoise and salmon offices over the mouth at 5th Street.

Outlines are the map's, heights the lidar's. Shapes and colours were read off the Cab Cam: southbound at 2:02 to 2:05,
northbound at 4:38 to 4:40. The walls it does not show are ASSUMED to be like the ones it does.

  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \\
      --python blender/landmarks_east.py -- --to FOLDER northgate_terrace fifth_street_offices
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_kit import DARK_GLASS, GRAVEL, SINK_M, Model, Style, inset, landmark, mix  # noqa: E402

CAB_CAM = ["https://www.youtube.com/watch?v=75uZBphGvhE", "https://www.youtube.com/watch?v=yYVpPqd66FA"]
MAP = "https://www.openstreetmap.org/way/"

TAUPE, LIME, ORANGE = (0.36, 0.335, 0.29), (0.25, 0.46, 0.025), (0.50, 0.20, 0.05)
TURQUOISE, PALE_TEAL, MINT, MURAL = (0.055, 0.29, 0.37), (0.17, 0.36, 0.40), (0.40, 0.51, 0.50), (0.34, 0.41, 0.38)
SALMON, RAIL = (0.55, 0.42, 0.33), (0.10, 0.16, 0.26)


class Side:
    """One wall of a building, seen from outside: places on it are metres from its left end and metres up."""

    def __init__(self, m: Model, p, q) -> None:
        self.m, self.p = m, np.asarray(p, float)
        self.length = float(np.hypot(*(np.asarray(q) - self.p)))
        self.d = (np.asarray(q) - self.p) / self.length
        self.out = np.array([self.d[1], -self.d[0]])

    def at(self, u: float, out: float = 0.0) -> np.ndarray:
        return self.p + self.d * u + self.out * out

    def patch(self, u0: float, u1: float, z0: float, z1: float, rgb, out: float = 0.04, mat: str = "matte") -> None:
        self.m.panel(self.at(u0), self.at(u1), z0, z1, rgb, mat, out)

    def windows(self, u0: float, u1: float, z0: float, z1: float, style: Style) -> None:
        self.m.wall(self.at(u0), self.at(u1), z0, z1, style)

    def block(self, u0: float, u1: float, z0: float, z1: float, rgb, out: float, back: float = 0.0) -> None:
        """A box that stands out of the wall by `out` and reaches `back` behind it."""
        self.m.block([self.at(u0, out), self.at(u1, out), self.at(u1, -back), self.at(u0, -back)], z0, z1, rgb, under=True)


# ------------------------------------------------------------------ 24th Street

FLATS = 12  # storeys (propertyshark.com); the lidar's 29.5 m makes each 2.46 m
PIERS = 13  # along each long side, counted on the aerial photo
NORTHGATE_REFS = ["https://www.propertyshark.com/mason/Property/38497998/550-24-St-Oakland-CA-94612/",
                  "https://affordablehousinghub.org/housing/california/alameda-county/oakland/northgate-terrace-1227-lihtc"]


@landmark("northgate_terrace", refs=[*NORTHGATE_REFS, MAP + "221408284", *CAB_CAM], near_m=500, show_m=3000)
def northgate_terrace(m: Model) -> None:
    """Flats for older people, 1970: a long slab of small windows between piers, an orange lift tower on its north side,
    and blank ends with lime green panels, one of which fills the window of a southbound train."""
    north_east, north_west, south_west, south_east = ring = _from_north_east(m.site.outline)
    roof = m.site.up(39.0)
    _flats(Side(m, north_east, north_west), roof)
    _flats(Side(m, south_west, south_east), roof)
    _blank_end(Side(m, north_west, south_west), roof)
    _blank_end(Side(m, south_east, north_east), roof)
    m.flat(ring, roof, GRAVEL)
    m.parapet(ring, roof, 0.8, TAUPE, 0.3)
    north = Side(m, north_east, north_west)
    north.block(25.5, 33.5, -SINK_M, m.site.up(46.2), ORANGE, out=1.0, back=6.0)        # the lift tower
    north.block(13.0, 25.4, roof, m.site.up(42.6), mix(TAUPE, (0, 0, 0), 0.15), out=-3.0, back=12.0)  # the raised part of the roof


def _from_north_east(outline) -> np.ndarray:
    """A four-cornered outline, anticlockwise, with its north-east corner first."""
    assert len(outline) == 4, "this building has four corners"
    return np.roll(outline, -int(np.argmax(outline.sum(1))), axis=0)


def _flats(w: Side, roof: float) -> None:
    storey, bay = roof / FLATS, w.length / PIERS
    w.windows(0, w.length, 0, roof, Style(wall=TAUPE, bay=bay, storey=storey, win_w=0.5, win_h=0.55, sill=0.25, depth=0.2, blinds=0.35))
    w.patch(0, w.length, -SINK_M, 0, TAUPE, out=0)
    for u0, u1 in ((0.0, 2 * bay), (4 * bay, 6 * bay), (10 * bay, w.length)):  # lime along the top
        w.patch(u0, u1, roof + 0.02, roof + 0.78, LIME)
    for u in (0.0, w.length - bay):                                           # and at both ends of the top storeys
        for k in (FLATS - 1, FLATS - 4):
            w.patch(u + 0.05, u + bay * 0.24, k * storey, (k + 1) * storey, LIME)
            w.patch(u + bay * 0.76, u + bay - 0.05, k * storey, (k + 1) * storey, LIME)
    if not w.m.near:
        return
    for k in range(PIERS + 1):
        u = min(max(k * bay, 0.25), w.length - 0.25)
        w.block(u - 0.2, u + 0.2, -SINK_M, roof, mix(TAUPE, (1, 1, 1), 0.25), out=0.8)


def _blank_end(w: Side, roof: float) -> None:
    """The end wall: a joint at each storey, a strip of small windows up the middle, lime panels on some storeys.
    The film shows the middle storeys. The order of the panels above and below them is ASSUMED."""
    storey, strip = roof / FLATS, (w.length * 0.60, w.length * 0.66)
    w.patch(0, w.length, -SINK_M, roof, TAUPE, out=0)
    for k in (1, 4, 7, 10):
        w.patch(0.1, strip[0], k * storey, (k + 1) * storey, LIME)
    for k in (1, 4, 8, 11):
        w.patch(strip[1], w.length - 0.1, k * storey, (k + 1) * storey, LIME)
    w.patch(*strip, 0, roof, mix(TAUPE, (1, 1, 1), 0.35), out=0.06)
    if not w.m.near:
        return
    for k in range(FLATS):
        w.patch(0, w.length, (k + 1) * storey - 0.05, (k + 1) * storey, mix(TAUPE, (0, 0, 0), 0.35), out=0.07)
        w.patch(strip[0] + 0.2, strip[1] - 0.2, (k + 0.35) * storey, (k + 0.8) * storey, DARK_GLASS, out=0.09, mat="glass")


# ------------------------------------------------------------------ 5th Street

COUNTY_LIST = "https://permits.acgov.org/pwa/documents/gsa-List-of-Buildings-July2013.pdf"


@landmark("fifth_street_offices", refs=[COUNTY_LIST, MAP + "142178695", MAP + "22971136", *CAB_CAM], near_m=500, show_m=3000)
def fifth_street_offices(m: Model) -> None:
    """499 5th Street, turquoise with a faded painting on its end wall, and the county's salmon office at 401 Broadway."""
    by_number = {p["osm"]: p["outline"] for p in m.site.parts}
    _turquoise(m, by_number["w142178695"])
    _salmon(m, by_number["w22971136"])


def _from_west(outline) -> np.ndarray:
    """A four-cornered outline, anticlockwise, starting so that its first wall is the one that faces west-north-west."""
    assert len(outline) == 4, "this building has four corners"
    sides = [Side(None, outline[k], outline[(k + 1) % 4]).out for k in range(4)]
    return np.roll(outline, -int(np.argmax([out @ (-0.89, 0.45) for out in sides])), axis=0)


def _turquoise(m: Model, outline) -> None:
    ring, roof, base = _from_west(outline), m.site.up(28.6), 3.6
    glazed = Style(wall=PALE_TEAL, bay=1.55, storey=(roof - base) / 5, win_w=0.62, win_h=0.45, sill=0.3, depth=0.15, blinds=0.3)
    ends = [Side(m, ring[k], ring[(k + 1) % 4]) for k in (0, 2)]
    longs = [Side(m, ring[k], ring[(k + 1) % 4]) for k in (1, 3)]
    for w in ends:  # the film shows the west one
        left, right = w.length * 0.235, w.length * 0.74
        w.windows(0, left, base, roof, glazed)
        w.windows(right, w.length, base, roof, glazed)
        w.patch(left, right, base, roof, TURQUOISE, out=0)
        for u in (left, right):
            w.patch(u - 0.12, u + 0.12, base, roof, mix(TURQUOISE, (1, 1, 1), 0.35), out=0.05)
    west, middle = ends[0], ends[0].length * 0.47
    for u0, u1, low, high in ((-2.2, -0.6, 0.12, 0.8), (-0.6, 0.5, 0.2, 0.9), (0.8, 2.4, 0.1, 0.9)):  # the faded painting
        west.patch(middle + u0, middle + u1, base + (roof - base) * low, base + (roof - base) * high, MURAL)
    for w in longs:
        w.windows(0, w.length, base, roof, Style(wall=MINT, bay=3.2, storey=(roof - base) / 5, win_w=0.7, win_h=0.45, sill=0.3, depth=0.15, blinds=0.3))
    m.skin(ring, -SINK_M, base, mix(SALMON, ORANGE, 0.35))
    m.flat(ring, roof, GRAVEL)
    m.parapet(ring, roof, 0.7, PALE_TEAL, 0.3)
    m.block(inset(ring, 4.5), roof, m.site.up(32.3), MINT, top_rgb=GRAVEL)  # the room on the roof


def _salmon(m: Model, outline) -> None:
    """Its west side, from the left: the part the turquoise building hides (ASSUMED like the right one), a blank wall a
    storey taller with a column of stair windows, then five storeys of small square windows under a rail."""
    ring, roof, tall = _from_west(outline), m.site.up(29.0), m.site.up(32.4)
    west, *others = [Side(m, ring[k], ring[(k + 1) % 4]) for k in range(4)]
    small = Style(wall=SALMON, bay=5.4, storey=roof / 6, win_w=0.33, win_h=0.42, sill=0.3, depth=0.2, blinds=0.15)
    stair = (west.length * 0.37, west.length * 0.66)
    west.windows(0, stair[0], 0, roof, small)
    west.windows(stair[1], west.length, 0, roof, small)
    west.patch(*stair, 0, roof, SALMON, out=0)
    for w in others:
        w.windows(0, w.length, 0, roof, small)
    m.skin(ring, -SINK_M, 0, SALMON)
    m.flat(ring, roof, GRAVEL)
    west.block(stair[0], stair[1], roof - 0.01, tall, SALMON, out=0.0, back=14.0)
    for k in range(6):
        low = tall - 3.0 - k * 4.0
        for du, dz in ((0.9, 0.0), (1.7, 0.9)):  # two panes to a landing, one a step higher
            west.patch(stair[0] + du, stair[0] + du + 0.7, low + dz, low + dz + 1.0, DARK_GLASS, out=0.05, mat="glass")
    corners = [west.at(stair[1] + 0.2, -0.3), west.at(west.length - 0.3, -0.3), others[0].at(others[0].length - 0.3, -0.3)]
    for a, b in zip(corners, corners[1:]):
        m.beam((*a, roof + 1.9), (*b, roof + 1.9), 0.25, RAIL)
        for t in np.linspace(0, 1, 5):
            spot = a + (b - a) * t
            m.beam((*spot, roof), (*spot, roof + 1.9), 0.2, RAIL)
