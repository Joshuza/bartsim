"""How far any point lies from our tracks in the open, as one small picture.

  tools/lidar/.venv/bin/python pipeline/trackside_map.py

Beside the real track the gravel runs from one track to the other and out to the fence or the wall, with weeds in it (Tunnel
Vision film, s -5250 to 1000 and 23500 to 24250). The ground tiles have dry grass right up to the ballast there, so
sim/src/builtWear.js lays gravel over it, and reads from this picture where. A pixel is CELL_M of ground:
  red    metres to the left (over 128) or right of the line midway between our two tracks, times 2. A signed distance is
         nearly straight between two pixels, so 32 m pixels still place it to within half a metre or so;
  green  half the distance between the two tracks, times 8;
  blue   255 where the track lies on the ground or in an open cut, 0 on a bridge, in a tunnel or far from it.
Past the end of our line at Richmond it follows the two tracks into the yard. Without them the gravel stopped along a straight
line across the rails, with dry grass beyond.
Reads  the centrelines (red_line_ground.Line) and data/red_line/corridor/track_*.json. Writes assets/sf/trackside.png
"""
from __future__ import annotations

import json

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

from street_grid import CELL_M, HIGH, OUT, ROOT, SOUTH, WEST, WIDE

SECOND = ROOT / "assets" / "sf" / "centerline_red_toward_millbrae.json"
FAR_M = 48.0  # a pixel this far from the track is not beside it: farther than a pixel's diagonal
YARD_LEADS = [ROOT / "data" / "red_line" / "corridor" / f"track_{n}.json" for n in ("04", "16")]  # ours goes on as 04, with 16 beside it
APART_M = 30.0  # tracks farther apart than this have ground of their own between them (open_air_ground.BETWEEN_M)


def picture(mid: np.ndarray, t: np.ndarray, half: np.ndarray, on_ground: np.ndarray) -> np.ndarray:
    """From points along the line between the tracks, each with its direction, half the tracks' distance and a flag."""
    X, Y = np.meshgrid(WEST + (np.arange(WIDE) + 0.5) * CELL_M, SOUTH + (np.arange(HIGH) + 0.5) * CELL_M)
    cells = np.column_stack([X.ravel(), Y.ravel()])
    far, k = cKDTree(mid).query(cells)
    rel = cells - mid[k]
    side = np.sign(t[k, 0] * rel[:, 1] - t[k, 1] * rel[:, 0])
    rgb = np.stack([np.clip(128 + 2 * side * far, 0, 255), np.clip(8 * half[k], 0, 255), 255 * (on_ground[k] & (far < FAR_M))], -1)
    return (rgb + 0.5).astype(np.uint8).reshape(HIGH, WIDE, 3)[::-1]


def read(img: np.ndarray, at: np.ndarray) -> np.ndarray:
    """The picture at points east and north, blended between pixels as the graphics card does it."""
    col, row = (at[:, 0] - WEST) / CELL_M - 0.5, HIGH - (at[:, 1] - SOUTH) / CELL_M - 0.5
    rgb = np.stack([ndimage.map_coordinates(img[..., c].astype(float), [row, col], order=1) for c in range(3)], -1)
    return np.column_stack([(rgb[:, 0] - 128) / 2, rgb[:, 1] / 8, rgb[:, 2] / 255])


def yard_leads(end: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The track that goes on from our line's end: its points, its direction and how far left of it the track beside it lies."""
    ours, beside = (np.array(json.loads(path.read_text())["points"])[:, 1:3] for path in YARD_LEADS)
    assert np.hypot(*(ours[0] - end)) < 3.0, "the first yard track no longer starts where our line ends"
    t = np.gradient(ours, axis=0)
    t /= np.hypot(*t.T)[:, None]
    rel = beside[cKDTree(beside).query(ours)[1]] - ours
    return ours, t, t[:, 0] * rel[:, 1] - t[:, 1] * rel[:, 0]


def main() -> None:
    import red_line_ground as rg  # noqa: PLC0415
    line = rg.Line()
    # The second track is where trains run southbound, up to 4.85 m from centerline_red_other.
    second = np.array(json.loads(SECOND.read_text())["points"])[:, 1:3]
    away, k = cKDTree(second).query(line.xy)
    rel = second[k] - line.xy
    off = np.where(away < APART_M, line.t[:, 0] * rel[:, 1] - line.t[:, 1] * rel[:, 0], 0.0)
    ground = np.zeros(len(line.s), bool)
    for g in line.data["segments"]:
        if g["kind"] in ("at_grade", "cut"):
            ground |= (line.s >= g["s0"]) & (line.s <= g["s1"])
    yard, yard_t, yard_off = yard_leads(line.xy[-1])
    xy, t, off = np.vstack([line.xy, yard]), np.vstack([line.t, yard_t]), np.r_[off, yard_off]
    ground = np.r_[ground, np.ones(len(yard), bool)]
    left = np.column_stack([-t[:, 1], t[:, 0]])
    img = picture(xy + off[:, None] / 2 * left, t, np.abs(off) / 2, ground)
    # On the ground, the picture must put each track where it is, and nothing where there is none.
    ours, other = read(img, xy[ground]), read(img, (xy + off[:, None] * left)[ground])
    miss = np.abs(np.abs(np.r_[ours[:, 0], other[:, 0]]) - np.r_[ours[:, 1], other[:, 1]])
    print(f"tracks {np.median(miss):.2f} m out on average, {np.quantile(miss, 0.95):.2f} m at most for 95%, {miss.max():.2f} m at worst")
    assert np.quantile(miss, 0.95) < 1.5
    rng = np.random.default_rng(1)
    pick = rng.integers(0, ground.sum(), 60000)
    spots = xy[ground][pick] + rng.uniform(-60, 60, (60000, 2))
    both = np.vstack([xy, xy + off[:, None] * left])
    true = cKDTree(both).query(spots)[0]
    d, w, b = read(img, spots).T
    false_ = (np.abs(np.abs(d) - w) < 4) & (b > 0.5) & (true > 9)
    print(f"gravel laid where no track is: {false_.mean():.2%} of points within 60 m")
    assert false_.mean() < 0.01
    out = OUT.with_name("trackside.png")
    Image.fromarray(img).save(out, optimize=True)
    print(f"wrote {out} ({out.stat().st_size / 1000:.1f} kB)")


if __name__ == "__main__":
    main()
