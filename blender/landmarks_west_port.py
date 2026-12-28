"""The Port of Oakland's container yards and sheds beside the track between the Tube and West Oakland.

pipeline/port_yards.py found each container from the lidar and the aerial, and pipeline/port_sites.py sorted them into
yards and measured the sheds (data/landmarks/sites_port.json); pipeline/port_ground.py put each one on the drawn ground, which is
painted as worn asphalt under the yards. The cranes on the quays are in landmarks_east.py.

A 40 ft container is 12.19 m long and 2.44 m wide, and a tall one 2.9 m high (ISO 668); port_yards.py counts tiers of 2.75 m,
between that and the 2.59 m of a low one. The aerial shows only the top tier's paint, so the paints below it are ASSUMED,
drawn from the same mix. So are the heights of chassis and wagons.

  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
      --python blender/landmarks_west_port.py -- [--to FOLDER] [--shots FOLDER] [port_yard_01 ...]
Without --to it writes to assets/landmarks, as every landmark does.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landmark_kit as kit  # noqa: E402
from landmark_kit import landmark, mix  # noqa: E402

WIDE, TIER = 2.44, 2.75
DECK = {"": 0.0, "chassis": 1.25, "wagon": 0.55}  # how high a container's floor is: on the ground, behind a truck, in a well wagon
STEEL, TYRE, DOORS, HUB = (0.05, 0.05, 0.055), (0.02, 0.02, 0.02), (0.75, 0.75, 0.75), (0.065, 0.06, 0.055)
AXLES_AT, LEGS_AT = (1.2, 2.2), 3.3  # a trailer's two axles from its door end, so close that the tyres touch and no paving shows between, and its legs from the other. ASSUMED, by eye from the aerial
NECK_M = 2.6  # its frame is thin over the tractor, inside the box's floor, and deep from here back. ASSUMED
WHEEL_R, AXLE_HALF = 0.5, 1.19  # a tyre 1 m across, its outer side just inside the box's
def linear(hex_rgb: str) -> tuple:
    """An sRGB colour as written in paint charts, in the linear light the vertex colours hold."""
    c = [int(hex_rgb[k:k + 2], 16) / 255 for k in (0, 2, 4)]
    return tuple(round(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4, 4) for v in c)


# What port_yards.py reads off the aerial, as the shades that stand behind each name in a West Coast yard: the big
# lines' and lessors' liveries (no marks), judged by eye from the Port of Oakland photos on Wikimedia Commons
# (data/reference/frames/web/port_oakland/sources.json). The first shade of each is the most common.
PAINTS = {"rust": ["8a3b22", "9a4a2c", "7c3a26"], "maroon": ["6a2124", "5a1f22", "74302a"], "orange": ["d0611f", "c4541c", "b8682e"],
          "yellow": ["c9a23a", "d4b04c"], "green": ["1f5e3a", "2a6b45", "3d5b3a"], "teal": ["2f8fb0", "3f9cc2", "2a7d8c"],
          "blue": ["1f4f8f", "254a7a", "2f6ea8", "3a7fbf"], "navy": ["1c2a4a", "23304f", "26283a"], "grey": ["8a8d8f", "6f7477", "9a9890"],
          "white": ["d6d6d0", "c8c9c4", "e0ddd2"]}
PAINTS = {name: [linear(h) for h in shades] for name, shades in PAINTS.items()}
BLACK = (0.0, 0.0, 0.0)
GALVANISED, PYLON_M, ARM = (0.30, 0.31, 0.32), 45.0, np.array([4.5, 5.5])  # arms across the wires, which run southeast
BAR_AT = (-0.85, -0.35, 0.35, 0.85)  # the four locking bars across a door end, metres from its middle
LOGO_SHARE = 0.55  # the share of boxes near the track that carry their line's name on their sides
MARKS = ("d8d8d2", "f2f0e8", "1c2a4a", "c9a23a")  # the paint of a name: white, cream, navy, gold (invented liveries)
BUNDLE = 6  # the far model draws up to this many neighbours as one box
FAR_BOXES = 255  # and at most this many boxes


def box(m, at, turn: float, u0: float, u1: float, v: float, z0: float, z1: float, rgb, roof=None, ends=None, shut=(False, False), mat: str = "matte") -> None:
    """A box lying along `turn` (degrees), from u0 to u1 along and v to each side, without its underside. shut leaves out
    its right and its left side."""
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    ring = [(at[0] + u * c - w * s, at[1] + u * s + w * c) for u, w in ((u0, -v), (u1, -v), (u1, v), (u0, v))]
    for k in range(4):
        if k % 2 == 0 and shut[k // 2]:
            continue
        m.panel(ring[k], ring[(k + 1) % 4], z0, z1, (ends or rgb) if k % 2 else rgb, mat)
    m.quad(mat, [(*p, z1) for p in ring], roof or rgb)


def covered(units: list) -> list[tuple[int, int]]:
    """For each stack, how many tiers of its right and of its left side stand against a neighbour, where nobody sees them."""
    at, turn = np.array([u[:2] for u in units]), np.radians([u[3] for u in units])
    tiers = np.array([u[5] if not u[6] else 0 for u in units])
    out = []
    for k, (p, a) in enumerate(zip(at, turn)):
        along, across = (at - p) @ (np.cos(a), np.sin(a)), (at - p) @ (-np.sin(a), np.cos(a))
        beside = (np.abs(along) < 0.5) & (np.abs(np.sin(turn - a)) < 0.03) & (np.abs(across) < 2.9)
        out.append(tuple(min(int(tiers[beside & (across * side > 1)].max(initial=0)), units[k][5]) for side in (-1, 1)))
    return out


def shade(m, name: str) -> tuple:
    """One container's paint: a shade of the name, a little faded by sun and dust, no two alike."""
    rgb = PAINTS[name][m.rng.randrange(len(PAINTS[name]))]
    return mix(rgb, (0.3, 0.28, 0.25), 0.03 + 0.15 * m.rng.random())


def container(m, unit: list, hidden: tuple[int, int]) -> None:
    """One stack of containers, with the chassis or the wagon under it. hidden: from covered()."""
    x, y, ground, turn, long, tiers, carrier, paint, close = unit
    at, z = np.array([x, y]) - m.site.at, m.site.up(ground)
    half, floor = long / 2, z + DECK[carrier]
    if carrier:
        box(m, at, turn, NECK_M - half if carrier == "chassis" else -half, half, 0.5 if carrier == "chassis" else 1.35, floor - 0.35, floor, STEEL)
        if carrier == "chassis" and close:
            stands = [m.site.up(g) for g in FEET[f"{x} {y}"]]  # the box is level, so on a slope each has its own
            legs(m, at, turn, LEGS_AT - half, stands[:2], floor)
            for i, u in enumerate(AXLES_AT):
                wheels(m, at, turn, half - u, stands[2 + 2 * i:][:2], last=i == 0)
        elif carrier == "chassis":
            wheels_from_afar(m, at, turn, half, z)
        else:
            for u in (-half + 1.5, half - 1.5):  # a wagon's
                box(m, at, turn, u - 1.1, u + 1.1, 1.2, z, min(z + 1.0, floor - 0.1), TYRE)  # not up into the box: its side is 2 cm off theirs
    for k in range(tiers):
        rgb = shade(m, paint if k == tiers - 1 else str(m.rng.choice(list(PAINTS))))
        low = floor + k * TIER
        shut = k < hidden[0], k < hidden[1]
        box(m, at, turn, -half, half, WIDE / 2, low, low + TIER - 0.06, rgb, mix(rgb, (0.3, 0.3, 0.29), 0.25), mix(rgb, BLACK, 0.12), shut, "container")
        if close:
            doors(m, at, turn, half, low, mix(rgb, BLACK, 0.45))
            if long > 9 and m.rng.random() < LOGO_SHARE:
                logo(m, at, turn, half, low, rgb, shut)


def wheels(m, at, turn: float, u: float, stands: list, last: bool) -> None:
    """One axle's tyres, u along the trailer: at each side an eight-cornered face with a pale hub, and on the last
    axle, which hides the other's, the tread toward the doors and above. stands: the ground under the left and the right."""
    d = np.array([math.cos(math.radians(turn)), math.sin(math.radians(turn))])
    n = np.array([-d[1], d[0]])
    out = WHEEL_R / math.cos(math.radians(22.5))  # to the corners: the flats stand on the ground and against the next tyre
    ring = [(out * math.cos(a), WHEEL_R + out * math.sin(a)) for a in np.radians(np.arange(22.5, 360, 45))]
    for side, z in zip((1, -1), stands):
        rim = lambda s, out, r=1.0: [(*(at + d * (u - side * r * a) + n * side * (AXLE_HALF - out)), z + WHEEL_R + r * (h - WHEEL_R)) for a, h in s]  # noqa: E731
        face = rim(ring, 0.0)
        m.quad("matte", face, TYRE)
        hub = [(WHEEL_R * math.cos(a), WHEEL_R * (1 + math.sin(a))) for a in np.radians(np.arange(0, 360, 60))]
        m.quad("matte", rim(hub, -0.02, 0.42), HUB)
        back = rim(ring, 0.55)
        for a, b in () if not last else ((2, 3), (3, 4)) if side > 0 else ((7, 0), (0, 1)):  # as seen from behind the trailer
            m.quad("matte", [face[b], face[a], back[a], back[b]], TYRE)


def wheels_from_afar(m, at, turn: float, half: float, z: float) -> None:
    """The tyres of a trailer away from the track, on the sides the train sees: two six-cornered faces, and across them the
    row of tyres as it looks from the trailer's end."""
    d = np.array([math.cos(math.radians(turn)), math.sin(math.radians(turn))])
    n, to_line = np.array([-d[1], d[0]]), LINE_XY - m.site.at - at
    to_line = to_line[np.argmin((to_line ** 2).sum(1))]
    side, end = (1 if to_line @ v > 0 else -1 for v in (n, d))
    out = WHEEL_R / math.cos(math.radians(30))  # as in wheels()
    for u in AXLES_AT:
        ring = [(half - u - side * out * math.cos(a), z + WHEEL_R + out * math.sin(a)) for a in np.radians(np.arange(30, 390, 60))]
        m.quad("matte", [(*(at + d * along + n * side * AXLE_HALF), up) for along, up in ring], TYRE)
    middle = at + d * (half - sum(AXLES_AT) / 2)
    m.panel(*(middle - n * end * w for w in (AXLE_HALF, -AXLE_HALF)), z, z + 2 * WHEEL_R, TYRE)


def legs(m, at, turn: float, u: float, stands: list, floor: float) -> None:
    """The two legs a trailer stands on without its truck: the faces they show to the side and to the front."""
    d = np.array([math.cos(math.radians(turn)), math.sin(math.radians(turn))])
    n = np.array([-d[1], d[0]])
    for side, z in zip((1, -1), stands):
        foot = at + d * u + n * side * 0.95
        m.panel(*((foot + d * 0.1, foot - d * 0.1) if side > 0 else (foot - d * 0.1, foot + d * 0.1)), z, floor, STEEL)
        m.panel(foot + n * 0.1 - d * 0.1, foot - n * 0.1 - d * 0.1, z, floor, STEEL)


def doors(m, at, turn: float, half: float, low: float, rgb) -> None:
    """The door end: the gap between its two leaves and the four locking bars that run up them."""
    d = np.array([math.cos(math.radians(turn)), math.sin(math.radians(turn))])
    n, end = np.array([-d[1], d[0]]), at + d * half
    m.panel(end - n * 0.03, end + n * 0.03, low + 0.15, low + TIER - 0.2, rgb, "container", out=0.03)
    for w in BAR_AT:
        m.panel(end + n * (w - 0.025), end + n * (w + 0.025), low + 0.12, low + TIER - 0.18, rgb, "metal", out=0.05)


def logo(m, at, turn: float, half: float, low: float, rgb, shut) -> None:
    """A line's name along both long sides, as a band of paint where the letters stand (no real line's mark), and on some
    an emblem before it."""
    d = np.array([math.cos(math.radians(turn)), math.sin(math.radians(turn))])
    n = np.array([-d[1], d[0]])
    mark = linear(str(m.rng.choice(MARKS)))
    if np.abs(np.subtract(mark, rgb)).sum() < 0.25:  # a name in the box's own colour cannot be read
        mark = linear("f2f0e8") if sum(rgb) < 0.6 else linear("1c2a4a")
    length, high, emblem = 4.5 + 2.5 * m.rng.random(), 0.75 + 0.25 * m.rng.random(), m.rng.random() < 0.4
    z0 = low + 1.35
    for side in [s for s, gone in zip((1, -1), shut) if not gone]:
        wall = at - side * n * WIDE / 2
        u0 = -length / 2 + (0.8 if emblem else 0.0)
        p, q = wall + d * u0, wall + d * (u0 + length)
        m.panel(*((p, q) if side > 0 else (q, p)), z0, z0 + high, mark, "container", out=0.02)
        if emblem:
            e0, e1 = wall + d * (u0 - 1.6), wall + d * (u0 - 0.4)
            m.panel(*((e0, e1) if side > 0 else (e1, e0)), z0 - 0.15, z0 + high + 0.15, mark, "container", out=0.02)


def bundles(units: list) -> list[list]:
    """Neighbours side by side, as tall and lying the same way, put together for the far model. The largest come first."""
    left, out = sorted(units, key=lambda u: (u[3], u[0])), []
    while left:
        first = left.pop(0)
        d = np.array([math.cos(math.radians(first[3])), math.sin(math.radians(first[3]))])
        near = []
        for u in left:
            off = np.subtract(u[:2], first[:2])
            if abs(off @ d) < 2.5 and abs(u[5] - first[5]) < 2 and u[6] == first[6] and abs(u[3] - first[3]) < 4 and abs(off @ (-d[1], d[0])) < 22:
                near.append((abs(off @ (-d[1], d[0])), u))
        row, reach = [first], 0.0
        for away, u in sorted(near, key=lambda n: n[0])[:BUNDLE * 2]:
            if len(row) < BUNDLE and away - reach < 4.5:
                row.append(u)
                reach = away
        left = [u for u in left if not any(u is r for r in row)]
        out.append(row)
    return sorted(out, key=lambda r: -sum(u[5] * u[4] for u in r))


def far_row(m, row: list) -> None:
    first = row[0]
    d = np.array([math.cos(math.radians(first[3])), math.sin(math.radians(first[3]))])
    side = [np.subtract(u[:2], first[:2]) @ (-d[1], d[0]) for u in row]
    middle = np.array(first[:2]) + np.array([-d[1], d[0]]) * (min(side) + max(side)) / 2 - m.site.at
    z, rgb = m.site.up(first[2]), shade(m, row[len(row) // 2][7])
    box(m, middle, first[3], -first[4] / 2, first[4] / 2, (max(side) - min(side) + WIDE) / 2, z, z + DECK[first[6]] + first[5] * TIER, rgb, mix(rgb, (0.3, 0.3, 0.29), 0.25), mat="container")


def mast(m, x: float, y: float, ground: float, tall: float) -> None:
    """A lamp mast, or above 45 m a steel pylon: four legs that meet, and three pairs of arms."""
    at, z = np.array([x, y]) - m.site.at, m.site.up(ground)
    if tall < PYLON_M:
        m.beam((*at, z), (*at, z + tall), 0.45 if tall > 20 else 0.25, GALVANISED)
        m.box((*at, z + tall - 0.6), (2.6, 2.6, 0.6) if tall > 20 else (1.6, 0.5, 0.25), GALVANISED, "metal")
        return
    for a, b in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        m.beam((*(at + np.array([a, b]) * 4.0), z), (*(at + np.array([a, b]) * 0.8), z + tall * 0.7), 0.35, GALVANISED)
        m.beam((*(at + np.array([a, b]) * 0.8), z + tall * 0.7), (*(at + np.array([a, b]) * 0.1), z + tall), 0.3, GALVANISED)
    for k in range(6 if m.near else 0):  # the crossed steel between its legs
        lo, hi = (4.0 - 3.2 * j / 6 for j in (k, k + 1))
        for a, b, c, d in ((1, 1, 1, -1), (1, -1, -1, -1), (-1, -1, -1, 1), (-1, 1, 1, 1)):
            for p, q in (((a, b), (c, d)), ((c, d), (a, b))):
                m.beam((*(at + np.array(p) * lo), z + tall * 0.7 * k / 6), (*(at + np.array(q) * hi), z + tall * 0.7 * (k + 1) / 6), 0.14, GALVANISED)
    for share in (0.68, 0.79, 0.9):
        m.beam((*(at - ARM), z + tall * share), (*(at + ARM), z + tall * share), 0.5, GALVANISED)


def yard(m) -> None:
    for row in m.site.raw["masts"]:
        mast(m, *row)
    if m.near:
        units = m.site.raw["units"]
        for unit, hidden in zip(units, covered(units)):
            container(m, unit, hidden)
        return
    for row in bundles(m.site.raw["units"])[:min(FAR_BOXES, (kit.FAR_TRIANGLES - m.triangles()) // 10 - 10)]:
        far_row(m, row)


LINE_XY = np.array([p[1:3] for p in json.loads((kit.ROOT / "assets" / "sf" / "centerline_red.json").read_text())["points"]], float)
SITES = json.loads((kit.DATA / "sites_port.json").read_text())
FEET = json.loads((kit.DATA / "port_feet.json").read_text())  # pipeline/port_ground.py's too
for _key, _site in SITES.items():
    if "units" in _site:
        landmark(_key, ["USGS 3DEP lidar", "USDA NAIP aerial"], near_m=350, show_m=3500, hide=False, hide_more=_site["hide"])(yard)


import landmarks_west_port_sheds  # noqa: E402,F401  (registers the sheds)

if __name__ == "__main__":
    kit.main("port")
