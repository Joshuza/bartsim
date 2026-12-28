"""One plain light for thin strips that a light bake has left blotchy.

A strip about a pixel of the light picture wide shows the light of whatever lies beside it in the picture: white patches on
the black rubber round a doorway, black ones on a window's frame. A strip that curves is just as thin, though the
box round it is wide, so its width is measured as twice its area over its outline. Every blotchy strip gets one single point
of the picture, from a sound face that lies near, has its colour and, where there is one, looks its way.

Plain numpy, so that it also works on a finished model outside Blender.

    python3 blender/legacy_even_light.py        runs the self-check
"""
from __future__ import annotations

import numpy as np

THIN = 1.6  # pixels
BLOTCHY = 35 / 255  # how far the light on one thin strip may spread
SAME_COLOUR = 0.03  # of 1, in each channel
SAME_WAY = 0.7  # the cosine between two normals
UNLIT = 0.3  # a face with less light than this share of its own colour was missed by the bake or stands in a closed gap
NEAREST = 12  # sound faces whose middle light the strip gets
TRIES = np.random.default_rng(1).dirichlet((1, 1, 1), 20)  # points spread over a triangle


def picked(picture: np.ndarray, uv: np.ndarray) -> np.ndarray:
    h, w = picture.shape[:2]
    return picture[np.minimum((uv[..., 1] % 1 * h).astype(int), h - 1), np.minimum((uv[..., 0] % 1 * w).astype(int), w - 1)]


def cross(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def strip_widths(uv: np.ndarray, island: np.ndarray, size: int) -> tuple[np.ndarray, np.ndarray]:
    """Each island's area and mean width in pixels. An edge that two triangles of an island share is not its outline."""
    p = np.round(uv * size, 3)
    area = np.bincount(island, np.abs(cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])) / 2)
    ends = np.stack([p, np.roll(p, -1, 1)], 2).reshape(-1, 2, 2)
    swap = (ends[:, 0, 0] > ends[:, 1, 0]) | ((ends[:, 0, 0] == ends[:, 1, 0]) & (ends[:, 0, 1] > ends[:, 1, 1]))
    ends[swap] = ends[swap][:, ::-1]
    owner = np.repeat(island, 3)
    _, which, times = np.unique(np.column_stack([owner, ends.reshape(-1, 4)]), axis=0, return_inverse=True, return_counts=True)
    outline = np.bincount(owner, np.linalg.norm(ends[:, 1] - ends[:, 0], axis=1) * (times[which.reshape(-1)] == 1))
    return area, 2 * area / np.maximum(outline, 1e-9)


def even_points(corners: np.ndarray, uv: np.ndarray, colour: np.ndarray, island: np.ndarray, light: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """For triangles (n x 3 corners x 3), their light UVs (n x 3 x 2), colours (n x 3) and island numbers from 0: which triangles
    are blotchy, and for each triangle the one point of the light picture (rows counted as v grows) that a blotchy one takes."""
    area, width = strip_widths(uv, island, light.shape[0])
    glow = picked(light, np.einsum("sk,tkc->tsc", TRIES, uv)).mean(2)
    order = np.argsort(island, kind="stable")
    parts = np.split(order, np.cumsum(np.bincount(island))[:-1])
    spread = np.array([np.subtract(*np.percentile(glow[p], (95, 5))) for p in parts])
    blotchy = (width < THIN) & (area > 0.01) & (spread > BLOTCHY)
    ways = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    ways /= np.maximum(np.linalg.norm(ways, axis=1), 1e-12)[:, None]
    middles, points = corners.mean(1), uv.mean(1)
    # a face is a sound source when it is lit, evenly all over it and right round the point a strip would take
    step = 1 / light.shape[0]
    near = picked(light, points[:, None] + step * np.array([(x, y) for x in (-1, 0, 1) for y in (-1, 0, 1)])).mean(2)
    sound = np.flatnonzero(~blotchy[island] & (np.ptp(near, axis=1) < BLOTCHY / 2) & (np.ptp(glow, axis=1) < BLOTCHY)
                           & (near.min(1) > UNLIT * colour.mean(1)))
    taken = np.zeros_like(points)
    for i in np.flatnonzero(blotchy):
        own = parts[i]
        like = sound[np.abs(colour[sound] - np.median(colour[own], axis=0)).max(1) < SAME_COLOUR]
        way = ways[own].mean(0)
        same_way = like[ways[like] @ way > SAME_WAY * np.linalg.norm(way)]
        like = same_way if len(same_way) >= NEAREST else like
        if not len(like):
            blotchy[i] = False
            continue
        close = like[np.argsort(((middles[like] - middles[own].mean(0)) ** 2).sum(1))[:NEAREST]]
        level = picked(light, points[close]).mean(1)
        taken[own] = points[close[np.argmin(np.abs(level - np.median(level)))]]
    return blotchy[island], taken


def self_check() -> None:
    size, y, x = 64, *np.mgrid[0:64, 0:64]
    light = np.where((x + y) // 8 % 2, 0.9, 0.1)[..., None].repeat(3, 2)  # blotches along the slanted strip
    light[:, :16] = 0.5
    light[8:12, 16:20] = 0.0  # a face the bake has missed, next to the strip
    flat = [((0.02 + d, 0.1, 0), (0.2 + d, 0.1, 0), (0.2 + d, 0.6, 0)) for d in np.arange(NEAREST) / 1000]
    strip = [((0.4, 0.4, 0), (0.9, 0.9, 0), (0.91, 0.9, 0)), ((0.4, 0.4, 0), (0.91, 0.9, 0), (0.41, 0.4, 0))]
    unlit = [((0.27, 0.14, 0), (0.29, 0.14, 0), (0.29, 0.17, 0))] * NEAREST
    corners = np.array(flat + unlit + strip)
    uv = corners[..., :2].copy()
    island = np.array([*range(2 * NEAREST), 2 * NEAREST, 2 * NEAREST])
    blotchy, taken = even_points(corners, uv, np.ones((len(uv), 3)), island, light)
    assert blotchy.tolist() == [False] * 2 * NEAREST + [True, True], "the slanted strip alone is mended"
    assert (taken[-1] == taken[-2]).all() and picked(light, taken[-1:])[0, 0] == 0.5, "with one light, that of the sound faces"
    print("legacy_even_light: ok")


if __name__ == "__main__":
    self_check()
