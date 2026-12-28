"""The big sheds among the Port of Oakland's container yards. landmarks_west_port.py registers them.

Outlines are OpenStreetMap's and roof heights the lidar's (data/landmarks/sites_port.json), but for the warehouse on
Maritime Street, which is newer than the lidar.
  port_centerpoint   CenterPoint Landing, 460,000 sq ft, finished 2021: white and grey concrete panels with a dark line,
                     grey piers, rows of small skylights (the Port's drone picture). Its height is ASSUMED from that picture.
  port_cool          Cool Port Oakland, 280,000 sq ft, opened 2018: a tall cold store with two long arms, lorry docks (about
                     90) on their outsides and a railway track between them. White walls are ASSUMED; its roof is white in the aerial.
  the others         sheds of the railway yard. Their roofs' shapes are the lidar's and the roofs' colours the aerial's;
                     wall colours, ribs and the number of doors are ASSUMED.
  the oil tank       Kinder Morgan's (OpenStreetMap way 473066698) and the six-sided wall round it that would hold a spill:
                     size, heights, cone roof, the walkway over it and the wall are the lidar's; the stairs' place is ASSUMED.
"""
from __future__ import annotations

import math

import numpy as np
from landmark_kit import SINK_M, anticlockwise, inset, inside, landmark, longest_turn, mix, rect

WHITE, PALE, GREY, DARK = (0.62, 0.62, 0.60), (0.46, 0.45, 0.42), (0.17, 0.175, 0.19), (0.045, 0.05, 0.06)
DOOR, SKYLIGHT, GLASS = (0.50, 0.50, 0.49), (0.62, 0.64, 0.64), (0.03, 0.04, 0.05)
DOCK_UP, DOOR_W, DOOR_H = 1.2, 2.75, 3.05  # a lorry's floor height, and the usual 9 by 10 ft dock door
CENTERPOINT_TOP = 12.8  # metres, ASSUMED
COOL_TALL, COOL_ARMS, COOL_LOW = 16.2, 10.6, 8.0  # the lidar's roofs


def docks(m, p, q, step: float, rgb=DOOR) -> None:
    """Lorry doors along the wall from p to q (outside on the right), each with black padding round it. From far, one dark band."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    long = np.linalg.norm(q - p)
    d = (q - p) / long
    if not m.near:
        m.panel(p + d * 3, q - d * 3, DOCK_UP, DOCK_UP + DOOR_H, mix(DARK, rgb, 0.4), out=0.1)
        return
    for k in range(int(long // step)):
        c = p + d * (k + 0.5) * long / (long // step)
        m.panel(c - d * (DOOR_W / 2 + 0.35), c + d * (DOOR_W / 2 + 0.35), DOCK_UP - 0.1, DOCK_UP + DOOR_H + 0.4, DARK, out=0.06)
        m.panel(c - d * DOOR_W / 2, c + d * DOOR_W / 2, DOCK_UP, DOCK_UP + DOOR_H, rgb, out=0.12)


def skylights(m, ring, z: float, along: float, across: float, size=(2.4, 1.3)) -> None:
    """Small raised skylights in rows over a roof."""
    a = longest_turn(ring)
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    uv = ring @ np.array([[c, -s], [s, c]])
    within = inset(ring, 4.0)
    for u in np.arange(uv[:, 0].min() + along / 2, uv[:, 0].max(), along):
        for v in np.arange(uv[:, 1].min() + across / 2, uv[:, 1].max(), across):
            p = (u * c - v * s, u * s + v * c)
            if inside(within, p):
                m.block(rect(*size, p, a), z, z + 0.45, SKYLIGHT)


def walls_of(ring) -> list[tuple]:
    """The outline's sides, the longest first."""
    return sorted(((ring[k], ring[(k + 1) % len(ring)]) for k in range(len(ring))), key=lambda w: -np.linalg.norm(w[1] - w[0]))


@landmark("port_centerpoint", ["https://www.portofoakland.com/port-of-oaklands-seaport-logistics-complex-kicks-off-with-major-tenant"], near_m=700, show_m=5000)
def centerpoint(m):
    ring, top = m.site.outline, CENTERPOINT_TOP
    for z0, z1, rgb in ((-SINK_M, 4.6, GREY), (4.6, 8.6, WHITE), (8.6, 9.2, DARK), (9.2, top - 0.6, WHITE)):
        m.skin(ring, z0, z1, rgb)
    m.flat(ring, top - 0.6, (0.40, 0.40, 0.39))
    m.parapet(ring, top - 0.6, 0.6, WHITE, 0.3)
    sides = walls_of(ring)
    for p, q in sides[:2]:  # the long sides, with their docks and the piers between groups of doors
        docks(m, p, q, 4.0)
    for p, q in sides[:4]:
        long = np.linalg.norm(q - p)
        d, n = (q - p) / long, max(2, round(long / 52))
        for k in range(n + 1):
            c = p + d * np.clip(k * long / n, 0.9, long - 0.9)
            m.box((*(c + np.array([d[1], -d[0]]) * 0.2), -SINK_M), (1.8, 0.8, SINK_M + top + 0.9), mix(GREY, WHITE, 0.15), turn_deg=math.degrees(math.atan2(d[1], d[0])))
    for p, q in sides[2:4]:  # the offices at the corners of the short sides
        d = (q - p) / np.linalg.norm(q - p)
        for a in (p + d * 2.5, q - d * 16.5):
            m.panel(a, a + d * 14, 1.0, 9.4, GLASS, "glass", out=0.15)
    if m.near:
        skylights(m, ring, top - 0.6, 18.0, 15.0)


@landmark("port_cool", ["https://portofoakland.com/?p=22779", "https://www.freightwaves.com/news/cold-storage-facility-opens-in-port-of-oakland"], near_m=600, show_m=5000)
def cool(m):
    r = np.array(m.site.raw["parts"][0]["outline"]) - m.site.at  # in the map's own order
    south, east = np.array([10311.0, 7719.0]) - m.site.at, np.array([10372.0, 7782.0]) - m.site.at  # the tall part's corners, off the lidar
    roof = (0.60, 0.60, 0.59)
    tall = anticlockwise(np.array([r[0], r[1], r[2], south, east, r[17]]))
    m.block(tall, 0, COOL_TALL, WHITE, top_rgb=roof)
    m.block(anticlockwise(np.array([r[3], r[4], r[5], south])), 0, COOL_LOW, PALE, top_rgb=roof)
    m.block(anticlockwise(np.array([r[12], r[13], r[14], r[15], r[16], r[17], east])), 0, COOL_LOW, PALE, top_rgb=roof)
    m.block(anticlockwise(np.array([south, r[5], r[8], r[9], r[12], east])), 0, COOL_ARMS, WHITE, top_rgb=roof)
    for a, b, c, e in ((5, 6, 7, 8), (9, 10, 11, 12)):
        arm = anticlockwise(r[[a, b, c, e]])
        m.block(arm, 0, COOL_ARMS, WHITE, top_rgb=roof)
        m.skin(arm, COOL_ARMS, COOL_ARMS + 0.4, GREY)
        for p, q in walls_of(arm)[:2]:
            outside = np.linalg.norm((p + q) / 2 - (r[8] + r[9] + r[7] + r[10]) / 4) > 30
            if outside:
                docks(m, p, q, 5.1)
            else:  # the roof over the wagons
                d = (q - p) / np.linalg.norm(q - p)
                out = np.array([d[1], -d[0]]) * 3.0
                m.block(anticlockwise(np.array([p, q, q + out, p + out])), 5.2, 5.6, PALE, under=True)
    for centre in ((10294.0, 7794.0), (10329.5, 7762.0)):  # the plant rooms on the roof, off the lidar
        m.box((*(np.array(centre) - m.site.at), COOL_TALL), (17, 17, 4.0), PALE, turn_deg=-42)


# How each yard shed is roofed, and its colours: (roof, walls, roof colour, doors every so many metres on its long sides or 0)
SHEDS = {"w307039380": ("monitor", PALE, (0.12, 0.115, 0.11), 5.5), "w307039381": ("gable", (0.33, 0.31, 0.26), (0.30, 0.29, 0.26), 7.0),
         "w307039379": ("flat", WHITE, (0.52, 0.52, 0.50), 5.0), "w307039386": ("flat", PALE, (0.50, 0.50, 0.48), 5.0), "w307039378": ("gable", PALE, (0.33, 0.32, 0.30), 0),
         "w307039387": ("flat", WHITE, (0.5, 0.5, 0.48), 0), "w307039382": ("metal", (0.40, 0.42, 0.42), (0.5, 0.5, 0.48), 0), "w250958275": ("gable", (0.40, 0.37, 0.30), (0.40, 0.38, 0.34), 9.0),
         "w471268304": ("gable", (0.30, 0.31, 0.32), (0.14, 0.14, 0.14), 0), "w473066698": ("tank", PALE, (0.5, 0.5, 0.48), 0)}
# The metal shed's outline as the lidar has it, 15 by 27 m; the map's is a third too short.
METAL_SHED = np.array([(11100.46, 7872.51), (11115.39, 7867.42), (11124.10, 7892.95), (11109.17, 7898.04)])
PLAIN = ("flat", PALE, (0.42, 0.41, 0.39), 0)


def steel_wall(m, p, q, z: float, eave: float, wall) -> tuple:
    """What every steel shed's wall has: a concrete foot, upright ribs and a gutter. Gives the wall's start, way and length."""
    p, q = np.array(p), np.array(q)
    long = float(np.linalg.norm(q - p))
    d = (q - p) / long
    m.panel(p, q, z - 0.3, z + 1.0, (0.33, 0.32, 0.31), out=0.05)
    if m.near:
        for x in np.arange(0.6, long, 1.2):
            m.panel(p + d * (x - 0.05), p + d * (x + 0.05), z + 1.0, eave, mix(wall, GREY, 0.18), out=0.04)
        m.beam((*p, eave - 0.1), (*q, eave - 0.1), 0.2, mix(wall, GREY, 0.5), "matte")
    return p, d, long


def roller_door(m, at, d, z: float, wall, wide: float = 4.2, high: float = 5.1) -> None:
    """A lorry's roller door in a dark frame, its middle at `at`."""
    m.panel(at - d * (wide / 2 + 0.3), at + d * (wide / 2 + 0.3), z, z + high + 0.3, mix(wall, GREY, 0.5), out=0.08)
    m.panel(at - d * wide / 2, at + d * wide / 2, z, z + high, (0.47, 0.48, 0.48), out=0.12)


ROLLER_EVERY_M = 22.0  # ASSUMED: roller doors in the walls of a shed without lorry docks


def shed(m, part: dict) -> None:
    kind, wall, roof, step = SHEDS.get(part["osm"], PLAIN)
    z, eave, ridge = part["ground"] - m.site.ground, part["roof"]["eave"], part["roof"]["ridge"]
    ring = part["outline"]
    if kind in ("tank", "metal"):
        ring = ring if kind == "tank" else METAL_SHED - m.site.at
        (tank if kind == "tank" else metal_shed)(m, ring, z, z + eave, z + ridge, wall, roof)
        return
    if kind == "flat":
        m.block(ring, z - 0.3, z + eave, wall, top_rgb=roof)
        m.parapet(ring, z + eave, 0.4, mix(wall, GREY, 0.3), 0.3)
        walls = walls_of(ring)
        sides = walls[:2]
    else:
        turn = longest_turn(ring)
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        uv = ring @ np.array([[c, -s], [s, c]])
        (u0, v0), (u1, v1) = uv.min(0), uv.max(0)
        at = lambda u, v: (u * c - v * s, u * s + v * c)  # noqa: E731
        box = np.array([at(u0, v0), at(u1, v0), at(u1, v1), at(u0, v1)])
        (monitor if kind == "monitor" else gable)(m, at, (u0, u1, v0, v1), z, z + eave, z + ridge, wall, roof)
        walls = [(box[k], box[(k + 1) % 4]) for k in range(4)]
        sides = walls[::2]
    docked = step and z < 1.5
    for p, q in walls:
        a, d, long = steel_wall(m, p, q, z, z + eave, wall)
        if long < 8 or docked and any(np.allclose(p, s[0]) for s in sides):
            continue
        n = max(1, round(long / ROLLER_EVERY_M))
        for k in range(n):
            roller_door(m, a + d * long * (k + 0.5) / n, d, z, wall, high=min(5.1, eave - 1.5))
    if docked:
        for p, q in sides:
            docks(m, p, q, step, mix(wall, DARK, 0.35))


def gable(m, at, reach, z, eave, ridge, wall, roof) -> None:
    """A long shed under two slopes."""
    u0, u1, v0, v1 = reach
    mid = (v0 + v1) / 2
    m.skin(np.array([at(u0, v0), at(u1, v0), at(u1, v1), at(u0, v1)]), z - 0.3, eave, wall)
    for u, ends in ((u0, (v1, v0)), (u1, (v0, v1))):
        m.quad("matte", [(*at(u, ends[0]), eave), (*at(u, ends[1]), eave), (*at(u, mid), ridge)], wall)
    over = 0.6
    m.quad("matte", [(*at(u0 - over, v0 - over), eave), (*at(u1 + over, v0 - over), eave), (*at(u1 + over, mid), ridge + 0.1), (*at(u0 - over, mid), ridge + 0.1)], roof)
    m.quad("matte", [(*at(u0 - over, mid), ridge + 0.1), (*at(u1 + over, mid), ridge + 0.1), (*at(u1 + over, v1 + over), eave), (*at(u0 - over, v1 + over), eave)], roof)


# The spill wall's corners, metres from the tank's middle, and its height (the lidar's)
SPILL_WALL, SPILL_UP = np.array([(-25.2, 13.7), (-23.7, -16.2), (3.0, -29.7), (26.8, -13.3), (25.9, 16.5), (-0.4, 29.3)]), 2.1
PLATE_M = 2.44  # an oil tank is welded from rings of plate, usually 8 ft high


def tank(m, ring, z: float, eave: float, top: float, wall, roof) -> None:
    """The oil tank: rings of steel plate, a cone roof with a rail and a walkway, stairs round the side, the spill wall."""
    middle = ring.mean(0)
    r = float(np.linalg.norm(ring - middle, axis=1).mean())
    round_at = lambda turn, out, up: (*(middle + (r + out) * np.array([math.cos(turn), math.sin(turn)])), up)  # noqa: E731
    sides = 32 if m.near else 10
    turns = np.linspace(0, 2 * math.pi, sides, endpoint=False)
    edge = np.array([round_at(t, 0, 0)[:2] for t in turns])
    m.skin(edge, z - 0.3, eave, wall)
    peak = eave + max(top - eave, 0.3)
    for k in range(sides):
        m.quad("matte", [(*edge[k], eave), (*edge[(k + 1) % sides], eave), (*middle, peak)], roof)
    for p, q in zip(SPILL_WALL, np.roll(SPILL_WALL, -1, axis=0)):
        d = (q - p) / np.linalg.norm(q - p)
        side = 0.15 * np.array([d[1], -d[0]])
        m.block(anticlockwise(np.array([p - side, p + side, q + side, q - side]) + middle), z - 0.6, z + SPILL_UP, (0.36, 0.35, 0.33))
    if not m.near:
        return
    for up in np.arange(z + PLATE_M, eave - 0.5, PLATE_M):  # the seams between the rings
        m.skin(np.array([round_at(t, 0.03, 0)[:2] for t in turns]), up - 0.05, up + 0.05, mix(wall, GREY, 0.45))
    for k, t in enumerate(turns):  # the rail round the roof
        m.beam(round_at(t, -0.1, eave), round_at(t, -0.1, eave + 1.1), 0.06, GREY)
        m.beam(round_at(t, -0.1, eave + 1.1), round_at(turns[(k + 1) % sides], -0.1, eave + 1.1), 0.06, GREY)
    steps = np.linspace(math.radians(-60), math.radians(40), 25)  # up the side that faces the line's far end
    ups = np.linspace(z + 0.2, eave, 25)
    for a, b, lo, hi in zip(steps, steps[1:], ups, ups[1:]):
        m.beam(round_at(a, 0.5, lo), round_at(b, 0.5, hi), 0.8, GREY, h=0.12)
        m.beam(round_at(a, 0.9, lo + 1.0), round_at(b, 0.9, hi + 1.0), 0.06, GREY)
    for side in (-0.45, 0.45):  # the walkway over the roof, from the stairs' top
        lift = np.array([0, side, 0.0])
        m.beam(np.array(round_at(math.radians(40), -0.2, eave + 1.0)) + lift, np.array(round_at(math.radians(200), -2.5, eave + 1.0)) + lift, 0.07, GREY)


def metal_shed(m, ring, z: float, eave: float, top: float, wall, roof) -> None:
    """The shed right beside the line: corrugated steel under two very low slopes. Its doors, windows and gutters are
    ASSUMED, as no picture shows its walls."""
    turn = longest_turn(ring)
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    uv = ring @ np.array([[c, -s], [s, c]])
    (u0, v0), (u1, v1) = uv.min(0), uv.max(0)
    at = lambda u, v: (u * c - v * s, u * s + v * c)  # noqa: E731
    gable(m, at, (u0, u1, v0, v1), z, eave, max(top, eave + 0.45), wall, roof)
    dark = mix(wall, GREY, 0.5)
    ends = [(at(u0, v1), at(u0, v0)), (at(u1, v0), at(u1, v1))]
    sides = [(at(u0, v0), at(u1, v0)), (at(u1, v1), at(u0, v1))]
    for p, q in ends + sides:
        p, d, long = steel_wall(m, p, q, z, eave, wall)
        q = p + d * long
        if long < (u1 - u0) - 1:  # an end: two roller doors
            for x in (0.28, 0.72):
                roller_door(m, p + d * long * x, d, z, wall)
        else:  # a side: a strip of clear sheets high up, and a small door
            m.panel(p + d * 1.5, q - d * 1.5, eave - 2.1, eave - 1.0, (0.30, 0.36, 0.38), "glass", out=0.08)
            m.panel(p + d * 3, p + d * 4, z, z + 2.2, dark, out=0.1)


def monitor(m, at, reach, z, eave, top, wall, roof) -> None:
    """A shed with a raised roof along its middle third and a strip of windows under it, as the lidar shows."""
    u0, u1, v0, v1 = reach
    third = (v1 - v0) / 3
    corners = lambda a, b: np.array([at(u0, a), at(u1, a), at(u1, b), at(u0, b)])  # noqa: E731
    m.block(corners(v0, v1), z - 0.3, eave, wall, top_rgb=roof)
    middle = corners(v0 + third, v1 - third)
    m.block(middle, eave, top, wall, top_rgb=roof)
    for p, q in ((middle[0], middle[1]), (middle[2], middle[3])):
        m.panel(p, q, top - 2.6, top - 0.9, GLASS, "glass", out=0.08)


def sheds(m) -> None:
    for part in m.site.parts:
        shed(m, part)


for _key in ("port_sheds", "port_sheds_east", "port_sheds_north"):
    landmark(_key, ["OpenStreetMap", "USGS 3DEP lidar", "USDA NAIP aerial"], near_m=450, show_m=3500)(sheds)
