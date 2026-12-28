"""The homes beside the Red Line in West Oakland, Slim Jenkins Court and Mandela Gateway, and the plan and roof helpers that
landmarks_east_west_oakland.py shares. Registered with the rest: build them with that file.

Plans and heights were read off the lidar grid, and go through up() because the lidar counts from sea level. Window rhythm
and colours were read off the 4K film and the photos named in refs; none is used as a picture on a model. Strong
colours are painted at about 0.6 of the real paint and mid greys at 0.75, because the sim's light brightens them.
"""
from __future__ import annotations

import numpy as np

from landmark_faces import DARK_STEEL, Look, Wall, disc, even, rim, sides, storeys
from landmark_kit import CONCRETE, DARK_GLASS, SINK_M, WHITE, Model, landmark, mix

UP = np.array([0, 0, 1.0])
PALE_ROOF, DARK = (0.50, 0.50, 0.48), (0.02, 0.02, 0.022)


class Plot:
    """A plan laid along one wall of a building: u metres from a toward b, v metres to the left of that line. a and b are in
    the sim's own coordinates."""

    def __init__(self, m: Model, a, b) -> None:
        self.m, self.a = m, np.asarray(a, float) - m.site.at[:2]
        span = np.asarray(b, float) - np.asarray(a, float)
        self.t = span / np.hypot(*span)
        self.n = np.array([-self.t[1], self.t[0]])

    def at(self, u: float, v: float) -> np.ndarray:
        return self.a + self.t * u + self.n * v

    def ring(self, *corners) -> np.ndarray:
        return np.array([self.at(*c) for c in corners])

    def box(self, u0, u1, v0, v1) -> np.ndarray:
        return self.ring((u0, v0), (u1, v0), (u1, v1), (u0, v1))

    def wall(self, u0, v0, u1, v1) -> Wall:
        """The wall between two spots. Seen from outside, the first is on the left."""
        return Wall(self.m, self.at(u0, v0), self.at(u1, v1))


def face(m: Model, corners, toward, rgb, mat: str = "matte") -> None:
    """One flat face that looks toward a direction, whichever way round its corners are given."""
    p = np.asarray(corners, float)
    flipped = np.dot(np.cross(p[1] - p[0], p[2] - p[0]), toward) < 0
    m.quad(mat, p[::-1] if flipped else p, rgb)


def pitched(plot: Plot, box, eave: float, top: float, along: str, rgb, gable=None, hips=(0.0, 0.0), trim=None, seam: float = 1.3) -> None:
    """A pitched roof on a box (u0, u1, v0, v1) with its ridge along "u" or "v". hips: how far each end of the ridge is drawn
    in; 0 leaves an upright gable in the wall's colour. The close-up model gets raised metal seams and edge boards."""
    m, (u0, u1, v0, v1), over = plot.m, box, 0.35
    (a0, a1), (c0, c1) = ((u0, u1), (v0, v1)) if along == "u" else ((v0, v1), (u0, u1))

    def spot(a, c, z):
        return np.array([*(plot.at(a, c) if along == "u" else plot.at(c, a)), z])

    mid, out0, out1 = (c0 + c1) / 2, 0.0 if hips[0] else over, 0.0 if hips[1] else over
    low = eave - over * (top - eave) / (mid - c0)
    r0, r1 = a0 + hips[0] - out0, a1 - hips[1] + out1
    e0, e1 = a0 - over, a1 + over
    for c, side in ((c0 - over, -1), (c1 + over, 1)):
        slope = [spot(e0, c, low), spot(e1, c, low), spot(r1, mid, top), spot(r0, mid, top)]
        face(m, slope, UP, rgb)
        if not m.near:
            continue
        face(m, [p - UP * 0.12 for p in slope], -UP, mix(rgb, (0, 0, 0), 0.4))
        rake = gable or trim or rgb  # the sloping edge boards match the wall below them
        edges = [(slope[0], slope[1], trim or rgb)] + ([] if hips[0] else [(slope[0], slope[3], rake)]) + ([] if hips[1] else [(slope[1], slope[2], rake)])
        for p, q, board in edges:
            m.beam(p - UP * 0.1, q - UP * 0.1, 0.1, board, "matte", 0.3)
        for a in np.arange(e0 + seam / 2, e1, seam):
            part = min(1.0, (a - e0) / (r0 - e0) if a < r0 else 1.0, (e1 - a) / (e1 - r1) if a > r1 else 1.0)
            m.beam(spot(a, c, low + 0.03), spot(a, c + (mid - c) * part, low + (top - low) * part + 0.03), 0.06, mix(rgb, WHITE, 0.12), "matte")
    for a, r, hip, sign in ((e0, r0, hips[0], -1), (e1, r1, hips[1], 1)):
        outward = spot(a + sign, mid, 0) - spot(a, mid, 0)
        if hip:
            face(m, [spot(a, c0 - over, low), spot(a, c1 + over, low), spot(r, mid, top)], outward + UP, rgb)
        else:
            end = a - sign * over
            face(m, [spot(end, c0, eave), spot(end, c1, eave), spot(end, mid, top)], outward, gable or rgb)


# ------------------------------------------------------------------ Slim Jenkins Court

STUCCO, SAGE, SEAM_ROOF, BLUE_TRIM, TAN = (0.66, 0.64, 0.58), (0.27, 0.31, 0.28), (0.25, 0.275, 0.32), (0.045, 0.085, 0.14), (0.42, 0.24, 0.11)
HOME, SAGE_BAY = Look(STUCCO, DARK_GLASS, WHITE, split=1.1, blinds=0.35), Look(SAGE, DARK_GLASS, WHITE, depth=0.12, split=1.0, blinds=0.35)


@landmark("slim_jenkins_court", refs=["https://ebaldc.org/property/slim-jenkins-court/", "https://www.openstreetmap.org/way/310613053"], near_m=450, show_m=2500)
def slim_jenkins_court(m: Model) -> None:
    """Flats over shops round a raised yard, named after the owner of 7th Street's best known night club. White stucco, sage
    green bays and blue-grey metal roofs, close on the left at 38:17 of the film. The yard sides are ASSUMED plain."""
    up, plot = m.site.up, Plot(m, (11853.84, 7752.78), (11906.87, 7738.23))  # u runs east along 7th Street, v goes north
    yard = up(8.6)
    for p, q in sides(m.site.outline):
        _slim_shops(Wall(m, p, q), up(4.4), yard)
    m.flat(m.site.outline, yard, (0.2, 0.2, 0.2))
    houses = [((0, 13, 0, 14), 14.2, 17.5, "v", (5.5, 5.5)), ((13, 41, 0, 11.5), 11.8, 14.9, "u", (0, 0)), ((0, 13, 18, 37), 14.3, 17.9, "v", (0, 0)),
              ((23, 36.5, 23, 36.2), 12.2, 17.7, "u", (0, 0)), ((17, 23, 24, 35), 11.6, 14.8, "u", (0, 0)), ((41, 54, 2, 46.5), 14.2, 17.9, "v", (0, 0))]
    for i, (box, eave, top, along, hips) in enumerate(houses):
        u0, u1, v0, v1 = box
        floors = 1 if eave < 12.5 else 2
        for p, q in sides(plot.box(*box)):
            w = Wall(m, p, q)
            fronts = (i == 0 and (abs(w.n @ plot.n + 1) < 0.1 or abs(w.n @ plot.t + 1) < 0.1)) or (i in (1, 5) and abs(w.n @ plot.n + 1) < 0.1)
            gaps = even(w.length, max(1, round(w.length / 4.2)), 1.5)
            if not fronts:
                w.draw(yard, up(eave), storeys(yard, 2.8, floors, 0.85, 2.15, gaps), HOME)
        pitched(plot, box, up(eave), up(top), along, SEAM_ROOF, STUCCO, hips, BLUE_TRIM)
    _slim_corner(plot, up, yard)
    _slim_street(plot, up, yard)
    for v in (22.5, 32.5):  # two small cross gables on Willow Street
        _bay(plot.wall(0, v + 2, 0, v - 2), 0, 4, up(11.5), up(14.2), 0.5, HOME, gable=1.5, run=5)


def _slim_shops(w: Wall, street: float, top: float) -> None:
    """The ground floor: shop windows in blue frames behind round tan columns on the streets, plain walls behind."""
    m, shop = w.m, Look(STUCCO, (0.035, 0.045, 0.06), BLUE_TRIM, depth=0.8, split=1.3, blinds=0.05)
    on_street = w.length > 30 and (w.n[1] < -0.5 or w.n[0] < -0.5)
    w.patch(0, w.length, -SINK_M, street, CONCRETE)
    if not on_street:
        w.draw(street, top, [], Look(STUCCO))
        return
    bays = round(w.length / 4.4)
    w.draw(street, top, [(street + 0.35, street + 2.9, even(w.length, bays, 3.3))], shop)
    if not m.near:
        return
    w.proud(0, w.length, street + 3.35, street + 3.6, 0.15, TAN)
    for k in range(bays + 1):
        x, y = w.at(min(max(w.length * k / bays, 0.3), w.length - 0.3), 0.05)
        m.tube([(x, y, street - 0.5), (x, y, street + 3.35)], 0.3, TAN, "matte", 8)


def _bay(w: Wall, u0, u1, z0, z1, out: float, look: Look, gable: float = 0.0, run: float = 3.0, windows=None, rows=None) -> None:
    """A bay that stands out from a wall, with its own little roof: a gable so many metres high that runs back into the
    house, or a sloping skirt of metal where gable is 0."""
    m, wide = w.m, u1 - u0
    windows = windows or [(wide * 0.16, wide * 0.84)]
    rows = rows or [(z1 - 1.75, z1 - 0.35)]
    Wall(m, w.at(u0, out), w.at(u1, out)).draw(z0, z1, [(a, b, windows) for a, b in rows], look)
    for p, q in ((w.at(u0), w.at(u0, out)), (w.at(u1, out), w.at(u1))):
        m.panel(p, q, z0, z1, look.wall)
    m.flat([w.at(u0), w.at(u0, out), w.at(u1, out), w.at(u1)], z0, mix(TAN, look.wall, 0.4), down=True)
    inner = Plot(m, w.at(0) + m.site.at[:2], w.at(1) + m.site.at[:2])
    if gable:
        pitched(inner, (u0, u1, -out, run), z1, z1 + gable, "v", SEAM_ROOF, look.wall, trim=WHITE)
        if m.near:
            front = Wall(m, w.at(u0, out), w.at(u1, out))
            front.patch(wide / 2 - 0.22, wide / 2 + 0.22, z1 + gable * 0.25, z1 + gable * 0.25 + 0.5, BLUE_TRIM, out=0.02)
        return
    a, b, c, d = (*w.at(u0 - 0.2, out + 0.25), z1), (*w.at(u1 + 0.2, out + 0.25), z1), (*w.at(u1), z1 + 0.9), (*w.at(u0), z1 + 0.9)
    m.quad("matte", [a, b, c, d], SEAM_ROOF)
    m.quad("matte", [(*w.at(u0), z1), a, d], SEAM_ROOF)
    m.quad("matte", [b, (*w.at(u1), z1), c], SEAM_ROOF)


def _slim_corner(plot: Plot, up, yard: float) -> None:
    """The three-storey house on the corner of Willow Street: a band of windows wraps the corner under a metal skirt, and
    each street has a green two-storey bay with a gable (EBALDC's photo)."""
    willow, seventh = plot.wall(0, 14, 0, 0), plot.wall(0, 0, 13, 0)
    second, third = (up(9.5), up(10.9)), (up(12.15), up(13.6))
    willow.draw(yard, up(14.2), [(*third, [(11.1, 12.7)])], HOME)
    seventh.draw(yard, up(14.2), [(*second, [(11.2, 12.5)]), (*third, [(1.2, 2.9), (11.2, 12.5)])], HOME)
    for w, a, b in ((willow, 1.0, 4.8), (seventh, 6.0, 9.8)):
        _bay(w, a, b, up(8.75), up(14.1), 1.1, SAGE_BAY, gable=1.9, run=5.5, windows=[(0.35, 1.2), (1.45, 2.35), (2.6, 3.45)], rows=[second, third])
    _bay(seventh, -0.8, 4.2, up(8.45), up(11.1), 0.8, SAGE_BAY, windows=[(0.4, 1.8), (2.1, 3.5)], rows=[second])
    _bay(willow, 8.2, 14.0, up(8.45), up(11.1), 0.8, SAGE_BAY, windows=[(0.4, 1.8), (2.1, 3.5), (3.8, 5.2)], rows=[second])


def _slim_street(plot: Plot, up, yard: float) -> None:
    """7th Street beyond the corner: a low row with small bays, then the gable end of the east wing."""
    row, second = plot.wall(13, 0, 41, 0), (up(9.5), up(10.9))
    row.draw(yard, up(11.8), [(*second, [(6.6, 7.9), (14.8, 16.3), (24.6, 26.0)])], HOME)
    three = [(0.35, 1.2), (1.45, 2.35), (2.6, 3.45)]
    _bay(row, 1.6, 5.4, up(8.7), up(11.5), 0.8, SAGE_BAY, gable=1.5, run=2.5, windows=three, rows=[second])
    _bay(row, 9.2, 13.4, up(8.7), up(11.2), 0.8, HOME, windows=[(0.4, 1.9), (2.2, 3.8)], rows=[second])
    _bay(row, 18.2, 22.4, up(8.7), up(11.5), 0.9, SAGE_BAY, gable=1.6, run=2.5, windows=three, rows=[second])
    end = plot.wall(41, 2, 54, 2)
    end.draw(yard, up(14.2), [(*second, [(2.2, 3.6)])], HOME)
    _bay(end, 1.0, 5.2, up(11.3), up(13.6), 1.1, SAGE_BAY, windows=[(0.3, 1.9), (2.2, 3.9)], rows=[(up(12.1), up(13.4))])
    _bay(end, 7.0, 12.4, up(8.7), up(11.3), 3.4, HOME, gable=1.6, run=0.1, windows=[(1.0, 2.5), (2.8, 4.3)], rows=[second])
    if plot.m.near:
        disc(plot.m, end, 6.5, up(16.2), 0.42, (0.30, 0.32, 0.36), 0.03)


# ------------------------------------------------------------------ Mandela Gateway

GOLD, CHARCOAL, TAUPE, BROWN, PODIUM, RUST = (0.58, 0.31, 0.055), (0.075, 0.08, 0.088), (0.20, 0.185, 0.185), (0.17, 0.13, 0.11), (0.40, 0.35, 0.30), (0.26, 0.055, 0.03)
EAST_PART = [[12526.72, 7608.27], [12514.86, 7611.71], [12506.48, 7583.11], [12511.89, 7581.53], [12510.45, 7576.62], [12521.53, 7573.41],
             [12519.85, 7567.64], [12621.72, 7539.01], [12624.76, 7549.55], [12523.78, 7578.79], [12524.61, 7581.63], [12519.36, 7583.15]]
GATEWAY_WINDOW = dict(glass=(0.07, 0.11, 0.13), frame=WHITE, split=1.2, blinds=0.3)


@landmark("seventh_west", refs=["https://bridgehousing.com/properties/mandela-gateway/", "https://www.openstreetmap.org/way/1274809398",
                                "https://www.openstreetmap.org/way/149328944"], near_m=450, show_m=3000, hide_more=[EAST_PART])
def seventh_west(m: Model) -> None:
    """Mandela Gateway, the flats across 7th Street from West Oakland station: a golden box leans out over the corner of
    Center Street, then charcoal, brown bays with tipped caps, and the same again beyond Mandela Parkway. The street
    fronts follow BRIDGE Housing's photo and the film; the yard sides are ASSUMED."""
    up = m.site.up
    west, east = Plot(m, (12374.94, 7607.0), (12452.3, 7585.48)), Plot(m, (12519.85, 7567.64), (12621.72, 7539.01))
    _gateway_bar(west, up, 80, 13, [(0, 24.5, "plain", CHARCOAL, 6), (24.5, 27, "notch", RUST, 0), (27, 43.5, "caps", BROWN, 4), (43.5, 46.5, "notch", PODIUM, 0),
                                    (46.5, 66, "caps", BROWN, 4), (66, 68.5, "notch", RUST, 0), (68.5, 80, "plain", TAUPE, 3)])
    _gateway_bar(east, up, 106, 11, [(0, 19, "plain", TAUPE, 5), (19, 21, "notch", RUST, 0), (21, 39.5, "caps", BROWN, 4), (39.5, 42, "notch", PODIUM, 0),
                                     (42, 60.5, "caps", BROWN, 4), (60.5, 62.5, "notch", RUST, 0), (62.5, 81.5, "boxes", TAUPE, 6),
                                     (81.5, 83.5, "notch", RUST, 0), (83.5, 106, "boxes", TAUPE, 7)])
    _golden_box(west, up)
    cream, light = Look((0.64, 0.60, 0.53), **GATEWAY_WINDOW), Look((0.52, 0.50, 0.47), **GATEWAY_WINDOW)
    m.block(west.box(0, 56, 13, 31), -SINK_M, up(9.2), cream.wall, top_rgb=(0.22, 0.22, 0.2))  # north of this is open parking (lidar)
    m.block(west.box(57, 97, 13, 62), -SINK_M, up(9.2), PODIUM, top_rgb=(0.22, 0.22, 0.2))
    m.block(west.box(80, 91, 3, 13), -SINK_M, up(9.2), PODIUM, top_rgb=PALE_ROOF)
    _gateway_wing(west, (0, 56, 20.2, 31), up, 17.6, 18.5, cream)
    _gateway_wing(west, (85, 97, 14, 50), up, 17.6, 18.2, light)
    for box in ((58, 71, 31, 62), (85, 97, 50, 62)):  # the houses on 8th Street
        _gateway_wing(west, box, up, 14.4, 14.4, cream)
        pitched(west, box, up(14.4), up(16.3), "v", (0.22, 0.2, 0.19), cream.wall)
    for z in (11.9, 14.8) if m.near else ():  # open walkways with red rails between the two long wings
        m.flat(west.box(0.5, 56, 13, 20.2), up(z), CONCRETE)
        m.flat(west.box(0.5, 56, 13, 20.2), up(z) - 0.25, CONCRETE, down=True)
        west.wall(0.5, 20.2, 0.5, 13).proud(0, 7.2, up(z) - 0.25, up(z) + 1.1, 0.06, RUST)


def _gateway_wing(plot: Plot, box, up, roof: float, top: float, look: Look) -> None:
    """A plain wing of flats over the podium, two or three storeys of it."""
    m, ring = plot.m, plot.box(*box)
    count = round((roof - 9.2) / 2.8)
    for p, q in sides(ring):
        w = Wall(m, p, q)
        rows = storeys(up(9.2), 2.75, count, 0.8, 2.2, even(w.length, max(1, round(w.length / 4.5)), 1.7))
        if w.length < 16:  # the film shows one small window in a blank end
            rows = [(up(12.9), up(13.9), even(w.length, 1, 1.0))]
        w.draw(up(9.2), up(top), rows, look)
    if top > roof:
        m.flat(ring, up(roof), PALE_ROOF)
        rim(m, ring, up(roof), up(top), look.wall)


def _gateway_bar(plot: Plot, up, length: float, deep: float, parts) -> None:
    """One long building on 7th Street, front first: (from, to, kind, colour, how many windows) from west to east."""
    m, street, ring = plot.m, up(4.4), plot.box(0, length, 0, deep)
    m.skin(ring, -SINK_M, street, PODIUM)
    rear = Look(TAUPE, **GATEWAY_WINDOW)
    for w in (plot.wall(length, 0, length, deep), plot.wall(length, deep, 0, deep), plot.wall(0, deep, 0, 0)):
        gaps = even(w.length, round(w.length / 4.6), 1.7) if w.length > 16 else [(1.0, 2.6)]  # one column of windows at each end
        w.draw(street, up(18.2), storeys(up(9.4), 2.75, 3, 0.8, 2.2, gaps), rear)
    for u0, u1, kind, rgb, count in parts:
        w = plot.wall(u0, 0, u1, 0)
        _gateway_shops(w, street, up(9.4), kind)
        if kind == "notch":
            _gateway_notch(plot, u0, u1, up, rgb)
        elif kind == "caps":
            _gateway_caps(w, up, rgb, count)
        else:
            _gateway_plain(w, up, rgb, count, boxes=kind == "boxes")
    roof = [(0, deep)]
    for u0, u1, kind, _, _ in parts:
        roof += [(u0, 2.5 if kind == "notch" else 0), (u1, 2.5 if kind == "notch" else 0)]
    outline = plot.ring(*roof, (length, deep))
    m.flat(outline, up(17.5), PALE_ROOF)
    if m.near:
        rim(m, ring, up(17.5), up(17.9), PALE_ROOF)


def _gateway_shops(w: Wall, street: float, top: float, kind: str) -> None:
    """Shop windows between concrete piers that stand a little proud, on a strip of dark blue tiles."""
    shop, count = Look(PODIUM, DARK_GLASS, DARK_STEEL, depth=0.5, split=1.4, blinds=0.05), max(1, round(w.length / 4.4))
    if kind == "notch":
        w.draw(street, top, [], shop)
        return
    wide = w.length / count - 1.3
    w.draw(street, top, [(street + 0.7, street + 3.9, even(w.length, count, wide))], shop)
    for k in range(count + 1 if w.m.near else 0):
        u = min(max(w.length * k / count, 0.4), w.length - 0.4)
        w.proud(u - 0.4, u + 0.4, street - 0.5, street + 5.3, 0.4, (0.36, 0.34, 0.31))
        if k < count:
            w.patch(u + 0.4, u + w.length / count - 0.4, street, street + 0.68, (0.03, 0.045, 0.11), out=0.02)


def _gateway_plain(w: Wall, up, rgb, count: int, boxes: bool) -> None:
    """A flat front: small windows cut aslant under the roof, and below them large ones or three box bays."""
    look = Look(rgb, **GATEWAY_WINDOW)
    small = even(w.length, count, 0.95)
    large = [(0.8, 2.5), (w.length - 2.5, w.length - 0.8)] if boxes else even(w.length, max(2, round(w.length / 5.2)), 2.0)
    rows = [(up(9.9), up(11.5), large), (up(12.3), up(13.9), large)] if boxes else [(up(11.3), up(13.6), large)]
    w.draw(up(9.4), up(18.2), rows + [(up(15.4), up(16.9), small)], look)
    if w.m.near:
        for _, u in small:  # the slanting cheek of each small window, in shadow
            w.m.quad("matte", [(*w.at(u, 0.02), up(15.4)), (*w.at(u + 0.5, 0.02), up(16.9)), (*w.at(u, 0.02), up(16.9))], mix(rgb, DARK, 0.6))
    for u in even(w.length - 7, 3, 2.6) if boxes else ():
        _gateway_box(w, u[0] + 3.5, u[1] + 3.5, up, rgb, up(9.6), up(14.6), ((up(9.9), up(11.5)), (up(12.3), up(13.9))), out=0.45, cheek=(0.60, 0.58, 0.54))
    for k in range(round(w.length / 4.4) if boxes and w.m.near else 0):  # navy awnings between the piers
        bay = w.length / round(w.length / 4.4)
        a, b = bay * k + 0.5, bay * (k + 1) - 0.5
        slope = [(*w.at(a), up(9.1)), (*w.at(b), up(9.1)), (*w.at(b, 1.1), up(8.3)), (*w.at(a, 1.1), up(8.3))]
        for way in (UP, -UP):
            face(w.m, slope, way, (0.02, 0.03, 0.08))


def _gateway_box(w: Wall, u0, u1, up, rgb, low, high, rows, out: float = 0.9, cheek=None) -> None:
    """A closed bay with a tall window on each floor, its sides painted paler where a colour is given."""
    m, look = w.m, Look(mix(rgb, DARK, 0.15), **GATEWAY_WINDOW)
    Wall(m, w.at(u0, out), w.at(u1, out)).draw(low, high, [(a, b, [(0.45, u1 - u0 - 0.45)]) for a, b in rows], look)
    for p, q in ((w.at(u0), w.at(u0, out)), (w.at(u1, out), w.at(u1))):
        m.panel(p, q, low, high, cheek or look.wall)
    corners = [w.at(u0), w.at(u0, out), w.at(u1, out), w.at(u1)]
    if m.near:
        m.flat(corners, low, look.wall, down=True)
    m.flat(corners, high, look.wall)


def _gateway_caps(w: Wall, up, rgb, count: int) -> None:
    """Brown bays, each under a dark cap that tips up toward the street."""
    w.draw(up(9.4), up(17.9), [], Look(rgb))
    cap, bay = (0.07, 0.055, 0.05), w.length / count
    for k in range(count):
        a, b = bay * k + 0.75, bay * (k + 1) - 0.75
        _gateway_box(w, a, b, up, rgb, up(10.3), up(18.3), ((up(11.2), up(13.1)), (up(14.5), up(16.5))), out=1.1)
        edge = [w.at(a - 0.25, -0.8), w.at(b + 0.25, -0.8), w.at(b + 0.45, 1.9), w.at(a - 0.45, 1.9)]
        tops = [(*p, up(z)) for p, z in zip(edge, (18.3, 18.3, 19.3, 19.3))]
        face(w.m, tops, UP, cap)
        if w.m.near:
            face(w.m, [(x, y, z - 0.25) for x, y, z in tops], -UP, cap)
        for i, j in ((0, 3), (3, 2), (2, 1)):
            (x0, y0, z0), (x1, y1, z1) = tops[i], tops[j]
            out = np.array([*(w.n if (i, j) == (3, 2) else (-w.d if i == 0 else w.d)), 0])
            face(w.m, [(x0, y0, z0 - 0.25), (x1, y1, z1 - 0.25), (x1, y1, z1), (x0, y0, z0)], out, cap)


def _gateway_notch(plot: Plot, u0, u1, up, rgb) -> None:
    """A slot between two fronts, set back behind small balconies."""
    m, back = plot.m, plot.wall(u0, 2.5, u1, 2.5)
    back.draw(up(9.4), up(17.9), storeys(up(9.4), 2.75, 3, 0.1, 2.1, [(0.4, back.length - 0.4)]), Look(rgb, **GATEWAY_WINDOW))
    for a, b in (((u0, 0), (u0, 2.5)), ((u1, 2.5), (u1, 0))):
        m.panel(plot.at(*b), plot.at(*a), up(9.4), up(17.9), TAUPE)
    for z in (9.4, 12.15, 14.9):
        m.flat(plot.box(u0, u1, 0, 2.5), up(z), CONCRETE)
        if m.near:
            plot.wall(u0, 0.1, u1, 0.1).proud(0, u1 - u0, up(z) - 0.2, up(z) + 1.0, 0.06, (0.45, 0.43, 0.4))


def _golden_box(plot: Plot, up) -> None:
    """The box on the corner of Center Street. It grows wider toward the top on every open side."""
    m, low, high = plot.m, up(8.6), up(18.95)
    foot = plot.ring((-0.25, -0.25), (5.6, -0.25), (5.6, 5.9), (-0.25, 5.9))
    head = plot.ring((-1.15, -1.15), (6.5, -1.15), (6.5, 6.8), (-1.15, 6.8))
    across, upward = (0, 0.34, 0.66, 1), (0, 0.24, 0.44, 0.58, 0.8, 1)

    def spot(i, j, s, t):
        p, q = (foot[k] + (head[k] - foot[k]) * t for k in (i, j))
        return np.array([*(p + (q - p) * s), low + (high - low) * t])

    for i, j, windows in ((0, 1, True), (1, 2, False), (2, 3, False), (3, 0, True)):
        for a in range(3 if windows else 1):
            s0, s1 = (across[a], across[a + 1]) if windows else (0, 1)
            for b in range(5 if windows else 1):
                t0, t1 = (upward[b], upward[b + 1]) if windows else (0, 1)
                pane = windows and a == 1 and b in (1, 3)
                rgb = (0.10, 0.15, 0.17) if pane else mix(GOLD, DARK, 0.35) if windows and a == 1 and b == 2 else GOLD
                m.quad("glass" if pane else "matte", [spot(i, j, s0, t0), spot(i, j, s1, t0), spot(i, j, s1, t1), spot(i, j, s0, t1)], rgb)
                if pane and m.near:
                    m.beam(spot(i, j, 0.5, t0), spot(i, j, 0.5, t1), 0.12, WHITE, "matte")
                    m.beam(spot(i, j, s0, (t0 + t1) / 2), spot(i, j, s1, (t0 + t1) / 2), 0.12, WHITE, "matte")
    m.flat(foot, low, mix(GOLD, DARK, 0.3), down=True)
    m.flat(head, high, PALE_ROOF)
