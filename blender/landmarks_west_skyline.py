"""The San Francisco skyline as it is seen across the bay from the West Oakland aerial, 7 to 9 km off, and Sutro
Tower above Glen Park. Built by landmarks_west.py. The two spans of the Bay Bridge are in landmarks_west_bridge.py.

From that far only the outline, the colour and the proportions show, so the far models are plain and cheap. The
close-up models are for the free camera.
"""
from __future__ import annotations

import math

import numpy as np

from landmark_kit import BLUE_GLASS, CONCRETE, DARK_GLASS, GRAVEL, WHITE, Style, anticlockwise, ellipse, inset, landmark, mix, rect, simpler

COMMONS = "https://commons.wikimedia.org/wiki/File:"
SEEN_M = 15000  # how far off these still show


def storeys(m, ring_at, z0: float, z1: float, rows: int, wall, glass, share: float, ledge: float = 0.0, smooth: bool = False) -> None:
    """Walls that lean or curve: each storey a strip of wall under a strip of glass. ring_at(z) is the outline at a
    height. ledge: how far each strip of wall stands out in front of the glass (close-up model only)."""
    if not m.near:  # one plain colour: stripes a few pixels tall shimmer as the train moves
        z = np.linspace(z0, z1, 7)
        m.loft([(ring_at(h), h) for h in z], mix(wall, glass, share), smooth=smooth)
        return
    z = np.linspace(z0, z1, rows + 1)
    for a, b in zip(z, z[1:]):
        mid = a + (b - a) * (1 - share)
        ra, rm, rb = ring_at(a), ring_at(mid), ring_at(b)
        out = ledge
        if out:
            oa, om = inset(ra, -out), inset(rm, -out)
            m.loft([(oa, a), (om, mid)], wall, smooth=smooth)
            for i in range(len(oa)):
                j = (i + 1) % len(oa)
                m.quad("matte", [(*om[i], mid), (*om[j], mid), (*rm[j], mid), (*rm[i], mid)], wall)
                m.quad("matte", [(*ra[i], a), (*ra[j], a), (*oa[j], a), (*oa[i], a)], mix(wall, (0, 0, 0), 0.3))
        else:
            m.loft([(ra, a), (rm, mid)], wall, smooth=smooth)
        shade = m.rng.uniform(0.85, 1.15)
        m.loft([(rm, mid), (rb, b)], tuple(c * shade for c in glass), "glass", smooth=smooth)


@landmark("salesforce_tower", refs=[COMMONS + "San_Francisco,_California_April_2022_Salesforce_Tower.jpg", "https://www.skyscrapercenter.com/building/salesforce-tower/290",
                                    "https://www.architecturalrecord.com/articles/13511-salesforce-tower-by-pelli-clarke-pelli"], near_m=900, show_m=SEEN_M)
def salesforce_tower(m):
    """326 m (1,070 ft), the tallest in the city: a square with round corners that narrows in a long curve, banded
    by white metal sunshades, with a pale open crown above the 296 m roof."""
    sides = 40 if m.near else 20
    wide = math.sqrt(m.site.parts[0]["area"]) * 1.04  # a rounded square of the footprint's own area

    def ring(z: float):
        t = max(0.0, (z - 70) / 256)
        w = wide * (1 - 0.55 * t ** 2.6)  # the curve read off the photo (ASSUMED)
        return ellipse(w, w, sides, turn_deg=45, square=4.5)
    glass, white = (0.13, 0.19, 0.25), (0.62, 0.64, 0.66)
    if m.near:
        storeys(m, ring, 0, 284, 60, white, glass, 0.70, ledge=0.45, smooth=True)
        storeys(m, ring, 284, 326, 14, (0.74, 0.75, 0.77), (0.45, 0.49, 0.53), 0.55, ledge=0.3, smooth=True)
    else:
        body = mix(glass, white, 0.42)
        z = [0, 70, 130, 180, 225, 260, 284]
        m.loft([(ring(h), h) for h in z], body, "glass")
        m.loft([(ring(h), h) for h in (284, 305, 326)], (0.66, 0.69, 0.72))
    m.flat(ring(326), 326, (0.4, 0.42, 0.44))


@landmark("transamerica", refs=[COMMONS + "SF_Transamerica_full_CA.jpg", "https://en.wikipedia.org/wiki/Transamerica_Pyramid",
                                "https://www.skyscrapercenter.com/building/id/772"], near_m=900, show_m=SEEN_M)
def transamerica(m):
    """260 m (853 ft): a four-sided spire of white quartz concrete 53.3 m wide at its foot. The top 65 m is the
    plain metal-clad point. Two upright wings, for the lifts and the stairs, stand out of its east and west faces."""
    top, plain, white = 260.0, 195.0, (0.68, 0.67, 0.63)
    turn = 9.0  # the street grid's lean, as the footprint's

    def ring(z: float):
        w = 53.3 * (1 - z / (top + 4))
        return rect(w, w, turn_deg=turn)
    feet = 9.0
    storeys(m, ring, feet, plain, 46, white, (0.10, 0.11, 0.12), 0.42, ledge=0.35)
    m.loft([(ring(plain), plain), (ring(top), top)], (0.70, 0.70, 0.69), smooth=False)
    wing, deep = 12.8, 7.0  # half the width across both wings, and how broad each is (ASSUMED, from the photo)
    start = (1 - 2 * wing / 53.3) * (top + 4) - 6
    for side in (-1, 1):
        c = rect(2 * wing, 0.01, turn_deg=turn)[0 if side < 0 else 1]
        a = math.radians(turn)
        along, across = np.array([math.cos(a), math.sin(a)]) * side, np.array([-math.sin(a), math.cos(a)])
        inner = along * 1.0
        box = anticlockwise([inner - across * deep / 2, c - across * deep / 2, c + across * deep / 2, inner + across * deep / 2])
        m.skin(box, start, 203, white)
        m.flat(box, 203, white)
    base, up = ring(0), ring(feet)  # the criss-cross legs at street level
    m.block(inset(ring(feet), 5), 0, feet, (0.12, 0.13, 0.14), "glass")
    m.flat(ring(feet), feet, (0.4, 0.4, 0.38), down=True)
    n = 5 if m.near else 3
    for i in range(4):
        p, q, r, s = base[i], base[(i + 1) % 4], up[i], up[(i + 1) % 4]
        for k in range(n):
            foot, left, right = p + (q - p) * (k + 0.5) / n, r + (s - r) * k / n, r + (s - r) * (k + 1) / n
            for head in (left, right):
                m.beam((*foot, 0), (*head, feet), 1.3, white, "matte")


@landmark("fremont_181", refs=[COMMONS + "San_Francisco,_California_April_2022_Salesforce_Tower.jpg", "https://www.skyscrapercenter.com/building/181-fremont/7585"],
          near_m=900, show_m=SEEN_M)
def fremont_181(m):
    """244 m (802 ft) to the tip: a dark glass tower that narrows as it climbs, braced by pale steel on the outside
    that folds in the middle, with a slanting crown and a needle at one corner."""
    foot, centre = (40.4, 35.7), np.array((2.0, 0.0))

    def ring(z: float):
        k = 1 - 0.22 * z / 213
        return rect(foot[0] * k, foot[1] * k, centre, 45.1)
    roof, waist = 213.0, 136.0
    storeys(m, ring, 0, roof, 54, (0.20, 0.23, 0.26), (0.07, 0.11, 0.15), 0.8, ledge=0.12)
    m.flat(ring(roof), roof, GRAVEL)
    steel, w = (0.62, 0.64, 0.66), 2.1 if m.near else 2.4
    at = lambda i, z: (*inset(ring(z), -0.6)[i % 4], z)  # noqa: E731
    tips = [roof + 5, roof + 13, roof + 9, roof + 2]
    for i in range(4):
        m.beam(at(i, 0), at(i, roof), w, steel)
        m.beam(at(i, roof), (*ring(roof)[i], tips[i]), w, steel)
        m.beam((*ring(roof)[i], tips[i]), (*ring(roof)[(i + 1) % 4], tips[(i + 1) % 4]), w * 0.7, steel)
        for z in (waist, waist + 8):
            m.beam(at(i, z), at(i + 1, z), w * 0.8, steel)
        a, b = (i, i + 1) if i % 2 else (i + 1, i)  # the diagonals meet at the waist, leaning alternate ways
        m.beam(at(a, 2), at(b, waist), w, steel)
        m.beam(at(b, waist + 8), at(a, roof), w, steel)
    tip = ring(roof)[1]
    m.tube([(*tip, roof), (*tip, 244.4)], [0.8, 0.15], steel, sides=6)


@landmark("california_555", refs=[COMMONS + "555_California_Street_from_One_Montgomery,_San_Francisco.jpg", "https://www.skyscrapercenter.com/building/id/1091"],
          near_m=900, show_m=SEEN_M)
def california_555(m):
    """237 m (779 ft), the old Bank of America building: dark red-brown granite folded into bay windows, so it reads
    nearly black, with steps bitten out of its corners near the top."""
    ring = m.site.outline if m.near else simpler(m.site.outline, 2.5)
    granite, glass = (0.105, 0.062, 0.052), (0.05, 0.04, 0.035)
    rows = 52
    tall = lambda a, b: max(1, round(rows * (b - a) / 237))  # noqa: E731
    storeys(m, lambda z: ring, 0, 196, tall(0, 196), granite, glass, 0.5)
    m.flat(ring, 196, granite)
    lo, hi = ring.min(0), ring.max(0)
    for k, (z0, z1) in enumerate(((196, 218), (218, 237))):  # two smaller steps: the footprint with its ends pulled in
        mid = (lo + hi) / 2
        step = (ring - mid) * ((0.86, 0.94), (0.64, 0.86))[k] + mid
        storeys(m, lambda z, r=step: r, z0, z1, tall(z0, z1), granite, glass, 0.5)
        m.flat(step, z1, (0.12, 0.10, 0.09))


@landmark("ferry_building", refs=[COMMONS + "San_Francisco_Ferry_Building_(cropped).jpg", "https://en.wikipedia.org/wiki/San_Francisco_Ferry_Building"],
          near_m=900, show_m=SEEN_M)
def ferry_building(m):
    """The 1898 hall on the waterfront, 201 m long, with its 75 m (245 ft) clock tower."""
    ring, stone = m.site.outline if m.near else simpler(m.site.outline, 2.0), (0.50, 0.48, 0.42)
    m.walls(ring, 0, 7.5, Style("punched", wall=stone, glass=DARK_GLASS, bay=4.6, storey=7.5, win_w=0.62, win_h=0.62, sill=0.08, depth=0.7))
    m.walls(ring, 7.5, 14.5, Style("punched", wall=stone, glass=DARK_GLASS, bay=4.6, storey=7.0, win_w=0.5, win_h=0.5, sill=0.25, depth=0.5))
    m.flat(ring, 14.5, (0.22, 0.22, 0.22))
    turn = -53.7
    hall = rect(192, 16, (0, 0), turn)
    m.skin(hall, 14.5, 17.5, stone)
    ridge = [(hall[0] + hall[3]) / 2, (hall[1] + hall[2]) / 2]  # the long skylight over the nave
    for a, b, c, d in ((hall[0], hall[1], ridge[1], ridge[0]), (hall[2], hall[3], ridge[0], ridge[1])):
        m.quad("glass", [(*a, 17.5), (*b, 17.5), (*c, 21.5), (*d, 21.5)], (0.10, 0.13, 0.14))
    c = np.array((-19.0, -13.0))
    tiers = [(0, 34, 9.8), (34, 42, 9.8), (42, 52, 8.2), (52, 59, 6.6), (59, 65, 5.0), (65, 69, 3.4)]
    for z0, z1, w in tiers:
        block = rect(w, w, c, turn)
        m.block(block, z0, z1, stone)
        m.block(inset(block, -0.5), z1 - 0.8, z1, mix(stone, WHITE, 0.2), under=True)
        if z0 >= 42:  # the open arches of the belfry
            m.walls(inset(block, -0.02), z0 + 0.5, z1 - 1.2, Style("punched", wall=stone, glass=(0.03, 0.03, 0.03), bay=w / 3, storey=z1 - z0, win_w=0.6, win_h=0.75, sill=0.12, blinds=0, lamps=0, depth=0.5))
    m.loft([(ellipse(2.8, 2.8, 8, c), 69), (ellipse(1.0, 1.0, 8, c), 72)], stone)
    m.beam((*c, 72), (*c, 82), 0.2, WHITE)
    for side in range(4):  # a clock on each face, 6.7 m (22 ft) across
        a = math.radians(turn + 90 * side)
        out, over = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        for r, rgb, off in ((3.35, (0.08, 0.08, 0.08), 5.45), (3.0, (0.72, 0.70, 0.62), 5.5)):
            rim = [c + out * off + over * r * math.cos(t) for t in np.linspace(0, 2 * math.pi, 16, endpoint=False)]
            zs = [37.6 + r * math.sin(t) for t in np.linspace(0, 2 * math.pi, 16, endpoint=False)]
            mid = (*(c + out * off), 37.6)
            for i in range(16):
                j = (i + 1) % 16
                m.quad("matte", [mid, (*rim[i], zs[i]), (*rim[j], zs[j])], rgb)
        if m.near:
            for angle, length in ((60, 2.4), (150, 1.7)):
                t = math.radians(angle)
                hub = c + out * 5.56
                m.beam((*hub, 37.6), (*(hub + over * length * math.cos(t)), 37.6 + length * math.sin(t)), 0.22, (0.05, 0.05, 0.05), "matte")


SKINS = [  # wall, glass, share of glass, how common: the mix of downtown's towers, judged by eye from the photos
    ((0.55, 0.53, 0.48), DARK_GLASS, 0.45, 5), ((0.34, 0.27, 0.21), DARK_GLASS, 0.5, 3), ((0.62, 0.62, 0.60), DARK_GLASS, 0.5, 4),
    ((0.16, 0.18, 0.20), BLUE_GLASS, 0.75, 5), ((0.22, 0.27, 0.28), (0.08, 0.14, 0.15), 0.7, 3), ((0.09, 0.085, 0.08), (0.04, 0.04, 0.045), 0.6, 1)]


STEP_BACK_M = 0.3  # two mapped parts with a wall in the same plane flicker; the smaller one stands this far back


def shares_face(a: np.ndarray, b: np.ndarray, within: float = 0.2, along: float = 1.0) -> bool:
    """Whether two anticlockwise outlines have a side in the same line, facing the same way, for at least `along` metres."""
    for p0, p1 in zip(a, np.roll(a, -1, axis=0)):
        d = p1 - p0
        n = np.linalg.norm(d)
        if n < along:
            continue
        d = d / n
        for q0, q1 in zip(b, np.roll(b, -1, axis=0)):
            e = q1 - q0
            if np.linalg.norm(e) < along or np.dot(e, d) < 0.999 * np.linalg.norm(e):
                continue
            off = np.abs([d[0] * (q[1] - p0[1]) - d[1] * (q[0] - p0[0]) for q in (q0, q1)])
            lo, hi = sorted((np.dot(q0 - p0, d), np.dot(q1 - p0, d)))
            if off.max() < within and min(hi, n) - max(lo, 0.0) >= along:
                return True
    return False


@landmark("downtown_sf", refs=[COMMONS + "View_from_Salesforce_Tower_2.jpg", COMMONS + "San_Francisco_skyline_viewed_from_the_port_of_Oakland.JPG"],
          near_m=1200, show_m=SEEN_M)
def downtown_sf(m):
    """Every other building over 62 m downtown, on its own outline at its own mapped height. Colours are a mix that
    suits the district, picked by chance (ASSUMED): these stand behind the named towers."""
    rings = [anticlockwise(simpler(p["outline"], 4.0 if m.near else 7.0)) for p in m.site.parts]
    for i, j in ((i, j) for i in range(len(rings)) for j in range(i)):
        if shares_face(rings[i], rings[j]):  # the smaller part steps back, out of the bigger one's wall
            k = i if (m.site.parts[i]["height"], len(rings[i])) <= (m.site.parts[j]["height"], len(rings[j])) else j
            rings[k] = inset(rings[k], STEP_BACK_M)
    for p, ring in zip(m.site.parts, rings):
        wall, glass, share, _ = m.rng.choices(SKINS, [s[3] for s in SKINS])[0]
        z0 = p["ground"] - m.site.ground
        top, cap = z0 + p["height"], 0.0
        if m.near and p["height"] > 90:
            cap = 6.0  # a set-back plant storey
        body = top - cap
        if m.near:
            rows = max(3, round(p["height"] / 16))
            for k in range(rows):
                a, b = z0 + (body - z0) * k / rows, z0 + (body - z0) * (k + 1) / rows
                m.skin(ring, a, a + (b - a) * (1 - share), wall)
                m.skin(ring, a + (b - a) * (1 - share), b, tuple(c * m.rng.uniform(0.8, 1.2) for c in glass), "glass")
        else:
            m.skin(ring, z0, body, mix(wall, mix(glass, (0.3, 0.36, 0.42), 0.25), share))
        m.flat(ring, body, GRAVEL)
        if cap:
            core = (ring - ring.mean(0)) * 0.6 + ring.mean(0)
            m.skin(core, body, top, mix(wall, (0, 0, 0), 0.25))
            m.flat(core, top, GRAVEL)


@landmark("sutro_tower", refs=[COMMONS + "Sutro_Tower_in_2012.jpg", "https://en.wikipedia.org/wiki/Sutro_Tower", "https://www.sutrotower.com/about"], near_m=1500, show_m=SEEN_M)
def sutro_tower(m):
    """297.8 m (977 ft). Three legs 45.7 m apart at the ground, 18.3 m at the waist and 30.5 m at the top platform
    (Wikipedia). The platform heights are read off the photo; the top one, 229 m (751 ft), is published."""
    levels = [0, 47, 108, 163, 195, 229]
    spread = np.interp(levels, [0, 163, 229], [45.7, 18.3, 30.5]) / math.sqrt(3)  # from the middle to a leg
    red, pale = (0.42, 0.075, 0.035), (0.70, 0.69, 0.66)
    leg = lambda k, z: np.array([np.interp(z, levels, spread) * math.cos(math.radians(90 + 120 * k)), np.interp(z, levels, spread) * math.sin(math.radians(90 + 120 * k)), z])  # noqa: E731
    bands = np.linspace(0, 229, 8)  # aviation paint: seven bands, red at both ends
    thick = 2.4 if m.near else 3.0
    for k in range(3):
        for i, (a, b) in enumerate(zip(bands, bands[1:])):
            cuts = [a, *[v for v in levels if a < v < b], b]
            for u, v in zip(cuts, cuts[1:]):
                m.beam(leg(k, u), leg(k, v), thick, pale if i % 2 else red, "matte")
        mast = leg(k, 229)
        reach = (297.8, 290.0, 283.0)[k]
        steps = np.linspace(229, reach, 6)
        for i, (a, b) in enumerate(zip(steps, steps[1:])):
            m.tube([(*mast[:2], a), (*mast[:2], b)], 1.1 - 0.16 * i if m.near else 1.3 - 0.14 * i, pale if i % 2 else red, "matte", sides=8 if m.near else 4)
        for z in levels[1:]:
            p, q = leg(k, z), leg((k + 1) % 3, z)
            m.beam(p, q, 2.2, red, "matte", h=3.6)
            if m.near:
                m.beam(p + (0, 0, 2.9), q + (0, 0, 2.9), 0.15, pale)
        if m.near:
            for a, b in zip(levels, levels[1:]):  # crossed cables between the platforms
                for p, q in ((leg(k, a), leg((k + 1) % 3, b)), (leg((k + 1) % 3, a), leg(k, b))):
                    m.beam(p, q, 0.16, (0.25, 0.25, 0.25))
            for j in range(3):  # whips and guy lines on top
                a = math.radians(120 * j + 40 * k)
                m.beam((mast[0] + 2.4 * math.cos(a), mast[1] + 2.4 * math.sin(a), 229), (mast[0] + 2.4 * math.cos(a), mast[1] + 2.4 * math.sin(a), 244), 0.3, pale)
    far_out = np.array([leg(k, 229)[:2] for k in range(3)])
    m.block(inset(anticlockwise(far_out), -4.0), 230, 232, red, under=True)
    if m.near:
        m.block(rect(60, 34, (0, 0), 20), 0, 7, CONCRETE, top_rgb=GRAVEL)  # the transmitter building (ASSUMED size)
