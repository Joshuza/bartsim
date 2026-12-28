"""Headless Blender: the small everyday things that stand, hang and lie in the stations, one small mesh for each kind.

Bins, cones, a cleaner's cart, notices, cabinets, cameras, pigeons, and flat marks for gum, scuffs and stains. What each station gets
and where is worked out by pipeline/place_dressing.py from photos of it, and sim/src/stationDressing.js draws the copies. All kinds
share the picture sheet of dressing_sheet.py. Sizes are in metres. Where no source is named they are read off the photos against
things of known size (the 0.61 m yellow strip, a 2.1 m door), so they are [ASSUMED] to a few centimetres.

Every kind is built as the game sees it: x to the right, y up, z toward whoever looks at it. What stands has its foot at the origin,
what hangs on a wall its back (z 0), what hangs from a ceiling its top. A mark is a flat square facing +z.

  /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python $PWD/blender/build_station_dressing.py -- [OUT]
Writes assets/sf/dressing.glb.
"""
import math
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_shadows import against_wall, standing as standing_on  # noqa: E402
from dressing_sheet import BRICK_ACROSS, BRICK_M, BRICK_UP, MARKS, uv_box  # noqa: E402

# The brick wall benches of 12th and 19th St are this many bricks long, 3.05 m. The end faces of the one in
# Train_on_the_lower_level_at_19th_Street_Oakland_station, July 2018, are 209 and 150 pixels high and its lens gives 2.6 to 3.2 m; at 12th St,
# YouTube c36XY7X89Zs t1177, three riders and a suitcase stand before one that ends within 4 m, where the framed maps begin
LEDGE_BRICKS = 15
OUT = Path(__file__).resolve().parents[1] / "assets" / "sf" / "dressing.glb"
Point = tuple[float, float, float]


class Kind:
    """The faces of one thing, each with its corners, their places in the sheet, and whether it is part of a round surface."""

    def __init__(self) -> None:
        self.faces: list[tuple[list[Point], list[tuple[float, float]], bool]] = []

    def face(self, corners: list[Point], picture: str, shares: list[tuple[float, float]] | None = None, smooth: bool = False) -> None:
        u0, v0, u1, v1 = uv_box(picture)
        shares = shares or [(0, 0), (1, 0), (1, 1), (0, 1)][:len(corners)]
        self.faces.append((corners, [(u0 + (u1 - u0) * a, v0 + (v1 - v0) * b) for a, b in shares], smooth))

    def box(self, low: Point, high: Point, picture: str, front: str | None = None, skip: str = "") -> "Kind":
        """A box. front: another picture for its +z side. skip: sides nobody sees, of "x X y Y z Z" (low and high)."""
        (x0, y0, z0), (x1, y1, z1) = low, high
        sides = {"Z": [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], "z": [(x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)],
                 "X": [(x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1)], "x": [(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)],
                 "Y": [(x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0)], "y": [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)]}
        for side, corners in sides.items():
            if side not in skip:
                self.face(corners, front if side == "Z" and front else picture)
        return self

    def tube(self, path: list[tuple[Point, float]], picture: str, sides: int = 6, closed: bool = False) -> "Kind":
        """A round bar through the points of path, each with its radius. The picture runs along it, its foot at the start."""
        count = len(path)
        rings = []
        for k, (middle, radius) in enumerate(path):
            before, after = path[(k - 1) % count if closed else max(k - 1, 0)][0], path[(k + 1) % count if closed else min(k + 1, count - 1)][0]
            along = _unit(tuple(b - a for a, b in zip(before, after)))
            across = _unit(_cross(along, (0.0, 0.0, 1.0) if abs(along[2]) < 0.9 else (1.0, 0.0, 0.0)))
            other = _cross(along, across)
            turns = [math.tau * i / sides for i in range(sides)]
            rings.append([tuple(m + radius * (math.cos(t) * a + math.sin(t) * b) for m, a, b in zip(middle, across, other)) for t in turns])
        for k in range(count if closed else count - 1):
            low, high = rings[k], rings[(k + 1) % count]
            v0, v1 = k / count, (k + 1) / count
            for i in range(sides):
                j = (i + 1) % sides
                self.face([low[i], low[j], high[j], high[i]], picture, [(i / sides, v0), ((i + 1) / sides, v0), ((i + 1) / sides, v1), (i / sides, v1)], True)
        if not closed and path[-1][1] > 0.02:
            top = rings[-1]
            for i in range(1, sides - 1):
                self.face([top[0], top[i], top[i + 1]], picture, [(0.5, 0.95)] * 3)
        return self

    def made(self, name: str) -> "bpy.types.Object":
        corners, faces, places = [], [], []
        for points, shares, _ in self.faces:
            faces.append(tuple(range(len(corners), len(corners) + len(points))))
            corners += [(x, -z, y) for x, y, z in points]  # Blender's z is up; the export turns it back
            places += shares
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(corners, [], faces)
        layer = mesh.uv_layers.new(name="UVMap")
        for loop, place in zip(layer.data, places):
            loop.uv = place
        for polygon, (_, _, smooth) in zip(mesh.polygons, self.faces):
            polygon.use_smooth = smooth
        if any(smooth for *_, smooth in self.faces):
            _weld(mesh)
        made = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(made)
        return made


def _weld(mesh) -> None:
    import bmesh
    work = bmesh.new()
    work.from_mesh(mesh)
    bmesh.ops.remove_doubles(work, verts=work.verts, dist=1e-5)
    work.to_mesh(mesh)
    work.free()


def _cross(a: Point, b: Point) -> Point:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(a: Point) -> Point:
    long = math.hypot(*a) or 1.0
    return tuple(v / long for v in a)


def ring(middle: Point, radius: float, thick: float, count: int = 14) -> list[tuple[Point, float]]:
    """The middle line of a wheel that faces +z."""
    x, y, z = middle
    return [((x + radius * math.cos(math.tau * k / count), y + radius * math.sin(math.tau * k / count), z), thick) for k in range(count)]


def sheet_on(width: float, high: float, picture: str, deep: float = 0.004, edge: str = "paper") -> Kind:
    """Something flat on a wall, its middle at the origin."""
    return Kind().box((-width / 2, -high / 2, 0), (width / 2, high / 2, deep), edge, picture, "z")


def standing() -> dict[str, Kind]:
    cone = Kind().box((-0.18, 0, -0.18), (0.18, 0.03, 0.18), "rubber", skip="y")
    cone.tube([((0, 0.03, 0), 0.125), ((0, 0.24, 0), 0.088), ((0, 0.50, 0), 0.050), ((0, 0.71, 0), 0.022)], "cone", 10)  # a 28 in cone with two white bands, MUTCD 6F.64

    wet = Kind()
    for way in (1, -1):  # two boards that lean on each other
        foot, head = 0.17 * way, 0.012 * way
        x = 0.14 * way
        wet.face([(-x, 0, foot), (x, 0, foot), (x * 0.82, 0.64, head), (-x * 0.82, 0.64, head)], "wet_floor")
        wet.face([(x, 0, foot - 0.01 * way), (-x, 0, foot - 0.01 * way), (-x * 0.82, 0.64, head - 0.01 * way), (x * 0.82, 0.64, head - 0.01 * way)], "yellow")

    # MacArthur July 2026 and West Oakland March 2025: a square pale bin with a hood over the openings
    square = Kind().box((-0.27, 0.05, -0.27), (0.27, 1.0, 0.27), "white", "bin_front", "yz")
    square.face([(0.27, 0.05, -0.27), (-0.27, 0.05, -0.27), (-0.27, 1.0, -0.27), (0.27, 1.0, -0.27)], "bin_front")
    square.box((-0.30, 1.0, -0.30), (0.30, 1.06, 0.30), "grey").box((-0.23, 0, -0.23), (0.23, 0.05, 0.23), "black", skip="yY")

    # El Cerrito del Norte March 2018 (Northbound_train, Southbound_train): a square bin of exposed pebbles with a sloping steel hood, open on
    # four sides. Read against the 0.71 m cone in front of it
    stone = Kind().box((-0.31, 0.04, -0.31), (0.31, 0.84, 0.31), "aggregate", skip="yY").box((-0.27, 0, -0.27), (0.27, 0.04, 0.27), "black", skip="yY")
    stone.face([(-0.31, 0.84, 0.31), (0.31, 0.84, 0.31), (0.31, 0.84, -0.31), (-0.31, 0.84, -0.31)], "steel_dark")
    low, high, foot, head = 0.30, 0.22, 0.84, 1.03
    for way in range(4):  # each side of the hood: a frame round the dark opening
        turn = lambda x, y, z, way=way: ((x, y, z), (z, y, -x), (-x, y, -z), (-z, y, x))[way]  # noqa: E731
        out = lambda y: low + (high - low) * (y - foot) / (head - foot)  # noqa: E731
        stone.face([turn(-out(foot), foot, out(foot)), turn(out(foot), foot, out(foot)), turn(out(head), head, out(head)), turn(-out(head), head, out(head))], "steel")
        y0, y1 = foot + 0.035, head - 0.035
        stone.face([turn(0.045 - out(y0), y0, out(y0) + 0.004), turn(out(y0) - 0.045, y0, out(y0) + 0.004), turn(out(y1) - 0.045, y1, out(y1) + 0.004), turn(0.045 - out(y1), y1, out(y1) + 0.004)], "black")
    stone.face([(-high, head, high), (high, head, high), (high, head, -high), (-high, head, -high)], "steel")

    # Richmond April 2018: a round bin of dark mesh with the bag folded over its rim
    drum = Kind().tube([((0, 0, 0), 0.27), ((0, 0.78, 0), 0.29)], "grille", 14)
    drum.tube([((0, 0.74, 0), 0.305), ((0, 0.86, 0), 0.30), ((0, 0.87, 0), 0.24), ((0, 0.70, 0), 0.20)], "black", 14)

    cart = Kind().box((-0.30, 0.14, -0.55), (0.30, 0.20, 0.55), "grey").box((-0.28, 0.20, -0.02), (0.28, 0.95, 0.04), "grey").box((-0.28, 0.20, -0.53), (0.28, 0.24, -0.02), "grey")
    cart.box((-0.25, 0.30, 0.06), (0.25, 0.98, 0.52), "yellow").box((-0.22, 0.60, -0.50), (0.22, 0.64, -0.02), "grey")
    cart.box((-0.18, 0.64, -0.46), (0.02, 0.88, -0.30), "blue").box((0.05, 0.64, -0.44), (0.18, 0.84, -0.28), "white").box((-0.16, 0.24, -0.46), (0.16, 0.50, -0.12), "yellow")
    cart.tube([((0.0, 0.40, -0.25), 0.014), ((0.10, 1.40, -0.42), 0.014)], "wood", 5)
    for x in (-0.25, 0.25):
        cart.tube([((x, 0.20, 0.53), 0.014), ((x, 1.02, 0.55), 0.014)], "steel", 5)
        for z in (-0.45, 0.45):
            cart.box((x - 0.02, 0, z - 0.07), (x + 0.02, 0.14, z + 0.07), "black")
    cart.tube([((-0.25, 1.02, 0.55), 0.016), ((0.25, 1.02, 0.55), 0.016)], "steel", 5)

    # SFO February 2020: posts with a red belt between them. Two posts and the belt, the belt along x
    belt = Kind()
    for x in (-0.95, 0.95):
        belt.tube([((x, 0, 0), 0.165), ((x, 0.025, 0), 0.15), ((x, 0.03, 0), 0.032), ((x, 0.97, 0), 0.032)], "steel_dark", 10)
    belt.box((-0.92, 0.86, -0.004), (0.92, 0.91, 0.004), "red")

    # a bicycle that leans on what is behind it (Civic Center, MacArthur July 2026): 26 in wheels, 1.02 m apart
    bike = Kind()
    lean = lambda x, y, z=0.0: (x, y * 0.985, z + 0.20 - 0.17 * y)  # noqa: E731
    for x in (-0.51, 0.51):
        bike.tube([(lean(a, b), thick) for (a, b, _), thick in ring((x, 0.34, 0), 0.315, 0.022)], "black", 4, True)
        for k in range(4):
            a = math.pi * (k + 0.3) / 4
            bike.tube([(lean(x - 0.31 * math.cos(a), 0.34 - 0.31 * math.sin(a)), 0.004), (lean(x + 0.31 * math.cos(a), 0.34 + 0.31 * math.sin(a)), 0.004)], "steel", 3)
    hub, crank, seat, head, fork = (-0.51, 0.34), (-0.08, 0.30), (-0.20, 0.78), (0.34, 0.80), (0.51, 0.34)
    for a, b, thick, colour in ((crank, seat, 0.016, "blue"), (crank, head, 0.018, "blue"), (seat, head, 0.016, "blue"), (hub, crank, 0.011, "blue"), (hub, seat, 0.010, "blue"),
                                (head, fork, 0.013, "steel"), (seat, (-0.23, 0.92), 0.013, "steel"), (head, (0.31, 0.97), 0.013, "steel")):
        bike.tube([(lean(*a), thick), (lean(*b), thick)], colour, 5)
    bike.tube([(lean(-0.36, 0.93), 0.05), (lean(-0.24, 0.95), 0.055), (lean(-0.09, 0.94), 0.015)], "black", 5)
    bike.tube([(lean(0.33, 0.98, -0.02), 0.014), (lean(0.36, 0.98, 0.26), 0.014)], "black", 5)
    bike.tube([(lean(-0.08, 0.30, -0.02), 0.085), (lean(-0.08, 0.30, 0.02), 0.085)], "steel_dark", 8)

    kinds = {"cone": cone, "wet_floor": wet, "bin_square": square, "bin_round": drum, "bin_stone": stone, "cart": cart, "belt": belt, "bicycle": bike}
    return kinds | benches() | {"pigeon": pigeon(False), "pigeon_pecking": pigeon(True)} | lying()


def slab(kind: Kind, low: Point, high: Point, picture: str, skip: str = "") -> Kind:
    """A block of stone whose picture is laid in squares along it, not drawn out over its length."""
    count = max(1, round((high[0] - low[0]) / 0.7))
    step = (high[0] - low[0]) / count
    for k in range(count):
        kind.box((low[0] + k * step, low[1], low[2]), (low[0] + (k + 1) * step, high[1], high[2]), picture, skip=skip + ("x" if k else "") + ("X" if k < count - 1 else ""))
    return kind


def disc(radius: float, top: float, thick: float, foot: float, picture: str) -> Kind:
    """A round seat with a softened rim on a narrower drum."""
    made = Kind().tube([((0, 0, 0), foot), ((0, top - thick, 0), foot)], "concrete", 20)
    made.tube([((0, top - thick, 0), foot), ((0, top - thick + 0.001, 0), radius - 0.015), ((0, top - thick + 0.02, 0), radius), ((0, top - 0.015, 0), radius), ((0, top, 0), radius - 0.015)], picture, 28)
    return made


# [PHOTO] BART_train_at_Montgomery_station_October_2017: the stones of the bench's top from its middle out, each to this part of its
# radius (measured in bench_top_drawn.py, which draws the same top for Montgomery's own benches)
RINGS = ((0.24, "grey"), (0.34, "white"), (0.72, "aggregate"), (0.82, "white"), (0.92, "aggregate"), (1.0, "white"))


def ringed(radius: float, top: float, foot: float, foot_high: float, sides: int = 36) -> Kind:
    """Montgomery's and Powell's round bench: a thick pale drum on a dark foot set back under it, with rings of stone in its top."""
    made = Kind().tube([((0, 0, 0), foot), ((0, foot_high + 0.01, 0), foot)], "steel_dark", sides)
    made.tube([((0, foot_high, 0), foot - 0.02), ((0, foot_high + 0.001, 0), radius - 0.01), ((0, foot_high + 0.02, 0), radius), ((0, top - 0.015, 0), radius), ((0, top - 0.001, 0), radius - 0.012)], "white", sides)
    flat, stone_m = radius - 0.012, 0.7  # one picture of stone is this wide
    inner = 0.0
    for part, stone in RINGS:
        near, far = inner * flat, part * flat
        for k in range(sides):
            a, z = math.tau * k / sides, math.tau * (k + 1) / sides
            at = lambda reach, turn: (reach * math.cos(turn), top, -reach * math.sin(turn))  # noqa: E731
            wide, low, deep = 2 * far * math.sin(math.pi / sides) / stone_m, 2 * near * math.sin(math.pi / sides) / stone_m, (far - near) / stone_m
            points, shares = [at(far, a), at(far, z)], [(0.0, 0.0), (wide, 0.0)]
            points, shares = points + ([at(near, z), at(near, a)] if near else [(0.0, top, 0.0)]), shares + ([(low, deep), (0.0, deep)] if near else [(0.0, deep)])
            made.face(points, stone, shares)
        inner = part
    return made


def benches() -> dict[str, Kind]:
    """The seats, each 0.46 m high and with its long side along x. What each is read off is in dressing_mix.py BENCHES."""
    seat = 0.46
    # Millbrae, Platforms_1_and_2_of_Millbrae_BART_station_south August 2026: a thick speckled top on two pale blocks
    terrazzo = slab(Kind(), (-0.90, seat - 0.12, -0.34), (0.90, seat, 0.34), "terrazzo")
    for x in (-0.52, 0.52):
        terrazzo.box((x - 0.19, 0, -0.26), (x + 0.19, seat - 0.12, 0.26), "concrete", skip="yY")
    # MacArthur, Balboa Park, Richmond: a cast slab on two feet set back from its ends
    plain = slab(Kind(), (-1.20, seat - 0.11, -0.30), (1.20, seat, 0.30), "aggregate")
    for x in (-0.72, 0.72):
        plain.box((x - 0.14, 0, -0.21), (x + 0.14, seat - 0.11, 0.21), "concrete", skip="yY")
    # 16th and 24th St September 2017, August 2018: a wide slab on one long foot, set back all round
    wide = slab(Kind(), (-1.70, seat - 0.13, -0.65), (1.70, seat, 0.65), "aggregate")
    slab(wide, (-1.35, 0, -0.38), (1.35, seat - 0.13, 0.38), "concrete", "yY")
    # Platform_3_of_Daly_City_station_south August 2026: a long flat seat of grey slats held off the wall on short arms, no back, no legs
    slats = Kind()
    for k in range(5):
        slats.box((-1.80, seat - 0.05, -0.21 + 0.086 * k), (1.80, seat, -0.134 + 0.086 * k), "steel_dark", skip="z" if k == 0 else "")
    for x in (-1.45, 0.0, 1.45):
        slats.box((x - 0.04, seat - 0.13, -0.21), (x + 0.04, seat - 0.05, 0.16), "steel_dark", skip="Yz")
    # 12th St lower level, YouTube c36XY7X89Zs t1177: a ledge of brick along the brick wall. 19th St has the same in its blue:
    # Train_on_the_lower_level_at_19th_Street_Oakland_station July 2018. Its top is the same brick laid across the seat, its edges are
    # square, and a narrow pale strip runs round its foot (also Trains_at_19th_Street, July 2018; Yellow_Line_train, April 2024)
    def ledge(brick: str) -> Kind:
        made = Kind()
        across, up = BRICK_ACROSS * BRICK_M[0], BRICK_UP * BRICK_M[1]  # metres in the picture
        half, deep, tall = LEDGE_BRICKS * BRICK_M[0] / 2, 0.50 / across, seat / up
        for left in range(0, LEDGE_BRICKS, BRICK_ACROSS):
            part = min(BRICK_ACROSS, LEDGE_BRICKS - left) / BRICK_ACROSS
            x0 = left * BRICK_M[0] - half
            made.face([(x0, 0, 0.25), (x0 + part * across, 0, 0.25), (x0 + part * across, seat, 0.25), (x0, seat, 0.25)], brick, [(0, 0), (part, 0), (part, tall), (0, tall)])
        for way in (1, -1):
            made.face([(way * half, 0, 0.25 * way), (way * half, 0, -0.25 * way), (way * half, seat, -0.25 * way), (way * half, seat, 0.25 * way)], brick, [(0, 0), (deep, 0), (deep, tall), (0, tall)])
        x0 = -half
        while x0 < half - 1e-6:
            x1 = min(half, x0 + up)
            part = (x1 - x0) / up
            made.face([(x0, seat, 0.25), (x1, seat, 0.25), (x1, seat, -0.25), (x0, seat, -0.25)], brick, [(0, 0), (0, part), (deep, part), (deep, 0)])
            x0 = x1
        made.box((-half - 0.02, 0, 0.25), (half + 0.02, 0.025, 0.27), "grey", skip="yz")
        for low, high in ((-half - 0.02, -half), (half, half + 0.02)):
            made.box((low, 0, -0.25), (high, 0.025, 0.25), "grey", skip="yzZ" + ("X" if low < 0 else "x"))
        return made

    # 24th St, YouTube RhxxcmFYmvM t36 to 77: a pale ledge along the tiled pier, held off it by short dark arms
    along = slab(Kind(), (-3.0, seat - 0.13, -0.18), (3.0, seat, 0.30), "aggregate")
    for k in range(6):
        along.box((-2.6 + 1.04 * k - 0.05, seat - 0.24, -0.25), (-2.6 + 1.04 * k + 0.05, seat - 0.10, 0.12), "black")
    # North Berkeley, YouTube OdRCbAlknHc t70 and t335: two benches of wooden slats back to back on dark legs
    wood = Kind()
    for way in (1, -1):
        for k in range(4):
            a, b = sorted((way * (0.09 + 0.118 * k), way * (0.195 + 0.118 * k)))
            wood.box((-1.15, seat - 0.035, a), (1.15, seat, b), "wood_red")
        for k in range(3):
            a, b = sorted((way * (0.075 - 0.018 * k), way * (0.045 - 0.018 * k)))
            wood.box((-1.15, seat + 0.09 + 0.12 * k, a), (1.15, seat + 0.19 + 0.12 * k, b), "wood_red")
    for x in (-0.85, 0.85):
        wood.box((x - 0.03, 0, -0.30), (x + 0.03, 0.05, 0.30), "black").box((x - 0.03, 0.05, -0.04), (x + 0.03, seat - 0.075, 0.04), "black", skip="yY")
        wood.box((x - 0.03, seat - 0.075, -0.52), (x + 0.03, seat - 0.035, 0.52), "black").box((x - 0.025, seat, -0.012), (x + 0.025, seat + 0.40, 0.012), "black", skip="y")

    # Colma, Platforms August 2026: cast concrete with a back
    back = slab(Kind(), (-0.95, seat - 0.12, -0.27), (0.95, seat, 0.30), "aggregate")
    slab(back, (-0.95, seat, -0.27), (0.95, seat + 0.38, -0.14), "aggregate", "y")
    slab(back, (-0.72, 0, -0.20), (0.72, seat - 0.12, 0.20), "concrete", "yY")
    # North Berkeley, Civic Center: a disc on a drum; Montgomery and Powell St: a larger one with a ringed top
    return {"bench_terrazzo": terrazzo, "bench_slab": plain, "bench_wide": wide, "bench_slat": slats, "bench_brick": ledge("brick"), "bench_brick_blue": ledge("brick_blue"), "bench_back": back, "bench_ledge": along, "bench_wood": wood,
            "bench_round": disc(0.70, seat, 0.13, 0.46, "aggregate"), "bench_round_large": ringed(1.20, 0.48, 1.10, 0.12),
            "bin_tall": Kind().tube([((0, 0, 0), 0.25), ((0, 0.04, 0), 0.27), ((0, 0.86, 0), 0.27), ((0, 0.90, 0), 0.25), ((0, 0.90, 0), 0.15), ((0, 0.80, 0), 0.14)], "aggregate", 18)}


def bench_marks() -> dict[str, Kind]:
    """The shadow of each bench and tall bin, over its foot as benches() makes it (bench_shadows.py)."""
    seat, ledge = 0.46, LEDGE_BRICKS * BRICK_M[0] / 2
    shadows = {
        "bench_terrazzo": standing_on(Kind(), 0.76, 0.22, 0.34), "bench_slab": standing_on(Kind(), 1.05, 0.18, 0.34), "bench_wide": standing_on(Kind(), 1.45, 0.45, 0.42),
        "bench_back": standing_on(Kind(), 0.78, 0.20, 0.34), "bench_wood": standing_on(Kind(), 0.95, 0.25, 0.42, 0.25),
        "bench_round": standing_on(Kind(), 0, 0, 0.42, 0.0, 0.46), "bench_round_large": standing_on(Kind(), 0, 0, 0.36, 0.0, 1.10), "bin_tall": standing_on(Kind(), 0, 0, 0.24, 0.0, 0.25),
        "bench_brick": against_wall(Kind(), ledge, 0.25, -0.25, 0.0, seat), "bench_brick_blue": against_wall(Kind(), ledge, 0.25, -0.25, 0.0, seat),
        "bench_slat": against_wall(Kind(), 1.70, 0.10, -0.21, seat - 0.13, seat, 0.30), "bench_ledge": against_wall(Kind(), 2.90, 0.20, -0.25, seat - 0.24, seat - 0.10, 0.30),
    }
    return {f"mark_under_{name}": shadow for name, shadow in shadows.items()}


def pigeon(pecking: bool) -> Kind:
    """A rock dove, 34 cm from bill to tail, looking along +z: pale folded wings with two dark bars, a dark neck and head, a flat tail
    with a dark end (the bird of APigeonWaitingForATrainAtEmbarcaderoStation). Pecking, its head is at the floor."""
    bird = Kind()
    bird.tube([((0, 0.142, -0.115), 0.016), ((0, 0.145, -0.065), 0.042), ((0, 0.148, -0.005), 0.058), ((0, 0.150, 0.045), 0.054), ((0, 0.155, 0.080), 0.034)], "bird", 8)
    if pecking:
        bird.tube([((0, 0.160, 0.060), 0.036), ((0, 0.130, 0.105), 0.027), ((0, 0.085, 0.130), 0.018)], "bird_dark", 7)
        bird.tube([((0, 0.090, 0.128), 0.015), ((0, 0.066, 0.138), 0.024), ((0, 0.046, 0.146), 0.020), ((0, 0.034, 0.150), 0.008)], "bird_dark", 7)
        bird.tube([((0, 0.036, 0.150), 0.007), ((0, 0.006, 0.160), 0.002)], "black", 4)
    else:
        bird.tube([((0, 0.165, 0.060), 0.038), ((0, 0.205, 0.088), 0.027), ((0, 0.245, 0.098), 0.018)], "bird_dark", 7)
        bird.tube([((0, 0.240, 0.094), 0.015), ((0, 0.258, 0.102), 0.024), ((0, 0.272, 0.112), 0.021), ((0, 0.276, 0.122), 0.008)], "bird_dark", 7)
        bird.tube([((0, 0.262, 0.120), 0.007), ((0, 0.252, 0.152), 0.002)], "black", 4)
    for up in (1, -1):  # the tail, seen from above and from below
        y = 0.002 * up
        root, band, end = [(0.022, 0.150 + y, -0.095), (-0.022, 0.150 + y, -0.095)], [(0.034, 0.136 + y, -0.165), (-0.034, 0.136 + y, -0.165)], [(0.040, 0.130 + y, -0.195), (-0.040, 0.130 + y, -0.195)]
        for near, far, colour in ((root, band, "bird"), (band, end, "bird_dark")):
            bird.face([*near, *far[::-1]][::up], colour)
    for x in (-0.026, 0.026):
        bird.tube([((x, 0.10, 0.012), 0.006), ((x, 0.005, 0.014), 0.004)], "pink", 4).box((x - 0.010, 0, 0.0), (x + 0.010, 0.006, 0.045), "pink", skip="y")
        side = math.copysign(1, x)
        wing = lambda out, y, z: (side * out, y, z)  # noqa: E731
        shoulder, middle, tip = [wing(0.046, 0.193, 0.058), wing(0.064, 0.128, 0.050)], [wing(0.047, 0.196, -0.030), wing(0.067, 0.128, -0.035)], [wing(0.022, 0.160, -0.140), wing(0.024, 0.146, -0.140)]
        for (a, b), (c, d), colour in ((shoulder, middle, "bird_wing"), (middle, tip, "bird_wing")):
            bird.face([a, c, d, b][::int(side)], colour)
        for z in (-0.045, -0.080):  # the two bars across it
            share = (-0.035 - z) / 0.105
            high, low = (tuple(p + (q - p) * share for p, q in zip(middle[k], tip[k])) for k in (0, 1))
            bar = [(high[0] + side * 0.002, high[1], z), (high[0] + side * 0.002, high[1], z - 0.014), (low[0] + side * 0.002, low[1], z - 0.014), (low[0] + side * 0.002, low[1], z)]
            bird.face(bar[::int(side)], "bird_dark")
    return bird


def lying() -> dict[str, Kind]:
    paper = Kind().box((-0.19, 0, -0.14), (0.19, 0.010, 0.14), "paper", skip="yY")
    paper.face([(-0.19, 0.010, 0.14), (0.19, 0.010, 0.14), (0.19, 0.013, -0.14), (-0.19, 0.010, -0.14)], "newspaper")
    paper.face([(-0.17, 0.014, 0.10), (0.20, 0.011, 0.16), (0.16, 0.024, -0.11), (-0.20, 0.016, -0.15)], "newspaper")  # a loose sheet on top
    cup = Kind().tube([((0, 0, 0), 0.030), ((0, 0.105, 0), 0.042)], "paper", 10).tube([((0, 0.104, 0), 0.045), ((0, 0.114, 0), 0.044), ((0, 0.118, 0), 0.036)], "white", 10)
    cup.tube([((0, 0.032, 0), 0.0345), ((0, 0.078, 0), 0.0405)], "wood", 10)
    return {"newspaper": paper, "cup": cup}


def on_walls() -> dict[str, Kind]:
    kinds = {f"notice_{i}": sheet_on(0.30, 0.41, f"notice_{i}") for i in range(4)}
    for i in range(4):  # a 24 x 36 in sheet behind a narrow grey metal rim, which slopes in to it (it was a thick black slab)
        case, (w, h), (iw, ih) = Kind(), (0.340, 0.480), (0.310, 0.450)
        case.face([(-iw, -ih, 0.012), (iw, -ih, 0.012), (iw, ih, 0.012), (-iw, ih, 0.012)], f"case_{i}")
        for (ax, ay), (bx, by) in (((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))):  # each side: its edge, its flat front, its slope
            low, high = lambda x, y, z: (x * w, y * h, z), lambda x, y, z: (x * (iw + 0.014), y * (ih + 0.014), z)  # noqa: E731
            case.face([low(ax, ay, 0.0), low(bx, by, 0.0), low(bx, by, 0.024), low(ax, ay, 0.024)], "steel_dark")
            case.face([low(ax, ay, 0.024), low(bx, by, 0.024), high(bx, by, 0.024), high(ax, ay, 0.024)], "steel")
            case.face([high(ax, ay, 0.024), high(bx, by, 0.024), (bx * iw, by * ih, 0.012), (ax * iw, ay * ih, 0.012)], "black")
        kinds[f"case_{i}"] = case
    kinds["advert_wide"] = sheet_on(3.50, 0.70, "advert_wide")  # North Berkeley, March 2018: over the opening of each lower stair
    kinds |= {"danger": sheet_on(0.46, 0.36, "danger", 0.006, "steel"), "warning": sheet_on(0.36, 0.46, "warning", 0.006, "steel"),
              "no_smoking": sheet_on(0.28, 0.36, "no_smoking", 0.005, "steel")}
    # Ashby March 2018: a grey cabinet with red labels, hose behind its glass
    kinds["hose_cabinet"] = Kind().box((-0.37, -0.45, 0), (0.37, 0.45, 0.17), "steel_dark", "hose_front", "z")
    kinds["extinguisher"] = Kind().tube([((0, -0.24, 0.10), 0.07), ((0, 0.14, 0.10), 0.07), ((0, 0.20, 0.10), 0.032), ((0, 0.23, 0.10), 0.026)], "extinguisher", 10)
    kinds["extinguisher"].box((-0.035, 0.23, 0.04), (0.035, 0.25, 0.16), "black").box((-0.03, -0.1, 0), (0.03, 0.1, 0.035), "steel_dark", skip="z")
    kinds["extinguisher"].tube([((0.03, 0.22, 0.10), 0.010), ((0.085, 0.12, 0.10), 0.010), ((0.08, -0.12, 0.10), 0.012)], "black", 5)
    kinds["call_box"] = Kind().box((-0.15, -0.23, 0), (0.15, 0.23, 0.10), "blue", "call_front", "z").box((-0.17, 0.23, 0), (0.17, 0.25, 0.13), "steel", skip="z")
    kinds["alarm"] = Kind().box((-0.06, -0.06, 0), (0.06, 0.06, 0.05), "red", "alarm", "z")
    # one metre of pipe, for the game to make as long as the wall over a box is high; its foot at the origin
    for name, picture in (("pipe", "steel"), ("pipe_red", "red")):
        kinds[name] = Kind().tube([((0, 0, 0.022), 0.014), ((0, 1, 0.022), 0.014)], picture, 6)
    kinds["junction_box"] = Kind().box((-0.11, -0.14, 0), (0.11, 0.14, 0.09), "grey", skip="z").box((-0.095, -0.125, 0.09), (0.095, 0.125, 0.097), "steel", skip="z")
    kinds["outlet"] = Kind().box((-0.04, -0.06, 0), (0.04, 0.06, 0.022), "steel_dark", skip="z")
    kinds["drinking_fountain"] = sheet_on(0.32, 0.48, "niche", 0.012, "steel")  # Downtown Berkeley: set into the brick
    kinds["horn"] = Kind().box((-0.10, -0.10, 0), (0.10, 0.10, 0.12), "red", "grille", "z")  # Glen Park March 2018: the red box on the edge beam
    kinds["speaker"] = Kind().box((-0.15, -0.10, 0), (0.15, 0.10, 0.16), "white", "grille", "z")
    return kinds


def on_ceilings() -> dict[str, Kind]:
    dome = Kind().tube([((0, 0, 0), 0.075), ((0, -0.05, 0), 0.085), ((0, -0.06, 0), 0.085)], "white", 10)
    dome.tube([((0, -0.06, 0), 0.07), ((0, -0.10, 0), 0.056), ((0, -0.125, 0), 0.025)], "black", 10)
    box = Kind().tube([((0, 0, 0), 0.022), ((0, -0.22, 0), 0.022)], "steel", 6).box((-0.045, -0.32, -0.12), (0.045, -0.22, 0.14), "white", "black")
    # SFO, Train_at_SFIA_station_February_2020 and May 2025: small pale discs in the ceiling panels between the lamps
    speaker = Kind().tube([((0, 0, 0), 0.125), ((0, -0.012, 0), 0.12), ((0, -0.012, 0), 0.10)], "white", 14).tube([((0, -0.012, 0), 0.10), ((0, -0.008, 0), 0.002)], "steel_dark", 14)
    return {"camera_dome": dome, "camera_box": box, "ceiling_speaker": speaker}


def marks() -> dict[str, Kind]:
    """A square of one metre each, or as near as the picture's shape is."""
    found = {}
    for name in MARKS:
        u0, v0, u1, v1 = uv_box(name)
        wide, high = (1.0, (v1 - v0) / (u1 - u0)) if u1 - u0 >= v1 - v0 else ((u1 - u0) / (v1 - v0), 1.0)
        found[f"mark_{name}"] = Kind()
        found[f"mark_{name}"].face([(-wide / 2, -high / 2, 0), (wide / 2, -high / 2, 0), (wide / 2, high / 2, 0), (-wide / 2, high / 2, 0)], name)
    return found


def main() -> None:
    given = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = Path(given[0]) if given else OUT
    bpy.ops.wm.read_factory_settings(use_empty=True)
    kinds = standing() | on_walls() | on_ceilings() | marks() | bench_marks()
    for name, kind in kinds.items():
        kind.made(name)
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", export_materials="NONE")
    sizes = {name: sum(len(points) - 2 for points, *_ in kind.faces) for name, kind in kinds.items()}
    print(f"{out}: {out.stat().st_size / 1024:.0f} KB, {sum(sizes.values())} triangles in {len(sizes)} kinds {sizes}")


main()
