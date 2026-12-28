"""The traffic lights and stop signs on the streets beside the line: a corner pole with its
lamps on top, three sizes of pole with an arm over the road, a stop sign and a yield sign.

Each is one object in two grades, "near" and "far", with one material, street_signal. The vertex colours say what
each face is: red, green and blue are the colour and alpha 0.9 times the roughness. Alpha 1 marks a lamp, and
then red, green or blue says whether it is the red, the yellow or the green one; the sim lights them by the
clock (sim/src/streetSignals.js). Where they stand is pipeline/signal_places.py's business.

Sizes, in metres here:
- a lamp is 12 in across, in a section 14 in square and 7 in deep, three to a head
  (https://www.econolite.com/wp-content/uploads/2022/05/Signals-datasheet_vehicle-2022.pdf); its hood is 10 in long and tips down 7 degrees
  (https://nj-dot.nj.gov/transportation/eng/elec/TSS/english/pdf/Ebts1.pdf)
- a head over the road hangs at least 17 ft up, one on a pole 8 to 19 ft, and a dull black plate frames each
  (California MUTCD part 4D, https://roundabout-tech.github.io/mutcd-docs/ca/part-4d-design-features-of-traffic-control-signals/)
- a stop sign is 30 in across with white capitals 10 in high, its foot 7 ft up where people walk (MUTCD R1-1 and section 2A.18)
- a yield sign is a downward-pointing equilateral triangle 36 in a side on a conventional road, a wide red border round
  YIELD in red on white (MUTCD 2009 section 2B.08 and table 2B-1, https://mutcd.fhwa.dot.gov/htm/2009/part2/part2b.htm);
  ASSUMED: its border a sixth of the side and its letters 6 in high
- ASSUMED: how thick the poles and arms are, the arms' lengths (5, 8 and 11 m) and the plate's 5 in rim

+X is the way the traffic that looks at it drives, so the lamps face -X; +Y is to that traffic's left, where the arm
reaches. The origin is at the pole's foot. build_road_vehicles.py calls build() and writes them into its own file.
"""
import math

import bpy

import road_vehicle_kit as kit

kit.FINISHES.update({
    "pole": ((.30, .31, .31), .55),        # galvanised steel gone dull
    "housing": ((.012, .013, .013), .55),
    "dull": ((.006, .006, .006), .95),     # the plate's and the hoods' black, which must not shine
    "bolt": ((.12, .12, .12), .6),
    "concrete": ((.33, .32, .30), .9),
    "sign_red": ((.42, .012, .016), .45),
    "sign_white": ((.72, .72, .70), .45),
    "sign_back": ((.34, .35, .35), .5),
    "lit_red": ((1, 0, 0), None), "lit_yellow": ((0, 1, 0), None), "lit_green": ((0, 0, 1), None),
})
kit.SLOTS[:] = list(kit.FINISHES)

SECTION, DEEP, LENS_R = .35, .18, .150
HOOD_M, HOOD_R, HOOD_TIP = .25, .165, math.radians(7)
RIM = .13                     # the plate's rim round the housing
HEAD_HALF_H = 1.5 * SECTION + RIM
OVER_ROAD_M = 5.25            # under a head's plate on an arm
ON_POLE_M = 2.75              # and on the side of a pole
TOP_POLE_M = 3.05             # the corner pole, 10 ft (its size is ASSUMED to be the usual one)
ARMS_M = (5.0, 8.0, 11.0)
SIGN_ACROSS, SIGN_FOOT, LETTER_M = .762, 2.13, .254
YIELD_SIDE, YIELD_BORDER, YIELD_LETTER_M = .914, .914 / 6, .152
SIDES = {"near": 12, "far": 5}


def ring(a: tuple, b: tuple, r: float, sides: int) -> list:
    """Points round the end `a` of a tube that runs from a to b, anticlockwise seen from b looking back at a."""
    d = [q - p for p, q in zip(a, b)]
    n = math.hypot(*d)
    d = [v / n for v in d]
    side = (d[1], -d[0], 0) if math.hypot(d[0], d[1]) > 1e-6 else (1, 0, 0)
    n = math.hypot(*side)
    side = [v / n for v in side]
    up = (d[1] * side[2] - d[2] * side[1], d[2] * side[0] - d[0] * side[2], d[0] * side[1] - d[1] * side[0])
    return [tuple(a[i] + r * (math.cos(t) * side[i] + math.sin(t) * up[i]) for i in range(3)) for t in (2 * math.pi * k / sides for k in range(sides))]


def tube(s: kit.Soup, a: tuple, b: tuple, r0: float, r1: float, sides: int, finish: str = "pole", cap: bool = True) -> None:
    """A round bar from a to b, r0 thick at a and r1 at b."""
    low = ring(a, b, r0, sides)
    high = [tuple(p[i] - a[i] + b[i] for i in range(3)) for p in ring(a, b, r1, sides)]
    for k in range(sides):
        j = (k + 1) % sides
        s.face([low[k], low[j], high[j], high[k]], finish)
    if cap:
        s.face(high, finish)


def disc(s: kit.Soup, x: float, y: float, z: float, r: float, sides: int, finish: str) -> None:
    """A flat disc that faces -X."""
    s.face([(x, y + r * math.cos(t), z + r * math.sin(t)) for t in (-2 * math.pi * (k + .5) / sides for k in range(sides))], finish)


def hood(s: kit.Soup, y: float, z: float) -> None:
    """The hood over a lamp, open at the bottom, with its inside."""
    n, gap = 12, math.radians(35)
    arc = [-math.pi / 2 + gap + (2 * math.pi - 2 * gap) * k / n for k in range(n + 1)]
    drop = HOOD_M * math.tan(HOOD_TIP)
    back = [(-.002, y + HOOD_R * math.cos(t), z + HOOD_R * math.sin(t)) for t in arc]
    front = [(-HOOD_M, p[1], p[2] - drop) for p in back]
    for k in range(n):
        quad = [back[k], back[k + 1], front[k + 1], front[k]]
        s.face(quad[::-1], "dull")
        s.face([(x, y + (py - y) * .96, pz) for x, py, pz in quad], "dull")


def head(s: kit.Soup, x: float, y: float, z: float, grade: str) -> None:
    """Three lamps in their housing and plate, the middle of its face at (x, y, z)."""
    part = kit.Soup()
    half, tall = SECTION / 2, 1.5 * SECTION
    part.box(0, DEEP, -half, half, -tall, tall, "housing")
    w, h = half + RIM, tall + RIM
    if grade == "near":
        part.box(.03, .045, -w, w, -h, h, "dull")
    else:
        part.face([(.0, w, -h), (.0, w, h), (.0, -w, h), (.0, -w, -h)], "dull")
        part.face([(.03, -w, -h), (.03, -w, h), (.03, w, h), (.03, w, -h)], "dull")
    for k, lamp in enumerate(("lit_red", "lit_yellow", "lit_green")):
        at = (1 - k) * SECTION
        disc(part, -.012, 0, at, LENS_R, 16 if grade == "near" else 6, lamp)
        if grade == "near":
            hood(part, 0, at)
    for pts, slot in zip(([part.verts[i] for i in f] for f in part.faces), part.slots):
        s.face([(px + x, py + y, pz + z) for px, py, pz in pts], kit.SLOTS[slot])


def foot(s: kit.Soup, r: float, grade: str) -> None:
    """The plate and the concrete a pole is bolted to, sunk a hand into the ground."""
    s.box(-.32, .32, -.32, .32, -.30, .02, "concrete")
    if grade == "near":
        s.box(-r * 1.7, r * 1.7, -r * 1.7, r * 1.7, .02, .05, "pole")
        for x in (-1, 1):
            for y in (-1, 1):
                s.box(x * r * 1.35 - .02, x * r * 1.35 + .02, y * r * 1.35 - .02, y * r * 1.35 + .02, .05, .10, "bolt")


def corner(grade: str) -> kit.Soup:
    """A pole 10 ft high with its lamps on top."""
    s = kit.Soup()
    foot(s, .07, grade)
    tube(s, (0, 0, .02), (0, 0, TOP_POLE_M), .065, .055, SIDES[grade])
    z = TOP_POLE_M + .10 + HEAD_HALF_H - RIM
    tube(s, (0, 0, TOP_POLE_M), (0, 0, TOP_POLE_M + .12), .035, .035, SIDES[grade])
    head(s, -DEEP / 2, 0, z, grade)
    return s


def mast(arm_m: float, grade: str) -> kit.Soup:
    """A pole with an arm that rises a little toward its end, a head hung there and another on the pole's side."""
    s = kit.Soup()
    sides, r = SIDES[grade], .10 + .004 * arm_m
    z = OVER_ROAD_M + HEAD_HALF_H
    foot(s, r, grade)
    tube(s, (0, 0, .02), (0, 0, z + .25), r, r * .8, sides)
    steps = 5 if grade == "near" else 2
    rise = [(arm_m * k / steps, z - .05 - .06 * arm_m * (1 - k / steps) ** 2) for k in range(steps + 1)]
    thick = [.045 + (.035 + .003 * arm_m) * (1 - k / steps) for k in range(steps + 1)]
    for (y0, z0), (y1, z1), r0, r1 in zip(rise, rise[1:], thick, thick[1:]):
        tube(s, (0, y0, z0), (0, y1, z1), r0, r1, sides, cap=y1 == arm_m)
    head(s, -DEEP - .07, arm_m - .35, z, grade)
    if arm_m > 9:  # two lanes' width further in, a second one
        head(s, -DEEP - .07, arm_m - 4.0, z, grade)
    head(s, -DEEP / 2, -r - .08 - SECTION / 2, ON_POLE_M + HEAD_HALF_H, grade)
    if grade == "near":
        for up in (-.45, .45):  # what holds it to the pole
            tube(s, (0, -r * .5, ON_POLE_M + HEAD_HALF_H + up), (0, -r - .10, ON_POLE_M + HEAD_HALF_H + up), .025, .025, 6)
    return s


def letters(x: float, z: float, word: str = "STOP", wide_m: float = .62, tall_m: float = LETTER_M, finish: str = "sign_white") -> kit.Soup:
    """A sign's word, facing -X, from Blender's own typeface made narrower, as road letters are."""
    words = bpy.data.curves.new(word.lower(), "FONT")
    words.body, words.align_x, words.align_y, words.resolution_u = word, "CENTER", "CENTER", 3
    words.offset = .012
    ob = bpy.data.objects.new("stop", words)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(ob)
    ys, zs = zip(*((v.co.x, v.co.y) for v in me.vertices))
    wide, tall = wide_m / (max(ys) - min(ys)), tall_m / (max(zs) - min(zs))
    y0, z0 = (max(ys) + min(ys)) / 2, (max(zs) + min(zs)) / 2
    s = kit.Soup()
    for p in me.polygons:
        s.face([(x, -(me.vertices[i].co.x - y0) * wide, z + (me.vertices[i].co.y - z0) * tall) for i in p.vertices], finish)
    bpy.data.objects.remove(ob)
    return s


def stop_sign(grade: str) -> kit.Soup:
    """The red octagon on its post, without its letters."""
    s = kit.Soup()
    z = SIGN_FOOT + SIGN_ACROSS / 2
    tube(s, (0, 0, -.3), (0, 0, z + SIGN_ACROSS / 2 - .03), .03, .03, 8 if grade == "near" else 4)
    across = SIGN_ACROSS / 2 / math.cos(math.pi / 8)

    def eight(x: float, r: float, back: bool = False) -> list:
        pts = [(x, r * math.cos(t), z + r * math.sin(t)) for t in (-2 * math.pi * (k + .5) / 8 for k in range(8))]
        return pts[::-1] if back else pts
    s.face(eight(-.034, across), "sign_white")
    s.face(eight(-.032, across, back=True), "sign_back")
    s.face(eight(-.038, across * .94), "sign_red")
    return s


def yield_sign(grade: str) -> kit.Soup:
    """The red and white triangle, point down, on its post, without its letters."""
    s = kit.Soup()
    tall = YIELD_SIDE * math.sqrt(3) / 2
    top = SIGN_FOOT + tall
    tube(s, (0, 0, -.3), (0, 0, top - .03), .03, .03, 8 if grade == "near" else 4)

    def triangle(x: float, inset: float, back: bool = False) -> list:
        half, low = YIELD_SIDE / 2 - inset * math.sqrt(3), SIGN_FOOT + 2 * inset
        pts = [(x, half, top - inset), (x, 0.0, low), (x, -half, top - inset)]  # anticlockwise seen from -X
        return pts[::-1] if back else pts
    s.face(triangle(-.032, 0.0, back=True), "sign_back")
    s.face(triangle(-.034, 0.0), "sign_red")
    s.face(triangle(-.038, YIELD_BORDER), "sign_white")
    return s


def built(name: str, grade: str) -> bpy.types.Object:
    if name == "yield":
        middle = SIGN_FOOT + YIELD_SIDE * math.sqrt(3) / 2 * .62  # the letters sit in the triangle's wide upper part
        parts = [yield_sign(grade)] + ([letters(-.042, middle, "YIELD", .40, YIELD_LETTER_M, "sign_red")] if grade == "near" else [])
    elif name == "stop":
        parts = [stop_sign(grade)] + ([letters(-.042, SIGN_FOOT + SIGN_ACROSS / 2)] if grade == "near" else [])
    else:
        parts = [corner(grade) if name == "corner" else mast(float(name[5:]), grade)]
    ob = kit.joined(f"{name}_{grade}", [p.to_object(f"part{i}") for i, p in enumerate(parts)], .5)
    ob.pop("wheels", None)
    return ob


def build() -> None:
    """Every signal and sign, in both grades, as objects of the scene with the one material street_signal."""
    material = bpy.data.materials.new("street_signal")
    for name in ("corner", *(f"mast_{a:.0f}" for a in ARMS_M), "stop", "yield"):
        both = [built(name, grade) for grade in SIDES]
        for ob in both:
            ob.data.materials[0] = material
        size = both[0].dimensions
        print(f"[road_vehicles] {name}: {' / '.join(str(len(o.data.polygons)) for o in both)} triangles, {size.x:.2f} x {size.y:.2f} x {size.z:.2f} m")
