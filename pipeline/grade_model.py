#!/usr/bin/env python3
"""The sim's last colour steps as a function and its inverse, for calibrating in scene light.

A screenshot of the sim shows pixels after tone mapping and the film grade, and both
bend the numbers: doubling a lamp does not double a pixel. To compare a sim frame
with a Cab Cam frame and work out how much to change a lamp or a texture, undo
those steps first. inverse() turns a displayed pixel back into the linear scene
light the sim would need to show it, and forward() goes the other way.

forward() follows sim/src/grade.js and the numbers in sim/src/config.js:

1. Vignette in linear light, up to VIGNETTE darker at the corners, starting
   VIGNETTE_FROM of the way out from the centre (POST.vignette).
2. three.js Neutral tone mapping at EXPOSURE (LOOK.exposure).
3. The sRGB transfer curve.
4. The film grade, assets/grade/film.cube (made by pipeline/film_grade.py), read
   with trilinear interpolation and three's LUTPass half-texel mapping.

Bloom (on light sources only) and the one-step dither are left out, so keep
measuring boxes off lamps and use medians.

Typical use, in a calibration script:

    import grade_model as G
    uv = G.box_uv(box, (1440, 810))
    ratio = G.inverse(cab_cam_pixel, uv) / G.inverse(sim_pixel, uv)
    new_gain = old_gain * ratio  # per channel, exact in scene light

Self-check: python3 pipeline/grade_model.py. It uses a pair of sim frames of 24th St
taken with the grade off and on (data/grade_check). It inverts the ungraded pixels,
runs them forward with the grade, and expects the graded frame within MAX_ERROR levels.
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parents[1]
CUBE = ROOT / "assets" / "grade" / "film.cube"
CHECK = ROOT / "data" / "grade_check"

EXPOSURE = 1.15
VIGNETTE, VIGNETTE_FROM = 0.18, 0.45
ASPECT = 16 / 9
MAX_ERROR = 3.0  # levels of 255, mean over a box's channels


def _load_cube(path=CUBE):
    rows = [line.split() for line in path.read_text().splitlines()]
    values = np.array([[float(v) for v in r] for r in rows if len(r) == 3 and r[0][0] in "0123456789-."])
    n = round(len(values) ** (1 / 3))
    return values.reshape(n, n, n, 3).transpose(2, 1, 0, 3), n  # .cube runs red fastest; index as [r, g, b]


LUT, N = _load_cube()


def neutral(c):
    """three.js NeutralToneMapping (Khronos PBR Neutral), with the exposure applied first."""
    c = np.asarray(c, float) * EXPOSURE
    low = c.min(-1, keepdims=True)
    c = c - np.where(low < 0.08, low - 6.25 * low * low, 0.04)
    peak = c.max(-1, keepdims=True)
    start, desaturation = 0.76, 0.15
    d = 1 - start
    new_peak = 1 - d * d / (peak + d - start)
    compressed = c * new_peak / np.maximum(peak, 1e-9)
    g = 1 - 1 / (desaturation * (peak - new_peak) + 1)
    compressed = compressed * (1 - g) + new_peak * g
    return np.where(peak < start, c, compressed)


def oetf(c):
    """Linear light to sRGB-encoded 0..1."""
    c = np.clip(c, 0, None)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def lut(c):
    """The film grade on sRGB-encoded 0..1 colour, trilinear like the GPU."""
    p = np.clip(c, 0, 1) * (N - 1)  # the half-texel mapping puts texel centres at 0..N-1
    i0 = np.clip(np.floor(p).astype(int), 0, N - 2)
    f = p - i0
    out = 0
    for dr in (0, 1):
        for dg in (0, 1):
            for db in (0, 1):
                w = (f[..., 0] if dr else 1 - f[..., 0]) * (f[..., 1] if dg else 1 - f[..., 1]) * (f[..., 2] if db else 1 - f[..., 2])
                out = out + w[..., None] * LUT[i0[..., 0] + dr, i0[..., 1] + dg, i0[..., 2] + db]
    return out


def vignette(uv):
    """How much of the scene light reaches the screen at uv (0..1, origin either corner)."""
    offset = (np.asarray(uv, float) - 0.5) * np.array([ASPECT, 1.0])
    r = np.linalg.norm(offset, axis=-1) / np.linalg.norm(np.array([ASPECT, 1.0]) * 0.5)
    t = np.clip((r - VIGNETTE_FROM) / (1 - VIGNETTE_FROM), 0, 1)
    return 1 - VIGNETTE * t * t * (3 - 2 * t)


def forward(scene, uv=(0.5, 0.5), graded=True):
    """Linear scene RGB to the displayed sRGB 0..255. graded=False leaves the film grade off."""
    encoded = oetf(neutral(np.asarray(scene, float) * vignette(uv)))
    return (lut(encoded) if graded else encoded) * 255


def inverse(pixel, uv=(0.5, 0.5), graded=True):
    """Displayed sRGB 0..255 to the linear scene RGB the sim would show as that pixel."""
    target = np.asarray(pixel, float)
    fit = least_squares(lambda x: forward(np.exp(x), uv, graded) - target, np.log(np.full(3, 0.2)), bounds=(np.log(1e-5), np.log(50)))
    return np.exp(fit.x)


def box_uv(box, size):
    """Centre of an (x0, y0, x1, y1) pixel box as screen uv."""
    return ((box[0] + box[2]) / 2 / size[0], (box[1] + box[3]) / 2 / size[1])


def box_median(image, box):
    x0, y0, x1, y1 = box
    return np.median(image[y0:y1, x0:x1].reshape(-1, 3), 0)


def check():
    for scene in ([0.001, 0.01, 0.1], [0.3, 0.3, 0.3], [2.0, 1.0, 0.2]):
        assert np.allclose(inverse(forward(scene, (0.1, 0.9)), (0.1, 0.9)), scene, rtol=1e-3), scene
    config = (ROOT / "sim" / "src" / "config.js").read_text()
    for setting in (f"exposure: {EXPOSURE},", f"vignette: {{ amount: {VIGNETTE}, from: {VIGNETTE_FROM} }}"):
        assert setting in config, f"sim/src/config.js no longer says '{setting}'; copy its new value here"
    assert vignette((0.5, 0.5)) == 1 and abs(vignette((0, 0)) - (1 - VIGNETTE)) < 1e-9

    boxes = json.loads((CHECK / "24th_s5010_boxes.json").read_text())
    off, on = (np.asarray(Image.open(CHECK / f"24th_s5010_grade{g}.jpg").convert("RGB"), float) for g in (0, 1))
    size = (off.shape[1], off.shape[0])
    errors = []
    for name, box in boxes.items():
        uv = box_uv(box, size)
        predicted = forward(inverse(box_median(off, box), uv, graded=False), uv)
        error = np.abs(predicted - box_median(on, box)).mean()
        errors.append(error)
        print(f"{name:14s} graded {box_median(on, box).round().astype(int).tolist()} predicted {predicted.round().astype(int).tolist()} error {error:.1f}")
    print(f"mean error {np.mean(errors):.1f}, worst {max(errors):.1f} (allowed {MAX_ERROR})")
    assert max(errors) <= MAX_ERROR


if __name__ == "__main__":
    check()
