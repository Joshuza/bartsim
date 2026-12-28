"""SFO's aprons beside the BART station: joints between the concrete's slabs, yellow lines, the bridges to the
gates and parked airliners. pipeline/sfo_apron.py lays them out from OpenStreetMap (data/landmarks/sites_apron.json).

The concrete itself is the sim's painted ground. The two airliners have the sizes of a Boeing 777-300ER (73.9 m long,
64.8 m across, 18.5 m tall, a body 6.2 m wide) and an Airbus A320 (37.6, 35.8, 11.8 and 3.95 m). Their paint is
ASSUMED and nobody's: white with a plain coloured tail, no airline's name or mark.

  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
      --python blender/landmarks_west_sfo_apron.py -- [--to FOLDER] [--shots FOLDER]
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landmark_kit as kit  # noqa: E402
from landmark_kit import Model, landmark  # noqa: E402

PAINT = {"joint": (0.13, 0.13, 0.12), "taxi": (0.50, 0.33, 0.03), "stand": (0.50, 0.33, 0.03)}
LIFT = {"joint": 0.10, "taxi": 0.14, "stand": 0.14}  # over the ground, as the streets' paint is (blender/build_red_ground.py)
WHITE, BELLY, METAL, WINDOWS, TYRE = (0.72, 0.72, 0.71), (0.45, 0.46, 0.47), (0.40, 0.41, 0.42), (0.03, 0.035, 0.045), (0.02, 0.02, 0.02)
TAILS = ((0.03, 0.06, 0.20), (0.03, 0.06, 0.20), (0.30, 0.03, 0.03), (0.04, 0.14, 0.30), (0.68, 0.68, 0.67), (0.02, 0.16, 0.14))
# length, wingspan, height of the tail, body's width, its middle's height, engines' place along the half wing and their width and length
SIZES = {"wide": (73.9, 64.8, 18.5, 6.2, 5.2, 0.30, 3.9, 7.0), "narrow": (37.6, 35.8, 11.8, 3.95, 3.5, 0.33, 2.3, 4.4)}
BRIDGE_TALL, BRIDGE_WIDE = 2.9, 3.0  # a corridor's size, ASSUMED; its floor is level with the door it serves
BRIDGE_PAINT = (0.50, 0.51, 0.51)


@landmark("sfo_apron", refs=["OpenStreetMap: aprons, taxiways, stands and jet bridges", "USDA NAIP aerial"], near_m=250, show_m=1800, hide=False)
def apron(m: Model) -> None:
    east, north, up = *m.site.at, m.site.ground
    for corners, paint in m.site.raw["strips"]:
        if paint != "taxi" and not m.near:
            continue
        m.quad("street_paint", [(x - east, y - north, z - up + LIFT[paint]) for x, y, z in corners], PAINT[paint])
    for points, ground, floor in m.site.raw["bridges"]:
        bridge(m, np.array(points) - m.site.at, m.site.up(ground), floor)


def bridge(m: Model, line: np.ndarray, z: float, up: float) -> None:
    """A covered corridor on stilts from the terminal to the aircraft's door, with a rounder cab at its end."""
    floor = z + up
    for p, q in zip(line, line[1:]):
        long = np.linalg.norm(q - p)
        if long < (1 if m.near else 5):
            continue
        turn = math.degrees(math.atan2(*(q - p)[::-1]))
        m.box((*(p + q) / 2, floor), (long + 0.6, BRIDGE_WIDE, BRIDGE_TALL), BRIDGE_PAINT, turn_deg=turn)
        if m.near and long > 8:
            side = np.array([-(q - p)[1], (q - p)[0]]) / long * (BRIDGE_WIDE / 2)
            for a, b in ((p - side, q - side), (q + side, p + side)):
                m.panel(a + (b - a) * 0.05, b - (b - a) * 0.05, floor + 1.2, floor + 2.2, WINDOWS, "glass", out=0.04)
    end, before = line[-1], line[-2]
    m.box((*end, floor - 0.2), (4.2, 4.2, BRIDGE_TALL + 0.5), BRIDGE_PAINT, turn_deg=math.degrees(math.atan2(*(end - before)[::-1])))
    if m.near:
        foot = before + (end - before) * 0.75
        m.box((*foot, z), (1.2, 2.6, up), METAL, turn_deg=math.degrees(math.atan2(*(end - before)[::-1])))


@landmark("sfo_aircraft", refs=["https://www.boeing.com/commercial/777", "https://www.dimensions.com/element/airbus-a320", "USDA NAIP aerial"], near_m=350, show_m=4500, hide=False)
def all_aircraft(m: Model) -> None:
    for x, y, ground, heading, kind, paint, ahead, aside in m.site.raw["aircraft"]:
        airliner(m, np.array([x, y]) - m.site.at, m.site.up(ground), heading, kind, TAILS[paint], (ahead, aside))


def airliner(m: Model, nose, z: float, heading: float, kind: str, tail_rgb, rise: tuple[float, float]) -> None:
    """One airliner: a round body with a pointed tail, swept wings, two engines, a fin and wheels. z: the ground between its
    main wheels. rise: how the ground climbs from there to the nose and to the left, so that every wheel stands on it."""
    long, span, tall, wide, mid, out, pod, pod_long = SIZES[kind]
    d = np.array([math.cos(math.radians(heading)), math.sin(math.radians(heading))])
    left = np.array([-d[1], d[0]])
    at = lambda back, side, up: (*(nose - d * back * long + left * side), z + up + rise[0] * (0.53 - back) * long + rise[1] * side)  # noqa: E731
    r = wide / 2
    shape = ((0.0, 0.05, -0.12), (0.012, 0.42, -0.10), (0.035, 0.74, -0.05), (0.08, 1.0, 0.0), (0.68, 1.0, 0.0), (0.84, 0.72, 0.24), (0.95, 0.34, 0.5), (1.0, 0.08, 0.62))
    stations = shape if m.near else shape[::2] + shape[-1:]
    m.tube([at(a, 0, mid + up * r) for a, _, up in stations], [r * w for _, w, _ in stations], WHITE, "matte", sides=14 if m.near else 5)
    for s in (1, -1):
        wing = [(0.33, 0.9 * r, mid - 0.45 * r), (0.565, span / 2, mid + 0.25 * r), (0.595, span / 2, mid + 0.25 * r), (0.555, 0.35 * span / 2, mid - 0.25 * r), (0.56, 0.9 * r, mid - 0.45 * r)]
        plate(m, [at(b, s * w, h) for b, w, h in wing], 0.05 * r + 0.25, BELLY, s)
        back = [(0.87, 0.3 * r, mid + 0.45 * r), (0.955, 0.19 * span, mid + 0.75 * r), (0.98, 0.19 * span, mid + 0.75 * r), (0.96, 0.2 * r, mid + 0.45 * r)]
        plate(m, [at(b, s * w, h) for b, w, h in back], 0.2, BELLY, s)
        w, front = out * span / 2, 0.33 + 0.235 * out - 0.55 * pod_long / long
        axle = mid - 0.45 * r - 0.42 * pod
        m.tube([at(front, s * w, axle), at(front + 0.35 * pod_long / long, s * w, axle), at(front + pod_long / long, s * w, axle + 0.1)], [pod * 0.46, pod * 0.5, pod * 0.27], WHITE, "matte", sides=12 if m.near else 4)
        if m.near:
            ring = [at(front + 0.002, s * w + math.cos(t) * pod * 0.4, axle + math.sin(t) * pod * 0.4) for t in np.linspace(0, 2 * math.pi, 10, endpoint=False)]
            m.quad("matte", ring, TYRE)
            m.box(at(0.53, s * wide * 0.85, 0), (2.4 if kind == "wide" else 1.2, 0.9, 1.3), TYRE, turn_deg=heading)
            m.beam(at(0.53, s * wide * 0.85, 1.0), at(0.53, s * wide * 0.7, mid - 0.5 * r), 0.3, METAL)
            side = [at(b, s * (r * 0.985), mid + 0.28 * r) for b in ((0.1, 0.8) if s > 0 else (0.8, 0.1))]
            m.beam(side[0], side[1], 0.32, WINDOWS, "glass")
    fin = [(0.82, mid + 0.85 * r), (0.955, tall), (1.0, tall), (0.965, mid + 0.75 * r)]
    for s in (1, -1):
        face = [at(b, s * 0.16, h) for b, h in fin]
        m.quad("matte", face if s < 0 else face[::-1], tail_rgb)
    if m.near:
        edge = [at(fin[0][0], 0.16, fin[0][1]), at(fin[0][0], -0.16, fin[0][1]), at(fin[1][0], -0.16, fin[1][1]), at(fin[1][0], 0.16, fin[1][1])]
        m.quad("matte", edge[::-1], tail_rgb)
        m.box(at(0.08, 0, 0), (0.9, 0.7, 0.9), TYRE, turn_deg=heading)
        m.beam(at(0.08, 0, 0.6), at(0.08, 0, mid - 0.8 * r), 0.22, METAL)
        m.beam(at(0.018, r * 0.42, mid + 0.22 * r), at(0.018, -r * 0.42, mid + 0.22 * r), 0.55, WINDOWS, "glass")


def plate(m: Model, corners, thick: float, rgb, side: int) -> None:
    """A wing: its top, its underside and its edges. side is 1 for the left wing, whose corners run clockwise from above."""
    top = [np.array(c, float) for c in (corners[::-1] if side > 0 else corners)]
    low = [c - (0, 0, thick) for c in top]
    middle = sum(top) / len(top)
    if np.cross(top[1] - top[0], middle - top[0])[2] < 0:
        top, low = top[::-1], low[::-1]
    n = len(top)  # the triangles fan out from a corner that sees all the others: a wing's trailing edge has a bend inwards
    up = lambda j: all(np.cross(top[(j + k) % n] - top[j], top[(j + k + 1) % n] - top[j])[2] > 0 for k in range(1, n - 1))  # noqa: E731
    first = next(j for j in range(n) if up(j))
    top, low = top[first:] + top[:first], low[first:] + low[:first]
    for k in range(1, len(top) - 1):
        m.quad("matte", [top[0], top[k], top[k + 1]], rgb)
        if m.near:
            m.quad("matte", [low[0], low[k + 1], low[k]], rgb)
    for k in range(len(top) if m.near else 0):
        j = (k + 1) % len(top)
        m.quad("matte", [low[k], low[j], top[j], top[k]], rgb)


if __name__ == "__main__":
    kit.main("apron")
