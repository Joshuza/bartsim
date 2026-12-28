"""The two airport buildings a rider sees longest, built by landmarks_west.py: the International Terminal and the
garages either side of the BART station.

Heights are the lidar's. Everything along the terminal's front is measured off a photo taken square to it, whose scale the
steel makers' spans give (49, 116 and 49 m between the four columns). What no photo shows is marked ASSUMED.
"""
from __future__ import annotations

import math

import numpy as np

from landmark_faces import Wall, sides
from landmark_kit import GRAVEL, STEEL, Style, ellipse, inset, landmark, mix, rect, simpler

COMMONS = "https://commons.wikimedia.org/wiki/File:"
# set so that each is as bright beside the white columns as in the two photos, one in sun and one under cloud (SOURCES: Commons 4450348537, Airport2)
LOUVRE, FRAME, TRUSS, COLUMN = (0.24, 0.265, 0.27), (0.20, 0.225, 0.22), (0.26, 0.275, 0.275), (0.60, 0.61, 0.59)
SEA_GLASS, DARK, SKYLIGHT = (0.050, 0.070, 0.070), (0.014, 0.018, 0.018), (0.12, 0.15, 0.155)
OPEN, SLAB, LEAF = (0.012, 0.013, 0.014), (0.19, 0.187, 0.174), ((0.035, 0.060, 0.022), (0.050, 0.078, 0.028), (0.042, 0.066, 0.030))
LEDGE = 7.0  # the planted ledge between the two open decks below the road
ROAD, SHOULDER = 13.7, 17.3  # the road deck at the doors, and the top of the doors' own strip of glass
MIDDLE = -3.0  # the front's middle, along the building from the site's own middle
VALLEY, GREEN, WHITE_TO, END, EAVES = 27.5, 39.0, 101.0, 107.5, 117.0  # metres either side of it: roof, glass, louvres, wall, roof's end
FRONT, EDGE, BACK, REAR = -54.0, -63.0, 3.0, 34.0  # across it: glass (ASSUMED, in the roof's shade), the roof's edges, the lower roof's
SIDE_ROOF = ((27.5, 35.9), (33, 37.0), (39, 38.1), (45, 39.0), (51, 39.7), (57, 40.1), (64, 40.3), (71, 40.2), (78, 39.8), (85, 39.2), (92, 38.4), (99, 37.6), (106, 36.6), (112, 35.6), (117, 34.6))
SIDE_CHORD = ((27.5, 35.0), (40, 32.3), (58, 29.7), (71, 29.4), (83, 30.2), (107, 32.3), (117, 33.8))


def roof_at(u: float) -> float:
    """The roof's height `u` from the front's middle: a high vault, a sharp valley either side, then a long wing."""
    u = abs(u)
    return 40.7 - 4.8 * (u / VALLEY) ** 2 if u <= VALLEY else float(np.interp(u, *zip(*SIDE_ROOF)))


def chord_at(u: float) -> float:
    """The truss's lower edge."""
    u = abs(u)
    return 31.0 + 4.0 * (u / VALLEY) ** 2 if u <= VALLEY else float(np.interp(u, *zip(*SIDE_CHORD)))


@landmark("sfo_international", refs=[COMMONS + "International_Terminal_of_San_Francisco_International_Airport2.jpg", COMMONS + "SFOIntTermexterior_(4450348537).jpg",
                                     COMMONS + "San_Francisco_International_Airport_International_Terminal.jpg",
                                     COMMONS + "San_Francisco_International_Airport_aerial_view,_Sept._2026_-_01.jpg",
                                     "https://www.som.com/projects/san-francisco-international-airport-international-terminal/",
                                     "https://www.aisc.org/globalassets/modern-steel/archives/2001/07/"], near_m=900, show_m=7000)
def sfo_international(m):
    """The main hall (SOM, 2000): three roofs that meet in valleys, hung on white trusses over a glass front with white louvres."""
    turn = math.radians(107.3)
    c, s = math.cos(turn), math.sin(turn)
    p = lambda u, v: np.array([(u + MIDDLE) * c + v * s, (u + MIDDLE) * s - v * c])  # noqa: E731  along the front, and back from it
    low = Style("bands", wall=(0.60, 0.61, 0.60), glass=(0.06, 0.09, 0.10), bay=6.0, storey=6.1, win_h=0.34, sill=0.4, depth=0.3, fin=0.0, blinds=0.05)
    # the low building behind the front, then the taller block at each end and the one behind the hall
    ring = np.array([q for q in m.site.outline if (q[0] * s - q[1] * c) > FRONT + 1])
    m.walls(ring, 0, 18.4, low)
    m.flat(ring, 18.4, (0.50, 0.50, 0.49))
    for u0, u1 in ((116.5, 126.5), (-128.0, -117.5)):
        m.walls([p(u0, -58), p(u0, 45), p(u1, 45), p(u1, -58)], 0, 25.9, low)
        m.flat([p(u0, -58), p(u0, 45), p(u1, 45), p(u1, -58)], 25.9, (0.52, 0.52, 0.51))
    back = [p(-104, BACK - 1), p(-104, REAR), p(104, REAR), p(104, BACK - 1)]
    m.walls(back, 18.4, 31, low)
    m.flat(back, 31, (0.55, 0.55, 0.54))
    _front(m, Wall(m, p(END, FRONT), p(-END, FRONT)))
    for u, flip in ((END, 1), (-END, -1)):  # the hall's two ends, glass from the ground to the roof
        a, b = (p(u, BACK), p(u, FRONT)) if flip > 0 else (p(u, FRONT), p(u, BACK))
        m.wall(a, b, 0, roof_at(u) - 0.7, Style("curtain", glass=SEA_GLASS, frame=FRAME, bay=3.2, storey=3.4, fin=0.12, blinds=0.0, lamps=0.04))
    rear = [p(-END, BACK), p(END, BACK)]
    m.panel(*rear, 31, roof_at(END) - 0.7, DARK, "glass")
    _roof(m, p)
    if m.near:
        _trusses(m, p)
        m.sign("SAN FRANCISCO INTERNATIONAL", (*p(0, FRONT - 0.35), 27.2), 197.3, 2.7, (0.004, 0.006, 0.007), width=64.0)


def _front(m, w: Wall) -> None:
    """Doors under a canopy, then green glass in the middle, white louvres either side of it, and dark glass up to the roof.
    The louvres are aluminium with thin bands of glass between them (SOM), floodlit at night (Commons "SFO_international_terminal.jpg")."""
    at = lambda u: END - u  # noqa: E731  the wall runs from the north end
    top = 31.0
    _below_the_road(m, w)
    w.patch(0, w.length, ROAD, SHOULDER, DARK, "glass")
    for u0, u1 in ((GREEN, WHITE_TO), (-WHITE_TO, -GREEN)):
        a, b = at(u1), at(u0)
        w.patch(a, b, SHOULDER, top, LOUVRE, "floodlit")
        if m.near:
            for z in np.arange(SHOULDER + 0.9, top - 0.3, 1.25):  # the glass under each blade
                w.patch(a, b, z, z + 0.3, mix(LOUVRE, DARK, 0.55), "glass", out=0.03)
            for u in np.linspace(a, b, 8)[1:-1]:
                w.patch(u - 0.12, u + 0.12, SHOULDER, top, mix(LOUVRE, DARK, 0.25), out=0.06)
    for u0, u1 in ((-GREEN, GREEN), (WHITE_TO, END), (-END, -WHITE_TO)):
        _panes(m, w, at(u1), at(u0), SHOULDER, top)
    cuts = np.linspace(-END, END, 67 if m.near else 23)
    for a, b in zip(cuts, cuts[1:]):  # up to the roof, darker in its shade
        q, r = w.at(at(b)), w.at(at(a))
        m.quad("glass", [(*q, top), (*r, top), (*r, roof_at(a) - 0.6), (*q, roof_at(b) - 0.6)], mix(SEA_GLASS, DARK, 0.35 if abs(a + b) < 2 * VALLEY else 0.6))
        if m.near:
            m.panel(w.at(at(b), 0.04), w.at(at(b) + 0.14, 0.04), top, roof_at(b) - 0.6, FRAME)
    if m.near:
        for z in (33.3, 35.0):
            w.patch(0, w.length, z, z + 0.12, FRAME, out=0.05)
        w.proud(0, w.length, SHOULDER - 0.5, SHOULDER, 3.2, (0.50, 0.51, 0.51))  # the canopy over the doors


def _below_the_road(m, w: Wall) -> None:
    """Two open decks under the road at the doors: dark behind their columns, with a row of small trees on the ledge between."""
    w.patch(0, w.length, 0, ROAD, OPEN)
    w.patch(0, w.length, ROAD - 1.2, ROAD, SLAB, out=0.05)
    w.patch(0, w.length, LEDGE - 1.0, LEDGE, SLAB, out=0.05)
    if not m.near:
        return
    for u in np.arange(6.0, w.length, 17.0):
        w.patch(u - 0.6, u + 0.6, 0, ROAD, SLAB, out=0.06)
    w.proud(8, w.length - 8, LEDGE - 1.0, LEDGE, 3.4, SLAB)
    for u in np.arange(13.0, w.length - 10, 8.6):
        centre, wide, tall, turn = w.at(u + m.rng.uniform(-0.8, 0.8), 1.9), m.rng.uniform(1.3, 1.7), m.rng.uniform(3.0, 4.0), m.rng.uniform(0, 60)
        crown = lambda r: ellipse(2 * r, 2 * r, 5, centre, turn)  # noqa: B023, E731
        m.loft([(crown(0.7 * wide), LEDGE), (crown(wide), LEDGE + 0.4 * tall), (crown(0.75 * wide), LEDGE + 0.8 * tall), (crown(0.15), LEDGE + tall)], m.rng.choice(LEAF))


def _panes(m, w: Wall, a: float, b: float, z0: float, z1: float) -> None:
    """Green glass, no two panes quite alike, in thin pale bars."""
    cols, rows = (round((b - a) / 3.25), 6) if m.near else (1, 1)
    us, zs = np.linspace(a, b, cols + 1), np.linspace(z0, z1, rows + 1)
    for r in range(rows):
        for k in range(cols):
            shade = m.rng.uniform(0.85, 1.15)
            w.patch(us[k], us[k + 1], zs[r], zs[r + 1], tuple(v * shade for v in SEA_GLASS), "glass")
    if m.near:
        for z in zs[1:-1]:
            w.patch(a, b, z - 0.06, z + 0.06, FRAME, out=0.05)
        for u in us:
            w.patch(max(a, u - 0.06), min(b, u + 0.06), z0, z1, FRAME, out=0.05)


def _roof(m, p) -> None:
    """Grey panels with a pale rim on the wings, and between the valleys a vault of pale glass with white ribs (the 2026 aerial)."""
    wing = np.array([u for u, _ in SIDE_ROOF]) if m.near else np.array([27.5, 45, 64, 85, 106, 117])
    vault = np.linspace(-VALLEY, VALLEY, 21 if m.near else 7)
    for line, glazed in ((-wing[::-1], False), (vault, True), (wing, False)):
        for i, (a, b) in enumerate(zip(line, line[1:])):
            za, zb = roof_at(a), roof_at(b)
            (aw, ae), (bw, be) = (p(a, EDGE), p(a, BACK)), (p(b, EDGE), p(b, BACK))
            top = [(*aw, za), (*ae, za), (*be, zb), (*bw, zb)]
            rib = glazed and i % 4 == 0
            m.quad("glass" if glazed and not rib else "matte", top, SKYLIGHT if glazed and not rib else TRUSS if glazed else (0.38, 0.39, 0.39))
            m.quad("matte", [(*bw, zb - 0.6), (*be, zb - 0.6), (*ae, za - 0.6), (*aw, za - 0.6)], (0.42, 0.43, 0.43))
            m.quad("matte", [(*bw, zb - 0.6), (*aw, za - 0.6), (*aw, za), (*bw, zb)], TRUSS)
            m.quad("matte", [(*ae, za - 0.6), (*be, zb - 0.6), (*be, zb), (*ae, za)], TRUSS)
    for u, order in ((EAVES, 1), (-EAVES, -1)):
        z, (a, b) = roof_at(u), (p(u, BACK), p(u, EDGE))[::order]
        m.panel(a, b, z - 0.6, z, TRUSS)


def _trusses(m, p) -> None:
    """One lower tube, and struts from it up to the roof in front and behind: over the wings and, separately, under the vault."""
    for line in (np.linspace(-EAVES, -VALLEY, 17), np.linspace(-VALLEY, VALLEY, 11), np.linspace(VALLEY, EAVES, 17)):
        low = [(*p(u, -58.5), chord_at(u)) for u in line]
        front, behind = ([(*p(u, v), roof_at(u) - 0.8) for u in line] for v in (-62.2, FRONT - 0.6))
        for i in range(len(line) - 1):
            m.beam(low[i], low[i + 1], 0.5, TRUSS)
            m.beam(front[i], front[i + 1], 0.35, TRUSS)
            a, b = (i, i + 1) if i % 2 else (i + 1, i)
            m.beam(low[a], front[b], 0.26, TRUSS)
            m.beam(low[a], behind[b], 0.26, TRUSS)
            if 0 < i:
                m.beam(low[i], front[i], 0.22, TRUSS)
    for u in (-83, -58, 58, 83):
        m.tube([(*p(u, -58.5), 0), (*p(u, -58.5), chord_at(u) - 0.8)], 1.0, COLUMN, sides=12)
        m.tube([(*p(u, -58.5), chord_at(u) - 0.8), (*p(u, -58.5), roof_at(u) - 0.6)], 0.45, TRUSS, sides=8)


# ------------------------------------------------------------------ the garages

PRECAST, SILVER, SCREEN = (0.50, 0.50, 0.48), (0.52, 0.53, 0.54), (0.30, 0.31, 0.32)
CONCRETE = (0.36, 0.34, 0.30)  # the bare concrete of the decks beside the station, darker than the precast
DECKS, DECK_H, DECK_TOP = 9, 31.0 / 9, 31.0
# the lift houses the lidar shows at 40 m: which garage, middle, size
LIFT_HOUSES = {"w24294330": ((3808.5, -13646.0, 24, 9), (3880.0, -13613.0, 11, 20)), "w24294331": ((3775.0, -13440.0, 27, 8),)}


@landmark("sfo_garages", refs=[COMMONS + "SFOIntTermexterior_(4450348537).jpg", COMMONS + "International_Terminal_of_San_Francisco_International_Airport2.jpg",
                               COMMONS + "San_Francisco_International_Airport_aerial_view,_Sept._2026_-_01.jpg"], near_m=700, show_m=5000)
def sfo_garages(m):
    """Garages A and G, nine decks to 31 m (lidar). The photo from the approach shows garage A: pale precast walls with grey
    louvred screens over the decks towards the terminal, plain wall with a few slots at the other end, and a silver round
    ramp in the corner. G is its mirror image in the photo taken square to the terminal; its far sides are ASSUMED alike."""
    for part in m.site.parts:
        ring, foot = simpler(part["outline"], 0.4), part["ground"] - m.site.ground
        middle = ring.mean(0)
        for a, b in sides(ring):
            w = Wall(m, a, b)
            if w.length > 60:
                _long_side(m, w, foot, bool(w.d[0] > 0), by_station=part["osm"] == "w24294331" and w.d[0] < 0)
            elif w.length < 12:  # the short pieces of the round ends
                _ramp_piece(m, w, foot)
            else:
                _plain_side(m, w, foot)
        m.parapet(ring, DECK_TOP, 1.1, PRECAST, 0.35)
        m.flat(inset(ring, 0.35) if m.near else ring, DECK_TOP, (0.36, 0.36, 0.35))
        for x, y, long_, deep in LIFT_HOUSES[part["osm"]]:
            m.block(rect(long_, deep, np.array((x, y)) - m.site.at[:2], 17.3), DECK_TOP, 40.0 - m.site.ground, (0.66, 0.67, 0.67), top_rgb=GRAVEL)
        if m.near:
            along = np.array([math.cos(math.radians(17.3)), math.sin(math.radians(17.3))])
            for k in range(-4, 5):  # lamp posts down the middle of the top deck
                q = middle + 13 * k * along
                m.beam((*q, DECK_TOP), (*q, 37), 0.16, STEEL)


def _long_side(m, w: Wall, foot: float, from_west: bool, by_station: bool = False) -> None:
    """Screens over the decks for the two thirds towards the terminal, plain precast with a few slots for the rest. Beside
    the BART station the rest is open decks, seen through the station's glass."""
    split = w.length * 0.36
    plain, screened = ((0.0, split), (split, w.length)) if from_west else ((w.length - split, w.length), (0.0, w.length - split))
    (_open_decks if by_station else _slots)(m, w, *plain, foot)
    a, b = screened
    bays = max(1, round((b - a) / 9.0))
    for r in range(DECKS):
        low = foot + r * (DECK_TOP - foot) / DECKS
        high = foot + (r + 1) * (DECK_TOP - foot) / DECKS
        if r in (0, DECKS - 1):  # the ground floor and the top deck's wall are plain
            w.patch(a, b, low - (3.0 if r == 0 else 0), high, PRECAST)
            continue
        w.patch(a, b, low, low + 0.55, PRECAST)
        w.patch(a, b, low + 0.55, high, (0.028, 0.029, 0.032))
        w.patch(a, b, low + 1.15, low + 1.75, SCREEN, out=0.04)
        w.patch(a, b, low + 2.25, low + 2.85, SCREEN, out=0.04)
    if m.near:
        for k in range(bays * 3 + 1):  # posts of the screens, and every third a column
            u, wide = a + (b - a) * k / (bays * 3), 0.32 if k % 3 == 0 else 0.10
            w.patch(max(a, u - wide), min(b, u + wide), foot + (DECK_TOP - foot) / DECKS, foot + (DECKS - 1) * (DECK_TOP - foot) / DECKS, PRECAST if k % 3 == 0 else SCREEN, out=0.08)


def _open_decks(m, w: Wall, a: float, b: float, foot: float) -> None:
    """Open decks between bare concrete parapets, with uprights and a wide one at the corner, as in Commons "Tracks entering
    SFO station, July 2018"."""
    step = (DECK_TOP - foot) / DECKS
    w.patch(a, b, foot - 3.0, foot, CONCRETE)
    for r in range(DECKS):
        low = foot + r * step
        w.patch(a, b, low, low + 0.36 * step, CONCRETE)
        w.patch(a, b, low + 0.36 * step, low + step, (0.028, 0.029, 0.032))
    if m.near:
        bays = max(1, round((b - a) / 9.0))
        for k in range(bays + 1):
            u, wide = a + (b - a) * k / bays, 0.6 if k in (0, bays) else 0.35
            w.patch(max(a, u - wide), min(b, u + wide), foot, DECK_TOP, CONCRETE, out=0.08)


def _slots(m, w: Wall, a: float, b: float, foot: float) -> None:
    """Plain precast panels with a short dark slot on some decks, and the panels' joints."""
    w.patch(a, b, foot - 3.0, DECK_TOP, PRECAST)
    step = (DECK_TOP - foot) / DECKS
    mid = (a + b) / 2
    for r in range(2, DECKS - 1):
        for u in ((mid - 1.8, mid + 1.8) if r % 2 else ()):
            w.patch(u - 1.6, u + 1.6, foot + r * step + 1.3, foot + r * step + 2.6, (0.025, 0.026, 0.028), out=0.03)
    if m.near:
        for r in range(1, DECKS):
            w.patch(a, b, foot + r * step - 0.05, foot + r * step + 0.05, mix(PRECAST, (0, 0, 0), 0.35), out=0.02)


def _plain_side(m, w: Wall, foot: float) -> None:
    """An end wall: precast, with one column of small openings near each edge."""
    w.patch(0, w.length, foot - 3.0, DECK_TOP, mix(PRECAST, (1, 1, 1), 0.2))
    step = (DECK_TOP - foot) / DECKS
    for r in range(1, DECKS):
        for u in (1.6, w.length - 1.6):
            w.patch(u - 0.7, u + 0.7, foot + r * step + 1.0, foot + r * step + 2.2, (0.025, 0.026, 0.028), out=0.03)


def _ramp_piece(m, w: Wall, foot: float) -> None:
    """The round ramp: bands of silver metal with a dark gap at every second deck, as wide as the photo's."""
    step = (DECK_TOP - foot) / DECKS
    w.patch(0, w.length, foot - 3.0, foot + step, SILVER, "metal")
    for r in range(1, DECKS):
        low = foot + r * step
        w.patch(0, w.length, low, low + 1.1, (0.025, 0.026, 0.028))
        w.patch(0, w.length, low + 1.1, low + step, SILVER, "metal")
