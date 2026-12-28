"""What the cars, trucks and buses of build_road_vehicles.py have in common: the stacked body (Stack), and the
wheels, mirrors, plates, wipers, seats and signs that go on it. road_vehicle_kit.py has the tools below these.
"""
import math
from collections.abc import Callable
from dataclasses import dataclass, field

import bpy
import numpy as np

import road_vehicle_kit as kit
from road_vehicle_kit import Area, Soup, curve

# The lines a grade adds between the areas, to round the shape: across the nose and tail, up the side, over the top.
FILL = {
    "close": dict(f=(.30, .55, .78, .92, .985), r=(.5, .8, .94, .99), rows=(.12, .3, .5, .72, .9), over=(1, .95, .75, .4, 0), step=.6),
    "mid": dict(f=(.80,), r=(.90,), rows=(.9,), over=(1, .7, 0), step=99),
    "far": dict(f=(.9,), r=(.92,), rows=(), over=(1, 0), step=99),
}
ARCH_SIDES = {"close": 28, "mid": 10}


@dataclass
class Stack:
    """A stack of outlines (road_vehicle_kit.shell): nose, tail and half width by height (0 to 1), and the
    heights of its lower and upper edge along the vehicle."""
    nose: object
    tail: object
    half: object
    ends: tuple
    low: object
    high: object
    crown: float = 0.0
    areas: list = field(default_factory=list)
    by_share: bool = False
    base: str = "paint"
    over: object = None

    def point(self, zone: str, u: float, h: float) -> tuple:
        x, y = kit.outline(zone, u, self.nose(h), self.tail(h), self.half(h), self.ends, self.by_share)
        low = self.low(x, y)
        return x, y, low + (self.high(x) - low) * h

    def top(self, x: float, y: float) -> float:
        """The height of its upper surface."""
        return self.high(x) + self.crown * (1 - min(1.0, y / self.half(1.0)) ** 2)

    def ahead(self) -> float:
        """Where the side begins, behind the round of the nose."""
        return max(self.nose(h / 20) for h in range(21)) - self.ends[0][1]

    def behind(self) -> float:
        return min(self.tail(h / 20) for h in range(21)) + self.ends[1][1]

    def build(self, soup: Soup, grade: str) -> None:
        fill = FILL[grade]
        areas = [a for a in self.areas if a.fine <= {"close": 2, "mid": 1, "far": 0}[grade]]
        if self.by_share:
            sides, between = (0.0, 1.0), ()
            if grade == "far":
                fill = {**fill, "f": (), "r": ()}
        else:
            sides = (self.ahead(), self.behind())
            count = int((sides[0] - sides[1]) / fill["step"])
            between = [sides[0] + (sides[1] - sides[0]) * k / (count + 1) for k in range(1, count + 1)]
        cols, rows = kit.lines(areas, dict(f=fill["f"], r=fill["r"], s=between), fill["rows"], sides)
        cap = dict(shares=fill["over"], crown=self.crown, half=self.half(1.0))
        if self.over:
            cap["finish"] = self.over
        kit.shell(soup, cols, rows, self.point, areas, cap, self.base)


def flat(value: float):
    return lambda *_: value


def upright(x0: float, x1: float, half: float, z0: float, z1: float, ends: tuple, areas: list, base: str = "paint", crown: float = .03,
            nose: tuple = ((0, 0.0),), flank: tuple = ((0, 1.0),)) -> Stack:
    """A tall shell between x0 and x1; `areas` give their heights in metres above the road."""
    lean, side = curve(list(nose)), curve(list(flank))

    def share(z: float) -> float:
        return min(1.0, max(0.0, (z - z0) / (z1 - z0)))

    placed = [Area(a.zone, a.lo, a.hi, share(a.bottom), share(a.top), a.finish, a.fine) for a in areas]
    return Stack(nose=lambda h: x1 - lean(h), tail=flat(x0), half=lambda h: half * side(h), ends=ends, low=flat(z0), high=flat(z1), crown=crown, areas=placed, base=base)


def solid(stack: Stack, grade: str, arches: tuple = (), sunk: tuple = ()) -> bpy.types.Object:
    """A stack as an object, with wheel arches (x, radius of the wheel) cut out and the `sunk` finishes set in."""
    s = Soup()
    stack.build(s, grade)
    ob = s.to_object("shell", solid=True)
    if arches and grade != "far":
        half = stack.half(.3)
        kit.cut(ob, [kit.cylinder(x, r, r + .07, side * (half - .5), side * (half + .3), ARCH_SIDES[grade], "under") for x, r in arches for side in (1, -1)])
    if sunk and grade == "close":
        kit.set_in(ob, sunk, .015, .01)
    return ob


# ---------------------------------------------------------------- wheels

def face_out(soup: Soup, first: int) -> None:
    """Stop the build if a face from number `first` on looks in toward the car: the sim draws only the fronts of
    faces, so it would not show there, though Blender shows it."""
    for face in soup.faces[first:]:
        p = [soup.verts[i] for i in face]
        sideways = sum(a[2] * b[0] - a[0] * b[2] for a, b in zip(p, p[1:] + p[:1]))  # twice the area seen from the left (Newell)
        if sideways * p[0][1] < -1e-7:
            raise ValueError(f"a face looks in toward the car: {p}")


def wheel(soup: Soup, x: float, y: float, r: float, width: float, grade: str, style: str = "rim") -> None:
    """A wheel on each side; y is its outer face. `style` is the rim: rim or dark_rim (five spokes), or steel (a truck's)."""
    n = {"close": 22, "mid": 10, "far": 8}[grade]  # six sides read as hexagons from the train

    def ring(radius: float, at: float, k: float, sides: int = n) -> tuple:
        return x - radius * math.cos(2 * math.pi * k / sides), at, r + radius * math.sin(2 * math.pi * k / sides)

    if grade == "far":
        soup.both([ring(r, y, k) for k in range(n)], "tyre")
        return
    soup.wheels.append((x, r, y - width))
    first = len(soup.faces)
    steps = [(r, y - width, r, y - .025, "tyre"), (r, y - .025, r * .90, y, "tyre"), (r * .90, y, r * .70, y - .006, "tyre"),
             (r * .70, y - .006, r * .64, y - .03, style), (r * .64, y - .03, 0, y - .05, "under" if style != "steel" else style)]
    if grade == "mid":
        steps = steps[:1]
        soup.both([ring(r, y - .025, k) for k in range(n)], "tyre")
        soup.both([ring(r * .66, y - .015, k) for k in range(n)], style)
    for r0, y0, r1, y1, finish in steps:
        for k in range(n):
            pts = [ring(r0, y0, k), ring(r0, y0, k + 1), ring(r1, y1, k + 1), ring(r1, y1, k)]
            soup.both(pts[:3] if r1 == 0 else pts, finish)
    if grade == "close":
        steel_hub(soup, ring, r, y) if style == "steel" else spokes(soup, x, y, r, style)
    face_out(soup, first)
    # its inner side, which shows under the car from behind and from low down
    soup.both([ring(r, y - width, k) for k in range(n)][::-1], "tyre")


def steel_hub(soup: Soup, ring: Callable, r: float, y: float) -> None:
    """The middle of a truck's wheel: the hub stands out of it, and dark holes ring it."""
    for k in range(10):
        soup.both([ring(r * .26, y - .05, k, 10), ring(r * .26, y - .05, k + 1, 10), ring(r * .22, y + .02, k + 1, 10), ring(r * .22, y + .02, k, 10)], "chrome")
        soup.both([ring(r * .54, y - .028, k + .32, 10), ring(r * .54, y - .028, k + .68, 10), ring(r * .40, y - .034, k + .72, 10), ring(r * .40, y - .034, k + .28, 10)], "under")
    soup.both([ring(r * .22, y + .02, k, 10) for k in range(10)], "chrome")


def spokes(soup: Soup, x: float, y: float, r: float, finish: str) -> None:
    for k in range(5):
        a = 2 * math.pi * k / 5 + .3

        def at(radius: float, turn: float, sunk: float, a: float = a) -> tuple:
            return x - radius * math.cos(a + turn), y - sunk, r + radius * math.sin(a + turn)

        for root, rim in (((-.5, 0), (-.34, -.10)), ((0, .5), (.10, .34))):  # each spoke splits in two toward the rim
            soup.both([at(r * .67, rim[0], .016), at(r * .67, rim[1], .016), at(r * .12, root[1], .012), at(r * .12, root[0], .012)], finish)


def arch_trim(soup: Soup, x: float, z: float, r: float, lower: Stack, sides: int) -> None:
    """The dark plastic round a wheel arch (centre x, z and radius r), following the body down to the sill."""
    first = len(soup.faces)
    sill = lower.low(x)
    start = math.asin((sill + .01 - z) / r)

    def at(radius: float, k: int, out: float) -> tuple:
        a = start + (math.pi - 2 * start) * k / sides
        up = max(z + radius * math.sin(a), sill)
        return x - radius * math.cos(a), lower.half((up - sill) / (lower.high(x) - sill)) + out, up

    for k in range(sides):
        soup.both([at(r + .055, k, .012), at(r + .055, k + 1, .012), at(r, k + 1, .012), at(r, k, .012)], "plastic")
        soup.both([at(r + .065, k, -.03), at(r + .065, k + 1, -.03), at(r + .055, k + 1, .012), at(r + .055, k, .012)], "plastic")
    face_out(soup, first)


# ---------------------------------------------------------------- what is fixed to the body

def mirror(soup: Soup, x: float, y: float, z: float, size: tuple = (.11, .20, .15), finish: str = "paint") -> None:
    """A door mirror on each side: a tapered housing on a short foot, its glass facing back."""
    dx, dy, dz = size
    back = [(x, y, z + .02), (x, y + dy, z + .03), (x, y + dy, z + dz * .9), (x, y, z + dz)]
    front = [(x + dx, y + .02, z + .04), (x + dx * .7, y + dy * .85, z + .045), (x + dx * .7, y + dy * .85, z + dz * .75), (x + dx, y + .02, z + dz * .82)]
    for k in range(4):
        soup.both([front[k], back[k], back[(k + 1) % 4], front[(k + 1) % 4]], finish)
    soup.both(front, finish)
    soup.both(back[::-1], "glass")
    soup.both([(x + .09, y - .06, z - .03), (x + .09, y + .05, z + .045), (x + .03, y + .05, z + .03), (x + .03, y - .06, z - .03)], "plastic")


def plate(soup: Soup, x: float, z: float, sign: int) -> None:
    """A number plate, 12 by 6 inches, in its frame, with a bar for each of its seven characters."""
    parts = [(-.165, .165, -.013, .165, 0, "seal"), (-.152, .152, 0, .152, .003, "plate")]
    parts += [(y - .013, y + .013, .04, .108, .006, "ink") for y in (-.12, -.08, -.04, 0, .04, .08, .12)]
    for left, right, low, high, off, finish in parts:
        at = x + sign * off
        soup.face([(at, left, z + low), (at, right, z + low), (at, right, z + high), (at, left, z + high)][::sign], finish)


def laid(soup: Soup, stack: Stack, zone: str, corners: list, out: float, finish: str) -> None:
    """A patch on a body's surface, or `out` metres off it. Its corners (u, h) go round anticlockwise for someone
    facing it, where u runs to the vehicle's left on the nose and the tail, and from front to back along the
    side. u below 0 is on the vehicle's right."""
    push = np.array({"f": (out, 0, 0), "r": (-out, 0, 0), "s": (0, out, 0)}[zone])
    pts = [np.array(stack.point(zone, abs(u), h)) * (1, -1 if u < 0 else 1, 1) + push for u, h in corners]
    soup.face(pts, finish)


def wiper(soup: Soup, stack: Stack, zone: str, pivot: tuple, tip: tuple) -> None:
    """A wiper at rest across a screen: its blade from the pivot (u, h) to the tip, in three lengths that follow the glass."""
    at = [tuple(np.add(pivot, np.subtract(tip, pivot) * k / 3)) for k in range(4)]
    for (u0, h0), (u1, h1) in zip(at, at[1:]):
        corners = [(u0, h0), (u1, h1), (u1, h1 + .022), (u0, h0 + .034)]
        laid(soup, stack, zone, corners if (u1 > u0) == (zone == "f") else corners[::-1], .014, "seal")


GLYPHS = {  # five by seven dots, a row to each number, its highest bit on the left
    "N": (17, 25, 25, 21, 19, 19, 17), "O": (14, 17, 17, 17, 17, 17, 14), "T": (31, 4, 4, 4, 4, 4, 4), "I": (14, 4, 4, 4, 4, 4, 14), "S": (15, 16, 16, 14, 1, 1, 30),
    "E": (31, 16, 16, 30, 16, 16, 31), "R": (30, 17, 17, 30, 20, 18, 17), "V": (17, 17, 17, 17, 17, 10, 4), "C": (14, 17, 16, 16, 16, 17, 14), " ": (0,) * 7,
}


def dots(text: str, u0: float, u1: float, low: float, high: float):
    """The lit runs of dots that spell `text` from u0 to u1 and from `low` to `high`: (u0, u1, h0, h1) each."""
    dot_u, dot_h = (u1 - u0) / (6 * len(text) - 1), (high - low) / 7
    for n, letter in enumerate(text):
        for row, bits in enumerate(GLYPHS[letter]):
            on = [k for k in range(5) if bits >> (4 - k) & 1]
            for first in [k for k in on if k - 1 not in on]:  # one patch for each run of lit dots
                last = next(k for k in range(first, 6) if k + 1 not in on)
                a, b = (u0 + (6 * n + k) * dot_u for k in (first, last + 1))
                h1 = high - row * dot_h
                yield a, b, h1 - dot_h * .86, h1


def lit_sign(soup: Soup, stack: Stack, text: str, across: float, low: float, high: float) -> None:
    """Amber dots that spell `text` on the nose, `across` the half width either way and from `low` to `high` up it."""
    for u0, u1, h0, h1 in dots(text, -across, across, low, high):
        laid(soup, stack, "f", [(u0, h0), (u1, h0), (u1, h1), (u0, h1)], .006, "sign")


def side_sign(soup: Soup, stack: Stack, text: str, x0: float, x1: float, low: float, high: float) -> None:
    """Amber dots that spell `text` on the right (kerb) side, read from x0 forward to x1, from `low` to `high` up it."""
    for a, b, h0, h1 in dots(text, x0, x1, low, high):
        laid(soup, stack, "s", [(-a, h0), (-b, h0), (-b, h1), (-a, h1)], -.006, "sign")


def shade() -> bpy.types.Object:
    """The dark under a vehicle, one metre square for the sim to stretch under each: full inside, fading out to its edge."""
    xs, ys, up = (-.5, -.44, .44, .5), (-.5, -.34, .34, .5), .012
    faces = []
    for i in range(3):
        for k in range(3):
            a, b, c, d = (i * 4 + k, i * 4 + 4 + k, i * 4 + 5 + k, i * 4 + 1 + k)
            faces += [(a, b, c), (a, c, d)] if (i == k or 1 in (i, k)) else [(a, b, d), (b, c, d)]  # corners fold toward the middle
    me = bpy.data.meshes.new("shade")
    me.from_pydata([(x, y, up) for x in xs for y in ys], [], faces)
    colour = me.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
    colour.data.foreach_set("color", [v for x in xs for y in ys for v in (0, 0, 0, float(abs(x) < .5 and abs(y) < .5))])
    me.color_attributes.active_color = colour
    me.materials.append(bpy.data.materials.new("road_vehicle_shade"))
    ob = bpy.data.objects.new("shade", me)
    bpy.context.scene.collection.objects.link(ob)
    return ob
