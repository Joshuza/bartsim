"""The shape of a crossover: the short track that lets a train change from one track to the one beside it.

A crossover is two turnouts back to back. Each has switch points (two tapered rails that steer the wheels), a frog
(where one rail crosses another, with a gap for the wheel flanges and a short wing rail either side) and two guard
rails, which hold the far wheels while the near ones cross the gap. build_crossovers.py places it and exports it.

Every point here is (s, l, u): metres along our track, metres left of its centre, metres over its top of rail. The two
tracks' own rails are drawn by their own models, so nothing of theirs is drawn again: the crossover's rails lie
RAIL_DROP_M lower and its concrete BED_DROP_M lower, hidden where they run inside the other track's.

Plain numpy, so it checks itself without Blender:  python3 blender/crossover_shapes.py

  [BFS]    BART Facilities Standards, Standard Specifications R3.2.3: 34 11 23 special trackwork (turnouts have frogs,
           guard rails, plates and an Alstom GM4000A switch machine); 34 24 13 1.03 H, end approaches "ramp the
           collector shoe from one elevation in full contact to another elevation out of contact with the contact rail"
  [CABCAM] BART's 2025 Cab Cam (yYVpPqd66FA) at 256 s (West Oakland) and 425 s (El Cerrito del Norte): the outer cover
           boards run on past the switches, and a short third rail between the tracks stops either side of them
  ASSUMED  marks a size with no public figure
"""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

import track_open_air
import track_switch

Point = tuple[float, float, float]
Line = list[tuple[float, float]]  # (s, l) along a rail, s rising
Spacing = Callable[[np.ndarray], np.ndarray]  # metres from our track to the other, by our s

# Sections and heights as blender/build_track.py, which cites them (it builds when imported, so they are repeated).
IN = 0.0254
GAUGE, HEAD, BASE, WEB, RAIL_H = 66 * IN, 2.65625 * IN, 5.5 * IN, 0.625 * IN, 6.8125 * IN
RAIL_L = (GAUGE + HEAD) / 2  # a rail's middle from its track's
RAIL_SEAT, TIE_DEPTH, TIE_WIDTH, TIE_HALF = -RAIL_H - 0.010, 0.20, 0.28, 1.41
PITCH = 30 * IN  # fastenings and ties
FASTENER_L, FASTENER_HALF_W = 0.18, 0.18
PLINTH_TOP, PLINTH_HALF_W, INVERT = -RAIL_H - 0.04, 0.25, -0.42
BALLAST_TOP, BALLAST_HALF_W = RAIL_SEAT - 0.03, 1.75
CONTACT_L, CONTACT_TOP, CONTACT_W, CONTACT_H = GAUGE / 2 + 26 * IN, 6 * IN, 0.09, 0.11
POST_PITCH = 120 * IN

RAIL_DROP_M, BED_DROP_M = 0.006, 0.020  # under the two tracks' own rails and beds; the web copy rounds to 3.5 mm
STEP_M = 2.5  # between the cross-sections of a swept rail: its curve strays 2 mm from the chord at most
# Lead (points to frog) in frog numbers times the gauge: No. 10 comes to 26.8 m. ASSUMED, between common No. 10 leads.
# With it OSM's lengths give No. 10 before West Oakland, No. 15 south of MacArthur and about No. 8 at del Norte.
LEAD = 1.6
BLADE = 0.594  # length of the switch points per frog number: 19 ft 6 in at No. 10 (a common length, ASSUMED)
THROW_M = 4.75 * IN  # how far the open point stands off its stock rail (the usual throw, ASSUMED)
FLANGEWAY = HEAD + 1.875 * IN  # rail middle to rail middle across the gap for a flange (the usual 1 7/8 in, ASSUMED)
FLARE_M, FLARE_OUT = 0.5, 0.05  # the ends of wing and guard rails bend away
WING_END = 0.25  # a wing rail runs on until the two crossing rails are this far apart
GUARD_HALF_M = 2.2  # ASSUMED: guard rails 4.4 m long, their middle opposite the frog
RAMP_M, RAMP_DROP, COVER_SHORT_M = 1.5, 0.08, 0.6  # the third rail's end approach [BFS]; length and fall ASSUMED
MACHINE_AT_M = 0.45  # along from the tips, so its two rods reach the blades


@dataclass
class Crossover:
    """One crossover: where it joins our track to the other."""
    middle: float  # our s of its middle, from OSM's way
    frog: int  # frog number: the rails part 1 in this
    rises: int  # +1 where it leaves our track toward rising s, -1 toward falling s
    spacing: Spacing

    def apart(self, s: float) -> float:
        return float(self.spacing(np.array([s]))[0])

    @property
    def lead(self) -> float:
        return LEAD * self.frog * GAUGE

    @property
    def half(self) -> float:
        """Half its length, points to points."""
        return self.lead + self.frog * (self.apart(self.middle) / 2 - GAUGE)

    @property
    def span(self) -> tuple[float, float]:
        return self.middle - self.half, self.middle + self.half

    def offset(self, x: np.ndarray) -> np.ndarray:
        """Metres over from the track it leaves, x metres from the points: the blades' small angle first, a curve up to
        the frog one gauge over, then straight at the frog's angle."""
        start = (2 / LEAD - 1) / self.frog
        bend = (1 / self.frog - start) / (2 * self.lead)
        return np.where(x < self.lead, start * x + bend * x ** 2, GAUGE + (x - self.lead) / self.frog)

    def reach(self, over: float) -> float:
        """How far from the points it stands this far over."""
        x = np.linspace(0.0, self.half, 4001)
        return float(np.interp(over, self.offset(x), x))

    def rails_at(self, s: float) -> list[tuple[float, float]]:
        """For the crossover's two rails at our s: (its l, the l of the nearest rail of the track it is on)."""
        x = (s - self.middle) * self.rises + self.half
        own, apart = x <= self.half, self.apart(s)
        over = float(self.offset(np.array([x if own else 2 * self.half - x]))[0])
        middle, track = (over, 0.0) if own else (apart - over, apart)
        return [(middle + r, min((track - RAIL_L, track + RAIL_L), key=lambda m: abs(m - middle - r))) for r in (-RAIL_L, RAIL_L)]


@dataclass
class Shapes:
    """Faces by material, and the boxes that repeat by material: (s, l, height of the top, (along, across, high))."""
    faces: dict[str, list[list[Point]]] = field(default_factory=dict)
    boxes: dict[str, list[tuple[float, float, float, tuple[float, float, float]]]] = field(default_factory=dict)

    def sweep(self, material: str, rows: list[list[Point]]) -> None:
        """A skin over cross-sections in order of rising s, each running from left to right over the top."""
        out = self.faces.setdefault(material, [])
        for a, b in zip(rows, rows[1:]):
            out += [[a[k], a[k + 1], b[k + 1], b[k]] for k in range(len(a) - 1)]

    def ends(self, material: str, first: list[Point], last: list[Point]) -> None:
        """Closes a sweep's two ends."""
        self.faces.setdefault(material, []).extend([first[::-1], last])

    def box(self, material: str, s: float, l: float, top: float, size: tuple[float, float, float]) -> None:
        self.boxes.setdefault(material, []).append((s, l, top, size))


def along(a: float, b: float, step: float = STEP_M) -> np.ndarray:
    return np.linspace(a, b, max(2, math.ceil((b - a) / step) + 1))


RAIL_LEFT = [(BASE / 2, -RAIL_H), (BASE / 2, -RAIL_H + 0.015), (WEB / 2, -RAIL_H + 0.029), (WEB / 2, -0.048), (HEAD / 2, -0.038), (HEAD / 2, -0.008)]
RAIL_TOP = [(HEAD / 2, -0.008), (HEAD / 2 - 0.009, -0.001), (-HEAD / 2 + 0.009, -0.001), (-HEAD / 2, -0.008)]
RAIL_RIGHT = [(-p, u) for p, u in reversed(RAIL_LEFT)]


def rail(out: Shapes, line: Line, widths: np.ndarray | None = None) -> None:
    """A running rail along a line, its ends closed. widths narrows it point by point (a switch point's taper)."""
    widths = np.ones(len(line)) if widths is None else widths

    def rows(profile: list[tuple[float, float]]) -> list[list[Point]]:
        return [[(s, l + p * w, u - RAIL_DROP_M) for p, u in profile] for (s, l), w in zip(line, widths)]
    for material, profile in (("steel_running", RAIL_TOP), ("steel_rust", RAIL_LEFT), ("steel_rust", RAIL_RIGHT)):
        out.sweep(material, rows(profile))
    whole = rows(RAIL_LEFT + RAIL_TOP[1:-1] + RAIL_RIGHT)
    out.ends("steel_rust", whole[0], whole[-1])


def turnout(out: Shapes, x: Crossover, own: bool) -> None:
    """One end of the crossover, from its points to its middle: on our track (own), or mirrored on the other."""
    way = x.rises if own else -x.rises  # from the points to the middle, in s
    side = 1 if own else -1  # toward the other track, in l
    tip = x.middle - way * x.half

    def line(xs: np.ndarray, ys: np.ndarray) -> Line:
        """Points xs metres from the tips and ys metres toward the other track, as (s, l) in order of rising s."""
        s = tip + way * xs
        base = np.zeros_like(s) if own else x.spacing(s)
        return list(zip(s.tolist(), (base + side * ys).tolist()))[::way]

    def near(xs: np.ndarray) -> np.ndarray:  # the rail that starts between our rails and crosses one at the frog
        return x.offset(xs) - RAIL_L

    def far(xs: np.ndarray) -> np.ndarray:
        return x.offset(xs) + RAIL_L

    def cross(gap: float) -> float:  # where the near rail stands gap past the middle of the rail it crosses
        return x.reach(2 * RAIL_L + gap)

    def short(a: float, b: float, at: Callable[[np.ndarray], np.ndarray], bend: float, both: bool) -> None:
        """A short rail from a to b whose far end, or both ends, bend away."""
        xs = np.unique(np.r_[a, along(a + FLARE_M, b - FLARE_M), b])
        rail(out, line(xs, at(xs) + np.where((xs == b) | (both & (xs == a)), bend, 0.0)))

    blade = BLADE * x.frog
    xs = along(x.reach(0.035), x.half)
    rail(out, line(xs, far(xs)))
    xs = np.union1d(along(0.0, blade, 1.0), along(blade, cross(-FLANGEWAY)))
    rail(out, line(xs, near(xs) + THROW_M * np.clip(1 - xs / blade, 0, 1)), np.clip(0.2 + 1.6 * xs / blade, 0.2, 1.0)[::way])
    xs = along(cross(HEAD), x.half)
    rail(out, line(xs, near(xs)))

    frog = cross(0.0)
    short(cross(-FLANGEWAY), cross(WING_END), lambda v: np.full_like(v, RAIL_L - FLANGEWAY), -FLARE_OUT, False)  # wing rails
    short(cross(HEAD - FLANGEWAY), cross(WING_END), lambda v: near(v) + FLANGEWAY, FLARE_OUT, False)
    short(frog - GUARD_HALF_M, frog + GUARD_HALF_M, lambda v: np.full_like(v, -RAIL_L + FLANGEWAY), FLARE_OUT, True)  # guard rails
    short(frog - GUARD_HALF_M, frog + GUARD_HALF_M, lambda v: far(v) - FLANGEWAY, -FLARE_OUT, True)
    s, l = line(np.array([frog]), np.array([RAIL_L]))[0]
    out.box("fastener", s, l, -0.045, (0.23 * x.frog, 0.22, 0.12))  # the casting under the flangeways
    out.box("fastener", s, l, -RAIL_H + 0.008, (0.4 * x.frog, 0.62, 0.07))  # and its plate

    machine = tip + way * MACHINE_AT_M
    base = 0.0 if own else x.apart(machine)
    for _, boxes, material in track_switch.machine_boxes(side, lambda m: base + m, BALLAST_TOP, RAIL_SEAT):
        for x0, x1, y0, y1, z0, z1 in boxes:
            out.box(material, machine + (x0 + x1) / 2, (y0 + y1) / 2, z1, (x1 - x0, abs(y1 - y0), z1 - z0))


def bed_on_slab(out: Shapes, x: Crossover, shade: float) -> None:
    """A concrete plinth under each of the crossover's rails, and plates half way between the tracks' own.
    shade is how far left of a thing one metre high its shadow falls (track_open_air.shade_per_height; 0 in a tunnel)."""
    top, half = PLINTH_TOP - BED_DROP_M, PLINTH_HALF_W
    dark = 0.0  # no painted rail shadow on the slab: the sun shadow maps draw it, as over ballast
    edges = sorted({half, dark, 0.0, -half}, reverse=True)
    strips = [(a, b, "concrete_shade" if 0 < (a + b) / 2 / dark < 1 else "concrete") if dark else (a, b, "concrete") for a, b in zip(edges, edges[1:])]
    lo, hi = x.span
    for r in (0, 1):
        line = [(float(s), x.rails_at(float(s))[r][0]) for s in along(lo, hi)]
        for a, b, material in strips:
            out.sweep(material, [[(s, l + a, top), (s, l + b, top)] for s, l in line])
        out.sweep("concrete_shade" if dark > 0 else "concrete", [[(s, l + half, INVERT), (s, l + half, top)] for s, l in line])
        out.sweep("concrete_shade" if dark < 0 else "concrete", [[(s, l - half, top), (s, l - half, INVERT)] for s, l in line])
    for k in range(math.ceil(lo / PITCH), math.floor(hi / PITCH)):
        s = (k + 0.5) * PITCH
        for l, main in x.rails_at(s):
            a, b = sorted((l, main)) if abs(l - main) < 2 * FASTENER_HALF_W else (l, l)  # one plate under both where they run close
            out.box("fastener", s, (a + b) / 2, -RAIL_H, (FASTENER_L, b - a + 2 * FASTENER_HALF_W, 0.067))


def bed_on_ballast(out: Shapes, x: Crossover) -> None:
    """Long ties half way between the tracks' own, under every rail there, and ballast between the two beds."""
    lo, hi = x.span
    for k in range(math.ceil(lo / PITCH), math.floor(hi / PITCH)):
        s = (k + 0.5) * PITCH
        out.box("ties", s, x.apart(s) / 2, RAIL_SEAT - BED_DROP_M, (TIE_WIDTH, x.apart(s) + 2 * TIE_HALF, TIE_DEPTH))
    inset, top = BALLAST_HALF_W - 0.1, BALLAST_TOP - BED_DROP_M
    out.sweep("ballast", [[(float(s), x.apart(s) - inset, top), (float(s), inset, top)] for s in along(lo - 2.0, hi + 2.0, 8.0)])


def deck(out: Shapes, a: float, b: float, spacing: Spacing) -> None:
    """One deck over the gap between two girders, just over their kerbs (blender/build_red_aerial.py KERB_UP, -0.32)."""
    inner, top, under = 1.64, -0.30, -0.62
    rows = [(float(s), float(spacing(np.array([s]))[0]) - inner) for s in along(a, b, 8.0)]
    out.sweep("concrete", [[(s, l, INVERT), (s, l, top), (s, inner, top), (s, inner, INVERT)] for s, l in rows])
    out.sweep("concrete", [[(s, inner, under), (s, l, under)] for s, l in rows])
    ends = [[(s, l, under), (s, l, top), (s, inner, top), (s, inner, under)] for s, l in (rows[0], rows[-1])]
    out.ends("concrete", *ends)


def inner_third_rail(out: Shapes, a: float, b: float, foot: float) -> None:
    """A short third rail on our left from a to b, its ends ramped down clear of the collector shoes [BFS][CABCAM]."""
    ss = np.unique(np.r_[a, along(a + RAMP_M, b - RAMP_M, 8.0), b])
    middle, w = CONTACT_L, CONTACT_W / 2
    rows = []
    for s in ss:
        top = CONTACT_TOP - (RAMP_DROP if s in (a, b) else 0.0)
        rows.append([(s, middle + w, top - CONTACT_H), (s, middle + w, top), (s, middle - w, top), (s, middle - w, top - CONTACT_H)])
    out.sweep("steel_rust", rows)
    out.ends("steel_rust", rows[0], rows[-1])
    post_l, post_top = middle + 0.13, CONTACT_TOP + 0.03  # under the dome, as build_track.py's post
    out.sweep("fiberglass", [[(s, middle + o, CONTACT_TOP + u) for o, u in track_open_air.COVER_DOME]
                             for s in along(a + COVER_SHORT_M, b - COVER_SHORT_M, 8.0)])
    under = CONTACT_TOP - CONTACT_H
    for s in along(a + RAMP_M, b - RAMP_M, POST_PITCH):
        out.box("fiberglass", s, middle, under, (0.12, 0.12, under - foot))
        out.box("fiberglass", s, post_l, post_top, (0.05, 0.05, post_top - foot))


def build(x: Crossover, ballast: bool, shade: float) -> Shapes:
    out = Shapes()
    turnout(out, x, True)
    turnout(out, x, False)
    if ballast:
        bed_on_ballast(out, x)
    else:
        bed_on_slab(out, x, shade)
    return out


def normal(face: list[Point]) -> np.ndarray:
    """Newell's normal of a face in (s, l, u), which is right handed."""
    p = np.array(face)
    return np.cross(p, np.roll(p, -1, axis=0)).sum(axis=0)


def check() -> None:
    for frog, apart, rises in ((10, 4.3, -1), (10, 4.3, 1), (8, 4.7, 1), (15, 4.5, -1)):
        x = Crossover(1000.0, frog, rises, lambda s, d=apart: np.full_like(np.asarray(s, float), d))
        assert np.allclose(x.offset(np.array([0.0, x.lead, x.half])), [0.0, GAUGE, apart / 2], atol=1e-6), "the two halves do not meet"
        a, b, c = x.offset(np.array([x.lead - 1e-3, x.lead, x.lead + 1e-3]))
        assert abs((b - a) - (c - b)) < 1e-8, "it kinks at the frog"
        lo, hi = x.span
        ours, theirs = (lo, hi) if rises > 0 else (hi, lo)
        assert abs(x.rails_at(ours)[0][0] + RAIL_L) < 1e-6 and abs(x.rails_at(theirs)[1][0] - apart - RAIL_L) < 1e-6, "it starts on the wrong track"
        for ballast in (True, False):
            out = build(x, ballast, -1.5)
            points = np.array([p for faces in out.faces.values() for f in faces for p in f])
            assert points[:, 2].max() < 0.0, "a rail stands over the tracks' own"
            assert lo - 2.1 < points[:, 0].min() and points[:, 0].max() < hi + 2.1
            for s, l, top, size in (b for boxes in out.boxes.values() for b in boxes):
                assert top < 0.3 and min(size) > 0, "a box reaches the cars"  # intrusions.mjs LOWEST_M
            # (the rounded shoulders of a rail's head lean outward, its flat top looks straight up)
            assert all(normal(f)[2] > 0 for f in out.faces["steel_running"]), "a rail's head faces down"
            for material in ("concrete", "concrete_shade", "ballast"):
                assert all(normal(f)[2] > -1e-9 for f in out.faces.get(material, [])), f"{material} faces down"
            heads = [np.mean(f, axis=0) for f in out.faces["steel_running"]]
            assert any(abs(h[1]) < GAUGE / 2 - 0.05 for h in heads), "no switch point stands between our rails"
            # the flangeway: but for the frog's own gap no rail of the crossover lies across the rail it crosses
            on = [h for h in heads if abs(h[1] - RAIL_L) < HEAD / 2 and (h[0] - ours) * rises > x.reach(0.2)]
            assert not on, f"a rail fills the frog's gap: {on[:3]}"
    out = Shapes()
    inner_third_rail(out, 0.0, 20.0, INVERT)
    tops = [max(p[2] for f in out.faces["steel_rust"] for p in f if p[0] == s) for s in (0.0, 1.5, 18.5, 20.0)]
    assert np.allclose(tops, [CONTACT_TOP - RAMP_DROP, CONTACT_TOP, CONTACT_TOP, CONTACT_TOP - RAMP_DROP]), "the third rail's ends are not ramped"
    print("crossover_shapes ok")


if __name__ == "__main__":
    check()
