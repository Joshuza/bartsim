"""Walls drawn window by window, for landmarks whose real fronts do not repeat evenly (see landmark_kit.py for
the rest). Used by landmarks_east.py, landmarks_east_city.py and landmarks_east_north.py.

A wall is described as a photo shows it, seen from the street: u is metres from its left end, z metres up.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from landmark_kit import DARK_GLASS, STEEL, WHITE, Model, Style, anticlockwise, inset, mix

CORTEN, DARK_STEEL = (0.11, 0.045, 0.028), (0.045, 0.048, 0.052)


@dataclass(frozen=True)
class Look:
    """What one wall is made of. Sizes in metres."""
    wall: tuple
    glass: tuple = DARK_GLASS
    frame: tuple = STEEL
    depth: float = 0.2      # how far the glass sits back
    bars: float = 0.07      # width of the window frame; 0 for none
    split: float = 1.3      # an upright bar about every so many metres of a wide pane
    board: float = 0.0      # a joint between level boards every so many metres; 0 for none
    rib: float = 0.0        # a raised seam every so many metres, as on ribbed metal; 0 for a smooth wall
    mat: str = "matte"
    blinds: float = 0.15
    lamps: float = 0.03


class Wall:
    """One straight wall from p to q. From outside, p is on the left."""

    def __init__(self, m: Model, p, q) -> None:
        self.m, self.p = m, np.asarray(p, float)
        span = np.asarray(q, float) - self.p
        self.length = float(np.hypot(*span))
        self.d = span / self.length
        self.n = np.array([self.d[1], -self.d[0]])

    def at(self, u: float, out: float = 0.0) -> np.ndarray:
        """The spot on the plan u metres along and `out` metres in front."""
        return self.p + self.d * u + self.n * out

    def patch(self, u0, u1, z0, z1, rgb, mat: str = "matte", out: float = 0.0) -> None:
        self.m.panel(self.at(u0, out), self.at(u1, out), z0, z1, rgb, mat)

    def proud(self, u0, u1, z0, z1, out: float, rgb, mat: str = "matte", back: float = 0.0) -> None:
        """A box fixed to the wall: a fin, a ledge, an awning, a column. It starts `back` metres in front of the wall."""
        a, b, c, d = self.at(u0, back), self.at(u0, out), self.at(u1, out), self.at(u1, back)
        for p, q in ((a, b), (b, c), (c, d)):
            self.m.panel(p, q, z0, z1, rgb, mat)
        if back > 0:
            self.m.panel(d, a, z0, z1, rgb, mat)
        self.m.quad(mat, [(*a, z1), (*b, z1), (*c, z1), (*d, z1)], rgb)
        self.m.quad(mat, [(*d, z0), (*c, z0), (*b, z0), (*a, z0)], mix(rgb, (0, 0, 0), 0.3))

    def draw(self, z0: float, z1: float, rows, look: Look, u0: float = 0.0, u1: float | None = None) -> None:
        """The wall between u0 and u1 with its windows. rows, from the bottom: (low z, high z, [(left u, right u), ...]).
        The far model draws the same windows flat in the wall, so a landmark keeps its pattern from a distance."""
        u1 = self.length if u1 is None else u1
        below = z0
        for low, high, gaps in rows:
            self._solid(u0, u1, below, low, look)
            left = u0
            for a, b in gaps:
                self._solid(left, a, low, high, look)
                self._window(a, b, low, high, look)
                left = b
            self._solid(left, u1, low, high, look)
            below = high
        self._solid(u0, u1, below, z1, look)
        if self.m.near and u0 == 0.0 and u1 == self.length and not look.rib:
            tall = rows[1][0] - rows[0][0] if len(rows) > 1 else 3.0
            self.fittings(max(z0, rows[0][0] - 1.0) if rows else z0, z1, tall, look.wall, clear_of([g for r in rows for g in r[2]], self.length))

    def _solid(self, u0, u1, z0, z1, look: Look) -> None:
        if u1 - u0 < 0.01 or z1 - z0 < 0.01:
            return
        self.patch(u0, u1, z0, z1, look.wall, look.mat)
        if not self.m.near:
            return
        if look.board:
            for z in np.arange(np.ceil((z0 + 0.03) / look.board) * look.board, z1 - 0.03, look.board):
                self.patch(u0, u1, z - 0.012, z + 0.012, mix(look.wall, (0, 0, 0), 0.4), out=0.01)
        if not look.rib:
            return
        # each seam is a low ridge, two thin faces, and stands at the same u in every piece of the wall
        for k in range(int(np.ceil((u0 + 0.04) / look.rib)), int((u1 - 0.04) / look.rib) + 1):
            u, top = k * look.rib, self.at(k * look.rib, 0.05)
            for a, b in ((self.at(u - 0.035), top), (top, self.at(u + 0.035))):
                self.m.panel(a, b, z0, z1, look.wall, look.mat)

    def _streaks(self, u0: float, u1: float, z: float, wall) -> None:
        """Rain marks under the two ends of a sill or a vent at height z, where the water runs off: short and faint, as on a wall that is kept up."""
        rng = self.m.rng
        for u in (u0, u1 - 0.04):
            self.patch(u, u + rng.uniform(0.02, 0.045), z - rng.uniform(0.2, 0.5), z, mix(wall, (0.06, 0.05, 0.04), rng.uniform(0.05, 0.12)), out=0.01)

    def fittings(self, z0: float, z1: float, storey: float, wall, free=()) -> None:
        """What a plain front carries: a joint in the plaster at every floor, a downpipe near each end, and on the clear stretches in
        `free` (left, right) louvred vents, a light and at the foot a bank of meters. Only close up. ASSUMED places and common sizes."""
        m = self.m
        if not m.near or self.length < 4.0 or z1 - z0 < 4.0:
            return
        line = mix(wall, (0, 0, 0), 0.38)
        for z in np.arange(z0 + storey, z1 - 0.8, storey):
            self.patch(0, self.length, z - 0.02, z + 0.02, line, out=0.02)
        pipe = mix(wall, (0.30, 0.30, 0.30), 0.45)
        for u in (0.35, self.length - 0.47) if self.length > 9 else (self.length - 0.47,):
            if not free or any(a <= u and u + 0.12 <= b for a, b in free):
                self.proud(u, u + 0.12, z0 + 0.2, z1 - 0.1, 0.14, pipe, back=0.04)
                self.proud(u - 0.09, u + 0.21, z1 - 0.45, z1 - 0.12, 0.24, pipe)
        for a, b in free:
            if b - a < 1.3:
                continue
            u = m.rng.uniform(a + 0.25, b - 0.85)
            for z in np.arange(z0 + storey - 0.55, z1 - 0.3, storey):
                if m.rng.random() < 0.6:
                    self.proud(u, u + 0.36, z, z + 0.26, 0.07, mix(wall, (0.35, 0.35, 0.35), 0.5))
                    self._streaks(u, u + 0.36, z, wall)
                    for k in range(3):
                        self.patch(u + 0.04, u + 0.32, z + 0.05 + 0.07 * k, z + 0.08 + 0.07 * k, (0.05, 0.05, 0.05), out=0.09)
            if b - a > 2.2 and m.rng.random() < 0.5:
                for k in range(int(min(6, (b - a - 0.6) // 0.36))):
                    self.proud(a + 0.3 + 0.36 * k, a + 0.56 + 0.36 * k, z0 + 1.0, z0 + 1.45, 0.16, (0.34, 0.35, 0.35))
                self.proud(a + 0.2, a + 0.4 + 0.36 * 4, z0 + 0.55, z0 + 0.85, 0.12, (0.27, 0.28, 0.28))

    def _window(self, u0, u1, z0, z1, look: Look) -> None:
        style = Style(glass=look.glass, blinds=look.blinds, lamps=look.lamps)
        if not self.m.near:
            self.m.pane(style)
            self.patch(u0, u1, z0, z1, mix(look.glass, look.wall, 0.12), "glass")
            return
        self.m.glazing(self.at(u0, -look.depth), self.at(u1, -look.depth), z0, z1, style)
        self._streaks(u0, u1, z0, look.wall)
        a, b, c, d = self.at(u0), self.at(u1), self.at(u1, -look.depth), self.at(u0, -look.depth)
        shade = mix(look.wall, (0, 0, 0), 0.2)
        self.m.quad("matte", [(*a, z0), (*b, z0), (*c, z0), (*d, z0)], look.wall)
        self.m.quad("matte", [(*d, z1), (*c, z1), (*b, z1), (*a, z1)], shade)
        self.m.panel(a, d, z0, z1, shade)
        self.m.panel(c, b, z0, z1, shade)
        if not look.bars:
            return
        w, out = look.bars, 0.04 - look.depth
        bars = [(u0, u0 + w, z0, z1), (u1 - w, u1, z0, z1), (u0 + w, u1 - w, z0, z0 + w), (u0 + w, u1 - w, z1 - w, z1)]
        panes = int((u1 - u0) // look.split) + 1
        bars += [(u0 + (u1 - u0) * k / panes - w / 2, u0 + (u1 - u0) * k / panes + w / 2, z0 + w, z1 - w) for k in range(1, panes)]
        for bar in bars:
            self.patch(*bar, look.frame, "matte", out)


def clear_of(gaps, length: float, off: float = 0.3) -> list[tuple[float, float]]:
    """The stretches of a wall with no window on any storey, `off` metres clear of the nearest."""
    out, left = [], 0.2
    for a, b in sorted(gaps):
        if a - off > left:
            out.append((left, a - off))
        left = max(left, b + off)
    return [*out, (left, length - 0.2)] if length - 0.2 > left else out


def even(length: float, count: int, width: float, shift: float = 0.0) -> list[tuple[float, float]]:
    """`count` windows of one width spread evenly along a wall."""
    bay = length / count
    return [(bay * (k + 0.5) + shift - width / 2, bay * (k + 0.5) + shift + width / 2) for k in range(count)]


def groups(length: float, count: int, widths, gap: float = 0.4, mirror: bool = False) -> list[tuple[float, float]]:
    """The same little group of windows (their widths, left to right) in each of `count` bays."""
    widths = list(widths)[::-1] if mirror else list(widths)
    bay, wide = length / count, sum(widths) + gap * (len(widths) - 1)
    out = []
    for k in range(count):
        u = bay * (k + 0.5) - wide / 2
        for w in widths:
            out.append((u, u + w))
            u += w + gap
    return out


def storeys(low: float, height: float, count: int, sill: float, head: float, gaps) -> list[tuple]:
    """Rows of windows for Wall.draw: `count` storeys from `low`, glass from sill to head above each floor.
    gaps is one list for every storey, or a function of the storey's number."""
    return [(low + k * height + sill, low + k * height + head, gaps(k) if callable(gaps) else gaps) for k in range(count)]


def rim(m: Model, ring, roof: float, top: float, rgb, thick: float = 0.3) -> None:
    """The back and the top of a parapet whose front is the wall itself, drawn up to `top`."""
    ring = anticlockwise(ring)
    inner = inset(ring, thick)
    for i in range(len(ring)):
        j = (i + 1) % len(ring)
        m.quad("matte", [(*ring[i], top), (*ring[j], top), (*inner[j], top), (*inner[i], top)], rgb)
        m.quad("matte", [(*inner[j], roof), (*inner[i], roof), (*inner[i], top), (*inner[j], top)], rgb)


def sides(ring) -> list[tuple[np.ndarray, np.ndarray]]:
    """The walls of an outline as (left end, right end), seen from outside."""
    return [(ring[i], ring[(i + 1) % len(ring)]) for i in range(len(ring))]


def shrunk(ring, share: float) -> np.ndarray:
    """The same outline, smaller, about its middle: for a plant room on a roof. inset() would fold small corners over."""
    ring = np.asarray(ring, float)
    middle = ring.mean(axis=0)
    return middle + (ring - middle) * share


def flag_pole(m: Model, x: float, y: float, z: float, height: float) -> None:
    """A white pole with the United States flag hanging from it, as on a still day."""
    if not m.near:
        return
    m.tube([(x, y, z), (x, y, z + height)], [0.11, 0.05], WHITE, sides=6)
    top, wide, drop = z + height - 0.4, 1.5, 5.6
    for k in range(13):  # thirteen stripes, side by side because the flag hangs down
        u0, u1 = wide * k / 13, wide * (k + 1) / 13
        rgb = (0.42, 0.02, 0.035) if k % 2 == 0 else WHITE
        blue = (0.02, 0.03, 0.12) if k < 7 else rgb
        for a, b, colour in ((top - drop, top - 2.2, rgb), (top - 2.2, top, blue)):
            m.panel((x + 0.1 + u0, y), (x + 0.1 + u1, y), a, b, colour)
            m.panel((x + 0.1 + u1, y), (x + 0.1 + u0, y), a, b, colour)


def grid(m: Model, p, q, z0: float, z1: float, style: Style, far: int = 2) -> None:
    """One wall of evenly spaced windows. From far away it keeps its squares, unlike the kit's stripes: each
    window the far model draws stands for `far` by `far` real ones, so a whole tower stays under 3,000 triangles."""
    w = Wall(m, p, q)
    if m.near or w.length < style.bay * 0.6:
        m.wall(p, q, z0, z1, style)
        return
    bays, rows = max(1, round(w.length / style.bay / far)), max(1, round((z1 - z0) / style.storey / far))
    tall, wide = (z1 - z0) / rows, w.length / bays
    low, high = style.sill * tall, min(style.sill + style.win_h, 0.97) * tall
    w.draw(z0, z1, storeys(z0, tall, rows, low, high, even(w.length, bays, wide * style.win_w)), Look(style.wall, style.glass))


def grids(m: Model, ring, z0: float, z1: float, style: Style, far: int = 2, skip=()) -> None:
    """grid() on every wall of an outline, but for the walls numbered in skip."""
    for i, (p, q) in enumerate(sides(anticlockwise(ring))):
        if i not in skip and np.hypot(*(q - p)) > 0.3:
            grid(m, p, q, z0, z1, style, far)


def disc(m: Model, wall: Wall, u: float, z: float, radius: float, rgb, out: float, corners: int = 16) -> None:
    """A round face on a wall: a clock, a round window."""
    t = np.linspace(0, 2 * np.pi, corners, endpoint=False)
    m.quad("matte", [(*wall.at(u + radius * np.cos(a), out), z + radius * np.sin(a)) for a in t], rgb)
