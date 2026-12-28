"""The lettering of BART's plates along the track, drawn as numbers: our own strokes, after the plain round shapes of highway
lettering. blender/build_mileposts.py and blender/build_wayside_signals.py make their pictures from it."""
import math

import numpy as np

CELL_W, CELL_H = 64, 92  # pixels of one character


def arc(x: float, y: float, rx: float, ry: float, a0: float, a1: float) -> list[tuple[float, float]]:
    """Points along part of an ellipse, degrees anticlockwise from the right."""
    return [(x + rx * math.cos(math.radians(a)), y + ry * math.sin(math.radians(a))) for a in np.linspace(a0, a1, 17)]


def strokes() -> dict[str, list[list[tuple[float, float]]]]:
    """Each character as the middle lines of its strokes, in a box from (-1, -1) to (1, 1). Own drawing, after the
    plain round shapes of highway lettering."""
    return {
        "0": [arc(0, .45, 1, .55, 0, 180) + arc(0, -.45, 1, .55, 180, 360) + [(1, .45)]],
        "1": [[(-.55, .62), (.1, 1), (.1, -1)]],
        "2": [arc(0, .42, 1, .58, 165, -25) + [(-1, -1), (1, -1)]],
        "3": [arc(-.05, .5, .95, .5, 155, -90), arc(-.05, -.5, 1.05, .5, 90, -155)],
        "4": [[(.45, -1), (.45, 1), (-1, -.4), (1, -.4)]],
        "5": [[(.85, 1), (-.75, 1), (-.9, .1)] + arc(-.05, -.36, 1.05, .64, 135, -155)],
        "6": [arc(0, -.4, 1, .6, 0, 360), [(-1, -.4)] + arc(.05, .3, 1.05, .7, 180, 40)],
        "7": [[(-1, 1), (1, 1), (-.3, -1)]],
        "8": [arc(0, .52, .88, .48, 0, 360), arc(0, -.48, 1, .52, 0, 360)],
        "9": [arc(0, .4, 1, .6, 0, 360), [(1, .4)] + arc(-.05, -.3, 1.05, .7, 0, -140)],
        "M": [[(-1.05, -1), (-1.05, 1), (0, -.45), (1.05, 1), (1.05, -1)]],
        "W": [[(-1.15, 1), (-.6, -1), (0, .6), (.6, -1), (1.15, 1)]],
        "C": [arc(0, .4, 1, .6, 25, 180) + arc(0, -.4, 1, .6, 180, 335)],
        "R": [[(-.95, -1), (-.95, 1), (.2, 1)] + arc(.2, .48, .75, .52, 90, -90) + [(-.95, -.04)], [(.2, -.04), (1, -1)]],
    }


def draw_glyph(lines: list[list[tuple[float, float]]]) -> np.ndarray:
    """How much of each pixel of a cell the strokes cover, 0 to 1, top row first."""
    half_w, half_h, pen = 18.5, 35.0, 8.0  # pixels: a stroke about a fifth of the letter's height
    y, x = np.mgrid[0:CELL_H, 0:CELL_W] + 0.5
    near = np.full((CELL_H, CELL_W), np.inf)
    for line in lines:
        pts = np.array(line) * (half_w, -half_h) + (CELL_W / 2, CELL_H / 2)
        for a, b in zip(pts, pts[1:]):
            d = b - a
            t = np.clip(((x - a[0]) * d[0] + (y - a[1]) * d[1]) / max(d @ d, 1e-9), 0, 1)
            near = np.minimum(near, np.hypot(x - a[0] - t * d[0], y - a[1] - t * d[1]))
    return np.clip(pen + 0.5 - near, 0, 1)
