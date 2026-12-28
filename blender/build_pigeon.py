"""Headless Blender: the station pigeon, a feral rock pigeon (Columba livia) that sim/src/pigeons.js moves.

What it looks like, from field guides: about 32 cm from bill to tail (USGS: 12.5 in), a
blue-grey body, a darker head, green and purple sheen on the neck, pale grey wings with two black bars across them, darker wing
tips, a white rump, a grey tail with a black band at its end, a dark bill with a white cere over its base, a small orange eye and coral
feet. The plumage is painted on the corners here: no picture.

One mesh, "pigeon", built in the game's axes like build_station_dressing.py: x to the right, y up, z the way it looks, its feet at
the origin. Besides its colours, each corner carries how much it moves with each part, for the game's vertex shader:
  UV 0   u: the head (0 body, 1 head and bill; the neck between), v: a wing (1 on the folded wings; their side is the sign of x)
  UV 1   u: the sheen of the neck (0 to 1), v: a leg (1 at the toes, 0 where it leaves the body; its side is the sign of x)
glTF counts v from the other edge, so the game reads 1 - v. The pivots the game turns them about are PIVOTS below; keep them
in step with sim/src/pigeons.js.

  /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python $PWD/blender/build_pigeon.py -- [OUT] [--look DIR]
Writes assets/sf/pigeon.glb. --look also renders the bird from four sides into DIR.
"""
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

OUT = Path(__file__).resolve().parents[1] / "assets" / "sf" / "pigeon.glb"
PIVOTS = {"neck": (0.0, 0.125, 0.060), "shoulder": (0.040, 0.127, 0.040)}  # in step with sim/src/pigeons.js

# Colours as seen (sRGB 0 to 255), read off the photos in sources.md and set darker than seen, because the stations'
# fill light adds to them in the game (the first try at the photo greys came out nearly white).
BODY, HEAD, NECK, BREAST = (96, 102, 114), (74, 80, 94), (58, 68, 74), (88, 88, 104)
WING, BAR, TIPS, RUMP = (128, 132, 140), (24, 24, 28), (68, 70, 78), (156, 158, 164)
TAIL, BAND, BILL, CERE = (84, 88, 100), (26, 26, 30), (36, 36, 40), (190, 188, 182)
EYE, PUPIL, FEET = (210, 104, 28), (14, 12, 12), (168, 78, 84)

# The body from the vent forward, as upright sections across it: z, the middle's height, half its width, and its height above
# and below the middle. From the side photos of a standing bird scaled to 32 cm.
BODY_SECTIONS = [
    (-0.112, 0.110, 0.010, 0.006, 0.007),
    (-0.095, 0.112, 0.026, 0.014, 0.015),
    (-0.070, 0.116, 0.040, 0.028, 0.030),
    (-0.040, 0.119, 0.052, 0.040, 0.046),
    (-0.005, 0.122, 0.059, 0.047, 0.060),
    (0.028, 0.128, 0.062, 0.049, 0.064),
    (0.056, 0.139, 0.054, 0.046, 0.056),
]
# Then the neck and head: z, height, the tilt of the section from upright (degrees), half width, back and front of the middle.
NECK_SECTIONS = [
    (0.072, 0.157, 28, 0.041, 0.035, 0.042),
    (0.081, 0.180, 58, 0.027, 0.026, 0.028),
    (0.087, 0.204, 74, 0.0205, 0.019, 0.021),
    (0.092, 0.224, 58, 0.0205, 0.021, 0.019),
    (0.099, 0.239, 28, 0.0215, 0.020, 0.017),
    (0.110, 0.243, 8, 0.018, 0.016, 0.014),
    (0.119, 0.242, 0, 0.0115, 0.010, 0.010),
    (0.123, 0.241, 0, 0.005, 0.005, 0.005),
]
HEAD_MIDDLE, HEAD_SCALE = (0.0, 0.236, 0.104), 0.88  # the head (neck sections 4 on, bill, eyes) is drawn this much smaller about here
HEAD_WEIGHTS = (0.15, 0.45, 0.8)  # of the first neck sections; the rest move wholly with the head
SIDES = 12
DROP = 0.025  # the sections above are drawn this much too high; a pigeon's belly hangs low over its short legs


def linear(rgb: tuple) -> tuple:
    return tuple(((c / 255 + 0.055) / 1.055) ** 2.4 if c / 255 > 0.04045 else c / 255 / 12.92 for c in rgb) + (1.0,)


def smaller(at: tuple) -> tuple:
    return tuple(m + (a - m) * HEAD_SCALE for a, m in zip(at, HEAD_MIDDLE))


def mix(a: tuple, b: tuple, t: float) -> tuple:
    t = min(max(t, 0.0), 1.0)
    return tuple(p + (q - p) * t for p, q in zip(a, b))


class Part:
    """Corners in the game's axes, each with a colour and its two pairs of weights, and the faces between them."""

    def __init__(self, name: str, drop: float = DROP) -> None:
        self.name, self.drop = name, drop
        self.points: list[tuple] = []
        self.colours: list[tuple] = []
        self.weights: list[tuple] = []  # head, wing, sheen, leg
        self.faces: list[tuple] = []

    def point(self, at: tuple, colour: tuple, head: float = 0.0, wing: float = 0.0, sheen: float = 0.0, leg: float = 0.0) -> int:
        self.points.append((at[0], at[1] - self.drop, at[2]))
        self.colours.append(colour)
        self.weights.append((head, wing, sheen, leg))
        return len(self.points) - 1

    def loft(self, rings: list[list[int]]) -> None:
        """Quads between rings of the same count, each end shut round a point at its middle."""
        count = len(rings[0])
        for a, b in zip(rings, rings[1:]):
            self.faces += [(a[i], a[(i + 1) % count], b[(i + 1) % count], b[i]) for i in range(count)]
        for ring, last in ((rings[0], False), (rings[-1], True)):
            middle = tuple(sum(self.points[i][k] for i in ring) / count + (self.drop if k == 1 else 0) for k in range(3))
            hub = self.point(middle, self.colours[ring[0]], *self.weights[ring[0]])
            # wound against the quads' edges they share, so they face out as the quads do
            self.faces += [(ring[(i + 1) % count], hub, ring[i]) if last else (ring[i], hub, ring[(i + 1) % count]) for i in range(count)]

    def made(self) -> "bpy.types.Object":
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata([(x, -z, y) for x, y, z in self.points], [], self.faces)  # Blender's z is up; the export turns it back
        mesh.validate()
        # every face turned to look out of its closed piece: the game draws only the side a face looks to
        shape = bmesh.new()
        shape.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(shape, faces=shape.faces)
        shape.to_mesh(mesh)
        shape.free()
        colour = mesh.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
        for k, rgba in enumerate(self.colours):
            colour.data[k].color = rgba
        for name, (a, b) in (("parts", (0, 1)), ("more", (2, 3))):
            layer = mesh.uv_layers.new(name=name)
            for polygon in mesh.polygons:
                for loop in polygon.loop_indices:
                    w = self.weights[mesh.loops[loop].vertex_index]
                    layer.data[loop].uv = (w[a], w[b])
        for polygon in mesh.polygons:
            polygon.use_smooth = True
        made = bpy.data.objects.new(self.name, mesh)
        bpy.context.collection.objects.link(made)
        return made


def ring_round(part: Part, middle: tuple, up: tuple, across: tuple, sizes: tuple, sides: int, paint, **weights) -> list[int]:
    """Corners round an oval: sizes are half its width (along across), its reach along up and against it."""
    width, above, below = sizes
    ring = []
    for i in range(sides):
        u = math.tau * i / sides
        c, s = math.cos(u), math.sin(u)
        r = (above if c > 0 else below) * c
        at = tuple(m + width * s * a + r * b for m, a, b in zip(middle, across, up))
        colour, sheen = paint(c, s)
        ring.append(part.point(at, linear(colour), sheen=sheen, **weights))
    return ring


def body() -> Part:
    part = Part("body")
    rings = []
    last = len(BODY_SECTIONS) - 1
    for k, (z, y, w, up, down) in enumerate(BODY_SECTIONS):
        def paint(c, s, k=k):
            if k == last:  # the breast takes some of the neck's purple
                return mix(BODY, BREAST, 0.7), 0.35 * max(c + 0.3, 0)
            if k <= 2 and c > 0.55:  # the white rump between the wing tips
                return mix(BODY, RUMP, (c - 0.55) / 0.25 * (1.0 if k else 0.6)), 0.0
            if k >= 3 and c > 0.5:  # the pale back between the wings
                return mix(BODY, WING, (c - 0.5) / 0.3), 0.0
            return BODY, 0.0
        rings.append(ring_round(part, (0, y, z), (0, 1, 0), (1, 0, 0), (w, up, down), SIDES, paint))
    for k, (z, y, tilt, w, back, front) in enumerate(NECK_SECTIONS):
        t = math.radians(tilt)
        up = (0, math.cos(t), -math.sin(t))  # upright, tilted back
        sheen = (0.7, 1.0, 1.0, 0.6)[k] if k <= 3 else 0.0
        colour = NECK if k <= 3 else HEAD
        head = HEAD_WEIGHTS[k] if k < len(HEAD_WEIGHTS) else 1.0
        middle, size = ((0, y, z), 1.0) if k < 4 else (smaller((0, y, z)), HEAD_SCALE)
        rings.append(ring_round(part, middle, up, (1, 0, 0), (w * size, back * size, front * size), SIDES, lambda c, s, colour=colour, sheen=sheen: (colour, sheen), head=head))
    part.loft(rings)
    return part


def section_at(z: float) -> tuple:
    """The body's upright section at z (middle height, half width, height above and below), drawn on past the vent over the tail."""
    table = [(-0.170, 0.104, 0.012, 0.008, 0.008), (-0.135, 0.108, 0.020, 0.010, 0.010), *BODY_SECTIONS[1:]]
    if z <= table[0][0]:
        return table[0][1:]
    for a, b in zip(table, table[1:]):
        if z <= b[0]:
            t = (z - a[0]) / (b[0] - a[0])
            return tuple(p + (q - p) * t for p, q in zip(a[1:], b[1:]))
    return table[-1][1:]


BARS = ((-0.031, -0.025), (-0.058, -0.052))  # z of the two narrow dark bars across the folded wing
BAR_FROM = 0.42  # they cross only its lower part: from this share of the way down from its top edge
TIPS_FROM = -0.078  # the primaries behind them darken from here to their tips
SLANT = 0.012  # the wing's feathers, and so its bars, lie farther back at its lower edge than at its top


def wing_colour(z: float, share: float) -> tuple:
    """share: how far down the folded wing, from its top edge (0) to its lower one (1)."""
    if share >= BAR_FROM and any(a <= z <= b for a, b in BARS):
        return BAR
    if z < TIPS_FROM:
        return mix(WING, TIPS, (TIPS_FROM - z) / 0.06)
    return mix(WING, BODY, max(z - 0.012, 0) / 0.02)  # the shoulder goes over into the body's grey


def wings() -> Part:
    part = Part("wings")
    # z, the top and bottom edge as angles round the body's section from the top (degrees), and the thickness
    keys = [(0.044, 36, 70, 0.0), (0.032, 24, 98, 0.003), (0.020, 16, 110, 0.006), (-0.020, 12, 106, 0.006),
            (-0.060, 10, 96, 0.006), (-0.100, 8, 76, 0.004), (-0.135, 7, 50, 0.003), (-0.152, 7, 26, 0.002)]
    edges = [z + d for pair in BARS for z in pair for d in (-0.0008, 0.0008)]
    stations = sorted({round(z, 4) for z in [k[0] for k in keys] + edges + [z / 1000 for z in range(40, -150, -25)]}, reverse=True)
    stations = [z for z in stations if keys[-1][0] <= z <= keys[0][0]]
    across = 7  # points along the outer face, and as many back along the inner one
    for side in (1, -1):
        rings = []
        for z in stations:
            k = next(i for i in range(len(keys) - 1) if keys[i + 1][0] <= z)
            a, b = keys[k], keys[k + 1]
            t = (z - a[0]) / (b[0] - a[0])
            top, bottom, thick = (p + (q - p) * t for p, q in zip(a[1:], b[1:]))
            y, w, up, down = section_at(z)
            ring = []
            for face in (0, 1):
                for i in range(across):
                    share = 1 - i / (across - 1) if face else i / (across - 1)
                    u = math.radians(top + (bottom - top) * share)
                    c, s = math.cos(u), math.sin(u)
                    # the inner face lies just inside the body, and the outer one meets it there at both edges, so no rim shows
                    lift = -0.0012 if face else -0.0012 + thick * (1 - (abs(share - 0.5) * 2) ** 2)
                    at = (side * (w + lift) * s, y + ((up if c > 0 else down) + lift) * c, z + SLANT * (share - 0.5))
                    ring.append(part.point(at, linear(wing_colour(z, share)), wing=1.0))
            rings.append(ring)
        part.loft(rings if side > 0 else [r[::-1] for r in rings])
    return part


def tail() -> Part:
    part = Part("tail")
    rings = []
    end, round_m = -0.182, 0.026  # the folded fan's end is rounded over its last round_m
    for z in [-0.092, -0.110, -0.128, -0.146, -0.156, -0.160, -0.1608, -0.168, -0.175, -0.1795, -0.1815]:
        t = (z + 0.092) / (end + 0.092)
        rounding = math.sqrt(max(1 - ((z - (end + round_m)) / round_m) ** 2, 0.04)) if z < end + round_m else 1.0
        y, w, thick = 0.112 - 0.018 * t, (0.022 + 0.014 * t) * rounding, (0.0075 - 0.0035 * t) * (0.35 + 0.65 * rounding)  # thin at its edge
        colour = BAND if z < -0.1604 else TAIL
        rings.append(ring_round(part, (0, y, z), (0, 1, 0), (1, 0, 0), (w, thick, thick * 0.8), 10, lambda c, s, colour=colour: (colour, 0.0)))
    part.loft(rings)
    return part


def tube(part: Part, path: list, sides: int, colour: tuple, **weights) -> None:
    """A round piece through points of path, each (point, radius, its own weights)."""
    rings = []
    for k, (at, radius, own) in enumerate(path):
        before, after = path[max(k - 1, 0)][0], path[min(k + 1, len(path) - 1)][0]
        along = _unit(tuple(b - a for a, b in zip(before, after)))
        across = _unit(_cross(along, (0.0, 1.0, 0.0) if abs(along[1]) < 0.9 else (1.0, 0.0, 0.0)))
        rings.append(ring_round(part, at, _cross(along, across), across, (radius, radius, radius), sides, lambda c, s: (colour, 0.0), **(weights | own)))
    part.loft(rings)


def ball(part: Part, middle: tuple, radii: tuple, colour_of, rows: int = 5, sides: int = 8, **weights) -> None:
    rings = []
    for r in range(1, rows):
        v = math.pi * r / rows
        ring = []
        for i in range(sides):
            u = math.tau * i / sides
            normal = (math.sin(v) * math.cos(u), math.cos(v), math.sin(v) * math.sin(u))
            at = tuple(m + n * q for m, n, q in zip(middle, normal, radii))
            ring.append(part.point(at, linear(colour_of(normal)), **weights))
        rings.append(ring)
    part.loft(rings)


EYE_AT = (0.2455, 0.1035)  # height and z of the eye's middle, before the head is drawn smaller
EYE_RADIUS = 0.0026


def head_things(eye_x: float) -> Part:
    """eye_x: where the head's surface is, beside the eye (found on the smoothed body, see build)."""
    part = Part("bill and eyes")
    s = HEAD_SCALE
    tube(part, [(smaller(at), r * s, {}) for at, r in (((0, 0.2405, 0.118), 0.0052), ((0, 0.2385, 0.131), 0.0036), ((0, 0.2355, 0.141), 0.0022), ((0, 0.2325, 0.1465), 0.0006))], 6, BILL, head=1.0)
    ball(part, smaller((0, 0.2440, 0.1215)), (0.0042 * s, 0.0026 * s, 0.0052 * s), lambda n: CERE, rows=4, sides=8, head=1.0)
    y, z = smaller((0, *EYE_AT))[1:]
    for side in (1, -1):
        eye(part, side, eye_x, y, z)
    return part


def eye(part: Part, side: int, surface_x: float, y: float, z: float) -> None:
    """A low dome on the side of the head, 0.4 mm proud of the feathers: a dark pupil in an orange ring, sunk into the head behind."""
    rings = []
    # the first ring is tiny: the fan that shuts it faces into the head, so it must not show
    for share, out, colour in ((0.04, 0.0004, PUPIL), (0.45, 0.0004, PUPIL), (0.52, 0.00035, EYE), (1.0, 0.0, EYE), (0.85, -0.0015, EYE)):
        ring = []
        for i in range(8):
            u = math.tau * i / 8 * -side  # wound so the faces look out of the head on either side
            ring.append(part.point((side * (surface_x + out), y + EYE_RADIUS * share * math.cos(u), z + EYE_RADIUS * share * math.sin(u)), linear(colour), head=1.0))
        rings.append(ring)
    part.loft(rings)


def legs() -> Part:
    part = Part("legs", drop=0.0)
    for side in (1, -1):
        hip, ankle = (side * 0.016, 0.052, 0.000), (side * 0.020, 0.006, 0.010)
        tube(part, [(hip, 0.0052, {"leg": 0.0}), ((side * 0.018, 0.030, 0.004), 0.0038, {"leg": 0.4}), (ankle, 0.0031, {"leg": 1.0})], 6, FEET)
        for turn, long in ((-0.42, 0.030), (0.0, 0.034), (0.42, 0.030), (math.pi, 0.016)):
            a = turn + side * 0.08
            tip = (ankle[0] + long * math.sin(a), 0.0018, ankle[2] + long * math.cos(a))
            middle = ((ankle[0] + tip[0]) / 2, 0.003, (ankle[2] + tip[2]) / 2)
            tube(part, [(ankle, 0.0024, {}), (middle, 0.0019, {}), (tip, 0.0009, {})], 4, FEET, leg=1.0)
    return part


def _cross(a: tuple, b: tuple) -> tuple:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(a: tuple) -> tuple:
    long = math.hypot(*a) or 1.0
    return tuple(v / long for v in a)


def head_side(body_object: "bpy.types.Object") -> float:
    """How far out the smoothed head's surface is at the eye: smoothing draws a body in from the rings it was made from."""
    y, z = smaller((0, *EYE_AT))[1:]
    seen = body_object.evaluated_get(bpy.context.evaluated_depsgraph_get())
    hit, at, _, _ = seen.ray_cast(Vector((0.1, -z, y - DROP)), Vector((-1.0, 0.0, 0.0)))  # in Blender's axes
    if not hit:
        raise RuntimeError("no head beside the eye")
    return at.x


def build() -> "bpy.types.Object":
    first = body().made()
    smooth = first.modifiers.new("smooth", "SUBSURF")
    smooth.levels = smooth.render_levels = 1
    smooth.uv_smooth = "NONE"  # the weights in the UVs blend straight across
    objects = [first, wings().made(), tail().made(), head_things(head_side(first)).made(), legs().made()]
    view = bpy.context.view_layer
    for made in objects:
        made.select_set(True)
    view.objects.active = objects[0]
    bpy.ops.object.convert(target="MESH")
    bpy.ops.object.join()
    bird = view.objects.active
    bird.name = bird.data.name = "pigeon"
    bird.data.color_attributes.active_color = bird.data.color_attributes["Col"]
    return bird


def look(folder: Path) -> None:
    """Pictures of the bird from four sides in plain light, its colours as they are."""
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    shading = scene.display.shading
    shading.light, shading.color_type = "STUDIO", "VERTEX"
    scene.render.resolution_x, scene.render.resolution_y = 900, 700
    camera = bpy.data.objects.new("eye", bpy.data.cameras.new("eye"))
    camera.data.lens = 85
    scene.collection.objects.link(camera)
    scene.camera = camera
    folder.mkdir(parents=True, exist_ok=True)
    target = Vector((0.0, 0.0, 0.13))  # Blender's axes
    for name, way in {"side": (1, 0, 0.12), "front3q": (0.7, -0.75, 0.35), "back3q": (-0.6, 0.8, 0.5), "top": (0.05, 0.02, 1)}.items():
        camera.location = target + Vector(way).normalized() * 0.95
        camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(folder / f"pigeon_{name}.png")
        bpy.ops.render.render(write_still=True)


def main() -> None:
    given = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    folder = None
    if "--look" in given:
        at = given.index("--look")
        folder, given = Path(given[at + 1]), given[:at] + given[at + 2:]
    out = Path(given[0]) if given else OUT
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bird = build()
    triangles = sum(len(p.vertices) - 2 for p in bird.data.polygons)
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", use_selection=True, export_materials="NONE", export_vertex_color="ACTIVE",
                              export_texcoords=True, export_normals=True, export_apply=True)
    print(f"{out}: {out.stat().st_size / 1024:.0f} KB, {triangles} triangles, {len(bird.data.vertices)} corners")
    if folder:
        look(folder)


main()
