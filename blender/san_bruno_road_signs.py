"""The words and reflectors on the road signs at San Bruno station's drop-off island. They are crisp shapes laid on the
plates that blender/san_bruno_railing.py puts up, so the signs need no picture.

[PHOTO] data/reference/stations/san_bruno/San_Bruno_station_from_across_the_street_July_2018.jpg, measured against the diamond:
        the white plate on the island's nose reads PASSENGER DROP-OFF and STORED VEHICLE PARKING, each pair with an up-right
        arrow at its right, in green inside a green border. The diamond under it is an OM1-1 object marker: nine yellow
        reflectors 3 in across on a yellow square of 18 in (MUTCD 2003 section 3C.01,
        https://mutcd.fhwa.dot.gov/HTM/2003/part3/part3c.htm). The plate on the last lamp post is a No Parking plate of
        12 x 18 in: NO in white on a red block at its top left, then PARKING and ANY TIME in red, the lower half blank.
[GUESS] the letters' face: FHWA's Highway Gothic is not in data/fonts, so Open Sans at 87 % width stands in, stretched or
        squeezed to the measured length of each line.

Plate coordinates: metres from the plate's middle, x to the right of someone reading it, y up.
Imported by san_bruno_railing.py inside Blender; the layout's checks run without it: python3 blender/san_bruno_road_signs.py
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

FONT = Path(__file__).resolve().parent.parent / "data" / "fonts" / "OpenSans-w700-87.ttf"
LIFT, BUTTON = 0.002, 0.006  # how far the legend and the reflectors stand off the plate's face
WHITE, GREEN, RED, AMBER = "white", "green", "red", "amber"
COLOURS = {GREEN: (0.01, 0.16, 0.07), RED: (0.42, 0.01, 0.01), AMBER: (0.85, 0.33, 0.02)}  # [PHOTO] linear, as seen in daylight

# One line of words: (words, capital's height, left end, baseline, length, colour), measured in the photo
DROP_OFF_LINES = (("PASSENGER", 0.072, -0.26, 0.163, 0.385, GREEN), ("DROP-OFF", 0.072, -0.26, 0.051, 0.325, GREEN),
                  ("STORED VEHICLE", 0.060, -0.26, -0.124, 0.390, GREEN), ("PARKING", 0.085, -0.26, -0.236, 0.385, GREEN))
DROP_OFF_ARROWS, ARROW_SIZE = ((0.206, 0.185), (0.206, -0.103)), 0.057  # the up-right arrows' middles; tip to middle
BORDER_IN, BORDER_W = 0.012, 0.009  # the green border's outer edge from the plate's edge, and its width
REFLECTOR_STEP, REFLECTOR_R = 0.115, 0.038  # between the reflectors along the square's sides, and their radius
NO_BLOCK = (-0.133, -0.006, 0.094, 0.209)  # the red block of the No Parking plate: x0, x1, y0, y1
NO_PARKING_LINES = (("NO", 0.070, -0.112, 0.116, 0.085, WHITE), ("PARKING", 0.063, -0.110, 0.005, 0.213, RED),
                    ("ANY TIME", 0.042, -0.098, -0.063, 0.173, RED))


def rectangle(x0: float, x1: float, y0: float, y1: float) -> tuple[list, list]:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], [(0, 1, 2, 3)]


def ring(w: float, h: float, inset: float, width: float) -> tuple[list, list]:
    """A border round a w x h plate, its outer edge `inset` from the plate's edge."""
    a, b = w / 2 - inset, h / 2 - inset
    c, d = a - width, b - width
    verts = [(-a, -b), (a, -b), (a, b), (-a, b), (-c, -d), (c, -d), (c, d), (-c, d)]
    return verts, [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]


def disc(x: float, y: float, r: float, sides: int = 12) -> tuple[list, list]:
    return [(x + r * math.cos(math.tau * k / sides), y + r * math.sin(math.tau * k / sides)) for k in range(sides)], [tuple(range(sides))]


def arrow(at: tuple[float, float]) -> tuple[list, list]:
    """way_boards' arrow of three strokes, pointing up and to the right."""
    import way_boards
    verts, faces = [], []

    def stroke(p: tuple[float, float], q: tuple[float, float], thick: float) -> None:
        n = math.hypot(q[0] - p[0], q[1] - p[1])
        dx, dy = -(q[1] - p[1]) / n * thick / 2, (q[0] - p[0]) / n * thick / 2
        faces.append(tuple(range(len(verts), len(verts) + 4)))
        verts.extend([(p[0] - dx, p[1] - dy), (q[0] - dx, q[1] - dy), (q[0] + dx, q[1] + dy), (p[0] + dx, p[1] + dy)])
    way_boards._arrow(stroke, at, way_boards.TURN["up_right"], ARROW_SIZE)
    return verts, faces


def letters(words: str, cap: float, left: float, base: float, long: float) -> tuple[list, list]:
    """One line of letters, its baseline's left end at (left, base), capitals cap high, stretched to `long`."""
    import bpy
    import sign_lettering
    curve = bpy.data.curves.new("road_sign_words", "FONT")
    curve.body, curve.size = words, cap / sign_lettering.capital(FONT)
    curve.resolution_u = 2  # as station_modelling.text(): curves in few steps, enough for letters this small
    curve.font = bpy.data.fonts.load(str(FONT), check_existing=True)
    obj = bpy.data.objects.new("road_sign_words", curve)
    bpy.context.scene.collection.objects.link(obj)
    shown = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = shown.to_mesh()
    xy = np.array([v.co[:2] for v in mesh.vertices])
    faces = [tuple(p.vertices) for p in mesh.polygons]
    shown.to_mesh_clear()
    bpy.data.objects.remove(obj)
    bpy.data.curves.remove(curve)
    x0, x1 = xy[:, 0].min(), xy[:, 0].max()
    return [(left + (x - x0) * long / (x1 - x0), base + y) for x, y in xy], faces


def shapes(plate: str, w: float, h: float) -> list[tuple[list, list, str, float]]:
    """What one plate carries: (2D corners, faces, colour, lift) for 'drop_off', 'diamond' or 'no_parking'."""
    out = []
    if plate == "drop_off":
        out.append((*ring(w, h, BORDER_IN, BORDER_W), GREEN, LIFT))
        out += [(*letters(*line[:5]), line[5], LIFT) for line in DROP_OFF_LINES]
        out += [(*arrow(at), GREEN, LIFT) for at in DROP_OFF_ARROWS]
    elif plate == "diamond":
        turn = math.sqrt(0.5)  # the reflectors stand in rows along the square's sides, which run at 45 degrees
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                out.append((*disc((i - j) * REFLECTOR_STEP * turn, (i + j) * REFLECTOR_STEP * turn, REFLECTOR_R), AMBER, BUTTON))
    elif plate == "no_parking":
        out.append((*rectangle(*NO_BLOCK), RED, LIFT))
        out += [(*letters(*line[:5]), line[5], LIFT * (2 if line[5] == WHITE else 1)) for line in NO_PARKING_LINES]
    return out


def lay(plate: str, w: float, h: float, front: np.ndarray, normal: np.ndarray) -> tuple[list, list, list]:
    """The plate's shapes in the world: front is the middle of its face, normal points to whoever reads it, z is up.
    Returns corners, faces and each face's colour name."""
    n = normal / np.linalg.norm(normal)
    right, up = np.cross([0.0, 0.0, 1.0], n), np.array([0.0, 0.0, 1.0])
    right = right / np.linalg.norm(right)
    verts, faces, colours = [], [], []
    for corners, polys, colour, lift in shapes(plate, w, h):
        base = len(verts)
        verts += [tuple(front + right * x + up * y + n * lift) for x, y in corners]
        faces += [tuple(base + i for i in p) for p in polys]
        colours += [colour] * len(polys)
    return verts, faces, colours


def check() -> None:
    """The layout fits its plates (0.60 x 0.64 and 0.30 x 0.45 m) and keeps clear of the border and the arrows."""
    inner = 0.30 - BORDER_IN - BORDER_W
    for words, cap, left, base, long, _ in DROP_OFF_LINES:
        assert -inner < left and left + long < DROP_OFF_ARROWS[0][0] - 1.1 * ARROW_SIZE, words
        assert -0.32 + BORDER_IN + BORDER_W < base - 0.25 * cap and base + cap < 0.32 - BORDER_IN - BORDER_W, words
    for words, cap, left, base, long, colour in NO_PARKING_LINES:
        assert -0.15 < left and left + long < 0.15 and -0.225 < base - 0.25 * cap and base + cap < 0.225, words
        if colour == WHITE:  # inside the red block
            assert NO_BLOCK[0] < left and left + long < NO_BLOCK[1] and NO_BLOCK[2] < base and base + cap < NO_BLOCK[3], words
    assert 2 * REFLECTOR_STEP + 2 * REFLECTOR_R < 18 * 0.0254, "the reflectors fit the square"


if __name__ == "__main__":
    check()
    print("san_bruno_road_signs: checks passed")
