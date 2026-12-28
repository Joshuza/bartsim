"""Procedural surfaces for Downtown Berkeley station. Run `python3
blender/procedural_textures.py downtown_berkeley`; build_station_downtown_berkeley.py reads
data/stations/downtown_berkeley/tex_proc/.

[CABCAM] BART's 2025 Red Line ride (yYVpPqd66FA) stopped at 376.5 to 377.5 s: dark red-brown brick
with deep joints, smooth pale grey cast ribs, the vault's flat panels with fine dark joints, a polished
cream terrazzo floor, the yellow strip.
[PHOTO] Commons "Bench at Downtown Berkeley station, December 2020.jpg" (the brick in stretcher bond,
the terrazzo's dark and light chips), "Downtown Berkeley BART station platform January 2026 1.jpg" (the
dark concrete beams of the coffered ceiling).
[VISIT] 17 photos (downtown_berkeley_fittings.py): warm tan terrazzo with brown chips and joints in
1.2 m squares, orange-red brick with deep joints, dirty grey piers, tan concrete over the tracks, grey-brown benches.
[DRAWN] the posters on the brick, from the invented set in station_posters_drawn.py; the signs (signs.jpg) from the photos.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_station_downtown_berkeley as B  # noqa: E402
import downtown_berkeley_drawings as Draw  # noqa: E402
import procedural_textures as P  # noqa: E402
import station_posters_drawn as ADS  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "data" / "stations" / "downtown_berkeley" / "tex_proc"
BRICK_M = (0.235, 0.084)  # [VISIT] counted on IMG_4250 flattened: 23 bricks to a bay of 5.4 m, and 2.8 times as long as a course is high


def terrazzo(px_m: float) -> np.ndarray:
    """Warm tan ground with brown, dark and pale chips 5 to 15 mm wide, polished; a thin dark joint every 1.2 m."""
    n = round(B.FLOOR_M * px_m)
    # [PHOTO] a little pinker and less yellow than the first tan, set in scene light
    # [VISIT] IMG_4248: the near floor reads (222, 181, 140) where ours read (226, 210, 187), the same
    # brightness with too little tan; green and blue lowered by the ratio between the two. Still too pale and yellow
    # in the game, (232, 206, 163) against the photo's (221, 180, 139): red, green and blue times 0.80, 0.82 and
    # 0.95, fitted in the game at the platform's middle
    img = np.tile(P.albedo((165, 125, 114), 0.32), (n, n, 1)) * (1 + 0.05 * P.mottle(n, n, px_m, 80))[..., None]
    for seed, size_m, over, colour in ((81, 0.0035, 1.0, (0.18, 0.12, 0.085)), (82, 0.003, 1.35, (0.06, 0.045, 0.035)), (83, 0.004, 1.15, (0.52, 0.46, 0.38))):
        chip = np.clip((P.noise(n, n, (size_m * px_m,) * 2, seed) - over) * 4, 0, 1)[..., None]
        img = img * (1 - 0.8 * chip) + np.array(colour) * 0.8 * chip
    for k in (0, n // 2):
        img[k:k + 1] *= 0.35
        img[:, k:k + 1] *= 0.35
    return img


def vault() -> np.ndarray:
    """One panel of the vault, 2.4 m square, smooth, with a fine dark joint along two of its sides. [VISIT] tan concrete, [CABCAM] pale grey:
    between the two, as both lights tint it."""
    # [VISIT] less orange, set in scene light against the photos; the finished model also has its baked light
    # times 3.0 here (x3.2 ribs, x1.5 slab edge, x1.8 ceiling), which a bake has to give by its lamps
    img = P.concrete((2.4, 2.4), 160, P.albedo((161, 161, 160), 0.42), 88, patch=0.14, holes=25, grain=0.02)
    img[:3], img[:, :3] = img[:3] * 0.4, img[:, :3] * 0.4
    return img


def coffer_lit() -> np.ndarray:
    """[VISIT] a lit coffer from below, 1.1 m along the track (the width) by 1.65 m: white by the lamp in its middle, less
    so down the slopes, with the folds between the slopes showing."""
    y, x = (np.mgrid[0:192, 0:128] + 0.5) / np.array([192, 128])[:, None, None]
    along, across = np.abs(x - 0.5) * 2, np.clip(np.abs(y - 0.5) * 2, 0, 1)
    glow = 0.42 + 0.58 * np.exp(-((along / 0.55) ** 2)) * (1 - 0.35 * across ** 3)
    end = across > 0.70 + 0.30 * along  # the two short slopes get less of it
    return np.array([0.95, 0.93, 0.86]) * (np.where(end, 0.72, 1.0) * glow)[..., None]


def slats() -> np.ndarray:
    """[PHOTO] "Stairs at Downtown Berkeley station, June 2019": the concourse's ceiling of cream boards that run along the
    station, about 11 to the metre with dark gaps between them. 1 m square."""
    px = 512
    across = (np.arange(px) / px * 10) % 1.0
    board = P.albedo((204, 200, 188), 0.50)[None, :] * np.where(across < 0.72, 1.0, 0.05)[:, None]
    return np.repeat(board[:, None, :], 64, axis=1)


# The photos are phone pictures, warmed and brightened by the phone, and the game's film look adds contrast and colour of its
# own: colours here stay a little duller than the photos, and were set by the ratios inside one picture.
def images() -> dict[str, np.ndarray]:
    posters = np.hstack([ADS.poster(k + 5, 496, 380) for k in range(B.POSTERS)])
    return {
        "floor": terrazzo(160),
        "brick": P.tiles((8, 12), BRICK_M, 160, P.albedo((121, 86, 75), 0.125), P.albedo((50, 40, 35), 0.03), 0.012, 0.5, 0.09, 82),
        "edge": P.tiles((8, 24), BRICK_M, 160, P.albedo((108, 81, 75), 0.125), P.albedo((50, 40, 35), 0.03), 0.012, 0.5, 0.14, 94),  # [CABCAM] 2025: the platform slab's brick face; 2 m high in station_open.platform_slab
        "cast": P.concrete((3.0, 3.0), 128, P.albedo((147, 143, 138), 0.24), 83, patch=0.14, holes=30, streaks=0.16, grain=0.02),
        "vault": vault(),
        "coffer_lit": coffer_lit(),
        "bench": P.concrete((1.5, 0.75), 160, P.albedo((150, 138, 118), 0.20), 90, patch=0.16, holes=40, grain=0.03),
        "plinth": P.concrete((1.5, 0.75), 160, P.albedo((186, 168, 144), 0.28), 91, patch=0.10, holes=30, grain=0.04),
        "arch": P.concrete((3.0, 3.0), 128, P.albedo((160, 160, 158), 0.32), 92, patch=0.09, holes=20, grain=0.05),
        "band": P.concrete((2.0, 2.0), 128, P.albedo((184, 168, 146), 0.30), 93, patch=0.10, holes=30, grain=0.04),
        "signs": P.linear(Draw.signs()),
        "slats": slats(),
        "posters": P.linear(posters * 255),
        "concrete": P.concrete((3.0, 1.5), 128, P.albedo((140, 138, 130), 0.20), 89, patch=0.10, holes=40, streaks=0.06),
        "ceiling": P.concrete((2.0, 2.0), 128, P.albedo((86, 89, 90), 0.10), 84, patch=0.05, holes=20, grain=0.02),
        "coping": P.concrete((0.6, 0.15), 512, P.albedo((200, 190, 166), 0.40), 85, patch=0.05, holes=40),
        "tactile": P.tactile(700, P.albedo((242, 170, 50), 0.42), 86),
        "door_tile": P.door_tile(700, P.albedo((60, 60, 62), 0.05), 87),
    }
