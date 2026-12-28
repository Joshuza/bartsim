"""West Oakland landmarks close beside the Red Line: the mail centre's car park and the Oakland Machine Works here, the homes
in landmarks_east_west_oakland_homes.py.

Build one, with pictures to judge it by:
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \\
      --python blender/landmarks_east_west_oakland.py -- usps_garage --shots data/landmarks/shots

Where the heights, plans and colours come from is told at the top of the homes file.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_faces import Look, Wall, rim, sides  # noqa: E402
from landmark_kit import ASPHALT, CONCRETE, DARK_GLASS, SINK_M, WHITE, Model, landmark, main, mix  # noqa: E402
from landmarks_east_west_oakland_homes import DARK, PALE_ROOF, UP, Plot, face, pitched  # noqa: E402  (it registers the homes too)


# ------------------------------------------------------------------ the mail centre's car park

DECK, BAY_PAINT = (0.11, 0.105, 0.097), (0.50, 0.49, 0.46)  # the aerial photo's deck beside its streets; ASSUMED for the paint
BAY_M, LINE_M, LINE_UP_M = 2.7, 0.12, 0.05
GARAGE_OPEN = ((4.95, 7.1), (8.6, 10.6), (12.15, 14.25))  # the gaps between its floors, in metres above sea level


@landmark("usps_garage", refs=["https://localwiki.org/oakland/Oakland_Main_Post_Office", "https://www.openstreetmap.org/way/121551547"], near_m=500, show_m=3500)
def usps_garage(m: Model) -> None:
    """The four-level concrete car park in front of the main post office, close on the right at 38:08 to 38:13 of the film.
    Three open floors under a deep parapet, with narrow notches in the long wall and a top deck whose middle climbs to the
    east. The far side is ASSUMED to match, without the notches. The deck is worn concrete with faded bays (aerial photo)."""
    up, concrete = m.site.up, (0.57, 0.48, 0.44)  # a shade greyer than the post office behind it
    plot = Plot(m, (11707.29, 7746.63), (11685.23, 7669.41))  # u runs south along the wall facing the tube, v goes east
    ring = plot.ring((0, 0), (17, 0), (17, 4), (20, 4), (20, 0), (60, 0), (60, 4), (63, 4), (63, 0), (80.3, 0), (80.3, 5.3), (84.1, 5.3),
                     (84.1, 92.5), (80, 92.5), (80, 97.2), (0, 97.2), (0, 92.6), (-4, 92.6), (-4, 5.2), (0, 5.2))
    deck, top = up(14.6), up(16.15)
    for p, q in sides(ring):
        _garage_wall(Wall(m, p, q), up, top, concrete)
    hole = plot.box(17.5, 62.5, 17, 96.8)
    m.flat(ring, deck, DECK, holes=[hole])
    rim(m, ring, deck, top, concrete)
    _garage_ramp(plot, up, concrete)
    if m.near:
        _garage_roof(plot, deck)


def _garage_wall(w: Wall, up, top, concrete) -> None:
    """One wall: flat columns and parapet, floor edges set a little back, and a dark car park behind."""
    m, street, bays = w.m, up(4.1), max(1, round(w.length / 5.35))
    bay, half, back = w.length / bays, 0.65 if w.length > 6 else 0.45, 5.0
    w.patch(0, w.length, -SINK_M, street, concrete)
    if not m.near:
        gaps = [(bay * k + half, bay * (k + 1) - half) for k in range(bays)]
        w.draw(street, top, [(up(a), up(b), gaps) for a, b in GARAGE_OPEN], Look(concrete, DARK))
        return
    w.patch(0, w.length, up(GARAGE_OPEN[-1][1]), top, concrete)
    for k in range(bays + 1):
        a, b = max(bay * k - half, 0), min(bay * k + half, w.length)
        w.patch(a, b, street, up(14.25), concrete)
        for u, v in ((a, 1), (b, -1)):
            near, far = w.at(u), w.at(u, -0.7)
            m.panel(*((far, near) if v > 0 else (near, far)), street, up(14.25), mix(concrete, DARK, 0.25))
    floor = street
    for level, (a, b) in enumerate(GARAGE_OPEN):
        w.patch(0, w.length, floor, up(a), concrete, out=-0.12)
        f0, f1, g0, g1 = w.at(0, -0.12), w.at(w.length, -0.12), w.at(0, -back), w.at(w.length, -back)
        m.quad("matte", [(*f0, up(a)), (*f1, up(a)), (*g1, up(a) - 1.0), (*g0, up(a) - 1.0)], mix(concrete, DARK, 0.7))
        m.quad("matte", [(*g0, up(b)), (*g1, up(b)), (*f1, up(b)), (*f0, up(b))], mix(concrete, DARK, 0.75))
        m.panel(g0, g1, up(a) - 1.0, up(b), DARK)
        for p, q, inward in ((f0, g0, w.d), (f1, g1, -w.d)):  # dark ends, or the sky shows through beside the notches
            face(m, [(*p, up(a) - 1.0), (*q, up(a) - 1.0), (*q, up(b)), (*p, up(b))], np.array([*inward, 0]), DARK)
        for k in range(bays if w.length > 6 else 0):
            _garage_bay(w, bay * k, bay, level, up(a), up(b))
        floor = up(b)


def _garage_bay(w: Wall, u: float, bay: float, level: int, low: float, high: float) -> None:
    """What shows in one gap: a metal grille on the ground floor, and above it the roofs of parked cars."""
    if level == 0:
        for k in range(1, 8):
            x = u + bay * k / 8
            w.patch(x - 0.04, x + 0.04, low, high, (0.28, 0.30, 0.29), out=-0.3)
        return
    for x in (u + 1.7, u + 3.6):
        if w.m.rng.random() < 0.45:
            paint = w.m.rng.choice([(0.45, 0.45, 0.46), (0.5, 0.5, 0.48), (0.06, 0.06, 0.07), (0.12, 0.13, 0.15), (0.16, 0.03, 0.03)])
            w.patch(x - 0.65, x + 0.65, low - 0.1, low + 0.42, (0.03, 0.04, 0.05), "glass", -1.5)
            p, q, r, s = w.at(x - 0.65, -1.5), w.at(x + 0.65, -1.5), w.at(x + 0.65, -3.2), w.at(x - 0.65, -3.2)
            w.m.quad("matte", [(*c, low + 0.42) for c in (p, q, r, s)], paint)


def _garage_ramp(plot: Plot, up, concrete) -> None:
    """The middle of the top deck climbs 3.6 m to the east between two narrow light wells (lidar)."""
    m, floor, rail = plot.m, DECK, 1.2
    rise = [(17, 14.6), (85, 18.0), (97.2, 18.0)]
    for (v0, z0), (v1, z1) in zip(rise, rise[1:]):
        face(m, [(*plot.at(u, v), up(z)) for u, v, z in ((19, v0, z0), (61.2, v0, z0), (61.2, v1, z1), (19, v1, z1))], UP, floor)
        for u, outward in ((19, -1), (61.2, 1)):
            edge = [(*plot.at(u, v0), up(8)), (*plot.at(u, v1), up(8)), (*plot.at(u, v1), up(z1) + rail), (*plot.at(u, v0), up(z0) + rail)]
            for way in (1, -1):  # the rail shows from the ramp as well as from the well
                face(m, edge, np.array([*(plot.t * outward * way), 0]), CONCRETE)
    w = plot.wall(62.5, 97.2, 17.5, 97.2)  # the tall parapet at its east end
    w.patch(0, w.length, up(16.15), up(19.6), concrete)
    m.panel(plot.at(17.5, 97.0), plot.at(62.5, 97.0), up(18), up(19.6), concrete)
    for u0, u1 in ((17.5, 19), (61.2, 62.5)):
        m.flat(plot.box(u0, u1, 17, 79), up(7), DARK)
        m.flat(plot.box(u0, u1, 79, 97.2), up(14.6), floor)
        outer, out = (17.5, 1) if u0 < 20 else (62.5, -1)
        for way in (1, -1):
            face(m, [(*plot.at(outer, v), up(z)) for v, z in ((17, 7), (97, 7), (97, 15.5), (17, 15.5))], np.array([*(plot.t * out * way), 0]), concrete)


def _garage_bays(plot: Plot, deck: float) -> None:
    """The faded lines between the bays. The aerial photo shows the west row and a double row up the middle of the ramp; the
    other rows are ASSUMED, as the strips and the ramp are as wide as rows of bays and an aisle between them need."""
    m, up = plot.m, plot.m.site.up
    climb = lambda v: deck + (up(18.0) - up(14.6)) * min(max((v - 17) / 68, 0), 1)  # noqa: E731
    for u0, u1, v0, count, height in ((0.5, 5.3, 10, 29, lambda v: deck), (11.8, 16.6, 17, 25, lambda v: deck), (63.4, 68.2, 17, 25, lambda v: deck),
                                      (74.7, 79.5, 10, 29, lambda v: deck), (19.4, 24.2, 20, 25, climb), (35.3, 45.0, 20, 25, climb), (56.0, 60.8, 20, 25, climb)):
        for k in range(count):
            v = v0 + BAY_M * k
            line = [(*plot.at(u, w), height(w) + LINE_UP_M) for u, w in ((u0, v), (u1, v), (u1, v + LINE_M), (u0, v + LINE_M))]
            face(m, line, UP, BAY_PAINT)
    face(m, [(*plot.at(u, v), climb(v) + LINE_UP_M) for u, v in ((40.1, 20), (40.2, 20), (40.2, 84.8), (40.1, 84.8))], UP, BAY_PAINT)
    for k in range(14):  # the west row, nose to the street
        u = 21.0 + BAY_M * k
        face(m, [(*plot.at(a, v), deck + LINE_UP_M) for a, v in ((u, 4.6), (u + LINE_M, 4.6), (u + LINE_M, 9.4), (u, 9.4))], UP, BAY_PAINT)


def _garage_roof(plot: Plot, deck: float) -> None:
    """Lamp posts where the lidar caught them and the film shows them, and a few cars parked in the bays."""
    m = plot.m
    _garage_bays(plot, deck)
    for u, v in ((30, 0.4), (4, 6), (-3.6, 49), (12, 17), (12, 45), (12, 73), (72, 17), (72, 45), (72, 73)):
        x, y = plot.at(u, v)
        m.tube([(x, y, deck), (x, y, deck + 7.4)], 0.1, (0.22, 0.2, 0.19), "matte", 5)
        m.box((x, y, deck + 7.35), (1.5, 0.35, 0.14), (0.22, 0.2, 0.19))
    for u, row, k in ((2.9, 10, 4), (2.9, 10, 5), (2.9, 10, 8), (2.9, 10, 15), (14.2, 17, 4), (14.2, 17, 7), (65.8, 17, 2), (65.8, 17, 3),
                      (65.8, 17, 8), (77.1, 10, 7), (77.1, 10, 14)):
        v = row + BAY_M * (k + 0.5) + LINE_M / 2
        turn, paint = np.degrees(np.arctan2(*plot.t[::-1])), m.rng.choice([(0.55, 0.55, 0.54), (0.08, 0.08, 0.09), (0.3, 0.31, 0.32)])
        m.box((*plot.at(u, v), deck + 0.25), (4.5, 1.8, 0.65), paint, turn_deg=turn, under=False)
        m.box((*plot.at(u, v), deck + 0.9), (2.4, 1.6, 0.55), (0.04, 0.05, 0.06), "glass", turn, False)


# ------------------------------------------------------------------ the Oakland Machine Works

SHED, NAVY, SHED_ROOF = (0.19, 0.23, 0.31), (0.015, 0.022, 0.06), (0.13, 0.14, 0.105)
WEST_SHOP = [[13793.7, 6813.32], [13806.88, 6839.34], [13766.0, 6860.0], [13753.0, 6833.0]]


@landmark("oakland_machine_works", refs=["http://www.oaklandmachineworks.com/directions.html", "https://www.openstreetmap.org/way/142178714",
                                         "https://www.openstreetmap.org/way/368009893"], near_m=400, show_m=2000, hide_more=[WEST_SHOP])
def oakland_machine_works(m: Model) -> None:
    """The engine shop at 561 4th Street, on the right just before the tunnel (the film at 41:23 to 41:27): a blue-grey shed
    with a green roof and its name on the gable, and the long low workshop that shares its paint. The walls away
    from 4th Street are ASSUMED blank."""
    up, plot = m.site.up, Plot(m, (13792.75, 6811.42), (13815.18, 6800.5))  # u runs east, v toward 4th Street and the track
    street, front, look = up(5.0), 31.8, Look(SHED, DARK_GLASS, mix(SHED, WHITE, 0.25), depth=0.12, split=1.0)
    ridge, eave, foot = (13.7, 16.9), (24.7, 13.4), (-1.0, 11.7)
    _works_gable(plot, up, street, look)
    for v0, v1, (u1, z1) in ((0, 20, (5.0, 13.4)), (20, front, foot)):  # the west slope comes lower near the street
        face(m, [(*plot.at(u, v), up(z)) for u, v, z in ((ridge[0], v0, ridge[1]), (ridge[0], v1, ridge[1]), (u1, v1, z1), (u1, v0, z1))], UP, SHED_ROOF)
    face(m, [(*plot.at(u, v), up(z)) for u, v, z in ((ridge[0], 0, ridge[1]), (ridge[0], front, ridge[1]), (*eave[:1], front, eave[1]), (*eave[:1], 0, eave[1]))], UP, SHED_ROOF)
    plot.wall(5, 20, 5, 0).patch(0, 20, up(10), up(13.4), (0.62, 0.60, 0.55))   # the white upright strip the sun catches
    plot.wall(-1, front, -1, 20).patch(0, front - 20, up(9.5), up(11.7), (0.62, 0.60, 0.55))
    face(m, [(*plot.at(u, 20), up(z)) for u, z in ((5, 13.4), (-1, 11.7), (-1, 9.5), (5, 9.5))], np.array([*-plot.n, 0]), SHED)
    m.flat(plot.box(-1, 5, 0, 20), up(11.0), PALE_ROOF)
    plot.wall(24.7, 0, 24.7, front).draw(-SINK_M, up(13.4), [], look)
    back = [(*plot.at(u, 0), z) for u, z in ((-1, -SINK_M), (24.7, -SINK_M), (24.7, up(13.4)), (13.7, up(16.9)), (5, up(13.4)), (-1, up(11.7)))]
    face(m, back, np.array([*-plot.n, 0]), SHED)
    _works_vent(plot, up)
    _works_low(plot, up, street, front, look)


def _works_gable(plot: Plot, up, street: float, look: Look) -> None:
    """The end on 4th Street, seen from the train: doors, odd windows and the name in navy letters."""
    m, w = plot.m, plot.wall(24.7, 31.8, -1, 31.8)  # its left end is the east one
    w.patch(0, w.length, -SINK_M, street, CONCRETE)
    w.draw(street, up(8.6), [(street + 0.1, up(8.55), [(11.1, 21.4)])], Look(SHED, mix(SHED, DARK, 0.15), SHED, depth=0.08, split=5.2, blinds=0, lamps=0))
    rows = [(up(8.8), up(10.0), [(2.6, 4.4), (7.2, 9.1)]), (up(10.05), up(11.3), [(23.2, 25.2)])]
    w.draw(up(8.6), up(11.7), rows, look)
    peak = [(*w.at(u), up(z)) for u, z in ((0, 11.7), (w.length, 11.7), (11.0, 16.9), (0, 13.4))]
    face(m, peak, np.array([*w.n, 0]), SHED)
    middle = w.at(11.2, 0.08)
    m.sign("Oakland Machine Works", (*middle, up(12.6)), np.degrees(np.arctan2(w.n[1], w.n[0])), 0.75, NAVY, thick=0.1, width=8.6)
    if m.near:
        w.patch(22.9, 25.2, up(6.0), up(7.2), DARK_GLASS, "glass", 0.02)
        w.patch(2.8, 4.2, up(6.0), up(7.0), DARK_GLASS, "glass", 0.02)
        w.patch(5.6, 6.6, street, up(7.2), NAVY, out=0.02)


def _works_vent(plot: Plot, up) -> None:
    """The white vent house that rides the ridge."""
    box = (12.2, 15.2, 13.3, 18.8)
    plot.m.skin(plot.box(*box), up(16), up(17.9), (0.62, 0.60, 0.55))
    pitched(plot, box, up(17.85), up(18.5), "v", SHED_ROOF, (0.62, 0.60, 0.55), seam=9)


def _works_low(plot: Plot, up, street: float, front: float, look: Look) -> None:
    """The long workshop: a blank upper wall over a navy band, then doors and steel windows, under three shallow roofs."""
    m, w = plot.m, plot.wall(-1, front, -46, front)
    top, band = up(12.0), up(9.0)
    w.patch(0, w.length, -SINK_M, street, CONCRETE)
    glass = [(5.2, 7.2)], [(18, 20.5), (22.8, 25.2), (26.4, 30.6)]
    door = Look(SHED, mix(SHED, DARK, 0.2), SHED, depth=0.15, split=9, blinds=0, lamps=0)
    for u0, u1, rows, how in ((0, 9.5, [(up(6.4), up(7.4), glass[0])], look), (9.5, 15, [(street + 0.1, up(8.3), [(10.4, 14.4)])], door),
                              (15, 31.2, [(street + 0.5, up(6.5), glass[1]), (up(7.8), up(8.8), glass[1])], look),
                              (31.2, 36.5, [(street + 0.1, up(8.5), [(31.6, 35.8)])], door), (36.5, w.length, [(up(6.0), up(7.5), [(37.3, 39.7)])], look)):
        w.draw(street, band, rows, how, u0, u1)
    w.patch(0, 4, band, up(10.4), SHED)  # lower beside the gable, where the white step above it shows
    w.patch(4, w.length, band, top, SHED)
    face(m, [(*w.at(4, v), z) for v, z in ((0, up(10.4)), (-0.3, up(10.4)), (-0.3, top), (0, top))], np.array([*-w.d, 0]), SHED)
    w.proud(0, w.length, band, band + 0.45, 0.3, NAVY)
    for u in (11.2, 25.6, 41.2) if m.near else ():
        w.proud(u - 0.12, u + 0.12, street, band, 0.2, mix(SHED, WHITE, 0.15))
    m.panel(plot.at(-46, front - 0.3), plot.at(-5, front - 0.3), up(10), top, SHED)  # the back of the upper wall
    m.quad("matte", [(*plot.at(u, v), top) for u, v in ((-46, front - 0.3), (-5, front - 0.3), (-5, front), (-46, front))], SHED)
    for a, b in (((-46, front), (-46, 0)), ((-46, 0), (-1, 0))):
        plot.wall(*a, *b).draw(-SINK_M, up(10.3), [], look)
    for k in range(3):
        u = -46 + 15 * k
        pitched(plot, (u, u + 15, 0, front - 0.4), up(10.2), up(11.6), "v", ASPHALT if k == 1 else (0.26, 0.26, 0.25), SHED, seam=99)


if __name__ == "__main__":
    main("east")
