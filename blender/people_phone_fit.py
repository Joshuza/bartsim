"""Where a person's phone goes in each clip that holds one: the least move of the phone, in its own
frame, that leaves no skin inside it and its near end past the sleeve's edge. build_people_rocketbox.py keys the move
on the phone's bone. Plain numpy, so it runs (and checks itself) outside Blender too: python3 people_phone_fit.py

The phone's frame: x across its width, y along its length from the wrist to the fingers, z out of its screen; the
phone is the box |x| < W/2, |y| < L/2, |z| < T/2 about its middle, with a camera bump on its back (people_props.py
PHONE_BUMP_M). Skin points come labelled with the part that moves them most: "finger", "thumb", a bone of the right
arm, or anything else (the head, the chest, the other hand)."""
from __future__ import annotations

import numpy as np

TOUCH = 0.0005  # skin this far inside the phone's faces only touches it
EPS = 1e-7  # rounding: the points the phone rests on lie on its faces
CUFF_CLEAR = 0.003  # the phone's near end stays this far past the sleeve's edge
OTHER_CLEAR = 0.002  # and this far from the head or the other hand, which move against the hand between sampled frames
SLEEVE = ("RightForeArm", "RightForeArmTwist")
RIGHT_ARM = ("finger", "thumb", "RightHand", *SLEEVE)
TILTS = np.radians(np.arange(-20, 20.1, 5))
SLIDE_ALONG = np.arange(-0.01, 0.0401, 0.0025)
SLIDE_ACROSS = np.arange(-0.03, 0.0301, 0.0025)
GRID_M, RISE_M = 0.0025, 0.0005  # the search's cells: as wide as a step of the slides, and this fine in height
LOW_M, HIGH_M, LIFTS = -0.012, 0.052, np.arange(0.0, 0.0401, RISE_M)  # the heights it looks at, and the lifts it tries
RETRIES = 60  # answers of the search tried on every point, the least movement first
PUSHES = np.arange(0.0, 0.0401, 0.005)  # how far the hand may be moved off what is over the screen, in steps


def tilt(a: float, b: float) -> np.ndarray:
    """A turn of the phone about its across axis by a, then about its length by b."""
    ca, sa, cb, sb = np.cos(a), np.sin(a), np.cos(b), np.sin(b)
    rx = np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]])
    ry = np.array([[cb, 0, sb], [0, 1, 0], [-sb, 0, cb]])
    return rx @ ry


def lowest_lift(z: np.ndarray, thick: float) -> float:
    """The least lift dz >= 0 of the phone (dz - thick/2 to dz + thick/2) that holds none of the heights z: it rests on
    the highest point below it, and the points above its screen may stay there."""
    dz, z = 0.0, np.sort(z)
    while True:
        low, high = np.searchsorted(z, dz - thick / 2 + TOUCH + EPS), np.searchsorted(z, dz + thick / 2 - TOUCH - EPS)
        if low >= high:
            return dz
        dz = z[high - 1] + thick / 2 - TOUCH


def lift(q: np.ndarray, arm: np.ndarray, dx: float, dy: float, size: tuple, bump: tuple) -> tuple:
    """For the phone slid by (dx, dy) over skin q (in its turned frame): which points lie over it and over its bump,
    and the least lift that holds none of the right arm's. Under the bump the back is lower by its depth."""
    w, length, thick = size
    ix, iy, bw, bl, depth = bump
    x, y = q[:, 0] - dx, q[:, 1] - dy
    foot = (np.abs(x) < w / 2 - TOUCH) & (np.abs(y) < length / 2 - TOUCH)
    under = (np.abs(x - (w / 2 - ix)) < bw / 2 - TOUCH) & (np.abs(y - (length / 2 - iy)) < bl / 2 - TOUCH)
    z = q[:, 2] + np.where(under, depth, 0.0)
    return foot, under, lowest_lift(z[foot & arm], thick)


def place(q: np.ndarray, arm: np.ndarray, sleeve: np.ndarray, dx: float, dy: float, size: tuple, bump: tuple) -> tuple:
    """For the phone slid by (dx, dy): its least lift, and whether there it holds no skin, went up through nothing but
    the right arm, and its near end is past the sleeve's edge."""
    w, length, thick = size
    depth = bump[4]
    foot, under, dz = lift(q, arm, dx, dy, size, bump)
    z = q[:, 2] - dz
    if np.any(foot & (np.abs(z) < thick / 2 - TOUCH - EPS)):
        return dz, False  # skin inside it
    if np.any(foot & ~arm & (np.abs(z) < thick / 2 + OTHER_CLEAR)):
        return dz, False  # the head too near it
    if np.any(under & (z > -thick / 2 - depth + TOUCH + EPS) & (z < thick / 2 - TOUCH - EPS)):
        return dz, False  # skin inside the bump
    if np.any(foot & (z < -thick / 2) & (q[:, 2] > -thick / 2 + TOUCH) & ~arm):
        return dz, False  # it went up through the head or the other hand
    beside = sleeve & (np.abs(q[:, 0] - dx) < w / 2) & (np.abs(z) < thick / 2 + 0.004)
    if beside.any() and -length / 2 - (q[beside, 1] - dy).max() < CUFF_CLEAR:
        return dz, False  # the sleeve's edge over its end
    return dz, True


def free(columns: np.ndarray, low: np.ndarray, high: np.ndarray) -> np.ndarray:
    """For counts of points by height (last axis), whether none lies from low to high, for each pair of the two."""
    total = np.concatenate([np.zeros((*columns.shape[:-1], 1), int), np.cumsum(columns, axis=-1)], axis=-1)
    at = [np.clip(np.round((h - LOW_M) / RISE_M).astype(int), 0, columns.shape[-1]) for h in (low, high)]
    return total[..., at[1]] - total[..., at[0]] <= 0


def search(q: np.ndarray, arm: np.ndarray, sleeve: np.ndarray, size: tuple, bump: tuple) -> list:
    """For skin q in one turn of the phone: (lift + movement, dx, dy) of the slides that look clear, all slides at once
    on a grid of cells. The least lift of each slide is the first at which the phone's own height is free."""
    w, length, thick = size
    ix, iy, bw, bl, depth = bump
    left, near = SLIDE_ACROSS[0] - w / 2 - 0.0045, SLIDE_ALONG[0] - length / 2 - 0.0065
    left, near = np.floor(left / GRID_M) * GRID_M, np.floor(near / GRID_M) * GRID_M
    shape = (round(-2 * left / GRID_M), round((SLIDE_ALONG[-1] + length / 2 - near) / GRID_M) + 2, round((HIGH_M - LOW_M) / RISE_M))
    cell = np.floor((q - [left, near, LOW_M]) / [GRID_M, GRID_M, RISE_M]).astype(int)
    inside = (cell[:, 0] >= 0) & (cell[:, 0] < shape[0]) & (cell[:, 1] >= 0) & (cell[:, 2] >= 0) & (cell[:, 2] < shape[2])
    cell[:, 1] = np.minimum(cell[:, 1], shape[1] - 1)  # a sleeve past the far end counts too

    def over(which: np.ndarray, x0: float, x1: float, y0: float, y1: float) -> np.ndarray:
        """Counts by height over a rectangle of the phone, for every slide: [across, along, height]."""
        flat = np.ravel_multi_index(cell[which & inside].T, shape)
        total = np.bincount(flat, minlength=np.prod(shape)).reshape(shape).cumsum(0).cumsum(1)
        total = np.pad(total, ((1, 0), (1, 0), (0, 0)))
        a, b = (np.clip(np.round((SLIDE_ACROSS + v - left) / GRID_M).astype(int), 0, shape[0]) for v in (x0, x1))
        c, d = (np.clip(np.round((SLIDE_ALONG + v - near) / GRID_M).astype(int), 0, shape[1]) for v in (y0, y1))
        return total[b][:, d] - total[a][:, d] - total[b][:, c] + total[a][:, c]

    half, body = thick / 2, (-w / 2, w / 2, -length / 2, length / 2)
    back = (w / 2 - ix - bw / 2, w / 2 - ix + bw / 2, length / 2 - iy - bl / 2, length / 2 - iy + bl / 2)
    skin, other = over(arm, *body), over(~arm, *body)
    clear = free(skin, LIFTS - half + TOUCH, LIFTS + half - TOUCH)
    clear &= free(over(arm, *back), LIFTS - half - depth + TOUCH, LIFTS + half - TOUCH)
    first = clear.argmax(-1)  # the phone rests there; higher places it could go to are not looked at
    clear &= free(other, np.full(LIFTS.shape, -half + TOUCH), LIFTS + half + OTHER_CLEAR)  # nor through the head
    clear &= free(over(sleeve, -w / 2, w / 2, -length / 2 - CUFF_CLEAR, 1.0), LIFTS - half - 0.004, LIFTS + half + 0.004)
    good = np.take_along_axis(clear, first[..., None], -1)[..., 0]
    return [(3 * LIFTS[first[i, j]] + abs(SLIDE_ACROSS[i]) + abs(SLIDE_ALONG[j]), SLIDE_ACROSS[i], SLIDE_ALONG[j])
            for i, j in np.argwhere(good)]


def fit(points: np.ndarray, parts: np.ndarray, size: tuple, bump: tuple) -> dict | None:
    """The tilt (up to 20 degrees each way about its width and its length), the slide and then the least lift of the
    phone that leaves no skin inside it, nothing but the right arm passed through on the way up, and its near end past
    the sleeve's edge; the least lift and movement win. points: skin in the phone's frame, from every sampled frame of
    the clip. The search is on a grid, so its answers are tried on the points themselves, the best first. Returns
    {"turn": 3x3, "move": (dx, dy, dz), "tilt_deg"}, a point u of the phone going to turn @ (u + move), or None."""
    arm, sleeve = np.isin(parts, RIGHT_ARM), np.isin(parts, SLEEVE)
    found = []
    for a in TILTS:
        for b in TILTS:
            some = search(points @ tilt(a, b), arm, sleeve, size, bump)
            found += [(cost + 0.01 * (abs(a) + abs(b)), a, b, dx, dy) for cost, dx, dy in some]
    for _, a, b, dx, dy in sorted(found)[:RETRIES]:
        turn = tilt(a, b)
        dz, clear = place(points @ turn, arm, sleeve, dx, dy, size, bump)
        if clear:
            return {"turn": turn, "move": (float(dx), float(dy), float(dz)),
                    "tilt_deg": (round(float(np.degrees(a))), round(float(np.degrees(b))))}
    return None


def one_a_cell(points: np.ndarray, parts: np.ndarray) -> tuple:
    """One point for each cell and part: the frames of a clip lay the same skin over itself."""
    kinds, kind = np.unique(parts, return_inverse=True)
    cell = np.round(points / RISE_M).astype(np.int64) + 1000
    key = ((kind * 2000 + cell[:, 0]) * 2000 + cell[:, 1]) * 2000 + cell[:, 2]
    keep = np.unique(key, return_index=True)[1]
    return points[keep], parts[keep]


def fit_pushed(points: np.ndarray, parts: np.ndarray, size: tuple, bump: tuple) -> dict | None:
    """As fit, after the least push of the hand (with the phone) away from what lies over the screen: at a call the
    clip holds the hand 1 to 3 cm from the head, too near for a phone between them. Adds "push" in metres, along -z."""
    points, parts = one_a_cell(points, parts)
    other = ~np.isin(parts, RIGHT_ARM)
    for push in PUSHES:
        got = fit(points + np.outer(other * push, (0.0, 0.0, 1.0)), parts, size, bump)
        if got is not None:
            return {**got, "push": float(push)}
    return None


if __name__ == "__main__":
    size, bump = (0.071, 0.147, 0.008), (0.019, 0.020, 0.026, 0.028, 0.0016)
    xs, ys = np.meshgrid(np.linspace(-0.03, 0.03, 13), np.linspace(-0.06, 0.06, 25))
    palm = np.stack([xs.ravel(), ys.ravel(), np.full(xs.size, 0.001)], axis=1)
    hand = np.array(["RightHand"] * len(palm))
    # a palm 5 mm into the phone's back and a thumb over its screen: the phone lifts clear, its bump too
    got = fit(np.concatenate([palm, [[0.0, 0.0, 0.012]]]), np.append(hand, "thumb"), size, bump)
    assert got is not None and got["tilt_deg"] == (0, 0), got
    assert abs(got["move"][2] - (0.001 + 0.004 + 0.0016 - TOUCH)) < 1e-9, got["move"]
    # a head just over the palm: the phone may not go up through it, but the hand moved off it makes room
    head = np.array([[x, y, 0.006] for x in np.linspace(-0.04, 0.04, 17) for y in np.linspace(-0.08, 0.08, 33)])
    pts, parts = np.concatenate([palm, head]), np.append(hand, ["Head"] * len(head))
    assert fit(pts, parts, size, bump) is None
    got = fit_pushed(pts, parts, size, bump)
    assert got is not None and 0 < got["push"] <= 0.01, got
    print("people_phone_fit: checks pass")
