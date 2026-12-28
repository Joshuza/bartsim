"""The check that no tunnel part stands where a train runs or inside the other track's bore.

Imported by blender/build_tunnels.py and blender/build_transbay_tube.py, which fail their build
on any hit, as track_casts.py fails the open-air builds. Every vertex of the built chunks is
placed in the frame of the nearest point of each track (along, left, up from the rail) and fails
when it is
  inside a train's dynamic envelope: closer to the track's centre than the car's half width at
    that height (the Fleet of the Future outline below) plus CLEAR_M, plus how far a car swings
    out on the curve there; or
  inside the other track's bore: nearer the other bore's centre than its clear radius BORE_R,
    where the other track is in a bore, and where it could be seen there: above the slab and
    outside the walkway (the second bore must never show inside the first).
Runs in plain Python with numpy; `python3 blender/tunnel_clearance.py` runs the self-check.
"""
from __future__ import annotations

import functools

import numpy as np

from tunnel_common import BORE_LEFT, BORE_R, BORE_UP, BOX_LEFT, FLOOR, WALK_EDGE, WALK_TOP, Track

# The Fleet of the Future car's half width (m) by height above the rail, 0.1 m bands from LOWEST_M,
# the widest point of the D and E car models in each band with the doors pushed out as far as they
# open (sim/scripts/clearance.mjs carOutline(), from assets/train/fotf_d_car.glb and fotf_e_car.glb;
# bart.gov "System Facts": 126 in at the carbody, 130 in over the closed doors, which push out 2 cm).
LOWEST_M = 0.3  # below this are rails, third rail and trucks (clearance.mjs LOWEST_M)
CAR_HALF = (1.32, 1.32, 1.36, 1.42, 1.50, 1.53, 1.57, 1.55, 1.61, 1.64, 1.65, 1.67, 1.68, 1.62,
            1.67, 1.66, 1.64, 1.63, 1.60, 1.59, 1.57, 1.56, 1.54, 1.52, 1.49, 1.48, 1.48, 1.41, 1.24, 0.26)
CLEAR_M = 0.05  # the least gap allowed (clearance.mjs CLEAR_M)
# The other track can have a box of its own beside ours from this far over: the shared wall, a car's half width and the gap.
TWIN_FROM_M = BOX_LEFT + 0.05 + max(CAR_HALF) + CLEAR_M
TRUCK_SPAN_M, CAR_LENGTH_M = 15.24, 21.34  # truck centres and coupler faces (clearance.mjs specs)
STEP_M = 0.5  # track sample spacing for the nearest-point search
BATCH = 4000


@functools.cache
def frames(track: Track) -> dict:
    """Track samples every STEP_M with their tangent, left and up, and the car's swing there:
    mid-car toward the inside of a curve by TRUCK_SPAN^2 / 8R, the car ends out by
    (CAR_LENGTH^2 - TRUCK_SPAN^2) / 8R; the larger is taken on both sides."""
    s = np.arange(track.s[0], track.s[-1], STEP_M)
    p = track.pos(s)
    t = track.pos(np.minimum(s + 1, track.s[-1])) - track.pos(np.maximum(s - 1, track.s[0]))
    t /= np.linalg.norm(t, axis=1)[:, None]
    left = np.column_stack([-t[:, 1], t[:, 0], np.zeros(len(s))])
    left /= np.linalg.norm(left, axis=1)[:, None]
    heading = np.unwrap(np.arctan2(t[:, 1], t[:, 0]))
    curvature = np.abs(np.gradient(heading, s))
    curvature = np.maximum.reduce([np.roll(curvature, k) for k in range(-20, 21)])  # the worst within a car length
    swing = max(TRUCK_SPAN_M ** 2, CAR_LENGTH_M ** 2 - TRUCK_SPAN_M ** 2) / 8 * curvature
    return {"s": s, "p": p, "t": t, "left": left, "up": np.cross(t, left), "swing": swing}


def walk_setback(track: Track, s: np.ndarray | float) -> np.ndarray:
    """How far the walkway's edge moves back from WALK_EDGE at s so a car swinging on the curve
    there clears it by CLEAR_M (and 1 cm): 0 on straights and gentle curves, up to 0.15 m on the
    tightest (131 m at 24th St). Tunnels are built wider on curves for the same reason."""
    f = frames(track)
    half = CAR_HALF[int((WALK_TOP - LOWEST_M) / 0.1)] + CLEAR_M + 0.01
    return np.maximum(half + np.interp(s, f["s"], f["swing"]) - WALK_EDGE, 0.0)


def local(f: dict, co: np.ndarray) -> tuple[np.ndarray, ...]:
    """(s, along, left, up, index) of each vertex in the frame of its nearest track sample."""
    near = np.flatnonzero(np.all((f["p"] > co.min(0) - 8) & (f["p"] < co.max(0) + 8), axis=1))
    if not len(near):
        return (np.zeros(0),) * 5
    out = []
    pp = f["p"][near]
    for part in np.array_split(co, max(1, len(co) // BATCH)):
        d2 = (part ** 2).sum(1)[:, None] + (pp ** 2).sum(1)[None] - 2 * part @ pp.T
        k = near[d2.argmin(1)]
        rel = part - f["p"][k]
        out.append((f["s"][k], np.einsum("ij,ij->i", rel, f["t"][k]), np.einsum("ij,ij->i", rel, f["left"][k]),
                    np.einsum("ij,ij->i", rel, f["up"][k]), k))
    return tuple(np.concatenate(c) for c in zip(*out))


def envelope_hits(f: dict, co: np.ndarray) -> np.ndarray:
    """Which vertices stand inside the train's dynamic envelope on this track."""
    s, along, left, up, k = local(f, co)
    if not len(s):
        return np.zeros(0, bool)
    band = np.floor((up - LOWEST_M) / 0.1).astype(int)
    ok = (band >= 0) & (band < len(CAR_HALF)) & (np.abs(along) < STEP_M)
    half = np.asarray(CAR_HALF)[np.clip(band, 0, len(CAR_HALF) - 1)] + CLEAR_M + f["swing"][k]
    return ok & (np.abs(left) < half)


def bore_hits(f: dict, bored: list[tuple[float, float]], co: np.ndarray) -> np.ndarray:
    """Which vertices stand inside this track's clear bore, where it is in a bore (bored: [(s0, s1)])."""
    s, along, left, up, _ = local(f, co)
    if not len(s):
        return np.zeros(0, bool)
    inside = np.any([(s > a + 0.5) & (s < b - 0.5) for a, b in bored], axis=0) if bored else np.zeros(len(s), bool)
    return inside & (np.abs(along) < STEP_M) & (np.hypot(left - BORE_LEFT, up - BORE_UP) < BORE_R - 0.01) & shows(left, up)


def shows(left: np.ndarray, up: np.ndarray) -> np.ndarray:
    """Whether a point inside a bore could be seen from its train: above the track slab and not
    inside the walkway's block (downtown Oakland's lower-level bore passes under ours)."""
    return (up > FLOOR) & ~((left > WALK_EDGE) & (up < WALK_TOP))


def check(meshes: list[tuple[str, np.ndarray]], own: Track, far: Track | None = None,
          far_bored: list[tuple[float, float]] = ()) -> list[str]:
    """Readable lines, one per mesh and kind of hit, for every vertex (world coordinates) inside
    either track's envelope or inside the far track's bore. Empty when all is clear."""
    tracks = [("own", frames(own))] + ([("other", frames(far))] if far is not None else [])
    found = []

    def where(f: dict, co: np.ndarray, hit: np.ndarray) -> str:
        s, _, left, up, k = local(f, co[hit])
        return (f"s {s.min():.0f} to {s.max():.0f}, {left.min():.2f} to {left.max():.2f} m left, {up.min():.2f} to {up.max():.2f} m up"
                f" (car swing there {f['swing'][k].max():.2f} m)")
    for name, co in meshes:
        for which, f in tracks:
            if len(hit := np.flatnonzero(envelope_hits(f, co))):
                found.append(f"{name}: {len(hit)} vertices in the {which} track's train envelope, {where(f, co, hit)}")
        if far is not None and len(hit := np.flatnonzero(bore_hits(tracks[1][1], list(far_bored), co))):
            found.append(f"{name}: {len(hit)} vertices inside the other track's bore, {where(tracks[1][1], co, hit)}")
    return found


def bored_spans(sections: list[dict]) -> list[tuple[float, float]]:
    return [(r["s0"], r["s1"]) for r in sections if r["kit"] in ("steel", "concrete")]


def demo() -> None:
    """Two straight tracks 7.32 m apart: a ring round our bore is clear; the same ring with the
    tracks 5 m apart reaches into the other bore; a ring at 1.5 m radius cuts the envelope."""
    a = Track.straight(200)

    def ring(radius: float) -> np.ndarray:
        ang = np.linspace(0, 2 * np.pi, 64)
        return np.column_stack([-(BORE_LEFT + radius * np.cos(ang)), np.full(64, 100.0), BORE_UP + radius * np.sin(ang)])

    def beside(gap: float) -> Track:  # the other track runs the other way, so its left is toward ours
        return Track(a.s, (a.xyz + [-gap, 0, 0])[::-1])

    outer = ring(BORE_R + 0.2)
    assert not check([("ring", outer)], a, beside(7.32), [(0, 200)])
    assert any("other track's bore" in line for line in check([("ring", outer)], a, beside(5.0), [(0, 200)]))
    assert any("train envelope" in line for line in check([("ring", ring(1.5))], a))
    print("tunnel_clearance self-check passed")


if __name__ == "__main__":
    demo()
