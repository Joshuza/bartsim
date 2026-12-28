"""More of the west side's landmarks, built by landmarks_west.py: the rest of SFO, Millbrae, the South San
Francisco hillside sign, Colma's garage, Parkmerced, and Balboa Park with City College above it.

Outlines and heights are from data/landmarks/sites_west.json. Where no clear photo was at hand the colours and the
window patterns are ASSUMED, and each function says so.
"""
from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from landmark_faces import Wall, sides
from landmark_kit import DARK_GLASS, GRAVEL, STEEL, Model, Style, ellipse, inset, landmark, mix, rect, simpler

COMMONS = "https://commons.wikimedia.org/wiki/File:"
AIRPORT_WHITE, BRICK = (0.64, 0.65, 0.65), (0.22, 0.075, 0.045)


def part(m: Model, osm: str) -> dict:
    """One building of a group, by its OpenStreetMap id, with the heights of its foot, roof and highest point here."""
    p = next(p for p in m.site.parts if p["osm"] == osm)
    lidar = p["lidar"]
    foot = p["ground"] - m.site.ground
    roof = m.site.up(lidar["roof"]) if lidar else foot + p["height"]
    return {**p, "foot": foot, "roof": roof, "top": m.site.up(lidar["top"]) if lidar else roof}


def topped(m: Model, ring, z: float, rgb, plant: int = 4, rail: float = 1.0) -> None:
    """A flat roof with a low wall round it and some plant on it."""
    m.parapet(ring, z, rail, rgb, 0.35)
    m.flat(inset(ring, 0.35) if m.near else ring, z, GRAVEL)
    if m.near and plant:
        m.roof_plant(inset(ring, 1.5), z, plant, 2.6)


# ------------------------------------------------------------------ SFO and Millbrae

@landmark("sfo_terminals", refs=[COMMONS + "San_Francisco_International_Airport_aerial_view,_Sept._2026_-_01.jpg", COMMONS + "Lufthansa_Airbus_A380-841_D-AIMJ_(16240789733).jpg"],
          near_m=600, show_m=6000)
def sfo_terminals(m):
    """The ring of low white terminals with their long boarding piers, and the round garage in the middle."""
    heights = {"r2920181": (18.0, "deck"), "w60500080": (18.0, "bands")}
    for p in m.site.parts:
        info = part(m, p["osm"])
        top, kind = heights.get(p["osm"], (info["roof"], "bands"))
        ring = simpler(p["outline"], 1.6 if m.near else 4.0)
        if kind == "deck":
            m.walls(ring, 0, top, Style("deck", wall=(0.5, 0.5, 0.48), bay=10, storey=3.6, far_storeys=1), holes=p["holes"] if m.near else [simpler(h, 2.0) for h in p["holes"]])  # courtyards far off too
        else:
            white = Style("bands", wall=AIRPORT_WHITE, glass=(0.05, 0.07, 0.08), bay=7.0, storey=top / 2, win_h=0.36, sill=0.42, depth=0.4, fin=0.0, blinds=0.0, lamps=0.02)
            m.walls(ring, 0, top, white)
        m.flat(ring, top, (0.50, 0.50, 0.49), holes=[simpler(h, 1.5) for h in p["holes"]] if kind == "deck" else ())
        if m.near:
            m.roof_plant(ring, top, 14, 3.5)


@landmark("millbrae_gateway", refs=["https://sfyimby.com/2023/04/gateway-at-millbrae-officially-opens-in-san-mateo-county.html"], near_m=700, show_m=4000)
def millbrae_gateway(m):
    """The 2023 blocks beside Millbrae station: a glass office building, flats in white and dark grey, and the
    Residence Inn with its terracotta and white fronts. Colours are from the developer's pictures, heights the lidar's.
    Which wall of the flats is dark and which white is ASSUMED."""
    white, slate, terracotta = (0.62, 0.61, 0.58), (0.10, 0.105, 0.115), (0.36, 0.13, 0.05)
    homes = Style("punched", wall=white, glass=(0.06, 0.09, 0.11), bay=3.9, storey=3.3, win_w=0.56, win_h=0.58, sill=0.22, depth=0.22, blinds=0.22)
    offices = Style("curtain", glass=(0.06, 0.10, 0.12), frame=(0.5, 0.5, 0.49), bay=1.9, storey=4.9, fin=0.2, fin_every=3, blinds=0.1)
    for osm, look, second, top in (("w1041758862", offices, None, 24.7), ("w1041758863", homes, slate, 26.5), ("w1041758861", homes, terracotta, 18.4)):
        p = part(m, osm)
        ring, foot = simpler(p["outline"], 1.2 if m.near else 4.0), p["foot"]
        m.walls(ring, foot, foot + 5, Style("curtain", glass=DARK_GLASS, frame=slate, bay=3.4, storey=5.0, fin=0.15, lamps=0.12))
        stretch = 0
        for a, b in zip(ring, np.roll(ring, -1, axis=0)):
            cuts = np.linspace(0, 1, max(1, round(math.dist(a, b) / 15)) + 1 if second else 2)
            for s, t in zip(cuts, cuts[1:]):  # the fronts change colour every 15 m or so
                m.wall(a + (b - a) * s, a + (b - a) * t, foot + 5, top, replace(look, wall=second) if second and stretch % 2 else look)
                stretch += 1
        topped(m, ring, top, white, 8)


# ------------------------------------------------------------------ South San Francisco and Colma

@landmark("sign_hill", refs=[COMMONS + "Lufthansa_Airbus_A380-841_D-AIMJ_(16240789733).jpg", "https://en.wikipedia.org/wiki/South_San_Francisco_hillside_sign",
                             "https://noehill.com/sanmateo/nat1996000761.asp"], near_m=1500, show_m=9000, hide=False)
def sign_hill(m):
    """SOUTH SAN FRANCISCO THE INDUSTRIAL CITY in white concrete on the hill since 1929. The letters are 60 ft tall and
    the three lines 166, 484 and 628 ft long (the National Register listing). They lie on the hill as the sim draws it."""
    steps, drawn = np.array(m.site.raw["slope"]["steps"]), np.array(m.site.raw["slope"]["z"])

    def ground(x: float, y: float) -> float:
        i = int(np.clip((x - steps[0]) // 10, 0, len(steps) - 2))
        j = int(np.clip((y - steps[0]) // 10, 0, len(steps) - 2))
        u, v = (x - steps[i]) / 10, (y - steps[j]) / 10
        return (drawn[j, i] * (1 - u) + drawn[j, i + 1] * u) * (1 - v) + (drawn[j + 1, i] * (1 - u) + drawn[j + 1, i + 1] * u) * v - m.site.ground
    tall = 18.3
    tilt = math.atan2(ground(0, 60) - ground(0, -60), 120)
    for text, width, up in (("SOUTH", 50.6, 27.0), ("SAN FRANCISCO", 147.5, 0.0), ("THE INDUSTRIAL CITY", 191.4, -27.0)):
        m.sign(text, (0, 0, up), -90, tall, (0.74, 0.74, 0.72), width=width, thick=0.0)
    laid = []
    for corners, rgb, _ in m.faces.pop("matte"):  # tip the upright letters back on to the slope
        flat = []
        for x, _, up in corners:
            y = up * math.cos(tilt)
            flat.append((x, y, ground(x, y) + 1.6))
        laid.append((np.array(flat), rgb, [(0.0, 0.0, 1.0)] * len(flat)))
    m.faces["matte"] = laid


@landmark("colma_garage", refs=["the cab film by Colma station", COMMONS + "Colma_station_facing_north,_March_2018.JPG",
                                 COMMONS + "Platform_3_of_Colma_station_20260813.jpg",
                                 COMMONS + "Colma_station_from_the_northwest,_July_2023.jpg"], near_m=700, show_m=4000)
def colma_garage(m):
    """The long garage over Colma station: six decks to 20.5 m, and on its station side one tall stair and lift tower.
    The photos show the tower's lower storeys in dark red block, teal glass in a grid above them, and a wide flat
    teal cap whose edges flare up. Lidar (red_south/lidar_s-5000, 0.5 m): the tower at (16, 10) turned with the garage,
    its cap about 10 m across at 29 to 31.4 m; three more roofs about 12 m square to 25.5 m; and lamp posts to 31 m on the
    top deck, one cell wide, which the first model took for towers. The photo from the northwest shows one of the three
    roofs: a slab of concrete that flares outward, on four pinkish posts over a stair. The other two are ASSUMED alike."""
    ring, top, pale = simpler(m.site.outline, 1.5), 20.5, (0.47, 0.47, 0.45)
    turn = 42.5  # the garage's sides
    for p, q in sides(ring):
        if m.near:
            _banded_deck(Wall(m, p, q), top, 6, pale)
        else:
            m.wall(p, q, 0, top, Style("deck", wall=pale, storey=top / 6))
    topped(m, ring, top, pale, 0)
    teal, block = (0.06, 0.21, 0.20), (0.20, 0.085, 0.06)  # its foot stands on the ground beside the garage (lidar 0 to 7 m east of it)
    shaft, glass_from, cap_low, cap_top = rect(8.0, 8.0, (16.0, 10.0), turn), 24.0, 29.2, 30.6
    glass = Style("curtain", glass=(0.05, 0.17, 0.165), frame=(0.20, 0.27, 0.27), bay=1.35, storey=1.7, fin=0.06, blinds=0.1, lamps=0.0)
    m.walls(shaft, 0, glass_from, Style("punched", wall=block, bay=2.7, storey=3.4, win_w=0.25, win_h=0.3, blinds=0, lamps=0), skip=(1,))
    m.walls(shaft, 0, glass_from, glass, skip=(0, 2, 3))  # the side toward the station is glass all the way down
    m.walls(shaft, glass_from, cap_low, glass)
    under, over = rect(9.6, 9.6, (16.0, 10.0), turn), rect(11.0, 11.0, (16.0, 10.0), turn)
    m.flat(under, cap_low, teal, "metal", down=True)
    m.skin(under, cap_low, cap_top, teal, "metal", top=over)  # the cap's edges lean out as they rise
    m.flat(over, cap_top, teal, "metal")
    m.block(rect(4.5, 4.5, (16.0, 10.0), turn), cap_top, 31.4, teal, "metal")  # the lift's machine room
    for x, y in ((-15.7, -8.8), (77.1, -56.9), (-49.0, 82.1)):
        slab, edge = rect(7.6, 7.6, (x, y), turn), rect(11.5, 11.5, (x, y), turn)
        m.flat(slab, 24.2, mix(pale, (0, 0, 0), 0.15), down=True)
        m.skin(slab, 24.2, 25.5, pale, top=edge)
        m.flat(edge, 25.5, pale)
        for post in rect(6.0, 6.0, (x, y), turn) if m.near else ():
            m.block(rect(0.9, 0.9, post, turn), top, 24.2, PINK_POST)
    if m.near:
        for x, y in ((-62.2, 71.5), (-48.2, 53.0), (-30.2, 33.5), (28.3, -29.0), (47.3, -50.0), (64.3, -70.0)):  # the lamp posts
            m.beam((x, y, top), (x, y, 30.8), 0.18, STEEL)


PINK_POST = (0.31, 0.19, 0.17)  # the garage's columns


def _banded_deck(w: Wall, top: float, rows: int, pale) -> None:
    """One side of a parking garage in long pale bands two thirds of a storey deep. In the dark gaps between them stand
    pinkish columns a little behind the front. The bands have a joint at each column and a groove near the top."""
    m, step, deep, night = w.m, top / rows, 3.0, (0.02, 0.02, 0.022)
    low, high, dark = 1.45, 2.55, mix(pale, (0, 0, 0), 0.45)  # the gap, up from each floor
    bays = max(1, round(w.length / 8.5))
    below, bands = -1.0, []
    a, b, c, d = w.at(0), w.at(w.length), w.at(w.length, -deep), w.at(0, -deep)
    for r in range(rows):
        z0, z1 = r * step + low, r * step + high
        bands.append((below, z0))
        m.quad("matte", [(*a, z0), (*b, z0), (*c, z0), (*d, z0)], mix(pale, night, 0.55))
        m.quad("matte", [(*d, z1), (*c, z1), (*b, z1), (*a, z1)], mix(pale, night, 0.75))
        m.panel(d, c, z0, z1, night)
        m.panel(a, d, z0, z1, night)  # its two ends, or you would see through the corner
        m.panel(c, b, z0, z1, night)
        below = z1
    bands.append((below, top + 0.02))
    for z0, z1 in bands:
        w.patch(0, w.length, z0, z1, pale)
        w.patch(0, w.length, z1 - 0.42, z1 - 0.37, dark, out=0.015)
        for k in range(1, bays):
            u = w.length * k / bays
            w.patch(u - 0.025, u + 0.025, z0, z1, dark, out=0.015)
    for k in range(bays + 1):
        u = min(max(w.length * k / bays, 0.45), w.length - 0.45)
        w.patch(u - 0.32, u + 0.32, 0, top, PINK_POST, out=-0.3)


# ------------------------------------------------------------------ Parkmerced, Balboa Park and City College

@landmark("parkmerced", refs=["https://en.wikipedia.org/wiki/Parkmerced,_San_Francisco"], near_m=900, show_m=5000)
def parkmerced(m):
    """The thirteen-storey cross-shaped towers west of Daly City, plain and pale with rows of square windows."""
    for p in m.site.parts:
        foot = p["ground"] - m.site.ground
        top = part(m, p["osm"])["roof"] if p["lidar"] else foot + p["height"]
        ring, wall = simpler(p["outline"], 1.0 if m.near else 2.5), (0.56, 0.52, 0.44)
        m.walls(ring, foot - 4, top, Style("punched", wall=wall, glass=DARK_GLASS, bay=4.2, storey=2.85, win_w=0.5, win_h=0.48, depth=0.15, blinds=0.3, lamps=0.02, far_storeys=2) if not m.near
                else Style("bands", wall=wall, glass=DARK_GLASS, bay=4.2, storey=2.85, win_h=0.45, sill=0.3, depth=0.15, fin=0.3, blinds=0.3, lamps=0.02))
        m.flat(ring, top, GRAVEL)
        m.block(rect(9, 9, ring.mean(0)), top, top + 5, wall, top_rgb=GRAVEL)


@landmark("geneva_car_barn", refs=["https://mithun.com/project/balboa-park-upper-yard/", "https://en.wikipedia.org/wiki/Geneva_Car_Barn_and_Powerhouse"], near_m=700, show_m=2500)
def geneva_car_barn(m):
    """The 1901 streetcar office and powerhouse at Geneva and San Jose avenues: two storeys of red brick between brick
    piers under a low, pale metal roof with deep eaves, and the lower powerhouse behind with a dark gabled roof."""
    ring = m.site.outline
    office, power = ring[:14], ring[[13, 14, 15, 16, 0]]
    brick = Style("punched", wall=BRICK, glass=(0.10, 0.13, 0.17), frame=(0.07, 0.10, 0.12), bay=3.6, storey=5.6, win_w=0.5, win_h=0.5, sill=0.24, depth=0.35, blinds=0.2, lamps=0)
    m.walls(office, 0, 11.2, brick)
    m.walls(power, 0, 8.6, replace(brick, bay=6.5, storey=8.6, win_w=0.2, win_h=0.3, sill=0.4))
    m.flat(office, 11.1, GRAVEL)
    if m.near:
        p, q = ring[0], ring[1]  # the piers on the street side
        for k in range(10):
            c = p + (q - p) * (k + 0.5 * (k == 0)) / 9.5
            m.box((*c, 0), (0.7, 0.7, 10.6), (0.20, 0.07, 0.042), turn_deg=56)
    pale, dark = (0.46, 0.46, 0.45), (0.13, 0.135, 0.14)
    for start, end, half, eaves, peak, hip, rgb in ((ring[[0, 13]].mean(0), ring[[1, 8]].mean(0), 9.6, 11.2, 16.2, 0.8, pale),
                                                    (ring[[14, 15]].mean(0), ring[[0, 13]].mean(0), 6.0, 8.6, 13.0, 0.0, dark)):
        d = (end - start) / np.linalg.norm(end - start)
        n = np.array([d[1], -d[0]]) * half
        start, end = start - d * 0.9, end + d * (3.2 if hip else 0)
        foot = [start + n, end + n, end - n, start - n]
        ridge = [start + d * half * hip, end - d * half * hip]
        z, ends = eaves, rgb if hip else BRICK
        m.flat(foot, z - 0.05, (0.12, 0.10, 0.08), down=True)
        m.quad("matte", [(*foot[0], z), (*foot[1], z), (*ridge[1], peak), (*ridge[0], peak)], rgb)
        m.quad("matte", [(*foot[2], z), (*foot[3], z), (*ridge[0], peak), (*ridge[1], peak)], rgb)
        m.quad("matte", [(*foot[1], z), (*foot[2], z), (*ridge[1], peak)], ends)
        m.quad("matte", [(*foot[3], z), (*foot[0], z), (*ridge[0], peak)], ends)


def between(ring, a, b, s: float, t: float) -> np.ndarray:
    """The part of an outline that lies from share s to share t of the way along the line from a to b."""
    a, d = np.asarray(a, float), np.asarray(b, float) - np.asarray(a, float)
    ring = [np.asarray(p, float) for p in ring]
    for edge, keep in ((s, 1), (t, -1)):
        side = [keep * (float((p - a) @ d / (d @ d)) - edge) for p in ring]
        out = []
        for p, q, u, v in zip(ring, ring[1:] + ring[:1], side, side[1:] + side[:1]):
            if u >= 0:
                out.append(p)
            if u * v < 0:
                out.append(p + (q - p) * u / (u - v))
        ring = out
    return np.array(ring)


@landmark("kapuso", refs=["https://mithun.com/project/balboa-park-upper-yard/", "https://www.e-architect.com/sanfrancisco/kapuso-at-the-upper-yard"], near_m=700, show_m=2500)
def kapuso(m):
    """The 2023 flats beside Balboa Park station (Mithun): pale grey boxes with tall narrow windows on a dark base,
    a dark gap with the stairs between the long south part and the taller north one, and a few yellow panels.
    Where the parts begin along the street was read off the architect's photo; their heights are the lidar's."""
    ring, pale, dark, yellow = m.site.outline, (0.56, 0.555, 0.54), (0.065, 0.07, 0.085), (0.62, 0.34, 0.02)
    a, b = np.array((-31.3, -71.6)), np.array((38.5, 37.1))  # the San Jose Avenue side
    flats = Style("punched", wall=pale, glass=(0.05, 0.09, 0.10), frame=dark, bay=2.7, storey=3.15, win_w=0.42, win_h=0.8, sill=0.1, depth=0.25, blinds=0.15)
    base = Style("curtain", glass=DARK_GLASS, frame=dark, bay=3.0, storey=5.0, fin=0.12, lamps=0.06)
    for s, t, top, foot in ((-0.2, 0.13, 17.6, 4.8), (0.13, 0.66, 25.7, 4.8), (0.66, 0.73, 30.4, 0.0), (0.73, 1.3, 28.9, 7.6)):
        block = between(ring, a, b, s, t)
        if foot:
            m.walls(block, 0, foot, base)
            m.walls(block, foot, top, flats)
        else:
            m.skin(block, 0, top, dark)
        topped(m, block, top, pale if foot else dark, 2 if foot else 0, rail=0.9)
    if m.near:
        for share, storey in ((0.02, 3), (0.02, 1), (0.07, 3), (0.17, 3), (0.28, 3), (0.39, 3)):
            z = 4.8 + 3.2 * storey
            m.panel(a + (b - a) * share, a + (b - a) * (share + 0.012), z + 0.3, z + 2.9, yellow, out=0.06)


@landmark("city_college", refs=["https://www.ccsf.edu/sites/default/files/2023/document/fmp-03182019-1.pdf", COMMONS + "CCSF_STEAM.jpg", COMMONS + "CCSF_Ocean_Avenue_Campus.jpg"],
          near_m=900, show_m=3500)
def city_college(m):
    """City College on its hill over the freeway: cream Science Hall on the top (1940, Timothy Pflueger) with its
    copper-brown dome, Cloud Hall's long curve in brick and glass stripes below it, Batmale Hall in tan concrete, the
    library with its green glass hall, and the STEAM building in white ribbed panels. The size of the dome and the
    spot of the library's glass hall are ASSUMED."""
    cream, tan, brown = (0.52, 0.42, 0.29), (0.46, 0.37, 0.25), (0.10, 0.045, 0.035)
    looks = {"r16916462": Style("punched", wall=cream, glass=DARK_GLASS, frame=brown, bay=4.2, storey=4.4, win_w=0.6, win_h=0.5, sill=0.26, depth=0.4, blinds=0.1),
             "w159024966": Style("bands", wall=(0.25, 0.14, 0.11), glass=(0.13, 0.17, 0.21), frame=(0.5, 0.5, 0.48), bay=1.6, storey=4.2, win_h=0.55, sill=0.25, depth=0.2, fin=0.08),
             "w290533616": Style("punched", wall=tan, glass=(0.04, 0.045, 0.045), bay=9.0, storey=3.9, win_w=0.72, win_h=0.5, sill=0.25, depth=0.9, blinds=0.05),
             "w159149977": Style("punched", wall=(0.54, 0.56, 0.54), glass=DARK_GLASS, bay=5.0, storey=4.5, win_w=0.3, win_h=0.36, sill=0.32, depth=0.25, blinds=0.1),
             "w1286397368": Style("punched", wall=(0.62, 0.62, 0.60), glass=(0.05, 0.10, 0.14), bay=3.2, storey=6.0, win_w=0.34, win_h=0.72, sill=0.14, depth=0.2, blinds=0.05, lamps=0.0)}
    for osm, look in looks.items():
        p = part(m, osm)
        ring = simpler(p["outline"], 0.8 if m.near else 3.0)
        top = p["roof"] if osm != "w290533616" else p["top"] - 1.5
        m.walls(ring, p["foot"] - 5, top, look)  # the hill falls away under them
        topped(m, ring, top, look.wall, 3)
        x, y = ring.mean(0)
        if osm == "r16916462":  # Science Hall's raised middle and its dome
            m.block(rect(0.4 * np.ptp(ring[:, 0]), 14, (x, y)), top, p["top"], cream, top_rgb=GRAVEL)
            steps = np.linspace(0, math.pi / 2 - 0.08, 7 if m.near else 4)
            m.loft([(ellipse(11 * math.cos(q), 11 * math.cos(q), 20, (x, y)), p["top"] + 4.6 * math.sin(q)) for q in steps], (0.26, 0.15, 0.11))
        if osm == "w159149977":
            hall = rect(17, 17, (x, y), 45)
            m.walls(hall, top, p["top"], Style("curtain", glass=(0.08, 0.24, 0.20), frame=(0.35, 0.45, 0.42), bay=1.6, storey=2.2, fin=0.1, blinds=0, lamps=0))
            m.flat(hall, p["top"], (0.30, 0.36, 0.34))
