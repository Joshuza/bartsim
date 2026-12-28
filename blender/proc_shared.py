"""Pale textures that many stations share, tinted by each station's own colour (station_modelling.material
tint=True), so a hall's walls, ceiling and floor carry joints, grain and grime instead of one flat colour.
station_down.materials uses them; MEAN is their average, which it divides out so a tinted wall keeps its colour.

  [YOUTUBE] IQp4yhdicoY (USA Rail Guide, 2022) stills 019 to 034: Richmond's hall under the tracks, cast concrete
            in panels with darker runs below the joints, a ceiling of square panels, buff quarry tiles.
  [PHOTO]   Commons, "Under-track concourse at Richmond station, April 2018"; "North Berkeley station fare lobby
            panorama, March 2018": the same panel joints and quarry tiles.
  [ASSUMED] the panel and tile sizes: 1.0 m form panels with tie holes, 0.6 m ceiling panels, 0.2 m floor tiles.
Run: python3 blender/procedural_textures.py shared
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

OUT = Path(__file__).resolve().parents[1] / "data" / "stations" / "shared" / "tex_proc"
MEAN = 0.80  # the textures' average, linear
PANEL_M, TIE_M = 1.0, 0.25  # form panels, and the tie holes' inset from their corners


def wall() -> np.ndarray:
    """Cast concrete in 1 m form panels: a dark joint round each, four tie holes, grime run down from the joints."""
    import procedural_textures as P  # here, not above: Blender reads MEAN and OUT and has no PIL
    px = 128
    img = P.concrete((2.0, 2.0), px, np.full(3, MEAN), 401, patch=0.07, holes=120, streaks=0.18, grain=0.02)
    h, w = img.shape[:2]
    y, x = (np.mgrid[0:h, 0:w] + 0.5) / px
    fx, fy = x % PANEL_M, y % PANEL_M
    joint = np.minimum(np.minimum(fx, PANEL_M - fx), np.minimum(fy, PANEL_M - fy))
    shade = 1 - 0.45 * np.exp(-(joint * px / 1.2) ** 2)
    dx = np.minimum(np.abs(fx - TIE_M), np.abs(fx - (PANEL_M - TIE_M)))
    dy = np.minimum(np.abs(fy - TIE_M), np.abs(fy - (PANEL_M - TIE_M)))
    shade *= 1 - 0.5 * (dx ** 2 + dy ** 2 < 0.012 ** 2)
    below = np.clip(1 - fy / 0.35, 0, 1) * np.clip(P.noise(h, w, (0.2 * px, 0.01 * px), 402), 0, 2) / 2  # runs below each joint
    return img * (shade * (1 - 0.12 * below))[..., None]


def ceiling() -> np.ndarray:
    """Square acoustic panels in a grid of thin dark bars, a few stained."""
    import procedural_textures as P
    return P.tiles((3, 3), (2.0 / 3, 2.0 / 3), 128, np.full(3, MEAN * 1.05), np.full(3, 0.25), 0.025, 0.0, 0.035, 403, dirt=0.06)


def floor() -> np.ndarray:
    """Quarry tiles in a stretcher bond with grey joints, each tile its own shade, wear in patches."""
    import procedural_textures as P
    return P.tiles((10, 10), (0.20, 0.20), 128, np.full(3, MEAN * 1.04), np.full(3, 0.45), 0.008, 0.5, 0.06, 404, dirt=0.08)


FACE_M = (4.0, 2.0)  # the platform face picture: 4 m along the track, and from FACE_TOP_U down 2 m (pipeline/platform_body.py)
FACE_TOP_U = 1.3  # over the rail's top


def platform_face() -> np.ndarray:
    """The track side of a platform's body: cast concrete in 2 m bays with tie holes, runs from the coping, and
    brake dust and grime thickening toward the trackbed. Absolute colour (not tinted), 512 x 256, wrapping along the track.
      [CABCAM]  yYVpPqd66FA stops at Richmond (t453.5), El Cerrito del Norte, Ashby, Colma: the face under the edge is
                plain grey concrete in deep shadow, darker and browner toward the ballast. No conduit shows on it.
      [PHOTO]   Commons, "Lower platform at 12th Street Oakland City Center, July 2017": the same dark face under the edge.
      [ASSUMED] bays of 2 m, tie holes 0.6 m apart, the grime band's height."""
    import procedural_textures as P
    px = 128
    img = P.concrete(FACE_M, px, P.albedo((128, 126, 120), 0.20), 411, patch=0.09, holes=160, streaks=0.25, grain=0.03)
    h, w = img.shape[:2]
    y, x = (np.mgrid[0:h, 0:w] + 0.5) / px
    u = FACE_TOP_U - y  # height over the rail's top
    bay = np.minimum(x % 2.0, 2.0 - x % 2.0)
    shade = 1 - 0.5 * np.exp(-(bay * px / 1.5) ** 2)
    ties = (np.minimum(x % 0.6, 0.6 - x % 0.6) ** 2 + (np.minimum(u % 0.6, 0.6 - u % 0.6) - 0.0) ** 2) < 0.011 ** 2
    shade *= 1 - 0.45 * ties
    drips = np.clip(P.noise(h, w, (0.8 * px, 0.012 * px), 412), 0, 2) / 2 * np.clip(1 - y / 1.4, 0, 1)
    shade *= 1 - 0.35 * drips
    low = np.clip((0.45 - u) / 0.9, 0, 1) ** 1.3  # grime from about 0.45 m over the rail down to the ballast
    patchy = 1 + 0.25 * np.clip(P.noise(h, w, (0.25 * px, 0.08 * px), 413), -2, 2) / 2
    dust = np.array([0.62, 0.50, 0.40])  # brake dust and oil: a rusty brown
    return img * shade[..., None] * (1 - low[..., None] * patchy[..., None] * (1 - dust) * 1.15).clip(0.2, 1)


CORE_M = 4.0  # the end core picture: 4 m square, wrapping both ways (pipeline/platform_body.py)


def end_core() -> np.ndarray:
    """The sides of the solid core between the tracks past an underground island's end: cast-in-place concrete
    in 2 m bays with lift lines every 1.33 m, tie holes 0.6 m apart and runs down it. 256 x 256, wrapping both ways.
      [CABCAM]  yYVpPqd66FA leaving Ashby (365.5 s) and Downtown Berkeley (379.5 s): past the island each track runs on
                between plain grey concrete walls; the shade toward their feet comes from the points' colours.
      [ASSUMED] the bays, the lifts and the tie holes' spacing."""
    import procedural_textures as P
    px = 64
    img = P.concrete((CORE_M, CORE_M), px, P.albedo((122, 121, 117), 0.20), 421, patch=0.10, holes=180, streaks=0.3, grain=0.03)
    h, w = img.shape[:2]
    y, x = (np.mgrid[0:h, 0:w] + 0.5) / px
    seam = lambda v, every: np.exp(-((np.minimum(v % every, every - v % every) * px / 1.2) ** 2))  # noqa: E731
    shade = (1 - 0.45 * seam(x, 2.0)) * (1 - 0.30 * seam(y, CORE_M / 3))
    ties = (np.minimum(x % 0.6, 0.6 - x % 0.6) ** 2 + np.minimum(y % 0.6, 0.6 - y % 0.6) ** 2) < 0.014 ** 2
    return img * (shade * (1 - 0.45 * ties))[..., None]


def gate_sign() -> np.ndarray:
    """[FILM] Tunnel Vision 8:12.75 (South San Francisco) and 4:54 (San Bruno), the stop at the platform's end: a white sheet with a
    red band, on the gate. The same words as MacArthur's, whose drawing this is."""
    import procedural_textures as P
    import proc_macarthur
    return P.linear(proc_macarthur.danger() * 255)


def images() -> dict[str, np.ndarray]:
    return {"gate_sign": gate_sign(), "hall_wall": wall(), "hall_ceiling": ceiling(), "hall_floor": floor(), "platform_face": platform_face(), "end_core": end_core()}


if __name__ == "__main__":
    for k, v in images().items():
        if k == "gate_sign":
            assert v.shape == (192, 256, 3) and v[20, 20, 0] > 3 * v[20, 20, 1], v.shape  # the red band at the top
            continue
        if k == "end_core":
            assert v.shape[:2] == (256, 256) and 0.12 < v.mean() < 0.3, (v.shape, v.mean())  # linear: 122 of 255 in sRGB is 0.19
            continue
        if k == "platform_face":
            assert v.shape[:2] == (256, 512) and v[:64].mean() > 1.5 * v[-32:].mean(), (v.shape, v[:64].mean(), v[-32:].mean())
            continue
        assert v.shape[0] == v.shape[1] == 256 and abs(v.mean() - MEAN) < 0.08, (k, v.shape, v.mean())
    print("proc_shared self-check passed")
